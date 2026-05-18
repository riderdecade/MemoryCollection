# MemoryCollector

MemoryCollector is a Windows-first local MVP for migrating durable memory between web LLM products. The current production path is CDP-first: it attaches to a visible, user-trusted Chrome session, extracts a fresh full memory snapshot from a source model, stores local traceable artifacts, builds transfer prompts, and injects them into new target chats.

The MVP focus is unchanged: migrate memory between large-model web apps such as Gemini, ChatGPT, DeepSeek, and later Claude, Kimi, and other providers. The architecture now also leaves explicit seams for future OpenHuman-style personal context connectors, including Slack, Gmail, LinkedIn, calendars, drives, and MCP servers, plus a replaceable memory backend for a future self-developed memory system.

OpenCLI is optional. The default migration path uses Chrome DevTools Protocol (CDP). OpenCLI remains useful only for explicit `--transport opencli` runs or legacy fallback helpers. Gemini `Import memory` is attempted through the visible CDP browser first.

## English Quickstart

Setup Checklist: complete these steps in order on a fresh machine before running a migration.

### 1. Prerequisites

Install these before running MemoryCollector on a fresh machine:

- Windows 10/11, or another machine that can run Python and Google Chrome.
- Python `3.11+` in `PATH`.
- Google Chrome. The default debug launcher expects `C:\Program Files\Google\Chrome\Application\chrome.exe`.
- Git, if installing from a repository checkout.
- OpenCLI is optional.

MemoryCollector never asks for passwords, tokens, cookies, or CAPTCHA answers. You complete login, MFA, CAPTCHA, account selection, and provider trust prompts manually in the visible browser.

### 2. Install

```powershell
git clone <repo-url> MemoryCollector
cd MemoryCollector
.\scripts\setup_env.ps1
```

The setup script creates `.venv`, installs the package in editable mode, installs dev/test dependencies, installs Playwright Chromium, and creates `data/` and `runtime/` when missing.

Manual setup is also supported:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

### 3. Start Trusted Debug Chrome

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1
```

If Chrome is installed elsewhere:

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1 -ChromePath "D:\Path\To\chrome.exe"
```

If port `9222` is busy:

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1 -Port 9333
python -m memorycollector.cli cdp-status --endpoint http://127.0.0.1:9333
```

Open the source provider and every target provider inside that visible Chrome, then log in manually.

### 4. Diagnose Setup

```powershell
python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollector.cli cdp-status
```

`doctor` checks Python, writable local paths, Chrome/CDP reachability, and optional OpenCLI status. OpenCLI may report unavailable without blocking the base CDP workflow.

### 5. Run Primary Migration Flows

Gemini to ChatGPT and DeepSeek:

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

ChatGPT to Gemini and DeepSeek:

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Each run should use new provider chats for extraction and injection. It writes a JSONL pipeline log, exact-answer archive, transfer package, prompt files, and prompt metadata under `runtime/agent_runs/`.

Migration guardrails: wait for complete extraction before building prompts, use the newly printed snapshot_id from the current run, keep prompt metadata next to every prompt file, inspect `pipeline_log=<path>` when debugging, write captures and prompts as UTF-8, always inject into a new chat, and ask the target provider to save durable memory where it supports long-term personalization.

### 6. Verify Before Trusting Results

```powershell
python -m memorycollector.cli snapshots --store data/memory_store.json
python -m memorycollector.cli verify-pipeline --store data/memory_store.json --snapshot-id <snapshot_id>
python -m memorycollector.cli memory-records --store data/memory_store.json --snapshot-id <snapshot_id>
```

If the CLI prints `USER_ACTION_REQUIRED`, complete the named manual step in the visible browser, then rerun or resume the same command. Common blockers are login, MFA, CAPTCHA, suspicious-login confirmation, account selection, or a missing chat input.

## 中文快速开始

从零配置清单：在新机器上请按本节顺序完成配置，再运行迁移。

### 1. 前置配置

在新机器上运行前，请先安装：

- Windows 10/11，或其他能运行 Python 和 Google Chrome 的系统。
- Python `3.11+`，并确保在 `PATH` 中。
- Google Chrome。默认启动器使用 `C:\Program Files\Google\Chrome\Application\chrome.exe`。
- 如果从仓库安装，需要 Git。
- OpenCLI 是可选项。

MemoryCollector 不会索取密码、token、cookie 或 CAPTCHA 答案。登录、MFA、CAPTCHA、账号选择、可疑设备确认等步骤必须由用户自己在可见浏览器里完成。

### 2. 安装

```powershell
git clone <repo-url> MemoryCollector
cd MemoryCollector
.\scripts\setup_env.ps1
```

这个脚本会创建 `.venv`、以 editable 模式安装项目、安装开发/测试依赖、安装 Playwright Chromium，并在缺失时创建 `data/` 和 `runtime/`。

也可以手动安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

### 3. 启动可信 Debug Chrome

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1
```

