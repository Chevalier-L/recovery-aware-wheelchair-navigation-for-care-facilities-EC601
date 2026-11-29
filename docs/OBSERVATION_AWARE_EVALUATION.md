# Observation-Aware Recovery — Frozen Exact Evaluation (Stage D4)

**1 November 2026. Decision: conditional GO to retain the minimal observation-conditioned rule as a synthetic research feature; retain Bayesian D as an optional analytical comparator. Do not promote either to a default or safety-validated controller.**

## A. Research question and scope

Does imperfect blockage information improve recovery decisions, and does posterior optimization add enough value over the Stage C/D3 frozen rule to justify runtime complexity?

At primary 70% accuracy, information improves net J by **1.733333–4.244991 seconds-equivalent per episode in five of six declared contexts**, after charging one unit per observation attempt. Both observation-aware policies select identical schedules and have identical outcomes in all six primary contexts. The inexpensive-reroute control has zero gross value and net value −1.

Bayesian optimization has a 2.487243-unit advantage over the rule in the matched 90% deadline-binding context, accompanied by an unresolved-probability increase from 0 to 0.01625. That choice becomes harmful under overconfidence. Chance-level information provides no value; Bayes ignores it, while the frozen rule can be harmed by it. These qualifications prevent a universal preference for either observation-aware policy.

This is a finite-distribution expectation study, not a randomized experiment or independent physical validation. No simulator, sampler, policy retuning, graph editing, UI execution, or dependency installation occurred. Source policy logic and historical outputs were preserved.

## B. Frozen methods and assumptions

All six contexts were declared in Stage C. A–C retain actual saved graph-derived route facts and the balanced mobility profile. Their graph/profile signatures match the historical Primary manifest; original and alternative path distances and modeled accessibility were checked with read-only `evaluate_route()`. No new path searches or graph modifications were performed. The no-alternative status reuses the historical verified scenario with its identical graph/profile signature. Graph/model admissibility is not a new claim of physically verified accessibility. D–F are mathematical travel-time examples only.

| ID | Context | Original time | Alternative time | Extra time | Permitted reroute epochs | Eligible schedules |
| --- | --- | --- | --- | --- | --- | --- |
| A | acceptable_reroute | 6.000000000 | 38.000000000 | 32.000000000 | 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170, 180, 190, 200 | 256 |
| B | over_limit_reroute | 8.374118966 | 163.445801268 | 155.071682302 | none | 25 |
| C | no_alternative | 6.000000000 | none | none | none | 25 |
| D | analytical_6_11 | 6.000000000 | 11.000000000 | 5.000000000 | 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170, 180, 190, 200, 210, 220 | 301 |
| E | analytical_120_160 | 120.000000000 | 160.000000000 | 40.000000000 | 0, 10, 20, 30, 40, 50, 60, 70, 80 | 70 |
| F | analytical_180_230 | 180.000000000 | 230.000000000 | 50.000000000 | 0, 10 | 28 |

All use H=240, a 10-second grid, the 60-second extra-detour cap, one request at most, and J = expected censored delay + 30 × expected requests + 240 × unresolved probability. Finite help timers are 0,10,…,230; reroutes must arrive by H. Canonical joint schedules require help before reroute. All 705 eligible schedules, counted across the six contexts, are in [eligible_schedules.json](../results/observation_stage_d4_exact/eligible_schedules.json).

Natural clearance retains the three ceiling-discretized Uniform(5,15), Uniform(30,90), Uniform(90,270) components and the full tail through tick 270. The independent caregiver response remains the equal mixture of Uniform(7.5,22.5), Uniform(30,90), Uniform(90,270), with success probability 0.9. No outcome is sampled or supplied to a selector.

Primary and secondary channels have true/assumed accuracies 0.7/0.7 and 0.9/0.9. The chance control is 1/3. Q[k,o] has diagonal a and off-diagonal (1−a)/2. With equal priors each label has probability 1/3; posterior weights are a for the reported category and (1−a)/2 for each other category. Only the natural-duration model is updated. The true conditional model is calculated separately using the true channel and true prior; an assumed-model prediction is never substituted for realized expected performance.

