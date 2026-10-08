# V0.6 — external simulated Clinic environment pilot

Stage A infrastructure is retained. Stage B uses an **independently authored
simulated clinic environment**, not physical collection or a real hospital map.
The question is whether our pipeline transfers from our own synthetic maps
to independent healthcare-oriented topology with incomplete accessibility data.

## Source and license

- Repository: [Open-RMF rmf_demos](https://github.com/open-rmf/rmf_demos).
- Source: [`rmf_demos_maps/maps/clinic/clinic.building.yaml`](https://github.com/open-rmf/rmf_demos/blob/51c6463a0a14b7612c967bb9d5aa450231def8d4/rmf_demos_maps/maps/clinic/clinic.building.yaml).
- Main revision: `51c6463a0a14b7612c967bb9d5aa450231def8d4`; accessed 2026-10-07.
- Apache-2.0, confirmed by upstream LICENSE and [map package metadata](https://github.com/open-rmf/rmf_demos/blob/51c6463a0a14b7612c967bb9d5aa450231def8d4/rmf_demos_maps/package.xml).
  License retained in `data/external/open_rmf_clinic/LICENSE`; no root NOTICE
  file was present. Our derived representation is locally modified, not an
  upstream artifact. Attribution and revision remain in the derived map.
- Untouched raw YAML: `data/external/open_rmf_clinic/clinic.building.yaml`.
  SHA-256: `780bfabff950c4fb3132dd1933994255afe3b93cbc25a8265e0214adb62ff7f0`.
- No drawing, models, navmesh, ROS or simulator assets were needed.
  Conversion code was read as a reference, not vendored or executed.

## Architecture and reproduction

Raw YAML → small `open_rmf_clinic` adapter → existing flat JSON/provenance
→ existing loader, audit, planners, CLI and Matplotlib. The adapter reuses the
Stage A JSON writer and provenance validation. The CSV format/Boolean availability
requirement are unchanged; real-observation mode also rejects `synthetic_scenario`.
PyYAML safe loading is the only added dependency. No separate planner exists.

```bash
source .venv/bin/activate
python -m wheelchair_navigation.open_rmf_clinic \
  data/external/open_rmf_clinic/clinic.building.yaml \
  --revision 51c6463a0a14b7612c967bb9d5aa450231def8d4 \
  --retrieved-on 2026-10-07 --output /tmp/clinic-reproduced.json
cmp data/open_rmf_clinic_l1.json /tmp/clinic-reproduced.json
python -m wheelchair_navigation.dataset_audit data/open_rmf_clinic_l1.json
```

Use a fresh output filename: overwrite is refused. Revision/date are explicit
declarations, not authenticity checks; SHA-256 identifies source bytes.
No current-clock timestamp is inserted during conversion.

## Structural audit and selected region

The YAML has L1/L2 with respectively 449/335 vertices, 91/78 lanes, 76/56
doors, 2/1 floor polygons, 360/259 walls, five fiducials and one calibration
measurement each. Four lift structures link floors: `lift_1`, `lift_2`,
`lift_24`, `lift_25`. Most source vertices describe geometry, not routing.

L1 graph 0 contains 54 routing vertices and 55 bidirectional lanes in one
connected component with two independent cycles. Graph 1, L2 and all lift
traversal are deliberately excluded. No lift lobby destination was needed.

The selected corridor/central-waiting region has 39 source vertices and 40
lanes. It includes left treatment, both nurse centers and five waiting
destinations. Other room/charger/lift side branches are outside the boundary,
not declared inaccessible.

Retained upstream vertices (18):
`384,393,394,395,396,398,399,400,401,403,416,417,418,420,421,422,423,424`.

Collapsed unnamed degree-2 points (21):
`387,388,389,391,397,402,405,406,408,410,412,413,414,415,419,427,430,432,433,444,448`.

All selected/omitted graph-0 lane IDs are recorded in JSON `source_provenance`.
Every edge `source_trace` retains its original vertex sequence, lane IDs,
metric polyline and crossed door names/types. Source indices are zero-based;
local IDs are `L1_v<index>`. Unnamed junction labels are local descriptions.
Named labels are preserved, including source vertex 418's awkward
`L1_sub_waiting_sucks_6`.

Only unnamed degree-2 points collapse; junctions/named destinations remain.
No shortcut or alternative is added. The result has 18 nodes, 19 edges, one
component and both cycles. Tests compare every retained-node pair's shortest
distance against the original selected region.

Door presence uses source lane/door segment intersection. Four reduced edges
cross five source doors. One long edge crosses both clinic doors. Audit counts
are reduced-edge attributes, not physical-door counts. A future door-specific
overlay would require multi-door segmentation. The minimal prototype below
supplies only a whole-edge synthetic exclusion on this chain, no door widths
or operation assumptions; its feasible routes use non-doorway edges only.
The plot is a topology diagram, not a measured floor plan: displayed endpoint
chords are not the polylines used to compute distance.

## Distance conversion

`coordinate_system: reference_image` means raw differences are not metres.
RMF's reference-level [measurement scaling](https://github.com/open-rmf/rmf_traffic_editor/blob/06e91e59830804848bf127ba1d8882bc968084d0/rmf_building_map_tools/building_map/level.py)
averages measurement metres divided by image-segment length. L1's sole
calibration is vertices 0→1: 0.7 m over 26.001 image units.

```text
scale = 0.7 / 26.001 = 0.026922041459943872 m/image-unit
lane distance = scale × hypot(delta x, delta y)
collapsed distance = sum(original lane distances), not endpoint chord length
plot coordinates = (scale × x, -scale × y)
```

Y reflection follows reference-image conventions and does not change length.
L1 is the first/reference level; other levels needing fiducial transforms are
rejected. Invalid/missing calibration blocks conversion. Distance confidence
is qualitative `medium`: reproducible conversion, not independently verified
calibration accuracy or real-facility measurement.

## Provenance and uncertainty

- Directly parsed: source node IDs/labels, lane connectivity and door names/types.
  Node `source_trace.method` is `directly_parsed`; edges retain `parsed_doors`.
- Derived: distances use `source = external_simulation`, `confidence = medium`
  and `derived_geometry` notes containing the conversion and pinned URL.
- Locally simplified: edge `source_trace.method = locally_simplified`, with
  source chains; root metadata records the explicit local boundary.
- Unknown: node/edge availability, stairs, slope, surface, and doorway clear
  width/operation. Sidecars use `source = unknown`, `confidence = unknown`
  and explain the source limitation. Door fields are `not_applicable` only
  on source chains crossing no door.

In the raw baseline, all availability flags remain the string `unknown`. No known wheelchair
attribute is inferred from robot lanes or door type. The map declares
`dataset_type = external_simulation` and `synthetic = true` (simulated, not
locally hand-authored). Collection/verification dates are null; retrieval
date is root source metadata only. Provenance never affects route selection.

Raw geometric search returns nodes/distance with `availability_status = indeterminate`
and no wheelchair cost/breakdown. Unknown availability is not a hard violation.
Wheelchair APIs raise `IndeterminateAccessibilityError` (ValueError subclass,
`status = indeterminate`) when required availability is unknown. Low-level
Boolean accessibility/cost APIs also raise rather than return true/false/cost.
A fully known feasible alternative may be selected, ranked only among known
availability routes. Unrelated unknown components do not block known trips.
Boolean maps retain previous routes/costs/metrics. The other missing-data
policies and all routing profiles, weights and thresholds remain unchanged.

## Raw Open-RMF Clinic: dataset audit

```text
Nodes: 18; edges: 19
Complete accessibility edges: 0/19 (0.0%)
Edge-distance total: 188.681 m
Known-data distance: 0 m (0.0%)
Unknown-distance exposure: 188.681 m (100.0%)
Unknown accessibility attributes: 84
Unknown wheelchair availability: edges=19; nodes=18
Known applicable attributes: 19/103; manual measurement source: 0
Sources: external_simulation=19, unknown=84
Confidence: medium=19, unknown=84
Timestamp coverage of known values: 0/19 (0.0%)
```

Warnings identify external simulation, indeterminate availability, non-real
measurements, unknown values/sources and absent collection/verification dates.
Zero timestamp coverage is honest for static source data, not proof of expiry.
Network distance counts each edge once, not a single trip.

## Raw Open-RMF Clinic: scenarios

Use the existing CLI with `--map data/open_rmf_clinic_l1.json` and these
endpoint IDs; e.g. `--output output/clinic-topology.png` saves an ignored plot.
Second simple paths are geometric alternatives only, computed with NetworkX
`shortest_simple_paths(..., weight='distance')`; no wheelchair rank is implied.

| Scenario | Start → destination | Shortest | Next simple alternative | Shortest unknown exposure |
| --- | --- | ---: | ---: | --- |
| A: topology transfer | `L1_v395` → `L1_v398` (waiting 2 → left nurse center) | 15.319758 m | 111.681502 m | 14 values; 3 edges; 100% |
| B: natural alternatives | `L1_v398` → `L1_v403` (left → right nurse center) | 36.337625 m | 106.132240 m | 24 values; 5 edges; 100% |
| C: incomplete room access | `L1_v384` → `L1_v422` (left treatment → waiting 4) | 31.289323 m | 87.087529 m | 26 values; 6 edges; 100% |

All have 0% known-distance coverage, no known hard violations, and indeterminate
accessible-shortest/wheelchair-optimal results. Second alternatives also expose
100% unknown distance. No meaningful wheelchair-cost comparison, artificial
conflict or overlay is claimed by these raw scenarios. Scenario B differs in geometry, not known
wheelchair evidence.

## Synthetic accessibility overlay integration tests

**Raw Open-RMF Clinic alone is insufficient for wheelchair-aware routing.**
The separate `data/open_rmf_clinic_l1_prototype_overlay.json` is selected only
through `--overlay` (or `load_indoor_map(..., overlay=...)`). It is not part of
Open-RMF, not a facility measurement, and not real accessibility evidence.
Raw YAML/baseline JSON are never modified. Geometry, distances, lane traces and
root upstream provenance are identical with or without the overlay.

### Exact minimal annotation boundary

Node IDs (all availability `true`):
`L1_v393, L1_v394, L1_v396, L1_v399, L1_v401, L1_v416, L1_v417, L1_v420, L1_v421, L1_v423`.

Every row below uses the `L1_v` ID prefix:

| Edge | Supplied accessibility values |
| --- | --- |
| 393–420 | `wheelchair_accessible = false`; all other fields remain unknown |
| 393–394 | availability `true`, stairs `false`, slope `0`, surface `smooth` |
| 394–396 | availability `true`, stairs `false`, slope `0`, surface `smooth` |
| 396–416 | availability `true`, stairs `false`, slope `0`, surface `smooth` |
| 399–401 | availability `true`, stairs `false`, slope `0`, surface `smooth` |
| 399–416 | availability `true`, stairs `false`, slope `0`, surface `smooth` |
| 401–420 | availability `true`, stairs `false`, slope `0`, surface `smooth` |
| 416–421 | availability `true`, stairs `false`, slope `0`, surface `rough` |
| 417–420 | availability `true`, stairs `false`, slope `0`, surface `smooth` |
| 417–423 | availability `true`, stairs `false`, slope `0`, surface `smooth` |
| 421–423 | availability `true`, stairs `false`, slope `0`, surface `smooth` |

This is the 10-node/11-edge two-cycle core, not a whole-clinic annotation.
The other eight nodes and eight edges retain their unknown availability and
all previous values/provenance. No doorway dimensions or operation are supplied;
`not_applicable` door fields on non-doorway edges are preserved, not invented.

Each of the **51 supplied attribute values** (10 node availability + 41 edge
values) has its own `attribute_provenance` record: `source = synthetic_scenario`,
`confidence = low`, `collected_at = null`, `verified_at = null`, and notes
explicitly disclaiming Open-RMF accessibility data, measurements, observations
and certification. Root overlay description also identifies the testing purpose.
Source/confidence metadata itself never changes planner cost or feasibility.
The loader rejects known-value conflicts and never uses blanket defaults for
unannotated unknowns. The audit labels the synthetic overlay separately.

### Scenario 1: external topology + synthetic hard accessibility constraint

Start `L1_v393`, destination `L1_v420`, unchanged `balanced` profile:

- Geometric shortest: `393 → 420`, **53.924204 m**, one synthetic hard barrier.
- Accessible shortest: `393 → 394 → 396 → 416 → 421 → 423 → 417 → 420`,
  **54.266832 m**, avoiding the barrier.

This scenario demonstrates hard-constraint filtering on external topology only.
It does not establish that the edge actually is inaccessible. The accessible
route's generalized score (57.737353) also reflects the one rough edge shared
with Scenario 2; no separate preference-validation claim is made here.

### Scenario 2: external topology + existing generalized-cost model

Start `L1_v401`, destination `L1_v420`, unchanged `balanced` profile:

| Planner | Path (all IDs prefixed `L1_v`) | Distance | Generalized score |
| --- | --- | ---: | ---: |
| Accessible shortest | 401 → 399 → 416 → 421 → 423 → 417 → 420 | 41.912292 m | 45.382813 |
| Wheelchair-optimal | 401 → 420 | 43.997668 m | 43.997668 |

Both routes are feasible under the synthetic layer. The shorter route crosses
416–421, whose original distance is 5.784202584061 m:

```text
surface penalty = existing weight 1 × existing rough factor 0.60 × 5.784202584061
                = 3.470521550437
shorter score   = 41.912291849175 + 3.470521550437 = 45.382813399612
longer score    = 43.997668267613 (smooth, with zero other penalties)
```

The optimal route is 2.085376 m longer but 1.385145 score units lower. No
profile, weight, surface factor, threshold or routing code was changed.
This demonstrates technical compatibility between external topology, our
accessibility-data layer and the existing wheelchair-aware planner when a
synthetic layer is supplied. It does **not** validate that rough flooring exists
here, that a wheelchair user prefers the longer route, or that the weights are
correct. Real accessibility validation requires actual facility data or direct
measurements.

```bash
source .venv/bin/activate
# Raw baseline: wheelchair results remain indeterminate.
python -m wheelchair_navigation.cli --map data/open_rmf_clinic_l1.json \
  --start L1_v393 --destination L1_v420 --output output/clinic-raw.png
# Explicit synthetic layer: change endpoints to L1_v401/L1_v420 for Scenario 2.
python -m wheelchair_navigation.cli --map data/open_rmf_clinic_l1.json \
  --overlay data/open_rmf_clinic_l1_prototype_overlay.json \
  --start L1_v393 --destination L1_v420 --output output/clinic-overlay-barrier.png
```

Regression tests verify both file checksums, non-mutating application, exact
annotation/provenance coverage, untouched unknowns, equal all-pair geometric
routes/distances, both scenario results, and unchanged profile parameters.

## Conclusions

Supported: external topology ingestion, deterministic calibrated extraction,
selected-region connectivity/distances, geometric route computation, source
traceability and explicit reporting of gaps; with the explicitly synthetic
overlay, technical hard-constraint/cost integration on external topology.

Partially supported: transfer of the wheelchair-data pipeline and incomplete
record handling. Algorithmic tradeoff execution is demonstrated, but real
wheelchair preferences, accessibility and optimality are not validated.

Not validated: real wheelchair accessibility; nursing-home deployment; real
measurement accuracy; real user preferences/acceptance; clinical safety;
caregiver workflows; facility maintenance or collection burden. No physical
collection occurred or collection time was recorded. Stage A collection
worksheets remain an optional future path, not evidence for this pilot.
See [synthetic-versus-external comparison](V06_SYNTHETIC_VS_REAL.md).
