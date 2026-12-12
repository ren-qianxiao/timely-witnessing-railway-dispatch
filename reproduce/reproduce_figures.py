import csv
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "journal_jcte" / "evidence"
REV = ROOT / "reproduce_outputs"
OUT_DIR = ROOT / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Clean standard academic primary colors
C_BLUE = "#0047AB"       # Existing / positive coverage
C_RED = "#D60000"        # Fault / negative coverage / positive attempt spend mean
C_GREEN = "#00802B"      # Added witness W3 / lower spend
C_BLACK = "#000000"
C_ORANGE = "#E66000"     # Higher attempt spend points
C_GRID = "#CCCCCC"
C_LIGHT_BLUE = "#DCE8FA"
C_LIGHT_RED = "#FADCDC"
C_LIGHT_GREEN = "#D9F2E1"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "font.size": 8.5,
    "axes.labelsize": 9.0,
    "axes.titlesize": 9.5,
    "xtick.labelsize": 8.2,
    "ytick.labelsize": 8.2,
    "legend.fontsize": 7.8,
    "axes.linewidth": 0.85,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "xtick.top": True,
    "ytick.right": True,
    "xtick.major.width": 0.75,
    "ytick.major.width": 0.75,
    "xtick.major.size": 3.5,
    "ytick.major.size": 3.5,
    "svg.fonttype": "none",
})


