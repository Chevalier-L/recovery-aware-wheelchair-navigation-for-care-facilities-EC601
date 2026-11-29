# EC601 final scientific freeze

**Frozen on November 28, 2026.** Evidence is complete for the approved synthetic single-blockage research scope.

## Final results

The reference suite compares eight strategies over six equally weighted routes at 70% and 90% observation accuracy. The approved environmental suite contains 20 conditions and the detour sweep contains 10 points. Both suites are retained byte-for-byte. The saved-data audit checks 576 policy rows, 1,008 information branches, 16 overall rows, and 74 Pareto groups. Its largest comparison discrepancy is 2.84e-14.

The caregiver sweep uses the over-cap detour route with a 240 s deadline, success probabilities 0.70, 0.90 and 1.00, and multipliers 0.5, 1.0 and 1.5 on continuous response-time bounds before discretization. The nominal 0.90 × 1.0 cell is read from the saved final protocol. The remaining eight cells were evaluated by exact expectation for the same nominal policy timers. The 252 branch-level risk values agree with an independent survival-product expression. CARE and Bayesian Recovery share the same nominal schedules on this route at both accuracies and therefore tie across the sweep.

At 70% accuracy, CARE uses 0.183 fewer requests per episode than Fixed Recovery in every cell. It has slightly higher delay in all nine cells and equal or lower unresolved probability. At 90%, CARE uses 0.283 fewer requests, cuts delay by 0.22–1.58 s and has equal or lower unresolved probability across the nine cells. CARE uses one attempted observation per episode. These conclusions coexist with the low-cost-detour and tight-deadline exceptions in the broader final suite.

The timing check measures a single warm Python call from available route facts and a Short-like label. On the two tested routes, median Fixed Recovery times are 2.71–3.07 µs, CARE times are 3.52–4.50 µs, and Bayesian Recovery times are 4.55–20.20 ms. The Bayesian measurement includes an uncached schedule optimization. The values are local measurements of decision computation.

## Evidence and reproduction

- [Eight-strategy tables and environmental results](../final_evaluation_exact/artifacts/RESULTS.md) · [Original reproduction instructions](../final_evaluation_exact/README.md)
- [Caregiver metrics](caregiver/metrics.csv) · [Conditional branches](caregiver/branches.csv) · [Caregiver protocol and validation](caregiver/manifest.json)
- [Timing summary](timing/summary.csv) · [Raw timing samples](timing/samples.csv) · [Timing scope](timing/method.json)
- [Saved-evidence verification](saved_validation.json) · [Figure index and English captions](FIGURES.md) · [Limitations](LIMITATIONS.md)
- [SHA-256 inventory](SHA256SUMS)

From the repository root, activate the prepared environment and run:

```bash
source .venv/bin/activate
sha256sum -c results/final_scientific_freeze/SHA256SUMS
python -B results/final_scientific_freeze/validate_saved.py
```

The inventory and saved-data validator only read evidence. For an independent regeneration of the latest caregiver result and the perception figure:

```bash
ec601_freeze_replay=$(mktemp -d /tmp/ec601-freeze-replay-XXXXXX)
export MPLCONFIGDIR="$ec601_freeze_replay/mpl"
python -B results/final_scientific_freeze/run_caregiver_sensitivity.py --output "$ec601_freeze_replay/caregiver"
python -B results/final_scientific_freeze/plot_perception.py --output "$ec601_freeze_replay/perception"
```

An optional timing check can write to `"$ec601_freeze_replay/timing"` using `benchmark_decisions.py --output`. Repeat timings can vary. Earlier numerical experiments are preserved in their original directories. The freeze is a recorded result and source inventory.
