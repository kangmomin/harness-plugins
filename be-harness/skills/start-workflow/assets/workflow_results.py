#!/usr/bin/env python3
"""Version 1 verification evidence. One orchestrator serially records agent results.

Commands: tree --cwd DIR; validate FILE; init --out FILE --run-id ID --domain
be|fe|fs --mode build|analyze|verify --cwd DIR; record FILE --run-id ID
[--event JSON|-]... [--tree-cwd DIR [--include-head]] [--terminal-state STATE].
JSON is authoritative; Markdown is a view. Never reconstruct a successful
terminal result from prose.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

KINDS = {'unit', 'integration', 'e2e', 'readback', 'scope', 'lint', 'typecheck', 'build', 'pr'}
VERDICTS = {'PASS', 'WARN', 'FAIL', 'INCONCLUSIVE', 'PARTIAL', 'SKIPPED'}
DOMAINS = {'be', 'fe', 'fs'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def terminal(value):
    return value in ('DONE', 'RUNNING') or isinstance(value, str) and value.startswith(('BLOCKED:', 'SKIPPED:'))


def tree_valid(value):
    if not isinstance(value, dict) or not all(isinstance(value.get(key), str) for key in ('head', 'content_sha256')):
        return False
    if not re.fullmatch(r'[0-9a-f]{40,64}', value['head']) or not re.fullmatch(r'[0-9a-f]{64}', value['content_sha256']):
        return False
    if 'fingerprint_version' not in value:
        return 'head_sensitive' not in value
    return type(value['fingerprint_version']) is int and value['fingerprint_version'] == 2 and type(value.get('head_sensitive')) is bool


def same_tree(recorded, current):
    if not tree_valid(recorded) or not tree_valid(current):
        return False
    if recorded.get('fingerprint_version') != 2 or current.get('fingerprint_version') != 2:
        return recorded == current
    return recorded['content_sha256'] == current['content_sha256'] and (
        not (recorded['head_sensitive'] or current['head_sensitive']) or recorded['head'] == current['head'])


def tested_tree(cwd, include_head=False):
    location = cwd
    def git(*args):
        result = subprocess.run(['git', '-C', str(location), *args], capture_output=True, check=True, timeout=30)
        return result.stdout
    root = Path(os.fsdecode(git('rev-parse', '--show-toplevel').rstrip(b'\n')))
    location = root
    head = git('rev-parse', 'HEAD').decode().strip()
    names = set(git('ls-files', '--cached', '--others', '--exclude-standard', '-z').split(b'\0'))
    gitlinks = set()
    for entry in git('ls-tree', '-r', '-z', 'HEAD').split(b'\0'):
        if entry:
            metadata, name = entry.split(b'\t', 1)
            names.add(name)
            if metadata.startswith(b'160000 '):
                gitlinks.add(name)
    for entry in git('ls-files', '--stage', '-z').split(b'\0'):
        if entry:
            metadata, name = entry.split(b'\t', 1)
            require(metadata.split()[2] == b'0', 'unmerged index entry')
            if metadata.startswith(b'160000 '):
                gitlinks.add(name)
    digest = hashlib.sha256(b'harness-worktree-v2\0')
    for name in sorted(names - {b''}):
        target = root / os.fsdecode(name)
        require(not any(parent.is_symlink() for parent in target.parents if parent != root and root in parent.parents),
                'symlink parent in tracked path: ' + os.fsdecode(name))
        try:
            mode = target.lstat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            continue
        if stat.S_ISLNK(mode):
            kind, content = b'120000', os.fsencode(os.readlink(target))
        elif stat.S_ISREG(mode):
            kind = b'100755' if mode & 0o111 else b'100644'
            content = target.read_bytes()
        elif stat.S_ISDIR(mode) and name in gitlinks:
            require((target / '.git').exists(), 'uninitialized submodule: ' + os.fsdecode(name))
            child_root = Path(os.fsdecode(git('-C', str(target), 'rev-parse', '--show-toplevel').rstrip(b'\n')))
            require(child_root.resolve() == target.resolve(), 'invalid submodule worktree: ' + os.fsdecode(name))
            child = tested_tree(target, include_head=True)
            kind, content = b'160000', (child['head'] + ':' + child['content_sha256']).encode('ascii')
        elif stat.S_ISDIR(mode):
            continue  # A tracked file replaced by a directory is represented by its actual child files.
        else:
            raise ValueError('unsupported file type: ' + os.fsdecode(name))
        for field in (name, kind, content):
            digest.update(len(field).to_bytes(8, 'big') + field)
    require(git('rev-parse', 'HEAD').decode().strip() == head, 'HEAD changed during fingerprint')
    return {'head': head, 'content_sha256': digest.hexdigest(), 'fingerprint_version': 2, 'head_sensitive': include_head}


def event_key(event):
    return event['domain'], event['kind'], event.get('case_id'), event['iteration']


def validate(data, run_id=None):
    require(isinstance(data, dict) and data.get('schema_version') == 1, 'unsupported result schema_version')
    require(nonempty(data.get('run_id')), 'run_id required')
    require(run_id is None or data['run_id'] == run_id, 'result run_id mismatch')
    require(data.get('mode') in ('build', 'analyze', 'verify') and data.get('domain') in DOMAINS, 'result mode/domain invalid')
    require(terminal(data.get('terminal_state')), 'result terminal_state invalid')
    require(tree_valid(data.get('tested_tree')), 'result tested_tree invalid')
    for key in ('targets', 'cases', 'events', 'fixes'):
        require(isinstance(data.get(key), list), key + ' must be an array')
    targets, cases, events, fixes = {}, {}, {}, set()
    for target in data['targets']:
        require(isinstance(target, dict) and all(nonempty(target.get(k)) for k in ('target_id', 'protocol', 'operation')), 'target identity required')
        require(target['target_id'] not in targets, 'duplicate target_id')
        require(type(target.get('supported')) is bool, 'target supported boolean required')
        require(target['supported'] or nonempty(target.get('reason')), 'unsupported target reason required')
        require(target['protocol'] in ('HTTP', 'GRPC', 'BROWSER') or not target['supported'], 'unknown protocol cannot be supported')
        if target['protocol'] == 'BROWSER':
            require(data['domain'] in ('fe', 'fs'), 'browser target requires a frontend run')
        if target['protocol'] == 'HTTP':
            require(bool(re.fullmatch(r'(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) /\S*', target['operation'])), 'HTTP operation must be METHOD /path')
        targets[target['target_id']] = target
    for case in data['cases']:
        require(isinstance(case, dict) and all(nonempty(case.get(k)) for k in ('case_id', 'target_id', 'category', 'name')), 'case identity required')
        require(case['case_id'] not in cases and case['target_id'] in targets, 'duplicate case_id or unknown target_id')
        cases[case['case_id']] = case
    for event in data['events']:
        require(isinstance(event, dict) and event.get('domain') in DOMAINS and event.get('kind') in KINDS, 'event domain/kind invalid')
        require(data['domain'] == 'fs' or event['domain'] == data['domain'], 'event outside run domain')
        require(nonempty(event.get('phase')) and type(event.get('iteration')) is int and event['iteration'] > 0, 'event phase/iteration required')
        require(event.get('verdict') in VERDICTS and terminal(event.get('terminal_state')), 'event verdict/terminal_state invalid')
        require(event['verdict'] != 'PASS' or event['terminal_state'] == 'DONE', 'PASS requires a completed event')
        require(tree_valid(event.get('tested_tree')), 'event tested_tree required')
        key = event_key(event)
        require(key not in events, 'conflicting duplicate event key')
        if event['kind'] in ('unit', 'integration'):
            require(type(event.get('regression_count')) is int and event['regression_count'] >= 0, event['kind'] + ' regression_count required')
            require(event['verdict'] != 'PASS' or event['regression_count'] == 0, 'PASS conflicts with regressions')
        if event['kind'] == 'scope':
            require(nonempty(event.get('review_id')) and event.get('review_stage') in ('initial', 'followup'), 'scope review identity required')
            require(type(event.get('ql_iteration')) is int and event['ql_iteration'] > 0, 'scope ql_iteration required')
            require(type(event.get('evidence_complete')) is bool, 'scope evidence_complete boolean required')
            missing = event.get('missing_evidence')
            require(isinstance(missing, list) and all(nonempty(item) for item in missing), 'scope missing_evidence array required')
            require(event['evidence_complete'] == (not missing), 'scope evidence completeness conflicts with missing evidence')
            require(event['verdict'] != 'PASS' or event['evidence_complete'], 'scope PASS requires complete evidence')
            evidence = event.get('scope')
            if evidence is not None:
                require(isinstance(evidence, dict) and all(nonempty(evidence.get(k)) for k in ('artifact', 'artifact_sha256', 'root', 'start_sha', 'content_sha256')), 'scope artifact identity required')
                require(Path(evidence['artifact']).is_absolute() and Path(evidence['root']).is_absolute(), 'scope artifact/root must be absolute')
                require(bool(re.fullmatch(r'[0-9a-f]{40,64}', evidence['start_sha'])) and all(re.fullmatch(r'[0-9a-f]{64}', evidence[k]) for k in ('content_sha256', 'artifact_sha256')), 'scope hashes invalid')
            require(not event['evidence_complete'] or evidence is not None, 'complete scope requires artifact evidence')
        if event['kind'] == 'e2e':
            require(event.get('case_id') in cases, 'unknown e2e case_id')
            target = targets[cases[event['case_id']]['target_id']]
            require(event.get('protocol') == target['protocol'], 'case protocol differs from target')
            require(all(nonempty(event.get(k)) for k in ('request', 'expected', 'actual')), 'e2e request/expected/actual required')
            require(type(event.get('server_contact')) is bool and type(event.get('client_error')) is bool, 'e2e contact/client_error booleans required')
            require(not event['client_error'] or not event['server_contact'], 'client parsing failure cannot prove server contact')
            if event['protocol'] == 'GRPC':
                require(event.get('streaming') in ('unary', 'server', 'client', 'bidi'), 'gRPC streaming mode required')
                require(event.get('deadline') is None or isinstance(event['deadline'], (str, int, float)), 'gRPC deadline evidence invalid')
                require(event.get('status_origin') in ('server', 'client', 'unknown', 'none'), 'gRPC status_origin required')
                if event['status_origin'] == 'server':
                    require(event['server_contact'] and nonempty(event.get('server_status')), 'server status requires server evidence')
                else:
                    require(event.get('server_status') is None, 'client/unknown status cannot be a server_status')
                require(event['verdict'] != 'PASS' or event['status_origin'] == 'server', 'gRPC PASS requires server result')
            if event['protocol'] == 'BROWSER':
                require(event['domain'] == 'fe', 'browser event requires fe domain')
                require(event.get('runner') in ('playwright', 'cypress') and nonempty(event.get('test_id')),
                        'browser runner and exact test_id required')
                require(event.get('outcome') in ('passed', 'failed', 'skipped', 'interrupted', 'flaky', 'timedOut'),
                        'browser runner outcome required')
                require(event['verdict'] != 'PASS' or target['supported'] and not event['client_error']
                        and event['outcome'] == 'passed', 'browser PASS requires a passed test')
            else:
                require(event['verdict'] != 'PASS' or target['supported'] and event['server_contact'] and not event['client_error'], 'PASS lacks supported server-call evidence')
        else:
            require(event.get('case_id') is None, 'non-e2e event cannot name a case')
        events[key] = event
    for fix in data['fixes']:
        require(isinstance(fix, dict) and all(nonempty(fix.get(k)) for k in ('domain', 'phase', 'case_id', 'cause', 'change', 'attribution', 'rebuild')), 'fix fields required')
        require(type(fix.get('iteration')) is int, 'fix iteration required')
        key = fix['domain'], 'e2e', fix['case_id'], fix['iteration']
        require(key in events and key not in fixes, 'unknown or duplicate fix case/iteration')
        require(events[key]['phase'] == fix['phase'] and events[key]['verdict'] == 'FAIL', 'fix must reference that failed phase/attempt')
        fixes.add(key)
    # Final passing evidence must describe the final tested tree, never a prior build.
    for event in latest(data).values():
        if event['kind'] == 'scope' and data['terminal_state'] == 'DONE':
            require(event['evidence_complete'] and event['terminal_state'] == 'DONE' and event['verdict'] in ('PASS', 'WARN'),
                    'completed run requires accepted scope evidence')
        if event['verdict'] == 'PASS' and data['terminal_state'] == 'DONE':
            require(same_tree(event['tested_tree'], data['tested_tree']), 'final PASS describes a different tested tree')
    return data


def publish_text(directory, basename, content):
    """Atomic no-overwrite publication. Unsupported hard links are an error."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', prefix='.harness-report-', suffix='.tmp', dir=directory, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        sequence = 1
        while True:
            target = directory / (basename + ('' if sequence == 1 else '-%d' % sequence) + '.md')
            try:
                os.link(temporary, target)
                return target.resolve()
            except FileExistsError:
                sequence += 1
    finally:
        if temporary is not None:
            temporary.unlink()


