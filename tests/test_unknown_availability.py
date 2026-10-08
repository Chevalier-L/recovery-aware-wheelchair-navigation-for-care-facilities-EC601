"""Availability uncertainty is not a Boolean accessibility decision."""

import json
from dataclasses import replace

import networkx as nx
import pytest

from wheelchair_navigation import routing
from wheelchair_navigation.dataset_audit import audit_dataset
from wheelchair_navigation.map_graph import load_indoor_map


def availability_graph(value="unknown"):
    graph = nx.Graph()
    graph.add_edge("a", "b", distance=3.0, wheelchair_accessible=value,
                   stairs=False, slope=0.0, surface="smooth",
                   door_width="not_applicable", automatic_door="not_applicable")
    return graph


@pytest.mark.parametrize("location", ["edge", "node"])
def test_unknown_availability_survives_loading(tmp_path, location):
    document = {
        "nodes": [{"id": n, "label": n, "x": i, "y": 0,
                   "wheelchair_accessible": "unknown" if location == "node" else True}
                  for i, n in enumerate(["a", "b"])],
        "edges": [{"source": "a", "target": "b", "distance": 3,
                   "wheelchair_accessible": "unknown" if location == "edge" else True}],
    }
    path = tmp_path / "unknown.json"
    path.write_text(json.dumps(document))
    graph = load_indoor_map(path)
    if location == "edge":
        assert graph.edges["a", "b"]["wheelchair_accessible"] == "unknown"
        assert graph.edges["a", "b"]["attribute_provenance"]["wheelchair_accessible"].state == "unknown"
    else:
        assert graph.nodes["a"]["wheelchair_accessible"] == "unknown"


def test_geometric_route_reports_indeterminate_not_a_hard_violation():
    route = routing.standard_shortest_path(availability_graph(), "a", "b")
    assert route.nodes == ["a", "b"]
    assert route.distance == 3
    assert route.availability_status == "indeterminate"
    assert route.generalized_cost is None
    assert route.cost_breakdown is None
    assert route.accessibility_issues == ()
    assert route.violating_edge_count == 0
    assert route.unknown_attribute_count == 1
    assert route.unknown_data_distance == 3
    assert route.data_coverage_ratio == 0


@pytest.mark.parametrize("planner", [routing.shortest_accessible_path, routing.wheelchair_optimal_path])
@pytest.mark.parametrize("location", ["edge", "start", "destination", "intermediate"])
def test_wheelchair_route_requires_known_availability(planner, location):
    graph = availability_graph("unknown" if location == "edge" else True)
    if location in {"start", "destination"}:
        graph.nodes["a" if location == "start" else "b"]["wheelchair_accessible"] = "unknown"
    elif location == "intermediate":
        graph.add_edge("b", "c", **graph.edges["a", "b"])
        graph.nodes["b"]["wheelchair_accessible"] = "unknown"
    with pytest.raises(routing.IndeterminateAccessibilityError, match="unknown.*availability"):
        planner(graph, "a", "c" if location == "intermediate" else "b")


@pytest.mark.parametrize("operation", [routing.is_edge_wheelchair_accessible,
                                      routing.wheelchair_edge_cost,
                                      routing.wheelchair_edge_cost_breakdown])
def test_low_level_wheelchair_boundary_does_not_return_false_or_cost_for_unknown(operation):
    with pytest.raises(routing.IndeterminateAccessibilityError):
        operation(availability_graph().edges["a", "b"])


@pytest.mark.parametrize("planner", [routing.shortest_accessible_path, routing.wheelchair_optimal_path])
def test_known_alternative_can_be_used_without_claiming_unknown_is_a_barrier(planner):
    graph = availability_graph()
    edge = dict(graph.edges["a", "b"], wheelchair_accessible=True, distance=2)
    graph.add_edge("a", "c", **edge)
    graph.add_edge("c", "b", **edge)
    route = planner(graph, "a", "b")
    assert route.nodes == ["a", "c", "b"]
    assert route.distance == 4
    assert route.generalized_cost == 4
    assert graph.edges["a", "b"]["wheelchair_accessible"] == "unknown"


@pytest.mark.parametrize("planner", [routing.shortest_accessible_path, routing.wheelchair_optimal_path])
def test_unrelated_unknown_component_does_not_change_a_known_route(planner):
    graph = availability_graph(True)
    graph.add_edge("x", "y", **availability_graph().edges["a", "b"])
    assert planner(graph, "a", "b").generalized_cost == 3


def test_false_remains_confirmed_exclusion_and_true_retains_metrics():
    known = routing.standard_shortest_path(availability_graph(True), "a", "b")
    assert known.generalized_cost == 3
    assert known.unknown_attribute_count == 0
    assert known.data_coverage_ratio == 1
    excluded = routing.standard_shortest_path(availability_graph(False), "a", "b")
    assert excluded.accessibility_issues == ("a -> b: marked wheelchair-inaccessible",)
    assert excluded.violating_edge_count == 1
    with pytest.raises(ValueError, match="No wheelchair-accessible route") as error:
        routing.shortest_accessible_path(availability_graph(False), "a", "b")
    assert not isinstance(error.value, routing.IndeterminateAccessibilityError)


