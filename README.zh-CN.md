# MemoryCollector 中文说明

MemoryCollector 是一个本地优先、agent 辅助的 AI 记忆迁移工具。agent 挂载的 CLI 是 Codex、Claude Code、Cursor、GitHub Copilot 等 agent 的主要迁移入口：它会挂靠到一个用户已经登录、可见、可信的 Chrome，通过 CDP 从 source 模型提取最新的完整记忆快照，把运行证据保存在本地，再生成适配 target 模型的迁移 prompt，并注入到新的 target chat 中。本地网页是只做记忆管理的 UI，用来查看、筛选、排序和编辑已经保存的本地记录。

它不是聊天记录导出器。MemoryCollector 关注的是连续性迁移：把用户偏好、项目上下文、工作方式、长期自我认知等 durable memory 从一个 AI 产品带到另一个 AI 产品，同时不要求用户交出密码、cookie、token 或私密记忆给托管服务。

英文文档：[README.md](README.md)

Agent 发现入口：运行 `python -m memorycollector.cli capabilities` 或 `python -m memorycollector.cli capabilities --json`。完整能力地图见 [docs/agent-capabilities.md](docs/agent-capabilities.md)。

## 我们在做什么

- 所有数据默认只保存在本机，主要路径是 `data/` 和 `runtime/`。
- 默认使用 Chrome DevTools Protocol，复用用户可见浏览器里的真实登录态。
- 使用 provider profile 管理不同模型的 URL、selector、能力、状态和 onboarding 步骤，避免核心流程里堆大量条件分支。
- 生成 Pure Memory Package，在迁移前过滤 UI 噪声、提取元数据、重复行和非记忆 self-check 文本。
- CLI/API 输出 job 进度，包括当前阶段、已完成步骤、大致百分比和 JSONL pipeline log。
- CLI/API 在 onboarding 阶段引导用户完成安装、启动可信 Chrome、环境诊断、provider 登录准备、迁移和验证。
- 静态网页 UI 只用于 Memory Library 的浏览、筛选、排序、编辑和本地保存。
- 每次运行都会留下可审计证据：snapshot id、原始回答归档、prompt 文件、prompt metadata、JSONL pipeline log。
- 通过独立 integration 边界采集可选外部 app/MCP memory record，不把这部分逻辑混进 web LLM migration。

## 支持状态

MemoryCollector 的目标是可持续扩展到更多 web 端大模型，但当前支持级别必须说清楚：

| Provider | 状态 | 说明 |
| --- | --- | --- |
| ChatGPT | Verified | CDP 提取和 target 注入路径已验证。 |
| Gemini | Verified | CDP 提取和 target 注入已验证；可用时会尝试 settings import。 |
| DeepSeek | Verified | CDP 提取和 target 注入路径已验证。 |
| Claude | Experimental | 已有 profile，但生产化前需要重新验证 selector。 |
| Grok、Mistral、Copilot、Kimi、Qwen、Doubao、Perplexity、Poe、Yuanbao | Scaffold | 已纳入 profile/onboarding/扩展结构，仍需实测 DOM selector。 |
| Other Web LLM | Manual | 手动 capture 和 prompt transfer 兜底。 |

Provider 定义集中在 `src/memorycollector/provider_profiles.py`。新增模型时应先扩展这里，再补测试和真实迁移验证。

## 快速开始

### 1. 安装

前置要求：

- macOS、Linux 或 Windows 10/11。
- Python `3.11+`，并确保在 `PATH` 中。
- 一个 Chromium 家族浏览器。MemoryCollector 会按 Chrome、Edge、Brave、Arc、Vivaldi、Opera、Chromium 的顺序自动检测。Firefox 和 Safari 不支持，因为它们不暴露 Chrome DevTools Protocol。
- 如果从仓库安装，需要 Git。
- OpenCLI 是可选项；默认路径是 CDP。

Windows helper 安装：

Canonical path：`scripts/windows/setup_env.ps1`。

```powershell
git clone <repo-url> MemoryCollector
cd MemoryCollector
.\scripts\windows\setup_env.ps1
```

兼容 wrapper 仍然可用：

```powershell
.\scripts\setup_env.ps1
```

macOS/Linux 安装：

Canonical path：`scripts/unix/setup_env.sh`。

```bash
git clone <repo-url> MemoryCollector
cd MemoryCollector
./scripts/unix/setup_env.sh
```

Windows 也可以手动安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

本地 secrets 文件：