The D1 adapter and D3 selectors are unchanged. C20 uses D-lite timing semantics; the rule is Stage A-informed and Stage C-frozen, not a newly discovered or held-out baseline. Bayesian D selects onset timers once. Global-prior D is also optimized to distinguish information value from policy-class differences. Its frozen schedule equals C20 in all six contexts, including when those stale schedules are evaluated under the prior shift; this equivalence is domain-specific.

The prespecified materiality reference is **1 second-equivalent J per episode**. It is a course engineering reference, not a clinical threshold, statistical equivalence margin, or reason to disregard unresolved risk. All numerical differences remain reported.

## C. Decision schedules across all six contexts

Ht means request at tick t; Rt means reroute at t; N disables both timers. Triples are Short-like / Medium-like / Long-like. Oracle triples refer to true categories instead of observations. Clearance precedes scheduled actions, so a finite timer need not execute.

| Context | C20 | Rule, all qualities | Bayes 70% | Bayes 90% | Oracle |
| --- | --- | --- | --- | --- | --- |
| A | R0 | R20/R0/R0 | R20/R0/R0 | R20/R0/R0 | N/R0/R0 |
| B | H20 | H20/H90/H0 | H20/H90/H0 | H20/H90/H0 | N/N/H0 |
| C | H20 | H20/H90/H0 | H20/H90/H0 | H20/H90/H0 | N/N/H0 |
| D | R0 | R0/R0/R0 | R0/R0/R0 | R0/R0/R0 | R0/R0/R0 |
| E | R0 | R20/R0/R0 | R20/R0/R0 | R20/R0/R0 | N/R0/R0 |
| F | R0 | R10/R0/R0 | R10/R0/R0 | H20/R0/R0 | N/R0/R0 |

At chance accuracy Bayes chooses the C20/global-prior schedule for every label. The fixed rule does not change its table. Under missingness, Unknown falls back to C20 for the rule and the declared global prior for Bayes; these fallback schedules coincide in all six contexts. Overconfidence uses the Bayes 90% column, and underconfidence/prior shift use its 70% column. No thresholds were adjusted.

Full per-observation probabilities, true conditional weights, adapter statuses, schedules, and conditional metrics for all conditions appear in [selected_schedules.csv](../results/observation_stage_d4_exact/selected_schedules.csv) and its [readable schedule table](../results/observation_stage_d4_exact/selected_schedules.md). The latter contains 570 entries, not 570 independent episodes.

## D. Exact delay, requests, unresolved probability, and J

Tables display nine decimals; [results.json](../results/observation_stage_d4_exact/results.json) and [metrics.csv](../results/observation_stage_d4_exact/metrics.csv) retain full floating-point precision for all 216 policy/context/condition rows. Exact means finite-model expectations evaluated in floating point, not symbolic arithmetic or empirical estimates. P(change) is the probability that the canonical onset timer pair differs from C20; it is not the probability of different executed actions.

Primary 70% results; J excludes acquisition cost here:

