from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from speech.microphone import MicrophoneError, MicrophoneRecorder
from speech.recognition import SpeechRecognitionError, SpeechRecognizer, TranscriptionResult


class FakeNP:
    float32 = "float32"

    def array(self, data, dtype=None):
        # minimal 1-D array wrapper
        if isinstance(data, list):
            # flatten nested
            flat = []
            for x in data:
                if hasattr(x, "__iter__") and not isinstance(x, (float, int)):
                    flat.extend(list(x))
                else:
                    flat.append(x)
            return FakeArray(flat, dtype=dtype)
        return FakeArray(list(data) if hasattr(data, "__iter__") else [data], dtype=dtype)

    def concatenate(self, frames, axis=0):
        out = []
        for f in frames:
            if isinstance(f, FakeArray):
                out.extend(f.data)
            else:
                out.extend(list(f))
        return FakeArray(out, dtype="float32")

    def mean(self, arr, axis=None):
        data = arr.data if isinstance(arr, FakeArray) else list(arr)
        if axis == 1:
            # treat as (n,1)
            return FakeArray([float(x) for x in data], dtype="float32")
        if not data:
            return 0.0
        return sum(float(x) for x in data) / len(data)

    def sqrt(self, x):
        return x ** 0.5

    def abs(self, arr):
        data = arr.data if isinstance(arr, FakeArray) else arr
        if isinstance(data, list):
            return FakeArray([abs(float(x)) for x in data], dtype="float32")
        return abs(data)

    def max(self, arr):
        data = arr.data if isinstance(arr, FakeArray) else list(arr)
        return max(float(x) for x in data)

    def any(self, arr):
        data = arr.data if isinstance(arr, FakeArray) else list(arr)
        return any(bool(x) for x in data)

    def where(self, arr):
        data = arr.data if isinstance(arr, FakeArray) else list(arr)
        idx = [i for i, v in enumerate(data) if v]
        return (FakeArray(idx),)


class FakeArray:
    def __init__(self, data, dtype=None):
        self.data = [float(x) for x in data]
        self.dtype = dtype
        self.ndim = 1

    @property
    def size(self):
        return len(self.data)

    def copy(self):
        return FakeArray(list(self.data), dtype=self.dtype)

    def astype(self, dtype, copy=True):
        return FakeArray(list(self.data), dtype=dtype)

    def __iter__(self):
        return iter(self.data)

    def __getitem__(self, idx):
        if isinstance(idx, slice):
            return FakeArray(self.data[idx], dtype=self.dtype)
        return self.data[idx]

    def __gt__(self, other):
        return FakeArray([1.0 if x > other else 0.0 for x in self.data])

    def __truediv__(self, other):
        return FakeArray([x / other for x in self.data])

    def __mul__(self, other):
        if isinstance(other, FakeArray):
            return FakeArray([a * b for a, b in zip(self.data, other.data)])
        return FakeArray([x * other for x in self.data])

    def __pow__(self, other):
        return FakeArray([x ** other for x in self.data])


def make_np():
    return FakeNP()


class MicrophoneRecorderTests(unittest.TestCase):
    def test_start_and_stop_returns_audio(self) -> None:
        fake_sd = types.SimpleNamespace()
        np = make_np()

        class FakeStream:
            def __init__(self, *args, **kwargs):
                self.callback = kwargs["callback"]
                self.started = False

            def start(self):
                self.started = True
                chunk = types.SimpleNamespace()
                # make chunk.copy() return array-like with ndim/astype/mean behavior
                arr = FakeArray([0.2] * 160, dtype="float32")
                arr.ndim = 2
                chunk.copy = lambda: arr
                self.callback(chunk, 160, None, None)
                self.callback(chunk, 160, None, None)

            def stop(self):
                self.started = False

            def close(self):
                pass

        fake_sd.InputStream = FakeStream
        rec = MicrophoneRecorder(sample_rate=16000)
        # make _import_np return our fake np
        with patch.dict(sys.modules, {"sounddevice": fake_sd}):
            with patch.object(rec, "_import_np", return_value=np):
                rec.start()
                self.assertTrue(rec.is_recording)
                # need stop to use same np
                audio = rec.stop()

        self.assertFalse(rec.is_recording)
        self.assertGreater(audio.size, 0)

    def test_stop_without_start_raises(self) -> None:
        rec = MicrophoneRecorder()
        with self.assertRaises(MicrophoneError):
            rec.stop()

    def test_record_validates_duration(self) -> None:
        rec = MicrophoneRecorder()
        with self.assertRaises(MicrophoneError):
            rec.record(0)
        with self.assertRaises(MicrophoneError):
            rec.record(999)

    def test_record_uses_configurable_duration(self) -> None:
        rec = MicrophoneRecorder()
        np = make_np()
        fake_audio = FakeArray([0.2] * 1600, dtype="float32")
        with patch.object(rec, "start") as m_start, patch.object(rec, "stop", return_value=fake_audio) as m_stop, patch(
            "speech.microphone.time.sleep"
        ) as m_sleep, patch.object(rec, "_import_np", return_value=np):
            rec._recording = True
            audio = rec.record(2.5)
        m_start.assert_called_once()
        m_sleep.assert_called_once_with(2.5)
        m_stop.assert_called_once()
        self.assertEqual(audio.size, fake_audio.size)

    def test_start_failure_is_handled(self) -> None:
        fake_sd = types.SimpleNamespace()

        class BadStream:
            def __init__(self, *args, **kwargs):
                raise RuntimeError("no device")

        fake_sd.InputStream = BadStream
        rec = MicrophoneRecorder()
        with patch.dict(sys.modules, {"sounddevice": fake_sd}):
            with self.assertRaises(MicrophoneError) as ctx:
                rec.start()
        self.assertIn("Failed to start microphone recording", str(ctx.exception))
        self.assertFalse(rec.is_recording)


