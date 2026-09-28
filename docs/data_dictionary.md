# V0.3 manual map data dictionary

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