| Context | Policy | Delay | Requests | P(unresolved) | J | P(change) |
| --- | --- | --- | --- | --- | --- | --- |
| A | C20 | 32.000000000 | 0.000000000 | 0.000000000 | 32.000000000 | 0.000000000 |
| A | Rule | 28.983333333 | 0.000000000 | 0.000000000 | 28.983333333 | 0.333333333 |
| A | Bayes | 28.983333333 | 0.000000000 | 0.000000000 | 28.983333333 | 0.333333333 |
| A | Oracle | 24.833333333 | 0.000000000 | 0.000000000 | 24.833333333 | 0.333333333 |
| B | C20 | 54.134860228 | 0.666666667 | 0.014324074 | 77.572638006 | 0.000000000 |
| B | Rule | 54.490980034 | 0.483333333 | 0.013902778 | 72.327646701 | 0.666666667 |
| B | Bayes | 54.490980034 | 0.483333333 | 0.013902778 | 72.327646701 | 0.666666667 |
| B | Oracle | 52.133044835 | 0.333333333 | 0.011916667 | 64.993044835 | 1.000000000 |
| C | C20 | 54.167419753 | 0.666666667 | 0.012888889 | 77.260753086 | 0.000000000 |
| C | Rule | 54.522571759 | 0.483333333 | 0.012500000 | 72.022571759 | 0.666666667 |
| C | Bayes | 54.522571759 | 0.483333333 | 0.012500000 | 72.022571759 | 0.666666667 |
| C | Oracle | 52.160074074 | 0.333333333 | 0.010666667 | 64.720074074 | 1.000000000 |
| D | C20 | 5.000000000 | 0.000000000 | 0.000000000 | 5.000000000 | 0.000000000 |
| D | Rule | 5.000000000 | 0.000000000 | 0.000000000 | 5.000000000 | 0.000000000 |
| D | Bayes | 5.000000000 | 0.000000000 | 0.000000000 | 5.000000000 | 0.000000000 |
| D | Oracle | 5.000000000 | 0.000000000 | 0.000000000 | 5.000000000 | 0.000000000 |
| E | C20 | 40.000000000 | 0.000000000 | 0.000000000 | 40.000000000 | 0.000000000 |
| E | Rule | 35.116666667 | 0.000000000 | 0.000000000 | 35.116666667 | 0.333333333 |
| E | Bayes | 35.116666667 | 0.000000000 | 0.000000000 | 35.116666667 | 0.333333333 |
| E | Oracle | 30.166666667 | 0.000000000 | 0.000000000 | 30.166666667 | 0.333333333 |
| F | C20 | 50.000000000 | 0.000000000 | 0.000000000 | 50.000000000 | 0.000000000 |
| F | Rule | 47.266666667 | 0.000000000 | 0.000000000 | 47.266666667 | 0.333333333 |
| F | Bayes | 47.266666667 | 0.000000000 | 0.000000000 | 47.266666667 | 0.333333333 |
| F | Oracle | 36.833333333 | 0.000000000 | 0.000000000 | 36.833333333 | 0.333333333 |

Secondary 90% observation-policy results. C20 and Oracle retain the same equal-prior metrics as above:

| Context | Policy | Delay | Requests | P(unresolved) | J | P(change) |
| --- | --- | --- | --- | --- | --- | --- |
| A | Rule | 26.216666667 | 0.000000000 | 0.000000000 | 26.216666667 | 0.333333333 |
| A | Bayes | 26.216666667 | 0.000000000 | 0.000000000 | 26.216666667 | 0.333333333 |
| B | Rule | 52.919023235 | 0.383333333 | 0.012578704 | 67.437912124 | 0.666666667 |
| B | Bayes | 52.919023235 | 0.383333333 | 0.012578704 | 67.437912124 | 0.666666667 |
| C | Rule | 52.947573302 | 0.383333333 | 0.011277778 | 67.154239969 | 0.666666667 |
| C | Bayes | 52.947573302 | 0.383333333 | 0.011277778 | 67.154239969 | 0.666666667 |
| D | Rule | 5.000000000 | 0.000000000 | 0.000000000 | 5.000000000 | 0.000000000 |
| D | Bayes | 5.000000000 | 0.000000000 | 0.000000000 | 5.000000000 | 0.000000000 |
| E | Rule | 31.816666667 | 0.000000000 | 0.000000000 | 31.816666667 | 0.333333333 |
| E | Bayes | 31.816666667 | 0.000000000 | 0.000000000 | 31.816666667 | 0.333333333 |
| F | Rule | 45.533333333 | 0.000000000 | 0.000000000 | 45.533333333 | 0.333333333 |
| F | Bayes | 38.146090278 | 0.033333333 | 0.016250000 | 43.046090278 | 0.333333333 |

