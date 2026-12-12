"""Selected tabular, figure, and link consistency checks against manuscript Tables 1-5 and Figures 1, 2, S1.
Note: This script verifies reproduced CSV tables, archived MILP/fixed/adaptive outputs, figure files, and internal
documentation links. Run unittest and checkpoint_demo.py separately for unit and SM2/SM3 integration tests."""
import csv
import re
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "journal_jcte" / "evidence"
OUT = ROOT / "reproduce_outputs"
FIGS = ROOT / "figures"


def rcsv(p: Path):
    with p.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


# 1. Table 1 (Upper): norway_summary.csv and unified_norway_ci.csv exact internal consistency + values
ci = {(r["group"], r["name"]): r for r in rcsv(OUT / "unified_norway_ci.csv")}
ns = {r["model"]: r for r in rcsv(OUT / "norway_summary.csv")}
for m in ["conventional", "uniform", "on_time_full", "add_uniform", "add_both"]:
    assert abs(float(ns[m]["lower_pp"]) - float(ci[("table1_8stream", m)]["lower_pp"])) < 1e-9, f"CI mismatch for {m}"
    assert abs(float(ns[m]["upper_pp"]) - float(ci[("table1_8stream", m)]["upper_pp"])) < 1e-9, f"CI mismatch for {m}"
assert abs(float(ns["on_time"]["coverage_pct"]) - 26.9246) < 1e-3
assert abs(float(ns["conventional"]["coverage_pct"]) - 25.4084) < 1e-3
assert abs(float(ns["uniform"]["coverage_pct"]) - 27.1782) < 1e-3
assert abs(float(ns["on_time_full"]["coverage_pct"]) - 27.8372) < 1e-3
assert abs(float(ci[("budget_regime", "r=1.0")]["lower_pp"]) - 0.9721) < 1e-3
assert abs(float(ci[("budget_regime", "r=1.0")]["upper_pp"]) - 2.0416) < 1e-3
assert abs(float(ci[("table1_8stream", "conventional")]["lower_pp"]) + 2.0416) < 1e-3
assert abs(float(ci[("table1_active", "active_uniform")]["mean_pp"]) - 0.0786) < 1e-3
assert abs(float(ci[("table1_active", "active_on_time_full")]["mean_pp"]) + 0.0923) < 1e-3

# 2. Table 1 (Lower): 4-stream ablation unrounded precision (including +0.37 for equal weight pending)
ab = {r["policy"]: r for r in rcsv(EV / "revision_objective_comparison.csv") if float(r["refill"]) == 1.0}
assert abs(float(ab["uniform"]["coverage_pct"]) - float(ab["on_time"]["coverage_pct"]) - 0.374333) < 1e-3
assert abs(float(ab["isolated"]["coverage_pct"]) - 4.2380) < 1e-3

# 3. Table 2: archived fixed-schedule, adaptive hybrid, and offline hindsight summary tables
fx = rcsv(EV / "fixed_schedule_summary.csv")
assert abs(float(fx[2]["delta_pp"]) + 0.0454) < 1e-2  # -0.05 pp at r=1.0
ad = rcsv(EV / "adaptive_schedule_summary.csv")
assert abs(float(ad[0]["coverage_pct"]) - 27.22) < 0.01
assert abs(float(ad[1]["coverage_pct"]) - 26.84) < 0.01
off = rcsv(EV / "revision_oracle_timing.csv")
dest_gains = [float(r["destination_gain_pp"]) for r in off]
assert abs(min(dest_gains) - 9.42) < 0.01 and abs(max(dest_gains) - 9.94) < 0.01

# 4. Supplementary Fig. S1 positive-slack zero-guard check
fs1 = {r["policy"]: (float(r["attempts"]), float(r["coverage_pct"])) for r in rcsv(OUT / "figure2_positive_slack.csv")}
assert fs1["triggered_guard0"] == (0.0, 0.0) and fs1["selective_guard0"] == (0.0, 0.0)
assert abs(fs1["triggered_blocks"][1] - fs1["selective_blocks"][1] - 4.7148) < 1e-3
assert abs(fs1["mixture"][0] - 252.0145) < 1e-3 and abs(fs1["mixture"][1] - 28.2681) < 1e-3

# 5. 10-topology sensitivity & action frequencies
ts = {r["shared_triplet"]: float(r["aware_minus_isolated_pp"]) for r in rcsv(OUT / "topology_summary.csv")}
assert len(ts) == 10
assert abs(ts["123"] - 22.7647) < 1e-3 and abs(ts["124"] - 28.1006) < 1e-3 and abs(ts["235"] - 0.0033) < 1e-3
ia = {r["witness_set"]: int(r["decisions"]) for r in rcsv(OUT / "isolated_actions.csv")}
assert sum(ia.values()) == 18939 and ia["12"] == 9189

# 6. Table 3: 99-case pooled & 7-direction unweighted means
t3 = rcsv(EV / "rail_credit_revision_transfer_directions.csv")
tot = sum(int(r["included_runs"]) for r in t3)
assert tot == 99
p99 = sum(int(r["included_runs"]) * (float(r["proposed_pct"]) - float(r["matched_pct"])) for r in t3) / tot
e7 = mean(float(r["proposed_pct"]) - float(r["matched_pct"]) for r in t3)
assert abs(p99 - 0.1063) < 1e-3 and abs(e7 + 0.7421) < 1e-3

# 7. Tables 4 & 5: Ofcom 30 s / 60 s and UK 60 s boundary own rule shift
uk_rows = rcsv(OUT / "uk_summary.csv")
assert len(uk_rows) == 12
r60_cases = [int(r["cases"]) for r in uk_rows if r["width"] == "60"]
assert r60_cases == [37, 39, 40, 39, 38, 42]
ukb = rcsv(OUT / "uk_boundary.csv")
own_gains = [float(r["weighted_change_pp"]) for r in ukb]
own_atts = [float(r["weighted_change_attempts"]) for r in ukb]
assert abs(min(own_gains) - 4.9547) < 1e-3 and abs(max(own_gains) - 7.2064) < 1e-3
assert abs(min(own_atts) - 1.7875) < 1e-3 and abs(max(own_atts) - 2.4737) < 1e-3

# 8. Check all 3 publication figures exist and are non-empty
for stem in ["Fig1_mechanism", "Fig2_budget_regimes", "FigS1_deadline_tradeoff"]:
    for ext in [".png", ".svg", ".tiff"]:
        p = FIGS / f"{stem}{ext}"
        assert p.exists() and p.stat().st_size > 10_000, f"Missing figure: {p}"

# 9. Verify zero broken local links in supplementary_results.md
supp = EV / "supplementary_results.md"
for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", supp.read_text(encoding="utf-8")):
    tgt = m.group(1)
    if not tgt.startswith("http"):
        assert (supp.parent / tgt).resolve().exists(), f"Broken link in supplementary_results.md: {tgt}"

print("Selected tabular, figure, and link consistency checks passed (see REPRODUCTION_MANIFEST.md for full scope including unit tests and SM2/SM3 checks).")
