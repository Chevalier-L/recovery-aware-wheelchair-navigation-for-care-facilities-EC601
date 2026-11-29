"""Evaluate the approved single-blockage protocol against the frozen D4 inputs."""

import argparse
import ast
import csv
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
from importlib.metadata import version
from itertools import product
import json
from math import fsum, inf, isclose
from pathlib import Path
import platform

from wheelchair_navigation import policy_d as model
from wheelchair_navigation import recovery_experiment as recovery


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D4 = ROOT / "results/observation_stage_d4_exact"
ACCURACIES = (0.7, 0.9)
SCAN = (5, 10, 11, 20, 32, 40, 50, 60, 61, 70)
PRIOR = (1 / 3,) * 3
LABELS = ("Short-like", "Medium-like", "Long-like")
GRID = 10
CAP = 60
SUCCESS = 0.9
REQUEST_COST = 30
UNRESOLVED_COST = 240
OBSERVATION_COST = 1
EPS = 1e-9
FIXED = "Fixed Recovery"
PRIOR_ONLY = "Prior-only Recovery"
BAYES = "Bayesian Recovery"
ORACLE = "Category Oracle"
POLICIES = ("Always Wait", "Always Reroute", "Always Request", FIXED, PRIOR_ONLY, "CARE", BAYES, ORACLE)
OBSERVING = ("CARE", BAYES)
METRICS = ("expected_delay_s", "expected_requests", "unresolved_probability", "observations")
EXPECTED = ("expected_delay_s", "expected_requests", "unresolved_probability", "reroute_probability")
ORIGINAL_NAMES = {
    FIXED: recovery.C20_REFERENCE, PRIOR_ONLY: "GLOBAL_PRIOR_D", "CARE": recovery.OBSERVATION_RULE,
    BAYES: recovery.OBSERVATION_BAYES_D, ORACLE: recovery.TRUE_CATEGORY_ORACLE,
}
ROUTE_NAMES = {
    "acceptable_reroute": "Eligible detour (+32 s)",
    "over_limit_reroute": "Over-cap detour (+155 s)",
    "no_alternative": "No alternative",
    "analytical_6_11": "Low-cost detour (+5 s)",
    "analytical_120_160": "Long route, wider window (+40 s)",
    "analytical_180_230": "Long route, tight window (+50 s)",
}


@dataclass(frozen=True)
class Facts:
    original: float
    alternative: float | None
    deadline: int
    status: str = "admissible"

    @property
    def extra(self):
        return None if self.alternative is None else self.alternative - self.original

    @property
    def cap_ok(self):
        return self.status == "admissible" and self.extra <= CAP

    @property
    def can_reroute(self):
        return self.cap_ok and self.alternative <= self.deadline

    def inputs(self):
        return dict(original_time=self.original, alternative_time=self.alternative,
                    alternative_status=self.status, deadline=self.deadline,
                    common_detour_cap=CAP, decision_interval=GRID)


@dataclass(frozen=True)
class Case:
    group: str
    case_id: str
    route: str
    facts: Facts
    is_matched_slack_control: bool = False

    def fields(self):
        f = self.facts
        return dict(group=self.group, case_id=self.case_id, route=self.route, original_s=f.original,
                    alternative_s=f.alternative, extra_detour_s=f.extra, deadline_s=f.deadline,
                    recovery_slack_s=f.deadline - f.original, alternative_status=f.status,
                    within_detour_cap=f.cap_ok, reroute_feasible=f.can_reroute,
                    reroute_window_s=f.deadline - f.alternative if f.can_reroute else None,
                    matched_slack_control=self.is_matched_slack_control)


@dataclass(frozen=True)
class Branch:
    information: str
    probability: float
    schedule: model.Schedule
    truth: tuple
    assumed: tuple | None = None


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def build_cases():
    saved = load_json(D4 / "results.json")["contexts"]
    cases = []
    for row in saved:
        key, f = row["id"], row["facts"]
        facts = Facts(f["original_time"], f["alternative_time"], 240, f["alternative_status"])
        cases.append(Case("frozen_reference", key, ROUTE_NAMES[key], facts))
    for t0, extra, deadline in product((6, 120, 180), (5, 50, 70), (200, 240)):
        key = f"route_{t0}_extra_{extra}_h_{deadline}"
        cases.append(Case("environment", key, f"Route {t0} s, detour +{extra} s, deadline {deadline} s",
                          Facts(t0, t0 + extra, deadline), (t0, extra, deadline) == (180, 50, 240)))
    for t0 in (6, 120):
        deadline = t0 + 60
        cases.append(Case("environment", f"slack_60_route_{t0}", f"Route {t0} s, 60 s recovery slack",
                          Facts(t0, t0 + 50, deadline), True))
    for extra in SCAN:
        cases.append(Case("detour_scan", f"scan_{extra}", f"Detour +{extra} s",
                          Facts(120, 120 + extra, 240)))
    return cases


