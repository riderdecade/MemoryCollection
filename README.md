# MemoryCollection

MemoryCollection is a local-first, agent-assisted toolkit for moving durable AI memory between web LLM products and local personal-context sources. It helps users preserve preferences, project context, working style, and long-lived self-knowledge without sending browser sessions, tokens, or private memory to a hosted migration service.

MemoryCollection is not a chat exporter. It focuses on continuity: collecting memory-like facts, keeping local audit evidence, normalizing the result into a Pure Memory Package, and giving agents a stable CLI/API surface for migration and verification.

Chinese documentation: [README.zh-CN.md](README.zh-CN.md)

MemoryCollection has two audiences:

- Users get a local Memory Library UI for reviewing and editing the memory records collected on their machine.
- Agents get a stable CLI/API surface for browser setup, provider onboarding, extraction, injection, verification, and external app collection.

## Highlights

- Local-first storage under `data/` and `runtime/`, with no hosted backend required.
- CDP-first browser automation through a visible Chrome session, so login, MFA, CAPTCHA, and account selection stay under user control.
- Agent-mounted workflows through the CLI and API; the static frontend is intentionally limited to Memory Library viewing and editing.
- Provider profiles for web LLMs instead of scattered provider-specific branches.
- A Pure Memory Package pipeline that filters UI noise, extraction metadata, duplicate lines, and non-memory self-check text before transfer.
- Observable job progress for automation jobs, including stage, completed steps, and approximate percentage.
- Auditable artifacts: snapshot ids, raw-answer archives, prompt files, prompt metadata, JSONL pipeline logs, and normalized memory records.
- External app integrations for local context sources such as GitHub and Notion, exposed through the same memory-library boundary.

## Provider Support

MemoryCollection can grow across web LLMs, but support levels are explicit. A provider should only be marked verified after a real source extraction and target injection path has been exercised in a logged-in, user-controlled Chrome session.

| Provider | Status | Notes |
| --- | --- | --- |
| ChatGPT | Verified | CDP extraction and target injection path supported. |
| Gemini | Verified | CDP extraction and target injection path supported; settings import is attempted when available. |
| DeepSeek | Verified | CDP extraction and target injection path supported. |
| Kimi, Doubao | Verified | Domestic provider profiles with real CDP-first source and target flows. |
| Qwen, Yuanbao | Experimental | Selector contracts and synthetic coverage exist; run real CDP matrix checks before production use. |
| Claude | Experimental | Profile exists; selectors should be validated in the target environment. |
| Grok, Mistral, Copilot, Perplexity, Poe | Scaffold | Extension points are visible; selectors need validation. |
| Other Web LLM | Manual | Manual capture and prompt transfer fallback. |

Provider definitions live in `src/memorycollection/provider_profiles.py`. New providers should start as `scaffold`, include focused tests, and move to `verified` only after a reproducible end-to-end check.

Example acceptance coverage for domestic providers includes Kimi to ChatGPT, Gemini, DeepSeek, and Doubao, plus ChatGPT to Gemini and DeepSeek. These matrices are useful examples, not trust anchors; users should rerun the same commands in their own logged-in browser session.

## Quickstart

### 1. Install

Requirements:

- Python `3.11+`
- Google Chrome
- Git, if installing from a repository checkout
- Windows PowerShell, macOS shell, or Linux shell
- OpenCLI is optional. The default automation path is CDP.

Windows:

```powershell
git clone <repo-url> MemoryCollection
cd MemoryCollection
.\scripts\windows\setup_env.ps1
```

macOS/Linux:

```bash
git clone <repo-url> MemoryCollection
cd MemoryCollection
./scripts/unix/setup_env.sh
```

Manual setup:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

### 2. Start Trusted Chrome

Windows:

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1
```

macOS/Linux:

```bash
./skills/memorycollection-skill/scripts/start_debug_chrome.sh
```

If Chrome is installed outside the default location:

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1 -ChromePath "D:\Path\To\chrome.exe"
```

