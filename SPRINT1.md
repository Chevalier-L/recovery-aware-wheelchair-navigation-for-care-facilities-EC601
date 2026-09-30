# EC601 Sprint 1 — Recovery-Aware Wheelchair Navigation for Care Facilities

## Mission

For a wheelchair-using long-term-care resident who can choose a destination but cannot reliably propel or control the chair for a full trip, Recovery-Aware Wheelchair Navigation for Care Facilities is a bounded indoor mobility system that provides point-to-point travel with safe failure handling; unlike continuous caregiver pushing or escorting, it attempts limited recovery and predictable caregiver handoff while preserving user stop/override.

## Target user

The primary user is a wheelchair-using long-term-care resident who selects routine destinations and can use a simple interface but may need full-trip propulsion/control help. A caregiver/CNA is the secondary stakeholder. The initial domain is a known, single-floor map with predefined destinations, corridors, simple intersections, and temporary obstacles. Elevators, stairs, transfers, outdoors, unknown-map exploration, dense crowds, and unrestricted autonomy are excluded; shared control is a stretch goal/pivot.

## Top five user stories

These criteria are targets, not results.

### US1 — Select a Routine Destination

**As a wheelchair-using resident in a long-term-care facility, I want to select a predefined routine destination through a simple interface, so that I can initiate a trip without continuous caregiver operation.**

- [ ] The interface presents only destinations configured on the known single-floor map.
- [ ] In 10 scripted selections, it confirms the selected destination before motion in 10/10 trials.
- [ ] In 10 scripted invalid or out-of-domain selections, it rejects the request without issuing a motion command in 10/10 trials.

### US2 — Complete a Routine Point-to-Point Trip

**As a wheelchair-using resident in a long-term-care facility, I want the wheelchair to navigate to my selected destination, so that I can complete a routine indoor trip without continuous caregiver driving.**

- [ ] In a clear known-map simulation, the system reaches the configured goal tolerance in at least 9/10 trials.
- [ ] Across those trials, physical or simulated obstacle contacts are 0 and every run records completion or a specific failure state.
- [ ] A resident stop/override command stops commanded motion in 10/10 injected-command trials.

### US3 — Respond Safely to an Unexpected Obstacle

**As a wheelchair-using resident in a long-term-care facility, I want the wheelchair to detect and stop for an unexpected obstacle, so that a disrupted trip does not become a collision.**

- [ ] For 10 scripted obstacle appearances on the active path, the wheelchair stops before contact in 10/10 trials.
- [ ] Each event records detection, stop, and resulting navigation state with timestamps.
- [ ] The system does not resume motion until the obstacle clears, a valid recovery is selected, or the user/caregiver explicitly commands it.

### US4 — Recover from a Blocked Route

**As a wheelchair-using resident in a long-term-care facility, I want the wheelchair to try a bounded alternate route when my path remains blocked, so that a temporary obstacle does not automatically require a caregiver rescue.**

- [ ] After the safe stop, the system attempts no more than the configured recovery limit and exposes the attempt count.
- [ ] When the known map contains a clear alternate route, at least 8/10 scripted blocked-route trials reach the destination with 0 contacts.
- [ ] When no route is available or the limit is exhausted, the system remains stopped and enters caregiver-handoff state in 10/10 trials.

### US5 — Predictable Caregiver Handoff

**As a wheelchair-using resident in a long-term-care facility, I want failed autonomous recovery to produce a clear caregiver handoff, so that I am not left waiting without knowing what will happen next.**

- [ ] Every exhausted or unrecoverable test enters a stopped handoff state and issues one caregiver request in 10/10 trials.
- [ ] The request includes the chair's last known location, selected destination, failure reason, and recovery attempts in 10/10 trials.
- [ ] The interface preserves resident stop/override and supports an acknowledged caregiver takeover without autonomous motion resuming unexpectedly.

## Feasibility

| Demonstrated locally (2026-09-30) | Boundary |
| --- | --- |
| `pytest -q`: **71 tests passed** across graph/routing, constraints/costs, three scenarios, provenance, import/audit, CLIs, and visualization. | Software regression evidence only. |
| `evaluation_cli --stale-after-days 180` loaded `data/assisted_care_map.json` and reproduced the three synthetic scenarios in `data/evaluation_scenarios.json`. | Route decisions, not vehicle navigation. |
| `real_map_import` imported the synthetic 3-node/2-edge fixture; `dataset_audit` reported 60% known-data distance and explicit unknowns. | No real facility measured. |

**Pending / not yet tested:** destination UI, simulator/robot model, ROS/navigation stack, occupancy mapping/localization, motion control, obstacle detection, safe stop, live recovery, caregiver handoff, override, hardware, real data, direct interviews, and every acceptance target above.

## Tooling

| Area | Choice and why |
| --- | --- |
| Language | Python 3.11+: existing tested routing/data pipeline and fast tests. |
| Simulator / robotics | **Pending:** none installed; no ROS/Gazebo claim. |
| Navigation | **Pending:** must expose safe stop, bounded recovery, and failures. |
| Mapping/localization | JSON/CSV + NetworkX suits the demonstrated semantic graph; occupancy mapping/localization pending. |
| Testing/evaluation | pytest, `evaluation_cli`, `dataset_audit` give repeatable regression, route, uncertainty, and provenance checks; simulator logging pending. |
| Models/APIs | None installed; no ML/cloud dependency. |
| Compute | Local WSL Ubuntu CPU; onboard compute/hardware pending. |

## Sprint demo

At the end of two weeks we will show destination selection -> known-map simulated navigation -> scripted obstacle -> safe stop and one bounded replan -> destination or stopped caregiver handoff working end to end.

