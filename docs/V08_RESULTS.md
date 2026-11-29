# EC601 V0.8 — Experimental Results & Analysis

## A. Research Question

How do simple recovery strategies trade off resident delay, caregiver assistance requests, and unresolved episodes under different indoor wheelchair blockage conditions?

## B. Experimental Setup

Sources are the executed [summary.csv](../results/v08_pilot/summary.csv), [episodes.csv](../results/v08_pilot/episodes.csv), and authoritative [manifest.json](../results/v08_pilot/manifest.json), not the hand-calculated examples in [V08_DESIGN.md](V08_DESIGN.md).

The pilot contains **1,350 paired episodes**, **4,050 policy outcomes**, and **81 comparison rows**: three strata × nine parameter combinations × 50 episodes, each evaluated by A/B/C. Step 3B previously reported **77 focused tests passing** and a replay reproducing both CSVs byte-for-byte; neither was rerun here. Read-only analysis reconciled all summary rows with episode records, verified A/B/C pairing, and confirmed the source/map hashes.

### Policies and pairing

| Policy | Behavior on persistent blockage |
| --- | --- |
| **A — Immediate Assistance** | Send one actionable assistance request immediately. |
| **B — Fixed-Delay Assistance** | Wait up to 30 s; request assistance if the blockage persists. |
| **C — Reroute-First Recovery** | Exclude the blocked edge on a graph copy and find the shortest admissible alternative using the same profile. Accept an extra travel time of at most 60 s; otherwise follow B with its timer measured from blockage onset. |

All policies immediately notify the resident; this is not an assistance request. Each episode's natural duration `D`, intervention delay `R`, and latent intervention outcome are drawn once and shared by A/B/C, without revealing future events to policy decisions. Cells and strata use different draws; pairing is within episodes, not across cells.

A request remains counted even if natural clearance later resolves the blockage. Intervention failure does not prevent natural clearance. Accepted reroutes do not switch back after clearance.

### Synthetic settings

All settings below are assumptions, not measured resident preferences, wheelchair performance, or caregiver-response data.

| Setting | Pilot value |
| --- | --- |
| Natural-duration means | 10, 60, 180 s |
| Intervention-delay means | 15, 60, 180 s |
| Distributions | Independent `Uniform(0.5 × mean, 1.5 × mean)` for D and R |
| Fixed waiting threshold / accepted extra reroute time | 30 s / 60 s |
| Constant travel speed | 0.5 m/s |
| Intervention failure probability | 0.10; one latent success/failure outcome per episode |
| Episodes per stratum and D × R cell / seed | 50 / 60108 |
| Recovery checks / planning time | Every 1 s / zero simulated time |
| Common episode deadline | **H = 240 s**, measured from blockage onset |

Nonaligned recovery events round up to the next check; travel remains continuous. Natural clearance precedes simultaneous request decisions. Arrival exactly at H is completed. H was fixed before sampling: the longest original baseline is 8.374119 s, leaving at least 231.625881 s for recovery. Durations can reach 270 s, permitting censoring.

### Verified routes and accessibility assumptions

All cases use the existing **balanced** profile and unchanged topology. The original suffix starts immediately before its blocked first edge and remains the unobstructed baseline.

| Stratum / scenario ID | Map and current node → destination | Original / alternative length (m) | Extra travel time |
| --- | --- | --- | --- |
| Acceptable / `acceptable_reroute` | Assisted-care map: `main_junction → nurse_station` | 3.00 / 19.00 | 32.00 s; accepted |
| Over limit / `over_limit_reroute` | Clinic with existing synthetic overlay: `L1_v399 → L1_v401` | 4.187059 / 81.722901 | 155.071682 s; rejected |
| Unavailable / `no_alternative` | Assisted-care map: `main_junction → accessible_bathroom` | 3.00 / none admissible | Fall back to B |

Exact routes, paths, profile parameters, and hashes are in the manifest. Clinic geometry is external simulation data with synthetic accessibility annotations. Existing constraints exclude unknown wheelchair availability; other eligible unknown attributes follow `allow_with_penalty`. “Unavailable” means no model-admissible alternative, not proven physical inaccessibility.

### Evaluation metrics

1. **Mean deadline-censored resident delay:** mean of `max(0, min(t_arrival, H) - L_original/v)`, substituting H for unresolved arrival times. Unresolved episodes remain in the mean. Generalized route cost is not seconds.
2. **Mean actionable assistance requests per episode:** excludes resident status notifications; no retries are modeled.
3. **Unresolved episode rate:** destination not reached by H / all started episodes. CSV rates are proportions; tables below use percentages.

These metrics are reported separately, without a weighted total score.

## C. Results

All **81** rows of the [complete comparison table](../results/v08_pilot/summary.csv) are covered below through full delay grids, request patterns, and unresolved rates. Values are rounded only for presentation.

### Overall comparison within each stratum

Each row pools 450 episodes across nine equally sized cells. This artificial mixture does not represent facility conditions; cell-level comparisons remain essential.

