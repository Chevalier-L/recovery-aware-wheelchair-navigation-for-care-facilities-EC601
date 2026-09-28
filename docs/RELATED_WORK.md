# Related Work: Accessible Indoor Wheelchair Routing

## Scope and review method

This focused review supports the post-V0.2 design audit for the EC601 indoor
wheelchair navigation prototype. It covers wheelchair-accessible route
planning, indoor navigation, personalized or multi-criteria routing, and
autonomous or semi-autonomous wheelchair navigation. Sources were selected
from original academic papers, institutional publication records, and official
U.S. accessibility guidance. The review was completed on 2026-09-27.

The reviewed systems do not all solve the same problem. Outdoor pedestrian
routing, indoor wayfinding, building-design analysis, and low-level robotic
wheelchair control are separated below so that evidence is not transferred
between them without qualification.

## Cross-cutting findings

### Accessibility factors used by prior systems

Frequently modeled factors include distance, stairs or steps, longitudinal
slope, cross slope, path or opening width, surface type or condition, elevation
change, curb ramps, door type and opening direction, pedestrian traffic, and
temporary obstructions. Indoor systems additionally consider elevators,
elevator operational state, door opening effort, multi-floor connectivity,
opening hours, and assistance availability.

The literature supports a two-stage distinction:

- **Feasibility or hard constraints:** stairs for a wheelchair user, a doorway
  narrower than the relevant chair/user requirement, an unusable or broken
  elevator when it is the required vertical connection, and a slope or surface
  beyond the user's traversable range.
- **Preference or soft cost:** distance, a traversable slope, a rough but usable
  surface, door-opening effort, traffic/crowding, and other inconveniences for
  which the user may accept a detour.

The dividing line is user- and context-dependent. The w4all requirements work,
for example, distinguishes absolute barriers from obstacles that can be
overcome with assistance. Personalized-routing work likewise treats maximum
slope, width, and willingness to detour as profile-dependent rather than truly
universal.

### Route-cost approaches

Representative approaches include normalized weighted sums, per-segment
impedance, fuzzy inference, Analytic Hierarchy Process (AHP) preference
elicitation, modified shortest-path algorithms with transition and room costs,
and variable cost functions. These approaches are generally interpretable but
depend strongly on attribute scaling, data quality, and the validity of user
weights. Several papers explicitly identify coefficient selection or missing
map attributes as unresolved challenges.

### Personalization

RouteCheckr and Kasemsuppakorn and Karimi explicitly derive route weights from
user profiles or preference comparisons. AccessMap exposes mobility preferences
such as maximum uphill/downhill slope and barrier avoidance. Indoor BIM work
often uses a mobility-object profile (dimensions and permitted transitions),
while w4all primarily offers a reduced-mobility mode rather than a detailed
individual profile.

### Map and data requirements

Accessible routing requires information that ordinary road-centerline or simple
room-connectivity maps omit. Prior systems use manually surveyed sidewalk
networks, OpenStreetMap plus quality checks, municipal open data, in-building
surveys, or BIM/IFC models. Neis and Zielstra show that an algorithm can only
produce a useful accessibility graph where the source attributes are complete
enough. Indoor BIM work similarly assumes that doors, stairs, spaces, and their
properties were modeled correctly.

### Evaluation practices

Evaluation ranges from simulation and route comparison to in-situ user studies
and clinical task protocols. Common outcomes include feasibility violations,
route length and detour, total impedance/cost, task completion, travel time,
collisions, path smoothness/directness, intervention level, workload, usability,
and user preference. The smart-wheelchair literature repeatedly notes that
technical demonstrations without target-user evaluation are insufficient.

## Representative work

### RW-1. RouteCheckr: Personalized Multicriteria Routing for Mobility-Impaired Pedestrians

