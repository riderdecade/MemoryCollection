from memorycollection.automation.collector import build_snapshot_from_automation
from memorycollection.automation.jobs import AutomationJobStore, AutomationResponse
from memorycollection.question_packs import get_question_pack


def test_automation_job_store_tracks_progress_and_completion():
    store = AutomationJobStore()
    pack = get_question_pack("chatgpt")

    job = store.create(provider_id="chatgpt", question_pack_id=pack.id, total_questions=len(pack.questions))
    assert job.status == "queued"
    assert job.completed_questions == 0
    assert job.progress == {
        "percent": 0,
        "stage": "queued",
        "label": "Queued",
        "completed": 0,
        "total": len(pack.questions),
    }

    running = store.mark_running(job.id)
    assert running.status == "running"

    store.add_response(
        job.id,
        AutomationResponse(
            question_id=pack.questions[0].id,
            question_text=pack.questions[0].text,
            answer_text="The user prefers lightweight MVPs.",
            status="completed",
        ),
    )
    updated = store.get(job.id)
    assert updated.completed_questions == 1
    assert updated.responses[0].answer_text == "The user prefers lightweight MVPs."
    assert updated.progress["stage"] == "running"
    assert updated.progress["percent"] == round(1 / len(pack.questions) * 100)
    assert updated.progress["label"] == f"Collecting question 1 of {len(pack.questions)}"

    completed = store.mark_completed(job.id, snapshot_id="snap-123")
    assert completed.status == "completed"
    assert completed.snapshot_id == "snap-123"
    assert completed.progress["percent"] == 100
    assert completed.progress["label"] == "Completed"


def test_build_snapshot_from_automation_combines_multi_turn_responses():
    pack = get_question_pack("chatgpt")
    responses = [
        AutomationResponse(
            question_id=pack.questions[0].id,
            question_text=pack.questions[0].text,
            answer_text="The user is building MemoryCollection.",
            status="completed",
        ),
        AutomationResponse(
            question_id=pack.questions[1].id,
            question_text=pack.questions[1].text,
            answer_text="The user prefers Windows-first lightweight tools.",
            status="completed",
        ),
    ]

    snapshot = build_snapshot_from_automation(
        provider_id="chatgpt",
        question_pack_id="full_memory",
        responses=responses,
    )

    assert snapshot.source_provider == "chatgpt"
    assert snapshot.capture_method == "web_automation"
    assert snapshot.raw_text.startswith("# Exact Extracted Answers")
    assert "Collected at:" in snapshot.raw_text
    assert "## Question 1: memory_index" in snapshot.raw_text
    assert "### Exact Model Answer" in snapshot.raw_text
    assert "The user is building MemoryCollection" in snapshot.raw_text
    assert "The user prefers Windows-first" in snapshot.raw_text
    assert snapshot.metadata["question_pack_id"] == "full_memory"
    assert snapshot.metadata["turn_count"] == 2
    assert snapshot.metadata["derived_memory_package"].startswith("# Derived Memory Package")
