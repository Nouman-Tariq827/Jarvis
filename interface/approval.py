from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot
from PySide6.QtWidgets import QMessageBox, QWidget

from security.permission_manager import ActionRequest, ApprovalDecision, Decision


class UIApprovalBridge(QObject):
    _request_signal = Signal(object, float, object)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._parent_widget = parent
        self._request_signal.connect(self._show_dialog, Qt.QueuedConnection)

    def request(self, request: ActionRequest, timeout_seconds: float) -> ApprovalDecision:
        holder: dict[str, ApprovalDecision | threading.Event] = {"event": threading.Event(), "result": None}
        self._request_signal.emit(request, float(timeout_seconds), holder)
        event: threading.Event = holder["event"]  # type: ignore[assignment]
        waited = event.wait(timeout=max(0.1, float(timeout_seconds) + 1.0))
        if not waited or holder.get("result") is None:
            return ApprovalDecision(decision=Decision.TIMED_OUT, decided_by="ui", reason="Approval dialog timed out.", timestamp="")
        return holder["result"]  # type: ignore[return-value]

    @Slot(object, float, object)
    def _show_dialog(self, request: ActionRequest, timeout_seconds: float, holder: dict) -> None:
        event: threading.Event = holder["event"]  # type: ignore[assignment]
        try:
            msg = QMessageBox(self._parent_widget)
            msg.setIcon(QMessageBox.Warning if request.risk.value != "safe" else QMessageBox.Information)
            msg.setWindowTitle("JARVIS Action Approval Required")
            msg.setText("An action requires your explicit approval.")
            details = (
                f"Action: {request.action}\n"
                f"Risk: {request.risk.value.upper()}\n"
                f"Source: {request.source}\n"
                f"Description: {request.description or '(none)'}\n\n"
                f"Parameters (exact):\n{self._format_params(request.params)}\n\n"
                "Only approve if you trust this action."
            )
            msg.setDetailedText(details)
            msg.setInformativeText(details)
            approve_btn = msg.addButton("Approve", QMessageBox.AcceptRole)
            deny_btn = msg.addButton("Deny", QMessageBox.RejectRole)
            cancel_btn = msg.addButton("Cancel", QMessageBox.DestructiveRole)
            msg.setDefaultButton(deny_btn)
            msg.setEscapeButton(cancel_btn)

            timed_out = {"value": False}

            def on_timeout() -> None:
                timed_out["value"] = True
                msg.reject()

            timer = QTimer(msg)
            timer.setSingleShot(True)
            timer.timeout.connect(on_timeout)
            timer.start(int(max(1.0, timeout_seconds) * 1000))

            msg.exec()
            timer.stop()
            clicked = msg.clickedButton()

            if timed_out["value"]:
                result = ApprovalDecision(decision=Decision.TIMED_OUT, decided_by="ui", reason="Approval timed out.", timestamp="")
            elif clicked == approve_btn:
                result = ApprovalDecision(decision=Decision.APPROVED, decided_by="ui", reason="Approved by user via desktop UI.", timestamp="")
            elif clicked == cancel_btn:
                result = ApprovalDecision(decision=Decision.CANCELLED, decided_by="ui", reason="Cancelled by user.", timestamp="")
            else:
                result = ApprovalDecision(decision=Decision.DENIED, decided_by="ui", reason="Denied by user.", timestamp="")

            holder["result"] = result
        except Exception as e:
            holder["result"] = ApprovalDecision(decision=Decision.DENIED, decided_by="ui", reason=f"Approval dialog error: {e}", timestamp="")
        finally:
            event.set()

    @staticmethod
    def _format_params(params: dict) -> str:
        if not params:
            return "{}"
        import json
        return json.dumps(params, ensure_ascii=False, indent=2, sort_keys=True)
