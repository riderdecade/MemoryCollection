from __future__ import annotations

import importlib
from pathlib import Path
import queue
import threading
import time
from concurrent.futures import Future
from contextlib import suppress
from typing import Callable, TypeVar
from urllib.parse import urlparse

from memorycollector.automation.jobs import AutomationResponse
from memorycollector.extraction import CollectionReport, collect_with_retries
from memorycollector.models import ProviderId
from memorycollector.question_packs import MemoryQuestion


T = TypeVar("T")


PROVIDER_URLS: dict[ProviderId, str] = {
    "chatgpt": "https://chatgpt.com/",
    "gemini": "https://gemini.google.com/app",
    "claude": "https://claude.ai/new",
    "deepseek": "https://chat.deepseek.com/",
    "other": "https://www.google.com/",
}


NEW_CHAT_SELECTORS: dict[ProviderId, list[str]] = {
    "chatgpt": [
        "a[href='/']",
        "a[aria-label='New chat']",
        "button[aria-label='New chat']",
        "text=New chat",
    ],
    "gemini": [
        "button[aria-label='New Chat']",
        "button[aria-label='New chat']",
        "side-nav-action-button[data-test-id='new-chat-button']",
        "text=New chat",
    ],
    "claude": [
        "a[href='/new']",
        "button[aria-label='New chat']",
        "text=New chat",
    ],
    "deepseek": [
        "button:has-text('New chat')",
        "button:has-text('新对话')",
        "a:has-text('New chat')",
        "a:has-text('新对话')",
    ],
    "other": [],
}


class WebAutomationConnector:
    def __init__(self, profile_dir: Path):
        self.profile_dir = Path(profile_dir)
        self._playwright = None
        self._context = None
        self._worker: _BrowserWorker | None = None
        self._worker_lock = threading.Lock()
        self.last_collection_report: CollectionReport | None = None

    def open_provider(self, provider_id: ProviderId) -> dict:
        return self._run_in_browser_thread(lambda: self._open_provider(provider_id))

    def _open_provider(self, provider_id: ProviderId) -> dict:
        return self._with_live_context(lambda context: self._open_provider_in_context(context, provider_id))

    def _open_provider_in_context(self, context, provider_id: ProviderId) -> dict:
        page = context.new_page()
        page.goto(PROVIDER_URLS[provider_id], wait_until="domcontentloaded")
        return {
            "ok": True,
            "provider_id": provider_id,
            "url": page.url,
            "message": "Browser opened. Log in once if the provider asks for it.",
        }

    def inject_prompt(self, provider_id: ProviderId, prompt: str) -> dict:
        return self._run_in_browser_thread(lambda: self._inject_prompt(provider_id, prompt))

    def _inject_prompt(self, provider_id: ProviderId, prompt: str) -> dict:
        return self._with_live_context(lambda context: self._inject_prompt_in_context(context, provider_id, prompt))

    def _inject_prompt_in_context(self, context, provider_id: ProviderId, prompt: str) -> dict:
        page = _open_new_chat_page(context, provider_id)
        page.wait_for_timeout(1200)
        input_box = _wait_for_input_box(lambda: _find_input_box(page))
        input_box.fill(prompt)
        input_box.press("Enter")
        return {
            "ok": True,
            "provider_id": provider_id,
            "url": page.url,
            "new_chat": True,
            "prompt": prompt,
            "message": "Prompt injected into a new provider chat.",
        }

    def collect_question_pack(
        self,
        provider_id: ProviderId,
        questions: list[MemoryQuestion],
    ) -> list[AutomationResponse]:
        return self._run_in_browser_thread(lambda: self._collect_question_pack(provider_id, questions))

    def _collect_question_pack(
        self,
        provider_id: ProviderId,
        questions: list[MemoryQuestion],
    ) -> list[AutomationResponse]:
        return self._with_live_context(lambda context: self._collect_question_pack_in_context(context, provider_id, questions))

    def _collect_question_pack_in_context(
        self,
        context,
        provider_id: ProviderId,
        questions: list[MemoryQuestion],
    ) -> list[AutomationResponse]:
        page = _open_new_chat_page(context, provider_id)
        page.wait_for_timeout(1200)
        _wait_for_input_box(lambda: _find_input_box(page))
        report = collect_with_retries(
            questions,
            lambda question, prompt_text, *, round_index: self._ask_question(page, prompt_text),
            progress_callback=lambda event: _print_collection_progress("playwright", provider_id, event),
        )
        self.last_collection_report = report
        return report.responses

    def close(self) -> None:
        if self._worker is not None:
            worker = self._worker
            self._worker = None
            worker.submit(self._close_browser)
            worker.stop()
            return
        self._close_browser()

    def _close_browser(self) -> None:
        if self._context is not None:
            self._context.close()
            self._context = None
        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None

    def _ensure_context(self):
        if self._context is not None:
            return self._context
        try:
            sync_playwright = importlib.import_module("playwright.sync_api").sync_playwright
        except ImportError as error:
            raise RuntimeError(
                "Playwright is not installed. Run: python -m pip install -e \".[dev]\" and python -m playwright install chromium"
            ) from error

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = sync_playwright().start()
        self._context = self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(self.profile_dir),
            headless=False,
            viewport={"width": 1360, "height": 900},
        )
        return self._context

    def _with_live_context(self, operation: Callable[[object], T]) -> T:
        try:
            return operation(self._ensure_context())
        except Exception as error:
            if not _is_closed_browser_error(error):
                raise
            self._discard_browser_handles()
            return operation(self._ensure_context())

    def _discard_browser_handles(self) -> None:
        if self._context is not None:
            with suppress(Exception):
                self._context.close()
            self._context = None
        if self._playwright is not None:
            with suppress(Exception):
                self._playwright.stop()
            self._playwright = None

    def _run_in_browser_thread(self, operation: Callable[[], T]) -> T:
        worker = self._ensure_worker()
        if worker.is_current_thread:
            return operation()
        return worker.submit(operation)

    def _ensure_worker(self) -> "_BrowserWorker":
        with self._worker_lock:
            if self._worker is None:
                self._worker = _BrowserWorker()
            return self._worker

    def _ask_question(self, page, question_text: str) -> str:
        before_text = _page_text(page)
        input_box = _find_input_box(page)
        input_box.fill(question_text)
        input_box.press("Enter")
        page.wait_for_timeout(8000)
        after_text = _page_text(page)
        answer = after_text.replace(before_text, "").strip()
        if not answer:
            answer = after_text[-4000:].strip()
        if not answer:
            raise RuntimeError("No provider response was detected")
        return answer


