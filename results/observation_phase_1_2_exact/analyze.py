"""Deterministic Phase 1/2 analysis of frozen D4 schedules."""

import argparse
import ast
import csv
import json
import platform
import subprocess
from hashlib import sha256
from importlib.metadata import version
from itertools import product
from math import fsum, inf, isclose
from pathlib import Path
import sys

from wheelchair_navigation import policy_d as d
from wheelchair_navigation import recovery_experiment as experiment


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D4 = ROOT / "results/observation_stage_d4_exact"
CONTEXTS = {"B": "over_limit_reroute", "F": "analytical_180_230", "D": "analytical_6_11"}
CATEGORIES = ("Short", "Medium", "Long")
LABELS = tuple(f"{category}-like" for category in CATEGORIES)
POLICIES = (experiment.C20_REFERENCE, experiment.OBSERVATION_RULE)
PRIOR = (1 / 3,) * 3
BOUNDS = ((5, 15), (30, 90), (90, 270))
OPTIONS = dict(deadline=240, common_detour_cap=60, decision_interval=10,
               request_cost=30, unresolved_cost=240, success_probability=0.9)
ACQUISITION_COST = 1
TOLERANCE = 1e-9
PMF_TOLERANCE = 1e-12
SAVED_METRICS = ("expected_delay", "expected_requests", "unresolved_probability",
                 "objective", "reroute_probability")
METRICS = (*SAVED_METRICS, "expected_wait_s")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_close(actual, expected, label, cause, tolerance=TOLERANCE):
    require(isclose(actual, expected, abs_tol=tolerance, rel_tol=0),
            f"{label}: expected={expected!r}, obtained={actual!r}, "
            f"difference={actual-expected!r}; likely cause: {cause}")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def frozen_hashes():
    checksum_file = D4 / "checksums.sha256"
    hashes = {str(checksum_file.relative_to(ROOT)): digest(checksum_file)}
    for line in checksum_file.read_text(encoding="utf-8").splitlines():
        expected, rel = line.split(maxsplit=1)
        actual = digest(ROOT / rel)
        require(actual == expected, f"Frozen checksum mismatch: {rel}, expected {expected}, obtained {actual}")
        hashes[rel] = actual
    return hashes


def read_frozen_inputs():
    hashes = frozen_hashes()
    manifest = read_json(D4 / "manifest.json")
    integrity = read_json(D4 / "input_integrity.json")
    paths = (Path(d.__file__).resolve(), Path(experiment.__file__).resolve(),
             ROOT / "src/wheelchair_navigation/recovery.py")
    sources = {}
    for path in paths:
        rel = str(path.relative_to(ROOT))
        sources[rel] = dict(frozen=integrity[rel], current=digest(path))
        if path != paths[1]:
            require(sources[rel]["frozen"] == sources[rel]["current"], f"Source differs from D4: {rel}")
    expected_ast = manifest["frozen_selector_ast_sha256"]
    tree = ast.parse(paths[1].read_text(encoding="utf-8"))
    current_ast = {node.name: sha256(ast.dump(node).encode()).hexdigest() for node in tree.body
                   if isinstance(node, ast.FunctionDef) and node.name in expected_ast}
    require(current_ast == expected_ast, f"Selector AST differs: expected {expected_ast}, obtained {current_ast}")
    history = ROOT / manifest["primary_manifest"]
    require(digest(history) == manifest["primary_manifest_sha256"], "Primary manifest differs from D4")
    hashes[str(history.relative_to(ROOT))] = manifest["primary_manifest_sha256"]
    assumptions = manifest["assumptions"]
    for key, value in OPTIONS.items():
        require(assumptions[key] == value, f"D4 setting differs: {key}")
    require(tuple(map(tuple, assumptions["natural_components"])) == BOUNDS, "D4 natural bounds differ")
    require(tuple(assumptions["caregiver_response_pmf"]) == d.RESPONSE_PRIOR, "D4 caregiver PMF differs")
    require(assumptions["primary_acquisition_cost"] == ACQUISITION_COST, "D4 observation cost differs")
    results = read_json(D4 / "results.json")
    by_id = {row["id"]: row["facts"] for row in results["contexts"]}
    facts = {letter: by_id[name] for letter, name in CONTEXTS.items()}
    return facts, dict(frozen_inputs_sha256=hashes, source_sha256=sources,
                       selector_ast_sha256=current_ast)


