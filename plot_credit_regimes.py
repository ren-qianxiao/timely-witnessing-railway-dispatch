"""Draw the paired coverage and cost differences from the held-out trials."""

import argparse
import csv
from statistics import mean

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from PIL import Image

from reviewer_tables import ROOT, DEST, read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", default="rail_credit_confirm_summary.json")
    parser.add_argument("--stem", default="Fig1")
    parser.add_argument("--data", default="rail_credit_figure_data.csv")
    parser.add_argument("--folds", help="Add a strip of individual journey differences beside each mean.")
    args = parser.parse_args()
    mpl.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
                        "font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False,
                        "axes.linewidth": .75, "ps.fonttype": 42, "svg.fonttype": "none"})
    results = read_json("journal_jcte/evidence/" + args.summary)
    values = [(int(rate)/2, r["proposed_minus_matched_pp"], *r["descriptive_95_pp"],
               r["points"]["on_time"][0] - r["matched_attempts"])
              for rate, r in sorted(results.items())]
    x, coverage, lo, hi, attempts = zip(*values, strict=True)
    fig, (left, right) = plt.subplots(ncols=2, figsize=(17.2/2.54, 6.6/2.54))
    fig.subplots_adjust(left=.095, right=.975, bottom=.225, top=.865, wspace=.38)
    summary_x = [v + .026 for v in x] if args.folds else x
    left.errorbar(summary_x, coverage, yerr=[[a-b for a,b in zip(coverage,lo,strict=True)],
                                     [b-a for a,b in zip(coverage,hi,strict=True)]],
                  linestyle="none", marker="o", markersize=4.6, capsize=3.2, lw=1.05, color="#0054A6")
    right.plot(summary_x, attempts, linestyle="none", marker="s", markerfacecolor="white", markeredgewidth=1.2,
               markersize=5.0, color="#BB2329")
    for ax, panel in ((left, "a"), (right, "b")):
        ax.axhline(0, lw=.7, color="#666666", zorder=0)
        ax.set(xlim=(.79, 2.21), xticks=x)
        ax.tick_params(width=.75, length=3)
        ax.text(0, 1.06, panel, transform=ax.transAxes, va="bottom", fontweight="bold", fontsize=9.5)
    left.set(ylim=(-9,4), yticks=(-8,-6,-4,-2,0,2,4), ylabel="Coverage difference (percentage points)")
    lower, upper = min(0, *attempts), max(0, *attempts)
    pad = max((upper-lower)*.12, 1)
    limits = lower-pad, upper+pad
    ticks = [tick for tick in MaxNLocator(nbins=5).tick_values(*limits) if limits[0] <= tick <= limits[1]]
    right.set(ylim=limits, yticks=ticks, ylabel="Attempt difference per journey")
    if args.folds:
        with (DEST / args.folds).open(encoding="utf-8", newline="") as handle:
            folds = list(csv.DictReader(handle))
        left.set(ylim=(-12.4, 6.0), yticks=(-12,-9,-6,-3,0,3,6))
        right.set(ylim=(-31, 38), yticks=(-30,-20,-10,0,10,20,30))
        for ax in (left, right):
            ax.set_xlim(.73, 2.30)
        for i, rate in enumerate(x):
            group = [row for row in folds if int(row["rate"]) == 2*rate]
            assert len({row["journey"] for row in group}) == len(group) == 31
            effects = [float(row["delta_pp"]) for row in group]
            costs = [float(row["proposed_attempts"])-float(row["baseline_attempts"]) for row in group]
            for ax, series, expected in ((left, effects, coverage[i]), (right, costs, attempts[i])):
                assert abs(mean(series)-expected) < 1e-8
                # Offset close observations horizontally, preserving every measured ordinate.
                offsets, heights = [], []
                for y in sorted(series):
                    for j in range(31):
                        dx = ((j+1)//2)*(-1 if j%2 else 1)*.024
                        if all(abs(dx-u) >= .022 or abs(y-v) >= .032*(ax.get_ylim()[1]-ax.get_ylim()[0])
                               for u,v in zip(offsets, heights, strict=True)):
                            offsets.append(dx)
                            heights.append(y)
                            break
                assert len(heights)==len(series)
                ax.scatter([rate-.092+u for u in offsets], heights, s=6.5,
                           color="#78818B", edgecolors="none", zorder=2)
    for ax, series, color in ((left, coverage, "#0054A6"), (right, attempts, "#BB2329")):
        for i, (rate, value) in enumerate(zip(summary_x, series, strict=True)):
            on_right = args.folds or i < len(x) - 1
            ax.annotate(f"{value:+.2f}", (rate, value), xytext=(6 if on_right else -8, 7 if abs(value)<.1 else 0),
                        textcoords="offset points", ha="left" if on_right else "right",
                        va="center", fontsize=7.0, color=color)
    xlabel = fig.supxlabel("Credit refill (attempts per interval)", x=.535, y=.075, fontsize=8.5)
    assert left.get_position().y0 == right.get_position().y0 and left.get_position().y1 == right.get_position().y1
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    all_labels = [xlabel] + [label for ax in (left, right)
                            for label in [*ax.get_xticklabels(), *ax.get_yticklabels(), ax.yaxis.label, *ax.texts]]
    boxes = [label.get_window_extent(renderer) for label in all_labels]
    for i, box in enumerate(boxes):
        assert 0 <= box.xmin <= box.xmax <= fig.bbox.xmax and 0 <= box.ymin <= box.ymax <= fig.bbox.ymax
        for j, other in enumerate(boxes[:i]):
            assert not box.overlaps(other), (all_labels[i].get_text(), all_labels[j].get_text())
    png = ROOT / f"{args.stem}.png"
    fig.savefig(png, dpi=600)
    fig.savefig(DEST / f"{args.stem}.svg")
    with Image.open(png) as rendered:
        cmyk = rendered.convert("RGB").convert("CMYK")
        cmyk.save(DEST / f"{args.stem}.tiff", dpi=(600, 600), compression="tiff_lzw")
    with (DEST / args.data).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["refill_attempts_per_interval", "difference_pp", "lower_95_pp", "upper_95_pp",
                         "attempt_difference_per_journey"])
        writer.writerows(values)


if __name__ == "__main__":
    main()
