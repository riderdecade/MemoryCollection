from pathlib import Path

from memorycollection.memory_management import SnapshotMemoryManager
from memorycollection.models import MemorySnapshot
from memorycollection.storage import JsonSnapshotStore


def _snapshot(tmp_path: Path, snapshot_id: str = "snap-1") -> MemorySnapshot:
    raw_file = tmp_path / "chatgpt_memory.md"
    exact_file = tmp_path / "chatgpt_exact_answers.md"
    transfer_file = tmp_path / "chatgpt_transfer_package.md"
    pipeline_log = tmp_path / "migration.jsonl"
    for path in [raw_file, exact_file, transfer_file, pipeline_log]:
        path.write_text("artifact", encoding="utf-8")
    return MemorySnapshot(
        id=snapshot_id,
        source_provider="chatgpt",
        capture_method="web_automation",
        title="ChatGPT automated memory sweep",
        raw_text="full snapshot text",
        summary="full snapshot text",
        tags=["fresh-migration"],
        created_at="2026-05-18T10:00:00+00:00",
        metadata={
            "migration_run_id": "run-1",
            "question_pack_version": "2026-05-18.memory-extraction-v5",
            "transport": "cdp",
            "collection_started_at": "2026-05-18T09:59:00+00:00",
            "collection_completed_at": "2026-05-18T10:00:00+00:00",
            "raw_file": str(raw_file),
            "memory_file": str(exact_file),
            "transfer_package_file": str(transfer_file),
            "pipeline_log": str(pipeline_log),
        },
    )


def test_snapshot_memory_manager_lists_traceable_full_snapshot_records(tmp_path):
    store = JsonSnapshotStore(tmp_path / "memory_store.json")
    snapshot = _snapshot(tmp_path)
    store.save(snapshot)

    manager = SnapshotMemoryManager(store)
    records = manager.list_records()

    assert len(records) == 1
    record = records[0]
    assert record.snapshot_id == snapshot.id
    assert record.source_provider == "chatgpt"
    assert record.migration_run_id == "run-1"
    assert record.question_pack_version == "2026-05-18.memory-extraction-v5"
    assert record.transport == "cdp"
    assert [artifact.name for artifact in record.artifacts] == [
        "raw_capture",
        "exact_answers",
        "transfer_package",
        "pipeline_log",
    ]
    assert all(artifact.exists for artifact in record.artifacts)
    assert [entry.stage for entry in record.trace] == [
        "source_collect",
        "artifact_write",
        "snapshot_save",
        "pipeline_log",
    ]


def test_snapshot_memory_manager_filters_and_returns_latest_by_provider(tmp_path):
    store = JsonSnapshotStore(tmp_path / "memory_store.json")
    older = _snapshot(tmp_path, "older")
    newer = _snapshot(tmp_path, "newer").model_copy(update={"created_at": "2026-05-18T11:00:00+00:00"})
    gemini = _snapshot(tmp_path, "gemini").model_copy(update={"source_provider": "gemini"})
    store.save(older)
    store.save(newer)
    store.save(gemini)

    manager = SnapshotMemoryManager(store)

    assert [record.snapshot_id for record in manager.list_records(source_provider="chatgpt")] == ["newer", "older"]
    assert manager.latest_record("chatgpt").snapshot_id == "newer"
    assert manager.get_record("gemini").source_provider == "gemini"
