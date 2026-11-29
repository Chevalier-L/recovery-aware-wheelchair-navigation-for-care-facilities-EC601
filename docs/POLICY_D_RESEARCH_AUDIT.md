# Policy D — Independent Technical and Research Audit Package

**EC601; Stage 2C; 29 October 2026.** This document is self-contained for an
independent reviewer, including GPT-6 Astra. Its purpose is critical evaluation,
not confirmation. A reviewer may reasonably prefer a simpler baseline.

## 1. Executive technical summary

The project studies recovery after one scripted corridor blockage in a synthetic
indoor wheelchair-navigation model. Policies can wait, request assistance once,
or irreversibly take an admissible detour. It is not a wheelchair controller,
obstacle detector, caregiver dispatch system, or clinical study.

**Policy D is a deterministic model-based two-timer scheduler.** At blockage
onset, it enumerates assistance and reroute times under fixed synthetic priors.
During execution, clearance cancels unexecuted actions; a narrow fallback handles
invalid probabilities or impossible still-blocked observations. It does not fit
data, train a neural network, run a DP solver, reoptimize a posterior each tick,
or generally detect distribution shift. With fixed route facts its initial
schedule is fixed across episodes.

The critical comparison is D versus D-lite, which empirically selects from the
same timer action class on development episodes. On Primary held-out data,
overall D minus D-lite was delay **−0.420 s [−1.640,0.907]**, requests
**−0.160 [−0.207,−0.113]**, unresolved rate **0 [0,0]**, and synthetic objective
**−5.220 [−7.360,−3.027]**. Brackets are descriptive 95% paired percentile
bootstrap intervals. Delay improvement is uncertain; the objective rewards
request savings. Against C-tuned, D is slower but uses fewer requests.

Long-heavy mismatch reverses the observed overall J difference to +1.547,
interval [−0.133,3.227]. Sensitivity gives lower observed J in seven of nine
cells, but eight J intervals span zero. No-alternative schedules/outcomes match
D-lite exactly. No D fallback activates in any of 1,125 evaluation episodes;
under these priors and horizon that absence is expected, not evidence of
successful adaptation.

**Recommendation: conditional GO to retain D as an optional, interpretable
research comparator.** Its necessity as a default controller, algorithmic novelty,
real-world benefit, and robustness are unproven. Preserve simpler baselines;
revise any narrative of universal superiority or general online adaptation.

## 2. Problem, scope, and historical motivation

A resident is stopped at a valid graph node before the first edge of a saved
remaining route. The edge is blocked. WAIT may avoid caregiver requests if the
obstacle clears naturally. REQUEST may shorten a long wait but burdens the
caregiver. REROUTE may avoid both at the cost of extra travel and hard
accessibility constraints. Destination completion before a common deadline is
the endpoint; requesting help or clearing the obstacle is not completion.

V0.7 supplies route evaluation, distance-based accessible planning, mobility
profiles, unknown-data semantics, and map loading. V0.8 supplies the scripted
single-blockage simulator and A/B/C paired experiments. The executed pilot
([V08_RESULTS.md](V08_RESULTS.md)) showed conditional tradeoffs: short blockages
can favor waiting over C's fixed detour; fast help can favor A; a short detour
can avoid long waits and requests. These observations motivate testing how to
choose timing, not a claim that a more elaborate policy is necessary.

Pre-blockage travel is outside the episode. There is one blockage, one latent
intervention outcome, at most one request, constant speed, zero-time planning,
no secondary obstacle, no shared caregiver queue, and no mid-route decisions.
All probabilities, speed, preferences, and accessibility overlays are prototype
assumptions. No resident or caregiver measurements calibrate the model.

## 3. Baselines and evaluated variants

| Variant | Decision rule while blocked |
| --- | --- |
| A | Request once at t=0 after checking natural clearance. |
| B | Request on the first one-second tick at/after T, if still blocked and t<H. Primary reference T=30. |
| Historical C | At t=0 exclude the blocked edge on a copy, find the shortest admissible distance route using the same profile, accept if extra travel ≤ threshold; otherwise B with its original onset-relative timer. Reference threshold=60 s. |
| C-feasible | Reference C settings plus common cap and arrival-by-H reroute constraint; if a would-be accepted route is too late, delegate to B and record the evaluation constraint. |
| B-tuned | B with development-selected T. |
| C-tuned | Development-selected T and acceptance threshold, with common cap and deadline feasibility. |
| D-lite | Development-selected fixed assistance/reroute timers, executed in D's shared timer loop, with no probability-model calls. |
| D | Fixed-prior expected-objective timer optimization plus the documented impossible-observation fallback. |

Historical C does **not** check arrival-by-H before commitment. It can choose a
route and later be censored as unresolved. C-feasible is a separately labeled
evaluation wrapper; it does not silently revise historical C. Comparable
rerouting variants use `min(policy_threshold, common_cap)` where a separate
policy threshold exists. The common cap is 60 s of extra **travel**, not total
recovery time or a validated safety limit. A/B do not reroute.

All policies notify the resident at t=0, separately from an actionable assistance
request. A/B/C's one-second decision behavior is preserved. D/D-lite use
10-second action opportunities, with one-second event observation. Neither
historical C nor a route's model admissibility certifies physical safety.

## 4. Information model and prediction assumptions

