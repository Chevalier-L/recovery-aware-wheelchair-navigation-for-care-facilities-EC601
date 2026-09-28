"""Shared representations for accessibility data states."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

KNOWN = "known"
UNKNOWN = "unknown"
NOT_APPLICABLE = "not_applicable"

ACCESSIBILITY_ATTRIBUTES = (
    "stairs",
    "slope",
    "surface",
    "door_width",
    "automatic_door",
)


def attribute_state(attributes: Mapping[str, Any], name: str) -> str:
    """Return the explicit state of an accessibility attribute."""

    if name not in attributes or attributes[name] is None:
        return UNKNOWN

    value = attributes[name]
    if value == UNKNOWN:
        return UNKNOWN
    if value == NOT_APPLICABLE:
        return NOT_APPLICABLE
    return KNOWN


def unknown_attributes(attributes: Mapping[str, Any]) -> tuple[str, ...]:
    """List accessibility attributes whose values are unknown."""

    return tuple(
        name
        for name in ACCESSIBILITY_ATTRIBUTES
        if attribute_state(attributes, name) == UNKNOWN
    )
