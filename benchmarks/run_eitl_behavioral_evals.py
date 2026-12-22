"""Behavioral, Protocol, Four-Role Asker Boundary, AACE Classification & Zero-Dependency Evals for CostAnatomy v0.0.1."""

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

    def test_four_role_asker_boundary_enforcement(self) -> None:
        """Verify Direct-Cost-to-Asker purity across Main Contractor, Specialist Subcontractor, Owner / Developer, and Manufacturer / Fabricator."""
        mill_stage = {
            "id": "s1_mill",
            "name": "Raw Smelting & Extrusion",
            "actor": "Primary Aluminum Smelter",
            "components": [{"id": "c1", "name": "Billet", "quantity_per_unit": 1, "unit_cost": 500}],
            "margin": {"mode": "markup", "basis": "stage_total", "pct": 0.10},
        }
        fab_stage = {
            "id": "s2_fab",
            "name": "Curtain Wall Fabrication",
            "actor": "Manufacturer / Fabricator",
            "depends_on": ["s1_mill"],
            "components": [{"id": "c2", "name": "CNC Assembly", "quantity_per_unit": 1, "unit_cost": 300}],
            "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.12},
        }
        sub_stage = {
            "id": "s3_sub",
            "name": "Site Installation Package",
            "actor": "Specialist Subcontractor",
            "depends_on": ["s2_fab"],
            "components": [{"id": "c3", "name": "Erection Crew", "quantity_per_unit": 1, "unit_cost": 200}],
            "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.15},
        }
        mc_stage = {
            "id": "s4_mc",
            "name": "General Contracting Supervision & Delivery",
            "actor": "Main Contractor",
            "depends_on": ["s3_sub"],
            "components": [{"id": "c4", "name": "Tower Crane Support", "quantity_per_unit": 1, "unit_cost": 100}],
            "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.10},
        }

        # 1. Manufacturer / Fabricator: mill margin allowed; own fab_stage margin blocked!
        res_mfg_ok = analyze_cost_graph(
            {"project": {"item_name": "CW", "asker_role": "Manufacturer / Fabricator"}, "stages": [copy.deepcopy(mill_stage)]},
            include_sensitivity=False,
        )
        self.assertEqual(res_mfg_ok["summary"]["net_unit_rate_ex_recoverable_tax"], 550.00)
        with self.assertRaises(ValidationError):
            analyze_cost_graph(
                {"project": {"item_name": "CW", "asker_role": "Manufacturer / Fabricator"}, "stages": [copy.deepcopy(mill_stage), copy.deepcopy(fab_stage)]},
                include_sensitivity=False,
            )

        # 2. Specialist Subcontractor: mill + fab margins allowed; own sub_stage margin blocked!
        res_sub_ok = analyze_cost_graph(
            {"project": {"item_name": "CW", "asker_role": "Specialist Subcontractor"}, "stages": [copy.deepcopy(mill_stage), copy.deepcopy(fab_stage)]},
            include_sensitivity=False,
        )
        self.assertEqual(res_sub_ok["summary"]["net_unit_rate_ex_recoverable_tax"], 952.00)
        with self.assertRaises(ValidationError):
            analyze_cost_graph(
                {
                    "project": {"item_name": "CW", "asker_role": "Specialist Subcontractor"},
                    "stages": [copy.deepcopy(mill_stage), copy.deepcopy(fab_stage), copy.deepcopy(sub_stage)],
                },
                include_sensitivity=False,
            )

        # 3. Main Contractor: mill + fab + sub margins allowed; own mc_stage margin blocked!
        res_mc_ok = analyze_cost_graph(
            {
                "project": {"item_name": "CW", "asker_role": "Main Contractor"},
                "stages": [copy.deepcopy(mill_stage), copy.deepcopy(fab_stage), copy.deepcopy(sub_stage)],
            },
            include_sensitivity=False,
        )
        self.assertEqual(res_mc_ok["summary"]["net_unit_rate_ex_recoverable_tax"], 1324.80)
        with self.assertRaises(ValidationError):
            analyze_cost_graph(
                {
                    "project": {"item_name": "CW", "asker_role": "Main Contractor"},
                    "stages": [copy.deepcopy(mill_stage), copy.deepcopy(fab_stage), copy.deepcopy(sub_stage), copy.deepcopy(mc_stage)],
                },
                include_sensitivity=False,
            )

        # 4. Owner / Developer: mill + fab + sub + Main Contractor margins ALL allowed; Owner / Developer own margin blocked!
        res_own_ok = analyze_cost_graph(
            {
                "project": {"item_name": "CW", "asker_role": "Owner / Developer"},
                "stages": [copy.deepcopy(mill_stage), copy.deepcopy(fab_stage), copy.deepcopy(sub_stage), copy.deepcopy(mc_stage)],
            },
            include_sensitivity=False,
        )
        self.assertEqual(res_own_ok["summary"]["net_unit_rate_ex_recoverable_tax"], 1567.28)
        owner_margin_stage = {
            "id": "s5_owner",
            "name": "Developer Sales Markup",
            "actor": "Owner / Developer",
            "depends_on": ["s4_mc"],
            "components": [],
            "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.20},
        }
        with self.assertRaises(ValidationError):
            analyze_cost_graph(
                {
                    "project": {"item_name": "CW", "asker_role": "Owner / Developer"},
                    "stages": [copy.deepcopy(mill_stage), copy.deepcopy(fab_stage), copy.deepcopy(sub_stage), copy.deepcopy(mc_stage), owner_margin_stage],
                },
                include_sensitivity=False,
            )

    def test_zero_external_dependencies_and_agent_skill_parity(self) -> None:
        """Verify via Python AST that costanatomy/, benchmarks/, tests/, and scripts/ import ONLY Python 3.10+ stdlib modules and skill files enforce core invariants."""
        stdlib = sys.stdlib_module_names
        pkg_dir = REPO_ROOT / "costanatomy"
        internal = {p.stem for p in pkg_dir.glob("*.py")}
        repo_pkgs = {"costanatomy", "benchmarks", "tests", "scripts"}

        for scan_dir, allowed in [
            (pkg_dir, stdlib | internal),
            (REPO_ROOT / "benchmarks", stdlib | repo_pkgs),
            (REPO_ROOT / "tests", stdlib | repo_pkgs),
            (REPO_ROOT / "scripts", stdlib | repo_pkgs),
        ]:
            if not scan_dir.exists():
                continue
            for py_file in scan_dir.glob("*.py"):
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            root_mod = alias.name.split(".")[0]
                            self.assertIn(root_mod, allowed, f"Non-stdlib import '{root_mod}' in {scan_dir.name}/{py_file.name}")
                    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                        root_mod = node.module.split(".")[0]
                        self.assertIn(root_mod, allowed, f"Non-stdlib import '{root_mod}' in {scan_dir.name}/{py_file.name}")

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
