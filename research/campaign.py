"""Run G1 code inheritance, G2 memory-only inheritance, G3 both. Public data only."""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .common import ENV, ROOT, digest, read, sha, verify_upstream, write
from .evaluate import assess, better, validate_source
from .memory import H0, select, validate

ARMS = ['G1_algorithm', 'G2_memory', 'G3_combined']


def build_context(arm, best_source, base_source, baseline, best_summary, history, policy, protocol):
    source = base_source if arm == 'G2_memory' else best_source
    active = H0 if arm == 'G1_algorithm' else policy
    context = {'arm': arm, 'source_parent': 'B0' if arm == 'G2_memory' else 'incumbent',
            'source_sha256': digest(source), 'source': source, 'baseline': baseline,
            # G2 receives baseline score and history but no selected candidate code or best-candidate feedback.
            'source_feedback': baseline if arm == 'G2_memory' else best_summary,
            'memory_policy': active, 'memory_policy_sha256': digest(active),
            'history': select(history, active, protocol['history_byte_limit']),
            'counterfactual_H0_history': select(history, H0, protocol['history_byte_limit'])}
    if protocol.get('research_brief'):
        context['research_brief'] = protocol['research_brief']
        context['solver_trial'] = len(history) + 1
        plan = protocol.get('algorithm_plan', [])
        if plan:
            context['shared_trial_focus'] = plan[min(len(history), len(plan)-1)]
    return context


def prompt(kind, context):
    instruction = (
        'Return exactly a JSON object with hypothesis (string), expected_effect (string), source (complete Python source). '
        'Implement solve(data)->{"colorings": [list[int], ...]}, preserving instance order. '
        'Each graph has n_vertices, edges, target_k and ref_max_iters. Minimize conflicting edges; colors 0..target_k-1. '
        'Per graph 45s hard cap; return earlier. Python stdlib numerical modules and numpy only; immutable gc_lib is supplied. '
        'No filesystem, network, subprocess, native-code generation, introspection, or changes to data/scoring. '
        'Use only the supplied context; no tools. '
        'Make one small, concrete change for this trial; do not attempt an exhaustive redesign or solve the research problem in one response. '
        'Keep the hypothesis concise and return the complete source promptly. '
    ) if kind == 'solver' else (
        'Return exactly a JSON object with hypothesis (string), policy (JSON object). '
        'Improve which experiment history is shown to later proposals. Only policy keys from memory_policy may change. '
        'mode: recent or priority; priority: permutation of invalid,regressed,tied,accepted; recent_slots: integer 0..3; '
        'deduplicate: boolean; summary_fields: subset of hypothesis,category,delta_conflicts,failure_detail,seconds, '
        'including hypothesis,category,delta_conflicts. Max 3 records and 3500 bytes are fixed outside the policy. '
        'No executable templates or tools. Lower conflicts is better; negative delta_conflicts means improvement. '
    )
    if kind == 'solver' and context.get('research_brief'):
        instruction = instruction.replace(
            'Make one small, concrete change for this trial; do not attempt an exhaustive redesign or solve the research problem in one response. ',
            'Substantial algorithm redesign is allowed. Follow the shared trial focus, use actual '
            'numpy vectorization rather than seed-only tuning, and keep a best-so-far valid coloring. '
            'Implement all helpers in this single source. Reserve at least 4 seconds of headroom '
            'within the 45-second cap, including initialization; do not spawn processes. ')
    # The counterfactual is audit-only and is not supplied to model.
    supplied = {k: v for k, v in context.items() if k != 'counterfactual_H0_history'}
    return instruction + '\nCONTEXT:\n' + json.dumps(supplied, ensure_ascii=False, indent=2)


def parse_response(text):
    text = text.strip()
    if text.startswith('```'):
        text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    return json.loads(text)