Observable route facts are the saved original remaining travel time To, a
candidate alternative time Ta and explicit admissible/unavailable/indeterminate
status, the deadline H, and configured profile/constraints. During recovery,
elapsed time, persistence, and a pending request's issue time/age are observable.
The policy also has fixed priors and preference weights.

Hidden information comprises actual natural duration, actual response delay,
latent intervention success/failure, future clearance times, and generating
mixture-component labels. The simulator/CSV retains realizations for offline
evaluation. That does not make them policy observations. In particular, D's
trace omits latent intervention-failure feedback; a sent request stays pending
even if the simulator privately knows it failed.

The initial optimizer receives only `(To,Ta,status,H)` and predefined options.
The fallback checker additionally receives elapsed time and the previously sent
request time. Neither receives the episode object, seed, identifier, condition
label, raw realization, graph, or event log. Dataset truth models and policy
options are separate objects. Truth shifts never update frozen D options.
This is call-path isolation, not a security boundary: a careless external caller
could still construct priors using hidden labels or feed private records to a
future policy. Dataset roles/fingerprints and source review are necessary controls.

Use the full synthetic mixtures, not a hidden generating component:

```text
Natural duration Dnat ~ (1/3)U(5,15) + (1/3)U(30,90) + (1/3)U(90,270)
Response duration R  ~ (1/3)U(7.5,22.5) + (1/3)U(30,90) + (1/3)U(90,270)
Intervention success probability p = 0.9
```

A mixture chooses one component, then samples within it; it is not the average
of three uniform draws. Dnat, R, and success are independent, across these
variables and across episodes. The same latent R/success is reused across
strategies, with R measured relative to each strategy's actual request time.

For a continuous U(a,b), one-second ceiling discretization gives

`P(ceil(U)=k) = max(0, min(b,k) − max(a,k−1)) / (b−a)`.

PMFs are tuples indexed by nonnegative integer tick; mixture masses add with
the declared weights. Define `X=ceil(Dnat)`, and `Y=ceil(R)` on success, infinity
on failure. Failure therefore retains mass at infinity rather than renormalizing
successful responses. `S_X(k)=P(X>k)` and `S_R(k)=P(ceil(R)>k)` exclude events
already processed at k. PMFs must be finite, nonnegative, and sum to one within
1e-12. They are not repaired by silently normalizing invalid input.

Given an already-issued request at q, the probability of still being blocked
at t is `S_X(t)[1−p+p S_R(t−q)]`; before a request it is `S_X(t)`. If Z(t)>0,
the explanatory conditional clearance formula is

`P(C≤u | C>t) = 1 − Z(u)/Z(t)`, for future u while still in recovery.

The implementation uses survival mass to evaluate plans and detect impossible
observations. It does **not** explicitly calculate that conditional formula
online, learn mixture weights, or refit its model from persistence.

## 5. Two-timer objective and exact expectation

Choose `h=t_help` and `r=t_reroute` from `{0,10,...,230,infinity}` for H=240.
Infinity means never. A request consumes its opportunity: equal finite timers
are invalid; finite h before r is separated by at least 10 s. A request after
rerouting is irrelevant and canonicalized to infinity.

For a canonical schedule, effective clearance is `C=min(X,h+Y)` if help is
scheduled, otherwise C=X. Although potential h+Y is written when X≤h, the
minimum correctly models natural clearance preventing that request.

```text
arrival = C + To       if r is absent or C <= r
arrival = r + Ta       otherwise
request_count = 1[X > h] if h is finite, otherwise 0
delay = max(0, min(arrival,H) - To)
unresolved = 1[arrival > H]
J = E[delay] + lambda E[request_count] + mu P(unresolved)
lambda = 30; mu = 240 (synthetic seconds-equivalent preferences)
```

All elapsed waiting is included in absolute arrival. No waiting cost is added
again. A request is counted once, including after later clearance or rerouting.
It is not subtracted if intervention fails. An already-incurred request would
be a sunk cost in any future replanner; the current implementation avoids that
issue by evaluating the complete onset-relative plan once.

Travel remains continuous, even though clearance is observed on integer ticks.
Arrival exactly at H completes; later or infinite arrival is censored at H.
Censoring is a definition of the reported restricted delay, not an estimate of
eventual completion time. Every unresolved outcome also incurs the fixed μ term.
Consequently very different post-deadline severities can be indistinguishable.

The evaluator uses

```text
Z(k) = S_X(k)                                  before h, or without help
Z(k) = S_X(k) * (1-p+p*S_R(k-h))               at/after h
P(C=k) = Z(k-1)-Z(k), with Z(-1)=1
```

Sum these clearance masses through r and assign remaining Z(r) to rerouting.
Without rerouting, sum through floor(H); the remaining tail is unresolved and
deadline-censored. No post-H tail mass is discarded and renormalized. Expected
requests are `S_X(h)`, not the probability that help eventually succeeds.
The objective uses ordinary floating point arithmetic with `math.fsum`, not
symbolic rational arithmetic; tiny negative mass differences from subtraction
are clipped to zero after validating the supplied model.

The actual optimization can be summarized as:

```text
validate route facts, costs, interval, probability model
if invalid model or impossible initial still-blocked observation:
    return explicit fallback, without invented expected metrics
enumerate never/never, help-only, eligible reroute-only, and h<r pairs
for each schedule:
    sum clearance masses and residual reroute/censored-tail mass
    compute expected delay, request count, unresolved rate, J
retain candidates within tolerance of the minimum at each tie tier
return the deterministically ordered best schedule and its expected metrics
```

