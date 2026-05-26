# MemoryCollector Agent Capabilities

MemoryCollector is designed to be mounted under coding agents. A newly attached agent should start here, then run:

```powershell
python -m memorycollector.cli capabilities
python -m memorycollector.cli capabilities --json
```

The CLI is the stable automation surface. The static webpage is only a local Memory Library manager and does not run extraction, migration, browser automation, or external app collection.

## Capability Groups

### web_llm_migration

Purpose: migrate durable memory between web LLM products through a user-visible CDP Chrome session.

Commands:

- `migrate-fresh`
- `cdp-status`
- `cdp-open`
- `cdp-collect`
- `build-prompt`
- `cdp-inject`
- `verify-pipeline`
- `snapshots`
- `memory-records`

Boundary: uses `data/memory_store.json` and `runtime/agent_runs/`. It should not depend on GitHub, Gmail, Calendar, or other external app connectors.

### external_app_memory

Purpose: collect optional memory records from GitHub, Gmail, Google Calendar, Drive, Notion, Slack, Teams, Outlook, LinkedIn, Jira, Linear, and future MCP/app connectors.

Commands:

- `integrations`
- `probe-integration`
- `collect-integration`

Boundary: uses `data/integration_memory_store.json`. These records stay separate from web LLM snapshots unless a future orchestration layer explicitly merges them.

### local_memory_library

Purpose: provide a unified editable local view over web snapshots and external app records.

Surfaces:

- Static web UI at the local FastAPI root.
- `GET /api/memory-library/sources`
- `GET /api/memory-library/records`
- `PATCH /api/memory-library/records/{memory_id}`

Boundary: reads both local stores through `src/memorycollector/local_memory/`; it does not collect new memories from providers or apps.

### environment

Purpose: prepare and verify the local machine, trusted browser, CDP endpoint, and local environment variables.

Commands:

- `doctor`
- `find-browser`
- `cdp-status`
- `check-logins`

Boundary: may read `local.env`, but must never print secret values.

### agent_surface

Purpose: let agents discover capabilities and produce safe task/onboarding instructions.

Commands:

- `capabilities`
- `agent-task`
- `onboarding`

Boundary: outputs instructions and checks; it does not collect or inject memory by itself.

## Folder Map

```text
src/memorycollector/agent_surface/   agent task, onboarding, capability discovery
src/memorycollector/environment/     local env, browser detection, CDP readiness helpers
src/memorycollector/local_memory/    JSON stores and Memory Library adapter
src/memorycollector/web_llm/         provider profiles, questions, extraction, transfer, verification
src/memorycollector/integrations/    external app and MCP connectors
src/memorycollector/api/             FastAPI route registration modules
src/memorycollector/cli.py           stable CLI entry point
src/memorycollector/app.py           FastAPI composition entry point
```

Old import paths such as `src/memorycollector/provider_profiles.py`, `src/memorycollector/question_packs.py`, `src/memorycollector/storage.py`, and `src/memorycollector/transfer.py` remain compatibility shims for existing agents and tests.