如果 Chrome 安装在其他位置：

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1 -ChromePath "D:\Path\To\chrome.exe"
```

如果 `9222` 端口被占用：

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1 -Port 9333
python -m memorycollector.cli cdp-status --endpoint http://127.0.0.1:9333
```

在这个可见 Chrome 中打开 source provider 和所有 target provider，并手动完成登录。

### 4. 诊断环境

```powershell
python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollector.cli cdp-status
```

`doctor` 会检查 Python、本地目录可写性、Chrome/CDP 可达性以及可选的 OpenCLI 状态。OpenCLI 不可用不会阻塞基础 CDP 迁移。

### 5. 运行两条主迁移链路

Gemini 到 ChatGPT 和 DeepSeek：

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

ChatGPT 到 Gemini 和 DeepSeek：

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

每次运行都应该在新的 provider chat 中完成提取和注入。运行产物包括 JSONL pipeline log、exact-answer archive、transfer package、prompt file 和 prompt metadata。

### 6. 信任结果前验证

```powershell
python -m memorycollector.cli snapshots --store data/memory_store.json
python -m memorycollector.cli verify-pipeline --store data/memory_store.json --snapshot-id <snapshot_id>
python -m memorycollector.cli memory-records --store data/memory_store.json --snapshot-id <snapshot_id>
```

如果 CLI 输出 `USER_ACTION_REQUIRED`，请在可见浏览器中完成它要求的人工步骤，然后重跑或继续同一条命令。常见阻塞包括登录、MFA、CAPTCHA、可疑登录确认、账号选择、缺少 chat input。

## Architecture

```text
CLI / FastAPI
  -> orchestration and pipeline logging
  -> connectors/              web LLM provider automation and manual capture
  -> integrations/            future external app/MCP context sources
  -> memory_backends/         replaceable memory backend seam
  -> storage.py               JSON snapshot store for the MVP
  -> transfer.py              handoff prompts and settings import text
```

Important modules:

- `src/memorycollector/cli.py`: CLI entry point, including `migrate-fresh`, `doctor`, `verify-pipeline`, `cdp-*`, and memory-record commands.
- `src/memorycollector/connectors/`: provider page automation and manual capture connectors.
- `src/memorycollector/integrations/`: future app/MCP source connector interface.
- `src/memorycollector/memory_backends/`: backend interface for current full snapshots and future self-memory systems.
- `src/memorycollector/memory_management.py`: traceable full-snapshot record view.
- `src/memorycollector/pipeline.py`: JSONL stage logging.
- `src/memorycollector/transfer.py`: target handoff prompt and Gemini settings import payload generation.
- `skills/memorycollector-skill/`: reusable agent instructions and debug Chrome helper.

## 架构说明

```text
CLI / FastAPI
  -> orchestration 与 pipeline logging
  -> connectors/              大模型 web 端自动化与手动 capture
  -> integrations/            未来外部 app / MCP 上下文来源
  -> memory_backends/         可替换记忆后端接口
  -> storage.py               MVP 阶段 JSON snapshot store
  -> transfer.py              迁移 prompt 与 settings import 文本
```

