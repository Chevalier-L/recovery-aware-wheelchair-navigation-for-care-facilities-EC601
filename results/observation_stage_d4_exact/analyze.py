"""Frozen D4 exact expectations. Run in the project venv; no simulation or sampling.

python results/observation_stage_d4_exact/analyze.py --output NEW_DIRECTORY
The default output directory may contain this script, but numerical outputs must
not already exist. --checksums-only refreshes checksums after the written report.
"""

import argparse
import ast
import csv
from dataclasses import asdict
from fractions import Fraction as F
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
from math import fsum, inf
from pathlib import Path
import platform
import subprocess
from unittest.mock import patch

import networkx as nx

from wheelchair_navigation import policy_d as d
from wheelchair_navigation import recovery_experiment as experiment
from wheelchair_navigation.map_graph import load_indoor_map
from wheelchair_navigation.routing import PROTOTYPE_PROFILES, evaluate_route

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / 'results/observation_stage_d4_exact'
REPORT = ROOT / 'docs/OBSERVATION_AWARE_EVALUATION.md'
HISTORY = ROOT / 'results/policy_d_primary_seed6010820_batch2/manifest.json'
LABELS = ('Short-like', 'Medium-like', 'Long-like')
PRIOR = (F(1, 3),) * 3
HEAVY = (F(1, 5), F(1, 5), F(3, 5))
COMPONENTS = tuple(d.discretized_uniform(a, b) for a, b in ((5, 15), (30, 90), (90, 270)))
OPTIONS = dict(deadline=240, common_detour_cap=60, decision_interval=10,
               request_cost=30, unresolved_cost=240, response_pmf=d.RESPONSE_PRIOR, success_probability=0.9)
METRICS = ('expected_delay', 'expected_requests', 'unresolved_probability', 'objective', 'reroute_probability')
POLICIES = (experiment.C20_REFERENCE, experiment.OBSERVATION_RULE, experiment.OBSERVATION_BAYES_D,
            experiment.TRUE_CATEGORY_ORACLE)
CONDITIONS = (
    ('primary_70', F(7, 10), F(7, 10), PRIOR, F(0)),
    ('secondary_90', F(9, 10), F(9, 10), PRIOR, F(0)),
    ('chance', F(1, 3), F(1, 3), PRIOR, F(0)),
    ('overconfidence', F(7, 10), F(9, 10), PRIOR, F(0)),
    ('underconfidence', F(9, 10), F(7, 10), PRIOR, F(0)),
    ('prior_shift', F(7, 10), F(7, 10), HEAVY, F(0)),
    ('missing_20pct', F(7, 10), F(7, 10), PRIOR, F(1, 5)),
)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def source_inputs():
    paths = [*sorted((ROOT / 'src').rglob('*.py')), *sorted((ROOT / 'tests').rglob('*.py')),
             *sorted((ROOT / 'docs').glob('*.md')), ROOT / 'AGENTS.md', ROOT / 'README.md', ROOT / 'SPRINT1.md']
    paths += sorted(p for p in (ROOT / 'results').rglob('*') if p.is_file() and not p.is_relative_to(DEFAULT_OUTPUT))
    paths += [ROOT / p for p in ('data/assisted_care_map.json', 'data/open_rmf_clinic_l1.json',
                                'data/open_rmf_clinic_l1_prototype_overlay.json')]
    return {str(p.relative_to(ROOT)): digest(p) for p in paths if p != REPORT}


def git_state():
    commands = (('head', ['rev-parse', 'HEAD']), ('tags', ['show-ref', '--tags']),
                ('tracked_diff', ['diff', '--binary']), ('staging', ['diff', '--cached', '--binary']))
    return {name: sha256(subprocess.check_output(['git', '-C', str(ROOT), *args])).hexdigest()
            for name, args in commands}


def channel(accuracy):
    return tuple(tuple(accuracy if k == o else (1-accuracy)/2 for o in range(3)) for k in range(3))


@lru_cache(maxsize=None)
def pmf(weights):
    return d.mixture(COMPONENTS, tuple(map(float, weights)))


