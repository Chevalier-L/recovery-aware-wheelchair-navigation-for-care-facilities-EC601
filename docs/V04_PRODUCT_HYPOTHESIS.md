# V0.4 product hypothesis

Status: secondary-evidence synthesis, 2026-09-28. This document does not claim
that the product has been validated with primary users.

## Evidence-level convention

| Level | Meaning in V0.4 | Current status |
| --- | --- | --- |
| Level 1 | Public secondary evidence: published studies, public interviews, advocacy research, and public user discussions | Collected and synthesized in V0.4 |
| Level 2 | Direct primary evidence collected by this project: interviews and route-choice tests | Not yet collected |
| Level 3 | Prototype behavior: V0.3 maps, scenarios, tests, and routing output | Demonstrated technically, not evidence of user value |

The levels answer different questions. Level 1 suggests what problems may
matter, Level 2 tests whether those conclusions transfer to the intended users,
and Level 3 shows only what the prototype currently does.

## Current hypothesis

For a wheelchair-using resident moving through an assisted-care or nursing-home
environment, the shortest geometric path may be infeasible, unexpectedly
difficult, or dependent on assistance. A route planner that exposes physical
barriers, effort-related tradeoffs, personalization, and incomplete data may
help the resident—or a caregiver acting with them—choose a more suitable route
before starting.

This is a hypothesis, not a finding. Public evidence supports the general
problem of wheelchair route barriers and unreliable accessibility information.
It does not yet establish demand for this exact indoor product in a care
facility.

## Target environment

The working target is a manually mapped, single-floor assisted-care or
nursing-home environment: resident rooms, corridors, dining and activity
spaces, nursing stations, doors, ramps, stairs, and elevators.

This setting is an **assumption under test**. Residential-care studies report
door, threshold, surface, corridor, elevator, and assistance barriers, but no
source in the current corpus validates the V0.3 workflow as a desired product.

## Possible users and roles

| Role | Hypothesized need | Evidence status |
| --- | --- | --- |
| Wheelchair user / resident | Make or participate in route choices; avoid barriers; understand effort and uncertainty; preserve autonomy | Strongest Level 1 support for experiencing the problem; interaction with this prototype still unvalidated |
| Caregiver / nursing assistant | Co-plan or execute movement when a resident needs assistance; understand why one route is more suitable | Level 1 evidence supports an assistance role, but not yet a routine need for a routing interface |
| Facility staff | Maintain map facts, closures, door/elevator status, or accessibility records | Plausible operational role; weak direct evidence in this corpus for ownership of route data |

Preliminary recommendation: treat the wheelchair-using resident as the primary
user and the caregiver as a distinct secondary/co-user. For residents who do
not independently propel or select routes, the caregiver may operate the tool,
but the resident remains the person who experiences the route and bears much of
the cost of a poor recommendation. This role split requires Level 2 validation.

## Hypothesized problem, workaround, and benefit

### Problem

The route that is shortest may include stairs, an unacceptable slope or width,
a difficult surface, a problematic door, a blocked corridor, an unavailable
elevator, or incomplete accessibility information. The effect depends on the
person, wheelchair, energy, assistance, and facility state.

### Current alternatives or workarounds

Likely workarounds include memory and familiar routes, trial and error, asking
staff or companions, taking a known detour, calling ahead, visually inspecting
the route, or relying on generic directions. These practices appear across
Level 1 sources, but their frequency inside the intended facilities is not yet
known.

### Expected benefit

The hypothesized benefit is a more informed choice among indoor routes: reject
known hard barriers, compare distance with effort-related attributes, show why
a recommendation was made, and disclose where map data is unknown. The project
does not claim clinical safety, autonomous navigation, guaranteed
accessibility, or staffing reduction.

## Current Level 3 technical capability

V0.3 can:

- load a manually authored, static, single-floor JSON map into NetworkX;
- calculate physical shortest, accessible-shortest, and generalized-cost paths;
- apply hard constraints for explicit inaccessibility, stairs, maximum slope,
  minimum door width, and untraversable surface;
- apply soft costs for distance, slope, surface, door difficulty, and unknown
  data;
- compare three synthetic mobility profiles;
- distinguish known, unknown, and not-applicable map attributes;
- explain cost components, hard-constraint reasons, and unknown exposure;
- reproduce three synthetic scenarios and visualize routes with Matplotlib.

These capabilities are implementation facts. The maps, thresholds, weights,
profiles, and recommendations remain synthetic and unvalidated.

## Claims ledger

### Known facts

- V0.3 is tagged, tested, and provides the Level 3 capabilities above.
- Its assisted-care map is synthetic, not a surveyed facility.
- The project has not collected Level 2 interviews or route choices.
- V0.3 does not perform localization, live obstacle detection, or live facility
  status updates.

### Evidence-backed Level 1 observations

- Wheelchair and wheeled-mobility users report that slopes, surfaces, steps,
  width, doors, and environmental obstacles can affect mobility.
- Unfamiliar or incomplete accessibility information can add planning burden,
  uncertainty, avoidance, and loss of confidence.
- User capability, wheelchair type, and assistance change how a barrier is
  experienced; a single universal accessibility judgment is questionable.
- Residential-care evidence identifies doors, thresholds, corridor obstacles,
  elevators, limited turning space, and dependence on support as relevant.

See [V04_ONLINE_USER_EVIDENCE.md](V04_ONLINE_USER_EVIDENCE.md) for sources and
limitations.

### Assumptions

- Within-facility route choice occurs often enough to justify a planner.
- The resident can and wants to participate in route selection.
- A caregiver would use route information when supporting a resident.
- Facilities can provide sufficiently accurate map data without excessive
  maintenance burden.
- The current attribute set captures enough of the decision to be useful.

### Unvalidated hypotheses

- A generalized-cost recommendation will match real resident preferences.
- Residents will accept a longer route when its relevant barriers or effort are
  lower.
- The current three synthetic profiles approximate meaningful preference
  differences.
- Explicit unknown-data exposure will change choices or improve trust.
- Assisted-care or nursing-home deployment is a better near-term context than
  hospitals, campuses, or community navigation.

## Product decision for the literature-based V0.4 phase

Do not change routing behavior. Use published participant studies as Level 1
secondary evidence to answer problem-level questions and narrow the remaining
gaps. Level 2 work on user role, local context fit, exact recommendation fit,
detour tolerance, explanation, and response to uncertainty is explicitly
deferred rather than treated as completed.
