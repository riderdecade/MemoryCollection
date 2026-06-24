# Contributing to MemoryCollection

Thanks for helping improve MemoryCollection. This project touches private memory data, so the most important contribution rule is simple: never commit real user memory, provider transcripts, credentials, cookies, browser profiles, or runtime traces.

## Development Setup

```powershell
git clone https://github.com/riderdecade/MemoryCollection.git MemoryCollection
cd MemoryCollection
.\install.ps1
```

Or set up manually:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

## Test Commands

Run the full test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Run targeted migration tests while developing CDP or OpenCLI behavior:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_cdp_connector.py tests/test_cli.py -q
```

## Privacy Rules

- Keep `data/memory_store.json`, `runtime/`, browser profiles, logs, screenshots, and generated prompts out of commits.
- Use synthetic fixtures in tests. Do not paste real memory text into tests, issues, PRs, or docs.
- When reporting a bug, share command names, provider ids, snapshot ids, counts, status messages, and redacted pipeline event shapes only.
- Do not ask contributors or users for passwords, tokens, cookies, CAPTCHA answers, or provider session dumps.

## Coding Guidelines

- Prefer CDP debug Chrome for provider automation. OpenCLI is optional and should remain a fallback or explicit transport.
- Keep provider-specific selectors isolated in connector modules.
- Make settings import/export failures nonfatal when the base chat-based migration completed.
- Emit actionable `USER_ACTION_REQUIRED` messages when login, MFA, CAPTCHA, account selection, or trust checks block automation.
- Preserve JSONL pipeline logging without raw memory text.
- Add or update tests for selector changes, retry behavior, and CLI orchestration.

## Pull Requests

A good PR includes:

- a clear summary of the behavior change
- test commands and results
- notes about privacy impact, if any
- screenshots only when they do not reveal private memory or account details

Before opening a PR, run tests and inspect `git status` to confirm no private runtime files are staged.
