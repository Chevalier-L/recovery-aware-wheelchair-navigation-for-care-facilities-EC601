"""UI-boundary tests using real graphs, planners and Streamlit widgets."""

from pathlib import Path
from copy import deepcopy
from itertools import combinations

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PathCollection
import networkx as nx
import pytest
from streamlit.testing.v1 import AppTest

from wheelchair_navigation import streamlit_app as app
from wheelchair_navigation.visualization import draw_routes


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
    # Form edits are sent only with submission; an unrelated rerun discards them.
    at.selectbox(key="start").set_value("entrance")
    at.selectbox(key="destination").set_value("entrance")
    at.button[0].click().run()
    assert not at.exception
    assert any("different" in error.value for error in at.error)
    assert not at.table


@pytest.mark.parametrize(
    ("map_name", "start", "destination", "expected_distance", "indeterminate"),
    [
        ("Synthetic assisted-care", "resident_room_a", "activity_room", 17, False),
        ("Raw Open-RMF Clinic", "L1_v393", "L1_v420", 53.92420413853376, True),
        ("Clinic + synthetic overlay", "L1_v401", "L1_v420", 43.99766826761262, False),
    ],
)
def test_submitted_ui_flows_and_map_switch_clears_results(
    map_name, start, destination, expected_distance, indeterminate
):
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value(map_name).run()
    assert not at.table
    at.selectbox(key="start").set_value(start)
    at.selectbox(key="destination").set_value(destination)
    at.button[0].click().run()
    assert not at.exception
    comparison = next(table.value for table in at.table if "Detour ratio" in table.value.columns)
    assert comparison.iloc[0]["Path status"] == "available"
    if indeterminate:
        assert comparison.iloc[1]["Wheelchair feasibility"] == "indeterminate"
        assert comparison.iloc[2]["Wheelchair feasibility"] == "indeterminate"
        assert comparison.iloc[0]["Distance"] == "53.92 m"
        assert comparison.iloc[0]["Generalized score"] == "—"
        assert any("indeterminate" in info.value.lower() for info in at.info)
    else:
        assert comparison.iloc[2]["Wheelchair feasibility"] == "feasible"
        assert comparison.iloc[2]["Distance"] == f"{expected_distance:.2f} m"
        assert any("Wheelchair-optimal" in message.value for message in at.success)
        assert at.metric[0].value == f"{expected_distance:.2f} m"
        assert len(at.table) >= 3  # Comparison, cost components and quality.
    if map_name == "Clinic + synthetic overlay":
        assert any("technical integration testing" in warning.value for warning in at.warning)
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
    assert not at.table
    other_graph = app.load_selected_map(other)
    assert at.selectbox(key="start").value in other_graph
    assert at.selectbox(key="destination").value in other_graph
    assert len(at.get("image")) == 1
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
    comparison = next(table.value for table in at.table if "Detour ratio" in table.value.columns)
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
    assert [tab.label for tab in at.tabs] == ["Geometric", "Accessible", "Wheelchair Optimal"]
    assert all(not tab.get("image") for tab in at.tabs)
    assert any("same path" in caption.value.lower() for caption in at.caption)
    waypoints = next(table.value for table in at.table if "Node ID" in table.value.columns)
    assert list(waypoints["Node ID"]) == ["entrance", "lobby"]
    assert any("provenance" in expander.label.lower() for expander in at.expander)


