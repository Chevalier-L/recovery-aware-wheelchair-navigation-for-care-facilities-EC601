"""Matplotlib visualization for indoor routes."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx

from .routing import (
    DEFAULT_CONFIG,
    MobilityProfile,
    Route,
    _edge_hard_constraint_issues,
)


def _route_edges(route: Route) -> list[tuple[str, str]]:
    return list(zip(route.nodes, route.nodes[1:]))


def fixed_map_view(graph: nx.Graph, axes: plt.Axes) -> None:
    """Use full-map bounds and a fixed plot rectangle, independent of route artists."""
    positions = nx.get_node_attributes(graph, "pos")
    xs, ys = zip(*positions.values())
    xpad, ypad = max(max(xs) - min(xs), 1) * 0.18, max(max(ys) - min(ys), 1) * 0.18
    axes.set_position((0.08, 0.16, 0.84, 0.76))
    axes.set_xlim(min(xs) - xpad, max(xs) + xpad)
    axes.set_ylim(min(ys) - ypad, max(ys) + ypad)
    axes.set_aspect("equal", adjustable="box")
    axes.set_autoscale_on(False)


def _compact_label_offsets(graph: nx.Graph, axes: plt.Axes) -> dict:
    """Reserve space for every node's widest index so route changes keep anchors fixed."""
    figure = axes.figure
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    occupied, offsets = [], {}
    reserve = "8" * len(str(graph.number_of_nodes()))
    candidates = [(0, 0)] + [(dx * radius, dy * radius) for radius in (16, 32, 48)
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, 1), (1, -1), (-1, -1))]
    for node, position in nx.get_node_attributes(graph, "pos").items():
        text = axes.annotate(reserve, xy=position, xytext=(0, 0), textcoords="offset points",
                             ha="center", va="center", fontsize=11)
        for offset in candidates:
            text.set_position(offset)
            box = text.get_window_extent(renderer).expanded(1.15, 1.2)
            if (figure.bbox.contains(box.x0, box.y0) and figure.bbox.contains(box.x1, box.y1)
                    and all(not box.overlaps(previous) for previous in occupied)):
                break
        offsets[node] = offset
        occupied.append(box)
        text.remove()
    return offsets


