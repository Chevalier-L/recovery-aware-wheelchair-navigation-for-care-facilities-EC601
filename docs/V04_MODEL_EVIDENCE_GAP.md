# V0.4 model–evidence gap

This document records the initial broad-source comparison. The focused
participant-literature reassessment is in
[V04_LITERATURE_VS_MODEL.md](V04_LITERATURE_VS_MODEL.md) and should be used for
the current V0.4 conclusion.

This comparison uses Level 1 source IDs from
[V04_ONLINE_USER_EVIDENCE.md](V04_ONLINE_USER_EVIDENCE.md). V0.3 behavior is
Level 3 prototype evidence. Neither level substitutes for Level 2 interviews
with intended users.

## V0.3 attributes compared with Level 1 evidence

| V0.3 attribute | Online evidence | Strength | Decision before primary research |
| --- | --- | --- | --- |
| Distance | Distance mattered in E04, while E09/E11/E12/E13 show that access failures create detours or reversal | Moderate | **Keep.** Ask what detour is acceptable; do not assume distance weight `1.0` is meaningful to users |
| Stairs | Steps/stairs repeatedly made routes infeasible or forced reversal in E02, E05–E09, and E11 | Strong | **Keep** as a hard-constraint concept; do not claim every user's workaround is identical |
| Slope | Slope/ramps appeared across nine sources and consequences varied by user/device | Strong concept; weak thresholds | **Keep** slope and profile sensitivity; **question** all current numerical thresholds and weights |
| Doorway width | Path width, narrow passages, elevator size, and turning space appeared across six sources | Moderate–strong concept | **Keep** door width; **question** thresholds and distinguish doorway width from corridor/turning space in later research |
| Surface | Uneven, soft, damaged, jointed, or transitional surfaces appeared across nine sources | Strong concept; weak categories/weights | **Keep** distance-dependent surface cost; validate categories and perceived burden before tuning |
| Manual door | Heavy, manual, unpowered, fast-closing, or badly controlled doors appeared across six sources | Strong concept | **Keep** door-operation penalty; later ask whether force, closer timing, direction, and control position matter more than a Boolean |
| Unknown-data exposure | E02, E10, and E11 especially support advance, reliable access information; E01/E03/E12 reinforce the issue | Strong need for transparency; policy unvalidated | **Keep** separate unknown reporting. **Question** whether users prefer penalty, rejection, verification, or an alternative route |

No row validates V0.3's generalized-cost scale. The online evidence supports
the presence of attributes, not their coefficients or clinical meaning.

## User-important factors not currently modeled

| Factor | Evidence | Classification | Reason for classification |
| --- | --- | --- | --- |
| Temporary corridor blockage and feature availability | E08, E10–E12 | **Likely important now** | Carts, clutter, crowds, and unavailable features can invalidate an otherwise good route; first test importance and feasible data ownership |
| Data freshness, provenance, and last verification | E01, E02, E10, E11 | **Likely important now** | Unknown or incorrect information creates planning burden; a static value alone does not communicate trustworthiness |
| Assistance required and assistance availability | E01, E06, E09, E11, E14 | **Likely important now** | In residential care, feasibility may depend on another person; this also affects the primary/co-user decision |
| Corridor width and turning space | E06, E08, E11–E13 | **Likely important now** | Door width alone does not represent maneuvering room or narrow corridors |
| Thresholds and small vertical transitions | E05–E08, E13 | **Likely important now** | Sources distinguish wheel-catching thresholds from general surface condition; test whether users treat them separately |
| Elevator operational status and usability | E06, E08, E13 | **Possible future feature** | Important where elevators exist, but V0.4 remains single-floor and does not add live or multi-floor routing |
| Physical effort, fatigue, pain, and battery use | E03–E06, E12 | **Possible future feature** | Generalized cost is only a proxy; individualized measurement may be burdensome and requires careful validation |
| Route familiarity, landmarks, and cognitive/orientation demand | E02, E03, E11 | **Possible future feature** | Relevant to predictable navigation, but not yet sufficiently studied for the intended resident population |
| Crowdedness and real-time dynamic obstacles | E05, E11 | **Possible future feature** | Evidence exists, but sensing and dynamic routing are explicitly outside V0.4 scope |
| Rest points and accessible facilities along a route | E11 | **Insufficient evidence** | Mentioned in broad disability evidence but not enough indoor wheelchair-specific support in this corpus |

The classifications guide research priority, not implementation. No missing
factor is added to the software in V0.4.

