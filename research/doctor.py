"""Report configuration and optional bill-free API authentication, never print credentials."""
import argparse
import importlib.metadata
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

from .common import ROOT, read


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check-api', action='store_true')
    p.add_argument('--probe-harness', action='store_true')
    a = p.parse_args()
    report = {'python': sys.version, 'key_configured': bool(os.environ.get('DEEPSEEK_API_KEY')),
              'model': read(ROOT/'research/protocol.smoke.json')['model']}
    for name in ['deepseek-harness-sdk', 'deepseek-harness-runtime-bin', 'numpy']:
        try:
            report[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            report[name] = 'not installed'
    if a.check_api:
        if not report['key_configured']:
            report['authentication'] = 'missing_key_no_request_sent'
        else:
            base=os.environ.get('DEEPSEEK_BASE_URL', 'https://api.deepseek.com').rstrip('/')
            if base in ('https://api.deepseek.com/anthropic','https://api.deepseek.com/v1'):
                base='https://api.deepseek.com'
            url = base+'/models'
            request = urllib.request.Request(url, headers={'Authorization': 'Bearer '+os.environ['DEEPSEEK_API_KEY']})
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    data = json.load(response)
                report['authentication'] = 'ok'
                report['model_ids'] = [x['id'] for x in data.get('data', [])]
            except urllib.error.HTTPError as exc:
                report['authentication'] = 'HTTP '+str(exc.code)
            except Exception as exc:
                report['authentication'] = type(exc).__name__
    print(json.dumps(report, indent=2), flush=True)
    if a.probe_harness:
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        subprocess.run([sys.executable, '-m', 'research.harness_worker', '--probe', '--call-dir',
                        str(ROOT/'.runtime'/('probe-'+stamp)), '--protocol', str(ROOT/'research/protocol.smoke.json')], check=True)
