"""Performance, Memory & Extreme Scaling Benchmark Suite for CostAnatomy (up to 400 stages / 2,000 components)."""

from __future__ import annotations

import json
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from benchmarks.generate_corpus import build_corpus  # noqa: E402
from costanatomy.engine import analyze_cost_graph, load_and_analyze  # noqa: E402
from costanatomy.export_html import export_to_html  # noqa: E402
from costanatomy.export_xlsx import export_to_xlsx  # noqa: E402


def _make_synthetic_epc_graph(num_stages: int, comps_per_stage: int) -> dict:
    currencies = ["USD", "EUR", "CNY", "GBP"]
    return {
        "schema_version": "1.0",
        "project": {
            "item_name": f"Mega Industrial EPC Complex ({num_stages} Stages / {num_stages * comps_per_stage} Components)",
            "asker_role": "Main Contractor",
            "item_unit": "lot",
            "analysis_quantity": 2500,
            "target_currency": "SAR",
            "location": "Jubail, Saudi Arabia",
            "depth_level": "L3_DEEP_RAW",
            "analysis_date": "2026-12-21",
        },
        "fx_rates": {"USD": 3.75, "EUR": 4.02, "CNY": 0.52, "GBP": 4.78},
        "stages": [
            {
                "id": f"st_{i:04d}",
                "name": f"Industrial Process Stage {i}",
                "actor": f"Upstream Tier-{i % 12} Supplier",
                "depends_on": [f"st_{i-1:04d}"] if i > 0 else [],
                "components": [
                    {
                        "id": f"c_{i}_{j}",
                        "name": f"Engineered Component {i}.{j}",
                        "cost_basis": "lump_sum_amortized" if j == 0 else "per_unit",
                        "quantity_per_unit": 1 if j == 0 else (1.15 + (j * 0.25)),
                        "unit": "lot" if j == 0 else "kg",
                        "unit_cost": 15000.0 if j == 0 else (12.4 + (i % 17) + j * 1.5),
                        "currency": currencies[(i + j) % len(currencies)],
                        "losses_pct": [0.05, 0.02],
                        "loss_mode": "compounding",
                        "confidence": ("verified_quote", "official_index", "benchmark", "assumed")[(i + j) % 4],
                    }
                    for j in range(comps_per_stage)
                ],
                "percentage_adders": [{"name": "Freight/Duty", "pct": 0.02, "basis": "stage_direct", "confidence": "benchmark"}],
                "margin": {"mode": "markup" if i % 2 == 0 else "margin", "basis": "stage_total", "pct": 0.08, "confidence": "benchmark"},
            }
            for i in range(num_stages)
        ],
    }


def main() -> int:
    corpus_files = build_corpus()
    results_dir = REPO_ROOT / "benchmarks" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    print("=== 1. Multi-Archetype Corpus Dissection Summary ===")
    corpus_rows = []
    for fp in corpus_files:
        t0 = time.perf_counter()
        res = load_and_analyze(fp, include_sensitivity=True)
        ms = (time.perf_counter() - t0) * 1000.0
        s = res["summary"]
        p = res["project"]
        row = {
            "file": fp.name,
            "item": p["item_name"],
            "stages": len(res["stages"]),
            "currency": p["target_currency"],
            "unit": p["item_unit"],
            "direct_cost": s["net_unit_rate_ex_recoverable_tax"],
            "upstream_margins_pct": s["total_actor_margins_share_pct"],
            "recoverable_tax": s["recoverable_tax_per_unit"],
            "aace_class": s["aace_class"],
            "eval_ms": round(ms, 2),
        }
        corpus_rows.append(row)
        print(
            f"  - {fp.name:<48} | Direct Cost: {row['direct_cost']:>12,.2f} {row['currency']}/{row['unit']:<4} "
            f"| Margins: {row['upstream_margins_pct']:>5.1f}% | {row['aace_class']} | {row['eval_ms']:>6.2f} ms"
        )

    print("\n=== 2. Extreme Scale & Memory Stress Benchmarks (Up to 2,000 Components) ===")
    scale_rows = []
    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)
        for stages, cps in [(10, 5), (50, 5), (100, 5), (250, 4), (400, 5)]:
            total_comps = stages * cps
            graph = _make_synthetic_epc_graph(stages, cps)

            # True wall-clock latency (without tracemalloc hook overhead)
            t0 = time.perf_counter()
            res = analyze_cost_graph(graph, include_sensitivity=True)
            t_engine_ms = (time.perf_counter() - t0) * 1000.0

            t1 = time.perf_counter()
            xp = export_to_xlsx(res, tmp / f"scale_{total_comps}.xlsx")
            t_xlsx_ms = (time.perf_counter() - t1) * 1000.0

            t2 = time.perf_counter()
            hp = export_to_html(res, tmp / f"scale_{total_comps}.html")
            t_html_ms = (time.perf_counter() - t2) * 1000.0

            # Separate memory-profiling pass
            tracemalloc.start()
            _ = analyze_cost_graph(graph, include_sensitivity=True)
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            srow = {
                "stages": stages,
                "components": total_comps,
                "engine_with_sensitivity_ms": round(t_engine_ms, 2),
                "xlsx_export_ms": round(t_xlsx_ms, 2),
                "html_export_ms": round(t_html_ms, 2),
                "total_pipeline_ms": round(t_engine_ms + t_xlsx_ms + t_html_ms, 2),
                "peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
                "xlsx_kb": round(xp.stat().st_size / 1024, 1),
                "html_kb": round(hp.stat().st_size / 1024, 1),
            }
            scale_rows.append(srow)
            print(
                f"  - {stages:>3} stages / {total_comps:>4} comps | Engine+Sens: {srow['engine_with_sensitivity_ms']:>7.2f} ms "
                f"| XLSX: {srow['xlsx_export_ms']:>6.2f} ms | HTML: {srow['html_export_ms']:>6.2f} ms "
                f"| Peak RAM: {srow['peak_memory_mb']:>5.2f} MB"
            )

    report = {
        "benchmark_date": "2026-12-21",
        "corpus_results": corpus_rows,
        "scaling_results": scale_rows,
    }
    out_json = results_dir / "extreme_eval_summary.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nSaved machine-readable benchmark report -> {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
