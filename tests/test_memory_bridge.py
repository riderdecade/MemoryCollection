"""Tests for the MemoryBridge low-coupling interface."""
from __future__ import annotations

from memorycollector.memory_bridge import (
    BridgeConfig,
    MemoryArchitecture,
    MemoryBridge,
    MemoryResult,
    get_bridge,
    reset_bridge,
)


# ── Helpers ─────────────────────────────────────────────────────────────────


class _FakeArchitecture:
    """Minimal MemoryArchitecture implementation for testing."""

    def __init__(self):
        self.ingested: list[dict[str, object]] = []

    def ingest(self, records: list[dict[str, object]]) -> list[str]:
        self.ingested.extend(records)
        return [r["memory_id"] for r in records]

    def query(self, query: str, *, top_k: int = 10) -> list[MemoryResult]:
        return [
            MemoryResult(
                memory_id="test:1",
                title="Test memory",
                text=f"Relevant to: {query}",
                score=0.95,
            )
        ]

    def status(self) -> dict[str, object]:
        return {"healthy": True, "record_count": len(self.ingested)}


# ── Tests ───────────────────────────────────────────────────────────────────


def test_bridge_no_architecture_is_safe_noop():
    bridge = MemoryBridge(architecture=None, config=BridgeConfig())
    assert not bridge.config.enabled

    # push → graceful no-op
    result = bridge.push_records([{"memory_id": "x:1", "title": "T", "text": ""}])
    assert result["ok"] is True
    assert result["ingested_ids"] == []

    # query → empty list
    assert bridge.query("test") == []

    # status → reports disabled
    st = bridge.status()
    assert st["enabled"] is False


def test_bridge_with_architecture_pushes_and_queries():
    fake = _FakeArchitecture()
    config = BridgeConfig(backend="hms", endpoint="http://127.0.0.1:9999")
    bridge = MemoryBridge(architecture=fake, config=config)

    assert bridge.config.enabled

    records = [
        {"memory_id": "notion:abc", "title": "找实习", "text": "投递腾讯"},
        {"memory_id": "github:def", "title": "Glucose", "text": "SAT solver"},
    ]

    result = bridge.push_records(records)
    assert result["ok"] is True
    assert result["ingested_ids"] == ["notion:abc", "github:def"]
    assert len(fake.ingested) == 2

    results = bridge.query("实习")
    assert len(results) == 1
    assert results[0].memory_id == "test:1"


def test_bridge_architecture_exception_is_caught():
    class _CrashyArchitecture:
        def ingest(self, records):
            raise RuntimeError("backend down")

        def query(self, query, *, top_k=10):
            raise RuntimeError("backend down")

        def status(self):
            raise RuntimeError("backend down")

    bridge = MemoryBridge(
        architecture=_CrashyArchitecture(),
        config=BridgeConfig(backend="hms", endpoint="http://127.0.0.1:1"),
    )

    # push → returns error dict, no crash
    result = bridge.push_records([{"memory_id": "x:1", "title": "T", "text": ""}])
    assert result["ok"] is False
    assert "backend down" in str(result["detail"])

    # query → empty list, no crash
    assert bridge.query("test") == []

    # status → captures error
    st = bridge.status()
    assert st["backend_status"] == {"error": "backend down"}


def test_bridge_config_disabled_with_none_backend():
    config = BridgeConfig(backend="none", endpoint="http://127.0.0.1:1")
    assert not config.enabled


def test_bridge_config_enabled_with_hms_backend():
    config = BridgeConfig(backend="hms", endpoint="http://127.0.0.1:9777")
    assert config.enabled


def test_memory_result_as_dict():
    mr = MemoryResult(memory_id="test:1", title="Test", score=0.9, source_type="notion")
    d = mr.as_dict()
    assert d["memory_id"] == "test:1"
    assert d["score"] == 0.9


def test_bridge_status_reports_backend_and_endpoint():
    bridge = MemoryBridge(
        architecture=None,
        config=BridgeConfig(backend="hms", endpoint="http://hms.local:8080"),
    )
    st = bridge.status()
    assert st["backend"] == "hms"
    assert st["endpoint"] == "http://hms.local:8080"
    assert st["enabled"] is True
    assert st["backend_status"] is None  # no architecture instance


def test_get_bridge_singleton_and_reset():
    reset_bridge()
    b1 = get_bridge()
    b2 = get_bridge()
    assert b1 is b2  # singleton

    reset_bridge()
    b3 = get_bridge()
    assert b3 is not b1  # new instance after reset
    reset_bridge()  # clean up for other tests
