from __future__ import annotations

from memorycollection import browser_detect


def _candidates(macos_path: str) -> list:
    return [
        (
            "Fake Browser",
            {"Darwin": [macos_path], "Linux": [], "Windows": []},
            {"Darwin": "~/Library/Application Support/Fake"},
        ),
    ]


def test_find_browser_returns_first_existing_candidate(tmp_path, monkeypatch):
    binary = tmp_path / "FakeBrowser"
    binary.write_text("not actually a binary")
    monkeypatch.setattr(browser_detect, "_system", lambda: "Darwin")
    monkeypatch.setattr(browser_detect, "BROWSER_CANDIDATES", _candidates(str(binary)))

    info = browser_detect.find_browser()

    assert info is not None
    assert info.name == "Fake Browser"
    assert info.path == str(binary)


def test_find_browser_returns_none_when_no_candidate_exists(tmp_path, monkeypatch):
    missing = tmp_path / "nonexistent"
    monkeypatch.setattr(browser_detect, "_system", lambda: "Darwin")
    monkeypatch.setattr(browser_detect, "BROWSER_CANDIDATES", _candidates(str(missing)))

    assert browser_detect.find_browser() is None


def test_list_available_browsers_returns_only_installed_in_priority_order(tmp_path, monkeypatch):
    chrome = tmp_path / "Chrome"
    chrome.write_text("x")
    missing_edge = tmp_path / "Edge"
    table = [
        ("Chrome", {"Darwin": [str(chrome)]}, {"Darwin": "~/chrome"}),
        ("Edge", {"Darwin": [str(missing_edge)]}, {"Darwin": "~/edge"}),
    ]
    monkeypatch.setattr(browser_detect, "_system", lambda: "Darwin")
    monkeypatch.setattr(browser_detect, "BROWSER_CANDIDATES", table)

    names = [browser.name for browser in browser_detect.list_available_browsers()]

    assert names == ["Chrome"]


def test_classify_url_for_provider_login_redirects():
    assert browser_detect._classify_url("chatgpt", "https://chatgpt.com/auth/login?from=logout") == "logged_out"
    assert browser_detect._classify_url("claude", "https://claude.ai/login") == "logged_out"
    assert browser_detect._classify_url("deepseek", "https://chat.deepseek.com/sign_in") == "logged_out"


def test_classify_url_returns_wrong_tab_for_off_host_url():
    assert browser_detect._classify_url("claude", "https://example.com/login") == "wrong_tab"
    assert browser_detect._classify_url("gemini", "https://accounts.google.com/v3/signin/identifier") == "wrong_tab"


def test_classify_url_returns_likely_logged_in_for_chat_page():
    assert browser_detect._classify_url("chatgpt", "https://chatgpt.com/c/abc123") == "likely_logged_in"
    assert browser_detect._classify_url("gemini", "https://gemini.google.com/app/xyz") == "likely_logged_in"
    assert browser_detect._classify_url("claude", "https://claude.ai/chat/xyz") == "likely_logged_in"


def test_check_provider_logins_returns_early_when_all_logged_in(monkeypatch):
    calls = []

    def fake_fetch(endpoint):
        calls.append(endpoint)
        return [
            {"type": "page", "url": "https://chatgpt.com/c/abc"},
            {"type": "page", "url": "https://gemini.google.com/app/xyz"},
        ]

    monkeypatch.setattr(browser_detect, "_fetch_tabs", fake_fetch)
    monkeypatch.setattr(browser_detect.time, "sleep", lambda _seconds: None)

    result = browser_detect.check_provider_logins(
        "http://127.0.0.1:9222",
        ["chatgpt", "gemini"],
        settle_seconds=0,
        max_wait_seconds=10,
        poll_interval_seconds=1,
    )

    assert result == {"chatgpt": "likely_logged_in", "gemini": "likely_logged_in"}
    assert len(calls) == 1


def test_check_provider_logins_uses_provider_profile_hosts_for_domestic_pages(monkeypatch):
    def fake_fetch(endpoint):
        return [
            {"type": "page", "url": "https://www.kimi.com/"},
            {"type": "page", "url": "https://www.doubao.com/chat/"},
        ]

    monkeypatch.setattr(browser_detect, "_fetch_tabs", fake_fetch)
    monkeypatch.setattr(browser_detect.time, "sleep", lambda _seconds: None)

    result = browser_detect.check_provider_logins(
        "http://127.0.0.1:9222",
        ["kimi", "doubao"],
        settle_seconds=0,
        max_wait_seconds=10,
        poll_interval_seconds=1,
    )

    assert result == {"kimi": "likely_logged_in", "doubao": "likely_logged_in"}


def test_check_provider_logins_polls_until_deadline_when_not_all_logged_in(monkeypatch):
    fake_fetch_returns = [
        [
            {"type": "page", "url": "https://chatgpt.com/auth/login"},
            {"type": "page", "url": "https://gemini.google.com/app"},
        ],
        [
            {"type": "page", "url": "https://chatgpt.com/auth/login"},
            {"type": "page", "url": "https://gemini.google.com/app"},
        ],
    ]
    iter_returns = iter(fake_fetch_returns)
    monkeypatch.setattr(browser_detect, "_fetch_tabs", lambda _endpoint: next(iter_returns, fake_fetch_returns[-1]))
    monkeypatch.setattr(browser_detect.time, "sleep", lambda _seconds: None)
    times = iter([0.0, 5.0, 20.0])
    monkeypatch.setattr(browser_detect.time, "monotonic", lambda: next(times, 100.0))

    result = browser_detect.check_provider_logins(
        "http://127.0.0.1:9222",
        ["chatgpt", "gemini"],
        settle_seconds=0,
        max_wait_seconds=15,
        poll_interval_seconds=1,
    )

    assert result["chatgpt"] == "logged_out"
    assert result["gemini"] == "likely_logged_in"


def test_check_provider_logins_no_tab_when_provider_not_open(monkeypatch):
    monkeypatch.setattr(browser_detect, "_fetch_tabs", lambda _endpoint: [])
    monkeypatch.setattr(browser_detect.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(browser_detect.time, "monotonic", lambda: 0.0)

    result = browser_detect.check_provider_logins(
        "http://127.0.0.1:9222", ["chatgpt"], settle_seconds=0, max_wait_seconds=0
    )

    assert result == {"chatgpt": "no_tab"}


def test_fetch_tabs_returns_empty_on_connection_refused(monkeypatch):
    def fake_open(*args, **kwargs):
        raise OSError("Connection refused")

    monkeypatch.setattr(browser_detect, "urlopen", fake_open)

    assert browser_detect._fetch_tabs("http://127.0.0.1:9222") == []