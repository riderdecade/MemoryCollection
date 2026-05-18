import pytest

from memorycollector.automation.collector import validate_complete_responses
from memorycollector.automation.jobs import AutomationResponse
from memorycollector.question_packs import get_question_pack


def test_validate_complete_responses_rejects_no_response_placeholders():
    pack = get_question_pack("gemini")
    responses = [
        AutomationResponse(
            question_id=question.id,
            question_text=question.text,
            answer_text="💬 [NO RESPONSE] No Gemini response within 60s.",
            status="completed",
        )
        for question in pack.questions
    ]

    with pytest.raises(ValueError, match="low_quality="):
        validate_complete_responses(pack.questions, responses)
