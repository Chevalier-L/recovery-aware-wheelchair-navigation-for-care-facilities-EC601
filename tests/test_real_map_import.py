"""All observations in these tests are synthetic_test_fixture data."""

import csv
from datetime import date
from pathlib import Path

import pytest

from wheelchair_navigation.real_map_import import (
    COLLECTION_COLUMNS, NODE_COLUMNS, build_map, main, read_rows, write_map,
)
from wheelchair_navigation.map_graph import load_indoor_map
from wheelchair_navigation.dataset_audit import audit_dataset, main as audit_main
from wheelchair_navigation.routing import find_wheelchair_optimal_route

ROOT = Path(__file__).parents[1]
NODES = ROOT / "tests/fixtures/v06_synthetic_test_fixture_nodes.csv"
OBSERVATIONS = ROOT / "tests/fixtures/v06_synthetic_test_fixture_observations.csv"


def build(nodes=NODES, observations=OBSERVATIONS, dataset_type="synthetic_test_fixture"):
    return build_map(nodes, observations, name="synthetic_test_fixture", dataset_type=dataset_type)


def worksheet(tmp_path, rows, columns=COLLECTION_COLUMNS, filename="observations.csv"):
    path = tmp_path / filename
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_blank_collection_templates_parse_but_cannot_be_imported():
    assert read_rows(ROOT / "data/v06_collection_template.csv", COLLECTION_COLUMNS) == []
    assert read_rows(ROOT / "data/v06_nodes_template.csv", NODE_COLUMNS) == []
    with pytest.raises(ValueError, match="empty"):
        build(observations=ROOT / "data/v06_collection_template.csv")


def test_valid_import_preserves_values_provenance_dates_and_routing(tmp_path):
    output = tmp_path / "synthetic_test_fixture.json"
    write_map(build(), output)
    graph = load_indoor_map(output)
    assert graph.graph["synthetic"] is True
    edge = graph["b"]["c"]
    assert edge["slope"] == edge["surface"] == "unknown"
    record = edge["attribute_provenance"]["door_width"]
    assert record.value == .90
    assert record.source == "synthetic"
    assert record.confidence == "low"
    assert record.collected_at == record.verified_at == date(2026, 9, 29)
    assert "synthetic_test_fixture" in record.notes
    route = find_wheelchair_optimal_route(graph, "a", "c")
    assert route.nodes == ["a", "b", "c"]
    assert route.unknown_data_distance == 2
    assert route.data_coverage_ratio == .6


@pytest.mark.parametrize("source", [
    "manual_measurement", "facility_document", "floor_plan", "staff_report",
    "user_report", "literature", "inferred", "unknown",
])
def test_real_import_mode_with_explicitly_mock_observations(tmp_path, source):
    # Exercise real-mode parsing only; these invented observations are not real evidence.
    rows = read_rows(OBSERVATIONS, COLLECTION_COLUMNS)
    for row in rows:
        if row["data_source"] == "synthetic":
            row["data_source"] = source
    document = build(observations=worksheet(tmp_path, rows), dataset_type="real_observations")
    assert document["synthetic"] is False
    assert document["name"] == "synthetic_test_fixture"
    assert document["edges"][0]["attribute_provenance"]["distance"]["source"] == source


@pytest.mark.parametrize("source", ["synthetic", "synthetic_scenario", "external_simulation"])
def test_simulated_source_rejected_in_real_mode(tmp_path, source):
    rows = read_rows(OBSERVATIONS, COLLECTION_COLUMNS)
    for row in rows:
        row["data_source"] = "manual_measurement"
    rows[-1]["data_source"] = source

    with pytest.raises(ValueError, match="cannot be imported as real_observations"):
        build(observations=worksheet(tmp_path, rows), dataset_type="real_observations")


def test_csv_provenance_rejects_reversed_dates(tmp_path):
    rows = read_rows(OBSERVATIONS, COLLECTION_COLUMNS)
    rows[0].update(collected_at="2026-10-01", verified_at="2026-01-01")

    with pytest.raises(ValueError, match="verified_at cannot precede collected_at"):
        build(observations=worksheet(tmp_path, rows))


@pytest.mark.parametrize("collected_at,verified_at,effective_date", [
    ("", "", None),
    ("2026-09-28", "", date(2026, 9, 28)),
    ("", "2026-09-29", date(2026, 9, 29)),
    ("2026-09-28", "2026-09-28", date(2026, 9, 28)),
    ("2026-09-28", "2026-09-29", date(2026, 9, 29)),
])
def test_csv_provenance_accepts_valid_or_optional_dates(
    tmp_path, collected_at, verified_at, effective_date
):
    rows = read_rows(OBSERVATIONS, COLLECTION_COLUMNS)
    rows[0].update(collected_at=collected_at, verified_at=verified_at)
    output = tmp_path / "valid-dates.json"
    write_map(build(observations=worksheet(tmp_path, rows)), output)
    graph = load_indoor_map(output)

    assert graph["a"]["b"]["attribute_provenance"]["distance"].effective_date == effective_date


