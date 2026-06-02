from __future__ import annotations

import json
import time
from typing import Callable, TypeVar
from urllib.error import URLError
from urllib.request import urlopen

from memorycollector.automation.jobs import AutomationResponse
from memorycollector.provider_profiles import DEFAULT_INPUT_SELECTORS, DEFAULT_SEND_SELECTORS, get_provider_profile
from memorycollector.extraction import CollectionReport, collect_with_retries
from memorycollector.models import ProviderId
from memorycollector.transfer import provider_name


T = TypeVar("T")


DEFAULT_CDP_ENDPOINT = "http://127.0.0.1:9222"

INPUT_SELECTORS = list(DEFAULT_INPUT_SELECTORS)
SEND_SELECTORS = list(DEFAULT_SEND_SELECTORS)


class CdpAutomationConnector:
    """Operate provider pages through an already-running Chrome CDP endpoint."""

    def __init__(self, endpoint: str = DEFAULT_CDP_ENDPOINT, progress_callback: Callable[[dict[str, object]], None] | None = None):
        self.endpoint = endpoint.rstrip("/")
        self.last_collection_report: CollectionReport | None = None
        self.progress_callback = progress_callback

    def status(self) -> dict:
        try:
            version = _read_json(f"{self.endpoint}/json/version")
            pages = _read_json(f"{self.endpoint}/json/list")
        except (OSError, URLError) as error:
            raise RuntimeError(
                f"CDP debug Chrome is not reachable at {self.endpoint}. "
                "Start it with ./skills/memorycollector-skill/scripts/start_debug_chrome.sh "
                "(macOS/Linux) or .\\skills\\memorycollector-skill\\scripts\\start_debug_chrome.ps1 (Windows)."
            ) from error
        return {
            "ok": True,
            "endpoint": self.endpoint,
            "browser": version.get("Browser", ""),
            "protocol_version": version.get("Protocol-Version", ""),
            "web_socket_debugger_url": version.get("webSocketDebuggerUrl", ""),
            "pages": [
                {
                    "title": page.get("title", ""),
                    "url": page.get("url", ""),
                    "type": page.get("type", ""),
                }
                for page in pages
                if page.get("type") == "page"
            ],
        }

    def open_provider(self, provider_id: ProviderId) -> dict:
        return self._with_cdp(lambda context: self._open_provider_in_context(context, provider_id))

    def inject_prompt(self, provider_id: ProviderId, prompt: str) -> dict:
        return self._with_cdp(lambda context: self._inject_prompt_in_context(context, provider_id, prompt))

    def import_settings_memory(self, provider_id: ProviderId, import_text: str) -> dict:
        try:
            return self._with_cdp(lambda context: self._import_settings_memory_in_context(context, provider_id, import_text))
        except RuntimeError as error:
            return {
                "ok": False,
                "provider_id": provider_id,
                "url": "",
                "checked_entries": ["Gemini Import memory", "Paste your info here", "Add memory"],
                "message": str(error),
            }

    def collect_question_pack(
        self,
        provider_id: ProviderId,
        questions: list,
    ) -> list[AutomationResponse]:
        return self._with_cdp(lambda context: self._collect_question_pack_in_context(context, provider_id, questions))

    def _with_cdp(self, operation: Callable[[object], T]) -> T:
        try:
            sync_playwright = __import__("playwright.sync_api", fromlist=["sync_playwright"]).sync_playwright
        except ImportError as error:
            raise RuntimeError(
                "Playwright is not installed. Run: python -m pip install -e \".[dev]\""
            ) from error

        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.connect_over_cdp(self.endpoint)
            except Exception as error:
                raise RuntimeError(
                    f"CDP debug Chrome is not reachable at {self.endpoint}. "
                    "Start it with ./skills/memorycollector-skill/scripts/start_debug_chrome.sh "
                    "(macOS/Linux) or .\\skills\\memorycollector-skill\\scripts\\start_debug_chrome.ps1 (Windows)."
                ) from error
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            return operation(context)

    def _open_provider_in_context(self, context, provider_id: ProviderId) -> dict:
        page = context.new_page()
        _goto_with_slow_page_fallback(page, get_provider_profile(provider_id).start_url)
        page.wait_for_timeout(1200)
        return {
            "ok": True,
            "provider_id": provider_id,
            "url": page.url,
            "message": f"Opened {provider_name(provider_id)} in the CDP debug Chrome.",
        }

    def _inject_prompt_in_context(self, context, provider_id: ProviderId, prompt: str) -> dict:
        page = _open_provider_new_chat(
            context,
            provider_id,
            progress_callback=lambda event: self._emit_pipeline_progress("target_inject", provider_id, event),
        )
        def emit_wait_progress(event: dict[str, object]) -> None:
            self._emit_pipeline_progress("target_inject", provider_id, event)

        before_assistant_texts = _assistant_texts(page, provider_id)
        before_text = _conversation_text(page)
        input_box = _wait_for_input_box(
            page,
            provider_id,
            progress_callback=lambda event: self._emit_pipeline_progress("target_inject", provider_id, event),
        )
        _fill_and_submit(page, input_box, prompt, provider_id)
        self._emit_pipeline_progress(
            "target_inject",
            provider_id,
            {
                "status": "submitted",
                "detail": "prompt accepted by page",
            },
        )
        ack_text = _wait_for_latest_answer(
            page,
            provider_id,
            before_text,
            timeout_seconds=180.0,
            before_assistant_texts=before_assistant_texts,
            submitted_prompt=prompt,
            allow_conversation_diff=True,
            progress_callback=emit_wait_progress,
        )
        return {
            "ok": True,
            "provider_id": provider_id,
            "url": page.url,
            "message": f"Injected handoff prompt into a new {provider_name(provider_id)} chat and received acknowledgement.",
            "ack_chars": len(ack_text),
        }

    def _import_settings_memory_in_context(self, context, provider_id: ProviderId, import_text: str) -> dict:
        profile = get_provider_profile(provider_id)
        if profile.settings_import is None:
            return {
                "ok": False,
                "provider_id": provider_id,
                "url": "",
                "message": f"Settings memory import is not implemented for {provider_name(provider_id)}.",
            }

        page = _open_or_reuse_settings_import_page(context, provider_id)
        textbox = _wait_for_settings_import_textbox(page, provider_id)
        _fill_settings_import_textbox(page, textbox, import_text)
        _click_settings_import_submit(page, provider_id)
        page.wait_for_timeout(2500)
        return {
            "ok": True,
            "provider_id": provider_id,
            "url": page.url,
            "checked_entries": list(profile.settings_import.checked_entries),
            "message": f"Imported memory through {provider_name(provider_id)} settings via CDP.",
            "import_chars": len(import_text),
        }

    def _collect_question_pack_in_context(self, context, provider_id: ProviderId, questions: list) -> list[AutomationResponse]:
        page = _open_provider_new_chat(
            context,
            provider_id,
            progress_callback=lambda event: self._emit_pipeline_progress("source_collect", provider_id, event),
        )
        _wait_for_input_box(
            page,
            provider_id,
            progress_callback=lambda event: self._emit_pipeline_progress("source_collect", provider_id, event),
        )
        def ask_question(question, prompt_text: str, *, round_index: int) -> str:
            def emit_wait_progress(event: dict[str, object]) -> None:
                self._emit_collection_progress(
                    provider_id,
                    {
                        "question_id": str(question.id),
                        "round": round_index,
                        **event,
                    },
                )

            before_assistant_texts = _assistant_texts(page, provider_id)
            before = _conversation_text(page)
            input_box = _wait_for_input_box(page, provider_id, progress_callback=emit_wait_progress)
            _fill_and_submit(page, input_box, prompt_text, provider_id)
            self._emit_collection_progress(
                provider_id,
                {
                    "question_id": str(question.id),
                    "round": round_index,
                    "status": "submitted",
                    "detail": "prompt accepted by page",
                },
            )
            return _wait_for_latest_answer(
                page,
                provider_id,
                before,
                before_assistant_texts=before_assistant_texts,
                submitted_prompt=prompt_text,
                allow_conversation_diff=get_provider_profile(provider_id).source_allow_conversation_diff,
                timeout_seconds=240.0 if round_index == 1 else 300.0,
                progress_callback=emit_wait_progress,
            )

        report = collect_with_retries(
            questions,
            ask_question,
            progress_callback=lambda event: self._emit_collection_progress(provider_id, event),
        )
        self.last_collection_report = report
        return report.responses

    def _emit_collection_progress(self, provider_id: ProviderId, event: dict[str, object]) -> None:
        _print_collection_progress("cdp", provider_id, event)
        if self.progress_callback is not None:
            self.progress_callback(event)

    def _emit_pipeline_progress(self, stage: str, provider_id: ProviderId, event: dict[str, object]) -> None:
        if self.progress_callback is not None:
            self.progress_callback({"stage": stage, "provider_id": provider_id, **event})


