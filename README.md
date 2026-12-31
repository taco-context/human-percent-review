# Human% · 2026 年度协作复盘 Skill

一个通用的 AI Agent 年度复盘 Skill，支持跨本地多项目（Git 仓库）与多款 AI 工具历史记录（Claude Code、Codex / Dot、Antigravity 等）自动采集分析，也可在纯对话环境下优雅降级为基于长期记忆复盘。

运行后自动生成一份 **单文件 MBTI 式年度网页报告**（含首屏人格档案、紧凑四维协作光谱、量化数据快照、AI 对话框年终复盘信、伪装成「已深度思考」折叠思维链的隐藏毒舌吐槽彩蛋，以及一键弹出的 3:4 脱敏小红书分享卡）。

---

## 快速安装

### 方式一：命令行一键安装（支持 Claude Code / Cursor / Codex / Antigravity 等）

```bash
npx skills add taco-context/human-percent-review
```

### 方式二：直接发给你的 AI Agent 安装

把下面这句话复制发给任意支持 Skill 的 Agent：

> 帮我安装这个 Skill：`https://github.com/taco-context/human-percent-review`，装完后用它给我做一份 2026 年度 Human% 协作复盘。

---

## 包含内容

```text
human-percent-review/
├── SKILL.md                      # 通用 Agent Skill 规范与测算标准
├── scripts/
│   ├── collect_year_data.py      # 零依赖只读采集脚本（跨本地 Git 仓库 + 多 AI 工具摘要）
│   └── render_report.py          # 单文件 HTML 网页报告 + 3:4 脱敏分享卡渲染器
└── assets/                       # 16 款官方协作人格插画（离线内联，零外链）
```

## 隐私说明

- 所有扫描与报告渲染均在本地完成，纯 Python 3 标准库实现，**不联网、不上传任何数据**。
- 采集脚本仅读取 Git 提交元数据（时间与 commit message）及本地 AI 工具的轻量会话摘要，**不读取 `.env`、密钥文件或代码正文**。
- 弹窗内的 3:4 分享卡已做脱敏处理，不含具体私密项目名与对话原话，可直接截图分享。
