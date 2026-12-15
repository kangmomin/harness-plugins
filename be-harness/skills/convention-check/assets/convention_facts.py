#!/usr/bin/env python3
"""convention-check의 결정적 사전 검사 — LLM 없이 판정할 수 있는 컨벤션 사실만 계산한다.

계약: workflow_scope.py가 만든 scope JSON(--scope FILE, 또는 - = stdin)을 입력으로 받는다.
      범위를 다시 계산하지 않는다. 결과는 stdout JSON 1건이며 판정 근거(path·line·detail)를 포함한다.
종료: 0 = 검사 완료(위반이 있어도 0) / 2 = BLOCKED:CONVENTION_FACTS (입력·git 오류 — 호출자는 LLM 절차로 폴백).
의존: 표준 라이브러리만. POSIX 전용 모듈을 쓰지 않는다. 텍스트는 UTF-8로 명시해 읽는다.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

CHECKS = ('new-dependency', 'sql-in-literal', 'component-path', 'hooks-coverage',
          'import-alias', 'commit-prefix', 'hooks-disable', 'fe-rules')
PATTERNS = ('feature-based', 'atomic', 'flat')
DEP_SECTIONS = ('dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies')
# 이 스크립트가 파싱하지 않는 매니페스트 — 호출자(LLM)가 이 목록만 확인한다.
OTHER_MANIFESTS = {'go.work', 'pyproject.toml', 'Pipfile', 'setup.py', 'setup.cfg', 'Cargo.toml',
                   'build.gradle', 'build.gradle.kts', 'pom.xml', 'Gemfile', 'composer.json'}
SKIP_DIRS = {'node_modules', 'vendor'}
# 대문자 IN만 본다: 소문자 `in (1)`은 주석·문장과 구분되지 않는다. `IN (?)`·`IN (:name)`은
# sqlx.In·GORM 같은 슬라이스 확장 관용구일 수 있어 판정하지 않는다 (LLM 몫).
SQL_IN_SINGLE = re.compile(r"\b(?:NOT\s+)?IN\s*\(\s*('(?:[^']|'')*'|-?\d+(?:\.\d+)?|\$\d+)\s*\)")
SQL_SKIP_SUFFIXES = {'.md', '.mdx', '.txt', '.rst', '.lock', '.sum', '.svg', '.json'}
COMPONENT_SUFFIXES = {'.tsx', '.jsx', '.vue'}
COMPONENT_SKIP_PARTS = {'__tests__', '__mocks__', 'test', 'tests', 'e2e', 'stories', '.storybook', 'app', 'pages'}
COMPONENT_SKIP_MARKS = ('.test.', '.spec.', '.stories.', '.story.')
ATOMIC_LEVELS = {'atoms', 'molecules', 'organisms', 'templates'}
SCRIPT_SUFFIXES = {'.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs', '.vue'}
# Why: check_new_comments.py 와 같은 제외 기준이다. -I 실행이라 그 파일을 import 하지 못해 복사한다.
RULE_SKIP_DIRS = SKIP_DIRS | {'dist', 'build', 'coverage', '.next', 'testdata', '__tests__', '__mocks__', 'e2e',
                              'cypress', 'playwright', 'generated', '__generated__', 'test', 'tests', 'stories', '.storybook'}
RULE_SKIP_MARKS = ('.test.', '.spec.', '.gen.', '.generated.', '.stories.', '.story.')
RULE_SKIP_SUFFIXES = ('_test.go', '.pb.go', '.pb.gw.go', '_gen.go', '_string.go', '.d.ts')
GENERATED_HEADER = re.compile(r'Code generated .* DO NOT EDIT|@generated|auto-generated', re.I)
JS_SUFFIXES = (SCRIPT_SUFFIXES - {'.vue'}) | {'.mts', '.cts'}
TS_SUFFIXES = {'.ts', '.tsx', '.mts', '.cts'}
REACT_SUFFIXES = {'.tsx', '.jsx'}
GO_IMPORT = re.compile(r'^\s*(?:import\s+)?(?:([A-Za-z_]\w*|\.)\s+)?"([^"\s]+)"\s*(?://.*)?$')
GO_IMPORT_GREP = r'^[[:space:]]*(import[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*[[:space:]]+)?"[^"]+"[[:space:]]*(//.*)?$'
JS_IMPORT = re.compile(r"""^\s*import\s+(?!type\b)(?:(\*\s*as\s+)?([A-Za-z_$][\w$]*)\s*,?\s*)?(?:\{([^}]*)\}\s*)?from\s+['"]([^'"]+)['"]""")
JS_REQUIRE = re.compile(r"""^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*require\(\s*['"]([^'"]+)['"]\s*\)""")
JS_IMPORT_GREP = r'(^[[:space:]]*import[[:space:]].*from[[:space:]]*.)|require\('
COMMIT_SKIP = ('Revert "', 'fixup! ', 'squash! ', 'amend! ')
HOOKS_DISABLE = re.compile(r'eslint-disable(?:-next-line|-line)?\b.*react-hooks/exhaustive-deps')
STRING = re.compile(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`""")
TS_ANY = re.compile(r'(?:[:<,|&(\[]|=>|\bas|\bextends|\bkeyof)\s*any\b(?![\w$])|^\s*(?:export\s+)?type\s+\w+(?:<[^>]*>)?\s*=\s*any\b')
TS_ENUM = re.compile(r'^\s*(?:export\s+)?(?:declare\s+)?(?:const\s+)?enum\s+[A-Za-z_$]')
PROPS_TYPE = re.compile(r'^\s*(?:export\s+)?type\s+[A-Z]\w*Props\s*(?:<[^=]*>)?\s*=\s*\{')
PROPS_NAME = re.compile(r'\bfunction\s+([A-Z]\w*)\s*(?:<[^(]*>)?\s*\(\s*(?:\{[^}]*\}|[A-Za-z_$][\w$]*)\s*:\s*([A-Z]\w*Props)\b')
PROPS_INTERFACE = re.compile(r'^\s*(?:export\s+)?interface\s+[A-Z]\w*Props\b[^{]*\{\s*$')
BOOL_MEMBER = re.compile(r'^\s*(?:readonly\s+)?([A-Za-z_$][\w$]*)\??\s*:\s*boolean\s*[;,]?\s*$')
BOOL_PREFIX = re.compile(r'^(?:is|has|should)[A-Z]')
# Why: HTML·React·Radix 가 정한 이름이라 접두사를 붙이면 그 API 와 어긋난다.
BOOL_NAMES = {'disabled', 'checked', 'readOnly', 'required', 'selected', 'hidden', 'open', 'multiple',
              'autoFocus', 'asChild', 'defaultChecked', 'defaultOpen'}
