import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'common/skills/create-verify-skill/assets/verify_map.py'

SKILL = '''---
name: verify-demo
description: "demo 를 로컬에서 띄우고 기능 1개를 조작한다."
---

# verify-demo

검증 상태: 초안 (실행 전)

## 띄우기

```bash
# 컨테이너 이름을 본다
docker ps --format '{{.Names}}'
```

## 점검
- curl
## 조작
- features/README.md
## 증거
- 폴더
## 도우미
- 없음
## 정리
- kill
'''

README = '''# demo 기능 지도

스킬: [SKILL](../SKILL.md), 외부: [docs](https://example.invalid/a.md), [위](#색인)

## 색인

| 기능 | 설명 |
|------|------|
| [목록](./list-items.md#조작) | 목록 |
| [상세](item%20detail.md) | 상세 |
'''

FEATURE = '''# {title}

```bash
# 이 줄은 H1 이 아니다
## 이 줄도 H2 가 아니다
```

## 하위 기능

- `{id}` — 설명

## 진입점

- GET /items

## 조작

| 동작 | 명령 | 결과 |

## 주의

- 없음
'''


class VerifyMapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name) / 'verify-demo'
        self.write('SKILL.md', SKILL)
        self.write('features/README.md', README)
        self.write('features/list-items.md', FEATURE.format(title='목록', id='list'))
        self.write('features/item detail.md', FEATURE.format(title='상세', id='detail'))

    def write(self, path, text):
        target = self.dir / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')

    def edit(self, path, old, new):
        text = (self.dir / path).read_text(encoding='utf-8')
        self.assertIn(old, text)
        self.write(path, text.replace(old, new, 1))

    def run_check(self, directory=None):
        result = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), 'check', '--dir', str(directory or self.dir)],
                                capture_output=True, text=True, encoding='utf-8')
        return result.returncode, result.stdout

    def assert_rule(self, rule, path):
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        findings = json.loads(out)['findings']
        self.assertEqual({f['rule'] for f in findings}, {rule}, out)
        self.assertIn(path, {f['path'] for f in findings})

    def test_valid_fixture_passes(self):
        code, out = self.run_check()
        self.assertEqual((code, json.loads(out)), (0, {'findings': []}))

    def test_rule1_name_must_match_folder(self):
        self.edit('SKILL.md', 'name: verify-demo', 'name: verify-other')
        self.assert_rule(1, 'SKILL.md')

    def test_rule1_description_required(self):
        self.edit('SKILL.md', 'description: "demo 를 로컬에서 띄우고 기능 1개를 조작한다."\n', '')
        self.assert_rule(1, 'SKILL.md')

    def test_rule2_required_h2_order(self):
        self.edit('SKILL.md', '## 점검\n', '## 점검-\n')
        self.edit('SKILL.md', '## 정리\n', '## 정리\n## 점검\n')
        self.assert_rule(2, 'SKILL.md')

    def test_rule3_status_line(self):
        self.edit('SKILL.md', '검증 상태: 초안 (실행 전)', '검증 상태: 미정')
        self.assert_rule(3, 'SKILL.md')

    def test_rule3_verified_status_needs_date_and_commit(self):
        self.edit('SKILL.md', '검증 상태: 초안 (실행 전)', '검증 상태: 실행 확인')
        self.assert_rule(3, 'SKILL.md')

    def test_rule3_verified_status_with_date_and_commit_passes(self):
        for status in ('실행 확인 2026-12-02 4ca220e', '실행 확인 2026-12-02 no-git'):
            self.edit('SKILL.md', '검증 상태: ', '검증 상태: ' + status + '\n이전: ')
            code, out = self.run_check()
            self.assertEqual(code, 0, out)

    def test_rule3_status_line_inside_fence_does_not_count(self):
        self.edit('SKILL.md', '검증 상태: 초안 (실행 전)', '```text\n검증 상태: 초안 (실행 전)\n```')
        self.assert_rule(3, 'SKILL.md')

    def test_rule4_needs_at_least_one_feature_file(self):
        for name in ('list-items.md', 'item detail.md'):
            (self.dir / 'features' / name).unlink()
        self.write('features/README.md', '# demo 기능 지도\n\n스킬: [SKILL](../SKILL.md)\n')
        self.assert_rule(4, 'features')

    def test_rule4_unlinked_feature_file(self):
        self.write('features/orphan.md', FEATURE.format(title='고아', id='orphan'))
        self.assert_rule(4, 'features/README.md')

    def test_rule4_link_without_file(self):
        self.edit('features/README.md', '| [상세]', '| [없음](./missing.md) | 없음 |\n| [상세]')
        self.assert_rule(4, 'features/README.md')

    def test_rule5_feature_needs_single_h1(self):
        self.edit('features/list-items.md', '## 하위 기능', '# 두 번째\n\n## 하위 기능')
        self.assert_rule(5, 'features/list-items.md')

    def test_rule5_feature_h2_order(self):
        self.edit('features/list-items.md', '## 주의', '## 비고')
        self.assert_rule(5, 'features/list-items.md')

    def test_rule5_subfeature_id_line(self):
        self.edit('features/list-items.md', '- `list` — 설명', '- list — 설명')
        self.assert_rule(5, 'features/list-items.md')

    def test_rule6_unfilled_placeholder(self):
        self.edit('features/list-items.md', '- GET /items', '- {{FILL:진입점}}')
        self.assert_rule(6, 'features/list-items.md')

    def test_rule7_verified_status_needs_a_proven_feature(self):
        self.edit('SKILL.md', '검증 상태: 초안 (실행 전)', '검증 상태: 실행 확인 2026-12-02 4ca220e')
        for name in ('list-items.md', 'item detail.md'):
            self.edit('features/' + name, '- 없음', '- 실행하지 않음')
        self.assert_rule(7, 'features')

    def test_rule7_one_proven_feature_passes(self):
        self.edit('SKILL.md', '검증 상태: 초안 (실행 전)', '검증 상태: 실행 확인 2026-12-02 4ca220e')
        self.edit('features/list-items.md', '- 없음', '- 실행하지 않음')
        self.edit('features/item detail.md', '- 없음', '```text\n- 실행하지 않음\n```')
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_missing_directory_is_input_error(self):
        code, out = self.run_check(Path(self.temp.name) / 'nope')
        self.assertEqual((code, out), (2, ''))


if __name__ == '__main__':
    unittest.main()
