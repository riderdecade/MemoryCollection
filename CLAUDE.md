# MemoryCollector for Claude Code

Use `MemoryCollectorSkill` in `skills/memorycollector-skill/` as the source of truth for web LLM memory migration tasks. Default to the CDP-first `migrate-fresh --transport cdp` workflow. OpenCLI is optional and should be used only for explicit OpenCLI runs or incremental provider settings helpers.

MemoryCollector is an agent-mounted CLI/API workflow. The local webpage is only a Memory Library manager for stored web snapshots and external app records; do not use it for extraction, migration, transfer prompt generation, browser automation, or onboarding.

Start by discovering capabilities:

```powershell
python -m memorycollector.cli capabilities
python -m memorycollector.cli capabilities --json
```

The readable capability map is [docs/agent-capabilities.md](docs/agent-capabilities.md). Code domains are split across `src/memorycollector/agent_surface/`, `src/memorycollector/environment/`, `src/memorycollector/local_memory/`, `src/memorycollector/web_llm/`, `src/memorycollector/integrations/`, and `src/memorycollector/api/`.

For ChatGPT, Gemini, Claude, DeepSeek, and similar provider web pages, prefer a user-visible Chromium-family browser launched with Chrome DevTools Protocol.

macOS/Linux:

```bash
./skills/memorycollector-skill/scripts/start_debug_chrome.sh
```

Windows:

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1
```

Verify the browser is reachable:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:9222/json/version"
```

Attach from Playwright or a GUI-capable agent with:

```python
browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
```

Prefer these MemoryCollector commands before writing custom browser automation:

```powershell
python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
python -m memorycollector.cli capabilities
python -m memorycollector.cli find-browser
python -m memorycollector.cli check-logins --provider gemini --provider chatgpt --provider deepseek
python -m memorycollector.cli integrations
python -m memorycollector.cli collect-integration --connector github --query memory --save
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
python -m memorycollector.cli cdp-status
python -m memorycollector.cli cdp-open --provider gemini
python -m memorycollector.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollector.cli snapshots --store data/memory_store.json
python -m memorycollector.cli build-prompt --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollector.cli cdp-inject --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollector.cli memory-records --store data/memory_store.json
```

Do not default to a fresh Playwright-managed browser profile for provider login flows. A visible debug Chrome lets the user complete login, CAPTCHA, MFA, and suspicious-device checks manually, then lets the agent continue through CDP.

External app/MCP memory is separate from web LLM migration. Use `integrations` and `collect-integration --save` for GitHub, Gmail, Google Calendar, Google Drive, Notion, Slack, Microsoft Teams, Outlook Mail, LinkedIn, Jira, and Linear records. Saved records go to `data/integration_memory_store.json` with source ids, timestamps, provenance, and conflict-safe upserts. Do not ask for tokens in chat; MCP credentials must stay in the user-configured MCP server or local environment.

Preferred workflow:

1. Run `python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs` after setup and debug Chrome startup.
2. Open source and target provider pages in the debug Chrome started with `--remote-debugging-port=9222`.
3. Run `python -m memorycollector.cli migrate-fresh --transport cdp` for the default full pipeline, or use `cdp-collect` and `cdp-inject` for manual phased debugging.
4. Save collected answers under `runtime/agent_runs/` as UTF-8 markdown.
5. Use the newly printed snapshot_id and verify the timestamp with `python -m memorycollector.cli snapshots --store data/memory_store.json`.
6. Verify artifacts with `python -m memorycollector.cli verify-pipeline --store data/memory_store.json --snapshot-id <snapshot_id>`.
7. Inspect traceable full-snapshot memory records with `python -m memorycollector.cli memory-records --store data/memory_store.json`.
8. Ensure the target prompt asks the provider to save durable memory or long-term personalization where available.

Do not select or spend time on provider thinking mode unless the user explicitly asks for it.

Never use the user's current active provider conversation for extraction or injection.

Avoid routing large Chinese prompts through PowerShell variables or reprinting them with ambiguous console encodings. Use `--output-file` and read/write UTF-8 files directly.

User intervention rule:

When blocked by login, CAPTCHA, MFA, provider trust checks, account selection, or a missing chat input, send `USER_ACTION_REQUIRED`. Include what the user must do, where to do it, why manual action is required, and how to continue. Do not ask for passwords, tokens, or CAPTCHA answers.
