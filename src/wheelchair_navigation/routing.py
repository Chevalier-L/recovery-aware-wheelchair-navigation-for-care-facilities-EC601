"""Standard and prototype wheelchair-aware routing algorithms."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from types import MappingProxyType
from typing import Mapping

import networkx as nx

from .data_semantics import (
    ACCESSIBILITY_ATTRIBUTES,
    KNOWN,
    NOT_APPLICABLE,
    UNKNOWN,
    attribute_state,
    unknown_attributes,
)
from .provenance import (
    DEFAULT_STALE_AFTER_DAYS,
    AttributeDataQuality,
    edge_attribute_provenance,
)

MIN_DOOR_WIDTH = 0.80
COMFORTABLE_DOOR_WIDTH = 0.95
COMFORTABLE_SLOPE = 0.02
MAX_SLOPE = 0.06

WEIGHTS = MappingProxyType(
    {
        "distance": 1.0,
        "slope": 100.0,
        "narrow_door": 4.0,
        "surface": 1.0,
        "manual_door": 3.0,
        "unknown": 1.0,
    }
)

# Surface penalties are per metre, so longer difficult segments cost more.
SURFACE_FACTORS = MappingProxyType(
    {
        "smooth": 0.0,
        "easy": 0.0,
        "low_pile_carpet": 0.15,
        "moderate": 0.15,
        "rough": 0.60,
        "difficult": 0.60,
    }
)


class UnknownDataPolicy(str, Enum):
    """Prototype policies for edges with incomplete accessibility data."""

    ALLOW_WITH_PENALTY = "allow_with_penalty"
    REJECT = "reject"


@dataclass(frozen=True)
class MobilityProfile:
    """Synthetic routing preferences for prototype comparison only."""

    name: str = "balanced"
    max_slope: float = MAX_SLOPE
    min_door_width: float = MIN_DOOR_WIDTH
    comfortable_door_width: float = COMFORTABLE_DOOR_WIDTH
    comfortable_slope: float = COMFORTABLE_SLOPE
    weights: Mapping[str, float] = field(default_factory=lambda: dict(WEIGHTS))
    surface_factors: Mapping[str, float] = field(
        default_factory=lambda: dict(SURFACE_FACTORS)
    )
    unknown_surface_factor: float = 0.30
    unknown_data_policy: UnknownDataPolicy = UnknownDataPolicy.ALLOW_WITH_PENALTY
    untraversable_surfaces: frozenset[str] = frozenset({"untraversable"})


def _weights(**overrides: float) -> dict[str, float]:
    values = dict(WEIGHTS)
    values.update(overrides)
    return values


BALANCED_PROFILE = MobilityProfile()
SLOPE_SENSITIVE_PROFILE = MobilityProfile(
    name="slope_sensitive",
    max_slope=0.04,
    comfortable_slope=0.015,
    weights=_weights(slope=120.0),
)
DOOR_SENSITIVE_PROFILE = MobilityProfile(
    name="door_sensitive",
    max_slope=0.06,
    min_door_width=0.88,
    comfortable_door_width=0.98,
    weights=_weights(slope=80.0, narrow_door=6.0),
)

PROTOTYPE_PROFILES: Mapping[str, MobilityProfile] = MappingProxyType(
    {
        profile.name: profile
        for profile in (
            BALANCED_PROFILE,
            SLOPE_SENSITIVE_PROFILE,
            DOOR_SENSITIVE_PROFILE,
        )
    }
)

# Backward-compatible V0.2 names.
WheelchairRoutingConfig = MobilityProfile
DEFAULT_CONFIG = BALANCED_PROFILE


class IndeterminateAccessibilityError(ValueError):
    """Insufficient availability evidence, not a confirmed accessibility barrier."""

    status = "indeterminate"


@dataclass(frozen=True)
class CostBreakdown:
    """Components of a generalized wheelchair route score."""

    distance_cost: float = 0.0
    slope_penalty: float = 0.0
    surface_penalty: float = 0.0
    door_penalty: float = 0.0
    other_penalty: float = 0.0

    @property
    def total(self) -> float:
        return (
            self.distance_cost
            + self.slope_penalty
            + self.surface_penalty
            + self.door_penalty
            + self.other_penalty
        )

    def __add__(self, other: CostBreakdown) -> CostBreakdown:
        return CostBreakdown(
            distance_cost=self.distance_cost + other.distance_cost,
            slope_penalty=self.slope_penalty + other.slope_penalty,
            surface_penalty=self.surface_penalty + other.surface_penalty,
            door_penalty=self.door_penalty + other.door_penalty,
            other_penalty=self.other_penalty + other.other_penalty,
        )


@dataclass(frozen=True)
class Route:
    """A planned route and the measurements used to explain it."""

    nodes: list[str]
    distance: float
    wheelchair_cost: float | None = None
    penalties: tuple[str, ...] = ()
    accessibility_issues: tuple[str, ...] = ()
    violating_edge_count: int = 0
    cost_breakdown: CostBreakdown | None = None
    unknown_attribute_count: int = 0
    unknown_edge_count: int = 0
    unknown_distance: float = 0.0
    known_data_distance: float = 0.0
    data_coverage_ratio: float = 1.0
    low_confidence_attribute_count: int = 0
    stale_attribute_count: int = 0
    recent_attribute_count: int = 0
    no_timestamp_attribute_count: int = 0
    unknown_provenance_attribute_count: int = 0
    attribute_data_quality: tuple[AttributeDataQuality, ...] = ()
    difficult_surface_distance: float = 0.0
    max_slope: float | None = None
    narrow_door_count: int = 0
    availability_status: str = "known"
    unknown_availability_edge_count: int = 0
    unknown_availability_node_count: int = 0

    @property
    def edge_count(self) -> int:
        return max(0, len(self.nodes) - 1)

    @property
    def generalized_cost(self) -> float | None:
        """Preferred V0.3 name; wheelchair_cost remains a V0.2 alias."""

        return self.wheelchair_cost

    @property
    def violation_reason_count(self) -> int:
        """Number of hard-constraint reasons across all violating edges."""

        return len(self.accessibility_issues)

    @property
    def unknown_data_distance(self) -> float:
        """Preferred V0.5 name for distance exposed to unknown values."""

        return self.unknown_distance

    def data_quality_for(self, attribute: str) -> AttributeDataQuality:
        """Return route-level counts for one accessibility attribute."""

        for summary in self.attribute_data_quality:
            if summary.attribute == attribute:
                return summary
        raise KeyError(attribute)


def _edge_hard_constraint_issues(
    edge: Mapping[str, object],
    profile: MobilityProfile,
) -> tuple[str, ...]:
    issues: list[str] = []

    if edge.get("wheelchair_accessible") is False:
        issues.append("marked wheelchair-inaccessible")

    stairs_state = attribute_state(edge, "stairs")
    if stairs_state == KNOWN and edge["stairs"] is True:
        issues.append("contains stairs")

    door_state = attribute_state(edge, "door_width")
    if door_state == KNOWN and float(edge["door_width"]) < profile.min_door_width:
        issues.append(
            f"door width {float(edge['door_width']):.2f} m is below "
            f"{profile.min_door_width:.2f} m"
        )

    slope_state = attribute_state(edge, "slope")
    if slope_state == KNOWN and float(edge["slope"]) > profile.max_slope:
        issues.append(
            f"grade {float(edge['slope']):.3f} exceeds {profile.max_slope:.3f}"
        )

    surface_state = attribute_state(edge, "surface")
    if (
        surface_state == KNOWN
        and str(edge["surface"]) in profile.untraversable_surfaces
    ):
        issues.append(f"surface {edge['surface']!r} is untraversable")

    if profile.unknown_data_policy == UnknownDataPolicy.REJECT:
        issues.extend(f"unknown {name}" for name in unknown_attributes(edge)
                      if name != "wheelchair_accessible")

    return tuple(issues)


def is_edge_wheelchair_accessible(
    edge: Mapping[str, object],
    config: MobilityProfile = DEFAULT_CONFIG,
) -> bool:
    """Return whether an edge satisfies a profile's hard constraints."""

    if edge.get("wheelchair_accessible") == UNKNOWN:
        raise IndeterminateAccessibilityError("unknown wheelchair availability on edge")
    return not _edge_hard_constraint_issues(edge, config)


