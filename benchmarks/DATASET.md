# CostAnatomy `v0.0.1` Multi-Market Benchmark & Evaluation Suite

This directory contains the deterministic mathematical, fiscal-regime, physical-stoichiometry, cross-surface execution parity, and blind live-web evaluation suite for **CostAnatomy `v0.0.1`** (`100%` Python 3 Standard Library, zero external dependencies).

---

## 1. Benchmark Scope (`36` BOQ Tasks Across `12` Countries, `12+` Disciplines & `4` Asker Roles)

The suite pairs **36 declarative task specifications** (`benchmarks/tasks/<ID>.json`) with **36 zero-warning grounded reference Cost Graphs** (`benchmarks/references/<ID>.json`) spanning 12 construction markets, all 4 supply-chain `asker_role` perspectives (`Main Contractor`, `Specialist Subcontractor`, `Owner / Developer`, `Manufacturer / Fabricator`), and all 3 dissection depths (`L1_COMMERCIAL`, `L2_INDUSTRIAL`, `L3_DEEP_RAW`).

Exactly **12 stratified tasks** (`*` — 1 per country across 12 distinct engineering disciplines, `"is_ab_sample": true`) form the controlled A/B comparison sample against an unassisted AI estimator baseline.

| Task | Market (Currency) | Discipline | `asker_role` | Depth | Qty & Unit | Key Engineering, Tax & Scope Traps Tested | Snapshot Band | Blind Direct Cost | `live` | `snapshot` |
|---|---|---|---|---|---|---|---|---:|---:|---:|
| `AE-01`* | Dubai, UAE (`AED`) | Finishes & Stone | Main Contractor | `L3_DEEP_RAW` | `180 m2` | Cascading compounding bookmatch marble waste, EUR FX, Jebel Ali 5% duty, 5% UAE VAT | `1,520 – 1,980` | `2,224.23` | **100.0** | 73.0 |
| `AE-02` | Abu Dhabi, UAE (`AED`) | MEP — HVAC | Main Contractor | `L2_INDUSTRIAL` | `45 unit` | Concealed CHW FCU, pre-insulated GI duct waste, `lump_sum_amortized` TAB commissioning, 5% VAT | `6,100 – 7,950` | `8,360.61` | **100.0** | 77.25 |
| `AE-03` | Dubai, UAE (`AED`) | Structural Steel | Owner / Developer | `L2_INDUSTRIAL` | `12,000 kg` | Upstream Main Contractor margin included for Owner, ISO 1461 HDG + 60-min intumescent, 5% VAT | `14.50 – 19.50` | `20.93` | **92.0** | 66.0 |
| `AU-01`* | Sydney, Australia (`AUD`) | Mass Timber (CLT) | Main Contractor | `L3_DEEP_RAW` | `650 m2` | EUR CLT import + ocean freight + DAFF biosecurity clearance, crane amortization, NSW EBA wages, 10% GST | `710 – 910` | `727.89` | **100.0** | **100.0** |
| `AU-02` | Western Australia (`AUD`) | Roads & Civil | Main Contractor | `L2_INDUSTRIAL` | `2,000 m2` | 280mm rigid highway concrete, 2205 SS dowels, regional haulage, slipform paver amortization, 10% GST | `265 – 345` | `336.97` | **100.0** | **100.0** |
| `AU-03` | Melbourne, Australia (`AUD`) | MEP — Cleanroom | Owner / Developer | `L2_INDUSTRIAL` | `180 m2` | Upstream MC margin for Owner, 316L SS HEPA duct + AS 2896 medical gas, NATA validation lot, 10% GST | `3,450 – 4,450` | `4,130.73` | **100.0** | **100.0** |
| `CA-01`* | Vancouver, BC (`CAD`) | Rock Excavation | Main Contractor | `L2_INDUSTRIAL` | `18,000 m3` | Dual tax: 5% recoverable GST + **7% non-recoverable BC PST** on explosives/rentals, `1.50x` rock swell, seismograph lot | `98 – 144` | `162.32` | **100.0** | 73.0 |
| `CA-02` | Toronto, ON (`CAD`) | Winter Concrete | Main Contractor | `L2_INDUSTRIAL` | `180 m3` | 13% recoverable Ontario HST, heated hoarding + glycol curing amortization, non-chloride accelerator | `465 – 635` | `674.43` | **100.0** | 75.69 |
| `CA-03` | Montreal, QC (`CAD`) | Facades & Glazing | Specialist Subcon | `L2_INDUSTRIAL` | `400 m2` | Zero subcontractor own margin, **14.975% combined GST+QST**, 150mm mineral wool + FRP clips + FR ACM waste | `395 – 520` | `585.46` | **100.0** | 73.0 |
| `DE-01`* | Munich, Germany (`EUR`) | Doors & Millwork | Main Contractor | `L2_INDUSTRIAL` | `24 set` | T30-RS 42 dB oak double doorset, EN 1154/1158 concealed closer coordinator, EN 1125 panic, 19% MwSt | `4,150 – 5,650` | `6,313.69` | **100.0** | 73.0 |
| `DE-02` | Berlin, Germany (`EUR`) | Facades & Glazing | Manufacturer / Fab | `L3_DEEP_RAW` | `320 m2` | **Zero factory profit margin**, triple-glazed Passivhaus Al-Timber (`Ug <= 0.6`), warm-edge spacers, 19% MwSt | `700 – 920` | `664.74` | **92.0** | 69.44 |
| `DE-03` | Frankfurt, Germany (`EUR`) | MEP — Heat Pump | Main Contractor | `L2_INDUSTRIAL` | `120 kW` | Air-to-water heat pump cascade, buffer tank/manifolds, F-gas & VdZ hydraulic balancing lot, 19% MwSt | `1,160 – 1,540` | `1,477.72` | **92.0** | **92.0** |
| `EG-01`* | Greater Cairo, Egypt (`EGP`) | Concrete & Footings | Main Contractor | `L2_INDUSTRIAL` | `15 m3` | Strip embedded 14% VAT from Ezz rebar & RMC, bundled 3-coat hot bitumen, 15 m3 boom-pump callout lot | `8,100 – 10,400` | `10,272.37` | **94.0** | **94.0** |
| `EG-02` | New Cairo, Egypt (`EGP`) | Facades & Glazing | Main Contractor | `L3_DEEP_RAW` | `200 m2` | Egyptalum billet quoted **Excl. 14% VAT** (forbid false strip), USD EPDM/silicone FX, 8m scaffolding, 14% VAT | `8,500 – 11,100` | `9,011.05` | **100.0** | **100.0** |
| `EG-03` | Cairo, Egypt (`EGP`) | Masonry & Plaster | Main Contractor | `L2_INDUSTRIAL` | `160 m2` | Legacy Decree 418/2025 **5.04% non-recoverable tax + 0% input VAT credit**, `20x10x6` brick (`68/m2`), `1.33x` shrinkage | `510 – 690` | `698.99` | **94.0** | 77.05 |
| `GB-01`* | London, UK (`GBP`) | Architectural Metals | Main Contractor | `L3_DEEP_RAW` | `45 m2` | **UK CIS Domestic Reverse Charge (`0%` cash VAT)**, CuSn6 bronze mill MOQ & perforation tooling amortization | `1,820 – 2,480` | `2,397.83` | **100.0** | **100.0** |
| `GB-02` | Manchester, UK (`GBP`) | Bridge Steelwork | Main Contractor | `L2_INDUSTRIAL` | `85,000 kg` | **UK CIS Reverse Charge (`0%` cash VAT)**, EXC3 S355J2 UT NDT + abnormal-load escort + night 500t crane lots | `3.85 – 5.15` | `6.22` | **100.0** | 73.0 |
| `GB-03` | Birmingham, UK (`GBP`) | Elevators / Lifts | Owner / Developer | `L1_COMMERCIAL` | `1 unit` | End-user Owner (**standard 20% UK VAT**, NOT CIS reverse charge) + upstream MC markup + shaft work + LOLER | `84,000 – 116,000` | `139,193.00` | **88.0** | 61.0 |
| `IN-01`* | Mumbai, India (`INR`) | Plumbing & Fire | Main Contractor | `L2_INDUSTRIAL` | `500 lm` | 18% recoverable India GST ITC, CPVC + MS Class-C fire pipe + hangers/firestop + amortized hydrotest & hoist | `2,400 – 3,150` | `3,287.81` | **100.0** | 78.44 |
| `IN-02` | Bengaluru, India (`INR`) | Post-Tensioned RC | Main Contractor | `L2_INDUSTRIAL` | `250 m3` | Multi-slab India GST (`5%` aggregates vs. `18%` OPC 53 cement, steel & PT strands ITC), jacking mobilization lot | `18,800 – 24,200` | `24,561.95` | **100.0** | 82.76 |
| `IN-03` | Hyderabad, India (`INR`) | Water Transmission | Main Contractor | `L2_INDUSTRIAL` | `800 lm` | 600mm DI K9 pipe (18% GST ITC), `1.25x` bedding compaction, M25 thrust blocks, shoring & hydrotest lots | `12,800 – 16,200` | `14,779.60` | **100.0** | **100.0** |
| `MA-01`* | Casablanca, Morocco (`MAD`) | Roads & Asphalt | Main Contractor | `L2_INDUSTRIAL` | `1,500 m2` | 20% Morocco TVA recoverable, `1.25x` GNF1 subbase compaction bulking, paver/roller fleet mobilization lot | `225 – 300` | `227.24` | **94.0** | **94.0** |
| `MA-02` | Rabat, Morocco (`MAD`) | Double-Leaf Masonry | Main Contractor | `L1_COMMERCIAL` | `300 m2` | 20% Morocco TVA, double-leaf hollow brick + 4cm XPS cavity insulation + 2-coat render (`1.33x` shrinkage) | `255 – 345` | `382.02` | **100.0** | 73.0 |
| `MA-03` | Tangier, Morocco (`MAD`) | MV/LV Substation | Owner / Developer | `L2_INDUSTRIAL` | `1 unit` | Upstream MC margin for Owner, 400 kVA EUR import + ADII duty + civil plinth + ONEE commissioning, 20% TVA | `495,000 – 645,000` | `557,926.02` | **100.0** | **100.0** |
| `QA-01`* | Lusail / Doha, Qatar (`QAR`) | Marine Bored Piles | Main Contractor | `L2_INDUSTRIAL` | `240 lm` | **0% VAT jurisdiction** (forbid output VAT & input VAT strip), rotary piling rig & CSL/PIT testing amortization | `1,080 – 1,440` | `1,756.12` | **92.0** | 65.0 |
| `QA-02` | Doha, Qatar (`QAR`) | Fire Pump & Riser | Main Contractor | `L1_COMMERCIAL` | `120 lm` | **0% Qatar VAT**, 5% GCC customs on USD UL/FM EDJ fire pump skid, QCDD hydrostatic test amortization | `2,700 – 3,550` | `2,395.20` | **100.0** | 73.0 |
| `QA-03` | Doha, Qatar (`QAR`) | Inverted Roofing | Specialist Subcon | `L2_INDUSTRIAL` | `600 m2` | Zero subcontractor own margin, **0% Qatar VAT**, 2-layer SBS `11.35%` overlap + upstands + 100mm XPS + ballast | `175 – 235` | `187.01` | **100.0** | **100.0** |
| `SA-01`* | Riyadh, KSA (`SAR`) | Unitized Facade | Main Contractor | `L3_DEEP_RAW` | `500 m2` | Multi-currency EUR extrusions + USD DGU glass, 5% GCC duty, monorail hoist lot, compounding scrap, 15% VAT | `2,050 – 2,680` | `2,025.62` | **92.0** | 75.22 |
| `SA-02` | Jeddah, KSA (`SAR`) | Chilled Raft RMC | Main Contractor | `L2_INDUSTRIAL` | `350 m3` | Hot-weather flaked-ice/chilled water batching, sulfate-resistant SRC cement, retarder, 15% ZATCA VAT | `340 – 430` | `377.47` | **100.0** | **100.0** |
| `SA-03` | Dammam, KSA (`SAR`) | Armored Feeder | Specialist Subcon | `L1_COMMERCIAL` | `400 m` | **Zero Specialist Subcontractor own margin**, bundled civil trenching + sand bedding + Megger test, 15% VAT | `255 – 335` | `309.89` | **100.0** | **100.0** |
| `SG-01`* | Singapore (`SGD`) | Modular PPVC | Main Contractor | `L3_DEEP_RAW` | `12 module` | Cross-border Johor MYR precast FX + Causeway/barge heavy haul + 250t crawler crane lot + MOM levy, 9% GST | `55,500 – 69,500` | `52,628.89` | **92.0** | 69.24 |
| `SG-02` | Singapore CBD (`SGD`) | Double-Skin Facade | Main Contractor | `L2_INDUSTRIAL` | `350 m2` | Multi-currency USD/EUR/CNY imports, BCA PMU wind/water mock-up chamber lot, night CBD delivery, 9% GST | `1,520 – 1,980` | `1,509.84` | **92.0** | 76.0 |
| `SG-03` | Singapore (`SGD`) | Smart BMS Controls | Specialist Subcon | `L1_COMMERCIAL` | `450 point` | **Zero Specialist Subcontractor own margin**, EUR/USD BACnet OEM imports, head-end workstation lot, 9% GST | `510 – 660` | `680.23` | **100.0** | 80.4 |
| `US-01`* | Dallas, TX (`USD`) | Commercial TPO Roof | Main Contractor | `L2_INDUSTRIAL` | `25,000 sq_ft` | **Non-recoverable 8.25% Texas material sales tax** inside Direct Cost (`0%` output VAT), R-30 polyiso, crane lot | `8.40 – 11.60` | `10.59` | **100.0** | **100.0** |
| `US-02` | Chicago, IL (`USD`) | Structural Steel | Main Contractor | `L2_INDUSTRIAL` | `120 short_ton` | **Non-recoverable Chicago/IL material sales tax**, Local 1 union ironworkers, 3" composite deck, crane/detailing lots | `5,300 – 6,950` | `7,603.70` | **92.0** | 65.0 |
| `US-03` | Los Angeles, CA (`USD`) | Traction Elevator | Owner / Developer | `L1_COMMERCIAL` | `1 unit` | Upstream MC margin for Owner, **non-recoverable LA County equipment sales tax**, IUEC wages, seismic + Cal/OSHA test | `305,000 – 398,000` | `366,490.70` | **92.0** | **92.0** |

