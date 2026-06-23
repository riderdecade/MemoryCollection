# MemoryCollection 中文说明

MemoryCollection 是一个本地优先、agent 辅助的 AI 记忆迁移与记忆库管理工具。它帮助用户把长期偏好、项目上下文、工作方式和可复用自我知识，在 Web LLM 产品和本地个人上下文来源之间迁移，同时不把浏览器会话、token、cookie 或私密记忆交给托管服务。

它不是聊天记录导出器。MemoryCollection 关注的是连续性迁移：收集像记忆一样长期有用的事实，保留本地审计证据，生成 Pure Memory Package，并为 agent 提供稳定的 CLI/API 表面来执行迁移、验证和外部 app 记忆抓取。

英文文档：[README.md](README.md)

MemoryCollection 面向两类读者：

- 普通用户通过本地 Memory Library UI 查看、编辑和删除本机记忆记录。
- Agent 通过 CLI/API 执行浏览器准备、provider onboarding、记忆提取、注入、验证和外部 app 记忆抓取。

## 亮点

- 本地优先：默认写入 `data/` 和 `runtime/`，不需要托管后端。
- CDP-first 浏览器自动化：复用用户可见 Chrome 中的真实登录态，登录、MFA、CAPTCHA 和账号选择都由用户自己完成。
- Agent 挂载工作流：迁移、onboarding、integration collection 等工作流属于 CLI/API，不塞进前端控制台。
- 静态网页 UI 保持克制：只做 Memory Library 查看和编辑。
- Provider profile 集中描述 Web LLM 的 URL、selector、状态、onboarding 和注入能力，避免核心流程里堆条件分支。
- Pure Memory Package 在迁移前过滤 UI 噪声、提取元数据、重复行和非记忆 self-check 文本。
- automation job 进度可观测，包括阶段、完成步骤和大致百分比。
- 每次运行都保留审计产物：snapshot id、raw answer archive、prompt files、prompt metadata、JSONL pipeline logs 和标准化 memory records。
- 外部 app integration 可以把 GitHub、Notion 等个人上下文写入同一套 Memory Library。

## 支持状态

MemoryCollection 可以扩展到更多 Web LLM，但支持等级必须诚实。只有在已登录、用户可控的 Chrome 会话中真实跑通过 source extraction 和 target injection 后，provider 才应该标记为 verified。

| Provider | 状态 | 说明 |
| --- | --- | --- |
| ChatGPT | Verified | 支持 CDP 提取和 target 注入。 |
| Gemini | Verified | 支持 CDP 提取和 target 注入；可用时会尝试 settings import。 |
| DeepSeek | Verified | 支持 CDP 提取和 target 注入。 |
| Kimi、Doubao | Verified | 国内 provider profile，已具备真实 CDP-first source 和 target 流程。 |
| Qwen、Yuanbao | Experimental | 已有 selector contract 和合成测试；生产使用前需要真实 CDP 矩阵验证。 |
| Claude | Experimental | 已有 profile，目标环境中仍需验证 selector。 |
| Grok、Mistral、Copilot、Perplexity、Poe | Scaffold | 扩展点可见，但 selector 需要实测。 |
| Other Web LLM | Manual | 手动 capture 和 prompt transfer 兜底。 |

Provider 定义集中在 `src/memorycollection/provider_profiles.py`。新增 provider 应先标记为 `scaffold`，补 focused tests，再通过可复现端到端检查后提升为 `verified`。

国内 provider 的验收示例包括 Kimi 到 ChatGPT、Gemini、DeepSeek 和 Doubao，以及 ChatGPT 到 Gemini 和 DeepSeek。这些矩阵是复现样例，不是信任锚点；开源用户应在自己的登录浏览器中重跑命令，并以本机 `verify-pipeline` 结果为准。

## 快速开始

### 1. 安装

前置要求：

- Python `3.11+`
- Google Chrome
- 如果从仓库安装，需要 Git
- Windows PowerShell、macOS shell 或 Linux shell
- OpenCLI 是可选项；默认自动化路径是 CDP

Windows：

```powershell
git clone <repo-url> MemoryCollection
cd MemoryCollection
.\scripts\windows\setup_env.ps1
```

macOS/Linux：

```bash
git clone <repo-url> MemoryCollection
cd MemoryCollection
./scripts/unix/setup_env.sh
```

手动安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

### 2. 启动可信 Chrome

Windows：

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1
```

macOS/Linux：

```bash
./skills/memorycollection-skill/scripts/start_debug_chrome.sh
```

如果 Chrome 不在默认路径：

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1 -ChromePath "D:\Path\To\chrome.exe"
```

