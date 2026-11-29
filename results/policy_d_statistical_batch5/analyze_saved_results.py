"""Read-only analysis of saved Policy D experiments; never imports the simulator.

Run in the project .venv with --output NEW_DIRECTORY for an independent replay.
"""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from math import ceil, inf, isclose
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm

SEED = 6011990
RESAMPLES = 1000
SCENARIOS = ("acceptable_reroute", "over_limit_reroute", "no_alternative")
POLICIES = ("A", "B", "C", "C-feasible", "B-tuned", "C-tuned", "D-lite", "D")
COMPARATORS = ("D-lite", "B-tuned", "C-tuned", "C-feasible")
METRICS = ("delay_s", "requests", "unresolved_rate", "J")
FROZEN = "43c4f1f59bf6bbbaa6204153b42babd1e848e111bcd74762ecbb1ad39794cd36"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def write_csv(path, records):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def number(value):
    return json.loads(value)  # Preserve int/float representation for fingerprints.


def load_dataset(root, folder, label, expected_seed, expected_count, artifact):
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["frozen_sha256"] == FROZEN
    assert manifest["source_sha256"] == artifact["selection_source_sha256"]
    assert manifest["case_signatures"] == artifact["case_signatures"]
    assert manifest["frozen_configuration"] == artifact
    assert manifest["policy_settings"] == artifact["settings"]
    assert manifest["dataset"]["seed"] == expected_seed
    assert manifest["dataset"]["count_per_scenario"] == expected_count
    assert manifest["dataset"]["deadline_s"] == 240
    assert manifest["dataset"]["speed_m_per_s"] == 0.5
    expected_model = json.loads(canonical(artifact["development"]["true_model"]))
    if label == "M1":
        expected_model["natural_weights"] = [0.7, 0.2, 0.1]
    elif label == "M2":
        expected_model["natural_weights"] = [0.1, 0.2, 0.7]
    elif label == "M3":
        expected_model["response_components"] = [[a * 1.5, b * 1.5] for a, b in expected_model["response_components"]]
    elif label == "M4":
        expected_model["success_probability"] = 0.7
    elif label.startswith("S"):
        cell = int(label[1:]) - 1
        d_scale, r_scale = (0.5, 1, 1.5)[cell // 3], (0.5, 1, 1.5)[cell % 3]
        expected_model["natural_components"] = [[a * d_scale, b * d_scale] for a, b in expected_model["natural_components"]]
        expected_model["response_components"] = [[a * r_scale, b * r_scale] for a, b in expected_model["response_components"]]
    assert manifest["dataset"]["true_model"] == expected_model
    assert manifest["dataset"]["role"] == ("held_out" if label == "Primary" else "mismatch" if label.startswith("M") else "sensitivity")
    assert [s["id"] for s in manifest["scenarios"]] == list(SCENARIOS)
    with (folder / "episodes.csv").open(newline="") as stream:
        records = list(csv.DictReader(stream))
    groups = defaultdict(dict)
    for r in records:
        key = (r["scenario_id"], r["episode_id"])
        assert r["policy"] not in groups[key]
        groups[key][r["policy"]] = r
    assert len(records) == expected_count * 3 * 8
    assert len(groups) == expected_count * 3
    arrays, pair_records, payload, semantic_checks = [], [], [], 0
    fallback_counts, schedule_counts = {}, {}
    for scenario in SCENARIOS:
        ids = sorted(identifier for sid, identifier in groups if sid == scenario)
        assert len(ids) == expected_count
        scenario_data = np.empty((expected_count, 8, 4))
        episodes, scenario_pairs = [], []
        schedules, fallback = Counter(), 0
        for i, identifier in enumerate(ids):
            pair = groups[(scenario, identifier)]
            assert set(pair) == set(POLICIES)
            a = pair["A"]
            episode = dict(identifier=identifier, original_route=json.loads(a["original_route"]),
                           natural_duration=number(a["natural_duration_s"]),
                           intervention_delay=number(a["intervention_delay_s"]),
                           intervention_succeeds=a["intervention_succeeds"] == "True",
                           deadline=number(a["deadline_s"]), speed=number(a["speed_m_per_s"]),
                           wait_threshold=number(a["wait_threshold_s"]), delta_t_max=number(a["delta_t_max_s"]))
            episodes.append(episode)
            shared = ("natural_duration_s", "intervention_delay_s", "intervention_succeeds",
                      "deadline_s", "speed_m_per_s", "original_route")
            assert len({tuple(r[k] for k in shared) for r in pair.values()}) == 1
            for p, policy in enumerate(POLICIES):
                r = pair[policy]
                unresolved = r["unresolved"] == "True"
                arrival = None if r["arrival_time_s"] == "" else float(r["arrival_time_s"])
                assert unresolved == (arrival is None)
                baseline = float(r["original_distance_m"]) / float(r["speed_m_per_s"])
                delay = float(r["resident_delay_s"])
                assert arrival is None or arrival <= 240
                assert isclose(delay, max(0, (240 if unresolved else arrival) - baseline), abs_tol=1e-9)
                events = json.loads(r["events"])
                requests = int(r["assistance_requests"])
                assert requests in (0, 1)
                assert requests == sum(e["kind"] == "assistance_request" for e in events)
                assert sum(e["kind"] == "resident_status" for e in events) == 1
                assert [e["time"] for e in events] == sorted(e["time"] for e in events)
                scenario_data[i, p] = (delay, requests, int(unresolved), delay + 30 * requests + 240 * unresolved)
                # Independent algebraic validation of already-saved timer outcomes.
                # No new episode object, optimizer, or simulator execution occurs.
                if policy in ("D", "D-lite") and not json.loads(r["fallback_events"]):
                    schedule = json.loads(r["selected_schedule"])
                    assert schedule is not None
                    h = inf if schedule["t_help"] is None else schedule["t_help"]
                    reroute = inf if schedule["t_reroute"] is None else schedule["t_reroute"]
                    x = ceil(episode["natural_duration"])
                    y = ceil(episode["intervention_delay"]) if episode["intervention_succeeds"] else inf
                    clear = min(x, h + y)
                    predicted = clear + baseline if clear <= reroute else reroute + float(r["selected_distance_m"]) / episode["speed"]
                    assert requests == int(x > h and h < reroute)
                    assert unresolved == (predicted > 240)
                    if not unresolved:
                        assert isclose(predicted, arrival, abs_tol=1e-9)
                    semantic_checks += 1
            if pair["D"]["selected_schedule"] == pair["D-lite"]["selected_schedule"]:
                assert pair["D"]["events"] == pair["D-lite"]["events"]
            schedules[pair["D"]["selected_schedule"]] += 1
            fallback += bool(json.loads(pair["D"]["fallback_events"]))
            scenario_pairs.append(pair)
        arrays.append(scenario_data)
        pair_records.append(scenario_pairs)
        payload.append([scenario, episodes])
        fallback_counts[scenario] = fallback
        schedule_counts[scenario] = dict(schedules)
    assert sha256(canonical(payload).encode()).hexdigest() == manifest["dataset"]["fingerprint"]
    with (folder / "summary.csv").open(newline="") as stream:
        summaries = list(csv.DictReader(stream))
    assert len(summaries) == 24
    for r in summaries:
        data = arrays[SCENARIOS.index(r["scenario_id"])][:, POLICIES.index(r["policy"])]
        for k, field in enumerate(("mean_resident_delay_s", "mean_assistance_requests", "unresolved_episode_rate", "selection_objective")):
            assert isclose(data[:, k].mean(), float(r[field]), abs_tol=1e-9)
        assert int(r["unresolved_count"]) == data[:, 2].sum()
    return dict(label=label, folder=str(folder.relative_to(root)), manifest=manifest, arrays=arrays,
                pairs=pair_records, semantic_checks=semantic_checks, fallback=fallback_counts, schedules=schedule_counts)


def bootstrap(data, stream):
    rng = np.random.default_rng(stream)
    points, replicates = [], []
    for case in data:
        indices = rng.integers(0, len(case), size=(RESAMPLES, len(case)))
        # One selection includes every policy and every metric for each episode.
        replicates.append(case[indices].mean(axis=1))
        points.append(case.mean(axis=0))
    points.append(np.stack(points).mean(axis=0))
    replicates.append(np.stack(replicates).mean(axis=0))
    return points, replicates


def analyze(dataset, stream):
    points, replicates = bootstrap(dataset["arrays"], stream)
    comparisons, break_even, metrics = [], [], []
    d = POLICIES.index("D")
    for scope, point, boot in zip((*SCENARIOS, "overall"), points, replicates):
        pair_list = [pair for group in dataset["pairs"] for pair in group] if scope == "overall" else dataset["pairs"][SCENARIOS.index(scope)]
        n = len(pair_list)
        for p, policy in enumerate(POLICIES):
            unresolved_count = sum(pair[policy]["unresolved"] == "True" for pair in pair_list)
            metrics.append(dict(dataset=dataset["label"], scenario=scope, policy=policy, episodes=n,
                                delay_s=point[p, 0], requests=point[p, 1], unresolved_count=unresolved_count,
                                unresolved_rate=point[p, 2], J=point[p, 3]))
        for comparator in COMPARATORS:
            c = POLICIES.index(comparator)
            delta = point[d] - point[c]
            boot_delta = boot[:, d] - boot[:, c]
            low, high = np.quantile(boot_delta, [0.025, 0.975], axis=0, method="linear")
            per_episode = np.vstack([case[:, d] - case[:, c] for case in dataset["arrays"]]) if scope == "overall" else dataset["arrays"][SCENARIOS.index(scope)][:, d] - dataset["arrays"][SCENARIOS.index(scope)][:, c]
            wins = int((per_episode[:, 0] < 0).sum())
            losses = int((per_episode[:, 0] > 0).sum())
            ties = int((per_episode[:, 0] == 0).sum())
            discordant_d = int((per_episode[:, 2] > 0).sum())
            discordant_c = int((per_episode[:, 2] < 0).sum())
            assert wins + losses + ties == n
            for k, metric in enumerate(METRICS):
                comparisons.append(dict(dataset=dataset["label"], scenario=scope, comparator=comparator,
                                        metric=metric, episodes=n, estimate=float(delta[k]),
                                        ci_low=float(low[k]), ci_high=float(high[k]),
                                        delay_wins=wins, delay_losses=losses, exact_delay_ties=ties,
                                        d_only_unresolved=discordant_d, comparator_only_unresolved=discordant_c))
            a, b = float(delta[0] + 240 * delta[2]), float(delta[1])
            if abs(b) < 1e-12:
                threshold = None
                rule = "all_nonnegative_lambda" if a < -1e-12 else "none_nonnegative_lambda" if a > 1e-12 else "tie_all_lambda"
            else:
                threshold = -a / b
                if b < 0:
                    rule = "lambda_above_threshold" if threshold >= 0 else "all_nonnegative_lambda"
                else:
                    rule = "lambda_below_threshold" if threshold > 0 else "none_nonnegative_lambda"
            break_even.append(dict(dataset=dataset["label"], scenario=scope, comparator=comparator,
                                   delta_delay_s=float(delta[0]), delta_requests=b,
                                   delta_unresolved_rate=float(delta[2]), mu=240,
                                   intercept_with_mu=a, lambda_star=threshold, preference_rule=rule,
                                   J_difference_at_lambda30=float(delta[3]),
                                   applicable_delay_request_tradeoff=bool(delta[0] > 0 and b < 0 and abs(delta[2]) < 1e-12)))
    return comparisons, break_even, metrics


def plots(output, comparisons, metrics):
    labels = ("Acceptable reroute", "Over-limit reroute", "No alternative", "Overall")
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    for ax, metric, title, scale in zip(axes.flat, METRICS,
            ("Censored delay (s)", "Requests per episode", "Unresolved rate (percentage points)", "J (seconds-equivalent)"), (1, 1, 100, 1)):
        records = [next(r for r in comparisons if r["dataset"] == "Primary" and r["scenario"] == scope and r["comparator"] == "D-lite" and r["metric"] == metric) for scope in (*SCENARIOS, "overall")]
        for y, r in enumerate(records):
            ax.hlines(y, r["ci_low"] * scale, r["ci_high"] * scale, color="#2166ac", linewidth=2)
            ax.plot(r["estimate"] * scale, y, "o", color="#2166ac")
        ax.axvline(0, color="0.5", linestyle="--", linewidth=1)
        ax.set_yticks(range(4), labels)
        ax.invert_yaxis()
        ax.set_xlabel("D minus D-lite")
        ax.set_title(title)
        ax.grid(axis="x", alpha=0.2)
        if metric == "unresolved_rate":
            ax.set_xlim(-0.5, 0.5)
    fig.suptitle("Primary paired differences: descriptive 95% bootstrap intervals")
    fig.supxlabel("1,000 stratified resamples; frozen policies. Zero discordance gives degenerate risk intervals.", fontsize=9)
    fig.savefig(output / "primary_paired_intervals.png", dpi=170)
    plt.close(fig)

    values = np.array([[next(r["estimate"] for r in comparisons if r["dataset"] == f"S{3*i+j+1}" and r["scenario"] == "overall" and r["comparator"] == "D-lite" and r["metric"] == "J") for j in range(3)] for i in range(3)])
    bound = float(np.abs(values).max())
    fig, ax = plt.subplots(figsize=(6.6, 5.1), layout="constrained")
    im = ax.imshow(values, origin="lower", cmap="RdBu_r", norm=TwoSlopeNorm(vmin=-bound, vcenter=0, vmax=bound))
    for i in range(3):
        for j in range(3):
            ax.text(j, i, f"S{3*i+j+1}\n{values[i,j]:+.2f}", ha="center", va="center",
                    color="white" if abs(values[i,j]) > bound * 0.65 else "black", fontsize=12)
    ax.set_xticks(range(3), (0.5, 1.0, 1.5))
    ax.set_yticks(range(3), (0.5, 1.0, 1.5))
    ax.set_xlabel("True caregiver-response duration scale")
    ax.set_ylabel("True natural-blockage duration scale")
    ax.set_title("Overall mean J difference: D minus D-lite\nIndependent samples in every cell")
    fig.colorbar(im, ax=ax, label="Seconds-equivalent; negative favors D under frozen weights")
    fig.savefig(output / "sensitivity_delta_j.png", dpi=170)
    plt.close(fig)
    plot_tradeoff(output, metrics)


def plot_tradeoff(output, metrics):
    labels = ("Acceptable reroute", "Over-limit reroute", "No alternative")
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.4), layout="constrained")
    import textwrap
    for ax, scope, title in zip(axes, SCENARIOS, labels):
        groups = defaultdict(list)
        for r in metrics:
            if r["dataset"] == "Primary" and r["scenario"] == scope:
                groups[(r["requests"], r["delay_s"])].append(r["policy"])
        for (requests, delay), policies in groups.items():
            ax.scatter(requests, delay, color="#2166ac", s=42)
            text = textwrap.fill(", ".join(policies), width=22)
            offset = ((-10, -28) if len(policies) > 2 else (-8, 10)) if requests > 0.85 else (
                (8, -28) if "B-tuned" in policies and len(policies) > 2 else
                (8, 12) if len(policies) > 2 else (8, -18) if policies == ["D"] else (7, 7))
            ax.annotate(text, (requests, delay), xytext=offset, textcoords="offset points",
                        ha="right" if requests > 0.85 else "left", fontsize=9,
                        arrowprops=dict(arrowstyle="-", color="0.5", linewidth=0.6))
        ax.set_xlim(-0.06, 1.36)
        ax.set_ylim(20, 64)
        ax.set_title(title)
        ax.set_xlabel("Mean actionable requests per episode")
        ax.set_ylabel("Mean censored delay (s)")
        ax.grid(alpha=0.2)
    fig.suptitle("Primary delay–assistance tradeoff: all eight policy variants")
    fig.supxlabel("Grouped labels share observed coordinates; decision rules remain distinct. Unresolved counts are reported separately.", fontsize=9)
    fig.savefig(output / "primary_delay_requests.png", dpi=170)
    plt.close(fig)