DEFAULT_EXPORT = re.compile(r'^\s*export\s+default\b')
ARROW_COMPONENT = re.compile(r'^\s*(?:export\s+)?const\s+[A-Z][a-z][A-Za-z0-9]*\s*(?::[^=]+)?='
                             r'\s*(?:async\s*)?(?:<[^>]*>\s*)?(?:\(|[A-Za-z_$][\w$]*\s*=>)')
EXPORT_COMPONENT = re.compile(r'^\s*export\s+(?:async\s+)?function\s+[A-Z]')
LODASH = re.compile(r"""^\s*import\s+(?!type\b)[^'"]*from\s+['"]lodash['"]|\brequire\(\s*['"]lodash['"]\s*\)""")
IMG_TAG = re.compile(r'<img\b')


class FactsError(ValueError):
    pass


def git(root, *args, check=True):
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, timeout=30)
    if check and result.returncode:
        raise FactsError('git ' + args[0] + ' failed: ' + result.stderr.decode('utf-8', errors='replace').strip())
    return result


def base_text(root, start, path):
    """START 시점 내용. 그때 없던 파일이면 None."""
    listed = git(root, 'ls-tree', '--name-only', start, '--', path).stdout
    if not listed.strip():
        return None
    return git(root, 'show', start + ':' + path).stdout.decode('utf-8', errors='replace')


def current_text(root, path):
    target = Path(root) / path
    if not target.is_file() or target.is_symlink():
        return None
    return target.read_bytes().decode('utf-8', errors='replace')


def line_of(text, needle):
    for number, line in enumerate(text.splitlines(), 1):
        if needle in line:
            return number
    return None


def finding(tag, severity, path, line, detail):
    return dict(tag=tag, severity=severity, path=path, line=line, detail=detail)


def skipped_dir(path):
    return any(part in SKIP_DIRS for part in PurePosixPath(path).parts[:-1])


