"""Export sample and outcome ledgers tied to the published archive and replay outputs."""

from collections import Counter, defaultdict
import csv
import json

from rail_trace_replay import ROOT, read, segments


DEST = ROOT / "journal_jcte" / "evidence"


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def export(name, rows):
    with (DEST / name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def rail_ledgers():
    decisions = {}
    runs, flow = segments(decisions)
    readings = {key: read(key) for key in ("netcom", "telenor")}
    assert decisions.keys() == readings["netcom"].keys() | readings["telenor"].keys()
    tally = defaultdict(Counter)
    sources = []
    for key, decision in sorted(decisions.items(), key=lambda item: (int(item[0][0]), item[0][3])):
        run, train, grid, start, end = key
        sources.append(dict(run_id=run, ccu_desig=train, grid_id=grid, start=start, end=end,
                            netcom_3g4g=readings["netcom"].get(key, ""),
                            telenor_3g4g=readings["telenor"].get(key, ""), decision=decision))
        tally[int(run)][decision] += 1
    export("rail_sample_selection.csv", sources)
    primary = next(s for s in read_json("rail_trace_results.json")["scenarios"]
                   if s["threshold"] == .5 and not s["swap"])
    by_run = {r["run"]: r["policies"] for r in primary["runs"]}
    clock = read_json("rail_clock_results.json")["batches"][0]
    status = sorted(set(decisions.values()))
    outcomes = []
    for row in clock["runs"]:
        run = row["run"]
        assert sum(map(len, runs[run])) == tally[run]["included"]
        outcomes.append({"run_id": run, "segments": len(runs[run]),
                         **{k: tally[run][k] for k in status},
                         **{f"block_{p}_{k}": v for p, values in by_run[run].items() for k, v in values.items()},
                         **{f"clock_{p}_{k}": v for p, values in row.items() if p != "run"
                            for k, v in values.items()}})
    export("rail_journey_table.csv", outcomes)
    assert sum(r["included"] for r in outcomes) == flow["included_blocks"]
    print("Source keys", Counter(decisions.values()), "flow", flow)


def synthetic_ledgers():
    rows = []
    for fname in ("selective_results.json", "selective_confirm.json", "selective_adaptive_confirm.json"):
        batch = read_json(fname)
        for case in batch["results"]:
            for i, policies in enumerate(case["replicates"]):
                for policy, stats in policies.items():
                    rows.append(dict(batch=fname, seed=601108 + batch["seed_offset"] + i,
                                     profile=case["profile"]["name"], slots=batch["slots"],
                                     age=case["age"], capacity=case["budget"], policy=policy, **stats))
    export("synthetic_sample_table.csv", rows)
    print("Synthetic policy rows", len(rows))


if __name__ == "__main__":
    DEST.mkdir(parents=True, exist_ok=True)
    rail_ledgers()
    synthetic_ledgers()
