"""Generate the 8 Extreme Multi-Archetype & Adversarial Cost Graph Corpus files for CostAnatomy."""

from __future__ import annotations

import json
from pathlib import Path


CORPUS_DIR = Path(__file__).resolve().parent / "corpus"


def build_corpus() -> list[Path]:
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    specs: dict[str, dict] = {}

    # 1. Archetype 1 (ETO High-Rise Facade): 12-stage L3 Deep-Raw Unitized Curtain Wall in Riyadh (Multi-FX: USD, EUR, CNY -> SAR)
    specs["01_ksa_unitized_cw_12stage_multifx.json"] = {
        "schema_version": "1.0",
        "project": {
            "item_name": "High-Rise Unitized Curtain Wall — Triple-Silver Low-E HST Laminated DGU + PVDF Split Mullions",
            "asker_role": "Main Contractor",
            "item_unit": "m2",
            "analysis_quantity": 12000,
            "target_currency": "SAR",
            "location": "Riyadh, Saudi Arabia",
            "depth_level": "L3_DEEP_RAW",
            "analysis_date": "2026-12-21",
            "optional_quoted_unit_price": 2450.0,
        },
        "fx_rates": {"USD": 3.75, "EUR": 4.02, "CNY": 0.52},
        "stages": [
            {
                "id": "s01_bauxite_alumina",
                "name": "Bauxite Mining & Bayer Alumina Refining",
                "actor": "Alumina Refinery",
                "stage_type": "raw_material",
                "components": [
                    {"id": "alumina", "name": "Metallurgical Alumina Feedstock (~1.93 kg/kg Al)", "quantity_per_unit": 38.6, "unit": "kg", "unit_cost": 0.405, "currency": "USD", "losses_pct": [0.03], "confidence": "official_index", "as_of": "2026-12-21", "source_url": "https://www.lme.com/metals/non-ferrous/lme-alumina_"}
                ],
            },
            {
                "id": "s02_smelting_billet",
                "name": "Hall-Heroult Electrolysis & AA 6063-T6 Billet Casting",
                "actor": "Primary GCC Smelter",
                "stage_type": "raw_material",
                "depends_on": ["s01_bauxite_alumina"],
                "components": [
                    {"id": "smelt_conv", "name": "Smelting Power, Carbon Anode & Billet Homogenization", "quantity_per_unit": 20.0, "unit": "kg", "unit_cost": 1.98, "currency": "USD", "losses_pct": [0.09, 0.02], "loss_mode": "compounding", "confidence": "benchmark", "as_of": "2026-12-21"}
                ],
            },
            {
                "id": "s03_extrusion_pvdf",
                "name": "Split Male/Female Mullion Extrusion & 3-Coat PVDF (30 um)",
                "actor": "Regional Aluminum Extruder",
                "stage_type": "manufacturing",
                "depends_on": ["s02_smelting_billet"],
                "components": [
                    {"id": "ext_t6", "name": "Precision Hollow Split-Mullion Extrusion + T6", "quantity_per_unit": 22.44, "unit": "kg", "unit_cost": 0.52, "currency": "USD", "confidence": "benchmark"},
                    {"id": "pvdf_3c", "name": "3-Coat PVDF Architectural Fluoropolymer Finish", "quantity_per_unit": 22.44, "unit": "kg", "unit_cost": 0.55, "currency": "USD", "confidence": "benchmark"},
                    {"id": "custom_dies", "name": "14 Custom Split-Unitized Extrusion Dies (Amortized / 12,000 m2)", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 14, "unit": "die", "unit_cost": 1850, "currency": "USD", "confidence": "verified_quote"}
                ],
                "margin": {"label": "Extruder Margin", "mode": "markup", "basis": "stage_total", "pct": 0.10, "confidence": "benchmark"},
            },
            {
                "id": "s04_float_glass_dgu",
                "name": "Triple-Silver Low-E + Heat-Soak Tested (HST) Laminated DGU",
                "actor": "Architectural Glass Processor",
                "stage_type": "manufacturing",
                "components": [
                    {"id": "dgu_hst", "name": "8mm Triple-Silver Low-E Tempered HST + 16mm Argon Warm-Edge + 6.6.2 SGP Laminated", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 680.0, "currency": "CNY", "losses_pct": [0.06], "confidence": "verified_quote"},
                    {"id": "hst_cert", "name": "EN 14179 Heat-Soak Testing Furnace Cycle", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 10.5, "currency": "USD", "confidence": "benchmark"}
                ],
                "margin": {"label": "Glass Factory Margin", "mode": "margin", "basis": "stage_total", "pct": 0.12, "confidence": "benchmark"},
            },
            {
                "id": "s05_european_thermal_gaskets",
                "name": "German PA66 GF25 Thermal Struts, EPDM & SSG Silicone",
                "actor": "European System House & Sealant OEM",
                "stage_type": "intermediary",
                "depends_on": ["s03_extrusion_pvdf", "s04_float_glass_dgu"],
                "components": [
                    {"id": "pa66_epdm_eu", "name": "PA66 GF25 Insulating Bars & Peroxide-Cured EPDM Gaskets", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 22.5, "currency": "EUR", "losses_pct": [0.05], "confidence": "verified_quote"},
                    {"id": "ssg_2part", "name": "2-Part Structural Glazing Silicone & Weather Sealant", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 11.8, "currency": "EUR", "losses_pct": [0.08], "confidence": "verified_quote"}
                ],
                "margin": {"label": "System House Royalty & Margin", "mode": "markup", "basis": "stage_total", "pct": 0.18, "confidence": "benchmark"},
            },
            {
                "id": "s06_brackets_firestop",
                "name": "3D Serrated Slab-Edge Cast/Steel Brackets, Cast-in Channels & Firestop",
                "actor": "Fixings & Firestop Specialist Supplier",
                "stage_type": "manufacturing",
                "components": [
                    {"id": "brackets_3d", "name": "Hot-Dip Galvanized 3-Way Adjustable Brackets + SS316 Bolts", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 135.0, "currency": "SAR", "losses_pct": [0.02], "confidence": "verified_quote"},
                    {"id": "firestop_2hr", "name": "2-Hour Mineral Wool Perimeter Firestop + Smoke Seal Spray", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 65.0, "currency": "SAR", "losses_pct": [0.05], "confidence": "verified_quote"}
                ],
            },
            {
                "id": "s07_freight_customs_saber",
                "name": "Ocean/Inland 3D Stillage Freight, SABER & 5% GCC Customs Duty",
                "actor": "Freight Forwarder & Saudi Customs",
                "stage_type": "logistics",
                "depends_on": ["s05_european_thermal_gaskets", "s06_brackets_firestop"],
                "components": [
                    {"id": "freight_racks", "name": "Steel Returnable Stillage Racks & Sea/Inland Haulage to Riyadh", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 95.0, "currency": "SAR", "confidence": "benchmark"},
                    {"id": "saber_clearance", "name": "SABER CoC, Port Handling & Broker Clearance (Lump Sum / 12,000 m2)", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 84000, "currency": "SAR", "confidence": "official_index"}
                ],
                "percentage_adders": [
                    {"name": "GCC Common External Tariff (5% on Imported Upstream Value)", "pct": 0.035, "basis": "cumulative_cost", "confidence": "official_index"}
                ],
            },
            {
                "id": "s08_eng_wind_pmu",
                "name": "BIM LOD400 Shop Drawings, Wind-Tunnel & Accredited Lab PMU",
                "actor": "Facade Engineering & Accredited Testing Lab",
                "stage_type": "fabrication",
                "depends_on": ["s07_freight_customs_saber"],
                "components": [
                    {"id": "eng_lod400", "name": "Structural/Thermal Calculations & BIM Shop Drawings", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 360000, "currency": "SAR", "confidence": "benchmark"},
                    {"id": "pmu_aama", "name": "Full-Scale Lab PMU (AAMA 501.1/501.4 Dynamic/Seismic) + VMU", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 550000, "currency": "SAR", "confidence": "verified_quote"}
                ],
            },
            {
                "id": "s09_unitized_factory_line",
                "name": "5-Axis CNC Machining, Automated SSG Glazing & Curing Line",
                "actor": "Unitized Facade Factory",
                "stage_type": "fabrication",
                "depends_on": ["s08_eng_wind_pmu"],
                "components": [
                    {"id": "cnc_assy", "name": "5-Axis CNC Profile Machining, Crimping, SSG Bonding & Curing", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 215.0, "currency": "SAR", "confidence": "benchmark"}
                ],
            },
            {
                "id": "s10_site_monorail_install",
                "name": "Total-Station Bracket Survey, Monorail Hoisting & Field Water Test",
                "actor": "Facade Specialist Subcontractor",
                "stage_type": "site_execution",
                "depends_on": ["s09_unitized_factory_line"],
                "components": [
                    {"id": "monorail_crane", "name": "Floor-Mounted Monorail System, Spider Mini-Crane & Rigging", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 88.0, "currency": "SAR", "confidence": "benchmark"},
                    {"id": "site_gang_ksa", "name": "Site Survey, Panel Hanging, Interlock Sealing (1.20x GCC Summer Heat Factor)", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 165.0, "currency": "SAR", "confidence": "benchmark"},
                    {"id": "field_hose_test", "name": "AAMA 501.2 Field Nozzle Water Testing (5% Zones)", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 60000, "currency": "SAR", "confidence": "verified_quote"}
                ],
                "margin": {"label": "Facade Subcontractor OH&P (Margin on Selling Price)", "mode": "margin", "basis": "cumulative_cost", "pct": 0.14, "confidence": "benchmark"},
                "tax": {"name": "KSA 15% VAT (Recoverable Input VAT)", "pct": 0.15, "basis": "cumulative_cost", "recoverable": True, "confidence": "official_index"},
            },
        ],
    }

    # 2. Archetype 4 (Architectural Finishes — Extreme Cascading Scrap): Bookmatched Italian Statuario Marble in UAE
    specs["02_uae_bookmatched_marble_cascading_scrap.json"] = {
        "schema_version": "1.0",
        "project": {
            "item_name": "Bookmatched Italian Statuario Venato 20mm Dry-Hung Mechanical Marble Wall Cladding",
            "asker_role": "Main Contractor",
            "item_unit": "m2",
            "analysis_quantity": 650,
            "target_currency": "AED",
            "location": "Dubai, UAE",
            "depth_level": "L3_DEEP_RAW",
            "analysis_date": "2026-12-21",
        },
        "fx_rates": {"EUR": 3.94, "USD": 3.6725},
        "stages": [
            {
                "id": "s1_quarry_slab_yield",
                "name": "Carrara Quarry Block Extraction, Gang-Sawing & Bookmatch Waterjet Nesting",
                "actor": "Italian Quarry & Stone Mill",
                "stage_type": "raw_material",
                "components": [
                    {
                        "id": "marble_cascade",
                        "name": "Prime Statuario Block Equivalent (25% Gang-Saw + 28% Bookmatch Nesting + 4% Shipping + 5% Site Loss = 2.0298x)",
                        "quantity_per_unit": 1.0,
                        "unit": "m2",
                        "unit_cost": 165.0,
                        "currency": "EUR",
                        "losses_pct": [0.25, 0.28, 0.04, 0.05],
                        "loss_mode": "compounding",
                        "confidence": "verified_quote",
                    },
                    {"id": "resin_polish", "name": "Vacuum Epoxy Resin Backing Mesh & Mirror Honing/Polishing", "quantity_per_unit": 1.3889, "unit": "m2", "unit_cost": 24.0, "currency": "EUR", "confidence": "benchmark"}
                ],
                "margin": {"label": "Italian Stone Processor Margin", "mode": "markup", "basis": "stage_total", "pct": 0.15, "confidence": "benchmark"},
            },
            {
                "id": "s2_freight_uae_customs",
                "name": "A-Frame Timber Fumigated Crating, Jebel Ali Sea Freight & 5% GCC Duty",
                "actor": "Stone Importer & Logistics",
                "stage_type": "logistics",
                "depends_on": ["s1_quarry_slab_yield"],
                "components": [
                    {"id": "crating_sea", "name": "Fumigated Timber Bundles & Container Freight Carrara -> Jebel Ali", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 22.0, "currency": "EUR", "confidence": "benchmark"}
                ],
                "percentage_adders": [{"name": "UAE 5% Customs Duty on CIF", "pct": 0.05, "basis": "cumulative_cost", "confidence": "official_index"}],
                "margin": {"label": "UAE Stone Importer / Dry-Lay Yard Margin", "mode": "markup", "basis": "stage_total", "pct": 0.12, "confidence": "benchmark"},
            },
            {
                "id": "s3_ss316_mechanical_install",
                "name": "SS316 Undercut Anchors, Aluminum Sub-Frame & Dry-Fix Specialist Crew",
                "actor": "Marble Fit-Out Subcontractor",
                "stage_type": "site_execution",
                "depends_on": ["s2_freight_uae_customs"],
                "components": [
                    {"id": "ss316_subframe", "name": "Aluminum T-Rail Subframe & SS316 Keil/Mechanical Undercut Anchors", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 145.0, "currency": "AED", "losses_pct": [0.05], "confidence": "verified_quote"},
                    {"id": "sealer_crew", "name": "6-Side Fluorochemical Sealer + Master Stone Mason Dry-Fix Crew", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 190.0, "currency": "AED", "confidence": "benchmark"}
                ],
                "margin": {"label": "Fit-Out Subcontractor OH&P", "mode": "margin", "basis": "cumulative_cost", "pct": 0.15, "confidence": "benchmark"},
                "tax": {"name": "UAE 5% Recoverable VAT", "pct": 0.05, "basis": "cumulative_cost", "recoverable": True, "confidence": "official_index"},
            },
        ],
    }

    # 3. Archetype 5 (MEP Engineered Equipment & Copper MVF + Mixed Non-Recoverable & Recoverable Tax)
    specs["03_egypt_mep_chiller_copper_mvf_mixed_tax.json"] = {
        "schema_version": "1.0",
        "project": {
            "item_name": "Water-Cooled Magnetic-Bearing Centrifugal Chiller (500 TR) + LME Copper Feeder Package",
            "asker_role": "Main Contractor",
            "item_unit": "unit",
            "analysis_quantity": 2,
            "target_currency": "EGP",
            "location": "New Administrative Capital, Egypt",
            "depth_level": "L2_INDUSTRIAL",
            "analysis_date": "2026-12-21",
        },
        "fx_rates": {"USD": 53.9221, "EUR": 57.65},
        "stages": [
            {
                "id": "s1_oem_chiller",
                "name": "OEM Chiller Manufacturing (Shell/Tube Copper Heat Exchanger + Magnetic Compressor + FAT)",
                "actor": "European HVAC OEM Factory",
                "stage_type": "manufacturing",
                "components": [
                    {"id": "cu_tubes_shell", "name": "Copper Heat-Exchanger Tubing & Carbon Steel Pressure Vessels", "quantity_per_unit": 1, "unit": "set", "unit_cost": 48000, "currency": "EUR", "confidence": "benchmark"},
                    {"id": "mag_comp_vfd", "name": "Oil-Free Magnetic-Bearing Compressor, VFD & Microprocessor Panel", "quantity_per_unit": 1, "unit": "set", "unit_cost": 64000, "currency": "EUR", "confidence": "benchmark"},
                    {"id": "witness_fat", "name": "AHRI 550/590 Witnessed Factory Acceptance Test (Amortized / 2 Chillers)", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 9500, "currency": "EUR", "confidence": "verified_quote"}
                ],
                "margin": {"label": "OEM Gross Margin", "mode": "margin", "basis": "stage_total", "pct": 0.22, "confidence": "benchmark"},
            },
            {
                "id": "s2_import_nonrec_levies",
                "name": "CIF Alexandria Heavy Freight, Customs Duty & Non-Recoverable Clearance Levies",
                "actor": "Exclusive Agent & Customs Authority",
                "stage_type": "logistics",
                "depends_on": ["s1_oem_chiller"],
                "components": [
                    {"id": "heavy_freight", "name": "Special Flat-Rack Sea Freight & Low-Bed Trailer to Site", "quantity_per_unit": 1, "unit": "unit", "unit_cost": 6200, "currency": "USD", "confidence": "benchmark"}
                ],
                "percentage_adders": [{"name": "Customs Tariff & Port Inspection Fees", "pct": 0.05, "basis": "cumulative_cost", "confidence": "official_index"}],
                "margin": {"label": "Exclusive Local HVAC Agent Commission", "mode": "markup", "basis": "cumulative_cost", "pct": 0.07, "confidence": "benchmark"},
                "tax": {"name": "Non-Recoverable Stamp & Admin Clearance Levy", "pct": 0.015, "basis": "cumulative_cost", "recoverable": False, "confidence": "official_index"},
            },
            {
                "id": "s3_lme_copper_cables_rigging",
                "name": "LME-Indexed Copper LV Power Feeders, Rigging, T&C & MEP Subcontractor",
                "actor": "MEP Specialist Subcontractor",
                "stage_type": "site_execution",
                "depends_on": ["s2_import_nonrec_levies"],
                "components": [
                    {"id": "cu_metal_lme", "name": "Electrolytic Copper Conductor Content (850 kg @ LME $14.50/kg)", "quantity_per_unit": 850, "unit": "kg", "unit_cost": 14.50, "currency": "USD", "losses_pct": [0.04], "confidence": "official_index"},
                    {"id": "xlpe_extrusion", "name": "XLPE/PVC Cable Extrusion, Spring Isolators & Heavy Crane Rigging", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 285000, "currency": "EGP", "confidence": "benchmark"},
                    {"id": "tab_comm", "name": "Testing, Adjusting, Balancing (TAB) & OEM Startup Engineer", "quantity_per_unit": 1, "unit": "unit", "unit_cost": 95000, "currency": "EGP", "confidence": "benchmark"}
                ],
                "margin": {"label": "MEP Subcontractor OH&P", "mode": "markup", "basis": "cumulative_cost", "pct": 0.12, "confidence": "benchmark"},
                "tax": {"name": "Egypt 14% VAT (Recoverable — Law 157/2025)", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True, "confidence": "official_index"},
            },
        ],
    }

    # 4. Extreme Tiny-Batch MOQ & Tooling Amortization Trap (25 m2 Architectural Bronze Louver in London, GBP)
    specs["04_uk_bespoke_bronze_louver_moq_trap.json"] = {
        "schema_version": "1.0",
        "project": {
            "item_name": "Bespoke Patinated Architectural Bronze Acoustic Facade Louver (Tiny 25 m2 Batch)",
            "asker_role": "Main Contractor",
            "item_unit": "m2",
            "analysis_quantity": 25,
            "target_currency": "GBP",
            "location": "London, United Kingdom",
            "depth_level": "L2_INDUSTRIAL",
            "analysis_date": "2026-12-21",
        },
        "fx_rates": {"EUR": 0.84},
        "stages": [
            {
                "id": "s1_bronze_moq_tooling",
                "name": "C38500 Architectural Bronze Extrusion + Mandatory MOQ & Custom Die Set",
                "actor": "Specialty Copper-Alloy Mill",
                "stage_type": "manufacturing",
                "components": [
                    {"id": "bronze_bar", "name": "Architectural Bronze C38500 Extruded Blade Stock (32 kg/m2)", "quantity_per_unit": 32.0, "unit": "kg", "unit_cost": 11.40, "currency": "EUR", "losses_pct": [0.15, 0.05], "loss_mode": "compounding", "confidence": "verified_quote"},
                    {"id": "bespoke_dies_moq", "name": "Bespoke Bronze Extrusion Dies, Mill Setup & Minimum-Run Surcharge", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 18500, "currency": "GBP", "confidence": "verified_quote"},
                    {"id": "acoustic_lab_uk", "name": "UKAS BS EN ISO 10140 Acoustic & Airflow Lab Test", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 12000, "currency": "GBP", "confidence": "verified_quote"}
                ],
                "margin": {"label": "Specialist Metalworker Margin", "mode": "margin", "basis": "stage_total", "pct": 0.20, "confidence": "benchmark"},
            },
            {
                "id": "s2_site_london",
                "name": "Hand Patination, Central London Logistics & MEWP Installation",
                "actor": "Specialist Architectural Metalwork Subcontractor",
                "stage_type": "site_execution",
                "depends_on": ["s1_bronze_moq_tooling"],
                "components": [
                    {"id": "patina_install", "name": "Antique Bronze Chemical Patination + London Site Fixing Crew", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 340.0, "currency": "GBP", "confidence": "verified_quote"}
                ],
                "margin": {"label": "Subcontractor OH&P", "mode": "markup", "basis": "cumulative_cost", "pct": 0.12, "confidence": "benchmark"},
                "tax": {"name": "UK 20% VAT (Domestic Reverse Charge / Recoverable)", "pct": 0.20, "basis": "cumulative_cost", "recoverable": True, "confidence": "official_index"},
            },
        ],
    }

    # 5. Archetype 2 (Bulk Site-Batched Civil): Chilled C40/50 SRC + GGBS Ready-Mix Concrete Placed by 52m Boom Pump (KSA)
    specs["05_ksa_rmc_c40_src_chilled_civil.json"] = {
        "schema_version": "1.0",
        "project": {
            "item_name": "Ready-Mix Concrete C40/50 (SRC + 35% GGBS, Chilled <=28C, Pumped & Placed in Raft)",
            "asker_role": "Main Contractor",
            "item_unit": "m3",
            "analysis_quantity": 3500,
            "target_currency": "SAR",
            "location": "Dammam, Saudi Arabia",
            "depth_level": "L2_INDUSTRIAL",
            "analysis_date": "2026-12-21",
        },
        "fx_rates": {"USD": 3.75},
        "stages": [
            {
                "id": "s1_cementitious_agg",
                "name": "Cementitious Binders (SRC + GGBS), Washed Aggregates, Flake Ice & PCE Admixture",
                "actor": "Cement Mill, Quarries & Chemical Supplier",
                "stage_type": "raw_material",
                "components": [
                    {"id": "src_cement", "name": "Sulfate-Resistant Portland Cement (260 kg/m3)", "quantity_per_unit": 0.26, "unit": "t", "unit_cost": 275.0, "currency": "SAR", "losses_pct": [0.02, 0.03], "loss_mode": "compounding", "confidence": "official_index"},
                    {"id": "ggbs_slag", "name": "Ground Granulated Blast-Furnace Slag GGBS (140 kg/m3)", "quantity_per_unit": 0.14, "unit": "t", "unit_cost": 310.0, "currency": "SAR", "losses_pct": [0.02, 0.03], "loss_mode": "compounding", "confidence": "verified_quote"},
                    {"id": "coarse_fine_agg", "name": "Crushed Gabbro/Limestone 20mm/10mm + Washed Dune Sand (1,860 kg/m3)", "quantity_per_unit": 1.86, "unit": "t", "unit_cost": 48.0, "currency": "SAR", "losses_pct": [0.04], "confidence": "official_index"},
                    {"id": "pce_ice", "name": "Polycarboxylate Superplasticizer (4.2 L) + Chilled Water / Flake Ice (75 kg)", "quantity_per_unit": 1.0, "unit": "m3", "unit_cost": 38.5, "currency": "SAR", "confidence": "verified_quote"}
                ],
            },
            {
                "id": "s2_batch_haul_pump",
                "name": "Twin-Shaft Batching, 10m3 Transit Mixer Haulage & 52m Boom Pump",
                "actor": "RMC Supplier",
                "stage_type": "manufacturing",
                "depends_on": ["s1_cementitious_agg"],
                "components": [
                    {"id": "batch_transit", "name": "Batch Plant Power/Depreciation, QC Cubes & 25km Transit Mixer Haul", "quantity_per_unit": 1.0, "unit": "m3", "unit_cost": 42.0, "currency": "SAR", "confidence": "benchmark"},
                    {"id": "boom_pump_52m", "name": "52m Concrete Boom Pump Allocation", "quantity_per_unit": 1.0, "unit": "m3", "unit_cost": 22.0, "currency": "SAR", "confidence": "verified_quote"}
                ],
                "margin": {"label": "RMC Supplier Gross Margin", "mode": "margin", "basis": "cumulative_cost", "pct": 0.16, "confidence": "benchmark"},
            },
            {
                "id": "s3_site_pour_cure",
                "name": "Main Contractor Self-Perform Pouring Crew, Vibrators & Curing Compound",
                "actor": "Concrete Placing Gang (Site Direct)",
                "stage_type": "site_execution",
                "depends_on": ["s2_batch_haul_pump"],
                "components": [
                    {"id": "pour_gang", "name": "Mason/Labor Pouring & High-Frequency Poker Vibrator Crew + Burlap Curing", "quantity_per_unit": 1.0, "unit": "m3", "unit_cost": 28.0, "currency": "SAR", "confidence": "verified_quote"}
                ],
                "tax": {"name": "KSA 15% Recoverable VAT", "pct": 0.15, "basis": "cumulative_cost", "recoverable": True, "confidence": "official_index"},
            },
        ],
    }

    # 6. Archetype 3 (Fabricated Structural Metals): Heavy S355J2 Built-Up Plate Girder Industrial Structure
    specs["06_heavy_s355_plate_girder_bridge_truss.json"] = {
        "schema_version": "1.0",
        "project": {
            "item_name": "Heavy Structural Steel S355J2 Built-Up Plate Girders (Sa 2.5 + C4 Epoxy/PU + Crane Erection)",
            "asker_role": "Main Contractor",
            "item_unit": "t",
            "analysis_quantity": 850,
            "target_currency": "USD",
            "location": "Ras Al-Khair, Saudi Arabia",
            "depth_level": "L2_INDUSTRIAL",
            "analysis_date": "2026-12-21",
        },
        "fx_rates": {"USD": 1.0},
        "stages": [
            {
                "id": "s1_mill_plate_stockist",
                "name": "S355J2 Heavy Mill Plate + EN 10204 3.1 Certs & Service-Center Stockist",
                "actor": "Steel Mill & Service Center",
                "stage_type": "raw_material",
                "components": [
                    {"id": "s355_plate", "name": "S355J2 Hot-Rolled Heavy Plate (16% Nesting Offcut + 2% Mill Tolerance)", "quantity_per_unit": 1.0, "unit": "t", "unit_cost": 790.0, "currency": "USD", "losses_pct": [0.16, 0.02], "loss_mode": "compounding", "confidence": "official_index"},
                    {"id": "hsfg_bolts", "name": "ASTM A325 / ISO 8.8 HDG HSFG Bolt Assemblies (38 kg/t)", "quantity_per_unit": 0.038, "unit": "t", "unit_cost": 2650.0, "currency": "USD", "losses_pct": [0.05], "confidence": "verified_quote"}
                ],
                "margin": {"label": "Steel Stockist Margin", "mode": "markup", "basis": "stage_total", "pct": 0.08, "confidence": "benchmark"},
            },
            {
                "id": "s2_shop_fab_ndt_paint",
                "name": "CNC Plasma/Drilling, SAW Welding, 100% UT/RT NDT & ISO 12944 C4 Coating",
                "actor": "Structural Steel Fabricator",
                "stage_type": "fabrication",
                "depends_on": ["s1_mill_plate_stockist"],
                "components": [
                    {"id": "cnc_saw_weld", "name": "CNC Cutting, Fit-Up Jigging, SAW Welding & Consumables", "quantity_per_unit": 1.0, "unit": "t", "unit_cost": 460.0, "currency": "USD", "confidence": "verified_quote"},
                    {"id": "blast_c4_paint", "name": "Sa 2.5 Grit Blasting + Zinc-Rich Epoxy / MIO / aliphatic PU (28 m2/t)", "quantity_per_unit": 28.0, "unit": "m2", "unit_cost": 8.50, "currency": "USD", "confidence": "verified_quote"},
                    {"id": "ndt_ut_rt", "name": "Third-Party Ultrasonic & Radiographic Weld Testing (NDT)", "quantity_per_unit": 1.0, "unit": "t", "unit_cost": 65.0, "currency": "USD", "confidence": "verified_quote"}
                ],
                "margin": {"label": "Steel Fabricator OH&P", "mode": "margin", "basis": "cumulative_cost", "pct": 0.14, "confidence": "benchmark"},
            },
            {
                "id": "s3_crawler_crane_erection",
                "name": "Heavy Haulage, 300t Crawler Crane Erection & Torque Inspection",
                "actor": "Steel Erection Subcontractor",
                "stage_type": "site_execution",
                "depends_on": ["s2_shop_fab_ndt_paint"],
                "components": [
                    {"id": "crane_mob", "name": "300t Crawler Crane Mobilization/Demobilization (Amortized / 850 t)", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 85000.0, "currency": "USD", "confidence": "verified_quote"},
                    {"id": "erection_crew", "name": "Rigging Crew, Manlifts, Crane Rental & Touch-Up Painting", "quantity_per_unit": 1.0, "unit": "t", "unit_cost": 340.0, "currency": "USD", "confidence": "verified_quote"}
                ],
                "margin": {"label": "Erection Subcontractor Margin", "mode": "markup", "basis": "stage_total", "pct": 0.15, "confidence": "benchmark"},
            },
        ],
    }

    # 7. Archetype 6 (Equipment-Dominant Earthworks — 50,000 m3 Mega-Volume Lump-Sum Precision Test)
    specs["07_infra_rock_excavation_50k_m3_earthworks.json"] = {
        "schema_version": "1.0",
        "project": {
            "item_name": "Hard Basalt Rock Excavation by Hydraulic Breaker & 15km Off-Site Disposal (50,000 m3)",
            "asker_role": "Main Contractor",
            "item_unit": "m3",
            "analysis_quantity": 50000,
            "target_currency": "SAR",
            "location": "NEOM / Tabuk, Saudi Arabia",
            "depth_level": "L2_INDUSTRIAL",
            "analysis_date": "2026-12-21",
        },
        "fx_rates": {"USD": 3.75},
        "stages": [
            {
                "id": "s1_fleet_ownership_wear",
                "name": "50t Excavator + Hydraulic Breaker Depreciation, Chisel Wear & Diesel Fuel",
                "actor": "Heavy Plant Fleet & Fuel/Wear Suppliers",
                "stage_type": "raw_material",
                "components": [
                    {"id": "fleet_mob_50k", "name": "Heavy Low-Bed Fleet Mobilization & Site Workshop Setup (2,500,000 SAR / 50,000 m3 = 50.00 SAR/m3)", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 2500000.0, "currency": "SAR", "confidence": "verified_quote"},
                    {"id": "breaker_plant", "name": "50t Excavator + Heavy Breaker Ownership/Maint (0.065 hr/m3 @ 380 SAR/hr)", "quantity_per_unit": 0.065, "unit": "hr", "unit_cost": 380.0, "currency": "SAR", "confidence": "verified_quote"},
                    {"id": "diesel_chisels", "name": "Diesel Burn (3.4 L/m3) + Moil Point Chisel & Undercarriage Wear", "quantity_per_unit": 1.0, "unit": "m3", "unit_cost": 11.80, "currency": "SAR", "confidence": "official_index"}
                ],
            },
            {
                "id": "s2_load_haul_subcon",
                "name": "Bullduck/Loader + 24m3 Tippers (1.35x Rock Swell Factor) & Earthworks Subcontractor",
                "actor": "Earthworks Specialist Subcontractor",
                "stage_type": "site_execution",
                "depends_on": ["s1_fleet_ownership_wear"],
                "components": [
                    {"id": "tipper_haul", "name": "Wheel Loader + 15km Dump Truck Haulage (1.35x Bulking Factor)", "quantity_per_unit": 1.35, "unit": "loose_m3", "unit_cost": 14.50, "currency": "SAR", "confidence": "verified_quote"},
                    {"id": "operators_survey", "name": "Operators, Banksmen, Dust Suppression Water Tanker & Drone Survey", "quantity_per_unit": 1.0, "unit": "m3", "unit_cost": 8.20, "currency": "SAR", "confidence": "verified_quote"}
                ],
                "margin": {"label": "Earthworks Subcontractor Gross Margin", "mode": "margin", "basis": "cumulative_cost", "pct": 0.12, "confidence": "benchmark"},
            },
        ],
    }

    # 8. Adversarial Out-of-Order Diamond Topological DAG + XML/HTML Special-Char Torture Graph
    specs["08_shuffled_diamond_dag_special_chars.json"] = {
        "schema_version": "1.0",
        "project": {
            "item_name": "Adversarial Diamond DAG — Aggregate <20mm & Slump >100mm (Quotes \"A\" & 'B')",
            "asker_role": "Main Contractor",
            "item_unit": "m2",
            "analysis_quantity": 700,
            "target_currency": "EGP",
            "location": "Cairo, Egypt",
            "depth_level": "L2_INDUSTRIAL",
            "analysis_date": "2026-12-21",
            "optional_quoted_unit_price": 9500.0,
        },
        "fx_rates": {"USD": 53.9221, "EUR": 57.65},
        # Intentionally listed in REVERSE / SHUFFLED dependency order!
        "stages": [
            {
                "id": "s4_site_subcon",
                "name": "Stage 4 (Listed First!): Site Install <8m & >4m",
                "actor": "Specialist Subcontractor",
                "depends_on": ["s2_branch_a", "s3_branch_b"],
                "components": [
                    {"id": "c4", "name": "Crew & Hoist (<10t crane)", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 950.0, "currency": "EGP", "confidence": "verified_quote"},
                    {"id": "c4_lump", "name": "Odd-Divisor Lump Sum (450,000 / 700 m2)", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit": "lot", "unit_cost": 450000.0, "currency": "EGP", "confidence": "verified_quote"}
                ],
                "percentage_adders": [{"name": "Site Access Adder (4% on cumulative)", "pct": 0.04, "basis": "cumulative_cost", "confidence": "benchmark"}],
                "margin": {"label": "Subcon Margin (15% selling margin)", "mode": "margin", "basis": "cumulative_cost", "pct": 0.15, "confidence": "benchmark"},
                "tax": {"name": "14% Recoverable VAT", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True, "confidence": "official_index"},
            },
            {
                "id": "s3_branch_b",
                "name": "Stage 3: Glass Branch B (Depends on Root)",
                "actor": "Glass Processor & Co.",
                "depends_on": ["s1_root_feedstock"],
                "components": [
                    {"id": "c3", "name": "Tempered Panel <12mm & >8mm", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 38.5, "currency": "EUR", "losses_pct": [0.06], "confidence": "verified_quote"}
                ],
                "margin": {"label": "Glass Markup 10%", "mode": "markup", "basis": "stage_total", "pct": 0.10, "confidence": "benchmark"},
            },
            {
                "id": "s2_branch_a",
                "name": "Stage 2: Metal Branch A (Depends on Root)",
                "actor": "Extruder \"Prime\"",
                "depends_on": ["s1_root_feedstock"],
                "components": [
                    {"id": "c2", "name": "Extrusion Conversion 'T6'", "quantity_per_unit": 14.5, "unit": "kg", "unit_cost": 0.65, "currency": "USD", "confidence": "benchmark"}
                ],
                "tax": {"name": "2% Non-Recoverable Stamp", "pct": 0.02, "basis": "stage_total", "recoverable": False, "confidence": "official_index"},
            },
            {
                "id": "s1_root_feedstock",
                "name": "Stage 1 (Listed Last!): Primary Metal Root",
                "actor": "Primary Smelter",
                "components": [
                    {"id": "c1", "name": "Primary Ingot 99.7% Al", "quantity_per_unit": 13.0, "unit": "kg", "unit_cost": 2.90, "currency": "USD", "losses_pct": [0.07, 0.03], "loss_mode": "compounding", "confidence": "official_index"}
                ],
            },
        ],
    }

    written: list[Path] = []
    for fname, payload in specs.items():
        out = CORPUS_DIR / fname
        out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(out)
    return written


if __name__ == "__main__":
    files = build_corpus()
    print(f"Generated {len(files)} extreme corpus files in {CORPUS_DIR}")
