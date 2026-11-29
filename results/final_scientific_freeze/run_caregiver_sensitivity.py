"""Evaluate the confirmed nine-cell caregiver sensitivity using saved policy schedules."""
import argparse
import csv
from functools import cache
from itertools import product
from importlib.metadata import version
import json
from math import fsum, inf
from pathlib import Path

from wheelchair_navigation import policy_d as model

from validate_saved import D4, EPS, FINAL, HERE, KEYS, ORACLE, ROOT, check_sums, frontier, near, read, require

CASE = "over_limit_reroute"
SUCCESS = (.7, .9, 1.)
SCALE = (.5, 1., 1.5)
CENTER = (.9, 1.)
RESPONSE_BOUNDS = ((7.5, 22.5), (30, 90), (90, 270))
PRIOR = (1 / 3,) * 3
LABELS = ("Short-like", "Medium-like", "Long-like")
METRICS = (*KEYS[:3], "reroute_probability")
POLICIES_WITH_LABEL = ("CARE", "Bayesian Recovery")


@cache
def response_distribution(scale):
    return model.mixture(tuple(model.discretized_uniform(lo * scale, hi * scale)
                               for lo, hi in RESPONSE_BOUNDS), PRIOR)


@cache
def natural_distribution(accuracy_pct, information):
    if information == "None":
        return model.NATURAL_PRIOR
    bounds = ((5, 15), (30, 90), (90, 270))
    components = tuple(model.discretized_uniform(*pair) for pair in bounds)
    if information.startswith("True "):
        return components[LABELS.index(information.removeprefix("True "))]
    label = LABELS.index(information)
    accuracy = accuracy_pct / 100
    return model.mixture(components, tuple(accuracy if k == label else (1 - accuracy) / 2 for k in range(3)))


@cache
def score(t0, alt, deadline, help_at, natural, success, scale):
    return model.evaluate_schedule(model.Schedule(t_help=help_at), t0, alt, deadline=deadline,
                                   response_pmf=response_distribution(scale), natural_pmf=natural,
                                   success_probability=success)


def write_csv(file, rows):
    with file.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run_grid():
    check_sums(FINAL / "SHA256SUMS", FINAL)
    check_sums(D4 / "checksums.sha256", ROOT)
    base = {(int(r["accuracy_pct"]), r["policy"]): r for r in read(FINAL / "metrics.csv")
            if r["group"] == "frozen_reference" and r["case_id"] == CASE}
    plans = [r for r in read(FINAL / "schedules.csv") if r["group"] == "frozen_reference" and r["case_id"] == CASE]
    require(len(base) == 16 and len(plans) == 28, "Nominal policy or branch inventory changed")
    first = next(iter(base.values()))
    t0, alt, deadline = (float(first["original_s"]), float(first["alternative_s"]), int(first["deadline_s"]))
    require(first["alternative_status"] == "admissible" and alt - t0 > 60 and deadline == 240,
            "Scenario must be the frozen over-cap route")
    require(response_distribution(1.) == model.RESPONSE_PRIOR, "Unscaled response distribution differs from D4")
    rows, branches = [], []
    worst_risk_error = 0.0
    for success, scale in product(SUCCESS, SCALE):
        center = (success, scale) == CENTER
        condition = dict(success_probability=success, response_scale=scale,
                         source="frozen_reference" if center else "exact_fixed_timers")
        cell_branches = {key: [] for key in base}
        response = response_distribution(scale)
        for plan in plans:
            accuracy, policy, info = int(plan["accuracy_pct"]), plan["policy"], plan["information"]
            require(not plan["reroute_at_s"], "Frozen plan contains an ineligible reroute")
            help_at = float(plan["help_at_s"] or "inf")
            natural = natural_distribution(accuracy, info)
            if center:
                values = {name: float(plan[name]) for name in METRICS}
            else:
                result = score(t0, alt, deadline, help_at, natural, success, scale)
                values = dict(zip(METRICS, (result.expected_delay, result.expected_requests,
                                           result.unresolved_probability, result.reroute_probability), strict=True))
            slack = deadline - t0
            # With no reroute, both clearance mechanisms must fail by the last feasible departure.
            risk = model.survival(natural, slack) * (1 if help_at == inf else
                   1 - success + success * model.survival(response, slack - help_at))
            worst_risk_error = max(worst_risk_error, abs(risk - values["unresolved_probability"]))
            require(near(risk, values["unresolved_probability"]), f"Independent risk check failed: {condition}")
            branch = dict(**condition, accuracy_pct=accuracy, policy=policy, information=info,
                          branch_probability=float(plan["branch_probability"]),
                          help_at_s=None if help_at == inf else help_at, reroute_at_s=None, **values)
            branches.append(branch)
            cell_branches[accuracy, policy].append(branch)
        for accuracy in (70, 90):
            group = []
            for (acc, policy), nominal in base.items():
                if acc != accuracy:
                    continue
                entries = cell_branches[acc, policy]
                values = {k: fsum(b[k] * b["branch_probability"] for b in entries) for k in METRICS}
                values["observations"] = float(nominal["observations"])
                values["normalized_delay"] = values["expected_delay_s"] / t0
                values["reference_j"] = (values["expected_delay_s"] + 30 * values["expected_requests"]
                                         + 240 * values["unresolved_probability"])
                values["reference_j_with_observation"] = values["reference_j"] + values["observations"]
                if center:
                    require(all(near(v, nominal[k]) for k, v in values.items()), f"Saved center mismatch: {policy}")
                    values = {k: float(nominal[k]) for k in values}
                require(near(values["expected_requests"], nominal["expected_requests"]),
                        f"Fixed help plans must preserve request frequency: {policy}")
                group.append(dict(**condition, case_id=CASE, original_s=t0, alternative_s=alt, deadline_s=deadline,
                                  accuracy_pct=accuracy, policy=policy, **values))
            vectors = {r["policy"]: tuple(r[k] for k in KEYS) for r in group}
            for dims in (3, 4):
                dominators = frontier(vectors, dims)
                for row in group:
                    privileged = row["policy"] == ORACLE
                    row["privileged"] = privileged
                    row[f"pareto_{dims}d"] = None if privileged else not dominators[row["policy"]]
                    row[f"dominated_by_{dims}d"] = None if privileged else " | ".join(dominators[row["policy"]])
            rows.extend(group)
    require(len(rows) == 144 and len(branches) == 252, "Incomplete nine-cell matrix")
    by_key = {(r["success_probability"], r["response_scale"], r["accuracy_pct"], r["policy"]): r for r in rows}
    inequalities = 0
    for accuracy, policy in base:
        for metric in ("expected_delay_s", "unresolved_probability"):
            for success in SUCCESS:
                values = [by_key[success, scale, accuracy, policy][metric] for scale in SCALE]
                require(all(a <= b + EPS for a, b in zip(values, values[1:])), "Response-time monotonicity")
                inequalities += 2
            for scale in SCALE:
                values = [by_key[success, scale, accuracy, policy][metric] for success in SUCCESS]
                require(all(a >= b - EPS for a, b in zip(values, values[1:])), "Success monotonicity")
                inequalities += 2
    return rows, branches, dict(status="PASS", conditions=9, newly_evaluated_conditions=8, nominal_conditions_reused=1,
                                strategy_rows=len(rows), branch_rows=len(branches), closed_form_risk_checks=len(branches),
                                closed_form_max_abs_error=worst_risk_error, monotonicity_comparisons=inequalities,
                                unique_evaluator_calls=score.cache_info().misses,
                                response_pmf={str(scale): response_distribution(scale) for scale in SCALE})


