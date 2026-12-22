# Changelog

All notable changes to **CostAnatomy** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.0.1] - 2026-12-22

### Added
- Zero-dependency Pure Python 3 Standard Library deterministic Cost-Graph engine (`costanatomy/engine.py`) using `decimal.Decimal`.
- Direct-Cost-to-Asker calculation model (includes upstream supply-chain actor margins where not already embedded in published lists; strictly excludes the Asker's own OH&P and isolates recoverable VAT).
- Stoichiometric `conversion_multiplier`, `commercial_discount_pct`, `includes_tax_pct`, `tax_recoverable`, `delivery_basis`, `source_tier`, stage-level `loss_rate` inheritance, and hard Tax-Regime Creditability Symmetry enforcement.
- AACE International RP 31R-03 & RP 110R-20 Dual-Oracle market triangulation (`optional_market_reference_range`), `ratio_to_driver` diagnostics, and 20+ universal Cold-Eye physical, commercial, and statutory tax self-audit checks.
- Compounding vs. additive waste/loss math, Margin vs. Markup separation, lump-sum amortization, cycle detection, Tornado sensitivity (`-10%`, `+10%`, `+20%`), and automated AACE 56R-08 confidence classification.
- Pure-stdlib native OOXML `.xlsx` exporter (`costanatomy/export_xlsx.py`) and offline interactive Basic Black & White `.html` exporter (`costanatomy/export_html.py`) with `0.00`-penny Triple-Surface Execution Parity (`Python Decimal == LibreOffice Calc == Node.js V8`), plus Markdown chat exporter (`costanatomy/export_chat.py`).
- Prompt-first AI Agent protocol (`SKILL.md`, `skills/costanatomy/SKILL.md`, `llms.txt`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) enforcing Smart Adaptive intake, Mandatory Approval Gate, 7 Universal First-Principles Guardrails, `Step 2.5` Mandatory Cold-Eye Self-Audit Loop, and Hard Math Lock.
- Comprehensive `benchmarks/` evaluation suite (`EgyptHardBench-v2` 10 real Egyptian BOQ items + 8 global EPC archetypes, 14 adversarial trap kill-tests, `MR-1..MR-6` metamorphic volatility suites, `tau-bench` `pass^k`, and reproducible Blind Live Agent Evaluation achieving `10/10` (`100%`) strict zero-penalty pass and `99.67/100` mean score in Round 8).
- Light/dark vector Exploded Cross-Section brand assets (`assets/`), bilingual documentation (`README.md`, `README.ar.md`), end-to-end examples (`examples/`), CI workflow (`.github/workflows/ci.yml`), unit test suite (`tests/`), and dual-licensing files (`LICENSE`, `COMMERCIAL-LICENSE.md`, `CLA.md`).
