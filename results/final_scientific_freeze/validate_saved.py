"""Independently verify the saved final protocol and perception checks without evaluating an episode."""
import argparse
import csv
from collections import defaultdict
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FINAL = ROOT / "results/final_evaluation_exact/artifacts"
D4 = ROOT / "results/observation_stage_d4_exact"
PHASE = ROOT / "results/observation_phase_1_2_exact"
KEYS = ("expected_delay_s", "expected_requests", "unresolved_probability", "observations")
ORACLE = "Category Oracle"
EPS = 1e-9


def read(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_sums(checklist, base):
    count = 0
    for line in checklist.read_text().splitlines():
        if not line.strip():
            continue
        want, relative = line.split(maxsplit=1)
        require(sha256((base / relative).read_bytes()).hexdigest() == want, f"Digest mismatch: {relative}")
        count += 1
    return count


def group(rows, *fields):
    by = defaultdict(list)
    for row in rows:
        by[tuple(row[field] for field in fields)].append(row)
    return by


def frontier(vectors, dimensions):
    ordinary = {p: v[:dimensions] for p, v in vectors.items() if p != ORACLE}
    return {
        policy: [other for other, candidate in ordinary.items()
                 if all(c <= t + EPS for c, t in zip(candidate, target, strict=True))
                 and any(c < t - EPS for c, t in zip(candidate, target, strict=True))]
        for policy, target in ordinary.items()
    }


def audit_frontier(rows):
    vectors = {r["policy"]: tuple(float(r[m]) for m in KEYS) for r in rows}
    for dims in (3, 4):
        expected = frontier(vectors, dims)
        for row in rows:
            policy = row["policy"]
            privileged = policy == ORACLE
            dominators = expected.get(policy, [])
            require(row["privileged"] == str(privileged)
                    and row[f"pareto_{dims}d"] == ("" if privileged else str(not dominators))
                    and row[f"dominated_by_{dims}d"] == " | ".join(dominators),
                    f"Incorrect {dims}D frontier: {policy}")


def near(a, b):
    return isclose(float(a), float(b), abs_tol=EPS, rel_tol=0)


def audit_saved():
    d4_count = check_sums(D4 / "checksums.sha256", ROOT)
    final_count = check_sums(FINAL / "SHA256SUMS", FINAL)
    statistical = ROOT / "results/policy_d_statistical_batch5"
    statistical_count = check_sums(statistical / "checksums.sha256", statistical)
    key = ("group", "case_id", "accuracy_pct")
    cases = group(read(FINAL / "metrics.csv"), *key)
    branches = group(read(FINAL / "schedules.csv"), *key, "policy")
    overall = group(read(FINAL / "overall.csv"), "accuracy_pct")
    require(len(cases) == 72 and len(branches) == 576 and len(overall) == 2, "Saved result coverage")
    expected_groups = {"frozen_reference": 12, "environment": 40, "detour_scan": 20}
    require(all(sum(k[0] == label for k in cases) == n for label, n in expected_groups.items()),
            "Suite sizes differ from the approved run")
    policies = {"Always Wait", "Always Reroute", "Always Request", "Fixed Recovery",
                "Prior-only Recovery", "CARE", "Bayesian Recovery", ORACLE}
    max_error = 0.0
    def compare(a, b, name):
        nonlocal max_error
        max_error = max(max_error, abs(float(a) - float(b)))
        require(near(a, b), name)

    for case, rows in cases.items():
        require(len(rows) == 8 and {r["policy"] for r in rows} == policies, f"Missing or duplicate policy: {case}")
        t0, deadline, alt = (float(rows[0]["original_s"]), float(rows[0]["deadline_s"]),
                             float(rows[0]["alternative_s"] or "inf"))
        eligible = rows[0]["alternative_status"] == "admissible" and alt - t0 <= 60 and alt <= deadline
        for row in rows:
            p = row["policy"]
            b = branches[(*case, p)]
            observes = p in ("CARE", "Bayesian Recovery")
            require(len(b) == (3 if observes or p == ORACLE else 1)
                    and near(fsum(float(x["branch_probability"]) for x in b), 1), f"Branch weights: {case} {p}")
            require(row["reroute_feasible"] == str(eligible) and int(row["observations"]) == int(observes),
                    f"Reroute or information budget: {case} {p}")
            for branch in b:
                h, r = (float(branch[metric] or "inf") for metric in ("help_at_s", "reroute_at_s"))
                require(all(t == float("inf") or 0 <= t < deadline and t % 10 == 0 for t in (h, r)),
                        f"Timer out of grid: {case} {p}")
                require(r == float("inf") or eligible and r + alt <= deadline and (h < r or h == float("inf")),
                        f"Ineligible reroute or timer order: {case} {p}")
            fixed_timers = {"Always Wait": ("", ""), "Always Reroute": ("", "0" if eligible else ""),
                            "Always Request": ("0", ""), "Fixed Recovery": ("", "0") if eligible else ("20", "")}
            if p in fixed_timers:
                require((b[0]["help_at_s"], b[0]["reroute_at_s"]) == fixed_timers[p], f"Baseline action: {case} {p}")
            for metric in (*KEYS[:3], "reroute_probability"):
                compare(row[metric], fsum(float(x[metric]) * float(x["branch_probability"]) for x in b),
                        f"Branch aggregation: {case} {p} {metric}")
            delay, requests, risk, obs = (float(row[k]) for k in KEYS)
            compare(row["normalized_delay"], delay / t0, "Normalized delay")
            compare(row["reference_j"], delay + 30 * requests + 240 * risk, "Reference J")
            compare(row["reference_j_with_observation"], delay + 30 * requests + 240 * risk + obs,
                    "Observation charge")
        audit_frontier(rows)

    for (accuracy,), rows in overall.items():
        audit_frontier(rows)
        for row in rows:
            sample = [r for k, rr in cases.items() if k[0] == "frozen_reference" and k[2] == accuracy
                      for r in rr if r["policy"] == row["policy"]]
            require(len(sample) == int(row["routes"]) == 6, "Overall requires six equal route weights")
            for k in (*KEYS, "normalized_delay", "reference_j", "reference_j_with_observation"):
                compare(row[k], fsum(float(r[k]) for r in sample) / 6, f"Overall weighting: {k}")
            compare(row["worst_route_unresolved_probability"],
                    max(float(r["unresolved_probability"]) for r in sample), "Worst-route risk")

    frozen = {(r["context"], r["condition"], r["policy"]): r for r in read(D4 / "metrics.csv")}
    mapping = {"Fixed Recovery": "C20_REFERENCE", "CARE": "OBSERVATION_RULE",
               "Bayesian Recovery": "OBSERVATION_BAYES_D", "Prior-only Recovery": "GLOBAL_PRIOR_D",
               ORACLE: "TRUE_CATEGORY_ORACLE"}
    fields = {"expected_delay_s": "expected_delay", "expected_requests": "expected_requests",
              "unresolved_probability": "unresolved_probability", "observations": "acquisition_attempts",
              "reroute_probability": "reroute_probability", "reference_j": "objective",
              "reference_j_with_observation": "J_cost_1"}
    overlap_checks = 0
    for (suite, context, acc), rows in cases.items():
        if suite != "frozen_reference":
            continue
        for row in rows:
            if row["policy"] not in mapping:
                continue
            d4 = frozen[context, "primary_70" if acc == "70" else "secondary_90", mapping[row["policy"]]]
            for metric, original in fields.items():
                compare(row[metric], d4[original], f"D4 overlap: {context} {metric}")
            overlap_checks += 1
    phase1 = group((r for r in read(PHASE / "phase1_aggregate.csv")
                    if r["row_kind"] == "level" and r["policy"] == "OBSERVATION_RULE"), "context")
    for (context,), rows in phase1.items():
        by_channel = {r["channel"]: r for r in rows}
        for k in ("expected_delay", "expected_requests", "unresolved_probability", "objective"):
            compare(by_channel["Q_symmetric"][k],
                    (float(by_channel["Q_plus"][k]) + float(by_channel["Q_minus"][k])) / 2,
                    f"Symmetric channel reconstruction: {context}")
    phase2 = group((r for r in read(PHASE / "phase2_overlap.csv") if r["row_kind"] == "level"),
                   "scenario", "policy", "accuracy")
    phase2_checks = 0
    for (scenario, policy, accuracy), rows in phase2.items():
        condition = "primary_70" if float(accuracy) == .7 else "secondary_90"
        base = frozen[scenario, condition, policy]
        for row in rows:
            if row["duration_condition"] == "original" or policy == "C20_REFERENCE":
                for k in ("expected_delay", "expected_requests", "unresolved_probability", "objective"):
                    compare(row[k], base[k], f"Phase 2 reference: {scenario}, {policy}")
                phase2_checks += 1
    return dict(status="PASS", numerical_replays=0, final_case_accuracy_groups=len(cases),
                final_policy_rows=sum(map(len, cases.values())), final_branch_rows=sum(map(len, branches.values())),
                reference_overall_rows=sum(map(len, overall.values())), pareto_groups=len(cases)+len(overall),
                d4_metric_overlap_rows=overlap_checks, phase1_reconstruction_contexts=len(phase1),
                phase2_reference_rows=phase2_checks, largest_absolute_discrepancy=max_error,
                checksum_entries={"D4": d4_count, "final_evaluation": final_count, "statistical_batch5": statistical_count})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(audit_saved(), indent=2) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as f:
            f.write(result)
    print(result, end="")


if __name__ == "__main__":
    main()
