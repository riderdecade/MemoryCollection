# MemoryCollection

MemoryCollection 设计为**挂载在 AI Agent 下使用**——用自然语言告诉 Agent 要做什么，它会执行 CLI、启动 Chrome、提取记忆、注入到目标 Provider。底层通过 CDP 协议连接到用户可见的 Chrome 浏览器。密码、Token、会话数据不出本机。

[English](README.md)

## 快速开始

把 `install/MC_skill_install.md` 发给任意 AI Agent，它会自动克隆仓库、创建 venv、安装依赖、启动 CDP Chrome 并验证环境。你只需要在 Chrome 弹出后登录各 LLM 账号。

或手动安装：

```powershell
# Windows
git clone https://github.com/riderdecade/MemoryCollection.git
cd MemoryCollection
.\install.ps1

# macOS / Linux
git clone https://github.com/riderdecade/MemoryCollection.git
cd MemoryCollection
bash ./install.sh
```

启动 CDP 浏览器并运行一次迁移：

```powershell
# 启动带远程调试端口的 Chrome
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1

# 环境检查
python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs

# 从 ChatGPT 迁移到 Gemini 和 DeepSeek
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

## 使用方式

安装完成后，用自然语言告诉 Agent 要做什么：

```text
# 在 LLM 之间迁移记忆
"把我的 ChatGPT 记忆提取出来，注入到 Gemini"

# 提取外部 App 记忆
"帮我收集 Notion 里标记为'研究'的页面"

# 查看记忆库
"列出所有已保存的记忆记录"

# 打开前端界面浏览和编辑
"打开 Memory Library 前端"
```

手动打开前端：

```powershell
python -m uvicorn memorycollection.app:app --host 127.0.0.1 --port 8766
# 然后访问 http://127.0.0.1:8766/
```

## 功能

两条独立工作流：

| 工作流 | 输入 | 输出 |
|--------|------|------|
| **Web LLM 迁移** | 通过 CDP 从源 LLM 提取的记忆 | 注入到目标 LLM 的持久化记忆 |
| **外部 App 记忆** | Notion、GitHub 等原始数据 | Agent 处理后保存为结构化记忆 |

所有数据本地存储（`data/`、`runtime/`）。Memory Library UI 在 `http://127.0.0.1:8766/`。

## Provider 支持

| Provider | 状态 | 能力 |
|----------|------|------|
| ChatGPT | Verified | collect + inject |
| Gemini | Verified | collect + inject + settings_import |
| DeepSeek | Verified | collect + inject |
| Kimi | Verified | collect + inject |
| Doubao | Verified | collect + inject |
| Grok | Verified | collect + inject |
| Claude | Experimental | collect + inject |
| Qwen | Experimental | collect + inject |
| Yuanbao | Experimental | collect + inject |
| Mistral、Copilot、Perplexity、Poe | Scaffold | Selector 待验证 |
| Other | Manual | 手动 capture + prompt transfer |

Provider 定义：`src/memorycollection/web_llm/provider_profiles.py`

## 外部 App

| App | 状态 | 认证方式 |
|-----|------|---------|
| Notion | Active | API Token 写入 `local.env` |
| GitHub | Active | PAT 写入 `local.env` |
| Gmail、Calendar、Drive、Slack、LinkedIn | Scaffold | MCP Server 或 OAuth |

```powershell
# 查看可用集成
python -m memorycollection.cli integrations

# 连接 App
python -m memorycollection.cli probe-integration --connector notion

# 提取记忆
python -m memorycollection.cli collect-memory --connector notion --query "研究笔记" --save
python -m memorycollection.cli collect-memory --connector github --query "Glucose" --save
```

配置指南：`linked_apps/notion.md`、`linked_apps/github.md`

## 安装脚本

| 文件 | 平台 | 说明 |
|------|------|------|
| `install.ps1` | Windows | 幂等 — venv、pip、Playwright、验证 |
| `install.sh` | macOS / Linux | 功能相同，纯 bash |
| `install/MC_skill_install.md` | 任意 Agent | Agent 读取后自动完成全部安装 |

## 架构

```
CLI / FastAPI / Static UI
  -> provider profiles       (web_llm/)
  -> CDP connector           (connectors/cdp.py)
  -> pure-memory pipeline    (memory_normalization.py)
  -> external app connectors (integrations/)
  -> local JSON stores       (local_memory/ + storage.py)
  -> memory bridge           (memory_bridge.py → HMS)
```

```
src/memorycollection/
├── web_llm/            Provider profile、question pack、transfer、extraction
├── integrations/       Notion、GitHub、Gmail、Slack connector
├── connectors/         CDP 和 manual 浏览器自动化
├── local_memory/       JSON 文件后端存储
├── agent_surface/      能力发现、Agent 任务生成
├── automation/         Job 状态机和 collector pipeline
├── memory_bridge.py    到外部记忆系统（HMS）的低耦合接口
├── cli.py              所有 CLI 命令
└── app.py              FastAPI 应用工厂
```

## Agent 支持

```powershell
python -m memorycollection.cli capabilities
python -m memorycollection.cli capabilities --json
```

| Agent | 挂载方式 |
|-------|---------|
| Codex、Cursor、Claude Code、Copilot | 从仓库终端执行 CLI |
| WorkBuddy、国产 workspace agent | 从仓库终端执行 CLI |
| Hermes、OpenClaw | CLI + MCP |

## API

```
GET  /api/health
GET  /api/providers
GET  /api/question-packs
POST /api/onboarding/checklist
GET  /api/integrations
GET  /api/integrations/{connector_id}/link
POST /api/integrations/{connector_id}/probe
POST /api/integrations/{connector_id}/collect
POST /api/agent/tasks
POST /api/captures
GET  /api/snapshots
GET  /api/memory-library/records
PATCH /api/memory-library/records/{memory_id}
DELETE /api/memory-library/records/{memory_id}
POST /api/transfer
POST /api/browser/open
POST /api/browser/inject
POST /api/automation/jobs
GET  /api/automation/jobs/{job_id}
POST /api/migrations
POST /api/service/shutdown
```

## 开发

```powershell
# 全量测试 (277 条)
python -m pytest

# 聚焦测试
python -m pytest tests/test_provider_profiles.py tests/test_cdp_connector.py -q

# Lint
python -m ruff check .
```

## 隐私

所有记忆数据和运行产物仅保存在本机。敏感路径：`data/`、`runtime/`、`local.env`。这些路径已被 Git 忽略。

## License

MIT — 详见 [LICENSE](LICENSE)。
