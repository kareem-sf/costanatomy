---
name: costanatomy
description: Dissect construction BOQ items from raw materials to Direct Cost using live web research, Cold-Eye validation, and a zero-dependency Python engine.
---

# CostAnatomy (`v0.0.1`)

CostAnatomy (`v0.0.1`) is a first-principles construction Direct Cost dissection workflow backed by a zero-dependency Python 3 Standard Library engine.

## Runtime

CostAnatomy has zero external runtime dependencies (`dependencies = []`, Python 3.10+ stdlib only) and runs in two modes:

1. Bundled offline skill mode (ChatGPT, Claude, Gemini via `costanatomy-skill.zip`). Run the bundled engine directly from the skill folder with no Python network access:
   ```bash
   python3 scripts/costanatomy_run.py analyze item_graph.json \
     --xlsx output/item.xlsx \
     --html output/item.html \
     --json-out output/result.json \
     --chat
   ```
   Equivalent from the skill folder: `PYTHONPATH=scripts python3 -m costanatomy analyze ...`.

2. Local agent or CLI mode (Cursor, Antigravity, Claude Code, Codex, Gemini CLI). Inside a `costanatomy` checkout, run `python3 -m costanatomy analyze ...`. Outside a checkout, if `costanatomy --version` is not installed, install directly from GitHub without `git` or PyPI:
   ```bash
   python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip
   ```
   Then run `costanatomy analyze ...` (or `python3 -m costanatomy analyze ...`).

## Core rules

1. Direct Cost to Asker only. Compute the Direct Cost that the Asker (`project.asker_role`, default `"Main Contractor"`) enters directly into the BOQ. Include real market margins of upstream actors below the Asker only where they are not already embedded in published market prices (for example, a specialist waterproofing, MEP, steel-fabrication, or curtain-wall subcontractor package markup on bare materials and crew, or a raw-quarry-to-batching conversion stage). Never double-stack dealer margins on top of published manufacturer, distributor, or ready-mix price lists. Exclude the Asker's own Overhead & Profit (OH&P) and client selling price; the Asker applies OH&P across the full tender BOQ. Keep recoverable VAT outside Direct Cost (tracked only as a cashflow footnote) and retain non-recoverable or non-creditable tax inside Direct Cost.
2. Single-item scope (`v0.0.1`). Dissect one construction item per session. You may include `project.optional_quoted_unit_price` for a single-quote sanity check.
3. Zero Hardcoding. Never use static or hardcoded country tax rates, customs duties, wages, freight rates, or commodity prices. Research live market data on the web for the requested country, city, currency, and analysis date.
4. Approval gate. Confirm the Proposed Analysis Plan in Step 1 and wait for explicit `Approve` before starting live web research or running the engine.
5. Hard Math Lock. Never perform waterfall arithmetic, physical shrinkage, compaction, or VAT extraction mentally. Serialize raw researched values into the Cost Graph JSON and run the Python engine.

## Step 1: Intake and approval gate

Present a short Proposed Analysis Plan confirming `asker_role` (default `"Main Contractor"`), recommended `depth_level` (`L1_COMMERCIAL`, `L2_INDUSTRIAL`, or `L3_DEEP_RAW`), upstream supply-chain stages and bundled BOQ ancillaries, live variables to research, and output format (`Chat-Only`, `.xlsx`, `.html`, or `Both`; `.html` produces an interactive offline report with warm editorial styling). Stop and wait for explicit `Approve`.

## Step 2: Live research and cost-engineering guardrails

Enforce these seven universal first-principles guardrails across every country and trade when researching prices and building the Cost Graph JSON.

### 1. Stoichiometry, `conversion_multiplier`, mass ratios, and brick formats

Keep `quantity_per_unit` equal to the net geometric in-place wet or compacted design dimension, and put every physical state, consolidation, overlap, or perimeter conversion explicitly in `conversion_multiplier`:

