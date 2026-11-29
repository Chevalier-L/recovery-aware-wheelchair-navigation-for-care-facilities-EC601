# Policy D v0.2 — Model-Based Adaptive Recovery Scheduling

## Scope and implementation status

`src/wheelchair_navigation/policy_d.py` is a standalone, deterministic mathematical
optimizer. It chooses two timers at blockage onset, not an online controller or a
new recovery simulator. Stage 2A connects these timers to the existing one-second
loop in `recovery.py`. Existing V0.7 routing, V0.8 A/B/C behavior, experiment
outputs, and UI are unchanged. This document supplements [V08_DESIGN.md](V08_DESIGN.md)
for the proposed D policy; it does not revise existing policies.

All distributions, objective weights, and the detour cap below are **synthetic
experimental assumptions**, not measured care-facility behavior or validated
clinical preferences. Mathematical tests and deterministic integration examples
make no claim of improved policy performance.

## Information and assumptions

The caller supplies original remaining travel time `To`, alternative remaining
travel time `Ta` when known, and an explicit alternative status: `admissible`,
`unavailable`, or `indeterminate`. Only `admissible` permits rerouting. The caller
must obtain these from the unchanged accessibility-aware routing implementation,
using the same current node, profile, and an episode-local graph excluding the
blocked edge. Stage 1 performs no routing and cannot verify physical accessibility.

Available information consists of these route facts, elapsed observable time,
whether the blockage persists, the time of an already-pending request, and fixed
probability assumptions. Private episode objects, sampled D/R values, success
outcomes, generating mixture labels, and future event records are not optimizer
inputs. Supplying priors selected using a hidden episode label would still leak
information; the API cannot detect that misuse.

D, R, and intervention success are independent. One blockage and at most one
request occur. Route planning consumes zero time. Route travel is deterministic;
rerouting is irreversible, with no secondary blockage. A pending intervention
does not provide additional observations about its latent success or response
time. Explicit caregiver reports or newly observed obstacles would require a
different information model.

## Probability model

The complete, equal-weight mixtures are:

```text
D ~ (Uniform(5,15) + Uniform(30,90) + Uniform(90,270)) / 3
R ~ (Uniform(7.5,22.5) + Uniform(30,90) + Uniform(90,270)) / 3
p_success = 0.9
```

The notation denotes a mixture, not the arithmetic mean of three draws.
`discretized_uniform(a,b)` represents `ceil(Uniform(a,b))` with mass at tick k:

```text
P(k) = max(0, min(b,k) - max(a,k-1)) / (b-a).
```

Bounds must satisfy `0 <= a < b`; deterministic events, including zero response,
can instead be supplied as explicit PMFs. PMFs are tuples indexed by nonnegative
integer tick. `mixture()` combines complete PMFs; `survival(pmf,t)` computes
`P(event_tick > t)`. No continuous-time survival approximation or random sampling
is used. Probabilities must be finite, nonnegative, and sum to one within `1e-12`;
invalid inputs are not normalized into a different model. Calculations use
ordinary floating point arithmetic and `math.fsum`.

## Two timers and exact evaluation

`Schedule(t_help, t_reroute)` uses infinity for an absent timer. Defaults are
`H=240`, decision interval 10, and decision epochs `0,10,...,230`. Both timers
must use these epochs. A finite request before a finite reroute is separated by
at least one interval. Equal finite timers are rejected because REQUEST consumes
the decision opportunity. A request scheduled after rerouting is canonicalized
to infinity: the committed reroute terminates recovery.

Let `X=ceil(D)`. Let `Y=ceil(R)` on success and infinity on failure. For assistance
time h, clearance time is `C=min(X,h+Y)`; without assistance, `C=X`. Although h+Y
is written even when X<=h, the minimum correctly represents an unexecuted request.

For finite reroute time r:

```text
arrival = C + To       if C <= r
arrival = r + Ta       otherwise.
```

Without rerouting, `arrival=C+To`. Infinite arrival is deadline-censored. Natural
clearance and a pending intervention at tick r take precedence over rerouting.
Natural clearance at h prevents the request; a zero-delay successful intervention
can clear immediately after a request at h. Requests already issued remain
counted after clearance, intervention failure, or a subsequent reroute. No
cancellation or second request is modeled.

For valid canonical timers:

```text
E[requests] = P(X > h)                  if h is finite, otherwise 0
delay      = max(0, min(arrival,H)-To)
unresolved = 1[arrival > H]
J          = E[delay] + lambda E[requests] + mu P(unresolved)
lambda     = 30; mu = 240.
```

