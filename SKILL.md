---
name: costanatomy
description: Dissect construction BOQ items from primary inputs to Direct Cost via Market Price Survey, first-principles Rate Build-Up, and a zero-dependency Python engine.
---

# CostAnatomy (`v0.0.1`)

CostAnatomy (`v0.0.1`) is a first-principles construction Direct Cost and Rate Build-Up workflow backed by a zero-dependency Python 3 Standard Library engine.

## Runtime

CostAnatomy has zero external runtime dependencies (`dependencies = []`, Python 3.10+ stdlib only) and runs in two modes:

1. Bundled offline skill mode (ChatGPT, Claude, Gemini via `costanatomy-skill.zip`). Keep intermediate JSON files inside a temporary/scratch folder and generate user-facing Excel and Interactive Web deliverables:
   ```bash
   python3 scripts/costanatomy_run.py analyze /tmp/costanatomy_graph.json \
     --xlsx output/item_rate_buildup.xlsx \
     --html output/item_rate_buildup.html \
     --chat
   ```
   Equivalent from the skill folder: `PYTHONPATH=scripts python3 -m costanatomy analyze ...`.

2. Local agent or CLI mode (Cursor, Antigravity, Claude Code, Codex, Gemini CLI). Inside a `costanatomy` checkout, run `python3 -m costanatomy analyze ...`. Outside a checkout, if `costanatomy --version` is not installed, install directly from GitHub without `git` or PyPI:
   ```bash
   python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip
   ```
   Then run `costanatomy analyze ...` (or `python3 -m costanatomy analyze ...`).

## Communication, language, and deliverable standards

1. **Engineer-to-engineer professional tone:** Write concisely and directly as a Senior Cost Engineer / Quantity Surveyor speaking to a fellow engineer. Never expose internal schema tokens (`raw_material`, `L1_COMMERCIAL`, `L2_INDUSTRIAL`, `L3_DEEP_RAW`, `asker_role`, `cost_basis`) or raw file extensions (`.json`, `.html`, `.xlsx`, `.md`) in conversation; say `"ملف إكسيل"` / `"Excel workbook"`, `"صفحة ويب تفاعلية"` / `"Interactive web report"`, and `"رد مختصر في المحادثة"` / `"Chat summary"`.
2. **Strict ban on em-dash:** Never use the em-dash character (`\u2014`) anywhere in chat responses, plans, component names, notes, or exported deliverables.
3. **Professional terminology:** Use **"استقصاء أسعار السوق"** (`Market Price Survey`) instead of generic words like "search / بحث".
4. **Automatic RTL / LTR direction & Bidi-proof equations (CRITICAL):**
   - Pure Arabic or Mixed (Arabic + English technical terms/units) -> **100% RTL** with full Arabic UI headings across Chat, Excel, and the Interactive Web Page.
   - Pure 100% English (zero Arabic characters) -> **100% LTR** with full English UI headings.
   - **Never mix Arabic words or units inside mathematical equations or Markdown inline code spans (`` `...` ``), and match equation flow to document direction:** Unicode Bidirectional Algorithm (`UAX #9`) and host Chat `code { direction: ltr }` stylesheets reverse equations or detach units whenever Arabic words (`طن`, `معامل هالك`, `نجار`) or mixed slashes (`EGP/م2`, `42.5/م3`) enter an equation, or when an LTR formula sits inside an RTL line. Always keep labels and factor descriptions outside in prose, keep **100% pure numbers, brackets, `%`, and math operators (`+`, `-`, `×`, `÷`, `=`)** inside `` `...` `` on a dedicated indented sub-line, and in **Arabic/Mixed RTL** guard operators and brackets with **`RLM` (`\u200F`, `wrap_rtl_math`, emitted automatically by `--chat`)** so the equation flows **Right-to-Left** (first operand on the right -> `= <result>` on the left -> localized Arabic unit `ج.م لكل م³` / `ج.م لكل م²` immediately to the left of the result), whereas in **Pure English LTR** keep formulas **Left-to-Right** (`first operand` on the left -> `= <result>` on the right -> `EGP/m³` immediately to the right of the result). Always preserve `--chat` output verbatim.
5. **Engineer-only deliverables:** Never deliver or mention `.json` or `.md` files to the engineer (keep the Cost Graph JSON in a hidden temporary/scratch path). Unless the engineer asks for a single specific format, deliver all three standard outputs: the concise 3-part Chat build-up + the **Excel workbook** + the **Interactive Web Page**.

## Core rules

