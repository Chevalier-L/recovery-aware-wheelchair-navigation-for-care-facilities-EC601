import matplotlib.pyplot as plt

from wheelchair_navigation.map_graph import load_indoor_map
from wheelchair_navigation.routing import (
    find_accessible_route,
    find_shortest_route,
    find_wheelchair_optimal_route,
)
from wheelchair_navigation.visualization import draw_routes


def test_visualization_writes_nonempty_png(example_map, tmp_path):
    graph = load_indoor_map(example_map)
    standard = find_shortest_route(graph, "entrance", "classroom")
    accessible = find_accessible_route(graph, "entrance", "classroom")
    optimal = find_wheelchair_optimal_route(graph, "entrance", "classroom")
    output = tmp_path / "routes.png"

    figure, axes = draw_routes(
        graph, standard, accessible, output, wheelchair_route=optimal
    )

    assert output.exists()
    assert output.stat().st_size > 0
    legend_labels = [text.get_text() for text in axes.get_legend().get_texts()]
    assert any("Accessibility barrier" in label for label in legend_labels)
    assert any("Wheelchair-optimal" in label for label in legend_labels)
    plt.close(figure)