def wheelchair_edge_cost_breakdown(
    edge: Mapping[str, object],
    config: MobilityProfile = DEFAULT_CONFIG,
) -> CostBreakdown:
    """Compute the generalized cost components for one feasible edge."""

    if edge.get("wheelchair_accessible") == UNKNOWN:
        raise IndeterminateAccessibilityError("unknown wheelchair availability on edge")
    issues = _edge_hard_constraint_issues(edge, config)
    if issues:
        raise ValueError("Inaccessible edge: " + "; ".join(issues))

    distance = float(edge["distance"])
    slope_penalty = 0.0
    surface_penalty = 0.0
    door_penalty = 0.0
    other_penalty = 0.0

    slope_state = attribute_state(edge, "slope")
    if slope_state == KNOWN:
        slope = float(edge["slope"])
        slope_penalty = (
            config.weights["slope"]
            * distance
            * max(0.0, slope - config.comfortable_slope)
        )
    elif slope_state == UNKNOWN:
        other_penalty += config.weights["unknown"] * distance

    surface_state = attribute_state(edge, "surface")
    if surface_state == KNOWN:
        surface_factor = config.surface_factors.get(
            str(edge["surface"]), config.unknown_surface_factor
        )
        surface_penalty = config.weights["surface"] * distance * surface_factor
    elif surface_state == UNKNOWN:
        surface_penalty = (
            config.weights["surface"] * distance * config.unknown_surface_factor
        )

    door_state = attribute_state(edge, "door_width")
    if door_state == KNOWN:
        door_width = float(edge["door_width"])
        if door_width < config.comfortable_door_width:
            door_penalty += config.weights["narrow_door"]
    elif door_state == UNKNOWN:
        door_penalty += config.weights["unknown"]

    automatic_state = attribute_state(edge, "automatic_door")
    if automatic_state == KNOWN and edge["automatic_door"] is False:
        door_penalty += config.weights["manual_door"]
    elif automatic_state == UNKNOWN:
        door_penalty += config.weights["unknown"]

    if attribute_state(edge, "stairs") == UNKNOWN:
        other_penalty += config.weights["unknown"]

    return CostBreakdown(
        distance_cost=config.weights["distance"] * distance,
        slope_penalty=slope_penalty,
        surface_penalty=surface_penalty,
        door_penalty=door_penalty,
        other_penalty=other_penalty,
    )


