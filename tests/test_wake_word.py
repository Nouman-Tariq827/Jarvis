from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from speech.wake_word import WakeWordDetector, WakeWordError


class WakeWordDetectionTests(unittest.TestCase):
    def test_detection_respects_threshold_and_cooldown(self) -> None:
        detector = WakeWordDetector(wake_word="jarvis", threshold=0.5, cooldown_seconds=10)
        model = MagicMock()
        model.predict.side_effect = [{"jarvis": 0.2}, {"jarvis": 0.8}, {"jarvis": 0.9}]
        detector._model = model
        detector._prepare_audio = lambda chunk: chunk

        self.assertFalse(detector.process_chunk("quiet"))
        self.assertTrue(detector.process_chunk("wake"))
        self.assertFalse(detector.process_chunk("repeat"))
        self.assertEqual(model.predict.call_count, 3)
        self.assertEqual(detector.last_score, 0.9)

    def test_detection_uses_custom_model_key(self) -> None:
        detector = WakeWordDetector(
            wake_word="jarvis",
            model_path=PROJECT_ROOT / "models" / "wake" / "hey_jarvis_v01.tflite",
            threshold=0.5,
        )
        model = MagicMock()
        model.predict.return_value = {"hey_jarvis_v01": 0.75}
        detector._model = model
        detector._prepare_audio = lambda chunk: chunk

        self.assertTrue(detector.process_chunk("wake"))

    def test_missing_local_model_reports_setup_instructions(self) -> None:
        detector = WakeWordDetector(model_path=PROJECT_ROOT / "models" / "wake" / "missing.tflite")
        with self.assertRaises(WakeWordError) as ctx:
            detector.load_model()
        self.assertIn("Local wake-word model not found", str(ctx.exception))

    def test_openwakeword_import_error_is_local_and_clear(self) -> None:
        detector = WakeWordDetector(model_path=PROJECT_ROOT / "README.md")
        real_import = __import__

        def fake_import(name, *args, **kwargs):
            if name == "openwakeword.model":
                raise ImportError("no openwakeword")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=fake_import):
            with self.assertRaises(WakeWordError) as ctx:
                detector.load_model()
        self.assertIn("openWakeWord is not available", str(ctx.exception))

    def test_strip_wake_word_from_recognized_speech(self) -> None:
        detector = WakeWordDetector(wake_word="jarvis")
        self.assertEqual(detector.strip_wake_word("Hey Jarvis, open notepad"), "open notepad")
        self.assertEqual(detector.strip_wake_word("jarvis what time is it"), "what time is it")
        self.assertEqual(detector.strip_wake_word("hello jarvis"), "hello jarvis")


if __name__ == "__main__":
    unittest.main()
