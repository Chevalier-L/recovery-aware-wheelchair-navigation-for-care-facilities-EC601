# V0.2 Design Audit and V0.3 Proposal

## Executive conclusion

V0.2 has a sound educational architecture: it removes hard barriers, uses a
non-negative and interpretable weighted cost for the remaining graph, exposes a
route breakdown, and tests the intended tradeoff. Literature supports the
modeled *categories*—distance, stairs, slope, width, surface, and door effort—but
does not validate the chosen thresholds or weights.

V0.2 should remain intact until this audit is reviewed. Before a realistic V0.3
evaluation, three model behaviors require correction: missing data is treated as
best-case data, there is no hard maximum traversable slope, and the surface
penalty is charged per graph edge instead of per traversed distance. These can
change which route is declared accessible or optimal for reasons unrelated to
the actual environment.

## Current architecture

```text
data/indoor_map.json
        |
        v
load_indoor_map() -> validated/defaulted nx.Graph (undirected)
        |
        +-> find_shortest_route()             distance only
        +-> find_accessible_route()           hard filter, then distance
        +-> find_wheelchair_optimal_route()   hard filter, then generalized cost
        |
        v
Route(nodes, distance, wheelchair_cost, penalties, accessibility_issues)
        |
        +-> CLI / demo output
        +-> Matplotlib comparison
        +-> pytest assertions
```

The implemented map is `data/indoor_map.json`; there is no `data/map.json`.
It is a nine-node, ten-edge synthetic single-floor graph designed to force three
different route choices. The graph has no physical floor-plan geometry beyond
node plotting coordinates, no localization, and no runtime environment state.

## Current data model

### Node attributes

| Attribute | Required | Loader default | Current meaning |
|---|---:|---:|---|
| `id` | yes | none | Graph node identifier |
| `label` | yes | none | Display text |
| `x`, `y` | yes | none | Plot coordinates |
| `wheelchair_accessible` | no | `true` | Whether the node remains in the accessible graph |

### Edge attributes

| Attribute | Required | Loader default | Used by routing? | Current meaning |
|---|---:|---:|---:|---|
| `source`, `target` | yes | none | yes | Undirected connection |
| `distance` | yes | none | yes | Positive physical distance, documented as meters |
| `wheelchair_accessible` | yes | none | yes, hard | Explicit accessibility flag |
| `stairs` | no | `false` | yes, hard | Any true value excludes the edge |
| `slope` | no | `0.0` | yes, soft only | Decimal longitudinal slope assumed by the formula |
| `door_width` | no | `null` | hard and soft when present | Clear width assumed to be meters |
| `surface` | no | `"smooth"` | yes, soft | Free-form surface category |
| `automatic_door` | no | `true` | yes, soft | False produces a manual-door penalty |
| `kind` | no | `"hallway"` | no | Descriptive metadata, e.g. ramp/elevator/doorway |
| `note` | no | empty | no | Human-readable annotation |

An elevator is represented only as `kind: "elevator"`; elevator use, wait time,
door width/status, outage, and assistance are not independently modeled.

## Current hard constraints

An edge is retained when:

```text
wheelchair_accessible is true
AND stairs is false
AND (door_width is absent OR door_width >= 0.80 m)
```

Nodes with `wheelchair_accessible == false` are removed. Nodes missing that
attribute remain accessible. There is no hard maximum slope or hard
surface-traversability rule.

## Exact current cost function

For a retained edge `e`, let:

- `d_e` be distance;
- `s_e` be slope;
- `w_e` be door width or absent;
- `a_e` be automatic-door Boolean;
- `F(surface_e)` be `0` for smooth, `2` for low-pile carpet, `6` for rough,
  and `3` for any other string.

With the default configuration, the implemented edge cost is:

```text
C(e) = 1 * d_e
     + 100 * d_e * max(0, s_e - 0.02)
     + 4 * I(w_e is present and w_e < 0.95)
     + 1 * F(surface_e)
     + 3 * I(a_e is false)
```

The wheelchair-optimal route minimizes:

```text
C(path) = sum(C(e) for e in path)
```

