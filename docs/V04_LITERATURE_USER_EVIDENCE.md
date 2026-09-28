# V0.4 literature-based user evidence

Research update: 2026-09-28. This document supersedes any implication that the
project is about to conduct its own interviews during the current V0.4 stage.

## Methodological statement

We used published participant studies as secondary evidence. Although these
studies contain real-user interviews, observations, surveys, and route trials,
we did not recruit or interview those participants ourselves. Their findings
inform the product hypothesis, but they do not directly validate our synthetic
map, V0.3 route recommendations, explanation format, or intended facility.

Evidence remains separated as follows:

- **Level 1:** secondary evidence from prior studies and public sources;
- **Level 2:** direct evidence collected by this project, of which there is
  currently none;
- **Level 3:** reproducible behavior of the V0.3 prototype.

## Search and selection method

The focused search covered combinations of `wheelchair`, `manual wheelchair`,
`power wheelchair`, `route choice`, `detour`, `accessible route`, `slope`,
`surface`, `navigation`, `information needs`, `residential care`, `nursing
home`, `caregiver`, and `mobility assistance`. Searches used academic indexes,
publisher pages, PubMed/PMC, institutional repositories, and citation chaining.

Inclusion priority was peer-reviewed work reporting interviews, focus groups,
ethnography, situated observation, route trials, or participant surveys. A
study was retained when it informed at least one interview-guide question,
detour behavior, personalization, or assisted-care workflow. Technical papers
without participant evidence were kept only as Tier C contrast cases.

This is a focused evidence review, not a systematic review. It does not claim
exhaustive coverage, formal risk-of-bias scoring, or population prevalence.

## Evidence hierarchy

| Tier | Definition | How it is used |
| --- | --- | --- |
| **A — direct participant evidence** | The paper reports interviews, observations, focus groups, participant surveys tied to experience, or route experiments with relevant users | Primary basis for V0.4 conclusions |
| **B — participant-derived analysis** | The paper derives themes, aggregate priorities, or requirements from participants but provides limited individual/task detail | Corroboration; not used alone for a strong claim |
| **C — researcher/technical evidence** | The paper proposes a model, accessibility criteria, or algorithm without validating user preference | Describes technical precedent only; never proof of preference |

## Papers screened and classification

| ID | Tier | Study | Participant basis | Main use |
| --- | --- | --- | --- | --- |
| A01 | A | Barczyszyn et al. (2018) | Questionnaire plus 12 wheelchair-user interviews | Route attributes, companions, personalization, current data |
| A02 | A | Mascetti et al. (2020) | Informal interviews with 12 wheelchair users; separate sensor study with 17 | Unknown barriers, unfamiliar-route avoidance, changing data |
| A03 | A | Prescott et al. (2021) | Wheeling interviews and observation with 14 mobility-device users | Actual planning/navigation, device differences, effort |
| A04 | A | Musselman et al. (2018) | Photo elicitation with 8 adults with incomplete SCI | Indoor/outdoor barriers, fatigue, fear, heavy doors |
| A05 | A | Liljegren et al. (2024) | Walking interviews with 12 residential-care residents | Care-setting doors, thresholds, slopes, surfaces, support |
| A06 | A | Pettersson et al. (2015) | Accessibility/autonomy assessments with 48 powered-mobility users | Housing barriers, entrances, autonomy |
| A07 | A | Altmeier, Thiel, and Frahsa (2021) | Photovoice with 6 residents, 10 staff, and 8 significant others | Nursing-home corridors, doors, turning, elevator status |
| A08 | A | Hill et al. (2017) | Photo elicitation with 9 older Veterans with SCI | Institutional barriers, reversal, powered doors, caregivers |
| A09 | A | Mortenson et al. (2012) | Ethnography/interviews with 16 residents and 17 family/staff/companion participants | Resident autonomy, waiting for help, staff control |
| A10 | A | Rapegno and Ravaud (2017) | Interviews with 81 residents, staff interviews, and observation across residential facilities | Route decisions, familiar routes, detours, institutional role |
| A11 | A | Inada et al. (2014) | Two workshops involving 11 and 7 wheelchair users; five valid individual weight sets | Individual route criteria and lack of consensus |
| A12 | A | Koga et al. (2015) | Route trials and workshops with 6 self-propelled wheelchair users | Direct shortest-versus-burden route choices |
| A13 | A | Torkia et al. (2015) | Semi-structured interviews with 12 experienced power-wheelchair users | Doorways, elevators, temporary obstacles, context |
| A14 | A | Shankar et al. (2015) | Repeated observation/interviews with 6 residents/families and interviews with 10 staff | Resident versus staff control and assistance availability |
| A15 | A | Boess et al. (2026) | Interviews with 11 wheelchair pedestrians; go-along observation with 6 | Direct versus detour choices, risk, assistance, obstacles |
| A16 | A | Azimi et al. (2026) | Field navigation, eye tracking, and interviews with 9 manual-wheelchair users | Accessibility alerts, landmarks, route confirmation |
| B01 | B | Alharbi et al. (2024) | Aggregate preference survey from 105 mobility-aid users embedded in a route-model study | Distance/slope/device-group priorities |
| B02 | B | Mortenson et al. (2011/2013 analyses) | Standardized measures from one long-term-care cohort of 268 residents/proxies | Facility mobility, wheelchair skills, staff assistance |
| C01 | C | Bolten et al. (2016), AccessMap | Technical sidewalk visualization/routing model | Personalized routing precedent only |
| C02 | C | Rahaman et al. (2017), CAPRA | Contour-based route algorithm | Accessibility-aware algorithm precedent only |

