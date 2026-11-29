from dataclasses import replace

import networkx as nx
import pytest

from wheelchair_navigation.recovery import BlockageEpisode, simulate_episode
from wheelchair_navigation.routing import (
    IndeterminateAccessibilityError,
    MobilityProfile,
    UnknownDataPolicy,
)


@pytest.fixture
def graph():
    graph = nx.Graph(name="synthetic recovery fixture")
    graph.add_edge(
        "current", "destination", distance=10.0, wheelchair_accessible=True,
        stairs=False, slope=0.0, surface="smooth",
        door_width="not_applicable", automatic_door="not_applicable",
    )
    return graph


@pytest.fixture
def episode():
    return BlockageEpisode(
        identifier="short", original_route=("current", "destination"),
        natural_duration=2.0, intervention_delay=5.0,
        intervention_succeeds=True, deadline=25.0, speed=1.0,
        wait_threshold=3.0,
    )


def event_times(result, kind):
    return [event.time for event in result.events if event.kind == kind]


@pytest.mark.parametrize("policy,requests", [("A", 1), ("B", 0)])
def test_immediate_notification_is_distinct_from_actionable_request(graph, episode, policy, requests):
    result = simulate_episode(graph, episode, policy)

    assert event_times(result, "resident_status") == [0]
    assert result.assistance_requests == requests
    assert len(event_times(result, "assistance_request")) == requests
    assert result.arrival_time == 12
    assert result.resident_delay == 2
    assert result.status == "COMPLETED"
    assert not result.delay_censored


@pytest.mark.parametrize("policy", ["A", "B"])
def test_zero_duration_clears_before_any_request(graph, episode, policy):
    result = simulate_episode(graph, replace(episode, natural_duration=0), policy)

    assert event_times(result, "resident_status") == [0]
    assert event_times(result, "natural_clearance") == [0]
    assert result.assistance_requests == 0
    assert result.arrival_time == 10
    assert result.resident_delay == 0


def test_zero_wait_threshold_requests_immediately(graph, episode):
    result = simulate_episode(graph, replace(episode, wait_threshold=0), "B")

    assert event_times(result, "assistance_request") == [0]


@pytest.mark.parametrize("policy,request_time,arrival", [("A", 0, 10), ("B", 3, 13)])
def test_zero_response_delay_resolves_at_request_tick(graph, episode, policy, request_time, arrival):
    episode = replace(episode, natural_duration=20, intervention_delay=0)
    result = simulate_episode(graph, episode, policy)

    assert event_times(result, "assistance_request") == [request_time]
    assert event_times(result, "intervention_success") == [request_time]
    assert result.arrival_time == arrival
    assert result.assistance_requests == 1


@pytest.mark.parametrize("duration,threshold,tick", [(3, 3, 3), (2.1, 2.8, 3)])
def test_clearance_precedes_threshold_including_shared_rounded_tick(graph, episode, duration, threshold, tick):
    result = simulate_episode(
        graph, replace(episode, natural_duration=duration, wait_threshold=threshold), "B",
    )

    assert event_times(result, "natural_clearance") == [tick]
    assert result.assistance_requests == 0


def test_fractional_intervention_and_threshold_round_up_but_travel_does_not(graph, episode):
    episode = replace(
        episode, natural_duration=20.2, intervention_delay=1.2,
        wait_threshold=2.2, speed=4,
    )
    result = simulate_episode(graph, episode, "B")

    assert event_times(result, "assistance_request") == [3]
    assert event_times(result, "intervention_success") == [5]
    assert result.arrival_time == 7.5
    assert result.events[-1].time == 7.5
    assert result.resident_delay == 5
    assert result.episode.natural_duration == 20.2
    assert result.episode.intervention_delay == 1.2


def test_intervention_failure_does_not_prevent_natural_clearance_or_retry(graph, episode):
    episode = replace(episode, natural_duration=6.2, intervention_delay=1.2, intervention_succeeds=False)
    result = simulate_episode(graph, episode, "A")

    assert event_times(result, "intervention_failure") == [2]
    assert event_times(result, "natural_clearance") == [7]
    assert result.assistance_requests == 1
    assert result.arrival_time == 17
    assert [event.state for event in result.events if event.kind == "intervention_failure"] == ["HELP_REQUESTED"]


def test_sent_request_remains_counted_after_natural_clearance(graph, episode):
    result = simulate_episode(graph, episode, "A")

    assert event_times(result, "assistance_request") == [0]
    assert event_times(result, "natural_clearance") == [2]
    assert event_times(result, "intervention_success") == []
    assert result.assistance_requests == 1


