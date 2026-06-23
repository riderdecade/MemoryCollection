from __future__ import annotations

from typing import Protocol

from memorycollection.models import CaptureRequest, MemorySnapshot


class CaptureConnector(Protocol):
    connector_id: str
    display_name: str

    def capture(self, request: CaptureRequest) -> MemorySnapshot:
        ...