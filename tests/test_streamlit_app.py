"""UI-boundary tests using real graphs, planners and Streamlit widgets."""

from pathlib import Path
from copy import deepcopy
from itertools import combinations
from io import BytesIO
from dataclasses import replace
from math import isnan

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PathCollection
import networkx as nx
import pytest
from streamlit.testing.v1 import AppTest
from PIL import Image

from wheelchair_navigation import streamlit_app as app
from wheelchair_navigation.visualization import draw_routes
from wheelchair_navigation.recovery import BlockageEpisode, simulate_episode
from wheelchair_navigation.routing import PROTOTYPE_PROFILES, evaluate_route


APP_FILE = Path(__file__).parents[1] / "src/wheelchair_navigation/streamlit_app.py"


def test_setup_rejects_identical_or_invalid_endpoints():
    graph = app.load_selected_map("Synthetic assisted-care")
    with pytest.raises(ValueError, match="different"):
        app.plan_routes(graph, "entrance", "entrance", "balanced")
    with pytest.raises(ValueError, match="Unknown"):
        app.plan_routes(graph, "missing", "entrance", "balanced")


def test_synthetic_routes_retain_computed_tradeoff():
    graph = app.load_selected_map("Synthetic assisted-care")
    results = app.plan_routes(graph, "resident_room_a", "activity_room", "balanced")
    accessible = results["Accessible shortest"]["route"]
    optimal = results["Wheelchair-optimal"]["route"]
    assert accessible.distance == 11
    assert accessible.generalized_cost == 21
    assert optimal.distance == 17
    assert optimal.generalized_cost == 17
    row = app.route_summary("Wheelchair-optimal", results["Wheelchair-optimal"], 11)
    assert row["Detour ratio"] == pytest.approx(17 / 11)
    assert row["Generalized score"] == 17
    assert "6.00 m longer" in " ".join(app.route_explanations(results))
    assert "4.00 lower" in " ".join(app.route_explanations(results))


def test_raw_clinic_keeps_geometry_and_indeterminate_status():
    graph = app.load_selected_map("Raw Open-RMF Clinic")
    results = app.plan_routes(graph, "L1_v393", "L1_v420", "balanced")
    assert results["Geometric shortest"]["status"] == "available"
    route = results["Geometric shortest"]["route"]
    assert route.distance == pytest.approx(53.92420413853376)
    assert route.availability_status == "indeterminate"
    assert route.generalized_cost is None
    for name in ("Accessible shortest", "Wheelchair-optimal"):
        assert results[name]["status"] == "indeterminate"
        row = app.route_summary(name, results[name], route.distance)
        assert row["Distance (m)"] is None
        assert row["Generalized score"] is None
        assert "unknown" in results[name]["reason"]


def test_confirmed_infeasibility_is_not_indeterminate():
    graph = nx.Graph()
    graph.add_edge("a", "b", distance=1, wheelchair_accessible=False, stairs=True)
    results = app.plan_routes(graph, "a", "b", "balanced")
    assert results["Geometric shortest"]["route"].distance == 1
    assert results["Accessible shortest"]["status"] == "infeasible"
    assert results["Wheelchair-optimal"]["status"] == "infeasible"


def test_disconnected_graph_is_reported_without_crashing():
    graph = nx.Graph()
    graph.add_nodes_from(("a", "b"))
    results = app.plan_routes(graph, "a", "b", "balanced")
    assert all(result["status"] == "infeasible" for result in results.values())


def test_unsubmitted_draft_does_not_call_route_dependencies():
    calls = []

    def unexpected_loader(_name):
        calls.append("loader")
        raise AssertionError("draft edits must not load a result graph")

    snapshot, error = app.update_route_snapshot(
        False, {"map_name": "previous"},
        "Synthetic assisted-care", "resident_room_a", "activity_room", "balanced",
        graph_loader=unexpected_loader,
    )

    assert snapshot == {"map_name": "previous"}
    assert error is None
    assert calls == []


@pytest.mark.parametrize(
    ("map_name", "start", "destination", "expected_status"),
    [
        ("Synthetic assisted-care", "resident_room_a", "activity_room", "feasible"),
        ("Synthetic assisted-care", "resident_room_a", "stairs_landing", "infeasible"),
        ("Raw Open-RMF Clinic", "L1_v401", "L1_v420", "indeterminate"),
    ],
)
def test_every_normally_completed_route_state_replaces_the_snapshot(
    map_name, start, destination, expected_status
):
    previous = {"map_name": "previous"}

    snapshot, error = app.update_route_snapshot(
        True, previous, map_name, start, destination, "balanced"
    )

    assert error is None
    assert snapshot is not previous
    assert snapshot["map_name"] == map_name
    assert snapshot["start"] == start
    assert snapshot["destination"] == destination
    assert snapshot["profile"] == "balanced"
    assert app.overall_route_status(snapshot["results"]) == expected_status


def test_failed_calculation_preserves_the_previous_independent_snapshot():
    previous_graph = app.load_selected_map("Synthetic assisted-care")
    previous = {
        "map_name": "Synthetic assisted-care",
        "start": "resident_room_a",
        "destination": "activity_room",
        "profile": "balanced",
        "graph": previous_graph,
        "display_names": {node: app.node_display_name(previous_graph, node) for node in previous_graph},
        "results": app.plan_routes(previous_graph, "resident_room_a", "activity_room", "balanced"),
    }

    def fail_planner(*_args):
        raise RuntimeError("controlled failure")

    snapshot, error = app.update_route_snapshot(
        True, previous, "Raw Open-RMF Clinic", "L1_v401", "L1_v420", "balanced",
        planner=fail_planner,
    )

    assert snapshot is previous
    assert error == "controlled failure"
    assert snapshot["graph"] is previous_graph
    assert snapshot["map_name"] == "Synthetic assisted-care"


def test_snapshot_graph_results_and_names_do_not_share_loader_objects():
    loaded = app.load_selected_map("Clinic + synthetic overlay")

    snapshot, error = app.update_route_snapshot(
        True, None, "Clinic + synthetic overlay", "L1_v401", "L1_v420", "balanced",
        graph_loader=lambda _name: loaded,
    )
    loaded.nodes["L1_v401"]["label"] = "changed after submission"
    loaded.clear()

    assert error is None
    assert "L1_v401" in snapshot["graph"]
    assert snapshot["display_names"]["L1_v401"] == "Waypoint 401"
    assert snapshot["results"]["Wheelchair-optimal"]["route"].distance == pytest.approx(43.99766826761262)


def test_draft_change_warning_clears_when_inputs_return_to_snapshot():
    snapshot = {
        "map_name": "Clinic + synthetic overlay",
        "start": "L1_v401",
        "destination": "L1_v420",
        "profile": "balanced",
    }

    assert app.inputs_changed(snapshot, "Clinic + synthetic overlay", "L1_v401", "L1_v403", "balanced")
    assert app.inputs_changed(snapshot, "Clinic + synthetic overlay", "L1_v401", "L1_v420", "slope_sensitive")
    assert not app.inputs_changed(snapshot, "Clinic + synthetic overlay", "L1_v401", "L1_v420", "balanced")


def test_tradeoff_summary_uses_only_an_available_accurate_reference():
    synthetic = app.plan_routes(
        app.load_selected_map("Synthetic assisted-care"),
        "resident_room_a", "activity_room", "balanced",
    )
    assert app.route_tradeoff_summary(synthetic) == (
        "17.00 m — 6.00 m longer than the shortest route, with a Model score 4.00 points lower."
    )

    raw = app.plan_routes(
        app.load_selected_map("Raw Open-RMF Clinic"), "L1_v401", "L1_v420", "balanced"
    )
    assert app.route_tradeoff_summary(raw) is None

    disconnected = nx.Graph()
    disconnected.add_nodes_from(("a", "b"))
    assert app.route_tradeoff_summary(app.plan_routes(disconnected, "a", "b", "balanced")) is None


def test_comparison_rows_preserve_path_status_and_wheelchair_feasibility():
    results = app.plan_routes(
        app.load_selected_map("Raw Open-RMF Clinic"), "L1_v401", "L1_v420", "balanced"
    )

    rows = app.comparison_rows(results)

    assert rows[0]["Path status"] == "available"
    assert rows[0]["Wheelchair feasibility"] == "indeterminate"
    assert rows[0]["Distance"] == "41.91 m"
    assert rows[0]["Model score"] == "—"
    assert rows[1]["Path status"] == "indeterminate"
    assert rows[1]["Wheelchair feasibility"] == "indeterminate"


def test_comparison_shortens_unknown_reason_without_changing_original_results():
    results = app.plan_routes(
        app.load_selected_map("Raw Open-RMF Clinic"), "L1_v401", "L1_v420", "balanced"
    )
    original_reason = results["Wheelchair-optimal"]["reason"]
    rows = app.comparison_rows(results)
    assert rows[2]["Difference / geometry"] == "Required wheelchair availability unknown"
    assert results["Wheelchair-optimal"]["reason"] == original_reason
    assert "L1_v401" in original_reason


def test_display_constraint_reason_uses_snapshot_names_without_partial_id_replacement():
    names = {"lobby": "Reception Lobby", "stairs_landing": "Stair Landing"}
    assert app.display_constraint_reason(
        "lobby -> stairs_landing: contains stairs", names
    ) == "Reception Lobby → Stair Landing: contains stairs"
    assert app.display_constraint_reason("other_lobby: unknown", names) == "other_lobby: unknown"


