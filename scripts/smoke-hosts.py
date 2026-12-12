#!/usr/bin/env python3
"""Check local plugin installs with isolated CLI settings. No model turn, credentials or remote repo needed."""
import argparse
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time


def check(ok, message):
    if not ok:
        raise ValueError(message)


def codex_discovery(executable, directory, env, installed):
    """Check what a fresh session actually sees, without creating a thread or trusting hooks."""
    messages = queue.Queue()
    with subprocess.Popen([executable, 'app-server'], cwd=directory, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding='utf-8') as server:
        def receive():
            try:
                for line in server.stdout:
                    messages.put(line)
            finally:
                messages.put(None)

        def send(method, params, request_id=None):
            message = dict(jsonrpc='2.0', method=method, params=params)
            if request_id is not None:
                message['id'] = request_id
            server.stdin.write(json.dumps(message) + '\n')
            server.stdin.flush()
            if request_id is None:
                return
            deadline = time.monotonic() + 30
            while True:
                try:
                    line = messages.get(timeout=max(0, deadline - time.monotonic()))
                except queue.Empty:
                    raise ValueError('Codex timed out on ' + method) from None
                check(line, 'Codex stopped during ' + method)
                response = json.loads(line)
                if response.get('id') == request_id:
                    check('result' in response, method + ' failed: ' + str(response.get('error')))
                    return response['result']

        reader = threading.Thread(target=receive, daemon=True)
        reader.start()
        try:
            send('initialize', dict(clientInfo=dict(name='harness_smoke', title='Harness', version='1.0'),
                                    capabilities=dict(experimentalApi=True)), 1)
            send('initialized', {})
            cwd = [str(directory)]
            skills = send('skills/list', dict(cwds=cwd, forceReload=True), 2)['data']
            hooks = send('hooks/list', dict(cwds=cwd), 3)['data']
        finally:
            server.stdin.close()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()
                raise
            reader.join(timeout=2)

    catalog = json.loads((installed / 'catalog.json').read_bytes())
    expected = {'harness:' + entry['name'] for entry in catalog['skills'].values()}
    found = {s['name'] for item in skills for s in item['skills']
             if s['enabled'] and Path(s['path']).resolve().is_relative_to(installed)}
    check(expected == found, 'unexpected skill discovery: ' + repr(expected ^ found))
    check(not any(item.get('errors') for item in skills), 'Codex skill loading errors')
    gates = [h for item in hooks for h in item['hooks'] if h.get('pluginId') == 'harness@harness-plugins']
    check(len(gates) == 1 and gates[0]['matcher'] == '^Bash$', 'expected one shell push gate')
    target = gates[0]['command'].split('"')
    check(len(target) == 3 and Path(target[1]).resolve() == installed / 'modules/common/hooks/push_gate.py'
          and Path(target[1]).is_file(), 'hook target did not resolve inside the installed plugin')
    print('Codex discovery:', len(found), 'skills, push gate:', gates[0]['trustStatus'])


def codex_roles(run, executable, directory, config, installed):
    fixture = directory / 'project'
    fixture.mkdir()
    run('git', 'init', '-q', '-b', 'main', cwd=fixture)
    # Why: project agents require a trusted project. Both paths belong to this disposable test only.
    with (config / 'config.toml').open('a', encoding='utf-8') as settings:
        settings.write('\n[projects.' + json.dumps(str(fixture), ensure_ascii=False) + ']\ntrust_level = "trusted"\n')
    installer = [sys.executable, '-X', 'utf8', '-I', '-B', installed / 'tools/install_agents.py',
                 '--project', str(fixture)]
    preview = json.loads(run(*installer))
    check(not (fixture / '.codex/agents').exists(), 'role preview changed the project')
    applied = json.loads(run(*installer, '--apply'))
    roles = json.loads((installed / 'catalog.json').read_bytes())['roles']
    check(applied['files'] == preview['files'] == sorted(name + '.toml' for name in roles), 'role list mismatch')
    rendered = run(executable, 'debug', 'prompt-input', 'workflow fixture', cwd=fixture)
    missing = sorted(name for name in roles if name not in rendered)
    check(not missing and 'harness:start-workflow' in rendered, 'missing workflow skill or roles: ' + repr(missing))
    print('Codex project roles:', len(roles))


