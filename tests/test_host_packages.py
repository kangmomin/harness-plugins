import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

try:
    import tomllib
except ImportError:
    tomllib = None


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'scripts/build-plugins.py'


def python(*args, cwd=ROOT, env=None, code=0):
    result = subprocess.run([sys.executable, '-X', 'utf8', '-B', *args], cwd=cwd, env=env,
                            capture_output=True, text=True, encoding='utf-8', timeout=75)
    if result.returncode != code:
        raise AssertionError(f'{args!r}: exit {result.returncode}: {result.stderr}\n{result.stdout[:500]}')
    return result.stdout if code == 0 else result.stderr


class HostPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix='pkg-')
        cls.addClassCleanup(tmp.cleanup)
        cls.output = Path(tmp.name).resolve() / 'built'
        python(BUILDER, '--out', cls.output)
        cls.codex = cls.output / 'codex/plugins/harness'
        cls.claude = cls.output / 'claude'
        cls.assets = cls.claude / 'common/skills/start-workflow/assets'
        cls.cli = cls.codex / 'tools/workflow.py'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='host handoff # ')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.cwd = self.root / 'work'
        self.cwd.mkdir()
        (self.root / 'vault').mkdir()
        self.env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root),
                        HARNESS_PLUGIN_HOME=str(self.root / 'home'), WORK_LOG_ROOT=str(self.root / 'vault'),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        (self.cwd / 'package.json').write_text('{"scripts":{"test":"node test.js"}}')
        (self.cwd / 'test.js').write_text('console.log("ok")\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'baseline')
        self.context = self.root / '작업.md'
        self.context.write_text('## Spec\n승인한 범위\n## Plan\n테스트 보강\n## Scope\nsrc/\n', encoding='utf-8')

    def git(self, *args):
        subprocess.run(['git', *args], cwd=self.cwd, env=self.env, capture_output=True, check=True, timeout=15)

    def command(self, script, *args, code=0):
        output = python('-I', script, *args, cwd=self.cwd, env=self.env, code=code)
        return json.loads(output) if not code else output

    def workflow(self, action, *args, code=0):
        return self.command(self.cli, action, '--cwd', self.cwd, *args, code=code)

    def start(self, *flags, tier='standard'):
        return self.workflow('start', '--context', self.context, '--effective-tier', tier, '--', *flags)

    def test_packages_are_local_complete_and_reproducible(self):
        for label, market in [('claude', '.claude-plugin'), ('codex', '.agents/plugins')]:
            base = self.output / label
            data = json.loads((base / market / 'marketplace.json').read_bytes())
            with zipfile.ZipFile(self.output / (label + '.zip')) as archive:
                guide = archive.read('INSTALL.md').decode()
                self.assertIn(label + ' plugin marketplace add ./\n', guide)
                self.assertNotIn('./dist/', guide)
                self.assertIn(':start-workflow --be', guide)
                self.assertEqual(set(archive.namelist()), {p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()})
                for item in archive.namelist():
                    self.assertTrue((base / item).resolve().is_relative_to(base))
                    self.assertNotIn('node_modules/', item)
                    self.assertNotIn('__pycache__', item)
                    self.assertEqual(archive.read(item), (base / item).read_bytes())
            for plugin in data['plugins']:
                source = plugin['source']
                folder = base / (source if label == 'claude' else source['path'])
                manifest = json.loads((folder / ('.' + label + '-plugin/plugin.json')).read_bytes())
                self.assertEqual(plugin['name'], manifest['name'])
        other = self.root / 'other'
        python(BUILDER, '--out', other)
        for label in ('claude.zip', 'codex.zip'):
            self.assertEqual((self.output / label).read_bytes(), (other / label).read_bytes())
        extra = other / 'codex/plugins/harness/.env'
        extra.write_text('local configuration')
        self.assertIn('unexpected file', python(BUILDER, '--out', other, code=1))
        self.assertEqual('local configuration', extra.read_text())
        extra.unlink()
        edited = other / 'codex/plugins/harness/catalog.json'
        edited.write_text('local change')
        self.assertIn('edited output', python(BUILDER, '--out', other, code=1))
        self.assertEqual('local change', edited.read_text())

    def test_catalog_routes_every_skill_and_agent_and_shares_hook(self):
        catalog = json.loads((self.codex / 'catalog.json').read_bytes())
        owners = catalog['modules']
        source_skills = {key + ':' + path.parent.name for key, product in owners.items()
                         for path in (ROOT / product / 'skills').glob('*/SKILL.md')}
        self.assertEqual(source_skills, set(catalog['skills']))
        native = list((self.codex / 'skills').glob('*/SKILL.md'))
        self.assertEqual(len(source_skills) - len(owners) + 1, len(native))
        for key, entry in catalog['skills'].items():
            source = self.codex / entry['procedure']
            self.assertTrue(source.is_file())
            role, skill = key.split(':')
            suffix = ' --' + role if skill == 'start-workflow' and role != 'common' else ''
            self.assertEqual('$harness:' + entry['name'] + suffix, entry['invocation'])
            text = (self.codex / 'skills' / entry['name'] / 'SKILL.md').read_text(encoding='utf-8')
            self.assertIn('name: ' + entry['name'] + '\n', text)
            self.assertNotIn('allowed-tools:', text)
            self.assertNotIn('CLAUDE_PLUGIN_ROOT', source.read_text(encoding='utf-8'))
        self.assertEqual(len(catalog['roles']), sum(len(list((ROOT / p).glob('agents/*.md'))) for p in owners.values()))
        for name, role in catalog['roles'].items():
            text = (self.codex / 'agents' / (name + '.toml')).read_text(encoding='utf-8')
            if tomllib:
                spec = tomllib.loads(text)
                self.assertEqual(name, spec['name'])
                self.assertNotIn('sandbox_mode', spec)
                self.assertNotIn('model', spec)
                if role['read_only']:
                    self.assertFalse(spec['features']['shell_tool'])
                    self.assertFalse(spec['features']['apps'])
            self.assertNotIn('noreply@anthropic.com', text)
            instructions = (self.codex / role['instructions']).read_text(encoding='utf-8')
            if name.endswith(('-workflow-pr', '-workflow-doc-sync')):
                self.assertTrue(role['read_only'])
                self.assertIn('부모가 담당한다', instructions)
            if name.endswith('-workflow-implementer'):
                self.assertFalse(role['read_only'])
                self.assertIn('Git index·커밋·공유 상태·노트·원격은 변경하지 않는다', instructions)
                self.assertNotIn('커밋한다.', instructions)
                self.assertNotIn('git -C', instructions)
                self.assertIn('## TDD 모드', instructions)
        hook = json.loads((self.codex / 'hooks/hooks.json').read_bytes())['hooks']['PreToolUse'][0]
        self.assertEqual('^Bash$', hook['matcher'])
        self.assertIn('commandWindows', hook['hooks'][0])
        self.assertEqual((self.claude / 'common/hooks/push_gate.py').read_bytes(),
                         (self.codex / 'modules/common/hooks/push_gate.py').read_bytes())
        self.assertFalse(list(self.codex.rglob('*.tsx')))

    def test_role_install_is_opt_in_and_never_replaces_user_files(self):
        script = self.codex / 'tools/install_agents.py'
        folder = self.cwd / '.codex/agents'
        preview = self.command(script, '--project', self.cwd)
        self.assertFalse(folder.exists())
        self.assertIn('harness-be-scope-reviewer.toml', preview['files'])
        applied = self.command(script, '--project', self.cwd, '--apply')
        self.assertEqual(preview['files'], applied['files'])
        self.assertFalse(self.command(script, '--project', self.cwd, '--apply')['files'])
        custom = folder / preview['files'][0]
        custom.write_text('my instructions')
        self.assertIn('existing role differs', self.command(script, '--project', self.cwd, '--apply', code=2))
        self.assertEqual('my instructions', custom.read_text())

    def test_plan_never_dispatches_or_writes_and_requires_correct_domain(self):
        before = set(self.root.rglob('*'))
        for arguments in [('--fe', '-a'), ('--fs', '--verify'), ('--be', '--hd'), ('--codex', 'max')]:
            with self.subTest(arguments=arguments):
                self.workflow('start', '--context', self.context, '--', *arguments, code=2)
        self.assertEqual('be', self.workflow('plan', '--domain', 'be')['route']['route_target'])
        self.assertEqual('none', self.workflow('plan', '--', '-a')['route']['publish_policy'])
        self.assertEqual('local', self.workflow('plan', '--', '--fs', '--hard')['route']['publish_policy'])
        self.assertEqual(before, set(self.root.rglob('*')))
        self.context.write_text('## Flags\n- PUBLISH_POLICY: pr\n')
        self.assertIn('reserved', self.workflow('start', '--context', self.context, '--', '--be', code=2))

    def test_overlay_is_activated_by_project_or_explicit_selection(self):
        self.assertEqual([], self.workflow('plan', '--', '--fs')['route']['fullstack_overlays'])
        folder = self.cwd / '.claude/be-harness'
        folder.mkdir(parents=True)
        source = folder / 'common.md'
        source.write_text('<!-- overlay-source: minmos-harness@1.0 -->')
        auto = self.workflow('plan', '--domain', 'be')['route']
        self.assertEqual('mm', auto['route_target'])
        self.assertEqual(self.codex / 'modules/be-harness/skills/start-workflow/SKILL.md', Path(auto['dispatch']))
        self.assertEqual(str(source), auto['overlay_sources']['files']['overlay/common.md'])
        self.assertIsNone(self.workflow('plan', '--', '--be')['route']['overlay'])
        hd = self.workflow('plan', '--', '--hd')['route']
        self.assertEqual('hd', hd['overlay'])
        self.assertEqual(self.codex / 'modules/fe-harness/skills/start-workflow/SKILL.md', Path(hd['dispatch']))
        fs = self.start('--fs')
        state = Path(fs['run']['STATE_FILE'])
        source.unlink()
        resumed = self.workflow('resume', '--state', state)
        self.assertEqual(['minmos-harness'], resumed['route']['fullstack_overlays'])
        self.assertEqual(fs['route']['overlay_roots'], resumed['route']['overlay_roots'])
        old = state.read_text(encoding='utf-8')
        state.write_text(old.replace('FS_OVERLAYS: minmos-harness', 'FS_OVERLAYS: none'), encoding='utf-8')
        self.assertIn('run entry differs', self.workflow('resume', '--state', state, code=2))

    def test_all_modes_handoff_from_native_to_claude_and_back(self):
        for arg in ('--be', '--fe', '--mm', '--hd', '--fs', '--analyze', '--verify'):
            with self.subTest(arg=arg):
                plan = self.start(arg)
                paths = plan['run']
                state = Path(paths['STATE_FILE'])
                before = state.read_bytes()
                claude = self.command(self.assets / 'workflow_run.py', 'handoff', '--host', 'claude',
                                      '--cwd', self.cwd, '--state', state)
                self.assertEqual('codex', claude['origin_host'])
                self.assertEqual(paths['RUN_ID'], claude['RUN_ID'])
                self.assertEqual(plan['route']['route_target'], claude['route_input']['resume_route_target'])
                resumed = self.workflow('resume', '--state', state)
                self.assertEqual(paths['RUN_ID'], resumed['run']['RUN_ID'])
                self.assertEqual(plan['remaining'], resumed['remaining'])
                self.assertEqual(before, state.read_bytes())
                if arg == '--verify':
                    self.assertEqual('npm test', resumed['run']['VERIFY_COMMANDS']['commands']['testCommand'])
                if arg in ('--analyze', '--verify'):
                    self.assertIn('cannot publish', self.workflow('gate', '--state', state, code=2))

    def test_claude_origin_hard_handoff_keeps_local_ceiling_and_test_plan(self):
        paths = self.command(self.assets / 'workflow_run.py', 'create', '--cwd', self.cwd, '--mode', 'be')
        state = Path(paths['STATE_FILE'])
        saved = {'domain': 'be', 'tier': 'light', 'required_tests': ['unit', 'integration']}
        text = '## Run\n' + ''.join(f'- {k}: {paths[k]}\n' for k in ('CWD', 'MODE', 'RUN_DIR', 'RUN_ID'))
        text += ('\n## Flags\n- HOST: claude\n- MODE: be\n- RUN_ID: ' + paths['RUN_ID'] +
                 '\n- HARD_MODE: true\n- ROUTE_TARGET: be\n- PUBLISH_POLICY: local\n- TIER: light\n'
                 '- STEPS: ocr=on,e2e=off,simplify=on,reflect=off\n- CODEX: max\n'
                 '## Test Plan\n```json\n' + json.dumps(saved) + '\n```\n## Remaining Phases\n- Phase 8: review\n')
        state.write_text(text)
        got = self.workflow('resume', '--state', state)
        self.assertEqual(('claude', 'codex'), (got['run']['origin_host'], got['host']))
        self.assertEqual('local', got['route']['publish_policy'])
        self.assertIn('integration', got['tests']['be']['required'])
        self.assertEqual(text, state.read_text())
        self.assertIn('RUN_MISMATCH', self.workflow('resume', '--state', state, '--', '--mm', code=2))

    def test_build_tracking_preserves_approval_and_skips_only_the_declined_red_phase(self):
        with self.context.open('a', encoding='utf-8') as stream:
            stream.write('\n## Verification Tier\n승인된 위험 분석\n')
        for domain, phase in (('be', '6'), ('fe', '5'), ('fs', '6')):
            with self.subTest(domain=domain):
                plan = self.start('--' + domain, '--no-tdd', '--reflect')
                path = Path(plan['run']['STATE_FILE'])
                state = path.read_text(encoding='utf-8')
                for name in ('Current Phase', 'Phase Assignments', 'Phase Results', 'Verification Tier'):
                    self.assertEqual(1, state.count('## ' + name + '\n'))
                self.assertIn('승인된 위험 분석', state)
                self.assertIn('| ' + phase + '.1 | SKIPPED:USER_OPT_OUT', state)
                resumed = self.command(self.assets / 'workflow_run.py', 'handoff', '--host', 'claude',
                                       '--cwd', self.cwd, '--state', path)
                self.assertTrue(resumed['remaining'].startswith('- Phase ' + phase + '.2:'))
                self.assertNotIn('(Red)', resumed['remaining'])
                self.assertRegex(resumed['remaining'], '회고|성찰')
                self.assertIn('unit', resumed['tests']['fe' if domain == 'fs' else domain]['required'])

    def test_run_rejects_changed_policy_or_identity_and_does_not_reread_verify_commands(self):
        build = self.start('--fs', '--hard', tier='quick')
        self.assertEqual('standard', build['tier'])
        run = build['run']
        state = Path(run['STATE_FILE'])
        before = state.read_text(encoding='utf-8')
        for old, new in [('PUBLISH_POLICY: local', 'PUBLISH_POLICY: pr'), ('HARD_MODE: true', 'HARD_MODE: false'),
                         ('e2e=on', 'e2e=off'), ('TIER: standard', 'TIER: quick')]:
            with self.subTest(flag=old):
                self.assertIn(old, before)
                state.write_text(before.replace(old, new), encoding='utf-8')
                self.workflow('resume', '--state', state, code=2)
        state.write_text(before, encoding='utf-8')
        other = self.start('--verify')['run']
        (self.cwd / 'package.json').write_text('{"scripts":{"test":"wrong command"}}')
        snapshot = self.workflow('resume', '--state', other['STATE_FILE'])['run']['VERIFY_COMMANDS']
        self.assertEqual('npm test', snapshot['commands']['testCommand'])
        Path(run['RESULTS_FILE']).write_bytes(Path(other['RESULTS_FILE']).read_bytes())
        self.assertIn('run_id mismatch', self.workflow('resume', '--state', state, code=2))

    def record_scope_and_unit(self, plan):
        run = plan['run']
        folder = Path(run['RUN_DIR']) / 'review-1'
        artifact = folder / 'scope.json'
        data = json.loads(Path(run['RESULTS_FILE']).read_bytes())
        tree = data['tested_tree']
        python('-I', self.assets / 'workflow_scope.py', '--cwd', self.cwd, '--start-sha', tree['head'],
               '--owned-files', run['OWNED_FILES'], '--patch-dir', folder, '--out', artifact,
               cwd=self.cwd, env=self.env)
        scope = json.loads(artifact.read_bytes())
        evidence = {key: scope[key] for key in ('root', 'start_sha', 'content_sha256')}
        evidence.update(artifact=str(artifact), artifact_sha256=hashlib.sha256(artifact.read_bytes()).hexdigest())
        common = dict(domain='fe', phase='7', iteration=1, terminal_state='DONE', tested_tree=tree, verdict='PASS')
        review = dict(common, kind='scope', review_id='review-1', review_stage='initial', ql_iteration=1,
                      evidence_complete=True, missing_evidence=[], scope=evidence)
        unit = dict(common, kind='unit', regression_count=0)
        self.command(self.assets / 'workflow_results.py', 'record', run['RESULTS_FILE'], '--run-id', run['RUN_ID'],
                     '--event', json.dumps(review), '--event', json.dumps(unit))

    def test_gate_uses_actual_scope_and_blocks_a_later_change(self):
        plan = self.start('--fe', tier='quick')
        state = plan['run']['STATE_FILE']
        self.assertEqual(['scope', 'unit'], plan['tests']['fe']['required'])
        self.assertIn('missing required', self.workflow('gate', '--state', state, code=2))
        self.record_scope_and_unit(plan)
        verdict = self.workflow('gate', '--state', state)
        self.assertEqual('PASS', verdict['test_gate'])
        self.assertEqual(verdict, self.command(self.assets / 'workflow_run.py', 'gate', '--cwd', self.cwd,
                                               '--host', 'claude', '--state', state))
        (self.cwd / 'test.js').write_text('throw new Error("changed")\n')
        self.assertIn('stale', self.workflow('gate', '--state', state, code=2))

    def test_installed_hook_uses_same_decision_as_claude(self):
        self.git('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.git('symbolic-ref', 'refs/remotes/origin/HEAD', 'refs/remotes/origin/main')
        self.git('commit', '--allow-empty', '-qm', '[Assumption] open')
        payload = json.dumps(dict(tool_name='Bash', cwd=str(self.cwd), tool_input=dict(command='git push origin main')))
        outcomes = []
        for root in (self.claude, self.codex / 'modules'):
            raw = subprocess.check_output([sys.executable, '-I', '-B', str(root / 'common/hooks/push_gate.py')],
                                          input=payload.encode(), cwd=self.cwd, env=self.env, timeout=20)
            outcomes.append(json.loads(raw)['hookSpecificOutput'])
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual('deny', outcomes[0]['permissionDecision'])


if __name__ == '__main__':
    unittest.main()
