"""Thin presentation layer over the existing loaders, planners and metrics."""

from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx

from wheelchair_navigation.map_graph import load_indoor_map
from wheelchair_navigation.routing import (
    PROTOTYPE_PROFILES,
    IndeterminateAccessibilityError,
    Route,
    find_accessible_route,
    find_shortest_route,
    find_wheelchair_optimal_route,
)
from wheelchair_navigation.visualization import draw_routes


DATA = Path(__file__).resolve().parents[2] / "data"
MAP_OPTIONS = (
    "Synthetic assisted-care",
    "Raw Open-RMF Clinic",
    "Clinic + synthetic overlay",
)
PLOT_LAYOUTS = {
    "synthetic": {
        "orientation": ((11, 7), "stretch"),
        "result": ((10, 6), "stretch"),
    },
    "clinic": {
        "orientation": ((7, 7.5), 700),
        "result": ((6, 6.5), 600),
    },
}


def plot_layout(graph: nx.Graph, view: str) -> tuple[tuple[float, float], str | int]:
    """Keep Clinic figures compact without stretching them back to page width."""
    map_type = "clinic" if graph.graph.get("dataset_type") == "external_simulation" else "synthetic"
    return PLOT_LAYOUTS[map_type][view]


def render_plot(figure: plt.Figure, width: str | int) -> None:
    """Center fixed-width Clinic plots; leave stretch-width plots unwrapped."""
    import streamlit as st

    if isinstance(width, int):
        with st.container(horizontal=True, horizontal_alignment="center"):
            st.pyplot(figure, width=width)
    else:
        st.pyplot(figure, width=width)


def load_selected_map(name: str) -> nx.Graph:
    """Load a fresh graph; the overlay never changes the raw Clinic file."""
    if name not in MAP_OPTIONS:
        raise ValueError(f"Unknown map: {name}")
    if name == "Synthetic assisted-care":
        return load_indoor_map(DATA / "assisted_care_map.json")
    overlay = (
        DATA / "open_rmf_clinic_l1_prototype_overlay.json"
        if name == "Clinic + synthetic overlay" else None
    )
    return load_indoor_map(DATA / "open_rmf_clinic_l1.json", overlay=overlay)


def node_display_name(graph: nx.Graph, node: str) -> str:
    """Humanize supplied labels, without assigning semantics to unnamed nodes."""
    label = graph.nodes[node].get("label") or node
    if node.startswith("L1_v") and (label == node or label.startswith("junction ")):
        return node.removeprefix("L1_v")
    return label.removeprefix("L1_").replace("_", " ").title()


def draw_orientation_map(graph: nx.Graph) -> tuple[plt.Figure, plt.Axes]:
    """Show locations only: neutral topology, no planning or accessibility view."""
    positions = nx.get_node_attributes(graph, "pos")
    clinic = graph.graph.get("dataset_type") == "external_simulation"
    size, _ = plot_layout(graph, "orientation")
    figure, axes = plt.subplots(figsize=size)
    nx.draw_networkx_edges(graph, positions, edge_color="#aaaaaa", width=1, ax=axes)
    nx.draw_networkx_nodes(
        graph, positions, node_color="#cccccc", edgecolors="#555555", node_size=60, ax=axes,
    )
    for node, (x, y) in positions.items():
        # Place these three synthetic labels below their markers to clear
        # neighboring names; this changes text offsets only, never geometry.
        offset = (0, -16 if node in {"lobby", "nurse_station", "elevator_lobby"} else 10)
        alignment = "center"
        if clinic:
            offset, alignment = (8, -10), "left"
            if graph.degree[node] == 1:
                neighbor = next(iter(graph[node]))
                nx_, ny = positions[neighbor]
                if abs(x - nx_) > abs(y - ny):
                    offset = (-8, 0) if x < nx_ else (8, 0)
                    alignment = "right" if x < nx_ else "left"
                else:
                    offset, alignment = (0, 10 if y > ny else -16), "center"
        axes.annotate(
            node_display_name(graph, node), xy=(x, y), xytext=offset,
            textcoords="offset points", ha=alignment, va="center", fontsize=9,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.85, "pad": 1},
        )
    axes.set_title("Orientation map — locations only")
    axes.set_aspect("equal")
    axes.margins(0.18)
    axes.axis("off")
    figure.tight_layout(pad=2)
    return figure, axes


