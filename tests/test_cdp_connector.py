import pytest
from types import SimpleNamespace

from memorycollector.connectors import cdp
from memorycollector.connectors.cdp import CdpAutomationConnector, _ensure_new_chat, _fill_and_submit, _wait_for_latest_answer


class FakeElementLocator:
    def __init__(self, page, selector: str, index: int | None = None):
        self.page = page
        self.selector = selector
        self.index = index

    @property
    def first(self):
        return self

    @property
    def last(self):
        return self

    def nth(self, index: int):
        return FakeElementLocator(self.page, self.selector, index)

    def wait_for(self, state: str = "visible", timeout: int = 0):
        if self.page.fail_all_waits:
            raise RuntimeError("not found")

    def bounding_box(self):
        if self.page.fail_all_waits:
            return None
        return {"width": 100, "height": 30}

    def click(self):
        if self.page.fail_all_waits:
            raise RuntimeError("not found")
        self.page.clicked_selectors.append(self.selector)
        if "send" in self.selector.lower() and not getattr(self.page, "button_click_does_not_submit", False):
            self.page.submitted = True

    def fill(self, text: str):
        self.page.input_text = text

    def press(self, key: str):
        self.page.pressed_keys.append(key)
        if key == "Enter":
            self.page.submitted = True

    def input_value(self, timeout: int = 0) -> str:
        return "" if self.page.submitted else self.page.input_text

    def count(self) -> int:
        if self.selector in {"[data-message-author-role='assistant']", "article"}:
            return 1 if self.page.ticks < 5 else 2
        return 0

    def inner_text(self, timeout: int = 0) -> str:
        if self.selector in {"main", "[role='main']", "body"}:
            if getattr(self.page, "conversation_includes_draft", False) and self.page.input_text and not self.page.submitted:
                return self.page.before_text + "\n" + self.page.input_text
            if self.page.submitted and not self.page.emit_new_answer:
                return self.page.before_text + "\n" + getattr(self.page, "conversation_delta", "user submitted prompt")
            if self.page.ticks < 5 or not self.page.emit_new_answer:
                return self.page.before_text
            return self.page.before_text + "\n" + getattr(self.page, "conversation_new_answer", self.page.new_answer)
        if self.selector in {"[data-message-author-role='assistant']", "article"}:
            if not self.page.emit_new_answer:
                return self.page.old_answer
            if self.index == 1 or self.page.ticks >= 5:
                return self.page.new_answer
            return self.page.old_answer
        return ""


class FakeCdpPage:
    def __init__(self):
        self.url = "https://chatgpt.com/"
        self.ticks = 0
        self.now = 0.0
        self.old_answer = "old assistant answer with enough detail to look complete"
        self.new_answer = "new assistant answer with saved memory details and concrete coverage"
        self.before_text = "user prompt\n" + self.old_answer
        self.fail_all_waits = False
        self.emit_new_answer = True
        self.submitted = False
        self.input_text = ""
        self.pressed_keys: list[str] = []
        self.clicked_selectors: list[str] = []
        self.button_click_does_not_submit = False
        self.conversation_includes_draft = False

    def locator(self, selector: str):
        return FakeElementLocator(self, selector)

    def goto(self, url: str, wait_until: str = ""):
        self.url = url

    def wait_for_timeout(self, milliseconds: int):
        self.ticks += 1
        self.now += milliseconds / 1000.0


class FakeCdpContext:
    def __init__(self, page: FakeCdpPage):
        self.page = page
        self.pages = [page]

    def new_page(self):
        return self.page


