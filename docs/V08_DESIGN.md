# EC601 V0.8 — Design Baseline

**Project:** Recovery-Aware Wheelchair Navigation for Care Facilities

**Status:** Design baseline; recovery functionality is not implemented. Step 2 requires separate approval.

## Research scope

**Research question:** How do simple recovery strategies trade off resident delay, caregiver assistance requests, and unresolved episodes under different indoor wheelchair blockage conditions?

V0.8 adds scripted blockage events, a lightweight discrete-time recovery simulation, three policies, shared synthetic episodes for paired comparisons, and reproducible evaluation with sensitivity analysis. It excludes machine learning, reinforcement learning, ROS/Nav2, and physical wheelchair control.

Use one simulation loop with separate policy functions. Preserve V0.7 routing APIs, hard constraints, mobility profiles, weights, thresholds, unknown-data handling, and static evaluation behavior. No elaborate FSM framework or new dependency is needed. Admissibility under the existing model does not establish physical safety.

This document governs the minimal V0.8 experiment. Older provisional settings and broader workflows in `SPRINT1.md` and `docs/RECOVERY_RESEARCH_DIRECTION.md` are context, not adopted V0.8 defaults.

## Episode inputs and assumptions

Each episode has one blockage, at a valid graph node immediately before entering the next edge of a saved admissible original route. There are no subsequent blockages. Distances are in metres and times in seconds.

| Symbol/input | Definition |
| --- | --- |
| `t = 0` | Blockage onset; the resident is stopped at the current node. Pre-blockage travel is outside the episode. |
| `dt = 1 s` | Recovery decision and event-check interval. |
| `D >= 0` | Natural blockage duration, sampled once per episode. |
| `R >= 0` | Delay from an assistance request to effective intervention completion, if successful. |
| `p_fail` | Intervention failure probability, between 0 and 1. Sample one latent success/failure outcome per episode. |
| `H` | Common episode deadline measured from blockage onset; identical across policies for that episode. |
| `v > 0` | Constant assumed wheelchair travel speed, in metres/second. |
| `L_original` | Remaining distance along the saved original route suffix, including the blocked edge. |
| `L_alternative` | Distance of the shortest admissible route avoiding the blocked edge, if one exists. |
| `T >= 0` | Fixed waiting threshold for Policy B and Policy C's fallback, measured from `t = 0`. |
| `delta_t_max >= 0` | Maximum accepted additional estimated travel time for Policy C. |

Require finite timing/speed/threshold inputs and `H >= L_original/v`; use `H > L_original/v` in experiments so unobstructed travel leaves recovery time. All timing distributions, speed, thresholds, failure probability, and deadline settings are synthetic assumptions unless supported by actual evidence. No clinical defaults are implied.

Evaluate `L_original` with `evaluate_route()` on the original graph and saved route suffix. Never replace this baseline with a newly optimized route. V0.7 generalized route cost is a preference score, not seconds. Travel time is distance divided by `v`.

## Policies

Every policy immediately records a resident-facing blockage status notification at `t = 0`. This is distinct from an actionable caregiver assistance request. Requests are simulated records; external messaging is outside scope.

| Policy | Decision while the blockage persists |
| --- | --- |
| **A — Immediate Assistance** | Send one actionable assistance request immediately at `t = 0`, after checking for clearance. |
| **B — Fixed-Delay Assistance** | Wait until the first decision tick at or after `T`. Request assistance only if still blocked. |
| **C — Reroute-First Recovery** | At `t = 0`, copy the graph, remove the blocked edge, and call existing `shortest_accessible_path(copy, current_node, destination, profile)`. Accept if `(L_alternative - L_original)/v <= delta_t_max`; otherwise follow B, with its timer still measured from `t = 0`. |

Planning consumes zero simulated time. The graph is undirected, so edge exclusion applies in both directions. Only the episode-local copy changes; do not rewrite accessibility attributes or source maps. Reuse the selected profile, including its unknown-data policy. Unknown wheelchair availability remains excluded; other unknown attributes retain existing penalty/rejection behavior. An indeterminate or unavailable alternative triggers B without treating unknown data as confirmed safe or as a confirmed barrier. Invalid episode inputs are errors, not unresolved navigation outcomes.

Policy C tests the shortest admissible distance alternative, so a longer generalized-cost candidate cannot incorrectly rule out a route within the time limit. A negative additional travel time is allowed. Once accepted, the reroute is followed to the destination without switching back after later clearance. A rejected/unavailable alternative falls back once; there is no repeated search. Each policy sends at most one assistance request per episode, with no retries in this scope.

