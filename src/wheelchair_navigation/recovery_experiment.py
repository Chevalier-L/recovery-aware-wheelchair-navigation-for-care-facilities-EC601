"""Reproducible synthetic V0.8 pilot on unchanged V0.7 maps and profiles.

Run with python -m wheelchair_navigation.recovery_experiment --output NEW_DIR.
All timing distributions, thresholds, speed, failure probability and deadline
are synthetic assumptions. This experiment provides no physical safety evidence.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, is_dataclass, replace
from datetime import date
from hashlib import sha256
import json
from math import fsum, inf, isfinite
from pathlib import Path
import platform
from random import Random
from types import MappingProxyType

import networkx as nx

from .map_graph import load_indoor_map
from .policy_d import NATURAL_PRIOR, RESPONSE_PRIOR, Schedule, discretized_uniform, mixture
from .recovery import BlockageEpisode, RecoveryEvent, compare_policies, reroute_first_recovery, simulate_episode
from .routing import PROTOTYPE_PROFILES, IndeterminateAccessibilityError, evaluate_route, shortest_accessible_path

ROOT = Path(__file__).resolve().parents[2]
SEED = 60108
NATURAL_MEANS = (10, 60, 180)
INTERVENTION_MEANS = (15, 60, 180)
EPISODES_PER_CELL = 50
WAIT_THRESHOLD = 30
DELTA_T_MAX = 60
SPEED = 0.5
FAILURE_PROBABILITY = 0.10
DEADLINE = 240

SCENARIO_SPECS = (
    dict(id="acceptable_reroute", stratum="acceptable", map="data/assisted_care_map.json",
         overlay=None, start="main_junction", destination="nurse_station", profile="balanced"),
    dict(id="over_limit_reroute", stratum="over_limit", map="data/open_rmf_clinic_l1.json",
         overlay="data/open_rmf_clinic_l1_prototype_overlay.json",
         start="L1_v399", destination="L1_v401", profile="balanced"),
    dict(id="no_alternative", stratum="unavailable", map="data/assisted_care_map.json",
         overlay=None, start="main_junction", destination="accessible_bathroom", profile="balanced"),
)


def verify_scenarios() -> list[dict]:
    """Check declared strata with the actual planners before sampling anything."""
    cases = []
    for spec in SCENARIO_SPECS:
        graph = load_indoor_map(ROOT / spec["map"], overlay=ROOT / spec["overlay"] if spec["overlay"] else None)
        profile = PROTOTYPE_PROFILES[spec["profile"]]
        original = shortest_accessible_path(graph, spec["start"], spec["destination"], profile)
        local = graph.copy()
        local.remove_edge(*original.nodes[:2])
        try:
            alternative = shortest_accessible_path(local, original.nodes[0], original.nodes[-1], profile)
        except IndeterminateAccessibilityError:
            # Missing evidence must not become the "no admissible alternative" stratum.
            raise
        except ValueError:
            alternative = None
        extra_time = None if alternative is None else (alternative.distance - original.distance) / SPEED
        stratum = "unavailable" if alternative is None else "acceptable" if extra_time <= DELTA_T_MAX else "over_limit"
        if stratum != spec["stratum"]:
            raise ValueError(f"{spec['id']}: expected stratum {spec['stratum']}, found {stratum}")
        baseline = original.distance / SPEED
        if not baseline < DEADLINE:
            raise ValueError(f"{spec['id']}: deadline must exceed original baseline travel time")
        scenario = dict(
            spec, original_route=original.nodes, blocked_edge=original.nodes[:2],
            original_distance_m=original.distance, baseline_travel_time_s=baseline,
            alternative_route=alternative.nodes if alternative else None,
            alternative_distance_m=alternative.distance if alternative else None,
            extra_travel_time_s=extra_time,
        )
        cases.append(dict(graph=graph, profile=profile, scenario=scenario))
    return cases


def sample_episodes(scenario: dict, natural_mean: float, intervention_mean: float,
                    rng: Random, *, count: int = EPISODES_PER_CELL, event_model: dict | None = None,
                    deadline: float | None = None, speed: float | None = None,
                    natural_categories: list[int] | None = None) -> tuple[BlockageEpisode, ...]:
    """Draw paired events; optionally append private component indices in episode order.

    The collector must be an empty list and requires an explicit mixture model.
    It never changes the episode type, identifiers, or event RNG consumption.
    """
    if natural_categories is not None:
        if not isinstance(natural_categories, list) or natural_categories:
            raise ValueError("natural_categories must be an empty list")
        if event_model is None:
            raise ValueError("natural_categories requires an explicit event_model")
    episodes = []
    for index in range(count):
        if event_model is None:
            duration = rng.uniform(0.5 * natural_mean, 1.5 * natural_mean)
            response = rng.uniform(0.5 * intervention_mean, 1.5 * intervention_mean)
            succeeds = rng.random() >= FAILURE_PROBABILITY
        else:
            if natural_categories is None:
                duration = _draw_mixture(rng, event_model, "natural")
            else:
                duration, category = _draw_mixture(rng, event_model, "natural", retain_component=True)
                natural_categories.append(category)
            response = _draw_mixture(rng, event_model, "response")
            succeeds = rng.random() < event_model["success_probability"]
        episodes.append(BlockageEpisode(
            identifier=f"{scenario['id']}:D{natural_mean}:R{intervention_mean}:{index:03d}",
            original_route=tuple(scenario["original_route"]), natural_duration=duration,
            intervention_delay=response, intervention_succeeds=succeeds,
            deadline=DEADLINE if deadline is None else deadline,
            speed=SPEED if speed is None else speed, wait_threshold=WAIT_THRESHOLD, delta_t_max=DELTA_T_MAX,
        ))
    return tuple(episodes)


def evaluate_cell(case: dict, episodes: tuple[BlockageEpisode, ...], natural_mean: float,
                  intervention_mean: float, seed: int) -> tuple[list[dict], list[dict]]:
    """Reuse the simulator's paired metrics and retain full per-policy records."""
    comparison = compare_policies(case["graph"], episodes, config=case["profile"], policies=("A", "B", "C"))
    common = dict(seed=seed, scenario_id=case["scenario"]["id"],
                  natural_mean_s=natural_mean, intervention_mean_s=intervention_mean)
    summaries, rows = [], []
    for policy, metrics in comparison.items():
        summaries.append(dict(
            common, policy=policy, episode_count=metrics["episode_count"],
            mean_resident_delay_s=metrics["mean_resident_delay"],
            mean_assistance_requests=metrics["mean_assistance_requests"],
            unresolved_count=metrics["unresolved_count"],
            unresolved_episode_rate=metrics["unresolved_episode_rate"],
        ))
        for outcome in metrics["outcomes"]:
            episode = outcome.episode
            rows.append(dict(
                common, policy=policy, episode_id=episode.identifier,
                natural_duration_s=episode.natural_duration,
                intervention_delay_s=episode.intervention_delay,
                intervention_succeeds=episode.intervention_succeeds,
                arrival_time_s=outcome.arrival_time, resident_delay_s=outcome.resident_delay,
                assistance_requests=outcome.assistance_requests, unresolved=outcome.unresolved,
                delay_censored=outcome.delay_censored, status=outcome.status,
                original_distance_m=outcome.route.distance,
                selected_distance_m=outcome.selected_route.distance,
                selected_route=json.dumps(outcome.selected_route.nodes),
                events=json.dumps([asdict(event) for event in outcome.events], separators=(",", ":")),
            ))
    return summaries, rows