def plan_routes(graph: nx.Graph, start: str, destination: str, profile: str) -> dict:
    """Preserve the backend distinction between indeterminate and infeasible."""
    if start not in graph or destination not in graph:
        raise ValueError("Unknown start or destination; select nodes from this map.")
    if start == destination:
        raise ValueError("Start and destination must be different.")
    config = PROTOTYPE_PROFILES[profile]
    results = {}
    for name, planner in (
        ("Geometric shortest", find_shortest_route),
        ("Accessible shortest", find_accessible_route),
        ("Wheelchair-optimal", find_wheelchair_optimal_route),
    ):
        try:
            route = planner(graph, start, destination, config)
        except IndeterminateAccessibilityError as error:
            results[name] = {"status": "indeterminate", "route": None, "reason": str(error)}
        except ValueError as error:
            results[name] = {"status": "infeasible", "route": None, "reason": str(error)}
        else:
            results[name] = {"status": "available", "route": route, "reason": ""}
    return results


def route_summary(name: str, result: dict, geometric_distance: float | None) -> dict:
    """Convert computed results without turning missing scores into zero."""
    route: Route | None = result["route"]
    return {
        "Route": name,
        "Status": result["status"],
        "Distance (m)": route.distance if route else None,
        "Generalized score": route.generalized_cost if route else None,
        "Detour ratio": route.distance / geometric_distance if route and geometric_distance else None,
        "Violating edges": route.violating_edge_count if route else None,
        "Violation reasons": route.violation_reason_count if route else None,
        "Wheelchair availability": route.availability_status if route else result["status"],
    }


def format_value(value: float | None, kind: str = "score") -> str:
    """Format display values only; never round the stored route measurements."""
    if value is None:
        return "—"
    if kind == "coverage":
        return f"{value * 100:.1f}%"
    precision = 3 if kind == "slope" else 2
    suffix = " m" if kind == "distance" else ""
    return f"{value:.{precision}f}{suffix}"


def route_feasibility(result: dict) -> str:
    """A geometric path can exist while being wheelchair-infeasible."""
    route = result["route"]
    if route is None:
        return result["status"]
    if route.accessibility_issues:
        return "infeasible"
    if route.availability_status == "indeterminate":
        return "indeterminate"
    return "feasible"


def route_views(results: dict) -> list[list[str]]:
    """Group identical waypoint sequences, preferring optimal for the first view."""
    groups: list[list[str]] = []
    for name in ("Wheelchair-optimal", "Accessible shortest", "Geometric shortest"):
        route = results[name]["route"]
        if route is None:
            continue
        for group in groups:
            if route.nodes == results[group[0]]["route"].nodes:
                group.append(name)
                break
        else:
            groups.append([name])
    return groups


