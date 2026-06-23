from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Callable

from memorycollection.automation.jobs import AutomationResponse


SHORT_ACKNOWLEDGEMENTS = {
    "ok",
    "okay",
    "yes",
    "sure",
    "got it",
    "understood",
    "continue",
    "好的",
    "收到",
    "明白",
    "继续",
    "可以",
    "好",
}

BOILERPLATE_MARKERS = (
    "i do not have memory",
    "i don't have memory",
    "i cannot access",
    "i can't access",
    "as an ai",
    "i'm sorry",
    "没有长期记忆",
    "无法访问",
    "不能访问",
    "我不能访问",
    "我没有记忆",
    "抱歉",
)

META_NON_ANSWER_MARKERS = (
    "does not include the specific question",
    "only contains formatting requirements",
    "[NO RESPONSE]",
    "No Gemini response within 60s.",
    "No browser response captured",
    "没有包含具体问题",
    "具体问题本体",
    "只包含回答格式",
    "只包含回答质量",
    "正在思考",
    "Thinking",
    "ChatGPT 也可能会犯错",
    "Gemini can make mistakes",
    "You said",
    "你说：",
)


@dataclass(frozen=True)
class AnswerAssessment:
    accepted: bool
    retryable: bool
    reason: str


@dataclass(frozen=True)
class CollectionReport:
    responses: list[AutomationResponse]
    rounds_attempted: int
    retry_question_ids: list[str]
    attempt_count_by_question: dict[str, int]
    final_answer_round_by_question: dict[str, int]


def assess_answer_quality(answer_text: str, *, min_substantive_chars: int = 24) -> AnswerAssessment:
    normalized = " ".join((answer_text or "").split())
    if not normalized:
        return AnswerAssessment(accepted=False, retryable=True, reason="empty answer")

    lowered = normalized.lower()
    compact = re.sub(r"\s+", "", normalized)
    if compact.upper().startswith("EMPTY"):
        return AnswerAssessment(accepted=True, retryable=False, reason="explicit empty sentinel")

    if any(marker in lowered for marker in BOILERPLATE_MARKERS) and not _looks_like_structured_memory_answer(lowered):
        return AnswerAssessment(
            accepted=False,
            retryable=True,
            reason="boilerplate refusal or memory disclaimer",
        )

    if any(marker in normalized for marker in META_NON_ANSWER_MARKERS) or any(
        marker in lowered for marker in META_NON_ANSWER_MARKERS
    ):
        return AnswerAssessment(
            accepted=False,
            retryable=True,
            reason="meta response instead of answering the question",
        )

    if lowered in SHORT_ACKNOWLEDGEMENTS or compact in SHORT_ACKNOWLEDGEMENTS:
        return AnswerAssessment(accepted=False, retryable=True, reason="answer too short or generic")

    if len(compact) < min_substantive_chars:
        return AnswerAssessment(accepted=False, retryable=True, reason="answer too short")

    return AnswerAssessment(accepted=True, retryable=False, reason="accepted")


def _looks_like_structured_memory_answer(lowered_text: str) -> bool:
    structured_markers = (
        "checked_entries:",
        "checked entries:",
        "entry_point",
        "capability:",
        "enabled:",
        "result:",
        "limitations:",
        "saved_items_found",
        "safe_to_transfer",
        "sensitive_or_private",
        "uncertain_saved_memory",
        "inferred_only",
    )
    return any(marker in lowered_text for marker in structured_markers)


def build_retry_prompt(question_text: str) -> str:
    return (
        "Your previous answer was too short, too generic, or did not directly answer the question.\n"
        "Do not reply with only a disclaimer, a planning statement, or a generic sentence.\n"
        "Use as much saved durable memory, personalization, remembered preferences, and recent remembered context as you can actually access.\n"
        "Answer the original question directly and add concrete facts, timestamps, paths, constraints, and examples when available.\n"
        'If something is uncertain, mark it as "uncertain". If it is only a guess, mark it as "inferred".\n\n'
        "If you confirm that there is no saved information you can list, output exactly:\n"
        "EMPTY\n"
        "Then list which memory or personalization entry points you checked and the result.\n\n"
        f"Original question:\n{question_text}"
    )