def latest(data):
    result = {}
    for event in data['events']:
        key = event['domain'], event['kind'], event.get('case_id')
        if key not in result or event['iteration'] > result[key]['iteration']:
            result[key] = event
    return result


def suite_accepted(event, required):
    if event['regression_count']:
        return False
    if event['verdict'] == 'SKIPPED':
        return event['kind'] not in required and event['terminal_state'].startswith('SKIPPED:')
    return event['terminal_state'] == 'DONE' and event['verdict'] in ('PASS', 'WARN')


def test_summary(data, required=()):
    validate(data)
    require(set(required) <= {'unit', 'integration'}, 'unknown required test suite')
    events = [event for event in latest(data).values() if event['kind'] in ('unit', 'integration')]
    for kind in required:
        require(any(event['kind'] == kind for event in events), 'missing required verification: ' + kind)
    if not events:
        verdict = 'INCONCLUSIVE'
    elif any(not suite_accepted(event, required) for event in events):
        verdict = 'FAIL'
    elif any(event['verdict'] == 'WARN' for event in events):
        verdict = 'WARN'
    elif all(event['verdict'] == 'SKIPPED' for event in events):
        verdict = 'SKIPPED'
    else:
        verdict = 'PASS'
    return {'verdict': verdict, 'regression_count': sum(event['regression_count'] for event in events), 'suites': events}