- MemoryCollector 现在会在 CLI 和 API 启动时自动加载仓库根目录下的 [local.env](local.env)。
- 如果同一个变量同时存在于进程环境和 `local.env`，优先使用进程环境里的值。
- `local.env` 已加入 git ignore，适合保存本机 token、MCP command 和其他机器相关 secret。

示例：

```powershell
MEMORYCOLLECTOR_MCP_GITHUB_COMMAND=npx --yes @modelcontextprotocol/server-github
GITHUB_PERSONAL_ACCESS_TOKEN=<你的 GitHub PAT>
MEMORYCOLLECTOR_GOOGLE_CLIENT_ID=<你的 Google OAuth desktop client id>
MEMORYCOLLECTOR_GOOGLE_CLIENT_SECRET=<你的 Google OAuth desktop client secret>
MEMORYCOLLECTOR_GOOGLE_REFRESH_TOKEN=<你的 Google OAuth refresh token>
```

### 2. 启动可信 Debug 浏览器

macOS/Linux：

```bash
./skills/memorycollector-skill/scripts/start_debug_chrome.sh
```

Windows：

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1
```

两个 helper 都会自动检测 Chromium 家族浏览器。如果要指定某个 binary：

```bash
./skills/memorycollector-skill/scripts/start_debug_chrome.sh --chrome-path "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1 -ChromePath "D:\Path\To\chrome.exe"
```

如果 `9222` 端口被占用：

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1 -Port 9333
python -m memorycollector.cli cdp-status --endpoint http://127.0.0.1:9333
```

默认使用项目隔离 profile：`runtime/debug-chrome-profile/`。只有在你明确想复用系统浏览器 cookies / 登录态时，才使用 macOS/Linux 的 `--use-default-profile` 或 Windows 的 `-UseDefaultProfile`，并且要先完全退出该浏览器。

在这个可见浏览器里打开 source provider 和所有 target provider，然后手动完成登录、MFA、CAPTCHA、可疑登录确认和账号选择。MemoryCollector 不会索取这些敏感信息。

### 3. 运行 onboarding 检查

```powershell
python -m memorycollector.cli onboarding --source-provider chatgpt --target-provider gemini --target-provider deepseek
python -m memorycollector.cli capabilities
python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollector.cli find-browser
python -m memorycollector.cli cdp-status
python -m memorycollector.cli check-logins --provider chatgpt --provider gemini --provider deepseek
python -m memorycollector.cli integrations
python -m memorycollector.cli probe-integration --connector github
python -m memorycollector.cli collect-integration --connector github --query memory --save
```

本地 API 也会通过 `POST /api/onboarding/checklist` 提供同样的准备清单。静态网页 UI 不提供提取、迁移、browser automation、handoff prompt 或 onboarding 控件。

### 4. 运行迁移

ChatGPT 到 Gemini 和 DeepSeek：

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Gemini 到 ChatGPT 和 DeepSeek：

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

每次迁移都应该在新的 provider chat 中完成提取和注入。如果 CLI 输出 `USER_ACTION_REQUIRED`，请在可见浏览器里完成它要求的人工步骤，然后重跑或继续同一条命令。常见阻塞包括登录、MFA、CAPTCHA、可疑登录确认、账号选择、缺少 chat input。

迁移守则：

- 默认 workflow 是 CDP-first，并在 `runtime/agent_runs/` 下写入 UTF-8 artifacts。
- 必须等 complete extraction 完成后，再构建或注入 prompts。
- 使用当前运行 newly printed snapshot_id，并用 `python -m memorycollector.cli snapshots --store data/memory_store.json` 确认时间戳。
- 每个 prompt file 旁边都要保留 prompt metadata。
- target 迁移优先使用生成的 `*_pure_memory_*.md` package；exact answers 只作为本地审计证据保存。
- 运行卡住或失败时检查 `pipeline_log=<path>`。
- 提取和注入都必须发生在 new chat 中。
- target provider 支持长期记忆或个性化时，要要求它 save durable memory。

### 5. 验证结果

```powershell
python -m memorycollector.cli snapshots --store data/memory_store.json
python -m memorycollector.cli verify-pipeline --store data/memory_store.json --snapshot-id <snapshot_id>
python -m memorycollector.cli memory-records --store data/memory_store.json --snapshot-id <snapshot_id>
```

只有当前运行打印出的 snapshot id 通过 `verify-pipeline` 后，才应该信任这次迁移结果。

## 架构