Finite reroutes require explicit model admissibility, `Ta−To≤cap`, and
`r+Ta≤H`. Negative extra travel is allowed, with delay clamped at zero. At the
default epochs there are 325 canonical schedules before route/deadline pruning.
With m decision epochs, integer horizon n, and finite PMF support K, candidate
work is O(m²n); the implemented suffix-sum preprocessing is O(nK), with O(m²+n+K)
storage. Here m=24, n≈241, K=271. No Monte Carlo planning or network training is
needed for these finite sums. Repeated identical planning could be cached, but
was not changed for these experiments.

Ties use configurable absolute tolerance 1e-10. At each tier retain candidates
within tolerance of that tier's minimum among survivors: J, unresolved
probability, expected requests, expected delay, then expected committed actions
`E[requests]+P(reroute)`. Finally prefer fewer finite timers, then lexicographic
`(h,r)` with infinity last. Minimum bands avoid pairwise tolerance drift.
"Unnecessary actions" is this operational action-count proxy, not hindsight
knowledge of whether a particular caregiver request was clinically warranted.

## 6. Execution semantics and fallback

The simulator first evaluates the saved original suffix on the unmodified
graph. It never substitutes a newly optimized baseline. To/Ta are distance/v;
V0.7 generalized preference cost is not seconds. Planning copies the graph,
removes the blocked first edge in both directions on the undirected graph, and
reuses `shortest_accessible_path()` and the same mobility profile. Explicit
unknown wheelchair availability cannot become confirmed admissibility. Other
unknown attributes retain the profile's existing allow-with-penalty/reject rules.

At every one-second recovery tick:

1. Natural clearance at ceil(Dnat) wins all ties and resumes the original suffix.
2. For D/D-lite, successful intervention from an already-pending request wins
   over a scheduled reroute and resumes the original suffix.
3. At a valid action epoch strictly before H, D checks fallback; absent fallback,
   execute the initial timer due now. D-lite executes its fixed timer without
   probability checks. A/B/C retain their original decision path.
4. Count a new request once; process zero-delay success at that same tick.
5. On clearance or reroute commitment, stop recovery decisions and compute exact
   travel arrival. A sent request remains counted; there is no automatic cancellation.

Natural clearance at h prevents a request; clearance at r prevents rerouting.
Natural clearance after committed rerouting does not switch the route back.
Failure produces no clearance; D receives no latent failure report. No new action
is taken at H, and no off-grid recovery check is added for fractional H.

For invalid probabilities or zero-probability persistence, fallback is: reroute
if admissible, within the same cap, and able to arrive by H; otherwise request
if none is pending and an immediate successful response could still arrive
(`t+To≤H`, t<H); otherwise wait. Every fallback logs time, reason, and action.
It does not fabricate conditional probabilities or relax hard constraints.

**This fallback cannot generally detect model misspecification.** With frozen
H=240, valid decisions end at 230; the natural prior has positive survival until
270, and the response model retains failure mass 0.1. Thus every still-blocked
decision state in these batches has positive model probability. The observed
zero fallback count is structurally expected. More frequent long blockages or
failures can change optimality without ever triggering fallback.

D-lite disables a reroute timer if the alternative is unavailable, indeterminate,
over cap, or unable to arrive by H; the assistance timer remains. A reroute-only
plan with no usable reroute waits for natural clearance. It does not receive an
extra untrained B fallback. These route reductions preserve the effective timer
class available to D. D-only probabilistic fallback is a documented distinction.

## 7. Why timers rather than full DP, online adaptation, or ML?

A fixed heuristic prescribes timing manually. D-lite selects timing empirically
on development data. D selects timing by a supplied probability model. DP is a
method for solving a state-contingent sequential optimization problem; the
current code does not implement it. Online adaptive control would revise choices
using new informative measurements; the current schedule execution is not that.
No predictive ML model or RL policy is trained.

The two-timer reduction is justified under **all** of these restrictions:
deterministic policies, known static route/travel facts, fixed priors/preferences,
fixed decision opportunities, only continued blockage observed on the unresolved
branch, clearance terminating recovery, at most one help request, no retries or
cancellation, and at most one irreversible reroute terminating recovery. Before
termination there is a single possible unresolved observation history. Its first
request time is h, and its eventual reroute time is r, each possibly infinity.
Continued persistence is informative, but that single branch and its conditional
probabilities can be anticipated at onset. A deterministic finite-horizon DP
with identical actions, information, constraints, and objective can therefore
have its behavior represented by the same timers. This is a restricted behavioral
reduction, not universal DP equivalence or a claim of novelty.

An observed caregiver ETA/failure report, new route data, secondary blockage,
changing travel speed, multiple requests, mid-route switching, or a different
information-dependent objective creates branches not captured by one timer pair.
Randomized/risk-constrained policies require separate analysis. A DP could then
be useful. Without such information or measured training data, ML/RL adds
estimation and validation burdens without an established benefit over these
small exact calculations. More development data could make D-lite select D's
schedule when the priors are correct; a genuine new action mechanism is not
being isolated here.

## 8. Source architecture and current evidence

Line references below were checked against the frozen/current working files;
function names are the durable reference if later formatting changes.

