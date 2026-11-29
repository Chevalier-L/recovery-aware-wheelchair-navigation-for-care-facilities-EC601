"""Measure warm single-decision latency with route facts and a label already available."""
import argparse
import csv
import json
from math import ceil, inf
from pathlib import Path
import platform
from statistics import median
from time import get_clock_info, perf_counter_ns

from wheelchair_navigation import policy_d as model
from wheelchair_navigation import recovery_experiment as recovery

from validate_saved import D4, FINAL, HERE, ROOT, check_sums, read, require

ROUTES = ("acceptable_reroute", "over_limit_reroute")
POLICIES = {"Fixed Recovery": recovery.C20_REFERENCE, "CARE": recovery.OBSERVATION_RULE,
            "Bayesian Recovery": recovery.OBSERVATION_BAYES_D}
LABEL = "Short-like"
ACCURACY = .7
WARMUP = 5
TRIALS = 31
CHANNEL = tuple(tuple(ACCURACY if c == r else (1 - ACCURACY) / 2 for c in range(3)) for r in range(3))


def decision(policy, facts):
    selected = recovery.select_observation_recovery(policy, LABEL, **facts, prior=(1 / 3,) * 3,
                                                      assumed_confusion=CHANNEL)
    if policy == recovery.OBSERVATION_BAYES_D:
        answer = model.optimize_schedule(**facts, natural_pmf=selected["natural_pmf"])
        return answer.evaluation.schedule
    return selected["schedule"]


def run():
    check_sums(FINAL / "SHA256SUMS", FINAL)
    check_sums(D4 / "checksums.sha256", ROOT)
    source = json.loads((D4 / "results.json").read_text())
    facts_by_route = {r["id"]: dict(**r["facts"], deadline=240, common_detour_cap=60, decision_interval=10)
                      for r in source["contexts"] if r["id"] in ROUTES}
    saved = {(r["case_id"], r["policy"]): tuple(float(r[k] or "inf") for k in ("help_at_s", "reroute_at_s"))
             for r in read(FINAL / "schedules.csv") if r["group"] == "frozen_reference"
             and r["accuracy_pct"] == "70" and r["case_id"] in ROUTES
             and r["policy"] in POLICIES and r["information"] == ("None" if r["policy"] == "Fixed Recovery" else LABEL)}
    rows, samples = [], []
    for route in ROUTES:
        facts = facts_by_route[route]
        for label, policy in POLICIES.items():
            for _ in range(WARMUP):
                decision(policy, facts)
            times = []
            for trial in range(1, TRIALS + 1):
                start = perf_counter_ns()
                schedule = decision(policy, facts)
                elapsed = perf_counter_ns() - start
                require((schedule.t_help, schedule.t_reroute) == saved[route, label],
                        f"Decision differs from the frozen schedule: {route}, {label}")
                times.append(elapsed)
                samples.append(dict(case_id=route, policy=label, trial=trial, elapsed_ns=elapsed))
            rows.append(dict(case_id=route, policy=label, draws=len(times),
                             median_us=median(times) / 1000, p95_us=sorted(times)[ceil(.95 * len(times)) - 1] / 1000,
                             help_at_s=None if schedule.t_help == inf else schedule.t_help,
                             reroute_at_s=None if schedule.t_reroute == inf else schedule.t_reroute))
    return rows, samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "timing")
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists() or (out.is_relative_to(ROOT) and not out.is_relative_to(HERE)):
        parser.error("Choose a fresh path in this freeze folder or outside the repository.")
    rows, samples = run()
    out.mkdir()
    for name, data in (("summary.csv", rows), ("samples.csv", samples)):
        with (out / name).open("x", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    metadata = dict(python=platform.python_version(), machine=platform.machine(), operating_system=platform.system(),
                    clock="perf_counter_ns", clock_resolution_s=get_clock_info("perf_counter").resolution,
                    label=LABEL, label_accuracy=ACCURACY, warmup_per_pair=WARMUP, trials_per_pair=TRIALS,
                    scope="In-process selector. Bayesian measurement includes posterior and uncached schedule optimization. "
                    "Route search, sensing, I/O, ROS and execution excluded. Timing values vary by host and load.")
    (out / "method.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
