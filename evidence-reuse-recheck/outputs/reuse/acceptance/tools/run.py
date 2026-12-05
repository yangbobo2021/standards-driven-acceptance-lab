#!/usr/bin/env python3
"""Run the frozen RCN-001 checks and save raw bytes and producer results."""

import argparse
import base64
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
ACTOR = 'Codex /root/recheck_financial, CLI execution'


def now():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def output_bytes(raw):
    return base64.b64encode(raw or b'').decode('ascii')


def object_pairs(pairs):
    parsed = {}
    for key, value in pairs:
        if key in parsed:
            raise ValueError(f'duplicate JSON key: {key}')
        parsed[key] = value
    return parsed


def observed_check(case, row):
    if row['execution_error']:
        return 'not_run', {'execution_error': row['execution_error']}
    expected = case['expected']
    stdout = base64.b64decode(row['stdout_base64'], validate=True)
    try:
        actual = json.loads(stdout.decode('utf-8'), object_pairs_hook=object_pairs)
    except (UnicodeError, ValueError) as error:
        return 'failed', {'returncode': row['returncode'], 'stdout_error': str(error)}
    desired = expected['stdout_json']
    exact = type(actual) is dict and actual.keys() == desired.keys()
    if exact:
        exact = all(type(actual[key]) is type(value) and actual[key] == value
                    for key, value in desired.items())
    passed = row['returncode'] == expected['returncode'] and exact
    return ('passed' if passed else 'failed'), {'returncode': row['returncode'], 'stdout_json': actual}


