"""Single-file offline Warm Editorial interactive HTML exporter for CostAnatomy.

Zero external dependencies (100% Python 3 Standard Library).
Features:
  - Warm editorial aesthetic (#FAF9F5 cream ground, #F3F1EA sand surfaces, #141413 charcoal ink, #C96442 terracotta focus)
  - Hardened `<script>` JSON serialization (`\\u003c`, `\\u003e`, `\\u0026`, `\\u2028`, `\\u2029`) & DOM HTML escaping
  - Exact BigInt 24-decimal fixed-point ROUND_HALF_UP math matching Python Decimal & Excel OOXML to 0.00
  - Live editable Unit Costs & Amortization Quantity (1/Q lump-sum scaling), AACE Class, pure B&W Print & RTL support
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import __version__


LOGO_SVG_INLINE = (
    '<svg width="38" height="38" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" style="flex-shrink:0">'
    '<path fill="#141413" d="M83.11,81.11A44.00,44.00 0 0,1 25.58,85.19L35.77,74.99A29.80,29.80 0 0,0 73.07,71.07Z '
    'M16.81,76.42A44.00,44.00 0 0,1 78.42,14.81L68.23,25.01A29.80,29.80 0 0,0 27.01,66.23Z"/>'
    '<path fill="#C96442" d="M68.69,66.69A23.60,23.60 0 0,1 40.10,70.38L46.37,64.12A15.20,15.20 0 0,0 62.75,60.75Z '
    'M31.62,61.90A23.60,23.60 0 0,1 63.90,29.62L57.63,35.88A15.20,15.20 0 0,0 37.88,55.63Z '
    'M15.02,83.02L85.02,13.02L88.98,16.98L18.98,86.98Z"/>'
    '<circle cx="52.0" cy="50.0" r="8.2" fill="#C96442"/>'
    "</svg>"
)

_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
    '<rect width="100" height="100" rx="20" fill="#FAF9F5"/>'
    '<g transform="translate(8,8) scale(0.84)">'
    '<path fill="#141413" d="M83.11,81.11A44.00,44.00 0 0,1 25.58,85.19L35.77,74.99A29.80,29.80 0 0,0 73.07,71.07Z '
    'M16.81,76.42A44.00,44.00 0 0,1 78.42,14.81L68.23,25.01A29.80,29.80 0 0,0 27.01,66.23Z"/>'
    '<path fill="#C96442" d="M68.69,66.69A23.60,23.60 0 0,1 40.10,70.38L46.37,64.12A15.20,15.20 0 0,0 62.75,60.75Z '
    'M31.62,61.90A23.60,23.60 0 0,1 63.90,29.62L57.63,35.88A15.20,15.20 0 0,0 37.88,55.63Z '
    'M15.02,83.02L85.02,13.02L88.98,16.98L18.98,86.98Z"/>'
    '<circle cx="52.0" cy="50.0" r="8.2" fill="#C96442"/>'
    "</g></svg>"
)
FAVICON_DATA_URI = "data:image/svg+xml," + quote(_FAVICON_SVG, safe=",/:")


def export_to_html(result: dict[str, Any], output_path: str | Path) -> Path:
    proj = result["project"]
    summ = result["summary"]
    cur = proj["target_currency"]
    unit = proj["item_unit"]
    base_qty = proj.get("analysis_quantity_exact")
    if base_qty is None:
        base_qty = proj["analysis_quantity"]

    safe_json = (
        json.dumps(result, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )

    non_rec_total = summ.get("non_recoverable_tax_per_unit", 0.0) + summ.get(
        "embedded_non_recoverable_input_tax_per_unit", 0.0
    )

    quote_card_html = ""
    if result.get("quote_check"):
        qc = result["quote_check"]
        quote_card_html = f"""
        <div class="kpi">
          <div class="kpi-label">Quoted Price Variance</div>
          <div class="kpi-val" id="kpi-variance">{qc['variance_pct']:+.1f}%</div>
          <div class="kpi-sub" id="kpi-variance-sub">Quote {qc['quoted_unit_price']:,.2f} vs Direct Cost {qc['should_cost_net_rate']:,.2f} ({qc['variance_amount']:+,.2f}, {html.escape(qc['status'])})</div>
        </div>
        """

    market_card_html = ""
    if result.get("market_reconciliation"):
        mr = result["market_reconciliation"]
        market_card_html = f"""
        <div class="kpi">
          <div class="kpi-label">Market Triangulation (RP 110R-20)</div>
          <div class="kpi-val" id="kpi-mkt-range">{mr['market_low']:,.2f} – {mr['market_high']:,.2f}</div>
          <div class="kpi-sub" id="kpi-mkt-status">{html.escape(mr['status'])} ({mr['position_in_envelope_pct']:.1f}% in envelope)</div>
        </div>
        """

    diagnostics_section_html = ""
    if result.get("diagnostics"):
        diag_items = "".join(
            f"<li><strong class='mono'>{html.escape(str(dg.get('code', 'DIAGNOSTIC')))}:</strong> "
            f"<span dir='auto'>{html.escape(str(dg.get('message', '')))}</span></li>"
            for dg in result["diagnostics"]
        )
        diagnostics_section_html = f"""
  <h2><span>Cold-Eye Risk &amp; Volatility Diagnostics (AACE RP 31R-03)</span></h2>
  <ul class="diag-list">{diag_items}</ul>