def truth_branches(prior, accuracy, missing):
    matrix = channel(accuracy)
    branches = []
    for o, label in enumerate(LABELS):
        likelihood = sum(prior[k] * matrix[k][o] for k in range(3))
        weights = tuple(prior[k] * matrix[k][o] / likelihood for k in range(3))
        branches.append((label, (1-missing)*likelihood, weights))
    if missing:
        branches.append(('Unknown', missing, prior))
    assert sum(probability for _, probability, _ in branches) == 1
    return branches


def schedule_record(schedule):
    return {key: None if value == inf else value for key, value in asdict(schedule).items()}


def schedule_text(schedule):
    if schedule is None:
        return 'none'
    return '(' + ','.join('never' if schedule[k] is None else str(schedule[k]) for k in ('t_help', 't_reroute')) + ')'


def eligible_schedules(facts):
    epochs = tuple(range(0, 240, 10))
    allowed = (facts['alternative_status'] == 'admissible'
               and facts['alternative_time']-facts['original_time'] <= 60)
    reroutes = tuple(t for t in epochs if allowed and t+facts['alternative_time'] <= 240)
    # Inventory only; selection and optimization remain in the frozen project APIs.
    schedules = [d.Schedule()] + [d.Schedule(h) for h in epochs]
    schedules += [d.Schedule(t_reroute=r) for r in reroutes]
    schedules += [d.Schedule(h, r) for r in reroutes for h in epochs if h < r]
    return schedules, reroutes


def contexts_from_saved_graphs():
    saved = json.loads(HISTORY.read_text())
    contexts, evidence = [], []
    assert saved['policy_settings']['common_detour_cap'] == 60
    assert saved['policy_settings']['decision_interval'] == 10
    assert saved['dataset']['speed_m_per_s'] == 0.5
    for scenario in saved['scenarios']:
        graph = load_indoor_map(ROOT/scenario['map'],
                                overlay=ROOT/scenario['overlay'] if scenario['overlay'] else None)
        profile = PROTOTYPE_PROFILES[scenario['profile']]
        case = dict(graph=graph, profile=profile, scenario=scenario)
        signature = experiment._case_signature(case)
        assert signature == saved['case_signatures'][scenario['id']]
        original = evaluate_route(graph, scenario['original_route'], profile)
        assert original.availability_status == 'known' and original.generalized_cost is not None
        assert original.distance == scenario['original_distance_m']
        alternative = None
        if scenario['alternative_route'] is not None:
            alternative = evaluate_route(graph, scenario['alternative_route'], profile)
            assert alternative.availability_status == 'known' and alternative.generalized_cost is not None
            assert alternative.distance == scenario['alternative_distance_m']
            blocked = frozenset(scenario['blocked_edge'])
            assert all(frozenset(edge) != blocked for edge in zip(alternative.nodes, alternative.nodes[1:]))
        facts = dict(original_time=original.distance/0.5,
                     alternative_time=None if alternative is None else alternative.distance/0.5,
                     alternative_status='unavailable' if alternative is None else 'admissible')
        assert facts['original_time'] == scenario['baseline_travel_time_s']
        contexts.append(dict(id=scenario['id'], kind='historical_graph', facts=facts))
        profile_record = asdict(profile)
        profile_record['untraversable_surfaces'] = sorted(profile.untraversable_surfaces)
        evidence.append(dict(scenario=scenario, case_signature=signature, mobility_profile=profile_record))
    for name, original, alternative in (('analytical_6_11', 6, 11), ('analytical_120_160', 120, 160),
                                         ('analytical_180_230', 180, 230)):
        contexts.append(dict(id=name, kind='analytical_only', facts=dict(
            original_time=original, alternative_time=alternative, alternative_status='admissible')))
    return contexts, evidence


def weighted(values):
    values = tuple(values)
    return tuple(fsum(float(weight)*metrics[i] for weight, metrics in values) for i in range(len(METRICS)))


def independent_enumeration(facts, schedule, natural):
    totals = [[] for _ in METRICS]
    h, r = schedule.t_help, schedule.t_reroute
    xs = ((x, p) for x, p in enumerate(natural) if p)
    ys = tuple((y, p) for y, p in enumerate(d.RESPONSE_PRIOR) if p)
    for (x, px), (y, py), (success, ps) in product(xs, ys, ((True, 0.9), (False, 0.1))):
        clear = min(x, h+y if success else inf)
        rerouted = clear > r
        arrival = r+facts['alternative_time'] if rerouted else clear+facts['original_time']
        delay = max(0, min(arrival, 240)-facts['original_time'])
        request = int(h != inf and x > h and h < r)
        unresolved = int(arrival > 240)
        metrics = (delay, request, unresolved, delay+30*request+240*unresolved, int(rerouted))
        for bucket, value in zip(totals, metrics):
            bucket.append(px*py*ps*value)
    return tuple(fsum(bucket) for bucket in totals)


