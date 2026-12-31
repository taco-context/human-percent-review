"""Human% v2. Local rule-based activity index. No project or Git inputs."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from fractions import Fraction
import hashlib
import json
from pathlib import Path

if __package__:
    from .history_io import open_history
    from .intent_rules import PROFILES, classify, normalize
else:
    from history_io import open_history
    from intent_rules import PROFILES, classify, normalize

# Fixed evidence profiles, not estimates of the percentage of text authored.
# Original contribution, direction, hands-on editing, independent judgment.
WEIGHTS = (35, 30, 25, 10)


def rounded(value):
    return int(value + Fraction(1, 2))


def summarize(sessions):
    """Each session has one vote. Saturate month weight at ten sessions."""
    monthly = defaultdict(list)
    tools, evidence = Counter(), Counter()
    for tool, month, counts in sessions:
        if not counts:
            continue
        size = sum(counts.values())
        axes = [Fraction(sum(PROFILES[k][i] * n for k, n in counts.items()), size)
                for i in range(4)]
        monthly[month].append(axes)
        tools[tool] += 1
        evidence.update(counts)
    n = sum(tools.values())
    level = "高" if n >= 100 else "中" if n >= 30 else "低" if n >= 10 else "不足"
    weights = {m: min(len(rows), 10) for m, rows in monthly.items()}
    dimensions = {}
    pct = None
    if n:
        averages = [sum(sum(row[i] for row in rows) * weights[m] / len(rows)
                        for m, rows in monthly.items()) / sum(weights.values()) for i in range(4)]
        dimensions = dict(zip(("原创线索", "创作主导", "亲自改写", "独立判断"), map(rounded, averages)))
        if n >= 10:
            pct = max(5, min(95, rounded(sum(w * v for w, v in zip(WEIGHTS, averages)) / 100)))
    return dict(version=2, basis="user_turns", human_pct=pct, effective_sessions=n,
                sample_level=level, dimensions=dimensions, by_tool=dict(tools),
                by_month={m: len(monthly[m]) for m in sorted(monthly)}, evidence=dict(evidence))


def as_date(value):
    try:
        if isinstance(value, (float, int)):
            return datetime.fromtimestamp(value / 1000 if value > 1e11 else value)
        if isinstance(value, str):
            # Python 3.9 only accepts 3 or 6 digits after the decimal point.
            raw = value.strip().replace("Z", "+00:00")
            if "." in raw:
                head, tail = raw.split(".", 1)
                digits = tail[:len(tail) - len(tail.lstrip("0123456789"))]
                if digits:
                    raw = head + "." + digits[:6].ljust(6, "0") + tail[len(digits):]
            dt = datetime.fromisoformat(raw)
            return dt.astimezone() if dt.tzinfo else dt
    except (ValueError, OverflowError, OSError):
        pass
    return None


def records(path):
    """Stream JSONL, skipping oversized embedded blobs and broken records."""
    try:
        with open_history(path) as f:
            if path.suffix == ".json":
                if path.stat().st_size <= 16 * 1024 * 1024:
                    rows = json.load(f)
                    if isinstance(rows, list):
                        yield from (row for row in rows if isinstance(row, dict))
                return
            limit = 1024 * 1024
            while True:
                line = f.readline(limit)
                if not line:
                    break
                if len(line) == limit:
                    while line and not line.endswith(b"\n"):
                        line = f.readline(limit)
                    continue
                if b'user' not in line and b'session_meta' not in line and b'USER_INPUT' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(obj, dict):
                    yield obj
    except (ValueError, RecursionError):
        return


def user_text(tool, obj):
    if obj.get("isMeta") or obj.get("isSidechain") or obj.get("isCompactSummary"):
        return ""
    if tool == "antigravity":
        if obj.get("type") != "USER_INPUT" or obj.get("source") != "USER_EXPLICIT":
            return ""
        content = obj.get("content")
        if not isinstance(content, str):
            return ""
        # Only the request belongs to the user. The rest is IDE context and settings.
        return content.partition("<USER_REQUEST>")[2].partition("</USER_REQUEST>")[0].partition("<ADDITIONAL_METADATA>")[0].strip()
    if tool == "cline_or_roo":
        if obj.get("type") == "say" and obj.get("say") in ("task", "user_feedback"):
            return obj.get("text")
        return ""
    if tool == "codex":
        msg = obj.get("payload")
        if not isinstance(msg, dict):
            return ""
        if obj.get("type") == "event_msg" and msg.get("type") == "user_message":
            return msg.get("message")
        if obj.get("type") != "response_item" or msg.get("type") != "message":
            return ""
    else:
        msg = obj.get("message", obj)
    if not isinstance(msg, dict) or msg.get("role", obj.get("role", obj.get("type"))) != "user":
        return ""
    content = msg.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(part["text"] for part in content if isinstance(part, dict)
                         and part.get("type") in ("text", "input_text") and isinstance(part.get("text"), str))
    return ""


def history_paths(folder):
    for path in sorted(folder.rglob("*.jsonl*")):
        if path.name.endswith((".jsonl", ".jsonl.zst")) and not (
                "subagents" in path.parts or path.name.startswith("agent-")):
            yield path


def sources(home, app_roots):
    for tool, folder in (("claude_code", ".claude/projects"), ("codex", ".codex/sessions"),
                         ("codex", ".codex/archived_sessions"), ("cursor", ".cursor/projects")):
        for path in history_paths(home / folder):
            if tool == "cursor" and "agent-transcripts" not in path.parts:
                continue
            yield tool, path
    brain = home / ".gemini/antigravity/brain"
    for path in sorted(brain.glob("*/.system_generated/logs/transcript.jsonl")):
        yield "antigravity", path
    for root in sorted(set(app_roots)):
        for app in ("Code", "Cursor", "Windsurf"):
            base = root / app / "User/globalStorage"
            for ext in ("saoudrizwan.claude-dev", "rooveterinaryinc.roo-cline"):
                for path in sorted((base / ext / "tasks").glob("*/ui_messages.json")):
                    yield "cline_or_roo", path


def score_history(year, app_roots, *, activity=None, usage=None, phrases=()):
    # Reuse transcript dates for activity counts without exporting IDs or paths.
    # Session metadata is kept separately and never used to assign scores.
    sessions = {}
    phrase_hits = {}
    failed = Counter()
    compressed = 0
    for tool, path in sources(Path.home(), app_roots):
        try:
            fallback = datetime.fromtimestamp(path.stat().st_mtime)
        except (OSError, ValueError, OverflowError):
            continue
        sid = path.parent.name if tool == "cline_or_roo" else path.name.removesuffix(".zst").removesuffix(".jsonl")
        if tool == "antigravity":
            sid = path.parents[2].name
        turns = {}
        active_days, nights = set(), set()
        hits = {}
        first = None
        try:
            for obj in records(path):
                if tool == "codex" and obj.get("type") == "session_meta":
                    meta = obj.get("payload")
                    if isinstance(meta, dict):
                        if "subagent" in str(meta.get("source", "")).lower():
                            turns.clear()
                            break
                        sid = str(meta.get("id") or sid)
                    continue
                raw = user_text(tool, obj)
                if not isinstance(raw, str) or not raw:
                    continue
                ts = obj.get("timestamp", obj.get("ts", obj.get("created_at")))
                dt = as_date(ts) if ts is not None else fallback
                if dt is None or dt.year != year:
                    continue
                if tool == "claude_code" and obj.get("sessionId"):
                    sid = str(obj["sessionId"])
                text = normalize(raw)
                if not text:
                    continue
                if ts is not None:
                    active_days.add(dt.date())
                    if dt.hour >= 23 or dt.hour < 5:
                        nights.add(dt.date())
                if first is None or dt.timestamp() < first.timestamp():
                    first = dt
                key = hashlib.sha256(text.encode()).digest()
                if key not in turns:
                    turns[key] = (dt.month, classify(text))
                    if phrases:
                        hits[key] = [word for word in phrases if word in text]
                elif dt.month < turns[key][0]:
                    turns[key] = (dt.month, turns[key][1])
        except OSError:
            failed["zst" if path.suffix == ".zst" else "plain"] += 1
            continue
        if path.suffix == ".zst":
            compressed += 1
        if turns:
            if hits:
                phrase_hits.setdefault((tool, sid), {}).update(hits)
            if usage is not None:
                days, late = usage.setdefault(tool, (set(), set()))
                days.update(active_days)
                late.update(nights)
            if activity is not None:
                group = activity.setdefault(tool, {})
                if sid not in group or first.timestamp() < group[sid][0].timestamp():
                    group[sid] = (first, path)
            session = sessions.setdefault((tool, sid), {})
            for key, match in turns.items():
                if key not in session or match[0] < session[key][0]:
                    session[key] = match
    usable = []
    for (tool, _), turns in sessions.items():
        matches = [(month, label) for month, label in turns.values() if label]
        if matches:
            usable.append((tool, min(m for m, _ in matches), Counter(label for _, label in matches)))
    result = summarize(usable)
    if phrases:
        counts = Counter(word for group in phrase_hits.values() for words in group.values() for word in words)
        result["top_phrases"] = [{"phrase": word, "hits": n} for word, n in counts.most_common(6) if n >= 2]
    result.update(ruleset="2.1", text_sessions=len(sessions),
                  text_turns=sum(map(len, sessions.values())),
                  matched_turns=sum(result["evidence"].values()),
                  compressed_files=compressed, unreadable_files=dict(failed))
    return result
