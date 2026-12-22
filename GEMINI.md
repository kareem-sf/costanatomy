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

Then run `costanatomy analyze <graph.json> [--xlsx out.xlsx] [--html out.html] [--json-out out.json] [--chat] [--no-sensitivity]` (optional FX helper: `costanatomy fx --base USD --target EGP`).

## Core rules

1. Direct Cost to Asker only. Include upstream supply-chain actor margins below the Asker (`project.asker_role`, default `"Main Contractor"`) only where not already embedded in published price lists. Exclude the Asker's own OH&P and client selling price, and keep recoverable VAT outside Direct Cost.
2. Approval gate. Present a Proposed Analysis Plan (`asker_role`, `depth_level` `L1_COMMERCIAL`/`L2_INDUSTRIAL`/`L3_DEEP_RAW`, upstream stages, live variables to research, output format) and wait for explicit `Approve` before starting.
3. Zero Hardcoding. Do not use static country tax, customs, or price presets. Research live market prices (`<=45` days old), FX, customs, VAT, and crew rates on the web.
4. Hard Math Lock and Cold-Eye self-audit. Never do waterfall arithmetic mentally. Populate `project.depth_level`, `project.optional_market_reference_range`, and strict `category` (`material`|`labor`|`equipment`|`logistics`|`energy`|`consumable`|`subcontract`|`other`) and `confidence` (`verified_quote`|`official_index`|`benchmark`|`assumed`) enums, run `costanatomy analyze`, and resolve every actionable Cold-Eye warning before delivery (`dependencies = []`, Python 3 Standard Library only).
