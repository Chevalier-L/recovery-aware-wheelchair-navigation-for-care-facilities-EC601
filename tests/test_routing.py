import networkx as nx
import pytest

from wheelchair_navigation.map_graph import load_indoor_map
from wheelchair_navigation.routing import (
    MIN_DOOR_WIDTH,
    find_accessible_route,
    find_shortest_route,
    find_wheelchair_optimal_route,
    wheelchair_edge_cost,
)


def _three_node_graph(direct_attributes):
    graph = nx.Graph()
    graph.add_nodes_from(("start", "middle", "destination"))
    graph.add_edge("start", "destination", distance=1, **direct_attributes)
    graph.add_edge(
        "start", "middle", distance=2, wheelchair_accessible=True
    )
    graph.add_edge(
        "middle", "destination", distance=2, wheelchair_accessible=True
    )
    return graph


def test_normal_shortest_path_uses_stairs(example_map):
    graph = load_indoor_map(example_map)

    route = find_shortest_route(graph, "entrance", "classroom")

    assert route.nodes == ["entrance", "lobby", "stairs", "classroom"]
    assert route.distance == 6
    assert route.edge_count == 3
    assert route.wheelchair_cost is None
    assert any("stairs" in issue for issue in route.accessibility_issues)


def test_accessible_shortest_path_avoids_stairs(example_map):
    graph = load_indoor_map(example_map)

    route = find_accessible_route(graph, "entrance", "classroom")

    assert route.nodes == ["entrance", "lobby", "narrow_door", "classroom"]
    assert route.distance == 7
    assert route.wheelchair_cost == 25
    assert "stairs" not in route.nodes


def test_wheelchair_optimal_path_is_longer_but_lower_cost(example_map):
    graph = load_indoor_map(example_map)

    accessible = find_accessible_route(graph, "entrance", "classroom")
    optimal = find_wheelchair_optimal_route(graph, "entrance", "classroom")

    assert optimal.nodes == [
        "entrance",
        "lobby",
        "south_hall",
        "elevator",
        "east_hall",
        "classroom",
    ]
    assert optimal.distance == 11
    assert optimal.wheelchair_cost == 11
    assert optimal.distance > accessible.distance
    assert optimal.wheelchair_cost < accessible.wheelchair_cost


def test_stairs_are_rejected_even_if_marked_accessible():
    graph = _three_node_graph(
        {"wheelchair_accessible": True, "stairs": True}
    )

    route = find_accessible_route(graph, "start", "destination")

    assert route.nodes == ["start", "middle", "destination"]


def test_explicitly_inaccessible_edge_is_rejected():
    graph = _three_node_graph(
        {"wheelchair_accessible": False, "stairs": False}
    )

    route = find_accessible_route(graph, "start", "destination")

    assert route.nodes == ["start", "middle", "destination"]


def test_door_below_configured_minimum_is_rejected():
    graph = _three_node_graph(
        {
            "wheelchair_accessible": True,
            "door_width": MIN_DOOR_WIDTH - 0.01,
        }
    )

    route = find_accessible_route(graph, "start", "destination")

    assert route.nodes == ["start", "middle", "destination"]


def test_missing_optional_attributes_use_neutral_defaults():
    edge = {"distance": 3.5, "wheelchair_accessible": True}

    assert wheelchair_edge_cost(edge) == 3.5


def test_no_accessible_route_is_reported():
    graph = nx.Graph()
    graph.add_node("a", wheelchair_accessible=True)
    graph.add_node("b", wheelchair_accessible=True)
    graph.add_edge("a", "b", distance=1, wheelchair_accessible=False)

    with pytest.raises(ValueError, match="No wheelchair-accessible route"):
        find_accessible_route(graph, "a", "b")
    with pytest.raises(ValueError, match="No wheelchair-accessible route"):
        find_wheelchair_optimal_route(graph, "a", "b")


def test_v01_route_api_still_exposes_nodes_and_distance(example_map):
    graph = load_indoor_map(example_map)

    route = find_shortest_route(graph, "entrance", "classroom")

    assert isinstance(route.nodes, list)
    assert isinstance(route.distance, float)


def test_unknown_endpoint_is_rejected(example_map):
    graph = load_indoor_map(example_map)

    with pytest.raises(ValueError, match="Unknown map node"):
        find_shortest_route(graph, "entrance", "missing")