def test_synthetic_source_rejected_in_real_mode():
    with pytest.raises(ValueError, match="Synthetic observations"):
        build(dataset_type="real_observations")


@pytest.mark.parametrize("attribute,value", [
    ("distance", "0"), ("distance", "-1"), ("distance", "NaN"),
    ("distance", "inf"), ("distance", "unknown"), ("slope", "-0.01"),
    ("slope", "4%"), ("door_width", "-0.8"), ("door_width", "0"),
    ("door_width", "not_applicable"), ("stairs", "maybe"),
    ("surface", "marble"), ("surface", ""), ("wheelchair_accessible", "unknown"),
])
def test_malformed_values_rejected(tmp_path, attribute, value):
    rows = read_rows(OBSERVATIONS, COLLECTION_COLUMNS)
    next(row for row in rows if row["edge_id"] == "e2" and row["attribute"] == attribute)["value"] = value
    with pytest.raises(ValueError):
        build(observations=worksheet(tmp_path, rows))


@pytest.mark.parametrize("column,value", [
    ("source", "missing"), ("confidence", "certain"),
    ("data_source", "guess"), ("data_source", ""),
    ("collected_at", "2026-02-30"), ("collected_at", "20260929"),
    ("verified_at", "2025-01-01"), ("attribute", "corridor_width"),
])
def test_malformed_metadata_or_references_rejected(tmp_path, column, value):
    rows = read_rows(OBSERVATIONS, COLLECTION_COLUMNS)
    rows[0][column] = value
    with pytest.raises(ValueError):
        build(observations=worksheet(tmp_path, rows))


def test_duplicate_missing_rows_and_parallel_edges_rejected(tmp_path):
    rows = read_rows(OBSERVATIONS, COLLECTION_COLUMNS)
    for invalid in (rows + [rows[0]], rows[1:], rows + [dict(row, edge_id="e3") for row in rows[:7]]):
        with pytest.raises(ValueError):
            build(observations=worksheet(tmp_path, invalid))


def test_bad_nodes_and_csv_shape_rejected(tmp_path):
    rows = read_rows(NODES, NODE_COLUMNS)
    for invalid in (rows + [rows[0]], [dict(rows[0], x="NaN")]):
        with pytest.raises(ValueError):
            build(nodes=worksheet(tmp_path, invalid, NODE_COLUMNS, "nodes.csv"))
    path = tmp_path / "bad.csv"
    path.write_text("wrong,header\na,b\n")
    with pytest.raises(ValueError, match="columns"):
        read_rows(path, COLLECTION_COLUMNS)
    path.write_text(",".join(COLLECTION_COLUMNS) + "\na,b\n")
    with pytest.raises(ValueError, match="CSV cells"):
        read_rows(path, COLLECTION_COLUMNS)


def test_generation_is_deterministic_and_refuses_overwrite(tmp_path):
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    rows = read_rows(OBSERVATIONS, COLLECTION_COLUMNS)
    write_map(build(), first)
    write_map(build(observations=worksheet(tmp_path, list(reversed(rows)))), second)
    assert first.read_bytes() == second.read_bytes()
    with pytest.raises(FileExistsError):
        write_map(build(), first)


def test_audit_metrics_and_read_only_cli(tmp_path, capsys):
    output = tmp_path / "synthetic_test_fixture.json"
    assert main(["--nodes", str(NODES), "--observations", str(OBSERVATIONS),
                 "--output", str(output), "--name", "synthetic_test_fixture",
                 "--dataset-type", "synthetic_test_fixture"]) == 0
    report = audit_dataset(load_indoor_map(output))
    assert (report["nodes"], report["edges"]) == (3, 2)
    assert report["complete_edge_ratio"] == .5
    assert report["unknown_attribute_count"] == 2
    assert report["known_data_distance"] == 3
    assert report["unknown_data_distance"] == 2
    assert report["data_coverage_ratio"] == .6
    assert report["source_counts"] == {"synthetic": 10, "unknown": 2}
    assert report["confidence_counts"] == {"low": 2, "medium": 8, "unknown": 2}
    assert report["timestamp_count"] == 9
    assert report["timestamp_coverage_ratio"] == .9
    content = output.read_bytes()
    assert audit_main([str(output)]) == 0
    assert "60.0%" in capsys.readouterr().out
    assert output.read_bytes() == content


def test_legacy_audit_and_zero_edge_denominators(example_map):
    graph = load_indoor_map(example_map)
    report = audit_dataset(graph)
    assert report["nodes"] == 9
    assert report["edges"] == 10
    assert report["timestamp_coverage_ratio"] == 0
    graph.remove_edges_from(list(graph.edges))
    report = audit_dataset(graph)
    assert report["complete_edge_ratio"] is None
    assert report["data_coverage_ratio"] is None


def test_invalid_input_does_not_create_output(tmp_path, capsys):
    output = tmp_path / "not_created.json"
    assert main(["--nodes", str(NODES), "--observations", str(OBSERVATIONS),
                 "--output", str(output), "--name", "test",
                 "--dataset-type", "real_observations"]) == 1
    assert not output.exists()
    assert "Error:" in capsys.readouterr().out