- Wet-mixed cementitious mortar, plaster, screed, or tile bedding: enter net wet mortar volume or cement ratio in `quantity_per_unit`, set `conversion_multiplier: 1.33` (dry-to-wet void consolidation and bulking) on dry cement and sand constituents, and include `"1.33"` in the component `name`.
- Compacted granular sub-base: enter compacted design thickness in `quantity_per_unit` and loose-to-compacted bulking (`~1.25`) in `conversion_multiplier`.
- Sheet or membrane overlaps and bundled perimeter upstands or skirtings: enter net flat area (`1.0 m2` or `0.10 roll/m2`) in `quantity_per_unit` and put the overlap plus upstand or skirting ratio (`~1.20-1.25` for membrane laps and upstands; `~1.10` for 10 cm floor skirting) in `conversion_multiplier` (or `losses_pct`).
- Weight-denominated structural steel items (`kg` or `ton`), coatings, and bundled sheet cladding:
  - Coatings and paints: multiply specific surface area (`~0.030-0.040 m²/kg` for hot-rolled structural sections) by liquid paint spread rate (`~0.12-0.15 kg/m²/coat`, giving `~0.004-0.016 kg_paint/kg_steel`). Never enter `m²/kg` directly as `kg_paint/kg_steel`.
  - Bundled roof or wall cladding sheets (`m²/kg`): structural steel canopy or shed framing (columns, trusses or rafters, purlins, plates) weighs `~22-28 kg/m²` of plan roof area, so bundled corrugated sheet cladding per kg of structural steel is `1 / 24 ≈ 0.038-0.046 m²/kg` (plus sheet lap waste), never `0.15-0.25 m²/kg` (which implies an impossible `4-6 kg/m²` structural steel frame). Price standard hot-rolled black steel sections and plates at wholesale mill or dealer section prices rather than retail laser-cut heavy plate rates, and size transport for small `~1-ton` batches to a light 4-ton pickup/NPR truck rather than a 30-ton semi-trailer.
- Stick-system curtain wall aluminum framing mass (`kg/m²`): slim 50-60 mm stick-system aluminum curtain walls use `~11.0-13.5 kg/m²` net aluminum profile weight (even on double-height `6-8 m` unbraced spans with heavy steel brackets). Masses `>15 kg/m²` belong to heavy unitized or double-skin facades; do not over-specify `16+ kg/m²` on a stick system, and match the market reference envelope to the specified glazing (single 10 mm tempered glass vs. double-glazed DGU Low-E).
- Commercial masonry brick dimensions vs. textbook nominal sizes: where kiln or commercial clay bricks are physically smaller than nominal textbook `25×12×6 cm` bricks (for example, actual commercial format `20×10×6 cm`, requiring `~68 bricks/m²` net for a half-brick wall rather than `55/m²`), use the actual `20×10×6 cm` commercial unit count (`0.068` thousand/m²) paired with the metropolitan site-delivered factory list price and full masonry plus bundled RC lintel, wall-tie, and scaffolding crew labor (`18%-28%` labor share).

### 2. Delivery basis, anti-duplicate freight, and anti-double-margin

Tag material components with `delivery_basis` (`"ex_works"`, `"quarry"`, `"regional_wholesale"`, `"fob"`, `"cif"`, or `"site_delivered"`).

- Anti-duplicate freight: if material quotes (`delivery_basis: "site_delivered"`) already include supplier or dealer delivery to the project zone, do not add a separate `logistics` delivery truck trip on top. When using ex-quarry or ex-works prices, size discrete `lump_sum_amortized` truck trips to realistic payload (`10-18 tons/trip`) and include manual offloading (`تعتيق وتشوين`).
- Anti-double-margin: published RMC, steel rebar, cement, ceramic, membrane, and cable bulletins already embed manufacturer and dealer margins. Apply a stage `margin` at most once where an upstream conversion stage or specialist subcontractor executes the trade (`4%-6%` for standard MEP cable pulling or raw-aggregate batching supply; `8%-11%` for waterproofing or structural steel fabrication packages; `14%-16%` for engineered curtain-wall facade subcontractors covering shop drawings, structural wind-load warranty, and CNC fabrication overhead; `0%` when the Main Contractor buys published RMC, rebar, tile, or brick lists and hires direct site crews).