def test_audit_counts_unknown_availability_separately_from_known_provenance():
    report = audit_dataset(availability_graph())
    assert report["unknown_availability_edges"] == 1
    assert report["complete_edges"] == 0
    assert report["unknown_attribute_count"] == 1
    assert report["known_attribute_count"] == 4
    assert report["unknown_data_distance"] == 3
    assert report["data_coverage_ratio"] == 0


def test_cli_preserves_geometric_result_when_wheelchair_routes_are_indeterminate(tmp_path, capsys):
    from wheelchair_navigation.cli import main
    document = {
        "nodes": [{"id": n, "label": n, "x": i, "y": 0,
                   "wheelchair_accessible": "unknown"} for i, n in enumerate(["a", "b"])],
        "edges": [{"source": "a", "target": "b", **availability_graph().edges["a", "b"]}],
    }
    path = tmp_path / "map.json"
    path.write_text(json.dumps(document))
    image = tmp_path / "topology.png"
    assert main(["--map", str(path), "--start", "a", "--destination", "b",
                 "--output", str(image)]) == 0
    output = capsys.readouterr().out
    assert "Shortest route (3 m): a -> b" in output
    assert "Wheelchair-accessible route: indeterminate" in output
    assert "Wheelchair-optimal route: indeterminate" in output
    assert "route violates a hard constraint" not in output
    assert image.stat().st_size > 0


def test_plot_unknown_is_not_classified_as_accessible_or_barrier(tmp_path):
    import matplotlib.pyplot as plt
    from wheelchair_navigation.visualization import draw_routes
    graph = availability_graph()
    for i, node in enumerate(graph):
        graph.nodes[node].update(pos=(i, 0), label=node, wheelchair_accessible="unknown")
    route = routing.standard_shortest_path(graph, "a", "b")
    figure, axes = draw_routes(graph, route, None)
    labels = axes.get_legend_handles_labels()[1]
    assert "Unknown wheelchair availability" in labels
    assert "Accessibility barrier" not in labels
    plt.close(figure)


@pytest.mark.parametrize("evidence", ["excluded_edge", "stairs"])
def test_plot_keeps_confirmed_barriers_visible_with_unknown_availability(evidence):
    import matplotlib.pyplot as plt
    from wheelchair_navigation.visualization import draw_routes
    graph = availability_graph(False if evidence == "excluded_edge" else "unknown")
    if evidence == "stairs":
        graph.edges["a", "b"]["stairs"] = True
    for i, node in enumerate(graph):
        graph.nodes[node].update(pos=(i, 0), label=node, wheelchair_accessible="unknown")
    route = routing.standard_shortest_path(graph, "a", "b")
    assert route.accessibility_issues
    figure, axes = draw_routes(graph, route, None)
    assert "Accessibility barrier" in axes.get_legend_handles_labels()[1]
    plt.close(figure)


@pytest.mark.parametrize("planner", [routing.shortest_accessible_path, routing.wheelchair_optimal_path])
def test_unknown_availability_stays_indeterminate_under_reject_policy(planner):
    graph = availability_graph()
    graph.edges["a", "b"]["slope"] = "unknown"
    profile = replace(routing.DEFAULT_CONFIG, unknown_data_policy=routing.UnknownDataPolicy.REJECT)
    with pytest.raises(routing.IndeterminateAccessibilityError):
        planner(graph, "a", "b", profile)


def test_reject_policy_with_unrelated_unknown_availability_keeps_legacy_no_route():
    graph = availability_graph(True)
    graph.edges["a", "b"]["slope"] = "unknown"
    graph.add_edge("x", "y", **availability_graph().edges["a", "b"])
    profile = replace(routing.DEFAULT_CONFIG, unknown_data_policy=routing.UnknownDataPolicy.REJECT)
    with pytest.raises(ValueError, match="No wheelchair-accessible route") as error:
        routing.shortest_accessible_path(graph, "a", "b", profile)
    assert not isinstance(error.value, routing.IndeterminateAccessibilityError)


@pytest.mark.parametrize("planner", [routing.shortest_accessible_path, routing.wheelchair_optimal_path])
def test_reject_diagnostic_finds_longer_availability_only_alternative(planner):
    graph = availability_graph(True)
    graph.edges["a", "b"].update(distance=1, slope="unknown")
    edge = dict(availability_graph(True).edges["a", "b"], distance=1)
    graph.add_edge("a", "c", **dict(edge, wheelchair_accessible="unknown"))
    graph.add_edge("c", "b", **edge)
    profile = replace(routing.DEFAULT_CONFIG, unknown_data_policy=routing.UnknownDataPolicy.REJECT)
    with pytest.raises(routing.IndeterminateAccessibilityError):
        planner(graph, "a", "b", profile)
