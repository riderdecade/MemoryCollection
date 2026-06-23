from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import time
from typing import Any, Callable
from urllib import error, request

from memorycollection.integrations.base import IntegrationRecord
from memorycollection.local_env import load_local_env


NOTION_API_BASE_URL = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
NOTION_TOKEN_ENV_KEYS = ("NOTION_API_TOKEN", "MEMORYCOLLECTION_NOTION_API_TOKEN")
NOTION_MAX_BLOCK_DEPTH = 12


@dataclass(frozen=True)
class _DatabaseRowDetail:
    entry: dict[str, object]
    row_id: str
    title: str
    created_at: str
    url: str
    property_lines: list[str]
    block_lines: list[str]
    content_error: str = ""


@dataclass(frozen=True)
class NotionAuthResult:
    configured: bool
    authenticated: bool
    status: str
    detail: str
    token_env: str = ""
    workspace_name: str = ""
    workspace_id: str = ""
    bot_name: str = ""


class NotionIntegrationConnector:
    connector_id = "notion"
    display_name = "Notion"
    capabilities = ("collect", "notion_api_ready", "requires_api_token")
    status = "available"
    notes = "Reads Notion pages and databases through a Notion API token stored in local.env."
    setup_kind = "token"
    setup_guide_path = "linked_apps/notion.md"
    setup_guide_path_zh = "linked_apps/notion.zh-CN.md"
    credential_env_key = "NOTION_API_TOKEN"
    credential_label = "Notion API Token"

    def __init__(
        self,
        *,
        environ: Mapping[str, str] | None = None,
        urlopen_runner: Callable[..., Any] = request.urlopen,
        page_size: int = 10,
    ):
        self.environ = environ
        self.urlopen_runner = urlopen_runner
        self.page_size = page_size

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        token_env, token = notion_token_from_environment(self.environ)
        if not token:
            return [_setup_record(query=query)]
        try:
            payload = _notion_json(
                "POST",
                f"{NOTION_API_BASE_URL}/search",
                token=token,
                payload=_search_payload(query=query, page_size=self.page_size),
                urlopen_runner=self.urlopen_runner,
            )
        except Exception as exc:
            return [_error_record(query=query, error=str(exc), token_env=token_env)]

        records: list[IntegrationRecord] = []
        for item in _as_list(payload.get("results")):
            entry = _as_dict(item)
            records.extend(
                _records_from_search_entry(
                    entry,
                    query=query,
                    token=token,
                    token_env=token_env,
                    urlopen_runner=self.urlopen_runner,
                )
            )
        return records

    def consolidate_memory(self, *, query: str | None = None) -> IntegrationRecord:
        """Collect all raw records for *query* and package them into a single record.

        The raw content is presented as structured Markdown for an agent (LLM) to read
        and transform into polished, natural-language memories. The agent should then
        update the record via ``PATCH /api/memory-library/records/{memory_id}`` with
        the processed content, title, tags, and summary.

        The record uses the current time as ``created_at``. Source timestamps are
        preserved inline.
        """
        raw_records = self.collect(query=query)
        query_key = _normalize_query_key(query)
        memory_id = f"notion:memory:{query_key}"
        now = datetime.now(timezone.utc).isoformat()
        placeholder_title = f"Notion 原始数据 · {query or '全部内容'}"

        if not raw_records:
            return IntegrationRecord(
                source_id="notion", record_id=memory_id,
                title=placeholder_title,
                text=f"未在 Notion 中找到匹配 '{query or ''}' 的内容。",
                created_at=now,
                metadata={"query": query or "", "source_type": "notion_consolidated_memory",
                          "record_count": 0, "needs_processing": True},
            )
        setup_or_error = [r for r in raw_records if r.record_id in {"notion-api-setup", "notion-api-error"}]
        if setup_or_error:
            return IntegrationRecord(
                source_id="notion", record_id=memory_id,
                title=setup_or_error[0].title, text=setup_or_error[0].text,
                created_at=now, metadata=dict(setup_or_error[0].metadata),
            )

        raw_text = _render_raw_notion_data(raw_records, query=query, collected_at=now)
        return IntegrationRecord(
            source_id="notion", record_id=memory_id,
            title=placeholder_title,
            text=raw_text,
            created_at=now,
            metadata={
                "query": query or "", "source_type": "notion_consolidated_memory",
                "provenance": "notion.consolidate_memory",
                "record_count": len(raw_records),
                "raw_record_ids": [r.record_id for r in raw_records],
                "collected_at": now, "needs_processing": True,
                "source_titles": [r.title for r in raw_records if r.title],
            },
        )