| Component | Actual calls and responsibilities |
| --- | --- |
| [routing.py](../src/wheelchair_navigation/routing.py) | `evaluate_route` line 387 evaluates the saved suffix; `shortest_accessible_path` 622 uses accessibility filtering at 549 and unknown/unavailable diagnostics at 577. Reused V0.7 planner. |
| [policy_d.py](../src/wheelchair_navigation/policy_d.py) | `discretized_uniform` 15, `mixture` 23, `survival` 34; `_evaluate` 113 and `evaluate_schedule` 140 calculate finite expectations; `model_mismatch_fallback` 176; `optimize_schedule` 206. New standalone D mathematics. |
| [recovery.py](../src/wheelchair_navigation/recovery.py) | `immediate_assistance` 80, `fixed_delay_assistance` 85, `reroute_first_recovery` 90; `_fixed_schedule` 120 validates D-lite; `simulate_episode` 142 shares one event loop and outcome calculation; `compare_policies` 338 preserves paired A/B defaults. V0.8 core extended for D/D-lite. |
| [recovery_experiment.py](../src/wheelchair_navigation/recovery_experiment.py) | `verify_scenarios` 50; `sample_dataset` 279 samples truth once; `tuning_grids` 304; `simulate_variant` 331 wraps constrained C/tuned variants; `select_and_freeze` 390 is development-only; `evaluate_frozen` 439 never tunes; `write_evaluation` 496 writes new schemas. Original pilot/CLI remain distinct. |
| [test_policy_d.py](../tests/test_policy_d.py) | PMFs, mixtures, event ties, invalid priors, route/deadline restrictions, independent enumerable expectations and optimum schedules. |
| [test_recovery.py](../tests/test_recovery.py) | A/B/C regression cases plus D integration, hidden-input spies, constraints, and outcome-weighted fixed-schedule mathematical agreement. |
| [test_recovery_experiment.py](../tests/test_recovery_experiment.py) | Paired draws, full grid enumeration, development-only selection, fixed artifact replay, D-lite no-model assertions, C feasibility distinction, and output reproducibility. |

```mermaid
flowchart LR
  G[Graph, profile, saved suffix] --> R[Existing accessible planner]
  R --> F[Observable To, Ta, route status, H]
  P[Fixed priors and preferences] --> O[optimize_schedule]
  F --> O
  O --> T[Two timers]
  X[Private sampled Dnat, R, success] --> S[Shared event simulator]
  T --> S
  S --> E[Saved paired outcomes and events]
  E --> A[Saved-data bootstrap and audit]
```

The private-sample arrow does not enter the optimizer. D-lite bypasses O using
its frozen development-selected timers. Constrained C delegates to existing
C/B execution rather than implementing another recovery simulator.

Stage 2C inspected the relevant tests but did not rerun recovery tests that
construct new episodes. Earlier work reported 197 focused tests passing.
Fresh verification instead reconstructed every dataset fingerprint, checked
all 9,000 episode outcomes against metrics/event counts, and independently
recomputed timer semantics for 2,250 saved D/D-lite rows. This is substantial
consistency evidence for recorded outcomes, not a proof for all inputs.

## 9. Experiments, freezing, and fairness

All route cases use the balanced profile, v=0.5 m/s, H=240 s. Geometry/topology
were reused rather than altered to favor D. The clinic overlay is synthetic.

| Observable route case | Map / endpoints | Original length | Alternative length | Extra travel |
| --- | --- | ---: | ---: | ---: |
| Acceptable | Assisted-care: main_junction → nurse_station | 3 m | 19 m | 32 s |
| Over limit | Clinic overlay: L1_v399 → L1_v401 | 4.187059 m | 81.722901 m | 155.071682 s |
| No alternative | Assisted-care: main_junction → accessible_bathroom | 3 m | None admissible | — |

Exact distances, routes, profile signatures, hashes, and configuration are saved.
The predeclared H=240 s exceeds the maximum original baseline of 8.374119 s;
it was held common rather than selected per policy. This deliberately short
remaining-route setup also limits transfer to longer journeys.
Only one route represents each stratum, so map/route differences confound broad
comparisons between strata; the study cannot generalize across facilities.

| Dataset | Seeds | Paired episodes | Evaluations |
| --- | --- | ---: | ---: |
| Development | 6010810 | 20 × 3 = 60 | 31,500 candidates |
| Primary | 6010820 | 50 × 3 = 150 | 1,200 outcomes |
| M1–M4 | 6010830–6010833 | 4 × 25 × 3 = 300 | 2,400 outcomes |
| S1–S9 | 6011000–6011008 | 9 × 25 × 3 = 675 | 5,400 outcomes |

Within each dataset all eight strategies reuse each realization. Seeds separate
development, Primary, and every independently sampled condition. Condition
labels and component membership do not select policy settings. Calibration
conditions on observable route identity for B-tuned, C-tuned, and D-lite alike.
They share the declared objective. B's full grid has 25 T values 0,10,...,240;
T=H means never request before termination. C crosses that with seven detour
thresholds 0,10,...,60. D-lite has 325 canonical timer pairs. Different capacities
mean different grid sizes: equal development data is not an equal search budget.

The immutable canonical JSON returned by `select_and_freeze()` was saved before
held-out evaluation. Its SHA-256 is:

```text
43c4f1f59bf6bbbaa6204153b42babd1e848e111bcd74762ecbb1ad39794cd36
```

