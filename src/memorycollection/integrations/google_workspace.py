from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import os
from typing import Any, Protocol
from urllib import error, parse, request

from memorycollection.integrations.app_mcp import AppMcpIntegrationConnector
from memorycollection.integrations.app_profiles import APP_MEMORY_PROFILES
from memorycollection.integrations.base import IntegrationRecord
from memorycollection.integrations.mcp_client import McpToolClient
from memorycollection.local_env import load_local_env


GMAIL_PROFILE_URL = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
GMAIL_MESSAGES_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
CALENDAR_LIST_URL = "https://www.googleapis.com/calendar/v3/users/me/calendarList"
CALENDAR_PRIMARY_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"

DEFAULT_GMAIL_QUERY = "newer_than:90d -in:spam -in:trash"
DEFAULT_GMAIL_MAX_RESULTS = 10
DEFAULT_CALENDAR_PAST_DAYS = 30
DEFAULT_CALENDAR_FUTURE_DAYS = 90
DEFAULT_CALENDAR_MAX_RESULTS = 25


class GoogleApiClient(Protocol):
    configured: bool
    setup_detail: str

    def get_json(self, url: str, params: dict[str, object] | None = None) -> object:
        ...


@dataclass(frozen=True)
class GoogleWorkspaceCredentials:
    access_token: str = ""
    refresh_token: str = ""
    client_id: str = ""
    client_secret: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.access_token or (self.refresh_token and self.client_id and self.client_secret))

    @property
    def missing_fields(self) -> tuple[str, ...]:
        if self.access_token:
            return ()
        missing = []
        if not self.client_id:
            missing.append("MEMORYCOLLECTION_GOOGLE_CLIENT_ID")
        if not self.client_secret:
            missing.append("MEMORYCOLLECTION_GOOGLE_CLIENT_SECRET")
        if not self.refresh_token:
            missing.append("MEMORYCOLLECTION_GOOGLE_REFRESH_TOKEN")
        return tuple(missing)


