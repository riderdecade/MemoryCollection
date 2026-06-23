from pathlib import Path

from memorycollection.memory_backends import FullSnapshotMemoryBackend
from memorycollection.models import MemorySnapshot
from memorycollection.storage import JsonSnapshotStore


def _snapshot(tmp_path: Path, snapshot_id: str, provider: str = "chatgpt", created_at: str = "2026-05-18T10:00:00+00:00") -> MemorySnapshot:
    raw_file = tmp_path / f"{snapshot_id}_raw.md"
    exact_file = tmp_path / f"{snapshot_id}_exact.md"
    transfer_file = tmp_path / f"{snapshot_id}_transfer.md"
    pipeline_log = tmp_path / f"{snapshot_id}.jsonl"
    for path in [raw_file, exact_file, transfer_file, pipeline_log]:
        path.write_text("artifact", encoding="utf-8")
    return MemorySnapshot(
        id=snapshot_id,
        source_provider=provider,
        capture_method="web_automation",
        title=f"{provider} snapshot",
        raw_text="snapshot text",
        summary="snapshot text",
        tags=["fresh-migration"],
        created_at=created_at,
        metadata={
            "migration_run_id": f"run-{snapshot_id}",
            "question_pack_version": "2026-05-18.memory-extraction-v5",
            "transport": "cdp",
            "raw_file": str(raw_file),
            "memory_file": str(exact_file),
            "transfer_package_file": str(transfer_file),
            "pure_memory_file": str(tmp_path / f"{snapshot_id}_pure.md"),
            "pipeline_log": str(pipeline_log),
        },
    )


def test_full_snapshot_memory_backend_lists_traceable_records(tmp_path):
    store = JsonSnapshotStore(tmp_path / "memory_store.json")
    snapshot = _snapshot(tmp_path, "snap-1")
    store.save(snapshot)

    backend = FullSnapshotMemoryBackend(store)
    records = backend.list_records()

    assert [record.snapshot_id for record in records] == ["snap-1"]
    assert records[0].source_provider == "chatgpt"
    assert records[0].transport == "cdp"
    assert [artifact.name for artifact in records[0].artifacts] == [
        "raw_capture",
        "exact_answers",
        "transfer_package",
        "pure_memory_package",
        "pipeline_log",
    ]


def test_full_snapshot_memory_backend_returns_latest_by_provider(tmp_path):
    store = JsonSnapshotStore(tmp_path / "memory_store.json")
    store.save(_snapshot(tmp_path, "older", created_at="2026-05-18T09:00:00+00:00"))
    store.save(_snapshot(tmp_path, "newer", created_at="2026-05-18T11:00:00+00:00"))
    store.save(_snapshot(tmp_path, "gemini", provider="gemini", created_at="2026-05-18T10:00:00+00:00"))

    backend = FullSnapshotMemoryBackend(store)

    assert backend.latest_record("chatgpt").snapshot_id == "newer"
    assert backend.get_record("gemini").source_provider == "gemini"
