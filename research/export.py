"""Export only frozen methods and provenance; no API credentials, sessions, data or solutions."""
import argparse
import shutil
from pathlib import Path

from .common import ROOT, read, sha, write


def verify_manifest(root):
    root = Path(root).resolve()
    manifest = read(root/'manifest.json')
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*')
              if p.is_file() and p.name != 'manifest.json'}
    if set(manifest) != actual:
        raise ValueError('Frozen bundle contains missing or unmanifested files')
    for name, expected in manifest.items():
        p = (root/name).resolve()
        if not p.is_relative_to(root) or sha(p) != expected:
            raise ValueError('Frozen manifest mismatch: ' + name)


def export(campaign, destination, allow_fixture=False):
    campaign, destination = Path(campaign).resolve(), Path(destination).resolve()
    summary = read(campaign/'summary.json')
    if read(campaign/'campaign_state.json')['status'] != 'complete':
        raise ValueError('Only completed campaigns can be exported')
    if summary['backend'] != 'harness' and not allow_fixture:
        raise ValueError('Fixture campaigns are not research results; use --allow-fixture only for public integration')
    destination.mkdir(parents=True, exist_ok=False)
    entries = []
    for name, frozen in [('B0', campaign/'baseline/frozen')] + [
            (p.name, p/'frozen') for p in sorted(campaign.glob('G*_r*'))]:
        verify_manifest(frozen)
        shutil.copytree(frozen, destination/name)
        entries.append({'name': name, 'frozen_manifest_sha256': sha(destination/name/'manifest.json')})
    write(destination/'protocol.json', read(campaign/'protocol.json'))
    write(destination/'bundle.json', {'task': 'johnson1991_leighton_graph_coloring',
          'backend': summary['backend'], 'fixture_data': summary['fixture_data'],
          'phase': summary['phase'], 'hidden_evaluation_allowed': summary['backend']=='harness' and not summary['fixture_data'],
          'entries': entries, 'upstream': read(ROOT/'source_manifest.json')})
    return destination


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--campaign', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--allow-fixture', action='store_true')
    a = p.parse_args()
    print(export(a.campaign, a.output, a.allow_fixture))
