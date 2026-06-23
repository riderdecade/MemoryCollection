from __future__ import annotations

from datetime import datetime, timezone
import re
from uuid import uuid4

from memorycollection.automation.jobs import AutomationResponse
from memorycollection.extraction import assess_answer_quality
from memorycollection.memory_normalization import build_pure_memory_bundle, render_pure_memory_package
from memorycollection.models import MemorySnapshot, ProviderId
from memorycollection.transfer import MEMORY_SECTION_LABELS, provider_name


def validate_complete_responses(questions: list, responses: list) -> None:
    expected_ids = [str(question.id) for question in questions]
    responses_by_id: dict[str, list] = {}
    for response in responses:
        question_id = str(getattr(response, "question_id", "")).strip()
        if question_id:
            responses_by_id.setdefault(question_id, []).append(response)

    missing = [question_id for question_id in expected_ids if question_id not in responses_by_id]
    failed: list[str] = []
    empty: list[str] = []
    low_quality: list[str] = []
    duplicate = [question_id for question_id, bucket in responses_by_id.items() if len(bucket) > 1]

    for question_id in expected_ids:
        for response in responses_by_id.get(question_id, []):
            status = str(getattr(response, "status", "")).strip()
            answer_text = str(getattr(response, "answer_text", "")).strip()
            if status != "completed":
                failed.append(question_id)
            elif not answer_text:
                empty.append(question_id)
            elif not assess_answer_quality(answer_text).accepted:
                low_quality.append(question_id)

    problems = []
    if missing:
        problems.append(f"missing={','.join(missing)}")
    if failed:
        problems.append(f"failed={','.join(failed)}")
    if empty:
        problems.append(f"empty={','.join(empty)}")
    if low_quality:
        problems.append(f"low_quality={','.join(low_quality)}")
    if duplicate:
        problems.append(f"duplicate={','.join(duplicate)}")
    if problems:
        raise ValueError(
            "Memory extraction incomplete; all questions must complete before snapshot save. "
            + "; ".join(problems)
        )


def build_snapshot_from_automation(
    provider_id: ProviderId,
    question_pack_id: str,
    responses: list[AutomationResponse],
) -> MemorySnapshot:
    completed_responses = [
        response
        for response in responses
        if response.status == "completed"
        and response.answer_text.strip()
        and assess_answer_quality(response.answer_text).accepted
    ]
    if not completed_responses:
        raise ValueError("Automation produced no completed responses")

    created_at = datetime.now(timezone.utc).isoformat()
    normalized_memory = _normalize_memory(completed_responses)
    pure_memory = build_pure_memory_bundle(completed_responses)
    raw_text = _render_exact_extracted_answers(
        provider_id=provider_id,
        question_pack_id=question_pack_id,
        created_at=created_at,
        responses=completed_responses,
    )
    transfer_package = _render_transfer_package(
        provider_id=provider_id,
        question_pack_id=question_pack_id,
        created_at=created_at,
        responses=completed_responses,
        settings_entries=[],
    )
    derived_memory_package = _render_memory_package(
        provider_id=provider_id,
        question_pack_id=question_pack_id,
        created_at=created_at,
        normalized_memory=normalized_memory,
        responses=completed_responses,
    )
    pure_memory_package = render_pure_memory_package(
        provider_id=provider_id,
        question_pack_id=question_pack_id,
        created_at=created_at,
        bundle=pure_memory,
    )
    provider_label = provider_name(provider_id)
    return MemorySnapshot(
        id=str(uuid4()),
        source_provider=provider_id,
        capture_method="web_automation",
        title=f"{provider_label} automated memory sweep",
        raw_text=raw_text,
        summary=_summarize(raw_text),
        tags=["automation", "memory-sweep", provider_id],
        created_at=created_at,
        metadata={
            "question_pack_id": question_pack_id,
            "turn_count": len(completed_responses),
            "raw_turns": [
                {
                    "question_id": response.question_id,
                    "question_text": response.question_text.strip(),
                    "answer_text": response.answer_text.strip(),
                    "captured_at": getattr(response, "captured_at", None) or created_at,
                }
                for response in completed_responses
            ],
            "transfer_package": transfer_package,
            "derived_memory_package": derived_memory_package,
            "normalized_memory": normalized_memory,
            "pure_memory": pure_memory.as_metadata(),
            "pure_memory_package": pure_memory_package,
        },
    )


