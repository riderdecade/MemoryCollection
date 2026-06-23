from __future__ import annotations

from collections.abc import Iterable

from memorycollection.environment import browser_detect as _canonical


CANONICAL_MODULE = "memorycollection.environment.browser_detect"

_ORIGINAL_SYSTEM = _canonical._system
_ORIGINAL_FETCH_TABS = _canonical._fetch_tabs

BrowserInfo = _canonical.BrowserInfo
BROWSER_CANDIDATES = _canonical.BROWSER_CANDIDATES
PROVIDER_LOGIN_OUT_PATTERNS = _canonical.PROVIDER_LOGIN_OUT_PATTERNS
PROVIDER_HOSTS = _canonical.PROVIDER_HOSTS
time = _canonical.time
urlopen = _canonical.urlopen
URLError = _canonical.URLError


def _sync_canonical() -> None:
    _canonical.BROWSER_CANDIDATES = BROWSER_CANDIDATES
    _canonical.PROVIDER_LOGIN_OUT_PATTERNS = PROVIDER_LOGIN_OUT_PATTERNS
    _canonical.PROVIDER_HOSTS = PROVIDER_HOSTS
    _canonical.time = time
    _canonical.urlopen = urlopen
    _canonical._system = _system
    _canonical._fetch_tabs = _fetch_tabs


def _system() -> str:
    return _ORIGINAL_SYSTEM()


def find_browser() -> BrowserInfo | None:
    _sync_canonical()
    return _canonical.find_browser()


def list_available_browsers() -> list[BrowserInfo]:
    _sync_canonical()
    return _canonical.list_available_browsers()


def _host_matches(actual_hostname: str, expected_host: str) -> bool:
    return _canonical._host_matches(actual_hostname, expected_host)


def _classify_url(provider_id: str, url: str) -> str:
    _sync_canonical()
    return _canonical._classify_url(provider_id, url)


def _fetch_tabs(endpoint: str) -> list[dict]:
    _canonical.urlopen = urlopen
    return _ORIGINAL_FETCH_TABS(endpoint)


def _tab_belongs_to_provider(tab: dict, host: str) -> bool:
    return _canonical._tab_belongs_to_provider(tab, host)


def _classify_tabs_once(endpoint: str, provider_ids: list[str]) -> dict[str, str]:
    _sync_canonical()
    return _canonical._classify_tabs_once(endpoint, provider_ids)


def check_provider_logins(
    endpoint: str,
    provider_ids: Iterable[str],
    settle_seconds: float = 5.0,
    max_wait_seconds: float = 15.0,
    poll_interval_seconds: float = 1.0,
) -> dict[str, str]:
    _sync_canonical()
    return _canonical.check_provider_logins(
        endpoint,
        provider_ids,
        settle_seconds=settle_seconds,
        max_wait_seconds=max_wait_seconds,
        poll_interval_seconds=poll_interval_seconds,
    )
