"""Score the same checkpoint decisions against elapsed-time service deadlines."""
from bisect import bisect_left
from collections import Counter
from datetime import timedelta
import json
import random
from statistics import mean, median, quantiles

from checkpoint_schedule import DEPS, advance, frontier_by_fault, replay
from rail_trace_replay import ROOT, contact_slots, segments


DEADLINES = (30, 60, 120, 300)
POLICIES = ("triggered_myopic", "selective")
SERIES = (*POLICIES, "all_visible", "end_of_interval")


def count_by_deadline(starts, reply_times, frontiers, seconds, *, observed_end=None):
    eligible = met = 0
    observed_end = reply_times[-1] if observed_end is None else observed_end
    for i, start in enumerate(starts):
        deadline = start + timedelta(seconds=seconds)
        if deadline > observed_end:
            break
        eligible += 1
        j = bisect_left(frontiers, i + 1)
        if j < len(frontiers) and reply_times[j] <= deadline:
            met += 1
    return eligible, met


def evaluate(runs, offset):
    per_run = []
    for run, pieces in sorted(runs.items()):
        rng = random.Random(810000 + offset + run)
        counts = {p: Counter() for p in SERIES}
        for piece in pieces:
            slots = contact_slots(piece, .5, False, rng)
            starts, ends = ([item[col] for item in piece] for col in (0, 1))
            witness_levels = (0,) * len(DEPS)
            all_visible = []
            for slot in slots:
                plan = tuple(j for j in range(len(DEPS)) if slot.visible & (1 << j))
                witness_levels = advance(witness_levels, plan, slot)
                all_visible.append(min(frontier_by_fault(witness_levels)))
            for policy in SERIES:
                frontiers = []
                if policy in POLICIES:
                    summary = replay(policy, slots, 3, 3, certified_after_slot=frontiers)
                    counts[policy]["attempts"] += summary["attempts"]
                    assert all(x <= y for x, y in zip(frontiers, all_visible, strict=True))
                elif policy == "all_visible":
                    frontiers = all_visible
                else:
                    frontiers = [slot.prefix for slot in slots]
                for seconds in DEADLINES:
                    n, k = count_by_deadline(starts, ends, frontiers, seconds)
                    counts[policy][f"eligible_{seconds}"] += n
                    counts[policy][f"met_{seconds}"] += k
        per_run.append({"run": run, **counts})
    results = {}
    for seconds in DEADLINES:
        n, k = f"eligible_{seconds}", f"met_{seconds}"
        for row in per_run:
            assert len({row[p][n] for p in SERIES}) == 1 and row["selective"][n] > 0
        rates = {p: [row[p][k] / row[p][n] for row in per_run] for p in SERIES}
        results[seconds] = {"eligible": sum(r[POLICIES[0]][n] for r in per_run),
                            "per_run_mean": {p: mean(rates[p]) for p in SERIES},
                            "paired_pp": 100 * mean(b - a for a, b in zip(
                                rates["triggered_myopic"], rates["selective"], strict=True))}
    return {"seed_offset": offset, "deadlines": results, "runs": per_run}


def main():
    runs, flow = segments()
    elapsed = [(piece[i + 3][0] - piece[i][0]).total_seconds() for pieces in runs.values()
               for piece in pieces for i in range(len(piece) - 3)]
    tenths = quantiles(elapsed, n=10, method="inclusive")
    clock = {"n": len(elapsed), "p10": tenths[0], "median": median(elapsed), "p90": tenths[-1]}
    batches = [evaluate(runs, 10000 * i) for i in range(8)]
    output = {"source": "10.5281/zenodo.47707", "flow": flow, "three_intervals_seconds": clock,
              "batches": batches}
    (ROOT / "rail_clock_results.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(clock)
    for seconds, row in batches[0]["deadlines"].items():
        changes = [b["deadlines"][seconds]["paired_pp"] for b in batches]
        print(seconds, row, "min/max", min(changes), max(changes))


if __name__ == "__main__":
    main()