def propose(kind, folder, protocol_file, protocol, backend, source, remaining):
    if backend == 'fixture':
        result = ({'hypothesis': 'Fixture identity proposal; no model inference',
                   'expected_effect': 'Identical output expected', 'source': source}
                  if kind == 'solver' else
                  {'hypothesis': 'Fixture priority ordering; mechanism check only',
                   'policy': {**H0, 'mode': 'priority', 'recent_slots': 0,
                              'priority': ['accepted', 'invalid', 'regressed', 'tied'],
                              'summary_fields': H0['summary_fields'] + ['seconds']}})
        write(folder / 'fixture_proposal.json', result)
        return result
    command = [sys.executable, '-m', 'research.harness_worker', '--call-dir', str(folder),
               '--protocol', str(protocol_file)]
    start = time.perf_counter()
    proc = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding='utf-8', start_new_session=os.name != 'nt',
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    try:
        stdout, stderr = proc.communicate(timeout=min(protocol['proposal_timeout_seconds'], remaining))
    except subprocess.TimeoutExpired:
        # Target only the process tree this call created; do not kill unrelated runtimes.
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True)
        else:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        raise RuntimeError('Harness proposal timed out; no automatic retry')
    (folder/'process_stdout.txt').write_text(stdout, encoding='utf-8')
    # SDK errors may include provider responses; strip configured secret before persistence.
    secret = os.environ.get('DEEPSEEK_API_KEY', '')
    err = stderr.replace(secret, '[REDACTED]') if secret else stderr
    (folder/'process_stderr.txt').write_text(err, encoding='utf-8')
    write(folder/'process.json', {'exit_code': proc.returncode, 'seconds': time.perf_counter()-start})
    if proc.returncode:
        raise RuntimeError('Harness failed; inspect redacted process_stderr.txt, no automatic retry')
    return parse_response((folder/'response.txt').read_text(encoding='utf-8'))


def fixture_graphs():
    return [{'name': 'fixture_triangle', 'n_vertices': 3, 'n_edges': 3,
             'edges': [[0, 1], [1, 2], [0, 2]], 'target_k': 2, 'ref_max_iters': 8},
            {'name': 'fixture_square', 'n_vertices': 4, 'n_edges': 4,
             'edges': [[0, 1], [1, 2], [2, 3], [3, 0]], 'target_k': 2, 'ref_max_iters': 8}]