Chance-level negative control, before acquisition cost:

| Context | Policy | Delay | Requests | P(unresolved) | J | P(change) |
| --- | --- | --- | --- | --- | --- | --- |
| A | Rule | 34.055555556 | 0.000000000 | 0.000000000 | 34.055555556 | 0.333333333 |
| A | Bayes | 32.000000000 | 0.000000000 | 0.000000000 | 32.000000000 | 0.000000000 |
| B | Rule | 57.372900833 | 0.666666667 | 0.016330247 | 81.292160092 | 0.666666667 |
| B | Bayes | 54.134860228 | 0.666666667 | 0.014324074 | 77.572638006 | 0.000000000 |
| C | Rule | 57.410068930 | 0.666666667 | 0.014740741 | 80.947846708 | 0.666666667 |
| C | Bayes | 54.167419753 | 0.666666667 | 0.012888889 | 77.260753086 | 0.000000000 |
| D | Rule | 5.000000000 | 0.000000000 | 0.000000000 | 5.000000000 | 0.000000000 |
| D | Bayes | 5.000000000 | 0.000000000 | 0.000000000 | 5.000000000 | 0.000000000 |
| E | Rule | 41.166666667 | 0.000000000 | 0.000000000 | 41.166666667 | 0.333333333 |
| E | Bayes | 40.000000000 | 0.000000000 | 0.000000000 | 40.000000000 | 0.000000000 |
| F | Rule | 50.444444444 | 0.000000000 | 0.000000000 | 50.444444444 | 0.333333333 |
| F | Bayes | 50.000000000 | 0.000000000 | 0.000000000 | 50.000000000 | 0.000000000 |

Every machine-readable comparison includes separate delay, request, unresolved-probability, objective, and reroute-probability deltas. Positive J gain means reference minus evaluated policy; metric deltas use evaluated policy minus reference. No aggregate across routes is used to hide a deadline-risk increase.

## E. Gross and net observation value

Both observation policies pay the same additive acquisition cost per attempted observation, including Unknown. C20 and no-observation D pay zero. The oracle is a free privileged information bound. Acquisition cost does not advance time. Actual sensing latency would require different event timing and is excluded.

Gross gain versus C20 equals gain versus frozen global-prior D here. Each gain below is also the break-even additive acquisition cost; strict improvement requires cost below that number. A zero or negative gain admits no nonnegative acquisition cost with strict improvement. Negative values are retained. If observing were optional, a negative net value would support declining acquisition; D4 does not add an acquisition controller.

| Context | Condition | Policy | Gross / break-even | Net c=0 | Net c=1 | Net c=3 | Net c=5 | Net c=10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | primary_70 | Rule=Bayes | 3.016666667 | 3.016666667 | 2.016666667 | 0.016666667 | -1.983333333 | -6.983333333 |
| B | primary_70 | Rule=Bayes | 5.244991305 | 5.244991305 | 4.244991305 | 2.244991305 | 0.244991305 | -4.755008695 |
| C | primary_70 | Rule=Bayes | 5.238181327 | 5.238181327 | 4.238181327 | 2.238181327 | 0.238181327 | -4.761818673 |
| D | primary_70 | Rule=Bayes | 0.000000000 | 0.000000000 | -1.000000000 | -3.000000000 | -5.000000000 | -10.000000000 |
| E | primary_70 | Rule=Bayes | 4.883333333 | 4.883333333 | 3.883333333 | 1.883333333 | -0.116666667 | -5.116666667 |
| F | primary_70 | Rule=Bayes | 2.733333333 | 2.733333333 | 1.733333333 | -0.266666667 | -2.266666667 | -7.266666667 |
| A | secondary_90 | Rule=Bayes | 5.783333333 | 5.783333333 | 4.783333333 | 2.783333333 | 0.783333333 | -4.216666667 |
| B | secondary_90 | Rule=Bayes | 10.134725882 | 10.134725882 | 9.134725882 | 7.134725882 | 5.134725882 | 0.134725882 |
| C | secondary_90 | Rule=Bayes | 10.106513117 | 10.106513117 | 9.106513117 | 7.106513117 | 5.106513117 | 0.106513117 |
| D | secondary_90 | Rule=Bayes | 0.000000000 | 0.000000000 | -1.000000000 | -3.000000000 | -5.000000000 | -10.000000000 |
| E | secondary_90 | Rule=Bayes | 8.183333333 | 8.183333333 | 7.183333333 | 5.183333333 | 3.183333333 | -1.816666667 |
| F | secondary_90 | Rule | 4.466666667 | 4.466666667 | 3.466666667 | 1.466666667 | -0.533333333 | -5.533333333 |
| F | secondary_90 | Bayes | 6.953909722 | 6.953909722 | 5.953909722 | 3.953909722 | 1.953909722 | -3.046090278 |

