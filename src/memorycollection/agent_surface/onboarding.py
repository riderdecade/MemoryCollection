from __future__ import annotations

from memorycollection.provider_profiles import get_provider_profile


def build_onboarding_checklist(
    source_provider: str,
    target_providers: list[str],
    *,
    endpoint: str = "http://127.0.0.1:9222",
    store_path: str = "data/memory_store.json",
    raw_dir: str = "runtime/agent_runs",
    transport: str = "cdp",
) -> dict[str, object]:
    source = get_provider_profile(source_provider)
    targets = [get_provider_profile(provider_id) for provider_id in target_providers]
    target_flags = "".join(f" --target-provider {target.id}" for target in targets)
    migration_command = (
        f"python -m memorycollection.cli migrate-fresh --store {store_path} "
        f"--source-provider {source.id}{target_flags} --raw-dir {raw_dir} --transport {transport}"
    )
    steps: list[dict[str, object]] = [
        {
            "id": "install",
            "title": "Install MemoryCollection dependencies",
            "detail": "Install the package and Playwright in the active Python environment. Windows users can run the helper script.",
            "command": ".\\scripts\\setup_env.ps1  # Windows; macOS/Linux: python3 -m venv .venv && source .venv/bin/activate && pip install -e \".[dev]\" && playwright install chromium",
            "user_action": True,
        },
        {
            "id": "debug_chrome",
            "title": "Start trusted debug Chrome",
            "detail": "Use a visible Chromium-family browser for login and provider trust checks.",
            "command": "./skills/memorycollection-skill/scripts/start_debug_chrome.sh  # macOS/Linux; Windows: .\\skills\\memorycollection-skill\\scripts\\start_debug_chrome.ps1",
            "user_action": True,
        },
        {
            "id": "doctor",
            "title": "Run environment doctor",
            "detail": "Check Python, writable runtime paths, Chrome, and CDP reachability before migration.",
            "command": f"python -m memorycollection.cli doctor --store {store_path} --raw-dir {raw_dir} --endpoint {endpoint}",
            "user_action": False,
        },
        {
            "id": "cdp_status",
            "title": "Confirm CDP status",
            "detail": "The command should print the Chrome version and visible provider pages.",
            "command": f"python -m memorycollection.cli cdp-status --endpoint {endpoint}",
            "user_action": False,
        },
    ]
    steps.extend(_provider_steps("source", source))
    for target in targets:
        steps.extend(_provider_steps("target", target))
    steps.extend(
        [
            {
                "id": "run_migration",
                "title": "Run fresh migration",
                "detail": "This collects a fresh source snapshot, builds target prompts, injects them into new target chats, and records a JSONL pipeline log.",
                "command": migration_command,
                "user_action": False,
            },
            {
                "id": "verify_pipeline",
                "title": "Verify artifacts before trusting results",
                "detail": "Use the snapshot_id printed by the migration command.",
                "command": f"python -m memorycollection.cli verify-pipeline --store {store_path} --snapshot-id <snapshot_id>",
                "user_action": False,
            },
            {
                "id": "inspect_records",
                "title": "Inspect traceable memory records",
                "detail": "Review snapshot ids, timestamps, artifact paths, and pipeline log references without printing private memory contents.",
                "command": f"python -m memorycollection.cli memory-records --store {store_path} --snapshot-id <snapshot_id>",
                "user_action": False,
            },
        ]
    )
    return {
        "source_provider": source.id,
        "target_providers": [target.id for target in targets],
        "endpoint": endpoint,
        "transport": transport,
        "migration_command": migration_command,
        "steps": steps,
    }


def _provider_steps(role: str, profile) -> list[dict[str, object]]:
    prefix = f"{role}_{profile.id}"
    steps = []
    for step in profile.onboarding_steps:
        if role == "source" and step.id == "login":
            step_id = "source_login"
        elif role == "target" and step.id == "login":
            step_id = f"target_login_{profile.id}"
        else:
            step_id = f"{prefix}_{step.id}"
        steps.append(
            {
                "id": step_id,
                "title": f"{role.title()} {profile.name}: {step.title}",
                "detail": step.detail,
                "provider_id": profile.id,
                "provider_name": profile.name,
                "automation_status": profile.automation_status,
                "user_action": step.user_action,
                "start_url": profile.start_url,
            }
        )
    return steps