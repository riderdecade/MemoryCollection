from __future__ import annotations

from datetime import datetime

from memorycollection.models import MemorySnapshot
from memorycollection.storage import JsonSnapshotStore


def validate_fresh_snapshot_for_run(
    snapshot: MemorySnapshot,
    *,
    migration_run_id: str,
    migration_started_at: datetime,
) -> None:
    snapshot_run_id = str(snapshot.metadata.get("migration_run_id", "")).strip()
    if snapshot_run_id != migration_run_id:
        raise ValueError(
            f"Snapshot {snapshot.id} does not belong to current migration run {migration_run_id}."
        )

    collection_started_raw = str(snapshot.metadata.get("collection_started_at", "")).strip()
    if not collection_started_raw:
        raise ValueError(f"Snapshot {snapshot.id} is missing collection_started_at freshness metadata.")
    collection_started_at = _parse_iso_datetime(collection_started_raw)
    if collection_started_at < migration_started_at:
        raise ValueError(
            f"Snapshot {snapshot.id} is older than the current migration and cannot be reused."
        )


def validate_snapshots_are_latest_in_store(
    snapshots: list[MemorySnapshot],
    store: JsonSnapshotStore,
) -> None:
    for snapshot in snapshots:
        latest = store.latest_for_source_provider(snapshot.source_provider)
        if latest is None or latest.id == snapshot.id:
            continue
        latest_created_at = _parse_iso_datetime(latest.created_at)
        snapshot_created_at = _parse_iso_datetime(snapshot.created_at)
        if latest_created_at > snapshot_created_at:
            raise ValueError(
                f"Newer snapshot exists for source provider {snapshot.source_provider}: "
                f"{latest.id} ({latest.created_at}). Rebuild the prompt from the latest snapshot."
            )


def _parse_iso_datetime(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    return datetime.fromisoformat(normalized)
