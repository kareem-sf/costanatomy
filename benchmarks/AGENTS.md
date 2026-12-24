# `benchmarks/` Agent Instructions

Scoped rules for the declarative multi-market benchmark, parity, metamorphic, behavioral, and scaling suites (100% Python 3.10+ stdlib). Read root [`AGENTS.md`](../AGENTS.md) first.

## Directory inventory

- `grade_submission.py`: declarative 100-pt grader (`snapshot` and `live` modes), Track A (36 references), Track B (20 trap kill-tests + 1 Arabic calibration test).
- `run_accuracy_and_defect_evals.py`: closed-form proofs, 25-seed DAG shuffle, 0.00-penny Triple-Surface Parity (Python Decimal vs OOXML/LibreOffice vs Node.js V8 + `2.0x` live edit), and 40+ security/fuzz tests.
- `run_metamorphic_volatility_evals.py`: 6 metamorphic invariants (`MR-1..MR-6`) across all 36 reference graphs.
- `run_eitl_behavioral_evals.py`: 4-role boundaries, Single-Quote X-Ray regimes, AACE 56R-08 monotonicity, repo-wide AST stdlib scan, `SKILL.md` parity, and root agent-doc keyword checks.
- `run_benchmarks.py`: 36-reference profiling and synthetic scaling up to 400 stages / 2,000 components.
- `tasks/` (36 specs), `references/` (36 grounded Cost Graphs), `results/` (committed Layer-1 & Layer-2 artifacts), `DATASET.md`.

## Declarative grader invariants (`grade_submission.py`)

- **Zero hardcoded task IDs in `grade_candidate()`**: Every physical, tax, scope, role, and oracle rule MUST be read declaratively from `benchmarks/tasks/<ID>.json` (`tax_regime`, `snapshot_oracle`, `declarative_checks`). Only `build_deterministic_trap_kill_tests()` may reference specific task IDs to synthesize Track B mutations (`KT-01..KT-20`, `KT-21-PASS`).
- **Gate 0 hard rejections**: Maintain hard rejection on engine `ValidationError`/malformed JSON, `allow_asker_margin=True`, currency mismatch, `asker_role` family tampering (`_normalize_role_family`), Asker stage margin/adder leak, and non-positive/non-finite Direct Cost.
- **Parenthetical actor matching**: `_actor_matches_task_asker()` strips parenthetical qualifiers so upstream `"Main Contractor (Turnkey Package to Owner / Developer)"` is NOT false-rejected when `asker_role == "Owner / Developer"`, while an actual Owner stage carrying margin IS hard-rejected.
- **Two grading modes & thresholds**:
  - `snapshot` (default): enforces `snapshot_oracle.direct_cost_low..high` (12 pts + `-15` breach penalty), snapshot unit bounds, and `+-45`-day `analysis_date` window around `anchor_date`.
  - `live`: ignores frozen historical price bands; checks `D1`, `D2`, `D3`, `D5`, `market_reconciliation.status == "RECONCILED_WITHIN_MARKET"`, `<= 45`-day quote freshness vs candidate `analysis_date`, and `http(s)://` + ISO `as_of` on `verified_quote`/`official_index`.
  - Passing requires `total_score >= 85.0` (`PASS_SCORE_THRESHOLD`) with `0` penalties; Track A references require `>= 95.0` (`REFERENCE_MIN_SCORE`) with `0` penalties in BOTH modes.

## Cross-file couplings & optional runtimes

- **Hardcoded corpus counts**: `run_accuracy_and_defect_evals.py` asserts `4` files in `examples/` and `36` in `benchmarks/references/`; `run_metamorphic_volatility_evals.py` asserts `36` references. Adding/removing examples or tasks requires updating those counts and `DATASET.md` deliberately.
- **Excel label lock**: `_extract_summary_metrics()` in `run_accuracy_and_defect_evals.py` parses Sheet 1 by exact title, Executive Summary metric labels, waterfall headers, and `"STAGE_SUBTOTAL"`/`"إجمالي المرحلة"` tags. Any label change in `costanatomy/export_xlsx.py` must be updated here in lockstep.
- **Optional external tools**: Built-in stdlib `_ExcelFormulaEvaluator` always runs; LibreOffice Calc (`HAS_LIBREOFFICE`) and Node.js V8 (`HAS_NODEJS`) run automatically when present on `PATH`. Keep every script passing both with and without LibreOffice/Node.js installed, using zero third-party Python imports.
- **Agent-doc keyword gate**: `run_eitl_behavioral_evals.py` asserts `"Direct Cost"` and `"Approve"` exist in `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, and `llms.txt`, and verifies `SKILL.md` == `skills/costanatomy/SKILL.md` byte parity.

## Read-only artifact & packaging protection

- All benchmark scripts are read-only by default. NEVER pass `--write-results` or modify `benchmarks/results/*`, `benchmarks/tasks/*`, or `benchmarks/references/*` during routine code changes unless explicitly asked.
- Never add `benchmarks/` to `MANIFEST.in` or `scripts/build_skill_zip.py` (sdist and offline skill ZIP intentionally exclude benchmarks).

## Verification commands

```bash
python3 benchmarks/run_eitl_behavioral_evals.py
python3 benchmarks/run_metamorphic_volatility_evals.py
python3 benchmarks/run_accuracy_and_defect_evals.py
python3 benchmarks/grade_submission.py --run-all
python3 benchmarks/run_benchmarks.py
```

Optional Layer-2 read-only grading check (never write outputs unless requested):

```bash
python3 benchmarks/grade_submission.py \
  --eval-dir benchmarks/results/live_agent_runs \
  --ab-baseline-dir benchmarks/results/baseline_ab_runs \
  --mode live --check-surface-parity
```
