"""EVALUATOR ONLY: fetch trusted verifier at the developer's pinned revision."""
import argparse
import hashlib
import json
import urllib.request
from pathlib import Path


def download(task_root, manifest):
    revision = manifest['revision']
    repo = manifest['repository']
    base = 'tasks/johnson1991_leighton_graph_coloring'
    task_root = Path(task_root).resolve()
    if task_root.exists():
        raise ValueError('Choose a new private task directory; existing directories are never overwritten')
    url = f'https://huggingface.co/api/datasets/{repo}/tree/{revision}/{base}?recursive=true&limit=1000'
    with urllib.request.urlopen(url, timeout=60) as response:
        entries = json.load(response)
    task_root.mkdir(parents=True)
    hashes = {}
    for entry in entries:
        if entry['type'] != 'file':
            continue
        relative = entry['path'][len(base)+1:]
        if not (relative.startswith(('environment/', 'tests/')) or relative in ('instruction.md', 'task.toml')):
            continue  # Do not download reference solution.
        target = (task_root/relative).resolve()
        if not target.is_relative_to(task_root):
            raise ValueError('Unexpected repository path')
        url = f'https://huggingface.co/datasets/{repo}/resolve/{revision}/{entry["path"]}'
        with urllib.request.urlopen(url, timeout=120) as response:
            data = response.read()
        target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
        hashes[relative] = hashlib.sha256(data).hexdigest()
    for name, info in manifest['files'].items():
        if hashes.get(name) != info['sha256']:
            raise ValueError('Public task mismatch against submitted manifest')
    (task_root/'evaluator_download_manifest.json').write_text(json.dumps(
        {'repository': repo, 'revision': revision, 'files': hashes}, indent=2), encoding='utf-8')
    print('Pinned task downloaded privately. Do not share verifier/hidden assets with developers.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--task-root', type=Path, required=True)
    p.add_argument('--source-manifest', type=Path, required=True)
    p.add_argument('--evaluator-only', action='store_true', required=True)
    a = p.parse_args()
    download(a.task_root, json.loads(a.source_manifest.read_text(encoding='utf-8')))