At primary cost 1, five contexts exceed the one-unit materiality reference; D has net −1. At cost 5 only B and C retain positive primary gains (about 0.245 and 0.238), both below the materiality reference. At cost 10 no primary context retains a positive gain. Secondary B/C retain only about 0.135/0.107 at cost 10. Complete thresholds and costs for every robustness condition are in [comparisons.csv](../results/observation_stage_d4_exact/comparisons.csv).

## F. Incremental value of Bayesian optimization over the strong rule

The table gives Rule J minus Bayes J, so positive values favor Bayes. Acquisition costs cancel in this comparison because both policies pay for the same attempt.

| Context | Primary .7 | Secondary .9 | Chance | Overconfident | Underconfident | Prior shift | 20% missing |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 0.000000000 | 0.000000000 | 2.055555556 | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 |
| B | 0.000000000 | 0.000000000 | 3.719522086 | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 |
| C | 0.000000000 | 0.000000000 | 3.687093621 | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 |
| D | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 |
| E | 0.000000000 | 0.000000000 | 1.166666667 | 0.000000000 | 0.000000000 | 0.000000000 | 0.000000000 |
| F | 0.000000000 | 2.487243056 | 0.444444444 | -8.204937500 | 0.000000000 | 0.000000000 | 0.000000000 |

At 70%, schedules and every outcome metric are identical in all six contexts. At 90%, they are identical in A–E. All prior-shift, underconfidence, and missingness results are also identical. In F at 90%, Bayes selects H20 rather than the rule’s R10 after Short-like: its extra 2.487243 J units exceed the course materiality reference but add unresolved risk. At chance, Bayes’s gains over the rule are avoidance of harm from uninformative labels, not positive information value relative to no observation. Its own gross VOI remains zero and net VOI is −1 at the primary acquisition cost.

Thus no additional runtime optimizer value is demonstrated in the primary informative condition. The one informative-condition advantage depends on a particular deadline context, accurate classification, and accepting a risk tradeoff. It does not justify a universal runtime preference.

## G. Overconfidence, prior shift, and missingness

Only four prespecified robustness conditions were evaluated, with no Cartesian expansion. Overconfidence is true .7/assumed .9; underconfidence is true .9/assumed .7. The prior shift is true (0.2,0.2,0.6), assumed equal, at true/assumed .7; true observation probabilities are (0.26,0.26,0.48). Missingness is independent Bernoulli 0.2 at .7. Truth is never used to update an ordinary selector’s assumed model.

