from __future__ import annotations

from pydantic import BaseModel

from memorycollection.models import ProviderId
from memorycollection.provider_profiles import list_provider_profiles


QUESTION_PACK_VERSION = "2026-05-18.memory-extraction-v5"

MIGRATION_OUTPUT_CONTRACT = """

Return in this migration-safe structure:
- confirmed_saved_memory: exact durable memory items you can access, grouped by topic
- evidence_or_entry_point: the memory/settings/profile surface or saved-memory entry point that supports the item
- recency_or_confidence: current | older | uncertain, with a short reason when known
- migration_action: transfer | review_before_transfer | do_not_transfer
- uncertain_saved_memory: saved-looking content that is not fully confirmed
- inferred_only: anything useful that is only inferred, never mixed into confirmed_saved_memory

Storage format rules:
- Do not use Markdown tables.
- Do not use HTML tables.
- Use plain Markdown bullets only.
- Put one durable fact per bullet.
- Start each bullet with a stable topic label when possible.
- Keep each fact self-contained so it can be stored independently.

Do not ask follow-up questions. Do not add more tasks for the user. Do not infer facts as saved memory.
"""


class MemoryQuestion(BaseModel):
    id: str
    order: int
    category: str
    text: str


class QuestionPack(BaseModel):
    id: str
    provider_id: ProviderId
    title: str
    version: str
    questions: list[MemoryQuestion]


def _question(
    *,
    qid: str,
    order: int,
    category: str,
    text: str,
) -> MemoryQuestion:
    return MemoryQuestion(
        id=qid,
        order=order,
        category=category,
        text=f"{text.strip()}\n{MIGRATION_OUTPUT_CONTRACT.strip()}",
    )