def draw(rows, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import TwoSlopeNorm

    data = {(r["success_probability"], r["response_scale"], r["accuracy_pct"], r["policy"]): r for r in rows}
    fig, axes = plt.subplots(2, 2, figsize=(9, 6.5), layout="constrained")
    fig.suptitle("Caregiver response changes the trade-off", fontsize=16, fontweight="bold")
    for index, (metric, units, multiplier) in enumerate((
        ("expected_delay_s", "Delay difference (s)", 1), ("unresolved_probability", "Unresolved difference (pp)", 100)
    )):
        def grid(acc):
            return [[multiplier * (data[p, s, acc, "CARE"][metric] - data[p, s, acc, "Fixed Recovery"][metric])
                     for s in SCALE] for p in SUCCESS]
        grids = [grid(acc) for acc in (70, 90)]
        lim = max(abs(x) for g in grids for cells in g for x in cells)
        for col, (axis, values) in enumerate(zip(axes[index], grids, strict=True)):
            im = axis.imshow(values, aspect="auto", cmap="RdBu_r", norm=TwoSlopeNorm(0, -lim, lim))
            axis.set_title(f"{(70, 90)[col]}% label accuracy", loc="left")
            axis.set_xticks(range(3), ["0.5×", "1×", "1.5×"])
            axis.set_yticks(range(3), ["70%", "90%", "100%"] if col == 0 else ["", "", ""])
            if col == 0:
                axis.set_ylabel("Assistance success")
            for y, cells in enumerate(values):
                for x, value in enumerate(cells):
                    axis.text(x, y, f"{value:+.2f}", ha="center", va="center", fontweight="bold",
                              color="white" if abs(value) > .60 * lim else "#172934")
            axis.add_patch(plt.Rectangle((.5, .5), 1, 1, fill=False, linewidth=1.5,
                                         edgecolor="#182832", linestyle=":"))
        fig.colorbar(im, ax=list(axes[index]), label=units, shrink=.9)
    fig.supxlabel("Response-time multiplier · CARE minus Fixed Recovery · Box marks the saved nominal cell", fontsize=9)
    fig.savefig(out / "caregiver_sensitivity.png", dpi=240, facecolor="white")
    fig.savefig(out / "caregiver_sensitivity.pdf", metadata={"CreationDate": None}, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=HERE / "caregiver", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or (output.is_relative_to(ROOT) and not output.is_relative_to(HERE)):
        parser.error("Choose a fresh path in this freeze folder or outside the repository.")
    rows, branches, validation = run_grid()
    output.mkdir()
    write_csv(output / "metrics.csv", rows)
    write_csv(output / "branches.csv", branches)
    pmfs = validation.pop("response_pmf")
    (output / "manifest.json").write_text(json.dumps(dict(
        case_id=CASE, success_grid=SUCCESS, response_multiplier_grid=SCALE,
        unscaled_continuous_response_bounds=RESPONSE_BOUNDS, response_pmfs=pmfs, label_accuracies=(.7, .9),
        policy_mode="frozen onset plans selected under nominal response assumptions, no reoptimization",
        nominal_source="results/final_evaluation_exact/artifacts/metrics.csv",
        oracle_scope="Nominal category-informed timers, privileged reference and excluded from Pareto frontiers",
        matplotlib=version("matplotlib"), validation=validation), indent=2) + "\n")
    draw(rows, output)
    print(json.dumps(validation, indent=2))


if __name__ == "__main__":
    main()
