#!/usr/bin/env python3
"""
Human% · 跨项目与多 AI 工具年度轨迹轻量采集脚本（纯标准库、只读本地）

安全边界：
- 仅读取 Git 提交元数据（时间、作者、commit message）与常见 AI 工具的轻量会话标题/摘要。
- 不读取 .env、密钥文件或源码正文，不联网、不上传任何数据。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".next",
    "dist",
    "build",
    "target",
    "venv",
    ".venv",
    "__pycache__",
    ".pnpm-store",
    "Library",
}


def discover_git_repos(roots: list[Path], max_depth: int = 3, limit: int = 40) -> list[Path]:
    repos: list[Path] = []
    seen: set[Path] = set()

    for root in roots:
        root = root.expanduser().resolve()
        if not root.exists() or not root.is_dir():
            continue

        for current_root, dirs, _files in os.walk(root):
            cur_path = Path(current_root)
            rel_depth = len(cur_path.relative_to(root).parts) if cur_path != root else 0

            if ".git" in dirs:
                if cur_path not in seen:
                    seen.add(cur_path)
                    repos.append(cur_path)
                    if len(repos) >= limit:
                        return repos
                # 不继续深入已有仓库的子目录（避免扫到嵌套子模块或依赖）
                dirs[:] = []
                continue

            if rel_depth >= max_depth:
                dirs[:] = []
                continue

            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]

    return repos


def analyze_git_repo(repo: Path, year: int) -> dict[str, Any] | None:
    since = f"{year}-01-01 00:00:00"
    until = f"{year}-12-31 23:59:59"
    cmd = [
        "git",
        "-C",
        str(repo),
        "log",
        f"--since={since}",
        f"--until={until}",
        "--pretty=format:%aI\t%s",
        "-n",
        "400",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=6, check=False)
    except Exception:
        return None

    if proc.returncode != 0 or not proc.stdout.strip():
        return None

    lines = [line for line in proc.stdout.splitlines() if "\t" in line]
    if not lines:
        return None

    months: Counter[str] = Counter()
    late_night = 0
    weekend = 0
    fix_commits = 0
    sample_messages: list[str] = []
    dates: list[str] = []

    for line in lines:
        iso_ts, msg = line.split("\t", 1)
        msg = msg.strip()
        try:
            dt = datetime.fromisoformat(iso_ts)
            months[dt.strftime("%Y-%m")] += 1
            dates.append(dt.strftime("%Y-%m-%d"))
            if dt.hour >= 23 or dt.hour < 5:
                late_night += 1
            if dt.weekday() >= 5:
                weekend += 1
        except ValueError:
            pass

        low = msg.lower()
        if any(k in low for k in ("fix", "bug", "revert", "hotfix", "修复", "回滚", "补丁", "wip")):
            fix_commits += 1

        if len(sample_messages) < 8 and msg and not msg.startswith("Merge "):
            sample_messages.append(msg[:90])

    total = len(lines)
    first_date = min(dates) if dates else ""
    last_date = max(dates) if dates else ""

    # 简单标记“可能烂尾”：上半年或年中开坑活跃过，但最后一次提交距离年底超过 90 天
    potentially_abandoned = False
    if last_date:
        try:
            last_dt = datetime.strptime(last_date, "%Y-%m-%d")
            year_end = datetime(year, 12, 31)
            if (year_end - last_dt).days >= 90 and total >= 3:
                potentially_abandoned = True
        except ValueError:
            pass

    return {
        "name": repo.name,
        "commits": total,
        "first_commit": first_date,
        "last_commit": last_date,
        "active_months": len(months),
        "peak_month": months.most_common(1)[0][0] if months else "",
        "late_night_ratio": round(late_night / total, 2),
        "weekend_ratio": round(weekend / total, 2),
        "fix_or_wip_ratio": round(fix_commits / total, 2),
        "potentially_abandoned": potentially_abandoned,
        "sample_messages": sample_messages,
    }


def scan_claude_code(year: int) -> dict[str, Any]:
    base = Path.home() / ".claude" / "projects"
    if not base.exists():
        return {"detected": False}

    session_files = sorted(base.rglob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0
    sample_prompts: list[str] = []

    for sf in session_files[:120]:
        try:
            mtime = datetime.fromtimestamp(sf.stat().st_mtime)
            if mtime.year != year:
                continue
            year_sessions += 1
            months[mtime.strftime("%Y-%m")] += 1
            if mtime.hour >= 23 or mtime.hour < 5:
                late_night += 1

            if len(sample_prompts) < 12:
                with sf.open("r", encoding="utf-8", errors="ignore") as f:
                    for _ in range(30):
                        raw = f.readline()
                        if not raw:
                            break
                        if '"role":"user"' not in raw and '"type":"user"' not in raw:
                            continue
                        try:
                            obj = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        msg = obj.get("message") if isinstance(obj.get("message"), dict) else obj
                        content = msg.get("content", "")
                        text = ""
                        if isinstance(content, str):
                            text = content.strip()
                        elif isinstance(content, list):
                            for item in content:
                                if isinstance(item, dict) and item.get("type") == "text":
                                    text = str(item.get("text", "")).strip()
                                    if text:
                                        break
                        if text and not text.startswith("<") and len(text) >= 6:
                            sample_prompts.append(text.replace("\n", " ")[:100])
                            break
        except OSError:
            continue

    return {
        "detected": True,
        "year_sessions": year_sessions,
        "active_months": dict(months.most_common(6)),
        "late_night_sessions": late_night,
        "sample_prompts": sample_prompts,
    }


def scan_codex_sessions(year: int) -> dict[str, Any]:
    base = Path.home() / ".codex" / "sessions"
    if not base.exists():
        return {"detected": False}

    files = sorted(base.rglob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0

    for sf in files[:200]:
        try:
            mtime = datetime.fromtimestamp(sf.stat().st_mtime)
            if mtime.year != year:
                continue
            year_sessions += 1
            months[mtime.strftime("%Y-%m")] += 1
            if mtime.hour >= 23 or mtime.hour < 5:
                late_night += 1
        except OSError:
            continue

    return {
        "detected": True,
        "year_sessions": year_sessions,
        "active_months": dict(months.most_common(6)),
        "late_night_sessions": late_night,
    }


def scan_antigravity_brain(year: int) -> dict[str, Any]:
    base = Path.home() / ".gemini" / "antigravity" / "brain"
    if not base.exists():
        return {"detected": False}

    conv_dirs = [p for p in base.iterdir() if p.is_dir()]
    year_convs = 0
    months: Counter[str] = Counter()
    artifact_titles: list[str] = []

    for d in sorted(conv_dirs, key=lambda p: p.stat().st_mtime, reverse=True)[:150]:
        try:
            mtime = datetime.fromtimestamp(d.stat().st_mtime)
            if mtime.year != year:
                continue
            year_convs += 1
            months[mtime.strftime("%Y-%m")] += 1
            if len(artifact_titles) < 12:
                for md in sorted(d.glob("*.md"))[:2]:
                    first_line = md.read_text(encoding="utf-8", errors="ignore").splitlines()[:1]
                    if first_line:
                        title = first_line[0].lstrip("# ").strip()[:80]
                        if title:
                            artifact_titles.append(title)
                            break
        except OSError:
            continue

    return {
        "detected": True,
        "year_conversations": year_convs,
        "active_months": dict(months.most_common(6)),
        "sample_artifact_titles": artifact_titles,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="采集 2026 年度跨项目与多 AI 工具轻量协作数据")
    parser.add_argument("--year", type=int, default=2026, help="复盘年份（默认 2026）")
    parser.add_argument("--roots", nargs="*", help="指定扫描的项目根目录列表")
    parser.add_argument("--current-only", action="store_true", help="仅扫描当前工作目录")
    args = parser.parse_args()

    cwd = Path.cwd().resolve()
    if args.current_only:
        roots = [cwd]
    elif args.roots:
        roots = [Path(r) for r in args.roots]
    else:
        # 默认扫描当前目录的父目录（同级所有项目），避免扫到整个 HOME
        parent = cwd.parent if cwd.parent != Path.home() else cwd
        roots = [parent]

    repos = discover_git_repos(roots)
    repo_reports: list[dict[str, Any]] = []
    for repo in repos:
        info = analyze_git_repo(repo, args.year)
        if info:
            repo_reports.append(info)

    repo_reports.sort(key=lambda x: x["commits"], reverse=True)

    total_commits = sum(r["commits"] for r in repo_reports)
    abandoned = [r["name"] for r in repo_reports if r["potentially_abandoned"]]

    result = {
        "year": args.year,
        "scan_mode": "current-only" if args.current_only else "cross-project",
        "scanned_roots": [str(r.expanduser().resolve()) for r in roots],
        "git_summary": {
            "active_repos_count": len(repo_reports),
            "total_commits_sampled": total_commits,
            "potentially_abandoned_repos": abandoned[:10],
            "top_repos": repo_reports[:12],
        },
        "ai_tools": {
            "claude_code": scan_claude_code(args.year),
            "codex": scan_codex_sessions(args.year),
            "antigravity": scan_antigravity_brain(args.year),
        },
    }

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
