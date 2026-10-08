"""Extract one small reference-level Clinic graph without the RMF runtime."""

from __future__ import annotations

import argparse
import hashlib
import math
from datetime import date
from pathlib import Path

import networkx as nx
import yaml

from .provenance import PROVENANCE_ATTRIBUTES, build_attribute_provenance
from .real_map_import import write_map

SOURCE_REVISION = "51c6463a0a14b7612c967bb9d5aa450231def8d4"
SOURCE_PATH = "rmf_demos_maps/maps/clinic/clinic.building.yaml"
SOURCE_REPOSITORY = "https://github.com/open-rmf/rmf_demos"
CONVERSION_REFERENCE = (
    "https://github.com/open-rmf/rmf_traffic_editor/blob/"
    "06e91e59830804848bf127ba1d8882bc968084d0/"
    "rmf_building_map_tools/building_map/level.py"
)
# Explicit, source-indexed pilot boundary: both corridor cycles and eight
# destinations. Other room/charger/lift branches and graph 1 are excluded.
CLINIC_REGION = (
    384, 387, 388, 389, 391, 393, 394, 395, 396, 397, 398, 399, 400,
    401, 402, 403, 405, 406, 408, 410, 412, 413, 414, 415, 416, 417,
    418, 419, 420, 421, 422, 423, 424, 427, 430, 432, 433, 444, 448,
)


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("RMF geometry/calibration requires finite numbers")
    return float(value)


def _param(parameters: dict, name: str, code: int) -> object:
    entry = parameters.get(name)
    if not isinstance(entry, list) or len(entry) != 2 or entry[0] != code:
        raise ValueError(f"Unsupported or missing RMF parameter: {name}")
    return entry[1]


def _crosses(a: tuple, b: tuple, c: tuple, d: tuple) -> bool:
    """Closed segment intersection; ambiguous overlapping geometry is refused."""
    rx, ry = b[0]-a[0], b[1]-a[1]
    sx, sy = d[0]-c[0], d[1]-c[1]
    qx, qy = c[0]-a[0], c[1]-a[1]
    denominator = rx*sy - ry*sx
    if abs(denominator) < 1e-9:
        if abs(qx*ry-qy*rx) < 1e-9:
            t0 = (qx*rx+qy*ry) / (rx*rx+ry*ry)
            t1 = t0 + (sx*rx+sy*ry) / (rx*rx+ry*ry)
            if max(min(t0, t1), 0) <= min(max(t0, t1), 1):
                raise ValueError("Unsupported collinear lane/door overlap")
        return False
    t = (qx*sy-qy*sx) / denominator
    u = (qx*ry-qy*rx) / denominator
    return -1e-9 <= t <= 1+1e-9 and -1e-9 <= u <= 1+1e-9


