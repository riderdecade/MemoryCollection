---
name: memorycollection-web-migration
description: Use when Codex is asked to migrate memory or continuity between ChatGPT, Gemini, Claude, DeepSeek, or other web LLMs with MemoryCollection; when provider login or verification requires a trusted visible browser; or when Codex needs to attach to a Chrome DevTools Protocol browser with --remote-debugging-port=9222 and connect_over_cdp.
---

# MemoryCollection Web Migration

Use the repository source skill at `skills/memorycollection-skill/` as the authority. This wrapper only adapts MemoryCollectionSkill for Codex. Default to the CDP-first `migrate-fresh --transport cdp` workflow. Use OpenCLI only for explicit OpenCLI runs or legacy fallback helpers.

## Required Browser Path

Prefer the CDP debug Chrome workflow:

macOS/Linux:

```bash
./skills/memorycollection-skill/scripts/start_debug_chrome.sh
```

Windows:

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1
```

Verify:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:9222/json/version"
```

Attach:

```python
browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
```

Prefer MemoryCollection's built-in commands before writing custom Playwright snippets:

```powershell
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
python -m memorycollection.cli find-browser
python -m memorycollection.cli check-logins --provider gemini --provider chatgpt --provider deepseek
python -m memorycollection.cli cdp-status
python -m memorycollection.cli cdp-open --provider gemini
python -m memorycollection.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli build-prompt --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli cdp-inject --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
```

Do not default to MemoryCollection's Playwright-managed browser profile for mainstream web LLM login flows. Ask the user to complete login, CAPTCHA, MFA, or provider verification in the visible debug Chrome, then continue through CDP.

## Migration Flow

1. Run `python -m memorycollection.cli migrate-fresh --transport cdp` for the default path.
2. Start or verify debug Chrome on `127.0.0.1:9222` before provider interaction.
3. Open source and target provider pages in that Chrome.
4. Use new chats for extraction and injection.
5. Save source memory with `python -m memorycollection.cli cdp-collect`, or use `save-capture` as a manual fallback. Wait for complete extraction before continuing.
6. Use the newly printed snapshot_id and verify its timestamp with `python -m memorycollection.cli snapshots --store data/memory_store.json`.
7. Build prompts with `python -m memorycollection.cli build-prompt --output-file`; this writes prompt metadata next to each prompt file.
8. Inject prompts into new target-provider chats with `python -m memorycollection.cli cdp-inject` only after prompt metadata matches the requested snapshot id and target provider.
9. Ensure target prompts ask the provider to save durable memory or long-term personalization where available.

Do not select or spend time on provider thinking mode unless the user explicitly asks for it.

Never send extraction questions or continuity prompts into the user's current active provider conversation.

## User Intervention

When blocked by login, CAPTCHA, MFA, provider trust checks, account selection, or a missing chat input, send `USER_ACTION_REQUIRED`. State what the user must do, where to do it, why manual action is required, and how to continue. Do not ask for credentials or keep retrying silently.
