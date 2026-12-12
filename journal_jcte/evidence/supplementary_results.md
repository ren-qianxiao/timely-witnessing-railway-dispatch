# Supplementary results

## Current revision

The credit-based experiments in the revised manuscript require positive time remaining at dispatch and still count a reply that arrives exactly at the deadline. The historical cutoff applies separately to an authenticated upper bound. The same raw radio observations and delivery offsets were reused. The comparisons here evaluate simulated collection, conditional on the declared fault registry and the replay's arrival model.

- The [held-out summaries](rail_credit_revision_confirm_summary.json), [fold ledger](rail_credit_revision_confirm_folds.csv) and [Figure 1 data](rail_credit_revision_figure_data.csv) give coverage and attempt counts under the corrected boundary. The [production TIFF](../../figures/Fig2_budget_regimes.tiff) and [SVG](../../figures/Fig2_budget_regimes.svg) for main-text Fig. 2 are generated from this comparison.
- The [eight-policy mechanism table](revision_objective_comparison.csv) uses four paired replay streams. Among equal-weight policies, screening for remaining time increases coverage from 22.06 to 27.38 percent. At fixed exponential weighting, changing only the scheduling model to separate witness failures yields 4.24 percent under the common shared-component scoring model, versus 27.00 percent with the matching registry.
- The [revised timing benchmark](revision_oracle_timing.csv) and [per-journey bounds](../../rail_oracle_timing_attribution_revision_results.json) preserve the observed causal attempt counts. The fixed-time destination comparison closes all 558 segment-stream problems. The benchmark that moves attempts closes 556. The two remaining problems contribute their lower and upper bounds.
- The [transfer summary](rail_credit_revision_transfer_directions.csv) and [case ledger](rail_credit_revision_transfer_journeys.csv) report the development-selected 105 s guard and the fixed 90 s rule beside the weighted policy.
- The [Ofcom clock-refill results](ofcom_revision_clock_summary.csv), [paired counts](ofcom_revision_clock_cases.csv), and [swapped assignment](ofcom_revision_swap_summary.csv) cover both bin widths and all three signal thresholds. At the primary −105 dBm threshold the coverage difference stays positive across the six pairs in both [the first 30 s phase](ofcom_revision_decision_0_summary.csv) and [the second phase](ofcom_revision_decision_30_summary.csv). At −110 dBm the original assignment has one small negative difference with 60 s bins. The earlier review gives the [zero-slack comparison](../review_deadline_boundary.csv).
- The [fixed-refill-period and arrival-burst results](revision_budget_workload.csv) reuse the 90 s period calibrated before the boundary correction. At a 60, 120 and 300 s service deadline, the [60 s](rail_credit_revision_elapsed_deadline_60_summary.json), [120 s](rail_credit_revision_elapsed_deadline_120_summary.json) and [300 s](rail_credit_revision_elapsed_deadline_300_summary.json) checks give differences of +2.50, +1.51 and −1.49 percentage points at +5.62, +2.37 and +13.73 attempts per journey. The carrier-dependence checks use [independent draws](rail_credit_revision_carrier_mix_0_summary.json), [half shared draws](rail_credit_revision_carrier_mix_1_summary.json) and [shared draws](rail_credit_revision_carrier_mix_2_summary.json).

## Destination ranking and spending decisions

The four delivery offsets 910000, 920000, 930000 and 940000 reuse the 31 development journeys. For each of the three refill rates, the fixed schedule takes the minimum of the instantaneous cap, visible destinations and affordable attempts at each opening. All rules thus have exactly the same attempt count in every interval. The rules score fixed-size sets by expected total prefix length, by the number of pending receipts newly supported, or by the exponential reward. For equal scores they prefer greater expected prefix length, then greater expected improvement in individual witness levels, then enumeration order. History is updated separately for each rule. The change count refers to the entire destination set at a decision and includes differences induced by earlier replies.

| Refill | Attempts per journey | Total prefix (%) | Equal pending (%) | Weighted pending (%) | Weighted minus total (points) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 246.71 | 19.10 | 19.12 | 19.06 | −0.05 |
| 1.5 | 352.77 | 33.05 | 33.30 | 33.29 | +0.24 |
| 2 | 450.55 | 44.76 | 45.06 | 44.92 | +0.16 |