def _open_new_chat_page(context, provider_id: ProviderId):
    try:
        page = context.new_page()
    except Exception as error:
        page = _find_reusable_provider_page(context, provider_id)
        if page is None:
            raise RuntimeError(f"Could not open a new {provider_id} chat page: {error}") from error
    page.goto(PROVIDER_URLS[provider_id], wait_until="domcontentloaded")
    page.wait_for_timeout(1200)
    _ensure_new_chat(page, provider_id)
    return page


def _find_reusable_provider_page(context, provider_id: ProviderId):
    provider_host = urlparse(PROVIDER_URLS[provider_id]).hostname or ""
    pages = list(getattr(context, "pages", []) or [])
    for page in reversed(pages):
        current_host = urlparse(getattr(page, "url", "")).hostname or ""
        if current_host == provider_host or current_host.endswith(f".{provider_host}"):
            return page
    return pages[-1] if pages else None


def _ensure_new_chat(page, provider_id: ProviderId) -> None:
    selectors = NEW_CHAT_SELECTORS.get(provider_id, [])
    for selector in selectors:
        locator = page.locator(selector).first
        try:
            locator.wait_for(state="visible", timeout=1800)
            locator.click()
            page.wait_for_timeout(1000)
            return
        except Exception:
            continue
    raise RuntimeError(
        f"Could not open a clean new {provider_id} chat. Complete login or open a blank new chat, then retry."
    )


def _find_input_box(page):
    selectors = [
        "textarea",
        "[contenteditable='true']",
        "div.ProseMirror",
        "[role='textbox']",
    ]
    for selector in selectors:
        locator = page.locator(selector).last
        try:
            locator.wait_for(state="visible", timeout=3000)
            return locator
        except Exception:
            continue
    raise RuntimeError("Could not find a visible chat input. Log in first, then retry.")


def _wait_for_input_box(
    finder,
    timeout_seconds: float = 180.0,
    poll_interval_seconds: float = 1.0,
    monotonic=time.monotonic,
    sleep=time.sleep,
):
    deadline = monotonic() + timeout_seconds
    last_error: RuntimeError | None = None
    while monotonic() < deadline:
        try:
            return finder()
        except RuntimeError as error:
            if "Log in first" not in str(error):
                raise
            last_error = error
            sleep(poll_interval_seconds)
    if last_error is not None:
        raise last_error
    raise RuntimeError("Could not find a visible chat input. Log in first, then retry.")


def _page_text(page) -> str:
    try:
        return page.locator("main").inner_text(timeout=3000)
    except Exception:
        return page.locator("body").inner_text(timeout=3000)


def _print_collection_progress(transport: str, provider_id: ProviderId, event: dict[str, object]) -> None:
    detail = str(event.get("detail") or "").replace("\t", " ").replace("\n", " ")
    print(
        "\t".join(
            [
                "collection_progress",
                f"transport={transport}",
                f"provider={provider_id}",
                f"question={event.get('question_id', '')}",
                f"round={event.get('round', '')}",
                f"status={event.get('status', '')}",
                f"detail={detail}",
            ]
        ),
        flush=True,
    )


def _is_closed_browser_error(error: Exception) -> bool:
    message = str(error).lower()
    return (
        "target page, context or browser has been closed" in message
        or "targetclosederror" in message
        or "browser has been closed" in message
        or "context has been closed" in message
    )


class _BrowserWorker:
    def __init__(self):
        self._tasks: queue.Queue[tuple[Callable[[], object] | None, Future[object]]] = queue.Queue()
        self._thread_id: int | None = None
        self._thread = threading.Thread(target=self._run, name="MemoryCollectorPlaywright", daemon=True)
        self._thread.start()

    @property
    def is_current_thread(self) -> bool:
        return self._thread_id == threading.get_ident()

    def submit(self, operation: Callable[[], T]) -> T:
        future: Future[object] = Future()
        self._tasks.put((operation, future))
        return future.result()

    def stop(self) -> None:
        future: Future[object] = Future()
        self._tasks.put((None, future))
        future.result()
        self._thread.join(timeout=5)

    def _run(self) -> None:
        self._thread_id = threading.get_ident()
        while True:
            operation, future = self._tasks.get()
            if operation is None:
                future.set_result(None)
                return
            try:
                future.set_result(operation())
            except BaseException as error:
                future.set_exception(error)