核心模块：

- `src/memorycollector/cli.py`：CLI 入口，包括 `migrate-fresh`、`doctor`、`verify-pipeline`、`cdp-*` 和 memory-record commands。
- `src/memorycollector/connectors/`：provider 页面自动化和手动 capture connector。
- `src/memorycollector/integrations/`：未来 app/MCP source connector 接口。
- `src/memorycollector/memory_backends/`：当前 full snapshot 与未来自研记忆系统的后端接口。
- `src/memorycollector/memory_management.py`：可追踪的 full-snapshot record 视图。
- `src/memorycollector/pipeline.py`：JSONL stage logging。
- `src/memorycollector/transfer.py`：target handoff prompt 和 Gemini settings import payload 生成。
- `skills/memorycollector-skill/`：可复用 agent 指南和 debug Chrome 启动脚本。

## Privacy And Local Data

MemoryCollector is local-first. Private memory and run artifacts stay on this machine unless the user shares them.

Sensitive local paths:

- `data/memory_store.json`: local snapshot registry and memory text.
- `runtime/agent_runs/`: raw captures, exact answers, prompt files, prompt metadata, and pipeline logs.
- `runtime/debug-chrome-profile/` and browser profiles.
- generated screenshots or logs from manual debugging.

These paths are ignored by default. Do not commit or paste real memory contents into issues, tests, docs, or pull requests. Share only paths, snapshot ids, counts, stage names, and redacted status messages.

## 隐私与本地数据

MemoryCollector 是 local-first 工具。除非用户主动分享，否则私密记忆和运行产物只保存在本机。

敏感本地路径：

- `data/memory_store.json`：本地 snapshot registry 和记忆文本。
- `runtime/agent_runs/`：raw capture、exact answers、prompt file、prompt metadata、pipeline log。
- `runtime/debug-chrome-profile/` 和浏览器 profile。
- 手动调试生成的截图或日志。

这些路径默认被 `.gitignore` 忽略。不要把真实记忆内容提交到仓库，也不要贴到 issue、测试、文档或 PR 中。对外报告时只使用路径、snapshot id、数量、stage 名称和脱敏状态信息。

## Future Integrations

The MVP migrates web LLM memory, but the project now reserves `src/memorycollector/integrations/` for future personal-context sources:

- Slack or Teams threads
- Gmail or Outlook messages
- LinkedIn profile/activity data
- calendars and meetings
- Google Drive, Notion, GitHub, CRM, or document stores
- MCP servers that expose personal or work context through tools

Future connectors should implement `IntegrationConnector` and return normalized `IntegrationRecord` objects. They should not write directly into provider automation or prompt code. A later orchestration layer can combine web LLM snapshots with external context records before handing them to a memory backend.

## 未来集成接口

当前 MVP 只做大模型 web 端记忆迁移，但项目已经在 `src/memorycollector/integrations/` 预留未来个人上下文来源接口：

- Slack 或 Teams 对话
- Gmail 或 Outlook 邮件
- LinkedIn profile/activity 数据
- 日历和会议
- Google Drive、Notion、GitHub、CRM 或文档系统
- 通过 MCP tools 暴露个人/工作上下文的 MCP servers

未来 connector 应实现 `IntegrationConnector`，并返回标准化的 `IntegrationRecord`。这些 connector 不应直接耦合 provider 页面自动化或 prompt 生成逻辑。后续 orchestration 层可以把 web LLM snapshot 与外部 context record 合并，再交给记忆后端。

## Memory Backend Seam

The current MVP stores full `MemorySnapshot` objects in a JSON file. This is intentional: full-snapshot migration is easier to verify and safer while provider behavior is still changing.

The future replacement point is `src/memorycollector/memory_backends/`:

- `MemoryBackend`: protocol for saving snapshots and reading traceable memory records.
- `FullSnapshotMemoryBackend`: current adapter over `JsonSnapshotStore` and `SnapshotMemoryManager`.

