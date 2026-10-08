"""Command-line interface for the provenance-aware route-planning demo."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt

from .map_graph import MapFormatError, load_indoor_map
from .provenance import DEFAULT_STALE_AFTER_DAYS
from .routing import (
    PROTOTYPE_PROFILES,
    IndeterminateAccessibilityError,
    Route,
    find_accessible_route,
    find_shortest_route,
    find_wheelchair_optimal_route,
)
from .visualization import draw_routes


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compare indoor wheelchair routes")
    parser.add_argument("--map", type=Path, default=Path("data/indoor_map.json"))
    parser.add_argument("--overlay", type=Path, help="Explicit sparse synthetic accessibility overlay (not real evidence)")
    parser.add_argument("--start", default="entrance")
    parser.add_argument("--destination", default="classroom")
    parser.add_argument("--output", type=Path, default=Path("output/routes.png"))
    parser.add_argument("--show", action="store_true", help="Open an interactive plot window")
    parser.add_argument(
        "--profile",
        choices=sorted(PROTOTYPE_PROFILES),
        default="balanced",
        help="Synthetic prototype mobility profile (default: balanced)",
    )
    parser.add_argument(
        "--stale-after-days",
        type=int,
        default=DEFAULT_STALE_AFTER_DAYS,
        help="Report known attributes older than this many days as stale",
    )
    return parser


def _format_route(nodes: list[str]) -> str:
    return " -> ".join(nodes)


def _attribute_coverage(route: Route, attribute: str) -> str:
    summary = route.data_quality_for(attribute)
    sources = ", ".join(
        f"{source}={count}" for source, count in summary.source_counts
    )
    return (
        f"{summary.known_count}/{summary.relevant_count} known"
        f" (sources: {sources or 'none'})"
    )


def _print_route(title: str, route: Route) -> None:
    cost = "not available (route violates a hard constraint)"
    if route.availability_status == "indeterminate":
        cost = "not available (unknown wheelchair availability; indeterminate)"
    if route.generalized_cost is not None:
        cost = f"{route.generalized_cost:g}"
    print(f"{title} ({route.distance:g} m): {_format_route(route.nodes)}")
    print(f"  Edges: {route.edge_count}; generalized cost: {cost}")
    if route.cost_breakdown is not None:
        breakdown = route.cost_breakdown
        print(
            "  Cost breakdown: "
            f"distance={breakdown.distance_cost:g}, "
            f"slope={breakdown.slope_penalty:g}, "
            f"surface={breakdown.surface_penalty:g}, "
            f"door={breakdown.door_penalty:g}, "
            f"other={breakdown.other_penalty:g}, "
            f"total={breakdown.total:g}"
        )
    print(
        "  Data coverage: "
        f"known distance={route.known_data_distance:g} m, "
        f"unknown distance={route.unknown_data_distance:g} m, "
        f"coverage={route.data_coverage_ratio:.1%}"
    )
    print(
        "  Unknown exposure: "
        f"attributes={route.unknown_attribute_count}, "
        f"edges={route.unknown_edge_count}, "
        f"distance={route.unknown_data_distance:g} m"
    )
    if route.availability_status == "indeterminate":
        print(f"  Wheelchair availability: indeterminate; unknown edges={route.unknown_availability_edge_count}; "
              f"unknown nodes={route.unknown_availability_node_count}")
    print(
        "  Provenance quality: "
        f"low confidence={route.low_confidence_attribute_count}, "
        f"stale={route.stale_attribute_count}, "
        f"no timestamp={route.no_timestamp_attribute_count}, "
        f"unknown source={route.unknown_provenance_attribute_count}"
    )
    print(
        "  Attribute coverage: "
        f"slope={_attribute_coverage(route, 'slope')}, "
        f"surface={_attribute_coverage(route, 'surface')}, "
        f"door width={_attribute_coverage(route, 'door_width')}, "
        f"door operation={_attribute_coverage(route, 'automatic_door')}"
    )
    if route.accessibility_issues:
        print(
            "  Hard constraints: "
            f"violating edges={route.violating_edge_count}; "
            f"violation reasons={route.violation_reason_count}"
        )
        print("  Accessibility issues: " + "; ".join(route.accessibility_issues))
    if route.penalties:
        print("  Penalties: " + "; ".join(route.penalties))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    profile = PROTOTYPE_PROFILES[args.profile]
    try:
        graph = load_indoor_map(args.map, overlay=args.overlay)
        standard = find_shortest_route(
            graph,
            args.start,
            args.destination,
            profile,
            stale_after_days=args.stale_after_days,
        )
        try:
            accessible = find_accessible_route(
                graph, args.start, args.destination, profile,
                stale_after_days=args.stale_after_days,
            )
        except IndeterminateAccessibilityError:
            accessible = None
        try:
            wheelchair_optimal = find_wheelchair_optimal_route(
                graph, args.start, args.destination, profile,
                stale_after_days=args.stale_after_days,
            )
        except IndeterminateAccessibilityError:
            wheelchair_optimal = None
    except (OSError, MapFormatError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1

    if graph.graph.get("accessibility_overlay"):
        print("Accessibility layer: synthetic_scenario prototype overlay; not real accessibility evidence")
        print(f"Overlay: {args.overlay}; topology, distances, and upstream provenance unchanged")
        print("Purpose: algorithmic integration testing only; no real surface, preference, or weight validation")
    elif graph.graph.get("dataset_type") == "external_simulation":
        print("Accessibility layer: Raw Open-RMF Clinic; external topology/geometry only, wheelchair availability unknown")
    print(f"Mobility profile: {profile.name} (synthetic prototype values)")
    _print_route("Shortest route", standard)
    for title, route in [("Wheelchair-accessible route", accessible),
                         ("Wheelchair-optimal route", wheelchair_optimal)]:
        if route is None:
            print(f"{title}: indeterminate (unknown wheelchair availability)")
        else:
            _print_route(title, route)
    draw_routes(
        graph,
        standard,
        accessible,
        output_path=args.output,
        show=args.show,
        wheelchair_route=wheelchair_optimal,
        profile=profile,
    )
    plt.close("all")
    print(f"Visualization saved to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