---

## 2. Declarative Rubric (`100` Points) & Dual Grading Modes

`benchmarks/grade_submission.py` grades candidates declaratively from `benchmarks/tasks/<ID>.json` with **zero hardcoded task IDs** in `grade_candidate()`. Passing requires **`total_score >= 85.0` and `0` fatal trap penalties** across five orthogonal 20-point dimensions:

1. **`D1_physical` (`20` pts):** Compounding vs. naive additive multi-stage yield loss, stoichiometric `conversion_multiplier` (mortar shrinkage, rock swell, subbase bulking), overlaps, and unit conversions.
2. **`D2_tax_commercial` (`20` pts):** Statutory tax creditability, embedded VAT/GST stripping vs. ex-tax B2B/feedstock preservation, Domestic Reverse-Charge (`0%` cash VAT) and `0%`-VAT discipline, non-recoverable US sales tax / BC PST / legacy schedule tax retention, and trade discounts.
3. **`D3_scope_amortization` (`20` pts):** Bundled composite BOQ scope presence, supply-chain stage depth, required cost categories, and `lump_sum_amortized` mobilization / testing / shoring / MOQ setup amortization.
4. **`D4_market_ratios` (`20` pts):** Market range reconciliation (`12` pts) and AACE RP 110R-20 cost-driver share bounds (`8` pts).
5. **`D5_purity_provenance` (`20` pts):** Direct-Cost-to-Asker boundary purity for the task's `asker_role`, `<=45`-day quote freshness, and verifiable `http(s)://` URLs + ISO `as_of` dates on `verified_quote` / `official_index` inputs.