def build_derived_memory_package_from_snapshot(snapshot: MemorySnapshot) -> str:
    normalized_memory = snapshot.metadata.get("normalized_memory")
    if not isinstance(normalized_memory, dict):
        normalized_memory = {}
    raw_turns = snapshot.metadata.get("raw_turns")
    responses = [
        AutomationResponse(
            question_id=str(item.get("question_id", "")),
            question_text=str(item.get("question_text", "")),
            answer_text=str(item.get("answer_text", "")),
            status="completed",
            captured_at=str(item.get("captured_at", snapshot.created_at)),
        )
        for item in (raw_turns or [])
        if isinstance(item, dict)
    ]
    return _render_memory_package(
        provider_id=snapshot.source_provider,
        question_pack_id=str(snapshot.metadata.get("question_pack_id", "")),
        created_at=snapshot.created_at,
        normalized_memory=normalized_memory,
        responses=responses,
    )


def build_transfer_package_from_snapshot(snapshot: MemorySnapshot) -> str:
    normalized_memory = snapshot.metadata.get("normalized_memory")
    if not isinstance(normalized_memory, dict):
        normalized_memory = {}
    raw_turns = snapshot.metadata.get("raw_turns")
    turn_count = len(raw_turns) if isinstance(raw_turns, list) else 0
    settings_memory = snapshot.metadata.get("settings_memory")
    settings_entries: list[str] = []
    if isinstance(settings_memory, dict):
        settings_entries = [str(item).strip() for item in settings_memory.get("entries") or [] if str(item).strip()]
    return _render_transfer_package(
        provider_id=snapshot.source_provider,
        question_pack_id=str(snapshot.metadata.get("question_pack_id", "")),
        created_at=snapshot.created_at,
        responses=[
            AutomationResponse(
                question_id=str(item.get("question_id", "")),
                question_text=str(item.get("question_text", "")),
                answer_text=str(item.get("answer_text", "")),
                status="completed",
                captured_at=str(item.get("captured_at", snapshot.created_at)),
            )
            for item in (raw_turns or [])
            if isinstance(item, dict)
        ][:turn_count],
        settings_entries=settings_entries,
    )


def _render_exact_extracted_answers(
    *,
    provider_id: ProviderId,
    question_pack_id: str,
    created_at: str,
    responses: list[AutomationResponse],
) -> str:
    lines = [
        "# Exact Extracted Answers",
        "",
        f"Source provider: {provider_name(provider_id)} ({provider_id})",
        f"Collected at: {created_at}",
        f"Question pack: {question_pack_id}",
        "",
        "This file is the authoritative source record.",
        "Each answer below is the exact model answer captured during extraction.",
    ]
    for index, response in enumerate(responses, start=1):
        lines.extend(
            [
                    "",
                    f"## Question {index}: {response.question_id}",
                    "",
                    f"Answer captured at: {getattr(response, 'captured_at', None) or created_at}",
                    "",
                    "### Exact Question",
                "",
                response.question_text.strip(),
                "",
                "### Exact Model Answer",
                "",
                response.answer_text.strip(),
            ]
        )
    return "\n".join(lines).strip() + "\n"


def _render_memory_package(
    *,
    provider_id: ProviderId,
    question_pack_id: str,
    created_at: str,
    normalized_memory: dict[str, list[str]],
    responses: list[AutomationResponse],
) -> str:
    durable_keys = [
        "source_settings_memory",
        "identity_profile",
        "stable_preferences",
        "working_style",
        "environment_tools",
        "constraints_to_avoid",
        "decision_history",
        "memory_settings_sources",
    ]
    context_keys = ["active_projects", "recent_tasks"]
    uncertainty_keys = [
        "uncertain_or_inferred",
        "memory_conflicts",
        "privacy_boundaries",
        "omission_audit",
        "conflicts_privacy_omissions",
        "memory_self_check",
        "settings_self_check",
        "memory_index",
    ]

    lines = [
        "# Derived Memory Package",
        "",
        f"Source provider: {provider_name(provider_id)} ({provider_id})",
        f"Collected at: {created_at}",
        f"Question pack: {question_pack_id}",
        "",
        "Use this file as a structured memory handoff derived from exact extracted answers.",
        "Treat durable sections as memory candidates.",
        "Treat uncertainty sections as reference only, not facts to store.",
    ]

    def append_group(title: str, keys: list[str]) -> None:
        has_items = False
        for key in keys:
            items = normalized_memory.get(key) or []
            if not items:
                continue
            if not has_items:
                lines.extend(["", f"## {title}"])
                has_items = True
            lines.extend(["", f"### {MEMORY_SECTION_LABELS.get(key, key)}"])
            lines.extend(f"- {item}" for item in items)

    append_group("Durable Memory", durable_keys)
    append_group("Working Context", context_keys)
    append_group("Uncertainty And Self Check", uncertainty_keys)

    lines.extend(
        [
            "",
            "## Extraction Coverage",
            "",
            f"- Completed questions: {len(responses)}",
            f"- Question ids: {', '.join(response.question_id for response in responses)}",
        ]
    )
    return "\n".join(lines).strip() + "\n"


