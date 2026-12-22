"""Multi-Market Mathematical & Macroeconomic Volatility Invariance Suite (MR-1 .. MR-6) for CostAnatomy v0.0.1.

Verifies deterministic conservation & perturbation properties across all 36 multi-market reference Cost Graphs:
  - MR-1: Quantity-Scale (1/Q) Amortization Monotonicity & Asymptotic Variable-Cost Convergence
  - MR-2: Multi-Currency FX Devaluation Pass-Through Linearity (+20% & +40% Shocks) & Domestic Invariance
  - MR-3: Upstream Energy/Logistics Cost Hike Downstream Markup Cascade Amplification
  - MR-4: Statutory Tax-Regime Creditability Flip Conservation (Recoverable VAT/GST <-> Non-Creditable Tax)
  - MR-5: Manufacturer Price-List Trade Discount Strict Linearity (0% -> 38% Sweep)
  - MR-6: Component Lot-Splitting (40% + 60%) & 25-Seed Random DAG Topological Permutation Invariance
"""

from __future__ import annotations

import copy
import json
import random
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from costanatomy.engine import analyze_cost_graph  # noqa: E402


REFERENCES_DIR = REPO_ROOT / "benchmarks" / "references"


def _get_fx_float(entry: Any) -> float:
    return float(entry["rate"]) if isinstance(entry, dict) else float(entry)


def _set_fx_float(fx_rates: dict[str, Any], cur: str, new_rate: float) -> None:
    if isinstance(fx_rates[cur], dict):
        fx_rates[cur]["rate"] = new_rate
    else:
        fx_rates[cur] = new_rate