def evaluate(schedule, facts, natural_pmf, *, response_pmf=d.RESPONSE_PRIOR, success_probability=0.9):
    result = d.evaluate_schedule(schedule, **facts, **(OPTIONS | {"success_probability": success_probability}),
                                 natural_pmf=natural_pmf, response_pmf=response_pmf)
    h, r = result.schedule.t_help, result.schedule.t_reroute
    stop = OPTIONS["deadline"] if r == inf else int(r)
    # An interval [tick, tick+1) counts only if the blockage survives all events at tick.
    wait = fsum(d.survival(natural_pmf, tick) *
                (1 if tick < h else 1 - success_probability
                 + success_probability * d.survival(response_pmf, tick - h))
                for tick in range(stop))
    values = {key: getattr(result, key) for key in SAVED_METRICS}
    values["expected_wait_s"] = wait
    check_close(values["objective"],
                values["expected_delay"] + OPTIONS["request_cost"] * values["expected_requests"]
                + OPTIONS["unresolved_cost"] * values["unresolved_probability"],
                "J identity", "objective weights or metric wiring changed")
    return values


def select(policy, public_label, facts):
    selection = experiment.select_observation_recovery(
        policy, public_label, **facts,
        **{key: OPTIONS[key] for key in ("deadline", "common_detour_cap", "decision_interval")})
    require(selection["executor"] == "D-lite" and not selection["privileged"]
            and selection["natural_pmf"] is None, f"Unexpected selection contract: {policy}")
    return selection


def schedule_record(schedule):
    return {key: None if value == inf else value
            for key, value in (("t_help", schedule.t_help), ("t_reroute", schedule.t_reroute))}


def symmetric(accuracy):
    return tuple(tuple(accuracy if k == o else (1 - accuracy) / 2 for o in range(3))
                 for k in range(3))


def weighted(weighted_metrics):
    rows = tuple(weighted_metrics)
    return {key: fsum(w * values[key] for w, values in rows) for key in METRICS}


def conditional(facts, schedules, components, cache):
    cells = {}
    for k, pmf in enumerate(components):
        for o, schedule in enumerate(schedules):
            key = schedule, pmf
            if key not in cache:
                cache[key] = evaluate(schedule, facts, pmf)
            cells[k, o] = cache[key]
    return cells


def channel_metrics(cells, matrix):
    return weighted((PRIOR[k] * matrix[k][o], values) for (k, o), values in cells.items())


def difference(positive, negative):
    return {key: value - negative[key] for key, value in positive.items()}


def verify_values(actual, expected, scope):
    for key, value in expected.items():
        check_close(actual[key], value, f"{scope}/{key}", "condition weighting or event evaluation")


def select_contexts(facts):
    return {letter: {policy: tuple(select(policy, label, context) for label in LABELS)
                     for policy in POLICIES} for letter, context in facts.items()}