class FakeGeminiImportLocator:
    def __init__(self, page, selector: str, index: int | None = None):
        self.page = page
        self.selector = selector
        self.index = index

    @property
    def first(self):
        return self

    @property
    def last(self):
        return self

    def nth(self, index: int):
        return FakeGeminiImportLocator(self.page, self.selector, index)

    def count(self) -> int:
        if "textarea" in self.selector:
            return 0 if self.page.hide_textarea else 1
        if "button" in self.selector and ("Add" in self.selector or self.selector == "button"):
            return 1
        return 0

    def wait_for(self, state: str = "visible", timeout: int = 0):
        if "textarea" in self.selector and self.page.hide_textarea:
            raise RuntimeError("textarea not visible")

    def bounding_box(self):
        if "textarea" in self.selector:
            return {"width": 760, "height": 42}
        if "button" in self.selector:
            return {"width": 130, "height": 48}
        return None

    def click(self):
        self.page.clicked_selectors.append(self.selector)
        if "button" in self.selector:
            self.page.clicked_add_memory = True
            self.page.url = "https://gemini.google.com/app"

    def fill(self, text: str):
        self.page.import_text = text

    def input_value(self, timeout: int = 0) -> str:
        return self.page.import_text

    def inner_text(self, timeout: int = 0) -> str:
        if "button" in self.selector:
            return "Add memory"
        return self.page.import_text

    def is_enabled(self, timeout: int = 0) -> bool:
        return True


class FakeGeminiImportPage:
    def __init__(self):
        self.url = "https://gemini.google.com/import"
        self.import_text = ""
        self.hide_textarea = False
        self.clicked_add_memory = False
        self.clicked_selectors: list[str] = []

    def locator(self, selector: str):
        return FakeGeminiImportLocator(self, selector)

    def goto(self, url: str, wait_until: str = ""):
        self.url = url

    def bring_to_front(self):
        pass

    def wait_for_load_state(self, state: str, timeout: int = 0):
        pass

    def wait_for_timeout(self, milliseconds: int):
        pass


class FakeGeminiImportContext:
    def __init__(self, page: FakeGeminiImportPage):
        self.page = page
        self.pages = [page]

    def new_page(self):
        return self.page


class FakeInputBox:
    def __init__(self):
        self.text = ""
        self.pressed_keys: list[str] = []

    def click(self):
        pass

    def fill(self, text: str):
        self.text = text

    def press(self, key: str):
        self.pressed_keys.append(key)

    def input_value(self, timeout: int = 0) -> str:
        return self.text

    def inner_text(self, timeout: int = 0) -> str:
        return self.text


class DraftEchoInputBox(FakeInputBox):
    def __init__(self, page: FakeCdpPage):
        super().__init__()
        self.page = page

    def fill(self, text: str):
        super().fill(text)
        self.page.input_text = text


def test_cdp_wait_for_latest_answer_ignores_old_assistant_text(monkeypatch):
    page = FakeCdpPage()
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)

    answer = _wait_for_latest_answer(page, "chatgpt", page.before_text, timeout_seconds=20.0)

    assert answer == page.new_answer


def test_cdp_wait_for_latest_answer_emits_waiting_heartbeats(monkeypatch):
    page = FakeCdpPage()
    events: list[dict[str, object]] = []
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)

    answer = _wait_for_latest_answer(
        page,
        "chatgpt",
        page.before_text,
        timeout_seconds=20.0,
        progress_callback=events.append,
        heartbeat_seconds=3.0,
    )

    assert answer == page.new_answer
    statuses = [str(event["status"]) for event in events]
    assert "waiting" in statuses
    assert "response_seen" in statuses
    assert "response_stable" in statuses
    assert all("answer" not in event for event in events)


def test_cdp_wait_for_latest_answer_does_not_toggle_between_short_and_long_candidates(monkeypatch):
    page = FakeCdpPage()
    page.new_answer = "short assistant selector answer with enough concrete memory detail"
    page.conversation_new_answer = page.new_answer + "\nextra rendered response text from the conversation container"
    events: list[dict[str, object]] = []
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)

    answer = _wait_for_latest_answer(
        page,
        "chatgpt",
        page.before_text,
        timeout_seconds=20.0,
        progress_callback=events.append,
        heartbeat_seconds=3.0,
    )

    assert "extra rendered response text" in answer
    assert events[-1]["status"] == "response_stable"


