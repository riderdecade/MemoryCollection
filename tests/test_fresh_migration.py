import json
import re
from datetime import datetime, timezone

import pytest

from memorycollection.freshness import validate_fresh_snapshot_for_run
from memorycollection.question_packs import get_question_pack
from memorycollection.models import MemorySnapshot
from memorycollection.storage import JsonSnapshotStore
from memorycollection.transports import (
    OpenCliTransport,
    TransportAttempt,
    _extract_chatgpt_latest_assistant_answer_from_html,
    _extract_gemini_latest_assistant_answer_from_html,
    _looks_like_completed_browser_answer,
    _sanitize_browser_answer,
    choose_transport,
)


def _snapshot(metadata: dict) -> MemorySnapshot:
    return MemorySnapshot(
        id="snap-1",
        source_provider="gemini",
        capture_method="web_automation",
        title="Gemini memory sweep",
        raw_text="fresh memory",
        summary="fresh memory",
        tags=["automation"],
        created_at="2026-05-16T08:05:00+00:00",
        metadata=metadata,
    )


def _apply_eval_script(script: str, typed_value: dict[str, str]) -> str:
    next_value_match = re.search(r"const nextValue = (.*?);", script, re.DOTALL)
    if next_value_match:
        typed_value["text"] = json.loads(next_value_match.group(1))
        return typed_value["text"]
    chunk_match = re.search(r"const chunk = (.*?);", script, re.DOTALL)
    if chunk_match:
        typed_value["text"] += json.loads(chunk_match.group(1))
        return typed_value["text"]
    return typed_value["text"]


def test_validate_fresh_snapshot_accepts_current_run_snapshot():
    snapshot = _snapshot(
        {
            "migration_run_id": "run-123",
            "collection_started_at": "2026-05-16T08:01:00+00:00",
        }
    )

    validate_fresh_snapshot_for_run(
        snapshot,
        migration_run_id="run-123",
        migration_started_at=datetime(2026, 5, 16, 8, 0, tzinfo=timezone.utc),
    )


def test_validate_fresh_snapshot_rejects_older_or_wrong_run_snapshot():
    older = _snapshot(
        {
            "migration_run_id": "run-123",
            "collection_started_at": "2026-05-16T07:59:59+00:00",
        }
    )
    wrong_run = _snapshot(
        {
            "migration_run_id": "run-older",
            "collection_started_at": "2026-05-16T08:01:00+00:00",
        }
    )

    with pytest.raises(ValueError, match="older than the current migration"):
        validate_fresh_snapshot_for_run(
            older,
            migration_run_id="run-123",
            migration_started_at=datetime(2026, 5, 16, 8, 0, tzinfo=timezone.utc),
        )

    with pytest.raises(ValueError, match="does not belong to current migration"):
        validate_fresh_snapshot_for_run(
            wrong_run,
            migration_run_id="run-123",
            migration_started_at=datetime(2026, 5, 16, 8, 0, tzinfo=timezone.utc),
        )


def test_opencli_transport_records_unavailable_binary():
    transport = OpenCliTransport(binary_finder=lambda _: None)

    attempt = transport.probe()

    assert attempt.name == "opencli"
    assert attempt.ok is False
    assert "not found" in attempt.reason


def test_opencli_transport_replaces_invalid_output_bytes():
    calls = []

    def fake_runner(command, **kwargs):
        calls.append((command, kwargs))
        stdout = "[]" if command[1:3] == ["list", "-f"] else "ok"
        return type(
            "Result",
            (),
            {
                "returncode": 0,
                "stdout": stdout,
                "stderr": "",
            },
        )()

    transport = OpenCliTransport(
        binary_finder=lambda _: "opencli",
        command_runner=fake_runner,
        browser_textbox_wait_seconds=0.01,
        browser_textbox_poll_seconds=0.001,
    )

    transport.probe()
    transport._run_ask("deepseek", "hello", new_chat=True)
    transport._run_browser("session", "open", "https://example.test")

    assert len(calls) == 3
    for _, kwargs in calls:
        assert kwargs["text"] is True
        assert kwargs["encoding"] == "utf-8"
        assert kwargs["errors"] == "replace"


def test_opencli_transport_collects_questions_with_new_chat_first():
    calls = []

    def fake_runner(command, **kwargs):
        calls.append(command)
        return type(
            "Result",
            (),
            {
                "returncode": 0,
                "stdout": "The saved memory includes stable user preferences, tool choices, working style, and recurring project context with enough detail to pass validation.",
                "stderr": "",
            },
        )()

    pack = get_question_pack("deepseek")
    transport = OpenCliTransport(
        binary_finder=lambda _: "opencli",
        command_runner=fake_runner,
        browser_answer_poll_seconds=0.0,
        browser_answer_min_settle_seconds=0.0,
    )

    responses = transport.collect_question_pack("deepseek", pack.questions[:2])

    assert [response.status for response in responses] == ["completed", "completed"]
    assert calls[0][:4] == ["opencli", "deepseek", "ask", pack.questions[0].text]
    assert "--new" in calls[0]
    assert calls[0][calls[0].index("--new") + 1] == "true"
    assert calls[1][calls[1].index("--new") + 1] == "false"


