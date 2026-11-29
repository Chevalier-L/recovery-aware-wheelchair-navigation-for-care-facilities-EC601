# Policy D — Fair Evaluation Plan (Stage 2B-1)

## Question and hypotheses

Does model-based two-timer scheduling add useful predictive value beyond a
development-selected fixed schedule, and how do the strategies trade resident
delay, assistance requests, and unresolved episodes? No strategy is presumed to
win. There is no new routing algorithm or real-world safety claim.

Conditional hypotheses: accurate priors may reduce finite-development-sample
selection error; misspecified priors may remove that advantage. Waiting may
avoid requests for short blockages, fast assistance may reduce delays, and an
admissible short detour may avoid assistance. D-lite already has D's action
semantics. For fixed route facts, priors, speed, and H, full D also selects a
fixed pair of timers. Without mismatch overrides, both search the same timer
class; their difference is model-based expectation versus empirical development
selection. Increasing development data may make their schedules identical.

## Implemented strategies and constraints

The opt-in functions in `recovery_experiment.py` reuse the existing simulator.
The existing `run_pilot()`, CLI, CSV schema, plots, and A/B/C defaults remain
historical behavior. New evaluation uses a separate labeled schema and writer.
No existing pilot results are overwritten.

| Label | Behavior |
| --- | --- |
| A | Original immediate assistance. |
| B | Original episode waiting threshold, normally 30 s. |
| C | Original episode threshold and detour acceptance limit, normally 30/60 s; may commit to arrival after H. |
| C-feasible | Original C settings, with the common cap and arrival-by-H check; otherwise B using the same waiting threshold. |
| B-tuned | Development-selected waiting threshold. |
| C-tuned | Development-selected waiting and acceptance thresholds, with the common cap and arrival-by-H check. |
| D-lite | Development-selected assistance/reroute timers; no priors, optimizer, or mismatch-model calls during execution. |
| D | Existing model-based optimizer and documented observable-state mismatch fallback. |

Accessibility remains hard under the unchanged V0.7 profile. Indeterminate
availability is distinct from unavailable routing. All rerouting uses an
episode-local graph with the blocked edge removed. Comparable rerouting variants
(C-feasible, C-tuned, D-lite, D) share an experimental extra travel cap of 60 s
and may commit only when arrival is at or before H. C's tunable threshold remains
separate: its effective acceptance limit is `min(threshold, common_cap)`.
Historical C is explicitly exempt from these added constraints. A/B do not reroute.
The feasible-C wrapper checks route facts, then delegates recovery to C or B;
it records `evaluation_constraint` if deadline feasibility forces B. It does not
alter the legacy C rule.

Default primary assumptions are H=240 s, speed=0.5 m/s, decision interval 10 s,
and the existing three verified route cases. Travel remains continuous; events
round up to integer ticks. Natural clearance and pending intervention success
precede actions; zero-delay success follows its newly counted request. At most
one request occurs, with no automatic cancellation or retries. Decisions stop
on departure. All assumptions are synthetic, not clinically validated limits.

D-lite uses canonical schedules: never/never, help only, reroute only, or help
followed by reroute at least one decision interval later. If its alternative is
unavailable, indeterminate, over the common cap, or too late, only its reroute
timer is disabled. Its assistance timer is retained. A reroute-only schedule
with no usable reroute waits for natural clearance; it does not acquire an
untrained B fallback. Requests after a committed reroute are irrelevant. The
configured schedule is recorded separately from the effective route-feasible
schedule; clearance at zero skips planning. D-lite has no probabilistic mismatch
fallback. This distinction from D is explicit and fallback use must be reported.

## Development selection and frozen configurations

All families use the predeclared synthetic objective only for configuration
selection:

`J = mean censored delay + 30 * mean requests + 240 * unresolved rate`.

The three metrics remain separate primary outputs. J is a preference-dependent
selection criterion, not a universal performance score.

Default finite grids at H=240 and interval 10:

- B: T in `{0,10,...,230,240}`: **25** settings. T=H represents no request before
  termination; this avoids excluding an action choice available to D-lite.
- C: the same 25 T values crossed with acceptance limits `{0,10,...,60}`:
  **175** settings. Detour thresholds are travel-time preferences, not action epochs.
- D-lite: timers in `{0,10,...,230,infinity}`, using the canonical schedules
  above: **325** settings before route-feasibility reductions.

