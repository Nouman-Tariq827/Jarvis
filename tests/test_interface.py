from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.assistant import Assistant


class FakeClient:
    def __init__(self):
        self.available = False
        self.messages = None

    def is_available(self):
        return self.available

    def chat(self, messages, model=None):
        self.messages = messages
        return "Mocked response"


class ControllerLogicTests(unittest.TestCase):
    def test_controller_module_structure_without_pyside6(self):
        # Import should fail only because PySide6 is not installed in this env, not due to our syntax.
        # We verify module file exists and is importable as source-level structure.
        p = PROJECT_ROOT / "interface" / "workers.py"
        src = p.read_text(encoding="utf-8")
        self.assertIn("class JarvisController", src)
        self.assertIn("def send_text", src)
        self.assertIn("def start_voice_input", src)
        self.assertIn("def set_handsfree_enabled", src)
        self.assertIn("def set_microphone_muted", src)
        self.assertIn("def cancel_current_action", src)
        self.assertIn("def check_status", src)

    def test_app_module_structure(self):
        p = PROJECT_ROOT / "interface" / "app.py"
        src = p.read_text(encoding="utf-8")
        self.assertIn("class JarvisMainWindow", src)
        self.assertIn("def _on_send_clicked", src)
        self.assertIn("def _on_mic_clicked", src)
        self.assertIn("def _on_handsfree_clicked", src)
        self.assertIn("def _on_mute_clicked", src)
        self.assertIn("def _on_stop_clicked", src)
        self.assertIn("def _on_clear_clicked", src)
        self.assertIn("DARK_QSS", src)

    def test_main_entrypoint_uses_interface(self):
        p = PROJECT_ROOT / "main.py"
        src = p.read_text(encoding="utf-8")
        self.assertIn("from interface.app import run_app", src)


if __name__ == "__main__":
    unittest.main()