def test_natural_clearance_wins_tie_with_intervention(graph, episode):
    result = simulate_episode(graph, replace(episode, natural_duration=5), "A")

    assert event_times(result, "natural_clearance") == [5]
    assert event_times(result, "intervention_success") == []
    assert result.assistance_requests == 1


def test_arrival_exactly_at_fractional_deadline_is_completed(graph, episode):
    result = simulate_episode(graph, replace(episode, speed=4, deadline=4.5), "B")

    assert result.arrival_time == 4.5
    assert result.events[-1].time == 4.5
    assert result.status == "COMPLETED"
    assert not result.unresolved


def test_clearance_without_timely_arrival_is_censored(graph, episode):
    episode = replace(episode, natural_duration=20, intervention_succeeds=False)
    result = simulate_episode(graph, episode, "A")

    assert event_times(result, "natural_clearance") == [20]
    assert result.arrival_time is None
    assert result.events[-1].time == 25
    assert result.resident_delay == 15
    assert result.status == "UNRESOLVED"
    assert result.unresolved and result.delay_censored


def test_request_alone_does_not_resolve_episode(graph, episode):
    episode = replace(episode, natural_duration=100, intervention_succeeds=False)
    result = simulate_episode(graph, episode, "A")

    assert result.unresolved
    assert result.resident_delay == 15
    assert result.assistance_requests == 1
    assert event_times(result, "natural_clearance") == []


def test_fractional_deadline_does_not_add_recovery_check(graph, episode):
    episode = replace(episode, natural_duration=2.1, deadline=2.5, speed=10)
    result = simulate_episode(graph, episode, "B")

    assert result.unresolved
    assert result.events[-1].time == 2.5
    assert event_times(result, "natural_clearance") == []
    assert result.assistance_requests == 0
    assert result.resident_delay == 1.5


def test_no_new_request_at_deadline(graph, episode):
    episode = replace(episode, natural_duration=100, wait_threshold=10, deadline=10)
    result = simulate_episode(graph, episode, "B")

    assert result.unresolved
    assert result.assistance_requests == 0
    assert result.resident_delay == 0


def test_saved_route_suffix_distance_is_used_without_reoptimization(graph, episode):
    attrs = dict(graph.edges["current", "destination"])
    graph.add_edge("current", "middle", **dict(attrs, distance=7))
    graph.add_edge("middle", "destination", **dict(attrs, distance=8))
    episode = replace(episode, original_route=("current", "middle", "destination"))
    before = nx.node_link_data(graph, edges="edges")

    result = simulate_episode(graph, episode, "B")

    assert result.route.distance == 15
    assert result.route.nodes == ["current", "middle", "destination"]
    assert result.arrival_time == 17
    assert result.resident_delay == 2
    assert result.map_name == "synthetic recovery fixture"
    assert nx.node_link_data(graph, edges="edges") == before


def test_unknown_availability_is_not_assumed_safe(graph, episode):
    graph.edges["current", "destination"]["wheelchair_accessible"] = "unknown"
    with pytest.raises(IndeterminateAccessibilityError):
        simulate_episode(graph, episode, "A")


def test_existing_profile_unknown_policy_is_preserved(graph, episode):
    graph.edges["current", "destination"]["slope"] = "unknown"
    assert simulate_episode(graph, episode, "B").arrival_time == 12
    profile = MobilityProfile(unknown_data_policy=UnknownDataPolicy.REJECT)
    with pytest.raises(ValueError, match="admissible"):
        simulate_episode(graph, episode, "B", config=profile)


@pytest.mark.parametrize("field,value", [
    ("natural_duration", -1), ("natural_duration", float("nan")),
    ("intervention_delay", float("inf")), ("intervention_delay", -1),
    ("wait_threshold", -1), ("speed", 0), ("speed", -1),
    ("deadline", float("inf")), ("deadline", 9),
    ("intervention_succeeds", "unknown"),
])
def test_invalid_episode_inputs_are_errors(graph, episode, field, value):
    with pytest.raises(ValueError):
        simulate_episode(graph, replace(episode, **{field: value}), "A")


@pytest.mark.parametrize("route", [("current",), ("missing", "destination"), ("destination", "missing")])
def test_invalid_original_suffix_is_rejected(graph, episode, route):
    with pytest.raises(ValueError):
        simulate_episode(graph, replace(episode, original_route=route), "A")


def test_policy_c_requires_explicit_threshold(graph, episode):
    with pytest.raises(ValueError, match="policy"):
        simulate_episode(graph, episode, "C")