def baseline_gate(selections, cells):
    channel = symmetric(0.7)
    with (D4 / "metrics.csv").open(encoding="utf-8", newline="") as stream:
        saved = {(row["context"], row["policy"]): row for row in csv.DictReader(stream)
                 if row["condition"] == "primary_70"}
    with (D4 / "selected_schedules.csv").open(encoding="utf-8", newline="") as stream:
        saved_labels = {(row["context"], row["policy"], row["information"]): row
                        for row in csv.DictReader(stream) if row["condition"] == "primary_70"}
    aggregate, per_label = [], []
    cause = "inspect frozen selection, original PMFs, channel weights, event ordering and acquisition cost"

    def comparison(actual, expected, scope):
        diffs = {key: value - expected[key] for key, value in actual.items()}
        for key, value in actual.items():
            check_close(value, expected[key], f"{scope}/{key}", cause)
        return dict(expected=expected, obtained=actual, difference=diffs)

    for letter in ("B", "F"):
        name = CONTEXTS[letter]
        reference = selections[letter][POLICIES[0]][0]["schedule"]
        for policy in POLICIES:
            table = cells[letter][policy]
            attempts = int(policy == experiment.OBSERVATION_RULE)
            values = channel_metrics(table, channel)
            actual = {key: values[key] for key in SAVED_METRICS}
            actual.update(acquisition_attempts=attempts, J_cost_0=values["objective"],
                          J_cost_1=values["objective"] + ACQUISITION_COST * attempts,
                          plan_change_probability_vs_c20=0.0)
            for o, label in enumerate(LABELS):
                old = saved_labels[name, policy, label]
                current = selections[letter][policy][o]
                schedule = schedule_record(current["schedule"])
                scope = f"{name}/{policy}/{label}"
                require(schedule == json.loads(old["schedule"]),
                        f"{scope}/schedule: expected {old['schedule']}, obtained {schedule}; {cause}")
                require(current["adapter_status"] == old["adapter_status"],
                        f"{scope}/adapter_status: expected {old['adapter_status']}, "
                        f"obtained {current['adapter_status']}; {cause}")
                joint = tuple(PRIOR[k] * channel[k][o] for k in range(3))
                p_label = fsum(joint)
                posterior = tuple(w / p_label for w in joint)
                conditioned = weighted((w, table[k, o]) for k, w in enumerate(posterior))
                label_values = {key: conditioned[key] for key in SAVED_METRICS}
                label_values.update(information_probability=p_label)
                saved_values = {key: float(old[key]) for key in label_values}
                for k, (obtained, expected) in enumerate(zip(
                        posterior, json.loads(old["true_conditional_weights"]), strict=True)):
                    key = f"true_conditional_weight_{CATEGORIES[k]}"
                    label_values[key], saved_values[key] = obtained, expected
                per_label.append(dict(context=letter, policy=policy, label=label, schedule=schedule,
                                      adapter_status=current["adapter_status"],
                                      **comparison(label_values, saved_values, scope)))
                actual["plan_change_probability_vs_c20"] += p_label * (current["schedule"] != reference)
            expected = {key: float(saved[name, policy][key]) for key in actual}
            aggregate.append(dict(context=letter, policy=policy,
                                  **comparison(actual, expected, f"{name}/{policy}")))
    maximum = max(abs(x) for row in (*aggregate, *per_label) for x in row["difference"].values())
    return dict(status="PASS", tolerance=TOLERANCE, max_absolute_difference=maximum,
                aggregate=aggregate, per_label=per_label)


def event_boundary_checks():
    """Use point masses to make the ordering and the deadline boundary observable."""
    facts = dict(original_time=180, alternative_time=230, alternative_status="admissible")
    cases = (
        ("natural_beats_request", d.Schedule(t_help=10), 10, 10, (10, 0, 0, 10, 0, 10)),
        ("natural_beats_reroute", d.Schedule(t_reroute=10), 10, 10, (10, 0, 0, 10, 0, 10)),
        ("pending_assistance_beats_reroute", d.Schedule(0, 10), 20, 10, (10, 1, 0, 40, 0, 10)),
        ("arrival_at_deadline", d.Schedule(t_help=20), 75, 40, (60, 1, 0, 90, 0, 60)),
        ("arrival_after_deadline", d.Schedule(t_help=20), 75, 41, (60, 1, 1, 330, 0, 61)),
        ("still_waiting_at_deadline", d.Schedule(inf, inf), 245, 10, (60, 0, 1, 300, 0, 240)),
    )
    for name, schedule, natural, response, expected in cases:
        actual = evaluate(schedule, facts, (0.0,) * natural + (1.0,),
                          response_pmf=(0.0,) * response + (1.0,), success_probability=1)
        for field, value in zip(METRICS, expected, strict=True):
            check_close(actual[field], value, f"{name}/{field}", "event precedence or deadline")
    return tuple(name for name, *_ in cases)


def design_checks(components):
    channels = directional_channels()
    require(all(row[k] == 0.7 for name in channels for k, row in enumerate(channels[name])),
            "every Phase 1 channel must have 70% accuracy for every true class")
    require(channels["Q_plus"][0][1] > channels["Q_minus"][0][1], "wrong direction for Short to Medium")
    overlap = overlapped(components)
    require(overlap[0][6] < components[0][6] and overlap[1][6] > 0,
            "overlap must move some short-duration mass to the Medium class")
    require(overlap[2] == components[2], "Long PMF changed")
    return channels, overlap


