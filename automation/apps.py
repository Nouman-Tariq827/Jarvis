from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from shutil import which
from typing import Optional

from config.settings import AUTOMATION_ALLOW_ANY_LOCAL_APP_PATH, AUTOMATION_ALLOWED_APPS


class AppAutomationError(RuntimeError):
    pass


@dataclass
class AppOpenResult:
    name: str
    path: str
    pid: Optional[int]


class AppAutomation:
    def __init__(
        self,
        allowed_apps: Optional[dict[str, str]] = None,
        allow_any_local_path: bool = AUTOMATION_ALLOW_ANY_LOCAL_APP_PATH,
    ) -> None:
        self.allowed_apps = {k.lower(): v for k, v in (allowed_apps or AUTOMATION_ALLOWED_APPS).items()}
        self.allow_any_local_path = allow_any_local_path

    def resolve_app(self, name_or_path: str) -> tuple[str, str]:
        raw = (name_or_path or "").strip()
        if not raw:
            raise AppAutomationError("Application name/path is required.")
        if any(ch in raw for ch in ["\n", "\r", "\x00"]):
            raise AppAutomationError("Invalid application value.")

        key = raw.lower()
        if key in self.allowed_apps:
            target = self.allowed_apps[key]
            resolved = self._resolve_target(target)
            return key, resolved

        if self.allow_any_local_path:
            resolved = self._resolve_target(raw)
            if not resolved.lower().endswith(".exe"):
                raise AppAutomationError("Only .exe application paths are allowed.")
            return Path(resolved).stem.lower(), resolved

        allowed = ", ".join(sorted(self.allowed_apps.keys()))
        raise AppAutomationError(f"App not allowed: '{raw}'. Allowed apps: {allowed}")

    def _resolve_target(self, target: str) -> str:
        p = Path(target)
        if p.is_absolute() or p.parent != Path("."):
            if not p.exists():
                raise AppAutomationError(f"Application path not found: {p}")
            return str(p)
        found = which(target)
        if found:
            return found
        if re.fullmatch(r"[A-Za-z0-9_\-\.]+\.exe", target):
            return target
        raise AppAutomationError(f"Application not found: {target}")

    def open_app(self, name_or_path: str) -> AppOpenResult:
        name, resolved = self.resolve_app(name_or_path)
        try:
            proc = subprocess.Popen([resolved], close_fds=False)
        except Exception as e:
            raise AppAutomationError(f"Failed to open application '{name}': {e}") from e
        return AppOpenResult(name=name, path=resolved, pid=proc.pid)
