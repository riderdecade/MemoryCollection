from __future__ import annotations

from dataclasses import dataclass

import pytest

from memorycollector.integrations import GitHubIntegrationConnector, IntegrationRecord, IntegrationRegistry, McpIntegrationConnector, NullIntegrationConnector
from memorycollector.integrations.github import GitHubAuthResult, probe_github_account_connection


class FakeMcpClient:
    configured = True

    def __init__(self, payloads: dict[str, object]):
        self.payloads = payloads
        self.calls: list[tuple[str, dict]] = []

    def call_tool(self, tool_name: str, arguments: dict | None = None) -> object:
        self.calls.append((tool_name, arguments or {}))
        payload = self.payloads.get(tool_name, [])
        if callable(payload):
            return payload(arguments or {})
        return payload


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


def test_default_registry_exposes_digital_world_mcp_scaffolds():
    registry = IntegrationRegistry.with_defaults()

    connector_ids = {connector.connector_id for connector in registry.list()}

    assert {"github", "slack", "linkedin", "notion"}.issubset(connector_ids)
    assert registry.get("slack").capabilities == ("collect", "mcp_ready", "requires_mcp_server")
    metadata = {item["connector_id"]: item for item in registry.list_metadata()}
    assert metadata["notion"]["status"] == "mcp_ready"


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


def test_github_connector_collects_mcp_memory_and_commit_frequency(tmp_path):
    def fake_runner(command, **kwargs):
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
                    "stdout": (
                        "abc123\tAdd connector docs\t2026-05-21T00:00:00+00:00\n"
                        "def456\tHarden pipeline\t2026-05-20T00:00:00+00:00\n"
                    ),
                    "stderr": "",
                },
            )()
        return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "unsupported"})()

    mcp_client = FakeMcpClient(
        {
            "github.get_profile": {"login": "taoqiang", "name": "Tao Qiang", "url": "https://github.com/taoqiang"},
            "github.list_starred_repositories": [
                {"full_name": "modelcontextprotocol/servers", "url": "https://github.com/modelcontextprotocol/servers"},
                {"full_name": "openai/openai-python", "url": "https://github.com/openai/openai-python"},
            ],
            "github.list_repositories": [
                {"full_name": "taoqiang/memorycollector", "url": "https://github.com/taoqiang/memorycollector"}
            ],
            "github.list_recent_events": [{"type": "PushEvent", "repo": "taoqiang/memorycollector"}],
            "github.list_issues": [{"repo": "taoqiang/memorycollector", "title": "Track connector robustness"}],
            "github.list_pull_requests": [{"repo": "taoqiang/memorycollector", "title": "Add MCP memory sources"}],
        }
    )
    connector = GitHubIntegrationConnector(repo_path=tmp_path, command_runner=fake_runner, mcp_client=mcp_client)

    records = connector.collect(query="memory")
    metadata = records[0].metadata

    assert records[0].source_id == "github"
    assert records[0].record_id == "github-memory-summary"
    assert metadata["collection_kind"] == "github_memory_summary"
    assert metadata["source_type"] == "github_mcp_and_local_git"
    assert metadata["starred_repository_count"] == 2
    assert metadata["repository_count"] == 1
    assert metadata["event_count"] == 1
    assert metadata["issue_count"] == 1
    assert metadata["pull_request_count"] == 1
    assert metadata["local_commit_count"] == 2
    assert metadata["commit_frequency_by_repo"][str(tmp_path)]["commits_per_day"] == pytest.approx(1.0)
    assert {call[0] for call in mcp_client.calls} >= {
        "github.get_profile",
        "github.list_starred_repositories",
        "github.list_repositories",
    }


def test_probe_github_account_connection_reads_authenticated_user():
    class FakeResponse:
        def __init__(self):
            self.headers = {"X-OAuth-Scopes": "repo, read:user"}

        def read(self) -> bytes:
            return b'{"login":"riderdecade","name":"Tao Qiang","html_url":"https://github.com/riderdecade"}'

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    def fake_urlopen(request, timeout):
        assert request.full_url == "https://api.github.com/user"
        assert request.headers["Authorization"] == "Bearer test-token"
        return FakeResponse()

    result = probe_github_account_connection(
        environ={"GITHUB_PERSONAL_ACCESS_TOKEN": "test-token"},
        urlopen_runner=fake_urlopen,
    )

    assert result.configured is True
    assert result.authenticated is True
    assert result.status == "authenticated"
    assert result.account["login"] == "riderdecade"
    assert result.scopes == ("repo", "read:user")


