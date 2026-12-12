"""One fresh official DeepSeek Harness SDK process and session per proposal."""
import argparse
import dataclasses
import importlib.metadata
import json
import os
import time
import uuid
from pathlib import Path

from .common import ROOT, read, write


def plain(value):
    if hasattr(value, 'model_dump'):
        return value.model_dump(mode='json')
    if dataclasses.is_dataclass(value):
        return dataclasses.asdict(value)
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return value if isinstance(value, (str, int, float, bool, type(None))) else str(value)


def error_message(value):
    if isinstance(value, dict):
        reason=value.get('reason')
        if isinstance(reason, dict) and reason.get('kind')=='error':
            detail=reason.get('error', {})
            if isinstance(detail, dict) and isinstance(detail.get('message'), str):
                return detail['message']
        for child in value.values():
            found=error_message(child)
            if found:return found
    elif isinstance(value,list):
        for child in value:
            found=error_message(child)
            if found:return found
    return None


def harness_base_url(value):
    value=(value or 'https://api.deepseek.com/anthropic').rstrip('/')
    if value in ('https://api.deepseek.com','https://api.deepseek.com/v1'):
        return 'https://api.deepseek.com/anthropic'
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--call-dir', type=Path, required=True)
    p.add_argument('--protocol', type=Path, required=True)
    p.add_argument('--probe', action='store_true', help='Initialize runtime only; do not send a model prompt')
    args = p.parse_args()
    from deepseek_harness import DeepSeekHarness
    folder = args.call_dir.resolve(); folder.mkdir(parents=True, exist_ok=True)
    protocol = read(args.protocol)
    key = os.environ.get('DEEPSEEK_API_KEY')
    if not key and not args.probe:
        raise SystemExit('DEEPSEEK_API_KEY missing; set locally, never in project files')
    workspace = folder / 'workspace'; workspace.mkdir(exist_ok=True)
    session_id = 'a5-' + uuid.uuid4().hex
    os.environ['DSH_SYSTEM_PROMPT'] = ('You are a research proposal generator. Return the requested JSON only. '
                                      'Use no tools. Use only the supplied context. No external access.')
    notifications = []
    started = time.perf_counter()
    report = {'backend': 'official-deepseek-harness-sdk', 'session_id': session_id,
              'sdk_version': importlib.metadata.version('deepseek-harness-sdk'),
              'runtime_version': importlib.metadata.version('deepseek-harness-runtime-bin'),
              'model': protocol['model'], 'probe_only': args.probe}
    launch = read(ROOT/'.runtime/harness-launch.json') if (ROOT/'.runtime/harness-launch.json').exists() else None
    if launch:
        report['carrier'] = {k:v for k,v in launch.items() if k!='argv'}
    try:
        with DeepSeekHarness(provider='deepseek-official', model=protocol['model'],
                             _launch_args=tuple(launch['argv'] + ['--profile', 'sdk-minimal', '--patch',
                                                                 str(ROOT/'research/harness.patch.yml')]) if launch else None,
                             reasoning_effort=protocol['reasoning_effort'],
                             max_tokens=protocol['max_output_tokens'],
                             profile='sdk-minimal', cwd=str(workspace),
                             dsh_home=str(folder / 'dsh-home'),
                             patches=(str(ROOT / 'research/harness.patch.yml'),),
                             api_key=key or 'configuration-probe-no-model-request',
                             base_url=harness_base_url(os.environ.get('DEEPSEEK_BASE_URL')),
                             initialize_timeout_seconds=60, shutdown_timeout_seconds=10) as harness:
            harness.start()
            if args.probe:
                report['status'] = 'runtime_initialized_no_model_request'
            else:
                result = harness.run((folder/'prompt.txt').read_text(encoding='utf-8'),
                                     session_id=session_id, time_zone='Asia/Shanghai',
                                     on_notification=lambda n: notifications.append(plain(n)))
                response = plain(result)
                # Deliberately store responses and usage events, never the configured credential.
                encoded = json.dumps(response, ensure_ascii=False, indent=2)
                (folder/'harness_response.json').write_text(encoded.replace(key, '[REDACTED]'), encoding='utf-8')
                report['finish_reason'] = result.finish_reason
                report['final_response_characters'] = len(result.final_response or '')
                if result.finish_reason != 'completed':
                    raise ValueError('Harness did not complete: ' + str(result.finish_reason) + '; ' +
                                     (error_message(response) or 'Inspect harness_response.json'))
                text = result.final_response or ''
                (folder/'response.txt').write_text(text.replace(key, '[REDACTED]'), encoding='utf-8')
                report['status'] = 'completed'
    except Exception as exc:
        report['status'] = 'failed'
        report['error_type'] = type(exc).__name__
        report['error'] = str(exc).replace(key, '[REDACTED]') if key else str(exc)
        raise
    finally:
        report['seconds'] = time.perf_counter()-started
        write(folder/'harness_metadata.json', report)
        text = json.dumps(notifications, ensure_ascii=False, indent=2)
        (folder/'notifications.json').write_text(text.replace(key, '[REDACTED]') if key else text, encoding='utf-8')


if __name__ == '__main__':
    main()
