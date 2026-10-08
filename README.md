# Recovery-Aware Wheelchair Navigation for Care Facilities

Recovery-Aware Wheelchair Navigation for Care Facilities is for wheelchair-using
residents who can select a destination but cannot reliably propel or control a
chair for an entire trip. A resident chooses a predefined indoor destination; a
caregiver remains the secondary stakeholder rather than the continuous driver.

The intended system performs bounded point-to-point navigation on a known,
single-floor map. It stops for temporary obstacles, attempts limited
recovery/replanning when safe, and requests caregiver assistance when it cannot
continue safely, while preserving resident stop/override control.

Basic autonomous navigation is not the claimed contribution. The focus is
recovery after disruption, predictable caregiver handoff, and evaluation of
caregiver interventions alongside completion and collision metrics. The current
repository provides the tested routing and data-provenance foundation; the
simulator, navigation stack, motion control, and handoff loop remain pending.
Shared control is a future/stretch direction, not part of the current MVP.

## Project Goal

Reduce continuous caregiver driving for routine indoor trips without hiding
navigation failures: either complete the trip through bounded safe recovery or
stop and escalate with enough context for a predictable caregiver takeover.

## Current Scope

- Known indoor map
- Single floor
- Predefined destinations
- Point-to-point navigation
- Temporary-obstacle handling
- Bounded recovery/replanning
- Caregiver escalation
- Resident stop/override

## Out of Scope

- Elevators and stairs
- Outdoor navigation
- Unknown-map exploration
- Bed/wheelchair transfer
- Toileting
- Unrestricted open-world autonomy
- Shared-control driving (future/stretch)

## Current implementation foundation (V0.6 Stage B)

The current EC601 prototype turns a manually authored, single-floor indoor map
into a NetworkX graph and compares three routing decisions:

1. shortest physical-distance route, which may be inaccessible;
2. shortest route after hard accessibility constraints are applied;
3. lowest generalized-cost wheelchair route for a selected mobility profile.

Matplotlib visualizes the alternatives. Our authored maps, profiles, thresholds
and weights are synthetic prototype assumptions. V0.6 also imports independently
authored Open-RMF simulated Clinic topology. Neither dataset is a real facility
measurement, population model, accessibility certification or safety guidance.

## V0.7 — Explainable Route Comparison UI

A thin Streamlit presentation layer calls the existing loaders, planners,
route-result metrics, provenance reporting and Matplotlib visualization.
Streamlit is declared in `pyproject.toml` (`streamlit>=1.55,<2`); install only
in the project virtual environment:

```bash
cd /home/junyu/ec601/wheelchair-navigation
source .venv/bin/activate
which python
python -m pip install -e '.[test]'
python -m streamlit --version
python -m streamlit run src/wheelchair_navigation/streamlit_app.py --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
```

Open `http://localhost:8501`. Stop the local server with Ctrl+C. The command
binds only to the local interface and disables usage telemetry; no cloud
deployment or accounts are needed. Run from this checkout (the data files
are not bundled in an installed wheel).

Select a map, endpoints and existing **prototype configuration**, then submit
**Plan Route**. Equal endpoints are rejected. Planning happens only on valid
submission; changing the map clears results until resubmission.

Route Setup first shows a labeled **orientation map**: neutral markers and
topology at the original coordinates, with nearby location names, no planned
route, no costs and no accessibility recommendation. A shared display-name
helper humanizes supplied names (for example `resident_room_a` becomes
`Resident Room A`); unnamed Clinic junctions use compact IDs such as `401`,
not invented room names. Canonical IDs remain unchanged internally and in
waypoint details. Start/Destination dropdowns remain the selection mechanism;
click-to-select is deferred for V0.7. No additional dependency is needed.

- **Synthetic assisted-care:** prototype topology and accessibility values.
  Try `resident_room_a → activity_room` with `balanced`.
- **Raw Open-RMF Clinic:** external simulation geometry/topology only.
  Geometric routing works; wheelchair results remain explicitly
  **indeterminate**, not confirmed infeasible. Try `L1_v393 → L1_v420`.
