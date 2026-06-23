from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from memorycollection.models import MemorySnapshot, ProviderId
from memorycollection.storage import JsonSnapshotStore


@dataclass(frozen=True)
class MemoryArtifactRef:
    name: str
    path: str
    exists: bool

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class MemoryTraceEntry:
    stage: str
    at: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class ManagedMemoryRecord:
    snapshot_id: str
    source_provider: str
    capture_method: str
    title: str
    summary: str
    tags: list[str]
    created_at: str
    migration_run_id: str
    question_pack_version: str
    transport: str
    artifacts: list[MemoryArtifactRef]
    trace: list[MemoryTraceEntry]

    def as_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["artifacts"] = [artifact.as_dict() for artifact in self.artifacts]
        payload["trace"] = [entry.as_dict() for entry in self.trace]
        return payload


class MemoryManagementBackend(Protocol):
    def list_records(self, *, source_provider: ProviderId | None = None) -> list[ManagedMemoryRecord]:
        ...

    def get_record(self, snapshot_id: str) -> ManagedMemoryRecord:
        ...

    def latest_record(self, source_provider: ProviderId) -> ManagedMemoryRecord | None:
        ...

    def save_snapshot(self, snapshot: MemorySnapshot) -> MemorySnapshot:
        ...


class SnapshotMemoryManager:
    """Full-snapshot memory manager over the current JSON store.

    This is the stable seam for a future first-party memory system. The current
    implementation manages whole extracted snapshots instead of item-level memory
    records, but every record exposes timestamps, artifacts, and trace events.
    """

    def __init__(self, store: JsonSnapshotStore):
        self.store = store

    def list_records(self, *, source_provider: ProviderId | None = None) -> list[ManagedMemoryRecord]:
        snapshots = self.store.list()
        if source_provider:
            snapshots = [snapshot for snapshot in snapshots if snapshot.source_provider == source_provider]
        return [self._record_from_snapshot(snapshot) for snapshot in snapshots]

    def get_record(self, snapshot_id: str) -> ManagedMemoryRecord:
        return self._record_from_snapshot(self.store.get(snapshot_id))

    def latest_record(self, source_provider: ProviderId) -> ManagedMemoryRecord | None:
        snapshot = self.store.latest_for_source_provider(source_provider)
        if snapshot is None:
            return None
        return self._record_from_snapshot(snapshot)

    def save_snapshot(self, snapshot: MemorySnapshot) -> MemorySnapshot:
        return self.store.save(snapshot)

    def _record_from_snapshot(self, snapshot: MemorySnapshot) -> ManagedMemoryRecord:
        metadata = snapshot.metadata
        return ManagedMemoryRecord(
            snapshot_id=snapshot.id,
            source_provider=snapshot.source_provider,
            capture_method=snapshot.capture_method,
            title=snapshot.title,
            summary=snapshot.summary,
            tags=list(snapshot.tags),
            created_at=snapshot.created_at,
            migration_run_id=str(metadata.get("migration_run_id", "")),
            question_pack_version=str(metadata.get("question_pack_version", "")),
            transport=str(metadata.get("transport", "")),
            artifacts=_artifact_refs(metadata),
            trace=_trace_entries(snapshot),
        )


def _artifact_refs(metadata: dict[str, object]) -> list[MemoryArtifactRef]:
    artifact_keys = [
        ("raw_capture", "raw_file"),
        ("exact_answers", "memory_file"),
        ("transfer_package", "transfer_package_file"),
        ("pure_memory_package", "pure_memory_file"),
        ("derived_memory_package", "derived_memory_file"),
        ("pipeline_log", "pipeline_log"),
    ]
    refs: list[MemoryArtifactRef] = []
    for name, key in artifact_keys:
        value = metadata.get(key)
        if not value:
            continue
        path = str(value)
        refs.append(MemoryArtifactRef(name=name, path=path, exists=Path(path).exists()))
    return refs


def _trace_entries(snapshot: MemorySnapshot) -> list[MemoryTraceEntry]:
    metadata = snapshot.metadata
    entries = [
        MemoryTraceEntry(
            stage="source_collect",
            at=str(metadata.get("collection_started_at") or snapshot.created_at),
            detail=f"Collected full snapshot from {snapshot.source_provider}.",
        ),
        MemoryTraceEntry(
            stage="artifact_write",
            at=str(metadata.get("collection_completed_at") or snapshot.created_at),
            detail="Wrote raw capture and derived artifacts when available.",
        ),
        MemoryTraceEntry(
            stage="snapshot_save",
            at=snapshot.created_at,
            detail=f"Saved snapshot {snapshot.id} to the local memory store.",
        ),
    ]
    if metadata.get("pipeline_log"):
        entries.append(
            MemoryTraceEntry(
                stage="pipeline_log",
                at=str(metadata.get("collection_completed_at") or snapshot.created_at),
                detail=str(metadata["pipeline_log"]),
            )
        )
    return entries
