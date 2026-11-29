import json

import pytest

from wheelchair_navigation.evaluation import ScenarioDefinition, evaluate_scenario, load_scenarios
from wheelchair_navigation.evaluation_cli import main
from wheelchair_navigation.map_graph import load_indoor_map


def test_evaluation_rejects_identical_endpoints(assisted_care_map):
    graph = load_indoor_map(assisted_care_map)
    scenario = ScenarioDefinition("same", "Same endpoints", "entrance", "entrance", ("balanced",))

    with pytest.raises(ValueError, match="start and destination must be different"):
        evaluate_scenario(graph, scenario)


def test_evaluation_cli_reports_identical_endpoints(assisted_care_map, tmp_path, capsys):
    scenarios = tmp_path / "same-endpoints.json"
    scenarios.write_text(json.dumps({"scenarios": [{
        "id": "same", "title": "Same endpoints", "start": "entrance",
        "destination": "entrance", "profiles": ["balanced"],
    }]}), encoding="utf-8")

    assert main(["--map", str(assisted_care_map), "--scenarios", str(scenarios)]) == 1
    assert "start and destination must be different" in capsys.readouterr().out


def test_stored_scenarios_are_exactly_three_and_reproducible(
    assisted_care_map, evaluation_scenarios
):
    graph = load_indoor_map(assisted_care_map)
    scenarios = load_scenarios(evaluation_scenarios)

    first_run = [
        evaluation.optimal.nodes
        for scenario in scenarios
        for evaluation in evaluate_scenario(graph, scenario)
    ]
    second_run = [
        evaluation.optimal.nodes
        for scenario in scenarios
        for evaluation in evaluate_scenario(graph, scenario)
    ]

    assert len(scenarios) == 3
    assert [scenario.identifier for scenario in scenarios] == [
        "infeasible_shortest_path",
        "comfort_cost_tradeoff",
        "profile_sensitivity",
    ]
    assert first_run == second_run


def test_scenario_one_shortest_is_infeasible_and_accessible_route_differs(
    assisted_care_map, evaluation_scenarios
):
    graph = load_indoor_map(assisted_care_map)
    scenario = load_scenarios(evaluation_scenarios)[0]

    result = evaluate_scenario(graph, scenario)[0]

    assert result.shortest.nodes == [
        "entrance",
        "lobby",
        "stairs_landing",
        "dining_room",
    ]
    assert result.shortest_violating_edge_count == 2
    assert result.shortest_violation_reason_count == 2
    assert result.accessible_shortest.nodes != result.shortest.nodes
    assert result.optimal.unknown_attribute_count == 2
    assert result.optimal.unknown_edge_count == 2


def test_scenario_two_optimal_is_longer_but_lower_cost(
    assisted_care_map, evaluation_scenarios
):
    graph = load_indoor_map(assisted_care_map)
    scenario = load_scenarios(evaluation_scenarios)[1]

    result = evaluate_scenario(graph, scenario)[0]

    assert result.accessible_shortest.nodes == [
        "resident_room_a",
        "west_junction",
        "lounge_shortcut",
        "activity_room",
    ]
    assert result.optimal.nodes == [
        "resident_room_a",
        "west_junction",
        "main_junction",
        "nurse_station",
        "activity_room",
    ]
    assert result.optimal.distance > result.accessible_shortest.distance
    assert (
        result.optimal.generalized_cost
        < result.accessible_shortest.generalized_cost
    )
    assert result.detour_ratio > 1


def test_scenario_three_profiles_select_different_routes(
    assisted_care_map, evaluation_scenarios
):
    graph = load_indoor_map(assisted_care_map)
    scenario = load_scenarios(evaluation_scenarios)[2]

    slope_sensitive, door_sensitive = evaluate_scenario(graph, scenario)

    assert slope_sensitive.optimal.nodes == [
        "resident_room_b",
        "east_junction",
        "narrow_connector",
        "nurse_station",
    ]
    assert door_sensitive.optimal.nodes == [
        "resident_room_b",
        "garden_junction",
        "ramp_connector",
        "nurse_station",
    ]


def test_evaluation_cli_reports_metrics(
    assisted_care_map, evaluation_scenarios, capsys
):
    exit_code = main(
        ["--map", str(assisted_care_map), "--scenarios", str(evaluation_scenarios)]
    )

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "infeasible_shortest_path [balanced]" in output
    assert "profile_sensitivity [door_sensitive]" in output
    assert "violating edges=" in output
    assert "violation reasons=" in output
    assert "detour ratio=" in output
    assert "unknown attributes=" in output
    assert "data quality:" in output
    assert "known distance=" in output
    assert "attribute coverage:" in output