If port `9222` is busy:

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1 -Port 9333
python -m memorycollection.cli cdp-status --endpoint http://127.0.0.1:9333
```

Open the source provider and target providers in that visible Chrome session. Complete login, MFA, CAPTCHA, account selection, and suspicious-login checks manually. When MemoryCollection reports `USER_ACTION_REQUIRED`, finish the requested step in the browser and rerun or resume the command.

### 3. Run Checks

```powershell
python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollection.cli find-browser
python -m memorycollection.cli cdp-status
python -m memorycollection.cli onboarding --source-provider chatgpt --target-provider gemini --target-provider deepseek
python -m memorycollection.cli check-logins --provider chatgpt --provider gemini --provider deepseek
python -m memorycollection.cli integrations
python -m memorycollection.cli collect-integration --connector github --query memory
```

Domestic provider readiness example:

```powershell
python -m memorycollection.cli onboarding --source-provider kimi --target-provider deepseek --target-provider doubao --target-provider qwen --target-provider yuanbao
```

### 4. Run A Migration

ChatGPT to Gemini and DeepSeek:

```powershell
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Gemini to ChatGPT and DeepSeek:

```powershell
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Domestic matrix examples:

```powershell
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider kimi --target-provider chatgpt --target-provider gemini --target-provider deepseek --target-provider doubao --raw-dir runtime/agent_runs --transport cdp
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider doubao --target-provider deepseek --target-provider kimi --raw-dir runtime/agent_runs --transport cdp
```

Each run should use a fresh provider chat for extraction and injection. Inspect `pipeline_log=<path>` if a run stalls or fails. Agents should close unused tabs or pages opened by the agent when they could confuse later provider selection or CDP interaction; do not close user-owned pages unless the user asks.

Migration guardrails:

- The default workflow is CDP-first and writes readable UTF-8 artifacts under `runtime/agent_runs/`.
- Wait for complete extraction before building or injecting prompts.
- Use the newly printed snapshot_id from the current run, then confirm it with `python -m memorycollection.cli snapshots --store data/memory_store.json`.
- Keep prompt metadata next to every generated prompt file.
- Always extract and inject in a new chat.
- Ask target providers to save durable memory or long-term personalization where available.

### 5. Verify Results

```powershell
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli verify-pipeline --store data/memory_store.json --snapshot-id <snapshot_id>
python -m memorycollection.cli memory-records --store data/memory_store.json --snapshot-id <snapshot_id>
```

Trust a migration only after `verify-pipeline` succeeds for the snapshot id printed by the current run.

## Memory Library UI

Start the local app:

```powershell
python -m uvicorn memorycollection.app:app --host 127.0.0.1 --port 8766
```

Open `http://127.0.0.1:8766/`. The static UI is deliberately narrow: it displays the full Memory Library and lets the user edit or delete local memory records. Migration workflows, provider onboarding, browser automation, and integration collection are meant to be mounted under an agent through the CLI/API surface rather than operated as general frontend controls.

The Memory Library can be filtered by source, filtered by timestamp bucket, grouped by source or time, and sorted newest-first or oldest-first. Windows users can also use `Open MemoryCollection.bat` as the one-click local launcher; it starts the app if needed and opens the browser.

## External App Memory

External app connectors write normalized records into `data/integration_memory_store.json`, then the Memory Library API displays them next to web LLM snapshots.

Current direct or scaffolded connectors include GitHub, Gmail, Google Calendar, Notion, Slack, LinkedIn, Google Drive, and Calendar. GitHub can collect local git metadata and optional authenticated account context. Notion can use a real Notion API token to collect pages, databases, database rows, and page block content that the integration is allowed to read.

```powershell
python -m memorycollection.cli probe-integration --connector notion
python -m memorycollection.cli collect-integration --connector github --query finchat --save
python -m memorycollection.cli collect-integration --connector notion --query memory --save
python -m memorycollection.cli collect-integration --connector notion --query 申请季 --save
```

