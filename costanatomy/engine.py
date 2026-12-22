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
    "quarry",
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


class ValidationError(ValueError):
    """Raised when an input Cost Graph JSON violates mathematical or schema invariants."""


def _d(value: Any, field: str = "value") -> Decimal:
    """Safely convert numeric/string input to a finite Decimal (rejects NaN/Infinity/bool)."""
    if value is None:
        return Decimal("0")
    if isinstance(value, bool):
        raise ValidationError(f"Field '{field}' must be numeric, not boolean.")
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"Invalid numeric value for '{field}': {value!r}") from exc
    if not dec.is_finite():
        raise ValidationError(f"Field '{field}' must be a finite number, got {value!r}.")
    return dec


def _b(value: Any, default: bool, field: str) -> bool:
    """Safely validate a boolean flag (rejects string 'false'/'true' coercion traps)."""
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ValidationError(f"Field '{field}' must be a boolean (true/false), got {value!r}.")
    return value


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _q12(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.000000000001"), rounding=ROUND_HALF_UP)


def _parse_iso_date(val: Any) -> datetime.date | None:
    if not val or not isinstance(val, str):
        return None
    txt = val.strip()[:10]
    try:
        return datetime.date.fromisoformat(txt)
    except ValueError:
        return None


def _get_fx_rate(currency: str, target_currency: str, fx_rates: dict[str, Any]) -> Decimal:
    cur = (currency or target_currency).upper()
    tgt = target_currency.upper()
    if cur == tgt:
        return Decimal("1")
    matched_key = None
    for cand_key in (cur, f"{cur}_{tgt}", f"{cur}/{tgt}", f"{cur}-{tgt}"):
        if cand_key in fx_rates:
            matched_key = cand_key
            break
    if matched_key is None:
        raise ValidationError(
            f"Missing FX rate for currency '{cur}' -> '{tgt}'. Provide it under 'fx_rates.{cur}'."
        )
    entry = fx_rates[matched_key]
    rate_val = entry.get("rate") if isinstance(entry, dict) else entry
    rate = _d(rate_val, f"fx_rates.{cur}")
    if rate <= 0:
        raise ValidationError(f"FX rate for '{cur}' must be > 0, got {rate}.")
    return rate


def _topological_sort_stages(stages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate stage IDs, detect cycles, and return stages in stable topological order."""
    ids = [s.get("id") for s in stages]
    if any(not sid or not isinstance(sid, str) for sid in ids):
        raise ValidationError("Every stage must have a non-empty string 'id'.")
    if len(set(ids)) != len(ids):
        raise ValidationError("Duplicate stage IDs detected in 'stages'.")

    stage_by_id: dict[str, dict[str, Any]] = {}
    order_index: dict[str, int] = {}
    for idx, s in enumerate(stages):
        sid = s["id"]
        stage_by_id[sid] = s
        order_index[sid] = idx

    in_degree: dict[str, int] = {sid: 0 for sid in ids}
    dependents: dict[str, list[str]] = {sid: [] for sid in ids}

    for s in stages:
        sid = s["id"]
        deps = s.get("depends_on") or []
        if not isinstance(deps, list):
            raise ValidationError(f"Stage '{sid}' field 'depends_on' must be a list.")
        seen_deps: set[str] = set()
        for dep in deps:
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


def _compute_loss_multiplier(losses: list[Decimal], mode: str) -> Decimal:
    if mode not in VALID_LOSS_MODES:
        raise ValidationError(f"Invalid loss_mode '{mode}'. Expected one of {VALID_LOSS_MODES}.")
    if not losses:
        return Decimal("1")
    for w in losses:
        if w < 0:
            raise ValidationError(f"Loss percentage cannot be negative, got {w}.")
    if mode == "additive":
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


def _classify_aace(confidence_shares: dict[str, Decimal]) -> str:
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

    item_name = str(
        project.get("item_name") or project.get("title") or project.get("name") or ""
    ).strip()
    if not item_name:
        raise ValidationError("project.item_name is required.")
    default_loss_mode = str(data.get("loss_mode") or "compounding").strip()

    asker_role = str(project.get("asker_role") or "Main Contractor").strip()
    allow_asker_margin = _b(project.get("allow_asker_margin"), False, "project.allow_asker_margin")
    item_unit = str(project.get("item_unit") or "unit").strip()
    target_currency = str(project.get("target_currency") or "USD").strip().upper()
    analysis_qty = _d(project.get("analysis_quantity", 1), "project.analysis_quantity")
    if analysis_qty <= 0:
        raise ValidationError("project.analysis_quantity must be > 0.")

    analysis_date_str = str(project.get("analysis_date") or "").strip()
    analysis_date_obj = _parse_iso_date(analysis_date_str)

    fx_rates = data.get("fx_rates") or {}
    if not isinstance(fx_rates, dict):
        raise ValidationError("'fx_rates' must be an object.")

    if _pre_sorted_stages is not None:
        ordered_stages = _pre_sorted_stages
    else:
        raw_stages = data.get("stages")
        if not isinstance(raw_stages, list) or not raw_stages:
            raise ValidationError("'stages' must be a non-empty list.")
        ordered_stages = _topological_sort_stages(raw_stages)

    running_net_cost = Decimal("0")
    total_recoverable_tax = Decimal("0")
    total_non_recoverable_tax = Decimal("0")
    total_embedded_rec_input_tax = Decimal("0")
    total_embedded_non_rec_input_tax = Decimal("0")
    total_margins = Decimal("0")
    total_adders = Decimal("0")
    total_fixed_amortized = Decimal("0")
    total_fx_exposed_direct = Decimal("0")
    lump_sum_count = 0

    category_totals: dict[str, Decimal] = {k: Decimal("0") for k in VALID_CATEGORIES}
    confidence_totals: dict[str, Decimal] = {k: Decimal("0") for k in VALID_CONFIDENCE}
    actor_totals: dict[str, Decimal] = {}
    stage_results: list[dict[str, Any]] = []
    sources_ledger: list[dict[str, Any]] = []
    seen_sources: set[tuple[str, str, str]] = set()
    stale_components: list[dict[str, Any]] = []
    unhauled_origin_materials: list[str] = []
    retail_unstripped_components: list[str] = []
    taxed_input_records: list[tuple[Decimal, bool]] = []
    recoverable_stage_taxes: list[Decimal] = []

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

    for idx, stage in enumerate(ordered_stages, start=1):
        sid = stage["id"]
        sname = str(stage.get("name") or sid)
        actor = str(stage.get("actor") or "Unassigned Actor").strip()
        stage_type = str(stage.get("stage_type") or "process")
        metadata = stage.get("metadata") if isinstance(stage.get("metadata"), dict) else {}

        stage_direct_cost = Decimal("0")
        comp_results: list[dict[str, Any]] = []

        for comp in stage.get("components") or []:
            cid = str(comp.get("id") or f"{sid}_c{len(comp_results)+1}")
            cname = str(comp.get("name") or cid)
            cost_basis = str(comp.get("cost_basis") or "per_unit")
            if cost_basis not in VALID_COST_BASIS:
                raise ValidationError(f"Component '{cid}' has invalid cost_basis '{cost_basis}'.")

            raw_cat = comp.get("category")
            if raw_cat is None:
                category = _STAGE_TYPE_TO_CATEGORY.get(stage_type, "other")
            else:
                category = str(raw_cat).strip().lower()
                if category not in VALID_CATEGORIES:
                    raise ValidationError(
                        f"Component '{cid}' has invalid category '{raw_cat}'. Expected one of {sorted(VALID_CATEGORIES)}."
                    )

            raw_deliv = comp.get("delivery_basis")
            delivery_basis: str | None = None
            if raw_deliv is not None:
                delivery_basis = str(raw_deliv).strip().lower()
                if delivery_basis not in VALID_DELIVERY_BASIS:
                    raise ValidationError(
                        f"Component '{cid}' has invalid delivery_basis '{raw_deliv}'. Expected one of {sorted(VALID_DELIVERY_BASIS)}."
                    )

            raw_tier = comp.get("source_tier")
            source_tier: str | None = None
            if raw_tier is not None:
                cand_tier = str(raw_tier).strip().lower()
                source_tier = SOURCE_TIER_ALIASES.get(cand_tier, cand_tier)
                if source_tier not in VALID_SOURCE_TIERS:
                    raise ValidationError(
                        f"Component '{cid}' has invalid source_tier '{raw_tier}'. Expected one of {sorted(VALID_SOURCE_TIERS)}."
                    )

            raw_qty = _d(comp.get("quantity_per_unit", 1), f"{cid}.quantity_per_unit")
            if raw_qty < 0:
                raise ValidationError(f"Component '{cid}' quantity_per_unit cannot be negative.")

            conv_mult = _d(comp.get("conversion_multiplier", 1), f"{cid}.conversion_multiplier")
            if conv_mult <= 0:
                raise ValidationError(f"Component '{cid}' conversion_multiplier must be > 0, got {conv_mult}.")

            base_qty = raw_qty if cost_basis == "per_unit" else (raw_qty / analysis_qty)
            effective_qty = base_qty * conv_mult

            unit = str(comp.get("unit") or item_unit)
            raw_uc_val = comp.get("unit_cost") if comp.get("unit_cost") is not None else comp.get("unit_price", 0)
            raw_unit_cost = _d(raw_uc_val, f"{cid}.unit_cost")
            if raw_unit_cost < 0:
                raise ValidationError(f"Component '{cid}' unit_cost cannot be negative.")

            disc_pct = _d(comp.get("commercial_discount_pct", 0), f"{cid}.commercial_discount_pct")
            if disc_pct < 0 or disc_pct >= Decimal("1"):
                raise ValidationError(f"Component '{cid}' commercial_discount_pct must be in [0, 1), got {disc_pct}.")

            inc_tax_pct = _d(comp.get("includes_tax_pct", 0), f"{cid}.includes_tax_pct")
            if inc_tax_pct < 0 or inc_tax_pct >= Decimal("2"):
                raise ValidationError(f"Component '{cid}' includes_tax_pct must be in [0, 2), got {inc_tax_pct}.")

            comp_tax_rec = _b(comp.get("tax_recoverable"), True, f"{cid}.tax_recoverable")

            effective_unit_cost, emb_rec_uc, emb_non_rec_uc = _resolve_effective_unit_cost(
                raw_unit_cost, disc_pct, inc_tax_pct, comp_tax_rec
            )

            currency = str(comp.get("currency") or target_currency).upper()
            fx_rate = _get_fx_rate(currency, target_currency, fx_rates)

            stage_loss_mode = str(stage.get("loss_mode") or default_loss_mode or "compounding").strip()
            loss_mode = str(comp.get("loss_mode") or stage_loss_mode or "compounding").strip()
            raw_losses = comp.get("losses_pct")
            if raw_losses is None:
                comp_single_raw = (
                    comp.get("loss_pct")
                    if comp.get("loss_pct") is not None
                    else (comp.get("waste_pct") if comp.get("waste_pct") is not None else comp.get("loss_rate"))
                )
                if comp_single_raw is not None:
                    single_loss = _d(comp_single_raw, f"{cid}.loss_pct")
                    losses = [single_loss] if single_loss != 0 else []
                elif cost_basis == "per_unit" and category in ("material", "consumable"):
                    st_losses_raw = stage.get("losses_pct")
                    if isinstance(st_losses_raw, list):
                        losses = [_d(x, f"{sid}.losses_pct") for x in st_losses_raw]
                    else:
                        st_single_raw = (
                            stage.get("loss_rate")
                            if stage.get("loss_rate") is not None
                            else (stage.get("loss_pct") if stage.get("loss_pct") is not None else stage.get("waste_pct"))
                        )
                        st_loss = _d(st_single_raw, f"{sid}.loss_rate") if st_single_raw is not None else Decimal("0")
                        losses = [st_loss] if st_loss != 0 else []
                else:
                    losses = []
            else:
                if not isinstance(raw_losses, list):
                    raise ValidationError(f"Component '{cid}' field 'losses_pct' must be a list.")
                losses = [_d(x, f"{cid}.losses_pct") for x in raw_losses]

            loss_mult = _compute_loss_multiplier(losses, loss_mode)
            gross_qty = effective_qty * loss_mult
            cost_target = _q2(gross_qty * effective_unit_cost * fx_rate)

            emb_rec_target = _q2(gross_qty * emb_rec_uc * fx_rate) if emb_rec_uc > 0 else Decimal("0")
            emb_non_rec_target = _q2(gross_qty * emb_non_rec_uc * fx_rate) if emb_non_rec_uc > 0 else Decimal("0")
            total_embedded_rec_input_tax += emb_rec_target
            total_embedded_non_rec_input_tax += emb_non_rec_target

            if inc_tax_pct > 0 and cost_target > 0:
                taxed_input_records.append((inc_tax_pct, comp_tax_rec))
            if delivery_basis in ("ex_works", "quarry", "regional_wholesale", "fob") and category == "material" and cost_target > 0:
                unhauled_origin_materials.append(cname)
            if source_tier == "retail_b2c" and inc_tax_pct == 0 and cost_target > 0:
                retail_unstripped_components.append(cname)

            raw_conf = comp.get("confidence")
            if raw_conf:
                conf = str(raw_conf).strip()
            else:
                has_url = bool(str(comp.get("source_url") or "").strip())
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

            stage_direct_cost += cost_target
            confidence_totals[conf] += cost_target
            category_totals[category] += cost_target
            if cost_basis == "lump_sum_amortized" and cost_target > 0:
                total_fixed_amortized += cost_target
                lump_sum_count += 1
            if currency != target_currency:
                total_fx_exposed_direct += cost_target

            as_of_str = str(comp.get("as_of") or "").strip()
            if analysis_date_obj is not None and as_of_str:
                comp_date = _parse_iso_date(as_of_str)
                if comp_date is not None:
                    age_days = (analysis_date_obj - comp_date).days
                    if age_days > 45 and cost_target > 0:
                        stale_components.append(
                            {
                                "component_id": cid,
                                "component_name": cname,
                                "as_of": as_of_str,
                                "age_days": age_days,
                                "cost_target": float(cost_target),
                            }
                        )

            record_source(f"{sname} / {cname}", comp.get("source_url"), as_of_str, conf)

            notes_parts: list[str] = []
            if comp.get("notes"):
                notes_parts.append(str(comp["notes"]))
            if delivery_basis:
                notes_parts.append(f"delivery={delivery_basis}")
            if source_tier:
                notes_parts.append(f"tier={source_tier}")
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
                    "name": cname,
                    "category": category,
                    "delivery_basis": delivery_basis or "",
                    "source_tier": source_tier or "",
                    "unit": unit,
                    "cost_basis": cost_basis,
                    "raw_quantity_input": float(_q12(raw_qty)),
                    "conversion_multiplier": float(_q12(conv_mult)),
                    "net_qty_per_unit": float(effective_qty),
                    "net_qty_display": float(_q4(effective_qty)),
                    "loss_mode": loss_mode,
                    "loss_multiplier": float(loss_mult),
                    "loss_multiplier_display": float(_q4(loss_mult)),
                    "gross_qty_per_unit": float(gross_qty),
                    "raw_unit_cost_input": float(raw_unit_cost),
                    "commercial_discount_pct": float(disc_pct),
                    "includes_tax_pct": float(inc_tax_pct),
                    "tax_recoverable": comp_tax_rec,
                    "unit_cost_native": float(effective_unit_cost),
                    "currency": currency,
                    "fx_rate": float(fx_rate),
                    "cost_target": float(cost_target),
                    "cost_target_exact": str(cost_target),
                    "embedded_recoverable_tax_target": float(emb_rec_target),
                    "embedded_non_recoverable_tax_target": float(emb_non_rec_target),
                    "confidence": conf,
                    "source_url": comp.get("source_url") or "",
                    "as_of": as_of_str,
                    "notes": " | ".join(notes_parts),
                }
            )

        # Percentage adders
        adder_results: list[dict[str, Any]] = []
        stage_adders_total = Decimal("0")
        for adder in stage.get("percentage_adders") or []:
            aname = str(adder.get("name") or "Percentage Adder")
            pct = _d(adder.get("pct", 0), f"{sid}.{aname}.pct")
            if pct < Decimal("-1"):
                raise ValidationError(f"Stage '{sid}' adder '{aname}' pct cannot be < -1.0, got {pct}.")
            basis = str(adder.get("basis") or "stage_direct")
            if basis not in VALID_BASIS:
                raise ValidationError(f"Stage '{sid}' adder '{aname}' invalid basis '{basis}'.")
            if basis == "stage_direct":
                base_amt = stage_direct_cost
            elif basis == "stage_total":
                base_amt = stage_direct_cost + stage_adders_total
            else:
                base_amt = running_net_cost + stage_direct_cost + stage_adders_total

            amount = _q2(base_amt * pct)
            conf = str(adder.get("confidence") or "assumed")
            if conf not in VALID_CONFIDENCE:
                raise ValidationError(f"Stage '{sid}' adder '{aname}' invalid confidence '{conf}'.")
            stage_adders_total += amount
            total_adders += amount
            confidence_totals[conf] += amount
            record_source(f"{sname} / {aname}", adder.get("source_url"), adder.get("as_of"), conf)

            adder_results.append(
                {
                    "name": aname,
                    "pct": float(pct),
                    "basis": basis,
                    "base_amount": float(_q2(base_amt)),
                    "amount_target": float(amount),
                    "confidence": conf,
                    "source_url": adder.get("source_url") or "",
                    "as_of": adder.get("as_of") or "",
                }
            )

        stage_pre_margin = stage_direct_cost + stage_adders_total

        # Margin / Markup
        margin_cfg = stage.get("margin")
        margin_amount = Decimal("0")
        margin_info: dict[str, Any] | None = None
        if isinstance(margin_cfg, dict) and _d(margin_cfg.get("pct", 0), f"{sid}.margin.pct") != 0:
            mpct = _d(margin_cfg.get("pct", 0), f"{sid}.margin.pct")
            if mpct < 0:
                raise ValidationError(f"Stage '{sid}' margin pct cannot be negative: {mpct}")
            if not allow_asker_margin and asker_role and actor.lower() == asker_role.lower():
                raise ValidationError(
                    f"Direct-Cost-to-Asker violation in stage '{sid}': actor '{actor}' matches "
                    f"project.asker_role ('{asker_role}'). Exclude the Asker's own OH&P/margin."
                )

            mmode = str(margin_cfg.get("mode") or "markup")
            mbasis = str(margin_cfg.get("basis") or "cumulative_cost")
            if mbasis not in VALID_BASIS:
                raise ValidationError(f"Stage '{sid}' invalid margin basis '{mbasis}'.")
            if mbasis == "stage_direct":
                mbase = stage_direct_cost
            elif mbasis == "stage_total":
                mbase = stage_pre_margin
            else:
                mbase = running_net_cost + stage_pre_margin

            margin_amount = _q2(_compute_margin(mbase, mpct, mmode))
            mconf = str(margin_cfg.get("confidence") or "benchmark")
            if mconf not in VALID_CONFIDENCE:
                raise ValidationError(f"Stage '{sid}' invalid margin confidence '{mconf}'.")
            confidence_totals[mconf] += margin_amount
            total_margins += margin_amount
            mlabel = str(margin_cfg.get("label") or margin_cfg.get("name") or f"{actor} {mmode.title()}")
            record_source(f"{sname} / {mlabel}", margin_cfg.get("source_url"), margin_cfg.get("as_of"), mconf)

            margin_info = {
                "label": mlabel,
                "mode": mmode,
                "basis": mbasis,
                "pct": float(mpct),
                "base_amount": float(_q2(mbase)),
                "amount_target": float(margin_amount),
                "confidence": mconf,
            }

        # Stage-level Tax (supports singular `tax` object or single-item `taxes` list alias)
        tax_cfg = stage.get("tax")
        if tax_cfg is None and isinstance(stage.get("taxes"), list) and stage["taxes"]:
            if len(stage["taxes"]) > 1:
                raise ValidationError(f"Stage '{sid}' supports at most one output tax object per stage.")
            tax_cfg = stage["taxes"][0]
        tax_amount = Decimal("0")
        tax_recoverable = True
        tax_info: dict[str, Any] | None = None
        if isinstance(tax_cfg, dict) and _d(tax_cfg.get("pct", 0), f"{sid}.tax.pct") != 0:
            tpct = _d(tax_cfg.get("pct", 0), f"{sid}.tax.pct")
            if tpct < 0:
                raise ValidationError(f"Stage '{sid}' tax pct cannot be negative: {tpct}")
            tbasis = str(tax_cfg.get("basis") or "cumulative_cost")
            if tbasis not in VALID_BASIS:
                raise ValidationError(f"Stage '{sid}' invalid tax basis '{tbasis}'.")
            tax_recoverable = _b(tax_cfg.get("recoverable"), True, f"{sid}.tax.recoverable")
            if tbasis == "stage_direct":
                tbase = stage_direct_cost
            elif tbasis == "stage_total":
                tbase = stage_pre_margin + margin_amount
            else:
                tbase = running_net_cost + stage_pre_margin + margin_amount

            tax_amount = _q2(tbase * tpct)
            tname = str(tax_cfg.get("name") or tax_cfg.get("label") or "Tax")
            tconf = str(tax_cfg.get("confidence") or "official_index")
            if tconf not in VALID_CONFIDENCE:
                raise ValidationError(f"Stage '{sid}' invalid tax confidence '{tconf}'.")
            if tax_recoverable:
                total_recoverable_tax += tax_amount
                recoverable_stage_taxes.append(tpct)
            else:
                total_non_recoverable_tax += tax_amount
                confidence_totals[tconf] += tax_amount
            record_source(f"{sname} / {tname}", tax_cfg.get("source_url"), tax_cfg.get("as_of"), tconf)

            tax_info = {
                "name": tname,
                "pct": float(tpct),
                "basis": tbasis,
                "recoverable": tax_recoverable,
                "base_amount": float(_q2(tbase)),
                "amount_target": float(tax_amount),
                "confidence": tconf,
            }

        stage_net_addition = stage_pre_margin + margin_amount + (Decimal("0") if tax_recoverable else tax_amount)
        running_net_cost += stage_net_addition
        if running_net_cost < 0:
            raise ValidationError(f"Cumulative Direct Cost became negative ({running_net_cost}) at stage '{sid}'.")
        actor_totals[actor] = actor_totals.get(actor, Decimal("0")) + stage_net_addition

        stage_results.append(
            {
                "order": idx,
                "id": sid,
                "name": sname,
                "actor": actor,
                "stage_type": stage_type,
                "metadata": metadata,
                "components": comp_results,
                "percentage_adders": adder_results,
                "margin": margin_info,
                "tax": tax_info,
                "stage_direct_cost": float(_q2(stage_direct_cost)),
                "stage_adders_cost": float(_q2(stage_adders_total)),
                "stage_margin_cost": float(_q2(margin_amount)),
                "stage_non_recoverable_tax": float(_q2(Decimal("0") if tax_recoverable else tax_amount)),
                "stage_recoverable_tax": float(_q2(tax_amount if tax_recoverable else Decimal("0"))),
                "stage_net_addition": float(_q2(stage_net_addition)),
                "stage_net_addition_exact": str(stage_net_addition),
                "cumulative_net_cost": float(_q2(running_net_cost)),
            }
        )

    # Universal Fiscal-Accounting Symmetry Invariant:
    # If every taxed input in the graph is non-creditable (tax_recoverable=False) AND output tax is a
    # reduced/composite schedule/transitional rate different from the standard input VAT rate, that output
    # schedule/transitional tax cannot be marked recoverable=True!
    if taxed_input_records and all(not is_rec for _, is_rec in taxed_input_records) and recoverable_stage_taxes:
        max_in_tax = max(rate for rate, _ in taxed_input_records)
        for out_tax in recoverable_stage_taxes:
            if abs(out_tax - max_in_tax) > Decimal("0.005"):
                raise ValidationError(
                    f"Tax-regime creditability asymmetry: all formal taxed inputs have tax_recoverable=false "
                    f"(input rate {float(max_in_tax)*100:.2f}%), so reduced/composite transitional/schedule output "
                    f"tax ({float(out_tax)*100:.2f}%) must be marked recoverable=false (non-creditable)."
                )

    final_net_unit_rate = running_net_cost
    final_gross_unit_rate = running_net_cost + total_recoverable_tax
    combined_non_rec_tax = total_non_recoverable_tax + total_embedded_non_rec_input_tax

    for st in stage_results:
        st_val = Decimal(st["stage_net_addition_exact"])
        share = (st_val / final_net_unit_rate) if final_net_unit_rate > 0 else Decimal("0")
        st["share_of_net_rate_pct"] = float(_q4(share * Decimal("100")))

    actor_waterfall: list[dict[str, Any]] = []
    for actor_name, val in actor_totals.items():
        share = (val / final_net_unit_rate) if final_net_unit_rate > 0 else Decimal("0")
        actor_waterfall.append(
            {
                "actor": actor_name,
                "value_add_target": float(_q2(val)),
                "share_pct": float(_q4(share * Decimal("100"))),
            }
        )

    confidence_shares: dict[str, Decimal] = {}
    confidence_summary: dict[str, Any] = {}
    for conf_key in ("verified_quote", "official_index", "benchmark", "assumed"):
        cval = confidence_totals[conf_key]
        cshare = (cval / final_net_unit_rate) if final_net_unit_rate > 0 else Decimal("0")
        confidence_shares[conf_key] = cshare
        confidence_summary[conf_key] = {
            "amount_target": float(_q2(cval)),
            "share_pct": float(_q4(cshare * Decimal("100"))),
        }

    aace_class = _classify_aace(confidence_shares)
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
    eng_amt = category_totals["energy"]
    sub_amt = category_totals["subcontract"]
    oth_amt = category_totals["other"]

    ratio_to_driver = {
        "material_and_consumables_share_pct": _pct_of_net(mat_amt),
        "labor_share_pct": _pct_of_net(lab_amt),
        "equipment_share_pct": _pct_of_net(eqp_amt),
        "logistics_and_customs_share_pct": _pct_of_net(log_amt + total_adders),
        "energy_share_pct": _pct_of_net(eng_amt),
        "subcontract_direct_share_pct": _pct_of_net(sub_amt),
        "other_direct_share_pct": _pct_of_net(oth_amt),
        "fixed_amortized_share_pct": _pct_of_net(total_fixed_amortized),
        "lump_sum_component_count": lump_sum_count,
        "fx_exposed_direct_share_pct": _pct_of_net(total_fx_exposed_direct),
        "upstream_margins_share_pct": _pct_of_net(total_margins),
        "non_recoverable_tax_leakage_share_pct": _pct_of_net(combined_non_rec_tax),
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
        m_low = _d(mkt_cfg.get("low"), "project.optional_market_reference_range.low")
        m_high = _d(mkt_cfg.get("high"), "project.optional_market_reference_range.high")
        if m_low < 0 or m_high <= 0 or m_low > m_high:
            raise ValidationError(
                f"Invalid market_reference_range [{m_low}, {m_high}]: require 0 <= low <= high and high > 0."
            )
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
            "source_url": str(mkt_cfg.get("source_url") or ""),
            "as_of": str(mkt_cfg.get("as_of") or ""),
            "notes": str(mkt_cfg.get("notes") or ""),
        }

    # Cold-Eye Practitioner Diagnostics (AACE RP 31R-03)
    diagnostics: list[dict[str, Any]] = []

    # Check 1: Explicit dry-to-wet mortar consolidation under Hard Math Lock
    all_eval_comps = [c for st in stage_results for c in st["components"]]
    cement_comps = [
        c for c in all_eval_comps
        if c["category"] == "material" and ("cement" in f"{c['id']} {c['name']}".lower() or "أسمنت" in c["name"])
    ]
    sand_comps = [
        c for c in all_eval_comps
        if c["category"] == "material" and ("sand" in f"{c['id']} {c['name']}".lower() or "رمل" in c["name"])
    ]
    if cement_comps and sand_comps and final_net_unit_rate > 0:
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
    unstripped_formal_bulk = [
        c["id"]
        for c in all_eval_comps
        if c["category"] == "material"
        and c["includes_tax_pct"] == 0.0
        and any(
            kw in f"{c['id']} {c['name']}".lower()
            for kw in ("rmc", "ready-mix", "خرسانة جاهزة", "rebar", "حديد تسليح", "حديد عز", "cement", "أسمنت")
        )
    ]
    if unstripped_formal_bulk:
        diagnostics.append(
            {
                "code": "FORMAL_BULK_MISSING_VAT_STRIP_CHECK",
                "severity": "warning",
                "components": unstripped_formal_bulk,
                "message": (
                    f"Formal industrial material(s) {unstripped_formal_bulk} have includes_tax_pct=0.0. "
                    "Published ready-mix concrete (RMC), steel rebar, and bagged/bulk cement bulletins in VAT "
                    "jurisdictions are quoted VAT-inclusive — set includes_tax_pct (e.g. 0.14) so embedded VAT is "
                    "explicitly separated rather than double-counted inside Direct Cost."
                ),
            }
        )

    # Check 2c: Missing statutory output tax stage object
    has_any_stage_tax = any(st.get("tax") is not None for st in stage_results)
    if not has_any_stage_tax:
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

    # Check 3: Rounded integer non-recoverable transitional/schedule output tax check
    for st in stage_results:
        t_info = st.get("tax")
        if t_info and (not t_info["recoverable"]) and 0.0 < t_info["pct"] < 0.10:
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
    if item_unit.strip().lower() in ("kg", "ton", "t", "tonne"):
        unit_mass_kg = 1.0 if item_unit.strip().lower() == "kg" else 1000.0
        excess_cladding_area = [
            c["id"]
            for c in all_eval_comps
            if c["category"] in ("material", "consumable")
            and c["unit"].strip().lower() in ("m2", "sqm", "m²")
            and (c["net_qty_per_unit"] / unit_mass_kg) > 0.08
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
        if t_info and (not t_info["recoverable"]) and 0.0 < t_info["pct"] < 0.10:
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
                            "(e.g., 'Ministerial Decree No. 418 of 2025 — 5.04% non-creditable')."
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
    if asker_role.lower() in ("main contractor", "general contractor", "المقاول العام") and total_margins == 0:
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
    if has_quarry_mat and log_amt > 0 and lump_sum_count == 0 and (log_amt * analysis_qty) < Decimal("1200"):
        diagnostics.append(
            {
                "code": "SMALL_BATCH_FRACTIONAL_HAULAGE_CHECK",
                "severity": "warning",
                "total_project_logistics": float(_q2(log_amt * analysis_qty)),
                "message": (
                    f"Total project quarry haulage across {float(analysis_qty):g} {item_unit} is only "
                    f"{float(_q2(log_amt * analysis_qty)):,.2f} {target_currency} (with 0 lump_sum_amortized truck trips). "
                    "Small batches cannot hire a tipper truck at fractional semi-trailer m3 rates; model discrete tipper trip(s) "
                    "via cost_basis='lump_sum_amortized' plus site offloading/vertical hoisting."
                ),
            }
        )

    # Check 6b: Small concrete pour (<=25 m3) missing discrete lump_sum_amortized mobilization/callout lots
    if (
        item_unit.strip().lower() in ("m3", "m³", "م3")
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
                    "or clay kiln bricks. Primary smelter billet bulletins and clay brick kiln truckloads are quoted Excl. VAT "
                    "(includes_tax_pct=0.0) — stripping VAT under-estimates material Direct Cost by ~12.3%."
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
    if unhauled_origin_materials and (log_amt + total_adders) == 0:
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
                    "in a VAT-recoverable contract. B2C retail quotes typically include VAT — verify and set includes_tax_pct to avoid double-taxing."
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
                "severity": "warning",
                "metric_days": oldest["age_days"],
                "message": (
                    f"{len(stale_components)} component(s) rely on price data >45 days older than analysis_date "
                    f"(oldest: '{oldest['component_name']}' at {oldest['age_days']} days). Re-verify current-month spot quotes."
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

    return {
        "schema_version": "1.0",
        "project": {
            "item_name": item_name,
            "asker_role": asker_role,
            "item_unit": item_unit,
            "analysis_quantity": float(_q2(analysis_qty)),
            "analysis_quantity_exact": float(analysis_qty),
            "target_currency": target_currency,
            "location": str(project.get("location") or ""),
            "depth_level": str(project.get("depth_level") or "L2_INDUSTRIAL"),
            "analysis_date": analysis_date_str,
            "specification_summary": str(project.get("specification_summary") or ""),
        },
        "fx_rates": fx_rates,
        "summary": {
            "net_unit_rate_ex_recoverable_tax": float(_q2(final_net_unit_rate)),
            "recoverable_tax_per_unit": float(_q2(total_recoverable_tax)),
            "non_recoverable_tax_per_unit": float(_q2(total_non_recoverable_tax)),
            "embedded_recoverable_input_tax_per_unit": float(_q2(total_embedded_rec_input_tax)),
            "embedded_non_recoverable_input_tax_per_unit": float(_q2(total_embedded_non_rec_input_tax)),
            "gross_unit_rate_incl_tax": float(_q2(final_gross_unit_rate)),
            "total_actor_margins_per_unit": float(_q2(total_margins)),
            "total_actor_margins_share_pct": float(
                _q4((total_margins / final_net_unit_rate * Decimal("100")) if final_net_unit_rate > 0 else Decimal("0"))
            ),
            "total_project_net_cost": float(_q2(final_net_unit_rate * analysis_qty)),
            "total_project_gross_cost": float(_q2(final_gross_unit_rate * analysis_qty)),
            "aace_class": aace_class,
            "aace_label": band["label"],
            "confidence_band_low_pct": float(band["low_pct"] * Decimal("100")),
            "confidence_band_high_pct": float(band["high_pct"] * Decimal("100")),
            "confidence_band_low_rate": float(low_rate),
            "confidence_band_high_rate": float(high_rate),
        },
        "ratio_to_driver": ratio_to_driver,
        "confidence_breakdown": confidence_summary,
        "actor_waterfall": actor_waterfall,
        "stages": stage_results,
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
) -> Decimal:
    """Zero-allocation Decimal pass returning exact Direct Cost (identical math to _evaluate_core)."""
    fx_cache: dict[str, Decimal] = {target_currency: Decimal("1")}
    running_net_cost = Decimal("0")

    for stage in ordered_stages:
        stage_direct_cost = Decimal("0")
        for comp in stage.get("components") or []:
            cost_basis = comp.get("cost_basis") or "per_unit"
            raw_qty = _d(comp.get("quantity_per_unit", 1))
            conv_mult = _d(comp.get("conversion_multiplier", 1))
            effective_qty = (raw_qty if cost_basis == "per_unit" else (raw_qty / analysis_qty)) * conv_mult

            raw_uc = _d(comp.get("unit_cost", 0))
            disc_pct = _d(comp.get("commercial_discount_pct", 0))
            inc_tax_pct = _d(comp.get("includes_tax_pct", 0))
            comp_tax_rec = bool(comp.get("tax_recoverable", True))
            unit_cost, _, _ = _resolve_effective_unit_cost(raw_uc, disc_pct, inc_tax_pct, comp_tax_rec)

            cur = (comp.get("currency") or target_currency).upper()
            fx_rate = fx_cache.get(cur)
            if fx_rate is None:
                fx_rate = _get_fx_rate(cur, target_currency, fx_rates)
                fx_cache[cur] = fx_rate

            raw_cat_f = comp.get("category")
            cat_f = (
                _STAGE_TYPE_TO_CATEGORY.get(str(stage.get("stage_type") or "process"), "other")
                if raw_cat_f is None
                else str(raw_cat_f).strip().lower()
            )
            loss_mode = str(comp.get("loss_mode") or stage.get("loss_mode") or "compounding").strip()
            raw_losses = comp.get("losses_pct")
            if raw_losses is None:
                c_sl = (
                    comp.get("loss_pct")
                    if comp.get("loss_pct") is not None
                    else (comp.get("waste_pct") if comp.get("waste_pct") is not None else comp.get("loss_rate"))
                )
                if c_sl is not None:
                    sl = _d(c_sl)
                    loss_mult = (
                        Decimal("1")
                        if sl == 0
                        else (Decimal("1") + sl if loss_mode == "additive" else Decimal("1") / (Decimal("1") - sl))
                    )
                elif cost_basis == "per_unit" and cat_f in ("material", "consumable"):
                    st_lr = stage.get("losses_pct")
                    if isinstance(st_lr, list):
                        loss_mult = _compute_loss_multiplier([_d(x) for x in st_lr], loss_mode)
                    else:
                        s_sl = (
                            stage.get("loss_rate")
                            if stage.get("loss_rate") is not None
                            else (stage.get("loss_pct") if stage.get("loss_pct") is not None else stage.get("waste_pct"))
                        )
                        sl = _d(s_sl) if s_sl is not None else Decimal("0")
                        loss_mult = (
                            Decimal("1")
                            if sl == 0
                            else (Decimal("1") + sl if loss_mode == "additive" else Decimal("1") / (Decimal("1") - sl))
                        )
                else:
                    loss_mult = Decimal("1")
            else:
                losses = [_d(x) for x in raw_losses]
                loss_mult = _compute_loss_multiplier(losses, loss_mode)

            stage_direct_cost += _q2(effective_qty * loss_mult * unit_cost * fx_rate)

        stage_adders_total = Decimal("0")
        for adder in stage.get("percentage_adders") or []:
            pct = _d(adder.get("pct", 0))
            basis = adder.get("basis") or "stage_direct"
            if basis == "stage_direct":
                base_amt = stage_direct_cost
            elif basis == "stage_total":
                base_amt = stage_direct_cost + stage_adders_total
            else:
                base_amt = running_net_cost + stage_direct_cost + stage_adders_total
            stage_adders_total += _q2(base_amt * pct)

        stage_pre_margin = stage_direct_cost + stage_adders_total

        margin_cfg = stage.get("margin")
        margin_amount = Decimal("0")
        if isinstance(margin_cfg, dict):
            mpct = _d(margin_cfg.get("pct", 0))
            if mpct > 0:
                mmode = margin_cfg.get("mode") or "markup"
                mbasis = margin_cfg.get("basis") or "cumulative_cost"
                if mbasis == "stage_direct":
                    mbase = stage_direct_cost
                elif mbasis == "stage_total":
                    mbase = stage_pre_margin
                else:
                    mbase = running_net_cost + stage_pre_margin
                margin_amount = _q2(_compute_margin(mbase, mpct, mmode))

        tax_cfg = stage.get("tax")
        non_rec_tax = Decimal("0")
        if isinstance(tax_cfg, dict) and not bool(tax_cfg.get("recoverable", True)):
            tpct = _d(tax_cfg.get("pct", 0))
            if tpct > 0:
                tbasis = tax_cfg.get("basis") or "cumulative_cost"
                if tbasis == "stage_direct":
                    tbase = stage_direct_cost
                elif tbasis == "stage_total":
                    tbase = stage_pre_margin + margin_amount
                else:
                    tbase = running_net_cost + stage_pre_margin + margin_amount
                non_rec_tax = _q2(tbase * tpct)

        running_net_cost += stage_pre_margin + margin_amount + non_rec_tax

    return _q2(running_net_cost)


def _run_sensitivity(
    data: dict[str, Any],
    ordered_stages: list[dict[str, Any]],
    base_result: dict[str, Any],
    base_net_rate: Decimal,
    max_component_candidates: int = 24,
) -> list[dict[str, Any]]:
    """Fast zero-deepcopy sensitivity pass (-10%, +10%, +20%) on FX and top cost components."""
    if base_net_rate <= 0:
        return []

    drivers: list[dict[str, Any]] = []
    fx_rates = data.get("fx_rates") or {}
    target_cur = str(data["project"].get("target_currency", "USD")).upper()
    analysis_qty = _d(data["project"].get("analysis_quantity", 1))

    for cur in sorted(fx_rates.keys()):
        if cur.upper() == target_cur:
            continue
        orig_entry = fx_rates[cur]
        is_dict = isinstance(orig_entry, dict)
        orig_val = orig_entry["rate"] if is_dict else orig_entry
        base_dec = _d(orig_val)
        impacts: dict[str, float] = {}
        try:
            for label, mult in (("minus_10", Decimal("0.90")), ("plus_10", Decimal("1.10")), ("plus_20", Decimal("1.20"))):
                new_str = str(base_dec * mult)
                if is_dict:
                    orig_entry["rate"] = new_str
                else:
                    fx_rates[cur] = new_str
                new_rate = _fast_net_cost(ordered_stages, analysis_qty, target_cur, fx_rates)
                impacts[label] = float(_q2(new_rate - base_net_rate))
        finally:
            if is_dict:
                orig_entry["rate"] = orig_val
            else:
                fx_rates[cur] = orig_val

        if impacts["plus_10"] != 0 or impacts["minus_10"] != 0:
            drivers.append(
                {
                    "driver": f"FX Rate ({cur} -> {target_cur})",
                    "driver_type": "fx",
                    "delta_minus_10_pct": impacts["minus_10"],
                    "delta_plus_10_pct": impacts["plus_10"],
                    "delta_plus_20_pct": impacts["plus_20"],
                    "swing_abs": abs(impacts["plus_10"]) + abs(impacts["minus_10"]),
                }
            )

    ranked_comps: list[tuple[float, dict[str, Any], str]] = []
    for st_raw, st_res in zip(ordered_stages, base_result["stages"]):
        raw_comps = st_raw.get("components") or []
        res_comps = st_res.get("components") or []
        sname = st_res["name"]
        for c_raw, c_res in zip(raw_comps, res_comps):
            if c_res["cost_target"] > 0:
                ranked_comps.append((c_res["cost_target"], c_raw, f"{sname} — {c_res['name']}"))

    ranked_comps.sort(key=lambda item: item[0], reverse=True)
    for _, comp_dict, label in ranked_comps[:max_component_candidates]:
        has_uc = "unit_cost" in comp_dict
        orig_uc = comp_dict.get("unit_cost", 0)
        base_uc = _d(orig_uc)
        impacts = {}
        try:
            for key, mult in (("minus_10", Decimal("0.90")), ("plus_10", Decimal("1.10")), ("plus_20", Decimal("1.20"))):
                comp_dict["unit_cost"] = str(base_uc * mult)
                new_rate = _fast_net_cost(ordered_stages, analysis_qty, target_cur, fx_rates)
                impacts[key] = float(_q2(new_rate - base_net_rate))
        finally:
            if has_uc:
                comp_dict["unit_cost"] = orig_uc
            else:
                comp_dict.pop("unit_cost", None)

        if impacts["plus_10"] != 0 or impacts["minus_10"] != 0:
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


def analyze_cost_graph(data: dict[str, Any], include_sensitivity: bool = True) -> dict[str, Any]:
    """Validate, topologically order, and deterministically evaluate a CostAnatomy JSON graph."""
    if not isinstance(data, dict):
        raise ValidationError("Root JSON must be an object.")
    raw_stages = data.get("stages")
    if not isinstance(raw_stages, list) or not raw_stages:
        raise ValidationError("'stages' must be a non-empty list.")
    ordered_stages = _topological_sort_stages(raw_stages)

    result = _evaluate_core(data, _pre_sorted_stages=ordered_stages)
    base_net = Decimal(str(result["summary"]["net_unit_rate_ex_recoverable_tax"]))
    result["sensitivity"] = (
        _run_sensitivity(data, ordered_stages, result, base_net) if include_sensitivity else []
    )
    return result


def load_and_analyze(json_path: str | Path, include_sensitivity: bool = True) -> dict[str, Any]:
    """Load a Cost Graph JSON file from disk and evaluate it."""
    path = Path(json_path)
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return analyze_cost_graph(data, include_sensitivity=include_sensitivity)
