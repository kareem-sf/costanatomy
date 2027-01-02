"""Pure-stdlib unit tests for costanatomy.engine and shipped examples."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from costanatomy.engine import ValidationError, analyze_cost_graph, load_and_analyze


REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCostAnatomyEngine(unittest.TestCase):
    def test_compounding_vs_additive_loss_and_inheritance(self) -> None:
        base = {
            "project": {"item_name": "Test Steel", "item_unit": "t", "target_currency": "USD"},
            "stages": [
                {
                    "id": "s1",
                    "name": "Raw",
                    "actor": "Mill",
                    "components": [
                        {
                            "id": "c1",
                            "name": "Steel",
                            "quantity_per_unit": 1,
                            "unit": "t",
                            "unit_cost": 1000,
                            "currency": "USD",
                            "losses_pct": [0.10, 0.10],
                            "loss_mode": "compounding",
                            "confidence": "official_index",
                            "source_url": "https://example.com/steel",
                            "as_of": "2026-12-21",
                        }
                    ],
                }
            ],
        }
        res_comp = analyze_cost_graph(base, include_sensitivity=True)
        self.assertAlmostEqual(res_comp["summary"]["net_unit_rate_ex_recoverable_tax"], 1234.57, places=2)

        # Root-level loss_mode="additive" must match between _evaluate_core and sensitivity _fast_net_cost
        g_root_add = copy.deepcopy(base)
        g_root_add["loss_mode"] = "additive"
        g_root_add["stages"][0]["components"][0].pop("loss_mode")
        res_add = analyze_cost_graph(g_root_add, include_sensitivity=True)
        self.assertAlmostEqual(res_add["summary"]["net_unit_rate_ex_recoverable_tax"], 1200.00, places=2)
        self.assertEqual(len(res_add["sensitivity"]), 1)
        self.assertAlmostEqual(res_add["sensitivity"][0]["delta_minus_10_pct"], -120.00, places=2)
        self.assertAlmostEqual(res_add["sensitivity"][0]["delta_plus_10_pct"], 120.00, places=2)

        # Stage-level loss inheritance for per_unit material component
        g_stage_loss = {
            "project": {"item_name": "Stage Loss", "item_unit": "m2", "target_currency": "USD"},
            "stages": [
                {
                    "id": "s1",
                    "name": "Fab",
                    "actor": "Shop",
                    "losses_pct": [0.20],
                    "components": [
                        {"id": "c1", "name": "Sheet", "category": "material", "quantity_per_unit": 1, "unit_cost": 80}
                    ],
                }
            ],
        }
        res_sl = analyze_cost_graph(g_stage_loss, include_sensitivity=True)
        self.assertAlmostEqual(res_sl["summary"]["net_unit_rate_ex_recoverable_tax"], 100.00, places=2)

    def test_margin_vs_markup_vat_stripping_discounts_and_taxes_list_alias(self) -> None:
        graph = {
            "project": {"item_name": "Tile", "item_unit": "m2", "target_currency": "EGP"},
            "stages": [
                {
                    "id": "s1",
                    "name": "Factory",
                    "actor": "Manufacturer",
                    "components": [
                        {
                            "id": "c1",
                            "name": "Tile List Incl VAT",
                            "quantity_per_unit": 1,
                            "unit": "m2",
                            "unit_price": 114.0,
                            "commercial_discount_pct": 0.0,
                            "includes_tax_pct": 0.14,
                            "tax_recoverable": None,
                            "currency": "EGP",
                            "confidence": "verified_quote",
                            "source_url": "https://example.com/tile",
                            "as_of": "2026-12-21",
                        }
                    ],
                    "margin": {"label": "20% Margin", "mode": "margin", "basis": "stage_total", "pct": 0.20},
                    "taxes": [{"name": "VAT", "pct": 0.14, "basis": "cumulative_cost", "recoverable": None}],
                }
            ],
        }
        res = analyze_cost_graph(graph, include_sensitivity=True)
        # 114 / 1.14 = 100.00 ex-VAT; 20% selling margin => 100 / 0.8 = 125.00
        self.assertAlmostEqual(res["summary"]["net_unit_rate_ex_recoverable_tax"], 125.00, places=2)
        self.assertAlmostEqual(res["summary"]["recoverable_tax_per_unit"], 17.50, places=2)
        self.assertAlmostEqual(res["summary"]["gross_unit_rate_incl_tax"], 142.50, places=2)
        # Sensitivity must respect unit_price alias and null recoverable defaults
        self.assertEqual(len(res["sensitivity"]), 1)
        self.assertAlmostEqual(res["sensitivity"][0]["delta_minus_10_pct"], -12.50, places=2)
        self.assertAlmostEqual(res["sensitivity"][0]["delta_plus_10_pct"], 12.50, places=2)

    def test_dag_cycle_and_parallel_cumulative_cost_dominator_guard(self) -> None:
        cyclic = {
            "project": {"item_name": "Bad", "item_unit": "u", "target_currency": "USD"},
            "stages": [
                {"id": "a", "name": "A", "actor": "X", "depends_on": ["b"], "components": []},
                {"id": "b", "name": "B", "actor": "Y", "depends_on": ["a"], "components": []},
            ],
        }
        with self.assertRaises(ValidationError):
            analyze_cost_graph(cyclic, include_sensitivity=False)

        # Unjoined parallel branch using cumulative_cost must be rejected (eliminates JSON list order dependence)
        parallel_bad = {
            "project": {"item_name": "Diamond", "item_unit": "m2", "target_currency": "USD"},
            "stages": [
                {"id": "glass", "name": "Glass", "actor": "G", "depends_on": [], "components": [{"id": "c1", "name": "G", "unit_cost": 1000}]},
                {
                    "id": "alu",
                    "name": "Alu",
                    "actor": "A",
                    "depends_on": [],
                    "components": [{"id": "c2", "name": "A", "unit_cost": 500}],
                    "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.10},
                },
                {"id": "join", "name": "Join", "actor": "Sub", "depends_on": ["glass", "alu"], "components": []},
            ],
        }
        with self.assertRaises(ValidationError):
            analyze_cost_graph(parallel_bad, include_sensitivity=False)

        # Joining dominator stage CAN use cumulative_cost, and result["stages"] preserves depends_on
        parallel_ok = copy.deepcopy(parallel_bad)
        parallel_ok["stages"][1]["margin"]["basis"] = "stage_total"
        parallel_ok["stages"][2]["margin"] = {"mode": "markup", "basis": "cumulative_cost", "pct": 0.10}
        res_a = analyze_cost_graph(parallel_ok, include_sensitivity=False)
        parallel_rev = copy.deepcopy(parallel_ok)
        parallel_rev["stages"] = [parallel_ok["stages"][1], parallel_ok["stages"][0], parallel_ok["stages"][2]]
        res_b = analyze_cost_graph(parallel_rev, include_sensitivity=False)
        self.assertEqual(
            res_a["summary"]["net_unit_rate_ex_recoverable_tax"],
            res_b["summary"]["net_unit_rate_ex_recoverable_tax"],
        )
        join_stage = next(s for s in res_a["stages"] if s["id"] == "join")
        self.assertEqual(set(join_stage["depends_on"]), {"glass", "alu"})

    def test_negative_adders_and_malformed_json_types_raise_validation_error(self) -> None:
        base = {
            "project": {"item_name": "Valid", "asker_role": "Main Contractor", "target_currency": "EGP"},
            "fx_rates": {"USD": 53.92},
            "stages": [
                {"id": "s1", "name": "S1", "actor": "Supplier", "components": [{"id": "c1", "name": "C1", "unit_cost": 100}]}
            ],
        }

        def assert_invalid(payload: object) -> None:
            with self.assertRaises(ValidationError):
                analyze_cost_graph(payload, include_sensitivity=True)  # type: ignore[arg-type]

        # Negative percentage adder
        g_neg = copy.deepcopy(base)
        g_neg["stages"][0]["percentage_adders"] = [{"name": "Rebate", "pct": -0.10}]
        assert_invalid(g_neg)

        # Malformed types and extreme numbers
        for bad_payload in [
            None,
            [],
            {"project": None, "stages": []},
            {"project": {"item_name": "X"}, "stages": ["not-a-dict"]},
            {"project": {"item_name": "X"}, "stages": [{"id": "   ", "components": []}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "components": 123}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "components": ["bad"]}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "components": [], "percentage_adders": 123}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "components": [], "percentage_adders": ["bad"]}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "depends_on": [[]], "components": []}]},
            {"project": {"item_name": "X"}, "fx_rates": {"USD": {}}, "stages": [{"id": "s1", "components": [{"id": "c1", "unit_cost": 10}]}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "components": [{"id": "c1", "unit_cost": "1e27"}]}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "components": [{"id": "c1", "unit_cost": 10, "source_url": "javascript:alert(1)"}]}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "components": [{"id": "c1", "unit_cost": 10}, {"id": "c1", "unit_cost": 20}]}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "components": [{"id": "c1", "unit_cost": 10}], "margin": 0.20}]},
            {"project": {"item_name": "X"}, "stages": [{"id": "s1", "components": [{"id": "c1", "unit_cost": 10}], "tax": 0.14}]},
        ]:
            assert_invalid(bad_payload)

    def test_rule1_asker_boundary_synonyms_and_fiscal_symmetry(self) -> None:
        for bad_actor in ("Main Contractor", "General Contractor", "المقاول العام", "Main Contractor (Direct)"):
            g = {
                "project": {"item_name": "Item", "asker_role": "Main Contractor", "allow_asker_margin": True},
                "stages": [
                    {
                        "id": "s1",
                        "name": "S1",
                        "actor": bad_actor,
                        "components": [{"id": "c1", "name": "Mat", "unit_cost": 100}],
                        "margin": {"mode": "markup", "pct": 0.10},
                    }
                ],
            }
            with self.assertRaises(ValidationError, msg=f"Failed to block Asker margin for actor={bad_actor!r}"):
                analyze_cost_graph(g, include_sensitivity=False)

        # Multi-stage cumulative_cost recoverable VAT double-counting blocked
        g_dup_vat = {
            "project": {"item_name": "Dup VAT", "target_currency": "EGP"},
            "stages": [
                {
                    "id": "s1",
                    "name": "S1",
                    "actor": "Sup1",
                    "components": [{"id": "c1", "name": "C1", "unit_cost": 100}],
                    "tax": {"name": "VAT 1", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True},
                },
                {
                    "id": "s2",
                    "name": "S2",
                    "actor": "Sup2",
                    "depends_on": ["s1"],
                    "components": [{"id": "c2", "name": "C2", "unit_cost": 50}],
                    "tax": {"name": "VAT 2", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True},
                },
            ],
        }
        with self.assertRaises(ValidationError):
            analyze_cost_graph(g_dup_vat, include_sensitivity=False)

        # Reverse fiscal creditability asymmetry: non-recoverable schedule output tax blocks recoverable input VAT
        g_asym = {
            "project": {"item_name": "Legacy", "target_currency": "EGP"},
            "stages": [
                {
                    "id": "s1",
                    "name": "S1",
                    "actor": "Sup",
                    "components": [{"id": "c1", "name": "Cement", "unit_cost": 4000, "includes_tax_pct": 0.14, "tax_recoverable": True}],
                    "tax": {"name": "Decree 418", "pct": 0.0504, "basis": "cumulative_cost", "recoverable": False},
                }
            ],
        }
        with self.assertRaises(ValidationError):
            analyze_cost_graph(g_asym, include_sensitivity=False)

    def test_depth_alias_subcent_warning_and_zero_cost_aace_class5(self) -> None:
        g = {
            "project": {
                "item_name": "Subcent & Depth Alias",
                "analysis_quantity": 0.125,
                "depth": "L3_DEEP_RAW",
                "target_currency": "USD",
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "S1",
                    "actor": "Sup",
                    "components": [
                        {"id": "c1", "name": "Main", "unit_cost": 100, "quantity_per_unit": 1, "confidence": "verified_quote"},
                        {"id": "c2", "name": "Tiny", "unit_cost": 0.004, "quantity_per_unit": 1, "confidence": "assumed"},
                    ],
                }
            ],
        }
        res = analyze_cost_graph(g, include_sensitivity=False)
        self.assertEqual(res["project"]["depth_level"], "L3_DEEP_RAW")
        self.assertAlmostEqual(res["project"]["analysis_quantity"], 0.125, places=6)
        diag_codes = {d["code"] for d in res["diagnostics"]}
        self.assertIn("SUB_CENT_UNIT_RATE_QUANTIZATION_WARNING", diag_codes)

        g_zero = {
            "project": {"item_name": "Zero", "target_currency": "USD"},
            "stages": [{"id": "s1", "name": "S1", "actor": "Sup", "components": [{"id": "c1", "name": "C1", "unit_cost": 0, "confidence": "assumed"}]}],
        }
        res_zero = analyze_cost_graph(g_zero, include_sensitivity=False)
        self.assertEqual(res_zero["summary"]["aace_class"], "Class 5")

    def test_all_shipped_examples_analyze_cleanly_with_zero_warnings(self) -> None:
        example_files = sorted((REPO_ROOT / "examples").glob("*.json"))
        self.assertEqual(len(example_files), 4)
        for ex_path in example_files:
            res = load_and_analyze(ex_path, include_sensitivity=True)
            self.assertGreater(res["summary"]["net_unit_rate_ex_recoverable_tax"], 0, msg=ex_path.name)
            self.assertEqual(
                res["diagnostics"],
                [],
                msg=f"Shipped example {ex_path.name} emitted Cold-Eye warnings: {res['diagnostics']}",
            )
            self.assertTrue(res["verification_gate"]["strict_all_passed"], msg=f"{ex_path.name} failed verification gate")
            self.assertEqual(res["verification_gate"]["unsourced_component_ids"], [], msg=ex_path.name)
            self.assertEqual(len(res.get("pillar_summary") or []), 6, msg=ex_path.name)
            self.assertIsNotNone(res.get("execution_comparison"), msg=ex_path.name)
            qbp = res.get("quantity_breakpoints")
            self.assertIsNotNone(qbp, msg=ex_path.name)
            self.assertEqual([pt["multiplier"] for pt in qbp["points"]], [0.25, 1.0, 2.5], msg=ex_path.name)

    def test_adaptive_price_tax_basis_across_all_vat_checks_and_contradiction(self) -> None:
        def make_graph(comp: dict[str, object]) -> dict[str, object]:
            return {
                "project": {
                    "item_name": "Adaptive Tax Basis Test",
                    "asker_role": "Main Contractor",
                    "target_currency": "EGP",
                    "analysis_date": "2026-12-23",
                    "optional_market_reference_range": {
                        "low": 1.0,
                        "high": 100000.0,
                        "as_of": "2026-12-23",
                        "source_url": "https://example.com/ref",
                    },
                },
                "stages": [
                    {
                        "id": "s1",
                        "name": "Supply",
                        "actor": "Supplier",
                        "stage_type": "intermediary",
                        "components": [comp],
                        "tax": {
                            "name": "Statutory Output VAT",
                            "pct": 0.14,
                            "basis": "cumulative_cost",
                            "recoverable": True,
                            "confidence": "official_index",
                        },
                    }
                ],
            }

        # 1. Formal bulk material (rebar/RMC/cement) with explicit ex_vat passes cleanly without domain hardcoding
        g_bulk_ex = make_graph(
            {
                "id": "c_rebar",
                "name": "Deformed Steel Rebar 16mm",
                "category": "material",
                "unit_cost": 31666.67,
                "includes_tax_pct": 0.0,
                "price_tax_basis": "ex_vat",
                "source_tier": "official_bulletin",
                "delivery_basis": "site_delivered",
                "confidence": "official_index",
                "source_url": "https://qsmind.app/en/prices/egypt/steel-rebar#row-1",
                "as_of": "2026-12-23",
            }
        )
        res_bulk_ex = analyze_cost_graph(g_bulk_ex, include_sensitivity=False)
        codes_bulk_ex = {d["code"] for d in res_bulk_ex["diagnostics"]}
        self.assertNotIn("FORMAL_BULK_MISSING_VAT_STRIP_CHECK", codes_bulk_ex)
        self.assertNotIn("TAX_BASIS_CONTRADICTION", codes_bulk_ex)
        self.assertEqual(res_bulk_ex["stages"][0]["components"][0]["price_tax_basis"], "ex_vat")

        # 2. Formal bulk material with unspecified tax basis and includes_tax_pct=0 still triggers check
        g_bulk_unspec = make_graph(
            {
                "id": "c_rebar",
                "name": "Deformed Steel Rebar 16mm",
                "category": "material",
                "unit_cost": 36000.0,
                "includes_tax_pct": 0.0,
                "source_tier": "official_bulletin",
                "delivery_basis": "site_delivered",
                "confidence": "official_index",
                "source_url": "https://example.com/rebar-bulletin",
                "as_of": "2026-12-23",
            }
        )
        codes_bulk_unspec = {d["code"] for d in analyze_cost_graph(g_bulk_unspec, include_sensitivity=False)["diagnostics"]}
        self.assertIn("FORMAL_BULK_MISSING_VAT_STRIP_CHECK", codes_bulk_unspec)

        # 3. B2C retail shelf price explicitly marked ex_vat (e.g. US/Canada ex-tax) skips retail VAT warning
        g_retail_ex = make_graph(
            {
                "id": "c_valve",
                "name": "Brass Gate Valve",
                "category": "material",
                "unit_cost": 50.0,
                "includes_tax_pct": 0.0,
                "price_tax_basis": "ex_vat",
                "source_tier": "retail_b2c",
                "delivery_basis": "site_delivered",
                "confidence": "verified_quote",
                "source_url": "https://example.com/shelf",
                "as_of": "2026-12-23",
            }
        )
        self.assertNotIn(
            "RETAIL_B2C_MISSING_EMBEDDED_TAX_STRIP",
            {d["code"] for d in analyze_cost_graph(g_retail_ex, include_sensitivity=False)["diagnostics"]},
        )

        # 4. Primary billet / clay brick explicitly marked vat_inclusive skips false VAT strip warning
        g_kiln_incl = make_graph(
            {
                "id": "c_brick",
                "name": "Clay Brick 20x10x6",
                "category": "material",
                "unit_cost": 2000.0,
                "includes_tax_pct": 0.14,
                "price_tax_basis": "vat_inclusive",
                "source_tier": "manufacturer_list",
                "delivery_basis": "site_delivered",
                "confidence": "verified_quote",
                "source_url": "https://example.com/brick-list",
                "as_of": "2026-12-23",
            }
        )
        self.assertNotIn(
            "PRIMARY_SMELTER_OR_KILN_FALSE_VAT_STRIP_CHECK",
            {d["code"] for d in analyze_cost_graph(g_kiln_incl, include_sensitivity=False)["diagnostics"]},
        )

        # 5. Contradictions: ex_vat with includes_tax_pct > 0 OR vat_inclusive with includes_tax_pct == 0
        g_contra_ex = make_graph(
            {
                "id": "c_bad_ex",
                "name": "Cement OPC",
                "category": "material",
                "unit_cost": 3500.0,
                "includes_tax_pct": 0.14,
                "price_tax_basis": "ex_vat",
                "delivery_basis": "site_delivered",
                "confidence": "official_index",
                "as_of": "2026-12-23",
            }
        )
        self.assertIn(
            "TAX_BASIS_CONTRADICTION",
            {d["code"] for d in analyze_cost_graph(g_contra_ex, include_sensitivity=False)["diagnostics"]},
        )

        g_contra_incl = make_graph(
            {
                "id": "c_bad_incl",
                "name": "Cement OPC",
                "category": "material",
                "unit_cost": 3500.0,
                "includes_tax_pct": 0.0,
                "price_tax_basis": "vat_inclusive",
                "delivery_basis": "site_delivered",
                "confidence": "official_index",
                "as_of": "2026-12-23",
            }
        )
        self.assertIn(
            "TAX_BASIS_CONTRADICTION",
            {d["code"] for d in analyze_cost_graph(g_contra_incl, include_sensitivity=False)["diagnostics"]},
        )

        # 6. Invalid price_tax_basis enum raises ValidationError
        g_invalid_tb = make_graph(
            {
                "id": "c_inv",
                "name": "Mat",
                "category": "material",
                "unit_cost": 100.0,
                "price_tax_basis": "maybe_vat",
            }
        )
        with self.assertRaises(ValidationError):
            analyze_cost_graph(g_invalid_tb, include_sensitivity=False)

    def test_stale_volatile_source_is_non_blocking_info_note(self) -> None:
        g = {
            "project": {
                "item_name": "Quarterly Price List Item",
                "asker_role": "Main Contractor",
                "target_currency": "USD",
                "analysis_date": "2026-12-23",
                "optional_market_reference_range": {
                    "low": 80.0,
                    "high": 120.0,
                    "as_of": "2026-12-23",
                    "source_url": "https://example.com/ref",
                },
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "Supply",
                    "actor": "Manufacturer",
                    "components": [
                        {
                            "id": "c1",
                            "name": "Quarterly List Material",
                            "category": "material",
                            "unit_cost": 100.0,
                            "delivery_basis": "site_delivered",
                            "confidence": "verified_quote",
                            "source_url": "https://example.com/pricelist",
                            "as_of": "2026-10-01",
                        }
                    ],
                    "tax": {"name": "VAT", "pct": 0.0, "basis": "cumulative_cost", "recoverable": True},
                }
            ],
        }
        res = analyze_cost_graph(g, include_sensitivity=False)
        stale_diags = [d for d in res["diagnostics"] if d["code"] == "STALE_VOLATILE_SOURCE"]
        self.assertEqual(len(stale_diags), 1)
        self.assertEqual(stale_diags[0]["severity"], "info")

    def test_first_principles_buildup_range_mean_rtl_and_verification_gate(self) -> None:
        # Mixed Arabic + English technical terms -> RTL ('ar'), engineering unit m3 -> BOQ unit m2 (factor 0.10)
        g = {
            "project": {
                "item_name": "خرسانة عادية OPC سمك 10 سم",
                "asker_role": "Main Contractor",
                "item_unit": "m2",
                "engineering_unit": "m3",
                "engineering_to_boq_factor": 0.10,
                "analysis_quantity": 1000.0,
                "target_currency": "EGP",
                "location": "New Capital, القاهرة",
                "analysis_date": "2026-12-23",
                "strict_primary_buildup": True,
                "optional_market_reference_range": {
                    "low": 220.0,
                    "high": 320.0,
                    "as_of": "2026-12-23",
                    "source_url": "https://qsmind.app/ar/prices/egypt",
                },
            },
            "stages": [
                {
                    "id": "s1_materials",
                    "name": "توريد المواد",
                    "actor": "موردون",
                    "stage_type": "intermediary",
                    "components": [
                        {
                            "id": "cement",
                            "name": "أسمنت CEM I 42.5N",
                            "category": "material",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 0.25,
                            "unit": "طن",
                            "market_quotes": [3350.0, 3500.0, 3650.0],
                            "price_tax_basis": "ex_vat",
                            "includes_tax_pct": 0.0,
                            "tax_recoverable": True,
                            "delivery_basis": "site_delivered",
                            "source_tier": "official_bulletin",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt/cement#row-1",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "agg",
                            "name": "سن ورمل محاجر واصل",
                            "category": "material",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 1.0,
                            "unit": "m3",
                            "market_quotes": [1300.0, 1400.0, 1500.0],
                            "price_tax_basis": "ex_vat",
                            "includes_tax_pct": 0.0,
                            "tax_recoverable": False,
                            "delivery_basis": "site_delivered",
                            "source_tier": "b2b_wholesale",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "timber",
                            "name": "خشب حواف الفرشة",
                            "category": "consumable",
                            "basis_unit": "engineering",
                            "unit": "m3",
                            "market_quotes": [19000.0, 20000.0],
                            "buildup": {
                                "type": "reuses",
                                "material_qty_per_use": 0.04,
                                "reuses_count": 8,
                                "output_unit": "m3",
                            },
                            "price_tax_basis": "ex_vat",
                            "includes_tax_pct": 0.0,
                            "tax_recoverable": False,
                            "delivery_basis": "site_delivered",
                            "source_tier": "b2b_wholesale",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        },
                    ],
                },
                {
                    "id": "s2_exec",
                    "name": "الصب والمعدات",
                    "actor": "مقاول مصنعيات",
                    "stage_type": "site_execution",
                    "depends_on": ["s1_materials"],
                    "components": [
                        {
                            "id": "crew",
                            "name": "طاقم النجارة والصب",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "includes_tax_pct": 0.0,
                            "tax_recoverable": False,
                            "source_tier": "official_bulletin",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "crew_productivity",
                                "output_unit": "m3",
                                "daily_output": 20.0,
                                "site_factor": 1.0,
                                "crew": [
                                    {"role": "نجار", "count": 1, "market_quotes": [650.0, 750.0], "source_url": "https://qsmind.app/ar/prices/egypt", "as_of": "2026-12-23"},
                                    {"role": "عامل صب", "count": 4, "market_quotes": [400.0, 500.0], "source_url": "https://qsmind.app/ar/prices/egypt", "as_of": "2026-12-23"},
                                ],
                            },
                        },
                        {
                            "id": "vibrator",
                            "name": "هزاز ميكانيكي",
                            "category": "equipment",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "includes_tax_pct": 0.0,
                            "tax_recoverable": False,
                            "source_tier": "b2b_wholesale",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "equipment_productivity",
                                "equipment_count": 2,
                                "market_quotes": [250.0, 350.0],
                                "daily_fuel_liters": 5.0,
                                "fuel_price_per_liter": 15.0,
                                "daily_operator_cost": 0.0,
                                "daily_output": 25.0,
                                "output_unit": "m3",
                            },
                        },
                    ],
                    "margin": {"mode": "markup", "basis": "stage_total", "pct": 0.10, "confidence": "benchmark"},
                    "tax": {"name": "VAT 14%", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True, "confidence": "official_index"},
                },
            ],
        }
        res = analyze_cost_graph(g, include_sensitivity=True)
        # RTL triggered by mixed Arabic + English
        self.assertTrue(res["project"]["is_rtl"])
        self.assertEqual(res["project"]["ui_lang"], "ar")

        # Math check per m3:
        # cement: 0.25 * 3500 = 875.00 /m3 -> 87.50 /m2
        # agg:    1.00 * 1400 = 1400.00 /m3 -> 140.00 /m2
        # timber: (0.04 / 8 = 0.005) * 19500 = 97.50 /m3 -> 9.75 /m2
        # crew:   (1*700 + 4*450 = 2500) / 20 = 125.00 /m3 -> 12.50 /m2
        # vib:    2*(300 + 75) = 750 / 25 = 30.00 /m3 -> 3.00 /m2
        # stage2 margin: 10% on (12.50 + 3.00 = 15.50) = 1.55 /m2
        # Total Direct Cost /m2 = 87.50 + 140.00 + 9.75 + 15.50 + 1.55 = 254.30 EGP/m2 (2543.00 EGP/m3)
        self.assertEqual(res["summary"]["net_unit_rate_ex_recoverable_tax"], 254.30)
        self.assertEqual(res["summary"]["net_engineering_unit_rate"], 2543.00)
        self.assertEqual(res["summary"]["total_project_net_cost"], 254300.00)
        self.assertEqual(res["diagnostics"], [])
        self.assertTrue(res["verification_gate"]["passed"])
        self.assertTrue(res["verification_gate"]["strict_all_passed"])
        self.assertGreaterEqual(len(res["primary_inputs"]), 6)
        self.assertGreaterEqual(len(res["calculation_steps"]), 7)
        self.assertGreater(len(res["sensitivity"]), 0)

        # Pure English graph -> LTR ('en'); non-mean override + assumed under strict_primary_buildup fire diagnostics
        g_en = {
            "project": {
                "item_name": "Pure English Steel Beam",
                "item_unit": "ton",
                "target_currency": "USD",
                "strict_primary_buildup": True,
                "optional_market_reference_range": {"low": 500.0, "high": 1500.0, "as_of": "2026-12-23", "source_url": "https://example.com/r"},
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "Mill Supply",
                    "actor": "Steel Mill",
                    "components": [
                        {
                            "id": "steel",
                            "name": "Hot Rolled Section",
                            "category": "material",
                            "market_quotes": [800.0, 900.0, 1000.0],
                            "unit_cost": 1000.0,  # Deviates from mean 900.0!
                            "delivery_basis": "site_delivered",
                            "confidence": "assumed",
                        }
                    ],
                    "tax": {"name": "0% Tax", "pct": 0.0, "basis": "cumulative_cost", "recoverable": True},
                }
            ],
        }
        res_en = analyze_cost_graph(g_en, include_sensitivity=False)
        self.assertFalse(res_en["project"]["is_rtl"])
        self.assertEqual(res_en["project"]["ui_lang"], "en")
        codes_en = {d["code"] for d in res_en["diagnostics"]}
        self.assertIn("NON_MEAN_MARKET_QUOTE_CHECK", codes_en)
        self.assertIn("UNSOURCED_ASSUMED_INPUT_CHECK", codes_en)
        self.assertFalse(res_en["verification_gate"]["passed"])

    def test_six_pillar_every_pound_buildups_and_completeness_checks(self) -> None:
        # 1. Incomplete 6-pillar graph triggers all 4 completeness checks (including ex-factory cement alongside quarry haulage)
        g_incomplete = {
            "project": {
                "item_name": "خرسانة عادية سمك 10 سم",
                "item_unit": "م2",
                "engineering_unit": "م3",
                "engineering_to_boq_factor": 0.10,
                "analysis_quantity": 1000.0,
                "target_currency": "EGP",
                "analysis_date": "2026-12-23",
                "strict_primary_buildup": True,
                "enforce_six_pillars": True,
                "optional_market_reference_range": {
                    "low": 100.0,
                    "high": 500.0,
                    "as_of": "2026-12-23",
                    "source_url": "https://qsmind.app/ar/prices/egypt",
                },
            },
            "stages": [
                {
                    "id": "s1",
                    "name": "خامات ومصنعيات ناقصة",
                    "actor": "مقاول باطن",
                    "components": [
                        {
                            "id": "cem",
                            "pillar": 1,
                            "name": "أسمنت بورتلاندي عادي أرض المصنع",
                            "category": "material",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 0.25,
                            "unit": "طن",
                            "market_quotes": [3300.0, 3500.0],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "ex_factory",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt/cement",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "agg_haul",
                            "pillar": 1,
                            "name": "نقل سن ورمل محاجر بقلاّب",
                            "category": "logistics",
                            "basis_unit": "engineering",
                            "unit": "نقلة",
                            "price_tax_basis": "ex_vat",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "freight_trip",
                                "material_qty_per_output": 1.2,
                                "payload_capacity": 20.0,
                                "payload_unit": "م3",
                                "market_quotes": [3800.0, 4200.0],
                                "output_unit": "م3",
                            },
                        },
                        {
                            "id": "crew_bare",
                            "pillar": 4,
                            "name": "طاقم صب بدون سكن أو مواصلات",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt/labour",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "crew_productivity",
                                "output_unit": "م3",
                                "daily_output": 25.0,
                                "crew": [
                                    {"role": "فورمجي", "count": 2, "market_quotes": [600.0, 700.0], "source_url": "https://qsmind.app/ar/prices/egypt/labour", "as_of": "2026-12-23"},
                                ],
                            },
                        },
                    ],
                    "tax": {"name": "VAT 14%", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True},
                }
            ],
        }
        res_inc = analyze_cost_graph(g_incomplete, include_sensitivity=False)
        inc_codes = {d["code"] for d in res_inc["diagnostics"]}
        self.assertIn("EX_WORKS_MISSING_FREIGHT_CHECK", inc_codes)
        self.assertIn("MISSING_SITE_HANDLING_CHECK", inc_codes)
        self.assertIn("BARE_WAGE_MISSING_BURDEN_CHECK", inc_codes)
        self.assertIn("MISSING_ACCESSORIES_OR_QC_CHECK", inc_codes)
        self.assertFalse(res_inc["verification_gate"]["passed"])

        # 2. Full 6-pillar graph passes all checks with zero diagnostics and exact deterministic math
        g_full = {
            "project": {
                "item_name": "خرسانة عادية سمك 10 سم كاملة المحاور الستة",
                "item_unit": "م2",
                "engineering_unit": "م3",
                "engineering_to_boq_factor": 0.10,
                "analysis_quantity": 1000.0,
                "target_currency": "EGP",
                "analysis_date": "2026-12-23",
                "strict_primary_buildup": True,
                "enforce_six_pillars": True,
                "optional_market_reference_range": {
                    "low": 100.0,
                    "high": 500.0,
                    "as_of": "2026-12-23",
                    "source_url": "https://qsmind.app/ar/prices/egypt",
                },
            },
            "stages": [
                {
                    "id": "s1_supply",
                    "name": "الخامات والنقل والإكسسوارات والمعدات",
                    "actor": "موردون ومعدات",
                    "components": [
                        {
                            "id": "cem",
                            "pillar": 1,
                            "name": "أسمنت بورتلاندي عادي تسليم أرض المصنع",
                            "category": "material",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 0.25,
                            "unit": "طن",
                            "market_quotes": [3300.0, 3500.0],
                            "loss_breakdown": [
                                {"reason": "فقد صومعة", "pct": 0.01},
                                {"reason": "فقد خلط", "pct": 0.01},
                            ],
                            "loss_mode": "additive",
                            "price_tax_basis": "ex_vat",
                            "tax_recoverable": True,
                            "delivery_basis": "ex_factory",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt/cement",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "cem_silo",
                            "pillar": 1,
                            "name": "نولون نقل وتعتيق الأسمنت السائب بشاحنة سيلو",
                            "category": "logistics",
                            "basis_unit": "engineering",
                            "unit": "نقلة",
                            "price_tax_basis": "ex_vat",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "freight_trip",
                                "material_qty_per_output": 0.255,
                                "payload_capacity": 40.0,
                                "payload_unit": "طن",
                                "market_quotes": [9000.0, 10000.0],
                                "unloading_cost_per_trip": 500.0,
                                "unloading_source_url": "https://qsmind.app/ar/prices/egypt",
                                "output_unit": "م3",
                            },
                        },
                        {
                            "id": "nails_wire",
                            "pillar": 2,
                            "name": "مسمار خشابي وشنبر صاج وسلك رباط",
                            "category": "consumable",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 0.40,
                            "unit": "كجم",
                            "market_quotes": [50.0, 60.0],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "site_delivered",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        },
                        {
                            "id": "vibrator_curing",
                            "pillar": 3,
                            "name": "هزاز ميكانيكي ومضخة معالجة",
                            "category": "equipment",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "equipment_productivity",
                                "equipment_count": 1,
                                "market_quotes": [350.0, 450.0],
                                "daily_fuel_liters": 6.0,
                                "fuel_price_per_liter": 15.0,
                                "daily_output": 25.0,
                                "output_unit": "م3",
                            },
                        },
                        {
                            "id": "lab_qc",
                            "pillar": 3,
                            "name": "اختبار تكسير مكعبات خرسانة بالمعمل المعتمد",
                            "category": "other",
                            "cost_basis": "lump_sum_amortized",
                            "quantity": 2.0,
                            "unit": "اختبار",
                            "market_quotes": [500.0, 700.0],
                            "price_tax_basis": "ex_vat",
                            "delivery_basis": "site_delivered",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        },
                    ],
                },
                {
                    "id": "s2_sub",
                    "name": "تنفيذ مقاول الباطن",
                    "actor": "مقاول باطن مصنعيات",
                    "depends_on": ["s1_supply"],
                    "components": [
                        {
                            "id": "crew",
                            "pillar": 4,
                            "name": "طاقم نجارة وصب الخرسانة العادية",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "price_tax_basis": "ex_vat",
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt/labour",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "crew_productivity",
                                "output_unit": "م3",
                                "daily_output": 25.0,
                                "site_hours": {
                                    "paid_shift_hours": 8.0,
                                    "net_productive_hours": 6.4,
                                    "loss_reason": "تفتيش البوابات وانتظار الصب",
                                },
                                "crew": [
                                    {"role": "نجار مسلح", "count": 1, "market_quotes": [650.0, 750.0], "source_url": "https://qsmind.app/ar/prices/egypt/labour", "as_of": "2026-12-23"},
                                    {"role": "عامل صب", "count": 4, "market_quotes": [400.0, 500.0], "source_url": "https://qsmind.app/ar/prices/egypt/labour", "as_of": "2026-12-23"},
                                ],
                            },
                        },
                        {
                            "id": "housing",
                            "pillar": 4,
                            "name": "سكن عمال مشترك ومرافق",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "unit": "شهر",
                            "price_tax_basis": "ex_vat",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "worker_allowance",
                                "allowance_kind": "housing",
                                "period_unit": "شهر",
                                "market_quotes": [5000.0, 7000.0],
                                "extra_period_cost": 500.0,
                                "extra_source_url": "https://qsmind.app/ar/prices/egypt",
                                "workers_shared": 5.0,
                                "days_per_period": 26.0,
                                "crew_headcount": 5.0,
                                "daily_output": 25.0,
                                "site_factor": 1.25,
                                "output_unit": "م3",
                            },
                        },
                        {
                            "id": "night_ot",
                            "pillar": 5,
                            "name": "بدل سهرة صب مسائي وإنارة وإشراف",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "unit": "وردية",
                            "price_tax_basis": "ex_vat",
                            "confidence": "benchmark",
                            "source_url": "https://qsmind.app/ar/prices/egypt/labour",
                            "as_of": "2026-12-23",
                            "buildup": {
                                "type": "overtime_shift",
                                "crew_daily_wage_quotes": [2300.0, 2700.0],
                                "standard_shift_hours": 8.0,
                                "overtime_hours": 2.0,
                                "overtime_multiplier": 1.5,
                                "crew_headcount": 5.0,
                                "evening_meal_per_worker": 80.0,
                                "meal_source_url": "https://qsmind.app/ar/prices/egypt",
                                "occurrence_share": 0.4,
                                "daily_output": 25.0,
                                "output_unit": "م3",
                            },
                        },
                    ],
                    "percentage_adders": [
                        {
                            "id": "soc_ins",
                            "pillar": 6,
                            "name": "تأمينات المقاولات الاجتماعية",
                            "basis": "stage_direct",
                            "pct": 0.10,
                            "confidence": "official_index",
                            "source_url": "https://qsmind.app/ar/prices/egypt",
                            "as_of": "2026-12-23",
                        }
                    ],
                    "margin": {
                        "pillar": 6,
                        "mode": "markup",
                        "basis": "stage_total",
                        "pct": 0.10,
                        "confidence": "benchmark",
                        "source_url": "https://qsmind.app/ar/prices/egypt",
                        "as_of": "2026-12-23",
                    },
                    "tax": {"name": "VAT 14%", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True, "confidence": "official_index"},
                },
            ],
        }
        res_full = analyze_cost_graph(g_full, include_sensitivity=True)
        self.assertEqual(res_full["diagnostics"], [])
        self.assertTrue(res_full["verification_gate"]["passed"])
        self.assertTrue(res_full["verification_gate"]["strict_all_passed"])
        self.assertEqual([p["pillar"] for p in res_full["pillar_summary"]], [1, 2, 3, 4, 5, 6])
        # Verify exact arithmetic:
        # cem: 0.25 * 1.02 * 3400 = 867.00 /m3 -> 86.70 /m2
        # cem_silo: (0.255 / 40) * 10000 = 63.75 /m3 -> 6.38 /m2
        # nails_wire: 0.40 * 55 = 22.00 /m3 -> 2.20 /m2
        # vibrator_curing: (400 + 90)/25 = 19.60 /m3 -> 1.96 /m2
        # lab_qc: (2 * 600) / 1000 = 1.20 /m2 (12.00 /m3)
        # crew: (2500 / 25) * (8 / 6.4 = 1.25) = 125.00 /m3 -> 12.50 /m2
        # housing: (6500 / (5*26=130) = 50) * ((5/25)*1.25 = 0.25) = 12.50 /m3 -> 1.25 /m2
        # night_ot: (0.4 * (((2500/8)*2*1.5 = 937.5) + 400 = 1337.5) = 535) / 25 = 21.40 /m3 -> 2.14 /m2
        # stage2 direct = 12.50 + 1.25 + 2.14 = 15.89 /m2; soc_ins 10% = 1.59 /m2; pre-margin = 17.48; margin 10% = 1.75 /m2
        # Total /m2 = (86.70 + 6.38 + 2.20 + 1.96 + 1.20) + (15.89 + 1.59 + 1.75) = 98.44 + 19.23 = 117.67 /m2
        self.assertEqual(res_full["summary"]["net_unit_rate_ex_recoverable_tax"], 117.67)

    def test_execution_comparison_and_quantity_breakpoints(self) -> None:
        base = {
            "schema_version": "1.0",
            "project": {
                "item_name": "Slab Blinding Comparison Test",
                "asker_role": "Main Contractor",
                "item_unit": "m2",
                "engineering_unit": "m3",
                "engineering_to_boq_factor": 0.1,
                "analysis_quantity": 1000.0,
                "target_currency": "EGP",
                "analysis_date": "2026-12-23",
                "direct_labor_social_insurance_pct": 0.1875,
                "direct_labor_social_insurance_label": "Employer Share 18.75%",
            },
            "stages": [
                {
                    "id": "s1_supply",
                    "name": "Materials & Lab",
                    "actor": "Suppliers",
                    "stage_type": "intermediary",
                    "components": [
                        {
                            "id": "mat",
                            "name": "Concrete Mix",
                            "category": "material",
                            "basis_unit": "engineering",
                            "quantity_per_unit": 1.0,
                            "unit_cost": 1000.0,
                            "currency": "EGP",
                        },
                        {
                            "id": "mob",
                            "name": "Mobilization Lot",
                            "category": "logistics",
                            "cost_basis": "lump_sum_amortized",
                            "quantity_per_unit": 1.0,
                            "unit_cost": 10000.0,
                            "currency": "EGP",
                        },
                    ],
                },
                {
                    "id": "s2_exec",
                    "name": "Site Workmanship",
                    "actor": "Labor Subcontractor",
                    "stage_type": "site_execution",
                    "depends_on": ["s1_supply"],
                    "components": [
                        {
                            "id": "crew",
                            "name": "Pour Crew",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "currency": "EGP",
                            "buildup": {
                                "type": "crew_productivity",
                                "output_unit": "m3",
                                "daily_output": 20.0,
                                "crew": [{"role": "Mason", "count": 2, "market_quotes": [500.0, 500.0]}],
                            },
                        },
                        {
                            "id": "housing",
                            "name": "Worker Housing",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "currency": "EGP",
                            "buildup": {
                                "type": "worker_allowance",
                                "period_unit": "day",
                                "market_quotes": [100.0, 100.0],
                                "workers_shared": 1.0,
                                "days_per_period": 1.0,
                                "crew_headcount": 2.0,
                                "daily_output": 20.0,
                                "output_unit": "m3",
                            },
                        },
                        {
                            "id": "night_ot",
                            "name": "Evening Overtime Shift",
                            "category": "labor",
                            "basis_unit": "engineering",
                            "currency": "EGP",
                            "buildup": {
                                "type": "overtime_shift",
                                "crew_daily_wage_quotes": [1000.0, 1000.0],
                                "standard_shift_hours": 8.0,
                                "overtime_hours": 2.0,
                                "overtime_multiplier": 1.5,
                                "crew_headcount": 2.0,
                                "evening_meal_per_worker": 62.5,
                                "occurrence_share": 0.4,
                                "daily_output": 20.0,
                                "output_unit": "m3",
                            },
                        },
                    ],
                    "percentage_adders": [
                        {"name": "Contracting Social Ins", "basis": "stage_direct", "pct": 0.10}
                    ],
                    "margin": {"mode": "markup", "basis": "stage_total", "pct": 0.10},
                },
            ],
        }
        res = analyze_cost_graph(base, include_sensitivity=False)
        # mat = 100/m2, mob = 10/m2 => s1 = 110.00
        # crew = (1000/20)*0.1 = 5.00/m2; housing = (100*(2/20))*0.1 = 1.00/m2
        # night_ot = (0.4 * ((1000/8)*2*1.5 + 2*62.5) / 20) * 0.1 = (0.4 * 500 / 20) * 0.1 = 1.00/m2
        # s2 direct = 7.00/m2; s2 adder = 0.70; s2 pre_margin = 7.70; s2 margin = 0.77 => total sub net = 118.47/m2
        self.assertAlmostEqual(res["summary"]["net_unit_rate_ex_recoverable_tax"], 118.47, places=2)
        ec = res["execution_comparison"]
        self.assertIsNotNone(ec)
        # Direct wages exclude BOTH worker_allowance AND overtime_shift: only crew = 5.00/m2 -> 18.75% = 0.94/m2
        # In-house net = 118.47 - 0.70 - 0.77 + 0.94 = 117.94/m2 (savings = 0.53/m2)
        self.assertEqual(ec["direct_wage_component_ids"], ["crew"])
        self.assertAlmostEqual(ec["direct_labor_wages_boq"], 5.00, places=2)
        self.assertAlmostEqual(ec["in_house_social_insurance_boq"], 0.94, places=2)
        self.assertAlmostEqual(ec["subcontractor_net_boq"], 118.47, places=2)
        self.assertAlmostEqual(ec["in_house_net_boq"], 117.94, places=2)
        self.assertAlmostEqual(ec["savings_boq"], 0.53, places=2)

        # Quantity breakpoints: 25% (250 m2 -> mob=40 -> +30 = 148.47), 100% (118.47), 250% (2500 m2 -> mob=4 -> -6 = 112.47)
        qbp = res["quantity_breakpoints"]
        self.assertTrue(qbp["has_fixed_costs"])
        self.assertAlmostEqual(qbp["fixed_cascade_factor"], 1.0, places=4)
        pts = {pt["multiplier"]: pt for pt in qbp["points"]}
        self.assertAlmostEqual(pts[0.25]["net_boq"], 148.47, places=2)
        self.assertAlmostEqual(pts[1.0]["net_boq"], 118.47, places=2)
        self.assertAlmostEqual(pts[2.5]["net_boq"], 112.47, places=2)

        # Specialist Subcontractor as Asker suppresses subcontractor-vs-inhouse comparison
        g_sub = copy.deepcopy(base)
        g_sub["project"]["asker_role"] = "Specialist Subcontractor"
        g_sub["stages"][1]["actor"] = "Crew Gang"
        res_sub = analyze_cost_graph(g_sub, include_sensitivity=False)
        self.assertIsNone(res_sub["execution_comparison"])

        # Out-of-bounds direct_labor_social_insurance_pct raises ValidationError
        for bad_pct in (-0.05, 1.25):
            g_bad = copy.deepcopy(base)
            g_bad["project"]["direct_labor_social_insurance_pct"] = bad_pct
            with self.assertRaises(ValidationError):
                analyze_cost_graph(g_bad, include_sensitivity=False)

    def test_xhigh_audit_currency_precision_vat_regimes_roles_and_buildups(self) -> None:
        # 1. 3-decimal KWD and 0-decimal JPY exact ISO-4217 currency precision
        g_kwd = {
            "project": {"item_name": "Kuwait Tile", "item_unit": "m2", "target_currency": "KWD", "analysis_quantity": 1000.0},
            "stages": [{
                "id": "s1", "name": "Supply", "actor": "Supplier",
                "components": [
                    {"id": "c1", "name": "Tile", "unit": "m2", "quantity_per_unit": 1.0, "unit_cost": 4.375, "currency": "KWD"},
                    {"id": "c2", "name": "Clip", "unit": "m2", "quantity_per_unit": 1.0, "unit_cost": 0.004, "currency": "KWD"},
                ],
            }],
        }
        r_kwd = analyze_cost_graph(g_kwd, include_sensitivity=False)
        self.assertEqual(r_kwd["project"]["currency_decimals"], 3)
        self.assertAlmostEqual(r_kwd["summary"]["net_unit_rate_ex_recoverable_tax"], 4.379, places=3)
        self.assertAlmostEqual(r_kwd["summary"]["total_project_net_cost"], 4379.0, places=3)

        g_jpy = {
            "project": {"item_name": "Tokyo Facade", "item_unit": "m2", "target_currency": "JPY", "analysis_quantity": 10.0},
            "stages": [{
                "id": "s1", "name": "Supply", "actor": "Supplier",
                "components": [{"id": "c1", "name": "Panel", "unit": "m2", "quantity_per_unit": 1.0, "unit_cost": 185430.0, "losses_pct": [0.03], "currency": "JPY"}],
            }],
        }
        r_jpy = analyze_cost_graph(g_jpy, include_sensitivity=False)
        self.assertEqual(r_jpy["project"]["currency_decimals"], 0)
        self.assertEqual(r_jpy["summary"]["net_unit_rate_ex_recoverable_tax"], float(round(r_jpy["summary"]["net_unit_rate_ex_recoverable_tax"])))

        # 2. Sub-cent ton -> kg (0.001) adaptive calculation precision
        g_steel = {
            "project": {
                "item_name": "Steel Truss", "item_unit": "kg", "engineering_unit": "ton",
                "engineering_to_boq_factor": 0.001, "analysis_quantity": 50000.0, "target_currency": "USD",
            },
            "stages": [{
                "id": "s1", "name": "Fab", "actor": "Fabricator",
                "components": [
                    {"id": "st", "name": "Steel", "basis_unit": "engineering", "quantity_per_unit": 1.0, "unit": "ton", "unit_cost": 1000.0},
                    {"id": "pr", "name": "Primer", "basis_unit": "engineering", "quantity_per_unit": 4.5, "unit": "L", "unit_cost": 1.0},
                ],
            }],
        }
        r_steel = analyze_cost_graph(g_steel, include_sensitivity=False)
        self.assertAlmostEqual(r_steel["summary"]["net_engineering_unit_rate"], 1004.50, places=2)
        self.assertAlmostEqual(r_steel["summary"]["total_project_net_cost"], 50225.00, places=2)

        # 3. Unbundled Direct Material (embedded rec VAT) + Labor Subcontract (stage_total rec VAT) cash outlay
        g_unb = {
            "project": {"item_name": "Unbundled", "item_unit": "m2", "target_currency": "EGP"},
            "stages": [
                {
                    "id": "s1", "name": "Material", "actor": "Supplier",
                    "components": [{"id": "m1", "name": "Mat", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 1140.0, "price_tax_basis": "vat_inclusive", "includes_tax_pct": 0.14, "tax_recoverable": True}],
                },
                {
                    "id": "s2", "name": "Labor", "actor": "Labor Subcontractor", "depends_on": ["s1"],
                    "components": [{"id": "l1", "name": "Crew", "category": "labor", "quantity_per_unit": 1.0, "unit": "m2", "unit_cost": 500.0}],
                    "tax": {"name": "14% Labor VAT", "pct": 0.14, "basis": "stage_total", "recoverable": True, "source_url": "https://example.com/vat"},
                },
            ],
        }
        r_unb = analyze_cost_graph(g_unb, include_sensitivity=False)
        self.assertAlmostEqual(r_unb["summary"]["net_unit_rate_ex_recoverable_tax"], 1500.00, places=2)
        self.assertAlmostEqual(r_unb["summary"]["recoverable_tax_per_unit"], 210.00, places=2)
        self.assertAlmostEqual(r_unb["summary"]["gross_unit_rate_incl_tax"], 1710.00, places=2)
        self.assertEqual(r_unb["stages"][1]["tax"]["source_url"], "https://example.com/vat")

        # 4. Distinct subcontractor trade qualifiers allowed; slash/synonym self-margins blocked
        g_sub_ok = {
            "project": {"item_name": "MEP Commissioning", "asker_role": "Subcontractor (MEP)", "item_unit": "m2", "target_currency": "EGP"},
            "stages": [{
                "id": "s1", "name": "Testing", "actor": "Subcontractor (Testing)",
                "components": [{"id": "c1", "name": "Test", "unit_cost": 100.0}],
                "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.10, "source_url": "https://example.com/m"},
            }],
        }
        r_sub_ok = analyze_cost_graph(g_sub_ok, include_sensitivity=False)
        self.assertAlmostEqual(r_sub_ok["summary"]["net_unit_rate_ex_recoverable_tax"], 110.00, places=2)
        self.assertEqual(r_sub_ok["stages"][0]["margin"]["source_url"], "https://example.com/m")

        for role, actor in (("Owner / Developer", "Developer"), ("Subcontractor", "Specialist Subcontractor"), ("مقاول باطن", "مقاول الباطن")):
            with self.assertRaises(ValidationError):
                analyze_cost_graph({
                    "project": {"item_name": "Block", "asker_role": role, "item_unit": "m2", "target_currency": "EGP"},
                    "stages": [{"id": "s1", "name": "S1", "actor": actor, "components": [{"id": "c1", "name": "C1", "unit_cost": 100.0}], "margin": {"mode": "markup", "pct": 0.10}}],
                }, include_sensitivity=False)

        # 5. Buildup explicit unit_cost preserves unloading/overtime; negative OT wage & lowercase fx_rates handled
        g_bu = {
            "project": {"item_name": "Buildup Check", "item_unit": "m2", "target_currency": "EGP"},
            "fx_rates": {"usd": {"rate": 50.0, "as_of": "2026-12-28", "source_url": "https://example.com/fx"}},
            "stages": [{
                "id": "s1", "name": "S1", "actor": "Supplier",
                "components": [
                    {
                        "id": "fr1", "name": "Freight", "category": "logistics", "unit": "trip", "unit_cost": 3000.0,
                        "buildup": {"type": "freight_trip", "material_qty_per_output": 1.0, "payload_capacity": 10.0, "unloading_cost_per_trip": 500.0, "output_unit": "m2"},
                    },
                    {
                        "id": "ot1", "name": "OT", "category": "labor", "unit": "shift", "unit_cost": 1600.0,
                        "buildup": {"type": "overtime_shift", "standard_shift_hours": 8.0, "overtime_hours": 2.0, "overtime_multiplier": 1.5, "occurrence_share": 1.0, "daily_output": 8.0, "output_unit": "m2"},
                    },
                    {"id": "fx1", "name": "Imported", "unit": "m2", "quantity_per_unit": 1.0, "unit_cost": 2.0, "currency": "USD"},
                ],
            }],
        }
        r_bu = analyze_cost_graph(g_bu, include_sensitivity=False)
        self.assertAlmostEqual(r_bu["stages"][0]["components"][0]["cost_target"], 350.0, places=2)
        self.assertAlmostEqual(r_bu["stages"][0]["components"][1]["cost_target"], 75.0, places=2)
        self.assertAlmostEqual(r_bu["stages"][0]["components"][2]["cost_target"], 100.0, places=2)

        with self.assertRaises(ValidationError):
            analyze_cost_graph({
                "project": {"item_name": "Neg OT", "item_unit": "m2", "target_currency": "EGP"},
                "stages": [{"id": "s1", "name": "S1", "actor": "Sub", "components": [{"id": "ot", "name": "OT", "category": "labor", "buildup": {"type": "overtime_shift", "crew_daily_wage": -100, "overtime_hours": 2, "daily_output": 5}}]}],
            }, include_sensitivity=False)

        # 6. UTF-8 BOM JSON file loads cleanly
        with tempfile.TemporaryDirectory() as td:
            bom_p = Path(td) / "bom.json"
            bom_p.write_bytes(b"\xef\xbb\xbf" + json.dumps(g_kwd).encode("utf-8"))
            r_bom = load_and_analyze(bom_p, include_sensitivity=False)
            self.assertAlmostEqual(r_bom["summary"]["net_unit_rate_ex_recoverable_tax"], 4.379, places=3)

    def test_backend_dual_path_kill_switch_json_depth_guard_and_zero_silent_except(self) -> None:
        import ast
        import os
        from costanatomy import _backend

        repo_root = Path(__file__).resolve().parent.parent
        for sub in ("costanatomy", "scripts"):
            for py_file in sorted((repo_root / sub).rglob("*.py")):
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.ExceptHandler):
                        self.assertIsNotNone(node.type, f"Bare except in {py_file}:{node.lineno}")
                        if isinstance(node.type, ast.Name):
                            self.assertNotEqual(
                                node.type.id,
                                "Exception",
                                f"Broad except Exception in {py_file}:{node.lineno}",
                            )
                        is_pass = len(node.body) == 1 and isinstance(node.body[0], ast.Pass)
                        self.assertFalse(is_pass, f"Silent except: pass in {py_file}:{node.lineno}")

        # Deep JSON nesting bomb (>64 levels) rejected deterministically via ValidationError
        nested_json = '{"a":' * 80 + "1" + "}" * 80
        with tempfile.TemporaryDirectory() as td:
            deep_p = Path(td) / "deep.json"
            deep_p.write_text(nested_json, encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_and_analyze(deep_p, include_sensitivity=False)

        # Dual-path kill-switch and optional Rust parity
        prev_env = os.environ.get("COSTANATOMY_FORCE_PURE_PY")
        try:
            os.environ["COSTANATOMY_FORCE_PURE_PY"] = "1"
            self.assertEqual(_backend.get_active_backend(), "python")
            g_test = {
                "project": {
                    "item_name": "Parity Probe",
                    "asker_role": "Main Contractor",
                    "item_unit": "m2",
                    "target_currency": "KWD",
                    "analysis_quantity": 400.0,
                },
                "stages": [
                    {
                        "id": "s1",
                        "name": "Supply & Install",
                        "actor": "Subcontractor",
                        "components": [
                            {
                                "id": "m1",
                                "name": "Panel",
                                "category": "material",
                                "unit": "m2",
                                "quantity_per_unit": 1.05,
                                "unit_cost": 12.345,
                            },
                            {
                                "id": "mob",
                                "name": "Setup",
                                "category": "equipment",
                                "unit": "lot",
                                "cost_basis": "lump_sum_amortized",
                                "quantity_per_unit": 1.0,
                                "unit_cost": 800.0,
                            },
                        ],
                        "margin": {"mode": "margin", "basis": "stage_total", "pct": 0.12},
                    }
                ],
            }
            res_py = analyze_cost_graph(g_test, include_sensitivity=True)
            self.assertTrue(res_py["quantity_breakpoints"]["has_fixed_costs"])
            self.assertEqual(res_py["ratio_to_driver"]["lump_sum_component_count"], 1)
            self.assertGreater(res_py["ratio_to_driver"]["fixed_amortized_share_pct"], 0.0)
            if prev_env is None:
                os.environ.pop("COSTANATOMY_FORCE_PURE_PY", None)
            else:
                os.environ["COSTANATOMY_FORCE_PURE_PY"] = prev_env

            if _backend.has_rust_extension():
                self.assertEqual(_backend.get_active_backend(), "rust")
                res_rs_full = _backend.rust_evaluate_cost_graph(g_test, include_sensitivity=True)
                self.assertIsNotNone(res_rs_full)
                assert res_rs_full is not None
                self.assertEqual(
                    res_py["summary"]["net_unit_rate_ex_recoverable_tax"],
                    res_rs_full["summary"]["net_unit_rate_ex_recoverable_tax"],
                )
                self.assertEqual(
                    res_py["summary"]["gross_unit_rate_incl_tax"],
                    res_rs_full["summary"]["gross_unit_rate_incl_tax"],
                )
                self.assertEqual(res_py["quantity_breakpoints"], res_rs_full["quantity_breakpoints"])
                self.assertEqual(res_py["sensitivity"], res_rs_full["sensitivity"])
                with tempfile.TemporaryDirectory() as td_rs:
                    rs_xlsx = _backend.rust_export_rate_buildup_xlsx(res_py, Path(td_rs) / "rs.xlsx")
                    self.assertIsNotNone(rs_xlsx)
                    assert rs_xlsx is not None
                    self.assertTrue(rs_xlsx.is_file())
        finally:
            if prev_env is None:
                os.environ.pop("COSTANATOMY_FORCE_PURE_PY", None)
            else:
                os.environ["COSTANATOMY_FORCE_PURE_PY"] = prev_env


if __name__ == "__main__":
    unittest.main()