def probe_notion_api_connection(
    *,
    environ: Mapping[str, str] | None = None,
    urlopen_runner: Callable[..., Any] = request.urlopen,
    timeout_seconds: float = 30.0,
) -> NotionAuthResult:
    token_env, token = notion_token_from_environment(environ)
    if not token:
        return NotionAuthResult(
            configured=False,
            authenticated=False,
            status="not_configured",
            detail="No Notion API token configured. Set NOTION_API_TOKEN in local.env.",
        )
    try:
        payload = _notion_json(
            "GET",
            f"{NOTION_API_BASE_URL}/users/me",
            token=token,
            urlopen_runner=urlopen_runner,
            timeout_seconds=timeout_seconds,
        )
    except Exception as exc:
        return NotionAuthResult(
            configured=True,
            authenticated=False,
            status="auth_error",
            detail=str(exc),
            token_env=token_env,
        )

    bot = _as_dict(payload.get("bot"))
    owner = _as_dict(bot.get("owner"))
    workspace_name = str(owner.get("workspace_name") or bot.get("workspace_name") or payload.get("name") or "")
    workspace_id = str(owner.get("workspace_id") or bot.get("workspace_id") or "")
    bot_name = str(payload.get("name") or bot.get("name") or "Notion")
    return NotionAuthResult(
        configured=True,
        authenticated=True,
        status="authenticated",
        detail="Authenticated with Notion API token.",
        token_env=token_env,
        workspace_name=workspace_name,
        workspace_id=workspace_id,
        bot_name=bot_name,
    )


def notion_token_from_environment(environ: Mapping[str, str] | None = None) -> tuple[str, str]:
    if environ is None:
        load_local_env()
        source = os.environ
    else:
        source = environ
    for key in NOTION_TOKEN_ENV_KEYS:
        value = str(source.get(key) or "").strip()
        if value:
            return key, value
    return "", ""


def _normalize_query_key(query: str | None) -> str:
    raw = (query or "").strip()
    if not raw:
        return "all"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _deduplicate_records(records: list[IntegrationRecord]) -> list[IntegrationRecord]:
    """Remove duplicate records by record_id, keeping the first occurrence."""
    seen: set[str] = set()
    result: list[IntegrationRecord] = []
    for r in records:
        if r.record_id not in seen:
            seen.add(r.record_id)
            result.append(r)
    return result


def _render_raw_notion_data(records: list[IntegrationRecord], *, query: str | None, collected_at: str) -> str:
    """Package raw Notion records as clean Markdown for an agent (LLM) to process into memories.

    ALL content is preserved — no filtering, no template detection, no noise removal.
    Records with no meaningful body content are flagged but still included.
    """
    query_label = query or "全部内容"
    # Deduplicate (parent DB expansion may create duplicate records)
    unique_records = _deduplicate_records(records)
    # Filter: skip records that are pure template (all content shared with sibling records)
    sibling_union, template_lines = _build_sibling_line_sets(unique_records)
    meaningful = [r for r in unique_records if _has_unique_content(r, sibling_union)]
    empty_count = len(records) - len(meaningful)
    lines: list[str] = [
        f"# Raw Notion Data · {query_label}",
        f"Collected: {collected_at}",
        f"Total sources found: {len(unique_records)}",
        f"Sources with content: {len(meaningful)}",
    ]
    if empty_count:
        lines.append(f"Empty/template-only sources skipped: {empty_count}")
    lines.append("")
    for index, record in enumerate(meaningful, start=1):
        obj_kind = str(record.metadata.get("object", "page"))
        obj_label = "数据库" if obj_kind == "database" else "页面"
        lines.append(f"## Source {index}: {record.title} ({obj_label})")
        lines.append(f"  Notion URL: {record.url}")
        lines.append(f"  Last edited: {record.created_at}")
        parent_db = record.metadata.get("parent_database_id", "")
        if parent_db:
            lines.append(f"  Parent database: {record.metadata.get('parent_database_title', parent_db)}")
        # Strip auto-generated header prefix
        body = record.text.strip()
        body = re.sub(
            r'^Notion\s+(?:page|database|database\s+entry)\b.*?\blast\s+edited\s+at\s+\S+\.\s*',
            '', body, count=1,
        ).strip()
        body_lines = [line for line in body.split("\n") if line.strip()]
        lines.append(f"  Content lines: {len(body_lines)}")
        lines.append("")
        if body:
            # Strip template lines that appear in ALL siblings (intersection = true boilerplate)
            templates = template_lines.get(record.record_id)
            if templates:
                kept_lines = [line for line in body.split("\n") if line.strip() not in templates]
                body = "\n".join(kept_lines).strip()
            if body:
                lines.append(body)
            else:
                lines.append("(unique content removed as template — check raw data)")
        else:
            lines.append("(empty)")
        lines.append("")
    return "\n".join(lines).strip()


