"""Metamorphic & Egyptian Macroeconomic Volatility Perturbation Evals (MR-1 .. MR-6).

Implements oracle-free Metamorphic Relations (LLMorph / GAIA2 / AACE RP 110R-20) across
all 10 EgyptHardBench-v2 items:
  - MR-1: Quantity-Scale Amortization Monotonicity & Asymptotic Variable-Cost Convergence
  - MR-2: Egyptian EGP Devaluation Pass-Through Proportionality (+20% & +40% USD/EGP Shock)
  - MR-3: 10 Dec 2026 Diesel & Industrial Energy Hike Upstream-to-Downstream Markup Amplification
  - MR-4: Law 157/2025 <-> Decree 418/2025 & Informal E-Invoice Tax-Regime Flip Conservation
  - MR-5: Manufacturer Price-List Commercial Discount Linearity (0% -> 38% Elsewedy/PPR Sweep)
  - MR-6: Component Splitting & 25-Seed Random DAG Topological Permutation Invariance
"""

from __future__ import annotations

import copy
import json
import random
import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from benchmarks.generate_egypt_hard_corpus import build_egypt_hard_corpus  # noqa: E402
from costanatomy.engine import analyze_cost_graph  # noqa: E402


class MetamorphicEgyptianVolatilityEvals(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        paths, _ = build_egypt_hard_corpus()
        cls.graphs = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
        cls.by_id = {g["project"]["task_id"]: g for g in cls.graphs}

    def test_mr1_quantity_scale_monotonicity_and_asymptotic_convergence(self) -> None:
        """MR-1: Scaling project quantity Q across [0.25Q0, Q0, 10Q0, 100Q0, 10000Q0] decreases unit Direct Cost monotonically."""
        for g in self.graphs:
            q0 = float(g["project"]["analysis_quantity"])
            has_lump = any(
                c.get("cost_basis") == "lump_sum_amortized" and float(c.get("unit_cost", 0)) > 0
                for st in g["stages"]
                for c in (st.get("components") or [])
            )
            rates: list[float] = []
            for mult in (0.25, 1.0, 10.0, 100.0, 10000.0):
                pert = copy.deepcopy(g)
                pert["project"]["analysis_quantity"] = q0 * mult
                r = analyze_cost_graph(pert, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
                rates.append(r)

            for i in range(len(rates) - 1):
                self.assertGreaterEqual(
                    rates[i],
                    rates[i + 1],
                    f"MR-1 monotonicity violated on {g['project']['task_id']}: {rates}",
                )
            if has_lump:
                self.assertGreater(
                    rates[0],
                    rates[-1] + 1.0,
                    f"MR-1 strict amortization drop failed on {g['project']['task_id']}: {rates}",
                )
                # Verify asymptotic convergence to pure variable cost (zeroing all lump-sum items)
                var_only = copy.deepcopy(g)
                for st in var_only["stages"]:
                    for c in st.get("components") or []:
                        if c.get("cost_basis") == "lump_sum_amortized":
                            c["unit_cost"] = 0.0
                var_rate = analyze_cost_graph(var_only, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
                self.assertAlmostEqual(
                    rates[-1],
                    var_rate,
                    delta=max(0.50, var_rate * 0.002),
                    msg=f"MR-1 asymptotic variable-cost convergence failed on {g['project']['task_id']}",
                )

    def test_mr2_egp_devaluation_passthrough_and_domestic_invariance(self) -> None:
        """MR-2: +20% and +40% USD/EGP devaluation shocks scale FX-exposed graphs proportionally while leaving pure-EGP items invariant."""
        # 1. Pure domestic EGP items (EG-01..EG-09) must shift by exact 0.00 on spot FX shock alone
        for tid in [f"EG-0{i}" for i in range(1, 10)]:
            g = copy.deepcopy(self.by_id[tid])
            base = analyze_cost_graph(g, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
            g["fx_rates"]["USD"]["rate"] = round(53.9221 * 1.40, 4)
            shocked = analyze_cost_graph(g, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
            self.assertEqual(base, shocked, f"Pure-EGP item {tid} shifted under FX-only shock!")

        # 2. High-FX Curtain Wall (EG-10) must strictly increase with exact 2x linearity between +20% and +40% USD/EGP shocks
        cw = self.by_id["EG-10"]
        r0 = analyze_cost_graph(cw, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]

        cw20 = copy.deepcopy(cw)
        cw20["fx_rates"]["USD"]["rate"] = round(53.9221 * 1.20, 6)
        r20 = analyze_cost_graph(cw20, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]

        cw40 = copy.deepcopy(cw)
        cw40["fx_rates"]["USD"]["rate"] = round(53.9221 * 1.40, 6)
        r40 = analyze_cost_graph(cw40, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]

        delta20 = r20 - r0
        delta40 = r40 - r0
        self.assertGreater(delta20, 500.0)
        # +40% FX shock delta must equal 2.0x the +20% FX shock delta within penny rounding tolerance!
        self.assertAlmostEqual(delta40, 2.0 * delta20, delta=0.50)

    def test_mr3_dec2026_diesel_and_energy_cascade_amplification(self) -> None:
        """MR-3: Upstream logistics/fuel hikes (+25% haulage shock) amplify strictly above raw delta when upstream/subcon markups exist."""
        eg01 = self.by_id["EG-01"]
        base_res = analyze_cost_graph(eg01, include_sensitivity=False)
        base_net = base_res["summary"]["net_unit_rate_ex_recoverable_tax"]

        # Perturb stage-1 cement_silo_freight by +100 EGP/t (0.319 t * 100 = +31.90 EGP raw direct cost)
        shocked = copy.deepcopy(eg01)
        c_freight = shocked["stages"][0]["components"][1]
        old_uc = float(c_freight["unit_cost"])
        c_freight["unit_cost"] = old_uc + 100.0
        raw_direct_delta = round(0.319 * 100.0, 2)  # 31.90 EGP/m3

        new_net = analyze_cost_graph(shocked, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"]
        cascaded_delta = round(new_net - base_net, 2)
        # Because Stage 1 has an 8% supplier markup AND Stage 2 has a 14% RMC cumulative margin:
        # Expected amplification = 31.90 * 1.08 / (1 - 0.14) = 40.06 EGP > 31.90 EGP!
        self.assertGreater(
            cascaded_delta,
            raw_direct_delta * 1.20,
            f"MR-3 upstream-to-downstream inflation amplification failed: cascaded={cascaded_delta} vs raw={raw_direct_delta}",
        )

    def test_mr4_law_157_vs_decree_418_and_informal_invoice_tax_flip(self) -> None:
        """MR-4: Losing e-invoice input VAT creditability increases Direct Cost by exact embedded input VAT (+ downstream markups)."""
        # Take EG-02 (no cumulative margin downstream of stage 2 rebar) and flip Ezz Steel tax_recoverable True -> False
        eg02 = self.by_id["EG-02"]
        res_formal = analyze_cost_graph(eg02, include_sensitivity=False)
        net_formal = Decimal(str(res_formal["summary"]["net_unit_rate_ex_recoverable_tax"]))
        emb_vat_rebar = Decimal(str(res_formal["stages"][1]["components"][0]["embedded_recoverable_tax_target"]))
        self.assertGreater(emb_vat_rebar, Decimal("500"))

        eg02_informal = copy.deepcopy(eg02)
        eg02_informal["stages"][1]["components"][0]["tax_recoverable"] = False
        res_informal = analyze_cost_graph(eg02_informal, include_sensitivity=False)
        net_informal = Decimal(str(res_informal["summary"]["net_unit_rate_ex_recoverable_tax"]))

        # Direct Cost increase must equal exact embedded 14% VAT on gross rebar within 0.02 EGP rounding!
        self.assertAlmostEqual(float(net_informal - net_formal), float(emb_vat_rebar), delta=0.02)

        # Also flip EG-09 legacy Decree 418/2025 (5.04% non-rec + non-rec input) -> Law 157/2025 (14% rec + rec input)
        eg09_legacy = analyze_cost_graph(self.by_id["EG-09"], include_sensitivity=False)
        eg09_new = copy.deepcopy(self.by_id["EG-09"])
        for c in eg09_new["stages"][0]["components"]:
            if c.get("includes_tax_pct", 0) > 0:
                c["tax_recoverable"] = True
        eg09_new["stages"][1]["tax"] = {"name": "Law 157/2025 14% VAT", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True}
        res_new = analyze_cost_graph(eg09_new, include_sensitivity=False)

        # Under Law 157/2025 with valid e-invoices, Direct Cost ex-VAT must be strictly lower than Decree 418/2025!
        self.assertLess(
            res_new["summary"]["net_unit_rate_ex_recoverable_tax"],
            eg09_legacy["summary"]["net_unit_rate_ex_recoverable_tax"] - 12.0,
        )
        self.assertEqual(res_new["summary"]["non_recoverable_tax_per_unit"], 0.0)
        self.assertGreater(res_new["summary"]["recoverable_tax_per_unit"], 20.0)

    def test_mr5_commercial_list_discount_strict_linearity(self) -> None:
        """MR-5: Sweeping Elsewedy commercial discount across [0%, 2%, 10%, 25%, 38%] decreases Direct Cost strictly & linearly."""
        eg06 = self.by_id["EG-06"]
        discounts = [0.00, 0.02, 0.10, 0.25, 0.38]
        rates: list[float] = []
        for d in discounts:
            g = copy.deepcopy(eg06)
            g["stages"][0]["components"][0]["commercial_discount_pct"] = d
            rates.append(analyze_cost_graph(g, include_sensitivity=False)["summary"]["net_unit_rate_ex_recoverable_tax"])

        for i in range(len(rates) - 1):
            self.assertGreater(rates[i], rates[i + 1])

        # Verify constant slope d(DirectCost)/d(discount) across intervals!
        slope_1 = (rates[0] - rates[2]) / (0.10 - 0.00)
        slope_2 = (rates[0] - rates[4]) / (0.38 - 0.00)
        self.assertAlmostEqual(slope_1, slope_2, delta=0.15)

    def test_mr6_component_split_and_25_seed_dag_permutation_invariance(self) -> None:
        """MR-6: Splitting a component into two halves or shuffling stage order across 25 seeds preserves exact Direct Cost."""
        rng = random.Random(20261221)
        for g in self.graphs:
            base = analyze_cost_graph(g, include_sensitivity=False)["summary"]

            # 1. 25 random topological stage shuffles (since every graph encodes explicit depends_on chain)
            for _ in range(25):
                shuf = copy.deepcopy(g)
                rng.shuffle(shuf["stages"])
                s_sum = analyze_cost_graph(shuf, include_sensitivity=False)["summary"]
                self.assertEqual(
                    s_sum["net_unit_rate_ex_recoverable_tax"],
                    base["net_unit_rate_ex_recoverable_tax"],
                    f"DAG shuffle drift on {g['project']['task_id']}",
                )

            # 2. Split first per_unit component into 40% + 60% twin deliveries
            split_g = copy.deepcopy(g)
            c0 = split_g["stages"][0]["components"][0]
            if (c0.get("cost_basis") or "per_unit") == "per_unit":
                q = float(c0["quantity_per_unit"])
                c0_a = copy.deepcopy(c0)
                c0_b = copy.deepcopy(c0)
                c0_a["id"] = c0["id"] + "_lotA"
                c0_b["id"] = c0["id"] + "_lotB"
                c0_a["quantity_per_unit"] = round(q * 0.4, 8)
                c0_b["quantity_per_unit"] = round(q - c0_a["quantity_per_unit"], 8)
                split_g["stages"][0]["components"] = [c0_a, c0_b, *split_g["stages"][0]["components"][1:]]
                sp_sum = analyze_cost_graph(split_g, include_sensitivity=False)["summary"]
                self.assertAlmostEqual(
                    sp_sum["net_unit_rate_ex_recoverable_tax"],
                    base["net_unit_rate_ex_recoverable_tax"],
                    delta=0.02,
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
