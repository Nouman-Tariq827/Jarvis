"""Unit tests for the conversation engine (mocked model responses)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.assistant import Assistant
from core.ollama_client import OllamaConnectionError, OllamaError, OllamaTimeoutError

class AssistantConversationTests(unittest.TestCase):
    def test_normal_conversation_returns_response(self) -> None:
        mock_client = MagicMock()
        mock_client.chat.return_value = "Hello! How can I help you today?"
        assistant = Assistant(client=mock_client, persist_history=False, use_relevant_context=False)

        result = assistant.reply("Hi JARVIS")

        self.assertTrue(result.ok)
        self.assertEqual(result.text, "Hello! How can I help you today?")
        mock_client.chat.assert_called_once()

    def test_system_instructions_separate_from_user_messages(self) -> None:
        mock_client = MagicMock()
        mock_client.chat.return_value = "Sure."
        assistant = Assistant(client=mock_client, system_prompt="SYSTEM_RULES", persist_history=False, use_relevant_context=False)

        assistant.reply("What is 2+2?")

        messages = mock_client.chat.call_args.kwargs["messages"]
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[0]["content"], "SYSTEM_RULES")
        self.assertEqual(messages[-1]["role"], "user")
        self.assertEqual(messages[-1]["content"], "What is 2+2?")
        self.assertNotIn("What is 2+2?", messages[0]["content"])

    def test_maintains_context_and_handles_follow_up(self) -> None:
        mock_client = MagicMock()
        mock_client.chat.side_effect = ["Your name is Alex.", "You told me your name is Alex."]
        assistant = Assistant(client=mock_client, persist_history=False, use_relevant_context=False)

        r1 = assistant.reply("My name is Alex.")
        r2 = assistant.reply("What is my name?")

        self.assertTrue(r1.ok)
        self.assertTrue(r2.ok)
        messages = mock_client.chat.call_args.kwargs["messages"]
        roles_contents = [(m["role"], m["content"]) for m in messages]
        self.assertIn(("user", "My name is Alex."), roles_contents)
        self.assertIn(("assistant", "Your name is Alex."), roles_contents)
        self.assertEqual(messages[-1], {"role": "user", "content": "What is my name?"})

    def test_timeout_handled_gracefully(self) -> None:
        mock_client = MagicMock()
        mock_client.chat.side_effect = OllamaTimeoutError("timed out")
        assistant = Assistant(client=mock_client, persist_history=False, use_relevant_context=False)

        result = assistant.reply("Hello")

        self.assertFalse(result.ok)
        self.assertIn("timed out", (result.error or "").lower())
        self.assertEqual(assistant.history, [])

    def test_connection_failure_handled_gracefully(self) -> None:
        mock_client = MagicMock()
        mock_client.chat.side_effect = OllamaConnectionError("connection refused")
        assistant = Assistant(client=mock_client, persist_history=False, use_relevant_context=False)

        result = assistant.reply("Hello")

        self.assertFalse(result.ok)
        self.assertIn("connect", (result.error or "").lower())
        self.assertEqual(assistant.history, [])

    def test_model_error_handled_gracefully(self) -> None:
        mock_client = MagicMock()
        mock_client.chat.side_effect = OllamaError("bad response")
        assistant = Assistant(client=mock_client, persist_history=False, use_relevant_context=False)

        result = assistant.reply("Hello")

        self.assertFalse(result.ok)
        self.assertIn("model error", (result.error or "").lower())

    def test_empty_message_rejected(self) -> None:
        mock_client = MagicMock()
        assistant = Assistant(client=mock_client, persist_history=False, use_relevant_context=False)

        result = assistant.reply("   ")

        self.assertFalse(result.ok)
        mock_client.chat.assert_not_called()

    def test_history_trimming_keeps_recent_messages(self) -> None:
        mock_client = MagicMock()
        mock_client.chat.side_effect = ["a1", "a2", "a3"]
        assistant = Assistant(client=mock_client, max_history_messages=2, persist_history=False, use_relevant_context=False)

        assistant.reply("u1")
        assistant.reply("u2")
        assistant.reply("u3")

        messages = mock_client.chat.call_args.kwargs["messages"]
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(len(messages), 4)
        self.assertEqual(messages[1], {"role": "user", "content": "u2"})
        self.assertEqual(messages[2], {"role": "assistant", "content": "a2"})
        self.assertEqual(messages[3], {"role": "user", "content": "u3"})

    def test_reset_clears_context(self) -> None:
        mock_client = MagicMock()
        mock_client.chat.return_value = "ok"
        assistant = Assistant(client=mock_client, persist_history=False, use_relevant_context=False)
        assistant.reply("hi")
        self.assertTrue(assistant.history)

        assistant.reset()

        self.assertEqual(assistant.history, [])

if __name__ == "__main__":
    unittest.main()
