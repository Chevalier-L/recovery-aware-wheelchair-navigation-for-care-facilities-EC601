# V0.4 exit criteria

V0.4 is an evidence and problem-validation phase. It does not change routing
behavior or claim that the product is fully validated. Level definitions are
documented in [V04_PRODUCT_HYPOTHESIS.md](V04_PRODUCT_HYPOTHESIS.md).

## Current question status

| # | Decision question | Current classification | Current answer and gap |
| ---: | --- | --- | --- |
| 1 | Who is the primary user? | **Partially supported** | Level 1 evidence favors the wheelchair-using resident as primary beneficiary and possible decision-maker, with caregiver as secondary/co-user. Actual operator in the intended facility requires Level 2 evidence. |
| 2 | Is indoor route accessibility a meaningful problem? | **Supported by secondary evidence** | Repeated route barriers, incomplete information, detours, and assistance needs are documented. Frequency and consequence in the target facility remain unknown. |
| 3 | Are V0.3 attributes relevant? | **Partially supported** | Stairs, slope, surfaces, doors, distance, personalization, and uncertainty all have Level 1 support. Current categories, thresholds, weights, and omissions require primary validation. |
| 4 | Will users accept a longer but easier route? | **Partially supported** | Participant route studies directly show both detour and shortest-route choices. The concept is supported, but the 11 m versus 17 m indoor scenario and acceptable detour remain unknown. |
| 5 | Is personalization necessary? | **Supported by secondary evidence** | Variation by person, device, skill, assistance, and context is strongly supported; the three named V0.3 profiles and their numerical values are not. |
| 6 | How should unknown accessibility data affect a route? | **Still unknown** | Reliable advance information matters, but the V0.3 allow-with-penalty policy, explanation, and desired user action require Test C. |
| 7 | Is assisted-care or nursing-home use the right first context? | **Partially supported** | Residential-care studies show relevant barriers and assistance dynamics. They do not demonstrate recurring demand for this specific workflow. |
| 8 | Can route data be maintained reliably? | **Still unknown** | Public evidence shows that stale, missing, and changing conditions matter, but no owner, update process, or acceptable maintenance burden has been established. |
| 9 | Do V0.3 recommendations match intended-user decisions? | **Requires primary validation** | The prototype behaves reproducibly (Level 3), but no intended user has evaluated its exact recommendations. |

No reviewed evidence contradicts the general problem hypothesis. That is not
the same as support for the exact product, deployment setting, or algorithm.

## Exit gates

V0.4 can be called complete only when all of these conditions are met:

1. **Secondary evidence is traceable.** The source inventory records source
   type, represented users, context, observed problem, route attributes,
   interpretation, relevance, and limits. Theme counts are labeled as source
   counts rather than population prevalence.
2. **Claims are separated by evidence level.** Documents distinguish Level 1
   public evidence, Level 2 project interviews, and Level 3 prototype behavior;
   assumptions and unknowns are plainly labeled.
3. **The product hypothesis is testable.** The primary-user recommendation,
   secondary role, setting, problem, workaround, expected benefit, three
   mission candidates, and recommended mission sentence are documented.
4. **Model gaps are explicit.** Current attributes are assessed against
   evidence, missing factors are prioritized without implementing them, and
   numerical weights and thresholds remain unvalidated.
5. **High-risk assumptions have tests and stop conditions.** Each ranked
   assumption names current evidence, strength, fatality, uncertainty, cheapest
   test, and kill/pivot criterion.
6. **Participant literature is classified and traceable.** Each retained paper
   is classified as Tier A, B, or C, and records population, sample, setting,
   method, findings, attribution, relevance, and limitations. Related papers or
   reused cohorts are not counted as independent confirmations.
7. **The interview questions are answered without filling gaps.** Each Q1–Q7
   answer identifies support, participant population, strength, contradictions,
   and direct versus inferred content; unresolved questions say that evidence is
   insufficient.
8. **Direct-validation work is explicitly deferred.** Interview and
   route-choice protocols remain documented for later Level 2 work, while exact
   recommendation fit, explanation comprehension, local workflow, and adoption
   remain open rather than being credited to literature participants.
9. **The team makes a written V0.5 decision.** Select proceed, narrow, pivot,
   or stop and tie the decision to the assumptions below. Do not silently tune
   parameters from literature findings or future interviews.

## Decision rules for V0.5

### Proceed to a narrowly scoped V0.5

Proceed only to a bounded research/design objective that follows from the
literature-supported problem and preserves the unresolved assumptions. A V0.5
proposal must list what remains unvalidated and cannot describe literature
participants as our users or imply safety validation. Operational deployment,
parameter tuning, and strong product claims remain gated on later Level 2 work.

### Narrow before V0.5

Narrow the context, user, or value proposition if the problem exists but is
occasional, concentrated in one route type, or primarily solved by a caregiver
or facility workflow. Keep resident preferences as requirements even if another
role operates the system.

### Pivot

Pivot the product hypothesis later if local evidence shows that residents do
not make recurring route choices, intended users reject the model for the same
omitted factor, or the facility cannot maintain trustworthy route data.
Possible research pivots are a smaller verified-area comparison, a static
accessibility audit, or a caregiver decision aid; these are decision options,
not authorized features.

### Stop

Do not proceed toward operational implementation if later local evidence finds
no meaningful problem and no feasible data owner, or if the only credible
solution requires out-of-scope real-time sensing or clinical/safety claims.

## Current status

The literature-based Level 1 evidence package, tiering, Q1–Q7 synthesis,
detour analysis, model comparison, remaining-gap register, and written next-step
decision are complete. The **literature-based V0.4 milestone can therefore be
reviewed for closure**, but the product is not fully validated. Level 2
interviews, route-choice observations, local workflow evidence, and prototype
acceptance remain deliberately deferred gates for any operational claim or
parameter change.