| Stratum | Policy | Mean delay (s) | Mean requests/episode | Unresolved count / 450 | Unresolved rate |
| --- | --- | ---: | ---: | ---: | ---: |
| Acceptable | A | 46.16 | 1.000 | 3 | 0.67% |
| Acceptable | B | 56.95 | 0.667 | 5 | 1.11% |
| Acceptable | C | 32.00 | 0.000 | 0 | 0.00% |
| Over limit | A | 46.92 | 1.000 | 4 | 0.89% |
| Over limit | B | 57.91 | 0.667 | 6 | 1.33% |
| Over limit | C | 57.91 | 0.667 | 6 | 1.33% |
| Unavailable | A | 46.43 | 1.000 | 4 | 0.89% |
| Unavailable | B | 57.88 | 0.667 | 6 | 1.33% |
| Unavailable | C | 57.88 | 0.667 | 6 | 1.33% |

### Mean deadline-censored delay across the D × R grid

Each entry is the mean of 50 policy outcomes, including any censored values; D and R columns denote distribution means in seconds.

**Acceptable reroute**

| D mean | R mean | A delay (s) | B delay (s) | C delay (s) |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 15 | 10.54 | 10.94 | 32.00 |
| 10 | 60 | 10.08 | 10.08 | 32.00 |
| 10 | 180 | 10.84 | 10.84 | 32.00 |
| 60 | 15 | 21.98 | 45.22 | 32.00 |
| 60 | 60 | 50.40 | 58.18 | 32.00 |
| 60 | 180 | 62.44 | 62.44 | 32.00 |
| 180 | 15 | 30.80 | 58.40 | 32.00 |
| 180 | 60 | 73.86 | 100.94 | 32.00 |
| 180 | 180 | 144.48 | 155.50 | 32.00 |

**Over-limit reroute**

| D mean | R mean | A delay (s) | B delay (s) | C delay (s) |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 15 | 9.82 | 10.24 | 10.24 |
| 10 | 60 | 10.46 | 10.46 | 10.46 |
| 10 | 180 | 10.74 | 10.74 | 10.74 |
| 60 | 15 | 24.12 | 47.50 | 47.50 |
| 60 | 60 | 50.44 | 59.72 | 59.72 |
| 60 | 180 | 66.84 | 66.84 | 66.84 |
| 180 | 15 | 24.20 | 52.40 | 52.40 |
| 180 | 60 | 67.31 | 94.25 | 94.25 |
| 180 | 180 | 158.36 | 169.06 | 169.06 |

**No admissible alternative**

| D mean | R mean | A delay (s) | B delay (s) | C delay (s) |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 15 | 10.82 | 11.22 | 11.22 |
| 10 | 60 | 11.42 | 11.42 | 11.42 |
| 10 | 180 | 10.82 | 10.82 | 10.82 |
| 60 | 15 | 16.54 | 43.20 | 43.20 |
| 60 | 60 | 50.66 | 58.78 | 58.78 |
| 60 | 180 | 63.62 | 63.62 | 63.62 |
| 180 | 15 | 32.50 | 58.90 | 58.90 |
| 180 | 60 | 73.64 | 101.20 | 101.20 |
| 180 | 180 | 147.88 | 161.76 | 161.76 |

### Mean actionable assistance requests

The following pattern holds at **every R mean** in each stratum; values are requests per episode.

| D mean | A, all strata | B, all strata | C, acceptable | C, over limit or unavailable |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 1.00 | 0.00 | 0.00 | 0.00 |
| 60 | 1.00 | 1.00 | 0.00 | 1.00 |
| 180 | 1.00 | 1.00 | 0.00 | 1.00 |

### Unresolved episode rates

All policies have **0% unresolved** in every D-mean 10 or 60 cell. At D mean 180, the complete results are:

| Stratum | R mean (s) | A | B | C |
| --- | ---: | ---: | ---: | ---: |
| Acceptable | 15 | 2% | 2% | 0% |
| Acceptable | 60 | 0% | 0% | 0% |
| Acceptable | 180 | 4% | 8% | 0% |
| Over limit | 15 | 0% | 0% | 0% |
| Over limit | 60 | 2% | 2% | 2% |
| Over limit | 180 | 6% | 10% | 10% |
| Unavailable | 15 | 2% | 2% | 2% |
| Unavailable | 60 | 4% | 4% | 4% |
| Unavailable | 180 | 2% | 6% | 6% |

### Existing sensitivity plots

- [Mean deadline-censored delay](../results/v08_pilot/delay.png)
- [Mean actionable assistance requests](../results/v08_pilot/requests.png)
- [Unresolved episode rate](../results/v08_pilot/unresolved.png)

Heatmap rows are D means and columns are R means. Some leftmost axis labels are clipped in the requests and unresolved PNGs; use the tables or other panels for these values. Images were inspected and left unchanged.

## D. Key Findings

