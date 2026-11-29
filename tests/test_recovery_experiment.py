from dataclasses import replace
from copy import deepcopy
from hashlib import sha256
import inspect
import json
from math import fsum
import random
from random import Random

import networkx as nx
import pytest

from wheelchair_navigation import recovery_experiment as experiment
from wheelchair_navigation.policy_d import NATURAL_PRIOR, RESPONSE_PRIOR, Schedule, discretized_uniform, mixture, survival
from wheelchair_navigation.recovery import BlockageEpisode, simulate_episode
from wheelchair_navigation.routing import DEFAULT_CONFIG, IndeterminateAccessibilityError


@pytest.fixture
def cases():
    return experiment.verify_scenarios()


def test_existing_maps_have_the_three_verified_strata(cases):
    assert [c["scenario"]["stratum"] for c in cases] == ["acceptable", "over_limit", "unavailable"]
    assert [c["scenario"]["original_distance_m"] for c in cases] == pytest.approx([3, 4.187059482852114, 3])
    assert cases[0]["scenario"]["alternative_distance_m"] == 19
    assert cases[0]["scenario"]["extra_travel_time_s"] == 32
    assert cases[1]["scenario"]["alternative_distance_m"] == pytest.approx(81.72290063393567)
    assert cases[1]["scenario"]["extra_travel_time_s"] == pytest.approx(155.0716823021671)
    assert cases[2]["scenario"]["alternative_distance_m"] is None
    for case, event in zip(cases, ("reroute_accepted", "reroute_rejected", "reroute_unavailable"), strict=True):
        scenario = case["scenario"]
        episode = experiment.sample_episodes(scenario, 60, 60, Random(60108), count=1)[0]
        outcome = simulate_episode(case["graph"], episode, "C", config=case["profile"])
        assert event in [e.kind for e in outcome.events]
        assert scenario["baseline_travel_time_s"] < experiment.DEADLINE


def test_scenario_classification_mismatch_stops_the_experiment(monkeypatch):
    wrong = dict(experiment.SCENARIO_SPECS[0], stratum="over_limit")
    monkeypatch.setattr(experiment, "SCENARIO_SPECS", (wrong,))
    with pytest.raises(ValueError, match="stratum"):
        experiment.verify_scenarios()


def test_raw_clinic_uncertainty_is_not_relabelled_unavailable(monkeypatch):
    raw = dict(experiment.SCENARIO_SPECS[1], overlay=None)
    monkeypatch.setattr(experiment, "SCENARIO_SPECS", (raw,))
    with pytest.raises(IndeterminateAccessibilityError):
        experiment.verify_scenarios()


def test_sampling_is_reproducible_and_retains_predefined_outcomes(cases):
    scenario = cases[0]["scenario"]
    first = experiment.sample_episodes(scenario, 10, 15, Random(60108), count=50)
    second = experiment.sample_episodes(scenario, 10, 15, Random(60108), count=50)

    assert first == second
    assert first[0].natural_duration == 12.01776266428385
    assert first[0].intervention_delay == 9.35670599495514
    assert first[0].intervention_succeeds is True
    assert first[1].natural_duration == 14.081657594688835
    assert first[1].intervention_delay == 21.02382382481271
    assert len({e.identifier for e in first}) == 50
    assert all(5 <= e.natural_duration <= 15 for e in first)
    assert all(7.5 <= e.intervention_delay <= 22.5 for e in first)
    assert all(e.deadline == 240 and e.speed == 0.5 and e.wait_threshold == 30 and e.delta_t_max == 60 for e in first)
    assert any(not e.intervention_succeeds for e in first)
    assert first != experiment.sample_episodes(scenario, 10, 15, Random(60109), count=50)


def test_cell_aggregation_includes_censored_episodes_and_preserves_pairing(cases):
    case = cases[0]
    original = tuple(case["scenario"]["original_route"])
    clear = BlockageEpisode("clear", original, 0, 300, False, 240, 0.5, 30, 60)
    blocked = replace(clear, identifier="blocked", natural_duration=300)
    summaries, rows = experiment.evaluate_cell(case, (clear, blocked), 180, 180, 60108)

    by_policy = {s["policy"]: s for s in summaries}
    for policy in ("A", "B"):
        assert by_policy[policy]["mean_resident_delay_s"] == 117
        assert by_policy[policy]["mean_assistance_requests"] == 0.5
        assert by_policy[policy]["unresolved_episode_rate"] == 0.5
        assert by_policy[policy]["unresolved_count"] == 1
    assert by_policy["C"]["mean_resident_delay_s"] == 16
    assert by_policy["C"]["mean_assistance_requests"] == 0
    assert by_policy["C"]["unresolved_episode_rate"] == 0
    assert len(rows) == 6
    for identifier in ("clear", "blocked"):
        paired = [r for r in rows if r["episode_id"] == identifier]
        assert {r["policy"] for r in paired} == {"A", "B", "C"}
        assert len({(r["natural_duration_s"], r["intervention_delay_s"], r["intervention_succeeds"]) for r in paired}) == 1
    censored = next(r for r in rows if r["episode_id"] == "blocked" and r["policy"] == "A")
    assert censored["arrival_time_s"] is None
    assert censored["delay_censored"] is True
    assert censored["resident_delay_s"] == 234
    assert json.loads(censored["events"])[-1]["state"] == "UNRESOLVED"


def test_small_pilot_reproduces_all_recorded_inputs_and_outputs(monkeypatch):
    monkeypatch.setattr(experiment, "NATURAL_MEANS", (10,))
    monkeypatch.setattr(experiment, "INTERVENTION_MEANS", (15,))
    monkeypatch.setattr(experiment, "EPISODES_PER_CELL", 2)
    manifest, summaries, rows = experiment.run_pilot()
    assert (manifest, summaries, rows) == experiment.run_pilot()
    assert len(summaries) == 9
    assert len(rows) == 18
    assert manifest["settings"]["seed"] == 60108
    assert manifest["settings"]["deadline_s"] == 240
    assert manifest["settings"]["failure_probability"] == 0.10
    assert manifest["settings"]["episodes_per_cell"] == 2
    assert manifest["input_sha256"]
    assert manifest["source_sha256"]
    for row in rows:
        assert row["seed"] == 60108
        assert row["natural_mean_s"] == 10
        assert row["intervention_mean_s"] == 15
        assert json.loads(row["selected_route"])
        assert json.loads(row["events"])[0]["kind"] == "blockage"


def test_output_writer_refuses_to_overwrite_existing_work(tmp_path):
    sentinel = tmp_path / "keep.txt"
    sentinel.write_text("existing output")
    with pytest.raises(FileExistsError):
        experiment.write_outputs(tmp_path, {}, [], [])
    assert sentinel.read_text() == "existing output"


def tiny_truth(duration=5):
    return dict(natural_components=((duration, duration),), natural_weights=(1,),
                response_components=((0, 0),), response_weights=(1,), success_probability=0.9)


def tiny_frozen(cases):
    development = experiment.sample_dataset(cases[:1], role="development", seed=100, count=2,
                                            true_model=tiny_truth())
    return experiment.select_and_freeze(development, waiting_times=(0, 10), detour_limits=(0, 60),
                                         decision_epochs=(0, 10))


