from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Optional

from config.settings import (
    AUDIO_SAMPLE_RATE,
    WAKE_WORD,
    WAKE_WORD_COOLDOWN_SECONDS,
    WAKE_WORD_MODEL_PATH,
    WAKE_WORD_THRESHOLD,
)


class WakeWordError(RuntimeError):
    pass


class WakeWordDetector:
    def __init__(
        self,
        wake_word: str = WAKE_WORD,
        model_path: str | Path | None = WAKE_WORD_MODEL_PATH,
        threshold: float = WAKE_WORD_THRESHOLD,
        sample_rate: int = AUDIO_SAMPLE_RATE,
        cooldown_seconds: float = WAKE_WORD_COOLDOWN_SECONDS,
    ) -> None:
        if not (0.0 < float(threshold) <= 1.0):
            raise WakeWordError("Wake-word threshold must be greater than 0 and at most 1.")
        if sample_rate <= 0:
            raise WakeWordError("Wake-word sample rate must be greater than 0.")
        if cooldown_seconds < 0:
            raise WakeWordError("Wake-word cooldown cannot be negative.")
        self.wake_word = (wake_word or "").strip().lower() or WAKE_WORD
        self.model_path = Path(model_path) if model_path else None
        self.threshold = float(threshold)
        self.sample_rate = int(sample_rate)
        self.cooldown_seconds = float(cooldown_seconds)
        self.last_score = 0.0
        self._model: Any | None = None
        self._last_detection = 0.0

    def _import_model_class(self):
        try:
            from openwakeword.model import Model
        except Exception as e:
            raise WakeWordError(
                "openWakeWord is not available. Install 'openwakeword' from requirements.txt "
                "and provide a local wake-word model path."
            ) from e
        return Model

    def _import_numpy(self):
        try:
            import numpy as np
        except Exception as e:
            raise WakeWordError("numpy is required for wake-word detection.") from e
        return np

    def load_model(self) -> None:
        if self._model is not None:
            return
        if self.model_path is None or not self.model_path.exists():
            shown = str(self.model_path) if self.model_path else "(none)"
            raise WakeWordError(
                f"Local wake-word model not found: {shown}. "
                "Place a free openWakeWord model file at the configured path or set "
                "WAKE_WORD_MODEL_PATH to an existing local model."
            )
        model_class = self._import_model_class()
        framework = "onnx" if self.model_path.suffix.lower() == ".onnx" else "tflite"
        attempts = [
            {"wakeword_model_paths": [str(self.model_path)], "inference_framework": framework},
            {"wakeword_model_paths": [str(self.model_path)]},
            {"wakeword_models": [str(self.model_path)], "inference_framework": framework},
            {"wakeword_models": [str(self.model_path)]},
        ]
        last_error: Exception | None = None
        for kwargs in attempts:
            try:
                self._model = model_class(**kwargs)
                return
            except TypeError as e:
                last_error = e
                continue
            except Exception as e:
                raise WakeWordError(f"Failed to load local wake-word model: {e}") from e
        raise WakeWordError(f"Failed to load local wake-word model: {last_error or 'unsupported engine API'}")

    def _prepare_audio(self, chunk):
        np = self._import_numpy()
        audio = np.asarray(chunk, dtype=np.float32)
        if getattr(audio, "ndim", 1) > 1:
            audio = np.mean(audio, axis=1)
        audio = np.clip(audio, -1.0, 1.0)
        return (audio * 32767.0).astype(np.int16)

    @staticmethod
    def _to_float(value) -> float:
        if hasattr(value, "item"):
            try:
                return float(value.item())
            except Exception:
                pass
        try:
            return float(value)
        except Exception:
            return 0.0

    def _score_keys(self) -> set[str]:
        key = re.sub(r"[^a-z0-9]+", "_", self.wake_word).strip("_")
        keys = {key, "wake_word"}
        if key.startswith("hey_"):
            keys.add(key[4:])
        if self.model_path:
            model_key = re.sub(r"[^a-z0-9]+", "_", self.model_path.stem.lower()).strip("_")
            if model_key:
                keys.add(model_key)
        return keys

    def _extract_score(self, scores) -> float:
        if isinstance(scores, dict):
            keys = self._score_keys()
            for key in keys:
                if key in scores:
                    return self._to_float(scores[key])
            values = [self._to_float(value) for value in scores.values()]
            return max(values) if values else 0.0
        if hasattr(scores, "item") and getattr(scores, "size", 1) == 1:
            return self._to_float(scores)
        if isinstance(scores, (list, tuple)):
            return max((self._to_float(value) for value in scores), default=0.0)
        return self._to_float(scores)

    def predict_score(self, chunk) -> float:
        if self._model is None:
            self.load_model()
        audio = self._prepare_audio(chunk)
        try:
            scores = self._model.predict(audio)
        except Exception as e:
            raise WakeWordError(f"Wake-word inference failed: {e}") from e
        self.last_score = max(0.0, min(1.0, self._extract_score(scores)))
        return self.last_score

    def process_chunk(self, chunk) -> bool:
        score = self.predict_score(chunk)
        if score < self.threshold:
            return False
        now = time.monotonic()
        if now - self._last_detection < self.cooldown_seconds:
            return False
        self._last_detection = now
        return True

    def strip_wake_word(self, text: str) -> str:
        clean = (text or "").strip()
        if not clean:
            return ""
        phrase = (self.wake_word or "").strip()
        if not phrase:
            return clean
        parts = [re.escape(part) for part in phrase.split()]
        if not parts:
            return clean
        pattern = r"^\s*(?:hey[\s,]+)?" + r"\s*".join(parts) + r"\b[\s,:.!-]*"
        return re.sub(pattern, "", clean, flags=re.IGNORECASE).strip()
