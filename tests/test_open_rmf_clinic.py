"""Hand-checkable geometry and pinned-source topology regressions."""

import copy
import importlib
import json
from pathlib import Path

import networkx as nx
import pytest
import yaml

from wheelchair_navigation.dataset_audit import audit_dataset
from wheelchair_navigation.map_graph import load_indoor_map
from wheelchair_navigation.routing import standard_shortest_path, shortest_accessible_path, IndeterminateAccessibilityError

RAW = Path(__file__).resolve().parents[1] / "data/external/open_rmf_clinic/clinic.building.yaml"


@pytest.fixture
def fixture_document():
    # Invented test fixture, not Open-RMF evidence. 6 pixels represent 3 m.
    vertices = [[0, 0, 0, "start"], [3, 0, 0, ""], [6, 0, 0, "destination"],
                [0, 4, 0, "alternative_a"], [6, 4, 0, "alternative_b"],
                [3, -1, 0, ""], [3, 1, 0, ""]]
    lanes = [[a, b, {"graph_idx": [2, 0], "bidirectional": [4, True]}]
             for a, b in [(0, 1), (1, 2), (0, 3), (3, 4), (4, 2)]]
    level = {"vertices": vertices, "lanes": lanes,
             "measurements": [[0, 2, {"distance": [3, 3.0]}]],
             "doors": [[5, 6, {"name": [1, "mock_door"], "type": [1, "sliding"]}]]}
    return {"name": "synthetic_test_fixture", "coordinate_system": "reference_image",
            "levels": {"L1": level, "L2": copy.deepcopy(level)}}


def extract(tmp_path, document, **kwargs):
    path = tmp_path / "synthetic_test_fixture.building.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    adapter = importlib.import_module("wheelchair_navigation.open_rmf_clinic")
    return adapter.extract_clinic(path, vertices=(0, 1, 2, 3, 4),
                                  revision="synthetic_test_fixture",
                                  retrieved_on="2026-10-07", **kwargs)


def test_yaml_extraction_collapses_geometry_without_inventing_connectivity(tmp_path, fixture_document):
    document = extract(tmp_path, fixture_document)
    assert len(document["nodes"]) == 4
    assert len(document["edges"]) == 4
    assert document["source_provenance"]["metres_per_image_unit"] == 0.5
    direct = next(e for e in document["edges"] if e["source"] == "L1_v0" and e["target"] == "L1_v2")
    assert direct["distance"] == 3
    assert direct["source_trace"]["upstream_vertices"] == [0, 1, 2]
    assert direct["source_trace"]["upstream_lanes"] == [0, 1]
    assert direct["source_trace"]["door_names"] == ["mock_door"]
    assert direct["door_width"] == "unknown"
    assert direct["automatic_door"] == "unknown"  # Sliding does not imply automatic.
    assert document["source_provenance"]["collapsed_vertices"] == [1]


def test_external_provenance_unknowns_and_geometric_routing_survive_loader(tmp_path, fixture_document):
    document = extract(tmp_path, fixture_document)
    path = tmp_path / "derived.json"
    path.write_text(json.dumps(document))
    graph = load_indoor_map(path)
    assert graph.graph["dataset_type"] == "external_simulation"
    assert all(n["wheelchair_accessible"] == "unknown" for _, n in graph.nodes(data=True))
    for _, _, edge in graph.edges(data=True):
        assert edge["wheelchair_accessible"] == "unknown"
        assert edge["stairs"] == edge["slope"] == edge["surface"] == "unknown"
        record = edge["attribute_provenance"]["distance"]
        assert record.source == "external_simulation"
        assert record.collected_at is None and record.verified_at is None
        assert record.confidence == "medium"
        assert "derived_geometry" in record.notes
        assert edge["source_trace"]["method"] == "locally_simplified"
    route = standard_shortest_path(graph, "L1_v0", "L1_v2")
    assert route.distance == 3
    assert route.availability_status == "indeterminate"
    assert route.generalized_cost is None
    with pytest.raises(IndeterminateAccessibilityError):
        shortest_accessible_path(graph, "L1_v0", "L1_v2")
    report = audit_dataset(graph)
    assert report["data_coverage_ratio"] == 0
    assert report["source_counts"]["external_simulation"] == 4
    assert report["timestamp_count"] == 0


def test_selected_level_is_not_merged_with_other_levels(tmp_path, fixture_document):
    fixture_document["levels"]["L2"]["vertices"][0][3] = "other_floor"
    document = extract(tmp_path, fixture_document)
    assert all(n["id"].startswith("L1_") for n in document["nodes"])
    assert "other_floor" not in {n["label"] for n in document["nodes"]}
    with pytest.raises(ValueError, match="reference level"):
        extract(tmp_path, fixture_document, level="L2")


