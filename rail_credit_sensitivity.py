"""Rescore archived-style checkpoint decisions under alternative reply times."""

from collections import Counter
import csv
import random
from statistics import mean

from checkpoint_schedule import replay
from rail_clock_replay import count_by_deadline
from rail_deadline_policies import deadline_targets
from rail_trace_replay import contact_slots, segments
from reviewer_tables import DEST, export, read_json


def main():
    runs, _ = segments()
    with (DEST / "rail_cost_matched.csv").open(encoding="utf-8", newline="") as handle:
        weights = {int(row["run_id"]): row for row in csv.DictReader(handle)}
    offsets = read_json("rail_deadline_policy_results.json")["seed_offsets"]
    outputs = []
    for offset in offsets:
        for journey, pieces in sorted(runs.items()):
            fit = weights[journey]
            names = (fit["policy_a"], fit["policy_b"], "triggered_blocks", "selective_blocks")
            rng = random.Random(810000 + offset + journey)
            counts = Counter()
            for piece in pieces:
                starts, ends = ([item[col] for item in piece] for col in (0, 1))
                reply_times = {"start": starts, "end": ends,
                               "midpoint": [a + (b - a) / 2 for a, b in zip(starts, ends, strict=True)]}
                slots = contact_slots(piece, .5, False, rng)
                for name in sorted(set(names) - {"silent"}):
                    endpoint_policy, trigger = name.split("_", 1)
                    targets = None
                    if trigger.startswith("guard"):
                        targets = deadline_targets(starts, 120, int(trigger.removeprefix("guard")))
                    if trigger == "immediate":
                        targets = tuple(range(1, len(piece) + 1))
                    frontier = []
                    policy = "selective" if endpoint_policy == "selective" else "triggered_myopic"
                    replay(policy, slots, 3, certified_after_slot=frontier, planning_targets=targets)
                    for credential, times in reply_times.items():
                        n, met = count_by_deadline(starts, times, frontier, 120, observed_end=ends[-1])
                        counts[(credential, name)] += met
                        if name == "selective_blocks" and credential == "end":
                            counts["eligible"] += n
            for credential in ("start", "midpoint", "end"):
                a, b, w = fit["policy_a"], fit["policy_b"], float(fit["weight_b"])
                n = counts["eligible"]
                mix = (1 - w) * counts[credential, a] + w * counts[credential, b]
                outputs.append(dict(seed_offset=offset, run_id=journey, reply_credit=credential,
                                    eligible=n, selective=counts[credential, "selective_blocks"],
                                    triggered=counts[credential, "triggered_blocks"], mixed_expected=mix))
    assert len(outputs) == 8 * 31 * 3
    export("rail_reply_time_sensitivity.csv", outputs)
    for credential in ("start", "midpoint", "end"):
        rows = [r for r in outputs if r["reply_credit"] == credential]
        rates = [100 * mean(r[p] / r["eligible"] for r in rows)
                 for p in ("selective", "triggered", "mixed_expected")]
        print(credential, rates, "selective minus matched", rates[0] - rates[2])


if __name__ == "__main__":
    main()
