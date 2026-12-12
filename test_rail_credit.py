"""Check the hindsight formulation against exhaustive trace decisions."""

from datetime import datetime, timedelta
from itertools import combinations, product
import random
import unittest

from checkpoint_schedule import DEPS, SURVIVORS, Slot, advance, frontier_by_fault, outcomes
from rail_clock_replay import count_by_deadline
from rail_credit_oracle import hindsight
from rail_credit_scheduler import (DEADLINE, apply_credit_schedule, burst_receipts, elapsed_refills,
                                  policy_inputs, receipt_values, replay_policy)
from rail_deadline_policies import deadline_targets


class CreditReplayTests(unittest.TestCase):
    def setUp(self):
        origin = datetime(2024, 1, 1)
        self.starts = [origin + timedelta(seconds=40 * i) for i in range(6)]
        self.ends = [stamp + timedelta(seconds=40) for stamp in self.starts]
        self.slots = tuple(Slot(i + 1, mask, mask) for i, mask in enumerate((7, 16, 9, 10, 2, 24)))

    def test_oracle_matches_exhaustive_search(self):
        rate, total = 2, 5

        def search(t, credits, spending, levels, history):
            if t == len(self.slots):
                return count_by_deadline(self.starts, self.ends, history, DEADLINE)[1]
            slot = self.slots[t]
            available = tuple(j for j in range(len(DEPS)) if slot.delivered & (1 << j))
            credits = min(12, credits + rate)
            capacity = min(credits // 2, 3, total - spending)
            best = 0
            for n in range(capacity + 1):
                for plan in combinations(available, n):
                    new = advance(levels, plan, slot)
                    best = max(best, search(t + 1, credits - 2*n, spending + n, new,
                                            [*history, min(frontier_by_fault(new))]))
            return best

        exact = search(0, 6, 0, (0,)*len(DEPS), [])
        self.assertGreater(exact, 0)
        self.assertEqual(hindsight(self.starts, self.ends, self.slots, rate, total), (exact, exact, True))

    def test_realized_outcomes_do_not_select_current_action(self):
        # Histories first diverge after applying the different realized outcome.
        # Only pairs of single-slot inputs are replayed so they share the same prior state.
        inputs = policy_inputs(self.starts[:1], self.ends[:1])
        open_slot, closed_slot = Slot(1, 7, 7), Slot(1, 7, 0)
        a, witnessed = replay_policy("on_time", (open_slot,), 2, *inputs)
        b, missing = replay_policy("on_time", (closed_slot,), 2, *inputs)
        self.assertEqual(a, b)
        self.assertGreater(witnessed[0], missing[0])

    def test_equal_observation_periods_give_identical_credit_schedules(self):
        inputs = policy_inputs(self.starts, self.ends)
        for rate in (2, 3, 4):
            clock = elapsed_refills(self.starts, rate, 40)
            self.assertEqual(replay_policy("on_time", self.slots, rate, *inputs),
                             apply_credit_schedule("on_time", self.slots, *clock, *inputs))

    def test_zero_slack_is_excluded_at_dispatch_but_allowed_on_arrival(self):
        birth = self.starts[0]
        due = birth + timedelta(seconds=DEADLINE)
        self.assertEqual(receipt_values((birth,), due, 1), (0.0, 0.0))
        self.assertEqual(receipt_values((birth,), due, 1, include_zero_slack=True), (0.0, 1.0))
        self.assertEqual(deadline_targets((due,), DEADLINE, 90, receipts=(birth,),
                                          include_zero_slack=False), (0,))
        self.assertEqual(count_by_deadline((birth,), (due,), (1,), DEADLINE), (1, 1))

    def test_fractional_clock_credits_use_only_observed_openings(self):
        base = self.starts[0]
        starts = [base + timedelta(milliseconds=t) for t in (0, 625, 2250)]
        refills, price = elapsed_refills(starts, 3, 2)
        self.assertEqual((refills, price), ((6000000, 1875000, 4875000), 4000000))
        with self.assertRaises(ValueError):
            elapsed_refills(starts[::-1], 3, 2)

    def test_bursts_preserve_total_arrivals_and_keep_joint_deadlines(self):
        receipts = burst_receipts(self.starts, 3, random.Random(23))
        self.assertEqual(len(receipts), len(self.starts))
        self.assertEqual(receipts[:3], [receipts[0]] * 3)
        self.assertEqual(receipts[3:], [receipts[3]] * 3)
        self.assertIn(receipts[0], self.starts[:3])
        self.assertIn(receipts[3], self.starts[3:])
        # At an elapsed time of 120 seconds both earlier receipts reach the same deadline.
        targets = deadline_targets(self.starts, 120, 0, receipts=[self.starts[0]] * 2)
        self.assertEqual(targets[:4], (0, 0, 0, 2))

    def test_hindsight_cannot_move_attempts_when_every_slot_is_fixed_to_zero(self):
        limits = (0,) * len(self.slots)
        self.assertEqual(hindsight(self.starts, self.ends, self.slots, 2, 5,
                                   per_slot_attempts=limits), (0, 0, True))

    def test_positive_gain_requires_covering_every_outstanding_fault(self):
        # Five remote witnesses and no local anchor. Index one has expired.
        values = (0.0, 0.0, 0.8, 1.0)
        for history in product(range(3), repeat=5):
            state = (*history, 0)
            levels = frontier_by_fault(state)
            q = min(levels)
            k = max(q + 1, 2)
            missing = [survivors for survivors, level in zip(SURVIVORS, levels, strict=True) if level < k]
            for size in (1, 2, 3):
                for plan in combinations(range(5), size):
                    mask = sum(1 << j for j in plan)
                    predicted = all(mask & survivors for survivors in missing)
                    gain = 0
                    for delivered, probability_mass in outcomes(plan):
                        updated = advance(state, plan, Slot(3, mask, delivered))
                        gain += probability_mass * (values[min(frontier_by_fault(updated))] - values[q])
                    self.assertEqual(gain > 0, predicted)
