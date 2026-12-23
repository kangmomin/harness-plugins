import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / 'common/hooks/push_gate.py'
CHECKS = ROOT / 'common/skills/commit/assets/git_checks.py'
spec = importlib.util.spec_from_file_location('push_gate', HOOK)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class PushGateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='push gate # ')
        self.addCleanup(temp.cleanup)
        self.remote, self.root = Path(temp.name) / 'remote.git', Path(temp.name) / 'work'
        subprocess.check_call(['git', 'init', '-q', '--bare', '-b', 'trunk', str(self.remote)])
        subprocess.check_call(['git', 'clone', '-q', str(self.remote), str(self.root)], stderr=subprocess.DEVNULL)
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('commit', '-q', '--allow-empty', '-m', 'baseline')
        self.git('push', '-q', 'origin', 'trunk')
        self.git('remote', 'set-head', 'origin', 'trunk')
        self.git('checkout', '-q', '-b', 'feat/x')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], stderr=subprocess.DEVNULL, text=True)

    def run_hook(self, command):
        event = json.dumps({'tool_name': 'Bash', 'tool_input': {'command': command}, 'cwd': str(self.root)})
        out = subprocess.run([sys.executable, '-I', '-B', str(HOOK)], input=event, capture_output=True, text=True, check=True).stdout
        return json.loads(out)['hookSpecificOutput'] if out.strip() else None

    def tag(self):
        (self.root / 'a.txt').write_text('# [Assumption] guessed\n')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'add a')

    def test_push_patterns(self):
        for command in ('git push', 'git push -u origin feat/x', 'cd x && git push', 'git -C . push', 'git --no-pager push'):
            self.assertTrue(gate.PUSH.search(command), command)
        for command in ('git status', 'echo push', 'git pushx', 'gh pr create'):
            self.assertFalse(gate.PUSH.search(command), command)

    def test_clean_branch_and_other_commands_pass(self):
        self.git('commit', '-q', '--allow-empty', '-m', 'plain')
        self.assertIsNone(self.run_hook('git push -u origin feat/x'))
        self.tag()
        self.assertIsNone(self.run_hook('git status'))
        self.assertIsNone(self.run_hook('git commit -m "document git push examples"'))
        self.assertEqual('deny', self.run_hook('git status && git push')['permissionDecision'])

    def test_code_and_message_tags_deny_push(self):
        self.tag()
        result = self.run_hook('git push -u origin feat/x')
        self.assertEqual('deny', result['permissionDecision'])
        self.assertIn('a.txt:1', result['permissionDecisionReason'])
        self.git('reset', '-q', '--hard', 'HEAD~1')
        self.git('commit', '-q', '--allow-empty', '-m', 'subject', '-m', '[Assumption] body')
        self.assertIn('subject', self.run_hook('git push')['permissionDecisionReason'])

    def test_scan_each_pushed_source_instead_of_checked_out_branch(self):
        self.tag()
        self.git('branch', 'trunk#42')
        self.git('checkout', '-q', 'trunk')
        for args in ('origin feat/x', 'origin trunk#42', '-u origin +feat/x:refs/heads/review',
                     'origin trunk refs/heads/feat/x', '--push-option ci.skip origin feat/x',
                     'origin --all', 'origin "feat/*:feat/*"'):
            with self.subTest(args=args):
                self.assertEqual('deny', self.run_hook('git push ' + args)['permissionDecision'])
        self.git('checkout', '-q', 'feat/x')
        self.assertIsNone(self.run_hook('git push origin trunk'))
        self.assertIsNone(self.run_hook('git push origin --delete feat/x'))

    def test_marker_cannot_hide_a_different_base_or_message_range(self):
        self.tag()
        self.git('branch', 'release')
        self.git('commit', '-q', '--allow-empty', '-m', 'followup')
        def review(base, message_base):
            subprocess.check_call([sys.executable, '-I', '-B', str(CHECKS), 'assumptions', '--cwd', str(self.root),
                                   '--base-ref', base, '--message-base', message_base], stdout=subprocess.DEVNULL)
        review('release', 'origin/trunk')
        self.assertEqual('deny', self.run_hook('git push origin feat/x')['permissionDecision'])
        self.git('rm', '-q', 'a.txt')
        self.git('commit', '-q', '-m', 'remove file', '-m', '[Assumption] pending')
        review('origin/trunk', 'HEAD')
        self.assertEqual('deny', self.run_hook('git push origin feat/x')['permissionDecision'])

    def test_old_or_malformed_marker_never_grants_permission(self):
        self.tag()
        marker = self.root / '.git/harness-assumption-pass'
        for content in (self.git('rev-parse', 'HEAD'), '{', '[]'):
            marker.write_text(content)
            self.assertEqual('deny', self.run_hook('git push')['permissionDecision'])

    def test_explicit_destination_drives_message_range(self):
        self.git('commit', '-q', '--allow-empty', '-m', '[Assumption] already published')
        self.git('update-ref', 'refs/remotes/origin/feat/x', 'HEAD')
        self.git('branch', '--set-upstream-to=origin/feat/x')
        self.assertIsNone(self.run_hook('git push origin HEAD:feat/x'))
        self.assertEqual('deny', self.run_hook('git push origin HEAD:new')['permissionDecision'])

    def test_implicit_push_cannot_assume_head_for_bulk_config(self):
        self.git('config', 'push.default', 'matching')
        self.assertEqual('deny', self.run_hook('git push')['permissionDecision'])
        self.git('config', 'push.default', 'simple')
        self.git('config', 'remote.origin.push', 'refs/heads/feat/x:refs/heads/new')
        self.assertEqual('deny', self.run_hook('git push origin')['permissionDecision'])
        self.assertIsNone(self.run_hook('git push origin feat/x'))

    def test_git_c_uses_the_specified_checkout(self):
        self.tag()
        command = f'git -C "{self.root.as_posix()}" push -u origin feat/x'
        self.assertIn('a.txt:1', gate.decide(command, self.root.parent))
        self.assertIn('a.txt:1', gate.decide(f'Git.exe -C "{self.root}" push origin feat/x', self.root.parent))
        self.assertIn('git -C', gate.decide('git -C nonexistent push', self.root))

    @unittest.skipUnless(sys.platform == 'win32', 'Windows drive syntax')
    def test_windows_git_c_preserves_unquoted_backslashes(self):
        parsed = gate.push_args(r'git.exe -C C:\work\repo push origin HEAD', self.root)
        self.assertEqual(Path(r'C:\work\repo'), parsed[0])

    def test_skill_pass_for_same_head_lets_push_go(self):
        self.tag()
        line = b'# [Assumption] guessed'
        import hashlib
        literals = self.root.parent / 'literals.json'
        literals.write_text(json.dumps([{'path': 'a.txt', 'line': 1, 'sha256': hashlib.sha256(line).hexdigest(), 'reason': 'doc literal'}]))
        subprocess.check_call([sys.executable, '-I', '-B', str(CHECKS), 'assumptions', '--cwd', str(self.root),
                               '--base-ref', 'origin/trunk', '--message-base', 'origin/trunk', '--literal-tags', str(literals)], stdout=subprocess.DEVNULL)
        self.assertIsNone(self.run_hook('git push'))
        self.git('commit', '-q', '--allow-empty', '-m', 'later')
        self.assertEqual('deny', self.run_hook('git push')['permissionDecision'])

    def test_no_remote_default_or_no_repo_passes(self):
        self.tag()
        self.git('remote', 'set-head', 'origin', '-d')
        self.assertIsNone(self.run_hook('git push'))
        self.assertIsNone(gate.decide('git push', str(self.root.parent)))


if __name__ == '__main__':
    unittest.main()
