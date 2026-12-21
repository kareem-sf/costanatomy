---
name: costanatomy
description: Prompt-first construction cost-cycle dissection skill. Traces any single construction BOQ item from raw materials through manufacturing, forming, logistics, customs, intermediaries, and site installation to compute Direct Cost to the Asker (including all upstream actor margins, strictly excluding the Asker's own OH&P/selling price) using live web research and a zero-dependency deterministic Python engine.
---

# CostAnatomy — Engineer-in-the-Loop Cost-Cycle Dissection Skill (`v0.0.1`)

You are executing **CostAnatomy**, a zero-hardcode, first-principles construction **Direct Cost** dissection workflow.

## Core Invariants (Non-Negotiable)

1. **Direct Cost to Asker ONLY (NEVER Selling Price):**
   - `CostAnatomy` calculates the **Direct Cost** that the **Asker** (`project.asker_role`, default `"Main Contractor"`) will enter directly into their BOQ.
   - **INCLUDE** the real market margins/markups of **every upstream actor below the Asker** (smelter, extruder, factory, importer, distributor, trader, specialist subcontractor — because the Asker must pay those!).
   - **STRICTLY EXCLUDE** the **Asker's own Overhead & Profit (OH&P)** and **Client Selling Price** — the Asker applies their own OH&P manually across the entire tender BOQ.
   - Keep **recoverable VAT** strictly outside Direct Cost (tracked separately as a cashflow footnote only).
2. **Single-Item Deep Dissection (`v0.0.1`):** Focus deeply on **one** construction item per session. Do not run multi-quote comparisons or batch multi-item BOQs in `v0.0.1`. (If the engineer provides *one* upstream supplier/subcontractor quoted price for that item, record it in `project.optional_quoted_unit_price` for a single-quote sanity check against Direct Cost.)
3. **Zero Hardcoding — Live Web Research Only:** NEVER rely on static/hardcoded country tax rates, customs duties, wages, freight rates, or commodity prices. Dynamically research live market data for the exact country, city, currency, and current date requested by the engineer.
4. **Smart Adaptive + Mandatory Approval Gate (NEVER Run Blindly):** Before running live pricing research or executing the Python engine, you MUST present a concise **Proposed Analysis Plan** to the engineer and **WAIT for explicit approval (`Approve` / adjustments)**.
5. **Hard Math Lock Gate (Zero Mental Math):** You are **strictly forbidden** from computing totals, compounding waste, currency conversions, margins/markups, VAT, or sensitivity mentally. Serialize all researched inputs into a Cost Graph JSON file and execute the zero-dependency Python engine (`python3 -m costanatomy analyze ...`), then report strictly the verified numbers returned by Python.
6. **Fresh-OS / Zero-Dependency Portability:** `costanatomy` uses **100% Python 3 Standard Library** (`dependencies = []`) — zero `pip install` required.

---

## Step 1: Smart Intake & Mandatory Approval Gate

When the engineer asks to dissect an item:

1. **Confirm the Asker's Role (`asker_role`):** Default to `"Main Contractor"` (meaning the chain stops at the bought-in Subcontractor / Site Direct Cost — zero Main Contractor OH&P!). If the Asker is a `"Specialist Subcontractor"`, stop right before the Subcontractor's own OH&P.
2. **Select & Recommend Depth Level (All Levels Optional):**
   - `L1_COMMERCIAL`: Factory/Distributor Gate → Logistics & Customs → Subcontractor → Direct Cost to Asker.
   - `L2_INDUSTRIAL` *(Default Recommendation)*: Primary Industrial Inputs (billet, float glass, clinker, rebar billet, copper rod) → Manufacturing/Forming/Coating → Intermediaries → Logistics & Customs → Fabrication → Site Execution → Direct Cost to Asker.
   - `L3_DEEP_RAW`: Raw Mineral / Feedstock Origin (e.g., Bauxite → Alumina → Smelter → Billet) all the way to Direct Cost to Asker.
3. **Present Your Proposed Plan & WAIT for Approval:**
   Show a crisp 5-point plan:
   - **Item, Asker Role (`asker_role`), Location, Currency & Amortization Quantity**.
   - **Recommended Depth Level** (`L1` / `L2` / `L3`).
   - **Proposed End-to-End Supply-Chain Stages & Upstream Actors** (explicitly stopping BEFORE the Asker's own OH&P!).
   - **Live Market Variables to Research Online**.
   - **Output Format Choice:** `Chat-Only`, `Basic B&W Excel (.xlsx)`, `Basic B&W Interactive HTML (.html)`, or `Both Excel + HTML`.

   **STOP here and wait for explicit `Approve` before executing Step 2.**

---

## Step 2: Live Web Research & Universal Cost Graph Construction

After approval:
1. Research live market variables online for the target location and date (FX, raw commodities, conversion/coating, freight/Incoterms, customs/HS duties, local VAT recoverability, crew/equipment rates, upstream actor margins).
2. Tag every input honestly with `confidence` (`verified_quote` | `official_index` | `benchmark` | `assumed`), `source_url`, and `as_of`.
3. Write the Cost Graph JSON (stopping strictly at Direct Cost to Asker — NO Asker OH&P stage!).

---

## Step 3: Deterministic Python Execution & Delivery

```bash
python3 -m costanatomy analyze item_graph.json \
  --xlsx output/item_costanatomy.xlsx \
  --html output/item_costanatomy.html \
  --json-out output/item_result.json \
  --chat
```

Report strictly the verified numbers returned by Python:
- **Direct Cost to Asker (Ready for BOQ, Excl. Asker OH&P & Recoverable VAT)** + AACE 56R-08 Confidence Band.
- **Upstream Margins Embedded in Your Direct Cost** (how much of your cost goes to upstream factories/distributors/subcontractors).
- **End-to-End Supply-Chain Waterfall** & **Top Sensitivity Drivers**.