def test_paired_comparison_uses_identical_realizations_and_includes_censored_delay(graph, episode):
    from wheelchair_navigation.recovery import compare_ab

    episodes = (
        episode,
        replace(episode, identifier="long", natural_duration=20),
        replace(episode, identifier="failed", natural_duration=20, intervention_succeeds=False),
    )
    # A single-use iterable must not produce different episode sets per policy.
    comparison = compare_ab(graph, iter(episodes))

    assert [r.arrival_time for r in comparison["A"]["outcomes"]] == [12, 15, None]
    assert [r.arrival_time for r in comparison["B"]["outcomes"]] == [12, 18, None]
    assert [r.resident_delay for r in comparison["A"]["outcomes"]] == [2, 5, 15]
    assert [r.resident_delay for r in comparison["B"]["outcomes"]] == [2, 8, 15]
    assert comparison["A"]["mean_resident_delay"] == pytest.approx(22 / 3)
    assert comparison["B"]["mean_resident_delay"] == pytest.approx(25 / 3)
    assert comparison["A"]["mean_assistance_requests"] == 1
    assert comparison["B"]["mean_assistance_requests"] == pytest.approx(2 / 3)
    for policy in ("A", "B"):
        assert comparison[policy]["unresolved_episode_rate"] == pytest.approx(1 / 3)
        assert comparison[policy]["unresolved_count"] == 1
        assert comparison[policy]["episode_count"] == 3
        for original, result in zip(episodes, comparison[policy]["outcomes"], strict=True):
            assert result.episode is original
    assert comparison == compare_ab(graph, episodes)


def test_comparison_rejects_empty_episodes_instead_of_zero_rate(graph):
    from wheelchair_navigation.recovery import compare_ab

    with pytest.raises(ValueError, match="episode"):
        compare_ab(graph, [])


@pytest.mark.parametrize("policy,request_time", [("A", 0), ("B", 3)])
def test_future_realizations_do_not_change_prior_policy_decisions(graph, episode, policy, request_time):
    observed_prefixes = []
    for duration, response, success in [(4, 5, True), (20, 7, False), (9, 10, True)]:
        changed = replace(
            episode, natural_duration=duration, intervention_delay=response,
            intervention_succeeds=success,
        )
        result = simulate_episode(graph, changed, policy)
        assert event_times(result, "assistance_request") == [request_time]
        observed_prefixes.append(tuple(e for e in result.events if e.time <= 3))
    assert observed_prefixes[0] == observed_prefixes[1] == observed_prefixes[2]


def test_intervention_failure_at_zero_delay_waits_for_clearance(graph, episode):
    changed = replace(episode, intervention_delay=0, intervention_succeeds=False)
    result = simulate_episode(graph, changed, "A")

    assert event_times(result, "intervention_failure") == [0]
    assert event_times(result, "natural_clearance") == [2]
    assert result.arrival_time == 12
    assert result.assistance_requests == 1


def test_event_trace_has_ordered_states_and_stops_at_terminal_outcome(graph, episode):
    result = simulate_episode(graph, replace(episode, natural_duration=20), "B")

    assert [(e.time, e.kind, e.state) for e in result.events] == [
        (0, "blockage", "BLOCKED"),
        (0, "resident_status", "BLOCKED"),
        (0, "waiting", "WAITING"),
        (3, "assistance_request", "HELP_REQUESTED"),
        (8, "intervention_success", "NAVIGATING"),
        (18, "arrival", "COMPLETED"),
    ]
    assert result.events[-2].scheduled_time == 8


def test_inaccessible_original_route_is_rejected(graph, episode):
    graph.edges["current", "destination"]["stairs"] = True
    with pytest.raises(ValueError, match="admissible"):
        simulate_episode(graph, episode, "A")


@pytest.fixture
def reroute_graph(graph):
    attrs = dict(graph.edges["current", "destination"])
    graph.add_edge("current", "via", **dict(attrs, distance=7))
    graph.add_edge("via", "destination", **dict(attrs, distance=7))
    return graph


@pytest.fixture
def reroute_episode(episode):
    return replace(episode, delta_t_max=5)


def test_c_accepts_accessible_reroute_without_request_or_later_route_switch(reroute_graph, reroute_episode):
    result = simulate_episode(reroute_graph, reroute_episode, "C")

    assert result.route.nodes == ["current", "destination"]
    assert result.route.distance == 10
    assert result.selected_route.nodes == ["current", "via", "destination"]
    assert result.selected_route.distance == 14
    assert result.arrival_time == 14
    assert result.resident_delay == 4
    assert result.assistance_requests == 0
    assert [(e.time, e.kind, e.state) for e in result.events] == [
        (0, "blockage", "BLOCKED"),
        (0, "resident_status", "BLOCKED"),
        (0, "reroute_accepted", "REROUTING"),
        (0, "reroute_started", "NAVIGATING"),
        (14, "arrival", "COMPLETED"),
    ]