def test_tuning_grids_are_canonical_and_finite():
    grids = experiment.tuning_grids()
    assert {key: len(value) for key, value in grids.items()} == {"B-tuned": 25, "C-tuned": 175, "D-lite": 325}
    assert grids["B-tuned"][-1]["wait_threshold"] == 240  # No request before H.
    small = experiment.tuning_grids(waiting_times=(10, 0, 10), detour_limits=(60, 0), decision_epochs=(0, 10))
    assert len(small["B-tuned"]) == 2
    assert len(small["C-tuned"]) == 4
    assert len(small["D-lite"]) == 6
    assert {tuple(sorted(v.items())) for v in small["D-lite"]} == {
        tuple(sorted(dict(policy="D-lite", t_help=h, t_reroute=r).items()))
        for h, r in ((None, None), (0, None), (10, None), (None, 0), (None, 10), (0, 10))}
    with pytest.raises(ValueError):
        experiment.tuning_grids(waiting_times=(5,))


def test_dataset_sampling_is_policy_independent_and_reproducible(cases):
    first = experiment.sample_dataset(cases[:1], role="development", seed=100, count=2)
    second = experiment.sample_dataset(cases[:1], role="development", seed=100, count=2)
    assert first["fingerprint"] == second["fingerprint"]
    assert first["cells"][0]["episodes"] == second["cells"][0]["episodes"]
    assert first["fingerprint"] != experiment.sample_dataset(cases[:1], role="held_out", seed=101, count=2)["fingerprint"]


def test_selection_requires_development_role_and_freezes_configuration(cases):
    dataset = experiment.sample_dataset(cases[:1], role="held_out", seed=101, count=1)
    with pytest.raises(ValueError, match="development"):
        experiment.select_and_freeze(dataset)
    frozen = tiny_frozen(cases)
    assert isinstance(frozen, str)
    assert frozen == tiny_frozen(cases)
    artifact = json.loads(frozen)
    assert artifact["development"]["seed"] == 100
    assert artifact["settings"]["request_cost"] == 30
    assert artifact["settings"]["unresolved_cost"] == 240
    assert set(artifact["selected"]["acceptable_reroute"]) == {"B-tuned", "C-tuned", "D-lite"}
    assert artifact["search_sizes"] == {"B-tuned": 2, "C-tuned": 4, "D-lite": 6}


def test_configuration_ties_do_not_depend_on_grid_order(cases):
    dev = experiment.sample_dataset(cases[:1], role="development", seed=100, count=1, true_model=tiny_truth(0))
    first = json.loads(experiment.select_and_freeze(dev, waiting_times=(0, 10), detour_limits=(0, 60), decision_epochs=(0, 10)))
    second = json.loads(experiment.select_and_freeze(dev, waiting_times=(10, 0), detour_limits=(60, 0), decision_epochs=(10, 0)))
    assert first == second
    chosen = first["selected"]["acceptable_reroute"]
    assert chosen["B-tuned"]["configuration"]["wait_threshold"] == 0
    assert chosen["D-lite"]["configuration"] == dict(policy="D-lite", t_help=None, t_reroute=None)


def test_frozen_evaluation_rejects_development_reuse(cases):
    frozen = tiny_frozen(cases)
    for role, seed in (("development", 101), ("held_out", 100)):
        dataset = experiment.sample_dataset(cases[:1], role=role, seed=seed, count=1)
        with pytest.raises(ValueError, match="independent|held"):
            experiment.evaluate_frozen(dataset, frozen)


def test_frozen_output_reuses_draws_and_has_reproducible_provenance(cases, tmp_path):
    frozen = tiny_frozen(cases)
    held = experiment.sample_dataset(cases[:1], role="held_out", seed=101, count=2, true_model=tiny_truth())
    result = experiment.evaluate_frozen(held, frozen)
    assert result == experiment.evaluate_frozen(held, frozen)
    manifest, summaries, rows = result
    assert len(summaries) == 8
    assert len(rows) == 16
    assert manifest["dataset"]["seed"] == 101
    assert manifest["frozen_sha256"]
    assert "src/wheelchair_navigation/policy_d.py" in manifest["source_sha256"]
    assert manifest["policy_settings"]["d_options"]["natural_pmf"]
    for identifier in {row["episode_id"] for row in rows}:
        paired = [row for row in rows if row["episode_id"] == identifier]
        assert len({(r["natural_duration_s"], r["intervention_delay_s"], r["intervention_succeeds"],
                     r["deadline_s"], r["speed_m_per_s"]) for r in paired}) == 1
    for summary in summaries:
        outcomes = [r for r in rows if r["policy"] == summary["policy"]]
        assert summary["mean_resident_delay_s"] == sum(r["resident_delay_s"] for r in outcomes) / len(outcomes)
        assert summary["mean_assistance_requests"] == sum(r["assistance_requests"] for r in outcomes) / len(outcomes)
        assert summary["unresolved_episode_rate"] == sum(r["unresolved"] for r in outcomes) / len(outcomes)
    for name in ("first", "second"):
        experiment.write_evaluation(tmp_path / name, *result)
    for name in ("manifest.json", "summary.csv", "episodes.csv"):
        assert (tmp_path / "first" / name).read_bytes() == (tmp_path / "second" / name).read_bytes()
    with pytest.raises(FileExistsError):
        experiment.write_evaluation(tmp_path / "first", *result)


def test_truth_changes_do_not_change_frozen_d_priors(cases, monkeypatch):
    frozen = tiny_frozen(cases)
    from wheelchair_navigation import recovery
    real_optimize = recovery.optimize_schedule
    observed = []
    def spy(*args, **kwargs):
        assert "condition_id" not in kwargs and "true_model" not in kwargs
        observed.append((args, kwargs))
        return real_optimize(*args, **kwargs)
    monkeypatch.setattr(recovery, "optimize_schedule", spy)
    for seed, duration in ((102, 40), (103, 100)):
        dataset = experiment.sample_dataset(cases[:1], role="mismatch", seed=seed, count=1,
                                            condition_id=f"private:{duration}", true_model=tiny_truth(duration))
        experiment.evaluate_frozen(dataset, frozen)
    assert observed[0] == observed[1]


def test_historical_c_and_feasible_c_are_distinct(cases):
    case = cases[0]
    episode = BlockageEpisode("late", tuple(case["scenario"]["original_route"]), 100, 0, True, 10, 0.5, 0, 60)
    original = experiment.simulate_variant(case, episode, dict(policy="C"))
    feasible = experiment.simulate_variant(case, episode, dict(policy="C-feasible"))
    assert original.unresolved and original.assistance_requests == 0
    assert feasible.arrival_time == 6 and feasible.assistance_requests == 1
    assert any(e.kind == "evaluation_constraint" for e in feasible.events)


def test_shared_cap_does_not_modify_historical_c(cases):
    case = cases[0]
    episode = BlockageEpisode("cap", tuple(case["scenario"]["original_route"]), 100, 0, True, 240, 0.5, 0, 60)
    for policy in ("C-feasible", "C-tuned", "D-lite", "D"):
        variant = dict(policy=policy, wait_threshold=0, delta_t_max=60, t_help=0, t_reroute=10)
        result = experiment.simulate_variant(case, episode, variant, common_detour_cap=31)
        assert not any(e.kind == "reroute_started" for e in result.events)
    assert experiment.simulate_variant(case, episode, dict(policy="C"), common_detour_cap=31).arrival_time == 38


