"""Deterministic, trade-agnostic Cost-Graph calculation engine for CostAnatomy.

Zero external dependencies (100% Python 3 Standard Library).
Uses decimal.Decimal throughout for exact financial arithmetic.
"""

from __future__ import annotations

import copy
import json
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path
from typing import Any


VALID_CONFIDENCE = {"verified_quote", "official_index", "benchmark", "assumed"}
VALID_LOSS_MODES = {"compounding", "additive"}
VALID_MARGIN_MODES = {"markup", "margin"}
VALID_BASIS = {"stage_direct", "stage_total", "cumulative_cost"}
VALID_COST_BASIS = {"per_unit", "lump_sum_amortized"}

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
    """Safely convert numeric/string input to Decimal."""
    if value is None:
        return Decimal("0")
    if isinstance(value, bool):
        raise ValidationError(f"Field '{field}' must be numeric, not boolean.")
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"Invalid numeric value for '{field}': {value!r}") from exc


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _get_fx_rate(currency: str, target_currency: str, fx_rates: dict[str, Any]) -> Decimal:
    cur = (currency or target_currency).upper()
    tgt = target_currency.upper()
    if cur == tgt:
        return Decimal("1")
    if cur not in fx_rates:
        raise ValidationError(
            f"Missing FX rate for currency '{cur}' -> '{tgt}'. Provide it under 'fx_rates.{cur}'."
        )
    entry = fx_rates[cur]
    rate_val = entry.get("rate") if isinstance(entry, dict) else entry
    rate = _d(rate_val, f"fx_rates.{cur}")
    if rate <= 0:
        raise ValidationError(f"FX rate for '{cur}' must be > 0, got {rate}.")
    return rate


def _validate_stage_dependencies(stages: list[dict[str, Any]]) -> None:
    """Detect duplicate IDs or dependency cycles (pure-stdlib DFS)."""
    ids = [s.get("id") for s in stages]
    if any(not sid for sid in ids):
        raise ValidationError("Every stage must have a non-empty 'id'.")
    if len(set(ids)) != len(ids):
        raise ValidationError("Duplicate stage IDs detected in 'stages'.")

    adj: dict[str, list[str]] = {s["id"]: list(s.get("depends_on", [])) for s in stages}
    for sid, deps in adj.items():
        for dep in deps:
            if dep not in adj:
                raise ValidationError(f"Stage '{sid}' depends on unknown stage '{dep}'.")

    state: dict[str, int] = {sid: 0 for sid in adj}

    def dfs(node: str) -> None:
        state[node] = 1
        for nxt in adj[node]:
            if state[nxt] == 1:
                raise ValidationError(f"Dependency cycle detected involving stage '{nxt}'.")
            if state[nxt] == 0:
                dfs(nxt)
        state[node] = 2

    for sid in adj:
        if state[sid] == 0:
            dfs(sid)


def _compute_loss_multiplier(losses: list[Decimal], mode: str) -> Decimal:
    """Compute material/process loss multiplier.

    - compounding: product(1 / (1 - w_i)) for sequential scrap/yield stages
    - additive:    1 + sum(w_i)
    """
    if mode not in VALID_LOSS_MODES:
        raise ValidationError(f"Invalid loss_mode '{mode}'. Expected one of {VALID_LOSS_MODES}.")
    if not losses:
        return Decimal("1")
    if mode == "additive":
        total = sum(losses, Decimal("0"))
        if total < 0:
            raise ValidationError("Loss percentages cannot be negative.")
        return Decimal("1") + total

    mult = Decimal("1")
    for w in losses:
        if w < 0 or w >= Decimal("1"):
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