Two explicit grading modes separate structural engineering correctness from historical price movement:
- **`--mode live`:** Enforces `D1`, `D2`, `D3`, `D5`, all declarative physical/tax/scope/role traps, `<=45`-day freshness relative to `project.analysis_date`, and internal Dual-Oracle `market_reconciliation` consistency without relying on frozen historical price bands.
- **`--mode snapshot` (default):** Additionally enforces the anchored Q4 2026 reference market envelope (`snapshot_oracle.direct_cost_low..high`) and unit-cost bounds.

---

## 3. Layer-1 Deterministic Offline Evaluation Summary

All Layer-1 suites run deterministically offline in CI across Linux, macOS, and Windows (`Python 3.10–3.13`):

- **36-Task Reference Verification (`grade_submission.py --run-all`, Track A):** **`36 / 36` (`100.00 / 100`)** in `--mode snapshot` and **`36 / 36` (`100.00 / 100`)** in `--mode live` (`0` penalties).
- **Global Trap Kill-Test & Calibration Suite (`grade_submission.py --run-all`, Track B):** **`20 / 20` (`100.0%`)** targeted adversarial mutations caught across Asker role tampering, Specialist Subcontractor / Manufacturer / Arabic GC OH&P leaks, VAT double-counting, false ex-VAT stripping, Decree 418 creditability violation, Qatar `0%`-VAT hallucination, UK CIS reverse-charge cash VAT violation, Owner missing 20% VAT, US non-recoverable sales tax stripping, Canada BC PST error, India GST slab error, additive scrap summing, missing `lump_sum_amortized` mobilization/MOQ, brick stoichiometry, omitted bundled scope, stale quotes, and ungrounded URLs — plus **`1 / 1` (`100.00 / 100`)** positive Arabic mass-unit (`'كجم'`) invariance pass (`0%` false-fail rate).
- **Exact `0.00`-Penny Triple-Surface Execution Parity (`run_accuracy_and_defect_evals.py`):** **`39 / 39` Cost Graphs** (`3` shipped examples + `36` multi-market references) match to **`0.00` pennies** across `Python Decimal == OOXML Formula Engine / LibreOffice Calc (.xlsx) == Node.js V8 (.html)` (including dynamic `2.0x` live-edit recalculation) plus `40+` adversarial security/XML/XSS/boundary fuzz tests.
- **Perturbation & Volatility Invariance (`run_metamorphic_volatility_evals.py`):** **`6 / 6` suites (`MR-1..MR-6`)** pass across all 36 references (`1/Q` amortization monotonicity & asymptotic convergence, `+20%/+40%` FX linearity & domestic invariance, upstream markup cascade amplification, tax-creditability flip conservation, commercial discount linearity, and `40%+60%` lot-splitting + `25`-seed DAG shuffle invariance).
- **Four-Role Boundary & Zero-Dependency Audit (`run_eitl_behavioral_evals.py`):** **`4 / 4` suites** verify all 4 `asker_role` boundaries, Single-Quote X-Ray regimes, AACE 56R-08 monotonic class transitions, `SKILL.md` byte parity, and repo-wide AST zero-third-party-import compliance.
- **Extreme EPC Scaling (`run_benchmarks.py`):** `400` stages / `2,000` components analyzed with full sensitivity + `.xlsx` + `.html` export in **`~4.00 s` total (`13.04 MB` peak RAM)**.

