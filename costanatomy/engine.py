"""Deterministic, trade-agnostic Cost-Graph calculation engine for CostAnatomy.

Zero external dependencies (100% Python 3 Standard Library).
Uses decimal.Decimal throughout for exact financial arithmetic, plus built-in
AACE RP 31R-03 / RP 110R-20 Ratio-to-Driver & Triangulation diagnostics,
high-volatility commercial/tax normalization, and universal Cold-Eye guardrails
(delivery-zone haulage parity, lump-sum stacking audit, retail-B2C VAT check,
and tax-regime creditability symmetry).
"""

from __future__ import annotations

import datetime
import heapq
import json
import re
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path
from typing import Any

from ._attribution import build_attribution_metadata
from ._backend import rust_compute_fast_analytics
from ._buildup import (
    CURRENCY_DECIMALS,
    PILLAR_DEFS,
    _q_dec as _bu_q_dec,
    build_primary_inputs_and_steps,
    build_verification_gate,
    detect_rtl_and_lang,
    get_currency_decimals,
    resolve_component_buildup,
    resolve_loss_breakdown,
)


VALID_CONFIDENCE = {"verified_quote", "official_index", "benchmark", "assumed"}
VALID_LOSS_MODES = {"compounding", "additive"}
VALID_MARGIN_MODES = {"markup", "margin"}
VALID_BASIS = {"stage_direct", "stage_total", "cumulative_cost"}
VALID_COST_BASIS = {"per_unit", "lump_sum_amortized"}
VALID_CATEGORIES = {
    "material",
    "labor",
    "equipment",
    "logistics",
    "energy",
    "consumable",
    "subcontract",
    "other",
}
VALID_DELIVERY_BASIS = {
    "ex_works",
    "ex_factory",
    "quarry",
    "warehouse",
    "regional_wholesale",
    "fob",
    "cif",
    "site_delivered",
}
VALID_SOURCE_TIERS = {
    "manufacturer_list",
    "b2b_wholesale",
    "official_bulletin",
    "retail_b2c",
    "subcontractor_quote",
    "assumed",
}
SOURCE_TIER_ALIASES: dict[str, str] = {
    "commercial_bulletin": "official_bulletin",
    "market_survey": "b2b_wholesale",
    "distributor_quote": "b2b_wholesale",
    "supplier_quote": "b2b_wholesale",
    "factory_list": "manufacturer_list",
}
VALID_PRICE_TAX_BASIS = {"ex_vat", "vat_inclusive", "unspecified"}

_STAGE_TYPE_TO_CATEGORY: dict[str, str] = {
    "raw_material": "material",
    "manufacturing": "material",
    "forming": "material",
    "intermediary": "material",
    "logistics": "logistics",
    "customs": "logistics",
    "fabrication": "material",
    "site_execution": "labor",
}

# AACE RP 56R-08 Building & General Construction 80% CI accuracy ranges (low_pct, high_pct)
AACE_BANDS: dict[str, dict[str, Any]] = {
    "Class 1": {"label": "Check / Pre-Bid (65-100% def)", "low_pct": Decimal("-0.05"), "high_pct": Decimal("0.10")},
    "Class 2": {"label": "Control / Tender (30-75% def)", "low_pct": Decimal("-0.10"), "high_pct": Decimal("0.15")},
    "Class 3": {"label": "Budget / Semi-Detailed (10-40% def)", "low_pct": Decimal("-0.15"), "high_pct": Decimal("0.20")},
    "Class 4": {"label": "Feasibility / Study (1-15% def)", "low_pct": Decimal("-0.20"), "high_pct": Decimal("0.30")},
    "Class 5": {"label": "Concept Screening (0-2% def)", "low_pct": Decimal("-0.30"), "high_pct": Decimal("0.50")},
}


MAX_DECIMAL_MAGNITUDE = Decimal("1e18")
_HTTP_URL_RE = re.compile(r"^https?://\S+$", flags=re.IGNORECASE)
_ISO_DATE_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")

_MAIN_CONTRACTOR_SYNONYMS = {
    "main contractor",
    "general contractor",
    "prime contractor",
    "gc",
    "المقاول العام",
    "مقاول عام",
    "المقاول الرئيسي",
    "مقاول رئيسي",
}
_SUBCONTRACTOR_MARKERS = (
    "subcontractor",
    "sub-contractor",
    "sub contractor",
    "مقاول باطن",
    "مقاول الباطن",
    "مقاولين باطن",
)
_OWNER_DEVELOPER_SYNONYMS = {
    "owner",
    "developer",
    "client",
    "employer",
    "investor",
    "project owner",
    "المالك",
    "مالك",
    "المطور",
    "مطور",
    "المطور العقاري",
    "مطور عقاري",
    "العميل",
    "عميل",
    "رب العمل",
}
_MANUFACTURER_SYNONYMS = {
    "manufacturer",
    "fabricator",
    "factory",
    "producer",
    "mill",
    "plant",
    "المصنع",
    "مصنع",
    "الشركة المصنعة",
    "مُصنّع",
    "مصنّع",
    "ورشة تصنيع",
}
_SUB_GENERIC_PREFIXES = (
    "specialist ",
    "specialized ",
    "trade ",
    "nominated ",
    "domestic ",
    "metered ",
    "certified ",
    "approved ",
)
_SUB_GENERIC_AR_TOKENS = {
    "مقاول",
    "باطن",
    "متخصص",
    "تخصصي",
    "معتمد",
    "فرعي",
}
_OHP_ADDER_KEYWORDS = (
    "oh&p",
    "ohp",
    "overhead",
    "profit",
    "margin",
    "markup",
    "selling price",
    "هامش ربح",
    "ربح المقاول",
    "مصاريف إدارية وأرباح",
)
_LOGISTICS_ADDER_KEYWORDS = (
    "custom",
    "duty",
    "duties",
    "tariff",
    "clearance",
    "freight",
    "shipping",
    "transport",
    "haul",
    "logistics",
    "import",
    "port",
    "جمارك",
    "جمرك",
    "تخليص",
    "نقل",
    "نولون",
    "شحن",
)


class ValidationError(ValueError):
    """Raised when an input Cost Graph JSON violates mathematical or schema invariants."""


def _d(value: Any, field: str = "value", default: Decimal = Decimal("0")) -> Decimal:
    """Safely convert numeric/string input to a bounded finite Decimal (rejects NaN/Inf/bool/overflow)."""
    if value is None:
        return default
    if isinstance(value, bool):
        raise ValidationError(f"Field '{field}' must be numeric, not boolean.")
    if not isinstance(value, (int, float, str, Decimal)):
        raise ValidationError(f"Field '{field}' must be numeric, got {type(value).__name__}.")
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError, ArithmeticError) as exc:
        raise ValidationError(f"Invalid numeric value for '{field}': {value!r}") from exc
    if not dec.is_finite():
        raise ValidationError(f"Field '{field}' must be a finite number, got {value!r}.")
    if abs(dec) > MAX_DECIMAL_MAGNITUDE:
        raise ValidationError(
            f"Field '{field}' magnitude exceeds maximum supported bound ({MAX_DECIMAL_MAGNITUDE}): {value!r}."
        )
    return dec


def _b(value: Any, default: bool, field: str) -> bool:
    """Safely validate a boolean flag (rejects string 'false'/'true' coercion traps)."""
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ValidationError(f"Field '{field}' must be a boolean (true/false), got {value!r}.")
    return value


def _s(value: Any, field: str, default: str = "") -> str:
    """Safely validate an optional string field (rejects booleans, numbers, lists, dicts)."""
    if value is None:
        return default
    if not isinstance(value, str):
        raise ValidationError(f"Field '{field}' must be a string, got {type(value).__name__}.")
    return value


def _validate_source_url(value: Any, field: str) -> str:
    """Validate optional source_url as an http:// or https:// string."""
    raw = _s(value, field, "")
    txt = raw.strip()
    if not txt:
        return ""
    if not _HTTP_URL_RE.match(txt):
        raise ValidationError(f"Field '{field}' must use http:// or https:// scheme, got {value!r}.")
    return txt


def _validate_iso_date(value: Any, field: str) -> tuple[str, datetime.date | None]:
    """Validate optional date string as ISO YYYY-MM-DD so malformed dates never silently skip staleness checks."""
    raw = _s(value, field, "")
    txt = raw.strip()
    if not txt:
        return "", None
    if not _ISO_DATE_PREFIX_RE.match(txt):
        raise ValidationError(f"Field '{field}' must be an ISO YYYY-MM-DD date, got {value!r}.")
    try:
        return txt, datetime.date.fromisoformat(txt[:10])
    except ValueError as exc:
        raise ValidationError(f"Field '{field}' is not a valid calendar date (YYYY-MM-DD): {value!r}.") from exc


def _quantize_safe(value: Decimal, quantum: str) -> Decimal:
    try:
        return value.quantize(Decimal(quantum), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ArithmeticError) as exc:
        raise ValidationError(f"Numeric overflow during Decimal quantization ({value!r}): {exc}") from exc


def _q_dec(value: Decimal, decimals: int) -> Decimal:
    return _bu_q_dec(value, decimals, error_cls=ValidationError)


def _q2(value: Decimal) -> Decimal:
    return _quantize_safe(value, "0.01")


def _q4(value: Decimal) -> Decimal:
    return _quantize_safe(value, "0.0001")


def _q12(value: Decimal) -> Decimal:
    return _quantize_safe(value, "0.000000000001")


def _reconcile_shares_pct(amounts: list[Decimal], total: Decimal) -> list[float]:
    """Compute percentage shares rounded to 4 decimals using Hamilton largest-remainder so sums equal 100.0000%."""
    n = len(amounts)
    if n == 0 or total <= 0:
        return [0.0] * n
    positive_sum = sum(amounts, Decimal("0"))
    if positive_sum <= 0:
        return [0.0] * n
    if abs(positive_sum - total) > Decimal("0.02"):
        return [float(_q4(a / total * Decimal("100"))) if a > 0 else 0.0 for a in amounts]

    target_units = 1_000_000  # 100.0000% in 0.0001% units
    scaled = [(a * Decimal(target_units)) / total if a > 0 else Decimal("0") for a in amounts]
    floors = [int(s) for s in scaled]
    remainders = [
        (scaled[i] - Decimal(floors[i]), amounts[i], -i, i)
        for i in range(n)
        if amounts[i] > 0
    ]
    deficit = target_units - sum(floors)
    if deficit > 0 and remainders:
        remainders.sort(reverse=True)
        for k in range(min(deficit, len(remainders))):
            idx = remainders[k][3]
            floors[idx] += 1
    elif deficit < 0 and remainders:
        remainders.sort()
        for k in range(min(-deficit, len(remainders))):
            idx = remainders[k][3]
            if floors[idx] > 0:
                floors[idx] -= 1
    return [float(Decimal(u) / Decimal("10000")) for u in floors]


def _strip_ar_al(token: str) -> str:
    return " ".join(
        (w[2:] if len(w) > 3 and w.startswith("ال") else w)
        for w in token.split()
    )


def _normalize_role_head(role_text: str) -> tuple[str, str]:
    full = " ".join(role_text.strip().lower().split())
    head = " ".join(re.split(r"[\(\[\u2014\u2013\-:/،,]", full, maxsplit=1)[0].strip().split())
    return full, head


def _extract_role_tokens(role_text: str) -> set[str]:
    """Split slash/comma-joined primary role names (ignoring parenthetical notes) into normalized tokens."""
    full = " ".join(role_text.strip().lower().split())
    # Strip parenthetical/bracketed qualifiers so notes like "(Turnkey Package to Owner / Developer)"
    # never conflate the recipient with the stage actor.
    primary = re.sub(r"[\(\[][^)\]]*[\)\]]", " ", full)
    primary = " ".join(primary.split())
    toks: set[str] = set()
    for part in re.split(r"[/|&،,]", primary):
        cleaned = " ".join(re.sub(r"[\u2014\u2013\-:]", " ", part).strip().split())
        if cleaned:
            toks.add(cleaned)
            toks.add(_strip_ar_al(cleaned))
    if primary:
        toks.add(primary)
        toks.add(_strip_ar_al(primary))
    return {t for t in toks if t}


def _extract_subcon_qualifier(role_text: str) -> str:
    """Return normalized trade qualifier for a subcontractor role, or '' if generic."""
    full = " ".join(role_text.strip().lower().split())
    m_par = re.search(r"[\(\[]([^)\]]+)[\)\]]", full)
    if m_par:
        q = " ".join(m_par.group(1).strip().split())
        q_norm = _strip_ar_al(q)
        if q_norm and q_norm not in ("direct", "specialist", "specialized", "متخصص", "مباشر"):
            return q_norm
    stripped = full
    for m in _SUBCONTRACTOR_MARKERS:
        stripped = stripped.replace(m, " ")
    stripped = re.sub(r"[\(\[\)\]\u2014\u2013\-:/،,]", " ", stripped)
    words = [w for w in stripped.split() if w]
    rem = []
    for w in words:
        w_al = _strip_ar_al(w)
        if (w + " ") in _SUB_GENERIC_PREFIXES or w in {"direct", "specialist", "specialized", "sub", "contractor"} or w_al in _SUB_GENERIC_AR_TOKENS:
            continue
        rem.append(w_al)
    return " ".join(rem)


def _actor_matches_asker(actor: str, asker_role: str) -> bool:
    """Match stage actor against project.asker_role across qualifiers, slash-roles, and EN/AR synonyms."""
    asker_full, asker_head = _normalize_role_head(asker_role)
    actor_full, actor_head = _normalize_role_head(actor)
    if not asker_full or not actor_full:
        return False

    asker_tokens = _extract_role_tokens(asker_role)
    actor_tokens = _extract_role_tokens(actor)
    norm_mc_syns = {_strip_ar_al(s) for s in _MAIN_CONTRACTOR_SYNONYMS} | _MAIN_CONTRACTOR_SYNONYMS
    norm_owner_syns = {_strip_ar_al(s) for s in _OWNER_DEVELOPER_SYNONYMS} | _OWNER_DEVELOPER_SYNONYMS
    norm_mfr_syns = {_strip_ar_al(s) for s in _MANUFACTURER_SYNONYMS} | _MANUFACTURER_SYNONYMS

    actor_is_sub = any(m in actor_full for m in _SUBCONTRACTOR_MARKERS)
    asker_is_sub = any(m in asker_full for m in _SUBCONTRACTOR_MARKERS)
    if actor_is_sub and not asker_is_sub:
        return False
    if asker_is_sub and not actor_is_sub:
        return False
    if asker_is_sub and actor_is_sub:
        q_asker = _extract_subcon_qualifier(asker_role)
        q_actor = _extract_subcon_qualifier(actor)
        # Distinct specialist trades (e.g. Subcontractor (MEP) vs Subcontractor (Testing)) are DIFFERENT actors
        if q_asker and q_actor and q_asker != q_actor:
            return False
        return True

    asker_is_mc = bool(asker_tokens & norm_mc_syns)
    if asker_is_mc:
        if bool(actor_tokens & norm_mc_syns):
            return True
        if re.search(r"\bgc\b", actor_full):
            return True
        for syn in (
            "main contractor",
            "general contractor",
            "prime contractor",
            "المقاول العام",
            "مقاول عام",
            "المقاول الرئيسي",
            "مقاول رئيسي",
        ):
            if syn in actor_full:
                return True
        return False

    if bool(asker_tokens & norm_owner_syns) and bool(actor_tokens & norm_owner_syns):
        return True
    if bool(asker_tokens & norm_mfr_syns) and bool(actor_tokens & norm_mfr_syns):
        return True

    return (
        actor_full == asker_full
        or actor_head == asker_full
        or (bool(asker_head) and actor_head == asker_head)
        or bool(asker_tokens & actor_tokens)
    )


def _adder_embeds_asker_ohp(adder_name: str, actor: str, asker_role: str) -> bool:
    """Detect Asker OH&P/profit smuggled via percentage_adders."""
    low_name = " ".join(adder_name.strip().lower().split())
    has_ohp_kw = any(kw in low_name for kw in _OHP_ADDER_KEYWORDS)
    if not has_ohp_kw:
        return False
    if _actor_matches_asker(actor, asker_role):
        return True
    asker_full, asker_head = _normalize_role_head(asker_role)
    asker_is_mc = asker_full in _MAIN_CONTRACTOR_SYNONYMS or asker_head in _MAIN_CONTRACTOR_SYNONYMS
    if asker_is_mc and any(
        mc_kw in low_name for mc_kw in ("main contractor", "general contractor", "gc ", "المقاول العام", "المقاول الرئيسي")
    ):
        return True
    return bool(asker_head and asker_head in low_name)


def _parse_iso_date(val: Any) -> datetime.date | None:
    if not val or not isinstance(val, str):
        return None
    txt = val.strip()
    if not _ISO_DATE_PREFIX_RE.match(txt):
        return None
    try:
        return datetime.date.fromisoformat(txt[:10])
    except ValueError:
        return None


def _get_fx_rate_and_key(currency: str, target_currency: str, fx_rates: dict[str, Any]) -> tuple[Decimal, str | None]:
    cur = (currency or target_currency).strip().upper()
    tgt = target_currency.strip().upper()
    if not cur:
        cur = tgt
    if cur == tgt:
        return Decimal("1"), None
    norm_fx = {str(k).strip().upper(): v for k, v in fx_rates.items() if isinstance(k, str)}
    matched_key = None
    matched_entry = None
    for cand_key in (cur, f"{cur}_{tgt}", f"{cur}/{tgt}", f"{cur}-{tgt}"):
        if cand_key in norm_fx:
            matched_key = cand_key
            matched_entry = norm_fx[cand_key]
            break
    if matched_entry is None:
        raise ValidationError(
            f"Missing FX rate for currency '{cur}' -> '{tgt}'. Provide it under 'fx_rates.{cur}'."
        )
    rate_val = matched_entry.get("rate") if isinstance(matched_entry, dict) else matched_entry
    if isinstance(matched_entry, dict) and ("rate" not in matched_entry or rate_val is None):
        raise ValidationError(f"FX rate object for '{cur}' is missing required numeric 'rate'.")
    rate = _d(rate_val, f"fx_rates.{cur}")
    if rate <= 0:
        raise ValidationError(f"FX rate for '{cur}' must be > 0, got {rate}.")
    return rate, matched_key


def _get_fx_rate(currency: str, target_currency: str, fx_rates: dict[str, Any]) -> Decimal:
    return _get_fx_rate_and_key(currency, target_currency, fx_rates)[0]


