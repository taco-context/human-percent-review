#!/usr/bin/env python3
"""
Human% · 2026 年度协作复盘网页报告生成器（纯标准库）

设计结构：
1. 首屏 Hero（对齐 Human% 官方网页档案）：纯白极简画布、顶栏、左侧超大称号 + 微斜英文徽章 + 金句 + 简介 +「预览分享卡」按钮、右侧大插画
2. 紧凑四维协作画像（2x2 网格 + 单行含人量条，不到半屏一眼扫完）
3. AI 对话框年终信：
   - 顶部用户提问气泡
   - AI 回复顶部默认折叠的「已深度思考（用时 XX 秒） ▾」思维链（彩蛋：点开是 AI 憋了一年的毒舌内心 OS！）
   - 正文是 AI 切换回体面清醒模式写给你的完整年终复盘信
4. 内置 Modal 弹窗：点击「预览分享卡」弹出固定 3:4 官方海报风脱敏小红书分享卡（不挂外部网址）
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

PERSONAS: dict[str, dict[str, str]] = {
    "HKRB": {
        "alias": "MINE",
        "name": "我来吧",
        "family": "HK",
        "accent": "#5B21B6",
        "canvas": "#F5F2FC",
        "pill_bg": "#ECE6FA",
        "star": "#6D28D9",
        "quote": "看完 AI 的回答，你突然恢复了自主意识。",
    },
    "HKRS": {
        "alias": "TOOL",
        "name": "人力「资源」",
        "family": "HK",
        "accent": "#5B21B6",
        "canvas": "#F5F2FC",
        "pill_bg": "#ECE6FA",
        "star": "#6D28D9",
        "quote": "你调用了它的算力，它调用了你。",
    },
    "HKPB": {
        "alias": "SEEN",
        "name": "已读不回用户",
        "family": "HK",
        "accent": "#5B21B6",
        "canvas": "#F5F2FC",
        "pill_bg": "#ECE6FA",
        "star": "#6D28D9",
        "quote": "你说得对，但我有自己的想法。",
    },
    "HKPS": {
        "alias": "NORM",
        "name": "疑似正常人",
        "family": "HK",
        "accent": "#5B21B6",
        "canvas": "#F5F2FC",
        "pill_bg": "#ECE6FA",
        "star": "#6D28D9",
        "quote": "不熬夜、不返工、不跟 AI 吵架，稳定得像个假人。",
    },
    "HLRB": {
        "alias": "LOOP",
        "name": "西西弗斯",
        "family": "HL",
        "accent": "#236139",
        "canvas": "#F3F7F4",
        "pill_bg": "#E9F2EC",
        "star": "#2A6F42",
        "quote": "你好不容易把工作推给了 AI，工作又滚了回来。",
    },
    "HLRS": {
        "alias": "HUMA-N",
        "name": "人工智能的人工部分",
        "family": "HL",
        "accent": "#236139",
        "canvas": "#F3F7F4",
        "pill_bg": "#E9F2EC",
        "star": "#2A6F42",
        "quote": "目前尚不清楚谁在辅助谁。",
    },
    "HLPB": {
        "alias": "IQUP",
        "name": "突然智人",
        "family": "HL",
        "accent": "#236139",
        "canvas": "#F3F7F4",
        "pill_bg": "#E9F2EC",
        "star": "#2A6F42",
        "quote": "刚才那一瞬间，人类完成了进化。",
    },
    "HLPS": {
        "alias": "CARB-2B",
        "name": "碳基小模型",
        "family": "HL",
        "accent": "#236139",
        "canvas": "#F3F7F4",
        "pill_bg": "#E9F2EC",
        "star": "#2A6F42",
        "quote": "参数不详，支持离线运行，主要能源为碳水化合物。",
    },
    "AKRB": {
        "alias": "PUA!",
        "name": "大语言模型的小领导",
        "family": "AK",
        "accent": "#0E647B",
        "canvas": "#F0F8FA",
        "pill_bg": "#E3F2F6",
        "star": "#0E7490",
        "quote": "官不大，意见不少。",
    },
    "AKRS": {
        "alias": "MARK",
        "name": "人类水印",
        "family": "AK",
        "accent": "#0E647B",
        "canvas": "#F0F8FA",
        "pill_bg": "#E3F2F6",
        "star": "#0E7490",
        "quote": "主要作用是证明这份东西确实经过人手。",
    },
    "AKPB": {
        "alias": "EZPZ",
        "name": "一句话的事",
        "family": "AK",
        "accent": "#0E647B",
        "canvas": "#F0F8FA",
        "pill_bg": "#E3F2F6",
        "star": "#0E7490",
        "quote": "别人说「一句话的事」是客套，你是实话。",
    },
    "AKPS": {
        "alias": "AFK",
        "name": "挂机选手",
        "family": "AK",
        "accent": "#0E647B",
        "canvas": "#F0F8FA",
        "pill_bg": "#E3F2F6",
        "star": "#0E7490",
        "quote": "屏幕亮了按一下，不改不卷，稳定收菜。",
    },
    "ALRB": {
        "alias": "FIX-R",
        "name": "女娲",
        "family": "AL",
        "accent": "#9A4A0B",
        "canvas": "#FCF8EE",
        "pill_bg": "#F6ECD7",
        "star": "#B45309",
        "quote": "AI 负责捅破天，你负责补天。",
    },
    "ALRS": {
        "alias": "BABA",
        "name": "模型它爹",
        "family": "AL",
        "accent": "#9A4A0B",
        "canvas": "#FCF8EE",
        "pill_bg": "#F6ECD7",
        "star": "#B45309",
        "quote": "别人望子成龙，你望机成龙。",
    },
    "ALPB": {
        "alias": "3QAI",
        "name": "谢谢 AI",
        "family": "AL",
        "accent": "#9A4A0B",
        "canvas": "#FCF8EE",
        "pill_bg": "#F6ECD7",
        "star": "#B45309",
        "quote": "以上内容由 AI 完成，本人负责感谢。",
    },
    "ALPS": {
        "alias": "USBC",
        "name": "两脚转接头",
        "family": "AL",
        "accent": "#9A4A0B",
        "canvas": "#FCF8EE",
        "pill_bg": "#F6ECD7",
        "star": "#B45309",
        "quote": "一根有五险一金的数据线。",
    },
}

DEFAULT_AXIS_PILLS: dict[str, str] = {
    "H": "自主主导",
    "A": "交给 AI 干",
    "K": "少喂多拿",
    "L": "多喂少拿",
    "R": "死磕打磨",
    "P": "够用就行",
    "B": "脉冲爆发",
    "S": "稳定输出",
}

AXES_META = [
    ("HA", "01 · 协作主导权", "H", "自主主导", "A", "委托 AI"),
    ("KL", "02 · 投喂杠杆形态", "K", "少喂多拿", "L", "多喂少拿"),
    ("RP", "03 · 验收较真度", "R", "死磕打磨", "P", "够用就行"),
    ("BS", "04 · 年度节奏", "B", "脉冲爆发", "S", "稳定长跑"),
]


def resolve_persona_image(code: str, assets_dir: str | None = None) -> str:
    """优先内联本地官方 webp/png，彻底离线可用。"""
    base_dirs: list[Path] = []
    if assets_dir:
        base_dirs.append(Path(assets_dir).expanduser().resolve())
    script = Path(__file__).resolve()
    base_dirs.append(script.parent.parent / "assets")
    # Only a studio checkout has the optional website asset directory.
    if len(script.parents) > 4:
        base_dirs.append(script.parents[4] / "website" / "public" / "images" / "human-percent")
    for d in base_dirs:
        for ext, mime in ((".png", "image/png"), (".webp", "image/webp")):
            path = d / f"{code}{ext}"
            if path.is_file():
                b64 = base64.b64encode(path.read_bytes()).decode("ascii")
                return f"data:{mime};base64,{b64}"
    return ""


def esc(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def render_inline_md(text: str) -> str:
    """安全的轻量行内 Markdown 渲染（先转义 HTML，再转换加粗/行内代码/斜体）。"""
    safe = esc(text)
    safe = re.sub(r"`([^`]+)`", r'<code class="inline-code">\1</code>', safe)
    safe = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", safe)
    safe = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", safe)
    return safe


def render_paragraphs(text: str) -> str:
    parts = [p.strip() for p in str(text or "").split("\n") if p.strip()]
    return "".join(f"<p>{render_inline_md(p)}</p>" for p in parts)


def parse_int_pct(value: Any, default: int) -> int:
    """容错解析模型可能传入的百分比（支持 int/float/'62%'/'约 62%'/None/空串）。"""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return int(round(value))
    m = re.search(r"-?\d+(?:\.\d+)?", str(value))
    if not m:
        return default
    return int(round(float(m.group(0))))


def align_axis_pct(raw_pct: Any, is_left: bool, default: int = 50) -> int:
    """代码级防穿帮兜底：确保每条光谱百分比与 persona_code 对应字母方向 100% 严格一致。"""
    pct = max(5, min(95, parse_int_pct(raw_pct, default)))
    if is_left and pct < 50:
        return max(51, 100 - pct)
    if (not is_left) and pct > 49:
        return min(49, 100 - pct)
    return pct


def render_axes_html(axes_data: dict[str, Any], code: str, human_pct: int) -> str:
    blocks: list[str] = []
    for idx, (key, title, left_ch, left_label, right_ch, right_label) in enumerate(AXES_META):
        item = axes_data.get(key) if isinstance(axes_data.get(key), dict) else {}
        chosen = code[idx] if idx < len(code) else left_ch
        is_left_winner = chosen == left_ch
        if key == "HA":
            left_pct = human_pct
        else:
            default_left_pct = 68 if is_left_winner else 32
            left_pct = align_axis_pct(item.get("left_pct", default_left_pct), is_left_winner, default_left_pct)
        right_pct = 100 - left_pct
        note = str(item.get("analysis") or item.get("note") or "").strip()

        blocks.append(f"""
        <div class="axis-card">
          <div class="axis-top">
            <span class="axis-title">{esc(title)}</span>
            <span class="axis-winner">{esc(left_ch if is_left_winner else right_ch)} · {left_pct if is_left_winner else right_pct}%</span>
          </div>
          <div class="spec-labels">
            <span class="{'is-win' if is_left_winner else ''}"><strong>{left_ch}</strong> {left_label}</span>
            <span class="{'is-win' if not is_left_winner else ''}">{right_label} <strong>{right_ch}</strong></span>
          </div>
          <div class="spec-track">
            <div class="spec-fill {'from-left' if is_left_winner else 'from-right'}" style="width: {left_pct if is_left_winner else right_pct}%;"></div>
            <span class="spec-mid"></span>
          </div>
          {f'<p class="axis-desc">{esc(note)}</p>' if note else ''}
        </div>
        """)
    return "".join(blocks)


def render_letter_body_html(payload: dict[str, Any]) -> str:
    """支持纯信件文本 letter（兼容常见 Markdown 语法），也兼容结构化 sections。"""
    letter = payload.get("letter")
    if isinstance(letter, str) and letter.strip():
        out: list[str] = []
        list_buf: list[str] = []

        def flush_list() -> None:
            if list_buf:
                out.append(f'<ul class="letter-list">{"".join(list_buf)}</ul>')
                list_buf.clear()

        for raw_line in letter.splitlines():
            line = raw_line.strip()
            if not line:
                flush_list()
                continue
            if line in ("---", "***", "___"):
                flush_list()
                out.append('<hr class="letter-hr" />')
                continue
            if line.startswith("#### "):
                flush_list()
                out.append(f'<h4 class="letter-h4">{render_inline_md(line[5:].strip())}</h4>')
            elif line.startswith("### "):
                flush_list()
                out.append(f'<h4 class="letter-h4">{render_inline_md(line[4:].strip())}</h4>')
            elif line.startswith("## "):
                flush_list()
                out.append(f'<h3 class="letter-h3">{render_inline_md(line[3:].strip())}</h3>')
            elif line.startswith("# "):
                flush_list()
                out.append(f'<h2 class="letter-h2">{render_inline_md(line[2:].strip())}</h2>')
            elif re.fullmatch(r"\*\*[^*]+\*\*", line):
                # 整行加粗（如 **1. 标题**）自动升级为清爽小标题，彻底消除裸星号
                flush_list()
                out.append(f'<h4 class="letter-h4">{render_inline_md(line[2:-2].strip())}</h4>')
            elif line.startswith(("> ", "＞ ")):
                flush_list()
                out.append(f'<blockquote class="letter-quote">{render_inline_md(line[2:].strip())}</blockquote>')
            elif re.match(r"^[-*•]\s+", line):
                item_text = re.sub(r"^[-*•]\s+", "", line)
                list_buf.append(f"<li>{render_inline_md(item_text)}</li>")
            else:
                flush_list()
                out.append(f"<p>{render_inline_md(line)}</p>")

        flush_list()
        return "".join(out)

    # 兼容 sections 结构，直接流式排版为对话框自然段落
    sections = payload.get("sections") if isinstance(payload.get("sections"), list) else []
    out = []
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        title = str(sec.get("title") or "").strip()
        body = str(sec.get("body") or "").strip()
        items = sec.get("items") if isinstance(sec.get("items"), list) else []
        if title:
            out.append(f'<h3 class="letter-h3">{render_inline_md(title)}</h3>')
        if body:
            out.append(render_paragraphs(body))
        for it in items:
            if isinstance(it, dict):
                it_title = str(it.get("title") or "").strip()
                it_detail = str(it.get("detail") or it.get("body") or "").strip()
                if it_title:
                    out.append(f'<h4 class="letter-h4">{render_inline_md(it_title)}</h4>')
                if it_detail:
                    out.append(render_paragraphs(it_detail))
            elif it:
                out.append(f"<p>{render_inline_md(str(it))}</p>")
    return "".join(out)


def render_thinking_html(payload: dict[str, Any]) -> str:
    """将隐藏的毒舌心里话伪装成 AI 对话框顶部的『已深度思考』折叠思维链（锁死标题防模型剧透）。"""
    thinking = payload.get("thinking") or payload.get("easter_egg")
    if isinstance(thinking, str):
        body = thinking.strip()
        seconds = 42
    elif isinstance(thinking, dict):
        body = str(thinking.get("body") or "").strip()
        raw_sec = thinking.get("seconds")
        seconds = parse_int_pct(raw_sec, 42) if raw_sec is not None else 42
        seconds = max(8, min(180, seconds))
    else:
        return ""

    if not body:
        return ""

    # 强制锁死为『已深度思考（用时 XX 秒）』，忽略外部传入的 label，防止模型剧透成“吐槽彩蛋”
    label = f"已深度思考（用时 {seconds} 秒）"

    return f"""
    <div class="thinking-box" id="thinking-box">
      <button type="button" class="thinking-toggle" onclick="toggleThinking()" aria-expanded="false" id="thinking-btn">
        <span class="thinking-dot"></span>
        <span class="thinking-label">{esc(label)}</span>
        <span class="thinking-chevron" id="thinking-chevron">▾</span>
      </button>
      <div class="thinking-content" id="thinking-content">
        <div class="thinking-inner">
          {render_paragraphs(body)}
        </div>
      </div>
    </div>
    """


def render_recap(payload):
    """Text and activity report for histories without enough scorable sessions."""
    stats = "".join(f'<li>{esc(st.get("label"))} <b>{esc(st.get("value"))}</b></li>'
                    for st in payload.get("stats", []) if isinstance(st, dict))
    thinking = payload.get("thinking")
    body = thinking.get("body") if isinstance(thinking, dict) else thinking
    extra = f"<details><summary>年度吐槽</summary><div>{esc(body)}</div></details>" if body else ""
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Human% · 年度协作回顾</title>
<style>
body{{max-width:680px;margin:auto;padding:6vw 24px;background:#fcf8ee;color:#292720;font:17px/1.85 system-ui}}
aside,details{{padding:16px 20px;border-radius:12px;background:#f5ecd9}}
ul{{display:flex;flex-wrap:wrap;gap:14px;list-style:none;padding:0}}
details div{{white-space:pre-wrap}}summary{{cursor:pointer}}h1{{line-height:1.3}}
</style><main>Human% · {esc(payload.get("year"))}
<h1>年度协作回顾</h1>
<p>{esc(payload.get("summary"))}</p><ul>{stats}</ul>{extra}
{render_letter_body_html(payload)}</main></html>"""


