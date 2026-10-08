"""Read-only completeness audit for legacy, synthetic, and collected maps."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import networkx as nx

from .data_semantics import NOT_APPLICABLE, UNKNOWN, unknown_attributes
from .map_graph import load_indoor_map
from .provenance import PROVENANCE_ATTRIBUTES, edge_attribute_provenance


def audit_dataset(graph: nx.Graph) -> dict:
    """Count each undirected edge once, including disconnected components.

    Completeness uses the five V0.5 fields plus explicit unknown availability.
    Unknown node availability is reported separately. Provenance counts
    include distance and the availability flag, excluding not-applicable data.
    Timestamp coverage counts known values with an effective date / known values.
    """
    total_distance = unknown_distance = 0.0
    complete = unknown_count = applicable = known = dated = measured = 0
    sources, confidence = Counter(), Counter()
    for _, _, edge in graph.edges(data=True):
        distance = edge["distance"]
        total_distance += distance
        unknowns = unknown_attributes(edge)
        unknown_count += len(unknowns)
        if unknowns:
            unknown_distance += distance
        else:
            complete += 1
        for attribute in PROVENANCE_ATTRIBUTES:
            record = edge_attribute_provenance(edge, attribute)
            if record.state == NOT_APPLICABLE:
                continue
            applicable += 1
            sources[record.source] += 1
            confidence[record.confidence] += 1
            if record.state != UNKNOWN:
                known += 1
                dated += record.effective_date is not None
                measured += record.source == "manual_measurement"
    edge_count = graph.number_of_edges()
    unknown_availability_edges = sum(edge.get("wheelchair_accessible") == UNKNOWN
                                     for _, _, edge in graph.edges(data=True))
    unknown_availability_nodes = sum(node.get("wheelchair_accessible") == UNKNOWN
                                     for _, node in graph.nodes(data=True))
    warnings = []
    if graph.graph.get("dataset_type") == "external_simulation":
        warnings.append("External simulated environment: not real facility measurements or deployment validation.")
    if graph.graph.get("accessibility_overlay"):
        warnings.append("synthetic_scenario accessibility overlay: algorithmic integration testing only, not real accessibility evidence.")
    if unknown_availability_edges or unknown_availability_nodes:
        warnings.append("Wheelchair availability is indeterminate; robot lanes do not establish wheelchair accessibility.")
    if graph.graph.get("synthetic"):
        warnings.append("Synthetic dataset: observations are not real facility measurements.")
    if unknown_count:
        warnings.append("Unknown values remain; coverage does not establish accessibility.")
    if sources.get("unknown", 0):
        warnings.append("Some applicable values have unknown provenance sources.")
    if known > dated:
        warnings.append("Some known values lack collection/verification dates.")
    if confidence.get("low", 0):
        warnings.append("Low-confidence observations require review.")
    components = nx.number_connected_components(graph)
    if components > 1:
        warnings.append(f"Dataset has {components} disconnected components; some trips have no route.")
    if edge_count == 0:
        warnings.append("No edges; edge and distance coverage are undefined.")
    return {
        "nodes": graph.number_of_nodes(), "edges": edge_count,
        "complete_edges": complete,
        "complete_edge_ratio": complete / edge_count if edge_count else None,
        "total_distance": total_distance,
        "known_data_distance": total_distance - unknown_distance,
        "unknown_data_distance": unknown_distance,
        "data_coverage_ratio": (total_distance - unknown_distance) / total_distance if total_distance else None,
        "unknown_attribute_count": unknown_count,
        "unknown_availability_edges": unknown_availability_edges,
        "unknown_availability_nodes": unknown_availability_nodes,
        "applicable_attribute_count": applicable, "known_attribute_count": known,
        "manual_measurement_attribute_count": measured,
        "timestamp_count": dated, "timestamp_coverage_ratio": dated / known if known else None,
        "source_counts": dict(sorted(sources.items())),
        "confidence_counts": dict(sorted(confidence.items())),
        "warnings": warnings,
    }


def percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def format_audit(report: dict) -> str:
    unknown_ratio = None if report["data_coverage_ratio"] is None else 1 - report["data_coverage_ratio"]
    sources = ", ".join(f"{key}={value}" for key, value in report["source_counts"].items())
    confidence = ", ".join(f"{key}={value}" for key, value in report["confidence_counts"].items())
    lines = [
        f"Nodes: {report['nodes']}; edges: {report['edges']}",
        f"Complete accessibility edges: {report['complete_edges']}/{report['edges']} ({percent(report['complete_edge_ratio'])})",
        f"Edge-distance total: {report['total_distance']:g} m",
        f"Known-data distance: {report['known_data_distance']:g} m ({percent(report['data_coverage_ratio'])})",
        f"Unknown-distance exposure: {report['unknown_data_distance']:g} m ({percent(unknown_ratio)})",
        f"Unknown accessibility attributes: {report['unknown_attribute_count']}",
        f"Unknown wheelchair availability: edges={report['unknown_availability_edges']}; nodes={report['unknown_availability_nodes']}",
        f"Known applicable attributes: {report['known_attribute_count']}/{report['applicable_attribute_count']}; manual measurement source: {report['manual_measurement_attribute_count']}",
        f"Sources: {sources or 'none'}",
        f"Confidence: {confidence or 'none'}",
        f"Timestamp coverage of known values: {report['timestamp_count']}/{report['known_attribute_count']} ({percent(report['timestamp_coverage_ratio'])})",
        "Collection time: not recorded by this map schema; consult the collection log.",
        "Coverage describes completeness, not safety or validation of route parameters.",
    ]
    lines.extend(f"Warning: {warning}" for warning in report["warnings"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", type=Path)
    args = parser.parse_args(argv)
    try:
        graph = load_indoor_map(args.map)
        report = audit_dataset(graph)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Dataset: {graph.graph['name']}")
    print(format_audit(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
