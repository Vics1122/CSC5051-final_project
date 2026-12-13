"""Combine original and strong frozen bundles with one identical B0, no hidden data."""
import argparse
import shutil
from pathlib import Path

from research.common import read, sha, write
from research.export import verify_manifest

ARMS = ['G1_algorithm_r1', 'G2_memory_r1', 'G3_combined_r1']


def combine(original, strong, output):
    sources = {'original': Path(original).resolve(), 'strong': Path(strong).resolve()}
    output = Path(output).resolve()
    infos = {}
    for label, root in sources.items():
        info = read(root/'bundle.json')
        if (info['backend'] != 'harness' or info['fixture_data'] is not False
                or info['hidden_evaluation_allowed'] is not True):
            raise ValueError('Comparison requires two real, hidden-eligible Harness exports')
        names = [entry['name'] for entry in info['entries']]
        if len(names) != 4 or set(names) != {'B0', *ARMS}:
            raise ValueError('Expected exactly B0 and one study per arm in each round')
        for entry in info['entries']:
            frozen = root/entry['name']
            verify_manifest(frozen)
            if sha(frozen/'manifest.json') != entry['frozen_manifest_sha256']:
                raise ValueError('Input frozen manifest changed')
        infos[label] = info
    if (infos['original']['task'] != infos['strong']['task']
            or infos['original']['upstream'] != infos['strong']['upstream']):
        raise ValueError('Comparison requires the same task and pinned upstream assets')
    if sha(sources['original']/'B0/manifest.json') != sha(sources['strong']/'B0/manifest.json'):
        raise ValueError('B0 differs; do not deduplicate non-identical baselines')
    output.mkdir(parents=True, exist_ok=False)
    entries, mapping = [], []
    shutil.copytree(sources['strong']/'B0', output/'B0')
    entries.append({'name': 'B0', 'frozen_manifest_sha256': sha(output/'B0/manifest.json')})
    mapping.append({'evaluation_name': 'B0', 'round': 'shared', 'source_entry': 'B0'})
    for label, root in sources.items():
        for arm in ARMS:
            name = arm.replace('_r1', '_'+label+'_r1')
            shutil.copytree(root/arm, output/name)
            entries.append({'name': name, 'frozen_manifest_sha256': sha(output/name/'manifest.json')})
            mapping.append({'evaluation_name': name, 'round': label, 'source_entry': arm})
    write(output/'bundle.json', {'task': infos['strong']['task'], 'backend': 'harness',
          'fixture_data': False, 'hidden_evaluation_allowed': True,
          'phase': 'Fixed original versus strong comparison; one study per arm per round; not repeat studies',
          'entries': entries, 'upstream': infos['strong']['upstream']})
    write(output/'protocol.json', {'scope': 'Seven frozen artifacts; one identical B0 shared across rounds',
          'original': read(sources['original']/'protocol.json'),
          'strong': read(sources['strong']/'protocol.json')})
    write(output/'round_mapping.json', mapping)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', type=Path, required=True)
    parser.add_argument('--strong', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(combine(args.original, args.strong, args.output))
