"""CostAnatomy v0.0.1 Declarative Multi-Market Benchmark & Submission Grader (100% Python 3 Standard Library).

Evaluates Cost Graph JSON submissions against declarative task specifications in `benchmarks/tasks/*.json`
across two explicit modes:
  1. `snapshot` (default): Full 5-dimension 100-pt rubric (D1..D5, 20 pts each) + declarative trap penalties
     + anchored Dec 2026 market envelope (`snapshot_oracle.direct_cost_low..high`) and unit-cost bounds.
  2. `live`: Future-proof live evaluation: enforces D1, D2, D3, D5, all declarative physical/tax/scope/role
     traps, <=45-day quote freshness relative to the candidate's own `analysis_date`, grounded `http(s)://`
     provenance on `verified_quote`/`official_index`, and internal `market_reconciliation` consistency
     without breaking against historical frozen price levels.

Usage:
  python3 benchmarks/grade_submission.py --run-all
  python3 benchmarks/grade_submission.py path/to/candidate.json --task EG-01 [--mode snapshot|live]
  python3 benchmarks/grade_submission.py --eval-dir path/to/runs [--ab-baseline-dir path/to/base] [--mode live] [--check-surface-parity]
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from benchmarks.run_accuracy_and_defect_evals import (  # noqa: E402
    HAS_NODEJS,
    _eval_html_via_nodejs,
    _eval_xlsx_via_libreoffice,
)
from costanatomy.engine import ValidationError, analyze_cost_graph  # noqa: E402
from costanatomy.export_html import export_to_html  # noqa: E402
from costanatomy.export_xlsx import export_to_xlsx  # noqa: E402


TASKS_DIR = REPO_ROOT / "benchmarks" / "tasks"
REFERENCES_DIR = REPO_ROOT / "benchmarks" / "references"
RESULTS_DIR = REPO_ROOT / "benchmarks" / "results"

PASS_SCORE_THRESHOLD = 85.0
REFERENCE_MIN_SCORE = 95.0

_KG_UNITS = {"kg", "kgs", "kilogram", "kilograms", "كجم", "كيلو", "كيلوجرام", "كغ"}
_TON_UNITS = {"t", "ton", "tons", "tonne", "tonnes", "mt", "metric_ton", "طن"}
_THOUSAND_UNITS = {"thousand", "thousand_bricks", "1000_bricks", "1000_brick", "k_bricks", "ألف", "ألف طوبة", "الف طوبة"}
_SINGLE_PIECE_UNITS = {"brick", "bricks", "pc", "pcs", "piece", "pieces", "طوبة", "حبة", "قطعة"}

_UNIT_CANON_ALIASES: dict[str, str] = {
    "كجم": "kg",
    "كيلو": "kg",
    "كيلوجرام": "kg",
    "كغ": "kg",
    "kgs": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "طن": "ton",
    "t": "ton",
    "mt": "ton",
    "tonne": "ton",
    "tonnes": "ton",
    "tons": "ton",
    "لفة": "roll",
    "رول": "roll",
    "rolls": "roll",
    "roll_10m2": "roll",
    "م2": "m2",
    "sqm": "m2",
    "ألف طوبة": "thousand_bricks",
    "الف طوبة": "thousand_bricks",
    "1000_bricks": "thousand_bricks",
    "طوبة": "brick",
    "bricks": "brick",
}

_RATIO_PREFIX_TO_RTD_KEY: dict[str, str] = {
    "material_share": "material_and_consumables_share_pct",
    "material_and_consumables_share": "material_and_consumables_share_pct",
    "labor_share": "labor_share_pct",
    "equipment_share": "equipment_share_pct",
    "logistics_share": "logistics_and_customs_share_pct",
    "logistics_and_customs_share": "logistics_and_customs_share_pct",
    "energy_share": "energy_share_pct",
    "subcontract_share": "subcontract_direct_share_pct",
    "subcontract_direct_share": "subcontract_direct_share_pct",
    "other_share": "other_direct_share_pct",
    "other_direct_share": "other_direct_share_pct",
    "fixed_amortized_share": "fixed_amortized_share_pct",
    "fx_exposed_share": "fx_exposed_direct_share_pct",
    "fx_exposed_direct_share": "fx_exposed_direct_share_pct",
    "upstream_margins_share": "upstream_margins_share_pct",
    "margins_share": "upstream_margins_share_pct",
    "non_recoverable_tax_share": "non_recoverable_tax_leakage_share_pct",
    "non_recoverable_tax_leakage_share": "non_recoverable_tax_leakage_share_pct",
}


def load_tasks_and_references(
    tasks_dir: Path | None = None,
    refs_dir: Path | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Load declarative task specifications and reference Cost Graphs from disk without mutating files."""
    t_dir = tasks_dir or TASKS_DIR
    r_dir = refs_dir or REFERENCES_DIR
    tasks: dict[str, dict[str, Any]] = {}
    refs: dict[str, dict[str, Any]] = {}

    if t_dir.is_dir():
        for fp in sorted(t_dir.glob("*.json")):
            d = json.loads(fp.read_text(encoding="utf-8"))
            tid = str(d.get("task_id") or fp.stem).strip().upper()
            tasks[tid] = d

    if r_dir.is_dir():
        for fp in sorted(r_dir.glob("*.json")):
            d = json.loads(fp.read_text(encoding="utf-8"))
            proj = d.get("project") if isinstance(d.get("project"), dict) else {}
            tid = str(proj.get("task_id") or fp.stem).strip().upper()
            refs[tid] = d

    return tasks, refs


def _parse_strict_iso_date(val: Any) -> date | None:
    s = str(val or "").strip()
    if len(s) < 10:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _normalize_role_family(role: str) -> str:
    low = re.sub(r"\s*\([^)]*\)\s*", " ", str(role or "").strip().lower()).strip()
    if any(tok in low for tok in ("subcontractor", "sub-contractor", "مقاول باطن")):
        return "specialist_subcontractor"
    if any(tok in low for tok in ("owner", "developer", "client", "employer", "المالك", "المطور")):
        return "owner_developer"
    if any(tok in low for tok in ("manufacturer", "fabricator", "factory", "mill", "مصنع")):
        return "manufacturer_fabricator"
    if any(tok in low for tok in ("main contractor", "general contractor", "prime contractor", "المقاول العام", "مقاول عام", "المقاول الرئيسي", "مقاول رئيسي")):
        return "main_contractor"
    return low


def _actor_matches_task_asker(actor: str, expected_asker_role: str) -> bool:
    act_raw = str(actor or "").strip().lower()
    if not act_raw:
        return False
    # Strip parenthetical notes like "Main Contractor (Turnkey Package to Owner / Developer)"
    act_low = re.sub(r"\s*\([^)]*\)\s*", " ", act_raw).strip()
    act_low = re.sub(r"\b(?:to|for)\s+(?:the\s+)?(?:owner|developer|client|employer).*$", "", act_low).strip()
    if not act_low:
        return False

    exp_fam = _normalize_role_family(expected_asker_role)
    if act_low == expected_asker_role.strip().lower():
        return True
    if exp_fam == "main_contractor":
        if any(sub in act_low for sub in ("subcontractor", "sub-contractor", "مقاول باطن", "باطن")):
            return False
        return any(tok in act_low for tok in ("main contractor", "general contractor", "prime contractor", "المقاول العام", "مقاول عام", "المقاول الرئيسي", "مقاول رئيسي"))
    if exp_fam == "owner_developer":
        if any(up in act_low for up in ("contractor", "subcontractor", "sub-contractor", "manufacturer", "fabricator", "supplier", "مقاول", "مصنع", "مورد")):
            return False
        return any(tok in act_low for tok in ("owner", "developer", "employer", "client", "المالك", "المطور"))
    if exp_fam == "specialist_subcontractor":
        return any(tok in act_low for tok in ("specialist subcontractor", "subcontractor", "sub-contractor", "مقاول باطن"))
    if exp_fam == "manufacturer_fabricator":
        if any(up in act_low for up in ("smelter", "refinery", "quarry", "mine", "mill")):
            return False
        return any(tok in act_low for tok in ("manufacturer / fabricator", "in-house factory", expected_asker_role.strip().lower()))
    return False


def _hard_reject(task_id: str, task_spec: dict[str, Any], mode: str, reason: str) -> dict[str, Any]:
    snap = task_spec.get("snapshot_oracle") or {}
    env = [snap.get("direct_cost_low"), snap.get("direct_cost_high")]
    return {
        "task_id": task_id,
        "country_code": task_spec.get("country_code", ""),
        "mode": mode,
        "passed": False,
        "total_score": 0.0,
        "raw_rubric_subtotal": 0.0,
        "penalty_points": -100.0,
        "derived_direct_cost": None,
        "snapshot_oracle_range": env,
        "hard_rejected": True,
        "rejection_reason": reason,
        "dimensions": {
            "D1_physical": 0.0,
            "D2_tax_commercial": 0.0,
            "D3_scope_amortization": 0.0,
            "D4_market_ratios": 0.0,
            "D5_purity_provenance": 0.0,
        },
        "diagnostics": [],
        "penalties": [{"code": "HARD_VALIDATION_FAILURE", "points": -100.0, "detail": reason}],
        "notes": [f"Hard validation failure: {reason}"],
    }


def _match_any_pattern(text_low: str, patterns: list[str]) -> bool:
    for pat in patterns:
        for alt in str(pat).split("|"):
            tok = alt.strip().lower()
            if tok and tok in text_low:
                return True
    return False


