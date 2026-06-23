from __future__ import annotations

from memorycollection.integrations.google_workspace import GmailGoogleWorkspaceConnector, GoogleCalendarWorkspaceConnector


class FakeGoogleApiClient:
    configured = True
    setup_detail = "configured"

    def __init__(self, responses: dict[str, object]):
        self.responses = responses
        self.calls: list[tuple[str, dict[str, object]]] = []

    def get_json(self, url: str, params: dict[str, object] | None = None) -> object:
        self.calls.append((url, params or {}))
        return self.responses[url]


def test_gmail_google_workspace_connector_collects_profile_and_message_metadata():
    client = FakeGoogleApiClient(
        {
            "https://gmail.googleapis.com/gmail/v1/users/me/profile": {
                "emailAddress": "user@example.com",
                "messagesTotal": 1200,
                "threadsTotal": 420,
                "historyId": "999",
            },
            "https://gmail.googleapis.com/gmail/v1/users/me/messages": {
                "messages": [{"id": "msg-1", "threadId": "thread-1"}],
                "resultSizeEstimate": 1,
            },
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/msg-1": {
                "id": "msg-1",
                "threadId": "thread-1",
                "labelIds": ["INBOX", "IMPORTANT"],
                "internalDate": "1779811200000",
                "snippet": "Please review the updated memory migration plan.",
                "payload": {
                    "headers": [
                        {"name": "From", "value": "Ariel <ariel@example.com>"},
                        {"name": "To", "value": "user@example.com"},
                        {"name": "Subject", "value": "Memory migration plan"},
                        {"name": "Date", "value": "Tue, 26 May 2026 09:00:00 +0000"},
                    ]
                },
            },
        }
    )
    connector = GmailGoogleWorkspaceConnector(api_client=client)

    records = connector.collect(query="newer_than:30d")

    assert [record.record_id for record in records] == ["gmail-profile", "msg-1"]
    assert records[0].title == "Gmail account user@example.com"
    assert "threads" in records[0].text
    assert records[1].title == "Memory migration plan"
    assert "Ariel <ariel@example.com>" in records[1].text
    assert records[1].metadata["source_type"] == "google_api"
    assert records[1].metadata["thread_id"] == "thread-1"
    list_call = next(call for call in client.calls if call[0].endswith("/messages"))
    assert list_call[1]["q"] == "newer_than:30d"


def test_calendar_google_workspace_connector_collects_calendars_and_events():
    client = FakeGoogleApiClient(
        {
            "https://www.googleapis.com/calendar/v3/users/me/calendarList": {
                "items": [
                    {"id": "primary", "summary": "Primary", "accessRole": "owner", "timeZone": "Asia/Tokyo"},
                    {"id": "team@example.com", "summary": "Team", "accessRole": "reader", "timeZone": "UTC"},
                ]
            },
            "https://www.googleapis.com/calendar/v3/calendars/primary/events": {
                "items": [
                    {
                        "id": "event-1",
                        "htmlLink": "https://calendar.google.com/event?eid=event-1",
                        "summary": "Research sync",
                        "description": "Discuss MemoryCollection integration work.",
                        "start": {"dateTime": "2026-05-26T10:00:00+09:00"},
                        "end": {"dateTime": "2026-05-26T10:30:00+09:00"},
                        "organizer": {"email": "ariel@example.com"},
                        "attendees": [{"email": "user@example.com"}, {"email": "ariel@example.com"}],
                    }
                ]
            },
        }
    )
    connector = GoogleCalendarWorkspaceConnector(api_client=client)

    records = connector.collect(query="research")

    assert [record.record_id for record in records] == ["google-calendar-list", "event-1"]
    assert records[0].title == "Google Calendar account calendars"
    assert "Primary" in records[0].text
    assert records[1].title == "Research sync"
    assert "ariel@example.com" in records[1].text
    assert records[1].metadata["source_type"] == "google_api"
    event_call = next(call for call in client.calls if call[0].endswith("/events"))
    assert event_call[1]["q"] == "research"


def test_google_workspace_connectors_return_setup_record_when_oauth_missing():
    class MissingClient:
        configured = False
        setup_detail = "Set MEMORYCOLLECTION_GOOGLE_CLIENT_ID, MEMORYCOLLECTION_GOOGLE_CLIENT_SECRET, and MEMORYCOLLECTION_GOOGLE_REFRESH_TOKEN."

    records = GmailGoogleWorkspaceConnector(api_client=MissingClient()).collect(query="memory")

    assert len(records) == 1
    assert records[0].record_id == "gmail-google-workspace-setup"
    assert records[0].metadata["status"] == "needs_google_oauth"
    assert "Gmail API" in records[0].text