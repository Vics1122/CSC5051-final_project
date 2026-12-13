"""A separate Codex-authored algorithm screening study, public graphs only.

No DeepSeek requests. Does not mutate official B0, previous campaigns or exports.
"""
import argparse
import csv
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from .common import ROOT, ENV, read, sha, verify_upstream, write
from .evaluate import assess, validate_source
from .export import verify_manifest

STRATEGIES = ['numpy_tabu', 'multistart', 'ils', 'gpx', 'portfolio']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    parser.add_argument('--seconds', type=float, default=39.0)
    parser.add_argument('--strategies', nargs='+', choices=STRATEGIES, default=STRATEGIES)
    parser.add_argument('--without-references', action='store_true')
    args = parser.parse_args()
    if not args.name or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in args.name):
        raise SystemExit('Choose a new ASCII run name')
    if not 0 < args.seconds <= 39:
        raise SystemExit('Search deadline must be in (0,39], reserving headroom for the 45-second hard cap')
    upstream = verify_upstream()
    graphs = read(ENV/'data/visible.json')['instances']
    assert [g['name'] for g in graphs] == ['pub0', 'pub1', 'pub2', 'pub3', 'pub4']
    output = ROOT/'runs'/args.name
    output.mkdir(parents=True, exist_ok=False)
    source = (ROOT/'research/strong_solver.py').read_text(encoding='utf-8')
    shutil.copyfile(ROOT/'research/strong_study.py', output/'study_driver.py')
    write(output/'protocol.json', {
        'scope':'Codex-authored public algorithm screening; not a DeepSeek Harness research campaign',
        'hidden_evaluated':False, 'created_utc':datetime.now(timezone.utc).isoformat(),
        'graphs':[g['name'] for g in graphs], 'hard_cap_seconds':45,
        'search_seconds':args.seconds, 'seed':20261212, 'strategies':args.strategies,
        'repeats':1, 'upstream':upstream, 'python':sys.version,
        'selection':'zero failures, then lowest total conflicts; retain all failures and ties',
        'note':'Public Windows AST/subprocess checks are not official Linux sealed evaluation. '
               'Time-based searches vary with CPU speed. Previous references are rerun, not reused scores.'})
    candidates = []
    if not args.without_references:
        candidates.append(('B0', ENV/'methods/main/solver.py'))
        previous = ROOT/'campaigns/deepseek_full5_20261212T123746851Z/G3_combined_r1/frozen'
        if previous.exists():
            verify_manifest(previous)
            candidates.append(('previous_G3_C7', previous/'methods/main/solver.py'))
        else:
            print('Previous private campaign is absent; benchmark B0 and the five new strategies only.',flush=True)
    for strategy in args.strategies:
        folder = output/strategy
        folder.mkdir()
        candidate = folder/'solver.py'
        text = source.replace("STRATEGY = 'portfolio'", 'STRATEGY = '+repr(strategy)).replace(
            'SEARCH_SECONDS = 39.0', 'SEARCH_SECONDS = '+repr(args.seconds))
        validate_source(text)
        candidate.write_text(text, encoding='utf-8')
        candidates.append((strategy, candidate))
    rows = []
    for label, candidate in candidates:
        folder = output/label
        folder.mkdir(exist_ok=True)
        if candidate != folder/'solver.py':
            shutil.copyfile(candidate, folder/'solver.py')
        candidate = folder/'solver.py'
        records = []
        for graph in graphs:
            print('ASSESS', label, graph['name'], flush=True)
            result = assess(candidate, [graph], folder/graph['name'], 45)
            row = result['records'][0]
            records.append(row)
            print('RESULT', label, graph['name'], row['status'], row['conflicts'], round(row['seconds'],2), flush=True)
            write(output/'progress.json', {'current':label,'completed_graphs':[r['name'] for r in records],
                                           'latest_status':row['status'],'completed_candidates':rows})
        failures = sum(r['status']!='ok' for r in records)
        row = {'candidate':label,'source_sha256':sha(candidate),
               'total_conflicts':sum(r['conflicts'] for r in records) if not failures else None,
               'failures':failures,'seconds':sum(r['seconds'] for r in records),
               **{r['name']:r['conflicts'] for r in records}}
        rows.append(row)
        write(folder/'evaluation.json', {'summary':row,'records':records})
        write(output/'summary.json', rows)
        with (output/'summary.csv').open('w',encoding='utf-8-sig',newline='') as handle:
            writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        methods=folder/'frozen/methods/main';methods.mkdir(parents=True)
        shutil.copyfile(candidate,methods/'solver.py')
        shutil.copyfile(ENV/'methods/main/gc_lib.py',methods/'gc_lib.py')
        write(folder/'frozen/artifact.json',{'author':'Codex','study':args.name,'candidate':label,
              'hidden_evaluated':False,'summary':row})
        frozen=folder/'frozen'
        write(frozen/'manifest.json',{p.relative_to(frozen).as_posix():sha(p) for p in frozen.rglob('*') if p.is_file()})
    valid=[r for r in rows if r['failures']==0]
    winner=min(valid,key=lambda r:r['total_conflicts']) if valid else None
    write(output/'selection.json',{'status':'complete','winner':winner,
          'scope':'Public development selection only. Original three arms and exports are unchanged.'})
    print('COMPLETE', output, flush=True)
    print('WINNER', winner, flush=True)


if __name__=='__main__':
    main()
