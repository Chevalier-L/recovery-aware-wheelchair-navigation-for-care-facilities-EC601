"""Render the two saved perception checks for the Poster."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from validate_saved import HERE, PHASE, ROOT, read


def render(output):
    direction = {r["channel"]: float(r["net_J_gain_vs_C20"])
                 for r in read(PHASE / "phase1_aggregate.csv") if r["context"] == "B"
                 and r["row_kind"] == "level" and r["policy"] == "OBSERVATION_RULE"}
    overlap = {(r["duration_condition"], r["accuracy"]): float(r["net_J_gain_vs_C20"])
               for r in read(PHASE / "phase2_overlap.csv") if r["context"] == "F"
               and r["row_kind"] == "level" and r["policy"] == "OBSERVATION_RULE"}
    with plt.rc_context({"pdf.fonttype": 42, "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False}):
        fig, axes = plt.subplots(1, 2, figsize=(9.7, 4.4), sharey=True, layout="constrained")
        fig.suptitle("Observation value depends on more than accuracy", fontsize=15, fontweight="bold")
        for ax in axes:
            ax.grid(axis="y", alpha=.19)
            ax.set_axisbelow(True)
            ax.set_ylim(0, 7.4)
        axes[0].set_title("Different errors at the same 70% accuracy", loc="left", fontsize=10.6)
        axes[0].set_ylabel("Reference J net gain vs Fixed Recovery")
        bars = axes[0].bar(["Direction +", "Symmetric", "Direction −"],
                           [direction[k] for k in ("Q_plus", "Q_symmetric", "Q_minus")],
                           color=["#007b73", "#5a7180", "#ad4d27"], width=.57)
        axes[0].bar_label(bars, fmt="%.2f", padding=3)
        axes[0].set_xlabel("Over-cap detour route")
        axes[1].set_title("Short and medium durations overlap", loc="left", fontsize=10.6)
        for offset, condition, color in ((-.16, "original", "#007b73"), (.16, "overlap", "#ad4d27")):
            bars = axes[1].bar([offset, 1 + offset], [overlap[condition, x] for x in ("0.7", "0.9")],
                               width=.29, label=condition.capitalize(), color=color)
            axes[1].bar_label(bars, fmt="%.2f", padding=3)
        axes[1].set_xticks((0, 1), ("70%", "90%"))
        axes[1].set_xlabel("Label accuracy on the tight-deadline route")
        axes[1].legend(frameon=False, loc="upper right")
        fig.savefig(output / "perception_limits.png", dpi=240, facecolor="white")
        fig.savefig(output / "perception_limits.pdf", metadata={"CreationDate": None}, facecolor="white")
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "perception")
    out = parser.parse_args().output.resolve()
    if out.exists() or (out.is_relative_to(ROOT) and not out.is_relative_to(HERE)):
        parser.error("Choose a fresh path in this freeze folder or outside the repository.")
    out.mkdir()
    render(out)


if __name__ == "__main__":
    main()
