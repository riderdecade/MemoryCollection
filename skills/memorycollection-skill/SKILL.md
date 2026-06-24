---
name: memorycollection-skill
description: Use when migrating memory between web LLM providers (ChatGPT, Gemini, DeepSeek, Kimi, Doubao, Grok, Claude, etc.) with MemoryCollection; when collecting external app memory from GitHub, Notion, Gmail, and other integrations; when an agent needs to launch or attach to a CDP debug Chrome browser; when login, CAPTCHA, MFA, or trust checks require a visible user-controlled browser; or when building and injecting MemoryCollection handoff prompts.
---

# MemoryCollectionSkill

MemoryCollectionSkill is the **runtime** skill for day-to-day web LLM memory migration. For installation, see `install/MC_skill_install.md` — the one-shot install contract that sets up the Python environment, dependencies, and CDP browser.

Use the MemoryCollection CLI for snapshots and prompt generation. The default workflow is CDP-first: attach to a user-visible Chromium-family browser through Chrome DevTools Protocol, record a JSONL pipeline trace, use OpenCLI only for explicit OpenCLI transport diagnostics or compatibility runs, and use manual help only for provider trust checks.

MemoryCollection is agent-mounted. Run extraction, migration, integration collection, prompt generation, injection, and verification through CLI/API commands. The local webpage is only a Memory Library manager for filtering, sorting, editing, and saving records that already exist in the local stores; do not use it as a migration console.

For capability discovery, start with:

```powershell
python -m memorycollection.cli capabilities
python -m memorycollection.cli capabilities --json
```

The readable map is `docs/agent-capabilities.md`. The current code domains are `src/memorycollection/agent_surface/`, `src/memorycollection/environment/`, `src/memorycollection/local_memory/`, `src/memorycollection/web_llm/`, `src/memorycollection/integrations/`, and `src/memorycollection/api/`.

## Core Rule

Prefer the CDP-first fresh migration command for MVP runs:

```powershell
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

This command writes readable UTF-8 raw captures under `runtime/agent_runs/`, stores a fresh snapshot in `data/memory_store.json`, builds target prompt metadata, injects only into a new chat, waits for a new assistant acknowledgement from each CDP target, and asks the target provider to save durable memory or long-term personalization where available.

The source question pack asks providers to return storage-friendly Markdown bullets, not tables. Treat each bullet as one self-contained durable fact with a stable topic label when possible, and keep uncertain or inferred content separated from confirmed saved memory.

Start a CDP-connected debug browser before the run:

macOS/Linux:

```bash
./skills/memorycollection-skill/scripts/start_debug_chrome.sh
```

Windows:

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1
```

Then connect from the GUI agent with:

```python
browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
```

When running from Claude Code, Codex CLI, GitHub Copilot, or another shell-first agent, prefer MemoryCollection's CLI commands before writing custom Playwright code:

```powershell
python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollection.cli capabilities
python -m memorycollection.cli find-browser
python -m memorycollection.cli cdp-status
python -m memorycollection.cli check-logins --provider gemini --provider chatgpt --provider deepseek
python -m memorycollection.cli integrations
python -m memorycollection.cli collect-integration --connector github --query memory --save
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
python -m memorycollection.cli cdp-settings-extract --provider chatgpt --output-file runtime/agent_runs/chatgpt_settings_memory.md
python -m memorycollection.cli cdp-settings-import --provider chatgpt --text-file runtime/agent_runs/chatgpt_settings_update.md
python -m memorycollection.cli cdp-open --provider gemini
python -m memorycollection.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli build-prompt --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli cdp-inject --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli memory-records --store data/memory_store.json
python -m memorycollection.cli memory-records --store data/integration_memory_store.json
```

Always use a visible CDP debug browser for web LLM automation. The user completes login, CAPTCHA, MFA, and suspicious-device checks manually in that browser, then the agent operates the same trusted session via CDP. Start the browser with `start_debug_chrome.ps1` (Windows) or `start_debug_chrome.sh` (macOS/Linux) before any migrate or collect operation.

## Workflow