`tuning_grids()` permits smaller explicitly declared grids and deduplicates and
sorts entries. Full D uses its existing complete 10-second timer grid. A smaller
D-lite smoke grid must not be described as the final fair comparison. Grid sizes
differ by strategy capacity; all settings receive the same development episodes,
objective, and information. Report search counts, rather than claiming equal
search budgets. Full D priors are predeclared, not fitted to held-out outcomes.

Selection is **per observable route scenario** (map, route, profile), pooling
all latent event components within that case. B-tuned, C-tuned, and D-lite get
the same conditioning opportunity, avoiding a global-schedule handicap against
D's route-dependent choices. Scenario IDs identify route cases, never hidden
duration/response components. No parameter may be selected separately using a
generating distribution label. One case per stratum limits generalization.

Ties use absolute tolerance 1e-10 in successive minimum bands: J, unresolved
rate, requests, delay. Then prefer lower T and lower acceptance threshold for
B/C, or fewer finite timers followed by lexicographic `(h,r)` with infinity last
for D-lite. This order is independent of supplied grid order. It uses no test
outcomes. D retains its Stage 1 mathematical tie-breaking rule.

`select_and_freeze()` accepts only a development-role dataset and returns an
immutable canonical JSON string. It includes every grid, selected configuration,
development metrics, seed, true sampling model, count, speed/deadline, episode
fingerprint, route/profile/graph signatures, D priors/preferences, and source
hashes. Save this artifact before held-out evaluation; do not edit it after
examining held-out results. `evaluate_frozen()` performs no tuning and rejects
development-role input or reuse of the development seed. Equal realized values
from different independent seeds are allowed, especially for atomic test models.
Role/seed checks prevent ordinary accidental reuse, not deliberate relabeling.

## Paired data, provenance, and reproducibility

`sample_dataset()` generates D, R, and latent intervention success once per
episode. The draw order is scenario order, episode index, then natural mixture
choice/uniform draw, response mixture choice/uniform draw, and success draw.
Every strategy receives those same realizations, route, H, and speed. R remains
relative to each strategy's actual request time. Evaluation makes no random
draws on behalf of a policy. The default true mixtures match the complete
synthetic mixtures in [POLICY_D_DESIGN.md](POLICY_D_DESIGN.md).

Truth distributions and condition labels stay in dataset generation/offline
records. D receives only route facts and its independently frozen priors;
D-lite receives timers, interval, and cap. Changing true mixture weights,
component bounds, or success probability never updates policy assumptions.
Public API users must preserve this separation when constructing configurations.

New `write_evaluation()` outputs only `manifest.json`, `summary.csv`, and
`episodes.csv`, refusing an existing output directory. Schemas retain familiar
metric/episode field names, adding policy identity/configuration, H/speed,
original/selected routes, effective schedules, timestamps, and fallback events.
For D, `selected_schedule` is the initial optimizer plan; fallback events and
action timestamps record any overrides rather than rewriting that plan.
Manifest provenance includes the frozen artifact/hash, evaluation source hashes,
Python/NetworkX versions, dataset settings/fingerprint, and graph/profile/route
signatures. Evaluation rejects unknown or changed route contexts. The existing
`results/v08_pilot` is development evidence, not an untouched test set.

Proposed final seeds: development **6010810**, held-out primary **6010820**,
mismatch **6010830–6010833**, and sensitivity **6011000–6011008**. These differ
from the preparation smoke seeds 601081/601082. Use distinct seeds for
each independently sampled condition, fixed before inspecting outcomes. Repeated
execution with the same seed is reproducibility, not additional evidence.

The preparation smoke can be replayed from the project virtual environment with
this small Python entry point; its reduced grids are for verification only:

```python
from wheelchair_navigation.recovery_experiment import (
    verify_scenarios, sample_dataset, select_and_freeze, evaluate_frozen,
)
cases = verify_scenarios()
dev = sample_dataset(cases, role="development", seed=601081, count=1)
frozen = select_and_freeze(dev, waiting_times=(0, 10), detour_limits=(0, 60),
                           decision_epochs=(0, 10))
held = sample_dataset(cases, role="held_out", seed=601082, count=1)
manifest, summaries, rows = evaluate_frozen(held, frozen)
assert len(summaries) == len(rows) == 24
```

## Robustness and sensitivity preparation

