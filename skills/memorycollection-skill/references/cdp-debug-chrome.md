# CDP Debug Browser Workflow

Use this workflow when web LLM providers reject automation profiles or require login, CAPTCHA, MFA, or trusted-device checks.

## Recommended Startup

Use the bundled launcher from the MemoryCollection repo root.

macOS/Linux:

```bash
./skills/memorycollection-skill/scripts/start_debug_chrome.sh
```

Windows:

```powershell
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1
```

Both launchers auto-detect Chromium-family browsers. The PowerShell launcher explicitly quotes the `--user-data-dir` value before passing it through `Start-Process -ArgumentList`. This is required because `Start-Process` can still split an argument value that contains spaces. The launcher handles paths such as:

```text
C:\Users\<username>\AppData\Local\Google\Chrome\User Data
```

The default profile directory is:

```text
runtime\debug-chrome-profile
```

This is intentionally separate from the user's ordinary browser profile. The user logs into each model provider once in this debug profile, then agents reuse that trusted login state through CDP.

## Why Not Default Directly To Chrome Default

This command is easy to get wrong:

```powershell
"C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="C:\Users\<username>\AppData\Local\Google\Chrome\User Data\Default"
```

Issues:

- `--user-data-dir` should normally point to the Chrome user-data root, not the `Default` profile subdirectory.
- If a normal Chrome is already using that profile, Chrome may ignore the new flags or refuse the profile lock.
- Some shells split paths with spaces if the command is built as one raw string.

If the user explicitly wants the real Default profile, use:

```powershell
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$userData = "C:\Users\<username>\AppData\Local\Google\Chrome\User Data"
$args = @(
  "--remote-debugging-port=9222",
  "--user-data-dir=`"$userData`"",
  "--profile-directory=Default",
  "--new-window",
  "about:blank"
)
Start-Process -FilePath $chrome -ArgumentList $args
```

Close ordinary Chrome first before using the real Default profile. Prefer the dedicated debug profile for repeatable agent work.

## Verification

After startup, verify CDP:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:9222/json/version"
```

Expected result includes:

```text
Browser
Protocol-Version
webSocketDebuggerUrl
```

List tabs:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:9222/json/list"
```

MemoryCollection also exposes shell-friendly CDP commands for Claude Code, Codex CLI, and GitHub Copilot:

```powershell
python -m memorycollection.cli cdp-status
python -m memorycollection.cli find-browser
python -m memorycollection.cli check-logins --provider gemini --provider chatgpt --provider deepseek
python -m memorycollection.cli cdp-open --provider gemini
python -m memorycollection.cli cdp-collect --store data/memory_store.json --provider gemini --raw-file runtime/agent_runs/gemini_memory.md --tag agent-assisted --tag cdp-debug-chrome
python -m memorycollection.cli snapshots --store data/memory_store.json
python -m memorycollection.cli build-prompt --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --output-file runtime/agent_runs/transfer_chatgpt.txt
python -m memorycollection.cli cdp-inject --store data/memory_store.json --snapshot-id <snapshot_id> --target-provider chatgpt --prompt-file runtime/agent_runs/transfer_chatgpt.txt
```

Prefer these CLI commands — do not write raw Playwright automation. The CDP connector (`connectors/cdp.py`) handles all browser interaction through the debug Chrome session.
`cdp-collect` must finish every question before a snapshot is saved. Use the newly printed snapshot_id and the `snapshots` command to verify timestamps before building prompts. `build-prompt --output-file` writes prompt metadata next to the prompt file, and `cdp-inject --prompt-file` verifies that metadata before sending.

Connect from Python:

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    context = browser.contexts[0]
    page = context.new_page()
    page.goto("https://chatgpt.com/")
```

## Provider Flow

1. Start debug browser.
2. Open ChatGPT, Gemini, Claude, or DeepSeek in that browser.
3. Let the user complete login and checks manually.
4. Verify the chat input exists.
5. Start a new chat before asking memory questions or injecting handoff prompts.
6. Save all MemoryCollection artifacts locally before injection.

## User Intervention Protocol

When provider automation is blocked, send a `USER_ACTION_REQUIRED` message instead of waiting silently or retrying blindly. The message must state what the user must do, the exact provider/page, why manual action is required, and how to continue.

Template:

```text
USER_ACTION_REQUIRED
Provider: DeepSeek
Page: https://chat.deepseek.com/sign_in
What the user must do: sign in and complete any CAPTCHA, MFA, or suspicious-login check in the debug Chrome window.
Why: provider trust checks must be completed by the user; the agent cannot handle credentials or bypass verification.
How to continue: reply "done" when the normal chat input is visible, and I will continue the migration from this step.
```

Use the same format when ChatGPT, Gemini, Claude, or another provider shows login, CAPTCHA, MFA, account selection, a missing chat input, or a security confirmation.

## Failure Modes

- `Cannot connect to remote server`: Chrome is not listening on 9222 or another process owns the profile.
- Provider shows login page: user needs to log in manually in debug Chrome.
- Provider input is missing after login: page layout changed; inspect visible DOM before sending.
- Unicode prompt is garbled: source data is usually fine; avoid Windows PowerShell stdout recoding and write UTF-8 files directly.