This is a **unitless generalized cost score**, even though its base term is
distance in meters. The implementation prints it simply as “wheelchair cost.”
Hard-infeasible edges are removed before optimization; `wheelchair_edge_cost`
raises an error if directly called on one, so hard constraints are not
accidentally finite soft penalties.

## Current numerical parameters and provenance

| Parameter | Value | Provenance/status |
|---|---:|---|
| Minimum door width | `0.80 m` | Explicit prototype assumption; below the 815 mm reference in 2010 ADA §404.2.3 and not user-specific |
| Comfortable door width | `0.95 m` | Uncited prototype assumption |
| Comfortable slope | `0.02` | Uncited prototype assumption; not the ADA walking-surface or ramp limit |
| Distance weight | `1.0` | Engineering anchor for the generalized score |
| Slope weight | `100.0` | Uncalibrated engineering choice |
| Narrow-door penalty | `4.0` | Uncalibrated engineering choice |
| Surface weight | `1.0` | Uncalibrated engineering choice |
| Manual-door penalty | `3.0` | Uncalibrated engineering choice |
| Surface factors | smooth `0`, carpet `2`, rough `6`, unknown string `3` | Uncalibrated category scores |

None of the current numerical weights has user-study support in this repository.
The README correctly calls them prototype assumptions.

## Assumptions encoded in V0.2

- A single configuration represents all wheelchair users.
- A slope is a non-negative, direction-independent decimal ratio.
- Any slope remains accessible if other hard flags pass.
- A 0.80 m doorway is a universal feasibility boundary.
- Door widths from 0.80 m through 0.949... m are feasible but equally
  inconvenient; width within that range does not change the penalty.
- A missing `door_width` means no relevant width constraint, not unknown width.
- Missing slope, stairs, surface, and door-operation data means flat, stair-free,
  smooth, and automatic/best-case conditions.
- Every surface string is traversable; unrecognized strings receive a finite
  cost.
- Rough surface cost is per edge, not per meter.
- Door inconvenience is symmetric in both directions.
- `kind: elevator` has no cost or availability semantics.
- Distance is in meters, although the JSON has no explicit unit/version field.
- Static map data is correct and current.
- An additive weighted sum adequately represents preference tradeoffs.

## Design audit against evidence

