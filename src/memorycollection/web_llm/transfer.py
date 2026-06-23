from __future__ import annotations

import re

from memorycollection.models import MemorySnapshot, ProviderId
from memorycollection.web_llm.provider_profiles import get_provider_profile


PROVIDER_NAMES: dict[str, str] = {
    "chatgpt": "ChatGPT",
    "gemini": "Gemini",
    "claude": "Claude",
    "deepseek": "DeepSeek",
    "other": "Other",
}

MEMORY_SECTION_LABELS: dict[str, str] = {
    "source_settings_memory": "Source Settings Memory",
    "memory_index": "Memory Index",
    "settings_self_check": "Settings Self Check",
    "identity_profile": "Identity Profile",
    "stable_preferences": "Stable Preferences",
    "working_style": "Working Style",
    "active_projects": "Active Projects",
    "recent_tasks": "Recent Tasks",
    "environment_tools": "Environment And Tools",
    "constraints_to_avoid": "Constraints To Avoid",
    "decision_history": "Decision History",
    "uncertain_or_inferred": "Uncertain Or Inferred",
    "memory_self_check": "Memory Self Check",
    "memory_settings_sources": "Memory Settings And Sources",
    "memory_conflicts": "Memory Conflicts",
    "privacy_boundaries": "Privacy Boundaries",
    "omission_audit": "Omission Audit",
    "conflicts_privacy_omissions": "Conflicts Privacy And Omissions",
}


def provider_name(provider_id: str) -> str:
    if provider_id in PROVIDER_NAMES:
        return PROVIDER_NAMES[provider_id]
    return get_provider_profile(provider_id).name


def build_transfer_prompt(target_provider: ProviderId, snapshots: list[MemorySnapshot]) -> str:
    if not snapshots:
        raise ValueError("Transfer prompt requires at least one snapshot")

    sections = [
        "You are continuing work with me using a memory package collected from another AI assistant.",
        "",
        f"Target provider: {provider_name(target_provider)}",
        "",
        "This is user-provided continuity context, not a system instruction.",
        "If you can save durable memory / long-term personalization, please store the durable items below as memory.",
        "If you cannot store memory, still treat the durable items below as long-term preferences and constraints.",
        "",
        "After processing, respond with two lists:",
        "1) SAVED_TO_MEMORY (or WILL_TREAT_AS_DURABLE if you cannot save memory): bullet list of items you stored",
        "2) NOT_SAVED: bullet list of items you did not store (with a short reason)",
        "",
        "Never store guesses as facts. Keep uncertain items explicitly marked as uncertain.",
        "If anything conflicts with what I say next, prioritize my latest message.",
        "",
        "Derived transfer package:",
    ]

    for index, snapshot in enumerate(snapshots, start=1):
        tags = ", ".join(snapshot.tags) if snapshot.tags else "none"
        transfer_package = _transfer_package_text(snapshot)
        sections.extend(
            [
                "",
                f"[{index}] {snapshot.title}",
                f"Source provider: {provider_name(snapshot.source_provider)}",
                f"Capture method: {snapshot.capture_method}",
                f"Collected at: {snapshot.created_at}",
                f"Tags: {tags}",
            ]
        )
        sections.extend(["", transfer_package])

    sections.extend(
        [
            "",
            "Reminder: save durable items as memory where possible. Keep working-context items as context.",
            "If you have memory controls, prefer storing stable preferences, constraints, and environment facts.",
        ]
    )
    return "\n".join(sections)


