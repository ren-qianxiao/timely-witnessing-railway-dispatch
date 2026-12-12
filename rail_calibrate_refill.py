"""Fit an elapsed refill period to attempt counts, excluding coverage from selection."""

import json
from statistics import mean

from rail_credit_scheduler import evaluate
from rail_trace_replay import ROOT, segments


OFFSETS = (550000, 560000)
PERIODS = (60, 70, 80, 90, 100, 110, 120, 140, 160, 180, 210)


def main():
    runs, flow = segments()
    budgets = []
    for period in (None, *PERIODS):
        results = [evaluate(runs, offset, rates=(2,), policies=("on_time",), refill_seconds=period)
                   for offset in OFFSETS]
        costs = [row[2]["on_time"]["attempts"] for batch in results for row in batch.values()]
        budgets.append({"refill_seconds": period, "attempts_per_journey": mean(costs)})
        print(period, mean(costs), flush=True)
    target, *candidates = budgets
    winner = min(candidates, key=lambda row: (abs(row["attempts_per_journey"] - target["attempts_per_journey"]),
                                             row["refill_seconds"]))
    out = dict(flow=flow, seed_offsets=OFFSETS, selected=winner["refill_seconds"], points=budgets)
    (ROOT / "rail_credit_clock_calibration.json").write_text(json.dumps(out, indent=2)+"\n", encoding="utf-8")
    print("Selected period", winner["refill_seconds"], flush=True)


if __name__ == "__main__":
    main()
