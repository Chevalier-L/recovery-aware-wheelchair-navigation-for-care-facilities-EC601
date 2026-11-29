# Project audit and recovery research direction

**Dated: 2026-10-11.** Project: Recovery-Aware Wheelchair Navigation for Care Facilities. Proposed research focus: **Accessibility-Constrained Recovery Decisions with Caregiver Assistance**.

This document contains deliverables A–G: architecture, consistency findings, research direction, hypothesis review, evaluation recommendations, next steps, and verification. It updates the forward roadmap; it does not rewrite Sprint 1 or the V0.2–V0.6 evidence records. It authorizes no recovery implementation.

## Current status and main judgment

The repository provides a useful, tested **static route-planning foundation**, including explicit unknown states, hard-constraint filtering, fixed profile costs, provenance, external simulated topology, and a Streamlit comparison interface. It does not execute wheelchair trips, detect blockages, wait, resume, choose recovery actions, contact caregivers, or implement resident override. Technical tests do not validate an assistive mobility product.

The research shift is reasonable, but its novelty is unresolved. Accessibility-aware routing, waiting versus rerouting, and asking humans for help all have precedents. Adding those actions to a state machine would demonstrate engineering integration. A defensible next study must isolate a decision tradeoff and test its limits, including cases where the proposed policy offers no benefit.

**Recommendation:** establish H1 as an eligibility requirement and technical control, then investigate a narrow H2 decision problem with explicitly modeled assistance delays and tasks. Defer H3 effectiveness claims until resident evidence is available. First measure whether the existing environments offer meaningful rerouting opportunities; do not make rerouting the centerpiece by assumption.

### Repository state at audit entry

- Branch `main`; HEAD `12c6b8f72c08330f7dc61597850c64c6284b1a6a` (`Add V0.7 explainable route comparison UI`). Tag `v0.7` points to the same commit. Tags `v0.2` through `v0.7` exist.
- README, SPRINT1, `streamlit_app.py`, and `test_streamlit_app.py` already had unstaged changes. AGENTS.md and FACULTY.md were untracked. The reviewed working tree therefore includes UI work beyond the frozen V0.7 commit.
- The V0.7 tag is a Git milestone. Python package metadata still says `0.5.0`; neither fact implies recovery functionality.
- This audit preserves those changes and the tag. Only this document and a minimal README alignment are added by this task.

## A — Implemented architecture and evidence

Classification: **T** = Implemented and tested; **V** = Implemented but insufficiently validated; **A** = Prototype assumption; **P** = Planned only; **N** = Not supported by the current system. T describes software behavior, not clinical validity. Several components have both T behavior and A/V inputs.

| Component and source | Actual behavior and assumptions | Supporting tests | Limits and recovery reuse |
| --- | --- | --- | --- |
| 1. Parsing: [map_graph.py](../src/wheelchair_navigation/map_graph.py):126–320; [real_map_import.py](../src/wheelchair_navigation/real_map_import.py):23–145 | **T:** validates references, duplicates, finite coordinates, positive distances and attribute states; CSV validates seven observations per edge. **A:** omitted node availability defaults to true for legacy compatibility; CSV nodes have no availability column. | `test_map_graph.py`; `test_real_map_import.py` | Reuse the schema and validation. A real-data or recovery input contract must explicitly address node availability and distinguish absent observations from compatibility defaults. CSV refuses unknown availability, while JSON permits explicit unknown; this is documented, not an accidental coercion. |
| 2. Graph construction: `map_graph.py`:126; [open_rmf_clinic.py](../src/wheelchair_navigation/open_rmf_clinic.py):65–211 | **T:** undirected, single-floor NetworkX graph; adapter extracts a pinned Clinic region, collapses unnamed degree-two chains, sums calibrated lane lengths, and preserves traces. | `test_open_rmf_clinic.py`, including all-pairs distance and two-cycle preservation | Reuse connectivity and distances for decision experiments. **V:** calibration is not a measured facility survey. Directional slopes, turning space, one-way access and physical maneuverability are not represented. |
| 3. Hard constraints: [routing.py](../src/wheelchair_navigation/routing.py):216–265,549–574 | **T:** excludes false node/edge availability, stairs, excessive known slope, insufficient known door width, untraversable surfaces, and policy-rejected unknowns. Unknown availability is excluded under both policies. | `test_routing.py`; `test_unknown_availability.py` | Reuse eligibility checks before ranking any candidate reroute. **A:** thresholds and the global availability flag do not establish individual physical accessibility. |
| 4. Mobility profiles: `routing.py`:29–113 | **T/A:** three fixed synthetic examples (`balanced`, `slope_sensitive`, `door_sensitive`), with different hard limits and soft weights. | Profile, slope and door tests in `test_routing.py`; parameter trace tests in `test_provenance.py` | **V:** no resident-specific calibration or validated archetypes. No adaptive weights or preference learning. Frozen dataclasses contain mutable dictionaries; isolation would need attention if future code modifies profiles. |
| 5. Route planning: `routing.py`:601–667 | **T:** shortest distance on the full graph; shortest distance after filtering; lowest generalized cost after filtering. Calls weighted `nx.shortest_path`, using its default Dijkstra method, not A*. | `test_routing.py`; static scenarios in `test_evaluation.py` | Reuse the filtered planner. **P:** changing an active route after disruption; no trip state, event time, obstacle memory or recovery policy exists. |
| 6. Generalized cost: `routing.py`:267–339,387–541 | **T:** additive distance, distance-scaled slope/surface, narrow/manual-door and unknown penalties. Selection and feasible-route reporting use the same edge cost function. Infeasible or availability-indeterminate routes receive no wheelchair score. | Cost decomposition, length scaling, segmentation and unknown-exposure tests | Reuse as a disclosed route-ranking proxy. **A/V:** its units are not seconds, risk, energy or caregiver burden. Do not add waiting seconds or assistance minutes directly to this score. |
| 7. Unknown handling: [data_semantics.py](../src/wheelchair_navigation/data_semantics.py):21–47; `routing.py`:577–598 | **T:** known/unknown/not-applicable remain distinct. `allow_with_penalty` permits some unknown attributes; `reject` excludes them. Required unknown availability raises `IndeterminateAccessibilityError`, a ValueError subclass. | `test_unknown_availability.py`; unknown-policy and loader tests | Reuse the distinctions. Policy-admissible does not mean verified accessible. **P:** observation expiry, runtime clearance and assistance-based verification. Mixed causes of unavailable routes need an explicit future decision contract. |
| 8. Provenance: [provenance.py](../src/wheelchair_navigation/provenance.py):86–244,246–340; [dataset_audit.py](../src/wheelchair_navigation/dataset_audit.py):16–91 | **T:** sidecars derive values from routing fields; source/confidence/date reports and exact-parameter registers. Reporting freshness defaults to 180 days. Dataset provenance counts seven fields; route quality counts five accessibility fields. | `test_provenance.py`; import/audit and overlay tests | Reuse traceability. **A:** qualitative confidence is not probability. Freshness does not expire routes, infer clearance or change cost. Node/availability provenance needs separate attention for recovery; current route freshness counts do not cover it. |
| 9. Route comparison: [evaluation.py](../src/wheelchair_navigation/evaluation.py):23–220; [cli.py](../src/wheelchair_navigation/cli.py):120–179; [visualization.py](../src/wheelchair_navigation/visualization.py):22–149 | **T:** compares distance, cost, constraints and exposure; draws graph alternatives and distinguishes unknown availability. | `test_evaluation.py`, `test_cli.py`, `test_visualization.py`, availability/overlay CLI tests | Reuse reporting, not the evaluator as a recovery benchmark: it assumes all three route objects exist and has no time, assistance or unresolved-episode outcome. See reproduced edge cases below. |
| 10. Streamlit: [streamlit_app.py](../src/wheelchair_navigation/streamlit_app.py):130–210,251–392 | **T:** submitted static calculations, available/indeterminate/infeasible results, separate geometric feasibility, copied result snapshots and draft-change notices. Catches indeterminate before broader ValueError. | `test_streamlit_app.py`, including AppTest submissions, map switching and snapshot isolation | Reuse the comparison UI. **V:** usability/accessibility with intended residents is untested. A submit button is not a destination-execution interface, emergency stop, consent channel or caregiver console. Broad ValueError handling is adequate for current fixed inputs but must not hide future execution/system faults as no-path results. |
| 11. Evaluation and tests: [evaluation_scenarios.json](../data/evaluation_scenarios.json); `tests/` | **T:** deterministic tests for three deliberately authored route examples, source extraction, overlay separation, unknowns, APIs, CLIs and UI behavior. | Full-suite result recorded in G | **V:** scenarios are demonstrations, not representative samples. **P:** held-out recovery evaluation, assistance failures and preference assessment. **N:** evidence of physical stopping, collision avoidance, real caregiver response or deployment reliability. |

