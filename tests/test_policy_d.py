"""Exact small examples for the standalone scheduler; no recovery simulation."""

from itertools import product
from math import inf

import pytest

from wheelchair_navigation.policy_d import (
    NATURAL_PRIOR,
    RESPONSE_PRIOR,
    Schedule,
    discretized_uniform,
    evaluate_schedule,
    mixture,
    model_mismatch_fallback,
    optimize_schedule,
    survival,
)


def atom(tick):
    return (0.0,) * tick + (1.0,)


def evaluate(help_at=inf, reroute_at=inf, **kwargs):
    arguments = dict(original_time=1, deadline=10, decision_interval=1,
                     natural_pmf=atom(5), response_pmf=atom(0),
                     success_probability=1)
    arguments.update(kwargs)
    return evaluate_schedule(Schedule(help_at, reroute_at), **arguments)


def test_discretized_uniform_fractional_endpoints():
    assert discretized_uniform(0.5, 2.5) == (0, 0.25, 0.5, 0.25)
    pmf = discretized_uniform(7.5, 22.5)
    assert pmf[:8] == (0,) * 8
    assert pmf[8] == pytest.approx(1 / 30)
    assert pmf[9:23] == pytest.approx((1 / 15,) * 14)
    assert pmf[23] == pytest.approx(1 / 30)
    assert survival(pmf, 8.9) == pytest.approx(29 / 30)
    assert survival(pmf, -1) == 1
    assert survival(pmf, inf) == 0


@pytest.mark.parametrize("time,expected", [(10, 5 / 6), (20, 2 / 3),
                                         (30, 2 / 3), (90, 1 / 3), (270, 0)])
def test_complete_mixture_survival(time, expected):
    assert survival(NATURAL_PRIOR, time) == pytest.approx(expected)


def test_mixture_preserves_component_weights():
    assert mixture((atom(0), atom(2)), (0.25, 0.75)) == (0.25, 0, 0.75)
    assert survival(RESPONSE_PRIOR, 8) == pytest.approx((29 / 30 + 2) / 3)


@pytest.mark.parametrize("help_at", [2, 3])
def test_natural_clearance_before_or_at_request_skips_request(help_at):
    result = evaluate(help_at, natural_pmf=atom(2))
    assert result.expected_delay == 2
    assert result.expected_requests == 0


def test_zero_response_and_request_count():
    result = evaluate(1, natural_pmf=atom(2))
    assert result.expected_delay == 1
    assert result.expected_requests == 1
    assert result.unresolved_probability == 0


def test_failed_intervention_still_allows_natural_clearance():
    result = evaluate(0, natural_pmf=atom(4), success_probability=0)
    assert result.expected_delay == 4
    assert result.expected_requests == 1


@pytest.mark.parametrize("from_intervention", [False, True])
def test_clearance_at_reroute_precedes_commitment(from_intervention):
    result = evaluate(0 if from_intervention else inf, 3,
                      natural_pmf=atom(5 if from_intervention else 3),
                      response_pmf=atom(3), alternative_time=2,
                      alternative_status="admissible")
    assert result.expected_delay == 3
    assert result.reroute_probability == 0


def test_request_followed_by_reroute_keeps_request_count():
    result = evaluate(0, 2, response_pmf=atom(1), success_probability=0.5,
                      alternative_time=2, alternative_status="admissible")
    assert result.expected_delay == 2
    assert result.expected_requests == 1
    assert result.reroute_probability == 0.5
    assert result.objective == 32


def test_early_clearance_excludes_only_requests_that_never_happen():
    result = evaluate(0, natural_pmf=(0.5, 0, 0.5))
    assert result.expected_delay == 0
    assert result.expected_requests == 0.5


@pytest.mark.parametrize("clear_at,unresolved", [(2, 0), (3, 1), (5, 1)])
def test_censored_delay_and_exact_deadline(clear_at, unresolved):
    result = evaluate(natural_pmf=atom(clear_at), deadline=3)
    assert result.expected_delay == 2
    assert result.unresolved_probability == unresolved
    assert result.objective == 2 + 240 * unresolved


def test_continuous_route_arrival_exactly_at_deadline():
    result = evaluate(reroute_at=1, alternative_time=2.5,
                      alternative_status="admissible", deadline=3.5)
    assert result.expected_delay == 2.5
    assert result.unresolved_probability == 0


def test_reroute_before_help_canonicalizes_irrelevant_request():
    result = evaluate(3, 1, alternative_time=2, alternative_status="admissible")
    assert result.schedule == Schedule(inf, 1)
    assert result.expected_requests == 0


@pytest.mark.parametrize("kwargs", [dict(alternative_status="unavailable"),
                                    dict(alternative_status="indeterminate"),
                                    dict(alternative_status="admissible", alternative_time=12),
                                    dict(alternative_status="admissible", alternative_time=3,
                                         common_detour_cap=1)])
def test_invalid_reroutes_are_excluded(kwargs):
    with pytest.raises(ValueError):
        evaluate(reroute_at=0, **kwargs)


