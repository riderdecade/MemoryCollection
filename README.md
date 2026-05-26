# MemoryCollector

MemoryCollector is a local-first, agent-assisted toolkit for moving durable memory between web LLM products. Its agent-mounted CLI is the migration surface for Codex, Claude Code, Cursor, GitHub Copilot, and similar agents: it attaches to a visible, trusted Chrome session, asks a source model for a fresh memory snapshot, stores traceable local artifacts, builds target-specific transfer prompts, and injects those prompts into new target chats. The local webpage is a memory-management-only UI for reviewing and editing saved local records.

It is not a chat exporter. The goal is continuity migration: helping a user carry preferences, project context, working style, and durable self-knowledge from one AI product to another without handing passwords, cookies, tokens, or private memory to a hosted service.

Chinese documentation: [README.zh-CN.md](README.zh-CN.md)

Agent discovery: run `python -m memorycollector.cli capabilities` or `python -m memorycollector.cli capabilities --json`. The readable capability map is [docs/agent-capabilities.md](docs/agent-capabilities.md).

## What It Does

- Runs on your machine and writes local artifacts under `data/` and `runtime/`.
- Uses Chrome DevTools Protocol (CDP) as the default browser path so the user can stay logged in through a normal, visible Chrome window.
- Separates provider behavior into provider profiles instead of hard-coding workflow branches throughout the app.
- Builds a Pure Memory Package that filters UI noise, extraction metadata, duplicate lines, and non-memory self-check text before migration.
- Reports job progress through CLI/API stages, completed steps, approximate percentage, and JSONL pipeline logs.
- Guides onboarding through CLI/API checklists for setup, CDP status, provider login readiness, migration, and verification.
- Serves a Static web UI for Memory Library browsing, filtering, sorting, editing, and local save-back only.
- Produces auditable run evidence: snapshot ids, raw-answer archives, prompt files, prompt metadata, and JSONL pipeline logs.
- Collects optional external app/MCP memory records through a separate integration boundary, without mixing that logic into web LLM migration.

## Provider Support

MemoryCollector is designed to grow across web LLMs, but support levels are explicit:

| Provider | Status | Notes |
| --- | --- | --- |
| ChatGPT | Verified | CDP extraction and target injection path verified. |
| Gemini | Verified | CDP extraction and target injection verified; settings import is attempted when available. |
| DeepSeek | Verified | CDP extraction and target injection path verified. |
| Claude | Experimental | Profile exists; selectors should be validated before production claims. |
| Grok, Mistral, Copilot, Kimi, Qwen, Doubao, Perplexity, Poe, Yuanbao | Scaffold | Profiles make onboarding and extension visible; selectors need validation. |
| Other Web LLM | Manual | Manual capture and prompt transfer fallback. |

Provider definitions live in `src/memorycollector/provider_profiles.py`. New providers should be added there first, then covered with focused tests.

## Quickstart

### 1. Install

Requirements:

- macOS, Linux, or Windows 10/11.
- Python `3.11+` in `PATH`.
- A Chromium-family browser. MemoryCollector checks Chrome, Edge, Brave, Arc, Vivaldi, Opera, and Chromium in priority order. Firefox and Safari are not supported because they do not expose Chrome DevTools Protocol.
- Git, if installing from a repository checkout.
- OpenCLI is optional. The default path is CDP.

Windows helper setup:

Canonical path: `scripts/windows/setup_env.ps1`.

```powershell
git clone <repo-url> MemoryCollector
cd MemoryCollector
.\scripts\windows\setup_env.ps1
```

The compatibility wrapper still works:

```powershell
.\scripts\setup_env.ps1
```

macOS/Linux setup:

Canonical path: `scripts/unix/setup_env.sh`.

```bash
git clone <repo-url> MemoryCollector
cd MemoryCollector
./scripts/unix/setup_env.sh
```

Manual Windows setup also works:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

Local secrets file:

- MemoryCollector now auto-loads [local.env](local.env) from the repository root for CLI and API startup.
- Existing process environment variables still win over values in `local.env`.
- `local.env` is git-ignored and intended for local tokens, MCP commands, and other machine-specific secrets.