| Context | Condition | Rule gross gain | Bayes gross gain | Rule net c=1 | Bayes net c=1 | Rule Δ unresolved | Bayes Δ unresolved |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | overconfidence | 3.016666667 | 3.016666667 | 2.016666667 | 2.016666667 | 0.000000000 | 0.000000000 |
| B | overconfidence | 5.244991305 | 5.244991305 | 4.244991305 | 4.244991305 | -0.000421296 | -0.000421296 |
| C | overconfidence | 5.238181327 | 5.238181327 | 4.238181327 | 4.238181327 | -0.000388889 | -0.000388889 |
| D | overconfidence | 0.000000000 | 0.000000000 | -1.000000000 | -1.000000000 | 0.000000000 | 0.000000000 |
| E | overconfidence | 4.883333333 | 4.883333333 | 3.883333333 | 3.883333333 | 0.000000000 | 0.000000000 |
| F | overconfidence | 2.733333333 | -5.471604167 | 1.733333333 | -6.471604167 | 0.000000000 | 0.048750000 |
| A | underconfidence | 5.783333333 | 5.783333333 | 4.783333333 | 4.783333333 | 0.000000000 | 0.000000000 |
| B | underconfidence | 10.134725882 | 10.134725882 | 9.134725882 | 9.134725882 | -0.001745370 | -0.001745370 |
| C | underconfidence | 10.106513117 | 10.106513117 | 9.106513117 | 9.106513117 | -0.001611111 | -0.001611111 |
| D | underconfidence | 0.000000000 | 0.000000000 | -1.000000000 | -1.000000000 | 0.000000000 | 0.000000000 |
| E | underconfidence | 8.183333333 | 8.183333333 | 7.183333333 | 7.183333333 | 0.000000000 | 0.000000000 |
| F | underconfidence | 4.466666667 | 4.466666667 | 3.466666667 | 3.466666667 | 0.000000000 | 0.000000000 |
| A | prior_shift | 0.610000000 | 0.610000000 | -0.390000000 | -0.390000000 | 0.000000000 | 0.000000000 |
| B | prior_shift | 4.731501015 | 4.731501015 | 3.731501015 | 3.731501015 | -0.000758333 | -0.000758333 |
| C | prior_shift | 4.719243056 | 4.719243056 | 3.719243056 | 3.719243056 | -0.000700000 | -0.000700000 |
| D | prior_shift | 0.000000000 | 0.000000000 | -1.000000000 | -1.000000000 | 0.000000000 | 0.000000000 |
| E | prior_shift | 1.730000000 | 1.730000000 | 0.730000000 | 0.730000000 | 0.000000000 | 0.000000000 |
| F | prior_shift | 1.040000000 | 1.040000000 | 0.040000000 | 0.040000000 | 0.000000000 | 0.000000000 |
| A | missing_20pct | 2.413333333 | 2.413333333 | 1.413333333 | 1.413333333 | 0.000000000 | 0.000000000 |
| B | missing_20pct | 4.195993044 | 4.195993044 | 3.195993044 | 3.195993044 | -0.000337037 | -0.000337037 |
| C | missing_20pct | 4.190545062 | 4.190545062 | 3.190545062 | 3.190545062 | -0.000311111 | -0.000311111 |
| D | missing_20pct | 0.000000000 | 0.000000000 | -1.000000000 | -1.000000000 | 0.000000000 | 0.000000000 |
| E | missing_20pct | 3.906666667 | 3.906666667 | 2.906666667 | 2.906666667 | 0.000000000 | 0.000000000 |
| F | missing_20pct | 2.186666667 | 2.186666667 | 1.186666667 | 1.186666667 | 0.000000000 | 0.000000000 |

In F, overconfidence changes Bayes’s gross gain to **−5.471604167**, net −6.471604167 at cost 1. Its J is 55.471604167, compared with C20’s 50 and the rule’s 47.266666667. Unresolved probability becomes 0.04875, a **4.875-percentage-point increase** over both references. Underconfidence instead retains the rule’s safer modeled R10 schedule, yielding J=45.533333333 under true accuracy .9.

Prior-shift benchmark distinction:

| Context | Frozen stale D J | Correct-prior no-observation D J | Rule=Bayes J | Gain vs stale D | Gain vs correct-prior D |
| --- | --- | --- | --- | --- | --- |
| A | 32.000000000 | 32.000000000 | 31.390000000 | 0.610000000 | 0.610000000 |
| B | 102.629415077 | 97.259647370 | 97.897914062 | 4.731501015 | -0.638266691 |
| C | 102.068022222 | 96.768300000 | 97.348779167 | 4.719243056 | -0.580479167 |
| D | 5.000000000 | 5.000000000 | 5.000000000 | 0.000000000 | 0.000000000 |
| E | 40.000000000 | 40.000000000 | 38.270000000 | 1.730000000 | 1.730000000 |
| F | 50.000000000 | 50.000000000 | 48.960000000 | 1.040000000 | 1.040000000 |

