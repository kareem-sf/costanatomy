"""Minimalist, Warm Engineering single-file interactive HTML exporter for CostAnatomy.

Zero external dependencies (100% Python 3 Standard Library).
Features:
  - Sleek single-column layout with Warm Light & Warm Dark palettes + System/Light/Dark mode switcher
  - Automatic RTL (Arabic & Mixed Arabic/English) and LTR (pure English), plus live Arabic/English toggle
  - Tailored interactive Rate Build-Up tables (Materials, Crew & Productivity, Equipment & Formwork Reuses)
  - Global Min / Mean / Max market-range scenario switcher + live editable inputs
  - Live Step-by-Step Calculation Equations synchronized via exact 24-decimal BigInt fixed-point math
  - Collapsible secondary drawers for Verification Audit, Sensitivity, and Sources Ledger
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import __version__


LOGO_SVG_INLINE = (
    '<svg width="32" height="32" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" style="flex-shrink:0">'
    '<path fill="currentColor" d="M83.11,81.11A44.00,44.00 0 0,1 25.58,85.19L35.77,74.99A29.80,29.80 0 0,0 73.07,71.07Z '
    'M16.81,76.42A44.00,44.00 0 0,1 78.42,14.81L68.23,25.01A29.80,29.80 0 0,0 27.01,66.23Z"/>'
    '<path fill="var(--accent)" d="M68.69,66.69A23.60,23.60 0 0,1 40.10,70.38L46.37,64.12A15.20,15.20 0 0,0 62.75,60.75Z '
    'M31.62,61.90A23.60,23.60 0 0,1 63.90,29.62L57.63,35.88A15.20,15.20 0 0,0 37.88,55.63Z '
    'M15.02,83.02L85.02,13.02L88.98,16.98L18.98,86.98Z"/>'
    '<circle cx="52.0" cy="50.0" r="8.2" fill="var(--accent)"/>'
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


def _clean_text(val: Any) -> str:
    return html.escape(str("" if val is None else val).replace("\u2014", "-"))


def export_to_html(result: dict[str, Any], output_path: str | Path) -> Path:
    proj = result["project"]
    is_rtl = bool(proj.get("is_rtl", False))
    html_lang = "ar" if is_rtl else "en"
    html_dir = "rtl" if is_rtl else "ltr"

    safe_json = (
        json.dumps(result, ensure_ascii=False)
        .replace("\u2014", "-")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )

    title_clean = _clean_text(proj.get("item_name", "Rate Build-Up"))
    ver_clean = _clean_text(__version__)

    page = f"""<!DOCTYPE html>