| V0.2 feature | Current implementation | Evidence from prior work/guidance | Status | Action |
|---|---|---|---|---|
| Attributed graph | Undirected NetworkX nodes/edges | RouteCheckr, personalized sidewalk routing, AccessMap, w4all, and BIM/IFC work all use attributed networks | supported | Retain |
| Distance-only baseline | Dijkstra/NetworkX weighted shortest path | Standard comparison used throughout accessible-routing research | supported | Retain as baseline, not recommended route |
| Hard/soft separation | Remove infeasible edges, optimize remaining graph | Personalized routing and w4all distinguish restrictions from impedance/mitigable barriers | supported | Retain and make profile-specific |
| Explicit inaccessible flag | False excludes an edge | Reasonable representation of surveyed/operational unavailability | reasonable prototype assumption | Add provenance/reason and unknown state |
| Stairs as hard barrier | Any `stairs=true` excluded | w4all and BIM work treat ordinary stairs without a ramp as impassable; ADA accessible routes require appropriate components | supported | Retain; later distinguish ramp/stair-lift cases |
| Door width as hard constraint | Width below 0.80 m excluded | w4all and BIM work use opening width; ADA §404.2.3 gives 815 mm in applicable U.S. contexts | supported concept; weak threshold | Make threshold profile/jurisdiction/scenario metadata; do not claim compliance |
| Slope as soft cost | Penalty only above 0.02; no upper exclusion | Prior routing uses slope both as preference and as user maximum; w4all says steep inclines above user capability should be avoided | partially supported, logically incomplete | Add configurable maximum traversable slope before realistic evaluation |
| Slope penalty shape | Linear excess slope × distance × 100 | Distance-proportional effort is interpretable, but this exact threshold/weight has no source or calibration | reasonable form; unsupported numbers | Keep experimental only; sensitivity-test |
| Surface as soft cost | Fixed `0/2/6/3` per edge | Surface condition is widely modeled; official guidance distinguishes firm/stable/slip-resistant from unusable loose surfaces | supported concept; unsupported implementation | Separate hard traversability from comfort; make soft cost distance-dependent |
| Narrow feasible door penalty | Flat +4 below 0.95 m | Opening width affects effort/comfort in indoor BIM work | reasonable prototype assumption | Validate threshold and penalty with users/scenario |
| Manual-door penalty | Flat +3 | w4all and BIM work support door effort/type/direction as route factors | supported concept; unsupported number | Add operability/force/direction later; validate +3 |
| Automatic-door default | Missing becomes `true` | No evidence that missing door metadata implies automatic/easy operation | unsupported/unsafe default | Represent not-applicable versus unknown explicitly |
| Flat/smooth missing defaults | Missing slope=0 and surface=smooth | Data-quality literature warns that missing attributes determine routing reliability | unsupported/optimistic | Must correct before realistic map evaluation |
| Unknown surface handling | Typos/unknown strings get finite +3; missing becomes smooth | Unknown conditions are not demonstrated traversable | weakly supported | Validate enum and apply explicit unknown-data policy |
| Elevator use | `kind` metadata only, zero special cost | w4all models elevator substitution and operational state; healthcare robotics requires infrastructure integration | weakly supported | Add static status/wait/reliability only when scenario needs it |
| Undirected transitions | Same cost both directions | BIM indoor work shows push/pull door effort can make route direction matter; uphill/downhill also differ | weakly supported | Good V0.3 improvement if real doors/slopes are mapped |
| Weighted additive cost | Sum of non-negative edge costs | Common in RouteCheckr, impedance routing, and indoor minimum-cost graph work | supported prototype method | Label units clearly; test sensitivity and scaling |
| Unnormalized weights | Raw meters plus arbitrary points | RouteCheckr normalizes criteria; other impedance methods calibrate/elicitate weights | weakly supported | Do not optimize yet; quantify dominance and route stability |
| Global configuration | Dataclass can be replaced in code, no user profile/CLI | Prior work strongly supports personal preferences and maximum capability | needs user validation | Define 2–3 explicit study profiles in V0.3, not a universal user |
| Route explanation | Penalties/issues printed and visualized | Interpretability is useful for route choice and design review; BIM tools visualize accessible route quality | supported | Retain; evaluate comprehension later |
| Synthetic map | Nine-node tradeoff graph | Appropriate for unit testing, not ecological validation | supported for V0.2 only | Replace/add realistic scenario in V0.3 |
| Test suite | 15 deterministic software tests | Verifies code logic but not model validity or human utility | supported engineering practice | Add sensitivity/data-quality/scenario tests |

Evidence details and full citations are in [`RELATED_WORK.md`](RELATED_WORK.md).

## Critical cost-function review

### Interpretability

The formula is short, additive, and produces a readable penalty breakdown. This
is a strength. Fixed door penalties naturally represent discrete events, and the
slope term grows with both slope excess and distance.

### Mixed units

Meters, dimensionless slope, and category points are added. This is acceptable
only as a *generalized score* whose weights convert each feature into common
preference units. It is not a physical distance, energy, time, safety
probability, or standards-compliance score. The present label should not invite
those interpretations.

### Dominance and normalization

Weights are not normalized or calibrated. On the demo edge, soft penalties add
18 points to 2.5 m of distance, deliberately dominating an extra 4 m detour.
That makes the demonstration work, but there is no evidence that the same
tradeoff represents a real user. A long rough edge and a short rough edge also
receive the same +6, while splitting one rough corridor into several graph edges
multiplies its cost. Therefore graph authoring—not physical experience—can
change the chosen route.

### Hard constraints

Explicit accessibility, stairs, and door width are true hard filters. They are
not accidentally treated as finite penalties. However, arbitrary steepness and
any surface remain feasible, so physically unusable cases can be mislabeled
“wheelchair-accessible.”

### Missing data and defaults

