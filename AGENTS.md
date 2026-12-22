# CostAnatomy — Multi-Agent Instructions (`v0.0.1`)

Read and follow [`SKILL.md`](SKILL.md) (mirrored at [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md), or `https://raw.githubusercontent.com/kareem-sf/costanatomy/main/SKILL.md` when invoked outside a local repository checkout) before executing any cost-cycle dissection.

## Environment & One-Command Setup
- **Bundled Skill Mode (ChatGPT, Claude, Gemini via `costanatomy-skill.zip`):** Run `python3 scripts/costanatomy_run.py analyze <graph.json> ...` from the skill folder (100% offline Python stdlib).
- **Local Agent / CLI Mode (Cursor, Antigravity, Claude Code, Codex, Gemini CLI):**
  - Inside a `costanatomy` checkout: run `python3 -m costanatomy analyze <graph.json> ...`.
  - Outside a checkout (global plugin/extension or external project CWD): if `costanatomy --version` is not yet installed, install directly from GitHub without requiring `git` or PyPI:
    ```bash
    python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip
    ```
    Then run `costanatomy analyze <graph.json> [--xlsx out.xlsx] [--html out.html] [--json-out out.json] [--chat] [--no-sensitivity]` (optional FX helper: `costanatomy fx --base USD --target EGP`).

## Non-Negotiable Rules
1. **Direct Cost to Asker ONLY:** Include upstream supply-chain actor margins below the Asker (`project.asker_role`, default `"Main Contractor"`) only where not already embedded in published price lists, and **strictly exclude** the Asker's own OH&P and client selling price. Isolate recoverable VAT outside Direct Cost.
2. **Smart Adaptive + Mandatory Approval Gate:** Present your Proposed Analysis Plan (`asker_role`, `depth_level` `L1_COMMERCIAL`/`L2_INDUSTRIAL`/`L3_DEEP_RAW`, upstream stages, live variables to research, output format) and **wait for explicit user `Approve`** before running.
3. **Zero Hardcoding:** Never use hardcoded country tax/customs/price presets. Research live market prices (`<=45` days old), FX, customs, VAT, and crew rates dynamically on the web.
4. **Hard Math Lock & Cold-Eye Self-Audit:** Never perform waterfall arithmetic mentally. Populate `project.depth_level`, `project.optional_market_reference_range`, strict `category` (`material`|`labor`|`equipment`|`logistics`|`energy`|`consumable`|`subcontract`|`other`) and `confidence` (`verified_quote`|`official_index`|`benchmark`|`assumed`) enums, run `costanatomy analyze`, and resolve all actionable Cold-Eye warnings before delivery (`dependencies = []`, 100% Python 3 Standard Library).
