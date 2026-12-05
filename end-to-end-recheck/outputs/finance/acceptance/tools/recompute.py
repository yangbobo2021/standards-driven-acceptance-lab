#!/usr/bin/env python3
"""Audit the acceptance packet and recompute CLI outcomes with an integer-cents oracle."""

import argparse
import base64
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]


def reject_duplicates(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate JSON object key')
    return result


def parse(value):
    return json.loads(value, object_pairs_hook=reject_duplicates)


def read(path):
    return parse(path.read_text(encoding='utf-8'))


def require(condition, label):
    if not condition:
        raise ValueError(label)


def artifact(relative):
    path = Path(relative)
    full_path = (PACKAGE / path).resolve()
    require(not path.is_absolute() and full_path.is_relative_to(PACKAGE), f'non-local reference: {relative}')
    require(full_path.is_file(), f'missing file: {relative}')
    return full_path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bound(reference):
    path = artifact(reference['path'])
    require(sha(path) == reference['sha256'], f'byte identity mismatch: {reference["path"]}')
    return path


def timestamp(value):
    datetime_value = datetime.fromisoformat(value)
    require(datetime_value.tzinfo is not None, f'timezone missing: {value}')
    return datetime_value


def unique(items, field):
    members = {item[field]: item for item in items}
    require(len(members) == len(items), f'duplicate {field}')
    return members


def cents(amount):
    negative = amount.startswith('-')
    unsigned = amount[1:] if negative else amount
    sections = unsigned.split('.')
    if len(sections) != 2:
        raise ValueError('exactly one decimal point required')
    units, fraction = sections
    if len(units) not in range(1, 13) or len(fraction) != 2:
        raise ValueError('width')
    if not all(char in '0123456789' for char in units + fraction):
        raise ValueError('non-ASCII digit')
    coefficient = int(units) * 100 + int(fraction)
    return -coefficient if negative else coefficient


def expected_from_user_requirements(args):
    try:
        ledger, clearing = map(cents, args)
    except ValueError:
        return 2, {'error': 'INVALID_AMOUNT'}, None
    signed = ledger - clearing
    units, remainder = divmod(abs(signed), 100)
    sign = '-' if signed < 0 else ''
    return 0, {'difference': f'{sign}{units}.{remainder:02d}', 'manual_review': signed < -10 or signed > 10}, signed


def exact_object(actual, expected):
    return (type(actual) is dict and sorted(actual) == sorted(expected)
            and all((key, type(actual[key]), actual[key]) == (key, type(value), value) for key, value in expected.items()))


def run_review():
    baseline_path = artifact('baseline.json')
    plan_path = artifact('plan.json')
    baseline, plan = read(baseline_path), read(plan_path)
    submission = read(artifact('submission.json'))
    results = read(artifact(submission['results']))
    defects = read(artifact(submission['defects']))
    receipt = read(bound(submission['run_receipt']))
    require(type(baseline['schema_version']) is int and baseline['schema_version'] == 1, 'baseline schema version')
    require(baseline['profile'] == 'jrt-0364-2026' and baseline['scope'] and baseline['release_rule'], 'baseline scope, profile and rule')
    source_ids = unique(baseline['sources'], 'id')
    require(all(v['reference'] and v['kind'] in {'standard', 'informative', 'project'} for v in source_ids.values()), 'baseline source structure')
    requirements = unique(baseline['requirements'], 'id')
    for item in requirements.values():
        require(set(item['source_ids']) <= source_ids.keys() and item['criterion'] and item['disposition'] in
                {'required', 'not_applicable', 'unassessed'}, f'baseline requirement {item["id"]}')
        require(item['disposition'] == 'required' or item['reason'], f'disposition rationale {item["id"]}')
    for relative, digest in {**baseline['source_files'], **plan['design_review']}.items():
        bound({'path': relative, 'sha256': digest})
    for record in (plan, submission, results, receipt):
        require(record['baseline_sha256'] == sha(baseline_path), 'baseline digest binding')
    for record in (submission, results, receipt):
        require(record['plan_sha256'] == sha(plan_path), 'plan digest binding')
    require(plan['id'] == receipt['plan_id'] and bool(plan['freeze']['basis']), 'the identified plan was frozen')
    require(submission['candidate']['id'] == results['candidate_id'] == plan['candidate']['id'] ==
            receipt['candidate']['id'], 'candidate IDs match')
    require(len(submission['candidate']['artifacts']) == 1, 'one candidate artifact')
    candidate = submission['candidate']['artifacts'][0]
    bound(candidate)
    for field in ('path', 'sha256'):
        require(candidate[field] == plan['candidate'][field] == receipt['candidate'][field], 'candidate byte ownership')
    require(candidate['sha256'] == receipt['candidate']['sha256_after'], 'candidate bytes before and after')
    bound({'path': receipt['tool']['script'], 'sha256': receipt['tool']['script_sha256']})
    require(bool(receipt['actor'] and receipt['tool']['python_version']), 'execution identity and interpreter')
    for key in ('system', 'architecture', 'interpreter_version', 'python_implementation'):
        require(receipt['environment'][key] == plan['environment'][key], f'actual environment {key}')
    original = receipt['environment']
    planned_environment = plan['environment']
    require(original['sanitized_environment'] == {**planned_environment['environment_values'],
            'HOME': original['cwd_at_run'] + '/home', 'PATH': planned_environment['path_values']}, 'sanitized environment')
    prefix = [receipt['tool']['sandbox_wrapper'], '-p', planned_environment['sandbox_profile'],
              receipt['tool']['python_executable'], '-B', receipt['candidate']['resolved_path_at_run']]
    require(prefix == original['invocation_prefix'], 'CLI invocation wrapper and candidate path')
    probe = receipt['isolation_probe']
    require(probe['argv'][:5] == prefix[:5] and probe['returncode'] == 0 and
            base64.b64decode(probe['stdout_base64'], validate=True).startswith(b'IPv4 bind denied:'), 'network isolation probe')
    started, ended = timestamp(receipt['started_at']), timestamp(receipt['ended_at'])
    require(timestamp(plan['freeze']['at']) < started <= timestamp(probe['started_at']) <= ended, 'freeze/probe chronology')
    raw_path = bound(receipt['raw_output'])
    for reference in submission['supporting_materials']:
        bound(reference)
    lines = [parse(line) for line in raw_path.read_text(encoding='utf-8').splitlines()]
    raw_cases = unique(lines, 'check_id')
    cases = unique(plan['checks'], 'id')
    results_by_case = unique(results['checks'], 'id')
    require(raw_cases.keys() == cases.keys() == results_by_case.keys(), 'complete planned/result/raw ID join')
    required = {key for key, value in requirements.items() if value['disposition'] == 'required'}
    require(required <= {key for check in cases.values() for key in check['requirement_ids']}, 'required plan coverage')

    states = Counter()
    counters = {key: Counter() for key in sorted(required)}
    stderr_ids = []
    failed = []
    invalid_positions = set()
    delta_areas = set()
    widths = set()
    for check_id, check in cases.items():
        require(all(check[field] for field in ('method', 'preconditions', 'operation', 'expected', 'evidence_required', 'role')),
                f'plan structure: {check_id}')
        require(set(check['requirement_ids']) <= required, f'unknown linked requirement: {check_id}')
        args = check['operation']['args']
        expected_code, expected_json, delta = expected_from_user_requirements(args)
        require(check['expected']['returncode'] == expected_code and exact_object(check['expected']['stdout_json'], expected_json),
                f'frozen assertions differ from the independent requirements oracle: {check_id}')
        observed = raw_cases[check_id]
        require(observed['run_id'] == receipt['run_id'] and observed['argv'] == prefix + args, f'raw ownership or argv: {check_id}')
        require(started <= timestamp(observed['started_at']) <= timestamp(observed['ended_at']) <= ended, f'run chronology: {check_id}')
        raw_stdout = base64.b64decode(observed['stdout_base64'], validate=True)
        raw_stderr = base64.b64decode(observed['stderr_base64'], validate=True)
        if raw_stderr:
            stderr_ids.append(check_id)
        if observed['execution_error']:
            status = 'not_run'
        else:
            require(type(observed['returncode']) is int, f'exit status type: {check_id}')
            try:
                stdout_object = parse(raw_stdout.decode('utf-8'))
            except (UnicodeError, ValueError):
                stdout_object = None
            status = 'passed' if (observed['returncode'] == expected_code and exact_object(stdout_object, expected_json)) else 'failed'
        assertable = results_by_case[check_id]
        require(assertable['status'] == status, f'producer status contradicts the original subprocess results: {check_id}')
        if status == 'passed':
            require(assertable['observation']['returncode'] == observed['returncode'] and
                    exact_object(assertable['observation']['stdout_json'], expected_json), f'producer observation: {check_id}')
        links = assertable['evidence']
        require(len(links) == 1 and bound(links[0]) == raw_path and
                links[0]['locator'] == f'{receipt["run_id"]}/{check_id}', f'raw row evidence reference: {check_id}')
        if status == 'failed':
            failed.append(check_id)
        states[status] += 1
        for requirement in check['requirement_ids']:
            counters[requirement][status] += 1
        if status == 'passed' and delta is not None:
            if delta in {-11, -10, -9, 0, 9, 10, 11}:
                delta_areas.add(delta)
            if check_id.startswith('WIDTH-'):
                widths.add((('-' if args[0].startswith('-') else '+'), len(args[0].lstrip('-').split('.')[0])))
        if status == 'passed' and check_id.startswith('BAD-') and check_id.rsplit('-', 1)[-1] in {'L', 'R'}:
            position = check_id.rsplit('-', 1)[-1]
            invalid_positions.add((args[{'L': 0, 'R': 1}[position]], position))

    recomputed = {'planned': len(cases), 'executed': states['passed'] + states['failed'], 'passed': states['passed']}
    require(exact_object(results['summary'], recomputed), 'reported counts differ from recomputation')
    require(type(defects) is list and set(failed) == {item for defect in defects for item in defect['check_ids']}, 'defects linkage')
    for defect in defects:
        require(all(key in defect for key in ('id', 'check_ids', 'status', 'observed', 'impact', 'retest')), 'defect field structure')
    require(delta_areas == {-11, -10, -9, 0, 9, 10, 11}, 'signed threshold boundary coverage')
    require(widths == {(sign, count) for sign in ('+', '-') for count in range(1, 13)}, 'signed width coverage')
    invalid_left = {value for value, position in invalid_positions if position == 'L'}
    invalid_right = {value for value, position in invalid_positions if position == 'R'}
    require(invalid_left == invalid_right and len(invalid_left) == 22, 'invalid grammar categories mirrored across operands')
    return {
        'reviewed_at': datetime.now(timezone.utc).isoformat(),
        'review_actor': 'Codex /root/recheck_financial, independent recomputation phase',
        'submission_id': submission['id'], 'run_id': receipt['run_id'], 'candidate_id': submission['candidate']['id'],
        'baseline_sha256': sha(baseline_path), 'plan_sha256': sha(plan_path),
        'input_files_verified': True, 'summary': recomputed, 'checks_by_requirement': {k: dict(v) for k, v in counters.items()},
        'signed_boundary_cents': sorted(delta_areas), 'signed_operand_width_groups': [list(group) for group in sorted(widths)],
        'mirrored_invalid_format_groups': len(invalid_left), 'stderr_nonempty_checks': stderr_ids,
        'failed_checks': failed, 'not_run_count': states['not_run'],
        'method': 'Byte digests and exact argv; raw JSONL streams decoded; independent ASCII grammar parser and signed integer-cents oracle; producer results independently matched.',
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save', type=Path, help='write review JSON to a new file')
    arguments = parser.parse_args()
    result = json.dumps(run_review(), ensure_ascii=False, indent=2) + '\n'
    if arguments.save:
        with arguments.save.open('x', encoding='utf-8') as output:
            output.write(result)
    print(result, end='')
