"""English tables and poster figures for the final exact evaluation."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm


CARE = "CARE"
FIXED = "Fixed Recovery"
BAYES = "Bayesian Recovery"
ORACLE = "Category Oracle"
INK = "#182832"
TEAL = "#007b73"
RUST = "#ad4d27"
BLUE = "#255c91"
GRAY = "#596b77"
STYLE = {
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "pdf.fonttype": 42,
}


def save(fig, output, name):
    metadata = {"Title": name.replace("_", " "), "Creator": "EC601 final exact evaluation"}
    fig.savefig(output / f"{name}.png", dpi=240, metadata=metadata, facecolor="white")
    fig.savefig(output / f"{name}.pdf", metadata={**metadata, "CreationDate": None}, facecolor="white")
    plt.close(fig)


def draw_overall(output, rows):
    policies = [r["policy"] for r in rows if r["accuracy_pct"] == 70]
    data = {(r["accuracy_pct"], r["policy"]): r for r in rows}
    fig, axes = plt.subplots(1, 4, figsize=(13, 4.7), sharey=True, layout="constrained",
                             gridspec_kw={"width_ratios": [1.15, 1, 1, .8]})
    panels = (("expected_delay_s", "Delay (s)", 1), ("expected_requests", "Requests / episode", 1),
              ("unresolved_probability", "Unresolved (%)", 100), ("observations", "Observations / episode", 1))
    for axis, (key, title, scale) in zip(axes, panels, strict=True):
        axis.set_title(title, loc="left", fontweight="bold")
        axis.set_axisbelow(True)
        axis.grid(axis="x", alpha=.20)
        for y, policy in enumerate(policies):
            if policy == ORACLE:
                axis.axhspan(y - .40, y + .40, color="#e9edf1", zorder=0)
            first, second = (data[a, policy][key] * scale for a in (70, 90))
            if abs(first - second) < 1e-9:
                axis.scatter(first, y, color=GRAY, marker="D", s=27, zorder=3)
            else:
                axis.plot((first, second), (y - .12, y + .12), color="#b8c5cc", linewidth=1.1, zorder=2)
                axis.scatter(first, y - .12, color=TEAL, marker="o", s=38, zorder=3)
                axis.scatter(second, y + .12, color=RUST, marker="s", s=37, zorder=3)
    axes[0].set_yticks(range(len(policies)), policies)
    axes[0].invert_yaxis()
    for label in axes[0].get_yticklabels():
        if label.get_text() == CARE:
            label.set_fontweight("bold")
    axes[-1].set_xticks((0, 1))
    axes[-1].set_xlim(-.15, 1.15)
    fig.suptitle("Recovery outcomes across six reference routes", fontsize=16, fontweight="bold")
    handles = [axes[0].scatter([], [], marker=m, color=c, s=35, label=l) for m, c, l in
               (("o", TEAL, "70% accuracy"), ("s", RUST, "90% accuracy"), ("D", GRAY, "Same at both accuracies"))]
    fig.legend(handles=handles, loc="outside lower center", ncols=3, frameon=False, title_fontsize=9,
               title="Equal route weights. Exact model expectations. Gray band marks the privileged oracle.")
    save(fig, output, "figure_1_overall_metrics")


def draw_environment(output, metrics):
    rows = {(r["case_id"], r["policy"]): r for r in metrics
            if r["group"] == "environment" and r["accuracy_pct"] == 70}
    fig, axes = plt.subplots(2, 2, figsize=(9, 6.8), layout="constrained")
    fig.suptitle("Where CARE changes the outcome", fontsize=16, fontweight="bold")
    for row_index, (field, scale, title) in enumerate(
        (("expected_delay_s", 1, "Delay difference (s)"),
         ("unresolved_probability", 100, "Unresolved difference (pp)"))
    ):
        grids, exclusions = [], []
        for deadline in (200, 240):
            pairs = [[(rows[f"route_{t0}_extra_{extra}_h_{deadline}", CARE],
                       rows[f"route_{t0}_extra_{extra}_h_{deadline}", FIXED])
                      for extra in (5, 50, 70)] for t0 in (6, 120, 180)]
            grids.append([[(care[field] - fixed[field]) * scale for care, fixed in pair] for pair in pairs])
            exclusions.append([[not care["reroute_feasible"] for care, _ in pair] for pair in pairs])
        limit = max(abs(value) for grid in grids for cells in grid for value in cells)
        norm = TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit) if limit > 1e-9 else None
        for col, (axis, grid, excluded, deadline) in enumerate(
            zip(axes[row_index], grids, exclusions, (200, 240), strict=True)
        ):
            heat = axis.imshow(grid, cmap="RdBu_r", norm=norm, aspect="auto")
            for y, cells in enumerate(grid):
                for x, value in enumerate(cells):
                    if abs(value) < .005:
                        value = 0.0
                    color = "white" if limit and abs(value) > .57 * limit else INK
                    axis.text(x, y, f"{value:+.2f}" if value else "0.00", ha="center", va="center",
                              color=color, fontsize=10, fontweight="bold")
                    if excluded[y][x]:
                        axis.text(x + .36, y - .34, "×", ha="center", va="center", fontsize=9, color=color)
            axis.set_xticks(range(3), ("+5", "+50", "+70"))
            axis.set_yticks(range(3), ("6", "120", "180") if col == 0 else ("", "", ""))
            axis.set_title(f"Deadline {deadline} s", loc="left", fontsize=11)
            if col == 0:
                axis.set_ylabel("Original route (s)")
        fig.colorbar(heat, ax=list(axes[row_index]), label=title, shrink=.88, pad=.025)
    fig.supxlabel("Extra detour (s)  ·  CARE minus Fixed Recovery at 70% accuracy\n"
                  "Negative values favor CARE.  × means no eligible reroute.", fontsize=9)
    save(fig, output, "figure_2_environment_sensitivity")


def plan_text(row):
    help_at, reroute_at = row["help_at_s"], row["reroute_at_s"]
    steps = []
    if help_at is not None:
        steps.append(f"Request at {help_at:g} s")
    if reroute_at is not None:
        steps.append(f"Reroute at {reroute_at:g} s")
    return " → ".join(steps) if steps else "Wait for clearance"


def draw_scan(output, metrics, schedules):
    data = {(r["extra_detour_s"], r["accuracy_pct"], r["policy"]): r
            for r in metrics if r["group"] == "detour_scan"}
    plans = {r["extra_detour_s"]: plan_text(r) for r in schedules if r["group"] == "detour_scan"
             and r["policy"] == CARE and r["information"] == "Short-like" and r["accuracy_pct"] == 70}
    extras = sorted(plans)
    x = range(len(extras))
    fig, axes = plt.subplots(3, 1, figsize=(10, 7.2), sharex=True, layout="constrained",
                             gridspec_kw={"height_ratios": [1, .90, .72]})
    fig.suptitle("Detour cost changes recovery decisions", fontsize=16, fontweight="bold")
    for axis, field, ylabel, scale in (
        (axes[0], "expected_delay_s", "Delay (s)", 1),
        (axes[1], "unresolved_probability", "Unresolved (%)", 100),
    ):
        for accuracy, policy, name, color, marker, linestyle in (
            (70, FIXED, FIXED, GRAY, "o", "--"),
            (70, CARE, "CARE 70%", TEAL, "o", "-"),
            (90, CARE, "CARE 90%", RUST, "s", "-"),
            (90, BAYES, "Bayesian 90%", BLUE, "D", ":"),
        ):
            axis.plot(x, [data[extra, accuracy, policy][field] * scale for extra in extras],
                      label=name, color=color, marker=marker, markersize=4, linestyle=linestyle)
        axis.set_ylabel(ylabel)
    order = list(dict.fromkeys(plans.values()))
    axes[2].scatter(x, [order.index(plans[extra]) for extra in extras], color=TEAL, s=36)
    axes[2].set_yticks(range(len(order)), order)
    axes[2].set_ylim(-.5, len(order) - .5)
    axes[2].set_title("CARE plan after a Short-like label", loc="left", fontsize=11, fontweight="bold")
    axes[2].set_xticks(list(x), [f"+{value:g}" for value in extras])
    axes[2].set_xlabel("Extra detour (s, equally spaced scan points)")
    for axis in axes:
        axis.set_axisbelow(True)
        axis.grid(axis="y", alpha=.20)
        for boundary in (1.5, 7.5):
            axis.axvline(boundary, color="#a6b2b9", linestyle="--", linewidth=1, zorder=0)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=4, frameon=False, title_fontsize=9,
               title="Original route 120 s. Deadline 240 s. Dividers mark the 10/11 s and 60/61 s transitions.")
    save(fig, output, "figure_3_detour_scan")


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(str(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def overall_table(rows):
    return table(("Policy", "Delay (s)", "Requests", "Unresolved", "Observations", "Normalized delay",
                  "Worst-route unresolved", "Reference J", "J + observation", "4D frontier"),
                 ((r["policy"], f'{r["expected_delay_s"]:.2f}', f'{r["expected_requests"]:.3f}',
                   f'{r["unresolved_probability"]:.3%}', f'{r["observations"]:.0f}',
                   f'{r["normalized_delay"]:.3f}', f'{r["worst_route_unresolved_probability"]:.3%}',
                   f'{r["reference_j"]:.2f}', f'{r["reference_j_with_observation"]:.2f}',
                   "Privileged" if r["privileged"] else "Yes" if r["pareto_4d"] else "No")
                  for r in rows))


def write_report(output: Path, overall, metrics, schedules):
    text = ["# EC601 final evaluation", "",
            "Exact expectations for single-blockage recovery. The overall comparison weights the six frozen D4 "
            "routes equally. Unresolved episodes are retained in deadline-censored delay. Normalized delay is "
            "the mean of the per-route delay-to-original-travel ratios.", "",
            "Reference J uses 30 per request and 240 per unit unresolved probability. The observation column "
            "counts attempts per started episode. J + observation adds one per attempt. The four-dimensional "
            "Pareto frontier uses delay, requests, unresolved probability and observations. Category Oracle "
            "receives the true duration category and is shown as a privileged reference.", "",
            "Always Reroute takes an eligible detour immediately and waits for natural clearance otherwise. "
            "Always Request asks once at onset. Always Wait waits for natural clearance. "
            "Each strategy uses the same deadline and the 60 s additional-detour cap.", ""]
    for accuracy in (70, 90):
        text.extend((f"## Reference routes at {accuracy}% label accuracy", "",
                     overall_table(r for r in overall if r["accuracy_pct"] == accuracy), ""))
    by_case = {(r["case_id"], r["accuracy_pct"], r["policy"]): r for r in metrics}
    environment_summary = []
    for accuracy in (70, 90):
        cases = [r for r in metrics if r["group"] == "environment" and r["policy"] == CARE
                 and r["accuracy_pct"] == accuracy]
        baselines = [by_case[r["case_id"], accuracy, FIXED] for r in cases]
        def count_lower(key):
            return sum(care[key] < fixed[key] - 1e-9 for care, fixed in zip(cases, baselines, strict=True))
        environment_summary.append((f"{accuracy}%", len(cases), count_lower("expected_delay_s"),
                                    count_lower("expected_requests"), count_lower("unresolved_probability"),
                                    sum(r["pareto_4d"] for r in cases)))
    text.extend(("## Summary across the 20 environment conditions", "",
                 "Counts compare CARE with Fixed Recovery. Frontier membership compares all seven ordinary policies.",
                 "", table(("Accuracy", "Conditions", "Lower delay", "Fewer requests", "Lower unresolved",
                            "CARE on 4D frontier"), environment_summary), "",
                 "The three matched-slack conditions share a 60 s recovery budget and a 10 s reroute window. "
                 "The selected timers and raw outcomes match at all three original route lengths. "
                 "Normalized delay varies with the original travel time.", ""))
    text.extend(("## Deadline contrast on the 180 s route with a +50 s detour", "",
                 table(("Deadline (s)", "Accuracy", "Policy", "Delay (s)", "Requests", "Unresolved", "Observations"),
                       ((h, f"{a}%", p, f'{r["expected_delay_s"]:.2f}', f'{r["expected_requests"]:.3f}',
                         f'{r["unresolved_probability"]:.3%}', r["observations"])
                        for h in (200, 240) for a in (70, 90) for p in (FIXED, CARE, BAYES)
                        for r in (by_case[f"route_180_extra_50_h_{h}", a, p],))), ""))
    text.extend(("## Detour scan with a 120 s original route and 240 s deadline", "",
                 table(("Extra detour (s)", "Eligible reroute", "CARE Short-like plan",
                        "CARE − Fixed delay, 70% (s)", "CARE − Fixed delay, 90% (s)",
                        "CARE unresolved, 70%", "CARE unresolved, 90%"),
                       ((f'{r["extra_detour_s"]:g}', "Yes" if r["reroute_feasible"] else "No", plan_text(r),
                         *(f'{by_case[r["case_id"], a, CARE]["expected_delay_s"] - by_case[r["case_id"], a, FIXED]["expected_delay_s"]:+.2f}'
                           for a in (70, 90)),
                         *(f'{by_case[r["case_id"], a, CARE]["unresolved_probability"]:.3%}' for a in (70, 90)))
                        for r in schedules if r["group"] == "detour_scan" and r["policy"] == CARE
                        and r["information"] == "Short-like" and r["accuracy_pct"] == 70)), ""))
    text.extend(("## Figures and data", "",
                 "- [Overall metrics](figure_1_overall_metrics.pdf)",
                 "- [Environmental sensitivity](figure_2_environment_sensitivity.pdf)",
                 "- [Detour scan and plan switches](figure_3_detour_scan.pdf)",
                 "- [Overall CSV](overall.csv), [all condition metrics](metrics.csv), "
                 "[branch schedules](schedules.csv) and [validation](validation.json)",
                 "- [OSCAR v3 Appendix B.7](https://arxiv.org/html/2606.00990v3) "
                 "motivated reporting outcomes across different route conditions.", ""))
    with (output / "RESULTS.md").open("x", encoding="utf-8") as file:
        file.write("\n".join(text))


def render(output, overall, metrics, schedules):
    write_report(output, overall, metrics, schedules)
    with plt.rc_context(STYLE):
        draw_overall(output, overall)
        draw_environment(output, metrics)
        draw_scan(output, metrics, schedules)
