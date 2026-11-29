# EC601 final exact evaluation

[English results](artifacts/RESULTS.md) · [Validation](artifacts/validation.json) · [Input manifest](artifacts/manifest.json)

The overall table averages the six frozen reference routes equally. The environment matrix covers 18 factorial conditions and two additional matched-slack conditions. The detour scan uses a 120 s original route and a 240 s deadline. Some input combinations appear in more than one group. The runner reuses exact evaluations for identical inputs and keeps the group rows for plotting.

The evaluation uses the existing two-timer evaluator and strategy selectors. Always Reroute waits for natural clearance when rerouting is infeasible. All non-privileged strategies share the route information and feasibility rules. CARE and Bayesian Recovery receive one matched 70% or 90% label per episode. Category Oracle is a privileged information reference. The saved outputs describe synthetic single-blockage expectations.

## Reproduce

From the repository root in the prepared environment:

```bash
source .venv/bin/activate
ec601_replay_dir=$(mktemp -d /tmp/ec601-final-replay-XXXXXX)
MPLCONFIGDIR="$ec601_replay_dir/mpl" python -B results/final_evaluation_exact/run_evaluation.py \
  --output "$ec601_replay_dir/artifacts"
diff -qr results/final_evaluation_exact/artifacts "$ec601_replay_dir/artifacts"
(cd "$ec601_replay_dir/artifacts" && sha256sum -c SHA256SUMS)
```

The runner requires a new output path inside this evaluation folder or outside the repository. It verifies frozen inputs before and after evaluation. The `manifest.json` records source digests and package versions. Numerical tables can be compared independently of rendering if a different Matplotlib environment changes image bytes.

Run the focused protocol tests with:

```bash
python -B results/final_evaluation_exact/test_protocol.py
```

## Output columns

- `metrics.csv` contains all three comparison groups, both accuracy settings, all policies, normalized delay and the two reference scores.
- `overall.csv` contains the six-route means and worst-route unresolved probabilities.
- `schedules.csv` records each information branch, plan timers and conditional metrics. An empty timer disables that action.
- Three Poster figures are provided as PDF and PNG. The environment heatmap shows the primary 70% comparison. The CSV includes both accuracy settings.

`normalized_delay` is deadline-censored delay divided by original route travel time. `reference_j` is delay + 30 × requests + 240 × unresolved probability. `reference_j_with_observation` adds one per attempted observation. Pareto fields refer to ordinary strategies at a fixed case and accuracy, or to the six-route average in the overall table. The three-dimensional comparison uses execution outcomes. The four-dimensional comparison also counts observation attempts.