def user_action_required(provider_id: ProviderId, page_url: str, reason: str) -> str:
    provider = provider_name(provider_id)
    return "\n".join(
        [
            "USER_ACTION_REQUIRED",
            f"Provider: {provider}",
            f"Page: {page_url}",
            f"What the user must do: {reason}",
            "Why: provider trust checks must be completed by the user; the agent must not ask for passwords or bypass verification.",
            'How to continue: reply "done" after the normal chat input is visible in the debug Chrome, then rerun the same MemoryCollector command.',
        ]
    )


def settings_user_action_required(
    provider_id: ProviderId,
    page_url: str,
    action: str,
    why: str,
    continue_text: str,
) -> str:
    provider = provider_name(provider_id)
    return "\n".join(
        [
            "USER_ACTION_REQUIRED",
            f"Provider: {provider}",
            f"Page: {page_url}",
            f"What the user must do: {action}",
            f"Why: {why}",
            f"How to continue: {continue_text}",
        ]
    )


def _goto_with_slow_page_fallback(page, url: str, *, timeout_ms: int = 30000) -> None:
    """Navigate to *url*, falling back to ``commit`` if the page is slow to load.

    Some providers (Grok, Gemini) serve heavy JS bundles that can stall
    ``domcontentloaded``.  This wrapper tries the standard strategy first and
    degrades gracefully so the pipeline doesn't time out.
    """
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    except Exception:
        try:
            page.goto(url, wait_until="commit", timeout=15000)
            page.wait_for_timeout(2000)
        except Exception:
            # Last resort — just start the navigation and keep going
            try:
                page.goto(url, wait_until="commit", timeout=60000)
            except Exception:
                pass  # page may still have loaded enough to be usable


