from datetime import datetime, timezone

import pytest

from memorycollection.models import MemorySnapshot
from memorycollection.storage import JsonSnapshotStore, SnapshotNotFoundError


def _snapshot(snapshot_id: str, raw_text: str, created_at: str) -> MemorySnapshot:
    return MemorySnapshot(
        id=snapshot_id,
        source_provider="chatgpt",
        capture_method="manual_paste",
        title="ChatGPT memory snapshot",
        raw_text=raw_text,
        summary=raw_text[:80],
        tags=["work", "preferences"],
        created_at=created_at,
        metadata={"source_question": "请回答我当前的记忆是什么"},
    )


def test_save_and_get_snapshot_round_trips_fields(tmp_path):
    store = JsonSnapshotStore(tmp_path / "memory_store.json")
    created_at = datetime.now(timezone.utc).isoformat()
    snapshot = _snapshot("snap-1", "User likes concise technical plans.", created_at)

    saved = store.save(snapshot)
    loaded = store.get("snap-1")

    assert saved.id == "snap-1"
    assert loaded.source_provider == "chatgpt"
    assert loaded.capture_method == "manual_paste"
    assert loaded.raw_text == "User likes concise technical plans."
    assert loaded.summary == "User likes concise technical plans."
    assert loaded.tags == ["work", "preferences"]
    assert loaded.created_at == created_at


def test_list_snapshots_returns_newest_first(tmp_path):
    store = JsonSnapshotStore(tmp_path / "memory_store.json")
    older = _snapshot("older", "Older memory", "2026-05-12T08:00:00+00:00")
    newer = _snapshot("newer", "Newer memory", "2026-05-13T08:00:00+00:00")

    store.save(older)
    store.save(newer)

    snapshots = store.list()

    assert [snapshot.id for snapshot in snapshots] == ["newer", "older"]


def test_get_missing_snapshot_raises_not_found(tmp_path):
    store = JsonSnapshotStore(tmp_path / "memory_store.json")

    with pytest.raises(SnapshotNotFoundError):
        store.get("missing")