## Primary-user re-evaluation

### Who experiences the problem most directly?

The wheelchair user/resident experiences the surface, slope, doorway,
uncertainty, effort, discomfort, loss of independence, or failed route. Level 1
evidence most strongly represents this perspective.

### Who makes route decisions?

For independent users, the resident likely decides. E01, E06, and E14 show a
range from independent to assistance-dependent mobility. For some residents,
the route is therefore a joint decision or is operationally selected by a
caregiver. The frequency of each pattern in the intended facility is unknown.

### Who bears the cost when information is wrong?

The resident bears the direct mobility, effort, discomfort, loss-of-autonomy,
or stuck-route cost. A caregiver may bear extra time, physical work, replanning,
and responsibility. Facility staff may bear operational and data-maintenance
costs.

### Who would interact with the system?

Not yet known. A resident may use it directly; a caregiver may use it with or
for the resident; facility staff may maintain information. Online evidence
does not settle interface ownership.

### Preliminary recommendation

Use a **two-role model**:

1. **Primary user and beneficiary: wheelchair-using resident.** Design route
   choices around the resident's stated capabilities and preferences.
2. **Secondary/co-user: caregiver or nursing assistant.** Include this role
   when assistance is needed or the caregiver executes the trip.

Facility staff are an operational stakeholder/data steward candidate, not the
primary user, unless Level 2 evidence shows that residents do not make route
choices and caregivers are the consistent operator.

## Evidence-based mission sentence candidates

### Candidate 1 — recommended

For **wheelchair-using residents who need to choose a suitable path through an
assisted-care facility**,
**Recovery-Aware Wheelchair Navigation for Care Facilities** is an
**explainable route-planning prototype** that **compares feasible routes using
accessibility attributes, personal mobility preferences, and disclosed data
uncertainty**. Unlike **relying only on memory, trial and error, staff knowledge,
or generic shortest-path directions**, it **makes route barriers and tradeoffs
visible before a route is chosen**.

Why recommended: it centers the person who experiences the route, describes
the current prototype accurately, and does not claim safety or validated
outcomes.

### Candidate 2

For **wheelchair users navigating unfamiliar indoor routes**,
**Recovery-Aware Wheelchair Navigation for Care Facilities** is an
**accessibility-aware decision aid** that
**shows how distance, slope, surfaces, doors, and uncertainty differ between
routes**. Unlike **a generic shortest-path map**, it **explains why a longer
route may be more suitable for a particular user**.

### Candidate 3

For **residents and caregivers who jointly plan wheelchair movement inside a
care facility**, **Recovery-Aware Wheelchair Navigation for Care Facilities** is
a **shared route-comparison tool** that **makes known barriers, effort-related
factors, and missing information explicit**. Unlike **informal route knowledge
alone**, it **provides a consistent basis for discussing route options**.

Candidate 3 should replace Candidate 1 only if Level 2 evidence shows that
route selection is usually collaborative or caregiver-operated.

## Remaining Unknowns Requiring Primary Research

Public evidence cannot answer these questions confidently:

1. Do wheelchair-using residents make meaningful route choices inside the
   target facilities, and how often?
2. Would the exact V0.3 recommendations match their choices and reasons?
3. What maximum detour—absolute distance or ratio—is acceptable for avoiding a
   difficult but traversable segment?
4. Is a route with unknown accessibility data acceptable, conditionally
   acceptable, or rejected until verified?
5. Which of slope, doorway, surface, threshold, assistance, and familiarity
   matters most in this setting and for a specific person?
6. Do the three synthetic profiles express recognizable differences, or would
   users describe preferences in another way?
7. Do caregivers want the same recommendation as residents, and what route
   explanation do they need?
8. Who notices, records, verifies, and updates blocked corridors, door status,
   surfaces, and other map facts?
9. Is assisted-care/nursing-home movement a better deployment problem than a
   hospital, rehabilitation center, campus, or community setting?
10. Would a resident interact directly with a route tool, use it with a
    caregiver, or benefit only through staff workflow?

These questions were used to focus the participant-literature review in
[V04_LITERATURE_USER_EVIDENCE.md](V04_LITERATURE_USER_EVIDENCE.md). Questions
that the literature still cannot answer are retained in
[V04_REMAINING_EVIDENCE_GAPS.md](V04_REMAINING_EVIDENCE_GAPS.md) for later Level
2 validation. They are not reasons to change V0.3 now.