def wheelchair_edge_cost(
    edge: Mapping[str, object],
    config: MobilityProfile = DEFAULT_CONFIG,
) -> float:
    """Compute generalized wheelchair cost for one feasible edge."""

    return wheelchair_edge_cost_breakdown(edge, config).total


def _edge_penalty_descriptions(
    edge: Mapping[str, object],
    config: MobilityProfile,
) -> tuple[str, ...]:
    descriptions: list[str] = []
    distance = float(edge["distance"])

    slope_state = attribute_state(edge, "slope")
    if slope_state == KNOWN and float(edge["slope"]) > config.comfortable_slope:
        descriptions.append(f"slope {float(edge['slope']):.3f}")
    elif slope_state == UNKNOWN:
        descriptions.append("unknown slope")

    surface_state = attribute_state(edge, "surface")
    if surface_state == KNOWN:
        surface = str(edge["surface"])
        factor = config.surface_factors.get(surface, config.unknown_surface_factor)
        if factor > 0:
            descriptions.append(f"{surface} surface for {distance:.1f} m")
    elif surface_state == UNKNOWN:
        descriptions.append(f"unknown surface for {distance:.1f} m")

    door_state = attribute_state(edge, "door_width")
    if door_state == KNOWN and float(edge["door_width"]) < config.comfortable_door_width:
        descriptions.append(f"narrow door {float(edge['door_width']):.2f} m")
    elif door_state == UNKNOWN:
        descriptions.append("unknown door width")

    automatic_state = attribute_state(edge, "automatic_door")
    if automatic_state == KNOWN and edge["automatic_door"] is False:
        descriptions.append("manual door")
    elif automatic_state == UNKNOWN:
        descriptions.append("unknown door operation")

    if attribute_state(edge, "stairs") == UNKNOWN:
        descriptions.append("unknown stairs status")

    return tuple(descriptions)


