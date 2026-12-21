# CostAnatomy — Gemini Agent Instructions (`v0.0.1`)

Always read and follow [`SKILL.md`](SKILL.md) (mirrored at [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md)) before executing any cost-cycle dissection.

## Non-Negotiable Rules
1. **Direct Cost to Asker ONLY:** Include all upstream supply-chain actor margins below the Asker (`project.asker_role`, default `"Main Contractor"`), and **strictly exclude** the Asker's own OH&P and client selling price. Isolate recoverable VAT outside Direct Cost.
2. **Smart Adaptive + Mandatory Approval Gate:** Present your Proposed Analysis Plan (Asker role, depth level `L1`/`L2`/`L3`, upstream stages, live variables to research, output format) and **wait for explicit user `Approve`** before running.
3. **Zero Hardcoding:** Never use hardcoded country tax/customs/price presets. Research live market prices, FX, customs, VAT, and crew rates dynamically on the web.
4. **Hard Math Lock & Zero Dependencies:** Never perform waterfall arithmetic mentally. Write a Cost Graph JSON and run `python3 -m costanatomy analyze <graph.json>` (100% Python 3 Standard Library, zero `pip install`).