def test_opencli_transport_collects_chatgpt_questions_via_browser_sequentially():
    calls = []
    typed_value = {"text": ""}
    main_html_responses = [
        "<main><section data-testid='conversation-turn-1'><h4>你说：</h4><div>问题一</div></section></main>",
        "<main><section data-testid='conversation-turn-1'><h4>你说：</h4><div>问题一</div></section><section data-testid='conversation-turn-2'><h4>ChatGPT 说：</h4><div><button>已思考 3s</button><p>回答一（部分）</p></div></section></main>",
        "<main><section data-testid='conversation-turn-1'><h4>你说：</h4><div>问题一</div></section><section data-testid='conversation-turn-2'><h4>ChatGPT 说：</h4><div><button>已思考 8s</button><p>回答一（完整且足够详细，包含长期偏好、技术栈和项目背景）</p></div></section></main>",
        "<main><section data-testid='conversation-turn-1'><h4>你说：</h4><div>问题一</div></section><section data-testid='conversation-turn-2'><h4>ChatGPT 说：</h4><div><button>已思考 8s</button><p>回答一（完整且足够详细，包含长期偏好、技术栈和项目背景）</p></div></section></main>",
        "<main><section data-testid='conversation-turn-1'><h4>你说：</h4><div>问题一</div></section><section data-testid='conversation-turn-2'><h4>ChatGPT 说：</h4><div><button>已思考 8s</button><p>回答一（完整且足够详细，包含长期偏好、技术栈和项目背景）</p></div></section></main>",
        "<main><section data-testid='conversation-turn-1'><h4>你说：</h4><div>问题一</div></section><section data-testid='conversation-turn-2'><h4>ChatGPT 说：</h4><div><button>已思考 8s</button><p>回答一（完整且足够详细，包含长期偏好、技术栈和项目背景）</p></div></section></main>",
        "<main><section data-testid='conversation-turn-1'><h4>你说：</h4><div>问题一</div></section><section data-testid='conversation-turn-2'><h4>ChatGPT 说：</h4><div><button>已思考 8s</button><p>回答一（完整且足够详细，包含长期偏好、技术栈和项目背景）</p></div></section><section data-testid='conversation-turn-3'><h4>你说：</h4><div>问题二</div></section><section data-testid='conversation-turn-4'><h4>ChatGPT 说：</h4><div><button>已思考 2s</button><p>回答二（完整且足够详细，包含约束、环境和持续项目）</p></div></section></main>",
        "<main><section data-testid='conversation-turn-1'><h4>你说：</h4><div>问题一</div></section><section data-testid='conversation-turn-2'><h4>ChatGPT 说：</h4><div><button>已思考 8s</button><p>回答一（完整且足够详细，包含长期偏好、技术栈和项目背景）</p></div></section><section data-testid='conversation-turn-3'><h4>你说：</h4><div>问题二</div></section><section data-testid='conversation-turn-4'><h4>ChatGPT 说：</h4><div><button>已思考 2s</button><p>回答二（完整且足够详细，包含约束、环境和持续项目）</p></div></section></main>",
        "<main><section data-testid='conversation-turn-1'><h4>你说：</h4><div>问题一</div></section><section data-testid='conversation-turn-2'><h4>ChatGPT 说：</h4><div><button>已思考 8s</button><p>回答一（完整且足够详细，包含长期偏好、技术栈和项目背景）</p></div></section><section data-testid='conversation-turn-3'><h4>你说：</h4><div>问题二</div></section><section data-testid='conversation-turn-4'><h4>ChatGPT 说：</h4><div><button>已思考 2s</button><p>回答二（完整且足够详细，包含约束、环境和持续项目）</p></div></section></main>",
    ]

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "chatgpt-browser-collect", "open"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"url":"https://chatgpt.com/"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "chatgpt-browser-collect", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "chatgpt-browser-collect", "fill"]:
            typed_value["text"] = command[-1]
            return type("Result", (), {"returncode": 0, "stdout": '{"filled":true,"verified":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "chatgpt-browser-collect", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "chatgpt-browser-collect", "get"] and len(command) >= 5 and command[4] in {"value", "text"}:
            return type(
                "Result",
                (),
                {"returncode": 0, "stdout": '{"value":"' + typed_value["text"].replace("\n", "\\n") + '"}', "stderr": ""},
            )()
        if command[:4] == ["opencli", "browser", "chatgpt-browser-collect", "keys"]:
            typed_value["text"] = ""
            return type("Result", (), {"returncode": 0, "stdout": '{"pressed":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "chatgpt-browser-collect", "get"]:
            html = main_html_responses.pop(0)
            return type("Result", (), {"returncode": 0, "stdout": html, "stderr": ""})()
        raise AssertionError(command)

    pack = get_question_pack("chatgpt")
    transport = OpenCliTransport(
        binary_finder=lambda _: "opencli",
        command_runner=fake_runner,
        browser_answer_poll_seconds=0.0,
        browser_answer_min_settle_seconds=0.0,
    )

    responses = transport.collect_question_pack("chatgpt", pack.questions[:2])

    assert [response.status for response in responses] == ["completed", "completed"]
    eval_indices = [index for index, command in enumerate(calls) if command[:4] == ["opencli", "browser", "chatgpt-browser-collect", "eval"]]
    assert len(eval_indices) >= 2
    assert any(command[:4] == ["opencli", "browser", "chatgpt-browser-collect", "get"] for command in calls)


def test_opencli_transport_extracts_chatgpt_saved_memories_from_settings():
    calls = []

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "open"]:
            return type(
                "Result",
                (),
                {"returncode": 0, "stdout": '{"url":"https://chatgpt.com/#settings/Personalization"}', "stderr": ""},
            )()
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "get"] and "html" in command:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": (
                        '<div class="min-w-0 flex-initial py-2 text-sm leading-[18px] [overflow-wrap:anywhere] whitespace-pre-wrap">'
                        "Communication/work preferences: prefers high-information-density, precise answers."
                        "</div>"
                        '<div class="min-w-0 flex-initial py-2 text-sm leading-[18px] [overflow-wrap:anywhere] whitespace-pre-wrap">'
                        "Technical stack and tools: Python, PyTorch, Windows-first workflow."
                        "</div>"
                    ),
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "get"]:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": (
                        '{"value":"保存的记忆\\n'
                        'Communication/work preferences: prefers high-information-density, precise answers.\\n'
                        'Technical stack and tools: Python, PyTorch, Windows-first workflow.\\n'
                        '搜索\\n排序"}'
                    ),
                    "stderr": "",
                },
            )()
        raise AssertionError(command)

    transport = OpenCliTransport(
        binary_finder=lambda _: "opencli",
        command_runner=fake_runner,
        browser_textbox_wait_seconds=0.01,
        browser_textbox_poll_seconds=0.001,
    )

    result = transport.extract_saved_memories_from_settings("chatgpt", session_name="mc-chatgpt-settings")

    assert result["ok"] is True
    assert result["provider_id"] == "chatgpt"
    assert result["entries"] == [
        "Communication/work preferences: prefers high-information-density, precise answers.",
        "Technical stack and tools: Python, PyTorch, Windows-first workflow.",
    ]
    assert "Manage memories" in result["checked_entries"]
    assert calls[0][:4] == ["opencli", "browser", "mc-chatgpt-settings", "open"]