@pytest.mark.parametrize("duration,response,success,arrival,requests", [
    (5, 0, True, 11, 0), (10, 0, True, 16, 0), (100, 0, True, 16, 1),
    (20, 100, False, 26, 1), (100, 100, False, 58, 1), (100, 10, True, 26, 1),
])
def test_d_lite_executes_same_timer_semantics_without_model(cases, monkeypatch, duration, response, success, arrival, requests):
    from wheelchair_navigation import recovery
    def forbidden(*args, **kwargs):
        raise AssertionError("D-lite must not consult a probability model")
    monkeypatch.setattr(recovery, "optimize_schedule", forbidden)
    monkeypatch.setattr(recovery, "model_mismatch_fallback", forbidden)
    case = cases[0]
    episode = BlockageEpisode("lite", tuple(case["scenario"]["original_route"]), duration, response, success, 240, 0.5, 30, 60)
    result = experiment.simulate_variant(case, episode, dict(policy="D-lite", t_help=10, t_reroute=20))
    assert result.arrival_time == arrival
    assert result.assistance_requests == requests


def test_d_lite_disabled_reroute_preserves_request_timer(cases):
    case = cases[2]
    episode = BlockageEpisode("no-route", tuple(case["scenario"]["original_route"]), 100, 0, True, 240, 0.5, 30, 60)
    result = experiment.simulate_variant(case, episode, dict(policy="D-lite", t_help=10, t_reroute=20))
    assert result.arrival_time == 16
    assert result.assistance_requests == 1
    assert result.fixed_schedule.t_reroute == float("inf")


def test_development_objective_selects_known_empirical_optimum(cases):
    truth = dict(tiny_truth(30), success_probability=1)
    dev = experiment.sample_dataset(cases[2:], role="development", seed=100, count=1, true_model=truth)
    artifact = json.loads(experiment.select_and_freeze(
        dev, waiting_times=(0, 10, 30), detour_limits=(0, 60), decision_epochs=(0, 10, 30), request_cost=1))
    chosen = artifact["selected"]["no_alternative"]
    for family in ("B-tuned", "C-tuned"):
        assert chosen[family]["configuration"]["wait_threshold"] == 0
        assert chosen[family]["metrics"]["selection_objective"] == 1
    assert chosen["D-lite"]["configuration"] == dict(policy="D-lite", t_help=0, t_reroute=None)
    assert chosen["D-lite"]["metrics"]["selection_objective"] == 1


def test_d_lite_late_route_is_disabled_without_changing_assistance(cases):
    case = cases[0]
    episode = BlockageEpisode("late-lite", tuple(case["scenario"]["original_route"]), 100, 0, True, 30, 0.5, 30, 60)
    result = experiment.simulate_variant(case, episode, dict(policy="D-lite", t_help=10, t_reroute=20))
    assert result.arrival_time == 16
    assert result.fixed_schedule.t_reroute == float("inf")
    assert not any(e.kind == "reroute_started" for e in result.events)


def test_frozen_evaluation_rejects_changed_route_context(cases):
    frozen = tiny_frozen(cases)
    held = experiment.sample_dataset(cases[:1], role="held_out", seed=101, count=1)
    edge = cases[0]["scenario"]["original_route"][:2]
    cases[0]["graph"].edges[tuple(edge)]["distance"] += 1
    with pytest.raises(ValueError, match="route/profile"):
        experiment.evaluate_frozen(held, frozen)


def test_legacy_abc_wrappers_preserve_full_outcomes(cases):
    for case in cases:
        episode = experiment.sample_episodes(case["scenario"], 60, 60, Random(100), count=1)[0]
        for policy in ("A", "B", "C"):
            assert experiment.simulate_variant(case, episode, dict(policy=policy)) == simulate_episode(
                case["graph"], episode, policy, config=case["profile"])


@pytest.mark.parametrize("help_at,reroute_at", [(5, None), (-10, None), (10, 10)])
def test_d_lite_invalid_fixed_timers_are_rejected(cases, help_at, reroute_at):
    case = cases[0]
    episode = BlockageEpisode("invalid-lite", tuple(case["scenario"]["original_route"]), 100, 0, True, 240, 0.5, 30, 60)
    with pytest.raises(ValueError):
        experiment.simulate_variant(case, episode, dict(policy="D-lite", t_help=help_at, t_reroute=reroute_at))


def test_d_lite_indeterminate_alternative_does_not_become_admissible(cases):
    case = dict(cases[0], graph=cases[0]["graph"].copy())
    edge = tuple(case["scenario"]["alternative_route"][:2])
    case["graph"].edges[edge]["wheelchair_accessible"] = "unknown"
    episode = BlockageEpisode("unknown-lite", tuple(case["scenario"]["original_route"]), 100, 0, True, 240, 0.5, 30, 60)
    result = experiment.simulate_variant(case, episode, dict(policy="D-lite", t_help=10, t_reroute=20))
    assert next(e for e in result.events if e.kind == "d_alternative").detail.startswith("indeterminate")
    assert result.fixed_schedule.t_reroute == float("inf")
    assert result.arrival_time == 16


@pytest.fixture
def observation_model():
    return dict(prior=(1 / 3,) * 3,
                assumed_confusion=((0.7, 0.15, 0.15), (0.15, 0.7, 0.15), (0.15, 0.15, 0.7)))


@pytest.mark.parametrize("accuracy,other", [
    (1 / 3, 1 / 3), (0.5, 0.25), (0.7, 0.15), (0.9, 0.05), (1.0, 0.0),
])
@pytest.mark.parametrize("label,index", [("Short-like", 0), ("Medium-like", 1), ("Long-like", 2)])
def test_observation_adapter_symmetric_posteriors(observation_model, accuracy, other, label, index):
    observation_model["assumed_confusion"] = tuple(
        tuple(accuracy if k == o else (1 - accuracy) / 2 for o in range(3)) for k in range(3))
    result = experiment.posterior_natural_model(label, **observation_model)

    expected = [other] * 3
    expected[index] = accuracy
    assert result["posterior_weights"] == pytest.approx(expected)
    assert fsum(result["posterior_weights"]) == pytest.approx(1, abs=1e-12)
    assert fsum(result["natural_pmf"]) == pytest.approx(1, abs=1e-12)
    assert result["observation_likelihood"] == pytest.approx(1 / 3)
    assert result["status"] == "posterior"
    if accuracy == 1 / 3:
        assert result["natural_pmf"] == pytest.approx(NATURAL_PRIOR)


@pytest.mark.parametrize("label,low,high", [
    ("Short-like", 5, 15), ("Medium-like", 30, 90), ("Long-like", 90, 270),
])
def test_observation_adapter_perfect_observation_selects_component(observation_model, label, low, high):
    observation_model["assumed_confusion"] = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    result = experiment.posterior_natural_model(label, **observation_model)

    expected = (0.0,) * (low + 1) + (1 / (high - low),) * (high - low) + (0.0,) * (270 - high)
    assert result["natural_pmf"] == pytest.approx(expected)


def test_observation_adapter_uses_true_category_rows_and_observation_columns():
    result = experiment.posterior_natural_model(
        "Medium-like", prior=(0.2, 0.3, 0.5),
        assumed_confusion=((0.7, 0.2, 0.1), (0.1, 0.6, 0.3), (0.2, 0.1, 0.7)))

    assert result["observation_likelihood"] == pytest.approx(0.27)
    assert result["posterior_weights"] == pytest.approx((4 / 27, 2 / 3, 5 / 27))


