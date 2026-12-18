from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from config.settings import SCREENSHOTS_DIR


class ScreenAutomationError(RuntimeError):
    pass


@dataclass
class ScreenActionResult:
    message: str
    x: Optional[int] = None
    y: Optional[int] = None
    path: Optional[str] = None


class ScreenAutomation:
    def __init__(self, screenshots_dir: str | Path = SCREENSHOTS_DIR):
        self.screenshots_dir = Path(screenshots_dir)

    def _import_pyautogui(self):
        try:
            import pyautogui  # type: ignore
        except Exception as e:
            raise ScreenAutomationError(
                "pyautogui is not available. Install dependencies from requirements.txt."
            ) from e
        return pyautogui

    def type_text(self, text: str, interval: float = 0.0) -> ScreenActionResult:
        if text is None or text == "":
            raise ScreenAutomationError("Text is required.")
        if len(text) > 2000:
            raise ScreenAutomationError("Text is too long.")
        pyautogui = self._import_pyautogui()
        try:
            pyautogui.write(text, interval=float(interval))
        except Exception as e:
            raise ScreenAutomationError(f"Failed to type text: {e}") from e
        return ScreenActionResult(message="Text typed.")

    def press_key(self, key: str) -> ScreenActionResult:
        k = (key or "").strip().lower()
        if not k:
            raise ScreenAutomationError("Key is required.")
        allowed = {
            "enter", "tab", "esc", "escape", "space", "backspace", "delete",
            "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
            "ctrl", "alt", "shift", "win", "windows",
        }
        if k not in allowed and not (len(k) == 1 and k.isalnum()) and not k.startswith("f"):
            raise ScreenAutomationError(f"Key not allowed: {key}")
        pyautogui = self._import_pyautogui()
        try:
            pyautogui.press(k)
        except Exception as e:
            raise ScreenAutomationError(f"Failed to press key: {e}") from e
        return ScreenActionResult(message=f"Key pressed: {k}")

    def hotkey(self, *keys: str) -> ScreenActionResult:
        if not keys:
            raise ScreenAutomationError("At least one key is required.")
        clean = [k.strip().lower() for k in keys if k and k.strip()]
        if not clean or len(clean) > 4:
            raise ScreenAutomationError("Invalid hotkey.")
        pyautogui = self._import_pyautogui()
        try:
            pyautogui.hotkey(*clean)
        except Exception as e:
            raise ScreenAutomationError(f"Failed to send hotkey: {e}") from e
        return ScreenActionResult(message=f"Hotkey sent: {'+'.join(clean)}")

    def move_mouse(self, x: int, y: int, duration: float = 0.0) -> ScreenActionResult:
        pyautogui = self._import_pyautogui()
        try:
            screen_w, screen_h = pyautogui.size()
            xi, yi = int(x), int(y)
            if xi < 0 or yi < 0 or xi > screen_w or yi > screen_h:
                raise ScreenAutomationError("Mouse coordinates out of screen bounds.")
            pyautogui.moveTo(xi, yi, duration=float(duration))
        except ScreenAutomationError:
            raise
        except Exception as e:
            raise ScreenAutomationError(f"Failed to move mouse: {e}") from e
        return ScreenActionResult(message="Mouse moved.", x=xi, y=yi)

    def click(self, x: Optional[int] = None, y: Optional[int] = None, button: str = "left", clicks: int = 1) -> ScreenActionResult:
        btn = (button or "left").lower()
        if btn not in {"left", "right", "middle"}:
            raise ScreenAutomationError("Invalid mouse button.")
        if clicks < 1 or clicks > 3:
            raise ScreenAutomationError("Invalid click count.")
        pyautogui = self._import_pyautogui()
        try:
            if x is not None or y is not None:
                if x is None or y is None:
                    raise ScreenAutomationError("Both x and y are required for positioned click.")
                screen_w, screen_h = pyautogui.size()
                xi, yi = int(x), int(y)
                if xi < 0 or yi < 0 or xi > screen_w or yi > screen_h:
                    raise ScreenAutomationError("Mouse coordinates out of screen bounds.")
                pyautogui.click(x=xi, y=yi, clicks=clicks, button=btn)
            else:
                pyautogui.click(clicks=clicks, button=btn)
                xi = yi = None
        except ScreenAutomationError:
            raise
        except Exception as e:
            raise ScreenAutomationError(f"Failed to click: {e}") from e
        return ScreenActionResult(message="Mouse click sent.", x=xi if x is not None else None, y=yi if y is not None else None)

    def take_screenshot(self, filename: str | None = None) -> ScreenActionResult:
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        name = filename or "screenshot.png"
        safe_name = Path(name).name
        if not safe_name.lower().endswith(".png"):
            safe_name += ".png"
        path = self.screenshots_dir / safe_name
        pyautogui = self._import_pyautogui()
        try:
            image = pyautogui.screenshot()
            image.save(str(path))
        except Exception as e:
            raise ScreenAutomationError(f"Failed to take screenshot: {e}") from e
        return ScreenActionResult(message="Screenshot saved.", path=str(path))
