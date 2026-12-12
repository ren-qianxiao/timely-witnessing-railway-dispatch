"""Replay archived MONROE radio coverage with causal probes and simulated witnesses."""
import csv
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import random
from statistics import mean

from checkpoint_schedule import PROB, Slot, replay


ROOT = Path(__file__).resolve().parent
FILES = {"netcom": "e3b4762f3b5ebee6700e9214daf5be39", "telenor": "dd2181c92f6b5775711817645f19d129"}


def read(operator, route="oslo_trond", fingerprints=FILES):
    path = ROOT / "monroe_input" / f"cov_all_{operator}_{route}.csv"
    if hashlib.md5(path.read_bytes()).hexdigest() != fingerprints[operator]:
        raise ValueError(f"Unexpected file fingerprint for {operator}")
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        delimiter = "\t" if "\t" in handle.readline() else ","
        handle.seek(0)
        for row in csv.DictReader(handle, delimiter=delimiter):
            key = tuple(row[k] for k in ("run_id", "ccu_desig", "grid_id", "start", "end"))
            if key in result or int(row["total"]) <= 0:
                raise ValueError("Unexpected duplicate key or missing denominator")
            result[key] = (int(row["3G"]) + int(row["4G"])) / int(row["total"])
    return result


def segments(decisions=None, *, route="oslo_trond", fingerprints=FILES):
    """Select paired intervals, optionally recording the fate of each source key."""
    a, b = (read(k, route, fingerprints) for k in FILES)
    matched = sorted(a.keys() & b.keys())
    if decisions is not None:
        decisions.update(dict.fromkeys(a.keys() - b.keys(), "netcom_only"))
        decisions.update(dict.fromkeys(b.keys() - a.keys(), "telenor_only"))
    groups = defaultdict(list)
    for key in matched:
        groups[key[:2]].append((datetime.fromisoformat(key[3]), datetime.fromisoformat(key[4]),
                                 key[2], a[key], b[key], key))
    data = {}
    for (run, train), rows in groups.items():
        pieces, current, previous = [], [], None
        for start, end, _, first, second, key in sorted(rows):
            if start >= end or (previous is not None and start < previous):
                if decisions is not None:
                    decisions[key] = "nonpositive_duration" if start >= end else "overlap"
                continue
            if previous is not None and (start - previous).total_seconds() > 120:
                pieces.append(current)
                current = []
            current.append(((start, end, first, second), key))
            previous = end
        pieces.append(current)
        if decisions is not None:
            for piece in pieces:
                decisions.update((key, "included" if len(piece) >= 6 else "short_segment")
                                 for _, key in piece)
        if any(len(p) >= 6 for p in pieces):
            if int(run) in data:
                raise ValueError(f"Run {run} occurs on multiple trains")
            data[int(run)] = [[interval for interval, _ in piece]
                              for piece in pieces if len(piece) >= 6]
    return data, {"raw_rows": [len(a), len(b)], "exact_matches": len(matched),
                  "included_runs": len(data), "segments": sum(map(len, data.values())),
                  "included_blocks": sum(len(p) for pieces in data.values() for p in pieces)}


def contact_slots(piece, threshold, swap, rng, *, carrier_correlation=0.0, common_rng=None):
    if not 0 <= carrier_correlation <= 1 or (carrier_correlation and common_rng is None):
        raise ValueError("Carrier dependence needs a probability and a separate random stream")
    slots, previous = [], 0
    for index, (_, _, first, second) in enumerate(piece):
        group_a, group_b = (second, first) if swap else (first, second)
        current = (7 if group_a >= threshold else 0) | (24 if group_b >= threshold else 0)
        possible = sum(1 << j for j in range(5) if rng.random() < PROB[j] / 10)
        if carrier_correlation:
            for group in ((0, 1, 2), (3, 4)):
                use_common = common_rng.random() < carrier_correlation
                shared_draw = common_rng.random()
                if use_common:
                    mask = sum(1 << j for j in group)
                    common = sum(1 << j for j in group if shared_draw < PROB[j] / 10)
                    possible = (possible & ~mask) | common
        slots.append(Slot(index + 1, previous, current & previous & possible))
        previous = current
    return tuple(slots)


def scenario(runs, threshold, swap):
    measures = []
    for run, pieces in sorted(runs.items()):
        totals = defaultdict(Counter)
        rng = random.Random(810000 + run)
        for piece in pieces:
            slots = contact_slots(piece, threshold, swap, rng)
            for policy in ("selective", "adaptive", "triggered_myopic", "periodic_myopic"):
                totals[policy].update(replay(policy, slots, budget=3, age=3))
        measures.append({"run": run, "policies": {
            name: {k: counts[k] for k in ("attempts", "covered_due", "due_records")}
            for name, counts in totals.items()}})
    summary = {}
    for name in ("selective", "adaptive", "periodic_myopic"):
        savings, changes = [], []
        for row in measures:
            policy, base = (row["policies"][key] for key in (name, "triggered_myopic"))
            savings.append(1 - policy["attempts"] / base["attempts"])
            changes.append((policy["covered_due"] - base["covered_due"]) / base["due_records"])
        summary[name] = {"mean_attempt_reduction": mean(savings), "mean_on_time_delta": mean(changes),
                         "runs_with_positive_due_delta": sum(delta > 0 for delta in changes)}
    return {"threshold": threshold, "swap": swap, "summary": summary, "runs": measures}


def main():
    runs, flow = segments()
    out = {"doi": "10.5281/zenodo.47707", "published_md5": FILES, "flow": flow,
           "scenarios": [scenario(runs, threshold, swap)
                         for threshold in (.25, .5, .75) for swap in (False, True)]}
    (ROOT / "rail_trace_results.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(flow)
    for row in out["scenarios"]:
        print(row["threshold"], row["swap"], row["summary"]["selective"])


if __name__ == "__main__":
    main()
