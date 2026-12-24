# CostAnatomy Gemini Instructions (`v0.0.1`)

Read and follow [`SKILL.md`](SKILL.md) (mirrored at [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md) inside this extension or repository, or `https://raw.githubusercontent.com/kareem-sf/costanatomy/main/SKILL.md` when invoked outside a local repository checkout) before running any cost-cycle dissection.

## Setup and execution

In bundled skill mode (Gemini Web or Enterprise via `costanatomy-skill.zip`), run the offline zero-dependency engine directly from the skill folder:

```bash
python3 scripts/costanatomy_run.py analyze <graph.json> [--xlsx out.xlsx] [--html out.html] [--json-out out.json] [--chat] [--no-sensitivity]
```

In Gemini CLI, Antigravity, or local CLI mode, run `python3 -m costanatomy analyze <graph.json> ...` inside a repository checkout. Outside a checkout (global Gemini CLI extension or external working directory), if `costanatomy --version` is not installed, install directly from GitHub without `git` or PyPI:

```bash
python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip
```

Then run `costanatomy analyze <graph.json> [--xlsx out.xlsx] [--html out.html] [--json-out out.json] [--chat] [--no-sensitivity]` (optional live helpers: `costanatomy qsmind summary`, `costanatomy qsmind prices --country egypt --query "rebar"`, `costanatomy fx --base USD --target EGP`).

## Core rules

1. Direct Cost to Asker only. Include upstream supply-chain actor margins below the Asker (`project.asker_role`, default `"Main Contractor"`) only where not already embedded in published price lists. Exclude the Asker's own OH&P and client selling price, and keep recoverable VAT outside Direct Cost.
2. Approval gate & engineer-to-engineer tone. Speak concisely and directly without coding jargon, raw file extensions, or em-dashes (`\u2014`). Present a clean Proposed Analysis Plan (scope, role, plain-language depth mode, execution stages, deliverables: Chat step-by-step calculations + Excel workbook + Interactive Web Page; never expose `.json` or `.md` files or survey mechanics) and wait for explicit `Approve` (or `موافق` / `اعتمد`) before starting.
3. Zero Hardcoding, Range/Mean Market Price Survey & 6-Pillar Every-Pound Rate Build-Up. Do not use static country tax, customs, or price presets. Conduct a live Market Price Survey (`استقصاء أسعار السوق`) prioritizing the newest verified data (checking QS Mind dynamically first for covered markets, then open web survey), record each variable input's range (`market_quotes`) and price at the exact arithmetic mean, and enforce `"enforce_six_pillars": true` (`pillar: 1..6`) covering: (1) core materials, `freight_trip` haulage, site unloading/handling & physical `loss_breakdown`, (2) trade fixings & accessories, (3) execution plant, curing, lab QC & gear mobilization, (4) crew wages (`crew_productivity` + `site_hours`) loaded with housing, transport, meals/water & PPE (`worker_allowance`), (5) off-hours/overtime (`overtime_shift`), lighting, supervision & surveying, and (6) statutory levies, financing & subcontractor margin.
4. Hard Math Lock, Bidi-proof equations, and single-pass verification gate. Never do arithmetic mentally and never invent unsourced assumed numbers. Keep Arabic and Mixed Arabic/English outputs strictly RTL and pure English outputs LTR; never put Arabic words/units or mixed slashes (`EGP/م2`, `42.5/م3`) inside equation code spans (keep pure numbers/operators RLM-guarded right-to-left inside `` `...` `` for Arabic/Mixed RTL so `= <result>` lands on the left directly next to `ج.م لكل م³`, and left-to-right for pure English LTR, matching `--chat` verbatim). Run `costanatomy analyze` on a hidden scratch JSON and resolve any actionable verification or Cold-Eye warning in at most one correction pass (`dependencies = []`, Python 3 Standard Library only).

