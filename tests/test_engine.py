"""Pure-stdlib unit tests for CostAnatomy v0.0.1."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from costanatomy.engine import ValidationError, analyze_cost_graph, load_and_analyze
from costanatomy.export_chat import render_chat_markdown
from costanatomy.export_html import export_to_html
from costanatomy.export_xlsx import export_to_xlsx


REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCostAnatomyEngine(unittest.TestCase):
    def test_compounding_vs_additive_loss(self) -> None:
        base = {
            "project": {"item_name": "Test Steel", "item_unit": "t", "target_currency": "USD"},
            "stages": [
                {
                    "id": "s1",
                    "name": "Raw",
                    "actor": "Mill",
                    "components": [
                        {
                            "id": "c1",
                            "name": "Steel",
                            "quantity_per_unit": 1,
                            "unit": "t",
                            "unit_cost": 1000,
                            "currency": "USD",
                            "losses_pct": [0.10, 0.10],
                            "loss_mode": "compounding",
                            "confidence": "official_index",
                        }
                    ],
                }
            ],
        }
        res_comp = analyze_cost_graph(base, include_sensitivity=False)
        # 1 / (0.9 * 0.9) = 1.2345679... * 1000 = 1234.57
        self.assertAlmostEqual(res_comp["summary"]["net_unit_rate_ex_recoverable_tax"], 1234.57, places=2)

        base["stages"][0]["components"][0]["loss_mode"] = "additive"
        res_add = analyze_cost_graph(base, include_sensitivity=False)
        # (1 + 0.10 + 0.10) * 1000 = 1200.00
        self.assertAlmostEqual(res_add["summary"]["net_unit_rate_ex_recoverable_tax"], 1200.00, places=2)

    def test_margin_vs_markup_and_recoverable_vat(self) -> None:
        graph = {
            "project": {"item_name": "Tile", "item_unit": "m2", "target_currency": "EGP"},
            "stages": [
                {
                    "id": "s1",
                    "name": "Factory",
                    "actor": "Manufacturer",
                    "components": [
                        {
                            "id": "c1",
                            "name": "Tile",
                            "quantity_per_unit": 1,
                            "unit": "m2",
                            "unit_cost": 100,
                            "currency": "EGP",
                            "confidence": "verified_quote",
                        }
                    ],
                    "margin": {"label": "20% Margin", "mode": "margin", "basis": "stage_total", "pct": 0.20},
                    "tax": {"name": "VAT", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True},
                }
            ],
        }
        res = analyze_cost_graph(graph, include_sensitivity=False)
        # Margin of 20% on 100 => selling = 100 / 0.8 = 125.00
        self.assertAlmostEqual(res["summary"]["net_unit_rate_ex_recoverable_tax"], 125.00, places=2)
        # Recoverable VAT = 125 * 0.14 = 17.50; Gross = 142.50
        self.assertAlmostEqual(res["summary"]["recoverable_tax_per_unit"], 17.50, places=2)
        self.assertAlmostEqual(res["summary"]["gross_unit_rate_incl_tax"], 142.50, places=2)

    def test_cycle_detection_raises(self) -> None:
        cyclic = {
            "project": {"item_name": "Bad", "item_unit": "u", "target_currency": "USD"},
            "stages": [
                {"id": "a", "name": "A", "actor": "X", "depends_on": ["b"], "components": []},
                {"id": "b", "name": "B", "actor": "Y", "depends_on": ["a"], "components": []},
            ],
        }
        with self.assertRaises(ValidationError):
            analyze_cost_graph(cyclic, include_sensitivity=False)

    def test_curtain_wall_example_end_to_end_and_exports(self) -> None:
        example_path = REPO_ROOT / "examples" / "curtain_wall_egypt.json"
        res = load_and_analyze(example_path, include_sensitivity=True)

        self.assertGreater(res["summary"]["net_unit_rate_ex_recoverable_tax"], 15000)
        self.assertGreater(res["summary"]["recoverable_tax_per_unit"], 2000)
        self.assertIsNotNone(res["quote_check"])
        self.assertTrue(len(res["sensitivity"]) >= 3)

        md = render_chat_markdown(res)
        self.assertIn("CostAnatomy", md)
        self.assertIn("End-to-End Supply-Chain Waterfall (Upstream to Asker)", md)

        with tempfile.TemporaryDirectory() as tmp:
            xlsx_path = export_to_xlsx(res, Path(tmp) / "out.xlsx")
            html_path = export_to_html(res, Path(tmp) / "out.html")

            # Verify valid ZIP/OOXML structure and live formulas
            self.assertTrue(xlsx_path.exists())
            with zipfile.ZipFile(xlsx_path, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("xl/workbook.xml", names)
                self.assertIn("xl/worksheets/sheet1.xml", names)
                self.assertIn("xl/worksheets/sheet2.xml", names)
                self.assertIn("xl/worksheets/sheet3.xml", names)
                sheet2_xml = zf.read("xl/worksheets/sheet2.xml").decode("utf-8")
                self.assertIn("<f>ROUND(", sheet2_xml)
                self.assertIn("<f>SUM(", sheet2_xml)

            self.assertTrue(html_path.exists())
            html_txt = html_path.read_text(encoding="utf-8")
            self.assertIn("CostAnatomy", html_txt)
            self.assertIn("recomputeAndRender", html_txt)


if __name__ == "__main__":
    unittest.main()
