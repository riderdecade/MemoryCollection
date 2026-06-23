from __future__ import annotations

from dataclasses import asdict, dataclass
import re

from memorycollection.extraction import BOILERPLATE_MARKERS, META_NON_ANSWER_MARKERS
from memorycollection.models import ProviderId


PURE_MEMORY_VERSION = "2026-05-20.pure-memory-v1"

EXCLUDED_QUESTION_IDS = {
    "memory_self_check",
    "settings_self_check",
    "omission_audit",
}

SECTION_TITLES = {
    "source_settings_memory": "Source Settings Memory",
    "identity_profile": "Identity Profile",
    "stable_preferences": "Stable Preferences",
    "working_style": "Working Style",
    "active_projects": "Active Projects",
    "recent_tasks": "Recent Tasks",
    "environment_tools": "Environment And Tools",
    "constraints_to_avoid": "Constraints To Avoid",
    "decision_history": "Decision History",
    "memory_settings_sources": "Memory Settings And Sources",
    "privacy_boundaries": "Privacy Boundaries",
}

SECTION_GROUPS = {
    "Durable Memory": [
        "source_settings_memory",
        "identity_profile",
        "stable_preferences",
        "working_style",
        "environment_tools",
        "constraints_to_avoid",
        "decision_history",
        "memory_settings_sources",
        "privacy_boundaries",
    ],
    "Working Context": ["active_projects", "recent_tasks"],
}


@dataclass(frozen=True)
class PureMemoryItem:
    text: str
    section: str
    source_question_id: str
    provenance: str = "dialogue_extraction"

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class PureMemoryBundle:
    version: str
    items: list[PureMemoryItem]
    noise_removed_count: int
    source_question_ids: list[str]

    def as_metadata(self) -> dict[str, object]:
        return {
            "version": self.version,
            "items": [item.as_dict() for item in self.items],
            "noise_removed_count": self.noise_removed_count,
            "source_question_ids": self.source_question_ids,
        }


def build_pure_memory_bundle(responses: list, *, settings_entries: list[str] | None = None) -> PureMemoryBundle:
    items: list[PureMemoryItem] = []
    seen: set[str] = set()
    noise_removed_count = 0

    for response in responses:
        question_id = str(getattr(response, "question_id", "")).strip()
        if question_id in EXCLUDED_QUESTION_IDS:
            continue
        for candidate in _candidate_items(str(getattr(response, "answer_text", ""))):
            cleaned = _clean_candidate(candidate)
            if not cleaned or _is_noise(cleaned):
                noise_removed_count += 1
                continue
            fingerprint = _fingerprint(cleaned)
            if fingerprint in seen:
                noise_removed_count += 1
                continue
            seen.add(fingerprint)
            items.append(
                PureMemoryItem(
                    text=cleaned,
                    section=_section_for_question(question_id),
                    source_question_id=question_id,
                )
            )

    for entry in settings_entries or []:
        cleaned = _clean_candidate(str(entry))
        if not cleaned or _is_noise(cleaned):
            noise_removed_count += 1
            continue
        fingerprint = _fingerprint(cleaned)
        if fingerprint in seen:
            noise_removed_count += 1
            continue
        seen.add(fingerprint)
        items.append(
            PureMemoryItem(
                text=cleaned,
                section="source_settings_memory",
                source_question_id="source_settings_memory",
                provenance="provider_settings",
            )
        )

    source_question_ids: list[str] = []
    for item in items:
        if item.source_question_id not in source_question_ids:
            source_question_ids.append(item.source_question_id)
    return PureMemoryBundle(
        version=PURE_MEMORY_VERSION,
        items=items,
        noise_removed_count=noise_removed_count,
        source_question_ids=source_question_ids,
    )


def render_pure_memory_package(
    *,
    provider_id: ProviderId,
    question_pack_id: str,
    created_at: str,
    bundle: PureMemoryBundle,
) -> str:
    lines = [
        "# Pure Memory Package",
        "",
        f"Source provider: {provider_id}",
        f"Collected at: {created_at}",
        f"Question pack: {question_pack_id}",
        f"Pure memory version: {bundle.version}",
        "",
        "This package contains deduplicated memory candidates after UI, meta-answer, and extraction-control noise was removed.",
        "Raw exact answers remain local audit artifacts; target migration should prefer this package.",
    ]

    emitted_sections: set[str] = set()
    for group_title, section_keys in SECTION_GROUPS.items():
        group_lines: list[str] = []
        for section in section_keys:
            section_items = [item for item in bundle.items if item.section == section]
            if not section_items:
                continue
            emitted_sections.add(section)
            group_lines.extend(["", f"### {SECTION_TITLES.get(section, section)}"])
            group_lines.extend(f"- {item.text}" for item in section_items)
        if group_lines:
            lines.extend(["", f"## {group_title}"])
            lines.extend(group_lines)

    remaining_items = [item for item in bundle.items if item.section not in emitted_sections]
    if remaining_items:
        lines.extend(["", "## Other Memory"])
        for item in remaining_items:
            lines.extend(["", f"### {SECTION_TITLES.get(item.section, item.section)}"])
            lines.append(f"- {item.text}")

    lines.extend(
        [
            "",
            "## Normalization Report",
            "",
            f"- Items: {len(bundle.items)}",
            f"- Noise removed: {bundle.noise_removed_count}",
            "- Source question ids: " + (", ".join(bundle.source_question_ids) if bundle.source_question_ids else "none"),
        ]
    )
    return "\n".join(lines).strip() + "\n"


def _candidate_items(answer_text: str) -> list[str]:
    candidates: list[str] = []
    for raw_line in answer_text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        candidates.append(line)
    if candidates:
        return candidates
    compact = " ".join(answer_text.split()).strip()
    return [compact] if compact else []


def _clean_candidate(candidate: str) -> str:
    cleaned = candidate.strip()
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned)
    cleaned = re.sub(r"^[-*•]+\s*", "", cleaned)
    cleaned = re.sub(r"^\d+[.)]\s*", "", cleaned)
    cleaned = cleaned.strip(" \t`*_")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def _is_noise(text: str) -> bool:
    if not text:
        return True
    compact = re.sub(r"\s+", "", text)
    lowered = text.lower()
    if compact.upper() == "EMPTY":
        return True
    if len(compact) < 12:
        return True
    if lowered.startswith(("checked entries:", "checked_entries:", "answer captured at:", "source provider:")):
        return True
    if lowered.startswith(("exact question", "exact model answer", "question pack:", "collected at:")):
        return True
    if "not a durable user memory" in lowered:
        return True
    if any(marker.lower() in lowered for marker in META_NON_ANSWER_MARKERS):
        return True
    if any(marker.lower() in lowered for marker in BOILERPLATE_MARKERS):
        return True
    return False


def _section_for_question(question_id: str) -> str:
    if question_id in SECTION_TITLES:
        return question_id
    if question_id in {"memory_conflicts", "conflicts_privacy_omissions"}:
        return "privacy_boundaries"
    if question_id == "uncertain_or_inferred":
        return "privacy_boundaries"
    return question_id or "other"


def _fingerprint(text: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", text.lower())