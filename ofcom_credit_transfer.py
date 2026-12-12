"""Replay a frozen policy on Ofcom's sampled engineering-train coverage."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime
import json
from statistics import mean

from rail_credit_scheduler import evaluate
from reviewer_tables import DEST, ROOT, export


POLICIES = ("on_time", "guard90", "age3", "isolated", "all_receipts")
OFFSETS = (760000, 770000)


def group_bins(rows, width, threshold):
    pairs = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if int(row["interval_seconds"]) != width:
            continue
        pair = row["operator_a"], row["operator_b"]
        key = int(row["chunk"]) * 100 + int(row["train"].removeprefix("Train"))
        time_bounds = (datetime.fromisoformat(row["start"]), datetime.fromisoformat(row["end"]))
        count = int(row["paired_timestamps"])
        shares = tuple(int(row[f"{col}_{threshold}"]) / count for col in ("a","b"))
        pairs[pair][key].append((*time_bounds, *shares))
    return pairs


def make_runs(cases):
    runs = {}
    for key, observations in cases.items():
        segments, active = [], []
        for row in sorted(observations):
            if active and (row[0] - active[-1][1]).total_seconds() > 120:
                segments.append(active)
                active = []
            if active and row[0] < active[-1][1]:
                raise ValueError("Overlapping bins in the same train slice")
            active.append(row)
        segments.append(active)
        kept = [segment for segment in segments if len(segment) >= 6]
        if kept:
            runs[key] = kept
    return runs


def score(rows, widths, thresholds, *, refill_seconds=None, swap=False, decision_period=None,
          decision_phase=0, include_zero_slack=False):
    all_rows, results = [], []
    for width in widths:
        for threshold in thresholds:
            for pair, cases in sorted(group_bins(rows, width, threshold).items()):
                runs = make_runs(cases)
                results_by_policy = defaultdict(list)
                for offset in OFFSETS:
                    for key, output in evaluate(runs, offset, swap=swap, rates=(2,), policies=POLICIES,
                                                refill_seconds=refill_seconds, decision_period=decision_period,
                                                decision_phase=decision_phase,
                                                include_zero_slack=include_zero_slack).items():
                        for name, stats in output[2].items():
                            if stats["eligible"] == 0:
                                continue
                            row = {"width": width, "rsrp_threshold": threshold, "operator_a": pair[0],
                                   "operator_b": pair[1], "case": key, "offset": offset, "policy": name, **stats}
                            all_rows.append(row)
                            results_by_policy[name].append(row)
                sampled = [r for r in results_by_policy[POLICIES[0]] if r["offset"] == OFFSETS[0]]
                if not sampled:
                    continue
                summary = dict(width=width, rsrp_threshold=threshold, operator_a=pair[0], operator_b=pair[1],
                               cases=len(sampled), segments=sum(map(len, runs.values())),
                               retained_bins=sum(len(piece) for segments in runs.values() for piece in segments),
                               eligible_receipts=sum(row["eligible"] for row in sampled))
                for policy, policy_rows in results_by_policy.items():
                    summary[f"{policy}_attempts"] = mean(row["attempts"] for row in policy_rows)
                    summary[f"{policy}_due_pct"] = 100 * mean(row["met_closed"]/row["eligible"] for row in policy_rows)
                    summary[f"{policy}_opened_pct"] = 100 * mean(row["met_opened"]/row["eligible"] for row in policy_rows)
                summary["on_time_minus_guard90_pp"] = summary["on_time_due_pct"] - summary["guard90_due_pct"]
                print(width, threshold, pair, len(sampled), round(summary["on_time_minus_guard90_pp"], 3), flush=True)
                results.append(summary)
    return all_rows, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", nargs="+", type=int, choices=(30,60), default=(60,30))
    parser.add_argument("--threshold", nargs="+", type=int, choices=(-100,-105,-110), default=(-105,-100,-110))
    parser.add_argument("--refill-seconds", type=int)
    parser.add_argument("--swap", action="store_true")
    parser.add_argument("--decision-period", type=int)
    parser.add_argument("--decision-phase", type=int, default=0)
    parser.add_argument("--include-zero-slack", action="store_true")
    parser.add_argument("--stem", default="ofcom_credit")
    args = parser.parse_args()
    with (DEST/"ofcom_paired_coverage.csv").open(encoding="utf-8", newline="") as f:
        coverage = list(csv.DictReader(f))
    details, summary = score(coverage, args.width, args.threshold, refill_seconds=args.refill_seconds, swap=args.swap,
                             decision_period=args.decision_period, decision_phase=args.decision_phase,
                             include_zero_slack=args.include_zero_slack)
    export(f"{args.stem}_cases.csv", details)
    export(f"{args.stem}_summary.csv", summary)
    result = dict(seed_offsets=OFFSETS, refill_seconds=args.refill_seconds, swapped=args.swap,
                  decision_period=args.decision_period, decision_phase=args.decision_phase,
                  include_zero_slack=args.include_zero_slack, scenarios=summary)
    (ROOT/f"{args.stem}_results.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
