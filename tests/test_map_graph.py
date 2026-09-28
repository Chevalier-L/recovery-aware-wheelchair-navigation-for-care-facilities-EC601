import json

import pytest

from wheelchair_navigation.map_graph import MapFormatError, load_indoor_map


def test_load_example_map(example_map):
    graph = load_indoor_map(example_map)

    assert graph.number_of_nodes() == 9
    assert graph.number_of_edges() == 10
    assert graph.nodes["entrance"]["pos"] == (0.0, 0.0)
    assert graph["lobby"]["stairs"]["stairs"] is True
    assert graph["narrow_door"]["classroom"]["door_width"] == 0.86


def test_missing_optional_edge_fields_receive_defaults(tmp_path):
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

    assert edge["stairs"] is False
    assert edge["slope"] == 0
    assert edge["door_width"] is None
    assert edge["surface"] == "smooth"
    assert edge["automatic_door"] is True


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