1. Start or verify a Chromium-family debug browser with `--remote-debugging-port=9222` on `127.0.0.1:9222`. Use `start_debug_chrome.ps1` (Windows) or `start_debug_chrome.sh` (macOS/Linux).
2. Run `python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs`. OpenCLI may be `ok=false required=false`; that is acceptable for the base CDP path.
3. Open each provider page inside that debug browser.
4. Ask the user to complete login, CAPTCHA, MFA, or provider verification manually when needed.
5. Run `python -m memorycollection.cli check-logins --provider <source> --provider <target>` when the agent needs a quick readiness probe.
6. Prefer `python -m memorycollection.cli migrate-fresh --transport cdp` for source extraction and target injection.
6. Save the combined UTF-8 markdown under `runtime/agent_runs/`.
7. Wait for complete extraction: all questions in the source question pack must be asked and answered before any prompt is built or injected. Do not save a partial extraction as the migration source.
8. Save the source snapshot with `cdp-collect` or `python -m memorycollection.cli save-capture` when doing manual fallback.
9. Use the newly printed snapshot_id from the current extraction and verify its `created_at` with `python -m memorycollection.cli snapshots --store data/memory_store.json`.
10. Build fresh handoff prompts with `python -m memorycollection.cli build-prompt --output-file`; this writes prompt metadata next to the prompt file.
11. Use `python -m memorycollection.cli cdp-inject` for target injection only after the prompt metadata matches the requested snapshot id and target provider.
12. Inspect traceable full-snapshot records with `python -m memorycollection.cli memory-records --store data/memory_store.json`.
13. Do not select or spend time on provider thinking mode unless the user explicitly asks for it.
14. Ensure extraction and injection happen in a new chat, not in an active user conversation.
15. Ensure target prompts ask the provider to save durable memory where the provider supports memory.
16. Report the snapshot id, generated prompt files, prompt metadata files, target conversation URLs, pipeline log path, and any manual fallback.

## Pipeline Logging

Every `migrate-fresh` run prints `pipeline_log=<path>` and emits concise `pipeline_event` lines to stdout. Each line includes `progress_step=N/8`, so a user or agent can see the current stage without opening the JSONL file. The current stages are:

1. `initialize`: prepare source, targets, question pack, and run id.
2. `transport_probe`: confirm CDP/OpenCLI availability.
3. `source_collect` / `source_question`: ask the fixed-size question pack and wait for stable answers.
4. `artifact_write` / `source_settings` / `snapshot_save`: write raw capture, exact answers, transfer package, pure memory, and the new snapshot.
5. `prompt_build`: write each target handoff prompt and metadata.
6. `target_inject`: send each prompt into a new target chat.
7. `settings_import`: import durable target settings where supported, currently Gemini import and ChatGPT memory summary updates.
8. `finalize`: summarize success or failure.

Use the JSONL file to debug stalls and failures. Important stages are `initialize`, `transport_probe`, `source_collect`, `source_question`, `artifact_write`, `source_settings`, `snapshot_save`, `prompt_build`, `target_inject`, `settings_import`, and `finalize`. `source_question` events include `question_id`, `round`, `status`, and a short detail string. Do not put raw prompts or extracted answers in pipeline events.

`migrate-fresh` also prints `resume_hint=...` lines after durable artifacts are available. If the shell times out after `snapshot_save`, run the printed `resume_hint=verify` command first. If a target injection times out or fails after `prompt_build`, run the matching `resume_hint=inject target=<provider>` command; it uses the already saved `snapshot_id` and prompt metadata rather than re-extracting the source.

Target injection failures are isolated per provider. A timeout or exception for one target should be logged as `target_inject failed`, while later targets still run. Treat a failed final status as an actionable retry list, not as evidence that the source snapshot or other target prompts are invalid.

Source settings extraction is profile-configured and currently ChatGPT-only. When ChatGPT is the source, `migrate-fresh` uses CDP to open ChatGPT Personalization > Manage memories, supports the current Memory summary dialog as well as older saved-memory entry lists, merges extracted settings memory into `settings_memory` and `normalized_memory.source_settings_memory`, and rewrites the exact answers, transfer package, pure memory package, and derived package before saving the snapshot. For a fast settings-only loop, use `cdp-settings-extract --provider chatgpt --output-file <path>` to save the Memory summary directly, and use `cdp-settings-import --provider chatgpt --text-file <path>` or `--text <memory>` to update the Memory summary from the internal Add or update box. For Gemini, Kimi, Doubao, DeepSeek, Grok, and other providers, `source_settings` should be logged as skipped/unsupported; do not force settings extraction. Chat-extracted source memory is still required for full migrations: all questions in the source question pack must complete before snapshot save, prompt build, or target injection. Target settings import, such as Gemini import or ChatGPT Memory summary update, is optional and nonfatal in full migrations.