def test_observation_adapter_pmfs_marginalize_back_to_nonuniform_prior():
    prior = (0.2, 0.3, 0.5)
    matrix = ((0.7, 0.2, 0.1), (0.1, 0.6, 0.3), (0.2, 0.1, 0.7))
    results = [experiment.posterior_natural_model(label, prior=prior, assumed_confusion=matrix)
               for label in ("Short-like", "Medium-like", "Long-like")]
    assert [r["observation_likelihood"] for r in results] == pytest.approx((0.27, 0.27, 0.46))
    marginal = tuple(fsum(r["observation_likelihood"] * r["natural_pmf"][tick] for r in results)
                     for tick in range(271))
    expected = mixture(tuple(discretized_uniform(a, b) for a, b in ((5, 15), (30, 90), (90, 270))), prior)
    assert marginal == pytest.approx(expected, abs=1e-12)


@pytest.mark.parametrize("label", [None, "Unknown"])
def test_observation_adapter_missing_uses_declared_prior(label, observation_model):
    observation_model["prior"] = (0.2, 0.3, 0.5)
    result = experiment.posterior_natural_model(label, **observation_model)

    assert result["posterior_weights"] == (0.2, 0.3, 0.5)
    assert result["observation_likelihood"] is None
    assert result["status"] == "missing_prior"
    assert result["natural_pmf"][10] == pytest.approx(0.02)
    assert result["natural_pmf"][60] == pytest.approx(0.3 / 60)
    assert result["natural_pmf"][270] == pytest.approx(0.5 / 180)


def test_observation_adapter_impossible_label_returns_prior_not_invented_posterior():
    result = experiment.posterior_natural_model(
        "Long-like", prior=(0.2, 0.3, 0.5),
        assumed_confusion=((0.7, 0.3, 0), (0.2, 0.8, 0), (0.5, 0.5, 0)))

    assert result["posterior_weights"] == (0.2, 0.3, 0.5)
    assert result["observation_likelihood"] == 0
    assert result["status"] == "impossible_observation_prior"
    assert survival(result["natural_pmf"], 240) == pytest.approx(1 / 12)


def test_observation_adapter_zero_prior_support_can_make_label_impossible():
    result = experiment.posterior_natural_model(
        "Long-like", prior=(1, 0, 0), assumed_confusion=((1, 0, 0), (0, 1, 0), (0, 0, 1)))
    assert result["posterior_weights"] == (1, 0, 0)
    assert result["status"] == "impossible_observation_prior"
    assert result["observation_likelihood"] == 0


@pytest.mark.parametrize("prior", [
    (), (0.5, 0.5), (0.25,) * 4, (-0.1, 0.5, 0.6), (0, 0, 0),
    (0.2, 0.3, 0.500001), (float("nan"), 0, 1), (float("inf"), 0, 0),
    (float("-inf"), 1, 0), ("0.2", 0.3, 0.5), None,
])
def test_observation_adapter_rejects_invalid_prior_even_when_missing(observation_model, prior):
    observation_model["prior"] = prior
    with pytest.raises(ValueError, match="prior"):
        experiment.posterior_natural_model(None, **observation_model)


@pytest.mark.parametrize("matrix", [
    (), ((0.5, 0.5, 0),) * 2, ((0.5, 0.5),) * 3,
    ((1, 0, 0), (0, 1), (0, 0, 1)), (1, 0, 0), None,
    ((1.1, -0.1, 0), (0, 1, 0), (0, 0, 1)),
    ((0.5, 0.2, 0.2), (0, 1, 0), (0, 0, 1)),
    ((1.000001, 0, 0), (0, 1, 0), (0, 0, 1)),
    ((float("nan"), 0, 1), (0, 1, 0), (0, 0, 1)),
    ((float("inf"), 0, 0), (0, 1, 0), (0, 0, 1)),
    ((float("-inf"), 1, 0), (0, 1, 0), (0, 0, 1)),
    (("1", 0, 0), (0, 1, 0), (0, 0, 1)),
    # A column-normalized transpose of a valid asymmetric row-oriented channel.
    ((0.7, 0.1, 0.2), (0.2, 0.6, 0.1), (0.1, 0.3, 0.7)),
])
def test_observation_adapter_rejects_invalid_matrix_even_when_missing(observation_model, matrix):
    observation_model["assumed_confusion"] = matrix
    with pytest.raises(ValueError, match="assumed_confusion"):
        experiment.posterior_natural_model("Unknown", **observation_model)


@pytest.mark.parametrize("label", ["", "Short", "short-like", "missing", 0, True, ["Short-like"]])
def test_observation_adapter_rejects_unrecognized_label(observation_model, label):
    with pytest.raises(ValueError, match="observation"):
        experiment.posterior_natural_model(label, **observation_model)


def test_observation_adapter_preserves_full_tail_and_uses_policy_d_pmf_construction(observation_model):
    result = experiment.posterior_natural_model("Long-like", **observation_model)

    assert len(result["natural_pmf"]) == 271
    assert result["natural_pmf"][270] == pytest.approx(0.7 / 180)
    assert survival(result["natural_pmf"], 240) == pytest.approx(7 / 60)
    assert result["natural_pmf"] == mixture(
        tuple(discretized_uniform(a, b) for a, b in ((5, 15), (30, 90), (90, 270))),
        result["posterior_weights"])


def test_observation_adapter_is_deterministic_and_does_not_mutate_inputs_or_rng(observation_model):
    model = {"prior": list(observation_model["prior"]),
             "assumed_confusion": [list(row) for row in observation_model["assumed_confusion"]]}
    before = deepcopy(model)
    rng_state = random.getstate()
    first = experiment.posterior_natural_model("Short-like", **model)
    second = experiment.posterior_natural_model("Short-like", **model)

    assert first == second
    assert model == before
    assert random.getstate() == rng_state
    assert isinstance(first["posterior_weights"], tuple)
    assert isinstance(first["natural_pmf"], tuple)


@pytest.mark.parametrize("hidden", [
    "true_category", "latent_category", "natural_duration", "intervention_delay",
    "intervention_succeeds", "future_clearance_time", "episode_id", "events", "true_confusion",
])
def test_observation_adapter_rejects_hidden_future_inputs(observation_model, hidden):
    with pytest.raises(TypeError):
        experiment.posterior_natural_model("Short-like", **observation_model, **{hidden: 1})


def test_observation_adapter_interface_only_accepts_public_observation_and_assumed_model():
    parameters = inspect.signature(experiment.posterior_natural_model).parameters
    assert tuple(parameters) == ("observation", "prior", "assumed_confusion")
    assert parameters["prior"].kind == inspect.Parameter.KEYWORD_ONLY
    assert parameters["assumed_confusion"].kind == inspect.Parameter.KEYWORD_ONLY


@pytest.fixture
def observation_spec():
    return dict(true_confusion=((0.7, 0.2, 0.1), (0.1, 0.6, 0.3), (0.2, 0.1, 0.7)),
                observation_seed=701, missingness_seed=801, missing_probability=0.2)


@pytest.fixture
def observation_cases():
    # Sampling needs route identifiers only; these fixtures never execute a route.
    return [dict(scenario=dict(id=name, original_route=("start", "goal"))) for name in ("alpha", "beta")]


@pytest.mark.parametrize("prefix", ["natural", "response"])
def test_observation_sampling_retention_preserves_draws_and_rng_state(prefix):
    plain_rng, retained_rng = Random(60108), Random(60108)
    for _ in range(8):
        duration = experiment._draw_mixture(plain_rng, experiment.DEFAULT_EVENT_MODEL, prefix)
        retained, category = experiment._draw_mixture(
            retained_rng, experiment.DEFAULT_EVENT_MODEL, prefix, retain_component=True)
        assert isinstance(duration, float)
        assert retained == duration
        assert retained_rng.getstate() == plain_rng.getstate()
        low, high = experiment.DEFAULT_EVENT_MODEL[f"{prefix}_components"][category]
        assert low <= retained <= high


