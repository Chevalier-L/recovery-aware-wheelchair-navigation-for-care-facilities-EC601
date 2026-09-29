# V0.5 routing-parameter provenance

This register answers where each active routing value came from. It separates
evidence that a **concept matters** from evidence for the **exact number** in
the prototype. Participant literature supports considering slope, doors,
surfaces, distance, missing information, and personal differences; it does not
validate the numerical thresholds or coefficients below.

The executable representation is `ParameterProvenance` in
`src/wheelchair_navigation/provenance.py`. Records are generated from the
actual `MobilityProfile`, so the reported value cannot silently drift from the
profile configuration.

## Profile thresholds

| Parameter | Current value | Concept evidence | Value provenance | Validation status |
| --- | ---: | --- | --- | --- |
| `balanced.max_slope` | 0.060 grade | Participant studies support slope as a feasibility/burden factor | V0.3 engineering assumption | Prototype assumption; not a universal limit |
| `slope_sensitive.max_slope` | 0.040 grade | Same concept evidence; literature supports individual variation | Synthetic profile contrast | Unvalidated preference |
| `door_sensitive.max_slope` | 0.060 grade | Same concept evidence | V0.3 engineering assumption | Prototype assumption |
| `balanced.min_door_width` | 0.80 m | Doorway width and maneuvering space matter | V0.3 engineering assumption | Prototype assumption; not a standard or clinical cutoff |
| `slope_sensitive.min_door_width` | 0.80 m | Same concept evidence | V0.3 engineering assumption | Prototype assumption |
| `door_sensitive.min_door_width` | 0.88 m | Same concept evidence; literature supports personal/device variation | Synthetic profile contrast | Unvalidated preference |
| `balanced.comfortable_slope` | 0.020 grade | Slope can add effort below a hard limit | Synthetic scenario tuning | Unvalidated soft-cost threshold |
| `slope_sensitive.comfortable_slope` | 0.015 grade | Same concept evidence | Synthetic profile contrast | Unvalidated preference |
| `door_sensitive.comfortable_slope` | 0.020 grade | Same concept evidence | Synthetic scenario tuning | Unvalidated preference |
| `balanced` / `slope_sensitive.comfortable_door_width` | 0.95 m | Feasible doors can still be difficult | Synthetic scenario tuning | Unvalidated soft-cost threshold |
| `door_sensitive.comfortable_door_width` | 0.98 m | Same concept evidence | Synthetic profile contrast | Unvalidated preference |

## Generalized-cost coefficients

All coefficients are dimensionless ranking terms. They are not metres of
effort, safety probabilities, clinical scores, or estimates of human burden.

| Parameter | Balanced | Slope-sensitive | Door-sensitive | Concept evidence | Value provenance / validation status |
| --- | ---: | ---: | ---: | --- | --- |
| `weights.distance` | 1.0 | 1.0 | 1.0 | Distance matters and is sometimes traded against access | V0.3 normalization; unvalidated |
| `weights.slope` | 100 | 120 | 80 | Slope affects burden, control, and choices | Synthetic scenario/profile values; unvalidated |
| `weights.surface` | 1.0 | 1.0 | 1.0 | Surface affects effort, vibration, and traversal | V0.3 normalization; unvalidated |
| `weights.narrow_door` | 4 | 4 | 6 | Door clearance can create difficulty | Synthetic scenario/profile values; unvalidated |
| `weights.manual_door` | 3 | 3 | 3 | Manual/heavy/fast-closing doors can restrict independence | Synthetic scenario value; unvalidated |
| `weights.unknown` | 1 | 1 | 1 | Missing information affects planning and confidence | Engineering assumption; literature does not validate this penalty |

## Surface and uncertainty parameters

Surface factors are applied per metre, preserving the V0.3 graph-segmentation
invariance property.

| Parameter | Current value | Concept evidence | Value provenance | Validation status |
| --- | ---: | --- | --- | --- |
| `surface_factors.smooth` / `easy` | 0.00 per m | Smooth surfaces are generally less burdensome | Synthetic category baseline | Prototype assumption |
| `surface_factors.low_pile_carpet` / `moderate` | 0.15 per m | Surface properties affect effort | Synthetic V0.3 factor | Prototype assumption |
| `surface_factors.rough` / `difficult` | 0.60 per m | Rough/difficult surfaces affect effort and vibration | Synthetic V0.3 factor | Prototype assumption |
| `unknown_surface_factor` | 0.30 per m | Unknown should not silently equal smooth | Engineering assumption | Pending validation |
| `untraversable_surfaces` | `untraversable` | Some surfaces can be impassable for a person/device | Prototype category | Individual hard limit unresolved |
| `unknown_data_policy` | `allow_with_penalty` | Uncertainty matters | Engineering assumption | Pending validation; `reject` remains available |
| reporting freshness threshold | 180 days | Data age/provenance matter | V0.5 reporting default | Engineering assumption; affects labels only |

## Source and status vocabulary

Parameter source types are `literature`, `accessibility_guidance`,
`engineering_assumption`, `synthetic_scenario`, `user_preference`, and
`future_user_validation`. Evidence statuses are
`evidence_supported_concept`, `externally_sourced_value`,
`prototype_assumption`, `unvalidated_preference`, and `pending_validation`.

No current numerical routing value is labeled as literature-validated or as a
validated user preference. Future direct evidence should create new provenance
records rather than retroactively describing prototype values as evidence
based.
