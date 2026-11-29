# Policy D — Results and Statistical Analysis

**Stage 2C, 29 October 2026.** These are synthetic prototype results, not real-world
wheelchair, caregiver-workload, or clinical validation. The recommendation is a
**conditional GO to retain D as an optional research comparator**, not a proven
replacement for simpler policies. The self-contained technical review is
[POLICY_D_RESEARCH_AUDIT.md](POLICY_D_RESEARCH_AUDIT.md).

## Evidence and method

All estimates were recomputed from saved episode CSVs, without generating
episodes, invoking the simulator/optimizer, or retuning. The analysis verified
92 source/input files, the frozen SHA-256 below, 15 dataset fingerprints
(development plus 14 evaluation datasets), and summary/episode consistency.
Independent timer algebra also checked 2,250 saved D/D-lite outcomes.

```text
Frozen Batch 1 configuration SHA-256:
43c4f1f59bf6bbbaa6204153b42babd1e848e111bcd74762ecbb1ad39794cd36
```

| Batch | Independent paired episodes | Policy/candidate evaluations | Purpose |
| --- | ---: | ---: | --- |
| Development | 60: 20 per route | 31,500 | Select B/C/D-lite settings; not test evidence |
| Primary | 150: 50 per route | 1,200 | Matched-prior held-out comparison |
| Mismatch M1–M4 | 300: 25 per route/condition | 2,400 | Four independent truth shifts |
| Sensitivity S1–S9 | 675: 25 per route/cell | 5,400 | Nine independent duration-scale cells |

The evaluation contains 1,125 episode units and 9,000 correlated policy outcomes;
the latter are not 9,000 independent samples. All policies within an episode share
natural duration, response delay, and intervention success. Across datasets,
episodes are independent and never paired. Overall results weight the three
fixed route scenarios equally.

Uncertainty uses **1,000 paired bootstrap resamples per dataset**, stratified by
route, with master seed **6011990**. NumPy `SeedSequence.spawn(14)` assigns one
independent PCG64 stream to each dataset in order Primary, M1–M4, S1–S9. Each
resampled episode carries every policy and metric together. Percentile intervals
use linear interpolation at 2.5/97.5%. They are descriptive, unadjusted for
multiple comparisons, and conditional on frozen calibration choices and these
three routes. They omit development-selection, prior, and facility uncertainty.

Metrics remain separate: mean deadline-censored delay, mean actionable requests,
and unresolved rate. **J = delay + 30 requests + 240 unresolved rate** is only the
declared synthetic preference criterion. All differences are D minus comparator.

## Development calibration and selected schedules

Full grids were B: 25 thresholds including T=H (no request before termination),
C: 25 × 7 = 175 settings, and D-lite: 325 canonical schedules. Selection used
the same objective per observable route scenario, pooling latent event components.

| Route | B-tuned T | C-tuned (T, detour threshold) | D-lite (help, reroute) | D (help, reroute) |
| --- | ---: | --- | --- | --- |
| Acceptable reroute | 20 | (0, 40) | (never, 10) | (never, 0) |
| Over-limit reroute | 0 | (0, 0) | (0, never) | (20, never) |
| No alternative | 20 | (20, 0) | (20, never) | (20, never) |

All times are seconds. D's fixed priors were not fitted to development labels.
Development-selected J values for B/C/D-lite were respectively 76.55/32/30.05
in the acceptable case, 96.8813 each over limit, and 35.65 each without an
alternative. These are selection diagnostics only. Many ties reflect irrelevant
detour timers; two acceptable-route D-lite schedules and two over-limit B
thresholds were within one J unit of their minima. Twenty episodes per case
provide limited calibration stability.

## Primary held-out results

All rows below use 150 episodes and equal route weighting. Historical C is
preserved; C-feasible adds the shared detour/deadline constraints.

| Policy | Delay (s) | Requests | Unresolved count (rate) | J |
| --- | ---: | ---: | ---: | ---: |
| A | 35.947 | 1.000 | 0 (0%) | 65.947 |
| B | 46.493 | 0.633 | 1 (0.67%) | 67.093 |
| Historical C | 39.073 | 0.400 | 0 (0%) | 51.073 |
| C-feasible | 39.073 | 0.400 | 0 (0%) | 51.073 |
| B-tuned | 41.453 | 0.793 | 1 (0.67%) | 66.853 |
| C-tuned | 35.407 | 0.560 | 0 (0%) | 52.207 |
| D-lite | 37.620 | 0.560 | 0 (0%) | 54.420 |
| D | 37.200 | 0.400 | 0 (0%) | 49.200 |

