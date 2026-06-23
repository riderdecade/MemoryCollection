from __future__ import annotations

import base64
from dataclasses import dataclass

from memorycollection.integrations import GitHubIntegrationConnector, IntegrationRecord, IntegrationRegistry, McpIntegrationConnector, NullIntegrationConnector
from memorycollection.integrations.notion import NotionIntegrationConnector


@dataclass
class FakeConnector:
    connector_id: str = "fake"
    display_name: str = "Fake Source"
    capabilities: tuple[str, ...] = ("collect",)

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        return [
            IntegrationRecord(
                source_id="fake",
                record_id="record-1",
                title="Synthetic record",
                text="Synthetic external context.",
                created_at="2026-05-18T00:00:00+00:00",
                url="https://example.test/record-1",
                metadata={"query": query or ""},
            )
        ]


def test_null_integration_connector_is_stable_noop():
    connector = NullIntegrationConnector()

    assert connector.connector_id == "none"
    assert connector.display_name == "No external integrations"
    assert connector.capabilities == ()
    assert connector.collect() == []


def test_integration_registry_registers_and_lists_connectors():
    registry = IntegrationRegistry()
    fake = FakeConnector()

    registry.register(fake)

    assert registry.get("fake") is fake
    assert [connector.connector_id for connector in registry.list()] == ["none", "fake"]
    assert registry.get("fake").collect(query="memory")[0].metadata == {"query": "memory"}


def test_default_registry_exposes_github_mcp_ready_connector():
    registry = IntegrationRegistry.with_defaults()

    connector = registry.get("github")

    assert connector.display_name == "GitHub"
    assert "mcp_ready" in connector.capabilities
    metadata = {item["connector_id"]: item for item in registry.list_metadata()}
    assert metadata["github"]["setup_kind"] == "token"
    assert metadata["github"]["setup_guide_path"] == "linked_apps/github.md"
    assert metadata["github"]["setup_guide_path_zh"] == "linked_apps/github.zh-CN.md"


def test_default_registry_exposes_real_notion_connector_and_other_mcp_scaffolds():
    registry = IntegrationRegistry.with_defaults()

    connector_ids = {connector.connector_id for connector in registry.list()}

    assert {"github", "slack", "linkedin", "notion"}.issubset(connector_ids)
    assert registry.get("slack").capabilities == ("collect", "mcp_ready", "requires_mcp_server")
    notion = registry.get("notion")
    assert isinstance(notion, NotionIntegrationConnector)
    assert "notion_api_ready" in notion.capabilities
    metadata = {item["connector_id"]: item for item in registry.list_metadata()}
    assert metadata["notion"]["status"] == "available"
    assert metadata["notion"]["credential_env_key"] == "NOTION_API_TOKEN"
    assert metadata["notion"]["setup_kind"] == "token"
    assert metadata["notion"]["setup_guide_path"] == "linked_apps/notion.md"
    assert metadata["notion"]["setup_guide_path_zh"] == "linked_apps/notion.zh-CN.md"


def test_mcp_integration_connector_returns_configuration_stub_record():
    connector = McpIntegrationConnector(
        connector_id="slack",
        display_name="Slack",
        server_hint="Configure a Slack MCP server to collect workspace memory.",
    )

    records = connector.collect(query="memory")

    assert len(records) == 1
    assert records[0].source_id == "slack"
    assert records[0].record_id == "slack-mcp-setup"
    assert records[0].metadata["status"] == "needs_mcp_server"
    assert records[0].metadata["query"] == "memory"


def test_github_connector_collects_local_repo_summary_with_injected_runner(tmp_path):
    calls: list[list[str]] = []

    def fake_runner(command, **kwargs):
        calls.append(list(command))
        if "rev-parse" in command:
            return type("Result", (), {"returncode": 0, "stdout": str(tmp_path), "stderr": ""})()
        if "remote" in command:
            return type("Result", (), {"returncode": 0, "stdout": "https://github.com/example/project.git\n", "stderr": ""})()
        if "log" in command:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": "abc123\tAdd memory normalizer\t2026-05-20T00:00:00+00:00\n",
                    "stderr": "",
                },
            )()
        return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "unsupported"})()

    connector = GitHubIntegrationConnector(repo_path=tmp_path, command_runner=fake_runner)

    records = connector.collect(query="memory")

    assert len(records) == 1
    assert records[0].source_id == "github"
    assert records[0].record_id == "github-local-repo"
    assert "Add memory normalizer" in records[0].text
    assert records[0].metadata["remote_url"] == "https://github.com/example/project.git"
    assert any("log" in command for command in calls)


