from __future__ import annotations

import json

from memorycollection.integrations.notion import NotionIntegrationConnector


class _FakeResponse:
    def __init__(self, payload: dict[str, object]):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")


def test_notion_connector_collects_search_results_from_api():
    calls: list[tuple[str, str]] = []

    def fake_urlopen(request, timeout=0):
        body = request.data.decode("utf-8") if request.data else ""
        calls.append((request.full_url, body))
        if request.full_url.endswith("/v1/search"):
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "page",
                            "id": "page-1",
                            "url": "https://www.notion.so/page-1",
                            "last_edited_time": "2026-05-30T12:00:00.000Z",
                            "properties": {
                                "title": {
                                    "type": "title",
                                    "title": [{"plain_text": "Project Memory"}],
                                }
                            },
                        },
                        {
                            "object": "database",
                            "id": "db-1",
                            "url": "https://www.notion.so/db-1",
                            "last_edited_time": "2026-05-29T08:30:00.000Z",
                            "title": [{"plain_text": "Knowledge Base"}],
                        },
                    ]
                }
            )
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    connector = NotionIntegrationConnector(environ={"NOTION_API_TOKEN": "secret-token"}, urlopen_runner=fake_urlopen)

    records = connector.collect(query="memory")

    assert len(records) == 2
    assert records[0].source_id == "notion"
    assert records[0].record_id == "page-1"
    assert records[0].title == "Project Memory"
    assert records[0].metadata["query"] == "memory"
    assert records[0].metadata["object"] == "page"
    assert records[1].record_id == "db-1"
    assert records[1].title == "Knowledge Base"
    assert any(url.endswith("/v1/search") for url, _ in calls)
    assert any('"query": "memory"' in body for _, body in calls)


def test_notion_connector_extracts_page_block_content():
    calls: list[str] = []

    def fake_urlopen(request, timeout=0):
        calls.append(request.full_url)
        if request.full_url.endswith("/v1/search"):
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "page",
                            "id": "page-1",
                            "url": "https://www.notion.so/page-1",
                            "last_edited_time": "2026-05-30T12:00:00.000Z",
                            "properties": {
                                "title": {
                                    "type": "title",
                                    "title": [{"plain_text": "Application Notes"}],
                                }
                            },
                        }
                    ]
                }
            )
        if "/v1/blocks/page-1/children" in request.full_url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "block",
                            "type": "paragraph",
                            "paragraph": {
                                "rich_text": [{"plain_text": "Shortlist CMU, Stanford, MIT."}]
                            },
                        },
                        {
                            "object": "block",
                            "type": "to_do",
                            "to_do": {
                                "checked": False,
                                "rich_text": [{"plain_text": "Prepare SoP and recommendation packet."}]
                            },
                        },
                    ]
                }
            )
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    connector = NotionIntegrationConnector(environ={"NOTION_API_TOKEN": "secret-token"}, urlopen_runner=fake_urlopen)

    records = connector.collect(query="申请季")

    assert len(records) == 1
    assert "Shortlist CMU, Stanford, MIT." in records[0].text
    assert "Prepare SoP and recommendation packet." in records[0].text
    assert records[0].metadata["content_source"] == "page_blocks"
    assert any("/v1/blocks/page-1/children" in url for url in calls)