def directional_channels():
    accuracy = 0.7
    b = 1 - accuracy
    plus = ((accuracy, 3 * b / 4, b / 4), (b / 4, accuracy, 3 * b / 4), (3 * b / 4, b / 4, accuracy))
    minus = tuple(zip(*plus, strict=True))
    symmetric_70 = symmetric(accuracy)
    channels = {"Q_symmetric": symmetric_70, "Q_plus": plus, "Q_minus": minus}
    for name, matrix in channels.items():
        require(all(0 <= p <= 1 for row in matrix for p in row), f"{name}: invalid probabilities")
        for k, (row, column) in enumerate(zip(matrix, zip(*matrix, strict=True), strict=True)):
            check_close(fsum(row), 1, f"{name} row {k}", "channel construction", PMF_TOLERANCE)
            check_close(fsum(column), 1, f"{name} column {k}", "channel construction", PMF_TOLERANCE)
            check_close(fsum(p * q for p, q in zip(PRIOR, column, strict=True)), PRIOR[k],
                        f"{name} report frequency {k}", "channel construction", PMF_TOLERANCE)
        check_close(fsum(PRIOR[k] * matrix[k][k] for k in range(3)), accuracy,
                    f"{name} overall accuracy", "channel construction", PMF_TOLERANCE)
    for k, o in product(range(3), repeat=2):
        check_close((plus[k][o] + minus[k][o]) / 2, symmetric_70[k][o],
                    f"channel midpoint {k},{o}", "channel construction", PMF_TOLERANCE)
    return channels


def overlapped(components):
    short, medium, long = components
    return (d.mixture((short, medium), (2 / 3, 1 / 3)),
            d.mixture((short, medium), (1 / 3, 2 / 3)), long)


def marginal_check(original, overlap):
    for name, components in (("original", original), ("overlap", overlap)):
        for category, pmf in zip(CATEGORIES, components, strict=True):
            require(all(0 <= p <= 1 for p in pmf), f"{name}/{category}: invalid PMF")
            check_close(fsum(pmf), 1, f"{name}/{category} PMF mass", "PMF construction", PMF_TOLERANCE)
    original_marginal = d.mixture(original, PRIOR)
    overlap_marginal = d.mixture(overlap, PRIOR)
    check_close(max(abs(a - b) for a, b in zip(original_marginal, d.NATURAL_PRIOR, strict=True)),
                0, "original marginal vs D4", "PMF construction", PMF_TOLERANCE)
    max_error = max(abs(a - b) for a, b in zip(original_marginal, overlap_marginal, strict=True))
    check_close(max_error, 0, "original vs overlap marginal", "PMF construction", PMF_TOLERANCE)
    require(len(overlap_marginal) == 271 and overlap_marginal[91:] == original_marginal[91:],
            "Original marginal long tail through tick 270 changed")
    return max_error


def independent_enumeration(schedule, facts, natural_pmf):
    """Independent finite outcomes, including wait, for two representative cells."""
    h, r = schedule.t_help, schedule.t_reroute
    horizon = OPTIONS["deadline"]
    original, alternative = facts["original_time"], facts["alternative_time"]
    p_success = OPTIONS["success_probability"]
    natural = tuple((t, p) for t, p in enumerate(natural_pmf) if p)
    response = tuple((t, p) for t, p in enumerate(d.RESPONSE_PRIOR) if p)
    outcomes = []
    for (t, p), (a, q), (success, probability) in product(
            natural, response, ((True, p_success), (False, 1 - p_success))):
        requested = h < min(t, r, horizon)
        clear = min(t, h + a if requested and success else inf)
        rerouted = r < clear
        arrival = r + alternative if rerouted else clear + original
        delay = max(0, min(arrival, horizon) - original)
        unresolved = arrival > horizon
        objective = delay + OPTIONS["request_cost"] * requested + OPTIONS["unresolved_cost"] * unresolved
        outcomes.append((p * q * probability,
                         (delay, requested, unresolved, objective, rerouted, min(clear, r, horizon))))
    return {key: fsum(p * values[i] for p, values in outcomes) for i, key in enumerate(METRICS)}


