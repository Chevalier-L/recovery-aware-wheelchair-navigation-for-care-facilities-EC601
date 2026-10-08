"""Explicit synthetic annotations exercise the existing Clinic planners only."""

from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path

import networkx as nx
import pytest

from wheelchair_navigation import map_graph, routing
from wheelchair_navigation.cli import main


DATA = Path(__file__).parents[1] / "data"
BASELINE = DATA / "open_rmf_clinic_l1.json"
OVERLAY = DATA / "open_rmf_clinic_l1_prototype_overlay.json"
CORE_NODES = {f"L1_v{i}" for i in (393, 394, 396, 399, 401, 416, 417, 420, 421, 423)}
CORE_EDGES = {
    frozenset((f"L1_v{a}", f"L1_v{b}")) for a, b in (
        (393, 420), (393, 394), (394, 396), (396, 416), (399, 401),
        (399, 416), (401, 420), (416, 421), (417, 420), (417, 423), (421, 423),
    )
}
SYNTHETIC = {"source": "synthetic_scenario", "confidence": "low",
             "collected_at": None, "verified_at": None,
             "notes": "Invented algorithmic test value; not accessibility evidence."}


def small_overlay():
    return {
        "name": "Synthetic test overlay",
        "description": "Algorithmic testing only, not real observations.",
        "nodes": [{"id": "L1_v393", "wheelchair_accessible": True,
                   "attribute_provenance": {"wheelchair_accessible": dict(SYNTHETIC)}}],
        "edges": [{"source": "L1_v393", "target": "L1_v394",
                   "wheelchair_accessible": True,
                   "attribute_provenance": {"wheelchair_accessible": dict(SYNTHETIC)}}],
    }


def load_overlay_document(tmp_path, document):
    path = tmp_path / "overlay.json"
    path.write_text(json.dumps(document))
    return map_graph.load_indoor_map(BASELINE, overlay=path)


def test_overlay_changes_only_explicit_unknown_values_without_mutating_document(tmp_path):
    original = json.loads(BASELINE.read_text())
    snapshot = deepcopy(original)
    overlay = small_overlay()
    overlay_snapshot = deepcopy(overlay)
    merged = map_graph._apply_accessibility_overlay(original, overlay)
    assert original == snapshot
    assert overlay == overlay_snapshot
    merged["source_provenance"]["revision"] = "local test mutation"
    assert original == snapshot
    graph = load_overlay_document(tmp_path, overlay)
    assert graph.nodes["L1_v393"]["wheelchair_accessible"] is True
    assert graph.nodes["L1_v394"]["wheelchair_accessible"] == "unknown"
    assert graph.edges["L1_v393", "L1_v394"]["wheelchair_accessible"] is True
    assert graph.edges["L1_v393", "L1_v394"]["slope"] == "unknown"
    assert graph.nodes["L1_v393"]["attribute_provenance"]["wheelchair_accessible"].source == "synthetic_scenario"
    assert graph.graph["accessibility_overlay"]["name"] == "Synthetic test overlay"


def test_checked_in_overlay_has_exact_minimal_coverage_and_synthetic_provenance():
    overlay = json.loads(OVERLAY.read_text())
    assert {n["id"] for n in overlay["nodes"]} == CORE_NODES
    assert {frozenset((e["source"], e["target"])) for e in overlay["edges"]} == CORE_EDGES
    assert len(overlay["nodes"]) == 10
    assert len(overlay["edges"]) == 11
    for item in overlay["nodes"] + overlay["edges"]:
        values = set(item) - {"id", "source", "target", "attribute_provenance"}
        assert set(item["attribute_provenance"]) == values
        for record in item["attribute_provenance"].values():
            assert record["source"] == "synthetic_scenario"
            assert record["collected_at"] is None and record["verified_at"] is None
    for node in overlay["nodes"]:
        assert node["wheelchair_accessible"] is True
    for edge in overlay["edges"]:
        endpoints = frozenset((edge["source"], edge["target"]))
        if endpoints == frozenset(("L1_v393", "L1_v420")):
            assert edge["wheelchair_accessible"] is False
            assert set(edge) == {"source", "target", "wheelchair_accessible", "attribute_provenance"}
        else:
            assert edge["wheelchair_accessible"] is True
            assert edge["stairs"] is False
            assert edge["slope"] == 0
            assert edge["surface"] == ("rough" if endpoints == frozenset(("L1_v416", "L1_v421")) else "smooth")


