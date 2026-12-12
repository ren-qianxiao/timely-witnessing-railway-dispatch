"""Compare causal elapsed-time triggers on previously released coverage traces."""

from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import timedelta
import json
import random
from statistics import mean, quantiles

from checkpoint_schedule import replay
from rail_clock_replay import DEADLINES, count_by_deadline
from rail_trace_replay import ROOT, contact_slots, segments


GUARDS = (0, 30, 60)
POLICIES = {"triggered": "triggered_myopic", "selective": "selective"}


def deadline_targets(starts, seconds, guard, *, receipts=None, include_zero_slack=True):
    """At the opening of each interval, consider already issued receipts only."""
    receipts = starts if receipts is None else receipts
    before = timedelta(seconds=seconds)
    ahead = timedelta(seconds=guard)
    first_pending = bisect_left if include_zero_slack else bisect_right
    targets = []
    for now in starts:
        issued = bisect_right(receipts, now)
        first = first_pending(receipts, now - before, hi=issued)
        stop = bisect_right(receipts, now - before + ahead, hi=issued)
        targets.append(stop if first < stop else 0)
    return tuple(targets)


def evaluate(runs, offset, threshold, swap):
    cases = {}
    for run, pieces in sorted(runs.items()):
        counts = {str(seconds): {} for seconds in DEADLINES}
        rng = random.Random(810000 + offset + run)
        for piece in pieces:
            starts, ends = ([item[col] for item in piece] for col in (0, 1))
            slots = contact_slots(piece, threshold, swap, rng)
            decisions = {}
            for seconds in DEADLINES:
                triggers = {"blocks": None, "immediate": tuple(range(1, len(piece) + 1))}
                triggers.update({f"guard{guard}": deadline_targets(starts, seconds, guard)
                                 for guard in GUARDS})
                for trigger, targets in triggers.items():
                    for name, policy in POLICIES.items():
                        counter = counts[str(seconds)].setdefault(f"{name}_{trigger}", Counter())
                        key = (policy, targets)
                        if key not in decisions:
                            frontiers = []
                            summary = replay(policy, slots, 3, 3, certified_after_slot=frontiers,
                                             planning_targets=targets)
                            decisions[key] = (frontiers, summary["attempts"])
                        frontiers, attempts = decisions[key]
                        n, k = count_by_deadline(starts, ends, frontiers, seconds)
                        counter.update(eligible=n, met=k, attempts=attempts)
        cases[run] = counts
    return cases


def paired_cluster_interval(values, seed=448211, repetitions=10000):
    rng = random.Random(seed)
    means = [mean(rng.choices(values, k=len(values))) for _ in range(repetitions)]
    return quantiles(means, n=40, method="inclusive")[::38]


def summarize(batches):
    journeys = tuple(batches[0])
    output = {}
    for deadline in map(str, DEADLINES):
        rows = {}
        for policy in batches[0][journeys[0]][deadline]:
            base = "triggered_" + policy.split("_", 1)[1]
            deltas, ratios, rates, total_attempts = [], [], [], []
            n = sum(batches[0][j][deadline][policy]["eligible"] for j in journeys)
            for journey in journeys:
                observations = [(b[journey][deadline][policy], b[journey][deadline][base])
                                for b in batches]
                assert all(a["eligible"] == b["eligible"] > 0 for a, b in observations)
                rates.append(mean(a["met"] / a["eligible"] for a, _ in observations))
                total_attempts.append(mean(a["attempts"] for a, _ in observations))
                deltas.append(100 * mean((a["met"] - b["met"]) / a["eligible"]
                                         for a, b in observations))
                ratios.append(mean(a["attempts"] - b["attempts"] for a, b in observations))
            rows[policy] = {"eligible": n, "mean_pct": 100 * mean(rates),
                            "attempts_per_journey": mean(total_attempts),
                            "difference_pp": mean(deltas),
                            "journey_bootstrap_95_pp": paired_cluster_interval(deltas),
                            "attempt_difference_per_journey": mean(ratios)}
        output[deadline] = rows
    return output


def main():
    runs, flow = segments()
    batches = [evaluate(runs, i * 10000, .5, False) for i in range(8)]
    summary = summarize(batches)
    # The slot-triggered arm must reconstruct the archived clock replay exactly.
    original = json.loads((ROOT / "rail_clock_results.json").read_text(encoding="utf-8"))
    for current, previous in zip(batches, original["batches"], strict=True):
        for run in previous["runs"]:
            for seconds in map(str, DEADLINES):
                for name, policy in POLICIES.items():
                    assert current[run["run"]][seconds][f"{name}_blocks"] == {
                        "eligible": run[policy][f"eligible_{seconds}"],
                        "met": run[policy][f"met_{seconds}"], "attempts": run[policy]["attempts"]}
    output = {"flow": flow, "threshold": .5, "swap": False, "seed_offsets": list(range(0, 80000, 10000)),
              "summary": summary, "runs": batches}
    (ROOT / "rail_deadline_policy_results.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    for name, row in summary["120"].items():
        print(name, {key: round(value, 3) for key, value in row.items() if isinstance(value, float)})


if __name__ == "__main__":
    main()
