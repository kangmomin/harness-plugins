#!/usr/bin/env python3
"""harness_config.py — 공통 설정 파일(.claude/harness.config.json) 결정적 resolve.

be/fe/common start-workflow 가 Pre-flight 에서 1회 실행한다. 읽기 전용이며 파일을 쓰지 않는다.
  python3 harness_config.py resolve --cwd DIR --codex-mode MODE --codex-source SOURCE \
      [--e2e-enabled true|false] [--reflect]
우선순위: CLI 플래그 > harness.config.json > profile > 기본값.
"""
import argparse
import json
from pathlib import Path
import re
import sys

CONFIG_PATH = Path('.claude') / 'harness.config.json'
ENGINES = ('codex', 'gemini', 'claude')
CODEX_MODES = ('none', 'mix', 'max')
# 첫 글자를 영숫자로 제한한다: '-' 로 시작하면 gemini CLI 가 모델명이 아니라 플래그(--yolo 등)로 읽는다.
MODEL = re.compile(r'^(?:[A-Za-z0-9][A-Za-z0-9._:/-]*)?$')
# 허용 키 트리. dict = 하위 객체, 그 외 = 값 종류.
SCHEMA = {
    'version': 'version',
    'review': {
        'enabled': 'bool',
        'engine': 'engine',
        'points': {'plan': 'bool', 'quality': 'bool'},
        'gemini': {'model': 'model'},
    },
    'steps': {'ocr': 'bool', 'e2e': 'bool', 'simplifyLoop': 'bool', 'reflect': 'bool'},
}


def valid(kind, value):
    if kind == 'bool':
        return isinstance(value, bool)
    if kind == 'engine':
        return value in ENGINES
    if kind == 'model':
        return isinstance(value, str) and bool(MODEL.match(value))
    if kind == 'version':
        return value == 1
    return False


def flatten(node, schema, prefix, out, diagnostics):
    """유효한 leaf 만 dotted key 로 모은다. 무효 키는 그 키만 버리고 진단을 남긴다."""
    for key, value in node.items():
        path = prefix + key
        kind = schema.get(key)
        if kind is None:
            diagnostics.append({'code': 'UNKNOWN_KEY', 'key': path})
        elif isinstance(kind, dict):
            if isinstance(value, dict):
                flatten(value, kind, path + '.', out, diagnostics)
            else:
                diagnostics.append({'code': 'INVALID_KEY', 'key': path})
        elif valid(kind, value):
            out[path] = value
        else:
            diagnostics.append({'code': 'INVALID_KEY', 'key': path})


def load(cwd):
    path = Path(cwd) / CONFIG_PATH
    diagnostics = []
    if not path.is_file():
        return {}, diagnostics, None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        # 파싱 실패 = 파일 전체 무시. 일부만 신뢰하면 토글 의미가 뒤섞인다.
        return {}, [{'code': 'PARSE_ERROR', 'key': str(CONFIG_PATH), 'detail': str(exc)}], str(path)
    if not isinstance(data, dict):
        return {}, [{'code': 'PARSE_ERROR', 'key': str(CONFIG_PATH), 'detail': 'root is not an object'}], str(path)
    flat = {}
    flatten(data, SCHEMA, '', flat, diagnostics)
    return flat, diagnostics, str(path)


def resolve(cwd, codex_mode, codex_source, e2e_enabled=None, reflect_flag=False, *, host='claude'):
    if host not in ('claude', 'codex'):
        raise ValueError('unsupported host')
    flat, diagnostics, path = load(cwd)
    values, sources = {}, {}

    def pick(name, key, fallback, fallback_source):
        if key in flat:
            values[name], sources[name] = flat[key], 'config'
        else:
            values[name], sources[name] = fallback, fallback_source

    # codexMode: 명시 입력(--codex 플래그·질문 응답 = source flag)이 가장 우선.
    # config 가 실제로 codex 리뷰어를 남길 때만 profile none 을 mix 로 올린다.
    mode, mode_source = codex_mode, codex_source
    wants_codex = (flat.get('review.enabled', True) and flat.get('review.engine') == 'codex'
                   and (flat.get('review.points.plan', True) or flat.get('review.points.quality', True)))
    if host == 'codex':
        # Why: codexMode describes delegation from Claude. A native host never delegates to itself.
        mode, mode_source = 'none', 'host'
    elif mode == 'none' and codex_source != 'flag' and wants_codex:
        mode, mode_source = 'mix', 'config'
    values['codexMode'], sources['codexMode'] = mode, mode_source

    pick('review.enabled', 'review.enabled', True, 'default')
    default_engine = host if mode == 'none' else 'codex'
    pick('review.engine', 'review.engine', default_engine, 'profile' if host == 'claude' and codex_source == 'profile' else 'default')
    if host == 'claude' and mode == 'none' and values['review.engine'] == 'codex':
        # none 인데 codex 엔진이 남는 경우: 명시 none 이 이겼거나(진단) 리뷰가 꺼져 있어 쓰이지 않는다.
        values['review.engine'] = 'claude'
        sources['review.engine'] = 'flag' if codex_source == 'flag' else sources['review.engine']
        if codex_source == 'flag' and wants_codex:
            diagnostics.append({'code': 'CODEX_DISABLED_BY_FLAG', 'key': 'review.engine'})
    for point in ('plan', 'quality'):
        pick('review.points.' + point, 'review.points.' + point, True, 'default')
    pick('review.gemini.model', 'review.gemini.model', '', 'default')

    pick('steps.ocr', 'steps.ocr', True, 'default')
    pick('steps.e2e', 'steps.e2e', True if e2e_enabled is None else e2e_enabled,
         'default' if e2e_enabled is None else 'profile')
    pick('steps.simplifyLoop', 'steps.simplifyLoop', True, 'default')
    pick('steps.reflect', 'steps.reflect', False, 'default')
    if reflect_flag:
        values['steps.reflect'], sources['steps.reflect'] = True, 'flag'

    # Why: disabling a second engine keeps the host's own review in place.
    reviewers = {}
    for point in ('plan', 'quality'):
        on = values['review.enabled'] and values['review.points.' + point]
        reviewers[point] = values['review.engine'] if on else host

    on_off = lambda flag: 'on' if flag else 'off'
    flags = {
        'REVIEW': 'plan={plan},quality={quality}'.format(**reviewers),
        'STEPS': 'ocr={},e2e={},simplify={},reflect={}'.format(
            on_off(values['steps.ocr']), on_off(values['steps.e2e']),
            on_off(values['steps.simplifyLoop']), on_off(values['steps.reflect'])),
    }
    if 'gemini' in reviewers.values():
        flags['GEMINI_MODEL'] = values['review.gemini.model'] or '-'
    return {
        'config_path': path,
        'values': values,
        'sources': sources,
        'reviewers': reviewers,
        'flags': flags,
        'diagnostics': diagnostics,
    }


