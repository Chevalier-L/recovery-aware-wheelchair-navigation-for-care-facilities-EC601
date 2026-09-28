# V0.4 ranked assumptions after participant-literature review

This table updates the earlier online-evidence ranking using the studies in
[V04_LITERATURE_USER_EVIDENCE.md](V04_LITERATURE_USER_EVIDENCE.md). These are
Level 1 secondary findings from other researchers' participants, not interviews
conducted by this project.

Ranking remains `fatality × uncertainty`, each scored 1 (low) to 5 (high).
Support counts refer to independent studies or study programs, not citations.
A11 and A12 count once because they are linked Kumamoto studies; repeated
analyses of the B02 cohort also count once.

| Rank | Assumption | Literature classification | Independent support | Participant populations and evidence form | Fatality | Uncertainty | Score | Cheapest next test | Kill / pivot criterion | Current status |
| ---: | --- | --- | ---: | --- | ---: | ---: | ---: | --- | --- | --- |
| 1 | V0.3's exact recommendations match intended-user choices | **Unresolved** | 0 for the exact scenarios; 3 studies/programs support only the broader comparison concept | A11/A12 route workshops/trials, A15 interview/go-along choices, A10 resident mobility/detours; direct for their routes, indirect for ours | 5 | 5 | 25 | Later run Tests A–C with intended users, capturing choice and reason before revealing V0.3 | If at least two intended users reject the same recommendation for the same omitted or misrepresented factor, revise the model hypothesis before implementation | Level 3 behavior only; no direct prototype validation |
| 2 | A facility can supply and maintain trustworthy route data at acceptable cost | **Unresolved** | 0 for a complete ownership/update workflow; 4 studies show why changing/stale conditions matter | A02 manual/power users, A07 nursing-home stakeholders, A13 power users, A15 mixed wheelchair pedestrians; direct barrier evidence, inferred operational implication | 5 | 5 | 25 | Later ask the likely local owner to walk through measuring, entering, verifying, correcting, and retiring one door/corridor fact | If no feasible owner/update process exists without out-of-scope sensing, narrow to a verified static area or accessibility-audit use | Problem supported; operational feasibility unknown |
| 3 | Assisted-care or nursing-home interiors are the right initial deployment context | **Moderately supported** | 5 direct residential-care/nursing-home studies plus 1 independent cohort | A05 older residents, A07 residents/staff/significant others, A09 residents/family/staff, A10 residents/staff, A14 residents/family/staff, B02 residents/proxies; direct or participant-derived | 5 | 4 | 20 | Later obtain recent local examples and frequency before showing the prototype | If local stakeholders report no recurring route decision or existing support already resolves it, narrow or pivot the context | Plausible context; product demand and local frequency unresolved |
| 4 | The wheelchair-using resident is primary, with caregiver as secondary/co-user | **Moderately supported** | 5 independent studies/programs | A01 wheelchair users/companions, A05 residents, A09 residents/family/staff, A10 residents/staff, A14 residents/family/staff; direct evidence of mixed independence and assistance | 5 | 4 | 20 | Later compare who selected and who executed recent trips across resident and support perspectives | If caregivers consistently own the decision, pivot the operator while preserving resident preferences and consequences | Flexible two-role hypothesis; not universal |
| 5 | Showing unknown exposure and an explanation improves decisions or trust | **Weakly supported** | 5 studies support information need; 0 test V0.3's explanation/policy | A02 unfamiliar-route interviews, A03 wheeling interviews, A10 resident mobility, A15 interview/go-along, A16 field navigation; direct information behavior, inferred interface benefit | 3 | 4 | 12 | Later present matched known/unknown cards and test interpretation, choice, confidence, and desired action | If intended users cannot distinguish unknown from usable/unusable or the display creates harmful confidence, redesign before operational use | Unknown matters; current treatment unresolved |
| 6 | Users will sometimes accept a longer route for lower burden or fewer barriers | **Moderately supported** | 3 independent studies/programs, with mixed results | A10 residents used obstacle-avoiding detours; A11/A12 wheelchair users compared routes; A15 observed direct/detour choices; direct concept evidence but no indoor threshold | 4 | 3 | 12 | Preserve the 11 m versus 17 m card for later direct validation; ask when the answer changes | If intended users consistently select the shorter traversable option and reject the model reason, present comfort information without prescriptive ranking | Supported as contextual option, not universal preference |
| 7 | Personal constraints/preferences are necessary rather than one shared wheelchair profile | **Strongly supported by literature** | 7 independent studies/programs | A01, A03, A04, A11/A12, A13, A15, and B01 represent manual/power/scooter users and varied skill, effort, risk, context, and assistance; mostly direct with aggregate B01 corroboration | 4 | 2 | 8 | Later test whether intended users can express hard limits and soft preferences without accepting named archetypes | If direct preference entry is too burdensome or differences do not affect decisions, simplify future configuration rather than asserting archetypes | Concept supported; V0.3 profile names/values unresolved |
| 8 | Indoor route accessibility is meaningful beyond shortest distance | **Strongly supported by literature** | At least 10 independent participant studies/programs | A01, A03–A10, A13–A16 span wheelchair users, residents, caregivers, and staff; direct barriers, route behavior, and assistance evidence | 5 | 1 | No further generic literature search; later confirm local frequency and consequence | Pivot only if the intended local setting has no recurring decision or consequence despite the broader evidence | General problem supported; exact product still unvalidated |

## Interpretation

The literature substantially reduces uncertainty about the existence of the
problem and the need for person-specific judgments. It moderately supports the
assisted-care context, mixed resident/caregiver roles, and longer-but-easier
options. It does not reduce uncertainty about exact V0.3 recommendations, map
maintenance, numerical parameters, or explanation usability.

The ranking therefore moves implementation-fit and data-governance assumptions
above generic attribute relevance. Further broad literature search is unlikely
to resolve those top risks; they eventually require local or prototype-specific
Level 2 evidence.