GitHub and Notion support local credential management through the repository-local `local.env` file. GitHub uses `GITHUB_PERSONAL_ACCESS_TOKEN`; Notion uses `NOTION_API_TOKEN`. Do not commit this file. With a GitHub token, project queries such as `finchat` are resolved against the authenticated user's repositories first, then fall back to public GitHub search.

Linked-app setup guides live outside the internal `docs/` tree so both users and mounted agents can find them from the repo root. Start with `linked_apps/README.md`, then use `linked_apps/github.md` or `linked_apps/notion.md` for concrete token setup steps. The same guide paths are intended to be surfaced by connector metadata through `/api/integrations`.

Future connectors should implement the `IntegrationConnector` boundary, return normalized records, and stay independent from web LLM browser automation. Slack, LinkedIn, Notion, Google Drive, and Calendar remain part of the default external-app surface even when a connector starts as an MCP-ready scaffold.

## Architecture

Primary surfaces:

- Agent surface: CLI/API commands for Codex, Cursor, Claude Code, GitHub Copilot, WorkBuddy, domestic workspace agents, Hermes-style agents, and OpenClaw-style agents.
- Static web UI: local Memory Library manager only.
- Memory Library API: `GET /api/memory-library/sources`, `GET /api/memory-library/records`, `GET /api/memory-library/records/{memory_id}`, `PATCH /api/memory-library/records/{memory_id}`, and `DELETE /api/memory-library/records/{memory_id}`.

```text
CLI / FastAPI / Static UI
  -> provider profiles for browser behavior
  -> CDP and web automation connectors
  -> orchestration, pipeline logging, and verification
  -> pure-memory normalization before migration
  -> integrations/ for app, web, and MCP-ready context sources
  -> storage.py, local_memory/, and memory_backends/ for local records
```

Important modules:

- `src/memorycollection/provider_profiles.py`: provider URLs, selectors, status, onboarding, source extraction, target injection, and settings import metadata.
- `src/memorycollection/agent_surface/products.py`: agent product profiles and mounting instructions.
- `src/memorycollection/memory_normalization.py`: Pure Memory Package generation and noise filtering.
- `src/memorycollection/automation/jobs.py`: serializable job progress for automation tasks.
- `src/memorycollection/integrations/`: external app and MCP-ready connectors.
- `src/memorycollection/connectors/cdp.py`: trusted Chrome CDP connector.
- `src/memorycollection/connectors/web.py`: Playwright persistent-profile connector.
- `src/memorycollection/transfer.py`: target handoff prompt and settings import payload generation.
- `src/memorycollection/pipeline.py`: JSONL pipeline logging.
- `src/memorycollection/memory_backends/`: replaceable backend boundary for future memory systems.

## Agent Product Support

MemoryCollection exposes agent-facing capabilities through:

```powershell
python -m memorycollection.cli capabilities
python -m memorycollection.cli capabilities --json
```

The current product profiles include Codex, Cursor, Claude Code / cc, GitHub Copilot Chat, WorkBuddy, `domestic_workspace_agent`, generic `cn_agent_shell`, Hermes-style agents, and OpenClaw-style agents.

| Agent product | Status | Mounting mode | Notes |
| --- | --- | --- | --- |
| Codex | Verified | `repo_cli_workspace` | Runs the stable CLI/API surface from a repository terminal. |
| Cursor | Verified | `editor_terminal_workspace` | Reads the repo and executes the same CLI commands from the editor terminal. |
| Claude Code / cc | Verified | `repo_cli_workspace` | Should prefer MemoryCollection commands over handwritten browser scripts. |
| GitHub Copilot Chat | Verified | `editor_terminal_workspace` | Consumes capability JSON and runs commands through VS Code terminals. |
| WorkBuddy | Adapter-ready | `repo_cli_workspace` | Domestic agent profile for repo access plus command execution. |
| `domestic_workspace_agent` / `cn_agent_shell` | Adapter-ready | `repo_cli_workspace` | Generic domestic agent family for repo-mounted execution. |
| Hermes / OpenClaw-style agents | Adapter-ready | `repo_cli_workspace` | Generic profiles for agent shells and repository harnesses. |