@pytest.mark.parametrize("category", [1, 2])
def test_observation_sampling_retains_component_at_shared_endpoint(monkeypatch, category):
    model = dict(experiment.DEFAULT_EVENT_MODEL, natural_weights=tuple(int(k == category) for k in range(3)))
    rng = Random(42)
    monkeypatch.setattr(rng, "uniform", lambda low, high: 90.0)
    assert experiment._draw_mixture(rng, model, "natural", retain_component=True) == (90.0, category)


def test_observation_sampling_category_collector_preserves_episode_tuple_and_event_rng():
    scenario = dict(id="example", original_route=("start", "goal"))
    plain_rng, retained_rng = Random(60108), Random(60108)
    plain = experiment.sample_episodes(scenario, 0, 0, plain_rng, count=8,
                                     event_model=experiment.DEFAULT_EVENT_MODEL)
    categories = []
    retained = experiment.sample_episodes(scenario, 0, 0, retained_rng, count=8,
                                        event_model=experiment.DEFAULT_EVENT_MODEL, natural_categories=categories)
    assert isinstance(retained, tuple)
    assert retained == plain
    assert retained_rng.getstate() == plain_rng.getstate()
    assert categories == [2, 2, 1, 1, 2, 0, 1, 0]
    assert all(not hasattr(episode, "true_category") for episode in retained)


@pytest.mark.parametrize("collector", [(), [0], "categories"])
def test_observation_sampling_rejects_invalid_collector_without_consuming_rng(collector):
    rng = Random(42)
    state = rng.getstate()
    with pytest.raises(ValueError, match="natural_categories"):
        experiment.sample_episodes(dict(id="example", original_route=("start", "goal")), 0, 0, rng,
                                   count=1, event_model=experiment.DEFAULT_EVENT_MODEL, natural_categories=collector)
    assert rng.getstate() == state


def test_observation_sampling_requires_mixture_for_category_collection():
    rng = Random(42)
    state = rng.getstate()
    with pytest.raises(ValueError, match="event_model"):
        experiment.sample_episodes(dict(id="example", original_route=("start", "goal")), 10, 15, rng,
                                   count=1, natural_categories=[])
    assert rng.getstate() == state


def test_observation_sampling_preserves_historical_dataset_and_rng(
        observation_cases, observation_spec, monkeypatch):
    streams = []
    def tracked_rng(seed):
        stream = Random(seed)
        streams.append((seed, stream))
        return stream
    monkeypatch.setattr(experiment, "Random", tracked_rng)
    plain = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4)
    historical_state = streams[0][1].getstate()
    streams.clear()
    observed = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                                         observation_spec=observation_spec)
    assert len(streams) == 3
    assert next(rng for seed, rng in streams if seed == 60108).getstate() == historical_state
    assert {key: observed[key] for key in plain} == plain
    assert plain["fingerprint"] == "a1fde94ec728987dee9a158dedeb0d755922095c8e5365cc3411740977f8e3a3"
    assert "public_observations" not in plain and "observation_fingerprint" not in plain
    first = observed["cells"][0]["episodes"][0]
    assert (first.identifier, first.natural_duration, first.intervention_delay, first.intervention_succeeds) == (
        "primary:alpha:0000", 112.28047193946169, 253.46983670439903, False)


def test_observation_sampling_asymmetric_channel_uses_true_rows(observation_cases, observation_spec):
    # Cyclic permutation: transposing is also row-normalized, but gives the wrong labels.
    observation_spec.update(true_confusion=((0, 1, 0), (0, 0, 1), (1, 0, 0)), missing_probability=0)
    dataset = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                                        observation_spec=observation_spec)
    labels = ("Medium-like", "Long-like", "Short-like")
    assert {r["true_category"] for r in dataset["private_observations"]} == {0, 1, 2}
    for private, public in zip(dataset["private_observations"], dataset["public_observations"], strict=True):
        assert private["episode_id"] == public["episode_id"]
        assert private["underlying_label"] == public["observed_label"] == labels[private["true_category"]]


def test_observation_sampling_is_reproducible_and_keeps_private_fields_separate(
        observation_cases, observation_spec, monkeypatch):
    def forbidden_adapter(*args, **kwargs):
        raise AssertionError("generation must not use the Bayesian decision adapter")
    monkeypatch.setattr(experiment, "posterior_natural_model", forbidden_adapter)
    before = deepcopy(observation_spec)
    first = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                                      observation_spec=observation_spec)
    second = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                                       observation_spec=observation_spec)
    assert first == second
    assert observation_spec == before
    identifiers = [e.identifier for cell in first["cells"] for e in cell["episodes"]]
    assert [r["episode_id"] for r in first["public_observations"]] == identifiers
    assert [r["episode_id"] for r in first["private_observations"]] == identifiers
    for record in first["public_observations"]:
        assert set(record) == {"episode_id", "observed_label", "available", "observed_at_s", "source"}
        assert record["observed_at_s"] == 0 and record["source"] == "synthetic"
        assert record["observed_label"] in ("Short-like", "Medium-like", "Long-like", "Unknown")
        assert record["available"] == (record["observed_label"] != "Unknown")
    assert all(set(r) == {"episode_id", "true_category", "underlying_label"}
               for r in first["private_observations"])


def test_observation_sampling_observation_seed_does_not_change_events(observation_cases, observation_spec):
    first = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                                      observation_spec=observation_spec)
    second = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                                       observation_spec=dict(observation_spec, observation_seed=702))
    assert first["cells"] == second["cells"] and first["fingerprint"] == second["fingerprint"]
    assert [r["true_category"] for r in first["private_observations"]] == [
        r["true_category"] for r in second["private_observations"]]
    assert [r["underlying_label"] for r in first["private_observations"]] != [
        r["underlying_label"] for r in second["private_observations"]]
    assert [r["available"] for r in first["public_observations"]] == [
        r["available"] for r in second["public_observations"]]


def test_observation_sampling_missingness_never_changes_underlying_draws(observation_cases, observation_spec):
    datasets = [experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                 observation_spec=dict(observation_spec, missing_probability=p, missingness_seed=seed))
                for p, seed in ((0, 801), (1, 801), (0.5, 801), (0.5, 802))]
    assert all(d["private_observations"] == datasets[0]["private_observations"] for d in datasets)
    assert all(d["cells"] == datasets[0]["cells"] for d in datasets)
    assert all(r["available"] for r in datasets[0]["public_observations"])
    assert all(not r["available"] and r["observed_label"] == "Unknown"
               for r in datasets[1]["public_observations"])
    assert [r["available"] for r in datasets[2]["public_observations"]] != [
        r["available"] for r in datasets[3]["public_observations"]]