<html lang="{html_lang}" dir="{html_dir}" data-theme="system">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<meta name="color-scheme" content="light dark"/>
<link rel="icon" type="image/svg+xml" href="{FAVICON_DATA_URI}"/>
<title>CostAnatomy - {title_clean}</title>
<style>
  :root,
  html[data-resolved-theme="light"] {{
    color-scheme: light;
    --bg: #FAF9F5;
    --surface: #FFFFFF;
    --surface-alt: #F3F1EA;
    --ink: #141413;
    --muted: #666259;
    --border: #E6E3D8;
    --border-strong: #CFCAB8;
    --accent: #C96442;
    --accent-soft: rgba(201, 100, 66, 0.10);
    --input-bg: #FCFBF8;
    --ok: #1D6F42;
    --warn: #B45309;
    --shadow: 0 1px 2px rgba(20, 20, 19, 0.04);
  }}
  html[data-resolved-theme="dark"] {{
    color-scheme: dark;
    --bg: #141413;
    --surface: #1C1B19;
    --surface-alt: #252320;
    --ink: #F5F3EC;
    --muted: #A39E93;
    --border: #2E2C28;
    --border-strong: #433F39;
    --accent: #D97757;
    --accent-soft: rgba(217, 119, 87, 0.15);
    --input-bg: #171614;
    --ok: #4ADE80;
    --warn: #FBBF24;
    --shadow: 0 1px 3px rgba(0, 0, 0, 0.24);
  }}
  @media (prefers-color-scheme: dark) {{
    html[data-theme="system"]:not([data-resolved-theme="light"]) {{
      color-scheme: dark;
      --bg: #141413;
      --surface: #1C1B19;
      --surface-alt: #252320;
      --ink: #F5F3EC;
      --muted: #A39E93;
      --border: #2E2C28;
      --border-strong: #433F39;
      --accent: #D97757;
      --accent-soft: rgba(217, 119, 87, 0.15);
      --input-bg: #171614;
      --ok: #4ADE80;
      --warn: #FBBF24;
      --shadow: 0 1px 3px rgba(0, 0, 0, 0.24);
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 28px 20px 72px;
    background: var(--bg);
    color: var(--ink);
    font-family: "IBM Plex Sans Arabic", "IBM Plex Sans", "Inter", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    font-size: 14px;
    line-height: 1.6;
    font-variant-numeric: tabular-nums;
    -webkit-font-smoothing: antialiased;
    transition: background-color 0.18s ease, color 0.18s ease;
  }}
  .shell {{
    max-width: 1080px;
    margin: 0 auto;
  }}
  .topbar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 18px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 24px;
  }}
  .brand {{
    display: flex;
    align-items: center;
    gap: 10px;
    color: var(--ink);
  }}
  .brand-title {{
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.01em;
  }}
  .brand-tag {{
    font-size: 12px;
    color: var(--muted);
  }}
  .controls {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}
  .seg {{
    display: inline-flex;
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 2px;
    gap: 2px;
  }}
  .seg button, .btn {{
    appearance: none;
    border: none;
    background: transparent;
    color: var(--muted);
    font: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 6px;
    cursor: pointer;
    transition: background-color 0.14s ease, color 0.14s ease, border-color 0.14s ease;
    white-space: nowrap;
  }}
  .seg button:hover {{
    color: var(--ink);
  }}
  .seg button.active {{
    background: var(--surface);
    color: var(--ink);
    box-shadow: var(--shadow);
  }}
  .btn {{
    background: var(--surface);
    color: var(--ink);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 12px;
  }}
  .btn:hover {{
    border-color: var(--accent);
    color: var(--accent);
  }}
  .hero {{
    margin-bottom: 28px;
  }}
  h1 {{
    margin: 0 0 8px;
    font-size: 24px;
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.3;
  }}
  .meta-bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 16px;
    color: var(--muted);
    font-size: 13px;
    margin-bottom: 10px;
  }}
  .meta-item strong {{
    color: var(--ink);
    font-weight: 600;
  }}
  .spec-note {{
    font-size: 13px;
    color: var(--muted);
    background: var(--surface-alt);
    border-radius: 8px;
    padding: 8px 12px;
    margin-top: 8px;
  }}
  .summary-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(205px, 1fr));
    gap: 12px;
    margin-top: 18px;
  }}
  .stat-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: var(--shadow);
  }}
  .stat-card.primary {{
    border-color: var(--accent);
    background: linear-gradient(0deg, var(--accent-soft), var(--accent-soft)), var(--surface);
  }}
  .stat-label {{
    font-size: 12px;
    font-weight: 600;
    color: var(--muted);
    margin-bottom: 6px;
  }}
  .stat-value {{
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 6px;
    font-size: 23px;
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.25;
  }}
  .stat-num {{
    direction: ltr;
    unicode-bidi: isolate;
  }}
  .stat-unit {{
    font-size: 13.5px;
    font-weight: 600;
    color: var(--muted);
    white-space: nowrap;
  }}
  .stat-sub {{
    font-size: 12px;
    color: var(--muted);
    margin-top: 6px;
  }}
  .section-block {{
    margin-top: 30px;
  }}
  .section-head {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 12px;
  }}
  .controls-row {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}
  .decision-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 12px;
    margin-top: 14px;
  }}
  .decision-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px 16px;
    box-shadow: var(--shadow);
  }}
  .decision-title {{
    font-size: 13px;
    font-weight: 700;
    margin: 0 0 10px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }}
  .cmp-cols {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }}
  .cmp-box {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 11px;
  }}
  .cmp-box.highlight {{
    border-color: var(--accent);
    background: linear-gradient(0deg, var(--accent-soft), var(--accent-soft)), var(--surface);
  }}
  .cmp-box-lbl {{
    font-size: 11px;
    font-weight: 600;
    color: var(--muted);
    margin-bottom: 4px;
  }}
  .cmp-box-val {{
    font-size: 15px;
    font-weight: 700;
    line-height: 1.3;
  }}
  .cmp-box-sub {{
    font-size: 11px;
    color: var(--muted);
    margin-top: 3px;
  }}
  .bp-cols {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }}
  @media (max-width: 720px) {{
    .cmp-cols, .bp-cols {{
      grid-template-columns: 1fr;
    }}
  }}
  h2 {{
    margin: 0;
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.01em;
  }}
  .section-sub {{
    font-size: 12px;
    color: var(--muted);
  }}
  .card-table {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow: hidden;
    box-shadow: var(--shadow);
    margin-bottom: 18px;
  }}
  .table-title {{
    padding: 11px 16px;
    background: var(--surface-alt);
    border-bottom: 1px solid var(--border);
    font-size: 13px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }}
  .table-wrap {{
    width: 100%;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13.5px;
  }}
  th, td {{
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
    text-align: start;
    vertical-align: middle;
  }}
  tr:last-child td {{
    border-bottom: none;
  }}
  th {{
    font-size: 12px;
    font-weight: 600;
    color: var(--muted);
    background: var(--surface);
    white-space: nowrap;
  }}
  tbody tr:hover td {{
    background: rgba(201, 100, 66, 0.03);
  }}
  .num {{
    text-align: end;
    white-space: nowrap;
  }}
  .ltr-num {{
    direction: ltr;
    unicode-bidi: isolate;
    display: inline-block;
  }}
  .range-pill {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 11.5px;
    color: var(--muted);
    background: var(--surface-alt);
    padding: 2px 9px;
    border-radius: 999px;
    white-space: nowrap;
  }}
  .sub-note {{
    display: block;
    font-size: 11.5px;
    color: var(--muted);
    margin-top: 3px;
  }}
  .in-stack {{
    display: inline-flex;
    flex-direction: column;
    align-items: center;
  }}
  .crew-subrow td {{
    background: var(--surface-alt);
    font-weight: 600;
  }}
  input.num-in {{
    width: 114px;
    padding: 5px 8px;
    border: 1px solid var(--border-strong);
    border-radius: 6px;
    background: var(--input-bg);
    color: var(--ink);
    font: inherit;
    font-size: 13px;
    font-weight: 600;
    text-align: right;
    direction: ltr;
    unicode-bidi: isolate;
    transition: border-color 0.14s ease, box-shadow 0.14s ease;
  }}
  input.num-in.sm {{
    width: 82px;
  }}
  input.num-in:hover {{
    border-color: var(--accent);
  }}
  input.num-in:focus {{
    outline: none;
    border-color: var(--accent);
    box-shadow: 0 0 0 3px var(--accent-soft);
  }}
  .steps-list {{
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}
  .step-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 16px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px 18px;
    box-shadow: var(--shadow);
  }}
  .step-card.subtotal-step {{
    background: var(--surface-alt);
  }}
  .step-card.total-step {{
    border-color: var(--accent);
    background: linear-gradient(0deg, var(--accent-soft), var(--accent-soft)), var(--surface);
  }}
  .step-head {{
    display: flex;
    align-items: flex-start;
    gap: 10px;
    min-width: 220px;
    flex: 1 1 280px;
  }}
  .step-idx {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 24px;
    height: 24px;
    padding: 0 7px;
    margin-top: 1px;
    border-radius: 999px;
    background: var(--surface-alt);
    color: var(--accent);
    font-size: 12px;
    font-weight: 700;
    flex-shrink: 0;
    direction: ltr;
    unicode-bidi: isolate;
  }}
  .step-card.subtotal-step .step-idx {{
    background: var(--surface);
  }}
  .step-meta {{
    display: flex;
    flex-direction: column;
    gap: 2px;
  }}
  .step-title {{
    font-weight: 600;
    font-size: 13.5px;
    line-height: 1.4;
  }}
  .step-basis {{
    font-size: 12px;
    color: var(--muted);
    line-height: 1.4;
  }}
  .step-eq-wrap {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
    flex: 1 1 320px;
  }}
  code.step-formula {{
    direction: ltr;
    unicode-bidi: isolate;
    display: inline-block;
    text-align: left;
    font-family: "JetBrains Mono", "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 13px;
    font-weight: 600;
    color: var(--ink);
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 4px 10px;
    line-height: 1.45;
  }}
  html[dir="rtl"] code.step-formula {{
    direction: rtl;
    text-align: right;
  }}
  .step-card.subtotal-step code.step-formula,
  .step-card.total-step code.step-formula {{
    background: var(--surface);
  }}
  .step-unit {{
    font-size: 12.5px;
    font-weight: 600;
    color: var(--muted);
    white-space: nowrap;
  }}
  .pillar-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    gap: 10px;
    margin-top: 14px;
  }}
  .pillar-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 11px 14px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    box-shadow: var(--shadow);
  }}
  .pillar-name {{
    font-size: 12.5px;
    font-weight: 600;
    line-height: 1.35;
  }}
  .pillar-amt {{
    text-align: end;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .pillar-amt strong {{
    display: block;
    font-size: 14px;
    color: var(--ink);
  }}
  .pillar-amt span {{
    font-size: 11.5px;
    color: var(--muted);
  }}
  .pillar-step-hdr {{
    margin: 12px 0 4px;
    padding: 6px 12px;
    border-inline-start: 3px solid var(--accent);
    background: var(--surface-alt);
    border-radius: 6px;
    font-size: 13px;
    font-weight: 700;
    color: var(--ink);
  }}
  details.drawer {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    margin-top: 12px;
    overflow: hidden;
    box-shadow: var(--shadow);
  }}
  details.drawer summary {{
    padding: 13px 18px;
    cursor: pointer;
    font-weight: 600;
    font-size: 14px;
    list-style: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    user-select: none;
  }}
  details.drawer summary::-webkit-details-marker {{
    display: none;
  }}
  details.drawer summary::after {{
    content: "+";
    font-size: 17px;
    color: var(--muted);
    font-weight: 500;
  }}
  details.drawer[open] summary {{
    border-bottom: 1px solid var(--border);
    background: var(--surface-alt);
  }}
  details.drawer[open] summary::after {{
    content: "-";
  }}
  .drawer-body {{
    padding: 14px 18px;
  }}
  .status-dot {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    font-weight: 600;
  }}
  .status-dot.ok {{ color: var(--ok); }}
  .status-dot.warn {{ color: var(--warn); }}
  a.src-link {{
    color: var(--accent);
    text-decoration: none;
    word-break: break-all;
  }}
  a.src-link:hover {{
    text-decoration: underline;
  }}
  footer {{
    margin-top: 40px;
    padding-top: 16px;
    border-top: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 8px;
    font-size: 12px;
    color: var(--muted);
  }}
  @media (max-width: 680px) {{
    body {{ padding: 16px 12px 48px; }}
    .step-eq {{ text-align: start; }}
    h1 {{ font-size: 20px; }}
  }}
  @media print {{
    :root, html[data-resolved-theme="dark"], html[data-resolved-theme="light"] {{
      --bg: #FFFFFF !important;
      --surface: #FFFFFF !important;
      --surface-alt: #F5F5F5 !important;
      --ink: #000000 !important;
      --muted: #333333 !important;
      --border: #CCCCCC !important;
      --border-strong: #888888 !important;
      --accent: #000000 !important;
      --accent-soft: transparent !important;
      --shadow: none !important;
    }}
    body {{ background: #FFFFFF; color: #000000; padding: 0; font-size: 11px; }}
    .shell {{ max-width: 100%; }}
    .controls {{ display: none !important; }}
    input.num-in {{ border: none; background: transparent; padding: 0; width: auto; }}
    details.drawer {{ break-inside: avoid; }}
    .stat-card, .step-card, tr {{ break-inside: avoid; page-break-inside: avoid; }}
  }}
</style>
</head>
<body>
<div class="shell">
  <header class="topbar">
    <div class="brand">
      {LOGO_SVG_INLINE}
      <div>
        <div class="brand-title">CostAnatomy</div>
        <div class="brand-tag" id="lbl-brand-tag"></div>
      </div>
    </div>
    <div class="controls">
      <div class="seg" role="group" aria-label="Theme">
        <button type="button" data-theme-btn="system" class="active" id="btn-theme-sys">System</button>
        <button type="button" data-theme-btn="light" id="btn-theme-light">Light</button>
        <button type="button" data-theme-btn="dark" id="btn-theme-dark">Dark</button>
      </div>
      <div class="seg" role="group" aria-label="Language">
        <button type="button" data-lang-btn="ar" id="btn-lang-ar">عربي</button>
        <button type="button" data-lang-btn="en" id="btn-lang-en">English</button>
      </div>
      <button type="button" class="btn" id="btn-reset"></button>
      <button type="button" class="btn" id="btn-print"></button>
    </div>
  </header>

  <section class="hero">
    <h1 id="hdr-title">{title_clean}</h1>
    <div class="meta-bar" id="hdr-meta"></div>
    <div class="spec-note" id="hdr-spec" style="display:none"></div>
    <div class="summary-grid" id="summary-cards"></div>
    <div class="pillar-grid" id="pillar-cards" style="display:none"></div>
    <div class="decision-grid" id="decision-panel" style="display:none"></div>
  </section>

  <section class="section-block">
    <div class="section-head">
      <div>
        <h2 id="sec1-title"></h2>
        <div class="section-sub" id="sec1-sub"></div>
      </div>
      <div class="controls-row">
        <div class="seg" role="group" aria-label="Site Burden Preset" id="site-preset-group" style="display:none">
          <button type="button" data-site-preset="remote" class="active" id="btn-site-remote"></button>
          <button type="button" data-site-preset="incity" id="btn-site-incity"></button>
          <button type="button" data-site-preset="urban" id="btn-site-urban"></button>
        </div>
        <div class="seg" role="group" aria-label="Market Range Mode">
          <button type="button" data-range-btn="low" id="btn-rng-low"></button>
          <button type="button" data-range-btn="mean" class="active" id="btn-rng-mean"></button>
          <button type="button" data-range-btn="high" id="btn-rng-high"></button>
        </div>
      </div>
    </div>
    <div id="tables-container"></div>
  </section>

  <section class="section-block">
    <div class="section-head">
      <div>
        <h2 id="sec2-title"></h2>
        <div class="section-sub" id="sec2-sub"></div>
      </div>
    </div>
    <div class="steps-list" id="steps-container"></div>
  </section>

  <section class="section-block" id="drawers-container"></section>

  <footer>
    <span>CostAnatomy v{ver_clean}</span>
    <span id="ftr-note"></span>
  </footer>
</div>

<script id="costanatomy-runtime">
const BASE_DATA = {safe_json};
let state = JSON.parse(JSON.stringify(BASE_DATA));
let uiLang = (BASE_DATA.project && BASE_DATA.project.is_rtl) ? 'ar' : 'en';
let rangeMode = 'mean';
let sitePreset = 'remote';
let themePref = 'system';

const PILLAR_DEFS = {{
  1: {{ ar: 'المحور الأول: الخامات الأساسية ونولون النقل والتعتيق والتشوين', en: 'Pillar 1: Core Materials, Freight & Site Handling' }},
  2: {{ ar: 'المحور الثاني: إكسسوارات ومستهلكات التثبيت والربط واللحام', en: 'Pillar 2: Trade Fixings, Fasteners & Joint Accessories' }},
  3: {{ ar: 'المحور الثالث: معدات التنفيذ والدمك والمعالجة واختبارات المعمل ونقل العدة', en: 'Pillar 3: Execution Plant, Curing, Lab QC & Gear Mobilization' }},
  4: {{ ar: 'المحور الرابع: أجور الطواقم محمّلة بالسكن والمواصلات والإعاشة والعدد ومعامل وقت الموقع', en: 'Pillar 4: Fully Burdened Crew Wages, Housing, Transport, Subsistence, PPE & Site Hours' }},
  5: {{ ar: 'المحور الخامس: السهرات والعمل خارج مواعيد العميل والإنارة الليلية والإشراف والمساحة', en: 'Pillar 5: Off-Hours / Overtime, Night Lighting, Direct Supervision & Surveying' }},
  6: {{ ar: 'المحور السادس: الأعباء النظامية والتمويلية وهامش مقاول الباطن', en: 'Pillar 6: Statutory Levies, Retention Financing & Subcontractor Margin' }},
}};

const I18N = {{
  ar: {{
    brandTag: 'بناء السعر الهندسي من المدخلات الأولية',
    themeSys: 'تلقائي',
    themeLight: 'فاتح',
    themeDark: 'داكن',
    reset: 'إعادة ضبط',
    print: 'طباعة / PDF',
    role: 'الجهة الطالبة',
    location: 'الموقع',
    date: 'التاريخ',
    boqQty: 'كمية المقايسة',
    spec: 'التوصيف الفني',
    netBoq: 'التكلفة المباشرة الصافية لوحدة المقايسة',
    netBoqSub: 'بدون المصاريف الإدارية والأرباح والضريبة المستردة',
    netEng: 'التكلفة المباشرة للوحدة الهندسية',
    totalProj: 'إجمالي التكلفة المباشرة لكامل الكمية',
    recVat: 'ضريبة القيمة المضافة المستردة (معزولة)',
    cashOutlay: 'إجمالي التدفق النقدي شامل الضريبة',
    noRecVat: 'معفاة / غير خاضعة لضريبة مدخلات مستردة',
    sec1Title: '1. المدخلات الأولية المعتمدة وبناء السعر (صافية بدون ضريبة)',
    sec1Sub: 'يمكنك تعديل أو تصفير أي سعر أو سكن أو مواصلات أو سهرة أو إنتاجية أو التبديل بين الأدنى والمتوسط والأعلى.',
    siteRemote: 'موقع ناءٍ (كامل الأعباء)',
    siteInCity: 'موقع داخلي (بدون سكن)',
    siteUrban: 'موقع حضري قريب',
    execTitle: 'مقارنة أسلوب التنفيذ (مقاول باطن مقابل عمالة الشركة الذاتية)',
    execInsLbl: 'تأمينات العمالة الدائمة',
    execSubLbl: 'مقاول باطن مصنعيات',
    execInhLbl: 'عمالة الشركة الذاتية',
    execSavLbl: 'صافي الوفر بالتنفيذ الذاتي',
    execPremLbl: 'زيادة التكلفة بالتنفيذ الذاتي',
    execSubNote: 'شامل تأمينات المقاولات والتمويل والهامش',
    execInhNote: 'تأمينات دائمة على الأجور',
    bpTitle: 'حساسية الكميات واقتصاديات الحجم (تأثير البنود الثابتة)',
    bpSmall: 'كمية صغيرة (25%)',
    bpBase: 'الكمية المعتمدة (100%)',
    bpLarge: 'كمية كبيرة (250%)',
    rngLow: 'الأدنى',
    rngMean: 'المتوسط المعتمد',
    rngHigh: 'الأعلى',
    tblMat: 'أولاً: الخامات الأساسية وإكسسوارات التثبيت والمستهلكات',
    tblCrew: 'ثانياً: طواقم العمالة وساعات الإنتاج الصافية بالموقع والإنتاجية',
    tblBurden: 'ثالثاً: السكن والمواصلات والإعاشة ومهمات السلامة والسهرات (قابلة للتعديل أو التصفير)',
    tblEquip: 'رابعاً: المعدات والشدات (مرات الاستخدام) ونولون النقل واختبارات المعمل',
    tblLevies: 'خامساً: الأعباء النظامية والتمويلية وهامش مقاول الباطن',
    colItem: 'البند / المدخل الأولي',
    colUnit: 'الوحدة',
    colRange: 'نطاق السوق',
    colQty: 'الكمية الصافية',
    colWaste: 'معامل الهالك',
    colRate: 'السعر الصافي المعتمد',
    colCost: 'التكلفة',
    colRole: 'الطاقم / المهنة',
    colCount: 'العدد',
    colWage: 'الأجر اليومي',
    colDailyCost: 'تكلفة اليومية',
    colOutput: 'الإنتاجية / اليوم',
    colBasis: 'الأساس الهندسي',
    colFactor: 'المعامل / الحمولة / المرات',
    colExtras: 'مرافق / تعتيق / وجبة',
    colPct: 'النسبة %',
    fixedTariff: 'سعر موحد',
    reusesLbl: 'مرات استخدام',
    outputLbl: 'إنتاجية/يوم',
    payloadLbl: 'حمولة النقلة',
    unloadLbl: 'تعتيق النقلة',
    netHrsLbl: 'ساعة إنتاج صافية من',
    workersLbl: 'أفراد مشتركين',
    daysLbl: 'يوم عمل',
    occLbl: 'نسبة السهرة',
    otHrsLbl: 'ساعات سهرة',
    mealLbl: 'وجبة السهرة',
    convStepHdr: 'التحويل لوحدة المقايسة وإجمالي الكمية',
    lotLbl: 'مقطوعية موزعة على الكمية',
    sec2Title: '2. خطوات بناء السعر بالمعادلات المتسلسلة',
    sec2Sub: 'تتحدث المعادلات تلقائياً فور تعديل أو تصفير أي مدخل أعلاه.',
    stepPrefix: 'الخطوة',
    drwAudit: 'بوابة التدقيق الهندسي ومطابقة نطاق السوق',
    drwSens: 'تحليل الحساسية لتغير الأسعار (-10% / +10% / +20%)',
    drwSrc: 'سجل المصادر والمراجع السعرية',
    pass: 'مطابق',
    review: 'مراجعة',
    mktRange: 'نطاق السوق المرجعي المستقل',
    driver: 'المحرك السعري',
    srcItem: 'البند / المدخل',
    srcConf: 'درجة الموثوقية',
    srcDate: 'التاريخ',
    srcUrl: 'المصدر المرجعي',
    ftrNote: 'حسابات حتمية متطابقة 100% بدون أي تقريب عشوائي',
  }},
  en: {{
    brandTag: 'First-Principles Engineering Rate Build-Up',
    themeSys: 'System',
    themeLight: 'Light',
    themeDark: 'Dark',
    reset: 'Reset',
    print: 'Print / PDF',
    role: 'Role',
    location: 'Location',
    date: 'Date',
    boqQty: 'BOQ Quantity',
    spec: 'Specification',
    netBoq: 'Net Direct Cost per BOQ Unit',
    netBoqSub: 'Excludes Asker OH&P and recoverable VAT',
    netEng: 'Net Direct Cost per Engineering Unit',
    totalProj: 'Total Direct Cost for Full Quantity',
    recVat: 'Recoverable VAT (Isolated)',
    cashOutlay: 'Cash Outlay Incl. VAT',
    noRecVat: 'Zero recoverable VAT isolated',
    sec1Title: '1. Approved Primary Inputs & Rate Build-Up (Net Ex-VAT)',
    sec1Sub: 'Edit or zero out any rate, housing, shuttle, overtime, productivity, or reuse count, or switch Min / Mean / Max.',
    siteRemote: 'Remote Site (Full Burden)',
    siteInCity: 'In-City (No Housing)',
    siteUrban: 'Urban Site (Bare Crew)',
    execTitle: 'Execution Method Comparison (Subcontractor vs. In-House Direct Labor)',
    execInsLbl: 'In-House Payroll Ins.',
    execSubLbl: 'Labor-Only Subcontractor',
    execInhLbl: 'In-House Direct Labor',
    execSavLbl: 'Net In-House Saving',
    execPremLbl: 'Net In-House Premium',
    execSubNote: 'Incl. contracting levies, financing & margin',
    execInhNote: 'Permanent payroll insurance on wages',
    bpTitle: 'Quantity Breakpoints & Economies of Scale (Fixed-Cost Impact)',
    bpSmall: 'Small Batch (25%)',
    bpBase: 'Baseline Qty (100%)',
    bpLarge: 'Large Volume (250%)',
    rngLow: 'Min',
    rngMean: 'Approved Mean',
    rngHigh: 'Max',
    tblMat: 'A. Core Materials, Trade Fixings & Consumables',
    tblCrew: 'B. Labor Crews, Net Site Hours & Daily Productivity',
    tblBurden: 'C. Crew Housing, Shuttle, Subsistence, PPE & Overtime (Editable / Zeroable)',
    tblEquip: 'D. Equipment, Formwork Reuses, Freight Trips & Lab QC',
    tblLevies: 'E. Statutory Levies, Financing & Subcontractor Margin',
    colItem: 'Primary Input',
    colUnit: 'Unit',
    colRange: 'Market Range',
    colQty: 'Net Qty',
    colWaste: 'Waste Mult',
    colRate: 'Approved Net Rate',
    colCost: 'Unit Cost',
    colRole: 'Crew / Trade Role',
    colCount: 'Count',
    colWage: 'Daily Wage',
    colDailyCost: 'Daily Cost',
    colOutput: 'Daily Output',
    colBasis: 'Engineering Basis',
    colFactor: 'Payload / Reuses / Output',
    colExtras: 'Extras / Unload / Meal',
    colPct: 'Rate %',
    fixedTariff: 'Single rate',
    reusesLbl: 'reuses',
    outputLbl: 'output/day',
    payloadLbl: 'payload/trip',
    unloadLbl: 'unloading/trip',
    netHrsLbl: 'net hrs of',
    workersLbl: 'workers shared',
    daysLbl: 'workdays',
    occLbl: 'night share',
    otHrsLbl: 'OT hrs',
    mealLbl: 'evening meal',
    convStepHdr: 'BOQ Unit Conversion & Full Quantity Total',
    lotLbl: 'Amortized across BOQ qty',
    sec2Title: '2. Step-by-Step Calculation Equations',
    sec2Sub: 'Equations recalculate live whenever any input above changes.',
    stepPrefix: 'Step',
    drwAudit: 'Engineering Verification Audit & Market Range',
    drwSens: 'Price Sensitivity Analysis (-10% / +10% / +20%)',
    drwSrc: 'Reference Sources & Provenance Ledger',
    pass: 'PASS',
    review: 'REVIEW',
    mktRange: 'Independent Market Reference Range',
    driver: 'Cost Driver',
    srcItem: 'Stage / Input',
    srcConf: 'Confidence',
    srcDate: 'Date',
    srcUrl: 'Reference Source',
    ftrNote: '100% deterministic fixed-point arithmetic parity',
  }},
}};

const DEC_SCALE = 10n ** 24n;
const CENTS_DIV = 10n ** 22n;
const HALF_CENT = CENTS_DIV / 2n;
const MAX_ULP_NUDGE = CENTS_DIV / 1000n;

const AACE_BANDS = {{
  'Class 1': {{ label: 'Check / Pre-Bid (65-100% def)', lowPct: -5, highPct: 10 }},
  'Class 2': {{ label: 'Control / Tender (30-75% def)', lowPct: -10, highPct: 15 }},
  'Class 3': {{ label: 'Budget / Semi-Detailed (10-40% def)', lowPct: -15, highPct: 20 }},
  'Class 4': {{ label: 'Feasibility / Study (1-15% def)', lowPct: -20, highPct: 30 }},
  'Class 5': {{ label: 'Concept Screening (0-2% def)', lowPct: -30, highPct: 50 }},
}};

function escHtml(str) {{
  return String(str == null ? '' : str)
    .replace(/\\u2014/g, '-')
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
  const cents = round2Scaled(sc) / CENTS_DIV;
  return Number(cents) / 100;
}}

function round2(val) {{
  if (typeof val === 'bigint') return scaledToNum2(val);
  if (typeof val === 'number' && (!Number.isFinite(val) || val === 0)) return 0;
  return scaledToNum2(toScaled(val));
}}

const AR_CURRENCIES = {{
  EGP: 'ج.م', SAR: 'ر.س', AED: 'د.إ', KWD: 'د.ك', QAR: 'ر.ق', OMR: 'ر.ع',
  BHD: 'د.ب', JOD: 'د.أ', IQD: 'د.ع', LBP: 'ل.ل', MAD: 'د.م', TND: 'د.ت',
  DZD: 'د.ج', LYD: 'د.ل', SDG: 'ج.س', SYP: 'ل.س', YER: 'ر.ي',
  USD: 'دولار', EUR: 'يورو', GBP: 'جنيه إسترليني',
}};

const UNIT_MAP_AR = {{
  'm3': 'م³', 'm^3': 'م³', 'cbm': 'م³', 'م3': 'م³', 'م^3': 'م³', 'م³': 'م³', 'متر مكعب': 'م³',
  'm2': 'م²', 'm^2': 'م²', 'sqm': 'م²', 'م2': 'م²', 'م^2': 'م²', 'م²': 'م²', 'متر مربع': 'م²', 'متر مسطح': 'م²',
  'cm3': 'سم³', 'سم3': 'سم³', 'سم³': 'سم³', 'cm2': 'سم²', 'سم2': 'سم²', 'سم²': 'سم²',
  'mm3': 'مم³', 'مم3': 'مم³', 'مم³': 'مم³', 'mm2': 'مم²', 'مم2': 'مم²', 'مم²': 'مم²',
  'm': 'م', 'م': 'م', 'lm': 'م.ط', 'م.ط': 'م.ط', 'متر طولي': 'م.ط',
  'ton': 'طن', 'tons': 'طن', 't': 'طن', 'طن': 'طن', 'kg': 'كجم', 'كجم': 'كجم',
  'g': 'جم', 'جم': 'جم', 'l': 'لتر', 'liter': 'لتر', 'litre': 'لتر', 'liters': 'لتر', 'لتر': 'لتر',
  'day': 'يوم', 'days': 'يوم', 'd': 'يوم', 'يوم': 'يوم', 'hr': 'ساعة', 'hour': 'ساعة', 'ساعة': 'ساعة',
  'month': 'شهر', 'شهر': 'شهر', 'week': 'أسبوع', 'أسبوع': 'أسبوع',
  'crew-day': 'يومية طاقم', 'equip-day': 'يومية معدة', 'person-day': 'فرد لكل يوم', 'فرد/يوم': 'فرد لكل يوم',
  'lot': 'مقطوعية', 'ls': 'مقطوعية', 'مقطوعية': 'مقطوعية', 'trip': 'نقلة', 'نقلة': 'نقلة',
  'pcs': 'قطعة', 'piece': 'قطعة', 'قطعة': 'قطعة', 'point': 'نقطة', 'نقطة': 'نقطة',
  'roll': 'لفة', 'rolls': 'لفة', 'لفة': 'لفة', 'رول': 'لفة',
  'kit': 'طقم', 'set': 'طقم', 'طقم': 'طقم',
  'shift': 'وردية', 'وردية': 'وردية', 'meal': 'وجبة', 'وجبة': 'وجبة', 'test': 'اختبار', 'اختبار': 'اختبار',
}};

const UNIT_MAP_EN = {{
  'm3': 'm³', 'm^3': 'm³', 'م3': 'm³', 'م^3': 'm³', 'م³': 'm³', 'متر مكعب': 'm³',
  'm2': 'm²', 'm^2': 'm²', 'م2': 'm²', 'م^2': 'm²', 'م²': 'm²', 'متر مربع': 'm²', 'متر مسطح': 'm²',
  'cm3': 'cm³', 'سم3': 'cm³', 'سم³': 'cm³', 'cm2': 'cm²', 'سم2': 'cm²', 'سم²': 'cm²',
  'mm3': 'mm³', 'مم3': 'mm³', 'مم³': 'mm³', 'mm2': 'mm²', 'مم2': 'mm²', 'مم²': 'mm²',
  'م': 'm', 'م.ط': 'lm', 'متر طولي': 'lm', 'طن': 'ton', 'كجم': 'kg', 'جم': 'g', 'لتر': 'L',
  'يوم': 'day', 'ساعة': 'hr', 'شهر': 'month', 'أسبوع': 'week', 'مقطوعية': 'lot',
  'نقلة': 'trip', 'قطعة': 'pc', 'نقطة': 'pt', 'فرد/يوم': 'person-day',
  'لفة': 'roll', 'رول': 'roll', 'طقم': 'kit', 'وردية': 'shift', 'وجبة': 'meal', 'اختبار': 'test',
}};

const RLM = '\\u200f';

function q12Div(numVal, denVal) {{
  const sc = divScaled(numVal, denVal);
  const sign = sc < 0n ? -1n : 1n;
  const abs = sc < 0n ? -sc : sc;
  const d12 = 10n ** 12n;
  const q12 = sign * ((abs + d12 / 2n) / d12);
  return Number(q12) / 1e12;
}}

function sanitizeRtlText(str) {{
  let out = String(str == null ? '' : str).replace(/\\u2014/g, '-');
  out = out
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])مم3(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'مم³')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])سم3(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'سم³')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])مم2(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'مم²')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])سم2(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'سم²')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])م3(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'م³')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])م2(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'م²');
  out = out.replace(/([0-9A-Za-z%])\\s*\\/\\s*([\\u0600-\\u06FF])/g, '$1 لكل $2');
  return out;
}}

