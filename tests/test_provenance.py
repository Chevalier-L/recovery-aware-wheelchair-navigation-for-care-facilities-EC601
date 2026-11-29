import json
from datetime import date

import pytest

from wheelchair_navigation.data_semantics import KNOWN, UNKNOWN
from wheelchair_navigation.map_graph import MapFormatError, load_indoor_map
from wheelchair_navigation.provenance import AttributeProvenance, parameter_provenance_for_profile
from wheelchair_navigation.routing import (
    BALANCED_PROFILE,
    evaluate_route,
    find_wheelchair_optimal_route,
)


def _map_with_edges(edges):
    node_ids = sorted(
        {str(edge["source"]) for edge in edges}
        | {str(edge["target"]) for edge in edges}
    )
    return {
        "nodes": [
            {"id": node_id, "label": node_id.upper(), "x": index, "y": 0}
            for index, node_id in enumerate(node_ids)
        ],
        "edges": edges,
    }


def _edge(source, target, distance, **overrides):
    edge = {
        "source": source,
        "target": target,
        "distance": distance,
        "wheelchair_accessible": True,
        "stairs": False,
        "slope": 0,
        "surface": "smooth",
        "door_width": "not_applicable",
        "automatic_door": "not_applicable",
    }
    edge.update(overrides)
    return edge


def _write_map(tmp_path, name, data):
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_map_loads_attribute_provenance(assisted_care_map):
    graph = load_indoor_map(assisted_care_map)
    record = graph["entrance"]["lobby"]["attribute_provenance"]["door_width"]

    assert record.value == 1.10
    assert record.state == KNOWN
    assert record.source == "synthetic"
    assert record.confidence == "medium"
    assert record.collected_at == date(2026, 9, 28)


def test_legacy_map_without_provenance_still_loads(example_map):
    graph = load_indoor_map(example_map)
    record = graph["entrance"]["lobby"]["attribute_provenance"]["slope"]

    assert record.value == 0.0
    assert record.state == KNOWN
    assert record.source == UNKNOWN
    assert record.confidence == UNKNOWN
    assert record.effective_date is None


@pytest.mark.parametrize("location", ["edge", "node"])
def test_json_provenance_rejects_reversed_dates(tmp_path, location):
    data = _map_with_edges([_edge("a", "b", 1)])
    item = data["edges"][0] if location == "edge" else data["nodes"][0]
    attribute = "slope" if location == "edge" else "wheelchair_accessible"
    item["attribute_provenance"] = {attribute: {
        "collected_at": "2026-10-01", "verified_at": "2026-01-01",
    }}

    with pytest.raises(MapFormatError, match="verified_at cannot precede collected_at"):
        load_indoor_map(_write_map(tmp_path, "reversed-dates.json", data))


@pytest.mark.parametrize("collected_at,verified_at,effective_date", [
    (None, None, None),
    ("2026-09-28", None, date(2026, 9, 28)),
    (None, "2026-09-29", date(2026, 9, 29)),
    ("2026-09-28", "2026-09-28", date(2026, 9, 28)),
    ("2026-09-28", "2026-09-29", date(2026, 9, 29)),
])
def test_json_provenance_accepts_valid_or_optional_dates(
    tmp_path, collected_at, verified_at, effective_date
):
    data = _map_with_edges([_edge("a", "b", 1, attribute_provenance={"slope": {
        "collected_at": collected_at, "verified_at": verified_at,
    }})])
    graph = load_indoor_map(_write_map(tmp_path, "valid-dates.json", data))

    assert graph["a"]["b"]["attribute_provenance"]["slope"].effective_date == effective_date


def test_provenance_record_rejects_reversed_dates():
    with pytest.raises(ValueError, match="verified_at cannot precede collected_at"):
        AttributeProvenance(
            attribute="slope", value=0, state=KNOWN,
            collected_at=date(2026, 10, 1), verified_at=date(2026, 1, 1),
        )


def test_unknown_accessibility_value_keeps_explicit_unknown_provenance(
    assisted_care_map,
):
    graph = load_indoor_map(assisted_care_map)
    record = graph["main_junction"]["dining_entry"]["attribute_provenance"][
        "surface"
    ]

    assert record.value == UNKNOWN
    assert record.state == UNKNOWN
    assert record.source == UNKNOWN
    assert record.confidence == UNKNOWN


