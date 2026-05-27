import threading

from memorycollector.connectors.cdp import _assistant_texts, _ensure_new_chat, _fill_and_submit, _wait_for_input_box as _cdp_wait_for_input_box
from memorycollector.connectors.web import PROVIDER_URLS, WebAutomationConnector, _find_input_box, _open_new_chat_page, _wait_for_input_box
from memorycollector.question_packs import MemoryQuestion
from memorycollector.provider_profiles import get_provider_profile


DOMESTIC_WEB_MODEL_IDS = ("deepseek", "kimi", "doubao", "qwen", "yuanbao")


class FakeInputBox:
    def __init__(self):
        self.filled_text = ""
        self.pressed_keys = []

    def fill(self, text: str) -> None:
        self.filled_text = text

    def press(self, key: str) -> None:
        self.pressed_keys.append(key)


class FakePage:
    def __init__(self, url: str = "https://provider.test/new"):
        self.input_box = FakeInputBox()
        self.url = url
        self.goto_urls = []

    def wait_for_timeout(self, milliseconds: int) -> None:
        self.waited_ms = milliseconds

    def goto(self, url: str, wait_until: str = "domcontentloaded") -> None:
        self.goto_urls.append((url, wait_until))
        self.url = url


class FakeContextWithExistingPage:
    def __init__(self, page: FakePage):
        self.pages = [page]

    def new_page(self):
        raise Exception("BrowserContext.new_page: Protocol error (Target.createTarget): Failed to open a new tab")


class SyntheticElement:
    def __init__(self, page, kind: str, text: str = ""):
        self.page = page
        self.kind = kind
        self.text = text
        self.value = text

    def wait_for(self, state: str = "visible", timeout: int = 0):
        return None

    def bounding_box(self):
        return {"width": 320, "height": 48}

    def click(self):
        if self.kind == "send":
            self.page.submitted_prompts.append(self.page.input_element.value)
            self.page.input_element.value = ""
            self.page.conversation_text += "\nSubmitted prompt"
        if self.kind == "new_chat":
            self.page.new_chat_clicked = True

    def fill(self, text: str):
        self.value = text

    def press(self, key: str):
        if key == "Enter":
            self.page.submitted_prompts.append(self.value)
            self.value = ""
            self.page.conversation_text += "\nSubmitted prompt"

    def input_value(self, timeout: int = 0):
        return self.value

    def inner_text(self, timeout: int = 0):
        return self.text or self.value

    def text_content(self, timeout: int = 0):
        return self.inner_text(timeout=timeout)

    def is_enabled(self, timeout: int = 0):
        return True


class SyntheticLocator:
    def __init__(self, elements):
        self.elements = elements

    @property
    def first(self):
        return self.nth(0)

    @property
    def last(self):
        return self.nth(len(self.elements) - 1)

    def count(self):
        return len(self.elements)

    def nth(self, index: int):
        if not self.elements:
            raise RuntimeError("no synthetic element")
        return self.elements[index]

    def wait_for(self, state: str = "visible", timeout: int = 0):
        return self.nth(0).wait_for(state=state, timeout=timeout)

    def bounding_box(self):
        return self.nth(0).bounding_box()

    def click(self):
        return self.nth(0).click()

    def fill(self, text: str):
        return self.nth(0).fill(text)

    def press(self, key: str):
        return self.nth(0).press(key)

    def input_value(self, timeout: int = 0):
        return self.nth(0).input_value(timeout=timeout)

    def inner_text(self, timeout: int = 0):
        return self.nth(0).inner_text(timeout=timeout)

    def text_content(self, timeout: int = 0):
        return self.nth(0).text_content(timeout=timeout)

    def is_enabled(self, timeout: int = 0):
        return self.nth(0).is_enabled(timeout=timeout)


class SyntheticProviderPage:
    def __init__(self, provider_id: str):
        self.profile = get_provider_profile(provider_id)
        self.url = self.profile.start_url
        self.new_chat_clicked = False
        self.submitted_prompts = []
        self.conversation_text = "Existing page text"
        self.input_element = SyntheticElement(self, "input")
        self.send_element = SyntheticElement(self, "send", "Send")
        self.new_chat_element = SyntheticElement(self, "new_chat", "New chat")
        self.assistant_element = SyntheticElement(self, "assistant", "Durable memory answer from provider.")

    def locator(self, selector: str):
        if selector in self.profile.new_chat_selectors:
            return SyntheticLocator([self.new_chat_element])
        if selector in self.profile.input_selectors:
            return SyntheticLocator([self.input_element])
        if selector in self.profile.send_selectors:
            return SyntheticLocator([self.send_element])
        if selector in self.profile.assistant_selectors:
            return SyntheticLocator([self.assistant_element])
        if selector in {"main", "[role='main']", "body"}:
            return SyntheticLocator([SyntheticElement(self, "conversation", self.conversation_text)])
        return SyntheticLocator([])

    def wait_for_timeout(self, milliseconds: int):
        return None


