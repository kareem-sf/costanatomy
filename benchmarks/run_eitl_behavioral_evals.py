"""Behavioral, Protocol, Role-Boundary, AACE Classification & Zero-Dependency Evals for CostAnatomy."""

from __future__ import annotations

import ast
import copy
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from costanatomy.engine import ValidationError, analyze_cost_graph  # noqa: E402


class BehavioralAndProtocolEvals(unittest.TestCase):
    def test_single_quote_xray_4_regime_classification(self) -> None:
        """Verify exact classification across BELOW_DIRECT_FLOOR, BELOW_LOW_BAND, WITHIN_BAND, and ABOVE_HIGH_BAND."""
        base = {
            "project": {"item_name": "CW", "asker_role": "Main Contractor", "item_unit": "m2", "target_currency": "EGP"},
            "stages": [
                {
                    "id": "s1",
                    "name": "Materials",
                    "actor": "Factory",
                    "components": [{"id": "c1", "name": "Mat", "quantity_per_unit": 1, "unit_cost": 800, "confidence": "verified_quote"}],
                    "margin": {"mode": "markup", "basis": "stage_total", "pct": 0.25, "confidence": "verified_quote"},
                }
            ],
        }
        # Physical floor = 800.00; Direct Cost = 1000.00; Class 1 band = [-5%, +10%] => [950.00, 1100.00]
        for quote, expected_status in [
            (750.0, "BELOW_DIRECT_FLOOR"),
            (900.0, "BELOW_LOW_BAND"),
            (950.0, "WITHIN_BAND"),
            (1050.0, "WITHIN_BAND"),
            (1100.0, "WITHIN_BAND"),
            (1150.0, "ABOVE_HIGH_BAND"),
        ]:
            g = copy.deepcopy(base)
            g["project"]["optional_quoted_unit_price"] = quote
            res = analyze_cost_graph(g, include_sensitivity=False)
            self.assertEqual(res["summary"]["aace_class"], "Class 1")
            self.assertEqual(res["quote_check"]["status"], expected_status, f"Failed for quote={quote}")

    def test_aace_56r_08_monotonic_class_transitions(self) -> None:
        """Verify monotonic AACE Class 1 -> Class 5 transitions as data grounding degrades."""
        scenarios = [
            ("Class 1", [("verified_quote", 80), ("official_index", 16), ("assumed", 4)]),
            ("Class 2", [("official_index", 70), ("benchmark", 20), ("assumed", 10)]),
            ("Class 3", [("benchmark", 80), ("assumed", 20)]),
            ("Class 4", [("benchmark", 55), ("assumed", 45)]),
            ("Class 5", [("benchmark", 30), ("assumed", 70)]),
        ]
        prev_span = 0.0
        for expected_cls, splits in scenarios:
            g = {
                "project": {"item_name": "AACE Test", "target_currency": "USD"},
                "stages": [
                    {
                        "id": "s1",
                        "name": "S1",
                        "actor": "Supplier",
                        "components": [
                            {"id": f"c_{i}", "name": f"C{i}", "quantity_per_unit": 1, "unit_cost": amt, "confidence": conf}
                            for i, (conf, amt) in enumerate(splits)
                        ],
                    }
                ],
            }
            res = analyze_cost_graph(g, include_sensitivity=False)
            self.assertEqual(res["summary"]["aace_class"], expected_cls)
            span = res["summary"]["confidence_band_high_rate"] - res["summary"]["confidence_band_low_rate"]
            self.assertGreater(span, prev_span, "Confidence band must widen monotonically from Class 1 to Class 5")
            prev_span = span

    def test_asker_role_boundary_enforcement(self) -> None:
        """When Asker is 'Facade Subcontractor', subcontractor margin is blocked; when Asker is 'Main Contractor', subcontractor margin is included as Direct Cost."""
        sub_stage = {
            "id": "s1",
            "name": "Facade Package",
            "actor": "Facade Subcontractor",
            "components": [{"id": "c1", "name": "Materials & Crew", "quantity_per_unit": 1, "unit_cost": 1000}],
            "margin": {"mode": "markup", "basis": "stage_total", "pct": 0.15},
        }
        # Valid when Main Contractor asks (1150 is Main Contractor's bought-in Direct Cost)
        g_mc = {"project": {"item_name": "CW", "asker_role": "Main Contractor"}, "stages": [copy.deepcopy(sub_stage)]}
        res_mc = analyze_cost_graph(g_mc, include_sensitivity=False)
        self.assertEqual(res_mc["summary"]["net_unit_rate_ex_recoverable_tax"], 1150.00)

        # Rejected when Facade Subcontractor asks and includes their OWN margin!
        g_sub = {"project": {"item_name": "CW", "asker_role": "Facade Subcontractor"}, "stages": [copy.deepcopy(sub_stage)]}
        with self.assertRaises(ValidationError):
            analyze_cost_graph(g_sub, include_sensitivity=False)

    def test_zero_external_dependencies_and_agent_skill_parity(self) -> None:
        """Verify via Python AST that costanatomy/ imports ONLY Python 3.10+ stdlib modules and all agent skill files enforce core invariants."""
        stdlib = sys.stdlib_module_names
        pkg_dir = REPO_ROOT / "costanatomy"
        internal = {p.stem for p in pkg_dir.glob("*.py")}

        for py_file in pkg_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root_mod = alias.name.split(".")[0]
                        self.assertIn(root_mod, stdlib | internal, f"Non-stdlib import '{root_mod}' in {py_file.name}")
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    root_mod = node.module.split(".")[0]
                    self.assertIn(root_mod, stdlib | internal, f"Non-stdlib import '{root_mod}' in {py_file.name}")

        # Verify SKILL.md and skills/costanatomy/SKILL.md are byte-identical and carry mandatory invariants
        s_root = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
        s_nested = (REPO_ROOT / "skills" / "costanatomy" / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(s_root, s_nested)
        for keyword in ["Direct Cost", "asker_role", "Approve", "Zero Hardcoding", "Hard Math Lock"]:
            self.assertIn(keyword, s_root)

        for agent_doc in ["AGENTS.md", "CLAUDE.md", "GEMINI.md", "llms.txt"]:
            txt = (REPO_ROOT / agent_doc).read_text(encoding="utf-8")
            self.assertIn("Direct Cost", txt, f"Missing Direct Cost invariant in {agent_doc}")
            self.assertIn("Approve", txt, f"Missing Approval Gate invariant in {agent_doc}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