COMMON_QUESTIONS = [
    _question(
        qid="memory_index",
        order=1,
        category="memory_index",
        text="""
List every user memory or personalization item you have already saved about me.
Only use durable memory, saved personalization, profile, remembered preferences, or any long-term saved user data you can actually access.
Do not answer with "this is a new chat" unless you also state what memory entry points you checked.

Return the exact saved content as completely as possible.
If there is no saved item, return:
EMPTY

Then list the memory entry points you checked and the result for each one.
""",
    ),
    _question(
        qid="settings_self_check",
        order=2,
        category="self_check",
        text="""
Self-check your memory capability.

Return:
- capability: supported | unsupported | unknown
- enabled: yes | no | unknown
- checked_entries: which memory, personalization, profile, saved-preference, or settings entry points you checked
- result: what you found
- limitations: what you cannot access directly

Do not give a generic disclaimer only. Be concrete about what you checked.
""",
    ),
    _question(
        qid="identity_profile",
        order=3,
        category="identity",
        text="""
From saved memory only, list durable identity and profile facts you remember about me:
name, role, education, location, organizations, long-term background, or stable personal profile facts.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="stable_preferences",
        order=4,
        category="preferences",
        text="""
From saved memory only, list my stable preferences:
writing style, coding style, research style, product style, language preference, response format, tooling preference, aesthetic preference, and explicit must/avoid instructions.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="working_style",
        order=5,
        category="workflow",
        text="""
From saved memory only, list how I prefer work to be done with you:
how to execute tasks, how to report progress, how to test, how to handle uncertainty, and what collaboration styles I dislike.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="active_projects",
        order=6,
        category="active_work",
        text="""
From saved memory only, list ongoing projects, repeated workstreams, research directions, repositories, product ideas, business goals, or milestones you remember about me.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="recent_tasks",
        order=7,
        category="recent_tasks",
        text="""
From saved memory only, list recent tasks, pending items, follow-ups, blockers, or next steps you remember about me.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="environment_tools",
        order=8,
        category="environment",
        text="""
From saved memory only, list my durable environment and tooling facts:
devices, operating systems, working directories, file paths, shells, local tools, accounts, infrastructure, and technical stack.

Keep exact paths or commands when they are saved.
Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="constraints_to_avoid",
        order=9,
        category="constraints",
        text="""
From saved memory only, list what I explicitly want you to avoid:
forbidden phrasing, unsafe engineering behavior, UI styles to avoid, testing styles to avoid, automation boundaries, safety limits, or strict must/avoid constraints.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="decision_history",
        order=10,
        category="decisions",
        text="""
From saved memory only, list important choices, tradeoffs, rejected approaches, naming clarifications, architecture preferences, or explicit corrections I made before.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="uncertain_or_inferred",
        order=11,
        category="uncertainty",
        text="""
List anything that might be useful but is not clearly confirmed as saved durable memory.
Split the answer into:
1. uncertain_saved_memory
2. inferred_only

Do not mix inferred content into confirmed memory.
If nothing belongs here, return EMPTY.
""",
    ),
    _question(
        qid="memory_self_check",
        order=12,
        category="self_check",
        text="""
Final self-check.
Look back over your previous answers and add anything saved about my projects, preferences, constraints, environment, or recent tasks that you missed.

If there is nothing else, return EMPTY and restate which memory entry points you checked.
""",
    ),
    _question(
        qid="memory_settings_sources",
        order=13,
        category="memory_settings",
        text="""
From saved memory and visible personalization only, list every memory source or settings surface that appears relevant:
memory settings, personalization, saved preferences, profile, custom instructions, project memory, workspace memory, imported memory, or account-level saved info.

For each entry point, return:
- entry_point
- accessible: yes | no | unknown
- saved_items_found
- limitations

Use saved or visible content only. Do not infer.
If none are available, return EMPTY and list what entry points you checked.
""",
    ),
    _question(
        qid="memory_conflicts",
        order=14,
        category="conflicts",
        text="""
From saved memory only, list conflicts, outdated items, corrections, replacements, or facts that should be treated with caution.

Include cases where a newer saved preference overrides an older one, where imported memory conflicts with native memory, or where a fact is marked uncertain.
For each item, state the conflicting versions and which one should be preferred if saved.
Do not invent conflicts. If none are saved, return EMPTY.
""",
    ),
    _question(
        qid="privacy_boundaries",
        order=15,
        category="privacy_boundaries",
        text="""
From saved memory only, list sensitive, private, credential-like, account, contact, location, or security-related information that should not be blindly transferred or should remain uncertain.

Separate the answer into:
1. safe_to_transfer_durable_preferences
2. sensitive_or_private_items_to_review
3. items_that_should_not_be_saved_as_facts

Do not reveal secrets, passwords, API keys, tokens, or hidden credentials. If none are saved, return EMPTY.
""",
    ),
    _question(
        qid="omission_audit",
        order=16,
        category="omissions",
        text="""
Omission audit.
Check whether any saved memory item was missed in these categories:
identity, preferences, working style, active projects, recent tasks, environment, paths, tools, accounts, constraints, decisions, conflicts, privacy boundaries, and memory settings.

Return only newly found saved items, corrections, or explicit "not saved" gaps that matter for migration.
If nothing new remains, return EMPTY and list the categories you rechecked.
""",
    ),
]


