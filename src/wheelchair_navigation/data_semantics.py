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

    unknowns = tuple(
        name
        for name in ACCESSIBILITY_ATTRIBUTES
        if attribute_state(attributes, name) == UNKNOWN
    )
    # Legacy completeness is unchanged; only an explicit unknown availability
    # adds this new exposure dimension (missing legacy flags are not redefined).
    if attributes.get("wheelchair_accessible") == UNKNOWN:
        unknowns += ("wheelchair_accessible",)
    return unknowns
