# MemoryCollection

MemoryCollection is built to be **operated through an AI agent** — give it natural-language instructions, and it runs the CLI, starts Chrome, collects memory, and injects into target providers. It attaches to your visible Chrome browser via CDP. No passwords, tokens, or session data leave your machine.

[中文说明](README.zh-CN.md)

## Quick Start

Send `install/MC_skill_install.md` to any AI agent. It clones the repo, sets up a Python venv, installs dependencies, starts a CDP-enabled Chrome window, and verifies everything. You only need to log into your LLM providers when Chrome opens.

Or install manually:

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

Then start the CDP browser and run a migration:

```powershell
# Start Chrome with remote debugging
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1

# Check setup
python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs

# Migrate from ChatGPT to Gemini and DeepSeek
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

## Usage

Once installed, tell your agent what to do. Examples:

```text
# Migrate memory from ChatGPT to Gemini
"extract my saved memories from ChatGPT and inject them into Gemini"

# Collect external app memory
"collect my Notion pages tagged 'research' and save"

# List everything in the memory library
"show me all stored memory records"

# Browse and edit memories visually
"open the Memory Library frontend"
```

To open the frontend yourself:

```powershell
python -m uvicorn memorycollection.app:app --host 127.0.0.1 --port 8766
# Then visit http://127.0.0.1:8766/
```

## What It Does

Two independent workflows:

| Workflow | Input | Output |
|----------|-------|--------|
| **Web LLM Migration** | Memory extracted from one LLM via CDP | Injected into other LLMs as durable memory |
| **External App Memory** | Raw data from Notion, GitHub, etc. | Structured memory records after agent processing |

All data stays local under `data/` and `runtime/`. A Memory Library UI at `http://127.0.0.1:8766/` lets you browse and edit records.

## Supported Providers

| Provider | Status | Capabilities |
|----------|--------|-------------|
| ChatGPT | Verified | collect + inject |
| Gemini | Verified | collect + inject + settings_import |
| DeepSeek | Verified | collect + inject |
| Kimi | Verified | collect + inject |
| Doubao | Verified | collect + inject |
| Grok | Verified | collect + inject |
| Claude | Experimental | collect + inject |
| Qwen | Experimental | collect + inject |
| Yuanbao | Experimental | collect + inject |
| Mistral, Copilot, Perplexity, Poe | Scaffold | Selectors not yet validated |
| Other | Manual | Manual capture and prompt transfer |

Provider definitions: `src/memorycollection/web_llm/provider_profiles.py`

## External Apps

| App | Status | Auth |
|-----|--------|------|
| Notion | Active | API token in `local.env` |
| GitHub | Active | PAT in `local.env` |
| Gmail, Calendar, Drive, Slack, LinkedIn | Scaffold | MCP servers or OAuth |

```powershell
# Check what's available
python -m memorycollection.cli integrations

# Link an app
python -m memorycollection.cli probe-integration --connector notion

# Collect memory
python -m memorycollection.cli collect-memory --connector notion --query "research notes" --save
python -m memorycollection.cli collect-memory --connector github --query "Glucose" --save
```

Setup guides: `linked_apps/notion.md`, `linked_apps/github.md`

## Install Scripts

| File | Platform | Notes |
|------|----------|-------|
| `install.ps1` | Windows | Idempotent — handles venv, pip, Playwright, verification |
| `install.sh` | macOS / Linux | Same functionality, pure bash |
| `install/MC_skill_install.md` | Any agent | Agent reads this and does everything automatically |

## Architecture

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
├── web_llm/            Provider profiles, question packs, transfer, extraction
├── integrations/       Notion, GitHub, Gmail, Slack connectors
├── connectors/         CDP and manual browser automation
├── local_memory/       JSON file-backed stores
├── agent_surface/      Capability discovery, agent task generation
├── automation/         Job state machine and collector pipeline
├── memory_bridge.py    Low-coupling interface to external memory systems (HMS)
├── cli.py              All CLI commands
└── app.py              FastAPI application factory
```

## Agent Support

```powershell
python -m memorycollection.cli capabilities
python -m memorycollection.cli capabilities --json
```

| Agent | Mounting |
|-------|----------|
| Codex, Cursor, Claude Code, Copilot | CLI from repo terminal |
| WorkBuddy, domestic workspace agents | CLI from repo terminal |
| Hermes, OpenClaw | CLI + MCP |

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

## Development

```powershell
# Full suite (277 tests)
python -m pytest

# Focused
python -m pytest tests/test_provider_profiles.py tests/test_cdp_connector.py -q

# Lint
python -m ruff check .
```

## Privacy

All memory data and run artifacts stay on your machine. Sensitive paths: `data/`, `runtime/`, `local.env`. These are git-ignored.

## License

MIT — see [LICENSE](LICENSE).
