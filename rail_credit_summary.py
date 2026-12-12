"""Report paired coverage with a rate-specific, leave-one-journey-out baseline."""

import argparse
from collections import Counter
import csv
import json
from statistics import mean

from rail_credit_scheduler import CONVENTIONAL, EXTRA_CONVENTIONAL
from rail_deadline_cost import best_mixture
from rail_deadline_policies import paired_cluster_interval
from reviewer_tables import DEST, read_json


def summarize(source, rates, name):
    batches = [b["journeys"] for b in source["batches"]]
    results, ledger = {}, []
    for rate in map(str, rates):
        journeys = {}
        for journey in batches[0]:
            measurements = [b[journey][rate] for b in batches]
            if measurements[0]["on_time"]["eligible"] == 0:
                continue
            journeys[journey] = {p: tuple(mean(row[p]["attempts"] if key == "attempts" else
                                               row[p][key] / row[p]["eligible"] for row in measurements)
                                          for key in ("attempts", "met_closed", "met_opened"))
                                 for p in measurements[0]}
            journeys[journey]["silent"] = (0, 0, 0)
        by_policy = {p: [mean(row[p][i] for row in journeys.values()) for i in range(3)]
                     for p in next(iter(journeys.values()))}
        comparators = tuple(p for p in (*CONVENTIONAL, *EXTRA_CONVENTIONAL, "silent") if p in by_policy)
        differences, optimistic = [], []
        baseline_choices = Counter()
        for journey, row in journeys.items():
            training = [v for j, v in journeys.items() if j != journey]
            points = {p: tuple(mean(v[p][i] for v in training) for i in (0,1))
                      for p in comparators}
            budget = mean(v["on_time"][0] for v in training)
            left, right, weight = best_mixture(points, budget)
            baseline_choices[f"{left}+{right}"] += 1
            b_cost, b_rate, b_start = [(1 - weight) * row[left][i] + weight * row[right][i] for i in range(3)]
            delta = 100 * (row["on_time"][1] - b_rate)
            as_start = 100 * (row["on_time"][2] - b_start)
            differences.append(delta)
            optimistic.append(as_start)
            ledger.append(dict(rate=rate, journey=journey, training_budget=budget, left=left, right=right,
                               weight=weight, proposed_attempts=row["on_time"][0], baseline_attempts=b_cost,
                               proposed_pct=100 * row["on_time"][1], baseline_pct=100 * b_rate,
                               delta_pp=delta, delta_opened_pp=as_start))
        results[rate] = {"points": by_policy, "proposed_minus_matched_pp": mean(differences),
                         "descriptive_95_pp": paired_cluster_interval(differences),
                         "proposed_minus_matched_opened_pp": mean(optimistic),
                         "matched_attempts": mean(r["baseline_attempts"] for r in ledger if r["rate"] == rate),
                         "matched_pct": mean(r["baseline_pct"] for r in ledger if r["rate"] == rate),
                         "folds": baseline_choices}
    DEST.mkdir(exist_ok=True, parents=True)
    with (DEST / f"{name}_folds.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(ledger[0]))
        writer.writeheader()
        writer.writerows(ledger)
    (DEST / f"{name}_summary.json").write_text(json.dumps(results, indent=2)+"\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    args = parser.parse_args()
    data = read_json(args.file)
    rates = next(iter(data["batches"][0]["journeys"].values())).keys()
    report = summarize(data, rates, args.file.removesuffix(".json"))
    for rate, row in report.items():
        print(rate, {k:v for k,v in row.items() if k != "points"}, row["points"]["on_time"])
