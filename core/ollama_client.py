from __future__ import annotations

import json
from typing import Any
from urllib import error, request

from config.settings import (
    DEFAULT_MODEL,
    OLLAMA_CHAT_ENDPOINT,
    OLLAMA_GENERATE_ENDPOINT,
    OLLAMA_TAGS_ENDPOINT,
    REQUEST_TIMEOUT_SECONDS,
)


class OllamaError(RuntimeError):
    pass


class OllamaConnectionError(OllamaError):
    pass


class OllamaTimeoutError(OllamaConnectionError):
    pass


class OllamaClient:
    def __init__(
        self,
        base_generate_url: str = OLLAMA_GENERATE_ENDPOINT,
        base_chat_url: str = OLLAMA_CHAT_ENDPOINT,
        base_tags_url: str = OLLAMA_TAGS_ENDPOINT,
        model: str = DEFAULT_MODEL,
        timeout: int = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        self.generate_url = base_generate_url
        self.chat_url = base_chat_url
        self.tags_url = base_tags_url
        self.model = model
        self.timeout = timeout

    def is_available(self) -> bool:
        try:
            req = request.Request(self.tags_url, method="GET")
            with request.urlopen(req, timeout=5) as resp:
                return 200 <= resp.status < 300
        except (error.URLError, TimeoutError, OSError):
            return False

    def _post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8")
        except error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            raise OllamaError(f"Ollama HTTP error {e.code}: {detail}") from e
        except TimeoutError as e:
            raise OllamaTimeoutError(
                f"Ollama request timed out after {self.timeout}s at {url}."
            ) from e
        except (error.URLError, OSError) as e:
            raise OllamaConnectionError(
                f"Cannot reach Ollama at {url}. "
                "Ensure Ollama is installed and running (try: ollama serve)."
            ) from e

        try:
            parsed: dict[str, Any] = json.loads(body)
        except json.JSONDecodeError as e:
            raise OllamaError("Invalid JSON response from Ollama.") from e
        if not isinstance(parsed, dict):
            raise OllamaError("Unexpected Ollama response format.")
        return parsed

    def generate(self, prompt: str, model: str | None = None) -> str:
        payload = {
            "model": model or self.model,
            "prompt": prompt,
            "stream": False,
        }
        parsed = self._post_json(self.generate_url, payload)
        response_text = parsed.get("response")
        if not isinstance(response_text, str):
            raise OllamaError("Ollama response missing 'response' text.")
        return response_text.strip()

    def chat(self, messages: list[dict[str, str]], model: str | None = None) -> str:
        payload = {
            "model": model or self.model,
            "messages": messages,
            "stream": False,
        }
        parsed = self._post_json(self.chat_url, payload)
        message = parsed.get("message")
        if not isinstance(message, dict):
            raise OllamaError("Ollama response missing 'message' object.")
        content = message.get("content")
        if not isinstance(content, str):
            raise OllamaError("Ollama response missing message content.")
        return content.strip()


def send_message(prompt: str, model: str | None = None) -> str:
    return OllamaClient().generate(prompt=prompt, model=model)