def verify_frozen():
    hashes = {}
    checksum_file = D4 / "checksums.sha256"
    for line in checksum_file.read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        require(digest(ROOT / name) == expected, f"Frozen checksum mismatch: {name}")
        hashes[name] = expected
    hashes[str(checksum_file.relative_to(ROOT))] = digest(checksum_file)
    manifest = load_json(D4 / "manifest.json")
    inputs = load_json(D4 / "input_integrity.json")
    name, expected_digest = manifest["primary_manifest"], manifest["primary_manifest_sha256"]
    require(digest(ROOT / name) == expected_digest, f"Frozen reference mismatch: {name}")
    hashes[name] = expected_digest
    for name in ("recovery.py", "policy_d.py", "recovery_experiment.py"):
        relative = f"src/wheelchair_navigation/{name}"
        path = ROOT / relative
        current = digest(path)
        hashes[relative] = current
        if name != "recovery_experiment.py":
            require(current == inputs[relative], f"Frozen source mismatch: {relative}")
            continue
        expected = manifest["frozen_selector_ast_sha256"]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        actual = {node.name: sha256(ast.dump(node).encode()).hexdigest()
                  for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in expected}
        require(actual == expected, "Frozen selector AST mismatch")
    settings = manifest["assumptions"]
    for name, value in (("deadline", 240), ("common_detour_cap", CAP), ("decision_interval", GRID),
                        ("success_probability", SUCCESS), ("request_cost", REQUEST_COST),
                        ("unresolved_cost", UNRESOLVED_COST), ("primary_acquisition_cost", OBSERVATION_COST)):
        require(settings[name] == value, f"Frozen protocol mismatch: {name}")
    require(tuple(settings["caregiver_response_pmf"]) == model.RESPONSE_PRIOR, "Frozen response PMF mismatch")
    return hashes


@cache
def components():
    return tuple(recovery.select_true_category_oracle(k)["natural_pmf"] for k in range(3))


def evaluation_inputs(facts, natural):
    return dict(**facts.inputs(), natural_pmf=natural, response_pmf=model.RESPONSE_PRIOR,
                success_probability=SUCCESS, request_cost=REQUEST_COST, unresolved_cost=UNRESOLVED_COST)


@cache
def optimize(facts, natural):
    result = model.optimize_schedule(**evaluation_inputs(facts, natural))
    require(result.status == "optimized", f"Unable to optimize declared model: {facts}")
    return result.evaluation.schedule


def timers(schedule):
    return tuple(None if tick == inf else tick for tick in (schedule.t_help, schedule.t_reroute))


@cache
def branch_schedules(facts, accuracy):
    natural = model.NATURAL_PRIOR
    wait = model.Schedule()
    fixed = recovery.select_observation_recovery(recovery.C20_REFERENCE, "Unknown", **facts.inputs())["schedule"]
    prior_only = optimize(facts, natural)
    plans = {
        "Always Wait": [Branch("None", 1.0, wait, natural)],
        "Always Reroute": [Branch("None", 1.0, model.Schedule(t_reroute=0) if facts.can_reroute else wait, natural)],
        "Always Request": [Branch("None", 1.0, model.Schedule(t_help=0), natural)],
        FIXED: [Branch("None", 1.0, fixed, natural)],
        PRIOR_ONLY: [Branch("None", 1.0, prior_only, natural, natural)],
        "CARE": [], BAYES: [], ORACLE: [],
    }
    channel = tuple(tuple(accuracy if k == o else (1 - accuracy) / 2 for o in range(3)) for k in range(3))
    for o, label in enumerate(LABELS):
        # Equal generating priors and a symmetric channel make each label equiprobable.
        truth = model.mixture(components(), tuple(channel[k][o] for k in range(3)))
        care = recovery.select_observation_recovery(recovery.OBSERVATION_RULE, label, **facts.inputs())
        bayes = recovery.select_observation_recovery(recovery.OBSERVATION_BAYES_D, label, **facts.inputs(),
                                                      prior=PRIOR, assumed_confusion=channel)["natural_pmf"]
        require(max(abs(a - b) for a, b in zip(bayes, truth, strict=True)) <= 1e-12,
                "Assumed posterior differs from the matched true conditional PMF")
        plans["CARE"].append(Branch(label, 1 / 3, care["schedule"], truth))
        plans[BAYES].append(Branch(label, 1 / 3, optimize(facts, bayes), truth, bayes))
        oracle = components()[o]
        plans[ORACLE].append(Branch(f"True {label}", 1 / 3, optimize(facts, oracle), oracle, oracle))
    return plans