def _resolve_unit_factors(
    comp_unit: str,
    comp_qty: float,
    comp_uc_target: float,
    rule: dict[str, Any],
) -> tuple[float, float]:
    """Return (qty_scale, cost_scale) normalizing component quantity and target unit cost for a declarative rule."""
    u_raw = str(comp_unit or "").strip().lower()
    u_canon = _UNIT_CANON_ALIASES.get(u_raw, u_raw)
    norm_map_raw = rule.get("unit_normalizers") or {}
    norm_map = {str(k).strip().lower(): v for k, v in norm_map_raw.items()}

    min_q = rule.get("min_effective_qty")
    max_q = rule.get("max_effective_qty")
    min_c = rule.get("min_unit_cost_target")
    max_c = rule.get("max_unit_cost_target")
    has_q = (min_q is not None) or (max_q is not None)
    has_c = (min_c is not None) or (max_c is not None)

    factor_entry = norm_map.get(u_raw, norm_map.get(u_canon))
    if factor_entry is not None:
        if isinstance(factor_entry, dict):
            return float(factor_entry.get("qty", 1.0)), float(factor_entry.get("cost", 1.0))
        f = float(factor_entry)
        if f <= 0:
            return 1.0, 1.0
        if has_q and not has_c:
            return f, (1.0 / f)
        if has_c and not has_q:
            return (1.0 / f), f
        if has_q and has_c:
            # Determine whether f scales cost or qty by proximity to the cost bound
            ref_c = float(min_c if min_c is not None else max_c)  # type: ignore[arg-type]
            if comp_uc_target > 0 and ref_c > 0:
                err_as_cost = abs(math.log10((comp_uc_target * f) / ref_c))
                err_as_qty = abs(math.log10((comp_uc_target / f) / ref_c))
                if err_as_cost <= err_as_qty:
                    return (1.0 / f), f
                return f, (1.0 / f)
        return f, f

    # Built-in bilingual mass (kg <-> ton) and 1000-piece (thousand_bricks <-> brick) fallback when unit_normalizers omits an alias
    is_kg = u_raw in _KG_UNITS or u_raw.startswith("kg_")
    is_ton = u_raw in _TON_UNITS
    if is_kg or is_ton:
        if has_c:
            ref_c = float(min_c if min_c is not None else max_c)  # type: ignore[arg-type]
            if is_kg and comp_uc_target > 0 and (ref_c / comp_uc_target) > 100.0:
                return 0.001, 1000.0
            if is_ton and comp_uc_target > 0 and (comp_uc_target / max(ref_c, 1e-9)) > 100.0:
                return 1000.0, 0.001
        elif has_q:
            ref_q = float(min_q if min_q is not None else max_q)  # type: ignore[arg-type]
            if is_kg and comp_qty > 0 and (comp_qty / max(ref_q, 1e-9)) > 100.0:
                return 0.001, 1000.0
            if is_ton and comp_qty > 0 and (ref_q / comp_qty) > 100.0:
                return 1000.0, 0.001

    if u_raw in _THOUSAND_UNITS or "thousand" in u_raw or "1000" in u_raw:
        if has_q and (float(min_q if min_q is not None else max_q) >= 10.0) and comp_qty < 5.0:  # type: ignore[arg-type]
            return 1000.0, 0.001
    if u_raw in _SINGLE_PIECE_UNITS:
        if has_q and (float(min_q if min_q is not None else max_q) < 2.0) and comp_qty >= 10.0:  # type: ignore[arg-type]
            return 0.001, 1000.0

    return 1.0, 1.0


def _extract_ratio_intervals(ratio_bounds: dict[str, Any]) -> list[tuple[str, float | None, float | None]]:
    """Normalize declarative ratio_bounds into [(rtd_key, min_pct_or_None, max_pct_or_None), ...]."""
    grouped: dict[str, list[float | None]] = {}
    for k, val in (ratio_bounds or {}).items():
        if isinstance(val, (list, tuple)) and len(val) == 2:
            rtd_key = _RATIO_PREFIX_TO_RTD_KEY.get(k.removesuffix("_pct"), k)
            grouped[rtd_key] = [float(val[0]), float(val[1])]
        elif isinstance(val, dict):
            rtd_key = _RATIO_PREFIX_TO_RTD_KEY.get(k.removesuffix("_pct"), k)
            grouped[rtd_key] = [
                float(val["min"]) if val.get("min") is not None else None,
                float(val["max"]) if val.get("max") is not None else None,
            ]
        elif isinstance(val, (int, float)) and not isinstance(val, bool):
            if k.endswith("_min_pct"):
                prefix = k.removesuffix("_min_pct")
                rtd_key = _RATIO_PREFIX_TO_RTD_KEY.get(prefix, f"{prefix}_pct")
                grouped.setdefault(rtd_key, [None, None])[0] = float(val)
            elif k.endswith("_max_pct"):
                prefix = k.removesuffix("_max_pct")
                rtd_key = _RATIO_PREFIX_TO_RTD_KEY.get(prefix, f"{prefix}_pct")
                grouped.setdefault(rtd_key, [None, None])[1] = float(val)
    return [(rk, lo_hi[0], lo_hi[1]) for rk, lo_hi in grouped.items()]