def go_requires(text):
    """go.mod require 지시자 → {module: indirect 여부}. 단일행·블록 모두 지원."""
    modules, in_block = {}, False
    for raw in text.splitlines():
        line = raw.strip()
        if in_block:
            if line.startswith(')'):
                in_block = False
                continue
            body = line
        elif re.match(r'^require\s*\($', line):
            in_block = True
            continue
        elif line.startswith('require '):
            body = line[len('require '):].strip()
        else:
            continue
        code, _, comment = body.partition('//')
        parts = code.split()
        if len(parts) >= 2:
            modules[parts[0].strip('"')] = 'indirect' in comment
    return modules


def package_deps(text):
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError('package.json root is not an object')
    deps = {}
    for section in DEP_SECTIONS:
        values = data.get(section) or {}
        if not isinstance(values, dict):
            raise ValueError(section + ' is not an object')
        for name in values:
            deps.setdefault(name, section)
    return deps


def new_dependencies(root, start, paths):
    findings, unchecked = [], []
    for path in paths:
        name = PurePosixPath(path).name
        if skipped_dir(path):
            continue
        is_requirements = name.startswith('requirements') and name.endswith('.txt')
        if name in OTHER_MANIFESTS or is_requirements:
            unchecked.append(dict(path=path, reason='unsupported manifest'))
            continue
        if name not in ('go.mod', 'package.json'):
            continue
        current = current_text(root, path)
        if current is None:
            continue
        before = base_text(root, start, path) or ''
        if name == 'go.mod':
            old, new = go_requires(before), go_requires(current)
            for module, indirect in sorted(new.items()):
                if indirect:
                    # 간접 의존은 직접 의존을 추가한 결과다. 직접 의존만 의도 확인 대상이다.
                    continue
                if module not in old:
                    detail = module + ' — 새 직접 의존'
                elif old[module]:
                    detail = module + ' — indirect에서 직접 의존으로 승격'
                else:
                    continue
                findings.append(finding('NEW_DEPENDENCY', 'ERROR', path, line_of(current, module), detail))
        else:
            try:
                old = package_deps(before) if before.strip() else {}
                new = package_deps(current)
            except ValueError as exc:
                unchecked.append(dict(path=path, reason='parse error: ' + str(exc)))
                continue
            for package, section in sorted(new.items()):
                if package not in old:
                    findings.append(finding('NEW_DEPENDENCY', 'ERROR', path, line_of(current, '"' + package + '"'),
                                            package + ' — ' + section + '에 새로 추가'))
    return findings, unchecked


def unquote(name):
    if not name.startswith('"'):
        return name
    # git은 비ASCII 경로를 C 문자열(8진 이스케이프)로 인용한다.
    raw = name[1:-1].encode('latin-1', errors='backslashreplace').decode('unicode_escape')
    return raw.encode('latin-1', errors='replace').decode('utf-8', errors='replace')


