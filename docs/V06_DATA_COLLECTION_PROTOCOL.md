# V0.6 collection protocol and import contract

This is the retained Stage A physical-collection contract, not the current
Stage B data source. Stage B uses the external simulated Open-RMF Clinic YAML
adapter; see [the pilot report](V06_PILOT_PLAN.md). That adapter can preserve
unknown wheelchair availability in JSON. The CSV importer intentionally retains
its original Boolean availability requirement and all Stage A tests.

Use `data/v06_nodes_template.csv` and `data/v06_collection_template.csv` as blank
templates. Make working copies before entering observations. The observation
worksheet uses one row per edge/attribute, avoiding seven sets of repeated
provenance columns. UTF-8 CSV headers must match the templates exactly.

## Node worksheet

`id,label,x,y` are required. IDs must be unique and non-empty; labels should be
generic public descriptions. `x,y` are finite schematic plotting coordinates,
not measured location or localization data. Record the sketch/layout method in
the collection log. These coordinates do not determine edge distances.

## Observation worksheet

Each edge needs exactly one row for each of these seven fields:

| Attribute | Value and unit | Recommended method / source | When unknown is appropriate |
| --- | --- | --- | --- |
| `distance` | Positive finite metres | Tape/wheel measurement (`manual_measurement`); permitted scaled plan (`floor_plan`); calibrated pacing (`inferred`) | Required by current routing schema; unresolved distance blocks import, never substitute zero |
| `wheelchair_accessible` | `true` or `false` | Record explicit map-level availability/exclusion assessment and basis in notes; direct observation uses `manual_measurement` with method notes, or a documented staff/facility source | Required Boolean in V0.5; unresolved flag blocks import |
| `stairs` | `true`, `false`, `unknown` | Observe the entire segment (`manual_measurement`, notes: visual observation) | Cannot inspect the segment reliably |
| `slope` | Non-negative rise/run ratio, e.g. 0.04 for 4% | Rise/run or approximate inclinometer (`manual_measurement`); notes include tool/calibration | No credible measurement; a flat-looking corridor does not justify zero |
| `surface` | Existing category or `unknown` | Visual observation (`manual_measurement`, notes: visual classification); qualify subjectivity | Unseen, mixed, or unclassifiable; split mixed segments where practical |
| `door_width` | Positive clear-opening metres, `unknown`, or `not_applicable` | Tape measure opening (`manual_measurement`) | Door exists but was not measured; use `not_applicable` only where no door applies |
| `automatic_door` | `true`, `false`, `unknown`, or `not_applicable` | Observe normal door operation (`manual_measurement`, method in notes) | Operation cannot be confirmed; `not_applicable` only without a door |

`wheelchair_accessible` is the existing availability gate, not a certification
that every user can traverse the edge. `true` records no separate explicit
exclusion under the documented assessment; stairs, slope, width, surface, and
unknown policy still apply independently. Never infer `true` from missing data.
Retain unresolved rows in the worksheet and resolve this required flag before
import; the importer does not silently omit segments or choose a Boolean.

The current source vocabulary has no separate direct-observation category.
Use `manual_measurement` for direct visual inspection with an explicit method
note; its audit count therefore includes such inspections as well as instrument
measurements. The collection log should distinguish their effort.

Surface categories: `smooth`, `easy`, `low_pile_carpet`, `moderate`, `rough`,
`difficult`, `untraversable`. Their existing cost factors remain prototype
assumptions. Category assignment requires notes; no new numerical cutoffs are
introduced here.

## Other columns and metadata

- Required on every row: `edge_id,source,target,kind,attribute,value,data_source,confidence`.
  Endpoints must occur in the node CSV and remain identical across an edge's rows.
- `kind`: `hallway`, `doorway`, `stairs`, `ramp`, or `elevator`. Record only observed
  features. This field is descriptive and does not replace `stairs` observations.
- `data_source`: `manual_measurement`, `facility_document`, `floor_plan`,
  `staff_report`, `user_report`, `literature`, `synthetic`, `inferred`, `unknown`.
  The shared provenance model also supports `external_simulation` for the
  separate YAML adapter; do not label simulated values as real observations.
  The separate prototype JSON overlay uses `synthetic_scenario` with no
  measurement timestamps. Both `synthetic` and `synthetic_scenario` are rejected
  for real-observation imports. Literature cannot establish
  a particular building measurement without a site-specific basis.