Arrival exactly at H completes. Route travel remains continuous, so fractional
arrival times are not rounded. Arrival is measured from blockage onset: all
waiting is included once, with no separate waiting penalty added to J.

The evaluator computes the blocked survival function, for integer k:

```text
Z(k) = S_X(k)                                      if h is absent or k < h
Z(k) = S_X(k) * (1-p + p*S_R(k-h))                 otherwise.
```

`P(C=k)=Z(k-1)-Z(k)`, starting with `Z(-1)=1`. Sum clearance masses through r,
then assign remaining `Z(r)` to rerouting. Without rerouting, sum through
`floor(H)` and censor the remaining tail; later clearance cannot change any
metric. This avoids truncating and renormalizing the priors' long tails.
Tiny negative differences due to roundoff are clipped to zero.

`evaluate_schedule()` returns expected delay, requests, unresolved probability,
objective, and reroute commitment probability. It raises `ValueError` for
invalid schedules or probability values. `optimize_schedule()` enumerates all
eligible schedules and returns an immutable `OptimizationResult`. There are at
most 325 canonical schedules at the default epochs, before route/deadline pruning;
work scales as decision-epoch count squared times the integer horizon.

## Constraints and deterministic ties

Rerouting requires confirmed model-level admissibility, `Ta-To <= common_detour_cap`
(default 60 seconds), and `r+Ta <= H`. Negative extra travel is permitted, and
resident delay remains clamped at zero. The cap is configurable and experimental;
it is distinct from Policy C's tunable reroute acceptance threshold.

**Compatibility distinction:** existing Policy C may commit to a reroute arriving
after H and then report an unresolved episode. D v0.2 explicitly forbids such
schedules. This is a proposed policy constraint, not a change to the existing
simulator. Stage 2 must disclose and control this difference in comparisons.

Ties use absolute tolerance `1e-10`, configurable via `tolerance`. Starting with
all candidates, keep those within tolerance of the minimum objective. Repeat
within the remaining candidates for unresolved probability, expected requests,
expected delay, and expected committed actions (`E[requests]+P(reroute)`). Each
band is relative to its tier's minimum, avoiding pairwise tolerance drift.
Finally prefer fewer finite timers, then lexicographically smaller `(h,r)` with
infinity last. Expected committed action count is the operational interpretation
of "fewer unnecessary committed actions"; it is not a hindsight judgment of
whether an individual request was necessary. Removing redundant finite timers
also avoids arbitrary scheduling of actions that never execute.

## Model mismatch interface

`model_mismatch_fallback(..., observed_time=t, request_time=q)` checks an observed
still-blocked state after events at t. q is None or the integer tick of an
already-pending request. Its model probability is `S_X(t)` without a request,
or `S_X(t)*(1-p+p*S_R(t-q))` with one. A positive probability returns None;
no conditional probabilities or new schedule are computed.

Invalid probabilities or exactly zero observation probability return a
`FallbackDecision` with status `model_mismatch_fallback` and an explicit reason:

1. Reroute if admissible, within the same common cap, and `t+Ta <= H`.
2. Otherwise request if none is pending, `t < H`, and `t+To <= H`.
3. Otherwise wait.

Actions require t<H; at the deadline, wait means take no new recovery action.
"Deadline permits" for assistance uses the necessary best-case condition that an
immediate successful response could still arrive by H. It is not a promised
response time, and it deliberately does not consult an invalid response model.
The common cap also applies to fallback; mismatch never relaxes route constraints.

`optimize_schedule()` uses the same fallback for invalid priors or an impossible
still-blocked observation at t=0, returning no fabricated expected metrics.
Malformed route facts, costs, epochs, and observation times raise `ValueError`
rather than being treated as probabilistic mismatch. Evaluation itself remains
unconditional over the supplied PMFs; the default priors have P(X>0)=1. The
observation interface only detects mismatch, and is not an online replanner.

## Stage 2A simulator integration

Call `simulate_episode(graph, episode, "D", config=profile)` to use the default
model. Optional `policy_d_options` supplies predefined optimizer parameters,
including priors, decision interval, weights, and common cap. Route facts and H
come from the simulator and cannot be overridden through those options. Priors
must be fixed independently of the sampled episode. `compare_policies()` can
explicitly include D and forwards these options; its A/B defaults remain intact.
The existing pilot experiment runner still runs only A/B/C.

