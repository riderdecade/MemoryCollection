# Open Source Release Checklist

Use this checklist before publishing MemoryCollection or cutting a release.

## Repository Hygiene

- [ ] `git status` shows no private runtime files staged.
- [ ] `data/memory_store.json`, `runtime/`, browser profiles, generated prompts, screenshots, logs, and backups are absent from commits.
- [ ] Test fixtures contain only synthetic memory data.
- [ ] README commands work from a fresh checkout.
- [ ] No machine-specific absolute paths are required except documented Windows Chrome defaults.

## Project Metadata

- [ ] `LICENSE` is present and matches the intended release license.
- [ ] `pyproject.toml` includes project metadata, Python version, dependencies, optional dev dependencies, and console script.
- [ ] `CONTRIBUTING.md`, `SECURITY.md`, and `CODE_OF_CONDUCT.md` are present.
- [ ] GitHub issue templates, PR template, and CI workflow are present.

## Privacy and Safety

- [ ] Docs state that users must complete login, MFA, CAPTCHA, and provider trust checks manually.
- [ ] Docs state that MemoryCollection never asks for credentials or bypasses provider controls.
- [ ] Pipeline logs do not contain raw memory text.
- [ ] Provider automation reports `USER_ACTION_REQUIRED`, `failed`, or `timeout` instead of silently hanging.
- [ ] Gemini settings import is described as CDP-first, with OpenCLI only as fallback.

## Verification

- [ ] `python -m pytest` passes.
- [ ] `python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs` gives understandable diagnostics on a configured machine.
- [ ] A synthetic or redacted migration path has been exercised before release.
- [ ] README examples do not require private accounts to understand basic CLI behavior.