The [fixed schedule ledger](fixed_schedule_journeys.csv) and [summary](fixed_schedule_summary.csv) use 124 journey–stream combinations per refill. Of 25,388 active decisions at one credit, the weighted choice differs from the prefix choice at 457. The 95% descriptive interval for the paired difference runs from −0.10 to +0.01 points. For every journey, rate and stream, the separate prefix implementation reproduces the immediate sender's number of attempts and timely receipts.

In an [adaptive replay](adaptive_schedule_summary.csv) on the same draws, the hybrid first determines a count using the weighted plan and then chooses that many destinations by expected total prefix. Both rules use their own past replies, so their future attempt times can diverge. At the lowest refill the weighted rule leads the hybrid by 0.37 points with 0.04 more attempts per journey. The descriptive paired interval is 0.04 to 0.70 points. The hybrid leads the 105 s guard by 1.23 points with 2.29 more attempts. Differences are evaluated before rounding. This diagnostic is conditional on the decision rules and contact traces. The [adaptive raw counts](../../rail_credit_mechanism_check.json) also include equal weights and full-size actions. In all paired intervals we average the simulated differences within journey before resampling 31 journeys with replacement 10,000 times.

Reproduce both controls in order from the project root.

```text
python -B rail_credit_scheduler.py --offset 910000 920000 930000 940000 --rates 2 3 4 --policies on_time weighted_count guard105 prefix_greedy uniform on_time_full --out rail_credit_mechanism_check.json
python -B rail_fixed_schedule_review.py
```

## Additional figures and earlier interval-trigger experiments

**Main-text Fig. 1 (Shared-failure mechanism).** The audit example uses one allowed component failure at a time. Panel (a) shows held observations of prefixes 6 and 5 from witnesses depending on sets {a,b} and {b,c}, respectively, and an added timely observation of prefix 3 from the witness depending on {a,c}. Panel (b) shows the surviving prefix under each single-component fault, lifting the certified prefix from zero to three when the third witness bypasses component b. [View SVG](../../figures/Fig1_mechanism.svg) · [Production TIFF](../../figures/Fig1_mechanism.tiff) · [PNG](../../figures/Fig1_mechanism.png)

## Synthetic experiments

The generator, 144 profile–seed traces per batch, and settings are defined in [`checkpoint_schedule.py`](../../checkpoint_schedule.py) and summarized in [`REPRODUCTION_MANIFEST.md`](../../REPRODUCTION_MANIFEST.md). The same seed identifiers are reused across settings and policies. Each policy is scored on the same past probes and realized deliveries within a trace. The primary results use an age target of three slots and capacity three. One attempt counts one transmission to one destination.

[`journal_results.tex`](../../journal_results.tex) is the generated table fragment for the detailed synthetic results. Its first table pairs attempt savings with audit coverage and deadline compliance. Audit coverage counts receipt–cutoff pairs, while deadline compliance counts each eligible receipt once. Its second table compares policy operating points in the reference and misestimated-local-source scenarios. Its third table reports the cost-tuned nominal and adaptive comparisons on held-out traces. The underlying files are [`selective_confirm.json`](../../selective_confirm.json), [`selective_adaptive_confirm.json`](../../selective_adaptive_confirm.json), [`checkpoint_cost_match.json`](../../checkpoint_cost_match.json) and the [policy-level sample table](synthetic_sample_table.csv).

The primary synthetic path-dependence control uses the generator's marginal delivery probabilities in both product and dependence-robust models. The adaptive study applies an exponentially weighted update with a coefficient of 0.15 to a path when an attempt is observed. Its estimates are conditional on selected attempts. They are point estimates and do not establish delivery probability floors.

### Interval-based trigger

For a target prefix, let the outstanding cases be the fault sets under which the current evidence reaches fewer receipts than the target. A plan succeeds if its delivered subset includes a surviving witness for each outstanding case. The nominal calculation sums the independent-delivery probabilities of all successful subsets. In the robust variant, each subset of an attempted plan has a nonnegative probability variable. The variables sum to one, and the sum over subsets delivering each destination is constrained by its marginal floor. The linear program minimizes the total probability of successful subsets. Both planners take a smallest action meeting the threshold, break equal-size ties by success probability and then by destination order, and otherwise maximize success probability. If every candidate has zero probability of complete coverage in the current interval, the selector uses expected progress across the ordered fault-specific prefixes. The exact implementation is in [the simulator](../../checkpoint_schedule.py).

## Development-route deadline sensitivity

