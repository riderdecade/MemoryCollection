from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Callable
from urllib import error, parse, request

from memorycollection.integrations.base import IntegrationRecord
from memorycollection.local_env import load_local_env


GITHUB_API_BASE_URL = "https://api.github.com"
GITHUB_API_USER_URL = f"{GITHUB_API_BASE_URL}/user"
GITHUB_TOKEN_ENV_KEYS = ("GITHUB_PERSONAL_ACCESS_TOKEN", "GITHUB_TOKEN")


@dataclass(frozen=True)
class GitHubAuthResult:
    configured: bool
    authenticated: bool
    status: str
    detail: str
    token_env: str = ""
    account: dict[str, object] = field(default_factory=dict)
    scopes: tuple[str, ...] = ()


class GitHubIntegrationConnector:
    connector_id = "github"
    display_name = "GitHub"
    capabilities = ("collect", "local_git", "mcp_ready")
    status = "available"
    notes = "Reads local git metadata now; can be upgraded to a GitHub MCP server or API connector."
    setup_kind = "token"
    setup_guide_path = "linked_apps/github.md"
    setup_guide_path_zh = "linked_apps/github.zh-CN.md"
    credential_env_key = "GITHUB_PERSONAL_ACCESS_TOKEN"
    credential_label = "GitHub Personal Access Token"

    def __init__(
        self,
        repo_path: str | Path | None = None,
        *,
        command_runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
        environ: Mapping[str, str] | None = None,
        urlopen_runner: Callable[..., object] = request.urlopen,
        remote_result_limit: int = 3,
    ):
        self.repo_path = Path(repo_path or Path.cwd())
        self.command_runner = command_runner
        self.environ = environ
        self.urlopen_runner = urlopen_runner
        self.remote_result_limit = remote_result_limit

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        remote_records = self._collect_remote_repository_records(query=query)
        if remote_records:
            return remote_records
        root = self._git_stdout(["rev-parse", "--show-toplevel"]).strip()
        if not root:
            return []
        remote_url = self._git_stdout(["remote", "get-url", "origin"]).strip()
        # Deeper extraction: 10 commits + file tree
        log_text = self._git_stdout(["log", "-n", "10", "--pretty=format:%H%x09%s%x09%cI"])
        commits = _parse_commits(log_text)
        file_tree = self._git_stdout(["ls-tree", "-r", "--name-only", "HEAD"]).strip()
        text_lines = [
            f"Repository: {root}",
            f"Remote: {remote_url or 'none'}",
            "",
            f"Recent commits ({len(commits)}):",
        ]
        if commits:
            for commit in commits:
                text_lines.append(f"- {commit['sha'][:12]} {commit['subject']} ({commit['committed_at']})")
        else:
            text_lines.append("- No recent commits available from local git log.")
        if file_tree:
            files = file_tree.split("\n")
            text_lines.append("")
            text_lines.append(f"File tree ({len(files)} files):")
            # Show first 50 files to avoid bloat
            for f in files[:50]:
                text_lines.append(f"  {f}")
            if len(files) > 50:
                text_lines.append(f"  ... and {len(files) - 50} more files")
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
                    "file_count": len(files) if file_tree else 0,
                    "collection_kind": "local_git_summary",
                    "mcp_ready": True,
                },
            )
        ]

    def consolidate_memory(self, *, query: str | None = None) -> IntegrationRecord:
        """Collect all raw records for *query* and consolidate into a single polished memory record.

        The returned record uses the current time as ``created_at`` (the collection moment).
        Original commit / repository timestamps are embedded inline within the memory text.

        Different queries produce different ``record_id`` values so they never overwrite each other.
        """
        raw_records = self.collect(query=query)
        query_key = _normalize_github_query_key(query)
        memory_id = f"github:memory:{query_key}"
        now = datetime.now(timezone.utc).isoformat()
        query_label = query or "本地仓库"

        if not raw_records:
            return IntegrationRecord(
                source_id="github",
                record_id=memory_id,
                title=f"从 GitHub 提取的记忆 · {query_label}",
                text=f"未在 GitHub 或本地 git 中找到匹配 '{query_label}' 的内容。",
                created_at=now,
                metadata={
                    "query": query or "", "source_type": "github_consolidated_memory",
                    "record_count": 0, "tags": [], "summary": "",
                },
            )
        tags = _extract_github_tags(raw_records, query=query)
        summary = _generate_github_summary(raw_records, query=query)
        descriptive_title = _build_github_title(raw_records, query=query)
        memory_text = _render_github_consolidated_memory(
            raw_records, query=query, collected_at=now,
            title=descriptive_title, tags=tags, summary=summary,
        )
        return IntegrationRecord(
            source_id="github",
            record_id=memory_id,
            title=descriptive_title,
            text=memory_text,
            created_at=now,
            metadata={
                "query": query or "",
                "source_type": "github_consolidated_memory",
                "provenance": "github.consolidate_memory",
                "record_count": len(raw_records),
                "raw_record_ids": [r.record_id for r in raw_records],
                "collected_at": now,
                "tags": tags,
                "summary": summary,
                "source_titles": [r.title for r in raw_records],
            },
        )

    def _collect_remote_repository_records(self, *, query: str | None) -> list[IntegrationRecord]:
        normalized_query = str(query or "").strip()
        if not normalized_query or normalized_query.lower() in {"memory", "repo", "repository", "github"}:
            return []
        token_env, token = _github_token_from_environment(self.environ)
        owner_hint = _github_authenticated_login(token, urlopen_runner=self.urlopen_runner) if token else ""
        try:
            repositories = _github_search_repositories(
                normalized_query,
                token=token,
                owner_hint=owner_hint,
                limit=self.remote_result_limit,
                urlopen_runner=self.urlopen_runner,
            )
        except Exception:
            return []
        return [
            _github_repository_record(
                repository,
                query=normalized_query,
                token=token,
                token_env=token_env,
                urlopen_runner=self.urlopen_runner,
            )
            for repository in repositories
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


def _normalize_github_query_key(query: str | None) -> str:
    raw = (query or "").strip()
    if not raw:
        return "local"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _build_github_title(records: list[IntegrationRecord], *, query: str | None) -> str:
    query_label = query or "本地仓库"
    if not records:
        return f"从 GitHub 提取的记忆 · {query_label}"
    titles = [r.title for r in records if r.title]
    primary = titles[0] if titles else query_label
    if len(titles) <= 1:
        return f"{primary} · GitHub 记忆"
    return f"{primary} 等 {len(titles)} 个仓库 · GitHub 记忆 · {query_label}"


def _extract_github_tags(records: list[IntegrationRecord], *, query: str | None) -> list[str]:
    tags: list[str] = []
    seen: set[str] = set()
    if query and query.strip():
        tags.append(query.strip())
        seen.add(query.strip().lower())
    for record in records:
        title = record.title.strip()
        if title and title.lower() not in seen:
            tags.append(title)
            seen.add(title.lower())
        body = record.text
        for line in body.split("\n"):
            stripped = line.strip()
            if stripped.startswith("Language:") and ":" in stripped:
                lang = stripped.split(":", 1)[1].strip()
                if lang and lang.lower() != "unknown" and lang.lower() not in seen:
                    tags.append(lang)
                    seen.add(lang.lower())
    if any("local_git_summary" in str(r.metadata.get("collection_kind", "")) for r in records):
        tags.append("local-git")
    tags.append("github")
    return tags[:12]


def _generate_github_summary(records: list[IntegrationRecord], *, query: str | None) -> str:
    query_label = query or "本地仓库"
    if not records:
        return f"未在 GitHub 或本地 git 中找到与「{query_label}」相关的仓库。"
    titles = [r.title for r in records if r.title]
    name_list = "、".join(titles[:3])
    if len(titles) > 3:
        name_list += f" 等 {len(titles)} 个仓库"
    total_commits = sum(
        len(r.metadata.get("commits", [])) if isinstance(r.metadata.get("commits"), list) else 0
        for r in records
    )
    commit_info = f"，共关联 {total_commits} 条近期提交记录" if total_commits else ""
    return f"从 {name_list} 中提取了 {len(records)} 个仓库的信息（查询: {query_label}）{commit_info}。"


def _render_github_consolidated_memory(
    records: list[IntegrationRecord],
    *,
    query: str | None,
    collected_at: str,
    title: str = "",
    tags: list[str] | None = None,
    summary: str = "",
) -> str:
    query_label = query or "本地仓库"
    tag_list = tags or []
    lines: list[str] = []

    lines.append(f"# {title}" if title else f"# 从 GitHub 提取的记忆 · {query_label}")
    lines.append("")
    if summary:
        lines.append(f"> {summary}")
        lines.append("")

    local_time = _format_github_timestamp_local(collected_at)
    lines.append("| 属性 | 值 |")
    lines.append("|------|-----|")
    lines.append(f"| 采集时间 | {local_time} |")
    lines.append("| 来源 | GitHub (API + 本地 git) |")
    lines.append(f"| 仓库数 | {len(records)} 个 |")
    lines.append(f"| 查询关键词 | {query_label} |")
    if tag_list:
        lines.append(f"| 标签 | {', '.join(tag_list[:8])} |")
    lines.append("")

    for index, record in enumerate(records, start=1):
        lines.append(f"## {index}. {record.title}")
        lines.append("")
        if record.url:
            lines.append(f"- **链接**: {record.url}")
        lines.append(f"- **最后更新**: {_format_github_timestamp_local(record.created_at)}")
        lines.append("")

        body = record.text.strip()
        if body:
            for paragraph in body.split("\n"):
                stripped = paragraph.strip()
                if stripped:
                    lines.append(stripped)
        else:
            lines.append("_(内容为空)_")
        lines.append("")

    return "\n".join(lines).strip()


def _format_github_timestamp_local(iso_string: str) -> str:
    if not iso_string:
        return "(unknown)"
    try:
        dt = datetime.fromisoformat(iso_string.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except (ValueError, TypeError):
        return iso_string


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


def _github_token_from_environment(environ: Mapping[str, str] | None = None) -> tuple[str, str]:
    if environ is None:
        load_local_env()
        source = os.environ
    else:
        source = environ
    for key in GITHUB_TOKEN_ENV_KEYS:
        token = str(source.get(key) or "").strip()
        if token:
            return key, token
    return "", ""


def _github_search_repositories(
    query: str,
    *,
    token: str,
    owner_hint: str = "",
    limit: int,
    urlopen_runner: Callable[..., object],
) -> list[dict[str, object]]:
    search_queries = []
    if owner_hint:
        search_queries.append(f"{query} user:{owner_hint} in:name,description,readme")
    search_queries.append(f"{query} in:name,description,readme")
    normalized_query = query.lower()
    for search_query in search_queries:
        encoded_query = parse.quote_plus(search_query)
        payload = _github_json(
            f"{GITHUB_API_BASE_URL}/search/repositories?q={encoded_query}&per_page={limit}",
            token=token,
            urlopen_runner=urlopen_runner,
        )
        items = payload.get("items") if isinstance(payload, dict) else []
        if not isinstance(items, list):
            continue
        repositories = [item for item in items if isinstance(item, dict)]
        matching = [repo for repo in repositories if _repository_matches_query(repo, normalized_query)]
        selected = matching or repositories
        if selected:
            return selected[:limit]
    return []


def _github_authenticated_login(token: str, *, urlopen_runner: Callable[..., object]) -> str:
    try:
        payload = _github_json(GITHUB_API_USER_URL, token=token, urlopen_runner=urlopen_runner)
    except Exception:
        return ""
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("login") or "").strip()


def _repository_matches_query(repository: dict[str, object], normalized_query: str) -> bool:
    haystack = " ".join(
        str(repository.get(key) or "") for key in ("name", "full_name", "description", "html_url")
    ).lower()
    return normalized_query in haystack


def _github_repository_record(
    repository: dict[str, object],
    *,
    query: str,
    token: str,
    token_env: str,
    urlopen_runner: Callable[..., object],
) -> IntegrationRecord:
    full_name = str(repository.get("full_name") or repository.get("name") or "GitHub repository")
    owner, repo = _split_full_name(full_name)
    readme_text = _github_repository_readme(owner, repo, token=token, urlopen_runner=urlopen_runner) if owner and repo else ""
    commits = _github_repository_commits(owner, repo, token=token, urlopen_runner=urlopen_runner) if owner and repo else []
    default_branch = str(repository.get("default_branch") or "main")
    file_tree = _github_repository_file_tree(owner, repo, branch=default_branch, token=token, urlopen_runner=urlopen_runner) if owner and repo else []
    updated_at = str(repository.get("updated_at") or datetime.now(timezone.utc).isoformat())
    text_lines = [
        f"Repository: {full_name}",
        f"URL: {repository.get('html_url') or ''}",
        f"Description: {repository.get('description') or ''}",
        f"Language: {repository.get('language') or 'unknown'}",
        f"Stars: {repository.get('stargazers_count') or 0}",
        f"Forks: {repository.get('forks_count') or 0}",
        f"Updated: {updated_at}",
    ]
    if commits:
        text_lines.append(f"Recent commits ({len(commits)}):")
        for commit in commits:
            text_lines.append(f"- {commit['sha'][:12]} {commit['subject']} ({commit['committed_at']})")
    if file_tree:
        text_lines.append("")
        text_lines.append(f"File tree ({len(file_tree)} files):")
        for f in file_tree[:50]:
            text_lines.append(f"  {f}")
        if len(file_tree) > 50:
            text_lines.append(f"  ... and {len(file_tree) - 50} more files")
    if readme_text:
        text_lines.extend(["", "README:", _truncate_text(readme_text, 12000)])
    return IntegrationRecord(
        source_id="github",
        record_id=f"repo:{full_name}",
        title=full_name,
        text="\n".join(str(line) for line in text_lines if line is not None),
        created_at=updated_at,
        url=str(repository.get("html_url") or ""),
        metadata={
            "query": query,
            "repository": repository,
            "readme_chars": len(readme_text),
            "commit_count": len(commits),
            "commits": commits,
            "token_env": token_env,
            "collection_kind": "github_repository_memory",
            "source_type": "github_api",
            "provenance": "github_api_repository_search",
        },
    )


def _github_repository_readme(
    owner: str,
    repo: str,
    *,
    token: str,
    urlopen_runner: Callable[..., object],
) -> str:
    try:
        payload = _github_json(
            f"{GITHUB_API_BASE_URL}/repos/{parse.quote(owner)}/{parse.quote(repo)}/readme",
            token=token,
            urlopen_runner=urlopen_runner,
        )
    except Exception:
        return ""
    if not isinstance(payload, dict):
        return ""
    content = str(payload.get("content") or "")
    if str(payload.get("encoding") or "").lower() == "base64" and content:
        try:
            return base64.b64decode(content, validate=False).decode("utf-8", errors="replace").strip()
        except Exception:
            return ""
    return content.strip()


def _github_repository_file_tree(
    owner: str,
    repo: str,
    *,
    branch: str,
    token: str,
    urlopen_runner: Callable[..., object],
) -> list[str]:
    """Fetch the recursive file tree for a repository via GitHub API."""
    try:
        payload = _github_json(
            f"{GITHUB_API_BASE_URL}/repos/{parse.quote(owner)}/{parse.quote(repo)}/git/trees/{parse.quote(branch)}?recursive=1",
            token=token,
            urlopen_runner=urlopen_runner,
        )
    except Exception:
        return []
    if not isinstance(payload, dict):
        return []
    tree = payload.get("tree")
    if not isinstance(tree, list):
        return []
    return [str(item.get("path") or "") for item in tree if isinstance(item, dict) and item.get("path")]


def _github_repository_commits(
    owner: str,
    repo: str,
    *,
    token: str,
    urlopen_runner: Callable[..., object],
) -> list[dict[str, str]]:
    try:
        payload = _github_json(
            f"{GITHUB_API_BASE_URL}/repos/{parse.quote(owner)}/{parse.quote(repo)}/commits?per_page=5",
            token=token,
            urlopen_runner=urlopen_runner,
        )
    except Exception:
        return []
    if not isinstance(payload, list):
        return []
    commits: list[dict[str, str]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        commit = item.get("commit") if isinstance(item.get("commit"), dict) else {}
        author = commit.get("author") if isinstance(commit.get("author"), dict) else {}
        sha = str(item.get("sha") or "")
        subject = str(commit.get("message") or "").splitlines()[0].strip()
        committed_at = str(author.get("date") or "")
        if sha and subject and committed_at:
            commits.append({"sha": sha, "subject": subject, "committed_at": committed_at})
    return commits


def _github_json(url: str, *, token: str, urlopen_runner: Callable[..., object]) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "MemoryCollection",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    github_request = request.Request(url, headers=headers)
    with urlopen_runner(github_request, timeout=20) as response:
        raw_payload = response.read().decode("utf-8", errors="replace")
    return json.loads(raw_payload) if raw_payload else {}


def _split_full_name(full_name: str) -> tuple[str, str]:
    owner, _, repo = full_name.partition("/")
    return owner, repo


def _truncate_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit].rstrip()}\n...[truncated]"


