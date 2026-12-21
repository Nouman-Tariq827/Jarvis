from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Optional

from config.settings import MAX_HISTORY_MESSAGES, SYSTEM_PROMPT
from core.ollama_client import OllamaClient, OllamaConnectionError, OllamaError, OllamaTimeoutError
from memory.store import MemoryDatabase


@dataclass
class Message:
    role: str
    content: str


@dataclass
class ConversationResult:
    ok: bool
    text: str
    error: str | None = None


class Assistant:
    def __init__(
        self,
        client: Optional[OllamaClient] = None,
        system_prompt: str = SYSTEM_PROMPT,
        max_history_messages: int = MAX_HISTORY_MESSAGES,
        memory: Optional[MemoryDatabase] = None,
        session_id: Optional[str] = None,
        persist_history: bool = True,
        use_relevant_context: bool = True,
    ) -> None:
        self.client = client or OllamaClient()
        self.system_prompt = system_prompt
        self.max_history_messages = max_history_messages
        self.memory = memory or MemoryDatabase()
        self.session_id = session_id or str(uuid.uuid4())
        self.persist_history = persist_history
        self.use_relevant_context = use_relevant_context
        self._history: list[Message] = self._load_persisted_history()

    @property
    def history(self) -> list[dict[str, str]]:
        return [{"role": m.role, "content": m.content} for m in self._history]

    def _load_persisted_history(self) -> list[Message]:
        if not self.persist_history:
            return []
        try:
            records = self.memory.get_recent_messages(limit=self.max_history_messages, session_id=self.session_id)
        except Exception:
            return []
        return [Message(role=r.role, content=r.content) for r in records]

    def reset(self) -> None:
        self._history.clear()
        if self.persist_history:
            try:
                self.memory.delete_conversation(self.session_id)
            except Exception:
                pass

    def clear_history(self) -> None:
        self._history.clear()

    def load_session(self, session_id: str) -> None:
        self.session_id = session_id
        self._history = self._load_persisted_history()

    def _build_messages(self, user_text: str) -> list[dict[str, str]]:
        system = self.system_prompt
        if self.use_relevant_context:
            try:
                context = self.memory.get_relevant_context(query=user_text, limit=5)
            except Exception:
                context = ""
            if context:
                system += (
                    "\n\nRelevant local memory (use only if helpful, do not reveal credentials):\n"
                    + context
                )
        messages: list[dict[str, str]] = [{"role": "system", "content": system}]
        for msg in self._trim_history(self._history):
            messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": user_text})
        return messages

    def _trim_history(self, history: list[Message]) -> list[Message]:
        if self.max_history_messages <= 0:
            return []
        return history[-self.max_history_messages :]

    def reply(self, user_text: str) -> ConversationResult:
        text = (user_text or "").strip()
        if not text:
            return ConversationResult(ok=False, text="", error="Empty message.")

        messages = self._build_messages(text)
        try:
            answer = self.client.chat(messages=messages)
        except OllamaTimeoutError as e:
            return ConversationResult(
                ok=False,
                text="",
                error=f"Model timed out. Try again or use a smaller model. ({e})",
            )
        except OllamaConnectionError as e:
            return ConversationResult(
                ok=False,
                text="",
                error=f"Cannot connect to local Ollama service. ({e})",
            )
        except OllamaError as e:
            return ConversationResult(ok=False, text="", error=f"Model error: {e}")

        self._history.append(Message(role="user", content=text))
        self._history.append(Message(role="assistant", content=answer))
        if self.persist_history:
            try:
                self.memory.add_message("user", text, self.session_id)
                self.memory.add_message("assistant", answer, self.session_id)
            except Exception:
                pass
        return ConversationResult(ok=True, text=answer)

    def remember_preference(self, key: str, value: str, approved_by: str = "ui"):
        return self.memory.set_preference(key, value, approved_by=approved_by)

    def remember_project(self, name: str, details: str = ""):
        return self.memory.add_project(name, details)

    def remember_app_usage(self, app: str):
        return self.memory.record_app_usage(app)