def test_plan(domain, tier, steps, profile):
    """Resolve active suites from the saved STEPS and the profile.py resolve output."""
    if domain not in ('be', 'fe') or tier not in ('quick', 'light', 'standard'):
        raise ValueError('invalid domain or tier')
    if not re.fullmatch(r'ocr=(on|off),e2e=(on|off),simplify=(on|off),reflect=(on|off)', steps):
        raise ValueError('invalid STEPS')
    if not isinstance(profile, dict) or not all(isinstance(profile.get(k), dict) for k in ('values', 'commands')):
        raise ValueError('profile.py resolve JSON required')
    values = profile['values']

    def configured(key):
        command = profile['commands'].get(key)
        if command is None and key not in values:
            return False
        if not isinstance(command, dict) or not isinstance(command.get('value'), str):
            raise ValueError('invalid resolved command: ' + key)
        return bool(command['value'].strip())

    suites = ['unit'] if configured('testCommand') else []
    if domain == 'be' and configured('makeTestCommand'):
        suites.append('integration')
    skip = None
    if tier == 'quick':
        skip = 'SKIPPED:TIER_QUICK'
    elif 'e2e=off' in steps:
        skip = 'SKIPPED:CONFIG'
    elif domain == 'fe':
        if values.get('e2eRunner') == 'none' or not configured('e2eCommand'):
            skip = 'SKIPPED:DISABLED'
    elif not configured('runServerCommand') or not values.get('serverUrl', '').strip():
        skip = 'SKIPPED:PROFILE_EMPTY'

    loop = ['--max-iter', '3' if tier == 'standard' else '2']
    if skip:
        loop = ['--unit-only', *loop] if domain == 'fe' else []
    elif tier == 'light':
        loop.insert(0, '--smoke')
    tests = suites + ([] if skip else ['e2e'])
    required = ['scope', *tests]
    for key, kind in (('buildCommand', 'build'), ('typeCheckCommand', 'typecheck'), ('lintCommand', 'lint')):
        if (kind != 'lint' or tier != 'quick') and configured(key):
            required.append(kind)
    if tier == 'standard':
        required.append('readback')
    return {'domain': domain, 'tier': tier, 'e2e_skip': skip, 'loop_args': loop,
            'suites': suites, 'required_tests': tests, 'required': required}


def parse_bool(text):
    if text not in ('true', 'false'):
        raise argparse.ArgumentTypeError('expected true|false')
    return text == 'true'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    r = sub.add_parser('resolve')
    r.add_argument('--cwd', required=True)
    r.add_argument('--codex-mode', choices=CODEX_MODES)
    r.add_argument('--host', choices=('claude', 'codex'), default='claude')
    r.add_argument('--codex-source', default='default', choices=('flag', 'profile', 'default'))
    r.add_argument('--e2e-enabled', type=parse_bool)
    r.add_argument('--reflect', action='store_true')
    plan = sub.add_parser('test-plan', help='Read profile.py resolve JSON from stdin')
    plan.add_argument('--domain', choices=('be', 'fe'), required=True)
    plan.add_argument('--tier', choices=('quick', 'light', 'standard'), required=True)
    plan.add_argument('--steps', required=True)
    args = parser.parse_args(argv)
    if args.command == 'test-plan':
        try:
            result = test_plan(args.domain, args.tier, args.steps, json.load(sys.stdin))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    else:
        if args.host == 'claude' and args.codex_mode is None:
            parser.error('--codex-mode is required on the Claude host')
        result = resolve(args.cwd, args.codex_mode or 'none', args.codex_source, args.e2e_enabled, args.reflect, host=args.host)
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write('\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
