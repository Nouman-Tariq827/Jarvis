from __future__ import annotations

import re
import webbrowser
from dataclasses import dataclass
from urllib.parse import urlparse


class WebAutomationError(RuntimeError):
    pass


@dataclass
class WebOpenResult:
    url: str


class WebAutomation:
    _allowed_schemes = {"http", "https"}

    def validate_url(self, url: str) -> str:
        raw = (url or "").strip()
        if not raw:
            raise WebAutomationError("URL is required.")
        if any(ch in raw for ch in ["\n", "\r", "\x00", " "]):
            raise WebAutomationError("Invalid URL.")
        parsed = urlparse(raw)
        if parsed.scheme.lower() not in self._allowed_schemes:
            raise WebAutomationError("Only http/https URLs are allowed.")
        if not parsed.netloc:
            raise WebAutomationError("URL must include a valid host.")
        if not re.fullmatch(r"[A-Za-z0-9.\-:]+", parsed.netloc):
            raise WebAutomationError("URL host contains invalid characters.")
        return raw

    def open_website(self, url: str) -> WebOpenResult:
        safe_url = self.validate_url(url)
        try:
            ok = webbrowser.open(safe_url, new=2)
        except Exception as e:
            raise WebAutomationError(f"Failed to open website: {e}") from e
        if not ok:
            # Some environments return False even when dispatching; still treat as attempted but report.
            pass
        return WebOpenResult(url=safe_url)