class SpeechRecognizerTests(unittest.TestCase):
    def test_transcribe_returns_text(self) -> None:
        fake_fw = types.ModuleType("faster_whisper")

        class FakeSegment:
            def __init__(self, text):
                self.text = text

        class FakeInfo:
            language = "en"
            language_probability = 0.99
            duration = 1.0

        class FakeModel:
            def __init__(self, model_size, **kwargs):
                self.model_size = model_size
                self.kwargs = kwargs

            def transcribe(self, audio, **kwargs):
                return [FakeSegment(" Hello "), FakeSegment("world ")], FakeInfo()

        fake_fw.WhisperModel = FakeModel
        recognizer = SpeechRecognizer(model_size="base.en")
        np = make_np()
        audio = FakeArray([0.1] * 16000, dtype="float32")
        # Make isinstance(audio, np.ndarray) work by faking numpy module
        fake_numpy = types.ModuleType("numpy")
        fake_numpy.ndarray = FakeArray
        fake_numpy.float32 = "float32"
        fake_numpy.sqrt = np.sqrt
        fake_numpy.mean = np.mean

        with patch.dict(sys.modules, {"faster_whisper": fake_fw, "numpy": fake_numpy}):
            result = recognizer.transcribe(audio)

        self.assertIsInstance(result, TranscriptionResult)
        self.assertEqual(result.text, "Hello world")
        self.assertEqual(result.language, "en")

    def test_empty_audio_raises(self) -> None:
        recognizer = SpeechRecognizer()
        fake_numpy = types.ModuleType("numpy")
        fake_numpy.ndarray = FakeArray
        fake_numpy.float32 = "float32"
        audio = FakeArray([], dtype="float32")
        with patch.dict(sys.modules, {"numpy": fake_numpy}):
            with self.assertRaises(SpeechRecognitionError):
                recognizer.transcribe(audio)

    def test_silent_audio_returns_empty_text(self) -> None:
        recognizer = SpeechRecognizer()
        recognizer.load_model = MagicMock()  # type: ignore[method-assign]
        fake_numpy = types.ModuleType("numpy")
        fake_numpy.ndarray = FakeArray
        fake_numpy.float32 = "float32"
        fake_numpy.sqrt = lambda x: x ** 0.5
        fake_numpy.mean = lambda arr, axis=None: (sum(arr.data) / len(arr.data)) if arr.data else 0.0
        audio = FakeArray([0.0] * 16000, dtype="float32")
        with patch.dict(sys.modules, {"numpy": fake_numpy}):
            result = recognizer.transcribe(audio)
        self.assertEqual(result.text, "")
        recognizer.load_model.assert_not_called()

    def test_missing_model_package_handled(self) -> None:
        recognizer = SpeechRecognizer()
        real_import = __builtins__.__import__ if hasattr(__builtins__, "__import__") else __import__

        def fake_import(name, *args, **kwargs):
            if name == "faster_whisper":
                raise ImportError("no module")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=fake_import):
            with self.assertRaises(SpeechRecognitionError) as ctx:
                recognizer.load_model()
        self.assertIn("faster-whisper is not available", str(ctx.exception))

    def test_transcription_failure_handled(self) -> None:
        fake_fw = types.ModuleType("faster_whisper")

        class FakeModel:
            def __init__(self, model_size, **kwargs):
                pass

            def transcribe(self, audio, **kwargs):
                raise RuntimeError("decode failed")

        fake_fw.WhisperModel = FakeModel
        recognizer = SpeechRecognizer()
        audio = FakeArray([0.2] * 1600, dtype="float32")
        fake_numpy = types.ModuleType("numpy")
        fake_numpy.ndarray = FakeArray
        fake_numpy.float32 = "float32"
        fake_numpy.sqrt = lambda x: x ** 0.5
        fake_numpy.mean = lambda arr, axis=None: (sum(arr.data) / len(arr.data)) if arr.data else 0.0
        with patch.dict(sys.modules, {"faster_whisper": fake_fw, "numpy": fake_numpy}):
            with self.assertRaises(SpeechRecognitionError) as ctx:
                recognizer.transcribe(audio)
        self.assertIn("Transcription failed", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
