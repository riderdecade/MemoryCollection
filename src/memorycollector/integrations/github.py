from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from memorycollector.integrations.base import IntegrationRecord
from memorycollector.integrations.mcp_client import McpToolClient
from memorycollector.local_env import load_local_env


GITHUB_PRIMARY_TOKEN_ENV = "GITHUB_PERSONAL_ACCESS_TOKEN"
GITHUB_TOKEN_ENV_KEYS = (GITHUB_PRIMARY_TOKEN_ENV, "GITHUB_TOKEN")


@dataclass(frozen=True)
class GitHubAuthResult:
    configured: bool
    authenticated: bool
    status: str
    detail: str
    token_env: str = GITHUB_PRIMARY_TOKEN_ENV
    account: dict[str, object] = field(default_factory=dict)
    scopes: tuple[str, ...] = ()


def probe_github_account_connection(
    *,
    environ: Mapping[str, str] | None = None,
    urlopen_runner: Callable[..., object] = urlopen,
    timeout_seconds: float = 10.0,
) -> GitHubAuthResult:
    if environ is None:
        load_local_env()
    env = environ if environ is not None else os.environ
    token_env, token = _github_token_from_environment(env)
    if not token:
        return GitHubAuthResult(
            configured=False,
            authenticated=False,
            status="not_configured",
            detail=f"No GitHub token configured. Set {GITHUB_PRIMARY_TOKEN_ENV}.",
            token_env=GITHUB_PRIMARY_TOKEN_ENV,
        )
    request = Request(
        "https://api.github.com/user",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "memorycollector/0.1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urlopen_runner(request, timeout=timeout_seconds) as response:
            raw_payload = response.read().decode("utf-8", errors="replace")
            payload = json.loads(raw_payload) if raw_payload else {}
            account = payload if isinstance(payload, dict) else {}
            login = str(account.get("login") or "")
            return GitHubAuthResult(
                configured=True,
                authenticated=True,
                status="authenticated",
                detail=f"Authenticated as {login}." if login else "GitHub token is valid.",
                token_env=token_env,
                account=account,
                scopes=_parse_scope_header(_header_value(response.headers, "X-OAuth-Scopes")),
            )
    except HTTPError as exc:
        return GitHubAuthResult(
            configured=True,
            authenticated=False,
            status="auth_error",
            detail=_github_http_error_detail(exc),
            token_env=token_env,
        )
    except URLError as exc:
        return GitHubAuthResult(
            configured=True,
            authenticated=False,
            status="auth_error",
            detail=f"GitHub auth check failed: {exc.reason or exc}",
            token_env=token_env,
        )
    except Exception as exc:
        return GitHubAuthResult(
            configured=True,
            authenticated=False,
            status="auth_error",
            detail=f"GitHub auth check failed: {exc}",
            token_env=token_env,
        )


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
        mcp_client: McpToolClient | None = None,
        account_probe: Callable[[], GitHubAuthResult] | None = None,
    ):
        self.repo_path = Path(repo_path or Path.cwd())
        self.command_runner = command_runner
        self.mcp_client = mcp_client
        self.account_probe = account_probe

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        root = self._git_stdout(["rev-parse", "--show-toplevel"]).strip()
        remote_url = self._git_stdout(["remote", "get-url", "origin"]).strip()
        log_text = self._git_stdout(["log", "-n", "5", "--pretty=format:%H%x09%s%x09%cI"])
        commits = _parse_commits(log_text)
        if self.mcp_client and getattr(self.mcp_client, "configured", False):
            return [self._collect_github_memory_summary(root=root, remote_url=remote_url, commits=commits, query=query)]
        if not root:
            return []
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
                    "source_type": "local_git",
                    "provenance": "git_log",
                    "mcp_ready": True,
                },
            )
        ]

    def _collect_github_memory_summary(
        self,
        *,
        root: str,
        remote_url: str,
        commits: list[dict[str, str]],
        query: str | None,
    ) -> IntegrationRecord:
        profile_payload, profile_error = self._call_mcp_tool("github.get_profile", {"query": query or ""})
        if not profile_error:
            return self._collect_native_github_memory_summary(
                root=root,
                remote_url=remote_url,
                commits=commits,
                query=query,
                profile_payload=profile_payload,
            )
        return self._collect_official_github_memory_summary(
            root=root,
            remote_url=remote_url,
            commits=commits,
            query=query,
        )

    def _collect_native_github_memory_summary(
        self,
        *,
        root: str,
        remote_url: str,
        commits: list[dict[str, str]],
        query: str | None,
        profile_payload: object,
    ) -> IntegrationRecord:
        profile = _as_dict(profile_payload)
        starred_repositories = _as_list(self._call_mcp_tool("github.list_starred_repositories", {"query": query or ""})[0])
        repositories = _as_list(self._call_mcp_tool("github.list_repositories", {"query": query or ""})[0])
        events = _as_list(self._call_mcp_tool("github.list_recent_events", {"query": query or ""})[0])
        issues = _as_list(self._call_mcp_tool("github.list_issues", {"query": query or ""})[0])
        pull_requests = _as_list(self._call_mcp_tool("github.list_pull_requests", {"query": query or ""})[0])
        frequency_by_repo = _commit_frequency_by_repo({root or "local": commits})
        created_at = commits[0]["committed_at"] if commits else datetime.now(timezone.utc).isoformat()
        profile_name = profile.get("login") or profile.get("name") or "GitHub user"
        text_lines = [
            f"GitHub profile: {profile_name}",
            f"Starred repositories: {len(starred_repositories)}",
            f"Repositories: {len(repositories)}",
            f"Recent events: {len(events)}",
            f"Issues: {len(issues)}",
            f"Pull requests: {len(pull_requests)}",
            f"Local repository: {root or 'none'}",
            f"Local recent commits: {len(commits)}",
        ]
        return IntegrationRecord(
            source_id=self.connector_id,
            record_id="github-memory-summary",
            title="GitHub memory summary",
            text="\n".join(text_lines),
            created_at=created_at,
            url=str(profile.get("url") or remote_url),
            metadata={
                "query": query or "",
                "profile": profile,
                "starred_repositories": starred_repositories,
                "repositories": repositories,
                "recent_events": events,
                "issues": issues,
                "pull_requests": pull_requests,
                "repo_path": root,
                "remote_url": remote_url,
                "starred_repository_count": len(starred_repositories),
                "repository_count": len(repositories),
                "event_count": len(events),
                "issue_count": len(issues),
                "pull_request_count": len(pull_requests),
                "local_commit_count": len(commits),
                "commit_counts_by_repo": {root or "local": len(commits)},
                "commit_frequency_by_repo": frequency_by_repo,
                "collection_kind": "github_memory_summary",
                "source_type": "github_mcp_and_local_git" if root else "github_mcp",
                "provenance": "github_mcp_and_git_log" if root else "github_mcp",
                "mcp_toolset": "memorycollector_native",
                "mcp_ready": True,
            },
        )

    def _collect_official_github_memory_summary(
        self,
        *,
        root: str,
        remote_url: str,
        commits: list[dict[str, str]],
        query: str | None,
    ) -> IntegrationRecord:
        repo_context = _parse_github_remote(remote_url)
        auth_result = self._probe_account_connection()
        authenticated_account = auth_result.account if auth_result.authenticated else {}
        account_hint = _resolve_account_hint(query=query, repo_context=repo_context, auth_result=auth_result)
        profile_items = _as_list(self._call_mcp_tool("search_users", {"q": account_hint, "per_page": 5})[0]) if account_hint else []
        profile = _pick_profile(profile_items, account_hint=account_hint, fallback=authenticated_account)
        account_login = str(profile.get("login") or account_hint or repo_context.get("owner") or "")

        repositories = _as_list(
            self._call_mcp_tool(
                "search_repositories",
                {"query": f"user:{account_login}", "perPage": 5},
            )[0]
        ) if account_login else []
        repository_samples = _repository_samples(repositories, repo_context=repo_context)
        remote_commit_samples: dict[str, list[dict[str, str]]] = {}
        for repository in repository_samples:
            full_name = str(repository.get("full_name") or "")
            owner, repo = _split_full_name(full_name)
            if not owner or not repo:
                continue
            payload, error = self._call_mcp_tool("list_commits", {"owner": owner, "repo": repo, "perPage": 5})
            if error:
                continue
            parsed_commits = _parse_remote_commits(_as_list(payload))
            if parsed_commits:
                remote_commit_samples[full_name] = parsed_commits

        issues_payload, issues_error = self._call_mcp_tool(
            "search_issues",
            {"q": f"author:{account_login} is:issue", "per_page": 10},
        ) if account_login else ([], "missing_account")
        pull_requests_payload, pull_requests_error = self._call_mcp_tool(
            "search_issues",
            {"q": f"author:{account_login} is:pr", "per_page": 10},
        ) if account_login else ([], "missing_account")
        issues = [] if issues_error else _as_list(issues_payload)
        pull_requests = [] if pull_requests_error else _as_list(pull_requests_payload)
        combined_commits = {root or "local": commits, **remote_commit_samples}
        frequency_by_repo = _commit_frequency_by_repo(combined_commits)
        created_at = commits[0]["committed_at"] if commits else _first_commit_timestamp(remote_commit_samples) or datetime.now(timezone.utc).isoformat()
        profile_name = profile.get("login") or profile.get("name") or account_login or "GitHub user"
        text_lines = [
            f"GitHub profile: {profile_name}",
            f"GitHub auth: {auth_result.detail}",
            "GitHub MCP toolset: official_github_server",
            "Starred repositories: unavailable from current MCP toolset",
            f"Repositories: {len(repositories)}",
            f"Issue activity: {len(issues)}",
            f"Pull request activity: {len(pull_requests)}",
            f"Remote commit samples: {sum(len(items) for items in remote_commit_samples.values())}",
            f"Local repository: {root or 'none'}",
            f"Local recent commits: {len(commits)}",
        ]
        return IntegrationRecord(
            source_id=self.connector_id,
            record_id="github-memory-summary",
            title="GitHub memory summary",
            text="\n".join(text_lines),
            created_at=created_at,
            url=str(profile.get("html_url") or profile.get("url") or remote_url),
            metadata={
                "query": query or "",
                "profile": profile,
                "starred_repositories": [],
                "repositories": repositories,
                "recent_events": [],
                "issues": issues,
                "pull_requests": pull_requests,
                "repo_path": root,
                "remote_url": remote_url,
                "account_hint": account_hint,
                "authenticated_account": authenticated_account,
                "auth_status": auth_result.status,
                "auth_detail": auth_result.detail,
                "auth_scopes": auth_result.scopes,
                "auth_token_env": auth_result.token_env,
                "starred_repository_count": 0,
                "starred_repository_status": "unsupported_by_toolset",
                "repository_count": len(repositories),
                "event_count": 0,
                "issue_count": len(issues),
                "pull_request_count": len(pull_requests),
                "local_commit_count": len(commits),
                "remote_commit_samples": remote_commit_samples,
                "commit_counts_by_repo": {repo_id: len(repo_commits) for repo_id, repo_commits in combined_commits.items()},
                "commit_frequency_by_repo": frequency_by_repo,
                "collection_kind": "github_memory_summary",
                "source_type": "github_mcp_and_local_git" if root else "github_mcp",
                "provenance": "github_official_mcp_and_git_log" if root else "github_official_mcp",
                "mcp_toolset": "official_github_server",
                "mcp_ready": True,
            },
        )

    def _call_mcp_tool(self, tool_name: str, arguments: dict) -> tuple[object, str | None]:
        if not self.mcp_client:
            return [], "MCP client not configured"
        try:
            return self.mcp_client.call_tool(tool_name, arguments), None
        except Exception as exc:
            return [], str(exc)

    def _probe_account_connection(self) -> GitHubAuthResult:
        if self.account_probe:
            return self.account_probe()
        return probe_github_account_connection()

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