def route_explanations(results: dict) -> list[str]:
    """Explain only measured route differences, not presumed user preferences."""
    messages = []
    geometric = results["Geometric shortest"]["route"]
    accessible = results["Accessible shortest"]["route"]
    optimal = results["Wheelchair-optimal"]["route"]
    if geometric:
        messages.extend(geometric.accessibility_issues)
        if geometric.accessibility_issues and accessible:
            messages.append(
                f"Geometric shortest has {geometric.violation_reason_count} hard-constraint "
                f"reason(s); accessible shortest has {accessible.violation_reason_count}."
            )
    if accessible and optimal:
        difference = optimal.distance - accessible.distance
        saving = accessible.generalized_cost - optimal.generalized_cost
        if difference > 0 and saving > 0:
            messages.append(
                f"Wheelchair-optimal is {format_value(difference, 'distance')} longer than accessible shortest "
                f"with a generalized score {format_value(saving)} lower under this prototype configuration."
            )
        elif optimal.nodes == accessible.nodes:
            messages.append("Accessible shortest and wheelchair-optimal use the same waypoint sequence.")
        if accessible.cost_breakdown and optimal.cost_breakdown:
            for component in ("slope_penalty", "surface_penalty", "door_penalty", "other_penalty"):
                reduction = getattr(accessible.cost_breakdown, component) - getattr(optimal.cost_breakdown, component)
                if reduction > 0:
                    messages.append(
                        f"The computed {component.replace('_', ' ')} is {format_value(reduction)} lower "
                        "on wheelchair-optimal than on accessible shortest."
                    )
    for group in route_views(results):
        name = group[0]
        route = results[name]["route"]
        if route and (route.unknown_attribute_count or route.availability_status == "indeterminate"):
            messages.append(
                f"{name}: {route.unknown_attribute_count} unknown edge attributes; "
                f"unknown wheelchair availability on {route.unknown_availability_edge_count} "
                f"edges and {route.unknown_availability_node_count} nodes."
            )
    return messages


