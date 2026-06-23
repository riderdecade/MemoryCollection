from __future__ import annotations

import json
import platform
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import urlopen

from memorycollection.provider_profiles import get_provider_profile


@dataclass(frozen=True)
class BrowserInfo:
    name: str
    path: str
    profile_dir: str


BROWSER_CANDIDATES: list[tuple[str, dict[str, list[str]], dict[str, str]]] = [
    (
        "Google Chrome",
        {
            "Darwin": ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"],
            "Linux": [
                "/usr/bin/google-chrome",
                "/usr/bin/google-chrome-stable",
                "/opt/google/chrome/google-chrome",
            ],
            "Windows": [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            ],
        },
        {
            "Darwin": "~/Library/Application Support/Google/Chrome",
            "Linux": "~/.config/google-chrome",
            "Windows": r"%LOCALAPPDATA%\Google\Chrome\User Data",
        },
    ),
    (
        "Microsoft Edge",
        {
            "Darwin": ["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"],
            "Linux": ["/usr/bin/microsoft-edge", "/usr/bin/microsoft-edge-stable"],
            "Windows": [
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            ],
        },
        {
            "Darwin": "~/Library/Application Support/Microsoft Edge",
            "Linux": "~/.config/microsoft-edge",
            "Windows": r"%LOCALAPPDATA%\Microsoft\Edge\User Data",
        },
    ),
    (
        "Brave Browser",
        {
            "Darwin": ["/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"],
            "Linux": ["/usr/bin/brave-browser", "/usr/bin/brave"],
            "Windows": [r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"],
        },
        {
            "Darwin": "~/Library/Application Support/BraveSoftware/Brave-Browser",
            "Linux": "~/.config/BraveSoftware/Brave-Browser",
            "Windows": r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data",
        },
    ),
    (
        "Arc",
        {"Darwin": ["/Applications/Arc.app/Contents/MacOS/Arc"]},
        {"Darwin": "~/Library/Application Support/Arc/User Data"},
    ),
    (
        "Vivaldi",
        {
            "Darwin": ["/Applications/Vivaldi.app/Contents/MacOS/Vivaldi"],
            "Linux": ["/usr/bin/vivaldi", "/usr/bin/vivaldi-stable"],
            "Windows": [r"C:\Program Files\Vivaldi\Application\vivaldi.exe"],
        },
        {
            "Darwin": "~/Library/Application Support/Vivaldi",
            "Linux": "~/.config/vivaldi",
            "Windows": r"%LOCALAPPDATA%\Vivaldi\User Data",
        },
    ),
    (
        "Opera",
        {
            "Darwin": ["/Applications/Opera.app/Contents/MacOS/Opera"],
            "Linux": ["/usr/bin/opera"],
            "Windows": [r"C:\Program Files\Opera\opera.exe"],
        },
        {
            "Darwin": "~/Library/Application Support/com.operasoftware.Opera",
            "Linux": "~/.config/opera",
            "Windows": r"%APPDATA%\Opera Software\Opera Stable",
        },
    ),
    (
        "Chromium",
        {
            "Darwin": ["/Applications/Chromium.app/Contents/MacOS/Chromium"],
            "Linux": ["/usr/bin/chromium", "/usr/bin/chromium-browser"],
        },
        {
            "Darwin": "~/Library/Application Support/Chromium",
            "Linux": "~/.config/chromium",
        },
    ),
]


PROVIDER_LOGIN_OUT_PATTERNS: dict[str, tuple[str, ...]] = {
    "chatgpt": ("/auth/login", "auth0.com", "accounts.google.com/v3/signin"),
    "gemini": ("accounts.google.com",),
    "claude": ("claude.ai/login", "claude.ai/signup"),
    "deepseek": ("chat.deepseek.com/sign_in", "chat.deepseek.com/login"),
}

PROVIDER_HOSTS: dict[str, str] = {
    "chatgpt": "chatgpt.com",
    "gemini": "gemini.google.com",
    "claude": "claude.ai",
    "deepseek": "chat.deepseek.com",
}


def _system() -> str:
    return platform.system()


def find_browser() -> BrowserInfo | None:
    system = _system()
    for name, paths_by_os, profiles_by_os in BROWSER_CANDIDATES:
        for candidate in paths_by_os.get(system, []):
            if Path(candidate).exists():
                return BrowserInfo(name=name, path=candidate, profile_dir=profiles_by_os.get(system, ""))
    return None


def list_available_browsers() -> list[BrowserInfo]:
    system = _system()
    results: list[BrowserInfo] = []
    for name, paths_by_os, profiles_by_os in BROWSER_CANDIDATES:
        for candidate in paths_by_os.get(system, []):
            if Path(candidate).exists():
                results.append(BrowserInfo(name=name, path=candidate, profile_dir=profiles_by_os.get(system, "")))
                break
    return results


def _host_matches(actual_hostname: str, expected_host: str) -> bool:
    if not expected_host or not actual_hostname:
        return False
    return actual_hostname == expected_host or actual_hostname.endswith("." + expected_host)


def _provider_host(provider_id: str) -> str:
    explicit = PROVIDER_HOSTS.get(provider_id, "")
    if explicit:
        return explicit
    try:
        return (urlparse(get_provider_profile(provider_id).start_url).hostname or "").lower()
    except KeyError:
        return ""


def _classify_url(provider_id: str, url: str) -> str:
    if not url:
        return "no_tab"
    host = _provider_host(provider_id)
    if host:
        actual = (urlparse(url).hostname or "").lower()
        if not _host_matches(actual, host):
            return "wrong_tab"
    for pattern in PROVIDER_LOGIN_OUT_PATTERNS.get(provider_id, ()):
        if pattern in url:
            return "logged_out"
    return "likely_logged_in"


def _fetch_tabs(endpoint: str) -> list[dict]:
    try:
        with urlopen(f"{endpoint.rstrip('/')}/json/list", timeout=5) as response:
            return json.loads(response.read())
    except (OSError, URLError):
        return []


def _tab_belongs_to_provider(tab: dict, host: str) -> bool:
    if tab.get("type") != "page" or not host:
        return False
    hostname = (urlparse(str(tab.get("url", ""))).hostname or "").lower()
    return _host_matches(hostname, host)


def _classify_tabs_once(endpoint: str, provider_ids: list[str]) -> dict[str, str]:
    tabs = _fetch_tabs(endpoint)
    results: dict[str, str] = {}
    for provider_id in provider_ids:
        host = _provider_host(provider_id)
        matching = next((tab for tab in tabs if _tab_belongs_to_provider(tab, host)), None)
        if matching is None:
            results[provider_id] = "no_tab"
        else:
            results[provider_id] = _classify_url(provider_id, str(matching.get("url", "")))
    return results


def check_provider_logins(
    endpoint: str,
    provider_ids: Iterable[str],
    settle_seconds: float = 5.0,
    max_wait_seconds: float = 15.0,
    poll_interval_seconds: float = 1.0,
) -> dict[str, str]:
    providers = list(provider_ids)
    if settle_seconds > 0:
        time.sleep(min(settle_seconds, 1.0))
    deadline = time.monotonic() + max(max_wait_seconds, 0.0)
    results = _classify_tabs_once(endpoint, providers)
    while time.monotonic() < deadline:
        if results and all(status == "likely_logged_in" for status in results.values()):
            return results
        time.sleep(poll_interval_seconds)
        results = _classify_tabs_once(endpoint, providers)
    return results