def test_raw_files_objects_geometry_and_untouched_attributes_remain_identical():
    yaml = DATA / "external/open_rmf_clinic/clinic.building.yaml"
    before = (BASELINE.read_bytes(), yaml.read_bytes())
    raw = map_graph.load_indoor_map(BASELINE)
    raw_snapshot = map_graph.load_indoor_map(BASELINE)
    supplied = json.loads(OVERLAY.read_text())
    overlaid = map_graph.load_indoor_map(BASELINE, overlay=OVERLAY)
    assert (BASELINE.read_bytes(), yaml.read_bytes()) == before
    assert hashlib.sha256(before[0]).hexdigest() == "af1923fc6f1c976123d54fe406b050353e958631b202b45029755c7744195872"
    assert hashlib.sha256(before[1]).hexdigest() == "780bfabff950c4fb3132dd1933994255afe3b93cbc25a8265e0214adb62ff7f0"
    assert nx.utils.graphs_equal(raw, raw_snapshot)
    assert set(raw) == set(overlaid)
    assert set(raw.edges) == set(overlaid.edges)
    assert overlaid.graph["source_provenance"] == raw.graph["source_provenance"]
    for node, attrs in raw.nodes(data=True):
        updated = overlaid.nodes[node]
        if node not in CORE_NODES:
            assert updated == attrs
            assert updated["wheelchair_accessible"] == "unknown"
        else:
            assert updated["pos"] == attrs["pos"]
            assert updated["source_trace"] == attrs["source_trace"]
            assert updated["wheelchair_accessible"] is True
    patches = {frozenset((e["source"], e["target"])): e for e in supplied["edges"]}
    for a, b, attrs in raw.edges(data=True):
        updated = overlaid.edges[a, b]
        patch = patches.get(frozenset((a, b)), {})
        assert updated["distance"] == attrs["distance"]
        assert updated["source_trace"] == attrs["source_trace"]
        for key, value in attrs.items():
            if key == "attribute_provenance":
                for attribute, record in value.items():
                    if attribute not in patch:
                        assert updated[key][attribute] == record
            elif key not in patch:
                assert updated[key] == value
        if not patch:
            assert updated == attrs
            assert updated["wheelchair_accessible"] == "unknown"
    for a in raw:
        for b in raw:
            first = routing.standard_shortest_path(raw, a, b)
            second = routing.standard_shortest_path(overlaid, a, b)
            assert first.nodes == second.nodes
            assert first.distance == second.distance


@pytest.mark.parametrize("planner", [routing.shortest_accessible_path, routing.wheelchair_optimal_path])
def test_raw_clinic_still_reports_indeterminate(planner):
    raw = map_graph.load_indoor_map(BASELINE)
    assert routing.standard_shortest_path(raw, "L1_v393", "L1_v420").distance == pytest.approx(53.92420413853376)
    with pytest.raises(routing.IndeterminateAccessibilityError):
        planner(raw, "L1_v393", "L1_v420")


def test_scenario_one_avoids_synthetic_barrier_on_original_topology():
    graph = map_graph.load_indoor_map(BASELINE, overlay=OVERLAY)
    geometric = routing.standard_shortest_path(graph, "L1_v393", "L1_v420")
    accessible = routing.shortest_accessible_path(graph, "L1_v393", "L1_v420")
    assert geometric.nodes == ["L1_v393", "L1_v420"]
    assert geometric.distance == pytest.approx(53.92420413853376)
    assert geometric.violating_edge_count == 1
    assert "marked wheelchair-inaccessible" in geometric.accessibility_issues[0]
    assert accessible.nodes == [f"L1_v{i}" for i in (393, 394, 396, 416, 421, 423, 417, 420)]
    assert accessible.distance == pytest.approx(54.266831741749)
    assert accessible.accessibility_issues == ()
    assert accessible.unknown_attribute_count == 0


def test_scenario_two_uses_existing_distance_dependent_rough_surface_penalty():
    graph = map_graph.load_indoor_map(BASELINE, overlay=OVERLAY)
    accessible = routing.shortest_accessible_path(graph, "L1_v401", "L1_v420")
    optimal = routing.wheelchair_optimal_path(graph, "L1_v401", "L1_v420")
    assert accessible.nodes == [f"L1_v{i}" for i in (401, 399, 416, 421, 423, 417, 420)]
    assert accessible.distance == pytest.approx(41.91229184917517)
    assert accessible.generalized_cost == pytest.approx(45.38281339961175)
    assert accessible.cost_breakdown.surface_penalty == pytest.approx(3.470521550436575)
    assert accessible.cost_breakdown.slope_penalty == 0
    assert accessible.cost_breakdown.door_penalty == 0
    assert accessible.cost_breakdown.other_penalty == 0
    assert optimal.nodes == ["L1_v401", "L1_v420"]
    assert optimal.distance == pytest.approx(43.99766826761262)
    assert optimal.generalized_cost == pytest.approx(43.99766826761262)
    assert optimal.distance > accessible.distance
    assert optimal.generalized_cost < accessible.generalized_cost


