# V0.5 map-data provenance

V0.5 adds optional, static traceability to map attributes while preserving the
flat V0.3 routing schema. Provenance explains where a value came from and how
old or complete its record is. It does not certify the value, prove route
safety, or change routing cost.

## Lightweight sidecar design

An edge keeps its routing value in the original location and may add an
`attribute_provenance` sidecar:

The following is a hypothetical schema example, including its measurement
claim and dates. No real facility measurement or verification was performed.

```json
{
  "source": "hall_a",
  "target": "door_b",
  "distance": 2.5,
  "wheelchair_accessible": true,
  "stairs": false,
  "slope": 0.01,
  "surface": "smooth",
  "door_width": 0.86,
  "automatic_door": false,
  "kind": "doorway",
  "attribute_provenance": {
    "door_width": {
      "source": "manual_measurement",
      "collected_at": "2026-09-28",
      "verified_at": "2026-10-01",
      "confidence": "high",
      "notes": "Clear opening measured at the narrowest point."
    }
  }
}
```

The loader derives the provenance record's `value` and `state` from the flat
attribute. This prevents a sidecar from silently disagreeing with the value
used by routing. Missing metadata becomes an explicit record with source and
confidence `unknown` and no timestamp. Legacy maps therefore require no
migration.

## Controlled data sources

| Source | Meaning | Confidence implication |
| --- | --- | --- |
| `manual_measurement` | A person measured the physical feature | Depends on method, instrument, and verification; not automatically high |
| `facility_document` | A facility-controlled record supplied the value | May be authoritative but can be outdated |
| `floor_plan` | A drawing or plan supplied the value | Design/as-built differences must be considered |
| `staff_report` | Facility staff reported the condition | Useful contextual evidence; should identify recency when possible |
| `user_report` | A wheelchair user or other user reported the condition | Direct experience; may be contextual or time-sensitive |
| `literature` | Published material supplied or motivated the record | Usually inappropriate for a particular facility measurement |
| `synthetic` | The value was authored for a prototype/demo | Never represents a real facility observation |
| `synthetic_scenario` | Explicit V0.6 prototype accessibility-overlay value | Algorithmic testing only; never an Open-RMF wheelchair fact, measurement, observation, or certification |
| `inferred` | The value was derived rather than directly observed | Derivation should be explained in `notes` |
| `external_simulation` | V0.6 externally authored simulated-map data | Method/reference required; not a real facility observation or accessibility certification |
| `unknown` | No traceable source is recorded | Must not be treated as measured or verified |

These categories are not ranked automatically and do not modify route choice.

## Confidence and freshness

Confidence labels are qualitative: `high`, `medium`, `low`, and `unknown`.
They are not probabilities. In particular, `high` does not mean 95% correct
and is not a safety guarantee.

Dates use ISO `YYYY-MM-DD`. `verified_at` takes precedence over `collected_at`.
For known values, the report assigns one freshness label:

- `no_timestamp`: neither date exists;
- `recent`: effective date is no more than the configured threshold old;
- `stale`: effective date is older than the threshold.

The default threshold is 180 days and can be changed with
`--stale-after-days`. It affects reporting only. Stale data remains routable
unless a separate existing hard constraint or unknown-data policy rejects the
edge.

180 days is a prototype reporting/configuration assumption, not a safety,
validity, or expiry cutoff. Age equal to 180 days is recent; only age greater
than 180 days is stale under the default configuration. The reference date is
the current local date unless an `as_of` date is supplied through the API.

## Route-level data-quality metrics

For a selected route, V0.5 reports:

- `known_data_distance`: distance on edges whose applicable accessibility
  values are all known;
- `unknown_data_distance`: distance on edges with at least one unknown
  accessibility value;
- `data_coverage_ratio`: known-data distance divided by total route distance;
- `unknown_attribute_count`: unknown values across stairs, slope, surface,
  door width, and door operation;
- `low_confidence_attribute_count`: applicable attributes labeled low;
- `stale_attribute_count`, `recent_attribute_count`, and
  `no_timestamp_attribute_count` for known applicable values;
- `unknown_provenance_attribute_count`: applicable attributes with no source;
- per-attribute known/unknown counts and compact source counts for concise
  explanations.

Known-distance and unknown-distance form a partition of route distance; an
edge with several unknown values is counted once in distance exposure but each
unknown value is counted in `unknown_attribute_count`.

For V0.5 and legacy Boolean-availability maps, the completeness check covers `stairs`, `slope`, `surface`,
`door_width`, and `automatic_door`. A `not_applicable` door field does not
create unknown exposure. Distance and the required `wheelchair_accessible`
flag are not additional completeness checks. For each traversed edge:

```text
unknown_data_distance = sum(edge distance if any of the five values is unknown)
known_data_distance = max(0, total route distance - unknown_data_distance)
data_coverage_ratio = known_data_distance / total route distance
```

V0.6 adds exposure for an **explicit unknown availability flag**: that value
adds one to `unknown_attribute_count`, and the edge distance is unknown exposure
even if all five other fields are known. Several unknowns still count the edge
distance only once. Boolean availability retains exactly the V0.5 definitions.
Unknown-node availability is reported separately, not folded into edge-distance
coverage. `availability_status`, `unknown_availability_edge_count`, and
`unknown_availability_node_count` explain indeterminate geometric-route reports;
the dataset audit reports analogous node/edge counts. No wheelchair cost is
assigned to a route with unknown availability. Unknown availability does not
become a hard-violation reason. Source retrieval dates are root metadata, never
substitutes for `collected_at`/`verified_at`.

For a zero-distance route, both distances are zero and the ratio is `1.0` by
convention. `unknown_data_distance` aliases the existing `unknown_distance`.
Coverage is distance-weighted value completeness, not the fraction of known
attributes or documented sources. A stale, low-confidence, synthetic, or
source-unknown value still counts as known when its value state is known.
Thus 100% coverage can coexist with entirely unknown provenance and does not
establish route feasibility. Scenario 1 has 9 m known and 7 m unknown out of
16 m, so its ratio is 0.5625 (56.25%; the CLI rounds to 56.2%).

## Demonstration data

`data/assisted_care_map.json` remains explicitly synthetic. V0.5 attaches a
small sidecar to selected Scenario 1 edges, including recent synthetic values,
a low-confidence synthetic slope, an unknown surface, and deliberately old
synthetic door-width metadata. No entry is presented as a real measurement or
real staff report. The unchanged values still select the same V0.3 routes.
All dates in that map are authored demonstration metadata, not dates of real
facility collection or verification. Missing sidecars retain unknown sources.

## Limitations

- Metadata is static and manually authored.
- No live update, sensor, elevator, localization, or crowdsourcing service is
  present.
- Qualitative confidence is not calibrated.
- A recent timestamp does not prove correctness.
- High data coverage does not prove accessibility or safety.
- Real deployment would require measurement procedures, ownership, review,
  correction, and retirement policies that this prototype does not define.