def _topological_sort_stages(stages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate stage objects & IDs, detect cycles, and return stages in stable topological order."""
    if not isinstance(stages, list) or not stages:
        raise ValidationError("'stages' must be a non-empty list.")

    ids: list[str] = []
    stage_by_id: dict[str, dict[str, Any]] = {}
    order_index: dict[str, int] = {}

    for idx, s in enumerate(stages):
        if not isinstance(s, dict):
            raise ValidationError(f"Every stage in 'stages' must be an object, got {type(s).__name__} at index {idx}.")
        raw_sid = s.get("id")
        if not isinstance(raw_sid, str) or not raw_sid.strip():
            raise ValidationError("Every stage must have a non-empty string 'id'.")
        sid = raw_sid.strip()
        if sid in stage_by_id:
            raise ValidationError(f"Duplicate stage ID '{sid}' detected in 'stages'.")
        ids.append(sid)
        stage_by_id[sid] = s
        order_index[sid] = idx

    in_degree: dict[str, int] = {sid: 0 for sid in ids}
    dependents: dict[str, list[str]] = {sid: [] for sid in ids}

    for sid in ids:
        s = stage_by_id[sid]
        raw_deps = s.get("depends_on")
        if raw_deps is None:
            deps: list[Any] = []
        elif not isinstance(raw_deps, list):
            raise ValidationError(f"Stage '{sid}' field 'depends_on' must be a list.")
        else:
            deps = raw_deps

        seen_deps: set[str] = set()
        for dep_raw in deps:
            if not isinstance(dep_raw, str) or not dep_raw.strip():
                raise ValidationError(f"Stage '{sid}' field 'depends_on' entries must be non-empty strings.")
            dep = dep_raw.strip()
            if dep not in stage_by_id:
                raise ValidationError(f"Stage '{sid}' depends on unknown stage '{dep}'.")
            if dep == sid:
                raise ValidationError(f"Dependency cycle detected: stage '{sid}' depends on itself.")
            if dep not in seen_deps:
                seen_deps.add(dep)
                in_degree[sid] += 1
                dependents[dep].append(sid)

    heap: list[tuple[int, str]] = [
        (order_index[sid], sid) for sid in ids if in_degree[sid] == 0
    ]
    heapq.heapify(heap)

    sorted_stages: list[dict[str, Any]] = []
    while heap:
        _, cur_id = heapq.heappop(heap)
        sorted_stages.append(stage_by_id[cur_id])
        for nxt in dependents[cur_id]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                heapq.heappush(heap, (order_index[nxt], nxt))

    if len(sorted_stages) != len(stages):
        cyclic = [sid for sid, deg in in_degree.items() if deg > 0]
        raise ValidationError(f"Dependency cycle detected involving stages: {cyclic}")

    return sorted_stages


def _extract_dag_relations(
    ordered_stages: list[dict[str, Any]],
) -> tuple[dict[str, list[str]], dict[str, set[str]], dict[str, set[str]], bool]:
    """Compute deduplicated direct dependencies, transitive ancestors, descendants, and explicit-DAG flag."""
    deps_by_id: dict[str, list[str]] = {}
    ancestors: dict[str, set[str]] = {}
    for s in ordered_stages:
        sid = s["id"].strip()
        seen: list[str] = []
        seen_set: set[str] = set()
        for d in s.get("depends_on") or []:
            ds = d.strip()
            if ds not in seen_set:
                seen_set.add(ds)
                seen.append(ds)
        deps_by_id[sid] = seen
        anc = set(seen)
        for p in seen:
            anc |= ancestors[p]
        ancestors[sid] = anc

    all_ids = set(deps_by_id.keys())
    descendants: dict[str, set[str]] = {
        sid: {other for other in all_ids if sid in ancestors[other]}
        for sid in all_ids
    }
    has_explicit_dag = any(bool(dlist) for dlist in deps_by_id.values())
    return deps_by_id, ancestors, descendants, has_explicit_dag


def _compute_loss_multiplier(losses: list[Decimal], mode: str) -> Decimal:
    if mode not in VALID_LOSS_MODES:
        raise ValidationError(f"Invalid loss_mode '{mode}'. Expected one of {VALID_LOSS_MODES}.")
    if not losses:
        return Decimal("1")
    for w in losses:
        if w < 0:
            raise ValidationError(f"Loss percentage cannot be negative, got {w}.")
    if mode == "additive":
        for w in losses:
            if w > Decimal("2"):
                raise ValidationError(f"Additive loss_pct must be in [0, 2.0] (use 0.05 for 5%), got {w}.")
        return Decimal("1") + sum(losses, Decimal("0"))

    mult = Decimal("1")
    for w in losses:
        if w >= Decimal("1"):
            raise ValidationError(f"Compounding loss_pct must be in [0, 1), got {w}.")
        mult *= Decimal("1") / (Decimal("1") - w)
    return mult


def _compute_margin(base_amount: Decimal, pct: Decimal, mode: str) -> Decimal:
    if mode not in VALID_MARGIN_MODES:
        raise ValidationError(f"Invalid margin mode '{mode}'. Expected 'markup' or 'margin'.")
    if pct < 0:
        raise ValidationError(f"Margin/markup pct cannot be negative: {pct}")
    if pct == 0:
        return Decimal("0")
    if mode == "markup":
        if pct > Decimal("2"):
            raise ValidationError(f"Markup pct must be <= 2.0 (use 0.15 for 15%), got {pct}.")
        return base_amount * pct
    if pct >= Decimal("1"):
        raise ValidationError(f"Margin pct must be < 1.0, got {pct}")
    return (base_amount / (Decimal("1") - pct)) - base_amount


def _resolve_effective_unit_cost(
    raw_unit_cost: Decimal,
    disc_pct: Decimal,
    inc_tax_pct: Decimal,
    tax_rec: bool,
) -> tuple[Decimal, Decimal, Decimal]:
    """Normalize list price discount & embedded input VAT/tax without mental math."""
    discounted = raw_unit_cost * (Decimal("1") - disc_pct)
    if inc_tax_pct == 0:
        return discounted, Decimal("0"), Decimal("0")

    ex_tax = discounted / (Decimal("1") + inc_tax_pct)
    embedded_tax = discounted - ex_tax
    if tax_rec:
        return ex_tax, embedded_tax, Decimal("0")
    return discounted, Decimal("0"), embedded_tax


def _classify_aace(confidence_shares: dict[str, Decimal], has_positive_cost: bool = True) -> str:
    if not has_positive_cost:
        return "Class 5"
    verified = confidence_shares.get("verified_quote", Decimal("0"))
    official = confidence_shares.get("official_index", Decimal("0"))
    benchmark = confidence_shares.get("benchmark", Decimal("0"))
    assumed = confidence_shares.get("assumed", Decimal("0"))

    grounded = verified + official
    if verified >= Decimal("0.70") and assumed <= Decimal("0.05"):
        return "Class 1"
    if grounded >= Decimal("0.65") and assumed <= Decimal("0.15"):
        return "Class 2"
    if (grounded + benchmark) >= Decimal("0.75") and assumed <= Decimal("0.25"):
        return "Class 3"
    if assumed <= Decimal("0.55"):
        return "Class 4"
    return "Class 5"


def _evaluate_core(data: dict[str, Any], _pre_sorted_stages: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Core deterministic pass without sensitivity recursion."""
    if not isinstance(data, dict):
        raise ValidationError("Root JSON must be an object.")

    project = data.get("project")
    if not isinstance(project, dict):
        raise ValidationError("Missing required 'project' object.")

    raw_item_name = (
        project.get("item_name")
        if project.get("item_name") is not None
        else (project.get("title") if project.get("title") is not None else project.get("name"))
    )
    item_name = _s(raw_item_name, "project.item_name", "").strip()
    if not item_name:
        raise ValidationError("project.item_name is required.")

    default_loss_mode = _s(data.get("loss_mode"), "loss_mode", "compounding").strip() or "compounding"
    if default_loss_mode not in VALID_LOSS_MODES:
        raise ValidationError(f"Invalid root loss_mode '{default_loss_mode}'. Expected one of {VALID_LOSS_MODES}.")

    asker_role = _s(project.get("asker_role"), "project.asker_role", "Main Contractor").strip() or "Main Contractor"
    if "allow_asker_margin" in project and project.get("allow_asker_margin") is not None:
        allow_flag = _b(project.get("allow_asker_margin"), False, "project.allow_asker_margin")
        if allow_flag:
            raise ValidationError(
                "Direct-Cost-to-Asker violation: 'project.allow_asker_margin' is prohibited under Non-Negotiable Rule #1. "
                "Exclude the Asker's own OH&P and selling price."
            )

    item_unit = _s(project.get("item_unit"), "project.item_unit", "unit").strip() or "unit"
    eng_unit = _s(project.get("engineering_unit"), "project.engineering_unit", item_unit).strip() or item_unit
    if "engineering_to_boq_factor" in project and project.get("engineering_to_boq_factor") is None:
        raise ValidationError("project.engineering_to_boq_factor must be > 0.")
    eng_to_boq = _d(project.get("engineering_to_boq_factor"), "project.engineering_to_boq_factor", default=Decimal("1"))
    if eng_to_boq <= 0:
        raise ValidationError("project.engineering_to_boq_factor must be > 0.")
    strict_primary_buildup = _b(project.get("strict_primary_buildup"), False, "project.strict_primary_buildup")
    enforce_six_pillars = _b(project.get("enforce_six_pillars"), False, "project.enforce_six_pillars")

    def _parse_pillar(raw_val: Any, field_lbl: str) -> int:
        if isinstance(raw_val, bool):
            raise ValidationError(f"Field '{field_lbl}' must be an integer 1..6, got boolean.")
        if raw_val is None or raw_val == "" or raw_val == 0:
            return 0
        try:
            dec_v = _d(raw_val, field_lbl)
        except ValidationError as exc:
            raise ValidationError(f"Field '{field_lbl}' must be an integer 1..6.") from exc
        if dec_v != dec_v.to_integral_value() or int(dec_v) not in PILLAR_DEFS:
            raise ValidationError(f"Field '{field_lbl}' must be an integer in 1..6, got {raw_val!r}.")
        return int(dec_v)

    target_currency = (_s(project.get("target_currency"), "project.target_currency", "USD").strip() or "USD").upper()
    raw_cur_dec = project.get("currency_decimals")
    if raw_cur_dec is not None:
        if isinstance(raw_cur_dec, bool) or not isinstance(raw_cur_dec, int) or raw_cur_dec not in (0, 2, 3):
            raise ValidationError(f"project.currency_decimals must be 0, 2, or 3, got {raw_cur_dec!r}.")
        cur_dec = raw_cur_dec
    else:
        cur_dec = get_currency_decimals(target_currency)
    # Preserve exact precision on high-ratio unit conversions (e.g. ton -> kg = 0.001)
    # while preserving exact 2-decimal parity for eng_to_boq >= 0.1 (e.g. plain concrete 0.10 m3/m2).
    if eng_to_boq < Decimal("0.1"):
        extra_dec = max(0, -eng_to_boq.adjusted())
        calc_dec = min(6, cur_dec + extra_dec)
    else:
        calc_dec = cur_dec
    if "analysis_quantity" in project and project.get("analysis_quantity") is None:
        raise ValidationError("project.analysis_quantity must be > 0.")
    analysis_qty = _d(project.get("analysis_quantity"), "project.analysis_quantity", default=Decimal("1"))
    if analysis_qty <= 0:
        raise ValidationError("project.analysis_quantity must be > 0.")

    analysis_date_str, analysis_date_obj = _validate_iso_date(project.get("analysis_date"), "project.analysis_date")
    location_str = _s(project.get("location"), "project.location", "")
    raw_depth = project.get("depth_level") if project.get("depth_level") is not None else project.get("depth")
    depth_level_str = _s(raw_depth, "project.depth_level", "L2_INDUSTRIAL").strip() or "L2_INDUSTRIAL"
    spec_summary_str = _s(project.get("specification_summary"), "project.specification_summary", "")

    direct_labor_ins_pct = _d(
        project.get("direct_labor_social_insurance_pct"),
        "project.direct_labor_social_insurance_pct",
        default=Decimal("0"),
    )
    if direct_labor_ins_pct < 0 or direct_labor_ins_pct > Decimal("1"):
        raise ValidationError(
            f"project.direct_labor_social_insurance_pct must be in [0, 1], got {direct_labor_ins_pct}."
        )
    direct_labor_ins_label = _s(
        project.get("direct_labor_social_insurance_label"),
        "project.direct_labor_social_insurance_label",
        "",
    ).strip()
    direct_labor_ins_url = _validate_source_url(
        project.get("direct_labor_social_insurance_source_url"),
        "project.direct_labor_social_insurance_source_url",
    )

    raw_fx_rates = data.get("fx_rates")
    if raw_fx_rates is None:
        fx_rates: dict[str, Any] = {}
    elif not isinstance(raw_fx_rates, dict):
        raise ValidationError("'fx_rates' must be an object.")
    else:
        fx_rates = raw_fx_rates

    validated_fx_meta: dict[str, tuple[str, str, datetime.date | None]] = {}
    seen_fx_norm_keys: set[str] = set()
    for fx_key, fx_entry in fx_rates.items():
        if not isinstance(fx_key, str) or not fx_key.strip():
            raise ValidationError("Every currency key in 'fx_rates' must be a non-empty string.")
        norm_fx_key = fx_key.strip().upper()
        if norm_fx_key in seen_fx_norm_keys:
            raise ValidationError(f"Duplicate normalized FX rate key '{norm_fx_key}' in 'fx_rates'.")
        seen_fx_norm_keys.add(norm_fx_key)
        if isinstance(fx_entry, dict):
            if "rate" not in fx_entry or fx_entry.get("rate") is None:
                raise ValidationError(f"fx_rates.{fx_key} object is missing required numeric 'rate'.")
            fx_r = _d(fx_entry.get("rate"), f"fx_rates.{fx_key}.rate")
            if fx_r <= 0:
                raise ValidationError(f"FX rate for '{fx_key}' must be > 0, got {fx_r}.")
            fx_url = _validate_source_url(fx_entry.get("source_url"), f"fx_rates.{fx_key}.source_url")
            fx_as_of, fx_dt = _validate_iso_date(fx_entry.get("as_of"), f"fx_rates.{fx_key}.as_of")
            validated_fx_meta[norm_fx_key] = (fx_url, fx_as_of, fx_dt)
        else:
            fx_r = _d(fx_entry, f"fx_rates.{fx_key}")
            if fx_r <= 0:
                raise ValidationError(f"FX rate for '{fx_key}' must be > 0, got {fx_r}.")

    if _pre_sorted_stages is not None:
        ordered_stages = _pre_sorted_stages
    else:
        raw_stages = data.get("stages")
        ordered_stages = _topological_sort_stages(raw_stages)  # type: ignore[arg-type]

    is_rtl, ui_lang = detect_rtl_and_lang(project, ordered_stages)

    deps_by_id, ancestors_by_id, descendants_by_id, has_explicit_dag = _extract_dag_relations(ordered_stages)
    all_stage_ids = set(deps_by_id.keys())

    def _assert_dag_dominator_for_cumulative(stage_id: str, feature_label: str) -> None:
        if not has_explicit_dag:
            return
        expected_anc = all_stage_ids - {stage_id} - descendants_by_id[stage_id]
        if ancestors_by_id[stage_id] != expected_anc:
            unrelated = sorted(expected_anc - ancestors_by_id[stage_id])
            raise ValidationError(
                f"Stage '{stage_id}' applies basis='cumulative_cost' ({feature_label}) on a parallel/unjoined DAG branch "
                f"(unrelated stage(s): {unrelated}). Use 'stage_direct' or 'stage_total' on parallel branches, or join "
                "branches via 'depends_on' before applying 'cumulative_cost'."
            )

    running_net_cost = Decimal("0")
    total_recoverable_tax = Decimal("0")
    total_non_recoverable_tax = Decimal("0")
    total_embedded_rec_input_tax = Decimal("0")
    total_embedded_non_rec_input_tax = Decimal("0")
    total_margins = Decimal("0")
    total_adders = Decimal("0")
    logistics_adders_total = Decimal("0")
    other_adders_total = Decimal("0")
    total_fixed_amortized = Decimal("0")
    total_fx_exposed_direct = Decimal("0")
    lump_sum_count = 0

    category_totals: dict[str, Decimal] = {k: Decimal("0") for k in VALID_CATEGORIES}
    confidence_totals: dict[str, Decimal] = {k: Decimal("0") for k in VALID_CONFIDENCE}
    actor_totals: dict[str, Decimal] = {}
    stage_results: list[dict[str, Any]] = []
    sources_ledger: list[dict[str, Any]] = []
    seen_sources: set[tuple[str, str, str]] = set()
    seen_component_ids: set[str] = set()
    used_fx_currencies: set[str] = set()
    stale_components: list[dict[str, Any]] = []
    sub_cent_vanished_components: list[str] = []
    unhauled_origin_materials: list[str] = []
    retail_unstripped_components: list[str] = []
    non_mean_components: list[str] = []
    assumed_positive_components: list[str] = []
    taxed_input_records: list[tuple[Decimal, bool, str]] = []
    recoverable_stage_taxes: list[tuple[str, str, Decimal, str]] = []
    non_recoverable_cum_stage_taxes: list[tuple[str, Decimal]] = []
    stage_emb_rec_records: list[tuple[Decimal, bool]] = []
    has_explicit_zero_stage_tax = False
    has_explicit_zero_cum_rec_tax = False
    any_pillar_tagged = False

    def record_source(label: str, url: str | None, as_of: str | None, conf: str) -> None:
        key = (label, url or "", as_of or "")
        if key not in seen_sources:
            seen_sources.add(key)
            sources_ledger.append(
                {
                    "item": label,
                    "source_url": url or "",
                    "as_of": as_of or "",
                    "confidence": conf,
                }
            )

    def check_staleness(item_id: str, item_name_lbl: str, as_of_txt: str, as_of_dt: datetime.date | None, amt: Decimal) -> None:
        if analysis_date_obj is not None and as_of_dt is not None and amt > 0:
            age_days = (analysis_date_obj - as_of_dt).days
            if age_days > 45:
                stale_components.append(
                    {
                        "component_id": item_id,
                        "component_name": item_name_lbl,
                        "as_of": as_of_txt,
                        "age_days": age_days,
                        "cost_target": float(amt),
                    }
                )

    for idx, stage in enumerate(ordered_stages, start=1):
        sid = stage["id"].strip()
        sname = _s(stage.get("name"), f"{sid}.name", sid).strip() or sid
        actor = _s(stage.get("actor"), f"{sid}.actor", "Unassigned Actor").strip() or "Unassigned Actor"
        stage_type = _s(stage.get("stage_type"), f"{sid}.stage_type", "process").strip() or "process"
        stage_pillar = _parse_pillar(stage.get("pillar"), f"{sid}.pillar")
        stage_margin_pillar = _parse_pillar(stage.get("margin_pillar"), f"{sid}.margin_pillar")
        if stage_pillar > 0 or stage_margin_pillar > 0:
            any_pillar_tagged = True

        raw_meta = stage.get("metadata")
        if raw_meta is None:
            metadata: dict[str, Any] = {}
        elif not isinstance(raw_meta, dict):
            raise ValidationError(f"Stage '{sid}' field 'metadata' must be an object.")
        else:
            metadata = raw_meta

        stage_loss_mode = _s(stage.get("loss_mode"), f"{sid}.loss_mode", default_loss_mode).strip() or default_loss_mode
        if stage_loss_mode not in VALID_LOSS_MODES:
            raise ValidationError(f"Stage '{sid}' has invalid loss_mode '{stage_loss_mode}'.")

        st_losses_raw = stage.get("losses_pct")
        stage_inherited_losses: list[Decimal] = []
        if st_losses_raw is not None:
            if not isinstance(st_losses_raw, list):
                raise ValidationError(f"Stage '{sid}' field 'losses_pct' must be a list.")
            stage_inherited_losses = [_d(x, f"{sid}.losses_pct") for x in st_losses_raw]
            _compute_loss_multiplier(stage_inherited_losses, stage_loss_mode)
        else:
            st_single_raw = (
                stage.get("loss_rate")
                if stage.get("loss_rate") is not None
                else (stage.get("loss_pct") if stage.get("loss_pct") is not None else stage.get("waste_pct"))
            )
            if st_single_raw is not None:
                st_loss = _d(st_single_raw, f"{sid}.loss_rate")
                stage_inherited_losses = [st_loss] if st_loss != 0 else []
                _compute_loss_multiplier(stage_inherited_losses, stage_loss_mode)

        raw_comps = stage.get("components")
        if raw_comps is None:
            comps_list: list[Any] = []
        elif not isinstance(raw_comps, list):
            raise ValidationError(f"Stage '{sid}' field 'components' must be a list.")
        else:
            comps_list = raw_comps

        stage_direct_cost = Decimal("0")
        stage_emb_rec_input_tax = Decimal("0")
        comp_results: list[dict[str, Any]] = []

        for c_idx, comp in enumerate(comps_list, start=1):
            if not isinstance(comp, dict):
                raise ValidationError(f"Stage '{sid}' component #{c_idx} must be an object.")

            if comp.get("id") is not None:
                raw_cid = _s(comp.get("id"), f"{sid}.components[{c_idx}].id").strip()
                if not raw_cid:
                    raise ValidationError(f"Stage '{sid}' component #{c_idx} 'id' cannot be empty.")
                cid = raw_cid
            else:
                cid = f"{sid}_c{c_idx}"

            if cid in seen_component_ids:
                raise ValidationError(f"Duplicate component ID '{cid}' detected.")
            seen_component_ids.add(cid)

            cname = _s(comp.get("name"), f"{cid}.name", cid).strip() or cid
            comp_pillar = _parse_pillar(comp.get("pillar"), f"{cid}.pillar") or stage_pillar
            if comp_pillar > 0:
                any_pillar_tagged = True
            cost_basis = _s(comp.get("cost_basis"), f"{cid}.cost_basis", "per_unit").strip() or "per_unit"
            if cost_basis not in VALID_COST_BASIS:
                raise ValidationError(f"Component '{cid}' has invalid cost_basis '{cost_basis}'.")

            raw_cat = comp.get("category")
            if raw_cat is None:
                category = _STAGE_TYPE_TO_CATEGORY.get(stage_type, "other")
            else:
                category = _s(raw_cat, f"{cid}.category").strip().lower()
                if category not in VALID_CATEGORIES:
                    raise ValidationError(
                        f"Component '{cid}' has invalid category '{raw_cat}'. Expected one of {sorted(VALID_CATEGORIES)}."
                    )

            raw_deliv = comp.get("delivery_basis")
            delivery_basis: str | None = None
            if raw_deliv is not None:
                delivery_basis = _s(raw_deliv, f"{cid}.delivery_basis").strip().lower()
                if delivery_basis not in VALID_DELIVERY_BASIS:
                    raise ValidationError(
                        f"Component '{cid}' has invalid delivery_basis '{raw_deliv}'. Expected one of {sorted(VALID_DELIVERY_BASIS)}."
                    )

            raw_tier = comp.get("source_tier")
            source_tier: str | None = None
            if raw_tier is not None:
                cand_tier = _s(raw_tier, f"{cid}.source_tier").strip().lower()
                source_tier = SOURCE_TIER_ALIASES.get(cand_tier, cand_tier)
                if source_tier not in VALID_SOURCE_TIERS:
                    raise ValidationError(
                        f"Component '{cid}' has invalid source_tier '{raw_tier}'. Expected one of {sorted(VALID_SOURCE_TIERS)}."
                    )

            raw_tax_basis = comp.get("price_tax_basis")
            if raw_tax_basis is None:
                price_tax_basis = "unspecified"
            else:
                price_tax_basis = _s(raw_tax_basis, f"{cid}.price_tax_basis").strip().lower() or "unspecified"
                if price_tax_basis not in VALID_PRICE_TAX_BASIS:
                    raise ValidationError(
                        f"Component '{cid}' has invalid price_tax_basis '{raw_tax_basis}'. "
                        f"Expected one of {sorted(VALID_PRICE_TAX_BASIS)}."
                    )

            resolved_bu = resolve_component_buildup(
                comp=comp,
                cid=cid,
                item_unit=item_unit,
                eng_unit=eng_unit,
                eng_to_boq=eng_to_boq,
                cost_basis=cost_basis,
                parse_dec=_d,
                parse_str=_s,
                validate_url=_validate_source_url,
                validate_date=_validate_iso_date,
                error_cls=ValidationError,
                fast_mode=False,
            )
            basis_unit = resolved_bu["basis_unit"]
            raw_qty = resolved_bu["boq_raw_qty"]
            eng_raw_qty = resolved_bu["eng_raw_qty"]
            unit = resolved_bu["unit"]
            raw_unit_cost = resolved_bu["raw_unit_cost"]
            buildup_meta = resolved_bu["buildup_meta"]
            if resolved_bu["non_mean_override"]:
                non_mean_components.append(cid)

            if "conversion_multiplier" in comp and comp.get("conversion_multiplier") is None:
                raise ValidationError(f"Component '{cid}' conversion_multiplier must be > 0.")
            conv_mult = _d(comp.get("conversion_multiplier"), f"{cid}.conversion_multiplier", default=Decimal("1"))
            if conv_mult <= 0:
                raise ValidationError(f"Component '{cid}' conversion_multiplier must be > 0, got {conv_mult}.")

            base_qty = raw_qty if cost_basis == "per_unit" else (raw_qty / analysis_qty)
            effective_qty = base_qty * conv_mult

            disc_pct = _d(comp.get("commercial_discount_pct"), f"{cid}.commercial_discount_pct", default=Decimal("0"))
            if disc_pct < 0 or disc_pct >= Decimal("1"):
                raise ValidationError(f"Component '{cid}' commercial_discount_pct must be in [0, 1), got {disc_pct}.")

            inc_tax_pct = _d(comp.get("includes_tax_pct"), f"{cid}.includes_tax_pct", default=Decimal("0"))
            if inc_tax_pct < 0 or inc_tax_pct >= Decimal("2"):
                raise ValidationError(f"Component '{cid}' includes_tax_pct must be in [0, 2), got {inc_tax_pct}.")

            comp_tax_rec = _b(comp.get("tax_recoverable"), True, f"{cid}.tax_recoverable")

            effective_unit_cost, emb_rec_uc, emb_non_rec_uc = _resolve_effective_unit_cost(
                raw_unit_cost, disc_pct, inc_tax_pct, comp_tax_rec
            )
            eff_low, _, _ = _resolve_effective_unit_cost(
                resolved_bu["low_unit_cost"], disc_pct, inc_tax_pct, comp_tax_rec
            )
            eff_high, _, _ = _resolve_effective_unit_cost(
                resolved_bu["high_unit_cost"], disc_pct, inc_tax_pct, comp_tax_rec
            )
            eff_mean, _, _ = _resolve_effective_unit_cost(
                resolved_bu["mean_unit_cost"], disc_pct, inc_tax_pct, comp_tax_rec
            )
            eff_quotes = [
                float(_q4(_resolve_effective_unit_cost(qv, disc_pct, inc_tax_pct, comp_tax_rec)[0]))
                for qv in resolved_bu["quotes"]
            ]
            raw_quotes_out = [float(_q4(qv)) for qv in resolved_bu["quotes"]]

            currency = (_s(comp.get("currency"), f"{cid}.currency", target_currency).strip() or target_currency).upper()
            fx_rate, matched_fx_key = _get_fx_rate_and_key(currency, target_currency, fx_rates)

            loss_mode = _s(comp.get("loss_mode"), f"{cid}.loss_mode", stage_loss_mode).strip() or stage_loss_mode
            lb_pcts, lb_meta = resolve_loss_breakdown(comp, cid, _d, _s, ValidationError, fast_mode=False)
            raw_losses = comp.get("losses_pct")
            if raw_losses is None:
                comp_single_raw = (
                    comp.get("loss_pct")
                    if comp.get("loss_pct") is not None
                    else (comp.get("waste_pct") if comp.get("waste_pct") is not None else comp.get("loss_rate"))
                )
                if lb_pcts is not None:
                    losses = lb_pcts
                elif comp_single_raw is not None:
                    single_loss = _d(comp_single_raw, f"{cid}.loss_pct")
                    losses = [single_loss] if single_loss != 0 else []
                elif cost_basis == "per_unit" and category in ("material", "consumable"):
                    losses = list(stage_inherited_losses)
                else:
                    losses = []
            else:
                if not isinstance(raw_losses, list):
                    raise ValidationError(f"Component '{cid}' field 'losses_pct' must be a list.")
                losses = [_d(x, f"{cid}.losses_pct") for x in raw_losses]
                lb_meta = []

            loss_mult = _compute_loss_multiplier(losses, loss_mode)
            gross_qty = effective_qty * loss_mult
            gross_num_qty = (raw_qty * conv_mult * loss_mult) if cost_basis != "per_unit" else gross_qty
            qty_div = analysis_qty if cost_basis != "per_unit" else Decimal("1")
            if inc_tax_pct > 0 and comp_tax_rec:
                unrounded_cost_target = (
                    gross_num_qty * raw_unit_cost * (Decimal("1") - disc_pct) * fx_rate
                ) / (qty_div * (Decimal("1") + inc_tax_pct))
                emb_rec_target = _q_dec(
                    (gross_num_qty * raw_unit_cost * (Decimal("1") - disc_pct) * inc_tax_pct * fx_rate)
                    / (qty_div * (Decimal("1") + inc_tax_pct)),
                    calc_dec,
                )
                emb_non_rec_target = Decimal("0")
            else:
                unrounded_cost_target = (gross_num_qty * effective_unit_cost * fx_rate) / qty_div
                emb_rec_target = Decimal("0")
                emb_non_rec_target = (
                    _q_dec(
                        (gross_num_qty * raw_unit_cost * (Decimal("1") - disc_pct) * inc_tax_pct * fx_rate)
                        / (qty_div * (Decimal("1") + inc_tax_pct)),
                        calc_dec,
                    )
                    if inc_tax_pct > 0
                    else Decimal("0")
                )
            cost_target = _q_dec(unrounded_cost_target, calc_dec)
            if unrounded_cost_target > 0 and cost_target == 0:
                sub_cent_vanished_components.append(cid)

            total_embedded_rec_input_tax += emb_rec_target
            stage_emb_rec_input_tax += emb_rec_target
            total_embedded_non_rec_input_tax += emb_non_rec_target

            if inc_tax_pct > 0 and unrounded_cost_target > 0:
                taxed_input_records.append((inc_tax_pct, comp_tax_rec, cid))
            if (
                delivery_basis in ("ex_works", "ex_factory", "quarry", "warehouse", "regional_wholesale", "fob")
                and category == "material"
                and cost_target > 0
            ):
                unhauled_origin_materials.append(cname)
            if source_tier == "retail_b2c" and inc_tax_pct == 0 and price_tax_basis != "ex_vat" and cost_target > 0:
                retail_unstripped_components.append(cname)

            comp_source_url = _validate_source_url(comp.get("source_url"), f"{cid}.source_url")
            as_of_str, comp_date = _validate_iso_date(comp.get("as_of"), f"{cid}.as_of")

            raw_conf = comp.get("confidence")
            if raw_conf is not None and _s(raw_conf, f"{cid}.confidence").strip():
                conf = _s(raw_conf, f"{cid}.confidence").strip()
            else:
                has_url = bool(comp_source_url)
                if source_tier == "official_bulletin" and has_url:
                    conf = "official_index"
                elif source_tier in ("manufacturer_list", "subcontractor_quote", "retail_b2c") and has_url:
                    conf = "verified_quote"
                elif source_tier in ("b2b_wholesale", "manufacturer_list", "official_bulletin", "subcontractor_quote", "retail_b2c") or has_url:
                    conf = "benchmark"
                else:
                    conf = "assumed"
            if conf not in VALID_CONFIDENCE:
                raise ValidationError(f"Component '{cid}' invalid confidence '{conf}'.")
            if conf == "assumed" and cost_target > 0:
                assumed_positive_components.append(cid)

            stage_direct_cost += cost_target
            confidence_totals[conf] += cost_target
            ex_tax_comp_cost = max(Decimal("0"), cost_target - emb_non_rec_target)
            category_totals[category] += ex_tax_comp_cost
            if cost_basis == "lump_sum_amortized" and unrounded_cost_target > 0:
                total_fixed_amortized += cost_target
                lump_sum_count += 1
            if currency != target_currency:
                total_fx_exposed_direct += cost_target
                if unrounded_cost_target > 0:
                    used_fx_currencies.add(currency)
                    if matched_fx_key:
                        used_fx_currencies.add(matched_fx_key)

            check_staleness(cid, cname, as_of_str, comp_date, cost_target)
            record_source(f"{sname} / {cname}", comp_source_url, as_of_str, conf)
            if isinstance(buildup_meta, dict) and buildup_meta.get("type") == "crew_productivity":
                for m_entry in buildup_meta.get("crew") or []:
                    if m_entry.get("source_url"):
                        record_source(
                            f"{sname} / {cname} ({m_entry['role']})",
                            m_entry["source_url"],
                            m_entry.get("as_of") or as_of_str,
                            conf,
                        )
                if buildup_meta.get("productivity_source_url"):
                    record_source(
                        f"{sname} / {cname} (Productivity)",
                        buildup_meta["productivity_source_url"],
                        as_of_str,
                        conf,
                    )

            notes_parts: list[str] = []
            if comp.get("notes") is not None:
                raw_note = _s(comp.get("notes"), f"{cid}.notes").strip()
                if raw_note:
                    notes_parts.append(raw_note)
            if delivery_basis:
                notes_parts.append(f"delivery={delivery_basis}")
            if source_tier:
                notes_parts.append(f"tier={source_tier}")
            if price_tax_basis != "unspecified":
                notes_parts.append(f"tax_basis={price_tax_basis}")
            if disc_pct > 0:
                notes_parts.append(f"List {float(_q2(raw_unit_cost)):,.2f} less {float(_q4(disc_pct*Decimal('100'))):g}% disc")
            if inc_tax_pct > 0:
                rec_lbl = "stripped recoverable input VAT" if comp_tax_rec else "incl. non-creditable input VAT"
                notes_parts.append(f"{float(_q4(inc_tax_pct*Decimal('100'))):g}% tax ({rec_lbl})")
            if conv_mult != Decimal("1"):
                notes_parts.append(f"conv x{float(_q4(conv_mult)):g}")

            comp_results.append(
                {
                    "id": cid,
                    "pillar": comp_pillar,
                    "name": cname,
                    "category": category,
                    "delivery_basis": delivery_basis or "",
                    "source_tier": source_tier or "",
                    "price_tax_basis": price_tax_basis,
                    "unit": unit,
                    "cost_basis": cost_basis,
                    "basis_unit": basis_unit,
                    "raw_quantity_input": float(_q12(raw_qty)),
                    "eng_raw_quantity_input": float(_q12(eng_raw_qty)),
                    "conversion_multiplier": float(_q12(conv_mult)),
                    "net_qty_per_unit": float(effective_qty),
                    "net_qty_per_unit_exact": str(effective_qty),
                    "net_qty_display": float(_q4(effective_qty)),
                    "loss_mode": loss_mode,
                    "loss_multiplier": float(loss_mult),
                    "loss_multiplier_exact": str(loss_mult),
                    "loss_multiplier_display": float(_q4(loss_mult)),
                    "loss_breakdown": lb_meta,
                    "gross_qty_per_unit": float(gross_qty),
                    "raw_unit_cost_input": float(raw_unit_cost),
                    "raw_unit_cost_exact": str(raw_unit_cost),
                    "commercial_discount_pct": float(disc_pct),
                    "includes_tax_pct": float(inc_tax_pct),
                    "tax_recoverable": comp_tax_rec,
                    "unit_cost_native": float(effective_unit_cost),
                    "unit_cost_native_exact": str(effective_unit_cost),
                    "currency": currency,
                    "fx_rate": float(fx_rate),
                    "fx_rate_exact": str(fx_rate),
                    "cost_target": float(cost_target),
                    "cost_target_exact": str(cost_target),
                    "cost_per_engineering_unit": float(_q_dec(cost_target / eng_to_boq, cur_dec)) if eng_to_boq != Decimal("1") else float(_q_dec(cost_target, cur_dec)),
                    "embedded_recoverable_tax_target": float(emb_rec_target),
                    "embedded_non_recoverable_tax_target": float(emb_non_rec_target),
                    "confidence": conf,
                    "source_url": comp_source_url,
                    "as_of": as_of_str,
                    "notes": " | ".join(notes_parts),
                    "price_survey": {
                        "low_raw": float(_q4(resolved_bu["low_unit_cost"])),
                        "high_raw": float(_q4(resolved_bu["high_unit_cost"])),
                        "mean_raw": float(_q4(resolved_bu["mean_unit_cost"])),
                        "raw_quotes": raw_quotes_out,
                        "low_native_effective": float(_q4(eff_low)),
                        "high_native_effective": float(_q4(eff_high)),
                        "mean_native_effective": float(_q4(eff_mean)),
                        "quotes": eff_quotes,
                        "sample_count": len(eff_quotes),
                        "is_regulated_fixed": bool(resolved_bu["is_fixed"]),
                    },
                    "buildup": buildup_meta,
                }
            )

        # Percentage adders
        raw_adders = stage.get("percentage_adders")
        if raw_adders is None:
            adders_list: list[Any] = []
        elif not isinstance(raw_adders, list):
            raise ValidationError(f"Stage '{sid}' field 'percentage_adders' must be a list.")
        else:
            adders_list = raw_adders

        adder_results: list[dict[str, Any]] = []
        stage_adders_total = Decimal("0")
        for a_idx, adder in enumerate(adders_list, start=1):
            if not isinstance(adder, dict):
                raise ValidationError(f"Stage '{sid}' percentage_adders[{a_idx}] must be an object.")
            if "pct" not in adder or adder.get("pct") is None:
                raise ValidationError(f"Stage '{sid}' percentage_adders[{a_idx}] is missing required numeric 'pct'.")
            aname = _s(adder.get("name"), f"{sid}.percentage_adders[{a_idx}].name", "Percentage Adder").strip() or "Percentage Adder"
            adder_pillar = _parse_pillar(adder.get("pillar"), f"{sid}.{aname}.pillar") or stage_pillar
            if adder_pillar > 0:
                any_pillar_tagged = True
            pct = _d(adder.get("pct"), f"{sid}.{aname}.pct")
            if pct < 0 or pct > Decimal("2"):
                raise ValidationError(
                    f"Stage '{sid}' adder '{aname}' pct must be in [0, 2.0] (use 0.07 for 7%), got {pct}."
                )
            if pct > 0 and asker_role and _adder_embeds_asker_ohp(aname, actor, asker_role):
                raise ValidationError(
                    f"Direct-Cost-to-Asker violation in stage '{sid}': percentage adder '{aname}' embeds Asker's own OH&P/profit."
                )
            basis = _s(adder.get("basis"), f"{sid}.{aname}.basis", "stage_direct").strip() or "stage_direct"
            if basis not in VALID_BASIS:
                raise ValidationError(f"Stage '{sid}' adder '{aname}' invalid basis '{basis}'.")
            if basis == "cumulative_cost" and pct != 0:
                _assert_dag_dominator_for_cumulative(sid, f"adder '{aname}'")
            if basis == "stage_direct":
                base_amt = stage_direct_cost
            elif basis == "stage_total":
                base_amt = stage_direct_cost + stage_adders_total
            else:
                base_amt = running_net_cost + stage_direct_cost + stage_adders_total

            amount = _q_dec(base_amt * pct, calc_dec)
            conf = _s(adder.get("confidence"), f"{sid}.{aname}.confidence", "assumed").strip() or "assumed"
            if conf not in VALID_CONFIDENCE:
                raise ValidationError(f"Stage '{sid}' adder '{aname}' invalid confidence '{conf}'.")
            adder_url = _validate_source_url(adder.get("source_url"), f"{sid}.{aname}.source_url")
            adder_as_of, adder_dt = _validate_iso_date(adder.get("as_of"), f"{sid}.{aname}.as_of")

            stage_adders_total += amount
            total_adders += amount
            is_logistics_adder = (
                stage_type in ("logistics", "customs")
                or any(lkw in aname.lower() for lkw in _LOGISTICS_ADDER_KEYWORDS)
            )
            if is_logistics_adder:
                logistics_adders_total += amount
            else:
                other_adders_total += amount
            confidence_totals[conf] += amount
            check_staleness(f"{sid}_adder_{a_idx}", aname, adder_as_of, adder_dt, amount)
            record_source(f"{sname} / {aname}", adder_url, adder_as_of, conf)

            adder_results.append(
                {
                    "name": aname,
                    "pillar": adder_pillar,
                    "pct": float(pct),
                    "basis": basis,
                    "base_amount": float(_q_dec(base_amt, calc_dec)),
                    "amount_target": float(amount),
                    "amount_target_exact": str(amount),
                    "confidence": conf,
                    "source_url": adder_url,
                    "as_of": adder_as_of,
                }
            )

        stage_pre_margin = stage_direct_cost + stage_adders_total

        # Margin / Markup
        margin_cfg = stage.get("margin")
        margin_amount = Decimal("0")
        margin_info: dict[str, Any] | None = None
        if margin_cfg is not None:
            if not isinstance(margin_cfg, dict):
                raise ValidationError(f"Stage '{sid}' field 'margin' must be an object.")
            if margin_cfg and ("pct" not in margin_cfg or margin_cfg.get("pct") is None):
                raise ValidationError(f"Stage '{sid}' margin object is missing required numeric 'pct'.")
            m_pillar = _parse_pillar(margin_cfg.get("pillar"), f"{sid}.margin.pillar") or stage_margin_pillar or stage_pillar
            if m_pillar > 0:
                any_pillar_tagged = True
            mpct = _d(margin_cfg.get("pct"), f"{sid}.margin.pct", default=Decimal("0"))
            if mpct < 0:
                raise ValidationError(f"Stage '{sid}' margin pct cannot be negative: {mpct}")
            mmode = _s(margin_cfg.get("mode"), f"{sid}.margin.mode", "markup").strip() or "markup"
            if mmode not in VALID_MARGIN_MODES:
                raise ValidationError(f"Stage '{sid}' invalid margin mode '{mmode}'. Expected 'markup' or 'margin'.")
            mbasis = _s(margin_cfg.get("basis"), f"{sid}.margin.basis", "cumulative_cost").strip() or "cumulative_cost"
            if mbasis not in VALID_BASIS:
                raise ValidationError(f"Stage '{sid}' invalid margin basis '{mbasis}'.")
            mconf = _s(margin_cfg.get("confidence"), f"{sid}.margin.confidence", "benchmark").strip() or "benchmark"
            if mconf not in VALID_CONFIDENCE:
                raise ValidationError(f"Stage '{sid}' invalid margin confidence '{mconf}'.")
            m_url = _validate_source_url(margin_cfg.get("source_url"), f"{sid}.margin.source_url")
            m_as_of, m_dt = _validate_iso_date(margin_cfg.get("as_of"), f"{sid}.margin.as_of")

            # Validate pct bounds even when mbase == 0
            _compute_margin(Decimal("1"), mpct, mmode)

            if mpct > 0:
                if asker_role and _actor_matches_asker(actor, asker_role):
                    raise ValidationError(
                        f"Direct-Cost-to-Asker violation in stage '{sid}': actor '{actor}' matches "
                        f"project.asker_role ('{asker_role}'). Exclude the Asker's own OH&P/margin."
                    )
                if mbasis == "cumulative_cost":
                    _assert_dag_dominator_for_cumulative(sid, "margin")
                if mbasis == "stage_direct":
                    mbase = stage_direct_cost
                elif mbasis == "stage_total":
                    mbase = stage_pre_margin
                else:
                    mbase = running_net_cost + stage_pre_margin

                margin_amount = _q_dec(_compute_margin(mbase, mpct, mmode), calc_dec)
                confidence_totals[mconf] += margin_amount
                total_margins += margin_amount
                raw_mlbl = margin_cfg.get("label") if margin_cfg.get("label") is not None else margin_cfg.get("name")
                mlabel = _s(raw_mlbl, f"{sid}.margin.label", f"{actor} {mmode.title()}").strip() or f"{actor} {mmode.title()}"
                check_staleness(f"{sid}_margin", mlabel, m_as_of, m_dt, margin_amount)
                record_source(f"{sname} / {mlabel}", m_url, m_as_of, mconf)

                margin_info = {
                    "label": mlabel,
                    "pillar": m_pillar,
                    "mode": mmode,
                    "basis": mbasis,
                    "pct": float(mpct),
                    "base_amount": float(_q_dec(mbase, calc_dec)),
                    "amount_target": float(margin_amount),
                    "amount_target_exact": str(margin_amount),
                    "confidence": mconf,
                    "source_url": m_url,
                    "as_of": m_as_of,
                }

        # Stage-level Taxes (supports singular `tax` object or multi-item `taxes` list)
        raw_tax = stage.get("tax")
        raw_taxes = stage.get("taxes")
        if raw_tax is not None and not isinstance(raw_tax, dict):
            raise ValidationError(f"Stage '{sid}' field 'tax' must be an object.")
        if raw_taxes is not None:
            if not isinstance(raw_taxes, list):
                raise ValidationError(f"Stage '{sid}' field 'taxes' must be a list.")
            if raw_tax is not None and raw_taxes:
                raise ValidationError(f"Stage '{sid}' cannot specify both 'tax' and 'taxes'.")
            for ti, tx_item in enumerate(raw_taxes):
                if not isinstance(tx_item, dict):
                    raise ValidationError(f"Stage '{sid}' taxes[{ti}] must be an object.")
        tax_cfgs: list[dict[str, Any]] = []
        if raw_tax is not None:
            if raw_tax:
                tax_cfgs = [raw_tax]
        elif raw_taxes:
            tax_cfgs = [tx for tx in raw_taxes if tx]

        stage_rec_tax_total = Decimal("0")
        stage_non_rec_tax_total = Decimal("0")
        stage_has_own_rec_tax = False
        tax_infos: list[dict[str, Any]] = []
        for t_idx, tax_cfg in enumerate(tax_cfgs):
            if "pct" not in tax_cfg or tax_cfg.get("pct") is None:
                raise ValidationError(f"Stage '{sid}' tax object is missing required numeric 'pct'.")
            tpct = _d(tax_cfg.get("pct"), f"{sid}.tax[{t_idx}].pct", default=Decimal("0"))
            if tpct < 0 or tpct >= Decimal("1"):
                raise ValidationError(
                    f"Stage '{sid}' tax pct must be in [0, 1) (use 0.14 for 14%), got {tpct}."
                )
            tbasis = _s(tax_cfg.get("basis"), f"{sid}.tax[{t_idx}].basis", "cumulative_cost").strip() or "cumulative_cost"
            if tbasis not in VALID_BASIS:
                raise ValidationError(f"Stage '{sid}' invalid tax basis '{tbasis}'.")
            tax_recoverable = _b(tax_cfg.get("recoverable"), True, f"{sid}.tax[{t_idx}].recoverable")
            tconf = _s(tax_cfg.get("confidence"), f"{sid}.tax[{t_idx}].confidence", "official_index").strip() or "official_index"
            if tconf not in VALID_CONFIDENCE:
                raise ValidationError(f"Stage '{sid}' invalid tax confidence '{tconf}'.")
            t_url = _validate_source_url(tax_cfg.get("source_url"), f"{sid}.tax[{t_idx}].source_url")
            t_as_of, _ = _validate_iso_date(tax_cfg.get("as_of"), f"{sid}.tax[{t_idx}].as_of")
            raw_tlbl = tax_cfg.get("name") if tax_cfg.get("name") is not None else tax_cfg.get("label")
            tname = _s(raw_tlbl, f"{sid}.tax[{t_idx}].name", "Tax").strip() or "Tax"

            if tbasis == "stage_direct":
                tbase = stage_direct_cost
            elif tbasis == "stage_total":
                tbase = stage_pre_margin + margin_amount + stage_non_rec_tax_total
            else:
                tbase = running_net_cost + stage_pre_margin + margin_amount + stage_non_rec_tax_total

            if tpct == 0:
                has_explicit_zero_stage_tax = True
                if tax_recoverable:
                    stage_has_own_rec_tax = True
                    if tbasis == "cumulative_cost":
                        has_explicit_zero_cum_rec_tax = True
                record_source(f"{sname} / {tname}", t_url, t_as_of, tconf)
                tax_infos.append(
                    {
                        "name": tname,
                        "pct": 0.0,
                        "basis": tbasis,
                        "recoverable": tax_recoverable,
                        "base_amount": float(_q_dec(tbase, calc_dec)),
                        "amount_target": 0.0,
                        "amount_target_exact": "0",
                        "confidence": tconf,
                        "source_url": t_url,
                        "as_of": t_as_of,
                    }
                )
            else:
                if tbasis == "cumulative_cost":
                    _assert_dag_dominator_for_cumulative(sid, "tax")
                if tax_recoverable and tbasis == "cumulative_cost" and recoverable_stage_taxes:
                    raise ValidationError(
                        f"Multi-stage recoverable VAT double-counting in stage '{sid}': upstream stage "
                        f"'{recoverable_stage_taxes[0][0]}' already charges recoverable tax, so downstream "
                        "basis='cumulative_cost' recoverable tax would cascade VAT twice."
                    )
                if tax_recoverable and any(b == "cumulative_cost" for _, b, _, _ in recoverable_stage_taxes):
                    raise ValidationError(
                        f"Multi-stage recoverable VAT double-counting in stage '{sid}' after an upstream "
                        "cumulative_cost recoverable tax stage."
                    )

                tax_amount = _q_dec(tbase * tpct, calc_dec)
                if tax_recoverable:
                    stage_rec_tax_total += tax_amount
                    total_recoverable_tax += tax_amount
                    stage_has_own_rec_tax = True
                    recoverable_stage_taxes.append((sid, tbasis, tpct, tname))
                else:
                    stage_non_rec_tax_total += tax_amount
                    total_non_recoverable_tax += tax_amount
                    confidence_totals[tconf] += tax_amount
                    if tbasis == "cumulative_cost":
                        non_recoverable_cum_stage_taxes.append((sid, tpct))
                record_source(f"{sname} / {tname}", t_url, t_as_of, tconf)

                tax_infos.append(
                    {
                        "name": tname,
                        "pct": float(tpct),
                        "basis": tbasis,
                        "recoverable": tax_recoverable,
                        "base_amount": float(_q_dec(tbase, calc_dec)),
                        "amount_target": float(tax_amount),
                        "amount_target_exact": str(tax_amount),
                        "confidence": tconf,
                        "source_url": t_url,
                        "as_of": t_as_of,
                    }
                )

        tax_info: dict[str, Any] | None = tax_infos[0] if tax_infos else None
        stage_emb_rec_records.append((stage_emb_rec_input_tax, stage_has_own_rec_tax))
        stage_net_addition = stage_pre_margin + margin_amount + stage_non_rec_tax_total
        running_net_cost += stage_net_addition
        if running_net_cost < 0:
            raise ValidationError(f"Cumulative Direct Cost became negative ({running_net_cost}) at stage '{sid}'.")
        actor_totals[actor] = actor_totals.get(actor, Decimal("0")) + stage_net_addition

        stage_results.append(
            {
                "order": idx,
                "id": sid,
                "pillar": stage_pillar,
                "margin_pillar": stage_margin_pillar,
                "name": sname,
                "actor": actor,
                "stage_type": stage_type,
                "depends_on": list(deps_by_id[sid]),
                "metadata": metadata,
                "components": comp_results,
                "percentage_adders": adder_results,
                "margin": margin_info,
                "tax": tax_info,
                "taxes": tax_infos,
                "stage_direct_cost": float(_q_dec(stage_direct_cost, calc_dec)),
                "stage_adders_cost": float(_q_dec(stage_adders_total, calc_dec)),
                "stage_margin_cost": float(_q_dec(margin_amount, calc_dec)),
                "stage_non_recoverable_tax": float(_q_dec(stage_non_rec_tax_total, calc_dec)),
                "stage_recoverable_tax": float(_q_dec(stage_rec_tax_total, calc_dec)),
                "stage_net_addition": float(_q_dec(stage_net_addition, calc_dec)),
                "stage_net_addition_exact": str(stage_net_addition),
                "cumulative_net_cost": float(_q_dec(running_net_cost, calc_dec)),
            }
        )

    # Record & check staleness on used FX rates
    for fx_cur, (fx_url, fx_as_of, fx_dt) in validated_fx_meta.items():
        if fx_url or fx_as_of:
            record_source(f"FX Rate ({fx_cur} -> {target_currency})", fx_url, fx_as_of, "official_index")
        if fx_cur in used_fx_currencies:
            check_staleness(f"fx_{fx_cur}", f"FX Rate ({fx_cur} -> {target_currency})", fx_as_of, fx_dt, total_fx_exposed_direct)

    # Universal Bidirectional Fiscal-Accounting Symmetry Invariants
    # (Evaluated strictly on components with includes_tax_pct > 0):
    if taxed_input_records:
        # 1. Forward asymmetry: ALL taxed inputs marked non-recoverable (retained inside Direct Cost),
        # yet output tax claims recoverable=True. Permit legitimate dual-tax regimes (e.g. Canada BC 7%
        # non-recoverable provincial PST on materials + 5% recoverable federal GST on contract).
        if all(not is_rec for _, is_rec, _ in taxed_input_records) and recoverable_stage_taxes:
            max_in_tax = max(rate for rate, _, _ in taxed_input_records)
            out_tax = recoverable_stage_taxes[0][2]
            out_tax_name = recoverable_stage_taxes[0][3].lower()
            is_dual_tax_regime = (
                abs(max_in_tax - out_tax) >= Decimal("0.005")
                and (
                    "gst" in out_tax_name
                    or "federal" in out_tax_name
                    or any(tok in location_str.lower() for tok in ("canada", "british columbia", "manitoba", "saskatchewan", "bc"))
                )
            )
            if not is_dual_tax_regime:
                raise ValidationError(
                    f"Tax-regime creditability asymmetry: all formal taxed inputs have tax_recoverable=false "
                    f"(input rate {float(max_in_tax)*100:.2f}%), which is incompatible with recoverable=true output "
                    f"tax ({float(out_tax)*100:.2f}%). Under credit-invoice VAT set tax_recoverable=true on formal tax-invoiced "
                    "inputs; under non-creditable schedule/transitional tax set output tax recoverable=false."
                )
        # 2. Reverse asymmetry: One or more taxed inputs (includes_tax_pct > 0) strip recoverable input VAT,
        # while the contract output tax is a non-creditable cumulative schedule/transitional regime (recoverable=False).
        if non_recoverable_cum_stage_taxes and not recoverable_stage_taxes:
            rec_in_ids = [cid for _, is_rec, cid in taxed_input_records if is_rec]
            if rec_in_ids:
                out_sid, out_tax = non_recoverable_cum_stage_taxes[0]
                raise ValidationError(
                    f"Tax-regime creditability asymmetry: taxed input component(s) {rec_in_ids} set tax_recoverable=true "
                    f"(stripping input VAT), which is prohibited when stage '{out_sid}' applies a non-creditable "
                    f"output tax ({float(out_tax)*100:.2f}%, recoverable=false)."
                )

    final_net_unit_rate = running_net_cost
    has_cum_rec_stage_tax = any(b == "cumulative_cost" for _, b, _, _ in recoverable_stage_taxes)
    if has_cum_rec_stage_tax or has_explicit_zero_cum_rec_tax:
        uncovered_embedded_rec_input_tax = Decimal("0")
    else:
        uncovered_embedded_rec_input_tax = sum(
            (st_emb for st_emb, st_has_own in stage_emb_rec_records if not st_has_own),
            Decimal("0"),
        )
    effective_recoverable_cash_tax = total_recoverable_tax + uncovered_embedded_rec_input_tax
    final_gross_unit_rate = running_net_cost + effective_recoverable_cash_tax
    combined_non_rec_tax = total_non_recoverable_tax + total_embedded_non_rec_input_tax

    stage_exact_vals = [Decimal(st["stage_net_addition_exact"]) for st in stage_results]
    reconciled_stage_shares = _reconcile_shares_pct(stage_exact_vals, final_net_unit_rate)
    for st, sh_pct in zip(stage_results, reconciled_stage_shares):
        st["share_of_net_rate_pct"] = sh_pct

    actor_items = list(actor_totals.items())
    reconciled_actor_shares = _reconcile_shares_pct([v for _, v in actor_items], final_net_unit_rate)
    actor_waterfall: list[dict[str, Any]] = []
    for (actor_name, val), sh_pct in zip(actor_items, reconciled_actor_shares):
        actor_waterfall.append(
            {
                "actor": actor_name,
                "value_add_target": float(_q2(val)),
                "share_pct": sh_pct,
            }
        )

    conf_keys = ("verified_quote", "official_index", "benchmark", "assumed")
    conf_vals = [confidence_totals[k] for k in conf_keys]
    reconciled_conf_shares = _reconcile_shares_pct(conf_vals, final_net_unit_rate)
    confidence_shares: dict[str, Decimal] = {}
    confidence_summary: dict[str, Any] = {}
    for conf_key, cval, csh_pct in zip(conf_keys, conf_vals, reconciled_conf_shares):
        cshare = (cval / final_net_unit_rate) if final_net_unit_rate > 0 else Decimal("0")
        confidence_shares[conf_key] = cshare
        confidence_summary[conf_key] = {
            "amount_target": float(_q2(cval)),
            "share_pct": csh_pct,
        }

    aace_class = _classify_aace(confidence_shares, has_positive_cost=(final_net_unit_rate > 0))
    band = AACE_BANDS[aace_class]
    low_rate = _q2(final_net_unit_rate * (Decimal("1") + band["low_pct"]))
    high_rate = _q2(final_net_unit_rate * (Decimal("1") + band["high_pct"]))

    def _pct_of_net(val: Decimal) -> float:
        if final_net_unit_rate <= 0:
            return 0.0
        return float(_q4(val / final_net_unit_rate * Decimal("100")))

    mat_amt = category_totals["material"] + category_totals["consumable"]
    lab_amt = category_totals["labor"]
    eqp_amt = category_totals["equipment"]
    log_amt = category_totals["logistics"]
    log_and_customs_amt = log_amt + logistics_adders_total
    eng_amt = category_totals["energy"]
    sub_amt = category_totals["subcontract"]
    oth_amt = category_totals["other"] + other_adders_total

    disjoint_driver_amts = [
        mat_amt,
        lab_amt,
        eqp_amt,
        log_and_customs_amt,
        eng_amt,
        sub_amt,
        oth_amt,
        total_margins,
        combined_non_rec_tax,
    ]
    reconciled_driver_shares = _reconcile_shares_pct(disjoint_driver_amts, final_net_unit_rate)

    ratio_to_driver = {
        "material_and_consumables_share_pct": reconciled_driver_shares[0],
        "labor_share_pct": reconciled_driver_shares[1],
        "equipment_share_pct": reconciled_driver_shares[2],
        "logistics_and_customs_share_pct": reconciled_driver_shares[3],
        "energy_share_pct": reconciled_driver_shares[4],
        "subcontract_direct_share_pct": reconciled_driver_shares[5],
        "other_direct_share_pct": reconciled_driver_shares[6],
        "fixed_amortized_share_pct": _pct_of_net(total_fixed_amortized),
        "lump_sum_component_count": lump_sum_count,
        "fx_exposed_direct_share_pct": _pct_of_net(total_fx_exposed_direct),
        "upstream_margins_share_pct": reconciled_driver_shares[7],
        "non_recoverable_tax_leakage_share_pct": reconciled_driver_shares[8],
        "material_to_labor_ratio": (
            float(_q4(mat_amt / lab_amt)) if lab_amt > 0 else None
        ),
    }

    quote_check: dict[str, Any] | None = None
    quoted_raw = project.get("optional_quoted_unit_price")
    if quoted_raw is not None:
        quoted = _d(quoted_raw, "project.optional_quoted_unit_price")
        if quoted < 0:
            raise ValidationError("project.optional_quoted_unit_price cannot be negative.")
        variance_amt = quoted - final_net_unit_rate
        variance_pct = (variance_amt / final_net_unit_rate * Decimal("100")) if final_net_unit_rate > 0 else Decimal("0")
        ex_margin_floor = final_net_unit_rate - total_margins
        status = "WITHIN_BAND"
        if quoted < ex_margin_floor:
            status = "BELOW_DIRECT_FLOOR"
        elif quoted < low_rate:
            status = "BELOW_LOW_BAND"
        elif quoted > high_rate:
            status = "ABOVE_HIGH_BAND"
        quote_check = {
            "quoted_unit_price": float(_q2(quoted)),
            "should_cost_net_rate": float(_q2(final_net_unit_rate)),
            "variance_amount": float(_q2(variance_amt)),
            "variance_pct": float(_q2(variance_pct)),
            "direct_cost_floor_ex_margins": float(_q2(ex_margin_floor)),
            "status": status,
        }

    market_reconciliation: dict[str, Any] | None = None
    mkt_cfg = project.get("optional_market_reference_range")
    if mkt_cfg is not None:
        if not isinstance(mkt_cfg, dict):
            raise ValidationError("project.optional_market_reference_range must be an object.")
        if mkt_cfg.get("low") is None or mkt_cfg.get("high") is None:
            raise ValidationError("project.optional_market_reference_range requires numeric 'low' and 'high'.")
        m_low = _d(mkt_cfg.get("low"), "project.optional_market_reference_range.low")
        m_high = _d(mkt_cfg.get("high"), "project.optional_market_reference_range.high")
        if m_low < 0 or m_high <= 0 or m_low > m_high:
            raise ValidationError(
                f"Invalid market_reference_range [{m_low}, {m_high}]: require 0 <= low <= high and high > 0."
            )
        mkt_url = _validate_source_url(mkt_cfg.get("source_url"), "project.optional_market_reference_range.source_url")
        mkt_as_of, mkt_dt = _validate_iso_date(mkt_cfg.get("as_of"), "project.optional_market_reference_range.as_of")
        mkt_notes = _s(mkt_cfg.get("notes"), "project.optional_market_reference_range.notes", "")
        if mkt_url or mkt_as_of:
            record_source("Market Reality Reference Envelope", mkt_url, mkt_as_of, "benchmark")
        check_staleness("market_reference_range", "Market Reality Reference Envelope", mkt_as_of, mkt_dt, m_high)

        if final_net_unit_rate < m_low:
            m_status = "BELOW_MARKET_FLOOR"
            delta_to_band = float(_q2(final_net_unit_rate - m_low))
        elif final_net_unit_rate > m_high:
            m_status = "ABOVE_MARKET_CEILING"
            delta_to_band = float(_q2(final_net_unit_rate - m_high))
        else:
            m_status = "RECONCILED_WITHIN_MARKET"
            delta_to_band = 0.0

        span = m_high - m_low
        pos_pct = (
            float(_q2((final_net_unit_rate - m_low) / span * Decimal("100")))
            if span > 0
            else 50.0
        )
        market_reconciliation = {
            "market_low": float(_q2(m_low)),
            "market_high": float(_q2(m_high)),
            "derived_direct_cost": float(_q2(final_net_unit_rate)),
            "status": m_status,
            "delta_to_envelope": delta_to_band,
            "position_in_envelope_pct": pos_pct,
            "source_url": mkt_url,
            "as_of": mkt_as_of,
            "notes": mkt_notes,
        }

    # Cold-Eye Practitioner Diagnostics (AACE RP 31R-03)
    diagnostics: list[dict[str, Any]] = []

    if sub_cent_vanished_components:
        diagnostics.append(
            {
                "code": "SUB_CENT_UNIT_RATE_QUANTIZATION_WARNING",
                "severity": "warning",
                "components": sub_cent_vanished_components,
                "message": (
                    f"Component(s) {sub_cent_vanished_components} have positive unrounded cost (< 0.005 {target_currency}/{item_unit}) "
                    "that rounds to 0.00 per unit under 2-decimal currency quantization. Scale project item_unit (e.g., per ton "
                    "or per 100 units) or bundle sub-cent ancillaries so line-item value is preserved."
                ),
            }
        )

    # Check 1: Explicit dry-to-wet mortar consolidation under Hard Math Lock
    all_eval_comps = [c for st in stage_results for c in st["components"]]
    cement_comps = [
        c for c in all_eval_comps
        if c["category"] == "material"
        and (bool(re.search(r"\bcement\b", f"{c['id']} {c['name']}", flags=re.IGNORECASE)) or "أسمنت" in c["name"])
    ]
    sand_comps = [
        c for c in all_eval_comps
        if c["category"] == "material"
        and (bool(re.search(r"\bsand\b", f"{c['id']} {c['name']}", flags=re.IGNORECASE)) or "رمل" in c["name"])
    ]
    is_concrete_mix = any(ck in item_name.lower() for ck in ("خرسانة", "concrete")) or any(
        c["category"] == "material"
        and any(gk in f"{c['id']} {c['name']}".lower() for gk in ("gravel", "coarse", "crushed stone", "سن", "زلط"))
        for c in all_eval_comps
    )
    if cement_comps and sand_comps and (not is_concrete_mix) and final_net_unit_rate > 0:
        mortar_share = sum(c["cost_target"] for c in (cement_comps + sand_comps)) / float(final_net_unit_rate)
        # Thin mortar/plaster/bedding layers (sand net qty < 0.25 m3/unit, mortar >= 6% of item Direct Cost)
        if mortar_share >= 0.06 and max(c["net_qty_per_unit"] for c in sand_comps) < 0.25:
            if max(c["conversion_multiplier"] for c in (cement_comps + sand_comps)) < 1.20:
                diagnostics.append(
                    {
                        "code": "IMPLICIT_DRY_MORTAR_SHRINKAGE",
                        "severity": "warning",
                        "message": (
                            "Wet-mixed cement + sand mortar/plaster/bedding components have conversion_multiplier < 1.20. "
                            "Under Hard Math Lock, keep net geometric wet mortar volume in quantity_per_unit and set explicit "
                            "dry-to-wet void consolidation in conversion_multiplier (typically ~1.33) rather than pre-multiplying mentally."
                        ),
                    }
                )

    # Check 2a: Multi-stage margin over-stacking on published commercial lists
    positive_margin_stages = [st for st in stage_results if st.get("margin") and st["margin"]["pct"] > 0]
    if len(positive_margin_stages) >= 2 and ratio_to_driver["upstream_margins_share_pct"] > 6.5:
        has_published_lists = any(
            c.get("source_tier") in ("manufacturer_list", "official_bulletin", "retail_b2c")
            for c in all_eval_comps
        )
        if has_published_lists:
            diagnostics.append(
                {
                    "code": "STACKED_MULTI_STAGE_MARGINS_WARNING",
                    "severity": "warning",
                    "margin_stages": len(positive_margin_stages),
                    "upstream_margins_share_pct": ratio_to_driver["upstream_margins_share_pct"],
                    "message": (
                        f"{len(positive_margin_stages)} stages apply separate markups totaling "
                        f"{ratio_to_driver['upstream_margins_share_pct']:.1f}% of Direct Cost alongside published "
                        "list/bulletin prices that already embed producer/dealer margins. Apply a single specialist "
                        "subcontractor or conversion markup rather than stacking margins on every stage."
                    ),
                }
            )

    # Check 2b: Formal RMC / Rebar / Cement commercial bulletins missing embedded VAT strip
    is_zero_tax_jurisdiction = (
        has_explicit_zero_stage_tax
        and total_recoverable_tax == 0
        and total_non_recoverable_tax == 0
        and not taxed_input_records
    )
    _RAW_QUARRY_MINERAL_TOKENS = (
        "limestone",
        "quarry",
        "clinker",
        "gypsum",
        "bauxite",
        "ore",
        "حجر جيري",
        "محجر",
        "طفلة",
        "جبس",
        "كلنكر",
        "خامات",
    )
    unstripped_formal_bulk: list[str] = []
    if not is_zero_tax_jurisdiction:
        for st in stage_results:
            is_raw_stage = st["stage_type"] == "raw_material"
            for c in st["components"]:
                if (
                    c["category"] != "material"
                    or c["includes_tax_pct"] != 0.0
                    or c.get("price_tax_basis") == "ex_vat"
                ):
                    continue
                c_blob = f"{c['id']} {c['name']}".lower()
                if not (
                    bool(re.search(r"\b(?:rmc|ready-mix|rebar|cement)\b", c_blob))
                    or any(kw in c_blob for kw in ("خرسانة جاهزة", "حديد تسليح", "حديد عز", "أسمنت"))
                ):
                    continue
                if c.get("delivery_basis") == "quarry" or (
                    is_raw_stage and any(qkw in c_blob for qkw in _RAW_QUARRY_MINERAL_TOKENS)
                ):
                    continue
                unstripped_formal_bulk.append(c["id"])
    if unstripped_formal_bulk:
        diagnostics.append(
            {
                "code": "FORMAL_BULK_MISSING_VAT_STRIP_CHECK",
                "severity": "warning",
                "components": unstripped_formal_bulk,
                "message": (
                    f"Formal industrial material(s) {unstripped_formal_bulk} have includes_tax_pct=0.0 with unspecified tax basis. "
                    "Verify whether the source publishes VAT-inclusive rates (set includes_tax_pct and price_tax_basis='vat_inclusive' "
                    "to strip embedded VAT) or explicitly publishes ex-VAT rates (set price_tax_basis='ex_vat' with includes_tax_pct=0.0)."
                ),
            }
        )

    # Check 2b-bis: Explicit price_tax_basis contradicting includes_tax_pct
    contradictory_ex_vat: list[str] = []
    contradictory_vat_incl: list[str] = []
    for st in stage_results:
        for c in st["components"]:
            if c["cost_target"] <= 0:
                continue
            tb = c.get("price_tax_basis", "unspecified")
            if tb == "ex_vat" and c["includes_tax_pct"] > 0.0:
                contradictory_ex_vat.append(c["id"])
            elif tb == "vat_inclusive" and c["includes_tax_pct"] == 0.0 and not is_zero_tax_jurisdiction:
                contradictory_vat_incl.append(c["id"])
    if contradictory_ex_vat or contradictory_vat_incl:
        contradictory_all = contradictory_ex_vat + contradictory_vat_incl
        parts: list[str] = []
        if contradictory_ex_vat:
            parts.append(
                f"{contradictory_ex_vat} declare price_tax_basis='ex_vat' while includes_tax_pct > 0 (risk of double-stripping VAT)"
            )
        if contradictory_vat_incl:
            parts.append(
                f"{contradictory_vat_incl} declare price_tax_basis='vat_inclusive' while includes_tax_pct == 0.0 in a taxed jurisdiction"
            )
        diagnostics.append(
            {
                "code": "TAX_BASIS_CONTRADICTION",
                "severity": "warning",
                "components": contradictory_all,
                "message": "Contradictory component tax basis: " + "; ".join(parts) + ".",
            }
        )

    # Check 2c: Missing statutory output tax stage object
    # Skip false nudge when explicit 0% tax was declared or when self-performed Main Contractor
    # (0 upstream margins) already accounted for recoverable input VAT directly on bought-in materials.
    has_any_stage_tax = any(st.get("tax") is not None for st in stage_results) or has_explicit_zero_stage_tax
    if not has_any_stage_tax and not (total_embedded_rec_input_tax > 0 and total_margins == 0):
        diagnostics.append(
            {
                "code": "MISSING_STATUTORY_OUTPUT_TAX_CHECK",
                "severity": "warning",
                "message": (
                    "No stage attaches a statutory output 'tax' object. Attach the applicable statutory contracting "
                    "output tax on the final cumulative stage (e.g., recoverable=true credit-invoice contracting VAT "
                    "tracked outside Direct Cost, or recoverable=false non-creditable transitional/schedule tax retained "
                    "inside Direct Cost)."
                ),
            }
        )

    def _is_transitional_schedule_tax(tax_lbl: str, stage_lbl: str) -> bool:
        t_low = tax_lbl.lower()
        if re.search(r"\b(?:pst|rst|qst|hst|gst|stamp)\b", t_low) or any(
            skw in t_low
            for skw in (
                "provincial sales",
                "sales tax",
                "sales/use",
                "sales & use",
                "sales and use",
                "use tax",
                "retail sales",
                "دمغة",
            )
        ):
            return False
        st_clean = re.sub(r"\bschedule\s*\d+\b", "", stage_lbl.lower())
        combined = f"{t_low} {st_clean}"
        return any(
            tkw in combined
            for tkw in (
                "transitional",
                "schedule",
                "composite",
                "deemed",
                "legacy",
                "decree",
                "circular",
                "composition",
                "جدول",
                "انتقالي",
                "انتقالية",
                "مقطوعة",
                "مركبة",
                "قرار",
                "تعليمات",
                "مستمرة",
            )
        )

    # Check 3: Rounded integer non-recoverable transitional/schedule output tax check
    for st in stage_results:
        t_info = st.get("tax")
        if (
            t_info
            and (not t_info["recoverable"])
            and 0.0 < t_info["pct"] < 0.10
            and _is_transitional_schedule_tax(t_info["name"], st["name"])
        ):
            pct_100 = t_info["pct"] * 100.0
            if abs(pct_100 - round(pct_100)) < 1e-5:
                diagnostics.append(
                    {
                        "code": "ROUNDED_TRANSITIONAL_TAX_CHECK",
                        "severity": "warning",
                        "tax_pct": t_info["pct"],
                        "message": (
                            f"Non-recoverable output tax '{t_info['name']}' uses an integer-rounded rate ({pct_100:.2f}%). "
                            "Verify Implementing Ministerial Decrees / Tax Authority Executive Circulars for exact composite "
                            "statutory formulas (e.g., standard_vat_rate x deemed_taxable_ratio) rather than rounded summaries."
                        ),
                    }
                )

    # Check 4: Pre-divided discrete fixed callout / trip / day mobilization warning
    pre_divided_callouts = [
        c["id"]
        for c in all_eval_comps
        if c["cost_basis"] == "per_unit"
        and c["category"] in ("equipment", "logistics")
        and c["unit"].strip().lower() in ("trip", "trips", "callout", "lot", "shift", "test", "day", "days")
        and 0.0 < c["raw_quantity_input"] < 0.5
        and not (
            isinstance(c.get("buildup"), dict)
            and c["buildup"].get("type") in ("freight_trip", "equipment_productivity", "overtime_shift")
        )
    ]
    if pre_divided_callouts:
        diagnostics.append(
            {
                "code": "PRE_DIVIDED_FIXED_CALLOUT_WARNING",
                "severity": "warning",
                "components": pre_divided_callouts,
                "message": (
                    f"Component(s) {pre_divided_callouts} pre-divide discrete trip/callout/day setups into fractional "
                    "per_unit quantities (< 0.5). Set cost_basis='lump_sum_amortized' with discrete integer trip/day/lot "
                    "count in quantity_per_unit (e.g. 1.0 or 2.0) so live .xlsx/.html quantity scaling preserves 1/Q convexity."
                ),
            }
        )

    # Check 5: Dimensional specific-surface-area vs mass check for coatings on weight-denominated items
    if item_unit.strip().lower() in ("kg", "ton", "t", "tonne"):
        unit_mass_kg = 1.0 if item_unit.strip().lower() == "kg" else 1000.0
        heavy_coatings = [
            c["id"]
            for c in all_eval_comps
            if c["category"] in ("material", "consumable")
            and c["unit"].strip().lower() in ("kg", "l", "liter", "litre")
            and 0.025 < (c["net_qty_per_unit"] / unit_mass_kg) < 0.25
            and any(
                kw in f"{c['id']} {c['name']}".lower()
                for kw in ("paint", "primer", "coating", "بوية", "دهان", "سلاقون", "برايمر", "epoxy", "إيبوكسي")
            )
        ]
        if heavy_coatings:
            diagnostics.append(
                {
                    "code": "WEIGHT_BASIS_COATING_SPREAD_CHECK",
                    "severity": "warning",
                    "components": heavy_coatings,
                    "message": (
                        f"Coating/paint component(s) {heavy_coatings} exceed 0.025 kg/kg (25 kg liquid paint per ton of steel). "
                        "Verify dimensional units: multiply specific surface area (~0.03-0.04 m2/kg) by spread rate (~0.12-0.15 kg/m2/coat "
                        "= ~0.004-0.016 kg/kg) rather than entering m2/kg directly as kg_paint/kg_steel."
                    ),
                }
            )

    # Check 5b: Dimensional cladding sheet area-to-mass ratio on weight-denominated structural steel items
    is_hvac_duct_item = any(
        dk in item_name.lower()
        for dk in ("duct", "hvac", "gi sheet", "galvanized sheet", "insulation", "صاج", "دكت", "تكييف", "مجاري هواء")
    )
    if item_unit.strip().lower() in ("kg", "ton", "t", "tonne") and not is_hvac_duct_item:
        unit_mass_kg = 1.0 if item_unit.strip().lower() == "kg" else 1000.0
        excess_cladding_area = [
            c["id"]
            for c in all_eval_comps
            if c["category"] in ("material", "consumable")
            and c["unit"].strip().lower() in ("m2", "sqm", "m²")
            and (c["net_qty_per_unit"] / unit_mass_kg) > 0.08
            and not any(
                ik in f"{c['id']} {c['name']}".lower()
                for ik in ("insulation", "fiberglass", "rockwool", "duct", "عزل", "صوف", "صاج", "دكت")
            )
        ]
        if excess_cladding_area:
            diagnostics.append(
                {
                    "code": "WEIGHT_BASIS_CLADDING_AREA_RATIO_CHECK",
                    "severity": "warning",
                    "components": excess_cladding_area,
                    "message": (
                        f"Area-denominated cladding/sheeting component(s) {excess_cladding_area} exceed 0.08 m2 per kg of structural steel "
                        "(implying <12.5 kg/m2 structural frame mass). Typical structural steel canopies/frames weigh ~22-28 kg/m2 of roof area, "
                        "so bundled sheet cladding area per kg of structural steel is ~0.038-0.048 m2/kg (1 / frame_kg_per_m2)."
                    ),
                }
            )

    # Check 5c: Stick-system curtain wall aluminum framing mass check (>14.5 kg/m2 without unitized/double-skin spec)
    if item_unit.strip().lower() in ("m2", "sqm", "m²") and not any(
        uw in item_name.lower() for uw in ("unitized", "double-skin", "double skin", "يونيتايزد")
    ):
        al_mass_kg = 0.0
        for c in all_eval_comps:
            if c["category"] == "material" and any(
                kw in f"{c['id']} {c['name']}".lower()
                for kw in ("billet", "بيليت", "سلندرات", "aluminum profile", "قطاعات ألومنيوم")
            ):
                u_low = c["unit"].strip().lower()
                if u_low == "kg":
                    al_mass_kg = max(al_mass_kg, c["net_qty_per_unit"])
                elif u_low in ("t", "ton", "tonne", "mt"):
                    al_mass_kg = max(al_mass_kg, c["net_qty_per_unit"] * 1000.0)
        if al_mass_kg > 14.0:
            diagnostics.append(
                {
                    "code": "CURTAIN_WALL_ALUMINUM_MASS_CHECK",
                    "severity": "warning",
                    "aluminum_net_kg_per_m2": round(al_mass_kg, 2),
                    "message": (
                        f"Stick-system facade aluminum billet/profile net mass is {al_mass_kg:.2f} kg/m2 (>14.0 kg/m2). "
                        "Standard 50-60 mm stick curtain walls use ~10.5-13.5 kg/m2 net aluminum (even at 6-8 m double-height mullions); "
                        ">15 kg/m2 belongs to heavy unitized/double-skin facades."
                    ),
                }
            )

    # Check 5d: Duplicate freight trip on 100% site_delivered materials
    priced_materials = [c for c in all_eval_comps if c["category"] == "material" and c["cost_target"] > 0]
    if (
        priced_materials
        and all(c.get("delivery_basis") == "site_delivered" for c in priced_materials)
        and log_amt > 0
    ):
        diagnostics.append(
            {
                "code": "SITE_DELIVERED_DUPLICATE_FREIGHT_WARNING",
                "severity": "warning",
                "logistics_per_unit": float(_q2(log_amt)),
                "message": (
                    f"100% of material components are tagged delivery_basis='site_delivered', yet separate logistics/freight "
                    f"({float(_q2(log_amt)):,.2f} {target_currency}/{item_unit}) is added on top. Remove duplicate transport or "
                    "re-tag ex-works/quarry materials accurately."
                ),
            }
        )

    # Check 5e: Separate RC formwork depreciation + turnkey formwork-inclusive concrete labor overlap
    if item_unit.strip().lower() in ("m3", "m³"):
        has_rebar = any(
            kw in f"{c['id']} {c['name']}".lower()
            for c in all_eval_comps
            for kw in ("rebar", "حديد تسليح")
        )
        formwork_mat_cost = sum(
            c["cost_target"]
            for c in all_eval_comps
            if c["category"] in ("material", "consumable")
            and any(kw in f"{c['id']} {c['name']}".lower() for kw in ("formwork", "shuttering", "timber", "شدة", "خشب"))
        )
        if (
            has_rebar
            and final_net_unit_rate > 0
            and (formwork_mat_cost / float(final_net_unit_rate)) >= 0.035
            and ratio_to_driver["labor_share_pct"] > 10.5
        ):
            diagnostics.append(
                {
                    "code": "FORMWORK_AND_TURNKEY_LABOR_OVERLAP_CHECK",
                    "severity": "warning",
                    "formwork_cost": round(formwork_mat_cost, 2),
                    "labor_share_pct": ratio_to_driver["labor_share_pct"],
                    "message": (
                        f"Separate formwork timber depreciation ({formwork_mat_cost:,.2f} {target_currency}/m3) AND high concrete "
                        f"crew labor ({ratio_to_driver['labor_share_pct']:.1f}% of Direct Cost) are both priced on an RC pour. "
                        "When shuttering wood and plant are itemized separately, use labor-only ('مصنعية يد فقط') crew rates rather than "
                        "turnkey formwork-inclusive subcontractor rates."
                    ),
                }
            )

    # Check 5f: Nominal vs. actual shrunk commercial brick dimensions & manual masonry labor share
    if item_unit.strip().lower() in ("m2", "sqm", "m²") and any(
        mk in item_name.lower() for mk in ("طوب", "مباني", "brick", "masonry")
    ) and not any(bk in item_name.lower() for bk in ("بلوك", "block", "20x20x40", "20×20×40")):
        brick_mat_comps = [
            c for c in all_eval_comps
            if c["category"] == "material"
            and any(bk in f"{c['id']} {c['name']} {c['unit']}".lower() for bk in ("brick", "طوب", "ألف", "1000"))
        ]
        if brick_mat_comps:
            max_bricks_m2 = max(
                (c["net_qty_per_unit"] * 1000.0 if c["net_qty_per_unit"] < 1.0 else c["net_qty_per_unit"])
                for c in brick_mat_comps
            )
            if 45.0 <= max_bricks_m2 < 64.0 and any(
                hk in item_name.lower() for hk in ("نصف طوبة", "نص طوبة", "half-brick", "half brick", "12 سم", "10 سم")
            ):
                diagnostics.append(
                    {
                        "code": "NOMINAL_VS_COMMERCIAL_BRICK_FORMAT_CHECK",
                        "severity": "warning",
                        "bricks_per_m2": round(max_bricks_m2, 2),
                        "message": (
                            f"Half-brick wall uses {max_bricks_m2:.1f} bricks/m2 (textbook nominal 25x12x6 / 24x11x6 count). "
                            "In markets where commercial kiln bricks are shrunk (e.g., actual commercial format 20x10x6 cm = "
                            "~66-68 bricks/m2 net), nominal counts under-estimate brick & mortar quantities by ~20%. Verify and "
                            "name actual commercial dimensions (e.g. 20x10x6 cm, 0.068 thousand/m2), and note that commercial "
                            "clay brick kiln truckloads are typically quoted cash Excl. VAT (includes_tax_pct=0.0)."
                        ),
                    }
                )
        if ratio_to_driver["labor_share_pct"] < 16.0:
            diagnostics.append(
                {
                    "code": "MANUAL_MASONRY_LOW_LABOR_SHARE_CHECK",
                    "severity": "warning",
                    "labor_share_pct": ratio_to_driver["labor_share_pct"],
                    "message": (
                        f"Manual masonry labor share is only {ratio_to_driver['labor_share_pct']:.1f}% (<16% of Direct Cost). "
                        "Bare brick-only piecework omits mortar mixing, upper-floor material hoisting, bundled RC lintel "
                        "carpentry/rebar/pouring, and wall-tie installation (~18%-28% labor share)."
                    ),
                }
            )

    # Check 5g: Bundled perimeter skirting gross tile area check on flooring items
    if item_unit.strip().lower() in ("m2", "sqm", "m²") and any(
        sk in item_name.lower() for sk in ("وزرات", "وزرة", "skirting")
    ) and any(tk in item_name.lower() for tk in ("سيراميك", "بورسلين", "رخام", "بلاط", "ceramic", "porcelain", "tile")):
        tile_mat_comps = [
            c for c in all_eval_comps
            if c["category"] == "material"
            and c["unit"].strip().lower() in ("m2", "sqm", "m²")
            and any(tk in f"{c['id']} {c['name']}".lower() for tk in ("سيراميك", "بورسلين", "رخام", "بلاط", "tile", "ceramic", "porcelain"))
        ]
        if tile_mat_comps:
            max_tile_gross = max(c["gross_qty_per_unit"] for c in tile_mat_comps)
            if max_tile_gross < 1.14:
                diagnostics.append(
                    {
                        "code": "BUNDLED_SKIRTING_GROSS_AREA_CHECK",
                        "severity": "warning",
                        "gross_tile_m2_per_m2": round(max_tile_gross, 4),
                        "message": (
                            f"Flooring item bundles perimeter skirting ('وزرات محملة'), yet gross tile area is only "
                            f"{max_tile_gross:.3f} m2/m2 (<1.14). Typical architectural rooms add ~0.09-0.10 m2/m2 perimeter "
                            "skirting (conversion_multiplier ~1.10) plus ~5-6% tile & skirting rip-cutting waste (~1.15-1.16 gross m2/m2)."
                        ),
                    }
                )

    # Check 5h: Transitional / composite non-recoverable statutory tax missing Law/Decree number citation
    for st in stage_results:
        t_info = st.get("tax")
        if (
            t_info
            and (not t_info["recoverable"])
            and 0.0 < t_info["pct"] < 0.10
            and _is_transitional_schedule_tax(t_info["name"], st["name"])
        ):
            has_statute_citation = bool(
                re.search(r"(?:قانون|قرار|law|decree|circular|تعليمات)[^0-9]{0,35}\b\d{2,4}\b", t_info["name"], flags=re.IGNORECASE)
            )
            if not has_statute_citation:
                diagnostics.append(
                    {
                        "code": "STATUTORY_TAX_MISSING_DECREE_CITATION",
                        "severity": "warning",
                        "tax_name": t_info["name"],
                        "message": (
                            f"Transitional/composite non-recoverable tax '{t_info['name']}' omits the enacting Law or "
                            "Implementing Ministerial Decree number. Cite the exact statutory Law/Decree number in tax.name "
                            "(e.g., 'Ministerial Decree No. 418 of 2025 - 5.04% non-creditable')."
                        ),
                    }
                )

    # Check 5j: AACE RP 56R-08 Class 3 grounding threshold (>25% ungrounded 'assumed' share degrades estimate to Class 4/5)
    if confidence_summary["assumed"]["share_pct"] > 25.0:
        diagnostics.append(
            {
                "code": "HIGH_ASSUMED_COST_SHARE_WARNING",
                "severity": "warning",
                "assumed_share_pct": confidence_summary["assumed"]["share_pct"],
                "message": (
                    f"Ungrounded 'assumed' components account for {confidence_summary['assumed']['share_pct']:.1f}% of Direct Cost "
                    "(>25% AACE Class 3 threshold). Ground major haulage, equipment rental, or workmanship rates in published "
                    "B2B benchmarks (confidence='benchmark' / source_tier='b2b_wholesale' with verified market URLs) to achieve AACE Class 1-3."
                ),
            }
        )

    # Check 5i: Specialist warranty envelope trade (curtain wall / torch membrane + flood test) missing subcontractor package margin
    if _actor_matches_asker("Main Contractor", asker_role) and total_margins == 0:
        is_specialist_facade = any(
            fk in item_name.lower() for fk in ("curtain wall", "كرتن وول", "واجهة زجاجية", "structural glazing")
        )
        is_warranty_membrane = any(
            wk in item_name.lower() for wk in ("ممبرين", "لفائف البيتومين", "membrane")
        ) and any(tk in item_name.lower() for tk in ("غمر", "flood test", "48 ساعة", "48h"))
        if is_specialist_facade or is_warranty_membrane:
            trade_lbl = "architectural curtain-wall facade" if is_specialist_facade else "warranty torch-membrane waterproofing"
            rec_pct = "13%-16%" if is_specialist_facade else "9%-12%"
            diagnostics.append(
                {
                    "code": "SPECIALIST_TRADE_ZERO_SUBCONTRACTOR_MARGIN_CHECK",
                    "severity": "warning",
                    "trade": trade_lbl,
                    "message": (
                        f"Specialist {trade_lbl} package is decomposed into raw materials + crew labor with 0.0% upstream "
                        f"subcontractor markup for asker_role='{asker_role}'. Main Contractors procure {trade_lbl} packages "
                        f"from specialist warranty-bearing subcontractors; apply a single specialist subcontractor stage margin "
                        f"(typically ~{rec_pct} on cumulative_cost, actor='Specialist Subcontractor')."
                    ),
                }
            )

    # Check 6: Small-batch fractional quarry haulage below minimum single tipper dispatch
    has_quarry_mat = any(c.get("delivery_basis") == "quarry" and c["cost_target"] > 0 for c in all_eval_comps)
    if has_quarry_mat and log_amt > 0 and lump_sum_count == 0 and final_net_unit_rate > 0:
        min_tipper_threshold = Decimal("1200") if target_currency == "EGP" else Decimal("0")
        is_tiny_project_haul = (
            (min_tipper_threshold > 0 and (log_amt * analysis_qty) < min_tipper_threshold)
            or (
                min_tipper_threshold == 0
                and analysis_qty <= Decimal("15")
                and (log_amt / final_net_unit_rate) < Decimal("0.015")
            )
        )
        if is_tiny_project_haul:
            diagnostics.append(
                {
                    "code": "SMALL_BATCH_FRACTIONAL_HAULAGE_CHECK",
                    "severity": "warning",
                    "total_project_logistics": float(_q_dec(log_amt * analysis_qty, cur_dec)),
                    "message": (
                        f"Total project quarry haulage across {float(analysis_qty):g} {item_unit} is only "
                        f"{float(_q_dec(log_amt * analysis_qty, cur_dec)):,.{cur_dec}f} {target_currency} (with 0 lump_sum_amortized truck trips). "
                        "Small batches cannot hire a tipper truck at fractional semi-trailer m3 rates; model discrete tipper trip(s) "
                        "via cost_basis='lump_sum_amortized' plus site offloading/vertical hoisting."
                    ),
                }
            )

    # Check 6b: Small concrete pour (<=25 m3) missing discrete lump_sum_amortized mobilization/callout lots
    is_concrete_pour_item = any(
        ck in item_name.lower()
        for ck in ("خرسانة", "concrete", "footing", "slab", "raft", "column", "blinding", "grout", "screed", "صب", "أساسات", "قواعد", "بلاطة", "أعمدة")
    )
    if (
        is_concrete_pour_item
        and item_unit.strip().lower() in ("m3", "m³", "م3")
        and Decimal("0") < analysis_qty <= Decimal("25")
        and (lump_sum_count == 0 or ratio_to_driver["fixed_amortized_share_pct"] < 4.0)
    ):
        diagnostics.append(
            {
                "code": "SMALL_POUR_MISSING_LUMP_SUM_MOBILIZATION_CHECK",
                "severity": "warning",
                "analysis_quantity": float(_q2(analysis_qty)),
                "lump_sum_count": lump_sum_count,
                "fixed_amortized_share_pct": ratio_to_driver["fixed_amortized_share_pct"],
                "message": (
                    f"Small concrete pour ({float(analysis_qty):g} {item_unit} <= 25 m3) models {lump_sum_count} "
                    f"lump_sum_amortized lots ({ratio_to_driver['fixed_amortized_share_pct']:.1f}% fixed share). "
                    "Small isolated pours cannot procure fractional semi-trailer haulage or fractional mixer/pump hours: "
                    "model discrete full-load truck/shuttle trips (e.g., cement/timber-shuttering delivery/return truck, "
                    "aggregate tipper trips, or concrete boom-pump minimum callout) and full-day drum-mixer/crew day-lots "
                    "via cost_basis='lump_sum_amortized', plus 4-sided isolated footing perimeter shuttering (~3.0-3.5 m2/m3)."
                ),
            }
        )

    # Check 6c: Roll-denominated sheet/membrane double-counting lap allowance in both quantity_per_unit and losses_pct
    if item_unit.strip().lower() in ("m2", "sqm", "m²", "م2"):
        double_lap_rolls = [
            c["id"]
            for c in all_eval_comps
            if c["category"] == "material"
            and any(rk in c["unit"].strip().lower() for rk in ("roll", "rolls", "لفة", "لفات"))
            and c["gross_qty_per_unit"] > 0.123
            and c["net_qty_per_unit"] > 0.102
            and c["loss_multiplier"] > 1.07
        ]
        if double_lap_rolls:
            diagnostics.append(
                {
                    "code": "SHEET_MEMBRANE_DOUBLE_OVERLAP_CHECK",
                    "severity": "warning",
                    "components": double_lap_rolls,
                    "message": (
                        f"Roll-denominated sheet/membrane component(s) {double_lap_rolls} exceed 0.123 gross rolls/m2 by "
                        "double-counting lap allowance in both quantity_per_unit (>0.102) and losses_pct (>7%). For standard "
                        "1x10 m (10 m2) rolls, enter 0.10 roll/m2 flat ratio in quantity_per_unit and place overlap + 25cm "
                        "upstand geometry once in conversion_multiplier (~1.18-1.22, gross <= 0.122 rolls/m2)."
                    ),
                }
            )
        if any(uk in item_name.lower() for uk in ("وزرات", "وزرة", "upstand", "skirting", "parapet")):
            under_lap_rolls = [
                c["id"]
                for c in all_eval_comps
                if c["category"] == "material"
                and any(rk in c["unit"].strip().lower() for rk in ("roll", "rolls", "لفة", "لفات"))
                and 0.05 <= c["gross_qty_per_unit"] < 0.118
            ]
            if under_lap_rolls:
                diagnostics.append(
                    {
                        "code": "SHEET_MEMBRANE_UNDER_LAP_CHECK",
                        "severity": "warning",
                        "components": under_lap_rolls,
                        "message": (
                            f"Roll-denominated membrane component(s) {under_lap_rolls} have gross_qty_per_unit < 0.118 rolls/m2 "
                            "despite bundled perimeter upstands/skirtings. A 1x10 m roll yields ~8.865 m2 net after 10cm side / "
                            "15cm end laps (~1.128x), plus ~8-12% perimeter upstands (~0.120-0.122 gross rolls/m2)."
                        ),
                    }
                )

    # Check 6e: False VAT stripping on ex-VAT primary smelter billets or informal kiln clay bricks
    false_vat_strip_primary = [
        c["id"]
        for c in all_eval_comps
        if c["category"] == "material"
        and c["includes_tax_pct"] > 0.0
        and c.get("price_tax_basis") != "vat_inclusive"
        and any(
            pk in f"{c['id']} {c['name']}".lower()
            for pk in ("billet", "بيليت", "سلندرات", "طوب طفلي", "clay brick", "red brick", "طوب أحمر")
        )
    ]
    if false_vat_strip_primary:
        diagnostics.append(
            {
                "code": "PRIMARY_SMELTER_OR_KILN_FALSE_VAT_STRIP_CHECK",
                "severity": "warning",
                "components": false_vat_strip_primary,
                "message": (
                    f"Component(s) {false_vat_strip_primary} set includes_tax_pct > 0 on primary aluminum smelter billets "
                    "or clay kiln bricks without price_tax_basis='vat_inclusive'. Verify whether the source quotes Excl. VAT "
                    "(set includes_tax_pct=0.0 and price_tax_basis='ex_vat') or confirms VAT-inclusive pricing (set price_tax_basis='vat_inclusive')."
                ),
            }
        )

    # Check 6d: Single-SKU B2C e-commerce '/product/' webshop page tagged as B2B wholesale or manufacturer official price list
    ecommerce_sku_as_b2b = [
        c["id"]
        for c in all_eval_comps
        if c["category"] == "material"
        and final_net_unit_rate > 0
        and (c["cost_target"] / float(final_net_unit_rate)) >= 0.05
        and c.get("source_tier") in ("manufacturer_list", "official_bulletin", "b2b_wholesale")
        and c.get("commercial_discount_pct", 0.0) < 0.10
        and (
            bool(re.search(r"/(?:ar/|en/)?products?/(?!ProductFeatures)[a-z0-9_%-]{4,}", c.get("source_url") or "", flags=re.IGNORECASE))
            or "product.php" in (c.get("source_url") or "").lower()
        )
    ]
    if ecommerce_sku_as_b2b:
        diagnostics.append(
            {
                "code": "ECOMMERCE_PRODUCT_PAGE_AS_LIST_PRICE_CHECK",
                "severity": "warning",
                "components": ecommerce_sku_as_b2b,
                "message": (
                    f"Component(s) {ecommerce_sku_as_b2b} cite a single-SKU e-commerce '/product/' webshop page while "
                    "tagged as B2B/manufacturer list pricing. Online retail '/product/' pages for cut-by-the-meter cables, "
                    "single waterproofing rolls, or pails typically add a +15%-25% B2C retail cut markup over the "
                    "manufacturer's official published price-list table ('قائمة الأسعار الرسمية' / '/pricelist'). Locate the "
                    "official manufacturer price-list table (with order-sized B2B list discount, e.g., 2%-4% on <500 m cable "
                    "runs) or apply a 15%-20% B2B trade discount off the B2C '/product/' webshop price."
                ),
            }
        )

    if ratio_to_driver["fixed_amortized_share_pct"] >= 15.0:
        diagnostics.append(
            {
                "code": "SMALL_BATCH_FIXED_COST_DOMINANCE",
                "severity": "warning",
                "metric_pct": ratio_to_driver["fixed_amortized_share_pct"],
                "message": (
                    f"Fixed/amortized setup & callout costs represent {ratio_to_driver['fixed_amortized_share_pct']:.1f}% "
                    f"of Direct Cost across {float(analysis_qty):g} {item_unit}. Check method-crossover alternatives."
                ),
            }
        )
    if lump_sum_count >= 4 and ratio_to_driver["fixed_amortized_share_pct"] >= 20.0:
        diagnostics.append(
            {
                "code": "LUMP_SUM_STACKING_WARNING",
                "severity": "warning",
                "lump_sum_count": lump_sum_count,
                "metric_pct": ratio_to_driver["fixed_amortized_share_pct"],
                "message": (
                    f"{lump_sum_count} separate lump_sum_amortized lots stack to {ratio_to_driver['fixed_amortized_share_pct']:.1f}% "
                    "of Direct Cost. Verify sequential crew tasks are bundled rather than double-counted as separate full-day callouts."
                ),
            }
        )
    if unhauled_origin_materials and log_and_customs_amt == 0:
        diagnostics.append(
            {
                "code": "MISSING_LAST_MILE_HAULAGE",
                "severity": "warning",
                "components": unhauled_origin_materials,
                "message": (
                    f"Material(s) {unhauled_origin_materials} use origin/provincial pricing (ex_works/quarry/regional_wholesale/fob) "
                    "with 0.00 logistics/freight cost in the graph. Add last-mile haulage to the project city or use site-delivered quotes."
                ),
            }
        )
    if retail_unstripped_components and total_recoverable_tax > 0:
        diagnostics.append(
            {
                "code": "RETAIL_B2C_MISSING_EMBEDDED_TAX_STRIP",
                "severity": "warning",
                "components": retail_unstripped_components,
                "message": (
                    f"Component(s) {retail_unstripped_components} are tagged source_tier='retail_b2c' with includes_tax_pct=0.0 "
                    "in a VAT-recoverable contract. B2C retail quotes typically include VAT; verify and set includes_tax_pct to avoid double-taxing."
                ),
            }
        )
    if non_mean_components:
        diagnostics.append(
            {
                "code": "NON_MEAN_MARKET_QUOTE_CHECK",
                "severity": "warning",
                "components": non_mean_components,
                "message": (
                    f"Component(s) {non_mean_components} specify a unit_cost that deviates from the arithmetic mean "
                    "of their surveyed market_quotes / price_range. Omit unit_cost (or set it to the exact arithmetic mean) "
                    "so calculations strictly use the market range mean rather than minimum or maximum quotes."
                ),
            }
        )
    if strict_primary_buildup and assumed_positive_components:
        diagnostics.append(
            {
                "code": "UNSOURCED_ASSUMED_INPUT_CHECK",
                "severity": "warning",
                "components": assumed_positive_components,
                "message": (
                    f"Component(s) {assumed_positive_components} use ungrounded confidence='assumed'. "
                    "Every primary input must be backed by a verified quote, official index, or published engineering benchmark."
                ),
            }
        )

    enforce_six_pillars_active = bool(enforce_six_pillars or any_pillar_tagged)
    if enforce_six_pillars_active:
        pos_comps = [c for c in all_eval_comps if c["cost_target"] > 0]
        origin_mat_objs = [
            c
            for c in pos_comps
            if c["category"] in ("material", "consumable")
            and c.get("delivery_basis") in ("ex_works", "ex_factory", "quarry", "warehouse", "regional_wholesale", "fob")
        ]
        freight_comps = [
            c
            for c in pos_comps
            if c["category"] == "logistics"
            or (isinstance(c.get("buildup"), dict) and c["buildup"].get("type") == "freight_trip")
        ]
        missing_freight_ids: list[str] = []
        if origin_mat_objs and not freight_comps and logistics_adders_total == 0:
            missing_freight_ids = [c["id"] for c in origin_mat_objs]
        else:
            ex_factory_cements = [
                c["id"]
                for c in origin_mat_objs
                if c.get("delivery_basis") in ("ex_factory", "ex_works")
                and ("أسمنت" in c["name"] or "cement" in f"{c['id']} {c['name']}".lower())
            ]
            if ex_factory_cements:
                has_cement_freight = any(
                    any(kw in f"{fc['id']} {fc['name']}".lower() for kw in ("أسمنت", "سيلو", "cement", "silo", "bulk"))
                    for fc in freight_comps
                )
                if not has_cement_freight:
                    missing_freight_ids = ex_factory_cements
        if missing_freight_ids:
            diagnostics.append(
                {
                    "code": "EX_WORKS_MISSING_FREIGHT_CHECK",
                    "severity": "warning",
                    "components": missing_freight_ids,
                    "message": (
                        f"Origin-priced material(s) {missing_freight_ids} (ex_factory/ex_works/quarry/warehouse) "
                        "lack an explicit freight_trip or logistics haulage build-up."
                    ),
                }
            )

        mat_or_cons = [c for c in pos_comps if c["category"] in ("material", "consumable")]
        if mat_or_cons:
            has_handling = any(
                (isinstance(c.get("buildup"), dict) and c["buildup"].get("type") == "freight_trip" and float(c["buildup"].get("unloading_cost_per_trip", 0.0)) > 0)
                or any(
                    hkw in f"{c['id']} {c['name']}".lower()
                    for hkw in (
                        "تعتيق",
                        "تشوين",
                        "تنزيل",
                        "مناولة",
                        "توزيع",
                        "بواقي",
                        "unload",
                        "offload",
                        "stacking",
                        "handling",
                        "distribution",
                        "hopper",
                        "washout",
                    )
                )
                for c in pos_comps
            )
            if not has_handling:
                diagnostics.append(
                    {
                        "code": "MISSING_SITE_HANDLING_CHECK",
                        "severity": "warning",
                        "message": (
                            "Material delivery is modeled without explicit site unloading, stacking, or horizontal/vertical "
                            "distribution (Pillar 1). Add a site handling crew/trip or unloading_cost_per_trip."
                        ),
                    }
                )

        crew_labor_comps = [
            c
            for c in pos_comps
            if c["category"] == "labor"
            and isinstance(c.get("buildup"), dict)
            and c["buildup"].get("type") == "crew_productivity"
        ]
        if crew_labor_comps:
            has_burden_allowance = any(
                (isinstance(c.get("buildup"), dict) and c["buildup"].get("type") == "worker_allowance")
                or any(
                    bkw in f"{c['id']} {c['name']}".lower()
                    for bkw in (
                        "سكن",
                        "مبيت",
                        "مواصلات",
                        "باص",
                        "ميكروباص",
                        "إعاشة",
                        "وجب",
                        "مياه شرب",
                        "مهمات",
                        "سلامة",
                        "housing",
                        "accommodation",
                        "transport",
                        "shuttle",
                        "bus",
                        "subsistence",
                        "meal",
                        "allowance",
                        "ppe",
                    )
                )
                for c in pos_comps
            )
            has_site_hours = any(
                (isinstance(c["buildup"].get("site_hours"), dict) and c["buildup"]["site_hours"].get("net_productive_hours", 8.0) < c["buildup"]["site_hours"].get("paid_shift_hours", 8.0))
                or float(c["buildup"].get("site_factor", 1.0)) > 1.0
                for c in crew_labor_comps
            )
            if not has_burden_allowance or not has_site_hours:
                missing_parts: list[str] = []
                if not has_burden_allowance:
                    missing_parts.append("worker_allowance burden (housing, transport, meals/water, PPE/hand tools)")
                if not has_site_hours:
                    missing_parts.append("site_hours productive efficiency factor (paid_shift_hours vs. net_productive_hours)")
                diagnostics.append(
                    {
                        "code": "BARE_WAGE_MISSING_BURDEN_CHECK",
                        "severity": "warning",
                        "components": [c["id"] for c in crew_labor_comps],
                        "message": (
                            f"Crew labor component(s) {[c['id'] for c in crew_labor_comps]} model bare daily shift wages without "
                            + " and ".join(missing_parts)
                            + " (Pillar 4)."
                        ),
                    }
                )

        has_pos_mat = any(c["category"] == "material" for c in pos_comps)
        has_pos_lab = any(c["category"] == "labor" for c in pos_comps)
        if has_pos_mat and has_pos_lab:
            has_p2 = any(c.get("pillar") == 2 or c["category"] == "consumable" for c in pos_comps)
            has_p3 = any(
                c.get("pillar") == 3
                or c["category"] == "equipment"
                or any(
                    qkw in f"{c['id']} {c['name']}".lower()
                    for qkw in ("اختبار", "معمل", "مكعبات", "معالجة", "curing", "testing", "lab", "qc")
                )
                for c in pos_comps
            )
            if not has_p2 or not has_p3:
                diagnostics.append(
                    {
                        "code": "MISSING_ACCESSORIES_OR_QC_CHECK",
                        "severity": "warning",
                        "missing_pillar_2_accessories": not has_p2,
                        "missing_pillar_3_plant_curing_qc": not has_p3,
                        "message": (
                            "Supply-and-install build-up is missing trade fixings/fasteners/accessories (Pillar 2) "
                            "or execution plant/curing/lab QC testing (Pillar 3)."
                        ),
                    }
                )

    if ratio_to_driver["fx_exposed_direct_share_pct"] >= 30.0:
        diagnostics.append(
            {
                "code": "HIGH_FX_EXPOSURE",
                "severity": "warning",
                "metric_pct": ratio_to_driver["fx_exposed_direct_share_pct"],
                "message": (
                    f"Direct foreign-currency inputs represent {ratio_to_driver['fx_exposed_direct_share_pct']:.1f}% "
                    "of Direct Cost. Lock supplier quote-validity windows and FIDIC 13.8 / FX escalation indexing."
                ),
            }
        )
    if ratio_to_driver["non_recoverable_tax_leakage_share_pct"] >= 2.5:
        diagnostics.append(
            {
                "code": "NON_RECOVERABLE_TAX_LEAKAGE",
                "severity": "warning",
                "metric_pct": ratio_to_driver["non_recoverable_tax_leakage_share_pct"],
                "message": (
                    f"Non-recoverable / non-creditable tax adds {float(_q2(combined_non_rec_tax)):,.2f} {target_currency}/{item_unit} "
                    f"({ratio_to_driver['non_recoverable_tax_leakage_share_pct']:.1f}% of Direct Cost)."
                ),
            }
        )
    if stale_components:
        oldest = max(stale_components, key=lambda item: item["age_days"])
        diagnostics.append(
            {
                "code": "STALE_VOLATILE_SOURCE",
                "severity": "info",
                "metric_days": oldest["age_days"],
                "message": (
                    f"{len(stale_components)} component(s) have as_of dates >45 days before analysis_date "
                    f"(oldest: '{oldest['component_name']}' at {oldest['age_days']} days). "
                    "Informational transparency note: verify whether a newer market quote exists if available."
                ),
            }
        )
    if market_reconciliation is None:
        diagnostics.append(
            {
                "code": "MISSING_MARKET_TRIANGULATION_RANGE",
                "severity": "warning",
                "message": (
                    "project.optional_market_reference_range is missing. Populate a researched scope-matched market Direct-Cost "
                    "range {'low': ..., 'high': ..., 'as_of': ..., 'source_url': ...} (excluding Main Contractor OH&P and recoverable VAT) "
                    "for AACE RP 110R-20 Dual-Oracle triangulation."
                ),
            }
        )
    if market_reconciliation and market_reconciliation["status"] != "RECONCILED_WITHIN_MARKET":
        diagnostics.append(
            {
                "code": "MARKET_ENVELOPE_DIVERGENCE",
                "severity": "warning",
                "status": market_reconciliation["status"],
                "message": (
                    f"Bottom-up Direct Cost ({market_reconciliation['derived_direct_cost']:,.2f} {target_currency}) sits "
                    f"{market_reconciliation['status']} [{market_reconciliation['market_low']:,.2f}, "
                    f"{market_reconciliation['market_high']:,.2f}]. Audit delivery zone, VAT stripping, or stacked lump-sum callouts."
                ),
            }
        )

    net_boq_rate = _q_dec(final_net_unit_rate, calc_dec)
    net_eng_rate = _q_dec(final_net_unit_rate / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(final_net_unit_rate, cur_dec)

    project_out = {
        "item_name": item_name,
        "asker_role": asker_role,
        "item_unit": item_unit,
        "engineering_unit": eng_unit,
        "engineering_to_boq_factor": float(eng_to_boq),
        "engineering_to_boq_factor_exact": str(eng_to_boq),
        "analysis_quantity": float(analysis_qty),
        "analysis_quantity_exact": str(analysis_qty),
        "target_currency": target_currency,
        "currency_decimals": cur_dec,
        "calc_decimals": calc_dec,
        "location": location_str,
        "depth_level": depth_level_str,
        "analysis_date": analysis_date_str,
        "specification_summary": spec_summary_str,
        "is_rtl": is_rtl,
        "ui_lang": ui_lang,
        "enforce_six_pillars": enforce_six_pillars_active,
        "direct_labor_social_insurance_pct": float(direct_labor_ins_pct),
        "direct_labor_social_insurance_label": direct_labor_ins_label,
        "direct_labor_social_insurance_source_url": direct_labor_ins_url,
    }
    summary_out = {
        "net_unit_rate_ex_recoverable_tax": float(net_boq_rate),
        "net_unit_rate_exact": str(net_boq_rate),
        "net_engineering_unit_rate": float(net_eng_rate),
        "recoverable_tax_per_unit": float(_q_dec(effective_recoverable_cash_tax, calc_dec)),
        "stage_recoverable_tax_per_unit": float(_q_dec(total_recoverable_tax, calc_dec)),
        "uncovered_embedded_recoverable_tax_per_unit": float(_q_dec(uncovered_embedded_rec_input_tax, calc_dec)),
        "non_recoverable_tax_per_unit": float(_q_dec(total_non_recoverable_tax, calc_dec)),
        "embedded_recoverable_input_tax_per_unit": float(_q_dec(total_embedded_rec_input_tax, calc_dec)),
        "embedded_non_recoverable_input_tax_per_unit": float(_q_dec(total_embedded_non_rec_input_tax, calc_dec)),
        "gross_unit_rate_incl_tax": float(_q_dec(final_gross_unit_rate, calc_dec)),
        "total_actor_margins_per_unit": float(_q_dec(total_margins, calc_dec)),
        "total_actor_margins_share_pct": ratio_to_driver["upstream_margins_share_pct"],
        "total_project_net_cost": float(_q_dec(final_net_unit_rate * analysis_qty, cur_dec)),
        "total_project_gross_cost": float(_q_dec(final_gross_unit_rate * analysis_qty, cur_dec)),
        "aace_class": aace_class,
        "aace_label": band["label"],
        "confidence_band_low_pct": float(band["low_pct"] * Decimal("100")),
        "confidence_band_high_pct": float(band["high_pct"] * Decimal("100")),
        "confidence_band_low_rate": float(_q_dec(final_net_unit_rate * (Decimal("1") + band["low_pct"]), cur_dec)),
        "confidence_band_high_rate": float(_q_dec(final_net_unit_rate * (Decimal("1") + band["high_pct"]), cur_dec)),
    }

    # Side-by-side Execution Method Comparison (Subcontractor vs In-House Direct Labor)
    execution_comparison: dict[str, Any] | None = None
    asker_is_sub_flag = any(m in asker_role.strip().lower() for m in _SUBCONTRACTOR_MARKERS)
    if not asker_is_sub_flag:
        sub_exec_stages = [
            st
            for st in stage_results
            if st["stage_type"] == "site_execution"
            and not _actor_matches_asker(st["actor"], asker_role)
            and (
                (isinstance(st.get("margin"), dict) and float(st["margin"].get("amount_target", 0.0)) > 0.0)
                or any(float(ad.get("amount_target", 0.0)) > 0.0 for ad in (st.get("percentage_adders") or []))
            )
        ]
        if sub_exec_stages:
            sub_stage_ids = [st["id"] for st in sub_exec_stages]
            sub_stage_id_set = set(sub_stage_ids)
            sub_stage_direct_boq = sum(
                (Decimal(str(st["stage_direct_cost"])) for st in sub_exec_stages), Decimal("0")
            )
            sub_adders_boq = sum(
                (
                    Decimal(str(ad.get("amount_target_exact", ad["amount_target"])))
                    for st in sub_exec_stages
                    for ad in (st.get("percentage_adders") or [])
                ),
                Decimal("0"),
            )
            sub_margin_boq = sum(
                (
                    Decimal(str(st["margin"].get("amount_target_exact", st["margin"]["amount_target"])))
                    for st in sub_exec_stages
                    if isinstance(st.get("margin"), dict)
                ),
                Decimal("0"),
            )
            direct_wage_ids: list[str] = []
            direct_wages_boq = Decimal("0")
            sub_stage_direct_wages: dict[str, Decimal] = {}
            for st in sub_exec_stages:
                st_w = Decimal("0")
                for c in st.get("components") or []:
                    bu = c.get("buildup")
                    bu_type = bu.get("type") if isinstance(bu, dict) else None
                    is_excluded_from_base_ins = bu_type in ("worker_allowance", "overtime_shift")
                    if c["category"] == "labor" and not is_excluded_from_base_ins and float(c["cost_target"]) > 0.0:
                        direct_wage_ids.append(c["id"])
                        c_val = Decimal(str(c["cost_target_exact"]))
                        direct_wages_boq += c_val
                        st_w += c_val
                sub_stage_direct_wages[st["id"]] = st_w
            in_house_ins_boq = _q_dec(direct_wages_boq * direct_labor_ins_pct, calc_dec)
            sub_stage_tot_boq = _q_dec(sub_stage_direct_boq + sub_adders_boq + sub_margin_boq, calc_dec)
            in_house_stage_tot_boq = _q_dec(sub_stage_direct_boq + in_house_ins_boq, calc_dec)

            # Re-evaluate cumulative stage cascade (including non-recoverable taxes & downstream cumulative adders/margins)
            in_house_running = Decimal("0")
            for st in stage_results:
                sid_ec = st["id"]
                st_dir = Decimal(str(st["stage_direct_cost"]))
                if sid_ec in sub_stage_id_set:
                    st_ins = _q_dec(sub_stage_direct_wages.get(sid_ec, Decimal("0")) * direct_labor_ins_pct, calc_dec)
                    st_pre_m = st_dir + st_ins
                    st_m = Decimal("0")
                else:
                    st_ad_tot = Decimal("0")
                    for ad in st.get("percentage_adders") or []:
                        ap = Decimal(str(ad["pct"]))
                        ab = ad["basis"]
                        abase = st_dir if ab == "stage_direct" else (st_dir + st_ad_tot if ab == "stage_total" else in_house_running + st_dir + st_ad_tot)
                        st_ad_tot += _q_dec(abase * ap, calc_dec)
                    st_pre_m = st_dir + st_ad_tot
                    st_m = Decimal("0")
                    m_ec = st.get("margin")
                    if isinstance(m_ec, dict) and float(m_ec.get("pct", 0.0)) > 0:
                        mp = Decimal(str(m_ec["pct"]))
                        mb = m_ec["basis"]
                        mbase = st_dir if mb == "stage_direct" else (st_pre_m if mb == "stage_total" else in_house_running + st_pre_m)
                        st_m = _q_dec(_compute_margin(mbase, mp, m_ec["mode"]), calc_dec)
                st_nrt = Decimal("0")
                for t_ec in st.get("taxes") or ([st["tax"]] if st.get("tax") else []):
                    if isinstance(t_ec, dict) and (not t_ec.get("recoverable", True)) and float(t_ec.get("pct", 0.0)) > 0:
                        tp = Decimal(str(t_ec["pct"]))
                        tb = t_ec["basis"]
                        tbase = st_dir if tb == "stage_direct" else (st_pre_m + st_m + st_nrt if tb == "stage_total" else in_house_running + st_pre_m + st_m + st_nrt)
                        st_nrt += _q_dec(tbase * tp, calc_dec)
                in_house_running += st_pre_m + st_m + st_nrt

            in_house_net_boq = _q_dec(in_house_running, calc_dec)
            in_house_net_work = _q_dec(in_house_net_boq / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(in_house_net_boq, cur_dec)
            sub_stage_tot_work = _q_dec(sub_stage_tot_boq / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(sub_stage_tot_boq, cur_dec)
            in_house_stage_tot_work = (
                _q_dec(in_house_stage_tot_boq / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(in_house_stage_tot_boq, cur_dec)
            )
            delta_boq = _q_dec(net_boq_rate - in_house_net_boq, calc_dec)
            delta_work = _q_dec(net_eng_rate - in_house_net_work, cur_dec)
            delta_pct = (
                float(_q2((delta_boq / net_boq_rate) * Decimal("100"))) if net_boq_rate > 0 else 0.0
            )
            execution_comparison = {
                "subcontractor_stage_ids": sub_stage_ids,
                "direct_wage_component_ids": direct_wage_ids,
                "direct_labor_wages_boq": float(_q_dec(direct_wages_boq, calc_dec)),
                "direct_labor_wages_work": float(
                    _q_dec(direct_wages_boq / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(direct_wages_boq, cur_dec)
                ),
                "direct_labor_social_insurance_pct": float(direct_labor_ins_pct),
                "direct_labor_social_insurance_label": direct_labor_ins_label,
                "direct_labor_social_insurance_source_url": direct_labor_ins_url,
                "subcontractor_adders_removed_boq": float(_q_dec(sub_adders_boq, calc_dec)),
                "subcontractor_adders_removed_work": float(
                    _q_dec(sub_adders_boq / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(sub_adders_boq, cur_dec)
                ),
                "subcontractor_margin_removed_boq": float(_q_dec(sub_margin_boq, calc_dec)),
                "subcontractor_margin_removed_work": float(
                    _q_dec(sub_margin_boq / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(sub_margin_boq, cur_dec)
                ),
                "in_house_social_insurance_boq": float(in_house_ins_boq),
                "in_house_social_insurance_work": float(
                    _q_dec(in_house_ins_boq / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(in_house_ins_boq, cur_dec)
                ),
                "subcontractor_stage_total_boq": float(sub_stage_tot_boq),
                "subcontractor_stage_total_work": float(sub_stage_tot_work),
                "in_house_stage_total_boq": float(in_house_stage_tot_boq),
                "in_house_stage_total_work": float(in_house_stage_tot_work),
                "subcontractor_net_boq": float(net_boq_rate),
                "subcontractor_net_work": float(net_eng_rate),
                "subcontractor_total_project": float(_q_dec(net_boq_rate * analysis_qty, cur_dec)),
                "in_house_net_boq": float(in_house_net_boq),
                "in_house_net_work": float(in_house_net_work),
                "in_house_total_project": float(_q_dec(in_house_net_boq * analysis_qty, cur_dec)),
                "savings_boq": float(delta_boq),
                "savings_work": float(delta_work),
                "savings_total_project": float(_q_dec(delta_boq * analysis_qty, cur_dec)),
                "savings_pct": delta_pct,
            }

    primary_inputs, calculation_steps, pillar_summary = build_primary_inputs_and_steps(
        project_out, stage_results, summary_out, fx_rates, validated_fx_meta
    )
    verification_gate = build_verification_gate(
        stage_results,
        confidence_summary,
        diagnostics,
        market_reconciliation,
        non_mean_components,
        enforce_six_pillars=enforce_six_pillars_active,
    )

    return {
        "schema_version": "1.0",
        "_attribution": build_attribution_metadata(),
        "project": project_out,
        "fx_rates": fx_rates,
        "summary": summary_out,
        "ratio_to_driver": ratio_to_driver,
        "confidence_breakdown": confidence_summary,
        "actor_waterfall": actor_waterfall,
        "stages": stage_results,
        "primary_inputs": primary_inputs,
        "calculation_steps": calculation_steps,
        "pillar_summary": pillar_summary,
        "execution_comparison": execution_comparison,
        "verification_gate": verification_gate,
        "quote_check": quote_check,
        "market_reconciliation": market_reconciliation,
        "diagnostics": diagnostics,
        "sources_ledger": sources_ledger,
    }


def _fast_net_cost(
    ordered_stages: list[dict[str, Any]],
    analysis_qty: Decimal,
    target_currency: str,
    fx_rates: dict[str, Any],
    default_loss_mode: str = "compounding",
    item_unit: str = "unit",
    eng_unit: str = "unit",
    eng_to_boq: Decimal = Decimal("1"),
    calc_dec: int = 2,
) -> Decimal:
    """Zero-allocation Decimal pass returning exact Direct Cost (100% math parity with _evaluate_core)."""
    fx_cache: dict[str, Decimal] = {target_currency: Decimal("1")}
    running_net_cost = Decimal("0")

    for stage in ordered_stages:
        stage_direct_cost = Decimal("0")
        stage_type = str(stage.get("stage_type") or "process").strip() or "process"
        stage_loss_mode = str(stage.get("loss_mode") or default_loss_mode or "compounding").strip() or "compounding"

        for comp in stage.get("components") or []:
            cost_basis = str(comp.get("cost_basis") or "per_unit").strip() or "per_unit"
            if (
                comp.get("buildup") is not None
                or comp.get("market_quotes") is not None
                or comp.get("price_range") is not None
                or comp.get("basis_unit") is not None
                or comp.get("_sensitivity_raw_unit_cost") is not None
            ):
                rbu = resolve_component_buildup(
                    comp=comp,
                    cid="fast",
                    item_unit=item_unit,
                    eng_unit=eng_unit,
                    eng_to_boq=eng_to_boq,
                    cost_basis=cost_basis,
                    parse_dec=_d,
                    parse_str=_s,
                    validate_url=_validate_source_url,
                    validate_date=_validate_iso_date,
                    error_cls=ValidationError,
                    fast_mode=True,
                )
                raw_qty = rbu["boq_raw_qty"]
                raw_uc = rbu["raw_unit_cost"]
            else:
                raw_q_val = comp.get("quantity_per_unit") if comp.get("quantity_per_unit") is not None else comp.get("quantity")
                raw_qty = _d(raw_q_val, default=Decimal("1"))
                raw_uc_val = comp.get("unit_cost") if comp.get("unit_cost") is not None else comp.get("unit_price", 0)
                raw_uc = _d(raw_uc_val, default=Decimal("0"))

            conv_mult = _d(comp.get("conversion_multiplier"), default=Decimal("1"))
            effective_qty = (raw_qty if cost_basis == "per_unit" else (raw_qty / analysis_qty)) * conv_mult

            disc_pct = _d(comp.get("commercial_discount_pct"), default=Decimal("0"))
            inc_tax_pct = _d(comp.get("includes_tax_pct"), default=Decimal("0"))
            comp_tax_rec = _b(comp.get("tax_recoverable"), True, "tax_recoverable")
            unit_cost, _, _ = _resolve_effective_unit_cost(raw_uc, disc_pct, inc_tax_pct, comp_tax_rec)

            cur = (str(comp.get("currency") or target_currency).strip() or target_currency).upper()
            fx_rate = fx_cache.get(cur)
            if fx_rate is None:
                fx_rate = _get_fx_rate(cur, target_currency, fx_rates)
                fx_cache[cur] = fx_rate

            raw_cat_f = comp.get("category")
            cat_f = (
                _STAGE_TYPE_TO_CATEGORY.get(stage_type, "other")
                if raw_cat_f is None
                else str(raw_cat_f).strip().lower()
            )
            loss_mode = str(comp.get("loss_mode") or stage_loss_mode or "compounding").strip() or "compounding"
            raw_losses = comp.get("losses_pct")
            if raw_losses is None:
                lb_fast, _ = resolve_loss_breakdown(comp, "fast", _d, _s, ValidationError, fast_mode=True)
                c_sl = (
                    comp.get("loss_pct")
                    if comp.get("loss_pct") is not None
                    else (comp.get("waste_pct") if comp.get("waste_pct") is not None else comp.get("loss_rate"))
                )
                if lb_fast is not None:
                    losses = lb_fast
                elif c_sl is not None:
                    sl = _d(c_sl)
                    losses = [sl] if sl != 0 else []
                elif cost_basis == "per_unit" and cat_f in ("material", "consumable"):
                    st_lr = stage.get("losses_pct")
                    if isinstance(st_lr, list):
                        losses = [_d(x) for x in st_lr]
                    else:
                        s_sl = (
                            stage.get("loss_rate")
                            if stage.get("loss_rate") is not None
                            else (stage.get("loss_pct") if stage.get("loss_pct") is not None else stage.get("waste_pct"))
                        )
                        sl = _d(s_sl) if s_sl is not None else Decimal("0")
                        losses = [sl] if sl != 0 else []
                else:
                    losses = []
            else:
                losses = [_d(x) for x in raw_losses]

            loss_mult = _compute_loss_multiplier(losses, loss_mode)
            gross_num_qty = (raw_qty * conv_mult * loss_mult) if cost_basis != "per_unit" else (effective_qty * loss_mult)
            qty_div = analysis_qty if cost_basis != "per_unit" else Decimal("1")
            if inc_tax_pct > 0 and comp_tax_rec:
                c_cost = _q_dec(
                    (gross_num_qty * raw_uc * (Decimal("1") - disc_pct) * fx_rate)
                    / (qty_div * (Decimal("1") + inc_tax_pct)),
                    calc_dec,
                )
            else:
                c_cost = _q_dec((gross_num_qty * unit_cost * fx_rate) / qty_div, calc_dec)
            stage_direct_cost += c_cost

        stage_adders_total = Decimal("0")
        for adder in stage.get("percentage_adders") or []:
            pct = _d(adder.get("pct"), default=Decimal("0"))
            basis = str(adder.get("basis") or "stage_direct").strip() or "stage_direct"
            if basis == "stage_direct":
                base_amt = stage_direct_cost
            elif basis == "stage_total":
                base_amt = stage_direct_cost + stage_adders_total
            else:
                base_amt = running_net_cost + stage_direct_cost + stage_adders_total
            stage_adders_total += _q_dec(base_amt * pct, calc_dec)

        stage_pre_margin = stage_direct_cost + stage_adders_total

        margin_cfg = stage.get("margin")
        margin_amount = Decimal("0")
        if isinstance(margin_cfg, dict):
            mpct = _d(margin_cfg.get("pct"), default=Decimal("0"))
            if mpct > 0:
                mmode = str(margin_cfg.get("mode") or "markup").strip() or "markup"
                mbasis = str(margin_cfg.get("basis") or "cumulative_cost").strip() or "cumulative_cost"
                if mbasis == "stage_direct":
                    mbase = stage_direct_cost
                elif mbasis == "stage_total":
                    mbase = stage_pre_margin
                else:
                    mbase = running_net_cost + stage_pre_margin
                margin_amount = _q_dec(_compute_margin(mbase, mpct, mmode), calc_dec)

        raw_tax = stage.get("tax")
        raw_taxes = stage.get("taxes")
        tax_cfgs: list[dict[str, Any]] = []
        if isinstance(raw_tax, dict) and raw_tax:
            tax_cfgs = [raw_tax]
        elif isinstance(raw_taxes, list):
            tax_cfgs = [tx for tx in raw_taxes if isinstance(tx, dict) and tx]
        non_rec_tax = Decimal("0")
        for tax_cfg in tax_cfgs:
            if not _b(tax_cfg.get("recoverable"), True, "tax.recoverable"):
                tpct = _d(tax_cfg.get("pct"), default=Decimal("0"))
                if tpct > 0:
                    tbasis = str(tax_cfg.get("basis") or "cumulative_cost").strip() or "cumulative_cost"
                    if tbasis == "stage_direct":
                        tbase = stage_direct_cost
                    elif tbasis == "stage_total":
                        tbase = stage_pre_margin + margin_amount + non_rec_tax
                    else:
                        tbase = running_net_cost + stage_pre_margin + margin_amount + non_rec_tax
                    non_rec_tax += _q_dec(tbase * tpct, calc_dec)

        running_net_cost += stage_pre_margin + margin_amount + non_rec_tax

    return _q_dec(running_net_cost, calc_dec)


def _compute_stage_cascade_weights(stage_results: list[dict[str, Any]]) -> list[float]:
    """Compute exact post-cascade marginal sensitivity amplification factor for each stage."""
    n = len(stage_results)
    weights = [1.0] * n
    downstream_cum_mult = Decimal("1")

    for i in range(n - 1, -1, -1):
        st = stage_results[i]
        # Marginal sensitivity d(stage_net_addition[i]) / d(stage_direct_cost[i])
        d_pre_margin = Decimal("1")
        cum_factor = Decimal("1")
        for ad in st.get("percentage_adders") or []:
            apct = Decimal(str(ad.get("pct", 0.0)))
            abasis = ad.get("basis", "stage_direct")
            if abasis == "stage_direct":
                d_pre_margin += apct
            elif abasis == "stage_total":
                d_pre_margin *= Decimal("1") + apct
            else:
                d_pre_margin *= Decimal("1") + apct
                cum_factor *= Decimal("1") + apct

        m = st.get("margin")
        d_post_margin = d_pre_margin
        if isinstance(m, dict) and Decimal(str(m.get("pct", 0.0))) > 0:
            mpct = Decimal(str(m["pct"]))
            mmode = m.get("mode", "markup")
            denom = Decimal("1") - mpct
            if mmode == "markup":
                m_gain = mpct
            elif denom > Decimal("1e-12"):
                m_gain = (Decimal("1") / denom) - Decimal("1")
            else:
                m_gain = Decimal("1e12")
            mbasis = m.get("basis", "cumulative_cost")
            if mbasis == "stage_direct":
                d_post_margin = d_pre_margin + m_gain
            elif mbasis == "stage_total":
                d_post_margin = d_pre_margin * (Decimal("1") + m_gain)
            else:
                d_post_margin = d_pre_margin * (Decimal("1") + m_gain)
                cum_factor *= Decimal("1") + m_gain

        d_stage_net = d_post_margin
        st_taxes = st.get("taxes") if isinstance(st.get("taxes"), list) else ([st["tax"]] if st.get("tax") else [])
        for t in st_taxes:
            if isinstance(t, dict) and (not t.get("recoverable", True)) and Decimal(str(t.get("pct", 0.0))) > 0:
                tpct = Decimal(str(t["pct"]))
                tbasis = t.get("basis", "cumulative_cost")
                if tbasis == "stage_direct":
                    d_stage_net = d_stage_net + tpct
                elif tbasis == "stage_total":
                    d_stage_net = d_stage_net * (Decimal("1") + tpct)
                else:
                    d_stage_net = d_stage_net * (Decimal("1") + tpct)
                    cum_factor *= Decimal("1") + tpct

        w_dec = d_stage_net * downstream_cum_mult
        weights[i] = float(min(w_dec, MAX_DECIMAL_MAGNITUDE))
        downstream_cum_mult = min(downstream_cum_mult * cum_factor, MAX_DECIMAL_MAGNITUDE)

    return weights


def _run_sensitivity(
    data: dict[str, Any],
    ordered_stages: list[dict[str, Any]],
    base_result: dict[str, Any],
    base_net_rate: Decimal,
    max_component_candidates: int = 24,
) -> list[dict[str, Any]]:
    """Fast zero-deepcopy sensitivity pass (-10%, +10%, +20%) on FX and top cascaded cost components."""
    if base_net_rate <= 0:
        return []

    drivers: list[dict[str, Any]] = []
    fx_rates = data.get("fx_rates") or {}
    proj = base_result["project"]
    target_cur = (str(proj.get("target_currency") or "USD").strip() or "USD").upper()
    cur_dec = int(proj.get("currency_decimals", get_currency_decimals(target_cur)))
    calc_dec = int(proj.get("calc_decimals", cur_dec))
    analysis_qty = _d(proj.get("analysis_quantity_exact", proj.get("analysis_quantity")), default=Decimal("1"))
    default_loss_mode = str(data.get("loss_mode") or "compounding").strip() or "compounding"
    item_unit = str(proj.get("item_unit") or "unit")
    eng_unit = str(proj.get("engineering_unit") or item_unit)
    eng_to_boq = _d(proj.get("engineering_to_boq_factor_exact", proj.get("engineering_to_boq_factor")), default=Decimal("1"))

    for cur in sorted(fx_rates.keys()):
        if cur.strip().upper() == target_cur:
            continue
        orig_entry = fx_rates[cur]
        is_dict = isinstance(orig_entry, dict)
        orig_val = orig_entry["rate"] if is_dict else orig_entry
        base_dec = _d(orig_val)
        impacts: dict[str, float] = {}
        try:
            for label, mult in (("minus_10", Decimal("0.90")), ("plus_10", Decimal("1.10")), ("plus_20", Decimal("1.20"))):
                scaled_fx = base_dec * mult
                if abs(scaled_fx) > MAX_DECIMAL_MAGNITUDE:
                    impacts = {}
                    break
                new_str = str(scaled_fx)
                if is_dict:
                    orig_entry["rate"] = new_str
                else:
                    fx_rates[cur] = new_str
                new_rate = _fast_net_cost(
                    ordered_stages, analysis_qty, target_cur, fx_rates, default_loss_mode, item_unit, eng_unit, eng_to_boq, calc_dec
                )
                impacts[label] = float(_q_dec(new_rate - base_net_rate, calc_dec))
        except ValidationError:
            impacts = {}
        finally:
            if is_dict:
                orig_entry["rate"] = orig_val
            else:
                fx_rates[cur] = orig_val

        if impacts and (impacts.get("plus_10", 0) != 0 or impacts.get("minus_10", 0) != 0):
            drivers.append(
                {
                    "driver": f"FX Rate ({cur.strip().upper()} -> {target_cur})",
                    "driver_type": "fx",
                    "delta_minus_10_pct": impacts["minus_10"],
                    "delta_plus_10_pct": impacts["plus_10"],
                    "delta_plus_20_pct": impacts["plus_20"],
                    "swing_abs": abs(impacts["plus_10"]) + abs(impacts["minus_10"]),
                }
            )

    cascade_weights = _compute_stage_cascade_weights(base_result["stages"])
    ranked_comps: list[tuple[float, dict[str, Any], dict[str, Any], str]] = []
    for st_idx, (st_raw, st_res) in enumerate(zip(ordered_stages, base_result["stages"])):
        raw_comps = st_raw.get("components") or []
        res_comps = st_res.get("components") or []
        sname = st_res["name"]
        st_weight = cascade_weights[st_idx]
        for c_raw, c_res in zip(raw_comps, res_comps):
            if c_res["cost_target"] > 0:
                cascaded_score = c_res["cost_target"] * st_weight
                ranked_comps.append((cascaded_score, c_raw, c_res, f"{sname} - {c_res['name']}"))

    ranked_comps.sort(key=lambda item: item[0], reverse=True)
    for _, comp_dict, comp_res, label in ranked_comps[:max_component_candidates]:
        has_buildup = isinstance(comp_dict.get("buildup"), dict)
        if has_buildup:
            uc_key = "_sensitivity_raw_unit_cost"
        elif comp_dict.get("unit_cost") is not None:
            uc_key = "unit_cost"
        elif "unit_price" in comp_dict:
            uc_key = "unit_price"
        else:
            uc_key = "unit_cost"
        has_uc = uc_key in comp_dict
        orig_uc = comp_dict.get(uc_key)
        base_uc = Decimal(comp_res["raw_unit_cost_exact"])
        impacts = {}
        try:
            for key, mult in (("minus_10", Decimal("0.90")), ("plus_10", Decimal("1.10")), ("plus_20", Decimal("1.20"))):
                scaled_uc = base_uc * mult
                if abs(scaled_uc) > MAX_DECIMAL_MAGNITUDE:
                    impacts = {}
                    break
                comp_dict[uc_key] = str(scaled_uc)
                new_rate = _fast_net_cost(
                    ordered_stages, analysis_qty, target_cur, fx_rates, default_loss_mode, item_unit, eng_unit, eng_to_boq, calc_dec
                )
                impacts[key] = float(_q_dec(new_rate - base_net_rate, calc_dec))
        except ValidationError:
            impacts = {}
        finally:
            if has_uc:
                comp_dict[uc_key] = orig_uc
            else:
                comp_dict.pop(uc_key, None)

        if impacts and (impacts.get("plus_10", 0) != 0 or impacts.get("minus_10", 0) != 0):
            drivers.append(
                {
                    "driver": label,
                    "driver_type": "component",
                    "delta_minus_10_pct": impacts["minus_10"],
                    "delta_plus_10_pct": impacts["plus_10"],
                    "delta_plus_20_pct": impacts["plus_20"],
                    "swing_abs": abs(impacts["plus_10"]) + abs(impacts["minus_10"]),
                }
            )

    drivers.sort(key=lambda d: d["swing_abs"], reverse=True)
    return drivers[:8]


def _compute_quantity_breakpoints(
    data: dict[str, Any],
    ordered_stages: list[dict[str, Any]],
    base_result: dict[str, Any],
    base_net_rate: Decimal,
) -> dict[str, Any]:
    """Evaluate exact economies-of-scale unit rates at 25%, 100%, and 250% of BOQ quantity."""
    proj = base_result["project"]
    analysis_qty = _d(proj.get("analysis_quantity_exact", proj.get("analysis_quantity")), default=Decimal("1"))
    target_cur = str(proj.get("target_currency") or "USD").strip().upper() or "USD"
    cur_dec = int(proj.get("currency_decimals", get_currency_decimals(target_cur)))
    calc_dec = int(proj.get("calc_decimals", cur_dec))
    item_unit = str(proj.get("item_unit") or "unit")
    eng_unit = str(proj.get("engineering_unit") or item_unit)
    eng_to_boq = _d(proj.get("engineering_to_boq_factor_exact", proj.get("engineering_to_boq_factor")), default=Decimal("1"))
    default_loss_mode = str(data.get("loss_mode") or "compounding").strip() or "compounding"
    fx_rates = data.get("fx_rates") or {}

    base_lump_sum_boq = Decimal("0")
    has_any_positive_lump_sum = False
    for st in base_result.get("stages") or []:
        for c in st.get("components") or []:
            if c.get("cost_basis") == "lump_sum_amortized":
                c_exact = Decimal(str(c.get("cost_target_exact", c.get("cost_target", 0.0))))
                if c_exact > 0:
                    base_lump_sum_boq += c_exact
                    has_any_positive_lump_sum = True
                elif float(c.get("raw_quantity_input", 0.0)) > 0 and float(c.get("unit_cost_native", 0.0)) > 0:
                    has_any_positive_lump_sum = True

    points: list[dict[str, Any]] = []
    rate_25: Decimal | None = None
    base_work_rate = _q_dec(base_net_rate / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(base_net_rate, cur_dec)
    for mult_str, label_ar, label_en in (
        ("0.25", "كمية صغيرة (25%)", "Small Batch (25%)"),
        ("1.00", "الكمية المعتمدة (100%)", "Baseline Quantity (100%)"),
        ("2.50", "كمية كبيرة (250%)", "Large Volume (250%)"),
    ):
        mult_d = Decimal(mult_str)
        q_val = analysis_qty * mult_d
        if q_val <= 0:
            q_val = Decimal("0.01")
        if mult_d == Decimal("1.00"):
            net_boq = base_net_rate
        else:
            net_boq = _fast_net_cost(
                ordered_stages, q_val, target_cur, fx_rates, default_loss_mode, item_unit, eng_unit, eng_to_boq, calc_dec
            )
        if mult_d == Decimal("0.25"):
            rate_25 = net_boq
        net_work = _q_dec(net_boq / eng_to_boq, cur_dec) if eng_to_boq != Decimal("1") else _q_dec(net_boq, cur_dec)
        delta_boq = _q_dec(net_boq - base_net_rate, calc_dec)
        delta_work = _q_dec(net_work - base_work_rate, cur_dec)
        delta_pct = float(_q2((delta_boq / base_net_rate) * Decimal("100"))) if base_net_rate > 0 else 0.0
        inv_delta_d = (Decimal("1") / mult_d) - Decimal("1")
        pt_cascade = 1.0
        if base_lump_sum_boq > 0 and inv_delta_d != 0:
            raw_cf = (net_boq - base_net_rate) / (base_lump_sum_boq * inv_delta_d)
            if raw_cf >= 0:
                pt_cascade = float(raw_cf.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP))
        points.append(
            {
                "multiplier": float(mult_d),
                "label_ar": label_ar,
                "label_en": label_en,
                "quantity_boq": float(_q4(q_val)),
                "quantity_work": float(_q4(q_val * eng_to_boq)),
                "net_boq": float(_q_dec(net_boq, calc_dec)),
                "net_work": float(net_work),
                "total_project_cost": float(_q_dec(net_boq * q_val, cur_dec)),
                "delta_boq": float(delta_boq),
                "delta_work": float(delta_work),
                "delta_pct": delta_pct,
                "cascade_factor": pt_cascade,
            }
        )

    fixed_cascade_factor = 1.0
    if base_lump_sum_boq > 0 and rate_25 is not None:
        eff_fixed_boq = (rate_25 - base_net_rate) / Decimal("3")
        if eff_fixed_boq > 0:
            fixed_cascade_factor = float((eff_fixed_boq / base_lump_sum_boq).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))

    return {
        "has_fixed_costs": bool(has_any_positive_lump_sum),
        "base_fixed_boq": float(_q_dec(base_lump_sum_boq, calc_dec)),
        "fixed_cascade_factor": fixed_cascade_factor,
        "points": points,
    }


MAX_JSON_NESTING_DEPTH = 64


def _check_json_nesting_depth_text(raw_text: str) -> None:
    """Linear pre-parse nesting-depth guard against deeply nested JSON stack-overflow bombs."""
    depth = 0
    in_string = False
    escaped = False
    for ch in raw_text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in ("{", "["):
            depth += 1
            if depth > MAX_JSON_NESTING_DEPTH:
                raise ValidationError(
                    f"JSON nesting depth exceeds maximum allowed bound ({MAX_JSON_NESTING_DEPTH})."
                )
        elif ch in ("}", "]"):
            depth = max(0, depth - 1)


def analyze_cost_graph(data: dict[str, Any], include_sensitivity: bool = True) -> dict[str, Any]:
    """Validate, topologically order, and deterministically evaluate a CostAnatomy JSON graph."""
    if not isinstance(data, dict):
        raise ValidationError("Root JSON must be an object.")
    raw_stages = data.get("stages")
    ordered_stages = _topological_sort_stages(raw_stages)  # type: ignore[arg-type]

    result = _evaluate_core(data, _pre_sorted_stages=ordered_stages)
    base_net = Decimal(str(result["summary"].get("net_unit_rate_exact", result["summary"]["net_unit_rate_ex_recoverable_tax"])))

    fast_rs = rust_compute_fast_analytics(data, include_sensitivity=include_sensitivity)
    if fast_rs is not None:
        qb_rs, sens_rs = fast_rs
        result["quantity_breakpoints"] = qb_rs
        result["sensitivity"] = sens_rs if include_sensitivity else []
        return result

    result["quantity_breakpoints"] = _compute_quantity_breakpoints(data, ordered_stages, result, base_net)
    result["sensitivity"] = (
        _run_sensitivity(data, ordered_stages, result, base_net) if include_sensitivity else []
    )
    return result


def load_and_analyze(json_path: str | Path, include_sensitivity: bool = True) -> dict[str, Any]:
    """Load a Cost Graph JSON file from disk and evaluate it."""
    path = Path(json_path)
    raw_text = path.read_text(encoding="utf-8-sig")
    _check_json_nesting_depth_text(raw_text)
    data = json.loads(raw_text)
    return analyze_cost_graph(data, include_sensitivity=include_sensitivity)
