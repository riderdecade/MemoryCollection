from __future__ import annotations

from typing import Protocol

from memorycollector.memory_management import ManagedMemoryRecord
from memorycollector.models import MemorySnapshot, ProviderId


class MemoryBackend(Protocol):
    def save_snapshot(self, snapshot: MemorySnapshot) -> MemorySnapshot:
        ...

    def list_records(self, *, source_provider: ProviderId | None = None) -> list[ManagedMemoryRecord]:
        ...

    def get_record(self, snapshot_id: str) -> ManagedMemoryRecord:
        ...

    def latest_record(self, source_provider: ProviderId) -> ManagedMemoryRecord | None:
        ...