`sample_dataset(true_model=...)` accepts independent natural/response mixtures
of Uniform bounds and weights, plus success probability. Equal bounds provide
deterministic test fixtures. `select_and_freeze()` separately configures policy
priors, lambda/mu, the common cap, and decision resolution.

Proposed four mismatch conditions change truth only, retaining all frozen policy
settings: short-heavy natural weights `(0.7,0.2,0.1)`; long-heavy weights
`(0.1,0.2,0.7)`; response bounds multiplied by 1.5; and success probability 0.7.
Additional shorter/longer D bounds are supported, but must be predeclared before
adding runs. Do not select settings using held-out mismatch outcomes.

Proposed two-axis sensitivity grid multiplies natural and response bounds by
`{0.5,1,1.5}` independently, with priors fixed. Preference or common-cap
sensitivity is a separate prospective protocol: choose values first, select
baselines on development data with that same preference/cap, freeze a distinct
artifact, then evaluate. Do not relabel test-driven retuning as sensitivity.

## Proposed size, work, and analysis — not executed

The following is a small synthetic pilot proposal requiring authorization before
execution, not a power calculation:

| Stage | Paired episodes | Simulator outcome evaluations |
| --- | ---:| ---:|
| Development: 20 per route case | 60 | 60 × (25+175+325) = **31,500** candidate evaluations |
| Primary held-out: 50 per route case | 150 | 150 × 8 = **1,200** |
| Four mismatch conditions: 25 per route case/condition | 300 | 300 × 8 = **2,400** |
| Nine sensitivity cells: 25 per route case/cell | 675 | 675 × 8 = **5,400** |

Total: **40,500** simulator calls, including development selection. At H=240,
the conservative loop bound is 40,500 × 241 = **9,760,500** recovery ticks;
many episodes depart earlier. Full D adds at most 325 schedule evaluations per
episode, each up to 241 clearance ticks, plus repeated route calculations.
There are 1,125 non-development D episodes in this proposal. These operation
counts are not measured runtime, token cost, or disk estimates. Benchmark a
small representative batch before requesting approval for the full workload;
reduce grid/sample sizes explicitly if needed. No such full run is part of 2B-1.

Report means of deadline-censored delay, actionable requests, and unresolved
rate separately, including counts and paired differences. Primary comparison is
D versus D-lite within each route case; tuned B/C and historical references are
secondary. Overall summaries, if used, weight the three cases equally. Retain
all unresolved episodes rather than dropping them.

For future analysis, predeclare 1,000 paired bootstrap resamples with seed
6011990, resampling episode IDs within each route case and keeping all strategy
outcomes together. Report descriptive 95% percentile intervals for paired metric
differences and raw unresolved/discordant counts. These intervals quantify event
sampling uncertainty within the selected cases, not uncertainty across facilities.
Low-frequency unresolved events may yield uninformative intervals; zero observed
events do not establish zero risk. Avoid post-hoc selection of favorable metrics
or a universal winner. No inferential analysis is implemented or run in 2B-1.

Model-based value requires a meaningful held-out advantage over D-lite on
predeclared metrics/preferences, with request/delay/risk tradeoffs and mismatch
degradation disclosed. Equal schedules or overlapping uncertainty are legitimate
outcomes; an improvement over untuned B alone does not isolate model-based value.

## Verification and remaining limitations

Focused tests exercise paired reuse, hidden-input isolation, canonical grids,
development-only selection, deterministic ties, immutable configuration replay,
C deadline distinctions, common caps, D-lite timing, metric consistency,
byte-reproducible outputs, and unchanged legacy A/B/C wrappers. Only tiny grids
and samples are used. The existing recovery and mathematical tests remain the
regression baseline. No large experiment, tuning sweep, plotting run, or UI
change is authorized by this preparation stage.

Synthetic independent events, one route per stratum, constant speed, zero-time
planning, no secondary obstacle, no caregiver queue, finite development samples,
coarse grids, deadline censoring, and chosen objective weights limit conclusions.
Feasible C differs intentionally from historical C. D-lite's lack of a
probabilistic fallback must remain visible. Existing model-level accessibility
does not establish physical safety or validate a real wheelchair/caregiver system.
Changing code after freezing must be reviewed using the recorded source hashes;
configuration freezing alone does not freeze the implementation or prevent
deliberate data misuse.

Stage 2B-2 is the separately authorized execution/analysis stage. This plan and
the infrastructure make no Policy D superiority claim.