The current cost model is explainable and small enough to reuse. No framework replacement or generic architecture layer is justified by this audit. The main missing layer is a precisely defined research problem, followed by a small decision experiment if that problem survives review.

Existing guardrails are substantive: overlays can fill only explicit unknown fields; cannot change geometry, distances, connectivity or confirmed values; require `synthetic_scenario` provenance and no measurement dates. Tests check raw-file preservation and reloading independence. See [the data dictionary](data_dictionary.md#explicit-sparse-prototype-overlay) and [V0.6 pilot](V06_PILOT_PLAN.md).

## B / G — Prioritized consistency findings

No demonstrated P0 route-eligibility defect was found in the inspected supported workflows. The absence of physical navigation is an explicitly recognized scope boundary, not itself a bug. The safety concepts below are nevertheless **design gates**: a future implementation must not assume them away.

Line references describe the audited working tree; README references in this table refer to its pre-audit contents. “Before V0.8” means before using the affected behavior in that study, not authorization to edit code now.

| ID / priority | Exact evidence and impact | Smallest recommended action | Before V0.8? / change type |
| --- | --- | --- | --- |
| F1 **P1** — Intended scope looks implemented | README:26–35 labels obstacle handling, recovery, escalation and override as “Current Scope”, despite the limitation at :16–17 and no corresponding execution code. This creates an avoidable capability ambiguity. | Label intended scope, identify the actual V0.7 static foundation and link this dated roadmap. **Addressed in this task.** | Yes / documentation |
| F2 **P1** — Stop/handoff outcome contract is incomplete | SPRINT1:84–87,63–65 ends failed recovery in stopped handoff and emits a request; no model for transmission failure, unacknowledged requests, arrival, failed intervention or unresolved waiting exists. SPRINT1:167 already correctly says stopped handoff is not independent success. | Preserve that distinction and add explicit unresolved outcomes, separate assistance events and responsibility assumptions to the future specification; see C below. A graph-only study must not call stopped or requested “safe/recovered”. | Yes, as study definitions / design; actual workflow requires user research |
| F3 **P1** — Candidate contribution exceeds current evidence | SPRINT1:254 proposes a recovery/handoff workflow; `docs/RELATED_WORK.md`:404–418 still emphasizes route choices and future integration. OSCAR, Simons and PAINT already address adjacent decisions. A help button plus rerouting does not establish novelty. | Use the narrow H2 question and competing explanations below; complete a methods comparison before an originality claim. Treat static routing as the preserved foundation. | Yes / literature and research design |
| F4 **P1** — Static evaluator cannot evaluate disruptions | `evaluation.py`:32–37,100–138 requires three routes. Three checked-in scenarios test route tradeoffs, not waiting, no-route episodes, response failure or resolution. Route cost is not recovery time or intervention effort. | Specify an episode/outcome record and matched temporal baselines before coding it. Retain the static evaluator and its regression cases. | Yes / evaluation design; future code separately authorized |
| F5 **P1** — Product and caregiver assumptions remain unvalidated | SPRINT1:11 explicitly leaves resident stop-input accessibility unvalidated; `V04_REMAINING_EVIDENCE_GAPS.md`:13–25 leaves roles, maintenance and outcomes open. No project participant or facility-response data exists. | Define the simulated population/roles as assumptions. Obtain appropriately approved formative evidence before claiming usable override, reliable handoff, product benefit or caregiver workload reduction. Do not set a guaranteed response time. | Assumptions yes; direct evidence before product claims / user research |
| F5a **P1** — External simulation can be mislabeled as real observations | `real_map_import.py`:106–107 rejects only `synthetic`/`synthetic_scenario`; shared provenance accepts `external_simulation`. At :130–135, real mode emits `synthetic=false` and a manually collected description even for externally simulated rows. R5 reproduces this. Source sidecars retain the truth, but dataset-level labels conflict with it. | Reject `external_simulation` in real-observation import; leave the separate external adapter unchanged. Add a source-mode rejection test alongside the two existing synthetic-source cases. **Proposed only.** | Before real-data import/evidence use; not a blocker for clearly synthetic episodes / code + test |
| F6 **P2** — Zero-distance evaluation crashes | `evaluation.py`:40–41 divides by shortest distance; :72–97 accepts equal endpoints; `evaluation_cli.py`:42 does not catch ZeroDivisionError. Reproduction R1 below. UI rejects equal endpoints at `streamlit_app.py`:134–135. | Choose an evaluator contract: reject equal endpoints with a clear ValueError, or report an undefined detour ratio while preserving supported zero-edge routing. Add one targeted test. **Proposed only.** | Yes if evaluator reused / code + test |
| F7 **P2** — Provenance validation differs by entry point | `provenance.py`:211–220 parses dates independently; `real_map_import.py`:111–112 rejects verification before collection. JSON accepts the same reversed chronology (R2). This can misstate freshness, though freshness currently changes no route. | Decide one chronology contract and validate at the shared sidecar boundary, retaining CSV error context; add JSON/CSV parity coverage. **Proposed only.** | Yes if freshness used as a decision input / code + test |
| F8 **P2** — CLI comparison stops on confirmed infeasibility | `cli.py`:132–148 catches only indeterminate per planner; a confirmed no-path ValueError exits before printing geometric results. UI :140–150 preserves per-planner statuses. R3 below. Existing CLI tests cover successful/indeterminate comparisons. | Preserve a per-route unavailable result in CLI, without mapping all ValueError failures to topology failures. Add a confirmed-barrier case. **Proposed only; this is an interface inconsistency, not unsafe routing.** | Optional for a UI-only study / code + test |
| F9 **P2** — Diagnostics omit simultaneous node causes by design | `routing.py`:495–500 adds false-node reasons only when no edge issue exists. `test_routing.py`:332–343 explicitly expects edge-only reporting when both occur (R4). Feasibility remains false and score remains absent. | Document edge-first reason semantics; if research needs all causes, propose a separate node-diagnostic field and definition before changing existing reason counts. Do not weaken the compatibility test. | Yes for cause-based recovery metrics / design; possible later code |
| F10 **P2** — Redundancy and overlay selection are not representative | `V06_PILOT_PLAN.md`:44–85,185–218 selects a two-cycle core; overlay covers 10 nodes/11 edges, while eight destination branches retain unknown availability. Synthetic assisted-care tradeoffs were deliberately authored. | Run the proposed OD/blocked-edge study before relying on rerouting frequency; retain branches and failures in denominators. Report synthetic and external-topology strata separately. | Yes / experiment design, then lightweight analysis |
| F11 **P2** — Admissibility, freshness and completeness could be conflated | `routing.py`:445–466 reports five fields; `dataset_audit.py`:36–49 counts seven; `V05_DATA_PROVENANCE.md`:64–139 documents report-only freshness and completeness. Current labels do not prove clearance, verified accessibility or reliability. | Keep definitions separate. Decide how a *future* policy handles stale/unverified observations and unavailable nodes; do not silently change existing routing or treat “recent” as clearance. | Yes if uncertainty enters recovery / design; documentation already explains current behavior |
| F12 **P2** — Historical roadmap has stale forward items | SPRINT1:116 says destination UI pending; :123–159 plans a simulator/navigation stack and stop-only comparison. V0.4 conclusion:99–105 points to V0.5. These reflect earlier phases and are not present commitments. | Use this dated document for forward decisions. If annotating later, distinguish static destination selection from trip execution and label old next steps as historical. Keep original test counts/dates. | Roadmap precedence addressed here / documentation |
| F13 **P2** — PeTRA setting is misdescribed | SPRINT1:176,216 describes bed transport. The [author's project/publication page](https://andreaszachariae.github.io/) describes walking and seated wheelchair modes. This understates its relevance and could distort the gap analysis. | Use the corrected interpretation in the literature table here. Propose a dated factual correction to historical notes; leave the already modified SPRINT1 untouched in this audit. | Before literature-based novelty claims / documentation |
| F14 **P3** — Version metadata and deep immutability wording | `pyproject.toml`:7 and `__init__.py`:55 say 0.5.0, while Git has V0.7. `V05_EVIDENCE_TRACEABILITY.md`:16 calls profiles immutable, but `routing.py`:74–77 stores mutable dicts. Current UI does not mutate them. | Clarify package version versus milestone; use “fixed synthetic profiles” in new descriptions. Resolve release bookkeeping/deep immutability only in a separately scoped change if needed. | No / documentation; optional code |

### Reproducible evidence, without repository code changes

**R1:** in the project virtual environment, load `data/assisted_care_map.json`, construct `ScenarioDefinition('same', 'same endpoints', 'entrance', 'entrance', ('balanced',))`, and call `evaluate_scenario`. It returns three zero-distance routes. Calling `format_evaluation` then raises `ZeroDivisionError: division by zero` at `detour_ratio`. `tests/test_evaluation.py`:6–121 tests only distinct-endpoint checked-in cases; `test_routing.py`:316–329 intentionally supports zero-edge routes. Correct the evaluation boundary rather than removing valid routing behavior.

**R2:** load a valid two-node/one-edge JSON map with slope provenance `{"source":"manual_measurement","collected_at":"2026-10-01","verified_at":"2026-01-01"}`. Loading succeeds; effective date is 2026-01-01 and freshness at 2026-10-11 is `stale`. The equivalent CSV chronology is rejected by the importer; `test_real_map_import.py`:89–101 covers earlier verification, but `test_provenance.py` has no JSON reversed-date case. No real measurement is claimed by these invented repro values.

**R3:** two nodes A/B, B availability false, one 1 m hallway edge with availability true, stairs false, slope 0 and smooth surface. `cli.main(['--start','A','--destination','B','--map',temporary_map,'--output',temporary_plot])` prints `Error: No wheelchair-accessible route from 'A' to 'B'`, returns 1 and produces no comparison plot. A geometric route exists; the wheelchair planners correctly refuse B. This reproduces CLI/UI presentation divergence, not an eligibility failure.

**R4:** use the same map with `stairs=true`. `evaluate_route(graph,['A','B'])` reports only `('A -> B: contains stairs',)` and no score. With `stairs=false`, it reports `('B: marked wheelchair-inaccessible',)`. This behavior is already encoded by the combined-issue test; it is a diagnostic limitation rather than a newly discovered feasibility bug.

**R5:** read `tests/fixtures/v06_synthetic_test_fixture_observations.csv` with `read_rows(..., COLLECTION_COLUMNS)`, set every row's `data_source` to `external_simulation`, write a temporary CSV, then call `build_map` with the existing fixture node CSV, `name='audit-repro-only'` and `dataset_type='real_observations'`. It succeeds with `dataset_type='real_observations'`, `synthetic=False`, and distance provenance source `external_simulation`; the description says manually collected. This is an invented parser reproduction, not a real dataset. `test_real_map_import.py`:72–74 rejects `synthetic` and `test_clinic_overlay.py`:323–337 rejects `synthetic_scenario`, but neither tests `external_simulation` in real mode.

All map repros used temporary directories outside the repository. No correction was applied.

## C / D — Research direction, evidence and hypotheses

### Question and scope

Candidate broad question: **How should a graph-based wheelchair navigation system choose between waiting, accessibility-constrained rerouting, and requesting caregiver assistance when indoor routes become temporarily blocked or uncertain?**

Recommended narrower question: **Under explicitly modeled blockage durations, assistance-task types and delayed/absent caregiver responses, when does an assistance-aware decision rule improve task outcomes and resident waiting time relative to fixed-threshold rules, while preserving the same route-eligibility constraints?**

This is a proposed decision-level study, conditional on its assumptions. It does not presume a learned policy, a novel planner, guaranteed availability, or a positive result. If route redundancy is rare, waiting versus targeted assistance may be the relevant comparison. If clearance/response information is unavailable, the study should test sensitivity to estimation error rather than assume an oracle.

### Literature comparison and reading boundaries

The table separates directly checked content from interpretation. “Abstract” does not mean a complete methods/results review. User-provided summaries informed the questions; only the independently checked portions below are treated as verified. Older participant-literature records remain secondary project evidence and were not all independently reverified in this audit.

| Work / verified bibliographic record | Checked content and relevance | Boundary for this project |
| --- | --- | --- |
| **Mingyu Guo and Weisong Shi (2026)**, *Autonomous Wheelchairs Deployment in Healthcare Facilities: Requirements and Challenges*, Delaware Journal of Public Health 12(1), 12–18; [DOI / full-text record](https://pmc.ncbi.nlm.nih.gov/articles/PMC13048751/), 10.32481/djph.2026.03.05 | Deployment/recovery sections and bibliographic material checked. Explicit recovery, caregiver involvement and workflow constraints are already a stated research agenda. | Vision/requirements evidence, not measured benefit of our policy; clinical relevance alone is not an original contribution. |
| **Andreas Zachariae, Frederik Plahl, Yucheng Tang, Ilshat Mamaev, Björn Hein and Christian Wurll (2024)**, *Human-robot interactions in autonomous hospital transports*, Robotics and Autonomous Systems 179, 104755; [publisher abstract](https://www.sciencedirect.com/science/article/pii/S0921889024001398), DOI 10.1016/j.robot.2024.104755 | Abstract/metadata and [author summary](https://andreaszachariae.github.io/) checked. PeTRA has patient/staff interaction and hospital evaluation; author material describes walking and seated wheelchair transport. | Earlier bed-only wording is inaccurate. These interfaces and deployment settings do not validate this project's resident inputs or assistance lifecycle. |
| **Walid Benayed and Mohamed Slim Masmoudi (2026)**, *Voice-controlled autonomous navigation for smart wheelchairs using ROS-based SLAM*, Scientific Reports 16(1), 4691; [record and abstract](https://pubmed.ncbi.nlm.nih.gov/41530240/), DOI 10.1038/s41598-025-34814-6 | Final metadata and abstract checked: voice interaction, SLAM integration, adaptive speed and calibrated emergency stopping are reported. Publication year is 2026 despite the DOI's 2025 string. | Does not establish our physical capabilities. The abstract does not establish caregiver escalation; absence from an abstract is not proof the full paper omits it. Do not import its thresholds as clinical limits. |
| **Hshmat Sahak, Aoran Jiao, Nicholas Rhinehart and Tim Barfoot (2026)**, *OSCAR: Obstacle Survival Curves for Adaptive Robot Navigation*, [arXiv:2606.00990v2](https://arxiv.org/abs/2606.00990v2), preprint | Abstract/version record checked: class-conditioned residual clearance distributions, censored observations, obstacle memory and graph patience thresholds for waiting versus rerouting. | Direct prior art for that decision. Full methods/baseline comparison remains necessary; we have neither implemented nor reproduced OSCAR. No evidence here that adding wheelchair constraints alone creates novelty. |
| **Cody Simons, Zhichao Liu, Brandon Marcus, Amit K. Roy-Chowdhury and Konstantinos Karydis**, *Language-guided Robust Navigation for Mobile Robots in Dynamically-changing Environments*, [2024 preprint / method](https://arxiv.org/html/2409.19459v1) | Preprint method checked: changes in replanned path **length** trigger human queries; feedback becomes waypoints. Its 25% threshold is empirical for its experiments. | User cites the 2025 conference version. A CASE 2025 record was located, but accessible IEEE metadata was blocked; final proceedings metadata still needs primary verification. Cite the checked 2024 version for method claims. Human querying is established; it does not equal caregiver arrival or physical intervention. |
| **Annie Xie, Fahim Tajwar, Archit Sharma and Chelsea Finn (2022)**, *When to Ask for Help: Proactive Interventions in Autonomous Reinforcement Learning* (PAINT), NeurIPS 2022; [author preprint record](https://arxiv.org/abs/2210.10765) | Abstract and conference attribution checked. Learns to detect/avoid irreversible states and proactively request external intervention in continuous-control environments. | A conceptual precedent for help before irrecoverability, not a wheelchair recovery policy. Full methods, assumptions and relevance to graph blockage remain to be reviewed; do not claim faithful reproduction. |
| **Paula W. Rushton, Ben W. Mortenson, Pooja Viswanathan, Rosalie H. Wang, William C. Miller, Laura Hurd Clarke and CanWheel Research Team (2017)**, *Intelligent power wheelchair use in long-term care: potential users' experiences and perceptions*, Disability and Rehabilitation: Assistive Technology 12(7), 740–746; [full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC5503679/), DOI 10.1080/17483107.2016.1260653 | Methods/discussion checked: ten residents with mild/moderate cognitive impairment, three control modes simulated by Wizard of Oz, supervised tasks and interviews. Concerns include frequent stopping and control over mobility. | Supports heterogeneous autonomy and acceptability questions. Does not validate unsupervised autonomy, a stop interface, universal preferences or low redundancy across all facilities. |
| **Delphine Labbé, Daryl G. Yao, William C. Miller, François Routhier, Paula W. Rushton, Louise Demers and W. Ben Mortenson (2024)**, *Positive and negative experiences of caregivers helping power wheelchair users: a mixed-method study*, Disability and Rehabilitation: Assistive Technology 19(8), 2845–2856; [record and abstract](https://pubmed.ncbi.nlm.nih.gov/38341650/), DOI 10.1080/17483107.2024.2313080 | Abstract/metadata checked: 23 **family** caregivers; quantitative and interview evidence includes physical help, verbal assistance and positive caregiving experiences. | Request count cannot summarize these different tasks or establish reduced burden. Transfer to paid care-facility staff, response times and staffing capacity is unvalidated. |
| **Stephanie Decker Hurt et al. (2026)**, *Patient Perspectives on an Autonomous Wheelchair Transport Pilot in a Tertiary Medical Center: A Cross-Sectional Survey*, Journal of Primary Care & Community Health 17, 21501319261463381; [full-text record](https://pmc.ncbi.nlm.nih.gov/articles/PMC13333049/), DOI 10.1177/21501319261463381 | Pilot setup/limitations checked: bounded outpatient routes with staff support and voluntary patient feedback. | Deployment precedent, not a comparison of recovery policies, a long-term-care population study or a formal safety assessment. |

Accessibility-aware personalized routing is established in the [existing routing review](RELATED_WORK.md) and [participant-evidence synthesis](V04_LITERATURE_USER_EVIDENCE.md), including Gharebaghi et al. ([2021 paper](https://doi.org/10.3390/ijgi10020065)). Those records support concepts, not current numerical weights. The remaining Sprint 1 bibliography is not being recertified wholesale: especially final Khalil review metadata and NAVER proceedings details remain subject to the limitations already recorded there.

**Potential gap, not proven absence:** the joint effect of route eligibility, assistance type/response uncertainty, and the consequences of unresolved waiting in a disclosed care-mobility decision model. A defensible comparison must check whether existing methods already cover these inputs and outcomes. Distinguish a novel method from domain adaptation, an engineering integration, and product validation.

### Hypothesis review

| Candidate | Assessment and evidence needed | Inputs now / feasibility |
| --- | --- | --- |
| **H1: accessibility-aware recovery prevents inappropriate reroutes** | Strong engineering requirement, weak standalone novelty: constraining route feasibility is established. Evidence is fewer modeled constraint violations under identical disruptions; an unconstrained policy may tie when all alternatives are eligible. A constructed inaccessible shortcut alone proves the filter works, not an original research result. | Static graph attributes/profiles exist, mostly synthetic or unknown. Feasible as a simulation-only constraint-blind ablation and regression control; no physical execution of an ineligible alternative. Does not verify real accessibility. |
| **H2: assistance type, response delay and waiting cost improve decisions over fixed thresholds** | Most defensible conditional study candidate. Needs matched rules and sensitivity to response/clearance estimation error. Evidence for: better held-out completion/waiting tradeoffs with no extra constraint violations and acceptable task effort. Evidence against: no benefit over tuned simple rules, more unresolved waiting, or benefit only with oracle inputs/one favored burden scale. | No response, clearance or caregiver-effort observations exist. Use disclosed experimental ranges, absent-response cases and task-specific durations, not invented clinical estimates. A small nonlearning rule comparison is plausible within EC601; benefit would remain conditional on modeled inputs. |
| **H3: resident preferences improve acceptability without relaxing constraints** | Personalization is established; acceptability requires resident evidence. Evidence for/against must include preference disagreement and choice consistency, not only a policy matching the synthetic weights it was given. Staff approval cannot stand in for resident preferences. | Fixed synthetic profiles are not elicited preferences. A scenario sensitivity study can show behavioral effects but cannot validate acceptance. Defer claims and resident trials pending recruitment, accessible communication and appropriate ethics/consent arrangements. |

## Critical safety and human-factors assumptions

### Stop, assistance and resolution are distinct

**Stopping is not automatically safe, recovered, or an acceptable end of service.** A stationary resident may block circulation, become anxious, miss care or wait indefinitely. The graph model cannot verify that a waiting position is physically suitable. “Monitored waiting” is a candidate state whose monitoring, ownership and limits must be specified; it is not made safe by its name.

For any future experiment that includes assistance, distinguish these observable events:

| Event / state | Required interpretation |
| --- | --- |
| Motion stopped | Motion command ceased in the model; physical stopping distance and stability are not verified. |
| Waiting started / updated | Resident delay accumulates; known, unknown and stale observations remain distinguishable. |
| Request attempted / delivered / failed | A request names a task and intended recipient. Transmission success is separate from acceptance. |
| Acknowledged / declined / unacknowledged | Someone explicitly accepts or rejects the task; acknowledgement does not mean arrival or permission to move. |
| Arrived / remote task started | Physical arrival is relevant only for in-person assistance; remote verification can have a different lifecycle. |
| Intervention completed / failed | The assigned task was attempted, with a recorded result. Removing a cart and checking a doorway are different tasks. |
| Resolution verified / unresolved | A new observation and route-eligibility check support the next decision. Only goal reached counts as trip completion; task resolution or handing over control is reported separately. |

A full distributed workflow is not required for the first study. Separate timestamps and outcomes can model these distinctions without building messaging infrastructure. An episode ending unacknowledged or unresolved at the evaluation horizon remains an unsuccessful/censored outcome; do not discard it or assign an arrival time.

Candidate escalation handles missing acknowledgement, excessive waiting or failed intervention. Before implementing it, define the responsible role, what escalation can actually do, retry/duplicate suppression and what happens with no responder. Repeated alerts do not create caregiver capacity. No timeout or retry value is established as a clinical safety limit by this audit.

### Assistance has task-dependent costs

Route-status confirmation, accessibility checking, obstacle removal, physical assistance and authorization/supervision are different services. They differ in travel time, skill, hands-on time and whether they can resolve the obstruction. A caregiver cannot authorize an inaccessible edge to become eligible; if assistance changes the physical condition or operating mode, that requires a distinct observation/assumption and appropriate scope.

Record delivered requests, acknowledgements, visits, travel time, task duration, repeated alerts and unresolved tasks separately. A burden proxy can report minutes by task plus interruption counts. Any weighted sum must be labeled an **unvalidated experimental utility**, tested across weights and never described as measured workload reduction. Do not import Labbé's family-caregiver scores as care-facility staff cost coefficients.

### Resident autonomy and communication

Residents vary in cognition, motor function, speech, fatigue, independent driving ability and preferred assistance. The README target is a candidate subgroup, not a statement about all care-facility residents. Inability to drive continuously does not imply inability to choose, nor prove access to a particular override.

Before any occupied trial, investigate whether destination/route confirmation and stopping are practical for that person, using an assessed accessible input. Voice, a large button and a pull cord remain alternatives to investigate; none is selected or validated here. Staff access is an additional control, not evidence of resident control. Silence, inability to answer and caregiver acknowledgement must not silently become resident consent.

A conservative policy may impose avoidable waiting, long detours or dependency; staff convenience can conflict with a resident's destination, urgency, familiarity or preference to wait. Keep those concerns visible even while hard modeled constraints remain mandatory. Preference disagreement and inability to communicate are different outcomes. Formative research must preserve resident voice, use appropriate consent/support and avoid equating small samples with population validation.

### Wrong decisions and responsibility boundaries

| Failure | Decision-level treatment / limitation |
| --- | --- |
| False clearance or premature resumption | Record separately from delays. Clearance needs explicit modeled evidence; unknown/missing input is not clearance. Test delayed, contradictory and erroneous inputs against hidden scenario truth. Ground truth is evaluation-only, not policy knowledge. |
| Reroute violates a hard constraint | Separate invariant/eligibility failure; a low time or burden score cannot compensate for it. This measures model compliance, not physical collision safety. |
| Unnecessary waiting/rerouting | Quantify added delay/distance, but define “unnecessary” using a declared hindsight comparator and information available at the decision. A reasonable uncertain decision can be unlucky without being incorrect. |
| Missed, delayed or repeated assistance | Report tasks unresolved at horizon, delivery/response delays and duplicate interruptions. Do not count a request as successful recovery. |
| Stale or uncertain route information | Keep data age, value uncertainty, current blockage and verified clearance separate. Existing 180-day freshness labels are reporting assumptions, not runtime authorization. |
| Harmful reliance or location disclosure | Limit initial experiments to scripted graph episodes. No occupied use or certified accessibility guidance; synthetic traces need no resident identifiers. Future handoff should minimize location/identity data, restrict access and define retention/ownership. |

Physical use remains outside this study. It would require separately validated stopping/clearance mechanisms, speed limits, resident-accessible controls, a physical emergency stop, supervision and explicit responsibility arrangements. A simulator with zero contacts cannot substitute for those checks.

## C — Environment realism and proposed topology experiment

The following are **read-only structural counts calculated during this audit**, not results of a blocked-edge recovery experiment:

| Existing graph | Nodes / edges / components | Independent cycle rank (`E − V + C`) | Bridges |
| --- | --- | ---: | ---: |
| `data/indoor_map.json` | 9 / 10 / 1 | 2 | 2 |
| `data/assisted_care_map.json` | 18 / 20 / 1 | 3 | 4 |
| Raw `data/open_rmf_clinic_l1.json` | 18 / 19 / 1 | 2 | 8 |

Both authored and external graphs contain loops; they are not all single corridors. Removing a bridge disconnects the graph, but it disrupts a particular OD trip only if that trip crosses the resulting partition. Neither cycle count nor bridge fraction is a rerouting opportunity rate.

Clinic provenance is unusually clear: upstream L1 graph 0 has 54 nodes/55 lanes; selected region 39/40; reduced graph 18/19. The raw wheelchair availability is unknown for all 18 nodes/19 edges. Its synthetic overlay fills 10 nodes/11 edges in the two-cycle core, not the eight destination branches. Raw Clinic thus supports geometric reachability experiments but cannot establish a baseline eligible wheelchair trip. Overlay-conditioned opportunities are synthetic accessibility results on external geometry. See [pilot selection and boundaries](V06_PILOT_PLAN.md#structural-audit-and-selected-region).

**Proposed lightweight experiment — not implemented or run here:**

1. Predefine OD pairs over each whole map, with all pairs as a descriptive analysis and a separate destination-relevant subset. Report exclusions and initially unavailable/indeterminate pairs rather than silently sampling only successful routes. Hold map, profile and unknown policy fixed within each stratum.
2. For each initially eligible trip, select its baseline route with a deterministic tie rule. Block each edge on that route in turn in an in-memory copy. Use one edge at a time; count `(map, profile, policy, OD, blocked edge)` opportunities explicitly. Report a pair-weighted summary as well so long paths do not dominate solely by having more events.
3. Report whether a geometric alternative exists, whether an alternative meets the unchanged modeled constraints, and its added distance. Report policy-admissible unknowns separately from completely known alternatives. Raw-Clinic wheelchair opportunity rate is **undefined when no initial trip is eligible**, not 0% and not proof that rerouting is impossible.
4. Define rerouting opportunity rate as eligible blocked-trip instances with an eligible alternate path divided by eligible baseline blocked-trip instances. Separately disclose geometric rates, disconnections, indeterminate results and data exclusions. Identify bridge versus nonbridge disruptions and failures at room-entry edges.
5. Test operational reasonableness through detour sensitivity, not one invented universal acceptable-detour threshold. Physical navigability and resident acceptability remain unmeasured. Do not collapse every interior point of a reduced lane into an indistinguishable node event without stating that approximation.

This can falsify an assumption of abundant alternatives on these maps. It cannot establish the topology of care facilities generally: region selection, synthetic values, endpoint selection and graph reduction all limit transfer. If useful rerouting opportunities are scarce, narrow the study to waiting and task-specific assistance instead of adding contrived loops.

## E — Candidate evaluation design

### Common experiment contract

Use a graph-level episode: fixed OD, profile, unknown policy, blockage event stream, modeled travel times, observation channel, assistance-task outcomes and a finite evaluation horizon. All policies receive the same information and paired event realizations. Existing edge distance is not travel time; if time is derived using an assumed speed, disclose it as an experiment input, not a physical wheelchair limit. The old Sprint 1 five-second wait, one-search bound and simulated speed are provisional historical settings, not calibrated or adopted V0.8 parameters.

Events may script blockage and clearance. A true-clearance event known only to the evaluator and an observed-clearance message supplied to the policy must be distinguishable. Include missing, late and incorrect messages if false-clearance behavior is evaluated. A controller receiving perfect clearance cannot demonstrate sensing reliability.

Initial scope can be one disruption per trip, one modeled assistance task at a time, and no physical navigation. Declare whether requesting and waiting can occur concurrently, how a pending request is cancelled after clearance, and how duplicate delivery is recognized. An acknowledgement never relaxes eligibility or authorizes motion. Execution of a chosen action can be simulated, but action choice, action success and goal completion must be separate records.

### Baselines and ablations

| Candidate | Exact intended comparison |
| --- | --- |
| **Fixed wait then eligible reroute, otherwise request assistance** | Main simple baseline. Tune its wait threshold only on development episodes; use the same finite horizon, constraint policy, assistance task model and no-response handling as the candidate policy. Freeze the tie and failure rules before evaluation. |
| **Reroute whenever eligible** | Immediate reroute on blockage if an eligible alternative exists; otherwise request the same assistance type. Measures whether waiting predictions or assistance decisions add value. Do not assume an infinite number of new reroutes. |
| **Stop / request assistance immediately** | Stop modeled motion and request a specified task. Resume only after modeled resolution and recheck. Includes delivery failure, delayed arrival and no response. This is not Nav2's default recovery behavior. |
| **Always wait** | Reference to expose indefinite waiting and missed tasks: wait until observed clearance or horizon, then mark unresolved. It shares the external override/termination contract and must not be treated as a safe product policy. Optional rather than mandatory if it adds no new comparison. |
| **Constraint-blind or assistance-blind ablation** | Optional diagnostic to isolate H1/H2; graph-only and labeled ineligible for physical use. A simplified delay rule inspired by OSCAR is a heuristic, not an OSCAR reproduction; PAINT/Simons are not reproduced by adding a query threshold. |

For a first study, prioritize the first three baselines. Compare the proposed rule against the **best development-tuned** simple threshold, not an intentionally poor threshold. Use an oracle only as an explicitly labeled hindsight performance bound; policies must not receive future clearance or response outcomes.

### Scenario families

| Required family | Variation and failure to expose |
| --- | --- |
| Short-lived blockage, feasible alternate | Clearance before/after threshold; small/large detour; unnecessary rerouting and request cancellation. |
| Long-lived blockage, costly feasible alternate | Detour cost versus waiting/assistance delay; sensitivity when timing estimates are wrong. |
| Inaccessible alternate | Geometric shortcut violates a known hard limit; confirm eligibility before rerouting, and test an uncertain alternative separately. |
| No feasible alternate | Bridge/room-entry blockage, with eventual clearance, unresolved blockage and assistance that does/does not resolve the task. |
| Delayed/absent assistance | Delivery failure, late acknowledgement, acknowledgement without arrival, unavailable responder, failed intervention, repeated alert. Arrival is not assumed from acknowledgement. |
| Unknown/stale accessibility | Missing availability versus other unknown fields; report-only stale value versus a future policy's explicit review rule; contradictory/false observed clearance. |

Use both redundant and nonredundant topology and stratify outcomes by feasible alternative. Include undisrupted trips to detect avoidable assistance. Split development and held-out evaluation by OD/disruption configuration or topology family, not merely random seeds of the same examples. Freeze policy parameters and score definitions before inspecting held-out results; retain exceptional and unresolved episodes. If only a few maps exist, report held-out **scenario** evidence, not generalization to unseen facilities.

### Small primary metric set

1. **Task completion by horizon:** goals reached / all started episodes, with unresolved and failed outcomes retained. Separate completion after caregiver intervention from independent completion; a request or resumed motion is not completion.
2. **Modeled hard-constraint violations:** episodes and transitions selecting/executing an ineligible edge, with exposure denominators. Report any violation separately; never trade it away in an average utility.
3. **Resident waiting and time to resolution:** cumulative waiting per started episode, plus disruption-to-resolution times. Include unresolved time accrued to horizon; report censoring and tail behavior. Successful-only recovery means can reward policies that abandon difficult episodes.
4. **Intervention effort proxy:** task-specific caregiver travel/active minutes plus interruption/request counts, reported as components. These are simulated quantities unless measured; neither raw request count nor a synthetic weighted score is real caregiver burden.

Critical diagnostics: false observed clearance/incorrect resumption, unresolved assistance, delivery/acknowledgement/arrival/task latency, duplicated or unnecessary requests, missed/delayed tasks, added distance and unnecessary rerouting. Define “unnecessary” with a disclosed hindsight or task-relevance rule; do not equate every suboptimal outcome with a decision error. Rerouting opportunity rate describes the environment rather than policy performance. Preference agreement belongs to a later resident study, not the initial mandatory set.

Report paired differences and uncertainty across genuinely varied episodes, stratified by blockage/response/redundancy conditions. Counts and intervals cannot make deterministic repetitions independent. Sprint 1's 8/10, 9/10 and 10/10 are smoke acceptance criteria, not validated safety targets. For ten independent Bernoulli successes, the two-sided 95% Clopper–Pearson lower bound is `0.025 ** (1/10) ≈ 0.6915`; scripted smoke checks are usually even less representative of deployment. Do not base a superiority claim on 8/10 versus 9/10.

## F — Minimal next steps before coding V0.8

### Must resolve before implementation

1. Finish a focused methods/assumptions comparison with OSCAR, Simons, PAINT and accessible routing; verify the 2025 Simons publication metadata. State a conditional contribution and disconfirming result, or retain the work as an engineering evaluation without a novelty claim.
2. Agree one narrow question and scope: H1 as an invariant; H2 as a conditional comparison; no learned controller, physical navigation or H3 effectiveness claim by default. Decide whether uncertain accessibility is central or a separate failure stratum.
3. Specify the observable blockage/clearance contract, assistance task, delivery/acknowledgement/resolution outcomes, no-response behavior, responsibility assumptions, resident veto/consent semantics and finite horizon. Resolve simultaneous event ordering and whether requesting overlaps waiting. Do not invent clinical thresholds.
4. Conduct the proposed topology analysis in a separately scoped next step. Decide from opportunity/detour results whether rerouting is central or conditional. Seek facility/workflow examples when feasible; without them label all timing, task and population inputs as assumptions.
5. Freeze the small metric set, tuned simple baselines, development/held-out split and sensitivity ranges. Clarify time and effort units independently of existing generalized cost. Decide evaluator contracts for F6/F7/F9 before reusing the affected outputs, and resolve F5a before real-observation import; authorize any minimal code corrections separately.

These are research/design gates, not a requirement to finish a clinical study before a synthetic decision experiment. Recruitment, consent and access timelines must not be disguised as a guaranteed sprint deliverable.

### Should investigate during a narrowly authorized V0.8

- Implement only the agreed episode/decision experiment, reusing the static planner and existing provenance; keep scripted observations explicit and preserve current APIs/fixtures unless a specific change is justified.
- Compare the simple baselines and candidate rule across held-out scenario families, response absence and timing errors. Report where the simple rule ties or wins, and whether any benefit depends on unrealistic information.
- Where approved and feasible, use accessible formative interviews with residents and facility staff to test delay tolerance, assistance task ownership and communication. A small sample informs design; it is not deployment validation.

### Future work outside the present EC601 decision study

Physical sensing/clearance verification, localization, stopping distance, collision avoidance, wheelchair dynamics, accessible physical controls, actual emergency stops, real messaging/staff systems, facility-wide scheduling, multi-floor access and unsupervised resident deployment. H3's acceptance claims and measured caregiver workload reduction require direct studies. No ROS/Nav2/simulator integration is implied by this roadmap.

## G — Inspection, change and verification record

**Inspected:** Git status/log/tags; README, SPRINT1, AGENTS, FACULTY and packaging/requirements; all modules in `src/wheelchair_navigation/` and the root `demo.py` entry point; all test modules and CSV fixtures; three graph JSONs, scenario JSON, overlay, collection templates and the archived Clinic YAML/license. Reviewed architecture/provenance/import/pilot documentation and the V0.4 evidence conclusions, assumptions, stories and study protocols. Long evidence inventories were inspected for relevant records/definitions rather than treated as a fresh independent systematic review of every cited paper.

Relevant documentation inventory: `RELATED_WORK.md`, `V02_DESIGN_AUDIT.md`; V0.4 `ASSUMPTIONS`, `DETOUR_EVIDENCE`, `EXIT_CRITERIA`, `INTERVIEW_GUIDE`, `LITERATURE_CONCLUSION`, `LITERATURE_USER_EVIDENCE`, `LITERATURE_VS_MODEL`, `MINIMAL_INTERVIEW_PLAN`, `MODEL_EVIDENCE_GAP`, `ONLINE_USER_EVIDENCE`, `PRODUCT_HYPOTHESIS`, `REMAINING_EVIDENCE_GAPS`, `ROUTE_CHOICE_TEST`, `USER_STORIES`; V0.5 `DATA_PROVENANCE`, `EVIDENCE_TRACEABILITY`, `PARAMETER_PROVENANCE`; V0.6 `DATA_COLLECTION_PROTOCOL`, `PILOT_PLAN`, `SYNTHETIC_VS_REAL`; `data_dictionary.md`. Older V0.2 default-value concerns were checked against current explicit-state behavior, not reported as unfixed historical bugs.

**Task changes:** created this single authoritative audit/roadmap; minimally edited README to distinguish intended scope from static V0.7 capabilities and link here. Existing setup, commands, examples and UI documentation are preserved. Historical documents and all Python/test/data files remain unchanged by this task. No staging, commit, tag, push, installations, paper downloads, browser automation or agents were used.

**Verification executed on the working tree:**

- Activated the existing `.venv`; ran `MPLCONFIGDIR=/tmp/ec601-mpl pytest -q` **once**: **259 passed in 72.37 s**, exit 0. These tests include the pre-existing uncommitted UI/test changes; this is not a separate checkout/test of the frozen tag. The reproduced edge cases are not repaired by a passing existing suite.
- `git diff --check`: exit 0. Local Markdown link paths checked with the standard library: no missing targets. The new document has no trailing whitespace.
- Compared SHA-256 hashes against 73 existing files captured before audit edits: only README changed. The other 72, including source, tests, maps, overlays, SPRINT1 and historical documentation, match their audit-entry bytes. An independent README comparison shows **20 inserted / 13 removed lines** for this task, preserving the existing UI documentation changes.
- HEAD and `refs/tags/v0.7` still resolve to `12c6b8f72c08330f7dc61597850c64c6284b1a6a`; `git diff --cached --stat` is empty.
- Structural counts and R1–R5 were executed. The proposed blocked-edge experiment, recovery-policy comparison, user study and physical navigation checks were **not** run.

`git diff --stat` after the README alignment, **including pre-existing working-tree changes**:

```text
 README.md                                  |  91 ++---
 SPRINT1.md                                 | 206 +++++++++--
 src/wheelchair_navigation/streamlit_app.py | 573 ++++++++++++++++++++++-------
 tests/test_streamlit_app.py                | 397 +++++++++++++++++---
 4 files changed, 997 insertions(+), 270 deletions(-)
```

This tracked-file statistic is not the scope of this task: it includes prior edits and excludes this new untracked document. `git status --short`:

```text
 M README.md
 M SPRINT1.md
 M src/wheelchair_navigation/streamlit_app.py
 M tests/test_streamlit_app.py
?? AGENTS.md
?? FACULTY.md
?? docs/RECOVERY_RESEARCH_DIRECTION.md
```

Remaining limits: literature review coverage is explicitly bounded above; final conference metadata and several historical bibliography items remain unresolved. No local caregiver-response or resident-preference observations, representative topology sample, held-out recovery results or clinical safety evidence exist. Those gaps limit claims and guide next research; this audit does not fill them with assumed facts.
