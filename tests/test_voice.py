from __future__ import annotations

import io
import sys
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from speech.voice import LocalTTS, VoiceError, VoiceModelMissingError


def make_wav_bytes(rate=22050, channels=1, sampwidth=2, nframes=220):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * nframes * channels)
    return buf.getvalue()


class FakeNumpy(types.SimpleNamespace):
    int16 = "int16"
    uint8 = "uint8"
    float32 = "float32"

    def frombuffer(self, data, dtype=None):
        # return a simple object that supports astype and reshape
        import array
        if dtype == self.int16:
            arr = array.array("h")
            arr.frombytes(data)
            vals = list(arr)
        elif dtype == self.uint8:
            arr = array.array("B")
            arr.frombytes(data)
            vals = list(arr)
        else:
            vals = [0]
        return FakeAudioArray(vals)

class FakeAudioArray:
    def __init__(self, vals):
        self.vals = vals

    def astype(self, dtype):
        return FakeAudioArray([float(v) for v in self.vals])

    def __truediv__(self, other):
        return FakeAudioArray([v / other for v in self.vals])

    def __sub__(self, other):
        return FakeAudioArray([v - other for v in self.vals])

    def reshape(self, *shape):
        return self


class LocalTTSTests(unittest.TestCase):
    def test_missing_model_raises(self):
        tts = LocalTTS(model_path="models/does-not-exist.onnx", config_path="models/does-not-exist.onnx.json")
        with self.assertRaises(VoiceModelMissingError):
            tts.load_voice()

    def test_synthesize_and_play_with_mocked_piper_and_audio(self):
        model = Path("tests/_fake_model.onnx")
        config = Path("tests/_fake_model.onnx.json")
        model.write_bytes(b"fake")
        config.write_text("{}", encoding="utf-8")
        try:
            fake_voice = MagicMock()
            def synth(text, wav_file=None, length_scale=None, speaker_id=None):
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(22050)
                wav_file.writeframes(b"\x00\x00" * 220)
            fake_voice.synthesize_wav = MagicMock(side_effect=synth)

            fake_piper_voice_cls = MagicMock()
            fake_piper_voice_cls.load.return_value = fake_voice
            fake_piper_mod = types.ModuleType("piper")
            fake_piper_mod.PiperVoice = fake_piper_voice_cls

            fake_sd = types.SimpleNamespace()
            fake_sd.play = MagicMock()
            fake_sd.wait = MagicMock()
            fake_sd.stop = MagicMock()

            fake_np = FakeNumpy()
            tts = LocalTTS(model_path=model, config_path=config, speed=1.0)
            with patch.dict(sys.modules, {"piper": fake_piper_mod, "sounddevice": fake_sd, "numpy": fake_np}):
                wav_bytes = tts.synthesize_to_wav_bytes("Hello there", speed=1.2)
                self.assertGreater(len(wav_bytes), 0)
                tts._play_wav_bytes(wav_bytes)
                fake_sd.play.assert_called_once()
                fake_sd.wait.assert_called_once()
        finally:
            model.unlink(missing_ok=True)
            config.unlink(missing_ok=True)

    def test_speed_validation(self):
        tts = LocalTTS(model_path="models/missing.onnx", config_path="models/missing.json")
        with self.assertRaises(VoiceError):
            tts.synthesize_to_wav_bytes("hi", speed=0)

    def test_empty_text_rejected(self):
        tts = LocalTTS(model_path="models/missing.onnx", config_path="models/missing.json")
        with self.assertRaises(VoiceError):
            tts.synthesize_to_wav_bytes("   ")

    def test_speak_non_blocking_queues_work(self):
        tts = LocalTTS(model_path="models/missing.onnx", config_path="models/missing.json")
        calls = []
        def fake_blocking(text, speed=None):
            calls.append((text, speed))
        tts.speak_blocking = fake_blocking  # type: ignore[method-assign]
        tts.speak("Hello", speed=1.1)
        ok = tts.wait_until_done(timeout=2)
        self.assertTrue(ok)
        self.assertEqual(calls, [("Hello", 1.1)])
        tts.stop()

    def test_audio_error_handled(self):
        tts = LocalTTS(model_path="models/missing.onnx", config_path="models/missing.json")
        fake_sd = types.SimpleNamespace()
        fake_sd.play = MagicMock(side_effect=RuntimeError("device error"))
        fake_sd.wait = MagicMock()
        fake_np = FakeNumpy()
        # make a valid wav
        wav = make_wav_bytes()
        with patch.dict(sys.modules, {"sounddevice": fake_sd, "numpy": fake_np}):
            with self.assertRaises(VoiceError) as ctx:
                tts._play_wav_bytes(wav)
        self.assertIn("Audio playback failed", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