The defaults favor the edge: flat, smooth, no stairs, no relevant doorway, and
automatic door. This is useful for V0.1 backward compatibility but unsafe as a
data-quality policy. `door_width = null` cannot distinguish “there is no door”
from “there is a door but its width was not measured.” Similarly, missing
surface never receives the configured unknown-surface penalty because the
loader converts it to `smooth` first.

### Complexity

The formula is not unnecessarily complex. The problem is semantics and
calibration, not algorithmic sophistication. V0.3 should improve data states,
constraints, and evaluation before adding more criteria or a more advanced
optimizer.

## Change classification

### A. Must fix before V0.3 realistic evaluation

1. **Represent missing data explicitly.** Distinguish `not_applicable`, known
   values, and `unknown`; apply a documented conservative or route-warning
   policy instead of converting unknown conditions to ideal ones.
2. **Add a profile-specific maximum slope hard constraint.** Retain a soft
   penalty below that maximum, but do not call arbitrarily steep edges
   accessible.
3. **Correct surface semantics.** Separate an untraversable surface from a
   traversable-but-inconvenient surface, and make ongoing surface inconvenience
   proportional to distance so graph segmentation cannot change the result.
4. **Clarify generalized-cost units and parameter provenance.** Label the output
   a score, record units/schema version in map data, and mark every threshold as
   sourced guidance, scenario measurement, engineering choice, or user value.

These corrections should be reviewed before implementation; this audit does not
change V0.2.

### B. Good improvements but not urgent

- Use directed transitions for uphill/downhill slope and push/pull door effort.
- Model door force, opening direction, threshold, maneuvering clearance, and
  whether the door is actually operable; automatic/manual alone is coarse.
- Model static elevator availability, expected wait, and alternate routes where
  elevators are in scope.
- Validate surface values against an enum and reject typos at load time.
- Attach source, collection date, confidence, and reviewer fields to surveyed
  attributes.
- Add boundary tests, map-schema tests, alternate-route enumeration, and
  explanation-consistency tests.
- Offer multiple candidate routes/Pareto tradeoffs rather than only one weighted
  sum after the basic model is validated.

### C. Prototype assumptions to validate with users

- Minimum/comfortable door widths for specific chairs and users.
- Comfortable and maximum slope.
- Detour tolerance versus slope, surface, door effort, and elevator use.
- Whether manual doors are inconveniences, assistance-dependent, or infeasible.
- Surface categories and relative effort over distance.
- Elevator wait/reliability preferences.
- Weight values and whether an additive model matches user choices.
- Which route explanations residents and caregivers understand and trust.
- Whether caregiver workload is affected; it is not measured by V0.2.

### D. Future features—not for V0.3 implementation

- Real-time localization, SLAM, BLE, Wi-Fi positioning, or computer vision.
- Dynamic obstacle perception and replanning.
- ROS or autonomous wheelchair control.
- Mobile application or cloud backend.
- Live elevator/door/building-system integration.
- Multi-floor navigation and emergency routing.
- Care workflow dispatch or clinical-system integration.

## Proposed V0.3 — Realistic Scenario + Evaluation Preparation

### Objective

Move from a toy demonstration to a credible, reproducible single-floor
assisted-care scenario while correcting the minimum data/cost semantics needed
for evaluation. Produce evidence about route behavior and parameter sensitivity,
not a claim of real-world safety.

### User story

> As a wheelchair user or caregiver in an assisted-care residence, I want to
> compare feasible routes between a resident room, dining/common area, restroom,
> activity room, and care station, understand each route's tradeoffs, and flag
> uncertain map information before relying on the recommendation.

### Technical scope

1. Add a de-identified or clearly synthetic but realistically structured
   single-floor assisted-care map with corridors, measured doorways, meaningful
   room transitions, at least one infeasible shortcut, and multiple feasible
   tradeoffs.
2. Version the map schema and represent known, unknown, and not-applicable
   accessibility attributes plus units and provenance.
3. Introduce named mobility profiles with minimum doorway width, comfortable
   and maximum slope, surface traversability, and a missing-data policy.
4. Correct distance-dependent surface scoring and keep a component-level cost
   breakdown.
