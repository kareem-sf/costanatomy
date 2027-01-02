# Changelog

All notable changes to CostAnatomy are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.0.1] - 2026-12-31

### Added

- Dual-mode root `AGENTS.md` (separating BOQ cost-dissection skill execution from repository development) and scoped `AGENTS.md` files for `costanatomy/`, `benchmarks/`, and `tests/`.
- Bounded QS Mind price search (`/data/prices/search.json`, required `query`, `limit` 1..15, `--type`/`--item-type` normalizing `labor` to `labour`, `ksa` alias), optional local `COSTANATOMY_QSMIND_API_KEY` (`X-API-Key` with auth-scoped local disk cache), 1-hour half-open circuit breaker exclusively on `403 {"error":"public_preview_ended"}` with silent web fallback, and Egyptian construction unit synonym normalization across `price_stats_by_unit` and exporters.
- Live bilingual showcase page and interactive demos hosted at `https://kareemsafwat.com/costanatomy` (`v0.0.1` skill ZIP + SHA256 and two live demos).
- Python 3.14 support and CI matrix coverage (`3.10`-`3.14` Ubuntu + `3.12` Windows).
- Unit tests locking HTML-injected lookup tables, bounded QS Mind search, `X-API-Key` isolation, 1-hour half-open circuit breaker, unit normalization, and overtime exclusion from permanent-labor social insurance.
- Deterministic Cost Graph engine (`costanatomy/engine.py`, `costanatomy/_buildup.py`) built on Python 3.10+ standard library only (`dependencies = []`) using `decimal.Decimal`.
- Direct-Cost-to-Asker waterfall model covering upstream actor margins while excluding the asker's own overhead and profit and isolating recoverable VAT.
- 6-Pillar "Every-Pound" First-Principles Rate Build-Up (`enforce_six_pillars`, `pillar: 1..6`):
  - Pillar 1: Core materials, `freight_trip` haulage (`trip_cost / payload_capacity`), site unloading/handling, and itemized physical `loss_breakdown`.
  - Pillar 2: Explicit trade fixings, fasteners, and joint accessories.
  - Pillar 3: `equipment_productivity` execution plant, shuttering `reuses`, curing water, lab QC testing, gear mobilization, and explicit zeroable commercial batch-plant / factory fixed overhead for L3 reconciliation.
  - Pillar 4: `crew_productivity` with `site_hours` productive efficiency factor (`paid_shift_hours / net_productive_hours`) and `worker_allowance` burden (shared housing + utilities, daily crew shuttle, meals/water, PPE/hand tools).
  - Pillar 5: `overtime_shift` off-hours continuation, night lighting, direct foreman supervision, and surveying.
  - Pillar 6: Statutory levies (excluding withholding-tax advances), retention/progress-billing financing, subcontractor margin, and isolated recoverable output VAT.