- **Clinic + synthetic overlay:** the same external graph plus the separate,
  sparse `synthetic_scenario` accessibility layer, for **technical integration
  testing only**. Try `L1_v401 → L1_v420` for the generalized-cost tradeoff,
  or `L1_v393 → L1_v420` for the synthetic hard-barrier example. Unannotated
  areas stay unknown; not every endpoint pair supports wheelchair routing.

The four sections show setup, the primary result and schematic map, route
comparison, and data quality/provenance. Wheelchair-optimal is the primary
result when available; a geometric reference is not a wheelchair recommendation.
Path existence is distinct from wheelchair feasibility: a geometric path
crossing a known barrier is explicitly **not wheelchair-feasible**. Feasible
means under the prototype configuration/policy, not validated accessibility.

The UI opts into compact visualization: small numbered route markers, full
names/canonical IDs in expandable waypoint lists, faint background topology,
and legends outside the graph. Clinic uses a taller figure for its dense
topology; synthetic maps retain the wider schematic layout. Coordinates,
topology and distances are unchanged. Identical waypoint sequences share one
view. Secondary **Geometric / Accessible / Wheelchair Optimal** tabs show each
distinct alternative separately rather than overlaid. Paths already drawn
in the primary result or another tab are explicitly referenced, not redrawn;
each path has one expandable waypoint list. Unavailable routes show
**infeasible** or **indeterminate**, without an empty map. The existing metric
table remains the single route-comparison summary. Default CLI rendering is
unchanged. Constraint reasons, weighted cost components, and detailed
provenance remain available in expanders. Explanations use computed violations,
unknown exposure and distance/component differences, not invented preferences.

One presentation formatter uses two decimals for distance (metres), generalized
scores, cost components and detour ratios; one decimal percent for coverage;
three decimals for slopes (grade); and `—` for unavailable values, never zero.
Internal route calculations and stored results retain full precision.

Data quality shows known/unknown distance, completeness ratio, unknown
availability separately, low-confidence/stale counts and attribute source
summaries. Unknown-data distance counts each edge once if any of the five
accessibility fields is unknown **or edge availability is explicitly unknown**;
unknown node availability is counted separately, not added to distance.
Coverage is known-data distance / total distance, not accessibility confidence.
The 180-day stale threshold remains a reporting assumption, not
a safety or validity cutoff. Unknown means neither accessible nor inaccessible;
confirmed infeasibility and insufficient evidence are displayed separately.

Limitations: an academic, single-floor, schematic routing demo—not a surveyed
floor plan, certified accessibility tool, real-time navigator or deployment
validation. Generalized cost is a prototype weighted score, **not** metres,
time, energy, risk or safety. Synthetic annotations are not observations or
accessibility certification; the overlay does not validate user preferences
or parameter values. Routing behavior, maps, profiles, weights, thresholds and
provenance rules are unchanged. Lightweight tests exercise the real UI through
Streamlit's [headless AppTest API](https://docs.streamlit.io/develop/api-reference/app-testing)
alongside the full backend suite; they do not replace visual browser review.

## V0.6 — External simulated Clinic pilot (Stage B)

Stage B transfers the existing pipeline to the official Open-RMF Clinic World,
an **independently authored simulated clinic environment**. A pinned, untouched
YAML source is archived separately from `data/open_rmf_clinic_l1.json`. The
adapter extracts 18 nodes and 19 edges on L1, preserving natural alternatives
and metric lane distances derived from the upstream calibration. It does not
install ROS/Gazebo or implement multi-floor routing.

Without an overlay, wheelchair availability remains `unknown` on every Clinic node/edge. Geometric
shortest paths run; wheelchair-accessible/optimal results are **indeterminate**,
not successful routes and not evidence of confirmed inaccessibility. The raw
YAML and derived baseline JSON remain unchanged. Source, license,
reproduction commands, region, audit and three scenarios are in
[the pilot report](docs/V06_PILOT_PLAN.md) and
[synthetic-versus-external comparison](docs/V06_SYNTHETIC_VS_REAL.md).