def test_notion_connector_recursively_extracts_nested_page_block_content():
    calls: list[str] = []

    def fake_urlopen(request, timeout=0):
        calls.append(request.full_url)
        if request.full_url.endswith("/v1/search"):
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "page",
                            "id": "page-1",
                            "url": "https://www.notion.so/page-1",
                            "last_edited_time": "2026-05-30T12:00:00.000Z",
                            "properties": {
                                "title": {
                                    "type": "title",
                                    "title": [{"plain_text": "Application Notes"}],
                                }
                            },
                        }
                    ]
                }
            )
        if "/v1/blocks/page-1/children" in request.full_url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "block",
                            "id": "toggle-1",
                            "type": "toggle",
                            "has_children": True,
                            "toggle": {"rich_text": [{"plain_text": "Application season details"}]},
                        }
                    ]
                }
            )
        if "/v1/blocks/toggle-1/children" in request.full_url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "block",
                            "id": "todo-1",
                            "type": "to_do",
                            "has_children": True,
                            "to_do": {
                                "checked": False,
                                "rich_text": [{"plain_text": "Prepare writing samples."}],
                            },
                        }
                    ]
                }
            )
        if "/v1/blocks/todo-1/children" in request.full_url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "block",
                            "id": "paragraph-1",
                            "type": "paragraph",
                            "paragraph": {
                                "rich_text": [{"plain_text": "Mention FinChat and MemoryCollection in the portfolio."}]
                            },
                        }
                    ]
                }
            )
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    connector = NotionIntegrationConnector(environ={"NOTION_API_TOKEN": "secret-token"}, urlopen_runner=fake_urlopen)

    records = connector.collect(query="申请季")

    assert len(records) == 1
    assert "Application season details" in records[0].text
    assert "Prepare writing samples." in records[0].text
    assert "Mention FinChat and MemoryCollection in the portfolio." in records[0].text
    assert any("/v1/blocks/todo-1/children" in url for url in calls)


def test_notion_connector_expands_database_entries_for_targeted_query():
    calls: list[str] = []

    def fake_urlopen(request, timeout=0):
        calls.append(request.full_url)
        if request.full_url.endswith("/v1/search"):
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "database",
                            "id": "db-1",
                            "url": "https://www.notion.so/db-1",
                            "last_edited_time": "2026-05-31T13:45:00.000Z",
                            "title": [{"plain_text": "Tao Qiang的申请季"}],
                            "properties": {
                                "School": {"id": "title", "name": "School", "type": "title"},
                                "Stage": {"id": "stage", "name": "Stage", "type": "select"},
                            },
                        }
                    ]
                }
            )
        if "/v1/databases/db-1/query" in request.full_url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "page",
                            "id": "entry-1",
                            "url": "https://www.notion.so/entry-1",
                            "last_edited_time": "2026-05-31T13:45:00.000Z",
                            "properties": {
                                "School": {
                                    "type": "title",
                                    "title": [{"plain_text": "CMU"}],
                                },
                                "Stage": {
                                    "type": "select",
                                    "select": {"name": "Preparing"},
                                },
                                "Notes": {
                                    "type": "rich_text",
                                    "rich_text": [{"plain_text": "Need to finalize research fit."}],
                                },
                            },
                        }
                    ]
                }
            )
        if "/v1/blocks/entry-1/children" in request.full_url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "block",
                            "type": "bulleted_list_item",
                            "bulleted_list_item": {
                                "rich_text": [{"plain_text": "Reach out to potential recommenders by June."}]
                            },
                        }
                    ]
                }
            )
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    connector = NotionIntegrationConnector(environ={"NOTION_API_TOKEN": "secret-token"}, urlopen_runner=fake_urlopen)

    records = connector.collect(query="申请季")

    assert [record.record_id for record in records] == ["db-1", "entry-1"]
    assert "Need to finalize research fit." in records[0].text
    assert "Reach out to potential recommenders by June." in records[0].text
    assert "Preparing" in records[1].text
    assert "Need to finalize research fit." in records[1].text
    assert "Reach out to potential recommenders by June." in records[1].text
    assert records[1].metadata["parent_database_id"] == "db-1"
    assert records[1].metadata["parent_database_title"] == "Tao Qiang的申请季"
    assert any("/v1/databases/db-1/query" in url for url in calls)


