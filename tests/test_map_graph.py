import json

import pytest

from wheelchair_navigation.data_semantics import NOT_APPLICABLE, UNKNOWN
from wheelchair_navigation.map_graph import MapFormatError, load_indoor_map


def test_load_example_map(example_map):
    graph = load_indoor_map(example_map)

    assert graph.number_of_nodes() == 9
    assert graph.number_of_edges() == 10
    assert graph.nodes["entrance"]["pos"] == (0.0, 0.0)
    assert graph["lobby"]["stairs"]["stairs"] is True
    assert graph["narrow_door"]["classroom"]["door_width"] == 0.86


def test_missing_optional_edge_fields_have_explicit_states(tmp_path):
    minimal_map = {
        "nodes": [
            {"id": "a", "label": "A", "x": 0, "y": 0},
            {"id": "b", "label": "B", "x": 1, "y": 0},
        ],
        "edges": [
            {
                "source": "a",
                "target": "b",
                "distance": 1,
                "wheelchair_accessible": True,
            }
        ],
    }
    path = tmp_path / "minimal.json"
    path.write_text(json.dumps(minimal_map), encoding="utf-8")

    edge = load_indoor_map(path)["a"]["b"]

    assert edge["stairs"] == UNKNOWN
    assert edge["slope"] == UNKNOWN
    assert edge["door_width"] == NOT_APPLICABLE
    assert edge["surface"] == UNKNOWN
    assert edge["automatic_door"] == NOT_APPLICABLE


def test_missing_doorway_measurements_are_unknown(tmp_path):
    minimal_map = {
        "nodes": [
            {"id": "a", "label": "A", "x": 0, "y": 0},
            {"id": "b", "label": "B", "x": 1, "y": 0},
        ],
        "edges": [
            {
                "source": "a",
                "target": "b",
                "distance": 1,
                "wheelchair_accessible": True,
                "stairs": False,
                "slope": 0,
                "surface": "smooth",
                "kind": "doorway",
            }
        ],
    }
    path = tmp_path / "doorway.json"
    path.write_text(json.dumps(minimal_map), encoding="utf-8")

    edge = load_indoor_map(path)["a"]["b"]

    assert edge["door_width"] == UNKNOWN
    assert edge["automatic_door"] == UNKNOWN


def test_rejects_edge_with_unknown_node(tmp_path):
    invalid_map = {
        "nodes": [{"id": "a", "label": "A", "x": 0, "y": 0}],
        "edges": [
            {
                "source": "a",
                "target": "missing",
                "distance": 1,
                "wheelchair_accessible": True,
            }
        ],
    }
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(invalid_map), encoding="utf-8")

    with pytest.raises(MapFormatError, match="unknown node"):
        load_indoor_map(path)


@pytest.mark.parametrize("coordinate", ["x", "y"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_rejects_nonfinite_node_coordinates(example_map, tmp_path, coordinate, value):
    document = json.loads(example_map.read_text(encoding="utf-8"))
    document["nodes"][0][coordinate] = value
    path = tmp_path / "nonfinite-coordinate.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(MapFormatError, match="coordinates"):
        load_indoor_map(path)


@pytest.mark.parametrize("attribute", ["distance", "slope", "door_width"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_rejects_nonfinite_edge_numbers(example_map, tmp_path, attribute, value):
    document = json.loads(example_map.read_text(encoding="utf-8"))
    document["edges"][0][attribute] = value
    path = tmp_path / "nonfinite-edge.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(MapFormatError, match=attribute):
        load_indoor_map(path)


@pytest.mark.parametrize("reversed_pair", [False, True])
def test_rejects_duplicate_undirected_edges(example_map, tmp_path, reversed_pair):
    document = json.loads(example_map.read_text(encoding="utf-8"))
    duplicate = document["edges"][0].copy()
    if reversed_pair:
        duplicate["source"], duplicate["target"] = duplicate["target"], duplicate["source"]
    document["edges"].append(duplicate)
    path = tmp_path / "duplicate-edge.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(MapFormatError, match="Duplicate undirected edge"):
        load_indoor_map(path)


@pytest.mark.parametrize("attribute", ["door_width", "automatic_door"])
def test_rejects_not_applicable_doorway_fields(example_map, tmp_path, attribute):
    document = json.loads(example_map.read_text(encoding="utf-8"))
    doorway = next(edge for edge in document["edges"] if edge.get("kind") == "doorway")
    doorway[attribute] = NOT_APPLICABLE
    path = tmp_path / "not-applicable-doorway.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(MapFormatError, match="doorway"):
        load_indoor_map(path)