def _open_provider_new_chat(
    context,
    provider_id: ProviderId,
    progress_callback: Callable[[dict[str, object]], None] | None = None,
):
    _emit_connector_progress(progress_callback, "opening", "opening provider new chat")
    page = context.new_page()
    _goto_with_slow_page_fallback(page, get_provider_profile(provider_id).start_url)
    _emit_connector_progress(progress_callback, "opened", "provider page loaded", url=page.url)
    page.wait_for_timeout(1500)
    _emit_connector_progress(progress_callback, "new_chat_checking", "checking provider new-chat state", url=page.url)
    _ensure_new_chat(page, provider_id)
    _emit_connector_progress(progress_callback, "new_chat_ready", "provider new chat is ready", url=page.url)
    return page


def _open_or_reuse_settings_import_page(context, provider_id: ProviderId):
    settings_import = get_provider_profile(provider_id).settings_import
    if settings_import is None:
        raise RuntimeError(f"Settings import is not configured for {provider_name(provider_id)}.")
    for page in list(getattr(context, "pages", []) or []):
        if settings_import.url in str(getattr(page, "url", "")):
            _bring_page_to_front(page)
            _wait_for_page_ready(page)
            return page
    page = context.new_page()
    _goto_with_slow_page_fallback(page, settings_import.url)
    _bring_page_to_front(page)
    _wait_for_page_ready(page)
    return page


def _bring_page_to_front(page) -> None:
    try:
        page.bring_to_front()
    except Exception:
        pass


def _wait_for_page_ready(page) -> None:
    try:
        page.wait_for_load_state("domcontentloaded", timeout=15000)
    except Exception:
        pass
    page.wait_for_timeout(1000)