function wrapRtlMath(formula) {{
  const clean = String(formula == null ? '' : formula).trim();
  if (!clean) return '';
  const guarded = clean.replace(/([\\[\\(\\]\\)]|[+\\-×÷=])/g, `${{RLM}}$1${{RLM}}`);
  return `${{RLM}}${{guarded}}${{RLM}}`;
}}

function fmtCurrency(cur, lang) {{
  const code = String(cur || '').trim().toUpperCase();
  if (!code || code === '-') return '-';
  if (lang === 'ar') return AR_CURRENCIES[code] || code;
  return code;
}}

function fmtUnit(u, lang) {{
  const raw = String(u || '').trim();
  if (!raw) return '';
  if (raw.includes('/')) {{
    const parts = raw.split('/').map((x) => x.trim()).filter(Boolean);
    if (parts.length === 2) {{
      const lhs = fmtUnit(parts[0], lang);
      const rhs = fmtUnit(parts[1], lang);
      return lang === 'ar' ? `${{lhs}} لكل ${{rhs}}` : `${{lhs}}/${{rhs}}`;
    }}
  }}
  const key = raw.toLowerCase();
  if (lang === 'ar') {{
    return UNIT_MAP_AR[key] || UNIT_MAP_AR[raw] || sanitizeRtlText(raw);
  }}
  return UNIT_MAP_EN[key] || UNIT_MAP_EN[raw] || raw;
}}

function fmtRateUnit(cur, u, lang) {{
  const cLbl = fmtCurrency(cur, lang);
  const uLbl = fmtUnit(u, lang);
  if (!uLbl) return cLbl;
  return lang === 'ar' ? `${{cLbl}} لكل ${{uLbl}}` : `${{cLbl}}/${{uLbl}}`;
}}

function fmtInputRate(n) {{
  const v = Number(n || 0);
  if (!Number.isFinite(v)) return '0';
  const r2 = Math.round(v * 100) / 100;
  if (Math.abs(v - r2) < 5e-3) return String(Number(r2.toFixed(2)));
  return String(Number(v.toFixed(4)));
}}

function fmt(n) {{
  return Number(n || 0).toLocaleString('en-US', {{ minimumFractionDigits: 2, maximumFractionDigits: 2 }});
}}

function fmtFlex(n) {{
  const v = Number(n || 0);
  if (!Number.isFinite(v)) return '0';
  if (Math.abs(v - Math.round(v)) < 1e-9) return Math.round(v).toLocaleString('en-US');
  return v.toLocaleString('en-US', {{ minimumFractionDigits: 0, maximumFractionDigits: 4 }});
}}

function fmtLossLabels(c) {{
  if (Math.abs(Number(c.loss_multiplier || 1) - 1) <= 1e-9) return {{ ar: '', en: '' }};
  const lb = c.loss_breakdown;
  if (Array.isArray(lb) && lb.length > 0) {{
    const pAr = [];
    const pEn = [];
    lb.forEach((it) => {{
      const pv = Number(it && it.pct ? it.pct : 0);
      if (pv <= 0) return;
      const pTxt = fmtFlex(pv * 100);
      const rsn = String(it.reason || '').trim();
      pAr.push(rsn ? `${{pTxt}}% ${{sanitizeRtlText(rsn)}}` : `${{pTxt}}%`);
      pEn.push(rsn ? `${{pTxt}}% ${{rsn}}` : `${{pTxt}}%`);
    }});
    if (pAr.length > 0) {{
      return {{ ar: ` × معامل الهالك (${{pAr.join(' + ')}})`, en: ` × Waste Mult (${{pEn.join(' + ')}})` }};
    }}
  }}
  return {{ ar: ' × معامل الهالك', en: ' × Waste Mult' }};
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

function syncComponentFromBuildup(c, proj) {{
  const engFactor = Number(proj.engineering_to_boq_factor || 1);
  const baseQty = proj.analysis_quantity_exact != null ? proj.analysis_quantity_exact : (proj.analysis_quantity || 1);
  const liveQty = proj._live_qty != null ? proj._live_qty : baseQty;
  const conv = Number(c.conversion_multiplier != null ? c.conversion_multiplier : 1);
  const disc = Number(c.commercial_discount_pct || 0);
  const incTax = Number(c.includes_tax_pct || 0);
  const recStrip = (c.tax_recoverable !== false) ? incTax : 0;
  const bu = c.buildup;

  if (bu && bu.type === 'crew_productivity') {{
    let dailySum = 0;
    (bu.crew || []).forEach((m) => {{
      const line = Number(m.count || 0) * Number(m.daily_wage_mean || 0);
      m.line_daily_cost = Math.round(line * 10000) / 10000;
      dailySum += m.line_daily_cost;
    }});
    bu.crew_daily_mean = Math.round(dailySum * 10000) / 10000;
    c.unit_cost_native = (bu.crew_daily_mean * (1 - disc)) / (1 + recStrip);
    if (bu.site_hours) {{
      const pH = Number(bu.site_hours.paid_shift_hours || 8);
      const nH = Number(bu.site_hours.net_productive_hours || 8);
      bu.site_factor_exact = nH > 0 ? q12Div(pH, nH) : 1;
      bu.site_factor = Math.round(bu.site_factor_exact * 10000) / 10000;
    }}
    const sf = bu.site_factor_exact != null ? Number(bu.site_factor_exact) : Number(bu.site_factor || 1);
    const dOut = Number(bu.daily_output || 1);
    const qPerOut = dOut > 0 ? q12Div(sf, dOut) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / liveQty)) * conv;
  }} else if (bu && bu.type === 'equipment_productivity') {{
    const eqCnt = Number(bu.equipment_count || 1);
    const rental = Number(bu.daily_rental_mean || 0);
    if (bu.daily_fuel_liters != null && bu.fuel_price_per_liter != null) {{
      bu.daily_fuel_cost = Math.round(Number(bu.daily_fuel_liters) * Number(bu.fuel_price_per_liter) * 10000) / 10000;
    }}
    const fuelOp = Number(bu.daily_fuel_cost || 0) + Number(bu.daily_operator_cost || 0);
    bu.plant_daily_cost = Math.round(eqCnt * (rental + fuelOp) * 10000) / 10000;
    c.unit_cost_native = (bu.plant_daily_cost * (1 - disc)) / (1 + recStrip);
    const sf = Number(bu.site_factor || 1);
    const dOut = Number(bu.daily_output || 1);
    const qPerOut = dOut > 0 ? q12Div(sf, dOut) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / liveQty)) * conv;
  }} else if (bu && bu.type === 'freight_trip') {{
    const matQf = Number(bu.material_qty_per_output || 0);
    const capF = Number(bu.payload_capacity || 1);
    const tripC = Number(bu.trip_cost_mean || 0);
    const unloadC = Number(bu.unloading_cost_per_trip || 0);
    bu.total_trip_cost = Math.round((tripC + unloadC) * 10000) / 10000;
    c.unit_cost_native = (bu.total_trip_cost * (1 - disc)) / (1 + recStrip);
    const qPerOut = capF > 0 ? q12Div(matQf, capF) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / liveQty)) * conv;
  }} else if (bu && bu.type === 'worker_allowance') {{
    const pCost = Number(bu.period_cost_mean || 0);
    const exCost = Number(bu.extra_period_cost || 0);
    const ws = Number(bu.workers_shared || 1);
    const dp = Number(bu.days_per_period || 1);
    bu.total_period_cost = Math.round((pCost + exCost) * 10000) / 10000;
    bu.worker_day_cost = (ws * dp) > 0 ? Math.round((bu.total_period_cost / (ws * dp)) * 10000) / 10000 : 0;
    c.unit_cost_native = (bu.total_period_cost * (1 - disc)) / (1 + recStrip);
    const pmd = Number(bu.paid_man_days_exact != null ? bu.paid_man_days_exact : (bu.paid_man_days || 0));
    const qPerOut = (ws * dp) > 0 ? q12Div(pmd, ws * dp) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / liveQty)) * conv;
  }} else if (bu && bu.type === 'overtime_shift') {{
    const wage = Number(bu.crew_daily_wage_mean || 0);
    const stdH = Number(bu.standard_shift_hours || 8);
    const otH = Number(bu.overtime_hours || 0);
    const otM = Number(bu.overtime_multiplier || 1.5);
    const hc = Number(bu.crew_headcount || 0);
    const meal = Number(bu.evening_meal_per_worker || 0);
    const occ = Number(bu.occurrence_share != null ? bu.occurrence_share : 1);
    const dOut = Number(bu.daily_output || 1);
    const rawShift = stdH > 0 ? (occ * (((wage / stdH) * otH * otM) + (hc * meal))) : 0;
    bu.per_shift_ot_cost = Math.round(rawShift * 10000) / 10000;
    c.unit_cost_native = (bu.per_shift_ot_cost * (1 - disc)) / (1 + recStrip);
    const qPerOut = dOut > 0 ? q12Div(1, dOut) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / liveQty)) * conv;
  }} else if (bu && bu.type === 'reuses') {{
    const matQ = Number(bu.material_qty_per_use || 0);
    const reusesN = Number(bu.reuses_count || 1);
    const qPerOut = reusesN > 0 ? q12Div(matQ, reusesN) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / liveQty)) * conv;
  }} else if (c._qty_edited) {{
    const workQ = Number(c._work_qty || 0);
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (workQ * engFactor) : workQ;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = workQ;
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / liveQty)) * conv;
  }}
}}

