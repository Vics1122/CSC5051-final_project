"""Fetch only the eight pinned public task files; never hidden data or reference solutions."""
import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ALLOWED = {'environment/Dockerfile', 'environment/data/visible.json',
           'environment/methods/main/gc_lib.py', 'environment/methods/main/solver.py',
           'environment/native_guard.py', 'environment/selfcheck.py', 'instruction.md', 'task.toml'}


def main():
    manifest = json.loads((ROOT/'source_manifest.json').read_text(encoding='utf-8'))
    if manifest['repository'] != 'RSI-Exam/RSI-Exam-1.0' or set(manifest['files']) != ALLOWED:
        raise ValueError('Manifest must contain exactly the public task allowlist')
    for name, info in manifest['files'].items():
        destination = ROOT/'upstream'/name
        if destination.exists():
            if hashlib.sha256(destination.read_bytes()).hexdigest() != info['sha256']:
                raise ValueError('Existing file differs; not overwriting: '+name)
            print('Verified existing:',name);continue
        url = (f'https://huggingface.co/datasets/{manifest["repository"]}/resolve/{manifest["revision"]}/'
               f'tasks/johnson1991_leighton_graph_coloring/{name}')
        with urllib.request.urlopen(url,timeout=120) as response:
            data=response.read()
        if len(data)!=info['bytes'] or hashlib.sha256(data).hexdigest()!=info['sha256']:
            raise ValueError('Downloaded file failed verification: '+name)
        destination.parent.mkdir(parents=True,exist_ok=True)
        destination.write_bytes(data)
        print('Downloaded and verified:',name)


if __name__=='__main__':main()
