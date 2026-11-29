# Recovery-Aware Wheelchair Navigation for Care Facilities

EC601 investigates how an indoor wheelchair navigation system could respond to
a blocked route in a care facility. The prototype compares point-to-point
routes on a known single-floor map and studies when to wait, take an accessible
detour, or request caregiver assistance. The work includes a Streamlit
demonstration, synthetic recovery research, and a separate ROS 2/Nav2
software-in-the-loop implementation.

[Online Streamlit demo](https://ec601-care-demo.streamlit.app/) ·
[Streamlit deployment repository](https://github.com/Chevalier-L/ec601-care-demo)

## System and CARE

1. **Accessible route planning.** A NetworkX graph supports shortest-distance,
   accessibility-constrained, and profile-weighted routing. Missing
   accessibility evidence stays explicit, including when feasibility is
   indeterminate.
2. **Offline research.** The exact evaluator uses category-conditioned
   blockage-duration distributions, a caregiver response model, and modeled
   observation errors to compare expected recovery outcomes.
3. **Online CARE.** Category-Aware Recovery with Escalation uses a fixed rule
   over the modeled Short, Medium, Long, or Unknown label, detour feasibility,
   and the deadline. It uses no online probability optimization.
   - With an admissible detour inside the 60 s extra-time cap and deadline,
     CARE normally reroutes at onset. For a Short label and a detour costing
     more than 10 s extra, it waits up to 20 s and can reroute at the latest
     feasible time among 0, 10, and 20 s if still blocked.
   - Without an eligible detour, the Short, Medium, and Long request timers are
     20, 90, and 0 s. CARE schedules the request only when the remaining trip
     could still fit after that timer. Earlier clearance can avoid the action.
   - Unknown uses Fixed Recovery, which reroutes immediately when eligible or
     requests at 20 s if the blockage persists, subject to normal episode
     termination.
4. **Demonstration.** Streamlit compares routes, replays matched synthetic
   blockage episodes, and explores saved results. The ROS packages exercise
   simulated motion, protection, and recovery execution on a separate metric
   map.

![CARE decision flow for the EC601 poster](media/poster/care_decision_flow_compact.png)

[CARE implementation](src/wheelchair_navigation/recovery_experiment.py) ·
[Detailed flowchart](media/poster/care_decision_flow.pdf) ·
[Routing data and provenance](docs/data_dictionary.md)

## Main research results

Eight strategies share six equally weighted route conditions and a single
modeled blockage. CARE and Bayesian Recovery receive one matched modeled
observation each at 70% or 90% accuracy. The Category Oracle has privileged
access to the true category. All ordinary policies share the detour constraints
and deadlines. Always Reroute waits for natural clearance if its detour is
ineligible.

| Strategy at 90% label accuracy | Delay (s) | Requests / episode | Unresolved | Observations / episode |
| --- | ---: | ---: | ---: | ---: |
| Always Wait | 72.36 | 0.000 | 17.500% | 0 |
| Always Reroute | 48.67 | 0.000 | 2.315% | 0 |
| Always Request | 43.21 | 1.000 | 6.936% | 0 |
| Fixed Recovery | 39.22 | 0.222 | 0.454% | 0 |
| Prior-only Recovery | 39.22 | 0.222 | 0.454% | 0 |
| CARE | 35.74 | 0.128 | 0.398% | 1 |
| Bayesian Recovery | 34.51 | 0.133 | 0.668% | 1 |
| Category Oracle (privileged) | 33.52 | 0.111 | 0.376% | 0 |

At 90%, CARE improves all three execution outcomes relative to Fixed Recovery
and uses one additional observation. Bayesian Recovery has lower delay than
CARE at the cost of more assistance requests and a higher unresolved rate.
Both belong to the four-metric Pareto frontier on this aggregate. They tie on
the 70% reference aggregate. The 20 environmental conditions, 10 detour scan
points and nine modeled caregiver settings show that results depend on route
and response conditions. Label error direction and duration overlap also affect
the value of observations. Reference-score rankings depend on the assumed
request and unresolved penalties.

![Independent 90% recovery outcomes across six routes](media/poster/overall_metrics_90.png)

- [Complete English results and CSV files](results/final_evaluation_exact/artifacts/RESULTS.md)
- [Detour and deadline boundaries](media/poster/detour_scan_90.pdf) · [Observation error and overlap](media/poster/perception_limits_90.pdf)
- [Caregiver response matrix](results/final_scientific_freeze/caregiver/caregiver_sensitivity.pdf) · [Scientific freeze, captions, and timing](results/final_scientific_freeze/FREEZE.md)

## Install, launch and reproduce

Use a source checkout and Python 3.12 or later. Python 3.14 matches the frozen
environment. The checkout supplies the maps and saved results.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m streamlit run src/wheelchair_navigation/streamlit_app.py
```

Open [the local Streamlit app](http://localhost:8501). Choose **Navigation**,
**Recovery Demo**, or **Research Results** in the sidebar. The hosted demo
prompts anonymous visitors to sign in with an authorized Streamlit account.

Use the release inventory for this checkout. Its only difference from the local
scientific inventory is the checksum for Phase 1/2 configuration metadata,
where the recorded executable path is generalized to `python`. Source code,
scientific inputs, results, and figures retain their freeze checksums.

```bash
python -m pytest
sha256sum -c results/final_scientific_freeze/SHA256SUMS.release
python -B results/final_scientific_freeze/validate_saved.py
```

To independently reproduce the exact evaluation, write into a fresh output
directory. The saved-evidence command above is sufficient for checking the
included results.

```bash
ec601_replay_dir=$(mktemp -d)
MPLCONFIGDIR="$ec601_replay_dir/mpl" python -B results/final_evaluation_exact/run_evaluation.py \
  --output "$ec601_replay_dir/artifacts"
```

[Exact protocol and full reproduction instructions](results/final_evaluation_exact/README.md) ·
[Caregiver and perception reproduction](results/final_scientific_freeze/FREEZE.md#evidence-and-reproduction)

## ROS 2/Nav2 software-in-the-loop validation

The two ROS workspaces contain F1 communication and policy-bridge packages,
the F2 Nav2 Loopback motion and obstacle-protection packages, and an F3
recovery execution package. ROS 2 Lyrical and Nav2 1.5.2 drove a simulated
metric fixture. F1 exercised mock interfaces. F2 exercised straight and
turning paths, cancellation and protective stopping with injected obstacle
observations.

The documented F3 presentation run used **Fixed Recovery**. It canceled the
original goal before submitting the replacement and arrived in 57.450
simulation seconds, with at most one active goal and zero forbidden-footprint
entries in sampled telemetry. The presentation run used a separate staged
goal-handling repair and graphical launcher. The ROS sources here provide
the headless research harness. Replays in Streamlit, exact expectations in
the numerical evaluator, and F3 software-in-the-loop results are different
forms of evidence. Physical wheelchair validation remains future work.

[ROS workspace setup and reproduction](ros2_f2_loopback_ws/README.md)

## Limitations & future work

Duration classes, observation accuracy, and caregiver response distributions
are synthetic. The reference study models a single blockage and one assistance
request at most. Delay is censored at the deadline, so it should be read
alongside unresolved probability. The tested maps, fault cases, and request
counts do not establish facility-wide coverage, clinical outcomes, staff
workload, physical braking or safe operation. Future work includes real
perception and caregiver-response measurements, multi-blockage scenarios,
hardware and resident-override validation, and user studies.

[Full scientific limitations](results/final_scientific_freeze/LIMITATIONS.md)

## Map attribution

The included Clinic YAML is the Open-RMF simulated Clinic map from revision
`51c6463a0a14b7612c967bb9d5aa450231def8d4`, distributed under Apache 2.0.
EC601 selected and converted L1 topology to a JSON graph and supplied a
separate synthetic accessibility overlay. The synthetic assisted-care map
and the ROS metric map are EC601 fixtures.

[Open-RMF source](https://github.com/open-rmf/rmf_demos/blob/51c6463a0a14b7612c967bb9d5aa450231def8d4/rmf_demos_maps/maps/clinic/clinic.building.yaml) ·
[Apache 2.0 license for the imported map](data/external/open_rmf_clinic/LICENSE)
