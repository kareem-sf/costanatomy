"""Pure-stdlib unit tests for HTML, OOXML (.xlsx), Markdown Chat exporters, and Brand SVG assets."""

from __future__ import annotations

import base64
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
    from benchmarks.run_accuracy_and_defect_evals import (
        _eval_xlsx_via_stdlib_formulas,
        _read_xlsx_workbook_stdlib,
    )
except ModuleNotFoundError:
    _eval_xlsx_via_stdlib_formulas = None  # type: ignore[assignment]
    _read_xlsx_workbook_stdlib = None  # type: ignore[assignment]

from costanatomy import __version__
from costanatomy.engine import analyze_cost_graph, load_and_analyze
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
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        wb_tags = [child.tag.split("}")[-1] for child in wb_root]
        if "sheets" not in wb_tags or "calcPr" not in wb_tags:
            raise AssertionError(f"Missing required workbook elements: {wb_tags}")
        if wb_tags.index("sheets") > wb_tags.index("calcPr"):
            raise AssertionError(f"ECMA-376 violation: <sheets> must precede <calcPr>, got {wb_tags}")
        for member in zf.namelist():
            if member.startswith("xl/worksheets/sheet") and member.endswith(".xml"):
                sh_root = ET.fromstring(zf.read(member))
                sh_tags = [child.tag.split("}")[-1] for child in sh_root]
                expected_order = [
                    "sheetPr",
                    "dimension",
                    "sheetViews",
                    "sheetFormatPr",
                    "cols",
                    "sheetData",
                    "mergeCells",
                    "pageMargins",
                    "pageSetup",
                    "headerFooter",
                    "drawing",
                ]
                filtered = [t for t in expected_order if t in sh_tags]
                if sh_tags != filtered:
                    raise AssertionError(f"ECMA-376 worksheet tag order violation in {member}: {sh_tags}")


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
        self.assertNotIn("\u2014", md)
        self.assertIn("### 1. Approved Primary Inputs", md)
        self.assertIn("### 2. Step-by-Step Calculation Equations", md)
        self.assertIn("### 3. Final Direct Cost Summary", md)

    def test_buildup_rtl_ltr_cached_xlsx_values_live_scenarios_and_zero_em_dash(self) -> None:
        rtl_graph = {
            "project": {
                "item_name": "خرسانة عادية OPC سمك 10 سم",
                "asker_role": "Main Contractor",
                "item_unit": "m2",
                "engineering_unit": "m3",
                "engineering_to_boq_factor": 0.10,
                "analysis_quantity": 1000.0,
                "target_currency": "EGP",
                "location": "العاصمة الإدارية",
                "analysis_date": "2026-12-23",
                "optional_market_reference_range": {
                    "low": 200.0,
                    "high": 300.0,
                    "as_of": "2026-12-23",
                    "source_url": "https://qsmind.app/ar/prices/egypt",
                },
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "المواد والتنفيذ",
                    "actor": "مقاول باطن",
                    "components": [
                        {
                            "id": "cement",
                            "name": "أسمنت بورتلاندي",
                            "category": "material",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 0.25,
                            "unit": "طن",
                            "market_quotes": [3200.0, 3500.0, 3800.0],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "site_delivered",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "shutter",
                            "name": "خشب حواف",
                            "category": "consumable",
                            "basis_unit": "engineering",
                            "unit": "m3",
                            "market_quotes": [18000.0, 20000.0],
                            "buildup": {"type": "reuses", "material_qty_per_use": 0.04, "reuses_count": 8, "output_unit": "m3"},
                            "price_tax_basis": "ex_vat",
                            "tax_recoverable": False,
                            "delivery_basis": "site_delivered",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "crew",
                            "name": "طاقم الصب",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "tax_recoverable": False,
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "crew_productivity",
                                "output_unit": "m3",
                                "daily_output": 25.0,
                                "crew": [
                                    {"role": "نجار", "count": 1, "market_quotes": [600.0, 800.0]},
                                    {"role": "عامل", "count": 4, "market_quotes": [400.0, 500.0]},
                                ],
                            },
                        },
                    ],
                    "margin": {"mode": "markup", "basis": "stage_total", "pct": 0.10, "confidence": "benchmark"},
                    "tax": {"name": "VAT 14%", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True},
                }
            ],
        }
        res_rtl = analyze_cost_graph(rtl_graph, include_sensitivity=True)
        chat_rtl = render_chat_markdown(res_rtl)
        self.assertNotIn("\u2014", chat_rtl)
        self.assertIn("الخطوة 1", chat_rtl)
        self.assertIn("المتوسط المعتمد", chat_rtl)

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            xp_rtl = export_to_xlsx(res_rtl, tmp / "rtl.xlsx")
            hp_rtl = export_to_html(res_rtl, tmp / "rtl.html")
            _assert_valid_ooxml_zip(xp_rtl)

            # Check RTL sheetView, Arabic sheet names, zero em-dashes, and cached <v> inside every <f> cell
            with zipfile.ZipFile(xp_rtl, "r") as zf:
                wb_xml = zf.read("xl/workbook.xml").decode("utf-8")
                self.assertIn("بطاقة بناء السعر", wb_xml)
                self.assertIn("سجل استقصاء السوق", wb_xml)
                for member in zf.namelist():
                    if member.endswith(".xml"):
                        xml_txt = zf.read(member).decode("utf-8")
                        self.assertNotIn("\u2014", xml_txt)
                    if member.startswith("xl/worksheets/sheet"):
                        ws_root = ET.fromstring(zf.read(member))
                        sv = ws_root.find(".//{*}sheetView")
                        self.assertIsNotNone(sv)
                        self.assertEqual(sv.attrib.get("rightToLeft"), "1")
                        for c_el in ws_root.findall(".//{*}c"):
                            if c_el.find("{*}f") is not None:
                                v_el = c_el.find("{*}v")
                                self.assertIsNotNone(v_el, f"Missing cached <v> on formula cell {c_el.attrib.get('r')}")
                                self.assertIsNotNone(v_el.text)

            if _eval_xlsx_via_stdlib_formulas is not None:
                m_rtl = _eval_xlsx_via_stdlib_formulas(xp_rtl)
                self.assertAlmostEqual(m_rtl["net_rate"], res_rtl["summary"]["net_unit_rate_ex_recoverable_tax"], places=2)

            html_rtl = hp_rtl.read_text(encoding="utf-8")
            self.assertIn('lang="ar" dir="rtl"', html_rtl)
            self.assertNotIn("\u2014", html_rtl)
            self.assertNotIn("&mdash;", html_rtl)

            if HAS_NODEJS:
                m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_rtl, flags=re.DOTALL)
                self.assertIsNotNone(m)
                js = (
                    m.group(1)
                    + "\nconst base = computeGraphState(state).runningNet;"
                    + "\napplyRangeScenario('low'); const lo = computeGraphState(state).runningNet;"
                    + "\napplyRangeScenario('high'); const hi = computeGraphState(state).runningNet;"
                    + "\napplyRangeScenario('mean'); const mn = computeGraphState(state).runningNet;"
                    + "\nconsole.log(JSON.stringify({ base, lo, mn, hi }));\n"
                )
                proc = subprocess.run(["node", "-"], input=js, check=True, capture_output=True, text=True, timeout=15)
                sc = json.loads(proc.stdout)
                self.assertAlmostEqual(sc["base"], res_rtl["summary"]["net_unit_rate_ex_recoverable_tax"], places=2)
                self.assertAlmostEqual(sc["mn"], sc["base"], places=2)
                self.assertLess(sc["lo"], sc["mn"])
                self.assertGreater(sc["hi"], sc["mn"])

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

    def test_bidi_visual_equation_isolation_across_chat_html_and_xlsx(self) -> None:
        from costanatomy._buildup import RLM, contains_arabic, wrap_ltr_math, wrap_rtl_math

        with self.assertRaises(ValueError):
            wrap_ltr_math("0.25 طن × 3,200.00 = 800.00")
        with self.assertRaises(ValueError):
            wrap_rtl_math("0.25 طن × 3,200.00 = 800.00")

        bidi_graph = {
            "project": {
                "item_name": "خرسانة عادية سمك 10 سم (42.5/م3)",
                "asker_role": "المقاول الرئيسي",
                "item_unit": "م2",
                "engineering_unit": "م3",
                "engineering_to_boq_factor": 0.10,
                "analysis_quantity": 1000.0,
                "target_currency": "EGP",
                "location": "العاصمة الإدارية",
                "analysis_date": "2026-12-23",
                "specification_summary": "إجهاد 200 كجم/سم2، ومحتوى 250 كجم أسمنت 42.5/م3",
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "الخامات والمعدات",
                    "actor": "محطة الخلط",
                    "components": [
                        {
                            "id": "cement",
                            "name": "أسمنت سائب 42.5/م3",
                            "category": "material",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 0.25,
                            "unit": "طن",
                            "market_quotes": [3200.0, 3300.0, 3400.0],
                            "losses_pct": [0.03],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "site_delivered",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "haul",
                            "name": "نقل بالقلاب",
                            "category": "logistics",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "tax_recoverable": False,
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "equipment_productivity",
                                "equipment_count": 1,
                                "market_quotes": [2300.0, 2500.0, 2700.0],
                                "daily_fuel_liters": 100.0,
                                "fuel_price_per_liter": 22.5,
                                "daily_output": 20.0,
                                "output_unit": "م3",
                            },
                        },
                        {
                            "id": "timber",
                            "name": "خشب حواف موسكي",
                            "category": "consumable",
                            "basis_unit": "engineering",
                            "unit": "م3",
                            "market_quotes": [16000.0, 17000.0],
                            "losses_pct": [0.05],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "site_delivered",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "reuses",
                                "material_qty_per_use": 0.024,
                                "reuses_count": 12.0,
                                "output_unit": "م3",
                            },
                        },
                    ],
                },
                {
                    "id": "s2",
                    "name": "المصنعيات",
                    "actor": "مقاول باطن",
                    "depends_on": ["s1"],
                    "components": [
                        {
                            "id": "crew",
                            "name": "طاقم الصب والتسوية",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "tax_recoverable": False,
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "crew_productivity",
                                "output_unit": "م3",
                                "daily_output": 50.0,
                                "crew": [
                                    {"role": "فورمجي", "count": 2, "market_quotes": [550.0, 650.0]},
                                    {"role": "عامل", "count": 6, "market_quotes": [250.0, 350.0]},
                                ],
                            },
                        }
                    ],
                    "margin": {"mode": "markup", "basis": "stage_total", "pct": 0.12, "confidence": "benchmark"},
                    "tax": {"name": "VAT 14%", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True},
                },
            ],
        }

        res = analyze_cost_graph(bidi_graph, include_sensitivity=True)
        pure_math_re = re.compile(r"^[0-9.,+\-×÷=%()\[\] ]+$")

        for stp in res["calculation_steps"]:
            formula = stp["formula"]
            self.assertFalse(contains_arabic(formula), f"Arabic found inside pure formula: {formula!r}")
            self.assertRegex(formula, pure_math_re, f"Non-math token inside pure formula: {formula!r}")
            self.assertIn("لكل", stp["unit_ar"] if stp["kind"] != "project_total" else "لكل")
            self.assertTrue(stp["equation_ar"].startswith(RLM))

        md = render_chat_markdown(res)
        self.assertIn("200 كجم/سم²،", md)
        self.assertNotIn("بالـ ", md)
        code_spans = re.findall(r"`([^`]+)`", md)
        self.assertGreaterEqual(len(code_spans), len(res["calculation_steps"]))
        for span in code_spans:
            self.assertTrue(span.startswith(RLM) and span.endswith(RLM), f"Missing RLM guard on RTL code span: {span!r}")
            self.assertNotIn("\u200e", span, f"Unexpected LRM inside RTL equation code span: {span!r}")
            self.assertIn(f"{RLM}={RLM}", span)
            inner = span.replace(RLM, "")
            self.assertFalse(contains_arabic(inner), f"Arabic leaked inside Markdown code span: {span!r}")
            self.assertRegex(inner, pure_math_re, f"Letters leaked inside Markdown code span: {span!r}")

        for forbidden in ("EGP/م", "42.5/م", "م3/day", "م3/d", "\u2014"):
            self.assertNotIn(forbidden, md)

        # Pure English LTR check: formulas must stay un-guarded LTR with unit on the right
        en_graph = {
            "project": {
                "item_name": "Plain Blinding Concrete 10 cm",
                "asker_role": "Main Contractor",
                "item_unit": "m2",
                "engineering_unit": "m3",
                "engineering_to_boq_factor": 0.10,
                "analysis_quantity": 1000.0,
                "target_currency": "EGP",
                "location": "New Cairo",
                "analysis_date": "2026-12-23",
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "Ready Mix Supply",
                    "actor": "RMC Plant",
                    "components": [
                        {
                            "id": "rmc",
                            "name": "Ready Mix Concrete C20",
                            "category": "material",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 1.0,
                            "unit": "m3",
                            "market_quotes": [2400.0, 2600.0],
                            "losses_pct": [0.05],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "site_delivered",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/en/prices/egypt",
                            "as_of": "2026-12-23",
                        }
                    ],
                    "tax": {"name": "VAT 14%", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True},
                }
            ],
        }
        en_res = analyze_cost_graph(en_graph, include_sensitivity=False)
        self.assertFalse(en_res["project"]["is_rtl"])
        en_md = render_chat_markdown(en_res)
        for span in re.findall(r"`([^`]+)`", en_md):
            self.assertNotIn(RLM, span)
            self.assertRegex(span, pure_math_re)

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            xp = export_to_xlsx(res, tmp / "bidi.xlsx")
            hp = export_to_html(res, tmp / "bidi.html")
            with zipfile.ZipFile(xp, "r") as zf:
                for member in zf.namelist():
                    if member.startswith("xl/worksheets/sheet"):
                        s_xml = zf.read(member).decode("utf-8")
                        for forbidden in ("EGP/م", "42.5/م", "م3/day", "م³/day", "\u2014"):
                            self.assertNotIn(forbidden, s_xml)

            html_txt = hp.read_text(encoding="utf-8")
            self.assertIn('html[dir="rtl"] code.step-formula', html_txt)
            self.assertIn("wrapRtlMath(stp.formula)", html_txt)
            if HAS_NODEJS:
                m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_txt, flags=re.DOTALL)
                self.assertIsNotNone(m)
                js = (
                    m.group(1)
                    + "\nconsole.log(JSON.stringify({steps: computeGraphState(state).liveSteps, "
                    + "spec: sanitizeRtlText(state.project.specification_summary), "
                    + "rtlSample: wrapRtlMath('0.25 × 1.0309 = 0.26')}));\n"
                )
                proc = subprocess.run(["node", "-"], input=js, check=True, capture_output=True, text=True, timeout=15)
                payload = json.loads(proc.stdout)
                self.assertIn("200 كجم/سم²،", payload["spec"])
                self.assertTrue(payload["rtlSample"].startswith(RLM) and payload["rtlSample"].endswith(RLM))
                live_steps = payload["steps"]
                self.assertEqual(len(live_steps), len(res["calculation_steps"]))
                for ls in live_steps:
                    self.assertFalse(contains_arabic(ls["formula"]), f"Arabic in JS live formula: {ls['formula']!r}")
                    self.assertRegex(ls["formula"], pure_math_re, f"Letters in JS live formula: {ls['formula']!r}")

    def test_six_pillar_triple_surface_parity_and_zeroing_allowances(self) -> None:
        from costanatomy._buildup import RLM, contains_arabic

        g_six = {
            "project": {
                "item_name": "خرسانة عادية لزوم النظافة سمك 10 سم",
                "asker_role": "Main Contractor",
                "item_unit": "م2",
                "engineering_unit": "م3",
                "engineering_to_boq_factor": 0.10,
                "analysis_quantity": 1000.0,
                "target_currency": "EGP",
                "location": "العاصمة الإدارية الجديدة",
                "analysis_date": "2026-12-23",
                "strict_primary_buildup": True,
                "enforce_six_pillars": True,
                "optional_market_reference_range": {
                    "low": 100.0,
                    "high": 500.0,
                    "as_of": "2026-12-23",
                    "source_url": "https://qsmind.app/ar/prices/egypt",
                },
            },
            "stages": [
                {
                    "id": "s1_supply",
                    "name": "توريد الخامات والإكسسوارات والمعدات",
                    "actor": "موردون ومعدات",
                    "components": [
                        {
                            "id": "cem",
                            "pillar": 1,
                            "name": "أسمنت بورتلاندي عادي تسليم أرض المصنع",
                            "category": "material",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 0.25,
                            "unit": "طن",
                            "market_quotes": [3245.61, 3552.63],
                            "loss_breakdown": [{"reason": "فقد صومعة وخلط", "pct": 0.02}],
                            "loss_mode": "additive",
                            "price_tax_basis": "ex_vat",
                            "tax_recoverable": True,
                            "delivery_basis": "ex_factory",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt/cement",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "cem_silo",
                            "pillar": 1,
                            "name": "نولون نقل وتعتيق الأسمنت السائب بشاحنة سيلو",
                            "category": "logistics",
                            "basis_unit": "engineering",
                            "unit": "نقلة",
                            "price_tax_basis": "ex_vat",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "freight_trip",
                                "material_qty_per_output": 0.255,
                                "payload_capacity": 40.0,
                                "payload_unit": "طن",
                                "market_quotes": [8500.0, 9500.0],
                                "unloading_cost_per_trip": 500.0,
                                "unloading_source_url": "https://qsmind.app/ar/prices/egypt",
                                "output_unit": "م3",
                            },
                        },
                        {
                            "id": "fixings",
                            "pillar": 2,
                            "name": "مسمار خشابي وشنبر صاج وشريط لحام مشمع",
                            "category": "consumable",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 0.45,
                            "unit": "كجم",
                            "market_quotes": [52.63, 61.40],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "site_delivered",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "timber",
                            "pillar": 3,
                            "name": "خشب موسكي لجناب الفرشة",
                            "category": "consumable",
                            "basis_unit": "engineering",
                            "unit": "م3",
                            "market_quotes": [21000.0, 22400.0],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "site_delivered",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "reuses",
                                "material_qty_per_use": 0.032,
                                "reuses_count": 8.0,
                                "output_unit": "م3",
                            },
                        },
                        {
                            "id": "plant_curing",
                            "pillar": 3,
                            "name": "هزاز ميكانيكي ومضخة معالجة",
                            "category": "equipment",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "equipment_productivity",
                                "equipment_count": 2,
                                "market_quotes": [250.0, 350.0],
                                "daily_fuel_liters": 6.0,
                                "fuel_price_per_liter": 15.0,
                                "daily_output": 30.0,
                                "output_unit": "م3",
                            },
                        },
                        {
                            "id": "lab_qc",
                            "pillar": 3,
                            "name": "اختبار تكسير مكعبات خرسانة بالمعمل المعتمد",
                            "category": "other",
                            "cost_basis": "lump_sum_amortized",
                            "quantity": 2.0,
                            "unit": "اختبار",
                            "market_quotes": [600.0, 800.0],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "site_delivered",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        },
                    ],
                },
                {
                    "id": "s2_sub",
                    "name": "تنفيذ مقاول الباطن",
                    "actor": "مقاول باطن مصنعيات خرسانة",
                    "depends_on": ["s1_supply"],
                    "components": [
                        {
                            "id": "crew",
                            "pillar": 4,
                            "name": "طاقم نجارة وصب وتسوية الخرسانة",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt/labour",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "crew_productivity",
                                "output_unit": "م3",
                                "daily_output": 30.0,
                                "site_hours": {
                                    "paid_shift_hours": 8.0,
                                    "net_productive_hours": 6.5,
                                    "loss_reason": "تفتيش البوابات وانتظار الصب",
                                },
                                "crew": [
                                    {"role": "نجار مسلح", "count": 1, "market_quotes": [650.0, 750.0], "source_url": "https://qsmind.app/ar/prices/egypt/site-workmanship", "as_of": "2026-12-23"},
                                    {"role": "فورمجي", "count": 2, "market_quotes": [600.0, 700.0], "source_url": "https://qsmind.app/ar/prices/egypt/site-workmanship", "as_of": "2026-12-23"},
                                    {"role": "عامل عادي", "count": 5, "market_quotes": [400.0, 500.0], "source_url": "https://qsmind.app/ar/prices/egypt/site-workmanship", "as_of": "2026-12-23"},
                                ],
                            },
                        },
                        {
                            "id": "housing",
                            "pillar": 4,
                            "name": "سكن عمال مشترك بمدينة بدر شاملاً المرافق",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "unit": "شهر",
                            "price_tax_basis": "ex_vat",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "worker_allowance",
                                "allowance_kind": "housing",
                                "period_unit": "شهر",
                                "market_quotes": [5000.0, 8000.0],
                                "extra_period_cost": 900.0,
                                "extra_source_url": "https://qsmind.app/ar/prices/egypt",
                                "workers_shared": 8.0,
                                "days_per_period": 26.0,
                                "crew_headcount": 8.0,
                                "daily_output": 30.0,
                                "site_factor": 8.0 / 6.5,
                                "output_unit": "م3",
                            },
                        },
                        {
                            "id": "night_ot",
                            "pillar": 5,
                            "name": "بدل سهرة صب مسائي ووجبة سهرة",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "unit": "وردية",
                            "price_tax_basis": "ex_vat",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt/site-workmanship",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "overtime_shift",
                                "crew_daily_wage_quotes": [3850.0, 4650.0],
                                "standard_shift_hours": 8.0,
                                "overtime_hours": 2.5,
                                "overtime_multiplier": 1.5,
                                "crew_headcount": 8.0,
                                "evening_meal_per_worker": 75.0,
                                "meal_source_url": "https://qsmind.app/ar/prices/egypt",
                                "occurrence_share": 0.35,
                                "daily_output": 30.0,
                                "output_unit": "م3",
                            },
                        },
                    ],
                    "percentage_adders": [
                        {
                            "id": "soc_ins",
                            "pillar": 6,
                            "name": "تأمينات المقاولات الاجتماعية",
                            "basis": "stage_direct",
                            "pct": 0.11,
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        }
                    ],
                    "margin": {
                        "pillar": 6,
                        "mode": "markup",
                        "basis": "stage_total",
                        "pct": 0.10,
                        "confidence": "benchmark",
                        "source_url": "https://qsmind.app/ar/prices/egypt",
                        "as_of": "2026-12-23",
                    },
                    "tax": {"name": "VAT 14%", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True, "confidence": "official_index"},
                },
            ],
        }

        res = analyze_cost_graph(g_six, include_sensitivity=True)
        self.assertEqual(res["diagnostics"], [])
        self.assertTrue(res["verification_gate"]["strict_all_passed"])

        pure_math_re = re.compile(r"^[0-9.,+\-×÷=%()\[\] ]+$")
        md = render_chat_markdown(res)
        self.assertNotIn("\u2014", md)
        for p_idx in range(1, 7):
            self.assertIn(f"المحور ", md)
        for span in re.findall(r"`([^`]+)`", md):
            self.assertTrue(span.startswith(RLM) and span.endswith(RLM))
            inner = span.replace(RLM, "")
            self.assertFalse(contains_arabic(inner))
            self.assertRegex(inner, pure_math_re)

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            xp = export_to_xlsx(res, tmp / "six_pillars.xlsx")
            hp = export_to_html(res, tmp / "six_pillars.html")
            _assert_valid_ooxml_zip(xp)

            if _eval_xlsx_via_stdlib_formulas is not None:
                metrics = _eval_xlsx_via_stdlib_formulas(xp)
                self.assertAlmostEqual(
                    metrics["net_rate"],
                    res["summary"]["net_unit_rate_ex_recoverable_tax"],
                    places=2,
                )

            html_txt = hp.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", html_txt)
            if HAS_NODEJS:
                m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_txt, flags=re.DOTALL)
                self.assertIsNotNone(m)
                js = (
                    m.group(1)
                    + """
const baseRes = computeGraphState(state);
applyRangeScenario('low');
const lowRes = computeGraphState(state);
applyRangeScenario('high');
const highRes = computeGraphState(state);
applyRangeScenario('mean');
const meanRes = computeGraphState(state);
// Zero out housing and night overtime
const housingComp = state.stages[1].components[1];
housingComp.buildup.period_cost_mean = 0;
housingComp.buildup.extra_period_cost = 0;
syncComponentFromBuildup(housingComp, state.project);
const otComp = state.stages[1].components[2];
otComp.buildup.occurrence_share = 0;
syncComponentFromBuildup(otComp, state.project);
const zeroedRes = computeGraphState(state);
console.log(JSON.stringify({
  baseNet: baseRes.runningNet,
  baseEng: baseRes.netEngRate,
  basePillars: baseRes.livePillars,
  lowNet: lowRes.runningNet,
  highNet: highRes.runningNet,
  meanNet: meanRes.runningNet,
  zeroedNet: zeroedRes.runningNet,
}));
"""
                )
                proc = subprocess.run(["node", "-"], input=js, check=True, capture_output=True, text=True, timeout=15)
                p = json.loads(proc.stdout)
                self.assertAlmostEqual(p["baseNet"], res["summary"]["net_unit_rate_ex_recoverable_tax"], places=2)
                self.assertAlmostEqual(p["baseEng"], res["summary"]["net_engineering_unit_rate"], places=2)
                self.assertAlmostEqual(p["meanNet"], res["summary"]["net_unit_rate_ex_recoverable_tax"], places=2)
                self.assertLess(p["lowNet"], p["meanNet"])
                self.assertGreater(p["highNet"], p["meanNet"])
                self.assertLess(p["zeroedNet"], p["meanNet"])
                self.assertEqual(len(p["basePillars"]), 6)
                for js_p, py_p in zip(p["basePillars"], res["pillar_summary"]):
                    self.assertAlmostEqual(js_p["amountBoq"], py_p["amount_boq"], places=2)
                    self.assertAlmostEqual(js_p["amountWork"], py_p["amount_work"], places=2)

    def test_six_pillar_excel_full_formula_parity_html_presets_and_examples(self) -> None:
        nac_path = REPO_ROOT / "examples" / "plain_concrete_nac_egypt.json"
        cw_path = REPO_ROOT / "examples" / "curtain_wall_egypt.json"
        for ex_path in (nac_path, cw_path):
            res = load_and_analyze(ex_path, include_sensitivity=True)
            self.assertEqual(res["diagnostics"], [], msg=ex_path.name)
            self.assertTrue(res["verification_gate"]["strict_all_passed"], msg=ex_path.name)

            # Chat includes Execution Method Comparison (Section 4) and intentionally omits Quantity Breakpoints
            md = render_chat_markdown(res)
            self.assertNotIn("\u2014", md)
            if res["project"].get("is_rtl"):
                self.assertIn("مقارنة أسلوب التنفيذ", md)
                self.assertNotIn("250%", md)
            else:
                self.assertIn("Execution Method Comparison", md)
                self.assertNotIn("250%", md)

            with tempfile.TemporaryDirectory() as tmp_s:
                tmp = Path(tmp_s)
                xp = export_to_xlsx(res, tmp / f"{ex_path.stem}.xlsx")
                hp = export_to_html(res, tmp / f"{ex_path.stem}.html")
                _assert_valid_ooxml_zip(xp)

                # Every single formula cell across ALL 3 sheets must evaluate to match cached <v> within 0.02
                if _read_xlsx_workbook_stdlib is not None:
                    cached_sheets = _read_xlsx_workbook_stdlib(xp, evaluate_formulas=False)
                    eval_sheets = _read_xlsx_workbook_stdlib(xp, evaluate_formulas=True)
                    self.assertEqual(list(cached_sheets.keys()), list(eval_sheets.keys()))
                    checked_numeric_cells = 0
                    for sname in cached_sheets:
                        c_rows = cached_sheets[sname]
                        e_rows = eval_sheets[sname]
                        self.assertEqual(len(c_rows), len(e_rows), msg=f"{ex_path.name} sheet {sname}")
                        for r_idx, (cr, er) in enumerate(zip(c_rows, e_rows), start=1):
                            for c_idx, (cv, ev) in enumerate(zip(cr, er), start=1):
                                if isinstance(cv, (int, float)) and isinstance(ev, (int, float)):
                                    checked_numeric_cells += 1
                                    self.assertAlmostEqual(
                                        ev,
                                        cv,
                                        delta=0.02,
                                        msg=f"{ex_path.name} {sname} R{r_idx}C{c_idx}: eval={ev} != cached={cv}",
                                    )
                    self.assertGreater(checked_numeric_cells, 40)

                html_txt = hp.read_text(encoding="utf-8")
                self.assertNotIn("\u2014", html_txt)
                self.assertIn('id="site-preset-group"', html_txt)
                self.assertIn('id="decision-panel"', html_txt)

                if HAS_NODEJS and ex_path == nac_path:
                    m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_txt, flags=re.DOTALL)
                    self.assertIsNotNone(m)
                    js = (
                        m.group(1)
                        + """
const baseRes = computeGraphState(state);
const baseBp = computeLiveBreakpoints(state, baseRes);

// Edit direct-labor social insurance % live (18.75% -> 10.0%)
state.project.direct_labor_social_insurance_pct = 0.10;
const lowInsRes = computeGraphState(state);
state.project.direct_labor_social_insurance_pct = BASE_DATA.project.direct_labor_social_insurance_pct;

// Test all 3 Site-Type Presets
applySitePreset('incity');
const incityRes = computeGraphState(state);
applySitePreset('urban');
const urbanRes = computeGraphState(state);
applySitePreset('remote');
const remoteRes = computeGraphState(state);

console.log(JSON.stringify({
  baseNet: baseRes.runningNet,
  baseEng: baseRes.netEngRate,
  baseExec: baseRes.liveExecCmp,
  lowInsExec: lowInsRes.liveExecCmp,
  baseBp,
  incityNet: incityRes.runningNet,
  urbanNet: urbanRes.runningNet,
  remoteNet: remoteRes.runningNet,
}));
"""
                    )
                    proc = subprocess.run(["node", "-"], input=js, check=True, capture_output=True, text=True, timeout=15)
                    p = json.loads(proc.stdout)
                    ec = res["execution_comparison"]
                    qbp = res["quantity_breakpoints"]
                    self.assertAlmostEqual(p["baseNet"], res["summary"]["net_unit_rate_ex_recoverable_tax"], places=2)
                    self.assertAlmostEqual(p["baseExec"]["subBoq"], ec["subcontractor_net_boq"], places=2)
                    self.assertAlmostEqual(p["baseExec"]["inhBoq"], ec["in_house_net_boq"], places=2)
                    self.assertAlmostEqual(p["baseExec"]["savBoq"], ec["savings_boq"], places=2)
                    self.assertAlmostEqual(p["baseExec"]["insBoq"], ec["in_house_social_insurance_boq"], places=2)
                    # Lower permanent social insurance lowers in-house cost and boosts savings
                    self.assertLess(p["lowInsExec"]["inhBoq"], p["baseExec"]["inhBoq"])
                    self.assertGreater(p["lowInsExec"]["savBoq"], p["baseExec"]["savBoq"])
                    # Breakpoints match Python engine to the penny
                    for js_bp, py_bp in zip(p["baseBp"], qbp["points"]):
                        self.assertAlmostEqual(js_bp["mult"], py_bp["multiplier"], places=2)
                        self.assertAlmostEqual(js_bp["netBoq"], py_bp["net_boq"], places=2)
                    # Site presets strictly step down (remote > incity > urban) and remote restores baseline
                    self.assertLess(p["incityNet"], p["baseNet"])
                    self.assertLess(p["urbanNet"], p["incityNet"])
                    self.assertAlmostEqual(p["remoteNet"], p["baseNet"], places=2)

    def test_html_injected_shared_tables_match_python_sources(self) -> None:
        from costanatomy._buildup import AR_CURRENCY_LABELS, PILLAR_DEFS, _UNIT_MAP_AR, _UNIT_MAP_EN
        from costanatomy.engine import AACE_BANDS

        res = analyze_cost_graph(
            {
                "project": {"item_name": "Shared Tables Test", "item_unit": "m2", "target_currency": "EGP"},
                "stages": [
                    {
                        "id": "s1",
                        "name": "Stage 1",
                        "actor": "Supplier",
                        "components": [
                            {"id": "c1", "name": "Mat", "category": "material", "quantity_per_unit": 1, "unit": "m2", "unit_cost": 100}
                        ],
                    }
                ],
            },
            include_sensitivity=False,
        )
        with tempfile.TemporaryDirectory() as tmp_s:
            hp = export_to_html(res, Path(tmp_s) / "shared_tables.html")
            html_txt = hp.read_text(encoding="utf-8")

        def _extract_js_const(name: str) -> dict:
            m = re.search(rf"const {name} = (\{{.*?\}});", html_txt)
            self.assertIsNotNone(m, f"Missing JS constant {name} in exported HTML")
            return json.loads(m.group(1))

        self.assertEqual(
            _extract_js_const("PILLAR_DEFS"),
            {str(pid): {"ar": pinfo["title_ar"], "en": pinfo["title_en"]} for pid, pinfo in PILLAR_DEFS.items()},
        )
        self.assertEqual(
            _extract_js_const("AACE_BANDS"),
            {
                cls_name: {
                    "label": info["label"],
                    "lowPct": int(info["low_pct"] * 100),
                    "highPct": int(info["high_pct"] * 100),
                }
                for cls_name, info in AACE_BANDS.items()
            },
        )
        self.assertEqual(_extract_js_const("AR_CURRENCIES"), AR_CURRENCY_LABELS)
        self.assertEqual(_extract_js_const("UNIT_MAP_AR"), _UNIT_MAP_AR)
        self.assertEqual(_extract_js_const("UNIT_MAP_EN"), _UNIT_MAP_EN)
        self.assertEqual(_extract_js_const("UNIT_MAP_AR").get("lump sum"), "مقطوعية")

    def test_unified_copyright_attribution_and_provenance_across_all_outputs(self) -> None:
        cw_res = load_and_analyze(REPO_ROOT / "examples" / "curtain_wall_egypt.json", include_sensitivity=False)
        nac_res = load_and_analyze(REPO_ROOT / "examples" / "plain_concrete_nac_egypt.json", include_sensitivity=False)

        # 1. JSON top-level _attribution object
        for res in (cw_res, nac_res):
            attr = res.get("_attribution")
            self.assertIsInstance(attr, dict)
            self.assertEqual(attr["tool"], "CostAnatomy")
            self.assertEqual(attr["version"], __version__)
            self.assertEqual(attr["author"], "Kareem Safwat")
            self.assertIn("© 2026 Kareem Safwat (https://kareemsafwat.com)", attr["copyright"])
            self.assertEqual(attr["website"], "https://kareemsafwat.com")
            self.assertIn("Noncommercial", attr["license"])

        # 2. Chat Markdown EN + AR headers with version and closing attribution lines
        md_en = render_chat_markdown(cw_res)
        md_ar = render_chat_markdown(nac_res)
        self.assertIn(f"## CostAnatomy v{__version__} - Rate Build-Up:", md_en)
        self.assertIn(f"Generated by CostAnatomy v{__version__}", md_en)
        self.assertIn("© 2026 Kareem Safwat", md_en)
        self.assertIn("https://kareemsafwat.com", md_en)
        self.assertIn("Free Noncommercial Edition", md_en)
        self.assertIn(f"## بطاقة بناء السعر (CostAnatomy v{__version__}):", md_ar)
        self.assertIn(f"تم الإنشاء بواسطة CostAnatomy v{__version__}", md_ar)
        self.assertIn("جميع الحقوق محفوظة © 2026 كريم صفوت", md_ar)
        self.assertIn("النسخة المجانية للاستخدام غير التجاري", md_ar)
        for md in (md_en, md_ar):
            self.assertNotIn("\u2014", md)

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            for tag, res, is_rtl in (("en", cw_res, False), ("ar", nac_res, True)):
                xp = export_to_xlsx(res, tmp / f"{tag}.xlsx")
                hp = export_to_html(res, tmp / f"{tag}.html")
                _assert_valid_ooxml_zip(xp)

                # 3. Excel docProps (core, app, custom), veryHidden _CostAnatomy_Audit, footers & bottom row
                with zipfile.ZipFile(xp, "r") as zf:
                    names = set(zf.namelist())
                    for req in ("docProps/core.xml", "docProps/app.xml", "docProps/custom.xml"):
                        self.assertIn(req, names)

                    core_xml = zf.read("docProps/core.xml").decode("utf-8")
                    self.assertIn("<dc:creator>Kareem Safwat (CostAnatomy)</dc:creator>", core_xml)
                    self.assertIn(f"<cp:lastModifiedBy>CostAnatomy v{__version__}</cp:lastModifiedBy>", core_xml)
                    self.assertIn("<dc:subject>CostAnatomy Rate Build-Up</dc:subject>", core_xml)
                    self.assertIn("© 2026 Kareem Safwat (https://kareemsafwat.com)", core_xml)
                    self.assertIn("<cp:keywords>", core_xml)

                    app_xml = zf.read("docProps/app.xml").decode("utf-8")
                    self.assertIn(f"<Application>CostAnatomy v{__version__}</Application>", app_xml)
                    self.assertIn("<Company>Kareem Safwat (kareemsafwat.com)</Company>", app_xml)

                    custom_xml = zf.read("docProps/custom.xml").decode("utf-8")
                    self.assertIn('pid="2"', custom_xml)
                    self.assertIn('name="CostAnatomy_Author"', custom_xml)
                    self.assertIn('name="CostAnatomy_Copyright"', custom_xml)
                    self.assertIn("© 2026 Kareem Safwat (https://kareemsafwat.com)", custom_xml)

                    wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
                    sheet_els = wb_root.findall(".//{*}sheets/{*}sheet")
                    self.assertEqual(len(sheet_els), 4)
                    audit_el = [el for el in sheet_els if el.attrib.get("name") == "_CostAnatomy_Audit"]
                    self.assertEqual(len(audit_el), 1)
                    self.assertEqual(audit_el[0].attrib.get("state"), "veryHidden")

                    audit_xml = zf.read("xl/worksheets/sheet4.xml").decode("utf-8")
                    self.assertIn("Kareem Safwat (CostAnatomy)", audit_xml)
                    self.assertIn("© 2026 Kareem Safwat (https://kareemsafwat.com)", audit_xml)

                    for idx in (1, 2, 3):
                        sh_xml = zf.read(f"xl/worksheets/sheet{idx}.xml").decode("utf-8")
                        self.assertIn("<headerFooter", sh_xml)
                        self.assertIn("<oddFooter>", sh_xml)
                        self.assertIn(f"CostAnatomy v{__version__}", sh_xml)
                        self.assertIn("kareemsafwat.com", sh_xml)
                        self.assertIn("<mergeCells", sh_xml)
                        if is_rtl:
                            self.assertIn("جميع الحقوق محفوظة © 2026 كريم صفوت", sh_xml)
                            self.assertIn("النسخة المجانية للاستخدام غير التجاري", sh_xml)
                        else:
                            self.assertIn("© 2026 Kareem Safwat (kareemsafwat.com)", sh_xml)
                            self.assertIn("Free Noncommercial Edition", sh_xml)

                    for member in names:
                        if member.endswith(".xml") or member.endswith(".rels"):
                            raw_txt = zf.read(member).decode("utf-8")
                            self.assertNotIn("\u2014", raw_txt)

                # 4. HTML meta tags, visible EN/AR footer, print rules, zero em-dash
                html_txt = hp.read_text(encoding="utf-8")
                self.assertIn('<meta name="author" content="Kareem Safwat"/>', html_txt)
                self.assertIn(f'<meta name="generator" content="CostAnatomy v{__version__}"/>', html_txt)
                self.assertIn('<meta name="copyright" content="© 2026 Kareem Safwat (https://kareemsafwat.com)"/>', html_txt)
                self.assertIn(f"CostAnatomy v{__version__} · © 2026 Kareem Safwat · ", html_txt)
                self.assertIn(f"CostAnatomy v{__version__} · جميع الحقوق محفوظة © 2026 كريم صفوت · ", html_txt)
                self.assertIn("Free Noncommercial Edition", html_txt)
                self.assertIn("النسخة المجانية للاستخدام غير التجاري", html_txt)
                self.assertNotIn("\u2014", html_txt)

    def test_xlsx_rtl_odd_footer_ecma376_section_order(self) -> None:
        cw_res = load_and_analyze(REPO_ROOT / "examples" / "curtain_wall_egypt.json", include_sensitivity=False)
        nac_res = load_and_analyze(REPO_ROOT / "examples" / "plain_concrete_nac_egypt.json", include_sensitivity=False)
        section_re = re.compile(r"^&L(?P<left>.*?)&R(?P<right>.*)$", flags=re.DOTALL)

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            for tag, res, is_rtl in (("ltr", cw_res, False), ("rtl", nac_res, True)):
                xp = export_to_xlsx(res, tmp / f"{tag}_footer.xlsx")
                _assert_valid_ooxml_zip(xp)
                with zipfile.ZipFile(xp, "r") as zf:
                    for idx in (1, 2, 3):
                        sh_root = ET.fromstring(zf.read(f"xl/worksheets/sheet{idx}.xml"))
                        odd_footer_el = sh_root.find(".//{*}headerFooter/{*}oddFooter")
                        self.assertIsNotNone(odd_footer_el, f"Missing oddFooter in {tag} sheet{idx}")
                        footer_val = odd_footer_el.text or ""
                        self.assertTrue(
                            footer_val.startswith("&L"),
                            f"ECMA-376 oddFooter must start with &L before &R in {tag} sheet{idx}: {footer_val!r}",
                        )
                        self.assertLess(
                            footer_val.index("&L"),
                            footer_val.index("&R"),
                            f"&L must precede &R in {tag} sheet{idx}: {footer_val!r}",
                        )
                        match = section_re.match(footer_val)
                        self.assertIsNotNone(match, f"oddFooter failed &L...&R parse in {tag} sheet{idx}: {footer_val!r}")
                        left_txt = match.group("left")
                        right_txt = match.group("right")
                        self.assertTrue(left_txt, f"Empty left footer section in {tag} sheet{idx}")
                        self.assertTrue(right_txt, f"Empty right footer section in {tag} sheet{idx}")
                        self.assertNotIn("&L", right_txt, f"Unexpected &L after &R in {tag} sheet{idx}")
                        if is_rtl:
                            self.assertIn("صفحة &P / &N", left_txt)
                            self.assertIn(f"CostAnatomy v{__version__}", right_txt)
                            self.assertIn("جميع الحقوق محفوظة © 2026 كريم صفوت", right_txt)
                        else:
                            self.assertIn(f"CostAnatomy v{__version__}", left_txt)
                            self.assertIn("© 2026 Kareem Safwat (kareemsafwat.com)", left_txt)
                            self.assertIn("Page &P / &N", right_txt)

    def test_xlsx_audit_sheet_neutralizes_formula_injection_in_result_fields(self) -> None:
        hostile_graph = {
            "project": {
                "item_name": "=HYPERLINK(\"http://evil.invalid\",\"Click\")",
                "asker_role": "+SUM(1,2)",
                "location": "-1+1",
                "item_unit": "=CMD|' /C calc'!A0",
                "target_currency": "=1+1",
                "analysis_quantity": 10.0,
                "analysis_date": "2026-12-28",
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "Stage 1",
                    "actor": "Supplier",
                    "components": [
                        {
                            "id": "c1",
                            "name": "Material",
                            "category": "material",
                            "quantity_per_unit": 1,
                            "unit": "m2",
                            "unit_cost": 100.0,
                        }
                    ],
                }
            ],
        }
        res = analyze_cost_graph(hostile_graph, include_sensitivity=False)
        res["project"]["analysis_date"] = "+2026-12-28"
        res["schema_version"] = "@SUM(1,2)"

        with tempfile.TemporaryDirectory() as tmp_s:
            xp = export_to_xlsx(res, Path(tmp_s) / "hostile_audit.xlsx")
            _assert_valid_ooxml_zip(xp)
            with zipfile.ZipFile(xp, "r") as zf:
                audit_root = ET.fromstring(zf.read("xl/worksheets/sheet4.xml"))
                audit_map: dict[str, str] = {}
                for row_el in audit_root.findall(".//{*}sheetData/{*}row"):
                    cells = row_el.findall("{*}c")
                    if len(cells) >= 2:
                        k_el = cells[0].find("{*}is/{*}t")
                        v_el = cells[1].find("{*}is/{*}t")
                        if k_el is not None and k_el.text and v_el is not None:
                            audit_map[k_el.text] = v_el.text or ""

            self.assertEqual(audit_map["target_currency"], "'=1+1")
            self.assertEqual(audit_map["item_unit"], "'=CMD|' /C calc'!A0")
            self.assertEqual(audit_map["analysis_date"], "'+2026-12-28")
            self.assertEqual(audit_map["schema_version"], "'@SUM(1,2)")
            self.assertTrue(audit_map["item_name"].startswith("'="))
            self.assertTrue(audit_map["asker_role"].startswith("'+"))
            self.assertTrue(audit_map["location"].startswith("'-"))
            # Static provenance metadata must remain clean without spurious leading quotes
            self.assertEqual(audit_map["tool"], "CostAnatomy")
            self.assertEqual(audit_map["author"], "Kareem Safwat")

    def test_xlsx_native_ooxml_barchart_and_print_titles(self) -> None:
        cw_res = load_and_analyze(REPO_ROOT / "examples" / "curtain_wall_egypt.json", include_sensitivity=False)
        nac_res = load_and_analyze(REPO_ROOT / "examples" / "plain_concrete_nac_egypt.json", include_sensitivity=False)

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            for tag, res in (("cw", cw_res), ("nac", nac_res)):
                xp = export_to_xlsx(res, tmp / f"{tag}_chart.xlsx")
                _assert_valid_ooxml_zip(xp)
                with zipfile.ZipFile(xp, "r") as zf:
                    names = set(zf.namelist())
                    for part in (
                        "xl/charts/chart1.xml",
                        "xl/drawings/drawing1.xml",
                        "xl/worksheets/_rels/sheet1.xml.rels",
                        "xl/drawings/_rels/drawing1.xml.rels",
                    ):
                        self.assertIn(part, names, f"Missing {part} in {tag} workbook")
                    chart_xml = zf.read("xl/charts/chart1.xml").decode("utf-8")
                    self.assertIn('<c:barDir val="bar"/>', chart_xml)
                    self.assertIn('val="C45C3A"', chart_xml)
                    self.assertIn('val="D97757"', chart_xml)
                    self.assertIn('val="181614"', chart_xml)
                    self.assertIn('val="11100E"', chart_xml)
                    self.assertIn("<c:strCache>", chart_xml)
                    self.assertIn("<c:numCache>", chart_xml)
                    self.assertNotIn("\u2014", chart_xml)

                    styles_xml = zf.read("xl/styles.xml").decode("utf-8")
                    self.assertIn("FF11100E", styles_xml)
                    self.assertIn("FF181614", styles_xml)
                    self.assertIn("FFFAF8F5", styles_xml)
                    self.assertIn("FFC45C3A", styles_xml)

                    wb_xml = zf.read("xl/workbook.xml").decode("utf-8")
                    self.assertIn('name="_xlnm.Print_Titles"', wb_xml)

    def test_html_stitch_v7_brand_mark_offline_tokens_and_controls(self) -> None:
        cw_res = load_and_analyze(REPO_ROOT / "examples" / "curtain_wall_egypt.json", include_sensitivity=True)
        nac_res = load_and_analyze(REPO_ROOT / "examples" / "plain_concrete_nac_egypt.json", include_sensitivity=True)

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            for tag, res in (("cw", cw_res), ("nac", nac_res)):
                hp = export_to_html(res, tmp / f"{tag}.html")
                html_txt = hp.read_text(encoding="utf-8")
                # 100% offline: zero external script or stylesheet CDN links
                self.assertIsNone(re.search(r"<script[^>]+src=", html_txt, flags=re.IGNORECASE))
                self.assertIsNone(re.search(r'<link[^>]+href="https?://', html_txt, flags=re.IGNORECASE))
                # Approved #02 Folded C-A Monogram inline SVG + embedded data-URI favicon
                self.assertIn("M102.71 75.43", html_txt)
                self.assertIn("M49.92 36.68", html_txt)
                self.assertIn('rel="icon" type="image/svg+xml" href="data:image/svg+xml,', html_txt)
                # Stitch v7 Warm Charcoal / Warm Paper / Burnt Copper palette & layout landmarks
                for token in (
                    "#11100E",
                    "#181614",
                    "#FAF8F5",
                    "#D97757",
                    "#C45C3A",
                    'id="site-header"',
                    'class="nav-util-btn"',
                    'data-slot="segmented-control"',
                    'id="btn-peel-margin"',
                    'id="diagram-well"',
                    'id="donut-well"',
                    'id="pillar-cards"',
                    "@media print",
                ):
                    self.assertIn(token, html_txt, f"Missing token {token!r} in {tag} HTML report")
                self.assertNotIn("\u2014", html_txt)

    def test_brand_kit_completeness_and_approved_02_assets(self) -> None:
        brand_root = REPO_ROOT / "assets" / "brand"
        expected_files = (
            "brand_sheet.png",
            "README.md",
            "favicon/favicon.svg",
            "favicon/favicon.ico",
            "favicon/favicon-16.png",
            "favicon/favicon-32.png",
            "favicon/favicon-48.png",
            "favicon/apple-touch-icon.png",
            "png/app_icon_512.png",
            "png/mark_color_512.png",
            "png/mark_dark_512.png",
            "png/logo_horizontal_color_1200.png",
            "png/logo_horizontal_color_dark_1200.png",
            "social/avatar_400.png",
            "social/github_social_preview_1280x640.png",
            "social/og-preview.png",
            "social/readme_banner_dark_1600x400.png",
            "social/readme_banner_light_1600x400.png",
            "svg/app_icon.svg",
            "svg/mark_color.svg",
            "svg/mark_color_dark.svg",
            "svg/mark_white.svg",
            "svg/mark_black.svg",
            "svg/logo_horizontal_color.svg",
            "svg/logo_horizontal_color_dark.svg",
            "svg/logo_horizontal_white.svg",
            "svg/logo_horizontal_black.svg",
            "svg/logo_stacked_color.svg",
            "svg/logo_stacked_color_dark.svg",
        )
        for rel in expected_files:
            p = brand_root / rel
            self.assertTrue(p.is_file(), f"Missing Approved #02 brand asset: assets/brand/{rel}")
            if p.suffix == ".svg":
                ET.fromstring(p.read_bytes())
                self.assertIn("M102.71 75.43", p.read_text(encoding="utf-8"), f"Old logo path in {rel}")
        for root_svg in sorted((REPO_ROOT / "assets").glob("*.svg")):
            self.assertIn("M102.71 75.43", root_svg.read_text(encoding="utf-8"), f"Old logo path in {root_svg.name}")

    def test_html_breakpoints_stay_anchored_to_origin_qty(self) -> None:
        cw_res = load_and_analyze(REPO_ROOT / "examples" / "curtain_wall_egypt.json", include_sensitivity=False)
        with tempfile.TemporaryDirectory() as tmp_s:
            hp = export_to_html(cw_res, Path(tmp_s) / "cw_bp.html")
            html_txt = hp.read_text(encoding="utf-8")

        self.assertIn("computeLiveBreakpoints(state, res, baseOriginQty)", html_txt)
        if not HAS_NODEJS:
            return
        m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_txt, flags=re.DOTALL)
        self.assertIsNotNone(m)
        js = (
            m.group(1)
            + """
const originQty = Number(state.project.analysis_quantity_exact != null ? state.project.analysis_quantity_exact : state.project.analysis_quantity);
const baseRes = computeGraphState(state);
const compatBp = computeLiveBreakpoints(state, baseRes);

state.project._live_qty = compatBp[0].qty;
const res25 = computeGraphState(state);
const anchoredAfter25 = computeLiveBreakpoints(state, res25, originQty);
const qtyAfterCall25 = state.project._live_qty;

state.project._live_qty = anchoredAfter25[2].qty;
const res250 = computeGraphState(state);
const anchoredAfter250 = computeLiveBreakpoints(state, res250, originQty);

console.log(JSON.stringify({
  originQty,
  baseNet: baseRes.runningNet,
  res25Net: res25.runningNet,
  res250Net: res250.runningNet,
  compatBp,
  anchoredAfter25,
  anchoredAfter250,
  qtyAfterCall25,
}));
"""
        )
        proc = subprocess.run(["node", "-"], input=js, check=True, capture_output=True, text=True, timeout=15)
        p = json.loads(proc.stdout)
        self.assertEqual([bp["qty"] for bp in p["compatBp"]], [375, 1500, 3750])
        self.assertEqual([bp["qty"] for bp in p["anchoredAfter25"]], [375, 1500, 3750])
        self.assertEqual([bp["qty"] for bp in p["anchoredAfter250"]], [375, 1500, 3750])
        self.assertEqual(p["qtyAfterCall25"], 375)
        # Base card remains evaluated at anchored 1500 and deltaPct stays anchored to 1500 rate
        for bp_list in (p["anchoredAfter25"], p["anchoredAfter250"]):
            self.assertAlmostEqual(bp_list[1]["netBoq"], p["baseNet"], places=2)
            self.assertEqual(bp_list[1]["deltaPct"], 0)
            self.assertAlmostEqual(bp_list[0]["netBoq"], p["res25Net"], places=2)
            self.assertAlmostEqual(bp_list[2]["netBoq"], p["res250Net"], places=2)
            self.assertAlmostEqual(bp_list[0]["deltaPct"], p["compatBp"][0]["deltaPct"], places=2)
            self.assertAlmostEqual(bp_list[2]["deltaPct"], p["compatBp"][2]["deltaPct"], places=2)

    def test_html_peel_margin_on_non_six_pillar_graph(self) -> None:
        one_stage = {
            "project": {
                "item_name": "Simple Plastering Rate",
                "item_unit": "m2",
                "target_currency": "EGP",
                "analysis_quantity": 100.0,
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "Turnkey Plastering",
                    "actor": "Subcontractor",
                    "components": [
                        {
                            "id": "mat_cement",
                            "name": "Cement & Sand Mortar",
                            "category": "material",
                            "quantity_per_unit": 1.0,
                            "unit": "m2",
                            "unit_cost": 100.0,
                        }
                    ],
                    "margin": {"mode": "markup", "basis": "stage_direct", "pct": 0.15},
                }
            ],
        }
        two_stage = {
            "project": {
                "item_name": "Two Stage Non-Pillar Rate",
                "item_unit": "m2",
                "target_currency": "EGP",
                "analysis_quantity": 100.0,
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "Material Supply",
                    "actor": "Supplier",
                    "components": [
                        {
                            "id": "mat_base",
                            "name": "Base Material",
                            "category": "material",
                            "quantity_per_unit": 1.0,
                            "unit": "m2",
                            "unit_cost": 100.0,
                        }
                    ],
                },
                {
                    "id": "s2",
                    "name": "Site Installation",
                    "actor": "Subcontractor",
                    "components": [
                        {
                            "id": "lab_inst",
                            "name": "Install Labor",
                            "category": "labor",
                            "quantity_per_unit": 1.0,
                            "unit": "m2",
                            "unit_cost": 50.0,
                        }
                    ],
                    "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.10},
                },
            ],
        }

        if not HAS_NODEJS:
            return
        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            for tag, graph, exp_full, exp_peeled, exp_layer_peels, exp_rem in (
                ("one_stage", one_stage, 115.0, 100.0, [15.0], [100.0]),
                ("two_stage", two_stage, 165.0, 150.0, [0.0, 15.0], [100.0, 50.0]),
            ):
                res = analyze_cost_graph(graph, include_sensitivity=False)
                hp = export_to_html(res, tmp / f"{tag}.html")
                html_txt = hp.read_text(encoding="utf-8")
                m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_txt, flags=re.DOTALL)
                self.assertIsNotNone(m)
                js = (
                    m.group(1)
                    + """
const r = computeGraphState(state);
const layers = buildVisualLayers(r);
console.log(JSON.stringify({
  runningNet: r.runningNet,
  peelTotal: getTotalPeelBoq(layers),
  unpeeled: computeDisplayNet(r, false, layers),
  peeled: computeDisplayNet(r, true, layers),
  layerPeels: layers.map((l) => l.peelAmountBoq),
  layerRemaining: layers.map((l) => Math.max(0, round2(l.amountBoq - l.peelAmountBoq))),
}));
"""
                )
                proc = subprocess.run(["node", "-"], input=js, check=True, capture_output=True, text=True, timeout=15)
                p = json.loads(proc.stdout)
                self.assertAlmostEqual(p["runningNet"], exp_full, places=2, msg=tag)
                self.assertAlmostEqual(p["unpeeled"], exp_full, places=2, msg=tag)
                self.assertAlmostEqual(p["peeled"], exp_peeled, places=2, msg=tag)
                self.assertEqual(p["layerPeels"], exp_layer_peels, msg=tag)
                self.assertEqual(p["layerRemaining"], exp_rem, msg=tag)

    def test_html_material_sensitivity_strip_bigint_engine_parity(self) -> None:
        if not HAS_NODEJS:
            return

        # 1. 6-pillar Curtain Wall: Pillar 1 shock must compound through statutory adders & 12% subcon margin
        cw_res = load_and_analyze(REPO_ROOT / "examples" / "curtain_wall_egypt.json", include_sensitivity=True)
        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            hp_cw = export_to_html(cw_res, tmp / "cw_sens.html")
            html_cw = hp_cw.read_text(encoding="utf-8")
            m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_cw, flags=re.DOTALL)
            self.assertIsNotNone(m)
            js_cw = (
                m.group(1)
                + """
const beforeJson = JSON.stringify(state);
const baseRes = computeGraphState(state);
const sensFull = computeMaterialSensitivity(state, false);
const sensPeeled = computeMaterialSensitivity(state, true);
const afterJson = JSON.stringify(state);

function refEngine(multStr, peel) {
  const cl = JSON.parse(JSON.stringify(state));
  cl.stages.forEach((st) => {
    st.components.forEach((c) => {
      if (Number(c.pillar || st.pillar || 0) === 1) {
        c.unit_cost_native = scaledToDecStr(mulScaled(c.unit_cost_native || 0, multStr));
      }
    });
  });
  const r = computeGraphState(cl);
  return computeDisplayNet(r, peel);
}
const p1Boq = baseRes.livePillars.find((p) => p.pillar === 1).amountBoq;
console.log(JSON.stringify({
  mutated: beforeJson !== afterJson,
  linearPlus10: round2(baseRes.runningNet + p1Boq * 0.10),
  sensFull: sensFull.map((x) => x.rate),
  refFull: ['0.9', '1.1', '1.2'].map((ms) => refEngine(ms, false)),
  sensPeeled: sensPeeled.map((x) => x.rate),
  refPeeled: ['0.9', '1.1', '1.2'].map((ms) => refEngine(ms, true)),
}));
"""
            )
            proc = subprocess.run(["node", "-"], input=js_cw, check=True, capture_output=True, text=True, timeout=15)
            p = json.loads(proc.stdout)
            self.assertFalse(p["mutated"])
            self.assertEqual(p["sensFull"], p["refFull"])
            self.assertEqual(p["sensPeeled"], p["refPeeled"])
            # Exact BigInt compounded +10% rate (14814.80) strictly exceeds linear shortcut (14661.63)
            self.assertAlmostEqual(p["sensFull"][1], 14814.80, places=2)
            self.assertGreater(p["sensFull"][1], p["linearPlus10"] + 100.0)

            # 2. Non-6-pillar graph: category=material shock must match Python engine exact Decimal output
            non_pillar = {
                "project": {"item_name": "Mat Compounding Test", "item_unit": "m2", "target_currency": "EGP"},
                "stages": [
                    {
                        "id": "s1",
                        "name": "Supply & Install",
                        "actor": "Subcontractor",
                        "components": [
                            {"id": "m1", "name": "Steel", "category": "material", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 1000.0},
                            {"id": "l1", "name": "Labor", "category": "labor", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 200.0},
                        ],
                        "percentage_adders": [{"id": "ins", "name": "Insurance", "basis": "stage_direct", "pct": 0.05}],
                        "margin": {"mode": "markup", "basis": "stage_total", "pct": 0.10},
                    }
                ],
            }
            np_res = analyze_cost_graph(non_pillar, include_sensitivity=False)
            py_expected = []
            for mult in (0.9, 1.1, 1.2):
                g_copy = json.loads(json.dumps(non_pillar))
                g_copy["stages"][0]["components"][0]["unit_cost"] = round(1000.0 * mult, 4)
                py_expected.append(analyze_cost_graph(g_copy, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"])

            hp_np = export_to_html(np_res, tmp / "np_sens.html")
            html_np = hp_np.read_text(encoding="utf-8")
            m_np = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_np, flags=re.DOTALL)
            self.assertIsNotNone(m_np)
            js_np = (
                m_np.group(1)
                + """
console.log(JSON.stringify({
  full: computeMaterialSensitivity(state, false).map((x) => x.rate),
  peeled: computeMaterialSensitivity(state, true).map((x) => x.rate),
}));
"""
            )
            proc_np = subprocess.run(["node", "-"], input=js_np, check=True, capture_output=True, text=True, timeout=15)
            p_np = json.loads(proc_np.stdout)
            for js_v, py_v in zip(p_np["full"], py_expected):
                self.assertAlmostEqual(js_v, py_v, places=2)
            # Peeled strips only the 10% markup, preserving the 5% adder compounding on material:
            # -10% -> (900+200)*1.05 = 1155.00, +10% -> (1100+200)*1.05 = 1365.00, +20% -> (1200+200)*1.05 = 1470.00
            self.assertEqual(p_np["peeled"], [1155.0, 1365.0, 1470.0])

    def test_html_sliding_indicator_subtracts_client_left(self) -> None:
        cw_res = load_and_analyze(REPO_ROOT / "examples" / "curtain_wall_egypt.json", include_sensitivity=False)
        with tempfile.TemporaryDirectory() as tmp_s:
            hp = export_to_html(cw_res, Path(tmp_s) / "cw_ind.html")
            html_txt = hp.read_text(encoding="utf-8")

        self.assertIn("list.clientLeft", html_txt)
        if not HAS_NODEJS:
            return
        m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_txt, flags=re.DOTALL)
        self.assertIsNotNone(m)
        js = (
            m.group(1)
            + """
const ind = { style: {} };
const activeBtn = { getBoundingClientRect: () => ({ left: 105, width: 84 }) };
const listEl = {
  style: {},
  clientLeft: 1,
  getBoundingClientRect: () => ({ left: 100, width: 220 }),
  querySelector: () => activeBtn,
};
globalThis.document = {
  getElementById: (id) => {
    if (id === 'diag-tablist') return listEl;
    if (id === 'diag-tab-indicator') return ind;
    return null;
  },
};
updateIndicators();
console.log(JSON.stringify(ind.style));
"""
        )
        proc = subprocess.run(["node", "-"], input=js, check=True, capture_output=True, text=True, timeout=15)
        st = json.loads(proc.stdout)
        self.assertEqual(st["transform"], "translateX(4px)")
        self.assertEqual(st["width"], "84px")

    def test_xhigh_audit_xlsx_chat_html_multidiscipline_svgs_and_print_rtl(self) -> None:
        # 1. Chart1 ECMA-376 XSD order, zero corrupted '- apostrophes, and 32,767-char cell cap
        cw_res = load_and_analyze(REPO_ROOT / "examples" / "curtain_wall_egypt.json", include_sensitivity=False)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            xp = export_to_xlsx(cw_res, tmp / "cw.xlsx")
            _assert_valid_ooxml_zip(xp)
            with zipfile.ZipFile(xp, "r") as zf:
                c_root = ET.fromstring(zf.read("xl/charts/chart1.xml"))
                ser = c_root.find(".//{*}ser")
                self.assertIsNotNone(ser)
                tags = [ch.tag.split("}")[-1] for ch in ser]
                if "spPr" in tags and "invertIfNegative" in tags:
                    self.assertLess(tags.index("spPr"), tags.index("invertIfNegative"))
                for m in zf.namelist():
                    if m.startswith("xl/worksheets/sheet") and m.endswith(".xml"):
                        sh = ET.fromstring(zf.read(m))
                        for is_el in sh.findall(".//{*}is"):
                            txt = "".join(t.text or "" for t in is_el.findall(".//{*}t"))
                            self.assertNotEqual(txt, "'-")
                            self.assertLessEqual(len(txt), 32767)

            # 2. Chat Arabic IDN URL does not crash Bidi wrap_ltr_math and escapes markdown asterisks
            g_idn = {
                "project": {"item_name": "Block 20*20*40", "target_currency": "KWD", "item_unit": "m2"},
                "fx_rates": {"USD": {"rate": 0.3075, "as_of": "2026-12-28", "source_url": "https://أسعار.مصر/fx"}},
                "stages": [{
                    "id": "s1", "name": "Supply", "actor": "Supplier",
                    "components": [{"id": "c1", "name": "Block 20*20*40", "unit": "m2", "quantity_per_unit": 1.0, "unit_cost": 4.375, "currency": "USD", "source_url": "https://أسعار.مصر/b"}],
                }],
            }
            r_idn = analyze_cost_graph(g_idn, include_sensitivity=False)
            chat_idn = render_chat_markdown(r_idn)
            self.assertIn("0.3075", chat_idn)
            self.assertIn(r"20\*20\*40", chat_idn)
            self.assertNotIn("\u2014", chat_idn)

            # 3. HTML: KWD 3-dec, Pillar 6 non-rec tax peel exclusion, localized Arabic audit badge, beforeprint, 40 XML-valid SVGs
            g_decree = {
                "project": {"item_name": "HVAC Ductwork Egypt", "target_currency": "EGP", "item_unit": "kg", "direct_labor_social_insurance_pct": 0.1875},
                "stages": [
                    {"id": "s1", "name": "Supply", "actor": "Supplier", "components": [{"id": "m1", "pillar": 1, "name": "GI Sheet", "category": "material", "quantity_per_unit": 1.0, "unit": "kg", "unit_cost": 2000.0}]},
                    {
                        "id": "s2", "name": "Install", "actor": "Specialist Subcontractor", "stage_type": "site_execution", "depends_on": ["s1"],
                        "components": [{"id": "l1", "pillar": 4, "name": "Crew", "category": "labor", "quantity_per_unit": 1.0, "unit": "kg", "unit_cost": 400.0}],
                        "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.15, "pillar": 6},
                        "tax": {"name": "Decree 418 5.04%", "pct": 0.0504, "basis": "cumulative_cost", "recoverable": False},
                    },
                ],
            }
            r_dec = analyze_cost_graph(g_decree, include_sensitivity=False)
            hp_dec = export_to_html(r_dec, tmp / "decree.html")
            txt_dec = hp_dec.read_text(encoding="utf-8")
            self.assertIn("beforeprint", txt_dec)
            self.assertIn("auditPassBadge: 'اجتاز التدقيق'", txt_dec)
            self.assertNotIn("svg-cobalt", txt_dec)
            if HAS_NODEJS:
                js_src = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', txt_dec, flags=re.DOTALL).group(1)  # type: ignore[union-attr]
                probe = js_src + """
const r = computeGraphState(BASE_DATA);
const ls = buildVisualLayers(r);
const kind = detectAssemblyKind(BASE_DATA.project, BASE_DATA.stages);
uiLang = 'ar';
const svgAr = renderAssemblySection2D(kind, ls, 1);
console.log(JSON.stringify({net: r.runningNet, peel: getTotalPeelBoq(ls), inh: r.liveExecCmp.inhBoq, kind, svgAr}));
"""
                p = json.loads(subprocess.run(["node", "-"], input=probe, check=True, capture_output=True, text=True, timeout=15).stdout)
                self.assertEqual(p["kind"], "hvac_mech")
                self.assertAlmostEqual(p["peel"], 360.0, places=2)
                self.assertAlmostEqual(p["inh"], r_dec["execution_comparison"]["in_house_net_boq"], places=2)
                ET.fromstring(p["svgAr"].strip())

    def test_thmanyah_mursal_arabic_headings_font_face_hook_and_zero_banned_fonts(self) -> None:
        g_ar = {
            "project": {
                "item_name": "أعمال خرسانة مسلحة للقواعد المسلحة",
                "asker_role": "Main Contractor",
                "item_unit": "m3",
                "target_currency": "EGP",
                "analysis_quantity": 250.0,
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "التوريد والصب",
                    "actor": "مقاول باطن",
                    "components": [
                        {
                            "id": "c1",
                            "name": "خرسانة جاهزة C35",
                            "category": "material",
                            "unit": "m3",
                            "quantity_per_unit": 1.03,
                            "unit_cost": 2850.0,
                        }
                    ],
                }
            ],
        }
        res_ar = analyze_cost_graph(g_ar, include_sensitivity=False)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            hp_default = export_to_html(res_ar, tmp / "ar_default.html")
            txt_default = hp_default.read_text(encoding="utf-8")
            self.assertIn("font-src data:;", txt_default)
            self.assertIn('@font-face { font-family: "Thmanyah Serif Display";', txt_default)
            self.assertIn('@font-face { font-family: "Thmanyah Sans";', txt_default)
            self.assertIn('@font-face { font-family: "Thmanyah Serif Text";', txt_default)
            self.assertIn('font-feature-settings: "ss01" 1, "swsh" 1 !important;', txt_default)
            self.assertIn('html[lang="ar"] .section-h2-sm,', txt_default)
            self.assertIn('html[lang="ar"] h3,', txt_default)
            self.assertIn("letter-spacing: normal !important;", txt_default)
            self.assertIn('--font-mono: "Thmanyah Sans",', txt_default)
            self.assertIn('html[lang="ar"] .audit-pill,', txt_default)
            self.assertIn('html[lang="ar"] .pillar-step-hdr,', txt_default)
            for banned_font in (
                "Cairo",
                "Tajawal",
                "Almarai",
                "IBM Plex Sans Arabic",
                "Noto Sans Arabic",
                "Tahoma",
                "Amiri",
            ):
                self.assertNotIn(banned_font, txt_default)

            # Explicit offline font_dir embeds data:font/woff2;base64
            fdir = tmp / "thmanyah_fonts"
            fdir.mkdir()
            (fdir / "thmanyahserifdisplay-Bold.woff2").write_bytes(b"wOF2\x00\x01\x00\x00TESTFONT")
            (fdir / "thmanyahsans-Regular.woff2").write_bytes(b"wOF2\x00\x01\x00\x00TESTSANS")
            hp_embed = export_to_html(res_ar, tmp / "ar_embed.html", font_dir=fdir)
            txt_embed = hp_embed.read_text(encoding="utf-8")
            self.assertIn("data:font/woff2;base64,", txt_embed)
            self.assertIn("font-display: block;", txt_embed)

            # Security: reject non-wOF2 magic bytes (arbitrary local files masquerading as .woff2)
            bad_magic_dir = tmp / "bad_magic_fonts"
            bad_magic_dir.mkdir()
            secret_plain = b"PRIVATE_ENV_SECRET_TOKEN=sk_live_do_not_embed"
            (bad_magic_dir / "thmanyahsans-Regular.woff2").write_bytes(secret_plain)
            hp_bad_magic = export_to_html(res_ar, tmp / "ar_bad_magic.html", font_dir=bad_magic_dir)
            txt_bad_magic = hp_bad_magic.read_text(encoding="utf-8")
            self.assertNotIn("data:font/woff2;base64,", txt_bad_magic)
            self.assertNotIn(base64.b64encode(secret_plain).decode("ascii"), txt_bad_magic)

            # Security: reject symlinked .woff2 file (even when target starts with wOF2 magic) and symlinked font_dir
            outside_secret = tmp / "outside_secret_file.bin"
            outside_payload = b"wOF2\x00\x01\x00\x00EXFILTRATED_SSH_KEY_PAYLOAD"
            outside_secret.write_bytes(outside_payload)
            sym_file_dir = tmp / "symlink_file_fonts"
            sym_file_dir.mkdir()
            try:
                (sym_file_dir / "thmanyahsans-Regular.woff2").symlink_to(outside_secret)
                symlink_supported = True
            except OSError:
                symlink_supported = False
            if symlink_supported:
                hp_sym = export_to_html(res_ar, tmp / "ar_symlink.html", font_dir=sym_file_dir)
                txt_sym = hp_sym.read_text(encoding="utf-8")
                self.assertNotIn("data:font/woff2;base64,", txt_sym)
                self.assertNotIn(base64.b64encode(outside_payload).decode("ascii"), txt_sym)

                sym_dir = tmp / "symlinked_font_dir"
                sym_dir.symlink_to(fdir)
                with self.assertRaises(ValueError):
                    export_to_html(res_ar, tmp / "ar_symdir.html", font_dir=sym_dir)

            with self.assertRaises(FileNotFoundError):
                export_to_html(res_ar, tmp / "bad.html", font_dir=tmp / "nonexistent_fonts")

    def test_mega_embedded_vat_xlsx_formula_compaction_under_8192_chars(self) -> None:
        from costanatomy import _backend

        g_vat = {
            "project": {
                "item_name": "350-Stage Embedded VAT Compaction Probe",
                "asker_role": "Main Contractor",
                "item_unit": "m2",
                "target_currency": "SAR",
                "analysis_quantity": 500.0,
            },
            "stages": [
                {
                    "id": f"s_{i:03d}",
                    "name": f"Stage {i}",
                    "actor": "Supplier",
                    "depends_on": [f"s_{i - 1:03d}"] if i > 0 else [],
                    "components": [
                        {
                            "id": f"c_rec_{i}",
                            "name": f"Rec VAT Item {i}",
                            "category": "material",
                            "unit": "kg",
                            "quantity_per_unit": 1.25,
                            "unit_cost": 46.0,
                            "includes_tax_pct": 0.15,
                            "price_tax_basis": "vat_inclusive",
                            "tax_recoverable": True,
                        },
                        {
                            "id": f"c_nrec_{i}",
                            "name": f"Non-Rec Tax Item {i}",
                            "category": "consumable",
                            "unit": "kg",
                            "quantity_per_unit": 0.5,
                            "unit_cost": 21.0,
                            "includes_tax_pct": 0.05,
                            "price_tax_basis": "vat_inclusive",
                            "tax_recoverable": False,
                        },
                    ],
                }
                for i in range(350)
            ],
        }
        res_vat = analyze_cost_graph(g_vat, include_sensitivity=False)
        self.assertGreater(res_vat["summary"]["recoverable_tax_per_unit"], 0.0)
        self.assertGreater(res_vat["summary"]["embedded_non_recoverable_input_tax_per_unit"], 0.0)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            py_xp = export_to_xlsx(res_vat, tmp / "py_vat_350.xlsx")
            paths_to_check = [py_xp]
            if _backend.has_rust_extension():
                rs_xp = _backend.rust_export_rate_buildup_xlsx(res_vat, tmp / "rs_vat_350.xlsx")
                self.assertIsNotNone(rs_xp)
                assert rs_xp is not None
                paths_to_check.append(rs_xp)

            for xp in paths_to_check:
                with zipfile.ZipFile(xp, "r") as zf:
                    for name in zf.namelist():
                        if not (name.startswith("xl/worksheets/sheet") and name.endswith(".xml")):
                            continue
                        sh_root = ET.fromstring(zf.read(name))
                        for c_el in sh_root.findall(".//{*}c"):
                            self.assertNotEqual(c_el.attrib.get("t", ""), "e")
                            f_el = c_el.find("{*}f")
                            if f_el is not None and f_el.text:
                                self.assertLessEqual(
                                    len(f_el.text),
                                    6000,
                                    f"Formula in {xp.name}:{name} {c_el.attrib.get('r')} is {len(f_el.text)} chars (>6000)",
                                )


if __name__ == "__main__":
    unittest.main()