def _wait_for_settings_import_textbox(page, provider_id: ProviderId, timeout_seconds: float = 30.0):
    settings_import = get_provider_profile(provider_id).settings_import
    if settings_import is None:
        raise RuntimeError(f"Settings import is not configured for {provider_name(provider_id)}.")
    started_at = time.monotonic()
    deadline = started_at + timeout_seconds
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        for selector in settings_import.textbox_selectors:
            locators = page.locator(selector)
            try:
                count = locators.count()
            except Exception as error:
                last_error = error
                continue
            for index in range(count):
                locator = locators.nth(index)
                try:
                    locator.wait_for(state="visible", timeout=800)
                    box = locator.bounding_box()
                    if box and box.get("width", 0) > 80 and box.get("height", 0) > 8:
                        return locator
                except Exception as error:
                    last_error = error
        page.wait_for_timeout(500)
    raise RuntimeError(
        settings_user_action_required(
                provider_id,
            page.url,
                f"open {provider_name(provider_id)} memory import and keep the paste textbox visible.",
                f"MemoryCollector could not locate the {provider_name(provider_id)} import textbox through CDP.",
            "rerun the same command after the textbox is visible, or paste the generated settings import text manually.",
        )
    ) from last_error


def _fill_settings_import_textbox(page, textbox, import_text: str) -> None:
    textbox.click()
    try:
        textbox.fill(import_text)
    except Exception:
        page.keyboard.press("Control+A")
        page.keyboard.insert_text(import_text)
    if _locator_text_value(textbox) == import_text:
        return
    try:
        textbox.click()
        page.keyboard.press("Control+A")
        page.keyboard.insert_text(import_text)
    except Exception:
        pass
    if _locator_text_value(textbox) != import_text:
        raise RuntimeError("Settings import textbox content did not match the generated settings import text.")


def _locator_text_value(locator) -> str:
    try:
        return locator.input_value(timeout=1000)
    except Exception:
        pass
    try:
        return locator.inner_text(timeout=1000)
    except Exception:
        return ""


def _click_settings_import_submit(page, provider_id: ProviderId) -> None:
    settings_import = get_provider_profile(provider_id).settings_import
    if settings_import is None:
        raise RuntimeError(f"Settings import is not configured for {provider_name(provider_id)}.")
    last_error: Exception | None = None
    for selector in settings_import.submit_selectors:
        button = page.locator(selector).last
        try:
            button.wait_for(state="visible", timeout=1500)
            if button.is_enabled(timeout=1000):
                button.click()
                return
        except Exception as error:
            last_error = error

    buttons = page.locator("button")
    try:
        count = buttons.count()
    except Exception as error:
        count = 0
        last_error = error
    for index in range(count):
        button = buttons.nth(index)
        try:
            text = (button.inner_text(timeout=500) or "").strip()
            if ("Add memory" in text or text == "Add" or "添加" in text) and button.is_enabled(timeout=1000):
                button.click()
                return
        except Exception as error:
            last_error = error

    raise RuntimeError(
        settings_user_action_required(
                provider_id,
            page.url,
                f"make the memory import submit button visible and enabled on the {provider_name(provider_id)} settings page.",
            "MemoryCollector filled the import textbox but could not activate the submit button through CDP.",
                "rerun the same command after the submit button is visible, or click it manually.",
        )
    ) from last_error


def _ensure_new_chat(page, provider_id: ProviderId) -> None:
    clicked = False
    for selector in get_provider_profile(provider_id).new_chat_selectors:
        locator = page.locator(selector).first
        try:
            locator.wait_for(state="visible", timeout=1500)
            locator.click()
            page.wait_for_timeout(1000)
            clicked = True
            break
        except Exception:
            continue
    if clicked:
        return
    if _assistant_texts(page, provider_id):
        raise RuntimeError(
            user_action_required(
                provider_id,
                page.url,
                "open a clean new chat; MemoryCollector could not activate the provider new-chat control.",
            )
        )


