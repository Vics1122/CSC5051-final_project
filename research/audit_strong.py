"""Recompute saved public coloring objectives; no candidate/model/hidden execution."""
import argparse
import sys
from pathlib import Path

from .common import ROOT, ENV, read, sha, write, verify_upstream
from .export import verify_manifest


def audit(folder):
    folder = Path(folder).resolve()
    source = verify_upstream()
    protocol = read(folder/'protocol.json')
    assert protocol['upstream'] == source
    assert protocol['hidden_evaluated'] is False
    sys.path.insert(0, str(ENV))
    from selfcheck import check_coloring
    graphs = {g['name']:g for g in read(ENV/'data/visible.json')['instances']}
    rows = read(folder/'summary.json')
    names = [row['candidate'] for row in rows]
    assert len(names) == len(set(names)) and set(protocol['strategies']).issubset(names)
    results = []
    for row in rows:
        name = row['candidate']
        if name not in ['B0','previous_G3_C7',*protocol['strategies']]:
            raise ValueError('Unexpected candidate name')
        item = folder/name
        assert sha(item/'solver.py') == row['source_sha256']
        verify_manifest(item/'frozen')
        assert sha(item/'frozen/methods/main/solver.py') == row['source_sha256']
        assert sha(item/'frozen/methods/main/gc_lib.py') == source['files']['environment/methods/main/gc_lib.py']['sha256']
        evaluation = read(item/'evaluation.json')
        assert evaluation['summary'] == row
        records = evaluation['records']
        assert [r['name'] for r in records] == protocol['graphs']
        failures, total = 0, 0
        for record in records:
            if record['status'] != 'ok':
                failures += 1
                continue
            valid, conflicts, _ = check_coloring(graphs[record['name']],record['colors'])
            assert valid and conflicts == record['conflicts'] == row[record['name']]
            total += conflicts
        assert failures == row['failures']
        assert row['total_conflicts'] == (total if not failures else None)
        results.append({'candidate':name,'records_checked':len(records),'failures':failures,'verified':True})
    valid = [r for r in rows if not r['failures']]
    selection = read(folder/'selection.json')
    assert selection['status'] == 'complete'
    assert selection['winner'] == (min(valid,key=lambda r:r['total_conflicts']) if valid else None)
    report = {'scope':'Saved public artifact audit only; not candidate reexecution or hidden evaluation',
              'candidates':results,'verified':True}
    write(folder/'audit.json',report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    print(audit(parser.parse_args().run))