It contains full grids, selections, development metrics, seed/fingerprint,
complete D PMFs and p, λ/μ/cap/interval, source hashes, and route/profile/graph
signatures. Source and input-map hashes match the saved evidence. Dataset-role
and seed guards prevent ordinary accidental reuse; they cannot prevent deliberate
relabeling. Episode identifiers are dataset-scoped: joins must include seed or
fingerprint. The older 1,350-episode V0.8 pilot was development evidence and is
not an untouched test set.

The primary test distribution matches D's supplied complete priors. This is a
legitimate matched-model benchmark but an important informational advantage over
empirically calibrated rules. Neither prior accuracy nor information equality
with a real facility is established. The comparison primarily tests selection
method and finite-data calibration, not greater action-space expressiveness.

## 10. Batch 1 calibration and Primary results

The selected settings and development J values were:

| Case | B-tuned | C-tuned | D-lite | Development J: B / C / D-lite |
| --- | --- | --- | --- | --- |
| Acceptable | T=20 | T=0, threshold=40 | h=∞, r=10 | 76.55 / 32 / 30.05 |
| Over limit | T=0 | T=0, threshold=0 | h=0, r=∞ | 96.8813 / 96.8813 / 96.8813 |
| No alternative | T=20 | T=20, threshold=0 | h=20, r=∞ | 35.65 / 35.65 / 35.65 |

D chose (∞,0), (20,∞), and (20,∞), respectively, on all evaluation datasets.
Development outcomes are reused for parameter selection, not independent evidence.
Large exact ties mostly arise from irrelevant reroute settings. Close alternatives
within one J unit in acceptable-route D-lite and over-limit B expose calibration
instability with only 20 observations per case.

Primary overall means (equal case weights) are:

| Policy | Censored delay | Requests | Unresolved /150 | J |
| --- | ---: | ---: | ---: | ---: |
| A | 35.947 | 1.000 | 0 | 65.947 |
| B | 46.493 | 0.633 | 1 | 67.093 |
| Historical C | 39.073 | 0.400 | 0 | 51.073 |
| C-feasible | 39.073 | 0.400 | 0 | 51.073 |
| B-tuned | 41.453 | 0.793 | 1 | 66.853 |
| C-tuned | 35.407 | 0.560 | 0 | 52.207 |
| D-lite | 37.620 | 0.560 | 0 | 54.420 |
| D | 37.200 | 0.400 | 0 | 49.200 |

Primary paired differences with descriptive 95% bootstrap intervals:

| Comparator | Δ Delay | Δ Requests | Δ Unresolved rate | Δ J |
| --- | --- | --- | --- | --- |
| D-lite | −0.420 [−1.640,0.907] | −0.160 [−0.207,−0.113] | 0 [0,0] | −5.220 [−7.360,−3.027] |
| B-tuned | −4.253 [−8.713,0.054] | −0.393 [−0.453,−0.327] | −0.00667 [−0.020,0] | −17.653 [−25.829,−11.091] |
| C-tuned | +1.793 [1.033,2.640] | −0.160 [−0.207,−0.113] | 0 [0,0] | −3.007 [−4.908,−1.040] |
| C-feasible | −1.873 [−2.500,−1.320] | 0 [0,0] | 0 [0,0] | −1.873 [−2.500,−1.320] |

Against D-lite, D's delay wins/losses/ties were 45/20/85 and unresolved discordance
0/0. By case, delay differences were −6.64 acceptable, +5.38 over limit, and zero
without an alternative. Corresponding request differences were 0, −0.48, 0.
D and D-lite's 50 no-alternative traces and outcomes matched exactly. C-tuned
matches D's acceptable reroute and no-alternative behavior; its faster over-limit
help raises requests. Only one observed unresolved episode distinguishes D from
B-tuned. Historical C and C-feasible happened to coincide throughout these runs,
despite their different general rules.

## 11. Statistical procedure and stress results

Stage 2C resamples **saved** paired IDs, with 1,000 bootstrap replicates per
independent dataset. The master seed is 6011990; NumPy `SeedSequence.spawn(14)`
assigns independent PCG64 streams in order Primary, M1–M4, S1–S9. Within a stream,
the ordered strata are acceptable, over-limit, no-alternative. Each draw includes
all eight policy outcomes and four metrics together. Per-case means are combined
with equal one-third weights in the same replicate. The 2.5/97.5 percentiles use
linear interpolation. There is no cross-dataset episode pairing, pooled bootstrap
over different conditions, significance test, or multiple-comparison correction.

Intervals condition on the chosen calibration result, global priors, and fixed
cases. They omit uncertainty from training-set selection, priors, case selection,
and facility variation. A [0,0] unresolved-difference interval often means no
observed discordance; resampling cannot invent rare events. Zero failures never
prove zero risk. Four comparators × four scopes × four metrics × 14 datasets
produce 896 interval rows; exploratory readings should account for multiplicity.

