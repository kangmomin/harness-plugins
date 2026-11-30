import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'tier_review.py'
spec = importlib.util.spec_from_file_location('tier_review', SCRIPT)
tier_review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tier_review)


def report(tier, state, record=None, escalated=False, regression=0):
    lines = ['---', 'run_id: "r"', 'tier: %s' % json.dumps(tier), 'escalated: %s' % json.dumps(escalated),
             'regression_count: %s' % json.dumps(regression), 'created: "2026-11-30"', '---', '## Workflow Report', '',
             '- **검증 티어**: %s' % tier]
    if record:
        lines.append('- **티어 판정 기록**: ' + record)
    return '\n'.join(lines + ['', '## 부록 B: 상태 파일 전문', '', '### Verification Tier'] + state + ['', '### Codex Runtime', '']) + '\n'


class TierReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')

    def analyze(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(tier_review.main(['--report-dir', str(self.root), '--json']), 0)
        return json.loads(out.getvalue())

    def test_tables_count_rules_causes_relaxations_and_old_reports(self):
        self.write('a/20261130-one-workflow-report.md', report(
            'light', ['- 선언: 없음', '- C0 (4.1): light — 판정 #3, A 7/10, B 7/10', '- Plan 깊이: light — P3 / 4.2 1에이전트 / PLAN_MAX 2'],
            '규칙 2; 원인 파일 수, 레이어; 완화 구조; Plan 리뷰 1회 1회차 APPROVE; 승격 없음; 구현 뒤 수정 품질리뷰 0 E2E 0 Read-back -'))
        self.write('a/20261130-two-workflow-report.md', report(
            'standard', ['- 선언: 없음', '- C0 (3.1): standard — 판정 #1, A 6/10, B 7/10', '- Plan 깊이: light — P#3, 제외: Props 계약←Breaking change / 3.2 1에이전트'],
            '규칙 2; 원인 Breaking change (Props · API 계약), 파일 수; 완화 구조, Plan깊이; Plan 리뷰 2회 1회차 CONCERN; 승격 ①, ⑤; 구현 뒤 수정 품질리뷰 1 E2E 2 Read-back 0',
            escalated=True, regression=1))
        self.write('b/20260918-old-report.md', report(
            'quick', ['- 선언: quick (착수 질문)', '- C0 (4.1): standard — 판정 #1, A 7/10, B 7/10',
                      '- 승인 기준 R0 (4.4): 판정 #1 / 소스 2개 (auth/session.go) / 금지 조건 인증(API 키)·외부 서비스 연동 변경 / 계약 변경 없음, 결제 화면 무관']))
        self.write('b/20261130-broken-workflow-report.md', report(
            'standard', ['- 유효 티어: standard', '- Plan 깊이: standard — 3.2 3×2 / PLAN_MAX 5'],
            '규칙 2; 원인 {요소·금지 조건 이름, 쉼표 구분 | 없음}; 완화 {없음}; Plan 리뷰 {N}회 1회차 {APPROVE|CONCERN|REJECT|-}; 승격 {없음 | ①…⑦}', escalated=None, regression=None))
        self.write('b/20261102-other-report.md', '---\ntitle: "측정 보고"\n---\n# 다른 문서\n')

        result = self.analyze()
        runs = {Path(run['path']).name.split('-')[1]: run for run in result['runs']}
        self.assertEqual(sorted(runs), ['broken', 'old', 'one', 'two'])
        self.assertEqual((runs['one']['computed'], runs['one']['row'], runs['one']['planRow'], runs['one']['fixes']),
                         ('light', '#3', 'P3', {'quality': 0, 'e2e': 0, 'readback': None}))
        self.assertEqual((runs['two']['planDepth'], runs['two']['planRow'], runs['two']['promotions']), ('light', 'P3', ['①', '⑤']))
        self.assertEqual((runs['old']['rules'], runs['old']['declared'], runs['old']['causes']), (1, 'quick', ['외부 서비스 연동', '인증·인가']))
        self.assertEqual((runs['broken']['rules'], runs['broken']['causes'], runs['broken']['planFirst'], runs['broken']['promotions']), (2, None, None, None))
        self.assertEqual((runs['broken']['planDepth'], runs['broken']['planRow']), ('standard', None))

        tiers = {(row['rules'], row['tier']): row for row in result['tiers']}
        self.assertEqual(tiers[(1, 'quick')]['declaredLower'], 1)
        self.assertEqual(tiers[(2, 'standard')]['computed'], {'quick': 0, 'light': 0, 'standard': 1, '기록 없음': 1})
        causes = {row['key']: row for row in result['causes']}
        self.assertEqual(causes['파일 수'], {'key': '파일 수', 'runs': 2, 'planFirstApprove': '1/2', 'noFixes': '1/2',
                                          'escalated': '1/2', 'environmentOnly': 0, 'regressed': '1/2'})
        self.assertEqual(causes['Breaking change']['runs'], 1)
        self.assertEqual(causes['기록 없음']['runs'], 1)
        relaxed = {row['key']: row for row in result['relaxations']}
        self.assertEqual(sorted(relaxed), ['Plan깊이', '구조', '기록 없음'])
        self.assertEqual((relaxed['구조']['runs'], relaxed['구조']['escalated'], relaxed['Plan깊이']['regressed']), (2, '1/2', '1/1'))

    def test_rendered_tables_and_missing_folder(self):
        self.write('20261130-one-workflow-report.md', report(
            'standard', ['- 선언: 없음', '- C0 (4.1): standard — 판정 #4, A 7/10, B 5/10'],
            '규칙 2; 원인 상태 머신; 완화 없음; Plan 리뷰 3회 1회차 REJECT; 승격 ④; 구현 뒤 수정 품질리뷰 - E2E - Read-back -'))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(tier_review.main(['--report-dir', str(self.root)]), 0)
        rendered = out.getvalue()
        self.assertIn('| 2 | standard | 1 | 0 | 0 | 1 | 0 | 0 |', rendered)
        self.assertIn('| 상태 머신 | 1 | 0/1 | 0/0 | 1/1 | 1 | 0/1 |', rendered)
        self.assertIn('| 없음 | 1 | 0/1 | 0/0 | 1/1 | 1 | 0/1 |', rendered)
        self.assertIn('0건은 티어를 낮출 근거가 아니다', rendered)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tier_review.main(['--report-dir', str(self.root / 'missing')]), 2)


if __name__ == '__main__':
    unittest.main()
