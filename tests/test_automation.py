from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from automation.apps import AppAutomation, AppAutomationError
from automation.command_parser import CommandParser
from automation.dispatcher import AutomationDispatcher
from automation.folders import FolderAutomation, FolderAutomationError
from automation.screen import ScreenAutomation, ScreenAutomationError
from automation.system_info import SystemInfoAutomation
from automation.web import WebAutomation, WebAutomationError
from security.permission_manager import ApprovalDecision, Decision, PermissionManager


def approve_ui(req, timeout):
    return ApprovalDecision(Decision.APPROVED, "ui", "ok", "")


def deny_ui(req, timeout):
    return ApprovalDecision(Decision.DENIED, "ui", "no", "")


class AppAutomationTests(unittest.TestCase):
    def test_resolve_allowed_app(self):
        apps = AppAutomation(allowed_apps={"notepad": "notepad.exe"})
        with patch("automation.apps.which", return_value=r"C:\Windows\System32\notepad.exe"):
            name, path = apps.resolve_app("notepad")
        self.assertEqual(name, "notepad")
        self.assertIn("notepad.exe", path.lower())

    def test_reject_unknown_app(self):
        apps = AppAutomation(allowed_apps={"notepad": "notepad.exe"})
        with self.assertRaises(AppAutomationError):
            apps.resolve_app("evil.exe")

    def test_open_app_uses_subprocess_no_shell(self):
        apps = AppAutomation(allowed_apps={"notepad": "notepad.exe"})
        with patch("automation.apps.which", return_value=r"C:\Windows\System32\notepad.exe"):
            with patch("automation.apps.subprocess.Popen") as popen:
                popen.return_value.pid = 123
                res = apps.open_app("notepad")
        self.assertEqual(res.pid, 123)
        popen.assert_called_once()
        args, kwargs = popen.call_args
        self.assertIsInstance(args[0], list)
        self.assertNotIn("shell", kwargs)  # default False; not passed as True


class FolderAutomationTests(unittest.TestCase):
    def test_open_allowed_folder(self):
        with tempfile.TemporaryDirectory() as td:
            fa = FolderAutomation(allowed_roots=[td])
            with patch("automation.folders.subprocess.Popen") as popen:
                res = fa.open_folder(td)
            self.assertEqual(res.path, str(Path(td).resolve()))
            popen.assert_called_once()

    def test_reject_folder_outside_allowed_roots(self):
        with tempfile.TemporaryDirectory() as allowed:
            with tempfile.TemporaryDirectory() as other:
                fa = FolderAutomation(allowed_roots=[allowed])
                with self.assertRaises(FolderAutomationError):
                    fa.open_folder(other)

    def test_reject_missing_folder(self):
        fa = FolderAutomation(allowed_roots=[str(PROJECT_ROOT)])
        with self.assertRaises(FolderAutomationError):
            fa.resolve_folder("C:/definitely-not-a-real-folder-12345")


class WebAutomationTests(unittest.TestCase):
    def test_open_valid_website(self):
        wa = WebAutomation()
        with patch("automation.web.webbrowser.open", return_value=True) as op:
            res = wa.open_website("https://example.com")
        self.assertEqual(res.url, "https://example.com")
        op.assert_called_once_with("https://example.com", new=2)

    def test_reject_invalid_url_scheme(self):
        wa = WebAutomation()
        with self.assertRaises(WebAutomationError):
            wa.validate_url("file:///C:/Windows/system.ini")

    def test_reject_bad_url(self):
        wa = WebAutomation()
        with self.assertRaises(WebAutomationError):
            wa.validate_url("not a url")


