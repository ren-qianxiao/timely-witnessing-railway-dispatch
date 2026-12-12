from itertools import product
import unittest

from simulate import POLICIES, Observation, decisions


def evaluate(witnesses, *, cutoff=10.0, actual=10.0):
    tsa = Observation(-1, 30.0, 0.0)
    return dict(zip(POLICIES, decisions(tsa, tuple(witnesses), 20.0, cutoff, actual)))


class DecisionTests(unittest.TestCase):
    def test_two_receipts_from_one_domain_are_not_two_witnesses(self):
        result = evaluate([Observation(0, 2, 0), Observation(0, 3, 0)])
        self.assertTrue(result["count_receipts"])
        self.assertFalse(result["two_domains_with_bounds"])

    def test_point_time_and_cutoff_equality_are_not_sufficient(self):
        result = evaluate([Observation(0, 9.5, 0.5), Observation(1, 9.7, 0.5)])
        self.assertTrue(result["two_domains_point_time"])
        self.assertFalse(result["two_domains_with_bounds"])

    def test_two_independent_timely_upper_bounds_suffice(self):
        result = evaluate([Observation(0, 7, 1), Observation(1, 8, 1)])
        self.assertTrue(result["two_domains_with_bounds"])

    def test_single_trusted_tsa_suffices(self):
        result = dict(zip(POLICIES, decisions(Observation(-1, 8, 1), (), 20, 10, 10)))
        self.assertTrue(result["two_domains_with_bounds"])

    def test_trusted_local_baseline_is_independent_of_witnesses(self):
        args = (Observation(-1, 30, 0), (), 20, 10, 10, Observation(-2, 8, 1))
        result = dict(zip(POLICIES, decisions(*args)))
        self.assertTrue(result["tsa_plus_trusted_local"])
        self.assertFalse(result["two_domains_with_bounds"])

    def test_bounded_model_exhaustive_post_boundary(self):
        # Event time at or after 10, honest upper bounds at least the event time.
        for event_time, faulty in product((10, 11, 12), (-1, 0, 1, 2)):
            honest_options = (None, Observation(-2, event_time - 0.5, 0.5),
                              Observation(-2, event_time + 1, 0.5))
            faulty_options = (None, Observation(-2, 2, 0), Observation(-2, 9, 0))
            possibilities = [faulty_options if i == faulty else honest_options for i in range(3)]
            for observation_choices in product(*possibilities):
                witnesses = [Observation(domain, item.time, item.error_bound)
                             for domain, item in enumerate(observation_choices)
                             if item is not None]
                self.assertFalse(evaluate(witnesses)["two_domains_with_bounds"])

    def test_two_explicit_assumption_failures(self):
        faulty_domains = [Observation(0, 2, 0), Observation(1, 3, 0)]
        self.assertTrue(evaluate(faulty_domains)["two_domains_with_bounds"])
        late_honest = [Observation(0, 10.5, 0.5), Observation(1, 11, 0.5)]
        self.assertTrue(evaluate(late_honest, cutoff=12)["two_domains_with_bounds"])
        self.assertFalse(evaluate(late_honest, cutoff=12)["oracle_cutoff"])


if __name__ == "__main__":
    unittest.main()