## Event timing and progression

Recovery checks occur at `t = k*dt`, starting at zero. Observe a nonaligned recovery event at `q(x) = dt * ceil(x/dt)`: natural clearance at `q(D)`, and successful intervention at `q(t_request + R)`. Policy B's threshold is eligible at `q(T)`. Thus rounding is applied to absolute recovery-event times, consistently across policies. Retain sampled and observed times in the record. Unobserved natural clearance does not permit motion before its check.

Travel remains continuous at constant `v`: if motion starts at `s` on a route of length `L`, arrival is `s + L/v`, without rounding to a tick. Record that exact scheduled arrival and terminate if it is at or before `H`, even between checks. This does not reveal future blockage events to the policy. For noninteger `H`, stop at the exact deadline; do not add an off-grid recovery decision/check. Recovery events rounded beyond `H` cannot resolve the episode before its deadline.

At each recovery tick:

1. Record any destination arrival already due; arrival at exactly `H` is completed.
2. Process natural clearance before successful intervention and before any new request decision. If clearance and intervention coincide, attribute clearance to the natural event.
3. If still blocked and `t < H`, apply the policy. A successful zero-delay intervention from a newly sent request can resolve the blockage at that same tick, after the request is counted.
4. Resume the original route after observed clearance, or follow an accepted alternative. If the deadline is reached without destination arrival, terminate as unresolved. Send no new request at `H`.

The notification and conceptual `BLOCKED` state occur even when `D = 0`; the clearance check then prevents a redundant assistance request or reroute. A previously sent request remains counted after natural clearance. Intervention failure produces no clearance, leaves the resident waiting, and does not prevent subsequent natural clearance. A request, successful clearance, or departure alone is not completion.

| Current state | Trigger/action | Next state |
| --- | --- | --- |
| `NAVIGATING` | Scripted blockage at the current node; stop and notify resident. | `BLOCKED` |
| `BLOCKED` | Clearance already observed. | `NAVIGATING` on original suffix |
| `BLOCKED` | A requests help, or B/fallback threshold is already due. | `HELP_REQUESTED` |
| `BLOCKED` | B begins waiting, or C rejects/cannot establish an admissible alternative. | `WAITING` |
| `BLOCKED` | C accepts its alternative. | `REROUTING` |
| `REROUTING` | Zero-time planning/route selection finishes; begin alternative travel. | `NAVIGATING` |
| `WAITING` | Natural clearance observed. | `NAVIGATING` on original suffix |
| `WAITING` | Threshold reached while still blocked, before `H`; send request. | `HELP_REQUESTED` |
| `HELP_REQUESTED` | Natural clearance or successful effective intervention observed. | `NAVIGATING` on original suffix |
| `HELP_REQUESTED` | Intervention fails; no natural clearance yet. | `HELP_REQUESTED` (continue waiting, no duplicate request) |
| Any nonterminal state | Destination reached at or before `H`. | `COMPLETED` |
| Any nonterminal state | `H` reached without destination arrival, including travel still in progress. | `UNRESOLVED` |
| `COMPLETED` / `UNRESOLVED` | Terminal; preserve outcome and accumulated records. | No further transitions |

These states describe the experiment, not physical motion control or verified obstacle sensing.

## Outcomes and metrics

Record episode ID, policy, map/profile and saved route, blocked edge/current node/destination, parameters, sampled realization, timestamped states/notifications/requests/clearance, selected route and distances, arrival if reached, and terminal status. Keep future event values in the simulator/evaluation record; policy functions receive only current observations, elapsed time, route information, and configured thresholds.

Let `t_arrival` be destination arrival measured from blockage onset. Report three separate metrics, never a combined weighted score:

| Metric | Definition |
| --- | --- |
| **Resident Delay (s)** | `max(0, min(t_arrival, H) - L_original/v)`. If unresolved, substitute `H` for arrival time and explicitly label the result **deadline-censored**, alongside unresolved status. |
| **Assistance Requests** | Number of actionable caregiver requests sent per episode; excludes resident status notifications. |
| **Unresolved Episode Rate** | Unresolved episodes / all started valid episodes, reported as a proportion or percentage. Destination arrival must be at or before `H`. |

Clamping delay to zero intentionally hides travel-time savings; retain raw route/arrival values for interpretation. Censored delay is not an estimate of eventual completion delay. Include unresolved episodes in aggregate delay summaries and report their count/rate separately.

