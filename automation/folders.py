from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from config.settings import AUTOMATION_ALLOWED_FOLDERS


class FolderAutomationError(RuntimeError):
    pass


@dataclass
class FolderOpenResult:
    path: str


class FolderAutomation:
    def __init__(self, allowed_roots: Optional[list[str]] = None) -> None:
        roots = allowed_roots or AUTOMATION_ALLOWED_FOLDERS
        self.allowed_roots = [Path(r).resolve() for r in roots]

    def resolve_folder(self, folder_path: str) -> Path:
        raw = (folder_path or "").strip()
        if not raw:
            raise FolderAutomationError("Folder path is required.")
        if any(ch in raw for ch in ["\n", "\r", "\x00"]):
            raise FolderAutomationError("Invalid folder path.")

        p = Path(os.path.expandvars(os.path.expanduser(raw))).resolve()
        if not p.exists():
            raise FolderAutomationError(f"Folder not found: {p}")
        if not p.is_dir():
            raise FolderAutomationError(f"Not a folder: {p}")
        if not self._is_allowed(p):
            allowed = "; ".join(str(r) for r in self.allowed_roots)
            raise FolderAutomationError(f"Folder not allowed: {p}. Allowed roots: {allowed}")
        return p

    def _is_allowed(self, path: Path) -> bool:
        for root in self.allowed_roots:
            try:
                path.relative_to(root)
                return True
            except ValueError:
                continue
        return False

    def open_folder(self, folder_path: str) -> FolderOpenResult:
        resolved = self.resolve_folder(folder_path)
        try:
            # Use explorer.exe directly with validated absolute path.
            subprocess.Popen(["explorer.exe", str(resolved)], close_fds=False)
        except Exception as e:
            raise FolderAutomationError(f"Failed to open folder '{resolved}': {e}") from e
        return FolderOpenResult(path=str(resolved))