def load(filename, run_id=None):
    with open(filename, encoding='utf-8') as stream:
        return validate(json.load(stream), run_id)


def e2e_gaps(data):
    """Use declared IDs even when different operations share a normalized URL."""
    cases = {case['case_id']: case['target_id'] for case in data['cases']}
    seen, exercised = set(), set()
    for event in data['events']:
        if event['kind'] != 'e2e':
            continue
        case_id = event['case_id']
        seen.add(case_id)
        ran = event['outcome'] != 'skipped' if event['protocol'] == 'BROWSER' else event['server_contact']
        if ran and not event['client_error']:
            exercised.add(cases[case_id])
    return ([target['target_id'] for target in data['targets'] if target['target_id'] not in exercised],
            [case_id for case_id in cases if case_id not in seen])


def check_e2e_history(data):
    report = data.get('e2e', {})
    require(isinstance(report, dict), 'invalid e2e summary')
    for field in ('unresolved', 'uncovered'):
        require(report.get(field, []) == [], 'test gate: e2e ' + field)
    # BE reports treat a passing retry without a documented fix as inconclusive.
    fixed = {(fix['case_id'], fix['iteration']) for fix in data['fixes'] if fix['domain'] == 'be'}
    uncertain = set()
    for event in data['events']:
        if event['kind'] != 'e2e' or event['domain'] != 'be':
            continue
        case = event['case_id']
        if event['verdict'] == 'FAIL':
            require((case, event['iteration']) in fixed, 'test gate: missing e2e fix: ' + case)
        elif event['verdict'] != 'PASS':
            uncertain.add(case)
    require(not uncertain.difference(case for case, _ in fixed), 'test gate: inconclusive e2e retry')


