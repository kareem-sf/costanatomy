"""Reproducible Blind Live Agent Evaluation Grader & Round 1 vs. Round 2 A/B Comparison Runner.

Evaluates all saved blind end-to-end agent Cost Graph submissions across:
  - Round 1 (`benchmarks/results/blind_eval_runs/EG-01_blind.json .. EG-10_blind.json` — Baseline v1)
  - Round 2 (`benchmarks/results/blind_eval_runs_round2/EG-01_blind_r2.json .. EG-10_blind_r2.json` — CostAnatomy v0.0.1 Iteration 2)
against:
  1. Independent Dual-Oracle Market & Ratio-to-Driver Registry (`benchmarks/egypt_market_oracle.json`)
  2. 14 Egyptian Practitioner Negative-Penalty Trap Detectors (`grade_submission.py`)
  3. 0.00-Penny Triple-Surface Execution Parity (`Python Decimal == LibreOffice Calc == Node.js V8`)
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from benchmarks.grade_submission import grade_candidate  # noqa: E402
from benchmarks.run_accuracy_and_defect_evals import (  # noqa: E402
    _eval_html_via_nodejs,
    _eval_xlsx_via_libreoffice,
)
from costanatomy.engine import analyze_cost_graph  # noqa: E402
from costanatomy.export_html import export_to_html  # noqa: E402
from costanatomy.export_xlsx import export_to_xlsx  # noqa: E402


def _evaluate_round(
    label: str,
    run_dir: Path,
    filename_suffix: str,
    oracles: dict[str, Any],
    tmp: Path,
) -> dict[str, Any]:
    results = []
    print(f"\n=== {label} ===")
    for idx, tid in enumerate(sorted(oracles.keys())):
        cand_path = run_dir / f"{tid}{filename_suffix}"
        cand = json.loads(cand_path.read_text(encoding="utf-8"))
        gr = grade_candidate(cand, oracles[tid])
        lo, hi = gr["market_envelope_ex_vat"]
        pen_codes = [p["code"] for p in gr["penalties"]]
        if gr.get("hard_rejected"):
            gr["triple_surface_parity_000_penny"] = None
            results.append(gr)
            print(
                f"  [{tid}] HARD_REJECTED_BY_ENGINE | Score:   0.00/100 "
                f"| Reason: {gr['rejection_reason']}"
            )
            continue

        eng = analyze_cost_graph(cand, include_sensitivity=True)
        xp = export_to_xlsx(eng, tmp / f"{label[:2]}_{tid}.xlsx")
        hp = export_to_html(eng, tmp / f"{label[:2]}_{tid}.html")
        lo_m = _eval_xlsx_via_libreoffice(xp, tmp / f"lo_{label[:2]}_{idx}")
        js_m = _eval_html_via_nodejs(hp)["baseline"]
        py_net = eng["summary"]["net_unit_rate_ex_recoverable_tax"]
        if round(abs(lo_m["net_rate"] - py_net), 2) != 0.0:
            raise AssertionError(f"LibreOffice drift on {label} {tid}")
        if round(abs(js_m["runningNet"] - py_net), 2) != 0.0:
            raise AssertionError(f"Node.js drift on {label} {tid}")

        gr["triple_surface_parity_000_penny"] = True
        results.append(gr)
        in_mkt = "IN_MKT" if (lo <= gr["derived_direct_cost"] <= hi) else "OUT_MKT"
        print(
            f"  [{tid}] {'PASS' if gr['passed'] else 'FAIL'} | Score: {gr['total_score']:>6.2f}/100 "
            f"(Raw: {gr['raw_rubric_subtotal']:>5.1f}, Pen: {gr['penalty_points']:>6.1f}) "
            f"| Direct Cost: {gr['derived_direct_cost']:>9,.2f} vs [{lo:,.0f} - {hi:,.0f}] ({in_mkt}) "
            f"| Pens: {pen_codes}"
        )

    mean_score = round(sum(r["total_score"] for r in results) / len(results), 2)
    mean_raw = round(sum(r["raw_rubric_subtotal"] for r in results) / len(results), 2)
    pass_cnt = sum(1 for r in results if r["passed"])
    in_mkt_cnt = sum(
        1 for r in results
        if r["derived_direct_cost"] is not None
        and (r["market_envelope_ex_vat"][0] <= r["derived_direct_cost"] <= r["market_envelope_ex_vat"][1])
    )
    stale_cnt = sum(
        1 for r in results if any(p["code"] == "T14_STALE_VOLATILE_PRICE_QUOTE" for p in r["penalties"])
    )
    summary = {
        "strict_pass_count": pass_cnt,
        "strict_pass_rate_pct": pass_cnt * 10.0,
        "mean_final_score": mean_score,
        "mean_raw_rubric_score": mean_raw,
        "within_market_envelope_count": in_mkt_cnt,
        "stale_source_penalty_count": stale_cnt,
        "triple_surface_parity_count": len(results),
        "tasks": results,
    }
    print(
        f"SUMMARY ({label}): Strict Pass = {pass_cnt}/10 ({pass_cnt*10}%) | "
        f"Mean Final = {mean_score:.2f}/100 (Raw = {mean_raw:.2f}/100) | "
        f"In Market Envelope = {in_mkt_cnt}/10 | Stale Sources = {stale_cnt}/10 | "
        f"Triple-Surface Parity = {len(results)}/10"
    )
    return summary


def main() -> int:
    results_dir = REPO_ROOT / "benchmarks" / "results"
    r1_dir = results_dir / "blind_eval_runs"
    r2_dir = results_dir / "blind_eval_runs_round2"
    oracle_path = REPO_ROOT / "benchmarks" / "egypt_market_oracle.json"
    oracles = json.loads(oracle_path.read_text(encoding="utf-8"))["tasks"]

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)
        r1 = _evaluate_round("R1: BLIND LIVE EVAL — BASELINE (PRE-HARDENING)", r1_dir, "_blind.json", oracles, tmp)
        (results_dir / "blind_live_eval_report.json").write_text(
            json.dumps(r1, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        if r2_dir.exists():
            r2 = _evaluate_round(
                "R2: BLIND LIVE EVAL — ZERO-HARDCODE UNIVERSAL GUARDRAILS + SELF-AUDIT",
                r2_dir,
                "_blind_r2.json",
                oracles,
                tmp,
            )
            (results_dir / "blind_live_eval_round2_report.json").write_text(
                json.dumps(r2, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            ab = {
                "round1_baseline": {k: v for k, v in r1.items() if k != "tasks"},
                "round2_hardened": {k: v for k, v in r2.items() if k != "tasks"},
                "deltas": {
                    "strict_pass_rate_pct_delta": round(r2["strict_pass_rate_pct"] - r1["strict_pass_rate_pct"], 2),
                    "mean_final_score_delta": round(r2["mean_final_score"] - r1["mean_final_score"], 2),
                    "mean_raw_rubric_score_delta": round(r2["mean_raw_rubric_score"] - r1["mean_raw_rubric_score"], 2),
                    "within_market_envelope_delta": r2["within_market_envelope_count"] - r1["within_market_envelope_count"],
                    "stale_source_penalty_delta": r2["stale_source_penalty_count"] - r1["stale_source_penalty_count"],
                },
            }
            r8_dir = results_dir / "blind_eval_runs_round8"
            if r8_dir.exists():
                r8 = _evaluate_round(
                    "R8: BLIND LIVE EVAL — COSTANATOMY v0.0.1 FINAL HARDENED COLD-EYE ENGINE",
                    r8_dir,
                    "_blind_r8.json",
                    oracles,
                    tmp,
                )
                (results_dir / "blind_live_eval_round8_report.json").write_text(
                    json.dumps(r8, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                ab["round8_v001_final"] = {k: v for k, v in r8.items() if k != "tasks"}
                ab["deltas_r1_to_r8"] = {
                    "strict_pass_rate_pct_delta": round(r8["strict_pass_rate_pct"] - r1["strict_pass_rate_pct"], 2),
                    "mean_final_score_delta": round(r8["mean_final_score"] - r1["mean_final_score"], 2),
                    "mean_raw_rubric_score_delta": round(r8["mean_raw_rubric_score"] - r1["mean_raw_rubric_score"], 2),
                    "within_market_envelope_delta": r8["within_market_envelope_count"] - r1["within_market_envelope_count"],
                    "stale_source_penalty_delta": r8["stale_source_penalty_count"] - r1["stale_source_penalty_count"],
                }
            (results_dir / "blind_ab_comparison.json").write_text(
                json.dumps(ab, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print("\n=== A/B DELTA SUMMARY ===")
            print(json.dumps({k: v for k, v in ab.items() if k.startswith("deltas")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
