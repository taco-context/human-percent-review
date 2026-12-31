import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_report import apply_collected_defaults, render_html


class CleanReportTests(unittest.TestCase):
    def test_scored_report_omits_methodology(self):
        payload = {"persona_code": "AKRB", "score_note": "旧技术提示",
                   "score_breakdown": {"旧维度": 70}, "letter": "年度来信",
                   "stats": [{"label": "会话", "value": "20"}]}
        apply_collected_defaults(payload, {"score": {"version": 2,
                                  "effective_sessions": 20, "human_pct": 72}})
        page = render_html(payload)
        for text in ("对话协作指数 v2", "有效会话", "样本量", "含人量怎么算？",
                     "四项权重", "旧技术提示", "旧维度"):
            self.assertNotIn(text, page)
        for text in ("72%", "年度来信", "预览分享卡", "会话"):
            self.assertIn(text, page)
        self.assertEqual(payload["persona_code"], "HKRB")

    def test_recap_keeps_content_without_technical_note_or_score(self):
        payload = {"human_pct": 99, "persona_code": "HKRB", "score_note": "旧技术提示",
                   "summary": "年度总结", "letter": "年度来信",
                   "thinking": {"body": "年度吐槽"},
                   "stats": [{"label": "会话", "value": "3"}]}
        apply_collected_defaults(payload, {"score": {"version": 2,
                                  "effective_sessions": 3, "human_pct": None}})
        page = render_html(payload)
        for text in ("年度总结", "年度来信", "年度吐槽", "会话"):
            self.assertIn(text, page)
        for text in ("旧技术提示", "99%", "含人量怎么算？", "预览分享卡"):
            self.assertNotIn(text, page)

    def test_invalid_scores_never_fall_back_to_a_persona_or_percentage(self):
        for score in (None, {}, {"version": 1},
                      {"version": 2, "effective_sessions": 10},
                      {"version": 2, "effective_sessions": True, "human_pct": 50},
                      {"version": 2, "effective_sessions": -1, "human_pct": 50},
                      {"version": 2, "effective_sessions": 10, "human_pct": "50"},
                      {"version": 2, "effective_sessions": 10, "human_pct": False},
                      {"version": 2, "effective_sessions": 10, "human_pct": 101}):
            with self.subTest(score=score), self.assertRaises(SystemExit):
                apply_collected_defaults({"persona_code": "HKRB", "human_pct": 99},
                                         {"score": score})

    def test_missing_score_and_insufficient_sessions_do_not_score(self):
        for n, pct in ((10, None), (9, 90), (0, None)):
            with self.subTest(n=n, pct=pct):
                payload = {"human_pct": 99, "persona_code": "HKRB"}
                apply_collected_defaults(payload, {"score": {"version": 2,
                                         "effective_sessions": n, "human_pct": pct}})
                self.assertTrue(payload["recap_only"])
                self.assertNotIn("99%", render_html(payload))


if __name__ == "__main__":
    unittest.main()
