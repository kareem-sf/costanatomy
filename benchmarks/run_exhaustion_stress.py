#!/usr/bin/env python3
"""Brutal Exhaustion, Differential Fuzzing (10,000+ Cost Graphs), Quad-Surface 0.00-Minor-Unit Parity,
Extreme Scale (1,000 & 2,000 Stages / 10,000 Components), 16-Thread Contention, and Chaos Torture Suite
for CostAnatomy v0.0.1.

100% Python 3.10+ Standard Library imports (zero third-party runtime dependencies).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import copy
import gzip
import http.server
import io
import json
import math
import os
import random
import re
import resource
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from costanatomy import _backend, connectors  # noqa: E402
from costanatomy._buildup import CURRENCY_DECIMALS  # noqa: E402
from costanatomy.engine import ValidationError, analyze_cost_graph, load_and_analyze  # noqa: E402
from costanatomy.export_chat import render_chat_markdown  # noqa: E402
from costanatomy.export_html import export_to_html  # noqa: E402
from costanatomy.export_xlsx import export_to_xlsx  # noqa: E402

HAS_NODEJS = shutil.which("node") is not None
HAS_LIBREOFFICE = shutil.which("libreoffice") is not None

CURRENCIES_9 = ("JPY", "VND", "EGP", "SAR", "AED", "USD", "KWD", "BHD", "OMR")
ASKER_ROLES_4 = (
    "Main Contractor",
    "Specialist Subcontractor (MEP)",
    "Owner / Developer",
    "Manufacturer / Fabricator",
)
DEPTH_LEVELS_3 = (
    "L1_TRADE_EXECUTION",
    "L2_SUPPLY_AND_SHOP",
    "L3_DEEP_RAW",
)
BUILDUP_TYPES_6 = (
    "crew_productivity",
    "equipment_productivity",
    "freight_trip",
    "reuses",
    "worker_allowance",
    "overtime_shift",
)
EXCEL_ERROR_TOKENS = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "Err:")


def _peak_rss_mb() -> float:
    """Return peak resident set size in MiB across Linux/macOS."""
    status_p = Path("/proc/self/status")
    if status_p.is_file():
        try:
            txt = status_p.read_text(encoding="utf-8")
            m = re.search(r"^VmHWM:\s+(\d+)\s+kB", txt, flags=re.MULTILINE)
            if m:
                return int(m.group(1)) / 1024.0
        except OSError:
            pass_val = 0.0
            _ = pass_val
    ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return float(ru) / (1024.0 * 1024.0)
    return float(ru) / 1024.0


def _minor_unit_tol(currency: str) -> float:
    dec = CURRENCY_DECIMALS.get(currency.upper(), 2)
    return 0.5 * (10.0 ** (-dec - 2))


def _assert_zero_minor_drift(label: str, cur: str, a: float, b: float, decimals_override: int | None = None) -> None:
    dec = decimals_override if decimals_override is not None else CURRENCY_DECIMALS.get(cur.upper(), 2)
    q = Decimal("1").scaleb(-int(dec))
    da = Decimal(str(round(float(a), dec))).quantize(q)
    db = Decimal(str(round(float(b), dec))).quantize(q)
    if da != db:
        raise AssertionError(f"Minor-unit drift on {label} ({cur}, dec={dec}): {da} != {db} (raw {a} vs {b})")


def _random_quantity(rng: random.Random) -> float:
    bucket = rng.randint(0, 4)
    if bucket == 0:
        return round(rng.uniform(0.0001, 0.05), 4)
    if bucket == 1:
        return round(rng.uniform(0.1, 25.0), 3)
    if bucket == 2:
        return round(rng.uniform(25.0, 5000.0), 2)
    if bucket == 3:
        return float(rng.randint(5000, 500_000))
    return float(rng.randint(500_000, 50_000_000))


def _build_random_component(
    rng: random.Random,
    stage_idx: int,
    comp_idx: int,
    btype_choice: str,
    fx_Pool: list[str],
    target_cur: str,
    has_eng_unit: bool,
    fiscal_regime: int = 1,
) -> dict[str, Any]:
    cid = f"c_{stage_idx}_{comp_idx}"
    cur = rng.choice(fx_Pool)
    disc = round(rng.choice((0.0, 0.0, 0.025, 0.05, 0.10)), 4)
    inc_tax = 0.0
    tax_rec = True
    tax_basis = "ex_vat"
    if fiscal_regime == 1 and rng.random() < 0.45:
        inc_tax = 0.14
        tax_rec = True
        tax_basis = "vat_inclusive"
    elif fiscal_regime == 2 and rng.random() < 0.45:
        inc_tax = 0.05
        tax_rec = False
        tax_basis = "vat_inclusive"
    losses = [] if rng.random() < 0.45 else [round(rng.uniform(0.01, 0.12), 4)]
    if losses and rng.random() < 0.35:
        losses.append(round(rng.uniform(0.01, 0.08), 4))
    loss_mode = "compounding" if rng.random() < 0.6 else "additive"
    basis_u = "engineering" if (has_eng_unit and rng.random() < 0.4) else "boq"
    conf = rng.choice(("verified_quote", "official_index", "benchmark", "assumed"))

    base: dict[str, Any] = {
        "id": cid,
        "name": f"Comp {stage_idx}.{comp_idx}",
        "currency": cur,
        "basis_unit": basis_u,
        "commercial_discount_pct": disc,
        "includes_tax_pct": inc_tax,
        "tax_recoverable": tax_rec,
        "price_tax_basis": tax_basis,
        "losses_pct": losses,
        "loss_mode": loss_mode,
        "confidence": conf,
        "pillar": ((stage_idx + comp_idx) % 5) + 1,
    }
    if conf in ("verified_quote", "official_index"):
        base["source_url"] = f"https://example.com/q/{stage_idx}/{comp_idx}"
        base["as_of"] = "2026-12-28"

    scale = 100.0 if CURRENCY_DECIMALS.get(cur, 2) == 0 else (0.25 if CURRENCY_DECIMALS.get(cur, 2) == 3 else 1.0)

    if btype_choice == "per_unit":
        base["category"] = rng.choice(("material", "consumable", "logistics"))
        base["cost_basis"] = "per_unit"
        base["unit"] = "kg"
        base["quantity_per_unit"] = round(rng.uniform(0.05, 18.0), 4)
        if rng.random() < 0.4:
            q1 = round(rng.uniform(8.0, 240.0) * scale, 3)
            q2 = round(q1 * rng.uniform(1.02, 1.18), 3)
            base["market_quotes"] = [q1, q2]
        else:
            base["unit_cost"] = round(rng.uniform(5.0, 450.0) * scale, 3)
        return base

    if btype_choice == "lump_sum_amortized":
        base["category"] = "equipment"
        base["cost_basis"] = "lump_sum_amortized"
        base["unit"] = "lot"
        base["quantity_per_unit"] = 1.0
        base["unit_cost"] = round(rng.uniform(250.0, 25000.0) * scale, 2)
        base["losses_pct"] = []
        return base

    if btype_choice == "crew_productivity":
        base["category"] = "labor"
        base["unit"] = "crew-day"
        paid_h = 8.0
        net_h = round(rng.uniform(5.5, 7.5), 2)
        w1 = round(rng.uniform(40.0, 180.0) * scale, 2)
        w2 = round(rng.uniform(25.0, 110.0) * scale, 2)
        base["buildup"] = {
            "type": "crew_productivity",
            "daily_output": round(rng.uniform(4.0, 65.0), 2),
            "output_unit": "m2",
            "site_hours": {
                "paid_shift_hours": paid_h,
                "net_productive_hours": net_h,
            },
            "crew": [
                {"role": "Skilled", "count": float(rng.randint(1, 3)), "market_quotes": [w1, round(w1 * 1.1, 2)]},
                {"role": "Helper", "count": float(rng.randint(1, 4)), "daily_wage": w2},
            ],
        }
        return base

    if btype_choice == "equipment_productivity":
        base["category"] = "equipment"
        base["unit"] = "equip-day"
        r1 = round(rng.uniform(120.0, 900.0) * scale, 2)
        base["buildup"] = {
            "type": "equipment_productivity",
            "daily_output": round(rng.uniform(10.0, 180.0), 2),
            "output_unit": "m2",
            "equipment_count": float(rng.randint(1, 2)),
            "market_quotes": [r1, round(r1 * 1.08, 2)],
            "daily_fuel_liters": round(rng.uniform(15.0, 65.0), 2),
            "fuel_price_per_liter": round(rng.uniform(0.6, 1.8) * scale, 3),
            "daily_operator_cost": round(rng.uniform(20.0, 80.0) * scale, 2),
            "site_factor": round(rng.uniform(1.0, 1.25), 3),
        }
        return base

    if btype_choice == "freight_trip":
        base["category"] = "logistics"
        base["unit"] = "trip"
        t1 = round(rng.uniform(150.0, 1200.0) * scale, 2)
        trip_quote_key = "trip_cost_quotes" if rng.random() < 0.5 else "market_quotes"
        base["buildup"] = {
            "type": "freight_trip",
            "material_qty_per_output": round(rng.uniform(0.15, 3.2), 3),
            "payload_capacity": round(rng.uniform(8.0, 32.0), 2),
            trip_quote_key: [t1, round(t1 * 1.12, 2)],
            "unloading_cost_per_trip": round(rng.uniform(0.0, 95.0) * scale, 2),
            "output_unit": "m2",
        }
        return base

    if btype_choice == "reuses":
        base["category"] = "consumable"
        base["unit"] = "m2"
        p1 = round(rng.uniform(35.0, 380.0) * scale, 2)
        base["market_quotes"] = [p1, round(p1 * 1.06, 2)]
        base["buildup"] = {
            "type": "reuses",
            "material_qty_per_use": round(rng.uniform(0.2, 2.4), 3),
            "reuses_count": float(rng.randint(2, 14)),
            "output_unit": "m2",
        }
        return base

    if btype_choice == "worker_allowance":
        base["category"] = "labor"
        base["unit"] = "month"
        per1 = round(rng.uniform(200.0, 1600.0) * scale, 2)
        base["buildup"] = {
            "type": "worker_allowance",
            "allowance_kind": rng.choice(("housing", "transport", "subsistence", "ppe_tools")),
            "crew_headcount": float(rng.randint(2, 8)),
            "daily_output": round(rng.uniform(6.0, 50.0), 2),
            "workers_shared": float(rng.randint(2, 6)),
            "days_per_period": 26.0,
            "period_cost_quotes": [per1, round(per1 * 1.1, 2)],
            "extra_period_cost": round(rng.uniform(10.0, 80.0) * scale, 2),
            "site_factor": round(rng.uniform(1.0, 1.2), 3),
            "output_unit": "m2",
        }
        return base

    # overtime_shift
    base["category"] = "labor"
    base["unit"] = "shift"
    wg = round(rng.uniform(80.0, 350.0) * scale, 2)
    base["buildup"] = {
        "type": "overtime_shift",
        "crew_daily_wage": wg,
        "standard_shift_hours": 8.0,
        "overtime_hours": round(rng.uniform(0.5, 3.0), 2),
        "overtime_multiplier": rng.choice((1.35, 1.5, 1.75)),
        "crew_headcount": float(rng.randint(2, 6)),
        "evening_meal_per_worker": round(rng.uniform(0.0, 12.0) * scale, 2),
        "occurrence_share": round(rng.uniform(0.15, 1.0), 2),
        "daily_output": round(rng.uniform(5.0, 45.0), 2),
        "output_unit": "m2",
    }
    return base


def _generate_random_graph(case_idx: int, rng: random.Random) -> dict[str, Any]:
    target_cur = CURRENCIES_9[case_idx % len(CURRENCIES_9)]
    asker_role = ASKER_ROLES_4[(case_idx // len(CURRENCIES_9)) % len(ASKER_ROLES_4)]
    depth = DEPTH_LEVELS_3[(case_idx // (len(CURRENCIES_9) * len(ASKER_ROLES_4))) % len(DEPTH_LEVELS_3)]
    is_ar = (case_idx % 5 == 0)

    has_eng = (case_idx % 3 == 0)
    eng_factor = round(rng.choice((0.1, 0.25, 0.5, 1.0, 1.25, 2.5)), 4) if has_eng else 1.0
    qty = _random_quantity(rng)
    fiscal_regime = case_idx % 3

    fx_rates: dict[str, Any] = {}
    fx_pool = [target_cur]
    for fcur, base_usd in (("USD", 1.0), ("EUR", 1.08)):
        if fcur != target_cur and rng.random() < 0.55:
            t_dec = CURRENCY_DECIMALS.get(target_cur, 2)
            if t_dec == 0:
                rate = round(rng.uniform(135.0, 24000.0) * base_usd, 2)
            elif t_dec == 3:
                rate = round(rng.uniform(0.30, 0.39) * base_usd, 4)
            else:
                rate = round(rng.uniform(3.65, 52.0) * base_usd, 4)
            fx_rates[fcur] = {"rate": rate, "as_of": "2026-12-28", "source_url": "https://example.com/fx"}
            fx_pool.append(fcur)

    num_stages = rng.randint(1, 4)
    all_btypes = (*BUILDUP_TYPES_6, "per_unit", "lump_sum_amortized")
    stages: list[dict[str, Any]] = []

    # Distinct upstream actors guaranteed never to collide with asker_role
    upstream_actors = [
        "Raw Mineral Supplier",
        "Regional Industrial Distributor",
        "Certified Testing Lab",
        "Facade & Cladding Subcontractor",
    ]
    for s_idx in range(num_stages):
        sid = f"st_{s_idx + 1}"
        actor = upstream_actors[s_idx % len(upstream_actors)]
        st_type = "site_execution" if s_idx == num_stages - 1 else "material_supply"
        n_comps = rng.randint(1, 3)
        comps: list[dict[str, Any]] = []
        for c_idx in range(n_comps):
            bt = all_btypes[(case_idx + s_idx * 3 + c_idx) % len(all_btypes)]
            comps.append(_build_random_component(rng, s_idx, c_idx, bt, fx_pool, target_cur, has_eng, fiscal_regime))

        st_obj: dict[str, Any] = {
            "id": sid,
            "name": f"مرحلة {s_idx + 1}" if is_ar else f"Stage {s_idx + 1}",
            "actor": actor,
            "stage_type": st_type,
            "depends_on": [f"st_{s_idx}"] if s_idx > 0 else [],
            "components": comps,
        }
        if rng.random() < 0.55:
            st_obj["percentage_adders"] = [
                {
                    "name": "Site Handling",
                    "pct": round(rng.uniform(0.01, 0.08), 4),
                    "basis": rng.choice(("stage_direct", "stage_total", "cumulative_cost")),
                    "pillar": 5,
                }
            ]
        if rng.random() < 0.65:
            st_obj["margin"] = {
                "label": "Trade Margin",
                "mode": rng.choice(("markup", "margin")),
                "basis": rng.choice(("stage_direct", "stage_total", "cumulative_cost")),
                "pct": round(rng.uniform(0.04, 0.22), 4),
                "pillar": 6,
            }
        if s_idx == num_stages - 1 and fiscal_regime in (1, 2) and rng.random() < 0.70:
            rec_flag = (fiscal_regime == 1)
            st_obj["taxes"] = [
                {
                    "name": "VAT" if rec_flag else "Statutory Levy",
                    "pct": 0.14 if rec_flag else 0.05,
                    "basis": rng.choice(("stage_total", "cumulative_cost")),
                    "recoverable": rec_flag,
                }
            ]
        stages.append(st_obj)

    proj: dict[str, Any] = {
        "item_name": f"بند اختبار استنزاف #{case_idx}" if is_ar else f"Exhaustion Stress Item #{case_idx}",
        "asker_role": asker_role,
        "item_unit": "m2",
        "engineering_unit": "m3" if has_eng else "m2",
        "engineering_to_boq_factor": eng_factor,
        "analysis_quantity": qty,
        "target_currency": target_cur,
        "depth_level": depth,
        "location": "القاهرة" if is_ar else "Cairo",
        "analysis_date": "2026-12-28",
        "direct_labor_social_insurance_pct": 0.1875 if rng.random() < 0.5 else 0.0,
    }
    return {"schema_version": "1.0", "project": proj, "fx_rates": fx_rates, "stages": stages}


def _extract_js_runtime_code() -> str:
    """Extract embedded 24-decimal BigInt JS runtime directly from a real export_to_html output."""
    probe_graph = {
        "project": {"item_name": "JS Runtime Probe", "item_unit": "m2", "target_currency": "USD"},
        "stages": [{"id": "s1", "name": "S1", "actor": "Supplier", "components": [{"id": "c1", "name": "C1", "unit_cost": 10.0}]}],
    }
    res = analyze_cost_graph(probe_graph, include_sensitivity=False)
    with tempfile.TemporaryDirectory() as td:
        hp = export_to_html(res, Path(td) / "probe.html")
        txt = hp.read_text(encoding="utf-8")
    m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', txt, flags=re.DOTALL)
    if not m:
        raise RuntimeError("Missing <script id='costanatomy-runtime'> in generated HTML.")
    return m.group(1)


def _eval_js_bigint_batch(js_runtime: str, evaluated_results: list[dict[str, Any]]) -> list[dict[str, float]]:
    """Evaluate a batch of CostAnatomy result objects inside a single Node.js V8 process for high throughput."""
    if not HAS_NODEJS or not evaluated_results:
        return []
    driver = (
        js_runtime
        + """
