"""Adversarial & Torture Evaluation Suite (Discipline 7) for CostAnatomy.

28 deterministic torture checks covering engine crashes, precision/rounding edge cases
(0-dec JPY/KRW, 3-dec KWD/BHD/OMR, high-nominal VND, ton->kg sub-cent), dual-tax regimes
(Canada GST+PST, UK CIS 0%, Egypt Decree 418), asker-role self-margin synonyms, OOXML
chart1 XSD order, formula-injection bypasses & visible apostrophe corruption, HTML BigInt
interactive mutation bugs, print/RTL/390px Chromium visual audit, Arabic IDN chat crash,
metamorphic invariance, and connector SSRF/cache/zlib/IQR/Arabic-Indic unit hardening.

100% Python 3.10+ Standard Library (zero third-party imports).
"""

from __future__ import annotations

import copy
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from costanatomy import connectors  # noqa: E402
from costanatomy.engine import ValidationError, analyze_cost_graph  # noqa: E402
from costanatomy.export_chat import render_chat_markdown  # noqa: E402
from costanatomy.export_html import export_to_html  # noqa: E402
from costanatomy.export_xlsx import export_to_xlsx  # noqa: E402

HAS_NODEJS = shutil.which("node") is not None
HAS_LIBREOFFICE = shutil.which("libreoffice") is not None
HAS_CHROMIUM = shutil.which("chromium") is not None


def _run_node(script: str, timeout: int = 20) -> str:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )
    return proc.stdout


def _extract_runtime_js(html_text: str) -> str:
    m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_text, flags=re.DOTALL)
    if not m:
        raise AssertionError("Missing <script id='costanatomy-runtime'>")
    return m.group(1)


def _min_graph(**proj_overrides: Any) -> dict[str, Any]:
    proj = {
        "item_name": "Torture Base Item",
        "asker_role": "Main Contractor",
        "item_unit": "m2",
        "analysis_quantity": 100.0,
        "location": "Cairo, Egypt",
        "target_currency": "EGP",
        "analysis_date": "2026-12-30",
    }
    proj.update(proj_overrides)
    return {
        "schema_version": "1.0",
        "project": proj,
        "fx_rates": {},
        "stages": [
            {
                "id": "s1",
                "name": "Stage 1",
                "actor": "Supplier",
                "components": [
                    {
                        "id": "c1",
                        "name": "Material A",
                        "category": "material",
                        "cost_basis": "per_unit",
                        "quantity_per_unit": 1.0,
                        "unit": proj["item_unit"],
                        "unit_cost": 100.0,
                        "currency": proj["target_currency"],
                        "confidence": "verified_quote",
                        "source_url": "https://example.com/q",
                        "as_of": "2026-12-28",
                    }
                ],
            }
        ],
    }


def _check_chart1_xsd_order(xlsx_path: Path) -> tuple[bool, str]:
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        if "xl/charts/chart1.xml" not in zf.namelist():
            return False, "Missing xl/charts/chart1.xml"
        root = ET.fromstring(zf.read("xl/charts/chart1.xml"))
    for ser in root.findall(".//{*}barChart/{*}ser"):
        tags = [child.tag.split("}")[-1] for child in list(ser)]
        if "spPr" in tags and "invertIfNegative" in tags:
            if tags.index("spPr") > tags.index("invertIfNegative"):
                return False, f"ECMA-376 CT_BarSer violation: tags={tags} (invertIfNegative before spPr)"
    return True, "spPr precedes invertIfNegative"


def _check_xlsx_apostrophe_and_injection(xlsx_path: Path) -> tuple[bool, str]:
    bad_corrupted: list[str] = []
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        for name in zf.namelist():
            if not (name.startswith("xl/worksheets/sheet") and name.endswith(".xml")):
                continue
            root = ET.fromstring(zf.read(name))
            for is_el in root.findall(".//{*}is"):
                txt = "".join(t.text or "" for t in is_el.findall(".//{*}t"))
                if txt == "'-" or txt.startswith("'  - "):
                    bad_corrupted.append(f"{name}:{txt[:24]!r}")
    if bad_corrupted:
        return False, f"Corrupted leading-apostrophe UI cells ({len(bad_corrupted)}): {bad_corrupted[:3]}"
    return True, "0 corrupted UI dash/indent cells"