def run_arm(folder, arm, protocol, protocol_file, backend, graphs, baseline):
    folder.mkdir()
    base_source = (ENV/'methods/main/solver.py').read_text(encoding='utf-8')
    best_source, best_summary, best_name = base_source, baseline['summary'], 'B0'
    policy, history, requests = json.loads(json.dumps(H0)), [], []
    updated = False
    start = time.perf_counter()
    state = {'arm': arm, 'status': 'running', 'requests': requests, 'best_artifact': best_name,
             'history': history, 'policy': policy, 'best_summary': best_summary}
    write(folder/'state.json', state)
    for slot in range(1, protocol['requests_per_arm']+1):
        remaining = protocol['wall_seconds_per_arm'] - (time.perf_counter()-start)
        if remaining <= len(graphs)*protocol['per_graph_seconds'] + 5:
            state['status'] = 'wall_budget_exhausted'; break
        kind = ('policy' if arm != 'G1_algorithm' and not updated
                and len(history) >= protocol['policy_update_after_solver_trials']
                and slot < protocol['requests_per_arm'] else 'solver')
        call = folder/'calls'/f'{slot:02d}_{kind}'; call.mkdir(parents=True)
        context = build_context(arm, best_source, base_source, baseline['summary'], best_summary,
                                history, policy, protocol)
        write(call/'input_context.json', context)
        request_text = prompt(kind, context)
        (call/'prompt.txt').write_text(request_text, encoding='utf-8')
        row = {'request': slot, 'kind': kind, 'status': 'attempted',
               'prompt_sha256': sha(call/'prompt.txt'), 'source_sha256': context['source_sha256'],
               'selection_comparator': best_name, 'policy_sha256': context['memory_policy_sha256'],
               'history_changed_vs_H0': context['history'] != context['counterfactual_H0_history']}
        requests.append(row); write(folder/'state.json', state)  # Failed calls consume the slot.
        print(folder.name, arm, f'{slot}/{protocol["requests_per_arm"]}', kind, flush=True)
        backend_failed = False
        try:
            result = propose(kind, call, protocol_file, protocol, backend, context['source'],
                             remaining - len(graphs)*protocol['per_graph_seconds'] - 5)
            write(call/'proposal.json', result)
            if (not isinstance(result, dict) or not isinstance(result.get('hypothesis'), str)
                    or not result['hypothesis'].strip() or len(result['hypothesis']) > 2000):
                raise ValueError('Proposal must include a string hypothesis')
            row['hypothesis'] = result['hypothesis'][:2000]
            if kind == 'policy':
                updated = True
                if set(result) != {'hypothesis', 'policy'}:
                    raise ValueError('Policy proposal has unexpected fields')
                proposed = validate(result['policy'])
                row['policy_changed'] = proposed != policy
                policy = proposed
                row.update(status='policy_valid', policy_after_sha256=digest(policy))
                write(call/'accepted_policy.json', policy)
            else:
                if set(result) != {'hypothesis', 'expected_effect', 'source'}:
                    raise ValueError('Solver proposal has unexpected fields')
                if not isinstance(result['expected_effect'], str) or len(result['expected_effect']) > 3000:
                    raise ValueError('expected_effect must be a bounded string')
                validate_source(result['source'])
                candidate = call/'candidate.py'; candidate.write_text(result['source'], encoding='utf-8')
                evaluation = assess(candidate, graphs, call/'evaluation', protocol['per_graph_seconds'])
                candidate_summary = evaluation['summary']
                accepted = better(candidate_summary, best_summary)
                current_total = best_summary['total_conflicts']
                delta = (candidate_summary['total_conflicts'] - current_total
                         if candidate_summary['total_conflicts'] is not None and current_total is not None else None)
                category = ('invalid' if candidate_summary['failures'] else 'accepted' if accepted
                            else 'tied' if delta == 0 else 'regressed')
                if accepted:
                    best_source, best_summary, best_name = result['source'], candidate_summary, f'C{slot}'
                row.update(status='evaluated', accepted=accepted, category=category,
                           summary=candidate_summary, delta_conflicts=delta)
        except RuntimeError as exc:
            row.update(status='backend_failed', failure_detail=str(exc)); backend_failed = True
        except (ValueError, SyntaxError, TypeError, KeyError, OSError) as exc:
            row.update(status='invalid', failure_detail=type(exc).__name__ + ': ' + str(exc)[:500])
        if kind == 'policy':
            updated = True  # Invalid update is charged and not retried.
        else:
            history.append({'trial': len(history)+1, 'hypothesis': row.get('hypothesis', 'Invalid proposal'),
                            'category': row.get('category', 'invalid'), 'delta_conflicts': row.get('delta_conflicts'),
                            'failure_detail': row.get('failure_detail', ''),
                            'seconds': row.get('summary', {}).get('seconds')})
        write(call/'result.json', row)
        state.update(best_artifact=best_name, best_summary=best_summary, policy=policy)
        write(folder/'state.json', state)
        if backend_failed:
            state['status'] = 'needs_backend_attention'; break
    else:
        state['status'] = 'complete'
    state['seconds'] = time.perf_counter()-start
    write(folder/'state.json', state)
    frozen = folder/'frozen'; (frozen/'methods/main').mkdir(parents=True)
    (frozen/'methods/main/solver.py').write_text(best_source, encoding='utf-8')
    shutil.copyfile(ENV/'methods/main/gc_lib.py', frozen/'methods/main/gc_lib.py')
    write(frozen/'memory_policy.json', policy)
    write(frozen/'protocol.json', protocol)
    shutil.copyfile(ROOT/'source_manifest.json', frozen/'source_manifest.json')
    write(frozen/'artifact.json', {'arm': arm, 'selected': best_name, 'dev_summary': best_summary,
          'backend': backend, 'research_status': state['status'],
          'note': 'Memory policy is research provenance, not an extra hidden-data research loop'})
    write(frozen/'manifest.json', {str(p.relative_to(frozen)).replace('\\', '/'): sha(p)
                                 for p in frozen.rglob('*') if p.is_file()})
    return state


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--name', required=True)
    p.add_argument('--protocol', type=Path, default=ROOT/'research/protocol.smoke.json')
    p.add_argument('--backend', choices=['harness', 'fixture'], default='harness')
    p.add_argument('--fixture-data', action='store_true', help='Tiny synthetic mechanism checks, never task results')
    args = p.parse_args()
    if not args.name or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in args.name):
        raise SystemExit('Use a unique ASCII campaign name')
    if args.backend == 'harness' and not os.environ.get('DEEPSEEK_API_KEY'):
        raise SystemExit('No DEEPSEEK_API_KEY configured; no model requests sent')
    if args.fixture_data and args.backend != 'fixture':
        raise SystemExit('Synthetic fixture data is only allowed with fixture backend')
    protocol = read(args.protocol)
    for key in ['requests_per_arm', 'policy_update_after_solver_trials', 'history_byte_limit',
                'proposal_timeout_seconds', 'wall_seconds_per_arm', 'max_output_tokens', 'repeats']:
        if type(protocol.get(key)) is not int or protocol[key] <= 0:
            raise SystemExit('Invalid positive integer budget: ' + key)
    if protocol['per_graph_seconds'] != 45 or protocol['history_byte_limit'] != 3500:
        raise SystemExit('Keep shared 45-second graph cap and 3500-byte memory limit')
    if not isinstance(protocol['graph_names'], list) or len(protocol['graph_names']) != len(set(protocol['graph_names'])):
        raise SystemExit('Graph selection must be a list without duplicates')
    if protocol['requests_per_arm'] < protocol['policy_update_after_solver_trials'] + 2:
        raise SystemExit('Reserve one policy call and at least one following solver call')
    source_manifest = verify_upstream()
    campaign = ROOT/'campaigns'/args.name; campaign.mkdir(parents=True, exist_ok=False)
    protocol = {**protocol, 'backend': args.backend,
                'phase': ('fixture integration only; not model research' if args.backend == 'fixture' else protocol['phase'])}
    write(campaign/'protocol.json', protocol)
    write(campaign/'provenance.json', {'upstream': source_manifest, 'backend': args.backend,
          'fixture_data': args.fixture_data, 'created_utc': datetime.now(timezone.utc).isoformat(),
          'infrastructure': {p.name: sha(p) for p in (ROOT/'research').glob('*') if p.is_file()}})
    shutil.copytree(ROOT/'research', campaign/'infrastructure', ignore=shutil.ignore_patterns('__pycache__'))
    visible = read(ENV/'data/visible.json')['instances']
    graphs = fixture_graphs() if args.fixture_data else [g for g in visible if g['name'] in protocol['graph_names']]
    if not graphs or (not args.fixture_data and len(graphs) != len(protocol['graph_names'])):
        raise SystemExit('Unknown or empty graph selection')
    write(campaign/'public_graphs_used.json', {'instances': graphs, 'fixture': args.fixture_data})
    baseline = assess(ENV/'methods/main/solver.py', graphs, campaign/'baseline', protocol['per_graph_seconds'])
    if baseline['summary']['failures']:
        raise SystemExit('Baseline failed; do not start research')
    baseline_frozen = campaign/'baseline/frozen'
    (baseline_frozen/'methods/main').mkdir(parents=True)
    for n in ['solver.py', 'gc_lib.py']:
        shutil.copyfile(ENV/'methods/main'/n, baseline_frozen/'methods/main'/n)
    write(baseline_frozen/'manifest.json', {str(q.relative_to(baseline_frozen)).replace('\\', '/'): sha(q)
                                         for q in baseline_frozen.rglob('*') if q.is_file()})
    states = []
    for repeat in range(protocol['repeats']):
        order = ARMS[repeat % 3:] + ARMS[:repeat % 3]
        for arm in order:
            state = run_arm(campaign/f'{arm}_r{repeat+1}', arm, protocol, campaign/'protocol.json',
                            args.backend, graphs, baseline)
            states.append({'repeat': repeat+1, **state})
            if state['status'] == 'needs_backend_attention':
                write(campaign/'campaign_state.json', {'status': 'needs_backend_attention', 'runs': states})
                raise SystemExit('Backend failed; stopped entire campaign without additional model calls')
    rows = [{'arm': s['arm'], 'repeat': s['repeat'], 'status': s['status'],
             'requests': len(s['requests']), 'best_artifact': s['best_artifact'],
             'total_conflicts': s['best_summary']['total_conflicts'], 'seconds': s['seconds'],
             'policy_changes': sum(bool(r.get('policy_changed')) for r in s['requests']),
             'changed_history_followups': sum(r['kind']=='solver' and r['history_changed_vs_H0'] for r in s['requests'])}
            for s in states]
    write(campaign/'campaign_state.json', {'status': 'complete', 'runs': states})
    write(campaign/'summary.json', {'backend': args.backend, 'fixture_data': args.fixture_data,
          'phase': protocol['phase'], 'hidden_evaluated': False, 'baseline': baseline['summary'], 'runs': rows})
    with (campaign/'summary.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
    print('Campaign complete:', campaign, flush=True)


if __name__ == '__main__':
    main()