def render_html(payload: dict[str, Any], assets_dir: str | None = None) -> str:
    if payload.get("recap_only") or payload.get("human_pct") is None:
        return render_recap(payload)
    code = str(payload.get("persona_code", "HLPS")).upper().strip()
    if code not in PERSONAS:
        code = "HLPS"
    persona = PERSONAS[code]

    raw_code = str(payload.get("raw_code") or code).upper().strip()
    if raw_code not in PERSONAS:
        raw_code = code
    year = esc(payload.get("year", date.today().year))
    date_label = esc(payload.get("date_label") or f"{year}-12-31")
    # 代码级强绑定：Human% 与第一轴 H/A 100% 一致，杜绝“78% 含人量却是 AKRB”穿帮
    human_pct = int(payload["human_pct"])
    ai_pct = 100 - human_pct

    summary = str(
        payload.get("summary")
        or "这一年你在无数次对话与项目推进里，形成了独一无二的人机协作节奏。"
    ).strip()

    user_prompt = esc(
        payload.get("user_prompt")
        or f"{year} 年快结束了，请以长期观察者的视角给我写一封年终复盘信。不要客套，直接说真话。"
    )
    ai_name = esc(payload.get("ai_name") or "你的 AI 搭档")

    pills = payload.get("pills")
    if not (isinstance(pills, list) and len(pills) >= 4):
        pills = [DEFAULT_AXIS_PILLS.get(ch, ch) for ch in raw_code[:4]]
    pills_html = "".join(f'<span class="pill">{esc(str(p)[:7])}</span>' for p in pills[:4])

    metrics = payload.get("metrics")
    metric_pairs: list[tuple[str, str]] = []
    if isinstance(metrics, list) and len(metrics) >= 3:
        for m in metrics[:3]:
            if isinstance(m, dict):
                lbl = str(m.get("label", "")).strip()
                val = str(m.get("value", "")).strip()
                # 防穿帮：如果分享卡指标里写了含人量或代号，强制与纠偏后的真实值同步
                if "含人量" in lbl:
                    val = f"{human_pct}%"
                elif "代号" in lbl:
                    val = persona["alias"]
                metric_pairs.append((lbl, val))
    if len(metric_pairs) != 3:
        metric_pairs = [
            ("年度含人量", f"{human_pct}%"),
            ("年度代号", persona["alias"]),
            ("AI 协作占比", f"{ai_pct}%"),
        ]
    metrics_html = "".join(
        f"""
        <div class="metric">
          <div class="metric-label">{esc(label)}</div>
          <div class="metric-value">{esc(val)}</div>
        </div>
        """
        for label, val in metric_pairs
    )

    # 网页第二屏顶部量化快照（3-4 个硬核数据胶囊）
    stats = payload.get("stats") if isinstance(payload.get("stats"), list) else []
    stats_html = ""
    if stats:
        stat_items = []
        for st in stats[:4]:
            if isinstance(st, dict) and st.get("label") and st.get("value"):
                stat_items.append(
                    f'<div class="stat-pill"><span class="stat-k">{esc(st["label"])}</span>'
                    f'<strong class="stat-v">{esc(st["value"])}</strong></div>'
                )
        if stat_items:
            stats_html = f'<div class="stats-row">{"".join(stat_items)}</div>'

    # 第二屏底部极简趣味线索（年度正宫 vs 深夜备胎 / 高频口头禅，绝不放首页）
    fun_facts = payload.get("fun_facts") if isinstance(payload.get("fun_facts"), list) else []
    fun_facts_html = ""
    if fun_facts:
        ff_items = []
        for ff in fun_facts[:2]:
            if isinstance(ff, dict) and ff.get("label") and ff.get("value"):
                ff_items.append(
                    f'<div class="fun-item"><span class="fun-k">{esc(ff["label"])}</span>'
                    f'<span class="fun-v">{render_inline_md(str(ff["value"]))}</span></div>'
                )
        if ff_items:
            fun_facts_html = f'<div class="fun-strip">{"".join(ff_items)}</div>'

    axes_data = payload.get("axes") if isinstance(payload.get("axes"), dict) else {}
    axes_html = render_axes_html(axes_data, code, human_pct)
    thinking_html = render_thinking_html(payload)
    letter_html = render_letter_body_html(payload)

    card_footer = esc(payload.get("card_footer") or f"Human% 含人量 · {year} 年度协作档案 · 已脱敏")

    name_len = len(persona["name"])
    hero_name_size = "40px" if name_len >= 7 else "50px"
    card_name_size = "30px" if name_len >= 7 else ("44px" if name_len >= 5 else "50px")

    img_src = resolve_persona_image(code, assets_dir=assets_dir)
    hero_art_html = (
        f'<img src="{img_src}" alt="{esc(persona["name"])}" />'
        if img_src
        else f'<div class="art-fallback-hero">{esc(code)}</div>'
    )
    card_art_html = (
        f'<img src="{img_src}" alt="{esc(persona["name"])}" />'
        if img_src
        else f'<div class="art-fallback-card">{esc(code)}</div>'
    )

    # 提供给前端原生 Canvas 一键导出 1080x1440 高清 PNG 的纯数据
    canvas_card_data = json.dumps({
        "headerLeft": "Human% 含人量",
        "dateLabel": str(payload.get("date_label") or f"{year}-12-31"),
        "name": persona["name"],
        "alias": persona["alias"],
        "quote": persona["quote"],
        "canvas": persona["canvas"],
        "accent": persona["accent"],
        "pillBg": persona["pill_bg"],
        "star": persona["star"],
        "pills": [str(p)[:7] for p in pills[:4]],
        "metrics": [{"label": lbl, "value": val} for lbl, val in metric_pairs],
        "footer": str(payload.get("card_footer") or f"Human% 含人量 · {year} 年度协作档案 · 已脱敏"),
        "imgSrc": img_src,
        "code": code,
        "fileName": f"human-percent-{year}-{persona['alias'].lower().replace('!', '')}.png",
    }, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Human% · {year} 年度协作档案 · {esc(persona['name'])}</title>
  <style>
    :root {{
      --bg: #FFFFFF;
      --canvas: {persona['canvas']};
      --accent: {persona['accent']};
      --pill-bg: {persona['pill_bg']};
      --star: {persona['star']};
      --ink: #1A1D1B;
      --muted: #525854;
      --subtle: #8C928E;
      --line: #ECEEEB;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      background: var(--bg);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", sans-serif;
      -webkit-font-smoothing: antialiased;
      line-height: 1.7;
    }}

    .container {{
      max-width: 860px;
      margin: 0 auto;
      padding: 0 28px;
    }}

    /* 顶栏 */
    .topbar {{
      height: 64px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 1px solid var(--line);
    }}
    .topbar-left {{ display: flex; align-items: baseline; gap: 10px; }}
    .brand-word {{ font-size: 16px; font-weight: 800; letter-spacing: -0.02em; color: var(--ink); }}
    .brand-sub {{ font-size: 12px; color: var(--subtle); font-weight: 500; }}
    .topbar-date {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12.5px;
      color: var(--subtle);
    }}

    /* 首屏 Hero */
    .hero-screen {{
      min-height: calc(100vh - 64px);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      padding: 36px 0 28px;
    }}
    .hero-main {{
      flex: 1;
      display: grid;
      grid-template-columns: 1.08fr 0.92fr;
      gap: 44px;
      align-items: center;
    }}
    .hero-title-row {{ display: flex; align-items: center; flex-wrap: wrap; gap: 14px; }}
    .hero-name {{
      font-size: {hero_name_size};
      font-weight: 800;
      letter-spacing: -0.03em;
      line-height: 1.1;
      color: var(--ink);
    }}
    .hero-sticker {{
      background: var(--pill-bg);
      color: var(--accent);
      font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif;
      font-size: 17px;
      font-weight: 800;
      letter-spacing: 0.03em;
      padding: 7px 14px;
      border-radius: 10px;
      transform: rotate(-3deg);
      line-height: 1;
    }}
    .hero-quote {{ margin-top: 18px; font-size: 17px; font-weight: 700; color: var(--ink); line-height: 1.55; }}
    .hero-summary {{ margin-top: 14px; font-size: 14.5px; color: var(--muted); line-height: 1.8; max-width: 420px; }}
    .hero-actions {{ margin-top: 26px; display: flex; align-items: center; gap: 12px; }}
    .btn-accent {{
      border: none;
      background: var(--accent);
      color: #FFFFFF;
      font-size: 13.5px;
      font-weight: 600;
      padding: 10px 22px;
      border-radius: 999px;
      cursor: pointer;
      transition: opacity .15s ease, transform .15s ease;
    }}
    .btn-accent:hover {{ opacity: .9; transform: translateY(-1px); }}
    .hero-art {{ display: flex; align-items: center; justify-content: center; }}
    .hero-art img {{ width: 100%; max-width: 340px; height: auto; object-fit: contain; }}
    .art-fallback-hero {{
      width: 240px;
      height: 240px;
      border-radius: 32px;
      background: var(--canvas);
      color: var(--accent);
      display: flex;
      align-items: center;
      justify-content: center;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 42px;
      font-weight: 900;
    }}
    .scroll-cue {{ text-align: center; padding-top: 10px; }}
    .scroll-cue a {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      text-decoration: none;
      font-size: 12.5px;
      color: var(--subtle);
      transition: color .15s ease;
    }}
    .scroll-cue a:hover {{ color: var(--ink); }}

    /* 第二屏：紧凑 2x2 四维协作画像（一屏轻松装下） */
    .analysis-wrap {{
      padding: 48px 0 72px;
      border-top: 1px solid var(--line);
    }}
    .section-head {{
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
      margin-bottom: 16px;
    }}
    .sec-eyebrow {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: var(--accent);
    }}
    .sec-title {{
      font-size: 22px;
      font-weight: 800;
      letter-spacing: -0.02em;
      color: var(--ink);
      margin-top: 4px;
    }}

    /* 紧凑单行含人量条 */
    .human-strip {{
      background: var(--canvas);
      border-radius: 14px;
      padding: 13px 18px;
      display: grid;
      grid-template-columns: auto 1fr auto;
      gap: 16px;
      align-items: center;
    }}
    .human-strip-label {{ font-size: 13px; font-weight: 700; color: var(--ink); white-space: nowrap; }}
    .ratio-bar {{ height: 8px; border-radius: 999px; background: rgba(27, 30, 28, 0.1); display: flex; overflow: hidden; }}
    .ratio-h {{ width: {human_pct}%; background: var(--accent); border-radius: 999px; }}
    .human-strip-num {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 18px;
      font-weight: 800;
      color: var(--accent);
      white-space: nowrap;
    }}

    /* 量化数据快照行 */
    .stats-row {{
      margin-top: 12px;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 10px;
    }}
    .stat-pill {{
      border: 1px solid var(--line);
      background: #FAFBF9;
      border-radius: 12px;
      padding: 10px 14px;
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 8px;
    }}
    .stat-k {{ font-size: 12px; color: var(--subtle); font-weight: 600; }}
    .stat-v {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 16px;
      font-weight: 800;
      color: var(--ink);
      font-variant-numeric: tabular-nums;
    }}

    /* 2x2 紧凑四维卡片 */
    .axes-grid {{
      margin-top: 14px;
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 12px;
    }}
    .axis-card {{
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 14px 16px;
      background: #FFFFFF;
    }}
    .axis-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 8px;
    }}
    .axis-title {{ font-size: 12px; font-weight: 700; color: var(--subtle); }}
    .axis-winner {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 11.5px;
      font-weight: 800;
      color: var(--accent);
      background: var(--pill-bg);
      padding: 2px 8px;
      border-radius: 999px;
    }}
    .spec-labels {{
      display: flex;
      justify-content: space-between;
      font-size: 11.5px;
      color: var(--subtle);
      margin-bottom: 5px;
    }}
    .spec-labels .is-win {{ color: var(--ink); font-weight: 700; }}
    .spec-track {{
      position: relative;
      height: 6px;
      border-radius: 999px;
      background: #EEF0EE;
      overflow: hidden;
    }}
    .spec-fill {{
      position: absolute;
      top: 0;
      bottom: 0;
      background: var(--accent);
      border-radius: 999px;
    }}
    .spec-fill.from-left {{ left: 0; }}
    .spec-fill.from-right {{ right: 0; }}
    .spec-mid {{
      position: absolute;
      left: 50%;
      top: 0;
      bottom: 0;
      width: 2px;
      background: #FFFFFF;
      transform: translateX(-50%);
    }}
    .axis-desc {{
      margin-top: 9px;
      font-size: 12.5px;
      color: var(--muted);
      line-height: 1.6;
    }}

    /* 第二屏底部极简趣味线索（年度正宫/备胎、口头禅） */
    .fun-strip {{
      margin-top: 12px;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 10px;
    }}
    .fun-item {{
      border: 1px dashed rgba(27, 30, 28, 0.14);
      background: #FAFBF9;
      border-radius: 12px;
      padding: 10px 14px;
      display: flex;
      flex-direction: column;
      gap: 3px;
    }}
    .fun-k {{
      font-size: 11px;
      font-weight: 700;
      color: var(--accent);
      letter-spacing: 0.03em;
    }}
    .fun-v {{
      font-size: 12.5px;
      color: var(--ink);
      line-height: 1.55;
    }}

    /* 第三屏：AI 对话框风格年终信 + 伪装思维链彩蛋 */
    .chat-section {{
      margin-top: 52px;
      padding-top: 40px;
      border-top: 1px solid var(--line);
    }}
    .chat-thread {{
      margin-top: 22px;
      display: flex;
      flex-direction: column;
      gap: 24px;
    }}
    .user-turn {{
      display: flex;
      justify-content: flex-end;
    }}
    .user-bubble {{
      max-width: 78%;
      background: #F4F5F4;
      color: var(--ink);
      font-size: 14.5px;
      line-height: 1.7;
      padding: 13px 18px;
      border-radius: 20px 20px 4px 20px;
    }}
    .ai-turn {{
      display: grid;
      grid-template-columns: 32px 1fr;
      gap: 14px;
      align-items: start;
    }}
    .ai-avatar {{
      width: 32px;
      height: 32px;
      border-radius: 50%;
      background: var(--canvas);
      border: 1px solid var(--pill-bg);
      color: var(--accent);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 11px;
      font-weight: 800;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-top: 2px;
    }}
    .ai-meta {{
      font-size: 12px;
      font-weight: 700;
      color: var(--subtle);
      margin-bottom: 10px;
    }}

    /* 伪装成真实大模型 Thinking 折叠栏的隐藏心里话 */
    .thinking-box {{
      margin-bottom: 18px;
    }}
    .thinking-toggle {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      border: 1px solid #E5E7E6;
      background: #F8F9F8;
      color: #5C625E;
      font-size: 12.5px;
      font-weight: 600;
      padding: 7px 13px;
      border-radius: 10px;
      cursor: pointer;
      transition: background .15s ease, border-color .15s ease;
    }}
    .thinking-toggle:hover {{
      background: #F1F3F1;
      border-color: #D5D9D6;
      color: var(--ink);
    }}
    .thinking-dot {{
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: var(--accent);
      opacity: 0.7;
    }}
    .thinking-chevron {{
      font-size: 12px;
      transition: transform .18s ease;
      display: inline-block;
    }}
    .thinking-box.open .thinking-chevron {{
      transform: rotate(180deg);
    }}
    .thinking-content {{
      display: none;
      margin-top: 10px;
      padding-left: 14px;
      border-left: 2px solid #DCDFD9;
    }}
    .thinking-box.open .thinking-content {{
      display: block;
    }}
    .thinking-inner {{
      background: #F9FAF9;
      border-radius: 12px;
      padding: 16px 18px;
      font-size: 13.5px;
      line-height: 1.85;
      color: #5C625E;
    }}
    .thinking-inner p + p {{ margin-top: 11px; }}

    /* AI 正文年终信（自然对话框阅读流） */
    .letter-flow {{
      font-size: 15px;
      line-height: 1.9;
      color: var(--ink);
    }}
    .letter-flow p + p {{ margin-top: 13px; }}
    .letter-h2 {{
      font-size: 20px;
      font-weight: 800;
      margin: 22px 0 10px;
      color: var(--ink);
    }}
    .letter-h3 {{
      font-size: 17px;
      font-weight: 800;
      margin: 26px 0 10px;
      color: var(--ink);
      padding-top: 10px;
      border-top: 1px dashed var(--line);
    }}
    .letter-h3:first-child {{
      margin-top: 4px;
      padding-top: 0;
      border-top: none;
    }}
    .letter-h4 {{
      font-size: 15px;
      font-weight: 700;
      margin: 18px 0 6px;
      color: var(--accent);
    }}
    .letter-list {{
      margin: 10px 0 12px 20px;
      display: grid;
      gap: 6px;
    }}
    .letter-quote {{
      margin: 14px 0;
      padding: 10px 16px;
      border-left: 3px solid var(--accent);
      background: #F8F9F8;
      border-radius: 0 10px 10px 0;
      color: var(--muted);
      font-size: 14px;
    }}
    .letter-hr {{
      margin: 22px 0;
      border: none;
      border-top: 1px dashed var(--line);
    }}
    .inline-code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.9em;
      background: #F3F4F3;
      color: var(--ink);
      padding: 1px 6px;
      border-radius: 5px;
    }}

    .page-footer {{
      margin-top: 64px;
      padding-top: 22px;
      border-top: 1px solid var(--line);
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 12px;
      color: var(--subtle);
    }}

    /* 分享卡弹窗 Modal */
    .modal-backdrop {{
      position: fixed;
      inset: 0;
      background: rgba(20, 23, 21, 0.56);
      backdrop-filter: blur(6px);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 20px;
      z-index: 100;
    }}
    .modal-backdrop.open {{ display: flex; }}
    .modal-shell {{
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 12px;
      max-height: 96vh;
    }}
    .modal-bar {{
      width: 540px;
      max-width: 92vw;
      display: flex;
      justify-content: space-between;
      align-items: center;
      color: #FFFFFF;
      font-size: 12px;
    }}
    .btn-ghost {{
      border: 1px solid rgba(255,255,255,0.35);
      background: rgba(255,255,255,0.12);
      color: #FFFFFF;
      padding: 6px 14px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }}
    .btn-ghost:hover {{ background: rgba(255,255,255,0.24); }}

    /* 官方海报风 3:4 分享卡 */
    .share-card {{
      width: 540px;
      height: 720px;
      max-width: 92vw;
      background: var(--canvas);
      border-radius: 22px;
      box-shadow: 0 30px 80px rgba(0, 0, 0, 0.35);
      padding: 26px 30px 20px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      position: relative;
      overflow: hidden;
    }}
    .sc-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      color: var(--accent);
      font-size: 14.5px;
      font-weight: 700;
    }}
    .sc-date {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 14px; font-weight: 600; }}
    .sc-hero {{ margin-top: 14px; display: flex; align-items: center; justify-content: space-between; gap: 12px; }}
    .sc-name {{ font-size: {card_name_size}; font-weight: 800; letter-spacing: -0.02em; line-height: 1.08; color: var(--ink); }}
    .sc-sticker {{
      flex-shrink: 0;
      background: var(--accent);
      color: #FFFFFF;
      font-size: 25px;
      font-weight: 900;
      padding: 10px 18px;
      border-radius: 14px;
      transform: rotate(-3.2deg);
      line-height: 1;
    }}
    .sc-stage {{ position: relative; flex: 1; display: flex; align-items: center; justify-content: center; margin: 4px 0; }}
    .sc-stage img {{ width: 320px; height: 320px; object-fit: contain; position: relative; z-index: 2; }}
    .art-fallback-card {{
      width: 190px;
      height: 190px;
      border-radius: 32px;
      border: 2px dashed var(--accent);
      color: var(--accent);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 38px;
      font-weight: 900;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .sparkle {{ position: absolute; fill: var(--star); pointer-events: none; }}
    .s1 {{ left: 10px; top: 42%; width: 28px; height: 28px; opacity: 0.9; }}
    .s2 {{ left: 38px; top: 34%; width: 13px; height: 13px; opacity: 0.7; }}
    .s3 {{ right: 16px; bottom: 16%; width: 24px; height: 24px; opacity: 0.88; }}
    .sc-quote {{ text-align: center; font-size: 17.5px; font-weight: 700; color: var(--ink); line-height: 1.45; }}
    .pills {{ margin-top: 14px; display: grid; grid-template-columns: repeat(4, 1fr); gap: 9px; }}
    .pill {{
      background: var(--pill-bg);
      color: var(--accent);
      font-size: 13px;
      font-weight: 700;
      padding: 8px 4px;
      border-radius: 999px;
      text-align: center;
      white-space: nowrap;
    }}
    .sc-divider {{ margin-top: 18px; border: none; border-top: 1.5px dashed rgba(27, 30, 28, 0.14); }}
    .metrics {{ margin-top: 14px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; text-align: center; }}
    .metric-label {{ font-size: 12.5px; font-weight: 600; color: var(--accent); }}
    .metric-value {{ margin-top: 4px; font-size: 24px; font-weight: 800; color: var(--ink); font-variant-numeric: tabular-nums; line-height: 1.15; }}
    .sc-footer {{ margin-top: 14px; text-align: center; font-size: 10.5px; color: var(--muted); opacity: 0.85; }}

    @media (max-width: 720px) {{
      .hero-main {{ grid-template-columns: 1fr; gap: 28px; }}
      .hero-art {{ order: -1; }}
      .hero-art img {{ max-width: 240px; }}
      .axes-grid {{ grid-template-columns: 1fr; }}
      .human-strip {{ grid-template-columns: 1fr; gap: 8px; }}
      .user-bubble {{ max-width: 92%; }}
      .share-card {{ transform: scale(0.82); transform-origin: center; }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <div class="topbar-left">
        <span class="brand-word">Human%</span>
        <span class="brand-sub">年度协作档案</span>
      </div>
      <span class="topbar-date">{date_label}</span>
    </header>

    <section class="hero-screen">
      <div class="hero-main">
        <div>
          <div class="hero-title-row">
            <h1 class="hero-name">{esc(persona['name'])}</h1>
            <span class="hero-sticker">{esc(persona['alias'])}</span>
          </div>
          <p class="hero-quote">“{esc(persona['quote'])}”</p>
          <p class="hero-summary">{esc(summary)}</p>
          <div class="hero-actions">
            <button class="btn-accent" onclick="openCard()">预览分享卡</button>
          </div>
        </div>
        <div class="hero-art">
          {hero_art_html}
        </div>
      </div>

      <div class="scroll-cue">
        <a href="#analysis">看看 {year} 年的协作画像与年终信 ↓</a>
      </div>
    </section>

    <main id="analysis" class="analysis-wrap">
      <section>
        <div class="section-head">
          <div>
            <div class="sec-eyebrow">FOUR-AXIS SPECTRUM · {esc(raw_code)}</div>
            <h2 class="sec-title">你在 {year} 年的协作画像</h2>
          </div>
        </div>

        <div class="human-strip">
          <span class="human-strip-label">{year} 年度含人量</span>
          <div class="ratio-bar"><div class="ratio-h"></div></div>
          <span class="human-strip-num">{human_pct}%</span>
        </div>

        {stats_html}

        <div class="axes-grid">
          {axes_html}
        </div>

        {fun_facts_html}
      </section>

      <section class="chat-section">
        <div class="sec-eyebrow">LETTER FROM AI</div>
        <h2 class="sec-title">写给你的 {year} 年终复盘信</h2>

        <div class="chat-thread">
          <div class="user-turn">
            <div class="user-bubble">{user_prompt}</div>
          </div>

          <div class="ai-turn">
            <div class="ai-avatar">AI</div>
            <div>
              <div class="ai-meta">{ai_name}</div>
              {thinking_html}
              <article class="letter-flow">
                {letter_html}
              </article>
            </div>
          </div>
        </div>
      </section>

      <footer class="page-footer">
        <span>Human% · {year} 年度协作档案</span>
        <button class="btn-accent" style="padding: 7px 16px; font-size: 12px;" onclick="openCard()">预览分享卡</button>
      </footer>
    </main>
  </div>

  <!-- 官方 3:4 海报风分享卡弹窗 -->
  <div class="modal-backdrop" id="card-modal" onclick="if(event.target===this) closeCard()">
    <div class="modal-shell">
      <div class="modal-bar">
        <span>3:4 脱敏小红书分享卡（1080×1440 高清）</span>
        <div style="display:flex; gap:8px;">
          <button class="btn-accent" style="padding:6px 15px; font-size:12px;" onclick="downloadCardPng()">保存高清 PNG</button>
          <button class="btn-ghost" onclick="closeCard()">关闭</button>
        </div>
      </div>
      <div class="share-card" id="share-card">
        <div>
          <header class="sc-header">
            <span>Human% 含人量</span>
            <span class="sc-date">{date_label}</span>
          </header>
          <section class="sc-hero">
            <h2 class="sc-name">{esc(persona['name'])}</h2>
            <div class="sc-sticker">{esc(persona['alias'])}</div>
          </section>
        </div>

        <section class="sc-stage">
          <svg class="sparkle s1" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 0 L14.8 9.2 L24 12 L14.8 14.8 L12 24 L9.2 14.8 L0 12 L9.2 9.2 Z" />
          </svg>
          <svg class="sparkle s2" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 0 L14.8 9.2 L24 12 L14.8 14.8 L12 24 L9.2 14.8 L0 12 L9.2 9.2 Z" />
          </svg>
          <svg class="sparkle s3" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 0 L14.8 9.2 L24 12 L14.8 14.8 L12 24 L9.2 14.8 L0 12 L9.2 9.2 Z" />
          </svg>
          {card_art_html}
        </section>

        <div>
          <p class="sc-quote">{esc(persona['quote'])}</p>
          <div class="pills">{pills_html}</div>
          <hr class="sc-divider" />
          <section class="metrics">{metrics_html}</section>
          <footer class="sc-footer">{card_footer}</footer>
        </div>
      </div>
    </div>
  </div>

  <script>
    const CARD_DATA = {canvas_card_data};

    function openCard() {{
      document.getElementById('card-modal').classList.add('open');
    }}
    function closeCard() {{
      document.getElementById('card-modal').classList.remove('open');
    }}
    function toggleThinking() {{
      const box = document.getElementById('thinking-box');
      const btn = document.getElementById('thinking-btn');
      if (!box || !btn) return;
      const isOpen = box.classList.toggle('open');
      btn.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
    }}
    document.addEventListener('keydown', (e) => {{
      if (e.key === 'Escape') closeCard();
    }});

    function roundRectPath(ctx, x, y, w, h, r) {{
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
    }}

    function drawSparkle(ctx, cx, cy, size, color, alpha) {{
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.fillStyle = color;
      const r = size / 2;
      const inner = r * 0.24;
      ctx.beginPath();
      ctx.moveTo(cx, cy - r);
      ctx.lineTo(cx + inner, cy - inner);
      ctx.lineTo(cx + r, cy);
      ctx.lineTo(cx + inner, cy + inner);
      ctx.lineTo(cx, cy + r);
      ctx.lineTo(cx - inner, cy + inner);
      ctx.lineTo(cx - r, cy);
      ctx.lineTo(cx - inner, cy - inner);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    }}

    function downloadCardPng() {{
      const W = 1080, H = 1440;
      const c = document.createElement('canvas');
      c.width = W;
      c.height = H;
      const ctx = c.getContext('2d');
      const d = CARD_DATA;
      const fontSans = '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';
      const fontMono = 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';

      // 背景底色
      ctx.fillStyle = d.canvas;
      ctx.fillRect(0, 0, W, H);

      // 顶栏
      ctx.fillStyle = d.accent;
      ctx.font = '700 29px ' + fontSans;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      ctx.fillText(d.headerLeft, 60, 52);

      ctx.font = '600 28px ' + fontMono;
      ctx.textAlign = 'right';
      ctx.fillText(d.dateLabel, W - 60, 52);

      // 超大称号 + 微斜实心贴纸（加 maxWidth 防超长标题与贴纸重叠）
      ctx.font = '900 50px ' + fontSans;
      const badgeTextW = ctx.measureText(d.alias).width;
      const bw = badgeTextW + 72;
      const bh = 86;

      const titleSize = d.name.length >= 7 ? 60 : (d.name.length >= 5 ? 86 : 100);
      ctx.fillStyle = '#1B1E1C';
      ctx.font = '800 ' + titleSize + 'px ' + fontSans;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(d.name, 60, 178, W - 148 - bw);

      ctx.save();
      ctx.font = '900 50px ' + fontSans;
      const bx = W - 60 - bw / 2;
      const by = 176;
      ctx.translate(bx, by);
      ctx.rotate(-3.2 * Math.PI / 180);
      roundRectPath(ctx, -bw / 2, -bh / 2, bw, bh, 26);
      ctx.fillStyle = d.accent;
      ctx.fill();
      ctx.fillStyle = '#FFFFFF';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(d.alias, 0, 2);
      ctx.restore();

      // 四角星点缀
      drawSparkle(ctx, 108, 560, 56, d.star, 0.9);
      drawSparkle(ctx, 160, 488, 26, d.star, 0.7);
      drawSparkle(ctx, W - 116, 780, 48, d.star, 0.88);

      const finishRender = () => {{
        // 居中原版金句（加 maxWidth 防超长句出画）
        ctx.fillStyle = '#1B1E1C';
        ctx.font = '700 35px ' + fontSans;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(d.quote, W / 2, 1010, W - 110);

        // 4 枚胶囊标签
        const gap = 18;
        const totalW = W - 120;
        const pillW = (totalW - gap * 3) / 4;
        const pillH = 68;
        const pillY = 1072;
        d.pills.forEach((p, idx) => {{
          const px = 60 + idx * (pillW + gap);
          roundRectPath(ctx, px, pillY, pillW, pillH, 34);
          ctx.fillStyle = d.pillBg;
          ctx.fill();
          ctx.fillStyle = d.accent;
          ctx.font = '700 26px ' + fontSans;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(p, px + pillW / 2, pillY + pillH / 2 + 1, pillW - 22);
        }});

        // 虚线分割
        ctx.save();
        ctx.strokeStyle = 'rgba(27, 30, 28, 0.16)';
        ctx.lineWidth = 3;
        ctx.setLineDash([10, 10]);
        ctx.beginPath();
        ctx.moveTo(60, 1184);
        ctx.lineTo(W - 60, 1184);
        ctx.stroke();
        ctx.restore();

        // 底部 3 列指标
        const colW = (W - 120) / 3;
        d.metrics.forEach((m, idx) => {{
          const cx = 60 + colW * idx + colW / 2;
          ctx.fillStyle = d.accent;
          ctx.font = '600 25px ' + fontSans;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'top';
          ctx.fillText(m.label, cx, 1216, colW - 20);

          ctx.fillStyle = '#1B1E1C';
          ctx.font = '800 48px ' + fontSans;
          ctx.fillText(m.value, cx, 1256, colW - 20);
        }});

        // 底部落款
        ctx.fillStyle = '#525854';
        ctx.globalAlpha = 0.85;
        ctx.font = '500 21px ' + fontSans;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'bottom';
        ctx.fillText(d.footer, W / 2, H - 36, W - 110);
        ctx.globalAlpha = 1;

        const link = document.createElement('a');
        link.download = d.fileName;
        link.href = c.toDataURL('image/png');
        link.click();
      }};

      if (d.imgSrc) {{
        const img = new Image();
        img.onload = () => {{
          const box = 640;
          const scale = Math.min(box / img.width, box / img.height);
          const iw = img.width * scale;
          const ih = img.height * scale;
          ctx.drawImage(img, (W - iw) / 2, 260 + (box - ih) / 2, iw, ih);
          finishRender();
        }};
        img.onerror = finishRender;
        img.src = d.imgSrc;
      }} else {{
        finishRender();
      }}
    }}
  </script>
</body>
</html>
"""


FORBIDDEN_LETTER_PATTERNS = (
    "这份画像有多准",
    "数据口径说明",
    "统计口径说明",
    "置信度免责声明",
    "置信度说明",
    "方法论免责",
)

EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "]",
    flags=re.UNICODE,
)


def estimate_thinking_seconds(body: str) -> int:
    """根据思维链正文长度确定性估算自然思考秒数（18-96 秒），告别千篇一律的 42 秒。"""
    n = len(re.sub(r"\s+", "", body or ""))
    return max(18, min(96, 16 + n // 18))


def apply_collected_defaults(payload: dict[str, Any], collected: dict[str, Any]) -> None:
    """将 collect_year_data.py 算好的确定性数据自动注入 payload，模型无需手抄易错字段。"""
    if not payload.get("year") and collected.get("year"):
        payload["year"] = str(collected["year"])

    score = collected.get("score")
    if not isinstance(score, dict) or type(score.get("version")) is not int or score["version"] != 2:
        raise SystemExit("请重新采集 v2 数据，旧版活动计数无法计算对话含人量。")
    n = score.get("effective_sessions")
    pct = score.get("human_pct")
    if (type(n) is not int or n < 0 or "human_pct" not in score
            or (pct is not None and (type(pct) is not int or not 0 <= pct <= 100))):
        raise SystemExit("采集数据中的会话数或含人量无效，请重新采集。")
    payload["recap_only"] = pct is None or n < 10
    payload.pop("score_note", None)
    payload.pop("score_breakdown", None)
    if not payload["recap_only"]:
        code = str(payload.get("persona_code", "")).strip().upper()
        if code not in PERSONAS:
            raise SystemExit("请提供有效的四位人格代码")
        code = ("H" if pct >= 50 else "A") + code[1:]
        payload.update(human_pct=pct, persona_code=code, raw_code=code)
        for field in ("metrics", "pills"):
            payload.pop(field, None)
    defaults = collected.get("report_defaults")
    if not isinstance(defaults, dict):
        return

    if not payload.get("stats") and isinstance(defaults.get("stats"), list) and defaults["stats"]:
        payload["stats"] = defaults["stats"]

    if not payload.get("fun_facts") and isinstance(defaults.get("fun_facts"), list) and defaults["fun_facts"]:
        payload["fun_facts"] = defaults["fun_facts"]

    if not payload["recap_only"] and isinstance(defaults.get("third_metric"), dict):
        tm = defaults["third_metric"]
        if tm.get("label") and tm.get("value"):
            code = str(payload.get("persona_code", "HLPS")).upper().strip()
            if code not in PERSONAS:
                code = "HLPS"
            human_pct = int(payload["human_pct"])
            payload["metrics"] = [
                {"label": "年度含人量", "value": f"{human_pct}%"},
                {"label": "年度代号", "value": PERSONAS[code]["alias"]},
                {"label": str(tm["label"]), "value": str(tm["value"])},
            ]


def validate_quality(thinking_body: str | None, letter_body: str | None) -> list[str]:
    """程序化质量闸门：拦截偷懒缩水、0 表情白纸、以及擅自夹带免责声明章节。"""
    errors: list[str] = []
    if thinking_body is not None:
        compact_t = re.sub(r"\s+", "", thinking_body)
        if len(compact_t) < 300:
            errors.append(
                f"thinking.md 篇幅过短（当前仅 {len(compact_t)} 字，至少需要 300 字以上 / 5-8 段），请充分展开 ENTP 毒舌吐槽后再重新渲染。"
            )
        emoji_hits = len(EMOJI_RE.findall(thinking_body))
        if emoji_hits < 2:
            errors.append(
                f"thinking.md 情绪 Emoji 不足（当前仅 {emoji_hits} 个，至少需要 2 个以上，建议 4-6 个如 🙄😠🤡🫠😤🙃😅），请补充活人吐槽表情后再重新渲染。"
            )

    if letter_body is not None:
        compact_l = re.sub(r"\s+", "", letter_body)
        if len(compact_l) < 800:
            errors.append(
                f"letter.md 深度不足（当前仅 {len(compact_l)} 字，至少需要 800 字以上、建议 ≥1200 字），请围绕年度全景主线充分展开剖析后再重新渲染。"
            )
        for bad in FORBIDDEN_LETTER_PATTERNS:
            if bad in letter_body:
                errors.append(
                    f"letter.md 中检测到禁止出现的审计/免责声明表述「{bad}」，请删除该免责段以保持年终信沉浸感。"
                )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 Human% 2026 年度网页报告（含思维链彩蛋与 3:4 分享卡）")
    parser.add_argument("--json", required=True, help="元数据 JSON 字符串或 JSON 文件路径")
    parser.add_argument("--collected", default=None, help="v2 采集 JSON 路径。省略时只生成年度回顾")
    parser.add_argument("--thinking-file", default=None, help="可选：独立编写的思维链毒舌吐槽 Markdown/文本文件路径")
    parser.add_argument("--letter-file", default=None, help="可选：独立编写的深度年终复盘信 Markdown/文本文件路径")
    parser.add_argument("--thinking-seconds", type=int, default=None, help="可选：覆盖思维链显示的思考秒数（不传则按篇幅自动估算）")
    parser.add_argument("--output", default="human-percent-2026-report.html", help="输出 HTML 路径")
    parser.add_argument("--assets-dir", default=None, help="可选角色插画目录（默认自动寻找）")
    parser.add_argument("--skip-quality-check", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    raw = args.json.strip()
    payload = json.loads(raw) if raw.startswith("{") else json.loads(Path(raw).read_text(encoding="utf-8-sig"))

    if args.collected:
        collected_data = json.loads(Path(args.collected).read_text(encoding="utf-8-sig"))
        if not isinstance(collected_data, dict):
            parser.error("采集数据格式错误")
        apply_collected_defaults(payload, collected_data)
    else:
        payload.update(recap_only=True)

    t_body_check: str | None = None
    if args.thinking_file:
        t_body = Path(args.thinking_file).read_text(encoding="utf-8-sig").strip()
        t_body_check = t_body
        if t_body:
            existing = payload.get("thinking")
            seconds = (
                args.thinking_seconds
                or (existing.get("seconds") if isinstance(existing, dict) and existing.get("seconds") else None)
                or estimate_thinking_seconds(t_body)
            )
            payload["thinking"] = {"seconds": seconds, "body": t_body}

    l_body_check: str | None = None
    if args.letter_file:
        l_body = Path(args.letter_file).read_text(encoding="utf-8-sig").strip()
        l_body_check = l_body
        if l_body:
            payload["letter"] = l_body

    if not args.skip_quality_check and (t_body_check is not None or l_body_check is not None):
        q_errors = validate_quality(t_body_check, l_body_check)
        if q_errors:
            print("质量闸门未通过，请按以下提示修正后重新运行：", file=sys.stderr)
            for err in q_errors:
                print(f"- {err}", file=sys.stderr)
            return 2

    out_path = Path(args.output).expanduser().absolute()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_text = render_html(payload, assets_dir=args.assets_dir)
    base = out_path
    for i in range(1, 10001):
        try:
            with out_path.open("x", encoding="utf-8") as stream:
                stream.write(html_text)
            break
        except FileExistsError:
            out_path = base.with_name(f"{base.stem}-{i}{base.suffix}")
    else:
        parser.error("同名报告过多，请指定其他输出路径")
    print(f"已生成 Human% 年度网页报告: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
