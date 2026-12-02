#!/usr/bin/env python3
"""create-verify-skill 의 구조 검사 — 만든 verify 스킬 폴더의 형식만 본다. 내용의 옳고 그름은 보지 않는다.

계약: check --dir {스킬 폴더}. 제목은 코드펜스 밖의 줄만 센다.
규칙: 1 frontmatter name·description / 2 SKILL H2 순서 / 3 검증 상태 줄 / 4 기능 파일 1개 이상, README 링크 ↔ 기능 파일 1:1
      5 기능 파일 H1 1개·H2 순서·하위 기능 id / 6 남은 {{FILL: 자리
      7 `실행 확인` 이면 `- 실행하지 않음` 줄(코드펜스 밖)이 없는 기능 파일 1개 이상.
종료: 0 = 통과 / 1 = 위반 (stdout JSON {"findings":[{path, rule, detail}]}) / 2 = 입력 오류.
의존: 표준 라이브러리만.
"""
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

SKILL_H2 = ('띄우기', '점검', '조작', '증거', '정리')
FEATURE_H2 = ('하위 기능', '진입점', '조작', '주의')
NAME = re.compile(r'verify-[a-z0-9][a-z0-9-]{0,40}')
STATUS = re.compile(r'^검증 상태: (실행 확인 \d{4}-\d{2}-\d{2} ([0-9a-fA-F]{7,}|no-git)(\s|$)|초안)', re.M)
ID_LINE = re.compile(r'^- `[a-z0-9][a-z0-9-]*`')
LINK = re.compile(r'\[[^\]\n]*\]\(([^)\s]+)')
SCHEME = re.compile(r'^[A-Za-z][A-Za-z0-9+.-]*:')


def outside_fences(text):
    lines, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(('```', '~~~')):
            fenced = not fenced
        elif not fenced:
            lines.append(line)
    return lines


def titles(lines, level):
    prefix = '#' * level + ' '
    return [line[len(prefix):].strip() for line in lines if line.startswith(prefix)]


def missing_order(found, required):
    absent = [name for name in required if name not in found]
    if absent:
        return '없는 H2: ' + ', '.join(absent)
    positions = [found.index(name) for name in required]
    return None if positions == sorted(positions) else 'H2 순서가 다르다: ' + ' → '.join(required)


def frontmatter(text):
    if not text.startswith('---\n') or '\n---' not in text[4:]:
        return {}
    fields = {}
    for line in text[4:text.index('\n---', 4)].splitlines():
        key, sep, value = line.partition(':')
        if sep and not line.startswith((' ', '\t')):
            fields[key.strip()] = value.strip().strip('"\'')
    return fields


def read(path):
    return path.read_text(encoding='utf-8', errors='replace')


def check(root):
    findings = []

    def add(path, rule, detail):
        findings.append(dict(path=path, rule=rule, detail=detail))

    skill = root / 'SKILL.md'
    text = read(skill) if skill.is_file() else ''
    meta = frontmatter(text)
    if meta.get('name') != root.name or not NAME.fullmatch(root.name):
        add('SKILL.md', 1, 'name 은 폴더 이름과 같고 verify-{app} 형식이어야 한다: ' + repr(meta.get('name')))
    if not meta.get('description'):
        add('SKILL.md', 1, 'description 이 없다')
    problem = missing_order(titles(outside_fences(text), 2), SKILL_H2)
    if problem:
        add('SKILL.md', 2, problem)
    status = STATUS.search('\n'.join(outside_fences(text)))
    if not status:
        add('SKILL.md', 3, '`검증 상태: 실행 확인 YYYY-MM-DD {commit|no-git}` 또는 `검증 상태: 초안` 줄이 없다')

    features = root / 'features'
    readme = features / 'README.md'
    files = {p.name for p in features.glob('*.md') if p.name != 'README.md'} if features.is_dir() else set()
    if not readme.is_file():
        add('features/README.md', 4, 'features/README.md 가 없다')
    if not files:
        add('features', 4, '기능 파일이 0개다')
    else:
        links = set()
        for target in LINK.findall('\n'.join(outside_fences(read(readme)))):
            if SCHEME.match(target) or target.startswith(('/', '#')):
                continue
            local = unquote(target.split('#')[0]).removeprefix('./')
            if local.endswith('.md') and '/' not in local and local != 'README.md':
                links.add(local)
        for name in sorted(files - links):
            add('features/README.md', 4, 'README 에 링크가 없는 기능 파일: ' + name)
        for name in sorted(links - files):
            add('features/README.md', 4, '파일이 없는 링크: ' + name)

    for name in sorted(files):
        lines = outside_fences(read(features / name))
        path = 'features/' + name
        if len(titles(lines, 1)) != 1:
            add(path, 5, 'H1 은 1개여야 한다: ' + str(len(titles(lines, 1))))
        problem = missing_order(titles(lines, 2), FEATURE_H2)
        if problem:
            add(path, 5, problem)
        body, inside = [], False
        for line in lines:
            if line.startswith('## '):
                inside = line[3:].strip() == '하위 기능'
            elif inside:
                body.append(line)
        if not any(ID_LINE.match(line) for line in body):
            add(path, 5, '`하위 기능` 절에 "- `id`" 줄이 없다')

    if status and status.group(1).startswith('실행 확인') and files and all(
            any(line.startswith('- 실행하지 않음') for line in outside_fences(read(features / name))) for name in files):
        add('features', 7, '`실행 확인` 인데 모든 기능 파일에 `- 실행하지 않음` 줄이 있다')

    for path in sorted(p for p in root.rglob('*') if p.is_file()):
        if '{{FILL:' in read(path):
            add(path.relative_to(root).as_posix(), 6, '채우지 않은 {{FILL: 자리가 남아 있다')
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('check').add_argument('--dir', required=True, help='verify-{app} 스킬 폴더')
    args = parser.parse_args()
    root = Path(args.dir)
    try:
        if not root.is_dir():
            raise OSError('폴더가 없다: ' + args.dir)
        findings = check(root.resolve())
    except OSError as exc:
        sys.stderr.write('입력 오류: ' + str(exc) + '\n')
        return 2
    sys.stdout.buffer.write((json.dumps(dict(findings=findings), ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    return 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main())
