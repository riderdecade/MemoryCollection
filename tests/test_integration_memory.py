from __future__ import annotations

from memorycollection.integration_memory import JsonIntegrationMemoryStore, normalize_integration_record
from memorycollection.integrations import IntegrationRecord


def test_normalize_integration_record_preserves_source_time_and_provenance():
    record = IntegrationRecord(
        source_id="github",
        record_id="repo-1",
        title="Repository memory",
        text="User commits frequently to MemoryCollection.",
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


def test_upsert_consolidated_record_removes_raw_records_for_same_source(tmp_path):
    store = JsonIntegrationMemoryStore(tmp_path / "integration_memory_store.json")

    # Pre-populate with raw records from a previous collect-integration run
    raw_a = IntegrationRecord(
        source_id="notion", record_id="page-uuid-1", title="实习记录",
        text="投递了腾讯", created_at="2025-03-15T10:00:00Z",
        metadata={"query": "找实习", "source_type": "notion_api"},
    )
    raw_b = IntegrationRecord(
        source_id="notion", record_id="page-uuid-2", title="申请季总结",
        text="申请了CMU", created_at="2025-04-01T08:00:00Z",
        metadata={"query": "找实习", "source_type": "notion_api"},
    )
    store.upsert_records([raw_a, raw_b])
    assert len(store.list_records(source_id="notion")) == 2

    # Now save a consolidated memory record
    consolidated = IntegrationRecord(
        source_id="notion",
        record_id="notion:memory:abc123",
        title="Notion memory: 找实习",
        text="# Notion Memory: 找实习\n\n## Source 1: 实习记录\n投递了腾讯\n\n## Source 2: 申请季总结\n申请了CMU",
        created_at="2026-06-01T12:00:00Z",
        metadata={"query": "找实习", "source_type": "notion_consolidated_memory", "record_count": 2},
    )
    store.upsert_consolidated_record(consolidated)

    # Default: remove_raw=False — all records preserved
    records = store.list_records()
    assert len(records) == 3  # 2 raw + 1 consolidated
    consolidated_recs = [r for r in records if r.source_type == "notion_consolidated_memory"]
    assert len(consolidated_recs) == 1
    assert consolidated_recs[0].memory_id == "notion:notion:memory:abc123"

    # Test with remove_raw=True explicitly
    store2 = JsonIntegrationMemoryStore(tmp_path / "store2.json")
    store2.upsert_records([raw_a, raw_b])
    store2.upsert_consolidated_record(consolidated, remove_raw=True)
    assert len(store2.list_records()) == 1  # Only consolidated
    assert "投递了腾讯" in store2.list_records()[0].text


def test_upsert_consolidated_record_keeps_other_sources_untouched(tmp_path):
    store = JsonIntegrationMemoryStore(tmp_path / "integration_memory_store.json")

    github_record = IntegrationRecord(
        source_id="github", record_id="repo-1", title="My repo",
        text="Some code", created_at="2026-05-01T00:00:00Z",
        metadata={"source_type": "github_api"},
    )
    store.upsert_records([github_record])

    consolidated = IntegrationRecord(
        source_id="notion",
        record_id="notion:memory:abc123",
        title="Notion memory: 找实习",
        text="实习相关内容",
        created_at="2026-06-01T12:00:00Z",
        metadata={"query": "找实习", "source_type": "notion_consolidated_memory"},
    )
    store.upsert_consolidated_record(consolidated)

    records = store.list_records()
    assert len(records) == 2
    assert any(r.source_id == "github" for r in records)
    assert any(r.source_id == "notion" for r in records)


def test_upsert_consolidated_record_keeps_other_query_consolidated_records(tmp_path):
    store = JsonIntegrationMemoryStore(tmp_path / "integration_memory_store.json")

    first = IntegrationRecord(
        source_id="notion",
        record_id="notion:memory:query-a",
        title="Notion memory: 找实习",
        text="找实习内容",
        created_at="2026-06-01T12:00:00Z",
        metadata={"query": "找实习", "source_type": "notion_consolidated_memory"},
    )
    store.upsert_consolidated_record(first)

    # Add some raw records too
    raw = IntegrationRecord(
        source_id="notion", record_id="page-1", title="Raw page",
        text="raw text", created_at="2025-01-01T00:00:00Z",
        metadata={"source_type": "notion_api"},
    )
    store.upsert_records([raw])
    assert len(store.list_records(source_id="notion")) == 2

    second = IntegrationRecord(
        source_id="notion",
        record_id="notion:memory:query-b",
        title="Notion memory: 申请季",
        text="申请季内容",
        created_at="2026-06-02T12:00:00Z",
        metadata={"query": "申请季", "source_type": "notion_consolidated_memory"},
    )
    store.upsert_consolidated_record(second)

    records = store.list_records(source_id="notion")
    # Default remove_raw=False: all 3 records survive (2 consolidated + 1 raw)
    assert len(records) == 3
    memory_ids = {r.memory_id for r in records}
    assert "notion:notion:memory:query-a" in memory_ids
    assert "notion:notion:memory:query-b" in memory_ids
    assert "notion:page-1" in memory_ids  # raw record preserved
