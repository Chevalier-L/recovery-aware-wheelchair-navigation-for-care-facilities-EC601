"""Distance-based and wheelchair-aware indoor route planning."""

from __future__ import annotations

from dataclasses import dataclass, field
from collections.abc import Callable
from typing import Any, Mapping

import networkx as nx


# These are tunable prototype assumptions, not claimed accessibility standards.
MIN_DOOR_WIDTH = 0.80
COMFORTABLE_DOOR_WIDTH = 0.95
COMFORTABLE_SLOPE = 0.02

WEIGHTS = {
    "distance": 1.0,
    "slope": 100.0,
    "narrow_door": 4.0,
    "surface": 1.0,
    "manual_door": 3.0,
}

SURFACE_FACTORS = {
    "smooth": 0.0,
    "low_pile_carpet": 2.0,
    "rough": 6.0,
}


@dataclass(frozen=True)
class WheelchairRoutingConfig:
    """Tunable assumptions for hard constraints and convenience penalties."""

    min_door_width: float = MIN_DOOR_WIDTH
    comfortable_door_width: float = COMFORTABLE_DOOR_WIDTH
    comfortable_slope: float = COMFORTABLE_SLOPE
    weights: Mapping[str, float] = field(default_factory=lambda: dict(WEIGHTS))
    surface_factors: Mapping[str, float] = field(
        default_factory=lambda: dict(SURFACE_FACTORS)
    )
    unknown_surface_factor: float = 3.0


DEFAULT_CONFIG = WheelchairRoutingConfig()


@dataclass(frozen=True)
class Route:
    """A selected path plus distance and wheelchair-relevant metrics.

    ``nodes`` and ``distance`` retain the V0.1 API. The remaining fields add
    V0.2 information without breaking existing callers.
    """

    nodes: list[str]
    distance: float
    wheelchair_cost: float | None = None
    penalties: tuple[str, ...] = ()
    accessibility_issues: tuple[str, ...] = ()

    @property
    def edge_count(self) -> int:
        return max(0, len(self.nodes) - 1)


def edge_accessibility_issues(
    edge_data: Mapping[str, Any],
    config: WheelchairRoutingConfig = DEFAULT_CONFIG,
) -> tuple[str, ...]:
    """Return hard accessibility problems that make an edge unusable."""

    issues: list[str] = []
    if not edge_data.get("wheelchair_accessible", False):
        issues.append("marked wheelchair-inaccessible")
    if edge_data.get("stairs", False):
        issues.append("contains stairs")

    door_width = edge_data.get("door_width")
    if door_width is not None and float(door_width) < config.min_door_width:
        issues.append(
            f"door width {float(door_width):g} m is below the "
            f"{config.min_door_width:g} m prototype minimum"
        )
    return tuple(issues)


def is_edge_wheelchair_accessible(
    edge_data: Mapping[str, Any],
    config: WheelchairRoutingConfig = DEFAULT_CONFIG,
) -> bool:
    """Return whether an edge passes every configured hard constraint."""

    return not edge_accessibility_issues(edge_data, config)


def _wheelchair_penalties(
    edge_data: Mapping[str, Any],
    config: WheelchairRoutingConfig,
) -> tuple[float, tuple[str, ...]]:
    distance = float(edge_data["distance"])
    descriptions: list[str] = []
    total = 0.0

    slope = float(edge_data.get("slope", 0.0))
    if slope > config.comfortable_slope:
        penalty = (
            (slope - config.comfortable_slope)
            * distance
            * config.weights["slope"]
        )
        total += penalty
        descriptions.append(f"slope {slope:g} (+{penalty:g})")

    door_width = edge_data.get("door_width")
    if door_width is not None and float(door_width) < config.comfortable_door_width:
        penalty = config.weights["narrow_door"]
        total += penalty
        descriptions.append(f"narrow door {float(door_width):g} m (+{penalty:g})")

    surface = str(edge_data.get("surface", "smooth")).lower()
    surface_factor = config.surface_factors.get(surface, config.unknown_surface_factor)
    surface_penalty = surface_factor * config.weights["surface"]
    if surface_penalty:
        total += surface_penalty
        descriptions.append(f"{surface} surface (+{surface_penalty:g})")

    if not edge_data.get("automatic_door", True):
        penalty = config.weights["manual_door"]
        total += penalty
        descriptions.append(f"manual door (+{penalty:g})")

    return total, tuple(descriptions)


def wheelchair_edge_cost(
    edge_data: Mapping[str, Any],
    config: WheelchairRoutingConfig = DEFAULT_CONFIG,
) -> float:
    """Return distance plus interpretable wheelchair-convenience penalties.

    Callers should only calculate a cost for traversable edges. A hard
    constraint violation therefore raises ``ValueError`` rather than silently
    assigning a finite cost.
    """

    issues = edge_accessibility_issues(edge_data, config)
    if issues:
        raise ValueError("Edge is not wheelchair-accessible: " + "; ".join(issues))
    base_cost = float(edge_data["distance"]) * config.weights["distance"]
    penalty_cost, _ = _wheelchair_penalties(edge_data, config)
    return base_cost + penalty_cost


