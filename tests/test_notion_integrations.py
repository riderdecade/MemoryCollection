from __future__ import annotations

import json

from memorycollector.integrations.notion import NotionIntegrationConnector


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
                                "rich_text": [{"plain_text": "Mention FinChat and MemoryCollector in the portfolio."}]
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
    assert "Mention FinChat and MemoryCollector in the portfolio." in records[0].text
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