def test_primary_explanation_precedes_map_in_reading_order_and_sequence_is_not_repeated():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.button[0].click().run()
    assert not at.exception
    elements = list(at)
    why = next(i for i, item in enumerate(elements)
               if item.type == "subheader" and item.value == "Why this route")
    images = [i for i, item in enumerate(elements) if item.type == "image"]
    assert why < images[1]
    descriptions = [item.value for item in at.markdown if "Map description:" in item.value]
    assert descriptions
    assert all("→" not in description for description in descriptions)
    sequences = [item.value for item in at.markdown if "**Waypoint sequence:**" in item.value]
    assert len(sequences) == 2  # One primary and one distinct alternative.


def test_overlay_routes_and_raw_reload_are_independent():
    graph = app.load_selected_map("Clinic + synthetic overlay")
    results = app.plan_routes(graph, "L1_v401", "L1_v420", "balanced")
    assert results["Accessible shortest"]["route"].distance == pytest.approx(41.91229184917517)
    assert results["Accessible shortest"]["route"].generalized_cost == pytest.approx(45.38281339961175)
    assert results["Wheelchair-optimal"]["route"].distance == pytest.approx(43.99766826761262)
    assert results["Wheelchair-optimal"]["route"].generalized_cost == pytest.approx(43.99766826761262)
    raw = app.load_selected_map("Raw Open-RMF Clinic")
    assert raw.edges["L1_v393", "L1_v420"]["wheelchair_accessible"] == "unknown"


def test_hard_constraint_explanation_uses_computed_violations():
    graph = app.load_selected_map("Clinic + synthetic overlay")
    results = app.plan_routes(graph, "L1_v393", "L1_v420", "balanced")
    geometric = results["Geometric shortest"]["route"]
    assert geometric.violating_edge_count == 1
    explanations = app.route_explanations(results)
    assert any(issue in explanations for issue in geometric.accessibility_issues)
    assert results["Accessible shortest"]["route"].distance == pytest.approx(54.266831741749)


def test_unsubmitted_and_invalid_form_have_no_route_results():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    assert not at.exception
    assert not at.table
    assert len(at.get("image")) == 1  # Orientation only, with no planned route.
    assert not at.tabs
    at.selectbox(key="start").set_value("entrance")
    at.selectbox(key="destination").set_value("entrance")
    at.run()
    assert not at.table
    at.selectbox(key="start").set_value("entrance")
    at.selectbox(key="destination").set_value("entrance")
    at.button[0].click().run()
    assert not at.exception
    assert any("different" in error.value for error in at.error)
    assert not at.table


def test_editing_inputs_keeps_previous_result_and_restoring_them_clears_update_notice():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value("Clinic + synthetic overlay").run()
    at.button[0].click().run()
    assert not at.exception
    assert at.metric[0].value == "44.00 m"

    at.selectbox(key="destination").set_value("L1_v403").run()
    assert not at.exception
    assert at.metric[0].value == "44.00 m"
    assert any("Inputs changed" in warning.value for warning in at.warning)
    assert any("Previous calculation" in markdown.value for markdown in at.markdown)

    at.selectbox(key="destination").set_value("L1_v420").run()
    assert not at.exception
    assert at.metric[0].value == "44.00 m"
    assert not any("Inputs changed" in warning.value for warning in at.warning)
    assert not any("Previous calculation" in markdown.value for markdown in at.markdown)


def test_switching_editor_map_preserves_every_visible_part_of_previous_snapshot():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value("Clinic + synthetic overlay").run()
    at.button[0].click().run()
    at.selectbox(key="map").set_value("Synthetic assisted-care").run()

    assert not at.exception
    assert at.metric[0].value == "44.00 m"
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert comparison.iloc[2]["Distance"] == "44.00 m"
    assert any(
        "Clinic + synthetic overlay" in markdown.value and "Previous calculation" in markdown.value
        for markdown in at.markdown
    )
    assert any("synthetic_scenario" in str(table.value) for table in at.table)


@pytest.mark.parametrize(
    ("map_name", "start", "destination", "expected_distance", "indeterminate"),
    [
        ("Synthetic assisted-care", "resident_room_a", "activity_room", 17, False),
        ("Raw Open-RMF Clinic", "L1_v393", "L1_v420", 53.92420413853376, True),
        ("Clinic + synthetic overlay", "L1_v401", "L1_v420", 43.99766826761262, False),
    ],
)
def test_submitted_ui_flows_and_map_switch_keeps_previous_results(
    map_name, start, destination, expected_distance, indeterminate
):
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value(map_name).run()
    assert not at.table
    at.selectbox(key="start").set_value(start)
    at.selectbox(key="destination").set_value(destination)
    at.button[0].click().run()
    assert not at.exception
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert comparison.iloc[0]["Path status"] == "available"
    if indeterminate:
        assert comparison.iloc[1]["Wheelchair feasibility"] == "indeterminate"
        assert comparison.iloc[2]["Wheelchair feasibility"] == "indeterminate"
        assert comparison.iloc[0]["Distance"] == "53.92 m"
        assert comparison.iloc[0]["Model score"] == "—"
        assert any("indeterminate" in info.value.lower() for info in at.info)
    else:
        assert comparison.iloc[2]["Wheelchair feasibility"] == "feasible"
        assert comparison.iloc[2]["Distance"] == f"{expected_distance:.2f} m"
        assert any("Wheelchair-optimal" in message.value for message in at.success)
        assert at.metric[0].value == f"{expected_distance:.2f} m"
        assert len(at.table) >= 3  # Comparison, cost components and quality.
    if map_name == "Clinic + synthetic overlay":
        assert any("synthetic_scenario" in markdown.value for markdown in at.markdown)
        cost = next(table.value for table in at.table if "Component" in table.value.columns).set_index("Component")
        assert cost.loc["Distance", "Score"] == "44.00"
        assert cost.loc["Surface", "Score"] == "0.00"
        assert cost.loc["Total", "Score"] == "44.00"
        quality = next(table.value for table in at.table if "Coverage" in table.value.columns).iloc[2]
        assert quality["Known distance"] == "44.00 m"
        assert quality["Unknown distance"] == "0.00 m"
        assert quality["Coverage"] == "100.0%"
        assert quality["Unknown attributes"] == 0
        assert quality["Low-confidence attributes"] == 3
        sources = next(table.value for table in at.table if "Sources (edge-attribute counts)" in table.value.columns)
        assert any("synthetic_scenario" in source for source in sources["Sources (edge-attribute counts)"])
    if indeterminate:
        quality = next(table.value for table in at.table if "Coverage" in table.value.columns).iloc[0]
        assert quality["Known distance"] == "0.00 m"
        assert quality["Unknown distance"] == "53.92 m"
        assert quality["Unknown availability edges"] == 1
        assert quality["Unknown availability nodes"] == 2
        assert quality["Coverage"] == "0.0%"
    other = "Raw Open-RMF Clinic" if map_name != "Raw Open-RMF Clinic" else "Synthetic assisted-care"
    at.selectbox(key="map").set_value(other).run()
    assert not at.exception
    assert any("Inputs changed" in warning.value for warning in at.warning)
    assert any("Previous calculation" in markdown.value for markdown in at.markdown)
    assert next(table.value for table in at.table if "Path status" in table.value.columns).equals(comparison)
    other_graph = app.load_selected_map(other)
    assert at.selectbox(key="start").value in other_graph
    assert at.selectbox(key="destination").value in other_graph
    assert len(at.get("image")) >= 2
    assert not at.tabs


@pytest.mark.parametrize(
    ("value", "kind", "expected"),
    [
        (53.92420413853376, "distance", "53.92 m"),
        (45.38281339961175, "score", "45.38"),
        (3.470521550436575, "component", "3.47"),
        (1.0497557238325657, "ratio", "1.05"),
        (0.4375, "coverage", "43.8%"),
        (0.03549, "slope", "0.035"),
        (0, "distance", "0.00 m"),
        (None, "distance", "—"),
        (None, "score", "—"),
    ],
)
def test_consistent_presentation_formatting(value, kind, expected):
    assert app.format_value(value, kind) == expected


def test_formatting_does_not_round_or_mutate_backend_results():
    graph = app.load_selected_map("Clinic + synthetic overlay")
    results = app.plan_routes(graph, "L1_v401", "L1_v420", "balanced")
    route = results["Accessible shortest"]["route"]
    assert app.format_value(route.distance, "distance") == "41.91 m"
    assert app.format_value(route.generalized_cost, "score") == "45.38"
    assert route.distance == pytest.approx(41.91229184917517, rel=0, abs=1e-12)
    assert route.generalized_cost == pytest.approx(45.38281339961175, rel=0, abs=1e-12)
    assert route.cost_breakdown.surface_penalty == pytest.approx(3.470521550436575, rel=0, abs=1e-12)


def test_geometric_barrier_status_is_explicit_even_when_path_exists():
    graph = app.load_selected_map("Clinic + synthetic overlay")
    results = app.plan_routes(graph, "L1_v393", "L1_v420", "balanced")
    assert results["Geometric shortest"]["status"] == "available"
    assert app.route_feasibility(results["Geometric shortest"]) == "infeasible"
    assert app.route_feasibility(results["Accessible shortest"]) == "feasible"
    raw = app.plan_routes(app.load_selected_map("Raw Open-RMF Clinic"), "L1_v393", "L1_v420", "balanced")
    assert app.route_feasibility(raw["Geometric shortest"]) == "indeterminate"
    assert app.route_feasibility(raw["Wheelchair-optimal"]) == "indeterminate"


def test_primary_views_group_identical_routes_in_optimal_first_order():
    graph = app.load_selected_map("Clinic + synthetic overlay")
    tradeoff = app.plan_routes(graph, "L1_v401", "L1_v420", "balanced")
    assert app.route_views(tradeoff) == [
        ["Wheelchair-optimal"], ["Accessible shortest", "Geometric shortest"]
    ]
    identical = app.plan_routes(app.load_selected_map("Synthetic assisted-care"), "entrance", "lobby", "balanced")
    assert app.route_views(identical) == [["Wheelchair-optimal", "Accessible shortest", "Geometric shortest"]]
    raw = app.plan_routes(app.load_selected_map("Raw Open-RMF Clinic"), "L1_v393", "L1_v420", "balanced")
    assert app.route_views(raw) == [["Geometric shortest"]]