### 3. B2B `source_tier`, official price lists vs. B2C webshops, and VAT stripping

Tag components with `source_tier` (`"manufacturer_list"`, `"b2b_wholesale"`, `"official_bulletin"`, `"retail_b2c"`, `"subcontractor_quote"`, or `"assumed"`).

- Official manufacturer price lists (`/pricelist`) vs. marked-up B2C `/product/` webshops: do not mistake a single-SKU e-commerce `/product/` retail cut-by-the-meter listing (`+15%-25%` B2C cut markup) for a manufacturer's official published price-list bulletin (`قائمة الأسعار الرسمية للمصنع` or `/pricelist`). Search for the official published manufacturer price-list table and apply an order-volume dealer list discount (`commercial_discount_pct`, such as `2%-4%` on small `<500 m` cut-length cable orders). If only a B2C `/product/` listing exists, tag it `"retail_b2c"` and apply a `15%-20%` B2B wholesale trade discount.
- VAT-inclusive commercial bulletins vs. ex-VAT primary smelters and kilns: published commercial bulletins for ready-mix concrete (`RMC`), deformed steel rebar, bagged or bulk cement, power cables, ceramic tiles, and waterproofing rolls in VAT jurisdictions are VAT-inclusive (`includes_tax_pct: 0.14` in Egypt). Always strip embedded VAT via `includes_tax_pct`. Primary aluminum smelter billets, ex-kiln clay bricks (`includes_tax_pct: 0.0`), and informal cash quarry or day-labor quotes are ex-VAT and carry `includes_tax_pct: 0.0`.

### 4. Crew bundling, `lump_sum_amortized` setups, and labor-only vs. turnkey formwork

- Use `cost_basis: "lump_sum_amortized"` with discrete integer trip, day, or lot counts (`1.0`, `2.0`, etc.; never pre-divide `1/Q` into fractional `per_unit` quantities) for dedicated plant, transport, testing, geotechnical, or custom-tooling setup lots. This covers crane shifts, concrete boom-pump minimum callouts, tipper or pickup delivery trucks, drum-mixer day rentals, shoring/excavation/piling rig mobilizations, testing and commissioning setups (TAB air/hydronic balancing, hydrostatic or pressure testing, system validation), and bespoke die/perforation/tooling or mill MOQ setup charges.
- Small isolated footing pours (`<= 20 m³`): on small plain-concrete footing pours (`~10 m³`), 4-sided perimeter shuttering area is `~3.0-3.5 m²/m³` (or timber depreciation plus a dedicated timber formwork delivery and return shuttle truck, `نقل عدة الخشب ذهاباً وإياباً`), plus manual cement and wood offloading (`تعتيق وتشوين`) and a full carpentry and pouring crew day-lot priced with current post-hike diesel rates.
- Labor-only vs. turnkey formwork (`مصنعية يد فقط` vs. `مصنعية بالخشب والعدة`): when timber shuttering depreciation (`شدة خشبية`) and vibrators or pumps are itemized as separate components on reinforced concrete footings, price human carpentry, steel-fixing, and pouring crews at labor-only (`مصنعية يد فقط`, `~650-750 EGP/m³`), not turnkey formwork-inclusive subcontractor rates (`950+ EGP/m³`), and do not stack extra equipment day-lots on top of a concrete boom-pump callout.
- Put mechanized equipment (helicopter power-trowels, floor saws, cranes, mixers, scaffolding, test rigs) in `"category": "equipment"` and human crew wages in `"category": "labor"`.

### 5. Tax creditability symmetry, Domestic Reverse-Charge VAT, and implementing decrees