After the natural-clearance check at t=0, D copies the graph, excludes the first
edge of the saved route, and calls `shortest_accessible_path()` with the same
profile. It retains admissible, unavailable, and indeterminate statuses, then
calls the optimizer using only To, Ta, status, H, and predefined options. No
episode object, identifier, sampled event times, latent success, or event log
is passed. `RecoveryOutcome.policy_d_result` retains the initial optimization
result; it is None for A/B/C and for D when natural clearance at zero avoids
planning. Its default preserves existing outcome-constructor calls.

Every second, natural clearance is processed first. For D, an already-pending
successful intervention is processed next, before any new decision. On D's
decision epochs strictly before H, the simulator checks model mismatch using
only elapsed time and the time of the request already sent. A fallback overrides
the scheduled action at that opportunity; otherwise the initial timers apply.
There is no repeated planning or posterior schedule optimization. New requests
are counted once and immediate successful interventions are processed on the
same tick. Failed interventions do not clear the blockage, cancel a request,
trigger retries, or provide failure feedback to D. Mismatch after a failed
zero-delay intervention is checked at the next decision opportunity, not as a
second action at the request tick.

D logs `d_alternative` (status/reason), `d_schedule` (timers), and `d_decision`
(wait/request/reroute). Each `model_mismatch_fallback` event records time,
reason, and chosen action. Subsequent fallback events describe subsequent
decision opportunities, not additional assistance requests. The retained
`policy_d_result` is the initial plan, while events record any fallback overrides.
D omits latent `intervention_failure` events from its trace. The outcome's
episode still holds private sampled inputs for offline verification; never feed
this record back to a policy. A/B/C traces retain their existing failure events.

At reroute commitment or observed clearance, recovery decisions stop. Natural
clearance after departure cannot switch the route. Continuous destination travel,
exact-H completion, deadline censoring, and resident notification/request
separation use the existing common outcome calculation. There is no intended
timing difference from the mathematical evaluator when no mismatch override
occurs. D's prohibition on late-arriving reroutes remains the documented
difference from C.

Focused integration tests include exact event ties, hidden-input isolation,
fallback constraints, graph/profile preservation, paired inputs, and a small
outcome-weighted exhaustive comparison with `evaluate_schedule()` for a fixed
schedule. New D behavior is isolated from the legacy A/B/C decision path.

## Limitations and proposed Stage 2B

These are exact expectations **under the supplied model**, not empirical
performance guarantees or real-world wheelchair/caregiver validation. Constant
travel times, synthetic independent priors, a single request, ceiling ticks,
coarse decision opportunities, deadline censoring, and no new informative
observations limit the conclusions. The weighted objective expresses a chosen
preference, not a universal quality score. D need not outperform tuned B/C.

With only persistence observed and deterministic route facts, each unresolved
history follows one branch until clearance terminates recovery. A deterministic
finite-horizon DP with the same action restrictions can therefore be represented
by at most one request timer and one later reroute timer. This equivalence depends
on identical epochs, information, tie rules, constraints, and the single-request
assumption. Additional reports, reroute changes, repeated requests, or new
blockages invalidate the reduction. Selecting timers at onset does not implement
general online adaptation.

Stage 2B requires separate authorization:

- Extend experiment provenance to include D configuration and source, scheduled
  timers, actual actions, mismatch occurrences, and the unchanged common episode
  draws. Do not use policy-dependent draws or hidden-label priors.
- Tune B's waiting threshold and C's acceptance threshold on separate calibration
  data with declared search grids and comparable tuning budgets. Apply common
  detour constraints fairly. Report the existing late-reroute C behavior and a
  clearly labeled deadline-feasible baseline variant if needed; do not silently
  rewrite the baseline. Include the fixed baseline settings as references.
- Freeze D priors/weights before held-out evaluation. Report mean censored delay,
  requests, unresolved rate, paired uncertainty, and fallback frequency separately,
  stratified by route case and event conditions. Test prior misspecification and
  weight/cap sensitivity without selecting favorable test settings. Any weighted
  objective comparison must use the same declared weights for every strategy.

Run the focused mathematical and recovery regression tests in the project
environment, without a full experimental run:

```bash
source .venv/bin/activate
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/ec601-mpl python -m pytest tests/test_policy_d.py tests/test_recovery.py tests/test_recovery_experiment.py -q -p no:cacheprovider
```

The tests include independent enumeration of small outcome sets and all eligible
schedules in a small horizon, rather than stochastic estimates of the objective.