def probe_github_account_connection(
    *,
    environ: Mapping[str, str] | None = None,
    urlopen_runner: Callable[..., object] = request.urlopen,
    timeout_seconds: float = 20.0,
) -> GitHubAuthResult:
    token_env, token = _github_token_from_environment(environ)
    if not token:
        return GitHubAuthResult(
            configured=False,
            authenticated=False,
            status="not_configured",
            detail="No GitHub personal access token configured.",
            token_env="GITHUB_PERSONAL_ACCESS_TOKEN",
        )
    github_request = request.Request(
        GITHUB_API_USER_URL,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "MemoryCollection",
        },
    )
    try:
        with urlopen_runner(github_request, timeout=timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
            raw_scopes = str(response.headers.get("X-OAuth-Scopes") or "")
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace") if hasattr(exc, "read") else str(exc)
        return GitHubAuthResult(
            configured=True,
            authenticated=False,
            status="auth_error",
            detail=f"GitHub API request failed: {exc.code} {detail}",
            token_env=token_env,
        )
    except (OSError, error.URLError) as exc:
        return GitHubAuthResult(
            configured=True,
            authenticated=False,
            status="auth_error",
            detail=f"GitHub API request failed: {exc}",
            token_env=token_env,
        )
    scopes = tuple(scope.strip() for scope in raw_scopes.split(",") if scope.strip())
    return GitHubAuthResult(
        configured=True,
        authenticated=True,
        status="authenticated",
        detail=f"Authenticated as {payload.get('login') or 'GitHub user' }.",
        token_env=token_env,
        account=payload if isinstance(payload, dict) else {},
        scopes=scopes,
    )