def main():
    started = perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    if output.exists() and any(p.resolve() != Path(__file__).resolve() for p in output.iterdir()):
        raise FileExistsError("Choose a new statistical output directory")
    artifact_path = root / "results/policy_d_development_seed6010810_batch1/frozen_configuration.json"
    artifact = json.loads(artifact_path.read_text())
    assert sha256(artifact_path.read_bytes()).hexdigest() == FROZEN
    verified = {str(artifact_path.relative_to(root)): FROZEN}
    for path, digest in artifact["selection_source_sha256"].items():
        assert sha256((root / path).read_bytes()).hexdigest() == digest, path
        verified[path] = digest
    dev_root = artifact_path.parent
    dev_manifest = json.loads((dev_root / "development_manifest.json").read_text())
    for name, digest in dev_manifest["artifact_sha256"].items():
        assert sha256((dev_root / name).read_bytes()).hexdigest() == digest, name
        verified[str((dev_root / name).relative_to(root))] = digest
    for name, digest in dev_manifest["input_sha256"].items():
        assert sha256((root / name).read_bytes()).hexdigest() == digest, name
        verified[name] = digest
    assert sha256((root / "docs/POLICY_D_EVALUATION_PLAN.md").read_bytes()).hexdigest() == dev_manifest["evaluation_plan_sha256"]
    development = json.loads((dev_root / "development_episodes.json").read_text())
    payload = [[cell["scenario_id"], cell["episodes"]] for cell in development["cells"]]
    assert sha256(canonical(payload).encode()).hexdigest() == artifact["development"]["fingerprint"]
    for directory in ("policy_d_primary_seed6010820_batch2", "policy_d_mismatch_batch3", "policy_d_sensitivity_batch4"):
        for sidecar in (root / "results" / directory).rglob("checksums.sha256"):
            for line in sidecar.read_text().splitlines():
                digest, name = line.split("  ", 1)
                path = sidecar.parent / name
                assert sha256(path.read_bytes()).hexdigest() == digest, path
                verified[str(path.relative_to(root))] = digest
    inputs = [("Primary", root / "results/policy_d_primary_seed6010820_batch2", 6010820, 50)]
    for prefix, dirname, seed_start, count in (("M", "policy_d_mismatch_batch3", 6010830, 4), ("S", "policy_d_sensitivity_batch4", 6011000, 9)):
        folders = sorted((root / "results" / dirname).glob(f"{prefix}*_seed*"), key=lambda p: int(p.name.split("_")[0][1:]))
        assert len(folders) == count
        inputs.extend((f"{prefix}{i+1}", folder, seed_start + i, 25) for i, folder in enumerate(folders))
    datasets = [load_dataset(root, folder, label, seed, count, artifact) for label, folder, seed, count in inputs]
    assert len(datasets) == 14
    assert sum(sum(len(a) for a in ds["arrays"]) for ds in datasets) == 1125
    assert sum(ds["semantic_checks"] for ds in datasets) == 2250
    # Numerical protocol checks, using constants rather than simulator episodes.
    assert np.quantile([0, 1, 2, 3], 0.25, method="linear") == 0.75
    constant = [np.zeros((2, 8, 4)) for _ in SCENARIOS]
    cp, cb = bootstrap(constant, np.random.SeedSequence(0))
    assert all(not a.any() for a in (*cp, *cb))
    streams = np.random.SeedSequence(SEED).spawn(len(datasets))
    comparisons, break_even, metrics, stream_records = [], [], [], []
    for ds, stream in zip(datasets, streams):
        comp, be, met = analyze(ds, stream)
        comparisons.extend(comp); break_even.extend(be); metrics.extend(met)
        stream_records.append(dict(dataset=ds["label"], seed=ds["manifest"]["dataset"]["seed"],
                                   bootstrap_spawn_key=list(stream.spawn_key), fingerprint=ds["manifest"]["dataset"]["fingerprint"],
                                   episodes=sum(len(a) for a in ds["arrays"]), folder=ds["folder"],
                                   fallback_episode_counts=ds["fallback"], D_schedule_counts=ds["schedules"]))
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "bootstrap_comparisons.csv", comparisons)
    write_csv(output / "break_even.csv", break_even)
    write_csv(output / "policy_metrics.csv", metrics)
    plots(output, comparisons, metrics)
    manifest = dict(stage="Policy D Stage 2C saved-data analysis", resamples=RESAMPLES, master_seed=SEED,
                    rng="NumPy SeedSequence.spawn, one independent PCG64 stream per dataset; ordered strata within stream",
                    percentile_method="linear interpolation, 2.5/97.5 percentiles", strata=list(SCENARIOS),
                    overall_weights=[1 / 3] * 3, policy_order=list(POLICIES), comparators=list(COMPARATORS),
                    difference_convention="D minus comparator", streams=stream_records,
                    frozen_sha256=FROZEN, verified_input_sha256=verified,
                    dataset_fingerprints_recomputed=15, saved_timer_rows_algebraically_checked=2250,
                    episode_generation_calls=0, simulator_calls=0, optimizer_calls=0,
                    bootstrap_interval_rows=len(comparisons), break_even_rows=len(break_even), policy_metric_rows=len(metrics),
                    python_version=platform.python_version(), numpy_version=np.__version__, matplotlib_version=matplotlib.__version__,
                    analysis_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                    analysis_seconds=perf_counter() - started,
                    limitations=["Conditional on frozen development choices, priors, and fixed route cases.",
                                 "Unadjusted descriptive intervals; no multiplicity correction or significance tests.",
                                 "Zero discordance produces degenerate bootstrap risk differences, not risk guarantees.",
                                 "No pairing across independent datasets; no new experiments or algorithm changes."])
    (output / "analysis_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    checksums = {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(output.iterdir())}
    (output / "checksums.sha256").write_text("".join(f"{digest}  {name}\n" for name, digest in checksums.items()))
    print(json.dumps(dict(status="PASS", verified_input_files=len(verified), dataset_count=14,
                          interval_rows=len(comparisons), analysis_seconds=manifest["analysis_seconds"],
                          primary_overall=[r for r in comparisons if r["dataset"] == "Primary" and r["scenario"] == "overall"],
                          break_even_overall=[r for r in break_even if r["scenario"] == "overall" and r["comparator"] == "D-lite"])))


if __name__ == "__main__":
    main()