def write_csv(path, rows):
    with path.open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: canonical(value) if isinstance(value, (tuple, list, dict)) else value
                             for key, value in row.items()})


def write_checksums(output):
    paths = sorted(p for p in output.iterdir() if p.is_file() and p.name != 'checksums.sha256')
    script = Path(__file__).resolve()
    if script not in paths:
        paths.append(script)
    if REPORT.exists():
        paths.append(REPORT)
    def display(path):
        return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
    (output/'checksums.sha256').write_text(''.join(f'{digest(p)}  {display(p)}\n' for p in paths))


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    names = ('results.json', 'metrics.csv', 'comparisons.csv', 'selected_schedules.csv',
             'eligible_schedules.json', 'selected_schedules.md', 'manifest.json', 'input_integrity.json', 'checksums.sha256')
    if any((output/name).exists() for name in names):
        raise SystemExit('Refusing to overwrite an existing run; choose a new --output directory.')
    input_hashes, original_git = source_inputs(), git_state()
    contexts, graph_evidence = contexts_from_saved_graphs()
    grids = {c['id']: eligible_schedules(c['facts']) for c in contexts}
    optimized, evaluated, fallback_audits = {}, {}, {}
    optimizer_calls = candidate_evaluations = marginal_error = 0
    schedule_rows, metric_rows, comparison_rows, checks = [], [], [], []

    def optimize(context, natural):
        nonlocal optimizer_calls, candidate_evaluations
        key = context['id'], natural
        if key not in optimized:
            if optimizer_calls >= 99:
                raise RuntimeError('Optimizer budget would reach 100; stop for scope review.')
            optimizer_calls += 1
            candidate_evaluations += len(grids[context['id']][0])
            result = d.optimize_schedule(**context['facts'], **OPTIONS, natural_pmf=natural)
            assert result.status == 'optimized'
            assert result.evaluation.schedule in grids[context['id']][0]
            optimized[key] = result.evaluation
        return optimized[key]

    def evaluate(context, schedule, natural):
        key = context['id'], schedule, natural
        if key not in evaluated:
            result = d.evaluate_schedule(schedule, **context['facts'], **OPTIONS, natural_pmf=natural)
            evaluated[key] = tuple(getattr(result, key) for key in METRICS)
        return evaluated[key]

    def audit_fallback(context, schedule, assumed, true_natural):
        key = context['id'], schedule, assumed, true_natural
        if key in fallback_audits:
            return fallback_audits[key]
        affected = []
        for tick in range(0, 240, 10):
            if tick > schedule.t_reroute:
                break
            request = schedule.t_help if schedule.t_help < tick else None
            probability = d.survival(true_natural, tick)
            if request is not None:
                probability *= 0.1 + 0.9*d.survival(d.RESPONSE_PRIOR, tick-request)
            if probability > 0:
                fallback = d.model_mismatch_fallback(**context['facts'], observed_time=tick,
                    request_time=request, deadline=240, common_detour_cap=60,
                    natural_pmf=assumed, response_pmf=d.RESPONSE_PRIOR, success_probability=0.9)
                if fallback is not None:
                    affected.append(dict(time=tick, reason=fallback.reason, action=fallback.action))
        fallback_audits[key] = affected
        return affected

    for context in contexts:
        facts = context['facts']
        global_d = optimize(context, d.NATURAL_PRIOR).schedule
        c20 = experiment.select_observation_recovery(experiment.C20_REFERENCE, 'Unknown', **facts)['schedule']
        oracles = [experiment.select_true_category_oracle(k) for k in range(3)]
        for condition, true_a, assumed_a, true_prior, missing in CONDITIONS:
            branches = truth_branches(true_prior, true_a, missing)
            true_global = pmf(true_prior)
            marginal = [fsum(float(p)*pmf(w)[tick] for _, p, w in branches) for tick in range(271)]
            marginal_error = max(marginal_error, max(abs(x-y) for x, y in zip(marginal, true_global)))
            rows = {}
            policy_order = (*POLICIES, 'GLOBAL_PRIOR_D', *(['TRUE_PRIOR_D'] if condition == 'prior_shift' else []))
            for policy in policy_order:
                selected = []
                if policy in ('GLOBAL_PRIOR_D', 'TRUE_PRIOR_D'):
                    model = d.NATURAL_PRIOR if policy == 'GLOBAL_PRIOR_D' else true_global
                    schedule = global_d if policy == 'GLOBAL_PRIOR_D' else optimize(context, model).schedule
                    selected.append(('no_observation', F(1), schedule, true_prior, model, 'global_prior'))
                elif policy == experiment.TRUE_CATEGORY_ORACLE:
                    for k, selection in enumerate(oracles):
                        schedule = optimize(context, selection['natural_pmf']).schedule
                        weights = tuple(F(int(j == k)) for j in range(3))
                        selected.append((f'true_category_{k}', true_prior[k], schedule, weights,
                                         selection['natural_pmf'], selection['adapter_status']))
                else:
                    assumed_matrix = tuple(tuple(map(float, row)) for row in channel(assumed_a))
                    for label, probability, true_weights in branches:
                        selection = experiment.select_observation_recovery(policy, label, **facts,
                            prior=tuple(map(float, PRIOR)), assumed_confusion=assumed_matrix)
                        model = selection['natural_pmf']
                        schedule = (optimize(context, model).schedule if model is not None else selection['schedule'])
                        selected.append((label, probability, schedule, true_weights, model, selection['adapter_status']))
                values, changed_c20, changed_global, affected = [], 0.0, 0.0, []
                for label, probability, schedule, true_weights, model, status in selected:
                    true_natural = pmf(true_weights)
                    metrics = evaluate(context, schedule, true_natural)
                    component_average = weighted((w, evaluate(context, schedule, component))
                                                 for w, component in zip(true_weights, COMPONENTS))
                    assert max(abs(a-b) for a, b in zip(metrics, component_average)) < 1e-9
                    fallback = [] if model is None else audit_fallback(context, schedule, model, true_natural)
                    affected.extend(fallback)
                    values.append((probability, metrics))
                    changed_c20 += float(probability)*(schedule != c20)
                    changed_global += float(probability)*(schedule != global_d)
                    schedule_rows.append(dict(context=context['id'], condition=condition, policy=policy,
                        information=label, information_probability=float(probability),
                        true_conditional_weights=tuple(map(float, true_weights)), adapter_status=status,
                        schedule=schedule_record(schedule), fallback_implications=fallback,
                        **dict(zip(METRICS, metrics))))
                metrics = weighted(values)
                observes = policy in (experiment.OBSERVATION_RULE, experiment.OBSERVATION_BAYES_D)
                row = dict(context=context['id'], condition=condition, policy=policy,
                    privileged=policy == experiment.TRUE_CATEGORY_ORACLE, acquisition_attempts=int(observes),
                    plan_change_probability_vs_c20=changed_c20, plan_change_probability_vs_global_d=changed_global,
                    interpretation='schedule_level_only' if affected else 'executed_policy_expectation_under_model',
                    fallback_implications=affected, **dict(zip(METRICS, metrics)))
                row.update({f'J_cost_{cost}': metrics[3]+cost*int(observes) for cost in (0, 1, 3, 5, 10)})
                metric_rows.append(row)
                rows[policy] = row
            assert rows[experiment.TRUE_CATEGORY_ORACLE]['objective'] <= min(r['objective'] for r in rows.values())+1e-9
            if condition in ('primary_70', 'secondary_90', 'chance'):
                assert rows[experiment.OBSERVATION_BAYES_D]['objective'] <= rows['GLOBAL_PRIOR_D']['objective']+1e-9
            if condition == 'chance':
                assert abs(rows[experiment.OBSERVATION_BAYES_D]['objective']-rows['GLOBAL_PRIOR_D']['objective']) < 1e-9
            pairs = [(experiment.C20_REFERENCE, experiment.OBSERVATION_RULE),
                     (experiment.C20_REFERENCE, experiment.OBSERVATION_BAYES_D),
                     (experiment.OBSERVATION_RULE, experiment.OBSERVATION_BAYES_D),
                     (experiment.OBSERVATION_RULE, experiment.TRUE_CATEGORY_ORACLE),
                     (experiment.OBSERVATION_BAYES_D, experiment.TRUE_CATEGORY_ORACLE),
                     ('GLOBAL_PRIOR_D', experiment.OBSERVATION_BAYES_D)]
            if condition == 'prior_shift':
                pairs.append(('TRUE_PRIOR_D', experiment.OBSERVATION_BAYES_D))
            for reference, policy in pairs:
                ref, current = rows[reference], rows[policy]
                gain = ref['objective']-current['objective']
                deltas = {f'delta_{key}': current[key]-ref[key] for key in METRICS}
                risk = gain > 1e-10 and deltas['delta_unresolved_probability'] > 1e-12
                comparison_rows.append(dict(context=context['id'], condition=condition, reference=reference,
                    policy=policy, gross_J_gain=gain, break_even_observation_cost=(gain if reference in (
                        experiment.C20_REFERENCE, 'GLOBAL_PRIOR_D', 'TRUE_PRIOR_D') else None),
                    same_metrics=max(abs(ref[k]-current[k]) for k in METRICS) < 1e-10,
                    J_gain_with_increased_unresolved=risk,
                    materiality_reference_J=1, meets_materiality_reference=gain >= 1,
                    **{f'net_J_gain_cost_{cost}': ref[f'J_cost_{cost}']-current[f'J_cost_{cost}']
                       for cost in (0, 1, 3, 5, 10)}, **deltas))
        # Twelve independent finite-outcome checks, with no production survival formulas.
        for selection, schedule, natural in (
            ('global_prior_d', global_d, d.NATURAL_PRIOR),
            ('bayes_short_70', next(d.Schedule(**{k: inf if v is None else v for k, v in r['schedule'].items()})
                for r in schedule_rows if r['context'] == context['id'] and r['condition'] == 'primary_70'
                and r['policy'] == experiment.OBSERVATION_BAYES_D and r['information'] == 'Short-like'),
             pmf((F(7, 10), F(3, 20), F(3, 20)))),
        ):
            independent = independent_enumeration(facts, schedule, natural)
            error = max(abs(a-b) for a, b in zip(independent, evaluate(context, schedule, natural)))
            assert error < 1e-9
            checks.append(dict(context=context['id'], selection=selection, max_absolute_error=error))

    missing_status = experiment.posterior_natural_model(None, prior=(1/3,)*3,
        assumed_confusion=((1, 0, 0), (0, 1, 0), (0, 0, 1)))['status']
    impossible_status = experiment.posterior_natural_model('Long-like', prior=(1/3,)*3,
        assumed_confusion=((1, 0, 0), (1, 0, 0), (1, 0, 0)))['status']
    assert missing_status == 'missing_prior' and impossible_status == 'impossible_observation_prior'
    assert optimizer_calls == 66 and candidate_evaluations == 7755
    assert marginal_error < 1e-12
    assert source_inputs() == input_hashes and git_state() == original_git
    verification = dict(optimizer_calls=optimizer_calls, candidate_evaluations=candidate_evaluations,
        evaluator_calls=len(evaluated), fallback_audit_cases=len(fallback_audits),
        affected_fallback_audits=sum(bool(v) for v in fallback_audits.values()),
        independent_enumerations=checks, posterior_marginal_max_error=marginal_error,
        missing_status=missing_status, impossible_status=impossible_status,
        historical_inputs_unchanged=True, git_state_unchanged=True,
        simulator_calls=0, random_draws=0, graph_mutations=0)
    conditions = [dict(id=name, true_accuracy=float(ta), assumed_accuracy=float(aa),
        true_prior=tuple(map(float, prior)), assumed_prior=(1/3,)*3, missing_probability=float(missing),
        true_confusion=channel(ta), assumed_confusion=channel(aa))
        for name, ta, aa, prior, missing in CONDITIONS]
    for row in conditions:
        row['true_confusion'] = [list(map(float, x)) for x in row['true_confusion']]
        row['assumed_confusion'] = [list(map(float, x)) for x in row['assumed_confusion']]
    results = dict(contexts=contexts, graph_evidence=graph_evidence, conditions=conditions,
                   metrics=metric_rows, comparisons=comparison_rows, selected_schedules=schedule_rows,
                   verification=verification)
    with (output/'results.json').open('x') as stream:
        stream.write(json.dumps(results, indent=2, allow_nan=False)+'\n')
    for filename, rows in (('metrics.csv', metric_rows), ('comparisons.csv', comparison_rows),
                            ('selected_schedules.csv', schedule_rows)):
        write_csv(output/filename, rows)
    inventory = {key: dict(schedule_count=len(value[0]), permitted_reroute_epochs=value[1],
                           schedules=[schedule_record(s) for s in value[0]]) for key, value in grids.items()}
    with (output/'eligible_schedules.json').open('x') as stream:
        stream.write(json.dumps(inventory, indent=2)+'\n')
    lines = ['# Frozen D4 schedules', '', 'Timers are (help, reroute), in seconds. Labels are public observations.', '',
             '| Context | Condition | Policy | Information | Probability | Schedule |', '|---|---|---|---|---:|---|']
    lines += [f"| {r['context']} | {r['condition']} | {r['policy']} | {r['information']} | "
              f"{r['information_probability']:.9f} | {schedule_text(r['schedule'])} |" for r in schedule_rows]
    (output/'selected_schedules.md').write_text('\n'.join(lines)+'\n')
    (output/'input_integrity.json').write_text(json.dumps(input_hashes, indent=2, sort_keys=True)+'\n')
    tree = ast.parse((ROOT/'src/wheelchair_navigation/recovery_experiment.py').read_text())
    selector_hashes = {node.name: sha256(ast.dump(node).encode()).hexdigest() for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name in (
                          'posterior_natural_model', 'select_observation_recovery', 'select_true_category_oracle')}
    manifest = dict(stage='Observation-Aware Recovery D4 frozen exact evaluation',
        python_version=platform.python_version(), networkx_version=nx.__version__,
        analysis_script_sha256=digest(Path(__file__).resolve()), frozen_selector_ast_sha256=selector_hashes,
        primary_manifest=str(HISTORY.relative_to(ROOT)), primary_manifest_sha256=digest(HISTORY),
        report=str(REPORT.relative_to(ROOT)), git_state_sha256=original_git,
        counts=dict(metric_rows=len(metric_rows), comparison_rows=len(comparison_rows), schedule_rows=len(schedule_rows)),
        assumptions=dict(deadline=240, decision_interval=10, common_detour_cap=60, request_cost=30,
            unresolved_cost=240, success_probability=0.9, acquisition_costs=(0, 1, 3, 5, 10),
            primary_acquisition_cost=1, oracle_acquisition_cost=0, materiality_reference_J=1,
            natural_components=((5, 15), (30, 90), (90, 270)), caregiver_response_pmf=d.RESPONSE_PRIOR,
            note='All durations, observation channels and costs are synthetic; graph routes retain their original provenance.'),
        graph_context_method='Saved route facts, matching graph/profile case signatures, read-only evaluate_route checks; '
                             'no new planner searches or graph edits. No-alternative status reuses the verified historical case.',
        difference_convention='Positive gain is reference J minus policy J; metric deltas are policy minus reference.',
        cost_convention='Both observation policies pay per attempt, including Unknown; C20/global D pay zero; oracle is free and privileged.',
        plan_change_definition='Probability that the canonical onset timer pair differs from the named no-observation plan; '
                               'this is not the probability of different executed actions.',
        fallback_method='Check model_mismatch_fallback at every reachable still-blocked decision epoch before commitment; '
                        'a reachable override marks the result as schedule-level only.',
        verification=verification)
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False)+'\n')
    write_checksums(output)
    print(json.dumps(dict(optimizer_calls=optimizer_calls, candidate_evaluations=candidate_evaluations,
                          affected_fallback_audits=verification['affected_fallback_audits'],
                          rows=manifest['counts'], output=str(output)), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--checksums-only', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    if args.checksums_only:
        write_checksums(output)
        return
    def forbidden(*args, **kwargs):
        raise AssertionError('D4 forbids simulator calls and random sampling')
    with patch.multiple(experiment, simulate_episode=forbidden, sample_dataset=forbidden,
                        sample_episodes=forbidden, _draw_mixture=forbidden, Random=forbidden):
        run(output)


if __name__ == '__main__':
    main()