def test_confidence_labels_are_parsed(assisted_care_map):
    graph = load_indoor_map(assisted_care_map)

    assert (
        graph["lobby"]["main_junction"]["attribute_provenance"][
            "slope"
        ].confidence
        == "low"
    )


def test_invalid_confidence_label_is_rejected(tmp_path):
    data = _map_with_edges(
        [
            _edge(
                "a",
                "b",
                1,
                attribute_provenance={
                    "slope": {"source": "synthetic", "confidence": "certain"}
                },
            )
        ]
    )

    with pytest.raises(MapFormatError, match="unsupported provenance confidence"):
        load_indoor_map(_write_map(tmp_path, "invalid-confidence.json", data))


def test_invalid_source_category_is_rejected(tmp_path):
    data = _map_with_edges(
        [
            _edge(
                "a",
                "b",
                1,
                attribute_provenance={
                    "slope": {"source": "guessed_somehow", "confidence": "low"}
                },
            )
        ]
    )

    with pytest.raises(MapFormatError, match="unsupported provenance source"):
        load_indoor_map(_write_map(tmp_path, "invalid-source.json", data))


def test_route_reports_known_unknown_distance_and_coverage(tmp_path):
    data = _map_with_edges(
        [
            _edge("a", "b", 3),
            _edge("b", "c", 2, surface=UNKNOWN),
        ]
    )
    graph = load_indoor_map(_write_map(tmp_path, "coverage.json", data))

    route = evaluate_route(graph, ["a", "b", "c"])

    assert route.distance == 5
    assert route.known_data_distance == 3
    assert route.unknown_data_distance == 2
    assert route.unknown_distance == 2
    assert route.data_coverage_ratio == pytest.approx(0.6)
    assert route.unknown_attribute_count == 1


def test_route_reports_stale_recent_and_undated_metadata(tmp_path):
    data = _map_with_edges(
        [
            _edge(
                "a",
                "b",
                2,
                attribute_provenance={
                    "slope": {
                        "source": "synthetic",
                        "collected_at": "2025-01-01",
                        "confidence": "low",
                    },
                    "surface": {
                        "source": "synthetic",
                        "verified_at": "2026-09-20",
                        "confidence": "medium",
                    },
                },
            )
        ]
    )
    graph = load_indoor_map(_write_map(tmp_path, "freshness.json", data))

    route = evaluate_route(
        graph,
        ["a", "b"],
        as_of=date(2026, 9, 28),
        stale_after_days=180,
    )

    assert route.stale_attribute_count == 1
    assert route.recent_attribute_count == 1
    assert route.no_timestamp_attribute_count == 1
    assert route.low_confidence_attribute_count == 1


def test_attribute_coverage_distinguishes_relevant_door_segments(tmp_path):
    data = _map_with_edges(
        [
            _edge("a", "b", 1),
            _edge(
                "b",
                "c",
                1,
                kind="doorway",
                door_width=UNKNOWN,
                automatic_door=True,
            ),
        ]
    )
    graph = load_indoor_map(_write_map(tmp_path, "door-coverage.json", data))

    route = evaluate_route(graph, ["a", "b", "c"])

    door_width = route.data_quality_for("door_width")
    assert door_width.known_count == 0
    assert door_width.unknown_count == 1
    assert door_width.not_applicable_count == 1
    assert door_width.coverage_ratio == 0


def test_provenance_metadata_does_not_change_route_selection(assisted_care_map):
    graph = load_indoor_map(assisted_care_map)
    without_provenance = graph.copy()
    for _source, _target, attributes in without_provenance.edges(data=True):
        attributes.pop("attribute_provenance", None)

    with_metadata = find_wheelchair_optimal_route(
        graph, "entrance", "dining_room", BALANCED_PROFILE
    )
    without_metadata = find_wheelchair_optimal_route(
        without_provenance, "entrance", "dining_room", BALANCED_PROFILE
    )

    assert with_metadata.nodes == without_metadata.nodes
    assert with_metadata.generalized_cost == without_metadata.generalized_cost


def test_parameter_provenance_matches_active_profile_values():
    records = {
        record.name: record
        for record in parameter_provenance_for_profile(BALANCED_PROFILE)
    }

    assert records["balanced.max_slope"].value == BALANCED_PROFILE.max_slope
    assert records["balanced.min_door_width"].value == 0.80
    assert records["balanced.weights.slope"].value == 100.0
    assert records["balanced.surface_factors.rough"].value == 0.60
    assert (
        records["balanced.weights.slope"].evidence_status
        == "unvalidated_preference"
    )
