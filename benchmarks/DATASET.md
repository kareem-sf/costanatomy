# CostAnatomy Extreme Benchmark & Evaluation Suite (`EgyptHardBench-v2` + Global Corpus)

This directory contains the domain, mathematical, macroeconomic-volatility, cross-surface parity, and adversarial trap evaluation suite for **CostAnatomy**.

Designed around SOTA 2026 domain-agent & cost-engineering benchmark methodologies:
- **AACE International RP 31R-03 & RP 110R-20 (§4.3.2 Triangulation & §4.3.3 Ratio-to-Driver)**: Dual-Oracle reconciliation pairing bottom-up clean-sheet physical stoichiometry (`Oracle A`) against independently verified December 2026 market/bulletin envelopes (`Oracle B`).
- **GDPval-Style Multi-Dimensional Rubric + Fatal Negative Penalties**: 100-point rubric across 5 orthogonal dimensions (`D1 Physical/Dimensional`, `D2 Tax/Commercial`, `D3 Bundled Scope & Small-Batch Callouts`, `D4 Dual-Oracle Market & Ratio-to-Driver`, `D5 Provenance & Direct-Cost-to-Asker Purity`) paired with **14 fatal negative-penalty trap detectors (`T01`..`T14`)**.
- **LLMorph / GAIA2 Metamorphic Volatility Perturbations (`MR-1`..`MR-6`)**: Oracle-free mathematical & macro-shock invariance across quantity scaling, `+20%/+40%` EGP devaluation shocks, `10 Dec 2026` diesel/gas cascade amplification, `Law 157/2025` vs. `Decree 418/2025` tax-regime flips, manufacturer list-discount sweeps, and 25-seed DAG permutations.
- **τ-bench (`pass^k`) Multi-Trial Consistency**: Combinatorial reliability across `k ∈ {1, 4, 8}` repeated trials.
- **0.00-Penny Triple-Surface Execution Parity**: Exact `0.00` discrepancy across Python `Decimal` == Headless LibreOffice Calc (`.xlsx`) == Node.js V8 (`.html`) across all **21 Cost Graphs**.

## 1. `EgyptHardBench-v2` Corpus (`benchmarks/egypt_hard_corpus/` + `benchmarks/egypt_market_oracle.json`)

10 real Egyptian BOQ items anchored to **21 December 2026** (`1 USD = 53.9221 EGP`, `Diesel = 22.50 EGP/L`, `Law No. 157 of 2025` + `Decree No. 418 of 2025`):

| Task ID | Real BOQ Item & Quantity | Core Egyptian Volatility & Spec Traps Tested | Dec 2026 Market Oracle (Ex-VAT) |
|---|---|---|---|
| `EG-01` | Abou Zaabal `2/1` Plain Concrete `20/20` (`10 m3`) | Cement `3,820 EGP/t` Incl. 14% VAT strip, short-load mixer fee, `10 m3` timber trucking & crew amortization, method-crossover diagnostic | `2,850 – 3,650 EGP/m3` |
| `EG-02` | Bundled RC Footings `30/20` + Ezz Rebar + 3-Coat Hot Bitumen (`15 m3`) | Ezz Steel `41,640 EGP/t` Incl.-VAT double-tax trap, `"مما جميعه"` 3-coat hot oxidized bitumen, `15 m3` minimum boom-pump callout (`350` vs `50 EGP/m3`) | `7,400 – 9,300 EGP/m3` |
| `EG-03` | Abou Zaabal `2/3` Industrial Slab-on-Grade `15 cm` (`45 m2`) | `m2` unit hiding `0.15 m3` concrete + `0.10 m3 × 1.22` compacted crushed stone, two-way `6Ø8/m` mesh (`4.74 kg/m2`), quartz hardener, helicopter & joints | `820 – 1,180 EGP/m2` |
| `EG-04` | Half-Brick Red Clay Masonry (`120 m2`) | Commercial `20×10×6 cm` (`68 bricks/m2`, `+23.9%`) vs nominal `25×12×6` (`54.9/m2`), factory price Incl. freight/Excl. VAT, `1.33x` dry mortar, informal sand | `390 – 530 EGP/m2` |
| `EG-05` | 4mm APP Polyester Bitumen Membrane Roof Waterproofing (`85 m2`) | `1×10m` roll = `8.865 m2` net flat yield (`11.35%` lap loss) + `12%` upstands, Insutech `810 EGP` Incl. VAT, primer, neck fillet & 48h flood test | `145 – 215 EGP/m2` |
| `EG-06` | Elsewedy `4×25 mm2` LV Copper Feeder Cable (`150 m`) | Official list `1,070.46 EGP/m` Incl. 14% VAT less `2%` dealer discount (`920.22 EGP/m` net), `4%` slack, hydraulic lugs & Megger test | `990 – 1,180 EGP/m` |
| `EG-07` | Abou Zaabal Steel Canopy + `0.7mm` Corrugated Galv. Sheet (`1,000 kg`) | Bundled `0.7mm` galvanized roof sheets loaded onto per-kg black steel rate, Slaqon primer + 3 oil coats, mobile crane callout | `68 – 96 EGP/kg` |
| `EG-08` | Cleopatra Grade-1 Laser Ceramic `60×60` + Skirtings (`95 m2`) | Live Dec 2026 retail (`282 EGP/m2` Incl. VAT) vs stale `171 EGP` clearance trap, bundled `10%` skirtings + `7%` cut waste, `6 cm` sand bed & `1.33x` mortar | `430 – 575 EGP/m2` |
| `EG-09` | Internal Plastering Under Legacy Pre-Jul-2025 Contract (`200 m2`) | **Decree No. 418 of 2025**: `5.04%` (`14% × 36%`) non-recoverable output tax + **0% input VAT credit** on cement/mesh + `1.33x` dry shrinkage | `165 – 235 EGP/m2` |
| `EG-10` | SAH `Panorama 52` `8m`-Span Stick Curtain Wall (`200 m2`) | Egyptalum billet (`195,000 EGP/MT`) is **Excl. 14% VAT** (opposite of Ezz!), `8m` static inertia mullions, `USD` imported EPDM/silicone/brackets, 8m scaffolding | `8,200 – 10,400 EGP/m2` |

