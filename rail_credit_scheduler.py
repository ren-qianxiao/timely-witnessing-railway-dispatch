"""Causal checkpoint scheduling under a shared per-prefix attempt envelope."""

from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from itertools import combinations, repeat
from math import exp
import argparse
import json
import random
from statistics import mean

from checkpoint_schedule import DEPS, SURVIVORS, Slot, advance, choose, frontier_by_fault, outcomes
from rail_clock_replay import count_by_deadline
from rail_deadline_policies import deadline_targets
from rail_trace_replay import ROOT, contact_slots, segments


DEADLINE = 120
CAPACITY = 3
GUARDS = (0, 30, 45, 60, 90, 120)
EXTRA_GUARDS = (15, 75, 105)
GUARD_INDEX = {f"guard{seconds}": i for i, seconds in enumerate((*GUARDS, *EXTRA_GUARDS))}
CONVENTIONAL = ("prefix_greedy", "age3", *(f"guard{g}" for g in GUARDS))
EXTRA_CONVENTIONAL = tuple(f"guard{g}" for g in EXTRA_GUARDS)
POLICIES = (*CONVENTIONAL, "on_time", "fault_progress", "forecast")
ABLATIONS = ("uniform", "earliest", "on_time_full", "all_receipts", "isolated", "isolated_all_receipts",
             "weighted_count")
ISOLATED_SURVIVORS = tuple(((1 << len(DEPS)) - 1) ^ (1 << j) for j, deps in enumerate(DEPS) if deps)
RATES = (2, 3, 4, 6)  # Credits per interval, in half-attempt units.


@dataclass(frozen=True)
class Decision:
    visible: int
    witness_levels: tuple[int, ...]
    prefix: int
    cap: int
    index: int
    age_target: int
    guard_targets: tuple[int, ...]
    values: tuple[float, ...]
    forecast_values: tuple[float, ...]


@lru_cache(maxsize=256)
def catalog(visible, cap):
    endpoints = [j for j in range(len(DEPS)) if visible & (1 << j)]
    return tuple(plan for n in range(1, cap + 1) for plan in combinations(endpoints, n))


def receipt_values(receipts, start, issued, *, deadline=DEADLINE, forecast_seconds=0,
                   include_zero_slack=False):
    """Cumulative rewards over all receipt indices issued by this decision."""
    now = start + timedelta(seconds=forecast_seconds)
    first_pending = bisect_left if include_zero_slack else bisect_right
    oldest = first_pending(receipts, now - timedelta(seconds=deadline), hi=issued)
    values = [0.0] * (oldest + 1)
    for stamp in receipts[oldest:issued]:
        slack = deadline - (now - stamp).total_seconds()
        values.append(values[-1] + exp(-slack / (deadline / 2)))
    return tuple(values)


def ranked_plan(state, levels, policy, survivors_by_fault=SURVIVORS):
    values = state.forecast_values if policy == "forecast" else state.values
    if policy in ("all_receipts", "isolated_all_receipts"):
        values = tuple(range(len(values)))
    if policy in ("uniform", "earliest"):
        first_pending = bisect_left(values, 1e-15)
        values = tuple(max(0, index - first_pending + 1) for index in range(len(values)))
        if policy == "earliest":
            first_required = max(first_pending, min(levels) + 1)
            values = tuple(int(index >= first_required) for index in range(len(values)))
    original = values[min(levels)]
    outcomes_utility = {}
    best, best_ratio = (), 0.0
    plans = catalog(state.visible, state.cap)
    if policy == "on_time_full":
        plans = tuple(plan for plan in plans if len(plan) == min(state.cap, state.visible.bit_count()))
    for plan in plans:
        expected = 0.0
        for mask, weight in outcomes(plan):
            if mask not in outcomes_utility:
                updated = [state.prefix if mask & survivors else old
                           for survivors, old in zip(survivors_by_fault, levels, strict=True)]
                gain = values[min(updated)] - original
                if policy in ("fault_progress", "forecast"):
                    gain += sum(values[new] - values[old] for new, old in zip(updated, levels, strict=True)) / (4 * len(levels))
                outcomes_utility[mask] = gain
            expected += weight * outcomes_utility[mask]
        ratio = expected / (len(plan) * 10 ** len(plan))
        if ratio > best_ratio + 1e-12:
            best, best_ratio = plan, ratio
    return best


