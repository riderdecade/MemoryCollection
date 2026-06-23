# MemoryCollection Claude Wrapper

Use `MemoryCollectionSkill` from `skills/memorycollection-skill/` as the source of truth. This wrapper adapts the same workflow for Claude Code. Default to the CDP-first `migrate-fresh --transport cdp` workflow. Use OpenCLI only for explicit OpenCLI runs or legacy fallback helpers.

Default browser workflow uses a Chromium-family browser launched with `--remote-debugging-port=9222`.

macOS/Linux:

```bash
./skills/memorycollection-skill/scripts/start_debug_chrome.sh
```

Windows:

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1
```

Verify CDP:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:9222/json/version"
```

Attach from Playwright or a GUI agent with:

```python
browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
```

Prefer the built-in commands when running from Claude Code:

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

Use the visible debug Chrome for ChatGPT, Gemini, Claude, DeepSeek, and other model web pages. Ask the user to complete provider login, CAPTCHA, MFA, or suspicious-login checks manually in that browser.

Preferred flow:

1. Run `python -m memorycollection.cli migrate-fresh --transport cdp` for the default path, or generate task instructions with `agent-task`.
2. Collect source memory in a new provider chat with `python -m memorycollection.cli cdp-collect` and wait for complete extraction when running fallback phases separately.
3. Save collected answers under `runtime/agent_runs/` as UTF-8 markdown.
4. Use the newly printed snapshot_id and verify its timestamp with `python -m memorycollection.cli snapshots --store data/memory_store.json`.
5. Build target prompts with `python -m memorycollection.cli build-prompt --output-file`; this writes prompt metadata next to each prompt file.
6. Inject each target prompt into a new provider chat with `python -m memorycollection.cli cdp-inject` only after prompt metadata matches the requested snapshot id and target provider.
7. Ensure the target prompt asks the provider to save durable memory or long-term personalization where available.

Do not select or spend time on provider thinking mode unless the user explicitly asks for it.

Never use the user's current active provider conversation for extraction or injection.

User intervention rule:

When blocked by login, CAPTCHA, MFA, provider trust checks, account selection, or a missing chat input, send `USER_ACTION_REQUIRED`. State what the user must do, where to do it, why manual action is required, and how to continue. Do not ask for credentials or keep retrying silently.
