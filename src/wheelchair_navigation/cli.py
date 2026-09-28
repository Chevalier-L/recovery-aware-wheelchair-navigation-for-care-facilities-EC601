"""Command-line interface for the V0.2 route-planning demo."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt

from .map_graph import MapFormatError, load_indoor_map
from .routing import (
    Route,
    find_accessible_route,
    find_shortest_route,
    find_wheelchair_optimal_route,
)
from .visualization import draw_routes


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compare indoor wheelchair routes")
    parser.add_argument("--map", type=Path, default=Path("data/indoor_map.json"))
    parser.add_argument("--start", default="entrance")
    parser.add_argument("--destination", default="classroom")
    parser.add_argument("--output", type=Path, default=Path("output/routes.png"))
    parser.add_argument("--show", action="store_true", help="Open an interactive plot window")
    return parser


def _format_route(nodes: list[str]) -> str:
    return " -> ".join(nodes)


def _print_route(title: str, route: Route) -> None:
    cost = "not available (route violates a hard constraint)"
    if route.wheelchair_cost is not None:
        cost = f"{route.wheelchair_cost:g}"
    print(f"{title} ({route.distance:g} m): {_format_route(route.nodes)}")
    print(f"  Edges: {route.edge_count}; wheelchair cost: {cost}")
    if route.accessibility_issues:
        print("  Accessibility issues: " + "; ".join(route.accessibility_issues))
    if route.penalties:
        print("  Penalties: " + "; ".join(route.penalties))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        graph = load_indoor_map(args.map)
        standard = find_shortest_route(graph, args.start, args.destination)
        accessible = find_accessible_route(graph, args.start, args.destination)
        wheelchair_optimal = find_wheelchair_optimal_route(
            graph, args.start, args.destination
        )
    except (OSError, MapFormatError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1

    _print_route("Shortest route", standard)
    _print_route("Wheelchair-accessible route", accessible)
    _print_route("Wheelchair-optimal route", wheelchair_optimal)
    draw_routes(
        graph,
        standard,
        accessible,
        output_path=args.output,
        show=args.show,
        wheelchair_route=wheelchair_optimal,
    )
    plt.close("all")
    print(f"Visualization saved to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