```bash
source .venv/bin/activate
python -m wheelchair_navigation.dataset_audit data/open_rmf_clinic_l1.json
python -m wheelchair_navigation.cli --map data/open_rmf_clinic_l1.json \
  --start L1_v395 --destination L1_v398 --output output/clinic-topology.png
```

An explicitly selected, separate
[`synthetic_scenario` accessibility overlay](data/open_rmf_clinic_l1_prototype_overlay.json)
annotates only the 10-node/11-edge corridor core. It preserves all topology,
distances and upstream traces; the other eight nodes/eight edges remain unknown.
Every supplied value has synthetic provenance and no measurement timestamps.
It enables two algorithmic tests under the unchanged `balanced` profile:
hard-barrier avoidance (`L1_v393` → `L1_v420`) and a slightly longer,
lower-cost route (`L1_v401` → `L1_v420`) due to the existing rough-surface factor.

```bash
source .venv/bin/activate
python -m wheelchair_navigation.cli --map data/open_rmf_clinic_l1.json \
  --overlay data/open_rmf_clinic_l1_prototype_overlay.json \
  --start L1_v401 --destination L1_v420 --output output/clinic-overlay.png
```

The CLI labels the raw and overlaid layers explicitly. The overlay demonstrates
technical compatibility between external topology, our accessibility-data layer
and our existing wheelchair planner—not actual surfaces, user preferences,
weight correctness, or accessibility evidence. Real accessibility validation
requires actual facility data or direct measurements.
This does not validate real accessibility,
nursing-home deployment, facility measurement accuracy, user acceptance,
clinical safety or facility data-maintenance workflow.

### Retained Stage A collection infrastructure

Stage A provides collection worksheets, an importer, and a read-only dataset
audit. No actual building has been selected or measured, and no real pilot map
has been generated. Physical collection is an optional future pilot, not the
data source for this Stage B.
A university corridor can serve as a technical proxy; it does not validate the
assisted-care product context or replace direct user validation.

Start with [the pilot plan](docs/V06_PILOT_PLAN.md) and
[collection protocol](docs/V06_DATA_COLLECTION_PROTOCOL.md). Blank worksheets:
[nodes](data/v06_nodes_template.csv) and
[edge observations](data/v06_collection_template.csv). Use seven observation
rows per edge to keep source, confidence, dates, and method notes independent.
Unknown values remain explicit; approximate measurements retain their methods
and qualitative confidence. The Stage A CSV importer retains its Boolean
availability requirement and blocks unresolved inputs instead of guessing. The separate
Clinic YAML adapter preserves unknown availability in the shared JSON loader.

```bash
source .venv/bin/activate
python -m wheelchair_navigation.real_map_import \
  --nodes tests/fixtures/v06_synthetic_test_fixture_nodes.csv \
  --observations tests/fixtures/v06_synthetic_test_fixture_observations.csv \
  --dataset-type synthetic_test_fixture --name synthetic_test_fixture \
  --output /tmp/v06_synthetic_test_fixture.json
python -m wheelchair_navigation.dataset_audit /tmp/v06_synthetic_test_fixture.json
```

Choose a fresh output path; import refuses overwrite. This demo contains only
invented test observations. The audit reports complete edges, known/unknown
distance, unknown values, sources, confidence, and timestamp coverage. It does
not certify accessibility. Routing parameters remain unchanged and unvalidated.
[Synthetic-versus-external analysis](docs/V06_SYNTHETIC_VS_REAL.md) documents
Stage B's simulated-data results; no physical collection-time evidence exists.

## V0.5 — Evidence Traceability and Data Provenance

V0.5 makes the existing V0.3 routing decisions easier to audit without adding
new route objectives. It answers two different provenance questions:

1. **Model provenance:** where thresholds, weights, surface factors, and
   profile choices came from.
2. **Map-data provenance:** where an edge attribute came from, when it was
   collected or verified, and its qualitative confidence.