如果 `9222` 端口被占用：

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1 -Port 9333
python -m memorycollection.cli cdp-status --endpoint http://127.0.0.1:9333
```

在这个可见 Chrome 中打开 source provider 和 target provider。登录、MFA、CAPTCHA、账号选择和可疑登录确认都由用户手动完成。CLI 输出 `USER_ACTION_REQUIRED` 时，请在浏览器里完成它说明的动作，然后重跑或继续命令；agent 的提示应包含 what the user must do 和 how to continue。

### 3. 运行检查

```powershell
python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollection.cli find-browser
python -m memorycollection.cli cdp-status
python -m memorycollection.cli onboarding --source-provider chatgpt --target-provider gemini --target-provider deepseek
python -m memorycollection.cli check-logins --provider chatgpt --provider gemini --provider deepseek
python -m memorycollection.cli integrations
python -m memorycollection.cli collect-integration --connector github --query memory
```

国内 provider 准备检查示例：

```powershell
python -m memorycollection.cli onboarding --source-provider kimi --target-provider deepseek --target-provider doubao --target-provider qwen --target-provider yuanbao
```

### 4. 运行迁移

ChatGPT 到 Gemini 和 DeepSeek：

```powershell
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Gemini 到 ChatGPT 和 DeepSeek：

```powershell
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

国内矩阵示例：

```powershell
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider kimi --target-provider chatgpt --target-provider gemini --target-provider deepseek --target-provider doubao --raw-dir runtime/agent_runs --transport cdp
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider doubao --target-provider deepseek --target-provider kimi --raw-dir runtime/agent_runs --transport cdp
```

每次迁移都应该使用新的 provider chat 来做提取和注入。运行卡住时检查 `pipeline_log=<path>`。当 agent 自己打开的页面会混淆后续 provider 选择或 CDP 交互时，应关闭 agent 自己打开且不再需要的页面；不要擅自关闭用户自己的页面。

迁移守则：

- 默认 workflow 是 CDP-first，并在 `runtime/agent_runs/` 下写入可读 UTF-8 artifacts。
- 必须等 complete extraction 完成后，再构建或注入 prompts。
- 使用当前运行 newly printed snapshot_id，并用 `python -m memorycollection.cli snapshots --store data/memory_store.json` 确认。
- 每个 prompt file 旁边都保留 prompt metadata。
- 提取和注入都应发生在 new chat 中。
- target provider 支持长期记忆或个性化时，要要求它 save durable memory。

### 5. 验证结果

```powershell
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli verify-pipeline --store data/memory_store.json --snapshot-id <snapshot_id>
python -m memorycollection.cli memory-records --store data/memory_store.json --snapshot-id <snapshot_id>
```

只有当前运行的 snapshot id 通过 `verify-pipeline` 后，才应该信任这次迁移。

## Memory Library UI

启动本地 app：

```powershell
python -m uvicorn memorycollection.app:app --host 127.0.0.1 --port 8766
```

打开 `http://127.0.0.1:8766/`。静态网页 UI 故意很窄，只展示全量 Memory Library，并允许编辑或删除本地记忆记录。迁移工作流、provider onboarding、浏览器自动化和 integration collection 都应由 agent 通过 CLI/API 执行，而不是作为通用前端按钮暴露。

Memory Library 可以按来源筛选、按时间段筛选、按来源或时间分组，也可以切换最新优先或最旧优先排序。Windows 用户可以直接双击 `Open MemoryCollection.bat` 一键启动；脚本会在需要时启动本地 app 并打开浏览器。

## 外部 App 记忆

外部 app connector 会把标准化记录写入 `data/integration_memory_store.json`，然后 Memory Library API 把它们和 Web LLM snapshot 一起展示。

当前 direct/scaffold connector 包括 GitHub、Gmail、Google Calendar、Notion、Slack、LinkedIn、Google Drive 和 Calendar。GitHub 可以读取本地 git metadata，也可以在有 token 时按项目 query 抓取仓库 README、metadata 和 commit 摘要。Notion 可以通过真实 Notion API token 抓取页面、数据库、数据库行和 page block 内容。

```powershell
python -m memorycollection.cli probe-integration --connector github
python -m memorycollection.cli collect-integration --connector github --query finchat --save
python -m memorycollection.cli probe-integration --connector notion
python -m memorycollection.cli collect-integration --connector notion --query 申请季 --save
```

GitHub 和 Notion 凭证保存在仓库本地 `local.env` 中。GitHub 使用 `GITHUB_PERSONAL_ACCESS_TOKEN`，Notion 使用 `NOTION_API_TOKEN`。不要提交这个文件。有 GitHub token 时，`finchat` 这类项目 query 会优先在 authenticated user 的仓库里搜索，再退回 GitHub public search。

