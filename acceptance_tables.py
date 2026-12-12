"""Rebuild the supplemental tables used for the timed manuscript audit."""

import argparse
from statistics import mean

from rail_deadline_policies import paired_cluster_interval
from reviewer_tables import export, read_json


def objective_comparison(file="rail_credit_objective_factorial.json"):
    batches = [row["journeys"] for row in read_json(file)["batches"]]
    rows = []
    for rate in next(iter(batches[0].values())):
        policies = next(iter(batches[0].values()))[rate]
        for policy in policies:
            deltas, attempts, coverage, costs = [], [], [], []
            total_eligible = 0
            for key in batches[0]:
                a = [b[key][rate]["on_time"] for b in batches]
                b = [b[key][rate][policy] for b in batches]
                n = a[0]["eligible"]
                assert all(x["eligible"] == y["eligible"] == n for x, y in zip(a, b, strict=True))
                total_eligible += n
                deltas.append(100 * mean((x["met_closed"] - y["met_closed"]) / n for x,y in zip(a,b,strict=True)))
                coverage.append(100 * mean(y["met_closed"] / n for y in b))
                attempts.append(mean(y["attempts"] for y in b))
                costs.append(mean(x["attempts"] - y["attempts"] for x,y in zip(a,b,strict=True)))
            lo, hi = paired_cluster_interval(deltas)
            rows.append(dict(refill=int(rate)/2, policy=policy, eligible_receipts=total_eligible,
                             journeys=len(batches[0]), simulated_streams=len(batches),
                             attempts_per_journey=mean(attempts), coverage_pct=mean(coverage),
                             reference_minus_policy_pp=mean(deltas), descriptive_lower_pp=lo,
                             descriptive_upper_pp=hi, reference_minus_attempts=mean(costs)))
    return rows


def calibrated_comparison(prefix="rail_credit_"):
    rows = []
    for name in ("calibrated_interval", "calibrated_clock", "calibrated_burst_interval", "calibrated_burst_clock"):
        x = read_json(f"journal_jcte/evidence/{prefix}{name}_summary.json")["2"]
        costs, coverage, _ = x["points"]["on_time"]
        lo, hi = x["descriptive_95_pp"]
        raw = read_json(f"{prefix}{name}.json")
        n = sum(row["2"]["on_time"]["eligible"] for row in raw["batches"][0]["journeys"].values())
        rows.append(dict(scenario=name, simulated_streams=len(raw["batches"]), eligible_receipts=n,
                         proposed_attempts=costs, conventional_attempts=x["matched_attempts"],
                         proposed_pct=100*coverage, conventional_pct=x["matched_pct"],
                         difference_pp=x["proposed_minus_matched_pp"], descriptive_lower_pp=lo, descriptive_upper_pp=hi))
    return rows


def timing_attribution(file="rail_oracle_timing_attribution_results.json"):
    rows = []
    for batch in read_json(file)["batches"]:
        means = batch["means"]
        rows.append(dict(offset=batch["offset"], eligible_receipts=sum(r["eligible"] for r in batch["runs"]),
                         fixed_exact_segments=sum(r["fixed_exact"] for r in batch["runs"]),
                         free_exact_segments=sum(r["free_exact"] for r in batch["runs"]),
                         segments=sum(r["segments"] for r in batch["runs"]), **means,
                         destination_gain_pp=means["fixed_lo"]-means["causal"],
                         timing_gain_lower_pp=means["free_lo"]-means["fixed_hi"],
                         timing_gain_upper_pp=means["free_hi"]-means["fixed_lo"]))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", action="store_true")
    args = parser.parse_args()
    if args.revision:
        export("revision_objective_comparison.csv", objective_comparison("rail_credit_revision_ablation.json"))
        export("revision_budget_workload.csv", calibrated_comparison("rail_credit_revision_"))
        export("revision_oracle_timing.csv", timing_attribution("rail_oracle_timing_attribution_revision_results.json"))
    else:
        export("acceptance_objective_comparison.csv", objective_comparison())
        export("acceptance_budget_workload.csv", calibrated_comparison())
        export("acceptance_oracle_timing.csv", timing_attribution())
