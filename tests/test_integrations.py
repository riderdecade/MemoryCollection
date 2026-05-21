from __future__ import annotations

from dataclasses import dataclass

from memorycollector.integrations import GitHubIntegrationConnector, IntegrationRecord, IntegrationRegistry, McpIntegrationConnector, NullIntegrationConnector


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
    assert metadata["notion"]["status"] == "scaffold"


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
