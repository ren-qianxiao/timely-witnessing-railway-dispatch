"""Standalone reproduction of post-hoc 10-topology shared-dependency sensitivity,
overlap-ignoring action frequencies (18,939 nonempty decisions), and paired UK 60 s
boundary-rule comparison (own rule shift vs. baseline margin)."""
from pathlib import Path
import csv
import json
import sys
import itertools
from statistics import mean
from functools import lru_cache
from collections import defaultdict, Counter

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "journal_jcte" / "evidence"
OUT = ROOT / "reproduce_outputs"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import rail_credit_scheduler as cs
from checkpoint_schedule import DEPS, FAULTS
from rail_deadline_policies import paired_cluster_interval


def read_csv(path: Path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(name: str, rows: list):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def run_topology():
    data = json.loads((ROOT / "rail_credit_revision_ablation.json").read_text(encoding="utf-8"))["batches"]
    runs, _ = cs.segments()
    orig_schedule = cs.schedule
    orig_frontier = cs.frontier_by_fault

    summaries = []
    records = []
    for triple in itertools.combinations(range(5), 3):
        order = triple + tuple(i for i in range(5) if i not in triple) + (5,)
        deps = tuple(DEPS[order.index(j)] for j in range(6))
        masks = tuple(sum(1 << j for j, d in enumerate(deps) if not (d & fault)) for fault in FAULTS)

        @lru_cache(maxsize=65536)
        def frontier(state):
            return tuple(max(state[j] for j in range(6) if mask & (1 << j)) for mask in masks)

        def schedule(policy, state):
            if policy == "isolated":
                return orig_schedule(policy, state)
            assert policy == "on_time"
            if not state.visible or not state.cap:
                return ()
            return cs.ranked_plan(state, frontier(state.witness_levels), policy, masks)

        cs.frontier_by_fault = frontier
        cs.schedule = schedule
        label = "".join(str(i + 1) for i in triple)
        cases = []
        for batch in data:
            rows = cs.evaluate(runs, batch["offset"], rates=(2,), policies=("on_time", "isolated"))
            for j, row in rows.items():
                a, b = row[2]["on_time"], row[2]["isolated"]
                if label == "123":
                    assert all(row[2][k] == batch["journeys"][str(j)]["2"][k] for k in row[2])
                assert a["eligible"] == b["eligible"]
                cases.append(dict(
                    shared_triplet=label, offset=batch["offset"], journey=j, eligible=a["eligible"],
                    aware_hits=a["met_closed"], isolated_hits=b["met_closed"],
                    aware_attempts=a["attempts"], isolated_attempts=b["attempts"],
                ))
        aware_pct = 100.0 * mean(x["aware_hits"] / x["eligible"] for x in cases)
        iso_pct = 100.0 * mean(x["isolated_hits"] / x["eligible"] for x in cases)
        summaries.append(dict(
            shared_triplet=label, aware_pct=aware_pct, isolated_pct=iso_pct,
            aware_minus_isolated_pp=aware_pct - iso_pct,
            aware_attempts=mean(x["aware_attempts"] for x in cases),
            isolated_attempts=mean(x["isolated_attempts"] for x in cases),
        ))
        records.extend(cases)

    cs.schedule = orig_schedule
    cs.frontier_by_fault = orig_frontier
    write_csv("topology_summary.csv", summaries)
    write_csv("topology_journeys.csv", records)

    # Journey bootstrap intervals across all 10 placements
    by = defaultdict(lambda: defaultdict(list))
    for r in records:
        by[r["shared_triplet"]][int(r["journey"])].append(100.0 * (int(r["aware_hits"]) - int(r["isolated_hits"])) / int(r["eligible"]))
    stats = []
    for label, jmap in by.items():
        diffs = [mean(jmap[j]) for j in sorted(jmap)]
        lo, hi = paired_cluster_interval(diffs)
        stats.append(dict(triplet=label, contrast_pp=mean(diffs), lower_pp=lo, upper_pp=hi, positive_journeys=sum(v > 0 for v in diffs)))
    write_csv("topology_intervals.csv", stats)

    # Count nonempty action frequencies under the overlap-ignoring ('isolated') planner
    logs = Counter()
    def counted(policy, state):
        action = orig_schedule(policy, state)
        if action:
            logs["".join(str(i + 1) for i in action)] += 1
        return action
    cs.schedule = counted
    for batch in data:
        actual = cs.evaluate(runs, batch["offset"], rates=(2,), policies=("isolated",))
        for j, row in actual.items():
            assert row[2]["isolated"] == batch["journeys"][str(j)]["2"]["isolated"]
    cs.schedule = orig_schedule
    tot = sum(logs.values())
    write_csv("isolated_actions.csv", [dict(witness_set=k, decisions=n, share_of_nonempty=n / tot) for k, n in logs.most_common()])
    print(f"Completed 10-topology sensitivity and action-frequency check (total nonempty={tot}).", flush=True)


def run_uk_boundary():
    def load_uk(fname):
        cases = defaultdict(dict)
        for r in read_csv(EV / fname):
            if r["width"] == "60" and r["rsrp_threshold"] == "-105" and r["policy"] in ("on_time", "guard90"):
                key = f"{r['operator_a']}/{r['operator_b']}"
                cid = (r["case"], r["offset"], r["eligible"])
                cases[key, r["policy"]][cid] = (100.0 * int(r["met_closed"]) / int(r["eligible"]), int(r["attempts"]))
        return cases

    old = load_uk("ofcom_clock_cases.csv")
    new = load_uk("ofcom_revision_clock_cases.csv")
    assert old.keys() == new.keys()
    out = []
    for pair in sorted({x[0] for x in new}):
        avg = lambda d, pol, idx=0: mean(v[idx] for v in d[pair, pol].values())
        w0, w1 = avg(old, "on_time"), avg(new, "on_time")
        g0, g1 = avg(old, "guard90"), avg(new, "guard90")
        out.append(dict(
            pair=pair, cases=len(old[pair, "on_time"]) // 2,
            weighted_old_pct=w0, weighted_new_pct=w1,
            guard_old_pct=g0, guard_new_pct=g1,
            old_margin_pp=w0 - g0, new_margin_pp=w1 - g1,
            weighted_change_pp=w1 - w0, guard_change_pp=g1 - g0,
            margin_change_pp=(w1 - g1) - (w0 - g0),
            weighted_change_attempts=avg(new, "on_time", 1) - avg(old, "on_time", 1),
        ))
    write_csv("uk_boundary.csv", out)
    print("Completed paired UK 60 s boundary-rule decomposition.", flush=True)


if __name__ == "__main__":
    run_topology()
    run_uk_boundary()