def probe(directory, host, build):
    executable = shutil.which(host + '.cmd') if os.name == 'nt' else None
    executable = executable or shutil.which(host)
    check(executable, host + ' CLI not found')
    config = directory / host
    config.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(
        ('CODEX_', 'CLAUDE_', 'ANTHROPIC_', 'OPENAI_', 'GIT_', 'WORK_LOG_', 'HARNESS_', 'XDG_'))}
    env.update(HOME=str(directory), USERPROFILE=str(directory), GIT_ALLOW_PROTOCOL='file', GIT_TERMINAL_PROMPT='0',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1', HARNESS_PLUGIN_HOME=str(directory / 'harness'),
               XDG_CONFIG_HOME=str(directory / 'config'), XDG_CACHE_HOME=str(directory / 'cache'),
               CODEX_HOME=str(config), CLAUDE_CONFIG_DIR=str(config), CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')

    def run(*args, cwd=directory):
        result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, encoding='utf-8',
                                errors='replace', timeout=90)
        if result.returncode:
            raise ValueError(' '.join(map(str, args[1:])) + ' failed: ' + result.stderr[-700:] + result.stdout[-400:])
        return result.stdout

    def plugin(*args):
        return run(executable, 'plugin', *args, '--json')

    print(run(executable, '--version').strip())
    source = build / host
    guide = (source / 'INSTALL.md').read_text(encoding='utf-8')
    check(host + ' plugin marketplace add ./\n' in guide, 'missing marketplace command in INSTALL.md')
    run(executable, 'plugin', 'marketplace', 'add', './', '--json', cwd=source)
    suffix = '@harness-plugins'
    if host == 'claude':
        market = json.loads((build / 'claude/.claude-plugin/marketplace.json').read_bytes())
        expected = {item['name'] + suffix for item in market['plugins']}
        for item in sorted(expected):
            plugin('install', item)
        installed = {item['id'] for item in json.loads(plugin('list')) if item.get('enabled')}
        check(expected <= installed, 'not enabled: ' + repr(expected - installed))
        check(len(list(config.glob('plugins/cache/harness-plugins/*/*/skills/start-workflow/assets/workflow_run.py'))) == 3,
              'missing installed workflow helpers')
        print('Claude enabled:', ', '.join(sorted(expected)))
    else:
        expected = {'harness' + suffix, 'work-log' + suffix}
        for item in sorted(expected):
            info = json.loads(plugin('add', item))
            path = Path(info['installedPath']).resolve()
            check(path.is_relative_to(config), 'unexpected cache location')
            if item == 'harness' + suffix:
                harness = path
                script = harness / 'tools/workflow.py'
                for flag in ('--be', '--fe', '--mm', '--hd', '--fs', '--analyze', '--verify'):
                    data = json.loads(run(sys.executable, '-X', 'utf8', '-I', '-B', script, 'plan', '--cwd',
                                          directory, '--', flag))
                    check(data['host'] == 'codex' and data['route']['status'] == 'READY', flag)
        listed = json.loads(plugin('list', '--marketplace', 'harness-plugins'))['installed']
        enabled = {item['pluginId'] for item in listed if item['enabled']}
        check(expected <= enabled, 'not enabled: ' + repr(expected - enabled))
        print('Codex enabled:', ', '.join(sorted(expected)), '(7 routes)')
        codex_discovery(executable, directory, env, harness)
        codex_roles(run, executable, directory, config, harness)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', choices=('claude', 'codex', 'both'), default='both')
    parser.add_argument('--dist', type=Path, default=Path(__file__).resolve().parents[1] / 'dist')
    args = parser.parse_args()
    try:
        for host in (('claude', 'codex') if args.host == 'both' else (args.host,)):
            with tempfile.TemporaryDirectory(prefix='hcli-') as tmp:
                probe(Path(tmp).resolve(), host, args.dist.resolve(strict=True))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print('smoke check failed:', exc, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