def test_overlay_application_does_not_modify_any_profile_or_routing_parameter():
    before = deepcopy({name: (profile.max_slope, profile.min_door_width,
                             profile.comfortable_door_width, profile.comfortable_slope,
                             dict(profile.weights), dict(profile.surface_factors),
                             profile.unknown_surface_factor, profile.unknown_data_policy,
                             profile.untraversable_surfaces)
                       for name, profile in routing.PROTOTYPE_PROFILES.items()})
    graph = map_graph.load_indoor_map(BASELINE, overlay=OVERLAY)
    for name, profile in routing.PROTOTYPE_PROFILES.items():
        routing.wheelchair_optimal_path(graph, "L1_v401", "L1_v420", profile)
        assert before[name] == (profile.max_slope, profile.min_door_width,
                                profile.comfortable_door_width, profile.comfortable_slope,
                                dict(profile.weights), dict(profile.surface_factors),
                                profile.unknown_surface_factor, profile.unknown_data_policy,
                                profile.untraversable_surfaces)


@pytest.mark.parametrize("problem", [
    "root", "missing_lists", "bad_list", "bad_entry", "unknown_node", "unknown_edge",
    "duplicate_node", "duplicate_edge", "distance", "coordinate", "missing_provenance",
    "extra_provenance", "external_source", "dated", "bad_bool", "bad_slope",
    "bad_surface", "unknown_value", "door_not_applicable", "bad_metadata",
])
def test_overlay_rejects_malformed_references_values_and_provenance(tmp_path, problem):
    overlay = small_overlay()
    node, edge = overlay["nodes"][0], overlay["edges"][0]
    if problem == "root":
        overlay = []
    elif problem == "missing_lists":
        del overlay["nodes"]
    elif problem == "bad_list":
        overlay["edges"] = {}
    elif problem == "bad_entry":
        overlay["edges"] = [None]
    elif problem == "unknown_node":
        node["id"] = "nonexistent"
    elif problem == "unknown_edge":
        edge["target"] = "L1_v398"
    elif problem == "duplicate_node":
        overlay["nodes"].append(deepcopy(node))
    elif problem == "duplicate_edge":
        overlay["edges"].append(dict(deepcopy(edge), source=edge["target"], target=edge["source"]))
    elif problem in {"distance", "coordinate"}:
        item, field = (edge, "distance") if problem == "distance" else (node, "x")
        item[field] = 1
        item["attribute_provenance"][field] = dict(SYNTHETIC)
    elif problem == "missing_provenance":
        edge["attribute_provenance"] = {}
    elif problem == "extra_provenance":
        edge["attribute_provenance"]["surface"] = dict(SYNTHETIC)
    elif problem == "external_source":
        edge["attribute_provenance"]["wheelchair_accessible"]["source"] = "external_simulation"
    elif problem == "dated":
        node["attribute_provenance"]["wheelchair_accessible"]["collected_at"] = "2026-10-07"
    elif problem == "bad_bool":
        edge["wheelchair_accessible"] = "true"
    elif problem in {"bad_slope", "bad_surface", "unknown_value", "door_not_applicable"}:
        field, value = {"bad_slope": ("slope", -0.1), "bad_surface": ("surface", "invented"),
                        "unknown_value": ("slope", "unknown"),
                        "door_not_applicable": ("door_width", 1.0)}[problem]
        edge[field] = value
        edge["attribute_provenance"][field] = dict(SYNTHETIC)
    elif problem == "bad_metadata":
        edge["attribute_provenance"]["wheelchair_accessible"]["confidence"] = "certain"
    with pytest.raises(map_graph.MapFormatError):
        load_overlay_document(tmp_path, overlay)


@pytest.mark.parametrize("location", ["node", "edge"])
def test_overlay_refuses_to_overwrite_known_baseline_data(tmp_path, location):
    document = json.loads(BASELINE.read_text())
    original = (next(n for n in document["nodes"] if n["id"] == "L1_v393")
                if location == "node" else
                next(e for e in document["edges"] if e["source"] == "L1_v393" and e["target"] == "L1_v394"))
    original["wheelchair_accessible"] = False
    path = tmp_path / "known.json"
    path.write_text(json.dumps(document))
    overlay_path = tmp_path / "overlay.json"
    overlay_path.write_text(json.dumps(small_overlay()))
    with pytest.raises(map_graph.MapFormatError, match="known|conflict"):
        map_graph.load_indoor_map(path, overlay=overlay_path)


