# V0.4 participant literature compared with V0.3

This document compares Level 3 prototype concepts with Level 1 secondary
evidence from published participant studies. It does not validate numerical
parameters and does not authorize implementation changes.

Study IDs refer to
[V04_LITERATURE_USER_EVIDENCE.md](V04_LITERATURE_USER_EVIDENCE.md).

## Current concepts

| V0.3 concept | Participant evidence | Evidence strength | Current model implication |
| --- | --- | --- | --- |
| Distance | Distance was considered in A01, A03, A11/A12, and B01; A12/A15 show that shortest routes are sometimes chosen and sometimes traded for safety/access | **Strong relevance; no universal weight** | Keep distance explicit. Weight `1.0` is synthetic and must not be interpreted as a human effort unit |
| Stairs | Steps/stairs caused infeasibility, reversal, avoidance, or restricted movement in A02, A04, A05, A07, A08, A10, and A15 | **Strong** | Keep known stairs as a hard-constraint concept. Individual workarounds do not make the current Boolean clinically validated |
| Slope | Grades/cross-slopes affected burden, control, safety, and independent movement in A01, A03–A05, A10–A12, and A15 | **Strong concept; thresholds unresolved** | Keep slope and profile sensitivity. Do not derive `0.04`/`0.06` thresholds or weights from literature |
| Door width | Narrow entrances/doorways and maneuvering space appeared in A01, A05–A07, A11/A12, and A13 | **Moderate–strong** | Keep doorway width; document that corridor width, approach angle, turning space, device size, and carried items are separate factors |
| Manual doors | Heavy, manual, fast-closing, unpowered, or failed automatic doors appeared in A04–A08 and A13 | **Strong concept** | Keep operation difficulty. A Boolean cannot represent force, closer timing, control location, opening direction, or current failure |
| Surface | Uneven, soft, jointed, poorly maintained, or transitional surfaces affected effort, vibration, fear, or traversal in A01–A06, A08, A11–A13, and A15 | **Strong concept; cost unresolved** | Keep distance-dependent surface exposure. Category factors and linearity remain synthetic |
| Unknown-data exposure | A02 reports reluctance around unfamiliar routes; A03/A10/A15 show planning/familiarity strategies; A16 supports advance alerts and confirmation | **Moderate–strong importance; policy unresolved** | Keep unknown reporting separate. Literature does not choose allow-with-penalty, reject, verify, or request-assistance behavior |
| Personalization | A01/A03/A11–A13/A15 show differences by device, skill, strength, confidence, assistance, and context; A11 had no consensus among individual criteria | **Strong concept; profiles unresolved** | Keep the ability to express different constraints/preferences. Do not claim the three profile names or values represent validated user groups |
| Detour tolerance | A12 and A15 provide direct but mixed route choices; A10 documents obstacle-avoiding detours | **Moderate conceptual support; quantity unknown** | Keep longer alternatives and report distance. Do not impose a universal acceptable ratio or claim the 17 m route is preferred |

## Participant-supported concepts missing from V0.3

These are research findings, not an implementation backlog.

| Missing concept | Participant evidence | Classification for future work | Reason not added in V0.4 |
| --- | --- | --- | --- |
| Temporary blockage and current feature availability | A07, A13, A15 | **Likely important now** | V0.3 is static; data source and update process are unresolved, and live obstacles remain out of scope |
| Data age, provenance, and verification | A02, A15, A16 | **Likely important now** | Literature supports trustworthy information but not who verifies facility data |
| Assistance required and available | A05, A08–A10, A14, A15 | **Likely important now** | Feasibility can depend on another person, but role and availability require local workflow evidence |
| Corridor width, approach geometry, and turning space | A05, A07, A13 | **Likely important now** | Door width alone cannot represent maneuvering; no validated representation or facility data yet |
| Thresholds/level transitions | A04–A06, A11–A13 | **Likely important now** | Often distinct from broad surface condition; categories and measurement need definition |
| Route simplicity, landmarks, and confirmation cues | A03, A11/A12, A16 | **Possible future concept** | Strong information need outdoors, but relevance to a small familiar care interior is unknown |
| Familiarity and predictability | A02, A03, A10, A15 | **Possible future concept** | Familiar routes alter choice, but V0.3 has no user history and V0.4 adds no behavior tracking |
| Effort, fatigue, discomfort, and battery state | A03–A05, A11/A12 | **Possible future concept** | Generalized cost is not a validated measure of any of these states |
| Elevator status | A05, A07, A10, A13 | **Possible future concept** | Important in facilities, but multi-floor/live-status routing is explicitly out of scope |
| Crowds and interaction with moving people | A04, A11–A13, A15 | **Possible future concept** | Dynamic obstacle and real-time routing are out of scope |
| Resident/staff authority and control | A09, A10, A14 | **Workflow requirement, not edge cost** | Must be resolved through context and governance work rather than silently encoded in routing |

## Personalization finding

The literature strongly rejects a monolithic “wheelchair-accessible for
everyone” interpretation. Manual versus power devices, dimensions, control
skill, strength, slope direction, familiarity, confidence, fatigue, and
assistance can change a route judgment. The Kumamoto program provides the most
direct evidence: five individual preference sets did not converge, and
participant-selected routes did not consistently match a single low-burden
route.

That evidence supports the **concept** of personal constraints and preferences.
It does not support the names `balanced`, `slope_sensitive`, and
`door_sensitive`, their cutoff values, or their cost coefficients. Those remain
synthetic demonstration profiles.

## Assisted-care finding

The context is plausible because A05, A07, A09, A10, and A14 document real
residential-care mobility barriers, assistance dependence, variable autonomy,
and staff practices. B02 independently links personal, device, environmental,
and assistance factors with residents' life-space mobility.

The workflow is not uniform:

- some residents move and decide independently;
- some make shared decisions or learn routes with staff;
- some require another person to propel, position, or accompany them;
- staff availability and policy can determine whether movement happens.

Therefore, resident-primary/caregiver-secondary is a defensible starting
hypothesis, not a universal fact. Facility staff remain a likely stakeholder
and data steward, but the literature does not establish that they would own or
maintain this project's map.

## Model conclusion

No routing change is justified during V0.4. The literature improves confidence
that the attribute set addresses real problems, while increasing caution about
universal weights, binary labels, static data, and a single operator. The next
decision should concern evidence and workflow—not parameter tuning.