def _evaluate_core(data: dict[str, Any]) -> dict[str, Any]:
    """Core deterministic pass without sensitivity recursion."""
    if not isinstance(data, dict):
        raise ValidationError("Root JSON must be an object.")

    project = data.get("project")
    if not isinstance(project, dict):
        raise ValidationError("Missing required 'project' object.")

    item_name = str(project.get("item_name") or "").strip()
    if not item_name:
        raise ValidationError("project.item_name is required.")

    item_unit = str(project.get("item_unit") or "unit").strip()
    target_currency = str(project.get("target_currency") or "USD").strip().upper()
    analysis_qty = _d(project.get("analysis_quantity", 1), "project.analysis_quantity")
    if analysis_qty <= 0:
        raise ValidationError("project.analysis_quantity must be > 0.")

    fx_rates = data.get("fx_rates") or {}
    if not isinstance(fx_rates, dict):
        raise ValidationError("'fx_rates' must be an object.")

    stages = data.get("stages")
    if not isinstance(stages, list) or not stages:
        raise ValidationError("'stages' must be a non-empty list.")
    _validate_stage_dependencies(stages)

    running_net_cost = Decimal("0")
    total_recoverable_tax = Decimal("0")
    total_non_recoverable_tax = Decimal("0")
    total_margins = Decimal("0")

    confidence_totals: dict[str, Decimal] = {k: Decimal("0") for k in VALID_CONFIDENCE}
    actor_totals: dict[str, Decimal] = {}
    stage_results: list[dict[str, Any]] = []
    sources_ledger: list[dict[str, Any]] = []
    seen_sources: set[tuple[str, str, str]] = set()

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

    for idx, stage in enumerate(stages, start=1):
        sid = stage["id"]
        sname = str(stage.get("name") or sid)
        actor = str(stage.get("actor") or "Unassigned Actor")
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

            raw_qty = _d(comp.get("quantity_per_unit", 1), f"{cid}.quantity_per_unit")
            if raw_qty < 0:
                raise ValidationError(f"Component '{cid}' quantity_per_unit cannot be negative.")

            effective_qty = raw_qty if cost_basis == "per_unit" else (raw_qty / analysis_qty)

            unit = str(comp.get("unit") or item_unit)
            unit_cost = _d(comp.get("unit_cost", 0), f"{cid}.unit_cost")
            if unit_cost < 0:
                raise ValidationError(f"Component '{cid}' unit_cost cannot be negative.")

            currency = str(comp.get("currency") or target_currency).upper()
            fx_rate = _get_fx_rate(currency, target_currency, fx_rates)

            loss_mode = str(comp.get("loss_mode") or "compounding")
            raw_losses = comp.get("losses_pct")
            if raw_losses is None:
                single_loss = _d(comp.get("loss_pct", 0), f"{cid}.loss_pct")
                losses = [single_loss] if single_loss > 0 else []
            else:
                losses = [_d(x, f"{cid}.losses_pct") for x in raw_losses]

            loss_mult = _compute_loss_multiplier(losses, loss_mode)
            gross_qty = effective_qty * loss_mult
            cost_native = gross_qty * unit_cost
            cost_target = cost_native * fx_rate

            conf = str(comp.get("confidence") or "assumed")
            if conf not in VALID_CONFIDENCE:
                raise ValidationError(f"Component '{cid}' invalid confidence '{conf}'.")

            stage_direct_cost += cost_target
            confidence_totals[conf] += cost_target
            record_source(f"{sname} / {cname}", comp.get("source_url"), comp.get("as_of"), conf)

            comp_results.append(
                {
                    "id": cid,
                    "name": cname,
                    "unit": unit,
                    "cost_basis": cost_basis,
                    "net_qty_per_unit": float(_q4(effective_qty)),
                    "loss_mode": loss_mode,
                    "loss_multiplier": float(_q4(loss_mult)),
                    "gross_qty_per_unit": float(_q4(gross_qty)),
                    "unit_cost_native": float(_q4(unit_cost)),
                    "currency": currency,
                    "fx_rate": float(_q4(fx_rate)),
                    "cost_target": float(_q2(cost_target)),
                    "cost_target_exact": str(cost_target),
                    "confidence": conf,
                    "source_url": comp.get("source_url") or "",
                    "as_of": comp.get("as_of") or "",
                    "notes": comp.get("notes") or "",
                }
            )

        adder_results: list[dict[str, Any]] = []
        stage_adders_total = Decimal("0")
        for adder in stage.get("percentage_adders") or []:
            aname = str(adder.get("name") or "Percentage Adder")
            pct = _d(adder.get("pct", 0), f"{sid}.{aname}.pct")
            basis = str(adder.get("basis") or "stage_direct")
            if basis not in VALID_BASIS:
                raise ValidationError(f"Stage '{sid}' adder '{aname}' invalid basis '{basis}'.")
            if basis == "stage_direct":
                base_amt = stage_direct_cost
            elif basis == "stage_total":
                base_amt = stage_direct_cost + stage_adders_total
            else:
                base_amt = running_net_cost + stage_direct_cost + stage_adders_total

            amount = base_amt * pct
            conf = str(adder.get("confidence") or "assumed")
            if conf not in VALID_CONFIDENCE:
                raise ValidationError(f"Stage '{sid}' adder '{aname}' invalid confidence '{conf}'.")
            stage_adders_total += amount
            confidence_totals[conf] += amount
            record_source(f"{sname} / {aname}", adder.get("source_url"), adder.get("as_of"), conf)

            adder_results.append(
                {
                    "name": aname,
                    "pct": float(_q4(pct)),
                    "basis": basis,
                    "base_amount": float(_q2(base_amt)),
                    "amount_target": float(_q2(amount)),
                    "confidence": conf,
                    "source_url": adder.get("source_url") or "",
                    "as_of": adder.get("as_of") or "",
                }
            )

        stage_pre_margin = stage_direct_cost + stage_adders_total

        margin_cfg = stage.get("margin")
        margin_amount = Decimal("0")
        margin_info: dict[str, Any] | None = None
        if isinstance(margin_cfg, dict) and _d(margin_cfg.get("pct", 0), f"{sid}.margin.pct") > 0:
            mpct = _d(margin_cfg.get("pct", 0), f"{sid}.margin.pct")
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

            margin_amount = _compute_margin(mbase, mpct, mmode)
            mconf = str(margin_cfg.get("confidence") or "benchmark")
            if mconf not in VALID_CONFIDENCE:
                raise ValidationError(f"Stage '{sid}' invalid margin confidence '{mconf}'.")
            confidence_totals[mconf] += margin_amount
            total_margins += margin_amount
            mlabel = str(margin_cfg.get("label") or f"{actor} {mmode.title()}")
            record_source(f"{sname} / {mlabel}", margin_cfg.get("source_url"), margin_cfg.get("as_of"), mconf)

            margin_info = {
                "label": mlabel,
                "mode": mmode,
                "basis": mbasis,
                "pct": float(_q4(mpct)),
                "base_amount": float(_q2(mbase)),
                "amount_target": float(_q2(margin_amount)),
                "confidence": mconf,
            }

        tax_cfg = stage.get("tax")
        tax_amount = Decimal("0")
        tax_recoverable = True
        tax_info: dict[str, Any] | None = None
        if isinstance(tax_cfg, dict) and _d(tax_cfg.get("pct", 0), f"{sid}.tax.pct") > 0:
            tpct = _d(tax_cfg.get("pct", 0), f"{sid}.tax.pct")
            tbasis = str(tax_cfg.get("basis") or "cumulative_cost")
            if tbasis not in VALID_BASIS:
                raise ValidationError(f"Stage '{sid}' invalid tax basis '{tbasis}'.")
            tax_recoverable = bool(tax_cfg.get("recoverable", True))
            if tbasis == "stage_direct":
                tbase = stage_direct_cost
            elif tbasis == "stage_total":
                tbase = stage_pre_margin + margin_amount
            else:
                tbase = running_net_cost + stage_pre_margin + margin_amount

            tax_amount = tbase * tpct
            tname = str(tax_cfg.get("name") or "Tax")
            tconf = str(tax_cfg.get("confidence") or "official_index")
            if tconf not in VALID_CONFIDENCE:
                raise ValidationError(f"Stage '{sid}' invalid tax confidence '{tconf}'.")
            if tax_recoverable:
                total_recoverable_tax += tax_amount
            else:
                total_non_recoverable_tax += tax_amount
                confidence_totals[tconf] += tax_amount
            record_source(f"{sname} / {tname}", tax_cfg.get("source_url"), tax_cfg.get("as_of"), tconf)

            tax_info = {
                "name": tname,
                "pct": float(_q4(tpct)),
                "basis": tbasis,
                "recoverable": tax_recoverable,
                "base_amount": float(_q2(tbase)),
                "amount_target": float(_q2(tax_amount)),
                "confidence": tconf,
            }

        stage_net_addition = stage_pre_margin + margin_amount + (Decimal("0") if tax_recoverable else tax_amount)
        running_net_cost += stage_net_addition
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

    final_net_unit_rate = running_net_cost
    final_gross_unit_rate = running_net_cost + total_recoverable_tax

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
    low_rate = final_net_unit_rate * (Decimal("1") + band["low_pct"])
    high_rate = final_net_unit_rate * (Decimal("1") + band["high_pct"])

    quote_check: dict[str, Any] | None = None
    quoted_raw = project.get("optional_quoted_unit_price")
    if quoted_raw is not None:
        quoted = _d(quoted_raw, "project.optional_quoted_unit_price")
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

    return {
        "schema_version": "1.0",
        "project": {
            "item_name": item_name,
            "asker_role": str(project.get("asker_role") or "Main Contractor"),
            "item_unit": item_unit,
            "analysis_quantity": float(_q2(analysis_qty)),
            "target_currency": target_currency,
            "location": str(project.get("location") or ""),
            "depth_level": str(project.get("depth_level") or "L2_INDUSTRIAL"),
            "analysis_date": str(project.get("analysis_date") or ""),
            "specification_summary": str(project.get("specification_summary") or ""),
        },
        "fx_rates": fx_rates,
        "summary": {
            "net_unit_rate_ex_recoverable_tax": float(_q2(final_net_unit_rate)),
            "recoverable_tax_per_unit": float(_q2(total_recoverable_tax)),
            "non_recoverable_tax_per_unit": float(_q2(total_non_recoverable_tax)),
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
            "confidence_band_low_rate": float(_q2(low_rate)),
            "confidence_band_high_rate": float(_q2(high_rate)),
        },
        "confidence_breakdown": confidence_summary,
        "actor_waterfall": actor_waterfall,
        "stages": stage_results,
        "quote_check": quote_check,
        "sources_ledger": sources_ledger,
    }


