"""Fit cost-constrained mixtures on training traces and evaluate frozen policies."""
from itertools import combinations
import json
from pathlib import Path
from statistics import mean

from checkpoint_schedule import PROFILES, REPLICATES, interval, replay, traces


def measure(profile, offset):
    rows = []
    for seed in range(REPLICATES):
        history = traces(profile, 601108 + offset + seed, 112)
        row = {"silent": (0, 0.0)}
        for policy in ("myopic", "periodic_myopic", "triggered_myopic", "selective", "adaptive"):
            for capacity in ((3,) if policy in ("selective", "adaptive") else (1, 2, 3)):
                run = replay(policy, history, capacity, age=3)
                row[f"{policy}_{capacity}"] = (run["attempts"], run["covered_due"] / run["due_records"])
        rows.append(row)
    return rows


def fit(rows, candidate):
    means = {name: tuple(map(mean, zip(*(row[name] for row in rows)))) for name in rows[0]}
    budget = means[candidate][0]
    baselines = [key for key in means if key not in ("selective_3", "adaptive_3")]
    plans = [(name, name, 1.0) for name in baselines if means[name][0] <= budget]
    for left, right in combinations(baselines, 2):
        low, high = sorted((left, right), key=lambda key: means[key][0])
        a, b = means[low][0], means[high][0]
        if a < budget < b:
            plans.append((low, high, (b - budget) / (b - a)))
    return max(plans, key=lambda p: p[2] * means[p[0]][1] + (1 - p[2]) * means[p[1]][1])


def evaluate(rows, candidate, plan):
    left, right, w = plan
    pairs = []
    for row in rows:
        base = [w * a + (1 - w) * b for a, b in zip(row[left], row[right], strict=True)]
        pairs.append({"candidate": row[candidate], "baseline": base})
    deltas = [interval([p["candidate"][i] - p["baseline"][i] for p in pairs]) for i in (0, 1)]
    return {"mixture": plan, "attempt_delta": deltas[0], "on_time_delta": deltas[1], "paired": pairs}


def main():
    results = []
    for profile in PROFILES:
        train = measure(profile, 0)
        plans = {key: fit(train, key) for key in ("selective_3", "adaptive_3")}
        holdout = measure(profile, 105000)
        results.append({"profile": profile.name, "comparisons": {
            key: evaluate(holdout, key, plan) for key, plan in plans.items()}})
    output = {"train_offset": 0, "holdout_offset": 105000, "runs": REPLICATES, "results": results}
    path = Path(__file__).with_name("checkpoint_cost_match.json")
    path.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