@cache
def evaluate(facts, schedule, truth):
    return model.evaluate_schedule(schedule, **evaluation_inputs(facts, truth))


@cache
def audit_fallback(facts, schedule, truth, assumed):
    for tick in range(0, facts.deadline, GRID):
        if tick > schedule.t_reroute:
            break
        request = schedule.t_help if schedule.t_help < tick else None
        if model.survival(truth, tick) == 0:
            continue
        # Assistance can fail with positive probability, so a clear natural tail is decisive.
        fallback = model.model_mismatch_fallback(
            original_time=facts.original, alternative_time=facts.alternative, alternative_status=facts.status,
            deadline=facts.deadline, common_detour_cap=CAP, observed_time=tick, request_time=request,
            natural_pmf=assumed, response_pmf=model.RESPONSE_PRIOR, success_probability=SUCCESS,
        )
        require(fallback is None, f"Reachable fallback requires an execution-aware evaluator: {facts}, tick {tick}")


@cache
def evaluate_case(facts, accuracy):
    rows, schedules = {}, []
    for policy, branches in branch_schedules(facts, accuracy).items():
        require(isclose(fsum(b.probability for b in branches), 1, abs_tol=1e-12), "Invalid information weights")
        values = []
        for b in branches:
            if b.assumed is not None:
                audit_fallback(facts, b.schedule, b.truth, b.assumed)
            result = evaluate(facts, b.schedule, b.truth)
            metrics = dict(zip(EXPECTED, (result.expected_delay, result.expected_requests,
                                          result.unresolved_probability, result.reroute_probability), strict=True))
            values.append((b.probability, metrics))
            help_at, reroute_at = timers(b.schedule)
            schedules.append(dict(policy=policy, information=b.information, branch_probability=b.probability,
                                  help_at_s=help_at, reroute_at_s=reroute_at, **metrics))
        row = {key: fsum(p * metrics[key] for p, metrics in values) for key in EXPECTED}
        row["observations"] = int(policy in OBSERVING)
        row["normalized_delay"] = row["expected_delay_s"] / facts.original
        row["reference_j"] = (row["expected_delay_s"] + REQUEST_COST * row["expected_requests"]
                              + UNRESOLVED_COST * row["unresolved_probability"])
        row["reference_j_with_observation"] = row["reference_j"] + OBSERVATION_COST * row["observations"]
        rows[policy] = row
    require(rows[ORACLE]["reference_j"] <= min(row["reference_j"] for row in rows.values()) + EPS,
            f"Oracle reference bound violated: {facts}")
    require(rows[BAYES]["reference_j"] <= rows[PRIOR_ONLY]["reference_j"] + EPS,
            f"Matched Bayesian information bound violated: {facts}")
    return rows, schedules


def dominates(candidate, reference, keys):
    diffs = [candidate[k] - reference[k] for k in keys]
    return all(x <= EPS for x in diffs) and any(x < -EPS for x in diffs)


def annotate(rows):
    ordinary = [row for row in rows if row["policy"] != ORACLE]
    for row in rows:
        row["privileged"] = row["policy"] == ORACLE
        for dims in (3, 4):
            better = [other["policy"] for other in ordinary if dominates(other, row, METRICS[:dims])]
            row[f"pareto_{dims}d"] = not better if not row["privileged"] else None
            row[f"dominated_by_{dims}d"] = " | ".join(better) if not row["privileged"] else None


