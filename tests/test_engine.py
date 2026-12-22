"""Pure-stdlib unit tests for costanatomy.engine and shipped examples."""

from __future__ import annotations

import copy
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
        self.assertEqual(len(example_files), 3)
        for ex_path in example_files:
            res = load_and_analyze(ex_path, include_sensitivity=True)
            self.assertGreater(res["summary"]["net_unit_rate_ex_recoverable_tax"], 0, msg=ex_path.name)
            self.assertEqual(
                res["diagnostics"],
                [],
                msg=f"Shipped example {ex_path.name} emitted Cold-Eye warnings: {res['diagnostics']}",
            )


if __name__ == "__main__":
    unittest.main()