In B/C, correcting the no-observation prior selects immediate help. Both stale observation policies are worse than this benchmark by 0.638266691/0.580479167 J units before paying for observation. Their gains over stale D cannot establish superiority over appropriately calibrated no-observation scheduling. In A the shifted-prior gross gain is only 0.61, so cost 1 reverses it. Shifted-prior E/F net gains are 0.73/0.04, below the materiality reference.

Independent missingness reduces gross gains to exactly 80% of primary gains; acquisition cost remains one per attempt, rather than 0.8. Unknown uses explicit prior/C20 fallback. No impossible labels occur under the prespecified channels and positive priors. Separate lightweight adapter probes verified `missing_prior` and `impossible_observation_prior`; an impossible label has zero modeled likelihood and no claimed Bayesian posterior.

### Exact evaluator versus executed fallback behavior

For every distinct D model/selected schedule/true conditional distribution, the analysis checked `model_mismatch_fallback()` at each reachable still-blocked decision epoch before reroute commitment. Pending-request survival uses the unchanged response model and success probability. All 126 distinct audits had **zero reachable overrides**. Ordinary priors retain positive long-component support through the horizon; oracle states outside the known component’s support have zero true probability.

Accordingly these results represent executed-policy expectations under the declared model and timing semantics, rather than merely fixed-schedule predictions. This conclusion does not extend to arbitrary duration-support shifts or overconfident zero-support models; those could activate fallback and invalidate schedule-only expectations. The analysis script would mark an affected case as `schedule_level_only`, not substitute simulation.

## H. Deadline and risk tradeoffs

All comparisons with improved J and increased unresolved probability are explicitly flagged below. C20 and global-prior D are identical here, so their two rows describe the same baseline tradeoff.

| Context | Condition | Reference | Evaluated policy | J gain | Δ delay | Δ requests | Δ unresolved |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F | secondary_90 | C20_REFERENCE | OBSERVATION_BAYES_D | 6.953909722 | -11.853909722 | 0.033333333 | 0.016250000 |
| F | secondary_90 | OBSERVATION_RULE | OBSERVATION_BAYES_D | 2.487243056 | -7.387243056 | 0.033333333 | 0.016250000 |
| F | secondary_90 | GLOBAL_PRIOR_D | OBSERVATION_BAYES_D | 6.953909722 | -11.853909722 | 0.033333333 | 0.016250000 |

For F at matched 90%, Bayes has delay 38.146090278, requests 0.033333333, unresolved probability 0.01625, and J 43.046090278. The rule has delay/J 45.533333333 and zero requests/unresolved probability. This is a finite-weight objective tradeoff, not a demonstrated safety improvement or a clinically defensible risk level.

Primary B/C also illustrate that lower J need not mean shorter waiting: the rule/Bayes increase expected delay by 0.356119806/0.355152006 seconds while reducing requests from 2/3 to 0.483333333 and slightly reducing unresolved probability. These metrics must remain separate.

At chance accuracy the fixed rule is worse in five contexts and raises unresolved probability in B/C by 0.002006173/0.001851852. A known uninformative channel is therefore a genuine failure condition for the frozen rule. Bayesian D avoids that loss if its assumed channel is correctly calibrated, but cannot recover the acquisition cost. No risk threshold or new safety constraint was invented or imposed.

## I. Interpretation of the category oracle

The oracle knows only the true generating category, not duration, response delay, success, or future clearance. Within-category and caregiver uncertainty remain. Its equal-prior J values are listed in the primary table; under the prior shift they change because category frequencies change. Oracle acquisition cost is zero, making it a privileged ideal-information lower-cost bound within the same schedule/route constraints. It is not an ordinary-information comparator or an achievable deployment claim.

