#!/usr/bin/env python3
"""PreToolUse hook: refuse `git push` while the branch has unresolved [Assumption] tags (#46).

Canonical procedure: commit-push Step 3. A hook cannot ask the person, so it only blocks.
Only exact reviewed literal lines can be excluded from a new scan.
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

CHECKS = Path(__file__).resolve().parents[1] / 'skills/commit/assets/git_checks.py'
PUSH = re.compile(r"""(^|[;&|(\s])(?i:git(?:\.exe)?)(?:\s+-[cC]\s+(?:"[^"]*"|'[^']*'|\S+)|\s+--?[\w-]+(?:=\S+)?)*\s+push(?=\s|$|[;&|)])""")
SHOWN = 5
SIMPLE_FLAGS = {
    '--set-upstream', '--force', '--force-with-lease', '--force-if-includes', '--dry-run',
    '--atomic', '--no-verify', '--quiet', '--verbose', '--progress', '--porcelain',
    '--thin', '--no-thin', '--signed', '--no-signed', '--ipv4', '--ipv6',
}


def load_checks():
    spec = importlib.util.spec_from_file_location('git_checks', CHECKS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ref(checks, root, name):
    try:
        return checks.git(root, 'rev-parse', '--abbrev-ref', name).decode().strip()
    except ValueError:
        return None


def deny(reason):
    print(json.dumps({'hookSpecificOutput': {
        'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': reason}}))


def push_args(command, cwd):
    """Parse literal arguments only. Never run shell input to discover a ref."""
    words = shlex.shlex(command, posix=True, punctuation_chars=True)
    if os.name == 'nt':
        words.escape = ''
    words.commenters = ''  # A ref like trunk#42 is a single shell word.
    words.whitespace_split = True
    words.whitespace = ' \t\r'
    parts = list(words)
    if not parts or parts[0].lower() not in ('git', 'git.exe') or any(re.search(r'[\n$`]', word) for word in parts):
        raise ValueError('push를 리터럴 ref로 별도 실행하세요')
    if len(parts) > 1 and not parts[1].startswith('-') and parts[1] != 'push':
        # A commit message may mention git push. Keep rejecting compound commands.
        if not any(re.fullmatch(r'[();<>|&]+', word) for word in parts):
            return None
    directory = Path(cwd)
    i = 1
    while i < len(parts) and parts[i] != 'push':
        if parts[i] == '-C' and i + 1 < len(parts):
            directory /= parts[i + 1]
            i += 2
        elif parts[i] in ('--no-pager', '--no-optional-locks'):
            i += 1
        else:
            raise ValueError('저장소를 확인할 수 없습니다. git push를 별도로 실행하세요')
    if i >= len(parts):
        raise ValueError('push 인자를 확인할 수 없습니다')
    positional, options, delete = [], True, False
    args = iter(parts[i + 1:])
    for arg in args:
        if re.fullmatch(r'[();<>|&]+', arg):
            raise ValueError('push를 별도 명령으로 실행하세요')
        if options and arg == '--':
            options = False
        elif options and arg in ('-o', '--push-option', '--receive-pack', '--exec'):
            if next(args, None) is None:
                raise ValueError('push 옵션 값이 없습니다')
        elif options and arg in ('--delete', '-d'):
            delete = True
        elif options and arg.startswith('-'):
            if not (re.fullmatch(r'-[ufqvn46]+', arg) or arg in SIMPLE_FLAGS or
                    arg.startswith(('-o', '--push-option=', '--receive-pack=', '--exec=', '--force-with-lease='))):
                raise ValueError('일괄 push 또는 미지원 옵션입니다. 원격과 브랜치를 명시하세요')
        else:
            positional.append(arg)
    remote = positional.pop(0) if positional else None
    return directory, remote, [] if delete else (positional or None)


def implicit_source(checks, root, remote, base):
    # Why: git push without refspecs can publish other branches via repository configuration.
    keys = checks.git(root, 'config', '--name-only', '--list', '-z').decode().split('\0')
    if any(key.startswith('remote.') and key.endswith('.push') and
           (not remote or key == f'remote.{remote}.push') for key in keys):
        raise ValueError('remote.push 설정이 있습니다. 원격과 ref를 명시하세요')
    if 'push.default' in keys:
        mode = checks.git(root, 'config', '--get', 'push.default').decode().strip().lower()
        if mode == 'matching':
            raise ValueError('push.default=matching입니다. 원격과 ref를 명시하세요')
    destination = ref(checks, root, '@{push}')
    if remote and (not destination or not destination.startswith(remote + '/')):
        branch = ref(checks, root, 'HEAD')
        destination = ref(checks, root, f'refs/remotes/{remote}/{branch}')
    return 'HEAD', destination or base


def sources(checks, root, remote, specs, base):
    if specs is None:
        yield implicit_source(checks, root, remote, base)
        return
    for spec in specs:
        source, colon, dest = spec.removeprefix('+').partition(':')
        if not source and dest:
            continue  # deletion
        if not source or '*' in spec or (colon and not dest):
            raise ValueError('명시적인 push ref가 필요합니다')
        destination = dest or (ref(checks, root, 'HEAD') if source == 'HEAD' else source)
        if not destination:
            raise ValueError('push 대상 브랜치를 확인할 수 없습니다')
        message_base = None
        if not destination.startswith('refs/tags/'):
            tracking = 'refs/remotes/' + remote + '/' + destination.removeprefix('refs/heads/')
            message_base = ref(checks, root, tracking)
        yield source, message_base or base


def decide(command, cwd):
    """Return the deny reason, or None to let the call run."""
    command = command.strip().replace('\\\n', '')
    if not PUSH.search(command):
        return None
    try:
        parsed = push_args(command, cwd)
        if parsed is None:
            return None
        directory, remote, specs = parsed
    except ValueError as exc:
        return f'Assumption Gate 검사 실패: {exc}'
    checks = load_checks()
    try:
        root = checks.repository(directory)
    except ValueError as exc:
        if directory != Path(cwd):
            return f'Assumption Gate 검사 실패: git -C 경로를 확인하세요. {exc}'
        return None
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f'Assumption Gate 검사 실패: {exc}'
    try:
        base = ref(checks, root, 'refs/remotes/origin/HEAD')
        if not base:
            return None
        for source, message_base in sources(checks, root, remote, specs, base):
            result = checks.assumption_gate(root, base, message_base, source_ref=source, use_review=True)
            if result['status'] != 'PASS':
                return reason(result, source, base, message_base)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return f'Assumption Gate 검사 실패: {exc}. 원인을 고친 뒤 다시 push 하세요.'
    return None


def reason(result, source, base, message_base):
    items = [f"{t['path']}:{t['line']} — {t['text'].strip()}" for t in result['code_tags']]
    items += [f"{m['commit'][:12]} — {m['message'].strip().splitlines()[0]}" for m in result['message_tags']]
    more = f'\n… 외 {len(items) - SHOWN}건' if len(items) > SHOWN else ''
    return (f'[Assumption] 태그 {len(items)}건이 남아 push 를 막았습니다 (base {base}, 메시지 범위 {message_base}..{source}).\n'
            + '\n'.join(items[:SHOWN]) + more
            + '\ncommit-push 스킬의 Step 3(Assumption Gate)으로 항목별 확인을 받으세요. '
            + '리터럴 태그만 남았으면 git_checks.py assumptions --literal-tags 로 PASS 를 받은 뒤 다시 push 하세요.')


def main():
    try:
        event = json.load(sys.stdin)
        command = event.get('tool_input', {}).get('command', '')
        cwd = event.get('cwd') or '.'
    except (ValueError, AttributeError):
        return 0
    reason = decide(command, cwd) if isinstance(command, str) else None
    if reason:
        deny(reason)
    return 0


if __name__ == '__main__':
    sys.exit(main())