def test_submitted_barrier_route_displays_explicit_wheelchair_warning():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value("Clinic + synthetic overlay").run()
    at.selectbox(key="start").set_value("L1_v393")
    at.selectbox(key="destination").set_value("L1_v420")
    at.button[0].click().run()
    assert not at.exception
    assert any("Geometric shortest is not wheelchair-feasible" in warning.value for warning in at.warning)
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert comparison.iloc[0]["Path status"] == "available"
    assert comparison.iloc[0]["Wheelchair feasibility"] == "infeasible"
    assert comparison.iloc[1]["Wheelchair feasibility"] == "feasible"
    assert comparison.iloc[2]["Wheelchair feasibility"] == "feasible"


def test_identical_routes_render_once_with_waypoint_ids_and_detail_expanders():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="start").set_value("entrance")
    at.selectbox(key="destination").set_value("lobby")
    at.button[0].click().run()
    assert not at.exception
    assert len(at.get("image")) == 2  # Orientation plus one shared result map.
    assert not at.tabs
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert all("Same geometry" in relationship for relationship in comparison.iloc[:2]["Difference / geometry"])
    waypoints = next(table.value for table in at.table if "Node ID" in table.value.columns)
    assert list(waypoints["Node ID"]) == ["entrance", "lobby"]
    assert any("provenance" in expander.label.lower() for expander in at.expander)


@pytest.mark.parametrize(
    ("node", "label", "expected"),
    [
        ("resident_room_a", "resident_room_a", "Resident Room A"),
        ("nurse_station", None, "Nurse Station"),
        ("L1_v401", "junction 401", "Waypoint 401"),
        ("L1_v401", None, "Waypoint 401"),
        ("L1_v398", "L1_left_nurse_center", "Left Nurse Center"),
        ("L1_v395", "L1_sub_waiting_area_2", "Sub Waiting Area 2"),
        ("L1_v418", "L1_sub_waiting_sucks_6", "Waypoint 418"),
    ],
)
def test_node_display_names_use_source_names_or_compact_ids_without_mutation(node, label, expected):
    graph = nx.Graph()
    graph.add_node(node, label=label)
    before = deepcopy(dict(graph.nodes(data=True)))
    assert app.node_display_name(graph, node) == expected
    assert dict(graph.nodes(data=True)) == before
    assert list(graph) == [node]


@pytest.mark.parametrize("map_name", app.MAP_OPTIONS)
def test_orientation_map_is_labeled_neutral_topology_without_planned_routes(map_name):
    graph = app.load_selected_map(map_name)
    before = app.load_selected_map(map_name)
    figure, axes = app.draw_orientation_map(graph)
    try:
        labels = {text.get_text() for text in axes.texts}
        if map_name == "Synthetic assisted-care":
            assert {"Resident Room A", "Indoor Garden", "Nurse Station"} <= labels
        else:
            assert {"Waypoint 401", "Left Nurse Center", "Sub Waiting Area 2"} <= labels
            assert "Room 401" not in labels
            assert not any(label.startswith("L1_") for label in labels)
        assert len(axes.texts) == graph.number_of_nodes()
        assert all(text.anncoords == "offset points" for text in axes.texts)
        markers = next(item for item in axes.collections if isinstance(item, PathCollection))
        assert [tuple(pos) for pos in markers.get_offsets()] == [data["pos"] for _, data in graph.nodes(data=True)]
        assert max(markers.get_sizes()) <= 80
        assert all(red == green == blue for red, green, blue, _ in markers.get_facecolors())
        edges = next(item for item in axes.collections if isinstance(item, LineCollection))
        assert len(edges.get_segments()) == graph.number_of_edges()
        assert all(red == green == blue for red, green, blue, _ in edges.get_colors())
        assert axes.get_legend() is None
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        boxes = [text.get_window_extent(renderer) for text in axes.texts]
        assert all(not a.overlaps(b) for a, b in combinations(boxes, 2))
        for box in boxes + [axes.title.get_window_extent(renderer)]:
            assert figure.bbox.contains(box.x0, box.y0)
            assert figure.bbox.contains(box.x1, box.y1)
        assert dict(graph.nodes(data=True)) == dict(before.nodes(data=True))
        assert list(graph.edges(data=True)) == list(before.edges(data=True))
        assert graph.graph == before.graph
    finally:
        plt.close(figure)


def test_orientation_and_dropdown_names_are_present_before_submission():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    assert not at.exception
    assert len(at.get("image")) == 1
    assert "Resident Room A" in at.selectbox(key="start").options
    assert at.selectbox(key="start").value == "resident_room_a"
    assert not at.metric
    assert not at.tabs
    at.selectbox(key="map").set_value("Raw Open-RMF Clinic").run()
    assert "Waypoint 401" in at.selectbox(key="start").options
    assert "Left Nurse Center" in at.selectbox(key="start").options
    assert at.selectbox(key="start").value == "L1_v401"
    assert len(at.get("image")) == 1
    assert not at.metric


def test_task_oriented_result_structure_has_no_navigation_only_tabs():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.button[0].click().run()

    assert not at.exception
    headers = [header.value for header in at.header]
    assert headers[:4] == [
        "Plan a Route", "Recommended Route", "Compare Alternatives", "Data and Limitations"
    ]
    assert not at.tabs
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert list(comparison.columns[:6]) == [
        "Recommended", "Route", "Path status", "Wheelchair feasibility", "Distance", "Model score"
    ]
    assert comparison.iloc[2]["Recommended"] == "★ Recommended"
    assert len(at.get("image")) == 3  # Orientation, recommendation, and one distinct alternative.


def test_raw_clinic_result_keeps_available_geometry_separate_from_indeterminate_feasibility():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value("Raw Open-RMF Clinic").run()
    at.button[0].click().run()

    assert not at.exception
    assert "Why wheelchair routing cannot be determined" in [header.value for header in at.header]
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert comparison.iloc[0]["Path status"] == "available"
    assert comparison.iloc[0]["Wheelchair feasibility"] == "indeterminate"
    assert comparison.iloc[0]["Distance"] == "41.91 m"
    assert comparison.iloc[0]["Model score"] == "—"
    assert len(at.get("image")) == 2  # Orientation plus geometric reference; no empty maps.


@pytest.mark.parametrize(
    ("map_name", "destination", "profile", "heading", "distance", "coverage", "reason"),
    [
        (
            "Raw Open-RMF Clinic", "L1_v420", "balanced",
            "Why wheelchair routing cannot be determined", "41.91 m", "0.0%", "unknown",
        ),
        (
            "Clinic + synthetic overlay", "L1_v403", "slope_sensitive",
            "Why wheelchair routing cannot be determined", "8.73 m", "0.0%", "unknown",
        ),
        (
            "Synthetic assisted-care", "stairs_landing", "slope_sensitive",
            "Why no wheelchair route is available", "15.00 m", "100.0%", "contains stairs",
        ),
    ],
)
def test_required_reference_only_scenarios_keep_existing_status_and_values(
    map_name, destination, profile, heading, distance, coverage, reason
):
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value(map_name).run()
    at.selectbox(key="destination").set_value(destination)
    at.selectbox(key="profile").set_value(profile)
    at.button[0].click().run()

    assert not at.exception
    assert heading in [header.value for header in at.header]
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert comparison.iloc[0]["Distance"] == distance
    assert comparison.iloc[0]["Data coverage"] == coverage
    assert comparison.iloc[0]["Model score"] == "—"
    visible_explanation = " ".join(
        [item.value for item in (*at.info, *at.error, *at.warning, *at.markdown)]
    ).lower()
    assert reason in visible_explanation


def test_data_and_provenance_use_one_layered_detail_entry_each():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value("Clinic + synthetic overlay").run()
    at.button[0].click().run()

    labels = [expander.label for expander in at.expander]
    assert labels.count("Research data-quality details") == 1
    assert labels.count("Technical provenance") == 1
    assert "Constraint details and routing status" not in labels
    assert any("Synthetic accessibility overlay" in markdown.value for markdown in at.markdown)


def test_raw_clinic_reports_indeterminate_without_empty_route_plots():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value("Raw Open-RMF Clinic").run()
    at.button[0].click().run()
    assert not at.exception
    assert not at.tabs
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert list(comparison["Path status"]) == ["available", "indeterminate", "indeterminate"]
    assert list(comparison["Wheelchair feasibility"]) == ["indeterminate"] * 3
    assert len(at.get("image")) == 2


def test_overlay_comparison_draws_shared_geometric_accessible_path_once():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value("Clinic + synthetic overlay").run()
    at.button[0].click().run()
    assert not at.exception
    assert not at.tabs
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert comparison.iloc[1]["Difference / geometry"] == "Same geometry as Geometric shortest"
    alternative = next(expander for expander in at.expander if expander.label.startswith("Alternative geometry"))
    assert len(alternative.get("image")) == 1
    waypoints = next(
        table.value for table in at.table
        if "Node ID" in table.value.columns and len(table.value) == 7
    )
    assert list(waypoints["Node ID"]) == ["L1_v401", "L1_v399", "L1_v416", "L1_v421", "L1_v423", "L1_v417", "L1_v420"]
    assert len(at.get("image")) == 3  # Orientation, primary, one distinct alternative.