- Under standard credit-invoice VAT, formal tax-invoiced inputs use `tax_recoverable: true` and final cumulative output VAT uses `recoverable: true`. Informal cash quarry or day-labor inputs lacking tax invoices carry `includes_tax_pct: 0.0` and `tax_recoverable: false`.
- Domestic Reverse-Charge VAT on B2B construction subcontracts: when a jurisdiction applies Domestic Reverse-Charge VAT on B2B construction subcontracts (such as UK CIS Section 55A or EU §13b) between a subcontractor and a VAT-registered `Main Contractor` (or upstream VAT-registered contractor), the subcontractor invoices `0%` (`"pct": 0.0`) cash output VAT. Record `"tax": {"name": "Domestic Reverse Charge VAT (0% cash output VAT)", "pct": 0.0, "basis": "cumulative_cost", "recoverable": true}` while still stripping recoverable input VAT on formal taxed purchases (`tax_recoverable: true`). Packages billed directly to an end-user `Owner / Developer` (outside B2B reverse charge) carry the standard statutory output VAT rate.
- Transitional or legacy contracts and implementing decrees: when a contract predates a VAT amendment and falls under a transitional or legacy non-creditable regime (`tax_recoverable: false` on formal taxed inputs, `recoverable: false` on output tax), search explicitly for the Implementing Ministerial Decree or Executive Circular (`القرار الوزاري / التعليمات التنفيذية`), verify the exact composite statutory formula (standard VAT rate multiplied by the statutory deemed taxable value ratio, preserving exact decimal precision such as `0.0504` for `5.04%`), and cite the exact decree number in `tax.name`.

### 6. Macro-shock cutoff and 45-day quote freshness

- First check for the latest fuel or diesel rate (for example, `22.50 EGP/L` in Dec 2026 rather than stale `17.50`), industrial energy tariff, customs duty, or FX change prior to `project.analysis_date`.
- Every non-statutory component must use a verified current quote with `as_of` within `<= 45` days of `project.analysis_date` (zero `STALE_VOLATILE_SOURCE` warnings).

### 7. Domestic local-currency producers vs. imported FX inputs

- Keep domestically produced primary metals and materials sold on local-currency ex-warehouse bulletins (domestic primary aluminum smelter billets, domestic extrusion and coating, local steel and glass) in the local target currency.
- Keep genuinely imported or foreign-currency-indexed components (imported heavy facade brackets and anchors, structural silicones, EPDM gaskets) in their native foreign currency (`"USD"` or `"EUR"`, targeting a realistic `22%-38%` FX share on stick curtain walls) with a verified live rate in `fx_rates`.

### Canonical Cost Graph JSON schema (`schema_version: "1.0"`)

Always populate `project.optional_market_reference_range` (required for AACE RP 110R-20 triangulation) and emit a DAG of `stages[]` using fractional decimal percentages (`0.14` for `14%`, never `14.0`), `"loss_mode": "compounding"`, and explicit `conversion_multiplier`:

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

### Strict enum and field reference

Validated by `costanatomy/engine.py`:

- `component.category` (strict enum; unlisted strings raise `ValidationError`): `"material"` | `"labor"` | `"equipment"` | `"logistics"` | `"energy"` | `"consumable"` | `"subcontract"` | `"other"`.
- `confidence` (strict enum on components, adders, margin, tax): `"verified_quote"` | `"official_index"` | `"benchmark"` | `"assumed"`. Both `"verified_quote"` and `"official_index"` count as grounded data toward AACE Class 1-2.
- `component.cost_basis`: `"per_unit"` | `"lump_sum_amortized"`.
- `component.delivery_basis`: `"ex_works"` | `"quarry"` | `"regional_wholesale"` | `"fob"` | `"cif"` | `"site_delivered"`.
- `component.source_tier`: `"manufacturer_list"` | `"b2b_wholesale"` | `"official_bulletin"` | `"retail_b2c"` | `"subcontractor_quote"` | `"assumed"`.
- `loss_mode` (root, stage, or component): `"compounding"` (`1 / (1 - w)`, default) | `"additive"` (`1 + sum(w)`). Stage-level `loss_rate` or `losses_pct` is inherited by `per_unit` `"material"` and `"consumable"` components when component-level `losses_pct` is omitted.
- `stage.stage_type`: `"raw_material"` | `"manufacturing"` | `"forming"` | `"intermediary"` | `"logistics"` | `"customs"` | `"fabrication"` | `"site_execution"`.
- `margin.mode`: `"markup"` (`base * pct`) | `"margin"` (`base / (1 - pct) - base`).
- `basis` (shared by `percentage_adders[]`, `margin`, and `tax`): `"stage_direct"` | `"stage_total"` | `"cumulative_cost"`. In branched DAGs, any stage using `"cumulative_cost"` must topologically dominate all non-descendant stages.