class SelectorTrackingPage:
    def __init__(self, visible_selector: str):
        self.visible_selector = visible_selector
        self.input_element = SyntheticElement(self, "input")
        self.seen_selectors = []

    def locator(self, selector: str):
        self.seen_selectors.append(selector)
        if selector == self.visible_selector:
            return SyntheticLocator([self.input_element])
        return SyntheticLocator([])


def test_deepseek_provider_uses_chat_domain():
    assert PROVIDER_URLS["deepseek"] == "https://chat.deepseek.com/"


def test_domestic_provider_profiles_pass_synthetic_cdp_source_and_target_contracts():
    for provider_id in DOMESTIC_WEB_MODEL_IDS:
        page = SyntheticProviderPage(provider_id)

        _ensure_new_chat(page, provider_id)
        input_box = _cdp_wait_for_input_box(page, provider_id, timeout_seconds=0.2, heartbeat_seconds=99)
        _fill_and_submit(page, input_box, "memory handoff prompt", provider_id)
        answers = _assistant_texts(page, provider_id)

        assert page.new_chat_clicked is True
        assert page.submitted_prompts == ["memory handoff prompt"]
        assert answers == ["Durable memory answer from provider."]


def test_web_connector_uses_provider_profile_input_selectors_for_domestic_models():
    for provider_id in ("kimi", "doubao"):
        expected_selector = get_provider_profile(provider_id).input_selectors[0]
        page = SelectorTrackingPage(expected_selector)

        result = _find_input_box(page, provider_id)

        assert result is page.input_element
        assert page.seen_selectors[0] == expected_selector


def test_web_connector_question_collection_uses_provider_profile_input_selectors(tmp_path):
    connector = WebAutomationConnector(tmp_path)
    page = SyntheticProviderPage("kimi")

    answer = connector._ask_question(page, "What memory is saved?", provider_id="kimi")

    assert page.submitted_prompts == ["What memory is saved?"]
    assert "Submitted prompt" in answer


def test_wait_for_input_box_retries_until_input_is_available():
    calls = {"count": 0}

    def finder():
        calls["count"] += 1
        if calls["count"] < 3:
            raise RuntimeError("Could not find a visible chat input. Log in first, then retry.")
        return "input-box"

    now = {"value": 0.0}

    def monotonic():
        return now["value"]

    def sleep(seconds: float):
        now["value"] += seconds

    result = _wait_for_input_box(finder, timeout_seconds=5.0, poll_interval_seconds=1.0, monotonic=monotonic, sleep=sleep)

    assert result == "input-box"
    assert calls["count"] == 3


def test_wait_for_input_box_raises_after_timeout():
    def finder():
        raise RuntimeError("Could not find a visible chat input. Log in first, then retry.")

    now = {"value": 0.0}

    def monotonic():
        return now["value"]

    def sleep(seconds: float):
        now["value"] += seconds

    try:
        _wait_for_input_box(finder, timeout_seconds=2.0, poll_interval_seconds=1.0, monotonic=monotonic, sleep=sleep)
    except RuntimeError as error:
        assert "Log in first" in str(error)
    else:
        raise AssertionError("Expected RuntimeError when input never becomes available")


def test_inject_prompt_starts_new_chat_before_sending(tmp_path, monkeypatch):
    connector = WebAutomationConnector(tmp_path)
    fake_context = object()
    fake_page = FakePage()
    connector._context = fake_context
    opened = {}

    def fake_open_new_chat_page(context, provider_id):
        opened["context"] = context
        opened["provider_id"] = provider_id
        return fake_page

    monkeypatch.setattr("memorycollector.connectors.web._open_new_chat_page", fake_open_new_chat_page)
    monkeypatch.setattr("memorycollector.connectors.web._wait_for_input_box", lambda finder: fake_page.input_box)

    result = connector.inject_prompt("gemini", "continuity package")

    assert opened == {"context": fake_context, "provider_id": "gemini"}
    assert fake_page.input_box.filled_text == "continuity package"
    assert fake_page.input_box.pressed_keys == ["Enter"]
    assert result["new_chat"] is True