def test_three_distinct_paths_reach_their_correct_compact_views(monkeypatch):
    from wheelchair_navigation import map_graph, visualization

    graph = nx.Graph()
    for node, pos in (
        ("resident_room_a", (0, 0)), ("activity_room", (4, 0)),
        ("stairs_landing", (2, 0)), ("rough_junction", (2, 1)), ("smooth_junction", (2, -1)),
    ):
        graph.add_node(node, pos=pos, label=node, wheelchair_accessible=True)
    for middle, distance, stairs, surface in (
        ("stairs_landing", 1, True, "smooth"),
        ("rough_junction", 3, False, "rough"),
        ("smooth_junction", 4, False, "smooth"),
    ):
        for u, v in (("resident_room_a", middle), (middle, "activity_room")):
            graph.add_edge(u, v, distance=distance, stairs=stairs, surface=surface,
                           slope=0, wheelchair_accessible=True, kind="corridor")
    # Supply controlled topology at the file-loading boundary; use real planners
    # and the real renderer, recording the actual route arguments it receives.
    monkeypatch.setattr(map_graph, "load_indoor_map", lambda *args, **kwargs: deepcopy(graph))
    calls = []
    real_draw = visualization.draw_routes

    def record_draw(g, geometric, accessible, **kwargs):
        figure, axes = real_draw(g, geometric, accessible, **kwargs)
        calls.append((geometric, accessible, kwargs.get("wheelchair_route"),
                      [text.get_text() for text in axes.get_legend().get_texts()]))
        return figure, axes

    monkeypatch.setattr(visualization, "draw_routes", record_draw)
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.button[0].click().run()
    assert not at.exception
    assert not at.tabs
    alternative_maps = [
        expander for expander in at.expander if expander.label.startswith("Alternative geometry")
    ]
    assert len(alternative_maps) == 2
    assert all(len(expander.get("image")) == 1 for expander in alternative_maps)
    assert len(calls) == 3
    assert calls[0][2].nodes == ["resident_room_a", "smooth_junction", "activity_room"]
    assert calls[1][1].nodes == ["resident_room_a", "rough_junction", "activity_room"]
    assert calls[1][2] is None
    assert calls[2][0].nodes == ["resident_room_a", "stairs_landing", "activity_room"]
    assert calls[2][1:3] == (None, None)
    assert "Wheelchair-optimal" in calls[0][3]
    assert "Accessible shortest" in calls[1][3]
    assert "Geometric shortest" in calls[2][3]


def test_confirmed_infeasible_results_do_not_render_empty_routes():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="start").set_value("stairs_landing")
    at.selectbox(key="destination").set_value("dining_room")
    at.button[0].click().run()
    assert not at.exception
    assert not at.tabs
    comparison = next(table.value for table in at.table if "Path status" in table.value.columns)
    assert list(comparison["Path status"]) == ["available", "infeasible", "infeasible"]
    assert list(comparison["Wheelchair feasibility"]) == ["infeasible"] * 3
    assert len(at.get("image")) == 2


@pytest.mark.parametrize(
    ("map_name", "orientation_size", "result_size", "orientation_width", "result_width", "plot_count"),
    [
        ("Synthetic assisted-care", (9, 5), (9, 5), "stretch", 640, 3),
        ("Raw Open-RMF Clinic", (6, 6.3), (6, 6.3), 520, 380, 2),
        ("Clinic + synthetic overlay", (6, 6.3), (6, 6.3), 520, 380, 3),
    ],
)
def test_ui_result_plots_are_capped_without_changing_orientation(
    monkeypatch, map_name, orientation_size, result_size, orientation_width, result_width, plot_count
):
    import streamlit as st
    from matplotlib.figure import Figure
    plots = []
    real_savefig, real_image = Figure.savefig, st.image

    def record_savefig(figure, *args, **kwargs):
        plots.append([tuple(figure.get_size_inches()), None,
                      [text.get_fontsize() for text in figure.axes[0].texts]])
        return real_savefig(figure, *args, **kwargs)

    def record_image(image, **kwargs):
        plots[-1][1] = kwargs.get("width")
        return real_image(image, **kwargs)

    monkeypatch.setattr(Figure, "savefig", record_savefig)
    monkeypatch.setattr(st, "image", record_image)
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value(map_name).run()
    plots.clear()
    at.button[0].click().run()
    assert not at.exception
    assert len(plots) == plot_count
    assert tuple(plots[0][:2]) == (orientation_size, orientation_width)
    assert all(tuple(plot[:2]) == (result_size, result_width) for plot in plots[1:])
    assert all(fontsize == 9 for fontsize in plots[0][2])
    assert all(fontsize >= 11 for _, _, fonts in plots[1:] for fontsize in fonts)


@pytest.mark.parametrize(
    ("map_name", "plot_count", "centered"),
    [
        ("Synthetic assisted-care", 3, False),
        ("Raw Open-RMF Clinic", 2, True),
        ("Clinic + synthetic overlay", 3, True),
    ],
)
def test_fixed_width_plots_have_native_centered_layout(map_name, plot_count, centered):
    from streamlit.proto.Block_pb2 import Block

    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value(map_name).run()
    at.button[0].click().run()
    assert not at.exception
    parents = [
        block for block in at if hasattr(block, "children")
        for child in block.children.values() if child.type == "image"
    ]
    assert len(parents) == plot_count
    for index, parent in enumerate(parents):
        if centered or index > 0:
            assert parent.type == "flex_container"
            assert parent.proto.flex_container.direction == Block.FlexContainer.HORIZONTAL
            assert parent.proto.flex_container.justify == Block.FlexContainer.JUSTIFY_CENTER
            assert parent.proto.width_config.use_stretch
        else:
            assert parent.type in {"main", "column", "expander"}


@pytest.mark.parametrize("map_name", app.MAP_OPTIONS)
def test_compact_plots_number_only_primary_route_without_mutating_geometry(map_name):
    graph = app.load_selected_map(map_name)
    nodes_before = [(node, dict(data)) for node, data in graph.nodes(data=True)]
    edges_before = [(u, v, dict(data)) for u, v, data in graph.edges(data=True)]
    start, end = ("resident_room_a", "activity_room") if map_name == "Synthetic assisted-care" else ("L1_v401", "L1_v420")
    results = app.plan_routes(graph, start, end, "balanced")
    geometric = results["Geometric shortest"]["route"]
    optimal = results["Wheelchair-optimal"]["route"]
    primary = optimal or geometric
    figure, axes = draw_routes(graph, geometric, None, wheelchair_route=optimal, compact=True)
    try:
        assert {text.get_text() for text in axes.texts} == {str(index) for index in range(1, len(primary.nodes) + 1)}
        assert max(max(collection.get_sizes()) for collection in axes.collections if isinstance(collection, PathCollection)) < 1200
        legend = [text.get_text() for text in axes.get_legend().get_texts()]
        assert ("Wheelchair-optimal" if optimal else "Geometric shortest") in legend
        if optimal:
            assert not any("Shortest (" in label for label in legend)
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        legend_box = axes.get_legend().get_window_extent(renderer)
        assert legend_box.y1 < axes.bbox.y0
        assert figure.bbox.contains(legend_box.x0, legend_box.y0)
        assert figure.bbox.contains(legend_box.x1, legend_box.y1)
        title_box = axes.title.get_window_extent(renderer)
        assert figure.bbox.contains(title_box.x0, title_box.y0)
        assert figure.bbox.contains(title_box.x1, title_box.y1)
        assert [(node, dict(data)) for node, data in graph.nodes(data=True)] == nodes_before
        assert [(u, v, dict(data)) for u, v, data in graph.edges(data=True)] == edges_before
    finally:
        plt.close(figure)


def test_default_visualization_remains_full_label_comparison_without_opt_in():
    graph = app.load_selected_map("Clinic + synthetic overlay")
    results = app.plan_routes(graph, "L1_v401", "L1_v420", "balanced")
    figure, axes = draw_routes(graph, results["Geometric shortest"]["route"], results["Accessible shortest"]["route"],
                               wheelchair_route=results["Wheelchair-optimal"]["route"])
    try:
        assert "junction 401" in [text.get_text() for text in axes.texts]
        assert len(axes.texts) == 18
        assert all(size == 1200 for collection in axes.collections if isinstance(collection, PathCollection) for size in collection.get_sizes())
        assert len(axes.get_legend().get_texts()) == 5
    finally:
        plt.close(figure)


@pytest.mark.parametrize("map_name,pairs", [
    ("Synthetic assisted-care", (("entrance", "lobby"), ("resident_room_a", "activity_room"))),
    ("Raw Open-RMF Clinic", (("L1_v401", "L1_v420"), ("L1_v395", "L1_v420"))),
    ("Clinic + synthetic overlay", (("L1_v401", "L1_v420"), ("L1_v395", "L1_v420"))),
])
def test_stable_result_maps_keep_canvas_limits_and_label_anchors_across_selections(map_name, pairs):
    graph = app.load_selected_map(map_name)
    size, _ = app.plot_layout(graph, "result")
    observed, anchors = [], []
    for start, destination in pairs:
        results = app.plan_routes(graph, start, destination, "balanced")
        figure, axes = draw_routes(graph, results["Geometric shortest"]["route"], None,
            wheelchair_route=results["Wheelchair-optimal"]["route"], compact=True, fixed_size=size)
        try:
            figure.canvas.draw()
            observed.append((tuple(figure.get_size_inches()), axes.get_xlim(), axes.get_ylim(),
                             axes.get_aspect(), axes.get_position().bounds))
            anchors.append({tuple(t.xy): tuple(t.get_position()) for t in axes.texts})
        finally:
            plt.close(figure)
    assert observed[0] == observed[1]
    assert observed[0][3] == 1.0
    for node in anchors[0].keys() & anchors[1].keys():
        assert anchors[0][node] == anchors[1][node]


