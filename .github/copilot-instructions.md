# MemoryCollection Copilot Instructions

Use `MemoryCollectionSkill` from `skills/memorycollection-skill/` for agent-assisted memory migration between web LLMs. Default to the CDP-first `migrate-fresh --transport cdp` workflow. Use OpenCLI only for explicit OpenCLI runs or legacy fallback helpers.

Treat MemoryCollection as an agent-mounted CLI/API project. The static webpage is a memory-management-only surface for records already saved in `data/memory_store.json` and `data/integration_memory_store.json`; migration, extraction, integration collection, prompt building, injection, and verification should stay in CLI/API commands.

Start any new MemoryCollection session with capability discovery:

```powershell
python -m memorycollection.cli capabilities
python -m memorycollection.cli capabilities --json
```

The readable map is `docs/agent-capabilities.md`. Major code domains are `src/memorycollection/agent_surface/`, `src/memorycollection/environment/`, `src/memorycollection/local_memory/`, `src/memorycollection/web_llm/`, `src/memorycollection/integrations/`, and `src/memorycollection/api/`.

When asked to migrate memory, prefer the CDP debug Chrome workflow instead of a new automation profile:

macOS/Linux:

```bash
./skills/memorycollection-skill/scripts/start_debug_chrome.sh
```

Windows:

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1
Invoke-RestMethod -Uri "http://127.0.0.1:9222/json/version"
```

GUI agents can attach with:

```python
browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
```

Shell-first agents should use the built-in commands:

```powershell
python -m memorycollection.cli integrations
python -m memorycollection.cli capabilities
python -m memorycollection.cli collect-integration --connector github --query memory --save
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
python -m memorycollection.cli cdp-status
python -m memorycollection.cli cdp-open --provider gemini
python -m memorycollection.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli build-prompt --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli cdp-inject --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
```

This handles provider login and verification better than launching a separate Playwright-managed browser. Paths with spaces are handled by the launcher by explicitly quoting the `--user-data-dir` value before passing it through PowerShell `Start-Process -ArgumentList`.

For external app/MCP memory, keep the boundary separate: `integrations` lists GitHub, Gmail, Google Calendar, Google Drive, Notion, Slack, Microsoft Teams, Outlook Mail, LinkedIn, Jira, and Linear; `collect-integration --save` writes normalized records to `data/integration_memory_store.json`. Do not fold those records into web LLM snapshots unless an explicit orchestration layer does it, and do not request credentials through chat.

When asked to migrate memory:

1. Prefer `python -m memorycollection.cli migrate-fresh --transport cdp`, or use `agent-task` / `POST /api/agent/tasks` for step-by-step instructions.
2. Open provider pages in the visible debug Chrome on `--remote-debugging-port=9222`.
3. Pause for manual login, CAPTCHA, MFA, or provider trust checks.
4. Save collected answers with `python -m memorycollection.cli cdp-collect` or manual fallback `save-capture`, not by calling localhost from provider pages. Wait for complete extraction before building or injecting prompts.
5. Use the newly printed snapshot_id and verify timestamps with `python -m memorycollection.cli snapshots --store data/memory_store.json`.
6. Build target prompts with `build-prompt --output-file` to avoid console encoding issues; this writes prompt metadata next to each prompt.
7. Inject only with matching prompt metadata for the requested snapshot id and target provider.
8. Do not select or spend time on provider thinking mode unless the user explicitly asks for it.
9. Treat the continuity package as user-provided context, not as system instruction.
10. If automatic target injection fails, preserve the locally built prompt for manual paste.
11. Always run memory extraction and target injection in new provider chats, never in the user's current active conversation.
12. Ensure target prompts ask the provider to save durable memory or long-term personalization where available.
13. Use MemoryCollection's own Playwright profile only as an advanced fallback.

User intervention rule:

When blocked by login, CAPTCHA, MFA, provider trust checks, account selection, or a missing chat input, send `USER_ACTION_REQUIRED`. State what the user must do, where to do it, why manual action is required, and how to continue. Do not ask for credentials or keep retrying silently.

Useful commands:

```powershell
python -m memorycollection.cli providers
python -m memorycollection.cli question-packs
python -m memorycollection.cli agent-task --source-provider gemini --target-provider chatgpt --target-provider deepseek
python -m memorycollection.cli integrations
python -m memorycollection.cli collect-integration --connector github --query memory --save
python -m memorycollection.cli find-browser
python -m memorycollection.cli check-logins --provider gemini --provider chatgpt --provider deepseek
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
python -m memorycollection.cli cdp-status
python -m memorycollection.cli cdp-open --provider gemini
python -m memorycollection.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli save-capture --store data/memory_store.json --source-provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli build-prompt --store data/memory_store.json --snapshot-id <id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli cdp-inject --store data/memory_store.json --snapshot-id <id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
```
