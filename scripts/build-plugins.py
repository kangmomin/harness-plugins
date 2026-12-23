#!/usr/bin/env python3
"""Build standalone Claude Code and Codex marketplaces from this checkout."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import zipfile

from codex_package import codex_marketplace

ROOT = Path(__file__).resolve().parents[1]
BUNDLES = json.loads((ROOT / 'core/bundles.json').read_text(encoding='utf-8'))
MARKER = '.harness-build.json'


def shared_files():
    modules = BUNDLES['modules']
    for group in BUNDLES['shared']:
        for name in group['files']:
            source = modules[group['source']] + '/skills/' + name
            for role in group['copies']:
                yield source, modules[role] + '/skills/' + name


def tracked_files():
    # Why: a developer's node_modules, local credentials or untracked profiles must never enter a package.
    raw = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT)
    return {path for path in raw.decode('utf-8').split('\0') if path}


def read_source(path):
    src = ROOT / path
    if src.is_symlink() or not src.resolve().is_relative_to(ROOT):
        raise ValueError('unsafe source: ' + path)
    data = src.read_bytes()
    return data if b'\0' in data else data.replace(b'\r\n', b'\n')


def check_shared(tracked, sync=False):
    errors = []
    for source, copy in shared_files():
        if source not in tracked or copy not in tracked:
            raise ValueError('untracked core pair: ' + source + ' -> ' + copy)
        if read_source(source) == read_source(copy):
            continue
        if sync:
            (ROOT / copy).write_bytes((ROOT / source).read_bytes())
            print('synced', source, '->', copy)
        else:
            errors.append(source + ' -> ' + copy)
    if errors:
        raise ValueError('core drift (review before --sync):\n' + '\n'.join(errors))


def claude_marketplace(tracked):
    market = '.claude-plugin/marketplace.json'
    files = {market: read_source(market)}
    for spec in json.loads(files[market])['plugins']:
        plugin = spec['name']
        if spec['source'] != './' + plugin:
            raise ValueError('expected local Claude source: ' + plugin)
        for name in tracked:
            if not name.startswith(plugin + '/'):
                continue
            parts = PurePosixPath(name).parts
            if parts[1] in ('community-feedback', 'evals', 'tests', '.codex-plugin') or name.endswith('.test.tsx'):
                continue
            files[name] = read_source(name)
        manifest = json.loads(files[plugin + '/.claude-plugin/plugin.json'])
        if manifest['name'] != plugin:
            raise ValueError('unexpected plugin name: ' + plugin)
    return files


def archive(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as output:
        for path, data in sorted(files.items()):
            entry = zipfile.ZipInfo(path)
            entry.create_system = 3
            entry.external_attr = (0o100755 if path.endswith('.sh') else 0o100644) << 16
            output.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
    return stream.getvalue()


def install_guide(host):
    title = {'codex': 'Codex', 'claude': 'Claude Code'}[host]
    guide = read_source('docs/dual-host.md').decode()
    section = re.search(r'^### ' + title + r'\n(.*?)(?=^##+ )', guide, re.M | re.S)
    if not section or './dist/' + host not in section[1]:
        raise ValueError('missing installation instructions for ' + title)
    body = section[1].strip().replace('./dist/' + host, './')
    body = body.replace('../work-log/', 'plugins/work-log/')
    return (f'# {title} 하네스 설치\n\n'
            '숨김 폴더를 포함해 압축을 풀고 이 파일이 있는 폴더에서 실행한다. '
            'Git과 Python 3.10 이상이 필요하다. 설치 후에도 이 폴더를 유지한다.\n\n'
            + body + '\n').encode()


def write_output(directory, files):
    if directory.is_symlink() or directory.resolve() in (ROOT, *ROOT.parents):
        raise ValueError('choose a dedicated build directory')
    directory = directory.resolve()
    marker = directory / MARKER
    old = {}
    if directory.exists() and any(directory.iterdir()):
        if marker.is_symlink() or not marker.is_file():
            raise ValueError('nonempty output not owned by this builder: ' + str(directory))
        old = json.loads(marker.read_text(encoding='utf-8'))
        if not isinstance(old, dict):
            raise ValueError('invalid build index')
        for host in ('claude', 'codex'):
            root = directory / host
            if root.is_symlink() or root.resolve() != root:
                raise ValueError('redirected build directory: ' + str(root))
            for item in root.rglob('*'):
                if item.is_symlink() or item.resolve() != item or (
                        not item.is_dir() and item.relative_to(directory).as_posix() not in old):
                    raise ValueError('unexpected file in marketplace: ' + str(item))
    paths = {}
    for name in set(old) | set(files):
        path = directory / name
        if (not name.startswith(('codex/', 'claude/')) and name not in ('codex.zip', 'claude.zip')
                or path.is_symlink() or not path.resolve().is_relative_to(directory)
                or path != path.resolve() or path == marker):
            raise ValueError('unsafe build path: ' + name)
        if path.exists() and (name not in old or hashlib.sha256(path.read_bytes()).hexdigest() != old[name]):
            raise ValueError('refusing to replace edited output: ' + str(path))
        paths[name] = path
    for name in old.keys() - files.keys():
        paths[name].unlink(missing_ok=True)
    index = {}
    for name, data in sorted(files.items()):
        path = paths[name]
        path.parent.mkdir(parents=True, exist_ok=True)
        index[name] = hashlib.sha256(data).hexdigest()
        if not path.exists() or index[name] != old.get(name):
            path.write_bytes(data)
            if name.endswith('.sh'):
                path.chmod(0o755)
    marker.write_text(json.dumps(index, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'dist')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--check', action='store_true', help='Verify sources and assemble in memory only')
    action.add_argument('--sync', action='store_true', help='Refresh the checked-in copies listed in core/bundles.json')
    args = parser.parse_args()
    try:
        tracked = tracked_files()
        check_shared(tracked, args.sync)
        claude = claude_marketplace(tracked)
        codex = codex_marketplace(claude, BUNDLES['modules'], read_source)
        files = {}
        for label, contents in (('claude', claude), ('codex', codex)):
            contents['INSTALL.md'] = install_guide(label)
            print(label, len(contents), 'files')
            files.update({label + '/' + path: data for path, data in contents.items()})
            files[label + '.zip'] = archive(contents)
        if not args.check and not args.sync:
            write_output(args.out, files)
            print('built', args.out.resolve())
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print('build error:', exc, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
