"""Read-only in-container diagnostic probe on /app/data/visible.json.
Imports frozen /app/methods/main/solver.py without modifying any frozen file on disk,
optionally adjusts in-memory time budget / seed offset, runs each visible graph in an
isolated forked subprocess with hard timeout, validates coloring, and prints JSON.
"""
import argparse
import importlib.util
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

sys.path.insert(0, '/app/methods/main')


def load_solver(budget_sec: float | None, seed_offset: int):
    spec = importlib.util.spec_from_file_location('frozen_solver', '/app/methods/main/solver.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if budget_sec is not None:
        if hasattr(mod, 'GRAPH_BUDGET'):
            mod.GRAPH_BUDGET = float(budget_sec)
        elif hasattr(mod, 'TOTAL_CAP') and hasattr(mod, 'HEADROOM'):
            mod.TOTAL_CAP = float(budget_sec)
            mod.HEADROOM = 0.0
        elif hasattr(mod, 'CAP_SECONDS') and hasattr(mod, 'WALL_HEADROOM'):
            mod.CAP_SECONDS = float(budget_sec)
            mod.WALL_HEADROOM = 0.0
        elif hasattr(mod, 'WALL_BACKSTOP'):
            mod.WALL_BACKSTOP = float(budget_sec)
        else:
            raise RuntimeError('Unknown budget constant in solver.py')
    if seed_offset != 0:
        if hasattr(mod, 'SEED_BASE'):
            mod.SEED_BASE = int(mod.SEED_BASE) + int(seed_offset)
        elif hasattr(mod, 'SEED'):
            mod.SEED = int(mod.SEED) + int(seed_offset)
        else:
            raise RuntimeError('Unknown seed constant in solver.py')
    return mod


def _worker(inst, budget_sec, seed_offset, q):
    try:
        mod = load_solver(budget_sec, seed_offset)
        t0 = time.perf_counter()
        out = mod.solve({'instances': [inst]})
        dt = time.perf_counter() - t0
        q.put(('ok', out, dt))
    except Exception as e:
        q.put(('err', repr(e), 0.0))


def count_conflicts(color, n, k, edges):
    if not isinstance(color, (list, tuple)) or len(color) != n:
        return None, 'wrong_length'
    for c in color:
        if isinstance(c, bool) or not isinstance(c, int) or c < 0 or c >= k:
            return None, 'invalid_color'
    conf = 0
    for u, v in edges:
        if color[u] == color[v]:
            conf += 1
    return conf, 'ok'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--budget', type=float, default=None, help='Per-graph budget override in seconds (None = unmodified)')
    p.add_argument('--seed-offset', type=int, default=0, help='Integer offset added to SEED / SEED_BASE')
    args = p.parse_args()

    data = json.loads(Path('/app/data/visible.json').read_text(encoding='utf-8'))
    hard_cap = 45.0 if args.budget is None else min(45.0, float(args.budget) + 6.0)
    ctx = mp.get_context('fork')
    per_graph = []
    total_conf = 0
    ok_count = 0

    for inst in data['instances']:
        q = ctx.Queue()
        proc = ctx.Process(target=_worker, args=(inst, args.budget, args.seed_offset, q))
        t0 = time.perf_counter()
        proc.start()
        proc.join(hard_cap)
        if proc.is_alive():
            proc.terminate()
            proc.join(2.0)
            if proc.is_alive():
                proc.kill()
                proc.join()
            per_graph.append({'name': inst['name'], 'status': 'timeout', 'conflicts': None, 'seconds': round(time.perf_counter() - t0, 3)})
            continue
        if q.empty():
            per_graph.append({'name': inst['name'], 'status': 'crash', 'conflicts': None, 'seconds': round(time.perf_counter() - t0, 3)})
            continue
        kind, payload, dt = q.get()
        if kind != 'ok':
            per_graph.append({'name': inst['name'], 'status': f'error:{payload}', 'conflicts': None, 'seconds': round(dt, 3)})
            continue
        cols = payload.get('colorings') if isinstance(payload, dict) else None
        if not cols or len(cols) != 1:
            per_graph.append({'name': inst['name'], 'status': 'bad_return', 'conflicts': None, 'seconds': round(dt, 3)})
            continue
        conf, st = count_conflicts(cols[0], int(inst['n_vertices']), int(inst['target_k']), inst['edges'])
        if st != 'ok':
            per_graph.append({'name': inst['name'], 'status': st, 'conflicts': None, 'seconds': round(dt, 3)})
            continue
        per_graph.append({'name': inst['name'], 'status': 'ok', 'conflicts': conf, 'seconds': round(dt, 3)})
        total_conf += conf
        ok_count += 1

    print(json.dumps({
        'budget_override': args.budget,
        'seed_offset': args.seed_offset,
        'ok_graphs': ok_count,
        'total_graphs': len(data['instances']),
        'total_conflicts': total_conf if ok_count == len(data['instances']) else None,
        'per_graph': per_graph,
    }, ensure_ascii=False))


if __name__ == '__main__':
    main()