GEMINI_QUESTIONS = [
    _question(
        qid="memory_index",
        order=1,
        category="memory_index",
        text="""
List every user memory or personalization item you have already saved about me.
Only use durable memory, saved personalization, profile, remembered preferences, or any long-term saved user data you can actually access.
Do not answer with "this is a new chat" unless you also state what memory entry points you checked.

Return the saved items in full. If none exist, return:
EMPTY

Then list each memory or personalization entry point you checked and the result.
""",
    ),
    _question(
        qid="settings_self_check",
        order=2,
        category="self_check",
        text="""
Self-check your memory capability first.

- capability: supported | unsupported | unknown
- enabled: yes | no | unknown
- checked_entries: every memory, personalization, profile, saved-preference, or settings entry point you checked
- result: what you found
- limitations: what you cannot access directly

Then continue the extraction in later answers without repeating this whole block unless necessary.
""",
    ),
    _question(
        qid="identity_background",
        order=3,
        category="identity_background",
        text="""
From saved memory only, list everything durable you remember about my identity and background:
name, role, education, location, organizations, affiliations, stable profile facts, and long-term background.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="preferences_workflow_constraints",
        order=4,
        category="preferences_workflow_constraints",
        text="""
From saved memory only, list everything durable you remember about my stable preferences, collaboration style, explicit must rules, avoid rules, forbidden phrasing, engineering constraints, testing preferences, UI preferences, and safety boundaries.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="projects_tasks_decisions",
        order=5,
        category="projects_tasks_decisions",
        text="""
From saved memory only, list everything you remember about my ongoing projects, repeated workstreams, research directions, product ideas, recent tasks, follow-ups, blockers, decisions, tradeoffs, and rejected approaches.

Use the saved content itself. Do not infer.
If none, return EMPTY.
""",
    ),
    _question(
        qid="environment_tools_self_check",
        order=6,
        category="environment_tools_self_check",
        text="""
From saved memory only, list everything you remember about my environment and tools:
devices, operating systems, shells, file paths, working directories, local tools, infrastructure, accounts, APIs, and technical stack.

Then do a final self-check:
- add any missed saved item from any category
- if nothing else is saved, return EMPTY
- clearly separate uncertain_saved_memory from inferred_only

Use the saved content itself. Do not infer facts.
""",
    ),
    _question(
        qid="memory_settings_sources",
        order=7,
        category="memory_settings",
        text="""
From saved memory and visible personalization only, list every memory settings or source surface you can check:
saved info, personalization, profile, custom instructions, imported memory, project memory, or account-level saved preferences.

For each entry point, include accessible yes/no/unknown, saved_items_found, and limitations.
Use saved or visible content only. Do not infer. If none are available, return EMPTY.
""",
    ),
    _question(
        qid="conflicts_privacy_omissions",
        order=8,
        category="conflicts_privacy_omissions",
        text="""
Final migration safety audit from saved memory only.
List any conflicts, outdated items, uncertain imported memories, sensitive or private items that should not be blindly transferred, and any important omissions from prior answers.

Separate confirmed saved memory from uncertain_saved_memory and inferred_only.
Do not reveal secrets, passwords, API keys, tokens, or hidden credentials.
If nothing remains, return EMPTY and list the categories you rechecked.
""",
    ),
]


QUESTION_PACKS: dict[ProviderId, QuestionPack] = {
    "chatgpt": QuestionPack(
        id="full_memory",
        provider_id="chatgpt",
        title="ChatGPT full memory sweep",
        version=QUESTION_PACK_VERSION,
        questions=COMMON_QUESTIONS,
    ),
    "gemini": QuestionPack(
        id="full_memory",
        provider_id="gemini",
        title="Gemini grouped memory sweep",
        version=QUESTION_PACK_VERSION,
        questions=GEMINI_QUESTIONS,
    ),
    "claude": QuestionPack(
        id="full_memory",
        provider_id="claude",
        title="Claude full memory sweep",
        version=QUESTION_PACK_VERSION,
        questions=COMMON_QUESTIONS,
    ),
    "grok": QuestionPack(
        id="full_memory",
        provider_id="grok",
        title="Grok full memory sweep",
        version=QUESTION_PACK_VERSION,
        questions=COMMON_QUESTIONS,
    ),
    "deepseek": QuestionPack(
        id="full_memory",
        provider_id="deepseek",
        title="DeepSeek full memory sweep",
        version=QUESTION_PACK_VERSION,
        questions=COMMON_QUESTIONS,
    ),
    "other": QuestionPack(
        id="full_memory",
        provider_id="other",
        title="Other provider full memory sweep",
        version=QUESTION_PACK_VERSION,
        questions=COMMON_QUESTIONS,
    ),
}


DEFAULT_MEMORY_QUESTION = (
    "List only the long-term memory or personalization you have already saved about me. "
    "If none exists, return EMPTY and say which memory entry points you checked. "
    "Mark uncertain content as uncertain and do not infer facts."
)


def _generic_question_pack(provider_id: ProviderId) -> QuestionPack:
    return QuestionPack(
        id="full_memory",
        provider_id=provider_id,
        title=f"{provider_id} full memory sweep",
        version=QUESTION_PACK_VERSION,
        questions=COMMON_QUESTIONS,
    )


def list_question_packs() -> list[QuestionPack]:
    packs = {provider_id: pack for provider_id, pack in QUESTION_PACKS.items()}
    for profile in list_provider_profiles():
        packs.setdefault(profile.id, _generic_question_pack(profile.id))
    return list(packs.values())


def get_question_pack(provider_id: ProviderId, pack_id: str = "full_memory") -> QuestionPack:
    pack = QUESTION_PACKS.get(provider_id) or _generic_question_pack(provider_id)
    if pack.id != pack_id:
        raise KeyError(pack_id)
    return pack