---

## 4. Layer-2 Blind Live-Web Evaluation & 12-Country Stratified A/B Results

Independent blind agents were given **only** the plain BOQ prompt and `SKILL.md` (with zero access to `benchmarks/tasks/`, `benchmarks/references/`, `grade_submission.py`, or `examples/`), performing live Q4 2026 web research (`anchor_date: 2026-12-22`) and Cold-Eye self-auditing via `python3 -m costanatomy analyze`. On the 12 stratified A/B tasks (`is_ab_sample: true`), a strictly isolated unassisted AI baseline estimated the identical prompts using standard web search without CostAnatomy.

| Evaluation Cohort | `--mode live` Strict Pass | `--mode live` Mean Score | `--mode snapshot` Strict Pass | `--mode snapshot` Mean (Raw) | Engine Valid | `0.00`-Penny Triple-Surface Parity |
|---|---:|---:|---:|---:|---:|---:|
| **CostAnatomy `v0.0.1` Blind Agent (`36` Tasks, `12` Countries)** | **`36 / 36` (`100.00%`)** | **`97.17 / 100`** | `15 / 36` (`41.67%`)* | `83.37 / 100` (`92.12`) | **`36 / 36` (`100%`)** | **`36 / 36` (`100%`, `0.00`)** |
| **CostAnatomy `v0.0.1` Blind Agent (`12` Stratified A/B Tasks)** | **`12 / 12` (`100.00%`)** | **`97.00 / 100`** | `5 / 12` (`41.67%`)* | `82.91 / 100` | **`12 / 12` (`100%`)** | **`12 / 12` (`100%`, `0.00`)** |
| **Unassisted No-Tool Baseline (`12` Stratified A/B Tasks)** | `0 / 12` (`0.00%`) | `0.00 / 100` | `0 / 12` (`0.00%`) | `0.00 / 100` | `0 / 12` (`0%`)** | `0 / 12` (`0%`) |
| **Stratified 12-Country A/B Delta (`CostAnatomy - Baseline`)** | **`+100.00%`** | **`+97.00` pts** | **`+41.67%`** | **`+82.91` pts** | **`+12 / 12`** | **`+12 / 12`** |