## 2. How to Run All Benchmark & Eval Suites

```bash
# 1. EgyptHardBench-v2 Dual-Oracle Grading + 14 Naive-Estimator Trap Kill-Tests + tau-bench pass^k
python3 benchmarks/grade_submission.py --run-all

# 2. Grade any external AI / human Cost Graph JSON submission on a single EgyptHardBench task
python3 benchmarks/grade_submission.py path/to/candidate.json --task EG-02

# 3. 6-Suite Metamorphic & Egyptian Macroeconomic Volatility Perturbation Evals (MR-1 .. MR-6)
python3 benchmarks/run_metamorphic_volatility_evals.py

# 4. Closed-form math proofs + ALL 21-Graph Triple-Surface Parity (Python == LibreOffice == Node.js) + 40+ Fuzz Tests
python3 benchmarks/run_accuracy_and_defect_evals.py

# 5. Behavioral protocol, Quote X-Ray, AACE monotonicity, Asker boundary & AST zero-dependency audit
python3 benchmarks/run_eitl_behavioral_evals.py

# 6. Global 8-archetype summary + 2,000-component EPC scaling & peak-RAM benchmark
python3 benchmarks/run_benchmarks.py
```

## 3. Reproducible Blind Live Agent Evaluation Progression (`CostAnatomy v0.0.1`)

End-to-end 100% blind live-web evaluation across all 10 `EgyptHardBench-v2` BOQ items (`EG-01`..`EG-10`, zero oracle leakage, zero hardcoded prices/rates, graded by `python3 benchmarks/run_blind_eval_grader.py`):

| Metric | Round 1 (Baseline) | Round 2 | Round 8 (`v0.0.1` Final) | Delta (`R1 -> R8`) |
|---|---:|---:|---:|---:|
| **Strict Zero-Penalty Pass (`>=85`, `0` traps)** | `2 / 10` (`20.0%`) | `6 / 10` (`60.0%`) | **`10 / 10` (`100.0%`)** | **`+80.0%` (`5x`)** |
| **Within Dec 2026 Market Envelope (Ex-VAT)** | `4 / 10` (`40.0%`) | `8 / 10` (`80.0%`) | **`10 / 10` (`100.0%`)** | **`+60.0%` (`2.5x`)** |
| **Mean Final Score (after penalties)** | `58.12 / 100` | `75.23 / 100` | **`99.67 / 100`** | **`+41.55` pts** |
| **Mean Raw Rubric Score** | `75.32 / 100` | `90.13 / 100` | **`99.67 / 100`** | **`+24.35` pts** |
| **Stale Volatile Sources (`>45` days)** | `4 / 10` | `0 / 10` | **`0 / 10` (`0.0%`)** | **`-4` (`100%` fresh)** |
| **Triple-Surface Parity (`Python == Calc == V8`)** | `10 / 10` (`0.00`) | `10 / 10` (`0.00`) | **`10 / 10` (`0.00`)** | **Exact penny lock** |
