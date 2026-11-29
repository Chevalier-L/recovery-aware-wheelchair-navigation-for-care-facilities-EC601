# EC601 final evaluation

Exact expectations for single-blockage recovery. The overall comparison weights the six frozen D4 routes equally. Unresolved episodes are retained in deadline-censored delay. Normalized delay is the mean of the per-route delay-to-original-travel ratios.

Reference J uses 30 per request and 240 per unit unresolved probability. The observation column counts attempts per started episode. J + observation adds one per attempt. The four-dimensional Pareto frontier uses delay, requests, unresolved probability and observations. Category Oracle receives the true duration category and is shown as a privileged reference.

Always Reroute takes an eligible detour immediately and waits for natural clearance otherwise. Always Request asks once at onset. Always Wait waits for natural clearance. Each strategy uses the same deadline and the 60 s additional-detour cap.

## Reference routes at 70% label accuracy

| Policy | Delay (s) | Requests | Unresolved | Observations | Normalized delay | Worst-route unresolved | Reference J | J + observation | 4D frontier |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Always Wait | 72.36 | 0.000 | 17.500% | 0 | 8.649 | 50.000% | 114.36 | 114.36 | No |
| Always Reroute | 48.67 | 0.000 | 2.315% | 0 | 5.065 | 7.222% | 54.23 | 54.23 | Yes |
| Always Request | 43.21 | 1.000 | 6.936% | 0 | 4.898 | 27.500% | 89.86 | 89.86 | No |
| Fixed Recovery | 39.22 | 0.222 | 0.454% | 0 | 3.712 | 1.432% | 46.97 | 46.97 | Yes |
| Prior-only Recovery | 39.22 | 0.222 | 0.454% | 0 | 3.712 | 1.432% | 46.97 | 46.97 | Yes |
| CARE | 37.56 | 0.161 | 0.440% | 1 | 3.636 | 1.390% | 43.45 | 44.45 | Yes |
| Bayesian Recovery | 37.56 | 0.161 | 0.440% | 1 | 3.636 | 1.390% | 43.45 | 44.45 | Yes |
| Category Oracle | 33.52 | 0.111 | 0.376% | 0 | 3.391 | 1.192% | 37.76 | 37.76 | Privileged |

## Reference routes at 90% label accuracy

| Policy | Delay (s) | Requests | Unresolved | Observations | Normalized delay | Worst-route unresolved | Reference J | J + observation | 4D frontier |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Always Wait | 72.36 | 0.000 | 17.500% | 0 | 8.649 | 50.000% | 114.36 | 114.36 | No |
| Always Reroute | 48.67 | 0.000 | 2.315% | 0 | 5.065 | 7.222% | 54.23 | 54.23 | Yes |
| Always Request | 43.21 | 1.000 | 6.936% | 0 | 4.898 | 27.500% | 89.86 | 89.86 | No |
| Fixed Recovery | 39.22 | 0.222 | 0.454% | 0 | 3.712 | 1.432% | 46.97 | 46.97 | Yes |
| Prior-only Recovery | 39.22 | 0.222 | 0.454% | 0 | 3.712 | 1.432% | 46.97 | 46.97 | Yes |
| CARE | 35.74 | 0.128 | 0.398% | 1 | 3.477 | 1.258% | 40.53 | 41.53 | Yes |
| Bayesian Recovery | 34.51 | 0.133 | 0.668% | 1 | 3.471 | 1.625% | 40.11 | 41.11 | Yes |
| Category Oracle | 33.52 | 0.111 | 0.376% | 0 | 3.391 | 1.192% | 37.76 | 37.76 | Privileged |

## Summary across the 20 environment conditions

Counts compare CARE with Fixed Recovery. Frontier membership compares all seven ordinary policies.

| Accuracy | Conditions | Lower delay | Fewer requests | Lower unresolved | CARE on 4D frontier |
| --- | --- | --- | --- | --- | --- |
| 70% | 20 | 11 | 7 | 4 | 14 |
| 90% | 20 | 14 | 7 | 6 | 14 |

The three matched-slack conditions share a 60 s recovery budget and a 10 s reroute window. The selected timers and raw outcomes match at all three original route lengths. Normalized delay varies with the original travel time.

## Deadline contrast on the 180 s route with a +50 s detour

| Deadline (s) | Accuracy | Policy | Delay (s) | Requests | Unresolved | Observations |
| --- | --- | --- | --- | --- | --- | --- |
| 200 | 70% | Fixed Recovery | 16.83 | 0.667 | 66.667% | 0 |
| 200 | 70% | CARE | 16.42 | 0.433 | 59.583% | 1 |
| 200 | 70% | Bayesian Recovery | 16.00 | 0.667 | 52.500% | 1 |
| 200 | 90% | Fixed Recovery | 16.83 | 0.667 | 66.667% | 0 |
| 200 | 90% | CARE | 16.38 | 0.367 | 58.750% | 1 |
| 200 | 90% | Bayesian Recovery | 15.92 | 0.667 | 50.833% | 1 |
| 240 | 70% | Fixed Recovery | 50.00 | 0.000 | 0.000% | 0 |
| 240 | 70% | CARE | 47.27 | 0.000 | 0.000% | 1 |
| 240 | 70% | Bayesian Recovery | 47.27 | 0.000 | 0.000% | 1 |
| 240 | 90% | Fixed Recovery | 50.00 | 0.000 | 0.000% | 0 |
| 240 | 90% | CARE | 45.53 | 0.000 | 0.000% | 1 |
| 240 | 90% | Bayesian Recovery | 38.15 | 0.033 | 1.625% | 1 |

## Detour scan with a 120 s original route and 240 s deadline

| Extra detour (s) | Eligible reroute | CARE Short-like plan | CARE − Fixed delay, 70% (s) | CARE − Fixed delay, 90% (s) | CARE unresolved, 70% | CARE unresolved, 90% |
| --- | --- | --- | --- | --- | --- | --- |
| 5 | Yes | Reroute at 0 s | +0.00 | +0.00 | 0.000% | 0.000% |
| 10 | Yes | Reroute at 0 s | +0.00 | +0.00 | 0.000% | 0.000% |
| 11 | Yes | Reroute at 20 s | +1.88 | +0.52 | 0.000% | 0.000% |
| 20 | Yes | Reroute at 20 s | -0.22 | -2.18 | 0.000% | 0.000% |
| 32 | Yes | Reroute at 20 s | -3.02 | -5.78 | 0.000% | 0.000% |
| 40 | Yes | Reroute at 20 s | -4.88 | -8.18 | 0.000% | 0.000% |
| 50 | Yes | Reroute at 20 s | -7.22 | -11.18 | 0.000% | 0.000% |
| 60 | Yes | Reroute at 20 s | -9.55 | -14.18 | 0.000% | 0.000% |
| 61 | No | Request at 20 s | +0.25 | -0.82 | 11.319% | 10.255% |
| 70 | No | Request at 20 s | +0.25 | -0.82 | 11.319% | 10.255% |

## Figures and data

- [Overall metrics](figure_1_overall_metrics.pdf)
- [Environmental sensitivity](figure_2_environment_sensitivity.pdf)
- [Detour scan and plan switches](figure_3_detour_scan.pdf)
- [Overall CSV](overall.csv), [all condition metrics](metrics.csv), [branch schedules](schedules.csv) and [validation](validation.json)
- [OSCAR v3 Appendix B.7](https://arxiv.org/html/2606.00990v3) motivated reporting outcomes across different route conditions.
