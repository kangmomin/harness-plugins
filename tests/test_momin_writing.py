"""The two writing skills carry the same editing rules; skills cannot share files, so compare the copies."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def common_rules(skill):
    text = (ROOT / 'minmos-harness/skills' / skill / 'SKILL.md').read_text(encoding='utf-8')
    return text.split('## 공통 윤문 규칙\n', 1)[1].split('\n## ', 1)[0]


class MominWritingTest(unittest.TestCase):
    def test_common_editing_rules_match(self):
        self.assertEqual(common_rules('write-momin-slack'), common_rules('write-momin-blog'))


if __name__ == '__main__':
    unittest.main()
