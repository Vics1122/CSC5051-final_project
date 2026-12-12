"""Recompute public scores, source lineage, memory use and frozen integrity without model calls."""
import argparse
from pathlib import Path

from .common import digest, read, sha, write
from .evaluate import better
from .export import verify_manifest
from .memory import H0, select, validate


def audit(campaign):
    campaign = Path(campaign).resolve()
    protocol = read(campaign/'protocol.json')
    graphs = {g['name']: g for g in read(campaign/'public_graphs_used.json')['instances']}
    baseline = read(campaign/'baseline/evaluation.json')
    base_source = (campaign/'baseline/frozen/methods/main/solver.py').read_text(encoding='utf-8')
    reports = []
    for folder in sorted(campaign.glob('G*_r*')):
        state = read(folder/'state.json')
        best_source, best_summary, best_name = base_source, baseline['summary'], 'B0'
        policy, history = H0, []
        assert len(state['requests']) <= protocol['requests_per_arm']
        followups = changes = records = 0
        for row in state['requests']:
            call = folder/'calls'/f'{row["request"]:02d}_{row["kind"]}'
            context = read(call/'input_context.json')
            assert sha(call/'prompt.txt') == row['prompt_sha256']
            expected_source = base_source if state['arm']=='G2_memory' else best_source
            expected_policy = H0 if state['arm']=='G1_algorithm' else policy
            assert context['source'] == expected_source
            assert context['source_sha256'] == digest(expected_source)
            assert context['memory_policy'] == expected_policy
            assert context['memory_policy_sha256'] == digest(expected_policy)
            assert context['history'] == select(history, expected_policy, protocol['history_byte_limit'])
            counter = select(history, H0, protocol['history_byte_limit'])
            assert context['counterfactual_H0_history'] == counter
            assert row['history_changed_vs_H0'] == (context['history'] != counter)
            assert row['selection_comparator'] == best_name
            if row['kind']=='policy':
                assert state['arm'] != 'G1_algorithm'
                assert row['request'] < protocol['requests_per_arm']
                if row['status']=='policy_valid':
                    new_policy = validate(read(call/'proposal.json')['policy'])
                    assert row['policy_changed'] == (new_policy != policy)
                    changes += int(row['policy_changed']); policy = new_policy
            else:
                followups += int(row['history_changed_vs_H0'])
                if row['status']=='evaluated':
                    result = read(call/'evaluation/evaluation.json')
                    assert result['source_sha256'] == sha(call/'candidate.py')
                    assert [r['name'] for r in result['records']] == list(graphs)
                    failures = total = 0
                    for r in result['records']:
                        g = graphs[r['name']]
                        if r['status']=='ok':
                            cs = r['colors']
                            assert len(cs)==g['n_vertices']
                            assert all(type(c) is int and 0<=c<g['target_k'] for c in cs)
                            conflicts = sum(cs[u]==cs[v] for u,v in g['edges'])
                            assert conflicts==r['conflicts']; total += conflicts
                        else:
                            failures += 1
                        records += 1
                    assert result['summary']['failures']==failures
                    assert result['summary']['total_conflicts']==(None if failures else total)
                    assert row['accepted']==better(result['summary'],best_summary)
                    if row['accepted']:
                        best_source=(call/'candidate.py').read_text(encoding='utf-8')
                        best_summary=result['summary']; best_name=f'C{row["request"]}'
                history.append({'trial':len(history)+1, 'hypothesis':row.get('hypothesis','Invalid proposal'),
                                'category':row.get('category','invalid'), 'delta_conflicts':row.get('delta_conflicts'),
                                'failure_detail':row.get('failure_detail',''),
                                'seconds':row.get('summary',{}).get('seconds')})
        assert state['history']==history and state['policy']==policy
        assert state['best_artifact']==best_name
        assert (folder/'frozen/methods/main/solver.py').read_text(encoding='utf-8')==best_source
        verify_manifest(folder/'frozen')
        reports.append({'run':folder.name, 'requests':len(state['requests']), 'candidate_records_regraded':records,
                        'policy_changes':changes,'followups_with_changed_history':followups,'verified':True})
    result={'scope':'public artifact audit; not model execution or hidden evaluation','runs':reports}
    write(campaign/'audit.json',result)
    return result


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--campaign',type=Path,required=True)
    print(audit(p.parse_args().campaign))
