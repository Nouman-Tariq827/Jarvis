from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from config.settings import (
    WHISPER_COMPUTE_TYPE,
    WHISPER_DEVICE,
    WHISPER_DOWNLOAD_ROOT,
    WHISPER_MODEL_SIZE,
)


class SpeechRecognitionError(RuntimeError):
    pass


@dataclass
class TranscriptionResult:
    text: str
    language: Optional[str] = None
    language_probability: Optional[float] = None
    duration: Optional[float] = None


class SpeechRecognizer:
    def __init__(
        self,
        model_size: str = WHISPER_MODEL_SIZE,
        device: str = WHISPER_DEVICE,
        compute_type: str = WHISPER_COMPUTE_TYPE,
        download_root: Optional[str] = WHISPER_DOWNLOAD_ROOT,
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.download_root = download_root
        self._model = None

    def _import_whisper_model(self):
        try:
            from faster_whisper import WhisperModel
        except Exception as e:
            raise SpeechRecognitionError(
                "faster-whisper is not available. Install dependencies from requirements.txt."
            ) from e
        return WhisperModel

    def load_model(self) -> None:
        if self._model is not None:
            return
        WhisperModel = self._import_whisper_model()
        try:
            kwargs: dict[str, Any] = {
                "device": self.device,
                "compute_type": self.compute_type,
            }
            if self.download_root:
                kwargs["download_root"] = self.download_root
            self._model = WhisperModel(self.model_size, **kwargs)
        except Exception as e:
            raise SpeechRecognitionError(
                f"Failed to load Faster-Whisper model '{self.model_size}': {e}"
            ) from e

    def transcribe(self, audio, language: str = "en") -> TranscriptionResult:
        if audio is None:
            raise SpeechRecognitionError("No audio provided for transcription.")
        try:
            import numpy as np
        except Exception as e:
            raise SpeechRecognitionError("numpy is required for transcription.") from e

        if not isinstance(audio, np.ndarray):
            raise SpeechRecognitionError("Audio must be a numpy array.")
        if audio.size == 0:
            raise SpeechRecognitionError("Audio is empty.")
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1)
        audio = audio.astype(np.float32, copy=False)

        rms = float(np.sqrt(np.mean(audio ** 2)))
        if rms < 0.001:
            return TranscriptionResult(text="", language=language, language_probability=None, duration=None)

        self.load_model()
        assert self._model is not None
        try:
            segments, info = self._model.transcribe(
                audio,
                language=language,
                beam_size=1,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 500},
            )
            text_parts: list[str] = []
            for seg in segments:
                seg_text = getattr(seg, "text", "")
                if seg_text:
                    text_parts.append(seg_text.strip())
            text = " ".join(text_parts).strip()
        except Exception as e:
            raise SpeechRecognitionError(f"Transcription failed: {e}") from e

        return TranscriptionResult(
            text=text,
            language=getattr(info, "language", language),
            language_probability=getattr(info, "language_probability", None),
            duration=getattr(info, "duration", None),
        )