def _wait_for_input_box(
    page,
    provider_id: ProviderId,
    timeout_seconds: float = 180.0,
    progress_callback: Callable[[dict[str, object]], None] | None = None,
    heartbeat_seconds: float = 15.0,
):
    started_at = time.monotonic()
    deadline = started_at + timeout_seconds
    last_heartbeat_at = started_at - heartbeat_seconds
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        now = time.monotonic()
        if progress_callback is not None and now - last_heartbeat_at >= heartbeat_seconds:
            _emit_connector_progress(
                progress_callback,
                "input_waiting",
                "waiting for provider chat input",
                elapsed_seconds=max(0, int(now - started_at)),
                url=page.url,
            )
            last_heartbeat_at = now
        for selector in get_provider_profile(provider_id).input_selectors:
            locator = page.locator(selector).last
            try:
                locator.wait_for(state="visible", timeout=1200)
                box = locator.bounding_box()
                if box and box.get("width", 0) > 40 and box.get("height", 0) > 10:
                    _emit_connector_progress(
                        progress_callback,
                        "input_ready",
                        "provider chat input is visible",
                        elapsed_seconds=max(0, int(time.monotonic() - started_at)),
                        url=page.url,
                    )
                    return locator
            except Exception as error:
                last_error = error
        page.wait_for_timeout(1000)
    _emit_connector_progress(
        progress_callback,
        "input_timeout",
        "provider chat input was not visible before timeout",
        elapsed_seconds=max(0, int(time.monotonic() - started_at)),
        url=page.url,
    )
    raise RuntimeError(
        user_action_required(
            provider_id,
            page.url,
            "complete login, CAPTCHA, MFA, account selection, or provider trust confirmation until the chat input is visible.",
        )
    ) from last_error


def _emit_connector_progress(
    progress_callback: Callable[[dict[str, object]], None] | None,
    status: str,
    detail: str,
    **details: object,
) -> None:
    if progress_callback is None:
        return
    progress_callback({"status": status, "detail": detail, **details})


def _fill_and_submit(page, input_box, text: str, provider_id: ProviderId = "other") -> None:
    input_box.click()
    input_box.fill(text)
    before_text = _conversation_text(page)
    before_url = str(getattr(page, "url", ""))
    for selector in get_provider_profile(provider_id).send_selectors:
        locator = page.locator(selector).last
        try:
            locator.wait_for(state="visible", timeout=900)
            locator.click()
            if _wait_for_submission_effect(page, input_box, before_text, before_url):
                return
        except Exception:
            continue
    if provider_id in {"gemini", "claude"}:
        raise RuntimeError("Could not submit prompt; provider requires an enabled Send button and Enter would only insert a newline.")
    input_box.press("Enter")
    if _wait_for_submission_effect(page, input_box, before_text, before_url):
        return
    raise RuntimeError("Could not submit prompt; input did not clear and conversation did not change after submit.")


