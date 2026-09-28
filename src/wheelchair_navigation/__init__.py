"""Indoor wheelchair navigation prototype."""

from .map_graph import load_indoor_map
from .routing import (
    DEFAULT_CONFIG,
    Route,
    WheelchairRoutingConfig,
    find_accessible_route,
    find_shortest_route,
    find_wheelchair_optimal_route,
    wheelchair_edge_cost,
)

__all__ = [
    "DEFAULT_CONFIG",
    "Route",
    "WheelchairRoutingConfig",
    "find_accessible_route",
    "find_shortest_route",
    "find_wheelchair_optimal_route",
    "load_indoor_map",
    "wheelchair_edge_cost",
]

__version__ = "0.2.0"