## Step 2.5: Cold-Eye self-audit

Never deliver a first-draft Cost Graph blindly. Before finalizing:

1. Research a scope-matched independent top-down market Direct-Cost unit-rate range (matching exact single- vs. double-glazing, bundled BOQ ancillaries, and small-batch mobilization, while excluding Main Contractor OH&P and recoverable 14% VAT) and populate `project.optional_market_reference_range`.
2. Run the CostAnatomy `analyze` command and inspect `market_reconciliation`, `ratio_to_driver`, and `diagnostics`.
3. Resolve every actionable `CHECK` or `WARNING` diagnostic before delivery, leaving only informational structural notices (`NON_RECOVERABLE_TAX_LEAKAGE`, `SMALL_BATCH_FIXED_COST_DOMINANCE`, or `HIGH_FX_EXPOSURE`) when physically inherent:
   - `MISSING_STATUTORY_OUTPUT_TAX_CHECK`: attach the statutory output `tax` object on the final cumulative stage (`recoverable: true` with the standard VAT rate, `recoverable: true` with `pct: 0.0` for B2B Domestic Reverse-Charge VAT subcontracts or 0%-VAT jurisdictions, or `recoverable: false` for non-creditable legacy/schedule/sales tax).
   - `MISSING_MARKET_TRIANGULATION_RANGE`: populate `project.optional_market_reference_range`.
   - `STALE_VOLATILE_SOURCE`: eliminate all occurrences using `<= 45`-day quotes.
   - `FORMAL_BULK_MISSING_VAT_STRIP_CHECK` / `RETAIL_B2C_MISSING_EMBEDDED_TAX_STRIP` / `PRIMARY_SMELTER_OR_KILN_FALSE_VAT_STRIP_CHECK`: strip embedded VAT (`includes_tax_pct: 0.14`) on VAT-inclusive RMC, steel rebar, cement, cable, tile, and membrane bulletins, and keep ex-VAT smelters and kilns at `0.0`.
   - `ECOMMERCE_PRODUCT_PAGE_AS_LIST_PRICE_CHECK`: switch from marked-up B2C `/product/` webshop SKU pages to the manufacturer's official published price-list table (`قائمة الأسعار الرسمية` or `/pricelist`, with `2%-4%` list discount on `<500 m` cables or B2B distributor pallet pricing on rolls), or apply a `15%-20%` B2B trade discount off the B2C `/product/` retail price.
   - `SMALL_POUR_MISSING_LUMP_SUM_MOBILIZATION_CHECK`: on small concrete pours (`<= 25 m³`), model discrete `cost_basis: "lump_sum_amortized"` full-load truck and formwork-shuttle trips, mixer or boom-pump callouts, and 4-sided isolated footing perimeter shuttering (`~3.0-3.5 m²/m³`).
   - `SHEET_MEMBRANE_DOUBLE_OVERLAP_CHECK` / `SHEET_MEMBRANE_UNDER_LAP_CHECK`: avoid under-counting (`<0.118`) or double-counting (`>0.123`) roll overlap in both `quantity_per_unit` (`0.111`) and `losses_pct` (`10%+`). Enter `0.10` roll/m² flat geometric ratio with `conversion_multiplier: 1.18-1.22` (`gross <= 0.122` rolls/m²).
   - `SITE_DELIVERED_DUPLICATE_FREIGHT_WARNING`: remove duplicate `logistics` delivery trips when all materials are already `site_delivered`.
   - `STACKED_MULTI_STAGE_MARGINS_WARNING`: remove duplicate dealer markups on published commercial lists.
   - `FORMWORK_AND_TURNKEY_LABOR_OVERLAP_CHECK`: switch concrete crew pricing to labor-only (`مصنعية يد فقط`) when formwork timber and plant are itemized separately.
   - `WEIGHT_BASIS_COATING_SPREAD_CHECK` / `WEIGHT_BASIS_CLADDING_AREA_RATIO_CHECK` / `CURTAIN_WALL_ALUMINUM_MASS_CHECK`: fix specific-area (`~0.038-0.046 m²/kg` roof sheet on a steel canopy; `~0.004-0.016 kg/kg` paint) or stick-facade aluminum mass (`11-13.5 kg/m²`).
   - `NOMINAL_VS_COMMERCIAL_BRICK_FORMAT_CHECK` / `MANUAL_MASONRY_LOW_LABOR_SHARE_CHECK`: use actual shrunk commercial brick format (`20×10×6 cm` = `68 bricks/m²` or `0.068 thousand/m²`, naming `20×10×6` explicitly rather than nominal `24×11×6` / `25×12×6` `55-57/m²`) and full masonry plus bundled lintel, tie, and hoisting labor (`18%-28%` labor share).
   - `BUNDLED_SKIRTING_GROSS_AREA_CHECK`: when flooring bundles perimeter skirting (`وزرات محملة`), set `conversion_multiplier: 1.10` (`+10%` room perimeter skirting) plus `5%-6%` laser-cut and skirting rip-cutting waste (`gross_qty_per_unit >= 1.15 m²/m²`).
   - `STATUTORY_TAX_MISSING_DECREE_CITATION` / `ROUNDED_TRANSITIONAL_TAX_CHECK`: cite the exact Implementing Ministerial Decree or Law number in `tax.name` (for example, `Ministerial Decree No. 418 of 2025`) with exact composite decimal precision (`0.0504`).
   - `SPECIALIST_TRADE_ZERO_SUBCONTRACTOR_MARGIN_CHECK`: include a single specialist subcontractor stage `margin` (`~10%` on warranty torch-membrane and flood test; `~14%` on engineered stick curtain-wall facade packages, naming the exact architectural profile series in the profile/extrusion component `name`) when `asker_role` is `"Main Contractor"`.
   - `HIGH_ASSUMED_COST_SHARE_WARNING`: keep `'assumed'` cost share `<= 25%` (AACE Class 1-3) by grounding major workmanship, equipment, and haulage rates in verified B2B market benchmarks.
   - `IMPLICIT_DRY_MORTAR_SHRINKAGE` / `PRE_DIVIDED_FIXED_CALLOUT_WARNING` / `SMALL_BATCH_FRACTIONAL_HAULAGE_CHECK`: fix physical conversion or lump-sum structure.
   - `MARKET_ENVELOPE_DIVERGENCE`: reconcile bottom-up inputs until Direct Cost sits cleanly inside the scope-matched market reality band.

## Step 3: Deterministic execution and delivery

```bash
# Installed CLI or local checkout (use `python3 scripts/costanatomy_run.py` in bundled skill mode):
python3 -m costanatomy analyze item_graph.json \
  --xlsx output/item_costanatomy.xlsx \
  --html output/item_costanatomy.html \
  --json-out output/item_result.json \
  --chat

# Optional flags and live FX helper (internet-enabled local environments):
#   --no-sensitivity                         Skip ±10%/+20% Tornado sensitivity pass
#   python3 -m costanatomy fx --base USD --target EGP
#   python3 -m costanatomy --version
```

Report only the verified numbers returned by Python: Direct Cost to Asker and AACE confidence band, independent market reality triangulation and Cold-Eye diagnostics, upstream margins embedded in Direct Cost, end-to-end waterfall, and top sensitivity drivers.