def test_stable_compact_labels_avoid_dense_coordinates_without_moving_nodes():
    graph = nx.Graph(name="crowded plotting fixture")
    attributes = dict(wheelchair_accessible=True, stairs=False, slope=0, surface="smooth",
                      door_width="not_applicable", automatic_door="not_applicable")
    for node, pos in (("a", (0, 0)), ("b", (0.01, 0.01)), ("c", (1, 1))):
        graph.add_node(node, pos=pos, label=node)
    graph.add_edge("a", "b", distance=1, **attributes)
    graph.add_edge("b", "c", distance=1, **attributes)
    before = deepcopy(nx.node_link_data(graph, edges="edges"))
    route = app.plan_routes(graph, "a", "c", "balanced")["Wheelchair-optimal"]["route"]
    figure, axes = draw_routes(graph, route, None, wheelchair_route=route, compact=True, fixed_size=(9, 5))
    try:
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        boxes = [t.get_window_extent(renderer) for t in axes.texts]
        assert all(not a.overlaps(b) for a, b in combinations(boxes, 2))
        assert nx.node_link_data(graph, edges="edges") == before
    finally:
        plt.close(figure)


def test_render_plot_preserves_full_canvas_pixels(monkeypatch):
    import streamlit as st
    images = []
    monkeypatch.setattr(st, "image", lambda data, **kwargs: images.append((data.getvalue(), kwargs)))
    figure, axes = plt.subplots(figsize=(9, 5))
    axes.text(0, 0, "short route")
    try:
        app.render_plot(figure, "stretch")
        assert len(images) == 1
        assert Image.open(BytesIO(images[0][0])).size == (1350, 750)
        assert images[0][1]["width"] == "stretch"
    finally:
        plt.close(figure)


@pytest.fixture
def playback_outcome():
    graph = app.load_selected_map("Synthetic assisted-care")
    episode = BlockageEpisode("playback", ("main_junction", "nurse_station"), 100, 10, True, 240, 0.5, 20, 60)
    return graph, simulate_episode(graph, episode, "B")


def test_playback_states_preserve_event_order_and_hide_future_information(playback_outcome):
    graph, outcome = playback_outcome
    frames = app.recovery_playback_states(outcome)
    assert [f["event"]["kind"] for f in frames] == [e.kind for e in outcome.events]
    assert [f["time"] for f in frames] == [e.time for e in outcome.events]
    assert frames == app.recovery_playback_states(outcome)
    request = next(f for f in frames if f["event"]["kind"] == "assistance_request")
    assert request["assistance_requests"] == 1 and request["status"] == "ASSISTANCE_REQUESTED"
    assert request["resident_delay"] is None and request["unresolved"] is None
    assert request["arrival_time"] is None and request["distance_traveled"] == 0
    assert all(e["time"] <= request["time"] and "scheduled_time" not in e for e in request["timeline"])
    assert not any(e["kind"] in ("intervention_success", "arrival") for e in request["timeline"])
    assert frames[-1]["status"] == "ARRIVED" and frames[-1]["unresolved"] is False
    assert frames[-1]["resident_delay"] == outcome.resident_delay
    assert frames[-1]["assistance_requests"] == outcome.assistance_requests
    assert app.playback_position(graph, frames[-1]) == graph.nodes["nurse_station"]["pos"]
    assert all("episode" not in frame and "true_category" not in frame for frame in frames)


def test_playback_reroute_geometry_is_visible_only_after_commitment(playback_outcome):
    graph, previous = playback_outcome
    outcome = simulate_episode(graph, previous.episode, "C")
    frames = app.recovery_playback_states(outcome)
    assert frames[0]["route_nodes"] == tuple(outcome.route.nodes)
    reroute = next(f for f in frames if f["event"]["kind"] == "reroute_started")
    assert reroute["route_nodes"] == tuple(outcome.selected_route.nodes)
    assert reroute["status"] == "REROUTING" and reroute["progress"] == 0
    assert app.playback_position(graph, reroute) == graph.nodes["main_junction"]["pos"]


def test_playback_models_graph_progress_schematically_when_deadline_interrupts_travel(playback_outcome):
    graph, previous = playback_outcome
    episode = replace(previous.episode, natural_duration=10, deadline=13)
    outcome = simulate_episode(graph, episode, "B")
    final = app.recovery_playback_states(outcome)[-1]
    assert final["status"] == "UNRESOLVED" and final["unresolved"] is True
    assert final["distance_traveled"] == 1.5 and final["progress"] == 0.5
    assert final["resident_delay"] == 7
    x1, y1 = graph.nodes["main_junction"]["pos"]
    x2, y2 = graph.nodes["nurse_station"]["pos"]
    assert app.playback_position(graph, final) == ((x1+x2)/2, (y1+y2)/2)
    assert final["schematic"] is True


def test_playback_observation_record_does_not_invent_reroute_geometry(playback_outcome):
    from wheelchair_navigation.recovery_experiment import simulate_observation_recovery
    graph, previous = playback_outcome
    observation = dict(episode_id="playback", observed_label="Short-like", available=True,
                       observed_at_s=0, source="synthetic")
    record = simulate_observation_recovery(dict(graph=graph, profile=PROTOTYPE_PROFILES["balanced"]),
        previous.episode, "OBSERVATION_RULE", public_observation=observation)
    frames = app.recovery_playback_states(record, original_route=previous.route, speed=0.5)
    reroute = next(f for f in frames if f["status"] == "REROUTING")
    assert reroute["route_nodes"] is None and reroute["progress"] is None
    assert app.playback_position(graph, reroute) is None
    assert app.playback_position(graph, frames[-1]) == graph.nodes["nurse_station"]["pos"]
    assert frames[0]["arrival_time"] is None and frames[0]["resident_delay"] is None


def test_playback_preserves_same_tick_request_then_success(playback_outcome):
    graph, previous = playback_outcome
    outcome = simulate_episode(graph, replace(previous.episode, intervention_delay=0), "B")
    frames = app.recovery_playback_states(outcome)
    index = next(i for i,f in enumerate(frames) if f["event"]["kind"] == "assistance_request")
    assert frames[index]["time"] == frames[index+1]["time"] == 20
    assert frames[index]["status"] == "ASSISTANCE_REQUESTED"
    assert frames[index+1]["status"] == "CLEARED"
    assert not any(e["kind"] == "intervention_success" for e in frames[index]["timeline"])


def test_playback_rejects_incomplete_or_out_of_order_timelines(playback_outcome):
    _, outcome = playback_outcome
    with pytest.raises(ValueError, match="completed"):
        app.recovery_playback_states(replace(outcome, events=outcome.events[:-1]))
    events = (replace(outcome.events[0], time=5), *outcome.events[1:])
    with pytest.raises(ValueError, match="order"):
        app.recovery_playback_states(replace(outcome, events=events))


@pytest.mark.parametrize("index,action,expected", [
    (0,"previous",0),(0,"next",1),(3,"next",3),(3,"reset",0),(2,"previous",1),
])
def test_playback_navigation_clamps_and_resets(index, action, expected):
    assert app.move_playback(index, action, 4) == expected


def test_playback_ui_steps_and_resets_without_duplicate_execution(monkeypatch):
    from wheelchair_navigation import recovery_experiment
    original = recovery_experiment.simulate_observation_recovery
    calls = []
    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(recovery_experiment, "simulate_observation_recovery", spy)
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.radio(key="demo_page").set_value("Recovery Demo").run()
    at.radio(key="recovery_view").set_value("Single episode").run()
    at.button(key="load_recovery_playback").click().run()
    assert not at.exception and len(calls) == 1
    assert at.slider(key="recovery_event_index").value == 0
    assert next(m for m in at.metric if m.label == "Resident delay").value == "Pending"
    at.button(key="next_recovery_event").click().run()
    assert at.slider(key="recovery_event_index").value == 1
    at.button(key="reset_recovery_playback").click().run()
    assert at.slider(key="recovery_event_index").value == 0
    at.slider(key="recovery_event_index").set_value(at.slider(key="recovery_event_index").max).run()
    assert not at.exception and len(calls) == 1
    assert any("Short-like" in item.value for item in at.caption)
    assert any("synthetic" in item.value.lower() for item in at.caption)
    assert not any("true_category" in item.value or "natural_duration" in item.value for item in at.text)


@pytest.mark.parametrize("name", app.RECOVERY_DEMOS)
def test_playback_demonstrations_are_completed_deterministic_public_projections(name):
    result = app.load_recovery_demo(name)
    assert result["frames"][-1]["status"] == ("UNRESOLVED" if name == "Short deadline" else "ARRIVED")
    assert "episode" not in result and "outcome" not in result
    assert result["policy"] not in ("OBSERVATION_BAYES_D", "TRUE_CATEGORY_ORACLE")
    assert result["frames"][0]["resident_delay"] is None


def test_playback_map_viewport_does_not_move_between_event_frames(playback_outcome):
    graph, outcome = playback_outcome
    frames = app.recovery_playback_states(outcome)
    views = []
    for frame in (frames[0], frames[-1]):
        figure, axes = app.draw_recovery_playback_map(graph, frame)
        try:
            figure.canvas.draw()
            views.append((tuple(figure.get_size_inches()), axes.get_xlim(), axes.get_ylim(), axes.get_position().bounds))
        finally:
            plt.close(figure)
    assert views[0] == views[1]