1. **Direct Cost to Asker only.** Compute the Direct Cost that the Asker (`project.asker_role`, default `"Main Contractor"`) enters directly into the BOQ. Include real market margins of upstream actors below the Asker only where they are not already embedded in published market prices (for example, a specialist waterproofing, MEP, steel-fabrication, or curtain-wall subcontractor markup on bare materials and crew, or a raw-quarry-to-batching conversion stage). Never double-stack dealer margins on top of published manufacturer, distributor, or ready-mix price lists. Exclude the Asker's own Overhead & Profit (OH&P) and client selling price. Keep recoverable VAT isolated outside Direct Cost and retain non-recoverable or non-creditable tax inside Direct Cost.
2. **Single-item scope (`v0.0.1`).** Dissect one construction BOQ item per session. You may include `project.optional_quoted_unit_price` for a single-quote sanity check.
3. **Zero Hardcoding.** Never use static or hardcoded country tax rates, customs duties, wages, freight rates, or commodity prices. Conduct a live Market Price Survey for the requested country, city, currency, and analysis date.
4. **Approval gate.** Present a clean Proposed Analysis Plan in Step 1 and wait for explicit approval (`Approve`, `Approved`, `موافق`, `اعتمد`) before starting the Market Price Survey or running calculations.
5. **Hard Math Lock & Zero Assumed Numbers.** Never perform waterfall arithmetic, crew division, waste compounding, or VAT extraction mentally, and never invent unsourced lump-sum rates. Every number in CostAnatomy must be either a **sourced primary input** or **deterministically calculated by formula from sourced primary inputs** inside the Python engine.

## Step 1: Clean engineering intake and approval gate

If essential technical scope is missing (dimensions/thickness, grade/mix, execution method, BOQ unit and quantity, project location, requesting role, or analysis mode), ask brief, direct numbered engineering questions.

Once scope is clear, present a **short Proposed Analysis Plan** containing **ONLY**:
1. Item description, technical specification, BOQ unit, quantity, and project location.
2. Requesting party role (mapped internally to `asker_role`, default `"Main Contractor"` / `"المقاول الرئيسي"`).
3. Selected analysis depth (mapped internally to `"depth_level"` `L1_COMMERCIAL`, `L2_INDUSTRIAL`, or `L3_DEEP_RAW`, explained in plain engineering terms without internal code names):
   - **Standard Execution Rate Build-Up / بناء سعر التنفيذ القياسي** (`L2_INDUSTRIAL`): dissects the BOQ item into primary materials (at market range & arithmetic mean), labor crews (headcount, daily wages, and daily productivity), equipment/formwork reuses, logistics, and upstream subcontractor markup if subcontracted.
   - **Full Factory Raw-Material Dissection / التفكيك الصناعي الكامل من خامات المصنع الأولية** (`L3_DEEP_RAW`): additionally dissects factory-manufactured products themselves (such as rebar, cement, aluminum profiles, or ready-mix) down to quarry/ore/scrap/billet feedstocks, industrial energy, and plant conversion stages.
4. Execution stages and bundled ancillaries included in the rate.
5. Deliverables (concise Chat step-by-step calculations + Excel workbook + Interactive Web Page).

**Important:** Never mention market survey mechanics, tiers, QS Mind, web queries, JSON schemas, or "running the engine" in the Proposed Analysis Plan. Stop and wait for explicit `Approve` (or `موافق` / `اعتمد`).

## Step 2: Live Market Price Survey and First-Principles Rate Build-Up

### Adaptive Market Price Survey Waterfall (Internal Execution Only)

Resolve all live market inputs using this adaptive 3-tier waterfall without hardcoding country, currency, or tax presets, always keeping all 6 explicit pricing bases (`material_supply`, `labour_only`, `supply_and_install`, `equipment_rental`, `equipment_purchase`, `site_works`) strictly separated:

1. **Tier 1 - QS Mind Remote MCP (`https://qsmind.app/mcp`, When Connected in Agent Session):**
   - If the `QS Mind Market Prices` Remote MCP server (`https://qsmind.app/mcp`) is connected in the current AI agent session, call its tools directly first:
     - `get_market_summary`: dynamically discover covered MENA markets, categories, basis counts, and daily central-bank FX rates.
     - `search_prices`: query verified ex-VAT rates by `country`, `query`, `lang`, and explicit `pricing_basis` (`material_supply` for bare materials, `labour_only` for workmanship/daily crews, `supply_and_install` for turnkey reference triangulation only, `equipment_rental` for plant/scaffolding hire, `equipment_purchase` for purchased tools/gear, `site_works` for site/external works). Never average or mix `material_supply` with `supply_and_install`, or `equipment_rental` with `equipment_purchase`.
     - `search_directory`: find local manufacturers, suppliers, and specialist subcontractors with canonical `qsmind.app` profile citations.
