import networkx as nx
import pytest

from wheelchair_navigation.data_semantics import NOT_APPLICABLE, UNKNOWN
from wheelchair_navigation.map_graph import load_indoor_map
from wheelchair_navigation.routing import (
    BALANCED_PROFILE,
    DOOR_SENSITIVE_PROFILE,
    SLOPE_SENSITIVE_PROFILE,
    MobilityProfile,
    UnknownDataPolicy,
    evaluate_route,
    find_accessible_route,
    find_shortest_route,
    find_wheelchair_optimal_route,
    wheelchair_edge_cost,
)


def _edge(**overrides):
    attributes = {
        "distance": 1.0,
        "wheelchair_accessible": True,
        "stairs": False,
        "slope": 0.0,
        "surface": "smooth",
        "door_width": NOT_APPLICABLE,
        "automatic_door": NOT_APPLICABLE,
    }
    attributes.update(overrides)
    return attributes


def _two_route_graph(direct_attributes):
    graph = nx.Graph()
    graph.add_nodes_from(("start", "middle", "destination"))
    graph.add_edge("start", "destination", **_edge(**direct_attributes))
    graph.add_edge("start", "middle", **_edge(distance=2))
    graph.add_edge("middle", "destination", **_edge(distance=2))
    return graph


def test_normal_and_accessible_paths_differ_on_regression_map(example_map):
    graph = load_indoor_map(example_map)

    normal = find_shortest_route(graph, "entrance", "classroom")
    accessible = find_accessible_route(graph, "entrance", "classroom")

    assert normal.nodes == ["entrance", "lobby", "stairs", "classroom"]
    assert accessible.nodes == ["entrance", "lobby", "narrow_door", "classroom"]
    assert any("stairs" in issue for issue in normal.accessibility_issues)


def test_accessible_routing_avoids_prohibited_edges():
    graph = _two_route_graph({"surface": "untraversable"})

    route = find_accessible_route(graph, "start", "destination")

    assert route.nodes == ["start", "middle", "destination"]


def test_accessible_shortest_and_optimal_routes_differ(example_map):
    graph = load_indoor_map(example_map)

    accessible = find_accessible_route(graph, "entrance", "classroom")
    optimal = find_wheelchair_optimal_route(graph, "entrance", "classroom")

    assert accessible.distance == 7
    assert accessible.generalized_cost == pytest.approx(20.5)
    assert optimal.nodes == [
        "entrance",
        "lobby",
        "south_hall",
        "elevator",
        "east_hall",
        "classroom",
    ]
    assert optimal.distance == 11
    assert optimal.generalized_cost == 11
    assert optimal.distance > accessible.distance
    assert optimal.generalized_cost < accessible.generalized_cost


def test_profile_produces_a_different_route(assisted_care_map):
    graph = load_indoor_map(assisted_care_map)

    slope_route = find_wheelchair_optimal_route(
        graph, "resident_room_b", "nurse_station", SLOPE_SENSITIVE_PROFILE
    )
    door_route = find_wheelchair_optimal_route(
        graph, "resident_room_b", "nurse_station", DOOR_SENSITIVE_PROFILE
    )

    assert slope_route.nodes != door_route.nodes
    assert "narrow_connector" in slope_route.nodes
    assert "ramp_connector" in door_route.nodes


def test_max_slope_changes_feasibility():
    graph = _two_route_graph({"slope": 0.05})

    balanced = find_accessible_route(
        graph, "start", "destination", BALANCED_PROFILE
    )
    slope_sensitive = find_accessible_route(
        graph, "start", "destination", SLOPE_SENSITIVE_PROFILE
    )

    assert balanced.nodes == ["start", "destination"]
    assert slope_sensitive.nodes == ["start", "middle", "destination"]


