"""Load a manually authored indoor map into a NetworkX graph."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx

from .data_semantics import NOT_APPLICABLE, UNKNOWN
from .provenance import build_attribute_provenance


SURFACE_CATEGORIES = {
    "smooth",
    "easy",
    "low_pile_carpet",
    "moderate",
    "rough",
    "difficult",
    "untraversable",
}


class MapFormatError(ValueError):
    """Raised when a manual map file does not match the expected schema."""


def _require_fields(item: dict[str, Any], fields: set[str], kind: str) -> None:
    missing = fields.difference(item)
    if missing:
        names = ", ".join(sorted(missing))
        raise MapFormatError(f"{kind} is missing required field(s): {names}")


def _state_value(
    edge: dict[str, Any],
    name: str,
    *,
    missing: str = UNKNOWN,
) -> Any:
    """Normalize JSON null and explicit state strings without inventing values."""

    if name not in edge:
        return missing
    value = edge[name]
    if value is None:
        return UNKNOWN
    if isinstance(value, str) and value.lower() in {UNKNOWN, NOT_APPLICABLE}:
        return value.lower()
    return value


def load_indoor_map(path: str | Path) -> nx.Graph:
    """Return an undirected weighted graph loaded from a JSON map file.

    Nodes require ``id``, ``label``, ``x``, and ``y``. Edges require
    ``source``, ``target``, ``distance``, and ``wheelchair_accessible``.
    Missing slope/surface/stairs data is stored as ``unknown``. Door attributes
    omitted on non-doorway edges are stored as ``not_applicable``; omitted
    doorway attributes are ``unknown``. Optional ``attribute_provenance``
    sidecars are normalized without changing the flat routing values.
    """

    map_path = Path(path)
    try:
        data = json.loads(map_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise MapFormatError(f"Invalid JSON in {map_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise MapFormatError("Map root must be a JSON object")
    if not isinstance(data.get("nodes"), list) or not isinstance(data.get("edges"), list):
        raise MapFormatError("Map must contain 'nodes' and 'edges' lists")

    graph = nx.Graph(
        name=data.get("name", map_path.stem),
        schema_version=str(data.get("schema_version", "unknown")),
        description=str(data.get("description", "")),
        synthetic=bool(data.get("synthetic", False)),
    )

    for node in data["nodes"]:
        if not isinstance(node, dict):
            raise MapFormatError("Each node must be a JSON object")
        _require_fields(node, {"id", "label", "x", "y"}, "Node")
        node_id = str(node["id"])
        if node_id in graph:
            raise MapFormatError(f"Duplicate node id: {node_id}")
        if (
            isinstance(node["x"], bool)
            or not isinstance(node["x"], (int, float))
            or isinstance(node["y"], bool)
            or not isinstance(node["y"], (int, float))
        ):
            raise MapFormatError(f"Node '{node_id}' coordinates must be numbers")
        node_accessible = node.get("wheelchair_accessible", True)
        if not isinstance(node_accessible, bool):
            raise MapFormatError(
                f"Node '{node_id}' wheelchair_accessible must be Boolean"
            )
        graph.add_node(
            node_id,
            label=str(node["label"]),
            pos=(float(node["x"]), float(node["y"])),
            wheelchair_accessible=node_accessible,
        )

    for edge in data["edges"]:
        if not isinstance(edge, dict):
            raise MapFormatError("Each edge must be a JSON object")
        _require_fields(
            edge,
            {"source", "target", "distance", "wheelchair_accessible"},
            "Edge",
        )
        source, target = str(edge["source"]), str(edge["target"])
        if source not in graph or target not in graph:
            raise MapFormatError(f"Edge '{source}-{target}' references an unknown node")
        distance = edge["distance"]
        if (
            isinstance(distance, bool)
            or not isinstance(distance, (int, float))
            or distance <= 0
        ):
            raise MapFormatError(f"Edge '{source}-{target}' distance must be positive")
        if not isinstance(edge["wheelchair_accessible"], bool):
            raise MapFormatError(
                f"Edge '{source}-{target}' wheelchair_accessible must be Boolean"
            )
        kind = str(edge.get("kind", "hallway")).lower()
        door_missing_state = UNKNOWN if kind == "doorway" else NOT_APPLICABLE
        stairs = _state_value(edge, "stairs")
        slope = _state_value(edge, "slope")
        surface = _state_value(edge, "surface")
        if isinstance(surface, str):
            surface = surface.lower()
        door_width = _state_value(edge, "door_width", missing=door_missing_state)
        automatic_door = _state_value(
            edge, "automatic_door", missing=door_missing_state
        )

        if stairs != UNKNOWN and not isinstance(stairs, bool):
            raise MapFormatError(
                f"Edge '{source}-{target}' stairs must be Boolean or unknown"
            )
        if slope == NOT_APPLICABLE or (
            slope != UNKNOWN
            and (
                isinstance(slope, bool)
                or not isinstance(slope, (int, float))
                or slope < 0
            )
        ):
            raise MapFormatError(
                f"Edge '{source}-{target}' slope must be non-negative or unknown"
            )
        if door_width != UNKNOWN and door_width != NOT_APPLICABLE and (
            isinstance(door_width, bool)
            or not isinstance(door_width, (int, float))
            or door_width <= 0
        ):
            raise MapFormatError(
                f"Edge '{source}-{target}' door_width must be positive or a data state"
            )
        if (
            automatic_door != UNKNOWN
            and automatic_door != NOT_APPLICABLE
            and not isinstance(automatic_door, bool)
        ):
            raise MapFormatError(
                f"Edge '{source}-{target}' automatic_door must be Boolean or a data state"
            )
        if surface != UNKNOWN and (
            not isinstance(surface, str) or surface not in SURFACE_CATEGORIES
        ):
            raise MapFormatError(
                f"Edge '{source}-{target}' has unsupported surface {surface!r}"
            )
        edge_attributes: dict[str, Any] = {
            "distance": float(distance),
            "wheelchair_accessible": edge["wheelchair_accessible"],
            "stairs": stairs,
            "slope": slope if slope == UNKNOWN else float(slope),
            "door_width": (
                door_width
                if door_width == UNKNOWN or door_width == NOT_APPLICABLE
                else float(door_width)
            ),
            "surface": surface,
            "automatic_door": automatic_door,
            "kind": kind,
            "note": str(edge.get("note", "")),
        }
        try:
            edge_attributes["attribute_provenance"] = build_attribute_provenance(
                edge_attributes, edge.get("attribute_provenance")
            )
        except ValueError as exc:
            raise MapFormatError(
                f"Edge '{source}-{target}' has invalid provenance: {exc}"
            ) from exc
        graph.add_edge(source, target, **edge_attributes)

    if graph.number_of_nodes() == 0:
        raise MapFormatError("Map must contain at least one node")
    return graph