2. **Tier 2 - Local CLI / Bounded REST (`costanatomy qsmind` & `qsmind.app/data/*`, Optional Key / HMAC / Trial Routing):**
   - When the Remote MCP is not connected in the session, check `https://qsmind.app/data/prices/summary.json` (CLI: `python3 -m costanatomy qsmind summary`) to dynamically discover every market and currency covered on QS Mind.
   - Whenever `project.location` falls in a covered QS Mind market, query bounded QS Mind search for materials, labor wages, equipment, directory listings, and central-bank FX:
     - **Local CLI / agent mode:** run `python3 -m costanatomy qsmind prices --country <slug_or_alias> --query "<term>" [--pricing-basis material_supply|labour_only|supply_and_install|equipment_rental|equipment_purchase|site_works] [--type material|labour|equipment] [--category <slug>] --lang <en|ar> [--limit 15]` (prefer `--pricing-basis` over legacy `--type` because legacy `--type equipment` defaults to `equipment_rental` only; `price_stats_by_basis_and_unit` and `price_stats_by_unit` group outlier-filtered `low`, `high`, and `mean` strictly by `(pricing_basis, unit)`), `python3 -m costanatomy qsmind dir --query "<trade>" --country <slug> --lang <en|ar>`, and `python3 -m costanatomy fx --base USD --target <CUR>`. Responses are cached locally on disk for 15 minutes (`900s` TTL, gzip-compressed, auth-scoped; pass `--no-cache` to bypass).
     - **Optional commercial/trial keys & Per-User HMAC headers:** users with an API key may set `COSTANATOMY_QSMIND_API_KEY` (sent via `X-API-Key` only to `qsmind.app`; `qsm_trl_*` 7-day trial keys route automatically to `/api/v1/prices/trial` or `python3 -m costanatomy qsmind trial` with clear diagnostics on full-catalog endpoints). Per-User Direct integrations may optionally set `COSTANATOMY_QSMIND_END_USER_ID` + `COSTANATOMY_QSMIND_SIGNING_SECRET` to attach a zero-PII stdlib `hmac` `X-End-User-Token` header. Never embed keys or secrets in files or prompts.
     - **Bundled offline skill / web-chat mode:** use bounded search `https://qsmind.app/data/prices/search.json?country={country}&query={term}&pricing_basis={basis}&lang={lang}&limit=15` (and `https://qsmind.app/data/dir/search.json?q={trade}&country={country}&lang={lang}&limit=10`; never request retired full-country dumps). Batch lookups into **6 to 10 focused queries** per BOQ dissection.
   - **Adaptive tax basis & canonical citations:** read `ex_vat` dynamically from the payload (`recommended_price_tax_basis`: `"ex_vat"` -> `includes_tax_pct: 0.0`; `"vat_inclusive"` -> strip verified statutory VAT via `includes_tax_pct`). Pass QS Mind's canonical URL directly into `source_url` (`item["urls"][lang]` / `item["source_url"]`, `company["source_url"]`, `exchange_rate["source_url"]`), tag `source_tier: "official_bulletin"`, `confidence: "official_index"`, and `as_of: item.price_date`.
3. **Tier 3 - Automatic Silent Fallback (`1h` Circuit Breaker) & Open Live Market Price Survey (Always Newest Data, Global):**
   - If QS Mind returns `403` (`public_preview_ended`), `429`, or any network/access block, **stop querying QS Mind immediately and fall back silently to open-web Market Price Survey** without retries, warnings, or extra commentary (the CLI connector enforces an automatic 1-hour half-open circuit breaker on `403 {"error":"public_preview_ended"}`).
   - Survey the open web freely across the target market without restricting queries to whitelisted sites and without a 45-day cutoff, always prioritizing the **newest verifiable market quotes** as of `project.analysis_date`:
     - For any input not covered by QS Mind, and for all countries outside QS Mind.
     - Whenever a newer verified manufacturer bulletin or macro tariff update supersedes an older `price_date` (newest verified rate always wins).
     - For independent top-down market Direct-Cost triangulation (`project.optional_market_reference_range`).

### Market Range & Exact Arithmetic Mean Rule

- For every market-variable input (cement brands, aggregates, timber, cables, trade daily wages, plant rentals), collect spec-matched quotes for the same unit and delivery basis, exclude non-comparable outliers, and pass the accepted quotes in `market_quotes: [q1, q2, q3, ...]` (omit `unit_cost`, or set `unit_cost` to the exact arithmetic mean).
- The engine records the full **Range (Min to Max)** and automatically prices every line item at the **exact Arithmetic Mean** of all accepted quotes (never at the minimum or maximum; overriding `unit_cost` away from the mean triggers `NON_MEAN_MARKET_QUOTE_CHECK`).
- For single government-regulated tariffs (official diesel/electricity tariffs, statutory taxes, central-bank FX), pass the single verified rate and set `"is_regulated_tariff": true`.

### Mandatory 6-Pillar "Every-Pound" Rate Build-Up Rules

Set `"strict_primary_buildup": true` and `"enforce_six_pillars": true` on `project`, tag every component, percentage adder, and stage margin with `"pillar": 1..6`, and load all real on-site execution costs onto Direct Cost by default (Excel and the Interactive Web Page expose live editable/zeroable inputs for site preliminaries such as housing, shuttle transport, and evening overtime):