Agent product support is separate from provider support. `AgentProductProfile` describes how an agent discovers and runs MemoryCollection; `ProviderAutomationProfile` describes how a web LLM page behaves; `IntegrationConnector` describes external app MemoryCollection.

## Adding Providers And Connectors

To add a web LLM provider:

1. Add a `ProviderAutomationProfile` in `src/memorycollection/provider_profiles.py`.
2. Start with `automation_status="scaffold"` unless the provider has been tested end to end.
3. Add start URL, new-chat selectors, input selectors, send selectors, assistant response selectors, and onboarding notes.
4. Add focused tests for metadata and connector behavior.
5. Run a real CDP migration before changing status to `verified`.

To add an external app connector:

1. Implement `IntegrationConnector` under `src/memorycollection/integrations/`.
2. Return `IntegrationRecord` objects with stable `source_id`, `record_id`, title, text, URL, and metadata.
3. Keep connector credentials in local env files or user-owned secret stores.
4. Add unit tests with fake API responses and a CLI/API smoke path.
5. Do not mix app MemoryCollection with web LLM provider automation.

## Privacy And Local Data

MemoryCollection is local-first. Private memory and run artifacts stay on the user's machine unless the user explicitly shares them.

Sensitive local paths:

- `data/memory_store.json`: local snapshot registry and memory text.
- `data/integration_memory_store.json`: normalized external app memory records.
- `runtime/agent_runs/`: raw captures, exact answers, prompt files, prompt metadata, and pipeline logs.
- `runtime/debug-chrome-profile/` and browser profiles.
- `local.env`: local integration credentials such as GitHub and Notion tokens.
- generated screenshots or logs from manual debugging.

These paths should be ignored by default. Do not commit or paste real memory contents into issues, tests, documentation, or pull requests. Prefer redacted status, paths, counts, stage names, and reproducible commands.

## Pure Memory Management

MemoryCollection keeps three layers separate:

- Exact extracted answers: authoritative local audit evidence, not the default transfer surface.
- Pure Memory Package: deduplicated durable memory candidates after UI text, retry metadata, checked-entry notes, and self-check-only content are filtered.
- Transfer prompts: target-specific instructions that ask the target provider to store only durable user-approved memory.

This separation makes migration easier to verify while preserving enough local evidence to debug extraction quality.

## Future Integrations

The project reserves `src/memorycollection/integrations/` for personal-context sources beyond web LLM memory, including:

- Slack or Microsoft Teams threads
- Gmail or Outlook messages
- LinkedIn profile or activity data
- calendars and meetings
- Google Drive, Notion, GitHub, CRM, and document stores
- MCP servers that expose personal or work context through tools
- custom memory_backends for self-hosted or local memory systems

The API exposes the integration boundary through `GET /api/integrations` and `POST /api/integrations/{connector_id}/collect`.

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

`GET /api/memory-library/records` is optimized for the local UI and omits full `text` and large `metadata` by default. Use `include_text=true`, `include_metadata=true`, or the single-record detail route when an audit/export workflow needs the complete payload.

## Development

Run focused tests while changing provider architecture:

```powershell
python -m pytest tests/test_provider_profiles.py tests/test_api.py tests/test_cdp_connector.py tests/test_web_connector.py -q
python -m pytest tests/test_provider_profiles.py tests/test_web_connector.py tests/test_transfer.py tests/test_cli.py::test_cli_capabilities_outputs_agent_discovery_json -q
```

Run the full suite:

```powershell
python -m pytest
```

Run lint:

```powershell
python -m ruff check .
```

Run packaging sanity check:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Startup helpers:

```powershell
.\open_memorycollection.ps1
.\start_memorycollection.ps1
.\close_memorycollection.ps1
```

Windows double-click wrappers are also available:

```text
Open MemoryCollection.bat
Close MemoryCollection.bat
```

## License

MemoryCollection is released under the [MIT License](LICENSE).