def test_observation_sampling_provenance_and_fingerprints_are_canonical(observation_cases, observation_spec):
    first = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                                      observation_spec=observation_spec)
    equivalent = dict(reversed(list(observation_spec.items())))
    equivalent["true_confusion"] = [list(row) for row in equivalent["true_confusion"]]
    second = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                                       observation_spec=equivalent)
    assert first["observation_fingerprint"] == second["observation_fingerprint"]
    assert first["study_fingerprint"] == second["study_fingerprint"]
    provenance = first["observation_provenance"]
    assert provenance["true_confusion"] == observation_spec["true_confusion"]
    assert provenance["category_order"] == ("Short", "Medium", "Long")
    assert provenance["observation_labels"] == ("Short-like", "Medium-like", "Long-like")
    assert provenance["missingness_mechanism"] == "independent_bernoulli"
    assert provenance["observation_seed"] == 701 and provenance["missingness_seed"] == 801
    assert provenance["missing_probability"] == 0.2 and provenance["synthetic"] is True
    payload = dict(provenance=provenance, private=first["private_observations"], public=first["public_observations"])
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert first["observation_fingerprint"] == sha256(canonical.encode()).hexdigest()
    combined = json.dumps(dict(episode_fingerprint=first["fingerprint"],
                              observation_fingerprint=first["observation_fingerprint"]),
                          sort_keys=True, separators=(",", ":"))
    assert first["study_fingerprint"] == sha256(combined.encode()).hexdigest()
    changed = experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=4,
                                        observation_spec=dict(observation_spec, observation_seed=702))
    assert changed["fingerprint"] == first["fingerprint"]
    assert changed["observation_fingerprint"] != first["observation_fingerprint"]
    assert changed["study_fingerprint"] != first["study_fingerprint"]


@pytest.mark.parametrize("changes", [
    {"true_confusion": ()}, {"true_confusion": ((0.5, 0.5, 0),) * 2},
    {"true_confusion": ((0.5, 0.5),) * 3}, {"true_confusion": (1, 0, 0)},
    {"true_confusion": ((1, 0, 0), (0, 1), (0, 0, 1))},
    {"true_confusion": ((1.1, -0.1, 0), (0, 1, 0), (0, 0, 1))},
    {"true_confusion": ((0.5, 0.2, 0.2), (0, 1, 0), (0, 0, 1))},
    {"true_confusion": ((float("nan"), 0, 1), (0, 1, 0), (0, 0, 1))},
    {"true_confusion": ((float("inf"), 0, 0), (0, 1, 0), (0, 0, 1))},
    {"true_confusion": (("1", 0, 0), (0, 1, 0), (0, 0, 1))},
    {"true_confusion": ((0.7, 0.1, 0.2), (0.2, 0.6, 0.1), (0.1, 0.3, 0.7))},
    {"missing_probability": -0.1}, {"missing_probability": 1.1},
    {"missing_probability": float("nan")}, {"missing_probability": float("inf")},
    {"missing_probability": "0.2"}, {"missing_probability": True},
    {"observation_seed": True}, {"observation_seed": -1}, {"observation_seed": 1.5},
    {"observation_seed": "701"}, {"missingness_seed": None}, {"missingness_seed": -1},
    {"missingness_seed": False}, {"missingness_seed": 801.5},
    {"observation_seed": 60108}, {"missingness_seed": 701},
    {"assumed_confusion": ((1, 0, 0),) * 3}, {"observation_labels": ("a", "b", "c")},
])
def test_observation_sampling_rejects_invalid_spec_before_event_generation(
        observation_cases, observation_spec, monkeypatch, changes):
    def forbidden(*args, **kwargs):
        raise AssertionError("invalid configuration must fail before drawing events")
    monkeypatch.setattr(experiment, "sample_episodes", forbidden)
    with pytest.raises(ValueError, match="observation|confusion|missing|seed"):
        experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=1,
                                  observation_spec=dict(observation_spec, **changes))


@pytest.mark.parametrize("key", ["true_confusion", "observation_seed", "missingness_seed", "missing_probability"])
def test_observation_sampling_requires_explicit_spec_fields(observation_cases, observation_spec, key):
    del observation_spec[key]
    with pytest.raises(ValueError, match="observation_spec"):
        experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=1,
                                  observation_spec=observation_spec)


@pytest.mark.parametrize("components,weights", [
    (((5, 15), (30, 90)), (0.5, 0.5)),
    (((5, 15), (30, 90), (90, 271)), (1 / 3,) * 3),
    (((30, 90), (5, 15), (90, 270)), (1 / 3,) * 3),
])
def test_observation_sampling_rejects_incompatible_category_components(
        observation_cases, observation_spec, components, weights):
    model = dict(experiment.DEFAULT_EVENT_MODEL, natural_components=components, natural_weights=weights)
    with pytest.raises(ValueError, match="natural_components"):
        experiment.sample_dataset(observation_cases, role="held_out", seed=60108, count=1,
                                  true_model=model, observation_spec=observation_spec)


@pytest.fixture
def research_case_episode():
    graph = nx.Graph(name="synthetic D3 fixture")
    attributes = dict(wheelchair_accessible=True, stairs=False, slope=0.0, surface="smooth",
                      door_width="not_applicable", automatic_door="not_applicable")
    graph.add_edge("start", "goal", distance=6, **attributes)
    graph.add_edge("start", "via", distance=19, **attributes)
    graph.add_edge("via", "goal", distance=19, **attributes)
    case = dict(graph=graph, profile=DEFAULT_CONFIG)
    episode = BlockageEpisode("d3-fixture", ("start", "goal"), 100, 10, False, 240, 1, 30, 60)
    return case, episode


@pytest.fixture
def public_recovery_observation():
    return dict(episode_id="d3-fixture", observed_label="Short-like", available=True,
                observed_at_s=0, source="synthetic")


@pytest.mark.parametrize("policy,label,changes,expected", [
    ("C20_REFERENCE", "Short-like", {}, Schedule(t_reroute=0)),
    ("C20_REFERENCE", "Unknown", {"alternative_status": "unavailable", "alternative_time": None}, Schedule(20)),
    ("C20_REFERENCE", "Long-like", {"alternative_status": "indeterminate"}, Schedule(20)),
    ("C20_REFERENCE", "Medium-like", {"alternative_time": 67}, Schedule(20)),
    ("C20_REFERENCE", "Short-like", {"deadline": 30}, Schedule(20)),
    ("C20_REFERENCE", "Short-like", {"alternative_time": 66}, Schedule(t_reroute=0)),
    ("OBSERVATION_RULE", "Short-like", {}, Schedule(t_reroute=20)),
    ("OBSERVATION_RULE", "Medium-like", {}, Schedule(t_reroute=0)),
    ("OBSERVATION_RULE", "Long-like", {}, Schedule(t_reroute=0)),
    ("OBSERVATION_RULE", "Unknown", {}, Schedule(t_reroute=0)),
    ("OBSERVATION_RULE", None, {}, Schedule(t_reroute=0)),
    ("OBSERVATION_RULE", "Short-like", {"alternative_time": 16}, Schedule(t_reroute=0)),
    ("OBSERVATION_RULE", "Short-like", {"alternative_time": 16.0001}, Schedule(t_reroute=20)),
    ("OBSERVATION_RULE", "Short-like", {"deadline": 48}, Schedule(t_reroute=10)),
    ("OBSERVATION_RULE", "Short-like", {"deadline": 38}, Schedule(t_reroute=0)),
    ("OBSERVATION_RULE", "Short-like", {"deadline": 58}, Schedule(t_reroute=20)),
    ("OBSERVATION_RULE", "Short-like", {"alternative_status": "unavailable"}, Schedule(20)),
    ("OBSERVATION_RULE", "Medium-like", {"alternative_status": "unavailable"}, Schedule(90)),
    ("OBSERVATION_RULE", "Long-like", {"alternative_status": "indeterminate"}, Schedule(0)),
    ("OBSERVATION_RULE", "Unknown", {"alternative_status": "indeterminate"}, Schedule(20)),
    ("OBSERVATION_RULE", "Short-like", {"alternative_time": 67}, Schedule(20)),
    ("OBSERVATION_RULE", "Short-like", {"alternative_status": "unavailable", "deadline": 25}, Schedule()),
    ("OBSERVATION_RULE", "Medium-like", {"alternative_status": "unavailable", "deadline": 95}, Schedule()),
    ("OBSERVATION_RULE", "Medium-like", {"alternative_status": "unavailable", "deadline": 96}, Schedule(90)),
])
def test_observation_recovery_fixed_rule_table(policy, label, changes, expected):
    facts = dict(original_time=6, alternative_time=38, alternative_status="admissible", deadline=240)
    selection = experiment.select_observation_recovery(policy, label, **dict(facts, **changes))
    assert selection["executor"] == "D-lite"
    assert selection["schedule"] == expected
    assert selection["privileged"] is False