At primary accuracy the oracle still has lower J than the ordinary policies in A/B/C/E/F, leaving potential information value that this noisy channel does not deliver. In D even the oracle has no benefit: immediate +5-second rerouting remains optimal.

## J. Limitations and reproducibility

The labels are synthetic duration-mixture categories, not verified physical obstacle types. No device has demonstrated the declared classification accuracies or a stable classification-to-duration relationship. Independence, fixed component bounds, known priors, instantaneous acquisition, fixed deterministic travel, one request, capped irreversible rerouting, no secondary blockage, a coarse grid, and synthetic preference weights restrict interpretation. The strong rule was informed by Stage A; this prospective frozen calculation is not held-out empirical validation. No statistical confidence intervals, population generalization, physical wheelchair safety, real caregiver workload, or clinical effectiveness are established.

Observed decision value can be represented by a lookup table for these fixed contexts and labels. The results demonstrate information-conditioned branching, not the necessity of continuous learning, online optimization, or a larger architecture. Actual elapsed sensing delay would require a separately designed timing model.

Computation: **66 optimizer invocations**, **7,755 candidate evaluations** within the full existing eligible grids, and 167 cached direct schedule-evaluator calls. Twelve independent Cartesian enumerations of natural ticks, response ticks, and success/failure outcomes agree within 7.2×10⁻¹⁵. Posterior marginalization error is below 7×10⁻¹⁸. Chance VOI, calibrated nonnegative VOI, oracle bounds, component-mixture linearity, selected-schedule feasibility, and source/history integrity were checked. No repository test suite was rerun in D4; prior focused tests were inspected.

All 101 historical result files were hashed before/after. Protected source, tests, existing documentation, maps, historical results, HEAD, tags, staging, and the pre-existing tracked diff remained unchanged. Frozen-selector AST digests and input hashes are recorded in [manifest.json](../results/observation_stage_d4_exact/manifest.json) and [input_integrity.json](../results/observation_stage_d4_exact/input_integrity.json). The only new repository artifacts are this report and the isolated D4 output directory.

Reproduce numerical outputs in a new directory, using existing dependencies only:

```bash
source .venv/bin/activate
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/ec601-mpl python results/observation_stage_d4_exact/analyze.py --output /tmp/ec601_observation_d4_replay
```

The script refuses to overwrite numerical outputs. Each full reproduction uses another 66 optimizer calls; none was repeated during this work session. The human-readable report is a written interpretation of the numerical artifacts. The script generates the numerical results, schedule inventory, readable schedule table, manifest, and checksums.

After the report was written, checksums were refreshed without optimization. Verify all new artifacts from the repository root:

```bash
sha256sum -c results/observation_stage_d4_exact/checksums.sha256
```

## K. Final research decision

**Conditional GO: retain the minimal observation-conditioned rule as an isolated synthetic research feature when an informative channel and its costs are explicitly justified. Retain Bayesian D as an optional analytical comparator. REVISE before any default-policy or physical-safety claim.**

The primary answer is positive but bounded: imperfect information produces legitimate plan changes and net benefits above the course materiality reference in five prespecified contexts at 70% accuracy and nonzero cost. The strengthened simple rule captures all of that primary benefit, with identical modeled risk. Runtime Bayesian optimization therefore adds no primary decision value in this study.

Bayes contributes calibrated recognition of useless information and one secondary deadline-sensitive objective improvement. The latter raises unresolved risk and reverses under plausible overconfidence; it is insufficient to justify a general runtime preference. The frozen rule also fails under chance observations and is sensitive to stale priors and acquisition cost. An informative observation channel cannot be assumed merely to make the extension appear beneficial.

This decision retains the existing opt-in research implementation and its explainable comparison. It authorizes no retuning, observation-quality gate, runtime change, randomized experiment, UI integration, or further development. Stage D4 ends here.
