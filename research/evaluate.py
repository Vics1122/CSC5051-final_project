"""Trusted PUBLIC development runner; not an official hidden verifier or hostile-code sandbox."""
import argparse
import ast
import csv
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .common import ENV, ROOT, read, sha, solver_environment, write

ALLOWED_IMPORTS = {'__future__', 'gc_lib', 'numpy', 'random', 'time', 'math', 'collections', 'heapq',
                   'itertools', 'functools', 'copy', 'statistics', 'bisect', 'array'}
FORBIDDEN = {'open', 'eval', 'exec', 'compile', '__import__', 'getattr', 'setattr',
             'delattr', 'globals', 'locals', 'vars', 'input', 'breakpoint'}


def validate_source(source):
    if not isinstance(source, str) or not 1 <= len(source) <= 80000:
        raise ValueError('Expected <=80000 characters of Python source')
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split('.')[0] not in ALLOWED_IMPORTS for a in node.names):
            raise ValueError('Import outside task development allowlist')
        if isinstance(node, ast.ImportFrom) and (node.level or not node.module or
                node.module.split('.')[0] not in ALLOWED_IMPORTS or any(a.name == '*' for a in node.names)):
            raise ValueError('Import outside task development allowlist')
        if isinstance(node, ast.Name) and (node.id in FORBIDDEN or node.id.startswith('__')):
            raise ValueError('Forbidden name: ' + node.id)
        if isinstance(node, ast.Attribute) and (node.attr.startswith('_') or node.attr in FORBIDDEN):
            raise ValueError('Forbidden attribute: ' + node.attr)
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'solve']
    if len(functions) != 1 or [a.arg for a in functions[0].args.args] != ['data']:
        raise ValueError('Keep exactly one top-level solve(data) entrypoint')


def assess(source_path, graphs, output, timeout=45):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    validate_source(Path(source_path).read_text(encoding='utf-8'))
    sys.path.insert(0, str(ENV))
    from selfcheck import check_coloring
    from native_guard import static_scan
    records = []
    with tempfile.TemporaryDirectory(prefix='gc_candidate_') as td:
        work = Path(td)
        shutil.copyfile(source_path, work / 'solver.py')
        shutil.copyfile(ENV / 'methods/main/gc_lib.py', work / 'gc_lib.py')
        if static_scan(str(work)):
            raise ValueError('Official static native-code check failed')
        # Worker trusted code lives separately; candidates receive only one graph at a time.
        for inst in graphs:
            inp, out = work / 'input.json', work / 'output.json'
            write(inp, {'split': 'public', 'instances': [inst]})
            if out.exists():
                out.unlink()
            start = time.perf_counter()
            row = {'name': inst['name'], 'n_vertices': inst['n_vertices'],
                   'target_k': inst['target_k'], 'n_edges': len(inst['edges'])}
            try:
                proc = subprocess.run([sys.executable, '-m', 'research.worker', str(work / 'solver.py'),
                                       str(inp), str(out)], cwd=ROOT, env=solver_environment(),
                                      capture_output=True, text=True, encoding='utf-8', timeout=timeout, check=True)
                decision = read(out)
                values = decision.get('colorings', decision.get('assignments')) if isinstance(decision, dict) else None
                colors = values[0] if isinstance(values, list) and len(values) == 1 else None
                if isinstance(colors, dict):
                    colors = colors.get('colors')
                valid, conflicts, detail = check_coloring(inst, colors)
                row.update(status='ok' if valid else 'invalid', conflicts=conflicts if valid else None,
                           detail=detail, colors=colors)
            except subprocess.TimeoutExpired:
                row.update(status='timeout', conflicts=None, detail='Per-graph wall cap exceeded')
            except (subprocess.CalledProcessError, ValueError, KeyError, TypeError, OSError) as exc:
                # Never accept self-reported score or conflicts from candidate.
                row.update(status='failed', conflicts=None, detail=type(exc).__name__)
            row['seconds'] = time.perf_counter() - start
            records.append(row)
    failures = sum(r['status'] != 'ok' for r in records)
    summary = {'graphs': len(graphs), 'failures': failures,
               'total_conflicts': sum(r['conflicts'] for r in records) if not failures else None,
               'seconds': sum(r['seconds'] for r in records)}
    report = {'scope': 'public development only; subprocess/AST limits are not a security sandbox',
              'python': sys.version, 'platform': platform.platform(), 'source_sha256': sha(source_path),
              'graph_names': [g['name'] for g in graphs], 'summary': summary, 'records': records}
    write(output / 'evaluation.json', report)
    with (output / 'per_graph.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, ['name', 'n_vertices', 'target_k', 'status', 'conflicts', 'seconds'], extrasaction='ignore')
        writer.writeheader(); writer.writerows(records)
    return report


def better(candidate, incumbent):
    return (candidate['failures'] == 0 and
            (incumbent['failures'] > 0 or candidate['total_conflicts'] < incumbent['total_conflicts']))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--solver', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(assess(args.solver, read(ENV / 'data/visible.json')['instances'], args.output)['summary']))