def run_pilot(*, seed: int = SEED) -> tuple[dict, list[dict], list[dict]]:
    """Freeze the manifest, then run the declared small grid in a fixed order."""
    cases = verify_scenarios()
    max_baseline = max(case["scenario"]["baseline_travel_time_s"] for case in cases)
    inputs = sorted({path for spec in SCENARIO_SPECS for path in (spec["map"], spec["overlay"]) if path})
    sources = [f"src/wheelchair_navigation/{name}.py" for name in
               ("recovery_experiment", "recovery", "routing", "map_graph", "data_semantics", "provenance")]
    profiles = {}
    for case in cases:
        profile = case["profile"]
        profiles[profile.name] = dict(
            asdict(profile), unknown_data_policy=profile.unknown_data_policy.value,
            untraversable_surfaces=sorted(profile.untraversable_surfaces),
        )
    manifest = dict(
        synthetic=True,
        settings=dict(seed=seed, natural_means_s=list(NATURAL_MEANS),
                      intervention_means_s=list(INTERVENTION_MEANS),
                      distribution="Independent Uniform(0.5 * mean, 1.5 * mean) for D and R",
                      episodes_per_cell=EPISODES_PER_CELL, wait_threshold_s=WAIT_THRESHOLD,
                      delta_t_max_s=DELTA_T_MAX, speed_m_per_s=SPEED,
                      failure_probability=FAILURE_PROBABILITY, deadline_s=DEADLINE,
                      recovery_check_interval_s=1, planning_time_s=0),
        deadline_justification=(
            f"Fixed at {DEADLINE} s before sampling: maximum original baseline is {max_baseline:.9g} s, "
            f"leaving at least {DEADLINE - max_baseline:.9g} s for recovery. The finite window permits "
            "censoring because sampled blockage durations can reach 270 s. Not tuned to outcomes."
        ),
        draw_order="Scenario order below, then D mean, R mean, episode index; draw D, R, success each time",
        scenarios=[case["scenario"] for case in cases], profiles=profiles,
        input_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in inputs},
        source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in sources},
        python_version=platform.python_version(), networkx_version=nx.__version__,
        metric_notes="Mean delay includes censored episodes; unresolved rate is a proportion. No weighted score.",
        limitations=["All pilot settings and accessibility overlays are synthetic, not observed response data.",
                     "One selected case per stratum; differences across strata also reflect map and route differences.",
                     "50 paired episodes per cell; no population or physical safety claim.",
                     "Independent per-episode assistance; no shared caregiver queue or resource contention.",
                     "Main grid only: no additional failure-probability or deadline sensitivity checks in Step 3B."],
    )
    rng = Random(seed)
    summaries, rows = [], []
    for case in cases:
        for natural_mean in NATURAL_MEANS:
            for intervention_mean in INTERVENTION_MEANS:
                episodes = sample_episodes(case["scenario"], natural_mean, intervention_mean,
                                           rng, count=EPISODES_PER_CELL)
                cell_summary, cell_rows = evaluate_cell(case, episodes, natural_mean, intervention_mean, seed)
                summaries.extend(cell_summary)
                rows.extend(cell_rows)
    return manifest, summaries, rows


def write_outputs(output: Path, manifest: dict, summaries: list[dict], rows: list[dict]) -> None:
    """Write tables, provenance, and three heatmaps without overwriting a run."""
    output.mkdir(parents=True, exist_ok=False)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    for filename, records in (("summary.csv", summaries), ("episodes.csv", rows)):
        with (output / filename).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    write_plots(output, manifest, summaries)


