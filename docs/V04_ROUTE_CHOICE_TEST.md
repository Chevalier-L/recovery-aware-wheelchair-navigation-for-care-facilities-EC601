# V0.4 route-choice test

Status: deferred formative Level 2 research protocol. It is documented for
future use but is not being administered in the current literature-based phase.
The route facts and recommendations come from the synthetic V0.3 prototype
(Level 3); participant choices and explanations have not been collected by this
project.

## Purpose and limits

This test asks whether intended users understand and agree with three decisions
represented by V0.3: rejecting a physically shorter route with stairs,
accepting a longer route to reduce effort-related costs, and responding to
unknown accessibility data. It is not a safety test, clinical assessment, or
statistical validation. Two or three sessions can reveal mismatches and improve
the next study, but cannot establish prevalence.

Do not change weights or thresholds during a session. Record disagreement as
evidence. Any future parameter change must follow synthesis across participants,
not an attempt to make one result look better.

## Participant-facing procedure

For each test:

1. Describe the origin, destination, and route facts without showing the V0.3
   generalized-cost score or recommendation.
2. Ask the participant to choose a route, explain the choice, rate confidence
   from 1 (very unsure) to 5 (very sure), and say what missing fact would matter.
3. Reveal the prototype recommendation and its plain-language reasons.
4. Ask whether the recommendation is acceptable, what it got right or wrong,
   and whether the explanation would change the decision.
5. Record the choice before and after the reveal. Do not persuade the
   participant or describe one choice as correct.

Alternate the order of route cards between sessions where practical. Ask the
resident first when a resident and caregiver participate together, then invite
the caregiver's view so the resident's answer is not replaced.

## Test A — shortest route versus route without stairs

This uses V0.3 Scenario 1, `infeasible_shortest_path`.

| Route card | Path | Facts shown before recommendation |
| --- | --- | --- |
| A1: shortest | entrance → lobby → stairs landing → dining room | 10 m; includes two consecutive stair edges; each stair edge violates the balanced profile's hard stair constraint |
| A2: step-free | entrance → lobby → main junction → dining entry → dining room | 16 m; no known hard-constraint violation; one 5 m segment has unknown surface; dining-room door operation is unknown |

V0.3 recommends A2 because A1 is infeasible under the prototype profile. Its
report counts **two violating edges and two violation reasons**: one
`contains stairs` reason on each of the two stair edges. A2 must not be
described as fully known or guaranteed accessible.

Questions after the standard choice:

- Would you ever attempt A1? Under what conditions, if any?
- Does the 6 m detour affect the choice?
- Who would you ask, or what would you verify, before using A2?
- Is “stairs” alone a sufficient explanation for rejecting A1?

Evidence sought: whether stair avoidance is a recognizable hard-feasibility
decision; whether uncertainty on A2 changes acceptance; and whether the
explanation is understandable.

## Test B — shorter difficult route versus longer smoother route

This uses V0.3 Scenario 2, `comfort_cost_tradeoff`.

| Route card | Path | Facts shown before recommendation |
| --- | --- | --- |
| B1: shorter | resident room A → west junction → lounge passage → activity room | 11 m; 4 m moderate surface followed by 4 m difficult surface; final 0.86 m manual doorway; no balanced-profile hard violation |
| B2: longer | resident room A → west junction → main junction → nurse station → activity room | 17 m; smooth surfaces; final 1.00 m automatic doorway; no balanced-profile hard violation |

Under V0.3, both routes are feasible. The balanced-profile generalized costs
are 21 for B1 and 17 for B2, so the prototype recommends B2 despite its 6 m
extra distance. Do not show those scores until after the participant has
chosen; they are synthetic model outputs, not meaningful units of human effort.

Questions after the standard choice:

- Which fact drove the choice: distance, surface, door width, door operation,
  or something else?
- Would your answer change today because of fatigue, pain, battery, assistance,
  urgency, or familiarity?
- Starting from the 6 m difference, how much more or less detour would change
  the choice? Capture the participant's words; do not convert one answer into a
  routing weight.

Evidence sought: whether a longer but smoother/easier route is credible,
whether the modeled reasons match the participant's reasons, and which omitted
context changes the decision.

## Test C — known route versus route with unknown data

This is a controlled research comparison derived from Scenario 1. It is not a
claim that both alternatives currently exist in the synthetic map.

| Route card | Facts shown before recommendation |
| --- | --- |
| C1: confirmed route | 18 m; confirmed step-free; confirmed smooth surfaces; confirmed 1.00 m automatic doorway; survey date supplied |
| C2: shorter, incomplete record | 16 m; no known hard violation; surface is unknown for 5 m; operation of the 1.00 m dining-room door is unknown; survey date not supplied |

Do not label C2 accessible or inaccessible. In the current prototype policy,
unknown facts do not make an edge automatically accessible or inaccessible:
the route remains eligible, receives explicit uncertainty costs, and reports
unknown exposure separately. That policy is itself under test.

Questions after the standard choice:

- Which route would you choose, and how confident are you?
- What do “unknown surface” and “unknown door operation” mean to you?
- Would you proceed, ask someone, inspect the route, request assistance, or take
  the 2 m longer confirmed route?
- Does the age or source of the information change your answer?
- Which unknown fact is most important to resolve?

Evidence sought: whether unknown exposure changes choice or confidence,
whether participants distinguish unknown from safe and unsafe, and what action
they want the system to support.

## Observation record

Use one row per test and participant.

| Field | Record |
| --- | --- |
| Participant code and role | Resident wheelchair user / caregiver / staff; no name |
| Relevant mobility context volunteered | Device, assistance, or context only if the participant chooses to share it |
| Initial route choice and confidence (1–5) |  |
| Reasons in participant's words |  |
| Missing or distrusted facts |  |
| Prototype recommendation accepted? | Yes / no / conditional, with reason |
| Choice or confidence after reveal |  |
| Assistance or verification action |  |
| Repeated omitted/misrepresented factor |  |
| Researcher notes | Separate observation from interpretation |

## Interpretation rules

- Agreement shows recommendation fit for that decision and participant only;
  it does not validate the algorithm.
- Disagreement is a useful finding, not a failed participant.
- If at least two participants reject the same recommendation for the same
  omitted or misrepresented factor, pause V0.5 implementation and revisit the
  model hypothesis.
- If resident and caregiver choices differ, preserve both and identify who
  normally makes the real decision.
- Summarize choices, confidence, reasons, unknown-data actions, and repeated
  factors separately. Do not infer population percentages from 2–3 sessions.