class ScreenAutomationTests(unittest.TestCase):
    def test_type_text(self):
        sa = ScreenAutomation()
        fake_pg = MagicMock()
        with patch.object(sa, "_import_pyautogui", return_value=fake_pg):
            res = sa.type_text("hello")
        self.assertIn("typed", res.message.lower())
        fake_pg.write.assert_called_once_with("hello", interval=0.0)

    def test_press_key(self):
        sa = ScreenAutomation()
        fake_pg = MagicMock()
        with patch.object(sa, "_import_pyautogui", return_value=fake_pg):
            res = sa.press_key("enter")
        self.assertIn("enter", res.message.lower())
        fake_pg.press.assert_called_once_with("enter")

    def test_hotkey(self):
        sa = ScreenAutomation()
        fake_pg = MagicMock()
        with patch.object(sa, "_import_pyautogui", return_value=fake_pg):
            res = sa.hotkey("ctrl", "c")
        fake_pg.hotkey.assert_called_once_with("ctrl", "c")
        self.assertIn("ctrl+c", res.message)

    def test_move_mouse(self):
        sa = ScreenAutomation()
        fake_pg = MagicMock()
        fake_pg.size.return_value = (1920, 1080)
        with patch.object(sa, "_import_pyautogui", return_value=fake_pg):
            res = sa.move_mouse(100, 200)
        fake_pg.moveTo.assert_called_once_with(100, 200, duration=0.0)
        self.assertEqual(res.x, 100)

    def test_click_mouse(self):
        sa = ScreenAutomation()
        fake_pg = MagicMock()
        fake_pg.size.return_value = (1920, 1080)
        with patch.object(sa, "_import_pyautogui", return_value=fake_pg):
            res = sa.click(10, 20, button="left", clicks=1)
        fake_pg.click.assert_called_once_with(x=10, y=20, clicks=1, button="left")
        self.assertIn("click", res.message.lower())

    def test_take_screenshot(self):
        with tempfile.TemporaryDirectory() as td:
            sa = ScreenAutomation(screenshots_dir=td)
            fake_pg = MagicMock()
            fake_img = MagicMock()
            fake_pg.screenshot.return_value = fake_img
            with patch.object(sa, "_import_pyautogui", return_value=fake_pg):
                res = sa.take_screenshot("test.png")
            self.assertTrue(res.path.endswith("test.png"))
            fake_img.save.assert_called_once()

    def test_reject_empty_text(self):
        sa = ScreenAutomation()
        with self.assertRaises(ScreenAutomationError):
            sa.type_text("")

    def test_reject_out_of_bounds_mouse(self):
        sa = ScreenAutomation()
        fake_pg = MagicMock()
        fake_pg.size.return_value = (100, 100)
        with patch.object(sa, "_import_pyautogui", return_value=fake_pg):
            with self.assertRaises(ScreenAutomationError):
                sa.move_mouse(999, 999)


class SystemInfoTests(unittest.TestCase):
    def test_get_basic_info(self):
        si = SystemInfoAutomation()
        fake_psutil = MagicMock()
        fake_vm = MagicMock(total=16 * (1024**3), available=8 * (1024**3))
        fake_psutil.virtual_memory.return_value = fake_vm
        fake_psutil.cpu_percent.return_value = 12.5
        with patch.dict(sys.modules, {"psutil": fake_psutil}):
            info = si.get_basic_info()
        self.assertEqual(info.os, platform_name())
        self.assertEqual(info.ram_total_gb, 16.0)
        self.assertIn("OS:", info.to_text())


def platform_name():
    import platform
    return platform.system()


class DispatcherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pm = PermissionManager(audit_log_path=Path(self.tmp.name) / "audit.log")
        self.dispatcher = AutomationDispatcher(
            permission_manager=self.pm,
            log_path=Path(self.tmp.name) / "automation.log",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_open_application_routes_through_permission_and_executes(self):
        self.dispatcher.apps = MagicMock()
        self.dispatcher.apps.open_app.return_value = type("R", (), {"__dict__": {"name": "notepad", "path": "notepad.exe", "pid": 1}})()
        res = self.dispatcher.open_application("notepad", approver=approve_ui, source="user")
        self.assertTrue(res.ok)
        self.dispatcher.apps.open_app.assert_called_once_with("notepad")

    def test_open_application_denied_does_not_execute(self):
        self.dispatcher.apps = MagicMock()
        res = self.dispatcher.open_application("notepad", approver=deny_ui, source="user")
        self.assertFalse(res.ok)
        self.dispatcher.apps.open_app.assert_not_called()

    def test_open_folder_individual(self):
        self.dispatcher.folders = MagicMock()
        self.dispatcher.folders.open_folder.return_value = type("R", (), {"__dict__": {"path": "C:/Users"}})()
        res = self.dispatcher.open_folder("C:/Users", approver=approve_ui)
        self.assertTrue(res.ok)

    def test_open_website_individual(self):
        self.dispatcher.web = MagicMock()
        self.dispatcher.web.open_website.return_value = type("R", (), {"__dict__": {"url": "https://example.com"}})()
        res = self.dispatcher.open_website("https://example.com", approver=approve_ui)
        self.assertTrue(res.ok)

    def test_type_text_individual(self):
        self.dispatcher.screen = MagicMock()
        self.dispatcher.screen.type_text.return_value = type("R", (), {"__dict__": {"message": "Text typed."}})()
        res = self.dispatcher.type_text("hello", approver=approve_ui)
        self.assertTrue(res.ok)

    def test_mouse_click_individual(self):
        self.dispatcher.screen = MagicMock()
        self.dispatcher.screen.click.return_value = type("R", (), {"__dict__": {"message": "Mouse click sent."}})()
        res = self.dispatcher.click_mouse(10, 20, approver=approve_ui)
        self.assertTrue(res.ok)

    def test_screenshot_individual(self):
        self.dispatcher.screen = MagicMock()
        self.dispatcher.screen.take_screenshot.return_value = type("R", (), {"__dict__": {"path": "x.png", "message": "Screenshot saved."}})()
        res = self.dispatcher.take_screenshot("x.png", approver=approve_ui)
        self.assertTrue(res.ok)

    def test_system_info_individual_safe_action(self):
        self.dispatcher.system = MagicMock()
        info = MagicMock()
        info.to_text.return_value = "OS: Windows"
        self.dispatcher.system.get_basic_info.return_value = info
        res = self.dispatcher.get_system_info(approver=None)
        self.assertTrue(res.ok)
        self.assertIn("OS: Windows", res.data["info"])

    def test_no_approval_callback_denies_sensitive_action(self):
        self.dispatcher.apps = MagicMock()
        res = self.dispatcher.open_application("notepad", approver=None, source="ai")
        self.assertFalse(res.ok)
        self.dispatcher.apps.open_app.assert_not_called()


class CommandParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = CommandParser(known_apps={"notepad", "calc", "calculator"})

    def test_parse_open_app(self):
        cmd = self.parser.parse("open app notepad")
        self.assertEqual(cmd.action, "open_application")
        self.assertEqual(cmd.params["name_or_path"], "notepad")

    def test_parse_open_folder(self):
        cmd = self.parser.parse("open folder C:/Users/Dell/Desktop")
        self.assertEqual(cmd.action, "open_folder")

    def test_parse_open_website(self):
        cmd = self.parser.parse("open https://example.com")
        self.assertEqual(cmd.action, "open_website")
        self.assertEqual(cmd.params["url"], "https://example.com")

    def test_parse_type_text(self):
        cmd = self.parser.parse('type "hello world"')
        self.assertEqual(cmd.action, "type_text")
        self.assertEqual(cmd.params["text"], "hello world")

    def test_parse_mouse_move(self):
        cmd = self.parser.parse("move mouse 100, 200")
        self.assertEqual(cmd.action, "move_mouse")
        self.assertEqual(cmd.params["x"], 100)

    def test_parse_screenshot(self):
        cmd = self.parser.parse("take screenshot shot.png")
        self.assertEqual(cmd.action, "take_screenshot")

    def test_parse_system_info(self):
        cmd = self.parser.parse("system info")
        self.assertEqual(cmd.action, "get_system_info")

    def test_non_command_returns_none(self):
        self.assertIsNone(self.parser.parse("how are you today?"))


if __name__ == "__main__":
    unittest.main()
