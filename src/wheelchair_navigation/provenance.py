"""Static provenance records for routing parameters and map attributes."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Any

from .data_semantics import (
    ACCESSIBILITY_ATTRIBUTES,
    KNOWN,
    NOT_APPLICABLE,
    UNKNOWN,
    attribute_state,
)


PARAMETER_SOURCE_TYPES = frozenset(
    {
        "literature",
        "accessibility_guidance",
        "engineering_assumption",
        "synthetic_scenario",
        "user_preference",
        "future_user_validation",
    }
)

EVIDENCE_STATUSES = frozenset(
    {
        "evidence_supported_concept",
        "externally_sourced_value",
        "prototype_assumption",
        "unvalidated_preference",
        "pending_validation",
    }
)

DATA_SOURCE_CATEGORIES = frozenset(
    {
        "manual_measurement",
        "facility_document",
        "floor_plan",
        "staff_report",
        "user_report",
        "literature",
        "synthetic",
        "inferred",
        "external_simulation",
        "synthetic_scenario",
        "unknown",
    }
)

CONFIDENCE_LABELS = frozenset({"high", "medium", "low", "unknown"})
PROVENANCE_ATTRIBUTES = (
    "distance",
    "wheelchair_accessible",
    *ACCESSIBILITY_ATTRIBUTES,
)
DEFAULT_STALE_AFTER_DAYS = 180


@dataclass(frozen=True)
class ParameterProvenance:
    """Trace one exact routing value to its prototype origin."""

    name: str
    value: object
    unit: str
    source_type: str
    source_reference: str
    evidence_status: str
    notes: str = ""

    def __post_init__(self) -> None:
        if self.source_type not in PARAMETER_SOURCE_TYPES:
            raise ValueError(f"Unsupported parameter source type: {self.source_type}")
        if self.evidence_status not in EVIDENCE_STATUSES:
            raise ValueError(f"Unsupported evidence status: {self.evidence_status}")


@dataclass(frozen=True)
class AttributeProvenance:
    """Provenance attached to one normalized edge-attribute value."""

    attribute: str
    value: object
    state: str
    source: str = "unknown"
    collected_at: date | None = None
    verified_at: date | None = None
    confidence: str = "unknown"
    notes: str = ""

    def __post_init__(self) -> None:
        if (
            self.collected_at is not None
            and self.verified_at is not None
            and self.verified_at < self.collected_at
        ):
            raise ValueError(f"{self.attribute}: verified_at cannot precede collected_at")

    @property
    def effective_date(self) -> date | None:
        """Prefer the most recent verification date over collection date."""

        return self.verified_at or self.collected_at

    def freshness(
        self,
        *,
        as_of: date | None = None,
        stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
    ) -> str | None:
        """Return ``recent``, ``stale``, or ``no_timestamp`` for known data.

        Unknown and not-applicable values return ``None`` because freshness
        does not turn an unknown value into known data.
        """

        if stale_after_days < 0:
            raise ValueError("stale_after_days must be non-negative")
        if self.state != KNOWN:
            return None
        timestamp = self.effective_date
        if timestamp is None:
            return "no_timestamp"
        reference_date = as_of or date.today()
        return "stale" if (reference_date - timestamp).days > stale_after_days else "recent"


@dataclass(frozen=True)
class AttributeDataQuality:
    """Counts describing one accessibility attribute along a route."""

    attribute: str
    known_count: int
    unknown_count: int
    not_applicable_count: int
    source_counts: tuple[tuple[str, int], ...] = ()

    @property
    def relevant_count(self) -> int:
        return self.known_count + self.unknown_count

    @property
    def coverage_ratio(self) -> float:
        if self.relevant_count == 0:
            return 1.0
        return self.known_count / self.relevant_count


def _parse_optional_date(value: Any, field_name: str) -> date | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be an ISO date string or null")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format") from exc


def _provenance_state(attributes: Mapping[str, Any], name: str) -> str:
    if name in ACCESSIBILITY_ATTRIBUTES or name == "wheelchair_accessible":
        return attribute_state(attributes, name)
    return KNOWN


def build_attribute_provenance(
    attributes: Mapping[str, Any],
    metadata: Mapping[str, Any] | None,
) -> Mapping[str, AttributeProvenance]:
    """Normalize a sidecar for supplied edge fields or node availability."""

    if metadata is None:
        metadata = {}
    if not isinstance(metadata, Mapping):
        raise ValueError("attribute_provenance must be an object")

    unsupported_attributes = set(metadata).difference(PROVENANCE_ATTRIBUTES)
    if unsupported_attributes:
        names = ", ".join(sorted(str(name) for name in unsupported_attributes))
        raise ValueError(f"unsupported provenance attribute(s): {names}")

    records: dict[str, AttributeProvenance] = {}
    allowed_fields = {
        "source",
        "collected_at",
        "verified_at",
        "confidence",
        "notes",
    }
    for name in PROVENANCE_ATTRIBUTES:
        if name not in attributes:
            continue
        raw_record = metadata.get(name, {})
        if not isinstance(raw_record, Mapping):
            raise ValueError(f"provenance for {name} must be an object")
        unsupported_fields = set(raw_record).difference(allowed_fields)
        if unsupported_fields:
            names = ", ".join(sorted(str(field) for field in unsupported_fields))
            raise ValueError(f"unsupported provenance field(s) for {name}: {names}")

        source = str(raw_record.get("source", "unknown")).lower()
        if source not in DATA_SOURCE_CATEGORIES:
            raise ValueError(f"unsupported provenance source for {name}: {source}")
        confidence = str(raw_record.get("confidence", "unknown")).lower()
        if confidence not in CONFIDENCE_LABELS:
            raise ValueError(
                f"unsupported provenance confidence for {name}: {confidence}"
            )
        notes = raw_record.get("notes", "")
        if not isinstance(notes, str):
            raise ValueError(f"provenance notes for {name} must be a string")

        records[name] = AttributeProvenance(
            attribute=name,
            value=attributes[name],
            state=_provenance_state(attributes, name),
            source=source,
            collected_at=_parse_optional_date(
                raw_record.get("collected_at"), f"{name}.collected_at"
            ),
            verified_at=_parse_optional_date(
                raw_record.get("verified_at"), f"{name}.verified_at"
            ),
            confidence=confidence,
            notes=notes,
        )
    return MappingProxyType(records)


def edge_attribute_provenance(
    edge: Mapping[str, Any], name: str
) -> AttributeProvenance:
    """Return parsed metadata, or an explicit unknown-provenance default."""

    stored = edge.get("attribute_provenance")
    if isinstance(stored, Mapping):
        record = stored.get(name)
        if isinstance(record, AttributeProvenance):
            return record
    return AttributeProvenance(
        attribute=name,
        value=edge.get(name, UNKNOWN),
        state=_provenance_state(edge, name),
    )


def parameter_provenance_for_profile(profile: Any) -> tuple[ParameterProvenance, ...]:
    """Return provenance for every value used by one mobility profile."""

    profile_reference = "src/wheelchair_navigation/routing.py (V0.3 configuration)"
    concept_reference = "docs/V04_LITERATURE_VS_MODEL.md"
    records = [
        ParameterProvenance(
            name=f"{profile.name}.max_slope",
            value=profile.max_slope,
            unit="grade ratio",
            source_type="engineering_assumption",
            source_reference=profile_reference,
            evidence_status="prototype_assumption",
            notes=f"Slope matters ({concept_reference}); this threshold is not universally validated.",
        ),
        ParameterProvenance(
            name=f"{profile.name}.min_door_width",
            value=profile.min_door_width,
            unit="m",
            source_type="engineering_assumption",
            source_reference=profile_reference,
            evidence_status="prototype_assumption",
            notes=f"Door width matters ({concept_reference}); this cutoff is a prototype value.",
        ),
        ParameterProvenance(
            name=f"{profile.name}.comfortable_slope",
            value=profile.comfortable_slope,
            unit="grade ratio",
            source_type="synthetic_scenario",
            source_reference=profile_reference,
            evidence_status="unvalidated_preference",
            notes="Soft-cost threshold chosen for interpretable scenario behavior.",
        ),
        ParameterProvenance(
            name=f"{profile.name}.comfortable_door_width",
            value=profile.comfortable_door_width,
            unit="m",
            source_type="synthetic_scenario",
            source_reference=profile_reference,
            evidence_status="unvalidated_preference",
            notes="Soft-cost threshold chosen for interpretable scenario behavior.",
        ),
        ParameterProvenance(
            name=f"{profile.name}.unknown_surface_factor",
            value=profile.unknown_surface_factor,
            unit="cost per m before surface weight",
            source_type="engineering_assumption",
            source_reference=profile_reference,
            evidence_status="prototype_assumption",
            notes="Makes unknown surface distinct from smooth without claiming risk probability.",
        ),
        ParameterProvenance(
            name=f"{profile.name}.unknown_data_policy",
            value=profile.unknown_data_policy.value,
            unit="category",
            source_type="engineering_assumption",
            source_reference=profile_reference,
            evidence_status="pending_validation",
            notes="Literature supports exposing uncertainty but not this exact policy.",
        ),
        ParameterProvenance(
            name=f"{profile.name}.untraversable_surfaces",
            value=tuple(sorted(profile.untraversable_surfaces)),
            unit="surface categories",
            source_type="engineering_assumption",
            source_reference=profile_reference,
            evidence_status="prototype_assumption",
            notes="Prototype hard-constraint category set.",
        ),
    ]
    for name, value in profile.weights.items():
        records.append(
            ParameterProvenance(
                name=f"{profile.name}.weights.{name}",
                value=value,
                unit="generalized-cost coefficient",
                source_type="synthetic_scenario",
                source_reference=profile_reference,
                evidence_status="unvalidated_preference",
                notes="Exact coefficient is not validated by participant literature.",
            )
        )
    for name, value in profile.surface_factors.items():
        records.append(
            ParameterProvenance(
                name=f"{profile.name}.surface_factors.{name}",
                value=value,
                unit="cost per m before surface weight",
                source_type="synthetic_scenario",
                source_reference=profile_reference,
                evidence_status="prototype_assumption",
                notes="Distance-scaled factor retained from V0.3; exact value is unvalidated.",
            )
        )
    return tuple(records)
