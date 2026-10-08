# V0.6 — Synthetic vs External Clinic Environment

The filename is retained for link compatibility. Stage B uses an independently
authored simulated clinic, not real-environment observations. Exact source,
license, extraction, audit and scenarios are in [the pilot report](V06_PILOT_PLAN.md).

| Dimension | Our V0.3/V0.5 assisted-care map | Raw Open-RMF Clinic pilot |
| --- | --- | --- |
| Source independence | Hand-authored by this project to exercise the model | Independently authored official Open-RMF `rmf_demos` |
| Topology | 18 nodes/20 edges; one floor; three deliberate scenarios | L1 graph 0: 54/55; region: 39/40; reduced: 18/19, two natural cycles |
| Named locations | Resident rooms, nurse station, dining/activity rooms, bathroom | Treatment, two nurse centers and five waiting destinations |
| Alternatives | Designed barriers and comfort-cost tradeoffs | Natural corridor alternatives; no barriers invented |
| Distance | Authored metre values | Calibrated source lane geometry; simulated dimensions, not validated measurements |
| Wheelchair attributes | Booleans, slopes, surfaces, widths and operation authored for tests | Availability/stairs/slope/surface unknown; doorway width/operation unknown |
| Whole-network completeness | 17/20 complete edges; 64/75 m known (85.3%); four unknown values | 0/19 complete; 0/188.681 m known; 84 unknown values |
| Provenance | Synthetic/unknown sidecars with demonstration dates | 19 `external_simulation` distances, pinned traces; 84 unknown sources; no collection/verification dates |
| Unknown exposure | Route-dependent: Scenario 1 exposes 7/16 m | Every selected trip exposes 100% of distance |
| Integration | Already matches flat JSON | YAML parsing, scale verification, lane/door extraction and degree-2 collapse; existing pipeline reused |
| Assumptions | Exact profiles and map values chosen locally | Disclosed region/simplification and distance confidence; no wheelchair defaults/overlay |
| Route evaluation | Shortest/accessibility/comfort differences under fixed profiles | Geometric routes computed; wheelchair routes indeterminate |
| Collection/maintenance | No actual collection or maintenance | No physical collection/maintenance; retrieval is not a facility observation |

The synthetic map made it easy to assign availability, flat slopes, smooth
surfaces, usable widths and automatic operation. Independent robot maps do not
supply those wheelchair facts. Robot traversability and door geometry/type are
not substitutes for wheelchair accessibility evidence.

This supports topology/data-pipeline transfer and uncertainty reporting, not
real deployment, wheelchair accessibility, measurement accuracy, user acceptance,
clinical safety or facility data-maintenance validation.

## Two separate Clinic layers

| Layer | Geometry/topology | Accessibility layer | Meaning of results |
| --- | --- | --- | --- |
| Raw Open-RMF Clinic | Independently authored, calibrated; unchanged 18 nodes/19 edges | Unknown wheelchair availability | Geometric paths work; wheelchair routing is indeterminate |
| Open-RMF Clinic + Synthetic Accessibility Overlay | Exactly the same nodes, edges, coordinates, distances and source traces | 10 nodes/11 edges annotated with `synthetic_scenario`; all other availability remains unknown | Existing hard constraints and rough-surface cost tradeoff execute as algorithmic tests only |

The overlay is a separate, explicitly selected file, never a modification of
the source YAML or baseline JSON. Its values are invented, not Open-RMF
accessibility data or real facility measurements. The test does not validate
that the rough surface exists, that users prefer the longer route, or that the
current weights are correct. Real accessibility validation still requires
actual facility data or direct measurements. Exact patches and results are in
the [pilot report](V06_PILOT_PLAN.md#synthetic-accessibility-overlay-integration-tests).