@pytest.mark.parametrize("reverse", [False, True])
def test_c_excludes_both_directions_of_blocked_edge_and_preserves_graph(reroute_graph, reroute_episode, reverse):
    from copy import deepcopy

    reroute_graph.graph["source_trace"] = {"nested": [1, 2]}
    before = deepcopy(nx.node_link_data(reroute_graph, edges="edges"))
    if reverse:
        reroute_episode = replace(reroute_episode, original_route=("destination", "current"))
    result = simulate_episode(reroute_graph, reroute_episode, "C")

    assert result.selected_route.nodes[0] == reroute_episode.original_route[0]
    assert result.selected_route.nodes[-1] == reroute_episode.original_route[-1]
    assert result.selected_route.distance == 14
    assert all(
        frozenset((a, b)) != frozenset(("current", "destination"))
        for a, b in zip(result.selected_route.nodes, result.selected_route.nodes[1:])
    )
    assert nx.node_link_data(reroute_graph, edges="edges") == before


@pytest.mark.parametrize("alternative", ["absent", "stairs", "unknown_edge", "unknown_node"])
def test_c_fallback_distinguishes_indeterminate_from_unavailable(reroute_graph, reroute_episode, alternative):
    if alternative == "absent":
        reroute_graph.remove_edge("current", "via")
    elif alternative == "stairs":
        reroute_graph.edges["current", "via"]["stairs"] = True
    elif alternative == "unknown_edge":
        reroute_graph.edges["current", "via"]["wheelchair_accessible"] = "unknown"
    else:
        reroute_graph.nodes["via"]["wheelchair_accessible"] = "unknown"
    episode = replace(reroute_episode, natural_duration=20, wait_threshold=2.2, intervention_delay=1.2)
    result = simulate_episode(reroute_graph, episode, "C")
    baseline = simulate_episode(reroute_graph, episode, "B")

    reason = "reroute_indeterminate" if alternative.startswith("unknown") else "reroute_unavailable"
    assert event_times(result, reason) == [0]
    assert result.events[2].detail
    assert result.selected_route.nodes == list(episode.original_route)
    assert event_times(result, "assistance_request") == [3]
    assert result.arrival_time == baseline.arrival_time == 15
    assert result.resident_delay == baseline.resident_delay == 5
    assert result.assistance_requests == baseline.assistance_requests == 1


@pytest.mark.parametrize("limit,accepted", [(1, True), (0.999, False)])
def test_c_acceptance_boundary_uses_distance_divided_by_speed(reroute_graph, reroute_episode, limit, accepted):
    episode = replace(reroute_episode, delta_t_max=limit, speed=4)
    result = simulate_episode(reroute_graph, episode, "C")

    assert result.arrival_time == (3.5 if accepted else 4.5)
    assert result.resident_delay == (1 if accepted else 2)
    assert event_times(result, "reroute_accepted" if accepted else "reroute_rejected") == [0]


def test_c_excessive_detour_falls_back_to_b_without_resetting_wait(reroute_graph, reroute_episode):
    episode = replace(reroute_episode, delta_t_max=3, natural_duration=20)
    result = simulate_episode(reroute_graph, episode, "C")

    assert event_times(result, "reroute_rejected") == [0]
    assert event_times(result, "assistance_request") == [3]
    assert result.arrival_time == 18
    assert result.resident_delay == 8
    assert result.assistance_requests == 1


def test_c_accepts_negative_additional_time_against_saved_original_suffix(graph, reroute_episode):
    attrs = dict(graph.edges["current", "destination"])
    graph.add_edge("current", "original_next", **dict(attrs, distance=6))
    graph.add_edge("original_next", "destination", **dict(attrs, distance=6))
    episode = replace(
        reroute_episode, original_route=("current", "original_next", "destination"), delta_t_max=0,
    )
    result = simulate_episode(graph, episode, "C")

    assert result.route.distance == 12
    assert result.selected_route.nodes == ["current", "destination"]
    assert result.arrival_time == 10
    assert result.resident_delay == 0
    assert result.assistance_requests == 0


@pytest.mark.parametrize("deadline,arrival,delay", [(3.5, 3.5, 1), (3.4, None, 0.9)])
def test_c_continuous_arrival_and_deadline_censoring(reroute_graph, reroute_episode, deadline, arrival, delay):
    episode = replace(reroute_episode, speed=4, deadline=deadline)
    result = simulate_episode(reroute_graph, episode, "C")

    assert result.arrival_time == arrival
    assert result.resident_delay == pytest.approx(delay)
    assert result.unresolved == result.delay_censored == (arrival is None)
    assert result.events[-1].time == deadline
    assert result.assistance_requests == 0