Example:

```powershell
MEMORYCOLLECTOR_MCP_GITHUB_COMMAND=npx --yes @modelcontextprotocol/server-github
GITHUB_PERSONAL_ACCESS_TOKEN=<your GitHub PAT>
MEMORYCOLLECTOR_GOOGLE_CLIENT_ID=<your Google OAuth desktop client id>
MEMORYCOLLECTOR_GOOGLE_CLIENT_SECRET=<your Google OAuth desktop client secret>
MEMORYCOLLECTOR_GOOGLE_REFRESH_TOKEN=<your Google OAuth refresh token>
```

### 2. Start Trusted Debug Browser

macOS/Linux:

```bash
./skills/memorycollector-skill/scripts/start_debug_chrome.sh
```

Windows:

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1
```

Both helpers auto-detect an installed Chromium-family browser. If you want a specific binary:

```bash
./skills/memorycollector-skill/scripts/start_debug_chrome.sh --chrome-path "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1 -ChromePath "D:\Path\To\chrome.exe"
```

If port `9222` is busy:

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1 -Port 9333
python -m memorycollector.cli cdp-status --endpoint http://127.0.0.1:9333
```

By default the helper uses an isolated local profile under `runtime/debug-chrome-profile/`. Use `--use-default-profile` on macOS/Linux or `-UseDefaultProfile` on Windows only when you intentionally want to reuse your OS-wide login cookies, and fully quit that browser first.

Open the source provider and every target provider inside that visible browser, then complete login, MFA, CAPTCHA, suspicious-login checks, and account selection yourself.

### 3. Run Onboarding Checks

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

The local API also exposes the same onboarding checklist through `POST /api/onboarding/checklist`. The static web UI does not expose extraction, transfer, browser automation, or onboarding controls.

### 4. Run Migration

ChatGPT to Gemini and DeepSeek:

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Gemini to ChatGPT and DeepSeek:

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Each run should use new provider chats for extraction and injection. If the CLI prints `USER_ACTION_REQUIRED`, complete the named step in the visible browser, then rerun or resume the command. Common blockers are login, MFA, CAPTCHA, suspicious-login confirmation, account selection, or a missing chat input.

Migration guardrails:

- The default workflow is CDP-first and writes readable UTF-8 artifacts under `runtime/agent_runs/`.
- Wait for complete extraction before building or injecting prompts.
- Use the newly printed snapshot_id from the current run, then confirm it with `python -m memorycollector.cli snapshots --store data/memory_store.json`.
- Keep prompt metadata next to every generated prompt file.
- Prefer the generated `*_pure_memory_*.md` package for target migration; keep exact answers as local audit evidence.
- Inspect `pipeline_log=<path>` when a run stalls or fails.
- Always extract and inject in a new chat.
- Ask target providers to save durable memory or long-term personalization where available.

### 5. Verify Results

```powershell
python -m memorycollector.cli snapshots --store data/memory_store.json
python -m memorycollector.cli verify-pipeline --store data/memory_store.json --snapshot-id <snapshot_id>
python -m memorycollector.cli memory-records --store data/memory_store.json --snapshot-id <snapshot_id>
```

Trust a migration only after `verify-pipeline` succeeds for the snapshot id printed by the current run.

## Architecture

```text
Agent surface
  -> python -m memorycollector.cli
  -> CDP-first web LLM migration
  -> external app integration collection
  -> diagnostics, verification, and artifact generation

FastAPI local service
  -> agent-compatible API routes
  -> Memory Library API for the static page

Static web UI
  -> memory-management-only UI
  -> filter, sort, edit, and save local memory records

Storage boundaries
  -> data/memory_store.json for web LLM snapshots
  -> data/integration_memory_store.json for external app records

Domain packages
  -> src/memorycollector/agent_surface/ for agent task, onboarding, and capability discovery
  -> src/memorycollector/environment/ for local env, browser detection, and CDP readiness
  -> src/memorycollector/local_memory/ for JSON stores and Memory Library adapters
  -> src/memorycollector/web_llm/ for provider profiles, questions, extraction, transfer, and verification
  -> src/memorycollector/integrations/ for external app and MCP connectors
  -> src/memorycollector/api/ for FastAPI route registration modules
```

