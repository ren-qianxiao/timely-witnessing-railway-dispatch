"""Plot transmission cost and 120-second compliance from the paired replay."""

import csv

import matplotlib as mpl
import matplotlib.pyplot as plt
from PIL import Image

from reviewer_tables import DEST, ROOT, read_json


def main():
    mpl.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
                         "font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.linewidth": .65, "ps.fonttype": 42, "svg.fonttype": "none"})
    data = read_json("rail_deadline_policy_results.json")["summary"]["120"]
    matched = read_json("journal_jcte/evidence/rail_cost_matched_summary.json")
    measures = ("guard0", "guard30", "blocks", "guard60", "immediate")
    display = ("At deadline", "30 s guard", "Three intervals", "60 s guard", "Every interval")
    fig, ax = plt.subplots(figsize=(17.2 / 2.54, 7.3 / 2.54))
    fig.subplots_adjust(left=.105, right=.97, bottom=.19, top=.94)
    xy = lambda row: (row["attempts_per_journey"], row["mean_pct"])
    for i, measure in enumerate(measures):
        ordinary, selective = (data[f"{p}_{measure}"] for p in ("triggered", "selective"))
        (x0, y0), (x1, y1) = xy(ordinary), xy(selective)
        ax.plot((x0, x1), (y0, y1), color="#838383", lw=.7, zorder=1)
        ax.scatter(x0, y0, marker="o", facecolors="white", edgecolors="#0054A6", s=29,
                   linewidths=1.0, zorder=3, label="Full capacity" if i == 0 else None)
        ax.scatter(x1, y1, marker="^", facecolors="#BB2329", edgecolors="#BB2329", s=23,
                   linewidths=.65, zorder=4, label="Selective" if i == 0 else None)
    for name, measure, offset in zip(display, measures, ((4,-11), (-27,-15), (20,-8), (11,6), (-70,6)), strict=True):
        ax.annotate(name, xy(data[f"triggered_{measure}"]), xytext=offset, textcoords="offset points",
                    color="#111111", fontsize=8.5, va="center")
    ax.scatter(matched["baseline_attempts"], 100 * matched["baseline_rate"], marker="D",
               facecolors="white", edgecolors="#111111", linewidths=.95, s=22,
               label="Cost-matched mixture", zorder=5)
    ax.set(xlim=(30, 640), ylim=(0, 63), xlabel="Checkpoint attempts per journey",
           ylabel="Receipts certified by 120 s (%)", xticks=(100, 200, 300, 400, 500, 600),
           yticks=(0, 15, 30, 45, 60))
    ax.legend(loc="upper left", frameon=False, fontsize=8.5, handletextpad=.4, borderaxespad=.3)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for label in [*ax.texts, *ax.get_xticklabels(), *ax.get_yticklabels(),
                  ax.xaxis.label, ax.yaxis.label]:
        box = label.get_window_extent(renderer)
        assert box.xmin >= 0 and box.ymin >= 0 and box.xmax <= fig.bbox.xmax and box.ymax <= fig.bbox.ymax
    png = ROOT / "rail_deadline_tradeoff.png"
    fig.savefig(png, dpi=600)
    fig.savefig(DEST / "FigS1.svg")
    with Image.open(png) as rendered:
        cmyk = rendered.convert("RGB").convert("CMYK")
        cmyk.save(DEST / "FigS1.tiff", dpi=(600, 600), compression="tiff_lzw")
    with (DEST / "rail_deadline_figure_data.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["trigger", "sender", "attempts_per_journey", "mean_percent"])
        for measure in measures:
            for policy in ("triggered", "selective"):
                writer.writerow([measure, policy, *xy(data[f"{policy}_{measure}"])])
        writer.writerow(["cross_fitted_mixture", "triggered", matched["baseline_attempts"], 100*matched["baseline_rate"]])


if __name__ == "__main__":
    main()
