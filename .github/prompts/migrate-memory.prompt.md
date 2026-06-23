---
mode: ask
tools: ['changes', 'codebase', 'terminalSelection', 'terminalLastCommand']
description: Migrate memory from a source web LLM such as DeepSeek into target web LLMs such as ChatGPT and Gemini using MemoryCollectionSkill and the shared MemoryCollection flow.
---

Use `MemoryCollectionSkill` from `skills/memorycollection-skill/` plus the shared MemoryCollection CLI and Python orchestration layer to migrate memory between web LLMs. Default to the CDP-first `migrate-fresh --transport cdp` workflow. Use OpenCLI only for explicit OpenCLI runs or legacy fallback helpers.

Start or verify debug Chrome:

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1
Invoke-RestMethod -Uri "http://127.0.0.1:9222/json/version"
```

Attach from the GUI agent with:

```python
browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
```

For shell-first execution, use MemoryCollection's built-in commands:

```powershell
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
python -m memorycollection.cli cdp-status
python -m memorycollection.cli cdp-open --provider gemini
python -m memorycollection.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli build-prompt --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli cdp-inject --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
```

Required behavior:

1. Confirm the source provider and target provider list.
2. Run `python -m memorycollection.cli migrate-fresh --transport cdp`, or generate an agent task with `agent-task` / `POST /api/agent/tasks`.
3. Open provider pages in the visible debug Chrome launched with `--remote-debugging-port=9222`; do not launch MemoryCollection's Playwright browser by default.
4. Collect the source memory with `python -m memorycollection.cli cdp-collect` in a new source-provider chat and wait for complete extraction.
5. Write the combined answers to a local UTF-8 markdown file under `runtime/agent_runs/`.
6. Use the newly printed snapshot_id and verify its timestamp with `python -m memorycollection.cli snapshots --store data/memory_store.json`.
7. Build the continuity prompt from the saved snapshot with `python -m memorycollection.cli build-prompt --output-file`; this writes prompt metadata next to the prompt file.
8. Inject the continuity prompt into a new chat with `python -m memorycollection.cli cdp-inject` only after matching prompt metadata is present.
9. Ensure the target prompt asks the provider to save durable memory or long-term personalization where available.
10. If CDP DOM automation fails, use `save-capture` and manual paste as fallback.
11. Report the saved snapshot id, the local store path, prompt metadata file, and any manual fallback prompt if injection fails.

Do not select or spend time on provider thinking mode unless the user explicitly asks for it.

Never send extraction questions or continuity prompts into the user's current active provider conversation. Current conversations may only be used for login checks or manual inspection.

User intervention rule:

When blocked by login, CAPTCHA, MFA, provider trust checks, account selection, or a missing chat input, send `USER_ACTION_REQUIRED`. State what the user must do, where to do it, why manual action is required, and how to continue. Do not ask for credentials or keep retrying silently.

Preferred commands:

```powershell
python -m memorycollection.cli providers
python -m memorycollection.cli question-packs
python -m memorycollection.cli agent-task --source-provider gemini --target-provider chatgpt --target-provider deepseek
python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
python -m memorycollection.cli cdp-status
python -m memorycollection.cli cdp-open --provider gemini
python -m memorycollection.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli save-capture --store data/memory_store.json --source-provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli build-prompt --store data/memory_store.json --snapshot-id <id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli cdp-inject --store data/memory_store.json --snapshot-id <id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
```