- `confidence`: `high`, `medium`, `low`, `unknown`. High: repeatable direct
  observation/measurement with method recorded; medium: approximate but supported;
  low: substantial uncertainty; unknown: no basis to judge. These are qualitative
  rules, not probabilities; source alone does not assign confidence.
- Optional `collected_at,verified_at`: actual ISO dates `YYYY-MM-DD`, left blank if
  unavailable. Never prefill today's date. Verification cannot precede collection.
  Dates belong to each attribute, even when several observations share a date.
- Optional `notes`: record method/instrument, approximation, report/document
  reference, difficulty, or why a value is unknown. Strongly recommended for every
  known value; quote CSV cells containing commas.

Corridor/route width, turning space, ramp/elevator presence, directional
limitations, and collection effort may be recorded in notes/logs. They are not
new routing factors. Do not substitute corridor width for doorway width. The
graph is undirected: use only segments suitable for that representation and
document one-way or slope-direction limitations. No multi-floor links.

## Precision and unknowns

Keep the precision the method supports (e.g. `0.87` m for a tape reading).
Paced/plan estimates should be rounded and labeled approximate. For an
inclinometer angle theta, grade is `abs(tan(theta))` with the tool's angle units
handled correctly; do not enter degrees or whole percentages into `slope`.
If that conversion/method is uncertain, use `unknown`.

Blank accessibility values are rejected to catch unfinished forms. Enter
`unknown` explicitly. Door `not_applicable` is rejected on a `doorway` edge.
Every attribute row still has source/confidence even if both are `unknown`.
Known values with missing provenance remain visible as source `unknown`.

## Example: mock data only

```csv
edge_id,source,target,kind,attribute,value,data_source,confidence,collected_at,verified_at,notes
e2,b,c,doorway,door_width,0.90,synthetic,low,2026-09-29,2026-09-29,synthetic_test_fixture: invented width and verification
```

This is one of seven rows required for an edge, not an actual measurement.
Runnable mock CSVs are under `tests/fixtures/v06_synthetic_test_fixture_*.csv`.

## Import and audit

```bash
source .venv/bin/activate
python -m wheelchair_navigation.real_map_import \
  --nodes tests/fixtures/v06_synthetic_test_fixture_nodes.csv \
  --observations tests/fixtures/v06_synthetic_test_fixture_observations.csv \
  --dataset-type synthetic_test_fixture --name synthetic_test_fixture \
  --output /tmp/v06_synthetic_test_fixture.json
python -m wheelchair_navigation.dataset_audit /tmp/v06_synthetic_test_fixture.json
```

Use a fresh output filename; existing files are never overwritten. Real import
uses the same command with actual worksheets, `--dataset-type real_observations`,
a public area alias, and e.g. `data/real_environment_pilot.json`, only in Stage B.
The explicit dataset type is a collector declaration, not proof of authenticity.

Importer validates all input before opening output. It rejects missing rows,
bad numbers (including NaN/infinity), invalid metadata, duplicate node IDs,
self-loops, conflicting endpoints, and duplicate undirected edges. The output
retains notes and per-attribute timestamps; sorting is deterministic with no
generated current timestamp. Existing V0.5 JSON schema and loader are reused.

## Audit denominators

The audit is read-only. Each undirected edge counts once across all components.
For Boolean-availability maps, complete-edge percentage checks the five V0.5 fields:
stairs, slope, surface, door width, door operation. Any unknown makes an edge
incomplete. Unknown-distance exposure sums those edge lengths once each;
known-distance coverage is the complement divided by total edge length.
This is a dataset measure, not distance on a particular selected route.
For V0.6 JSON external imports, an explicit unknown availability flag also makes
an edge incomplete and contributes one unknown attribute. Unknown nodes are
counted separately; edge-distance coverage is not a certification of node safety.

Source/confidence breakdown counts all seven applicable fields per edge,
including distance and availability, excluding `not_applicable` values.
Timestamp coverage counts known applicable values with a verification or
collection date, divided by all known applicable values. Unknown values with
dates do not become known. No-edge/zero denominators report `n/a`.

Warnings identify synthetic data, unknown values/sources, missing dates,
low confidence, and disconnected components. This is not a certified
accessibility audit or safety score. Approximate measurements and real-data
testing do not validate prototype weights or replace direct user validation.