def test_github_connector_adapts_official_github_mcp_server(tmp_path):
    def fake_runner(command, **kwargs):
        if "rev-parse" in command:
            return type("Result", (), {"returncode": 0, "stdout": str(tmp_path), "stderr": ""})()
        if "remote" in command:
            return type("Result", (), {"returncode": 0, "stdout": "https://github.com/riderdecade/private-repo.git\n", "stderr": ""})()
        if "log" in command:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": (
                        "abc123\tAdd connector docs\t2026-05-21T00:00:00+00:00\n"
                        "def456\tHarden pipeline\t2026-05-20T00:00:00+00:00\n"
                    ),
                    "stderr": "",
                },
            )()
        return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "unsupported"})()

    def search_repositories(arguments: dict) -> object:
        query = arguments.get("query", "")
        if query.startswith("user:riderdecade"):
            return {
                "items": [
                    {
                        "full_name": "riderdecade/FinChat-Agentic-Finance-QA-System",
                        "html_url": "https://github.com/riderdecade/FinChat-Agentic-Finance-QA-System",
                        "description": "Finance QA system",
                        "updated_at": "2026-05-20T00:00:00Z",
                    },
                    {
                        "full_name": "riderdecade/PicToDocx",
                        "html_url": "https://github.com/riderdecade/PicToDocx",
                        "description": "Image to docx",
                        "updated_at": "2026-05-19T00:00:00Z",
                    },
                ]
            }
        return {"items": []}

    def list_commits(arguments: dict) -> object:
        repo = arguments["repo"]
        return [
            {
                "sha": f"{repo}-1",
                "html_url": f"https://github.com/riderdecade/{repo}/commit/{repo}-1",
                "commit": {"message": f"Update {repo}", "author": {"date": "2026-05-21T00:00:00Z"}},
                "author": {"login": "riderdecade"},
            },
            {
                "sha": f"{repo}-2",
                "html_url": f"https://github.com/riderdecade/{repo}/commit/{repo}-2",
                "commit": {"message": f"Refine {repo}", "author": {"date": "2026-05-20T00:00:00Z"}},
                "author": {"login": "riderdecade"},
            },
        ]

    def search_issues(arguments: dict) -> object:
        query = arguments.get("q", "")
        if "is:pr" in query:
            return {"items": [{"number": 12, "title": "Add MCP bridge", "html_url": "https://github.com/riderdecade/PicToDocx/pull/12"}]}
        return {"items": [{"number": 8, "title": "Track migration work", "html_url": "https://github.com/riderdecade/PicToDocx/issues/8"}]}

    mcp_client = FakeMcpClient(
        {
            "github.get_profile": lambda arguments: (_ for _ in ()).throw(RuntimeError("Tool not found")),
            "search_users": {"items": [{"login": "riderdecade", "name": "Tao Qiang", "html_url": "https://github.com/riderdecade"}]},
            "search_repositories": search_repositories,
            "list_commits": list_commits,
            "search_issues": search_issues,
        }
    )
    connector = GitHubIntegrationConnector(repo_path=tmp_path, command_runner=fake_runner, mcp_client=mcp_client)

    records = connector.collect(query="memory")
    metadata = records[0].metadata

    assert records[0].record_id == "github-memory-summary"
    assert metadata["mcp_toolset"] == "official_github_server"
    assert metadata["profile"]["login"] == "riderdecade"
    assert metadata["repository_count"] == 2
    assert metadata["issue_count"] == 1
    assert metadata["pull_request_count"] == 1
    assert metadata["starred_repository_count"] == 0
    assert metadata["starred_repository_status"] == "unsupported_by_toolset"
    assert metadata["commit_frequency_by_repo"]["riderdecade/FinChat-Agentic-Finance-QA-System"]["commit_count"] == 2
    assert metadata["commit_frequency_by_repo"][str(tmp_path)]["commit_count"] == 2
    assert {call[0] for call in mcp_client.calls} >= {"search_users", "search_repositories", "list_commits", "search_issues"}