def initial_action(schedule):
    if schedule.t_help == 0:
        return "REQUEST"
    if schedule.t_reroute == 0:
        return "REROUTE"
    return "WAIT"


def policy_summary(values, reference, attempts):
    acquisition = ACQUISITION_COST * attempts
    gross = reference["objective"] - values["objective"]
    return dict(**values, request_issued_probability=values["expected_requests"],
                observation_attempts=attempts, acquisition_cost=acquisition,
                J_with_acquisition=values["objective"] + acquisition,
                gross_J_gain_vs_C20=gross, net_J_gain_vs_C20=gross - acquisition)


def phase1(selections, cells, channels):
    conditional_rows, aggregate_rows, directional_deltas = [], [], {}
    for letter in CONTEXTS:
        schedules = tuple(s["schedule"] for s in selections[letter][experiment.OBSERVATION_RULE])
        reference_plan = selections[letter][experiment.C20_REFERENCE][0]["schedule"]
        rule = cells[letter][experiment.OBSERVATION_RULE]
        reference = channel_metrics(cells[letter][experiment.C20_REFERENCE], channels["Q_symmetric"])
        contributions = []
        for (k, o), values in rule.items():
            schedule = schedules[o]
            action = initial_action(schedule)
            delta = difference(values, rule[k, k])
            p_sym, p_plus, p_minus = (PRIOR[k] * channels[name][k][o] for name in channels)
            contribution = {key: (p_plus - p_minus) * value for key, value in values.items()}
            contributions.append(contribution)
            conditional_rows.append(dict(
                context=letter, scenario=CONTEXTS[letter], true_category=CATEGORIES[k], reported_label=LABELS[o],
                incorrect_label=k != o, **schedule_record(schedule), initial_scheduled_action=action,
                plan_changed_vs_correct=schedule != schedules[k],
                initial_action_changed_vs_correct=action != initial_action(schedules[k]),
                plan_changed_vs_C20=schedule != reference_plan,
                **values, request_issued_probability=values["expected_requests"],
                **{f"delta_vs_correct_{key}": value for key, value in delta.items()},
                joint_probability_symmetric=p_sym, joint_probability_plus=p_plus,
                joint_probability_minus=p_minus,
                **{f"plus_minus_contribution_{key}": value for key, value in contribution.items()},
                plus_minus_correct_centered_J_contribution=(p_plus - p_minus) * delta["objective"]))
        aggregate_rows.append(dict(context=letter, scenario=CONTEXTS[letter], channel="no_observation",
                                   policy=experiment.C20_REFERENCE, row_kind="level",
                                   **policy_summary(reference, reference, 0)))
        metrics = {name: channel_metrics(rule, matrix) for name, matrix in channels.items()}
        midpoint = weighted((0.5, metrics[name]) for name in ("Q_plus", "Q_minus"))
        verify_values(midpoint, metrics["Q_symmetric"], f"{letter}/directional midpoint")
        actual_delta = difference(metrics["Q_plus"], metrics["Q_minus"])
        verify_values({key: fsum(row[key] for row in contributions) for key in METRICS},
                      actual_delta, f"{letter}/directional contribution reconciliation")
        check_close(fsum(row["plus_minus_correct_centered_J_contribution"]
                         for row in conditional_rows if row["context"] == letter),
                    actual_delta["objective"], f"{letter}/correct-centered J",
                    "conditional contribution weighting")
        summaries = {name: policy_summary(value, reference, 1) for name, value in metrics.items()}
        summaries["Q_plus_minus_Q_minus"] = difference(summaries["Q_plus"], summaries["Q_minus"])
        directional_deltas[letter] = actual_delta
        for name, value in summaries.items():
            aggregate_rows.append(dict(context=letter, scenario=CONTEXTS[letter], channel=name,
                                       policy=experiment.OBSERVATION_RULE,
                                       row_kind="difference" if name == "Q_plus_minus_Q_minus" else "level",
                                       **value))
        if letter == "D":
            require(reference_plan == d.Schedule(t_reroute=0) and all(s == reference_plan for s in schedules),
                    "D negative control no longer selects R0 for every label")
            verify_values(reference, dict(zip(METRICS, (5, 0, 0, 5, 1, 0), strict=True)),
                          "D negative control")
            for name, value in metrics.items():
                verify_values(value, reference, f"D/{name} negative control")
    return conditional_rows, aggregate_rows, directional_deltas


