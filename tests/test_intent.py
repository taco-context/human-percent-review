"""End-user contrasts. These assert direction and abstention, not personal scores."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from collaboration_score import classify, normalize, PROFILES, WEIGHTS


def label(text):
    return classify(normalize(text))


class IntentTests(unittest.TestCase):
    def test_actions(self):
        examples = {
            "你帮我检查一下这段程序有没有问题": "委托检查",
            "我把开头改了，你只需要检查错别字": "自主改写",
            "不能按演出场次算收入，赠票也可能占满全场。": "提出反例",
            "那就把积分规则完全移出吧，接着优化": "指定方向",
            "你做的这版保留标题，删掉说明": "指定方向",
            "我计划先访谈，再出样稿，最后验证效果。帮我执行。": "具体方案",
            "刚才我说错了，费用应该按天结，不按周结。": "主动纠错",
            "我选第三套，因为商标在暗处也看得清": "明确取舍",
            "I rewrote the intro. Please review it.": "自主改写",
            "You wrote this. Keep the title.": "指定方向",
        }
        for raw, expected in examples.items():
            with self.subTest(raw=raw):
                self.assertEqual(label(raw), expected)

    def test_ownership(self):
        for raw in ("告诉我改了什么", "你为我写了什么", "假如我改了标题，会怎样",
                    "我把开头改成什么好？", "你来写，我改完再给你", "What if I rewrote it?",
                    "这不是我的原文，是 AI 写的", "'I edited this' 翻译一下"):
            with self.subTest(raw=raw):
                self.assertNotIn(label(raw), ("自主改写", "已有方案", "自稿校对", "自稿审阅"))
        for raw in ("不要自由发挥", "不用你来决定"):
            self.assertNotEqual(label(raw), "全权委托")
        for noun in ("配置文件", "应用程序", "使用手册"):
            self.assertEqual(label("帮我写一个" + noun), "委托生成")

    def test_context(self):
        request = "帮我写一份预算"
        for prefix in ("# Files mentioned by the user:\n我改了文章.md\n# My request:\n",
                       "# Files pasted by the user:\n我重写了标题\n## My request for Codex:\n",
                       "<in-app-browser-context status='active'>我改了开头</in-app-browser-context>\n",
                       "参考资料：我重写了摘要。\n", "> 我重写了标题\n"):
            self.assertEqual(label(prefix + request), "委托生成")
        for noise in ("<heartbeat><instructions>帮我写一份预算</instructions></heartbeat>",
                      "<codex_internal_context>我改了稿件</codex_internal_context>",
                      "嗯", "好的", "继续", "完成了吗", "先不用改"):
            self.assertIsNone(label(noise))

    def test_human_led_vs_delegated(self):
        def score(text):
            action = label(text)
            self.assertIsNotNone(action)
            return sum(w * v for w, v in zip(WEIGHTS, PROFILES[action]))

        for high, low in [
            ("合同用我的初稿，只检查错别字", "替我写一份合同"),
            ("首屏保留日期，把地点移到第二行", "帮我重新做一版首屏"),
            ("先按部门分组，按工号去重以后再算人数", "帮我算一下人数"),
            ("我决定减半，因为试吃时大家都说太咸", "这道菜怎么调味你自己决定"),
            ("I drafted the slides. Check for typos.", "Create the slides for me."),
        ]:
            with self.subTest(high=high):
                self.assertGreater(score(high), score(low))