def test_cdp_wait_for_latest_answer_rejects_prompt_echo_diff(monkeypatch):
    page = FakeCdpPage()
    page.emit_new_answer = False
    page.submitted = True
    page.conversation_delta = """
List every user memory or personalization item you have already saved about me.
展开
正在思考
Thinking
ChatGPT 也可能会犯错。请核查重要信息。查看 你的隐私选择。
"""
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)

    with pytest.raises(RuntimeError, match="response"):
        _wait_for_latest_answer(
            page,
            "chatgpt",
            page.before_text,
            timeout_seconds=5.0,
            submitted_prompt="List every user memory or personalization item you have already saved about me.",
            allow_conversation_diff=True,
            heartbeat_seconds=2.0,
        )


def test_cdp_wait_for_latest_answer_sanitizes_doubao_conversation_diff(monkeypatch):
    page = FakeCdpPage()
    page.emit_new_answer = False
    page.submitted = True
    page.conversation_delta = """
回复ALPHA
内容由豆包 AI 生成，请仔细甄别
下载电脑版
Reply with exactly ALPHA and nothing else.
ALPHA
快速
超能模式
Beta
PPT 生成
AI 表格
图像生成
更多
"""
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)

    answer = _wait_for_latest_answer(
        page,
        "doubao",
        page.before_text,
        timeout_seconds=5.0,
        submitted_prompt="Reply with exactly ALPHA and nothing else.",
        allow_conversation_diff=True,
        heartbeat_seconds=2.0,
    )

    assert answer == "ALPHA"


def test_cdp_collect_question_pack_reports_submit_wait_and_completion(monkeypatch):
    page = FakeCdpPage()
    events: list[dict[str, object]] = []
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)
    connector = CdpAutomationConnector(progress_callback=events.append)

    responses = connector._collect_question_pack_in_context(
        FakeCdpContext(page),
        "chatgpt",
        [SimpleNamespace(id="memory_index", text="List saved memory details.")],
    )

    assert responses[0].status == "completed"
    statuses = [str(event["status"]) for event in events]
    assert "submitting" in statuses
    assert "submitted" in statuses
    assert "waiting" in statuses
    assert "response_seen" in statuses
    assert "completed" in statuses


def test_cdp_collect_question_pack_uses_doubao_conversation_diff_fallback(monkeypatch):
    page = FakeCdpPage()
    page.emit_new_answer = False
    expected_answer = "A durable preference is that MemoryCollector migrations must preserve structured continuity."
    page.conversation_delta = """
回复结构化连续性偏好
内容由豆包 AI 生成，请仔细甄别
下载电脑版
Summarize one durable preference in a full sentence.
A durable preference is that MemoryCollector migrations must preserve structured continuity.
快速
超能模式
Beta
PPT 生成
AI 表格
图像生成
更多
"""
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)
    connector = CdpAutomationConnector()

    responses = connector._collect_question_pack_in_context(
        FakeCdpContext(page),
        "doubao",
        [SimpleNamespace(id="memory_index", text="Summarize one durable preference in a full sentence.")],
    )

    assert responses[0].status == "completed"
    assert responses[0].answer_text == expected_answer


def test_cdp_inject_prompt_reports_page_and_input_readiness(monkeypatch):
    page = FakeCdpPage()
    events: list[dict[str, object]] = []
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)
    connector = CdpAutomationConnector(progress_callback=events.append)

    result = connector._inject_prompt_in_context(FakeCdpContext(page), "chatgpt", "memory transfer prompt")

    assert result["ok"] is True
    statuses = [str(event["status"]) for event in events]
    assert "opening" in statuses
    assert "opened" in statuses
    assert "new_chat_checking" in statuses
    assert "new_chat_ready" in statuses
    assert "input_waiting" in statuses
    assert "input_ready" in statuses
    assert "submitted" in statuses
    assert "response_stable" in statuses
    assert all(event.get("stage") == "target_inject" for event in events)