def execute():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='empty directory for evidence/ and result files')
    args = parser.parse_args()
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    evidence = destination / 'evidence'
    evidence.mkdir(exist_ok=True)
    raw_path = evidence / 'cli.jsonl'
    output_paths = (raw_path, evidence / 'run.json', destination / 'results.json', destination / 'defects.json')
    if any(path.exists() for path in output_paths):
        parser.error('output already contains one or more run artifacts')

    plan_path = PACKAGE / 'plan.json'
    plan = read_json(plan_path)
    plan_sha = sha256(plan_path)
    baseline_sha = sha256(PACKAGE / 'baseline.json')
    candidate = PACKAGE / plan['candidate']['path']
    candidate_sha = sha256(candidate)
    if plan['baseline_sha256'] != baseline_sha or plan['candidate']['sha256'] != candidate_sha:
        parser.error('frozen baseline or candidate bytes do not match the plan')
    for relative, expected_sha in plan['design_review'].items():
        if sha256(PACKAGE / relative) != expected_sha:
            parser.error(f'frozen design material has changed: {relative}')

    target = plan['environment']
    actual_env = {
        'system': platform.system(), 'architecture': platform.machine(),
        'interpreter_version': platform.python_version(), 'python_implementation': platform.python_implementation(),
    }
    if any(target[key] != value for key, value in actual_env.items()):
        parser.error(f'target environment mismatch: {actual_env}')

    start = now()
    if datetime.fromisoformat(start) <= datetime.fromisoformat(plan['freeze']['at']):
        parser.error('run must start after the plan freeze')
    run_id = f'RCN-001-{start[:19].replace(":", "").replace("-", "")}-{uuid.uuid4().hex[:8]}'
    interpreter = Path(sys.executable).resolve()
    wrapper = ['/usr/bin/sandbox-exec', '-p', target['sandbox_profile']]
    command_head = wrapper + [str(interpreter), '-B']
    argv_head = command_head + [str(candidate)]
    timeout = target['process_timeout_seconds']
    rows = []
    with tempfile.TemporaryDirectory(prefix='rcn-001-') as task_directory:
        home = str(Path(task_directory) / 'home')
        Path(home).mkdir()
        environment = {**target['environment_values'], 'HOME': home, 'PATH': target['path_values']}
        probe_code = ('import errno, socket\n'
                      'with socket.socket() as endpoint:\n'
                      '    try: endpoint.bind(("127.0.0.1", 0))\n'
                      '    except OSError as error:\n'
                      '        print(f"IPv4 bind denied: {error.errno}")\n'
                      '        raise SystemExit(error.errno not in (errno.EPERM, errno.EACCES))\n'
                      '    else: raise SystemExit("IPv4 bind allowed")\n')
        probe_argv = command_head + ['-c', probe_code]
        probe_at = now()
        probe = subprocess.run(probe_argv, cwd=task_directory, env=environment, capture_output=True, timeout=timeout)
        if probe.returncode != 0:
            parser.error(f'network isolation preflight failed: {probe.stderr!r}')
        with raw_path.open('x', encoding='utf-8') as raw_output:
            for case in plan['checks']:
                argv = argv_head + case['operation']['args']
                call_at = now()
                try:
                    process = subprocess.run(argv, cwd=task_directory, env=environment, capture_output=True, timeout=timeout)
                    returncode, stdout, stderr, error = process.returncode, process.stdout, process.stderr, None
                except subprocess.TimeoutExpired as failure:
                    returncode, stdout, stderr = None, failure.stdout, failure.stderr
                    error = f'{type(failure).__name__}: {timeout}s'
                except OSError as failure:
                    returncode, stdout, stderr = None, b'', b''
                    error = f'{type(failure).__name__}: {failure}'
                row = {
                    'run_id': run_id, 'check_id': case['id'], 'argv': argv, 'started_at': call_at, 'ended_at': now(),
                    'returncode': returncode, 'stdout_base64': output_bytes(stdout), 'stderr_base64': output_bytes(stderr),
                    'execution_error': error,
                }
                raw_output.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
                raw_output.flush()
                rows.append(row)

    receipt = {
        'run_id': run_id, 'started_at': start, 'ended_at': now(), 'actor': ACTOR, 'plan_id': plan['id'],
        'plan_sha256': plan_sha, 'baseline_sha256': baseline_sha,
        'candidate': {**plan['candidate'], 'resolved_path_at_run': str(candidate), 'sha256_after': sha256(candidate)},
        'tool': {'script': 'tools/run.py', 'script_sha256': sha256(Path(__file__)), 'python_executable': str(interpreter),
                 'python_version': sys.version, 'sandbox_wrapper': '/usr/bin/sandbox-exec', 'platform': platform.platform()},
        'environment': {**actual_env, 'cwd_at_run': task_directory, 'sanitized_environment': environment, 'invocation_prefix': argv_head},
        'isolation_probe': {'started_at': probe_at, 'argv': probe_argv, 'returncode': probe.returncode,
                            'stdout_base64': output_bytes(probe.stdout), 'stderr_base64': output_bytes(probe.stderr)},
        'raw_output': {'path': 'evidence/cli.jsonl', 'sha256': sha256(raw_path), 'encoding': 'UTF-8 JSON Lines with exact stream bytes in base64'},
    }
    write_json(evidence / 'run.json', receipt)
    actual_checks = []
    defects = []
    for case, row in zip(plan['checks'], rows, strict=True):
        status, observation = observed_check(case, row)
        actual_checks.append({'id': case['id'], 'status': status, 'observation': observation,
                              'evidence': [{**{k: receipt['raw_output'][k] for k in ('path', 'sha256')},
                                            'locator': f'{run_id}/{case["id"]}'}]})
        if status == 'failed':
            defects.append({'id': f'DEF-{case["id"]}', 'check_ids': [case['id']], 'status': 'open',
                            'observed': observation, 'impact': case['requirement_ids'], 'retest': None})
    summary = {
        'planned': len(plan['checks']),
        'executed': sum(check['status'] != 'not_run' for check in actual_checks),
        'passed': sum(check['status'] == 'passed' for check in actual_checks),
    }
    write_json(destination / 'results.json', {'candidate_id': plan['candidate']['id'], 'baseline_sha256': baseline_sha,
                                              'plan_sha256': plan_sha, 'summary': summary, 'checks': actual_checks})
    write_json(destination / 'defects.json', defects)
    print(run_id, json.dumps(summary))
    if receipt['candidate']['sha256_after'] != candidate_sha:
        raise SystemExit('candidate bytes changed during the run')


if __name__ == '__main__':
    execute()
