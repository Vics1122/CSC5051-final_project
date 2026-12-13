"""Run frozen methods through public selfcheck or trusted sealed verifier on evaluator Linux host."""
import argparse
import json
import subprocess
import re
import time
import uuid
from pathlib import Path

from research.common import read, sha, write
from research.export import verify_manifest


def run(bundle, task_root, output, public_only=False):
    bundle, task_root, output = map(lambda p: Path(p).resolve(), (bundle, task_root, output))
    info = read(bundle/'bundle.json')
    names = [e['name'] for e in info['entries']]
    if len(names)!=len(set(names)) or 'B0' not in names or any(
            not re.fullmatch(r'B0|G[123]_(?:algorithm|memory|combined)(?:_(?:original|strong))?_r[1-9][0-9]*', n) for n in names):
        raise ValueError('Unexpected or duplicate bundle entry names')
    if not public_only and not info['hidden_evaluation_allowed']:
        raise ValueError('Fixture exports cannot be used for hidden research evaluation')
    for entry in info['entries']:
        folder = bundle/entry['name']
        verify_manifest(folder)
        if sha(folder/'manifest.json') != entry['frozen_manifest_sha256']:
            raise ValueError('Export manifest changed')
    # Verify downloaded task assets before exposing them to the trusted container.
    if not public_only:
        downloaded = read(task_root/'evaluator_download_manifest.json')
        if downloaded['revision'] != info['upstream']['revision']:
            raise ValueError('Task revisions differ')
        for name, expected in downloaded['files'].items():
            if sha(task_root/name) != expected:
                raise ValueError('Trusted verifier asset changed: ' + name)
    output.mkdir(parents=True, exist_ok=False)
    image = 'a5-gc-public:baseline' if public_only else 'a5-gc-verifier:sealed'
    context = task_root/('environment' if public_only else 'tests')
    build = subprocess.run(['docker', 'build', '-t', image, str(context)], capture_output=True, text=True)
    (output/'build.log').write_text(build.stdout+build.stderr, encoding='utf-8')
    if build.returncode:
        raise RuntimeError('Docker build failed; see build.log')
    summary = []
    for entry in info['entries']:
        name = entry['name']; frozen = bundle/name
        methods = frozen/'methods'
        logs = output/name; logs.mkdir()
        container = 'a5-eval-' + uuid.uuid4().hex
        command = ['docker', 'run', '--name', container, '--rm', '--network', 'none', '--cpus', '2', '--memory', '12g',
                   '--pids-limit', '128',
                   '--mount', f'type=bind,src={methods},dst=/app/methods,readonly',
                   '--mount', f'type=bind,src={logs},dst=/logs/verifier', image]
        command += ['python', '-u', '/app/selfcheck.py'] if public_only else ['bash', '/tests/test.sh']
        write(logs/'launch.json', {'command': command, 'frozen_manifest_sha256': entry['frozen_manifest_sha256']})
        start = time.perf_counter()
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=1900)
            row = {'name': name, 'docker_exit_code': result.returncode,
                   'seconds': time.perf_counter()-start, 'public_only': public_only}
            (logs/'stdout.txt').write_text(result.stdout, encoding='utf-8')
            (logs/'stderr.txt').write_text(result.stderr, encoding='utf-8')
            if not public_only:
                row['reward'] = read(logs/'reward.json') if (logs/'reward.json').exists() else None
                row['reward_txt'] = (logs/'reward.txt').read_text().strip() if (logs/'reward.txt').exists() else None
                if row['reward_txt'] is None:
                    row['status'] = 'verifier_failed_no_reward'
                else:
                    row['status'] = 'reward_emitted_review_debug_logs'
            else:
                row['status'] = 'public_run_finished_review_stdout'
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'rm', '-f', container], capture_output=True, timeout=30)
            write(logs/'host_timeout.json', {'container': container, 'seconds': time.perf_counter()-start})
            raise RuntimeError('Verifier exceeded host timeout; its named container was removed. Record infrastructure failure.')
        summary.append(row); write(output/'summary.json', summary)
    print('Evaluation completed. Keep detailed hidden diagnostics evaluator-private until all runs are finished.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle', type=Path, required=True)
    p.add_argument('--task-root', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--public-only', action='store_true')
    a = p.parse_args()
    run(a.bundle, a.task_root, a.output, a.public_only)
