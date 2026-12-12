"""Public baseline smoke run only; not the Linux guarded official self-check."""
import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = ROOT / 'upstream' / 'environment'


def main():
    if len(sys.argv) == 4 and sys.argv[1] == '--worker':
        sys.path.insert(0, str(ENV / 'methods' / 'main'))
        from solver import solve
        data = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
        Path(sys.argv[3]).write_text(json.dumps(solve(data)), encoding='utf-8')
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', type=Path, help='Previous results.json to compare; never changes solver behavior')
    args = parser.parse_args()
    source = json.loads((ROOT / 'source_manifest.json').read_text(encoding='utf-8'))
    for relative, expected in source['files'].items():
        actual = hashlib.sha256((ROOT / 'upstream' / relative).read_bytes()).hexdigest()
        if actual != expected['sha256']:
            raise SystemExit(f'Upstream file changed: {relative}; this command is for the original baseline only')
    print('Verified upstream hashes; running the unchanged public baseline.', flush=True)
    # Reuse the upstream validation function, without installing its Linux runtime guard.
    sys.path.insert(0, str(ENV))
    from selfcheck import check_coloring
    from native_guard import static_scan
    findings = static_scan(str(ENV / 'methods' / 'main'))
    if findings:
        raise SystemExit('Upstream static policy scan failed: ' + repr(findings))
    data = json.loads((ENV / 'data' / 'visible.json').read_text(encoding='utf-8'))
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    outdir = ROOT / 'runs' / ('windows_visible_' + stamp)
    outdir.mkdir(parents=True)
    records = []
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix='gc_visible_') as tmp:
        for inst in data['instances']:
            inp, out = Path(tmp) / 'input.json', Path(tmp) / 'output.json'
            inp.write_text(json.dumps({**data, 'instances': [inst]}), encoding='utf-8')
            t0 = time.perf_counter()
            row = {'name': inst['name'], 'n': inst['n_vertices'], 'target_k': inst['target_k']}
            try:
                proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--worker', str(inp), str(out)],
                                      capture_output=True, text=True, timeout=45, check=True)
                decision = json.loads(out.read_text(encoding='utf-8'))
                colors = decision['colorings'][0]
                ok, conflicts, detail = check_coloring(inst, colors)
                row.update(status='ok' if ok else 'invalid', conflicts=conflicts if ok else None,
                           detail=detail, colors=colors)
            except (subprocess.SubprocessError, ValueError, KeyError, OSError) as exc:
                row.update(status='failed', detail=str(exc))
            row['seconds'] = time.perf_counter() - t0
            records.append(row)
            print(json.dumps({k: v for k, v in row.items() if k != 'colors'}), flush=True)
            if out.exists():
                out.unlink()
    valid = [r for r in records if r['status'] == 'ok']
    summary = {'graphs': len(records), 'valid_graphs': len(valid),
               'failed_graphs': len(records) - len(valid),
               'total_conflicts_valid': sum(r['conflicts'] for r in valid),
               'total_conflicts_all': sum(r['conflicts'] for r in valid) if len(valid) == len(records) else None,
               'zero_conflict_graphs': sum(r['conflicts'] == 0 for r in valid)}
    comparison = None
    if args.compare:
        old = json.loads(args.compare.read_text(encoding='utf-8'))
        same_source = old['source'] == source
        old_rows = {r['name']: r for r in old['records']}
        comparison = {'previous_results': str(args.compare.resolve()), 'same_source': same_source,
                      'same_graph_names': set(old_rows) == {r['name'] for r in records}, 'graphs': []}
        for row in records:
            prev = old_rows.get(row['name'], {})
            comparison['graphs'].append({'name': row['name'], 'same_status': row['status'] == prev.get('status'),
                                         'same_conflicts': row.get('conflicts') == prev.get('conflicts'),
                                         'same_colors': row.get('colors') == prev.get('colors')})
    report = {'scope': 'Windows public baseline smoke run; no Linux runtime native guard, container, CPU/memory quotas, hidden evaluation, or model calls',
              'python': sys.version, 'platform': platform.platform(), 'elapsed_seconds': time.perf_counter()-started,
              'created_utc': stamp, 'source': source, 'static_policy_scan': 'passed',
              'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'summary': summary, 'comparison': comparison, 'records': records}
    (outdir/'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    with (outdir / 'per_graph.csv').open('w', newline='', encoding='utf-8-sig') as handle:
        fields = ['name', 'n', 'target_k', 'status', 'conflicts', 'seconds', 'detail']
        writer = csv.DictWriter(handle, fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(records)
    print('Summary:', json.dumps(summary), flush=True)
    if comparison:
        print('Previous-run comparison:', json.dumps(comparison), flush=True)
    print('Results:', outdir/'results.json', flush=True)
    if any(r['status'] != 'ok' for r in records):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
