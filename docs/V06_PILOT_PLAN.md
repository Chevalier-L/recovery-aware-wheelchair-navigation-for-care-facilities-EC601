# V0.6 real-environment data collection pilot

Status: Stage A infrastructure only. No real environment has been selected,
visited, or measured. Stage B requires the user's actual observations.

The objective is to test map construction, accessibility collection, missing
data, provenance, coverage reporting, routing on imperfect data, and repeatable
imports. A university corridor is a technical proxy. It does not validate the
nursing-home/assisted-care product context, resident workflows, or user demand.

## Proposed boundary, pending site selection

Choose one publicly accessible, permitted single-floor corridor network or
entrance-to-destination cluster with approximately 8–20 meaningful nodes. Use
generic identifiers and labels; omit private rooms, security/access-control
details, occupants, and sensitive plans. A simple sketch with relative plotting
coordinates is sufficient. No particular building or feature is claimed here.

Prefer naturally occurring doors, junctions, route alternatives, surface
changes, or ramps. Do not invent features to satisfy a scenario. Split edges
where conditions change or at distinct doors so the current per-edge model is
meaningful. Elevator locations may be labeled, but no vertical travel or live
status is represented. Distinct parallel routes need intermediate nodes.

A university corridor differs from assisted care in resident capabilities,
familiarity, staffing, assistance, institutional rules, and route purpose. Those
differences remain outside the technical pilot's validation claims.

## Success criteria

1. One small observed area can be encoded and imported with valid node references.
2. All seven routing fields on each edge have explicit value and provenance rows.
3. Unmeasured optional values remain unknown; required unresolved inputs block import.
4. Import/audit succeeds; route comparison returns results or an explicit no-route
   outcome without guessing values or changing parameters.
5. Edge completeness, distance coverage, source/confidence breakdown, and timestamp
   coverage are reproducible from the archived dataset.
6. Identical CSV inputs produce byte-identical JSON. Archive CSVs, sketch, collection
   log, map, profile, endpoints, report date, and software commit for reproduction.

Stage A can verify software with mock data only. Criteria involving physical
observations are pending; V0.6 is not complete merely because software tests pass.

## Stage B gate and later scenarios

After the user supplies real node/observation CSVs and a brief context/collection
log, import them as `real_observations`, audit, and choose two or three observed
start/destination pairs. Candidate cases are a shortest path with a hard barrier,
two feasible alternatives, and an incomplete-data path. Record a limitation if
the site lacks a case; do not manufacture it. Compare the existing three route
methods using the phrase "route selected under the current prototype profile."
Lowest generalized cost does not establish an objectively best route.

Retain route nodes, distance, cost components, hard reasons, coverage, unknown
distance, low confidence, and provenance summaries. Record the date used for
freshness reports (their labels can change with time). Parameters remain fixed.

## Collection burden log

Keep a short companion log with area alias/type, boundary, date, instruments,
methods, collector alias, optional actual minutes, difficult fields, unresolved
fields, and corrections. Do not put personal information in the shared dataset.
The audit counts known values, manual-measurement-source values, and unknowns;
it cannot infer work time or how many unknowns required attempted measurement.
Record those manually if available; otherwise write "not recorded."

Keep the original worksheets when making corrections; use a new output filename
for each import. This pilot can inform the V0.4 maintenance-burden assumption,
but one collection session cannot establish sustainable facility stewardship.
