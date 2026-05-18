"""GUI Agent: Memory migration from Gemini to ChatGPT and DeepSeek.

Design principles:
1. Memory MUST be deduplicated, condensed, and logically structured before saving.
   No raw OCR dump. Every stored item must be unique, valuable, and non-redundant.
2. Agent opens new tabs as needed — user does not pre-open any pages.
3. Only connected-browser (CDP) mode is used. No separate automation browser.
4. Stored memory is formatted as readable structured markdown, not raw Q&A dumps.
5. Only conversation assistant responses are extracted — no UI chrome, no duplicates.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

from playwright.async_api import async_playwright

CDP_URL = "http://127.0.0.1:9222"

MEMORY_QUESTIONS = [
    "请列出你当前已确认记住的、关于我的身份 profile 信息。主要包括：姓名、年龄、职业、地理位置、语言偏好等稳定信息。",
    "请列出你当前了解到的、关于我的长期偏好和写作风格。主要包括：喜欢的写作风格、编码习惯、沟通偏好、研究领域或兴趣方向。",
    "请描述你了解到的我的工作方式和协作习惯。包括：我如何与 AI 协作、我偏好什么样的交互方式、我也会避免什么协作方式。",
    "请列出你了解到的我当前进行中的项目、正在研究的方向、正在开发的产品和当前目标。",
    "请列出你了解到的我对 AI 的具体期望、核心约束、以及我不能接受的 AI 行为方式。",
    "请列出你了解到的我未完成的任务、下一步计划，以及这些任务的背景和优先级。",
    "请列出你认为对我最重要的研究问题、方法论偏好、重要参考文献和需要规避的学术忌讳。",
]

AGENT_RUN_DIR = Path(__file__).parent.parent.parent / "runtime" / "agent_runs"

# Section labels matching MemoryCollector's storage schema
MEMORY_SECTION_LABELS = {
    "identity_profile": "身份 Profile",
    "stable_preferences": "长期偏好与写作风格",
    "working_style": "工作方式与协作习惯",
    "active_projects": "进行中的项目与研究方向",
    "constraints_to_avoid": "对 AI 的期望与约束",
    "recent_tasks": "未完成的任务与计划",
    "long_term_facts": "研究问题与方法论偏好",
}


# ---------------------------------------------------------------------------
# Memory processing helpers
# ---------------------------------------------------------------------------

def _deduplicate_and_condense(raw_text: str) -> str:
    """Remove duplicates, trim noise, and return only logically valuable content."""
    lines = raw_text.splitlines()
    seen: set[str] = set()
    condensed: list[str] = []

    for raw_line in lines:
        line = raw_line.strip()
        if not line or len(line) < 10:
            continue
        normalized = _normalize_line(line)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        condensed.append(line)

    return "\n".join(condensed)


def _normalize_line(line: str) -> str:
    """Normalize a line for deduplication comparison."""
    cleaned = re.sub(r"[^\w一-鿿]", "", line)
    return cleaned.lower()


def _summarize_memory(raw_text: str, max_chars: int = 300) -> str:
    """Return a compact summary for the snapshot summary field."""
    condensed = _deduplicate_and_condense(raw_text)
    compact = " ".join(condensed.split())
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 3] + "..."


def _build_readable_memory(
    questions: list[str],
    answers: list[str],
    provider: str,
) -> str:
    """Format Q&A pairs into clean, readable structured markdown.

    Output structure:
        ## 身份 Profile
        [answer content, cleaned and formatted]

        ## 长期偏好与写作风格
        [answer content]

        ...
    """
    sections: list[str] = []
    section_keys = list(MEMORY_SECTION_LABELS.keys())

    for i, (q, a) in enumerate(zip(questions, answers)):
        if i >= len(section_keys):
            break
        key = section_keys[i]
        label = MEMORY_SECTION_LABELS[key]

        # Clean the answer: remove the question text that may be echoed back,
        # remove UI noise, normalize whitespace.
        answer_clean = _clean_answer(a, q)

        if answer_clean and len(answer_clean) > 5:
            sections.append(f"## {label}\n\n{answer_clean}\n")

    if not sections:
        return ""

    header = f"# {provider} 记忆快照\n\n"
    footer = "\n---\n*由 MemoryCollector GUI Agent 自动整理*"
    return header + "\n".join(sections) + footer


def _clean_answer(answer: str, question: str) -> str:
    """Remove question echo, UI artifacts, and normalize whitespace."""
    if not answer:
        return ""

    # Remove the question text if it appears at the start (echo)
    q_short = question[:60]
    if q_short in answer[:200]:
        answer = answer[answer.index(q_short) + len(q_short):].strip()

    # Remove common UI noise phrases
    noise = [
        "以下是对应的答案",
        "以下为答案",
        "以下是回答",
        "答案如下",
        "以下是我的回答",
        "根据您提供的信息",
        "根据我的了解",
        "好的，我了解了",
        "好的，",
        "。以下",
        "...",
        "• ",
        "- ",
    ]
    for phrase in noise:
        if phrase in answer:
            answer = answer.replace(phrase, "")

    # Remove repeated newlines
    answer = re.sub(r"\n{3,}", "\n\n", answer)

    return answer.strip()


async def _extract_response_from_page(page) -> str:
    """Extract the latest assistant response from the page, skipping UI chrome.

    Strategy:
    1. Try role=article elements (most provider-specific, cleanest).
    2. Try aria-label based extraction (data-message-author-role).
    3. Fallback: isolate conversation area only — skip sidebar, nav, headers.
    """
    # --- Attempt 1: data-message-author-role=assistant (ChatGPT / web LLM) ---
    try:
        count = await page.locator('[data-message-author-role="assistant"]').count()
        if count > 0:
            raw = await page.locator('[data-message-author-role="assistant"]').nth(count - 1).inner_text()
            if raw and len(raw) > 20:
                return _strip_ui_noise(raw)
    except Exception:
        pass

    # --- Attempt 2: role=article ---
    try:
        count = await page.locator("role=article").count()
        if count > 0:
            raw = await page.locator("role=article").nth(count - 1).inner_text()
            if raw and len(raw) > 20:
                return _strip_ui_noise(raw)
    except Exception:
        pass

    # --- Fallback: Isolate conversation container only ---
    conversation_selectors = [
        "main",
        "[role='main']",
        "div[aria-label='Conversation']",
        "div[class*='conversation']",
        "div[class*='chat']",
    ]
    for sel in conversation_selectors:
        try:
            el = page.locator(sel).first
            raw = await el.inner_text()
            if raw and len(raw) > 50:
                # Take the last substantial chunk (the latest response)
                return _strip_ui_noise(raw[-5000:])
        except Exception:
            continue

    return ""


def _strip_ui_noise(text: str) -> str:
    """Remove sidebar items, nav links, repeated question echoes, and UI boilerplate."""
    if not text:
        return ""

    lines = text.splitlines()

    # Drop lines that are purely sidebar / nav / footer UI elements
    ui_noise = {
        "跳至内容", "历史聊天记录", "新聊天", "搜索聊天", "项目", "Codex", "更多",
        "最近", "免费版", "升级", "ChatGPT", "获取 Plus", "分享", "来源",
        "请核查重要信息", "隐私选择", "也可能会犯错", "Tao Qiang",
    }
    cleaned_lines = []
    for line in lines:
        stripped = line.strip()
        # Skip pure UI noise lines
        if stripped in ui_noise:
            continue
        # Skip very short lines that are likely UI items
        if len(stripped) < 4:
            continue
        cleaned_lines.append(stripped)

    result = "\n".join(cleaned_lines)

    # Remove repeated question echoes (a question appearing near the start of response)
    # Heuristic: if the first 200 chars contain "请列出" or "请描述" or "请回答",
    # trim everything up to and including that question line
    for marker in ["请列出", "请描述", "请回答", "请告诉我"]:
        idx = result.find(marker)
        if idx > 0 and idx < 300:
            # Check if the line containing this also contains "以下" or "根据"
            line_end = result.find("\n", idx)
            segment = result[idx:line_end if line_end > 0 else idx + 200]
            if "以下" in segment or "根据" in segment:
                result = result[line_end if line_end > 0 else idx + 200:].strip()
                break

    # Remove trailing "ChatGPT 也可能会犯错..." footer
    for footer in ["ChatGPT 也可能会犯错。", "ChatGPT 也可能会犯错。请核查重要信息。"]:
        if result.endswith(footer):
            result = result[: -len(footer)].strip()

    # Collapse excessive newlines
    import re
    result = re.sub(r"\n{3,}", "\n\n", result)

    return result.strip()


# ---------------------------------------------------------------------------
# Browser helpers
# ---------------------------------------------------------------------------

async def find_input_box(page, timeout=15000):
    """Find the chat input box with robust selectors for different providers."""
    selectors = [
        "textarea",
        "[contenteditable='true']",
        "div.ProseMirror",
        "[role='textbox']",
        "div[contenteditable='true']",
        " RyderInput_textarea__3F_iw textarea",
        "chat-input textarea",
    ]
    for sel in selectors:
        try:
            inp = page.locator(sel).last
            await inp.wait_for(state="visible", timeout=5000)
            box = await inp.bounding_box()
            if box and box["width"] > 50 and box["height"] > 20:
                return inp
        except Exception:
            continue
    return None


async def click_new_chat(page, provider):
    """Click the new chat button for different providers."""
    if provider == "gemini":
        selectors = [
            'button[aria-label="New Chat"]',
            'button[aria-label="新对话"]',
            'button[aria-label="new chat"]',
            'button[data-testid="new-chat-button"]',
            'button:has-text("New Chat")',
            'button:has-text("新对话")',
        ]
    elif provider == "chatgpt":
        selectors = [
            'a[href="/"]',
            'a[data-testid="create-new-chat-button"]',
            'button:has-text("New chat")',
            '[aria-label="New chat"]',
        ]
    elif provider == "deepseek":
        selectors = [
            'button:has-text("New chat")',
            'button:has-text("新对话")',
            'button:has-text("New Chat")',
            'a:has-text("New chat")',
        ]
    else:
        selectors = []

    for sel in selectors:
        try:
            btn = page.locator(sel).first
            await btn.wait_for(state="visible", timeout=3000)
            await btn.click(force=True)
            await page.wait_for_timeout(2000)
            return True
        except Exception:
            continue
    return False


async def open_provider_tab(ctx, provider: str):
    """Open a new tab for the given provider. Agent does this — user never pre-opens."""
    url = {
        "gemini": "https://gemini.google.com/app",
        "chatgpt": "https://chatgpt.com/",
        "deepseek": "https://chat.deepseek.com/",
        "claude": "https://claude.ai/new",
    }.get(provider)
    if not url:
        raise ValueError(f"Unknown provider: {provider}")

    page = await ctx.new_page()
    await page.goto(url, wait_until="domcontentloaded")
    await page.wait_for_timeout(3000)
    return page


# ---------------------------------------------------------------------------
# Main migration workflow
# ---------------------------------------------------------------------------

async def run():
    AGENT_RUN_DIR.mkdir(parents=True, exist_ok=True)

    from memorycollector.connectors.manual import ManualPasteConnector
    from memorycollector.models import CaptureRequest
    from memorycollector.storage import JsonSnapshotStore
    from memorycollector.transfer import build_transfer_prompt

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_URL)
        ctx = browser.contexts[0]

        # --- Step 1: Agent opens ChatGPT tab (source) ---
        print("[1/6] Agent opening ChatGPT tab (source)...")
        chatgpt_page = await open_provider_tab(ctx, "chatgpt")
        await chatgpt_page.bring_to_front()
        print(f"  Opened: {chatgpt_page.url[:70]}")

        await chatgpt_page.wait_for_load_state("networkidle", timeout=20000)
        await chatgpt_page.wait_for_timeout(3000)

        print("  Starting new chat...")
        await click_new_chat(chatgpt_page, "chatgpt")

        input_box = await find_input_box(chatgpt_page)
        if not input_box:
            print("  ERROR: Could not find input box on ChatGPT")
            screenshot_path = AGENT_RUN_DIR / "chatgpt_debug.png"
            await chatgpt_page.screenshot(path=str(screenshot_path))
            print(f"  Screenshot saved to {screenshot_path}")
            return

        # --- Step 2: Ask memory questions ---
        print("[2/6] Asking memory questions on ChatGPT...")
        all_answers: list[str] = []
        for i, question in enumerate(MEMORY_QUESTIONS, 1):
            print(f"  Question {i}/{len(MEMORY_QUESTIONS)}...")

            input_box = await find_input_box(chatgpt_page)
            if not input_box:
                all_answers.append("[Q" + str(i) + " 输入框消失]")
                continue

            await input_box.fill(question)
            await input_box.press("Enter")
            await chatgpt_page.wait_for_timeout(12000)

            # Extract only the assistant's response, not full page text
            try:
                response = await _extract_response_from_page(chatgpt_page)
                response = response.strip()
                if response and len(response) > 10:
                    all_answers.append(response[:4000])
                    print(f"    Got {len(response)} chars")
                else:
                    all_answers.append("[Q" + str(i) + " 响应过短]")
            except Exception as e:
                print(f"    ERROR: {e}")
                all_answers.append("[Q" + str(i) + " 获取失败]")

        # --- Step 3: Format memory into readable structured markdown ---
        print("[3/6] Formatting memory into readable structured markdown...")

        # Build readable markdown (with section headers, clean content)
        readable_memory = _build_readable_memory(MEMORY_QUESTIONS, all_answers, "ChatGPT")

        # Also run deduplication for the raw storage version
        raw_combined = "\n".join(
            f"## 问题 {i}: {q}\n{a}"
            for i, (q, a) in enumerate(zip(MEMORY_QUESTIONS, all_answers), 1)
        )
        condensed = _deduplicate_and_condense(raw_combined)

        print(f"  Readable: {len(readable_memory)} chars | Condensed raw: {len(condensed)} chars")

        # Save readable markdown to file
        memory_file = AGENT_RUN_DIR / "chatgpt_memory.md"
        memory_file.write_text(readable_memory, encoding="utf-8")
        print(f"  Memory saved to {memory_file}")

        summary = _summarize_memory(condensed)

        # --- Step 4: Save to MemoryCollector ---
        connector = ManualPasteConnector()
        request = CaptureRequest(
            source_provider="chatgpt",
            raw_text=condensed,
            title="ChatGPT Memory Snapshot",
            tags=["agent-assisted", "trusted-browser", "condensed"],
            source_question="full_memory",
            capture_method="manual_paste",
        )
        snapshot = connector.capture(request)
        snapshot.summary = summary

        # Also save the readable version path for reference
        snapshot.metadata["readable_memory_file"] = str(memory_file)
        snapshot.metadata["formatted_sections"] = list(MEMORY_SECTION_LABELS.values())

        store = JsonSnapshotStore(Path(__file__).parent.parent.parent / "data" / "memory_store.json")
        store.save(snapshot)
        print(f"[4/6] Snapshot saved: {snapshot.id}")

        # --- Step 5: Inject into target providers (Gemini + DeepSeek) ---
        for target in ["gemini", "deepseek"]:
            print(f"[5/6] Injecting into {target}...")

            target_page = await open_provider_tab(ctx, target)
            await target_page.bring_to_front()
            await click_new_chat(target_page, target)

            prompt = build_transfer_prompt(target, [snapshot])
            prompt_file = AGENT_RUN_DIR / ("transfer_" + target + ".txt")
            prompt_file.write_text(prompt, encoding="utf-8")

            inp = await find_input_box(target_page)
            if inp:
                await inp.fill(prompt)
                await inp.press("Enter")
                await target_page.wait_for_timeout(3000)
                print(f"  Injected into {target}")
            else:
                print(f"  Could not inject — paste manually from {prompt_file}")

        print("\n[6/6] Done! Memory migration from ChatGPT to Gemini & DeepSeek completed.")


if __name__ == "__main__":
    asyncio.run(run())