def test_c_clearance_at_zero_skips_replanning(reroute_graph, reroute_episode):
    result = simulate_episode(reroute_graph, replace(reroute_episode, natural_duration=0), "C")

    assert result.selected_route.nodes == ["current", "destination"]
    assert result.arrival_time == 10
    assert result.assistance_requests == 0
    assert not any(e.kind.startswith("reroute_") for e in result.events)


def test_c_fallback_clearance_still_precedes_threshold(graph, reroute_episode):
    result = simulate_episode(graph, replace(reroute_episode, natural_duration=3), "C")

    assert event_times(result, "reroute_unavailable") == [0]
    assert event_times(result, "natural_clearance") == [3]
    assert result.assistance_requests == 0
    assert result.arrival_time == 13


def test_c_fallback_supports_zero_threshold_and_response(graph, reroute_episode):
    episode = replace(reroute_episode, wait_threshold=0, intervention_delay=0)
    result = simulate_episode(graph, episode, "C")

    assert event_times(result, "assistance_request") == [0]
    assert event_times(result, "intervention_success") == [0]
    assert result.arrival_time == 10
    assert result.assistance_requests == 1


def test_c_reuses_profile_slope_limit(reroute_graph, reroute_episode):
    from wheelchair_navigation.routing import SLOPE_SENSITIVE_PROFILE

    reroute_graph.edges["current", "via"]["slope"] = 0.05
    assert simulate_episode(reroute_graph, reroute_episode, "C").arrival_time == 14
    result = simulate_episode(reroute_graph, reroute_episode, "C", config=SLOPE_SENSITIVE_PROFILE)

    assert event_times(result, "reroute_unavailable") == [0]
    assert result.arrival_time == 12
    assert result.profile is SLOPE_SENSITIVE_PROFILE


def test_c_preserves_unknown_attribute_allow_and_reject_policies(reroute_graph, reroute_episode):
    reroute_graph.edges["current", "via"]["slope"] = "unknown"
    allowed = simulate_episode(reroute_graph, reroute_episode, "C")
    rejected = simulate_episode(
        reroute_graph, reroute_episode, "C",
        config=MobilityProfile(unknown_data_policy=UnknownDataPolicy.REJECT),
    )

    assert allowed.arrival_time == 14
    assert allowed.selected_route.unknown_attribute_count == 1
    assert rejected.arrival_time == 12
    assert event_times(rejected, "reroute_unavailable") == [0]


def test_c_uses_shortest_admissible_distance_not_generalized_cost(reroute_graph, reroute_episode):
    attrs = dict(reroute_graph.edges["current", "via"])
    reroute_graph.edges["current", "via"]["surface"] = "rough"
    reroute_graph.add_edge("current", "smooth_via", **dict(attrs, distance=8))
    reroute_graph.add_edge("smooth_via", "destination", **dict(attrs, distance=8))
    result = simulate_episode(reroute_graph, reroute_episode, "C")

    assert result.selected_route.nodes == ["current", "via", "destination"]
    assert result.arrival_time == 14


@pytest.mark.parametrize("limit", [None, -1, float("nan"), float("inf"), True, "5"])
def test_c_requires_finite_nonnegative_explicit_acceptance_limit(graph, episode, limit):
    with pytest.raises(ValueError, match="delta_t_max"):
        simulate_episode(graph, replace(episode, delta_t_max=limit), "C")


def test_unknown_policy_is_rejected(graph, episode):
    with pytest.raises(ValueError, match="policy"):
        simulate_episode(graph, episode, "E")


def test_step2_outcome_constructor_remains_compatible(graph, episode):
    from wheelchair_navigation.recovery import RecoveryOutcome

    result = simulate_episode(graph, episode, "A")
    legacy = RecoveryOutcome(
        result.episode, result.policy, result.map_name, result.profile,
        result.route, result.events, result.arrival_time, result.resident_delay,
        result.assistance_requests, result.unresolved,
    )

    assert legacy.status == "COMPLETED"
    assert legacy.arrival_time == 12


def test_abc_comparison_shares_inputs_and_reproduces_design_examples(reroute_graph, reroute_episode):
    from wheelchair_navigation.recovery import compare_ab, compare_policies

    episodes = (
        reroute_episode,
        replace(reroute_episode, identifier="long", natural_duration=20),
        replace(reroute_episode, identifier="failed", natural_duration=20, intervention_succeeds=False),
    )
    comparison = compare_policies(reroute_graph, iter(episodes), policies=("A", "B", "C"))

    assert [r.arrival_time for r in comparison["A"]["outcomes"]] == [12, 15, None]
    assert [r.arrival_time for r in comparison["B"]["outcomes"]] == [12, 18, None]
    assert [r.arrival_time for r in comparison["C"]["outcomes"]] == [14, 14, 14]
    assert [r.resident_delay for r in comparison["C"]["outcomes"]] == [4, 4, 4]
    assert comparison["C"]["mean_assistance_requests"] == 0
    assert comparison["C"]["unresolved_episode_rate"] == 0
    for policy in ("A", "B", "C"):
        for original, result in zip(episodes, comparison[policy]["outcomes"], strict=True):
            assert result.episode is original
    assert compare_ab(reroute_graph, episodes) == {k: comparison[k] for k in ("A", "B")}