A future self-developed memory system can implement the same backend interface, then gradually add item-level memory APIs, vector indexes, graphs, confidence scores, provenance, permissions, and sync policies without rewriting the web LLM migration pipeline.

## 自研记忆系统接口

当前 MVP 把完整 `MemorySnapshot` 存到 JSON 文件中。这是有意保留的设计：在 provider 行为仍然频繁变化时，full-snapshot migration 更容易验证，也更安全。

未来替换位置是 `src/memorycollector/memory_backends/`：

- `MemoryBackend`：保存 snapshot、读取 traceable memory record 的协议。
- `FullSnapshotMemoryBackend`：当前基于 `JsonSnapshotStore` 和 `SnapshotMemoryManager` 的适配器。

未来自研记忆系统可以实现同一个 backend interface，然后逐步加入 item-level memory API、vector index、graph、confidence score、provenance、permission 和 sync policy，而不需要重写 web LLM 迁移 pipeline。

## Provider Extension

ChatGPT, Gemini, and DeepSeek are the current primary verification targets. Claude is already represented in provider metadata, and future providers such as Kimi should be added by extending provider metadata, question packs, URL/selectors, and targeted tests.

Provider additions should keep these rules:

- extraction and injection happen in new chats
- user login/trust checks remain manual
- CDP is the default browser path
- failures are explicit: `USER_ACTION_REQUIRED`, `failed`, or `timeout`
- provider-specific settings import/export is incremental, not the source of truth

## Provider 扩展

ChatGPT、Gemini、DeepSeek 是当前主验证目标。Claude 已经在 provider metadata 中预留，未来添加 Kimi 等模型时，应扩展 provider metadata、question pack、URL/selectors 和 targeted tests。

新增 provider 时要保持这些规则：

- 提取和注入都必须发生在新 chat 中。
- 登录和 trust check 仍由用户手动完成。
- CDP 是默认 browser path。
- 失败必须明确输出 `USER_ACTION_REQUIRED`、`failed` 或 `timeout`。
- provider-specific settings import/export 只是增量路径，不是 source of truth。

## Development

Run tests:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Run targeted tests while changing extension seams:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_integrations.py tests/test_memory_backends.py tests/test_readme_contract.py -q
```

Run packaging sanity check:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## Cleanup Policy

Safe to delete when cleaning a checkout:

- `build/`
- `.pytest_cache/`
- `src/memorycollector.egg-info/`
- `__pycache__/`
- `.ruff_cache/`

Keep unless you intentionally want to remove local evidence or private state:

- `data/`
- `runtime/`
- tests
- root startup scripts
- skill scripts

## Startup Scripts

User-friendly startup:

```powershell
.\open_memorycollector.ps1
```

Foreground development server:

```powershell
.\start_memorycollector.ps1
```

Close local service:

```powershell
.\close_memorycollector.ps1
```

Windows double-click wrappers are also available:

```text
Open MemoryCollector.bat
Close MemoryCollector.bat
```

## API Surface

- `GET /api/health`
- `GET /api/providers`
- `GET /api/question-packs`
- `POST /api/agent/tasks`
- `POST /api/captures`
- `GET /api/snapshots`
- `GET /api/snapshots/{snapshot_id}`
- `GET /api/memory/records`
- `GET /api/memory/records/{snapshot_id}`
- `POST /api/transfer`
- `POST /api/browser/open`
- `POST /api/browser/inject`
- `POST /api/automation/jobs`
- `GET /api/automation/jobs/{job_id}`
- `POST /api/migrations`
- `POST /api/service/shutdown`

## Open Source Files

- [CONTRIBUTING.md](CONTRIBUTING.md): setup, tests, PR expectations, privacy rules.
- [SECURITY.md](SECURITY.md): vulnerability reporting and sensitive data handling.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md): collaboration standards.
- [OPEN_SOURCE_CHECKLIST.md](OPEN_SOURCE_CHECKLIST.md): release checklist.
- [examples/README.md](examples/README.md): synthetic command examples.

## License

MemoryCollector is released under the [MIT License](LICENSE).