Agent surface:

- `python -m memorycollector.cli capabilities` is the first command a newly mounted agent should run; [docs/agent-capabilities.md](docs/agent-capabilities.md) contains the same capability map in readable form.
- `python -m memorycollector.cli migrate-fresh`, `cdp-collect`, `build-prompt`, and `cdp-inject` are the migration path for Codex, Claude Code, Cursor, Copilot, and other agents.
- `python -m memorycollector.cli integrations`, `probe-integration`, and `collect-integration --save` are the external app collection path.
- `POST /api/agent/tasks`, `POST /api/onboarding/checklist`, `/api/automation/jobs`, `/api/migrations`, and browser routes remain available for API clients and regression coverage, but the static webpage does not call them.

Static web UI:

- The page in `static/` is only a Memory Library manager.
- It does not start browser automation, collect web LLM memory, generate transfer prompts, or inject target prompts.

Memory Library API:

- `GET /api/memory-library/sources`
- `GET /api/memory-library/records`
- `PATCH /api/memory-library/records/{memory_id}`

Important modules:

- `src/memorycollector/agent_surface/`: agent capability discovery, task instructions, and onboarding. Compatibility shims remain at `src/memorycollector/onboarding.py` and `src/memorycollector/agent_tasks.py`.
- `src/memorycollector/environment/`: local environment loading, browser discovery, and CDP readiness helpers.
- `src/memorycollector/local_memory/`: `data/memory_store.json`, `data/integration_memory_store.json`, and the Memory Library adapter.
- `src/memorycollector/web_llm/`: provider profiles, question packs, extraction, captures, transfer prompts, Pure Memory Package generation, freshness checks, and verification.
- `src/memorycollector/provider_profiles.py`: compatibility shim for provider URL, selectors, capabilities, status, onboarding, and settings import metadata.
- `src/memorycollector/memory_normalization.py`: compatibility shim for Pure Memory Package generation and noise filtering.
- `src/memorycollector/automation/jobs.py`: serializable job progress for CLI/API polling and regression coverage.
- `src/memorycollector/api/`: FastAPI route registration modules for catalog, agent workflows, integrations, and Memory Library.
- `src/memorycollector/integrations/`: external app/web/MCP-ready connectors, including GitHub MCP/local git and common app profiles.
- `src/memorycollector/integrations/google_workspace.py`: Google OAuth/API connectors for Gmail and Google Calendar account and usage-memory extraction.
- `src/memorycollector/integration_memory.py`: separate JSON store for external source records with source id, timestamps, provenance, and conflict-safe upserts.
- `src/memorycollector/memory_library.py`: unified editable view over full web snapshots and external integration records.
- `src/memorycollector/connectors/cdp.py`: trusted Chrome CDP connector.
- `src/memorycollector/connectors/web.py`: Playwright persistent-profile connector.
- `src/memorycollector/question_packs.py`: provider question packs with generic fallback for scaffold profiles.
- `src/memorycollector/transfer.py`: target handoff prompt and settings import payload generation.
- `src/memorycollector/pipeline.py`: JSONL stage logging.
- `src/memorycollector/memory_backends/`: replaceable backend boundary for future memory systems.

## Adding Providers

1. Add a `ProviderAutomationProfile` in `src/memorycollector/provider_profiles.py`.
2. Start with `automation_status="scaffold"` unless the provider has been tested end to end.
3. Add start URL, new-chat selectors, input selectors, send selectors, assistant response selectors, and provider-specific onboarding notes.
4. Add a focused test for provider metadata and any connector behavior that changed.
5. Run a real CDP migration before changing status to `verified`.

Provider-specific settings import/export should be capability-level metadata, not a new branch in the core workflow.

## Privacy And Local Data

MemoryCollector is local-first. Private memory and run artifacts stay on this machine unless the user shares them.

Sensitive local paths:

- `data/memory_store.json`: local snapshot registry and memory text.
- `data/integration_memory_store.json`: optional external app/MCP memory records collected through integration connectors.
- `runtime/agent_runs/`: raw captures, exact answers, prompt files, prompt metadata, and pipeline logs.
- `runtime/debug-chrome-profile/` and browser profiles.
- generated screenshots or logs from manual debugging.

These paths are ignored by default. Do not commit or paste real memory contents into issues, tests, docs, or pull requests. Share only paths, snapshot ids, counts, stage names, and redacted status messages.

## Pure Memory Management

MemoryCollector keeps three layers separate:

- Exact extracted answers: authoritative local audit evidence, never the default transfer surface.
- Pure Memory Package: deduplicated memory candidates after UI text, retry metadata, checked-entry notes, and self-check-only content are filtered.
- Transfer prompts: target-specific instructions that prefer pure memory and ask the target provider to store only durable items.

This keeps migration cleaner while preserving enough local evidence to debug extraction quality.

## Local Memory Library

The local web UI is a memory-management-only UI. It includes a Memory Library section that merges two authoritative local stores into one editable surface:

- Web LLM snapshots from `data/memory_store.json`.
- External app records from `data/integration_memory_store.json`.

Records can be filtered by source and store, sorted by updated time, edited in place, and saved back to the store they came from. Snapshot edits update `data/memory_store.json`; integration edits update `data/integration_memory_store.json`. The Memory Library API surface is `GET /api/memory-library/sources`, `GET /api/memory-library/records`, and `PATCH /api/memory-library/records/{memory_id}`.

## Future Integrations

The primary workflow still migrates web LLM memory. External app/MCP memory is a separate, optional collection layer under `src/memorycollector/integrations/` and `src/memorycollector/integration_memory.py`.

Earlier scaffold docs named Slack, LinkedIn, Notion, Google Drive, and Calendar as extension points; the current default connector set keeps those and adds GitHub enrichment, Gmail, Google Calendar, Microsoft Teams, Outlook Mail, Jira, and Linear.

Default connectors:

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

Every connector returns normalized `IntegrationRecord` objects and stays independent from provider page automation. These records can be saved into `data/integration_memory_store.json` with source id, record id, created/updated/collected timestamps, source type, provenance, URL, title, text, and metadata.

GitHub has a dedicated connector. Without credentials it reads local git metadata when run inside a repository. With a configured MCP command, it can also normalize profile, starred repositories, repositories, events, issues, pull requests, commit counts, and commit frequency. Configure MCP commands through environment variables such as `MEMORYCOLLECTOR_MCP_GITHUB_COMMAND`; credentials stay in the MCP server/user environment, not in agent chat.

Gmail and Google Calendar now have Google API-first connectors with MCP fallback. Configure a Google Cloud OAuth consent screen, create a Desktop OAuth client, enable Gmail API and Google Calendar API, then place either a short-lived `MEMORYCOLLECTOR_GOOGLE_ACCESS_TOKEN` or the refresh-token trio below in `local.env`:

```powershell
MEMORYCOLLECTOR_GOOGLE_CLIENT_ID=<your Google OAuth desktop client id>
MEMORYCOLLECTOR_GOOGLE_CLIENT_SECRET=<your Google OAuth desktop client secret>
MEMORYCOLLECTOR_GOOGLE_REFRESH_TOKEN=<your Google OAuth refresh token>
```

Recommended read scopes:

- Gmail: `https://www.googleapis.com/auth/gmail.readonly`
- Google Calendar: `https://www.googleapis.com/auth/calendar.calendarlist.readonly` and `https://www.googleapis.com/auth/calendar.events.readonly`

The Gmail connector reads account profile data and message metadata using Gmail search queries. It stores subjects, headers, labels, dates, snippets, and thread ids, not full email bodies. The Calendar connector reads calendar-list metadata and primary-calendar events, including event title, time, organizer, attendees, location/link, and description when returned by the API. These are normalized as durable usage-memory records and can be saved with `--save`.

Google also offers official Google Workspace remote MCP servers for Gmail and Calendar. They are useful for agent tools, but currently require Google Cloud project setup, MCP service enablement, OAuth consent, and an MCP client that supports remote OAuth. MemoryCollector's built-in path remains local OAuth/API for deterministic collection and tests, while configured stdio MCP clients still work as fallbacks.