def _path_edges(graph: nx.Graph, nodes: Sequence[str]):
    for source, target in zip(nodes, nodes[1:]):
        yield source, target, graph.edges[source, target]


def evaluate_route(
    graph: nx.Graph,
    nodes: list[str] | tuple[str, ...],
    config: MobilityProfile = DEFAULT_CONFIG,
    *,
    stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
    as_of: date | None = None,
) -> Route:
    """Evaluate distance, feasibility, costs, and data exposure for a path."""

    route_nodes = list(nodes)
    if not route_nodes:
        raise ValueError("Cannot evaluate an empty route")
    missing = [node for node in route_nodes if node not in graph]
    if missing:
        raise ValueError(f"Unknown map node(s): {', '.join(missing)}")
    distance = 0.0
    breakdown = CostBreakdown()
    penalties: list[str] = []
    issues: list[str] = []
    violating_edge_count = 0
    unknown_attribute_count = 0
    unknown_edge_count = 0
    unknown_distance = 0.0
    low_confidence_attribute_count = 0
    stale_attribute_count = 0
    recent_attribute_count = 0
    no_timestamp_attribute_count = 0
    unknown_provenance_attribute_count = 0
    quality_counts = {
        name: {
            "known": 0,
            "unknown": 0,
            "not_applicable": 0,
            "sources": Counter(),
        }
        for name in ACCESSIBILITY_ATTRIBUTES
    }
    difficult_surface_distance = 0.0
    maximum_slope: float | None = None
    narrow_door_count = 0
    unknown_availability_edges = 0
    unknown_availability_nodes = sum(
        graph.nodes[node].get("wheelchair_accessible") == UNKNOWN
        for node in route_nodes
    )

    for source, target, edge in _path_edges(graph, route_nodes):
        edge_distance = float(edge["distance"])
        distance += edge_distance

        edge_unknowns = unknown_attributes(edge)
        unknown_availability_edges += edge.get("wheelchair_accessible") == UNKNOWN
        unknown_attribute_count += len(edge_unknowns)
        if edge_unknowns:
            unknown_edge_count += 1
            unknown_distance += edge_distance

        for name in ACCESSIBILITY_ATTRIBUTES:
            state = attribute_state(edge, name)
            quality_counts[name][state] += 1
            if state == NOT_APPLICABLE:
                continue

            provenance = edge_attribute_provenance(edge, name)
            quality_counts[name]["sources"][provenance.source] += 1
            if provenance.source == UNKNOWN:
                unknown_provenance_attribute_count += 1
            if provenance.confidence == "low":
                low_confidence_attribute_count += 1

            freshness = provenance.freshness(
                as_of=as_of, stale_after_days=stale_after_days
            )
            if freshness == "stale":
                stale_attribute_count += 1
            elif freshness == "recent":
                recent_attribute_count += 1
            elif freshness == "no_timestamp":
                no_timestamp_attribute_count += 1

        if attribute_state(edge, "surface") == KNOWN and str(edge["surface"]) in {
            "rough",
            "difficult",
        }:
            difficult_surface_distance += edge_distance

        if attribute_state(edge, "slope") == KNOWN:
            slope = float(edge["slope"])
            maximum_slope = slope if maximum_slope is None else max(maximum_slope, slope)

        if (
            attribute_state(edge, "door_width") == KNOWN
            and float(edge["door_width"]) < config.comfortable_door_width
        ):
            narrow_door_count += 1

        edge_issues = _edge_hard_constraint_issues(edge, config)
        if edge_issues:
            violating_edge_count += 1
        issues.extend(f"{source} -> {target}: {issue}" for issue in edge_issues)
        if not edge_issues and edge.get("wheelchair_accessible") != UNKNOWN:
            breakdown += wheelchair_edge_cost_breakdown(edge, config)
            penalties.extend(
                f"{source} -> {target}: {description}"
                for description in _edge_penalty_descriptions(edge, config)
            )

    if not issues:
        issues.extend(
            f"{node}: marked wheelchair-inaccessible"
            for node in route_nodes
            if not graph.nodes[node].get("wheelchair_accessible", True)
        )
    availability_status = "indeterminate" if unknown_availability_edges or unknown_availability_nodes else "known"
    feasible = not issues and availability_status == "known"
    known_data_distance = max(0.0, distance - unknown_distance)
    data_coverage_ratio = known_data_distance / distance if distance else 1.0
    attribute_data_quality = tuple(
        AttributeDataQuality(
            attribute=name,
            known_count=quality_counts[name][KNOWN],
            unknown_count=quality_counts[name][UNKNOWN],
            not_applicable_count=quality_counts[name][NOT_APPLICABLE],
            source_counts=tuple(sorted(quality_counts[name]["sources"].items())),
        )
        for name in ACCESSIBILITY_ATTRIBUTES
    )
    return Route(
        nodes=route_nodes,
        distance=distance,
        wheelchair_cost=breakdown.total if feasible else None,
        penalties=tuple(penalties),
        accessibility_issues=tuple(issues),
        violating_edge_count=violating_edge_count,
        cost_breakdown=breakdown if feasible else None,
        unknown_attribute_count=unknown_attribute_count,
        unknown_edge_count=unknown_edge_count,
        unknown_distance=unknown_distance,
        known_data_distance=known_data_distance,
        data_coverage_ratio=data_coverage_ratio,
        low_confidence_attribute_count=low_confidence_attribute_count,
        stale_attribute_count=stale_attribute_count,
        recent_attribute_count=recent_attribute_count,
        no_timestamp_attribute_count=no_timestamp_attribute_count,
        unknown_provenance_attribute_count=unknown_provenance_attribute_count,
        attribute_data_quality=attribute_data_quality,
        difficult_surface_distance=difficult_surface_distance,
        max_slope=maximum_slope,
        narrow_door_count=narrow_door_count,
        availability_status=availability_status,
        unknown_availability_edge_count=unknown_availability_edges,
        unknown_availability_node_count=unknown_availability_nodes,
    )


