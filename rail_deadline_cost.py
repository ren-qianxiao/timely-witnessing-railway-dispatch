"""Cross-fit a conventional timing mixture at the selective sender's cost."""

import csv
import json
from itertools import combinations
from statistics import mean

from rail_deadline_policies import paired_cluster_interval
from reviewer_tables import DEST, read_json


BASELINES = ("silent", "triggered_blocks", "triggered_guard0", "triggered_guard30",
             "triggered_guard60", "triggered_immediate")
CANDIDATE = "selective_blocks"
DEADLINE = "120"


def best_mixture(points, budget):
    feasible = [(coverage, p, p, 0.0) for p, (cost, coverage) in points.items() if cost <= budget]
    for (left, (x, a)), (right, (y, b)) in combinations(points.items(), 2):
        if y < x:
            left, right, x, y, a, b = right, left, y, x, b, a
        if x < budget < y:
            weight = (budget - x) / (y - x)
            feasible.append(((1 - weight) * a + weight * b, left, right, weight))
    _, left, right, weight = max(feasible)
    return left, right, weight


def main():
    source = read_json("rail_deadline_policy_results.json")
    batches = source["runs"]
    outcomes = {}
    for j in batches[0]:
        outcomes[j] = {"silent": (0.0, 0.0)}
        for p in (*BASELINES[1:], CANDIDATE):
            outcomes[j][p] = (mean(b[j][DEADLINE][p]["attempts"] for b in batches),
                              mean(b[j][DEADLINE][p]["met"] / b[j][DEADLINE][p]["eligible"]
                                   for b in batches))
    results = []
    for j, row in outcomes.items():
        train = [v for k, v in outcomes.items() if k != j]
        points = {p: tuple(mean(v[p][i] for v in train) for i in (0, 1)) for p in BASELINES}
        budget = mean(v[CANDIDATE][0] for v in train)
        a, b, w = best_mixture(points, budget)
        cost, rate = [(1 - w) * row[a][i] + w * row[b][i] for i in (0, 1)]
        results.append({"run_id": j, "training_budget": budget, "policy_a": a, "policy_b": b,
                        "weight_b": w, "candidate_attempts": row[CANDIDATE][0], "baseline_attempts": cost,
                        "candidate_rate": row[CANDIDATE][1], "baseline_rate": rate,
                        "difference_pp": 100 * (row[CANDIDATE][1] - rate)})
    summary = {field: mean(row[field] for row in results) for field in results[0]
               if field not in ("run_id", "policy_a", "policy_b")}
    summary["descriptive_journey_bootstrap_95_pp"] = paired_cluster_interval(
        [row["difference_pp"] for row in results])
    DEST.mkdir(parents=True, exist_ok=True)
    with (DEST / "rail_cost_matched.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    (DEST / "rail_cost_matched_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