5. Define several route-comparison scenarios and an evaluation script/report.
6. Run one-at-a-time and small-grid sensitivity analysis over the existing
   weights/thresholds; do not fit or optimize weights yet.
7. Prepare a short user/caregiver review protocol and data sheet. Conducting a
   human-subject study should follow course/institutional guidance; V0.3 can
   prepare rather than presume approval.

### Files likely to change

```text
data/assisted_care_map.json           realistic scenario map
data/schema.md or schema JSON         units, required fields, unknown semantics
src/wheelchair_navigation/map_graph.py
src/wheelchair_navigation/routing.py
src/wheelchair_navigation/evaluation.py
scenarios/v03_routes.json             origin/destination/profile cases
tests/test_map_graph.py
tests/test_routing.py
tests/test_evaluation.py
docs/V03_EVALUATION_PLAN.md
README.md
```

The existing toy map should remain as a compact regression fixture.

### Evaluation metrics

- Hard-constraint violations: target zero for every recommended accessible
  route.
- Route distance and detour ratio versus geometric shortest path.
- Generalized cost and per-component penalty breakdown.
- Unknown-attribute exposure: count/length and warnings per candidate route.
- Map completeness: proportion of relevant doors, slopes, and surfaces measured
  or explicitly marked not applicable.
- Route stability: how often the chosen route changes under documented parameter
  perturbations.
- Alternative diversity/overlap between shortest, accessible-shortest, and
  wheelchair-optimal routes.
- Explanation completeness: every cost and exclusion traceable to map data and
  configuration.
- Runtime for each scenario (engineering check, not the primary outcome).
- Planned later user measures: perceived feasibility, preference, explanation
  clarity, confidence, and caregiver relevance.

### Acceptance criteria

- A realistic single-floor map and at least three meaningful origin/destination
  scenarios are documented and reproducible.
- All routing-relevant fields have units, provenance, and an explicit
  known/unknown/not-applicable state.
- No edge exceeding a profile's hard capability is returned as accessible.
- Splitting an edge without changing physical attributes does not change total
  distance-dependent surface cost.
- Every recommended route includes distance, generalized score, component
  breakdown, and uncertainty warnings.
- A sensitivity report shows which parameters can change route selection.
- Automated tests cover missing-data policy, maximum slope, surface
  proportionality, scenario outputs, and V0.2 backward compatibility.
- Documentation explicitly states that scenario and weights are not safety or
  accessibility certification.

### Risks

- A synthetic “realistic” floor may still encode designer bias; label it clearly.
- Actual facility plans may be unavailable, sensitive, outdated, or difficult
  to measure.
- Small user samples cannot establish universal weights.
- Conservative unknown-data handling may produce no route; that is preferable
  to silently asserting accessibility, but the UI/report must explain it.
- Weight sensitivity may reveal route instability, requiring profile elicitation
  or presentation of alternatives rather than immediate tuning.
- Scope may drift toward localization or robotics; keep V0.3 offline and static.

### Evidence supporting this scope

- Neis and Zielstra show that accessibility routing quality depends on attribute
  completeness and quality.
- w4all begins with an in-building barrier survey and reduced-mobility
  requirements, including slope, door operability, and elevator state.
- Strug and Ślusarczyk show that indoor direction, doors, and transition costs
  matter and that coefficient selection remains difficult.
- RouteCheckr and personalized wheelchair routing show that user weights can
  change route selection and should be evaluated rather than assumed.
- Smart-wheelchair studies show the importance of task/user evaluation, while
  also confirming that robotic execution can remain a later independent layer.

## Recommended next implementation steps

No implementation should begin until this audit is reviewed. If approved:

1. Agree on V0.3's assisted-care scenario and whether its map is measured or
   explicitly synthetic.
2. Approve missing-data policy and a versioned data dictionary.
3. Approve the four must-fix model corrections without selecting final weights.
4. Define three route scenarios and two or three named prototype profiles.
5. Implement schema/model corrections with tests while retaining the V0.2 toy
   map as regression coverage.
6. Add evaluation and sensitivity reports.
7. Review results with wheelchair users/caregivers if feasible and permitted,
   then tune or redesign weights based on evidence.

