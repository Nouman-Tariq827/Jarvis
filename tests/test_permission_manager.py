from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from security.permission_manager import ApprovalDecision, Decision, PermissionManager, RiskLevel


class PermissionManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "audit.log"
        self.pm = PermissionManager(audit_log_path=self.log, approval_timeout_seconds=0.1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_classifies_safe_sensitive_dangerous(self):
        self.assertEqual(self.pm.classify_action("get_status"), RiskLevel.SAFE)
        self.assertEqual(self.pm.classify_action("open_application"), RiskLevel.SENSITIVE)
        self.assertEqual(self.pm.classify_action("delete_file"), RiskLevel.DANGEROUS)

    def test_sensitive_action_requires_approval_and_allows_ui(self):
        req = self.pm.build_request("open_application", {"name": "Notepad"}, source="ai")
        decision = self.pm.authorize(req, approver=lambda r, t: ApprovalDecision(Decision.APPROVED, "ui", "ok", ""))
        self.assertTrue(decision.approved)
        self.assertEqual(decision.decided_by, "ui")

    def test_denied_action_does_not_execute(self):
        req = self.pm.build_request("delete_file", {"path": "C:/tmp/x.txt"}, source="ai")
        called = {"ran": False}

        def exec_fn(_):
            called["ran"] = True
            return True

        result = self.pm.execute_if_approved(
            req,
            executor=exec_fn,
            approver=lambda r, t: ApprovalDecision(Decision.DENIED, "ui", "no", ""),
        )
        self.assertFalse(result["ok"])
        self.assertFalse(result["executed"])
        self.assertFalse(called["ran"])

    def test_ai_generated_approval_is_rejected(self):
        req = self.pm.build_request("open_application", {"name": "Calc"}, source="ai")
        decision = self.pm.authorize(req, approver=lambda r, t: ApprovalDecision(Decision.APPROVED, "ai", "sure", ""))
        self.assertFalse(decision.approved)
        self.assertEqual(decision.decision, Decision.DENIED)

    def test_timeout_handled(self):
        req = self.pm.build_request("open_application", {"name": "Calc"}, source="ai")

        def slow(_req, _timeout):
            raise TimeoutError()

        decision = self.pm.authorize(req, approver=slow)
        self.assertFalse(decision.approved)
        self.assertEqual(decision.decision, Decision.TIMED_OUT)

    def test_cancellation_handled(self):
        req = self.pm.build_request("open_application", {"name": "Calc"}, source="ai")
        decision = self.pm.authorize(req, approver=lambda r, t: ApprovalDecision(Decision.CANCELLED, "ui", "cancel", ""))
        self.assertFalse(decision.approved)
        self.assertEqual(decision.decision, Decision.CANCELLED)

    def test_arbitrary_shell_command_never_auto_executes(self):
        decision = self.pm.ensure_shell_allowed("Remove-Item -Recurse C:/", approver=None, source="ai")
        self.assertFalse(decision.approved)
        self.assertEqual(decision.decision, Decision.DENIED)
        # Even with AI approval it must fail
        decision2 = self.pm.ensure_shell_allowed(
            "echo hi",
            approver=lambda r, t: ApprovalDecision(Decision.APPROVED, "ai", "approved by model", ""),
            source="ai",
        )
        self.assertFalse(decision2.approved)

    def test_audit_log_records_requests(self):
        req = self.pm.build_request("delete_file", {"path": "C:/tmp/x.txt"}, source="ai")
        self.pm.authorize(req, approver=lambda r, t: ApprovalDecision(Decision.DENIED, "ui", "no", ""))
        lines = self.log.read_text(encoding="utf-8").strip().splitlines()
        self.assertGreaterEqual(len(lines), 1)
        entry = json.loads(lines[-1])
        self.assertEqual(entry["event"], "approval")
        self.assertEqual(entry["request"]["action"], "delete_file")
        self.assertEqual(entry["request"]["params"]["path"], "C:/tmp/x.txt")
        self.assertEqual(entry["decision"]["decision"], "denied")

    def test_safe_action_auto_allowed(self):
        req = self.pm.build_request("get_status", {}, source="system")
        decision = self.pm.authorize(req, approver=None)
        self.assertTrue(decision.approved)
        self.assertEqual(decision.decided_by, "system")


if __name__ == "__main__":
    unittest.main()