def schedule(policy, state):
    if state.cap == 0 or state.visible == 0:
        return ()
    if policy in ("isolated", "isolated_all_receipts"):
        levels = tuple(max((value for j, value in enumerate(state.witness_levels) if mask & (1 << j)),
                           default=0) for mask in ISOLATED_SURVIVORS)
        return ranked_plan(state, levels, policy, ISOLATED_SURVIVORS)
    levels = frontier_by_fault(state.witness_levels)
    if policy == "weighted_count":
        # Use the proposed send/no-send and count decision, then rank by prefix alone.
        count = len(ranked_plan(state, levels, "on_time"))
        if not count:
            return ()
        return choose("myopic", state.visible, state.witness_levels, state.prefix, count, state.index)
    if policy in {"on_time", "fault_progress", "forecast", *ABLATIONS}:
        return ranked_plan(state, levels, policy)
    targets = {"prefix_greedy": state.prefix, "age3": state.age_target}
    target = targets[policy] if policy in targets else state.guard_targets[GUARD_INDEX[policy]]
    return (choose("myopic", state.visible, state.witness_levels, state.prefix, state.cap, state.index)
            if min(levels) < target else ())


def policy_inputs(starts, ends, *, receipts=None, deadline=DEADLINE, include_zero_slack=False):
    receipts = starts if receipts is None else receipts
    prefixes = tuple(bisect_right(receipts, start) for start in starts)
    guards = list(zip(*(deadline_targets(starts, deadline, window * deadline / DEADLINE, receipts=receipts,
                                         include_zero_slack=include_zero_slack)
                        for window in (*GUARDS, *EXTRA_GUARDS)), strict=True))
    values = [receipt_values(receipts, start, n, deadline=deadline, include_zero_slack=include_zero_slack)
              for start, n in zip(starts, prefixes, strict=True)]
    forecasts = [30] + [(b - a).total_seconds() for a, b in zip(starts, ends, strict=True)][:-1]
    forecast_values = [receipt_values(receipts, start, n, deadline=deadline, forecast_seconds=seconds,
                                      include_zero_slack=include_zero_slack)
                       for start, n, seconds in zip(starts, prefixes, forecasts, strict=True)]
    return guards, values, forecast_values