def test_collect_question_pack_starts_new_chat_before_asking(tmp_path, monkeypatch):
    connector = WebAutomationConnector(tmp_path)
    fake_context = object()
    fake_page = FakePage()
    connector._context = fake_context
    opened = {}
    asked_pages = []

    def fake_open_new_chat_page(context, provider_id):
        opened["context"] = context
        opened["provider_id"] = provider_id
        return fake_page

    asked_provider_ids = []

    def fake_ask_question(self, page, question_text, provider_id="other"):
        asked_pages.append(page)
        asked_provider_ids.append(provider_id)
        return (
            f"Detailed answer to {question_text} with enough context, constraints, and specific facts "
            "to count as a complete memory response."
        )

    monkeypatch.setattr("memorycollector.connectors.web._open_new_chat_page", fake_open_new_chat_page)
    monkeypatch.setattr("memorycollector.connectors.web._wait_for_input_box", lambda finder: fake_page.input_box)
    monkeypatch.setattr(WebAutomationConnector, "_ask_question", fake_ask_question)

    responses = connector.collect_question_pack(
        "deepseek",
        [MemoryQuestion(id="identity_profile", order=1, category="identity", text="question")],
    )

    assert opened == {"context": fake_context, "provider_id": "deepseek"}
    assert asked_pages == [fake_page]
    assert asked_provider_ids == ["deepseek"]
    assert responses[0].answer_text.startswith("Detailed answer to question")


def test_open_new_chat_page_reuses_provider_page_when_new_tab_fails(monkeypatch):
    existing_page = FakePage(url="https://chat.deepseek.com/a/chat/s/existing")
    context = FakeContextWithExistingPage(existing_page)
    ensured = {}

    def fake_ensure_new_chat(page, provider_id):
        ensured["page"] = page
        ensured["provider_id"] = provider_id

    monkeypatch.setattr("memorycollector.connectors.web._ensure_new_chat", fake_ensure_new_chat)

    page = _open_new_chat_page(context, "deepseek")

    assert page is existing_page
    assert existing_page.goto_urls == [(PROVIDER_URLS["deepseek"], "domcontentloaded")]
    assert ensured == {"page": existing_page, "provider_id": "deepseek"}


def test_connector_runs_browser_operations_on_one_dedicated_thread(tmp_path, monkeypatch):
    connector = WebAutomationConnector(tmp_path)
    browser_thread_ids = []
    caller_thread_ids = []
    errors = []
    lock = threading.Lock()

    class FakeContext:
        def new_page(self):
            with lock:
                browser_thread_ids.append(threading.get_ident())
            return FakePage()

    def fake_ensure_context(self):
        return FakeContext()

    monkeypatch.setattr(WebAutomationConnector, "_ensure_context", fake_ensure_context)

    def open_provider_from_thread():
        with lock:
            caller_thread_ids.append(threading.get_ident())
        try:
            connector.open_provider("gemini")
        except Exception as error:
            errors.append(error)

    callers = [threading.Thread(target=open_provider_from_thread) for _ in range(2)]
    for caller in callers:
        caller.start()
    for caller in callers:
        caller.join(timeout=5)

    connector.close()

    assert errors == []
    assert len(browser_thread_ids) == 2
    assert len(set(browser_thread_ids)) == 1
    assert set(browser_thread_ids).isdisjoint(caller_thread_ids)


def test_open_provider_recreates_context_when_browser_was_closed(tmp_path, monkeypatch):
    connector = WebAutomationConnector(tmp_path)

    class ClosedContext:
        def new_page(self):
            raise Exception("BrowserContext.new_page: Target page, context or browser has been closed")

        def close(self):
            pass

    class FreshContext:
        def __init__(self):
            self.new_page_calls = 0

        def new_page(self):
            self.new_page_calls += 1
            return FakePage()

        def close(self):
            pass

    fresh_context = FreshContext()
    contexts = [ClosedContext(), fresh_context]

    def fake_ensure_context(self):
        if self._context is None:
            self._context = contexts.pop(0)
        return self._context

    monkeypatch.setattr(WebAutomationConnector, "_ensure_context", fake_ensure_context)

    result = connector.open_provider("gemini")

    connector.close()

    assert result["ok"] is True
    assert result["provider_id"] == "gemini"
    assert fresh_context.new_page_calls == 1