- **Source:** Völkel and Weber, [ACM ASSETS 2008,
  DOI 10.1145/1414471.1414506](https://doi.org/10.1145/1414471.1414506)
- **Year:** 2008
- **Target user:** Mobility-impaired pedestrians, including wheelchair users;
  the design also discusses other disability groups.
- **Indoor or outdoor:** Outdoor/campus pedestrian routing.
- **Environment:** Technical University of Dresden campus and nearby urban
  paths.
- **Map/data source:** Purchased georeferenced data, manually preprocessed into
  sidewalks and footpaths, plus collaborative multimodal annotations.
- **Route-planning method:** Personalized multi-criteria graph routing using
  normalized criteria and a weighted combination influenced by a user profile.
- **Accessibility attributes:** Route length, accessibility, security, temporal
  annotations, and disability-specific segment ratings.
- **Hard constraints:** The paper emphasizes multi-criteria rating; it does not
  present a clear universal hard/soft split for every criterion.
- **Soft costs:** Normalized length and annotation-derived criterion costs.
- **Personalization:** User and group profiles; preferences can compensate
  route length against accessibility or security.
- **Evaluation method:** Preliminary simulations comparing routes under varied
  profiles and annotations.
- **Limitations:** Heuristic annotations and preliminary simulation; the paper
  calls for trials with a broader range of mobility-impaired users.
- **Relevance:** Supports interpretable multi-criteria routing and user profiles,
  while warning that criterion scales should be normalized before aggregation.

### RW-2. Personalised Routing for Wheelchair Navigation

- **Source:** Kasemsuppakorn and Karimi, [Journal of Location Based Services,
  DOI 10.1080/17489720902837936](https://doi.org/10.1080/17489720902837936)
- **Year:** 2009
- **Target user:** Wheelchair users.
- **Indoor or outdoor:** Outdoor pedestrian routing.
- **Environment:** University of Pittsburgh campus sidewalk network.
- **Map/data source:** A purpose-built sidewalk network with manually collected
  accessibility attributes.
- **Route-planning method:** Per-segment impedance followed by optimal graph
  routing; the work compares absolute restriction, relative restriction, and
  path-reduction weighting strategies, using preference weighting and fuzzy
  inference/AHP concepts.
- **Accessibility attributes:** Distance, width, slope, surface condition,
  elevation change, steps, and sidewalk traffic.
- **Hard constraints:** The absolute-restriction strategy can exclude values
  beyond user limits; steps are treated as an obstacle.
- **Soft costs:** Segment impedance from the remaining criteria and user
  priorities.
- **Personalization:** AHP-style comparisons establish each user's relative
  criterion weights.
- **Evaluation method:** Experimental comparison of the weighting approaches on
  the campus network; subsequent work in the same research line conducted
  wheelchair-user route testing.
- **Limitations:** Detailed manual data collection is costly; preference and
  fuzzy models require elicitation and calibration.
- **Relevance:** Direct precedent for separating user-specific feasibility from
  weighted accessibility cost and for testing routes that are longer but easier.

### RW-3. Generation of a Tailored Routing Network for Disabled People

- **Source:** Neis and Zielstra, [Applied Geography 47 (2014),
  DOI 10.1016/j.apgeog.2013.12.004](https://doi.org/10.1016/j.apgeog.2013.12.004)
- **Year:** 2014
- **Target user:** People with disabilities, with wheelchair routing as a main
  use case.
- **Indoor or outdoor:** Outdoor.
- **Environment:** Test regions around 50 European capital-city centers.
- **Map/data source:** Collaboratively collected OpenStreetMap data.
- **Route-planning method:** Generates an extended sidewalk routing graph for
  use by route planners; the main contribution is network construction rather
  than a new cost optimizer.
- **Accessibility attributes:** Sidewalk presence, width, incline, surface and
  smoothness, steps, curb/crossing properties, and related OSM tags.
- **Hard constraints:** Steps and values outside a user's traversable limits can
  be excluded in a downstream wheelchair planner.
- **Soft costs:** Not the paper's principal contribution; the generated graph
  supplies attributes for later weighting.
- **Personalization:** The graph is adaptable to different routing profiles,
  but preference elicitation is not the focus.
- **Evaluation method:** Network-generation tests for 2 km regions centered on
  all 50 European national capitals.
- **Limitations:** Success depends strongly on local OSM attribute quality,
  completeness, tagging consistency, and logical/positional accuracy.
- **Relevance:** Strong evidence that V0.3 should measure map completeness and
  represent unknown data explicitly rather than silently assuming ideal values.

### RW-4. AccessMap / Urban Sidewalks

- **Source:** Bolten et al., [Urban sidewalks: visualization and routing for
  individuals with limited mobility](https://arxiv.org/abs/1602.04281), 2016;
  current system description at the [University of Washington Taskar
  Center](https://tcat.cs.washington.edu/accessmap/).
- **Year:** 2016 onward.
- **Target user:** Wheelchair users and other travelers with limited mobility;
  the deployed project also supports blind and low-vision travelers and
  caregivers.
- **Indoor or outdoor:** Outdoor urban pedestrian routing.
- **Environment:** Initially Seattle streets and sidewalks.
- **Map/data source:** Municipal/open data for streets, sidewalks, curb ramps,
  elevation, crossings, construction permits, and landmarks.
- **Route-planning method:** Graph routing with a variable cost function rather
  than ordinary street-centerline shortest paths.
- **Accessibility attributes:** Sidewalk connectivity, uphill/downhill slope,
  curb ramps, stairs, crossings, street adjacency, construction, and landmarks.
- **Hard constraints:** Missing connectivity, stairs, raised curbs, and slopes
  outside the selected mobility profile can be avoided.
- **Soft costs:** Distance and preferences such as steepness or street
  avoidance.
- **Personalization:** Configurable maximum uphill/downhill steepness and
  avoidance preferences.
- **Evaluation method:** Prototype/data-integration demonstrations; the original
  paper is not a clinical validation study.
- **Limitations:** Depends on heterogeneous open data and predominantly addresses
  outdoor rather than room-level indoor routing.
- **Relevance:** Supports profile-specific constraints, transparent route
  comparison, and treating data integration as a first-class problem.

### RW-5. w4all Indoor Navigation for Reduced-Mobility Users

- **Source:** Cardoso, Domingos, and Cláudio, [Indoor Navigation Systems for
  Reduced Mobility Users: The w4all Case Study](https://doi.org/10.1016/j.procs.2016.09.143),
  2016; extended requirements/evaluation in [An Indoor Navigation System for
  Reduced Mobility Users](https://www.scitepress.org/Papers/2020/89753/89753.pdf),
  2020.
- **Year:** 2016/2020.
- **Target user:** People with reduced mobility, explicitly including
  wheelchair users.
- **Indoor or outdoor:** Indoor.
- **Environment:** A four-floor, 23,992 m² university building.
- **Map/data source:** On-site building/barrier survey, manually prepared floor
  maps, points of interest, and Wi-Fi fingerprints for localization.
- **Route-planning method:** A* over graph/floor representations; reduced-
  mobility mode substitutes elevators for stairs and biases routes toward
  wheelchair ramps.
- **Accessibility attributes:** Steps, ramp inclination, door and elevator-door
  width, automatic-door button position and timing, manual-door force and
  direction, revolving doors, stair lifts, accessible toilets, emergency exits,
  security/help locations, elevator status, and door opening hours.
- **Hard constraints:** Large stairs, slope above the user's maximum, a too-
  narrow door, a non-openable door, and a broken required elevator.
- **Soft costs:** Distance, mitigable obstacles, and assistance-dependent
  alternatives; some undesirable transitions receive high weights.
- **Personalization:** Normal versus reduced-mobility mode and user maximum
  incline; less granular than a full preference profile.
- **Evaluation method:** In-building functional testing and questionnaires; the
  extended study reports 47 normal-mobility and 3 reduced-mobility participants.
- **Limitations:** Building-specific survey, small reduced-mobility sample, and
  localization accuracy limitations.
- **Relevance:** Closest precedent for V0.2's indoor attributes. It also shows
  that elevator state and whether a manual door is actually operable can change
  an inconvenience into a hard barrier.

### RW-6. Reasoning About Accessibility Using BIM/IFC Building Graphs

- **Source:** Strug and Ślusarczyk, [Visualization in Engineering 5:10,
  DOI 10.1186/s40327-017-0048-z](https://doi.org/10.1186/s40327-017-0048-z).
- **Year:** 2017.
- **Target user:** People moving through public buildings in wheelchairs; the
  tool also targets building designers.
- **Indoor or outdoor:** Indoor.
- **Environment:** Example public/office-building floor layouts.
- **Map/data source:** IFC building models converted into attributed, directed
  graphs.
- **Route-planning method:** Modified single-source minimum-cost search using
  transition edge costs plus lookup-table costs for crossing rooms.
- **Accessibility attributes:** Space geometry, distance, opening width, stairs
  and stair ramps, door type, door-opening direction, and door effort.
- **Hard constraints:** Stairs without a ramp receive effectively impassable
  cost; inaccessible entrances/transitions are excluded.
- **Soft costs:** Distance, ramp use, and direction-dependent door-opening
  effort.
- **Personalization:** Not a detailed user preference model.
- **Evaluation method:** Implementation on example IFC files and route
  comparisons/visualizations.
- **Limitations:** No reported target-user trial; assumes correct and complete
  IFC content. The authors identify door-cost coefficient selection and dynamic
  building changes as unresolved.
- **Relevance:** Strong support for indoor attributed graphs and door effort;
  also evidence that an undirected graph loses meaningful push/pull direction.

### RW-7. The NavChair Assistive Wheelchair Navigation System

- **Source:** Levine et al., [IEEE Transactions on Rehabilitation Engineering,
  DOI 10.1109/86.808948](https://doi.org/10.1109/86.808948).
- **Year:** 1999.
- **Target user:** People whose physical or cognitive impairments make ordinary
  powered-wheelchair operation difficult.
- **Indoor or outdoor:** Primarily indoor local navigation.
- **Environment:** Corridors, walls, doorways, and local obstacles.
- **Map/data source:** Onboard ultrasonic sensing; its principal behaviors do not
  depend on the semantic accessibility graph used by this EC601 project.
- **Route-planning method:** Shared/assistive control with general obstacle
  avoidance, automatic wall following, and doorway-passage modes.
- **Accessibility attributes:** Free space and obstacles rather than semantic
  slope, surface, or doorway accessibility metadata.
- **Hard constraints:** Collision avoidance and vehicle clearance at the local
  control level.
- **Soft costs:** Not a high-level accessible-route cost model.
- **Personalization:** Adaptive assistance based on user behavior and selected
  operating mode.
- **Evaluation method:** Performance tests of the three navigation modes.
- **Limitations:** Does not solve pre-trip semantic accessible routing; older
  sensing/computing platform and limited target-user validation.
- **Relevance:** Demonstrates that route selection and safe motion execution are
  separate layers. V0.3 need not implement robotics to improve the route model.

### RW-8. Multi-Criteria Shared Control for Wheelchair-Assisted Navigation

- **Source:** Urdiales et al., [Autonomous Robots 30,
  DOI 10.1007/s10514-010-9211-2](https://doi.org/10.1007/s10514-010-9211-2).
- **Year:** 2011 (online 2010).
- **Target user:** People with varied physical and cognitive disabilities.
- **Indoor or outdoor:** Indoor hospital testing.
- **Environment:** Corridor following, turns, doorway traversal, and nearby
  obstacles.
- **Map/data source:** Local sensors and reactive potential-field control rather
  than a manually authored semantic building graph.
- **Route-planning method:** Continuously blends human and robot commands using
  local efficiency measures.
- **Accessibility attributes:** Safety, directness, smoothness, collision risk,
  human intent, and robot efficiency.
- **Hard constraints:** A low-level safeguard prevents collisions.
- **Soft costs:** Efficiency measures trade safety, smoothness, and agreement
  while preserving user control.
- **Personalization:** Assistance adapts continuously to the user's demonstrated
  local capability.
- **Evaluation method:** Thirty volunteers with different disability profiles at
  Fondazione Santa Lucia; trajectory, efficiency, intervention, workload, and
  subjective measures.
- **Limitations:** Reactive shared control is not semantic route selection and
  does not validate V0.2's map weights.
- **Relevance:** Supports future semi-autonomous integration and illustrates
  meaningful task/user metrics, but is beyond V0.3's appropriate scope.

### RW-9. Connected Driverless Wheelchair for Hospital Transport

- **Source:** Baltazar et al., [Autonomous wheelchair for patient's
  transportation on healthcare institutions,
  DOI 10.1007/s42452-021-04304-1](https://doi.org/10.1007/s42452-021-04304-1).
- **Year:** 2021.
- **Target user:** Hospital patients and patient-transport staff.
- **Indoor or outdoor:** Indoor, including intended multi-floor operation.
- **Environment:** Hospital transport from an inpatient service to an operating
  room.
- **Map/data source:** ROS maps, LiDAR/odometry, hospital information-system
  requests, and intended elevator/building integration.
- **Route-planning method:** Autonomous global/local planning, obstacle
  avoidance, task dispatch, and elevator communication.
- **Accessibility attributes:** Free-space traversability, obstacles,
  pickup/drop-off workflow, elevator connectivity, and infrastructure state;
  it is not primarily a wheelchair-comfort cost study.
- **Hard constraints:** Collision avoidance and available building
  infrastructure.
- **Soft costs:** Operational efficiency such as travel time/path efficiency;
  no detailed personalized accessibility weight model is reported.
- **Personalization:** Task/destination integration rather than individual
  route preferences.
- **Evaluation method:** Extensive laboratory tests; planned hospital testing
  was prevented by the COVID-19 pandemic.
- **Limitations:** No final in-hospital deployment evaluation in the paper;
  substantially greater infrastructure, safety, and integration scope than this
  EC601 prototype.
- **Relevance:** Supports patient-transport/caregiver-workload motivation as a
  possible future direction, while showing why it must not be claimed as a
  current V0.2 result.

## Official accessibility guidance relevant to the audit

Official guidance is useful as a reference baseline, but a routing prototype
must not present one jurisdiction's building-code values as a universal measure
of an individual's ability.

- The U.S. Access Board's [2010 ADA Accessibility
  Standards](https://www.access-board.gov/ada/) specify a 32 inch (815 mm)
  minimum clear doorway opening under §404.2.3, subject to scope and exceptions.
- The [ramp guide](https://www.access-board.gov/ada/guides/chapter-4-ramps-and-curb-ramps/)
  states that accessible-route walking surfaces steeper than 1:20 are ramps and
  that a new ramp run is generally limited to 1:12; it also covers cross slope,
  landings, width, and rise, none of which a single `slope` field captures.
- The [floor and ground surface
  guide](https://www.access-board.gov/ada/guides/chapter-3-floor-and-ground-surfaces/)
  requires accessible surfaces to be stable, firm, and slip resistant rather
  than merely assigning every surface a finite inconvenience score.
- The [door guide](https://www.access-board.gov/ada/guides/chapter-4-entrances-doors-and-gates/)
  covers opening force, maneuvering clearance, hardware, closing speed, and
  thresholds in addition to width. Automatic versus manual is only a coarse
  proxy for operability.
- ADA §402 identifies walking surfaces, doorways, ramps, elevators, and platform
  lifts as possible accessible-route components. Elevator presence alone does
  not establish current operability.

These sources do **not** validate V0.2's 0.80 m doorway threshold, 0.02
"comfortable" slope, or penalty weights. They instead provide reference points
and identify missing dimensions that should be recorded during a realistic map
survey.

## How Our Project Differs

### Existing research contribution

Prior work already establishes accessible graph routing, multi-criteria costs,
personalized profiles, wheelchair-specific sidewalk impedance, BIM-derived
indoor graphs, reduced-mobility indoor navigation, and smart-wheelchair control.
The general idea of choosing a longer but more accessible route is therefore not
novel.

### Current prototype contribution

The current project is best described as a lightweight, explainable EC601
prototype that combines:

- a manually authored indoor graph requiring no BIM or GIS pipeline;
- explicit separation of hard feasibility and soft convenience;
- side-by-side shortest, accessible-shortest, and wheelchair-cost routes;
- a human-readable breakdown of why routes differ; and
- a low-cost Python/NetworkX/Matplotlib test bed for experiments.

That combination is useful pedagogically and for rapid scenario prototyping,
but it has not yet been validated with wheelchair users or caregivers.

### Possible future contribution

A defensible future focus is a nursing-home or assisted-care indoor scenario in
which residents, wheelchair users, and caregivers help define feasibility,
route preferences, explanations, and evaluation measures. Caregiver workload
reduction is a motivation, not a current result. Work on detachable autonomous
wheelchair mechanisms for nursing homes explicitly identifies repeated
wheelchair guidance as caregiver burden ([Tobita et al.,
2021](https://www.jstage.jst.go.jp/article/jrobomech/33/1/33_69/_pdf)), and hospital
transport research provides a related workflow precedent, but neither validates
the present cost function.

Future semi-autonomous integration could become a contribution only after route
data, user requirements, and evaluation are credible. It should be treated as a
separate execution/safety layer rather than implied by the current graph demo.