## Riskiest assumption and test

Ranked by fatality × uncertainty (1–5 each):

| Rank | Assumption | Score | Cheapest test / current result |
| ---: | --- | ---: | --- |
| 1 | Caregiver-assisted routine transport is frequent and consequential locally. | 25 | Five recent-example resident-first interviews, then caregivers; **Pending**, no direct/local data. |
| 2 | Residents accept bounded autonomy, stop/override, and handoff. | 25 | Low-fidelity state-flow test; **not tested**. |
| 3 | Simulator, stack, map, compute, and later hardware are accessible. | 25 | Launch one stack/map/robot and logged goal; **none verified**. |
| 4 | Autonomy reduces caregiver intervention versus push/escort. | 20 | Matched intervention count/duration trials; **no workflow measurements**. |
| 5 | One bounded replan reduces rescue without unsafe delay/motion. | 16 | Stop-only vs. one-replan trials; **not implemented**. |

**Riskiest:** Rank 1. **Cheapest test:** five consented recent-example interviews using `docs/V04_INTERVIEW_GUIDE.md`. **Current result:** Pending; Level 1 literature only, no team interviews. **We change direction if** intended residents/caregivers provide no recurring examples where push/escort limits desired trips, or an existing workflow already resolves them; then narrow or pivot before autonomy integration.

## Evaluation with baselines

Autonomous baselines are planned, not implemented. Paired trials hold map, endpoints, obstacle, tolerance, speed, and count constant; report counts/confidence intervals without claiming superiority early.

| Metrics | Definition | Explicit comparison |
| --- | --- | --- |
| Completion; collision; obstacle-response success | completed/started; contact trials/started; pre-contact stops/obstacle trials | Normal point-to-point navigation **without explicit recovery** vs. recovery-aware system; collision target is zero. |
| Recovery success; recovery time | goals reached without caregiver/blocked trials; detection-to-resume-or-handoff | **Stop-only** vs. one bounded replan. |
| Trips without caregiver intervention; interventions/trip; intervention duration | no-steering trips/started; takeover/request count; assistance time | Current caregiver push/escort workflow vs. normal and recovery-aware autonomy. Real workflow measurement is **Pending**. |

## Related work

- **An Autonomous Wheelchair with Health Monitoring System Based on Internet of Thing** — Hou et al., *Scientific Reports* (2024): predefined-area navigation, obstacle sensing, and health monitoring; failure recovery and caregiver workflow remain untested ([DOI](https://doi.org/10.1038/s41598-024-56357-y)).
- **Human-Robot Interactions in Autonomous Hospital Transports** — Zachariae et al., *Robotics and Autonomous Systems* (2024): ROS 2 task control, emergency detection, and an older-adult interface validated in three hospitals; wheelchair recovery and rescue burden remain untested ([DOI](https://doi.org/10.1016/j.robot.2024.104755)).
- **A Shared Autonomy-Based Wheelchair Navigation Stack Considering User Preference and Control** — Xu et al., *Computing in Civil Engineering 2024* (online 2025): preference-aware planning and adaptive user-control MPC; shared control extends, but does not test, caregiver escalation ([DOI](https://doi.org/10.1061/9780784486139.018)).
- **CoNav Chair: Design of a ROS-Based Smart Wheelchair for Shared Control Navigation in the Built Environment** — Xu et al., *ISARC* (2025): ROS wheelchair integrating shared control, SLAM, and obstacle avoidance in indoor tests; no bounded recovery or handoff ([DOI](https://doi.org/10.22260/ISARC2025/0046)).
- **Voice-Controlled Autonomous Navigation for Smart Wheelchairs Using ROS-Based SLAM** — Benayed and Masmoudi, *Scientific Reports* (2026): voice/LiDAR navigation and safety logic tested against dynamic obstacles in simulation and hardware; no long-term-care handoff evaluation ([DOI](https://doi.org/10.1038/s41598-025-34814-6)).
- **Autonomous Wheelchairs Deployment in Healthcare Facilities: Requirements and Challenges** — Guo and Shi, *Delaware Journal of Public Health* (2026): vision paper and SWee prototype specifying bounded domains, recovery, and caregiver-in-the-loop modes; clinical outcomes remain open ([DOI](https://doi.org/10.32481/djph.2026.03.05)).
- **An Optimized Real-Time Qualitative HOG-Based Visual Servoing System for Autonomous Wheelchair** — Abdul Hafez, *Scientific Reports* (2026): embedded visual servoing tested in physical target-reaching and corridor tasks; no dynamic-route recovery or handoff evaluation ([DOI](https://doi.org/10.1038/s41598-026-41566-4)).
- **Aging with Autonomy: Sensor-Based Smart Wheelchairs for Independent Living** — Khalil et al., *npj Digital Medicine* (2026): 57-study systematic review finds few mobility-impaired participants and limited long-term testing; acceptance and real-world validity remain open ([DOI](https://doi.org/10.1038/s41746-026-03092-5)).

Point-to-point autonomous wheelchair navigation is established; the question here is whether bounded recovery and predictable handoff limit caregiver intervention in a narrow long-term-care workflow.

## Harm analysis

- The resident, nearby people, and caregivers can be harmed physically or psychologically if the system is wrong.
- Missed obstacles, localization/control errors, unsafe replanning, delayed stopping, or failed handoff could cause collision, falls, entrapment, distress, or delayed help.
- Users or staff could over-rely on the prototype, operate outside its mapped domain, remove supervision, or treat its output as certified safety/accessibility guidance.