def test_notion_consolidate_memory_produces_single_record_for_query():
    """consolidate_memory returns exactly ONE record regardless of how many pages match."""
    def fake_urlopen(request, timeout=0):
        if request.full_url.endswith("/v1/search"):
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "page",
                            "id": "page-1",
                            "url": "https://www.notion.so/page-1",
                            "last_edited_time": "2025-03-15T10:30:00.000Z",
                            "properties": {
                                "title": {
                                    "type": "title",
                                    "title": [{"plain_text": "腾讯暑期实习投递"}],
                                }
                            },
                        },
                        {
                            "object": "page",
                            "id": "page-2",
                            "url": "https://www.notion.so/page-2",
                            "last_edited_time": "2025-04-01T08:00:00.000Z",
                            "properties": {
                                "title": {
                                    "type": "title",
                                    "title": [{"plain_text": "字节跳动面试准备"}],
                                }
                            },
                        },
                    ]
                }
            )
        if "/v1/blocks/page-1/children" in request.full_url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "block",
                            "type": "paragraph",
                            "paragraph": {"rich_text": [{"plain_text": "3月15日投递，岗位：后端开发实习生"}]},
                        },
                    ]
                }
            )
        if "/v1/blocks/page-2/children" in request.full_url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "object": "block",
                            "type": "paragraph",
                            "paragraph": {"rich_text": [{"plain_text": "4月1日一面，主要问项目经验和算法"}]},
                        },
                    ]
                }
            )
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    connector = NotionIntegrationConnector(environ={"NOTION_API_TOKEN": "secret-token"}, urlopen_runner=fake_urlopen)
    record = connector.consolidate_memory(query="找实习")

    # Single record
    assert record.source_id == "notion"
    assert record.record_id.startswith("notion:memory:")
    # Title is a placeholder — agent (LLM) will replace it
    assert "Notion" in record.title
    assert record.metadata["needs_processing"] is True

    # Timestamp is NOW (collection time), not any of the source timestamps
    assert record.created_at != "2025-03-15T10:30:00.000Z"
    assert record.created_at != "2025-04-01T08:00:00.000Z"

    # Content includes both source pages' raw information
    assert "腾讯暑期实习投递" in record.text
    assert "字节跳动面试准备" in record.text
    assert "3月15日投递" in record.text
    assert "4月1日一面" in record.text

    # Raw source timestamps preserved in text
    assert "2025-03-15T10:30" in record.text
    assert "2025-04-01T08:00" in record.text

    # Metadata records correct provenance
    assert record.metadata["source_type"] == "notion_consolidated_memory"
    assert record.metadata["record_count"] == 2


def test_notion_consolidate_memory_different_queries_produce_different_records():
    """Different queries produce records with different record_id — no overwrites."""
    def fake_urlopen(request, timeout=0):
        if request.full_url.endswith("/v1/search"):
            return _FakeResponse({"results": []})
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    connector = NotionIntegrationConnector(environ={"NOTION_API_TOKEN": "secret-token"}, urlopen_runner=fake_urlopen)
    record_a = connector.consolidate_memory(query="找实习")
    record_b = connector.consolidate_memory(query="申请季")

    assert record_a.record_id != record_b.record_id
    assert record_a.metadata["query"] == "找实习"
    assert record_b.metadata["query"] == "申请季"


def test_notion_consolidate_memory_handles_empty_results():
    def fake_urlopen(request, timeout=0):
        if request.full_url.endswith("/v1/search"):
            return _FakeResponse({"results": []})
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    connector = NotionIntegrationConnector(environ={"NOTION_API_TOKEN": "secret-token"}, urlopen_runner=fake_urlopen)
    record = connector.consolidate_memory(query="找实习")

    assert record.source_id == "notion"
    assert record.metadata["record_count"] == 0
    assert record.metadata["needs_processing"] is True


def test_notion_consolidate_memory_propagates_setup_record():
    def fake_urlopen(request, timeout=0):
        if request.full_url.endswith("/v1/search"):
            return _FakeResponse({"results": []})
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    connector = NotionIntegrationConnector(environ={}, urlopen_runner=fake_urlopen)
    record = connector.consolidate_memory(query="找实习")

    assert record.record_id.startswith("notion:memory:")
    assert "NOTION_API_TOKEN" in record.text