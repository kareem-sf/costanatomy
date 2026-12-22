# Changelog

All notable changes to **CostAnatomy** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.0.1] - 2026-12-22

### Added
- Zero-dependency Pure Python 3 Standard Library deterministic Cost-Graph engine (`costanatomy/engine.py`) using `decimal.Decimal` and hardened FX reference connector (`costanatomy/connectors.py`, `costanatomy fx`).
- Direct-Cost-to-Asker calculation model (includes upstream supply-chain actor margins where not already embedded in published lists; strictly excludes the Asker's own OH&P and isolates recoverable VAT).
- Stoichiometric `conversion_multiplier`, `commercial_discount_pct`, `includes_tax_pct`, `tax_recoverable`, `delivery_basis`, `source_tier`, stage-level `loss_rate` inheritance, topological dominator DAG validation for `cumulative_cost`, and bidirectional Tax-Regime Creditability Symmetry enforcement.
- AACE International RP 31R-03 & RP 110R-20 Dual-Oracle market triangulation (`optional_market_reference_range`), `ratio_to_driver` diagnostics, and 20+ universal Cold-Eye physical, commercial, and statutory tax self-audit checks.
- Compounding vs. additive waste/loss math, Margin vs. Markup separation, lump-sum amortization with live `1/Q` quantity scaling, cycle detection, Tornado sensitivity (`-10%`, `+10%`, `+20%`), and automated AACE 56R-08 confidence classification.
- Pure-stdlib native OOXML `.xlsx` exporter (`costanatomy/export_xlsx.py`) and offline interactive Basic Black & White `.html` exporter (`costanatomy/export_html.py`) with `0.00`-penny Triple-Surface Execution Parity (`Python Decimal == LibreOffice Calc == Node.js V8`), plus sanitized Markdown chat exporter (`costanatomy/export_chat.py`).
- Self-contained offline Agent Skill archive builder (`scripts/build_skill_zip.py` -> `dist/costanatomy-skill.zip`) for air-gapped ChatGPT, Claude, and Gemini sandboxes alongside multi-agent instructions (`SKILL.md`, `skills/costanatomy/SKILL.md`, `llms.txt`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.claude-plugin/plugin.json`, `gemini-extension.json`).
- Multi-market deterministic & live cost-engineering evaluation suite (`benchmarks/` — 36 BOQ tasks and reference Cost Graphs across 12 countries, declarative `snapshot` & `live` rubric grader with adversarial trap kill-tests, multi-market metamorphic volatility checks, `0.00`-penny Triple-Surface Execution Parity verification, behavioral protocol checks, and 2,000-component scaling benchmarks).
- Light/dark vector Exploded Cross-Section brand assets (`assets/`), bilingual documentation (`README.md`, `README.ar.md`), zero-warning end-to-end examples (`examples/`), multi-OS Python 3.10–3.13 CI & release workflows (`.github/workflows/ci.yml`, `.github/workflows/release.yml`), PEP 639 packaging (`pyproject.toml`, `MANIFEST.in`), unit test suite (`tests/`), and verbatim PolyForm Noncommercial 1.0.0 + Commercial dual-licensing (`LICENSE`, `COMMERCIAL-LICENSE.md`, `NOTICE`, `TRADEMARKS.md`, `CLA.md`).