def test_opencli_transport_extracts_chatgpt_saved_memories_from_localized_manage_button():
    calls = []

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "open"]:
            return type(
                "Result",
                (),
                {"returncode": 0, "stdout": '{"url":"https://chatgpt.com/#settings/Personalization"}', "stderr": ""},
            )()
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "click"] and "--name" in command:
            return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "not found"})()
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "find"]:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"102","role":"button","text":"管理","visible":true,"attrs":{"aria-label":"管理记忆"}}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "get"] and "html" in command:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": (
                        '<div class="min-w-0 flex-initial py-2 text-sm leading-[18px] [overflow-wrap:anywhere] whitespace-pre-wrap">'
                        "Communication/work preferences: precise, rigorous."
                        "</div>"
                    ),
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "get"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"value":"Communication/work preferences: precise, rigorous."}', "stderr": ""})()
        raise AssertionError(command)

    transport = OpenCliTransport(
        binary_finder=lambda _: "opencli",
        command_runner=fake_runner,
        browser_textbox_wait_seconds=0.01,
        browser_textbox_poll_seconds=0.001,
    )

    result = transport.extract_saved_memories_from_settings("chatgpt", session_name="mc-chatgpt-settings")

    assert result["ok"] is True
    assert result["entries"] == ["Communication/work preferences: precise, rigorous."]
    assert any(command[:4] == ["opencli", "browser", "mc-chatgpt-settings", "find"] for command in calls)