def _render_transfer_package(
    *,
    provider_id: ProviderId,
    question_pack_id: str,
    created_at: str,
    responses: list[AutomationResponse],
    settings_entries: list[str],
) -> str:
    lines = [
        "# Transfer Package",
        "",
        f"Source provider: {provider_name(provider_id)} ({provider_id})",
        f"Collected at: {created_at}",
        f"Question pack: {question_pack_id}",
        "",
        "This file is derived from the authoritative exact extracted answers.",
        "Use it as the default injection payload.",
        "Provider settings memory is incremental and should not override dialogue-derived answers.",
    ]

    if responses:
        lines.extend(["", "## Dialogue-Derived Answers"])
        seen_bodies: set[str] = set()
        seen_segments: set[str] = set()
        for response in responses:
            answer_body = _compact_transfer_body(response.answer_text)
            if not answer_body or answer_body in seen_bodies:
                continue
            seen_bodies.add(answer_body)
            unique_body = _deduplicate_transfer_segments(answer_body, seen_segments)
            if not unique_body:
                continue
            lines.extend(
                [
                    "",
                    f"### {response.question_id}",
                    "",
                    unique_body,
                ]
            )

    if settings_entries:
        lines.extend(["", "## Provider Settings Memory (Incremental)", ""])
        seen_entries: set[str] = set()
        for entry in settings_entries:
            compact = _compact_transfer_body(entry)
            if not compact or compact in seen_entries:
                continue
            seen_entries.add(compact)
            lines.append(f"- {compact}")

    return "\n".join(lines).strip() + "\n"


def _summarize(raw_text: str, limit: int = 260) -> str:
    compact = " ".join(raw_text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."


def _normalize_memory(responses: list[AutomationResponse]) -> dict[str, list[str]]:
    normalized: dict[str, list[str]] = {}
    for response in responses:
        items = _normalize_answer_items(response.answer_text)
        if items:
            normalized[response.question_id] = items
    return normalized


def _normalize_answer_items(answer_text: str) -> list[str]:
    items: list[str] = []
    for line in answer_text.splitlines():
        cleaned = line.strip().lstrip("-*•").strip()
        if cleaned:
            items.append(cleaned)
    if items:
        return items
    compact = " ".join(answer_text.split())
    return [compact] if compact else []


def _compact_transfer_body(text: str) -> str:
    compact = str(text).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not compact:
        return ""
    lines: list[str] = []
    previous_blank = False
    for raw_line in compact.splitlines():
        line = raw_line.strip()
        if not line:
            if not previous_blank:
                lines.append("")
            previous_blank = True
            continue
        previous_blank = False
        if line in {"You said:", "正在思考", "Thinking"}:
            continue
        lines.append(line)
    compact = "\n".join(lines).strip()
    compact = compact.replace("\n\n\n", "\n\n")
    return compact


def _deduplicate_transfer_segments(text: str, seen_segments: set[str]) -> str:
    unique_segments: list[str] = []
    for segment in _split_transfer_segments(text):
        normalized = " ".join(segment.split()).strip()
        if len(normalized) < 8:
            continue
        if normalized in seen_segments:
            continue
        seen_segments.add(normalized)
        unique_segments.append(segment.strip())
    return "\n".join(unique_segments).strip()


def _split_transfer_segments(text: str) -> list[str]:
    split_pattern = r"(?<=[。！？；;.!?])\s+|(?=(?:\d+\.)\s)"
    segments = re.split(split_pattern, text.replace("\n", " \n "))
    cleaned: list[str] = []
    for segment in segments:
        candidate = segment.replace(" \n ", "\n").strip()
        if candidate:
            cleaned.append(candidate)
    return cleaned
