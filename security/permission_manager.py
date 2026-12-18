from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional


class RiskLevel(str, Enum):
    SAFE = "safe"
    SENSITIVE = "sensitive"
    DANGEROUS = "dangerous"


class Decision(str, Enum):
    APPROVED = "approved"
    DENIED = "denied"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


@dataclass(frozen=True)
class ActionRequest:
    action: str
    params: dict[str, Any] = field(default_factory=dict)
    risk: RiskLevel = RiskLevel.SENSITIVE
    source: str = "system"
    description: str = ""

    def summary(self) -> str:
        params_text = json.dumps(self.params, ensure_ascii=False, sort_keys=True)
        return f"action={self.action} risk={self.risk.value} source={self.source} params={params_text}"


@dataclass(frozen=True)
class ApprovalDecision:
    decision: Decision
    decided_by: str
    reason: str = ""
    timestamp: str = ""

    @property
    def approved(self) -> bool:
        return self.decision == Decision.APPROVED and self.decided_by in {"ui", "system"}


class PermissionError(RuntimeError):
    pass


class PermissionManager:
    def __init__(
        self,
        audit_log_path: str | Path = "security/audit.log",
        approval_timeout_seconds: float = 60.0,
        safe_actions: Optional[set[str]] = None,
        sensitive_actions: Optional[set[str]] = None,
        dangerous_actions: Optional[set[str]] = None,
    ) -> None:
        self.audit_log_path = Path(audit_log_path)
        self.approval_timeout_seconds = approval_timeout_seconds
        self._lock = threading.Lock()
        self.safe_actions = safe_actions or {
            "get_status",
            "read_conversation",
            "speak_text",
        }
        self.sensitive_actions = sensitive_actions or {
            "open_application",
            "open_file",
            "write_file",
            "create_file",
            "move_file",
        }
        self.dangerous_actions = dangerous_actions or {
            "delete_file",
            "delete_folder",
            "run_shell",
            "execute_command",
            "modify_system_setting",
            "shutdown_system",
            "kill_process",
        }

    def classify_action(self, action: str, params: Optional[dict[str, Any]] = None) -> RiskLevel:
        name = (action or "").strip().lower()
        params = params or {}
        if not name:
            return RiskLevel.DANGEROUS
        if name in self.safe_actions:
            return RiskLevel.SAFE
        if name in self.dangerous_actions:
            return RiskLevel.DANGEROUS
        if name in self.sensitive_actions:
            return RiskLevel.SENSITIVE
        if name.startswith("run_shell") or name.startswith("shell") or name in {"cmd", "powershell", "bash"}:
            return RiskLevel.DANGEROUS
        if "command" in name or "shell" in name:
            return RiskLevel.DANGEROUS
        # Unknown actions default to sensitive (require approval) unless clearly read-only.
        if name.startswith("get_") or name.startswith("list_") or name.startswith("read_"):
            return RiskLevel.SAFE
        return RiskLevel.SENSITIVE

    def build_request(
        self,
        action: str,
        params: Optional[dict[str, Any]] = None,
        source: str = "system",
        description: str = "",
        risk: Optional[RiskLevel] = None,
    ) -> ActionRequest:
        params = dict(params or {})
        resolved_risk = risk or self.classify_action(action, params)
        return ActionRequest(
            action=action,
            params=params,
            risk=resolved_risk,
            source=source,
            description=description,
        )

    def requires_approval(self, request: ActionRequest) -> bool:
        return request.risk in (RiskLevel.SENSITIVE, RiskLevel.DANGEROUS)

    def request_approval(
        self,
        request: ActionRequest,
        approver: Callable[[ActionRequest, float], ApprovalDecision],
        timeout_seconds: Optional[float] = None,
    ) -> ApprovalDecision:
        if approver is None:
            decision = self._decision(Decision.DENIED, "none", "No approval UI available.")
            self._audit(request, decision)
            return decision

        timeout = self.approval_timeout_seconds if timeout_seconds is None else float(timeout_seconds)
        try:
            decision = approver(request, timeout)
        except TimeoutError:
            decision = self._decision(Decision.TIMED_OUT, "ui", "Approval timed out.")
        except Exception as e:
            decision = self._decision(Decision.DENIED, "ui", f"Approval error: {e}")

        if not isinstance(decision, ApprovalDecision):
            decision = self._decision(Decision.DENIED, "unknown", "Invalid approval response.")

        # Never accept AI-generated approval. Only UI decisions count.
        if decision.approved and decision.decided_by != "ui":
            decision = self._decision(Decision.DENIED, decision.decided_by or "unknown", "Approval must come from desktop UI.")

        if decision.decision == Decision.APPROVED and decision.decided_by != "ui":
            decision = self._decision(Decision.DENIED, decision.decided_by or "unknown", "Approval must come from desktop UI.")

        if decision.timestamp == "":
            decision = ApprovalDecision(
                decision=decision.decision,
                decided_by=decision.decided_by,
                reason=decision.reason,
                timestamp=self._now(),
            )

        self._audit(request, decision)
        return decision

    def authorize(
        self,
        request: ActionRequest,
        approver: Optional[Callable[[ActionRequest, float], ApprovalDecision]] = None,
        timeout_seconds: Optional[float] = None,
    ) -> ApprovalDecision:
        if not self.requires_approval(request):
            decision = self._decision(Decision.APPROVED, "system", "Safe action auto-allowed.")
            self._audit(request, decision)
            return decision
        if approver is None:
            decision = self._decision(Decision.DENIED, "none", "Sensitive/dangerous action requires desktop UI approval.")
            self._audit(request, decision)
            return decision
        return self.request_approval(request, approver=approver, timeout_seconds=timeout_seconds)

    def execute_if_approved(
        self,
        request: ActionRequest,
        executor: Callable[[ActionRequest], Any],
        approver: Optional[Callable[[ActionRequest, float], ApprovalDecision]] = None,
        timeout_seconds: Optional[float] = None,
    ) -> dict[str, Any]:
        decision = self.authorize(request, approver=approver, timeout_seconds=timeout_seconds)
        if not decision.approved:
            return {
                "ok": False,
                "executed": False,
                "decision": decision.decision.value,
                "reason": decision.reason,
            }
        try:
            result = executor(request)
        except Exception as e:
            self._audit_execution(request, ok=False, error=str(e))
            return {"ok": False, "executed": True, "decision": decision.decision.value, "error": str(e)}
        self._audit_execution(request, ok=True, error=None)
        return {"ok": True, "executed": True, "decision": decision.decision.value, "result": result}

    def ensure_shell_allowed(
        self,
        command: str,
        approver: Optional[Callable[[ActionRequest, float], ApprovalDecision]] = None,
        source: str = "ai",
        timeout_seconds: Optional[float] = None,
    ) -> ApprovalDecision:
        # Arbitrary shell commands are always dangerous and never auto-approved.
        request = self.build_request(
            action="run_shell",
            params={"command": command},
            source=source,
            description="Execute a shell command on the local system.",
            risk=RiskLevel.DANGEROUS,
        )
        return self.authorize(request, approver=approver, timeout_seconds=timeout_seconds)

    def _decision(self, decision: Decision, decided_by: str, reason: str) -> ApprovalDecision:
        return ApprovalDecision(decision=decision, decided_by=decided_by, reason=reason, timestamp=self._now())

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _audit(self, request: ActionRequest, decision: ApprovalDecision) -> None:
        entry = {
            "ts": self._now(),
            "event": "approval",
            "request": {
                "action": request.action,
                "params": request.params,
                "risk": request.risk.value,
                "source": request.source,
                "description": request.description,
            },
            "decision": asdict(decision),
        }
        self._append_audit(entry)

    def _audit_execution(self, request: ActionRequest, ok: bool, error: str | None) -> None:
        entry = {
            "ts": self._now(),
            "event": "execution",
            "ok": ok,
            "action": request.action,
            "risk": request.risk.value,
            "source": request.source,
            "error": error,
        }
        self._append_audit(entry)

    def _append_audit(self, entry: dict[str, Any]) -> None:
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry, ensure_ascii=False)
        with self._lock:
            with self.audit_log_path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