def gate_tests(data, required):
    suites = set(required) & {'unit', 'integration'}
    summary = test_summary(data, suites)
    require(summary['verdict'] != 'FAIL', 'test gate: failing, skipped or unfinished suite')
    if 'e2e' in required:
        uncalled, missing = e2e_gaps(data)
        require(not uncalled and not missing, f'test gate: uncalled targets {uncalled}, missing cases {missing}')
        events = [event for event in latest(data).values() if event['kind'] == 'e2e']
        require(events, 'missing required verification: e2e')
        for event in events:
            require(event['terminal_state'] == 'DONE' and event['verdict'] == 'PASS',
                    'test gate: e2e not passed: ' + event['case_id'])
        check_e2e_history(data)


def check_current(data, current, required, *, gate=False):
    """Freshness is independent of the optional pre-publication test gate."""
    validate(data)
    require(tree_valid(current), 'invalid current tree')
    require(set(required) <= KINDS - {'pr'}, 'unknown required verification kind')
    events = [e for e in latest(data).values() if e['kind'] != 'pr']
    for kind in required:
        require(any(e['kind'] == kind for e in events), 'missing required verification: ' + kind)
    for event in events:
        label = event['domain'] + ':' + event['kind'] + ':' + str(event.get('case_id'))
        require(same_tree(event['tested_tree'], current), 'stale verification: ' + label)
        require(event['terminal_state'] != 'RUNNING', 'unfinished verification: ' + label)
    require(same_tree(data['tested_tree'], current), 'result tree is not the current tree — refresh it: record FILE --run-id ID --tree-cwd DIR')
    if gate:
        gate_tests(data, required)
        return {'current': True, 'run_id': data['run_id'], 'checks': len(events), 'test_gate': 'PASS'}
    return {'current': True, 'run_id': data['run_id'], 'checks': len(events),
            'note': 'freshness only; FAIL/BLOCKED and required-case coverage still govern publication'}