- **Pillar 1 (`pillar: 1`) - Core Materials, Freight & Site Handling:**
  - Tag every material's exact `delivery_basis` (`"ex_factory"`, `"ex_works"`, `"quarry"`, `"warehouse"`, `"regional_wholesale"`, `"fob"`, `"cif"`, `"site_delivered"`). Whenever a primary material is not `"site_delivered"` (for example, ex-factory bulk/bagged cement or ex-quarry aggregates), build dedicated haulage via `"buildup": {"type": "freight_trip", "material_qty_per_output": ..., "payload_capacity": ..., "payload_unit": ..., "market_quotes": [...], "unloading_cost_per_trip": ...}` (`trip_cost / payload_capacity`). Never duplicate freight on `"site_delivered"` quotes.
  - Include site unloading, stacking, and horizontal/vertical on-site distribution (`تعتيق وتشوين وتوزيع بالموقع`), and decompose waste into physical reasons via `loss_breakdown: [{"reason": "...", "pct": 0.02}, ...]`.
- **Pillar 2 (`pillar: 2`) - Trade Fixings, Fasteners & Joint Accessories:**
  - Never hide trade consumables inside lump-sum guesses. Price primary trade accessories explicitly (for example: carpentry nails `مسمار خشابي`, steel strapping `شنبر حزم صاج`, tie wire `سلك رباط`, steel stakes `أوتاد حديد`, form release oil `زيت فك`, chalk string `خيط علام`, polyethylene joint tape `شريط لحام المشمع`, spacers, welding rods, sealants).
- **Pillar 3 (`pillar: 3`) - Execution Plant, Compaction, Curing, Lab QC & Gear Mobilization:**
  - Build continuous plant via `"buildup": {"type": "equipment_productivity", "equipment_count": ..., "market_quotes": [...], "daily_fuel_liters": ..., "fuel_price_per_liter": ..., "daily_operator_cost": ..., "daily_output": ..., "output_unit": ...}` (including concrete pumps, mechanical vibrators + fuel, curing water tankers + spray pumps/hoses). Whenever `daily_fuel_liters > 0` is modeled separately on top of `market_quotes`, confirm the daily rental quotes are dry rental (`إيجار جاف`) and label the line explicitly as dry rental plus fuel (never write `"شامل السولار"` / fuel-inclusive on a dry-rental + separate-fuel component).
  - In Full Factory Raw-Material Dissection (`L3_DEEP_RAW`) of ready-mix or factory-converted products, model commercial plant/factory fixed overhead & standby capacity (plant depreciation, land lease, standby mixer fleet, summer water chilling, plant QC lab, working-capital financing) as an explicit, zeroable `equipment_productivity` component so the dissected rate reconciles transparently with commercial delivered market prices while letting the engineer zero it out in Excel or the Interactive Web Page to inspect bare site-plant operating cost.
  - Build timber/metal shuttering depreciation via `"buildup": {"type": "reuses", "material_qty_per_use": ..., "reuses_count": ..., "output_unit": ...}`, discrete gear/formwork mobilization & demobilization trips via `cost_basis: "lump_sum_amortized"`, and mandatory accredited lab QC tests (e.g. concrete cube crushing tests).
- **Pillar 4 (`pillar: 4`) - Fully Burdened Crew Build-Up & Net Site Hours:**
  - Build base trade crews via `"buildup": {"type": "crew_productivity", "output_unit": ..., "daily_output": ..., "site_hours": {"paid_shift_hours": 8.0, "net_productive_hours": 6.5, "loss_reason": "..."}, "crew": [...]}` so security gate access, morning safety briefing, and truck/pump waiting losses are modeled explicitly (`paid_shift_hours / net_productive_hours`).
  - Because published daily trade wages are bare shift wages excluding accommodation, transport, meals, and PPE, build explicit `"worker_allowance"` components (`{"type": "worker_allowance", "allowance_kind": "housing|transport|subsistence|ppe_tools", "market_quotes": [...], "extra_period_cost": ..., "workers_shared": ..., "days_per_period": ..., "crew_headcount": ..., "daily_output": ..., "site_factor": ...}`) for: (a) shared worker apartment + utilities, (b) daily crew shuttle microbus, (c) daily meal + chilled drinking water, and (d) PPE + personal hand tools amortization.
- **Pillar 5 (`pillar: 5`) - Off-Hours / Night-Pour Overtime, Night Lighting, Supervision & Surveying:**
  - Model evening/off-hours pour continuation or restricted-access shifts via `"buildup": {"type": "overtime_shift", "crew_daily_wage_quotes": [...], "standard_shift_hours": 8.0, "overtime_hours": ..., "overtime_multiplier": 1.5, "crew_headcount": ..., "evening_meal_per_worker": ..., "occurrence_share": ..., "daily_output": ..., "output_unit": ...}`, alongside night lighting/generator rental, direct gang foreman (`ريس عمال`), and leveling surveyor (`فني مساحة`).