def phase2(cells_by_duration, facts, components, cache):
    rows, c20_invariance = [], {}
    for letter in ("B", "F"):
        levels = {}

        def append(kind, duration, accuracy, policy, values, ref_duration=None, ref_accuracy=None):
            rows.append(dict(context=letter, scenario=CONTEXTS[letter], row_kind=kind,
                             duration_condition=duration, accuracy=accuracy, policy=policy,
                             reference_duration_condition=ref_duration, reference_accuracy=ref_accuracy,
                             **values))

        for duration, cells in cells_by_duration.items():
            for accuracy in (0.7, 0.9):
                channel = symmetric(accuracy)
                reference = channel_metrics(cells[letter][experiment.C20_REFERENCE], channel)
                for policy in POLICIES:
                    values = channel_metrics(cells[letter][policy], channel)
                    summary = policy_summary(values, reference, int(policy == experiment.OBSERVATION_RULE))
                    levels[duration, accuracy, policy] = summary
                    append("level", duration, accuracy, policy, summary)
        c20 = experiment.C20_REFERENCE
        reference = levels["original", 0.7, c20]
        # Evaluate C20 directly on the natural marginal and cross-check the class-weighted version.
        schedule = select(c20, "Unknown", facts[letter])["schedule"]
        marginal = d.mixture(components, PRIOR)
        direct = conditional(facts[letter], (schedule,), (marginal,), cache[letter])[0, 0]
        verify_values(reference, direct, f"{letter}/C20 direct marginal")
        for duration, accuracy in product(cells_by_duration, (0.7, 0.9)):
            verify_values(levels[duration, accuracy, c20], reference, f"{letter}/C20/{duration}/{accuracy}")
        c20_invariance[letter] = max(abs(levels[duration, accuracy, c20][key] - reference[key])
                                     for duration, accuracy in product(cells_by_duration, (0.7, 0.9))
                                     for key in METRICS)
        for policy in POLICIES:
            for duration in cells_by_duration:
                delta = difference(levels[duration, 0.9, policy], levels[duration, 0.7, policy])
                append("accuracy_difference", duration, 0.9, policy, delta, duration, 0.7)
            for accuracy in (0.7, 0.9):
                delta = difference(levels["overlap", accuracy, policy], levels["original", accuracy, policy])
                append("duration_difference", "overlap", accuracy, policy, delta, "original", accuracy)
    return rows, c20_invariance


def prepare_baseline():
    facts, provenance = read_frozen_inputs()
    components = tuple(d.discretized_uniform(*bounds) for bounds in BOUNDS)
    selections = select_contexts(facts)
    cache = {letter: {} for letter in CONTEXTS}
    cells = {letter: {policy: conditional(facts[letter],
                                          tuple(s["schedule"] for s in selections[letter][policy]),
                                          components, cache[letter])
                      for policy in POLICIES} for letter in ("B", "F")}
    baseline = baseline_gate(selections, cells)
    return facts, provenance, components, selections, cache, cells, baseline


def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, data):
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(data, indent=2, allow_nan=False) + "\n")