def _validate_endpoints(graph: nx.Graph, start: str, destination: str) -> None:
    missing = [node for node in (start, destination) if node not in graph]
    if missing:
        raise ValueError(f"Unknown map node(s): {', '.join(missing)}")


def _wheelchair_accessible_graph(
    graph: nx.Graph,
    config: MobilityProfile,
    *,
    include_unknown_availability: bool = False,
    ignore_unknown_constraints: bool = False,
) -> nx.Graph:
    accessible = nx.Graph()
    accessible.graph.update(graph.graph)
    accessible.add_nodes_from(
        (node, attributes.copy())
        for node, attributes in graph.nodes(data=True)
        if attributes.get("wheelchair_accessible", True) is not False
        and (include_unknown_availability or attributes.get("wheelchair_accessible") != UNKNOWN)
    )

    accessible.add_edges_from(
        (source, target, attributes.copy())
        for source, target, attributes in graph.edges(data=True)
        if source in accessible
        and target in accessible
        and (include_unknown_availability or attributes.get("wheelchair_accessible") != UNKNOWN)
        and not tuple(issue for issue in _edge_hard_constraint_issues(attributes, config)
                      if not ignore_unknown_constraints or not issue.startswith("unknown "))
    )
    return accessible


def _raise_unavailable_route(graph: nx.Graph, start: str, destination: str,
                             config: MobilityProfile) -> None:
    # This graph is only a reachability diagnostic, never a wheelchair route.
    possible = _wheelchair_accessible_graph(graph, config, include_unknown_availability=True)
    if start in possible and destination in possible and nx.has_path(possible, start, destination):
        raise IndeterminateAccessibilityError(
            f"unknown wheelchair availability prevents determining a route from {start!r} to {destination!r}"
        )
    # Under REJECT, simultaneous missing fields may also block the external map.
    # Check that broader insufficiency without altering the planning policy.
    possible = _wheelchair_accessible_graph(
        graph, config, include_unknown_availability=True, ignore_unknown_constraints=True
    )
    if start in possible and destination in possible and nx.has_path(possible, start, destination):
        candidate = nx.shortest_path(possible, start, destination, weight="distance")
        if (any(possible.nodes[node].get("wheelchair_accessible") == UNKNOWN for node in candidate)
                or any(edge.get("wheelchair_accessible") == UNKNOWN
                       for _, _, edge in _path_edges(possible, candidate))):
            raise IndeterminateAccessibilityError(
                f"unknown wheelchair availability prevents determining a route from {start!r} to {destination!r}"
            )
    raise ValueError(f"No wheelchair-accessible route from {start!r} to {destination!r}")