| Dataset | True shift | Δ Delay | Δ Requests | Δ J [95% interval] | D unresolved /75 |
| --- | --- | ---: | ---: | --- | ---: |
| M1 | Natural weights .7/.2/.1 | +1.267 | −0.213 | −5.133 [−8.201,−1.706] | 0 |
| M2 | Natural weights .1/.2/.7 | +1.547 | 0.000 | +1.547 [−0.133,3.227] | 2 |
| M3 | Response bounds ×1.5 | +0.653 | −0.133 | −3.347 [−6.533,−0.213] | 1 |
| M4 | True p=.7 | +0.933 | −0.160 | −3.867 [−7.227,−0.426] | 2 |
| S1 | D×.5, R×.5 | +3.280 | −0.173 | −1.920 [−5.521,1.773] | 0 |
| S2 | D×.5, R×1 | +4.347 | −0.173 | −0.853 [−4.480,2.708] | 0 |
| S3 | D×.5, R×1.5 | +2.813 | −0.107 | −0.387 [−3.468,3.121] | 0 |
| S4 | D×1, R×.5 | +1.747 | −0.120 | −1.853 [−5.254,1.494] | 1 |
| S5 | D×1, R×1 | +1.360 | −0.107 | −1.840 [−4.921,1.294] | 0 |
| S6 | D×1, R×1.5 | +3.347 | −0.093 | +0.547 [−2.907,4.027] | 1 |
| S7 | D×1.5, R×.5 | +1.333 | −0.093 | −1.467 [−4.361,1.187] | 1 |
| S8 | D×1.5, R×1 | +1.707 | −0.053 | +0.107 [−2.375,2.707] | 0 |
| S9 | D×1.5, R×1.5 | −0.653 | −0.120 | −4.253 [−6.988,−1.453] | 3 |

All D-versus-D-lite unresolved differences/intervals are zero. M2's over-limit
case explains its reversal: D waited 20 seconds but requested in all episodes,
adding 12 s [8.0,15.2] without request savings. Overall reversal is a point estimate
with an interval crossing zero, not a decisive population claim.

Sensitivity varied bounds only, preserving equal mixture weights and true p=.9;
only the simulator truth changed. D had fewer requests in nine cells, higher
delay in eight, and lower observed J in seven. Its J was higher in S6/S8. Eight
of nine overall J intervals span zero; S9's negative interval does not establish
universal robustness. In the no-alternative case all nine cells match D-lite, including
225 additional event-level matches. Across Primary and all stress conditions,
the 375 no-alternative D/D-lite outcomes have the same timer behavior.

Immediate rerouting is worse on delay than waiting 10 seconds in all short-scale
acceptable-route cells. For long-scale acceptable routes it is better in all
three cells. Over limit, D always adds mean delay relative to immediate help;
whether avoided requests compensate depends on data and λ. No monotone ranking
across response scales is established. Acceptable-route variation across R
columns is sampling variation, since neither strategy calls for help there.
S5 is an independent nominal sample, not a replay of Primary. M3 and S6 have
identical true distributions but different observed J signs, emphasizing sampling
uncertainty. No fallback activates in any of these distribution shifts.

## 12. Break-even assistance valuations

For fixed observed policies define `a=Δdelay+μΔunresolved`, `b=Δrequests`:
`ΔJ(λ)=a+bλ`. If b<0, the crossover is `λ*=a/(-b)` and D is preferred above
it; if b>0, preference is below `−a/b` when that threshold is positive. If b=0,
λ cannot change the ordering: inspect a, with a=0 giving a tie for all λ.
Keep μ=240 when unresolved differs; do not drop a rare failure term.

The unrounded Primary D-versus-C-tuned threshold is **11.208333...**. Primary
D-versus-D-lite has lower mean delay and requests and equal unresolved count,
so its observed J is lower for all λ≥0; that is not a population dominance claim.
M2 has b=0 and a>0: changing assistance valuation cannot rescue D's observed J.
The applicable overall D-versus-D-lite thresholds are:

| Dataset | λ* |
| --- | ---: |
| M1 / M3 / M4 | 5.94 / 4.90 / 5.83 |
| S1 / S2 / S3 | 18.92 / 25.08 / 26.38 |
| S4 / S5 / S6 | 14.56 / 12.75 / 35.86 |
| S7 / S8 | 14.29 / 32.00 |

S9, like Primary, favors D for all nonnegative λ on its observed mean outcomes.
Primary versus B-tuned includes a μ term of −1.6 from one avoided unresolved
episode. Small denominators make ratios unstable; no interval for λ* is claimed.
These are synthetic seconds-equivalent valuations of fixed outcomes, not
measured caregiver costs, clinical thresholds, or permission for post-hoc tuning.

## 13. Critical assessment, inconsistencies, and alternatives

No blocking inconsistency was found for the recorded experiments. Important
limits and open implementation questions remain:

