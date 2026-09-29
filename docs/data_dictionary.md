# V0.5 manual map data dictionary

The map root is a JSON object with `nodes` and `edges` lists. `name`,
`description`, `schema_version`, and `synthetic` are optional metadata.

## Node fields

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | Required unique graph identifier. |
| `label` | string | Required human-readable plot label. |
| `x`, `y` | number | Required plotting coordinates; not localization data. |
| `wheelchair_accessible` | Boolean | Optional node availability; defaults to `true`. |

## Edge fields

| Field | Type/state | Meaning |
| --- | --- | --- |
| `source`, `target` | string | Required node identifiers. |
| `distance` | positive number | Required physical segment distance in meters. |
| `wheelchair_accessible` | Boolean | Required explicit hard availability flag. |
| `stairs` | Boolean or `unknown` | `true` is a hard constraint. Missing/null means unknown. |
| `slope` | non-negative number or `unknown` | Segment grade as a decimal ratio. Missing/null means unknown. |
| `surface` | category or `unknown` | See surface categories below. Missing/null means unknown. |
| `door_width` | positive number, `unknown`, or `not_applicable` | Clear width in meters. |
| `automatic_door` | Boolean, `unknown`, or `not_applicable` | `false` represents a manual door. |
| `kind` | string | Optional descriptive type such as `hallway`, `doorway`, `stairs`, `ramp`, or `elevator`. |
| `note` | string | Optional author note; it does not affect routing. |
| `attribute_provenance` | object | Optional sidecar keyed by edge-attribute name; it reports origin, confidence, and dates but does not affect routing. |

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
`staff_report`, `user_report`, `literature`, `synthetic`, `inferred`, and
`unknown`. Confidence is qualitative: `high`, `medium`, `low`, or `unknown`.
It is not a probability or safety rating. Dates use ISO `YYYY-MM-DD` strings.
`verified_at` takes precedence over `collected_at` for freshness reporting.

Freshness is reporting metadata only. Known data with no effective date is
reported as `no_timestamp`; dated data is `recent` or `stale` relative to a
configurable age threshold. An old value is not automatically rejected and no
route cost changes because of source, confidence, or age.