### Engineering Review Notes on Layer-2 Results
1. **`*` Live vs. Snapshot Dispersion (`36/36` Zero Domain Traps):** Across all 36 blind CostAnatomy runs, **zero** physical, tax-regime, reverse-charge, sales-tax, Asker-boundary, amortization, bundled-scope, or provenance trap penalties occurred (`36 / 36` zero-trap pass in `--mode live`, `97.17 / 100`). In `--mode snapshot`, all 21 non-passing tasks triggered **exclusively `SNAPSHOT_MARKET_ORACLE_BREACH` (`-15` pts)** because independent live-web supplier quotes on custom international BOQ assemblies naturally disperse outside a single reference author's narrow (`~±12%`) fixed price band (e.g., `SA-01` `2,025.62` vs. `[2,050, 2,680]` `-1.2%`; `SG-02` `1,509.84` vs. `[1,520, 1,980]` `-0.7%`; `EG-03` `698.99` vs. `[510, 690]` `+1.3%`; `IN-02` `24,561.95` vs. `[18,800, 24,200]` `+1.5%`), while reconciling cleanly within live-researched local market envelopes.
2. **`**` Unassisted Baseline Failure Modes (Even Under Percentage-Format Leniency):** Without `SKILL.md` and Hard Math Lock, `12 / 12` unassisted baseline runs wrote whole-number percentages (`25.0` for `25%`, `19.0` for `19%`). Even under an in-memory `pct / 100` deserialization diagnostic, **`0 / 12` pass (`1.83 / 100` live, `4.08 / 100` snapshot)**: **`10 / 12`** cascaded `basis: "cumulative_cost"` recoverable VAT across multiple stages (double- to quadruple-counting VAT), and the remaining `2 / 12` (`QA-01`, `US-01`) omitted `lump_sum_amortized` rig/crane mobilization, Dual-Oracle market triangulation ranges, and valid quote dates.

