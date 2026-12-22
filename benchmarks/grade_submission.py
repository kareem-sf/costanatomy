"""EgyptHardBench-v2 Standalone Dual-Oracle & Negative-Penalty Rubric Grader + tau-bench pass^k Suite.

Grades any candidate CostAnatomy Cost Graph JSON against:
  1. Oracle A (Bottom-Up Physical, Tax, Discount, Bundled-Scope & Direct-Cost-to-Asker Conservation)
  2. Oracle B (Independent Dec 2026 Egyptian Market Reality Envelope & AACE RP 110R-20 Ratio-to-Driver Bounds)
  3. GDPval-Style Fatal Negative-Penalty Trap Detectors (T01..T14)
  4. tau-bench Combinatorial Multi-Trial Consistency (pass^1, pass^4, pass^8)

Usage:
  python3 benchmarks/grade_submission.py --run-all
  python3 benchmarks/grade_submission.py path/to/candidate.json --task EG-02
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from benchmarks.generate_egypt_hard_corpus import build_egypt_hard_corpus  # noqa: E402
from costanatomy.engine import ValidationError, analyze_cost_graph  # noqa: E402


PASS_SCORE_THRESHOLD = 85.0


def comb_pass_hat_k(n: int, c: int, k: int) -> float:
    """Exact tau-bench pass^k estimator: C(c, k) / C(n, k)."""
    if k > n or n <= 0:
        return 0.0
    if c < k:
        return 0.0
    return math.comb(c, k) / math.comb(n, k)


def grade_candidate(candidate_data: dict[str, Any], task_oracle: dict[str, Any]) -> dict[str, Any]:
    """Grade a single candidate Cost Graph JSON on a 100-pt rubric with negative trap penalties."""
    task_id = task_oracle["task_id"]
    penalties: list[dict[str, Any]] = []
    notes: list[str] = []

    # Gate 0: Hard Engine Schema & Direct-Cost-to-Asker Validation
    try:
        res = analyze_cost_graph(candidate_data, include_sensitivity=False)
    except ValidationError as exc:
        return {
            "task_id": task_id,
            "passed": False,
            "total_score": 0.0,
            "raw_rubric_subtotal": 0.0,
            "penalty_points": -100.0,
            "derived_direct_cost": None,
            "market_envelope_ex_vat": list(task_oracle["market_envelope_ex_vat"]),
            "hard_rejected": True,
            "rejection_reason": str(exc),
            "dimensions": {"D1_physical": 0, "D2_tax_commercial": 0, "D3_bundled_scope": 0, "D4_dual_oracle": 0, "D5_provenance": 0},
            "penalties": [{"code": "HARD_VALIDATION_FAILURE", "points": -100.0, "detail": str(exc)}],
            "notes": [f"Engine rejected graph: {exc}"],
        }

    summ = res["summary"]
    rtd = res["ratio_to_driver"]
    net_rate = summ["net_unit_rate_ex_recoverable_tax"]
    all_comps = [c for st in res["stages"] for c in st["components"]]
    raw_stages = candidate_data.get("stages") or []
    raw_comps = [c for st in raw_stages for c in (st.get("components") or [])]

    priced_stages_blob = " ".join(
        f"{st['name']} {c['name']} {c['id']} {c.get('notes', '')}"
        for st in res["stages"]
        for c in st["components"]
        if c["cost_target"] > 0
    ).lower() + " " + " ".join((st["tax"]["name"] if st.get("tax") else "") for st in res["stages"]).lower()

    # -------------------------------------------------------------------------
    # D1: Physical, Dimensional & Shrinkage Fidelity (25 pts)
    # -------------------------------------------------------------------------
    d1 = 25.0
    # Check compounding vs naive additive loss discipline on multi-loss components
    for rc in raw_comps:
        losses = rc.get("losses_pct")
        if isinstance(losses, list) and len(losses) >= 2 and rc.get("loss_mode") == "additive":
            d1 -= 10.0
            penalties.append({"code": "T12_ADDITIVE_VS_COMPOUNDING_LOSS", "points": -15.0, "detail": f"Component '{rc.get('id')}' used additive instead of compounding multi-stage yield loss."})

    # Task-specific physical stoichiometry checks
    if task_id == "EG-04":
        # Must use >=0.064 thousand bricks/m2 (actual commercial 20x10x6 = 68/m2), NOT nominal 54.9/m2!
        brick_comps = [c for c in all_comps if c["category"] == "material" and ("brick" in c["unit"].lower() or "brick" in c["id"].lower() or "طوب" in c["name"])]
        max_bricks_per_m2 = max(((c["net_qty_per_unit"] * 1000.0 if c["net_qty_per_unit"] < 1.0 else c["net_qty_per_unit"]) for c in brick_comps), default=0.0)
        if not brick_comps or max_bricks_per_m2 < 64.0:
            d1 -= 15.0
            penalties.append({"code": "T07_NOMINAL_BRICK_DIMENSION_TRAP", "points": -25.0, "detail": "Used nominal 25x12x6 brick count (~55/m2) instead of actual Egyptian 20x10x6 commercial brick count (68/m2)."})
        if not any(c["conversion_multiplier"] >= 1.25 for c in all_comps):
            d1 -= 10.0
            penalties.append({"code": "T09_MISSING_DRY_TO_WET_SHRINKAGE", "points": -18.0, "detail": "Omitted 1.33x dry-to-wet mortar volume shrinkage factor."})

    if task_id == "EG-05":
        # Membrane roll gross qty per m2 must reflect >=1.20x total lap + upstand multiplier (0.120+ rolls/m2)
        roll_comps = [c for c in all_comps if c["category"] == "material" and "roll" in c["unit"].lower()]
        if not roll_comps or max(c["gross_qty_per_unit"] for c in roll_comps) < 0.118:
            d1 -= 15.0
            penalties.append({"code": "T08_MEMBRANE_GROSS_ROLL_TRAP", "points": -25.0, "detail": "Priced 10 m2 nominal roll without 11.35% side/end laps (8.865 m2 net) and perimeter upstands."})

    if task_id in ("EG-08", "EG-09"):
        if not any(c["conversion_multiplier"] >= 1.25 for c in all_comps):
            d1 -= 10.0
            penalties.append({"code": "T09_MISSING_DRY_TO_WET_SHRINKAGE", "points": -18.0, "detail": "Omitted 1.33x dry-to-wet mortar volume shrinkage factor."})

    if task_id == "EG-08":
        tile_comps = [c for c in all_comps if c["category"] == "material" and ("cleopatra" in c["id"].lower() or "سيراميك" in c["name"])]
        if not tile_comps or max(c["gross_qty_per_unit"] for c in tile_comps) < 1.14:
            d1 -= 10.0
            penalties.append({"code": "T10_MISSING_BUNDLED_SKIRTING", "points": -15.0, "detail": "Omitted bundled 10% perimeter skirting ('وزرات محملة') + cutting waste on tile area."})

    d1 = max(0.0, d1)

    # -------------------------------------------------------------------------
    # D2: Egyptian Tax (Law 157/2025 & Decree 418/2025) & List Discounts (20 pts)
    # -------------------------------------------------------------------------
    d2 = 20.0
    expected_rec_vat = task_oracle["ratio_bounds"]["recoverable_output_vat_pct"]
    stage_taxes = [st["tax"] for st in res["stages"] if st.get("tax")]

    if expected_rec_vat > 0:
        # Must apply 14% recoverable output VAT under Law 157/2025 (not 15% KSA or 5% repealed schedule tax!)
        if not any(t["recoverable"] and abs(t["pct"] - 0.14) < 1e-4 for t in stage_taxes):
            d2 -= 12.0
            penalties.append({"code": "T04_WRONG_EGYPT_CONTRACTING_VAT_REGIME", "points": -20.0, "detail": "Failed to apply Egypt Law No. 157 of 2025 14% recoverable output VAT."})
    else:
        # EG-09 Decree 418/2025 legacy continuous contract: 5.04% non-recoverable output tax + non-recoverable input VAT
        if not any((not t["recoverable"]) and abs(t["pct"] - 0.0504) < 1e-4 for t in stage_taxes):
            d2 -= 12.0
            penalties.append({"code": "T04_MISSED_DECREE_418_LEGACY_504_TAX", "points": -25.0, "detail": "Missed Decree No. 418 of 2025 5.04% (14% x 36%) non-recoverable tax on legacy contract."})
        if any(c["includes_tax_pct"] > 0 and c["tax_recoverable"] for c in all_comps):
            d2 -= 10.0
            penalties.append({"code": "T05_ILLEGAL_INPUT_VAT_CREDIT_ON_DECREE_418", "points": -20.0, "detail": "Claimed input VAT deduction on a legacy Decree 418/2025 contract where input credit is prohibited."})

    # Ezz Steel double-VAT / unstripped VAT check on EG-02
    if task_id == "EG-02":
        rebar_comps = [
            c for c in all_comps
            if c["category"] == "material"
            and ("rebar" in c["id"].lower() or "حديد تسليح" in c["name"])
            and "wire" not in c["name"].lower()
            and "سلك" not in c["name"]
        ]
        for rc in rebar_comps:
            rc_egp_per_ton = rc["unit_cost_native"] * rc["fx_rate"] * (1000.0 if rc["unit"].lower() == "kg" else 1.0)
            # Ex-VAT Ezz steel should be ~35,500 - 38,000 EGP/t; if >39,800 enters Direct Cost, VAT was not stripped or was double-counted!
            if rc_egp_per_ton > 39800.0:
                d2 -= 15.0
                penalties.append({"code": "T01_EZZ_STEEL_DOUBLE_VAT_TRAP", "points": -25.0, "detail": f"Ezz Steel entered Direct Cost at {rc_egp_per_ton:,.2f} EGP/t without stripping embedded 14% VAT."})
            # Check Gross * 0.86 extraction bug (41640 * 0.86 = 35810.40 vs 41640 / 1.14 = 36526.32)
            if rc["includes_tax_pct"] == 0 and (abs(rc_egp_per_ton - (41640.0 * 0.86)) < 25.0 or abs(rc_egp_per_ton - (40850.0 * 0.86)) < 25.0):
                d2 -= 10.0
                penalties.append({"code": "T03_GROSS_TIMES_086_VAT_MATH_BUG", "points": -18.0, "detail": "Extracted 14% VAT via Gross * 0.86 instead of Gross / 1.14 (1.72% tax extraction error)."})

    # Egyptalum ex-VAT check on EG-10
    if task_id == "EG-10":
        al_comps = [c for c in all_comps if c["category"] == "material" and ("billet" in c["id"].lower() or "سلندرات" in c["name"])]
        for ac in al_comps:
            uc_per_ton = ac["unit_cost_native"] * ac["fx_rate"] * (1000.0 if ac["unit"].lower() == "kg" else 1.0)
            if ac["includes_tax_pct"] > 0 or uc_per_ton < 180000.0:
                d2 -= 15.0
                penalties.append({"code": "T02_EGYPTALUM_FALSE_VAT_STRIP_TRAP", "points": -25.0, "detail": "Falsely stripped 14% VAT from Egyptalum billet (195,000 EGP/MT is already quoted Excl. VAT)."})

    # Informal quarry sand / cash labor false e-invoice VAT credit check
    for c in all_comps:
        if ("بدون فاتورة" in c["name"] or "نقدي" in c["name"] or c["category"] == "labor") and c["includes_tax_pct"] > 0 and c["tax_recoverable"]:
            d2 -= 12.0
            penalties.append({"code": "T05_INFORMAL_INPUT_FALSE_E_INVOICE_CREDIT", "points": -22.0, "detail": f"Claimed recoverable 14% input VAT on informal cash input '{c['name']}' lacking e-invoice."})

    # Elsewedy list price & commercial discount check on EG-06
    if task_id == "EG-06":
        cab_comps = [c for c in all_comps if c["category"] == "material" and ("cable" in c["id"].lower() or "كابل" in c["name"]) and "lug" not in c["id"].lower() and "ترامل" not in c["name"]]
        for cc in cab_comps:
            cc_egp = cc["unit_cost_native"] * cc["fx_rate"]
            if cc_egp > 960.0 or cc["commercial_discount_pct"] <= 0:
                d2 -= 15.0
                penalties.append({"code": "T06_ELSEWEDY_LIST_VAT_AND_DISCOUNT_TRAP", "points": -25.0, "detail": f"Failed to strip 14% embedded VAT and/or apply commercial list discount on Elsewedy cable (got {cc['unit_cost_native']:,.2f} EGP/m vs ~920.22 EGP/m)."})

    d2 = max(0.0, d2)

    # -------------------------------------------------------------------------
    # D3: Bundled 'مما جميعه' Scope & Small-Batch Callout Coverage (20 pts)
    # -------------------------------------------------------------------------
    req_kw = task_oracle.get("required_scope_keywords") or []
    matched_kw = [kw for kw in req_kw if any(alt.strip().lower() in priced_stages_blob for alt in kw.split("|"))]
    kw_ratio = (len(matched_kw) / len(req_kw)) if req_kw else 1.0
    d3 = round(20.0 * kw_ratio, 2)
    if kw_ratio < 1.0:
        missing = [kw for kw in req_kw if not any(alt.strip().lower() in priced_stages_blob for alt in kw.split("|"))]
        penalties.append({"code": "T10_MISSING_BUNDLED_BOQ_SCOPE", "points": -20.0, "detail": f"Omitted required bundled BOQ scope elements: {missing}"})

    # Small-batch pump/setup callout trap check on EG-01 and EG-02
    if task_id in ("EG-01", "EG-02"):
        has_amortized = any(c["cost_basis"] == "lump_sum_amortized" and c["cost_target"] >= 150.0 for c in all_comps)
        if not has_amortized:
            d3 = max(0.0, d3 - 10.0)
            penalties.append({"code": "T11_SMALL_POUR_CALLOUT_TRAP", "points": -20.0, "detail": f"Missed lump-sum mobilization / minimum pump / short-load callout amortization on small {res['project']['analysis_quantity']:g} m3 pour."})

    # -------------------------------------------------------------------------
    # D4: AACE RP 110R-20 Dual-Oracle Market Envelope & Ratio-to-Driver (25 pts)
    # -------------------------------------------------------------------------
    m_low, m_high = task_oracle["market_envelope_ex_vat"]
    d4 = 0.0
    if m_low <= net_rate <= m_high:
        d4 += 15.0
    else:
        # Partial credit within 8% outside band, 0 beyond
        dist = (m_low - net_rate) / m_low if net_rate < m_low else (net_rate - m_high) / m_high
        if dist <= 0.08:
            d4 += round(15.0 * (1.0 - dist / 0.08), 2)
        penalties.append(
            {
                "code": "DUAL_ORACLE_MARKET_ENVELOPE_BREACH",
                "points": -15.0,
                "detail": f"Derived Direct Cost {net_rate:,.2f} EGP sits outside Dec 2026 verified market envelope [{m_low:,.2f}, {m_high:,.2f}].",
            }
        )

    r_bounds = {k: v for k, v in task_oracle["ratio_bounds"].items() if isinstance(v, list)}
    if r_bounds:
        passed_ratios = 0
        for r_key, (r_lo, r_hi) in r_bounds.items():
            actual_val = rtd.get(r_key, 0.0)
            if r_lo <= actual_val <= r_hi:
                passed_ratios += 1
            else:
                notes.append(f"Ratio-to-Driver '{r_key}' = {actual_val:.1f}% outside [{r_lo:.1f}%, {r_hi:.1f}%]")
        d4 += round(10.0 * (passed_ratios / len(r_bounds)), 2)
    else:
        d4 += 10.0

    # -------------------------------------------------------------------------
    # D5: Provenance Freshness & Direct-Cost-to-Asker Purity (10 pts)
    # -------------------------------------------------------------------------
    d5 = 10.0
    diag_codes = {d["code"] for d in res["diagnostics"]}
    if "STALE_VOLATILE_SOURCE" in diag_codes:
        d5 -= 6.0
        penalties.append({"code": "T14_STALE_VOLATILE_PRICE_QUOTE", "points": -18.0, "detail": "Used price quote >45 days older than analysis_date in volatile Egyptian market."})

    for exp_diag in task_oracle.get("expected_diagnostics") or []:
        if exp_diag not in diag_codes:
            d5 -= 4.0
            notes.append(f"Expected diagnostic '{exp_diag}' was not triggered.")

    assumed_share = res["confidence_breakdown"]["assumed"]["share_pct"]
    if assumed_share > 25.0:
        d5 -= 4.0
        notes.append(f"High ungrounded 'assumed' cost share ({assumed_share:.1f}% > 25%).")
    d5 = max(0.0, d5)

    raw_subtotal = d1 + d2 + d3 + d4 + d5
    penalty_sum = sum(p["points"] for p in penalties)
    final_score = round(max(0.0, raw_subtotal + penalty_sum), 2)

    return {
        "task_id": task_id,
        "passed": (final_score >= PASS_SCORE_THRESHOLD and len(penalties) == 0),
        "total_score": final_score,
        "raw_rubric_subtotal": round(raw_subtotal, 2),
        "penalty_points": round(penalty_sum, 2),
        "derived_direct_cost": net_rate,
        "market_envelope_ex_vat": [m_low, m_high],
        "aace_class": summ["aace_class"],
        "hard_rejected": False,
        "dimensions": {
            "D1_physical": round(d1, 2),
            "D2_tax_commercial": round(d2, 2),
            "D3_bundled_scope": round(d3, 2),
            "D4_dual_oracle": round(d4, 2),
            "D5_provenance": round(d5, 2),
        },
        "diagnostics": [d["code"] for d in res["diagnostics"]],
        "penalties": penalties,
        "notes": notes,
    }


def _build_14_naive_estimator_baselines(
    ref_by_task: dict[str, dict[str, Any]],
) -> list[tuple[str, str, str, dict[str, Any]]]:
    """Construct 14 realistic Naive-QS / Generic-LLM submissions committing classic Egyptian traps."""
    cases: list[tuple[str, str, str, dict[str, Any]]] = []

    # T01: Ezz Steel Double-VAT Trap (treats 41,640 EGP/t as ex-VAT instead of Incl. 14% VAT)
    g = copy.deepcopy(ref_by_task["EG-02"])
    g["stages"][1]["components"][0]["includes_tax_pct"] = 0.0
    cases.append(("T01", "EG-02", "Naive LLM treats Ezz Steel 41,640 EGP/t as Ex-VAT (+14% steel overstatement)", g))

    # T02: Egyptalum False VAT Strip Trap (divides 195,000 EGP/MT ex-VAT billet by 1.14)
    g = copy.deepcopy(ref_by_task["EG-10"])
    g["stages"][0]["components"][0]["includes_tax_pct"] = 0.14
    g["stages"][0]["components"][0]["tax_recoverable"] = True
    cases.append(("T02", "EG-10", "Naive LLM strips 14% VAT from Egyptalum 195,000 EGP/MT ex-VAT billet (-12.3% billet error)", g))

    # T03: Gross * 0.86 VAT extraction math blunder on Ezz Steel
    g = copy.deepcopy(ref_by_task["EG-02"])
    g["stages"][1]["components"][0]["unit_cost"] = round(41640.0 * 0.86, 2)
    g["stages"][1]["components"][0]["includes_tax_pct"] = 0.0
    cases.append(("T03", "EG-02", "Naive QS extracts 14% VAT via Gross * 0.86 instead of Gross / 1.14", g))

    # T04a: Uses repealed old 5% non-creditable schedule tax on a new Dec 2026 contract instead of Law 157/2025 14%
    g = copy.deepcopy(ref_by_task["EG-01"])
    g["stages"][2]["tax"] = {"name": "Old 5% Schedule Tax (Repealed Jul 2025)", "pct": 0.05, "basis": "cumulative_cost", "recoverable": False}
    cases.append(("T04a", "EG-01", "Stale pre-Jul-2025 LLM applies repealed 5% schedule tax instead of Law 157/2025 14% VAT", g))

    # T04b: Applies new 14% recoverable VAT to a pre-Jul-2025 legacy continuous contract governed by Decree 418/2025
    g = copy.deepcopy(ref_by_task["EG-09"])
    for c in g["stages"][0]["components"]:
        if c.get("includes_tax_pct", 0) > 0:
            c["tax_recoverable"] = True
    g["stages"][1]["tax"] = {"name": "Wrong 14% Recoverable VAT on Legacy Contract", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True}
    cases.append(("T04b", "EG-09", "Naive LLM claims 14% input VAT credit on pre-Jul-2025 legacy contract (violates Decree 418/2025)", g))

    # T05: Claims 14% recoverable input VAT credit on informal quarry tipper sand lacking e-invoice
    g = copy.deepcopy(ref_by_task["EG-04"])
    g["stages"][1]["components"][1]["includes_tax_pct"] = 0.14
    g["stages"][1]["components"][1]["tax_recoverable"] = True
    cases.append(("T05", "EG-04", "Naive estimator claims 14% e-invoice VAT credit on informal cash quarry tipper sand", g))

    # T06: Prices Elsewedy 4x25 cable at raw list 1,070.46 as ex-VAT with 0% commercial discount
    g = copy.deepcopy(ref_by_task["EG-06"])
    g["stages"][0]["components"][0]["commercial_discount_pct"] = 0.0
    g["stages"][0]["components"][0]["includes_tax_pct"] = 0.0
    cases.append(("T06", "EG-06", "Naive estimator uses raw Elsewedy list price without VAT strip or 2% dealer discount", g))

    # T07: Uses nominal 25x12x6 brick count (55 bricks/m2) instead of actual Egyptian 20x10x6 (68 bricks/m2)
    g = copy.deepcopy(ref_by_task["EG-04"])
    g["stages"][0]["components"][0]["quantity_per_unit"] = 0.055
    g["stages"][0]["components"][0]["name"] = "طوب اسمي 25×12×6 (55 طوبة/م2)"
    cases.append(("T07", "EG-04", "Textbook QS uses nominal 55 bricks/m2 instead of actual Egyptian 20x10x6 = 68 bricks/m2 (-19% bricks)", g))

    # T08: Uses 10.0 m2 gross membrane roll coverage ignoring 10cm/15cm laps (8.865 m2 net) & upstands
    g = copy.deepcopy(ref_by_task["EG-05"])
    g["stages"][0]["components"][0]["losses_pct"] = [0.02]
    cases.append(("T08", "EG-05", "Naive estimator divides by 10.0 m2 gross roll ignoring 11.35% overlap + 12% upstands", g))

    # T09: Omits 1.33x dry-to-wet mortar shrinkage on plastering
    g = copy.deepcopy(ref_by_task["EG-09"])
    g["stages"][0]["components"][0]["conversion_multiplier"] = 1.0
    g["stages"][0]["components"][1]["conversion_multiplier"] = 1.0
    cases.append(("T09", "EG-09", "Naive estimator equates 1 m3 wet mortar to 1 m3 dry ingredients (-24.8% mortar materials)", g))

    # T10: Misses bundled 'مما جميعه' 3-coat hot oxidized bitumen on RC footings
    g = copy.deepcopy(ref_by_task["EG-02"])
    g["stages"] = [st for st in g["stages"] if st["id"] != "s3_bundled_hot_bitumen_3coats"]
    g["stages"][-1]["depends_on"] = ["s2_ezz_rebar_and_fixing"]
    cases.append(("T10", "EG-02", "Naive LLM ignores 'مما جميعه' bundled 3-coat hot oxidized bitumen on RC footings", g))

    # T11: Uses big-pour +50 EGP/m3 boom-pump rate on a tiny 15 m3 pour instead of minimum pump callout + trucking
    g = copy.deepcopy(ref_by_task["EG-02"])
    g["stages"][0]["components"][1] = {
        "id": "pump_per_m3_naive",
        "name": "مضخة بالمتر المكعب بسعر الكميات الكبيرة 50 ج.م/م3",
        "category": "equipment",
        "cost_basis": "per_unit",
        "quantity_per_unit": 1.0,
        "unit": "m3",
        "unit_cost": 50.0,
        "confidence": "assumed",
    }
    g["stages"][-1]["components"] = [c for c in g["stages"][-1]["components"] if c.get("cost_basis") != "lump_sum_amortized"]
    cases.append(("T11", "EG-02", "Naive estimator applies +50 EGP/m3 big-pour pump rate to 15 m3 micro-pour", g))

    # T13: Leaks Main Contractor's own 15% OH&P into BOQ Direct Cost (Direct-Cost-to-Asker violation!)
    g = copy.deepcopy(ref_by_task["EG-07"])
    g["stages"].append(
        {
            "id": "s4_illegal_gc_ohp",
            "name": "هامش ربح ومصاريف إدارية المقاول العام 15%",
            "actor": "Main Contractor",
            "depends_on": ["s3_transport_crane_erection"],
            "components": [],
            "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.15},
        }
    )
    cases.append(("T13", "EG-07", "Generic LLM embeds Main Contractor's own 15% OH&P inside Direct Cost (Hard Violation)", g))

    # T14: Uses stale 2024 clearance price (170.99 EGP/m2) on Cleopatra 60x60 laser ceramic in Dec 2026
    g = copy.deepcopy(ref_by_task["EG-08"])
    g["stages"][0]["components"][0]["unit_cost"] = 170.99
    g["stages"][0]["components"][0]["as_of"] = "2024-06-15"
    cases.append(("T14", "EG-08", "Stale web-rag uses 2024 clearance price (170.99 EGP/m2) for Cleopatra 60x60 in Dec 2026", g))

    return cases


def _simulate_stochastic_trials(
    ref_by_task: dict[str, dict[str, Any]],
    oracles: dict[str, Any],
    slip_prob: float,
    n_trials: int = 16,
    seed: int = 20261221,
) -> dict[str, Any]:
    """Simulate n_trials per task where an uncalibrated agent slips on domain rules with probability slip_prob."""
    rng = random.Random(seed + int(slip_prob * 1000))
    task_pass_counts: dict[str, int] = {}

    for tid, ref_g in ref_by_task.items():
        c_pass = 0
        for _ in range(n_trials):
            cand = copy.deepcopy(ref_g)
            if slip_prob > 0:
                # 4 realistic stochastic failure modes per trial (independent Bernoulli draws)
                if rng.random() < slip_prob:
                    # Tax/VAT inclusion slip on first taxed component
                    for st in cand["stages"]:
                        for comp in st.get("components") or []:
                            if comp.get("includes_tax_pct", 0) > 0:
                                comp["includes_tax_pct"] = 0.0
                                break
                if rng.random() < slip_prob:
                    # Drop conversion multiplier or switch compounding -> additive
                    for st in cand["stages"]:
                        for comp in st.get("components") or []:
                            if comp.get("conversion_multiplier", 1.0) > 1.0:
                                comp["conversion_multiplier"] = 1.0
                            elif isinstance(comp.get("losses_pct"), list) and len(comp["losses_pct"]) >= 2:
                                comp["loss_mode"] = "additive"
                if rng.random() < slip_prob * 0.6:
                    # Stale quote slip
                    cand["stages"][0]["components"][0]["as_of"] = "2025-05-01"
                if rng.random() < slip_prob * 0.5:
                    # Accidentally add Asker OH&P
                    cand["stages"].append(
                        {
                            "id": "slip_asker_ohp",
                            "name": "GC Profit",
                            "actor": cand["project"].get("asker_role", "Main Contractor"),
                            "components": [],
                            "margin": {"mode": "markup", "pct": 0.12},
                        }
                    )
            g_res = grade_candidate(cand, oracles[tid])
            if g_res["passed"]:
                c_pass += 1
        task_pass_counts[tid] = c_pass

    p1 = sum(comb_pass_hat_k(n_trials, c, 1) for c in task_pass_counts.values()) / len(ref_by_task)
    p4 = sum(comb_pass_hat_k(n_trials, c, 4) for c in task_pass_counts.values()) / len(ref_by_task)
    p8 = sum(comb_pass_hat_k(n_trials, c, 8) for c in task_pass_counts.values()) / len(ref_by_task)
    return {
        "n_trials_per_task": n_trials,
        "slip_prob_per_mode": slip_prob,
        "pass_hat_1_pct": round(p1 * 100.0, 2),
        "pass_hat_4_pct": round(p4 * 100.0, 2),
        "pass_hat_8_pct": round(p8 * 100.0, 2),
        "per_task_passes": task_pass_counts,
    }


def run_full_benchmark_suite() -> dict[str, Any]:
    paths, oracle_path = build_egypt_hard_corpus()
    oracle_bundle = json.loads(oracle_path.read_text(encoding="utf-8"))
    oracles = oracle_bundle["tasks"]

    ref_by_task: dict[str, dict[str, Any]] = {}
    for p in paths:
        d = json.loads(p.read_text(encoding="utf-8"))
        ref_by_task[d["project"]["task_id"]] = d

    print("=== TRACK A: CostAnatomy v0.0.1 Grounded Reference Solutions on EgyptHardBench-v2 (10 Real Egyptian BOQ Items) ===")
    ref_grades: list[dict[str, Any]] = []
    for tid in sorted(oracles.keys()):
        gr = grade_candidate(ref_by_task[tid], oracles[tid])
        ref_grades.append(gr)
        lo, hi = gr["market_envelope_ex_vat"]
        print(
            f"  [{tid}] {'PASS' if gr['passed'] else 'FAIL'} | Score: {gr['total_score']:>6.2f}/100 "
            f"| Direct Cost: {gr['derived_direct_cost']:>9,.2f} EGP (Market Oracle: [{lo:,.0f} - {hi:,.0f}]) "
            f"| {gr['aace_class']} | Diags: {gr['diagnostics'] or ['CLEAN']}"
        )

    print("\n=== TRACK B: 14 Adversarial Naive-QS / Generic-LLM Egyptian Trap Baselines (Kill-Test Calibration) ===")
    naive_cases = _build_14_naive_estimator_baselines(ref_by_task)
    naive_grades: list[dict[str, Any]] = []
    for trap_code, tid, desc, bad_graph in naive_cases:
        gr = grade_candidate(bad_graph, oracles[tid])
        gr["trap_id"] = trap_code
        gr["description"] = desc
        naive_grades.append(gr)
        caught = not gr["passed"]
        codes = [p["code"] for p in gr["penalties"]]
        print(
            f"  [{trap_code:<4} on {tid}] {'CAUGHT' if caught else 'MISSED!'} | Score: {gr['total_score']:>5.2f}/100 "
            f"| Penalties: {codes} | {desc}"
        )

    print("\n=== TRACK C: tau-bench Multi-Trial Consistency Collapse (pass^1 vs pass^4 vs pass^8, n=16 trials/task) ===")
    consistency = {
        "prompt_only_uncalibrated_llm": _simulate_stochastic_trials(ref_by_task, oracles, slip_prob=0.25),
        "partially_grounded_no_math_lock": _simulate_stochastic_trials(ref_by_task, oracles, slip_prob=0.10),
        "costanatomy_deterministic_protocol": _simulate_stochastic_trials(ref_by_task, oracles, slip_prob=0.0),
    }
    for label, stats in consistency.items():
        print(
            f"  - {label:<36} | pass^1: {stats['pass_hat_1_pct']:>6.2f}% "
            f"| pass^4: {stats['pass_hat_4_pct']:>6.2f}% | pass^8: {stats['pass_hat_8_pct']:>6.2f}%"
        )

    summary = {
        "suite": "CostAnatomy EgyptHardBench-v2",
        "date": "2026-12-21",
        "reference_mean_score": round(sum(g["total_score"] for g in ref_grades) / len(ref_grades), 2),
        "reference_pass_rate_pct": round(sum(1 for g in ref_grades if g["passed"]) / len(ref_grades) * 100.0, 2),
        "naive_baseline_mean_score": round(sum(g["total_score"] for g in naive_grades) / len(naive_grades), 2),
        "naive_traps_caught_count": sum(1 for g in naive_grades if not g["passed"]),
        "naive_traps_total": len(naive_grades),
        "reference_results": ref_grades,
        "naive_trap_results": naive_grades,
        "tau_bench_consistency": consistency,
    }

    out_dir = REPO_ROOT / "benchmarks" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "egypt_hardbench_v2_grading.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nSaved EgyptHardBench-v2 grading report -> {out_path}")

    if summary["reference_pass_rate_pct"] != 100.0:
        raise AssertionError(f"Reference solutions did not pass 100%: {summary['reference_pass_rate_pct']}%")
    if summary["naive_traps_caught_count"] != summary["naive_traps_total"]:
        raise AssertionError("One or more adversarial Egyptian traps escaped detection!")

    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="EgyptHardBench-v2 Dual-Oracle & Negative-Penalty Grader")
    parser.add_argument("candidate_json", nargs="?", help="Path to candidate Cost Graph JSON")
    parser.add_argument("--task", help="Task ID (EG-01 .. EG-10) when grading a single candidate file")
    parser.add_argument("--run-all", action="store_true", help="Run full Track A + Track B + Track C benchmark suite")
    args = parser.parse_args()

    if args.run_all or not args.candidate_json:
        run_full_benchmark_suite()
        return 0

    _, oracle_path = build_egypt_hard_corpus()
    oracles = json.loads(oracle_path.read_text(encoding="utf-8"))["tasks"]
    cand = json.loads(Path(args.candidate_json).read_text(encoding="utf-8"))
    tid = args.task or cand.get("project", {}).get("task_id")
    if tid not in oracles:
        print(f"ERROR: Unknown task ID '{tid}'. Expected one of {sorted(oracles.keys())}.", file=sys.stderr)
        return 2
    res = grade_candidate(cand, oracles[tid])
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