- **Pillar 6 (`pillar: 6`) - Statutory Levies, Retention Financing & Subcontractor Margin:**
  - Include genuine statutory contracting levies (such as Contractors' Social Insurance `تأمينات المقاولات` and progress-payment / retention financing cost) as sourced `percentage_adders`, apply net subcontractor profit/risk `margin` once on subcontracted packages (`0%` for in-house direct execution), and keep recoverable statutory output VAT isolated on the final cumulative stage. Do **not** load withholding tax (`ضريبة الخصم والتحصيل تحت حساب الضريبة`) or withholding-tax differentials onto Direct Cost, because withholding tax is a creditable advance payment against annual income tax rather than a project Direct Cost.
  - Whenever site execution is subcontracted (`stage_type: "site_execution"` with subcontractor levies or margin), also survey the country's statutory employer social insurance rate on permanent direct payroll and pass `project.direct_labor_social_insurance_pct` (plus `direct_labor_social_insurance_label` and `direct_labor_social_insurance_source_url`, never hardcoded). The engine applies this permanent-payroll rate strictly to base crew wages (excluding `worker_allowance` and incidental `overtime_shift` / `السهرات`) and automatically builds a side-by-side **Execution Method Comparison (Subcontractor vs. In-House Direct Labor)** across Chat, Excel (Sheet 1 Table E with editable blue `%` cell), and the Interactive Web Page, alongside automatic **Economies-of-Scale Quantity Breakpoints (25% / 100% / 250%)** in Excel Sheet 3 and HTML and **3 Site-Type Presets** (`Remote Site` / `In-City` / `Urban Site`) in HTML.

### Physical Stoichiometry, Engineering Unit Conversion & Tax Symmetry

1. **Natural Engineering Unit -> BOQ Unit (`engineering_unit` & `engineering_to_boq_factor`):**
   - When the natural mix/crew engineering unit differs from the BOQ unit (for example, `1 m3` concrete mix and pouring crew for a `10 cm` blinding layer measured in `m2`), set `"engineering_unit": "م3"` (or `"m3"`), `"engineering_to_boq_factor": 0.10`, and `"basis_unit": "engineering"` on `per_unit` components measured per `1 m3`. The engine builds all equations per `1 m3` first and performs an explicit final conversion step (`× 0.10`) to the BOQ unit (`1 m2`) and total BOQ quantity.
2. **Physical Stoichiometry, `conversion_multiplier`, Mass Ratios & Brick Formats:**
   - Keep `quantity_per_unit` equal to net geometric design quantity and place physical state/overlap conversions in `conversion_multiplier`:
     - Wet cementitious mortar/plaster/screed/bedding: `conversion_multiplier: 1.33` (include `"1.33"` in component `name`).
     - Compacted granular sub-base: `conversion_multiplier: 1.25`.
     - Membrane rolls (`1x10 m`): `quantity_per_unit: 0.10` roll/m2 flat ratio with `conversion_multiplier: 1.18-1.22` for overlaps and 25 cm upstands (never double-count laps in both `quantity_per_unit` and `losses_pct`). Flooring with bundled perimeter skirting (`وزرات محملة`): `conversion_multiplier: 1.10` plus `5%-6%` cutting waste (`gross >= 1.15 m2/m2`).
     - Weight-denominated structural steel (`kg` or `ton`): paint/coatings `~0.030-0.040 m2/kg * 0.12-0.15 kg/m2/coat = 0.004-0.016 kg_paint/kg_steel`; bundled corrugated cladding on `~22-28 kg/m2` steel canopy frames `~0.038-0.046 m2/kg`.
     - Stick-system 50-60 mm curtain wall aluminum framing: `11.0-13.5 kg/m2` net profile mass (match market envelope to single-glazed vs DGU Low-E spec).
     - Commercial shrunk clay bricks (e.g. `20x10x6 cm` vs nominal `25x12x6 cm`): use actual `0.068` thousand/m2 (`68 bricks/m2`, naming `20x10x6`) with full masonry, lintel, tie, and hoisting crew (`18%-28%` labor share).
3. **Source Tier, Multi-Currency Precision & Fiscal Symmetry:**
   - Verify `source_tier` (`"manufacturer_list"` `/pricelist` vs `"retail_b2c"` `/product/` webshops carrying `+15%-25%` retail cut markups) and verify `price_tax_basis` (`"ex_vat"` vs `"vat_inclusive"`) dynamically from each source.
   - Multi-currency ISO-4217 precision is handled automatically across Python, Excel, HTML, and Chat (`0` decimals for `JPY`/`KRW`/`VND`/`IDR`/`CLP`, `3` decimals for `KWD`/`BHD`/`OMR`/`JOD`/`TND`/`IQD`/`LYD`, `2` decimals default, plus adaptive sub-cent precision for small unit conversions like `ton -> kg` `0.001`).
   - Keep credit-invoice VAT symmetric (`tax_recoverable: true` on formal tax-invoiced inputs, `recoverable: true` on final cumulative statutory output `tax`, or `pct: 0.0, recoverable: true` under B2B Domestic Reverse-Charge VAT; cite exact Law/Ministerial Decree numbers and exact composite decimals like `0.0504` on non-creditable transitional regimes). Supports multi-tax stages (`taxes: [...]`) and dual-tax regimes (such as provincial non-recoverable sales tax + federal recoverable GST).
   - Keep domestic local-currency bulletins in local target currency and genuinely imported components in native `"USD"`/`"EUR"` with verified `fx_rates`. Works across all 7 construction disciplines (Civil/Structural, Architectural/Finishes, Mechanical/HVAC, Electrical, Plumbing/Fire Fighting, Infrastructure/Roads, and Heavy/Marine works).

### Canonical Cost Graph JSON Schema (`schema_version: "1.0"`)

Save the Cost Graph JSON to a hidden temporary/scratch path, populate `project.optional_market_reference_range`, `"strict_primary_buildup": true`, and `"enforce_six_pillars": true`, and use fractional decimal percentages (`0.14` for `14%`):

```json
{
  "schema_version": "1.0",
  "project": {
    "item_name": "خرسانة عادية لزوم النظافة سمك 10 سم (إجهاد 200 كجم/سم2)",
    "asker_role": "Main Contractor",
    "item_unit": "م2",
    "engineering_unit": "م3",
    "engineering_to_boq_factor": 0.10,
    "analysis_quantity": 1000.0,
    "location": "العاصمة الإدارية الجديدة، مصر",
    "target_currency": "EGP",
    "analysis_date": "2026-12-23",
    "depth_level": "L2_INDUSTRIAL",
    "strict_primary_buildup": true,
    "enforce_six_pillars": true,
    "specification_summary": "توريد وصب خرسانة عادية سمك 10 سم شاملة المشمع وشدة الحواف والإكسسوارات والمعدات والاختبارات والعمالة المحملة بالسكن والمواصلات والإعاشة والسهرات والتأمينات",
    "optional_market_reference_range": {
      "low": 310.0,
      "high": 410.0,
      "as_of": "2026-12-23",
      "source_url": "https://...",
      "notes": "نطاق التكلفة المباشرة الكاملة للمتر المسطح سمك 10 سم بدون أرباح المقاول الرئيسي والضريبة المستردة"
    }
  },
  "fx_rates": {},
  "stages": [
    {
      "id": "s1_materials_and_plant",
      "name": "توريد الخامات والإكسسوارات ومعدات الصب والمعالجة والاختبارات",
      "actor": "موردو المواد والمعدات والمعمل المعتمد",
      "stage_type": "intermediary",
      "depends_on": [],
      "components": [
        {
          "id": "cement_opc",
          "pillar": 1,
          "name": "أسمنت بورتلاندي عادي CEM I 42.5N (تسليم أرض المصنع)",
          "category": "material",
          "cost_basis": "per_unit",
          "basis_unit": "engineering",
          "quantity_per_unit": 0.25,
          "unit": "طن",
          "market_quotes": [3245.61, 3399.12, 3552.63],
          "currency": "EGP",
          "price_tax_basis": "ex_vat",
          "includes_tax_pct": 0.0,
          "tax_recoverable": true,
          "loss_breakdown": [{"reason": "تطاير وترسيب بالصومعة والخلط", "pct": 0.015}],
          "loss_mode": "additive",
          "delivery_basis": "ex_factory",
          "source_tier": "official_bulletin",
          "confidence": "official_index",
          "source_url": "https://qsmind.app/ar/prices/egypt/cement-gypsum",
          "as_of": "2026-12-23"
        },
        {
          "id": "cement_silo_freight",
          "pillar": 1,
          "name": "نولون نقل وتفريغ الأسمنت السائب بشاحنة سيلو (حمولة 40 طن)",
          "category": "logistics",
          "cost_basis": "per_unit",
          "basis_unit": "engineering",
          "unit": "نقلة",
          "currency": "EGP",
          "price_tax_basis": "ex_vat",
          "includes_tax_pct": 0.0,
          "tax_recoverable": false,
          "source_tier": "b2b_wholesale",
          "confidence": "benchmark",
          "source_url": "https://...",
          "as_of": "2026-12-23",
          "buildup": {
            "type": "freight_trip",
            "material_qty_per_output": 0.2538,
            "payload_capacity": 40.0,
            "payload_unit": "طن",
            "market_quotes": [8500.0, 9500.0, 10500.0],
            "unloading_cost_per_trip": 400.0,
            "output_unit": "م3"
          }
        }
      ]
    },
    {
      "id": "s2_subcontractor_execution",
      "name": "مصنعيات التنفيذ المحملة بالسكن والمواصلات والإعاشة والسهرات والتأمينات",
      "actor": "مقاول باطن مصنعيات خرسانة",
      "stage_type": "site_execution",
      "depends_on": ["s1_materials_and_plant"],
      "components": [
        {
          "id": "pouring_crew",
          "pillar": 4,
          "name": "طاقم نجارة حواف وصب ودمك وتسوية الخرسانة العادية",
          "category": "labor",
          "cost_basis": "per_unit",
          "basis_unit": "engineering",
          "currency": "EGP",
          "price_tax_basis": "ex_vat",
          "includes_tax_pct": 0.0,
          "tax_recoverable": false,
          "source_tier": "official_bulletin",
          "confidence": "official_index",
          "source_url": "https://qsmind.app/ar/prices/egypt/site-workmanship",
          "as_of": "2026-12-23",
          "buildup": {
            "type": "crew_productivity",
            "output_unit": "م3",
            "daily_output": 30.0,
            "site_hours": {
              "paid_shift_hours": 8.0,
              "net_productive_hours": 6.5,
              "loss_reason": "تفتيش البوابات وتصاريح السلامة وانتظار سيارات الخرسانة"
            },
            "productivity_source": "معدل إنتاجية طاقم صب فرشة نظافة بالمضخة",
            "productivity_source_url": "https://...",
            "crew": [
              {"role": "نجار مسلح", "count": 1, "market_quotes": [650.0, 700.0, 750.0], "source_url": "https://...", "as_of": "2026-12-23"},
              {"role": "فورمجي خرسانة", "count": 2, "market_quotes": [600.0, 650.0, 700.0], "source_url": "https://...", "as_of": "2026-12-23"},
              {"role": "عامل عادي", "count": 5, "market_quotes": [400.0, 450.0, 500.0], "source_url": "https://...", "as_of": "2026-12-23"}
            ]
          }
        },
        {
          "id": "worker_housing",
          "pillar": 4,
          "name": "سكن عمال مشترك بمدينة بدر شاملاً المرافق",
          "category": "labor",
          "cost_basis": "per_unit",
          "basis_unit": "engineering",
          "unit": "شهر",
          "currency": "EGP",
          "price_tax_basis": "ex_vat",
          "includes_tax_pct": 0.0,
          "tax_recoverable": false,
          "source_tier": "b2b_wholesale",
          "confidence": "benchmark",
          "source_url": "https://...",
          "as_of": "2026-12-23",
          "buildup": {
            "type": "worker_allowance",
            "allowance_kind": "housing",
            "period_unit": "شهر",
            "market_quotes": [5000.0, 6500.0, 8000.0],
            "extra_period_cost": 900.0,
            "workers_shared": 8.0,
            "days_per_period": 26.0,
            "crew_headcount": 8.0,
            "daily_output": 30.0,
            "site_factor": 1.230769,
            "output_unit": "م3"
          }
        }
      ],
      "percentage_adders": [
        {"id": "social_ins", "pillar": 6, "name": "تأمينات المقاولات الاجتماعية على المصنعيات", "basis": "stage_direct", "pct": 0.11, "confidence": "official_index", "source_url": "https://...", "as_of": "2026-12-23"}
      ],
      "margin": {"pillar": 6, "mode": "markup", "basis": "stage_total", "pct": 0.10, "confidence": "benchmark", "source_url": "https://...", "as_of": "2026-12-23"},
      "tax": {"name": "ضريبة القيمة المضافة للمخرجات (14%)", "pct": 0.14, "basis": "cumulative_cost", "recoverable": true, "confidence": "official_index"}
    }
  ]
}
```

### Strict enum and field reference

Validated by `costanatomy/engine.py`:

- `project.enforce_six_pillars` (optional boolean): enforces all 6 engineering pillars (`1..6`) and 6-pillar completeness checks.
- `project.direct_labor_social_insurance_pct` (optional decimal in `[0, 1]`, default `0.0`): live-surveyed employer social insurance rate on permanent base crew wages (excluding `worker_allowance` and `overtime_shift`) used for side-by-side Subcontractor vs. In-House Direct Labor comparison (with optional `direct_labor_social_insurance_label` and `direct_labor_social_insurance_source_url`).
- `pillar` (optional integer `1..6` on `stage`, `component`, `percentage_adder`, `margin`): maps line items to Pillars 1 through 6.
- `component.category`: `"material"` | `"labor"` | `"equipment"` | `"logistics"` | `"energy"` | `"consumable"` | `"subcontract"` | `"other"`.
- `confidence`: `"verified_quote"` | `"official_index"` | `"benchmark"` | `"assumed"`.
- `component.cost_basis`: `"per_unit"` | `"lump_sum_amortized"`.
- `component.basis_unit` (optional, default `"boq"`): `"boq"` | `"engineering"`.
- `component.buildup.type` (optional): `"crew_productivity"` (with optional `site_hours`) | `"equipment_productivity"` | `"reuses"` | `"freight_trip"` | `"worker_allowance"` | `"overtime_shift"`.
- `component.loss_breakdown` (optional): list of `{"reason": "...", "pct": 0.02}` objects converted automatically into `losses_pct`.
- `component.market_quotes` (optional): non-empty list of spec-matched numeric quotes; automatically computes range and exact arithmetic mean.
- `component.delivery_basis`: `"ex_factory"` | `"ex_works"` | `"quarry"` | `"warehouse"` | `"regional_wholesale"` | `"fob"` | `"cif"` | `"site_delivered"`.
- `component.source_tier`: `"manufacturer_list"` | `"b2b_wholesale"` | `"official_bulletin"` | `"retail_b2c"` | `"subcontractor_quote"` | `"assumed"`.
- `component.price_tax_basis`: `"ex_vat"` | `"vat_inclusive"` | `"unspecified"`.
- `loss_mode`: `"compounding"` (`1 / (1 - w)`, default) | `"additive"` (`1 + sum(w)`).
- `stage.stage_type`: `"raw_material"` | `"manufacturing"` | `"forming"` | `"intermediary"` | `"logistics"` | `"customs"` | `"fabrication"` | `"site_execution"`.
- `margin.mode`: `"markup"` | `"margin"`.
- `basis`: `"stage_direct"` | `"stage_total"` | `"cumulative_cost"`.

## Step 2.5: Bounded single-pass verification gate (Zero loops)

Never deliver an unchecked draft, and never enter an open-ended retry loop:

1. Run `analyze` once on the temporary Cost Graph JSON and inspect `verification_gate` (`zero_assumed_inputs`, `range_mean_pricing`, `crew_productivity_buildup`, `six_pillar_completeness`, `unit_and_tax_consistency`, `market_envelope_reconciliation`) and `diagnostics`.
2. Resolve any actionable warning or `verification_gate.blocking_issues` (`NON_MEAN_MARKET_QUOTE_CHECK`, `UNSOURCED_ASSUMED_INPUT_CHECK`, `EX_WORKS_MISSING_FREIGHT_CHECK`, `MISSING_SITE_HANDLING_CHECK`, `BARE_WAGE_MISSING_BURDEN_CHECK`, `MISSING_ACCESSORIES_OR_QC_CHECK`, `MISSING_STATUTORY_OUTPUT_TAX_CHECK`, `MISSING_MARKET_TRIANGULATION_RANGE`, `FORMAL_BULK_MISSING_VAT_STRIP_CHECK`, `TAX_BASIS_CONTRADICTION`, `ECOMMERCE_PRODUCT_PAGE_AS_LIST_PRICE_CHECK`, `SITE_DELIVERED_DUPLICATE_FREIGHT_WARNING`, `STACKED_MULTI_STAGE_MARGINS_WARNING`, `FORMWORK_AND_TURNKEY_LABOR_OVERLAP_CHECK`, `SMALL_POUR_MISSING_LUMP_SUM_MOBILIZATION_CHECK`, `SHEET_MEMBRANE_DOUBLE_OVERLAP_CHECK`, `NOMINAL_VS_COMMERCIAL_BRICK_FORMAT_CHECK`, `BUNDLED_SKIRTING_GROSS_AREA_CHECK`, `STATUTORY_TAX_MISSING_DECREE_CITATION`, `SPECIALIST_TRADE_ZERO_SUBCONTRACTOR_MARGIN_CHECK`, `MARKET_ENVELOPE_DIVERGENCE`) in **at most ONE single correction pass** (`max_fix_passes = 1`), then re-run `analyze` once to generate final deliverables.

## Step 3: Concise step-by-step delivery

```bash
# Installed CLI or local checkout (use `python3 scripts/costanatomy_run.py` in bundled skill mode):
python3 -m costanatomy analyze /tmp/costanatomy_graph.json \
  --xlsx output/item_rate_buildup.xlsx \
  --html output/item_rate_buildup.html \
  --chat
```

Present the concise engineering response directly from `--chat` (with zero em-dashes, zero coding jargon, and zero Arabic words or mixed slashes inside equation code spans):
1. **Approved Primary Inputs Grouped by the 6 Engineering Pillars (Net Ex-VAT):** each primary input with its localized unit (`م³`, `م²`, `طن`, `يوم`, `نقلة`, `شهر`), market range (Min to Max), approved arithmetic mean, and source.
2. **Step-by-Step Rate Build-Up Equations Across All 6 Pillars:** sequential numbered steps (`الخطوة 1`, `الخطوة 2`, ...) with explicit pillar subtotals where the title and factor basis stay outside in prose, the inline code span `` `...` `` sits on its own indented sub-line containing **only pure numbers, brackets, and math operators** (`RLM`-guarded right-to-left via `wrap_rtl_math` in Arabic/Mixed RTL so `= <result>` lands on the left directly next to the Arabic unit `ج.م لكل م³`, or left-to-right in pure English LTR so `= <result>` lands on the right directly next to `EGP/m³`), matching `--chat` verbatim.
3. **Final Direct Cost Summary & 6-Pillar Breakdown:** Net Direct Cost per BOQ unit (and per engineering unit when applicable), 6-pillar breakdown table, Total Direct Cost for full BOQ quantity, isolated recoverable VAT line, and links to the generated **Excel workbook** and **Interactive Web Page**.
4. **Execution Method Comparison (when subcontracted):** concise side-by-side comparison of Labor-Only Subcontractor vs. In-House Direct Labor (keeping Economies-of-Scale Quantity Breakpoints exclusively in Excel Sheet 3 and the Interactive Web Page to keep Chat concise).