def elapsed_refills(starts, rate, reference_seconds):
    """Represent fractional credits exactly using integer microsecond ticks."""
    reference = reference_seconds * 1_000_000
    intervals = (b - a for a, b in zip(starts[:-1], starts[1:], strict=True))
    ticks = [(delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
             for delta in intervals]
    if reference <= 0 or any(tick <= 0 for tick in ticks):
        raise ValueError("Expected a positive reference period and strictly increasing starts")
    return (rate * reference, *(rate * tick for tick in ticks)), 2 * reference


def apply_credit_schedule(policy, slots, refills, attempt_price, guards, values, forecast_values, *, action_log=None):
    level = (0,) * len(DEPS)
    attempts = 0
    credits = CAPACITY * attempt_price
    released = credits
    certified = []
    for i, (slot, refill) in enumerate(zip(slots, refills, strict=True)):
        released += refill
        credits = min(2 * CAPACITY * attempt_price, credits + refill)
        cap = min(CAPACITY, credits // attempt_price)
        age_target = slots[i - 2].prefix if i >= 2 else 0
        state = Decision(slot.visible, level, slot.prefix, cap, i, age_target, guards[i], values[i], forecast_values[i])
        plan = schedule(policy, state)
        if action_log is not None:
            action_log.append(plan)
        attempts += len(plan)
        credits -= attempt_price * len(plan)
        assert credits >= 0 and attempt_price * attempts <= released
        level = advance(level, plan, slot)
        certified.append(min(frontier_by_fault(level)))
    return attempts, certified


def replay_policy(policy, slots, rate, guards, values, forecast_values, *, action_log=None):
    return apply_credit_schedule(policy, slots, repeat(rate, len(slots)), 2, guards, values,
                                 forecast_values, action_log=action_log)


def burst_receipts(starts, width, rng):
    """Assign each group of openings' receipts to one randomly selected opening."""
    receipts = []
    for i in range(0, len(starts), width):
        group = starts[i:i + width]
        receipts.extend([rng.choice(group)] * len(group))
    return receipts


def evaluate(runs, seed_offset, threshold=.5, swap=False, rates=RATES, policies=POLICIES, *,
             refill_seconds=None, arrival_batch=1, deadline=DEADLINE, carrier_correlation=0.0,
             decision_period=None, decision_phase=0, include_zero_slack=False):
    if decision_period is not None and not 0 <= decision_phase < decision_period:
        raise ValueError("Invalid periodic decision phase")
    rows = {}
    for journey, pieces in sorted(runs.items()):
        rng = random.Random(810000 + seed_offset + journey)
        arrivals_rng = random.Random(1910000 + seed_offset + journey)
        common_rng = random.Random(2710000 + seed_offset + journey)
        counts = {rate: {p: Counter() for p in policies} for rate in rates}
        for piece in pieces:
            starts, ends = ([row[c] for row in piece] for c in (0, 1))
            slots = contact_slots(piece, threshold, swap, rng, carrier_correlation=carrier_correlation,
                                  common_rng=common_rng)
            receipts = starts if arrival_batch == 1 else burst_receipts(starts, arrival_batch, arrivals_rng)
            if arrival_batch != 1:
                slots = tuple(Slot(bisect_right(receipts, start), slot.visible, slot.delivered)
                              for start, slot in zip(starts, slots, strict=True))
            if decision_period is not None:
                eligible = (start.hour * 3600 + start.minute * 60 + start.second for start in starts)
                slots = tuple(Slot(slot.prefix, slot.visible if elapsed % decision_period == decision_phase else 0,
                                   slot.delivered) for elapsed, slot in zip(eligible, slots, strict=True))
            inputs = policy_inputs(starts, ends, receipts=receipts, deadline=deadline,
                                   include_zero_slack=include_zero_slack)
            for rate, case in counts.items():
                elapsed_budget = elapsed_refills(starts, rate, refill_seconds) if refill_seconds is not None else None
                for p, counter in case.items():
                    if elapsed_budget is None:
                        attempts, frontier = replay_policy(p, slots, rate, *inputs)
                    else:
                        attempts, frontier = apply_credit_schedule(p, slots, *elapsed_budget, *inputs)
                    for credit, reply_times in (("opened", starts), ("closed", ends)):
                        n, k = count_by_deadline(receipts, reply_times, frontier, deadline, observed_end=ends[-1])
                        counter.update({f"met_{credit}": k})
                    counter.update(eligible=n, attempts=attempts)
        rows[journey] = counts
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offset", type=int, nargs="+", required=True)
    parser.add_argument("--rates", type=int, nargs="+", default=RATES)
    parser.add_argument("--policies", nargs="+", choices=(*POLICIES, *ABLATIONS, *EXTRA_CONVENTIONAL),
                        default=POLICIES)
    parser.add_argument("--threshold", type=float, default=.5)
    parser.add_argument("--swap", action="store_true")
    parser.add_argument("--refill-seconds", type=int, help="Use a causal elapsed-time bank with this reference period")
    parser.add_argument("--arrival-batch", type=int, default=1)
    parser.add_argument("--deadline", type=int, default=DEADLINE)
    parser.add_argument("--carrier-correlation", type=float, default=0.0)
    parser.add_argument("--include-zero-slack", action="store_true", help="Reproduce the original decision boundary")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.arrival_batch < 1 or args.deadline < 1:
        parser.error("arrival batches and deadlines must be positive")
    if not 0 <= args.carrier_correlation <= 1:
        parser.error("carrier correlation must be between zero and one")
    runs, flow = segments()
    result = {"flow": flow, "threshold": args.threshold, "swap": args.swap,
              "deadline": args.deadline, "include_zero_slack": args.include_zero_slack, "batches": []}
    if args.refill_seconds is not None:
        result["refill_seconds"] = args.refill_seconds
    if args.arrival_batch != 1:
        result["arrival_batch"] = args.arrival_batch
    if args.carrier_correlation:
        result["carrier_dependence_mixture_weight"] = args.carrier_correlation
    for seed in args.offset:
        rows = evaluate(runs, seed, args.threshold, args.swap, args.rates, args.policies,
                        refill_seconds=args.refill_seconds, arrival_batch=args.arrival_batch, deadline=args.deadline,
                        carrier_correlation=args.carrier_correlation, include_zero_slack=args.include_zero_slack)
        result["batches"].append({"offset": seed, "journeys": rows})
        for rate in args.rates:
            print(seed,rate,[(p, round(mean(j[rate][p]["attempts"] for j in rows.values()),1),
                              round(100*mean(j[rate][p]["met_closed"]/j[rate][p]["eligible"] for j in rows.values()),2))
                             for p in args.policies], flush=True)
    (ROOT / args.out).write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