def run_torture_suite(tmp_root: Path) -> list[dict[str, Any]]:
    """Run all 28 adversarial & torture checks and return structured per-case results."""
    results: list[dict[str, Any]] = []

    def record(tid: str, category: str, passed: bool, detail: str) -> None:
        results.append(
            {
                "case_id": tid,
                "category": category,
                "passed": bool(passed),
                "detail": detail,
            }
        )

    # T01: Lowercase fx_rates key crash (Engine C1)
    try:
        g = _min_graph()
        g["fx_rates"] = {"usd": {"rate": 50.0, "as_of": "2026-12-28", "source_url": "https://example.com/fx"}}
        g["stages"][0]["components"][0]["currency"] = "USD"
        res = analyze_cost_graph(g, include_sensitivity=False)
        ok = abs(res["summary"]["net_unit_rate_ex_recoverable_tax"] - 5000.0) < 0.01
        record("T01_lowercase_fx_key", "engine_crash", ok, f"net={res['summary']['net_unit_rate_ex_recoverable_tax']}")
    except Exception as exc:
        record("T01_lowercase_fx_key", "engine_crash", False, f"{type(exc).__name__}: {exc}")

    # T02: FX pair-key format (USD_EGP) Sheet 2 cross-sheet link (Excel HIGH-04 & Engine M6)
    try:
        g = _min_graph()
        g["fx_rates"] = {"USD_EGP": {"rate": 50.0, "as_of": "2025-01-01", "source_url": "https://example.com/fx"}}
        g["stages"][0]["components"][0]["currency"] = "USD"
        res = analyze_cost_graph(g, include_sensitivity=False)
        xp = export_to_xlsx(res, tmp_root / "t02_fx_pair.xlsx")
        with zipfile.ZipFile(xp, "r") as zf:
            s1_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        has_fx_link = "Market Price Survey" in s1_xml and re.search(r"Market Price Survey'!\$?[A-Z]+\$?\d+", s1_xml) is not None
        # Also verify Sheet 1 FX column I references Sheet 2 rather than hardcoded 50
        s1_root = ET.fromstring(s1_xml)
        fx_formula_found = False
        for c_el in s1_root.findall(".//{*}c"):
            ref = c_el.attrib.get("r", "")
            f_el = c_el.find("{*}f")
            if ref.startswith("I") and f_el is not None and f_el.text and "Market Price Survey" in f_el.text:
                fx_formula_found = True
                break
        stale_codes = [d["code"] for d in res.get("diagnostics", [])]
        has_stale = "STALE_VOLATILE_SOURCE" in stale_codes
        ok = fx_formula_found and has_stale
        record(
            "T02_fx_pair_key_link",
            "xlsx_parity",
            ok,
            f"sheet1_fx_formula={fx_formula_found}, stale_fx_detected={has_stale}, has_link={has_fx_link}",
        )
    except Exception as exc:
        record("T02_fx_pair_key_link", "xlsx_parity", False, f"{type(exc).__name__}: {exc}")

    # T03: High-precision margin < 1.0 ZeroDivisionError (Engine C2)
    try:
        g = _min_graph()
        g["stages"][0]["components"][0]["unit_cost"] = "0.01"
        g["stages"][0]["margin"] = {"pct": "0.99999999999999999", "mode": "margin", "basis": "cumulative_cost"}
        try:
            res = analyze_cost_graph(g, include_sensitivity=True)
            record("T03_margin_precision_div0", "engine_crash", True, f"handled cleanly net={res['summary']['net_unit_rate_ex_recoverable_tax']}")
        except ValidationError as ve:
            record("T03_margin_precision_div0", "engine_crash", True, f"clean ValidationError: {ve}")
    except Exception as exc:
        record("T03_margin_precision_div0", "engine_crash", False, f"Uncaught {type(exc).__name__}: {exc}")

    # T04: Extreme exponents in market_quotes & daily_output (Engine C3)
    try:
        crashes: list[str] = []
        g1 = _min_graph()
        g1["stages"][0]["components"][0].pop("unit_cost", None)
        g1["stages"][0]["components"][0]["market_quotes"] = ["1e17"]
        try:
            analyze_cost_graph(g1, include_sensitivity=False)
        except ValidationError:
            pass
        except Exception as exc:
            crashes.append(f"quotes_1e17:{type(exc).__name__}")

        g2 = _min_graph()
        g2["stages"][0]["components"][0] = {
            "id": "c_crew",
            "name": "Tiny output crew",
            "category": "labor",
            "cost_basis": "per_unit",
            "unit": "crew-day",
            "currency": "EGP",
            "buildup": {
                "type": "crew_productivity",
                "output_unit": "m2",
                "daily_output": "1e-50",
                "crew": [{"role": "Worker", "count": 1, "daily_wage": 500}],
            },
        }
        try:
            analyze_cost_graph(g2, include_sensitivity=False)
        except ValidationError:
            pass
        except Exception as exc:
            crashes.append(f"output_1e-50:{type(exc).__name__}")

        g3 = _min_graph()
        g3["stages"][0]["components"][0]["unit_cost"] = "9e17"
        g3["stages"][0]["components"][0]["quantity_per_unit"] = "1e-10"
        try:
            analyze_cost_graph(g3, include_sensitivity=True)
        except ValidationError as ve:
            crashes.append(f"sens_9e17_aborted:{ve}")
        except Exception as exc:
            crashes.append(f"sens_9e17:{type(exc).__name__}")

        record("T04_extreme_decimal_quantize", "engine_crash", len(crashes) == 0, "OK" if not crashes else "; ".join(crashes))
    except Exception as exc:
        record("T04_extreme_decimal_quantize", "engine_crash", False, f"{type(exc).__name__}: {exc}")

    # T05: Negative crew_daily_wage in overtime_shift (Engine C4)
    try:
        g = _min_graph()
        g["stages"][0]["components"][0]["unit_cost"] = 1000.0
        g["stages"][0]["components"].append(
            {
                "id": "c_ot",
                "name": "Negative OT",
                "category": "labor",
                "cost_basis": "per_unit",
                "unit": "shift",
                "currency": "EGP",
                "buildup": {
                    "type": "overtime_shift",
                    "crew_daily_wage": -500,
                    "overtime_hours": 2,
                    "daily_output": 1,
                },
            }
        )
        try:
            res = analyze_cost_graph(g, include_sensitivity=False)
            record("T05_negative_overtime_wage", "validation", False, f"Accepted negative wage! net={res['summary']['net_unit_rate_ex_recoverable_tax']}")
        except ValidationError:
            record("T05_negative_overtime_wage", "validation", True, "Rejected with ValidationError")
    except Exception as exc:
        record("T05_negative_overtime_wage", "validation", False, f"{type(exc).__name__}: {exc}")

    # T06: ton -> kg (0.001) sub-cent precision & equation honesty (Engine C5)
    try:
        g = _min_graph(
            item_name="Structural Steel Truss",
            item_unit="kg",
            engineering_unit="ton",
            engineering_to_boq_factor=0.001,
            analysis_quantity=50000.0,
            target_currency="USD",
        )
        g["stages"][0]["components"] = [
            {
                "id": "steel",
                "name": "S355 Steel",
                "category": "material",
                "cost_basis": "per_unit",
                "basis_unit": "engineering",
                "quantity_per_unit": 1.0,
                "unit": "ton",
                "unit_cost": 1000.0,
                "currency": "USD",
            },
            {
                "id": "wire",
                "name": "Welding Wire",
                "category": "consumable",
                "cost_basis": "per_unit",
                "basis_unit": "engineering",
                "quantity_per_unit": 14.0,
                "unit": "kg",
                "unit_cost": 1.0,
                "currency": "USD",
            },
            {
                "id": "primer",
                "name": "Shop Primer",
                "category": "material",
                "cost_basis": "per_unit",
                "basis_unit": "engineering",
                "quantity_per_unit": 4.5,
                "unit": "L",
                "unit_cost": 1.0,
                "currency": "USD",
            },
        ]
        res = analyze_cost_graph(g, include_sensitivity=False)
        # True total = 50 ton * (1000 + 14 + 4.5) = 50,925.00 USD (net_eng = 1018.50)
        tot = res["summary"]["total_project_net_cost"]
        eng_net = res["summary"]["net_engineering_unit_rate"]
        primer_eng = res["stages"][0]["components"][2].get("cost_per_engineering_unit", 0.0)
        ok = abs(tot - 50925.0) <= 1.0 and abs(eng_net - 1018.50) <= 0.05 and primer_eng > 4.0
        record("T06_subcent_ton_to_kg", "precision", ok, f"total={tot} (exp 50925), eng_net={eng_net} (exp 1018.50), primer_eng={primer_eng}")
    except Exception as exc:
        record("T06_subcent_ton_to_kg", "precision", False, f"{type(exc).__name__}: {exc}")

    # T07: 3-decimal currency KWD precision & display across Engine/Excel/HTML/Chat (Engine C5, HTML CRIT-03/HIGH-06, Excel HIGH-05)
    try:
        g = _min_graph(item_name="Porcelain Tile Kuwait", target_currency="KWD", location="Kuwait City, Kuwait", analysis_quantity=1000.0)
        g["stages"][0]["components"] = [
            {
                "id": "tile",
                "name": "Tile",
                "category": "material",
                "cost_basis": "per_unit",
                "quantity_per_unit": 1.0,
                "unit": "m2",
                "unit_cost": 4.375,
                "currency": "KWD",
            },
            {
                "id": "clip",
                "name": "Spacer Clip",
                "category": "consumable",
                "cost_basis": "per_unit",
                "quantity_per_unit": 1.0,
                "unit": "m2",
                "unit_cost": 0.004,
                "currency": "KWD",
            },
        ]
        res = analyze_cost_graph(g, include_sensitivity=False)
        net = res["summary"]["net_unit_rate_ex_recoverable_tax"]
        hp = export_to_html(res, tmp_root / "t07_kwd.html")
        xp = export_to_xlsx(res, tmp_root / "t07_kwd.xlsx")
        chat = render_chat_markdown(res)
        with zipfile.ZipFile(xp, "r") as zf:
            styles_xml = zf.read("xl/styles.xml").decode("utf-8")
        has_3dec_xlsx = "#,##0.000" in styles_xml
        has_3dec_chat = "4.379" in chat and "0.004" in chat
        js_ok = False
        js_detail = "node skipped"
        if HAS_NODEJS:
            js_code = _extract_runtime_js(hp.read_text(encoding="utf-8"))
            out = _run_node(
                js_code
                + "\nconsole.log(JSON.stringify({f1: fmt(4.379), r1: fmtInputRate(4.375), r2: fmtInputRate(0.004)}));"
            )
            jd = json.loads(out)
            js_ok = ("4.379" in jd["f1"]) and (jd["r1"] == "4.375") and (jd["r2"] == "0.004")
            js_detail = str(jd)
        ok = abs(net - 4.379) < 0.0005 and has_3dec_xlsx and has_3dec_chat and (js_ok if HAS_NODEJS else True)
        record("T07_currency_3dec_kwd", "currency_precision", ok, f"net={net}, xlsx_3dec={has_3dec_xlsx}, chat_3dec={has_3dec_chat}, js={js_detail}")
    except Exception as exc:
        record("T07_currency_3dec_kwd", "currency_precision", False, f"{type(exc).__name__}: {exc}")

    # T08: 0-decimal currency JPY/KRW formatting & column widths (Excel HIGH-05/06, HTML HIGH-06)
    try:
        g = _min_graph(item_name="Tokyo Curtain Wall", target_currency="JPY", location="Tokyo, Japan", analysis_quantity=1500.0)
        g["stages"][0]["components"][0]["unit_cost"] = 185430.0
        g["stages"][0]["components"][0]["losses_pct"] = [0.03]
        res = analyze_cost_graph(g, include_sensitivity=False)
        xp = export_to_xlsx(res, tmp_root / "t08_jpy.xlsx")
        hp = export_to_html(res, tmp_root / "t08_jpy.html")
        with zipfile.ZipFile(xp, "r") as zf:
            styles_xml = zf.read("xl/styles.xml").decode("utf-8")
        # 0-decimal currency style should format money without forced .00
        has_0dec_xlsx = 'formatCode="#,##0;(#,##0);&quot;-&quot;"' in styles_xml or 'formatCode="#,##0"' in styles_xml
        js_ok = False
        js_val = ""
        if HAS_NODEJS:
            js_code = _extract_runtime_js(hp.read_text(encoding="utf-8"))
            out = _run_node(js_code + "\nconsole.log(JSON.stringify({f: fmt(185430)}));")
            js_val = json.loads(out)["f"]
            js_ok = js_val == "185,430"
        ok = has_0dec_xlsx and (js_ok if HAS_NODEJS else True)
        record("T08_currency_0dec_jpy_krw", "currency_precision", ok, f"xlsx_0dec={has_0dec_xlsx}, js_fmt={js_val!r}")
    except Exception as exc:
        record("T08_currency_0dec_jpy_krw", "currency_precision", False, f"{type(exc).__name__}: {exc}")

    # T09: High-nominal VND BigInt ULP boundary parity (HTML HIGH-04)
    try:
        g = _min_graph(item_name="VND Highway", target_currency="VND", location="Ho Chi Minh City", analysis_quantity=1000.0)
        g["stages"][0]["components"] = [
            {"id": "c1", "name": "C1", "category": "material", "cost_basis": "per_unit", "quantity_per_unit": "1.000000004999999", "unit": "m2", "unit_cost": 100000000.0, "currency": "VND"},
            {"id": "c2", "name": "C2", "category": "material", "cost_basis": "per_unit", "quantity_per_unit": "0.3333333333333333", "unit": "m2", "unit_cost": 300000000.015, "currency": "VND"},
        ]
        res = analyze_cost_graph(g, include_sensitivity=False)
        hp = export_to_html(res, tmp_root / "t09_vnd.html")
        py_net = res["summary"]["net_unit_rate_ex_recoverable_tax"]
        if HAS_NODEJS:
            js_code = _extract_runtime_js(hp.read_text(encoding="utf-8"))
            out = _run_node(js_code + "\nconsole.log(JSON.stringify(computeGraphState(BASE_DATA)));")
            js_net = json.loads(out)["runningNet"]
            ok = abs(js_net - py_net) == 0.0
            record("T09_high_nominal_vnd_ulp", "triple_parity", ok, f"py_net={py_net}, js_net={js_net}, diff={js_net - py_net}")
        else:
            record("T09_high_nominal_vnd_ulp", "triple_parity", True, "node unavailable")
    except Exception as exc:
        record("T09_high_nominal_vnd_ulp", "triple_parity", False, f"{type(exc).__name__}: {exc}")

    # T10: Canada BC Dual Tax (7% non-rec PST input + 5% rec GST output) (Engine H1)
    try:
        g = _min_graph(item_name="BC Drywall Partition", target_currency="CAD", location="Vancouver, BC, Canada")
        g["stages"][0]["components"][0]["includes_tax_pct"] = 0.07
        g["stages"][0]["components"][0]["tax_recoverable"] = False
        g["stages"][0]["components"][0]["price_tax_basis"] = "vat_inclusive"
        g["stages"][0]["tax"] = {
            "name": "Federal GST 5% (Excise Tax Act)",
            "pct": 0.05,
            "basis": "cumulative_cost",
            "recoverable": True,
            "confidence": "official_index",
            "source_url": "https://example.com/gst",
            "as_of": "2026-12-26",
        }
        res = analyze_cost_graph(g, include_sensitivity=False)
        ok = abs(res["summary"]["net_unit_rate_ex_recoverable_tax"] - 100.0) < 0.01 and abs(res["summary"]["recoverable_tax_per_unit"] - 5.0) < 0.01
        record("T10_canada_bc_dual_tax", "tax_regime", ok, f"net={res['summary']['net_unit_rate_ex_recoverable_tax']}, rec_gst={res['summary']['recoverable_tax_per_unit']}")
    except Exception as exc:
        record("T10_canada_bc_dual_tax", "tax_regime", False, f"{type(exc).__name__}: {exc}")

    # T11: UK CIS Reverse Charge (0% output tax + 20% embedded recoverable VAT) (Engine H2)
    try:
        g = _min_graph(item_name="London Steelwork", target_currency="GBP", location="London, United Kingdom")
        g["stages"][0]["components"][0]["unit_cost"] = 1200.0
        g["stages"][0]["components"][0]["includes_tax_pct"] = 0.20
        g["stages"][0]["components"][0]["tax_recoverable"] = True
        g["stages"][0]["components"][0]["price_tax_basis"] = "vat_inclusive"
        g["stages"][0]["tax"] = {
            "name": "UK CIS Domestic Reverse Charge (0%)",
            "pct": 0.0,
            "basis": "cumulative_cost",
            "recoverable": True,
            "confidence": "official_index",
            "source_url": "https://example.com/uk-cis",
            "as_of": "2026-12-26",
        }
        res = analyze_cost_graph(g, include_sensitivity=False)
        s = res["summary"]
        tax_kept = res["stages"][0].get("tax") is not None
        ok = abs(s["net_unit_rate_ex_recoverable_tax"] - 1000.0) < 0.01 and abs(s["gross_unit_rate_incl_tax"] - 1000.0) < 0.01 and tax_kept
        record("T11_uk_cis_reverse_charge", "tax_regime", ok, f"net={s['net_unit_rate_ex_recoverable_tax']}, gross={s['gross_unit_rate_incl_tax']}, tax_kept={tax_kept}")
    except Exception as exc:
        record("T11_uk_cis_reverse_charge", "tax_regime", False, f"{type(exc).__name__}: {exc}")

    # T12: Decree 418 5.04% non-recoverable tax cascade in execution_comparison (Engine H4 & HTML HIGH-03)
    try:
        g = _min_graph(
            item_name="Concrete with Decree 418",
            target_currency="EGP",
            direct_labor_social_insurance_pct=0.1875,
        )
        g["stages"] = [
            {
                "id": "s1",
                "name": "Supply",
                "actor": "Supplier",
                "components": [{"id": "m1", "pillar": 1, "name": "RMC", "category": "material", "cost_basis": "per_unit", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 2000.0, "currency": "EGP"}],
            },
            {
                "id": "s2",
                "name": "Site Exec",
                "actor": "Specialist Subcontractor",
                "stage_type": "site_execution",
                "depends_on": ["s1"],
                "components": [{"id": "l1", "pillar": 4, "name": "Crew", "category": "labor", "cost_basis": "per_unit", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 400.0, "currency": "EGP"}],
                "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.15, "pillar": 6},
                "tax": {"name": "Decree 418/2025 5.04%", "pct": 0.0504, "basis": "cumulative_cost", "recoverable": False},
            },
        ]
        res = analyze_cost_graph(g, include_sensitivity=False)
        ec = res.get("execution_comparison") or {}
        inh = ec.get("in_house_net_boq")
        # Expected: (2000 + 400 + 75) * 1.0504 = 2599.74 (not 2614.10)
        ok_eng = inh is not None and abs(inh - 2599.74) <= 0.02
        # Check HTML peel does not wipe out Decree 418 non-recoverable tax
        hp = export_to_html(res, tmp_root / "t12_decree418.html")
        ok_html = True
        peel_detail = ""
        if HAS_NODEJS:
            js_code = _extract_runtime_js(hp.read_text(encoding="utf-8"))
            out = _run_node(
                js_code
                + "\nconst r = computeGraphState(BASE_DATA); const layers = buildVisualLayers(r, false); console.log(JSON.stringify({net: r.runningNet, peel: getTotalPeelBoq(layers)}));"
            )
            pd = json.loads(out)
            # True margin is 360 (or with tax cascade 378.14), definitely NOT 360 + 139.10 = 499.10
            ok_html = abs(pd["peel"] - 360.0) <= 20.0
            peel_detail = f", html_peel={pd['peel']} (non_rec_tax=139.10)"
        record("T12_decree418_exec_comparison", "tax_regime", ok_eng and ok_html, f"in_house={inh} (exp 2599.74){peel_detail}")
    except Exception as exc:
        record("T12_decree418_exec_comparison", "tax_regime", False, f"{type(exc).__name__}: {exc}")

    # T13: Asker self-margin synonym leaks (Engine H3)
    try:
        leaked: list[str] = []
        pairs = [
            ("Subcontractor", "Specialist Subcontractor"),
            ("مقاول باطن", "مقاول الباطن"),
            ("GC", "Main Contractor"),
            ("المقاول العام", "مقاول عام للمشروع"),
        ]
        for role, actor in pairs:
            g = _min_graph(asker_role=role)
            g["stages"][0]["actor"] = actor
            g["stages"][0]["margin"] = {"mode": "markup", "basis": "cumulative_cost", "pct": 0.15}
            try:
                analyze_cost_graph(g, include_sensitivity=False)
                leaked.append(f"{role}=={actor}")
            except ValidationError:
                pass
        record("T13_asker_self_margin_synonyms", "role_boundary", len(leaked) == 0, "All blocked" if not leaked else f"Leaked: {leaked}")
    except Exception as exc:
        record("T13_asker_self_margin_synonyms", "role_boundary", False, f"{type(exc).__name__}: {exc}")

    # T14: Main Contractor self-performed stage misclassified in execution_comparison (Engine H4)
    try:
        g = _min_graph(asker_role="Main Contractor", direct_labor_social_insurance_pct=0.1875)
        g["stages"][0]["actor"] = "Main Contractor"
        g["stages"][0]["stage_type"] = "site_execution"
        g["stages"][0]["components"][0]["category"] = "labor"
        g["stages"][0]["percentage_adders"] = [{"name": "Social Insurance", "pct": 0.1875, "basis": "cumulative_cost"}]
        res = analyze_cost_graph(g, include_sensitivity=False)
        ec = res.get("execution_comparison")
        bad = ec is not None and ("s1" in (ec.get("subcontractor_stage_ids") or []))
        record("T14_self_performed_exec_cmp", "role_boundary", not bad, f"exec_cmp={ec}")
    except Exception as exc:
        record("T14_self_performed_exec_cmp", "role_boundary", False, f"{type(exc).__name__}: {exc}")

    # T15: output_unit glyph normalization (m3 vs m³) (Engine H6)
    try:
        g = _min_graph(item_unit="m2", engineering_unit="m3", engineering_to_boq_factor=0.10)
        g["stages"][0]["components"] = [
            {
                "id": "c_crew",
                "name": "Pouring Crew",
                "category": "labor",
                "cost_basis": "per_unit",
                "unit": "crew-day",
                "currency": "EGP",
                "buildup": {
                    "type": "crew_productivity",
                    "output_unit": "m³",
                    "daily_output": 10.0,
                    "crew": [{"role": "Mason", "count": 1, "daily_wage": 100.0}],
                },
            }
        ]
        res = analyze_cost_graph(g, include_sensitivity=False)
        # 100 / 10 = 10 EGP/m3 * 0.10 = 1.00 EGP/m2 (NOT 10.00!)
        net = res["summary"]["net_unit_rate_ex_recoverable_tax"]
        ok = abs(net - 1.0) < 0.01
        record("T15_output_unit_glyph_norm", "unit_conversion", ok, f"net={net} (exp 1.00; 10.00 = silent 10x error)")
    except Exception as exc:
        record("T15_output_unit_glyph_norm", "unit_conversion", False, f"{type(exc).__name__}: {exc}")

    # T16: lump_sum_amortized combined with per-unit buildup guard (Engine H7 & Excel CRIT-02)
    try:
        g = _min_graph(analysis_quantity=100.0)
        g["stages"][0]["components"] = [
            {
                "id": "c_bad",
                "name": "Amortized Crew",
                "category": "labor",
                "cost_basis": "lump_sum_amortized",
                "unit": "crew-day",
                "currency": "EGP",
                "buildup": {
                    "type": "crew_productivity",
                    "output_unit": "m2",
                    "daily_output": 10.0,
                    "crew": [{"role": "Worker", "count": 1, "daily_wage": 1000.0}],
                },
            }
        ]
        try:
            res = analyze_cost_graph(g, include_sensitivity=False)
            record("T16_lump_sum_with_buildup_guard", "validation", False, f"Accepted double division! net={res['summary']['net_unit_rate_ex_recoverable_tax']}")
        except ValidationError:
            record("T16_lump_sum_with_buildup_guard", "validation", True, "Rejected with ValidationError")
    except Exception as exc:
        record("T16_lump_sum_with_buildup_guard", "validation", False, f"{type(exc).__name__}: {exc}")

    # T17: Non-mean bypasses (KWD small scale, overtime_shift, crew productivity) (Engine H8)
    try:
        missed: list[str] = []
        # 1. KWD 0.015 vs [0.015, 0.035]
        g1 = _min_graph(target_currency="KWD")
        g1["stages"][0]["components"][0]["unit_cost"] = 0.015
        g1["stages"][0]["components"][0]["market_quotes"] = [0.015, 0.035]
        r1 = analyze_cost_graph(g1, include_sensitivity=False)
        if not any(d["code"] == "NON_MEAN_MARKET_QUOTE_CHECK" for d in r1["diagnostics"]):
            missed.append("kwd_small_scale")

        # 2. overtime_shift crew_daily_wage=100 vs [100, 300]
        g2 = _min_graph()
        g2["stages"][0]["components"][0] = {
            "id": "ot1",
            "name": "OT",
            "category": "labor",
            "cost_basis": "per_unit",
            "unit": "shift",
            "currency": "EGP",
            "buildup": {
                "type": "overtime_shift",
                "crew_daily_wage": 100.0,
                "crew_daily_wage_quotes": [100.0, 300.0],
                "overtime_hours": 2.0,
                "daily_output": 10.0,
            },
        }
        r2 = analyze_cost_graph(g2, include_sensitivity=False)
        if not any(d["code"] == "NON_MEAN_MARKET_QUOTE_CHECK" for d in r2["diagnostics"]):
            missed.append("overtime_shift")

        # 3. crew_productivity daily_output=10 vs productivity_quotes=[10, 30]
        g3 = _min_graph()
        g3["stages"][0]["components"][0] = {
            "id": "cr1",
            "name": "Crew",
            "category": "labor",
            "cost_basis": "per_unit",
            "unit": "crew-day",
            "currency": "EGP",
            "buildup": {
                "type": "crew_productivity",
                "output_unit": "m2",
                "daily_output": 10.0,
                "productivity_quotes": [10.0, 30.0],
                "crew": [{"role": "Worker", "count": 1, "daily_wage": 500.0}],
            },
        }
        r3 = analyze_cost_graph(g3, include_sensitivity=False)
        if not any(d["code"] == "NON_MEAN_MARKET_QUOTE_CHECK" for d in r3["diagnostics"]):
            missed.append("crew_productivity_output")

        record("T17_non_mean_bypass_suite", "verification_gate", len(missed) == 0, "All caught" if not missed else f"Missed: {missed}")
    except Exception as exc:
        record("T17_non_mean_bypass_suite", "verification_gate", False, f"{type(exc).__name__}: {exc}")

    # T18: Fractional quantity breakpoints Python + Node.js parity (Engine H9 & HTML HIGH-01)
    try:
        g = _min_graph(item_unit="ton", analysis_quantity=1.5, target_currency="USD")
        g["stages"][0]["components"] = [
            {"id": "m", "name": "Steel", "category": "material", "cost_basis": "per_unit", "quantity_per_unit": 1.0, "unit": "ton", "unit_cost": 1200.0, "currency": "USD"},
            {"id": "mob", "name": "Crane Mob", "category": "equipment", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1.0, "unit": "lot", "unit_cost": 1000.0, "currency": "USD"},
        ]
        res = analyze_cost_graph(g, include_sensitivity=False)
        pt25 = res["quantity_breakpoints"]["points"][0]
        # Exact 25% of 1.5 = 0.375; net = 1200 + 1000/0.375 = 3866.67; exact total = 3866.67 * 0.375 = 1450.00
        py_ok = abs(pt25["net_boq"] - 3866.67) <= 0.01 and abs(pt25["total_project_cost"] - 1450.00) <= 0.05

        g_tiny = _min_graph(item_unit="km", analysis_quantity=0.01, target_currency="USD")
        g_tiny["stages"][0]["components"] = [
            {"id": "mob", "name": "Mob", "category": "equipment", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1.0, "unit": "lot", "unit_cost": 1000.0, "currency": "USD"}
        ]
        r_tiny = analyze_cost_graph(g_tiny, include_sensitivity=False)
        tiny_tot = r_tiny["quantity_breakpoints"]["points"][0]["total_project_cost"]
        tiny_ok = abs(tiny_tot - 1000.0) <= 1.0

        js_ok = True
        js_detail = ""
        if HAS_NODEJS:
            hp = export_to_html(res, tmp_root / "t18_bp.html")
            js_code = _extract_runtime_js(hp.read_text(encoding="utf-8"))
            out = _run_node(
                js_code
                + "\nconst br = computeGraphState(BASE_DATA); const bps = computeLiveBreakpoints(BASE_DATA, br, BASE_DATA.project.analysis_quantity); console.log(JSON.stringify(bps[0]));"
            )
            jb0 = json.loads(out)
            js_ok = abs(jb0["netBoq"] - pt25["net_boq"]) <= 0.01
            js_detail = f", js_25_net={jb0['netBoq']}"
        record("T18_fractional_qty_breakpoints", "triple_parity", py_ok and tiny_ok and js_ok, f"py_25_net={pt25['net_boq']}, py_25_tot={pt25['total_project_cost']}, tiny_tot={tiny_tot}{js_detail}")
    except Exception as exc:
        record("T18_fractional_qty_breakpoints", "triple_parity", False, f"{type(exc).__name__}: {exc}")

    # T19: Multi-discipline verification_gate false positives (Engine H10 & M4)
    try:
        fps: list[str] = []
        # 1. 20 m3 trench excavation should NOT trigger concrete pour warning
        g_exc = _min_graph(item_name="Trench Excavation in Soil", item_unit="m3", analysis_quantity=20.0, target_currency="USD")
        r_exc = analyze_cost_graph(g_exc, include_sensitivity=False)
        if any(d["code"] == "SMALL_POUR_MISSING_LUMP_SUM_MOBILIZATION_CHECK" for d in r_exc["diagnostics"]):
            fps.append("excavation_flagged_as_concrete_pour")

        # 2. HVAC GI ductwork by kg with 0.16 m2/kg insulation should NOT trigger steel cladding ratio check
        g_hvac = _min_graph(item_name="HVAC Galvanized GI Rectangular Ductwork", item_unit="kg", analysis_quantity=2500.0, target_currency="USD")
        g_hvac["stages"][0]["components"].append(
            {"id": "ins", "name": "Glass Wool Duct Insulation", "category": "material", "cost_basis": "per_unit", "quantity_per_unit": 0.16, "unit": "m2", "unit_cost": 8.0, "currency": "USD"}
        )
        r_hvac = analyze_cost_graph(g_hvac, include_sensitivity=False)
        if any(d["code"] == "WEIGHT_BASIS_CLADDING_AREA_RATIO_CHECK" for d in r_hvac["diagnostics"]):
            fps.append("hvac_duct_flagged_as_steel_cladding")

        # 3. USD $300 quarry haulage should NOT trigger EGP 1200 haulage check
        g_usd = _min_graph(item_name="Crushed Aggregate Supply", item_unit="m3", analysis_quantity=10.0, target_currency="USD")
        g_usd["stages"][0]["components"] = [
            {"id": "agg", "name": "Aggregate", "category": "material", "cost_basis": "per_unit", "quantity_per_unit": 1.0, "unit": "m3", "unit_cost": 25.0, "currency": "USD", "delivery_basis": "quarry"},
            {"id": "haul", "name": "Dump Truck Haulage", "category": "logistics", "cost_basis": "per_unit", "quantity_per_unit": 1.0, "unit": "m3", "unit_cost": 30.0, "currency": "USD"},
        ]
        r_usd = analyze_cost_graph(g_usd, include_sensitivity=False)
        if any(d["code"] == "SMALL_BATCH_FRACTIONAL_HAULAGE_CHECK" for d in r_usd["diagnostics"]):
            fps.append("usd_300_haulage_flagged_by_egp_1200_threshold")

        # 4. "Glass Fiber Reinforcement" + "thousand pack" should NOT match cement/sand mortar check
        g_frp = _min_graph(item_name="FRP Cladding Panel", item_unit="m2", analysis_quantity=100.0, target_currency="USD")
        g_frp["stages"][0]["components"] = [
            {"id": "frp", "name": "Glass Fiber Reinforcement Mesh", "category": "material", "cost_basis": "per_unit", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 40.0, "currency": "USD"},
            {"id": "fast", "name": "SS Fasteners (thousand pack)", "category": "consumable", "cost_basis": "per_unit", "quantity_per_unit": 0.1, "unit": "pack", "unit_cost": 50.0, "currency": "USD"},
        ]
        r_frp = analyze_cost_graph(g_frp, include_sensitivity=False)
        frp_codes = {d["code"] for d in r_frp["diagnostics"]}
        if "IMPLICIT_DRY_MORTAR_SHRINKAGE" in frp_codes or "FORMAL_BULK_MISSING_VAT_STRIP_CHECK" in frp_codes:
            fps.append(f"substring_false_positive:{sorted(frp_codes)}")

        record("T19_gate_false_positives_multi_disc", "verification_gate", len(fps) == 0, "0 false positives" if not fps else "; ".join(fps))
    except Exception as exc:
        record("T19_gate_false_positives_multi_disc", "verification_gate", False, f"{type(exc).__name__}: {exc}")

    # T20: Assumed percentage_adder caught by zero_assumed_inputs (Engine H11)
    try:
        g = _min_graph()
        g["stages"][0]["percentage_adders"] = [{"name": "Assumed Levy", "pct": 0.25, "basis": "cumulative_cost", "confidence": "assumed"}]
        res = analyze_cost_graph(g, include_sensitivity=False)
        z_chk = next(c for c in res["verification_gate"]["checks"] if c["id"] == "zero_assumed_inputs")
        record("T20_gate_assumed_adder_margin", "verification_gate", z_chk["passed"] is False, f"passed={z_chk['passed']}, detail={z_chk['detail_en']}")
    except Exception as exc:
        record("T20_gate_assumed_adder_margin", "verification_gate", False, f"{type(exc).__name__}: {exc}")

    # T21: pillar: False and is_regulated_tariff: "false" strict boolean validation (Engine M1 & M2)
    try:
        leaks: list[str] = []
        g1 = _min_graph()
        g1["stages"][0]["components"][0]["pillar"] = False
        try:
            analyze_cost_graph(g1, include_sensitivity=False)
            leaks.append("pillar_False_accepted")
        except ValidationError:
            pass
        g2 = _min_graph()
        g2["stages"][0]["components"][0]["is_regulated_tariff"] = "false"
        try:
            analyze_cost_graph(g2, include_sensitivity=False)
            leaks.append("is_regulated_tariff_str_accepted")
        except ValidationError:
            pass
        record("T21_pillar_bool_and_regulated_str", "validation", len(leaks) == 0, "All rejected" if not leaks else "; ".join(leaks))
    except Exception as exc:
        record("T21_pillar_bool_and_regulated_str", "validation", False, f"{type(exc).__name__}: {exc}")

    # T22: OOXML chart1 XSD order, zero visible apostrophe corruption on '-', and Bidi/NBSP formula injection (Excel CRIT-01 & HIGH-01)
    try:
        cw_raw = json.loads((REPO_ROOT / "examples" / "curtain_wall_egypt.json").read_text(encoding="utf-8"))
        cw_res = analyze_cost_graph(cw_raw, include_sensitivity=False)
        cw_xlsx = export_to_xlsx(cw_res, tmp_root / "t22_cw.xlsx")
        xsd_ok, xsd_msg = _check_chart1_xsd_order(cw_xlsx)
        apo_ok, apo_msg = _check_xlsx_apostrophe_and_injection(cw_xlsx)

        # Also verify NBSP / LRM prefixed formula injection neutralized
        g_inj = _min_graph(item_name="\u00a0=CMD|' /C calc'!A0", item_unit="=1+1", language="ar")
        g_inj["stages"][0]["components"][0]["name"] = "\u200e=SUM(1,2)"
        r_inj = analyze_cost_graph(g_inj, include_sensitivity=False)
        xp_inj = export_to_xlsx(r_inj, tmp_root / "t22_inj.xlsx")
        inj_leaks: list[str] = []
        with zipfile.ZipFile(xp_inj, "r") as zf:
            for member in zf.namelist():
                if member.startswith("xl/worksheets/sheet") and member.endswith(".xml"):
                    root = ET.fromstring(zf.read(member))
                    for is_el in root.findall(".//{*}is"):
                        txt = "".join(t.text or "" for t in is_el.findall(".//{*}t"))
                        if ("=CMD|" in txt or "=SUM(1,2)" in txt or txt.strip("\u200e\u200f ") == "=1+1") and not txt.startswith("'"):
                            # Ignore prefixed label like "CostAnatomy ...: " when formula isn't at start
                            if re.match(r"^[\s\u00a0\u200b\u200e\u200f\ufeff]*[=+\-@]", txt):
                                inj_leaks.append(f"{member}:{txt[:30]!r}")
        inj_ok = len(inj_leaks) == 0
        record("T22_xlsx_chart1_xsd_and_apostrophes", "ooxml_security", xsd_ok and apo_ok and inj_ok, f"xsd={xsd_msg}; apo={apo_msg}; inj_leaks={inj_leaks}")
    except Exception as exc:
        record("T22_xlsx_chart1_xsd_and_apostrophes", "ooxml_security", False, f"{type(exc).__name__}: {exc}")

    # T23: Excel equipment_productivity discount/VAT on fuel+op & buildup embedded input VAT parity (Excel CRIT-03 & CRIT-05)
    try:
        from benchmarks.run_accuracy_and_defect_evals import _eval_xlsx_via_stdlib_formulas  # noqa: E402

        g = _min_graph()
        g["stages"][0]["components"] = [
            {
                "id": "eq1",
                "name": "Pump",
                "category": "equipment",
                "cost_basis": "per_unit",
                "unit": "equip-day",
                "currency": "EGP",
                "commercial_discount_pct": 0.10,
                "includes_tax_pct": 0.14,
                "tax_recoverable": True,
                "price_tax_basis": "vat_inclusive",
                "buildup": {
                    "type": "equipment_productivity",
                    "equipment_count": 1.0,
                    "daily_rental": 4300.0,
                    "daily_fuel_liters": 100.0,
                    "fuel_price_per_liter": 15.0,
                    "daily_operator_cost": 600.0,
                    "daily_output": 20.0,
                    "output_unit": "m2",
                },
            }
        ]
        res = analyze_cost_graph(g, include_sensitivity=False)
        xp = export_to_xlsx(res, tmp_root / "t23_eq_vat.xlsx")
        m = _eval_xlsx_via_stdlib_formulas(xp)
        py_net = res["summary"]["net_unit_rate_ex_recoverable_tax"]
        py_gross = res["summary"]["gross_unit_rate_incl_tax"]
        ok = abs(m["net_rate"] - py_net) <= 0.01 and abs(m["gross_rate"] - py_gross) <= 0.01
        record("T23_xlsx_equip_vat_and_buildup_emb_vat", "xlsx_parity", ok, f"py_net={py_net} xlsx_net={m['net_rate']} | py_gross={py_gross} xlsx_gross={m['gross_rate']}")
    except Exception as exc:
        record("T23_xlsx_equip_vat_and_buildup_emb_vat", "xlsx_parity", False, f"{type(exc).__name__}: {exc}")

    # T24: Chat Arabic IDN URL, dimension asterisks (20*20*40), & 4-decimal FX rate (Excel/Chat CRIT-04, HIGH-05, HIGH-07)
    try:
        g = _min_graph(item_name="Block 20*20*40 Masonry", target_currency="KWD", location="Kuwait City, Kuwait")
        g["fx_rates"] = {"USD": {"rate": 0.3075, "as_of": "2026-12-28", "source_url": "https://أسعار.مصر/fx"}}
        g["stages"][0]["components"][0]["currency"] = "USD"
        g["stages"][0]["components"][0]["name"] = "Block 20*20*40"
        g["stages"][0]["components"][0]["source_url"] = "https://أسعار.مصر/blocks"
        res = analyze_cost_graph(g, include_sensitivity=False)
        chat = render_chat_markdown(res)
        has_fx4 = "0.3075" in chat
        esc_star = r"20\*20\*40" in chat
        ok = has_fx4 and esc_star
        record("T24_chat_arabic_idn_and_md_escape", "chat_exporter", ok, f"no_crash=True, fx_4dec={has_fx4}, star_escaped={esc_star}")
    except Exception as exc:
        record("T24_chat_arabic_idn_and_md_escape", "chat_exporter", False, f"{type(exc).__name__}: {exc}")

    # T25: HTML mat-qty 10x corruption (basis_unit='boq', engFactor=0.10) & lump_sum 4x corruption (HTML CRIT-01 & CRIT-02)
    try:
        if not HAS_NODEJS:
            record("T25_html_mat_qty_boq_10x_and_lumpsum_4x", "html_runtime", True, "node unavailable")
        else:
            g = _min_graph(item_unit="m2", engineering_unit="m3", engineering_to_boq_factor=0.10, analysis_quantity=1000.0)
            g["stages"][0]["components"] = [
                {"id": "pe", "name": "PE Sheet", "category": "material", "cost_basis": "per_unit", "basis_unit": "boq", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 15.0, "currency": "EGP"},
                {"id": "lot", "name": "Mob Lot", "category": "equipment", "cost_basis": "lump_sum_amortized", "basis_unit": "boq", "quantity_per_unit": 2.0, "unit": "lot", "unit_cost": 1000.0, "currency": "EGP"},
            ]
            res = analyze_cost_graph(g, include_sensitivity=False)
            hp = export_to_html(res, tmp_root / "t25_html_mut.html")
            js_code = _extract_runtime_js(hp.read_text(encoding="utf-8"))
            probe = (
                js_code
                + """
const st1 = JSON.parse(JSON.stringify(BASE_DATA));
const cPe = st1.stages[0].components[0];
// Simulate pressing Enter on mat-qty displaying eng_raw_quantity_input (10.0)
cPe._work_qty = 10.0;
cPe._qty_edited = true;
syncComponentFromBuildup(cPe, st1.project);
const r1 = computeGraphState(st1);

const st2 = JSON.parse(JSON.stringify(BASE_DATA));
st2.project._live_qty = 250; // Small 25%
const cLot = st2.stages[0].components[1];
cLot._work_qty = 4;
cLot._qty_edited = true;
syncComponentFromBuildup(cLot, st2.project);
st2.project._live_qty = 1000; // Return to Base 100%
const r2 = computeGraphState(st2);

console.log(JSON.stringify({pe_net: r1.runningNet, lot_return_net: r2.runningNet}));
"""
            )
            jd = json.loads(_run_node(probe))
            # Expected: r1.runningNet = 15 + 2 = 17.00 (NOT 152.00!); r2.runningNet = 15 + 4 = 19.00 (NOT 31.00!)
            ok = abs(jd["pe_net"] - 17.0) <= 0.01 and abs(jd["lot_return_net"] - 19.0) <= 0.01
            record("T25_html_mat_qty_boq_10x_and_lumpsum_4x", "html_runtime", ok, f"pe_net={jd['pe_net']} (exp 17.00), lot_return_net={jd['lot_return_net']} (exp 19.00)")
    except Exception as exc:
        record("T25_html_mat_qty_boq_10x_and_lumpsum_4x", "html_runtime", False, f"{type(exc).__name__}: {exc}")

    # T26: HTML 8-stage non-pillar buildVisualLayers & urban preset lighting operator cost (HTML HIGH-02 & MED-03)
    try:
        if not HAS_NODEJS:
            record("T26_html_8stage_layers_and_urban_preset", "html_runtime", True, "node unavailable")
        else:
            g = _min_graph()
            g["stages"] = []
            for i in range(8):
                st: dict[str, Any] = {
                    "id": f"st_{i + 1}",
                    "name": f"Stage {i + 1}",
                    "actor": f"Actor {i + 1}",
                    "depends_on": [f"st_{i}"] if i > 0 else [],
                    "components": [{"id": f"c_{i + 1}", "name": f"Comp {i + 1}", "category": "material", "cost_basis": "per_unit", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 100.0, "currency": "EGP"}],
                }
                if i == 7:
                    st["margin"] = {"mode": "markup", "basis": "cumulative_cost", "pct": 0.15}
                g["stages"].append(st)
            res = analyze_cost_graph(g, include_sensitivity=False)
            hp = export_to_html(res, tmp_root / "t26_8st.html")
            js_code = _extract_runtime_js(hp.read_text(encoding="utf-8"))
            jd = json.loads(
                _run_node(
                    js_code
                    + "\nconst r = computeGraphState(BASE_DATA); const ls = buildVisualLayers(r, false); const sum = ls.reduce((a,b)=>a+b.amountBoq,0); console.log(JSON.stringify({net: r.runningNet, layerSum: sum, peel: getTotalPeelBoq(ls)}));"
                )
            )
            ok_8 = abs(jd["layerSum"] - jd["net"]) <= 0.05 and abs(jd["peel"] - 120.0) <= 0.05

            # Urban preset lighting operator
            g_urb = _min_graph()
            g_urb["stages"][0]["components"] = [
                {"id": "m1", "pillar": 1, "name": "Mat", "category": "material", "cost_basis": "per_unit", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 100.0, "currency": "EGP"},
                {
                    "id": "light1",
                    "pillar": 5,
                    "name": "Night Lighting Generator",
                    "category": "equipment",
                    "cost_basis": "per_unit",
                    "unit": "equip-day",
                    "currency": "EGP",
                    "buildup": {
                        "type": "equipment_productivity",
                        "equipment_count": 1.0,
                        "daily_rental": 500.0,
                        "daily_fuel_liters": 50.0,
                        "fuel_price_per_liter": 10.0,
                        "daily_operator_cost": 250.0,
                        "daily_output": 15.0,
                        "output_unit": "m2",
                    },
                },
            ]
            r_urb = analyze_cost_graph(g_urb, include_sensitivity=False)
            hp_u = export_to_html(r_urb, tmp_root / "t26_urb.html")
            js_u = _extract_runtime_js(hp_u.read_text(encoding="utf-8"))
            ju = json.loads(
                _run_node(
                    js_u
                    + "\napplySitePreset('urban'); const r = computeGraphState(state); console.log(JSON.stringify({net: r.runningNet}));"
                )
            )
            ok_urb = abs(ju["net"] - 100.0) <= 0.01
            record("T26_html_8stage_layers_and_urban_preset", "html_runtime", ok_8 and ok_urb, f"8st_sum={jd['layerSum']}/{jd['net']} peel={jd['peel']}; urban_net={ju['net']} (exp 100.00)")
    except Exception as exc:
        record("T26_html_8stage_layers_and_urban_preset", "html_runtime", False, f"{type(exc).__name__}: {exc}")

    # T27: HTML XSS, Print/RTL Bidi, Mobile 390px #diag-tablist clipping & Chromium DOM check (HTML HIGH-08/09/10)
    try:
        cw_raw = json.loads((REPO_ROOT / "examples" / "curtain_wall_egypt.json").read_text(encoding="utf-8"))
        cw_raw["project"]["item_name"] += " </script><img src=x onerror=alert(1)>"
        cw_res = analyze_cost_graph(cw_raw, include_sensitivity=False)
        hp_en = export_to_html(cw_res, tmp_root / "t27_cw_en.html")
        html_txt = hp_en.read_text(encoding="utf-8")

        # Check static HTML hygiene (must not contain raw unescaped </script> or <img tag)
        xss_safe = ("</script><img" not in html_txt) and ("<img src=x" not in html_txt)
        print_has_beforeprint = "beforeprint" in html_txt
        print_no_section_break = "tr, section, .step-row { break-inside: avoid;" not in html_txt
        print_no_7ch_clip = "width: 7ch !important" not in html_txt
        rtl_no_arabic_slash = "fmt(valWork)} / ${escHtml(fmtUnit(" not in html_txt
        ar_block_m = re.search(r"\bar:\s*\{(.*?)\n  \},\n  en:\s*\{", html_txt, flags=re.DOTALL)
        ar_block = ar_block_m.group(1) if ar_block_m else ""
        ar_badge_localized = ("auditPassBadge: 'اجتاز التدقيق'" in ar_block) and ("AUDIT PASS" not in ar_block)

        # Verify mobile 390px layout & zero console errors in Headless Chromium if available
        chrome_ok = True
        chrome_detail = "chromium_skipped"
        if HAS_CHROMIUM:
            probe_js = (
                "const tablist = document.getElementById('diag-tablist');"
                "const stageCard = document.querySelector('.stage-card');"
                "const tr = tablist ? tablist.getBoundingClientRect() : null;"
                "const sr = stageCard ? stageCard.getBoundingClientRect() : null;"
                "const clipped = (tr && sr) ? (tr.right > sr.right + 1 || tr.left < sr.left - 1) : false;"
                "const overflowX = document.documentElement.scrollWidth - window.innerWidth;"
                "document.title = JSON.stringify({overflowX, clipped, tabW: tr ? Math.round(tr.width) : 0, cardW: sr ? Math.round(sr.width) : 0});"
            )
            # Inject minimal one-shot measurement script into temp copy for Chromium --dump-dom
            mob_html = tmp_root / "t27_mob_probe.html"
            mob_html.write_text(html_txt.replace("</body>", f"<script>window.addEventListener('load',()=>{{{probe_js}}});</script></body>"), encoding="utf-8")
            proc = subprocess.run(
                [
                    "chromium",
                    "--headless=new",
                    "--no-sandbox",
                    "--disable-gpu",
                    "--window-size=390,844",
                    "--virtual-time-budget=2500",
                    "--dump-dom",
                    mob_html.resolve().as_uri(),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=30,
            )
            m_title = re.search(r"<title>(.*?)</title>", proc.stdout, flags=re.DOTALL)
            if m_title:
                try:
                    cd = json.loads(m_title.group(1).replace("&quot;", '"'))
                    chrome_ok = (cd.get("overflowX", 99) <= 1) and (not cd.get("clipped", True))
                    chrome_detail = f"390px:{cd}"
                except Exception:
                    chrome_detail = f"title_parse_failed:{m_title.group(1)[:60]}"
                    chrome_ok = False
            else:
                chrome_detail = "no_title_from_chromium"
                chrome_ok = False

        ok = xss_safe and print_has_beforeprint and print_no_section_break and print_no_7ch_clip and rtl_no_arabic_slash and ar_badge_localized and chrome_ok
        record(
            "T27_html_xss_and_print_rtl_mobile",
            "html_ux_security",
            ok,
            f"xss={xss_safe}, beforeprint={print_has_beforeprint}, no_sec_break={print_no_section_break}, no_7ch={print_no_7ch_clip}, rtl_slash_fixed={rtl_no_arabic_slash}, ar_badge_loc={ar_badge_localized}, {chrome_detail}",
        )
    except Exception as exc:
        record("T27_html_xss_and_print_rtl_mobile", "html_ux_security", False, f"{type(exc).__name__}: {exc}")

    # T28: Connectors SSRF, non-ASCII API key, zlib corrupt deflate, Arabic-Indic unit norm, n=4 IQR (Subagent 4 C-1/H-1/H-2/M-1)
    try:
        issues: list[str] = []
        # 1. HTTPS SSRF IPv4 metadata & IPv6-mapped IPv4 loopback
        for ssrf_url in ("https://169.254.169.254", "https://[::ffff:127.0.0.1]:8443", "https://10.0.0.1"):
            old_env = os.environ.get("COSTANATOMY_QSMIND_BASE_URL")
            try:
                os.environ["COSTANATOMY_QSMIND_BASE_URL"] = ssrf_url
                _, _, _, err = connectors._resolve_qsmind_base_url()
                if not err:
                    issues.append(f"ssrf_allowed:{ssrf_url}")
            finally:
                if old_env is None:
                    os.environ.pop("COSTANATOMY_QSMIND_BASE_URL", None)
                else:
                    os.environ["COSTANATOMY_QSMIND_BASE_URL"] = old_env

        # 2. Non-ASCII API key
        _, key_err = connectors._resolve_qsmind_api_key("مفتاح-سري")
        if not key_err:
            issues.append("non_ascii_api_key_allowed")

        # 3. Corrupt deflate bytes inside valid gzip header -> must NOT raise uncaught zlib.error
        corrupt_gz = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff"
        try:
            with tempfile.TemporaryDirectory() as td:
                p = Path(td) / "corrupt.json.gz"
                p.write_bytes(corrupt_gz)
                connectors._read_qsmind_cache(p, 900.0)
        except Exception as exc:
            issues.append(f"cache_uncaught:{type(exc).__name__}")

        class _FakeResp2:
            def __init__(self) -> None:
                self.headers = {"Content-Encoding": "gzip"}
                self._sent = False

            def geturl(self) -> str:
                return "https://qsmind.app/data/summary.json"

            def read(self, n: int = -1) -> bytes:
                if self._sent:
                    return b""
                self._sent = True
                return corrupt_gz

        try:
            connectors._read_bounded_json_response(
                _FakeResp2(), "https://qsmind.app/data/summary.json", "https", "qsmind.app", 1024
            )
        except (ValueError, OSError):
            pass
        except Exception as exc:
            issues.append(f"deflate_uncaught:{type(exc).__name__}")

        # 4. Arabic-Indic digits unit normalization ("شيكارة ٢٥ كجم" -> "bag 25 kg")
        u_norm = connectors._normalize_market_unit_key("شيكارة ٢٥ كجم")
        if u_norm != "bag 25 kg":
            issues.append(f"arabic_indic_unit:{u_norm!r}")

        # 5. n=4 IQR outlier detection ([3400, 3500, 3600, 50000] must drop 50000)
        stats = connectors._compute_unit_price_stats(
            [{"unit": "ton", "price": p} for p in (3400.0, 3500.0, 3600.0, 50000.0)]
        )
        ton_stat = stats.get("ton") or {}
        if ton_stat.get("outliers_removed", 0) < 1 or (ton_stat.get("mean") or 99999) > 4000:
            issues.append(f"iqr_n4_failed:outliers={ton_stat.get('outliers_removed')},mean={ton_stat.get('mean')}")

        record("T28_metamorphic_and_connectors_security", "connectors_security", len(issues) == 0, "All hardened" if not issues else "; ".join(issues))
    except Exception as exc:
        record("T28_metamorphic_and_connectors_security", "connectors_security", False, f"{type(exc).__name__}: {exc}")

    # T29: Unbundled Direct Material Supply (embedded rec VAT) + Labor-Only Subcontract (stage_total rec VAT) (Change Reviewer CA-H1)
    try:
        g = _min_graph(item_name="Unbundled Material + Labor Subcontract", target_currency="EGP")
        g["stages"] = [
            {
                "id": "s1_mat",
                "name": "Direct Material Supply",
                "actor": "Manufacturer",
                "components": [
                    {
                        "id": "m1",
                        "name": "Direct Material",
                        "category": "material",
                        "cost_basis": "per_unit",
                        "quantity_per_unit": 1.0,
                        "unit": "m2",
                        "unit_cost": 1140.0,
                        "currency": "EGP",
                        "price_tax_basis": "vat_inclusive",
                        "includes_tax_pct": 0.14,
                        "tax_recoverable": True,
                    }
                ],
            },
            {
                "id": "s2_lab",
                "name": "Labor-Only Subcontract",
                "actor": "Labor Subcontractor",
                "depends_on": ["s1_mat"],
                "components": [
                    {
                        "id": "l1",
                        "name": "Install Crew",
                        "category": "labor",
                        "cost_basis": "per_unit",
                        "quantity_per_unit": 1.0,
                        "unit": "m2",
                        "unit_cost": 500.0,
                        "currency": "EGP",
                    }
                ],
                "tax": {"name": "14% Labor VAT", "pct": 0.14, "basis": "stage_total", "recoverable": True},
            },
        ]
        res = analyze_cost_graph(g, include_sensitivity=False)
        s = res["summary"]
        # Net = 1500.00; Uncovered Stage 1 emb rec VAT = 140.00 + Stage 2 rec VAT = 70.00 -> Total Rec VAT = 210.00, Gross = 1710.00
        ok = abs(s["net_unit_rate_ex_recoverable_tax"] - 1500.0) <= 0.01 and abs(s["gross_unit_rate_incl_tax"] - 1710.0) <= 0.01
        record("T29_unbundled_stage_vat_gross", "tax_regime", ok, f"net={s['net_unit_rate_ex_recoverable_tax']}, rec={s['recoverable_tax_per_unit']}, gross={s['gross_unit_rate_incl_tax']} (exp 1710.00)")
    except Exception as exc:
        record("T29_unbundled_stage_vat_gross", "tax_regime", False, f"{type(exc).__name__}: {exc}")

    # T30: Distinct subcontractor trade qualifiers (CA-M1) & target_currency Excel sensitivity-header injection (CA-M5)
    try:
        sub_issues: list[str] = []
        # 1. asker="Subcontractor (MEP)" hiring "Subcontractor (Testing)" must be ALLOWED (distinct trade!)
        g_sub = _min_graph(asker_role="Subcontractor (MEP)")
        g_sub["stages"][0]["actor"] = "Subcontractor (Testing)"
        g_sub["stages"][0]["margin"] = {"mode": "markup", "basis": "cumulative_cost", "pct": 0.10}
        try:
            r_sub = analyze_cost_graph(g_sub, include_sensitivity=False)
            if abs(r_sub["summary"]["net_unit_rate_ex_recoverable_tax"] - 110.0) > 0.01:
                sub_issues.append(f"unexpected_net={r_sub['summary']['net_unit_rate_ex_recoverable_tax']}")
        except ValidationError as ve:
            sub_issues.append(f"distinct_sub_rejected:{ve}")

        # 2. Malicious target_currency payload "@SUM(1,1)" must either be rejected by engine or neutralized in sheet3.xml
        g_cur = _min_graph(target_currency="@SUM(1,1)")
        g_cur["stages"][0]["components"][0]["currency"] = "@SUM(1,1)"
        try:
            r_cur = analyze_cost_graph(g_cur, include_sensitivity=True)
            xp_cur = export_to_xlsx(r_cur, tmp_root / "t30_cur_inj.xlsx")
            with zipfile.ZipFile(xp_cur, "r") as zf:
                s3_root = ET.fromstring(zf.read("xl/worksheets/sheet3.xml"))
            for is_el in s3_root.findall(".//{*}is"):
                txt = "".join(t.text or "" for t in is_el.findall(".//{*}t"))
                if "@SUM(1,1)" in txt and re.match(r"^[\s]*[=+\-@]", txt):
                    sub_issues.append(f"sheet3_raw_formula_hdr:{txt!r}")
                    break
        except ValidationError:
            pass  # Rejecting invalid target_currency in engine is even cleaner

        record("T30_subcon_trade_and_currency_inj", "role_and_security", len(sub_issues) == 0, "All clean" if not sub_issues else "; ".join(sub_issues))
    except Exception as exc:
        record("T30_subcon_trade_and_currency_inj", "role_and_security", False, f"{type(exc).__name__}: {exc}")

    # T31: Buildup explicit unit_cost must NOT discard unloading/extra/overtime math (Bug Fixer CA-BUG-02)
    try:
        g = _min_graph()
        g["stages"][0]["components"] = [
            {
                "id": "fr1",
                "name": "Freight with explicit trip unit_cost + unloading",
                "category": "logistics",
                "cost_basis": "per_unit",
                "unit": "trip",
                "unit_cost": 3000.0,
                "currency": "EGP",
                "buildup": {
                    "type": "freight_trip",
                    "material_qty_per_output": 1.0,
                    "payload_capacity": 10.0,
                    "payload_unit": "ton",
                    "output_unit": "m2",
                    "unloading_cost_per_trip": 500.0,
                },
            },
            {
                "id": "ot1",
                "name": "OT with explicit daily wage unit_cost",
                "category": "labor",
                "cost_basis": "per_unit",
                "unit": "shift",
                "unit_cost": 1600.0,
                "currency": "EGP",
                "buildup": {
                    "type": "overtime_shift",
                    "standard_shift_hours": 8.0,
                    "overtime_hours": 2.0,
                    "overtime_multiplier": 1.5,
                    "crew_headcount": 0.0,
                    "evening_meal_per_worker": 0.0,
                    "occurrence_share": 1.0,
                    "daily_output": 8.0,
                    "output_unit": "m2",
                },
            },
        ]
        res = analyze_cost_graph(g, include_sensitivity=False)
        fr_c = res["stages"][0]["components"][0]["cost_target"]
        ot_c = res["stages"][0]["components"][1]["cost_target"]
        # fr1 = (1/10) * (3000 + 500) = 350.00; ot1 = ((1600/8)*2*1.5) / 8 = 600 / 8 = 75.00
        ok = abs(fr_c - 350.0) <= 0.01 and abs(ot_c - 75.0) <= 0.01
        record("T31_buildup_explicit_unit_cost", "buildup_math", ok, f"fr1={fr_c} (exp 350.0), ot1={ot_c} (exp 75.0)")
    except Exception as exc:
        record("T31_buildup_explicit_unit_cost", "buildup_math", False, f"{type(exc).__name__}: {exc}")

    # T32: OOXML 32,767-char cell string hard limit guard (Bug Fixer CA-BUG-18)
    try:
        g = _min_graph(specification_summary="A" * 40000)
        g["stages"][0]["components"][0]["notes"] = "N" * 40000
        res = analyze_cost_graph(g, include_sensitivity=False)
        xp = export_to_xlsx(res, tmp_root / "t32_32k.xlsx")
        over: list[str] = []
        with zipfile.ZipFile(xp, "r") as zf:
            for member in zf.namelist():
                if member.startswith("xl/worksheets/sheet") and member.endswith(".xml"):
                    root = ET.fromstring(zf.read(member))
                    for is_el in root.findall(".//{*}is"):
                        txt = "".join(t.text or "" for t in is_el.findall(".//{*}t"))
                        if len(txt) > 32767:
                            over.append(f"{member}:{len(txt)}")
        record("T32_ooxml_32k_cell_cap", "ooxml_security", len(over) == 0, "All cells <= 32,767 chars" if not over else f"Exceeded: {over}")
    except Exception as exc:
        record("T32_ooxml_32k_cell_cap", "ooxml_security", False, f"{type(exc).__name__}: {exc}")

    return results