def _validate_endpoints(graph: nx.Graph, start: str, destination: str) -> None:
    missing = [node for node in (start, destination) if node not in graph]
    if missing:
        raise ValueError(f"Unknown map node(s): {', '.join(missing)}")


def evaluate_route(
    graph: nx.Graph,
    nodes: list[str],
    config: WheelchairRoutingConfig = DEFAULT_CONFIG,
) -> Route:
    """Calculate distance, cost, edge count, penalties, and hard issues."""

    distance = 0.0
    wheelchair_cost = 0.0
    penalties: list[str] = []
    accessibility_issues: list[str] = []

    for source, target in zip(nodes, nodes[1:]):
        edge_data = graph[source][target]
        distance += float(edge_data["distance"])
        edge_name = f"{source} -> {target}"
        issues = edge_accessibility_issues(edge_data, config)
        accessibility_issues.extend(f"{edge_name}: {issue}" for issue in issues)
        if not issues:
            wheelchair_cost += wheelchair_edge_cost(edge_data, config)
            _, edge_penalties = _wheelchair_penalties(edge_data, config)
            penalties.extend(f"{edge_name}: {item}" for item in edge_penalties)

    return Route(
        nodes=nodes,
        distance=distance,
        wheelchair_cost=None if accessibility_issues else wheelchair_cost,
        penalties=tuple(penalties),
        accessibility_issues=tuple(accessibility_issues),
    )


def _accessible_graph(
    graph: nx.Graph,
    config: WheelchairRoutingConfig,
) -> nx.Graph:
    accessible_nodes = [
        node
        for node, attributes in graph.nodes(data=True)
        if attributes.get("wheelchair_accessible", True)
    ]
    result = graph.subgraph(accessible_nodes).copy()
    result.remove_edges_from(
        (source, target)
        for source, target, attributes in list(result.edges(data=True))
        if not is_edge_wheelchair_accessible(attributes, config)
    )
    return result


def _find_route_nodes(
    graph: nx.Graph,
    start: str,
    destination: str,
    weight: str | Callable[[str, str, Mapping[str, Any]], float],
) -> list[str]:
    try:
        return nx.shortest_path(graph, start, destination, weight=weight)
    except nx.NetworkXNoPath as exc:
        raise ValueError(f"No route from '{start}' to '{destination}'") from exc


def find_shortest_route(
    graph: nx.Graph,
    start: str,
    destination: str,
    config: WheelchairRoutingConfig = DEFAULT_CONFIG,
) -> Route:
    """Find the minimum-distance route with no accessibility constraints."""

    _validate_endpoints(graph, start, destination)
    nodes = _find_route_nodes(graph, start, destination, "distance")
    return evaluate_route(graph, nodes, config)


def _validate_accessible_endpoints(
    graph: nx.Graph, start: str, destination: str
) -> None:
    inaccessible = [
        node
        for node in (start, destination)
        if not graph.nodes[node].get("wheelchair_accessible", True)
    ]
    if inaccessible:
        raise ValueError("Wheelchair-inaccessible endpoint(s): " + ", ".join(inaccessible))


def find_accessible_route(
    graph: nx.Graph,
    start: str,
    destination: str,
    config: WheelchairRoutingConfig = DEFAULT_CONFIG,
) -> Route:
    """Find the shortest-distance route that passes all hard constraints."""

    _validate_endpoints(graph, start, destination)
    _validate_accessible_endpoints(graph, start, destination)
    try:
        nodes = _find_route_nodes(
            _accessible_graph(graph, config), start, destination, "distance"
        )
    except ValueError as exc:
        raise ValueError(
            f"No wheelchair-accessible route from '{start}' to '{destination}'"
        ) from exc
    return evaluate_route(graph, nodes, config)


def find_wheelchair_optimal_route(
    graph: nx.Graph,
    start: str,
    destination: str,
    config: WheelchairRoutingConfig = DEFAULT_CONFIG,
) -> Route:
    """Find the accessible route with the lowest wheelchair-specific cost."""

    _validate_endpoints(graph, start, destination)
    _validate_accessible_endpoints(graph, start, destination)
    accessible_graph = _accessible_graph(graph, config)

    def cost(_source: str, _target: str, attributes: Mapping[str, Any]) -> float:
        return wheelchair_edge_cost(attributes, config)

    try:
        nodes = _find_route_nodes(accessible_graph, start, destination, cost)
    except ValueError as exc:
        raise ValueError(
            f"No wheelchair-accessible route from '{start}' to '{destination}'"
        ) from exc
    return evaluate_route(graph, nodes, config)