| Comparator | Δ Delay, 95% interval | Δ Requests, 95% interval | Δ Unresolved rate, 95% interval | Δ J, 95% interval |
| --- | --- | --- | --- | --- |
| D-lite | −0.420 [−1.640, 0.907] | −0.160 [−0.207, −0.113] | 0 [0, 0] | −5.220 [−7.360, −3.027] |
| B-tuned | −4.253 [−8.713, 0.054] | −0.393 [−0.453, −0.327] | −0.00667 [−0.020, 0] | −17.653 [−25.829, −11.091] |
| C-tuned | +1.793 [1.033, 2.640] | −0.160 [−0.207, −0.113] | 0 [0, 0] | −3.007 [−4.908, −1.040] |
| C-feasible | −1.873 [−2.500, −1.320] | 0 [0, 0] | 0 [0, 0] | −1.873 [−2.500, −1.320] |

Rates are proportions, not percentage points. A zero risk-difference interval
cannot establish equal underlying risk: an empirical bootstrap cannot create
unobserved discordant events. Only one Primary unresolved episode distinguishes
D from B-tuned. No superiority or safety conclusion follows from these intervals.

For D versus D-lite, delay wins/losses/ties were **45/20/85**, with zero discordant
unresolved outcomes. The mean delay interval crosses zero; the lower observed J
is supported mainly by fewer requests under the specified preferences.

| Route, n=50 | Δ Delay [95% interval] | Δ Requests [95% interval] | Δ J [95% interval] |
| --- | --- | --- | --- |
| Acceptable | −6.640 [−9.300, −3.360] | 0 [0, 0] | −6.640 [−9.300, −3.360] |
| Over limit | +5.380 [3.100, 7.921] | −0.480 [−0.620, −0.340] | −9.020 [−14.723, −3.120] |
| No alternative | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |

D matches C/C-feasible/C-tuned on the acceptable route. Without an alternative,
D, D-lite, B-tuned, and C-tuned all use the same effective 20-second help rule.
Over limit, D waits longer than the development-selected immediate-help rule:
its extra delay buys fewer requests. C-tuned is faster overall than D. A lower
J therefore does not mean every metric improves or model-based timing is necessary.

![Primary paired differences and intervals](../results/policy_d_statistical_batch5/primary_paired_intervals.png)

![Primary delay and assistance tradeoff](../results/policy_d_statistical_batch5/primary_delay_requests.png)

## Mismatch and sensitivity

Each row below uses 75 paired episodes, from a dataset independent of Primary
and all other rows. No cross-dataset pairing is used. All D-versus-D-lite
unresolved-rate differences and their bootstrap intervals are zero.

| Dataset / true-model change | Δ Delay | Δ Requests | Δ J [95% interval] | D unresolved /75 |
| --- | ---: | ---: | --- | ---: |
| M1 short-heavy weights | +1.267 | −0.213 | −5.133 [−8.201, −1.706] | 0 |
| M2 long-heavy weights | +1.547 | 0.000 | +1.547 [−0.133, 3.227] | 2 |
| M3 response bounds ×1.5 | +0.653 | −0.133 | −3.347 [−6.533, −0.213] | 1 |
| M4 success probability 0.7 | +0.933 | −0.160 | −3.867 [−7.227, −0.426] | 2 |
| S1 D×0.5, R×0.5 | +3.280 | −0.173 | −1.920 [−5.521, 1.773] | 0 |
| S2 D×0.5, R×1.0 | +4.347 | −0.173 | −0.853 [−4.480, 2.708] | 0 |
| S3 D×0.5, R×1.5 | +2.813 | −0.107 | −0.387 [−3.468, 3.121] | 0 |
| S4 D×1.0, R×0.5 | +1.747 | −0.120 | −1.853 [−5.254, 1.494] | 1 |
| S5 D×1.0, R×1.0 | +1.360 | −0.107 | −1.840 [−4.921, 1.294] | 0 |
| S6 D×1.0, R×1.5 | +3.347 | −0.093 | +0.547 [−2.907, 4.027] | 1 |
| S7 D×1.5, R×0.5 | +1.333 | −0.093 | −1.467 [−4.361, 1.187] | 1 |
| S8 D×1.5, R×1.0 | +1.707 | −0.053 | +0.107 [−2.375, 2.707] | 0 |
| S9 D×1.5, R×1.5 | −0.653 | −0.120 | −4.253 [−6.988, −1.453] | 3 |