def added_lines(patch):
    """통합 diff → [(path, line, text)]. 현재(+) 쪽 줄 번호를 쓴다."""
    found, path, number, in_hunk = [], None, 0, False
    for line in patch.split('\n'):
        if line.startswith('diff --git '):
            path, in_hunk = None, False
        elif not in_hunk and line.startswith('+++ '):
            target = unquote(line[4:].rstrip('\r'))
            path = None if target == '/dev/null' else target[2:] if target.startswith('b/') else target
        elif line.startswith('@@'):
            hunk = re.match(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@', line)
            if hunk:
                number, in_hunk = int(hunk[1]), True
        elif in_hunk and line.startswith('+'):
            if path:
                found.append((path, number, line[1:].rstrip('\r')))
            number += 1
        elif in_hunk and line.startswith(' '):
            number += 1
    return found


def read_patch(data, key):
    if isinstance(data.get(key), str):
        return data[key]
    file_key = key + '_file'
    if file_key not in data:
        return ''
    payload = Path(data[file_key]).read_bytes()
    expected = data.get(key + '_sha256')
    if expected and hashlib.sha256(payload).hexdigest() != expected:
        raise FactsError(file_key + ' sha256 mismatch')
    return payload.decode('utf-8', errors='surrogateescape')


def sql_in_literals(root, data):
    lines = added_lines(read_patch(data, 'patch')) + added_lines(read_patch(data, 'index_patch'))
    for path in data.get('owned_untracked', []):
        text = current_text(root, path)
        if text is not None:
            lines += [(path, number, line) for number, line in enumerate(text.splitlines(), 1)]
    findings, seen = [], set()
    for path, number, text in lines:
        if PurePosixPath(path).suffix.lower() in SQL_SKIP_SUFFIXES or skipped_dir(path):
            continue
        for match in SQL_IN_SINGLE.finditer(text):
            key = (path, text.strip(), match.group(0))
            if key in seen:
                continue
            seen.add(key)
            findings.append(finding('SQL_PATTERN', 'ERROR', path, number,
                                    '`' + match.group(0) + '` — 단일 값 IN. `= ` 비교로 바꾼다'))
    return findings


def is_component(path):
    pure = PurePosixPath(path)
    if pure.suffix not in COMPONENT_SUFFIXES or skipped_dir(path):
        return False
    if any(mark in pure.name for mark in COMPONENT_SKIP_MARKS):
        return False
    if any(part in COMPONENT_SKIP_PARTS for part in pure.parts[:-1]):
        return False
    stem = pure.name.split('.')[0]
    name = pure.parent.name if stem == 'index' else stem
    return bool(name) and name[0].isupper()


def component_location_ok(parts, pattern):
    dirs = parts[:-1]
    in_components = 'components' in dirs
    if pattern == 'flat':
        return in_components
    if pattern == 'atomic':
        return any(dirs[i] == 'components' and i + 1 < len(dirs) and dirs[i + 1] in ATOMIC_LEVELS
                   for i in range(len(dirs)))
    # feature-based: features/{도메인}/components/ 또는 features 밖의 공용 components/
    for i, part in enumerate(dirs):
        if part == 'features':
            return i + 2 < len(dirs) and dirs[i + 2] == 'components'
    return in_components


EXPECTED = {
    'feature-based': 'features/{도메인}/components/{ComponentName}/ (공용은 components/)',
    'atomic': 'components/{atoms|molecules|organisms|templates}/{ComponentName}/',
    'flat': 'components/{ComponentName}/',
}


def component_paths(root, start, data, pattern):
    findings = []
    for path in data.get('read', []):
        if not is_component(path) or base_text(root, start, path) is not None:
            continue  # 새로 추가된 컴포넌트 파일만 본다
        if not component_location_ok(PurePosixPath(path).parts, pattern):
            findings.append(finding('COMPONENT_PATH', 'WARN', path, None,
                                    'componentPattern=' + pattern + ' 기대 위치: ' + EXPECTED[pattern] + ' — 파일을 옮기지 말고 보고만'))
    return findings


def declares(root, directory, package):
    text = current_text(root, (directory / 'package.json').as_posix()) if directory.parts else current_text(root, 'package.json')
    if text is None:
        return False
    try:
        return package in package_deps(text)
    except ValueError:
        return False


def declared(root, path, package):
    """path 의 조상 package.json 중 하나가 package 를 선언하면 True."""
    directory = PurePosixPath(path).parent
    return any(declares(root, d, package) for d in (directory, *directory.parents))


def hooks_coverage(root, data):
    """변경된 스크립트 파일마다 조상 package.json 중 하나가 react-hooks ESLint 플러그인을 선언하면 True."""
    sources = [p for p in data.get('read', []) if PurePosixPath(p).suffix in SCRIPT_SUFFIXES and not skipped_dir(p)]
    targets = [PurePosixPath(p).parent for p in sources] or [PurePosixPath('')]
    for directory in targets:
        chain = [directory, *directory.parents] if directory.parts else [directory]
        if not any(declares(root, d, 'eslint-plugin-react-hooks') for d in chain):
            return False
    return True


def sources(root, data):
    """새 줄이 있는 파일 → [(path, 본문, 새 줄 번호)]. index 쪽 줄 번호는 index 본문 기준이다."""
    found = []
    for key in ('patch', 'index_patch'):
        numbers = {}
        for path, number, _ in added_lines(read_patch(data, key)):
            numbers.setdefault(path, set()).add(number)
        for path, lines in numbers.items():
            if key == 'patch':
                text = current_text(root, path)
            else:
                shown = git(root, 'show', ':' + path, check=False)
                text = shown.stdout.decode('utf-8', errors='replace') if shown.returncode == 0 else None
            if text is not None:
                found.append((path, text, lines))
    for path in data.get('owned_untracked', []):
        text = current_text(root, path)
        if text is not None:
            found.append((path, text, set(range(1, text.count('\n') + 2))))
    return [s for s in found if not rule_skipped(s[0], s[1])]


def rule_skipped(path, text):
    pure = PurePosixPath(path)
    if pure.name.endswith(RULE_SKIP_SUFFIXES) or any(mark in pure.name for mark in RULE_SKIP_MARKS):
        return True
    if any(part in RULE_SKIP_DIRS for part in pure.parts[:-1]):
        return True
    return bool(GENERATED_HEADER.search('\n'.join(text.split('\n', 10)[:10])))


def new_lines(text, numbers):
    lines = text.split('\n')
    return [(n, lines[n - 1]) for n in sorted(numbers) if 0 < n <= len(lines)]


def code_part(line):
    """문자열·주석을 뺀 코드. 여러 줄 블록 주석의 가운데 줄은 빈 문자열이다."""
    if line.lstrip().startswith(('*', '/*')):
        return ''
    line = re.sub(r'/\*.*?\*/', '', STRING.sub('""', line))
    return line.split('//', 1)[0]


def go_bindings(line):
    match = GO_IMPORT.match(line)
    if not match or match[1] in ('_', '.'):
        return []
    return [((match[2], 'import'), match[1] or '')]


def js_bindings(line):
    """import·require 한 줄 → [((모듈, 형태), 로컬 이름)]. 이름을 바꾸지 않은 named import 는 ''."""
    match = JS_REQUIRE.match(line)
    if match:
        return [((match[2], 'require'), match[1])]
    match = JS_IMPORT.match(line)
    if not match:
        return []
    module, found = match[4], []
    if match[2]:
        found.append(((module, 'namespace' if match[1] else 'default'), match[2]))
    for item in (match[3] or '').split(','):
        parts = item.split()
        if parts and parts[0] != 'type':
            found.append(((module, 'named:' + parts[0]), parts[2] if len(parts) == 3 and parts[1] == 'as' else ''))
    return found


def go_external(root, path, module, cache):
    directory = PurePosixPath(path).parent
    for d in (directory, *directory.parents):
        if d not in cache:
            text = current_text(root, (d / 'go.mod').as_posix() if d.parts else 'go.mod')
            cache[d] = None if text is None else list(go_requires(text))
        if cache[d] is not None:
            return any(module == m or module.startswith(m + '/') for m in cache[d])
    return False


def js_external(root, path, module):
    if module.startswith(('.', '/', 'node:', 'next/')) or module in ('react', 'next'):
        return False
    name = '/'.join(module.split('/')[:2 if module.startswith('@') else 1])
    return declared(root, path, name)


def start_imports(root, start, language):
    """START 시점 저장소의 import 줄 → {(모듈, 형태): {로컬 이름}}."""
    if language == 'go':
        pattern, specs, parse = GO_IMPORT_GREP, ['*.go'], go_bindings
    else:
        pattern, specs, parse = JS_IMPORT_GREP, ['*' + s for s in sorted(JS_SUFFIXES)], js_bindings
    result = git(root, 'grep', '-I', '--null', '-E', '-e', pattern, start, '--', *specs, check=False)
    if result.returncode not in (0, 1):
        raise FactsError('git grep failed: ' + result.stderr.decode('utf-8', errors='replace').strip())
    names = {}
    for raw in result.stdout.decode('utf-8', errors='replace').splitlines():
        path, _, line = raw.partition('\0')
        if skipped_dir(path[len(start) + 1:]):
            continue
        for key, name in parse(line):
            names.setdefault(key, set()).add(name)
    return names


def import_aliases(root, start, found):
    findings, known, go_mods = [], {}, {}
    for path, text, numbers in found:
        suffix = PurePosixPath(path).suffix
        language = 'go' if suffix == '.go' else 'js' if suffix in JS_SUFFIXES else None
        if language is None:
            continue
        for number, line in new_lines(text, numbers):
            for (module, form), name in (go_bindings if language == 'go' else js_bindings)(line):
                external = go_external(root, path, module, go_mods) if language == 'go' else js_external(root, path, module)
                if not external:
                    continue
                if language not in known:
                    known[language] = start_imports(root, start, language)
                before = known[language].get((module, form), set())
                # Why: 기존 이름이 둘 이상이면 따를 관례가 없다.
                if len(before) == 1 and name not in before:
                    old = next(iter(before))
                    findings.append(finding('IMPORT_ALIAS', 'WARN', path, number, '`' + module + '` ' + form + ' 이름 `'
                                            + (name or '(alias 없음)') + '` — 기존 `' + (old or '(alias 없음)') + '`'))
    return findings


def commit_prefix(root, start, head, prefixes):
    allowed = re.compile(r'^(?:' + '|'.join(map(re.escape, prefixes)) + r'): \S')
    log = git(root, 'log', '--first-parent', '--no-merges', '--format=%h%x09%s', start + '..' + head).stdout
    findings = []
    for line in log.decode('utf-8', errors='replace').splitlines():
        sha, _, subject = line.partition('\t')
        if not subject.startswith(COMMIT_SKIP) and not allowed.match(subject):
            findings.append(finding('COMMIT_PREFIX', 'WARN', None, None,
                                    sha + ' `' + subject + '` — 허용 Prefix: ' + ', '.join(prefixes)))
    return findings


def hooks_disable(found):
    findings = []
    for path, text, numbers in found:
        if PurePosixPath(path).suffix not in JS_SUFFIXES:
            continue
        lines = text.split('\n')
        for number, line in new_lines(text, numbers):
            match = HOOKS_DISABLE.search(line)
            if not match or re.search(r'\s--\s*\S', line[match.end():]):
                continue
            above = lines[number - 2].strip().lstrip('/*').strip() if number > 1 else ''
            if not above.startswith('Why:'):
                findings.append(finding('HOOKS_DISABLE', 'WARN', path, number,
                                        'react-hooks/exhaustive-deps 비활성화에 사유 없음 — `-- 사유` 또는 윗줄 `Why:` 주석'))
    return findings


def bool_props(text, numbers):
    """interface XxxProps 본문 바로 아래의 boolean 멤버 중 접두사가 없는 새 줄."""
    found, depth = [], 0
    for number, line in enumerate(text.split('\n'), 1):
        code = code_part(line)
        if depth == 0:
            depth = 1 if PROPS_INTERFACE.match(code) else 0
            continue
        member = BOOL_MEMBER.match(code)
        if depth == 1 and member and number in numbers and member[1] not in BOOL_NAMES and not BOOL_PREFIX.match(member[1]):
            found.append((number, member[1]))
        depth += code.count('{') - code.count('}')
    return found


def fe_rules(root, found):
    findings = []
    for path, text, numbers in found:
        pure = PurePosixPath(path)
        is_ts = pure.suffix in TS_SUFFIXES
        if pure.suffix not in JS_SUFFIXES:
            continue
        is_react = (pure.suffix in REACT_SUFFIXES and not {'app', 'pages'} & set(pure.parts[:-1])
                    and declared(root, path, 'react'))
        add = lambda tag, number, detail: findings.append(finding(tag, 'WARN', path, number, detail))
        exports = [n for n, line in enumerate(text.split('\n'), 1) if EXPORT_COMPONENT.match(line)] if is_react else []
        image = is_react and 'next/og' not in text and declared(root, path, 'next')
        for number, line in new_lines(text, numbers):
            code = code_part(line)
            if LODASH.search(line) and code.strip():
                add('LODASH_IMPORT', number, "`lodash` 전체 import — `lodash-es` 또는 `lodash/{함수}`")
            if is_ts and TS_ANY.search(code):
                add('TS_ANY', number, '`any` — `unknown` + 타입 가드')
            if is_ts and TS_ENUM.match(code):
                add('TS_ENUM', number, '`enum` — `as const` 객체')
            if is_ts and PROPS_TYPE.match(code):
                add('PROPS_TYPE', number, 'Props 를 `type` 으로 정의 — `interface`')
            name = PROPS_NAME.search(code) if is_ts else None
            if name and name[2] != name[1] + 'Props':
                add('PROPS_NAME', number, '`' + name[2] + '` — `' + name[1] + 'Props`')
            if is_react and DEFAULT_EXPORT.match(code):
                add('DEFAULT_EXPORT', number, '`export default` — named export function (페이지·레이아웃만 허용)')
            if is_react and ARROW_COMPONENT.match(code):
                add('ARROW_COMPONENT', number, '화살표 함수 컴포넌트 — `export function`')
            if image and IMG_TAG.search(code):
                add('NEXT_IMAGE', number, '`<img>` — `next/image` 의 `Image`')
        if len(exports) > 1 and numbers & set(exports):
            add('MULTI_COMPONENT', min(numbers & set(exports)), 'export 컴포넌트 ' + str(len(exports)) + '개 — 파일당 1개')
        if is_ts:
            for number, member in bool_props(text, numbers):
                add('BOOL_PROP', number, 'boolean Prop `' + member + '` — `is`·`has`·`should` 접두사')
    return findings


def load_scope(source):
    raw = sys.stdin.buffer.read() if source == '-' else Path(source).read_bytes()
    data = json.loads(raw.decode('utf-8'))
    if not isinstance(data, dict) or data.get('schema_version') != 1:
        raise FactsError('scope JSON schema_version 1 required')
    if not isinstance(data.get('root'), str) or not isinstance(data.get('start_sha'), str):
        raise FactsError('scope root/start_sha required')
    for key in ('paths', 'read'):
        if not isinstance(data.get(key), list) or not all(isinstance(p, str) for p in data[key]):
            raise FactsError('scope ' + key + ' must be a string array')
    if not Path(data['root']).is_dir():
        raise FactsError('scope root does not exist: ' + data['root'])
    return data


def run(data, checks, pattern, prefixes=None):
    root, start = data['root'], data['start_sha']
    git(root, 'cat-file', '-e', start + '^{commit}')
    result = dict(schema_version=1, root=root, start_sha=start, checks=list(checks),
                  findings=[], unchecked_manifests=[], skipped_checks=[], lint_coverage=dict(react_hooks=None))
    if 'new-dependency' in checks:
        found, unchecked = new_dependencies(root, start, data['paths'])
        result['findings'] += found
        result['unchecked_manifests'] = unchecked
    if 'sql-in-literal' in checks:
        result['findings'] += sql_in_literals(root, data)
    if 'component-path' in checks:
        if pattern in PATTERNS:
            result['findings'] += component_paths(root, start, data, pattern)
        else:
            result['skipped_checks'].append(dict(check='component-path', reason='componentPattern 미설정 또는 미지원: ' + str(pattern)))
    if 'hooks-coverage' in checks:
        result['lint_coverage']['react_hooks'] = hooks_coverage(root, data)
    found = sources(root, data) if {'import-alias', 'hooks-disable', 'fe-rules'} & set(checks) else []
    if 'import-alias' in checks:
        result['findings'] += import_aliases(root, start, found)
    if 'commit-prefix' in checks:
        if prefixes:
            result['findings'] += commit_prefix(root, start, data.get('head') or 'HEAD', prefixes)
        else:
            result['skipped_checks'].append(dict(check='commit-prefix', reason='commitPrefixes 미설정'))
    if 'hooks-disable' in checks:
        result['findings'] += hooks_disable(found)
    if 'fe-rules' in checks:
        result['findings'] += fe_rules(root, found)
    # Why: staged 줄은 patch 와 index_patch 에 함께 있어 같은 finding 이 두 번 나온다.
    unique = {(f['tag'], f['path'], f['line'], f['detail']): f for f in result['findings']}
    result['findings'] = list(unique.values())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scope', required=True, help='workflow_scope.py JSON 경로, - 이면 stdin')
    parser.add_argument('--checks', required=True, help='쉼표 구분: ' + ','.join(CHECKS))
    parser.add_argument('--component-pattern', help='fe profile componentPattern: ' + '|'.join(PATTERNS))
    parser.add_argument('--commit-prefix', action='append', default=[], help='commit-prefix 허용 Prefix (반복)')
    args = parser.parse_args()
    try:
        checks = [c.strip() for c in args.checks.split(',') if c.strip()]
        unknown = [c for c in checks if c not in CHECKS]
        if not checks or unknown:
            raise FactsError('unknown or empty checks: ' + ', '.join(unknown))
        output = run(load_scope(args.scope), checks, args.component_pattern, args.commit_prefix)
        sys.stdout.buffer.write((json.dumps(output, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        return 0
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.stderr.buffer.write(('BLOCKED:CONVENTION_FACTS — ' + str(exc) + '\n').encode('utf-8'))
        return 2


if __name__ == '__main__':
    sys.exit(main())
