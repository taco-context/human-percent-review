#!/usr/bin/env python3
"""
Human% · 跨项目与多本地 AI Agent 年度轨迹轻量采集脚本（纯标准库、只读本地）

支持自动穿透检测：
- 本地多项目 Git 仓库（无 Git 提交时自动降级为非 Git 文件夹修改活跃度统计）
- 多款本地 AI 工具：Claude Code、Codex、Antigravity、Cursor、Windsurf、Cline / Roo Code、OpenCode、Gemini CLI
- 自动汇总跨 Agent 使用占比（ai_loyalty_summary），用于识别专一度 / 多平台横跳模式

安全边界：
- 仅读取 Git 提交元数据、文件修改时间戳与后缀、各 AI 工具的轻量会话计数/时间/少量开场标题。
- 不读取 .env、密钥文件或源码/文档正文，不联网、不上传任何数据。
"""

from __future__ import annotations

import argparse
import json
import os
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
}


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


def scan_non_git_folders(roots: list[Path], year: int, max_depth: int = 3, limit: int = 12) -> dict[str, Any]:
    """当用户无任何 Git 提交时（非程序员/写作者/设计师），只读统计各子文件夹的 2026 修改活跃度。"""
    folders: list[dict[str, Any]] = []
    year_end = datetime(year, 12, 31)

    for root in roots:
        root = root.expanduser().resolve()
        if not root.exists() or not root.is_dir():
            continue

        candidates = [p for p in sorted(root.iterdir()) if p.is_dir() and p.name not in SKIP_DIRS and not p.name.startswith(".")]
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
                    dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]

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
                    return text.replace("\n", " ")[:100]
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
        if len(bucket) < 3:
            bucket.append(sf)

    sample_prompts: list[str] = []
    for ym in sorted(per_month_files.keys()):
        for sf in per_month_files[ym]:
            if len(sample_prompts) >= 12:
                break
            prompt = extract_claude_first_prompt(sf)
            if prompt:
                sample_prompts.append(f"[{ym}] {prompt}")

    return {
        "detected": year_sessions > 0,
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
        "sample_prompts": sample_prompts,
    }


def scan_codex_sessions(year: int) -> dict[str, Any]:
    base = Path.home() / ".codex" / "sessions"
    if not base.exists():
        return {"detected": False}

    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0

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
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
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
        bucket = per_month_dirs.setdefault(ym, [])
        if len(bucket) < 3:
            bucket.append(d)

    artifact_titles: list[str] = []
    for ym in sorted(per_month_dirs.keys()):
        for d in per_month_dirs[ym]:
            if len(artifact_titles) >= 12:
                break
            try:
                for md in sorted(d.glob("*.md"))[:2]:
                    first_line = md.read_text(encoding="utf-8", errors="ignore").splitlines()[:1]
                    if first_line:
                        title = first_line[0].lstrip("# ").strip()[:80]
                        if title:
                            artifact_titles.append(f"[{ym}] {title}")
                            break
            except OSError:
                continue

    return {
        "detected": year_sessions > 0,
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
        "sample_artifact_titles": artifact_titles,
    }


def scan_vscode_family_ai(app_name: str, year: int) -> dict[str, Any]:
    """只读探测 Cursor / Windsurf 的本地工作区会话索引（优先读 composer.composerData）。"""
    roots = [
        Path.home() / "Library" / "Application Support" / app_name / "User" / "workspaceStorage",
        Path.home() / ".config" / app_name / "User" / "workspaceStorage",
    ]
    base = next((p for p in roots if p.exists() and p.is_dir()), None)
    if not base:
        return {"detected": False}

    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0
    sample_titles: list[str] = []

    for db_path in base.glob("*/state.vscdb"):
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=1.0)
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
                # 兼容毫秒/秒时间戳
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
                if title and len(sample_titles) < 10:
                    sample_titles.append(f"[{dt.strftime('%Y-%m')}] {title[:80]}")

    return {
        "detected": year_sessions > 0,
        "year_sessions": year_sessions,
        "active_months": dict(sorted(months.items())),
        "late_night_sessions": late_night,
        "sample_titles": sample_titles,
    }


def scan_cline_family(year: int) -> dict[str, Any]:
    """只读探测 VS Code / Cursor 中的 Cline 与 Roo Code 任务目录。"""
    ext_ids = ["saoudrizwan.claude-dev", "rooveterinaryinc.roo-cline"]
    app_dirs = [
        Path.home() / "Library" / "Application Support" / "Code" / "User" / "globalStorage",
        Path.home() / "Library" / "Application Support" / "Cursor" / "User" / "globalStorage",
        Path.home() / ".config" / "Code" / "User" / "globalStorage",
        Path.home() / ".config" / "Cursor" / "User" / "globalStorage",
    ]
    year_sessions = 0
    months: Counter[str] = Counter()
    late_night = 0

    for app_dir in app_dirs:
        for ext_id in ext_ids:
            tasks_dir = app_dir / ext_id / "tasks"
            if not tasks_dir.exists():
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
    }


def scan_opencode(year: int) -> dict[str, Any]:
    candidates = [
        Path.home() / ".local" / "share" / "opencode" / "storage" / "session",
        Path.home() / ".opencode" / "sessions",
    ]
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
    }


def build_loyalty_summary(ai_tools: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """汇总各本地 AI Agent 的 2026 会话占比，用于判断专一度 / 多平台海王模式。"""
    entries: list[tuple[str, int]] = []
    for tool_name, info in ai_tools.items():
        if not isinstance(info, dict) or not info.get("detected"):
            continue
        count = int(info.get("year_sessions") or info.get("year_conversations") or 0)
        if count > 0:
            entries.append((tool_name, count))

    entries.sort(key=lambda x: x[1], reverse=True)
    total = sum(c for _, c in entries)
    if total == 0:
        return {"tools_used_count": 0, "total_sessions": 0, "share_by_tool": []}

    shares = [
        {"tool": name, "sessions": cnt, "share_pct": round(cnt * 100.0 / total, 1)}
        for name, cnt in entries
    ]
    n_tools = len(shares)
    top = shares[0]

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
        "top_tool": top["tool"],
        "top_tool_share_pct": top["share_pct"],
        "loyalty_verdict": verdict,
        "share_by_tool": shares,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="采集 2026 年度跨项目与多本地 AI Agent 轻量协作数据")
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

    ai_tools = {
        "claude_code": scan_claude_code(args.year),
        "codex": scan_codex_sessions(args.year),
        "antigravity": scan_antigravity_brain(args.year),
        "cursor": scan_vscode_family_ai("Cursor", args.year),
        "windsurf": scan_vscode_family_ai("Windsurf", args.year),
        "cline_or_roo": scan_cline_family(args.year),
        "opencode": scan_opencode(args.year),
    }
    # 仅保留真正检测到的工具，保持输出紧凑干净
    detected_ai_tools = {k: v for k, v in ai_tools.items() if v.get("detected")}

    result: dict[str, Any] = {
        "year": args.year,
        "scan_mode": "current-only" if args.current_only else "cross-project",
        "scanned_roots": [str(r.expanduser().resolve()) for r in roots],
        "git_summary": {
            "active_repos_count": len(repo_reports),
            "total_commits_sampled": total_commits,
            "potentially_abandoned_repos": abandoned[:10],
            "top_repos": repo_reports[:12],
        },
        "ai_loyalty_summary": build_loyalty_summary(detected_ai_tools),
        "ai_tools": detected_ai_tools,
    }

    if len(repo_reports) == 0:
        result["folder_fallback_summary"] = scan_non_git_folders(roots, args.year)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