def test_output_is_deterministic_and_original_source_is_untouched(tmp_path, fixture_document):
    document = extract(tmp_path, fixture_document)
    source = (tmp_path / "synthetic_test_fixture.building.yaml").read_bytes()
    assert document == extract(tmp_path, fixture_document)
    assert (tmp_path / "synthetic_test_fixture.building.yaml").read_bytes() == source


@pytest.mark.parametrize("invalid", ["no_scale", "zero_scale", "invalid_reference", "directional",
                                     "nan_coordinate", "wrong_coordinate_system", "missing_level",
                                     "duplicate_lane", "disconnected_region", "malformed_yaml"])
def test_invalid_or_unsupported_source_fails_clearly(tmp_path, fixture_document, invalid):
    level = fixture_document["levels"]["L1"]
    if invalid == "no_scale":
        level["measurements"] = []
    elif invalid == "zero_scale":
        level["measurements"][0][2]["distance"][1] = 0
    elif invalid == "invalid_reference":
        level["lanes"][0][1] = 999
    elif invalid == "directional":
        level["lanes"][0][2]["bidirectional"][1] = False
    elif invalid == "nan_coordinate":
        level["vertices"][0][0] = float("nan")
    elif invalid == "wrong_coordinate_system":
        fixture_document["coordinate_system"] = "unknown"
    elif invalid == "missing_level":
        del fixture_document["levels"]["L1"]
    elif invalid == "duplicate_lane":
        level["lanes"].append(copy.deepcopy(level["lanes"][0]))
    elif invalid == "disconnected_region":
        level["lanes"] = level["lanes"][:2]
    elif invalid == "malformed_yaml":
        adapter = importlib.import_module("wheelchair_navigation.open_rmf_clinic")
        path = tmp_path / "invalid.yaml"
        path.write_text("levels: [")
        with pytest.raises(ValueError, match="YAML"):
            adapter.extract_clinic(path, revision="test", retrieved_on="2026-10-07")
        return
    with pytest.raises(ValueError):
        extract(tmp_path, fixture_document)


def test_clinic_reduction_preserves_all_pair_shortest_distances_and_both_cycles(tmp_path):
    adapter = importlib.import_module("wheelchair_navigation.open_rmf_clinic")
    document = adapter.extract_clinic(RAW, revision=adapter.SOURCE_REVISION, retrieved_on="2026-10-07")
    assert len(document["nodes"]) == 18
    assert len(document["edges"]) == 19
    original = yaml.safe_load(RAW.read_text())["levels"]["L1"]
    network = nx.Graph()
    scale = 0.7 / 26.001
    region = set(document["source_provenance"]["selected_vertices"])
    for a, b, meta in original["lanes"]:
        if meta["graph_idx"][1] == 0 and a in region and b in region:
            x1, y1 = original["vertices"][a][:2]
            x2, y2 = original["vertices"][b][:2]
            network.add_edge(a, b, distance=((x2-x1)**2 + (y2-y1)**2)**0.5 * scale)
    path = tmp_path / "clinic.json"
    path.write_text(json.dumps(document))
    graph = load_indoor_map(path)
    assert nx.is_connected(graph)
    assert len(nx.cycle_basis(graph)) == len(nx.cycle_basis(network)) == 2
    for a in graph:
        for b in graph:
            assert nx.shortest_path_length(graph, a, b, weight="distance") == pytest.approx(
                nx.shortest_path_length(network, int(a.split("_v")[1]), int(b.split("_v")[1]), weight="distance"))
    assert all(e["wheelchair_accessible"] == "unknown" for _, _, e in graph.edges(data=True))


def test_checked_in_map_is_reproducible_and_cli_refuses_overwrite(tmp_path, capsys):
    adapter = importlib.import_module("wheelchair_navigation.open_rmf_clinic")
    from wheelchair_navigation.real_map_import import write_map
    document = adapter.extract_clinic(RAW, revision=adapter.SOURCE_REVISION, retrieved_on="2026-10-07")
    output = tmp_path / "clinic.json"
    write_map(document, output)
    stored = RAW.parents[2] / "open_rmf_clinic_l1.json"
    assert output.read_bytes() == stored.read_bytes()
    original = output.read_bytes()
    assert adapter.main([str(RAW), "--revision", adapter.SOURCE_REVISION,
                         "--retrieved-on", "2026-10-07", "--output", str(output)]) == 1
    assert "Error:" in capsys.readouterr().out
    assert output.read_bytes() == original


def test_invalid_cli_source_creates_no_output(tmp_path, capsys):
    adapter = importlib.import_module("wheelchair_navigation.open_rmf_clinic")
    source = tmp_path / "bad.yaml"
    source.write_text("coordinate_system: reference_image\nlevels: {}")
    output = tmp_path / "must_not_exist.json"
    assert adapter.main([str(source), "--revision", "test", "--retrieved-on", "2026-10-07",
                         "--output", str(output)]) == 1
    assert not output.exists()
    assert "Error:" in capsys.readouterr().out
