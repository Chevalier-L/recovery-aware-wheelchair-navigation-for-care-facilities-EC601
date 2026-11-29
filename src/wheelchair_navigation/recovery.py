"""Scripted, synthetic A/B/C/D recovery; no motion control or random sampling."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from math import ceil, floor, inf, isfinite

import networkx as nx

from .policy_d import OptimizationResult, Schedule, model_mismatch_fallback, optimize_schedule
from .routing import (
    DEFAULT_CONFIG,
    IndeterminateAccessibilityError,
    MobilityProfile,
    Route,
    evaluate_route,
    shortest_accessible_path,
)


@dataclass(frozen=True)
class BlockageEpisode:
    """One predefined event realization and saved route suffix from the blockage.

    Times are seconds and speed is metres/second. The intervention outcome is
    predefined, rather than sampled from p_fail. The suffix starts at the
    current node; its first edge is blocked and its last node is the destination.
    """

    identifier: str
    original_route: tuple[str, ...]
    natural_duration: float
    intervention_delay: float
    intervention_succeeds: bool
    deadline: float
    speed: float
    wait_threshold: float
    delta_t_max: float | None = None


@dataclass(frozen=True)
class RecoveryEvent:
    """Observed time/state, with the unrounded event time where applicable."""

    time: float
    kind: str
    state: str
    scheduled_time: float | None = None
    detail: str | None = None


@dataclass(frozen=True)
class RecoveryOutcome:
    """Original baseline in route; simulator records travel in selected_route."""

    episode: BlockageEpisode
    policy: str
    map_name: str
    profile: MobilityProfile
    route: Route
    events: tuple[RecoveryEvent, ...]
    arrival_time: float | None
    resident_delay: float
    assistance_requests: int
    unresolved: bool
    selected_route: Route | None = None
    policy_d_result: OptimizationResult | None = None
    fixed_schedule: Schedule | None = None

    @property
    def status(self) -> str:
        return "UNRESOLVED" if self.unresolved else "COMPLETED"

    @property
    def delay_censored(self) -> bool:
        return self.unresolved


def immediate_assistance(*, elapsed: float, wait_threshold: float, request_sent: bool) -> bool:
    """Policy A: request once when blocked; no future event inputs are available."""
    return not request_sent


def fixed_delay_assistance(*, elapsed: float, wait_threshold: float, request_sent: bool) -> bool:
    """Policy B: request once when the observed wait reaches the threshold."""
    return not request_sent and elapsed >= wait_threshold


def reroute_first_recovery(
    graph: nx.Graph,
    original_route: Route,
    *,
    config: MobilityProfile,
    speed: float,
    delta_t_max: float,
) -> tuple[Route | None, str, str]:
    """Policy C: select an edge-avoiding route using no future event information.

    Unavailable means no admissible route under the model, not physical proof
    of inaccessibility. Indeterminate availability is recorded separately.
    """
    local_graph = graph.copy()
    local_graph.remove_edge(*original_route.nodes[:2])
    try:
        alternative = shortest_accessible_path(
            local_graph, original_route.nodes[0], original_route.nodes[-1], config,
        )
    except IndeterminateAccessibilityError as error:
        return None, "reroute_indeterminate", str(error)
    except ValueError as error:
        return None, "reroute_unavailable", str(error)
    delta_t = (alternative.distance - original_route.distance) / speed
    detail = f"Additional travel time {delta_t:g} s; limit {delta_t_max:g} s"
    if delta_t <= delta_t_max:
        return alternative, "reroute_accepted", detail
    return None, "reroute_rejected", detail


def _fixed_schedule(schedule, *, interval, cap, original_time, alternative_time, status, deadline):
    """Validate fixed timers without consulting any probability model."""
    if not isinstance(schedule, Schedule):
        raise ValueError("D-lite requires an explicit fixed Schedule")
    if not isinstance(interval, int) or isinstance(interval, bool) or interval <= 0:
        raise ValueError("decision interval must be a positive integer")
    if not isfinite(cap) or cap < 0:
        raise ValueError("common detour cap must be finite and nonnegative")
    h, r = schedule.t_help, schedule.t_reroute
    for timer in (h, r):
        if timer != inf and (not isfinite(timer) or timer < 0 or timer % interval):
            raise ValueError("fixed timers must be nonnegative decision epochs or infinity")
    if h == r != inf:
        raise ValueError("request and reroute cannot consume the same opportunity")
    if r < h:
        h = inf
    if (r != inf and (status != "admissible" or alternative_time - original_time > cap
                      or r + alternative_time > deadline)):
        r = inf
    return Schedule(h, r)


def simulate_episode(
    graph: nx.Graph,
    episode: BlockageEpisode,
    policy: str,
    *,
    config: MobilityProfile = DEFAULT_CONFIG,
    policy_d_options: dict | None = None,
    fixed_schedule: Schedule | None = None,
) -> RecoveryOutcome:
    """Simulate one blockage using 1-second recovery checks and exact travel.

    Only the simulator sees the event realization. Assistance policies receive
    elapsed time, the waiting threshold, and whether a request was sent. C sees
    the graph, original route, profile, speed, and explicit acceptance limit.
    D receives only route times/status, the deadline, and predefined optimizer
    options. Its mismatch checks also receive elapsed time and request time.
    The original graph and V0.7 route semantics are unchanged.
    """
    if policy not in ("A", "B", "C", "D", "D-lite"):
        raise ValueError("policy must be A, B, C, D, or D-lite")
    for name in ("natural_duration", "intervention_delay", "deadline", "speed", "wait_threshold"):
        value = getattr(episode, name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and nonnegative")
    if episode.speed == 0:
        raise ValueError("speed must be positive")
    if policy == "C" and (
        isinstance(episode.delta_t_max, bool)
        or not isinstance(episode.delta_t_max, (int, float))
        or not isfinite(episode.delta_t_max)
        or episode.delta_t_max < 0
    ):
        raise ValueError("policy C requires finite nonnegative delta_t_max")
    if not isinstance(episode.intervention_succeeds, bool):
        raise ValueError("intervention_succeeds must be a predefined Boolean outcome")
    if not isinstance(episode.original_route, tuple) or len(episode.original_route) < 2:
        raise ValueError("original_route must be a tuple containing at least one edge")
    if any(not graph.has_edge(a, b) for a, b in zip(episode.original_route, episode.original_route[1:])):
        raise ValueError("original_route must be a connected saved route suffix")

    route = evaluate_route(graph, episode.original_route, config)
    if route.availability_status == "indeterminate":
        raise IndeterminateAccessibilityError("Original route has unknown wheelchair availability")
    if route.generalized_cost is None:
        raise ValueError("Original route is not admissible under the selected profile")
    baseline_time = route.distance / episode.speed
    if not isfinite(baseline_time) or baseline_time <= 0 or episode.deadline < baseline_time:
        raise ValueError("deadline must be at least the positive, finite original travel time")

    decide = immediate_assistance if policy == "A" else fixed_delay_assistance
    events = [
        RecoveryEvent(0, "blockage", "BLOCKED"),
        RecoveryEvent(0, "resident_status", "BLOCKED"),
    ]
    natural_tick = ceil(episode.natural_duration)
    intervention_time = None
    intervention_tick = None
    request_sent = False
    request_time = None
    resumed_at = None
    selected_route = route
    d_result = None
    effective_fixed_schedule = None

    for tick in range(floor(episode.deadline) + 1):
        # Natural clearance wins ties with both intervention and new requests.
        if tick == natural_tick:
            events.append(RecoveryEvent(tick, "natural_clearance", "NAVIGATING", episode.natural_duration))
            resumed_at = tick
            break

        d_request = False
        if policy in ("D", "D-lite"):
            # A pending success is observed before any D decision at this tick.
            # Latent failures never enter D's observations or its event trace.
            if tick == intervention_tick and episode.intervention_succeeds:
                events.append(RecoveryEvent(tick, "intervention_success", "NAVIGATING", intervention_time))
                resumed_at = tick
                break
            if tick == 0:
                local_graph = graph.copy()
                local_graph.remove_edge(*route.nodes[:2])
                alternative = None
                try:
                    alternative = shortest_accessible_path(local_graph, route.nodes[0], route.nodes[-1], config)
                    alternative_status, detail = "admissible", "Accessible alternative found"
                except IndeterminateAccessibilityError as error:
                    alternative_status, detail = "indeterminate", str(error)
                except ValueError as error:
                    alternative_status, detail = "unavailable", str(error)
                alternative_time = None if alternative is None else alternative.distance / episode.speed
                events.append(RecoveryEvent(tick, "d_alternative", "BLOCKED",
                                            detail=f"{alternative_status}; {detail}"))
                options = dict(policy_d_options or {})
                route_facts = dict(alternative_status=alternative_status, deadline=episode.deadline)
                interval = options.get("decision_interval", 10)
                schedule = None
                if policy == "D-lite":
                    if set(options) - {"decision_interval", "common_detour_cap"}:
                        raise ValueError("D-lite accepts only interval and cap, not model options")
                    schedule = effective_fixed_schedule = _fixed_schedule(
                        fixed_schedule, interval=interval, cap=options.get("common_detour_cap", 60),
                        original_time=baseline_time, alternative_time=alternative_time,
                        status=alternative_status, deadline=episode.deadline,
                    )
                else:
                    d_result = optimize_schedule(baseline_time, alternative_time, **route_facts, **options)
                    model_options = {key: options[key] for key in (
                        "common_detour_cap", "natural_pmf", "response_pmf", "success_probability",
                    ) if key in options}
                    if d_result.evaluation is not None:
                        schedule = d_result.evaluation.schedule
                if schedule is not None:
                    events.append(RecoveryEvent(tick, "d_schedule", "BLOCKED", detail=(
                        f"t_help={schedule.t_help:g}; t_reroute={schedule.t_reroute:g}"
                    )))
            if tick < episode.deadline and tick % interval == 0:
                fallback = d_result.fallback if policy == "D" and tick == 0 else None
                if policy == "D" and fallback is None:
                    fallback = model_mismatch_fallback(
                        baseline_time, alternative_time, **route_facts, **model_options,
                        observed_time=tick, request_time=request_time,
                    )
                state = "HELP_REQUESTED" if request_sent else "BLOCKED"
                if fallback is not None:
                    action = fallback.action
                    events.append(RecoveryEvent(tick, fallback.status, state,
                                                detail=f"{fallback.reason}; action={action}"))
                elif schedule is not None:
                    action = ("request_assistance" if tick == schedule.t_help and not request_sent
                              else "reroute" if tick == schedule.t_reroute else "wait")
                else:
                    # An initial mismatch never invents a replacement schedule.
                    action = "wait"
                events.append(RecoveryEvent(tick, "d_decision", state, detail=action))
                if action == "reroute":
                    selected_route = alternative
                    events.append(RecoveryEvent(tick, "reroute_started", "NAVIGATING"))
                    resumed_at = tick
                    break
                d_request = action == "request_assistance" and not request_sent

        if policy == "C" and tick == 0:
            alternative, kind, detail = reroute_first_recovery(
                graph, route, config=config, speed=episode.speed,
                delta_t_max=episode.delta_t_max,
            )
            events.append(RecoveryEvent(
                tick, kind, "REROUTING" if alternative is not None else "BLOCKED",
                detail=detail,
            ))
            if alternative is not None:
                selected_route = alternative
                events.append(RecoveryEvent(tick, "reroute_started", "NAVIGATING"))
                resumed_at = tick
                break

        if tick < episode.deadline and (d_request if policy in ("D", "D-lite") else decide(
            elapsed=tick, wait_threshold=episode.wait_threshold, request_sent=request_sent,
        )):
            request_sent = True
            request_time = tick
            intervention_time = tick + episode.intervention_delay
            intervention_tick = ceil(intervention_time)
            events.append(RecoveryEvent(tick, "assistance_request", "HELP_REQUESTED"))
        elif tick == 0:
            events.append(RecoveryEvent(tick, "waiting", "WAITING"))

        # Also handles R=0 on the same tick as a newly counted request.
        if tick == intervention_tick:
            if episode.intervention_succeeds:
                events.append(RecoveryEvent(tick, "intervention_success", "NAVIGATING", intervention_time))
                resumed_at = tick
                break
            if policy not in ("D", "D-lite"):
                events.append(RecoveryEvent(tick, "intervention_failure", "HELP_REQUESTED", intervention_time))

    planned_arrival = None if resumed_at is None else resumed_at + selected_route.distance / episode.speed
    arrival = planned_arrival if planned_arrival is not None and planned_arrival <= episode.deadline else None
    unresolved = arrival is None
    end_time = episode.deadline if unresolved else arrival
    events.append(RecoveryEvent(
        end_time, "deadline" if unresolved else "arrival",
        "UNRESOLVED" if unresolved else "COMPLETED",
    ))
    return RecoveryOutcome(
        episode=episode, policy=policy, map_name=str(graph.graph.get("name", "")),
        profile=config, route=route, selected_route=selected_route,
        events=tuple(events), arrival_time=arrival,
        resident_delay=max(0.0, end_time - baseline_time),
        assistance_requests=int(request_sent), unresolved=unresolved,
        policy_d_result=d_result,
        fixed_schedule=effective_fixed_schedule,
    )


def compare_policies(
    graph: nx.Graph,
    episodes: Iterable[BlockageEpisode],
    *,
    config: MobilityProfile = DEFAULT_CONFIG,
    policies: tuple[str, ...] = ("A", "B"),
    policy_d_options: dict | None = None,
) -> dict[str, dict]:
    """Return paired outcomes and metrics for explicitly selected policies.

    Materialize once so even a single-use iterable supplies identical realized
    inputs to all selected policies. Mean delay includes censored outcomes;
    unresolved_episode_rate is a proportion, not a percentage.
    """
    episodes = tuple(episodes)
    if not episodes:
        raise ValueError("At least one predefined episode is required")
    comparison = {}
    for policy in policies:
        outcomes = tuple(simulate_episode(
            graph, episode, policy, config=config, policy_d_options=policy_d_options,
        ) for episode in episodes)
        count = len(outcomes)
        unresolved_count = sum(result.unresolved for result in outcomes)
        comparison[policy] = {
            "outcomes": outcomes,
            "episode_count": count,
            "mean_resident_delay": sum(result.resident_delay for result in outcomes) / count,
            "mean_assistance_requests": sum(result.assistance_requests for result in outcomes) / count,
            "unresolved_count": unresolved_count,
            "unresolved_episode_rate": unresolved_count / count,
        }
    return comparison


# Preserve the Step 2 entry point and its A/B defaults.
compare_ab = compare_policies
