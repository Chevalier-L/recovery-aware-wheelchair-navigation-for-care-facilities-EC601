"""Load a manually authored indoor map into a NetworkX graph."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx


class MapFormatError(ValueError):
    """Raised when a manual map file does not match the expected schema."""


def _require_fields(item: dict[str, Any], fields: set[str], kind: str) -> None:
    missing = fields.difference(item)
    if missing:
        names = ", ".join(sorted(missing))
        raise MapFormatError(f"{kind} is missing required field(s): {names}")


def load_indoor_map(path: str | Path) -> nx.Graph:
    """Return an undirected weighted graph loaded from a JSON map file.

    Nodes require ``id``, ``label``, ``x``, and ``y``. Edges require
    ``source``, ``target``, ``distance``, and ``wheelchair_accessible``.
    V0.2 wheelchair attributes are optional and receive simple defaults.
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

    graph = nx.Graph(name=data.get("name", map_path.stem))

    for node in data["nodes"]:
        if not isinstance(node, dict):
            raise MapFormatError("Each node must be a JSON object")
        _require_fields(node, {"id", "label", "x", "y"}, "Node")
        node_id = str(node["id"])
        if node_id in graph:
            raise MapFormatError(f"Duplicate node id: {node_id}")
        if not isinstance(node["x"], (int, float)) or not isinstance(node["y"], (int, float)):
            raise MapFormatError(f"Node '{node_id}' coordinates must be numbers")
        graph.add_node(
            node_id,
            label=str(node["label"]),
            pos=(float(node["x"]), float(node["y"])),
            wheelchair_accessible=bool(node.get("wheelchair_accessible", True)),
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
        stairs = edge.get("stairs", False)
        slope = edge.get("slope", 0.0)
        door_width = edge.get("door_width")
        automatic_door = edge.get("automatic_door", True)
        if not isinstance(stairs, bool):
            raise MapFormatError(f"Edge '{source}-{target}' stairs must be Boolean")
        if isinstance(slope, bool) or not isinstance(slope, (int, float)) or slope < 0:
            raise MapFormatError(f"Edge '{source}-{target}' slope must be non-negative")
        if door_width is not None and (
            isinstance(door_width, bool)
            or not isinstance(door_width, (int, float))
            or door_width <= 0
        ):
            raise MapFormatError(f"Edge '{source}-{target}' door_width must be positive")
        if not isinstance(automatic_door, bool):
            raise MapFormatError(
                f"Edge '{source}-{target}' automatic_door must be Boolean"
            )
        graph.add_edge(
            source,
            target,
            distance=float(distance),
            wheelchair_accessible=edge["wheelchair_accessible"],
            stairs=stairs,
            slope=float(slope),
            door_width=None if door_width is None else float(door_width),
            surface=str(edge.get("surface", "smooth")).lower(),
            automatic_door=automatic_door,
            kind=str(edge.get("kind", "hallway")),
            note=str(edge.get("note", "")),
        )

    if graph.number_of_nodes() == 0:
        raise MapFormatError("Map must contain at least one node")
    return graph