def test_overlay_can_fill_unknown_values_with_null_baseline_provenance(tmp_path):
    document = json.loads(BASELINE.read_text())
    edge = next(e for e in document["edges"] if e["source"] == "L1_v393" and e["target"] == "L1_v394")
    edge["attribute_provenance"] = None
    path = tmp_path / "null_sidecar.json"
    path.write_text(json.dumps(document))
    overlay_path = tmp_path / "overlay.json"
    overlay_path.write_text(json.dumps(small_overlay()))
    assert map_graph.load_indoor_map(path).edges["L1_v393", "L1_v394"]["wheelchair_accessible"] == "unknown"
    graph = map_graph.load_indoor_map(path, overlay=overlay_path)
    assert graph.edges["L1_v393", "L1_v394"]["wheelchair_accessible"] is True
    assert graph.edges["L1_v393", "L1_v394"]["attribute_provenance"]["wheelchair_accessible"].source == "synthetic_scenario"


def test_overlay_uses_existing_case_insensitive_doorway_semantics(tmp_path):
    document = json.loads(BASELINE.read_text())
    edge = next(e for e in document["edges"] if e["source"] == "L1_v393" and e["target"] == "L1_v420")
    edge["kind"] = "Doorway"
    del edge["door_width"]
    path = tmp_path / "mixed_case_kind.json"
    path.write_text(json.dumps(document))
    overlay = {"name": "Synthetic door fixture", "description": "Invented width for parser regression only.",
               "nodes": [], "edges": [{"source": "L1_v393", "target": "L1_v420", "door_width": 1.0,
                                         "attribute_provenance": {"door_width": dict(SYNTHETIC)}}]}
    overlay_path = tmp_path / "overlay.json"
    overlay_path.write_text(json.dumps(overlay))
    assert map_graph.load_indoor_map(path).edges["L1_v393", "L1_v420"]["door_width"] == "unknown"
    graph = map_graph.load_indoor_map(path, overlay=overlay_path)
    assert graph.edges["L1_v393", "L1_v420"]["door_width"] == 1.0
    assert graph.edges["L1_v393", "L1_v420"]["wheelchair_accessible"] == "unknown"


@pytest.mark.parametrize("problem", ["node_flag", "missing_node_id", "bad_edge", "omitted_legacy_node_flag"])
def test_overlay_cannot_repair_invalid_baseline_or_overwrite_legacy_node_default(tmp_path, problem):
    document = json.loads(BASELINE.read_text())
    node = next(n for n in document["nodes"] if n["id"] == "L1_v393")
    if problem == "node_flag":
        node["wheelchair_accessible"] = None
    elif problem == "missing_node_id":
        del node["id"]
    elif problem == "bad_edge":
        document["edges"][0] = None
    else:
        del node["wheelchair_accessible"]
    path = tmp_path / "baseline.json"
    path.write_text(json.dumps(document))
    overlay_path = tmp_path / "overlay.json"
    overlay_path.write_text(json.dumps(small_overlay()))
    with pytest.raises(map_graph.MapFormatError):
        map_graph.load_indoor_map(path, overlay=overlay_path)


def test_overlay_rejects_invalid_json(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text("{")
    with pytest.raises(map_graph.MapFormatError, match="JSON"):
        map_graph.load_indoor_map(BASELINE, overlay=path)


def test_new_synthetic_source_cannot_be_imported_as_real_observations(tmp_path):
    from wheelchair_navigation.real_map_import import build_map
    fixtures = Path(__file__).parent / "fixtures"
    with (fixtures / "v06_synthetic_test_fixture_observations.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["data_source"] = "synthetic_scenario"
    path = tmp_path / "observations.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="Synthetic.*real_observations"):
        build_map(fixtures / "v06_synthetic_test_fixture_nodes.csv", path,
                  name="not real evidence", dataset_type="real_observations")


def test_dataset_audit_identifies_synthetic_overlay_not_real_evidence():
    from wheelchair_navigation.dataset_audit import audit_dataset
    graph = map_graph.load_indoor_map(BASELINE, overlay=OVERLAY)
    report = audit_dataset(graph)
    assert report["unknown_availability_nodes"] == 8
    assert report["unknown_availability_edges"] == 8
    assert report["source_counts"]["synthetic_scenario"] == 41
    assert any("overlay" in warning.lower() and "synthetic_scenario" in warning
               for warning in report["warnings"])


@pytest.mark.parametrize("with_overlay", [False, True])
def test_cli_explicitly_distinguishes_raw_and_synthetic_layers(tmp_path, capsys, with_overlay):
    args = ["--map", str(BASELINE), "--start", "L1_v401", "--destination", "L1_v420",
            "--output", str(tmp_path / "routes.png")]
    if with_overlay:
        args += ["--overlay", str(OVERLAY)]
    assert main(args) == 0
    output = capsys.readouterr().out
    if with_overlay:
        assert "synthetic_scenario" in output
        assert "not real accessibility evidence" in output
        assert "Wheelchair-optimal route (43.9977 m)" in output
    else:
        assert "Raw Open-RMF Clinic" in output
        assert "Wheelchair-optimal route: indeterminate" in output