# D integration uses fixed priors chosen independently of each realized episode.
def d_atom(tick):
    return (0.0,) * tick + (1.0,)


@pytest.fixture
def d_graph(reroute_graph):
    reroute_graph.edges["current", "via"]["distance"] = 19
    reroute_graph.edges["via", "destination"]["distance"] = 19
    return reroute_graph


@pytest.fixture
def d_episode(episode):
    return replace(episode, natural_duration=100, intervention_delay=0,
                   intervention_succeeds=False, deadline=240)


@pytest.fixture
def d_options():
    from wheelchair_navigation.policy_d import mixture

    return dict(natural_pmf=mixture((d_atom(5), d_atom(100)), (0.5, 0.5)),
                response_pmf=d_atom(0), success_probability=0.9, request_cost=20)


def test_d_executes_wait_request_then_reroute(d_graph, d_episode, d_options):
    from wheelchair_navigation.policy_d import Schedule

    result = simulate_episode(d_graph, d_episode, "D", policy_d_options=d_options)
    assert result.policy_d_result.evaluation.schedule == Schedule(10, 20)
    assert event_times(result, "resident_status") == [0]
    assert event_times(result, "waiting") == [0]
    assert event_times(result, "assistance_request") == [10]
    assert event_times(result, "reroute_started") == [20]
    assert event_times(result, "intervention_failure") == []
    assert result.assistance_requests == 1
    assert result.arrival_time == 58
    assert result.resident_delay == 48
    assert not result.unresolved


@pytest.mark.parametrize("duration,requests,arrival", [(0, 0, 10), (5, 0, 15),
                                                      (10, 0, 20), (20, 1, 30)])
def test_d_natural_clearance_precedes_timers(d_graph, d_episode, d_options, duration, requests, arrival):
    result = simulate_episode(d_graph, replace(d_episode, natural_duration=duration),
                              "D", policy_d_options=d_options)
    assert result.assistance_requests == requests
    assert result.arrival_time == arrival
    assert not event_times(result, "reroute_started")
    if duration == 0:
        assert result.policy_d_result is None


@pytest.mark.parametrize("response,arrival", [(0, 20), (9.2, 30), (10, 30)])
def test_d_intervention_precedes_reroute_including_zero_delay(d_graph, d_episode, d_options, response, arrival):
    result = simulate_episode(d_graph, replace(d_episode, intervention_delay=response,
                                              intervention_succeeds=True), "D",
                              policy_d_options=d_options)
    assert event_times(result, "assistance_request") == [10]
    assert event_times(result, "intervention_success") == [arrival - 10]
    assert not event_times(result, "reroute_started")
    assert result.arrival_time == arrival
    assert result.resident_delay == arrival - 10


def test_d_request_has_no_failure_feedback_or_retries(graph, d_episode):
    result = simulate_episode(graph, replace(d_episode, natural_duration=200), "D")
    assert event_times(result, "assistance_request") == [20]
    assert not event_times(result, "intervention_failure")
    assert result.assistance_requests == 1
    assert result.arrival_time == 210


@pytest.mark.parametrize("availability,status", [("absent", "unavailable"),
                                                ("stairs", "unavailable"),
                                                ("unknown", "indeterminate")])
def test_d_route_statuses_remain_distinct(d_graph, d_episode, availability, status):
    if availability == "absent":
        d_graph.remove_edge("current", "via")
    elif availability == "stairs":
        d_graph.edges["current", "via"]["stairs"] = True
    else:
        d_graph.edges["current", "via"]["wheelchair_accessible"] = "unknown"
    result = simulate_episode(d_graph, d_episode, "D")
    assert next(e for e in result.events if e.kind == "d_alternative").detail.startswith(status)
    assert result.selected_route == result.route
    assert result.policy_d_result.evaluation.schedule.t_reroute == float("inf")


@pytest.mark.parametrize("cap,rerouted", [(27.999, False), (28, True), (60, True)])
def test_d_common_cap_is_separate_from_c_threshold(d_graph, d_episode, cap, rerouted):
    result = simulate_episode(d_graph, replace(d_episode, delta_t_max=0), "D",
                              policy_d_options=dict(common_detour_cap=cap))
    assert bool(event_times(result, "reroute_started")) == rerouted


