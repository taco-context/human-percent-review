import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from collaboration_score import classify, normalize, summarize


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.repo = self.home / "project"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=temp.name, USERPROFILE=temp.name, GIT_CONFIG_NOSYSTEM="1",
                        XDG_CONFIG_HOME=temp.name, GIT_AUTHOR_DATE="2026-05-03T12:00:00",
                        GIT_COMMITTER_DATE="2026-05-03T12:00:00")

    def command(self, *args, check=True):
        return subprocess.run(args, cwd=self.repo, env=self.env, capture_output=True,
                              check=check, text=True)

    def collect(self, *args):
        return json.loads(self.command(sys.executable, SCRIPTS / "collect_year_data.py",
                                       "--current-only", *args).stdout)

    def test_team(self):
        self.command("git", "init", "-q")
        for name in ("alice", "bob"):
            self.command("git", "-c", "user.name=" + name, "-c", "user.email=" + name + "@example.org",
                         "commit", "--allow-empty", "-m", name)
        self.assertIsNone(self.collect()["score"]["human_pct"])
        self.command("git", "config", "user.email", "Alice@example.org")
        result = self.collect()
        self.assertEqual(result["git_summary"]["top_repos"][0]["sample_messages"], ["alice"])
        both = self.collect("--git-email", "bob@example.org")
        self.assertEqual(both["git_summary"]["total_commits_sampled"], 2)
        self.assertEqual(result["score"], both["score"])
        self.assertIsNone(both["score"]["human_pct"])

    def history(self, path, *records):
        sf = self.home / path
        sf.parent.mkdir(parents=True, exist_ok=True)
        sf.write_text("".join(json.dumps(obj) + "\n" for obj in records))
        os.utime(sf, (1777777777, 1777777777))
        return sf

    def sample(self):
        for i in range(10):
            text = "帮我做网站，剩下的你自己决定" if i < 5 else "我自己写完了，帮我检查逻辑漏洞"
            self.history(f".claude/projects/other/{i}.jsonl",
                         {"type":"user","message":{"content":text}, "timestamp":"2026-05-03T12:00:00"})

    def test_scoring(self):
        for text, action in [
            ("帮我写一份商业计划书", "委托生成"),
            ("不好看，重新做，再高级一点", "委托修改"),
            ("我有个想法，帮我完善", "共同构思"),
            ("我设计好了交互逻辑，你帮我实现", "已有方案"),
            ("我写的草稿，帮我润色", "协助润色"),
            ("我的初稿，帮我全部重写", "委托重写"),
            ("我自己重写了第三段", "自主改写"),
            ("我选第二版，因为老人看得更清楚", "明确取舍"),
            ("只检查错别字，不允许修改原文", "限定校对"),
            ("I wrote this. Please proofread.", "自稿校对"),
            ("Do not rewrite, only check for typos", "限定校对"),
            ("这是 AI 写的初稿，请只检查错别字", "委托修改"),
            ("帮我写的草稿", "委托生成"),
            ("参考资料：\n我自己写完了，帮我检查逻辑漏洞\n任务：帮我生成方案", "委托生成"),
            ("> 我自己写完了，帮我检查逻辑漏洞", None),
            ("# AGENTS.md instructions\n帮我写一份报告", None),
            ("继续", None), ("收到" * 5000, None)
        ]:
            with self.subTest(text=text[:12]):
                self.assertEqual(classify(normalize(text)), action)

    def test_session_and_month_weight(self):
        low = ("codex", 1, {"全权委托": 2000})
        high = ("claude_code", 2, {"自稿校对": 1})
        self.assertIsNone(summarize([high] * 9)["human_pct"])
        self.assertEqual(summarize([low] * 100 + [high] * 10)["human_pct"], 50)
        for count, level in [(10, "低"), (30, "中"), (100, "高")]:
            self.assertEqual(summarize([high] * count)["sample_level"], level)

    def test_git_and_file_independence(self):
        self.sample()
        original = self.collect()["score"]
        (self.repo / "a.txt").write_text("test")
        self.assertEqual(self.collect()["score"], original)
        self.command("git", "init", "-q")
        self.command("git", "config", "user.email", "one@example.org")
        self.command("git", "-c", "user.name=One", "commit", "--allow-empty", "-m", "fix")
        self.assertEqual(self.collect()["score"], original)

    def test_multiple_sources_and_duplicates(self):
        text = "帮我写一段内容 12345"
        event = {"type":"event_msg", "payload":{"type":"user_message","message":text}}
        item = {"type":"response_item", "payload":{"type":"message","role":"user",
                "content":[{"type":"input_text","text":text}]}}
        meta = {"type":"session_meta","payload":{"id":"test"}}
        self.history(".codex/sessions/a.jsonl", meta, event, item,
                     dict(event, timestamp="2025-05-03T12:00:00",payload=dict(event["payload"],message="帮我做网站")),
                     {"type":"response_item","payload":dict(item["payload"],role="assistant",content="我改了标题")})
        self.history(".codex/archived_sessions/b.jsonl", meta, event)
        self.history(".codex/sessions/c.jsonl", {"type":"session_meta","payload":{"source":{"subagent":{}}}},event)
        self.history(".cursor/projects/a/agent-transcripts/test.jsonl",
                     {"role":"user","message":{"content":[{"type":"text","text":"只检查错别字"}]}})
        self.history(".claude/projects/a/test.jsonl",
                     {"type":"user","message":{"role":"user","content":[{"type":"tool_result","text":text}]}},
                     {"type":"user","isMeta":True,"message":{"content":text}})
        self.history(".config/Code/User/globalStorage/saoudrizwan.claude-dev/tasks/a/ui_messages.json",
                     [{"type":"say","say":"task","text":"帮我做网站，剩下的你自己决定"},
                      {"type":"say","say":"text","text":text}])
        result = self.collect()
        self.assertEqual(result["score"]["evidence"], {"委托生成":1, "限定校对":1, "全权委托":1})
        self.assertNotIn("12345", json.dumps(result["score"]))

    def test_legacy_score_rejected_and_no_implicit_score(self):
        data = self.home / "legacy.json"
        data.write_text(json.dumps({"score": {"version": 1, "human_pct": 92}}))
        args = [sys.executable, SCRIPTS / "render_report.py", "--json",
                json.dumps(dict(human_pct=92, persona_code="HKRB"))]
        self.assertNotEqual(self.command(*args, "--collected", data, check=False).returncode, 0)
        self.command(*args)
        html = (self.repo / "human-percent-2026-report.html").read_text()
        self.assertNotIn("92%", html)
        self.assertNotIn("未提供 v2", html)

    def test_recap_only(self):
        self.history(".codex/session_index.jsonl", {"id":"a", "thread_name":"我自己写完了，帮我检查逻辑漏洞",
                                                    "updated_at":"2026-02-02T12:00:00"})
        data = self.home / "recap.json"
        result = self.collect("--out", data)
        self.assertIsNone(result["score"]["human_pct"])
        self.command(sys.executable, SCRIPTS / "render_report.py", "--collected", data,
                     "--json", json.dumps(dict(human_pct=91, persona_code="AKRB", letter="测试信")))
        html = (self.repo / "human-percent-2026-report.html").read_text()
        self.assertIn("测试信", html)
        self.assertNotIn("少于 10 场", html)
        for item in ["91%", "AKRB", "share-card"]:
            self.assertNotIn(item, html)

    def test_global_history_and_safe_output(self):
        self.sample()
        data = self.home / "data.json"
        result = self.collect("--out", data)
        self.assertEqual(result["score"]["human_pct"], 50)
        self.assertEqual(result["score"]["effective_sessions"], 10)
        self.assertNotEqual(self.command(sys.executable, SCRIPTS / "collect_year_data.py",
                                         "--current-only", "--out", data, check=False).returncode, 0)
        self.assertEqual(json.loads(data.read_text()), result)
        report = self.repo / "human-percent-2026-report.html"
        report.write_text("original")
        for i, pct in enumerate([12, 91], 1):
            self.command(sys.executable, SCRIPTS / "render_report.py", "--collected", data,
                         "--json", json.dumps(dict(human_pct=pct, persona_code="AKRB")))
            html = (self.repo / f"human-percent-2026-report-{i}.html").read_text()
            self.assertIn('class="human-strip-num">50%', html)
            self.assertIn('"code": "HKRB"', html)
            self.assertIn('"value": "50%"', html)
        self.assertEqual(report.read_text(), "original")
        self.assertEqual(self.collect()["score"], result["score"])

    def test_copied_logs_and_index(self):
        self.history(".claude/projects/other/copied.jsonl",
                     {"type": "user", "timestamp": "2025-02-21T08:31:00", "message":{"content":"我已经改了标题"}},
                     {"type": "user", "timestamp": "2026-03-03T16:31:00.123456789", "message":{"content":"帮我写篇文章"}})
        self.history(".codex/session_index.jsonl",
                     {"id":"a","updated_at":"2026-05-03T12:00:00","thread_name":"old"},
                     {"id":"b","updated_at":"2026-07-03T12:00:00","thread_name":"index only"})
        for sid in ["a","c"]:
            self.history(f".codex/sessions/{sid}.jsonl",
                         {"type":"session_meta","payload":{"id":sid}},
                         {"type":"event_msg","timestamp":"2026-04-03T12:00:00",
                          "payload":{"type":"user_message","message":"帮我写一封信"}})
        data = self.collect()
        self.assertEqual(data["ai_tools"]["claude_code"]["active_months"], {"2026-03":1})
        self.assertEqual(data["ai_tools"]["codex"]["active_months"], {"2026-04":2, "2026-07":1})
        self.assertEqual(data["score"]["effective_sessions"], 3)
        self.assertNotIn("我已经改了标题", str(data))

    @unittest.skipUnless(shutil.which("zstd"), "fixture compression needs zstd CLI")
    def test_compressed_history_and_duplicates(self):
        self.sample()
        original = self.collect()
        for i, sf in enumerate(sorted((self.home / ".claude").rglob("*.jsonl"))):
            self.command("zstd", "-q", str(sf))
            if i != 0:
                sf.unlink()
        compressed = self.collect()
        self.assertEqual(compressed["score"]["compressed_files"], 10)
        self.assertEqual(compressed["score"]["unreadable_files"], {})
        self.assertEqual(compressed["score"]["human_pct"], original["score"]["human_pct"])
        self.assertEqual(compressed["score"]["matched_turns"], 10)
        self.assertEqual(compressed["ai_tools"], original["ai_tools"])
        bad = self.home / ".claude/projects/other/corrupt.jsonl.zst"
        bad.write_bytes(b"not a zstd frame")
        result = self.collect()
        self.assertEqual(result["score"]["unreadable_files"], {"zst":1})
        self.assertEqual(result["score"]["matched_turns"], 10)

    def test_asset_lookup_in_shallow_install(self):
        from unittest.mock import patch
        import render_report
        root = Path(SCRIPTS.anchor) / "apps" / "human-percent-review"
        with patch.object(render_report, "__file__", str(root / "scripts/render_report.py")):
            img = render_report.resolve_persona_image("AKPS", str(SCRIPTS.parent / "assets"))
            self.assertTrue(img.startswith("data:image/png;base64,"))
