"""Matplotlib visualization for indoor routes."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx

from .routing import (
    DEFAULT_CONFIG,
    MobilityProfile,
    Route,
    is_edge_wheelchair_accessible,
)


def _route_edges(route: Route) -> list[tuple[str, str]]:
    return list(zip(route.nodes, route.nodes[1:]))


def draw_routes(
    graph: nx.Graph,
    standard_route: Route,
    accessible_route: Route,
    output_path: str | Path | None = None,
    show: bool = False,
    wheelchair_route: Route | None = None,
    profile: MobilityProfile = DEFAULT_CONFIG,
) -> tuple[plt.Figure, plt.Axes]:
    """Draw accessibility and distance/cost route choices.

    ``wheelchair_route`` is optional to preserve the V0.1 call signature.
    """

    positions = nx.get_node_attributes(graph, "pos")
    labels = nx.get_node_attributes(graph, "label")
    figure, axes = plt.subplots(figsize=(10, 6))

    accessible_edges = [
        (u, v)
        for u, v, data in graph.edges(data=True)
        if is_edge_wheelchair_accessible(data, profile)
    ]
    barrier_edges = [
        (u, v)
        for u, v, data in graph.edges(data=True)
        if not is_edge_wheelchair_accessible(data, profile)
    ]

    nx.draw_networkx_edges(
        graph, positions, edgelist=accessible_edges, edge_color="#aab2bd", width=2, ax=axes
    )
    nx.draw_networkx_edges(
        graph,
        positions,
        edgelist=_route_edges(standard_route),
        edge_color="#2471a3",
        width=5,
        alpha=0.65,
        label=f"Shortest ({standard_route.distance:g} m)",
        ax=axes,
    )
    nx.draw_networkx_edges(
        graph,
        positions,
        edgelist=_route_edges(accessible_route),
        edge_color="#7d3c98",
        width=3,
        style="dashdot",
        label=f"Accessible shortest ({accessible_route.distance:g} m)",
        ax=axes,
    )
    if wheelchair_route is not None:
        nx.draw_networkx_edges(
            graph,
            positions,
            edgelist=_route_edges(wheelchair_route),
            edge_color="#f39c12",
            width=4,
            style="dotted",
            label=(
                "Wheelchair-optimal "
                f"({wheelchair_route.distance:g} m, cost "
                f"{wheelchair_route.generalized_cost:g})"
            ),
            ax=axes,
        )
    # Draw barriers last so stair or narrow-door failures remain visible even
    # when the unconstrained shortest path uses them.
    nx.draw_networkx_edges(
        graph,
        positions,
        edgelist=barrier_edges,
        edge_color="#c0392b",
        style="dashed",
        width=2.5,
        label="Accessibility barrier",
        ax=axes,
    )

    node_colors = [
        "#d5f5e3" if graph.nodes[node].get("wheelchair_accessible", True) else "#f5b7b1"
        for node in graph.nodes
    ]
    nx.draw_networkx_nodes(
        graph, positions, node_color=node_colors, node_size=1200, edgecolors="#2c3e50", ax=axes
    )
    nx.draw_networkx_labels(graph, positions, labels=labels, font_size=9, ax=axes)

    axes.set_title(graph.graph.get("name", "Indoor wheelchair navigation"))
    axes.set_aspect("equal")
    axes.axis("off")
    axes.legend(loc="best")
    figure.tight_layout()

    if output_path is not None:
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(destination, dpi=160, bbox_inches="tight")
    if show:
        plt.show()
    return figure, axes