These questions must remain separate from whether an attribute concept matters.
For example, published participant studies support the conclusion that slope
can affect wheelchair travel. They do **not** validate the prototype's
`max_slope = 0.040` threshold or slope coefficient. The executable parameter
records and full table are documented in
[`docs/V05_PARAMETER_PROVENANCE.md`](docs/V05_PARAMETER_PROVENANCE.md), while
[`docs/V05_EVIDENCE_TRACEABILITY.md`](docs/V05_EVIDENCE_TRACEABILITY.md) links
V0.4 concepts to implementation choices and remaining gaps.

Map edges may optionally include an `attribute_provenance` sidecar for
`distance`, `wheelchair_accessible`, `stairs`, `slope`, `surface`,
`door_width`, and `automatic_door`. Each record can contain:

This is a hypothetical schema example; its measurement claim and dates do not
represent a real observation or verification by this project.

```json
{
  "source": "manual_measurement",
  "collected_at": "2026-09-28",
  "verified_at": "2026-10-01",
  "confidence": "high",
  "notes": "Clear opening measured at the narrowest point."
}
```

Allowed sources include manual measurements, facility documents, floor plans,
staff/user reports, literature, synthetic or inferred data, `synthetic_scenario`, `external_simulation`,
and unknown source.
Confidence is `high`, `medium`, `low`, or `unknown`; these are qualitative
labels, not probabilities. A recent or high-confidence record does not prove
correctness or safety.

Route reports now include known-data distance, unknown-data distance, distance
coverage, unknown and low-confidence attribute counts, and recent, stale, or
undated metadata counts. The default stale threshold is 180 days and may be
changed for reporting with `--stale-after-days`. Data age, confidence, and
source do not change hard constraints or generalized cost. Missing provenance
also does not prevent legacy maps from loading; it becomes explicit unknown
metadata.

Run the provenance-aware assisted-care demonstration with:

```bash
source .venv/bin/activate
python -m wheelchair_navigation.evaluation_cli --stale-after-days 180
```

The checked-in assisted-care map is still synthetic. Its selected Scenario 1
route intentionally mixes known and unknown values, confidence labels, and
recent/old/missing dates so the report exposes uncertainty rather than hiding
it. See [`docs/V05_DATA_PROVENANCE.md`](docs/V05_DATA_PROVENANCE.md) for the
schema and metric definitions.

V0.5 provenance does not prove safety, certify accessibility, validate exact
weights, or replace direct work with intended users. The project still has no
Level 2 interviews or prototype validation collected by this team.

## V0.3 — explicit uncertainty and profile-sensitive routing

V0.3 preserves the V0.2 graph/routing/visualization structure and adds:

- explicit `known`, `unknown`, and `not_applicable` accessibility data states;
- a named unknown-data policy instead of silent neutral defaults;
- balanced, slope-sensitive, and door-sensitive prototype profiles;
- per-profile maximum-slope and minimum-door-width hard constraints;
- distance-scaled surface costs;
- component-level route cost explanations and uncertainty metrics;
- a larger assisted-care/nursing-home-style synthetic map;
- exactly three checked-in evaluation scenarios and repeatable reports.

The implementation flow remains intentionally small:

```text
manual JSON map -> NetworkX graph -> hard filtering -> path search
                -> route evaluation -> CLI report / Matplotlib plot
```

The original `data/indoor_map.json` remains the toy regression map. The V0.3
evaluation uses `data/assisted_care_map.json`, a hand-authored single-floor map
with an entrance, lobby, resident rooms, nurse station, dining room, activity
room, accessible bathroom, elevator lobby, stairs, doors, corridors, surfaces,
and a ramp.

## Mobility profiles

`src/wheelchair_navigation/routing.py` defines three synthetic profiles. The
values are deliberately moderate and interpretable, but are not validated user
models or real population categories.

| Profile | Max slope | Min door | Comfortable slope | Comfortable door | Slope weight | Narrow-door weight | Manual-door weight |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `balanced` | 0.060 | 0.80 m | 0.020 | 0.95 m | 100 | 4 | 3 |
| `slope_sensitive` | 0.040 | 0.80 m | 0.015 | 0.95 m | 120 | 4 | 3 |
| `door_sensitive` | 0.060 | 0.88 m | 0.020 | 0.98 m | 80 | 6 | 3 |

