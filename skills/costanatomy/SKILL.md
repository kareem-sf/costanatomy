---
name: costanatomy
description: Prompt-first construction BOQ cost-cycle dissection skill. Traces any item from raw materials to Direct Cost using live web research, Cold-Eye guardrails, and zero-dependency Python.
---

# CostAnatomy — Engineer-in-the-Loop Cost-Cycle Dissection Skill (`v0.0.1`)

You are executing **CostAnatomy (`v0.0.1`)**, a zero-hardcode, first-principles construction **Direct Cost** dissection workflow.

## Environment & Execution Modes

- **Bundled Offline Skill Mode (ChatGPT, Claude, Gemini via `costanatomy-skill.zip`):** Run the bundled zero-dependency engine directly from this skill folder without internet access in Python:
  ```bash
  python3 scripts/costanatomy_run.py analyze item_graph.json --xlsx output/item.xlsx --html output/item.html --json-out output/result.json --chat
  ```
  *(Equivalent: `PYTHONPATH=scripts python3 -m costanatomy analyze ...` from the skill folder.)*
- **Local Agent / CLI Mode (Cursor, Antigravity, Claude Code, Codex, Gemini CLI):**
  - Inside a `costanatomy` checkout, run `python3 -m costanatomy analyze ...`.
  - Outside a checkout, if `costanatomy --version` is not yet installed, install directly from GitHub (no `git` or PyPI needed):
    ```bash
    python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip
    ```
    Then run `costanatomy analyze ...` (or `python3 -m costanatomy analyze ...`).

## Core Invariants (Non-Negotiable)