@pytest.mark.parametrize(
    ("node", "label", "expected"),
    [
        ("resident_room_a", "resident_room_a", "Resident Room A"),
        ("nurse_station", None, "Nurse Station"),
        ("L1_v401", "junction 401", "401"),
        ("L1_v401", None, "401"),
        ("L1_v398", "L1_left_nurse_center", "Left Nurse Center"),
        ("L1_v395", "L1_sub_waiting_area_2", "Sub Waiting Area 2"),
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
            assert {"401", "Left Nurse Center", "Sub Waiting Area 2"} <= labels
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
    assert "401" in at.selectbox(key="start").options
    assert "Left Nurse Center" in at.selectbox(key="start").options
    assert at.selectbox(key="start").value == "L1_v401"
    assert len(at.get("image")) == 1
    assert not at.metric


def test_raw_clinic_tabs_report_indeterminate_without_extra_route_plots():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value("Raw Open-RMF Clinic").run()
    at.button[0].click().run()
    assert not at.exception
    assert [tab.label for tab in at.tabs] == ["Geometric", "Accessible", "Wheelchair Optimal"]
    assert all(not tab.get("image") for tab in at.tabs)
    for tab in at.tabs[1:]:
        assert any("indeterminate" in info.value.lower() for info in tab.info)
        assert not tab.success
    assert len(at.get("image")) == 2


def test_overlay_comparison_draws_shared_geometric_accessible_path_once():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value("Clinic + synthetic overlay").run()
    at.button[0].click().run()
    assert not at.exception
    assert [tab.label for tab in at.tabs] == ["Geometric", "Accessible", "Wheelchair Optimal"]
    assert len(at.tabs[0].get("image")) == 1
    assert not at.tabs[1].get("image")
    assert not at.tabs[2].get("image")
    assert any("same path" in info.value.lower() and "Geometric" in info.value for info in at.tabs[1].info)
    assert any("primary" in info.value.lower() for info in at.tabs[2].info)
    waypoints = next(table.value for table in at.tabs[0].table if "Node ID" in table.value.columns)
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
    assert [tab.label for tab in at.tabs] == ["Geometric", "Accessible", "Wheelchair Optimal"]
    assert [len(tab.get("image")) for tab in at.tabs] == [1, 1, 0]
    assert len(calls) == 3
    assert calls[0][2].nodes == ["resident_room_a", "smooth_junction", "activity_room"]
    assert calls[1][0].nodes == ["resident_room_a", "stairs_landing", "activity_room"]
    assert calls[1][1:3] == (None, None)
    assert calls[2][1].nodes == ["resident_room_a", "rough_junction", "activity_room"]
    assert calls[2][2] is None
    assert "Wheelchair-optimal" in calls[0][3]
    assert "Geometric shortest" in calls[1][3]
    assert "Accessible shortest" in calls[2][3]


def test_confirmed_infeasible_tabs_do_not_render_empty_routes():
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="start").set_value("stairs_landing")
    at.selectbox(key="destination").set_value("dining_room")
    at.button[0].click().run()
    assert not at.exception
    assert len(at.tabs) == 3
    for tab in at.tabs[1:]:
        assert any("infeasible" in error.value.lower() for error in tab.error)
        assert not tab.get("image")
        assert not tab.success
    assert len(at.get("image")) == 2


@pytest.mark.parametrize(
    ("map_name", "orientation_size", "result_size", "orientation_width", "result_width", "plot_count"),
    [
        ("Synthetic assisted-care", (11, 7), (10, 6), "stretch", "stretch", 3),
        ("Raw Open-RMF Clinic", (7, 7.5), (6, 6.5), 700, 600, 2),
        ("Clinic + synthetic overlay", (7, 7.5), (6, 6.5), 700, 600, 3),
    ],
)
def test_ui_plot_sizes_reduce_only_clinic_orientation_primary_and_comparison(
    monkeypatch, map_name, orientation_size, result_size, orientation_width, result_width, plot_count
):
    import streamlit as st

    plots = []
    real_pyplot = st.pyplot

    def record_pyplot(figure, **kwargs):
        plots.append((tuple(figure.get_size_inches()), kwargs.get("width"),
                      [text.get_fontsize() for text in figure.axes[0].texts]))
        return real_pyplot(figure, **kwargs)

    monkeypatch.setattr(st, "pyplot", record_pyplot)
    at = AppTest.from_file(str(APP_FILE), default_timeout=30).run()
    at.selectbox(key="map").set_value(map_name).run()
    plots.clear()
    at.button[0].click().run()
    assert not at.exception
    assert len(plots) == plot_count
    assert plots[0][:2] == (orientation_size, orientation_width)
    assert all(plot[:2] == (result_size, result_width) for plot in plots[1:])
    assert all(fontsize == 9 for _, _, fonts in plots for fontsize in fonts)


@pytest.mark.parametrize(
    ("map_name", "plot_count", "centered"),
    [
        ("Synthetic assisted-care", 3, False),
        ("Raw Open-RMF Clinic", 2, True),
        ("Clinic + synthetic overlay", 3, True),
    ],
)
def test_only_clinic_plots_have_native_centered_layout(map_name, plot_count, centered):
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
    for parent in parents:
        if centered:
            assert parent.type == "flex_container"
            assert parent.proto.flex_container.direction == Block.FlexContainer.HORIZONTAL
            assert parent.proto.flex_container.justify == Block.FlexContainer.JUSTIFY_CENTER
            assert parent.proto.width_config.use_stretch
        else:
            assert parent.type in {"main", "tab"}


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
