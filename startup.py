from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from config.settings import IS_FROZEN, PROJECT_ROOT, STARTUP_SHORTCUT_NAME


class StartupShortcutError(RuntimeError):
    pass


class StartupShortcutManager:
    def __init__(
        self,
        shortcut_name: str = STARTUP_SHORTCUT_NAME,
        startup_dir: str | Path | None = None,
        executable_path: str | Path | None = None,
        arguments: str | None = None,
        working_dir: str | Path | None = None,
    ) -> None:
        self.shortcut_name = shortcut_name.strip() or STARTUP_SHORTCUT_NAME
        self.startup_dir = Path(startup_dir) if startup_dir else self.default_startup_dir()
        self.executable_path = Path(executable_path) if executable_path else Path(sys.executable)
        self.arguments = arguments if arguments is not None else self.default_arguments()
        self.working_dir = Path(working_dir) if working_dir else self.default_working_dir()

    def default_startup_dir(self) -> Path:
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        return Path.home() / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"

    def default_working_dir(self) -> Path:
        return Path(sys.executable).resolve().parent if IS_FROZEN else PROJECT_ROOT

    def default_arguments(self) -> str:
        if IS_FROZEN:
            return ""
        script = PROJECT_ROOT / "main.py"
        return f'"{script}"'

    @property
    def shortcut_path(self) -> Path:
        return self.startup_dir / f"{self.shortcut_name}.lnk"

    def is_supported(self) -> bool:
        return os.name == "nt"

    def is_enabled(self) -> bool:
        return self.is_supported() and self.shortcut_path.exists()

    def set_enabled(self, enabled: bool) -> bool:
        if not self.is_supported():
            raise StartupShortcutError("Start-with-Windows is available only on Windows.")
        if enabled:
            self._create_shortcut()
        else:
            self._remove_shortcut()
        return self.is_enabled()

    def _remove_shortcut(self) -> None:
        try:
            if self.shortcut_path.exists():
                self.shortcut_path.unlink()
        except Exception as e:
            raise StartupShortcutError(f"Could not remove startup shortcut: {e}") from e

    @staticmethod
    def _ps_quote(value: object) -> str:
        return "'" + str(value).replace("'", "''") + "'"

    def _create_shortcut(self) -> None:
        self.startup_dir.mkdir(parents=True, exist_ok=True)
        script = (
            "$ws = New-Object -ComObject WScript.Shell; "
            f"$sc = $ws.CreateShortcut({self._ps_quote(self.shortcut_path)}); "
            f"$sc.TargetPath = {self._ps_quote(self.executable_path)}; "
            f"$sc.Arguments = {self._ps_quote(self.arguments)}; "
            f"$sc.WorkingDirectory = {self._ps_quote(self.working_dir)}; "
            f"$sc.Description = {self._ps_quote('JARVIS Local Desktop Assistant')}; "
            "$sc.Save()"
        )
        try:
            completed = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except Exception as e:
            raise StartupShortcutError(f"Could not create startup shortcut: {e}") from e
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise StartupShortcutError(f"Could not create startup shortcut: {detail or completed.returncode}")
