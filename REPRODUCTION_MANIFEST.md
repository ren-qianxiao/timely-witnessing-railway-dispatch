# Reproduction Manifest — Timely Witnessing of Railway Dispatch Receipts under a Transmission Budget

This self-contained package reproduces the tables, figures, unit tests, and cryptographic prototype checks reported in the manuscript.

## Software Requirements

- **Python 3.10+** with `numpy`, `matplotlib`, `Pillow`, and Python `hashlib` SM3 support (standard in OpenSSL-backed Python 3.11+).
- **OpenSSL CLI** (tested with OpenSSL 3.5.5) for the SM2/SM3 signed-prefix prototype integration tests (`checkpoint_demo.py`, `sm2_demo.py`).
- **SciPy** (`scipy.optimize.milp`) for optional re-solving of the offline mixed-integer linear programs in Table 2 (PuLP is not used).

## Independent Unpack Verification Commands

Run from the root of this unpacked directory without inheriting any external repository path:

```bash
python -B reproduce/reproduce_table1_uk_figs1.py
python -B reproduce/reproduce_topology_and_uk_boundary.py
python -B reproduce/reproduce_figures.py
python -B reproduce/verify_all.py
python -B -m unittest discover -p "test_*.py"
python -B checkpoint_demo.py --openssl openssl --out checkpoint_recheck.json
```

If `openssl` is not on your system `PATH`, pass the full path to an OpenSSL 3.x binary supporting SM2/SM3 to `--openssl` (writing to a new output file such as `checkpoint_recheck.json` preserves the archived `checkpoint_demo_results.json`).

### Optional Offline MILP Re-solving (Table 2)

The archived Table 2 hindsight bounds (`journal_jcte/evidence/revision_oracle_timing.csv`) were generated using three delivery offsets (`240000`, `250000`, `260000`) with an 8 s solver time limit per subproblem via SciPy `milp`. To re-solve on a fresh copy without overwriting archived records:

```bash
python -B rail_oracle_timing_attribution.py --offset 240000 250000 260000 --time-limit 8 --out rail_oracle_timing_attribution_revision_results.json
python -B acceptance_tables.py --revision
```

Because time-limited branch-and-bound solving can yield slightly different incumbent/bound gaps across CPU speeds on the 2 unresolved segments out of 558, report feasible values alongside solver upper bounds rather than expecting cross-machine bit-identity.

## Manuscript Item Mapping