The following rates are for the first paired delivery stream on Oslo–Trondheim. Receipt eligibility requires observation through its deadline. Each rate gives equal weight to the 31 journeys. Eligible receipt counts are pooled. The timing ceiling credits every receipt at the end of its own interval. The all-visible ceiling attempts every probed destination and credits only the realized successes.

| Deadline (s) | Eligible receipts | Timing ceiling (%) | All visible (%) | Full capacity (%) | Selective (%) |
|---:|---:|---:|---:|---:|---:|
| 30 | 7,423 | 24.70 | 13.28 | 5.24 | 3.95 |
| 60 | 7,375 | 59.84 | 34.32 | 13.20 | 9.97 |
| 120 | 7,235 | 91.41 | 60.67 | 30.63 | 25.56 |
| 300 | 6,809 | 97.31 | 83.63 | 69.97 | 67.67 |

[`rail_clock_results.json`](../../rail_clock_results.json) retains the eight delivery streams and the associated journey counts. Supplementary Fig. S1 compares the fixed-clock guards, interval trigger, and immediate trigger at 120 s under the unified positive-slack boundary (0 s guard strictly silent). Its [CMYK TIFF](../../figures/FigS1_deadline_tradeoff.tiff), [editable SVG](../../figures/FigS1_deadline_tradeoff.svg), [positive-slack plot data](../../reproduce_outputs/figure2_positive_slack.csv), and [earlier archived mixture weights](rail_cost_matched.csv) are included. The [reply-time sensitivity table](rail_reply_time_sensitivity.csv) rescores the same decisions while preserving each segment's follow-up window.

## Ofcom engineering-train replay

The [public release](https://www.ofcom.org.uk/about-ofcom/our-research/opendata?a=196736) records calibrated LTE reference signal received power. The [measurement guide](https://www.ofcom.org.uk/siteassets/resources/documents/research-and-data/multi-sector/infrastructure-research/connected-nations-2019/yellow-trains-data/yellow-trains-release-explanatory-document.pdf?v=320481) defines the fields. Each of 24 equal byte strata contributes its central 2,000,000 bytes after removing boundary lines. The [slice manifest](ofcom_slice_manifest.json) preserves the source version, byte ranges, row counts and SHA-256 fingerprints. The resulting 397,778 complete source rows yield 49,071 paired operator-bin records across the two resolutions. At each co-observed train timestamp, the highest valid calibrated strength for each operator represents the best measured carrier frequency. The parser accepts values between −170 and −30 dBm and treats missing operators as unobserved. It discards each train's first and last paired bin within a slice. Each retained pair-bin requires at least three co-observed timestamps. Each replay splits gaps over 120 s and retains sequences of at least six bins.

Each train within a sampled slice contributes one case per operator pair. Each pair has 37 to 42 cases. We average within cases over two common delivery streams, then weight cases equally. The pairs reuse raw observations. At −105 dBm, 30 s bins yield 4,229 to 5,289 eligible receipts per pair and 60 s bins yield 2,613 to 3,169. The primary 30 s comparison uses 0.00 to 0.38 fewer attempts per case and gains 5.93 to 7.66 points. For 60 s bins it uses 0.34 to 1.32 more attempts and gains 0.63 to 3.18 points. Under the swapped assignment the corresponding coverage gains are 6.38 to 8.09 and 1.45 to 4.51 points. Restricting decisions to the first or the second half-minute of each minute, with all 30 s observations retained, gives gains of 4.87 to 7.50 or 1.12 to 7.08 points, respectively. All comparisons in this paragraph use the fixed 90 s guard and one credit every 60 elapsed seconds.
 
The [boundary sensitivity](../review_deadline_boundary.csv) scores arrival by the deadline under both dispatch rules. In the earlier implementation a receipt due exactly at opening could still influence the new decision. The 60 s comparison then favored the guard by 2.12 to 5.17 points. This comparison uses the same cases and delivery draws. The observed reversal is sensitive to the dispatch boundary.
 
Run `python -B ofcom_coverage_sample.py` to recover the derived inputs from the pinned release. It validates the source identifier and checks SHA-256 fingerprints of the byte ranges. Run `python -B ofcom_credit_transfer.py --refill-seconds 60 --stem ofcom_revision_clock` for the current comparison. For the original rule at the primary threshold, use `--include-zero-slack --threshold -105 --stem ofcom_clock` with the same refill option. Use `--width 30 --threshold -105 --decision-period 60 --decision-phase 0` or `--decision-phase 30` with its own output stem to restrict openings. The source package includes the derived input for offline replay.
