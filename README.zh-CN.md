# MemoryCollector 中文说明

MemoryCollector 是一个本地优先、agent 辅助的 AI 记忆迁移工具。它会挂靠到一个用户已经登录、可见、可信的 Chrome，通过 CDP 从 source 模型提取最新的完整记忆快照，把运行证据保存在本地，再生成适配 target 模型的迁移 prompt，并注入到新的 target chat 中。

它不是聊天记录导出器。MemoryCollector 关注的是连续性迁移：把用户偏好、项目上下文、工作方式、长期自我认知等 durable memory 从一个 AI 产品带到另一个 AI 产品，同时不要求用户交出密码、cookie、token 或私密记忆给托管服务。

英文文档：[README.md](README.md)

## 我们在做什么

- 所有数据默认只保存在本机，主要路径是 `data/` 和 `runtime/`。
- 默认使用 Chrome DevTools Protocol，复用用户可见浏览器里的真实登录态。
- 使用 provider profile 管理不同模型的 URL、selector、能力、状态和 onboarding 步骤，避免核心流程里堆大量条件分支。
- 生成 Pure Memory Package，在迁移前过滤 UI 噪声、提取元数据、重复行和非记忆 self-check 文本。
- 本地 UI 显示 job 进度，包括当前阶段、已完成步骤和大致百分比。
- 在 onboarding 阶段引导用户完成安装、启动可信 Chrome、环境诊断、provider 登录准备、迁移和验证。
- 每次运行都会留下可审计证据：snapshot id、原始回答归档、prompt 文件、prompt metadata、JSONL pipeline log。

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

```powershell
git clone <repo-url> MemoryCollector
cd MemoryCollector
.\scripts\setup_env.ps1
```

macOS/Linux 安装：

```bash
git clone <repo-url> MemoryCollector
cd MemoryCollector
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium
```

Windows 也可以手动安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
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
python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollector.cli find-browser
python -m memorycollector.cli cdp-status
python -m memorycollector.cli check-logins --provider chatgpt --provider gemini --provider deepseek
python -m memorycollector.cli integrations
python -m memorycollector.cli collect-integration --connector github --query memory
```

本地 UI 也会通过 `POST /api/onboarding/checklist` 展示同样的准备清单。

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
CLI / FastAPI / Static UI
  -> onboarding checklist 和 agent task 生成
  -> orchestration 与 pipeline logging
  -> provider profiles 作为 provider metadata 的单一来源
  -> pure-memory normalization 在迁移前过滤噪声
  -> connectors/ 负责 CDP、web automation 和 manual capture
  -> transfer.py 负责 target prompts 和 settings import text
  -> storage.py 与 memory_backends/ 负责本地可追踪记录
  -> integrations/ 预留 app、web、MCP-ready 个人上下文来源
```

核心模块：

- `src/memorycollector/provider_profiles.py`：provider URL、selector、capability、status、onboarding 和 settings import metadata。
- `src/memorycollector/memory_normalization.py`：Pure Memory Package 生成与噪声过滤。
- `src/memorycollector/onboarding.py`：安装和迁移准备清单。
- `src/memorycollector/automation/jobs.py`：可序列化 job progress，供 UI 轮询显示。
- `src/memorycollector/integrations/`：外部 app/web/MCP-ready connector，包括本地 GitHub connector。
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

## 未来集成

当前 MVP 迁移 web LLM memory。项目也在 `src/memorycollector/integrations/` 预留未来个人上下文来源：

- Slack 或 Teams 对话
- Gmail 或 Outlook 邮件
- LinkedIn profile 或 activity 数据
- 日历和会议
- Google Drive、Notion、GitHub、CRM 或文档系统
- 通过 MCP tools 暴露个人或工作上下文的 MCP servers

未来 connector 应返回标准化 integration records，并与 provider 页面自动化保持独立。之后的 orchestration 层可以把 web LLM snapshot 和外部上下文合并，再交给 memory backend。

当前可测试的 scaffold 包含一个不需要 token 的 GitHub connector，会读取本地 git metadata：

```powershell
python -m memorycollector.cli integrations
python -m memorycollector.cli collect-integration --connector github --query memory
```

API 也暴露同一个边界：`GET /api/integrations` 和 `POST /api/integrations/{connector_id}/collect`。

默认 MCP-ready scaffold connector 现在包括 GitHub、Slack、LinkedIn、Notion、Google Drive 和 Calendar。GitHub 当前可以读取本地 git metadata；其他 connector 在用户接入对应 MCP server 或 API adapter 前只返回 setup record，不会伪造外部数据。这让产品边界从 web LLM memory 扩展到全量数字世界记忆，同时保持诚实和可测试。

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

当前推荐工作方式是挂在 agent 下的 CLI/CDP workflow。下面这些脚本只是本地 UI 的可选便利入口，不是 Claude Code、Codex、Copilot 等 agent 迁移任务的主路径。

```powershell
.\open_memorycollector.ps1
.\start_memorycollector.ps1
.\close_memorycollector.ps1
```

也可以使用 Windows 双击脚本：

```text
Open MemoryCollector.bat
Close MemoryCollector.bat
```