@pytest.mark.parametrize("deadline,arrival", [(37.9, None), (38, 38)])
def test_d_rejects_late_reroute_and_preserves_exact_deadline(d_graph, d_episode, deadline, arrival):
    result = simulate_episode(d_graph, replace(d_episode, deadline=deadline), "D")
    assert result.arrival_time == arrival
    assert result.unresolved == (arrival is None)
    assert result.resident_delay == pytest.approx(deadline - 10)
    assert bool(event_times(result, "reroute_started")) == (arrival is not None)


def test_d_fractional_clearance_and_continuous_travel(graph, d_episode):
    result = simulate_episode(graph, replace(d_episode, natural_duration=2.1, speed=4), "D")
    assert event_times(result, "natural_clearance") == [3]
    assert result.arrival_time == 5.5
    assert result.resident_delay == 3


@pytest.mark.parametrize("has_alternative,action", [(True, "reroute"), (False, "request_assistance")])
def test_d_mismatch_at_next_decision_epoch(d_graph, d_episode, has_alternative, action):
    if not has_alternative:
        d_graph.remove_edge("current", "via")
    result = simulate_episode(d_graph, d_episode, "D", policy_d_options=dict(natural_pmf=d_atom(5)))
    fallbacks = [e for e in result.events if e.kind == "model_mismatch_fallback"]
    assert fallbacks[0].time == 10
    assert fallbacks[0].detail == f"zero_probability_observation; action={action}"
    assert event_times(result, "reroute_started" if has_alternative else "assistance_request") == [10]


def test_d_invalid_prior_fallback_is_logged(d_graph, d_episode):
    result = simulate_episode(d_graph, d_episode, "D", policy_d_options=dict(natural_pmf=(0.8,)))
    assert result.policy_d_result.status == "model_mismatch_fallback"
    fallback = next(e for e in result.events if e.kind == "model_mismatch_fallback")
    assert fallback.time == 0
    assert fallback.detail == "invalid_probability_model; action=reroute"


def test_d_impossible_pending_state_waits_without_duplicate_request(graph, d_episode):
    options = dict(natural_pmf=d_atom(100), response_pmf=d_atom(0), success_probability=1, request_cost=0)
    result = simulate_episode(graph, d_episode, "D", policy_d_options=options)
    assert event_times(result, "assistance_request") == [0]
    fallback = next(e for e in result.events if e.kind == "model_mismatch_fallback")
    assert fallback.time == 10
    assert fallback.detail == "zero_probability_observation; action=wait"
    assert result.assistance_requests == 1


@pytest.mark.parametrize("reverse", [False, True])
def test_d_preserves_graph_profile_and_blocked_edge_exclusion(d_graph, d_episode, reverse):
    from copy import deepcopy
    from wheelchair_navigation.routing import SLOPE_SENSITIVE_PROFILE

    before = deepcopy(nx.node_link_data(d_graph, edges="edges"))
    if reverse:
        d_episode = replace(d_episode, original_route=tuple(reversed(d_episode.original_route)))
    result = simulate_episode(d_graph, d_episode, "D", config=SLOPE_SENSITIVE_PROFILE)
    assert result.profile is SLOPE_SENSITIVE_PROFILE
    assert result.selected_route.nodes == [*d_episode.original_route[:1], "via", d_episode.original_route[-1]]
    assert nx.node_link_data(d_graph, edges="edges") == before


def test_d_optimizer_and_mismatch_inputs_exclude_hidden_realizations(d_graph, d_episode, d_options, monkeypatch):
    from wheelchair_navigation import recovery

    optimize, mismatch = recovery.optimize_schedule, recovery.model_mismatch_fallback
    calls = []
    def checked_optimize(*args, **kwargs):
        calls.append((args, kwargs))
        return optimize(*args, **kwargs)
    def checked_mismatch(*args, **kwargs):
        assert set(kwargs) <= {"alternative_status", "deadline", "common_detour_cap", "observed_time",
                               "request_time", "natural_pmf", "response_pmf", "success_probability"}
        return mismatch(*args, **kwargs)
    monkeypatch.setattr(recovery, "optimize_schedule", checked_optimize)
    monkeypatch.setattr(recovery, "model_mismatch_fallback", checked_mismatch)
    prefixes = []
    for index, (duration, response, succeeds) in enumerate(((100, 0, False), (99, 20, True), (98, 30, False))):
        result = simulate_episode(d_graph, replace(d_episode, identifier=f"hidden:{index}",
                                                   natural_duration=duration, intervention_delay=response,
                                                   intervention_succeeds=succeeds), "D", policy_d_options=d_options)
        prefixes.append(tuple(e for e in result.events if e.time <= 10))
    assert calls[0] == calls[1] == calls[2]
    args, kwargs = calls[0]
    assert args == (10, 38)
    assert set(kwargs) == {"alternative_status", "deadline", *d_options}
    assert prefixes[0] == prefixes[1] == prefixes[2]