For the official `@modelcontextprotocol/server-github`, MemoryCollector does not open a browser popup or device-login flow. The supported path is a GitHub Personal Access Token in the same environment as the MCP server:

```powershell
$env:MEMORYCOLLECTOR_MCP_GITHUB_COMMAND = 'npx --yes @modelcontextprotocol/server-github'
$env:GITHUB_PERSONAL_ACCESS_TOKEN = '<your GitHub PAT>'
python -m memorycollector.cli probe-integration --connector github
```

`probe-integration --connector github` now reports `auth_status`, `auth_account_login`, `auth_account_url`, `auth_scopes`, and `auth_token_env`. When `auth_status=authenticated`, `collect-integration --connector github` can use the authenticated GitHub account even outside a local git repository.

If you prefer not to set user-level OS environment variables, put the same values in [local.env](local.env) and restart the MemoryCollector API process before testing again.

Collect and optionally persist records:

```powershell
python -m memorycollector.cli integrations
python -m memorycollector.cli probe-integration --connector github
python -m memorycollector.cli collect-integration --connector github --query memory
python -m memorycollector.cli collect-integration --connector github --query memory --save --integration-store data/integration_memory_store.json
python -m memorycollector.cli probe-integration --connector gmail
python -m memorycollector.cli collect-integration --connector gmail --query "durable decisions" --save
python -m memorycollector.cli collect-integration --connector google_calendar --query "upcoming deadlines" --save
```

The API exposes the same boundary through `GET /api/integrations` and `POST /api/integrations/{connector_id}/collect`. Send `{"query": "memory", "save": true}` to persist records to the local integration memory store.

Use `probe-integration` before `collect-integration` when wiring a real MCP server. It checks whether the configured stdio command is present, whether the server starts, and whether the exposed tool names match what MemoryCollector expects.

If no MCP server is configured, app connectors return setup/status records instead of failing or fabricating data. This makes the broader digital-world memory layer testable while keeping the web LLM migration base honest and stable.

## Development

Run focused tests while changing provider architecture:

```powershell
python -m pytest tests/test_provider_profiles.py tests/test_api.py tests/test_cdp_connector.py tests/test_web_connector.py -q
```

Run the full suite:

```powershell
python -m pytest
```

Run packaging sanity check:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## Startup Scripts

MemoryCollector is primarily an agent-mounted CLI workflow. Optional local UI startup helpers live under `scripts/windows/` and `scripts/unix/`; root launchers were removed to keep the repository root clean.

Canonical Windows scripts:

```powershell
.\scripts\windows\setup_env.ps1
.\scripts\windows\open_memorycollector.ps1
.\scripts\windows\start_memorycollector.ps1
.\scripts\windows\close_memorycollector.ps1
```

Canonical macOS/Linux scripts:

```bash
./scripts/unix/setup_env.sh
./scripts/unix/start_memorycollector.sh
```

Windows double-click wrappers are also available:

```text
scripts/windows/Open MemoryCollector.bat
scripts/windows/Close MemoryCollector.bat
```

## API Surface

- `GET /api/health`
- `GET /api/providers`
- `GET /api/question-packs`
- `POST /api/onboarding/checklist`
- `GET /api/integrations`
- `POST /api/integrations/{connector_id}/collect`
- `POST /api/agent/tasks`
- `POST /api/captures`
- `GET /api/snapshots`
- `GET /api/snapshots/{snapshot_id}`
- `GET /api/memory/records`
- `GET /api/memory/records/{snapshot_id}`
- `GET /api/memory-library/sources`
- `GET /api/memory-library/records`
- `PATCH /api/memory-library/records/{memory_id}`
- `POST /api/transfer`
- `POST /api/browser/open`
- `POST /api/browser/inject`
- `POST /api/automation/jobs`
- `GET /api/automation/jobs/{job_id}`
- `POST /api/migrations`
- `POST /api/service/shutdown`

## License

MemoryCollector is released under the [MIT License](LICENSE).
