#!/usr/bin/env python3
"""
Human% · 跨项目与多本地 AI Agent 年度轨迹轻量采集脚本（纯标准库、只读本地）

跨系统支持：macOS / Windows / Linux
支持自动穿透检测：
- 本地多项目 Git 仓库（无 Git 提交时自动降级为非 Git 文件夹修改活跃度统计）
- 多款本地 AI 工具：Claude Code、Codex、Antigravity、Cursor、Windsurf、Cline / Roo Code、OpenCode
- 自动汇总跨 Agent 使用占比（年度正宫 vs 深夜备胎）与高频口头禅/驯化词线索

安全边界：
- 仅读取 Git 提交元数据、文件修改时间戳与后缀、各 AI 工具的轻量会话计数/时间/少量开场标题。
- 不读取 .env、密钥文件或源码/文档正文，不联网、不上传任何数据。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sqlite3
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
    "Applications",
    "AppData",
}

SKIP_SUFFIXES = (
    ".app",
    ".framework",
    ".bundle",
    ".xcodeproj",
    ".xcworkspace",
    ".photoslibrary",
    ".pkg",
)


def is_skippable_dir(name: str) -> bool:
    return name in SKIP_DIRS or name.startswith(".") or name.lower().endswith(SKIP_SUFFIXES)


PHRASE_CANDIDATES = [
    "帮我", "修复", "重写", "重构", "不要", "不对", "再改", "检查", "优化",
    "为什么", "报错", "兜底", "太像", "直接", "整理", "精简", "别", "先看",
    "fix", "refactor", "revert", "wip", "hotfix", "bug", "debug", "cleanup",
]

TOOL_DISPLAY_NAMES = {
    "antigravity": "Antigravity",
    "codex": "Codex",
    "claude_code": "Claude Code",
    "cursor": "Cursor",
    "windsurf": "Windsurf",
    "cline_or_roo": "Cline / Roo",
    "opencode": "OpenCode",
}


def get_app_data_roots() -> list[Path]:
    """返回 macOS / Windows / Linux 下常见的桌面应用数据根目录。"""
    home = Path.home()
    roots: list[Path] = [
        home / "Library" / "Application Support",
        home / ".config",
    ]
    appdata = os.environ.get("APPDATA")
    if appdata:
        roots.append(Path(appdata))
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        roots.append(Path(local_appdata))
    return [r for r in roots if r.exists() and r.is_dir()]


def get_common_code_roots() -> list[Path]:
    home = Path.home().resolve()
    candidates = [
        home / "Desktop" / "Code",
        home / "Code",
        home / "code",
        home / "Projects",
        home / "projects",
        home / "workspace",
        home / "dev",
        home / "Documents" / "Code",
        home / "Desktop",
    ]
    roots: list[Path] = []
    seen: set[Path] = set()
    for p in candidates:
        if p.exists() and p.is_dir():
            rp = p.resolve()
            if rp not in seen:
                seen.add(rp)
                roots.append(rp)
    return roots


def get_default_scan_roots(cwd: Path) -> list[Path]:
    """智能决定默认扫描目录：优先当前项目父目录；若父目录为 HOME 则自动探测常见代码目录。"""
    home = Path.home().resolve()
    parent = cwd.parent
    if parent != home and parent != cwd:
        return [parent]

    roots = [cwd] + get_common_code_roots()
    seen: set[Path] = set()
    dedup: list[Path] = []
    for p in roots:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            dedup.append(rp)
    return dedup or [cwd]


def discover_home_top_level_repos(limit: int = 20) -> list[Path]:
    """轻量检查用户主目录一级子目录中的 Git 仓库（如 ~/local-rag），不递归遍历 HOME。"""
    home = Path.home().resolve()
    repos: list[Path] = []
    try:
        children = sorted(home.iterdir())
    except OSError:
        return repos
    for child in children:
        if is_skippable_dir(child.name):
            continue
        try:
            if child.is_dir() and (child / ".git").exists():
                repos.append(child.resolve())
                if len(repos) >= limit:
                    break
        except OSError:
            continue
    return repos


def discover_git_repos(roots: list[Path], max_depth: int = 3, limit: int = 50) -> list[Path]:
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
                dirs[:] = []
                continue

            if rel_depth >= max_depth:
                dirs[:] = []
                continue

            dirs[:] = [d for d in dirs if not is_skippable_dir(d)]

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
        "1000",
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
    all_messages: list[str] = []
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

        if msg and not msg.startswith("Merge "):
            all_messages.append(msg[:120])
            if len(sample_messages) < 4:
                sample_messages.append(msg[:80])

    total = len(lines)
    first_date = min(dates) if dates else ""
    last_date = max(dates) if dates else ""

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
        "_all_messages": all_messages,
        "_months": dict(months),
        "_late_night": late_night,
        "_fix_commits": fix_commits,
    }


def scan_non_git_folders(roots: list[Path], year: int, max_depth: int = 3, limit: int = 12) -> dict[str, Any]:
    """当用户无任何 Git 提交时（非程序员/写作者/设计师），只读统计各子文件夹的 2026 修改活跃度。"""
    folders: list[dict[str, Any]] = []
    year_end = datetime(year, 12, 31)

    for root in roots:
        root = root.expanduser().resolve()
        if not root.exists() or not root.is_dir():
            continue

        candidates = [p for p in sorted(root.iterdir()) if p.is_dir() and not is_skippable_dir(p.name)]
        if not candidates:
            candidates = [root]

        for folder in candidates[:40]:
            file_count = 0
            late_night = 0
            exts: Counter[str] = Counter()
            months: Counter[str] = Counter()
            dates: list[str] = []

            for cur_root, dirs, files in os.walk(folder):
                cur_p = Path(cur_root)
                rel_depth = len(cur_p.relative_to(folder).parts) if cur_p != folder else 0
                if rel_depth >= max_depth:
                    dirs[:] = []
                else:
                    dirs[:] = [d for d in dirs if not is_skippable_dir(d)]

                for fname in files:
                    if fname.startswith("."):
                        continue
                    fpath = cur_p / fname
                    try:
                        st = fpath.stat()
                    except OSError:
                        continue
                    mtime = datetime.fromtimestamp(st.st_mtime)
                    if mtime.year != year:
                        continue
                    file_count += 1
                    months[mtime.strftime("%Y-%m")] += 1
                    dates.append(mtime.strftime("%Y-%m-%d"))
                    if mtime.hour >= 23 or mtime.hour < 5:
                        late_night += 1
                    ext = fpath.suffix.lower() or "(no-ext)"
                    exts[ext] += 1
                    if file_count >= 1500:
                        break
                if file_count >= 1500:
                    break

            if file_count == 0:
                continue

            last_date = max(dates)
            potentially_paused = False
            try:
                if (year_end - datetime.strptime(last_date, "%Y-%m-%d")).days >= 90 and file_count >= 3:
                    potentially_paused = True
            except ValueError:
                pass

            folders.append({
                "name": folder.name,
                "modified_files": file_count,
                "first_modified": min(dates),
                "last_modified": last_date,
                "active_months": len(months),
                "late_night_ratio": round(late_night / file_count, 2),
                "top_extensions": [e for e, _ in exts.most_common(3)],
                "potentially_paused": potentially_paused,
            })

    folders.sort(key=lambda x: x["modified_files"], reverse=True)
    return {
        "active_folders_count": len(folders),
        "total_modified_files": sum(f["modified_files"] for f in folders),
        "potentially_paused_folders": [f["name"] for f in folders if f["potentially_paused"]][:10],
        "top_folders": folders[:limit],
    }


def extract_claude_first_prompt(sf: Path) -> str:
    try:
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
                    return text.replace("\n", " ")[:120]
    except OSError:
        pass
    return ""


def scan_claude_code(year: int) -> dict[str, Any]:
    base = Path.home() / ".claude" / "projects"
    if not base.exists():
        return {"detected": False}

    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0
    per_month_files: dict[str, list[Path]] = {}

    for sf in base.rglob("*.jsonl"):
        try:
            mtime = datetime.fromtimestamp(sf.stat().st_mtime)
        except OSError:
            continue
        if mtime.year != year:
            continue
        year_sessions += 1
        ym = mtime.strftime("%Y-%m")
        months[ym] += 1
        if mtime.hour >= 23 or mtime.hour < 5:
            late_night += 1
        bucket = per_month_files.setdefault(ym, [])
        if len(bucket) < 5:
            bucket.append(sf)

    sample_prompts: list[str] = []
    for ym in sorted(per_month_files.keys()):
        for sf in per_month_files[ym]:
            if len(sample_prompts) >= 16:
                break
            prompt = extract_claude_first_prompt(sf)
            if prompt:
                sample_prompts.append(f"[{ym}] {prompt}")

    return {
        "detected": year_sessions > 0,
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
        "late_night_ratio": round(late_night / year_sessions, 2) if year_sessions else 0.0,
        "sample_prompts": sample_prompts,
    }


def parse_iso_local(ts: str) -> datetime | None:
    raw = (ts or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        return dt.astimezone() if dt.tzinfo is not None else dt
    except ValueError:
        return None


def scan_codex_sessions(year: int) -> dict[str, Any]:
    codex_dir = Path.home() / ".codex"
    if not codex_dir.exists():
        return {"detected": False}

    # 优先读取 session_index.jsonl（覆盖归档与跨月完整记录，避免只看 sessions/ 漏掉历史月份）
    index_path = codex_dir / "session_index.jsonl"
    if index_path.is_file():
        by_id: dict[str, tuple[str, datetime]] = {}
        try:
            with index_path.open("r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    tid = str(obj.get("id") or "").strip()
                    name = str(obj.get("thread_name") or "").strip()
                    dt = parse_iso_local(str(obj.get("updated_at") or ""))
                    if not tid or dt is None:
                        continue
                    prev = by_id.get(tid)
                    if prev is None or dt >= prev[1]:
                        by_id[tid] = (name, dt)
        except OSError:
            by_id = {}

        year_sessions = 0
        months: Counter[str] = Counter()
        late_night = 0
        per_month_titles: dict[str, list[str]] = {}

        for _tid, (name, dt) in sorted(by_id.items(), key=lambda item: item[1][1]):
            if dt.year != year:
                continue
            low = name.lower()
            # 剔除 Codex 自动生成的 Guardian review 系统子会话，避免污染用户会话计数
            if low == "guardian review" or low.startswith("guardian review "):
                continue
            year_sessions += 1
            ym = dt.strftime("%Y-%m")
            months[ym] += 1
            if dt.hour >= 23 or dt.hour < 5:
                late_night += 1
            if name:
                clean = " ".join(name.split())[:70]
                bucket = per_month_titles.setdefault(ym, [])
                if len(bucket) < 5:
                    bucket.append(clean)

        if year_sessions > 0:
            sample_titles: list[str] = []
            for ym in sorted(per_month_titles.keys()):
                for title in per_month_titles[ym]:
                    if len(sample_titles) >= 24:
                        break
                    sample_titles.append(f"[{ym}] {title}")
            return {
                "detected": True,
                "source": "session_index",
                "year_sessions": year_sessions,
                "active_months": dict(sorted(months.items())),
                "late_night_sessions": late_night,
                "late_night_ratio": round(late_night / year_sessions, 2),
                "sample_titles": sample_titles,
            }

    # 兜底：若无 session_index.jsonl，则合并扫描 sessions/ 与 archived_sessions/
    scan_dirs = [d for d in (codex_dir / "sessions", codex_dir / "archived_sessions") if d.exists()]
    if not scan_dirs:
        return {"detected": False}

    year_sessions = 0
    months = Counter()
    late_night = 0

    for base in scan_dirs:
        for sf in base.rglob("*.jsonl"):
            try:
                mtime = datetime.fromtimestamp(sf.stat().st_mtime)
            except OSError:
                continue
            if mtime.year != year:
                continue
            year_sessions += 1
            months[mtime.strftime("%Y-%m")] += 1
            if mtime.hour >= 23 or mtime.hour < 5:
                late_night += 1

    return {
        "detected": year_sessions > 0,
        "source": "sessions_dir",
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
        "late_night_ratio": round(late_night / year_sessions, 2) if year_sessions else 0.0,
    }


def scan_antigravity_brain(year: int) -> dict[str, Any]:
    base = Path.home() / ".gemini" / "antigravity" / "brain"
    if not base.exists():
        return {"detected": False}

    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0
    per_month_dirs: dict[str, list[Path]] = {}

    for d in base.iterdir():
        if not d.is_dir():
            continue
        try:
            mtime = datetime.fromtimestamp(d.stat().st_mtime)
        except OSError:
            continue
        if mtime.year != year:
            continue
        year_sessions += 1
        ym = mtime.strftime("%Y-%m")
        months[ym] += 1
        if mtime.hour >= 23 or mtime.hour < 5:
            late_night += 1
        per_month_dirs.setdefault(ym, []).append(d)

    artifact_titles: list[str] = []
    for ym in sorted(per_month_dirs.keys()):
        month_hits = 0
        for d in per_month_dirs[ym]:
            if len(artifact_titles) >= 12 or month_hits >= 4:
                break
            try:
                for md in sorted(d.glob("*.md"))[:2]:
                    first_line = md.read_text(encoding="utf-8", errors="ignore").splitlines()[:1]
                    if first_line:
                        title = first_line[0].lstrip("# ").strip()[:80]
                        if title:
                            artifact_titles.append(f"[{ym}] {title}")
                            month_hits += 1
                            break
            except OSError:
                continue

    return {
        "detected": year_sessions > 0,
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
        "late_night_ratio": round(late_night / year_sessions, 2) if year_sessions else 0.0,
        "sample_artifact_titles": artifact_titles,
    }


def scan_vscode_family_ai(app_name: str, year: int) -> dict[str, Any]:
    """跨平台（macOS / Windows / Linux）只读探测 Cursor / Windsurf 的工作区会话索引。"""
    bases = [
        root / app_name / "User" / "workspaceStorage"
        for root in get_app_data_roots()
        if (root / app_name / "User" / "workspaceStorage").is_dir()
    ]
    if not bases:
        return {"detected": False}

    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0
    sample_titles: list[str] = []

    for base in bases:
        for db_path in base.glob("*/state.vscdb"):
            try:
                conn = sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True, timeout=1.0)
                cur = conn.cursor()
                cur.execute("SELECT value FROM ItemTable WHERE key IN ('composer.composerData', 'workbench.panel.aichat.view.aichat.chatdata')")
                rows = cur.fetchall()
                conn.close()
            except Exception:
                continue

            for (raw_val,) in rows:
                if not raw_val:
                    continue
                try:
                    data = json.loads(raw_val)
                except Exception:
                    continue
                items = data.get("allComposers") or data.get("tabs") or []
                if not isinstance(items, list):
                    continue
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    ts = item.get("lastUpdatedAt") or item.get("createdAt") or item.get("timestamp")
                    if not isinstance(ts, (int, float)):
                        continue
                    sec = ts / 1000.0 if ts > 1e12 else float(ts)
                    try:
                        dt = datetime.fromtimestamp(sec)
                    except (ValueError, OSError):
                        continue
                    if dt.year != year:
                        continue
                    year_sessions += 1
                    months[dt.strftime("%Y-%m")] += 1
                    if dt.hour >= 23 or dt.hour < 5:
                        late_night += 1
                    title = str(item.get("name") or item.get("chatTitle") or "").strip()
                    if title and len(sample_titles) < 12:
                        sample_titles.append(f"[{dt.strftime('%Y-%m')}] {title[:80]}")

    return {
        "detected": year_sessions > 0,
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
        "late_night_ratio": round(late_night / year_sessions, 2) if year_sessions else 0.0,
        "sample_titles": sample_titles,
    }


def scan_cline_family(year: int) -> dict[str, Any]:
    """跨平台（macOS / Windows / Linux）只读探测 VS Code / Cursor 中的 Cline 与 Roo Code 任务目录。"""
    ext_ids = ["saoudrizwan.claude-dev", "rooveterinaryinc.roo-cline"]
    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0

    for root in get_app_data_roots():
        for app_name in ("Code", "Cursor", "Windsurf"):
            gstore = root / app_name / "User" / "globalStorage"
            if not gstore.is_dir():
                continue
            for ext_id in ext_ids:
                tasks_dir = gstore / ext_id / "tasks"
                if not tasks_dir.is_dir():
                    continue
                for task_dir in tasks_dir.iterdir():
                    if not task_dir.is_dir():
                        continue
                    try:
                        mtime = datetime.fromtimestamp(task_dir.stat().st_mtime)
                    except OSError:
                        continue
                    if mtime.year != year:
                        continue
                    year_sessions += 1
                    months[mtime.strftime("%Y-%m")] += 1
                    if mtime.hour >= 23 or mtime.hour < 5:
                        late_night += 1

    return {
        "detected": year_sessions > 0,
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
        "late_night_ratio": round(late_night / year_sessions, 2) if year_sessions else 0.0,
    }


def scan_opencode(year: int) -> dict[str, Any]:
    candidates = [
        Path.home() / ".local" / "share" / "opencode" / "storage" / "session",
        Path.home() / ".opencode" / "sessions",
    ]
    for root in get_app_data_roots():
        candidates.append(root / "opencode" / "storage" / "session")
    base = next((p for p in candidates if p.exists() and p.is_dir()), None)
    if not base:
        return {"detected": False}

    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0
    for sf in base.rglob("*.json"):
        try:
            mtime = datetime.fromtimestamp(sf.stat().st_mtime)
        except OSError:
            continue
        if mtime.year != year:
            continue
        year_sessions += 1
        months[mtime.strftime("%Y-%m")] += 1
        if mtime.hour >= 23 or mtime.hour < 5:
            late_night += 1

    return {
        "detected": year_sessions > 0,
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
        "late_night_ratio": round(late_night / year_sessions, 2) if year_sessions else 0.0,
    }


def build_loyalty_summary(ai_tools: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """汇总各本地 AI Agent 的 2026 会话占比，识别「年度正宫」与「深夜备胎」。"""
    entries: list[dict[str, Any]] = []
    for tool_name, info in ai_tools.items():
        if not isinstance(info, dict) or not info.get("detected"):
            continue
        count = int(info.get("year_sessions") or 0)
        night = int(info.get("late_night_sessions") or 0)
        if count > 0:
            entries.append({
                "tool": tool_name,
                "sessions": count,
                "late_night_sessions": night,
                "late_night_ratio": round(night / count, 2),
            })

    entries.sort(key=lambda x: x["sessions"], reverse=True)
    total = sum(e["sessions"] for e in entries)
    if total == 0:
        return {"tools_used_count": 0, "total_sessions": 0, "share_by_tool": []}

    shares = [
        {
            "tool": e["tool"],
            "sessions": e["sessions"],
            "share_pct": round(e["sessions"] * 100.0 / total, 1),
            "late_night_sessions": e["late_night_sessions"],
            "late_night_ratio": e["late_night_ratio"],
        }
        for e in entries
    ]
    n_tools = len(shares)
    top = shares[0]

    # 识别深夜备胎：优先找除正宫外深夜占比最高、且至少有 2 次深夜会话的工具；否则取全平台深夜占比最高者
    others_night = [s for s in shares[1:] if s["late_night_sessions"] >= 2]
    night_candidate = (
        max(others_night, key=lambda x: (x["late_night_ratio"], x["late_night_sessions"]))
        if others_night
        else max(shares, key=lambda x: (x["late_night_ratio"], x["late_night_sessions"]))
    )

    if n_tools == 1:
        verdict = "纯爱专一（全年死磕同一家）"
    elif n_tools == 2 and top["share_pct"] >= 80:
        verdict = "偶尔偷腥（主副分明）"
    elif n_tools == 2:
        verdict = "双线并行（端水大师）"
    elif top["share_pct"] >= 60:
        verdict = f"主宠分明 · 脚踏 {n_tools} 只船"
    else:
        verdict = f"顶级 AI 海王（{n_tools} 家反复横跳，哪家有额度找哪家）"

    return {
        "tools_used_count": n_tools,
        "total_sessions": total,
        "main_tool": top["tool"],
        "main_tool_share_pct": top["share_pct"],
        "night_owl_tool": night_candidate["tool"] if night_candidate["late_night_sessions"] > 0 else "",
        "night_owl_ratio": night_candidate["late_night_ratio"] if night_candidate["late_night_sessions"] > 0 else 0.0,
        "loyalty_verdict": verdict,
        "share_by_tool": shares,
    }


def extract_top_phrases(repo_reports: list[dict[str, Any]], ai_tools: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """从抽样提示词与提交信息中统计高频口头禅 / 驯化词，供思维链与画像引用。"""
    corpus: list[str] = []
    for r in repo_reports:
        corpus.extend(r.get("_all_messages") or [])
    for info in ai_tools.values():
        for field in ("sample_prompts", "sample_titles", "sample_artifact_titles"):
            vals = info.get(field)
            if isinstance(vals, list):
                corpus.extend(str(v) for v in vals)

    if not corpus:
        return []

    counts: Counter[str] = Counter()
    for text in corpus:
        low = text.lower()
        for phrase in PHRASE_CANDIDATES:
            if phrase.isascii():
                if re.search(rf"\b{re.escape(phrase)}\b", low):
                    counts[phrase] += 1
            else:
                if phrase in text:
                    counts[phrase] += 1

    return [{"phrase": p, "hits": c} for p, c in counts.most_common(6) if c >= 2]


def build_axis_signals(
    repo_reports: list[dict[str, Any]],
    ai_tools: dict[str, dict[str, Any]],
    folder_fallback: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """程序化计算 R/P 与 B/S 的客观参考基准，减少模型心算偏差与跨 Agent 漂移。"""
    total_commits = sum(int(r.get("commits") or 0) for r in repo_reports)
    total_fix = sum(int(r.get("_fix_commits") or 0) for r in repo_reports)
    weighted_fix_ratio = round(total_fix / total_commits, 2) if total_commits > 0 else None

    if weighted_fix_ratio is None:
        rp_signal = "need_context"
    elif weighted_fix_ratio >= 0.30:
        rp_signal = "R"
    elif weighted_fix_ratio <= 0.22:
        rp_signal = "P"
    else:
        rp_signal = "borderline"

    # 综合深夜占比（Git 提交 + AI 会话；无 Git 时合并非 Git 文件夹活跃度）
    night_num = sum(int(r.get("_late_night") or 0) for r in repo_reports)
    night_den = total_commits
    for info in ai_tools.values():
        if isinstance(info, dict) and info.get("detected"):
            night_num += int(info.get("late_night_sessions") or 0)
            night_den += int(info.get("year_sessions") or 0)
    if total_commits == 0 and isinstance(folder_fallback, dict):
        for f in folder_fallback.get("top_folders") or []:
            cnt = int(f.get("modified_files") or 0)
            night_num += int(round(cnt * float(f.get("late_night_ratio") or 0.0)))
            night_den += cnt
    overall_late_night_ratio = round(night_num / night_den, 2) if night_den > 0 else 0.0

    # 聚合活跃月份波动系数 CV（仅看 >0 的活跃月份，防“年底才装某工具”误判）
    monthly_totals: Counter[str] = Counter()
    for r in repo_reports:
        for ym, c in (r.get("_months") or {}).items():
            monthly_totals[ym] += int(c)
    for info in ai_tools.values():
        if isinstance(info, dict) and info.get("detected"):
            for ym, c in (info.get("active_months") or {}).items():
                monthly_totals[ym] += int(c)

    active_vals = [v for v in monthly_totals.values() if v > 0]
    active_month_count = len(active_vals)
    active_month_cv = 0.0
    if active_month_count >= 2:
        mean = sum(active_vals) / active_month_count
        if mean > 0:
            var = sum((v - mean) ** 2 for v in active_vals) / active_month_count
            active_month_cv = round(math.sqrt(var) / mean, 2)

    if overall_late_night_ratio >= 0.30 or (active_month_count >= 3 and active_month_cv >= 0.85):
        bs_signal = "B"
    elif overall_late_night_ratio < 0.25 and active_month_count >= 3 and active_month_cv < 0.65:
        bs_signal = "S"
    else:
        bs_signal = "borderline"

    return {
        "weighted_fix_ratio": weighted_fix_ratio,
        "rp_signal": rp_signal,
        "overall_late_night_ratio": overall_late_night_ratio,
        "active_month_count": active_month_count,
        "active_month_cv": active_month_cv,
        "bs_signal": bs_signal,
    }


def build_report_defaults(
    clean_repos: list[dict[str, Any]],
    total_commits: int,
    loyalty: dict[str, Any],
    top_phrases: list[dict[str, Any]],
    axis_signals: dict[str, Any],
    folder_fallback: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """程序化预生成 100% 精准的 stats / fun_facts / third_metric，render_report.py 可直接消费。"""
    total_sessions = int(loyalty.get("total_sessions") or 0)
    night_pct = int(round(float(axis_signals.get("overall_late_night_ratio") or 0.0) * 100))

    stats: list[dict[str, str]] = []
    third_metric: dict[str, str] | None = None

    if len(clean_repos) > 0:
        stats.append({"label": "活跃项目", "value": f"{len(clean_repos)} 个"})
        stats.append({"label": "年度提交", "value": f"{total_commits} 次"})
        stats.append({"label": "深夜占比", "value": f"{night_pct}%"})
        if total_sessions > 0:
            stats.append({"label": "AI 会话", "value": f"{total_sessions} 场"})
        third_metric = {"label": "年度提交", "value": f"{total_commits} 次"}
    elif isinstance(folder_fallback, dict) and int(folder_fallback.get("active_folders_count") or 0) > 0:
        f_cnt = int(folder_fallback.get("active_folders_count") or 0)
        m_cnt = int(folder_fallback.get("total_modified_files") or 0)
        stats.append({"label": "活跃目录", "value": f"{f_cnt} 个"})
        stats.append({"label": "修改文件", "value": f"{m_cnt} 个"})
        stats.append({"label": "深夜占比", "value": f"{night_pct}%"})
        if total_sessions > 0:
            stats.append({"label": "AI 会话", "value": f"{total_sessions} 场"})
        third_metric = {"label": "AI 会话", "value": f"{total_sessions} 场"} if total_sessions > 0 else {"label": "修改文件", "value": f"{m_cnt} 个"}
    elif total_sessions > 0:
        stats.append({"label": "AI 工具", "value": f"{int(loyalty.get('tools_used_count') or 1)} 款"})
        stats.append({"label": "AI 会话", "value": f"{total_sessions} 场"})
        stats.append({"label": "活跃月份", "value": f"{int(axis_signals.get('active_month_count') or 1)} 个月"})
        stats.append({"label": "深夜占比", "value": f"{night_pct}%"})
        third_metric = {"label": "AI 会话", "value": f"{total_sessions} 场"}

    fun_facts: list[dict[str, str]] = []
    tools_cnt = int(loyalty.get("tools_used_count") or 0)
    main_tool = str(loyalty.get("main_tool") or "")
    if tools_cnt >= 2 and main_tool:
        main_label = TOOL_DISPLAY_NAMES.get(main_tool, main_tool)
        main_pct = loyalty.get("main_tool_share_pct", 0)
        night_tool = str(loyalty.get("night_owl_tool") or "")
        night_ratio_pct = int(round(float(loyalty.get("night_owl_ratio") or 0.0) * 100))
        if night_tool and night_tool != main_tool and night_ratio_pct > 0:
            night_label = TOOL_DISPLAY_NAMES.get(night_tool, night_tool)
            val = f"正宫 **{main_label}**（{main_pct}%）· 深夜最常找 **{night_label}**（深夜占比 {night_ratio_pct}%）"
        else:
            val = f"正宫 **{main_label}**（{main_pct}%）· {loyalty.get('loyalty_verdict', '')}"
        fun_facts.append({"label": "年度正宫 vs 深夜备胎", "value": val})

    if top_phrases:
        words = [str(item["phrase"]) for item in top_phrases[:3] if item.get("phrase")]
        if words:
            joined = "".join(f"「{w}」" for w in words)
            fun_facts.append({"label": "高频驯化口头禅", "value": f"{joined}——今年反复用来指挥 AI 的高频词"})

    return {
        "stats": stats[:4],
        "fun_facts": fun_facts[:2],
        "third_metric": third_metric,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="采集 2026 年度跨项目与多本地 AI Agent 轻量协作数据")
    parser.add_argument("--year", type=int, default=2026, help="复盘年份（默认 2026）")
    parser.add_argument("--roots", nargs="*", help="指定扫描的项目根目录列表")
    parser.add_argument("--current-only", action="store_true", help="仅扫描当前工作目录")
    parser.add_argument("--out", default=None, help="可选：同时将采集结果 JSON 保存到文件供 render_report.py --collected 直接读取")
    args = parser.parse_args()

    cwd = Path.cwd().resolve()
    if args.current_only:
        roots = [cwd]
    elif args.roots:
        roots = [Path(r) for r in args.roots]
    else:
        roots = get_default_scan_roots(cwd)

    repos = discover_git_repos(roots)
    # 若在空目录或孤立沙盒（如 Codex 工作区）下默认父目录仓库极少，自动补扫常见代码目录去重合并
    if not args.current_only and not args.roots:
        if len(repos) < 2:
            extra_roots = [r for r in get_common_code_roots() if r not in roots]
            if extra_roots:
                roots = roots + extra_roots
                repos = discover_git_repos(roots)
        seen_repos = set(repos)
        for hr in discover_home_top_level_repos():
            if hr not in seen_repos:
                seen_repos.add(hr)
                repos.append(hr)

    repo_reports: list[dict[str, Any]] = []
    for repo in repos:
        info = analyze_git_repo(repo, args.year)
        if info:
            repo_reports.append(info)

    repo_reports.sort(key=lambda x: x["commits"], reverse=True)

    ai_tools = {
        "claude_code": scan_claude_code(args.year),
        "codex": scan_codex_sessions(args.year),
        "antigravity": scan_antigravity_brain(args.year),
        "cursor": scan_vscode_family_ai("Cursor", args.year),
        "windsurf": scan_vscode_family_ai("Windsurf", args.year),
        "cline_or_roo": scan_cline_family(args.year),
        "opencode": scan_opencode(args.year),
    }
    detected_ai_tools = {k: v for k, v in ai_tools.items() if v.get("detected")}

    top_phrases = extract_top_phrases(repo_reports, detected_ai_tools)

    # 移除内部临时字段，保持输出干净
    clean_repos = [{k: v for k, v in r.items() if not k.startswith("_")} for r in repo_reports]
    total_commits = sum(r["commits"] for r in clean_repos)
    abandoned = [r["name"] for r in clean_repos if r["potentially_abandoned"]]
    loyalty = build_loyalty_summary(detected_ai_tools)
    folder_fallback = scan_non_git_folders(roots, args.year) if len(clean_repos) == 0 else None
    axis_signals = build_axis_signals(repo_reports, detected_ai_tools, folder_fallback)
    report_defaults = build_report_defaults(clean_repos, total_commits, loyalty, top_phrases, axis_signals, folder_fallback)

    result: dict[str, Any] = {
        "year": args.year,
        "scan_mode": "current-only" if args.current_only else "cross-project",
        "scanned_roots": [str(r.expanduser().resolve()) for r in roots],
        "git_summary": {
            "active_repos_count": len(clean_repos),
            "total_commits_sampled": total_commits,
            "potentially_abandoned_repos": abandoned[:10],
            "top_repos": clean_repos[:12],
        },
        "ai_loyalty_summary": loyalty,
        "axis_signals": axis_signals,
        "report_defaults": report_defaults,
        "top_phrases": top_phrases,
        "ai_tools": detected_ai_tools,
    }

    if folder_fallback is not None:
        result["folder_fallback_summary"] = folder_fallback

    out_json = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(out_json + "\n", encoding="utf-8")

    print(out_json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
