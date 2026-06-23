from __future__ import annotations

from memorycollection.automation.jobs import AutomationResponse
from memorycollection.models import ProviderId
from memorycollection.question_packs import list_question_packs


def render_capture_markdown(
    *,
    provider_id: ProviderId,
    provider_name: str,
    transport: str,
    migration_run_id: str,
    question_pack_id: str,
    question_pack_version: str,
    responses: list[AutomationResponse],
    collection_started_at: str,
    collection_completed_at: str,
    extraction_rounds: int = 1,
    retry_question_ids: list[str] | None = None,
    attempt_count_by_question: dict[str, int] | None = None,
    final_answer_round_by_question: dict[str, int] | None = None,
) -> str:
    completed = sum(1 for response in responses if response.status == "completed" and response.answer_text.strip())
    question_categories = _question_categories()
    retry_question_ids = retry_question_ids or []
    attempt_count_by_question = attempt_count_by_question or {}
    final_answer_round_by_question = final_answer_round_by_question or {}
    parts = [
        f"# {provider_name} Memory Capture",
        "",
        f"Migration run id: {migration_run_id}",
        f"Provider: {provider_name} ({provider_id})",
        f"Transport: {transport}",
        f"Question pack: {question_pack_id}",
        f"Question pack version: {question_pack_version}",
        f"Collection started at: {collection_started_at}",
        f"Collection completed at: {collection_completed_at}",
        f"Extraction rounds attempted: {extraction_rounds}",
        f"Retried questions: {', '.join(retry_question_ids) if retry_question_ids else '[none]'}",
        f"Completed questions: {completed} / {len(responses)}",
        "",
    ]
    for index, response in enumerate(responses, start=1):
        category = question_categories.get(response.question_id, "unknown")
        parts.extend(
            [
                f"## Question {index}: {response.question_id}",
                "",
                f"Question id: {response.question_id}",
                f"Category: {category}",
                f"Status: {response.status}",
                f"Attempts: {attempt_count_by_question.get(response.question_id, 1)}",
                f"Answered on round: {final_answer_round_by_question.get(response.question_id, '-')}",
                f"Answer captured at: {getattr(response, 'captured_at', None) or collection_completed_at}",
                "",
                "### Exact Question",
                "",
                response.question_text.strip(),
                "",
                "### Full Answer",
                "",
                response.answer_text.strip() if response.answer_text.strip() else "[empty]",
                "",
            ]
        )
        if response.error:
            parts.extend(["### Error", "", f"Error: {response.error}", ""])
    return "\n".join(parts).strip() + "\n"


def _question_categories() -> dict[str, str]:
    categories: dict[str, str] = {}
    for pack in list_question_packs():
        for question in pack.questions:
            categories.setdefault(question.id, question.category)
    return categories
