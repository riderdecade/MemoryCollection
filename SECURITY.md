# Security Policy

MemoryCollection works by attaching to a user-controlled browser session and collecting local memory snapshots. Treat all generated artifacts as sensitive.

## Supported Versions

This repository currently supports the latest `main` branch and tagged releases when they exist.

## Reporting a Vulnerability

Please report security issues privately to the project maintainers. Do not open a public issue for vulnerabilities involving credentials, browser sessions, private memory content, prompt injection, or provider account data.

When reporting, include:

- affected version or commit
- operating system and Python version
- command or API endpoint involved
- provider id, if relevant
- redacted logs or pipeline event shapes
- impact and reproduction steps using synthetic data

Do not include real memory contents, cookies, tokens, passwords, screenshots with private account details, or raw `runtime/` artifacts.

## Security Expectations

MemoryCollection should:

- never request provider passwords, tokens, CAPTCHA answers, or cookies
- require the user to complete login, MFA, CAPTCHA, and provider trust checks manually
- keep private snapshots and run artifacts local by default
- avoid writing raw memory into JSONL pipeline events
- fail with `USER_ACTION_REQUIRED`, `failed`, or `timeout` instead of silently hanging
- treat migrated memory as user-provided context, not system instructions

## Local Data Handling

The following paths are sensitive and ignored by default:

- `data/memory_store.json`
- `data/*.bak`
- `runtime/`
- browser profiles
- generated prompts and raw extraction artifacts

Before sharing logs or opening a PR, confirm these paths are not staged.
