"""Convert manually collected CSV observations into the existing map schema."""

from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import date
from pathlib import Path

from .map_graph import SURFACE_CATEGORIES
from .provenance import build_attribute_provenance, PROVENANCE_ATTRIBUTES

NODE_COLUMNS = ("id", "label", "x", "y")
COLLECTION_COLUMNS = (
    "edge_id", "source", "target", "kind", "attribute", "value",
    "data_source", "confidence", "collected_at", "verified_at", "notes",
)
KINDS = {"hallway", "doorway", "stairs", "ramp", "elevator"}


def read_rows(path: str | Path, columns: tuple[str, ...]) -> list[dict[str, str]]:
    """Read strict headers; empty templates are valid worksheets, not maps."""
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != list(columns):
            raise ValueError(f"{path}: expected columns {','.join(columns)}")
        rows = []
        for line, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{path}:{line}: wrong number of CSV cells")
            rows.append({key: value.strip() for key, value in row.items()})
        return rows


def number(value: str, name: str, *, positive: bool = False) -> float:
    try:
        result = float(value)
    except ValueError as exc:
        raise ValueError(f"{name}: expected a finite number") from exc
    if not math.isfinite(result) or (positive and result <= 0):
        raise ValueError(f"{name}: expected a finite {'positive ' if positive else ''}number")
    return result


def parse_value(attribute: str, value: str, kind: str) -> object:
    if not value:
        raise ValueError(f"{attribute}: blank value; enter unknown explicitly if supported")
    if value == "unknown" and attribute not in {"distance", "wheelchair_accessible"}:
        return value
    if value == "not_applicable" and attribute in {"door_width", "automatic_door"}:
        if kind == "doorway":
            raise ValueError(f"{attribute}: doorway values must be known or unknown")
        return value
    if attribute in {"stairs", "automatic_door", "wheelchair_accessible"}:
        if value not in {"true", "false"}:
            raise ValueError(f"{attribute}: expected true/false (unknown is not supported for the availability flag)")
        return value == "true"
    if attribute == "surface":
        if value not in SURFACE_CATEGORIES:
            raise ValueError(f"surface: unsupported category {value!r}")
        return value
    result = number(value, attribute, positive=attribute in {"distance", "door_width"})
    if attribute == "slope" and result < 0:
        raise ValueError("slope: use a non-negative rise/run ratio")
    return result


def build_map(nodes_path: str | Path, observations_path: str | Path, *,
              name: str, dataset_type: str) -> dict:
    """Validate a complete worksheet; preserve observations without inference."""
    if dataset_type not in {"real_observations", "synthetic_test_fixture"}:
        raise ValueError("Select real_observations or synthetic_test_fixture explicitly")
    if not name.strip():
        raise ValueError("A non-empty public dataset name is required")
    nodes = []
    identifiers = set()
    for row in read_rows(nodes_path, NODE_COLUMNS):
        if not row["id"] or not row["label"] or row["id"] in identifiers:
            raise ValueError("Node IDs and labels must be non-empty; node IDs must be unique")
        identifiers.add(row["id"])
        nodes.append({"id": row["id"], "label": row["label"],
                      "x": number(row["x"], "x"), "y": number(row["y"], "y")})
    if not nodes:
        raise ValueError("Node worksheet is empty; collect observations first")
    edges: dict[str, dict] = {}
    for row in read_rows(observations_path, COLLECTION_COLUMNS):
        edge_id, source, target, kind = (row[key] for key in ("edge_id", "source", "target", "kind"))
        if not edge_id or source not in identifiers or target not in identifiers:
            raise ValueError("Each edge needs an ID and existing source/target nodes")
        if source == target or kind not in KINDS:
            raise ValueError("Self-loops or unsupported edge kinds are not allowed")
        attribute = row["attribute"]
        if attribute not in PROVENANCE_ATTRIBUTES:
            raise ValueError(f"Unsupported collection attribute: {attribute}")
        edge = edges.setdefault(edge_id, {"edge_id": edge_id, "source": source,
            "target": target, "kind": kind, "attribute_provenance": {}})
        if (edge["source"], edge["target"], edge["kind"]) != (source, target, kind):
            raise ValueError(f"{edge_id}: inconsistent endpoints or kind")
        if attribute in edge["attribute_provenance"]:
            raise ValueError(f"{edge_id}: duplicate attribute {attribute}")
        edge[attribute] = parse_value(attribute, row["value"], kind)
        if not row["data_source"] or not row["confidence"]:
            raise ValueError("Source and confidence are required; use unknown explicitly")
        if dataset_type == "real_observations" and row["data_source"].lower() in {"synthetic", "synthetic_scenario"}:
            raise ValueError("Synthetic observations cannot be imported as real_observations")
        for field in ("collected_at", "verified_at"):
            if row[field] and date.fromisoformat(row[field]).isoformat() != row[field]:
                raise ValueError(f"{field}: use YYYY-MM-DD")
        if row["collected_at"] and row["verified_at"] and row["verified_at"] < row["collected_at"]:
            raise ValueError("verified_at cannot precede collected_at")
        edge["attribute_provenance"][attribute] = {
            "source": row["data_source"], "confidence": row["confidence"],
            "collected_at": row["collected_at"] or None,
            "verified_at": row["verified_at"] or None, "notes": row["notes"],
        }
    if not edges:
        raise ValueError("Observation worksheet is empty; collect observations first")
    pairs = set()
    for edge_id, edge in edges.items():
        missing = set(PROVENANCE_ATTRIBUTES) - edge.keys()
        if missing:
            raise ValueError(f"{edge_id}: missing attribute rows: {', '.join(sorted(missing))}")
        pair = tuple(sorted((edge["source"], edge["target"])))
        if pair in pairs:
            raise ValueError("Duplicate undirected edge; use an intermediate node for distinct paths")
        pairs.add(pair)
        build_attribute_provenance(edge, edge["attribute_provenance"])
    synthetic = dataset_type == "synthetic_test_fixture"
    return {
        "schema_version": "0.5", "name": name.strip(), "synthetic": synthetic,
        "dataset_type": dataset_type,
        "description": ("synthetic_test_fixture: invented observations for software testing."
                        if synthetic else "Manually collected technical proxy; not assisted-care product validation."),
        "nodes": sorted(nodes, key=lambda item: item["id"]),
        "edges": [edges[key] for key in sorted(edges)],
    }


def write_map(document: dict, output: str | Path) -> None:
    """Write deterministic JSON, refusing to overwrite an existing artifact."""
    content = json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n"
    with Path(output).open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", required=True, type=Path)
    parser.add_argument("--observations", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("--dataset-type", required=True,
                        choices=["real_observations", "synthetic_test_fixture"])
    args = parser.parse_args(argv)
    try:
        document = build_map(args.nodes, args.observations, name=args.name,
                             dataset_type=args.dataset_type)
        write_map(document, args.output)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Created {args.output}: {len(document['nodes'])} nodes, {len(document['edges'])} edges ({args.dataset_type})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
