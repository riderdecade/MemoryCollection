from __future__ import annotations

from memorycollector.integration_memory import JsonIntegrationMemoryStore, normalize_integration_record
from memorycollector.integrations import IntegrationRecord


def test_normalize_integration_record_preserves_source_time_and_provenance():
    record = IntegrationRecord(
        source_id="github",
        record_id="repo-1",
        title="Repository memory",
        text="User commits frequently to MemoryCollector.",
        created_at="2026-05-20T00:00:00+00:00",
        url="https://github.com/example/repo",
        metadata={"source_type": "github_mcp", "provenance": "github.get_repositories"},
    )

    memory_record = normalize_integration_record(record, collected_at="2026-05-21T00:00:00+00:00")

    assert memory_record.memory_id == "github:repo-1"
    assert memory_record.source_id == "github"
    assert memory_record.source_type == "github_mcp"
    assert memory_record.provenance == "github.get_repositories"
    assert memory_record.created_at == "2026-05-20T00:00:00+00:00"
    assert memory_record.collected_at == "2026-05-21T00:00:00+00:00"


def test_json_integration_memory_store_upserts_without_conflicts(tmp_path):
    store = JsonIntegrationMemoryStore(tmp_path / "integration_memory_store.json")
    first = IntegrationRecord(
        source_id="gmail",
        record_id="thread-1",
        title="Original thread",
        text="Earlier context.",
        created_at="2026-05-20T00:00:00+00:00",
        metadata={"source_type": "mcp", "provenance": "gmail.search_memory"},
    )
    replacement = IntegrationRecord(
        source_id="gmail",
        record_id="thread-1",
        title="Updated thread",
        text="Newer context.",
        created_at="2026-05-20T00:00:00+00:00",
        metadata={"source_type": "mcp", "provenance": "gmail.search_memory", "updated_at": "2026-05-21T00:00:00+00:00"},
    )

    store.upsert_records([first], collected_at="2026-05-20T01:00:00+00:00")
    store.upsert_records([replacement], collected_at="2026-05-21T01:00:00+00:00")

    records = store.list_records()

    assert len(records) == 1
    assert records[0].memory_id == "gmail:thread-1"
    assert records[0].title == "Updated thread"
    assert records[0].text == "Newer context."
    assert records[0].updated_at == "2026-05-21T00:00:00+00:00"
    assert records[0].collected_at == "2026-05-21T01:00:00+00:00"