def check_scope(data, current_scope, domain='be'):
    """Require accepted independent review of the current index AND working scope."""
    validate(data)
    event = latest(data).get((domain, 'scope', None))
    require(event is not None, 'missing required verification: scope')
    require(event['evidence_complete'] and event['terminal_state'] == 'DONE' and event['verdict'] in ('PASS', 'WARN'),
            'scope review incomplete or not accepted')
    require(isinstance(current_scope, dict) and current_scope.get('schema_version') == 1, 'current scope artifact required')
    raw = Path(event['scope']['artifact']).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == event['scope']['artifact_sha256'], 'reviewed scope artifact changed')
    reviewed = json.loads(raw)
    require(reviewed.get('schema_version') == 1 and all(reviewed.get(key) == event['scope'][key] for key in ('root', 'start_sha', 'content_sha256')), 'reviewed scope identity mismatch')
    for key in ('patch', 'index_patch'):
        require(nonempty(reviewed.get(key + '_file')) and Path(reviewed[key + '_file']).is_absolute(), 'readable scope patches required — collect the review scope again with --patch-dir')
        payload = Path(reviewed[key + '_file']).read_bytes()
        require(hashlib.sha256(payload).hexdigest() == reviewed.get(key + '_sha256'), 'reviewed scope patch changed: ' + key)
    require(all(event['scope'][key] == current_scope.get(key) for key in ('root', 'start_sha', 'content_sha256')),
            'stale scope evidence: collect and review changed scope')
    return {'ready': True, 'run_id': data['run_id'], 'review_id': event['review_id'], 'verdict': event['verdict']}


def check_plans(data, current, current_scope, plans):
    """A fullstack run needs evidence for each domain, even for shared suite names."""
    validate(data)
    require(data['mode'] == 'build' and data['terminal_state'] == 'RUNNING', 'only an open build can publish')
    domains = ('be', 'fe') if data['domain'] == 'fs' else (data['domain'],)
    require(isinstance(plans, dict) and set(plans) == set(domains), 'BLOCKED:TEST_PLAN: missing frozen plan')
    required = set()
    for domain in domains:
        plan = plans[domain]
        require(isinstance(plan, dict) and plan.get('domain') == domain and isinstance(plan.get('required'), list)
                and 'scope' in plan['required'] and isinstance(plan.get('required_tests'), list)
                and set(plan['required_tests']) <= set(plan['required']), 'invalid Test Plan: ' + domain)
        required.update(plan['required'])
    checked = check_current(data, current, required)
    # Why: one domain can legitimately skip a suite required in the other.
    gate_tests(data, required & {'e2e'})
    events = latest(data).values()
    for domain in domains:
        check_scope(data, current_scope, domain)
        for kind in plans[domain]['required']:
            matching = [e for e in events if e['domain'] == domain and e['kind'] == kind]
            require(matching and all(e['terminal_state'] == 'DONE' and e['verdict'] in ('PASS', 'WARN')
                                     for e in matching), 'required result missing or unsuccessful: ' + domain + '/' + kind)
    return dict(checked, test_gate='PASS', scope=list(domains),
                note='Evidence only. Check authorization, fullstack prerequisites and assumptions separately.')