class GoogleWorkspaceApiClient:
    def __init__(
        self,
        credentials: GoogleWorkspaceCredentials,
        *,
        timeout: float = 20,
        urlopen_runner=request.urlopen,
    ):
        self.credentials = credentials
        self.timeout = timeout
        self.urlopen_runner = urlopen_runner
        self._access_token = credentials.access_token

    @property
    def configured(self) -> bool:
        return self.credentials.configured

    @property
    def setup_detail(self) -> str:
        if self.configured:
            return "Google OAuth credentials are configured."
        return "Missing Google OAuth configuration: " + ", ".join(self.credentials.missing_fields)

    def get_json(self, url: str, params: dict[str, object] | None = None) -> object:
        if not self.configured:
            raise RuntimeError(self.setup_detail)
        return self._request_json("GET", url, params=params)

    def _request_json(self, method: str, url: str, *, params: dict[str, object] | None = None, data: bytes | None = None) -> object:
        target_url = _with_query(url, params)
        token = self._token()
        api_request = request.Request(
            target_url,
            data=data,
            method=method,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        try:
            with self.urlopen_runner(api_request, timeout=self.timeout) as response:
                payload = response.read().decode("utf-8")
        except error.HTTPError as exc:
            raise RuntimeError(_http_error_message(exc, "Google API request failed")) from exc
        except error.URLError as exc:
            raise RuntimeError(f"Google API request failed: {exc.reason}") from exc
        return json.loads(payload) if payload else {}

    def _token(self) -> str:
        if self._access_token:
            return self._access_token
        self._access_token = self._refresh_access_token()
        return self._access_token

    def _refresh_access_token(self) -> str:
        credentials = self.credentials
        if not (credentials.refresh_token and credentials.client_id and credentials.client_secret):
            raise RuntimeError(self.setup_detail)
        body = parse.urlencode(
            {
                "client_id": credentials.client_id,
                "client_secret": credentials.client_secret,
                "refresh_token": credentials.refresh_token,
                "grant_type": "refresh_token",
            }
        ).encode("utf-8")
        token_request = request.Request(
            GOOGLE_TOKEN_URL,
            data=body,
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        )
        try:
            with self.urlopen_runner(token_request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            raise RuntimeError(_http_error_message(exc, "Google OAuth refresh failed")) from exc
        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not token:
            raise RuntimeError("Google OAuth refresh did not return an access token.")
        return str(token)


@dataclass
class GmailGoogleWorkspaceConnector:
    api_client: GoogleApiClient | None = None
    mcp_client: McpToolClient | None = None
    connector_id: str = "gmail"
    display_name: str = "Gmail"
    capabilities: tuple[str, ...] = ("collect", "google_api_ready", "mcp_ready", "requires_google_oauth")
    status: str = "google_api_ready"

    @property
    def notes(self) -> str:
        return "Reads Gmail account profile and message metadata through Google OAuth/API, with MCP fallback when configured."

    @property
    def durable_memory_fields(self) -> tuple[str, ...]:
        return APP_MEMORY_PROFILES[self.connector_id].durable_memory_fields

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        mcp_records = _collect_mcp_fallback(self.connector_id, self.mcp_client, query=query)
        if mcp_records is not None:
            return mcp_records
        client = self.api_client or google_api_client_from_environment(self.connector_id)
        if getattr(client, "configured", False):
            try:
                return self._collect_api(client, query=query)
            except Exception as exc:
                return [self._error_record(query=query, error=str(exc))]
        return [self._setup_record(query=query, detail=getattr(client, "setup_detail", "Google OAuth is not configured."))]

    def _collect_api(self, client: GoogleApiClient, *, query: str | None) -> list[IntegrationRecord]:
        collected_at = _now()
        profile = _as_dict(client.get_json(GMAIL_PROFILE_URL))
        list_query = query or DEFAULT_GMAIL_QUERY
        message_list = _as_dict(
            client.get_json(
                GMAIL_MESSAGES_URL,
                {"maxResults": DEFAULT_GMAIL_MAX_RESULTS, "q": list_query},
            )
        )
        records = [_gmail_profile_record(profile, query=query, collected_at=collected_at)]
        for item in _as_list(message_list.get("messages")):
            message_id = str(_as_dict(item).get("id") or "")
            if not message_id:
                continue
            message = _as_dict(
                client.get_json(
                    f"{GMAIL_MESSAGES_URL}/{parse.quote(message_id, safe='')}",
                    {"format": "metadata", "metadataHeaders": ["From", "To", "Cc", "Subject", "Date"]},
                )
            )
            records.append(_gmail_message_record(message, query=query, collected_at=collected_at))
        return records

    def _setup_record(self, *, query: str | None, detail: str) -> IntegrationRecord:
        return _setup_record(
            source_id=self.connector_id,
            display_name=self.display_name,
            record_id="gmail-google-workspace-setup",
            text=(
                "Configure Google OAuth for Gmail API read access. Set either MEMORYCOLLECTION_GOOGLE_ACCESS_TOKEN "
                "or MEMORYCOLLECTION_GOOGLE_CLIENT_ID, MEMORYCOLLECTION_GOOGLE_CLIENT_SECRET, and "
                "MEMORYCOLLECTION_GOOGLE_REFRESH_TOKEN in local.env. Required scope for durable extraction: "
                "https://www.googleapis.com/auth/gmail.readonly. "
                f"{detail}"
            ),
            query=query,
            durable_memory_fields=self.durable_memory_fields,
        )

    def _error_record(self, *, query: str | None, error: str) -> IntegrationRecord:
        return _error_record(self.connector_id, self.display_name, "gmail-google-workspace-error", query=query, error=error)


@dataclass
class GoogleCalendarWorkspaceConnector:
    api_client: GoogleApiClient | None = None
    mcp_client: McpToolClient | None = None
    connector_id: str = "google_calendar"
    display_name: str = "Google Calendar"
    capabilities: tuple[str, ...] = ("collect", "google_api_ready", "mcp_ready", "requires_google_oauth")
    status: str = "google_api_ready"

    @property
    def notes(self) -> str:
        return "Reads calendar lists and events through Google OAuth/API, with MCP fallback when configured."

    @property
    def durable_memory_fields(self) -> tuple[str, ...]:
        return APP_MEMORY_PROFILES[self.connector_id].durable_memory_fields

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        mcp_records = _collect_mcp_fallback(self.connector_id, self.mcp_client, query=query)
        if mcp_records is not None:
            return mcp_records
        client = self.api_client or google_api_client_from_environment(self.connector_id)
        if getattr(client, "configured", False):
            try:
                return self._collect_api(client, query=query)
            except Exception as exc:
                return [self._error_record(query=query, error=str(exc))]
        return [self._setup_record(query=query, detail=getattr(client, "setup_detail", "Google OAuth is not configured."))]

    def _collect_api(self, client: GoogleApiClient, *, query: str | None) -> list[IntegrationRecord]:
        collected_at = _now()
        calendar_list = _as_dict(client.get_json(CALENDAR_LIST_URL, {"maxResults": 100}))
        params = _calendar_event_params(query=query)
        events = _as_dict(client.get_json(CALENDAR_PRIMARY_EVENTS_URL, params))
        records = [_calendar_list_record(calendar_list, query=query, collected_at=collected_at)]
        for item in _as_list(events.get("items")):
            event = _as_dict(item)
            if not event.get("id"):
                continue
            records.append(_calendar_event_record(event, query=query, collected_at=collected_at))
        return records

    def _setup_record(self, *, query: str | None, detail: str) -> IntegrationRecord:
        return _setup_record(
            source_id=self.connector_id,
            display_name=self.display_name,
            record_id="google-calendar-google-workspace-setup",
            text=(
                "Configure Google OAuth for Google Calendar API read access. Set either MEMORYCOLLECTION_GOOGLE_ACCESS_TOKEN "
                "or MEMORYCOLLECTION_GOOGLE_CLIENT_ID, MEMORYCOLLECTION_GOOGLE_CLIENT_SECRET, and "
                "MEMORYCOLLECTION_GOOGLE_REFRESH_TOKEN in local.env. Required scopes for durable extraction: "
                "https://www.googleapis.com/auth/calendar.calendarlist.readonly and "
                "https://www.googleapis.com/auth/calendar.events.readonly. "
                f"{detail}"
            ),
            query=query,
            durable_memory_fields=self.durable_memory_fields,
        )

    def _error_record(self, *, query: str | None, error: str) -> IntegrationRecord:
        return _error_record(self.connector_id, self.display_name, "google-calendar-google-workspace-error", query=query, error=error)


def google_api_client_from_environment(connector_id: str) -> GoogleWorkspaceApiClient:
    load_local_env()
    return GoogleWorkspaceApiClient(_credentials_from_environment(connector_id, os.environ))


def _credentials_from_environment(connector_id: str, environ: os._Environ[str]) -> GoogleWorkspaceCredentials:
    connector_prefix = f"MEMORYCOLLECTION_{connector_id.upper()}_"
    google_prefix = "MEMORYCOLLECTION_GOOGLE_"

    def read(name: str) -> str:
        return environ.get(connector_prefix + name) or environ.get(google_prefix + name) or ""

    return GoogleWorkspaceCredentials(
        access_token=read("ACCESS_TOKEN"),
        refresh_token=read("REFRESH_TOKEN"),
        client_id=read("CLIENT_ID"),
        client_secret=read("CLIENT_SECRET"),
    )


def _collect_mcp_fallback(connector_id: str, mcp_client: McpToolClient | None, *, query: str | None) -> list[IntegrationRecord] | None:
    if not mcp_client or not getattr(mcp_client, "configured", False):
        return None
    return AppMcpIntegrationConnector(APP_MEMORY_PROFILES[connector_id], mcp_client=mcp_client).collect(query=query)


def _gmail_profile_record(profile: dict[str, object], *, query: str | None, collected_at: str) -> IntegrationRecord:
    email = str(profile.get("emailAddress") or "unknown account")
    messages_total = profile.get("messagesTotal", "unknown")
    threads_total = profile.get("threadsTotal", "unknown")
    text = f"Gmail account {email}: {messages_total} messages across {threads_total} threads."
    return IntegrationRecord(
        source_id="gmail",
        record_id="gmail-profile",
        title=f"Gmail account {email}",
        text=text,
        created_at=collected_at,
        metadata={
            "query": query or "",
            "collection_kind": "google_workspace_profile",
            "source_type": "google_api",
            "provenance": "gmail.users.getProfile",
            "collected_at": collected_at,
            "profile": profile,
        },
    )


def _gmail_message_record(message: dict[str, object], *, query: str | None, collected_at: str) -> IntegrationRecord:
    headers = _headers_by_name(message)
    subject = headers.get("subject") or "Gmail message"
    sender = headers.get("from", "")
    recipients = ", ".join(part for part in [headers.get("to", ""), headers.get("cc", "")] if part)
    date = headers.get("date", _internal_date_to_iso(message.get("internalDate")) or collected_at)
    snippet = str(message.get("snippet") or "")
    text_parts = [f"Subject: {subject}"]
    if sender:
        text_parts.append(f"From: {sender}")
    if recipients:
        text_parts.append(f"To/Cc: {recipients}")
    if date:
        text_parts.append(f"Date: {date}")
    if snippet:
        text_parts.append(f"Snippet: {snippet}")
    return IntegrationRecord(
        source_id="gmail",
        record_id=str(message.get("id") or "gmail-message"),
        title=subject,
        text="\n".join(text_parts),
        created_at=date,
        metadata={
            "query": query or "",
            "collection_kind": "gmail_message_metadata",
            "source_type": "google_api",
            "provenance": "gmail.users.messages.get",
            "collected_at": collected_at,
            "thread_id": str(message.get("threadId") or ""),
            "label_ids": list(_as_list(message.get("labelIds"))),
            "headers": headers,
        },
    )


def _calendar_list_record(calendar_list: dict[str, object], *, query: str | None, collected_at: str) -> IntegrationRecord:
    calendars = [_as_dict(item) for item in _as_list(calendar_list.get("items"))]
    lines = []
    for calendar in calendars:
        summary = str(calendar.get("summary") or calendar.get("id") or "Untitled calendar")
        role = str(calendar.get("accessRole") or "unknown")
        timezone_name = str(calendar.get("timeZone") or "")
        suffix = f" ({role})" if role else ""
        if timezone_name:
            suffix += f", {timezone_name}"
        lines.append(f"- {summary}{suffix}")
    text = "Calendars visible to the authenticated account:\n" + "\n".join(lines) if lines else "No calendars returned."
    return IntegrationRecord(
        source_id="google_calendar",
        record_id="google-calendar-list",
        title="Google Calendar account calendars",
        text=text,
        created_at=collected_at,
        metadata={
            "query": query or "",
            "collection_kind": "google_calendar_list",
            "source_type": "google_api",
            "provenance": "calendar.calendarList.list",
            "collected_at": collected_at,
            "calendar_count": len(calendars),
            "calendars": calendars,
        },
    )


def _calendar_event_record(event: dict[str, object], *, query: str | None, collected_at: str) -> IntegrationRecord:
    title = str(event.get("summary") or "Untitled calendar event")
    start = _event_time(event.get("start"))
    end = _event_time(event.get("end"))
    attendees = [str(_as_dict(item).get("email") or _as_dict(item).get("displayName") or "") for item in _as_list(event.get("attendees"))]
    attendees = [attendee for attendee in attendees if attendee]
    organizer = str(_as_dict(event.get("organizer")).get("email") or _as_dict(event.get("organizer")).get("displayName") or "")
    text_parts = [f"Event: {title}"]
    if start or end:
        text_parts.append(f"When: {start or 'unknown'} to {end or 'unknown'}")
    if organizer:
        text_parts.append(f"Organizer: {organizer}")
    if attendees:
        text_parts.append(f"Attendees: {', '.join(attendees)}")
    description = str(event.get("description") or "").strip()
    if description:
        text_parts.append(f"Description: {description}")
    return IntegrationRecord(
        source_id="google_calendar",
        record_id=str(event.get("id") or "calendar-event"),
        title=title,
        text="\n".join(text_parts),
        created_at=start or collected_at,
        url=str(event.get("htmlLink") or ""),
        metadata={
            "query": query or "",
            "collection_kind": "google_calendar_event",
            "source_type": "google_api",
            "provenance": "calendar.events.list",
            "collected_at": collected_at,
            "start": start,
            "end": end,
            "organizer": organizer,
            "attendees": attendees,
        },
    )


def _setup_record(
    *,
    source_id: str,
    display_name: str,
    record_id: str,
    text: str,
    query: str | None,
    durable_memory_fields: tuple[str, ...],
) -> IntegrationRecord:
    return IntegrationRecord(
        source_id=source_id,
        record_id=record_id,
        title=f"{display_name} Google Workspace setup",
        text=text,
        created_at=_now(),
        metadata={
            "query": query or "",
            "status": "needs_google_oauth",
            "collection_kind": "google_workspace_setup",
            "source_type": "google_api",
            "provenance": f"{source_id}_google_workspace_setup",
            "durable_memory_fields": list(durable_memory_fields),
        },
    )


def _error_record(source_id: str, display_name: str, record_id: str, *, query: str | None, error: str) -> IntegrationRecord:
    return IntegrationRecord(
        source_id=source_id,
        record_id=record_id,
        title=f"{display_name} Google Workspace error",
        text=error,
        created_at=_now(),
        metadata={
            "query": query or "",
            "status": "google_api_error",
            "error": error,
            "collection_kind": "google_workspace_error",
            "source_type": "google_api",
            "provenance": f"{source_id}_google_workspace_error",
        },
    )


def _calendar_event_params(*, query: str | None) -> dict[str, object]:
    now = datetime.now(timezone.utc)
    params: dict[str, object] = {
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": DEFAULT_CALENDAR_MAX_RESULTS,
        "timeMin": (now - timedelta(days=DEFAULT_CALENDAR_PAST_DAYS)).isoformat(),
        "timeMax": (now + timedelta(days=DEFAULT_CALENDAR_FUTURE_DAYS)).isoformat(),
    }
    if query:
        params["q"] = query
    return params


def _headers_by_name(message: dict[str, object]) -> dict[str, str]:
    payload = _as_dict(message.get("payload"))
    headers = {}
    for item in _as_list(payload.get("headers")):
        header = _as_dict(item)
        name = str(header.get("name") or "").lower()
        value = str(header.get("value") or "")
        if name:
            headers[name] = value
    return headers


def _internal_date_to_iso(value: object) -> str:
    try:
        timestamp = int(str(value)) / 1000
    except (TypeError, ValueError):
        return ""
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def _event_time(value: object) -> str:
    data = _as_dict(value)
    return str(data.get("dateTime") or data.get("date") or "")


def _with_query(url: str, params: dict[str, object] | None) -> str:
    if not params:
        return url
    query = parse.urlencode(params, doseq=True)
    return f"{url}?{query}"


def _http_error_message(exc: error.HTTPError, prefix: str) -> str:
    try:
        body = exc.read().decode("utf-8")
    except Exception:
        body = ""
    if body:
        try:
            payload = json.loads(body)
            detail = _as_dict(payload).get("error_description") or _as_dict(_as_dict(payload).get("error")).get("message")
            if detail:
                return f"{prefix}: HTTP {exc.code}: {detail}"
        except json.JSONDecodeError:
            pass
    return f"{prefix}: HTTP {exc.code}"


def _as_dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: object) -> list[object]:
    return value if isinstance(value, list) else []


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()