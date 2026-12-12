"""Matched transmission times, counts and tie rules for three destination rankings."""

from collections import Counter
import random
from statistics import mean

from checkpoint_schedule import DEPS, PROB, SURVIVORS, actions, advance, frontier_by_fault, outcomes
from rail_clock_replay import count_by_deadline
from rail_credit_scheduler import CAPACITY, DEADLINE, receipt_values
from rail_deadline_policies import paired_cluster_interval
from rail_trace_replay import contact_slots, segments
from reviewer_tables import export, read_json


OFFSETS = (910000, 920000, 930000, 940000)
RULES = ("prefix", "pending", "weighted")


def choose_fixed(visible, prefix, levels, count, values, rule):
    before = frontier_by_fault(levels)
    # All candidate action sets have the same size and probability denominator.
    def score(plan):
        reward = total = 0
        for mask, mass in outcomes(plan):
            after = min(prefix if mask & alive else prior
                        for alive, prior in zip(SURVIVORS, before, strict=True))
            total += mass * after
            reward += mass * values[after]
        freshness = sum((prefix-levels[j])*PROB[j] for j in plan)
        return (total if rule == "prefix" else round(reward, 9), total, freshness)

    return max(actions(visible, count), key=score)


def compare(piece, slots, rate):
    starts = [row[0] for row in piece]
    ends = [row[1] for row in piece]
    levels = {rule: (0,)*len(DEPS) for rule in RULES}
    history = {rule: [] for rule in RULES}
    credits = 2*CAPACITY
    counts = Counter()
    for now, slot in zip(starts, slots, strict=True):
        credits = min(4*CAPACITY, credits + rate)
        count = min(CAPACITY, credits//2, slot.visible.bit_count())
        credits -= 2*count
        counts["attempts"] += count
        if count:
            weighted = receipt_values(starts, now, slot.prefix)
            expired = sum(value == 0 for value in weighted) - 1
            pending = tuple(max(0, i-expired) for i in range(slot.prefix+1))
            plans = {}
            for rule in RULES:
                plan = choose_fixed(slot.visible, slot.prefix, levels[rule], count,
                                    weighted if rule == "weighted" else pending, rule)
                assert len(plan) == count
                plans[rule] = plan
                levels[rule] = advance(levels[rule], plan, slot)
            counts["active"] += 1
            counts["weighted_differs"] += plans["weighted"] != plans["prefix"]
            counts["pending_differs"] += plans["pending"] != plans["prefix"]
        for rule in RULES:
            history[rule].append(min(frontier_by_fault(levels[rule])))
    for rule in RULES:
        n, k = count_by_deadline(starts, ends, history[rule], DEADLINE)
        counts[rule] = k
    counts["eligible"] = n
    return counts


def main():
    runs, _ = segments()
    ledger, summary = [], []
    for rate in (2, 3, 4):
        by_run = {}
        for journey, pieces in sorted(runs.items()):
            by_run[journey] = []
            for offset in OFFSETS:
                rng = random.Random(810000 + offset + journey)
                total = Counter()
                for piece in pieces:
                    total.update(compare(piece, contact_slots(piece, .5, False, rng), rate))
                ledger.append(dict(refill=rate/2, journey=journey, offset=offset, **total))
                by_run[journey].append(total)
        rows = [row for group in by_run.values() for row in group]
        assert sum(r["eligible"] for r in rows) == 7235*len(OFFSETS)
        for rule in RULES:
            differences = [100*mean((row[rule]-row["prefix"])/row["eligible"] for row in group)
                           for group in by_run.values()]
            lo, hi = paired_cluster_interval(differences)
            summary.append(dict(refill=rate/2, rule=rule, attempts=mean(row["attempts"] for row in rows),
                                coverage_pct=100*mean(row[rule]/row["eligible"] for row in rows),
                                delta_pp=mean(differences), lower_pp=lo, upper_pp=hi,
                                changed_plans=sum(row[rule+"_differs"] for row in rows),
                                active_decisions=sum(row["active"] for row in rows)))
            print(summary[-1], flush=True)
    export("fixed_schedule_journeys.csv", ledger)
    export("fixed_schedule_summary.csv", summary)
    adaptive_comparison(ledger)


def adaptive_comparison(fixed_rows):
    """Verify the whole-prefix replay and report the adaptive controls on its draws."""
    batches = read_json("rail_credit_mechanism_check.json")["batches"]
    assert tuple(b["offset"] for b in batches) == OFFSETS
    observed = {(row["offset"], str(row["journey"]), str(int(2*row["refill"]))): row
                for row in fixed_rows}
    summary = []
    for rate in ("2", "3", "4"):
        paired = {}
        for batch in batches:
            for key, journey in batch["journeys"].items():
                fixed = observed[batch["offset"], key, rate]
                prefix = journey[rate]["prefix_greedy"]
                assert fixed["prefix"] == prefix["met_closed"]
                assert fixed["attempts"] == prefix["attempts"]
                assert all(row["eligible"] == fixed["eligible"] for row in journey[rate].values())
                paired.setdefault(key, []).append(journey[rate])
        for rule in next(iter(paired.values()))[0]:
            rows = [row[rule] for group in paired.values() for row in group]
            differences = [100 * mean((row["on_time"]["met_closed"]-row[rule]["met_closed"])
                                      / row[rule]["eligible"] for row in group)
                           for group in paired.values()]
            lo, hi = paired_cluster_interval(differences)
            summary.append(dict(refill=int(rate)/2, rule=rule, journeys=len(paired),
                                streams=len(batches), attempts=mean(row["attempts"] for row in rows),
                                coverage_pct=100*mean(row["met_closed"]/row["eligible"] for row in rows),
                                weighted_minus_rule_pp=mean(differences), lower_pp=lo, upper_pp=hi))
    export("adaptive_schedule_summary.csv", summary)


if __name__ == "__main__":
    main()