def test_door_width_threshold_works_per_profile():
    graph = _two_route_graph(
        {"door_width": 0.84, "automatic_door": True}
    )

    balanced = find_accessible_route(
        graph, "start", "destination", BALANCED_PROFILE
    )
    door_sensitive = find_accessible_route(
        graph, "start", "destination", DOOR_SENSITIVE_PROFILE
    )

    assert balanced.nodes == ["start", "destination"]
    assert door_sensitive.nodes == ["start", "middle", "destination"]


def test_unknown_slope_is_not_treated_as_zero():
    known_flat = _edge(distance=3.5, slope=0.0)
    unknown_slope = _edge(distance=3.5, slope=UNKNOWN)

    assert wheelchair_edge_cost(unknown_slope) > wheelchair_edge_cost(known_flat)


def test_unknown_surface_is_not_treated_as_smooth():
    known_smooth = _edge(distance=3.5, surface="smooth")
    unknown_surface = _edge(distance=3.5, surface=UNKNOWN)

    assert wheelchair_edge_cost(unknown_surface) > wheelchair_edge_cost(known_smooth)


def test_reject_policy_can_make_unknown_data_infeasible():
    profile = MobilityProfile(
        name="reject_unknown_test",
        unknown_data_policy=UnknownDataPolicy.REJECT,
    )
    graph = _two_route_graph({"slope": UNKNOWN})

    route = find_accessible_route(graph, "start", "destination", profile)

    assert route.nodes == ["start", "middle", "destination"]


def test_surface_penalty_scales_with_segment_length():
    short = _edge(distance=2, surface="difficult")
    long = _edge(distance=5, surface="difficult")

    short_penalty = wheelchair_edge_cost(short) - 2
    long_penalty = wheelchair_edge_cost(long) - 5

    assert short_penalty == pytest.approx(1.2)
    assert long_penalty == pytest.approx(3.0)
    assert long_penalty > short_penalty


def test_surface_cost_is_invariant_to_equivalent_graph_segmentation():
    single_segment = nx.Graph()
    single_segment.add_edge("a", "b", **_edge(distance=10, surface="rough"))

    split_segment = nx.Graph()
    split_segment.add_edge("a", "middle", **_edge(distance=5, surface="rough"))
    split_segment.add_edge("middle", "b", **_edge(distance=5, surface="rough"))

    single_route = evaluate_route(single_segment, ["a", "b"])
    split_route = evaluate_route(split_segment, ["a", "middle", "b"])

    assert single_route.cost_breakdown is not None
    assert split_route.cost_breakdown is not None
    assert single_route.cost_breakdown.surface_penalty == pytest.approx(6)
    assert (
        split_route.cost_breakdown.surface_penalty
        == pytest.approx(single_route.cost_breakdown.surface_penalty)
    )


def test_violation_metrics_distinguish_edges_from_reasons():
    graph = nx.Graph()
    graph.add_edge(
        "a",
        "b",
        **_edge(wheelchair_accessible=False, stairs=True),
    )

    route = evaluate_route(graph, ["a", "b"])

    assert route.violating_edge_count == 1
    assert route.violation_reason_count == 2
    assert len(route.accessibility_issues) == 2


def test_route_explanation_includes_all_cost_components():
    graph = nx.Graph()
    graph.add_edge(
        "a",
        "b",
        **_edge(
            distance=2,
            slope=0.04,
            surface="difficult",
            door_width=0.86,
            automatic_door=False,
        ),
    )

    route = evaluate_route(graph, ["a", "b"])
    breakdown = route.cost_breakdown

    assert breakdown is not None
    assert breakdown.distance_cost == 2
    assert breakdown.slope_penalty == pytest.approx(4)
    assert breakdown.surface_penalty == pytest.approx(1.2)
    assert breakdown.door_penalty == 7
    assert breakdown.other_penalty == 0
    assert route.generalized_cost == pytest.approx(breakdown.total)
    assert any("slope" in item for item in route.penalties)
    assert any("surface" in item for item in route.penalties)
    assert any("door" in item for item in route.penalties)


