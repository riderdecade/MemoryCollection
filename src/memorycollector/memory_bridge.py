"""Memory Architecture Bridge — low-coupling interface between MemoryCollector
and external memory systems (e.g., HMS — Holistic Memory System).

Design principles
------------------
- **Protocol-first**: MemoryCollector depends only on the ``MemoryArchitecture``
  Protocol, never on a concrete implementation. Swap backends by changing a
  config value.
- **Graceful degradation**: When no external architecture is configured every
  bridge method returns a neutral result — no exceptions, no special-casing
  in callers.
- **Explicit push/pull**: MemoryCollector *pushes* processed records to the
  architecture and *pulls* enriched memories back. Neither side calls the
  other impromptu.
- **Configuration via ``local.env``**::

      MEMORY_ARCHITECTURE_BACKEND=hms
      MEMORY_ARCHITECTURE_ENDPOINT=http://127.0.0.1:9777
      # MEMORY_ARCHITECTURE_TOKEN=           # optional

  When ``MEMORY_ARCHITECTURE_BACKEND`` is unset or ``none`` the bridge is
  a silent no-op.

Usage
-----
.. code-block:: python

    from memorycollector.memory_bridge import MemoryBridge, get_bridge

    bridge = get_bridge()                    # reads config from local.env
    bridge.push_records(records)             # send to HMS (no-op if unconfigured)
    results = bridge.query("找实习")          # query HMS (returns [] if unconfigured)
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Protocol, runtime_checkable

from memorycollector.local_env import load_local_env


# ── Public types ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class MemoryResult:
    """A single result returned by an external memory architecture query."""

    memory_id: str
    title: str
    text: str = ""
    score: float = 1.0
    source_type: str = ""
    metadata: dict[str, object] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "memory_id": self.memory_id,
            "title": self.title,
            "text": self.text,
            "score": self.score,
            "source_type": self.source_type,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class BridgeConfig:
    """Resolved configuration for the memory bridge."""

    backend: str = ""          # "hms" | "none" | ""
    endpoint: str = ""         # e.g. "http://127.0.0.1:9777"
    token: str = ""

    @property
    def enabled(self) -> bool:
        return bool(self.backend and self.backend != "none")


# ── Protocol that external memory architectures implement ──────────────────


@runtime_checkable
class MemoryArchitecture(Protocol):
    """Protocol that any external memory system (HMS, etc.) must satisfy.

    MemoryCollector never imports a concrete HMS class — it only talks to
    this Protocol.  To swap in a new backend, implement these three methods
    and set ``MEMORY_ARCHITECTURE_BACKEND`` in ``local.env``.
    """

    def ingest(self, records: list[dict[str, object]]) -> list[str]:
        """Accept a batch of memory records, return their architecture-native IDs.

        Each dict in *records* has at least: ``memory_id``, ``title``,
        ``text``, ``source_id``, ``source_type``, ``tags``, ``summary``,
        ``created_at``.
        """
        ...

    def query(self, query: str, *, top_k: int = 10) -> list[MemoryResult]:
        """Search the architecture for memories relevant to *query*."""
        ...

    def status(self) -> dict[str, object]:
        """Return liveness / health information for diagnostics."""
        ...


# ── Bridge ──────────────────────────────────────────────────────────────────


class MemoryBridge:
    """Thin bridge from MemoryCollector to an external memory architecture.

    When no architecture is configured every method returns a safe neutral
    result so callers never need to check ``if bridge.architecture``.
    """

    def __init__(self, architecture: MemoryArchitecture | None = None, *, config: BridgeConfig | None = None):
        self.architecture = architecture
        self.config = config or BridgeConfig()

    # ── push (MemoryCollector → Architecture) ────────────────────────

    def push_records(self, records: list[dict[str, object]]) -> dict[str, object]:
        """Push memory records into the external architecture.

        Returns a status dict with keys ``ok``, ``ingested_ids``, ``detail``.
        When no architecture is configured returns ``ok: true`` with an empty
        id list (graceful no-op).
        """
        if self.architecture is None or not self.config.enabled:
            return {"ok": True, "ingested_ids": [], "detail": "no external architecture configured"}
        try:
            ids = self.architecture.ingest(records)
            return {"ok": True, "ingested_ids": ids, "detail": f"ingested {len(ids)} records"}
        except Exception as exc:
            return {"ok": False, "ingested_ids": [], "detail": str(exc)}

    # ── pull (Architecture → MemoryCollector) ────────────────────────

    def query(self, query: str, *, top_k: int = 10) -> list[MemoryResult]:
        """Query the external architecture for relevant memories.

        Returns an empty list when no architecture is configured.
        """
        if self.architecture is None or not self.config.enabled:
            return []
        try:
            return self.architecture.query(query, top_k=top_k)
        except Exception:
            return []

    # ── diagnostics ──────────────────────────────────────────────────

    def status(self) -> dict[str, object]:
        """Return bridge + backend status for diagnostics."""
        base: dict[str, object] = {
            "backend": self.config.backend or "none",
            "enabled": self.config.enabled,
            "endpoint": self.config.endpoint or "",
        }
        if self.architecture is not None and self.config.enabled:
            try:
                base["backend_status"] = self.architecture.status()
            except Exception as exc:
                base["backend_status"] = {"error": str(exc)}
        else:
            base["backend_status"] = None
        return base


# ── Factory ─────────────────────────────────────────────────────────────────


def _resolve_bridge_config() -> BridgeConfig:
    """Read bridge configuration from process environment.

    Priority: already-set env vars > ``local.env`` file > defaults.
    """
    load_local_env()
    return BridgeConfig(
        backend=os.environ.get("MEMORY_ARCHITECTURE_BACKEND", "").strip().lower(),
        endpoint=os.environ.get("MEMORY_ARCHITECTURE_ENDPOINT", "").strip(),
        token=os.environ.get("MEMORY_ARCHITECTURE_TOKEN", "").strip(),
    )


# Module-level singleton — created once on first import.
_bridge: MemoryBridge | None = None


def get_bridge() -> MemoryBridge:
    """Return the process-wide ``MemoryBridge`` singleton.

    On first call the bridge reads ``MEMORY_ARCHITECTURE_BACKEND`` from
    ``local.env``.  If the backend is ``"hms"`` it attempts to import and
    instantiate the HMS client; otherwise it returns a no-op bridge.

    The import is lazy so MemoryCollector has **zero** import-time dependency
    on HMS.
    """
    global _bridge
    if _bridge is not None:
        return _bridge

    config = _resolve_bridge_config()
    architecture: MemoryArchitecture | None = None

    if config.backend == "hms":
        try:
            from hms_client import HmsClient  # type: ignore[import-untyped]

            architecture = HmsClient(endpoint=config.endpoint, token=config.token)
        except ImportError:
            # HMS is not installed — bridge operates in no-op mode.
            pass

    _bridge = MemoryBridge(architecture, config=config)
    return _bridge


def reset_bridge() -> None:
    """Reset the singleton (useful for tests)."""
    global _bridge
    _bridge = None


# ── Convenience re-export ───────────────────────────────────────────────────

__all__ = [
    "MemoryArchitecture",
    "MemoryBridge",
    "MemoryResult",
    "BridgeConfig",
    "get_bridge",
    "reset_bridge",
]