def test_simultaneous_request_and_reroute_rejected():
    with pytest.raises(ValueError):
        evaluate(0, 0, alternative_time=2, alternative_status="admissible")


@pytest.mark.parametrize("status", ["unavailable", "indeterminate"])
def test_optimizer_never_routes_on_unconfirmed_alternative(status):
    result = optimize_schedule(1, alternative_time=2, alternative_status=status,
                               deadline=4, decision_interval=1,
                               natural_pmf=atom(3), response_pmf=atom(0))
    assert result.status == "optimized"
    assert result.evaluation.schedule.t_reroute == inf


def test_cap_boundary_and_negative_detour():
    for alternative, cap in [(61, 60), (0.5, 0)]:
        result = evaluate(reroute_at=0, alternative_time=alternative,
                          alternative_status="admissible", deadline=100,
                          common_detour_cap=cap)
        assert result.expected_delay == max(0, alternative - 1)


@pytest.mark.parametrize("request_cost,expected", [(0.1, Schedule(0, inf)),
                                                 (30, Schedule(inf, inf))])
def test_known_optimum_without_alternative(request_cost, expected):
    result = optimize_schedule(1, deadline=4, decision_interval=1,
                               natural_pmf=atom(3), response_pmf=atom(1),
                               success_probability=1, request_cost=request_cost)
    assert result.evaluation.schedule == expected
    assert result.evaluation.objective == pytest.approx(1.1 if request_cost < 1 else 3)


def test_tie_prefers_lower_unresolved_probability():
    result = optimize_schedule(1, deadline=3, decision_interval=1,
                               natural_pmf=atom(5), response_pmf=atom(0),
                               success_probability=1, request_cost=2, unresolved_cost=0)
    assert result.evaluation.schedule == Schedule(0, inf)


def test_near_tie_prefers_fewer_requests_and_is_deterministic():
    arguments = dict(original_time=1, alternative_time=1.5,
                     alternative_status="admissible", deadline=5, decision_interval=1,
                     natural_pmf=atom(2), response_pmf=atom(0),
                     success_probability=1, request_cost=0.50000000005)
    first = optimize_schedule(**arguments)
    assert first == optimize_schedule(**arguments)
    assert first.evaluation.schedule == Schedule(inf, 0)


def test_redundant_timers_removed_in_final_tie_break():
    result = optimize_schedule(1, deadline=3, decision_interval=1,
                               natural_pmf=atom(1), response_pmf=atom(0))
    assert result.evaluation.schedule == Schedule(inf, inf)


def test_tie_avoids_committing_a_reroute_with_no_metric_advantage():
    result = optimize_schedule(1, 2, alternative_status="admissible", deadline=4,
                               decision_interval=1, natural_pmf=atom(1), response_pmf=atom(0))
    # Natural arrival at 2 and immediate reroute arrival at 2 tie on all metrics.
    assert result.evaluation.schedule == Schedule()
    assert result.evaluation.reroute_probability == 0


@pytest.mark.parametrize("bad", [(-0.1, 1.1), (0.8,), (float("nan"),)])
def test_invalid_model_returns_explicit_fallback_without_metrics(bad):
    result = optimize_schedule(1, natural_pmf=bad)
    assert result.status == "model_mismatch_fallback"
    assert result.evaluation is None
    assert result.fallback.action == "request_assistance"


@pytest.mark.parametrize("alternative,status,pending,time,cap,action", [
    (2, "admissible", None, 2, 60, "reroute"),
    (2, "indeterminate", None, 2, 60, "request_assistance"),
    (2, "unavailable", 0, 2, 60, "wait"),
    (2, "admissible", None, 2, 0, "request_assistance"),
    (2, "admissible", None, 5, 60, "wait"),
    (3, "admissible", None, 2, 60, "reroute"),
])
def test_zero_probability_observation_fallback(alternative, status, pending, time, cap, action):
    result = model_mismatch_fallback(
        1, alternative, alternative_status=status, observed_time=time,
        request_time=pending, deadline=5, common_detour_cap=cap,
        natural_pmf=atom(1), response_pmf=atom(1))
    assert result.status == "model_mismatch_fallback"
    assert result.action == action
    assert result.reason == "zero_probability_observation"


def test_pending_success_can_make_observation_impossible():
    assert model_mismatch_fallback(1, observed_time=2, request_time=0,
                                   natural_pmf=atom(5), response_pmf=atom(1),
                                   success_probability=1) is not None
    assert model_mismatch_fallback(1, observed_time=2, request_time=0,
                                   natural_pmf=atom(5), response_pmf=atom(1),
                                   success_probability=0.9) is None


def test_invalid_model_fallback_reroutes_even_with_pending_request():
    result = model_mismatch_fallback(1, 2, alternative_status="admissible", observed_time=2,
                                     request_time=0, deadline=4, natural_pmf=(0.5,))
    assert result.action == "reroute"
    assert result.reason == "invalid_probability_model"