def test_unknown_exposure_metrics_count_attributes_edges_and_distance():
    graph = nx.Graph()
    graph.add_edge(
        "a", "b", **_edge(distance=3, slope=UNKNOWN, surface=UNKNOWN)
    )

    route = evaluate_route(graph, ["a", "b"])

    assert route.unknown_attribute_count == 2
    assert route.unknown_edge_count == 1
    assert route.unknown_distance == 3


def test_no_accessible_route_is_reported():
    graph = nx.Graph()
    graph.add_edge("a", "b", **_edge(wheelchair_accessible=False))

    with pytest.raises(ValueError, match="No wheelchair-accessible route"):
        find_accessible_route(graph, "a", "b")
    with pytest.raises(ValueError, match="No wheelchair-accessible route"):
        find_wheelchair_optimal_route(graph, "a", "b")


def test_v01_route_api_still_exposes_list_nodes_and_float_distance(example_map):
    route = find_shortest_route(
        load_indoor_map(example_map), "entrance", "classroom"
    )

    assert isinstance(route.nodes, list)
    assert isinstance(route.distance, float)


def test_unknown_endpoint_is_rejected(example_map):
    graph = load_indoor_map(example_map)

    with pytest.raises(ValueError, match="Unknown map node"):
        find_shortest_route(graph, "entrance", "missing")


def test_evaluate_route_rejects_empty_route():
    graph = _two_route_graph({})

    with pytest.raises(ValueError, match="empty"):
        evaluate_route(graph, [])


@pytest.mark.parametrize("nodes", [
    ["missing"],
    ["missing", "destination"],
    ["start", "missing", "destination"],
    ["start", "missing"],
])
def test_evaluate_route_rejects_unknown_nodes(nodes):
    graph = _two_route_graph({})

    with pytest.raises(ValueError, match="Unknown map node"):
        evaluate_route(graph, nodes)


@pytest.mark.parametrize("unavailable_node", ["start", "middle", "destination"])
def test_evaluate_route_reports_unavailable_nodes_as_infeasible(unavailable_node):
    graph = _two_route_graph({})
    graph.nodes[unavailable_node]["wheelchair_accessible"] = False

    route = evaluate_route(graph, ["start", "middle", "destination"])

    assert route.generalized_cost is None
    assert route.cost_breakdown is None
    assert any(unavailable_node in issue for issue in route.accessibility_issues)
    assert route.distance == 4
    assert route.violating_edge_count == 0


def test_evaluate_route_reports_unavailable_single_node_as_infeasible():
    graph = _two_route_graph({})
    graph.nodes["start"]["wheelchair_accessible"] = False

    route = evaluate_route(graph, ["start"])

    assert route.generalized_cost is None
    assert route.cost_breakdown is None
    assert route.accessibility_issues


@pytest.mark.parametrize("node_attributes", [{}, {"wheelchair_accessible": True}])
def test_evaluate_route_preserves_eligible_zero_distance_route(node_attributes):
    graph = nx.Graph()
    graph.add_node("start", **node_attributes)

    route = evaluate_route(graph, ["start"])

    assert route.nodes == ["start"]
    assert route.edge_count == 0
    assert route.distance == 0
    assert route.generalized_cost == 0
    assert route.cost_breakdown is not None
    assert route.cost_breakdown.total == 0
    assert route.accessibility_issues == ()
    assert route.data_coverage_ratio == 1.0


def test_evaluate_route_preserves_edge_issues_when_node_is_unavailable():
    graph = nx.Graph()
    graph.add_edge("a", "b", **_edge(stairs=True))
    graph.nodes["a"]["wheelchair_accessible"] = False

    route = evaluate_route(graph, ["a", "b"])

    assert route.generalized_cost is None
    assert route.cost_breakdown is None
    assert route.accessibility_issues == ("a -> b: contains stairs",)
    assert route.violating_edge_count == 1
    assert route.violation_reason_count == 1
