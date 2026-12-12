"""Build the journal's TeX results from the three held-out experiments."""
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
LABELS = {
    "reference": "Reference",
    "overlap_dominant": "Overlapping witnesses",
    "common_outages": "Common outages",
    "independent_alternatives": "Alternative paths",
    "local_tsa_available": "Local time source available",
    "misestimated_local_path": "Local reliability overestimated",
}


def load(file):
    return json.loads((ROOT / file).read_text(encoding="utf-8"))["results"]


def main_cells(file):
    return {r["profile"]["name"]: r for r in load(file) if r["age"] == r["budget"] == 3}


def paired(estimate, scale=100):
    return rf"\({estimate['mean'] * scale:.2f}\pm{estimate['ci95_half_width'] * scale:.2f}\)"


def table(caption, label, columns, rows):
    align = "@{}l" + "r" * (len(columns) - 1) + "@{}"
    return "\n".join([
        r"\begin{table}[htbp]\centering\small", rf"\caption{{{caption}}}\label{{{label}}}",
        rf"\begin{{tabular}}{{{align}}}\toprule", " & ".join(columns) + r"\\\midrule",
        *[" & ".join(row) + r"\\" for row in rows], r"\bottomrule\end{tabular}\end{table}",
    ])


def main():
    main_batch = main_cells("selective_confirm.json")
    adaptive_batch = main_cells("selective_adaptive_confirm.json")
    cost_batch = {r["profile"]: r["comparisons"] for r in load("checkpoint_cost_match.json")}
    ref = main_batch["reference"]["paired_selective"]["triggered_myopic"]
    metrics = [
        rf"\newcommand{{\RefSavings}}{{{100 * ref['attempt_reduction']['mean']:.2f}\%}}",
        rf"\newcommand{{\RefDueDelta}}{{\({100 * ref['on_time_delta']['mean']:.2f}\) percentage points}}",
    ]
    (ROOT / "journal_metrics.tex").write_text("\n".join(metrics) + "\n", encoding="utf-8")
    rows, cost_rows = [], []
    for name, label in LABELS.items():
        cell = main_batch[name]["paired_selective"]["triggered_myopic"]
        rows.append([label, *(paired(cell[k]) for k in ("attempt_reduction", "area_delta", "on_time_delta"))])
        c = cost_batch[name]
        cost_rows.append([label, paired(c["selective_3"]["attempt_delta"], 1),
                          paired(c["selective_3"]["on_time_delta"]),
                          paired(c["adaptive_3"]["attempt_delta"], 1),
                          paired(c["adaptive_3"]["on_time_delta"])])
    settings = main_batch["reference"]["summary"]
    operating = []
    for key, label in (("myopic", "Every slot"), ("periodic_myopic", "Periodic"),
                       ("triggered_myopic", "Age-triggered full capacity"), ("selective", "Selective"),
                       ("calibrated_independent", "Generator marginals, independent"),
                       ("dependence_robust", "Generator marginals, arbitrary dependence")):
        stress = main_batch["misestimated_local_path"]["summary"][key]
        operating.append([label, f"{settings[key]['attempts']['mean']:.1f}",
                          f"{100 * settings[key]['on_time']['mean']:.2f}",
                          f"{stress['attempts']['mean']:.1f}", f"{100 * stress['on_time']['mean']:.2f}"])
    stress = adaptive_batch["misestimated_local_path"]
    effect = stress["paired_selective"]["adaptive"]["on_time_delta"]
    s, a = (stress["summary"][p] for p in ("selective", "adaptive"))
    ref_adapt = adaptive_batch["reference"]["paired_selective"]["adaptive"]["on_time_delta"]
    results = [
        r"\paragraph{Sending cost and evidence age.} Table~\ref{tab:age} compares the nominal selective policy with an age-triggered full-capacity sender on the first confirmation batch. Under common outages the paired interval for age compliance spans zero. Overestimation of the local path produces the largest compliance loss. The audit-coverage column gives much smaller differences because a late checkpoint can still certify a receipt at many subsequent cutoffs.",
        table("Selective transmission relative to age-triggered full capacity. Savings are the mean within-trace percentage reduction in attempts. Coverage differences are percentage points. Entries give paired means and 95\\% Student-$t$ interval half-widths over 24 traces at age three and capacity three.", "tab:age",
              ["Profile", r"Attempts saved (\%)", "Audit coverage", "Age compliance"], rows),
        table("Operating points on the same confirmation batch. Columns report mean attempt counts per trace and mean percentages of receipts certified by their due boundary in the reference and misestimated scenarios.", "tab:points",
              ["Policy", "Ref. attempts", r"Ref. due (\%)", "Stress attempts", r"Stress due (\%)"], operating),
        r"Table~\ref{tab:points} shows why the communication and deadline outcomes must be reported together. Periodic transmission uses fewer attempts in the reference profile but certifies less than half the receipts by their due boundary. When local reliability is overstated, feeding generator marginals into the independent scheduler substantially changes both spending and timeliness. Modeling arbitrary dependence at those same marginals gives a different operating point. The lower bound applies to a selected action and does not optimize an entire trajectory.",
        r"\paragraph{Online reliability updates.} After the first confirmation, we fixed a per-path update rule and evaluated it on a fresh set of 24 traces per profile. After each attempted transmission, the next estimate is 0.85 times the old estimate plus 0.15 times the observed delivery indicator. Idle paths keep their previous estimate. Both versions start from the same nominal probabilities. ",
        (f"In the misestimated profile the change raised on-time coverage from {100*s['on_time']['mean']:.2f}\\% "
         f"to {100*a['on_time']['mean']:.2f}\\%, a paired gain of {-100*effect['mean']:.2f} percentage points "
         f"(95\\% interval half-width {100*effect['ci95_half_width']:.2f}). Mean attempts rose from "
         f"{s['attempts']['mean']:.1f} to {a['attempts']['mean']:.1f}. In the reference profile the paired change was "
         f"{-100*ref_adapt['mean']:.2f} points (half-width {100*ref_adapt['ci95_half_width']:.2f}). "
         "The estimator uses only attempted paths and supplies point estimates, so this comparison gives no certified per-slot confidence level."),
        r"\paragraph{Cost-matched policy comparison.} A final independent batch evaluates whether a tuned baseline can obtain similar compliance at a similar mean cost. For each profile, 24 training traces determine a separate attempt allowance for each candidate. A baseline may remain silent, send periodically, trigger at the same age, or send every slot. Each active strategy chooses the subset maximizing immediate expected prefix length and uses a capacity of one, two, or three. We select the mixture of at most two strategies maximizing training-set mean compliance within the candidate's mean attempt allowance. With one linear cost constraint, an optimum of the finite mixture problem has at most two positive weights. The weights are frozen before the 24 evaluation traces. Expectations over the initial random choice of strategy are computed exactly on each trace. The intervals describe between-trace variation conditional on the fitted mixture.",
        table("Differences from the separately cost-matched baseline on held-out traces. Each policy pair gives the difference in mean attempts per trace and in on-time coverage (percentage points), with paired 95\\% interval half-widths. Positive attempt differences denote higher spending by the candidate.", "tab:match",
              ["Profile", "Nom. attempts", "Nom. due", "Online attempts", "Online due"], cost_rows),
        r"Table~\ref{tab:match} shows that training-set cost matching transferred closely for the nominal policy in the local-source and misestimated profiles. Their on-time differences favored selective sending. The reference and common-outage nominal intervals for compliance both span zero. The adaptive policy exceeded its comparator's mean spending in several profiles. These are comparisons against a finite family of nominal myopic baselines. Intervals are descriptive per profile and are unadjusted for multiple comparisons.",
    ]
    (ROOT / "journal_results.tex").write_text("\n\n".join(results) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
