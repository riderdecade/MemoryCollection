# MemoryCollection — Agent Guide

> For web LLM migration tasks (CDP browser automation), also load `MemoryCollectionSkill` from `skills/memorycollection-skill/` for step-by-step workflow instructions.

## What MemoryCollection Does

MemoryCollection is a local-first tool for **migrating durable AI memory between web LLMs** and **extracting personal-context memory from external apps** (Notion, GitHub, Gmail, etc.). It is designed to be **mounted by an AI agent** — the agent reads this guide, discovers capabilities, and executes workflows on behalf of the user.

Two independent workflows:

| Workflow | What it does | Where memory lives |
|----------|-------------|-------------------|
| **Web LLM Migration** | Extract memory from one LLM → inject into another via CDP browser automation | `data/memory_store.json` |
| **External App Memory** | Collect memory from Notion/GitHub/etc. → agent processes → save | `data/integration_memory_store.json` |

---

## Quick Start: Discover What's Available

```powershell
# The single most important command — tells you AND the agent what's possible
python -m memorycollection.cli capabilities
python -m memorycollection.cli capabilities --json

# See which external apps are connectable
python -m memorycollection.cli integrations

# Check if a specific app is already linked
python -m memorycollection.cli probe-integration --connector notion
python -m memorycollection.cli probe-integration --connector github
```

The `capabilities` output covers 5 domains: web LLM migration, external app memory, local memory library, environment, and agent surface.

---

## Workflow A: External App Memory Extraction

This is the primary workflow for collecting personal memories from apps.

### Step 1: Link the App

Each app needs credentials stored in `local.env` (git-ignored):

