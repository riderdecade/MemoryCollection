# MemoryCollector Examples

These examples use placeholder providers and synthetic data. Do not paste real memory contents into issues, tests, or examples.

## CDP-First Migration

Start a visible debug browser:

macOS/Linux:

```bash
./skills/memorycollector-skill/scripts/start_debug_chrome.sh
```

Windows:

```powershell
.\skills\memorycollector-skill\scripts\start_debug_chrome.ps1
```

Check the endpoint:

```powershell
python -m memorycollector.cli cdp-status
python -m memorycollector.cli check-logins --provider gemini --provider chatgpt --provider deepseek
```

Run a fresh migration from Gemini to ChatGPT and DeepSeek:

```powershell
python -m memorycollector.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp
```

Verify the captured snapshot before trusting it:

```powershell
python -m memorycollector.cli verify-pipeline --store data/memory_store.json --snapshot-id <snapshot_id>
python -m memorycollector.cli memory-records --store data/memory_store.json --snapshot-id <snapshot_id>
```

## Phased Debugging

Collect first:

```powershell
python -m memorycollector.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
```

Build a target prompt:

```powershell
python -m memorycollector.cli build-prompt --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
```

Inject it into a new target chat:

```powershell
python -m memorycollector.cli cdp-inject --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
```

## User Action Required

If a command prints `USER_ACTION_REQUIRED`, complete the requested step in the visible browser, such as login, MFA, CAPTCHA, provider trust confirmation, account selection, or opening the required page. Then rerun the same command or continue from the printed artifact path.
