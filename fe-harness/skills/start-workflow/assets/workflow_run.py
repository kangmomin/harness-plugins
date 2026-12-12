#!/usr/bin/env python3
"""실행별 경로 생성과 명시적 재개 검증. 소스/상태 본문은 변경하지 않는다.

create --cwd DIR --mode be|fe|fs|analyze|verify [--report-dir V]
resume --cwd DIR --mode MODE --state STATE_FILE
handoff --cwd DIR --state STATE_FILE --host claude|codex
gate --cwd DIR --state STATE_FILE --host claude|codex
save-verify-commands --cwd DIR --mode verify --state STATE_FILE --commands JSON
성공 시 절대 경로/실행 ID JSON 출력, 검증 실패 시 exit 2, 경로·profile·git 오류는 exit 1 BLOCKED:STORE_CONFIG.
REPORT_DIR·RUN_DIR 위치는 같은 폴더의 harness_store.py가 profile reportDir로 정한다.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid


VERIFY_COMMAND_KEYS = {'lintCommand', 'buildCommand', 'typeCheckCommand', 'testCommand'}
_STORE_SPEC = importlib.util.spec_from_file_location('harness_store', Path(__file__).with_name('harness_store.py'))
store = importlib.util.module_from_spec(_STORE_SPEC)
_STORE_SPEC.loader.exec_module(store)


def profile_value(cwd, mode):
    """mode의 profile reportDir. fs는 be 값이 비어 있지 않으면 be, 아니면 fe."""
    if mode == 'fe':
        return store.profile_report_dir(cwd, 'fe')
    value = store.profile_report_dir(cwd, 'be')
    if mode == 'fs' and not value:
        return store.profile_report_dir(cwd, 'fe')
    return value


def load_json(path):
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError('duplicate JSON key: ' + key)
            value[key] = item
        return value
    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique)


def verify_commands(data, record):
    if not isinstance(data, dict) or type(data.get('schema_version')) is not int or data['schema_version'] != 1:
        raise ValueError('invalid verify commands snapshot version')
    if data.get('run_id') != record['run_id'] or data.get('cwd') != record['cwd']:
        raise ValueError('verify commands snapshot belongs to another run or cwd')
    commands = data.get('commands')
    if not isinstance(commands, dict) or set(commands) != VERIFY_COMMAND_KEYS or not all(isinstance(value, str) for value in commands.values()):
        raise ValueError('verify commands snapshot requires four resolved command strings')
    if not isinstance(data.get('profile_path'), str) or not Path(data['profile_path']).is_absolute():
        raise ValueError('verify commands snapshot requires an absolute profile_path')
    if not isinstance(data.get('profile_sha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', data['profile_sha256']):
        raise ValueError('verify commands snapshot requires profile_sha256')
    return data


def save_verify_commands(cwd, state, source):
    state = Path(state)
    if not state.is_absolute() or state.name != 'workflow-state.md':
        raise ValueError('verify commands require the absolute STATE_FILE path')
    directory = state.parent.resolve(strict=True)
    record = load_json(directory / 'run.json')
    if not isinstance(record, dict) or record.get('cwd') != str(cwd) or record.get('mode') != 'verify' or not re.fullmatch(r'[0-9a-f]{32}', str(record.get('run_id', ''))):
        raise ValueError('verify commands run identity mismatch')
    data = verify_commands(load_json(source), record)
    destination = directory / 'verify-commands.json'
    with destination.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    return {'VERIFY_COMMANDS_FILE': str(destination), 'VERIFY_COMMANDS': data}


def run_paths(directory, record):
    paths = {
        "CWD": record["cwd"], "MODE": record["mode"], "RUN_ID": record["run_id"],
        "RUN_DIR": str(directory), "STATE_FILE": str(directory / "workflow-state.md"),
        "IMPL_NOTES": str(directory / "implementation-notes.md"),
        "WORK_REPORT": str(directory / "workflow-report.md"),
        "RESULTS_FILE": str(directory / "verification-results.json"),
        "OWNED_FILES": str(directory / "owned-files.json"),
    }
    if 'report_dir' in record:
        paths['REPORT_DIR'] = record['report_dir']
    if record['mode'] == 'verify':
        paths['VERIFY_COMMANDS_FILE'] = str(directory / 'verify-commands.json')
    return paths


def create(cwd, mode, report_dir=None, *, entry=None, verification=None):
    """report_dir: None = 기존 temp RUN_DIR + legacy REPORT_DIR, '' = doc root 기본 위치, 값 = profile 명시값."""
    if report_dir is None:
        directory = Path(tempfile.mkdtemp(prefix="harness-workflow-")).resolve()
        location = {'reportDir': store.report_location(cwd, ''), 'source': 'legacy', 'warnings': []}
    else:
        location = store.run_location(cwd, report_dir, prefix="harness-workflow-")
        directory = Path(location['runDir'])
    record = {"cwd": str(cwd), "mode": mode, "run_id": uuid.uuid4().hex,
              "report_dir": location['reportDir'], "report_dir_source": location['source']}
    if entry is not None:
        record["entry"] = entry
    if verification is not None:
        record["verification"] = verification
    (directory / "run.json").write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
    (directory / "owned-files.json").write_text("[]\n", encoding="utf-8")
    return {**run_paths(directory, record), 'warnings': location['warnings']}


def resume(cwd, mode, state):
    if not Path(state).is_absolute():
        raise ValueError("resume은 --state 절대 경로가 필요함")
    state = Path(state).resolve(strict=True)
    directory = state.parent
    record = load_json(directory / 'run.json')
    if not isinstance(record, dict):
        raise ValueError("run.json은 실행 객체여야 함")
    if state.name != "workflow-state.md" or record.get("cwd") != str(cwd) or record.get("mode") != mode:
        raise ValueError("재개 대상의 저장소·모드·상태 경로 불일치")
    if not re.fullmatch(r"[0-9a-f]{32}", record.get("run_id", "")):
        raise ValueError("재개 대상 RUN_ID가 유효하지 않음")
    warnings = []
    if 'report_dir' in record:
        if not isinstance(record['report_dir'], str) or not Path(record['report_dir']).is_absolute():
            raise ValueError("run.json report_dir는 절대 경로여야 함")
    else:
        record = {**record, 'report_dir': store.report_location(cwd, profile_value(cwd, mode))}
        warnings.append('옛 run: REPORT_DIR을 legacy 위치로 계산함 (%s)' % record['report_dir'])
    paths = run_paths(directory, record)
    text = state.read_text(encoding="utf-8")
    sections = re.findall(r"^## Run\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if len(sections) != 1:
        raise ValueError("재개 대상의 ## Run이 없거나 중복됨")
    for key in ("CWD", "MODE", "RUN_ID", "RUN_DIR"):
        values = re.findall(r"^- " + key + r": ([^\n]+)$", sections[0], re.M)
        if values != [paths[key]]:
            raise ValueError("재개 대상의 %s 불일치" % key)
    remaining = re.findall(r"^## Remaining Phases\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if len(remaining) != 1 or not remaining[0].strip():
        raise ValueError("재개 대상의 Remaining Phases가 없거나 중복됨")
    if remaining[0].strip() in ("없음", "- 없음"):
        raise ValueError("완료된 실행은 재개하지 않음 — create로 새 실행 시작")
    if mode == 'verify':
        paths['VERIFY_COMMANDS'] = verify_commands(load_json(paths['VERIFY_COMMANDS_FILE']), record)
    paths['warnings'] = warnings
    return paths


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def state_flags(text):
    sections = re.findall(r'^## Flags[ \t]*\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    if len(sections) != 1:
        raise ValueError('one Flags section required')
    flags = {}
    for key, value in re.findall(r'^- ([A-Z][A-Z_]*):[ \t]*(.*)$', sections[0], re.M):
        if key in flags:
            raise ValueError('duplicate flag: ' + key)
        flags[key] = value.split(' — ', 1)[0].strip()
    return flags


def saved_plans(record, flags, text):
    tier = flags['TIER'].split('(', 1)[0].strip()
    frozen = record.get('verification')
    if frozen is not None:
        if frozen['steps'] != flags['STEPS'] or frozen['start_sha'] != flags['START_SHA']:
            raise ValueError('saved verification inputs changed')
        if tier not in frozen['plans']:
            raise ValueError('cannot reduce the initial verification tier')
        return frozen['plans'][tier]
    sections = re.findall(r'^## Test Plan[ \t]*\n(.*?)(?=^## |\Z)', text, re.S | re.M)
    if not sections:
        return {}
    if len(sections) != 1:
        raise ValueError('duplicate Test Plan')
    plans = {}
    for block in re.findall(r'```json\s*(.*?)\s*```', sections[0], re.S):
        data = json.loads(block)
        if not isinstance(data, dict):
            raise ValueError('expected an object in Test Plan')
        if 'domain' in data:
            data = {data['domain']: data}
        for domain, item in data.items():
            if not isinstance(item, dict) or domain not in ('be', 'fe') or item.get('domain') != domain:
                raise ValueError('invalid saved Test Plan')
            if item.get('tier') == tier:
                if domain in plans:
                    raise ValueError('duplicate saved Test Plan for ' + domain)
                plans[domain] = item
    return plans


def handoff(cwd, state, host):
    """Read an unfinished run without rewriting its owner, plan or verification evidence."""
    state = Path(state)
    if not state.is_absolute() or state.name != 'workflow-state.md' or state.is_symlink():
        raise ValueError('absolute workflow-state.md required')
    if host not in ('codex', 'claude'):
        raise ValueError('unknown host')
    for name in ('run.json', 'verification-results.json', 'verify-commands.json'):
        if (state.parent / name).is_symlink():
            raise ValueError('symlinked run artifact: ' + name)
    record = load_json(state.parent / 'run.json')
    mode = record.get('mode') if isinstance(record, dict) else None
    policy = sibling('workflow_policy')
    if mode not in policy.MODES:
        raise ValueError('unknown saved mode')
    paths = resume(cwd, mode, str(state))
    text = state.read_text(encoding='utf-8')
    flags = state_flags(text)
    if flags.get('MODE') != mode or flags.get('RUN_ID') != paths['RUN_ID']:
        raise ValueError('Flags identity mismatch')
    domain, operation = policy.MODES[mode]
    origin = flags.get('HOST', 'claude')
    if origin not in ('claude', 'codex'):
        raise ValueError('invalid saved host')
    if operation == 'build':
        for key in ('HARD_MODE', 'PUBLISH_POLICY', 'ROUTE_TARGET', 'STEPS', 'TIER'):
            if not flags.get(key):
                raise ValueError('missing saved flag: ' + key)
        if flags['HARD_MODE'] not in ('true', 'false') or not re.fullmatch(
                r'ocr=(on|off),e2e=(on|off),simplify=(on|off),reflect=(on|off)', flags['STEPS']):
            raise ValueError('invalid saved steps or hard mode')
        tier = flags['TIER'].split('(', 1)[0].strip()
        if tier not in ('quick', 'light', 'standard') or domain == 'fs' and tier != 'standard':
            raise ValueError('invalid saved tier')
    saved = dict(resume_mode=mode, resume_hard=flags.get('HARD_MODE', 'false') == 'true',
                 resume_publish_policy=flags.get('PUBLISH_POLICY', 'none'),
                 resume_route_target=flags.get('ROUTE_TARGET', domain))
    if 'FS_OVERLAYS' in flags:
        selected = [] if flags['FS_OVERLAYS'] == 'none' else flags['FS_OVERLAYS'].split(',')
        if domain != 'fs' or len(set(selected)) != len(selected) or not set(selected) <= {
                'minmos-harness', 'hyeondongs-harness'}:
            raise ValueError('invalid saved fullstack overlays')
        saved['resume_overlays'] = selected
    # Why: check coherence here. The receiving adapter separately resolves actual installed skills.
    route = policy.route(dict(saved, installed={key: key for key in ('be', 'fe', 'mm', 'hd')}))
    if route['status'] != 'READY':
        raise ValueError('saved route or publish policy mismatch')
    if 'entry' in record and record['entry'] != dict(saved, host=origin):
        raise ValueError('run entry differs from saved flags')
    if operation == 'build' and 'entry' in record and 'verification' not in record:
        raise ValueError('missing frozen verification plan')
    results = Path(paths['RESULTS_FILE'])
    if results.exists() or 'entry' in record:
        data = sibling('workflow_results').load(results, paths['RUN_ID'])
        if (data['domain'], data['mode']) != (domain, operation) or data['terminal_state'] == 'DONE':
            raise ValueError('completed or mismatched verification results')
    writers = state.parent / 'writers'
    if writers.is_symlink() or writers.exists() and not writers.is_dir():
        raise ValueError('invalid writers directory')
    for path in sorted(writers.glob('*.json')):
        if path.is_symlink():
            raise ValueError('symlinked writer record')
        item = load_json(path)
        if not isinstance(item, dict) or not isinstance(item.get('receipt'), dict) or item['receipt'].get('run_id') != paths['RUN_ID']:
            raise ValueError('BLOCKED:WRITER_UNKNOWN: ' + path.name)
        if sibling('writer_guard').check_stop(item)['status'] != 'STOP_CONFIRMED':
            raise ValueError('BLOCKED:WRITER_UNKNOWN: ' + path.name)
    return {**paths, 'origin_host': origin, 'host': host, 'flags': flags, 'route_input': saved,
            'tests': saved_plans(record, flags, text) if operation == 'build' else {},
            'remaining': re.search(r'^## Remaining Phases\s*\n(.*?)(?=^## |\Z)', text, re.M | re.S)[1].strip()}


def gate(run):
    if run['MODE'] not in ('be', 'fe', 'fs'):
        raise ValueError('analysis/verification runs cannot publish')
    results = sibling('workflow_results')
    scope = sibling('workflow_scope')
    data = results.load(run['RESULTS_FILE'], run['RUN_ID'])
    owned = load_json(run['OWNED_FILES'])
    current = results.tested_tree(run['CWD'])
    artifact = scope.scope(run['CWD'], run['flags']['START_SHA'], owned)
    checked = results.check_plans(data, current, artifact, run['tests'])
    return dict(checked, publish_policy=run['route_input']['resume_publish_policy'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "resume", "handoff", "gate", "save-verify-commands"))
    parser.add_argument("--cwd", required=True)
    parser.add_argument("--mode", choices=("be", "fe", "fs", "analyze", "verify"))
    parser.add_argument("--host", choices=("codex", "claude"))
    parser.add_argument("--state")
    parser.add_argument("--commands", help='Resolved Verify commands JSON; saved once before execution')
    parser.add_argument("--report-dir", help="profile reportDir 대신 쓸 값 (테스트·수동용)")
    args = parser.parse_args()
    if args.action in ('handoff', 'gate'):
        if not args.host or not args.state or args.mode or args.commands:
            parser.error('handoff/gate require --state and --host, mode comes from the run')
    elif not args.mode or args.host:
        parser.error('--mode is required and --host is only valid for handoff/gate')
    try:
        cwd = Path(args.cwd).resolve(strict=True)
        if not cwd.is_dir():
            raise ValueError("CWD는 디렉토리여야 함")
        if args.action == "resume" and not args.state:
            raise ValueError("resume은 --state 절대 경로가 필요함")
        if args.action == "create" and args.state:
            raise ValueError("create는 기존 상태 파일을 받지 않음")
        if args.report_dir is not None and args.action != "create":
            raise ValueError("--report-dir는 create에만 씀")
        if args.action in ('handoff', 'gate'):
            result = handoff(cwd, args.state, args.host)
            if args.action == 'gate':
                result = gate(result)
        elif args.action == 'save-verify-commands':
            if args.mode != 'verify' or not args.state or not args.commands:
                raise ValueError('save-verify-commands requires verify mode, --state and --commands')
            result = save_verify_commands(cwd, args.state, args.commands)
        else:
            if args.commands:
                raise ValueError('--commands is only valid for save-verify-commands')
            if args.action == "create":
                value = args.report_dir if args.report_dir is not None else profile_value(cwd, args.mode)
                result = create(cwd, args.mode, value)
            else:
                result = resume(cwd, args.mode, args.state)
    except store.ConfigError as error:
        print("BLOCKED:STORE_CONFIG — %s" % error, file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print("BLOCKED:RUN_MISMATCH — %s" % error, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