def collect(cases):
    metrics, schedules = [], []
    for case in cases:
        for accuracy in ACCURACIES:
            values, branches = evaluate_case(case.facts, accuracy)
            facts = dict(**case.fields(), accuracy_pct=round(accuracy * 100))
            rows = [dict(**facts, policy=policy, **values[policy]) for policy in POLICIES]
            annotate(rows)
            metrics.extend(rows)
            schedules.extend(dict(**facts, **branch) for branch in branches)
    return metrics, schedules


def summarize(metrics):
    overall = []
    for accuracy in (70, 90):
        group = []
        for policy in POLICIES:
            rows = [row for row in metrics if (row["group"], row["accuracy_pct"], row["policy"])
                    == ("frozen_reference", accuracy, policy)]
            require(len(rows) == 6, "Six equally weighted reference routes are required")
            average = {key: fsum(row[key] for row in rows) / len(rows)
                       for key in (*METRICS, "normalized_delay", "reference_j", "reference_j_with_observation")}
            group.append(dict(accuracy_pct=accuracy, policy=policy, routes=len(rows), **average,
                              worst_route_unresolved_probability=max(row["unresolved_probability"] for row in rows)))
        annotate(group)
        overall.extend(group)
    return overall


def validate(metrics, schedules):
    with (D4 / "metrics.csv").open(newline="", encoding="utf-8") as file:
        frozen = {(r["context"], r["condition"], r["policy"]): r for r in csv.DictReader(file)}
    map_fields = {
        "expected_delay_s": "expected_delay", "expected_requests": "expected_requests",
        "unresolved_probability": "unresolved_probability", "observations": "acquisition_attempts",
        "reroute_probability": "reroute_probability", "reference_j": "objective",
        "reference_j_with_observation": "J_cost_1",
    }
    anchors = {"route_6_extra_5_h_240": "analytical_6_11", "route_180_extra_50_h_240": "analytical_180_230"}
    frozen_errors = []
    for row in metrics:
        anchor = row["case_id"] if row["group"] == "frozen_reference" else anchors.get(row["case_id"])
        if anchor is None or row["policy"] not in ORIGINAL_NAMES:
            continue
        condition = "primary_70" if row["accuracy_pct"] == 70 else "secondary_90"
        saved = frozen[anchor, condition, ORIGINAL_NAMES[row["policy"]]]
        frozen_errors.append(max(abs(row[k] - float(saved[v])) for k, v in map_fields.items()))
    require(len(frozen_errors) == 80 and max(frozen_errors) <= EPS, "Frozen metric reproduction failed")
    row_by_key = {(r["case_id"], r["accuracy_pct"], r["policy"]): r for r in metrics}
    require(len(row_by_key) == len(metrics) == 576, "Unexpected policy-row coverage")
    for row in metrics:
        require(-EPS <= row["unresolved_probability"] <= 1 + EPS
                and -EPS <= row["expected_requests"] <= 1 + EPS
                and -EPS <= row["expected_delay_s"] <= row["recovery_slack_s"] + EPS,
                f"Metric outside probability or horizon bounds: {row['case_id']}, {row['policy']}")
        if row["policy"] == "Always Reroute":
            reference = row_by_key[row["case_id"], row["accuracy_pct"], FIXED if row["reroute_feasible"] else "Always Wait"]
            require(all(abs(row[k] - reference[k]) <= EPS for k in (*METRICS, "reroute_probability")),
                    "Always Reroute action or fallback mismatch")

    for accuracy in (70, 90):
        for policy in POLICIES:
            matching = [r for r in metrics if r["matched_slack_control"] and r["accuracy_pct"] == accuracy
                        and r["policy"] == policy]
            require(len(matching) == 3, "Matched recovery slack needs three route lengths")
            require(all(r["recovery_slack_s"] == 60 and r["reroute_window_s"] == 10 for r in matching),
                    "Matched recovery slack facts drifted")
            require(all(max(r[k] for r in matching) - min(r[k] for r in matching) <= EPS
                        for k in (*METRICS, "reroute_probability", "reference_j")),
                    f"Matched-slack execution changed for {policy} at {accuracy}%")
            plans = [r for r in schedules if r["matched_slack_control"] and r["accuracy_pct"] == accuracy
                     and r["policy"] == policy]
            for label in {r["information"] for r in plans}:
                require(len({(r["help_at_s"], r["reroute_at_s"]) for r in plans if r["information"] == label}) == 1,
                        f"Matched-slack timers changed for {policy}, {label}")

    scan = [r for r in schedules if r["group"] == "detour_scan" and r["policy"] == "CARE"
            and r["information"] == "Short-like"]
    for row in scan:
        extra = row["extra_detour_s"]
        expected = (None, 0) if extra <= 10 else (None, 20) if extra <= 60 else (20, None)
        require((row["help_at_s"], row["reroute_at_s"]) == expected, f"CARE scan boundary mismatch: {extra}")
    deadline = [r for r in schedules if r["case_id"] in ("route_180_extra_50_h_200", "route_180_extra_50_h_240")
                and r["policy"] == "CARE" and r["information"] == "Short-like"]
    require({(r["deadline_s"], r["help_at_s"], r["reroute_at_s"]) for r in deadline}
            == {(200, 20, None), (240, None, 10)}, "Tight-route deadline switch mismatch")
    edge = evaluate(Facts(180, 230, 230), model.Schedule(t_reroute=0), model.NATURAL_PRIOR)
    require(edge.expected_delay == 50 and edge.unresolved_probability == 0, "Arrival at the deadline must succeed")
    require(not Facts(180, 230, 229).can_reroute, "Arrival after the deadline must be excluded")
    return dict(result="PASS", frozen_metrics_rows_checked=len(frozen_errors),
                frozen_max_absolute_difference=max(frozen_errors), matched_slack_policy_accuracy_pairs=16,
                scan_short_label_boundary_rows=len(scan), environment_deadline_branch_rows=len(deadline),
                deadline_equality={"arrival": 230, "deadline": 230, "unresolved_probability": 0},
                policy_case_accuracy_rows=len(metrics), branch_rows=len(schedules),
                unique_cached_schedule_evaluations=evaluate.cache_info().currsize,
                optimized_models=optimize.cache_info().currsize,
                reachable_fallback_audits=audit_fallback.cache_info().currsize, fallback_overrides=0)