def save_all_formats(fig, stem: str):
    png_path = OUT_DIR / f"{stem}.png"
    svg_path = OUT_DIR / f"{stem}.svg"
    tiff_path = OUT_DIR / f"{stem}.tiff"
    fig.savefig(png_path, dpi=600, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    fig.savefig(svg_path, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    im = Image.open(png_path).convert("CMYK")
    im.save(tiff_path, format="TIFF", dpi=(600, 600), compression="tiff_lzw")
    print(f"Exported {stem}: PNG ({png_path.stat().st_size:,} B), SVG, CMYK TIFF ({im.size}, 600 dpi)")


# =============================================================================
# FIG 1: Shared-Component Failure Mechanism & Certified Prefix Q(L)
# Unified color encoding across panels (a) and (b):
#   Blue  = existing witness set {W1, W2} (before W3)
#   Green = witness set after adding W3 ({W1, W2, W3})
#   Red   = shared fault component b
# =============================================================================
def draw_fig1():
    fig, (ax_a, ax_b) = plt.subplots(
        1, 2, figsize=(6.77, 2.80), gridspec_kw={"width_ratios": [1.05, 1.15], "wspace": 0.24}
    )

    # --- Panel (a): Dependency Graph ---
    ax_a.set_xlim(0, 10)
    ax_a.set_ylim(0, 6.2)
    ax_a.axis("off")

    ax_a.text(2.1, 5.85, "External Witnesses", ha="center", va="center", fontsize=8.8, fontweight="bold", color=C_BLACK)
    ax_a.text(7.9, 5.85, "Shared Components", ha="center", va="center", fontsize=8.8, fontweight="bold", color=C_BLACK)

    w_specs = [
        (2.1, 4.55, r"Witness $W_1$ ($\{a,b\}$)" + "\nHeld: prefix 6", C_LIGHT_BLUE, C_BLUE, "-"),
        (2.1, 2.85, r"Witness $W_2$ ($\{b,c\}$)" + "\nHeld: prefix 5", C_LIGHT_BLUE, C_BLUE, "-"),
        (2.1, 1.15, r"Witness $W_3$ ($\{a,c\}$)" + "\nAdded: prefix 3", C_LIGHT_GREEN, C_GREEN, "--"),
    ]
    for x, y, lbl, fc, ec, ls in w_specs:
        box = FancyBboxPatch(
            (x - 1.85, y - 0.52), 3.7, 1.04,
            boxstyle="round,pad=0.06,rounding_size=0.14",
            facecolor=fc, edgecolor=ec, linewidth=1.35, linestyle=ls, zorder=3
        )
        ax_a.add_patch(box)
        ax_a.text(x, y, lbl, ha="center", va="center", fontsize=7.8, color=C_BLACK, linespacing=1.25, zorder=4)

    c_specs = [
        (7.9, 4.55, "Comp. a\n(Clock 1)", "#FFFFFF", C_BLACK, C_BLACK),
        (7.9, 2.85, "Comp. b\n(Shared fault)", C_LIGHT_RED, C_RED, C_RED),
        (7.9, 1.15, "Comp. c\n(Clock 2)", "#FFFFFF", C_BLACK, C_BLACK),
    ]
    for x, y, lbl, fc, ec, tc in c_specs:
        box = FancyBboxPatch(
            (x - 1.55, y - 0.48), 3.1, 0.96,
            boxstyle="round,pad=0.05,rounding_size=0.14",
            facecolor=fc, edgecolor=ec, linewidth=1.45 if ec == C_RED else 1.1, zorder=3
        )
        ax_a.add_patch(box)
        ax_a.text(x, y, lbl, ha="center", va="center", fontsize=7.8,
                  fontweight="bold" if ec == C_RED else "normal", color=tc, linespacing=1.2, zorder=4)

    edges = [
        ((3.95, 4.65), (6.35, 4.65), C_BLUE, "-", 1.1),     # W1 -> a
        ((3.95, 4.40), (6.35, 3.05), C_RED, "-", 1.6),      # W1 -> b (shared fault)
        ((3.95, 2.95), (6.35, 2.75), C_RED, "-", 1.6),      # W2 -> b (shared fault)
        ((3.95, 2.65), (6.35, 1.30), C_BLUE, "-", 1.1),     # W2 -> c
        ((3.95, 1.35), (6.35, 4.35), C_GREEN, "--", 1.55),  # W3 -> a
        ((3.95, 1.05), (6.35, 1.05), C_GREEN, "--", 1.55),  # W3 -> c
    ]
    for p1, p2, col, ls, lw in edges:
        arr = FancyArrowPatch(
            p1, p2, arrowstyle="-|>", mutation_scale=9,
            color=col, linestyle=ls, linewidth=lw, zorder=2
        )
        ax_a.add_patch(arr)

    ax_a.text(5.15, 0.15, r"$W_3$ bypasses shared fault $b$", ha="center", va="center",
              fontsize=7.7, fontweight="bold", color=C_GREEN)

    # --- Panel (b): Grouped Bar Chart of M_F(L) and Q(L) ---
    faults = ["a fails", "b fails\n(shared)", "c fails"]
    before_vals = [5, 0, 6]
    after_vals = [5, 3, 6]
    x = np.arange(len(faults))
    w = 0.34

    ax_b.grid(True, axis="y", color=C_GRID, linestyle="--", linewidth=0.6, alpha=0.8, zorder=0)
    # Unified: Blue = Before W3 ({W1, W2}), Green = After W3 (+{W3})
    b1 = ax_b.bar(x - w / 2, before_vals, width=w, color=C_BLUE, edgecolor=C_BLACK,
                  linewidth=0.75, label=r"Before $W_3$ ($\{W_1, W_2\}$, $Q=0$)", zorder=3)
    b2 = ax_b.bar(x + w / 2, after_vals, width=w, color=C_GREEN, edgecolor=C_BLACK,
                  linewidth=0.75, hatch="///", label=r"After $W_3$ ($\{W_1, W_2, W_3\}$, $Q=3$)", zorder=3)

    for i, (bar, val) in enumerate(zip(b1, before_vals)):
        ax_b.text(bar.get_x() + bar.get_width() / 2, val + 0.16, f"{val}", ha="center", va="bottom",
                  fontsize=8.2, fontweight="bold", color=C_RED if (i == 1 and val == 0) else C_BLACK)
    for i, (bar, val) in enumerate(zip(b2, after_vals)):
        ax_b.text(bar.get_x() + bar.get_width() / 2, val + 0.16, f"{val}", ha="center", va="bottom",
                  fontsize=8.2, fontweight="bold", color=C_GREEN if (i == 1 and val == 3) else C_BLACK)

    ax_b.axhline(3.0, color=C_GREEN, linestyle="--", linewidth=1.2, zorder=2)
    ax_b.text(1.0, 4.35, r"Certified $Q(L)=3$", ha="center", va="bottom", fontsize=7.9, fontweight="bold", color=C_GREEN,
              bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor=C_GREEN, linewidth=0.85), zorder=5)
    ax_b.annotate(
        "", xy=(1.0, 3.06), xytext=(1.0, 4.28),
        arrowprops=dict(arrowstyle="->", color=C_GREEN, lw=1.0), zorder=4
    )
    ax_b.annotate(
        "", xy=(0.98, 2.92), xytext=(1 - w / 2, 0.55),
        arrowprops=dict(arrowstyle="-|>", mutation_scale=10, color=C_GREEN, lw=1.35, connectionstyle="arc3,rad=-0.20"),
        zorder=5
    )

    ax_b.set_xticks(x)
    ax_b.set_xticklabels(faults, fontsize=8.2)
    ax_b.get_xticklabels()[1].set_color(C_RED)
    ax_b.get_xticklabels()[1].set_fontweight("bold")
    ax_b.set_ylim(0, 7.5)
    ax_b.set_yticks(range(0, 8, 1))
    ax_b.set_ylabel("Surviving prefix length $M_F(L)$")
    ax_b.legend(loc="upper left", frameon=True, facecolor="white", edgecolor=C_BLACK, framealpha=1.0, fontsize=7.4)

    fig.subplots_adjust(bottom=0.22, top=0.95, left=0.02, right=0.98)
    # Place (a) and (b) at identical figure-level y-coordinate
    fig.text(0.24, 0.03, "(a)", ha="center", va="bottom", fontsize=9.2, fontweight="bold", color=C_BLACK)
    fig.text(0.75, 0.03, "(b)", ha="center", va="bottom", fontsize=9.2, fontweight="bold", color=C_BLACK)
    save_all_formats(fig, "Fig1_mechanism")
    plt.close(fig)


# =============================================================================
# FIG 2 (Main Text): Three Budget Regimes (r = 1.0, 1.5, 2.0) on 31 Journeys
# Fixes applied per external review:
#   - Dual encoding (color + marker shape) for positive vs negative points
#   - Right panel r = 2.0 mean (+0.01) is positive -> rendered in red square (consistent with legend!)
# =============================================================================
def draw_fig2_budget():
    folds_by_rate = {"2": [], "3": [], "4": []}
    with open(EV / "rail_credit_revision_confirm_folds.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            folds_by_rate[r["rate"]].append(r)

    summary = {}
    with open(EV / "rail_credit_revision_figure_data.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            summary[r["refill_attempts_per_interval"]] = r

    rate_keys = [("2", "1.0"), ("3", "1.5"), ("4", "2.0")]
    positions = np.array([0, 1, 2], dtype=float)
    rng = np.random.default_rng(20261212)

    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(6.77, 3.25), gridspec_kw={"wspace": 0.28})

    for ax in (ax_a, ax_b):
        ax.grid(True, axis="y", color=C_GRID, linestyle="--", linewidth=0.6, alpha=0.85, zorder=0)
        ax.axhline(0.0, color=C_BLACK, linestyle="-", linewidth=0.95, zorder=2)

    # --- Panel (a): Coverage difference (pp) ---
    for idx, (rk, rlbl) in enumerate(rate_keys):
        vals = np.array([float(r["delta_pp"]) for r in folds_by_rate[rk]])
        s = summary[rlbl]
        mean_v = float(s["difference_pp"])
        lo_v = float(s["lower_95_pp"])
        hi_v = float(s["upper_95_pp"])

        jitter = rng.uniform(-0.14, 0.14, size=len(vals))
        pos_mask = vals >= 0
        # Dual encoding: blue upward triangles for >= 0, red downward triangles for < 0
        ax_a.scatter(positions[idx] - 0.14 + jitter[pos_mask] * 0.65, vals[pos_mask],
                     s=22, marker="^", color=C_BLUE, alpha=0.55, edgecolors="none", zorder=3)
        ax_a.scatter(positions[idx] - 0.14 + jitter[~pos_mask] * 0.65, vals[~pos_mask],
                     s=22, marker="v", color=C_RED, alpha=0.55, edgecolors="none", zorder=3)

        main_col = C_BLUE if mean_v >= 0 else C_RED
        main_mkr = "o" if mean_v >= 0 else "D"
        ax_a.errorbar(
            [positions[idx] + 0.14], [mean_v],
            yerr=[[mean_v - lo_v], [hi_v - mean_v]],
            fmt=main_mkr, color=main_col, markerfacecolor=main_col, markeredgecolor=C_BLACK,
            markeredgewidth=0.8, markersize=6.2, elinewidth=1.6, capsize=4.0, capthick=1.4, zorder=5
        )
        sign = "+" if mean_v > 0 else "−"
        ax_a.text(positions[idx] + 0.23, mean_v, f"{sign}{abs(mean_v):.2f}",
                  va="center", ha="left", fontsize=8.0, fontweight="bold", color=main_col)

    ax_a.set_xticks(positions)
    ax_a.set_xticklabels(["1.0", "1.5", "2.0"])
    ax_a.set_xlim(-0.48, 2.72)
    ax_a.set_ylim(-12.5, 6.8)
    ax_a.set_yticks(range(-12, 7, 3))
    ax_a.set_xlabel("Credit refill $r$ (attempts per interval)")
    ax_a.set_ylabel("Coverage difference (percentage points)")

    h_a = [
        plt.Line2D([0], [0], marker="o", color=C_BLUE, markeredgecolor=C_BLACK, lw=1.4, markersize=5.8, label="Positive mean (±95% CI)"),
        plt.Line2D([0], [0], marker="D", color=C_RED, markeredgecolor=C_BLACK, lw=1.4, markersize=5.5, label="Negative mean (±95% CI)"),
        plt.Line2D([0], [0], marker="^", color="none", markerfacecolor=C_BLUE, alpha=0.75, markersize=5.2, label="Journey gain ($\\Delta \\geq 0$)"),
        plt.Line2D([0], [0], marker="v", color="none", markerfacecolor=C_RED, alpha=0.75, markersize=5.2, label="Journey loss ($\\Delta < 0$)"),
    ]
    ax_a.legend(handles=h_a, loc="upper right", frameon=True, facecolor="white", edgecolor=C_BLACK, framealpha=1.0, fontsize=7.0)
    ax_a.text(0.5, -0.22, "(a)", transform=ax_a.transAxes, ha="center", va="top", fontsize=9.2, fontweight="bold", color=C_BLACK)

    # --- Panel (b): Attempt difference per journey ---
    for idx, (rk, rlbl) in enumerate(rate_keys):
        vals = np.array([float(r["proposed_attempts"]) - float(r["baseline_attempts"]) for r in folds_by_rate[rk]])
        mean_v = float(summary[rlbl]["attempt_difference_per_journey"])
        jitter = rng.uniform(-0.14, 0.14, size=len(vals))

        pos_mask = vals > 0
        # Dual encoding: orange upward triangles for higher spend (>0), green downward triangles for lower/equal (<=0)
        ax_b.scatter(positions[idx] - 0.14 + jitter[pos_mask] * 0.65, vals[pos_mask],
                     s=22, marker="^", color=C_ORANGE, alpha=0.60, edgecolors="none", zorder=3)
        ax_b.scatter(positions[idx] - 0.14 + jitter[~pos_mask] * 0.65, vals[~pos_mask],
                     s=22, marker="v", color=C_GREEN, alpha=0.60, edgecolors="none", zorder=3)

        q25, q75 = np.percentile(vals, [25, 75])
        ax_b.plot([positions[idx] + 0.14, positions[idx] + 0.14], [q25, q75], color=C_BLACK, linewidth=1.5, zorder=4)
        # All three means (+2.33, +6.06, +0.01) are strictly positive -> unified red square!
        mean_col = C_RED if mean_v > 0 else C_GREEN
        ax_b.plot(positions[idx] + 0.14, mean_v, marker="s", markersize=6.4,
                  markerfacecolor=mean_col, markeredgecolor=C_BLACK, markeredgewidth=0.85, zorder=5)
        y_txt = mean_v + 3.2 if abs(mean_v) < 0.8 else mean_v
        ax_b.text(positions[idx] + 0.23, y_txt, f"+{mean_v:.2f}",
                  va="center", ha="left", fontsize=8.0, fontweight="bold", color=mean_col)

    ax_b.set_xticks(positions)
    ax_b.set_xticklabels(["1.0", "1.5", "2.0"])
    ax_b.set_xlim(-0.48, 2.72)
    ax_b.set_ylim(-30, 42)
    ax_b.set_yticks(range(-30, 45, 10))
    ax_b.set_xlabel("Credit refill $r$ (attempts per interval)")
    ax_b.set_ylabel("Attempt difference per journey")

    h_b = [
        plt.Line2D([0], [0], marker="s", color="none", markerfacecolor=C_RED, markeredgecolor=C_BLACK, markersize=5.8, label="Mean diff. > 0 (bar: IQR)"),
        plt.Line2D([0], [0], marker="^", color="none", markerfacecolor=C_ORANGE, alpha=0.8, markersize=5.2, label="Higher spend ($\\Delta > 0$)"),
        plt.Line2D([0], [0], marker="v", color="none", markerfacecolor=C_GREEN, alpha=0.8, markersize=5.2, label="Lower/equal spend ($\\Delta \\leq 0$)"),
    ]
    ax_b.legend(handles=h_b, loc="upper left", frameon=True, facecolor="white", edgecolor=C_BLACK, framealpha=1.0, fontsize=7.0)
    ax_b.text(0.5, -0.22, "(b)", transform=ax_b.transAxes, ha="center", va="top", fontsize=9.2, fontweight="bold", color=C_BLACK)

    fig.subplots_adjust(bottom=0.21, top=0.95, left=0.09, right=0.98)
    save_all_formats(fig, "Fig2_budget_regimes")
    plt.close(fig)


# =============================================================================
# SUPPLEMENTARY FIG S1: Positive-Slack Deadline Trade-off (Unified Window Rule)
# Authoritative source: review_JCTE_20261212_Gemini/figure2_positive_slack.csv
# Fixes:
#   - Guard 0 s is strictly silent (0 attempts, 0% coverage), matching Section 4.3
#   - Red annotation arrow points unambiguously to the three-interval pair
#     (273.63, 31.02%) -> (251.25, 26.30%), completely separated from 60 s selective
# =============================================================================
def draw_figs1_tradeoff():
    data = {}
    with open(REV / "figure2_positive_slack.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data[r["policy"]] = (float(r["attempts"]), float(r["coverage_pct"]))

    order = ["guard0", "guard30", "blocks", "guard60", "immediate"]
    full_x = [data[f"triggered_{k}"][0] for k in order]
    full_y = [data[f"triggered_{k}"][1] for k in order]
    sel_x = [data[f"selective_{k}"][0] for k in order]
    sel_y = [data[f"selective_{k}"][1] for k in order]
    mix_x, mix_y = data["mixture"]

    fig, ax = plt.subplots(figsize=(6.4, 3.35))
    ax.grid(True, color=C_GRID, linestyle="--", linewidth=0.6, alpha=0.85, zorder=0)

    ax.plot(full_x, full_y, color=C_BLUE, linestyle="-", linewidth=1.6, marker="o", markersize=6.0,
            markerfacecolor=C_BLUE, markeredgecolor=C_BLACK, markeredgewidth=0.6,
            label="Full-capacity triggering", zorder=3)
    ax.plot(sel_x, sel_y, color=C_RED, linestyle="--", linewidth=1.6, marker="^", markersize=6.4,
            markerfacecolor=C_RED, markeredgecolor=C_BLACK, markeredgewidth=0.6,
            label="Interval-based selective pruning", zorder=4)

    # Pairing lines between full and selective operating points
    for idx, (fx, fy, sx, sy) in enumerate(zip(full_x, full_y, sel_x, sel_y)):
        if order[idx] == "blocks":
            ax.plot([sx, fx], [sy, fy], color=C_RED, linestyle="-", linewidth=1.6, alpha=0.9, zorder=4)
        else:
            ax.plot([sx, fx], [sy, fy], color=C_BLACK, linestyle=":", linewidth=0.9, alpha=0.7, zorder=2)

    # Leave-one-journey-out mixture matched ONLY to the three-interval selective sender
    ax.scatter([mix_x], [mix_y], color=C_GREEN, marker="D", s=64, edgecolor=C_BLACK, linewidth=0.9,
               label="LOJO mixture for 3-interval selective (252.01, 28.27%)", zorder=5)

    # Exact, unambiguous annotations strictly in clean whitespace
    # 0 s guard at (0, 0) — label placed cleanly below the line
    ax.annotate("0 s guard\n(silent: 0, 0%)", xy=(5.0, 0.2), xytext=(135, 3.2),
                fontsize=7.8, color=C_BLACK, ha="center", va="center",
                arrowprops=dict(arrowstyle="->", color="#444444", lw=0.85), zorder=6)

    # 30 s guard — label placed cleanly above-left
    ax.annotate("30 s guard", xy=(194.5, 21.5), xytext=(118, 28.5),
                fontsize=7.8, color=C_BLACK, ha="center", va="center",
                arrowprops=dict(arrowstyle="->", color="#444444", lw=0.85), zorder=6)

    # Three-interval pair:
    #   (1) Full point (273.63, 31.02%) pointed cleanly from above-left
    #   (2) Selective point (251.25, 26.30%) pointed cleanly from below-right with −4.71 pp box
    ax.annotate("Three-interval full\n(273.6, 31.0%)",
                xy=(272.0, 31.6), xytext=(180, 41.5),
                fontsize=7.6, fontweight="bold", color=C_BLUE, ha="center", va="center",
                arrowprops=dict(arrowstyle="->", color=C_BLUE, lw=0.95), zorder=6)

    ax.annotate("Three-interval selective\n(251.2, 26.3%; −4.71 pp vs. full)",
                xy=(251.5, 25.5), xytext=(415, 14.5),
                fontsize=7.7, fontweight="bold", color=C_RED, ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor=C_RED, linewidth=0.85),
                arrowprops=dict(arrowstyle="->", color=C_RED, lw=1.1, connectionstyle="arc3,rad=-0.10"), zorder=6)

    # 60 s guard: pointed clearly from upper-right whitespace to (293.60, 33.32%)
    ax.annotate("60 s guard\nfull (293.6, 33.3%)\nsel. (274.5, 30.1%)",
                xy=(295.0, 34.0), xytext=(375, 49.5),
                fontsize=7.5, color=C_BLACK, ha="center", va="center",
                arrowprops=dict(arrowstyle="->", color="#444444", lw=0.85), zorder=6)

    # Every interval — label placed cleanly above the line
    ax.annotate("Every interval\n(586.3, 54.7%)", xy=(581.0, 54.8), xytext=(455, 55.2),
                fontsize=7.8, color=C_BLACK, ha="center", va="center",
                arrowprops=dict(arrowstyle="->", color="#444444", lw=0.85), zorder=6)

    ax.set_xlabel("Checkpoint attempts per journey (no cross-interval credit bank)")
    ax.set_ylabel("Timely coverage at 120 s (%)")
    ax.set_xlim(-25, 625)
    ax.set_ylim(-3, 61)
    ax.set_xticks(range(0, 650, 100))
    ax.set_yticks(range(0, 65, 10))
    ax.legend(loc="upper left", frameon=True, facecolor="white", edgecolor=C_BLACK, framealpha=1.0, fontsize=7.5)

    fig.tight_layout()
    save_all_formats(fig, "FigS1_deadline_tradeoff")
    plt.close(fig)


if __name__ == "__main__":
    draw_fig1()
    draw_fig2_budget()
    draw_figs1_tradeoff()
