from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import html
import json
import platform
import re
import shutil
import subprocess
import time
from typing import Callable

from memorycollection.automation.jobs import AutomationResponse
from memorycollection.extraction import CollectionReport, assess_answer_quality, collect_with_retries
from memorycollection.models import ProviderId
from memorycollection.transfer import provider_name
from memorycollection.web_llm.provider_profiles import get_provider_profile


BROWSER_COLLECTION_PROVIDERS: set[ProviderId] = {"chatgpt", "gemini"}
BROWSER_INJECTION_PROVIDERS: set[ProviderId] = {"chatgpt", "gemini", "claude", "deepseek"}


@dataclass(frozen=True)
class TransportAttempt:
    name: str
    ok: bool
    reason: str
    at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    details: dict[str, object] = field(default_factory=dict)

    def as_metadata(self) -> dict[str, object]:
        return {
            "name": self.name,
            "ok": self.ok,
            "reason": self.reason,
            "at": self.at,
            "details": self.details,
        }


@dataclass(frozen=True)
class TransportChoice:
    selected: str
    attempts: list[TransportAttempt]


class OpenCliTransport:
    def __init__(
        self,
        *,
        binary_finder: Callable[[str], str | None] = shutil.which,
        command_runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
        timeout_seconds: int = 240,
        browser_textbox_wait_seconds: float = 12.0,
        browser_textbox_poll_seconds: float = 1.0,
        browser_answer_poll_seconds: float = 1.0,
        browser_answer_min_settle_seconds: float = 2.0,
        browser_injection_min_settle_seconds: float = 1.0,
    ):
        self.binary_finder = binary_finder
        self.command_runner = command_runner
        self.timeout_seconds = timeout_seconds
        self.browser_textbox_wait_seconds = browser_textbox_wait_seconds
        self.browser_textbox_poll_seconds = browser_textbox_poll_seconds
        self.browser_answer_poll_seconds = browser_answer_poll_seconds
        self.browser_answer_min_settle_seconds = browser_answer_min_settle_seconds
        self.browser_injection_min_settle_seconds = browser_injection_min_settle_seconds
        self._binary: str | None = None
        self._commands: list[dict] | None = None
        self.last_collection_report: CollectionReport | None = None

    def probe(self) -> TransportAttempt:
        binary = self.binary_finder("opencli")
        if not binary:
            return TransportAttempt(name="opencli", ok=False, reason="opencli binary not found")
        self._binary = binary
        try:
            result = self.command_runner(
                [binary, "list", "-f", "json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_seconds,
            )
        except Exception as error:
            return TransportAttempt(name="opencli", ok=False, reason=f"opencli probe failed: {error}")

        if result.returncode != 0:
            stderr = (result.stderr or "").strip()
            return TransportAttempt(
                name="opencli",
                ok=False,
                reason=f"opencli list failed with exit code {result.returncode}: {stderr}",
            )

        try:
            commands = json.loads(result.stdout or "[]")
        except json.JSONDecodeError as error:
            return TransportAttempt(name="opencli", ok=False, reason=f"opencli returned invalid json: {error}")

        command_count = len(commands) if isinstance(commands, list) else 0
        self._commands = commands if isinstance(commands, list) else []
        return TransportAttempt(
            name="opencli",
            ok=True,
            reason="opencli available",
            details={"command_count": command_count},
        )

    def supports_provider(self, provider_id: ProviderId) -> bool:
        if self._commands is None:
            attempt = self.probe()
            if not attempt.ok:
                return False
        if provider_id in BROWSER_COLLECTION_PROVIDERS:
            return True
        assert self._commands is not None
        return any(
            command.get("site") == provider_id and command.get("name") == "ask"
            for command in self._commands
            if isinstance(command, dict)
        )

    def collect_question_pack(self, provider_id: ProviderId, questions: list) -> list[AutomationResponse]:
        if provider_id in BROWSER_COLLECTION_PROVIDERS:
            return self._collect_question_pack_via_browser(provider_id, questions)

        first_prompt = True

        def ask_question(question, prompt_text: str, *, round_index: int) -> str:
            nonlocal first_prompt
            result = self._run_ask(provider_id, prompt_text, new_chat=first_prompt)
            first_prompt = False
            if result.returncode != 0:
                raise RuntimeError((result.stderr or result.stdout or "OpenCLI returned no response").strip())
            answer = (result.stdout or "").strip()
            if not answer:
                raise RuntimeError((result.stderr or "OpenCLI returned no response").strip())
            return answer

        report = collect_with_retries(
            questions,
            ask_question,
            progress_callback=lambda event: _print_collection_progress("opencli", provider_id, event),
        )
        self.last_collection_report = report
        return report.responses

    def inject_prompt(self, provider_id: ProviderId, prompt: str) -> dict:
        if provider_id in BROWSER_INJECTION_PROVIDERS:
            return self._inject_prompt_via_browser(provider_id, prompt)
        result = self._run_ask(provider_id, prompt, new_chat=True)
        if result.returncode != 0:
            return {
                "ok": False,
                "provider_id": provider_id,
                "url": "",
                "message": (result.stderr or result.stdout or "OpenCLI injection failed").strip(),
            }
        return {
            "ok": True,
            "provider_id": provider_id,
            "url": f"opencli://{provider_id}/new",
            "message": (result.stdout or "").strip(),
        }

    def extract_saved_memories_from_settings(
        self,
        provider_id: ProviderId,
        *,
        session_name: str | None = None,
    ) -> dict:
        if provider_id != "chatgpt":
            return {
                "ok": False,
                "provider_id": provider_id,
                "entries": [],
                "checked_entries": [],
                "message": f"Settings memory extraction is not implemented for {provider_name(provider_id)}.",
                "unsupported": True,
            }

        session = session_name or f"memorycollection-{provider_id}-settings"
        checked_entries = ["Personalization", "Manage memories"]
        open_result = self._run_browser(session, "open", "https://chatgpt.com/#settings/Personalization")
        if open_result.returncode != 0:
            return {
                "ok": False,
                "provider_id": provider_id,
                "entries": [],
                "checked_entries": checked_entries,
                "message": self._browser_failure_message(
                    provider_id,
                    open_result,
                    "open ChatGPT Personalization settings.",
                ),
            }

        clicked = self._browser_click_by_name(session, ["Manage memories", "管理记忆", "管理"])
        if not clicked:
            clicked = self._browser_click_matching_entry(
                session,
                role="button",
                candidates=["Manage memories", "管理记忆", "管理"],
            )
        if not clicked:
            clicked = self._click_chatgpt_manage_memories(session)
        if not clicked:
            return {
                "ok": False,
                "provider_id": provider_id,
                "entries": [],
                "checked_entries": checked_entries,
                "message": self._browser_failure_message(
                    provider_id,
                    None,
                    "open ChatGPT Personalization > Manage memories.",
                ),
            }

        entries = self._wait_for_chatgpt_settings_entries(session)
        if not entries:
            return {
                "ok": False,
                "provider_id": provider_id,
                "entries": [],
                "checked_entries": checked_entries,
                "message": self._browser_failure_message(
                    provider_id,
                    None,
                    "read the ChatGPT saved memories dialog.",
                ),
            }

        return {
            "ok": True,
            "provider_id": provider_id,
            "entries": entries,
            "checked_entries": checked_entries,
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "source": "chatgpt_personalization_manage_memory",
            "url": "https://chatgpt.com/#settings/Personalization",
            "message": f"Extracted {len(entries)} saved memories from ChatGPT settings.",
        }

    def inject_saved_memories_via_settings(
        self,
        provider_id: ProviderId,
        import_text: str,
        *,
        session_name: str | None = None,
    ) -> dict:
        if provider_id != "gemini":
            return {
                "ok": False,
                "provider_id": provider_id,
                "message": f"Settings memory import is not implemented for {provider_name(provider_id)}.",
            }

        session = session_name or f"memorycollection-{provider_id}-settings"
        checked_entries = ["Settings & help", "Saved info / Personalization", "Import memory"]
        open_result = self._run_browser(session, "open", "https://gemini.google.com/import")
        if open_result.returncode != 0:
            return {
                "ok": False,
                "provider_id": provider_id,
                "message": self._browser_failure_message(
                    provider_id,
                    open_result,
                    "open Gemini and reach the Import memory controls.",
                ),
            }

        imported = self._attempt_gemini_settings_import(session, import_text)
        if not imported:
            return {
                "ok": False,
                "provider_id": provider_id,
                "message": (
                    "USER_ACTION_REQUIRED\n"
                    f"Provider: {provider_name(provider_id)}\n"
                    "Page: Gemini settings / Import memory\n"
                    "What the user must do: open Gemini Settings, navigate to Saved info or Personalization, and bring the Import memory dialog or textbox into view.\n"
                    "Why: OpenCLI could not locate the Import memory controls automatically.\n"
                    'How to continue: rerun the same MemoryCollection step after the Import memory textbox/button is visible.'
                ),
                "checked_entries": checked_entries,
            }

        return {
            "ok": True,
            "provider_id": provider_id,
            "url": "https://gemini.google.com/import",
            "checked_entries": checked_entries,
            "message": "Imported memory through Gemini settings.",
        }

    def _run_ask(self, provider_id: ProviderId, prompt: str, *, new_chat: bool) -> subprocess.CompletedProcess:
        binary = self._binary or self.binary_finder("opencli")
        if not binary:
            raise RuntimeError("opencli binary not found")
        self._binary = binary
        return self.command_runner(
            [
                binary,
                provider_id,
                "ask",
                prompt,
                "--new",
                "true" if new_chat else "false",
                "--timeout",
                str(max(self.timeout_seconds, 180)),
                "-f",
                "plain",
                "--window",
                "foreground",
                "--site-session",
                "persistent",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(self.timeout_seconds, 180) + 30,
        )

    def _collect_question_pack_via_browser(self, provider_id: ProviderId, questions: list) -> list[AutomationResponse]:
        session_name = f"{provider_id}-browser-collect"
        page_url = _provider_url_for_browser(provider_id)
        open_result = self._run_browser(session_name, "open", page_url)
        if open_result.returncode != 0:
            raise RuntimeError(self._browser_failure_message(provider_id, open_result, f"open {provider_name(provider_id)}"))

        self._open_new_chat_if_available(session_name, provider_id)

        def ask_question(question, prompt_text: str, *, round_index: int) -> str:
            if provider_id == "gemini":
                before_html = self._browser_page_html(session_name)
                self._browser_fill_large_textbox(session_name, prompt_text)
            else:
                before_html = self._browser_main_html(session_name)
                self._browser_fill_textbox(session_name, prompt_text)
            self._browser_submit_prompt(session_name)
            if provider_id == "chatgpt":
                return self._wait_for_chatgpt_browser_answer(
                    session_name,
                    before_html=before_html,
                    prompt_text=prompt_text,
                    timeout_seconds=300.0 if round_index > 1 else 240.0,
                    minimum_settle_seconds=self.browser_answer_min_settle_seconds,
                )
            if provider_id == "gemini":
                return self._wait_for_gemini_browser_answer(
                    session_name,
                    before_html=before_html,
                    prompt_text=prompt_text,
                    timeout_seconds=300.0 if round_index > 1 else 240.0,
                    minimum_settle_seconds=self.browser_answer_min_settle_seconds,
                )
            before_text = _text_from_html(before_html)
            return self._wait_for_browser_answer(
                session_name,
                before_text=before_text,
                prompt_text=prompt_text,
                timeout_seconds=300.0 if round_index > 1 else 240.0,
                minimum_settle_seconds=self.browser_answer_min_settle_seconds,
                require_complete_answer=True,
            )

        report = collect_with_retries(
            questions,
            ask_question,
            progress_callback=lambda event: _print_collection_progress("opencli-browser", provider_id, event),
        )
        self.last_collection_report = report
        return report.responses

    def _inject_prompt_via_browser(self, provider_id: ProviderId, prompt: str) -> dict:
        session_name = f"{provider_id}-browser-inject"
        page_url = _provider_url_for_browser(provider_id)
        open_result = self._run_browser(session_name, "open", page_url)
        if open_result.returncode != 0:
            return {
                "ok": False,
                "provider_id": provider_id,
                "url": "",
                "message": self._browser_failure_message(
                    provider_id,
                    open_result,
                    f"open {provider_name(provider_id)} for prompt injection.",
                ),
            }

        try:
            self._open_new_chat_if_available(session_name, provider_id)
        except RuntimeError as error:
            return {
                "ok": False,
                "provider_id": provider_id,
                "url": "",
                "message": str(error),
            }
        before_text = self._browser_main_text(session_name)
        try:
            self._browser_fill_large_textbox(session_name, prompt)
            self._browser_submit_prompt(session_name)
        except RuntimeError as error:
            return {
                "ok": False,
                "provider_id": provider_id,
                "url": "",
                "message": str(error),
            }

        ack_text = ""
        try:
            ack_text = self._wait_for_browser_answer(
                session_name,
                before_text=before_text,
                prompt_text=prompt,
                timeout_seconds=90.0,
                minimum_settle_seconds=self.browser_injection_min_settle_seconds,
                require_complete_answer=False,
            )
        except RuntimeError:
            after_text = self._browser_main_text(session_name)
            if after_text == before_text:
                return {
                    "ok": False,
                    "provider_id": provider_id,
                    "url": "",
                    "message": "Prompt submission did not change the provider page or produce an acknowledgement.",
                }
            ack_text = "Prompt submitted via OpenCLI browser and page content changed."

        return {
            "ok": True,
            "provider_id": provider_id,
            "url": f"opencli://{provider_id}/new",
            "message": ack_text,
        }

    def _run_browser(self, session_name: str, *arguments: str) -> subprocess.CompletedProcess:
        binary = self._binary or self.binary_finder("opencli")
        if not binary:
            raise RuntimeError("opencli binary not found")
        self._binary = binary
        return self.command_runner(
            [binary, "browser", session_name, *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(self.timeout_seconds, 180) + 30,
        )

    def _browser_click_by_name(self, session_name: str, names: list[str]) -> bool:
        for name in names:
            result = self._run_browser(session_name, "click", "--name", name)
            if result.returncode == 0:
                return True
        return False

    def _browser_click_matching_entry(
        self,
        session_name: str,
        *,
        role: str,
        candidates: list[str],
    ) -> bool:
        lowered_candidates = [candidate.strip().lower() for candidate in candidates if candidate.strip()]
        if not lowered_candidates:
            return False
        result = self._run_browser(session_name, "find", "--role", role)
        if result.returncode != 0:
            return False
        payload = _parse_json_payload(result.stdout)
        entries = payload.get("entries")
        if not isinstance(entries, list):
            return False
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            if entry.get("visible") is False:
                continue
            ref = entry.get("ref")
            if ref is None:
                continue
            haystacks: list[str] = []
            text = entry.get("text")
            if isinstance(text, str):
                haystacks.append(text.strip().lower())
            attrs = entry.get("attrs")
            if isinstance(attrs, dict):
                for key in ("aria-label", "title", "placeholder", "href"):
                    value = attrs.get(key)
                    if isinstance(value, str):
                        haystacks.append(value.strip().lower())
            if any(candidate in haystack for haystack in haystacks for candidate in lowered_candidates):
                click_result = self._run_browser(session_name, "click", str(ref))
                if click_result.returncode == 0:
                    return True
        return False

    def _open_new_chat_if_available(self, session_name: str, provider_id: ProviderId | None = None) -> None:
        for command in _opencli_new_chat_commands(provider_id):
            result = self._run_browser(session_name, *command)
            if result.returncode == 0:
                return
        raise RuntimeError(
            "OpenCLI browser could not activate a clean new chat. Complete login or open a blank new chat, then retry."
        )

    def _browser_fill_textbox(self, session_name: str, prompt_text: str) -> None:
        textbox_ref = self._browser_primary_textbox_ref(session_name)
        if self._browser_replace_textbox_value(session_name, textbox_ref, prompt_text):
            actual = self._browser_read_textbox_value(session_name, textbox_ref)
            if _normalize_textbox_value(actual) == _normalize_textbox_value(prompt_text):
                return
        fill_commands: list[list[str]] = []
        if textbox_ref:
            fill_commands.append(["fill", textbox_ref, prompt_text])
        fill_commands.extend(
            [
                ["fill", "--role", "textbox", prompt_text],
                ["fill", "textarea", prompt_text],
                ["fill", "[contenteditable='true']", prompt_text],
            ]
        )
        for command in fill_commands:
            result = self._run_browser(session_name, *command)
            if result.returncode != 0 and not _browser_fill_result_looks_successful(result.stdout):
                continue
            actual = self._browser_read_textbox_value(session_name, textbox_ref)
            if _normalize_textbox_value(actual) == _normalize_textbox_value(prompt_text):
                return
        raise RuntimeError("OpenCLI browser could not find a visible chat textbox.")

    def _browser_submit_prompt(self, session_name: str) -> None:
        for command in (
            ["click", "--testid", "send-button"],
            ["click", "--name", "Send prompt"],
            ["click", "--name", "发送"],
        ):
            result = self._run_browser(session_name, *command)
            if result.returncode == 0:
                return
        key_result = self._run_browser(session_name, "keys", "Enter")
        if key_result.returncode != 0:
            raise RuntimeError("OpenCLI browser could not submit the prompt.")

    def _browser_fill_large_textbox(self, session_name: str, text: str, *, chunk_size: int = 500) -> None:
        textbox_ref = self._browser_primary_textbox_ref(session_name)
        normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")
        chunks = [normalized_text[index : index + chunk_size] for index in range(0, len(normalized_text), chunk_size)] or [""]
        if not self._browser_replace_textbox_value(session_name, textbox_ref, ""):
            raise RuntimeError("OpenCLI browser could not clear the textbox before prompt injection.")
        self._browser_focus_textbox(session_name, textbox_ref)
        accumulated = ""
        for chunk in chunks:
            accumulated += chunk
            if len(accumulated) > _browser_fill_command_char_limit():
                raise RuntimeError(
                    "OpenCLI browser cannot safely fill this prompt length on the current platform. "
                    "Use the CDP fallback for this injection."
                )
            if not self._browser_append_or_replace_textbox_value(session_name, textbox_ref, chunk, accumulated):
                raise RuntimeError("OpenCLI browser could not write the next prompt chunk into the textbox.")
            actual = self._browser_read_textbox_value(session_name, textbox_ref)
            if _normalize_textbox_value(actual) != _normalize_textbox_value(accumulated):
                raise RuntimeError("OpenCLI browser overwrote earlier prompt chunks instead of appending them.")
        final_value = self._browser_read_textbox_value(session_name, textbox_ref)
        if _normalize_textbox_value(final_value) != _normalize_textbox_value(normalized_text):
            raise RuntimeError("OpenCLI browser did not preserve the full prompt text before submit.")

    def _browser_append_or_replace_textbox_value(
        self,
        session_name: str,
        textbox_ref: str | None,
        chunk: str,
        accumulated: str,
    ) -> bool:
        if self._browser_append_textbox_chunk_via_eval(session_name, chunk):
            actual = self._browser_read_textbox_value(session_name, textbox_ref)
            if _normalize_textbox_value(actual) == _normalize_textbox_value(accumulated):
                return True
        return self._browser_replace_textbox_value(session_name, textbox_ref, accumulated)

    def _browser_replace_textbox_value(self, session_name: str, textbox_ref: str | None, text: str) -> bool:
        if self._browser_set_textbox_value_via_eval(session_name, text):
            actual = self._browser_read_textbox_value(session_name, textbox_ref)
            if _normalize_textbox_value(actual) == _normalize_textbox_value(text):
                return True
        if _requires_eval_browser_write(text):
            return False
        commands: list[list[str]] = [
            ["fill", "textarea", text],
            ["fill", "[contenteditable='true']", text],
            ["fill", "--role", "textbox", text],
        ]
        if textbox_ref:
            commands.append(["fill", textbox_ref, text])
        for command in commands:
            result = self._run_browser(session_name, *command)
            if result.returncode != 0 and not _browser_fill_result_looks_successful(result.stdout):
                continue
            actual = self._browser_read_textbox_value(session_name, textbox_ref)
            if _normalize_textbox_value(actual) == _normalize_textbox_value(text):
                return True
        return False

    def _browser_set_textbox_value_via_eval(self, session_name: str, text: str) -> bool:
        script = (
            "(() => {"
            "const candidates = ["
            "  ...document.querySelectorAll('textarea'),"
            "  ...document.querySelectorAll(\"[contenteditable='true']\"),"
            "];"
            "const visible = candidates.find((el) => {"
            "  const rect = el.getBoundingClientRect();"
            "  const style = window.getComputedStyle(el);"
            "  return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';"
            "}) || candidates[0];"
            "if (!visible) return '';"
            f"const nextValue = {json.dumps(text)};"
            "visible.focus();"
            "if ('value' in visible) {"
            "  visible.value = nextValue;"
            "  visible.dispatchEvent(new InputEvent('input', { bubbles: true, data: nextValue, inputType: 'insertText' }));"
            "  visible.dispatchEvent(new Event('change', { bubbles: true }));"
            "  return visible.value || '';"
            "}"
            "visible.textContent = nextValue;"
            "visible.dispatchEvent(new InputEvent('input', { bubbles: true, data: nextValue, inputType: 'insertText' }));"
            "visible.dispatchEvent(new Event('change', { bubbles: true }));"
            "return visible.innerText || visible.textContent || '';"
            "})()"
        )
        result = self._run_browser(session_name, "eval", script)
        return result.returncode == 0

    def _browser_append_textbox_chunk_via_eval(self, session_name: str, chunk: str) -> bool:
        script = (
            "(() => {"
            "const el = document.querySelector('textarea') || document.querySelector(\"[contenteditable='true']\");"
            "if (!el) return '';"
            f"const chunk = {json.dumps(chunk)};"
            "if ('value' in el) {"
            "  el.focus();"
            "  el.value = (el.value || '') + chunk;"
            "  el.dispatchEvent(new Event('input', { bubbles: true }));"
            "  el.dispatchEvent(new Event('change', { bubbles: true }));"
            "  return el.value || '';"
            "}"
            "el.focus();"
            "el.innerText = (el.innerText || '') + chunk;"
            "el.dispatchEvent(new Event('input', { bubbles: true }));"
            "return el.innerText || '';"
            "})()"
        )
        result = self._run_browser(session_name, "eval", script)
        return result.returncode == 0

    def _browser_focus_textbox(self, session_name: str, textbox_ref: str | None) -> None:
        try:
            if textbox_ref:
                focus_result = self._run_browser(session_name, "focus", textbox_ref)
                if focus_result.returncode == 0:
                    return
            self._run_browser(session_name, "focus", "textarea")
        except Exception:
            return

    def _browser_read_textbox_value(self, session_name: str, textbox_ref: str | None) -> str:
        for selector, value_expr in (
            ("textarea", "el.value"),
            ("[contenteditable='true']", "el.innerText"),
        ):
            value = self._browser_read_selector_value_via_eval(session_name, selector, value_expr)
            if value:
                return value
        commands: list[list[str]] = [
            ["get", "value", "textarea"],
            ["get", "text", "textarea"],
            ["get", "text", "[contenteditable='true']"],
        ]
        if textbox_ref:
            commands.extend((["get", "value", textbox_ref], ["get", "text", textbox_ref]))
        for command in commands:
            result = self._run_browser(session_name, *command)
            if result.returncode != 0:
                continue
            payload = _parse_json_payload(result.stdout)
            value = payload.get("value")
            if isinstance(value, str):
                return value
            if result.stdout:
                return result.stdout
        return ""

    def _browser_read_selector_value_via_eval(self, session_name: str, selector: str, value_expr: str) -> str:
        script = (
            "(() => {"
            f"const el = document.querySelector({json.dumps(selector)});"
            "if (!el) return '';"
            f"return {value_expr} ?? '';"
            "})()"
        )
        result = self._run_browser(session_name, "eval", script)
        if result.returncode != 0:
            return ""
        return result.stdout.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")

    def _browser_primary_textbox_ref(self, session_name: str) -> str | None:
        for command in (
            ["find", "--css", "textarea"],
            ["find", "--css", "[contenteditable='true']"],
            ["find", "--role", "textbox"],
        ):
            try:
                result = self._run_browser(session_name, *command)
            except Exception:
                continue
            if result.returncode != 0:
                continue
            payload = _parse_json_payload(result.stdout)
            entries = payload.get("entries")
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                if entry.get("visible") is False:
                    continue
                ref = entry.get("ref")
                if ref is not None:
                    return str(ref)
        return None

    def _wait_for_browser_primary_textbox_ref(
        self,
        session_name: str,
        *,
        timeout_seconds: float = 12.0,
        poll_seconds: float = 1.0,
    ) -> str | None:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            textbox_ref = self._browser_primary_textbox_ref(session_name)
            if textbox_ref:
                return textbox_ref
            time.sleep(poll_seconds)
        return self._browser_primary_textbox_ref(session_name)

    def _browser_main_text(self, session_name: str) -> str:
        return _text_from_html(self._browser_main_html(session_name))

    def _browser_main_html(self, session_name: str) -> str:
        result = self._run_browser(session_name, "get", "html", "--selector", "main", "--as", "html", "--max", "0")
        if result.returncode != 0:
            return ""
        return result.stdout

    def _browser_page_html(self, session_name: str) -> str:
        result = self._run_browser(session_name, "get", "html")
        if result.returncode != 0:
            return ""
        return result.stdout

    def _wait_for_chatgpt_browser_answer(
        self,
        session_name: str,
        *,
        before_html: str,
        prompt_text: str,
        timeout_seconds: float,
        minimum_settle_seconds: float,
    ) -> str:
        deadline = time.monotonic() + timeout_seconds
        best = ""
        stable_count = 0
        first_candidate_at: float | None = None
        before_answer = _extract_chatgpt_latest_assistant_answer_from_html(before_html)
        while time.monotonic() < deadline:
            after_html = self._browser_main_html(session_name)
            candidate = _extract_chatgpt_latest_assistant_answer_from_html(after_html)
            if candidate == before_answer:
                time.sleep(self.browser_answer_poll_seconds)
                continue
            cleaned = _sanitize_browser_answer(candidate, prompt_text=prompt_text)
            if cleaned and cleaned != best:
                best = cleaned
                stable_count = 0
                if first_candidate_at is None:
                    first_candidate_at = time.monotonic()
            elif cleaned and cleaned == best:
                stable_count += 1
            candidate_age = 0.0 if first_candidate_at is None else time.monotonic() - first_candidate_at
            if (
                best
                and _looks_like_completed_browser_answer(best)
                and stable_count >= 2
                and candidate_age >= minimum_settle_seconds
                and self._browser_input_ready_for_next_prompt(session_name)
            ):
                return best
            time.sleep(self.browser_answer_poll_seconds)
        if best:
            return best
        raise RuntimeError("No stable provider answer was detected before timeout.")

    def _wait_for_gemini_browser_answer(
        self,
        session_name: str,
        *,
        before_html: str,
        prompt_text: str,
        timeout_seconds: float,
        minimum_settle_seconds: float,
    ) -> str:
        deadline = time.monotonic() + timeout_seconds
        best = ""
        stable_count = 0
        before_answer = _extract_gemini_latest_assistant_answer_from_html(before_html)
        while time.monotonic() < deadline:
            after_html = self._browser_page_html(session_name)
            candidate = _extract_gemini_latest_assistant_answer_from_html(after_html)
            if candidate == before_answer:
                time.sleep(self.browser_answer_poll_seconds)
                continue
            cleaned = _sanitize_browser_answer(candidate, prompt_text=prompt_text)
            if cleaned and cleaned != best:
                best = cleaned
                stable_count = 0
            elif cleaned and cleaned == best:
                stable_count += 1
            compact = re.sub(r"\s+", "", best)
            if (
                best
                and stable_count >= 1
                and self._browser_input_ready_for_next_prompt(session_name)
                and (
                    _looks_like_completed_browser_answer(best)
                    or compact.upper().startswith("EMPTY")
                    or len(compact) >= 40
                )
            ):
                return best
            time.sleep(self.browser_answer_poll_seconds)
        if best:
            return best
        raise RuntimeError("No stable provider answer was detected before timeout.")

    def _wait_for_browser_answer(
        self,
        session_name: str,
        *,
        before_text: str,
        prompt_text: str,
        timeout_seconds: float,
        minimum_settle_seconds: float,
        require_complete_answer: bool,
    ) -> str:
        deadline = time.monotonic() + timeout_seconds
        best = ""
        stable_count = 0
        first_candidate_at: float | None = None
        while time.monotonic() < deadline:
            after_text = self._browser_main_text(session_name)
            delta = _diff_browser_text(before_text, after_text)
            cleaned = _sanitize_browser_answer(delta, prompt_text=prompt_text)
            if cleaned and cleaned != best:
                best = cleaned
                stable_count = 0
                if first_candidate_at is None:
                    first_candidate_at = time.monotonic()
            elif cleaned and cleaned == best:
                stable_count += 1
            candidate_age = 0.0 if first_candidate_at is None else time.monotonic() - first_candidate_at
            looks_complete = _looks_like_completed_browser_answer(best)
            if (
                best
                and not require_complete_answer
                and stable_count >= 1
                and candidate_age >= minimum_settle_seconds
                and self._browser_input_ready_for_next_prompt(session_name)
            ):
                return best
            if (
                best
                and looks_complete
                and stable_count >= 2
                and candidate_age >= minimum_settle_seconds
                and self._browser_input_ready_for_next_prompt(session_name)
            ):
                return best
            time.sleep(self.browser_answer_poll_seconds)
        if best:
            return best
        raise RuntimeError("No stable provider answer was detected before timeout.")

    def _browser_find_first_ref(self, session_name: str, *, role: str) -> str | None:
        result = self._run_browser(session_name, "find", "--role", role)
        if result.returncode != 0:
            return None
        payload = _parse_json_payload(result.stdout)
        entries = payload.get("entries")
        if not isinstance(entries, list) or not entries:
            return None
        first = entries[0]
        if not isinstance(first, dict):
            return None
        ref = first.get("ref")
        return str(ref) if ref is not None else None

    def _browser_input_ready_for_next_prompt(self, session_name: str) -> bool:
        script = (
            "(() => {"
            "const textCandidates = ["
            "  ...document.querySelectorAll('textarea'),"
            "  ...document.querySelectorAll(\"[contenteditable='true']\"),"
            "  ...document.querySelectorAll(\"[role='textbox']\"),"
            "];"
            "const textbox = textCandidates.find((el) => {"
            "  const rect = el.getBoundingClientRect();"
            "  const style = window.getComputedStyle(el);"
            "  return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';"
            "}) || textCandidates[0];"
            "if (!textbox) return 'false';"
            "const disabled = textbox.disabled === true || textbox.readOnly === true || textbox.getAttribute('aria-disabled') === 'true' || textbox.getAttribute('contenteditable') === 'false';"
            "if (disabled) return 'false';"
            "const sendCandidates = ["
            "  document.querySelector('[data-testid=\"send-button\"]'),"
            "  ...document.querySelectorAll('button[aria-label]'),"
            "  ...document.querySelectorAll('button'),"
            "];"
            "const sendButton = sendCandidates.find((el) => {"
            "  if (!el) return false;"
            "  const label = `${el.getAttribute('aria-label') || ''} ${el.textContent || ''}`.toLowerCase();"
            "  return label.includes('send') || label.includes('发送') || label.includes('submit') || label.includes('run');"
            "});"
            "if (!sendButton) return 'true';"
            "const sendDisabled = sendButton.disabled === true || sendButton.getAttribute('aria-disabled') === 'true';"
            "return sendDisabled ? 'false' : 'true';"
            "})()"
        )
        result = self._run_browser(session_name, "eval", script)
        if result.returncode != 0:
            return True
        value = (result.stdout or "").strip().lower()
        if value in {"false", "0", "no"}:
            return False
        return True

    def _attempt_gemini_settings_import(self, session_name: str, import_text: str) -> bool:
        import_entry_names = [
            "Import memory to Gemini",
            "Import memories",
            "Import memory",
            "导入记忆到 Gemini",
            "导入记忆",
            "导入记忆内容",
        ]
        click_sequences = [
            ["Settings & help", "设置和帮助", "Settings"],
            import_entry_names,
            ["Saved info", "保存的信息", "Personalization", "个性化"],
            import_entry_names,
        ]
        wait_kwargs = {
            "timeout_seconds": self.browser_textbox_wait_seconds,
            "poll_seconds": self.browser_textbox_poll_seconds,
        }
        if not self._wait_for_browser_primary_textbox_ref(session_name, **wait_kwargs):
            direct_open = self._run_browser(session_name, "open", "https://gemini.google.com/import")
            if direct_open.returncode != 0:
                return False
        if not self._wait_for_browser_primary_textbox_ref(session_name, **wait_kwargs):
            for names in click_sequences:
                clicked = self._browser_click_by_name(session_name, names)
                if not clicked:
                    clicked = self._browser_click_matching_entry(session_name, role="button", candidates=names)
                if not clicked:
                    clicked = self._browser_click_matching_entry(session_name, role="menuitem", candidates=names)
                if clicked and names is import_entry_names:
                    break

        textbox_ref = self._wait_for_browser_primary_textbox_ref(session_name, **wait_kwargs)
        if not textbox_ref:
            return False
        try:
            self._browser_fill_large_textbox(session_name, _compact_multiline_browser_text(import_text))
        except RuntimeError:
            return False

        submit_names = ["Add memory", "Import", "Save", "保存", "Done", "完成"]
        if self._browser_click_by_name(session_name, submit_names):
            return True
        return self._browser_click_matching_entry(session_name, role="button", candidates=submit_names)

    def _wait_for_chatgpt_settings_entries(self, session_name: str, timeout_seconds: float = 30.0) -> list[str]:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            html_result = self._run_browser(
                session_name,
                "get",
                "html",
                "--selector",
                "#modal-golden-hour-memories",
                "--as",
                "html",
                "--max",
                "0",
            )
            if html_result.returncode == 0:
                entries = _extract_chatgpt_memory_entries_from_html(html_result.stdout)
                if entries:
                    return entries
            text_result = self._run_browser(session_name, "get", "text", "#modal-golden-hour-memories")
            if text_result.returncode == 0:
                entries = _extract_settings_entries(self._json_value(text_result.stdout))
                if entries and "正在加载…" not in entries and "Loading…" not in entries:
                    return entries
            time.sleep(1.0)
        return []

    def _click_chatgpt_manage_memories(self, session_name: str) -> bool:
        try:
            state_result = self._run_browser(session_name, "state")
        except Exception:
            return False
        if state_result.returncode != 0:
            return False
        match = re.search(r"\[(\d+)\]<button[^\\n]*aria-label=管理记忆", state_result.stdout or "")
        if not match:
            return False
        click_result = self._run_browser(session_name, "click", match.group(1))
        return click_result.returncode == 0

    def _browser_failure_message(
        self,
        provider_id: ProviderId,
        result: subprocess.CompletedProcess | None,
        action: str,
    ) -> str:
        details = ""
        if result:
            details = (result.stderr or result.stdout or "").strip()
        details = details or "OpenCLI browser command did not expose the expected controls."
        return (
            "USER_ACTION_REQUIRED\n"
            f"Provider: {provider_name(provider_id)}\n"
            "Page: provider settings\n"
            f"What the user must do: {action}\n"
            f"Why: {details}\n"
            'How to continue: reply "done" after the relevant settings dialog is visible, then rerun the same MemoryCollection command.'
        )

    @staticmethod
    def _json_value(stdout: str) -> str:
        payload = _parse_json_payload(stdout)
        value = payload.get("value")
        return value if isinstance(value, str) else ""


def _parse_json_payload(stdout: str) -> dict:
    try:
        payload = json.loads(stdout or "{}")
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _extract_settings_entries(text: str) -> list[str]:
    ignored = {
        "",
        "保存的记忆",
        "Saved memories",
        "搜索",
        "Search",
        "排序",
        "Sort",
        "More",
        "更多",
    }
    entries: list[str] = []
    for line in text.splitlines():
        cleaned = " ".join(line.split()).strip()
        if not cleaned or cleaned in ignored:
            continue
        if len(cleaned) < 12:
            continue
        if cleaned not in entries:
            entries.append(cleaned)
    return entries


def _extract_chatgpt_memory_entries_from_html(raw_html: str) -> list[str]:
    entries: list[str] = []
    pattern = re.compile(r'whitespace-pre-wrap">(?P<text>.*?)</div>', re.DOTALL)
    for match in pattern.finditer(raw_html or ""):
        text = html.unescape(re.sub(r"<[^>]+>", "", match.group("text")))
        cleaned = " ".join(text.split()).strip()
        if not cleaned or len(cleaned) < 20:
            continue
        if cleaned not in entries:
            entries.append(cleaned)
    return entries


def _provider_url_for_browser(provider_id: ProviderId) -> str:
    urls = {
        "chatgpt": "https://chatgpt.com/",
        "gemini": "https://gemini.google.com/app",
        "claude": "https://claude.ai/",
        "deepseek": "https://chat.deepseek.com/",
        "other": "https://chatgpt.com/",
    }
    return urls[provider_id]


def _opencli_new_chat_commands(provider_id: ProviderId | None) -> list[list[str]]:
    commands: list[list[str]] = [
        ["click", "--testid", "create-new-chat-button"],
        ["click", "--testid", "new-chat-button"],
    ]
    selectors = get_provider_profile(provider_id).new_chat_selectors if provider_id else ()
    names = _dedupe_preserving_case(
        [
            "New chat",
            "New Chat",
            *[
                name
                for selector in selectors
                for name in _opencli_names_from_selector(selector)
            ],
        ]
    )
    testids = _dedupe_preserving_case(
        [
            testid
            for selector in selectors
            for testid in _opencli_testids_from_selector(selector)
        ]
    )
    commands.extend(["click", "--testid", testid] for testid in testids)
    for name in names:
        commands.extend(
            [
                ["click", "--role", "link", "--name", name],
                ["click", "--role", "button", "--name", name],
                ["click", "--name", name],
            ]
        )
    return commands


def _opencli_names_from_selector(selector: str) -> list[str]:
    names: list[str] = []
    if selector.startswith("text="):
        names.append(selector.split("=", 1)[1])
    for pattern in (
        r"aria-label=['\"]([^'\"]+)['\"]",
        r"has-text\(['\"]([^'\"]+)['\"]\)",
    ):
        names.extend(match.group(1) for match in re.finditer(pattern, selector))
    return names


def _opencli_testids_from_selector(selector: str) -> list[str]:
    testids: list[str] = []
    for pattern in (
        r"data-testid=['\"]([^'\"]+)['\"]",
        r"data-test-id=['\"]([^'\"]+)['\"]",
    ):
        testids.extend(match.group(1) for match in re.finditer(pattern, selector))
    return testids


def _dedupe_preserving_case(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        normalized = " ".join(value.split())
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result


def _text_from_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    cleaned = re.sub(r"<!--.*?-->", " ", raw_html, flags=re.DOTALL)
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\\1>", " ", cleaned, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", "\n", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = cleaned.replace("\r", "\n")
    lines = [" ".join(line.split()).strip() for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _extract_chatgpt_latest_assistant_answer_from_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    section_pattern = re.compile(
        r"<section[^>]*data-testid=(['\"])conversation-turn-\d+\1[^>]*>(?P<section>.*?)</section>",
        re.DOTALL | re.IGNORECASE,
    )
    latest = ""
    for match in section_pattern.finditer(raw_html):
        section_html = match.group("section")
        if "ChatGPT 说：" not in section_html:
            continue
        section_text = _text_from_html(section_html)
        lines = [line.strip() for line in section_text.splitlines() if line.strip()]
        filtered = [
            line
            for line in lines
            if line != "ChatGPT 说：" and not re.fullmatch(r"已思考\s*\d+s", line)
        ]
        candidate = "\n".join(filtered).strip()
        if candidate:
            latest = candidate
    return latest


def _extract_gemini_latest_assistant_answer_from_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    latest = ""
    section_pattern = re.compile(r"<model-response\b.*?</model-response>", re.DOTALL | re.IGNORECASE)
    body_pattern = re.compile(
        r'<div[^>]*id=["\']model-response-message-content[^"\']*["\'][^>]*>(?P<body>.*?)</div>',
        re.DOTALL | re.IGNORECASE,
    )
    for section in section_pattern.finditer(raw_html):
        match = body_pattern.search(section.group(0))
        if not match:
            continue
        candidate = _text_from_html(match.group("body"))
        if candidate:
            latest = candidate
    return latest


def _diff_browser_text(before_text: str, after_text: str) -> str:
    if not before_text:
        return after_text
    if after_text.startswith(before_text):
        return after_text[len(before_text) :].strip()

    before_lines = [line for line in before_text.splitlines() if line.strip()]
    after_lines = [line for line in after_text.splitlines() if line.strip()]
    common = 0
    while common < len(before_lines) and common < len(after_lines) and before_lines[common] == after_lines[common]:
        common += 1
    return "\n".join(after_lines[common:]).strip()


def _remove_prompt_echo(delta_text: str, prompt_text: str) -> str:
    delta = delta_text.strip()
    prompt = " ".join((prompt_text or "").split()).strip()
    if not delta or not prompt:
        return delta
    normalized_delta = " ".join(delta.split())
    if normalized_delta.startswith(prompt):
        normalized_delta = normalized_delta[len(prompt) :].strip()
    return normalized_delta


def _sanitize_browser_answer(answer_text: str, *, prompt_text: str) -> str:
    text = (answer_text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return ""

    marker_match = re.search(r"(ChatGPT 说：|Gemini 说：|Claude 说：|DeepSeek 说：|ChatGPT said|Gemini said|Claude said|DeepSeek said)", text)
    if marker_match:
        text = text[marker_match.end() :].strip()

    text = re.sub(r"window\.__oai_[^\s]+", " ", text)
    text = re.sub(r"requestAnimationFrame\([^)]*\)", " ", text)

    noise_markers = (
        "你说：",
        "You said",
        "展开",
        "收起",
        "正在思考",
        "Thinking",
        "已思考",
        "停止回答",
        "查看你的隐私选择",
        "ChatGPT 也可能会犯错",
        "Gemini can make mistakes",
        "Gemini is AI and can make mistakes",
    )
    lines: list[str] = []
    for raw_line in text.splitlines():
        cleaned = " ".join(raw_line.split()).strip()
        if not cleaned:
            continue
        if any(marker in cleaned for marker in noise_markers):
            continue
        lines.append(cleaned)

    cleaned_text = "\n".join(lines).strip()
    cleaned_text = _remove_prompt_echo(cleaned_text, prompt_text)
    cleaned_text = re.sub(r"\n{3,}", "\n\n", cleaned_text)
    return cleaned_text.strip()


def _looks_like_completed_browser_answer(answer_text: str) -> bool:
    cleaned = (answer_text or "").strip()
    if not cleaned:
        return False

    lowered = cleaned.lower()
    if lowered.startswith(("请", "list ", "show ", "self-check", "check:", "最后自检")):
        return False
    if any(marker in lowered for marker in ("item:", "capability:", "checked_entries:", "limitations:", "empty")):
        return True
    if _looks_like_planning_preamble_only(cleaned):
        return False

    assessment = assess_answer_quality(cleaned, min_substantive_chars=24)
    return assessment.accepted


def _looks_like_planning_preamble_only(answer_text: str) -> bool:
    cleaned = (answer_text or "").strip()
    if not cleaned:
        return False

    lowered = cleaned.lower()
    planning_prefixes = ("i will", "我会按", "我会", "下面我会")
    if not lowered.startswith(planning_prefixes):
        return False

    if any(marker in cleaned for marker in ("\n", "：", ":", "1.", "一、", "二、", "- ")):
        return False

    compact = re.sub(r"\s+", "", cleaned)
    return len(compact) < 120


def _normalize_textbox_value(value: str) -> str:
    return (value or "").replace("\r\n", "\n").replace("\r", "\n")


def _compact_multiline_browser_text(value: str) -> str:
    lines = [" ".join(line.split()).strip() for line in _normalize_textbox_value(value).splitlines()]
    return " | ".join(line for line in lines if line)


def _browser_fill_command_char_limit() -> int:
    return 24000 if platform.system() == "Windows" else 100000


def _browser_fill_result_looks_successful(stdout: str) -> bool:
    payload = _parse_json_payload(stdout)
    return bool(payload.get("filled"))


def _requires_eval_browser_write(text: str) -> bool:
    return any(ord(char) > 127 for char in text) or "\n" in text or "\r" in text


def _print_collection_progress(transport: str, provider_id: ProviderId, event: dict[str, object]) -> None:
    detail = str(event.get("detail") or "").replace("\t", " ").replace("\n", " ")
    print(
        "\t".join(
            [
                "collection_progress",
                f"transport={transport}",
                f"provider={provider_id}",
                f"question={event.get('question_id', '')}",
                f"round={event.get('round', '')}",
                f"status={event.get('status', '')}",
                f"detail={detail}",
            ]
        ),
        flush=True,
    )


def choose_transport(
    *,
    prefer_opencli: bool,
    opencli_probe: Callable[[], TransportAttempt],
    cdp_probe: Callable[[], TransportAttempt],
) -> TransportChoice:
    attempts: list[TransportAttempt] = []
    if prefer_opencli:
        opencli_attempt = opencli_probe()
        attempts.append(opencli_attempt)
        if opencli_attempt.ok:
            return TransportChoice(selected="opencli", attempts=attempts)

    cdp_attempt = cdp_probe()
    attempts.append(cdp_attempt)
    if cdp_attempt.ok:
        return TransportChoice(selected="cdp", attempts=attempts)
    return TransportChoice(selected="manual", attempts=attempts)