def test_committed_route_provenance_is_opt_in_immutable_and_from_actual_executor(playback_outcome, monkeypatch):
    from wheelchair_navigation import recovery_experiment as experiment
    graph, previous = playback_outcome
    observation = dict(episode_id="playback", observed_label="Short-like", available=True,
                       observed_at_s=0, source="synthetic")
    real_executor, calls = experiment.simulate_episode, []
    def spy(*args, **kwargs):
        result = real_executor(*args, **kwargs)
        calls.append(result)
        return result
    monkeypatch.setattr(experiment, "simulate_episode", spy)
    case = dict(graph=graph, profile=PROTOTYPE_PROFILES["balanced"])
    default = experiment.simulate_observation_recovery(case, previous.episode, "OBSERVATION_RULE",
                                                       public_observation=observation)
    enriched = experiment.simulate_observation_recovery(case, previous.episode, "OBSERVATION_RULE",
        public_observation=observation, include_route_provenance=True)
    assert len(calls) == 2
    assert "route_provenance" not in default
    assert {key: enriched[key] for key in default} == default
    provenance = enriched["route_provenance"]
    assert provenance["original_nodes"] == tuple(calls[-1].route.nodes)
    assert provenance["committed_nodes"] == tuple(calls[-1].selected_route.nodes)
    assert provenance["committed_distance"] == calls[-1].selected_route.distance
    index = next(i for i,e in enumerate(calls[-1].events) if e.kind == "reroute_started")
    assert provenance["commit_event_index"] == index and provenance["commit_time"] == 20
    assert provenance["blocked_edge"] == ("main_junction", "nurse_station")
    with pytest.raises(TypeError):
        provenance["committed_nodes"] = ("invented",)
    assert isinstance(provenance["committed_nodes"], tuple)
    assert not {"natural_duration", "intervention_delay", "intervention_succeeds", "true_category"} & provenance.keys()
    assert '"route_provenance"' in experiment._json(enriched)


def test_committed_route_is_hidden_until_exact_commit_event_including_same_time_decision(playback_outcome):
    from wheelchair_navigation.recovery_experiment import simulate_observation_recovery
    graph, previous = playback_outcome
    observation = dict(episode_id="playback", observed_label="Short-like", available=True,
                       observed_at_s=0, source="synthetic")
    outcome = simulate_observation_recovery(dict(graph=graph, profile=PROTOTYPE_PROFILES["balanced"]),
        previous.episode, "OBSERVATION_RULE", public_observation=observation, include_route_provenance=True)
    frames = app.recovery_playback_states(outcome, original_route=previous.route, speed=0.5)
    index = next(i for i,f in enumerate(frames) if f["event"]["kind"] == "reroute_started")
    assert frames[index-1]["time"] == frames[index]["time"] == 20
    assert frames[index-1]["event"]["kind"] == "d_decision"
    assert all(f["committed_route_nodes"] is None for f in frames[:index])
    assert frames[index]["committed_route_nodes"] == outcome["route_provenance"]["committed_nodes"]
    assert frames[index]["route_nodes"] == outcome["route_provenance"]["committed_nodes"]
    assert frames[index]["original_route_nodes"] == tuple(previous.route.nodes)
    assert frames[index]["blocked_edge"] == tuple(previous.route.nodes[:2])
    assert frames[index]["blockage_status"] == "last_observed"
    plan = next(i for i,f in enumerate(frames) if f["event"]["kind"] == "d_schedule")
    assert all(f["selected_schedule"] is None for f in frames[:plan])
    assert frames[plan]["selected_schedule"] == dict(t_help=None, t_reroute=20)
    assert not any(e["kind"] == "arrival" for e in frames[index]["timeline"])


def test_route_provenance_does_not_invent_commitment_when_clearance_wins(playback_outcome):
    from wheelchair_navigation.recovery_experiment import simulate_observation_recovery
    graph, previous = playback_outcome
    observation = dict(episode_id="playback", observed_label="Short-like", available=True,
                       observed_at_s=0, source="synthetic")
    outcome = simulate_observation_recovery(dict(graph=graph, profile=PROTOTYPE_PROFILES["balanced"]),
        replace(previous.episode, natural_duration=20), "OBSERVATION_RULE",
        public_observation=observation, include_route_provenance=True)
    assert outcome["route_provenance"]["committed_nodes"] is None
    assert outcome["route_provenance"]["commit_event_index"] is None
    frames = app.recovery_playback_states(outcome, original_route=previous.route, speed=0.5)
    assert all(f["committed_route_nodes"] is None for f in frames)
    cleared = next(f for f in frames if f["event"]["kind"] == "natural_clearance")
    assert cleared["blockage_status"] == "cleared"
    assert cleared["route_nodes"] == tuple(previous.route.nodes)


def test_remaining_route_uses_recorded_path_and_model_distance_only(playback_outcome):
    graph, previous = playback_outcome
    outcome = simulate_episode(graph, replace(previous.episode, natural_duration=10, deadline=13), "B")
    frame = app.recovery_playback_states(outcome)[-1]
    remaining = app.playback_remaining_path(graph, frame)
    assert remaining == (app.playback_position(graph, frame), graph.nodes["nurse_station"]["pos"])
    assert len(remaining) == 2 and remaining[0] != graph.nodes["main_junction"]["pos"]


@pytest.mark.parametrize("kind,detail,title,phrase", [
    ("waiting", None, "Waiting", "waiting for clearance"),
    ("assistance_request", None, "Assistance requested", "request was issued"),
    ("reroute_started", None, "Reroute committed", "committed to an admissible alternative"),
    ("natural_clearance", None, "Passage cleared", "travel can resume"),
    ("intervention_success", None, "Assistance succeeded", "Successful assistance was recorded"),
    ("arrival", None, "Destination reached", "within the simulation deadline"),
    ("deadline", None, "Episode unresolved", "without reaching the destination"),
    ("d_decision", "reroute", "Recovery decision", "not yet a committed route"),
    ("d_decision", "wait", "Waiting", "waiting for clearance"),
    ("d_decision", "request_assistance", "Recovery decision", "counted when it is issued"),
    ("intervention_failure", None, "Assistance did not clear the passage", "prior request remains counted"),
    ("model_mismatch_fallback", "zero_probability_observation; action=wait", "Model fallback", "recorded fallback"),
])
def test_recovery_event_explanations_use_current_record_only(kind, detail, title, phrase):
    frame = dict(event=dict(kind=kind, detail=detail, time=20, state="BLOCKED"), selected_schedule=None)
    explanation = app.playback_event_explanation(frame)
    assert explanation["title"] == title
    assert phrase in explanation["text"]
    assert "natural_duration" not in explanation["text"] and "true_category" not in explanation["text"]


def test_recorded_schedule_explanation_is_distinct_from_a_committed_action():
    frame = dict(event=dict(kind="d_schedule", detail="t_help=inf; t_reroute=20", time=0),
                 selected_schedule=dict(t_help=None, t_reroute=20))
    explanation = app.playback_event_explanation(frame)
    assert explanation["title"] == "Recovery schedule recorded"
    assert "20 s" in explanation["text"] and "if the blockage persists" in explanation["text"]
    assert "committed" not in explanation["text"]


def test_playback_geometry_overlays_have_stable_viewport_and_no_premature_reroute(playback_outcome):
    graph, previous = playback_outcome
    frames = app.recovery_playback_states(simulate_episode(graph, previous.episode, "C"))
    views, annotations = [], []
    for frame in (frames[0], next(f for f in frames if f["event"]["kind"] == "reroute_started"), frames[-1]):
        figure, axes = app.draw_recovery_playback_map(graph, frame)
        try:
            figure.canvas.draw()
            views.append((tuple(figure.get_size_inches()), axes.get_xlim(), axes.get_ylim(), axes.get_position().bounds))
            annotations.append([(t.get_text(),tuple(t.xy),tuple(t.get_position())) for t in axes.texts])
            handles, labels = axes.get_legend_handles_labels()
            assert "Original selected route" in labels
            assert ("Committed reroute" in labels) == (frame["committed_route_nodes"] is not None)
            for label, nodes in (("Original selected route", frame["original_route_nodes"]),
                                 ("Committed reroute", frame["committed_route_nodes"])):
                if nodes is not None:
                    collection = next(c for c in axes.collections if c.get_label() == label)
                    assert [tuple(map(tuple, segment)) for segment in collection.get_segments()] == [
                        (graph.nodes[a]["pos"], graph.nodes[b]["pos"]) for a, b in zip(nodes, nodes[1:])]
            remaining_lines = [line for line in axes.lines if line.get_label() == "Remaining recorded path"]
            remaining = app.playback_remaining_path(graph, frame)
            if frame["motion_start"] is not None and len(remaining) > 1:
                assert len(remaining_lines) == 1
                assert tuple(map(tuple, remaining_lines[0].get_xydata())) == remaining
            else:
                assert not remaining_lines
            blocked = next(c for c in axes.collections if c.get_label().startswith("Blockage location"))
            a,b = (graph.nodes[n]["pos"] for n in frame["blocked_edge"])
            assert tuple(blocked.get_offsets()[0]) == ((a[0]+b[0])/2,(a[1]+b[1])/2)
        finally:
            plt.close(figure)
    assert views[0] == views[1] == views[2]
    assert annotations[0] == annotations[1] == annotations[2]


@pytest.mark.parametrize("field,value", [
    ("episode_id", "different-episode"),
    ("original_nodes", ("different-origin", "nurse_station")),
    ("commit_event_index", 0),
    ("commit_time", 0),
])
def test_route_provenance_rejects_mismatched_episode_or_commitment(playback_outcome, field, value):
    from wheelchair_navigation.recovery_experiment import simulate_observation_recovery
    graph, previous = playback_outcome
    observation = dict(episode_id="playback", observed_label="Short-like", available=True,
                       observed_at_s=0, source="synthetic")
    record = simulate_observation_recovery(dict(graph=graph, profile=PROTOTYPE_PROFILES["balanced"]),
        previous.episode, "OBSERVATION_RULE", public_observation=observation, include_route_provenance=True)
    record["route_provenance"] = dict(record["route_provenance"], **{field: value})
    with pytest.raises(ValueError, match="provenance does not match"):
        app.recovery_playback_states(record, original_route=previous.route, speed=0.5)


