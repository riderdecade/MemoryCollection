# MemoryCollector

MemoryCollector is a local-first, agent-assisted toolkit for moving durable memory between web LLM products. It attaches to a visible, trusted Chrome session, asks a source model for a fresh memory snapshot, stores traceable local artifacts, builds target-specific transfer prompts, and injects those prompts into new target chats.

It is not a chat exporter. The goal is continuity migration: helping a user carry preferences, project context, working style, and durable self-knowledge from one AI product to another without handing passwords, cookies, tokens, or private memory to a hosted service.

Chinese documentation: [README.zh-CN.md](README.zh-CN.md)

Agent discovery: run `python -m memorycollector.cli capabilities` or `python -m memorycollector.cli capabilities --json`. The readable capability map is [docs/agent-capabilities.md](docs/agent-capabilities.md). The stable automation surface is the agent-mounted CLI; the Static web UI is a memory-management-only UI backed by the Memory Library API.

## What It Does

- Runs on your machine and writes local artifacts under `data/` and `runtime/`.
- Uses Chrome DevTools Protocol (CDP) as the default browser path so the user can stay logged in through a normal, visible Chrome window.
- Separates provider behavior into provider profiles instead of hard-coding workflow branches throughout the app.
- Builds a Pure Memory Package that filters UI noise, extraction metadata, duplicate lines, and non-memory self-check text before migration.
- Shows job progress with current stage, completed steps, and approximate percentage in the local UI.
- Guides onboarding with a checklist for setup, CDP status, provider login readiness, migration, and verification.
- Produces auditable run evidence: snapshot ids, raw-answer archives, prompt files, prompt metadata, and JSONL pipeline logs.

## Provider Support

MemoryCollector is designed to grow across web LLMs, but support levels are explicit:

| Provider | Status | Notes |
| --- | --- | --- |
| ChatGPT | Verified | CDP extraction and target injection path verified. |
| Gemini | Verified | CDP extraction and target injection verified; settings import is attempted when available. |
| DeepSeek | Verified | CDP extraction and target injection path verified. |
| Kimi, Doubao | Verified | Real CDP-first matrix runs on 2026-05-27 verified both source extraction and target injection paths. |
| Qwen, Yuanbao | Experimental | Domestic web model profiles have source/target selector contracts and synthetic CDP tests; run real CDP matrix tests before marking verified. |
| Claude | Experimental | Profile exists; selectors should be validated before production claims. |
| Grok, Mistral, Copilot, Perplexity, Poe | Scaffold | Profiles make onboarding and extension visible; selectors need validation. |
| Other Web LLM | Manual | Manual capture and prompt transfer fallback. |

Provider definitions live in `src/memorycollector/provider_profiles.py`. New providers should be added there first, then covered with focused tests.

## Quickstart

### 1. Install

Requirements:

- Windows 10/11, or another machine that can run Python and Google Chrome.
- Python `3.11+` in `PATH`.
- Google Chrome.
- Git, if installing from a repository checkout.
- OpenCLI is optional. The default path is CDP.

```powershell
git clone <repo-url> MemoryCollector
cd MemoryCollector
.\scripts\setup_env.ps1
```

Canonical setup scripts are `scripts/windows/setup_env.ps1` on Windows and `scripts/unix/setup_env.sh` on macOS/Linux.

macOS/Linux setup:

```bash
git clone <repo-url> MemoryCollector
cd MemoryCollector
./scripts/unix/setup_env.sh
```

Manual setup also works:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

### 2. Start Trusted Chrome

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1
```

macOS/Linux:

```bash
./skills/memorycollector-skill/scripts/start_debug_chrome.sh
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

Open the source provider and every target provider inside that visible Chrome, then complete login, MFA, CAPTCHA, suspicious-login checks, and account selection yourself.

### 3. Run Onboarding Checks

```powershell
python -m memorycollector.cli onboarding --source-provider chatgpt --target-provider gemini --target-provider deepseek
python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollector.cli find-browser
python -m memorycollector.cli cdp-status
python -m memorycollector.cli check-logins --provider chatgpt --provider gemini --provider deepseek
python -m memorycollector.cli integrations
python -m memorycollector.cli collect-integration --connector github --query memory
```

Domestic model readiness example:

```powershell
python -m memorycollector.cli onboarding --source-provider kimi --target-provider deepseek --target-provider doubao --target-provider qwen --target-provider yuanbao
```

The local web UI also exposes the same onboarding checklist through `POST /api/onboarding/checklist`.

### 4. Run Migration