def test_opencli_transport_returns_user_action_for_gemini_settings_import_when_controls_missing():
    calls = []

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "open"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"url":"https://gemini.google.com/app"}', "stderr": ""})()
        return type(
            "Result",
            (),
            {
                "returncode": 1,
                "stdout": '{"error":{"code":"semantic_not_found","message":"Semantic locator matched 0 elements"}}',
                "stderr": "",
            },
        )()

    transport = OpenCliTransport(
        binary_finder=lambda _: "opencli",
        command_runner=fake_runner,
        browser_textbox_wait_seconds=0.01,
        browser_textbox_poll_seconds=0.001,
    )

    result = transport.inject_saved_memories_via_settings(
        "gemini",
        "remember these durable preferences",
        session_name="mc-gemini-settings",
    )

    assert result["ok"] is False
    assert "USER_ACTION_REQUIRED" in result["message"]
    assert "Import memory" in result["message"]
    assert calls[0][:4] == ["opencli", "browser", "mc-gemini-settings", "open"]


def test_opencli_transport_imports_gemini_settings_memory_in_chunks():
    calls = []
    typed_value = {"text": ""}

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "open"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"url":"https://gemini.google.com/import"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "find"]:
            if command[-1] == "button":
                return type(
                    "Result",
                    (),
                    {
                        "returncode": 0,
                        "stdout": '{"entries":[{"ref":"99","role":"button","text":"Add memory","visible":true}]}',
                        "stderr": "",
                    },
                )()
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "focus"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"focused":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "fill"]:
            typed_value["text"] = command[-1]
            return type("Result", (), {"returncode": 0, "stdout": '{"filled":true,"verified":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "get"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"value":"' + typed_value["text"] + '"}', "stderr": ""})()
        raise AssertionError(command)

    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)

    result = transport.inject_saved_memories_via_settings(
        "gemini",
        "A" * 1200,
        session_name="mc-gemini-settings",
    )

    assert result["ok"] is True
    eval_calls = [command for command in calls if command[:4] == ["opencli", "browser", "mc-gemini-settings", "eval"]]
    assert len(eval_calls) >= 2
    assert typed_value["text"] == "A" * 1200
    assert calls[0][:4] == ["opencli", "browser", "mc-gemini-settings", "open"]
    assert calls[0][-1] == "https://gemini.google.com/import"


def test_opencli_transport_imports_gemini_settings_memory_via_button_text_fallback():
    calls = []
    typed_value = {"text": ""}

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "open"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"url":"https://gemini.google.com/import"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "click"]:
            if len(command) > 4 and command[4] == "--name":
                return type(
                    "Result",
                    (),
                    {
                        "returncode": 1,
                        "stdout": '{"error":{"code":"semantic_not_found","message":"Semantic locator matched 0 elements"}}',
                        "stderr": "",
                    },
                )()
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "find"]:
            if command[-1] == "button":
                return type(
                    "Result",
                    (),
                    {
                        "returncode": 0,
                        "stdout": '{"entries":[{"ref":"99","role":"button","text":"Add memory","visible":true}]}',
                        "stderr": "",
                    },
                )()
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "fill"]:
            typed_value["text"] = command[-1]
            return type("Result", (), {"returncode": 0, "stdout": '{"filled":true,"verified":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "get"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"value":"' + typed_value["text"] + '"}', "stderr": ""})()
        raise AssertionError(command)

    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)

    result = transport.inject_saved_memories_via_settings(
        "gemini",
        "durable memory payload",
        session_name="mc-gemini-settings",
    )

    assert result["ok"] is True
    assert ["opencli", "browser", "mc-gemini-settings", "find", "--role", "button"] in calls
    assert ["opencli", "browser", "mc-gemini-settings", "click", "99"] in calls


def test_opencli_transport_waits_for_gemini_import_textbox_to_appear(monkeypatch):
    calls = []
    typed_value = {"text": ""}
    textbox_attempts = {"count": 0}
    sleep_calls = []

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "open"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"url":"https://gemini.google.com/import"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "find"]:
            if command[-1] == "button":
                return type(
                    "Result",
                    (),
                    {
                        "returncode": 0,
                        "stdout": '{"entries":[{"ref":"99","role":"button","text":"Add memory","visible":true}]}',
                        "stderr": "",
                    },
                )()
            textbox_attempts["count"] += 1
            if textbox_attempts["count"] < 7:
                return type("Result", (), {"returncode": 1, "stdout": '{"entries":[]}', "stderr": ""})()
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "fill"]:
            typed_value["text"] = command[-1]
            return type("Result", (), {"returncode": 0, "stdout": '{"filled":true,"verified":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "mc-gemini-settings", "get"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"value":"' + typed_value["text"] + '"}', "stderr": ""})()
        raise AssertionError(command)

    monkeypatch.setattr("memorycollection.transports.time.sleep", lambda seconds: sleep_calls.append(seconds))
    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)

    result = transport.inject_saved_memories_via_settings(
        "gemini",
        "durable memory payload",
        session_name="mc-gemini-settings",
    )

    assert result["ok"] is True
    assert textbox_attempts["count"] >= 3
    assert sleep_calls