def test_playback_explanation_ui_backward_and_slider_keep_single_execution(monkeypatch):
    from wheelchair_navigation import recovery_experiment
    original, calls = recovery_experiment.simulate_observation_recovery, []
    def spy(*args, **kwargs):
        calls.append(1)
        assert kwargs["include_route_provenance"] is True
        return original(*args, **kwargs)
    monkeypatch.setattr(recovery_experiment, "simulate_observation_recovery", spy)
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.radio(key="demo_page").set_value("Recovery Demo").run()
    at.radio(key="recovery_view").set_value("Single episode").run()
    at.button(key="load_recovery_playback").click().run()
    assert not at.exception and len(calls) == 1
    assert any("Blockage recorded" == h.value for h in at.subheader)
    maximum = at.slider(key="recovery_event_index").max
    at.slider(key="recovery_event_index").set_value(maximum-1).run()
    assert any("Reroute committed" == h.value for h in at.subheader)
    at.button(key="previous_recovery_event").click().run()
    assert at.slider(key="recovery_event_index").value == maximum-2
    assert any("Recovery decision" == h.value for h in at.subheader)
    at.button(key="reset_recovery_playback").click().run()
    assert at.slider(key="recovery_event_index").value == 0
    assert not at.exception and len(calls) == 1
    assert any("manual scenario input" in c.value for c in at.caption)


@pytest.mark.parametrize("scenario,arrivals", [
    ("A · Short-like input", (38, 18)),
    ("B · Long-like input", (38, 38)),
    ("C · Short-like input", (38, 58)),
])
def test_paired_recovery_uses_one_episode_and_public_observation(scenario, arrivals, monkeypatch):
    from wheelchair_navigation import recovery_experiment
    real, calls = recovery_experiment.simulate_observation_recovery, []
    def spy(case, episode, policy, **kwargs):
        result = real(case, episode, policy, **kwargs)
        calls.append((case, episode, kwargs["public_observation"], result))
        return result
    monkeypatch.setattr(recovery_experiment, "simulate_observation_recovery", spy)
    replay = app.load_paired_recovery_demo(scenario)
    assert len(calls) == 2
    assert calls[0][0] is calls[1][0] and calls[0][1] is calls[1][1]
    assert calls[0][2] is calls[1][2]
    assert tuple(panel["policy"] for panel in replay["panels"]) == ("C20_REFERENCE", "OBSERVATION_RULE")
    assert tuple(panel["frames"][-1]["arrival_time"] for panel in replay["panels"]) == arrivals
    assert replay["deadline"] == 240
    assert not {"episode", "natural_duration", "true_category", "intervention_delay"} & replay.keys()


def test_paired_playback_interpolates_only_public_committed_geometry():
    replay = app.load_paired_recovery_demo("C · Short-like input")
    left, right = (p["frames"] for p in replay["panels"])
    before = app.playback_frame_at(right, 19.5)
    assert before["committed_route_nodes"] is None and before["motion_start"] is None
    assert before["arrival_time"] is None and before["resident_delay"] is None
    committed = app.playback_frame_at(right, 20)
    assert committed["event"]["kind"] == "reroute_started"
    assert committed["distance_traveled"] == 0
    assert [e["kind"] for e in committed["timeline"] if e["time"] == 20] == ["d_decision", "reroute_started"]
    moving = app.playback_frame_at(right, 25)
    assert moving["time"] == 25 and moving["distance_traveled"] == 2.5
    assert app.playback_frame_at(left, 40) == left[-1]
    assert app.playback_frame_at(right, 40)["arrival_time"] is None
    assert app.playback_frame_at(right, 58)["arrival_time"] == 58
    assert all(e["time"] <= 25 for e in moving["timeline"])
    assert right[0]["time"] == 0 and right[0]["committed_route_nodes"] is None
    assert all(frame["unresolved"] is None for frame in right[:-1])


def test_paired_playback_missing_geometry_stays_unknown(playback_outcome):
    from wheelchair_navigation.recovery_experiment import simulate_observation_recovery
    graph, previous = playback_outcome
    record = simulate_observation_recovery(dict(graph=graph, profile=PROTOTYPE_PROFILES["balanced"]),
        previous.episode, "OBSERVATION_RULE", public_observation=dict(episode_id="playback",
        observed_label="Short-like", available=True, observed_at_s=0, source="synthetic"))
    frames = app.recovery_playback_states(record, original_route=previous.route, speed=0.5)
    moving = app.playback_frame_at(frames, 25)
    assert moving["route_nodes"] is None and moving["distance_traveled"] is None
    assert app.playback_position(graph, moving) is None


def test_paired_playback_freezes_censored_deadline_state(playback_outcome):
    graph, previous = playback_outcome
    outcome = simulate_episode(graph, replace(previous.episode, natural_duration=10, deadline=13), "B")
    frames = app.recovery_playback_states(outcome)
    before = app.playback_frame_at(frames, 12.5)
    assert before["unresolved"] is None and before["resident_delay"] is None
    final = app.playback_frame_at(frames, 20)
    assert final["time"] == 13 and final["unresolved"] is True
    assert final["resident_delay"] == 7 and final["distance_traveled"] == 1.5


@pytest.mark.parametrize("speed,expected", [(0.5, 1), (1, 2), (2, 4), (4, 8)])
def test_recovery_animation_clock_speed_changes_only_elapsed_presentation(speed, expected):
    clock = dict(time=0.0, playing=False, speed=speed, wall_time=100.0)
    playing = app.update_recovery_clock(clock, 100, end_time=58, action="play")
    updated = app.update_recovery_clock(playing, 102, end_time=58)
    assert updated["time"] == expected and updated["playing"]
    assert clock["time"] == 0 and not clock["playing"]


def test_recovery_animation_clock_pause_reset_seek_speed_change_and_completion():
    clock = dict(time=0.0, playing=True, speed=1.0, wall_time=100.0)
    clock = app.update_recovery_clock(clock, 102, end_time=58, action="speed", speed=4)
    assert clock["time"] == 2
    clock = app.update_recovery_clock(clock, 103, end_time=58, action="pause")
    assert clock["time"] == 6 and not clock["playing"]
    assert app.update_recovery_clock(clock, 120, end_time=58)["time"] == 6
    clock = app.update_recovery_clock(clock, 120, end_time=58, action="seek", position=30)
    assert clock["time"] == 30 and not clock["playing"]
    clock = app.update_recovery_clock(clock, 120, end_time=58, action="play")
    clock = app.update_recovery_clock(clock, 130, end_time=58)
    assert clock["time"] == 58 and not clock["playing"]
    clock = app.update_recovery_clock(clock, 131, end_time=58, action="reset")
    assert clock["time"] == 0 and not clock["playing"]


def test_paired_animation_ui_controls_share_time_without_reexecution(monkeypatch):
    from wheelchair_navigation import recovery, recovery_experiment
    from time import monotonic
    now = [monotonic()]
    monkeypatch.setattr(app, "monotonic", lambda: now[0])
    real, calls = recovery_experiment.simulate_observation_recovery, []
    def spy(*args, **kwargs):
        calls.append(args[2])
        return real(*args, **kwargs)
    monkeypatch.setattr(recovery_experiment, "simulate_observation_recovery", spy)
    real_search, searches = recovery.shortest_accessible_path, []
    def spy_search(*args, **kwargs):
        searches.append(1)
        return real_search(*args, **kwargs)
    monkeypatch.setattr(recovery, "shortest_accessible_path", spy_search)
    monkeypatch.setattr(recovery_experiment, "shortest_accessible_path", spy_search)
    at = AppTest.from_string("from wheelchair_navigation.streamlit_app import main\nmain()", default_timeout=30).run()
    at.radio(key="demo_page").set_value("Recovery Demo").run()
    at.selectbox(key="paired_recovery_demo").set_value("C · Short-like input").run()
    at.button(key="load_paired_recovery").click().run()
    assert not at.exception
    assert calls == ["C20_REFERENCE", "OBSERVATION_RULE"]
    assert {"Fixed Recovery", "CARE"} <= {heading.value for heading in at.subheader}
    initial_searches = len(searches)
    original_frames = deepcopy(tuple(panel["frames"] for panel in at.session_state["paired_recovery_playback"]["panels"]))
    assert at.slider(key="paired_recovery_time").max == 240
    assert not any("Final paired outcomes" in s.value for s in at.subheader)
    assert not any("Terminal event:" in m.value for m in at.markdown)
    at.button(key="play_paired_recovery").click().run()
    now[0] += 2
    at.run()
    assert at.slider(key="paired_recovery_time").value == 2
    at.button(key="pause_paired_recovery").click().run()
    now[0] += 10
    at.run()
    assert at.slider(key="paired_recovery_time").value == 2
    at.selectbox(key="paired_recovery_speed").set_value(4.0).run()
    at.button(key="play_paired_recovery").click().run()
    now[0] += 2
    at.run()
    assert at.slider(key="paired_recovery_time").value == 10
    at.slider(key="paired_recovery_time").set_value(40.0).run()
    replay = at.session_state["paired_recovery_playback"]
    assert not at.session_state["paired_recovery_clock"]["playing"]
    assert replay["panels"][0]["frames"][-1]["arrival_time"] == 38
    assert not any("Final paired outcomes" in s.value for s in at.subheader)
    assert sum("Terminal event:" in m.value for m in at.markdown) == 1
    at.slider(key="paired_recovery_time").set_value(58.0).run()
    assert any("Final paired outcomes" == s.value for s in at.subheader)
    assert sum("Terminal event:" in m.value for m in at.markdown) == 2
    at.button(key="previous_paired_recovery").click().run()
    assert at.slider(key="paired_recovery_time").value == 38
    assert sum("Terminal event:" in m.value for m in at.markdown) == 1
    at.button(key="next_paired_recovery").click().run()
    assert at.slider(key="paired_recovery_time").value == 58
    at.button(key="reset_paired_recovery").click().run()
    assert at.slider(key="paired_recovery_time").value == 0
    assert not any("Final paired outcomes" in s.value for s in at.subheader)
    assert not at.exception and calls == ["C20_REFERENCE", "OBSERVATION_RULE"]
    assert len(searches) == initial_searches
    assert tuple(panel["frames"] for panel in at.session_state["paired_recovery_playback"]["panels"]) == original_frames
    at.button(key="play_paired_recovery").click().run()
    at.radio(key="demo_page").set_value("Research Results").run()
    now[0] += 60
    at.radio(key="demo_page").set_value("Recovery Demo").run()
    assert at.slider(key="paired_recovery_time").value == 0
    at.radio(key="recovery_view").set_value("Single episode").run()
    at.radio(key="recovery_view").set_value("Synchronized comparison").run()
    assert at.selectbox(key="paired_recovery_demo").value == "C · Short-like input"
    assert at.selectbox(key="paired_recovery_speed").value == 4.0
    assert not at.exception and calls == ["C20_REFERENCE", "OBSERVATION_RULE"]