def test_github_connector_uses_authenticated_account_without_repo_hint(tmp_path):
    def fake_runner(command, **kwargs):
        if "rev-parse" in command:
            return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        if "remote" in command:
            return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        if "log" in command:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": "abc123\tAdd connector docs\t2026-05-21T00:00:00+00:00\n",
                    "stderr": "",
                },
            )()
        return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "unsupported"})()

    def search_repositories(arguments: dict) -> object:
        assert arguments["query"] == "user:connected-user"
        return {
            "items": [
                {
                    "full_name": "connected-user/memorycollector",
                    "html_url": "https://github.com/connected-user/memorycollector",
                    "description": "MemoryCollector repo",
                    "updated_at": "2026-05-21T00:00:00Z",
                }
            ]
        }

    mcp_client = FakeMcpClient(
        {
            "github.get_profile": lambda arguments: (_ for _ in ()).throw(RuntimeError("Tool not found")),
            "search_users": {"items": []},
            "search_repositories": search_repositories,
            "list_commits": [
                {
                    "sha": "repo-1",
                    "html_url": "https://github.com/connected-user/memorycollector/commit/repo-1",
                    "commit": {"message": "Update memorycollector", "author": {"date": "2026-05-21T00:00:00Z"}},
                }
            ],
            "search_issues": {"items": []},
        }
    )
    connector = GitHubIntegrationConnector(
        repo_path=tmp_path,
        command_runner=fake_runner,
        mcp_client=mcp_client,
        account_probe=lambda: GitHubAuthResult(
            configured=True,
            authenticated=True,
            status="authenticated",
            detail="Authenticated as connected-user.",
            token_env="GITHUB_PERSONAL_ACCESS_TOKEN",
            account={"login": "connected-user", "name": "Connected User", "html_url": "https://github.com/connected-user"},
            scopes=("repo",),
        ),
    )

    records = connector.collect(query="memory")
    metadata = records[0].metadata

    assert metadata["profile"]["login"] == "connected-user"
    assert metadata["auth_status"] == "authenticated"
    assert metadata["authenticated_account"]["login"] == "connected-user"
    assert metadata["repository_count"] == 1


def test_default_registry_exposes_ten_common_app_mcp_connectors_with_profiles():
    registry = IntegrationRegistry.with_defaults()
    connector_ids = {connector.connector_id for connector in registry.list()}

    expected = {
        "gmail",
        "google_calendar",
        "google_drive",
        "notion",
        "slack",
        "microsoft_teams",
        "outlook_mail",
        "linkedin",
        "jira",
        "linear",
    }

    assert expected.issubset(connector_ids)
    metadata = {item["connector_id"]: item for item in registry.list_metadata()}
    for connector_id in expected:
        expected_status = "google_api_ready" if connector_id in {"gmail", "google_calendar"} else "mcp_ready"
        assert metadata[connector_id]["status"] == expected_status
        assert "durable_memory_fields" in metadata[connector_id]


@pytest.mark.parametrize(
    "connector_id",
    [
        "gmail",
        "google_calendar",
        "google_drive",
        "notion",
        "slack",
        "microsoft_teams",
        "outlook_mail",
        "linkedin",
        "jira",
        "linear",
    ],
)
def test_app_mcp_connectors_collect_records_with_injected_client(connector_id):
    mcp_client = FakeMcpClient(
        {
            f"{connector_id}.search_memory": [
                {
                    "id": "item-1",
                    "title": "Durable context item",
                    "text": "User repeatedly discusses robust memory migration.",
                    "created_at": "2026-05-21T00:00:00+00:00",
                    "url": f"https://example.test/{connector_id}/item-1",
                }
            ]
        }
    )
    registry = IntegrationRegistry.with_defaults(mcp_clients={connector_id: mcp_client})

    records = registry.get(connector_id).collect(query="memory")

    assert len(records) == 1
    assert records[0].source_id == connector_id
    assert records[0].record_id == "item-1"
    assert records[0].metadata["collection_kind"] == "app_mcp_memory"
    assert records[0].metadata["source_type"] == "mcp"
    assert records[0].metadata["provenance"] == f"{connector_id}_mcp"


def test_app_mcp_connector_without_client_returns_setup_record():
    connector = IntegrationRegistry.with_defaults().get("gmail")

    records = connector.collect(query="memory")

    assert len(records) == 1
    assert records[0].record_id == "gmail-google-workspace-setup"
    assert records[0].metadata["status"] == "needs_google_oauth"
    assert records[0].metadata["collection_kind"] == "google_workspace_setup"


def test_app_mcp_connector_returns_error_record_when_mcp_call_fails():
    class FailingMcpClient:
        configured = True

        def call_tool(self, tool_name: str, arguments: dict | None = None) -> object:
            raise RuntimeError("Tool not found")

    registry = IntegrationRegistry.with_defaults(mcp_clients={"gmail": FailingMcpClient()})

    records = registry.get("gmail").collect(query="memory")

    assert len(records) == 1
    assert records[0].record_id == "gmail-mcp-error"
    assert records[0].metadata["status"] == "mcp_error"
    assert records[0].metadata["error"] == "Tool not found"
