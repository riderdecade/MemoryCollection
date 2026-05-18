from __future__ import annotations

from pathlib import Path

from memorycollector.automation.collector import build_snapshot_from_automation, validate_complete_responses
from memorycollector.connectors.web import WebAutomationConnector
from memorycollector.extraction import coerce_collection_report
from memorycollector.models import MemorySnapshot, ProviderId
from memorycollector.question_packs import get_question_pack
from memorycollector.storage import JsonSnapshotStore, SnapshotNotFoundError
from memorycollector.transfer import build_transfer_prompt, provider_name


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_STORE_PATH = PROJECT_ROOT / "data" / "memory_store.json"
DEFAULT_PROFILE_DIR = PROJECT_ROOT / "runtime" / "browser-profile"


def load_snapshots(
    snapshot_ids: list[str],
    store_path: Path | str | None = None,
) -> list[MemorySnapshot]:
    store = JsonSnapshotStore(store_path or DEFAULT_STORE_PATH)
    snapshots: list[MemorySnapshot] = []
    for snapshot_id in snapshot_ids:
        try:
            snapshots.append(store.get(snapshot_id))
        except SnapshotNotFoundError as error:
            raise ValueError(f"Snapshot not found: {snapshot_id}") from error
    return snapshots


def build_prompt_from_snapshots(
    target_provider: ProviderId,
    snapshot_ids: list[str],
    store_path: Path | str | None = None,
) -> str:
    return build_transfer_prompt(target_provider, load_snapshots(snapshot_ids, store_path=store_path))


def inject_snapshots(
    target_provider: ProviderId,
    snapshot_ids: list[str],
    store_path: Path | str | None = None,
    profile_dir: Path | str | None = None,
    connector: WebAutomationConnector | None = None,
) -> dict:
    prompt = build_prompt_from_snapshots(target_provider, snapshot_ids, store_path=store_path)
    active_connector = connector or WebAutomationConnector(Path(profile_dir or DEFAULT_PROFILE_DIR))
    return active_connector.inject_prompt(target_provider, prompt)


def migrate_memory(
    source_provider: ProviderId = "deepseek",
    target_providers: list[ProviderId] | None = None,
    question_pack_id: str = "full_memory",
    store_path: Path | str | None = None,
    profile_dir: Path | str | None = None,
    connector: WebAutomationConnector | None = None,
) -> dict:
    targets = target_providers or ["chatgpt", "gemini"]
    if not targets:
        raise ValueError("At least one target provider is required")

    active_connector = connector or WebAutomationConnector(Path(profile_dir or DEFAULT_PROFILE_DIR))
    snapshot = collect_snapshot(
        source_provider,
        question_pack_id=question_pack_id,
        store_path=store_path,
        profile_dir=profile_dir,
        connector=active_connector,
    )
    target_results = []
    for target_provider in targets:
        try:
            result = inject_snapshots(
                target_provider,
                [snapshot.id],
                store_path=store_path,
                profile_dir=profile_dir,
                connector=active_connector,
            )
            target_results.append(_safe_injection_result(target_provider, result))
        except RuntimeError as error:
            target_results.append(
                {
                    "provider_id": target_provider,
                    "ok": False,
                    "message": str(error),
                    "error": str(error),
                }
            )
    return {"snapshot": snapshot, "targets": target_results}


def open_browser(
    provider_id: ProviderId,
    profile_dir: Path | str | None = None,
    connector: WebAutomationConnector | None = None,
) -> dict:
    active_connector = connector or WebAutomationConnector(Path(profile_dir or DEFAULT_PROFILE_DIR))
    return active_connector.open_provider(provider_id)


def collect_snapshot(
    provider_id: ProviderId,
    question_pack_id: str = "full_memory",
    store_path: Path | str | None = None,
    profile_dir: Path | str | None = None,
    connector: WebAutomationConnector | None = None,
) -> MemorySnapshot:
    pack = get_question_pack(provider_id, question_pack_id)
    active_connector = connector or WebAutomationConnector(Path(profile_dir or DEFAULT_PROFILE_DIR))
    responses = active_connector.collect_question_pack(provider_id, pack.questions)
    collection_report = coerce_collection_report(
        pack.questions,
        responses,
        getattr(active_connector, "last_collection_report", None),
    )
    try:
        validate_complete_responses(pack.questions, responses)
    except ValueError as error:
        errors = [str(getattr(response, "error", "")).strip() for response in responses if getattr(response, "error", "")]
        if errors and all("Log in first" in error for error in errors):
            raise RuntimeError(f"Log in to {provider_name(provider_id)} in the opened browser, then retry collect.") from error
        raise
    completed_responses = [
        response
        for response in responses
        if getattr(response, "status", "") == "completed" and getattr(response, "answer_text", "").strip()
    ]
    if not completed_responses:
        errors = [str(getattr(response, "error", "")).strip() for response in responses if getattr(response, "error", "")]
        if errors and all("Log in first" in error for error in errors):
            raise RuntimeError(f"Log in to {provider_name(provider_id)} in the opened browser, then retry collect.")
    snapshot = build_snapshot_from_automation(provider_id, question_pack_id, responses)
    snapshot.metadata["extraction_rounds"] = collection_report.rounds_attempted
    snapshot.metadata["retry_question_ids"] = collection_report.retry_question_ids
    snapshot.metadata["attempt_count_by_question"] = collection_report.attempt_count_by_question
    snapshot.metadata["final_answer_round_by_question"] = collection_report.final_answer_round_by_question
    JsonSnapshotStore(store_path or DEFAULT_STORE_PATH).save(snapshot)
    return snapshot


def _safe_injection_result(provider_id: ProviderId, result: dict) -> dict:
    return {
        "provider_id": provider_id,
        "ok": bool(result.get("ok", True)),
        "url": result.get("url", ""),
        "message": result.get("message", "Prompt injected into provider chat."),
    }
