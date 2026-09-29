"""Indoor wheelchair navigation prototype."""

from .map_graph import load_indoor_map
from .provenance import (
    CONFIDENCE_LABELS,
    DATA_SOURCE_CATEGORIES,
    DEFAULT_STALE_AFTER_DAYS,
    AttributeDataQuality,
    AttributeProvenance,
    ParameterProvenance,
    parameter_provenance_for_profile,
)
from .routing import (
    BALANCED_PROFILE,
    DEFAULT_CONFIG,
    DOOR_SENSITIVE_PROFILE,
    PROTOTYPE_PROFILES,
    SLOPE_SENSITIVE_PROFILE,
    CostBreakdown,
    MobilityProfile,
    Route,
    UnknownDataPolicy,
    WheelchairRoutingConfig,
    find_accessible_route,
    find_shortest_route,
    find_wheelchair_optimal_route,
    wheelchair_edge_cost,
)

__all__ = [
    "BALANCED_PROFILE",
    "CONFIDENCE_LABELS",
    "CostBreakdown",
    "DATA_SOURCE_CATEGORIES",
    "DEFAULT_CONFIG",
    "DEFAULT_STALE_AFTER_DAYS",
    "DOOR_SENSITIVE_PROFILE",
    "AttributeDataQuality",
    "AttributeProvenance",
    "MobilityProfile",
    "ParameterProvenance",
    "PROTOTYPE_PROFILES",
    "Route",
    "SLOPE_SENSITIVE_PROFILE",
    "UnknownDataPolicy",
    "WheelchairRoutingConfig",
    "find_accessible_route",
    "find_shortest_route",
    "find_wheelchair_optimal_route",
    "load_indoor_map",
    "parameter_provenance_for_profile",
    "wheelchair_edge_cost",
]

__version__ = "0.5.0"