def _as_list(payload: object) -> list[dict[str, object]]:
    if isinstance(payload, dict):
        for key in ("records", "items", "data", "repositories", "events", "issues", "pull_requests"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        return []
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return []


def _as_dict(payload: object) -> dict[str, object]:
    if isinstance(payload, dict):
        items = payload.get("items")
        if isinstance(items, list) and items and isinstance(items[0], dict):
            return items[0]
        return payload
    records = _as_list(payload)
    return records[0] if records else {}


def _commit_frequency_by_repo(commits_by_repo: dict[str, list[dict[str, str]]]) -> dict[str, dict[str, float | int]]:
    return {repo: _commit_frequency(commits) for repo, commits in commits_by_repo.items()}


def _commit_frequency(commits: Iterable[dict[str, str]]) -> dict[str, float | int]:
    timestamps = [_parse_datetime(commit.get("committed_at", "")) for commit in commits]
    valid_timestamps = [timestamp for timestamp in timestamps if timestamp is not None]
    if not valid_timestamps:
        return {"commit_count": 0, "active_days": 0, "commits_per_day": 0.0}
    first = min(valid_timestamps)
    last = max(valid_timestamps)
    active_days = max((last.date() - first.date()).days + 1, 1)
    return {
        "commit_count": len(valid_timestamps),
        "active_days": active_days,
        "commits_per_day": len(valid_timestamps) / active_days,
    }


def _parse_datetime(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _parse_github_remote(remote_url: str) -> dict[str, str]:
    patterns = [
        r"github\.com[:/](?P<owner>[^/]+)/(?P<repo>[^/.]+?)(?:\.git)?$",
    ]
    for pattern in patterns:
        match = re.search(pattern, remote_url)
        if match:
            return {"owner": match.group("owner"), "repo": match.group("repo")}
    return {}


def _resolve_account_hint(*, query: str | None, repo_context: dict[str, str], auth_result: GitHubAuthResult | None = None) -> str:
    explicit = os.environ.get("MEMORYCOLLECTOR_GITHUB_USERNAME", "").strip()
    if explicit:
        return explicit
    if query:
        user_match = re.search(r"(?:user|owner):(?P<login>[A-Za-z0-9-]+)", query)
        if user_match:
            return user_match.group("login")
    if auth_result and auth_result.authenticated:
        login = str(auth_result.account.get("login") or "").strip()
        if login:
            return login
    return repo_context.get("owner", "")


def _pick_profile(items: list[dict[str, object]], *, account_hint: str, fallback: dict[str, object] | None = None) -> dict[str, object]:
    for item in items:
        if str(item.get("login", "")).lower() == account_hint.lower():
            return item
    if items:
        return items[0]
    if fallback:
        fallback_login = str(fallback.get("login") or "")
        if not account_hint or fallback_login.lower() == account_hint.lower():
            return fallback
    return {}


def _repository_samples(repositories: list[dict[str, object]], *, repo_context: dict[str, str]) -> list[dict[str, object]]:
    samples: list[dict[str, object]] = []
    seen: set[str] = set()
    if repo_context.get("owner") and repo_context.get("repo"):
        full_name = f"{repo_context['owner']}/{repo_context['repo']}"
        samples.append({"full_name": full_name, "html_url": f"https://github.com/{full_name}"})
        seen.add(full_name)
    for repository in repositories:
        full_name = str(repository.get("full_name") or "")
        if not full_name or full_name in seen:
            continue
        samples.append(repository)
        seen.add(full_name)
    return samples[:5]


def _split_full_name(full_name: str) -> tuple[str, str]:
    owner, _, repo = full_name.partition("/")
    return owner, repo


def _parse_remote_commits(items: list[dict[str, object]]) -> list[dict[str, str]]:
    parsed: list[dict[str, str]] = []
    for item in items:
        commit = item.get("commit") if isinstance(item.get("commit"), dict) else {}
        author = commit.get("author") if isinstance(commit.get("author"), dict) else {}
        committed_at = str(author.get("date") or "")
        subject = str(commit.get("message") or "").splitlines()[0].strip()
        sha = str(item.get("sha") or "")
        if sha and subject and committed_at:
            parsed.append({"sha": sha, "subject": subject, "committed_at": committed_at})
    return parsed


def _first_commit_timestamp(commits_by_repo: dict[str, list[dict[str, str]]]) -> str | None:
    timestamps = [commit["committed_at"] for commits in commits_by_repo.values() for commit in commits if commit.get("committed_at")]
    return max(timestamps) if timestamps else None


def _github_token_from_environment(environ: Mapping[str, str]) -> tuple[str, str]:
    for env_key in GITHUB_TOKEN_ENV_KEYS:
        token = environ.get(env_key, "").strip()
        if token:
            return env_key, token
    return GITHUB_PRIMARY_TOKEN_ENV, ""


def _parse_scope_header(value: str) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(scope.strip() for scope in value.split(",") if scope.strip())


def _header_value(headers: object, key: str) -> str:
    if hasattr(headers, "get"):
        return str(headers.get(key, "") or "")
    return ""


def _github_http_error_detail(error: HTTPError) -> str:
    body = ""
    try:
        body = error.read().decode("utf-8", errors="replace")
    except Exception:
        body = ""
    try:
        payload = json.loads(body) if body else {}
    except json.JSONDecodeError:
        payload = {}
    message = payload.get("message") if isinstance(payload, dict) else ""
    if message:
        return f"GitHub auth check failed: HTTP {error.code} {message}"
    return f"GitHub auth check failed: HTTP {error.code}"