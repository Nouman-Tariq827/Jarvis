from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class ParsedCommand:
    action: str
    params: dict[str, Any] = field(default_factory=dict)
    original_text: str = ""


class CommandParser:
    def __init__(self, known_apps: Optional[set[str]] = None):
        self.known_apps = {a.lower() for a in (known_apps or set())}

    def parse(self, text: str) -> Optional[ParsedCommand]:
        raw = (text or "").strip()
        if not raw:
            return None
        low = raw.lower().strip()

        m = re.match(r"^(?:jarvis\s+)?(open\s+app|open\s+application|launch\s+app|launch)\s+(.+)$", raw, re.IGNORECASE)
        if m:
            return ParsedCommand("open_application", {"name_or_path": m.group(2).strip().strip('"').strip("'")}, raw)

        m = re.match(r"^(?:jarvis\s+)?(open\s+folder|open\s+directory|show\s+folder)\s+(.+)$", raw, re.IGNORECASE)
        if m:
            return ParsedCommand("open_folder", {"folder_path": m.group(2).strip().strip('"').strip("'")}, raw)

        m = re.match(r"^(?:jarvis\s+)?(open\s+website|open\s+url|open\s+site)\s+(.+)$", raw, re.IGNORECASE)
        if m:
            return ParsedCommand("open_website", {"url": m.group(2).strip()}, raw)

        m = re.match(r"^(?:jarvis\s+)?open\s+(https?://\S+)$", raw, re.IGNORECASE)
        if m:
            return ParsedCommand("open_website", {"url": m.group(1).strip()}, raw)

        # "open notepad" style only when it's a known app name
        m = re.match(r"^(?:jarvis\s+)?open\s+([A-Za-z0-9_\-\. ]+)$", raw, re.IGNORECASE)
        if m:
            candidate = m.group(1).strip().lower()
            if candidate in self.known_apps:
                return ParsedCommand("open_application", {"name_or_path": candidate}, raw)

        m = re.match(r"^(?:jarvis\s+)?(type\s+text|type)\s+(.+)$", raw, re.IGNORECASE)
        if m:
            val = m.group(2).strip()
            if (len(val) >= 2) and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
                val = val[1:-1]
            return ParsedCommand("type_text", {"text": val}, raw)

        m = re.match(r"^(?:jarvis\s+)?press\s+key\s+([A-Za-z0-9_]+)$", raw, re.IGNORECASE)
        if m:
            return ParsedCommand("press_key", {"key": m.group(1).strip().lower()}, raw)

        m = re.match(r"^(?:jarvis\s+)?hotkey\s+(.+)$", raw, re.IGNORECASE)
        if m:
            keys = [k.strip().lower() for k in re.split(r"[+\s]+", m.group(1).strip()) if k.strip()]
            if keys:
                return ParsedCommand("hotkey", {"keys": keys}, raw)

        m = re.match(r"^(?:jarvis\s+)?move\s+mouse\s+(?:to\s+)?(-?\d+)\s*[, ]\s*(-?\d+)$", raw, re.IGNORECASE)
        if m:
            return ParsedCommand("move_mouse", {"x": int(m.group(1)), "y": int(m.group(2))}, raw)

        m = re.match(r"^(?:jarvis\s+)?(click|left click|right click|double click)(?:\s+(?:at\s+)?(-?\d+)\s*[, ]\s*(-?\d+))?$", raw, re.IGNORECASE)
        if m:
            kind = m.group(1).lower()
            button = "right" if "right" in kind else "left"
            clicks = 2 if "double" in kind else 1
            params: dict[str, Any] = {"button": button, "clicks": clicks}
            if m.group(2) and m.group(3):
                params["x"] = int(m.group(2))
                params["y"] = int(m.group(3))
            return ParsedCommand("click_mouse", params, raw)

        m = re.match(r"^(?:jarvis\s+)?(take\s+screenshot|screenshot)(?:\s+([A-Za-z0-9._\-]+))?$", raw, re.IGNORECASE)
        if m:
            name = (m.group(2) or "").strip() or None
            return ParsedCommand("take_screenshot", {"filename": name}, raw)

        if low in {"system info", "system information", "show system info", "get system info", "report system info"}:
            return ParsedCommand("get_system_info", {}, raw)

        return None