def draw_routes(
    graph: nx.Graph,
    standard_route: Route,
    accessible_route: Route | None,
    output_path: str | Path | None = None,
    show: bool = False,
    wheelchair_route: Route | None = None,
    profile: MobilityProfile = DEFAULT_CONFIG,
    *,
    compact: bool = False,
    fixed_size: tuple[float, float] | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """Draw accessibility and distance/cost route choices.

    ``wheelchair_route`` is optional to preserve the V0.1 call signature.
    ``compact`` is an opt-in single-route view for the UI: optimal, accessible,
    or geometric, in that order. Numbers refer to the route's waypoint list.
    ``fixed_size`` opts the UI into a fixed full-map viewport and stable label
    anchors, with the requested size applied before layout. Default CLI rendering
    is unchanged.
    """

    positions = nx.get_node_attributes(graph, "pos")
    labels = nx.get_node_attributes(graph, "label")
    primary = wheelchair_route or accessible_route or standard_route
    if compact:
        labels = {node: str(index) for index, node in enumerate(primary.nodes, 1)}
    clinic = graph.graph.get("dataset_type") == "external_simulation"
    figure, axes = plt.subplots(figsize=fixed_size or ((7, 8) if compact and clinic else (10, 6)))

    # Preserve confirmed hard constraints even when availability is unknown.
    barrier_edges = [
        (u, v) for u, v, data in graph.edges(data=True)
        if _edge_hard_constraint_issues(data, profile)
    ]
    unknown_edges = [
        (u, v) for u, v, data in graph.edges(data=True)
        if (u, v) not in barrier_edges and (
            data.get("wheelchair_accessible") == "unknown"
            or any(graph.nodes[node].get("wheelchair_accessible") == "unknown" for node in (u, v))
        )
    ]
    accessible_edges = [
        (u, v)
        for u, v, data in graph.edges(data=True)
        if (u, v) not in unknown_edges and (u, v) not in barrier_edges
    ]

    nx.draw_networkx_edges(
        graph, positions, edgelist=accessible_edges, edge_color="#aab2bd",
        width=1 if compact else 2, alpha=0.5 if compact else None, ax=axes
    )
    if not compact or primary is standard_route:
        nx.draw_networkx_edges(
            graph,
            positions,
            edgelist=_route_edges(standard_route),
            edge_color="#2471a3",
            width=3 if compact else 5,
            alpha=0.9 if compact else 0.65,
            label="Geometric shortest" if compact else f"Shortest ({standard_route.distance:g} m)",
            ax=axes,
        )
    if accessible_route is not None and (not compact or primary is accessible_route):
        nx.draw_networkx_edges(
            graph, positions, edgelist=_route_edges(accessible_route),
            edge_color="#7d3c98", width=3, style="dashdot",
            label="Accessible shortest" if compact else f"Accessible shortest ({accessible_route.distance:g} m)", ax=axes,
        )
    if wheelchair_route is not None and (not compact or primary is wheelchair_route):
        nx.draw_networkx_edges(
            graph,
            positions,
            edgelist=_route_edges(wheelchair_route),
            edge_color="#b85c00" if compact else "#f39c12",
            width=3 if compact else 4,
            style="solid" if compact else "dotted",
            label=(
                "Wheelchair-optimal" if compact else "Wheelchair-optimal "
                f"({wheelchair_route.distance:g} m, cost "
                f"{wheelchair_route.generalized_cost:g})"
            ),
            ax=axes,
        )
    # Draw barriers last so stair or narrow-door failures remain visible even
    # when the unconstrained shortest path uses them.
    if barrier_edges:
        nx.draw_networkx_edges(
            graph, positions, edgelist=barrier_edges, edge_color="#c0392b",
            style="dashed", width=1.5 if compact else 2.5, label="Accessibility barrier", ax=axes,
        )
    if unknown_edges:
        nx.draw_networkx_edges(
            graph, positions, edgelist=unknown_edges, edge_color="#7f8c8d",
            style="dotted", width=1 if compact else 2, label="Unknown wheelchair availability", ax=axes,
        )

    node_colors = [
        "#d5dbdb" if graph.nodes[node].get("wheelchair_accessible") == "unknown"
        else "#d5f5e3" if graph.nodes[node].get("wheelchair_accessible", True) else "#f5b7b1"
        for node in graph.nodes
    ]
    nx.draw_networkx_nodes(
        graph, positions, node_color=node_colors,
        node_size=[240 if node in primary.nodes else 60 for node in graph] if compact else 1200,
        edgecolors="#2c3e50", ax=axes
    )
    if fixed_size is not None:
        fixed_map_view(graph, axes)
    if compact and fixed_size is not None:
        offsets = _compact_label_offsets(graph, axes)
        for node, label in labels.items():
            axes.annotate(label, xy=positions[node], xytext=offsets[node], textcoords="offset points",
                          ha="center", va="center", fontsize=11,
                          bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.85, "pad": 0.2})
    else:
        nx.draw_networkx_labels(graph, positions, labels=labels, font_size=9, ax=axes)

    axes.set_title(graph.graph.get("name", "Indoor wheelchair navigation"))
    axes.set_aspect("equal")
    axes.axis("off")
    if compact:
        if fixed_size is None:
            axes.margins(0.08)
        axes.legend(
            loc="lower center", bbox_to_anchor=(0.5, 0.02),
            bbox_transform=figure.transFigure, fontsize=8,
        )
    else:
        axes.legend(loc="best")
    if fixed_size is None:
        figure.tight_layout()
        if compact:
            figure.subplots_adjust(bottom=0.15, top=0.92)

    if output_path is not None:
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(destination, dpi=160, bbox_inches="tight")
    if show:
        plt.show()
    return figure, axes