@pytest.mark.parametrize("changes", [
    {"original_time": 0}, {"original_time": float("nan")}, {"deadline": 5},
    {"alternative_time": None}, {"alternative_status": "unknown"},
    {"common_detour_cap": -1}, {"decision_interval": 0}, {"decision_interval": True},
    {"decision_interval": 20},
])
def test_observation_recovery_rejects_invalid_route_or_grid_configuration(changes):
    facts = dict(original_time=6, alternative_time=38, alternative_status="admissible")
    with pytest.raises(ValueError):
        experiment.select_observation_recovery("OBSERVATION_RULE", "Short-like", **dict(facts, **changes))


@pytest.mark.parametrize("hidden", [
    "true_category", "natural_duration", "intervention_delay", "intervention_succeeds",
    "true_confusion", "private_observations", "dataset", "events", "episode_id",
])
def test_observation_recovery_selector_rejects_private_inputs(hidden):
    with pytest.raises(TypeError):
        experiment.select_observation_recovery("OBSERVATION_RULE", "Short-like", original_time=6, **{hidden: 1})


def test_observation_recovery_ordinary_selector_rejects_oracle_and_full_records(public_recovery_observation):
    with pytest.raises(ValueError, match="policy"):
        experiment.select_observation_recovery("TRUE_CATEGORY_ORACLE", "Short-like", original_time=6)
    with pytest.raises(ValueError, match="observation"):
        experiment.select_observation_recovery("OBSERVATION_RULE", public_recovery_observation, original_time=6)


def test_observation_recovery_bayes_passes_posterior_to_single_optimizer_call(
        research_case_episode, public_recovery_observation, observation_model, monkeypatch):
    from wheelchair_navigation import recovery
    original = recovery.optimize_schedule
    calls = []
    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return original(*args, **kwargs)
    monkeypatch.setattr(recovery, "optimize_schedule", spy)
    case, episode = research_case_episode
    result = experiment.simulate_observation_recovery(case, episode, "OBSERVATION_BAYES_D",
        public_observation=public_recovery_observation, **observation_model, study_fingerprint="study-example")
    expected = experiment.posterior_natural_model("Short-like", **observation_model)
    assert len(calls) == 1
    assert calls[0][0] == (6, 38)
    options = calls[0][1]
    assert options["natural_pmf"] == expected["natural_pmf"]
    assert options["response_pmf"] == RESPONSE_PRIOR and options["success_probability"] == 0.9
    assert options["request_cost"] == 30 and options["unresolved_cost"] == 240
    assert options["decision_interval"] == 10 and options["common_detour_cap"] == 60
    assert result["policy"] == "OBSERVATION_BAYES_D" and result["executor"] == "D"
    assert result["posterior_weights"] == pytest.approx((0.7, 0.15, 0.15))
    assert result["adapter_status"] == "posterior"
    assert result["selected_schedule"] == dict(t_help=None, t_reroute=20)
    assert result["arrival_time"] == 58 and result["resident_delay"] == 52
    assert result["study_fingerprint"] == "study-example"
    assert len(result["assumed_model_fingerprint"]) == 64


@pytest.mark.parametrize("label,status,matrix", [
    ("Unknown", "missing_prior", ((0.7, 0.15, 0.15), (0.15, 0.7, 0.15), (0.15, 0.15, 0.7))),
    ("Long-like", "impossible_observation_prior", ((0.7, 0.3, 0), (0.2, 0.8, 0), (0.5, 0.5, 0))),
])
def test_observation_recovery_bayes_fallback_uses_declared_prior(
        research_case_episode, public_recovery_observation, label, status, matrix):
    case, episode = research_case_episode
    case["graph"].remove_edge("start", "via")
    observation = dict(public_recovery_observation, observed_label=label, available=label != "Unknown")
    result = experiment.simulate_observation_recovery(case, episode, "OBSERVATION_BAYES_D",
        public_observation=observation, prior=(1 / 3,) * 3, assumed_confusion=matrix)
    assert result["adapter_status"] == status
    assert result["posterior_weights"] == (1 / 3,) * 3
    assert result["selected_schedule"] == dict(t_help=20, t_reroute=None)


def test_observation_recovery_keeps_existing_mismatch_fallback_logging(
        research_case_episode, public_recovery_observation):
    case, episode = research_case_episode
    case["graph"].remove_edge("start", "via")
    result = experiment.simulate_observation_recovery(case, episode, "OBSERVATION_BAYES_D",
        public_observation=public_recovery_observation, prior=(1 / 3,) * 3,
        assumed_confusion=((1, 0, 0), (0, 1, 0), (0, 0, 1)))
    assert result["selected_schedule"] == dict(t_help=None, t_reroute=None)
    assert result["fallback_events"][0]["time"] == 20
    assert "zero_probability_observation; action=request_assistance" == result["fallback_events"][0]["detail"]
    assert result["assistance_requests"] == 1


@pytest.mark.parametrize("policy", ["OBSERVATION_RULE", "OBSERVATION_BAYES_D"])
def test_observation_recovery_selector_never_receives_episode_or_observation_record(
        research_case_episode, public_recovery_observation, observation_model, monkeypatch, policy):
    original = experiment.select_observation_recovery
    calls = []
    def spy(policy, observation, **facts):
        calls.append((policy, observation, facts))
        assert isinstance(observation, str)
        assert set(facts) == {"original_time", "alternative_time", "alternative_status", "deadline",
                              "common_detour_cap", "decision_interval", "prior", "assumed_confusion"}
        return original(policy, observation, **facts)
    monkeypatch.setattr(experiment, "select_observation_recovery", spy)
    case, episode = research_case_episode
    for duration, response, success in ((100, 10, False), (5, 0, True), (110, 50, True)):
        result = experiment.simulate_observation_recovery(case,
            replace(episode, natural_duration=duration, intervention_delay=response, intervention_succeeds=success),
            policy, public_observation=public_recovery_observation, **observation_model)
        assert result["selected_schedule"] == dict(t_help=None, t_reroute=20)
    assert calls[0] == calls[1] == calls[2]