def record(filename, run_id, events=(), tree_cwd=None, include_head=False, terminal_state=None):
    """Append events and refresh root tree/state; publish atomically only after full validation."""
    require(events or tree_cwd is not None or terminal_state is not None, 'record requires --event, --tree-cwd or --terminal-state')
    require(tree_cwd is not None or not include_head, '--include-head requires --tree-cwd')
    path = Path(filename)
    require(not path.is_symlink(), 'result file must not be a symlink')
    data = load(path, run_id)
    for raw in events:
        event = json.loads(sys.stdin.read() if raw == '-' else raw)
        require(isinstance(event, dict), 'event must be a JSON object')
        if event.get('kind') == 'scope':
            # Why: these two fields only label the review in checks and the archive; a missing label must not block the record.
            event.setdefault('review_id', 'scope-%s' % event.get('iteration'))
            event.setdefault('review_stage', 'initial')
        data['events'].append(event)
    if tree_cwd is not None:
        data['tested_tree'] = tested_tree(tree_cwd, include_head)
    if terminal_state is not None:
        data['terminal_state'] = terminal_state
    validate(data, run_id)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', prefix='.' + path.name + '.', suffix='.tmp', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, stat.S_IMODE(path.stat().st_mode))
        os.replace(temporary, path)
        temporary = None  # Committed: the temporary name no longer exists.
    finally:
        if temporary is not None:
            temporary.unlink()
    return {'recorded': len(events), 'run_id': data['run_id'], 'events': len(data['events']),
            'terminal_state': data['terminal_state'], 'tested_tree': data['tested_tree']}


def initialize(filename, run_id, domain, mode, cwd, include_head=False):
    result = validate({'schema_version': 1, 'run_id': run_id, 'domain': domain, 'mode': mode,
        'terminal_state': 'RUNNING', 'tested_tree': tested_tree(cwd, include_head),
        'targets': [], 'cases': [], 'events': [], 'fixes': []})
    with open(filename, 'x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    tree = sub.add_parser('tree')
    tree.add_argument('--cwd', required=True)
    tree.add_argument('--include-head', action='store_true', help='Keep commit identity as a verification input')
    check = sub.add_parser('validate')
    check.add_argument('file')
    check.add_argument('--run-id')
    summary = sub.add_parser('test-summary')
    summary.add_argument('file')
    summary.add_argument('--run-id', required=True)
    summary.add_argument('--require', action='append', default=[])
    fresh = sub.add_parser('check-current')
    fresh.add_argument('file')
    fresh.add_argument('--run-id', required=True)
    fresh.add_argument('--cwd', required=True)
    fresh.add_argument('--require', action='append', default=[])
    fresh.add_argument('--gate-tests', action='store_true', help='Also enforce required suite and E2E results before publication')
    fresh.add_argument('--include-head', action='store_true')
    review = sub.add_parser('check-scope')
    review.add_argument('file')
    review.add_argument('--run-id', required=True)
    review.add_argument('--scope', required=True, help='Fresh workflow_scope.py output; collection must have exited 0')
    review.add_argument('--domain', choices=('be', 'fe'), default='be')
    writer = sub.add_parser('record')
    writer.add_argument('file')
    writer.add_argument('--run-id', required=True)
    writer.add_argument('--event', action='append', default=[], help="One JSON object; '-' reads it from stdin")
    writer.add_argument('--tree-cwd', help='Refresh the root tested_tree from this worktree')
    writer.add_argument('--include-head', action='store_true')
    writer.add_argument('--terminal-state')
    init = sub.add_parser('init')
    for key in ('out', 'run-id', 'domain', 'mode', 'cwd'):
        init.add_argument('--' + key, required=True)
    init.add_argument('--include-head', action='store_true')
    args = parser.parse_args()
    try:
        if args.command == 'tree':
            result = tested_tree(args.cwd, args.include_head)
        elif args.command == 'validate':
            data = load(args.file, args.run_id)
            result = {'valid': True, 'run_id': data['run_id'], 'events': len(data['events'])}
        elif args.command == 'check-current':
            result = check_current(load(args.file, args.run_id), tested_tree(args.cwd, args.include_head), args.require,
                                   gate=args.gate_tests)
        elif args.command == 'test-summary':
            result = test_summary(load(args.file, args.run_id), args.require)
        elif args.command == 'check-scope':
            result = check_scope(load(args.file, args.run_id), json.loads(Path(args.scope).read_text()), args.domain)
        elif args.command == 'record':
            result = record(args.file, args.run_id, args.event, args.tree_cwd, args.include_head, args.terminal_state)
        else:
            result = initialize(args.out, args.run_id, args.domain, args.mode, args.cwd, args.include_head)
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        print('result error: ' + str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