def _wait_for_latest_answer(
    page,
    provider_id: ProviderId,
    before_text: str,
    timeout_seconds: float = 240.0,
    before_assistant_texts: list[str] | None = None,
    submitted_prompt: str = "",
    allow_conversation_diff: bool = True,
    progress_callback: Callable[[dict[str, object]], None] | None = None,
    heartbeat_seconds: float = 15.0,
) -> str:
    existing_texts = _assistant_texts(page, provider_id) if before_assistant_texts is None else before_assistant_texts
    known_assistant_texts = [_answer_key(text) for text in existing_texts]
    started_at = time.monotonic()
    deadline = started_at + timeout_seconds
    last_heartbeat_at = started_at - heartbeat_seconds
    best = ""
    stable_count = 0
    while time.monotonic() < deadline:
        now = time.monotonic()
        elapsed_seconds = max(0, int(now - started_at))
        if progress_callback is not None and now - last_heartbeat_at >= heartbeat_seconds:
            progress_callback(
                {
                    "status": "waiting",
                    "detail": "waiting for provider response",
                    "elapsed_seconds": elapsed_seconds,
                    "response_chars": len(best),
                }
            )
            last_heartbeat_at = now
        candidate_changed = False
        latest = _prepare_answer_candidate(
            _latest_new_assistant_text(page, provider_id, known_assistant_texts),
            provider_id=provider_id,
            submitted_prompt=submitted_prompt,
        )
        if _should_replace_candidate(latest, best):
            best = latest
            stable_count = 0
            candidate_changed = True
            if progress_callback is not None:
                progress_callback(
                    {
                        "status": "response_seen",
                        "detail": "assistant response candidate detected",
                        "elapsed_seconds": elapsed_seconds,
                        "response_chars": len(best),
                    }
                )
        if allow_conversation_diff:
            after_text = _conversation_text(page)
            diff = _prepare_answer_candidate(
                after_text.replace(before_text, "").strip(),
                provider_id=provider_id,
                submitted_prompt=submitted_prompt,
                from_conversation_diff=True,
            )
            if _should_replace_candidate(diff, best) and _answer_key(diff) not in known_assistant_texts:
                best = diff
                stable_count = 0
                candidate_changed = True
                if progress_callback is not None:
                    progress_callback(
                        {
                            "status": "response_seen",
                            "detail": "conversation response candidate detected",
                            "elapsed_seconds": elapsed_seconds,
                            "response_chars": len(best),
                        }
                    )
        if best and not candidate_changed:
            stable_count += 1
        if best and stable_count >= 3:
            answer = _clean_answer(best)
            if progress_callback is not None:
                progress_callback(
                    {
                        "status": "response_stable",
                        "detail": "assistant response stabilized",
                        "elapsed_seconds": elapsed_seconds,
                        "response_chars": len(answer),
                    }
                )
            return answer
        page.wait_for_timeout(1500)
    if best:
        answer = _clean_answer(best)
        if progress_callback is not None:
            progress_callback(
                {
                    "status": "response_partial",
                    "detail": "timeout reached with a partial provider response",
                    "elapsed_seconds": max(0, int(time.monotonic() - started_at)),
                    "response_chars": len(answer),
                }
            )
        return answer
    if progress_callback is not None:
        progress_callback(
            {
                "status": "timeout",
                "detail": "no provider response detected before timeout",
                "elapsed_seconds": max(0, int(time.monotonic() - started_at)),
                "response_chars": 0,
            }
        )
    raise RuntimeError(f"No {provider_name(provider_id)} response was detected before timeout.")


def _latest_assistant_text(page, provider_id: ProviderId) -> str:
    texts = _assistant_texts(page, provider_id)
    return texts[-1] if texts else ""


def _should_replace_candidate(candidate: str, current_best: str) -> bool:
    if not candidate:
        return False
    if not current_best:
        return True
    candidate_key = _answer_key(candidate)
    current_key = _answer_key(current_best)
    return candidate_key != current_key and len(candidate_key) > len(current_key)


def _latest_new_assistant_text(page, provider_id: ProviderId, known_assistant_texts: list[str]) -> str:
    texts = _assistant_texts(page, provider_id)
    if not texts:
        return ""
    known = set(known_assistant_texts)
    if len(texts) > len(known_assistant_texts) and _answer_key(texts[-1]) not in known:
        return texts[-1]
    for text in reversed(texts):
        if _answer_key(text) not in known:
            return text
    return ""


def _prepare_answer_candidate(
    text: str,
    *,
    provider_id: ProviderId = "other",
    submitted_prompt: str = "",
    from_conversation_diff: bool = False,
) -> str:
    cleaned = _clean_answer(text)
    if from_conversation_diff:
        cleaned = _sanitize_conversation_diff(provider_id, cleaned, submitted_prompt=submitted_prompt)
    if submitted_prompt:
        cleaned = _remove_prompt_echo(cleaned, submitted_prompt)
    return cleaned.strip()


def _sanitize_conversation_diff(provider_id: ProviderId, candidate_text: str, *, submitted_prompt: str = "") -> str:
    candidate = (candidate_text or "").strip()
    if not candidate:
        return candidate

    profile = get_provider_profile(provider_id)
    lines = [line.strip() for line in candidate.splitlines()]

    if profile.conversation_diff_trim_after_last_prompt and submitted_prompt:
        prompt = " ".join((submitted_prompt or "").split()).strip()
        if prompt:
            last_prompt_index = -1
            for index, line in enumerate(lines):
                normalized_line = " ".join(line.split()).strip()
                if normalized_line == prompt or prompt in normalized_line:
                    last_prompt_index = index
            if last_prompt_index >= 0 and last_prompt_index + 1 < len(lines):
                lines = lines[last_prompt_index + 1 :]

    filtered_lines: list[str] = []
    for line in lines:
        if not line:
            if filtered_lines and filtered_lines[-1] != "":
                filtered_lines.append("")
            continue
        if line in profile.conversation_diff_drop_lines:
            continue
        if any(line.startswith(prefix) for prefix in profile.conversation_diff_drop_prefixes):
            continue
        if filtered_lines and line in profile.conversation_diff_stop_markers:
            break
        filtered_lines.append(line)

    while filtered_lines and filtered_lines[-1] == "":
        filtered_lines.pop()
    return "\n".join(filtered_lines).strip()


