"""Load a manually authored indoor map into a NetworkX graph."""

from __future__ import annotations

import json
import math
from copy import deepcopy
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


def _apply_accessibility_overlay(data: dict[str, Any], overlay: Any) -> dict[str, Any]:
    """Copy a map and fill only explicitly unknown accessibility values.

    The baseline document must already be valid. Sparse prototype annotations
    are synthetic, never upstream observations.
    The existing map loader validates their flat values after this merge.
    """
    if not isinstance(overlay, dict) or set(overlay) != {"name", "description", "nodes", "edges"}:
        raise MapFormatError("Overlay requires only name, description, nodes, and edges")
    if not all(isinstance(overlay[key], str) and overlay[key].strip()
               for key in ("name", "description")):
        raise MapFormatError("Overlay name and description must be nonempty strings")
    merged = deepcopy(data)
    nodes = {str(node["id"]): node for node in merged["nodes"]}
    edges = {frozenset((str(edge["source"]), str(edge["target"]))): edge
             for edge in merged["edges"]}
    for kind, references, identifiers, allowed in (
        ("nodes", nodes, {"id"}, {"wheelchair_accessible"}),
        ("edges", edges, {"source", "target"},
         {"wheelchair_accessible", "stairs", "slope", "surface", "door_width", "automatic_door"}),
    ):
        if not isinstance(overlay[kind], list):
            raise MapFormatError(f"Overlay {kind} must be a list")
        seen = set()
        for patch in overlay[kind]:
            if not isinstance(patch, dict):
                raise MapFormatError(f"Overlay {kind} entries must be objects")
            _require_fields(patch, identifiers | {"attribute_provenance"}, "Overlay entry")
            if not all(isinstance(patch[key], str) for key in identifiers):
                raise MapFormatError("Overlay references must be string IDs")
            reference = patch["id"] if kind == "nodes" else frozenset((patch["source"], patch["target"]))
            if reference not in references or reference in seen:
                raise MapFormatError(f"Overlay unknown or duplicate {kind} reference: {reference}")
            seen.add(reference)
            values = set(patch) - identifiers - {"attribute_provenance"}
            metadata = patch["attribute_provenance"]
            if not values or not values <= allowed:
                raise MapFormatError("Overlay may supply only supported accessibility attributes")
            if not isinstance(metadata, dict) or set(metadata) != values:
                raise MapFormatError("Overlay requires provenance for exactly every supplied attribute")
            original = references[reference]
            for attribute in values:
                record = metadata[attribute]
                if not isinstance(record, dict) or record.get("source") != "synthetic_scenario":
                    raise MapFormatError("Every overlay attribute requires source = synthetic_scenario")
                if record.get("collected_at") is not None or record.get("verified_at") is not None:
                    raise MapFormatError("Synthetic overlay attributes cannot have measurement timestamps")
                missing = UNKNOWN
                if kind == "nodes":
                    missing = True  # Preserve legacy omitted-node availability.
                elif attribute in {"door_width", "automatic_door"} and str(original.get("kind", "hallway")).lower() != "doorway":
                    missing = NOT_APPLICABLE
                if _state_value(original, attribute, missing=missing) != UNKNOWN:
                    raise MapFormatError(f"Overlay conflicts with known/not-applicable {attribute} at {reference}")
                if _state_value(patch, attribute) in (UNKNOWN, NOT_APPLICABLE):
                    raise MapFormatError("Overlay must supply known synthetic values, not unknown/defaults")
            original.update({attribute: patch[attribute] for attribute in values})
            if original.get("attribute_provenance") is None:
                original["attribute_provenance"] = {}
            original["attribute_provenance"].update(deepcopy(metadata))
    merged["accessibility_overlay"] = {
        "name": overlay["name"], "description": overlay["description"],
        "source": "synthetic_scenario",
        "annotated_nodes": [node["id"] for node in overlay["nodes"]],
        "annotated_edges": [[edge["source"], edge["target"]] for edge in overlay["edges"]],
    }
    return merged