In M2's over-limit case, D requested in all 25 episodes, just like D-lite, but
waited 20 seconds. It added **12 s** mean delay, interval **[8.0,15.2]**, without
request savings. The overall observed J reversal is therefore interpretable,
but its interval crosses zero; this is not a robust population ranking.

Across sensitivity cells D had fewer requests in all nine, higher mean delay
in eight, and lower observed J in seven. S6/S8 reverse J's point-estimate sign,
but both intervals span zero. Eight of nine overall sensitivity J intervals
span zero. No-alternative outcomes match exactly throughout. The schedules do
not adapt online: static route facts and frozen assumptions reproduce the same
timers. There were **zero D fallback episodes among all 1,125 evaluated episodes**.
Fallback checks impossible observations, not changes in distribution frequencies.

S5 is not a replay of Primary. M3 and S6 have the same true distribution but
different seeds and different observed J signs. Likewise, response scale cannot
cause an effect on an acceptable-route pair that never requests assistance;
variation across those cells reflects independent sampling. These facts make
uncertainty and route-specific interpretation essential.

![Sensitivity mean J differences](../results/policy_d_statistical_batch5/sensitivity_delta_j.png)

## Break-even preferences for fixed observed outcomes

For fixed policies, `ΔJ(λ)=Δdelay + λ Δrequests + 240 Δunresolved`.
When Δrequests<0, D is preferred above
`λ*=(Δdelay+240 Δunresolved)/(-Δrequests)`. With zero unresolved difference,
this reduces to the delay/request ratio. Equal λ gives a tie. This is a
post-hoc valuation of unchanged outcomes, not authorization to retune policies.

| Comparison / dataset, overall | λ* or preference for λ≥0 |
| --- | --- |
| D vs C-tuned, Primary | 11.21; above this D has lower observed J |
| D vs D-lite, Primary | D has lower observed J for all nonnegative λ |
| D vs D-lite, M1 / M3 / M4 | 5.94 / 4.90 / 5.83 |
| D vs D-lite, M2 | No threshold: equal requests, higher delay for D |
| D vs D-lite, S1 / S2 / S3 | 18.92 / 25.08 / 26.38 |
| D vs D-lite, S4 / S5 / S6 | 14.56 / 12.75 / 35.86 |
| D vs D-lite, S7 / S8 | 14.29 / 32.00 |
| D vs D-lite, S9 | D has lower observed J for all nonnegative λ |

With zero request difference, λ cannot change the ordering: use the intercept
including μ, or retain a tie if it is zero. For example, Primary versus B-tuned
includes Δunresolved=−1/150, whose μ term is −1.6 seconds-equivalent. The
[complete break-even table](../results/policy_d_statistical_batch5/break_even.csv)
retains that term. Thresholds can be unstable with small request differences;
they are not clinical valuations or precisely estimated population constants.

## Conclusions and reproducibility

**Verified properties:** saved-data pairing, integrity, event/metric consistency,
fixed model inputs, and deterministic timer execution were checked. Existing
mathematical/integration tests were inspected, not rerun to generate episodes.

**Empirical findings:** model-based selection improves the declared Primary J
relative to the selected comparators, but does not uniformly improve delay or
unresolved outcomes. Tuned rules eliminate some apparent benefits. D-lite has
the same action space and matches D on one entire route case. Mismatch and
sensitivity prevent a universal ranking.

**Unproven hypotheses:** the value of accurate priors with small calibration data,
better priors, risk constraints, or additional observations needs new evidence.
Conditional GO means retaining D for an explainable comparative course study,
with A/B/C and tuned/D-lite alternatives visible; it does not establish that D
should be the default controller. Do not add ML/RL or a larger architecture on
the basis of these results. The audit gives the five research-question answers,
candidate alternatives, and independent-review questions.

Reproduce this analysis, using saved inputs only and a new output directory:

```bash
source .venv/bin/activate
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/ec601-mpl python results/policy_d_statistical_batch5/analyze_saved_results.py --output /tmp/ec601_policy_d_statistics_replay
```

The [manifest](../results/policy_d_statistical_batch5/analysis_manifest.json),
[bootstrap tables](../results/policy_d_statistical_batch5/bootstrap_comparisons.csv),
[policy metrics](../results/policy_d_statistical_batch5/policy_metrics.csv), and
[checksums](../results/policy_d_statistical_batch5/checksums.sha256) record exact
values, independent streams, software versions, and evidence hashes. No previous
results, source algorithms, frozen settings, or Git history were modified.