def _remove_prompt_echo(candidate_text: str, prompt_text: str) -> str:
    candidate = (candidate_text or "").strip()
    prompt = " ".join((prompt_text or "").split()).strip()
    if not candidate or not prompt:
        return candidate
    normalized_candidate = " ".join(candidate.split()).strip()
    if normalized_candidate.startswith(prompt):
        return normalized_candidate[len(prompt) :].strip()
    return candidate


def _assistant_texts(page, provider_id: ProviderId) -> list[str]:
    for selector in get_provider_profile(provider_id).assistant_selectors:
        locator = page.locator(selector)
        try:
            count = locator.count()
            if count <= 0:
                continue
            texts: list[str] = []
            for index in range(count):
                text = locator.nth(index).inner_text(timeout=1500).strip()
                if text:
                    texts.append(_clean_answer(text))
            if texts:
                return texts
        except Exception:
            continue
    return []


def _wait_for_submission_effect(page, input_box, before_text: str, before_url: str = "", timeout_seconds: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        current_value = _input_box_text(input_box)
        if current_value is not None and not current_value.strip():
            return True
        if before_url and str(getattr(page, "url", "")) != before_url:
            return True
        try:
            if _conversation_text(page) != before_text:
                return True
        except Exception:
            pass
        page.wait_for_timeout(400)
    return False


def _input_box_text(input_box) -> str | None:
    for method_name in ("input_value", "inner_text", "text_content"):
        method = getattr(input_box, method_name, None)
        if method is None:
            continue
        try:
            value = method(timeout=500)
        except TypeError:
            try:
                value = method()
            except Exception:
                continue
        except Exception:
            continue
        if value is not None:
            return str(value)
    return None


def _answer_key(text: str) -> str:
    return " ".join(_clean_answer(text).split()).strip().lower()


def _conversation_text(page) -> str:
    for selector in ["main", "[role='main']", "body"]:
        try:
            return page.locator(selector).inner_text(timeout=1500)
        except Exception:
            continue
    return ""


def _clean_answer(text: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    noise_markers = {
        "New chat",
        "Search chats",
        "Send",
        "You said:",
        "You said",
        "你说：",
        "ChatGPT 说：",
        "Gemini 说：",
        "展开",
        "收起",
        "正在思考",
        "Thinking",
        "停止回答",
    }
    noise_substrings = (
        "ChatGPT 也可能会犯错",
        "请核查重要信息",
        "查看 你的隐私选择",
        "查看你的隐私选择",
        "Gemini can make mistakes",
        "Gemini is AI and can make mistakes",
    )
    lines = [
        line
        for line in lines
        if line and line not in noise_markers and not any(marker in line for marker in noise_substrings)
    ]
    return "\n".join(lines).strip()


def _print_collection_progress(transport: str, provider_id: ProviderId, event: dict[str, object]) -> None:
    detail = str(event.get("detail") or "").replace("\t", " ").replace("\n", " ")
    parts = [
        "collection_progress",
        f"transport={transport}",
        f"provider={provider_id}",
        f"question={event.get('question_id', '')}",
        f"round={event.get('round', '')}",
        f"status={event.get('status', '')}",
        f"detail={detail}",
    ]
    if "elapsed_seconds" in event:
        parts.append(f"elapsed_seconds={event.get('elapsed_seconds')}")
    if "response_chars" in event:
        parts.append(f"response_chars={event.get('response_chars')}")
    print("\t".join(parts), flush=True)


def _read_json(url: str):
    with urlopen(url, timeout=3) as response:
        return json.loads(response.read().decode("utf-8"))
