# V0.5/V0.6 map data dictionary

The map root is a JSON object with `nodes` and `edges` lists. `name`,
`description`, `schema_version`, and `synthetic` are optional metadata.
V0.6 optionally retains `dataset_type` and `source_provenance` (source revision,
retrieval date, license, coordinate conversion and selected/collapsed IDs).

## Node fields

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | Required unique graph identifier. |
| `label` | string | Required human-readable plot label. |
| `x`, `y` | number | Required plotting coordinates; not localization data. |
| `wheelchair_accessible` | Boolean or explicit `unknown` | Optional node availability; legacy omission defaults to `true`. External imports explicitly preserve `unknown`. |
| `source_trace` | object | Optional source IDs/reference and parsing method; retained but not used by routing. |
| `attribute_provenance` | object | Optional sidecar for `wheelchair_accessible`; prototype overlays preserve the synthetic origin of node availability. |

## Edge fields

| Field | Type/state | Meaning |
| --- | --- | --- |
| `source`, `target` | string | Required node identifiers. |
| `distance` | positive number | Required physical segment distance in meters. |
| `wheelchair_accessible` | Boolean or explicit `unknown` | Required availability flag: `true`, `false`, and insufficient-evidence `unknown` remain distinct. |
| `stairs` | Boolean or `unknown` | `true` is a hard constraint. Missing/null means unknown. |
| `slope` | non-negative number or `unknown` | Segment grade as a decimal ratio. Missing/null means unknown. |
| `surface` | category or `unknown` | See surface categories below. Missing/null means unknown. |
| `door_width` | positive number, `unknown`, or `not_applicable` | Clear width in meters. |
| `automatic_door` | Boolean, `unknown`, or `not_applicable` | `false` represents a manual door. |
| `kind` | string | Optional descriptive type such as `hallway`, `doorway`, `stairs`, `ramp`, or `elevator`. |
| `note` | string | Optional author note; it does not affect routing. |
| `attribute_provenance` | object | Optional sidecar keyed by edge-attribute name; it reports origin, confidence, and dates but does not affect routing. |
| `source_trace` | object | Optional upstream vertex/lane chains, parsed doors, metric polyline and simplification method; reporting only. |

Supported surface categories are `smooth`, `easy`, `low_pile_carpet`,
`moderate`, `rough`, `difficult`, and `untraversable`. Paired names preserve
the older map vocabulary while supporting the V0.3 difficulty categories.

## State rules

- Ordinary Boolean, numeric, and supported category values are **known**.
- JSON `"unknown"`, JSON `null`, and omitted `stairs`/`slope`/`surface` fields
  are **unknown**.
- JSON `"not_applicable"` is **not applicable**.
- A missing door field is **not applicable** on a non-doorway edge and
  **unknown** on an edge whose `kind` is `doorway`.

Map authors should prefer explicit state strings. The loader keeps unknown and
not-applicable states distinct; it does not replace uncertainty with flat,
smooth, automatic, or unlimited-width assumptions.

For availability specifically, only Boolean or the literal string `unknown`
is accepted (not null or `not_applicable`). Unknown survives without Boolean
coercion. Geometric search remains valid; required unknown availability produces
an indeterminate wheelchair result rather than accessible/inaccessible inference.

## Optional attribute provenance

V0.5 keeps routing values in their existing flat fields. An edge may add an
`attribute_provenance` object for `distance`, `wheelchair_accessible`,
`stairs`, `slope`, `surface`, `door_width`, or `automatic_door`:

The example below is hypothetical; no real measurement or verification is
claimed by its dates or notes.

```json
"attribute_provenance": {
  "door_width": {
    "source": "manual_measurement",
    "collected_at": "2026-09-28",
    "verified_at": "2026-10-01",
    "confidence": "high",
    "notes": "Clear opening measured at the narrowest point."
  }
}
```

The value and state are derived from the flat `door_width` field, avoiding two
copies that could disagree. Missing sidecars load successfully and produce an
explicit `unknown` source, `unknown` confidence, and no timestamp.

Allowed sources are `manual_measurement`, `facility_document`, `floor_plan`,
`staff_report`, `user_report`, `literature`, `synthetic`, `synthetic_scenario`, `inferred`, `external_simulation`, and
`unknown`. Confidence is qualitative: `high`, `medium`, `low`, or `unknown`.
It is not a probability or safety rating. Dates use ISO `YYYY-MM-DD` strings.
`verified_at` takes precedence over `collected_at` for freshness reporting.

Freshness is reporting metadata only. Known data with no effective date is
reported as `no_timestamp`; dated data is `recent` or `stale` relative to a
configurable age threshold. An old value is not automatically rejected and no
route cost changes because of source, confidence, or age.

## Explicit sparse prototype overlay

`load_indoor_map(path, overlay=...)` and the route CLI's `--overlay` accept a
separate JSON object with exactly `name`, `description`, `nodes`, and `edges`.
Entries use existing node `id` or edge `source`/`target` references, flat
accessibility values, and `attribute_provenance` for exactly the supplied fields.
Node patches support availability only; edge patches support the six existing
accessibility fields, never distance, coordinates, topology, kind, or source traces.

Only unknown values can be filled. Confirmed values, legacy omitted-node
availability (`true`), and `not_applicable` fields cannot be overwritten.
Each supplied field requires `source = synthetic_scenario`; collection and
verification timestamps must be absent/null. Invalid references, duplicate
patches, malformed values, unsupported fields, and conflicting annotations fail
clearly. Both the baseline and the merged map undergo existing validation.

Application copies the document without writing either input; omitted fields
retain their original values and provenance. The loaded graph separately records
`accessibility_overlay` metadata for reporting. These synthetic values support
algorithmic tests only and are not real accessibility observations/certification.
