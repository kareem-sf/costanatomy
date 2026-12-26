"""Pure-stdlib unit tests for packaging metadata, skill parity, offline skill ZIP bundle, and declarative benchmark grader."""

from __future__ import annotations

import ast
import copy
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

try:
    from benchmarks.grade_submission import grade_candidate, load_tasks_and_references

    HAS_BENCHMARKS = True
except ModuleNotFoundError:
    HAS_BENCHMARKS = False


REPO_ROOT = Path(__file__).resolve().parent.parent


class TestPackagingSkillsAndGrader(unittest.TestCase):
    def test_skill_parity_frontmatter_limit_and_legal_manifests(self) -> None:
        root_skill = REPO_ROOT / "SKILL.md"
        nested_skill = REPO_ROOT / "skills" / "costanatomy" / "SKILL.md"
        self.assertEqual(root_skill.read_bytes(), nested_skill.read_bytes(), "SKILL.md and skills/costanatomy/SKILL.md drifted!")

        txt = root_skill.read_text(encoding="utf-8")
        desc = ""
        for line in txt.splitlines():
            if line.startswith("description:"):
                desc = line.split(":", 1)[1].strip().strip('"').strip("'")
                break
        self.assertTrue(0 < len(desc) <= 200, f"SKILL.md description length {len(desc)} exceeds 200-char limit")
        self.assertIn('"depth_level"', txt)
        for kw in ("Direct Cost", "asker_role", "Approve", "Zero Hardcoding", "Hard Math Lock"):
            self.assertIn(kw, txt)

        for req_file in ("LICENSE", "COMMERCIAL-LICENSE.md", "CLA.md", "NOTICE", "TRADEMARKS.md", "pyproject.toml"):
            self.assertTrue((REPO_ROOT / req_file).is_file(), f"Missing {req_file}")

        lic_txt = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("# PolyForm Noncommercial License 1.0.0", lic_txt)
        self.assertIn("***As far as the law allows, the software comes as is", lic_txt)

        plugin_manifest = json.loads((REPO_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertIn("skills", plugin_manifest)
        self.assertIn("repository", plugin_manifest)
        self.assertIn("license", plugin_manifest)

    def test_offline_skill_zip_builder_and_isolated_execution(self) -> None:
        builder_script = REPO_ROOT / "scripts" / "build_skill_zip.py"
        if not builder_script.is_file():
            self.skipTest("scripts/build_skill_zip.py not present in checkout")

        example_json = REPO_ROOT / "examples" / "curtain_wall_egypt.json"
        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            zip_out = tmp / "costanatomy-skill.zip"
            proc_build = subprocess.run(
                [sys.executable, str(builder_script), "--out", str(zip_out)],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertTrue(zip_out.is_file(), proc_build.stderr)

            extract_dir = tmp / "airgapped_sandbox"
            with zipfile.ZipFile(zip_out, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("costanatomy/SKILL.md", names)
                self.assertIn("costanatomy/NOTICE", names)
                self.assertIn("costanatomy/scripts/costanatomy_run.py", names)
                self.assertIn("costanatomy/scripts/costanatomy/engine.py", names)
                for member in names:
                    self.assertNotIn("demo", member.lower())
                    self.assertFalse(member.endswith(".html"))
                zf.extractall(extract_dir)

            # Rebuilding the skill ZIP must be byte-for-byte deterministic (identical SHA256)
            zip_out_2 = tmp / "costanatomy-skill-2.zip"
            subprocess.run(
                [sys.executable, str(builder_script), "--out", str(zip_out_2)],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(zip_out.read_bytes(), zip_out_2.read_bytes())

            runner = extract_dir / "costanatomy" / "scripts" / "costanatomy_run.py"
            proc_ver = subprocess.run(
                [sys.executable, str(runner), "--version"],
                cwd=str(extract_dir),
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn("costanatomy", proc_ver.stdout)

            proc_run = subprocess.run(
                [sys.executable, str(runner), "analyze", str(example_json), "--no-sensitivity"],
                cwd=str(extract_dir),
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn("CostAnatomy", proc_run.stdout)

    def test_ast_zero_third_party_imports_across_entire_repo(self) -> None:
        stdlib = sys.stdlib_module_names
        pkg_internal = {p.stem for p in (REPO_ROOT / "costanatomy").glob("*.py")}
        repo_pkgs = {"costanatomy", "benchmarks", "tests", "scripts"}

        for rel_dir, allowed in [
            ("costanatomy", stdlib | pkg_internal),
            ("benchmarks", stdlib | repo_pkgs),
            ("tests", stdlib | repo_pkgs),
            ("scripts", stdlib | repo_pkgs),
        ]:
            d = REPO_ROOT / rel_dir
            if not d.is_dir():
                continue
            for py_f in d.glob("*.py"):
                tree = ast.parse(py_f.read_text(encoding="utf-8"), filename=str(py_f))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            root = alias.name.split(".")[0]
                            self.assertIn(root, allowed, f"Third-party import '{root}' in {rel_dir}/{py_f.name}")
                    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                        root = node.module.split(".")[0]
                        self.assertIn(root, allowed, f"Third-party import '{root}' in {rel_dir}/{py_f.name}")

    @unittest.skipUnless(HAS_BENCHMARKS, "benchmarks/ directory not included in sdist")
    def test_declarative_grader_hardening_and_modes(self) -> None:
        tasks, refs = load_tasks_and_references()
        self.assertEqual(len(tasks), 36)
        self.assertEqual(len(refs), 36)

        sample_tid = "EG-01" if "EG-01" in tasks else sorted(tasks.keys())[0]
        r_snap = grade_candidate(refs[sample_tid], tasks[sample_tid], mode="snapshot")
        r_live = grade_candidate(refs[sample_tid], tasks[sample_tid], mode="live")
        self.assertTrue(r_snap["passed"])
        self.assertTrue(r_live["passed"])
        self.assertGreaterEqual(r_snap["total_score"], 95.0)
        self.assertGreaterEqual(r_live["total_score"], 95.0)

        # Asker role tampering and malformed structures are hard-rejected
        g_tamper = copy.deepcopy(refs[sample_tid])
        g_tamper["project"]["asker_role"] = "Owner / Developer" if tasks[sample_tid]["asker_role"] != "Owner / Developer" else "Main Contractor"
        self.assertTrue(grade_candidate(g_tamper, tasks[sample_tid], mode="snapshot")["hard_rejected"])
        self.assertTrue(grade_candidate({"project": {"item_name": "X"}, "stages": ["bad"]}, tasks[sample_tid])["hard_rejected"])

        # Upstream Main Contractor with parenthetical "(Turnkey Package to Owner / Developer)" must NOT false-reject when asker_role='Owner / Developer'
        owner_tid = next(t for t, sp in tasks.items() if sp.get("asker_role") == "Owner / Developer")
        g_mc_paren = copy.deepcopy(refs[owner_tid])
        for st in g_mc_paren["stages"]:
            if st.get("margin"):
                st["actor"] = "Main Contractor (Turnkey Package to Owner / Developer)"
                break
        r_mc_paren = grade_candidate(g_mc_paren, tasks[owner_tid], mode="live")
        self.assertFalse(r_mc_paren["hard_rejected"], r_mc_paren.get("rejection_reason"))
        self.assertTrue(r_mc_paren["passed"])

        # Actual Owner / Developer actor carrying margin MUST still be hard-rejected
        g_owner_self = copy.deepcopy(refs[owner_tid])
        g_owner_self["stages"].append(
            {
                "id": "s_owner_markup",
                "name": "Developer Own Sales Margin",
                "actor": "Owner / Developer (Project Sponsor)",
                "depends_on": [g_owner_self["stages"][-1]["id"]],
                "components": [],
                "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": 0.10},
            }
        )
        self.assertTrue(grade_candidate(g_owner_self, tasks[owner_tid], mode="live")["hard_rejected"])


if __name__ == "__main__":
    unittest.main()