def test_fallback_request_requires_best_case_arrival_before_deadline():
    result = model_mismatch_fallback(2, observed_time=2, deadline=3, natural_pmf=(0.5,))
    assert result.action == "wait"


@pytest.mark.parametrize("hidden", ["episode", "natural_duration", "intervention_delay",
                                   "intervention_succeeds", "scenario_label"])
def test_optimizer_does_not_accept_hidden_future_inputs(hidden):
    with pytest.raises(TypeError):
        optimize_schedule(1, **{hidden: 10})


def test_exact_evaluation_matches_independent_enumeration():
    natural = (0.1, 0, 0.4, 0, 0.5)
    response = (0.25, 0.5, 0.25)
    for help_at, reroute_at in [(inf, inf), (0, inf), (1, 3), (inf, 2)]:
        totals = [0.0] * 4
        for (x, px), (y, py), (success, ps) in product(
                enumerate(natural), enumerate(response), [(True, 0.75), (False, 0.25)]):
            mass = px * py * ps
            c = min(x, help_at + y if success else inf)
            arrival = c + 1.25 if c <= reroute_at else reroute_at + 2
            totals[0] += mass * max(0, min(arrival, 5) - 1.25)
            totals[1] += mass * (x > help_at and help_at < reroute_at)
            totals[2] += mass * (arrival > 5)
            totals[3] += mass * (c > reroute_at)
        result = evaluate(help_at, reroute_at, original_time=1.25,
                          alternative_time=2, alternative_status="admissible", deadline=5,
                          natural_pmf=natural, response_pmf=response, success_probability=0.75)
        assert (result.expected_delay, result.expected_requests,
                result.unresolved_probability, result.reroute_probability) == pytest.approx(totals)


def test_optimizer_zero_probability_initial_observation_has_no_metrics():
    result = optimize_schedule(1, natural_pmf=atom(0))
    assert result.status == "model_mismatch_fallback"
    assert result.evaluation is None
    assert result.fallback.reason == "zero_probability_observation"


@pytest.mark.parametrize("probability", [-0.1, 1.1, float("nan")])
def test_invalid_success_probability_falls_back(probability):
    result = optimize_schedule(1, success_probability=probability)
    assert result.fallback.reason == "invalid_probability_model"


def test_default_priors_and_epochs_produce_finite_exact_metrics():
    result = optimize_schedule(6, 38, alternative_status="admissible")
    evaluation = result.evaluation
    assert result.status == "optimized"
    assert evaluation.schedule.t_help == inf or evaluation.schedule.t_help in range(0, 240, 10)
    assert evaluation.schedule.t_reroute == inf or evaluation.schedule.t_reroute in range(0, 210, 10)
    assert 0 <= evaluation.expected_requests <= 1
    assert 0 <= evaluation.unresolved_probability <= 1
    assert 0 <= evaluation.expected_delay <= 234


def test_optimizer_applies_configurable_common_cap():
    arguments = dict(original_time=1, alternative_time=3, alternative_status="admissible",
                     deadline=5, decision_interval=1, natural_pmf=atom(10),
                     response_pmf=atom(10))
    assert optimize_schedule(**arguments, common_detour_cap=1).evaluation.schedule == Schedule()
    assert optimize_schedule(**arguments, common_detour_cap=2).evaluation.schedule == Schedule(inf, 0)


@pytest.mark.parametrize("timer", [-1, 5, 240, float("nan")])
def test_invalid_default_decision_epochs(timer):
    with pytest.raises(ValueError):
        evaluate_schedule(Schedule(timer), 1)


def test_optimization_matches_independent_exhaustive_schedule_search():
    # All eligible schedules on four decision ticks; enumerate event outcomes
    # directly rather than calling the production evaluator as an oracle.
    natural, response = (0, 0.25, 0, 0.75), (0.5, 0.5)
    scores = {}
    for h, r in product([0, 1, 2, 3, inf], repeat=2):
        if r != inf and (r + 2.5 > 4 or h != inf and h >= r):
            continue
        delay = requests = unresolved = 0
        for (x, px), (y, py), (success, ps) in product(
                enumerate(natural), enumerate(response), [(True, 0.9), (False, 0.1)]):
            mass = px * py * ps
            clearance = min(x, h + y if success else inf)
            arrival = clearance + 1 if clearance <= r else r + 2.5
            delay += mass * max(0, min(arrival, 4) - 1)
            requests += mass * (x > h and h < r)
            unresolved += mass * (arrival > 4)
        scores[Schedule(h, r)] = delay + 0.2 * requests + 4 * unresolved
    best = min(scores, key=scores.get)
    assert best == Schedule(0, 1)
    result = optimize_schedule(1, 2.5, alternative_status="admissible", deadline=4,
                               decision_interval=1, natural_pmf=natural, response_pmf=response,
                               success_probability=0.9, request_cost=0.2, unresolved_cost=4)
    assert result.evaluation.schedule == best
    assert result.evaluation.objective == pytest.approx(scores[best])