def test_browser_answer_sanitizer_removes_prompt_echo_and_ui_noise():
    raw = (
        "你说： 请列出记忆条目 展开 收起 ChatGPT 说： 我会按已保存的信息来列。\n"
        "正在思考 window.__oai_logHTML requestAnimationFrame((function(){...}))\n"
        "- item: Prefers concise technical communication\n"
        "  category: preferences\n"
        "查看你的隐私选择"
    )

    cleaned = _sanitize_browser_answer(raw, prompt_text="请列出记忆条目")

    assert "你说：" not in cleaned
    assert "正在思考" not in cleaned
    assert "window.__oai" not in cleaned
    assert cleaned.startswith("我会按已保存的信息来列。")
    assert "- item: Prefers concise technical communication" in cleaned


def test_completed_browser_answer_requires_more_than_acknowledgement():
    assert _looks_like_completed_browser_answer("我会按已保存的信息来列。") is False
    assert _looks_like_completed_browser_answer("- item: Prefers concise technical communication") is True


def test_extract_chatgpt_latest_assistant_answer_from_html_ignores_user_prompt_echo():
    html = """
    <main>
      <section data-testid="conversation-turn-1">
        <h4>你说：</h4>
        <div>请列出已保存记忆</div>
      </section>
      <section data-testid="conversation-turn-2">
        <h4>ChatGPT 说：</h4>
        <div>
          <button>已思考 16s</button>
          <p>有。以下是当前可见的已保存记忆：</p>
          <ul><li>Tao Qiang / 强陶</li></ul>
        </div>
      </section>
      <div contenteditable="true" role="textbox">请列出已保存记忆</div>
    </main>
    """

    answer = _extract_chatgpt_latest_assistant_answer_from_html(html)

    assert answer == "有。以下是当前可见的已保存记忆：\nTao Qiang / 强陶"


def test_extract_gemini_latest_assistant_answer_from_html_returns_latest_model_message():
    html = """
    <html>
      <body>
        <model-response>
          <message-content>
            <div id="model-response-message-content-old"><p>Earlier answer</p></div>
          </message-content>
        </model-response>
        <model-response>
          <message-content>
            <div id="model-response-message-content-new">
              <p>EMPTY</p>
            </div>
          </message-content>
        </model-response>
      </body>
    </html>
    """

    answer = _extract_gemini_latest_assistant_answer_from_html(html)

    assert answer == "EMPTY"


