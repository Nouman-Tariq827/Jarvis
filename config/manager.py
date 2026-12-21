from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config.settings import (
    CONFIG_PATH,
    DEFAULT_MODEL,
    LOG_LEVEL,
    MICROPHONE_MUTED,
    OLLAMA_BASE_URL,
    STARTUP_SHORTCUT_ENABLED,
    WAKE_WORD,
    WAKE_WORD_ENABLED,
    WAKE_WORD_THRESHOLD,
)

DEFAULTS: dict[str, Any] = {
    "default_model": DEFAULT_MODEL,
    "log_level": LOG_LEVEL,
    "microphone_muted": MICROPHONE_MUTED,
    "ollama_base_url": OLLAMA_BASE_URL,
    "startup_shortcut_enabled": STARTUP_SHORTCUT_ENABLED,
    "wake_word": WAKE_WORD,
    "wake_word_enabled": WAKE_WORD_ENABLED,
    "wake_word_threshold": WAKE_WORD_THRESHOLD,
}


class ConfigError(RuntimeError):
    pass


class ConfigManager:
    def __init__(self, path: str | Path = CONFIG_PATH) -> None:
        self.path = Path(path)
        self._data: dict[str, Any] = {}
        self.load()

    def load(self) -> dict[str, Any]:
        self._data = dict(DEFAULTS)
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception as e:
                raise ConfigError(f"Could not read configuration at {self.path}: {e}") from e
            if not isinstance(loaded, dict):
                raise ConfigError(f"Configuration at {self.path} must be a JSON object.")
            self._data.update(loaded)
        return self.as_dict()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def get_bool(self, key: str, default: bool = False) -> bool:
        value = self._data.get(key, default)
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "yes", "on"}
        return bool(value)

    def set(self, key: str, value: Any, persist: bool = False) -> None:
        self._data[key] = value
        if persist:
            self.save()

    def update(self, values: dict[str, Any], persist: bool = False) -> None:
        self._data.update(values)
        if persist:
            self.save()

    def as_dict(self) -> dict[str, Any]:
        return dict(self._data)


_manager: ConfigManager | None = None


def get_config_manager() -> ConfigManager:
    global _manager
    if _manager is None:
        _manager = ConfigManager()
    return _manager


def reset_config_manager() -> None:
    global _manager
    _manager = None


def reset_config_to_defaults() -> dict[str, Any]:
    """Return a new dict with all configuration values reset to their defaults."""
    defaults: dict[str, Any] = {
        "default_model": DEFAULT_MODEL,
        "log_level": LOG_LEVEL,
        "microphone_muted": MICROPHONE_MUTED,
        "ollama_base_url": OLLAMA_BASE_URL,
        "startup_shortcut_enabled": STARTUP_SHORTCUT_ENABLED,
        "wake_word": WAKE_WORD,
        "wake_word_enabled": WAKE_WORD_ENABLED,
        "wake_word_threshold": WAKE_WORD_THRESHOLD,
    }
    return dict(defaults)
