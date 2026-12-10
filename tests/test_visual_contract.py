"""Offline source-contract checks, not a model or image-generation test."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/anime-cover-art-director'


def read(path):
    return (SKILL / path).read_text(encoding='utf-8')


class VisualContract(unittest.TestCase):
    def test_v01_optional_person_cover_only(self):
        for path in ('domains/anime-cover.md', 'references/02-cover-types.md'):
            s = read(path)
            for phrase in ('人物主视觉封面', '70%', '中心偏右', '标题穿发丝', '按需', '不自动套用'):
                self.assertIn(phrase, s, path)
            self.assertIn('非默认' if 'domains/' in path else '不是默认', s)

    def test_v02_neutral_brief_and_information_layout(self):
        s = read('assets/generation-brief-template.md')
        for forbidden in ('70%', '中心偏右', '标题与前景发丝部分交织', '人物眼睛', 'kind: music-cover', 'qa:'):
            self.assertNotIn(forbidden, s)
        self.assertIn('不预填人物焦点、比例、位置或标题穿插', s)
        self.assertIn('角色插画不自动成为焦点', read('references/02-cover-types.md'))
        self.assertIn('手机正文', read('references/05-quality-control.md'))

    def test_v03_style_gate_and_review_order(self):
        for path in ('domains/design-routing.md', 'evaluation/design-critic.md', 'evaluation/reverse-translation.md', 'references/05-quality-control.md'):
            s = read(path)
            self.assertIn('风格', s, path)
            self.assertTrue('独立' in s or '另判' in s, path)
            self.assertIn('装饰', s, path)
        qa = read('references/05-quality-control.md')
        self.assertIn('文案全对也不能通过', qa)
        after = qa.split('## 出图后 checklist', 1)[1]
        self.assertLess(after.index('先按用途'), after.index('去掉非核心特效与装饰'))
        self.assertIn('先纠偏', qa)

    def test_v04_selection_is_not_implicit_production_authorization(self):
        s = read('SKILL.md')
        self.assertIn('单字母确认候选', s)
        self.assertIn('design_only', s)
        self.assertIn('select_then_produce', s)
        self.assertIn('不推定制作授权', s)
        self.assertIn('不要求重写提示词', s)
        self.assertIn('不重新抽卡', s)
        ref = read('references/01-brief-and-modes.md')
        self.assertIn('单字母回复只表示选择对应候选', ref)
        self.assertIn('先设计不要出成图', ref)

    def test_v05_reopen_current_scope(self):
        s = read('SKILL.md')
        self.assertIn('全部不合适或要求重跑则重新探索当前开放范围', s)
        self.assertIn('不得凭父对象、方案编号或模型此前的建议推断未确认内容已锁定', read('core/intent-and-constraints.md'))

    def test_v06_complete_first_then_correction(self):
        for path in ('SKILL.md', 'domains/anime-cover.md', 'references/02-cover-types.md', 'references/04-typography-and-composition.md', 'references/05-quality-control.md'):
            s = read(path)
            self.assertIn('完整成图', s, path)
            self.assertIn('纠偏', s, path)
            self.assertIn('反复失败才', s, path)
            self.assertNotIn('先出无字底图', s, path)
            self.assertNotIn('生成**无字背景**', s, path)

    def test_v07_series_not_same_layout(self):
        self.assertIn('不要求相同布局', read('evaluation/design-critic.md'))
        self.assertIn('共同语言', read('references/02-cover-types.md'))

    def test_v08_research_paths_are_not_candidate_ids(self):
        s = read('SKILL.md')
        self.assertIn('知识发现路径', s)
        self.assertIn('偶然刺激路径', s)
        self.assertIn('规则突破路径', s)
        self.assertIn('A/B/C 是最终候选方案编号，不是研究路径名称', s)
        self.assertNotIn('A 知识发现：', s)
        self.assertNotIn('B 偶然刺激：', s)
        self.assertNotIn('C 规则突破：', s)

    def test_version_and_behavior_cases(self):
        version = json.loads((ROOT / 'plugin.json').read_text(encoding='utf-8'))['version']
        self.assertRegex(version, r'^\d+\.\d+\.\d+$')
        for path in ('plugin.json', '.codex-plugin/plugin.json'):
            d = json.loads((ROOT / path).read_text(encoding='utf-8'))
            self.assertEqual(d['version'], version)
            self.assertNotIn('email', d.get('author', {}))
        self.assertIn(f'Creative Exploration Lab {version}', read('SKILL.md'))
        tests = (ROOT / 'tests/anime-cover-regression.md').read_text(encoding='utf-8')
        for i in range(1, 8):
            self.assertIn(f'| V{i:02d} |', tests)


if __name__ == '__main__':
    unittest.main()