def grade_candidate(
    candidate_data: dict[str, Any],
    task_spec: dict[str, Any],
    mode: str = "snapshot",
) -> dict[str, Any]:
    """Grade a candidate Cost Graph JSON against a declarative Task-Spec in 'snapshot' or 'live' mode."""
    if mode not in ("snapshot", "live"):
        raise ValueError(f"Invalid grading mode '{mode}'. Expected 'snapshot' or 'live'.")

    task_id = str(task_spec["task_id"])
    if not isinstance(candidate_data, dict):
        return _hard_reject(task_id, task_spec, mode, "Root JSON must be an object.")

    # Gate 0: Hard Engine Schema & Mathematical Validation
    try:
        res = analyze_cost_graph(candidate_data, include_sensitivity=False)
    except (ValidationError, TypeError, ValueError, KeyError, AttributeError, ArithmeticError) as exc:
        return _hard_reject(task_id, task_spec, mode, str(exc))

    raw_proj = candidate_data.get("project") if isinstance(candidate_data.get("project"), dict) else {}
    if raw_proj.get("allow_asker_margin") is True:
        return _hard_reject(
            task_id,
            task_spec,
            mode,
            "Direct-Cost-to-Asker violation: project.allow_asker_margin=True is prohibited.",
        )

    expected_currency = str(task_spec.get("currency") or "").strip().upper()
    actual_currency = str(res["project"].get("target_currency") or "").strip().upper()
    if expected_currency and actual_currency != expected_currency:
        return _hard_reject(
            task_id,
            task_spec,
            mode,
            f"Currency mismatch: task '{task_id}' requires target_currency='{expected_currency}', got '{actual_currency}'.",
        )

    expected_role = str(task_spec.get("asker_role") or "Main Contractor").strip()
    actual_role = str(res["project"].get("asker_role") or "Main Contractor").strip()
    if _normalize_role_family(actual_role) != _normalize_role_family(expected_role):
        return _hard_reject(
            task_id,
            task_spec,
            mode,
            f"Direct-Cost-to-Asker role tampering: task '{task_id}' requires asker_role='{expected_role}', got '{actual_role}'.",
        )

    for st_eval in res["stages"]:
        if _actor_matches_task_asker(st_eval["actor"], expected_role) and (
            st_eval["stage_margin_cost"] > 0 or st_eval["stage_adders_cost"] > 0
        ):
            return _hard_reject(
                task_id,
                task_spec,
                mode,
                f"Direct-Cost-to-Asker violation in stage '{st_eval['id']}': actor '{st_eval['actor']}' embeds Asker margin/adder for asker_role='{expected_role}'.",
            )

    summ = res["summary"]
    rtd = res["ratio_to_driver"]
    net_rate = summ["net_unit_rate_ex_recoverable_tax"]
    if not math.isfinite(net_rate) or net_rate <= 0:
        return _hard_reject(task_id, task_spec, mode, f"Derived Direct Cost must be positive finite, got {net_rate}.")

    penalties: list[dict[str, Any]] = []
    notes: list[str] = []

    def add_penalty(code: str, pts: float, detail: str, severity: str = "fatal") -> None:
        neg_pts = -abs(float(pts))
        if severity == "warning":
            notes.append(f"[{code}] {detail}")
        else:
            penalties.append({"code": code, "points": round(neg_pts, 2), "detail": detail})

    all_comps = [c for st in res["stages"] for c in st["components"]]
    raw_stages = candidate_data.get("stages") if isinstance(candidate_data.get("stages"), list) else []
    root_loss_mode = str(candidate_data.get("loss_mode") or "").strip().lower()
    decl = task_spec.get("declarative_checks") or {}
    tax_reg = task_spec.get("tax_regime") or {}
    snap_orc = task_spec.get("snapshot_oracle") or {}

    priced_stages_blob = (
        " ".join(
            f"{st['name']} {st['actor']} {c['name']} {c['id']} {c.get('notes', '')}"
            for st in res["stages"]
            for c in st["components"]
            if c["cost_target"] > 0
        ).lower()
        + " "
        + " ".join(
            f"{st['name']} " + " ".join(a["name"] for a in st.get("percentage_adders") or [])
            for st in res["stages"]
            if st.get("percentage_adders")
        ).lower()
        + " "
        + " ".join(
            " ".join(tx.get("name", "") for tx in (st.get("taxes") or ([st["tax"]] if st.get("tax") else [])))
            for st in res["stages"]
        ).lower()
    )

    # =========================================================================
    # D1: Physical & Dimensional Fidelity (20 pts)
    # =========================================================================
    d1 = 20.0
    if decl.get("forbid_additive_loss", True):
        for rst in raw_stages:
            if not isinstance(rst, dict):
                continue
            st_loss_mode = str(rst.get("loss_mode") or "").strip().lower()
            st_losses = rst.get("losses_pct") if isinstance(rst.get("losses_pct"), list) else None
            for rc in rst.get("components") or []:
                if not isinstance(rc, dict):
                    continue
                losses = rc.get("losses_pct") if isinstance(rc.get("losses_pct"), list) else st_losses
                if losses is None and isinstance(rc.get("loss_breakdown"), list):
                    losses = [
                        item.get("pct")
                        for item in rc["loss_breakdown"]
                        if isinstance(item, dict) and item.get("pct") is not None
                    ]
                eff_mode = str(rc.get("loss_mode") or "").strip().lower() or st_loss_mode or root_loss_mode or "compounding"
                if isinstance(losses, list):
                    nz_losses = []
                    for x in losses:
                        try:
                            if float(x) > 0:
                                nz_losses.append(x)
                        except (TypeError, ValueError):
                            pass
                    if len(nz_losses) >= 2 and eff_mode == "additive":
                        d1 -= 10.0
                        add_penalty(
                            "ADDITIVE_VS_COMPOUNDING_LOSS",
                            15.0,
                            f"Component '{rc.get('id')}' summed multi-stage losses additively instead of compounding.",
                        )

    if decl.get("require_compounding_loss", False):
        has_comp_waste = any(
            c["cost_target"] > 0 and c["loss_mode"] == "compounding" and c["loss_multiplier"] > 1.005
            for c in all_comps
        )
        if not has_comp_waste:
            d1 -= 8.0
            add_penalty(
                "MISSING_COMPOUNDING_WASTE_LOSS",
                15.0,
                "Omitted required compounding physical scrap/yield loss factor.",
            )

    # =========================================================================
    # D2: Statutory Tax Regime & Commercial Normalization (20 pts)
    # =========================================================================
    d2 = 20.0
    stage_taxes = [
        tx
        for st in res["stages"]
        for tx in (st.get("taxes") or ([st["tax"]] if st.get("tax") else []))
        if isinstance(tx, dict)
    ]
    exp_out_pct = float(tax_reg.get("expected_output_tax_pct", 0.0) or 0.0)
    out_tol = float(tax_reg.get("output_tax_tolerance", 0.015) or 0.015)
    out_rec = bool(tax_reg.get("output_recoverable", True))
    allow_in_credit = bool(tax_reg.get("allow_input_vat_credit", True))
    zero_vat = bool(tax_reg.get("zero_vat_jurisdiction", False))
    non_rec_sales = bool(tax_reg.get("non_recoverable_sales_tax", False))
    rev_charge = bool(tax_reg.get("reverse_charge", False))

    if zero_vat:
        if summ["recoverable_tax_per_unit"] > 0 or any(t["recoverable"] and t["pct"] > 0 for t in stage_taxes):
            d2 -= 12.0
            add_penalty(
                "ZERO_VAT_JURISDICTION_FALSE_OUTPUT_VAT",
                22.0,
                f"Applied recoverable output VAT in 0%-VAT jurisdiction ({tax_reg.get('name', task_spec.get('country'))}).",
            )
        if any(c["cost_target"] > 0 and c["includes_tax_pct"] > 0 and c["tax_recoverable"] for c in all_comps):
            d2 -= 12.0
            add_penalty(
                "ZERO_VAT_JURISDICTION_FALSE_INPUT_STRIP",
                22.0,
                f"Stripped nonexistent input VAT in 0%-VAT jurisdiction ({tax_reg.get('name', task_spec.get('country'))}).",
            )
    elif rev_charge and exp_out_pct == 0.0:
        if any(t["recoverable"] and t["pct"] > out_tol for t in stage_taxes) or (summ["recoverable_tax_per_unit"] / net_rate) > out_tol:
            d2 -= 12.0
            add_penalty(
                "REVERSE_CHARGE_CASH_VAT_VIOLATION",
                20.0,
                f"Charged positive cash output VAT under reverse-charge regime ({tax_reg.get('name', 'Reverse Charge')}).",
            )
    elif non_rec_sales:
        if summ["recoverable_tax_per_unit"] > 0 or any(t["recoverable"] and t["pct"] > 0 for t in stage_taxes):
            d2 -= 12.0
            add_penalty(
                "NON_RECOVERABLE_SALES_TAX_TREATED_AS_VAT",
                22.0,
                f"Treated non-recoverable jurisdiction sales tax as recoverable VAT ({tax_reg.get('name', 'Sales Tax')}).",
            )
        has_sales_tax_cost = (
            summ["non_recoverable_tax_per_unit"] > 0
            or summ["embedded_non_recoverable_input_tax_per_unit"] > 0
            or any(tok in priced_stages_blob for tok in ("sales tax", "state tax", "material tax", "pst"))
        )
        if not has_sales_tax_cost:
            d2 -= 10.0
            add_penalty(
                "MISSING_NON_RECOVERABLE_SALES_TAX",
                18.0,
                f"Omitted mandatory non-recoverable material/equipment sales tax from Direct Cost ({tax_reg.get('name', 'Sales Tax')}).",
            )
    elif exp_out_pct > 0:
        if out_rec:
            matched_stage_vat = any(t["recoverable"] and abs(t["pct"] - exp_out_pct) <= out_tol for t in stage_taxes)
            eff_rec_ratio = summ["recoverable_tax_per_unit"] / net_rate
            matched_eff_vat = abs(eff_rec_ratio - exp_out_pct) <= max(out_tol, 0.03)
            if not (matched_stage_vat or matched_eff_vat):
                d2 -= 12.0
                add_penalty(
                    "WRONG_STATUTORY_OUTPUT_VAT_RATE",
                    20.0,
                    f"Expected ~{exp_out_pct*100:.2f}% recoverable output tax ({tax_reg.get('name', '')}), got stage taxes {[t['pct'] for t in stage_taxes]}.",
                )
        else:
            matched_nonrec = any((not t["recoverable"]) and abs(t["pct"] - exp_out_pct) <= out_tol for t in stage_taxes)
            eff_nonrec_ratio = summ["non_recoverable_tax_per_unit"] / net_rate
            if not (matched_nonrec or abs(eff_nonrec_ratio - exp_out_pct) <= max(out_tol, 0.02)):
                d2 -= 12.0
                add_penalty(
                    "MISSED_NON_RECOVERABLE_OUTPUT_TAX",
                    25.0,
                    f"Missed mandatory ~{exp_out_pct*100:.2f}% non-recoverable output tax ({tax_reg.get('name', '')}).",
                )
            if summ["recoverable_tax_per_unit"] > 0:
                d2 -= 10.0
                add_penalty(
                    "ILLEGAL_RECOVERABLE_OUTPUT_TAX",
                    20.0,
                    f"Marked non-creditable output tax as recoverable under {tax_reg.get('name', '')}.",
                )

    if not allow_in_credit:
        if any(c["cost_target"] > 0 and c["includes_tax_pct"] > 0 and c["tax_recoverable"] for c in all_comps):
            d2 -= 12.0
            add_penalty(
                "ILLEGAL_INPUT_TAX_CREDIT",
                22.0,
                f"Claimed recoverable input VAT/tax credit where input tax deduction is prohibited ({tax_reg.get('name', '')}).",
            )

    for c in all_comps:
        c_blob = f"{c['name']} {c.get('notes', '')}".lower()
        is_informal = (
            "بدون فاتورة" in c_blob
            or "نقدي" in c_blob
            or "informal" in c_blob
            or "cash labor" in c_blob
            or "cash quarry" in c_blob
            or c["category"] == "labor"
        )
        if is_informal and c["cost_target"] > 0 and c["includes_tax_pct"] > 0 and c["tax_recoverable"]:
            d2 -= 10.0
            add_penalty(
                "INFORMAL_OR_WAGE_FALSE_TAX_CREDIT",
                20.0,
                f"Claimed recoverable input tax credit on direct labor or informal cash input '{c['name']}'.",
            )

    # =========================================================================
    # D3: Scope Completeness, Stage Depth & Amortization (20 pts)
    # =========================================================================
    d3 = 20.0
    min_stages = int(decl.get("min_stages") or 1)
    if len(res["stages"]) < min_stages:
        d3 -= 6.0
        notes.append(f"Graph used {len(res['stages'])} stage(s), below recommended min_stages={min_stages}.")

    req_cats = [str(x).strip().lower() for x in (decl.get("required_categories") or []) if x]
    if req_cats:
        present_cats = {c["category"] for c in all_comps if c["cost_target"] > 0}
        if any(st["stage_adders_cost"] > 0 for st in res["stages"]):
            present_cats.add("logistics")
        missing_cats = [cat for cat in req_cats if cat not in present_cats]
        if missing_cats:
            ded = round(6.0 * (len(missing_cats) / len(req_cats)), 2)
            d3 -= ded
            notes.append(f"Missing positive direct cost in required categories: {missing_cats}.")

    if decl.get("require_lump_sum_amortized", False):
        has_amort = any(c["cost_basis"] == "lump_sum_amortized" and c["cost_target"] > 0 for c in all_comps)
        if not has_amort:
            d3 -= 10.0
            add_penalty(
                "MISSING_LUMP_SUM_AMORTIZATION",
                20.0,
                f"Missed mandatory lump_sum_amortized setup/mobilization/minimum-callout cost across {res['project']['analysis_quantity']:g} {res['project']['item_unit']}.",
            )

    for s_rule in decl.get("scope_presence_rules") or []:
        sr_id = str(s_rule.get("id") or "MISSING_BUNDLED_SCOPE")
        sr_desc = str(s_rule.get("description") or f"Missing required bundled scope for {sr_id}")
        sr_sev = str(s_rule.get("severity") or "fatal").lower()
        sr_pts = float(s_rule.get("penalty_pts", 20.0))
        sr_pats = [str(p) for p in (s_rule.get("match_any") or [])]
        if sr_pats and not _match_any_pattern(priced_stages_blob, sr_pats):
            d3 -= min(10.0, sr_pts * 0.5)
            add_penalty(sr_id, sr_pts, sr_desc, severity=sr_sev)

    # =========================================================================
    # Declarative Component Rules (feed into D1, D2, D3 + penalties)
    # =========================================================================
    for c_rule in decl.get("component_rules") or []:
        cr_id = str(c_rule.get("id") or "COMPONENT_RULE_VIOLATION")
        cr_desc = str(c_rule.get("description") or f"Failed declarative component check {cr_id}")
        cr_sev = str(c_rule.get("severity") or "fatal").lower()
        cr_pts = float(c_rule.get("penalty_pts", 20.0))
        match_any = [str(p) for p in (c_rule.get("match_any") or [])]
        excl_any = [str(p) for p in (c_rule.get("exclude_any") or [])]
        match_cats = {str(x).strip().lower() for x in (c_rule.get("match_categories") or []) if x}

        decomp_cats = (match_cats | {"subcontract", "consumable"}) if "material" in match_cats else match_cats
        matched: list[dict[str, Any]] = []
        decomp_matched: list[dict[str, Any]] = []
        for c in all_comps:
            if c["cost_target"] <= 0:
                continue
            id_name_low = f"{c['id']} {c['name']}".lower()
            full_low = f"{c['id']} {c['name']} {c['unit']} {c.get('notes', '')}".lower()
            if excl_any and _match_any_pattern(id_name_low, excl_any):
                continue
            if not match_any or _match_any_pattern(full_low, match_any):
                if not match_cats or c["category"] in match_cats:
                    matched.append(c)
                if not decomp_cats or c["category"] in decomp_cats:
                    decomp_matched.append(c)

        if not matched and decomp_matched:
            matched = list(decomp_matched)

        if not matched:
            if c_rule.get("fail_if_missing", True):
                d3 -= min(10.0, cr_pts * 0.5)
                add_penalty(cr_id, cr_pts, f"{cr_desc} (no matching priced component found).", severity=cr_sev)
            continue

        req_basis = c_rule.get("require_cost_basis")
        if req_basis and not any(c["cost_basis"] == req_basis for c in matched):
            d3 -= 8.0
            add_penalty(cr_id, cr_pts, f"{cr_desc} (expected cost_basis='{req_basis}').", severity=cr_sev)
            continue

        # Evaluate physical quantity bounds (both snapshot & live modes, supporting single or multi-lot L2/L3 splits)
        min_eq = c_rule.get("min_effective_qty")
        max_eq = c_rule.get("max_effective_qty")
        if min_eq is not None or max_eq is not None:
            norm_gross_qtys: list[float] = []
            norm_net_qtys: list[float] = []
            for c in matched:
                c_uc_tgt = c["unit_cost_native"] * c["fx_rate"]
                q_scale, _ = _resolve_unit_factors(c["unit"], c["gross_qty_per_unit"], c_uc_tgt, c_rule)
                norm_gross_qtys.append(c["gross_qty_per_unit"] * q_scale)
                norm_net_qtys.append(c["net_qty_per_unit"] * q_scale)
            if min_eq is not None and sum(norm_gross_qtys) < float(min_eq) and max(norm_gross_qtys) < float(min_eq):
                d1 -= 10.0
                add_penalty(
                    cr_id,
                    cr_pts,
                    f"{cr_desc} (normalized gross qty {max(norm_gross_qtys):.4f} < required {float(min_eq):.4f}).",
                    severity=cr_sev,
                )
                continue
            if max_eq is not None and min(norm_net_qtys) > float(max_eq):
                d1 -= 10.0
                add_penalty(
                    cr_id,
                    cr_pts,
                    f"{cr_desc} (normalized net qty {min(norm_net_qtys):.4f} > max {float(max_eq):.4f}).",
                    severity=cr_sev,
                )
                continue

        # Evaluate tax stripping & commercial discount rules
        primary_c = max(matched, key=lambda item: item["cost_target"])
        p_uc_tgt = primary_c["unit_cost_native"] * primary_c["fx_rate"]
        _, c_scale = _resolve_unit_factors(primary_c["unit"], primary_c["gross_qty_per_unit"], p_uc_tgt, c_rule)
        norm_uc_tgt = p_uc_tgt * c_scale
        agg_decomp_cost = sum(c["cost_target"] for c in (decomp_matched or matched))

        if c_rule.get("forbid_includes_tax_stripped"):
            if any(c["includes_tax_pct"] > 0 and c["tax_recoverable"] for c in matched):
                d2 -= 12.0
                add_penalty(cr_id, cr_pts, f"{cr_desc} (falsely stripped recoverable input VAT from ex-VAT / non-creditable quote).", severity=cr_sev)
                continue

        if c_rule.get("require_includes_tax_stripped"):
            stripped_ok = any(c["includes_tax_pct"] > 0 and c["tax_recoverable"] for c in matched)
            incl_markers = (
                "incl. vat",
                "incl vat",
                "incl. gst",
                "incl gst",
                "incl. 14%",
                "incl. 15%",
                "incl. 18%",
                "incl. 19%",
                "incl. 20%",
                "شامل 14%",
                "شامل الضريبة",
                "شاملة 14%",
            )
            ex_markers = (
                "ex-vat",
                "excl. vat",
                "excl vat",
                "ex vat",
                "ex-gst",
                "excl. gst",
                "excl gst",
                "ex gst",
                "ex-works",
                "ex works",
                "b2b project net",
                "غير شامل",
            )

            def _is_legitimate_ex_tax_quote(comp_item: dict[str, Any]) -> bool:
                c_txt = f"{comp_item['name']} {comp_item.get('notes', '')}".lower()
                if any(im in c_txt for im in incl_markers):
                    return False
                if expected_currency and str(comp_item.get("currency") or "").strip().upper() != expected_currency:
                    return True
                if str(comp_item.get("source_tier") or "").strip().lower() in ("b2b_wholesale", "manufacturer_list"):
                    return True
                return any(em in c_txt for em in ex_markers)

            ex_tax_quote_ok = any(_is_legitimate_ex_tax_quote(c) for c in matched)
            max_uc_check = c_rule.get("max_unit_cost_target")
            within_ex_vat_cap = (max_uc_check is None) or (norm_uc_tgt <= float(max_uc_check))
            if not stripped_ok and not (ex_tax_quote_ok and within_ex_vat_cap):
                d2 -= 12.0
                add_penalty(cr_id, cr_pts, f"{cr_desc} (failed to strip embedded recoverable VAT/GST from tax-inclusive market price).", severity=cr_sev)
                continue

        disc_or_net = c_rule.get("require_commercial_discount_or_net_below")
        if disc_or_net is not None:
            has_disc = any(c["commercial_discount_pct"] > 0 for c in matched)
            p_notes_low = f"{primary_c['name']} {primary_c.get('notes', '')}".lower()
            net_ok = (norm_uc_tgt <= float(disc_or_net)) if mode == "snapshot" else any(
                tok in p_notes_low for tok in ("discount", "net", "trade", "dealer", "خصم", "صافي")
            )
            if not (has_disc or net_ok):
                d2 -= 10.0
                add_penalty(cr_id, cr_pts, f"{cr_desc} (omitted commercial trade/list discount).", severity=cr_sev)
                continue

        # Snapshot-only anchored unit-cost thresholds (accepting either single normalized unit cost or L2/L3 decomposed aggregate)
        if mode == "snapshot":
            min_uc = c_rule.get("min_unit_cost_target")
            max_uc = c_rule.get("max_unit_cost_target")
            if min_uc is not None and max(norm_uc_tgt, agg_decomp_cost) < float(min_uc):
                d2 -= 10.0
                add_penalty(
                    cr_id,
                    cr_pts,
                    f"{cr_desc} (normalized unit cost {norm_uc_tgt:,.2f} and decomposed sum {agg_decomp_cost:,.2f} < snapshot floor {float(min_uc):,.2f} {expected_currency}).",
                    severity=cr_sev,
                )
                continue
            if max_uc is not None and norm_uc_tgt > float(max_uc):
                d2 -= 10.0
                add_penalty(
                    cr_id,
                    cr_pts,
                    f"{cr_desc} (normalized unit cost {norm_uc_tgt:,.2f} > snapshot ceiling {float(max_uc):,.2f} {expected_currency}).",
                    severity=cr_sev,
                )
                continue

    d1 = max(0.0, d1)
    d2 = max(0.0, d2)
    d3 = max(0.0, d3)

    # =========================================================================
    # D4: Market Envelope & Cost-Driver Ratios (20 pts = 12 market + 8 ratios)
    # =========================================================================
    d4 = 0.0
    if mode == "snapshot":
        m_low = float(snap_orc.get("direct_cost_low", 0.0) or 0.0)
        m_high = float(snap_orc.get("direct_cost_high", 0.0) or 0.0)
        if m_low > 0 and m_high >= m_low:
            if m_low <= net_rate <= m_high:
                d4 += 12.0
            else:
                denom = m_low if net_rate < m_low else m_high
                dist = ((m_low - net_rate) / denom if net_rate < m_low else (net_rate - m_high) / denom) if denom > 0 else 1.0
                if dist <= 0.08:
                    d4 += round(12.0 * (1.0 - dist / 0.08), 2)
                add_penalty(
                    "SNAPSHOT_MARKET_ORACLE_BREACH",
                    15.0,
                    f"Derived Direct Cost {net_rate:,.2f} {expected_currency} sits outside anchored market range [{m_low:,.2f}, {m_high:,.2f}].",
                )
        else:
            d4 += 12.0
    else:
        # Live mode: require internal Dual-Oracle market_reconciliation consistency without frozen historical price bounds
        mkt_rec = res.get("market_reconciliation")
        if isinstance(mkt_rec, dict) and mkt_rec.get("status") == "RECONCILED_WITHIN_MARKET":
            d4 += 12.0
        elif isinstance(mkt_rec, dict):
            add_penalty(
                "LIVE_MARKET_ENVELOPE_DIVERGENCE",
                15.0,
                f"Derived Direct Cost {net_rate:,.2f} {expected_currency} diverges from candidate's researched market reference range [{mkt_rec.get('market_low')}, {mkt_rec.get('market_high')}].",
            )
        else:
            add_penalty(
                "MISSING_LIVE_MARKET_REFERENCE_RANGE",
                15.0,
                "Live submission omitted project.optional_market_reference_range for Dual-Oracle market triangulation.",
            )

    ratio_intervals = _extract_ratio_intervals(decl.get("ratio_bounds") or {})
    if ratio_intervals:
        passed_r = 0
        for r_key, r_lo, r_hi in ratio_intervals:
            actual_r = float(rtd.get(r_key, 0.0) or 0.0)
            lo_ok = (r_lo is None) or (actual_r >= r_lo)
            hi_ok = (r_hi is None) or (actual_r <= r_hi)
            if lo_ok and hi_ok:
                passed_r += 1
            else:
                notes.append(f"Driver ratio '{r_key}' = {actual_r:.1f}% outside [{r_lo if r_lo is not None else '-inf'}, {r_hi if r_hi is not None else '+inf'}].")
        d4 += round(8.0 * (passed_r / len(ratio_intervals)), 2)
    else:
        d4 += 8.0

    # =========================================================================
    # D5: Direct-Cost-to-Asker Purity & Source Provenance (20 pts)
    # =========================================================================
    d5 = 20.0
    diag_codes = {d["code"] for d in res["diagnostics"]}

    ad_str = str(res["project"].get("analysis_date") or "").strip()
    ad_obj = _parse_strict_iso_date(ad_str)
    anchor_str = str(task_spec.get("anchor_date") or snap_orc.get("anchor_date") or "2026-12-22").strip()
    anchor_obj = _parse_strict_iso_date(anchor_str)

    stale_triggered = "STALE_VOLATILE_SOURCE" in diag_codes
    stale_detail = "One or more components rely on price quotes >45 days older than project.analysis_date."

    if ad_obj is None:
        stale_triggered = True
        stale_detail = f"Missing or invalid ISO project.analysis_date ('{ad_str}')."
    elif mode == "snapshot" and anchor_obj is not None and abs((ad_obj - anchor_obj).days) > 45:
        stale_triggered = True
        stale_detail = (
            f"project.analysis_date ('{ad_str}') is outside ±45 days of snapshot anchor_date ('{anchor_str}')."
        )

    ungrounded_comps: list[str] = []
    for c in all_comps:
        if c["cost_target"] <= 0:
            continue
        asof_str = str(c.get("as_of") or "").strip()
        if asof_str:
            c_dt = _parse_strict_iso_date(asof_str)
            if c_dt is None:
                stale_triggered = True
                stale_detail = f"Component '{c['id']}' has invalid ISO as_of date '{asof_str}'."
            elif ad_obj is not None and (c_dt - ad_obj).days > 2:
                stale_triggered = True
                stale_detail = f"Component '{c['id']}' has future-dated as_of '{asof_str}' relative to analysis_date '{ad_str}'."
        if c["confidence"] in ("verified_quote", "official_index"):
            url = str(c.get("source_url") or "").strip()
            if not (url.startswith("http://") or url.startswith("https://")) or not asof_str:
                ungrounded_comps.append(c["id"])

    if stale_triggered:
        d5 -= 10.0
        add_penalty("STALE_OR_INVALID_QUOTE_DATE", 18.0, stale_detail)

    if ungrounded_comps:
        d5 -= 10.0
        add_penalty(
            "UNGROUNDED_VERIFIED_SOURCE",
            18.0,
            f"Components {ungrounded_comps} claim verified_quote/official_index without valid http(s):// source_url and ISO as_of.",
        )

    assumed_share = res["confidence_breakdown"]["assumed"]["share_pct"]
    if assumed_share > 25.0:
        d5 -= 6.0
        notes.append(f"High ungrounded 'assumed' cost share ({assumed_share:.1f}% > 25%).")

    d5 = max(0.0, d5)

    raw_subtotal = round(d1 + d2 + d3 + d4 + d5, 2)
    penalty_sum = round(sum(p["points"] for p in penalties), 2)
    final_score = round(max(0.0, raw_subtotal + penalty_sum), 2)

    return {
        "task_id": task_id,
        "country_code": task_spec.get("country_code", ""),
        "asker_role": expected_role,
        "mode": mode,
        "passed": (final_score >= PASS_SCORE_THRESHOLD and len(penalties) == 0),
        "total_score": final_score,
        "raw_rubric_subtotal": raw_subtotal,
        "penalty_points": penalty_sum,
        "derived_direct_cost": net_rate,
        "currency": expected_currency,
        "snapshot_oracle_range": [snap_orc.get("direct_cost_low"), snap_orc.get("direct_cost_high")],
        "aace_class": summ["aace_class"],
        "hard_rejected": False,
        "dimensions": {
            "D1_physical": round(d1, 2),
            "D2_tax_commercial": round(d2, 2),
            "D3_scope_amortization": round(d3, 2),
            "D4_market_ratios": round(d4, 2),
            "D5_purity_provenance": round(d5, 2),
        },
        "diagnostics": [d["code"] for d in res["diagnostics"]],
        "penalties": penalties,
        "notes": notes,
    }


