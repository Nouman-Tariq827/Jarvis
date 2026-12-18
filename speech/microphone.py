from __future__ import annotations

import threading
import time
from typing import Optional

from config.settings import (
    AUDIO_BLOCKSIZE,
    AUDIO_CHANNELS,
    AUDIO_DTYPE,
    AUDIO_SAMPLE_RATE,
    DEFAULT_RECORD_SECONDS,
    HANDSFREE_MAX_RECORD_SECONDS,
    HANDSFREE_MIN_SPEECH_SECONDS,
    HANDSFREE_POLL_SECONDS,
    HANDSFREE_SILENCE_TIMEOUT_SECONDS,
    MAX_RECORD_SECONDS,
    SILENCE_RMS_THRESHOLD,
)


class MicrophoneError(RuntimeError):
    pass


class MicrophoneRecorder:
    def __init__(
        self,
        sample_rate: int = AUDIO_SAMPLE_RATE,
        channels: int = AUDIO_CHANNELS,
        dtype: str = AUDIO_DTYPE,
        blocksize: int = AUDIO_BLOCKSIZE,
        max_seconds: int = MAX_RECORD_SECONDS,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.dtype = dtype
        self.blocksize = blocksize
        self.max_seconds = max_seconds
        self._frames: list = []
        self._stream = None
        self._lock = threading.Lock()
        self._recording = False

    @property
    def is_recording(self) -> bool:
        return self._recording

    def _import_sd(self):
        try:
            import sounddevice as sd
        except Exception as e:
            raise MicrophoneError(
                "sounddevice is not available. Install dependencies from requirements.txt."
            ) from e
        return sd

    def _import_np(self):
        try:
            import numpy as np
        except Exception as e:
            raise MicrophoneError(
                "numpy is not available. Install dependencies from requirements.txt."
            ) from e
        return np

    def start(self) -> None:
        if self._recording:
            raise MicrophoneError("Recording is already in progress.")
        sd = self._import_sd()
        self._frames = []
        self._recording = True

        def callback(indata, frames, time_info, status) -> None:
            with self._lock:
                if self._recording:
                    self._frames.append(indata.copy())

        try:
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=self.dtype,
                blocksize=self.blocksize,
                callback=callback,
            )
            self._stream.start()
        except Exception as e:
            self._recording = False
            self._stream = None
            self._frames = []
            raise MicrophoneError(f"Failed to start microphone recording: {e}") from e

    def stop(self):
        np = self._import_np()
        if not self._recording:
            raise MicrophoneError("Recording is not active.")
        self._recording = False
        try:
            if self._stream is not None:
                self._stream.stop()
                self._stream.close()
        except Exception as e:
            raise MicrophoneError(f"Failed to stop microphone recording: {e}") from e
        finally:
            self._stream = None

        with self._lock:
            frames = list(self._frames)
            self._frames = []

        if not frames:
            return np.array([], dtype=np.float32)

        audio = np.concatenate(frames, axis=0)
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1)
        audio = audio.astype(np.float32, copy=False)
        return self._trim_silence(audio)

    def record(self, duration_seconds: Optional[float] = None):
        duration = DEFAULT_RECORD_SECONDS if duration_seconds is None else float(duration_seconds)
        if duration <= 0:
            raise MicrophoneError("Recording duration must be greater than 0.")
        if duration > self.max_seconds:
            raise MicrophoneError(
                f"Recording duration {duration}s exceeds max allowed {self.max_seconds}s."
            )
        self.start()
        try:
            time.sleep(duration)
        finally:
            if self._recording:
                audio = self.stop()
            else:
                audio = self._import_np().array([], dtype=self._import_np().float32)
        if audio.size == 0:
            raise MicrophoneError("No audio captured from microphone.")
        return audio

    def _recent_rms(self, max_chunks: int = 10) -> float:
        np = self._import_np()
        with self._lock:
            frames = list(self._frames[-max_chunks:])
        if not frames:
            return 0.0
        audio = np.concatenate(frames, axis=0)
        if getattr(audio, "ndim", 1) > 1:
            audio = np.mean(audio, axis=1)
        if audio.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(audio ** 2)))

    def record_until_silence(
        self,
        max_seconds: float | None = None,
        silence_timeout_seconds: float = HANDSFREE_SILENCE_TIMEOUT_SECONDS,
        silence_threshold: float = SILENCE_RMS_THRESHOLD,
        min_speech_seconds: float = HANDSFREE_MIN_SPEECH_SECONDS,
        poll_seconds: float = HANDSFREE_POLL_SECONDS,
    ):
        duration = HANDSFREE_MAX_RECORD_SECONDS if max_seconds is None else float(max_seconds)
        if duration <= 0:
            raise MicrophoneError("Recording duration must be greater than 0.")
        if duration > self.max_seconds:
            raise MicrophoneError(
                f"Recording duration {duration}s exceeds max allowed {self.max_seconds}s."
            )
        if silence_timeout_seconds <= 0:
            raise MicrophoneError("Silence timeout must be greater than 0.")
        if silence_threshold <= 0:
            raise MicrophoneError("Silence threshold must be greater than 0.")
        if poll_seconds <= 0:
            raise MicrophoneError("Poll interval must be greater than 0.")

        self.start()
        voice_started = False
        speech_started_at = 0.0
        silence_started_at: float | None = None
        started_at = time.monotonic()
        try:
            while time.monotonic() - started_at < duration:
                now = time.monotonic()
                rms = self._recent_rms()
                if rms >= silence_threshold:
                    if not voice_started:
                        voice_started = True
                        speech_started_at = now
                    silence_started_at = None
                elif voice_started and now - speech_started_at >= min_speech_seconds:
                    if silence_started_at is None:
                        silence_started_at = now
                    elif now - silence_started_at >= silence_timeout_seconds:
                        break
                time.sleep(poll_seconds)
            if not voice_started:
                raise MicrophoneError("No speech detected before recording stopped.")
        finally:
            if self._recording:
                audio = self.stop()
            else:
                np = self._import_np()
                audio = np.array([], dtype=np.float32)
        if audio.size == 0:
            raise MicrophoneError("No audio captured from microphone.")
        return audio

    def _trim_silence(self, audio):
        np = self._import_np()
        if audio.size == 0:
            return audio
        amplitude = np.abs(audio)
        threshold = max(SILENCE_RMS_THRESHOLD, float(np.sqrt(np.mean(amplitude ** 2)) * 0.1))
        mask = amplitude > threshold
        if not np.any(mask):
            return audio
        idx = np.where(mask)[0]
        start = max(0, int(idx[0]) - int(0.1 * self.sample_rate))
        end = min(audio.size, int(idx[-1]) + int(0.1 * self.sample_rate))
        trimmed = audio[start:end]
        peak = float(np.max(np.abs(trimmed))) if trimmed.size else 0.0
        if peak > 0:
            trimmed = (trimmed / peak * 0.95).astype(np.float32)
        return trimmed
