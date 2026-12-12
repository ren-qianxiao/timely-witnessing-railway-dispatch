"""Independent post hoc audit. Run from EI-CA2 with Python 3.11 or newer."""
import csv
import json
from pathlib import Path
from statistics import mean
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import rail_credit_scheduler as scheduler
import ofcom_credit_transfer as transfer

def audit():
    runs, _ = scheduler.segments()
    raw = json.loads((ROOT / "rail_credit_confirm.json").read_text())["batches"]
    policies = ("on_time", "age3", "guard90")
    for rate in (2, 3, 4):
        rows = []
        for batch in raw:
            data = scheduler.evaluate(runs, batch["offset"], rates=(rate,), policies=policies)
            for journey, outcomes in data.items():
                prior = batch["journeys"][str(journey)][str(rate)]
                assert outcomes[rate]["age3"] == prior["age3"]
                for policy in policies:
                    before, after = prior[policy], outcomes[rate][policy]
                    assert before["eligible"] == after["eligible"]
                    rows.append((policy, before, after))
        for name in policies:
            pairs = [(a, b) for p, a, b in rows if p == name]
            yield ["MONROE", rate/2, "Oslo-Trondheim", name, *[
                v for group in zip(*pairs) for v in (
                    mean(x["attempts"] for x in group),
                    100*mean(x["met_closed"]/x["eligible"] for x in group))]]
    with (HERE / "evidence/ofcom_paired_coverage.csv").open(newline="") as source:
        coverage = list(csv.DictReader(source))
    prior = json.loads((ROOT / "ofcom_clock_results.json").read_text())["scenarios"]
    with patch.object(transfer, "POLICIES", ("on_time", "guard90")):
        _, results = transfer.score(coverage, (30, 60), (-105,), refill_seconds=60)
    for row in results:
        old, = [r for r in prior if all(r[k] == row[k] for k in
                ("width", "operator_a", "operator_b", "rsrp_threshold"))]
        assert old["eligible_receipts"] == row["eligible_receipts"]
        for name in ("on_time", "guard90"):
            yield ["Ofcom", row["width"], row["operator_a"] + "/" + row["operator_b"], name,
                   *[r[name + field] for r in (old, row) for field in ("_attempts", "_due_pct")]]


if __name__ == "__main__":
    results = list(audit())
    with (HERE / "review_deadline_boundary.csv").open("w", newline="", encoding="utf-8") as dest:
        writer = csv.writer(dest)
        writer.writerow(["archive", "refill_or_bin_seconds", "case", "policy", "original_attempts",
                         "original_pct", "positive_slack_attempts", "positive_slack_pct"])
        writer.writerows(results)
