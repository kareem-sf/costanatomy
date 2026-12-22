"""Extreme Mathematical Accuracy, Triple-Surface Parity (Python == LibreOffice Calc == Node.js V8)
across ALL 21 Cost Graphs (Examples + Global Archetypes + EgyptHardBench-v2), and Adversarial
Security/Fuzzing Evals for CostAnatomy.
"""

from __future__ import annotations

import copy
import json
import random
import re
import subprocess
import sys
import tempfile
import unittest
import warnings
from decimal import Decimal
from pathlib import Path

import openpyxl

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from benchmarks.generate_corpus import build_corpus  # noqa: E402
from benchmarks.generate_egypt_hard_corpus import build_egypt_hard_corpus  # noqa: E402
from costanatomy.engine import ValidationError, analyze_cost_graph, load_and_analyze  # noqa: E402
from costanatomy.export_html import export_to_html  # noqa: E402
from costanatomy.export_xlsx import export_to_xlsx  # noqa: E402


def _eval_xlsx_via_libreoffice(xlsx_path: Path, work_dir: Path) -> dict[str, float]:
    """Recalculate all live OOXML formulas via real headless LibreOffice Calc and read cached results."""
    lo_profile = work_dir / "lo_profile"
    out_dir = work_dir / "lo_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd1 = [
        "libreoffice",
        "--headless",
        f"-env:UserInstallation=file://{lo_profile}",
        "--convert-to",
        "ods",
        "--outdir",
        str(out_dir),
        str(xlsx_path),
    ]
    subprocess.run(cmd1, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    ods_file = out_dir / (xlsx_path.stem + ".ods")
    cmd2 = [
        "libreoffice",
        "--headless",
        f"-env:UserInstallation=file://{lo_profile}",
        "--convert-to",
        "xlsx",
        "--outdir",
        str(out_dir),
        str(ods_file),
    ]
    subprocess.run(cmd2, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    eval_xlsx = out_dir / xlsx_path.name

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        wb = openpyxl.load_workbook(eval_xlsx, data_only=True)
        wb_raw = openpyxl.load_workbook(xlsx_path, data_only=False)
        wb_raw.close()
        style_warnings = [w for w in caught if "default style" in str(w.message).lower()]
        if style_warnings:
            raise AssertionError(f"Stylesheet warning emitted: {style_warnings[0].message}")

    s1 = wb["Summary & Waterfall"]
    metrics: dict[str, float] = {}
    stage_subtotals: list[float] = []
    in_waterfall = False
    for row in s1.iter_rows(values_only=True):
        c0, c1, c2, c3 = row[0], row[1], (row[2] if len(row) > 2 else None), (row[3] if len(row) > 3 else None)
        if c0 == "Direct Cost to Asker (Excl. Asker OH&P & Recoverable Tax)":
            metrics["net_rate"] = float(c1)
        elif c0 == "Recoverable Tax (VAT)":
            metrics["rec_tax"] = float(c1)
        elif c0 == "Cash Outlay Incl. Recoverable Tax (Footnote)":
            metrics["gross_rate"] = float(c1)
        elif c0 == "Upstream Actor Margins Embedded in Direct Cost":
            metrics["margins"] = float(c1)
        elif c0 == "Confidence Band — Low Rate":
            metrics["low_rate"] = float(c1)
        elif c0 == "Confidence Band — High Rate":
            metrics["high_rate"] = float(c1)
        elif c0 == "Stage #" and c1 == "Stage":
            in_waterfall = True
            continue
        elif in_waterfall:
            if c1 == "DIRECT COST TO ASKER":
                metrics["waterfall_total"] = float(c3)
                in_waterfall = False
            elif isinstance(c0, (int, float)):
                stage_subtotals.append(float(c3))
    wb.close()
    metrics["stage_subtotals"] = stage_subtotals  # type: ignore[assignment]
    return metrics


def _eval_html_via_nodejs(html_path: Path) -> dict[str, object]:
    """Extract embedded JS runtime from generated .html and execute it in real Node.js V8."""
    html_txt = html_path.read_text(encoding="utf-8")
    m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_txt, flags=re.DOTALL)
    if not m:
        raise AssertionError("Missing <script id='costanatomy-runtime'> in generated HTML.")
    js_code = m.group(1)

    harness = (
        js_code
        + """
const baseline = computeGraphState(BASE_DATA);
const renderedNames = BASE_DATA.stages.flatMap(st => [
  escHtml(st.name),
  escHtml(st.actor),
  ...st.components.map(c => escHtml(c.name))
]);
const mutated = JSON.parse(JSON.stringify(BASE_DATA));
if (mutated.stages.length > 0 && mutated.stages[0].components.length > 0) {
  mutated.stages[0].components[0].unit_cost_native *= 2.0;
}
const afterEdit = computeGraphState(mutated);
console.log(JSON.stringify({ baseline, renderedNames, afterEdit }));
"""
    )
    proc = subprocess.run(
        ["node", "-"],
        input=harness,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=15,
    )
    return json.loads(proc.stdout)


class ExtremeAccuracyAndDefectEvals(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus_files = build_corpus()
        cls.egypt_files, _ = build_egypt_hard_corpus()
        cls.all_graphs = [
            REPO_ROOT / "examples" / "curtain_wall_egypt.json",
            REPO_ROOT / "examples" / "sah_5209_single_8m_egypt.json",
            REPO_ROOT / "examples" / "plain_concrete_abouzabal_egypt.json",
            *cls.corpus_files,
            *cls.egypt_files,
        ]

    def test_suite_a_closed_form_math_proofs_and_tax_discount_normalization(self) -> None:
        # 1. Extreme 4-stage compounding marble scrap
        marble = json.loads((REPO_ROOT / "benchmarks/corpus/02_uae_bookmatched_marble_cascading_scrap.json").read_text())
        res_comp = analyze_cost_graph(marble, include_sensitivity=False)
        mult_comp = res_comp["stages"][0]["components"][0]["loss_multiplier"]
        expected_mult = float(Decimal("1") / (Decimal("0.75") * Decimal("0.72") * Decimal("0.96") * Decimal("0.95")))
        self.assertAlmostEqual(mult_comp, expected_mult, places=9)

        # 2. Elsewedy list price normalization: 1,070.46 * (1 - 0.02) / 1.14 * (1 / 0.96) = 958.5621... -> 958.56
        eg06 = load_and_analyze(REPO_ROOT / "benchmarks/egypt_hard_corpus/EG06_elsewedy_cu_cable_4x25_list_discount_150m.json", include_sensitivity=False)
        cab = eg06["stages"][0]["components"][0]
        expected_uc = float(Decimal("1070.46") * Decimal("0.98") / Decimal("1.14"))
        self.assertAlmostEqual(cab["unit_cost_native"], expected_uc, places=6)
        self.assertEqual(cab["cost_target"], 958.56)

        # 3. 50,000 m3 lump-sum precision (2,500,000 / 50,000 = exact 50.00)
        earth = load_and_analyze(REPO_ROOT / "benchmarks/corpus/07_infra_rock_excavation_50k_m3_earthworks.json", include_sensitivity=False)
        self.assertEqual(earth["stages"][0]["components"][0]["cost_target"], 50.00)

        # 4. Topological permutation invariance across 20 random shuffles
        dag_base = json.loads((REPO_ROOT / "benchmarks/corpus/08_shuffled_diamond_dag_special_chars.json").read_text())
        ref_res = analyze_cost_graph(dag_base, include_sensitivity=False)
        rng = random.Random(20261221)
        for _ in range(20):
            perm = copy.deepcopy(dag_base)
            rng.shuffle(perm["stages"])
            p_res = analyze_cost_graph(perm, include_sensitivity=False)
            self.assertEqual(p_res["summary"]["net_unit_rate_ex_recoverable_tax"], ref_res["summary"]["net_unit_rate_ex_recoverable_tax"])

    def test_suite_b_triple_surface_exact_penny_parity_all_21_graphs(self) -> None:
        """Prove 0.00 penny discrepancy across Python Engine, LibreOffice Calc (.xlsx), and Node.js V8 (.html) on ALL 21 graphs."""
        self.assertEqual(len(self.all_graphs), 21)
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            for idx, g_path in enumerate(self.all_graphs):
                raw_data = json.loads(g_path.read_text(encoding="utf-8"))
                py_res = analyze_cost_graph(raw_data, include_sensitivity=True)
                py_sum = py_res["summary"]

                xlsx_p = export_to_xlsx(py_res, tmp / f"g_{idx}.xlsx")
                html_p = export_to_html(py_res, tmp / f"g_{idx}.html")

                lo_metrics = _eval_xlsx_via_libreoffice(xlsx_p, tmp / f"lo_{idx}")
                self.assertAlmostEqual(
                    lo_metrics["net_rate"], py_sum["net_unit_rate_ex_recoverable_tax"], places=2,
                    msg=f"LibreOffice Net Direct Cost mismatch on {g_path.name}",
                )
                self.assertAlmostEqual(lo_metrics["waterfall_total"], py_sum["net_unit_rate_ex_recoverable_tax"], places=2)
                self.assertAlmostEqual(lo_metrics["rec_tax"], py_sum["recoverable_tax_per_unit"], places=2)
                self.assertAlmostEqual(lo_metrics["gross_rate"], py_sum["gross_unit_rate_incl_tax"], places=2)
                self.assertAlmostEqual(lo_metrics["margins"], py_sum["total_actor_margins_per_unit"], places=2)

                py_stage_subs = [s["stage_net_addition"] for s in py_res["stages"]]
                for s_lo, s_py in zip(lo_metrics["stage_subtotals"], py_stage_subs):
                    self.assertAlmostEqual(s_lo, s_py, places=2, msg=f"Stage subtotal drift on {g_path.name}")

                js_out = _eval_html_via_nodejs(html_p)
                js_base = js_out["baseline"]
                self.assertAlmostEqual(js_base["runningNet"], py_sum["net_unit_rate_ex_recoverable_tax"], places=2)
                self.assertAlmostEqual(js_base["totalRecTax"], py_sum["recoverable_tax_per_unit"], places=2)
                self.assertAlmostEqual(js_base["grossRate"], py_sum["gross_unit_rate_incl_tax"], places=2)

                sorted_first_stage_id = py_res["stages"][0]["id"]
                mut_py_input = copy.deepcopy(raw_data)
                for st_in in mut_py_input["stages"]:
                    if st_in["id"] == sorted_first_stage_id and st_in.get("components"):
                        st_in["components"][0]["unit_cost"] = float(st_in["components"][0]["unit_cost"]) * 2.0
                        break
                py_mut_res = analyze_cost_graph(mut_py_input, include_sensitivity=False)
                self.assertAlmostEqual(
                    js_out["afterEdit"]["runningNet"],
                    py_mut_res["summary"]["net_unit_rate_ex_recoverable_tax"],
                    places=2,
                    msg=f"Node.js live-edit recalculation mismatch on {g_path.name}",
                )

    def test_suite_c_adversarial_security_fuzzing_and_boundaries(self) -> None:
        """40+ adversarial inputs testing NaN/Inf, string-boolean traps, discounts, VAT, cycles, XSS, XML control chars, and Asker margin leaks."""
        valid_min = {
            "project": {"item_name": "Valid", "asker_role": "Main Contractor", "item_unit": "m2", "analysis_quantity": 10, "target_currency": "EGP"},
            "fx_rates": {"EUR": 56.0},
            "stages": [
                {"id": "s1", "name": "S1", "actor": "Supplier", "components": [{"id": "c1", "name": "C1", "quantity_per_unit": 1, "unit_cost": 100, "currency": "EGP"}]}
            ],
        }

        def expect_reject(mutator) -> None:
            g = copy.deepcopy(valid_min)
            mutator(g)
            with self.assertRaises(ValidationError):
                analyze_cost_graph(g, include_sensitivity=False)

        for bad in ["NaN", "Infinity", "-Infinity", "nan", "inf", True, False, "abc"]:
            expect_reject(lambda g, b=bad: g["project"].__setitem__("analysis_quantity", b))
            expect_reject(lambda g, b=bad: g["stages"][0]["components"][0].__setitem__("unit_cost", b))
            expect_reject(lambda g, b=bad: g["fx_rates"].__setitem__("EUR", b) or g["stages"][0]["components"][0].__setitem__("currency", "EUR"))

        # New v0.0.1 field boundary attacks (string 'false' boolean coercion trap, out-of-range discounts/tax/conversion/category/market-envelope)
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("tax_recoverable", "false"))
        expect_reject(lambda g: g["stages"][0].__setitem__("tax", {"pct": 0.14, "recoverable": "false"}))
        expect_reject(lambda g: g["project"].__setitem__("allow_asker_margin", "true"))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("commercial_discount_pct", 1.0))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("commercial_discount_pct", -0.05))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("includes_tax_pct", -0.14))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("includes_tax_pct", 2.5))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("conversion_multiplier", 0))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("conversion_multiplier", -1.33))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("category", "magic_bucket"))
        expect_reject(lambda g: g["project"].__setitem__("optional_market_reference_range", {"low": 500, "high": 400}))
        expect_reject(lambda g: g["project"].__setitem__("optional_market_reference_range", {"low": -10, "high": 400}))

        # Classic domain & graph topology attacks
        expect_reject(lambda g: g["project"].__setitem__("analysis_quantity", 0))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("losses_pct", [1.0]))
        expect_reject(lambda g: g["stages"][0].__setitem__("margin", {"mode": "margin", "pct": 1.0}))
        expect_reject(lambda g: g["stages"][0].__setitem__("depends_on", ["s1"]))
        expect_reject(lambda g: g["stages"][0].__setitem__("depends_on", ["ghost_stage"]))
        expect_reject(
            lambda g: g["stages"].append(
                {"id": "s2", "name": "GC OH&P", "actor": "main contractor", "components": [], "margin": {"mode": "markup", "pct": 0.10}}
            )
        )

        # XML 1.0 illegal control characters & XSS / <20mm DOM safety
        hostile = copy.deepcopy(valid_min)
        hostile["project"]["item_name"] = "Spec\x00\x07\x0b\x1f </script><script>globalThis.PWNED=1</script> <20mm"
        hostile["stages"][0]["name"] = "Stage\x0c <img src=x onerror=alert(1)> & 'quote'"
        hostile["stages"][0]["components"][0]["name"] = "Aggregate <20mm & >5mm \u2028\u2029"
        h_res = analyze_cost_graph(hostile, include_sensitivity=False)

        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            xp = export_to_xlsx(h_res, tmp / "hostile.xlsx")
            hp = export_to_html(h_res, tmp / "hostile.html")
            lo_m = _eval_xlsx_via_libreoffice(xp, tmp / "lo_hostile")
            self.assertEqual(lo_m["net_rate"], 100.00)
            js_h = _eval_html_via_nodejs(hp)
            for rendered in js_h["renderedNames"]:
                self.assertNotIn("<img", rendered)
                self.assertNotIn("<20mm", rendered)


if __name__ == "__main__":
    unittest.main(verbosity=2)