```text
Agent 入口
  -> python -m memorycollector.cli
  -> CDP-first web LLM 迁移
  -> 外部 app integration 采集
  -> 诊断、验证和 artifact 生成

FastAPI 本地服务
  -> agent 兼容 API routes
  -> 给静态页面使用的 Memory Library API

静态网页 UI
  -> 只做记忆管理的 UI
  -> 过滤、排序、编辑和保存本地记忆记录

存储边界
  -> data/memory_store.json 保存 web LLM snapshots
  -> data/integration_memory_store.json 保存外部 app records

Domain packages
  -> src/memorycollector/agent_surface/ 管 agent task、onboarding 和 capability discovery
  -> src/memorycollector/environment/ 管 local env、browser detection 和 CDP readiness
  -> src/memorycollector/local_memory/ 管 JSON stores 和 Memory Library adapter
  -> src/memorycollector/web_llm/ 管 provider profiles、questions、extraction、transfer 和 verification
  -> src/memorycollector/integrations/ 管外部 app 和 MCP connectors
  -> src/memorycollector/api/ 管 FastAPI route registration modules
```

Agent 入口：

- `python -m memorycollector.cli capabilities` 是新 agent 挂上项目后应该先跑的能力发现命令；[docs/agent-capabilities.md](docs/agent-capabilities.md) 也保存了同一份能力地图。
- `python -m memorycollector.cli migrate-fresh`、`cdp-collect`、`build-prompt` 和 `cdp-inject` 是 Codex、Claude Code、Cursor、Copilot 等 agent 的迁移路径。
- `python -m memorycollector.cli integrations`、`probe-integration` 和 `collect-integration --save` 是外部 app 记忆采集路径。
- `POST /api/agent/tasks`、`POST /api/onboarding/checklist`、`/api/automation/jobs`、`/api/migrations` 和 browser routes 继续保留给 API client 和回归测试使用，但静态网页不调用这些接口。

静态网页 UI：

- `static/` 下的页面只做 Memory Library 管理。
- 它不会启动 browser automation、采集 web LLM memory、生成 transfer prompt 或注入 target prompt。

Memory Library API：

- `GET /api/memory-library/sources`
- `GET /api/memory-library/records`
- `PATCH /api/memory-library/records/{memory_id}`

核心模块：

- `src/memorycollector/agent_surface/`：agent capability discovery、task instructions 和 onboarding；兼容 shim 保留在 `src/memorycollector/onboarding.py` 和 `src/memorycollector/agent_tasks.py`。
- `src/memorycollector/environment/`：local env loading、browser discovery 和 CDP readiness helpers。
- `src/memorycollector/local_memory/`：`data/memory_store.json`、`data/integration_memory_store.json` 和 Memory Library adapter。
- `src/memorycollector/web_llm/`：provider profiles、question packs、extraction、captures、transfer prompts、Pure Memory Package、freshness checks 和 verification。
- `src/memorycollector/provider_profiles.py`：provider URL、selector、capability、status、onboarding 和 settings import metadata 的兼容 shim。
- `src/memorycollector/memory_normalization.py`：Pure Memory Package 生成与噪声过滤的兼容 shim。
- `src/memorycollector/automation/jobs.py`：可序列化 job progress，供 CLI/API 轮询和回归测试使用。
- `src/memorycollector/api/`：catalog、agent workflows、integrations 和 Memory Library 的 FastAPI route registration modules。
- `src/memorycollector/integrations/`：外部 app/web/MCP-ready connector，包括 GitHub MCP/local git 和常见 app profile。
- `src/memorycollector/integrations/google_workspace.py`：Gmail 和 Google Calendar 的 Google OAuth/API connector，用于读取账号信息和使用记忆。
- `src/memorycollector/integration_memory.py`：独立 JSON store，保存外部来源 record 的 source id、时间戳、provenance，并做冲突安全 upsert。
- `src/memorycollector/memory_library.py`：把 web snapshot 和外部 integration record 合并成统一可编辑视图。
- `src/memorycollector/connectors/cdp.py`：可信 Chrome CDP connector。
- `src/memorycollector/connectors/web.py`：Playwright persistent-profile connector。
- `src/memorycollector/question_packs.py`：问题包，并为 scaffold provider 提供 generic fallback。
- `src/memorycollector/transfer.py`：target handoff prompt 和 settings import payload。
- `src/memorycollector/pipeline.py`：JSONL stage logging。
- `src/memorycollector/memory_backends/`：未来自研记忆系统可替换的 backend 边界。

## 新增 Provider