const fs = require('fs');
const lines = fs.readFileSync(0, 'utf8').split('\\n');
const out = [];
for (const line of lines) {
  if (!line.trim()) continue;
  const data = JSON.parse(line);
  const st = computeGraphState(data);
  out.push({
    runningNet: st.runningNet,
    totalRecTax: st.totalRecTax,
    grossRate: st.grossRate,
    totalMargins: st.totalMargins
  });
}
process.stdout.write(JSON.stringify(out));
"""
    )
    payload_lines = "\n".join(json.dumps(r, ensure_ascii=False) for r in evaluated_results)
    # Strip the initial BASE_DATA assignment from js_runtime? No: computeGraphState(data) takes explicit `data` arg!
    # Replace huge initial BASE_DATA literal if needed, though probe_graph BASE_DATA is tiny (<3 KB).
    with tempfile.TemporaryDirectory() as td:
        script_p = Path(td) / "batch_eval.js"
        script_p.write_text(driver, encoding="utf-8")
        proc = subprocess.run(
            ["node", str(script_p)],
            input=payload_lines,
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
    return json.loads(proc.stdout)


def _strip_xlsx_cached_formula_values(src_xlsx: Path, dst_xlsx: Path) -> int:
    """Create a copy of src_xlsx with every cached <v> removed from formula cells, forcing LibreOffice to recalculate from scratch."""
    formula_count = 0
    cell_re = re.compile(r"(<c\b[^>]*>)(.*?)(</c>)", flags=re.DOTALL)
    v_re = re.compile(r"<v>.*?</v>", flags=re.DOTALL)

    def _strip_cell(match: re.Match[str]) -> str:
        nonlocal formula_count
        open_tag, inner, close_tag = match.groups()
        if "<f" not in inner:
            return match.group(0)
        formula_count += 1
        cleaned_inner = v_re.sub("", inner)
        return f"{open_tag}{cleaned_inner}{close_tag}"

    with zipfile.ZipFile(src_xlsx, "r") as zin, zipfile.ZipFile(dst_xlsx, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            raw = zin.read(item.filename)
            if item.filename.startswith("xl/worksheets/sheet") and item.filename.endswith(".xml"):
                xml_txt = raw.decode("utf-8")
                xml_stripped = cell_re.sub(_strip_cell, xml_txt)
                zout.writestr(item, xml_stripped.encode("utf-8"))
            else:
                zout.writestr(item, raw)
    return formula_count


def _audit_xlsx_structure(xlsx_path: Path) -> dict[str, int]:
    """Verify cellXfs <= 60, cell text <= 32,767 chars, formula <= 8,192 chars, and zero raw error cells."""
    max_cell_chars = 0
    max_formula_chars = 0
    formula_cells = 0
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        styles_root = ET.fromstring(zf.read("xl/styles.xml"))
        cell_xfs_el = styles_root.find(".//{*}cellXfs")
        cell_xfs_count = len(list(cell_xfs_el)) if cell_xfs_el is not None else 0
        if cell_xfs_count > 60:
            raise AssertionError(f"{xlsx_path.name} cellXfs={cell_xfs_count} exceeds <=60 cap!")

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.findall(".//{*}si"):
                txt = "".join((t.text or "") for t in si.findall(".//{*}t"))
                if len(txt) > max_cell_chars:
                    max_cell_chars = len(txt)
                shared_strings.append(txt)

        for name in zf.namelist():
            if not (name.startswith("xl/worksheets/sheet") and name.endswith(".xml")):
                continue
            sh_root = ET.fromstring(zf.read(name))
            for c_el in sh_root.findall(".//{*}c"):
                c_type = c_el.attrib.get("t", "")
                if c_type == "e":
                    v_err = c_el.find("{*}v")
                    raise AssertionError(f"Excel error cell in {xlsx_path.name}:{name} {c_el.attrib.get('r')}: {v_err.text if v_err is not None else 'err'}")
                f_el = c_el.find("{*}f")
                if f_el is not None and f_el.text:
                    formula_cells += 1
                    flen = len(f_el.text)
                    if flen > max_formula_chars:
                        max_formula_chars = flen
                    if flen > 8192:
                        raise AssertionError(f"Formula length {flen} > 8192 Excel limit in {xlsx_path.name}:{name} {c_el.attrib.get('r')}")
                for t_el in c_el.findall(".//{*}t"):
                    t_txt = t_el.text or ""
                    if len(t_txt) > max_cell_chars:
                        max_cell_chars = len(t_txt)
                v_el = c_el.find("{*}v")
                if v_el is not None and v_el.text:
                    val_txt = v_el.text
                    if c_type == "s" and val_txt.isdigit():
                        idx = int(val_txt)
                        if 0 <= idx < len(shared_strings):
                            val_txt = shared_strings[idx]
                    for tok in EXCEL_ERROR_TOKENS:
                        if tok in val_txt:
                            raise AssertionError(f"Formula error token {tok!r} in {xlsx_path.name}:{name} {c_el.attrib.get('r')}: {val_txt!r}")
        if max_cell_chars > 32767:
            raise AssertionError(f"Cell text length {max_cell_chars} > 32767 Excel limit in {xlsx_path.name}")
    return {
        "cell_xfs": cell_xfs_count,
        "formula_cells": formula_cells,
        "max_formula_chars": max_formula_chars,
        "max_cell_chars": max_cell_chars,
    }


def _read_first_sheet_rows(xlsx_path: Path) -> list[list[Any]]:
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.findall(".//{*}si"):
                shared_strings.append("".join((t.text or "") for t in si.findall(".//{*}t")))
        sh_root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
        rows_out: list[list[Any]] = []
        for row_el in sh_root.findall(".//{*}row"):
            cells_by_col: dict[int, Any] = {}
            max_c = -1
            for c_el in row_el.findall("{*}c"):
                ref = c_el.attrib.get("r", "A1")
                col_letters = "".join(ch for ch in ref if ch.isalpha())
                c_idx = 0
                for ch in col_letters:
                    c_idx = c_idx * 26 + (ord(ch.upper()) - ord("A") + 1)
                c_idx -= 1
                max_c = max(max_c, c_idx)
                t_attr = c_el.attrib.get("t", "")
                if t_attr == "inlineStr":
                    val: Any = "".join((t.text or "") for t in c_el.findall(".//{*}t"))
                else:
                    v_el = c_el.find("{*}v")
                    raw_v = v_el.text if (v_el is not None and v_el.text is not None) else None
                    if raw_v is None:
                        val = None
                    elif t_attr == "s" and raw_v.isdigit():
                        s_i = int(raw_v)
                        val = shared_strings[s_i] if 0 <= s_i < len(shared_strings) else raw_v
                    elif t_attr in ("str", "e"):
                        val = raw_v
                    else:
                        try:
                            val = float(raw_v)
                        except ValueError:
                            val = raw_v
                cells_by_col[c_idx] = val
            if max_c >= 0:
                rows_out.append([cells_by_col.get(i) for i in range(max_c + 1)])
        return rows_out


def _recalc_stripped_xlsx_in_libreoffice(src_xlsx: Path, work_dir: Path, is_rust_sheet: bool = False) -> dict[str, Any]:
    """Strip all cached <v> values, recalculate via headless LibreOffice Calc, verify 0 errors, and extract KPIs."""
    audit_pre = _audit_xlsx_structure(src_xlsx)
    if not HAS_LIBREOFFICE:
        return {**audit_pre, "libreoffice_recalculated": False}

    work_dir.mkdir(parents=True, exist_ok=True)
    stripped_p = work_dir / f"stripped_{src_xlsx.name}"
    stripped_count = _strip_xlsx_cached_formula_values(src_xlsx, stripped_p)
    lo_profile = (work_dir / "lo_prof").resolve()
    lo_out = (work_dir / "lo_out").resolve()
    lo_out.mkdir(parents=True, exist_ok=True)
    # Convert stripped .xlsx -> .ods -> .xlsx so LibreOffice recalculates and serializes fresh <v> values
    subprocess.run(
        [
            "libreoffice",
            "--headless",
            f"-env:UserInstallation={lo_profile.as_uri()}",
            "--convert-to",
            "ods",
            "--outdir",
            str(lo_out),
            str(stripped_p),
        ],
        check=True,
        capture_output=True,
        timeout=90,
    )
    ods_p = lo_out / f"{stripped_p.stem}.ods"
    subprocess.run(
        [
            "libreoffice",
            "--headless",
            f"-env:UserInstallation={lo_profile.as_uri()}",
            "--convert-to",
            "xlsx",
            "--outdir",
            str(lo_out),
            str(ods_p),
        ],
        check=True,
        capture_output=True,
        timeout=90,
    )
    recalc_p = lo_out / stripped_p.name
    _audit_xlsx_structure(recalc_p)
    rows = _read_first_sheet_rows(recalc_p)

    net_val: float | None = None
    rec_val: float | None = None
    gross_val: float | None = None
    if is_rust_sheet:
        for row in rows:
            k0 = row[0] if row else None
            v8 = row[8] if len(row) > 8 else None
            if k0 == "NET_UNIT_RATE" and isinstance(v8, (int, float)):
                net_val = float(v8)
            elif k0 in ("RECOVERABLE_TAX", "REC_TAX") and isinstance(v8, (int, float)):
                rec_val = float(v8)
            elif k0 == "GROSS_UNIT_RATE" and isinstance(v8, (int, float)):
                gross_val = float(v8)
    else:
        net_labels = {
            "Net Direct Cost per BOQ Unit (Excl. Asker OH&P & Recoverable VAT)",
            "التكلفة المباشرة الصافية لوحدة المقايسة (بدون أرباح ومصاريف الجهة الطالبة والضريبة المستردة)",
            "Direct Cost to Asker (Excl. Asker OH&P & Recoverable Tax)",
        }
        rec_labels = {
            "Recoverable VAT (Isolated Outside Direct Cost)",
            "ضريبة القيمة المضافة المستردة (معزولة خارج التكلفة المباشرة)",
            "Recoverable Tax (VAT)",
        }
        gross_labels = {
            "Total Cash Outlay per Unit (Incl. Recoverable VAT)",
            "إجمالي التدفق النقدي للوحدة (شامل الضريبة المستردة)",
            "Cash Outlay Incl. Recoverable Tax (Footnote)",
        }
        for row in rows:
            c0 = row[0] if row else None
            c2 = row[2] if len(row) > 2 else None
            if c0 in net_labels and isinstance(c2, (int, float)) and net_val is None:
                net_val = float(c2)
            elif c0 in rec_labels and isinstance(c2, (int, float)) and rec_val is None:
                rec_val = float(c2)
            elif c0 in gross_labels and isinstance(c2, (int, float)) and gross_val is None:
                gross_val = float(c2)

    if net_val is None or rec_val is None or gross_val is None:
        raise AssertionError(f"Failed to extract recalculated KPIs from {recalc_p} (net={net_val}, rec={rec_val}, gross={gross_val})")

    return {
        **audit_pre,
        "stripped_formulas_recalculated": stripped_count,
        "libreoffice_recalculated": True,
        "net_rate": net_val,
        "rec_tax": rec_val,
        "gross_rate": gross_val,
    }


def run_pillar_1_differential_fuzz(num_cases: int, skip_libreoffice: bool = False) -> dict[str, Any]:
    """10,000+ randomized Cost Graphs across 4 roles x 3 depths x 6 buildups x 0/2/3-dec currencies."""
    t0 = time.perf_counter()
    rng = random.Random(20270102)
    rust_avail = _backend.has_rust_extension()
    js_runtime = _extract_js_runtime_code() if HAS_NODEJS else ""

    role_counts: dict[str, int] = {}
    depth_counts: dict[str, int] = {}
    cur_counts: dict[str, int] = {}
    buildup_counts: dict[str, int] = {}

    js_batch_results: list[dict[str, Any]] = []
    js_batch_meta: list[tuple[int, str, int, dict[str, Any]]] = []
    lo_samples: list[tuple[int, dict[str, Any], dict[str, Any]]] = []
    seen_lo_curs: set[str] = set()
    metamorphic_checks = 0

    def _flush_js_batch() -> None:
        if not js_batch_results:
            return
        if HAS_NODEJS:
            js_outs = _eval_js_bigint_batch(js_runtime, js_batch_results)
            for (c_id, cur, calc_dec, py_s), js_o in zip(js_batch_meta, js_outs, strict=True):
                _assert_zero_minor_drift(f"JS runningNet #{c_id}", cur, py_s["net_unit_rate_ex_recoverable_tax"], js_o["runningNet"], calc_dec)
                _assert_zero_minor_drift(f"JS recTax #{c_id}", cur, py_s["recoverable_tax_per_unit"], js_o["totalRecTax"], calc_dec)
                _assert_zero_minor_drift(f"JS grossRate #{c_id}", cur, py_s["gross_unit_rate_incl_tax"], js_o["grossRate"], calc_dec)
                _assert_zero_minor_drift(f"JS margins #{c_id}", cur, py_s["total_actor_margins_per_unit"], js_o["totalMargins"], calc_dec)
        js_batch_results.clear()
        js_batch_meta.clear()

    for idx in range(num_cases):
        g = _generate_random_graph(idx, rng)
        cur = g["project"]["target_currency"]
        role = g["project"]["asker_role"]
        depth = g["project"]["depth_level"]
        role_counts[role] = role_counts.get(role, 0) + 1
        depth_counts[depth] = depth_counts.get(depth, 0) + 1
        cur_counts[cur] = cur_counts.get(cur, 0) + 1
        for st in g["stages"]:
            for comp in st["components"]:
                bt = (comp.get("buildup") or {}).get("type") or comp.get("cost_basis") or "per_unit"
                buildup_counts[bt] = buildup_counts.get(bt, 0) + 1

        inc_sens = (idx % 20 == 0)
        prev_force = os.environ.get("COSTANATOMY_FORCE_PURE_PY")
        os.environ["COSTANATOMY_FORCE_PURE_PY"] = "1"
        try:
            py_res = analyze_cost_graph(g, include_sensitivity=inc_sens)
        finally:
            if prev_force is None:
                os.environ.pop("COSTANATOMY_FORCE_PURE_PY", None)
            else:
                os.environ["COSTANATOMY_FORCE_PURE_PY"] = prev_force

        py_sum = py_res["summary"]
        calc_dec = int(py_res["project"]["calc_decimals"])
        for st_out in py_res["stages"]:
            for comp_out in st_out["components"]:
                if float(comp_out.get("raw_unit_cost_input", 0.0)) <= 0.0:
                    raise AssertionError(
                        f"Component {comp_out.get('id')} in case #{idx} resolved to 0 raw_unit_cost_input"
                    )

        if rust_avail:
            rs_res = _backend.rust_evaluate_cost_graph(g, include_sensitivity=inc_sens)
            if rs_res is None:
                raise AssertionError(f"Rust kernel returned None on valid case #{idx}")
            rs_sum = rs_res["summary"]
            for k in (
                "net_unit_rate_ex_recoverable_tax",
                "net_engineering_unit_rate",
                "recoverable_tax_per_unit",
                "gross_unit_rate_incl_tax",
                "total_actor_margins_per_unit",
                "non_recoverable_tax_per_unit",
            ):
                if py_sum[k] != rs_sum[k]:
                    raise AssertionError(f"Python vs Rust drift on case #{idx} ({cur}) key {k}: {py_sum[k]} != {rs_sum[k]}")
            if py_res["quantity_breakpoints"] != rs_res["quantity_breakpoints"]:
                raise AssertionError(f"Python vs Rust breakpoints drift on case #{idx}: {py_res['quantity_breakpoints']} != {rs_res['quantity_breakpoints']}")
            if inc_sens and py_res["sensitivity"] != rs_res["sensitivity"]:
                raise AssertionError(f"Python vs Rust sensitivity drift on case #{idx}")

        js_batch_results.append(py_res)
        js_batch_meta.append((idx, cur, calc_dec, py_sum))
        if len(js_batch_results) >= 500:
            _flush_js_batch()

        if len(lo_samples) < 18 and (cur not in seen_lo_curs or len(seen_lo_curs) >= len(CURRENCIES_9)):
            seen_lo_curs.add(cur)
            lo_samples.append((idx, g, py_res))

        # Metamorphic invariants every 20th case (~500+ pairs on 10,000 cases)
        if idx % 20 == 0:
            has_lump = any(
                c.get("cost_basis") == "lump_sum_amortized"
                for st in g["stages"]
                for c in st["components"]
            )
            if not has_lump:
                g_scaled = copy.deepcopy(g)
                g_scaled["project"]["analysis_quantity"] = round(float(g["project"]["analysis_quantity"]) * 3.5 + 1.0, 4)
                res_scaled = analyze_cost_graph(g_scaled, include_sensitivity=False)
                if res_scaled["summary"]["net_unit_rate_ex_recoverable_tax"] != py_sum["net_unit_rate_ex_recoverable_tax"]:
                    raise AssertionError(f"Quantity invariance violated on pure per_unit graph #{idx}")
                metamorphic_checks += 1
            if len(g["stages"]) >= 2:
                g_shuf = copy.deepcopy(g)
                rng.shuffle(g_shuf["stages"])
                res_shuf = analyze_cost_graph(g_shuf, include_sensitivity=False)
                if res_shuf["summary"]["net_unit_rate_ex_recoverable_tax"] != py_sum["net_unit_rate_ex_recoverable_tax"]:
                    raise AssertionError(f"Topological stage permutation invariance violated on #{idx}")
                metamorphic_checks += 1

    _flush_js_batch()

    lo_checked_py = 0
    lo_checked_rs = 0
    if not skip_libreoffice and HAS_LIBREOFFICE:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for s_i, (c_id, _g, py_r) in enumerate(lo_samples):
                cur = py_r["project"]["target_currency"]
                cur_dec = int(py_r["project"]["currency_decimals"])
                calc_dec = int(py_r["project"]["calc_decimals"])
                xp_py = export_to_xlsx(py_r, tmp / f"py_{s_i}_{cur}.xlsx")
                lo_py = _recalc_stripped_xlsx_in_libreoffice(xp_py, tmp / f"lo_py_{s_i}", is_rust_sheet=False)
                _assert_zero_minor_drift(f"LibreOffice py net #{c_id}", cur, py_r["summary"]["net_unit_rate_ex_recoverable_tax"], lo_py["net_rate"], calc_dec)
                _assert_zero_minor_drift(f"LibreOffice py rec #{c_id}", cur, py_r["summary"]["recoverable_tax_per_unit"], lo_py["rec_tax"], calc_dec)
                _assert_zero_minor_drift(f"LibreOffice py gross #{c_id}", cur, py_r["summary"]["gross_unit_rate_incl_tax"], lo_py["gross_rate"], calc_dec)
                lo_checked_py += 1

                if rust_avail:
                    xp_rs = _backend.rust_export_rate_buildup_xlsx(py_r, tmp / f"rs_{s_i}_{cur}.xlsx")
                    if xp_rs is None:
                        raise AssertionError("rust_export_rate_buildup_xlsx returned None")
                    lo_rs = _recalc_stripped_xlsx_in_libreoffice(xp_rs, tmp / f"lo_rs_{s_i}", is_rust_sheet=True)
                    _assert_zero_minor_drift(f"LibreOffice rs net #{c_id}", cur, py_r["summary"]["net_unit_rate_ex_recoverable_tax"], lo_rs["net_rate"], calc_dec)
                    _assert_zero_minor_drift(f"LibreOffice rs rec #{c_id}", cur, py_r["summary"]["recoverable_tax_per_unit"], lo_rs["rec_tax"], calc_dec)
                    _assert_zero_minor_drift(f"LibreOffice rs gross #{c_id}", cur, py_r["summary"]["gross_unit_rate_incl_tax"], lo_rs["gross_rate"], cur_dec if cur_dec > calc_dec else calc_dec)
                    lo_checked_rs += 1

    elapsed_s = round(time.perf_counter() - t0, 2)
    return {
        "cases_evaluated": num_cases,
        "rust_kernel_active": rust_avail,
        "nodejs_v8_bigint_active": HAS_NODEJS,
        "libreoffice_py_workbooks_recalculated": lo_checked_py,
        "libreoffice_rs_workbooks_recalculated": lo_checked_rs,
        "metamorphic_invariants_verified": metamorphic_checks,
        "minor_unit_discrepancies": 0,
        "roles_distribution": role_counts,
        "depths_distribution": depth_counts,
        "currencies_distribution": cur_counts,
        "buildup_distribution": buildup_counts,
        "elapsed_seconds": elapsed_s,
    }


def _make_mega_epc_graph(num_stages: int, comps_per_stage: int) -> dict[str, Any]:
    currencies = ("USD", "EUR", "SAR")
    return {
        "schema_version": "1.0",
        "project": {
            "item_name": f"Mega Industrial EPC Dissection ({num_stages} Stages / {num_stages * comps_per_stage} Components)",
            "asker_role": "Main Contractor",
            "item_unit": "lot",
            "analysis_quantity": 2500.0,
            "target_currency": "SAR",
            "location": "Jubail Industrial City",
            "depth_level": "L3_DEEP_RAW",
            "analysis_date": "2026-12-28",
        },
        "fx_rates": {"USD": 3.75, "EUR": 4.05},
        "stages": [
            {
                "id": f"st_{i:04d}",
                "name": f"Process Package Stage {i}",
                "actor": f"Tier-{(i % 8) + 1} Industrial Vendor",
                "depends_on": [f"st_{i - 1:04d}"] if i > 0 else [],
                "components": [
                    {
                        "id": f"c_{i}_{j}",
                        "name": f"Component {i}.{j}",
                        "cost_basis": "lump_sum_amortized" if j == 0 else "per_unit",
                        "quantity_per_unit": 1.0 if j == 0 else round(1.10 + j * 0.2, 4),
                        "unit": "lot" if j == 0 else "kg",
                        "unit_cost": 12000.0 if j == 0 else round(14.5 + (i % 19) + j * 1.25, 2),
                        "currency": currencies[(i + j) % len(currencies)],
                        "includes_tax_pct": 0.15 if j == 1 else (0.05 if j == 2 else 0.0),
                        "price_tax_basis": "vat_inclusive" if j in (1, 2) else "ex_vat",
                        "tax_recoverable": (j != 2),
                        "losses_pct": [] if j == 0 else [0.04, 0.02],
                        "loss_mode": "compounding",
                        "confidence": ("verified_quote", "official_index", "benchmark", "assumed")[(i + j) % 4],
                        "pillar": (j % 5) + 1,
                    }
                    for j in range(comps_per_stage)
                ],
                "percentage_adders": [
                    {
                        "name": "Handling & Testing",
                        "pct": 0.02,
                        "basis": "cumulative_cost" if (i % 25 == 24) else "stage_direct",
                        "confidence": "benchmark",
                        "pillar": 5,
                    }
                ],
                "margin": {
                    "mode": "markup" if i % 2 == 0 else "margin",
                    "basis": "stage_total",
                    "pct": 0.08,
                    "confidence": "benchmark",
                    "pillar": 6,
                },
            }
            for i in range(num_stages)
        ],
    }


def run_pillar_2_extreme_scale(skip_libreoffice: bool = False) -> list[dict[str, Any]]:
    """1,000-stage / 5,000-component and 2,000-stage / 10,000-component exhaustion benchmarks."""
    rows: list[dict[str, Any]] = []
    rust_avail = _backend.has_rust_extension()

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for stages, cps in ((1000, 5), (2000, 5)):
            total_comps = stages * cps
            graph = _make_mega_epc_graph(stages, cps)

            # 1. Pure-Python analyze + sensitivity
            prev_force = os.environ.get("COSTANATOMY_FORCE_PURE_PY")
            os.environ["COSTANATOMY_FORCE_PURE_PY"] = "1"
            try:
                tracemalloc.start()
                t0 = time.perf_counter()
                py_res = analyze_cost_graph(graph, include_sensitivity=True)
                py_ms = (time.perf_counter() - t0) * 1000.0
                _, py_heap_bytes = tracemalloc.get_traced_memory()
                tracemalloc.stop()
            finally:
                if prev_force is None:
                    os.environ.pop("COSTANATOMY_FORCE_PURE_PY", None)
                else:
                    os.environ["COSTANATOMY_FORCE_PURE_PY"] = prev_force

            # 2. Hybrid Python + Rust fast analytics & Full Native Rust evaluate_cost_graph
            hybrid_ms = py_ms
            full_rust_ms: float | None = None
            rs_xlsx_ms: float | None = None
            if rust_avail:
                t_hyb = time.perf_counter()
                hyb_res = analyze_cost_graph(graph, include_sensitivity=True)
                hybrid_ms = (time.perf_counter() - t_hyb) * 1000.0
                if hyb_res["summary"]["net_unit_rate_ex_recoverable_tax"] != py_res["summary"]["net_unit_rate_ex_recoverable_tax"]:
                    raise AssertionError(f"Hybrid vs Pure-Python drift at {stages} stages")

                t_rs = time.perf_counter()
                rs_res = _backend.rust_evaluate_cost_graph(graph, include_sensitivity=True)
                full_rust_ms = (time.perf_counter() - t_rs) * 1000.0
                if rs_res is None or rs_res["summary"]["net_unit_rate_ex_recoverable_tax"] != py_res["summary"]["net_unit_rate_ex_recoverable_tax"]:
                    raise AssertionError(f"Full Rust vs Pure-Python drift at {stages} stages")

            # 3. Exporters + structural & stripped-cache LibreOffice audit
            t_x = time.perf_counter()
            py_xlsx = export_to_xlsx(py_res, tmp / f"scale_{stages}s_{total_comps}c.xlsx")
            py_xlsx_ms = (time.perf_counter() - t_x) * 1000.0

            if rust_avail:
                t_rx = time.perf_counter()
                rs_xlsx = _backend.rust_export_rate_buildup_xlsx(py_res, tmp / f"rs_scale_{stages}s_{total_comps}c.xlsx")
                rs_xlsx_ms = (time.perf_counter() - t_rx) * 1000.0
                if rs_xlsx is None:
                    raise AssertionError("rust_export_rate_buildup_xlsx returned None on scale run")
                if skip_libreoffice or not HAS_LIBREOFFICE:
                    _audit_xlsx_structure(rs_xlsx)
                else:
                    rs_lo_audit = _recalc_stripped_xlsx_in_libreoffice(rs_xlsx, tmp / f"lo_rs_{stages}", is_rust_sheet=True)
                    _assert_zero_minor_drift(
                        f"Mega {stages}-stage Rust LibreOffice net",
                        "SAR",
                        py_res["summary"]["net_unit_rate_ex_recoverable_tax"],
                        rs_lo_audit["net_rate"],
                        2,
                    )
                    _assert_zero_minor_drift(
                        f"Mega {stages}-stage Rust LibreOffice rec_tax",
                        "SAR",
                        py_res["summary"]["recoverable_tax_per_unit"],
                        rs_lo_audit["rec_tax"],
                        2,
                    )
                    _assert_zero_minor_drift(
                        f"Mega {stages}-stage Rust LibreOffice gross",
                        "SAR",
                        py_res["summary"]["gross_unit_rate_incl_tax"],
                        rs_lo_audit["gross_rate"],
                        2,
                    )

            t_h = time.perf_counter()
            hp = export_to_html(py_res, tmp / f"scale_{stages}s_{total_comps}c.html")
            html_ms = (time.perf_counter() - t_h) * 1000.0

            if skip_libreoffice or not HAS_LIBREOFFICE:
                xlsx_audit = _audit_xlsx_structure(py_xlsx)
                lo_ok = False
            else:
                xlsx_audit = _recalc_stripped_xlsx_in_libreoffice(py_xlsx, tmp / f"lo_{stages}", is_rust_sheet=False)
                _assert_zero_minor_drift(
                    f"Mega {stages}-stage LibreOffice net",
                    "SAR",
                    py_res["summary"]["net_unit_rate_ex_recoverable_tax"],
                    xlsx_audit["net_rate"],
                    2,
                )
                _assert_zero_minor_drift(
                    f"Mega {stages}-stage LibreOffice rec_tax",
                    "SAR",
                    py_res["summary"]["recoverable_tax_per_unit"],
                    xlsx_audit["rec_tax"],
                    2,
                )
                _assert_zero_minor_drift(
                    f"Mega {stages}-stage LibreOffice gross",
                    "SAR",
                    py_res["summary"]["gross_unit_rate_incl_tax"],
                    xlsx_audit["gross_rate"],
                    2,
                )
                lo_ok = True

            rss_mb = _peak_rss_mb()
            rows.append(
                {
                    "stages": stages,
                    "components": total_comps,
                    "pure_python_analyze_ms": round(py_ms, 2),
                    "hybrid_rust_analyze_ms": round(hybrid_ms, 2),
                    "full_rust_kernel_ms": round(full_rust_ms, 2) if full_rust_ms is not None else None,
                    "hybrid_speedup_x": round(py_ms / max(hybrid_ms, 0.01), 2),
                    "full_rust_speedup_x": round(py_ms / max(full_rust_ms, 0.01), 2) if full_rust_ms is not None else None,
                    "python_xlsx_export_ms": round(py_xlsx_ms, 2),
                    "rust_xlsx_export_ms": round(rs_xlsx_ms, 2) if rs_xlsx_ms is not None else None,
                    "html_export_ms": round(html_ms, 2),
                    "python_traced_heap_mb": round(py_heap_bytes / (1024.0 * 1024.0), 2),
                    "process_peak_rss_mb": round(rss_mb, 2),
                    "xlsx_size_kb": round(py_xlsx.stat().st_size / 1024.0, 1),
                    "html_size_kb": round(hp.stat().st_size / 1024.0, 1),
                    "cell_xfs_count": xlsx_audit["cell_xfs"],
                    "formula_cells_count": xlsx_audit["formula_cells"],
                    "max_formula_chars": xlsx_audit["max_formula_chars"],
                    "max_cell_chars": xlsx_audit["max_cell_chars"],
                    "libreoffice_stripped_cache_zero_errors": lo_ok,
                }
            )
    return rows


def run_pillar_3_multithread_contention(workers: int = 16, rounds_per_worker: int = 16) -> dict[str, Any]:
    """16-thread concurrent contention hammering analyze + XLSX + HTML + Rust kernel with zero races."""
    rng = random.Random(20270103)
    corpus = [_generate_random_graph(i, rng) for i in range(16)]
    baselines = [analyze_cost_graph(copy.deepcopy(g), include_sensitivity=True)["summary"] for g in corpus]
    rss_before = _peak_rss_mb()
    rust_avail = _backend.has_rust_extension()
    total_ops = workers * rounds_per_worker

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        def _worker_job(job_id: int) -> int:
            slot = job_id % len(corpus)
            g_in = copy.deepcopy(corpus[slot])
            expected = baselines[slot]
            res = analyze_cost_graph(g_in, include_sensitivity=True)
            if res["summary"]["net_unit_rate_ex_recoverable_tax"] != expected["net_unit_rate_ex_recoverable_tax"]:
                raise AssertionError(f"Thread contention drift on job {job_id}")
            if rust_avail:
                rs_out = _backend.rust_evaluate_cost_graph(g_in, include_sensitivity=True)
                if rs_out is None or rs_out["summary"]["net_unit_rate_ex_recoverable_tax"] != expected["net_unit_rate_ex_recoverable_tax"]:
                    raise AssertionError(f"Rust thread contention drift on job {job_id}")
            if job_id % 4 == 0:
                xp = export_to_xlsx(res, tmp / f"t_{job_id}.xlsx")
                _audit_xlsx_structure(xp)
                if rust_avail:
                    rxp = _backend.rust_export_rate_buildup_xlsx(res, tmp / f"rt_{job_id}.xlsx")
                    if rxp is None:
                        raise AssertionError("rust_export_rate_buildup_xlsx failed under contention")
                    _audit_xlsx_structure(rxp)
                hp = export_to_html(res, tmp / f"t_{job_id}.html")
                if not hp.is_file() or hp.stat().st_size < 1024:
                    raise AssertionError(f"Truncated HTML output on job {job_id}")
            return 1

        t0 = time.perf_counter()
        completed = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_worker_job, j) for j in range(total_ops)]
            for f in concurrent.futures.as_completed(futs):
                completed += f.result()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

    rss_after = _peak_rss_mb()
    return {
        "worker_threads": workers,
        "total_concurrent_jobs": completed,
        "race_or_drift_failures": 0,
        "elapsed_ms": round(elapsed_ms, 2),
        "rss_before_mb": round(rss_before, 2),
        "rss_after_mb": round(rss_after, 2),
    }


def run_pillar_4_adversarial_and_connector_chaos() -> dict[str, Any]:
    """Adversarial malformed input bombs, BiDi/XSS/formula-injection traps, and local mock-server connector chaos."""
    rust_avail = _backend.has_rust_extension()
    engine_traps_passed = 0

    def _expect_validation_rejection(bad_graph: dict[str, Any], label: str) -> None:
        nonlocal engine_traps_passed
        rejected_py = False
        try:
            analyze_cost_graph(copy.deepcopy(bad_graph), include_sensitivity=False)
        except ValidationError:
            rejected_py = True
        if not rejected_py:
            raise AssertionError(f"Python engine failed to reject adversarial trap: {label}")
        if rust_avail:
            rejected_rs = False
            try:
                _backend.rust_evaluate_cost_graph(copy.deepcopy(bad_graph), include_sensitivity=False)
            except ValueError:
                rejected_rs = True
            if not rejected_rs:
                raise AssertionError(f"Rust kernel failed to reject adversarial trap: {label}")
        engine_traps_passed += 1

    base_valid = {
        "project": {"item_name": "Trap Base", "asker_role": "Main Contractor", "item_unit": "m2", "target_currency": "EGP", "analysis_quantity": 100.0},
        "stages": [{"id": "s1", "name": "Supply", "actor": "Supplier", "components": [{"id": "c1", "name": "Item", "unit": "m2", "quantity_per_unit": 1.0, "unit_cost": 100.0}]}],
    }

    # 1. NaN, Inf, 1e9999 exponent bombs, boolean coercion traps
    for bad_num in ("NaN", "Infinity", "-Infinity", "1e9999", "-1e9999", "1e29", True, False):
        g_bad = copy.deepcopy(base_valid)
        g_bad["stages"][0]["components"][0]["unit_cost"] = bad_num
        _expect_validation_rejection(g_bad, f"bad_unit_cost={bad_num!r}")

    # 2. Zero / negative productivity, capacity, reuses, analysis_quantity, eng_to_boq division-by-zero traps
    for fld, bad_v in (("analysis_quantity", 0), ("analysis_quantity", -5), ("engineering_to_boq_factor", 0), ("engineering_to_boq_factor", -0.5)):
        g_bad = copy.deepcopy(base_valid)
        g_bad["project"][fld] = bad_v
        _expect_validation_rejection(g_bad, f"project.{fld}={bad_v}")

    for bu_trap, lbl in (
        ({"type": "crew_productivity", "daily_output": 0, "crew": [{"role": "R", "count": 1, "daily_wage": 100}]}, "zero_crew_output"),
        ({"type": "crew_productivity", "daily_output": -4, "crew": [{"role": "R", "count": 1, "daily_wage": 100}]}, "neg_crew_output"),
        ({"type": "crew_productivity", "daily_output": 10, "site_hours": {"paid_shift_hours": 8, "net_productive_hours": 0}, "crew": [{"role": "R", "count": 1, "daily_wage": 100}]}, "zero_net_hours"),
        ({"type": "equipment_productivity", "daily_output": 0, "daily_rental": 500}, "zero_equip_output"),
        ({"type": "freight_trip", "material_qty_per_output": 1.0, "payload_capacity": 0, "trip_cost": 500}, "zero_payload"),
        ({"type": "reuses", "material_qty_per_use": 1.0, "reuses_count": 0}, "zero_reuses"),
        ({"type": "worker_allowance", "crew_headcount": 2, "daily_output": 0, "workers_shared": 2, "days_per_period": 26, "period_cost": 500}, "zero_allow_output"),
        ({"type": "overtime_shift", "crew_daily_wage": 200, "overtime_hours": 2, "daily_output": 0}, "zero_ot_output"),
    ):
        g_bad = copy.deepcopy(base_valid)
        g_bad["stages"][0]["components"][0]["buildup"] = bu_trap
        _expect_validation_rejection(g_bad, lbl)

    # 3. Selling margin >= 100%, Asker self-margin, parallel unjoined DAG cumulative_cost, DAG cycle
    g_m100 = copy.deepcopy(base_valid)
    g_m100["stages"][0]["margin"] = {"mode": "margin", "basis": "stage_total", "pct": 1.0}
    _expect_validation_rejection(g_m100, "margin_100_pct_singularity")

    g_self_m = copy.deepcopy(base_valid)
    g_self_m["stages"][0]["actor"] = "المقاول الرئيسي"
    g_self_m["stages"][0]["margin"] = {"mode": "markup", "basis": "stage_total", "pct": 0.10}
    _expect_validation_rejection(g_self_m, "arabic_asker_self_margin")

    g_cyc = {
        "project": {"item_name": "Cycle", "item_unit": "m2", "target_currency": "USD"},
        "stages": [
            {"id": "a", "name": "A", "actor": "S1", "depends_on": ["c"], "components": [{"id": "c1", "name": "X", "unit_cost": 10}]},
            {"id": "b", "name": "B", "actor": "S2", "depends_on": ["a"], "components": [{"id": "c2", "name": "Y", "unit_cost": 10}]},
            {"id": "c", "name": "C", "actor": "S3", "depends_on": ["b"], "components": [{"id": "c3", "name": "Z", "unit_cost": 10}]},
        ],
    }
    _expect_validation_rejection(g_cyc, "dag_3_cycle")

    # 4. Deep JSON nesting bomb (>64 levels)
    deep_bomb = '{"a":' * 120 + "1" + "}" * 120
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bomb_p = tmp / "bomb.json"
        bomb_p.write_text(deep_bomb, encoding="utf-8")
        caught_deep = False
        try:
            load_and_analyze(bomb_p, include_sensitivity=False)
        except ValidationError:
            caught_deep = True
        if not caught_deep:
            raise AssertionError("Deep JSON bomb was not blocked by load_and_analyze")
        engine_traps_passed += 1

        # 5. BiDi override, XSS </script>, Excel formula-injection, illegal XML control chars, 40k-char cell truncation
        hostile_name = "\u202e\u200f=CMD|' /C calc'!A0 </script><img src=x onerror=alert(1)> \x00\x0b\x1f " + ("A" * 35000)
        g_xss = {
            "project": {
                "item_name": hostile_name,
                "asker_role": "Main Contractor",
                "item_unit": "m2",
                "target_currency": "EGP",
                "location": "\t+SUM(A1:A5)",
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "@IMPORTXML(A1,A2)",
                    "actor": "-1+2+cmd",
                    "components": [
                        {
                            "id": "c1",
                            "name": "</script><svg onload=alert(1)>",
                            "category": "material",
                            "unit": "m2",
                            "quantity_per_unit": 1.0,
                            "unit_cost": 250.0,
                            "price_tax_basis": "ex_vat",
                            "includes_tax_pct": 0.14,
                        }
                    ],
                }
            ],
        }
        res_xss = analyze_cost_graph(g_xss, include_sensitivity=True)
        diag_codes = {d["code"] for d in res_xss["diagnostics"]}
        if "TAX_BASIS_CONTRADICTION" not in diag_codes:
            raise AssertionError(f"Expected TAX_BASIS_CONTRADICTION, got {diag_codes}")
        xp_xss = export_to_xlsx(res_xss, tmp / "hostile.xlsx")
        st_xss = _audit_xlsx_structure(xp_xss)
        if st_xss["max_cell_chars"] > 32767:
            raise AssertionError("40k hostile string exceeded 32767 Excel limit")
        if rust_avail:
            rxp_xss = _backend.rust_export_rate_buildup_xlsx(res_xss, tmp / "rs_hostile.xlsx")
            assert rxp_xss is not None
            _audit_xlsx_structure(rxp_xss)
        hp_xss = export_to_html(res_xss, tmp / "hostile.html")
        html_raw = hp_xss.read_text(encoding="utf-8")
        # Ensure injected </script> inside JSON/DOM never breaks out of <script id="costanatomy-runtime">
        if "</script><img" in html_raw or "</script><svg" in html_raw or "\u2014" in html_raw:
            raise AssertionError("Unescaped script breakout or em dash in hostile HTML output!")
        chat_raw = render_chat_markdown(res_xss)
        if "\u2014" in chat_raw:
            raise AssertionError("Em dash leaked in chat output!")
        engine_traps_passed += 1

    # 6. Live Local Mock-Server Chaos against connectors.py
    connector_traps_passed = _run_connector_chaos_server()

    return {
        "engine_and_exporter_adversarial_traps_passed": engine_traps_passed,
        "connector_mock_server_chaos_traps_passed": connector_traps_passed,
    }


def _run_connector_chaos_server() -> int:
    """Spin up a live local ThreadingHTTPServer injecting HTTP 403/429/gzip-bomb/truncation/redirect/timeout chaos."""
    hit_counter = {"preview_403": 0}
    seen_headers: list[dict[str, str]] = []

    class _ChaosHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            _ = (format, args)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            mode = (qs.get("chaos") or [""])[0]
            q_val = (qs.get("query") or qs.get("q") or [""])[0]
            seen_headers.append({k.lower(): v for k, v in self.headers.items()})

            if parsed.path == "/api/v1/prices/trial":
                body = json.dumps(
                    {
                        "tier": "free_trial_sample",
                        "total_sample_items": 6,
                        "items": [
                            {"id": "1", "name": "Rebar Supply", "pricing_basis": "material_supply", "type": "material", "unit": "ton", "country": "egypt", "currency": "EGP", "price": 38000, "last_updated": "2026-12-28"},
                            {"id": "2", "name": "Rebar Supply & Install", "pricing_basis": "supply_and_install", "type": "material", "unit": "ton", "country": "egypt", "currency": "EGP", "price": 46500, "last_updated": "2026-12-28"},
                            {"id": "3", "name": "Steel Fixer Crew", "pricing_basis": "labour_only", "type": "labour", "unit": "day", "country": "egypt", "currency": "EGP", "price": 1200, "last_updated": "2026-12-28"},
                            {"id": "4", "name": "Tower Crane Rental", "pricing_basis": "equipment_rental", "type": "equipment", "unit": "day", "country": "egypt", "currency": "EGP", "price": 9500, "last_updated": "2026-12-28"},
                            {"id": "5", "name": "Bar Bender Purchase", "pricing_basis": "equipment_purchase", "type": "equipment", "unit": "unit", "country": "egypt", "currency": "EGP", "price": 145000, "last_updated": "2026-12-28"},
                            {"id": "6", "name": "Site Testing & Shoring", "pricing_basis": "site_works", "type": "equipment", "unit": "lot", "country": "egypt", "currency": "EGP", "price": 25000, "last_updated": "2026-12-28"},
                        ],
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if q_val == "preview403" or mode == "preview403":
                hit_counter["preview_403"] += 1
                b403 = json.dumps({"error": "public_preview_ended", "message": "Public preview ended"}).encode("utf-8")
                self.send_response(403)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b403)
                return

            if q_val == "trial403":
                b_tr = json.dumps({"detail": {"code": "api_key_trial_only", "message": "Trial key restricted"}}).encode("utf-8")
                self.send_response(403)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b_tr)
                return

            if q_val == "rate429":
                self.send_response(429)
                self.send_header("Retry-After", "45")
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"error":"rate_limited"}')
                return

            if q_val == "badgzip":
                self.send_response(200)
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b"\x1f\x8b\x08\x00TRUNCATED_GARBAGE")
                return

            if q_val == "gzipbomb":
                big_raw = b'{"x":"' + (b"X" * (connectors.MAX_QSMIND_RESPONSE_BYTES + 65536)) + b'"}'
                zbytes = gzip.compress(big_raw, compresslevel=1)
                self.send_response(200)
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(zbytes)
                return

            if q_val == "truncjson":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"items": [{"id": "1", "price": ')
                return

            if q_val == "redirect_ssrf":
                self.send_response(302)
                self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
                self.end_headers()
                return

            if q_val == "slowtimeout":
                time.sleep(0.45)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"items":[]}')
                return

            ok_body = json.dumps({"items": [{"id": "ok1", "name": "OPC Cement", "pricing_basis": "material_supply", "unit": "ton", "currency": "EGP", "price": 3400, "last_updated": "2026-12-28"}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(ok_body)

    class _QuietChaosServer(http.server.ThreadingHTTPServer):
        def handle_error(self, request: Any, client_address: Any) -> None:
            _ = (request, client_address)

    server = _QuietChaosServer(("127.0.0.1", 0), _ChaosHandler)
    port = server.server_address[1]
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    saved_env = {
        k: os.environ.get(k)
        for k in (
            "COSTANATOMY_QSMIND_BASE_URL",
            "COSTANATOMY_QSMIND_API_KEY",
            "COSTANATOMY_QSMIND_SIGNING_SECRET",
            "COSTANATOMY_QSMIND_END_USER_ID",
            "COSTANATOMY_QSMIND_CACHE_DIR",
        )
    }
    traps = 0

    try:
        # 1. Verify SSRF guard blocks metadata IP, private IP over HTTPS, and non-loopback HTTP
        for bad_base in (
            "https://169.254.169.254",
            "https://10.0.0.5",
            "https://127.0.0.1",
            "http://qsmind.app",
        ):
            os.environ["COSTANATOMY_QSMIND_BASE_URL"] = bad_base
            base_u, _sc, _ho, base_err = connectors._resolve_qsmind_base_url()
            if base_u is not None or not base_err:
                raise AssertionError(f"SSRF guard failed to block {bad_base!r}: {(base_u, base_err)}")
        traps += 1

        os.environ["COSTANATOMY_QSMIND_BASE_URL"] = f"http://127.0.0.1:{port}"
        connectors._reset_qsmind_circuit_breaker()

        with tempfile.TemporaryDirectory() as td:
            cdir = Path(td) / "cache"
            cdir.mkdir(mode=0o700)
            os.environ["COSTANATOMY_QSMIND_CACHE_DIR"] = str(cdir)
            os.environ.pop("COSTANATOMY_QSMIND_API_KEY", None)

            # 2. HTTP 403 public_preview_ended trips 1h circuit breaker & short-circuits next call
            r_cb1 = connectors.fetch_qsmind_prices("egypt", "preview403", use_cache=False)
            if not r_cb1.get("circuit_open") or r_cb1.get("reason") != "public_preview_ended":
                raise AssertionError(f"Expected circuit_open on public_preview_ended, got {r_cb1}")
            r_cb2 = connectors.fetch_qsmind_prices("egypt", "preview403", use_cache=False)
            if not r_cb2.get("circuit_open") or hit_counter["preview_403"] != 1:
                raise AssertionError(f"Circuit breaker did not short-circuit network hit: {r_cb2}, hits={hit_counter}")
            connectors._reset_qsmind_circuit_breaker()
            for cb_f in cdir.glob("*circuit*"):
                cb_f.unlink(missing_ok=True)
            traps += 1

            # 3. Trial key qsm_trl_* auto-routes to /api/v1/prices/trial, preserves all 6 bases, signs HMAC X-End-User-Token
            os.environ["COSTANATOMY_QSMIND_API_KEY"] = "qsm_trl_exhaustion123456"
            os.environ["COSTANATOMY_QSMIND_SIGNING_SECRET"] = "whsec_test_secret_key_0123456789"
            os.environ["COSTANATOMY_QSMIND_END_USER_ID"] = "engineer@contractor.example"
            r_trl = connectors.fetch_qsmind_prices("egypt", "rebar", use_cache=False)
            if r_trl.get("status") != "ok":
                raise AssertionError(f"Trial auto-route failed: {r_trl}")
            by_basis = r_trl.get("price_stats_by_basis_and_unit") or {}
            if "material_supply" not in by_basis or "supply_and_install" not in by_basis:
                raise AssertionError(f"Missing distinct basis buckets: {by_basis}")
            if by_basis["material_supply"]["ton"]["mean"] != 38000.0 or by_basis["supply_and_install"]["ton"]["mean"] != 46500.0:
                raise AssertionError(f"Basis cross-contamination detected: {by_basis}")
            r_all6 = connectors.fetch_qsmind_trial(country="egypt", use_cache=False)
            if set((r_all6.get("price_stats_by_basis_and_unit") or {}).keys()) != set(connectors.VALID_QSMIND_PRICING_BASES):
                raise AssertionError(f"Expected all 6 pricing bases, got {r_all6}")
            if not any("x-end-user-token" in h for h in seen_headers):
                raise AssertionError("X-End-User-Token HMAC header missing from request!")
            traps += 1

            # 4. Live key hitting 403 api_key_trial_only returns clear diagnostic without tripping preview breaker
            os.environ["COSTANATOMY_QSMIND_API_KEY"] = "qsm_live_exhaustion123456"
            r_t403 = connectors.fetch_qsmind_prices("egypt", "trial403", use_cache=False)
            if r_t403.get("error_code") != "api_key_trial_only" or r_t403.get("circuit_open"):
                raise AssertionError(f"Unexpected api_key_trial_only handling: {r_t403}")
            traps += 1

            # 5. HTTP 429 Retry-After
            r_429 = connectors.fetch_qsmind_prices("egypt", "rate429", use_cache=False)
            if r_429.get("retry_after") != "45" or r_429.get("http_status") != 429:
                raise AssertionError(f"Expected retry_after='45' on HTTP 429, got {r_429}")
            traps += 1

            # 6. Truncated gzip, 7. Gzip bomb (>2MB), 8. Truncated JSON, 9. Cross-host SSRF redirect, 10. Socket timeout
            for q_chaos in ("badgzip", "gzipbomb", "truncjson", "redirect_ssrf"):
                r_ch = connectors.fetch_qsmind_prices("egypt", q_chaos, use_cache=False)
                if r_ch.get("status") == "ok":
                    raise AssertionError(f"Chaos mode {q_chaos} unexpectedly succeeded: {r_ch}")
                traps += 1

            r_to = connectors.fetch_qsmind_prices("egypt", "slowtimeout", timeout=0.12, use_cache=False)
            if r_to.get("status") == "ok":
                raise AssertionError(f"Slow socket timeout unexpectedly succeeded: {r_to}")
            traps += 1

            # 11. Corrupt cache self-healing
            r_warm = connectors.fetch_qsmind_prices("egypt", "cement", use_cache=True)
            if r_warm.get("status") != "ok":
                raise AssertionError(f"Warm cache seed failed: {r_warm}")
            cache_files = [p for p in cdir.glob("*.json") if "circuit" not in p.name]
            for cf in cache_files:
                cf.write_text("{CORRUPT_JSON!!!", encoding="utf-8")
            r_heal = connectors.fetch_qsmind_prices("egypt", "cement", use_cache=True)
            if r_heal.get("status") != "ok":
                raise AssertionError(f"Corrupt cache failed to self-heal: {r_heal}")
            traps += 1

            # 12. Symlink cache dir rejection
            sym_target = Path(td) / "real_dir"
            sym_target.mkdir(mode=0o700)
            sym_link = Path(td) / "sym_cache"
            sym_link.symlink_to(sym_target)
            if connectors._ensure_private_dir(sym_link):
                raise AssertionError("Symlink cache dir was not rejected by _ensure_private_dir()!")
            traps += 1
    finally:
        connectors._reset_qsmind_circuit_breaker()
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        server.shutdown()
        server.server_close()

    return traps


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CostAnatomy v0.0.1 Brutal Exhaustion & Torture Stress Suite")
    ap.add_argument("--cases", type=int, default=10050, help="Randomized differential fuzz Cost Graphs (default: 10050)")
    ap.add_argument("--threads", type=int, default=16, help="Worker threads for contention stress (default: 16)")
    ap.add_argument("--skip-scale", action="store_true", help="Skip 1,000/2,000-stage mega scale benchmark")
    ap.add_argument("--skip-libreoffice", action="store_true", help="Skip headless LibreOffice recalculation")
    ap.add_argument("--output", type=Path, default=None, help="Optional JSON report output path")
    args = ap.parse_args(argv)

    t_start = time.perf_counter()
    print(f"=== CostAnatomy v0.0.1 Brutal Exhaustion Suite (active_backend={_backend.get_active_backend()}, rust_ext={_backend.has_rust_extension()}) ===")

    print(f"\n[1/4] Differential Fuzzing {args.cases:,} Cost Graphs (4 Roles x 3 Depths x 6 Buildups x 9 Currencies)...")
    p1 = run_pillar_1_differential_fuzz(args.cases, skip_libreoffice=args.skip_libreoffice)
    print(
        f"  -> PASS: {p1['cases_evaluated']:,} graphs | 0.00-minor-unit drift={p1['minor_unit_discrepancies']} "
        f"| Metamorphic={p1['metamorphic_invariants_verified']} | LO Py={p1['libreoffice_py_workbooks_recalculated']} "
        f"| LO Rs={p1['libreoffice_rs_workbooks_recalculated']} | {p1['elapsed_seconds']}s"
    )

    p2: list[dict[str, Any]] = []
    if not args.skip_scale:
        print("\n[2/4] Extreme Scale & Memory Exhaustion (1,000 Stages / 5,000 Comps & 2,000 Stages / 10,000 Comps)...")
        p2 = run_pillar_2_extreme_scale(skip_libreoffice=args.skip_libreoffice)
        for r in p2:
            print(
                f"  -> PASS: {r['stages']} stages / {r['components']} comps | Py={r['pure_python_analyze_ms']}ms "
                f"| Hybrid={r['hybrid_rust_analyze_ms']}ms ({r['hybrid_speedup_x']}x) "
                f"| FullRust={r['full_rust_kernel_ms']}ms ({r['full_rust_speedup_x']}x) "
                f"| XLSX={r['python_xlsx_export_ms']}ms (Rs={r['rust_xlsx_export_ms']}ms) "
                f"| cellXfs={r['cell_xfs_count']} | maxF={r['max_formula_chars']}ch "
                f"| PeakRSS={r['process_peak_rss_mb']}MB | LO_0_err={r['libreoffice_stripped_cache_zero_errors']}"
            )

    print(f"\n[3/4] Multi-Thread Contention Stress ({args.threads} worker threads)...")
    p3 = run_pillar_3_multithread_contention(workers=args.threads, rounds_per_worker=16)
    print(
        f"  -> PASS: {p3['total_concurrent_jobs']} concurrent jobs across {p3['worker_threads']} threads "
        f"| races={p3['race_or_drift_failures']} | {p3['elapsed_ms']}ms | PeakRSS={p3['rss_after_mb']}MB"
    )

    print("\n[4/4] Adversarial Chaos & Mock-Server Connector Torture...")
    p4 = run_pillar_4_adversarial_and_connector_chaos()
    print(
        f"  -> PASS: {p4['engine_and_exporter_adversarial_traps_passed']} engine/XSS/formula/JSON-bomb traps "
        f"+ {p4['connector_mock_server_chaos_traps_passed']} live HTTP chaos traps"
    )

    report = {
        "benchmark_date": date.today().isoformat(),
        "version": "0.0.1",
        "active_backend": _backend.get_active_backend(),
        "has_rust_extension": _backend.has_rust_extension(),
        "total_elapsed_seconds": round(time.perf_counter() - t_start, 2),
        "pillar_1_differential_fuzz": p1,
        "pillar_2_extreme_scale": p2,
        "pillar_3_multithread_contention": p3,
        "pillar_4_adversarial_chaos": p4,
    }
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nSaved exhaustion stress report -> {args.output}")
    print(f"\nALL 4 EXHAUSTION STRESS PILLARS PASSED IN {report['total_elapsed_seconds']}s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
