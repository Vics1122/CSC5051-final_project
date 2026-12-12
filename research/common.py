import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / 'upstream/environment'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def verify_upstream():
    manifest = read(ROOT / 'source_manifest.json')
    for name, expected in manifest['files'].items():
        if sha(ROOT / 'upstream' / name) != expected['sha256']:
            raise ValueError('Upstream file changed: ' + name)
    return manifest


def solver_environment():
    # Model credentials never pass into candidate solver processes.
    return {k: v for k, v in os.environ.items()
            if not any(s in k.upper() for s in ('KEY', 'TOKEN', 'SECRET', 'PASSWORD', 'DSH_', 'DEEPSEEK'))}