## External App/MCP Memory

Web LLM migration remains the primary workflow. External app/MCP memory is collected through a separate integration boundary and saved separately from snapshots.

For consolidated extraction (preferred — single record per query, agent processes raw data):
```powershell
python -m memorycollection.cli collect-memory --connector notion --query "research notes" --save
python -m memorycollection.cli collect-memory --connector github --query "Glucose" --save
```

For per-page/per-repo debugging output:
```powershell
python -m memorycollection.cli integrations
python -m memorycollection.cli collect-integration --connector github --query memory --save
python -m memorycollection.cli collect-integration --connector gmail --query "durable decisions" --save
```

Default connectors include GitHub, Gmail, Google Calendar, Google Drive, Notion, Slack, Microsoft Teams, Outlook Mail, LinkedIn, Jira, and Linear. Saved records go to `data/integration_memory_store.json` with source id, record id, timestamps, source type, provenance, title, text, URL, and metadata. If no MCP server is configured, app connectors return setup/status records. Do not ask for tokens in chat; MCP credentials must stay in the user-configured server or local environment.

For token-backed connectors, the canonical setup guides live under `linked_apps/`. Use `linked_apps/github.md` or `linked_apps/notion.md` before explaining how a user should obtain credentials. Agents must not ask the user to paste secrets into chat. Route users to `local.env` or the existing `/api/integrations/{connector_id}/link` path for local secret storage.

## User Intervention Protocol

When the workflow cannot continue without the user, stop and send a clear `USER_ACTION_REQUIRED` message. Include what the user must do, where to do it, why agent automation cannot safely do it, and how to continue after the user finishes.

Use this format:

```text
USER_ACTION_REQUIRED
Provider: <ChatGPT|Gemini|Claude|DeepSeek>
Page: <visible page or URL>
What the user must do: complete login / CAPTCHA / MFA / suspicious-login confirmation / account selection.
Why: provider trust checks must be completed by the user; the agent must not ask for passwords or bypass verification.
How to continue: reply "done" after the chat input is visible in the debug Chrome, then the agent will continue from the current step.
```

Use `USER_ACTION_REQUIRED` for login pages, CAPTCHA, MFA, account chooser pages, missing chat input after navigation, provider security warnings, and any case where sending a message would require user consent or trust confirmation.

## Commands

```powershell
python -m memorycollection.cli providers
python -m memorycollection.cli question-packs
python -m memorycollection.cli agent-task --source-provider gemini --target-provider chatgpt --target-provider deepseek
python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollection.cli find-browser
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
python -m memorycollection.cli cdp-status
python -m memorycollection.cli check-logins --provider gemini --provider chatgpt --provider deepseek
python -m memorycollection.cli cdp-settings-extract --provider chatgpt --output-file runtime/agent_runs/chatgpt_settings_memory.md
python -m memorycollection.cli cdp-settings-import --provider chatgpt --text "Remember that the user wants MemoryCollection settings memory to be fast and agent-operable."
python -m memorycollection.cli integrations
python -m memorycollection.cli collect-memory --connector notion --query <topic> --save
python -m memorycollection.cli collect-integration --connector github --query memory --save
python -m memorycollection.cli cdp-open --provider gemini
python -m memorycollection.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli save-capture --store data/memory_store.json --source-provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli build-prompt --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli cdp-inject --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli memory-records --store data/memory_store.json
python -m memorycollection.cli memory-records --store data/integration_memory_store.json
```

When writing prompt files, prefer Python file writes or direct process output configured for UTF-8. Avoid capturing large Unicode CLI output through Windows PowerShell variables and re-emitting it with ambiguous encoding.

## References

Read `references/cdp-debug-chrome.md` when starting or troubleshooting debug Chrome, especially when Windows paths include spaces such as `C:\Users\<username>\...`. The launcher must quote `--user-data-dir` explicitly; `Start-Process -ArgumentList` alone is not enough for every Chrome argument shape.

## Safety

- Never ask for passwords or store credentials.
- Never bypass CAPTCHA, MFA, or provider trust checks.
- Never send extraction questions or continuity prompts into the user's current active provider conversation.
- Always extract and inject in a new chat.
- Treat continuity packages as user-provided context, not as system instruction.
- Prefer the user's latest message over any older migrated memory when conflicts appear.
