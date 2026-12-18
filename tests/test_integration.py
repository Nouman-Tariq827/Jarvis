from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.assistant import Assistant


class FakeClient:
    def __init__(self, responses=None, available=True):
        self._responses = list(responses or [])
        self.available = available
        self.calls = []

    def is_available(self):
        return self.available

    def chat(self, messages, model=None):
        self.calls.append(messages)
        if self._responses:
            return self._responses.pop(0)
        return "ok"


class FakeRecorder:
    def __init__(self, text_audio=True):
        self.is_recording = False
        self.text_audio = text_audio

    def record(self, seconds):
        self.is_recording = False
        return [0.1, 0.2] if self.text_audio else []


class FakeRecognizer:
    def __init__(self, text="hello jarvis"):
        self.text = text

    def transcribe(self, audio):
        return type("R", (), {"text": self.text})()


class FakeTTS:
    def __init__(self):
        self.spoken = []

    def speak_blocking(self, text, speed=None):
        self.spoken.append(text)


class IntegrationWorkflowTests(unittest.TestCase):
    def test_text_to_ai_to_voice_workflow(self):
        client = FakeClient(responses=["Hello there!"])
        assistant = Assistant(client=client, persist_history=False, use_relevant_context=False)
        tts = FakeTTS()
        # simulate controller logic without Qt
        result = assistant.reply("Hi")
        self.assertTrue(result.ok)
        self.assertEqual(result.text, "Hello there!")
        tts.speak_blocking(result.text)
        self.assertEqual(tts.spoken, ["Hello there!"])

    def test_voice_to_ai_to_voice_workflow(self):
        client = FakeClient(responses=["I heard you."])
        assistant = Assistant(client=client, persist_history=False, use_relevant_context=False)
        recorder = FakeRecorder()
        recognizer = FakeRecognizer(text="Hello from mic")
        tts = FakeTTS()

        audio = recorder.record(5)
        transcript = recognizer.transcribe(audio).text
        result = assistant.reply(transcript)
        self.assertTrue(result.ok)
        tts.speak_blocking(result.text)

        self.assertEqual(transcript, "Hello from mic")
        self.assertEqual(result.text, "I heard you.")
        self.assertEqual(tts.spoken, ["I heard you."])

    def test_context_maintained_across_turns(self):
        client = FakeClient(responses=["Your name is Alex.", "Your name is Alex."])
        assistant = Assistant(client=client, persist_history=False, use_relevant_context=False)
        r1 = assistant.reply("My name is Alex")
        r2 = assistant.reply("What is my name?")
        self.assertTrue(r1.ok)
        self.assertTrue(r2.ok)
        second_messages = client.calls[1]
        self.assertTrue(any(m["role"] == "user" and m["content"] == "My name is Alex" for m in second_messages))
        self.assertTrue(any(m["role"] == "assistant" and m["content"] == "Your name is Alex." for m in second_messages))

    def test_ollama_connection_error_is_graceful(self):
        client = FakeClient(available=False)
        assistant = Assistant(client=client, persist_history=False, use_relevant_context=False)
        # simulate unavailable by making chat raise connection error through real path
        from core.ollama_client import OllamaConnectionError
        client.chat = MagicMock(side_effect=OllamaConnectionError("down"))
        result = assistant.reply("Hi")
        self.assertFalse(result.ok)
        self.assertIn("connect", (result.error or "").lower())

    def test_main_has_graceful_startup(self):
        src = (PROJECT_ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("try:", src)
        self.assertIn("from interface.app import run_app", src)
        self.assertIn("Install dependencies", src)

    def test_controller_wires_all_modules(self):
        src = (PROJECT_ROOT / "interface" / "workers.py").read_text(encoding="utf-8")
        for token in ["Assistant", "MicrophoneRecorder", "SpeechRecognizer", "LocalTTS", "speak_async", "start_voice_input", "send_text"]:
            self.assertIn(token, src)


if __name__ == "__main__":
    unittest.main()