function applyRangeScenario(mode) {{
  rangeMode = mode;
  const proj = state.project || {{}};
  (state.stages || []).forEach((st, sIdx) => {{
    (st.components || []).forEach((c, cIdx) => {{
      const baseComp = BASE_DATA.stages[sIdx].components[cIdx];
      const ps = baseComp.price_survey || {{}};
      const bu = c.buildup;
      const baseBu = baseComp.buildup;
      if (bu && bu.type === 'crew_productivity' && baseBu) {{
        (bu.crew || []).forEach((m, mIdx) => {{
          const bm = baseBu.crew[mIdx];
          m.daily_wage_mean = mode === 'low' ? bm.daily_wage_low : (mode === 'high' ? bm.daily_wage_high : bm.daily_wage_mean);
        }});
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'equipment_productivity' && baseBu) {{
        bu.daily_rental_mean = mode === 'low' ? baseBu.daily_rental_low : (mode === 'high' ? baseBu.daily_rental_high : baseBu.daily_rental_mean);
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'freight_trip' && baseBu) {{
        bu.trip_cost_mean = mode === 'low' ? baseBu.trip_cost_low : (mode === 'high' ? baseBu.trip_cost_high : baseBu.trip_cost_mean);
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'worker_allowance' && baseBu) {{
        bu.period_cost_mean = mode === 'low' ? baseBu.period_cost_low : (mode === 'high' ? baseBu.period_cost_high : baseBu.period_cost_mean);
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'overtime_shift' && baseBu) {{
        bu.crew_daily_wage_mean = mode === 'low' ? baseBu.crew_daily_wage_low : (mode === 'high' ? baseBu.crew_daily_wage_high : baseBu.crew_daily_wage_mean);
        syncComponentFromBuildup(c, proj);
      }} else if (ps.low_native_effective != null) {{
        c.unit_cost_native = mode === 'low'
          ? ps.low_native_effective
          : (mode === 'high' ? ps.high_native_effective : baseComp.unit_cost_native);
      }}
    }});
  }});
  if (sitePreset !== 'remote') {{
    applySitePreset(sitePreset);
  }}
}}

function _matchesSiteCategory(comp, keywords) {{
  const blob = `${{comp.id || ''}} ${{comp.name || ''}}`.toLowerCase();
  return keywords.some((kw) => blob.includes(kw));
}}

function applySitePreset(preset) {{
  sitePreset = preset;
  const proj = state.project || {{}};
  const housingKws = ['housing', 'accommodation', 'camp', 'lodging', 'سكن', 'مبيت', 'إقامة'];
  const shuttleKws = ['shuttle', 'transport', 'bus', 'microbus', 'commute', 'مواصلات', 'انتقالات', 'ميكروباص', 'باص'];
  const lightKws = ['lighting', 'night', 'floodlight', 'generator', 'إنارة', 'ليلية', 'كشافات', 'مولد'];
  (state.stages || []).forEach((st, sIdx) => {{
    (st.components || []).forEach((c, cIdx) => {{
      const baseComp = BASE_DATA.stages[sIdx].components[cIdx];
      const bu = c.buildup;
      const baseBu = baseComp.buildup;
      if (bu && bu.type === 'worker_allowance' && baseBu) {{
        const isHousing = _matchesSiteCategory(c, housingKws);
        const isShuttle = _matchesSiteCategory(c, shuttleKws);
        const zeroIt = (preset === 'incity' && isHousing) || (preset === 'urban' && (isHousing || isShuttle));
        if (zeroIt) {{
          bu.period_cost_mean = 0;
          bu.extra_period_cost = 0;
        }} else {{
          bu.period_cost_mean = rangeMode === 'low'
            ? baseBu.period_cost_low
            : (rangeMode === 'high' ? baseBu.period_cost_high : baseBu.period_cost_mean);
          bu.extra_period_cost = baseBu.extra_period_cost || 0;
        }}
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'overtime_shift' && baseBu) {{
        if (preset === 'urban') {{
          bu.overtime_hours = 0;
          bu.evening_meal_per_worker = 0;
        }} else {{
          bu.overtime_hours = baseBu.overtime_hours;
          bu.evening_meal_per_worker = baseBu.evening_meal_per_worker || 0;
          bu.occurrence_share = baseBu.occurrence_share != null ? baseBu.occurrence_share : 1;
        }}
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'equipment_productivity' && baseBu && Number(c.pillar || 0) === 5 && _matchesSiteCategory(c, lightKws)) {{
        if (preset === 'urban') {{
          bu.daily_rental_mean = 0;
          bu.daily_fuel_liters = 0;
        }} else {{
          bu.daily_rental_mean = rangeMode === 'low'
            ? baseBu.daily_rental_low
            : (rangeMode === 'high' ? baseBu.daily_rental_high : baseBu.daily_rental_mean);
          bu.daily_fuel_liters = baseBu.daily_fuel_liters || 0;
        }}
        syncComponentFromBuildup(c, proj);
      }}
    }});
  }});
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
  const engFactor = Number(proj.engineering_to_boq_factor || 1);
  const hasConv = Math.abs(engFactor - 1) > 1e-9;
  const itemUnit = String(proj.item_unit || 'unit');
  const engUnit = String(proj.engineering_unit || itemUnit);
  const workUnit = hasConv ? engUnit : itemUnit;
  const scaleToWorkSc = hasConv ? divScaled(1, engFactor) : DEC_SCALE;
  const cur = String(proj.target_currency || '');

  const workRateAr = fmtRateUnit(cur, workUnit, 'ar');
  const workRateEn = fmtRateUnit(cur, workUnit, 'en');
  const boqRateAr = fmtRateUnit(cur, itemUnit, 'ar');
  const boqRateEn = fmtRateUnit(cur, itemUnit, 'en');
  const workUAr = fmtUnit(workUnit, 'ar');
  const workUEn = fmtUnit(workUnit, 'en');
  const itemUAr = fmtUnit(itemUnit, 'ar');
  const itemUEn = fmtUnit(itemUnit, 'en');
  const curAr = fmtCurrency(cur, 'ar');
  const curEn = fmtCurrency(cur, 'en');

  const hasPillars = (curState.stages || []).some((st) =>
    (st.components || []).some((c) => PILLAR_DEFS[Number(c.pillar || 0)] != null)
  );
  const rawEntries = [];
  const totalStageCount = (curState.stages || []).length;

  const computedStages = (curState.stages || []).map((st) => {{
    let stageDirectSc = 0n;
    const stDefaultPillar = Number(st.pillar || (hasPillars ? 6 : 0));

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

      const costWork = scaledToNum2(mulScaled(costSc, scaleToWorkSc));
      const bu = c.buildup;
      const cPillar = Number(c.pillar || stDefaultPillar || 0);

      const hasFx = c.currency !== cur && Math.abs(Number(c.fx_rate || 1) - 1) > 1e-9;
      const fxOp = hasFx ? ` × ${{fmtFlex(c.fx_rate)}}` : '';
      const fxLblAr = hasFx ? ' × سعر الصرف' : '';
      const fxLblEn = hasFx ? ' × FX' : '';
      const cUnitAr = fmtUnit(c.unit, 'ar');
      const cUnitEn = fmtUnit(c.unit, 'en');
      const cCurAr = fmtCurrency(c.currency, 'ar');
      const cCurEn = fmtCurrency(c.currency, 'en');
      const lossLbls = fmtLossLabels(c);

      let formula = '';
      let basisAr = '';
      let basisEn = '';

      if (bu && bu.type === 'crew_productivity') {{
        const terms = (bu.crew || []).map((m) => `(${{fmtFlex(m.count)}} × ${{fmt(m.daily_wage_mean)}})`);
        const sh = bu.site_hours;
        const hasSh = sh && Math.abs(Number(sh.paid_shift_hours || 8) - Number(sh.net_productive_hours || 8)) > 1e-9;
        const hasSf = Math.abs(Number(bu.site_factor || 1) - 1) > 1e-9;
        let tailOps = '';
        let sfLblAr = '';
        let sfLblEn = '';
        if (hasSh) {{
          const pTxt = fmtFlex(sh.paid_shift_hours);
          const nTxt = fmtFlex(sh.net_productive_hours);
          tailOps += ` × (${{pTxt}} ÷ ${{nTxt}})`;
          const rsnAr = sh.loss_reason ? ` - ${{sanitizeRtlText(sh.loss_reason)}}` : '';
          const rsnEn = sh.loss_reason ? ` - ${{sh.loss_reason}}` : '';
          sfLblAr = ` × معامل ساعات الموقع (${{pTxt}} ÷ ${{nTxt}} ساعة${{rsnAr}})`;
          sfLblEn = ` × Site Hours (${{pTxt}} ÷ ${{nTxt}} hr${{rsnEn}})`;
        }} else if (hasSf) {{
          tailOps += ` × ${{fmtFlex(bu.site_factor)}}`;
          sfLblAr = ' × معامل الموقع';
          sfLblEn = ' × Site Factor';
        }}
        tailOps += fxOp;
        const prodTxt = fmtFlex(bu.daily_output);
        const crewSumTxt = fmt(c.unit_cost_native);
        const outUAr = fmtUnit(bu.output_unit, 'ar');
        const outUEn = fmtUnit(bu.output_unit, 'en');
        if (terms.length === 1 && !tailOps) {{
          formula = `${{terms[0]}} ÷ ${{prodTxt}} = ${{fmt(costWork)}}`;
        }} else if (!tailOps) {{
          formula = `[${{terms.join(' + ')}}] ÷ ${{prodTxt}} = ${{fmt(costWork)}}`;
        }} else if (terms.length === 1) {{
          formula = `(${{terms[0]}} ÷ ${{prodTxt}})${{tailOps}} = ${{fmt(costWork)}}`;
        }} else {{
          formula = `([${{terms.join(' + ')}}] ÷ ${{prodTxt}})${{tailOps}} = ${{fmt(costWork)}}`;
        }}
        basisAr = `إجمالي يومية الطاقم (${{crewSumTxt}} ${{cCurAr}}) ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)${{sfLblAr}}${{fxLblAr}}`;
        basisEn = `Daily Crew Cost (${{crewSumTxt}} ${{cCurEn}}) ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)${{sfLblEn}}${{fxLblEn}}`;
      }} else if (bu && bu.type === 'equipment_productivity') {{
        const rentTxt = fmt(bu.daily_rental_mean);
        const plantTxt = fmt(c.unit_cost_native);
        const prodTxt = fmtFlex(bu.daily_output);
        const hasFuel = Number(bu.daily_fuel_cost || 0) > 0;
        const hasOp = Number(bu.daily_operator_cost || 0) > 0;
        const hasCnt = Math.abs(Number(bu.equipment_count || 1) - 1) > 1e-9;
        const outUAr = fmtUnit(bu.output_unit, 'ar');
        const outUEn = fmtUnit(bu.output_unit, 'en');
        const inner = [rentTxt];
        const bAr = ['الإيجار'];
        const bEn = ['Rental'];
        if (hasFuel) {{
          inner.push(Number(bu.daily_fuel_liters || 0) > 0 && Number(bu.fuel_price_per_liter || 0) > 0
            ? `(${{fmtFlex(bu.daily_fuel_liters)}} × ${{fmt(bu.fuel_price_per_liter)}})`
            : fmt(bu.daily_fuel_cost));
          bAr.push('الوقود');
          bEn.push('Fuel');
        }}
        if (hasOp) {{
          inner.push(fmt(bu.daily_operator_cost));
          bAr.push('التشغيل');
          bEn.push('Operator');
        }}
        if (inner.length === 1 && !hasCnt && !hasFx) {{
          formula = `${{rentTxt}} ÷ ${{prodTxt}} = ${{fmt(costWork)}}`;
          basisAr = `الإيجار اليومي ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)`;
          basisEn = `Daily Rental ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)`;
        }} else {{
          const sumExpr = inner.join(' + ');
          const dailyExpr = hasCnt ? `${{fmtFlex(bu.equipment_count)}} × [${{sumExpr}}]` : (inner.length > 1 ? `[${{sumExpr}}]` : sumExpr);
          formula = hasFx
            ? `(${{dailyExpr}} ÷ ${{prodTxt}})${{fxOp}} = ${{fmt(costWork)}}`
            : `${{dailyExpr}} ÷ ${{prodTxt}} = ${{fmt(costWork)}}`;
          basisAr = hasCnt
            ? `إجمالي يومية المعدات (${{plantTxt}} ${{cCurAr}}) ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)${{fxLblAr}}`
            : `[${{bAr.join(' + ')}} = ${{plantTxt}} ${{cCurAr}}] ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)${{fxLblAr}}`;
          basisEn = hasCnt
            ? `Daily Plant Cost (${{plantTxt}} ${{cCurEn}}) ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)${{fxLblEn}}`
            : `[${{bEn.join(' + ')}} = ${{plantTxt}} ${{cCurEn}}] ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)${{fxLblEn}}`;
        }}
      }} else if (bu && bu.type === 'freight_trip') {{
        const hasConvM = Math.abs(Number(c.conversion_multiplier || 1) - 1) > 1e-9;
        const hasLoss = Math.abs(Number(c.loss_multiplier || 1) - 1) > 1e-9;
        const convOp = hasConvM ? ` × ${{fmtFlex(c.conversion_multiplier)}}` : '';
        const lossOp = hasLoss ? ` × ${{fmtFlex(c.loss_multiplier)}}` : '';
        const pUAr = fmtUnit(bu.payload_unit || c.unit, 'ar');
        const pUEn = fmtUnit(bu.payload_unit || c.unit, 'en');
        const matQTxt = fmtFlex(bu.material_qty_per_output);
        const capTxt = fmtFlex(bu.payload_capacity);
        const hasUnload = Number(bu.unloading_cost_per_trip || 0) > 0 && Number(c.commercial_discount_pct || 0) === 0 && Number(c.includes_tax_pct || 0) === 0;
        const rateExpr = hasUnload
          ? `(${{fmt(bu.trip_cost_mean)}} + ${{fmt(bu.unloading_cost_per_trip)}})`
          : fmt(c.unit_cost_native);
        const rateLblAr = hasUnload ? '(نولون النقلة + تعتيق وتشوين النقلة)' : 'تكلفة النقلة الصافية';
        const rateLblEn = hasUnload ? '(Trip Freight + Unloading)' : 'Net Trip Cost';
        formula = `(${{matQTxt}} ÷ ${{capTxt}})${{convOp}}${{lossOp}} × ${{rateExpr}}${{fxOp}} = ${{fmt(costWork)}}`;
        basisAr = `(كمية الخامة (${{pUAr}}) ÷ حمولة النقلة (${{capTxt}} ${{pUAr}}))${{hasConvM ? ' × معامل التحويل' : ''}}${{lossLbls.ar}} × ${{rateLblAr}}${{fxLblAr}}`;
        basisEn = `(Material Qty (${{pUEn}}) ÷ Payload (${{capTxt}} ${{pUEn}}))${{hasConvM ? ' × Conv Mult' : ''}}${{lossLbls.en}} × ${{rateLblEn}}${{fxLblEn}}`;
      }} else if (bu && bu.type === 'worker_allowance') {{
        const hasExtra = Number(bu.extra_period_cost || 0) > 0 && Number(c.commercial_discount_pct || 0) === 0 && Number(c.includes_tax_pct || 0) === 0;
        const numExpr = hasExtra
          ? `(${{fmt(bu.period_cost_mean)}} + ${{fmt(bu.extra_period_cost)}})`
          : fmt(c.unit_cost_native);
        const ws = Number(bu.workers_shared || 1);
        const dp = Number(bu.days_per_period || 1);
        let dailyExpr = numExpr;
        if (Math.abs(ws - 1) > 1e-9 && Math.abs(dp - 1) > 1e-9) dailyExpr = `[${{numExpr}} ÷ (${{fmtFlex(ws)}} × ${{fmtFlex(dp)}})]`;
        else if (Math.abs(ws - 1) > 1e-9) dailyExpr = `(${{numExpr}} ÷ ${{fmtFlex(ws)}})`;
        else if (Math.abs(dp - 1) > 1e-9) dailyExpr = `(${{numExpr}} ÷ ${{fmtFlex(dp)}})`;
        const mdTxt = fmtFlex(bu.paid_man_days);
        const wdTxt = fmt(bu.worker_day_cost);
        formula = `${{dailyExpr}} × ${{mdTxt}}${{fxOp}} = ${{fmt(costWork)}}`;
        basisAr = `نصيب العامل اليومي (${{wdTxt}} ${{cCurAr}}) × إجمالي عمالة البند شاملة معامل ساعات الموقع (${{mdTxt}} فرد لكل يوم)${{fxLblAr}}`;
        basisEn = `Daily Cost per Worker (${{wdTxt}} ${{cCurEn}}) × Site-Adjusted Man-Days (${{mdTxt}} person-day)${{fxLblEn}}`;
      }} else if (bu && bu.type === 'overtime_shift') {{
        const wTxt = fmt(bu.crew_daily_wage_mean);
        const stdTxt = fmtFlex(bu.standard_shift_hours);
        const otHTxt = fmtFlex(bu.overtime_hours);
        const otMTxt = fmtFlex(bu.overtime_multiplier);
        const prodTxt = fmtFlex(bu.daily_output);
        const outUAr = fmtUnit(bu.output_unit, 'ar');
        const outUEn = fmtUnit(bu.output_unit, 'en');
        let coreOt = `((${{wTxt}} ÷ ${{stdTxt}}) × ${{otHTxt}} × ${{otMTxt}})`;
        if (Number(bu.crew_headcount || 0) > 0 && Number(bu.evening_meal_per_worker || 0) > 0) {{
          coreOt = `[${{coreOt}} + (${{fmtFlex(bu.crew_headcount)}} × ${{fmt(bu.evening_meal_per_worker)}})]`;
        }}
        if (Math.abs(Number(bu.occurrence_share != null ? bu.occurrence_share : 1) - 1) > 1e-9) {{
          coreOt = `(${{fmtFlex(bu.occurrence_share)}} × ${{coreOt}})`;
        }}
        formula = `${{coreOt}} ÷ ${{prodTxt}}${{fxOp}} = ${{fmt(costWork)}}`;
        basisAr = `(نسبة السهرة × [علاوة ساعات السهرة + وجبة السهرة]) ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)`;
        basisEn = `(Night Share × [Overtime Wage + Evening Meal]) ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)`;
      }} else if (bu && bu.type === 'reuses') {{
        const hasConvM = Math.abs(Number(c.conversion_multiplier || 1) - 1) > 1e-9;
        const hasLoss = Math.abs(Number(c.loss_multiplier || 1) - 1) > 1e-9;
        const convOp = hasConvM ? ` × ${{fmtFlex(c.conversion_multiplier)}}` : '';
        const lossOp = hasLoss ? ` × ${{fmtFlex(c.loss_multiplier)}}` : '';
        formula = `(${{fmtFlex(bu.material_qty_per_use)}} ÷ ${{fmtFlex(bu.reuses_count)}})${{convOp}}${{lossOp}} × ${{fmt(c.unit_cost_native)}}${{fxOp}} = ${{fmt(costWork)}}`;
        basisAr = `(كمية الاستخدام (${{cUnitAr}}) ÷ مرات الاستخدام)${{hasConvM ? ' × معامل التحويل' : ''}}${{lossLbls.ar}} × السعر الصافي${{fxLblAr}}`;
        basisEn = `(Qty per Use (${{cUnitEn}}) ÷ Reuses)${{hasConvM ? ' × Conv Mult' : ''}}${{lossLbls.en}} × Net Rate${{fxLblEn}}`;
      }} else if (c.cost_basis === 'lump_sum_amortized') {{
        const denomQ = hasConv ? (Number(liveQty) * engFactor) : Number(liveQty);
        const hasConvM = Math.abs(Number(c.conversion_multiplier || 1) - 1) > 1e-9;
        const hasLoss = Math.abs(Number(c.loss_multiplier || 1) - 1) > 1e-9;
        const convOp = hasConvM ? ` × ${{fmtFlex(c.conversion_multiplier)}}` : '';
        const lossOp = hasLoss ? ` × ${{fmtFlex(c.loss_multiplier)}}` : '';
        formula = `(${{fmtFlex(c.raw_quantity_input)}}${{convOp}}${{lossOp}} × ${{fmt(c.unit_cost_native)}}${{fxOp}}) ÷ ${{fmt(denomQ)}} = ${{fmt(costWork)}}`;
        basisAr = `(كمية المقطوعية${{hasConvM ? ' × معامل التحويل' : ''}}${{lossLbls.ar}} × السعر الصافي${{fxLblAr}}) ÷ إجمالي الكمية (${{workUAr}})`;
        basisEn = `(Lot Qty${{hasConvM ? ' × Conv Mult' : ''}}${{lossLbls.en}} × Net Rate${{fxLblEn}}) ÷ Total Quantity (${{workUEn}})`;
      }} else {{
        const qWork = hasConv ? (c.eng_raw_quantity_input != null ? c.eng_raw_quantity_input : (c.raw_quantity_input / engFactor)) : c.raw_quantity_input;
        const hasConvM = Math.abs(Number(c.conversion_multiplier || 1) - 1) > 1e-9;
        const hasLoss = Math.abs(Number(c.loss_multiplier || 1) - 1) > 1e-9;
        const convOp = hasConvM ? ` × ${{fmtFlex(c.conversion_multiplier)}}` : '';
        const lossOp = hasLoss ? ` × ${{fmtFlex(c.loss_multiplier)}}` : '';
        formula = `${{fmtFlex(qWork)}}${{convOp}}${{lossOp}} × ${{fmt(c.unit_cost_native)}}${{fxOp}} = ${{fmt(costWork)}}`;
        basisAr = `الكمية (${{cUnitAr}})${{hasConvM ? ' × معامل التحويل' : ''}}${{lossLbls.ar}} × السعر الصافي${{fxLblAr}}`;
        basisEn = `Qty (${{cUnitEn}})${{hasConvM ? ' × Conv Mult' : ''}}${{lossLbls.en}} × Net Rate${{fxLblEn}}`;
      }}

      rawEntries.push({{
        pillar: cPillar,
        stageOrder: st.order,
        stageName: st.name,
        titleAr: sanitizeRtlText(c.name),
        titleEn: c.name,
        basisAr,
        basisEn,
        formula,
        unitAr: workRateAr,
        unitEn: workRateEn,
        amountWork: costWork,
        amountBoqSc: costSc,
      }});

      return {{
        ...c,
        effNetQty: netQtyNum,
        grossQty: Number(grossQtySc) / 1e24,
        cost: scaledToNum2(costSc),
        costWork,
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

      const baseWork = scaledToNum2(mulScaled(baseSc, scaleToWorkSc));
      const amtWork = scaledToNum2(mulScaled(amtSc, scaleToWorkSc));
      const pctTxt = fmtFlex(Number(a.pct) * 100);
      const aPillar = Number(a.pillar || (hasPillars ? 6 : 0));
      rawEntries.push({{
        pillar: aPillar,
        stageOrder: st.order,
        stageName: st.name,
        titleAr: sanitizeRtlText(a.name),
        titleEn: a.name,
        basisAr: 'وعاء الاحتساب × النسبة المئوية',
        basisEn: 'Base Amount × Percentage',
        formula: `${{fmt(baseWork)}} × ${{pctTxt}}% = ${{fmt(amtWork)}}`,
        unitAr: workRateAr,
        unitEn: workRateEn,
        amountWork: amtWork,
        amountBoqSc: amtSc,
      }});
      return {{ ...a, amt: scaledToNum2(amtSc), amtWork }};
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

      const baseWork = scaledToNum2(mulScaled(mbaseSc, scaleToWorkSc));
      const mWork = scaledToNum2(mulScaled(marginAmtSc, scaleToWorkSc));
      const pctTxt = fmtFlex(Number(st.margin.pct) * 100);
      const mPillar = Number(st.margin.pillar || st.margin_pillar || (stDefaultPillar || (hasPillars ? 6 : 0)));
      rawEntries.push({{
        pillar: mPillar,
        stageOrder: st.order,
        stageName: st.name,
        titleAr: `هامش مرحلة: ${{sanitizeRtlText(st.actor)}}`,
        titleEn: st.margin.label || `Markup: ${{st.actor}}`,
        basisAr: st.margin.mode === 'markup' ? 'التكلفة الخاضعة للهامش × نسبة الإضافة' : '[التكلفة ÷ (1 - نسبة الهامش)] - التكلفة',
        basisEn: st.margin.mode === 'markup' ? 'Applicable Base × Markup %' : '[Base ÷ (1 - Margin %)] - Base',
        formula: st.margin.mode === 'markup'
          ? `${{fmt(baseWork)}} × ${{pctTxt}}% = ${{fmt(mWork)}}`
          : `[${{fmt(baseWork)}} ÷ (1 - ${{pctTxt}}%)] - ${{fmt(baseWork)}} = ${{fmt(mWork)}}`,
        unitAr: workRateAr,
        unitEn: workRateEn,
        amountWork: mWork,
        amountBoqSc: marginAmtSc,
      }});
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

        const baseWork = scaledToNum2(mulScaled(tbaseSc, scaleToWorkSc));
        const tWork = scaledToNum2(mulScaled(tamtSc, scaleToWorkSc));
        const pctTxt = fmtFlex(Number(st.tax.pct) * 100);
        rawEntries.push({{
          pillar: hasPillars ? 6 : 0,
          stageOrder: st.order,
          stageName: st.name,
          titleAr: sanitizeRtlText(st.tax.name),
          titleEn: st.tax.name,
          basisAr: 'الوعاء الخاضع × نسبة الضريبة غير المستردة',
          basisEn: 'Taxable Base × Non-Recoverable Tax %',
          formula: `${{fmt(baseWork)}} × ${{pctTxt}}% = ${{fmt(tWork)}}`,
          unitAr: workRateAr,
          unitEn: workRateEn,
          amountWork: tWork,
          amountBoqSc: tamtSc,
        }});
      }}
    }}

    const stageNetSc = preMarginSc + marginAmtSc + nonRecTaxSc;
    runningNetSc += stageNetSc;

    return {{
      ...st,
      comps,
      adders,
      marginAmt: scaledToNum2(marginAmtSc),
      marginAmtWork: scaledToNum2(mulScaled(marginAmtSc, scaleToWorkSc)),
      recTax: scaledToNum2(recTaxSc),
      nonRecTax: scaledToNum2(nonRecTaxSc),
      stageNet: scaledToNum2(stageNetSc),
      stageWork: scaledToNum2(mulScaled(stageNetSc, scaleToWorkSc)),
      cumNet: scaledToNum2(runningNetSc),
    }};
  }});

  const liveSteps = [];
  const livePillars = [];
  let stepNo = 0;
  let runningWorkCost = 0;

  if (hasPillars) {{
    [1, 2, 3, 4, 5, 6].forEach((pIdx) => {{
      const pEnts = rawEntries.filter((e) => e.pillar === pIdx);
      if (pEnts.length === 0) return;
      let pWorkSum = 0;
      let pBoqSc = 0n;
      const pTerms = [];
      pEnts.forEach((ent) => {{
        stepNo += 1;
        pWorkSum = Math.round((pWorkSum + ent.amountWork) * 100) / 100;
        pBoqSc += ent.amountBoqSc;
        pTerms.push(fmt(ent.amountWork));
        liveSteps.push({{
          step: stepNo,
          pillar: pIdx,
          titleAr: ent.titleAr,
          titleEn: ent.titleEn,
          basisAr: ent.basisAr,
          basisEn: ent.basisEn,
          formula: ent.formula,
          unitAr: ent.unitAr,
          unitEn: ent.unitEn,
          isSubtotal: false,
          isTotal: false,
        }});
      }});
      runningWorkCost = Math.round((runningWorkCost + pWorkSum) * 100) / 100;
      const pDef = PILLAR_DEFS[pIdx];
      stepNo += 1;
      const subFormula = pTerms.length > 1 ? `${{pTerms.join(' + ')}} = ${{fmt(pWorkSum)}}` : fmt(pWorkSum);
      liveSteps.push({{
        step: stepNo,
        pillar: pIdx,
        titleAr: `إجمالي ${{pDef.ar}}`,
        titleEn: `Subtotal - ${{pDef.en}}`,
        basisAr: `مجموع عناصر المحور (الإجمالي التراكمي: ${{fmt(runningWorkCost)}} ${{workRateAr}})`,
        basisEn: `Sum of pillar items (Cumulative: ${{fmt(runningWorkCost)}} ${{workRateEn}})`,
        formula: subFormula,
        unitAr: workRateAr,
        unitEn: workRateEn,
        isSubtotal: true,
        isTotal: false,
      }});
      livePillars.push({{
        pillar: pIdx,
        titleAr: pDef.ar,
        titleEn: pDef.en,
        amountWork: pWorkSum,
        amountBoq: scaledToNum2(pBoqSc),
      }});
    }});
    rawEntries.filter((e) => !PILLAR_DEFS[e.pillar]).forEach((ent) => {{
      stepNo += 1;
      runningWorkCost = Math.round((runningWorkCost + ent.amountWork) * 100) / 100;
      liveSteps.push({{
        step: stepNo,
        pillar: 0,
        titleAr: ent.titleAr,
        titleEn: ent.titleEn,
        basisAr: ent.basisAr,
        basisEn: ent.basisEn,
        formula: ent.formula,
        unitAr: ent.unitAr,
        unitEn: ent.unitEn,
        isSubtotal: false,
        isTotal: false,
      }});
    }});
  }} else {{
    computedStages.forEach((st) => {{
      const stEnts = rawEntries.filter((e) => e.stageOrder === st.order);
      stEnts.forEach((ent) => {{
        stepNo += 1;
        liveSteps.push({{
          step: stepNo,
          pillar: 0,
          titleAr: ent.titleAr,
          titleEn: ent.titleEn,
          basisAr: ent.basisAr,
          basisEn: ent.basisEn,
          formula: ent.formula,
          unitAr: ent.unitAr,
          unitEn: ent.unitEn,
          isSubtotal: false,
          isTotal: false,
        }});
      }});
      const stageWork = st.stageWork;
      runningWorkCost = Math.round((runningWorkCost + stageWork) * 100) / 100;
      if (totalStageCount > 1) {{
        stepNo += 1;
        const stTerms = stEnts.map((e) => fmt(e.amountWork));
        const subFormula = stTerms.length > 1 ? `${{stTerms.join(' + ')}} = ${{fmt(stageWork)}}` : fmt(stageWork);
        liveSteps.push({{
          step: stepNo,
          pillar: 0,
          titleAr: `إجمالي مرحلة: ${{sanitizeRtlText(st.name)}}`,
          titleEn: `Stage Subtotal: ${{st.name}}`,
          basisAr: `مجموع بنود المرحلة (الإجمالي التراكمي: ${{fmt(runningWorkCost)}} ${{workRateAr}})`,
          basisEn: `Sum of stage items (Cumulative: ${{fmt(runningWorkCost)}} ${{workRateEn}})`,
          formula: subFormula,
          unitAr: workRateAr,
          unitEn: workRateEn,
          isSubtotal: true,
          isTotal: false,
        }});
      }}
    }});
  }}

  const runningNet = scaledToNum2(runningNetSc);
  const netEngRate = hasConv ? scaledToNum2(mulScaled(runningNetSc, scaleToWorkSc)) : runningNet;
  const totalProjectNet = scaledToNum2(mulScaled(runningNetSc, liveQty));

  if (hasConv) {{
    stepNo += 1;
    liveSteps.push({{
      step: stepNo,
      pillar: 0,
      isFinalConv: true,
      titleAr: `تحويل التكلفة المباشرة من ${{workUAr}} إلى وحدة المقايسة ${{itemUAr}}`,
      titleEn: `Convert Direct Cost from ${{workUEn}} to BOQ Unit ${{itemUEn}}`,
      basisAr: `تكلفة ${{workUAr}} × معامل التحويل لوحدة المقايسة`,
      basisEn: `Cost per ${{workUEn}} × Conversion Factor`,
      formula: `${{fmt(netEngRate)}} × ${{fmtFlex(engFactor)}} = ${{fmt(runningNet)}}`,
      unitAr: boqRateAr,
      unitEn: boqRateEn,
      isSubtotal: false,
      isTotal: true,
    }});
  }}
  if (Number(liveQty) !== 1) {{
    stepNo += 1;
    liveSteps.push({{
      step: stepNo,
      pillar: 0,
      isFinalConv: true,
      titleAr: `إجمالي التكلفة المباشرة لكامل الكمية (${{fmt(liveQty)}} ${{itemUAr}})`,
      titleEn: `Total Direct Cost for Full Quantity (${{fmt(liveQty)}} ${{itemUEn}})`,
      basisAr: `تكلفة وحدة المقايسة (${{itemUAr}}) × إجمالي كمية المقايسة`,
      basisEn: `Net Unit Cost (${{itemUEn}}) × Full BOQ Quantity`,
      formula: `${{fmt(runningNet)}} × ${{fmt(liveQty)}} = ${{fmt(totalProjectNet)}}`,
      unitAr: curAr,
      unitEn: curEn,
      isSubtotal: false,
      isTotal: true,
    }});
  }}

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

  let liveExecCmp = null;
  if (curState.execution_comparison) {{
    const ecMeta = curState.execution_comparison;
    const subIds = new Set(ecMeta.subcontractor_stage_ids || []);
    const wageIds = new Set(ecMeta.direct_wage_component_ids || []);
    const insPct = Number((curState.project && curState.project.direct_labor_social_insurance_pct != null)
      ? curState.project.direct_labor_social_insurance_pct
      : (ecMeta.direct_labor_social_insurance_pct || 0));
    let removedSc = 0n;
    let wageSc = 0n;
    computedStages.forEach((st) => {{
      if (!subIds.has(st.id)) return;
      (st.adders || []).forEach((ad) => {{ removedSc += toScaled(ad.amt != null ? ad.amt : (ad.amount_target || 0)); }});
      removedSc += toScaled(st.marginAmt || 0);
      (st.comps || []).forEach((c) => {{
        if (wageIds.has(c.id)) wageSc += toScaled(c.cost != null ? c.cost : (c.cost_target || 0));
      }});
    }});
    const inhInsSc = round2Scaled(mulScaled(wageSc, insPct));
    const inhNetSc = runningNetSc - removedSc + inhInsSc;
    const inhNetBoq = scaledToNum2(inhNetSc);
    const inhNetWork = hasConv ? scaledToNum2(mulScaled(inhNetSc, scaleToWorkSc)) : inhNetBoq;
    const inhTot = scaledToNum2(mulScaled(inhNetSc, liveQty));
    const savBoqSc = runningNetSc - inhNetSc;
    const savBoq = scaledToNum2(savBoqSc);
    const savWork = hasConv ? scaledToNum2(mulScaled(savBoqSc, scaleToWorkSc)) : savBoq;
    const savTot = scaledToNum2(mulScaled(savBoqSc, liveQty));
    const savPct = runningNet > 0 ? Math.round((savBoq / runningNet) * 10000) / 100 : 0;
    liveExecCmp = {{
      insPct,
      insBoq: scaledToNum2(inhInsSc),
      insWork: hasConv ? scaledToNum2(mulScaled(inhInsSc, scaleToWorkSc)) : scaledToNum2(inhInsSc),
      subBoq: runningNet,
      subWork: netEngRate,
      subTot: totalProjectNet,
      inhBoq: inhNetBoq,
      inhWork: inhNetWork,
      inhTot,
      savBoq,
      savWork,
      savTot,
      savPct,
    }};
  }}

  return {{
    runningNet,
    netEngRate,
    totalProjectNet,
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
    liveSteps,
    livePillars,
    liveExecCmp,
  }};
}}

function computeLiveBreakpoints(curState, baseRes) {{
  const baseQty = Number(baseRes.liveQty || 1);
  const mults = [0.25, 1.0, 2.5];
  const origLiveQty = curState.project._live_qty;
  const out = [];
  try {{
    for (const m of mults) {{
      if (m === 1.0) {{
        out.push({{
          mult: 1.0,
          qty: baseQty,
          netBoq: baseRes.runningNet,
          netWork: baseRes.netEngRate,
          totalProj: baseRes.totalProjectNet,
          deltaPct: 0,
        }});
      }} else {{
        const q = Math.max(0.01, Math.round(baseQty * m * 100) / 100);
        curState.project._live_qty = q;
        const r = computeGraphState(curState);
        const dp = baseRes.runningNet > 0 ? Math.round(((r.runningNet - baseRes.runningNet) / baseRes.runningNet) * 10000) / 100 : 0;
        out.push({{
          mult: m,
          qty: q,
          netBoq: r.runningNet,
          netWork: r.netEngRate,
          totalProj: r.totalProjectNet,
          deltaPct: dp,
        }});
      }}
    }}
  }} finally {{
    if (origLiveQty === undefined) delete curState.project._live_qty;
    else curState.project._live_qty = origLiveQty;
  }}
  return out;
}}

function applyTheme(pref) {{
  themePref = pref;
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  root.setAttribute('data-theme', pref);
  if (pref === 'light' || pref === 'dark') {{
    root.setAttribute('data-resolved-theme', pref);
  }} else {{
    const isDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    root.setAttribute('data-resolved-theme', isDark ? 'dark' : 'light');
  }}
  document.querySelectorAll('[data-theme-btn]').forEach((b) => {{
    b.classList.toggle('active', b.getAttribute('data-theme-btn') === pref);
  }});
}}

function formatRangeBadge(low, high, cur, t) {{
  if (low == null || high == null || Math.abs(Number(high) - Number(low)) < 1e-6) {{
    return `<span class="range-pill">${{escHtml(t.fixedTariff)}}</span>`;
  }}
  const curDisp = fmtCurrency(cur, uiLang);
  if (uiLang === 'ar') {{
    return `<span class="range-pill">${{fmt(low)}} إلى ${{fmt(high)}} ${{escHtml(curDisp)}}</span>`;
  }}
  return `<span class="range-pill"><bdi dir="ltr">${{fmt(low)}} - ${{fmt(high)}}</bdi> <span>${{escHtml(curDisp)}}</span></span>`;
}}

function renderAll() {{
  if (typeof document === 'undefined') return;
  const t = I18N[uiLang] || I18N.en;
  const isAr = uiLang === 'ar';
  document.documentElement.lang = isAr ? 'ar' : 'en';
  document.documentElement.dir = isAr ? 'rtl' : 'ltr';

  document.getElementById('lbl-brand-tag').textContent = t.brandTag;
  document.getElementById('btn-theme-sys').textContent = t.themeSys;
  document.getElementById('btn-theme-light').textContent = t.themeLight;
  document.getElementById('btn-theme-dark').textContent = t.themeDark;
  document.getElementById('btn-reset').textContent = t.reset;
  document.getElementById('btn-print').textContent = t.print;
  document.getElementById('sec1-title').textContent = t.sec1Title;
  document.getElementById('sec1-sub').textContent = t.sec1Sub;
  document.getElementById('btn-rng-low').textContent = t.rngLow;
  document.getElementById('btn-rng-mean').textContent = t.rngMean;
  document.getElementById('btn-rng-high').textContent = t.rngHigh;
  document.getElementById('sec2-title').textContent = t.sec2Title;
  document.getElementById('sec2-sub').textContent = t.sec2Sub;
  document.getElementById('ftr-note').textContent = t.ftrNote;

  document.querySelectorAll('[data-lang-btn]').forEach((b) => {{
    b.classList.toggle('active', b.getAttribute('data-lang-btn') === uiLang);
  }});
  document.querySelectorAll('[data-range-btn]').forEach((b) => {{
    b.classList.toggle('active', b.getAttribute('data-range-btn') === rangeMode);
  }});

  const proj = state.project || {{}};
  const cur = String(proj.target_currency || '');
  const unit = String(proj.item_unit || 'unit');
  const engUnit = String(proj.engineering_unit || unit);
  const engFactor = Number(proj.engineering_to_boq_factor || 1);
  const hasConv = Math.abs(engFactor - 1) > 1e-9;
  const workUnit = hasConv ? engUnit : unit;

  const curDisp = fmtCurrency(cur, uiLang);
  const unitDisp = fmtUnit(unit, uiLang);
  const engUnitDisp = fmtUnit(engUnit, uiLang);
  const boqRateDisp = fmtRateUnit(cur, unit, uiLang);
  const engRateDisp = fmtRateUnit(cur, engUnit, uiLang);
  const workRateDisp = fmtRateUnit(cur, workUnit, uiLang);

  const hdrEl = document.getElementById('hdr-title');
  if (hdrEl && proj.item_name) {{
    hdrEl.textContent = isAr ? sanitizeRtlText(proj.item_name) : String(proj.item_name);
  }}

  const res = computeGraphState(state);
  const dispRecTax = res.totalRecTax > 0 ? res.totalRecTax : (res.grossRate > res.runningNet ? res.totalEmbRecTax : 0);

  document.getElementById('hdr-meta').innerHTML = `
    <span class="meta-item">${{escHtml(t.role)}}: <strong>${{escHtml(proj.asker_role || 'Main Contractor')}}</strong></span>
    <span class="meta-item">${{escHtml(t.location)}}: <strong>${{escHtml(proj.location || '-')}}</strong></span>
    <span class="meta-item">${{escHtml(t.boqQty)}}:
      <input id="inp-boq-qty" class="num-in sm" type="number" step="any" min="0.0001" value="${{escHtml(String(res.liveQty))}}"/>
      <strong>${{escHtml(unitDisp)}}</strong>
    </span>
    <span class="meta-item">${{escHtml(t.date)}}: <strong class="ltr-num">${{escHtml(proj.analysis_date || '-')}}</strong></span>
  `;

  const specEl = document.getElementById('hdr-spec');
  if (proj.specification_summary) {{
    specEl.style.display = 'block';
    const specTxt = isAr ? sanitizeRtlText(proj.specification_summary) : String(proj.specification_summary);
    specEl.innerHTML = `<strong>${{escHtml(t.spec)}}:</strong> ${{escHtml(specTxt)}}`;
  }} else {{
    specEl.style.display = 'none';
  }}

  let cardsHtml = `
    <div class="stat-card primary">
      <div class="stat-label">${{escHtml(t.netBoq)}}</div>
      <div class="stat-value"><span class="stat-num">${{fmt(res.runningNet)}}</span><span class="stat-unit">${{escHtml(boqRateDisp)}}</span></div>
      <div class="stat-sub">${{escHtml(t.netBoqSub)}}</div>
    </div>
  `;
  if (hasConv) {{
    const convSubHtml = isAr
      ? `كل <bdi dir="ltr">1</bdi> ${{escHtml(unitDisp)}} يعادل <bdi dir="ltr">${{fmtFlex(engFactor)}}</bdi> ${{escHtml(engUnitDisp)}}`
      : `<bdi dir="ltr">1 ${{escHtml(unitDisp)}} = ${{fmtFlex(engFactor)}} ${{escHtml(engUnitDisp)}}</bdi>`;
    cardsHtml += `
      <div class="stat-card">
        <div class="stat-label">${{escHtml(t.netEng)}} <span style="white-space:nowrap">(<bdi dir="ltr">1</bdi> ${{escHtml(engUnitDisp)}})</span></div>
        <div class="stat-value"><span class="stat-num">${{fmt(res.netEngRate)}}</span><span class="stat-unit">${{escHtml(engRateDisp)}}</span></div>
        <div class="stat-sub">${{convSubHtml}}</div>
      </div>
    `;
  }}
  const confRangeHtml = isAr
    ? `من ${{fmt(res.lowRate)}} إلى ${{fmt(res.highRate)}} ${{escHtml(boqRateDisp)}} (<bdi dir="ltr">${{escHtml(res.aaceClass)}}</bdi>)`
    : `<bdi dir="ltr">${{fmt(res.lowRate)}} - ${{fmt(res.highRate)}}</bdi> ${{escHtml(boqRateDisp)}} (${{escHtml(res.aaceClass)}})`;
  cardsHtml += `
    <div class="stat-card">
      <div class="stat-label">${{escHtml(t.totalProj)}} (<bdi dir="ltr">${{fmt(res.liveQty)}}</bdi> ${{escHtml(unitDisp)}})</div>
      <div class="stat-value"><span class="stat-num">${{fmt(res.totalProjectNet)}}</span><span class="stat-unit">${{escHtml(curDisp)}}</span></div>
      <div class="stat-sub">${{confRangeHtml}}</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">${{escHtml(t.recVat)}}</div>
      <div class="stat-value"><span class="stat-num">${{fmt(dispRecTax)}}</span><span class="stat-unit">${{escHtml(boqRateDisp)}}</span></div>
      <div class="stat-sub">${{dispRecTax > 0 ? `${{escHtml(t.cashOutlay)}}: <bdi dir="ltr">${{fmt(res.grossRate)}}</bdi> ${{escHtml(boqRateDisp)}}` : escHtml(t.noRecVat)}}</div>
    </div>
  `;
  document.getElementById('summary-cards').innerHTML = cardsHtml;

  const pillarEl = document.getElementById('pillar-cards');
  if (pillarEl) {{
    if (res.livePillars && res.livePillars.length > 0) {{
      pillarEl.style.display = 'grid';
      pillarEl.innerHTML = res.livePillars.map((p) => {{
        const pAmt = hasConv ? p.amountWork : p.amountBoq;
        const sharePct = res.runningNet > 0 ? ((p.amountBoq / res.runningNet) * 100) : 0;
        return `
          <div class="pillar-card">
            <div class="pillar-name">${{escHtml(isAr ? p.titleAr : p.titleEn)}}</div>
            <div class="pillar-amt">
              <strong><bdi dir="ltr">${{fmt(pAmt)}}</bdi> ${{escHtml(workRateDisp)}}</strong>
              <span><bdi dir="ltr">${{fmtFlex(Math.round(sharePct * 100) / 100)}}%</bdi></span>
            </div>
          </div>
        `;
      }}).join('');
    }} else {{
      pillarEl.style.display = 'none';
      pillarEl.innerHTML = '';
    }}
  }}

  const hasBurdenControls = (state.stages || []).some((st) =>
    (st.components || []).some((c) => c.buildup && (c.buildup.type === 'worker_allowance' || c.buildup.type === 'overtime_shift'))
  );
  const siteGrp = document.getElementById('site-preset-group');
  if (siteGrp) {{
    siteGrp.style.display = hasBurdenControls ? 'inline-flex' : 'none';
    const bRem = document.getElementById('btn-site-remote');
    const bIn = document.getElementById('btn-site-incity');
    const bUrb = document.getElementById('btn-site-urban');
    if (bRem) bRem.textContent = t.siteRemote;
    if (bIn) bIn.textContent = t.siteInCity;
    if (bUrb) bUrb.textContent = t.siteUrban;
    document.querySelectorAll('[data-site-preset]').forEach((b) => {{
      b.classList.toggle('active', b.getAttribute('data-site-preset') === sitePreset);
    }});
  }}

  const decEl = document.getElementById('decision-panel');
  if (decEl) {{
    let decHtml = '';
    if (res.liveExecCmp) {{
      const ec = res.liveExecCmp;
      const insPctDisp = Math.round(ec.insPct * 10000) / 100;
      const subMain = hasConv ? ec.subWork : ec.subBoq;
      const inhMain = hasConv ? ec.inhWork : ec.inhBoq;
      const savMain = hasConv ? ec.savWork : ec.savBoq;
      const isSaving = ec.savBoq >= 0;
      decHtml += `
        <div class="decision-card" id="exec-cmp-card">
          <div class="decision-title">
            <span>${{escHtml(t.execTitle)}}</span>
            <span class="meta-item" style="font-weight:500;">${{escHtml(t.execInsLbl)}}:
              <input class="num-in sm" type="number" step="any" min="0" max="100" data-edit="inhouse-ins-pct" value="${{escHtml(String(insPctDisp))}}"/>%
            </span>
          </div>
          <div class="cmp-cols">
            <div class="cmp-box">
              <div class="cmp-box-lbl">${{escHtml(t.execSubLbl)}}</div>
              <div class="cmp-box-val"><bdi dir="ltr">${{fmt(subMain)}}</bdi> <span class="stat-unit">${{escHtml(workRateDisp)}}</span></div>
              <div class="cmp-box-sub">${{hasConv ? `<bdi dir="ltr">${{fmt(ec.subBoq)}}</bdi> ${{escHtml(boqRateDisp)}} | ` : ''}}<bdi dir="ltr">${{fmt(ec.subTot)}}</bdi> ${{escHtml(curDisp)}}</div>
            </div>
            <div class="cmp-box">
              <div class="cmp-box-lbl">${{escHtml(t.execInhLbl)}}</div>
              <div class="cmp-box-val"><bdi dir="ltr">${{fmt(inhMain)}}</bdi> <span class="stat-unit">${{escHtml(workRateDisp)}}</span></div>
              <div class="cmp-box-sub">${{escHtml(t.execInhNote)}}: <bdi dir="ltr">${{fmt(hasConv ? ec.insWork : ec.insBoq)}}</bdi> ${{escHtml(workRateDisp)}}</div>
            </div>
            <div class="cmp-box highlight">
              <div class="cmp-box-lbl">${{escHtml(isSaving ? t.execSavLbl : t.execPremLbl)}}</div>
              <div class="cmp-box-val"><bdi dir="ltr">${{fmt(Math.abs(savMain))}}</bdi> <span class="stat-unit">${{escHtml(workRateDisp)}}</span></div>
              <div class="cmp-box-sub"><bdi dir="ltr">${{fmtFlex(Math.abs(ec.savPct))}}%</bdi> | <bdi dir="ltr">${{fmt(Math.abs(ec.savTot))}}</bdi> ${{escHtml(curDisp)}}</div>
            </div>
          </div>
        </div>
      `;
    }}
    const liveBps = computeLiveBreakpoints(state, res);
    if (liveBps.length === 3) {{
      const bpLabels = [t.bpSmall, t.bpBase, t.bpLarge];
      const bpCards = liveBps.map((bp, idx) => {{
        const mainVal = hasConv ? bp.netWork : bp.netBoq;
        const deltaTxt = idx === 1 ? '0%' : `${{bp.deltaPct > 0 ? '+' : ''}}${{fmtFlex(bp.deltaPct)}}%`;
        return `
          <div class="cmp-box ${{idx === 1 ? 'highlight' : ''}}">
            <div class="cmp-box-lbl">${{escHtml(bpLabels[idx])}} (<bdi dir="ltr">${{fmt(bp.qty)}}</bdi> ${{escHtml(unitDisp)}})</div>
            <div class="cmp-box-val"><bdi dir="ltr">${{fmt(mainVal)}}</bdi> <span class="stat-unit">${{escHtml(workRateDisp)}}</span></div>
            <div class="cmp-box-sub">${{hasConv ? `<bdi dir="ltr">${{fmt(bp.netBoq)}}</bdi> ${{escHtml(boqRateDisp)}} | ` : ''}}<bdi dir="ltr">${{deltaTxt}}</bdi></div>
          </div>
        `;
      }}).join('');
      decHtml += `
        <div class="decision-card" id="qty-bp-card">
          <div class="decision-title"><span>${{escHtml(t.bpTitle)}}</span></div>
          <div class="bp-cols">${{bpCards}}</div>
        </div>
      `;
    }}
    if (decHtml) {{
      decEl.style.display = 'grid';
      decEl.innerHTML = decHtml;
    }} else {{
      decEl.style.display = 'none';
      decEl.innerHTML = '';
    }}
  }}

  // Group components into Materials/Fixings, Crew & Site Hours, Burden/Overtime, and Equipment/Freight
  const matRows = [];
  const crewRows = [];
  const burdenRows = [];
  const equipRows = [];
  const levyRows = [];

  res.computedStages.forEach((st, sIdx) => {{
    st.comps.forEach((c, cIdx) => {{
      const bu = c.buildup;
      const btype = bu && bu.type ? bu.type : null;
      const ps = c.price_survey || {{}};
      if (btype === 'worker_allowance' || btype === 'overtime_shift') {{
        burdenRows.push({{ st, sIdx, c, cIdx, bu, ps }});
      }} else if (btype === 'crew_productivity' || (!btype && c.category === 'labor')) {{
        crewRows.push({{ st, sIdx, c, cIdx, bu, ps }});
      }} else if (btype === 'equipment_productivity' || btype === 'reuses' || btype === 'freight_trip' || ['equipment', 'logistics', 'subcontract', 'other'].includes(c.category)) {{
        equipRows.push({{ st, sIdx, c, cIdx, bu, ps }});
      }} else {{
        matRows.push({{ st, sIdx, c, cIdx, bu, ps }});
      }}
    }});
    (st.adders || []).forEach((a, aIdx) => {{
      levyRows.push({{ kind: 'adder', st, sIdx, a, aIdx }});
    }});
    if (st.margin) {{
      levyRows.push({{ kind: 'margin', st, sIdx, m: st.margin }});
    }}
  }});

  let tablesHtml = '';

  if (matRows.length > 0) {{
    const rows = matRows.map(({{ sIdx, c, cIdx, ps }}) => {{
      const workQ = c.cost_basis === 'lump_sum_amortized'
        ? c.raw_quantity_input
        : (hasConv ? (c.eng_raw_quantity_input != null ? c.eng_raw_quantity_input : c.raw_quantity_input / engFactor) : c.raw_quantity_input);
      const dispCost = hasConv ? c.costWork : c.cost;
      const dispName = isAr ? sanitizeRtlText(c.name) : c.name;
      const isForeignCur = String(c.currency || '').trim().toUpperCase() !== cur.toUpperCase();
      const lbParts = Array.isArray(c.loss_breakdown)
        ? c.loss_breakdown.filter((it) => Number(it && it.pct ? it.pct : 0) > 0).map((it) => {{
            const pTxt = fmtFlex(Number(it.pct) * 100);
            const rsn = String(it.reason || '').trim();
            return rsn ? `${{pTxt}}% ${{isAr ? sanitizeRtlText(rsn) : rsn}}` : `${{pTxt}}%`;
          }})
        : [];
      return `
        <tr>
          <td>
            <strong>${{escHtml(dispName)}}</strong>
            ${{c.cost_basis === 'lump_sum_amortized' ? `<span class="sub-note">${{escHtml(t.lotLbl)}}</span>` : ''}}
            ${{lbParts.length > 0 ? `<span class="sub-note">${{escHtml(lbParts.join(' + '))}}</span>` : ''}}
          </td>
          <td>${{escHtml(fmtUnit(c.unit, uiLang))}}</td>
          <td class="num">${{formatRangeBadge(ps.low_native_effective, ps.high_native_effective, c.currency, t)}}</td>
          <td class="num">
            <input class="num-in sm" type="number" step="any" min="0" data-edit="mat-qty" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(Number(workQ.toFixed(6))))}}"/>
          </td>
          <td class="num"><span class="ltr-num">${{fmtFlex(c.loss_multiplier)}}x</span></td>
          <td class="num">
            <div class="in-stack">
              <input class="num-in" type="number" step="any" min="0" data-edit="unit-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(c.unit_cost_native))}}"/>
              ${{isForeignCur ? `<span class="sub-note">${{escHtml(fmtCurrency(c.currency, uiLang))}}</span>` : ''}}
            </div>
          </td>
          <td class="num"><strong class="ltr-num">${{fmt(dispCost)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <div class="card-table">
        <div class="table-title">
          <span>${{escHtml(t.tblMat)}}</span>
          <span class="section-sub">${{escHtml(workRateDisp)}}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colItem)}}</th>
                <th>${{escHtml(t.colUnit)}}</th>
                <th class="num">${{escHtml(t.colRange)}}</th>
                <th class="num">${{escHtml(t.colQty)}}</th>
                <th class="num">${{escHtml(t.colWaste)}}</th>
                <th class="num">${{escHtml(t.colRate)}} (${{escHtml(curDisp)}})</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </div>
    `;
  }}

  if (crewRows.length > 0) {{
    const rows = crewRows.map(({{ sIdx, c, cIdx, bu, ps }}) => {{
      const dispCost = hasConv ? c.costWork : c.cost;
      const dispName = isAr ? sanitizeRtlText(c.name) : c.name;
      if (bu && bu.type === 'crew_productivity') {{
        const memberHtml = (bu.crew || []).map((m, mIdx) => `
          <tr>
            <td>${{escHtml(isAr ? sanitizeRtlText(m.role) : m.role)}}</td>
            <td class="num">${{formatRangeBadge(m.daily_wage_low, m.daily_wage_high, c.currency, t)}}</td>
            <td class="num">
              <input class="num-in sm" type="number" step="any" min="0.01" data-edit="crew-cnt" data-s="${{sIdx}}" data-c="${{cIdx}}" data-m="${{mIdx}}" value="${{escHtml(String(m.count))}}"/>
            </td>
            <td class="num">
              <input class="num-in" type="number" step="any" min="0" data-edit="crew-wage" data-s="${{sIdx}}" data-c="${{cIdx}}" data-m="${{mIdx}}" value="${{escHtml(fmtInputRate(m.daily_wage_mean))}}"/>
            </td>
            <td class="num"><span class="ltr-num">${{fmt(Number(m.count) * Number(m.daily_wage_mean))}}</span></td>
            <td class="num">-</td>
            <td class="num">-</td>
          </tr>
        `).join('');

        const outUnitNote = isAr
          ? `${{fmtUnit(bu.output_unit, 'ar')}} لكل يوم`
          : `${{fmtUnit(bu.output_unit, 'en')}}/day`;

        const shHtml = bu.site_hours ? `
          <div class="sub-note" style="margin-top:5px;display:flex;flex-wrap:wrap;align-items:center;gap:6px;">
            <span>${{escHtml(t.netHrsLbl)}} <bdi dir="ltr">${{fmtFlex(bu.site_hours.paid_shift_hours)}}</bdi>:</span>
            <input class="num-in sm" type="number" step="any" min="0.5" max="${{escHtml(String(bu.site_hours.paid_shift_hours || 24))}}" data-edit="crew-net-hrs" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.site_hours.net_productive_hours))}}"/>
            ${{bu.site_hours.loss_reason ? `<span>(${{escHtml(isAr ? sanitizeRtlText(bu.site_hours.loss_reason) : bu.site_hours.loss_reason)}})</span>` : ''}}
          </div>
        ` : '';

        return memberHtml + `
          <tr class="crew-subrow">
            <td colspan="4">
              <div>${{escHtml(dispName)}}</div>
              ${{shHtml}}
            </td>
            <td class="num"><bdi dir="ltr">${{fmt(c.unit_cost_native)}}</bdi> ${{escHtml(fmtCurrency(c.currency, uiLang))}}</td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0.01" data-edit="crew-out" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.daily_output))}}"/>
                <span class="sub-note">${{escHtml(outUnitNote)}}</span>
              </div>
            </td>
            <td class="num"><strong class="ltr-num">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}

      return `
        <tr>
          <td><strong>${{escHtml(dispName)}}</strong></td>
          <td class="num">${{formatRangeBadge(ps.low_native_effective, ps.high_native_effective, c.currency, t)}}</td>
          <td class="num"><bdi dir="ltr">${{fmtFlex(hasConv ? (c.eng_raw_quantity_input || c.raw_quantity_input) : c.raw_quantity_input)}}</bdi> ${{escHtml(fmtUnit(c.unit, uiLang))}}</td>
          <td class="num">
            <input class="num-in" type="number" step="any" min="0" data-edit="unit-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(c.unit_cost_native))}}"/>
          </td>
          <td class="num">-</td>
          <td class="num">-</td>
          <td class="num"><strong class="ltr-num">${{fmt(dispCost)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <div class="card-table">
        <div class="table-title">
          <span>${{escHtml(t.tblCrew)}}</span>
          <span class="section-sub">${{escHtml(workRateDisp)}}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colRole)}}</th>
                <th class="num">${{escHtml(t.colRange)}}</th>
                <th class="num">${{escHtml(t.colCount)}}</th>
                <th class="num">${{escHtml(t.colWage)}} (${{escHtml(curDisp)}})</th>
                <th class="num">${{escHtml(t.colDailyCost)}}</th>
                <th class="num">${{escHtml(t.colOutput)}}</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </div>
    `;
  }}

  if (burdenRows.length > 0) {{
    const rows = burdenRows.map(({{ sIdx, c, cIdx, bu }}) => {{
      const dispCost = hasConv ? c.costWork : c.cost;
      const dispName = isAr ? sanitizeRtlText(c.name) : c.name;
      if (bu && bu.type === 'worker_allowance') {{
        const pUnitLbl = fmtUnit(bu.period_unit || c.unit, uiLang);
        return `
          <tr>
            <td>
              <strong>${{escHtml(dispName)}}</strong>
              <span class="sub-note"><bdi dir="ltr">${{fmtFlex(bu.paid_man_days)}}</bdi> ${{escHtml(fmtUnit('person-day', uiLang))}} (${{escHtml(pUnitLbl)}})</span>
            </td>
            <td class="num">${{formatRangeBadge(bu.period_cost_low, bu.period_cost_high, c.currency, t)}}</td>
            <td class="num">
              <div style="display:inline-flex;gap:6px;align-items:flex-start;">
                <div class="in-stack">
                  <input class="num-in sm" type="number" step="any" min="0.01" data-edit="allow-workers" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.workers_shared))}}"/>
                  <span class="sub-note">${{escHtml(t.workersLbl)}}</span>
                </div>
                <div class="in-stack">
                  <input class="num-in sm" type="number" step="any" min="0.01" data-edit="allow-days" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.days_per_period))}}"/>
                  <span class="sub-note">${{escHtml(t.daysLbl)}}</span>
                </div>
              </div>
            </td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0" data-edit="allow-extra" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.extra_period_cost || 0))}}"/>
                <span class="sub-note">${{escHtml(curDisp)}}</span>
              </div>
            </td>
            <td class="num">
              <input class="num-in" type="number" step="any" min="0" data-edit="allow-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.period_cost_mean))}}"/>
            </td>
            <td class="num"><strong class="ltr-num">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}
      const outUnitNote = isAr
        ? `${{fmtUnit(bu.output_unit, 'ar')}} لكل يوم`
        : `${{fmtUnit(bu.output_unit, 'en')}}/day`;
      return `
        <tr>
          <td>
            <strong>${{escHtml(dispName)}}</strong>
            <span class="sub-note"><bdi dir="ltr">${{fmtFlex(bu.daily_output)}}</bdi> ${{escHtml(outUnitNote)}} (<bdi dir="ltr">x${{fmtFlex(bu.overtime_multiplier)}}</bdi>)</span>
          </td>
          <td class="num">${{formatRangeBadge(bu.crew_daily_wage_low, bu.crew_daily_wage_high, c.currency, t)}}</td>
          <td class="num">
            <div style="display:inline-flex;gap:6px;align-items:flex-start;">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0" max="1" data-edit="ot-occ" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.occurrence_share != null ? bu.occurrence_share : 1))}}"/>
                <span class="sub-note">${{escHtml(t.occLbl)}}</span>
              </div>
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0" data-edit="ot-hrs" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.overtime_hours))}}"/>
                <span class="sub-note">${{escHtml(t.otHrsLbl)}}</span>
              </div>
            </div>
          </td>
          <td class="num">
            <div class="in-stack">
              <input class="num-in sm" type="number" step="any" min="0" data-edit="ot-meal" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.evening_meal_per_worker || 0))}}"/>
              <span class="sub-note">${{escHtml(t.mealLbl)}} (<bdi dir="ltr">${{fmtFlex(bu.crew_headcount || 0)}}</bdi>)</span>
            </div>
          </td>
          <td class="num">
            <input class="num-in" type="number" step="any" min="0" data-edit="ot-wage" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.crew_daily_wage_mean))}}"/>
          </td>
          <td class="num"><strong class="ltr-num">${{fmt(dispCost)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <div class="card-table">
        <div class="table-title">
          <span>${{escHtml(t.tblBurden)}}</span>
          <span class="section-sub">${{escHtml(workRateDisp)}}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colItem)}}</th>
                <th class="num">${{escHtml(t.colRange)}}</th>
                <th class="num">${{escHtml(t.colFactor)}}</th>
                <th class="num">${{escHtml(t.colExtras)}}</th>
                <th class="num">${{escHtml(t.colRate)}} (${{escHtml(curDisp)}})</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </div>
    `;
  }}

  if (equipRows.length > 0) {{
    const rows = equipRows.map(({{ sIdx, c, cIdx, bu, ps }}) => {{
      const dispCost = hasConv ? c.costWork : c.cost;
      const dispName = isAr ? sanitizeRtlText(c.name) : c.name;
      if (bu && bu.type === 'freight_trip') {{
        const pUnitLbl = fmtUnit(bu.payload_unit || c.unit, uiLang);
        return `
          <tr>
            <td>
              <strong>${{escHtml(dispName)}}</strong>
              <span class="sub-note"><bdi dir="ltr">${{fmtFlex(bu.material_qty_per_output)}}</bdi> ${{escHtml(pUnitLbl)}}</span>
            </td>
            <td>
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0" data-edit="freight-unload" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.unloading_cost_per_trip || 0))}}"/>
                <span class="sub-note">${{escHtml(t.unloadLbl)}} (${{escHtml(curDisp)}})</span>
              </div>
            </td>
            <td class="num">${{formatRangeBadge(bu.trip_cost_low, bu.trip_cost_high, c.currency, t)}}</td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0.01" data-edit="freight-cap" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.payload_capacity))}}"/>
                <span class="sub-note">${{escHtml(t.payloadLbl)}} (${{escHtml(pUnitLbl)}})</span>
              </div>
            </td>
            <td class="num">
              <input class="num-in" type="number" step="any" min="0" data-edit="freight-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.trip_cost_mean))}}"/>
            </td>
            <td class="num"><strong class="ltr-num">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}
      if (bu && bu.type === 'reuses') {{
        return `
          <tr>
            <td><strong>${{escHtml(dispName)}}</strong></td>
            <td><bdi dir="ltr">${{fmtFlex(bu.material_qty_per_use)}}</bdi> ${{escHtml(fmtUnit(c.unit, uiLang))}}</td>
            <td class="num">${{formatRangeBadge(ps.low_native_effective, ps.high_native_effective, c.currency, t)}}</td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0.1" data-edit="reuses-cnt" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.reuses_count))}}"/>
                <span class="sub-note">${{escHtml(t.reusesLbl)}}</span>
              </div>
            </td>
            <td class="num">
              <input class="num-in" type="number" step="any" min="0" data-edit="unit-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(c.unit_cost_native))}}"/>
            </td>
            <td class="num"><strong class="ltr-num">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}
      if (bu && bu.type === 'equipment_productivity') {{
        const outUnitNote = isAr
          ? `${{fmtUnit(bu.output_unit, 'ar')}} لكل يوم`
          : `${{fmtUnit(bu.output_unit, 'en')}}/day`;
        return `
          <tr>
            <td><strong>${{escHtml(dispName)}}</strong></td>
            <td><span class="ltr-num">${{fmtFlex(bu.equipment_count)}}x</span></td>
            <td class="num">${{formatRangeBadge(bu.daily_rental_low, bu.daily_rental_high, c.currency, t)}}</td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0.01" data-edit="equip-out" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.daily_output))}}"/>
                <span class="sub-note">${{escHtml(outUnitNote)}}</span>
              </div>
            </td>
            <td class="num">
              <input class="num-in" type="number" step="any" min="0" data-edit="equip-rent" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.daily_rental_mean))}}"/>
            </td>
            <td class="num"><strong class="ltr-num">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}

      const basisQty = fmtFlex(hasConv ? (c.eng_raw_quantity_input || c.raw_quantity_input) : c.raw_quantity_input);
      const uDisp = fmtUnit(c.unit, uiLang);
      const basisHtml = c.cost_basis === 'lump_sum_amortized'
        ? `<bdi dir="ltr">${{escHtml(String(fmtFlex(c.raw_quantity_input)))}}</bdi> ${{escHtml(uDisp)}} (${{escHtml(t.lotLbl)}})`
        : `<bdi dir="ltr">${{escHtml(String(basisQty))}}</bdi> ${{escHtml(uDisp)}}`;
      return `
        <tr>
          <td><strong>${{escHtml(dispName)}}</strong></td>
          <td>${{basisHtml}}</td>
          <td class="num">${{formatRangeBadge(ps.low_native_effective, ps.high_native_effective, c.currency, t)}}</td>
          <td class="num"><span class="ltr-num">${{fmtFlex(c.loss_multiplier)}}x</span></td>
          <td class="num">
            <input class="num-in" type="number" step="any" min="0" data-edit="unit-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(c.unit_cost_native))}}"/>
          </td>
          <td class="num"><strong class="ltr-num">${{fmt(dispCost)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <div class="card-table">
        <div class="table-title">
          <span>${{escHtml(t.tblEquip)}}</span>
          <span class="section-sub">${{escHtml(workRateDisp)}}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colItem)}}</th>
                <th>${{escHtml(t.colBasis)}}</th>
                <th class="num">${{escHtml(t.colRange)}}</th>
                <th class="num">${{escHtml(t.colFactor)}}</th>
                <th class="num">${{escHtml(t.colRate)}} (${{escHtml(curDisp)}})</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </div>
    `;
  }}

  if (levyRows.length > 0) {{
    const rows = levyRows.map((item) => {{
      if (item.kind === 'adder') {{
        const a = item.a;
        const dispName = isAr ? sanitizeRtlText(a.name) : a.name;
        const dispAmt = hasConv ? a.amtWork : a.amt;
        const pctVal = Number((Number(a.pct || 0) * 100).toFixed(4));
        return `
          <tr>
            <td><strong>${{escHtml(dispName)}}</strong></td>
            <td>${{escHtml(isAr ? sanitizeRtlText(item.st.name) : item.st.name)}}</td>
            <td class="num">
              <input class="num-in sm" type="number" step="any" min="0" max="100" data-edit="adder-pct" data-s="${{item.sIdx}}" data-a="${{item.aIdx}}" value="${{escHtml(String(pctVal))}}"/>
            </td>
            <td class="num"><strong class="ltr-num">${{fmt(dispAmt)}}</strong></td>
          </tr>
        `;
      }}
      const m = item.m;
      const mTitle = isAr
        ? `هامش مرحلة: ${{sanitizeRtlText(item.st.actor)}}`
        : (m.label || `Markup: ${{item.st.actor}}`);
      const dispAmt = hasConv ? item.st.marginAmtWork : item.st.marginAmt;
      const pctVal = Number((Number(m.pct || 0) * 100).toFixed(4));
      return `
        <tr>
          <td><strong>${{escHtml(mTitle)}}</strong></td>
          <td>${{escHtml(isAr ? sanitizeRtlText(item.st.name) : item.st.name)}}</td>
          <td class="num">
            <input class="num-in sm" type="number" step="any" min="0" max="95" data-edit="margin-pct" data-s="${{item.sIdx}}" value="${{escHtml(String(pctVal))}}"/>
          </td>
          <td class="num"><strong class="ltr-num">${{fmt(dispAmt)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <div class="card-table">
        <div class="table-title">
          <span>${{escHtml(t.tblLevies)}}</span>
          <span class="section-sub">${{escHtml(workRateDisp)}}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colItem)}}</th>
                <th>${{escHtml(t.colBasis)}}</th>
                <th class="num">${{escHtml(t.colPct)}}</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </div>
    `;
  }}

  document.getElementById('tables-container').innerHTML = tablesHtml;

  // Step-by-Step Live Equations (RTL right-to-left flow in Arabic, LTR left-to-right flow in English)
  const usePillarHdrs = res.livePillars && res.livePillars.length > 0;
  let lastPillar = -1;
  let shownConvHdr = false;
  document.getElementById('steps-container').innerHTML = res.liveSteps.map((stp) => {{
    let hdrHtml = '';
    if (usePillarHdrs) {{
      if (stp.pillar > 0 && PILLAR_DEFS[stp.pillar] && stp.pillar !== lastPillar) {{
        lastPillar = stp.pillar;
        hdrHtml = `<div class="pillar-step-hdr">${{escHtml(isAr ? PILLAR_DEFS[stp.pillar].ar : PILLAR_DEFS[stp.pillar].en)}}</div>`;
      }} else if (stp.isFinalConv && !shownConvHdr) {{
        shownConvHdr = true;
        hdrHtml = `<div class="pillar-step-hdr">${{escHtml(t.convStepHdr)}}</div>`;
      }}
    }}
    return hdrHtml + `
      <div class="step-card${{stp.isTotal ? ' total-step' : ''}}${{stp.isSubtotal ? ' subtotal-step' : ''}}">
        <div class="step-head">
          <span class="step-idx">${{escHtml(String(stp.step))}}</span>
          <div class="step-meta">
            <div class="step-title">${{escHtml(isAr ? stp.titleAr : stp.titleEn)}}</div>
            <div class="step-basis">${{escHtml(isAr ? stp.basisAr : stp.basisEn)}}</div>
          </div>
        </div>
        <div class="step-eq-wrap">
          <code class="step-formula" dir="${{isAr ? 'rtl' : 'ltr'}}">${{escHtml(isAr ? wrapRtlMath(stp.formula) : stp.formula)}}</code>
          <span class="step-unit">${{escHtml(isAr ? stp.unitAr : stp.unitEn)}}</span>
        </div>
      </div>
    `;
  }}).join('');

  // Secondary Drawers
  let drawersHtml = '';
  const vg = state.verification_gate || {{}};
  const mr = state.market_reconciliation;
  if ((vg.checks && vg.checks.length > 0) || mr) {{
    let mktLine = '';
    if (mr) {{
      const mLow = Number(mr.market_low);
      const mHigh = Number(mr.market_high);
      const inEnv = res.runningNet >= mLow && res.runningNet <= mHigh;
      const mktRangeValHtml = isAr
        ? `من ${{fmt(mLow)}} إلى ${{fmt(mHigh)}} ${{escHtml(boqRateDisp)}}`
        : `<bdi dir="ltr">${{fmt(mLow)}} - ${{fmt(mHigh)}}</bdi> ${{escHtml(boqRateDisp)}}`;
      mktLine = `
        <div style="margin-bottom:12px;padding:10px 12px;border-radius:8px;background:var(--surface-alt);display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;">
          <span><strong>${{escHtml(t.mktRange)}}:</strong> ${{mktRangeValHtml}}</span>
          <span class="status-dot ${{inEnv ? 'ok' : 'warn'}}">${{inEnv ? escHtml(t.pass) : escHtml(t.review)}} (<bdi dir="ltr">${{fmt(res.runningNet)}}</bdi> ${{escHtml(boqRateDisp)}})</span>
        </div>
      `;
    }}
    const chkRows = (vg.checks || []).map((ch) => `
      <tr>
        <td>${{escHtml(isAr ? ch.label_ar : ch.label_en)}}</td>
        <td><span class="status-dot ${{ch.passed ? 'ok' : 'warn'}}">${{ch.passed ? escHtml(t.pass) : escHtml(t.review)}}</span></td>
        <td>${{escHtml(isAr ? ch.detail_ar : ch.detail_en)}}</td>
      </tr>
    `).join('');
    drawersHtml += `
      <details class="drawer">
        <summary><span>${{escHtml(t.drwAudit)}}</span></summary>
        <div class="drawer-body">
          ${{mktLine}}
          ${{chkRows ? `<div class="table-wrap"><table><tbody>${{chkRows}}</tbody></table></div>` : ''}}
        </div>
      </details>
    `;
  }}

  const sens = state.sensitivity || [];
  if (sens.length > 0) {{
    const sRows = sens.map((d) => `
      <tr>
        <td>${{escHtml(isAr ? sanitizeRtlText(d.driver) : d.driver)}}</td>
        <td class="num"><span class="ltr-num">${{d.delta_minus_10_pct >= 0 ? '+' : ''}}${{fmt(d.delta_minus_10_pct)}}</span></td>
        <td class="num"><span class="ltr-num">${{d.delta_plus_10_pct >= 0 ? '+' : ''}}${{fmt(d.delta_plus_10_pct)}}</span></td>
        <td class="num"><span class="ltr-num">${{d.delta_plus_20_pct >= 0 ? '+' : ''}}${{fmt(d.delta_plus_20_pct)}}</span></td>
      </tr>
    `).join('');
    drawersHtml += `
      <details class="drawer">
        <summary><span>${{escHtml(t.drwSens)}}</span></summary>
        <div class="drawer-body">
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>${{escHtml(t.driver)}}</th>
                  <th class="num"><bdi dir="ltr">-10%</bdi> (${{escHtml(curDisp)}})</th>
                  <th class="num"><bdi dir="ltr">+10%</bdi> (${{escHtml(curDisp)}})</th>
                  <th class="num"><bdi dir="ltr">+20%</bdi> (${{escHtml(curDisp)}})</th>
                </tr>
              </thead>
              <tbody>${{sRows}}</tbody>
            </table>
          </div>
        </div>
      </details>
    `;
  }}

  const srcs = state.sources_ledger || [];
  if (srcs.length > 0) {{
    const srcRows = srcs.map((s) => {{
      const rawU = String(s.source_url || '');
      const urlCell = rawU.startsWith('https://')
        ? `<a class="src-link" dir="ltr" href="${{escHtml(rawU)}}" target="_blank" rel="noopener noreferrer">${{escHtml(rawU)}}</a>`
        : escHtml(rawU || '-');
      return `
        <tr>
          <td>${{escHtml(isAr ? sanitizeRtlText(s.item) : s.item)}}</td>
          <td><span class="ltr-num">${{escHtml(s.confidence)}}</span></td>
          <td class="num"><span class="ltr-num">${{escHtml(s.as_of || '-')}}</span></td>
          <td>${{urlCell}}</td>
        </tr>
      `;
    }}).join('');
    drawersHtml += `
      <details class="drawer">
        <summary><span>${{escHtml(t.drwSrc)}}</span></summary>
        <div class="drawer-body">
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>${{escHtml(t.srcItem)}}</th>
                  <th>${{escHtml(t.srcConf)}}</th>
                  <th class="num">${{escHtml(t.srcDate)}}</th>
                  <th>${{escHtml(t.srcUrl)}}</th>
                </tr>
              </thead>
              <tbody>${{srcRows}}</tbody>
            </table>
          </div>
        </div>
      </details>
    `;
  }}
  document.getElementById('drawers-container').innerHTML = drawersHtml;

  // Bind dynamic input listeners
  const qtyEl = document.getElementById('inp-boq-qty');
  if (qtyEl) {{
    qtyEl.addEventListener('change', (e) => {{
      const v = parseFloat(e.target.value);
      if (Number.isFinite(v) && v > 0) {{
        state.project._live_qty = v;
        renderAll();
      }} else {{
        renderAll();
      }}
    }});
  }}

  document.querySelectorAll('input[data-edit]').forEach((inp) => {{
    inp.addEventListener('change', (e) => {{
      const kind = e.target.getAttribute('data-edit');
      const sIdx = Number(e.target.getAttribute('data-s'));
      const cIdx = Number(e.target.getAttribute('data-c'));
      const mIdx = Number(e.target.getAttribute('data-m'));
      const aIdx = Number(e.target.getAttribute('data-a'));
      const val = parseFloat(e.target.value);
      if (!Number.isFinite(val) || val < 0) {{
        renderAll();
        return;
      }}
      if (kind === 'inhouse-ins-pct') {{
        if (val <= 100 && state.project) {{
          state.project.direct_labor_social_insurance_pct = val / 100;
        }}
        renderAll();
        return;
      }}
      if (kind === 'adder-pct') {{
        if (val <= 100 && state.stages[sIdx] && state.stages[sIdx].percentage_adders[aIdx]) {{
          state.stages[sIdx].percentage_adders[aIdx].pct = val / 100;
        }}
        renderAll();
        return;
      }}
      if (kind === 'margin-pct') {{
        if (val < 100 && state.stages[sIdx] && state.stages[sIdx].margin) {{
          state.stages[sIdx].margin.pct = val / 100;
        }}
        renderAll();
        return;
      }}
      const comp = state.stages[sIdx].components[cIdx];
      if (kind === 'unit-cost') {{
        comp.unit_cost_native = val;
      }} else if (kind === 'mat-qty') {{
        comp._qty_edited = true;
        comp._work_qty = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'crew-cnt' && comp.buildup && val > 0) {{
        comp.buildup.crew[mIdx].count = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'crew-wage' && comp.buildup) {{
        comp.buildup.crew[mIdx].daily_wage_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'crew-out' && comp.buildup && val > 0) {{
        comp.buildup.daily_output = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'crew-net-hrs' && comp.buildup && comp.buildup.site_hours && val > 0) {{
        comp.buildup.site_hours.net_productive_hours = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'allow-cost' && comp.buildup) {{
        comp.buildup.period_cost_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'allow-extra' && comp.buildup) {{
        comp.buildup.extra_period_cost = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'allow-workers' && comp.buildup && val > 0) {{
        comp.buildup.workers_shared = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'allow-days' && comp.buildup && val > 0) {{
        comp.buildup.days_per_period = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'ot-occ' && comp.buildup && val <= 1) {{
        comp.buildup.occurrence_share = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'ot-hrs' && comp.buildup) {{
        comp.buildup.overtime_hours = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'ot-meal' && comp.buildup) {{
        comp.buildup.evening_meal_per_worker = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'ot-wage' && comp.buildup) {{
        comp.buildup.crew_daily_wage_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'freight-cap' && comp.buildup && val > 0) {{
        comp.buildup.payload_capacity = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'freight-unload' && comp.buildup) {{
        comp.buildup.unloading_cost_per_trip = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'freight-cost' && comp.buildup) {{
        comp.buildup.trip_cost_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'reuses-cnt' && comp.buildup && val > 0) {{
        comp.buildup.reuses_count = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'equip-out' && comp.buildup && val > 0) {{
        comp.buildup.daily_output = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'equip-rent' && comp.buildup) {{
        comp.buildup.daily_rental_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }}
      renderAll();
    }});
  }});
}}

if (typeof document !== 'undefined') {{
  document.querySelectorAll('[data-theme-btn]').forEach((btn) => {{
    btn.addEventListener('click', () => applyTheme(btn.getAttribute('data-theme-btn')));
  }});
  if (window.matchMedia) {{
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    if (mq.addEventListener) {{
      mq.addEventListener('change', () => {{ if (themePref === 'system') applyTheme('system'); }});
    }}
  }}
  document.querySelectorAll('[data-lang-btn]').forEach((btn) => {{
    btn.addEventListener('click', () => {{
      uiLang = btn.getAttribute('data-lang-btn');
      renderAll();
    }});
  }});
  document.querySelectorAll('[data-site-preset]').forEach((btn) => {{
    btn.addEventListener('click', () => {{
      applySitePreset(btn.getAttribute('data-site-preset'));
      renderAll();
    }});
  }});
  document.querySelectorAll('[data-range-btn]').forEach((btn) => {{
    btn.addEventListener('click', () => {{
      applyRangeScenario(btn.getAttribute('data-range-btn'));
      renderAll();
    }});
  }});
  document.getElementById('btn-reset').addEventListener('click', () => {{
    state = JSON.parse(JSON.stringify(BASE_DATA));
    rangeMode = 'mean';
    sitePreset = 'remote';
    renderAll();
  }});
  document.getElementById('btn-print').addEventListener('click', () => window.print());

  applyTheme('system');
  renderAll();
}}
</script>
</body>
</html>
"""

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
