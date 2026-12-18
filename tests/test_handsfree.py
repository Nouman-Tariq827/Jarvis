from __future__ import annotations

import sys
import threading
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from speech.handsfree import HandsFreeListener
from speech.microphone import MicrophoneRecorder


class FakeDetector:
    sample_rate = 16000

    def __init__(self, detections):
        self.detections = list(detections)
        self.chunks = []
        self.loaded = False

    def load_model(self):
        self.loaded = True

    def process_chunk(self, chunk):
        self.chunks.append(chunk)
        return self.detections.pop(0) if self.detections else False

    def strip_wake_word(self, text):
        return text.replace("Jarvis ", "").strip()


class FakeRecorder:
    def __init__(self):
        self.calls = 0
        self.kwargs = None
        self.is_recording = False
        self.stopped = False

    def record_until_silence(self, **kwargs):
        self.calls += 1
        self.kwargs = kwargs
        return "audio"

    def stop(self):
        self.stopped = True
        self.is_recording = False


class FakeRecognizer:
    def transcribe(self, audio):
        return SimpleNamespace(text="Jarvis open notepad")


class FakeInputStream:
    instances = []

    def __init__(self, *args, **kwargs):
        self.callback = kwargs["callback"]
        self.started = False
        self.stopped = False
        self.closed = False
        FakeInputStream.instances.append(self)

    def start(self):
        self.started = True

    def feed(self, chunk):
        self.callback(chunk, 1, None, None)

    def stop(self):
        self.stopped = True

    def close(self):
        self.closed = True


def fake_sounddevice():
    FakeInputStream.instances = []
    module = types.SimpleNamespace()
    module.InputStream = FakeInputStream
    return module


class HandsFreeListenerTests(unittest.TestCase):
    def test_wake_word_triggers_recognition_and_sends_text(self) -> None:
        detector = FakeDetector([False, True])
        recorder = FakeRecorder()
        recognizer = FakeRecognizer()
        listener = HandsFreeListener(
            detector=detector,
            recorder=recorder,
            recognizer=recognizer,
            cooldown_seconds=0,
        )
        texts = []
        statuses = []
        done = threading.Event()

        def on_speech(text):
            texts.append(text)
            done.set()

        with patch.dict(sys.modules, {"sounddevice": fake_sounddevice()}):
            listener.start(on_speech=on_speech, on_status=statuses.append)
            stream = FakeInputStream.instances[-1]
            stream.feed("noise")
            self.assertEqual(recorder.calls, 0)
            stream.feed("wake")
            self.assertTrue(done.wait(2))
            listener.stop()

        self.assertTrue(detector.loaded)
        self.assertEqual(recorder.calls, 1)
        self.assertEqual(texts, ["open notepad"])
        self.assertIn("wake word detected", statuses)
        self.assertIn("listening", statuses)
        self.assertTrue(stream.stopped)

    def test_stop_prevents_further_wake_processing(self) -> None:
        detector = FakeDetector([False, False])
        recorder = FakeRecorder()
        listener = HandsFreeListener(detector=detector, recorder=recorder, recognizer=FakeRecognizer())

        with patch.dict(sys.modules, {"sounddevice": fake_sounddevice()}):
            listener.start(on_speech=lambda _: None)
            stream = FakeInputStream.instances[-1]
            stream.feed("noise")
            count = len(detector.chunks)
            listener.stop()
            stream.feed("after stop")

        self.assertEqual(len(detector.chunks), count)
        self.assertFalse(listener.is_running)
        self.assertTrue(stream.closed)

    def test_cancel_current_stops_active_recording(self) -> None:
        detector = FakeDetector([])
        recorder = FakeRecorder()
        recorder.is_recording = True
        listener = HandsFreeListener(detector=detector, recorder=recorder, recognizer=FakeRecognizer())

        with patch.dict(sys.modules, {"sounddevice": fake_sounddevice()}):
            listener.start(on_speech=lambda _: None)
            listener.cancel_current()

        self.assertTrue(recorder.stopped)
        self.assertFalse(listener.is_running)

    def test_record_until_silence_stops_after_user_finishes_speaking(self) -> None:
        recorder = MicrophoneRecorder()
        recorder._recording = True
        audio = SimpleNamespace(size=100)
        calls = {"count": 0}

        def rms(*_args, **_kwargs):
            calls["count"] += 1
            return 0.2 if calls["count"] <= 2 else 0.0

        with patch.object(recorder, "start"), patch.object(recorder, "stop", return_value=audio) as stop_mock, patch.object(
            recorder, "_recent_rms", side_effect=rms
        ), patch("speech.microphone.time.sleep"):
            result = recorder.record_until_silence(
                max_seconds=1.0,
                silence_timeout_seconds=0.01,
                poll_seconds=0.001,
            )

        self.assertIs(result, audio)
        stop_mock.assert_called_once()


if __name__ == "__main__":
    unittest.main()