def _run_sensitivity(data: dict[str, Any], base_net_rate: Decimal) -> list[dict[str, Any]]:
    """Run deterministic -10%, +10%, +20% sensitivity on top cost components and FX rates."""
    if base_net_rate <= 0:
        return []

    drivers: list[dict[str, Any]] = []

    for cur in sorted((data.get("fx_rates") or {}).keys()):
        if cur.upper() == str(data["project"].get("target_currency", "USD")).upper():
            continue
        impacts = {}
        for label, mult in (("minus_10", Decimal("0.90")), ("plus_10", Decimal("1.10")), ("plus_20", Decimal("1.20"))):
            cloned = copy.deepcopy(data)
            entry = cloned["fx_rates"][cur]
            if isinstance(entry, dict):
                entry["rate"] = str(_d(entry["rate"]) * mult)
            else:
                cloned["fx_rates"][cur] = str(_d(entry) * mult)
            new_rate = Decimal(str(_evaluate_core(cloned)["summary"]["net_unit_rate_ex_recoverable_tax"]))
            impacts[label] = float(_q2(new_rate - base_net_rate))
        if impacts["plus_10"] != 0:
            drivers.append(
                {
                    "driver": f"FX Rate ({cur} -> {data['project']['target_currency']})",
                    "driver_type": "fx",
                    "delta_minus_10_pct": impacts["minus_10"],
                    "delta_plus_10_pct": impacts["plus_10"],
                    "delta_plus_20_pct": impacts["plus_20"],
                    "swing_abs": abs(impacts["plus_10"]) + abs(impacts["minus_10"]),
                }
            )

    comp_candidates: list[tuple[int, int, str]] = []
    for s_idx, stage in enumerate(data.get("stages") or []):
        for c_idx, comp in enumerate(stage.get("components") or []):
            comp_candidates.append((s_idx, c_idx, f"{stage.get('name', stage['id'])} — {comp.get('name', 'Component')}"))

    for s_idx, c_idx, label in comp_candidates:
        impacts = {}
        for key, mult in (("minus_10", Decimal("0.90")), ("plus_10", Decimal("1.10")), ("plus_20", Decimal("1.20"))):
            cloned = copy.deepcopy(data)
            c = cloned["stages"][s_idx]["components"][c_idx]
            c["unit_cost"] = str(_d(c.get("unit_cost", 0)) * mult)
            new_rate = Decimal(str(_evaluate_core(cloned)["summary"]["net_unit_rate_ex_recoverable_tax"]))
            impacts[key] = float(_q2(new_rate - base_net_rate))
        if impacts["plus_10"] != 0:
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
    """Validate and deterministically evaluate a universal CostAnatomy JSON graph."""
    result = _evaluate_core(data)
    base_net = Decimal(str(result["summary"]["net_unit_rate_ex_recoverable_tax"]))
    result["sensitivity"] = _run_sensitivity(data, base_net) if include_sensitivity else []
    return result


def load_and_analyze(json_path: str | Path, include_sensitivity: bool = True) -> dict[str, Any]:
    """Load a Cost Graph JSON file from disk and evaluate it."""
    path = Path(json_path)
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return analyze_cost_graph(data, include_sensitivity=include_sensitivity)