linked app 的 setup 指南故意放在仓库根下，而不是内部 `docs/` 树里，这样用户和挂载 agent 都能直接找到。入口从 `linked_apps/README.zh-CN.md` 开始，GitHub 和 Notion 的具体步骤分别在 `linked_apps/github.zh-CN.md` 和 `linked_apps/notion.zh-CN.md`。这些路径也应该通过 `/api/integrations` 的 connector metadata 暴露出来。

未来 connector 应实现 `IntegrationConnector` 边界，返回标准化 `IntegrationRecord`，并与 Web LLM 页面自动化保持独立。Slack、LinkedIn、Notion、Google Drive 和 Calendar 仍属于默认 external-app surface，即使某些 connector 目前只是 MCP-ready scaffold。

## 架构

主要表面：

- Agent surface：面向 Codex、Cursor、Claude Code、GitHub Copilot、WorkBuddy、domestic_workspace_agent、Hermes-style agents 和 OpenClaw-style agents 的 CLI/API。
- Static web UI：只做本地 Memory Library 管理。
- Memory Library API：`GET /api/memory-library/sources`、`GET /api/memory-library/records`、`GET /api/memory-library/records/{memory_id}`、`PATCH /api/memory-library/records/{memory_id}` 和 `DELETE /api/memory-library/records/{memory_id}`。

```text
CLI / FastAPI / Static UI
  -> provider profiles for browser behavior
  -> CDP and web automation connectors
  -> orchestration, pipeline logging, and verification
  -> pure-memory normalization before migration
  -> integrations/ for app, web, and MCP-ready context sources
  -> storage.py, local_memory/, and memory_backends/ for local records
```

关键模块：

- `src/memorycollection/provider_profiles.py`：provider URL、selector、status、onboarding、source extraction、target injection 和 settings import metadata。
- `src/memorycollection/agent_surface/products.py`：agent 产品 profile 和挂载说明。
- `src/memorycollection/memory_normalization.py`：Pure Memory Package 生成与噪声过滤。
- `src/memorycollection/automation/jobs.py`：automation task 的可序列化 job 进度。
- `src/memorycollection/integrations/`：外部 app 和 MCP-ready connectors。
- `src/memorycollection/connectors/cdp.py`：可信 Chrome CDP connector。
- `src/memorycollection/connectors/web.py`：Playwright persistent-profile connector。
- `src/memorycollection/transfer.py`：target handoff prompt 和 settings import payload。
- `src/memorycollection/pipeline.py`：JSONL pipeline logging。
- `src/memorycollection/memory_backends/`：未来自研记忆系统可替换的 backend 边界。

## Agent 产品支持

MemoryCollection 通过以下命令暴露 agent-facing capabilities：

```powershell
python -m memorycollection.cli capabilities
python -m memorycollection.cli capabilities --json
```

当前 product profile 包括 Codex、Cursor、Claude Code / cc、GitHub Copilot Chat、WorkBuddy、`domestic_workspace_agent`、通用 `cn_agent_shell`、Hermes-style agents 和 OpenClaw-style agents。

| Agent 产品 | 状态 | 挂载方式 | 说明 |
| --- | --- | --- | --- |
| Codex | Verified | `repo_cli_workspace` | 从仓库终端运行稳定 CLI/API。 |
| Cursor | Verified | `editor_terminal_workspace` | 读取 repo，并通过编辑器终端执行同一套命令。 |
| Claude Code / cc | Verified | `repo_cli_workspace` | 应优先使用 MemoryCollection 命令，而不是临时手写 browser script。 |
| GitHub Copilot Chat | Verified | `editor_terminal_workspace` | 读取 capability JSON，并通过 VS Code terminal 执行命令。 |
| WorkBuddy | Adapter-ready | `repo_cli_workspace` | 面向国产 agent 的 repo access + command execution profile。 |
| `domestic_workspace_agent` / `cn_agent_shell` | Adapter-ready | `repo_cli_workspace` | 面向具备 repo 读取和本地命令执行能力的通用国产 agent family。 |
| Hermes / OpenClaw-style agents | Adapter-ready | `repo_cli_workspace` | 面向 agent shell 和 repo-mounted harness 的通用 profile。 |

Agent 产品支持和 provider 支持是两条边界：`AgentProductProfile` 描述 agent 如何发现和执行 MemoryCollection；`ProviderAutomationProfile` 描述 Web LLM 页面如何交互；`IntegrationConnector` 描述外部 app 记忆如何收集。

## 新增 Provider 和 Connector

新增 Web LLM provider：

1. 在 `src/memorycollection/provider_profiles.py` 中新增 `ProviderAutomationProfile`。
2. 端到端验证前使用 `automation_status="scaffold"`。
3. 添加 start URL、new-chat selector、input selector、send selector、assistant response selector 和 onboarding notes。
4. 为 metadata 与 connector 行为补 focused tests。
5. 跑通真实 CDP migration 后，再把状态改成 `verified`。