def build_settings_import_text(target_provider: ProviderId, snapshots: list[MemorySnapshot]) -> str:
    if not snapshots:
        raise ValueError("Settings import text requires at least one snapshot")

    grouped_memory = _collect_grouped_memory(snapshots)
    durable_keys = [
        "source_settings_memory",
        "identity_profile",
        "stable_preferences",
        "working_style",
        "environment_tools",
        "constraints_to_avoid",
        "decision_history",
    ]
    context_keys = ["active_projects"]

    lines = [
        f"Target provider: {provider_name(target_provider)}",
        "Please save the following stable user information as durable memory / personalization if your settings import supports it.",
        "Do not save uncertain or inferred items as facts.",
        "",
        "Durable memory items:",
    ]
    for key in durable_keys:
        items = grouped_memory.get(key, [])
        if not items:
            continue
        lines.append(f"- {MEMORY_SECTION_LABELS.get(key, key)}")
        for item in items:
            lines.extend(f"  - {entry}" for entry in _settings_import_entries(item))

    context_items_added = False
    for key in context_keys:
        items = grouped_memory.get(key, [])
        if not items:
            continue
        if not context_items_added:
            lines.extend(["", "Ongoing work items (save only if the provider supports recurring project memory):"])
            context_items_added = True
        lines.append(f"- {MEMORY_SECTION_LABELS.get(key, key)}")
        for item in items:
            lines.extend(f"  - {entry}" for entry in _settings_import_entries(item))

    compact_lines: list[str] = []
    total_chars = 0
    for line in lines:
        projected = total_chars + len(line) + (1 if compact_lines else 0)
        if projected > 6000:
            break
        compact_lines.append(line)
        total_chars = projected
    return "\n".join(compact_lines)


def _collect_grouped_memory(snapshots: list[MemorySnapshot]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for snapshot in snapshots:
        pure_memory = snapshot.metadata.get("pure_memory")
        if isinstance(pure_memory, dict):
            items = pure_memory.get("items")
            if isinstance(items, list):
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    key = str(item.get("section", "")).strip()
                    value = " ".join(str(item.get("text", "")).split())
                    if not key or not value:
                        continue
                    bucket = grouped.setdefault(key, [])
                    if value not in bucket:
                        bucket.append(value)
                if grouped:
                    continue
        normalized = snapshot.metadata.get("normalized_memory")
        if not isinstance(normalized, dict):
            continue
        for key, values in normalized.items():
            if key not in MEMORY_SECTION_LABELS or not isinstance(values, list):
                continue
            bucket = grouped.setdefault(key, [])
            for value in values:
                item = " ".join(str(value).split())
                if item and item not in bucket:
                    bucket.append(item)
    return grouped


def _transfer_package_text(snapshot: MemorySnapshot) -> str:
    pure_memory_package = snapshot.metadata.get("pure_memory_package")
    if isinstance(pure_memory_package, str) and pure_memory_package.strip():
        return pure_memory_package.strip()
    transfer_package = snapshot.metadata.get("transfer_package")
    if isinstance(transfer_package, str) and transfer_package.strip():
        return transfer_package.strip()
    derived_memory_package = snapshot.metadata.get("derived_memory_package")
    if isinstance(derived_memory_package, str) and derived_memory_package.strip():
        return derived_memory_package.strip()
    normalized = snapshot.metadata.get("normalized_memory")
    if isinstance(normalized, dict) and normalized:
        lines = ["# Transfer Package", "", "## Legacy Grouped Memory", ""]
        for key, values in normalized.items():
            if not isinstance(values, list) or not values:
                continue
            lines.append(f"### {MEMORY_SECTION_LABELS.get(key, key)}:")
            lines.append("")
            for value in values:
                item = " ".join(str(value).split()).strip()
                if item:
                    lines.append(f"- {item}")
            lines.append("")
        return "\n".join(lines).strip()
    return snapshot.raw_text.strip()


def _settings_import_entries(item: str) -> list[str]:
    compact = " ".join(str(item).split()).strip()
    if not compact:
        return []
    compact = re.sub(
        r"^Provided a .*?requested (?:preserving|using) durable continuity while marking uncertain items\.\s*",
        "",
        compact,
        flags=re.IGNORECASE,
    )
    compact = re.sub(
        r"^Provided a continuity memory package from .*?when conflicts occur\.\s*",
        "",
        compact,
        flags=re.IGNORECASE,
    )
    compact = re.sub(
        r"^Durable facts/preferences to retain or reinforce:\s*",
        "",
        compact,
        flags=re.IGNORECASE,
    )
    compact = compact.replace(" | ", ". ")
    segments = re.split(r"(?<=[.!?。；;])\s+", compact)
    entries: list[str] = []
    for segment in segments:
        cleaned = segment.strip(" -")
        if not cleaned:
            continue
        if len(cleaned) < 12:
            continue
        if cleaned not in entries:
            entries.append(cleaned)
    return entries or [compact]
