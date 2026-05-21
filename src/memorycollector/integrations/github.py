from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import subprocess
from typing import Callable

from memorycollector.integrations.base import IntegrationRecord


class GitHubIntegrationConnector:
    connector_id = "github"
    display_name = "GitHub"
    capabilities = ("collect", "local_git", "mcp_ready")
    status = "available"
    notes = "Reads local git metadata now; can be upgraded to a GitHub MCP server or API connector."

    def __init__(
        self,
        repo_path: str | Path | None = None,
        *,
        command_runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    ):
        self.repo_path = Path(repo_path or Path.cwd())
        self.command_runner = command_runner

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        root = self._git_stdout(["rev-parse", "--show-toplevel"]).strip()
        if not root:
            return []
        remote_url = self._git_stdout(["remote", "get-url", "origin"]).strip()
        log_text = self._git_stdout(["log", "-n", "5", "--pretty=format:%H%x09%s%x09%cI"])
        commits = _parse_commits(log_text)
        text_lines = [
            f"Repository: {root}",
            f"Remote: {remote_url or 'none'}",
            "Recent commits:",
        ]
        if commits:
            for commit in commits:
                text_lines.append(f"- {commit['sha'][:12]} {commit['subject']} ({commit['committed_at']})")
        else:
            text_lines.append("- No recent commits available from local git log.")
        created_at = commits[0]["committed_at"] if commits else datetime.now(timezone.utc).isoformat()
        return [
            IntegrationRecord(
                source_id=self.connector_id,
                record_id="github-local-repo",
                title="GitHub repository context",
                text="\n".join(text_lines),
                created_at=created_at,
                url=remote_url,
                metadata={
                    "query": query or "",
                    "repo_path": root,
                    "remote_url": remote_url,
                    "commit_count": len(commits),
                    "collection_kind": "local_git_summary",
                    "mcp_ready": True,
                },
            )
        ]

    def _git_stdout(self, args: list[str]) -> str:
        result = self.command_runner(
            ["git", "-C", str(self.repo_path), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        if result.returncode != 0:
            return ""
        return result.stdout or ""


def _parse_commits(log_text: str) -> list[dict[str, str]]:
    commits: list[dict[str, str]] = []
    for line in (log_text or "").splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        sha, subject, committed_at = [part.strip() for part in parts]
        if sha and subject:
            commits.append({"sha": sha, "subject": subject, "committed_at": committed_at})
    return commits