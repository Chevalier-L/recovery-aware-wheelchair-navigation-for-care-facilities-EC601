"""Reproducible evaluation helpers for the three V0.3 scenarios."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import networkx as nx

from .routing import (
    PROTOTYPE_PROFILES,
    MobilityProfile,
    Route,
    shortest_accessible_path,
    standard_shortest_path,
    wheelchair_optimal_path,
)
from .provenance import DEFAULT_STALE_AFTER_DAYS


@dataclass(frozen=True)
class ScenarioDefinition:
    identifier: str
    title: str
    start: str
    destination: str
    profiles: tuple[str, ...]


@dataclass(frozen=True)
class ScenarioEvaluation:
    scenario: ScenarioDefinition
    profile: MobilityProfile
    shortest: Route
    accessible_shortest: Route
    optimal: Route

    @property
    def detour_ratio(self) -> float:
        return self.optimal.distance / self.shortest.distance

    @property
    def shortest_hard_constraint_violations(self) -> int:
        """Backward-compatible count of reasons, formerly labeled violations."""

        return self.shortest_violation_reason_count

    @property
    def shortest_violating_edge_count(self) -> int:
        return self.shortest.violating_edge_count

    @property
    def shortest_violation_reason_count(self) -> int:
        return self.shortest.violation_reason_count

    @property
    def optimal_violating_edge_count(self) -> int:
        return self.optimal.violating_edge_count

    @property
    def optimal_violation_reason_count(self) -> int:
        return self.optimal.violation_reason_count

    @property
    def optimal_hard_constraint_violations(self) -> int:
        """Backward-compatible count of reasons, formerly labeled violations."""

        return self.optimal_violation_reason_count


def load_scenarios(path: str | Path) -> tuple[ScenarioDefinition, ...]:
    """Load scenario definitions from the checked-in JSON file."""

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, list):
        raise ValueError("Scenario file must contain a 'scenarios' list")

    definitions: list[ScenarioDefinition] = []
    for item in scenarios:
        profiles = tuple(str(name) for name in item["profiles"])
        unknown_profiles = set(profiles).difference(PROTOTYPE_PROFILES)
        if unknown_profiles:
            raise ValueError(
                "Unknown scenario profile(s): " + ", ".join(sorted(unknown_profiles))
            )
        definitions.append(
            ScenarioDefinition(
                identifier=str(item["id"]),
                title=str(item["title"]),
                start=str(item["start"]),
                destination=str(item["destination"]),
                profiles=profiles,
            )
        )
    return tuple(definitions)


def evaluate_scenario(
    graph: nx.Graph,
    scenario: ScenarioDefinition,
    *,
    stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
) -> tuple[ScenarioEvaluation, ...]:
    """Evaluate all profiles named by one scenario."""

    if scenario.start == scenario.destination:
        raise ValueError(f"Scenario {scenario.identifier!r}: start and destination must be different")

    evaluations: list[ScenarioEvaluation] = []
    for profile_name in scenario.profiles:
        profile = PROTOTYPE_PROFILES[profile_name]
        evaluations.append(
            ScenarioEvaluation(
                scenario=scenario,
                profile=profile,
                shortest=standard_shortest_path(
                    graph,
                    scenario.start,
                    scenario.destination,
                    profile,
                    stale_after_days=stale_after_days,
                ),
                accessible_shortest=shortest_accessible_path(
                    graph,
                    scenario.start,
                    scenario.destination,
                    profile,
                    stale_after_days=stale_after_days,
                ),
                optimal=wheelchair_optimal_path(
                    graph,
                    scenario.start,
                    scenario.destination,
                    profile,
                    stale_after_days=stale_after_days,
                ),
            )
        )
    return tuple(evaluations)


def _path(route: Route) -> str:
    return " -> ".join(route.nodes)


def _coverage(route: Route, attribute: str) -> str:
    summary = route.data_quality_for(attribute)
    sources = ", ".join(
        f"{source}={count}" for source, count in summary.source_counts
    )
    return (
        f"{summary.known_count}/{summary.relevant_count} known"
        f" (sources: {sources or 'none'})"
    )


def format_evaluation(evaluation: ScenarioEvaluation) -> str:
    """Return a compact, human-readable scenario report."""

    optimal = evaluation.optimal
    breakdown = optimal.cost_breakdown
    assert breakdown is not None
    max_slope = "none known" if optimal.max_slope is None else f"{optimal.max_slope:.3f}"
    lines = [
        (
            f"{evaluation.scenario.identifier} [{evaluation.profile.name}] — "
            f"{evaluation.scenario.title}"
        ),
        (
            f"  shortest: {_path(evaluation.shortest)} | "
            f"{evaluation.shortest.distance:g} m | "
            f"violating edges={evaluation.shortest_violating_edge_count} | "
            f"violation reasons={evaluation.shortest_violation_reason_count}"
        ),
        (
            f"  accessible shortest: {_path(evaluation.accessible_shortest)} | "
            f"{evaluation.accessible_shortest.distance:g} m | "
            f"score={evaluation.accessible_shortest.generalized_cost:g}"
        ),
        (
            f"  optimal: {_path(optimal)} | {optimal.distance:g} m | "
            f"score={optimal.generalized_cost:g}"
        ),
        (
            "  optimal cost: "
            f"distance={breakdown.distance_cost:g} + "
            f"slope={breakdown.slope_penalty:g} + "
            f"surface={breakdown.surface_penalty:g} + "
            f"door={breakdown.door_penalty:g} + "
            f"other={breakdown.other_penalty:g} = {breakdown.total:g}"
        ),
        (
            "  metrics: "
            f"violating edges={evaluation.optimal_violating_edge_count}; "
            f"violation reasons={evaluation.optimal_violation_reason_count}; "
            f"unknown attributes={optimal.unknown_attribute_count}; "
            f"unknown edges={optimal.unknown_edge_count}; "
            f"unknown distance={optimal.unknown_distance:g} m; "
            f"detour ratio={evaluation.detour_ratio:.3f}; "
            f"difficult surface={optimal.difficult_surface_distance:g} m; "
            f"max slope={max_slope}; narrow doors={optimal.narrow_door_count}"
        ),
        (
            "  data quality: "
            f"known distance={optimal.known_data_distance:g} m; "
            f"unknown distance={optimal.unknown_data_distance:g} m; "
            f"coverage={optimal.data_coverage_ratio:.1%}; "
            f"low-confidence attributes={optimal.low_confidence_attribute_count}; "
            f"stale attributes={optimal.stale_attribute_count}; "
            f"no-timestamp attributes={optimal.no_timestamp_attribute_count}; "
            f"unknown-source attributes={optimal.unknown_provenance_attribute_count}"
        ),
        (
            "  attribute coverage: "
            f"slope={_coverage(optimal, 'slope')}; "
            f"surface={_coverage(optimal, 'surface')}; "
            f"door width={_coverage(optimal, 'door_width')}; "
            f"door operation={_coverage(optimal, 'automatic_door')}"
        ),
    ]
    return "\n".join(lines)
