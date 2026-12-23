import unittest
from fractions import Fraction

from rankslo.core import (
    batch_census, bound_is_sharp, cap_census, cohort_bound,
    duplicate_success, duplicate_table, margin_census,
    margin_condition_holds, optimal_subset, order_of, run_batch,
    simulate, window_census, window_maxima,
)


class TestRanking(unittest.TestCase):
    def test_cap_at_max_preserves_everything(self):
        r = cap_census(cap=3)
        self.assertEqual(r["order"], 1)
        self.assertEqual(r["topk"], 1)

    def test_cap_zero_order_preservation_low(self):
        r = cap_census(cap=0)
        self.assertLess(r["order"], Fraction(1, 4))
        self.assertLess(r["order"], r["topk"])  # top-k set easier than order

    def test_preservation_monotone_in_cap(self):
        vals = [cap_census(cap=c)["order"] for c in range(4)]
        self.assertEqual(vals, sorted(vals))

    def test_binding_cap_still_often_preserves(self):
        r = cap_census(cap=2)
        self.assertGreater(r["bind_order"], Fraction(1, 2))
        self.assertLess(r["bind_order"], r["order"])

    def test_margin_condition_is_exact(self):
        for cap in (0, 1, 2):
            r = margin_census(cap=cap)
            self.assertEqual(r["holds_not_preserved"], 0)
            self.assertEqual(r["preserved_not_holds"], 0)
            self.assertEqual(r["holds"], r["preserved"])

    def test_margin_condition_example(self):
        # excess of candidate 1 (b=3, cap=1 -> excess 2) beats gap 1
        self.assertFalse(margin_condition_holds([2, 0], [0, 3], cap=1))
        self.assertTrue(margin_condition_holds([5, 0], [0, 3], cap=1))


class TestDuplicates(unittest.TestCase):
    def test_success_formula(self):
        q = Fraction(1, 10)
        self.assertEqual(duplicate_success(1, q), Fraction(9, 10))
        self.assertEqual(duplicate_success(2, q), Fraction(99, 100))
        self.assertEqual(duplicate_success(3, q), Fraction(999, 1000))

    def test_pruning_cost_is_q_minus_qc(self):
        for c, succ, gain, saved in duplicate_table():
            self.assertEqual(saved, c - 1)
            self.assertEqual(gain, succ - Fraction(9, 10))


class TestSloBound(unittest.TestCase):
    def test_bound_vacuous_for_small_cohort(self):
        self.assertEqual(cohort_bound(Fraction(1, 25), Fraction(19, 20)), 0)
        self.assertEqual(cohort_bound(Fraction(1, 25), Fraction(24, 25)), 0)

    def test_bound_values(self):
        self.assertEqual(cohort_bound(Fraction(1, 25), Fraction(99, 100)),
                         Fraction(3, 4))
        self.assertEqual(cohort_bound(Fraction(1, 10), Fraction(19, 20)),
                         Fraction(1, 2))
        self.assertEqual(cohort_bound(Fraction(1, 4), Fraction(19, 20)),
                         Fraction(4, 5))

    def test_bound_sharp(self):
        for f, s in [(Fraction(1, 25), Fraction(99, 100)),
                     (Fraction(1, 10), Fraction(19, 20)),
                     (Fraction(1, 4), Fraction(19, 20))]:
            agg, coh = bound_is_sharp(f, s)
            self.assertEqual(agg, s)
            self.assertEqual(coh, cohort_bound(f, s))


class TestBatchScheduling(unittest.TestCase):
    def test_gate_cohort_zero(self):
        reqs = [(5, 3, True), (50, 3, False), (60, 3, False)]
        timely, tt, ttot = run_batch(reqs, "gate")
        self.assertEqual((tt, ttot), (0, 1))
        self.assertEqual(timely, 2)

    def test_controller_admits_only_feasible(self):
        reqs = [(5, 6, True), (50, 3, False)]
        timely, tt, _ = run_batch(reqs, "controller")
        self.assertEqual(timely, 1)
        self.assertEqual(tt, 0)

    def test_optimal_beats_edf(self):
        # EDF serves the long tight job first and loses two short ones
        reqs = [(6, 6, True), (7, 3, False), (7, 3, False)]
        self.assertEqual(run_batch(reqs, "edf")[0], 1)
        self.assertEqual(run_batch(reqs, "optimal")[0], 2)
        self.assertEqual(len(optimal_subset(reqs)), 2)

    def test_batch_census_ordering(self):
        bc = batch_census(trials=400)
        for prune in (False, True):
            r = bc[prune]
            self.assertEqual(r["gate"][1], 0)
        # gate beats FIFO on aggregate only before pruning; after
        # pruning FIFO passes it while gate still delivers cohort 0
        self.assertGreater(bc[False]["gate"][0], bc[False]["fifo"][0])
        self.assertLess(bc[True]["gate"][0], bc[True]["fifo"][0])
        for prune in (False, True):
            r = bc[prune]
            self.assertGreaterEqual(r["optimal"][0], r["controller"][0])
            self.assertGreater(r["controller"][0], r["edf"][0])
            self.assertGreater(r["controller"][1], r["edf"][1])
        # pruning helps every non-gate strategy's cohort
        for s in ("fifo", "edf", "controller", "optimal"):
            self.assertGreater(bc[True][s][1], bc[False][s][1])


class TestSimulation(unittest.TestCase):
    def test_gate_meets_aggregate_slo_cohort_zero(self):
        agg, coh = simulate("gate", trials=20)
        self.assertGreater(agg, 0.95)
        self.assertEqual(coh, 0.0)

    def test_controller_matches_edf_adaptive_wins(self):
        edf = simulate("edf", trials=20)
        ctrl = simulate("controller", trials=20)
        adapt = simulate("edf", trials=20, adaptive=True)
        self.assertAlmostEqual(edf[1], ctrl[1], delta=0.02)
        self.assertGreater(adapt[1], ctrl[1] + 0.1)

    def test_pruning_rescues_cohort(self):
        _, coh_raw = simulate("fifo", trials=20)
        _, coh_pruned = simulate("fifo", trials=20, prune=True)
        self.assertGreater(coh_pruned, coh_raw + 0.2)

    def test_pessimistic_forecast_hurts(self):
        _, coh = simulate("controller", trials=20)
        _, coh_pess = simulate("controller", trials=20, forecast=2.0)
        self.assertLess(coh_pess, coh - 0.2)


class TestWindows(unittest.TestCase):
    def test_straddling_burst(self):
        seq = [0] * 45 + [1] * 10 + [0] * 45
        aligned, sliding = window_maxima(seq, 10)
        self.assertEqual(aligned, Fraction(1, 2))
        self.assertEqual(sliding, 1)

    def test_window_census_concealment(self):
        r = window_census()
        self.assertEqual(r["conceal_given_pass"], Fraction(865, 1296))
        self.assertGreater(r["conceal_given_pass"], Fraction(1, 2))
        self.assertEqual(r["worst_ratio"], 2)


if __name__ == "__main__":
    unittest.main()
