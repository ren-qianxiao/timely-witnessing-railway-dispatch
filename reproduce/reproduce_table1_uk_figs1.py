"""Standalone reproduction of Table 1 (8-stream variants & active controls),
Tables 4-5 (Ofcom 30 s and 60 s replays), unified integer-sorted bootstrap CIs,
and Supplementary Fig. S1 (unified positive-slack deadline trade-off)."""
from pathlib import Path
import sys
import csv
import json
import functools
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "reproduce_outputs"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import rail_credit_scheduler as cs
import rail_deadline_policies as dp
import ofcom_credit_transfer as oc
from rail_deadline_cost import best_mixture, BASELINES


def write_csv(name: str, rows: list):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def run_norway(runs):
    raw = json.loads((ROOT / "rail_credit_revision_confirm.json").read_text(encoding="utf-8"))["batches"]
    new = [cs.evaluate(runs, b["offset"], rates=(2,), policies=("on_time", "uniform", "on_time_full")) for b in raw]
    vals = {}
    for j in sorted(runs, key=int):
        sample = []
        for b, r in zip(raw, new):
            rec = b["journeys"][str(j)]["2"]
            assert rec["on_time"] == r[j][2]["on_time"]
            sample.append({**rec, **r[j][2]})
        vals[j] = {
            k: (mean(a[k]["attempts"] for a in sample), mean(a[k]["met_closed"] / a[k]["eligible"] for a in sample))
            for k in sample[0]
        }
        vals[j]["silent"] = (0.0, 0.0)

    conventional = [k for k in (*cs.CONVENTIONAL, *cs.EXTRA_CONVENTIONAL, "silent") if k in vals[next(iter(vals))]]
    tests = {
        "conventional": conventional,
        "add_uniform": conventional + ["uniform"],
        "add_both": conventional + ["uniform", "on_time_full"],
    }
    out = []
    for j, row in vals.items():
        others = [v for i, v in vals.items() if i != j]
        budget = mean(v["on_time"][0] for v in others)
        for model in ["on_time", "uniform", "on_time_full", "guard105", *tests]:
            a, b, w = model, model, 0.0
            if model in tests:
                points = {k: tuple(mean(v[k][i] for v in others) for i in (0, 1)) for k in tests[model]}
                a, b, w = best_mixture(points, budget)
            cost, val = [(1.0 - w) * row[a][i] + w * row[b][i] for i in (0, 1)]
            out.append(dict(
                journey=j, model=model, left=a, right=b, right_weight=w,
                training_budget=budget, attempts=cost, coverage_pct=100.0 * val,
                minus_weighted_attempts=cost - row["on_time"][0],
                minus_weighted_pp=100.0 * (val - row["on_time"][1]),
            ))
    write_csv("norway_journeys.csv", out)

    summary = []
    for model in dict.fromkeys(t["model"] for t in out):
        group = sorted([t for t in out if t["model"] == model], key=lambda x: int(x["journey"]))
        diff = [t["minus_weighted_pp"] for t in group]
        lo, hi = dp.paired_cluster_interval(diff) if model != "on_time" else (0.0, 0.0)
        summary.append(dict(
            model=model,
            attempts=mean(t["attempts"] for t in group),
            coverage_pct=mean(t["coverage_pct"] for t in group),
            minus_weighted_attempts=mean(t["minus_weighted_attempts"] for t in group),
            minus_weighted_pp=mean(diff),
            lower_pp=lo, upper_pp=hi,
            wins=sum(v > 1e-9 for v in diff),
        ))
    write_csv("norway_summary.csv", summary)

    # Active-only sensitivity mixtures without silence (105 s guard + uniform / on_time_full)
    data = {(r["model"], int(r["journey"])): r for r in out}
    run_ids = sorted({int(r["journey"]) for r in out})
    active_out = []
    for q in ["uniform", "on_time_full"]:
        for j in run_ids:
            train = lambda k: mean(float(data[k, i]["attempts"]) for i in run_ids if i != j)
            w = (train("on_time") - train("guard105")) / (train(q) - train("guard105"))
            assert 0.0 <= w <= 1.0
            delta = lambda fld: (1.0 - w) * float(data["guard105", j][fld]) + w * float(data[q, j][fld]) - float(data["on_time", j][fld])
            active_out.append(dict(
                journey=j, variant=q, variant_weight=w,
                minus_weighted_pp=delta("coverage_pct"),
                minus_weighted_attempts=delta("attempts"),
            ))
    write_csv("active_control.csv", active_out)

    # Canonical integer-sorted unified bootstrap CI table shared across Fig. 2 and Table 1
    ci_rows = []
    folds = {"2": [], "3": [], "4": []}
    with (ROOT / "journal_jcte" / "evidence" / "rail_credit_revision_confirm_folds.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            folds[r["rate"]].append(r)
    for rk, rlbl in [("2", "1.0"), ("3", "1.5"), ("4", "2.0")]:
        ordered = sorted(folds[rk], key=lambda x: int(x["journey"]))
        deltas = [float(x["delta_pp"]) for x in ordered]
        att_d = [float(x["proposed_attempts"]) - float(x["baseline_attempts"]) for x in ordered]
        lo, hi = dp.paired_cluster_interval(deltas)
        ci_rows.append(dict(group="budget_regime", name=f"r={rlbl}", mean_pp=mean(deltas), lower_pp=lo, upper_pp=hi, mean_att_diff=mean(att_d), wins=sum(d > 1e-9 for d in deltas)))
    for s in summary:
        if s["model"] in {"on_time", "conventional", "uniform", "on_time_full", "add_uniform", "add_both"}:
            ci_rows.append(dict(group="table1_8stream", name=s["model"], mean_pp=s["minus_weighted_pp"], lower_pp=s["lower_pp"], upper_pp=s["upper_pp"], mean_att_diff=s["minus_weighted_attempts"], wins=s["wins"]))
    for q in ["uniform", "on_time_full"]:
        ordered = sorted([r for r in active_out if r["variant"] == q], key=lambda x: int(x["journey"]))
        diffs = [float(r["minus_weighted_pp"]) for r in ordered]
        att_d = [float(r["minus_weighted_attempts"]) for r in ordered]
        lo, hi = dp.paired_cluster_interval(diffs)
        ci_rows.append(dict(group="table1_active", name=f"active_{q}", mean_pp=mean(diffs), lower_pp=lo, upper_pp=hi, mean_att_diff=mean(att_d), wins=sum(d > 1e-9 for d in diffs)))
    write_csv("unified_norway_ci.csv", ci_rows)
    print("Completed Norway Table 1, active controls, and unified bootstrap CIs.", flush=True)


def run_figs1(runs):
    dp.DEADLINES = (120,)
    dp.deadline_targets = functools.partial(dp.deadline_targets, include_zero_slack=False)
    batches = [dp.evaluate(runs, i * 10000, 0.5, False) for i in range(8)]
    items = {}
    for j in sorted(runs, key=int):
        sample = [b[j]["120"] for b in batches]
        items[j] = {
            p: (mean(r[p]["attempts"] for r in sample), mean(r[p]["met"] / r[p]["eligible"] for r in sample))
            for p in sample[0]
        }
        items[j]["silent"] = (0.0, 0.0)
    for j, row in items.items():
        train = [v for k, v in items.items() if k != j]
        points = {p: tuple(mean(v[p][i] for v in train) for i in (0, 1)) for p in BASELINES}
        a, b, w = best_mixture(points, mean(v["selective_blocks"][0] for v in train))
        row["mixture"] = tuple((1.0 - w) * row[a][i] + w * row[b][i] for i in (0, 1))
    write_csv("figure2_positive_slack.csv", [
        dict(policy=p, attempts=mean(r[p][0] for r in items.values()), coverage_pct=100.0 * mean(r[p][1] for r in items.values()))
        for p in next(iter(items.values()))
    ])
    print("Completed Supplementary Fig. S1 positive-slack replay.", flush=True)


def run_uk():
    oc.POLICIES = ("on_time", "guard90", "guard105", "uniform", "on_time_full", "guard60", "guard120")
    with (ROOT / "journal_jcte" / "evidence" / "ofcom_paired_coverage.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    cases, report = oc.score(rows, (30, 60), (-105,), refill_seconds=60)
    for row in report:
        assert row["guard90_due_pct"] == row["guard105_due_pct"]
        row["weighted_minus_uniform_pp"] = row["on_time_due_pct"] - row["uniform_due_pct"]
        row["weighted_minus_guard60_pp"] = row["on_time_due_pct"] - row["guard60_due_pct"]
    write_csv("uk_cases.csv", cases)
    write_csv("uk_summary.csv", report)
    print("Completed Ofcom 30 s and 60 s replays (Tables 4 and 5).", flush=True)


if __name__ == "__main__":
    runs, _ = cs.segments()
    targets = set(sys.argv[1:])
    if not targets or "norway" in targets:
        run_norway(runs)
    if not targets or "figs1" in targets:
        run_figs1(runs)
    if not targets or "uk" in targets:
        run_uk()
