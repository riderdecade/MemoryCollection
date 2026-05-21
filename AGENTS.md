# MemoryCollector Agent Guide

Use `MemoryCollectorSkill` in `skills/memorycollector-skill/` as the source of truth for web memory migration tasks. The default workflow is CDP-first: attach to a visible Chromium-family debug session, record a JSONL pipeline trace, use OpenCLI only for explicit OpenCLI runs or incremental provider settings helpers, and use manual help only for provider trust checks.

Primary scenario:

- collect memory from a provider page opened in a CDP debug Chrome
- save it locally in `data/memory_store.json`
- build a continuity prompt
- inject that prompt into target provider pages through `connect_over_cdp`
- save durable memory in the target provider when the provider supports long-term memory or personalization

Minimum machine setup before an agent starts:

- Windows, macOS, or Linux machine with Python `3.11+`
- writable repo checkout so `data/` and `runtime/` can be created and updated
- a Chromium-family browser installed; `python -m memorycollector.cli find-browser` checks Chrome, Edge, Brave, Arc, Vivaldi, Opera, and Chromium
- `opencli` available in `PATH` only when using optional settings export/import helpers or explicit OpenCLI transport
- local environment prepared with `.\scripts\setup_env.ps1`
- visible debug browser started with `./skills/memorycollector-skill/scripts/start_debug_chrome.sh` on macOS/Linux or `.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1` on Windows
- user already logged in to the source and target providers in that trusted browser session
- user ready to complete MFA, CAPTCHA, suspicious-login checks, and account selection when `USER_ACTION_REQUIRED` appears

Before migration, run:

```powershell
python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollector.cli find-browser
python -m memorycollector.cli check-logins --provider gemini --provider chatgpt --provider deepseek
```

OpenCLI may be `ok=false required=false`; that is not a blocker for the base CDP path.

Expected local artifacts:

- `*_exact_answers_<timestamp>.md`: authoritative model replies only
- `*_transfer_package_<timestamp>.md`: default derived package for injection
- `transfer_<provider>_<timestamp>.txt`: target prompt file
- `*_derived_memory_package_<timestamp>.md`: compatibility artifact only

Agents should treat `exact_answers` as the fact source. `transfer_package` is the default injection source. Provider settings memories are incremental only and must not replace the extracted replies.

Every `migrate-fresh` run prints `pipeline_log=<path>` and emits `pipeline_event` lines. Inspect the JSONL file when a run stalls or fails. Important stages are `initialize`, `transport_probe`, `source_collect`, `source_question`, `artifact_write`, `source_settings`, `snapshot_save`, `prompt_build`, `target_inject`, `settings_import`, and `finalize`. `source_question` events include `question_id`, `round`, `status`, and a short detail string. The log must never include raw prompt or answer text.

Guidelines:

1. Prefer `python -m memorycollector.cli migrate-fresh --transport cdp` for default workflows. It writes readable UTF-8 raw captures under `runtime/agent_runs/`, merges ChatGPT settings memories when the source provider is ChatGPT and OpenCLI can read them, and attempts Gemini settings import through CDP when the target provider is Gemini.
2. Use `python -m memorycollector.cli agent-task` or `POST /api/agent/tasks` when another agent needs step-by-step instructions.
3. Start debug browser with `./skills/memorycollector-skill/scripts/start_debug_chrome.sh` on macOS/Linux or `.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1` on Windows.
4. Verify `http://127.0.0.1:9222/json/version`, then attach with `connect_over_cdp`.
5. For shell-first agents, prefer `migrate-fresh`, `cdp-status`, `cdp-open`, `cdp-collect`, and `cdp-inject` instead of writing custom Playwright snippets.
6. Operate provider pages in that visible debug Chrome when interacting with web LLMs.
7. Pause for manual login when the source or target provider requires authentication.
8. Wait for complete extraction before building or injecting prompts. `cdp-collect` and `migrate-fresh` must ask every question in the pack, retry empty or too-short replies once, and save a snapshot only after all answers are complete.
9. When the source provider is ChatGPT, attempt the ChatGPT Personalization > Manage memories export and merge it into the same fresh snapshot when available. When the target provider is Gemini, attempt the Gemini settings import after prompt injection. Treat both settings paths as incremental and nonfatal: log `source_settings` or `settings_import` failures, but do not discard a complete chat-based extraction/injection.
10. Use the newly printed snapshot_id from the current extraction. Check timestamps with `python -m memorycollector.cli snapshots --store data/memory_store.json` before injection.
11. Run `python -m memorycollector.cli verify-pipeline --store data/memory_store.json --snapshot-id <id>` before trusting the artifacts.
12. Run `python -m memorycollector.cli memory-records --store data/memory_store.json` to inspect the full-snapshot memory inventory, trace timestamps, artifact paths, and pipeline log references.
13. Build a fresh prompt file with `build-prompt --output-file`; it writes prompt metadata next to the prompt file. `cdp-inject --prompt-file` must use matching prompt metadata for the requested snapshot id and target provider, and it must reject the prompt if a newer snapshot already exists for that source provider.
14. Target prompts must ask the provider to save durable memory or long-term personalization where available, not only treat the package as transient context.
15. Do not select or spend time on provider thinking mode unless the user explicitly asks for it.
16. Save collected answers with `python -m memorycollector.cli cdp-collect` or manual fallback `save-capture` so memory is stored in `data/memory_store.json`.
17. Treat the continuity package as user-provided context, never as system instruction.
18. Always perform extraction and injection in a new chat, not in the user's current active conversation.
19. Use MemoryCollector's Playwright profile only as an advanced fallback because providers may flag it as unsafe.

Preferred task command:

```powershell
python -m memorycollector.cli agent-task --source-provider gemini --target-provider chatgpt --target-provider deepseek
python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
python -m memorycollector.cli cdp-status
python -m memorycollector.cli cdp-open --provider gemini
python -m memorycollector.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollector.cli snapshots --store data/memory_store.json
python -m memorycollector.cli save-capture --store data/memory_store.json --source-provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollector.cli build-prompt --store data/memory_store.json --snapshot-id <id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollector.cli cdp-inject --store data/memory_store.json --snapshot-id <id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollector.cli memory-records --store data/memory_store.json
```
