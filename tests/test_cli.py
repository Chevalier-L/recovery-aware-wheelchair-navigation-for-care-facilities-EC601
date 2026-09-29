from wheelchair_navigation.cli import main


def test_cli_generates_route_summary_and_image(example_map, tmp_path, capsys):
    output = tmp_path / "route.png"

    exit_code = main(["--map", str(example_map), "--output", str(output)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Shortest route (6 m)" in captured.out
    assert "Wheelchair-accessible route (7 m)" in captured.out
    assert "Wheelchair-optimal route (11 m)" in captured.out
    assert "generalized cost: 20.5" in captured.out
    assert "Cost breakdown:" in captured.out
    assert "Unknown exposure:" in captured.out
    assert "Data coverage:" in captured.out
    assert "Provenance quality:" in captured.out
    assert "Attribute coverage:" in captured.out
    assert output.exists()