class _FakeGitHubResponse:
    def __init__(self, payload: object):
        self._payload = payload
        self.headers = {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self) -> bytes:
        import json

        return json.dumps(self._payload).encode("utf-8")


def test_github_connector_collects_query_repository_from_github_api(tmp_path):
    calls: list[str] = []

    def fake_runner(command, **kwargs):
        return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "not a repo"})()

    def fake_urlopen(request, timeout=0):
        calls.append(request.full_url)
        if "/search/repositories" in request.full_url:
            return _FakeGitHubResponse(
                {
                    "items": [
                        {
                            "full_name": "riderdecade/FinChat-Agentic-Finance-QA-System",
                            "html_url": "https://github.com/riderdecade/FinChat-Agentic-Finance-QA-System",
                            "description": "FinChat: agentic financial QA system",
                            "updated_at": "2026-03-31T14:13:34Z",
                            "language": "TypeScript",
                            "stargazers_count": 7,
                            "forks_count": 1,
                        }
                    ]
                }
            )
        if "/repos/riderdecade/FinChat-Agentic-Finance-QA-System/readme" in request.full_url:
            content = base64.b64encode("# FinChat\n\nAgentic finance QA memory.".encode("utf-8")).decode("ascii")
            return _FakeGitHubResponse({"content": content, "encoding": "base64", "path": "README.md"})
        if "/repos/riderdecade/FinChat-Agentic-Finance-QA-System/commits" in request.full_url:
            return _FakeGitHubResponse(
                [
                    {
                        "sha": "abcdef123456",
                        "commit": {"message": "Refine FinChat retrieval", "author": {"date": "2026-03-31T14:13:34Z"}},
                        "html_url": "https://github.com/riderdecade/FinChat-Agentic-Finance-QA-System/commit/abcdef123456",
                    }
                ]
            )
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    connector = GitHubIntegrationConnector(
        repo_path=tmp_path,
        command_runner=fake_runner,
        environ={"GITHUB_PERSONAL_ACCESS_TOKEN": "secret-token"},
        urlopen_runner=fake_urlopen,
    )

    records = connector.collect(query="finchat")

    assert len(records) == 1
    assert records[0].record_id == "repo:riderdecade/FinChat-Agentic-Finance-QA-System"
    assert records[0].title == "riderdecade/FinChat-Agentic-Finance-QA-System"
    assert "Agentic finance QA memory." in records[0].text
    assert "Refine FinChat retrieval" in records[0].text
    assert records[0].metadata["query"] == "finchat"
    assert records[0].metadata["source_type"] == "github_api"
    assert any("/search/repositories" in url for url in calls)


def test_notion_connector_returns_setup_record_when_token_missing():
    connector = NotionIntegrationConnector(environ={})

    records = connector.collect(query="project memory")

    assert len(records) == 1
    assert records[0].source_id == "notion"
    assert records[0].record_id == "notion-api-setup"
    assert "NOTION_API_TOKEN" in records[0].text
    assert records[0].metadata["status"] == "needs_api_token"


def test_linked_app_guides_exist_for_current_token_backed_connectors():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]

    for relative_path in [
        "linked_apps/README.md",
        "linked_apps/README.zh-CN.md",
        "linked_apps/github.md",
        "linked_apps/github.zh-CN.md",
        "linked_apps/notion.md",
        "linked_apps/notion.zh-CN.md",
        "linked_apps/_template.md",
        "linked_apps/_template.zh-CN.md",
    ]:
        assert (root / relative_path).exists(), relative_path