def test_d_weighted_simulation_matches_mathematics_for_fixed_schedule(d_graph, d_episode, monkeypatch):
    from itertools import product
    from wheelchair_navigation import recovery
    from wheelchair_navigation.policy_d import OptimizationResult, Schedule, evaluate_schedule

    # Sixteen finite combinations, no random draws. Full-support test priors
    # ensure no mismatch override while executing the fixed schedule.
    natural = (0.1, 0.2, 0.3, 0.4)
    response = (0.5, 0.5)
    options = dict(natural_pmf=natural, response_pmf=response, success_probability=0.75,
                   decision_interval=1)
    schedule = Schedule(0, 2)
    d_graph.edges["current", "destination"]["distance"] = 1.25
    d_graph.edges["current", "via"]["distance"] = 1
    d_graph.edges["via", "destination"]["distance"] = 1
    expected = evaluate_schedule(schedule, 1.25, 2, alternative_status="admissible", deadline=4, **options)
    monkeypatch.setattr(recovery, "optimize_schedule", lambda *a, **kw: OptimizationResult("optimized", expected))
    totals = [0.0, 0.0, 0.0]
    for (x, px), (y, py), (success, ps) in product(enumerate(natural), enumerate(response),
                                                  ((True, 0.75), (False, 0.25))):
        episode = replace(d_episode, natural_duration=x, intervention_delay=y,
                          intervention_succeeds=success, deadline=4)
        result = simulate_episode(d_graph, episode, "D", policy_d_options=options)
        assert not event_times(result, "model_mismatch_fallback")
        for index, value in enumerate((result.resident_delay, result.assistance_requests, result.unresolved)):
            totals[index] += px * py * ps * value
    assert totals == pytest.approx([expected.expected_delay, expected.expected_requests,
                                    expected.unresolved_probability])


def test_d_paired_comparison_reuses_inputs_and_preserves_abc(d_graph, d_episode, d_options):
    from wheelchair_navigation.policy_d import Schedule
    from wheelchair_navigation.recovery import compare_policies

    episodes = (replace(d_episode, delta_t_max=60),
                replace(d_episode, identifier="early", delta_t_max=60, natural_duration=5))
    baseline = compare_policies(d_graph, episodes, policies=("A", "B", "C"))
    comparison = compare_policies(d_graph, iter(episodes), policies=("A", "B", "C", "D"),
                                   policy_d_options=d_options)
    assert {key: comparison[key] for key in baseline} == baseline
    assert comparison["D"]["outcomes"][0].policy_d_result.evaluation.schedule == Schedule(10, 20)
    for results in comparison.values():
        assert all(outcome.episode is episode for outcome, episode in zip(results["outcomes"], episodes))


@pytest.mark.parametrize("kwargs", [dict(common_detour_cap=27), dict(deadline=37)])
def test_d_mismatch_does_not_relax_route_constraints(d_graph, d_episode, kwargs):
    options = dict(natural_pmf=d_atom(5), **{k: v for k, v in kwargs.items() if k != "deadline"})
    episode = replace(d_episode, deadline=kwargs.get("deadline", 240))
    result = simulate_episode(d_graph, episode, "D", policy_d_options=options)
    assert not event_times(result, "reroute_started")
    assert event_times(result, "assistance_request") == [10]


def test_d_natural_clearance_wins_pending_success_tie(d_graph, d_episode, d_options):
    episode = replace(d_episode, natural_duration=20, intervention_delay=10, intervention_succeeds=True)
    result = simulate_episode(d_graph, episode, "D", policy_d_options=d_options)
    assert event_times(result, "natural_clearance") == [20]
    assert not event_times(result, "intervention_success")


@pytest.mark.parametrize("attribute,value,profile,status", [
    ("slope", 0.05, "slope_sensitive", "unavailable"),
    ("slope", "unknown", "balanced", "admissible"),
    ("slope", "unknown", "reject", "unavailable"),
])
def test_d_reuses_profile_and_unknown_attribute_semantics(d_graph, d_episode, attribute, value, profile, status):
    from wheelchair_navigation.routing import PROTOTYPE_PROFILES

    d_graph.edges["current", "via"][attribute] = value
    config = (MobilityProfile(unknown_data_policy=UnknownDataPolicy.REJECT) if profile == "reject"
              else PROTOTYPE_PROFILES[profile])
    result = simulate_episode(d_graph, d_episode, "D", config=config)
    assert next(e for e in result.events if e.kind == "d_alternative").detail.startswith(status)