- Market Price Survey Range & Arithmetic Mean pricing (`market_quotes` with automatic min/max range recording and exact arithmetic mean pricing) plus bounded single-pass Verification Gate (`verification_gate`).
- Side-by-side Execution Method Comparison (Labor-Only Subcontractor vs. In-House Direct Labor) driven by live-surveyed `project.direct_labor_social_insurance_pct` applied to permanent base crew wages only (excluding `worker_allowance` and incidental `overtime_shift`), rendered across Chat (Section 4), Excel (Sheet 1 Table E with editable blue `%` cell and live formulas), and the Interactive Web Page.
- Economies-of-Scale Quantity Breakpoints (`25%`, `100%`, `250%` of BOQ quantity) calculated deterministically by the engine and rendered with live `1/Q` formulas in Excel Sheet 3 and live interactive recalculation in the Web Page.
- Interactive Web Page (`costanatomy/export_html.py`) redesigned to the Stitch v7 editorial layout with the Approved #02 Folded C-A Monogram brand identity (`#11100E` Warm Charcoal, `#181614` Elevated Surface, `#FAF8F5` Warm Paper, `#D97757` Burnt Copper, `#C45C3A` Deep Terracotta, `#10B981` Self-Perform Emerald), System/Light/Dark modes, morphing floating glass topbar, interactive Dissection Stage (2D Architectural Cross-Section, Concentric Cost Ring, and 3D Shaded Isometric Cutaway), live Peel Subcon Margin toggle, anchored 25%/100%/250% Economies-of-Scale breakpoints, BigInt `-10% / +10% / +20%` Material Price Sensitivity strip, 3 one-click Site-Type Presets (Remote Site / In-City / Urban Site), automatic Arabic/Mixed RTL and English LTR layouts with flush sliding pills and Bidi-proof right-to-left math isolation (`wrap_rtl_math`), print/PDF mode, live editing, and `0.00`-penny parity with Python `Decimal` and Excel.
- Pure-stdlib native ECMA-376 OOXML 3-sheet QS Rate Build-Up Excel workbook exporter (`costanatomy/export_xlsx.py`) styled to Approved #02 Executive Boardroom tokens, embedding a native OOXML Horizontal BarChart (`xl/charts/chart1.xml`), live formulas, cached values, dynamic row-height auto-sizing, repeating `_xlnm.Print_Titles`, financial color coding, Arabic RTL / English LTR sheet views, formula-injection hardening, strict XSD element ordering (`<bookViews>` -> `<sheets>` -> `<calcPr>`, `<dimension>`, and frozen-pane `<selection>`), and a `veryHidden` `_CostAnatomy_Audit` provenance sheet.
- Unified CostAnatomy and Kareem Safwat copyright, attribution, and provenance metadata (`costanatomy/_attribution.py`) across engine JSON, Excel workbooks, offline interactive HTML reports, and Chat Markdown.
- Sanitized Bidi-proof step-by-step Markdown chat exporter (`costanatomy/export_chat.py`).
- Four full 6-pillar reference examples in `examples/` (`curtain_wall_egypt.json`, `plain_concrete_abouzabal_egypt.json`, `plain_concrete_nac_egypt.json`, `sah_5209_single_8m_egypt.json`) with dry-rental + separate-fuel phrasing and verified deep source URLs.
- Offline Agent Skill archive builder (`scripts/build_skill_zip.py` producing `dist/costanatomy-skill.zip`) plus agent instructions (`SKILL.md`, `skills/costanatomy/SKILL.md`, `llms.txt`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.claude-plugin/plugin.json`, `gemini-extension.json`).
- Multi-market evaluation suite (`benchmarks/`) with 36 BOQ tasks and reference graphs across 12 countries, declarative `snapshot` and `live` rubric grading, 21 adversarial trap tests, volatility checks, triple-surface parity checks, and 2,000-component scaling tests.
- Approved #02 Folded C-A Monogram brand kit (`assets/brand/`, 4 root `assets/costanatomy-*.svg` lockups and marks, social previews `github_social_preview_1280x640.png` and `og-preview.png`), refreshed EN/AR Curtain Wall report previews (`assets/report_preview.png`, `assets/report_preview_ar.png`), bilingual docs (`README.md`, `README.ar.md`), CI and release workflows (`.github/workflows/`), PEP 639 packaging (`pyproject.toml`, `MANIFEST.in`), unit tests (`tests/`), and dual-licensing files (`LICENSE`, `COMMERCIAL-LICENSE.md`, `NOTICE`, `TRADEMARKS.md`, `CLA.md`).
- Public QS Mind connector 6-basis market indexing (`material_supply`, `labour_only`, `supply_and_install`, `equipment_rental`, `equipment_purchase`, `site_works`) grouped strictly by `(pricing_basis, unit)`, `qsm_trl_*` trial-key endpoint routing (`/api/v1/prices/trial`), and optional stdlib `hmac` SHA-256 `X-End-User-Token` signing.
- Optional permissive-licensed Rust accelerator workspace (`crates/costanatomy-core` + `crates/costanatomy-py` via `PyO3` / `maturin`, `#![forbid(unsafe_code)]`, `costanatomy._backend` transparent fallback and `COSTANATOMY_FORCE_PURE_PY=1` kill-switch) plus `10,050`-case Quad-Surface (`Python Decimal == Rust rust_decimal == Node.js 32-dec BigInt == LibreOffice Calc OOXML`) exhaustion stress suite (`benchmarks/run_exhaustion_stress.py`).
- Offline local `.woff2` `@font-face` hook (`--font-dir` / `COSTANATOMY_THMANYAH_FONT_DIR` with symlink confinement and `wOF2` magic-byte verification) and `Thmanyah Serif Display` Mursal (`"ss01" 1, "swsh" 1`) Arabic heading typography in `costanatomy/export_html.py`.
- Verified `v0.0.1` offline Agent Skill archive (`dist/costanatomy-skill.zip`, `203,017` bytes / `198 KB`, `15` files, deterministic build) SHA-256: `8be4e930af696d1cb1fb4d914ff6c3860b9bff7d09a0b67ea74549da3dc9ad42`.

### Fixed

- Escaped literal `%` in `--no-sensitivity` CLI help text (`costanatomy/__main__.py`) for Python 3.14 `argparse` compatibility.
- Fixed Python 3.10/3.11 f-string compatibility in `costanatomy/export_xlsx.py` and single-source lookup table injection in `costanatomy/export_html.py`.
- Removed withholding-tax differentials from Direct Cost guidance, excluded incidental `overtime_shift` from the permanent-labor social insurance base, clarified dry-rental + separate-fuel labels in concrete examples, and fixed broken 404 category URLs in `SKILL.md` (`cement-gypsum`, `site-workmanship`) and homepage source URLs in examples.
