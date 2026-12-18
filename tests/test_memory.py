from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.assistant import Assistant
from memory.store import MemoryDatabase, MemoryError


class MockClient:
    def __init__(self, responses=None):
        self.responses = list(responses or ["ok"])
        self.calls = []

    def chat(self, messages, model=None):
        self.calls.append(messages)
        return self.responses.pop(0) if self.responses else "ok"


class MemoryDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "memory.sqlite3"
        self.backup_dir = Path(self.tmp.name) / "backups"
        self.db = MemoryDatabase(db_path=self.db_path, backup_dir=self.backup_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_conversation_persistence_after_restart(self):
        client1 = MockClient(["Hello Alex"])
        a1 = Assistant(client=client1, memory=self.db, session_id="test-session")
        r1 = a1.reply("My name is Alex")
        self.assertTrue(r1.ok)

        db2 = MemoryDatabase(db_path=self.db_path, backup_dir=self.backup_dir)
        a2 = Assistant(client=MockClient(["Alex"]), memory=db2, session_id="test-session", use_relevant_context=False)
        self.assertEqual(len(a2.history), 2)
        self.assertEqual(a2.history[0], {"role": "user", "content": "My name is Alex"})
        r2 = a2.reply("What is my name?")
        self.assertTrue(r2.ok)
        self.assertEqual(len(db2.get_recent_messages(session_id="test-session")), 4)

    def test_relevant_context_retrieval(self):
        self.db.add_message("user", "My project is called Phoenix", "s1")
        context = self.db.get_relevant_context("Tell me about Phoenix project", limit=5)
        self.assertIn("Phoenix", context)

    def test_preferences_require_ui_approval(self):
        with self.assertRaises(MemoryError):
            self.db.set_preference("language", "English", approved_by="ai")
        pref = self.db.set_preference("language", "English", approved_by="ui")
        self.assertEqual(pref.value, "English")
        self.assertEqual(self.db.get_preference("language").approved_by, "ui")

    def test_projects_and_app_usage(self):
        self.db.add_project("Phoenix", "Local assistant framework")
        self.db.record_app_usage("notepad")
        self.db.record_app_usage("notepad")
        self.assertEqual(self.db.list_projects()[0].name, "Phoenix")
        self.assertEqual(self.db.list_frequent_apps()[0].count, 2)

    def test_inspect_and_delete_memories(self):
        self.db.set_preference("theme", "dark", approved_by="ui")
        self.db.add_project("Alpha")
        self.db.record_app_usage("calc")
        memories = self.db.list_memories()
        self.assertEqual(len(memories["preferences"]), 1)
        self.assertEqual(len(memories["projects"]), 1)
        self.assertEqual(len(memories["apps"]), 1)
        self.assertTrue(self.db.delete_memory("preference", "theme"))
        self.assertTrue(self.db.delete_memory("project", "Alpha"))
        self.assertTrue(self.db.delete_memory("app", "calc"))
        after = self.db.list_memories()
        self.assertEqual(len(after["preferences"]), 0)
        self.assertEqual(len(after["projects"]), 0)
        self.assertEqual(len(after["apps"]), 0)

    def test_sensitive_credentials_not_stored(self):
        self.db.add_message("user", "password: hunter2 api_key: abc123", "s1")
        stored = self.db.get_recent_messages(1)[0].content
        self.assertNotIn("hunter2", stored)
        self.assertNotIn("abc123", stored)
        self.assertIn("redacted", stored)

    def test_backup_and_list(self):
        self.db.add_message("user", "hello", "s1")
        backup = self.db.backup("manual-backup")
        self.assertTrue(backup.exists())
        self.assertEqual(backup.name, "manual-backup.sqlite3")
        self.assertIn(backup, self.db.list_backups())

    def test_assistant_persists_memory(self):
        a = Assistant(client=MockClient(["Hi"]), memory=self.db, session_id="s2")
        a.reply("hello")
        self.assertEqual(len(self.db.get_recent_messages(session_id="s2")), 2)


if __name__ == "__main__":
    unittest.main()