def test_opencli_transport_collects_gemini_questions_via_browser_and_tolerates_verified_false_fill():
    calls = []
    typed_value = {"text": ""}
    main_html_responses = [
        "<html><body><main><div>Where should we start?</div></main></body></html>",
        "<html><body><main><model-response><message-content><div id='model-response-message-content-1'><p>EMPTY</p></div></message-content></model-response></main></body></html>",
        "<html><body><main><model-response><message-content><div id='model-response-message-content-1'><p>EMPTY</p></div></message-content></model-response></main></body></html>",
        "<html><body><main><model-response><message-content><div id='model-response-message-content-1'><p>EMPTY</p></div></message-content></model-response></main></body></html>",
        "<html><body><main><model-response><message-content><div id='model-response-message-content-1'><p>EMPTY</p></div></message-content></model-response><model-response><message-content><div id='model-response-message-content-2'><p>- capability: unsupported</p><p>- enabled: unknown</p><p>- checked_entries: memory settings unavailable</p><p>- result: no saved entries visible</p><p>- limitations: cannot access memory settings directly</p></div></message-content></model-response></main></body></html>",
        "<html><body><main><model-response><message-content><div id='model-response-message-content-1'><p>EMPTY</p></div></message-content></model-response><model-response><message-content><div id='model-response-message-content-2'><p>- capability: unsupported</p><p>- enabled: unknown</p><p>- checked_entries: memory settings unavailable</p><p>- result: no saved entries visible</p><p>- limitations: cannot access memory settings directly</p></div></message-content></model-response></main></body></html>",
        "<html><body><main><model-response><message-content><div id='model-response-message-content-1'><p>EMPTY</p></div></message-content></model-response><model-response><message-content><div id='model-response-message-content-2'><p>- capability: unsupported</p><p>- enabled: unknown</p><p>- checked_entries: memory settings unavailable</p><p>- result: no saved entries visible</p><p>- limitations: cannot access memory settings directly</p></div></message-content></model-response></main></body></html>",
    ]

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "gemini-browser-collect", "open"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"url":"https://gemini.google.com/app"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-collect", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-collect", "find"]:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "gemini-browser-collect", "fill"]:
            typed_value["text"] = command[-1]
            return type(
                "Result",
                (),
                {
                    "returncode": 1,
                    "stdout": '{"filled":true,"verified":false}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "gemini-browser-collect", "eval"]:
            if "sendCandidates" in command[-1]:
                return type("Result", (), {"returncode": 0, "stdout": "true", "stderr": ""})()
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-collect", "get"]:
            if len(command) >= 5 and command[4] == "html":
                html = main_html_responses.pop(0)
                return type("Result", (), {"returncode": 0, "stdout": html, "stderr": ""})()
            if len(command) >= 5 and command[4] in {"value", "text"}:
                return type(
                    "Result",
                    (),
                    {"returncode": 0, "stdout": '{"value":"' + typed_value["text"].replace("\n", "\\n") + '"}', "stderr": ""},
                )()
        if command[:4] == ["opencli", "browser", "gemini-browser-collect", "keys"]:
            typed_value["text"] = ""
            return type("Result", (), {"returncode": 0, "stdout": '{"pressed":true}', "stderr": ""})()
        raise AssertionError(command)

    pack = get_question_pack("gemini")
    transport = OpenCliTransport(
        binary_finder=lambda _: "opencli",
        command_runner=fake_runner,
        browser_answer_poll_seconds=0.0,
        browser_answer_min_settle_seconds=0.0,
    )

    responses = transport.collect_question_pack("gemini", pack.questions[:2])

    assert [response.status for response in responses] == ["completed", "completed"]
    assert responses[0].answer_text == "EMPTY"
    assert "capability: unsupported" in responses[1].answer_text
    assert calls[0][:4] == ["opencli", "browser", "gemini-browser-collect", "open"]
    assert not any(command[:3] == ["opencli", "gemini", "ask"] for command in calls)


def test_browser_input_ready_for_next_prompt_checks_textbox_and_send_state():
    calls = []
    ready_values = iter(["false", "true"])

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "gemini-browser-collect", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": next(ready_values), "stderr": ""})()
        raise AssertionError(command)

    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)

    assert transport._browser_input_ready_for_next_prompt("gemini-browser-collect") is False
    assert transport._browser_input_ready_for_next_prompt("gemini-browser-collect") is True
    assert all(command[:4] == ["opencli", "browser", "gemini-browser-collect", "eval"] for command in calls)


def test_opencli_transport_injects_deepseek_prompt_via_browser_in_chunks():
    calls = []
    typed_value = {"text": ""}
    typed_value = {"text": ""}
    main_html_responses = [
        "<main><div>新聊天</div></main>",
        "<main><div>新聊天</div><div>已收到，请继续。</div></main>",
        "<main><div>新聊天</div><div>已收到，请继续。</div></main>",
        "<main><div>新聊天</div><div>已收到，请继续。</div></main>",
    ]
    main_html_responses = [
        "<main><div>新聊天</div></main>",
        "<main><div>新聊天</div><div>已收到，请继续。</div></main>",
        "<main><div>新聊天</div><div>已收到，请继续。</div></main>",
        "<main><div>新聊天</div><div>已收到，请继续。</div></main>",
    ]

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "deepseek-browser-inject", "open"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"url":"https://chat.deepseek.com/"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "deepseek-browser-inject", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "deepseek-browser-inject", "find"]:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "deepseek-browser-inject", "focus"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"focused":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "deepseek-browser-inject", "fill"]:
            typed_value["text"] = command[-1]
            return type("Result", (), {"returncode": 0, "stdout": '{"filled":true,"verified":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "deepseek-browser-inject", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "deepseek-browser-inject", "get"] and command[4] == "value":
            return type("Result", (), {"returncode": 0, "stdout": '{"value":"' + typed_value["text"] + '"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "deepseek-browser-inject", "get"]:
            html = main_html_responses.pop(0)
            return type("Result", (), {"returncode": 0, "stdout": html, "stderr": ""})()
        raise AssertionError(command)

    transport = OpenCliTransport(
        binary_finder=lambda _: "opencli",
        command_runner=fake_runner,
        browser_answer_poll_seconds=0.0,
        browser_injection_min_settle_seconds=0.0,
    )

    result = transport.inject_prompt("deepseek", "x" * 5000)

    assert result["ok"] is True
    eval_calls = [command for command in calls if command[:4] == ["opencli", "browser", "deepseek-browser-inject", "eval"]]
    assert len(eval_calls) >= 2
    assert result["url"] == "opencli://deepseek/new"


def test_opencli_transport_injects_gemini_prompt_via_browser_in_chunks():
    calls = []
    typed_value = {"text": ""}
    main_html_responses = [
        "<main><div>新聊天</div></main>",
        "<main><div>新聊天</div><div>已收到，请继续。</div></main>",
        "<main><div>新聊天</div><div>已收到，请继续。</div></main>",
        "<main><div>新聊天</div><div>已收到，请继续。</div></main>",
    ]

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "open"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"url":"https://gemini.google.com/app"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "find"]:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "focus"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"focused":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "fill"]:
            typed_value["text"] = command[-1]
            return type("Result", (), {"returncode": 0, "stdout": '{"filled":true,"verified":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "get"] and command[4] == "value":
            return type("Result", (), {"returncode": 0, "stdout": '{"value":"' + typed_value["text"] + '"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "get"]:
            html = main_html_responses.pop(0)
            return type("Result", (), {"returncode": 0, "stdout": html, "stderr": ""})()
        raise AssertionError(command)

    transport = OpenCliTransport(
        binary_finder=lambda _: "opencli",
        command_runner=fake_runner,
        browser_answer_poll_seconds=0.0,
        browser_injection_min_settle_seconds=0.0,
    )
    prompt = "A" * 9000

    result = transport.inject_prompt("gemini", prompt)

    assert result["ok"] is True
    assert result["provider_id"] == "gemini"
    eval_calls = [command for command in calls if command[:4] == ["opencli", "browser", "gemini-browser-inject", "eval"]]
    focus_calls = [command for command in calls if command[:4] == ["opencli", "browser", "gemini-browser-inject", "focus"]]
    assert len(eval_calls) >= 2
    assert len(focus_calls) <= 1
    assert typed_value["text"] == prompt
    assert any(command[:4] == ["opencli", "browser", "gemini-browser-inject", "get"] for command in calls)
    assert any(command[:4] == ["opencli", "browser", "gemini-browser-inject", "get"] for command in calls)


def test_opencli_transport_injects_multiline_prompt_via_browser_in_chunks():
    typed_value = {"text": ""}

    def fake_runner(command, **kwargs):
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "find"]:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "fill"]:
            typed_value["text"] = command[-1]
            return type("Result", (), {"returncode": 0, "stdout": '{"filled":true,"verified":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "get"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"value":"' + typed_value["text"].replace("\n", "\\n") + '"}', "stderr": ""})()
        raise AssertionError(command)

    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)
    prompt = "Line 1\nLine 2\nLine 3\n" + ("A" * 1200)

    transport._browser_fill_large_textbox("gemini-browser-inject", prompt)

    assert typed_value["text"] == prompt


def test_opencli_transport_requires_new_chat_control_for_browser_sessions():
    calls = []

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "click"]:
            return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "not found"})()
        raise AssertionError(command)

    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)

    with pytest.raises(RuntimeError, match="new chat"):
        transport._open_new_chat_if_available("gemini-browser-inject")

    assert calls
    assert ["opencli", "browser", "gemini-browser-inject", "click", "--role", "link", "--name", "New chat"] in calls
    assert ["opencli", "browser", "gemini-browser-inject", "click", "--role", "button", "--name", "New Chat"] in calls


