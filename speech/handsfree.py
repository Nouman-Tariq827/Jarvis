from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from config.settings import (
    AUDIO_CHANNELS,
    AUDIO_SAMPLE_RATE,
    HANDSFREE_MAX_RECORD_SECONDS,
    HANDSFREE_SILENCE_TIMEOUT_SECONDS,
    SILENCE_RMS_THRESHOLD,
    WAKE_WORD_COOLDOWN_SECONDS,
    WAKE_WORD_FRAME_SAMPLES,
)
from speech.microphone import MicrophoneRecorder
from speech.recognition import SpeechRecognizer
from speech.wake_word import WakeWordDetector


class HandsFreeError(RuntimeError):
    pass


class HandsFreeListener:
    def __init__(
        self,
        detector: WakeWordDetector | None = None,
        recorder: MicrophoneRecorder | None = None,
        recognizer: SpeechRecognizer | None = None,
        max_record_seconds: float = HANDSFREE_MAX_RECORD_SECONDS,
        silence_timeout_seconds: float = HANDSFREE_SILENCE_TIMEOUT_SECONDS,
        silence_threshold: float = SILENCE_RMS_THRESHOLD,
        cooldown_seconds: float = WAKE_WORD_COOLDOWN_SECONDS,
    ) -> None:
        self.detector = detector or WakeWordDetector()
        self.recorder = recorder or MicrophoneRecorder()
        self.recognizer = recognizer or SpeechRecognizer()
        self.max_record_seconds = float(max_record_seconds)
        self.silence_timeout_seconds = float(silence_timeout_seconds)
        self.silence_threshold = float(silence_threshold)
        self.cooldown_seconds = float(cooldown_seconds)
        self._running = False
        self._stop_requested = False
        self._stream = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._last_trigger = 0.0
        self._on_speech: Optional[Callable[[str], None]] = None
        self._on_error: Optional[Callable[[str], None]] = None
        self._on_status: Optional[Callable[[str], None]] = None

    @property
    def is_running(self) -> bool:
        return self._running

    def _import_sd(self):
        try:
            import sounddevice as sd
        except Exception as e:
            raise HandsFreeError(
                "sounddevice is not available. Install dependencies from requirements.txt."
            ) from e
        return sd

    def _emit_status(self, status: str) -> None:
        if self._on_status:
            try:
                self._on_status(status)
            except Exception:
                pass

    def _emit_error(self, message: str) -> None:
        if self._on_error:
            try:
                self._on_error(message)
            except Exception:
                pass

    def start(
        self,
        on_speech: Callable[[str], None],
        on_error: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> None:
        if self._running:
            return
        self.detector.load_model()
        sd = self._import_sd()
        self._on_speech = on_speech
        self._on_error = on_error
        self._on_status = on_status
        self._running = True
        self._stop_requested = False
        self._last_trigger = 0.0

        def audio_callback(indata, frames, time_info, status) -> None:
            if not self._running or self._stop_requested:
                return
            try:
                chunk = indata.copy() if hasattr(indata, "copy") else indata
                detected = self.detector.process_chunk(chunk)
            except Exception as e:
                self._emit_error(f"Wake-word listener error: {e}")
                return
            if detected:
                self._trigger()

        try:
            self._stream = sd.InputStream(
                samplerate=self.detector.sample_rate or AUDIO_SAMPLE_RATE,
                channels=AUDIO_CHANNELS,
                dtype="float32",
                blocksize=WAKE_WORD_FRAME_SAMPLES,
                callback=audio_callback,
            )
            self._stream.start()
        except Exception as e:
            self._running = False
            self._stream = None
            raise HandsFreeError(f"Failed to start wake-word listener: {e}") from e
        self._emit_status("wake word armed")

    def _trigger(self) -> None:
        now = time.monotonic()
        with self._lock:
            handling = self._handling_locked()
            if handling or now - self._last_trigger < self.cooldown_seconds:
                return
            self._last_trigger = now
        self._emit_status("wake word detected")
        self._thread = threading.Thread(target=self._handle_wake, name="jarvis-handsfree", daemon=True)
        self._thread.start()

    def _handling_locked(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def _handle_wake(self) -> None:
        try:
            self._emit_status("listening")
            audio = self.recorder.record_until_silence(
                max_seconds=self.max_record_seconds,
                silence_timeout_seconds=self.silence_timeout_seconds,
                silence_threshold=self.silence_threshold,
            )
            self._emit_status("transcribing")
            result = self.recognizer.transcribe(audio)
            text = self.detector.strip_wake_word(getattr(result, "text", "") or "")
            if not text:
                self._emit_error("Hands-free speech was empty. Please try again.")
                return
            self._emit_status("sending")
            if self._on_speech:
                self._on_speech(text)
        except Exception as e:
            self._emit_error(f"Hands-free error: {e}")
        finally:
            self._emit_status("idle")

    def stop(self) -> None:
        if not self._running and not self._stop_requested:
            return
        self._running = False
        self._stop_requested = True
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        self._emit_status("stopped")

    def cancel_current(self) -> None:
        self.stop()
        if self.recorder.is_recording:
            try:
                self.recorder.stop()
            except Exception:
                pass
