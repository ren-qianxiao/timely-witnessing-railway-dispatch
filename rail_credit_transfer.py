"""Apply fixed development-corridor policies to the other MONROE directions."""

from collections import Counter
from itertools import chain
import argparse
import json
from statistics import mean

from rail_credit_scheduler import CONVENTIONAL, EXTRA_CONVENTIONAL, evaluate
from rail_deadline_cost import best_mixture
from rail_trace_replay import ROOT, segments
from reviewer_tables import export, read_json


HOLDOUT = {
    "bodo_trond": ("65b1ed14ec3c683cfb51d29e30bea6a6", "a860dfbf31f15f6ebeb24d188b54331d"),
    "oslo_stav": ("3701b2b47988db494606a69b9b94b58b", "20a0d119ae849d5678b2e5bd37368a01"),
    "oslo_voss": ("0b55061d1f80da68a741bc69f17dbacf", "4171e88daf2c747e6c2b5a482ee05c02"),
    "stav_oslo": ("8b8264380df9e1575925dbd6143fd51d", "d1f9acdbca0cae6467351bef71321493"),
    "trond_bodo": ("c92254145cc17547da803a958c93ea9b", "361c58ba574811ba3291518959202593"),
    "trond_oslo": ("7749426798fb2bcc4b7745c47fe4f31c", "3a73780cc1c55dc068b63d8aa6777970"),
    "voss_oslo": ("a664f7be4830c45824763f8c3875a37b", "515f2863de47735954d0f699d2bcb2d1"),
}
OFFSETS = (480000, 490000)


def development_mixture(file="rail_credit_revision_confirm.json"):
    data = read_json(file)
    rows = [j["2"] for j in chain.from_iterable(b["journeys"].values() for b in data["batches"])]
    points = {p: (mean(row[p]["attempts"] for row in rows),
                  mean(row[p]["met_closed"] / row[p]["eligible"] for row in rows))
              for p in rows[0] if p in (*CONVENTIONAL, *EXTRA_CONVENTIONAL)}
    return best_mixture({"silent": (0, 0), **points}, mean(row["on_time"]["attempts"] for row in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routes", nargs="+", choices=tuple(HOLDOUT), default=tuple(HOLDOUT))
    parser.add_argument("--development", default="rail_credit_revision_confirm.json")
    parser.add_argument("--stem", default="rail_credit_revision_transfer")
    args = parser.parse_args()
    left, right, weight = development_mixture(args.development)
    # A near-cost fixed guard gives a second comparison without refitting on these directions.
    policies = tuple(dict.fromkeys(p for p in ("on_time", left, right, "guard90") if p != "silent"))
    ledger, summaries = [], []
    for route in args.routes:
        fingerprints = dict(zip(("netcom", "telenor"), HOLDOUT[route], strict=True))
        decisions = {}
        runs, flow = segments(decisions, route=route, fingerprints=fingerprints)
        current = []
        for seed in OFFSETS:
            data = evaluate(runs, seed, rates=(2,), policies=policies)
            for key, fields in data.items():
                row = fields[2]
                proposed = row["on_time"]
                n = proposed["eligible"]
                if n == 0:
                    continue
                a = row.get(left, {"met_closed": 0, "attempts": 0})
                b = row.get(right, {"met_closed": 0, "attempts": 0})
                current.append(dict(route=route, seed_offset=seed, run_id=key, eligible=n,
                                    proposed_met=proposed["met_closed"], proposed_attempts=proposed["attempts"],
                                    matched_met=(1-weight)*a["met_closed"]+weight*b["met_closed"],
                                    matched_attempts=(1-weight)*a["attempts"]+weight*b["attempts"],
                                    guard90_met=row["guard90"]["met_closed"], guard90_attempts=row["guard90"]["attempts"]))
        result = dict(route=route, **flow, selection=dict(Counter(decisions.values())),
                      eligible_journeys=len({r["run_id"] for r in current}),
                      eligible=sum(r["eligible"] for r in current if r["seed_offset"]==OFFSETS[0]))
        for name in ("proposed", "matched", "guard90"):
            result[f"{name}_pct"] = 100*mean(r[f"{name}_met"]/r["eligible"] for r in current) if current else None
            result[f"{name}_attempts"] = mean(r[f"{name}_attempts"] for r in current) if current else None
        print(result, flush=True)
        ledger.extend(current)
        summaries.append(result)
    suffix = "" if list(args.routes) == list(HOLDOUT) else "_" + "_".join(args.routes)
    export(f"{args.stem}{suffix}_journeys.csv", ledger)
    columns = ("route", "exact_matches", "included_runs", "segments", "included_blocks", "eligible_journeys", "eligible",
               "proposed_pct", "matched_pct", "guard90_pct", "proposed_attempts", "matched_attempts", "guard90_attempts")
    export(f"{args.stem}{suffix}_directions.csv", [{k:r[k] for k in columns} for r in summaries])
    (ROOT / f"{args.stem}{suffix}_results.json").write_text(json.dumps(
        {"development_mixture": [left,right,weight], "seed_offsets": OFFSETS,
         "fingerprints": {r:HOLDOUT[r] for r in args.routes}, "directions": summaries}, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