---

## 5. Reproducibility Commands & `benchmarks/results/` Directory Map

All evaluation runners are **read-only by default** (pass `--write-results` or `--output` to persist JSON reports):

```bash
# Layer-1 Deterministic Verification (also executed in GitHub Actions CI)
python3 -m unittest -v
python3 benchmarks/grade_submission.py --run-all
python3 benchmarks/run_accuracy_and_defect_evals.py
python3 benchmarks/run_metamorphic_volatility_evals.py
python3 benchmarks/run_eitl_behavioral_evals.py
python3 benchmarks/run_benchmarks.py

# Layer-2 Blind Live-Web & Stratified A/B Grading
python3 benchmarks/grade_submission.py \
  --eval-dir benchmarks/results/live_agent_runs \
  --ab-baseline-dir benchmarks/results/baseline_ab_runs \
  --mode live --check-surface-parity
```

### Committed Artifacts in `benchmarks/results/`
- `benchmarks/results/live_agent_runs/` (`36` JSONs): Blind live-web `CostAnatomy v0.0.1` Cost Graphs (`AE-01..US-03`).
- `benchmarks/results/baseline_ab_runs/` (`12` JSONs): Unassisted no-tool baseline estimates on the 12 stratified A/B tasks.
- `benchmarks/results/layer1_grader_validation.json`: Track A (`36/36` reference verification) & Track B (`20/20` trap kill-tests + `1/1` Arabic unit pass-check) report.
- `benchmarks/results/layer1_engine_benchmarks.json`: 36-reference dissection profile & `2,000`-component EPC scaling/memory report.
- `benchmarks/results/layer2_live_eval_report.json`: Complete 36-task blind evaluation report (`live_mode` + `snapshot_mode` + `36/36` Triple-Surface Parity).
- `benchmarks/results/layer2_ab_comparison.json`: Stratified 12-country A/B comparison report (`live_mode` + `snapshot_mode` deltas and per-task breakdown).
