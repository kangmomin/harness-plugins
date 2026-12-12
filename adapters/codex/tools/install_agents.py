#!/usr/bin/env python3
"""Install the optional role presets into one explicitly selected project's .codex/agents."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def install(project, apply):
    project = project.resolve(strict=True)
    if not project.is_dir() or project == Path.home().resolve():
        raise ValueError('choose a project directory, not a home directory')
    destination = project / '.codex/agents'
    if destination.resolve() != destination or destination.is_symlink() or destination.parent.is_symlink():
        raise ValueError('refusing redirected agent directory')
    roles = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))['roles']
    pending = {}
    for name in sorted(roles):
        if Path(name).name != name or not name.startswith('harness-'):
            raise ValueError('invalid role name')
        source = ROOT / 'agents' / (name + '.toml')
        target = destination / source.name
        data = source.read_bytes()
        if target.is_symlink() or target.exists() and target.read_bytes() != data:
            raise ValueError('existing role differs, review it before installation: ' + str(target))
        if not target.exists():
            pending[target] = data
    if apply and pending:
        destination.mkdir(parents=True, exist_ok=True)
        for target, data in pending.items():
            with target.open('xb') as stream:
                stream.write(data)
    return dict(destination=str(destination), applied=apply, files=[path.name for path in pending])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--apply', action='store_true', help='Create missing role files. Default is preview only.')
    args = parser.parse_args()
    try:
        print(json.dumps(install(args.project, args.apply), indent=2))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print('install error:', exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