A known slope above `max_slope`, a known door below `min_door_width`, stairs,
an explicitly inaccessible edge, or an `untraversable` surface is a hard
constraint. Comfortable thresholds affect cost but not feasibility.

## Missing-data semantics

Map accessibility values have three conceptual states:

- **known**: a measured or authored Boolean, number, or surface category;
- **unknown**: JSON `"unknown"`, JSON `null`, or a missing always-relevant
  field such as `slope`, `surface`, or `stairs`;
- **not applicable**: JSON `"not_applicable"`, primarily for door fields on
  segments with no doorway. Omitted door fields on non-doorway edges also map
  to this state; omitted door fields on `kind: "doorway"` map to `unknown`.

Unknown is not evidence that an edge is accessible, and it is not evidence
that an edge is inaccessible. The current prototype policy is explicitly named
`allow_with_penalty`: it provisionally permits an edge with unknown data while
adding uncertainty cost and reporting the exposure separately. `reject` is
available when an application needs unknown data to be a hard constraint.
Unknown slope is never treated as zero, unknown surface is never treated as
smooth, and unknown door width is never treated as unlimited.

V0.6 separately supports explicit `wheelchair_accessible = "unknown"` on JSON
nodes/edges. This availability gate is never provisionally accepted by either
policy: wheelchair APIs raise `IndeterminateAccessibilityError` when the trip
requires unknown availability. A fully known alternative can still run.
Geometric routes expose indeterminate availability without labeling it a hard
violation or assigning a wheelchair score. Legacy Boolean maps are unchanged.

Each route reports unknown attribute count, unknown edge count, and distance
traveled on edges with at least one unknown accessibility attribute. See
[`docs/data_dictionary.md`](docs/data_dictionary.md) for the full map schema.

## Generalized cost

The score is dimensionless and only ranks feasible routes within this
prototype:

```text
generalized score =
    distance cost
    + slope penalty
    + surface penalty
    + door penalty
    + other penalty

distance cost = distance_weight × segment_distance
slope penalty = slope_weight × segment_distance
                × max(0, slope - comfortable_slope)
surface penalty = surface_weight × segment_distance × surface_factor
```

Default surface factors per meter are `0` for `smooth`/`easy`, `0.15` for
`low_pile_carpet`/`moderate`, `0.60` for `rough`/`difficult`, and `0.30` for
unknown surface. `untraversable` is a hard constraint. Traversable narrow and
manual doors add fixed door penalties. Under `allow_with_penalty`, unknown
slope adds a distance-scaled uncertainty penalty; unknown door/stairs values
add fixed uncertainty penalties. The report exposes every component so the
score is not confused with physical distance.

## Reproducible evaluation scenarios

`data/evaluation_scenarios.json` stores exactly three scenarios:

1. `infeasible_shortest_path`: the 10 m shortest route uses stairs; the
   accessible route is 16 m and exposes two unknown attributes.
2. `comfort_cost_tradeoff`: the 11 m accessible shortest route scores 21 due
   to surfaces and a doorway; the 17 m smooth route scores 17.
3. `profile_sensitivity`: profile-specific hard constraints cause
   slope-sensitive routing to take a 10 m narrow-door connector and
   door-sensitive routing to take an 11 m ramp connector.

Scenario 3 primarily demonstrates **profile-specific hard feasibility**, while
also exposing the soft costs on whichever route remains feasible:

- The narrow route has slopes of `0`, a `0.96 m` resident-room doorway, and a
  `0.84 m` connector doorway. `slope_sensitive` permits both widths because its
  minimum is `0.80 m`; the `0.84 m` door is below its `0.95 m` comfortable
  width, so it adds the profile's soft narrow-door penalty of `4`.
- The ramp route contains a `3 m` segment at slope `0.045` and a `0.96 m`
  resident-room doorway. `slope_sensitive` rejects the ramp because `0.045`
  exceeds its `0.040` maximum slope.