1. **Direct Cost to Asker ONLY (NEVER Selling Price):**
   - `CostAnatomy` calculates the **Direct Cost** that the **Asker** (`project.asker_role`, default `"Main Contractor"`) will enter directly into their BOQ.
   - **INCLUDE** the real market margins/markups of upstream actors below the Asker **only where not already embedded in published market prices** (e.g., a specialist waterproofing, MEP, steel-fabrication, or curtain-wall subcontractor's package markup on bare materials + crew, or a raw-quarry-to-batching conversion stage — **NEVER** double-stack dealer margins on top of already-published manufacturer, distributor, or ready-mix price lists!).
   - **STRICTLY EXCLUDE** the **Asker's own Overhead & Profit (OH&P)** and **Client Selling Price** — the Asker applies their own OH&P manually across the entire tender BOQ.
   - Keep **recoverable VAT** strictly outside Direct Cost (tracked separately as a cashflow footnote only), while retaining **non-recoverable / non-creditable tax** inside Direct Cost.
2. **Single-Item Deep Dissection (`v0.0.1`):** Focus deeply on **one** construction item per session (`project.optional_quoted_unit_price` allowed for single-quote sanity check).
3. **Zero Hardcoding — Live Web Research Only:** NEVER rely on static/hardcoded country tax rates, customs duties, wages, freight rates, or commodity prices. Dynamically research live market data for the exact country, city, currency, and current date requested by the engineer.
4. **Smart Adaptive + Mandatory Approval Gate (NEVER Run Blindly):** Present a concise **Proposed Analysis Plan** to the engineer and **WAIT for explicit approval (`Approve`)** before executing live research & engine runs.
5. **Hard Math Lock Gate (Zero Mental Math):** Serialize raw researched values directly into the Cost Graph JSON (`quantity_per_unit`, `conversion_multiplier`, `commercial_discount_pct`, `includes_tax_pct`, `tax_recoverable`, `losses_pct`, `delivery_basis`, `source_tier`, `optional_market_reference_range`) and execute the zero-dependency Python engine (`costanatomy analyze ...` / `python3 scripts/costanatomy_run.py analyze ...`). Never pre-multiply physical shrinkage, compaction, or VAT extraction mentally!
6. **Fresh-OS / Zero-Dependency Portability:** `costanatomy` uses **100% Python 3 Standard Library** (`dependencies = []`).

---

## Step 1: Smart Intake & Mandatory Approval Gate

1. Confirm `asker_role` (default `"Main Contractor"`), recommended `depth_level` (`L1_COMMERCIAL` | `L2_INDUSTRIAL` | `L3_DEEP_RAW`), bundled BOQ ancillaries, live variables to research, and output format (`Chat-Only` | `.xlsx` | `.html` | `Both`).
2. **STOP and wait for explicit `Approve`.**

---

## Step 2: Live Web Research & Seven Universal First-Principles Cost-Engineering Guardrails

When researching and building the Cost Graph JSON, enforce these **7 Universal First-Principles Guardrails** (applicable to any country or trade):

1. **Explicit Stoichiometric `conversion_multiplier`, Specific Mass Ratios & Commercial Unit Formats:**
   - Keep `quantity_per_unit` equal to the **net geometric in-place wet/compacted design dimension** and put every physical state, consolidation, overlap, or perimeter conversion explicitly inside `conversion_multiplier`:
     - **Wet-mixed cementitious mortar, plaster, screed, or tile bedding:** enter net wet mortar volume/cement ratio in `quantity_per_unit` and set `conversion_multiplier: 1.33` (dry-to-wet void consolidation & bulking) on dry cement and sand constituents, naming `"1.33"` in `name`.
     - **Compacted granular sub-base:** enter compacted design thickness in `quantity_per_unit` and loose-to-compacted bulking (`~1.25`) in `conversion_multiplier`.
     - **Sheet/membrane overlaps & bundled perimeter upstands/skirtings:** enter net flat area (`1.0 m2` or `0.10 roll/m2`) in `quantity_per_unit` and place overlap + upstand/skirting geometric ratio (`~1.20–1.25` for membrane laps+upstands; `~1.10` for 10 cm floor skirting) in `conversion_multiplier` (or `losses_pct`).
     - **Weight-Denominated Structural Steel Items (`kg` / `ton`) — Coatings AND Bundled Sheet Cladding:**
       - *Coatings/Paints:* Multiply specific surface area (`~0.030–0.040 m²/kg` for hot-rolled structural sections) by liquid paint spread rate (`~0.12–0.15 kg/m²/coat` = `~0.004–0.016 kg_paint/kg_steel`); NEVER enter `m²/kg` directly as `kg_paint/kg_steel`!
       - *Bundled Roof/Wall Cladding Sheets (`m²/kg`):* Structural steel canopy/shed framing (columns + trusses/rafters + purlins + plates) weighs **`~22–28 kg/m²`** of plan roof area, so bundled corrugated sheet cladding per kg of structural steel is **`1 / 24 ≈ 0.038–0.046 m²/kg`** (plus sheet lap waste) — NEVER `0.15–0.25 m²/kg` (which would imply an impossible `4–6 kg/m²` structural steel frame)! Also price standard hot-rolled black steel sections/plates at wholesale mill/dealer section prices (not retail laser-cut heavy plate rates) and size transport for small `~1-ton` batches to a light 4-ton pickup/NPR truck rather than a 30-ton semi-trailer.
     - **Stick-System Curtain Wall Aluminum Framing Mass (`kg/m²`):** Slim 50–60 mm stick-system aluminum curtain walls use **`~11.0–13.5 kg/m²`** net aluminum profile weight (even on double-height `6–8 m` unbraced spans with heavy steel brackets); `>15 kg/m²` belongs to heavy unitized/double-skin facades — do not over-specify `16+ kg/m²` on a stick system, and match your market reference envelope strictly to the specified glazing (single 10 mm tempered glass vs. double-glazed DGU Low-E!).
     - **Actual Commercial Masonry Brick Dimensions vs. Textbook Nominal Sizes:** Where kiln/commercial clay bricks are physically smaller than nominal textbook `25×12×6` bricks (e.g., actual commercial format **`20×10×6 cm`**, requiring **`~68 bricks/m²`** net for a half-brick wall rather than `55/m²`), always use the **actual `20×10×6 cm` commercial unit count (`0.068` thousand/m²)** paired with the **metropolitan site-delivered factory list price** and full masonry + bundled RC lintel/wall-tie/scaffolding crew labor (`18%–28%` labor share).
2. **Delivery-Zone, Anti-Duplicate-Freight & Anti-Double-Margin Discipline (`delivery_basis`):**
   - Tag material components with `delivery_basis` (`"ex_works"` | `"quarry"` | `"regional_wholesale"` | `"fob"` | `"cif"` | `"site_delivered"`).
   - **Never Double-Count Freight on `site_delivered` Quotes:** If your material quotes (`delivery_basis: "site_delivered"`) already include supplier/dealer delivery to the project zone, **DO NOT** add a separate `logistics` delivery truck trip on top! Conversely, when using ex-quarry/ex-works prices, size discrete `lump_sum_amortized` truck trips to realistic payload (`10–18 tons/trip`) and include manual offloading (`تعتيق وتشوين`).
   - **Never Double-Stack Margins on Published Commercial Lists:** Published RMC, steel rebar, cement, ceramic, membrane, and cable bulletins already embed manufacturer/dealer margins. Apply a stage `margin` **at most once** where an upstream conversion stage or specialist subcontractor executes the trade (`4%–6%` for standard MEP cable pulling or raw-aggregate batching supply; `8%–11%` for waterproofing or structural steel fabrication packages; `14%–16%` for engineered curtain-wall facade subcontractors covering shop drawings, structural wind-load warranty, and CNC fabrication overhead — and `0%` when the Main Contractor buys published RMC/rebar/tile/brick lists and hires direct site crews).
3. **B2B Source Hierarchy, Official Price-List Bulletins vs. B2C `/product/` Webshops & Embedded VAT Stripping (`source_tier`):**
   - Tag components with `source_tier` (`"manufacturer_list"` | `"b2b_wholesale"` | `"official_bulletin"` | `"retail_b2c"` | `"subcontractor_quote"` | `"assumed"`).
   - **Official Manufacturer Price-List Tables (`/pricelist`) vs. Marked-Up B2C `/product/` E-Commerce Pages:** Never mistake a single-SKU e-commerce `/product/` retail cut-by-the-meter webshop listing (`+15%–25%` B2C cut markup!) for a manufacturer's official published price-list bulletin (`قائمة الأسعار الرسمية للمصنع` / `/pricelist`). Always search for the **official published manufacturer price-list table** (applying order-volume-sized dealer list discount `commercial_discount_pct`, e.g., `2%–4%` on small `<500 m` cut-length cable orders), OR if only a B2C `/product/` webshop listing exists, tag it `"retail_b2c"` and apply a `15%–20%` B2B wholesale trade discount.
   - **VAT-Inclusive Commercial Bulletins vs. Ex-VAT Primary Smelters/Kilns:** Published commercial bulletins for **ready-mix concrete (`RMC`)**, **deformed steel rebar**, **bagged/bulk cement**, **power cables**, **ceramic tiles**, and **waterproofing rolls** in VAT jurisdictions are **VAT-inclusive (`includes_tax_pct: 0.14` in Egypt)** — ALWAYS strip embedded VAT via `includes_tax_pct`, whereas primary aluminum smelter billets, ex-kiln clay bricks (`includes_tax_pct: 0.0`), and informal cash quarry/day-labor quotes carry `includes_tax_pct: 0.0`.
4. **Crew-Bundling, Small-Batch / Setup-Lot Amortization & Labor-Only vs. Turnkey Formwork Distinction:**
   - Use `cost_basis: "lump_sum_amortized"` (with discrete integer trip/day/lot count `1.0` or `2.0` — NEVER pre-divide `1/Q` into fractional `per_unit` quantities!) for dedicated plant, transport, testing, geotechnical, or custom-tooling setup lots — including crane shifts, concrete boom-pump minimum callouts, tipper/pickup delivery trucks, drum-mixer day rentals, shoring/excavation/piling rig mobilizations, **testing & commissioning setups** (TAB air/hydronic balancing, hydrostatic/pressure testing, system validation), and **bespoke die/perforation/tooling or mill MOQ setup charges**.
   - **Small Isolated Footing Pours (`<= 20 m³`):**
     - On **tiny plain-concrete footing pours (`~10 m³`)**, 4-sided perimeter shuttering area is `~3.0–3.5 m²/m³` (or timber depreciation + **dedicated timber formwork delivery/return shuttle truck `نقل عدة الخشب ذهاباً وإياباً`**) plus **manual cement/wood offloading (`تعتيق وتشوين`)** and a full carpentry + pouring crew day-lot (and always use current post-hike diesel prices!).
     - **NEVER Double-Count Formwork inside Concrete Labor (`مصنعية يد فقط` vs. `مصنعية بالخشب والعدة`):** When you itemize timber shuttering depreciation (`شدة خشبية`) and vibrators/pumps as separate components on reinforced concrete footings, price human carpentry + steel-fixing + pouring crew at **labor-only (`مصنعية يد فقط`, `~650–750 EGP/m³`)**, NOT turnkey formwork-inclusive subcontractor rates (`950+ EGP/m³`), and do not stack extra equipment day-lots on top of a concrete boom-pump callout!
   - Separate mechanized equipment (helicopter power-trowels, floor saws, cranes, mixers, scaffolding, test rigs) into `"category": "equipment"` and human crew wages into `"category": "labor"`.
5. **Tax-Regime Creditability Symmetry, Domestic Reverse-Charge VAT & Implementing Ministerial Decrees:**
   - Under standard credit-invoice VAT, formal tax-invoiced inputs use `tax_recoverable: true` and final cumulative output VAT uses `recoverable: true` (informal cash quarry/day-labor inputs lacking tax invoices carry `includes_tax_pct: 0.0, tax_recoverable: false`).
   - **Domestic Reverse-Charge VAT on B2B Construction Subcontracts:** When a jurisdiction applies **Domestic Reverse-Charge VAT** on B2B construction subcontracts (e.g., UK CIS Section 55A / EU §13b) between a subcontractor and a VAT-registered `Main Contractor` (or upstream VAT-registered contractor), the subcontractor invoices **`0%` (`"pct": 0.0`) cash output VAT** — record `"tax": {"name": "Domestic Reverse Charge VAT (0% cash output VAT)", "pct": 0.0, "basis": "cumulative_cost", "recoverable": true}` while still stripping recoverable input VAT on formal taxed purchases (`tax_recoverable: true`). Conversely, packages billed directly to an end-user `Owner / Developer` (outside B2B reverse charge) carry the standard statutory output VAT rate.
   - **Transitional / Legacy Contracts & Implementing Decrees:** When a contract predates a VAT amendment and falls under a transitional/legacy non-creditable regime (`tax_recoverable: false` on formal taxed inputs, `recoverable: false` on output tax), search explicitly for the **Implementing Ministerial Decree / Executive Circular (`القرار الوزاري / التعليمات التنفيذية`)**, verify the exact **composite statutory formula** (e.g., *standard VAT rate $\times$ statutory deemed taxable value ratio*, preserving exact decimal precision like `0.0504` for `5.04%`), and cite the exact Decree number in `tax.name`.
6. **Macro-Shock Cutoff & STRICT ZERO-STALE (`<=45`-Day) Volatility Freshness:**
   - First search for the latest fuel/diesel (e.g. `22.50 EGP/L` in Dec 2026, never stale `17.50`!), industrial energy, tariff, or FX shock prior to `project.analysis_date`.
   - Every single non-statutory component MUST use a verified current quote with `as_of` **within `<= 45` days** of `project.analysis_date` (`ZERO` `STALE_VOLATILE_SOURCE` warnings!).
7. **Domestic Local-Currency Primary Producers vs. Truly Imported FX Inputs:**
   - Keep **domestically produced primary metals/materials** sold on local-currency ex-warehouse bulletins (domestic primary aluminum smelter billets, domestic extrusion/coating, local steel & glass) in the **local target currency**.
   - Keep **genuinely imported / foreign-currency-indexed components** (imported heavy facade brackets/anchors, structural silicones, EPDM gaskets) in their native foreign currency (`"USD"` or `"EUR"`, targeting realistic `22%–38%` FX share on stick curtain walls) with a verified live rate in `fx_rates`.

### Canonical Cost Graph JSON Schema (`schema_version: "1.0"`)

Always populate `project.optional_market_reference_range` (mandatory for AACE RP 110R-20 triangulation!) and emit a DAG of `stages[]` using fractional decimal percentages (`0.14` for `14%`, **never** `14.0`), `"loss_mode": "compounding"`, and explicit `conversion_multiplier`:

```json
{
  "schema_version": "1.0",
  "project": {
    "item_name": "...",
    "asker_role": "Main Contractor",
    "item_unit": "m2",
    "analysis_quantity": 100.0,
    "location": "New Cairo, Egypt",
    "target_currency": "EGP",
    "analysis_date": "2026-12-21",
    "depth_level": "L2_INDUSTRIAL",
    "specification_summary": "Detailed BOQ scope, bundled ancillaries, and execution conditions.",
    "optional_quoted_unit_price": 1020.0,
    "optional_market_reference_range": {
      "low": 850.0,
      "high": 1150.0,
      "as_of": "2026-12-21",
      "source_url": "https://...",
      "notes": "Ex-VAT & Ex-Main Contractor OH&P scope-matched Direct Cost band"
    }
  },
  "fx_rates": {"USD": {"rate": 53.92, "source_url": "https://...", "as_of": "2026-12-21"}},
  "stages": [
    {
      "id": "s1_supply",
      "name": "Upstream Material Supply & Customs",
      "actor": "Authorized Distributor",
      "stage_type": "intermediary",
      "depends_on": [],
      "loss_rate": 0.0,
      "components": [
        {
          "id": "c1_primary",
          "name": "Primary Material",
          "category": "material",
          "cost_basis": "per_unit",
          "quantity_per_unit": 1.0,
          "conversion_multiplier": 1.0,
          "unit": "m2",
          "unit_cost": 900.0,
          "currency": "EGP",
          "commercial_discount_pct": 0.02,
          "includes_tax_pct": 0.14,
          "tax_recoverable": true,
          "losses_pct": [0.05],
          "loss_mode": "compounding",
          "delivery_basis": "site_delivered",
          "source_tier": "manufacturer_list",
          "confidence": "verified_quote",
          "source_url": "https://...",
          "as_of": "2026-12-21",
          "notes": "Official bulletin price less 2% B2B trade discount"
        }
      ],
      "percentage_adders": [
        {
          "name": "Import Customs Duty",
          "pct": 0.0,
          "basis": "stage_direct",
          "confidence": "official_index",
          "source_url": "https://...",
          "as_of": "2026-12-21"
        }
      ]
    },
    {
      "id": "s2_site_execution",
      "name": "Specialist Execution & Statutory Output VAT",
      "actor": "Specialist Subcontractor",
      "stage_type": "site_execution",
      "depends_on": ["s1_supply"],
      "components": [],
      "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.10, "confidence": "benchmark"},
      "tax": {"name": "Statutory Output VAT (14%)", "pct": 0.14, "basis": "cumulative_cost", "recoverable": true, "confidence": "official_index"}
    }
  ]
}
```

#### Strict Enum & Field Reference (Validated by `costanatomy/engine.py`)
- **`component.category`** (strict enum — unlisted strings raise `ValidationError`): `"material"` | `"labor"` | `"equipment"` | `"logistics"` | `"energy"` | `"consumable"` | `"subcontract"` | `"other"`.
- **`confidence`** (strict enum on components, adders, margin, tax): `"verified_quote"` | `"official_index"` | `"benchmark"` | `"assumed"` (`"verified_quote"` and `"official_index"` count as grounded data toward AACE Class 1–2).
- **`component.cost_basis`**: `"per_unit"` | `"lump_sum_amortized"`.
- **`component.delivery_basis`**: `"ex_works"` | `"quarry"` | `"regional_wholesale"` | `"fob"` | `"cif"` | `"site_delivered"`.
- **`component.source_tier`**: `"manufacturer_list"` | `"b2b_wholesale"` | `"official_bulletin"` | `"retail_b2c"` | `"subcontractor_quote"` | `"assumed"`.
- **`loss_mode`** (root, stage, or component): `"compounding"` (`1 / (1 - w)`, default) | `"additive"` (`1 + sum(w)`). Stage-level `loss_rate` or `losses_pct` is automatically inherited by `per_unit` `"material"` / `"consumable"` components when component-level `losses_pct` is omitted.
- **`stage.stage_type`**: `"raw_material"` | `"manufacturing"` | `"forming"` | `"intermediary"` | `"logistics"` | `"customs"` | `"fabrication"` | `"site_execution"`.
- **`margin.mode`**: `"markup"` (`base * pct`) | `"margin"` (`base / (1 - pct) - base`).
- **`basis`** (shared by `percentage_adders[]`, `margin`, and `tax`): `"stage_direct"` | `"stage_total"` | `"cumulative_cost"` (in branched DAGs, any stage using `"cumulative_cost"` must topologically dominate all non-descendant stages).

---

## Step 2.5: Mandatory Cold-Eye Self-Audit Loop (Before Delivery)

**NEVER deliver a first-draft Cost Graph blindly.** Before finalizing:
1. Research a **scope-matched** independent top-down market Direct-Cost unit-rate range (matching exact single- vs. double-glazing, bundled BOQ ancillaries, and small-batch mobilization, while **excluding** Main Contractor OH&P and recoverable 14% VAT!) and populate `project.optional_market_reference_range`.
2. Run the CostAnatomy `analyze` command and inspect `market_reconciliation`, `ratio_to_driver`, and `diagnostics`.
3. Resolve **every** actionable warning before delivery (your final graph MUST have **ZERO** actionable `CHECK` / `WARNING` diagnostics, leaving only informational structural notices such as `NON_RECOVERABLE_TAX_LEAKAGE`, `SMALL_BATCH_FIXED_COST_DOMINANCE`, or `HIGH_FX_EXPOSURE` when physically inherent):
   - `MISSING_STATUTORY_OUTPUT_TAX_CHECK`: ALWAYS attach the statutory output `tax` object on the final cumulative stage (`recoverable: true` with the standard VAT rate, `recoverable: true` with `pct: 0.0` for B2B Domestic Reverse-Charge VAT subcontracts or 0%-VAT jurisdictions, or `recoverable: false` for non-creditable legacy/schedule/sales tax)!
   - `MISSING_MARKET_TRIANGULATION_RANGE`: ALWAYS populate `project.optional_market_reference_range`!
   - `STALE_VOLATILE_SOURCE`: MUST be **eliminated (`0` occurrences)** using `<=45`-day quotes!
   - `FORMAL_BULK_MISSING_VAT_STRIP_CHECK` / `RETAIL_B2C_MISSING_EMBEDDED_TAX_STRIP` / `PRIMARY_SMELTER_OR_KILN_FALSE_VAT_STRIP_CHECK`: strip embedded VAT (`includes_tax_pct: 0.14`) on VAT-inclusive RMC, steel rebar, cement, cable, tile, and membrane bulletins!
   - `ECOMMERCE_PRODUCT_PAGE_AS_LIST_PRICE_CHECK`: switch from marked-up B2C `/product/` webshop SKU pages to the manufacturer's official published price-list table (`قائمة الأسعار الرسمية` / `/pricelist` with `2%–4%` list discount on `<500 m` cables, or B2B distributor pallet pricing on rolls), or apply a `15%–20%` B2B trade discount off the B2C `/product/` retail price!
   - `SMALL_POUR_MISSING_LUMP_SUM_MOBILIZATION_CHECK`: on small concrete pours (`<= 25 m³`), model discrete `cost_basis: "lump_sum_amortized"` full-load truck/formwork-shuttle trips, mixer/boom-pump callouts, and 4-sided isolated footing perimeter shuttering (`~3.0–3.5 m²/m³`)!
   - `SHEET_MEMBRANE_DOUBLE_OVERLAP_CHECK` / `SHEET_MEMBRANE_UNDER_LAP_CHECK`: never under-count (`<0.118`) or double-count (`>0.123`) roll overlap in both `quantity_per_unit` (`0.111`) and `losses_pct` (`10%+`) — enter `0.10` roll/m² flat geometric ratio with `conversion_multiplier: 1.18–1.22` (`gross <= 0.122` rolls/m²)!
   - `SITE_DELIVERED_DUPLICATE_FREIGHT_WARNING`: remove duplicate `logistics` delivery trips when all materials are already `site_delivered`!
   - `STACKED_MULTI_STAGE_MARGINS_WARNING`: remove duplicate dealer markups on published commercial lists!
   - `FORMWORK_AND_TURNKEY_LABOR_OVERLAP_CHECK`: switch concrete crew to labor-only (`مصنعية يد فقط`) when formwork timber & plant are itemized separately!
   - `WEIGHT_BASIS_COATING_SPREAD_CHECK` / `WEIGHT_BASIS_CLADDING_AREA_RATIO_CHECK` / `CURTAIN_WALL_ALUMINUM_MASS_CHECK`: fix specific-area (`~0.038–0.046 m²/kg` roof sheet on steel canopy; `~0.004–0.016 kg/kg` paint) or stick-facade mass (`11–13.5 kg/m²` aluminum)!
   - `NOMINAL_VS_COMMERCIAL_BRICK_FORMAT_CHECK` / `MANUAL_MASONRY_LOW_LABOR_SHARE_CHECK`: use actual shrunk commercial brick format (`20×10×6 cm` = `68 bricks/m²` or `0.068 thousand/m²`, naming `20×10×6` explicitly, NOT nominal `24×11×6` / `25×12×6` `55–57/m²`) and full masonry + bundled lintel/tie/hoisting labor (`18%–28%` labor share)!
   - `BUNDLED_SKIRTING_GROSS_AREA_CHECK`: when flooring bundles perimeter skirting (`وزرات محملة`), set `conversion_multiplier: 1.10` (`+10%` room perimeter skirting) plus `5%–6%` laser-cut & skirting rip-cutting waste (`gross_qty_per_unit >= 1.15 m²/m²`)!
   - `STATUTORY_TAX_MISSING_DECREE_CITATION` / `ROUNDED_TRANSITIONAL_TAX_CHECK`: cite the exact Implementing Ministerial Decree / Law number in `tax.name` (e.g., `Ministerial Decree No. 418 of 2025`) with exact composite decimal precision (`0.0504`)!
   - `SPECIALIST_TRADE_ZERO_SUBCONTRACTOR_MARGIN_CHECK`: include a single specialist subcontractor stage `margin` (`~10%` on warranty torch-membrane + flood test; `~14%` on engineered stick curtain-wall facade packages, naming the exact architectural profile series in the profile/extrusion component `name`) when `asker_role` is `"Main Contractor"`!
   - `HIGH_ASSUMED_COST_SHARE_WARNING`: keep `'assumed'` cost share `<= 25%` (AACE Class 1–3) by grounding major workmanship/equipment/haulage rates in verified B2B market benchmarks!
   - `IMPLICIT_DRY_MORTAR_SHRINKAGE` / `PRE_DIVIDED_FIXED_CALLOUT_WARNING` / `SMALL_BATCH_FRACTIONAL_HAULAGE_CHECK`: resolve physical/lump-sum structure!
   - `MARKET_ENVELOPE_DIVERGENCE`: reconcile bottom-up inputs until Direct Cost sits cleanly inside the scope-matched market reality band.

---

## Step 3: Deterministic Python Execution & Delivery

```bash
# Installed CLI / local repository mode (use `python3 scripts/costanatomy_run.py` in bundled skill mode):
python3 -m costanatomy analyze item_graph.json \
  --xlsx output/item_costanatomy.xlsx \
  --html output/item_costanatomy.html \
  --json-out output/item_result.json \
  --chat

# Optional flags & live FX reference helper (internet-enabled local environments):
#   --no-sensitivity                         Skip ±10%/+20% Tornado sensitivity pass
#   python3 -m costanatomy fx --base USD --target EGP
#   python3 -m costanatomy --version
```

Report strictly the verified numbers returned by Python: Direct Cost to Asker + AACE Confidence Band, Independent Market Reality Triangulation & Cold-Eye Diagnostics, Upstream Margins Embedded in Direct Cost, End-to-End Waterfall, and Top Sensitivity Drivers.
