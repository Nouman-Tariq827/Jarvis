from __future__ import annotations

import io
import queue
import threading
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from config.settings import (
    TTS_CONFIG_PATH,
    TTS_MODEL_NAME,
    TTS_MODEL_PATH,
    TTS_SPEAKER_ID,
    TTS_SPEED,
    TTS_USE_CUDA,
)


class VoiceError(RuntimeError):
    pass


class VoiceModelMissingError(VoiceError):
    pass


@dataclass
class SpeechRequest:
    text: str
    speed: float


class LocalTTS:
    def __init__(
        self,
        model_path: str | Path = TTS_MODEL_PATH,
        config_path: str | Path | None = TTS_CONFIG_PATH,
        speed: float = TTS_SPEED,
        speaker_id: Optional[int] = TTS_SPEAKER_ID,
        use_cuda: bool = TTS_USE_CUDA,
    ) -> None:
        self.model_path = Path(model_path)
        self.config_path = Path(config_path) if config_path else Path(str(self.model_path) + ".json")
        self.speed = speed
        self.speaker_id = speaker_id
        self.use_cuda = use_cuda
        self._voice = None
        self._voice_lock = threading.Lock()
        self._queue: "queue.Queue[SpeechRequest | None]" = queue.Queue()
        self._worker: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._last_error: Exception | None = None

    @property
    def last_error(self) -> Exception | None:
        return self._last_error

    def _import_piper_voice(self):
        try:
            from piper import PiperVoice
        except Exception:
            try:
                from piper.voice import PiperVoice  # type: ignore
            except Exception as e:
                raise VoiceError(
                    "Piper TTS is not available. Install 'piper-tts' (local) to enable speech output."
                ) from e
        return PiperVoice

    def _import_sounddevice(self):
        try:
            import sounddevice as sd
        except Exception as e:
            raise VoiceError(
                "sounddevice is not available. Install dependencies from requirements.txt."
            ) from e
        return sd

    def _import_numpy(self):
        try:
            import numpy as np
        except Exception as e:
            raise VoiceError(
                "numpy is not available. Install dependencies from requirements.txt."
            ) from e
        return np

    def _ensure_model_files(self) -> None:
        missing = []
        if not self.model_path.exists():
            missing.append(str(self.model_path))
        if not self.config_path.exists():
            missing.append(str(self.config_path))
        if missing:
            raise VoiceModelMissingError(
                "Piper voice model not found. Missing: "
                + ", ".join(missing)
                + ". Download a free English Piper voice (e.g. "
                + TTS_MODEL_NAME
                + ") from the official Piper voices repository (rhasspy/piper-voices on Hugging Face) "
                + "and place files at the configured paths."
            )

    def load_voice(self):
        with self._voice_lock:
            if self._voice is not None:
                return self._voice
            self._ensure_model_files()
            PiperVoice = self._import_piper_voice()
            try:
                # piper-tts API
                try:
                    self._voice = PiperVoice.load(
                        str(self.model_path), config_path=str(self.config_path), use_cuda=self.use_cuda
                    )
                except TypeError:
                    # fallback for alternate API signatures
                    self._voice = PiperVoice.load(str(self.model_path), use_cuda=self.use_cuda)
            except Exception as e:
                raise VoiceError(f"Failed to load Piper voice model: {e}") from e
            return self._voice

    def synthesize_to_wav_bytes(self, text: str, speed: float | None = None) -> bytes:
        text = (text or "").strip()
        if not text:
            raise VoiceError("Cannot synthesize empty text.")
        speed_val = self.speed if speed is None else float(speed)
        if speed_val <= 0:
            raise VoiceError("Speaking speed must be greater than 0.")
        voice = self.load_voice()
        length_scale = 1.0 / speed_val
        buf = io.BytesIO()
        try:
            with wave.open(buf, "wb") as wav_file:
                # Newer piper-tts supports synthesize_wav; fall back to synthesize.
                if hasattr(voice, "synthesize_wav"):
                    syn = voice.synthesize_wav(text, wav_file=wav_file, length_scale=length_scale, speaker_id=self.speaker_id)
                    # Some versions return a generator.
                    if hasattr(syn, "__iter__") and not isinstance(syn, (bytes, bytearray)):
                        for _ in syn:
                            pass
                else:
                    # Older API: synthesize(text, wav_file, ...)
                    try:
                        voice.synthesize(text, wav_file, length_scale=length_scale, speaker_id=self.speaker_id)
                    except TypeError:
                        voice.synthesize(text, wav_file)
        except VoiceError:
            raise
        except Exception as e:
            raise VoiceError(f"Speech synthesis failed: {e}") from e
        return buf.getvalue()

    def _play_wav_bytes(self, wav_bytes: bytes) -> None:
        sd = self._import_sounddevice()
        np = self._import_numpy()
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                n_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                framerate = wf.getframerate()
                n_frames = wf.getnframes()
                audio_data = wf.readframes(n_frames)
        except Exception as e:
            raise VoiceError(f"Failed to read synthesized audio: {e}") from e

        if sampwidth == 2:
            dtype = np.int16
            max_val = 32768.0
        elif sampwidth == 1:
            # 8-bit PCM is unsigned
            audio = np.frombuffer(audio_data, dtype=np.uint8).astype(np.float32)
            audio = (audio - 128.0) / 128.0
            dtype = None
        else:
            raise VoiceError(f"Unsupported audio sample width: {sampwidth}")

        if sampwidth == 2:
            audio = np.frombuffer(audio_data, dtype=dtype).astype(np.float32) / max_val
        if n_channels > 1:
            audio = audio.reshape(-1, n_channels)
        try:
            sd.play(audio, framerate)
            sd.wait()
        except Exception as e:
            raise VoiceError(f"Audio playback failed: {e}") from e

    def speak_blocking(self, text: str, speed: float | None = None) -> None:
        wav_bytes = self.synthesize_to_wav_bytes(text, speed=speed)
        self._play_wav_bytes(wav_bytes)

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if item is None:
                self._queue.task_done()
                break
            try:
                self.speak_blocking(item.text, speed=item.speed)
                self._last_error = None
            except Exception as e:
                self._last_error = e
            finally:
                self._queue.task_done()

    def start_worker(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._stop_event.clear()
        self._worker = threading.Thread(target=self._worker_loop, name="jarvis-tts", daemon=True)
        self._worker.start()

    def speak(self, text: str, speed: float | None = None) -> None:
        """Queue speech and return immediately (non-blocking)."""
        text = (text or "").strip()
        if not text:
            raise VoiceError("Cannot speak empty text.")
        speed_val = self.speed if speed is None else float(speed)
        if speed_val <= 0:
            raise VoiceError("Speaking speed must be greater than 0.")
        self.start_worker()
        self._queue.put(SpeechRequest(text=text, speed=speed_val))

    def wait_until_done(self, timeout: float | None = None) -> bool:
        """Wait for queued speech to finish. Returns True if completed."""
        if timeout is None:
            self._queue.join()
            return True
        done = threading.Event()

        def _waiter() -> None:
            self._queue.join()
            done.set()

        t = threading.Thread(target=_waiter, daemon=True)
        t.start()
        return done.wait(timeout=timeout)

    def stop(self) -> None:
        self._stop_event.set()
        try:
            self._queue.put_nowait(None)
        except Exception:
            pass
        sd = None
        try:
            sd = self._import_sounddevice()
            sd.stop()
        except Exception:
            pass
        if self._worker and self._worker.is_alive():
            self._worker.join(timeout=2)