"""

    sensitivity_rows = "".join(
        f"<tr>"
        f"<td dir='auto'>{html.escape(str(d['driver']))}</td>"
        f"<td class='mono'>{html.escape(str(d['driver_type']))}</td>"
        f"<td class='num'>{d['delta_minus_10_pct']:+,.2f}</td>"
        f"<td class='num'>{d['delta_plus_10_pct']:+,.2f}</td>"
        f"<td class='num'>{d['delta_plus_20_pct']:+,.2f}</td>"
        f"</tr>"
        for d in (result.get("sensitivity") or [])
    )

    sources_rows = "".join(
        f"<tr>"
        f"<td dir='auto'>{html.escape(str(s['item']))}</td>"
        f"<td class='mono'>{html.escape(str(s['confidence']))}</td>"
        f"<td class='mono'>{html.escape(str(s['as_of'] or '-'))}</td>"
        f"<td class='url' dir='auto'>{html.escape(str(s['source_url'] or 'Engineering / user input'))}</td>"
        f"</tr>"
        for s in (result.get("sources_ledger") or [])
    )

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<meta name="color-scheme" content="light"/>
<link rel="icon" type="image/svg+xml" href="{FAVICON_DATA_URI}"/>
<title>CostAnatomy — {html.escape(str(proj['item_name']))}</title>
<style>
  :root {{
    color-scheme: light;
    --bg: #FAF9F5;
    --surface: #F3F1EA;
    --ink: #141413;
    --muted: #6E6A61;
    --border: #E8E6DC;
    --border-strong: #141413;
    --accent: #C96442;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 28px 20px 60px;
    background: var(--bg);
    color: var(--ink);
    font-family: "IBM Plex Sans", "IBM Plex Sans Arabic", -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif;
    font-size: 14px;
    line-height: 1.55;
    font-variant-numeric: tabular-nums;
  }}
  .wrap {{ max-width: 1080px; margin: 0 auto; }}
  header {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    border-bottom: 2px solid var(--border-strong);
    padding-bottom: 14px;
    margin-bottom: 20px;
  }}
  .brand {{ display: flex; align-items: center; gap: 12px; }}
  .brand-name {{ font-size: 18px; font-weight: 700; letter-spacing: -0.02em; }}
  .brand-sub {{ font-size: 12px; color: var(--muted); }}
  h1 {{ margin: 6px 0 4px; font-size: 22px; font-weight: 700; letter-spacing: -0.02em; }}
  .meta {{ font-size: 12px; color: var(--muted); }}
  .comp-note {{ display: block; font-size: 11px; color: var(--muted); margin-top: 2px; }}
  .dep-tag {{
    display: inline-block;
    margin-left: 6px;
    padding: 1px 5px;
    border: 1px solid var(--border);
    background: var(--surface);
    font-size: 11px;
    color: var(--muted);
    font-weight: 400;
  }}
  .badge {{
    display: inline-block;
    border: 1px solid var(--border-strong);
    background: var(--surface);
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.03em;
    white-space: nowrap;
  }}
  .kpis {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 12px;
    margin-bottom: 24px;
  }}
  .kpi {{
    background: var(--surface);
    border: 1px solid var(--border);
    padding: 14px 16px;
  }}
  .kpi-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
  .kpi-val {{ font-size: 22px; font-weight: 700; margin: 4px 0; }}
  .kpi-sub {{ font-size: 12px; color: var(--muted); }}
  h2 {{
    font-size: 15px;
    font-weight: 700;
    margin: 26px 0 10px;
    padding-bottom: 6px;
    border-bottom: 1px solid var(--border-strong);
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    justify-content: space-between;
    align-items: center;
  }}
  .flow {{
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-bottom: 18px;
  }}
  .flow-row {{
    background: var(--surface);
    border: 1px solid var(--border);
    padding: 10px 14px;
    display: grid;
    grid-template-columns: 34px 1.6fr 1.1fr 1.6fr minmax(110px, auto) 70px;
    gap: 10px;
    align-items: center;
  }}
  .step-num {{ font-weight: 700; font-size: 12px; color: var(--accent); }}
  .bar-track {{ width: 100%; height: 10px; background: var(--bg); border: 1px solid var(--border); }}
  .bar-fill {{ height: 100%; background: var(--ink); }}
  .table-scroll {{
    width: 100%;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    margin-bottom: 18px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    background: var(--bg);
    border: 1px solid var(--border);
  }}
  th, td {{
    border: 1px solid var(--border);
    padding: 7px 10px;
    text-align: left;
    vertical-align: top;
  }}
  th {{ background: var(--surface); font-weight: 700; font-size: 12px; }}
  .num, td.num, th.num {{ direction: ltr; text-align: right; white-space: nowrap; }}
  .mono {{ font-family: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }}
  .url {{ word-break: break-all; font-size: 12px; color: var(--muted); }}
  .stage-hdr td {{ background: var(--surface); font-weight: 700; border-left: 3px solid var(--accent); }}
  .stage-sub td {{ font-weight: 700; background: var(--bg); border-top: 1px solid var(--border-strong); }}
  .diag-list {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-left: 3px solid var(--accent);
    padding: 12px 16px 12px 32px;
    margin: 0 0 18px;
    font-size: 13px;
  }}
  .diag-list li {{ margin-bottom: 6px; }}
  .diag-list li:last-child {{ margin-bottom: 0; }}
  input.edit-num, input.edit-qty {{
    width: 104px;
    padding: 3px 6px;
    border: 1px solid #C8C4B8;
    background: var(--bg);
    color: var(--ink);
    text-align: right;
    font: inherit;
    transition: border-color 0.12s ease, box-shadow 0.12s ease;
  }}
  input.edit-qty {{ width: 88px; font-size: 12px; padding: 1px 5px; }}
  input.edit-num:hover, input.edit-qty:hover {{ border-color: var(--accent); }}
  input.edit-num:focus, input.edit-qty:focus {{
    outline: none;
    border-color: var(--accent);
    box-shadow: 0 0 0 2px rgba(201, 100, 66, 0.20);
  }}
  button.reset-btn {{
    background: var(--bg);
    color: var(--ink);
    border: 1px solid var(--border-strong);
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: background 0.12s ease, color 0.12s ease, border-color 0.12s ease;
  }}
  button.reset-btn:hover {{ background: var(--ink); color: var(--bg); }}
  button.reset-btn:active {{ background: var(--accent); border-color: var(--accent); color: var(--bg); }}
  button.reset-btn:focus-visible {{
    outline: none;
    border-color: var(--accent);
    box-shadow: 0 0 0 2px rgba(201, 100, 66, 0.24);
  }}
  footer {{
    margin-top: 32px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
    font-size: 12px;
    color: var(--muted);
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    justify-content: space-between;
  }}
  @media (max-width: 760px) {{
    body {{ padding: 16px 12px 40px; }}
    .flow-row {{
      grid-template-columns: 32px 1fr auto;
      gap: 6px 8px;
    }}
    .flow-title {{ grid-column: 2 / 4; }}
    .flow-actor {{ grid-column: 2 / 4; }}
    .flow-bar {{ grid-column: 2 / 4; }}
    .flow-cost {{ grid-column: 2 / 3; text-align: left; }}
    .flow-share {{ grid-column: 3 / 4; }}
  }}
  @media print {{
    :root {{
      --bg: #FFFFFF;
      --surface: #FFFFFF;
      --ink: #000000;
      --muted: #333333;
      --border: #CCCCCC;
      --border-strong: #000000;
      --accent: #000000;
    }}
    body {{ background: #FFFFFF; color: #000000; padding: 0; font-size: 11px; }}
    .wrap {{ max-width: 100%; }}
    th, .stage-hdr td {{ background: #F2F2F2 !important; }}
    .kpi, .flow-row, table, .stage-sub td, .diag-list {{ background: #FFFFFF !important; }}
    .bar-fill, th, .stage-hdr td, .stage-sub td {{
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    .reset-btn {{ display: none !important; }}
    .table-scroll {{ overflow: visible !important; }}
    input.edit-num, input.edit-qty {{
      border: none;
      padding: 0;
      width: auto;
      background: transparent;
      -moz-appearance: textfield;
    }}
    input.edit-num::-webkit-outer-spin-button,
    input.edit-num::-webkit-inner-spin-button,
    input.edit-qty::-webkit-outer-spin-button,
    input.edit-qty::-webkit-inner-spin-button {{
      -webkit-appearance: none;
      margin: 0;
    }}
    .kpi, .flow-row, tr {{ break-inside: avoid; page-break-inside: avoid; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <div class="brand">
        {LOGO_SVG_INLINE}
        <div>
          <div class="brand-name">CostAnatomy</div>
          <div class="brand-sub">Dissect every rate down to its raw origin.</div>
        </div>
      </div>
      <h1 dir="auto">{html.escape(str(proj['item_name']))}</h1>
      <div class="meta" dir="auto">
        Asker Role: {html.escape(str(proj.get('asker_role') or 'Main Contractor'))} (Excl. Asker OH&amp;P) &middot;
        Location: {html.escape(str(proj.get('location') or 'N/A'))} &middot;
        Unit: 1 {html.escape(str(unit))} (Amortization Qty: <input id="inp-analysis-qty" class="edit-qty" type="number" step="any" min="0.0001" aria-label="Amortization Quantity" value="{float(base_qty):g}"/> {html.escape(str(unit))}) &middot;
        Depth: <span class="mono">{html.escape(str(proj.get('depth_level', '')))}</span> &middot;
        Date: {html.escape(str(proj.get('analysis_date') or 'N/A'))}
      </div>
      {f"<div class='meta' dir='auto'>Spec: {html.escape(str(proj['specification_summary']))}</div>" if proj.get('specification_summary') else ""}
    </div>
    <div>
      <span class="badge" id="hdr-aace-badge">{html.escape(str(summ['aace_class']))}</span>
    </div>
  </header>

  <section class="kpis">
    <div class="kpi">
      <div class="kpi-label">Direct Cost to Asker (Excl. Asker OH&amp;P)</div>
      <div class="kpi-val" id="kpi-net">{summ['net_unit_rate_ex_recoverable_tax']:,.2f} {html.escape(str(cur))}</div>
      <div class="kpi-sub" id="kpi-nonrec-sub">per 1 {html.escape(str(unit))}{f" (Incl. {non_rec_total:,.2f} non-rec. tax)" if non_rec_total > 0 else " (Ready for BOQ)"}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Cash Outlay Incl. Recoverable Tax</div>
      <div class="kpi-val" id="kpi-gross">{summ['gross_unit_rate_incl_tax']:,.2f} {html.escape(str(cur))}</div>
      <div class="kpi-sub" id="kpi-tax">Recoverable Tax: {summ['recoverable_tax_per_unit']:,.2f} {html.escape(str(cur))}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Upstream Actor Margins</div>
      <div class="kpi-val" id="kpi-margins">{summ['total_actor_margins_share_pct']:.1f}%</div>
      <div class="kpi-sub" id="kpi-margins-amt">{summ['total_actor_margins_per_unit']:,.2f} {html.escape(str(cur))}/{html.escape(str(unit))}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">AACE 80% Confidence Band</div>
      <div class="kpi-val" id="kpi-band">{summ['confidence_band_low_rate']:,.2f} – {summ['confidence_band_high_rate']:,.2f}</div>
      <div class="kpi-sub" id="kpi-aace-label">{html.escape(str(summ['aace_label']))}</div>
    </div>
    {quote_card_html}
    {market_card_html}
  </section>

  <h2><span>1. End-to-End Supply-Chain Flow</span><span class="meta">Raw Origin &rarr; Direct Cost to Asker</span></h2>
  <div class="flow" id="flow-container"></div>

  <h2>
    <span>2. Interactive Cost Dissection (Edit Unit Costs or Amortization Qty Live)</span>
    <button class="reset-btn" id="btn-reset" type="button">Reset Baseline</button>
  </h2>
  <div class="table-scroll">
    <table>
      <thead>
        <tr>
          <th>Stage / Item</th>
          <th>Actor</th>
          <th class="num">Net Qty</th>
          <th class="num">Loss Mult</th>
          <th class="num">Unit Cost (Editable)</th>
          <th>Curr.</th>
          <th class="num">FX</th>
          <th class="num">Cost ({html.escape(str(cur))}/{html.escape(str(unit))})</th>
          <th>Confidence</th>
        </tr>
      </thead>
      <tbody id="dissection-body"></tbody>
    </table>
  </div>
  {diagnostics_section_html}
  <h2><span>3. Top Sensitivity Drivers (Engine Baseline)</span></h2>
  <div class="table-scroll">
    <table>
      <thead>
        <tr>
          <th>Driver</th>
          <th>Type</th>
          <th class="num">-10% ({html.escape(str(cur))})</th>
          <th class="num">+10% ({html.escape(str(cur))})</th>
          <th class="num">+20% ({html.escape(str(cur))})</th>
        </tr>
      </thead>
      <tbody>
        {sensitivity_rows or '<tr><td colspan="5">No sensitivity drivers computed.</td></tr>'}
      </tbody>
    </table>
  </div>

  <h2><span>4. Sources &amp; Provenance Ledger</span></h2>
  <div class="table-scroll">
    <table>
      <thead>
        <tr>
          <th>Stage / Component</th>
          <th>Confidence</th>
          <th>As Of</th>
          <th>Source URL / Reference</th>
        </tr>
      </thead>
      <tbody>
        {sources_rows or '<tr><td colspan="4">No external sources recorded.</td></tr>'}
      </tbody>
    </table>
  </div>

  <footer>
    <span>Generated by CostAnatomy v{html.escape(__version__)} (Zero-Dependency Deterministic Engine)</span>
    <span>Basic Black &amp; White &middot; Single-File Offline Report</span>
  </footer>
</div>

<script id="costanatomy-runtime">
const BASE_DATA = {safe_json};
let state = JSON.parse(JSON.stringify(BASE_DATA));

const DEC_SCALE = 10n ** 24n;
const CENTS_DIV = 10n ** 22n;
const HALF_CENT = CENTS_DIV / 2n;

const AACE_BANDS = {{
  'Class 1': {{ label: 'Check / Pre-Bid (65-100% def)', lowPct: -5, highPct: 10 }},
  'Class 2': {{ label: 'Control / Tender (30-75% def)', lowPct: -10, highPct: 15 }},
  'Class 3': {{ label: 'Budget / Semi-Detailed (10-40% def)', lowPct: -15, highPct: 20 }},
  'Class 4': {{ label: 'Feasibility / Study (1-15% def)', lowPct: -20, highPct: 30 }},
  'Class 5': {{ label: 'Concept Screening (0-2% def)', lowPct: -30, highPct: 50 }},
}};

function escHtml(str) {{
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}}

function toScaled(val) {{
  if (typeof val === 'bigint') return val;
  if (val == null) return 0n;
  let s = typeof val === 'string' ? val.trim() : String(Number(val));
  if (!s || s === 'NaN' || s === 'Infinity' || s === '-Infinity') return 0n;
  let sign = 1n;
  if (s[0] === '-') {{ sign = -1n; s = s.slice(1); }}
  else if (s[0] === '+') {{ s = s.slice(1); }}
  let exp = 0;
  const eIdx = s.search(/[eE]/);
  if (eIdx !== -1) {{
    exp = parseInt(s.slice(eIdx + 1), 10);
    s = s.slice(0, eIdx);
  }}
  const dot = s.indexOf('.');
  let digits = s;
  let fracLen = 0;
  if (dot !== -1) {{
    digits = s.slice(0, dot) + s.slice(dot + 1);
    fracLen = s.length - dot - 1;
  }}
  if (!/^[0-9]+$/.test(digits)) return 0n;
  digits = digits.replace(/^0+/, '') || '0';
  const shift = 24 + exp - fracLen;
  let bi = BigInt(digits);
  if (shift >= 0) {{
    bi *= (10n ** BigInt(shift));
  }} else {{
    const div = 10n ** BigInt(-shift);
    bi = (bi + div / 2n) / div;
  }}
  return sign * bi;
}}

function mulScaled(...vals) {{
  let acc = DEC_SCALE;
  for (const v of vals) {{
    const sv = toScaled(v);
    const prod = acc * sv;
    const sign = prod < 0n ? -1n : 1n;
    const absP = prod < 0n ? -prod : prod;
    acc = sign * ((absP + DEC_SCALE / 2n) / DEC_SCALE);
  }}
  return acc;
}}

function divScaled(numVal, denVal) {{
  const n = toScaled(numVal);
  const d = toScaled(denVal);
  if (d === 0n) return 0n;
  const sign = (n < 0n) !== (d < 0n) ? -1n : 1n;
  const absN = n < 0n ? -n : n;
  const absD = d < 0n ? -d : d;
  return sign * ((absN * DEC_SCALE + absD / 2n) / absD);
}}

const MAX_ULP_NUDGE = CENTS_DIV / 1000n;

function round2Scaled(sc) {{
  if (sc === 0n) return 0n;
  const sign = sc < 0n ? -1n : 1n;
  const abs = sc < 0n ? -sc : sc;
  let nudge = abs >> 50n;
  if (nudge > MAX_ULP_NUDGE) nudge = MAX_ULP_NUDGE;
  const cents = (abs + nudge + HALF_CENT) / CENTS_DIV;
  return sign * cents * CENTS_DIV;
}}

function scaledToNum2(sc) {{
  const cents = (round2Scaled(sc)) / CENTS_DIV;
  return Number(cents) / 100;
}}

function round2(val) {{
  if (typeof val === 'bigint') return scaledToNum2(val);
  if (typeof val === 'number' && (!Number.isFinite(val) || val === 0)) return 0;
  return scaledToNum2(toScaled(val));
}}

function fmt(n) {{
  return Number(n).toLocaleString('en-US', {{ minimumFractionDigits: 2, maximumFractionDigits: 2 }});
}}

function classifyAaceScaled(confTotalsSc, totalNetSc) {{
  if (totalNetSc <= 0n) return 'Class 5';
  const v = confTotalsSc.verified_quote || 0n;
  const o = confTotalsSc.official_index || 0n;
  const b = confTotalsSc.benchmark || 0n;
  const a = confTotalsSc.assumed || 0n;
  if (v * 100n >= totalNetSc * 70n && a * 100n <= totalNetSc * 5n) return 'Class 1';
  if ((v + o) * 100n >= totalNetSc * 65n && a * 100n <= totalNetSc * 15n) return 'Class 2';
  if ((v + o + b) * 100n >= totalNetSc * 75n && a * 100n <= totalNetSc * 25n) return 'Class 3';
  if (a * 100n <= totalNetSc * 55n) return 'Class 4';
  return 'Class 5';
}}

function computeGraphState(curState) {{
  let runningNetSc = 0n;
  let totalRecTaxSc = 0n;
  let totalNonRecTaxSc = 0n;
  let totalEmbRecSc = 0n;
  let totalEmbNonRecSc = 0n;
  let totalMarginsSc = 0n;

  const confTotalsSc = {{
    verified_quote: 0n,
    official_index: 0n,
    benchmark: 0n,
    assumed: 0n,
  }};

  const proj = curState.project || {{}};
  const baseQty = proj.analysis_quantity_exact != null ? proj.analysis_quantity_exact : (proj.analysis_quantity || 1);
  const liveQty = proj._live_qty != null ? proj._live_qty : baseQty;
  const qtyScaledActive = Number(liveQty) > 0 && Number(liveQty) !== Number(baseQty);

  const computedStages = (curState.stages || []).map((st) => {{
    let stageDirectSc = 0n;
    const comps = (st.components || []).map((c) => {{
      let netQtySc;
      if (qtyScaledActive && c.cost_basis === 'lump_sum_amortized') {{
        if (c.raw_quantity_input != null) {{
          const conv = c.conversion_multiplier != null ? c.conversion_multiplier : 1;
          netQtySc = mulScaled(divScaled(c.raw_quantity_input, liveQty), conv);
        }} else {{
          netQtySc = divScaled(mulScaled(c.net_qty_per_unit, baseQty), liveQty);
        }}
      }} else {{
        netQtySc = toScaled(c.net_qty_per_unit);
      }}
      const netQtyNum = Number(netQtySc) / 1e24;
      const grossQtySc = mulScaled(netQtySc, c.loss_multiplier);
      const costSc = round2Scaled(mulScaled(grossQtySc, c.unit_cost_native, c.fx_rate));
      stageDirectSc += costSc;

      const cConf = c.confidence || 'assumed';
      confTotalsSc[cConf] = (confTotalsSc[cConf] || 0n) + costSc;

      if (c.includes_tax_pct && Number(c.includes_tax_pct) > 0) {{
        const incSc = toScaled(c.includes_tax_pct);
        const ucSc = toScaled(c.unit_cost_native);
        if (c.tax_recoverable !== false) {{
          totalEmbRecSc += round2Scaled(mulScaled(grossQtySc, ucSc, incSc, c.fx_rate));
        }} else {{
          const exUcSc = divScaled(ucSc, DEC_SCALE + incSc);
          totalEmbNonRecSc += round2Scaled(mulScaled(grossQtySc, ucSc - exUcSc, c.fx_rate));
        }}
      }}

      return {{
        ...c,
        effNetQty: netQtyNum,
        grossQty: Number(grossQtySc) / 1e24,
        cost: scaledToNum2(costSc),
      }};
    }});

    let addersTotalSc = 0n;
    const adders = (st.percentage_adders || []).map((a) => {{
      let baseSc = stageDirectSc;
      if (a.basis === 'stage_total') baseSc = stageDirectSc + addersTotalSc;
      else if (a.basis === 'cumulative_cost') baseSc = runningNetSc + stageDirectSc + addersTotalSc;
      const amtSc = round2Scaled(mulScaled(baseSc, a.pct));
      addersTotalSc += amtSc;
      const aConf = a.confidence || 'assumed';
      confTotalsSc[aConf] = (confTotalsSc[aConf] || 0n) + amtSc;
      return {{ ...a, amt: scaledToNum2(amtSc) }};
    }});

    const preMarginSc = stageDirectSc + addersTotalSc;
    let marginAmtSc = 0n;
    if (st.margin && Number(st.margin.pct) > 0) {{
      let mbaseSc = runningNetSc + preMarginSc;
      if (st.margin.basis === 'stage_direct') mbaseSc = stageDirectSc;
      else if (st.margin.basis === 'stage_total') mbaseSc = preMarginSc;
      const mpctSc = toScaled(st.margin.pct);
      const rawMSc = st.margin.mode === 'markup'
        ? mulScaled(mbaseSc, mpctSc)
        : divScaled(mbaseSc, DEC_SCALE - mpctSc) - mbaseSc;
      marginAmtSc = round2Scaled(rawMSc);
      totalMarginsSc += marginAmtSc;
      const mConf = st.margin.confidence || 'benchmark';
      confTotalsSc[mConf] = (confTotalsSc[mConf] || 0n) + marginAmtSc;
    }}

    let nonRecTaxSc = 0n;
    let recTaxSc = 0n;
    if (st.tax && Number(st.tax.pct) > 0) {{
      let tbaseSc = runningNetSc + preMarginSc + marginAmtSc;
      if (st.tax.basis === 'stage_direct') tbaseSc = stageDirectSc;
      else if (st.tax.basis === 'stage_total') tbaseSc = preMarginSc + marginAmtSc;
      const tamtSc = round2Scaled(mulScaled(tbaseSc, st.tax.pct));
      if (st.tax.recoverable) {{
        recTaxSc = tamtSc;
        totalRecTaxSc += tamtSc;
      }} else {{
        nonRecTaxSc = tamtSc;
        totalNonRecTaxSc += tamtSc;
        const tConf = st.tax.confidence || 'official_index';
        confTotalsSc[tConf] = (confTotalsSc[tConf] || 0n) + tamtSc;
      }}
    }}

    const stageNetSc = preMarginSc + marginAmtSc + nonRecTaxSc;
    runningNetSc += stageNetSc;
    return {{
      ...st,
      comps,
      adders,
      marginAmt: scaledToNum2(marginAmtSc),
      recTax: scaledToNum2(recTaxSc),
      nonRecTax: scaledToNum2(nonRecTaxSc),
      stageNet: scaledToNum2(stageNetSc),
      cumNet: scaledToNum2(runningNetSc),
    }};
  }});

  const aaceClass = classifyAaceScaled(confTotalsSc, runningNetSc);
  const bandCfg = AACE_BANDS[aaceClass] || AACE_BANDS['Class 5'];
  const lowMultSc = toScaled(1 + bandCfg.lowPct / 100);
  const highMultSc = toScaled(1 + bandCfg.highPct / 100);
  const lowRateSc = round2Scaled(mulScaled(runningNetSc, lowMultSc));
  const highRateSc = round2Scaled(mulScaled(runningNetSc, highMultSc));

  const summ = curState.summary || {{}};
  const engineCountsEmbRecInGross = (
    Number(summ.recoverable_tax_per_unit || 0) === 0 &&
    Number(summ.embedded_recoverable_input_tax_per_unit || 0) > 0 &&
    Number(summ.gross_unit_rate_incl_tax || 0) > Number(summ.net_unit_rate_ex_recoverable_tax || 0)
  );
  const grossTaxAddSc = (totalRecTaxSc === 0n && engineCountsEmbRecInGross) ? totalEmbRecSc : totalRecTaxSc;
  const grossRateSc = runningNetSc + grossTaxAddSc;
  const combinedNonRecSc = totalNonRecTaxSc + totalEmbNonRecSc;

  return {{
    runningNet: scaledToNum2(runningNetSc),
    totalRecTax: scaledToNum2(totalRecTaxSc),
    totalEmbRecTax: scaledToNum2(totalEmbRecSc),
    totalNonRecTax: scaledToNum2(combinedNonRecSc),
    grossRate: scaledToNum2(grossRateSc),
    totalMargins: scaledToNum2(totalMarginsSc),
    aaceClass,
    aaceLabel: bandCfg.label,
    lowRate: scaledToNum2(lowRateSc),
    highRate: scaledToNum2(highRateSc),
    liveQty: Number(liveQty),
    computedStages,
  }};
}}

function recomputeAndRender() {{
  const cur = String(state.project.target_currency || '');
  const unit = String(state.project.item_unit || '');
  const res = computeGraphState(state);
  const {{
    runningNet, totalRecTax, totalEmbRecTax, totalNonRecTax, grossRate,
    totalMargins, aaceClass, aaceLabel, lowRate, highRate, computedStages
  }} = res;

  document.getElementById('kpi-net').textContent = fmt(runningNet) + ' ' + cur;
  const elNonRec = document.getElementById('kpi-nonrec-sub');
  if (elNonRec) {{
    elNonRec.textContent = totalNonRecTax > 0
      ? 'per 1 ' + unit + ' (Incl. ' + fmt(totalNonRecTax) + ' non-rec. tax)'
      : 'per 1 ' + unit + ' (Ready for BOQ)';
  }}

  document.getElementById('kpi-gross').textContent = fmt(grossRate) + ' ' + cur;
  const dispRecTax = totalRecTax > 0 ? totalRecTax : (grossRate > runningNet ? totalEmbRecTax : 0);
  document.getElementById('kpi-tax').textContent = 'Recoverable Tax: ' + fmt(dispRecTax) + ' ' + cur;

  const mShare = runningNet > 0 ? (totalMargins / runningNet) * 100 : 0;
  document.getElementById('kpi-margins').textContent = mShare.toFixed(1) + '%';
  document.getElementById('kpi-margins-amt').textContent = fmt(totalMargins) + ' ' + cur + '/' + unit;

  document.getElementById('kpi-band').textContent = fmt(lowRate) + ' – ' + fmt(highRate);
  const elBadge = document.getElementById('hdr-aace-badge');
  if (elBadge) elBadge.textContent = aaceClass;
  const elAaceLbl = document.getElementById('kpi-aace-label');
  if (elAaceLbl) elAaceLbl.textContent = aaceLabel;

  if (state.quote_check) {{
    const q = Number(state.quote_check.quoted_unit_price);
    const vAmt = round2(q - runningNet);
    const vPct = runningNet > 0 ? (vAmt / runningNet) * 100 : 0;
    const exFloor = round2(runningNet - totalMargins);
    let qStatus = 'WITHIN_BAND';
    if (q < exFloor) qStatus = 'BELOW_DIRECT_FLOOR';
    else if (q < lowRate) qStatus = 'BELOW_LOW_BAND';
    else if (q > highRate) qStatus = 'ABOVE_HIGH_BAND';

    const elV = document.getElementById('kpi-variance');
    const elS = document.getElementById('kpi-variance-sub');
    if (elV) elV.textContent = (vPct >= 0 ? '+' : '') + vPct.toFixed(1) + '%';
    if (elS) {{
      elS.textContent = 'Quote ' + fmt(q) + ' vs Direct Cost ' + fmt(runningNet) +
        ' (' + (vAmt >= 0 ? '+' : '') + fmt(vAmt) + ', ' + qStatus + ')';
    }}
  }}

  if (state.market_reconciliation) {{
    const mLow = Number(state.market_reconciliation.market_low);
    const mHigh = Number(state.market_reconciliation.market_high);
    let mStatus = 'RECONCILED_WITHIN_MARKET';
    if (runningNet < mLow) mStatus = 'BELOW_MARKET_FLOOR';
    else if (runningNet > mHigh) mStatus = 'ABOVE_MARKET_CEILING';
    const span = mHigh - mLow;
    const posPct = span > 0 ? ((runningNet - mLow) / span) * 100 : 50.0;
    const elMs = document.getElementById('kpi-mkt-status');
    if (elMs) elMs.textContent = mStatus + ' (' + posPct.toFixed(1) + '% in envelope)';
  }}

  const flowEl = document.getElementById('flow-container');
  flowEl.innerHTML = computedStages.map((st) => {{
    const share = runningNet > 0 ? (st.stageNet / runningNet) * 100 : 0;
    const barW = Math.min(100, Math.max(0, share));
    const depsHtml = Array.isArray(st.depends_on) && st.depends_on.length > 0
      ? `<span class="dep-tag mono">&larr; ${{st.depends_on.map(escHtml).join(', ')}}</span>`
      : '';
    return `
      <div class="flow-row">
        <div class="step-num">#${{escHtml(String(st.order))}}</div>
        <div class="flow-title" dir="auto"><strong>${{escHtml(st.name)}}</strong>${{depsHtml}}</div>
        <div class="meta flow-actor" dir="auto">${{escHtml(st.actor)}}</div>
        <div class="bar-track flow-bar"><div class="bar-fill" style="width:${{barW}}%"></div></div>
        <div class="num flow-cost"><strong>${{fmt(st.stageNet)}}</strong></div>
        <div class="num mono flow-share">${{share.toFixed(1)}}%</div>
      </div>`;
  }}).join('');

  const tbody = document.getElementById('dissection-body');
  let htmlRows = '';
  computedStages.forEach((st, sIdx) => {{
    const depsHdr = Array.isArray(st.depends_on) && st.depends_on.length > 0
      ? ` <span class="dep-tag mono">&larr; ${{st.depends_on.map(escHtml).join(', ')}}</span>`
      : '';
    htmlRows += `<tr class="stage-hdr"><td colspan="9" dir="auto">Stage ${{escHtml(String(st.order))}}: ${{escHtml(st.name)}} &mdash; ${{escHtml(st.actor)}}${{depsHdr}}</td></tr>`;
    st.comps.forEach((c, cIdx) => {{
      const nq = c.effNetQty;
      const qtyDisp = nq < 0.001 && nq > 0
        ? nq.toExponential(2)
        : nq.toFixed(4);
      const ucNum = Number(c.unit_cost_native);
      const ucAttr = Number.isFinite(ucNum) ? String(ucNum) : '0';
      const basisTag = c.cost_basis === 'lump_sum_amortized' ? ' &middot; 1/Q amortized' : '';
      const noteLine = c.notes ? `<span class="comp-note" dir="auto">${{escHtml(c.notes)}}</span>` : '';
      htmlRows += `
        <tr>
          <td dir="auto">${{escHtml(c.name)}} <span class="meta">(${{escHtml(c.unit)}}${{basisTag}})</span>${{noteLine}}</td>
          <td dir="auto">${{escHtml(st.actor)}}</td>
          <td class="num">${{qtyDisp}}</td>
          <td class="num">${{Number(c.loss_multiplier).toFixed(4)}}</td>
          <td class="num"><input class="edit-num" type="number" step="any" min="0" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(ucAttr)}}"/></td>
          <td class="mono">${{escHtml(c.currency)}}</td>
          <td class="num">${{Number(c.fx_rate).toFixed(4)}}</td>
          <td class="num">${{fmt(c.cost)}}</td>
          <td class="mono">${{escHtml(c.confidence)}}</td>
        </tr>`;
    }});
    st.adders.forEach((a) => {{
      htmlRows += `
        <tr>
          <td dir="auto">${{escHtml(a.name)}} <span class="meta">(${{(Number(a.pct)*100).toFixed(1)}}% on ${{escHtml(a.basis)}})</span></td>
          <td dir="auto">${{escHtml(st.actor)}}</td>
          <td class="num">&mdash;</td><td class="num">&mdash;</td><td class="num">&mdash;</td>
          <td class="mono">%</td><td class="num">&mdash;</td>
          <td class="num">${{fmt(a.amt)}}</td>
          <td class="mono">${{escHtml(a.confidence)}}</td>
        </tr>`;
    }});
    if (st.margin && Number(st.margin.pct) > 0) {{
      htmlRows += `
        <tr>
          <td dir="auto">${{escHtml(st.margin.label)}} <span class="meta">(${{(Number(st.margin.pct)*100).toFixed(1)}}% ${{escHtml(st.margin.mode)}})</span></td>
          <td dir="auto">${{escHtml(st.actor)}}</td>
          <td class="num">&mdash;</td><td class="num">&mdash;</td><td class="num">&mdash;</td>
          <td class="mono">%</td><td class="num">&mdash;</td>
          <td class="num">${{fmt(st.marginAmt)}}</td>
          <td class="mono">${{escHtml(st.margin.confidence)}}</td>
        </tr>`;
    }}
    if (st.tax && !st.tax.recoverable && st.nonRecTax > 0) {{
      htmlRows += `
        <tr>
          <td dir="auto">${{escHtml(st.tax.name)}} <span class="meta">(Non-Recoverable, ${{(Number(st.tax.pct)*100).toFixed(2)}}% on ${{escHtml(st.tax.basis)}})</span></td>
          <td dir="auto">${{escHtml(st.actor)}}</td>
          <td class="num">&mdash;</td><td class="num">&mdash;</td><td class="num">&mdash;</td>
          <td class="mono">%</td><td class="num">&mdash;</td>
          <td class="num">${{fmt(st.nonRecTax)}}</td>
          <td class="mono">${{escHtml(st.tax.confidence)}}</td>
        </tr>`;
    }}
    htmlRows += `
      <tr class="stage-sub">
        <td colspan="7" dir="auto">Subtotal &mdash; ${{escHtml(st.name)}} (Cumulative: ${{fmt(st.cumNet)}} ${{escHtml(cur)}})</td>
        <td class="num">${{fmt(st.stageNet)}}</td>
        <td></td>
      </tr>`;
    if (st.recTax > 0 && st.tax) {{
      htmlRows += `
        <tr>
          <td colspan="7" dir="auto">${{escHtml(st.tax.name)}} (Recoverable &mdash; tracked separately)</td>
          <td class="num">${{fmt(st.recTax)}}</td>
          <td class="mono">${{escHtml(st.tax.confidence)}}</td>
        </tr>`;
    }}
  }});
  tbody.innerHTML = htmlRows;

  tbody.querySelectorAll('input.edit-num').forEach((inp) => {{
    inp.addEventListener('change', (e) => {{
      const sIdx = Number(e.target.dataset.s);
      const cIdx = Number(e.target.dataset.c);
      const val = parseFloat(e.target.value);
      if (Number.isFinite(val) && val >= 0) {{
        state.stages[sIdx].components[cIdx].unit_cost_native = val;
        recomputeAndRender();
      }} else {{
        e.target.value = String(state.stages[sIdx].components[cIdx].unit_cost_native);
      }}
    }});
  }});
}}

if (typeof document !== 'undefined') {{
  const qtyInp = document.getElementById('inp-analysis-qty');
  if (qtyInp) {{
    qtyInp.addEventListener('change', (e) => {{
      const val = parseFloat(e.target.value);
      const baseQ = state.project.analysis_quantity_exact != null
        ? state.project.analysis_quantity_exact
        : state.project.analysis_quantity;
      const curQ = state.project._live_qty != null ? state.project._live_qty : baseQ;
      if (Number.isFinite(val) && val > 0) {{
        state.project._live_qty = val;
        recomputeAndRender();
      }} else {{
        e.target.value = String(curQ);
      }}
    }});
  }}
  document.getElementById('btn-reset').addEventListener('click', () => {{
    state = JSON.parse(JSON.stringify(BASE_DATA));
    if (qtyInp) {{
      const baseQ = state.project.analysis_quantity_exact != null
        ? state.project.analysis_quantity_exact
        : state.project.analysis_quantity;
      qtyInp.value = String(baseQ);
    }}
    recomputeAndRender();
  }});
  recomputeAndRender();
}}
</script>
</body>
</html>
"""

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