def run(output, facts, provenance, components, selections, cache, original, baseline):
    event_checks = event_boundary_checks()
    channels, overlap = design_checks(components)
    marginal_error = marginal_check(components, overlap)
    rule = experiment.OBSERVATION_RULE
    enumeration = {}
    for letter, k, o in (("B", 1, 2), ("F", 0, 0)):
        independent = independent_enumeration(selections[letter][rule][o]["schedule"], facts[letter], components[k])
        verify_values(original[letter][rule][k, o], independent, f"{letter}/independent enumeration")
        enumeration[letter] = max(map(abs, difference(original[letter][rule][k, o], independent).values()))
    original["D"] = {policy: conditional(facts["D"], tuple(s["schedule"] for s in selections["D"][policy]),
                                          components, cache["D"]) for policy in POLICIES}
    conditional_rows, aggregate_rows, direction = phase1(selections, original, channels)
    overlapping = {letter: {policy: conditional(
        facts[letter], tuple(s["schedule"] for s in selections[letter][policy]), overlap, cache[letter])
        for policy in POLICIES} for letter in ("B", "F")}
    overlap_rows, c20_invariance = phase2({"original": original, "overlap": overlapping}, facts, components, cache)
    facts_again, provenance_after = read_frozen_inputs()
    require(provenance_after == provenance and facts_again == facts, "Frozen inputs or source changed during run")

    config = dict(study="EC601 Phase 1/2 deterministic finite-model experiment", synthetic=True,
                  git_sha=subprocess.check_output(("git", "--no-optional-locks", "rev-parse", "HEAD"),
                                                  cwd=ROOT, text=True).strip(),
                  environment=dict(python=platform.python_version(), executable=sys.executable,
                                   platform=platform.platform(), networkx=version("networkx")),
                  analysis_sha256=digest(Path(__file__)),
                  contexts={letter: dict(id=CONTEXTS[letter], **context) for letter, context in facts.items()},
                  evaluators=list(POLICIES), true_category_order=CATEGORIES, report_label_order=LABELS,
                  class_prior=PRIOR, observation_missing_probability=0,
                  phase1_channels=channels, phase2_symmetric_channels={"70%": symmetric(0.7), "90%": symmetric(0.9)},
                  model=dict(**OPTIONS, natural_uniform_bounds=BOUNDS,
                             natural_discretization="ceil of continuous uniform",
                             overlap_weights=((2/3, 1/3, 0), (1/3, 2/3, 0), (0, 0, 1)),
                             response_pmf=d.RESPONSE_PRIOR, independent_external_events=True),
                  acquisition_cost_per_attempt=ACQUISITION_COST, acquisition_advances_clock=False,
                  wait_definition="Seconds from blockage encounter to original-route resumption, "
                                  "reroute start or deadline, including time pending assistance.",
                  event_order=("natural clearance", "pending assistance completion", "scheduled action"),
                  objective="expected_delay + 30*expected_requests + 240*unresolved_probability",
                  numeric_absolute_tolerance=TOLERANCE, pmf_absolute_tolerance=PMF_TOLERANCE,
                  **provenance)
    validation = dict(gate_0="PASS", gate_1=baseline, phase_1="PASS", phase_2="PASS",
                      event_boundary_checks=event_checks,
                      independent_enumeration_max_abs_diff=enumeration,
                      negative_control_D="PASS", F_directional_J_difference=direction["F"]["objective"],
                      F_directional_J_equal_within_tolerance=abs(direction["F"]["objective"]) <= TOLERANCE,
                      valid_directional_channels_and_symmetric_reconstruction=True,
                      overlap_marginal_max_abs_diff=marginal_error, original_long_tail_preserved=True,
                      C20_invariance_max_abs_diff=c20_invariance, privileged_inputs_to_selectors=False,
                      frozen_inputs_and_sources_before_after_match=True,
                      unique_fixed_schedule_evaluations={letter: len(cache[letter]) for letter in CONTEXTS})
    artifacts = {
        "phase1_conditional.csv": conditional_rows, "phase1_aggregate.csv": aggregate_rows,
        "phase2_overlap.csv": overlap_rows, "config.json": config, "validation.json": validation,
    }
    if output == HERE:
        require(not any((output / name).exists() for name in artifacts), f"Refusing to replace results in {output}")
    else:
        require(not output.is_relative_to(ROOT), "Alternate output must be a new directory outside the repository")
        output.mkdir(exist_ok=False)
    for name, data in artifacts.items():
        if name.endswith(".csv"):
            write_csv(output / name, data)
        else:
            write_json(output / name, data)
    return dict(gate_0="PASS", gate_1="PASS", phase_1="PASS", phase_2="PASS",
                output=str(output), conditional_rows=len(conditional_rows),
                max_baseline_difference=baseline["max_absolute_difference"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-only", action="store_true",
                        help="Verify frozen B/F at 70%% and print the validation summary")
    parser.add_argument("--output", type=Path, default=HERE,
                        help="New alternate directory outside the repository for reproduction")
    args = parser.parse_args()
    inputs = prepare_baseline()
    if args.baseline_only:
        summary = {key: value for key, value in inputs[-1].items() if key not in ("aggregate", "per_label")}
    else:
        summary = run(args.output.resolve(), *inputs)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        raise SystemExit(str(error)) from error
