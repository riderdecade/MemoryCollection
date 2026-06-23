from __future__ import annotations

from memorycollection.agent_surface.products import list_agent_product_profiles


def build_capability_payload() -> dict[str, object]:
    return {
        "name": "MemoryCollection",
        "mounting": "agent-mounted CLI/API toolkit",
        "primary_entrypoint": "python -m memorycollection.cli",
        "agent_products": [product.as_dict() for product in list_agent_product_profiles()],
        "capabilities": [
            {
                "id": "web_llm_migration",
                "title": "Web LLM memory migration",
                "purpose": "Collect a fresh source-provider memory snapshot and inject target-provider continuity prompts through a visible CDP Chrome session.",
                "commands": ["migrate-fresh", "cdp-status", "cdp-open", "cdp-collect", "build-prompt", "cdp-inject", "verify-pipeline", "snapshots", "memory-records"],
                "examples": [
                    "python -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider gemini --target-provider chatgpt --target-provider deepseek --raw-dir runtime/agent_runs --transport cdp",
                    "python -m memorycollection.cli verify-pipeline --store data/memory_store.json --snapshot-id <snapshot_id>",
                ],
                "data_boundary": "Uses data/memory_store.json and runtime/agent_runs/. Does not read external app records unless a future orchestration layer explicitly opts in.",
            },
            {
                "id": "external_app_memory",
                "title": "External app and MCP memory",
                "purpose": "Collect optional account, project, email, calendar, repository, and work-context records through connector boundaries.",
                "commands": ["integrations", "probe-integration", "collect-integration"],
                "examples": [
                    "python -m memorycollection.cli integrations",
                    "python -m memorycollection.cli collect-integration --connector github --query memory --save",
                ],
                "data_boundary": "Uses data/integration_memory_store.json. This is intentionally separate from web LLM snapshots.",
            },
            {
                "id": "local_memory_library",
                "title": "Local Memory Library",
                "purpose": "Review, filter, sort, edit, and save local web snapshot records and external app records through a unified local view.",
                "commands": ["memory-records", "snapshots"],
                "examples": [
                    "python -m uvicorn memorycollection.app:app --host 127.0.0.1 --port 8766",
                    "python -m memorycollection.cli memory-records --store data/memory_store.json",
                ],
                "data_boundary": "Reads both local stores through memorycollection.local_memory; the static UI only calls /api/memory-library/*.",
            },
            {
                "id": "environment",
                "title": "Environment and browser readiness",
                "purpose": "Prepare local dependencies, locate Chromium-family browsers, check CDP reachability, and load machine-local env values.",
                "commands": ["doctor", "find-browser", "cdp-status", "check-logins"],
                "examples": [
                    "python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs",
                    "python -m memorycollection.cli check-logins --provider chatgpt --provider gemini --provider deepseek",
                ],
                "data_boundary": "Reads local.env without printing secrets and checks runtime paths without dumping private memory.",
            },
            {
                "id": "agent_surface",
                "title": "Agent task and onboarding surface",
                "purpose": "Tell a newly mounted agent what MemoryCollection can do and how to run safe CLI/API workflows.",
                "commands": ["capabilities", "agent-task", "onboarding"],
                "examples": [
                    "python -m memorycollection.cli capabilities",
                    "python -m memorycollection.cli onboarding --source-provider chatgpt --target-provider gemini --target-provider deepseek",
                ],
                "data_boundary": "Produces instructions and readiness checks; it does not collect or inject memory by itself.",
            },
        ],
    }


def render_capabilities_text(payload: dict[str, object] | None = None) -> str:
    data = payload or build_capability_payload()
    products = data.get("agent_products", [])
    lines = [
        f"{data['name']} capabilities",
        "MemoryCollection is an agent-mounted CLI/API toolkit. Start with: python -m memorycollection.cli capabilities --json",
        "Agent products: " + ", ".join(f"{product['id']}[{product['family']}/{product['mounting_mode']}]" for product in products),
        "",
        "Agent bootstrap:",
    ]
    if products:
        for step in products[0].get("bootstrap_steps", []):
            lines.append(f"- {step}")
    lines.extend(
        [
            "",
            "Workflow hints:",
        ]
    )
    if products:
        for hint in products[0].get("workflow_hints", []):
            lines.append(f"- {hint}")
    lines.append("")
    for capability in data["capabilities"]:  # type: ignore[index]
        lines.extend(
            [
                f"[{capability['id']}] {capability['title']}",
                f"Purpose: {capability['purpose']}",
                f"Commands: {', '.join(capability['commands'])}",
                f"Example: {capability['examples'][0]}",
                f"Boundary: {capability['data_boundary']}",
                "",
            ]
        )
    return "\n".join(lines).rstrip()
