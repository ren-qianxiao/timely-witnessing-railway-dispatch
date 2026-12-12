from itertools import combinations, product
from math import inf
import unittest

from fault_sets import Coverage, count_mask, disjoint_mask, historical_bound, maximal_faults
from placement import DEPS, ENDPOINTS, FAULTS, feasible_plans


class FaultSetTests(unittest.TestCase):
    def test_pairwise_overlapping_triangle_still_proves_existence(self):
        deps = (0b011, 0b110, 0b101)
        proof = tuple(zip(deps, (4, 6, 7)))
        self.assertEqual(historical_bound(proof, (1, 2, 4)), 7)
        self.assertEqual(historical_bound(proof[:2], (1, 2, 4)), inf)
        self.assertEqual(disjoint_mask((1, 1, 1), deps, (0, 1, 2)), 0)
        self.assertEqual(Coverage((1, 1, 1), deps, (1, 2, 4)).mask((0, 1, 2)), 1)

    def test_counting_distinct_endpoints_can_ignore_a_shared_dependency(self):
        self.assertEqual(count_mask((1, 1), (1, 1), (0, 1)), 1)
        self.assertEqual(Coverage((1, 1), (1, 1), (1,)).mask((0, 1)), 0)

    def test_the_latest_consistent_creation_time_equals_bound(self):
        for deps, times in product(product(range(8), repeat=3), product((0, 1, 2), repeat=3)):
            fault_sets = (1, 2, 4)
            proofs = tuple(zip(deps, times))
            possible = [
                assumed_time for assumed_time in range(4)
                if any(all((dep & fault) or assumed_time <= observed
                           for dep, observed in proofs) for fault in fault_sets)
            ]
            reference = max(possible)
            reference = inf if reference == 3 else reference
            self.assertEqual(historical_bound(proofs, fault_sets), reference)

    def test_threshold_bitsets_equal_per_record_time_decision(self):
        records = ((4, 3, 2, 5, 7, 6), (8, 2, 3, 1, 6, 3), (3, 3, 3, 3, 3, 3))
        deps = DEPS[:6]
        timely = tuple(sum((value < 4) << index for index, value in enumerate(column))
                       for column in zip(*records))
        coverage = Coverage(timely, deps, FAULTS)
        for size in range(1, 7):
            for plan in combinations(range(6), size):
                expected = sum((historical_bound([(deps[i], row[i]) for i in plan],
                                                  FAULTS) < 4) << index
                               for index, row in enumerate(records))
                self.assertEqual(coverage.mask(plan), expected)
                self.assertEqual(disjoint_mask(timely, deps, plan) & ~expected, 0)

    def test_maximal_fault_filter_and_multi_component_limit(self):
        self.assertEqual(maximal_faults((0, 1, 2, 3, 8, 8)), (3, 8))
        deps = (1, 2)
        self.assertEqual(historical_bound(((1, 2), (2, 3)), (1, 2)), 3)
        self.assertEqual(historical_bound(((1, 2), (2, 3)), (1, 2, 3)), inf)

    def test_budgets_include_every_feasible_choice(self):
        for budget in (2, 3, 4, 5, 6):
            self.assertEqual(set(feasible_plans(budget)), {
                (0, *(index for index in range(1, len(ENDPOINTS)) if choice & (1 << index)))
                for choice in range(0, 1 << len(ENDPOINTS), 2)
                if sum(ep.cost for index, ep in enumerate(ENDPOINTS) if choice & (1 << index)) <= budget
            })


if __name__ == "__main__":
    unittest.main()