| Concern | Evidence / consequence |
| --- | --- |
| Expectation correctness | Survival-product derivation follows independence; event-mass summation retains tails. Enumerable unit tests exist, and saved timer outcomes agree with independent algebra. This does not prove correctness on every custom PMF or input type. |
| Initial conditioning | Default P(X>0)=1 makes onset planning consistent after the zero-clearance check. With a custom prior having both mass at zero and positive mass later, the evaluator is unconditional; a new use conditioned on still-blocked onset would require explicit review/conditioning. It is outside the frozen priors tested here. |
| Event ties and sunk costs | Natural/pending success precede actions, R=0 success follows counted request, and absolute arrival includes waiting. No future replanner is implemented; one must not count already-incurred requests again. |
| Censoring and objective | Delay is capped at H−To and hides eventual delay and negative travel savings. μ may trade against unresolved risk and does not express a hard risk tolerance. λ/μ are unvalidated preferences. |
| Prior adequacy | Independent global mixtures omit resident/obstacle/route/queue context and may be poorly calibrated. Matched Primary gives D accurate external model information that D-lite estimates only indirectly from 20 observations. |
| Feedback and action restrictions | A failed intervention is not reported to D. Additional failure reports, retries, or queue observations would change the problem and invalidate the simple equivalence argument. |
| Accessibility evidence | Explicit unknown availability is excluded, but permissive raw-graph defaults and other unknown-attribute profile rules are inherited V0.7 conventions, not physical sensing. Synthetic overlays and model admissibility cannot certify safety. |
| Complexity/necessity | D reduces to fixed timers per route, including a tuned-B-equivalent rule without rerouting. Its model-selection benefit may not justify maintaining a probability layer if simplicity is the priority. Repeated identical optimization is unnecessary work, though benchmark costs were small. |
| Experimental uncertainty | Three routes, different maps/lengths, 20 calibration episodes, unequal grid capacities, finite seeds, rare unresolved events, and 896 descriptive intervals limit inference. Bootstrap conditions on the selected schedules rather than validating the entire tuning procedure. |
| Fallback interpretation | Positive nominal survival throughout H prevents these shifts from triggering fallback. Calling this a learned/adaptive mismatch detector would be incorrect. |

Documentation/provenance discrepancies are explicit rather than silently fixed:

- `V08_DESIGN.md` still has a pre-implementation status header. It is historical;
  current code and executed outputs are the implementation evidence.
- V0.8 originally called for separate metrics without a weighted score. Approved
  D work adds J for optimization/selection while preserving separate metrics and
  historical results; it is an explicit extension, not a retroactive safety score.
- `pyproject.toml` reports package version 0.5.0, while project milestones use
  V0.7/V0.8 labels. The frozen source hashes, not the package label or Git tag
  alone, identify the experimental working-tree implementation.
- Original batch orchestration scripts were temporary; APIs, seeds, rows, and
  metadata are preserved. Batch 4 records a newline serialization error and
  aggregate reconstruction from verified saved outputs, with zero repeated
  simulations. Stage 2C supplies a durable saved-data analysis script.
- The currently zero fallback use cannot support a claim of successful
  distribution-shift adaptation. The old proposed "adaptive" idea is broader
  than the implemented v0.2 two-timer scheduler.

Potential alternatives, evaluated conceptually only:

| Alternative | Potential benefit / observed weakness addressed | New needs, complexity, EC601 judgment |
| --- | --- | --- |
| Tuned fixed T | Very simple, transparent help timing; already matches D in a full case. | Development data and declared tuning; low complexity. Strong default candidate if routing-first logic suffices. |
| D-lite/two-timer heuristic | Same action expressiveness without specifying full distributions; tests whether D's probability layer adds value. | Adequate calibration coverage and uncertainty assessment; low/moderate complexity. Already implemented and essential comparator, not proven universally better. |
| Risk-constrained rule | Prevent a lower J from compensating for unacceptable unresolved probability, e.g. enumerate schedules subject to a declared risk bound. | A justified risk tolerance and calibrated probabilities; moderate change using existing candidates. Conceptually useful, not a validated safety feature with synthetic data. |
| Minimax/distributionally robust scheduling | Protect against prior errors exposed by M2. | Defensible uncertainty set/support and tradeoff against conservatism; moderate mathematical/validation cost. Not justified as an automatic extra feature for EC601 without data. |
| Bayesian update with informative reports | Use caregiver ETA/failure or new obstacle observations to branch decisions. | Observation likelihoods and real data; persistence under a fixed model alone adds no timer-class benefit. More complex state; worthwhile only with meaningful new observations. |
| Lightweight finite-horizon DP | Handle genuine state branches, repeated actions, or time-varying facts with an interpretable exact solver. | A validated state/transition model; moderate complexity. Redundant for the current restricted deterministic action class. |
| ML/RL | Potentially estimate complex conditional responses or policies if rich observations/data become available. | Representative training/held-out data, exploration/safety controls, and much larger validation effort. High complexity; not presently justified, and no superiority claim is supportable. |

The smallest worthwhile next research improvement is stronger calibration and
route diversity with predeclared uncertainty analysis, not a new control
framework. That would require separate authorization and data. The current course
prototype may be finalized with explicit limitations instead of adding features.

## 14. Five research-question conclusions

1. **Versus original A/B/C:** Primary D improves the chosen J relative to each,
   and improves delay relative to B/C, but A is faster overall. Against C-feasible
   (which matched historical C here), Δdelay=−1.873 [−2.500,−1.320] with equal
   requests/unresolved. Evidence is conditional on these synthetic routes and
   preferences; no across-facility or clinical improvement is proven.
2. **Versus tuned B/C:** There is additional preference-dependent value in
   Primary, but C-tuned is faster by 1.793 s while requesting more. D's ΔJ versus
   C-tuned is −3.007 [−4.908,−1.040]. Some route cases exactly match tuned rules,
   and M2 favors C-tuned on J. A necessary/default-controller advantage is unproven.
3. **Versus D-lite:** Primary request/J intervals support a conditional benefit
   of model-based selection on this sample; delay's interval spans zero. The
   action class is the same, one case is identical, and development uncertainty
   is not bootstrapped. This does not establish a new decision mechanism or
   dominance over an adequately calibrated heuristic.