def extract_clinic(path: str | Path, *, revision: str, retrieved_on: str,
                   level: str = "L1", vertices: tuple[int, ...] = CLINIC_REGION) -> dict:
    """Preserve source indices and summed lane distances through simplification.

    Only the reference level and bidirectional graph-0 lanes are supported.
    Robot topology and door geometry never imply wheelchair accessibility.
    """
    if not revision.strip() or date.fromisoformat(retrieved_on).isoformat() != retrieved_on:
        raise ValueError("Supply the upstream revision and retrieval date (YYYY-MM-DD)")
    raw = Path(path).read_bytes()
    try:
        source = yaml.safe_load(raw)
    except yaml.YAMLError as error:
        raise ValueError(f"Invalid RMF YAML: {error}") from error
    if not isinstance(source, dict) or source.get("coordinate_system") != "reference_image":
        raise ValueError("Only RMF reference_image maps are supported")
    levels = source.get("levels")
    if not isinstance(levels, dict) or level not in levels:
        raise ValueError(f"Missing selected RMF level: {level}")
    reference = source.get("reference_level_name", next(iter(levels)))
    if level != reference:
        raise ValueError("Only the reference level is supported; other levels need fiducial transforms")
    selected_level = levels[level]
    if not isinstance(selected_level, dict) or not isinstance(selected_level.get("vertices"), list):
        raise ValueError("RMF level requires a vertices list")
    upstream_vertices = selected_level["vertices"]
    coordinates, names = [], []
    for vertex in upstream_vertices:
        if not isinstance(vertex, list) or len(vertex) not in {4, 5} or not isinstance(vertex[3], str):
            raise ValueError("Unsupported RMF vertex structure")
        coordinates.append((_number(vertex[0]), _number(vertex[1])))
        _number(vertex[2])
        names.append(vertex[3])

    def endpoints(edge: list) -> tuple[int, int]:
        if not isinstance(edge, list) or len(edge) != 3 or not isinstance(edge[2], dict):
            raise ValueError("Unsupported RMF edge structure")
        a, b = edge[:2]
        if any(type(n) is not int or n < 0 or n >= len(coordinates) for n in (a, b)) or a == b:
            raise ValueError("Invalid RMF vertex reference or self-loop")
        if coordinates[a] == coordinates[b]:
            raise ValueError("Zero-length RMF geometry is unsupported")
        return a, b

    scales = []
    for measurement in selected_level.get("measurements", []):
        a, b = endpoints(measurement)
        metres = _number(_param(measurement[2], "distance", 3))
        if metres <= 0:
            raise ValueError("Calibration distance must be positive")
        scales.append(metres / math.dist(coordinates[a], coordinates[b]))
    if not scales:
        raise ValueError("No metric calibration: image units must not be called metres")
    scale = sum(scales) / len(scales)  # Same reference-level rule as RMF.

    doors = []
    for index, door in enumerate(selected_level.get("doors", [])):
        a, b = endpoints(door)
        name, kind = _param(door[2], "name", 1), _param(door[2], "type", 1)
        if not isinstance(name, str) or not name or kind not in {"sliding", "double_sliding", "hinged", "double_hinged"}:
            raise ValueError("Unsupported RMF door structure/type")
        doors.append({"upstream_door": index, "name": name, "type": kind, "vertices": [a, b]})

    region = set(vertices)
    if len(region) != len(vertices) or any(type(n) is not int or n < 0 or n >= len(coordinates) for n in region):
        raise ValueError("Selected region has duplicate or invalid vertex IDs")
    network = nx.Graph()
    network.add_nodes_from(sorted(region))
    lanes = selected_level.get("lanes")
    if not isinstance(lanes, list):
        raise ValueError("RMF level requires a lanes list")
    for index, lane in enumerate(lanes):
        a, b = endpoints(lane)
        graph_index = _param(lane[2], "graph_idx", 2)
        if type(graph_index) is not int or graph_index < 0:
            raise ValueError("Unsupported graph_idx")
        if graph_index != 0 or a not in region or b not in region:
            continue
        if _param(lane[2], "bidirectional", 4) is not True:
            raise ValueError("Directional RMF lanes cannot be converted to this undirected graph")
        if network.has_edge(a, b):
            raise ValueError("Duplicate graph-0 lane")
        crossing = [door for door in doors if _crosses(coordinates[a], coordinates[b],
                       coordinates[door["vertices"][0]], coordinates[door["vertices"][1]])]
        network.add_edge(a, b, lane=index, distance=scale*math.dist(coordinates[a], coordinates[b]), doors=crossing)
    if len(network) < 2 or not nx.is_connected(network):
        raise ValueError("Selected region must be connected with at least two vertices")
    retained = {n for n in network if names[n] or network.degree(n) != 2}
    if len(retained) < 2:
        raise ValueError("Region has no meaningful endpoints/junctions to retain")
    url = f"{SOURCE_REPOSITORY}/blob/{revision}/{SOURCE_PATH}"
    nodes = [{"id": f"{level}_v{n}", "label": names[n] or f"junction {n}",
              "x": scale*coordinates[n][0], "y": -scale*coordinates[n][1],
              "wheelchair_accessible": "unknown",
              "source_trace": {"method": "directly_parsed", "source": "external_simulation",
                               "upstream_vertex": n, "source_reference": url}}
             for n in sorted(retained)]
    edges, visited, pairs = [], set(), set()
    for start in sorted(retained):
        for neighbor in sorted(network[start]):
            if tuple(sorted((start, neighbor))) in visited:
                continue
            chain = [start, neighbor]
            while chain[-1] not in retained:
                chain.append(next(n for n in network[chain[-1]] if n != chain[-2]))
            pair = tuple(sorted((chain[0], chain[-1])))
            if pair[0] == pair[1] or pair in pairs:
                raise ValueError("Unsupported parallel collapsed paths; retain an additional intermediate vertex")
            pairs.add(pair)
            pieces = [network.edges[a, b] for a, b in zip(chain, chain[1:])]
            visited.update(tuple(sorted((a, b))) for a, b in zip(chain, chain[1:]))
            crossing = {door["name"]: door for piece in pieces for door in piece["doors"]}
            edge = {"source": f"{level}_v{chain[0]}", "target": f"{level}_v{chain[-1]}",
                    "distance": sum(piece["distance"] for piece in pieces),
                    "kind": "doorway" if crossing else "hallway",
                    "wheelchair_accessible": "unknown", "stairs": "unknown",
                    "slope": "unknown", "surface": "unknown",
                    "door_width": "unknown" if crossing else "not_applicable",
                    "automatic_door": "unknown" if crossing else "not_applicable",
                    "source_trace": {"method": "locally_simplified", "source_reference": url,
                                     "upstream_vertices": chain,
                                     "upstream_lanes": [piece["lane"] for piece in pieces],
                                     "door_names": sorted(crossing),
                                     "parsed_doors": [crossing[n] for n in sorted(crossing)],
                                     "geometry_metres": [[scale*coordinates[n][0], -scale*coordinates[n][1]] for n in chain]}}
            edge["attribute_provenance"] = {
                name: {"source": "external_simulation" if name == "distance" else "unknown",
                       "confidence": "medium" if name == "distance" else "unknown",
                       "collected_at": None, "verified_at": None,
                       "notes": (f"derived_geometry: sum source lane lengths × {scale:.17g} m/image-unit; {url}"
                                 if name == "distance" else f"Not supplied as wheelchair evidence by {url}; robot lanes and door types do not establish accessibility.")}
                for name in PROVENANCE_ATTRIBUTES}
            build_attribute_provenance(edge, edge["attribute_provenance"])
            edges.append(edge)
    return {"schema_version": "0.5", "name": "Open-RMF Clinic L1 external simulation pilot",
            "synthetic": True, "dataset_type": "external_simulation",
            "description": "Independently authored simulated clinic environment; not real-facility or wheelchair-accessibility validation.",
            "source_provenance": {"repository": SOURCE_REPOSITORY, "file_path": SOURCE_PATH,
                                  "revision": revision, "retrieved_on": retrieved_on,
                                  "sha256": hashlib.sha256(raw).hexdigest(), "license": "Apache-2.0",
                                  "level": level, "graph_index": 0, "coordinate_system": "reference_image",
                                  "metres_per_image_unit": scale, "conversion_reference": CONVERSION_REFERENCE,
                                  "selected_vertices": sorted(region), "retained_vertices": sorted(retained),
                                  "collapsed_vertices": sorted(region-retained),
                                  "retained_lanes": sorted(piece["lane"] for _, _, piece in network.edges(data=True)),
                                  "excluded_graph0_lanes": [i for i, lane in enumerate(lanes) if lane[2]["graph_idx"][1] == 0 and i not in {piece["lane"] for _, _, piece in network.edges(data=True)}]},
            "nodes": nodes, "edges": edges}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--retrieved-on", required=True)
    parser.add_argument("--level", default="L1")
    args = parser.parse_args(argv)
    try:
        document = extract_clinic(args.source, revision=args.revision,
                                  retrieved_on=args.retrieved_on, level=args.level)
        write_map(document, args.output)
    except (OSError, ValueError) as error:
        print(f"Error: {error}")
        return 1
    print(f"Created {args.output}: {len(document['nodes'])} nodes, {len(document['edges'])} edges; wheelchair availability unknown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