def test_navigation_keeps_unsubmitted_inputs_and_submitted_result_across_pages():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.button[0].click().run()
    at.selectbox(key="destination").set_value("entrance").run()
    at.radio(key="demo_page").set_value("Recovery Demo").run()
    assert not any(button.label == "Plan Route" for button in at.button)
    at.radio(key="demo_page").set_value("Navigation").run()

    assert not at.exception
    assert at.selectbox(key="destination").value == "entrance"
    assert at.session_state["route_snapshot"]["destination"] == "activity_room"
    assert next(metric.value for metric in at.metric if metric.label == "Distance") == "17.00 m"


def test_research_scopes_pareto_and_reweights_saved_outcomes():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.radio(key="demo_page").set_value("Research Results").run()
    at.radio(key="research_accuracy").set_value(90).run()
    outcomes = at.dataframe[0].value.set_index("Strategy")
    assert len(outcomes) == 8
    assert outcomes.loc["CARE", "Delay (s)"] == pytest.approx(35.74, abs=0.005)
    at.radio(key="research_view").set_value("Pareto & weights").run()
    frontier = at.dataframe[0].value.set_index("Strategy")
    assert frontier.loc["Category Oracle", "Frontier"] == "Privileged reference"
    assert frontier.loc["CARE", "Frontier"] == "On frontier"
    reference = at.dataframe[1].value.set_index("Strategy")
    assert reference.loc["CARE", "Weighted score"] == pytest.approx(41.53, abs=0.005)

    at.slider(key="research_observation_weight").set_value(0).run()
    changed = at.dataframe[1].value.set_index("Strategy")
    assert changed.loc["CARE", "Weighted score"] == pytest.approx(40.53, abs=0.005)
    assert changed.loc["Fixed Recovery", "Weighted score"] == reference.loc["Fixed Recovery", "Weighted score"]
    assert isnan(changed.loc["Category Oracle", "Rank"])
    assert at.dataframe[0].value.set_index("Strategy").equals(frontier)
    at.selectbox(key="research_pareto_case").set_value("acceptable_reroute").run()
    assert at.dataframe[0].value.set_index("Strategy").loc["Always Reroute", "Frontier"] == "On frontier"
    at.radio(key="research_pareto_dims").set_value(3).run()
    assert at.dataframe[0].value.set_index("Strategy").loc["Always Reroute", "Frontier"] == "Dominated"
    assert not at.exception


def test_research_filters_environment_caregiver_and_perception_data():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.radio(key="demo_page").set_value("Research Results").run()
    at.radio(key="research_accuracy").set_value(90).run()
    at.radio(key="research_view").set_value("Environment").run()
    at.radio(key="research_environment_group").set_value("Detour scan").run()
    at.selectbox(key="research_detour_scan_case").set_value("scan_61").run()
    outcomes = at.dataframe[0].value.set_index("Strategy")
    assert outcomes.loc["CARE", "Unresolved (%)"] == pytest.approx(10.255, abs=0.001)
    at.radio(key="research_view").set_value("Caregiver response").run()
    at.selectbox(key="research_caregiver_success").set_value(0.7).run()
    at.selectbox(key="research_caregiver_scale").set_value(1.5).run()
    outcomes = at.dataframe[0].value.set_index("Strategy")
    assert outcomes.loc["CARE", "Requests / episode"] == pytest.approx(0.38333, abs=0.00001)
    assert outcomes.loc["CARE", "Delay (s)"] < outcomes.loc["Fixed Recovery", "Delay (s)"]
    at.radio(key="research_view").set_value("Perception").run()
    at.selectbox(key="research_perception_case").set_value("F").run()
    overlap = at.dataframe[1].value
    assert list(overlap["Strategy"]) == ["Fixed Recovery", "CARE", "Fixed Recovery", "CARE"]
    assert len(overlap) == 4 and not at.exception


def test_f3_evidence_keeps_the_stills_available_if_recording_is_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "PROJECT", tmp_path)
    archive = tmp_path / "f3_archive"
    monkeypatch.setattr(app, "F3_FREEZE", archive)
    stills = archive / "screenshots"
    stills.mkdir(parents=True)
    for name in ("01-waiting-hold.jpg", "02-rerouting-moving.jpg", "03-arrived.jpg"):
        Image.new("RGB", (4, 4), color="white").save(stills / name)
    monkeypatch.setenv("EC601_F3_VIDEO", str(tmp_path / "missing.mp4"))
    monkeypatch.delenv("EC601_F3_VIDEO_URL", raising=False)
    at = AppTest.from_string(
        "from wheelchair_navigation.streamlit_app import main\nmain()", default_timeout=30
    ).run()
    at.radio(key="demo_page").set_value("Recovery Demo").run()
    at.radio(key="recovery_view").set_value("F3 evidence").run()
    assert len(at.get("image")) == 3
    assert any("recording could not be located" in item.value for item in at.info)
    assert not at.exception


def test_f3_cloud_view_reads_stills_from_the_checkout(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "PROJECT", tmp_path)
    monkeypatch.setattr(app, "F3_FREEZE", tmp_path / "unavailable_local_archive")
    stills = tmp_path / "media" / "f3" / "screenshots"
    stills.mkdir(parents=True)
    for name in ("01-waiting-hold.jpg", "02-rerouting-moving.jpg", "03-arrived.jpg"):
        Image.new("RGB", (4, 4), color="white").save(stills / name)
    at = AppTest.from_string(
        "from wheelchair_navigation.streamlit_app import render_f3_evidence\nrender_f3_evidence()"
    ).run()
    assert len(at.get("image")) == 3
    assert not at.exception


def test_f3_cloud_video_url_works_without_a_local_recording(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "PROJECT", tmp_path)
    url = "https://example.com/ec601/f3-reroute.mp4"
    monkeypatch.setenv("EC601_F3_VIDEO", str(tmp_path / "missing.mp4"))
    monkeypatch.setenv("EC601_F3_VIDEO_URL", url)
    at = AppTest.from_string(
        "from wheelchair_navigation.streamlit_app import render_f3_evidence\nrender_f3_evidence()"
    ).run()
    assert not at.get("video")
    at.toggle(key="show_f3_video").set_value(True).run()
    assert at.get("video")[0].proto.url == url
    assert not at.exception


def test_f3_showcase_takes_priority_over_configured_video_sources(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "PROJECT", tmp_path)
    showcase = tmp_path / "media/f3/f3-showcase.mp4"
    showcase.parent.mkdir(parents=True)
    showcase.write_bytes(b"showcase test payload")
    legacy = tmp_path / "legacy.mp4"
    legacy.write_bytes(b"legacy test payload")
    monkeypatch.setenv("EC601_F3_VIDEO", str(legacy))
    monkeypatch.setenv("EC601_F3_VIDEO_URL", "https://example.com/legacy.mp4")
    at = AppTest.from_string(
        "from wheelchair_navigation.streamlit_app import render_f3_evidence\nrender_f3_evidence()"
    ).run()
    assert not at.get("video")
    at.toggle(key="show_f3_video").set_value(True).run()
    selected_url = at.get("video")[0].proto.url
    monkeypatch.delenv("EC601_F3_VIDEO")
    monkeypatch.delenv("EC601_F3_VIDEO_URL")
    at.run()
    assert not at.exception
    assert at.get("video")[0].proto.url == selected_url


def test_paired_interpolated_maps_keep_fixed_canvas_and_label_positions():
    replay = app.load_paired_recovery_demo("C · Short-like input")
    views, labels = [], []
    for time in (0, 19.5, 20, 25, 40, 58):
        for panel in replay["panels"]:
            frame = app.playback_frame_at(panel["frames"], time)
            figure, axes = app.draw_recovery_playback_map(replay["graph"], frame)
            try:
                views.append((tuple(figure.get_size_inches()), axes.get_xlim(), axes.get_ylim(), axes.get_position().bounds))
                labels.append([(t.get_text(), tuple(t.xy), tuple(t.get_position())) for t in axes.texts])
            finally:
                plt.close(figure)
    assert all(view == views[0] for view in views)
    assert all(annotations == labels[0] for annotations in labels)


@pytest.mark.parametrize("time", [-1, float("nan"), float("inf")])
def test_paired_playback_rejects_invalid_times(playback_outcome, time):
    with pytest.raises(ValueError, match="Playback time"):
        app.playback_frame_at(app.recovery_playback_states(playback_outcome[1]), time)