- `door_sensitive` rejects the narrow route because `0.84 m` is below its
  `0.88 m` minimum. It permits the ramp because `0.045` is below its `0.060`
  maximum. On the selected route, `0.96 m` is feasible but below that profile's
  `0.98 m` comfortable width, which explains `narrow doors=1` and the soft
  door penalty of `6`. The ramp adds another `6` from its slope weight of `80`.

Thus, the route difference is caused by hard feasibility; the reported slope
and door costs demonstrate soft preference scoring within the feasible route.

Run all scenarios with:

```bash
source .venv/bin/activate
python -m wheelchair_navigation.evaluation_cli
```

Example excerpts:

```text
infeasible_shortest_path [balanced] — Shortest route is infeasible
  shortest: entrance -> lobby -> stairs_landing -> dining_room | 10 m | violating edges=2 | violation reasons=2
  optimal: entrance -> lobby -> main_junction -> dining_entry -> dining_room | 16 m | score=18.5
  metrics: violating edges=0; violation reasons=0; unknown attributes=2; unknown edges=2; unknown distance=7 m; detour ratio=1.600

comfort_cost_tradeoff [balanced]
  accessible shortest: resident_room_a -> west_junction -> lounge_shortcut -> activity_room | 11 m | score=21
  optimal: resident_room_a -> west_junction -> main_junction -> nurse_station -> activity_room | 17 m | score=17

profile_sensitivity [slope_sensitive]
  optimal: resident_room_b -> east_junction -> narrow_connector -> nurse_station | 10 m | score=14
profile_sensitivity [door_sensitive]
  optimal: resident_room_b -> garden_junction -> ramp_connector -> nurse_station | 11 m | score=23
```

The full output separately reports violating-edge count and violation-reason
count. It also includes distance, difficult-surface distance, maximum known
slope, narrow-door count, the five cost components, total generalized score,
and unknown exposure.

## Setup in WSL Ubuntu

From `/home/junyu/ec601/wheelchair-navigation`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

Activate `.venv` in every new terminal before using Python.

## Run and visualize a route

The original regression demo remains the default:

```bash
source .venv/bin/activate
python demo.py
```

Run the V0.3 synthetic map with a selected profile:

```bash
source .venv/bin/activate
wheelchair-nav \
  --map data/assisted_care_map.json \
  --start resident_room_b \
  --destination nurse_station \
  --profile door_sensitive \
  --output output/profile-route.png
```

The CLI prints route metrics and cost components and saves a plot. Add `--show`
in a WSL environment with GUI support for an interactive window.

## Run tests

```bash
source .venv/bin/activate
pytest -v
```

Tests cover normal versus accessible routing, hard exclusions, accessible
shortest versus generalized-cost optimization, profile sensitivity, maximum
slope, door width, missing-data policy, unknown exposure, distance-scaled
surfaces, cost explanations, the three stored scenarios, visualization, CLI
output, parameter provenance, optional/legacy map provenance, confidence and
freshness validation, route data coverage, routing invariance, and V0.1/V0.2
interface compatibility.

## Project layout

```text
data/indoor_map.json                 Original toy regression map
data/assisted_care_map.json          Synthetic V0.3 single-floor map
data/evaluation_scenarios.json       Exactly three reproducible scenarios
docs/data_dictionary.md              Manual map fields, states, and provenance
docs/V05_PARAMETER_PROVENANCE.md     Exact parameter origins and status
docs/V05_EVIDENCE_TRACEABILITY.md    Literature-to-code traceability matrix
docs/V05_DATA_PROVENANCE.md          Sources, confidence, freshness, and metrics
src/wheelchair_navigation/           Graph, routing, evaluation, plot, and CLI
tests/                               Pytest regression and V0.3 coverage
output/                              Generated plots (ignored by Git)
```

## Current scope and limitations

The map and provenance metadata are manual and static, and routing values
remain partly unvalidated heuristics. V0.5 does not include deployment, SLAM,
BLE/Wi-Fi positioning, mobile apps, real-time localization, live map updates,
elevator status, sensor fusion, dynamic obstacles, crowdsourcing, machine
learning, automatic tuning, computer vision, ROS, cloud services, safety
certification, clinical claims, or multi-floor navigation.