A11 and A12 are linked publications from the same Kumamoto research program.
They are described separately because the participant activities differ, but
they are counted as **one independent evidence program** when tallying support.
The analyses grouped under B02 use the same long-term-care cohort and likewise
count as one independent study rather than multiple confirmations.

## Tier A evidence records

### A01 — Collaborative wheelchair route planning

- **Citation/year:** Guilherme L. Barczyszyn, Letícia M. de O. Camenar, Diego
  de F. do Nascimento, Nádia P. Kozievitch, Ricardo D. da Silva, Leonelo D. A.
  Almeida, Juliana de Santi, and Rodrigo Minetto (2018), [A Collaborative
  System for Suitable Wheelchair Route Planning](https://doi.org/10.1145/3237186),
  *ACM Transactions on Accessible Computing*, 11(3), 1–26.
- **Population/sample:** Questionnaire: 14 wheelchair users, 5 companions or
  relatives, and 10 people with other mobility constraints; subsequent
  semi-structured interviews: 12 wheelchair users.
- **Environment/device:** Urban sidewalks and crossings in Curitiba, Brazil;
  wheelchair type was not consistently separated in the reported requirements.
- **Method/tasks:** Requirements questionnaire and interviews about mobility,
  barriers, technology use, and route-planning needs.
- **Reported problems/factors:** Sidewalk condition, curb ramps, crosswalks,
  path width, inclination, distance, disconnected accessible networks, and
  varying independence or assistance.
- **Assistance/information/personalization:** Companions were represented;
  participant heterogeneity and changing barrier reports supported adaptable
  route information rather than one binary accessibility label.
- **Conclusion and attribution:** Participant input directly supports the
  relevance of these attributes. The graph model and algorithms are author
  interpretation, not participant validation of any particular cost function.
- **Limitations:** Outdoor/urban setting and a development-oriented study;
  neither residential-care use nor our V0.3 recommendation was tested.

### A02 — Unknown barriers and unfamiliar routes

- **Citation/year:** Sergio Mascetti, Gabriele Civitarese, Omar El Malak, and
  Claudio Bettini (2020), [SmartWheels: Detecting Urban Features for
  Wheelchair Users' Navigation](https://doi.org/10.1016/j.pmcj.2020.101115),
  *Pervasive and Mobile Computing*, 62, 101115.
- **Population/sample:** Informal interviews with 12 manual and powered
  wheelchair users; a later technical evaluation used movement data from 17
  people with motor disabilities.
- **Environment/device:** Urban routes in Milan; manual and powered chairs.
- **Method/tasks:** Interviews motivating the problem, followed by controlled
  and in-the-wild sensor collection for curb ramps, steps, and other features.
- **Reported problems/factors:** Users lacked advance knowledge of missing or
  damaged features and were reluctant to use unfamiliar routes.
- **Assistance/information/personalization:** The paper argues that abilities
  and needs differ and that map facts change over time. It does not establish a
  preferred unknown-data policy.
- **Conclusion and attribution:** Unfamiliar-route reluctance is participant
  evidence reported by the authors; automatic feature detection is a technical
  response and not evidence that users prefer a penalty over rejection.
- **Limitations:** Informal interview reporting is brief; the primary paper
  contribution and evaluation concern sensing, not route choice.

### A03 — Navigation in an unfamiliar environment

- **Citation/year:** Mike Prescott, William C. Miller, Jaimie Borisoff, Polly
  Tan, Nova Garside, Robert D. Feick, and W. Ben Mortenson (2021), [An Exploration of the
  Navigational Behaviours of People Who Use Wheeled Mobility Devices in
  Unfamiliar Pedestrian Environments](https://doi.org/10.1016/j.jth.2020.100975),
  *Journal of Transport & Health*, 20, 100975.
- **Population/sample:** 14 people: 4 manual-wheelchair, 6 power-wheelchair,
  and 4 scooter users.
- **Environment/device:** Three destinations in an unfamiliar urban setting.
- **Method/tasks:** Participants planned and completed trips during wheeling
  interviews, followed by physical/mental-demand ratings.
- **Reported problems/factors:** Accessibility demands competed with
  orientation; slope and distance estimation, confidence, and device type
  shaped experience. Manual-wheelchair users appeared to have greater demand.
- **Assistance/information/personalization:** Supports device- and
  person-specific interpretation and better map/sign information.
- **Conclusion and attribution:** Trip behavior and ratings are direct; the
  cross-device interpretation is the authors' synthesis. Our inference is that
  one universal wheelchair profile is unlikely to fit all users.
- **Limitations:** Small urban sample; no care facility or indoor route-choice
  comparison.

### A04 — Barriers, fatigue, and fear

- **Citation/year:** Kristin E. Musselman, Catherine M. Arnold, Clara
  Pujol-Fuentes, Kaylea Lynd, and Sarah Oosman (2018), [Falls, Mobility, and
  Physical Activity After Spinal Cord Injury](https://pmc.ncbi.nlm.nih.gov/articles/PMC5919918/),
  *Spinal Cord Series and Cases*, 4, 39.
- **Population/sample:** 8 adults with chronic motor-incomplete spinal cord
  injury and mixed mobility status.
- **Environment/device:** Home and community, including indoor community
  spaces; devices varied.
- **Method/tasks:** Participant photography followed by semi-structured
  photo-elicitation interviews about mobility and fall risk.
- **Reported problems/factors:** Stairs, ramps, uneven surfaces, transitions,
  crowds, snow/ice, heavy doors without power buttons, fatigue, frustration,
  and fear.
- **Assistance/information/personalization:** Participants' different mobility
  status and strategies showed that the same environment is not experienced
  uniformly.
- **Conclusion and attribution:** Environmental examples and emotional
  consequences came directly from participant material; theme labels were
  produced by researchers. We infer relevance to route burden, not a validated
  route score.
- **Limitations:** Very small, mixed-mobility sample; fall-risk study rather
  than navigation-product evaluation.

### A05 — Residential-care access

- **Citation/year:** Madeleine Liljegren, Anna Bengtsson, Göran Lindahl, and
  Helle Wijk (2024), [Older Adults' Needs and Wishes for Contact With the
  Outdoors at Residential Care Facilities](https://doi.org/10.1177/19375867241276296),
  *Health Environments Research & Design Journal*, 17(4), 132–149.
- **Population/sample:** 12 older residents at three Swedish residential-care
  facilities.
- **Environment/device:** Indoor-to-outdoor routes; walkers, manual and power
  wheelchairs, and differing levels of personal support.
- **Method/tasks:** Semi-structured walking interviews situated along actual
  routes to outdoor areas.
- **Reported problems/factors:** Wheel-catching thresholds, manual doors and
  controls, elevator uncertainty, gravel/grass/jointed surfaces, slopes,
  narrow paths, turning space, discomfort, and repeated requests for help.
- **Assistance/information/personalization:** Dependence ranged from independent
  movement to staff support. Residents differed in what they could traverse and
  in desired outdoor contact.
- **Conclusion and attribution:** The barriers and support experiences are
  direct resident evidence; design implications are author interpretation. Our
  inference is that assisted care is plausible, not yet proven as a market for
  this planner.
- **Limitations:** Small Swedish sample and emphasis on reaching outdoor areas
  rather than choosing among indoor paths.

### A06 — Housing accessibility and autonomy

- **Citation/year:** Cecilia Pettersson, Åse Brandt, Eva Månsson Lexell, and
  Susanne Iwarsson (2015), [Autonomy and Housing
  Accessibility Among Powered Mobility Device Users](https://pmc.ncbi.nlm.nih.gov/articles/PMC4564797/),
  *American Journal of Occupational Therapy*, 69(5), 6905290030.
- **Population/sample:** 48 powered-mobility users with long-term spinal cord
  injury; median age 64; 17 used their device indoors and outdoors.
- **Environment/device:** Homes, entrances, and immediate surroundings;
  powered wheelchairs or scooters.
- **Method/tasks:** Structured housing-accessibility assessment and participant
  autonomy ratings.
- **Reported problems/factors:** High thresholds and steps, irregular surfaces,
  doors that close too quickly or do not remain open, and assistance.
- **Assistance/information/personalization:** Door and entrance accessibility
  was associated with restrictions in outdoor autonomy.
- **Conclusion and attribution:** Ratings are participant-derived; statistical
  relationships are author analysis and do not establish causation or product
  need.
- **Limitations:** Housing rather than route planning; powered-device and SCI
  population only.

### A07 — Nursing-home environmental obstacles

- **Citation/year:** Dorothée Altmeier, Ansgar Thiel, and Annika Frahsa (2021),
  [“All We Have to Decide Is What to Do with the Time That Is Given to Us”: A
  Photovoice Study on Physical Activity in Nursing Homes](https://doi.org/10.3390/ijerph18105481),
  *International Journal of Environmental Research and Public Health*, 18(10),
  5481.
- **Population/sample:** Across eight German nursing homes: 6 residents, 10
  staff, and 8 significant others completed the study (24 total; 27 initially
  enrolled).
- **Environment/device:** Nursing-home interiors and grounds; specific
  wheelchair type was not consistently reported.
- **Method/tasks:** Participant-generated photographs and group discussion of
  environments affecting physical activity.
- **Reported problems/factors:** Closed doors, carts and laundry boxes blocking
  corridors, insufficient turning space, stairs, and broken elevators that
  restricted reachable areas.
- **Assistance/information/personalization:** Multiple stakeholder perspectives
  show that staff observe changing barriers, but the study does not assign
  responsibility for maintaining digital map data.
- **Conclusion and attribution:** Photographs/discussions are direct evidence;
  thematic synthesis is the authors'. Our inference is that static route data
  can become stale.
- **Limitations:** Physical activity, not route-choice software; only six
  residents and incomplete wheelchair-specific reporting.

### A08 — Institutional barriers and route reversal

- **Citation/year:** Jennifer N. Hill, Salva Balbale, Keshonna Lones, and
  Sherri L. LaVela (2017), [Starting a New Conversation: Engaging Veterans
  With Spinal Cord Injury in Discussions of What Function Means to Them, the
  Barriers/Facilitators They Encounter, and the Adaptations They Use to
  Optimize Function](https://doi.org/10.1016/j.dhjo.2016.05.012), *Disability
  and Health Journal*, 10(1), 114–122.
- **Population/sample:** 9 older Veterans with spinal cord injury.
- **Environment/device:** Home, community, and Veterans Affairs hospital
  interiors/exteriors; wheelchair use represented in the sample.
- **Method/tasks:** Participant photographs and qualitative interviews about
  function.
- **Reported problems/factors:** Degraded surfaces, a ramp ending at steps that
  forced reversal, and an interior garden inaccessible through unpowered doors.
- **Assistance/information/personalization:** Caregivers could be essential,
  while independence remained important to participants.
- **Conclusion and attribution:** Examples are participant-generated; the
  broader functional themes are researcher interpretation. We infer relevance
  to failed-route costs and assistance.
- **Limitations:** Nine Veterans and a broad function study, not comparative
  route testing.

### A09 — Wheelchair use, autonomy, and assistance in residential care

- **Citation/year:** W. Ben Mortenson, John L. Oliffe, William C. Miller, and
  Catherine L. Backman (2012), [Grey Spaces: The Wheeled
  Fields of Residential Care](https://pmc.ncbi.nlm.nih.gov/articles/PMC4014430/),
  *Sociology of Health & Illness*, 34(3), 315–329.
- **Population/sample:** 33 people at two Canadian facilities: 16 residents, 6
  family members, 1 paid companion, and 10 staff.
- **Environment/device:** Residential care; predominantly wheelchair-using
  residents with varied ability to self-propel.
- **Method/tasks:** Ethnographic fieldwork, participant observation, repeated
  and single interviews, and policy-document review.
- **Reported problems/factors:** Residents used wheelchairs to extend social
  space but sometimes had to solicit and wait for assistance. Staff practices
  could enable mobility or control when and where movement occurred.
- **Assistance/information/personalization:** Strong evidence that independent,
  shared, and staff-controlled workflows coexist.
- **Conclusion and attribution:** Accounts and observation are direct; the
  “wheeled fields” framing is author interpretation. Our two-role product model
  is an inference and must preserve this workflow variation.
- **Limitations:** Two facilities, older data, frequent cognitive impairment,
  and no route-information system.

### A10 — Mobility decisions across residential facilities

- **Citation/year:** Noémie Rapegno and Jean-François Ravaud (2017),
  [Disability, Residential Environment and Social Participation](https://doi.org/10.1186/s12913-017-2602-8),
  *BMC Health Services Research*, 17, 683.
- **Population/sample:** 81 adults with motor impairments across 10 French
  residential facilities, plus supervisory/staff interviews across 24
  facilities. Among residents, 43 used power wheelchairs only, 9 manual
  wheelchairs, and 8 manual chairs pushed by another person; other participants
  used mixed devices or walked.
- **Environment/device:** Residential facilities and surrounding neighborhoods.
- **Method/tasks:** Ethnographic observation, semi-structured interviews, and
  mapping of recent individual and group trips.
- **Reported problems/factors:** Residents ranged from institution-supervised
  “islanders” to independent “navigators.” They used familiar routes, adapted
  itineraries, detoured around known barriers, and sometimes limited movement
  unless accompanied. Slopes, steps, narrow sidewalks, curb ramps, broken
  elevators, and inaccessible destinations affected mobility.
- **Assistance/information/personalization:** Staff could accompany residents,
  teach routes, or organize travel; workflows depended on resident capability,
  facility policy, location, and transport access.
- **Conclusion and attribution:** Trips and resident accounts are direct;
  mobility profiles are author analysis. Our inference is that neither
  resident-only nor caregiver-only operation fits every facility.
- **Limitations:** Much evidence concerns the neighborhood beyond the facility;
  heterogeneous communication and impairment; no digital route planner.

### A11/A12 — Kumamoto route-choice research program

- **Citations/years:** Yoshie Inada, Shinobu Izumi, Motoya Koga, and Shigehito
  Matsubara (2014), [Development of Planning Support System for Welfare Urban
  Design—Optimal Route Finding for Wheelchair Users](https://doi.org/10.1016/j.proenv.2014.11.006),
  *Procedia Environmental Sciences*, 22, 61–69; and Motoya Koga, Shinobu Izumi,
  Shigehito Matsubara, Katsuhiro Morishita, and Daiki Yoshioka (2015),
  [Development and Verification of Navigation System to Support Wheelchair
  User Activity in Urban Areas](https://www.iadisportal.org/ijwi/papers/2015131104.pdf),
  *IADIS International Journal on WWW/Internet*, 13(1), 43–56.
- **Population/sample:** The 2014 workshops involved 11 and 7 wheelchair users;
  five produced valid individual pairwise weights. The 2015 route evaluation
  involved 6 self-propelled wheelchair users in route trials/workshops.
- **Environment/device:** Central Kumamoto streets; self-propelled wheelchairs
  in the route trial.
- **Method/tasks:** Participants described usual routes, proposed “user routes,”
  compared shortest/low-burden/sidewalk routes, traversed alternatives, and
  discussed choices.
- **Reported problems/factors:** Width, traffic, pedestrian interaction,
  smoothness, slopes/cross-slopes, level changes, vibration, obstacles, weather
  cover, simplicity, visibility of destinations, and distance.
- **Assistance/information/personalization:** The five individual factor-weight
  patterns lacked consensus. In route trials, some participants preferred
  safety despite extra distance, while other evaluations favored the shortest
  or simpler route.
- **Conclusion and attribution:** Chosen routes, trials, and workshop opinions
  are direct evidence. Muscle-derived “burden” and computed routes are author
  models. Our inference is that longer/easier tradeoffs and personalization are
  supported as concepts, but no universal coefficient is supported.
- **Limitations:** Small outdoor samples; researchers initially measured
  physical burden using non-disabled people in wheelchairs; related papers may
  share recruitment and are one independent evidence program.

### A13 — Power-wheelchair driving challenges

- **Citation/year:** Caryne Torkia, Denise Reid, Nicol Korner-Bitensky, Dahlia
  Kairy, Paula W. Rushton, Louise Demers, and Philippe S. Archambault (2015),
  [Power Wheelchair Driving Challenges in the Community: A Users'
  Perspective](https://doi.org/10.3109/17483107.2014.898159), *Disability and
  Rehabilitation: Assistive Technology*, 10(3), 211–215.
- **Population/sample:** 12 experienced community-dwelling power-wheelchair
  users, aged from young adult to older adult.
- **Environment/device:** Indoor public facilities and outdoor urban travel;
  power wheelchairs.
- **Method/tasks:** Approximately 40-minute semi-structured interviews about
  what worked, recurring challenges, avoided activities, and learning to drive.
- **Reported problems/factors:** Constrained spaces, small doorways, fast
  elevator doors, ramps, uneven surfaces, crowds, and temporary/unforeseen
  obstacles such as displays, garbage cans, other passengers, or broken
  automatic doors.
- **Assistance/information/personalization:** Challenges depended on the person,
  task, device-control skill, carried items, and transient context.
- **Conclusion and attribution:** Described situations are direct participant
  evidence; the four-theme organization is author analysis. We infer that
  doorway width alone cannot represent maneuverability.
- **Limitations:** Community rather than residential care and no route-choice
  alternatives.

### A14 — Resident and staff control in residential care

- **Citation/year:** Sneha Shankar, W. Ben Mortenson, and Justin Wallace
  (2015), [Taking Control: An Exploratory Study of the Use of Tilt-in-Space
  Wheelchairs in Residential Care](https://doi.org/10.5014/ajot.2014.013565),
  *American Journal of Occupational Therapy*, 69(2).
- **Population/sample:** Repeated observations/interviews with 6 residents or
  family members and interviews with 10 staff.
- **Environment/device:** Residential care; manual and power tilt-in-space
  wheelchairs.
- **Method/tasks:** Three rounds of participant observation and evolving
  semi-structured interviews about wheelchair use, position, comfort,
  participation, and assistance.
- **Reported problems/factors:** Power tilt supported user control, while manual
  tilt often depended on staff. Staff availability affected movement and
  participation; equipment setup could inhibit access to activities.
- **Assistance/information/personalization:** Direct evidence that device type
  and ability can shift decision/control from resident to staff.
- **Conclusion and attribution:** Experiences are participant evidence; the
  control framework is author interpretation. Our inference concerns user roles,
  not routing attributes.
- **Limitations:** Tilt and participation rather than path selection; very small
  resident sample; part of the broader Mortenson residential-care program.

### A15 — Observed direct-route versus detour decisions

- **Citation/year:** Stella Boess, Suzanne Hiemstra-van Mastrigt, Noortje
  Kwakernaak, and Yan Feng (2026), [Wheelchair Pedestrians Assert Participation
  and Normality but Compensate More for Mobility Barriers](https://doi.org/10.1016/j.trf.2026.103562),
  *Transportation Research Part F*, 119, 103562.
- **Population/sample:** 11 wheelchair pedestrians: 5 manual-wheelchair, 3
  electric-wheelchair, and 3 mobility-scooter users; 6 completed the focal
  go-along crossing observation.
- **Environment/device:** Dutch urban journeys and an unsignalized crossing.
- **Method/tasks:** Sensitization, semi-structured interviews, and go-along
  observation at a short path with poor curb cuts versus a longer path with
  full curb cuts.
- **Reported problems/factors:** Planning ahead, temporary blockage, curb
  height, surfaces, slope, crowds, visibility, risk of getting stuck, and
  detours. At the observed crossing, two chose the direct route, two the detour,
  and two used one in each direction.
- **Assistance/information/personalization:** Being alone versus accompanied
  changed willingness to accept risk; device, strength, experience, context,
  and desired normality produced different decisions.
- **Conclusion and attribution:** The crossing choices are observed direct
  evidence; broader themes are author interpretation. Our inference is that
  detour tolerance is contextual rather than a fixed distance.
- **Limitations:** One outdoor crossing, very small convenience sample, and no
  measured indoor detour threshold.

### A16 — Information during wheelchair navigation

- **Citation/year:** Sanaz Azimi, Mir Abolfazl Mostafavi, Krista L. Best,
  Aurélie Dommes, and Angélique Montuwy (2026), [Investigating Navigational
  Behavior of Wheelchair Users in an Urban Environment Guided by a Mobile
  Geospatial Assistive Navigation Technology](https://doi.org/10.1080/17483107.2026.2665326),
  *Disability and Rehabilitation: Assistive Technology*.
- **Population/sample:** 9 manual-wheelchair users aged 21–61.
- **Environment/device:** A predefined route in Quebec City using Google Maps;
  manual wheelchairs.
- **Method/tasks:** Field navigation, eye tracking, video, in-route
  semi-structured interviews, and participant route descriptions.
- **Reported problems/factors:** Hesitation, confusion, errors, and gaps in
  generic directions; participants needed crossing/continue-straight actions,
  accessibility/safety alerts, salient objects, and confirmation cues.
- **Assistance/information/personalization:** Strong information-design evidence
  but no caregiver workflow; all participants used manual chairs.
- **Conclusion and attribution:** Behavior and interviews are direct evidence;
  proposed instruction components are author synthesis. We infer that route
  explanations need more than a generalized score.
- **Limitations:** Outdoor, one predefined route, small sample, and an in-press
  2026 paper rather than evidence about our interface.

## Tier B and Tier C boundary cases

### B01 — Aggregate device-group preferences

Alharbi et al. (2024), [User Perception-Based Optimal Route Selection for
Vehicles of Disabled Persons in Urban Centers of Saudi Arabia](https://doi.org/10.3390/app142210289),
surveyed 105 people: 37 powered-wheelchair, 62 manual-wheelchair, and 6
artificial-limb users. Aggregate analysis found distance and slope important,
with differences among device groups. It is useful participant-derived
corroboration, but the published route conclusions combine survey weights,
researcher criteria, and model output. It is not direct observation that a
participant accepted a particular detour.

### B02 — One long-term-care cohort

Mortenson, Miller, Backman, and Oliffe (2011), [Predictors of Mobility Among
Wheelchair Using Residents in Long-Term Care](https://doi.org/10.1016/j.apmr.2011.03.032),
and a later participation analysis used a cohort of 268 residents/proxies in 11
Canadian facilities. The studies support the importance of wheelchair skills,
device, motor function, environment, and assistance to life-space mobility.
Because these are standardized/proxy measures rather than route decisions, and
because the papers reuse one cohort, they provide one Tier B evidence source.

### C01/C02 — Technical models without preference validation

Nicholas Bolten et al. (2016), [Urban Sidewalks: Visualization and Routing for
Individuals with Limited Mobility](https://arxiv.org/abs/1602.04281), describes
AccessMap's variable-cost routing over integrated sidewalk data. Mohammad
Saiedur Rahaman, Yi Mei, Margaret Hamilton, and Flora D. Salim (2017),
[CAPRA: A Contour-Based Accessible Path Routing
Algorithm](https://doi.org/10.1016/j.ins.2016.12.041), presents multi-objective
routing over distance, vertical distance, and maximum slope. These studies
demonstrate that variable sidewalk costs and contour-based accessibility
metrics can be computed. Their algorithm design does not show that users
prefer the resulting routes. They are excluded from participant-support counts
and cannot validate V0.3 weights or profiles.

## Answers to the V0.4 interview-guide questions

### Q1 — What indoor movement or navigation situations are difficult?

**Answer:** Doorways that are narrow, heavy, fast-closing, unpowered, or out of
order; thresholds and surface transitions; insufficient turning space; crowded
or obstructed corridors; elevator entry/exit or failure; stairs; slopes; and
unfamiliar layouts can all create difficulty. Temporary conditions can turn a
normally usable segment into a barrier.

- **Supporting studies/populations:** A04 (8 adults with incomplete SCI), A05
  (12 residential-care residents), A06 (48 powered-mobility users), A07
  (residents/staff/relatives in 8 nursing homes), A08 (9 Veterans with SCI),
  A13 (12 power-wheelchair users), and A16 (9 manual-wheelchair users).
- **Evidence strength:** **Strong**, across independent qualitative,
  observational, and assessment studies.
- **Direct or inferred:** Specific barriers are direct participant/observation
  evidence; their mapping to V0.3 attributes is our interpretation.
- **Contradictions:** Severity and traversability differ by person/device; a
  condition reported as difficult cannot automatically be treated as a hard
  constraint for everyone.

### Q2 — How are routes currently chosen?

**Answer:** Participants used familiarity and remembered obstacles, planned
ahead, inspected generic maps or route information, chose routes that avoided
known barriers, improvised detours, or relied on staff/companions. Some took a
short or direct route when confident; others chose more cautious alternatives.
In residential care, decision ownership ranged from resident-led to shared or
staff-controlled.

- **Supporting studies/populations:** A03 (14 wheeled-mobility users), A09 (33
  residential-care stakeholders), A10 (81 residents plus staff), A11/A12
  (wheelchair-user workshops/trials), and A15 (11 wheelchair pedestrians).
- **Evidence strength:** **Moderate–strong** for diverse current strategies;
  **weak** for indoor digital-planner workflows.
- **Direct or inferred:** Route descriptions, observed choices, and support
  arrangements are direct; proposing this product as a replacement is inferred.
- **Contradictions:** A10 found both independently mobile residents and heavily
  supervised mobility. A15 found both direct-route and detour behavior.

### Q3 — Which barriers or conditions matter most?

**Answer:** Stairs/steps, grades and cross-slopes, surfaces/transitions,
doorways and door operation, width/turning space, temporary obstruction,
elevators, crowds, route simplicity, and distance recur. There is no defensible
universal ranking across populations.

- **Supporting studies/populations:** A01–A08, A11/A12, A13, A15, A16, and B01.
- **Evidence strength:** **Strong** for the factor set; **insufficient
  literature evidence** for one ranking in assisted-care interiors.
- **Direct or inferred:** Factors are participant-derived; any ordering in our
  generalized cost would be our model choice.
- **Contradictions:** A11 found no consensus among five individual weight sets;
  A12 and A15 showed different choices under the same alternatives.

### Q4 — Do users accept a longer route for easier or safer traversal?

**Answer:** Yes, some do, but not universally. A12 reports participants who
preferred safer travel even with added length alongside others favoring the
shortest/simple route. A15 directly observed two detour, two direct, and two
mixed choices at one crossing. A10 documents detours around known obstacles.

- **Supporting studies/populations:** A10 (residential-facility residents),
  A11/A12 (wheelchair-user route workshops/trials), A15 (manual, power, and
  scooter users), with B01 as aggregate corroboration.
- **Evidence strength:** **Moderate direct support for the concept**;
  **insufficient literature evidence** for an acceptable indoor distance or
  detour ratio.
- **Direct or inferred:** A12 and A15 include explicit/observed decisions; A10
  is direct behavior summarized by authors; B01's route conclusion is partly
  model-derived.
- **Contradictions:** Shorter routes still mattered, and added complexity,
  vibration, risk, confidence, accompaniment, and trip context could reverse a
  choice.

### Q5 — How do users react to unavailable or uncertain information?

**Answer:** They may avoid unfamiliar routes, plan ahead, use familiar routes,
inspect conditions, ask for help, take a cautious detour, or proceed based on
confidence. Participants wanted advance alerts and confirmation cues, and
unexpected barriers could cause reversal.

- **Supporting studies/populations:** A02 (12 interviewees), A03 (14 users),
  A10 (81 residents), A15 (11 wheelchair pedestrians), and A16 (9 manual users).
- **Evidence strength:** **Moderate** for behavioral importance;
  **insufficient literature evidence** for `allow_with_penalty` versus rejection.
- **Direct or inferred:** Avoidance, planning, and information needs are direct;
  the appropriate software policy is unresolved.
- **Contradictions:** Not all participants preplanned; some expected to find a
  way through, reflecting confidence and risk differences.

### Q6 — What role does assistance play?

**Answer:** Assistance can make a route or destination feasible, supply local
knowledge, teach routes, propel or reposition a chair, and reduce perceived
exposure when encountering difficulty. It can also introduce waiting,
dependence, loss of spontaneity, or staff control.

- **Supporting studies/populations:** A01 (wheelchair users/companions), A05
  (residents), A08 (Veterans), A09 (residents/family/staff), A10 (residents and
  facility staff), A14 (residents/family/staff), and A15 (wheelchair users).
- **Evidence strength:** **Strong** that assistance changes mobility;
  **moderate** for the resident-primary/caregiver-secondary role model.
- **Direct or inferred:** Assistance experiences are direct. Assigning product
  roles is our interpretation.
- **Contradictions:** Independent residents choose routes themselves; other
  residents depend on staff, and staff availability or policy may determine
  movement.

### Q7 — What information is wanted before choosing a route?

**Answer:** Participants sought route feasibility and barrier details—steps,
slopes, surfaces/transitions, width, curb/door/elevator availability, temporary
obstacles—as well as distance, safety context, simple directions, landmarks,
and confirmation cues. Information needs vary by device and individual.

- **Supporting studies/populations:** A01 (wheelchair users/companions), A02
  (manual/power users), A03 (manual/power/scooter users), A11/A12 (wheelchair
  route workshops), A15 (mixed devices), and A16 (manual users).
- **Evidence strength:** **Strong** for advance accessibility and orientation
  information; **weak** for our exact explanation layout.
- **Direct or inferred:** Requested/used information is direct; the design and
  ordering of a future interface remain untested.
- **Contradictions:** Individual priorities differ, and excessive or complex
  routing can itself make a route harder to understand.

## Overall evidence boundary

The literature supports the problem and the relevance of several concepts. It
does not turn Level 1 findings into Level 2 validation. No retained paper tests
the exact assisted-care map, 11 m versus 17 m scenario, synthetic profiles,
thresholds, weights, unknown-data policy, or explanation format used by V0.3.
