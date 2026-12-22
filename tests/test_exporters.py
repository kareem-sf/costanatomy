"""Pure-stdlib unit tests for HTML, OOXML (.xlsx), Markdown Chat exporters, and Brand SVG assets."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

try:
    from benchmarks.run_accuracy_and_defect_evals import _eval_xlsx_via_stdlib_formulas
except ModuleNotFoundError:
    _eval_xlsx_via_stdlib_formulas = None  # type: ignore[assignment]

from costanatomy import __version__
from costanatomy.engine import analyze_cost_graph
from costanatomy.export_chat import render_chat_markdown
from costanatomy.export_html import export_to_html
from costanatomy.export_xlsx import export_to_xlsx


REPO_ROOT = Path(__file__).resolve().parent.parent
HAS_NODEJS = shutil.which("node") is not None


def _assert_valid_ooxml_zip(xlsx_path: Path) -> None:
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        if zf.testzip() is not None:
            raise AssertionError(f"Corrupt ZIP archive: {xlsx_path}")
        for member in zf.namelist():
            if member.endswith(".xml") or member.endswith(".rels"):
                ET.fromstring(zf.read(member))


class TestCostAnatomyExporters(unittest.TestCase):
    def _sample_result(self) -> dict:
        graph = {
            "project": {
                "item_name": "Curtain Wall <!--<script> & <20mm | Pipe\nLine",
                "asker_role": "Main Contractor",
                "item_unit": "m2",
                "analysis_quantity": 20,
                "target_currency": "EGP",
                "location": "Cairo, Egypt",
                "analysis_date": "2026-12-21",
                "optional_quoted_unit_price": 30000.0,
                "optional_market_reference_range": {
                    "low": 24000.0,
                    "high": 28000.0,
                    "as_of": "2026-12-21",
                    "source_url": "https://example.com/market",
                },
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "Stage 1 | Raw <20mm",
                    "actor": "Factory | Sub <img src=x onerror=alert(1)>",
                    "components": [
                        {
                            "id": "c1",
                            "name": "=CMD|' /C calc'!A0 High-Value ULP Test",
                            "quantity_per_unit": "1.001",
                            "unit": "m2",
                            "unit_cost": "25005",
                            "confidence": "verified_quote",
                            "source_url": "https://example.com/c1",
                            "as_of": "2026-12-21",
                        },
                        {
                            "id": "c2",
                            "name": "Amortized Setup",
                            "cost_basis": "lump_sum_amortized",
                            "quantity_per_unit": 1,
                            "unit": "lot",
                            "unit_cost": 2000.0,
                            "confidence": "benchmark",
                        },
                    ],
                    "tax": {"name": "Decree 418 Non-Rec Tax", "pct": 0.0504, "basis": "stage_total", "recoverable": False},
                }
            ],
        }
        return analyze_cost_graph(graph, include_sensitivity=True)

    def test_html_double_escape_ulp_rounding_non_rec_tax_and_version(self) -> None:
        res = self._sample_result()
        # 1.001 * 25005 = 25030.005 -> 25030.01 + (2000 / 20 = 100.00) = 25130.01; + 5.04% non-rec tax (1266.55) = 26396.56
        self.assertAlmostEqual(res["summary"]["net_unit_rate_ex_recoverable_tax"], 26396.56, places=2)

        with tempfile.TemporaryDirectory() as tmp_s:
            hp = export_to_html(res, Path(tmp_s) / "report.html")
            txt = hp.read_text(encoding="utf-8")

            # HTML5 script-data-double-escaped breakout neutralized
            self.assertNotIn("<!--<script>", txt)
            self.assertIn(f"CostAnatomy v{__version__}", txt)
            self.assertIn("@media print", txt)

            if HAS_NODEJS:
                m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', txt, flags=re.DOTALL)
                self.assertIsNotNone(m)
                js = m.group(1) + "\nconsole.log(JSON.stringify(computeGraphState(BASE_DATA)));\n"
                proc = subprocess.run(["node", "-"], input=js, check=True, capture_output=True, text=True, timeout=15)
                js_state = json.loads(proc.stdout)
                # Proves IEEE-754 >=16384 ULP bug (25030.005 -> 25030.01) is fixed in JS round2()
                self.assertAlmostEqual(js_state["runningNet"], res["summary"]["net_unit_rate_ex_recoverable_tax"], places=2)

    def test_xlsx_illegal_xml_chars_260_stages_sheet_names_and_formula_parity(self) -> None:
        res = self._sample_result()
        res_bad_chars = copy.deepcopy(res) if "copy" in globals() else json.loads(json.dumps(res))
        res_bad_chars["project"]["item_name"] += " \x00\x07\x1f\ufffe\uffff"

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            xp = export_to_xlsx(res_bad_chars, tmp / "bad_chars.xlsx")
            _assert_valid_ooxml_zip(xp)
            if _eval_xlsx_via_stdlib_formulas is not None:
                metrics = _eval_xlsx_via_stdlib_formulas(xp)
                self.assertAlmostEqual(metrics["net_rate"], res["summary"]["net_unit_rate_ex_recoverable_tax"], places=2)

            # Verify >= 260 stages uses chunked SUM() (never >255 args)
            many_stages = {
                "project": {"item_name": "260 Stages", "target_currency": "USD"},
                "stages": [
                    {
                        "id": f"s_{i:03d}",
                        "name": f"Stage {i}",
                        "actor": "Sub",
                        "depends_on": [f"s_{i-1:03d}"] if i > 0 else [],
                        "components": [{"id": f"c_{i}", "name": "C", "unit_cost": 10.0}],
                        "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.001},
                    }
                    for i in range(260)
                ],
            }
            res_260 = analyze_cost_graph(many_stages, include_sensitivity=False)
            xp_260 = export_to_xlsx(res_260, tmp / "s260.xlsx")
            _assert_valid_ooxml_zip(xp_260)
            with zipfile.ZipFile(xp_260, "r") as zf:
                s2_xml = zf.read("xl/worksheets/sheet2.xml").decode("utf-8")
                # Check no flat SUM(a1,a2,...,a256) with >=255 top-level arguments exists
                for m in re.finditer(r"<f>(.*?)</f>", s2_xml):
                    f_str = m.group(1)
                    # Strip nested inner SUM(...) calls to count arguments of outer SUM(...)
                    reduced = f_str
                    while True:
                        nxt = re.sub(r"SUM\([^()]*\)", "CHUNK", reduced)
                        if nxt == reduced:
                            break
                        reduced = nxt
                    self.assertLess(reduced.count(",") + 1, 255, f"Formula exceeded 255 Excel args: {f_str[:120]}")

            if _eval_xlsx_via_stdlib_formulas is not None:
                m260 = _eval_xlsx_via_stdlib_formulas(xp_260)
                self.assertAlmostEqual(m260["net_rate"], res_260["summary"]["net_unit_rate_ex_recoverable_tax"], places=2)

    def test_chat_markdown_table_pipe_newline_and_html_escaping(self) -> None:
        res = self._sample_result()
        md = render_chat_markdown(res)
        self.assertNotIn("<img src=x", md)
        self.assertNotIn("<20mm", md)
        # Every Markdown table row starting with '|' must have consistent unescaped pipe count
        in_wf = False
        expected_cols = None
        for line in md.splitlines():
            if line.startswith("| # | Stage |"):
                in_wf = True
                expected_cols = len(re.findall(r"(?<!\\)\|", line))
            elif in_wf:
                if not line.startswith("|"):
                    in_wf = False
                else:
                    cols = len(re.findall(r"(?<!\\)\|", line))
                    self.assertEqual(cols, expected_cols, f"Broken Markdown table row: {line}")

    def test_svg_brand_assets_xml_validity_titles_and_viewbox(self) -> None:
        svg_files = sorted((REPO_ROOT / "assets").glob("*.svg"))
        self.assertEqual(len(svg_files), 4)
        for svg_p in svg_files:
            root = ET.fromstring(svg_p.read_bytes())
            titles = root.findall("{*}title")
            self.assertGreaterEqual(len(titles), 1, f"Missing <title> in {svg_p.name}")
            if "lockup" in svg_p.name:
                vb = root.attrib.get("viewBox", "")
                vb_width = float(vb.split()[2])
                self.assertGreaterEqual(vb_width, 276.0, f"Lockup viewBox width {vb_width} clips fallback fonts in {svg_p.name}")


if __name__ == "__main__":
    unittest.main()