def write_plots(output: Path, manifest: dict, summaries: list[dict]) -> None:
    """One common color scale per metric, with D/R means as the heatmap axes."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    settings = manifest["settings"]
    d_means, r_means = settings["natural_means_s"], settings["intervention_means_s"]
    metrics = (("mean_resident_delay_s", "Mean resident delay incl. censored (s)", "delay.png", 1),
               ("mean_assistance_requests", "Mean actionable requests per episode", "requests.png", 1),
               ("unresolved_episode_rate", "Unresolved episodes (%)", "unresolved.png", 100))
    for metric, title, filename, scale in metrics:
        maximum = max(row[metric] * scale for row in summaries) or 1
        fig, axes = plt.subplots(3, 3, figsize=(10.5, 9), layout="constrained")
        for i, scenario in enumerate(manifest["scenarios"]):
            for j, policy in enumerate(("A", "B", "C")):
                ax = axes[i, j]
                cells = {(r["natural_mean_s"], r["intervention_mean_s"]): r[metric] * scale
                         for r in summaries if r["scenario_id"] == scenario["id"] and r["policy"] == policy}
                values = [[cells[d, r] for r in r_means] for d in d_means]
                im = ax.imshow(values, origin="lower", vmin=0, vmax=maximum, cmap="viridis", aspect="auto")
                ax.set_xticks(range(len(r_means)), r_means)
                ax.set_yticks(range(len(d_means)), d_means)
                ax.set_title(f"{scenario['stratum'].replace('_', ' ')} — Policy {policy}", fontsize=10)
                for y, row in enumerate(values):
                    for x, value in enumerate(row):
                        label = f"{value:.2f}" if filename == "requests.png" else f"{value:.1f}"
                        ax.text(x, y, label, ha="center", va="center",
                                color="white" if value < maximum * 0.5 else "black")
        fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.8, label=title)
        fig.supxlabel("Caregiver intervention delay mean R (s)")
        fig.supylabel("Natural blockage duration mean D (s)")
        fig.suptitle(f"Synthetic V0.8 pilot — {title}\n"
                     f"n={settings['episodes_per_cell']}/cell, seed={settings['seed']}, H={settings['deadline_s']} s")
        fig.savefig(output / filename, dpi=140)
        plt.close(fig)


# Opt-in evaluation infrastructure. The historical pilot and CLI above are unchanged.
DEFAULT_EVENT_MODEL = dict(
    natural_components=((5, 15), (30, 90), (90, 270)), natural_weights=(1 / 3,) * 3,
    response_components=((7.5, 22.5), (30, 90), (90, 270)), response_weights=(1 / 3,) * 3,
    success_probability=0.9,
)


def posterior_natural_model(observation: str | None, *, prior, assumed_confusion) -> dict:
    """Condition the fixed natural-duration components on a public observation.

    Matrix rows are true categories and columns are observed labels, both ordered
    Short, Medium, Long. Labels are Short-like, Medium-like, and Long-like.
    None or Unknown discards the observation under noninformative missingness;
    its likelihood is None because this interface supplies no missingness model.
    A zero-likelihood label also returns the prior, with a distinct status.
    In either fallback, posterior_weights contains the prior, not an inferred
    Bayesian posterior. No event realization or true observation model is used.
    """
    labels = ("Short-like", "Medium-like", "Long-like")
    if observation is not None and (not isinstance(observation, str)
                                    or observation not in (*labels, "Unknown")):
        raise ValueError("observation must be Short-like, Medium-like, Long-like, Unknown, or None")
    try:
        prior = tuple(prior)
    except TypeError as error:
        raise ValueError("prior must contain three category probabilities") from error
    if len(prior) != 3:
        raise ValueError("prior must contain three category probabilities")
    try:
        assumed_confusion = tuple(tuple(row) for row in assumed_confusion)
    except TypeError as error:
        raise ValueError("assumed_confusion must have three true-category rows and three observation columns") from error
    if len(assumed_confusion) != 3 or any(len(row) != 3 for row in assumed_confusion):
        raise ValueError("assumed_confusion must have three true-category rows and three observation columns")
    for name, vectors in (("prior", (prior,)), ("assumed_confusion", assumed_confusion)):
        for probabilities in vectors:
            try:
                valid = (all(isfinite(p) and p >= 0 for p in probabilities)
                         and abs(fsum(probabilities) - 1) <= 1e-12)
            except (TypeError, ValueError, OverflowError):
                valid = False
            if not valid:
                raise ValueError(f"{name} probabilities must be finite, nonnegative, and sum to one per row")

    weights, likelihood, status = prior, None, "missing_prior"
    if observation is not None and observation != "Unknown":
        column = labels.index(observation)
        masses = tuple(p * row[column] for p, row in zip(prior, assumed_confusion))
        likelihood = fsum(masses)
        if likelihood == 0:
            status = "impossible_observation_prior"
        else:
            weights = tuple(mass / likelihood for mass in masses)
            status = "posterior"
    components = tuple(discretized_uniform(a, b) for a, b in ((5, 15), (30, 90), (90, 270)))
    return dict(posterior_weights=weights, natural_pmf=mixture(components, weights),
                observation_likelihood=likelihood, status=status)


def _json(value):
    # Loaded provenance contains immutable mappings, dataclasses, and dates.
    def encode(item):
        if is_dataclass(item):
            return asdict(item)
        if isinstance(item, date):
            return item.isoformat()
        return dict(item)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, default=encode)


def _draw_mixture(rng, model, prefix, *, retain_component=False):
    """Optionally retain the generating index with exactly the same weighted draw."""
    if retain_component:
        index = rng.choices(range(len(model[f"{prefix}_components"])),
                            weights=model[f"{prefix}_weights"], k=1)[0]
        return rng.uniform(*model[f"{prefix}_components"][index]), index
    component = rng.choices(model[f"{prefix}_components"], weights=model[f"{prefix}_weights"], k=1)[0]
    return rng.uniform(*component)


def _validate_event_model(model):
    for prefix in ("natural", "response"):
        components, weights = model[f"{prefix}_components"], model[f"{prefix}_weights"]
        if (not components or len(components) != len(weights)
                or any(not isfinite(w) or w < 0 for w in weights) or abs(fsum(weights) - 1) > 1e-12
                or any(not (isfinite(a) and isfinite(b) and 0 <= a <= b) for a, b in components)):
            raise ValueError("invalid event mixture")
    if not isfinite(model["success_probability"]) or not 0 <= model["success_probability"] <= 1:
        raise ValueError("invalid event success probability")


def _validate_observation_spec(spec, model, event_seed):
    """Validate the TRUE channel: rows Short/Medium/Long, columns their -like labels."""
    required = {"true_confusion", "observation_seed", "missingness_seed", "missing_probability"}
    if not isinstance(spec, dict) or set(spec) != required:
        raise ValueError("observation_spec requires exactly true_confusion, observation_seed, "
                         "missingness_seed, and missing_probability")
    if tuple(tuple(c) for c in model["natural_components"]) != ((5, 15), (30, 90), (90, 270)):
        raise ValueError("observation natural_components must be (5,15), (30,90), (90,270) in that order")
    try:
        matrix = tuple(tuple(row) for row in spec["true_confusion"])
    except TypeError as error:
        raise ValueError("true_confusion requires three true-category rows and three observation columns") from error
    if len(matrix) != 3 or any(len(row) != 3 for row in matrix):
        raise ValueError("true_confusion requires three true-category rows and three observation columns")
    for row in matrix:
        try:
            valid = (all(isfinite(p) and p >= 0 for p in row) and abs(fsum(row) - 1) <= 1e-12)
        except (TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            raise ValueError("true_confusion probabilities must be finite, nonnegative, and sum to one per row")
    missing = spec["missing_probability"]
    try:
        valid = not isinstance(missing, bool) and isfinite(missing) and 0 <= missing <= 1
    except (TypeError, ValueError, OverflowError):
        valid = False
    if not valid:
        raise ValueError("missing_probability must be finite and in [0, 1]")
    seeds = (spec["observation_seed"], spec["missingness_seed"])
    if any(not isinstance(s, int) or isinstance(s, bool) or s < 0 for s in seeds):
        raise ValueError("observation and missingness seeds must be nonnegative integers")
    # Random uses the absolute value of integer seeds; reject matching streams.
    if len({abs(event_seed), *seeds}) != 3:
        raise ValueError("event, observation, and missingness seeds must be distinct")
    return dict(true_confusion=tuple(tuple(float(p) for p in row) for row in matrix),
                observation_seed=seeds[0], missingness_seed=seeds[1], missing_probability=float(missing))


def sample_dataset(cases, *, role, seed, count, condition_id="primary", true_model=None,
                   deadline=DEADLINE, speed=SPEED, observation_spec=None):
    """Generate paired realizations, optionally adding separate synthetic observations.

    observation_spec supplies true_confusion, observation_seed, missingness_seed,
    and missing_probability. Observation seeds must be distinct nonnegative ints,
    also distinct from abs(seed). No assumed policy model is accepted.
    Only public_observations may be exposed downstream; this dataset also holds
    private events, categories, underlying labels, and true-model provenance.
    """
    if role not in ("development", "held_out", "mismatch", "sensitivity"):
        raise ValueError("unknown dataset role")
    if not isinstance(seed, int) or isinstance(seed, bool) or not isinstance(count, int) or count <= 0:
        raise ValueError("integer seed and positive episode count required")
    model = json.loads(_json(DEFAULT_EVENT_MODEL if true_model is None else true_model))
    _validate_event_model(model)
    spec = None if observation_spec is None else _validate_observation_spec(observation_spec, model, seed)
    rng, cells = Random(seed), []
    if spec is not None:
        observation_rng, missingness_rng = Random(spec["observation_seed"]), Random(spec["missingness_seed"])
        labels = ("Short-like", "Medium-like", "Long-like")
        private_observations, public_observations = [], []
    for case in cases:
        categories = None if spec is None else []
        episodes = sample_episodes(case["scenario"], 0, 0, rng, count=count,
                                   event_model=model, deadline=deadline, speed=speed,
                                   natural_categories=categories)
        episodes = tuple(replace(e, identifier=f"{condition_id}:{case['scenario']['id']}:{i:04d}")
                         for i, e in enumerate(episodes))
        cells.append(dict(case=case, episodes=episodes))
        if spec is not None:
            for episode, category in zip(episodes, categories, strict=True):
                underlying = observation_rng.choices(labels, weights=spec["true_confusion"][category], k=1)[0]
                missing = missingness_rng.random() < spec["missing_probability"]
                private_observations.append(dict(episode_id=episode.identifier, true_category=category,
                                                 underlying_label=underlying))
                public_observations.append(dict(episode_id=episode.identifier,
                                                observed_label="Unknown" if missing else underlying,
                                                available=not missing, observed_at_s=0, source="synthetic"))
    if not cells or len({cell["case"]["scenario"]["id"] for cell in cells}) != len(cells):
        raise ValueError("nonempty, distinct observable scenarios required")
    fingerprint = sha256(_json([[cell["case"]["scenario"]["id"], [asdict(e) for e in cell["episodes"]]]
                               for cell in cells]).encode()).hexdigest()
    dataset = dict(role=role, seed=seed, condition_id=condition_id, true_model=model,
                   fingerprint=fingerprint, count_per_scenario=count, deadline_s=deadline,
                   speed_m_per_s=speed, cells=tuple(cells))
    if spec is not None:
        provenance = dict(spec, schema="synthetic_observations_v1", synthetic=True,
                          category_order=("Short", "Medium", "Long"), observation_labels=labels,
                          missingness_mechanism="independent_bernoulli")
        private, public = tuple(private_observations), tuple(public_observations)
        observation_fingerprint = sha256(_json(dict(provenance=provenance, private=private, public=public))
                                        .encode()).hexdigest()
        study_fingerprint = sha256(_json(dict(episode_fingerprint=fingerprint,
                                              observation_fingerprint=observation_fingerprint)).encode()).hexdigest()
        dataset.update(private_observations=private, public_observations=public,
                       observation_provenance=provenance, observation_fingerprint=observation_fingerprint,
                       study_fingerprint=study_fingerprint)
    return dataset


def tuning_grids(*, waiting_times=None, detour_limits=None, decision_epochs=None,
                 deadline=DEADLINE, decision_interval=10):
    """Canonical, deduplicated finite grids; None in a timer means never."""
    if not isinstance(decision_interval, int) or isinstance(decision_interval, bool) or decision_interval <= 0:
        raise ValueError("positive integer decision interval required")
    if not isfinite(deadline) or deadline <= 0:
        raise ValueError("positive deadline required")
    epochs = tuple(range(0, int(deadline) + (deadline % 1 > 0), decision_interval))
    # T=H means no request, since the simulator never requests at the deadline.
    waits = tuple(sorted(set((*epochs, deadline) if waiting_times is None else waiting_times)))
    timers = tuple(sorted(set(epochs if decision_epochs is None else decision_epochs)))
    limits = tuple(sorted(set(range(0, 61, 10) if detour_limits is None else detour_limits)))
    if (not waits or not limits or any(t not in (*epochs, deadline) for t in waits)
            or any(t not in epochs for t in timers)):
        raise ValueError("waiting times and timers must use declared decision epochs")
    if any(not isfinite(limit) or limit < 0 for limit in limits):
        raise ValueError("nonnegative finite detour limits required")
    schedules = [(None, None), *((h, None) for h in timers), *((None, r) for r in timers),
                 *((h, r) for h in timers for r in timers if h < r)]
    return {
        "B-tuned": tuple(dict(policy="B-tuned", wait_threshold=t) for t in waits),
        "C-tuned": tuple(dict(policy="C-tuned", wait_threshold=t, delta_t_max=limit)
                         for t in waits for limit in limits),
        "D-lite": tuple(dict(policy="D-lite", t_help=h, t_reroute=r) for h, r in schedules),
    }


def simulate_variant(case, episode, variant, *, common_detour_cap=60, decision_interval=10, d_options=None):
    """Evaluation wrappers inspect route facts only; recovery remains in one simulator."""
    policy, graph, profile = variant["policy"], case["graph"], case["profile"]
    if not isfinite(common_detour_cap) or common_detour_cap < 0:
        raise ValueError("common detour cap must be finite and nonnegative")
    if policy in ("A", "B", "C"):
        return simulate_episode(graph, episode, policy, config=profile)
    if policy == "B-tuned":
        return simulate_episode(graph, replace(episode, wait_threshold=variant["wait_threshold"]), "B", config=profile)
    if policy in ("C-feasible", "C-tuned"):
        threshold = variant.get("delta_t_max", episode.delta_t_max)
        changed = replace(episode, wait_threshold=variant.get("wait_threshold", episode.wait_threshold),
                          delta_t_max=min(common_detour_cap, threshold))
        route = evaluate_route(graph, episode.original_route, profile)
        alternative, _, _ = reroute_first_recovery(graph, route, config=profile, speed=episode.speed,
                                                   delta_t_max=changed.delta_t_max)
        if alternative is not None and alternative.distance / episode.speed > episode.deadline:
            outcome = simulate_episode(graph, changed, "B", config=profile)
            event = RecoveryEvent(0, "evaluation_constraint", "BLOCKED", detail="deadline_infeasible; fallback=B")
            return replace(outcome, events=outcome.events[:2] + (event,) + outcome.events[2:])
        return simulate_episode(graph, changed, "C", config=profile)
    if policy == "D-lite":
        schedule = Schedule(*(inf if variant[key] is None else variant[key] for key in ("t_help", "t_reroute")))
        return simulate_episode(graph, episode, "D-lite", config=profile, fixed_schedule=schedule,
                                policy_d_options=dict(common_detour_cap=common_detour_cap,
                                                      decision_interval=decision_interval))
    if policy == "D":
        options = dict(d_options or {}, common_detour_cap=common_detour_cap, decision_interval=decision_interval)
        return simulate_episode(graph, episode, "D", config=profile, policy_d_options=options)
    raise ValueError(f"unknown evaluation policy {policy}")


C20_REFERENCE = "C20_REFERENCE"
OBSERVATION_RULE = "OBSERVATION_RULE"
OBSERVATION_BAYES_D = "OBSERVATION_BAYES_D"
TRUE_CATEGORY_ORACLE = "TRUE_CATEGORY_ORACLE"


def select_observation_recovery(policy, observation, *, original_time, alternative_time=None,
                                alternative_status="unavailable", deadline=240, common_detour_cap=60,
                                decision_interval=10, prior=None, assumed_confusion=None):
    """Select from public information only; Bayesian onset optimization stays in D.

    The fixed rule is Stage A-informed and Stage C-frozen. C20_REFERENCE retains
    its literal help-at-20 fallback and normal termination semantics; the known-
    label rule additionally disables help that cannot permit on-time arrival.
    This selector accepts neither episode records nor privileged oracle inputs.
    """
    if policy not in (C20_REFERENCE, OBSERVATION_RULE, OBSERVATION_BAYES_D):
        raise ValueError("unknown ordinary research policy")
    if observation is not None and (not isinstance(observation, str) or observation not in (
            "Short-like", "Medium-like", "Long-like", "Unknown")):
        raise ValueError("observation must be a public label or Unknown/None")
    if not isinstance(decision_interval, int) or isinstance(decision_interval, bool) or decision_interval != 10:
        raise ValueError("research comparators require the existing 10-second decision grid")
    if (not isfinite(original_time) or original_time <= 0 or not isfinite(deadline)
            or deadline < original_time or not isfinite(common_detour_cap) or common_detour_cap < 0):
        raise ValueError("invalid route time, deadline, or detour cap")
    if alternative_status not in ("admissible", "unavailable", "indeterminate"):
        raise ValueError("alternative status must explicitly describe accessibility")
    if alternative_status == "admissible" and (
            alternative_time is None or not isfinite(alternative_time) or alternative_time <= 0):
        raise ValueError("an admissible alternative requires a positive finite travel time")
    allowed = (alternative_status == "admissible" and alternative_time - original_time <= common_detour_cap
               and alternative_time <= deadline)
    selection = dict(policy=policy, executor="D-lite", schedule=None, natural_pmf=None,
                     posterior_weights=None, observation_likelihood=None, adapter_status="observation_ignored",
                     assumed_model=None, privileged=False)
    if policy == OBSERVATION_BAYES_D:
        if prior is None or assumed_confusion is None:
            raise ValueError("Bayesian recovery requires an explicit prior and assumed_confusion")
        prior = tuple(prior)
        assumed_confusion = tuple(tuple(row) for row in assumed_confusion)
        posterior = posterior_natural_model(observation, prior=prior, assumed_confusion=assumed_confusion)
        selection.update(executor="D", natural_pmf=posterior["natural_pmf"],
                         posterior_weights=posterior["posterior_weights"],
                         observation_likelihood=posterior["observation_likelihood"],
                         adapter_status=posterior["status"],
                         assumed_model=dict(prior=prior, assumed_confusion=assumed_confusion))
        return selection
    reference = Schedule(t_reroute=0) if allowed else Schedule(20)
    if policy == C20_REFERENCE or observation in (None, "Unknown"):
        selection["schedule"] = reference
        if policy == OBSERVATION_RULE:
            selection["adapter_status"] = "missing_c20"
    elif allowed:
        reroute = (max(t for t in (0, 10, 20) if t < deadline and t + alternative_time <= deadline)
                   if observation == "Short-like" and alternative_time - original_time > 10 else 0)
        selection.update(schedule=Schedule(t_reroute=reroute), adapter_status="fixed_rule")
    else:
        help_time = {"Short-like": 20, "Medium-like": 90, "Long-like": 0}[observation]
        selection.update(schedule=Schedule(help_time) if help_time + original_time <= deadline else Schedule(),
                         adapter_status="fixed_rule")
    return selection


def select_true_category_oracle(true_category):
    """Privileged research model only: never accepts an event realization."""
    if not isinstance(true_category, int) or isinstance(true_category, bool) or true_category not in range(3):
        raise ValueError("true category must be an integer index 0, 1, or 2")
    pmf = discretized_uniform(*((5, 15), (30, 90), (90, 270))[true_category])
    return dict(policy=TRUE_CATEGORY_ORACLE, executor="D", schedule=None, natural_pmf=pmf,
                posterior_weights=None, observation_likelihood=None, adapter_status="privileged_category_model",
                assumed_model=dict(component_pmf=pmf), privileged=True)


def _public_recovery_observation(record, episode_id):
    """Accept the D2 public projection, never a dataset or a private record."""
    fields = {"episode_id", "observed_label", "available", "observed_at_s", "source"}
    if not isinstance(record, dict) or set(record) != fields:
        raise ValueError("public observation must contain only the D2 public fields")
    if (record["episode_id"] != episode_id or record["observed_label"] not in (
            "Short-like", "Medium-like", "Long-like", "Unknown")
            or type(record["available"]) is not bool
            or record["available"] != (record["observed_label"] != "Unknown")
            or record["observed_at_s"] != 0 or record["source"] != "synthetic"):
        raise ValueError("public observation must match this episode and describe synthetic onset information")
    return dict(record)


def _observation_route_facts(graph, original_route, *, profile, speed, deadline):
    """Project observable route facts using the unchanged accessibility planner."""
    if not isfinite(speed) or speed <= 0:
        raise ValueError("speed must be positive and finite")
    route = evaluate_route(graph, original_route, profile)
    if route.availability_status == "indeterminate":
        raise IndeterminateAccessibilityError("Original route has unknown wheelchair availability")
    if route.generalized_cost is None:
        raise ValueError("Original route is not admissible under the selected profile")
    local = graph.copy()
    local.remove_edge(*route.nodes[:2])
    alternative_time = None
    try:
        alternative = shortest_accessible_path(local, route.nodes[0], route.nodes[-1], profile)
        alternative_time, status = alternative.distance / speed, "admissible"
    except IndeterminateAccessibilityError:
        status = "indeterminate"
    except ValueError:
        status = "unavailable"
    return dict(original_time=route.distance / speed, alternative_time=alternative_time,
                alternative_status=status, deadline=deadline)


def _public_route_provenance(outcome):
    """Immutable replay metadata copied from this execution, never a second route search.

    This completed-episode archive is not a policy input. A playback consumer must
    reveal committed geometry only at commit_event_index, even for same-time events.
    """
    index = next((i for i, e in enumerate(outcome.events) if e.kind == "reroute_started"), None)
    route = outcome.selected_route if index is not None else None
    return MappingProxyType(dict(episode_id=outcome.episode.identifier,
        original_nodes=tuple(outcome.route.nodes), original_distance=outcome.route.distance,
        blocked_edge=tuple(outcome.route.nodes[:2]), speed=outcome.episode.speed,
        committed_nodes=None if route is None else tuple(route.nodes),
        committed_distance=None if route is None else route.distance,
        commit_event_index=index, commit_time=None if index is None else outcome.events[index].time))


def _execute_observation_recovery(case, episode, selection, observation, *, common_detour_cap,
                                  decision_interval, request_cost, unresolved_cost, response_pmf,
                                  success_probability, study_fingerprint, include_route_provenance=False):
    """Trusted simulator bridge; return retrospective records without private episode fields."""
    if not isinstance(decision_interval, int) or isinstance(decision_interval, bool) or decision_interval != 10:
        raise ValueError("research comparators require the existing 10-second decision grid")
    if study_fingerprint is not None and not isinstance(study_fingerprint, str):
        raise ValueError("study_fingerprint must be a public string reference or None")
    if not isinstance(include_route_provenance, bool):
        raise ValueError("include_route_provenance must be Boolean")
    options = dict(common_detour_cap=common_detour_cap, decision_interval=decision_interval)
    if selection["executor"] == "D":
        options.update(natural_pmf=selection["natural_pmf"], response_pmf=response_pmf,
                       success_probability=success_probability, request_cost=request_cost, unresolved_cost=unresolved_cost)
    model_reference = dict(assumed_model=selection["assumed_model"], response_pmf=response_pmf,
                           success_probability=success_probability, request_cost=request_cost,
                           unresolved_cost=unresolved_cost, common_detour_cap=common_detour_cap,
                           decision_interval=decision_interval)
    fingerprint = sha256(_json(model_reference).encode()).hexdigest()
    outcome = simulate_episode(case["graph"], episode, selection["executor"], config=case["profile"],
                               fixed_schedule=selection["schedule"], policy_d_options=options)
    schedule = outcome.fixed_schedule
    if outcome.policy_d_result is not None and outcome.policy_d_result.evaluation is not None:
        schedule = outcome.policy_d_result.evaluation.schedule
    schedule_record = None if schedule is None else {
        key: None if value == inf else value for key, value in asdict(schedule).items()}
    # Observed ticks remain public; unrounded sampled event times do not.
    events = tuple(dict(time=e.time, kind=e.kind, state=e.state, detail=e.detail) for e in outcome.events)
    record = dict(policy=selection["policy"], executor=outcome.policy, privileged=selection["privileged"],
                study_fingerprint=study_fingerprint, episode_id=episode.identifier, public_observation=observation,
                assumed_model_fingerprint=fingerprint, adapter_status=selection["adapter_status"],
                posterior_weights=selection["posterior_weights"], observation_likelihood=selection["observation_likelihood"],
                selected_schedule=schedule_record, events=events,
                fallback_events=tuple(e for e in events if e["kind"] == "model_mismatch_fallback"),
                arrival_time=outcome.arrival_time, resident_delay=outcome.resident_delay,
                assistance_requests=outcome.assistance_requests, unresolved=outcome.unresolved, status=outcome.status)
    if include_route_provenance:
        record["route_provenance"] = _public_route_provenance(outcome)
    return record


def simulate_observation_recovery(case, episode, policy, *, public_observation, prior=None, assumed_confusion=None,
                                   common_detour_cap=60, decision_interval=10, request_cost=30, unresolved_cost=240,
                                   response_pmf=RESPONSE_PRIOR, success_probability=0.9, study_fingerprint=None,
                                   include_route_provenance=False):
    """Execute a public selection; optionally archive immutable route provenance for replay.

    The default historical record schema is unchanged. Route provenance is copied
    from the actual outcome and is never passed to the ordinary policy selector.
    """
    observation = _public_recovery_observation(public_observation, episode.identifier)
    facts = _observation_route_facts(case["graph"], episode.original_route, profile=case["profile"],
                                    speed=episode.speed, deadline=episode.deadline)
    selection = select_observation_recovery(policy, observation["observed_label"], **facts,
        common_detour_cap=common_detour_cap, decision_interval=decision_interval,
        prior=prior, assumed_confusion=assumed_confusion)
    return _execute_observation_recovery(case, episode, selection, observation,
        common_detour_cap=common_detour_cap, decision_interval=decision_interval,
        request_cost=request_cost, unresolved_cost=unresolved_cost, response_pmf=response_pmf,
        success_probability=success_probability, study_fingerprint=study_fingerprint,
        include_route_provenance=include_route_provenance)


def simulate_true_category_oracle(case, episode, *, true_category, public_observation, common_detour_cap=60,
                                  decision_interval=10, request_cost=30, unresolved_cost=240,
                                  response_pmf=RESPONSE_PRIOR, success_probability=0.9, study_fingerprint=None):
    """Privileged experiment-only bridge; only the category reaches oracle model construction."""
    observation = _public_recovery_observation(public_observation, episode.identifier)
    selection = select_true_category_oracle(true_category)
    return _execute_observation_recovery(case, episode, selection, observation,
        common_detour_cap=common_detour_cap, decision_interval=decision_interval,
        request_cost=request_cost, unresolved_cost=unresolved_cost, response_pmf=response_pmf,
        success_probability=success_probability, study_fingerprint=study_fingerprint)


def _metrics(outcomes, settings):
    count = len(outcomes)
    delay = fsum(o.resident_delay for o in outcomes) / count
    requests = fsum(o.assistance_requests for o in outcomes) / count
    unresolved = sum(o.unresolved for o in outcomes) / count
    return dict(episode_count=count, mean_resident_delay_s=delay, mean_assistance_requests=requests,
                unresolved_episode_rate=unresolved, unresolved_count=sum(o.unresolved for o in outcomes),
                selection_objective=delay + settings["request_cost"] * requests + settings["unresolved_cost"] * unresolved)


def _case_signature(case):
    profile = asdict(case["profile"])
    profile["untraversable_surfaces"] = sorted(profile["untraversable_surfaces"])
    return sha256(_json(dict(graph=nx.node_link_data(case["graph"], edges="edges"), profile=profile,
                             route=case["scenario"]["original_route"])).encode()).hexdigest()


def _simulate_settings(settings):
    return {key: settings[key] for key in ("common_detour_cap", "decision_interval", "d_options")}


def _source_hashes():
    paths = [f"src/wheelchair_navigation/{name}.py" for name in (
        "recovery_experiment", "recovery", "policy_d", "routing", "map_graph", "data_semantics", "provenance")]
    return {path: sha256((ROOT / path).read_bytes()).hexdigest() for path in paths}


def select_and_freeze(development, *, waiting_times=None, detour_limits=None, decision_epochs=None,
                      decision_interval=10, common_detour_cap=60, request_cost=30,
                      unresolved_cost=240, d_options=None):
    """Development-only empirical selection per observable route, then immutable JSON."""
    if development["role"] != "development":
        raise ValueError("selection requires development episodes, never held-out results")
    if any(not isfinite(v) or v < 0 for v in (request_cost, unresolved_cost, common_detour_cap)):
        raise ValueError("nonnegative finite costs and common cap required")
    options = dict(natural_pmf=NATURAL_PRIOR, response_pmf=RESPONSE_PRIOR, success_probability=0.9)
    options.update(d_options or {})
    if set(options) - {"natural_pmf", "response_pmf", "success_probability", "tolerance"}:
        raise ValueError("D model options must not override common constraints or preferences")
    options.update(request_cost=request_cost, unresolved_cost=unresolved_cost)
    settings = dict(common_detour_cap=common_detour_cap, decision_interval=decision_interval,
                    request_cost=request_cost, unresolved_cost=unresolved_cost, d_options=options)
    deadlines = {e.deadline for cell in development["cells"] for e in cell["episodes"]}
    if len(deadlines) != 1:
        raise ValueError("declare a common development deadline before selecting grids")
    grids = tuning_grids(waiting_times=waiting_times, detour_limits=detour_limits, decision_epochs=decision_epochs,
                         deadline=deadlines.pop(), decision_interval=decision_interval)
    selected = {}
    for cell in development["cells"]:
        scenario = cell["case"]["scenario"]["id"]
        selected[scenario] = {}
        for family, variants in grids.items():
            scored = []
            for variant in variants:
                outcomes = [simulate_variant(cell["case"], e, variant, **_simulate_settings(settings))
                            for e in cell["episodes"]]
                scored.append(dict(configuration=variant, metrics=_metrics(outcomes, settings)))
            for metric in ("selection_objective", "unresolved_episode_rate", "mean_assistance_requests", "mean_resident_delay_s"):
                minimum = min(s["metrics"][metric] for s in scored)
                scored = [s for s in scored if s["metrics"][metric] <= minimum + 1e-10]
            def order(item):
                config = item["configuration"]
                if family == "D-lite":
                    h, r = config["t_help"], config["t_reroute"]
                    return (int(h is not None) + int(r is not None), inf if h is None else h, inf if r is None else r)
                return (config["wait_threshold"], config.get("delta_t_max", 0))
            selected[scenario][family] = min(scored, key=order)
    return _json(dict(version=1, development={k: development[k] for k in (
                          "role", "seed", "condition_id", "fingerprint", "true_model", "count_per_scenario",
                          "deadline_s", "speed_m_per_s")}, selection_source_sha256=_source_hashes(),
                      settings=settings, tuning_scope="observable_scenario", grids=grids,
                      search_sizes={key: len(value) for key, value in grids.items()}, selected=selected,
                      case_signatures={cell["case"]["scenario"]["id"]: _case_signature(cell["case"])
                                       for cell in development["cells"]}))


def evaluate_frozen(dataset, frozen):
    """Evaluate fixed configurations only; true event models never enter policy options."""
    artifact = json.loads(frozen)
    if (dataset["role"] not in ("held_out", "mismatch", "sensitivity")
            or dataset["seed"] == artifact["development"]["seed"]):
        raise ValueError("held-out evaluation requires independent data and seed")
    settings, summaries, rows = artifact["settings"], [], []
    for cell in dataset["cells"]:
        case, episodes = cell["case"], cell["episodes"]
        scenario_id = case["scenario"]["id"]
        if artifact["case_signatures"].get(scenario_id) != _case_signature(case):
            raise ValueError("evaluation route/profile differs from frozen observable scenario")
        variants = [dict(policy=policy) for policy in ("A", "B", "C", "C-feasible")]
        variants += [artifact["selected"][scenario_id][family]["configuration"]
                     for family in ("B-tuned", "C-tuned", "D-lite")]
        variants.append(dict(policy="D"))
        common = dict(seed=dataset["seed"], scenario_id=scenario_id, condition_id=dataset["condition_id"])
        for variant in variants:
            outcomes = [simulate_variant(case, e, variant, **_simulate_settings(settings)) for e in episodes]
            metrics = _metrics(outcomes, settings)
            # The objective selects settings; primary reporting retains separate metrics.
            summaries.append(dict(common, policy=variant["policy"], **metrics))
            for original, outcome in zip(episodes, outcomes):
                schedule = outcome.fixed_schedule
                if outcome.policy_d_result is not None and outcome.policy_d_result.evaluation is not None:
                    schedule = outcome.policy_d_result.evaluation.schedule
                schedule_record = None if schedule is None else {
                    key: None if value == inf else value for key, value in asdict(schedule).items()}
                events = [asdict(e) for e in outcome.events]
                rows.append(dict(common, policy=variant["policy"], episode_id=original.identifier,
                                 policy_configuration=_json(variant), selected_schedule=_json(schedule_record),
                                 natural_duration_s=original.natural_duration, intervention_delay_s=original.intervention_delay,
                                 intervention_succeeds=original.intervention_succeeds, deadline_s=original.deadline,
                                 wait_threshold_s=outcome.episode.wait_threshold,
                                 delta_t_max_s=outcome.episode.delta_t_max,
                                 common_detour_cap_s=settings["common_detour_cap"], profile=case["profile"].name,
                                 current_node=original.original_route[0], destination=original.original_route[-1],
                                 blocked_edge=_json(original.original_route[:2]), original_route=_json(original.original_route),
                                 speed_m_per_s=original.speed, arrival_time_s=outcome.arrival_time,
                                 resident_delay_s=outcome.resident_delay, assistance_requests=outcome.assistance_requests,
                                 unresolved=outcome.unresolved, delay_censored=outcome.delay_censored, status=outcome.status,
                                 original_distance_m=outcome.route.distance, selected_distance_m=outcome.selected_route.distance,
                                 selected_route=_json(outcome.selected_route.nodes), events=_json(events),
                                 fallback_events=_json([e for e in events if e["kind"] == "model_mismatch_fallback"])))
    manifest = dict(synthetic=True, schema="policy_d_evaluation_v1", frozen_configuration=artifact,
                    frozen_sha256=sha256(frozen.encode()).hexdigest(), policy_settings=settings,
                    dataset={key: dataset[key] for key in ("role", "seed", "condition_id", "true_model", "fingerprint",
                                                          "count_per_scenario", "deadline_s", "speed_m_per_s")},
                    scenarios=[cell["case"]["scenario"] for cell in dataset["cells"]],
                    case_signatures=artifact["case_signatures"],
                    source_sha256=_source_hashes(),
                    python_version=platform.python_version(), networkx_version=nx.__version__,
                    historical_references="A/B/C unchanged; common cap and deadline feasibility apply to comparable rerouting variants",
                    private_data="Realized D/R/success and generating conditions are offline records, never policy inputs")
    return manifest, summaries, rows


def write_evaluation(output, manifest, summaries, rows):
    """New evaluation schema: tables and provenance only, no legacy plot assumptions."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n")
    for filename, records in (("summary.csv", summaries), ("episodes.csv", rows)):
        with (output / filename).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results/v08_pilot", help="New output directory")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("Output already exists; choose a new directory to preserve earlier results")
    manifest, summaries, rows = run_pilot()
    write_outputs(args.output, manifest, summaries, rows)
    print(f"Wrote {len(summaries)} summary rows and {len(rows)} policy outcomes to {args.output}")
    print(manifest["deadline_justification"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