def load_indoor_map(path: str | Path, *, overlay: str | Path | None = None) -> nx.Graph:
    """Return an undirected weighted graph loaded from a JSON map file.

    Nodes require ``id``, ``label``, ``x``, and ``y``. Edges require
    ``source``, ``target``, ``distance``, and ``wheelchair_accessible``.
    Missing slope/surface/stairs data is stored as ``unknown``. Door attributes
    omitted on non-doorway edges are stored as ``not_applicable``; omitted
    doorway attributes are ``unknown``. Optional ``attribute_provenance``
    sidecars are normalized without changing the flat routing values.
    V0.6 availability accepts explicit ``unknown`` without Boolean coercion;
    optional source/extraction traces are preserved for reporting only.
    An explicitly supplied sparse synthetic overlay fills unknown values on a
    copy; source geometry and baseline files are never modified.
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
    if overlay is not None:
        # Reuse baseline validation: an overlay must not repair malformed data.
        load_indoor_map(map_path)
        overlay_path = Path(overlay)
        try:
            annotations = json.loads(overlay_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise MapFormatError(f"Invalid overlay JSON in {overlay_path}: {exc}") from exc
        data = _apply_accessibility_overlay(data, annotations)

    graph = nx.Graph(
        name=data.get("name", map_path.stem),
        schema_version=str(data.get("schema_version", "unknown")),
        description=str(data.get("description", "")),
        synthetic=bool(data.get("synthetic", False)),
        dataset_type=str(data.get("dataset_type", "unknown")),
        source_provenance=data.get("source_provenance", {}),
    )
    if overlay is not None:
        graph.graph["accessibility_overlay"] = data["accessibility_overlay"]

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
            or not math.isfinite(node["x"])
            or isinstance(node["y"], bool)
            or not isinstance(node["y"], (int, float))
            or not math.isfinite(node["y"])
        ):
            raise MapFormatError(f"Node '{node_id}' coordinates must be finite numbers")
        node_accessible = node.get("wheelchair_accessible", True)
        if not isinstance(node_accessible, bool) and node_accessible != UNKNOWN:
            raise MapFormatError(
                f"Node '{node_id}' wheelchair_accessible must be Boolean or unknown"
            )
        graph.add_node(
            node_id,
            label=str(node["label"]),
            pos=(float(node["x"]), float(node["y"])),
            wheelchair_accessible=node_accessible,
            source_trace=node.get("source_trace", {}),
        )
        if "attribute_provenance" in node:
            metadata = node["attribute_provenance"]
            if not isinstance(metadata, dict) or set(metadata) != {"wheelchair_accessible"}:
                raise MapFormatError("Node provenance supports only wheelchair_accessible")
            try:
                records = build_attribute_provenance({"wheelchair_accessible": node_accessible}, metadata)
            except ValueError as exc:
                raise MapFormatError(f"Node '{node_id}' has invalid provenance: {exc}") from exc
            graph.nodes[node_id]["attribute_provenance"] = {"wheelchair_accessible": records["wheelchair_accessible"]}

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
        if graph.has_edge(source, target):
            raise MapFormatError(f"Duplicate undirected edge: {source}-{target}")
        distance = edge["distance"]
        if (
            isinstance(distance, bool)
            or not isinstance(distance, (int, float))
            or not math.isfinite(distance)
            or distance <= 0
        ):
            raise MapFormatError(f"Edge '{source}-{target}' distance must be finite and positive")
        if not isinstance(edge["wheelchair_accessible"], bool) and edge["wheelchair_accessible"] != UNKNOWN:
            raise MapFormatError(
                f"Edge '{source}-{target}' wheelchair_accessible must be Boolean or unknown"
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
        if kind == "doorway" and (
            door_width == NOT_APPLICABLE or automatic_door == NOT_APPLICABLE
        ):
            raise MapFormatError(
                f"Edge '{source}-{target}' doorway values must be known or unknown"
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
                or not math.isfinite(slope)
                or slope < 0
            )
        ):
            raise MapFormatError(
                f"Edge '{source}-{target}' slope must be finite and non-negative or unknown"
            )
        if door_width != UNKNOWN and door_width != NOT_APPLICABLE and (
            isinstance(door_width, bool)
            or not isinstance(door_width, (int, float))
            or not math.isfinite(door_width)
            or door_width <= 0
        ):
            raise MapFormatError(
                f"Edge '{source}-{target}' door_width must be finite and positive or a data state"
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
            "source_trace": edge.get("source_trace", {}),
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