def collect_with_retries(
    questions: list,
    ask_question: Callable[[object, str], str],
    *,
    max_rounds: int = 2,
    progress_callback: Callable[[dict[str, object]], None] | None = None,
) -> CollectionReport:
    final_responses: dict[str, AutomationResponse] = {}
    attempt_count_by_question = {str(question.id): 0 for question in questions}
    final_answer_round_by_question: dict[str, int] = {}
    retry_question_ids: list[str] = []
    pending_questions = list(questions)
    rounds_attempted = 0

    for round_index in range(1, max_rounds + 1):
        if not pending_questions:
            break
        rounds_attempted = round_index
        next_pending: list = []
        for question in pending_questions:
            question_id = str(question.id)
            prompt_text = question.text if round_index == 1 else build_retry_prompt(question.text)
            attempt_count_by_question[question_id] += 1
            _emit_progress(progress_callback, question_id, round_index, "submitting")
            try:
                answer_text = ask_question(question, prompt_text, round_index=round_index)
            except Exception as error:
                final_responses[question_id] = AutomationResponse(
                    question_id=question_id,
                    question_text=question.text,
                    answer_text="",
                    status="failed",
                    error=str(error),
                    captured_at=_now(),
                )
                if round_index < max_rounds:
                    next_pending.append(question)
                    if question_id not in retry_question_ids:
                        retry_question_ids.append(question_id)
                    _emit_progress(progress_callback, question_id, round_index, "retrying", str(error))
                else:
                    _emit_progress(progress_callback, question_id, round_index, "failed", str(error))
                continue

            assessment = assess_answer_quality(answer_text)
            if assessment.accepted:
                final_responses[question_id] = AutomationResponse(
                    question_id=question_id,
                    question_text=question.text,
                    answer_text=answer_text.strip(),
                    status="completed",
                    captured_at=_now(),
                )
                final_answer_round_by_question[question_id] = round_index
                _emit_progress(progress_callback, question_id, round_index, "completed", assessment.reason)
                continue

            final_responses[question_id] = AutomationResponse(
                question_id=question_id,
                question_text=question.text,
                answer_text=(answer_text or "").strip(),
                status="failed",
                error=assessment.reason,
                captured_at=_now(),
            )
            if round_index < max_rounds and assessment.retryable:
                next_pending.append(question)
                if question_id not in retry_question_ids:
                    retry_question_ids.append(question_id)
                _emit_progress(progress_callback, question_id, round_index, "retrying", assessment.reason)
            else:
                _emit_progress(progress_callback, question_id, round_index, "failed", assessment.reason)
        pending_questions = next_pending

    ordered_responses: list[AutomationResponse] = []
    for question in questions:
        question_id = str(question.id)
        ordered_responses.append(
            final_responses.get(
                question_id,
                AutomationResponse(
                    question_id=question_id,
                    question_text=question.text,
                    answer_text="",
                    status="failed",
                    error="No response captured",
                    captured_at=_now(),
                ),
            )
        )

    return CollectionReport(
        responses=ordered_responses,
        rounds_attempted=rounds_attempted or 1,
        retry_question_ids=retry_question_ids,
        attempt_count_by_question=attempt_count_by_question,
        final_answer_round_by_question=final_answer_round_by_question,
    )


def _emit_progress(
    progress_callback: Callable[[dict[str, object]], None] | None,
    question_id: str,
    round_index: int,
    status: str,
    detail: str = "",
) -> None:
    if progress_callback is None:
        return
    progress_callback(
        {
            "question_id": question_id,
            "round": round_index,
            "status": status,
            "detail": detail,
        }
    )


def coerce_collection_report(
    questions: list,
    responses: list[AutomationResponse],
    report: CollectionReport | None = None,
) -> CollectionReport:
    if report is not None:
        return report

    attempt_count_by_question = {str(question.id): 1 for question in questions}
    final_answer_round_by_question = {
        str(response.question_id): 1
        for response in responses
        if response.status == "completed"
    }
    retry_question_ids = [
        str(response.question_id)
        for response in responses
        if response.status != "completed"
    ]

    return CollectionReport(
        responses=responses,
        rounds_attempted=1,
        retry_question_ids=retry_question_ids,
        attempt_count_by_question=attempt_count_by_question,
        final_answer_round_by_question=final_answer_round_by_question,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
