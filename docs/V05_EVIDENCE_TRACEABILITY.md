# V0.5 evidence-to-implementation traceability

This matrix links the V0.4 participant-literature synthesis to V0.5 code. It
does not turn secondary evidence into validation of this prototype. “Supported”
means the concept appears in published participant evidence; it does not mean
our representation, cutoff, coefficient, or recommendation is correct.

| Model concept | Supporting evidence | Implementation choice | Exact value validated? | Remaining gap |
| --- | --- | --- | --- | --- |
| Stairs | A02, A04, A05, A07, A08, A10, and A15 report avoidance, restriction, or reversal | Known `stairs: true` is a hard constraint | **No**; Boolean treatment is a prototype choice | Personal workarounds, lifts, assistance, and feature status |
| Slope | A01, A03–A05, A10–A12, and A15 connect grade/cross-slope with effort, control, or choice | `max_slope` hard limit plus distance-scaled soft penalty above `comfortable_slope` | **No** threshold or weight is validated | Direction, cross-slope, device, strength, fatigue, and acceptable burden |
| Surface | A01–A06, A08, A11–A13, and A15 report effort, vibration, fear, or traversal effects | Named categories with distance-scaled factors; `untraversable` can be hard | **No** category factor is validated | Material/condition measurement and person-specific consequences |
| Door width | A01, A05–A07, A11/A12, and A13 identify width and maneuvering constraints | `min_door_width` hard limit and `comfortable_door_width` soft threshold | **No** cutoff is validated | Device dimensions, approach angle, corridor width, and turning space |
| Manual doors | A04–A08 and A13 report heavy, manual, fast-closing, unpowered, or failed doors | `automatic_door: false` adds a fixed manual-door penalty | **No** penalty is validated | Force, timing, direction, controls, assistance, and current operation |
| Personalization | A01, A03, A11–A13, A15, and B01 show differences by person, device, skill, confidence, and assistance | Three immutable synthetic `MobilityProfile` examples | **No** profile name or value is validated | Direct preference elicitation without assuming archetypes |
| Unknown information | A02, A03, A10, A15, and A16 support planning, familiarity, alerts, and confirmation | Explicit unknown state, named policy, penalty, exposure, provenance, and coverage report | **No** policy or penalty is validated | Whether users prefer rejection, verification, assistance, or conditional use |
| Detour tradeoff | A10 documents obstacle-avoiding detours; A12 and A15 provide direct but mixed choices | Generalized-cost routing may select a longer feasible path and reports distance/cost | **No** acceptable detour or recommendation is validated | Indoor assisted-care choices for the actual scenario and explanation |

Study IDs and population/method details are defined in
[V04_LITERATURE_USER_EVIDENCE.md](V04_LITERATURE_USER_EVIDENCE.md). The
concept-versus-model analysis is in
[V04_LITERATURE_VS_MODEL.md](V04_LITERATURE_VS_MODEL.md), and unresolved direct
validation is retained in
[V04_REMAINING_EVIDENCE_GAPS.md](V04_REMAINING_EVIDENCE_GAPS.md).

## Traceability layers

1. **Concept evidence:** published participant studies indicate that an
   attribute or tradeoff can matter.
2. **Implementation choice:** V0.3/V0.5 represents that concept with a field,
   constraint, cost term, profile, or report.
3. **Numerical choice:** thresholds, weights, factors, and freshness cutoffs
   remain prototype configuration unless a source explicitly validates them.
4. **Future validation:** intended users and facility workflows must still test
   route agreement, comprehension, acceptable uncertainty, maintenance, and
   adoption.

V0.5 improves auditability across these layers. It does not promote Level 1
literature findings or Level 3 prototype behavior to Level 2 validation with
this project's own users.
