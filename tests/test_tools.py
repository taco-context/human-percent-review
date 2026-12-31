import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from collect_year_data import build_loyalty_summary, scan_antigravity_brain
from collaboration_score import score_history, user_text


class LoyaltyTests(unittest.TestCase):
    end = date(2026, 12, 31)

    def days(self, offset, count):
        return {self.end - timedelta(days=offset + i) for i in range(count)}

    def tools(self, **counts):
        return {k: {"detected": True, "year_sessions": v, "late_night_sessions": 2}
                for k, v in counts.items()}

    def test_annual_recent_and_night_are_separate(self):
        result = build_loyalty_summary(
            self.tools(codex=100, cursor=40, antigravity=20), as_of=self.end,
            usage={"codex": (self.days(60, 10), self.days(60, 10)),
                   "cursor": (self.days(0, 8), self.days(0, 2)),
                   "antigravity": (self.days(0, 3), self.days(0, 3))})
        self.assertEqual(result["main_tool"], "codex")
        self.assertEqual(result["recent_main_tool"], "cursor")
        self.assertEqual(result["night_owl_tool"], "antigravity")
        self.assertEqual(result["recent_30_days"]["codex"]["night_days"], 0)

    def test_old_nights_never_win_recent_night(self):
        result = build_loyalty_summary(
            self.tools(codex=100, cursor=20), as_of=self.end,
            usage={"codex": (self.days(30, 10), self.days(30, 10)),
                   "cursor": (self.days(0, 4), self.days(0, 1))})
        self.assertEqual(result["night_owl_tool"], "")

    def test_launch_host_wins_tie_but_cannot_override_large_gap(self):
        tools = self.tools(codex=100, cursor=40)
        for count, expected in ((5, "cursor"), (10, "codex")):
            with self.subTest(count=count):
                result = build_loyalty_summary(
                    tools, host="cursor", as_of=self.end,
                    usage={"codex": (self.days(0, count), set()),
                           "cursor": (self.days(0, 5), set())})
                self.assertEqual(result["recent_main_tool"], expected)
                self.assertEqual(result["main_tool"], "codex")


class AntigravityTests(unittest.TestCase):
    def test_only_explicit_request_text_is_extracted(self):
        content = ("<USER_REQUEST>请检查测试</USER_REQUEST>"
                   "<ADDITIONAL_METADATA>系统上下文</ADDITIONAL_METADATA>")
        obj = {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": content}
        self.assertEqual(user_text("antigravity", obj), "请检查测试")
        for change in ({"source": "SYSTEM"}, {"type": "PLANNER_RESPONSE"},
                       {"content": "只有上下文"}, {"content": []}):
            with self.subTest(change=change):
                self.assertEqual(user_text("antigravity", {**obj, **change}), "")

    def test_empty_directories_do_not_count_as_sessions(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "home", return_value=Path(tmp)):
            brain = Path(tmp) / ".gemini/antigravity/brain"
            empty = brain / "empty"
            empty.mkdir(parents=True)
            log = brain / "real/.system_generated/logs/transcript.jsonl"
            log.parent.mkdir(parents=True)
            rows = [
                {"type": "USER_INPUT", "source": "SYSTEM",
                 "content": "<USER_REQUEST>系统消息</USER_REQUEST>"},
                {"type": "USER_INPUT", "source": "USER_EXPLICIT",
                 "content": "<USER_REQUEST>请检查测试并修复问题</USER_REQUEST>"},
            ]
            log.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                           encoding="utf-8")
            stamp = datetime(2026, 12, 20, 23).timestamp()
            os.utime(log, (stamp, stamp))
            (brain / "real/plan.md").write_text("# 测试计划", encoding="utf-8")
            os.utime(brain / "real", (stamp, stamp))
            result = scan_antigravity_brain(2026)
            self.assertEqual(result["year_sessions"], 1)
            activity, usage = {}, {}
            score = score_history(2026, [], activity=activity, usage=usage)
            self.assertEqual(score["matched_turns"], 1)
            self.assertEqual(len(activity["antigravity"]), 1)


if __name__ == "__main__":
    unittest.main()
