from memorycollection.extraction import assess_answer_quality, collect_with_retries
from memorycollection.question_packs import MemoryQuestion


def test_assess_answer_quality_marks_short_or_boilerplate_replies_retryable():
    empty = assess_answer_quality("")
    short_ack = assess_answer_quality("好的")
    refusal = assess_answer_quality("我没有长期记忆功能。")
    meta = assess_answer_quality("This message only contains formatting requirements and does not include the specific question.")
    no_response = assess_answer_quality("💬 [NO RESPONSE] No Gemini response within 60s.")
    ui_noise = assess_answer_quality("List every user memory.\n正在思考\nThinking\nChatGPT 也可能会犯错。")
    empty_sentinel = assess_answer_quality("EMPTY")
    complete = assess_answer_quality(
        "You are upgrading MemoryCollection and requiring UTC timestamps in saved extraction output while only injecting from the latest snapshot."
    )

    assert empty.accepted is False
    assert empty.retryable is True
    assert "empty" in empty.reason

    assert short_ack.accepted is False
    assert short_ack.retryable is True
    assert "short" in short_ack.reason

    assert refusal.accepted is False
    assert refusal.retryable is True
    assert "boilerplate" in refusal.reason

    assert meta.accepted is False
    assert meta.retryable is True
    assert "meta response" in meta.reason

    assert no_response.accepted is False
    assert no_response.retryable is True
    assert "meta response" in no_response.reason

    assert ui_noise.accepted is False
    assert ui_noise.retryable is True
    assert "meta response" in ui_noise.reason

    assert empty_sentinel.accepted is True
    assert empty_sentinel.retryable is False

    assert complete.accepted is True
    assert complete.retryable is False


def test_assess_answer_quality_accepts_structured_empty_with_checked_entries():
    answer = """
EMPTY

checked_entries:
- memory settings: no saved items visible
- personalization: no durable profile found

limitations: cannot access settings directly beyond the visible controls.
"""

    assessment = assess_answer_quality(answer)

    assert assessment.accepted is True
    assert assessment.retryable is False


def test_assess_answer_quality_accepts_self_check_with_limitations():
    answer = """
- capability: supported
- enabled: yes
- checked_entries: memory settings, saved preferences, personalization profile
- result: found stable writing and coding preferences
- limitations: cannot access deleted memories directly
"""

    assessment = assess_answer_quality(answer)

    assert assessment.accepted is True
    assert assessment.retryable is False


def test_assess_answer_quality_still_retries_pure_disclaimer():
    assessment = assess_answer_quality("I cannot access memory or saved preferences in this chat.")

    assert assessment.accepted is False
    assert assessment.retryable is True
    assert "boilerplate" in assessment.reason


def test_collect_with_retries_reasks_short_answers_after_first_pass():
    questions = [
        MemoryQuestion(id="q1", order=1, category="identity", text="Question 1"),
        MemoryQuestion(id="q2", order=2, category="preferences", text="Question 2"),
    ]
    answers = {
        "q1": iter(
            [
                "好的",
                "This is the complete answer for question 1 with enough detail, concrete constraints, and a usable timeline.",
            ]
        ),
        "q2": iter(
            [
                "This is the complete answer for question 2 with concrete preferences, paths, and next steps.",
            ]
        ),
    }
    prompts: list[tuple[str, int, str]] = []

    def fake_ask(question, prompt_text: str, *, round_index: int) -> str:
        prompts.append((question.id, round_index, prompt_text))
        return next(answers[question.id])

    report = collect_with_retries(questions, fake_ask)

    assert [response.status for response in report.responses] == ["completed", "completed"]
    assert [item[:2] for item in prompts] == [("q1", 1), ("q2", 1), ("q1", 2)]
    assert report.rounds_attempted == 2
    assert report.retry_question_ids == ["q1"]
    assert report.attempt_count_by_question == {"q1": 2, "q2": 1}
    assert report.final_answer_round_by_question == {"q1": 2, "q2": 1}
    assert "too short" in prompts[-1][2]


def test_collect_with_retries_emits_progress_events_without_answer_text():
    questions = [MemoryQuestion(id="q1", order=1, category="identity", text="Question 1")]
    events: list[dict] = []

    def fake_ask(question, prompt_text: str, *, round_index: int) -> str:
        return "Complete answer with enough durable memory detail and a concrete checked entry."

    collect_with_retries(questions, fake_ask, progress_callback=events.append)

    assert events == [
        {"question_id": "q1", "round": 1, "status": "submitting", "detail": ""},
        {"question_id": "q1", "round": 1, "status": "completed", "detail": "accepted"},
    ]
    assert not any("Complete answer" in str(event) for event in events)