新增外部 app connector：

1. 在 `src/memorycollection/integrations/` 下实现 `IntegrationConnector`。
2. 返回稳定的 `source_id`、`record_id`、title、text、URL 和 metadata。
3. 凭证放在 local env file 或用户自己的 secret store 中。
4. 用 fake API response 写单元测试，再补 CLI/API smoke path。
5. 不要把 app 记忆抓取和 Web LLM provider 自动化混在一起。

## 隐私与本地数据

MemoryCollection 是 local-first 工具。除非用户主动分享，否则私密记忆和运行产物只保存在用户机器上。

敏感本地路径：

- `data/memory_store.json`：本地 snapshot registry 和记忆文本。
- `data/integration_memory_store.json`：标准化外部 app 记忆记录。
- `runtime/agent_runs/`：raw captures、exact answers、prompt files、prompt metadata 和 pipeline logs。
- `runtime/debug-chrome-profile/` 和浏览器 profiles。
- `local.env`：GitHub、Notion 等本地 integration token。
- 手动调试产生的截图或日志。

这些路径默认应被忽略。不要把真实记忆内容提交到仓库、issue、测试、文档或 PR。对外交流优先分享脱敏状态、路径、数量、stage 名称和可复现命令。

## Pure Memory 管理

MemoryCollection 把三层内容分开：

- Exact extracted answers：权威本地审计证据，不作为默认迁移表面。
- Pure Memory Package：过滤 UI 文本、retry metadata、checked-entry notes 和 self-check-only 内容后的去重 durable memory candidates。
- Transfer prompts：target-specific 指令，要求 target provider 只保存 durable、用户认可的记忆。

这种分层让迁移更容易验证，同时保留足够本地证据来调试提取质量。

## 未来集成

项目在 `src/memorycollection/integrations/` 为 Web LLM 之外的个人上下文来源预留扩展空间，包括：

- Slack 或 Microsoft Teams threads
- Gmail 或 Outlook messages
- LinkedIn profile 或 activity data
- calendars 和 meetings
- Google Drive、Notion、GitHub、CRM 和文档系统
- 通过 MCP tools 暴露个人或工作上下文的 MCP servers
- 面向自研记忆系统或本地记忆系统的 custom memory_backends

API 通过 `GET /api/integrations` 和 `POST /api/integrations/{connector_id}/collect` 暴露 integration 边界。

## API Surface

- `GET /api/health`
- `GET /api/providers`
- `GET /api/question-packs`
- `POST /api/onboarding/checklist`
- `GET /api/integrations`
- `GET /api/integrations/{connector_id}/link`
- `PUT /api/integrations/{connector_id}/link`
- `POST /api/integrations/{connector_id}/probe`
- `POST /api/integrations/{connector_id}/collect`
- `POST /api/agent/tasks`
- `POST /api/captures`
- `GET /api/snapshots`
- `GET /api/snapshots/{snapshot_id}`
- `GET /api/memory/records`
- `GET /api/memory/records/{snapshot_id}`
- `GET /api/memory-library/records`
- `GET /api/memory-library/records/{memory_id}`
- `PATCH /api/memory-library/records/{memory_id}`
- `DELETE /api/memory-library/records/{memory_id}`
- `POST /api/transfer`
- `POST /api/browser/open`
- `POST /api/browser/inject`
- `POST /api/automation/jobs`
- `GET /api/automation/jobs/{job_id}`
- `POST /api/migrations`
- `POST /api/service/shutdown`

`GET /api/memory-library/records` 面向本地 UI 做了轻量化，默认不返回完整 `text` 和较大的 `metadata`。审计或导出流程需要完整载荷时，可以使用 `include_text=true`、`include_metadata=true`，或调用单条记录详情路由。

## 开发

修改 provider 架构时建议先跑 focused tests：

```powershell
python -m pytest tests/test_provider_profiles.py tests/test_api.py tests/test_cdp_connector.py tests/test_web_connector.py -q
python -m pytest tests/test_provider_profiles.py tests/test_web_connector.py tests/test_transfer.py tests/test_cli.py::test_cli_capabilities_outputs_agent_discovery_json -q
```

跑完整测试：

```powershell
python -m pytest
```

跑 lint：

```powershell
python -m ruff check .
```

安装检查：

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

启动脚本：

```powershell
.\open_memorycollection.ps1
.\start_memorycollection.ps1
.\close_memorycollection.ps1
```

Windows 双击脚本：

```text
Open MemoryCollection.bat
Close MemoryCollection.bat
```

## License

MemoryCollection 使用 [MIT License](LICENSE) 发布。