def test_cdp_inject_prompt_accepts_conversation_diff_when_assistant_selectors_do_not_change(monkeypatch):
    page = FakeCdpPage()
    page.emit_new_answer = False
    page.conversation_delta = "target provider acknowledged the memory import and saved durable preferences"
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)
    connector = CdpAutomationConnector()

    result = connector._inject_prompt_in_context(FakeCdpContext(page), "doubao", "memory transfer prompt")

    assert result["ok"] is True
    assert result["provider_id"] == "doubao"
    assert result["ack_chars"] >= len("target provider acknowledged the memory import")


def test_cdp_ensure_new_chat_raises_when_existing_chat_cannot_be_cleared():
    page = FakeCdpPage()
    page.fail_all_waits = True

    with pytest.raises(RuntimeError, match="new chat"):
        _ensure_new_chat(page, "chatgpt")


def test_cdp_fill_and_submit_raises_when_prompt_is_not_submitted():
    page = FakeCdpPage()
    page.fail_all_waits = True
    page.emit_new_answer = False
    input_box = FakeInputBox()

    with pytest.raises(RuntimeError, match="submit"):
        _fill_and_submit(page, input_box, "memory transfer prompt")

    assert input_box.pressed_keys == ["Enter"]


def test_cdp_fill_and_submit_skips_enter_fallback_for_gemini_and_claude(monkeypatch):
    for provider_id in ["gemini", "claude"]:
        page = FakeCdpPage()
        page.fail_all_waits = True
        page.emit_new_answer = False
        input_box = FakeInputBox()
        times = iter([0.0, 9.0])
        monkeypatch.setattr(cdp.time, "monotonic", lambda: next(times, 100.0))

        with pytest.raises(RuntimeError, match="submit"):
            _fill_and_submit(page, input_box, "memory transfer prompt", provider_id)

        assert input_box.pressed_keys == []


def test_cdp_fill_and_submit_does_not_treat_draft_text_as_submission(monkeypatch):
    page = FakeCdpPage()
    page.emit_new_answer = False
    page.button_click_does_not_submit = True
    page.conversation_includes_draft = True
    input_box = DraftEchoInputBox(page)
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)

    with pytest.raises(RuntimeError, match="submit"):
        _fill_and_submit(page, input_box, "memory transfer prompt", "gemini")

    assert page.clicked_selectors
    assert input_box.pressed_keys == []


def test_cdp_inject_prompt_requires_new_assistant_ack(monkeypatch):
    page = FakeCdpPage()
    page.emit_new_answer = False
    page.conversation_delta = "memory transfer prompt"
    monkeypatch.setattr(cdp.time, "monotonic", lambda: page.now)
    connector = CdpAutomationConnector()

    with pytest.raises(RuntimeError, match="response"):
        connector._inject_prompt_in_context(FakeCdpContext(page), "chatgpt", "memory transfer prompt")


def test_cdp_import_settings_memory_uses_visible_gemini_import_textarea():
    page = FakeGeminiImportPage()
    connector = CdpAutomationConnector()

    result = connector._import_settings_memory_in_context(
        FakeGeminiImportContext(page),
        "gemini",
        "stable durable memory item",
    )

    assert result["ok"] is True
    assert result["url"] == "https://gemini.google.com/app"
    assert result["import_chars"] == len("stable durable memory item")
    assert page.import_text == "stable durable memory item"
    assert page.clicked_add_memory is True


def test_cdp_import_settings_memory_requires_visible_import_textarea():
    page = FakeGeminiImportPage()
    page.hide_textarea = True
    connector = CdpAutomationConnector()

    with pytest.raises(RuntimeError, match="USER_ACTION_REQUIRED"):
        connector._import_settings_memory_in_context(
            FakeGeminiImportContext(page),
            "gemini",
            "stable durable memory item",
        )