Numbers below are saved observations; explanations follow model assumptions, not measured facility behavior.

1. **B beats C for short blockages.** At D mean 10 in the acceptable case, B averages 10.08–10.94 s versus C's 32 s, with zero requests and unresolved episodes for both. D is bounded by 5–15 s, below T = 30 s; C instead commits to its detour.

2. **Fast intervention can favor A.** At D mean 60 / R mean 15 in the acceptable case, delays are A 21.98 s, B 45.22 s, C 32 s; A sends one request versus C's zero. At 180 / 15, A is also faster on average (30.80 versus 32 s), but has 2% unresolved versus C's 0%. Across all paired records, A's censored delay never exceeds B's: earlier assistance can resolve blockage sooner without preventing natural clearance.

3. **C helps conditionally.** C has lower mean delay than A in four acceptable-reroute cells: D means 60/180 combined with R means 60/180. It also has zero requests and unresolved episodes there. A has lower delay in the other five cells. C's fixed 32 s delay and zero unresolved rate follow structurally from a 38 s alternative trip, a 6 s baseline, no secondary blockage, and H = 240 s; they do not establish real rerouting reliability.

4. **C equals B in fallback outcomes.** Across all 900 over-limit/unavailable episodes, arrival, delay, requests, unresolved status, and selected routes match exactly. C additionally logs its reroute decision. Zero-time planning and an unchanged waiting timer make this expected, not an independent advantage.

5. **Long blockages expose response and deadline effects.** At D mean 180, raising R mean from 15 to 180 increases A's mean delay from 30.80 to 144.48 s (acceptable), 24.20 to 158.36 s (over limit), and 32.50 to 147.88 s (unavailable). Slow assistance increasingly loses its benefit to natural clearance or H. At D mean 10, delay stays near natural-clearance time. Requests depend on the waiting decision, not later intervention outcomes, and are unchanged across R means.

6. **No universal winner.** A trades requests for lower delay; B avoids requests for transient blockage; C avoids assistance and long waits only when its detour is worthwhile. Its favorable pooled acceptable-case result hides five cells with higher delay than A. No strategy is consistently superior across all conditions and metrics.

Unresolved rates are not strictly monotonic: A has 2%, 0%, and 4% across the acceptable D-mean 180 row. Different draws and only 50 episodes per cell permit fluctuations; this does not establish a benefit from slower intervention.

## E. Limitations and Consistency Notes

- **Synthetic events:** Uniform distributions, independence, failure probability, thresholds, and H are assumptions rather than measured care-facility data or resident preferences.
- **One route per stratum:** Three cases and one profile do not establish facility-wide rerouting opportunities. Cross-stratum differences also reflect topology, baselines, and samples.
- **Constant speed:** Travel uses 0.5 m/s without speed changes for surfaces, slopes, doors, turns, or people. Generalized cost is not calibrated travel time.
- **Zero-time planning:** Search and communication delays are omitted, making rejected C decisions cost-free and favoring accepted reroutes.
- **No secondary blockage:** Accepted alternatives remain traversable; repeated disruption and moving obstacles are absent.
- **Simplified assistance:** One outcome/delay replaces delivery, acknowledgement, arrival, and task execution. There are no retries, queues, competing residents, or measured staff workload. Request count is not labor time.
- **Censoring:** H minus baseline is not eventual delay and can compress outcome differences. Read delay alongside unresolved rate. H and failure probability remain fixed; no additional checks on them were run.
- **Small samples:** One unresolved episode changes a cell rate by 2 percentage points; nonzero counts are only one to five. Zero observed failures does not establish zero risk or population generalization.
- **Accessibility and validation:** Model constraints and synthetic annotations do not certify physical safety. No real wheelchair control, obstacle sensing, resident/caregiver study, or clinical validation was conducted.

No numerical inconsistency was found in the saved data/provenance checks. The design header still describes pre-implementation status, and two plots clip axis labels. The header is historical; saved outputs provide the executed evidence. Neither design nor plots were edited.

## F. Conclusion

Waiting avoids requests during transient blockage; immediate assistance can reduce delay with fast intervention; acceptable rerouting avoids requests and long waits at a fixed detour cost. Availability and timing determine the preferable tradeoff. This is an explainable comparison under synthetic assumptions, not algorithmic novelty or real-world wheelchair/caregiver validation.

## G. Reproducibility

The manifest records seed **60108**, Python **3.14.4**, NetworkX **3.7**, settings, routes, draw order, profile values, and source/map hashes. Episode records retain inputs, selected routes, and timestamped events. Reproduction depends on retaining the sampling setup, data, code, and software versions.

From the repository root, the existing command below uses the project environment and a new output directory:

```bash
source .venv/bin/activate
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/ec601-mpl python -m wheelchair_navigation.recovery_experiment --output results/v08_pilot_step4_reproduction
```

The runner refuses existing output directories. **This command was not executed for this report.** No simulation, tests, plot regeneration, installation, staging, commit, or tag change was performed.