| App | Credential | How to get it |
|-----|-----------|--------------|
| **Notion** | `NOTION_API_TOKEN` | [Notion integrations page](https://www.notion.so/my-integrations) → create internal integration or personal access token → share pages with the integration |
| **GitHub** | `GITHUB_PERSONAL_ACCESS_TOKEN` | GitHub Settings → Developer settings → Personal access tokens → Fine-grained token with read-only repo access |
| **Gmail** | Google OAuth JSON | [Google Cloud Console](https://console.cloud.google.com/) → create OAuth 2.0 desktop client → download JSON |
| **Slack / LinkedIn / Google Drive** | MCP server config | Install the MCP server separately; MemoryCollection connects through it |

Detailed guides: `linked_apps/notion.md`, `linked_apps/github.md`, `linked_apps/README.md`

Verify the link worked:
```powershell
python -m memorycollection.cli probe-integration --connector notion
# Should show: status=authenticated, auth_account_name=...
```

### Step 2: Extract Raw Data

```powershell
# Extract consolidated raw data for a query (preferred — single record per query)
python -m memorycollection.cli collect-memory --connector notion --query 找实习 --save
python -m memorycollection.cli collect-memory --connector github --query Glucose --save

# For debugging: see individual per-page/per-repo records
python -m memorycollection.cli collect-integration --connector notion --query 找实习 --no-save
```

What this does:
- Notion: searches pages + databases → recursively extracts all blocks (6 levels deep) → expands database rows → strips template boilerplate via sibling comparison
- GitHub: searches repos (name/description/README) → pulls README + recent commits + file tree (first 50 files)
- Saves a single consolidated record with `needs_processing: True` and `source_type: "<app>_consolidated_memory"`

### Step 3: Agent Processes Raw Data → Natural Language Memory

**This is your job as the agent.** The raw record has `needs_processing: True`. Read it, then:

1. **Identify and discard template/UI noise**: Notion template defaults (e.g. "团队: 帐号管理", "概述项目的目标和背景"), empty checkboxes (`[ ]`), S3 image URLs, navigation crumbs
2. **Identify hallucination risks**: Template default values that look like real data but aren't (Notion's "人力资源" / "产品设计" team names are NOT the user's real teams — they're database template defaults)
3. **Extract valuable information**: Real content the user wrote — research notes, project descriptions, personal background, experiment logs
4. **Structure it**: Natural language markdown with clear sections, preserving source timestamps inline
5. **Never invent facts**: If something looks like a placeholder or default value, note it as such — don't treat it as the user's actual data

### Step 4: Save the Processed Memory

Update the record via the memory library API or Python:

```python
import json
store_path = "data/integration_memory_store.json"
data = json.loads(open(store_path, "r", encoding="utf-8").read())

for r in data["records"]:
    if r["memory_id"] == "<target_id>":
        r["title"] = "Descriptive title in user's language"
        r["text"] = processed_text
        r["metadata"]["needs_processing"] = False
        r["metadata"]["tags"] = ["tag1", "tag2", ...]
        r["metadata"]["summary"] = "One-line summary"
        break

open(store_path, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False, indent=2))
```

**Critical rule**: Never delete existing records. The store uses `remove_raw=False` by default. Different queries create different `record_id`s — they never overwrite each other.

### Step 5: (Future) Push to Memory Architecture

When HMS is configured (`MEMORY_ARCHITECTURE_BACKEND=hms` in `local.env`):
```python
from memorycollection.memory_bridge import get_bridge
bridge = get_bridge()
bridge.push_records([record_dict])
```

---

## Workflow B: Web LLM Memory Migration

### CDP-first (preferred)

**Critical workflow rules** (these are requirements, not suggestions):

1. **Complete every question before moving on**: Ask ALL questions one by one. Wait for each response to stabilize (at least 4 consecutive checks of unchanged text, 2s apart) before sending the next question. Never skip a question or move to injection while extraction is incomplete.
2. **Handle slow-loading pages**: Some providers (Grok, Gemini) serve heavy JS that stalls `domcontentloaded`. Use `_goto_with_slow_page_fallback()` which degrades from `domcontentloaded` → `commit` → bare navigation. Allow 5-6 seconds of extra wait for these providers.
3. **Verify every step**:
   - *Send confirmation*: After clicking send, verify the input cleared or changed. For contenteditable divs, check `inner_text()` instead of `input_value()`.
   - *Response received*: Confirm the assistant element appeared AND its text is stable before recording the answer.
   - *Injection confirmed*: After injecting into a target, verify the prompt was actually sent (input cleared, or new assistant response began).
4. **Never declare success without evidence**: "Sent (could not verify)" is not success. If verification fails, retry the send or report the specific failure.
5. **Page lifecycle**: Check `page.url` before every operation to ensure the page hasn't crashed or been closed. If a page dies mid-collection, re-open it and continue from the last unanswered question.

```powershell
# 1. Start debug Chrome (user-visible browser)
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1

# 2. Verify (Chrome must be started with --remote-debugging-port=9222)
Invoke-RestMethod -Uri "http://127.0.0.1:9222/json/version"
python -m memorycollection.cli cdp-status
# Attach from Playwright:
# browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")

# 3. Check logins
python -m memorycollection.cli check-logins --provider chatgpt --provider gemini

# 4. Full migration (collect from source → inject to targets)
# NOTE: migrate-fresh handles the full pipeline but may need per-target timeout tuning
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp

# Or phased (recommended for debugging):
python -m memorycollection.cli cdp-open --provider chatgpt
python -m memorycollection.cli cdp-collect --store data/memory_store.json --provider chatgpt --raw-file runtime/agent_runs/chatgpt_memory.md
python -m memorycollection.cli build-prompt --store data/memory_store.json --snapshot-id <id> --target-provider grok --output-file runtime/agent_runs/transfer_grok.txt
python -m memorycollection.cli cdp-inject --store data/memory_store.json --snapshot-id <id> --target-provider grok --prompt-file runtime/agent_runs/transfer_grok.txt
```

## Capability Matrix

### Web LLM Memory Migration

| Provider | Status | Capabilities | Region | Notes |
|----------|--------|-------------|--------|-------|
| **ChatGPT** | `verified` | collect + inject | global | CDP-first migration path verified |
| **Gemini** | `verified` | collect + inject + settings_import | global | Settings import via CDP |
| **DeepSeek** | `verified` | collect + inject | cn | CDP-first migration path verified |
| **Kimi** | `verified` | collect + inject | cn | CDP-first migration path verified |
| **Doubao** | `verified` | collect + inject | cn | Conversation-diff cleanup profile |
| **Claude** | `experimental` | collect + inject | global | ProseMirror input; validate selectors before prod |
| **Grok** | `verified` | collect + inject | global | ProseMirror input; CDP migration verified 2026-06-02 |
| **Qwen** | `experimental` | collect + inject | cn | Validate with real CDP session before verified |
| **Yuanbao** | `experimental` | collect + inject | cn | Validate with real CDP session before verified |
| **Mistral** | `scaffold` | collect + inject | global | Default selectors; needs DOM validation |
| **Copilot** | `scaffold` | collect + inject | global | Default selectors; needs DOM validation |
| **Perplexity** | `scaffold` | collect + inject | global | Default selectors; needs DOM validation |
| **Poe** | `scaffold` | collect + inject | global | Default selectors; needs DOM validation |
| **Other** | `manual` | manual_capture + manual_inject | — | Fallback for unsupported providers |

### External App Memory Extraction

| App | Connector | Auth | deep_extract | consolidate | Status |
|-----|-----------|------|-------------|-------------|--------|
| **Notion** | `notion` | API token (`NOTION_API_TOKEN`) | ✅ recursive blocks, DB expansion, sibling dedup | ✅ `consolidate_memory()` | Active |
| **GitHub** | `github` | PAT (`GITHUB_PERSONAL_ACCESS_TOKEN`) | ✅ README, commits, file tree | ✅ `consolidate_memory()` | Active |
| **Gmail** | `gmail` | Google OAuth + MCP fallback | — | — | Scaffold (needs OAuth setup) |
| **Google Calendar** | `google_calendar` | Google OAuth + MCP fallback | — | — | Scaffold (needs OAuth setup) |
| **Google Drive** | `google_drive` | MCP server | — | — | Scaffold (needs MCP) |
| **Slack** | `slack` | MCP server | — | — | Scaffold (needs MCP) |
| **LinkedIn** | `linkedin` | MCP server | — | — | Scaffold (needs MCP) |
| **Calendar** | `calendar` | MCP server | — | — | Scaffold (needs MCP) |

> **How to add a new app**: Implement `IntegrationConnector` protocol → register in `IntegrationRegistry.with_defaults()` → add setup guide in `linked_apps/`. For `consolidate_memory()` support, output raw data with `needs_processing: True` and let the agent process it.

---

## Memory Library Management

```powershell
# View all stored records
python -m memorycollection.cli memory-records --store data/memory_store.json

# List snapshots
python -m memorycollection.cli snapshots --store data/memory_store.json

# List integration memory
python -m memorycollection.cli memory-records  # shows both snapshot and integration records
```

The static UI at `static/` is a viewer/editor for the memory library — it does NOT perform extraction or migration.

---

## Architecture (for agents that need to understand the codebase)

```
src/memorycollection/
├── web_llm/            # Provider profiles, question packs, transfer, extraction
├── integrations/       # External app connectors (Notion, GitHub, Gmail, Slack...)
├── local_memory/       # JSON file-backed stores (snapshots + integration records)
├── memory_bridge.py    # Low-coupling interface to external memory architectures (HMS)
├── agent_surface/      # Capability discovery, agent task generation, onboarding
├── connectors/         # CDP + Playwright browser automation connectors
├── environment/        # local.env loading, browser detection
├── api/                # FastAPI route registrations
├── automation/         # Automation job state machine + collector pipeline
├── orchestration/      # Shared orchestration helpers (collect, inject, migrate)
├── cli.py              # All CLI commands
├── app.py              # FastAPI application factory
└── models.py           # Pydantic models for API
```

**Key design principles**:
- **Agent-mounted**: The CLI/API is the primary interface. The static UI is read-only viewing.
- **Raw → Process → Save**: Connectors output raw data with `needs_processing: True`; the agent does semantic understanding.
- **Never delete**: `upsert_consolidated_record(remove_raw=False)` preserves all history.
- **Template detection is data-driven**: Notion template lines are identified by comparing sibling database rows (intersection), not by regex rules.
- **Low coupling to memory architecture**: `memory_bridge.py` exposes a Protocol that HMS (or any memory system) can implement. If unconfigured, the bridge is a silent no-op.

---

## Common Issues

| Symptom | Likely cause | Fix |
|---------|-------------|-----|
| `gbk codec can't encode` | Windows console encoding | Use `--output-file` or pipe to file |
| Notion returns empty pages | Token doesn't have page access | Share pages with the integration in Notion |
| GitHub only finds public repos | PAT is fine-grained, missing private repo access | Recreate PAT with broader repo permissions |
| `collect-memory` not supported | Connector hasn't implemented `consolidate_memory()` | Use `collect-integration` instead |
| Template content in output | Database entries that are pure templates | Already filtered by sibling intersection; remaining content is unique per-entry |

---

## When to Ask the User for Help

Send `USER_ACTION_REQUIRED` when blocked by login, CAPTCHA, MFA, provider trust checks, account selection, or a missing chat input. Include **what the user must do**, where to do it, why manual action is required, and **how to continue**.

Never ask for passwords, tokens, or CAPTCHA answers in chat.
