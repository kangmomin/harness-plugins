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

    def test_code_and_message_tags_deny_push(self):
        self.tag()
        result = self.run_hook('git push -u origin feat/x')
        self.assertEqual('deny', result['permissionDecision'])
        self.assertIn('a.txt:1', result['permissionDecisionReason'])
        self.git('reset', '-q', '--hard', 'HEAD~1')
        self.git('commit', '-q', '--allow-empty', '-m', 'subject', '-m', '[Assumption] body')
        self.assertIn('subject', self.run_hook('git push')['permissionDecisionReason'])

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