1. 在 `src/memorycollector/provider_profiles.py` 中新增 `ProviderAutomationProfile`。
2. 未端到端验证前，状态使用 `automation_status="scaffold"`。
3. 补充 start URL、new-chat selector、input selector、send selector、assistant response selector 和 onboarding notes。
4. 为 metadata 和 connector 行为补 focused test。
5. 真实跑通 CDP 迁移后，再把状态改为 `verified`。

Provider-specific settings import/export 应该是 capability 级 metadata，不应该在核心 workflow 里新增硬编码分支。

## 隐私与本地数据

MemoryCollector 是 local-first 工具。除非用户主动分享，否则私密记忆和运行产物只保存在本机。

敏感本地路径：

- `data/memory_store.json`：本地 snapshot registry 和记忆文本。
- `data/integration_memory_store.json`：可选外部 app/MCP memory record。
- `runtime/agent_runs/`：raw capture、exact answers、prompt files、prompt metadata、pipeline logs。
- `runtime/debug-chrome-profile/` 和浏览器 profiles。
- 手动调试生成的截图或日志。

这些路径默认被忽略。不要把真实记忆内容提交到仓库，也不要贴到 issue、测试、文档或 PR 中。对外只分享路径、snapshot id、数量、stage 名称和脱敏状态信息。

## Pure Memory 管理

MemoryCollector 把三层内容分开：

- Exact extracted answers：权威本地审计证据，不作为默认迁移表面。
- Pure Memory Package：过滤 UI 文本、retry metadata、checked-entry notes 和 self-check-only 内容后的去重记忆候选。
- Transfer prompts：target-specific 指令，优先使用 pure memory，并要求 target provider 只保存 durable items。

这样迁移内容更干净，同时仍保留足够本地证据用于调试提取质量。

## 本地记忆库

本地网页是只做记忆管理的 UI。它的 Memory Library 区域会把两个权威本地 store 合并成一个可编辑界面：

- 来自 `data/memory_store.json` 的 web LLM snapshots。
- 来自 `data/integration_memory_store.json` 的外部 app records。

记录可以按 source 和 store 过滤，按更新时间排序，并在网页里直接编辑保存。Snapshot 记录会写回 `data/memory_store.json`；integration 记录会写回 `data/integration_memory_store.json`。对应 Memory Library API 是 `GET /api/memory-library/sources`、`GET /api/memory-library/records` 和 `PATCH /api/memory-library/records/{memory_id}`。

## 未来集成

当前主线仍然是 web LLM memory 迁移。外部 app/MCP memory 是一个独立可选采集层，位于 `src/memorycollector/integrations/` 和 `src/memorycollector/integration_memory.py`。

早期 scaffold 文档里点名了 Slack、LinkedIn、Notion、Google Drive 和 Calendar；当前默认 connector 集合保留这些方向，并增加 GitHub enriched collection、Gmail、Google Calendar、Microsoft Teams、Outlook Mail、Jira 和 Linear。

默认 connector：

- GitHub
- Gmail
- Google Calendar
- Google Drive
- Notion
- Slack
- Microsoft Teams
- Outlook Mail
- LinkedIn
- Jira
- Linear

每个 connector 返回标准化 `IntegrationRecord`，并与 provider 页面自动化保持独立。记录可以保存到 `data/integration_memory_store.json`，包含 source id、record id、created/updated/collected 时间戳、source type、provenance、URL、title、text 和 metadata。

GitHub 有专用 connector。没有凭证时，它会在本地 git repo 中读取 remote、recent commits 和 commit frequency；配置 MCP command 后，还可以标准化 profile、starred repositories、repositories、events、issues、pull requests、commit counts 和 commit frequency。通过 `MEMORYCOLLECTOR_MCP_GITHUB_COMMAND` 等环境变量配置 MCP command；凭证留在 MCP server 或用户环境里，不通过 agent chat 传递。

Gmail 和 Google Calendar 现在是 Google API-first connector，并保留 MCP fallback。配置方式是：在 Google Cloud 中配置 OAuth consent screen，创建 Desktop OAuth client，启用 Gmail API 和 Google Calendar API，然后把短期 `MEMORYCOLLECTOR_GOOGLE_ACCESS_TOKEN` 或下面这组三个 refresh-token 相关变量写入 `local.env`：

```powershell
MEMORYCOLLECTOR_GOOGLE_CLIENT_ID=<你的 Google OAuth desktop client id>
MEMORYCOLLECTOR_GOOGLE_CLIENT_SECRET=<你的 Google OAuth desktop client secret>
MEMORYCOLLECTOR_GOOGLE_REFRESH_TOKEN=<你的 Google OAuth refresh token>
```

