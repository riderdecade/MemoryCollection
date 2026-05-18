import threading

from memorycollector.connectors.web import PROVIDER_URLS, WebAutomationConnector, _open_new_chat_page, _wait_for_input_box
from memorycollector.question_packs import MemoryQuestion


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


def test_deepseek_provider_uses_chat_domain():
    assert PROVIDER_URLS["deepseek"] == "https://chat.deepseek.com/"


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

    def fake_ask_question(self, page, question_text):
        asked_pages.append(page)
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