def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="EC601 Route Comparison", layout="wide")
    st.title("Explainable Route Comparison")
    st.caption(
        "EC601 academic prototype — not a certified accessibility tool or validated for real "
        "facility deployment. Mobility profiles and routing parameters are prototype configurations."
    )
    st.header("A. Route Setup")
    map_name = st.selectbox("Map", MAP_OPTIONS, key="map")
    graph = load_selected_map(map_name)
    if map_name == "Synthetic assisted-care":
        st.info("Synthetic assisted-care topology and accessibility data; not facility measurements.")
    elif map_name == "Raw Open-RMF Clinic":
        st.warning(
            "External simulation topology and derived metric geometry only. Required wheelchair "
            "availability is unknown: unknown is neither accessible nor inaccessible."
        )
    else:
        st.warning(
            "External simulation topology + synthetic accessibility overlay: technical integration testing "
            "only. Every added value has synthetic_scenario provenance, not a facility measurement, "
            "real observation or accessibility certification. Unannotated areas remain unknown."
        )
    st.subheader("Orientation Map")
    st.caption(
        "Locations only, before planning. Neutral markers and lines do not show accessibility, "
        "a planned route or a recommendation. Use the dropdowns below to select endpoints."
    )
    orientation, _ = draw_orientation_map(graph)
    try:
        _, width = plot_layout(graph, "orientation")
        render_plot(orientation, width)
    finally:
        plt.close(orientation)
    defaults = (
        ("resident_room_a", "activity_room") if map_name == "Synthetic assisted-care"
        else ("L1_v401", "L1_v420")
    )
    nodes = list(graph.nodes)
    with st.form("route_setup"):
        start = st.selectbox(
            "Start", nodes, index=nodes.index(defaults[0]), key="start",
            format_func=lambda node: node_display_name(graph, node),
        )
        destination = st.selectbox(
            "Destination", nodes, index=nodes.index(defaults[1]), key="destination",
            format_func=lambda node: node_display_name(graph, node),
        )
        profile = st.selectbox(
            "Mobility profile — prototype configuration", list(PROTOTYPE_PROFILES), key="profile",
            format_func=lambda name: name.replace("_", " ").capitalize(),
        )
        submitted = st.form_submit_button("Plan Route")
    if not submitted:
        st.info("Choose inputs and submit Plan Route. No routes have been computed for this setup.")
        return
    try:
        results = plan_routes(graph, start, destination, profile)
    except ValueError as error:
        st.error(str(error))
        return
    geometric = results["Geometric shortest"]["route"]
    optimal = results["Wheelchair-optimal"]["route"]
    views = route_views(results)
    primary_name = views[0][0] if views else None
    primary = results[primary_name]["route"] if primary_name else None
    st.header("B. Primary Result / Schematic Map")
    if optimal:
        st.success("Recommended by the prototype: Wheelchair-optimal — feasible under the selected configuration.")
    elif any(result["status"] == "indeterminate" for result in results.values()):
        st.info(
            "Wheelchair routing is indeterminate: required availability evidence is unknown. "
            "This is not confirmed inaccessibility. The geometric path is a reference, not a wheelchair recommendation."
        )
    else:
        st.error("Wheelchair routing is infeasible under the selected constraints. Any geometric path is a reference only.")
    if geometric and geometric.accessibility_issues:
        st.warning("Geometric shortest is not wheelchair-feasible: it violates known hard constraints.")
    if primary:
        for column, label, value in zip(
            st.columns(4),
            ("Distance", "Generalized score", "Wheelchair feasibility", "Data coverage"),
            (format_value(primary.distance, "distance"), format_value(primary.generalized_cost),
             route_feasibility(results[primary_name]), format_value(primary.data_coverage_ratio, "coverage")),
        ):
            column.metric(label, value)
        if primary.unknown_attribute_count and primary.availability_status == "known":
            st.warning("Some route accessibility data is unknown. Feasibility follows the prototype policy, not verified accessibility.")
    st.caption(
        "Schematic, not a surveyed floor plan. Numbers match each view's waypoint list. "
        "Node colors show supplied availability (green true / red false / gray unknown), not certified accessibility."
    )

    def show_route(name: str) -> None:
        route = results[name]["route"]
        group = next(group for group in views if name in group)
        st.subheader(name)
        if len(group) > 1:
            st.caption("Same path: " + ", ".join(group) + ". Drawn once.")
        if geometric:
            figure, _ = draw_routes(
                graph, geometric,
                route if name == "Accessible shortest" else None,
                wheelchair_route=route if name == "Wheelchair-optimal" else None,
                profile=PROTOTYPE_PROFILES[profile], compact=True,
            )
            try:
                size, width = plot_layout(graph, "result")
                if graph.graph.get("dataset_type") == "external_simulation":
                    figure.set_size_inches(size)
                render_plot(figure, width)
            finally:
                plt.close(figure)
        with st.expander(f"Waypoints: {name}"):
            st.table([
                {"#": index, "Waypoint": node_display_name(graph, node), "Node ID": node}
                for index, node in enumerate(route.nodes, 1)
            ])

    if primary:
        show_route(primary_name)
    st.subheader("Why This Route")
    for message in route_explanations(results):
        if not geometric or message not in geometric.accessibility_issues:
            st.write(message)

    st.header("C. Route Comparison")
    shown_paths = {tuple(primary.nodes): "the primary result above"} if primary else {}
    tab_labels = ("Geometric", "Accessible", "Wheelchair Optimal")
    for tab, tab_label, name in zip(st.tabs(tab_labels), tab_labels, results):
        with tab:
            result = results[name]
            route = result["route"]
            if route is None:
                if result["status"] == "indeterminate":
                    st.info(f"{name}: indeterminate — required wheelchair availability evidence is unknown.")
                else:
                    st.error(f"{name}: infeasible under the selected constraints.")
                continue
            st.caption(f"Wheelchair feasibility: {route_feasibility(result)} under the prototype policy.")
            path = tuple(route.nodes)
            if path in shown_paths:
                group = next(group for group in views if name in group)
                st.info("Same path: " + ", ".join(group) + f". See {shown_paths[path]}; drawn once.")
            else:
                show_route(name)
                shown_paths[path] = f"the {tab_label} tab"
    st.caption(
        "Feasible means under the prototype policy, not validated accessibility. "
        "Generalized cost is a weighted score—not distance, time, risk, safety or energy. "
        "Detour ratio compares distance with geometric shortest. — means unavailable, not zero."
    )
    comparison = []
    for name, result in results.items():
        summary = route_summary(name, result, geometric.distance if geometric else None)
        comparison.append({
            "Route": name, "Path status": result["status"],
            "Wheelchair feasibility": route_feasibility(result),
            "Distance": format_value(summary["Distance (m)"], "distance"),
            "Generalized score": format_value(summary["Generalized score"]),
            "Detour ratio": format_value(summary["Detour ratio"], "ratio"),
        })
    st.table(comparison)
    if optimal and optimal.cost_breakdown:
        cost = optimal.cost_breakdown
        with st.expander("Wheelchair-optimal cost breakdown — weighted score"):
            st.table([
                {"Component": name, "Score": format_value(value, "component")}
                for name, value in (
                    ("Distance", cost.distance_cost), ("Slope", cost.slope_penalty),
                    ("Surface", cost.surface_penalty), ("Door", cost.door_penalty),
                    ("Other", cost.other_penalty), ("Total", cost.total),
                )
            ])
    with st.expander("Constraint details and routing status"):
        for name, result in results.items():
            route = result["route"]
            if route:
                st.write(
                    f"{name}: {route.violating_edge_count} violating edges; "
                    f"{route.violation_reason_count} hard-constraint reasons."
                )
                for issue in route.accessibility_issues:
                    st.write(issue)
                st.write(f"Maximum observed slope (grade): {format_value(route.max_slope, 'slope')}")
            else:
                st.write(f"{name}: {result['status']}. {result['reason']}")

    st.header("D. Data Quality / Provenance")
    st.caption("Coverage measures data completeness—not safety, evidence validity or certification.")
    if primary:
        for column, label, value in zip(
            st.columns(3), ("Known-data distance", "Unknown-data distance", "Unknown attributes"),
            (format_value(primary.known_data_distance, "distance"),
             format_value(primary.unknown_data_distance, "distance"), str(primary.unknown_attribute_count)),
        ):
            column.metric(label, value)
    quality_rows = []
    source_rows = []
    for name, result in results.items():
        route = result["route"]
        if route is None:
            continue
        quality_rows.append({
            "Route": name, "Known distance": format_value(route.known_data_distance, "distance"),
            "Unknown distance": format_value(route.unknown_data_distance, "distance"),
            "Coverage": format_value(route.data_coverage_ratio, "coverage"),
            "Unknown attributes": route.unknown_attribute_count,
            "Unknown availability edges": route.unknown_availability_edge_count,
            "Unknown availability nodes": route.unknown_availability_node_count,
            "Low-confidence attributes": route.low_confidence_attribute_count,
            "Stale attributes": route.stale_attribute_count,
            "Known attributes without timestamp": route.no_timestamp_attribute_count,
        })
        for summary in route.attribute_data_quality:
            source_rows.append({
                "Route": name, "Attribute": summary.attribute,
                "Known": summary.known_count, "Unknown": summary.unknown_count,
                "Not applicable": summary.not_applicable_count,
                "Sources (edge-attribute counts)": ", ".join(f"{source}: {count}" for source, count in summary.source_counts) or "not applicable",
            })
    with st.expander("Data quality details and provenance summaries"):
        st.write(
            "Unknown-data distance counts an edge's full length once if any of stairs, slope, surface, "
            "door width or door operation is unknown, or if edge wheelchair availability is explicitly unknown. "
            "Known-data distance is the remaining distance; coverage is known distance / total distance. "
            "Unknown node availability is counted separately and does not add distance. "
            "Unknown is neither accessible nor inaccessible."
        )
        st.write(
            "The 180-day stale threshold is a reporting assumption, not a safety/validity cutoff. "
            "Provenance does not select routes. Source counts below cover the five accessibility fields; "
            "availability counts are separate."
        )
        if quality_rows:
            st.table(quality_rows)
            st.table(source_rows)
        st.write(f"Graph: {graph.number_of_nodes()} nodes / {graph.number_of_edges()} edges.")
    if graph.graph.get("source_provenance"):
        with st.expander("Upstream topology / derived geometry provenance (not wheelchair evidence)"):
            st.json(graph.graph["source_provenance"])
    if graph.graph.get("accessibility_overlay"):
        with st.expander("Synthetic accessibility overlay provenance"):
            st.json(graph.graph["accessibility_overlay"])


if __name__ == "__main__":
    main()