| Manuscript Item | Input Data / Archive | Reproduction Command | Random Stream Offsets | Primary Output File(s) | Key Expected Outputs |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Fig. 1** (Shared-failure mechanism) | Analytical example (`{a,b}`, `{b,c}`, `{a,c}`) | `python -B reproduce/reproduce_figures.py` | Deterministic | `figures/Fig1_mechanism.{png,svg,tiff}` | Before W3: Q(L)=0; After W3: Q(L)=3 |
| **Fig. 2** (Budget regimes `r=1.0, 1.5, 2.0`) | `journal_jcte/evidence/rail_credit_revision_confirm_folds.csv`, `rail_credit_revision_figure_data.csv` | `python -B reproduce/reproduce_figures.py` | 8 paired streams (offsets in `rail_credit_revision_confirm.json`) | `figures/Fig2_budget_regimes.{png,svg,tiff}`, `reproduce_outputs/unified_norway_ci.csv` | Coverage diff: `+1.52 [+0.97, +2.04]`, `−4.72`, `−6.78` pp; Attempt diff: `+2.33`, `+13.25`, `+0.01` (`+0.009`) |
| **Supplementary Fig. S1** (Positive-slack deadline trade-off) | `monroe_input/cov_all_*_oslo_trond.csv` | `python -B reproduce/reproduce_table1_uk_figs1.py figs1` + `reproduce_figures.py` | `0, 10000, ..., 70000` (8 streams) | `reproduce_outputs/figure2_positive_slack.csv`, `figures/FigS1_deadline_tradeoff.{png,svg,tiff}` | `0 s`: 0 / 0%; `3-interval`: 273.63 / 31.02% vs. 251.25 / 26.30% (`−4.71` pp); LOJO mixture: 252.01 / 28.27% |
| **Table 1 (Upper)** (8-stream variants & active mixtures) | `monroe_input/cov_all_*_oslo_trond.csv`, `rail_credit_revision_confirm.json` | `python -B reproduce/reproduce_table1_uk_figs1.py norway` | 8 paired streams (same as `rail_credit_revision_confirm.json`) | `reproduce_outputs/norway_summary.csv`, `active_control.csv`, `unified_norway_ci.csv` | Weighted `26.92%`, 105 s `25.41%` (`−1.52 [−2.04, −0.97]`), Uniform `27.18%` (`+0.25`), Max-feasible `27.84%` (`+0.91`), Active mixtures `+0.08 [−0.08, +0.25]` & `−0.09 [−0.42, +0.23]` |
| **Table 1 (Lower) & §5.2 10-Topology Sensitivity** | `monroe_input/cov_all_*_oslo_trond.csv`, `rail_credit_revision_ablation.json`, `journal_jcte/evidence/revision_objective_comparison.csv` | `python -B reproduce/reproduce_topology_and_uk_boundary.py` | `700000, 710000, 720000, 730000` (4 streams) | `reproduce_outputs/topology_summary.csv`, `topology_intervals.csv`, `isolated_actions.csv` | Equal-weight pending diff `+0.37` pp (unrounded `0.3743`); Original `W1,W2,W3`: `27.00%` (241.56) vs. `4.24%` (242.06), gap `22.76` pp; `W1,W2` triplets: `22.76–28.10` pp; other 7: `0.003–2.09` pp; `{W1,W2}` in `9,189 / 18,939` (`48.52%`) nonempty isolated decisions |
| **Table 2** (Fixed-schedule, adaptive hybrid & offline hindsight) | `journal_jcte/evidence/fixed_schedule_summary.csv`, `adaptive_schedule_summary.csv`, `revision_oracle_timing.csv` | `python -B rail_fixed_schedule_review.py` & optional MILP commands above | `910000–940000` (4 streams, fixed/adaptive); `240000–260000` (3 streams, 558 segment-streams, offline) | `journal_jcte/evidence/fixed_schedule_summary.csv`, `adaptive_schedule_summary.csv`, `revision_oracle_timing.csv` | Fixed `r=1.0`: `−0.05` pp (`457 / 25,388` changed); Hybrid `26.84%` vs. Full `27.22%` vs. 105 s `25.61%`; Offline cap `+9.42–9.94` pp, retiming `+20.17–20.71` pp |
| **Table 3** (MONROE 7-direction transfer) | `monroe_input/cov_all_*.csv` (7 directions) | `python -B rail_credit_transfer.py` | `480000, 490000` (2 paired streams per direction-run) | `journal_jcte/evidence/rail_credit_revision_transfer_directions.csv` | 99-case pooled: `+0.11` pp (`+4.97` att) vs. 105 s (1/7 wins), `+0.39` pp (`+6.60` att) vs. 90 s (2/7 wins); 7-direction equal-weight: `−0.74` pp vs. 105 s, `−0.60` pp vs. 90 s |
| **Tables 4 & 5** (Ofcom 30 s & 60 s replays + UK 60 s boundary shift) | `journal_jcte/evidence/ofcom_paired_coverage.csv`, `ofcom_clock_cases.csv`, `ofcom_revision_clock_cases.csv` | `python -B reproduce/reproduce_table1_uk_figs1.py uk` + `reproduce_topology_and_uk_boundary.py` | 2 paired delivery streams per slice-train case | `reproduce_outputs/uk_summary.csv`, `uk_cases.csv`, `uk_boundary.csv` | 30 s vs. 90/105 s: `+5.93` to `+7.66` pp; vs. 60 s guard: `+0.10` to `+4.28` pp; 60 s Cases `37,39,40,39,38,42`; own positive-slack rule gain: `+4.95` to `+7.21` pp at `+1.79` to `+2.47` extra attempts |
| **§3.2 Eq. (3) & §4.1 OpenSSL SM2/SM3 Prototype** | `test_rail_credit.py`, `checkpoint_demo.py`, `sm2_demo.py`, `test_checkpoint_schedule.py`, `test_fault_sets.py`, `test_simulate.py` | `python -B -m unittest discover -p "test_*.py"` and `python -B checkpoint_demo.py --openssl openssl --out checkpoint_recheck.json` | Deterministic / ephemeral keys pinned per verification run | Console report & `checkpoint_recheck.json` | 6,075 state-plan pairs match Eq. (3); 30 unit tests OK; 7 SM2/SM3 integration checks pass; example checkpoint body 193 bytes before variable-length SM2 DER signature |