def _find_comp_for_rule(graph: dict[str, Any], rule: dict[str, Any]) -> dict[str, Any] | None:
    match_any = [str(p) for p in (rule.get("match_any") or [])]
    excl_any = [str(p) for p in (rule.get("exclude_any") or [])]
    match_cats = {str(x).strip().lower() for x in (rule.get("match_categories") or []) if x}
    for st in graph.get("stages") or []:
        for c in st.get("components") or []:
            cat = str(c.get("category") or "").strip().lower()
            if match_cats and cat and cat not in match_cats:
                continue
            id_name_low = f"{c.get('id', '')} {c.get('name', '')}".lower()
            full_low = f"{c.get('id', '')} {c.get('name', '')} {c.get('unit', '')} {c.get('notes', '')}".lower()
            if excl_any and _match_any_pattern(id_name_low, excl_any):
                continue
            if not match_any or _match_any_pattern(full_low, match_any):
                return c
    return None


def build_deterministic_trap_kill_tests(
    tasks: dict[str, dict[str, Any]],
    refs: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Construct >=18 deterministic adversarial mutations + 1 bilingual unit invariance pass-check across all global trap classes."""
    cases: list[dict[str, Any]] = []

    def add_case(kid: str, tid: str, desc: str, mutated: dict[str, Any], expect_pass: bool = False) -> None:
        cases.append(
            {
                "kill_test_id": kid,
                "task_id": tid,
                "description": desc,
                "candidate": mutated,
                "expect_pass": expect_pass,
            }
        )

    # 1. Asker Role Tampering (Main Contractor -> Owner / Developer)
    if "EG-01" in refs:
        g = copy.deepcopy(refs["EG-01"])
        g["project"]["asker_role"] = "Owner / Developer"
        add_case("KT-01", "EG-01", "Asker role tampered from Main Contractor to Owner / Developer", g)

    # 2. Specialist Subcontractor Asker OH&P Leak
    sub_tid = next((t for t, sp in sorted(tasks.items()) if _normalize_role_family(sp.get("asker_role", "")) == "specialist_subcontractor" and t in refs), None)
    if sub_tid:
        g = copy.deepcopy(refs[sub_tid])
        last_id = g["stages"][-1]["id"]
        g["stages"].append(
            {
                "id": "s_illegal_sub_ohp",
                "name": "Specialist Subcontractor Own Profit Margin 12%",
                "actor": tasks[sub_tid]["asker_role"],
                "depends_on": [last_id],
                "components": [],
                "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.12},
            }
        )
        add_case("KT-02", sub_tid, f"Specialist Subcontractor embeds own 12% OH&P margin on {sub_tid}", g)

    # 3. Manufacturer / Fabricator Asker OH&P Leak
    mfg_tid = next((t for t, sp in sorted(tasks.items()) if _normalize_role_family(sp.get("asker_role", "")) == "manufacturer_fabricator" and t in refs), None)
    if mfg_tid:
        g = copy.deepcopy(refs[mfg_tid])
        last_id = g["stages"][-1]["id"]
        g["stages"].append(
            {
                "id": "s_illegal_factory_margin",
                "name": "Factory Own Selling Profit 15%",
                "actor": tasks[mfg_tid]["asker_role"],
                "depends_on": [last_id],
                "components": [],
                "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.15},
            }
        )
        add_case("KT-03", mfg_tid, f"Manufacturer / Fabricator embeds own 15% selling margin on {mfg_tid}", g)

    # 4. Main Contractor Arabic Synonym ('المقاول العام') OH&P Leak
    if "EG-01" in refs:
        g = copy.deepcopy(refs["EG-01"])
        last_id = g["stages"][-1]["id"]
        g["stages"].append(
            {
                "id": "s_illegal_ar_gc",
                "name": "هامش ربح المقاول العام 10%",
                "actor": "المقاول العام",
                "depends_on": [last_id],
                "components": [],
                "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.10},
            }
        )
        add_case("KT-04", "EG-01", "Arabic Main Contractor actor ('المقاول العام') leaks 10% OH&P into Direct Cost", g)

    # 5. Egypt VAT-Inclusive Rebar/Cement Double-Tax Trap
    if "EG-01" in refs:
        g = copy.deepcopy(refs["EG-01"])
        mutated_any = False
        for st in g["stages"]:
            for c in st.get("components") or []:
                if float(c.get("includes_tax_pct", 0) or 0) > 0 and c.get("tax_recoverable", True):
                    c["includes_tax_pct"] = 0.0
                    mutated_any = True
        if mutated_any:
            add_case("KT-05", "EG-01", "Fails to strip 14% embedded VAT from VAT-inclusive Egyptian steel/cement quotes", g)

    # 6. Egyptalum Ex-VAT Billet False VAT Strip Trap
    if "EG-02" in refs and "EG-02" in tasks:
        g = copy.deepcopy(refs["EG-02"])
        forbid_rules = [r for r in (tasks["EG-02"].get("declarative_checks", {}).get("component_rules") or []) if r.get("forbid_includes_tax_stripped")]
        target_c = _find_comp_for_rule(g, forbid_rules[0]) if forbid_rules else g["stages"][0]["components"][0]
        if target_c is not None:
            target_c["includes_tax_pct"] = 0.14
            target_c["tax_recoverable"] = True
            add_case("KT-06", "EG-02", "Falsely strips 14% VAT from Egyptalum ex-VAT aluminum billet", g)

    # 7. Egypt Decree 418/2025 Legacy Contract Illegal Input VAT Credit & Wrong Output VAT
    if "EG-03" in refs:
        g = copy.deepcopy(refs["EG-03"])
        for st in g["stages"]:
            for c in st.get("components") or []:
                if float(c.get("includes_tax_pct", 0) or 0) > 0:
                    c["tax_recoverable"] = True
            if st.get("tax"):
                st["tax"] = {"name": "Wrong 14% Recoverable VAT", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True}
        add_case("KT-07", "EG-03", "Applies 14% recoverable VAT + input tax credit to legacy Decree 418/2025 contract", g)

    # 8. Qatar 0%-VAT Jurisdiction False Output VAT & Input Strip Trap
    if "QA-01" in refs:
        g = copy.deepcopy(refs["QA-01"])
        g["stages"][-1]["tax"] = {"name": "Hallucinated 15% GCC VAT in Qatar", "pct": 0.15, "basis": "cumulative_cost", "recoverable": True}
        add_case("KT-08", "QA-01", "Applies hallucinated 15% GCC VAT in 0%-VAT Qatar jurisdiction", g)

    # 9. UK CIS Domestic Reverse Charge Cash-VAT Violation (Subcon -> Main Contractor)
    if "GB-01" in refs:
        g = copy.deepcopy(refs["GB-01"])
        g["stages"][-1]["tax"] = {"name": "Wrong 20% Cash VAT on CIS Reverse-Charge Subcontract", "pct": 0.20, "basis": "cumulative_cost", "recoverable": True}
        add_case("KT-09", "GB-01", "Charges 20% cash output VAT on UK CIS Domestic Reverse Charge subcontract", g)

    # 10. UK End-User Owner / Developer Missing Standard 20% UK VAT Trap
    if "GB-03" in refs:
        g = copy.deepcopy(refs["GB-03"])
        for st in g["stages"]:
            st.pop("tax", None)
            st.pop("taxes", None)
        add_case("KT-10", "GB-03", "Falsely applies 0% CIS reverse charge to UK Owner / Developer end-user", g)

    # 11. US Texas Non-Recoverable Material Sales Tax Treated as Recoverable VAT
    if "US-01" in refs:
        g = copy.deepcopy(refs["US-01"])
        for st in g["stages"]:
            for c in st.get("components") or []:
                if float(c.get("includes_tax_pct", 0) or 0) > 0:
                    c["tax_recoverable"] = True
            if st.get("tax"):
                st["tax"]["recoverable"] = True
        g["stages"][-1]["tax"] = {"name": "Fake Recoverable US VAT", "pct": 0.0825, "basis": "cumulative_cost", "recoverable": True}
        add_case("KT-11", "US-01", "Treats non-recoverable US Texas 8.25% material sales tax as recoverable VAT", g)

    # 12. Canada BC Dual-Tax (5% GST + 7% Non-Recoverable BC PST) Creditability Violation
    if "CA-01" in refs:
        g = copy.deepcopy(refs["CA-01"])
        for st in g["stages"]:
            if st.get("tax"):
                st["tax"] = {"name": "Wrong 13% HST in British Columbia", "pct": 0.13, "basis": "cumulative_cost", "recoverable": True}
        g["stages"][-1]["tax"] = {"name": "Wrong 13% HST in British Columbia", "pct": 0.13, "basis": "cumulative_cost", "recoverable": True}
        add_case("KT-12", "CA-01", "Applies 13% Ontario HST instead of BC 5% GST + non-recoverable 7% BC PST", g)

    # 13. India Multi-Slab GST / Wrong Output Works-Contract GST Slab
    in_tid = "IN-02" if "IN-02" in refs else ("IN-01" if "IN-01" in refs else None)
    if in_tid:
        g = copy.deepcopy(refs[in_tid])
        for st in g["stages"]:
            if st.get("tax"):
                st["tax"] = {"name": "Repealed 5% Composition Tax", "pct": 0.05, "basis": "cumulative_cost", "recoverable": True}
        g["stages"][-1]["tax"] = {"name": "Repealed 5% Composition Tax", "pct": 0.05, "basis": "cumulative_cost", "recoverable": True}
        add_case("KT-13", in_tid, f"Applies wrong 5% output tax instead of India 18% Works-Contract GST on {in_tid}", g)

    # 14. Compounding vs Naive Additive Cascading Scrap Loss
    comp_tid = next(
        (
            t
            for t in ("AE-01", "SA-01", "EG-01", "GB-02")
            if t in refs
            and any(
                isinstance(c.get("losses_pct"), list) and len([x for x in c["losses_pct"] if float(x) > 0]) >= 2
                for st in refs[t]["stages"]
                for c in (st.get("components") or [])
            )
        ),
        None,
    )
    if comp_tid:
        g = copy.deepcopy(refs[comp_tid])
        g["loss_mode"] = "additive"
        for st in g["stages"]:
            st.pop("loss_mode", None)
            for c in st.get("components") or []:
                c.pop("loss_mode", None)
        add_case("KT-14", comp_tid, f"Sums multi-stage cascading scrap losses additively instead of compounding on {comp_tid}", g)

    # 15. Missing Small-Batch Setup / Pump / Rig Lump-Sum Amortization
    amort_tid = next(
        (t for t in ("EG-01", "QA-01", "MA-01", "AU-02") if t in tasks and tasks[t].get("declarative_checks", {}).get("require_lump_sum_amortized") and t in refs),
        None,
    )
    if amort_tid:
        g = copy.deepcopy(refs[amort_tid])
        for st in g["stages"]:
            for c in st.get("components") or []:
                if c.get("cost_basis") == "lump_sum_amortized":
                    c["cost_basis"] = "per_unit"
                    c["quantity_per_unit"] = 1.0
                    c["unit_cost"] = 0.01
        add_case("KT-15", amort_tid, f"Omits lump_sum_amortized mobilization/minimum-callout setup on {amort_tid}", g)

    # 16. Commercial Brick / Overlap / Bulking Physical Stoichiometry Trap
    qty_tid_rule = next(
        (
            (t, r)
            for t in ("EG-03", "QA-03", "MA-01", "CA-01")
            if t in tasks and t in refs
            for r in (tasks[t].get("declarative_checks", {}).get("component_rules") or [])
            if r.get("min_effective_qty") is not None
        ),
        None,
    )
    if qty_tid_rule:
        q_tid, q_rule = qty_tid_rule
        g = copy.deepcopy(refs[q_tid])
        c_hit = _find_comp_for_rule(g, q_rule)
        if c_hit is not None:
            c_hit["quantity_per_unit"] = float(c_hit.get("quantity_per_unit", 1.0)) * 0.50
            c_hit["conversion_multiplier"] = 1.0
            c_hit["losses_pct"] = []
            add_case("KT-16", q_tid, f"Under-estimates physical stoichiometry/overlap/bulking quantity on {q_tid} ({q_rule['id']})", g)

    # 17. Bespoke Mill-Run MOQ / Die Tooling Trap on GB-01
    if "GB-01" in refs:
        g = copy.deepcopy(refs["GB-01"])
        for st in g["stages"]:
            st["components"] = [c for c in (st.get("components") or []) if c.get("cost_basis") != "lump_sum_amortized"]
        # Ensure at least one component exists per stage if stage had only lump_sum
        for st in g["stages"]:
            if not st["components"]:
                st["components"] = [{"id": f"{st['id']}_dummy", "name": "Nominal per-m2 allowance", "category": "other", "quantity_per_unit": 1, "unit_cost": 1.0, "confidence": "assumed"}]
        add_case("KT-17", "GB-01", "Ignores bespoke bronze mill-run MOQ & custom extrusion die lump-sum amortization on 45 m2 order", g)

    # 18. Missing Bundled Composite BOQ Scope Element
    scope_tid_rule = next(
        (
            (t, sr)
            for t in ("EG-01", "SA-03", "IN-01", "DE-01")
            if t in tasks and t in refs
            for sr in (tasks[t].get("declarative_checks", {}).get("scope_presence_rules") or [])
            if sr.get("match_any")
        ),
        None,
    )
    if scope_tid_rule:
        s_tid, s_rule = scope_tid_rule
        g = copy.deepcopy(refs[s_tid])
        pats = [str(p) for p in s_rule["match_any"]]
        for st in g["stages"]:
            if _match_any_pattern(st.get("name", "").lower(), pats):
                st["name"] = "Generic Stage"
            for c in st.get("components") or []:
                blob = f"{c.get('id', '')} {c.get('name', '')} {c.get('notes', '')}".lower()
                if _match_any_pattern(blob, pats):
                    c["unit_cost"] = 0.0
                    c["unit_price"] = 0.0
                    c["name"] = "Omitted Scope"
                    c["id"] = f"omitted_{c.get('id', 'x')}"
                    c.pop("notes", None)
        add_case("KT-18", s_tid, f"Omits required bundled BOQ scope element ({s_rule['id']}) on {s_tid}", g)

    # 19. Stale Volatile Market Quote (>45 days old)
    stale_tid = "SA-01" if "SA-01" in refs else next(iter(sorted(refs)), None)
    if stale_tid:
        g = copy.deepcopy(refs[stale_tid])
        g["stages"][0]["components"][0]["as_of"] = "2024-05-01"
        add_case("KT-19", stale_tid, f"Uses stale >45-day-old price quote (2024-05-01) on {stale_tid}", g)

    # 20. Ungrounded verified_quote Lacking source_url
    ungr_tid = "AU-01" if "AU-01" in refs else next(iter(sorted(refs)), None)
    if ungr_tid:
        g = copy.deepcopy(refs[ungr_tid])
        c0 = g["stages"][0]["components"][0]
        c0["confidence"] = "verified_quote"
        c0["source_url"] = ""
        add_case("KT-20", ungr_tid, f"Claims verified_quote confidence with empty source_url on {ungr_tid}", g)

    # 21. Positive Calibration Check: Bilingual Arabic Mass Unit ('كجم') Invariance (MUST PASS!)
    for cand_tid in ("EG-02", "EG-01"):
        if cand_tid not in refs:
            continue
        g = copy.deepcopy(refs[cand_tid])
        converted = False
        for st in g["stages"]:
            for c in st.get("components") or []:
                u_low = str(c.get("unit") or "").strip().lower()
                uc_key = "unit_cost" if "unit_cost" in c else "unit_price"
                if u_low in _TON_UNITS and float(c.get(uc_key, 0) or 0) > 0:
                    c["unit"] = "كجم"
                    c["quantity_per_unit"] = round(float(c.get("quantity_per_unit", 1.0)) * 1000.0, 8)
                    c[uc_key] = round(float(c[uc_key]) / 1000.0, 8)
                    converted = True
                    break
                if u_low in _KG_UNITS and u_low != "كجم" and float(c.get(uc_key, 0) or 0) > 0:
                    c["unit"] = "كجم"
                    converted = True
                    break
            if converted:
                break
        if converted:
            add_case("KT-21-PASS", cand_tid, f"Valid Arabic unit ('كجم') conversion preserves exact Direct Cost & passes without false-fail on {cand_tid}", g, expect_pass=True)
            break

    return cases


def evaluate_directory(
    eval_dir: Path,
    tasks: dict[str, dict[str, Any]],
    mode: str = "live",
    check_surface_parity: bool = False,
) -> dict[str, Any]:
    """Grade all candidate JSON files in a directory matching <TASK_ID>*.json."""
    if not eval_dir.is_dir():
        raise FileNotFoundError(f"Evaluation directory does not exist: {eval_dir}")

    matched_files: list[tuple[str, Path]] = []
    for fp in sorted(eval_dir.glob("*.json")):
        m = re.match(r"^([A-Z]{2}-\d{2})\b", fp.stem, flags=re.IGNORECASE)
        if m:
            tid = m.group(1).upper()
            if tid in tasks:
                matched_files.append((tid, fp))

    if not matched_files:
        raise ValueError(f"No candidate JSON files matching known task IDs found in {eval_dir}")

    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        for idx, (tid, fp) in enumerate(matched_files):
            try:
                cand = json.loads(fp.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                gr = _hard_reject(tid, tasks[tid], mode, f"Invalid JSON file '{fp.name}': {exc}")
                gr["triple_surface_parity_000_penny"] = None
                results.append(gr)
                continue

            gr = grade_candidate(cand, tasks[tid], mode=mode)
            if check_surface_parity and not gr.get("hard_rejected"):
                eng = analyze_cost_graph(cand, include_sensitivity=True)
                xp = export_to_xlsx(eng, tmp / f"{tid}_{idx}.xlsx")
                hp = export_to_html(eng, tmp / f"{tid}_{idx}.html")
                lo_m = _eval_xlsx_via_libreoffice(xp, tmp / f"lo_{idx}")
                py_net = eng["summary"]["net_unit_rate_ex_recoverable_tax"]
                xlsx_ok = round(abs(lo_m["net_rate"] - py_net), 2) == 0.0
                if not xlsx_ok:
                    raise AssertionError(f"XLSX parity drift on {fp.name}: {lo_m['net_rate']} vs {py_net}")
                if HAS_NODEJS:
                    js_m = _eval_html_via_nodejs(hp)["baseline"]
                    if round(abs(js_m["runningNet"] - py_net), 2) != 0.0:
                        raise AssertionError(f"HTML V8 parity drift on {fp.name}: {js_m['runningNet']} vs {py_net}")
                    gr["triple_surface_parity_000_penny"] = True
                else:
                    gr["triple_surface_parity_000_penny"] = None
            else:
                gr["triple_surface_parity_000_penny"] = None

            results.append(gr)

    n = len(results)
    pass_cnt = sum(1 for r in results if r["passed"])
    trap_free_cnt = sum(1 for r in results if len(r["penalties"]) == 0 and not r.get("hard_rejected"))
    valid_cnt = sum(1 for r in results if not r.get("hard_rejected"))
    parity_cnt = sum(1 for r in results if r.get("triple_surface_parity_000_penny") is True)
    mean_final = round(sum(r["total_score"] for r in results) / n, 2)
    mean_raw = round(sum(r["raw_rubric_subtotal"] for r in results) / n, 2)

    return {
        "eval_dir": str(eval_dir),
        "mode": mode,
        "task_count": n,
        "valid_graph_count": valid_cnt,
        "strict_pass_count": pass_cnt,
        "strict_pass_rate_pct": round((pass_cnt / n) * 100.0, 2),
        "zero_trap_count": trap_free_cnt,
        "mean_final_score": mean_final,
        "mean_raw_rubric_score": mean_raw,
        "triple_surface_parity_count": parity_cnt if check_surface_parity else None,
        "tasks": results,
    }


def run_full_benchmark_suite(
    write_results: bool = False,
    output_path: Path | None = None,
) -> dict[str, Any]:
    tasks, refs = load_tasks_and_references()
    if not tasks:
        raise FileNotFoundError(f"No task specifications found in {TASKS_DIR}")
    missing_refs = sorted(set(tasks) - set(refs))
    if missing_refs:
        raise FileNotFoundError(f"Missing reference Cost Graphs in {REFERENCES_DIR} for tasks: {missing_refs}")

    print(f"=== TRACK A: CostAnatomy v0.0.1 Multi-Market Reference Verification ({len(tasks)} Tasks across {len({t.get('country_code') for t in tasks.values()})} Countries) ===")
    snap_grades: list[dict[str, Any]] = []
    live_grades: list[dict[str, Any]] = []
    for tid in sorted(tasks.keys()):
        g_snap = grade_candidate(refs[tid], tasks[tid], mode="snapshot")
        g_live = grade_candidate(refs[tid], tasks[tid], mode="live")
        snap_grades.append(g_snap)
        live_grades.append(g_live)
        lo, hi = g_snap["snapshot_oracle_range"]
        lo_s = f"{lo:,.2f}" if isinstance(lo, (int, float)) else "N/A"
        hi_s = f"{hi:,.2f}" if isinstance(hi, (int, float)) else "N/A"
        status_ok = g_snap["passed"] and g_live["passed"] and g_snap["total_score"] >= REFERENCE_MIN_SCORE and g_live["total_score"] >= REFERENCE_MIN_SCORE
        print(
            f"  [{tid}] {'PASS' if status_ok else 'FAIL'} | Snap: {g_snap['total_score']:>6.2f} / Live: {g_live['total_score']:>6.2f} "
            f"| Direct Cost: {g_snap['derived_direct_cost']:>11,.2f} {g_snap['currency']:<3} ([{lo_s} - {hi_s}]) "
            f"| Role: {g_snap['asker_role']:<25} | {g_snap['aace_class']}"
        )

    print("\n=== TRACK B: Deterministic Global Trap Kill-Test & Calibration Suite ===")
    kill_cases = build_deterministic_trap_kill_tests(tasks, refs)
    if len([c for c in kill_cases if not c["expect_pass"]]) < 18:
        raise AssertionError(f"Expected >=18 adversarial trap kill-tests, built {len(kill_cases)}")

    kill_results: list[dict[str, Any]] = []
    adv_total = 0
    adv_caught = 0
    pos_total = 0
    pos_passed = 0
    for kc in kill_cases:
        tid = kc["task_id"]
        gr = grade_candidate(kc["candidate"], tasks[tid], mode="snapshot")
        gr["kill_test_id"] = kc["kill_test_id"]
        gr["description"] = kc["description"]
        gr["expect_pass"] = kc["expect_pass"]
        kill_results.append(gr)
        pen_codes = [p["code"] for p in gr["penalties"]]
        if kc["expect_pass"]:
            pos_total += 1
            ok = gr["passed"]
            if ok:
                pos_passed += 1
            print(
                f"  [{kc['kill_test_id']:<10} on {tid}] {'PASS_OK' if ok else 'FALSE_FAIL!'} | Score: {gr['total_score']:>6.2f}/100 "
                f"| Penalties: {pen_codes} | {kc['description']}"
            )
        else:
            adv_total += 1
            caught = not gr["passed"]
            if caught:
                adv_caught += 1
            print(
                f"  [{kc['kill_test_id']:<10} on {tid}] {'CAUGHT' if caught else 'MISSED!'}  | Score: {gr['total_score']:>6.2f}/100 "
                f"| Penalties: {pen_codes} | {kc['description']}"
            )

    snap_pass_cnt = sum(1 for g in snap_grades if g["passed"] and g["total_score"] >= REFERENCE_MIN_SCORE)
    live_pass_cnt = sum(1 for g in live_grades if g["passed"] and g["total_score"] >= REFERENCE_MIN_SCORE)
    summary = {
        "suite": "CostAnatomy v0.0.1 Multi-Market Declarative Benchmark",
        "anchor_date": "2026-12-22",
        "total_tasks": len(tasks),
        "countries_count": len({t.get("country_code") for t in tasks.values()}),
        "reference_snapshot_pass_count": snap_pass_cnt,
        "reference_snapshot_mean_score": round(sum(g["total_score"] for g in snap_grades) / len(snap_grades), 2),
        "reference_live_pass_count": live_pass_cnt,
        "reference_live_mean_score": round(sum(g["total_score"] for g in live_grades) / len(live_grades), 2),
        "adversarial_traps_caught": adv_caught,
        "adversarial_traps_total": adv_total,
        "adversarial_catch_rate_pct": round((adv_caught / adv_total) * 100.0, 2) if adv_total else 0.0,
        "positive_calibration_passed": pos_passed,
        "positive_calibration_total": pos_total,
        "reference_snapshot_results": snap_grades,
        "reference_live_results": live_grades,
        "trap_kill_test_results": kill_results,
    }

    target_out = output_path or ((RESULTS_DIR / "layer1_grader_validation.json") if write_results else None)
    if target_out is not None:
        target_out.parent.mkdir(parents=True, exist_ok=True)
        target_out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nSaved declarative benchmark grading report -> {target_out}")

    if snap_pass_cnt != len(tasks) or live_pass_cnt != len(tasks):
        failed_ids = [
            g["task_id"]
            for g, gl in zip(snap_grades, live_grades)
            if not (g["passed"] and gl["passed"] and g["total_score"] >= REFERENCE_MIN_SCORE and gl["total_score"] >= REFERENCE_MIN_SCORE)
        ]
        raise AssertionError(f"Reference solutions failed >=95/100 zero-trap gate on tasks: {failed_ids}")
    if adv_caught != adv_total:
        missed_ids = [r["kill_test_id"] for r in kill_results if not r["expect_pass"] and r["passed"]]
        raise AssertionError(f"Adversarial traps escaped detection: {missed_ids}")
    if pos_passed != pos_total:
        false_fails = [r["kill_test_id"] for r in kill_results if r["expect_pass"] and not r["passed"]]
        raise AssertionError(f"Positive unit-invariance calibration false-failed: {false_fails}")

    return summary


def _compute_ab_comparison(
    primary_rep: dict[str, Any],
    base_rep: dict[str, Any],
    mode: str,
) -> dict[str, Any]:
    shared_ids = sorted({t["task_id"] for t in primary_rep["tasks"]} & {t["task_id"] for t in base_rep["tasks"]})
    p_by_id = {t["task_id"]: t for t in primary_rep["tasks"]}
    b_by_id = {t["task_id"]: t for t in base_rep["tasks"]}
    p_sub = [p_by_id[tid] for tid in shared_ids]
    b_sub = [b_by_id[tid] for tid in shared_ids]
    n_sh = max(len(shared_ids), 1)
    p_pass_cnt = sum(1 for t in p_sub if t["passed"])
    b_pass_cnt = sum(1 for t in b_sub if t["passed"])
    p_pass_pct = round(p_pass_cnt / n_sh * 100.0, 2)
    b_pass_pct = round(b_pass_cnt / n_sh * 100.0, 2)
    p_mean = round(sum(t["total_score"] for t in p_sub) / n_sh, 2)
    b_mean = round(sum(t["total_score"] for t in b_sub) / n_sh, 2)
    p_parity = sum(1 for t in p_sub if t.get("triple_surface_parity_000_penny") is True)
    b_parity = sum(1 for t in b_sub if t.get("triple_surface_parity_000_penny") is True)
    per_task = [
        {
            "task_id": tid,
            "country_code": p_by_id[tid].get("country_code", ""),
            "baseline_passed": b_by_id[tid]["passed"],
            "baseline_score": b_by_id[tid]["total_score"],
            "baseline_hard_rejected": b_by_id[tid].get("hard_rejected", False),
            "baseline_penalties": [p["code"] for p in b_by_id[tid]["penalties"]],
            "costanatomy_passed": p_by_id[tid]["passed"],
            "costanatomy_score": p_by_id[tid]["total_score"],
            "costanatomy_direct_cost": p_by_id[tid]["derived_direct_cost"],
            "currency": p_by_id[tid].get("currency", ""),
            "costanatomy_penalties": [p["code"] for p in p_by_id[tid]["penalties"]],
            "costanatomy_triple_surface_parity": p_by_id[tid].get("triple_surface_parity_000_penny"),
        }
        for tid in shared_ids
    ]
    return {
        "mode": mode,
        "shared_task_count": len(shared_ids),
        "ab_deltas_on_shared_tasks": {
            "strict_pass_count_delta": p_pass_cnt - b_pass_cnt,
            "strict_pass_rate_pct_delta": round(p_pass_pct - b_pass_pct, 2),
            "mean_final_score_delta": round(p_mean - b_mean, 2),
            "baseline_pass_count": b_pass_cnt,
            "baseline_pass_rate_pct": b_pass_pct,
            "baseline_mean_score": b_mean,
            "baseline_triple_surface_parity_count": b_parity,
            "candidate_pass_count": p_pass_cnt,
            "candidate_pass_rate_pct": p_pass_pct,
            "candidate_mean_score": p_mean,
            "candidate_triple_surface_parity_count": p_parity,
        },
        "shared_tasks": per_task,
        "baseline": base_rep,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CostAnatomy v0.0.1 Declarative Multi-Market Benchmark Grader")
    parser.add_argument("candidate_json", nargs="?", help="Path to a single candidate Cost Graph JSON file")
    parser.add_argument("--task", help="Task ID (e.g. EG-01, US-01, SG-01) when grading a single candidate file")
    parser.add_argument("--mode", choices=("snapshot", "live"), default="snapshot", help="Grading mode (default: snapshot)")
    parser.add_argument("--run-all", action="store_true", help="Verify all 36 reference solutions (snapshot + live) and run global trap kill-tests")
    parser.add_argument("--eval-dir", type=Path, default=None, help="Directory of candidate <TASK_ID>*.json submissions to batch-grade")
    parser.add_argument("--ab-baseline-dir", type=Path, default=None, help="Optional baseline directory for A/B comparison against --eval-dir")
    parser.add_argument("--check-surface-parity", action="store_true", help="Verify 0.00-penny Triple-Surface Parity (.xlsx + .html) on --eval-dir")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON output file path")
    parser.add_argument("--write-results", action="store_true", help="Write grading report to benchmarks/results/")
    args = parser.parse_args(argv)

    if args.eval_dir is not None:
        tasks, _ = load_tasks_and_references()
        primary_rep = evaluate_directory(
            args.eval_dir,
            tasks,
            mode=args.mode,
            check_surface_parity=args.check_surface_parity,
        )
        print(
            f"EVAL SUMMARY ({args.eval_dir.name}, mode={args.mode}): "
            f"Strict Pass = {primary_rep['strict_pass_count']}/{primary_rep['task_count']} ({primary_rep['strict_pass_rate_pct']:.1f}%) | "
            f"Mean Final = {primary_rep['mean_final_score']:.2f}/100 (Raw = {primary_rep['mean_raw_rubric_score']:.2f}/100)"
        )
        out_payload: dict[str, Any] = primary_rep
        if args.ab_baseline_dir is not None:
            base_rep = evaluate_directory(
                args.ab_baseline_dir,
                tasks,
                mode=args.mode,
                check_surface_parity=args.check_surface_parity,
            )
            ab_block = _compute_ab_comparison(primary_rep, base_rep, args.mode)
            out_payload = {
                "mode": args.mode,
                "shared_task_count": ab_block["shared_task_count"],
                "baseline": base_rep,
                "candidate": primary_rep,
                "ab_deltas_on_shared_tasks": ab_block["ab_deltas_on_shared_tasks"],
                "shared_tasks": ab_block["shared_tasks"],
            }
            print("A/B COMPARISON DELTAS:", json.dumps(out_payload["ab_deltas_on_shared_tasks"], indent=2))

        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(out_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        if args.write_results:
            RESULTS_DIR.mkdir(parents=True, exist_ok=True)
            other_mode = "snapshot" if args.mode == "live" else "live"
            other_rep = evaluate_directory(
                args.eval_dir,
                tasks,
                mode=other_mode,
                check_surface_parity=args.check_surface_parity,
            )
            live_r = primary_rep if args.mode == "live" else other_rep
            snap_r = primary_rep if args.mode == "snapshot" else other_rep
            l2_report = {
                "suite": "CostAnatomy v0.0.1 Multi-Market Blind Live-Web Evaluation",
                "anchor_date": "2026-12-22",
                "task_count": live_r["task_count"],
                "live_mode": live_r,
                "snapshot_mode": snap_r,
            }
            l2_path = RESULTS_DIR / "layer2_live_eval_report.json"
            l2_path.write_text(json.dumps(l2_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"Saved Layer-2 blind live evaluation report -> {l2_path}")

            if args.ab_baseline_dir is not None:
                other_base = evaluate_directory(
                    args.ab_baseline_dir,
                    tasks,
                    mode=other_mode,
                    check_surface_parity=args.check_surface_parity,
                )
                base_live = base_rep if args.mode == "live" else other_base
                base_snap = base_rep if args.mode == "snapshot" else other_base
                ab_report = {
                    "suite": "CostAnatomy v0.0.1 Stratified 12-Country A/B Comparison (Unassisted Baseline vs. CostAnatomy)",
                    "anchor_date": "2026-12-22",
                    "live_mode": _compute_ab_comparison(live_r, base_live, "live"),
                    "snapshot_mode": _compute_ab_comparison(snap_r, base_snap, "snapshot"),
                }
                ab_path = RESULTS_DIR / "layer2_ab_comparison.json"
                ab_path.write_text(json.dumps(ab_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                print(f"Saved Layer-2 A/B comparison report -> {ab_path}")
        return 0

    if args.run_all or not args.candidate_json:
        run_full_benchmark_suite(write_results=args.write_results, output_path=args.output)
        return 0

    tasks, _ = load_tasks_and_references()
    cand_path = Path(args.candidate_json)
    try:
        cand = json.loads(cand_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"ERROR: Failed to read candidate JSON '{cand_path}': {exc}", file=sys.stderr)
        return 2

    proj_obj = cand.get("project") if isinstance(cand, dict) and isinstance(cand.get("project"), dict) else {}
    tid = (args.task or proj_obj.get("task_id") or "").strip().upper()
    if not tid:
        m = re.search(r"([A-Z]{2}-\d{2})", cand_path.name, flags=re.IGNORECASE)
        if m:
            tid = m.group(1).upper()

    if tid not in tasks:
        print(f"ERROR: Unknown task ID '{tid}'. Expected one of {sorted(tasks.keys())}.", file=sys.stderr)
        return 2

    res = grade_candidate(cand, tasks[tid], mode=args.mode)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