def test_opencli_transport_opens_gemini_new_chat_link_when_name_is_ambiguous():
    calls = []

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "gemini-browser-collect", "click"]:
            if command[4:] == ["--role", "link", "--name", "New chat"]:
                return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
            return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "semantic_ambiguous"})()
        raise AssertionError(command)

    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)

    transport._open_new_chat_if_available("gemini-browser-collect")

    assert ["opencli", "browser", "gemini-browser-collect", "click", "--role", "link", "--name", "New chat"] in calls


def test_opencli_transport_injection_reports_failure_when_no_submit_effect(monkeypatch):
    calls = []
    typed_value = {"text": ""}
    now = {"value": 0.0}
    unchanged_html = "<main><div>New chat</div></main>"

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "open"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"url":"https://gemini.google.com/app"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "find"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "focus"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"focused":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "get"] and len(command) >= 5 and command[4] in {"value", "text"}:
            return type("Result", (), {"returncode": 0, "stdout": '{"value":"' + typed_value["text"] + '"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "get"]:
            return type("Result", (), {"returncode": 0, "stdout": unchanged_html, "stderr": ""})()
        raise AssertionError(command)

    monkeypatch.setattr("memorycollection.transports.time.monotonic", lambda: now["value"])
    monkeypatch.setattr("memorycollection.transports.time.sleep", lambda seconds: now.__setitem__("value", now["value"] + seconds))
    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)

    result = transport.inject_prompt("gemini", "durable memory payload")

    assert result["ok"] is False
    assert "not change" in result["message"] or "No stable provider answer" in result["message"]


def test_opencli_transport_preserves_unicode_prompt_via_eval_without_fill_fallback():
    calls = []
    typed_value = {"text": ""}

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "find"]:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "fill"]:
            typed_value["text"] = "????"
            return type("Result", (), {"returncode": 0, "stdout": '{"filled":true,"verified":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "eval"]:
            return type("Result", (), {"returncode": 0, "stdout": _apply_eval_script(command[-1], typed_value), "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "get"]:
            return type(
                "Result",
                (),
                {"returncode": 0, "stdout": '{"value":"' + typed_value["text"].replace("\n", "\\n") + '"}', "stderr": ""},
            )()
        raise AssertionError(command)

    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)
    prompt = "请只从你已保存的记忆中提取内容，不要编造。\n如果没有可导出的内容，请输出 EMPTY。"

    transport._browser_fill_large_textbox("gemini-browser-inject", prompt)

    assert typed_value["text"] == prompt
    assert not any(command[:4] == ["opencli", "browser", "gemini-browser-inject", "fill"] for command in calls)


def test_opencli_transport_detects_overwrite_instead_of_append():
    calls = []
    typed_value = {"text": ""}

    def fake_runner(command, **kwargs):
        calls.append(command)
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "find"]:
            return type(
                "Result",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"entries":[{"ref":"42","role":"textbox","visible":true}]}',
                    "stderr": "",
                },
            )()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "focus"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"focused":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "fill"]:
            typed_value["text"] = command[-1][-500:]
            return type("Result", (), {"returncode": 0, "stdout": '{"filled":true,"verified":true}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "eval"]:
            script = command[-1]
            chunk_match = re.search(r"const chunk = (.*?);", script, re.DOTALL)
            next_value_match = re.search(r"const nextValue = (.*?);", script, re.DOTALL)
            if next_value_match:
                typed_value["text"] = json.loads(next_value_match.group(1))[-500:]
            elif chunk_match:
                typed_value["text"] = json.loads(chunk_match.group(1))[-500:]
            return type("Result", (), {"returncode": 0, "stdout": typed_value["text"], "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "get"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"value":"' + typed_value["text"] + '"}', "stderr": ""})()
        if command[:4] == ["opencli", "browser", "gemini-browser-inject", "click"]:
            return type("Result", (), {"returncode": 0, "stdout": '{"clicked":true}', "stderr": ""})()
        raise AssertionError(command)

    transport = OpenCliTransport(binary_finder=lambda _: "opencli", command_runner=fake_runner)

    with pytest.raises(RuntimeError, match="could not write the next prompt chunk|overwrote earlier prompt chunks"):
        transport._browser_fill_large_textbox("gemini-browser-inject", "A" * 1200)


def test_chatgpt_completion_accepts_substantive_answer_even_if_it_starts_with_i_will():
    answer = (
        "我会做一次查漏型自检：只补充前面没有明确列出、但当前长期记忆里还能看到的条目。\n"
        "有。回看上面几轮，我已经覆盖了绝大多数长期记忆，但仍有一些已保存条目需要补充。\n"
        "一、语言偏好：中英双语；复杂技术讨论偏中文，学术技术写作常需要英文。\n"
        "二、写作要求：工具说明要包括如何用、为什么用、如何验证。\n"
        "三、结论：这些条目属于长期可见记忆，而不是临时猜测。"
    )

    assert _looks_like_completed_browser_answer(answer) is True


def test_chatgpt_completion_rejects_short_planning_preamble_only():
    answer = "我会按你给的格式整理后回答。"

    assert _looks_like_completed_browser_answer(answer) is False


def test_choose_transport_tries_opencli_then_cdp_fallback():
    attempts = []

    def opencli_probe():
        attempt = TransportAttempt(name="opencli", ok=False, reason="no provider command")
        attempts.append(attempt)
        return attempt

    def cdp_probe():
        attempt = TransportAttempt(name="cdp", ok=True, reason="fallback available")
        attempts.append(attempt)
        return attempt

    choice = choose_transport(prefer_opencli=True, opencli_probe=opencli_probe, cdp_probe=cdp_probe)

    assert choice.selected == "cdp"
    assert [attempt.name for attempt in choice.attempts] == ["opencli", "cdp"]
    assert choice.attempts == attempts


def test_validate_latest_snapshot_rejects_stale_snapshot_for_same_source_provider(tmp_path):
    store = JsonSnapshotStore(tmp_path / "memory_store.json")
    older = _snapshot(
        {
            "migration_run_id": "run-older",
            "collection_started_at": "2026-05-16T08:01:00+00:00",
        }
    )
    newer = older.model_copy(
        update={
            "id": "snap-2",
            "created_at": "2026-05-16T08:10:00+00:00",
            "metadata": {
                "migration_run_id": "run-newer",
                "collection_started_at": "2026-05-16T08:06:00+00:00",
            },
        }
    )
    store.save(older)
    store.save(newer)

    from memorycollection.freshness import validate_snapshots_are_latest_in_store

    with pytest.raises(ValueError, match="Newer snapshot exists for source provider gemini"):
        validate_snapshots_are_latest_in_store([older], store)

    validate_snapshots_are_latest_in_store([newer], store)