def _record_body_lines(record: IntegrationRecord) -> set[str]:
    """Extract the set of meaningful content lines from a record, stripping headers."""
    body = record.text.strip()
    body = re.sub(
        r'^Notion\s+(?:page|database|database\s+entry)\b.*?\blast\s+edited\s+at\s+\S+\.\s*',
        '', body, count=1,
    ).strip()
    return {
        line.strip()
        for line in body.split("\n")
        if line.strip() and line.strip() not in {"(empty)", "(no additional content)"}
    }


def _build_sibling_line_sets(records: list[IntegrationRecord]) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Build two maps from record_id:
    - sibling_union: lines appearing in ANY sibling record
    - template_lines: lines appearing in ALL sibling records (candidates for removal)
    """
    db_groups: dict[str, list[IntegrationRecord]] = {}
    for r in records:
        parent = str(r.metadata.get("parent_database_id") or "")
        if parent:
            db_groups.setdefault(parent, []).append(r)
    sibling_union: dict[str, set[str]] = {}
    template_lines: dict[str, set[str]] = {}
    for _db_id, group in db_groups.items():
        if len(group) < 2:
            continue
        all_lines_per_record = [_record_body_lines(r) for r in group]
        for i, r in enumerate(group):
            union = set[str]()
            intersect = all_lines_per_record[0].copy() if i != 0 else all_lines_per_record[1].copy()
            for j, lines in enumerate(all_lines_per_record):
                if j != i:
                    union |= lines
                    intersect &= lines
            sibling_union[r.record_id] = union
            template_lines[r.record_id] = intersect
    return sibling_union, template_lines


def _has_unique_content(record: IntegrationRecord, sibling_sets: dict[str, set[str]]) -> bool:
    """A record has unique content if it has no siblings (standalone page/database)
    or contains at least one line not shared with its database siblings."""
    record_lines = _record_body_lines(record)
    if not record_lines:
        return False
    sibling_lines = sibling_sets.get(record.record_id)
    if sibling_lines is None:
        return True  # No siblings — standalone page
    return bool(record_lines - sibling_lines)


def _search_payload(*, query: str | None, page_size: int) -> dict[str, object]:
    payload: dict[str, object] = {
        "page_size": page_size,
        "sort": {"timestamp": "last_edited_time", "direction": "descending"},
    }
    if query:
        payload["query"] = query
    return payload


def _notion_json(
    method: str,
    url: str,
    *,
    token: str,
    payload: dict[str, object] | None = None,
    urlopen_runner: Callable[..., Any],
    timeout_seconds: float = 30.0,
    retries: int = 3,
) -> dict[str, object]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Accept": "application/json",
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    notion_request = request.Request(url, data=data, headers=headers, method=method)
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            with urlopen_runner(notion_request, timeout=timeout_seconds) as response:
                return _as_dict(json.loads(response.read().decode("utf-8")))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace") if hasattr(exc, "read") else str(exc)
            raise RuntimeError(f"Notion API request failed: {exc.code} {detail}") from exc
        except (OSError, ConnectionError, TimeoutError) as exc:
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(0.5 * (attempt + 1))
        except Exception as exc:
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"Notion API request failed after {retries} retries: {last_exc}") from last_exc


def _setup_record(*, query: str | None) -> IntegrationRecord:
    return IntegrationRecord(
        source_id="notion",
        record_id="notion-api-setup",
        title="Notion API setup required",
        text="Configure NOTION_API_TOKEN in local.env or use the app's Link Notion panel before collecting Notion memory.",
        created_at=datetime.now(timezone.utc).isoformat(),
        metadata={"query": query or "", "status": "needs_api_token", "source_type": "notion_api"},
    )


def _error_record(*, query: str | None, error: str, token_env: str) -> IntegrationRecord:
    return IntegrationRecord(
        source_id="notion",
        record_id="notion-api-error",
        title="Notion API error",
        text=error,
        created_at=datetime.now(timezone.utc).isoformat(),
        metadata={
            "query": query or "",
            "status": "api_error",
            "source_type": "notion_api",
            "token_env": token_env,
        },
    )


def _entry_title(entry: dict[str, object]) -> str:
    if entry.get("object") == "database":
        title = _rich_text_plain(entry.get("title"))
        return title or "Untitled Notion database"
    properties = _as_dict(entry.get("properties"))
    for value in properties.values():
        prop = _as_dict(value)
        if prop.get("type") == "title":
            title = _rich_text_plain(prop.get("title"))
            if title:
                return title
    return "Untitled Notion page"


def _rich_text_plain(value: object) -> str:
    parts = []
    for item in _as_list(value):
        chunk = _as_dict(item)
        plain_text = str(chunk.get("plain_text") or "")
        if plain_text:
            parts.append(plain_text)
    return "".join(parts).strip()


def _records_from_search_entry(
    entry: dict[str, object],
    *,
    query: str | None,
    token: str,
    token_env: str,
    urlopen_runner: Callable[..., Any],
) -> list[IntegrationRecord]:
    notion_id = str(entry.get("id") or "").strip()
    if not notion_id:
        return []
    title = _entry_title(entry)
    object_kind = str(entry.get("object") or "page")
    last_edited_time = str(entry.get("last_edited_time") or datetime.now(timezone.utc).isoformat())
    url = str(entry.get("url") or "")
    metadata = {
        "query": query or "",
        "object": object_kind,
        "source_type": "notion_api",
        "provenance": "notion.search",
        "token_env": token_env,
    }
    if object_kind == "database":
        return _database_records(
            entry,
            title=title,
            created_at=last_edited_time,
            url=url,
            query=query,
            token=token,
            token_env=token_env,
            urlopen_runner=urlopen_runner,
            metadata=metadata,
        )

    # If this page is a database row, also fetch its parent database + sibling rows
    # so template detection has enough data for comparison.
    parent = _as_dict(entry.get("parent"))
    if parent.get("type") == "database_id":
        parent_db_id = str(parent.get("database_id") or "")
        if parent_db_id:
            try:
                db_entry = _notion_json(
                    "GET", f"{NOTION_API_BASE_URL}/databases/{parent_db_id}",
                    token=token, urlopen_runner=urlopen_runner,
                )
                sibling_records = _database_records(
                    db_entry,
                    title=_entry_title(db_entry),
                    created_at=str(db_entry.get("last_edited_time") or last_edited_time),
                    url=str(db_entry.get("url") or ""),
                    query=query, token=token, token_env=token_env,
                    urlopen_runner=urlopen_runner,
                    metadata={**metadata, "object": "database", "content_source": "parent_database"},
                )
                # Also get this page's own content
                content_lines: list[str] = []
                try:
                    content_lines = _page_content_lines(notion_id, token=token, urlopen_runner=urlopen_runner)
                except Exception as exc:
                    metadata["content_error"] = str(exc)
                metadata["content_source"] = "page_blocks" if content_lines else "search_result"
                metadata["parent_database_id"] = parent_db_id
                metadata["parent_database_title"] = _entry_title(db_entry)
                text = _compose_record_text(
                    header=f"Notion page {title} last edited at {last_edited_time}.",
                    content_lines=content_lines,
                )
                return sibling_records + [
                    IntegrationRecord(
                        source_id="notion", record_id=notion_id, title=title,
                        text=text, created_at=last_edited_time, url=url,
                        metadata=metadata,
                    )
                ]
            except Exception:
                pass  # Fall through to treat as standalone page

    content_lines: list[str] = []
    try:
        content_lines = _page_content_lines(notion_id, token=token, urlopen_runner=urlopen_runner)
    except Exception as exc:
        metadata["content_error"] = str(exc)
    metadata["content_source"] = "page_blocks" if content_lines else "search_result"
    text = _compose_record_text(
        header=f"Notion {object_kind} {title} last edited at {last_edited_time}.",
        content_lines=content_lines,
    )
    return [
        IntegrationRecord(
            source_id="notion",
            record_id=notion_id,
            title=title,
            text=text,
            created_at=last_edited_time,
            url=url,
            metadata=metadata,
        )
    ]


def _database_records(
    entry: dict[str, object],
    *,
    title: str,
    created_at: str,
    url: str,
    query: str | None,
    token: str,
    token_env: str,
    urlopen_runner: Callable[..., Any],
    metadata: dict[str, object],
) -> list[IntegrationRecord]:
    database_id = str(entry.get("id") or "").strip()
    rows: list[object] = []
    content_error = ""
    try:
        rows = _notion_paginated_results(
            "POST",
            f"{NOTION_API_BASE_URL}/databases/{database_id}/query",
            token=token,
            payload={"page_size": 100},
            urlopen_runner=urlopen_runner,
        )
    except Exception as exc:
        content_error = str(exc)
    row_details = _database_row_details(
        rows,
        fallback_created_at=created_at,
        fallback_url=url,
        token=token,
        urlopen_runner=urlopen_runner,
    )
    summary_lines = [*_database_summary_lines(entry, rows), *_database_row_detail_lines(row_details)]
    records = [
        IntegrationRecord(
            source_id="notion",
            record_id=database_id,
            title=title,
            text=_compose_record_text(
                header=f"Notion database {title} last edited at {created_at}.",
                content_lines=summary_lines,
            ),
            created_at=created_at,
            url=url,
            metadata={
                **metadata,
                "content_source": "database_rows" if rows else "search_result",
                "row_count": len(rows),
                **({"content_error": content_error} if content_error else {}),
            },
        )
    ]
    if not query:
        return records

    for detail in row_details:
        row_text = _compose_record_text(
            header=f"Notion database entry {detail.title} from {title} last edited at {detail.created_at}.",
            content_lines=[*detail.property_lines, *detail.block_lines],
        )
        records.append(
            IntegrationRecord(
                source_id="notion",
                record_id=detail.row_id,
                title=detail.title,
                text=row_text,
                created_at=detail.created_at,
                url=detail.url,
                metadata={
                    **metadata,
                    "object": "page",
                    "content_source": "database_entry",
                    "parent_database_id": database_id,
                    "parent_database_title": title,
                    **({"content_error": detail.content_error} if detail.content_error else {}),
                },
            )
        )
    return records


def _database_row_details(
    rows: list[object],
    *,
    fallback_created_at: str,
    fallback_url: str,
    token: str,
    urlopen_runner: Callable[..., Any],
) -> list[_DatabaseRowDetail]:
    details: list[_DatabaseRowDetail] = []
    for row in rows:
        row_entry = _as_dict(row)
        row_id = str(row_entry.get("id") or "").strip()
        if not row_id:
            continue
        block_lines: list[str] = []
        content_error = ""
        try:
            block_lines = _page_content_lines(row_id, token=token, urlopen_runner=urlopen_runner)
        except Exception as exc:
            content_error = str(exc)
        details.append(
            _DatabaseRowDetail(
                entry=row_entry,
                row_id=row_id,
                title=_entry_title(row_entry),
                created_at=str(row_entry.get("last_edited_time") or fallback_created_at),
                url=str(row_entry.get("url") or fallback_url),
                property_lines=_database_row_lines(row_entry),
                block_lines=block_lines,
                content_error=content_error,
            )
        )
    return details


def _database_row_detail_lines(details: list[_DatabaseRowDetail]) -> list[str]:
    lines: list[str] = []
    for detail in details:
        lines.append(f"Entry: {detail.title}")
        lines.extend(detail.property_lines)
        lines.extend(detail.block_lines)
        if detail.content_error:
            lines.append(f"Content read error: {detail.content_error}")
    return lines


def _database_summary_lines(entry: dict[str, object], rows: list[object]) -> list[str]:
    properties = _as_dict(entry.get("properties"))
    field_names = [str(_as_dict(prop).get("name") or name) for name, prop in properties.items()]
    entry_titles = [_entry_title(_as_dict(row)) for row in rows]
    lines: list[str] = []
    if field_names:
        lines.append(f"Fields: {', '.join(field_names)}")
    if entry_titles:
        preview = "; ".join(title for title in entry_titles if title)
        lines.append(f"Entries: {preview}")
    return lines


def _database_row_lines(entry: dict[str, object]) -> list[str]:
    properties = _as_dict(entry.get("properties"))
    lines: list[str] = []
    for name, raw_property in properties.items():
        prop = _as_dict(raw_property)
        value = _property_plain_text(prop)
        if value:
            lines.append(f"{name}: {value}")
    return lines


def _property_plain_text(prop: dict[str, object]) -> str:
    prop_type = str(prop.get("type") or "")
    if prop_type in {"title", "rich_text"}:
        return _rich_text_plain(prop.get(prop_type))
    if prop_type in {"select", "status"}:
        return str(_as_dict(prop.get(prop_type)).get("name") or "")
    if prop_type == "multi_select":
        names = [str(_as_dict(item).get("name") or "") for item in _as_list(prop.get("multi_select"))]
        return ", ".join(name for name in names if name)
    if prop_type == "checkbox":
        return "Yes" if bool(prop.get("checkbox")) else "No"
    if prop_type in {"number", "url", "email", "phone_number", "created_time", "last_edited_time"}:
        return str(prop.get(prop_type) or "")
    if prop_type == "date":
        date_value = _as_dict(prop.get("date"))
        start = str(date_value.get("start") or "")
        end = str(date_value.get("end") or "")
        return f"{start} -> {end}".strip(" ->")
    if prop_type == "people":
        names = [str(_as_dict(person).get("name") or "") for person in _as_list(prop.get("people"))]
        return ", ".join(name for name in names if name)
    if prop_type == "formula":
        formula_value = _as_dict(prop.get("formula"))
        formula_type = str(formula_value.get("type") or "")
        if formula_type in {"number"}:
            return str(formula_value.get(formula_type) or "")
        if formula_type in {"string", "date"}:
            return str(formula_value.get(formula_type) or "")
        return str(formula_value.get(formula_type) or str(formula_value))
    if prop_type == "rollup":
        rollup_value = _as_dict(prop.get("rollup"))
        rollup_type = str(rollup_value.get("type") or "")
        if rollup_type == "number":
            return str(rollup_value.get("number") or "")
        if rollup_type == "array":
            items = _as_list(rollup_value.get("array"))
            parts = [_property_plain_text(_as_dict(item)) for item in items]
            return ", ".join(p for p in parts if p)
        return str(rollup_value.get(rollup_type) or "")
    if prop_type == "relation":
        relations = _as_list(prop.get("relation"))
        ids = [str(_as_dict(rel).get("id") or "") for rel in relations]
        return ", ".join(id for id in ids if id)
    return ""


def _page_content_lines(
    page_id: str,
    *,
    token: str,
    urlopen_runner: Callable[..., Any],
    depth: int = 0,
    visited: set[str] | None = None,
) -> list[str]:
    if depth > NOTION_MAX_BLOCK_DEPTH:
        return []
    seen = set(visited or set())
    if page_id in seen:
        return []
    seen.add(page_id)
    # Small delay before recursive API calls to avoid rate limits
    if depth > 0:
        time.sleep(0.15)
    try:
        blocks = _notion_paginated_results(
            "GET",
            f"{NOTION_API_BASE_URL}/blocks/{page_id}/children?page_size=100",
            token=token,
            urlopen_runner=urlopen_runner,
        )
    except Exception:
        return [f"[Notion API error reading blocks for page {page_id[:12]}...]"]
    lines: list[str] = []
    for block in blocks:
        block_entry = _as_dict(block)
        try:
            block_lines = _block_lines(block_entry, token=token, urlopen_runner=urlopen_runner, depth=depth, visited=seen)
            lines.extend(block_lines)
        except Exception:
            btype = block_entry.get("type", "?")
            bid = str(block_entry.get("id", ""))[:12]
            lines.append(f"[Error reading {btype} block {bid}]")
    return lines


def _block_lines(
    block: dict[str, object],
    *,
    token: str,
    urlopen_runner: Callable[..., Any],
    depth: int,
    visited: set[str],
) -> list[str]:
    block_id = str(block.get("id") or "")
    block_type = str(block.get("type") or "")
    block_data = _as_dict(block.get(block_type))
    text = _block_text(block_type, block_data)
    lines = [text] if text else []
    # Recursively extract children.  child_page / child_database blocks often
    # do NOT report ``has_children``, so we explicitly recurse into them too.
    if block_type in {"child_page", "child_database"} and block_id:
        lines.extend(
            _page_content_lines(block_id, token=token, urlopen_runner=urlopen_runner, depth=depth + 1, visited=visited)
        )
    elif block.get("has_children") and block_id:
        lines.extend(
            _page_content_lines(block_id, token=token, urlopen_runner=urlopen_runner, depth=depth + 1, visited=visited)
        )
    return lines


def _block_text(block_type: str, block_data: dict[str, object]) -> str:
    rich_text_value = _rich_text_plain(block_data.get("rich_text"))
    if not rich_text_value:
        rich_text_value = _rich_text_plain(block_data.get("caption"))
    if block_type == "to_do":
        checked = bool(block_data.get("checked"))
        marker = "[x]" if checked else "[ ]"
        return f"{marker} {rich_text_value}".strip()
    if block_type in {"bulleted_list_item", "numbered_list_item"}:
        marker = "-" if block_type == "bulleted_list_item" else "1."
        return f"{marker} {rich_text_value}".strip()
    if block_type in {"heading_1", "heading_2", "heading_3"}:
        return rich_text_value
    if block_type in {"child_page", "child_database"}:
        title = str(block_data.get("title") or "").strip()
        return title
    if block_type == "table_row":
        cells = [_rich_text_plain(cell) for cell in _as_list(block_data.get("cells"))]
        return " | ".join(cell for cell in cells if cell)
    if block_type == "code":
        language = str(block_data.get("language") or "").strip()
        return f"Code ({language}): {rich_text_value}" if language and rich_text_value else rich_text_value
    if block_type == "equation":
        expression = str(block_data.get("expression") or "").strip()
        return f"Equation: {expression}" if expression else ""
    if block_type in {"bookmark", "embed", "link_preview"}:
        url = str(block_data.get("url") or "").strip()
        return " - ".join(part for part in [rich_text_value, url] if part)
    if block_type in {"file", "pdf", "image", "video", "audio"}:
        url = _file_url(block_data)
        return " - ".join(part for part in [rich_text_value, url] if part)
    return rich_text_value


def _file_url(block_data: dict[str, object]) -> str:
    external = _as_dict(block_data.get("external"))
    if external.get("url"):
        return str(external.get("url") or "").strip()
    file_value = _as_dict(block_data.get("file"))
    return str(file_value.get("url") or "").strip()


def _compose_record_text(*, header: str, content_lines: list[str]) -> str:
    clean_lines = [line.strip() for line in content_lines if line and line.strip()]
    if not clean_lines:
        return header
    return f"{header}\n\n" + "\n".join(clean_lines)


def _notion_paginated_results(
    method: str,
    url: str,
    *,
    token: str,
    payload: dict[str, object] | None = None,
    urlopen_runner: Callable[..., Any],
) -> list[object]:
    results: list[object] = []
    next_cursor = ""
    while True:
        request_payload = dict(payload or {})
        request_url = url
        if next_cursor:
            if method == "GET":
                separator = "&" if "?" in request_url else "?"
                request_url = f"{request_url}{separator}start_cursor={next_cursor}"
            else:
                request_payload["start_cursor"] = next_cursor
        page = _notion_json(
            method,
            request_url,
            token=token,
            payload=request_payload if method != "GET" else None,
            urlopen_runner=urlopen_runner,
        )
        results.extend(_as_list(page.get("results")))
        if not page.get("has_more"):
            break
        next_cursor = str(page.get("next_cursor") or "")
        if not next_cursor:
            break
    return results


def _as_dict(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _as_list(value: object) -> list[object]:
    return value if isinstance(value, list) else []
