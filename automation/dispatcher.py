from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from automation.apps import AppAutomation
from automation.folders import FolderAutomation
from automation.screen import ScreenAutomation
from automation.system_info import SystemInfoAutomation
from automation.web import WebAutomation
from config.settings import AUTOMATION_CONFIRM_BEFORE_TYPING, PROJECT_ROOT
from security.permission_manager import PermissionManager, RiskLevel


class AutomationError(RuntimeError):
    pass


@dataclass
class ActionResult:
    ok: bool
    message: str
    data: dict[str, Any] | None = None


class AutomationDispatcher:
    def __init__(
        self,
        permission_manager: Optional[PermissionManager] = None,
        app_automation: Optional[AppAutomation] = None,
        folder_automation: Optional[FolderAutomation] = None,
        web_automation: Optional[WebAutomation] = None,
        screen_automation: Optional[ScreenAutomation] = None,
        system_info: Optional[SystemInfoAutomation] = None,
        log_path: str | Path = PROJECT_ROOT / "logs" / "automation.log",
    ) -> None:
        self.permission_manager = permission_manager or PermissionManager()
        self.apps = app_automation or AppAutomation()
        self.folders = folder_automation or FolderAutomation()
        self.web = web_automation or WebAutomation()
        self.screen = screen_automation or ScreenAutomation()
        self.system = system_info or SystemInfoAutomation()
        self.log_path = Path(log_path)

    def _log(self, action: str, ok: bool, details: dict[str, Any]) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"action": action, "ok": ok, "details": details}
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _run_with_permission(
        self,
        action: str,
        params: dict[str, Any],
        source: str,
        description: str,
        risk: RiskLevel,
        executor: Callable[[], Any],
        approver=None,
    ) -> ActionResult:
        req = self.permission_manager.build_request(
            action=action,
            params=params,
            source=source,
            description=description,
            risk=risk,
        )
        result = self.permission_manager.execute_if_approved(req, executor=lambda _r: executor(), approver=approver)
        if not result.get("ok"):
            reason = result.get("reason") or result.get("error") or result.get("decision", "denied")
            msg = f"Action '{action}' not executed: {reason}"
            self._log(action, False, {"params": params, "reason": reason})
            return ActionResult(ok=False, message=msg, data={"decision": result.get("decision")})
        value = result.get("result")
        payload = value if isinstance(value, dict) else {"result": str(value)}
        self._log(action, True, {"params": params, "result": payload})
        return ActionResult(ok=True, message=f"Action '{action}' completed.", data=payload)

    def open_application(self, name_or_path: str, approver=None, source: str = "user") -> ActionResult:
        name_or_path = (name_or_path or "").strip()
        return self._run_with_permission(
            action="open_application",
            params={"name_or_path": name_or_path},
            source=source,
            description=f"Open application '{name_or_path}'.",
            risk=RiskLevel.SENSITIVE,
            executor=lambda: self.apps.open_app(name_or_path).__dict__,
            approver=approver,
        )

    def open_folder(self, folder_path: str, approver=None, source: str = "user") -> ActionResult:
        folder_path = (folder_path or "").strip()
        return self._run_with_permission(
            action="open_folder",
            params={"path": folder_path},
            source=source,
            description=f"Open folder '{folder_path}'.",
            risk=RiskLevel.SENSITIVE,
            executor=lambda: self.folders.open_folder(folder_path).__dict__,
            approver=approver,
        )

    def open_website(self, url: str, approver=None, source: str = "user") -> ActionResult:
        url = (url or "").strip()
        return self._run_with_permission(
            action="open_website",
            params={"url": url},
            source=source,
            description=f"Open website '{url}' in the default browser.",
            risk=RiskLevel.SENSITIVE,
            executor=lambda: self.web.open_website(url).__dict__,
            approver=approver,
        )

    def type_text(self, text: str, approver=None, source: str = "user") -> ActionResult:
        return self._run_with_permission(
            action="type_text",
            params={"text": text, "length": len(text or "")},
            source=source,
            description="Type text into the currently focused window.",
            risk=RiskLevel.SENSITIVE if AUTOMATION_CONFIRM_BEFORE_TYPING else RiskLevel.SAFE,
            executor=lambda: self.screen.type_text(text).__dict__,
            approver=approver,
        )

    def press_key(self, key: str, approver=None, source: str = "user") -> ActionResult:
        return self._run_with_permission(
            action="press_key",
            params={"key": key},
            source=source,
            description=f"Press keyboard key '{key}'.",
            risk=RiskLevel.SENSITIVE,
            executor=lambda: self.screen.press_key(key).__dict__,
            approver=approver,
        )

    def hotkey(self, keys: list[str], approver=None, source: str = "user") -> ActionResult:
        return self._run_with_permission(
            action="hotkey",
            params={"keys": keys},
            source=source,
            description=f"Send keyboard shortcut '{'+'.join(keys)}'.",
            risk=RiskLevel.SENSITIVE,
            executor=lambda: self.screen.hotkey(*keys).__dict__,
            approver=approver,
        )

    def move_mouse(self, x: int, y: int, duration: float = 0.0, approver=None, source: str = "user") -> ActionResult:
        return self._run_with_permission(
            action="move_mouse",
            params={"x": int(x), "y": int(y), "duration": float(duration)},
            source=source,
            description=f"Move mouse to ({x}, {y}).",
            risk=RiskLevel.SENSITIVE,
            executor=lambda: self.screen.move_mouse(int(x), int(y), duration=float(duration)).__dict__,
            approver=approver,
        )

    def click_mouse(self, x: int | None = None, y: int | None = None, button: str = "left", clicks: int = 1, approver=None, source: str = "user") -> ActionResult:
        params = {"x": x, "y": y, "button": button, "clicks": clicks}
        return self._run_with_permission(
            action="click_mouse",
            params=params,
            source=source,
            description="Send mouse click.",
            risk=RiskLevel.SENSITIVE,
            executor=lambda: self.screen.click(x=x, y=y, button=button, clicks=clicks).__dict__,
            approver=approver,
        )

    def take_screenshot(self, filename: str | None = None, approver=None, source: str = "user") -> ActionResult:
        params = {"filename": filename or "screenshot.png"}
        return self._run_with_permission(
            action="take_screenshot",
            params=params,
            source=source,
            description="Take a screenshot and save it locally.",
            risk=RiskLevel.SENSITIVE,
            executor=lambda: self.screen.take_screenshot(filename).__dict__,
            approver=approver,
        )

    def get_system_info(self, approver=None, source: str = "user") -> ActionResult:
        return self._run_with_permission(
            action="get_system_info",
            params={},
            source=source,
            description="Read basic local system information.",
            risk=RiskLevel.SAFE,
            executor=lambda: {"info": self.system.get_basic_info().to_text()},
            approver=approver,
        )