## Paired experiment and sensitivity plan

Generate a fixed episode list once for each experimental condition. Each A/B/C run receives identical topology, original route, blockage, `D`, `R`, and latent intervention outcome, even if a policy never requests assistance. Do not draw policy-specific events or let policies inspect future clearance/response outcomes. Log the seed, realized episode list, distribution definitions, parameters, and map/profile identifiers so comparisons can be reproduced.

Primary sensitivity axes are the natural blockage duration distribution and the caregiver intervention completion delay distribution. Use a small, declared two-axis grid of synthetic distribution settings; keep `p_fail` and `H` fixed in the main experiment, and hold `T`, `delta_t_max`, and `v` constant across paired policies. Add only limited separate failure-probability and deadline checks. Choose and record distributions, ranges, seed, and episode count before running comparisons; these numerical settings remain to be specified for Step 3.

Include short and long blockages, fast and slow interventions, and scenarios with acceptable, over-limit, and unavailable alternatives. Preserve existing topology; select suitable existing cases rather than changing maps to favor C. Report results by alternative availability and parameter condition. Do not tune against desired rankings or claim Policy C is universally superior. Results support conclusions only under the disclosed synthetic assumptions.

### Deterministic illustration

The following are hand-calculated design examples, not executed results. All numbers are synthetic. Use `L_original = 10 m`, `L_alternative = 14 m` on an admissible edge-avoiding route, `v = 1 m/s`, `T = 3 s`, `delta_t_max = 5 s`, `R = 5 s`, `p_fail = 0`, and `H = 25 s`.

| Episode | Policy | Arrival (s) | Resident delay (s) | Requests | Unresolved |
| --- | --- | --- | --- | --- | --- |
| Short blockage: `D = 2 s` | A | 12 | 2 | 1 | No |
| Same short episode | B | 12 | 2 | 0 | No |
| Same short episode | C | 14 | 4 | 0 | No |
| Long blockage: `D = 20 s` | A | 15 | 5 | 1 | No |
| Same long episode | B | 18 | 8 | 1 | No |
| Same long episode | C | 14 | 4 | 0 | No |

C accepts the 4-second detour. In the short episode B has less delay than C with the same request count; in the long episode C avoids assistance and arrives earlier. As a separate failure/deadline check, set `p_fail = 1` for the long episode: A/B resume at 20 s but would arrive at 30 s, so both are unresolved with censored delay `25 - 10 = 15 s` and one request each. C still arrives at 14 s.

### Minimum comparison output

Produce episode-level rows for paired checks and an aggregate table with one row per policy per condition:

| Condition | Policy | Episodes | Mean resident delay (s; includes censored values) | Mean requests/episode | Unresolved count | Unresolved rate (%) |
| --- | --- | --- | --- | --- | --- | --- |
| Distribution settings and scenario stratum | A / B / C (separate rows) | N | Calculated | Calculated | Calculated | Calculated |

Sensitivity plots show each metric separately against the two distribution axes, with fixed settings stated. Retain episode IDs for paired policy differences; repeated runs of the same deterministic episode do not create independent evidence.

## Implementation stages and verification

### Step 2 — Recovery Core and A/B Baselines

- Add a minimal recovery simulation module with separate A/B policy functions.
- Simulate natural clearance, effective intervention, failure, and deadline events using the timing convention above.
- Calculate the three metrics and produce a first paired A/B comparison.
- Add focused regression tests: immediate status versus request, `D = T` clearance priority, `D = 0`, `T = 0`, `R = 0`, fractional timing, failure followed by natural clearance, request persistence, arrival exactly at `H`, clearance without timely arrival, and censored delay.

### Step 3 — Policy C and Experiments

- Reuse V0.7 `shortest_accessible_path()` on an episode-local graph copy with the blocked edge removed.
- Implement C's acceptance test and B fallback; retain saved original-route distances.
- Test current-node replanning, both edge directions, original-map preservation, profile and unknown-data semantics, alternative absence/indeterminacy, exact acceptance-limit equality, and common hidden event realizations.
- Extend evaluation with recovery comparisons while preserving existing static evaluation behavior.
- Compare A/B/C on identical realizations, run the focused two-axis sensitivity analysis and limited extra checks, and generate results tables and plots.

No recovery code, tests, dependencies, or results are added by this design document. Numerical experiment settings are a Step 3 configuration decision, not a blocker for implementing the deterministic Step 2 core. Stop after this document and obtain approval before Step 2; preserve all existing uncommitted work and the frozen V0.7 tag.