ChatGPT to Gemini and DeepSeek:

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Gemini to ChatGPT and DeepSeek:

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Domestic web model matrix smoke flow:

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider deepseek --target-provider kimi --target-provider doubao --target-provider qwen --target-provider yuanbao --raw-dir runtime/agent_runs --transport cdp
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider kimi --target-provider deepseek --target-provider doubao --raw-dir runtime/agent_runs --transport cdp
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider doubao --target-provider deepseek --target-provider kimi --raw-dir runtime/agent_runs --transport cdp
```

The repeatable experiment design is documented in `docs/plans/2026-05-27-domestic-provider-agent-expansion.md`. Synthetic provider-contract tests cover every domestic model as both a source and target adapter; real CDP matrix runs require the user to complete login, CAPTCHA, MFA, and account selection in the visible debug Chrome.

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

Surfaces:

- Agent surface: `capabilities`, `agent-task`, and `onboarding` CLI/API output for Codex, Cursor, Claude Code, GitHub Copilot, Hermes-style agents, and OpenClaw-style agents.
- Static web UI: local Memory Library manager only.
- Memory Library API: `GET /api/memory-library/sources`, `GET /api/memory-library/records`, `PATCH /api/memory-library/records/{memory_id}`, and `DELETE /api/memory-library/records/{memory_id}`.

```text
CLI / FastAPI / Static UI
  -> onboarding checklist and agent task generation
  -> orchestration and pipeline logging
  -> provider profiles as the source of provider metadata
  -> pure-memory normalization before migration
  -> connectors/ for CDP, web automation, and manual capture
  -> transfer.py for target prompts and settings import text
  -> storage.py and memory_backends/ for local traceable records
  -> integrations/ for app, web, and MCP-ready personal-context sources
```

Folder map:

```text
src/memorycollector/agent_surface/   agent task, onboarding, capability discovery, agent product profiles
src/memorycollector/environment/     local env, browser detection, CDP readiness helpers
src/memorycollector/local_memory/    JSON stores and Memory Library adapter
src/memorycollector/web_llm/         provider profiles, questions, extraction, transfer, verification
src/memorycollector/integrations/    external app and MCP connectors
src/memorycollector/api/             FastAPI route registration modules
```

Important modules:

- `src/memorycollector/provider_profiles.py`: provider URL, selectors, capabilities, status, onboarding, and settings import metadata.
- `src/memorycollector/agent_surface/products.py`: supported coding-agent and agent-product mounting profiles, including Codex, Cursor, Claude Code, GitHub Copilot, Hermes-style, and OpenClaw-style agents.
- `src/memorycollector/memory_normalization.py`: Pure Memory Package generation and noise filtering.
- `src/memorycollector/onboarding.py`: setup and migration checklist builder.
- `src/memorycollector/automation/jobs.py`: serializable job progress for UI polling.
- `src/memorycollector/integrations/`: external app/web/MCP-ready connectors, including a local GitHub connector.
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

Domestic web providers use the same `ProviderAutomationProfile` boundary as global providers. Their support level should move from `experimental` to `verified` only after a successful source extraction run and a successful target injection run in a logged-in CDP Chrome session.

Kimi and Doubao satisfied that gate on 2026-05-27 through live `Doubao -> Kimi + DeepSeek` and `Kimi -> Doubao + DeepSeek` CDP-first migrations.

## Agent Product Mounting

MemoryCollector exposes an agent-product surface through `python -m memorycollector.cli capabilities --json`. The current product profiles include Codex, Cursor, Claude Code / cc, GitHub Copilot Chat, Hermes-style agents, and OpenClaw-style agents. These profiles describe how an agent mounts MemoryCollector; they are separate from web LLM provider profiles so agent-product support does not leak into browser selector logic.

## Privacy And Local Data

MemoryCollector is local-first. Private memory and run artifacts stay on this machine unless the user shares them.

Sensitive local paths:

- `data/memory_store.json`: local snapshot registry and memory text.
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

## Future Integrations

The MVP migrates web LLM memory. The project also reserves `src/memorycollector/integrations/` for future personal-context sources:

- Slack or Teams threads
- Gmail or Outlook messages
- LinkedIn profile or activity data
- calendars and meetings
- Google Drive, Notion, GitHub, CRM, or document stores
- MCP servers that expose personal or work context through tools

Future connectors should return normalized integration records and stay independent from provider page automation. A later orchestration layer can combine web LLM snapshots with external context before handing them to a memory backend.

The current testable scaffold includes a GitHub connector that reads local git metadata without a token:

```powershell
python -m memorycollector.cli integrations
python -m memorycollector.cli collect-integration --connector github --query memory
```

The API exposes the same boundary through `GET /api/integrations` and `POST /api/integrations/{connector_id}/collect`.

Default MCP-ready scaffold connectors currently include GitHub, Slack, LinkedIn, Notion, Google Drive, and Calendar. GitHub can collect local git metadata today; the others return setup records until the user wires the corresponding MCP server or API adapter. This keeps the product boundary pointed at full digital-world memory without fabricating external data.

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

Run packaging sanity check:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## Startup Scripts

```powershell
.\open_memorycollector.ps1
.\start_memorycollector.ps1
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
- `POST /api/onboarding/checklist`
- `GET /api/integrations`
- `POST /api/integrations/{connector_id}/collect`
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

## License

MemoryCollector is released under the [MIT License](LICENSE).