def write_csv(path, rows):
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2, allow_nan=False)
        file.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "artifacts", help="New output directory")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error("The output directory already exists. Choose a new path.")
    if output.is_relative_to(ROOT) and not output.is_relative_to(HERE):
        parser.error("Choose a new directory inside the final evaluation folder or outside the repository.")
    hashes = verify_frozen()
    cases = build_cases()
    metrics, schedules = collect(cases)
    validation = validate(metrics, schedules)
    require(hashes == verify_frozen(), "A frozen input changed during evaluation")

    from presentation import render

    output.mkdir()
    overall = summarize(metrics)
    write_csv(output / "overall.csv", overall)
    write_csv(output / "metrics.csv", metrics)
    write_csv(output / "schedules.csv", schedules)
    write_json(output / "validation.json", validation)
    write_json(output / "manifest.json", {
        "protocol": "EC601 final exact single-blockage evaluation",
        "python": platform.python_version(),
        "dependencies": {name: version(name) for name in ("matplotlib", "networkx", "numpy")},
        "reference_j_weights": {"requests": REQUEST_COST, "unresolved": UNRESOLVED_COST,
                                "observation_addon": OBSERVATION_COST},
        "common_detour_cap_s": CAP, "decision_interval_s": GRID, "assistance_success_probability": SUCCESS,
        "equal_prior": PRIOR, "matched_accuracies": ACCURACIES,
        "natural_pmf": model.NATURAL_PRIOR, "response_pmf": model.RESPONSE_PRIOR,
        "case_counts": {g: sum(c.group == g for c in cases)
                        for g in ("frozen_reference", "environment", "detour_scan")},
        "overall_scope": "Equal weight for the six frozen D4 reference routes within each accuracy.",
        "pareto_scope": "Observable policies only, within case/accuracy or reference average. Oracle is privileged.",
        "source_sha256": {**hashes, **{p.name: digest(p) for p in (Path(__file__), HERE / "presentation.py")}},
    })
    render(output, overall, metrics, schedules)
    (output / "SHA256SUMS").write_text("".join(f"{digest(path)}  {path.name}\n" for path in sorted(output.iterdir())),
                                      encoding="utf-8")
    print(json.dumps(validation, indent=2))


if __name__ == "__main__":
    main()
