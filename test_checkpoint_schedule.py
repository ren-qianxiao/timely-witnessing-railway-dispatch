from datetime import datetime, timedelta
from itertools import product
import unittest
from rail_clock_replay import count_by_deadline

from checkpoint_schedule import (DEPS, FAULTS, PROFILES, Slot, actions, choose,
                                 frontier_by_fault, lower_probability, reach_probability,
                                 replay, selective, traces)


class CheckpointSchedulerTests(unittest.TestCase):
    def test_elapsed_deadline_equality_and_right_censoring(self):
        t = datetime(2020, 1, 1)
        starts = [t + timedelta(seconds=n) for n in (0, 12, 25)]
        ends = [t + timedelta(seconds=n) for n in (10, 20, 30)]
        self.assertEqual(count_by_deadline(starts, ends, [1, 1, 3], 10), (2, 1))
        self.assertEqual(count_by_deadline(starts, ends, [1, 1, 3], 9), (2, 0))
        self.assertEqual(count_by_deadline(starts, ends, [1, 1, 3], 18), (2, 2))

    def test_after_slot_frontier_records_only_returned_evidence(self):
        history = []
        slots = (Slot(1, 32, 0), Slot(2, 32, 32), Slot(3, 0, 0))
        replay("myopic", slots, 1, certified_after_slot=history)
        self.assertEqual(history, [0, 2, 2])

    def test_frontier_matches_each_receipt_query(self):
        for values in product((0, 2, 4), repeat=len(DEPS)):
            expected = sum(all(any(n >= r and not dep & fault
                                   for n, dep in zip(values, DEPS, strict=True))
                               for fault in FAULTS) for r in range(1, 5))
            self.assertEqual(min(frontier_by_fault(values)), expected)

    def test_independence_overstates_redundancy_with_shared_loss(self):
        plan = (0, 1)
        floors = (.8, .8, .7, .7, .6, .9)
        self.assertAlmostEqual(reach_probability(plan, (0b11,), floors), .96)
        self.assertAlmostEqual(lower_probability(plan, (0b11,), floors), .80)
        self.assertAlmostEqual(lower_probability(plan, (0b01, 0b10), floors), .60)

    def test_actions_use_only_visible_paths_and_respect_cap(self):
        visible = 0b100101
        for policy in ("cyclic", "oldest", "reliable", "myopic", "failure_rank"):
            self.assertIn(choose(policy, visible, (0,) * 6, 8, 2, 1), actions(visible, 2))

    def test_selective_checks_existing_evidence_before_transmission(self):
        self.assertEqual(selective(0b111111, (0, 0, 0, 0, 0, 4), 10, 3, 4, .88), ())
        self.assertEqual(selective(0b111111, (0,) * 6, 10, 3, 4, .88), (5,))

    def test_audit_boundary_does_not_include_current_slot(self):
        data = (Slot(2, 32, 32), Slot(4, 32, 32), Slot(5, 32, 32))
        result = replay("myopic", data, 1, age=2)
        self.assertEqual(result["area_covered"], 6)
        self.assertEqual(result["area_possible"], 6)
        self.assertEqual(result["covered_due"], 2)
        self.assertEqual(result["final_certified"], 5)

    def test_partial_delivery_cannot_be_counted_before_it_returns(self):
        data = (Slot(2, 32, 0), Slot(4, 32, 32), Slot(5, 32, 32))
        self.assertEqual(replay("myopic", data, 1, age=2)["area_covered"], 4)

    def test_trace_outcomes_are_deterministic_and_masked_by_contacts(self):
        first = traces(PROFILES[0], 91, 100)
        self.assertEqual(first, traces(PROFILES[0], 91, 100))
        self.assertTrue(all(not slot.delivered & ~slot.visible for slot in first))


if __name__ == "__main__":
    unittest.main()