def standard_shortest_path(
    graph: nx.Graph,
    start: str,
    destination: str,
    config: MobilityProfile = DEFAULT_CONFIG,
    *,
    stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
    as_of: date | None = None,
) -> Route:
    """Find the conventional shortest-distance path."""

    _validate_endpoints(graph, start, destination)
    try:
        nodes = nx.shortest_path(graph, start, destination, weight="distance")
    except nx.NetworkXNoPath as error:
        raise ValueError(f"No route from {start!r} to {destination!r}") from error
    return evaluate_route(
        graph, nodes, config, stale_after_days=stale_after_days, as_of=as_of
    )


def shortest_accessible_path(
    graph: nx.Graph,
    start: str,
    destination: str,
    config: MobilityProfile = DEFAULT_CONFIG,
    *,
    stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
    as_of: date | None = None,
) -> Route:
    """Find the shortest path after hard accessibility filtering."""

    _validate_endpoints(graph, start, destination)
    accessible = _wheelchair_accessible_graph(graph, config)
    try:
        nodes = nx.shortest_path(accessible, start, destination, weight="distance")
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        _raise_unavailable_route(graph, start, destination, config)
    return evaluate_route(
        graph, nodes, config, stale_after_days=stale_after_days, as_of=as_of
    )


def wheelchair_optimal_path(
    graph: nx.Graph,
    start: str,
    destination: str,
    config: MobilityProfile = DEFAULT_CONFIG,
    *,
    stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
    as_of: date | None = None,
) -> Route:
    """Find the lowest generalized-cost route for a mobility profile."""

    _validate_endpoints(graph, start, destination)
    accessible = _wheelchair_accessible_graph(graph, config)

    def cost(_source: str, _target: str, attributes: dict[str, object]) -> float:
        return wheelchair_edge_cost(attributes, config)

    try:
        nodes = nx.shortest_path(accessible, start, destination, weight=cost)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        _raise_unavailable_route(graph, start, destination, config)
    return evaluate_route(
        graph, nodes, config, stale_after_days=stale_after_days, as_of=as_of
    )


# Descriptive aliases retained for the V0.1/V0.2 public API.
find_shortest_route = standard_shortest_path
find_accessible_route = shortest_accessible_path
find_wheelchair_optimal_route = wheelchair_optimal_path
