#!/usr/bin/env python3
"""PreToolUse hook: refuse `git push` while the branch has unresolved [Assumption] tags (#46).

Canonical procedure: commit-push Step 3. A hook cannot ask the person, so it only blocks.
A PASS of `git_checks.py assumptions` (with reviewed literal tags) for the same HEAD lets the push go.
"""
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

CHECKS = Path(__file__).resolve().parents[1] / 'skills/commit/assets/git_checks.py'
# shortcut: reads the hook's cwd, not `git -C dir` or `cd dir &&`; upgrade if pushes from other dirs slip through.
PUSH = re.compile(r'(^|[;&|(\s])git(\s+-[cC]\s+\S+|\s+--?[\w-]+(=\S+)?)*\s+push\b')
SHOWN = 5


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


def decide(command, cwd):
    """Return the deny reason, or None to let the call run."""
    if not PUSH.search(command):
        return None
    checks = load_checks()
    try:
        root = checks.repository(cwd)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    # Why: the hook cannot know the PR base. The remote default branch is the usual one; without it, do not guess.
    base = ref(checks, root, 'refs/remotes/origin/HEAD')
    if not base:
        return None
    message_base = ref(checks, root, '@{upstream}') or base
    try:
        result = checks.assumption_gate(root, base, message_base)
        if result['status'] == 'PASS' or checks.passed(root) == result['head']:
            return None
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return f'Assumption Gate 검사 실패: {exc}. 원인을 고친 뒤 다시 push 하세요.'
    items = [f"{t['path']}:{t['line']} — {t['text'].strip()}" for t in result['code_tags']]
    items += [f"{m['commit'][:12]} — {m['message'].strip().splitlines()[0]}" for m in result['message_tags']]
    more = f'\n… 외 {len(items) - SHOWN}건' if len(items) > SHOWN else ''
    return (f'[Assumption] 태그 {len(items)}건이 남아 push 를 막았습니다 (base {base}, 메시지 범위 {message_base}..HEAD).\n'
            + '\n'.join(items[:SHOWN]) + more
            + '\n/common:commit-push Step 3(Assumption Gate)으로 항목별 확인을 받으세요. '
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