4. **Sensitivity to misspecification:** M2's observed J reversal has an overall
   interval spanning zero but a clear over-limit delay mechanism. Eight of nine
   sensitivity J intervals span zero. Fixed schedules, failure of fallback to
   detect frequency shifts, and independent-sample variability limit claims of
   stability. Robustness under real distributions remains unproven.
5. **Retain D?** Conditional GO as an optional explainable research comparator
   when the course contribution is the comparison of uncertainty assumptions,
   timing rules, and tradeoffs. REVISE claims that it is universally superior,
   novel, necessary, generally adaptive, or physically validated. Prefer a simpler
   default if maintainability is the principal goal; the evidence cannot rule
   out that choice. No algorithm expansion is required by these results.

**Verified implementation/evidence properties** are integrity, pairing, fixed
settings, recorded event consistency, and saved-data timer agreement. **Empirical
findings** are the conditional metrics and intervals above. **Hypotheses/future
work** include better calibration, risk constraints, robust optimization, and
informative feedback. These categories must not be conflated. No finding proves
real caregiver workload reduction, wheelchair safety, or clinical effectiveness.

## 15. Evidence locations, figures, and reproduction

| Evidence | Location |
| --- | --- |
| Frozen settings, development episodes, selected metrics and audit manifest | [Batch 1](../results/policy_d_development_seed6010810_batch1/frozen_configuration.json), sibling `development_manifest.json`, `development_episodes.json`, `development_selection.csv` |
| Primary raw paired outcomes and provenance | [Batch 2 manifest](../results/policy_d_primary_seed6010820_batch2/manifest.json), sibling `episodes.csv`, `summary.csv`, `descriptive_analysis.json`, `checksums.sha256` |
| Four mismatch datasets | [Batch 3 summary](../results/policy_d_mismatch_batch3/batch3_summary.json), condition subdirectories with the same raw schemas |
| Nine sensitivity datasets and matrices | [Batch 4 summary](../results/policy_d_sensitivity_batch4/batch4_summary.json), condition subdirectories and `sensitivity_matrices.json` |
| All 896 bootstrap intervals, 224 break-even rows, and 448 policy metric rows | [Stage 2C statistics](../results/policy_d_statistical_batch5/bootstrap_comparisons.csv), siblings `break_even.csv`, `policy_metrics.csv` |
| Durable analysis code and exact stream/version/input hashes | [analyze_saved_results.py](../results/policy_d_statistical_batch5/analyze_saved_results.py), [analysis_manifest.json](../results/policy_d_statistical_batch5/analysis_manifest.json), [checksums](../results/policy_d_statistical_batch5/checksums.sha256) |
| Earlier A/B/C pilot and context | [V08_RESULTS.md](V08_RESULTS.md), [V08_DESIGN.md](V08_DESIGN.md), [D design](POLICY_D_DESIGN.md), [evaluation plan](POLICY_D_EVALUATION_PLAN.md) |

The analysis uses Python 3.14.4, NumPy 2.5.3, Matplotlib 3.11.2, with original
experiments recording NetworkX 3.7. Git history is intentionally unchanged and
contains unrelated uncommitted work; source hashes are essential for provenance.
All raw outputs are retained. New statistical outputs refuse an existing target.

```bash
source .venv/bin/activate
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/ec601-mpl python results/policy_d_statistical_batch5/analyze_saved_results.py --output /tmp/ec601_policy_d_statistics_replay
```

This command analyzes saved data only. Seeds/streams identify statistical
reproduction, not additional independent evidence. No simulations or tests that
generate new episodes were run in Stage 2C. Three limited figures were generated:

![Primary paired intervals](../results/policy_d_statistical_batch5/primary_paired_intervals.png)

![Sensitivity J heatmap](../results/policy_d_statistical_batch5/sensitivity_delta_j.png)

![Primary delay/request tradeoff](../results/policy_d_statistical_batch5/primary_delay_requests.png)

## Questions for Independent Technical Review

1. Are the clearance-survival product, request probability, deadline-tail
   treatment, and two-timer candidate enumeration internally correct? What edge
   cases are not established by the recorded checks?
2. Are any assumptions inconsistent with simulator behavior, especially ties,
   R=0, latent failures, initial conditioning, route pruning, and pending requests?
3. Does D meaningfully differ from tuned thresholds when its output is fixed per
   route, and is maintaining the probability layer worth the added complexity?
4. Are there overlooked leakage or fairness risks in route-specific tuning,
   supplied matched priors, unequal grid capacities, frozen artifacts, or private
   result records that remain accessible to external callers?
5. Do the conditional, unadjusted bootstrap intervals support the stated
   conclusions, given rare unresolved events, 20 calibration episodes, and one
   route per stratum? What cannot be inferred from degenerate intervals?
6. Is the observed benefit primarily accurate prior information, finite-sample
   calibration error, preference weights, or a genuinely useful decision mechanism?
7. Does M2 expose a fundamental limitation of this model class or mainly prior
   misspecification/calibration uncertainty? How should zero fallback activation
   be interpreted when impossible observations cannot arise before H?
8. Could a simpler fixed or empirically selected rule deliver comparable value
   for this EC601 prototype, and would it be preferable as the default?
9. Is a risk-constrained, robust, Bayesian, or small-DP alternative justified by
   the current evidence, or would it require information/data the project lacks?
10. What is the smallest worthwhile improvement, if any, before finalizing? A
    recommendation to retain simpler baselines or remove D is an acceptable outcome.
