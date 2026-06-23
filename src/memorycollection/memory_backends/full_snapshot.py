from __future__ import annotations

from pathlib import Path

from memorycollection.memory_management import ManagedMemoryRecord, SnapshotMemoryManager
from memorycollection.models import MemorySnapshot, ProviderId
from memorycollection.storage import JsonSnapshotStore


class FullSnapshotMemoryBackend:
    """Current MVP memory backend over full MemorySnapshot records.

    This adapter is deliberately small: it keeps today's JSON snapshot behavior
    while giving future self-developed memory systems a stable interface to
    replace.
    """

    def __init__(self, store: JsonSnapshotStore | str | Path):
        self.store = store if isinstance(store, JsonSnapshotStore) else JsonSnapshotStore(store)
        self.manager = SnapshotMemoryManager(self.store)

    def save_snapshot(self, snapshot: MemorySnapshot) -> MemorySnapshot:
        return self.store.save(snapshot)

    def list_records(self, *, source_provider: ProviderId | None = None) -> list[ManagedMemoryRecord]:
        return self.manager.list_records(source_provider=source_provider)

    def get_record(self, snapshot_id: str) -> ManagedMemoryRecord:
        return self.manager.get_record(snapshot_id)

    def latest_record(self, source_provider: ProviderId) -> ManagedMemoryRecord | None:
        return self.manager.latest_record(source_provider)