def test_observation_recovery_shares_public_observation_without_random_draws(
        research_case_episode, public_recovery_observation, observation_model, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("policy execution must not sample or regenerate observations")
    for name in ("Random", "sample_dataset", "sample_episodes", "_draw_mixture"):
        monkeypatch.setattr(experiment, name, forbidden)
    case, episode = research_case_episode
    before = deepcopy(public_recovery_observation)
    state = random.getstate()
    for policy in ("C20_REFERENCE", "OBSERVATION_RULE", "OBSERVATION_BAYES_D"):
        result = experiment.simulate_observation_recovery(case, episode, policy,
            public_observation=public_recovery_observation, **observation_model)
        assert result["public_observation"] == before
        assert result["episode_id"] == episode.identifier
        assert result["privileged"] is False
        assert "episode" not in result and "true_category" not in result
        assert all("scheduled_time" not in event for event in result["events"])
    assert public_recovery_observation == before
    assert random.getstate() == state


@pytest.mark.parametrize("changes", [
    {"true_category": 2}, {"natural_duration": 100}, {"private_observations": ()},
    {"available": False}, {"episode_id": "other"}, {"observed_at_s": 10}, {"source": "camera"},
])
def test_observation_recovery_rejects_private_or_inconsistent_public_record(
        research_case_episode, public_recovery_observation, changes):
    case, episode = research_case_episode
    with pytest.raises(ValueError, match="observation"):
        experiment.simulate_observation_recovery(case, episode, "OBSERVATION_RULE",
            public_observation=dict(public_recovery_observation, **changes))


@pytest.mark.parametrize("category,low,high", [(0, 5, 15), (1, 30, 90), (2, 90, 270)])
def test_observation_recovery_oracle_model_only_uses_category(category, low, high):
    selection = experiment.select_true_category_oracle(category)
    assert selection["policy"] == "TRUE_CATEGORY_ORACLE" and selection["privileged"] is True
    assert selection["natural_pmf"] == discretized_uniform(low, high)
    assert tuple(inspect.signature(experiment.select_true_category_oracle).parameters) == ("true_category",)
    with pytest.raises(TypeError):
        experiment.select_true_category_oracle(category, natural_duration=low + 1)


@pytest.mark.parametrize("category", [-1, 3, True, 1.0, "Short"])
def test_observation_recovery_oracle_rejects_invalid_category(category):
    with pytest.raises(ValueError, match="category"):
        experiment.select_true_category_oracle(category)


def test_observation_recovery_oracle_executes_separately_and_is_not_a_legacy_policy(
        research_case_episode, public_recovery_observation, monkeypatch):
    case, episode = research_case_episode
    original = experiment.select_true_category_oracle
    calls = []
    def spy(true_category):
        calls.append(true_category)
        return original(true_category)
    monkeypatch.setattr(experiment, "select_true_category_oracle", spy)
    result = experiment.simulate_true_category_oracle(case, replace(episode, natural_duration=12),
        true_category=0, public_observation=public_recovery_observation)
    assert calls == [0]
    assert result["policy"] == "TRUE_CATEGORY_ORACLE" and result["executor"] == "D"
    assert result["privileged"] is True and "true_category" not in result
    assert result["arrival_time"] == 18
    with pytest.raises(ValueError, match="policy"):
        experiment.simulate_variant(case, episode, dict(policy="TRUE_CATEGORY_ORACLE"))


@pytest.mark.parametrize("duration,deadline,arrival,rerouted", [
    (100, 58, 58, True), (20, 58, 26, False), (19.2, 58, 26, False), (0, 58, 6, False),
])
def test_observation_recovery_clearance_and_reroute_precedence(
        research_case_episode, public_recovery_observation, duration, deadline, arrival, rerouted):
    case, episode = research_case_episode
    result = experiment.simulate_observation_recovery(case,
        replace(episode, natural_duration=duration, deadline=deadline), "OBSERVATION_RULE",
        public_observation=public_recovery_observation)
    assert result["arrival_time"] == arrival and not result["unresolved"]
    assert any(e["kind"] == "reroute_started" for e in result["events"]) == rerouted
    assert result["assistance_requests"] == 0


@pytest.mark.parametrize("duration,response,success,deadline,arrival,requests", [
    (20, 0, True, 240, 26, 0), (100, 0, True, 240, 26, 1),
    (100, 10, True, 36, 36, 1), (100, 100, False, 25, None, 0),
])
def test_observation_recovery_assistance_precedence_and_censoring(
        research_case_episode, public_recovery_observation, duration, response, success, deadline, arrival, requests):
    case, episode = research_case_episode
    case["graph"].remove_edge("start", "via")
    result = experiment.simulate_observation_recovery(case,
        replace(episode, natural_duration=duration, intervention_delay=response,
                intervention_succeeds=success, deadline=deadline), "OBSERVATION_RULE",
        public_observation=public_recovery_observation)
    assert result["arrival_time"] == arrival and result["assistance_requests"] == requests
    assert result["unresolved"] == (arrival is None)
    assert result["resident_delay"] == (deadline if arrival is None else arrival) - 6


@pytest.mark.parametrize("condition,status", [
    ("unavailable", "unavailable"), ("indeterminate", "indeterminate"),
    ("inaccessible", "unavailable"), ("capped", "admissible"), ("late", "admissible"),
])
def test_observation_recovery_planner_constraints_reach_fixed_executor(
        research_case_episode, public_recovery_observation, condition, status):
    case, episode = research_case_episode
    cap = 60
    if condition == "unavailable":
        case["graph"].remove_edge("start", "via")
    elif condition in ("indeterminate", "inaccessible"):
        case["graph"].edges["start", "via"]["wheelchair_accessible"] = (
            "unknown" if condition == "indeterminate" else False)
    elif condition == "capped":
        cap = 31
    else:
        episode = replace(episode, deadline=30)
    before = nx.node_link_data(case["graph"], edges="edges")
    result = experiment.simulate_observation_recovery(case, episode, "C20_REFERENCE",
        public_observation=public_recovery_observation, common_detour_cap=cap)
    assert result["selected_schedule"] == dict(t_help=20, t_reroute=None)
    assert not any(e["kind"] == "reroute_started" for e in result["events"])
    alternative_event = next(e for e in result["events"] if e["kind"] == "d_alternative")
    assert alternative_event["detail"].startswith(status + ";")
    assert nx.node_link_data(case["graph"], edges="edges") == before


def test_observation_recovery_clearance_at_zero_skips_optimizer(
        research_case_episode, public_recovery_observation, observation_model, monkeypatch):
    from wheelchair_navigation import recovery
    def forbidden(*args, **kwargs):
        raise AssertionError("clearance at zero must precede optimization")
    monkeypatch.setattr(recovery, "optimize_schedule", forbidden)
    case, episode = research_case_episode
    result = experiment.simulate_observation_recovery(case, replace(episode, natural_duration=0),
        "OBSERVATION_BAYES_D", public_observation=public_recovery_observation, **observation_model)
    assert result["selected_schedule"] is None and result["arrival_time"] == 6
    assert [e["kind"] for e in result["events"]] == ["blockage", "resident_status", "natural_clearance", "arrival"]


@pytest.mark.parametrize("policy", ["C20_REFERENCE", "OBSERVATION_RULE", "OBSERVATION_BAYES_D"])
def test_observation_recovery_records_preserve_native_executor_outcomes(
        research_case_episode, public_recovery_observation, observation_model, policy):
    case, episode = research_case_episode
    result = experiment.simulate_observation_recovery(case, episode, policy,
        public_observation=public_recovery_observation, **observation_model)
    if policy == "OBSERVATION_BAYES_D":
        native = simulate_episode(case["graph"], episode, "D", config=case["profile"],
            policy_d_options=dict(natural_pmf=experiment.posterior_natural_model(
                "Short-like", **observation_model)["natural_pmf"]))
    else:
        native = simulate_episode(case["graph"], episode, "D-lite", config=case["profile"],
            fixed_schedule=Schedule(t_reroute=0 if policy == "C20_REFERENCE" else 20))
    assert result["resident_delay"] == native.resident_delay
    assert result["arrival_time"] == native.arrival_time
    assert result["assistance_requests"] == native.assistance_requests
    assert result["unresolved"] == native.unresolved
    assert result["events"] == tuple(dict(time=e.time, kind=e.kind, state=e.state, detail=e.detail)
                                      for e in native.events)