class MultiMarketVolatilityInvarianceEvals(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        ref_files = sorted(REFERENCES_DIR.glob("*.json")) if REFERENCES_DIR.is_dir() else []
        cls.graphs: list[dict[str, Any]] = [json.loads(p.read_text(encoding="utf-8")) for p in ref_files]
        cls.by_id: dict[str, dict[str, Any]] = {
            str(g["project"].get("task_id") or p.stem).upper(): g
            for p, g in zip(ref_files, cls.graphs)
        }

    def test_mr1_quantity_scale_monotonicity_and_asymptotic_convergence(self) -> None:
        """MR-1: Scaling analysis_quantity across [0.25Q0, Q0, 10Q0, 100Q0, 10000Q0] decreases unit Direct Cost monotonically."""
        self.assertEqual(len(self.graphs), 36, f"Expected 36 reference graphs in {REFERENCES_DIR}")
        lump_tested = 0
        for tid, g in sorted(self.by_id.items()):
            q0 = float(g["project"].get("analysis_quantity", 1))
            has_lump = any(
                c.get("cost_basis") == "lump_sum_amortized"
                and float(c.get("unit_cost", c.get("unit_price", 0)) or 0) > 0
                for st in g["stages"]
                for c in (st.get("components") or [])
            )
            rates: list[float] = []
            for mult in (0.25, 1.0, 10.0, 100.0, 10000.0):
                pert = copy.deepcopy(g)
                pert["project"]["analysis_quantity"] = round(q0 * mult, 6)
                r = analyze_cost_graph(pert, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
                rates.append(r)

            for i in range(len(rates) - 1):
                self.assertGreaterEqual(
                    rates[i],
                    rates[i + 1],
                    f"MR-1 monotonicity violated on {tid}: {rates}",
                )
            if has_lump:
                lump_tested += 1
                self.assertGreater(
                    rates[0],
                    rates[-1] + 0.05,
                    f"MR-1 strict 1/Q amortization drop failed on {tid}: {rates}",
                )
                var_only = copy.deepcopy(g)
                for st in var_only["stages"]:
                    for c in st.get("components") or []:
                        if c.get("cost_basis") == "lump_sum_amortized":
                            if "unit_cost" in c:
                                c["unit_cost"] = 0.0
                            if "unit_price" in c:
                                c["unit_price"] = 0.0
                var_rate = analyze_cost_graph(var_only, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
                self.assertAlmostEqual(
                    rates[-1],
                    var_rate,
                    delta=max(1.0, var_rate * 0.002),
                    msg=f"MR-1 asymptotic variable-cost convergence failed on {tid}",
                )
        self.assertGreaterEqual(lump_tested, 10)

    def test_mr2_fx_devaluation_passthrough_linearity_and_domestic_invariance(self) -> None:
        """MR-2: +20% and +40% FX devaluation shocks scale FX-exposed graphs linearly (2.0x) while leaving domestic graphs invariant."""
        fx_exposed_checked = 0
        domestic_checked = 0
        for tid, g in sorted(self.by_id.items()):
            target_cur = str(g["project"].get("target_currency", "USD")).strip().upper()
            fx_rates = g.get("fx_rates") or {}
            used_foreign_curs = {
                str(c.get("currency") or target_cur).strip().upper()
                for st in g["stages"]
                for c in (st.get("components") or [])
                if str(c.get("currency") or target_cur).strip().upper() != target_cur
                and float(c.get("unit_cost", c.get("unit_price", 0)) or 0) > 0
            }
            r0 = analyze_cost_graph(g, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]

            if not used_foreign_curs:
                # Adding or perturbing an unused foreign FX entry must shift Direct Cost by exact 0.00
                g_dom = copy.deepcopy(g)
                g_dom.setdefault("fx_rates", {})
                shock_cur = "CHF" if target_cur != "CHF" else "JPY"
                g_dom["fx_rates"][shock_cur] = 99.95
                r_dom = analyze_cost_graph(g_dom, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
                self.assertEqual(r0, r_dom, f"Domestic graph {tid} shifted under unused FX shock!")
                domestic_checked += 1
            else:
                # Shock all used foreign currencies simultaneously by +20% vs +40%
                g20 = copy.deepcopy(g)
                g40 = copy.deepcopy(g)
                for fc in used_foreign_curs:
                    key_in_map = next(k for k in fx_rates if k.strip().upper() == fc)
                    base_r = _get_fx_float(fx_rates[key_in_map])
                    _set_fx_float(g20["fx_rates"], key_in_map, round(base_r * 1.20, 8))
                    _set_fx_float(g40["fx_rates"], key_in_map, round(base_r * 1.40, 8))
                r20 = analyze_cost_graph(g20, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
                r40 = analyze_cost_graph(g40, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
                d20 = r20 - r0
                d40 = r40 - r0
                self.assertGreater(d20, 0.0, f"FX-exposed graph {tid} did not increase on +20% FX devaluation")
                self.assertAlmostEqual(
                    d40,
                    2.0 * d20,
                    delta=max(1.0, abs(d20) * 0.005),
                    msg=f"MR-2 FX pass-through non-linearity on {tid}: d20={d20}, d40={d40}",
                )
                fx_exposed_checked += 1

        self.assertGreaterEqual(fx_exposed_checked, 5)
        self.assertGreaterEqual(domestic_checked, 5)

    def test_mr3_upstream_cost_hike_downstream_markup_cascade_amplification(self) -> None:
        """MR-3: Perturbing an upstream component ahead of a cumulative downstream margin stage amplifies strictly above raw delta."""
        amplified_tested = 0
        for tid, g in sorted(self.by_id.items()):
            base_res = analyze_cost_graph(g, include_sensitivity=False)
            if len(base_res["stages"]) < 2:
                continue
            has_downstream_cum_margin = any(
                (st.get("margin") or {}).get("pct", 0) > 0.04
                and (st.get("margin") or {}).get("basis") == "cumulative_cost"
                for st in base_res["stages"][1:]
            )
            first_stage_id = base_res["stages"][0]["id"]
            first_res_comps = [c for c in base_res["stages"][0]["components"] if c["cost_target"] > 0 and c["cost_basis"] == "per_unit"]
            if not (has_downstream_cum_margin and first_res_comps):
                continue

            c_eval = first_res_comps[0]
            base_net = base_res["summary"]["net_unit_rate_ex_recoverable_tax"]
            raw_comp_cost = c_eval["cost_target"]

            shocked = copy.deepcopy(g)
            for st_raw in shocked["stages"]:
                if st_raw["id"] == first_stage_id:
                    for c_raw in st_raw.get("components") or []:
                        if c_raw["id"] == c_eval["id"]:
                            uc_k = "unit_cost" if "unit_cost" in c_raw else "unit_price"
                            c_raw[uc_k] = float(c_raw[uc_k]) * 1.25
                            break
            new_net = analyze_cost_graph(shocked, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
            cascaded_delta = new_net - base_net
            raw_direct_delta = raw_comp_cost * 0.25
            self.assertGreater(
                cascaded_delta,
                raw_direct_delta * 1.04,
                f"MR-3 cascade amplification failed on {tid}: cascaded={cascaded_delta:.2f} vs raw={raw_direct_delta:.2f}",
            )
            amplified_tested += 1

        self.assertGreaterEqual(amplified_tested, 5)

    def test_mr4_tax_creditability_flip_conservation(self) -> None:
        """MR-4: Losing input VAT/GST creditability increases Direct Cost by at least exact embedded input tax."""
        flipped_tested = 0
        for tid, g in sorted(self.by_id.items()):
            res_formal = analyze_cost_graph(g, include_sensitivity=False)
            target_pair = None
            for st in res_formal["stages"]:
                for c in st["components"]:
                    if c["includes_tax_pct"] > 0 and c["tax_recoverable"] and c["embedded_recoverable_tax_target"] >= 1.0:
                        target_pair = (st["id"], c["id"], Decimal(str(c["embedded_recoverable_tax_target"])))
                        break
                if target_pair:
                    break
            if not target_pair:
                continue

            st_id, c_id, emb_vat = target_pair
            net_formal = Decimal(str(res_formal["summary"]["net_unit_rate_ex_recoverable_tax"]))

            g_non_rec = copy.deepcopy(g)
            # Switch contract to non-creditable regime so bidirectional fiscal symmetry is respected
            for st_raw in g_non_rec["stages"]:
                if st_raw.get("tax") and st_raw["tax"].get("recoverable", True):
                    st_raw["tax"]["recoverable"] = False
                    st_raw["tax"]["pct"] = 0.0
                for c_raw in st_raw.get("components") or []:
                    if c_raw.get("id") == c_id and st_raw.get("id") == st_id:
                        c_raw["tax_recoverable"] = False
                    elif float(c_raw.get("includes_tax_pct", 0) or 0) > 0:
                        # Strip pre-tax directly on other inputs so only c_id flips creditability
                        inc = float(c_raw["includes_tax_pct"])
                        uc_k = "unit_cost" if "unit_cost" in c_raw else "unit_price"
                        c_raw[uc_k] = float(c_raw[uc_k]) / (1.0 + inc)
                        c_raw["includes_tax_pct"] = 0.0
                        c_raw["tax_recoverable"] = False

            res_non_rec = analyze_cost_graph(g_non_rec, include_sensitivity=False)
            net_non_rec = Decimal(str(res_non_rec["summary"]["net_unit_rate_ex_recoverable_tax"]))
            self.assertGreaterEqual(
                float(net_non_rec - net_formal) + 0.05,
                float(emb_vat),
                f"MR-4 input tax loss delta smaller than embedded VAT on {tid}",
            )
            flipped_tested += 1

        self.assertGreaterEqual(flipped_tested, 3)

    def test_mr5_commercial_list_discount_strict_linearity(self) -> None:
        """MR-5: Sweeping commercial_discount_pct across [0%, 2%, 10%, 25%, 38%] decreases Direct Cost strictly & linearly."""
        sample_ids = sorted(self.by_id.keys())[:8]
        self.assertGreaterEqual(len(sample_ids), 6)
        discounts = [0.00, 0.02, 0.10, 0.25, 0.38]

        for tid in sample_ids:
            g0 = self.by_id[tid]
            c_ref = next(
                (
                    (st["id"], c["id"])
                    for st in g0["stages"]
                    for c in (st.get("components") or [])
                    if (c.get("cost_basis") or "per_unit") == "per_unit"
                    and float(c.get("unit_cost", c.get("unit_price", 0)) or 0) > 10.0
                ),
                None,
            )
            if not c_ref:
                continue
            st_id, c_id = c_ref
            rates: list[float] = []
            for d in discounts:
                pert = copy.deepcopy(g0)
                for st in pert["stages"]:
                    if st["id"] == st_id:
                        for c in st["components"]:
                            if c["id"] == c_id:
                                c["commercial_discount_pct"] = d
                rates.append(analyze_cost_graph(pert, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"])

            for i in range(len(rates) - 1):
                self.assertGreater(rates[i], rates[i + 1], f"MR-5 strict discount decrease failed on {tid}: {rates}")

            slope_1 = (rates[0] - rates[2]) / 0.10
            slope_2 = (rates[0] - rates[4]) / 0.38
            self.assertAlmostEqual(
                slope_1,
                slope_2,
                delta=max(0.50, abs(slope_1) * 0.005),
                msg=f"MR-5 discount slope non-linearity on {tid}: {slope_1} vs {slope_2}",
            )

    def test_mr6_component_split_and_25_seed_dag_permutation_invariance(self) -> None:
        """MR-6: Splitting a per_unit component into 40% + 60% twin lots or shuffling explicit-DAG stage order preserves Direct Cost."""
        rng = random.Random(20261222)
        dag_shuffled = 0
        for tid, g in sorted(self.by_id.items()):
            base = analyze_cost_graph(g, include_sensitivity=False)["summary"]

            # 1. 25 random topological shuffles on graphs with explicit total-order / dominator depends_on chains
            non_roots = sum(1 for st in g["stages"] if st.get("depends_on"))
            if len(g["stages"]) >= 2 and non_roots == len(g["stages"]) - 1:
                dag_shuffled += 1
                for _ in range(25):
                    shuf = copy.deepcopy(g)
                    rng.shuffle(shuf["stages"])
                    s_sum = analyze_cost_graph(shuf, include_sensitivity=False)["summary"]
                    self.assertEqual(
                        s_sum["net_unit_rate_ex_recoverable_tax"],
                        base["net_unit_rate_ex_recoverable_tax"],
                        f"DAG shuffle drift on {tid}",
                    )

            # 2. Split first positive per_unit component into 40% + 60% twin deliveries
            split_g = copy.deepcopy(g)
            c0_idx = next(
                (
                    i
                    for i, c in enumerate(split_g["stages"][0].get("components") or [])
                    if (c.get("cost_basis") or "per_unit") == "per_unit"
                    and float(c.get("quantity_per_unit", 1.0)) > 0
                ),
                None,
            )
            if c0_idx is not None:
                comps = split_g["stages"][0]["components"]
                c0 = comps[c0_idx]
                q = float(c0.get("quantity_per_unit", 1.0))
                c0_a = copy.deepcopy(c0)
                c0_b = copy.deepcopy(c0)
                c0_a["id"] = f"{c0['id']}_lotA"
                c0_b["id"] = f"{c0['id']}_lotB"
                c0_a["quantity_per_unit"] = round(q * 0.4, 8)
                c0_b["quantity_per_unit"] = round(q - c0_a["quantity_per_unit"], 8)
                split_g["stages"][0]["components"] = [*comps[:c0_idx], c0_a, c0_b, *comps[c0_idx + 1 :]]
                sp_sum = analyze_cost_graph(split_g, include_sensitivity=False)["summary"]
                self.assertAlmostEqual(
                    sp_sum["net_unit_rate_ex_recoverable_tax"],
                    base["net_unit_rate_ex_recoverable_tax"],
                    delta=0.05,
                    msg=f"Component lot-split drift on {tid}",
                )

        self.assertGreaterEqual(dag_shuffled, 15)


if __name__ == "__main__":
    unittest.main(verbosity=2)