建议使用只读 scopes：

- Gmail：`https://www.googleapis.com/auth/gmail.readonly`
- Google Calendar：`https://www.googleapis.com/auth/calendar.calendarlist.readonly` 和 `https://www.googleapis.com/auth/calendar.events.readonly`

Gmail connector 会读取账号 profile 和邮件 metadata，可用 Gmail search query 控制范围。它保存 subject、headers、labels、date、snippet 和 thread id，不默认读取完整邮件正文。Calendar connector 会读取 calendar list metadata 和 primary calendar events，包括 event title、time、organizer、attendees、location/link，以及 API 返回的 description。这些会标准化成 durable usage-memory records，并可用 `--save` 保存。

Google 官方也提供 Google Workspace remote MCP servers，覆盖 Gmail 和 Calendar。它们适合 agent 工具调用，但目前需要 Google Cloud project、MCP service enablement、OAuth consent，以及支持 remote OAuth 的 MCP client。MemoryCollector 内置路径优先采用本地 OAuth/API，便于确定性采集和测试；如果配置了 stdio MCP client，仍可作为 fallback 使用。

如果你用的是官方 `@modelcontextprotocol/server-github`，MemoryCollector 不会弹浏览器授权窗，也不走 device-login。当前支持的接法是：在 MCP server 所在的同一环境中提供 GitHub Personal Access Token：

```powershell
$env:MEMORYCOLLECTOR_MCP_GITHUB_COMMAND = 'npx --yes @modelcontextprotocol/server-github'
$env:GITHUB_PERSONAL_ACCESS_TOKEN = '<你的 GitHub PAT>'
python -m memorycollector.cli probe-integration --connector github
```

现在 `probe-integration --connector github` 会输出 `auth_status`、`auth_account_login`、`auth_account_url`、`auth_scopes` 和 `auth_token_env`。当 `auth_status=authenticated` 时，`collect-integration --connector github` 即使不在本地 git repo 里，也可以基于当前已认证 GitHub 账号继续采集。

如果你不想设置系统级环境变量，也可以把同样的值写进 [local.env](local.env)，然后重启一次 MemoryCollector API 进程再测试。

采集并可选保存：

```powershell
python -m memorycollector.cli integrations
python -m memorycollector.cli probe-integration --connector github
python -m memorycollector.cli collect-integration --connector github --query memory
python -m memorycollector.cli collect-integration --connector github --query memory --save --integration-store data/integration_memory_store.json
python -m memorycollector.cli probe-integration --connector gmail
python -m memorycollector.cli collect-integration --connector gmail --query "durable decisions" --save
python -m memorycollector.cli collect-integration --connector google_calendar --query "upcoming deadlines" --save
```

API 也通过 `GET /api/integrations` 和 `POST /api/integrations/{connector_id}/collect` 暴露同样边界。发送 `{"query": "memory", "save": true}` 会把记录保存到本地 integration memory store。

接真实 MCP server 时，建议先跑 `probe-integration`，再跑 `collect-integration`。前者会检查 stdio command 是否配置、server 是否能启动，以及暴露出来的 tool 名称是否和 MemoryCollector 当前期望一致。

如果没有配置 MCP server，app connector 会返回 setup/status record，而不是失败或伪造数据。这让更宽的数字世界记忆层保持可测试，同时不影响 web LLM 迁移基本盘。

## 开发

修改 provider 架构时建议先跑 focused tests：

```powershell
python -m pytest tests/test_provider_profiles.py tests/test_api.py tests/test_cdp_connector.py tests/test_web_connector.py -q
```

跑完整测试：

```powershell
python -m pytest
```

安装检查：

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## 启动脚本

当前推荐工作方式是挂在 agent 下的 CLI/CDP workflow。可选本地 UI 启动脚本只放在 `scripts/windows/` 和 `scripts/unix/`，根目录启动器已经移除，避免外层文件夹混乱。

Canonical Windows scripts：

```powershell
.\scripts\windows\setup_env.ps1
.\scripts\windows\open_memorycollector.ps1
.\scripts\windows\start_memorycollector.ps1
.\scripts\windows\close_memorycollector.ps1
```

Canonical macOS/Linux scripts：

```bash
./scripts/unix/setup_env.sh
./scripts/unix/start_memorycollector.sh
```

也可以使用 Windows 双击脚本：

```text
scripts/windows/Open MemoryCollector.bat
scripts/windows/Close MemoryCollector.bat
```
