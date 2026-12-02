"""Explicit local REST smoke check. --mock uses scripted roles."""
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mock', action='store_true')
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    args = parser.parse_args()
    with httpx.Client(base_url=args.base_url, timeout=30, trust_env=False) as client:
        health = client.get('/api/health')
        health.raise_for_status()
        assert health.json()['courtroom_available']
        provider = health.json()['llm_provider']
        if not args.mock and health.json()['courtroom_mode'] != 'live':
            parser.exit(1, f'Configure a key for {provider} before running a live check.\n')
        definition = client.get('/api/demo')
        definition.raise_for_status()
        assert definition.json()['sample_data'] is True
        response = client.post('/api/cases/demo', json={'force_mock': args.mock})
        response.raise_for_status()
        case = response.json()
        print('Started sample Courtroom; model mode: ' + case['mode'] + '; evidence: ' + case['evidence_origin'], flush=True)
        deadline, completed = time.monotonic() + 240, 0
        while case['status'] == 'running' and time.monotonic() < deadline:
            time.sleep(0.5)
            response = client.get('/api/cases/' + case['id'])
            response.raise_for_status()
            case = response.json()
            if len(case['trials']) != completed:
                completed = len(case['trials'])
                trial = case['trials'][-1]
                print(f"Completed {completed}/4: {trial['claim']['id']} -> {trial['quote_check']['verdict']} / {trial['ruling']['verdict']}", flush=True)
        if case['status'] == 'running':
            client.delete('/api/cases/' + case['id']).raise_for_status()
            raise TimeoutError('Smoke check timed out; requested human-stop cancellation of the case.')
        output = Path(__file__).resolve().parent.parent / 'artifacts' / ('g2-mock.json' if args.mock else 'g2-live.json')
        output.parent.mkdir(exist_ok=True)
        output.write_text(json.dumps({'checked_at': datetime.now(timezone.utc).isoformat(), 'case': case}, indent=2), encoding='utf-8')
        print('Case status: ' + case['status'] + '; mode: ' + case['mode'], flush=True)
        print('Summary: ' + json.dumps(case['summary']), flush=True)
        for trial in case['trials']:
            for role in ('prosecutor', 'defender', 'judge'):
                if trial[role]['error']:
                    print(role + ': ' + trial[role]['error'], flush=True)
        assert case['status'] == 'complete'
        assert case['mode'] == ('mock' if args.mock else 'live'), 'See sanitized per-role errors in the local report.'
        assert case['summary']['verified'] == 2
        assert case['summary']['not_found'] == 1
        assert case['summary']['source_unreachable'] == 1
        assert case['trials'][0]['ruling']['verdict'] in ('SUPPORTED', 'PARTIALLY SUPPORTED')
        assert case['trials'][1]['ruling']['verdict'] == 'MISCITED'
        assert case['trials'][2]['ruling']['verdict'] == 'UNSUPPORTED'
        assert case['trials'][3]['ruling']['verdict'] == 'UNSUPPORTED'
        print('G2 checks passed (' + ('scripted mock' if args.mock else f'live {provider} on sample snapshots') + ').', flush=True)


if __name__ == '__main__':
    main()
