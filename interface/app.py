from __future__ import annotations

from PySide6.QtCore import Qt, QTimer

from datetime import datetime
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
import pyautogui

from config.settings import WAKE_WORD, SCREENSHOTS_DIR, WAKE_WORD_ENABLED
from interface.approval import UIApprovalBridge
from interface.styles import DARK_QSS
from interface.workers import JarvisController


class JarvisMainWindow(QMainWindow):
    def __init__(self, controller: JarvisController | None = None):
        super().__init__()
        self.controller = controller or JarvisController()
        self.approval_bridge = UIApprovalBridge(self)
        self.controller.set_approval_callback(self.approval_bridge.request)
        self._build_ui()
        self._connect_signals()
        self._append_system("System initialized. Text and voice are ready.")
        self._append_system("Permission manager active. Sensitive/dangerous actions require desktop approval.")
        self._append_system(f"Hands-free wake word '{WAKE_WORD}' is optional and starts off.")
        self._on_handsfree_enabled_changed(False)
        self._on_microphone_mute_changed(self.controller.microphone_muted)
        QTimer.singleShot(200, self.controller.check_status)
        # Hands-free is disabled by config; do not auto‑enable.

    def _build_ui(self) -> None:
        self.setWindowTitle("JARVIS - Local Desktop Assistant")
        self.resize(980, 700)
        self.setMinimumSize(760, 560)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(12)

        header = QFrame()
        header.setObjectName("Panel")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 12, 16, 12)

        title_box = QVBoxLayout()
        title = QLabel("JARVIS")
        title.setObjectName("Title")
        subtitle = QLabel("LOCAL AI DESKTOP ASSISTANT")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header_layout.addLayout(title_box)
        header_layout.addStretch(1)

        status_box = QVBoxLayout()
        status_label_title = QLabel("SYSTEM STATUS")
        status_label_title.setObjectName("SectionLabel")
        status_label_title.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.status_label = QLabel("Checking...")
        self.status_label.setObjectName("StatusOffline")
        self.status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        status_box.addWidget(status_label_title)
        status_box.addWidget(self.status_label)
        header_layout.addLayout(status_box)
        outer.addWidget(header)

        content = QHBoxLayout()
        content.setSpacing(12)
        outer.addLayout(content, 1)

        chat_panel = QFrame()
        chat_panel.setObjectName("Panel")
        chat_layout = QVBoxLayout(chat_panel)
        chat_layout.setContentsMargins(12, 12, 12, 12)
        chat_layout.setSpacing(8)
        chat_title = QLabel("CONVERSATION")
        chat_title.setObjectName("SectionLabel")
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.chat_display.setPlaceholderText("Conversation history will appear here...")
        self.chat_display.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        chat_layout.addWidget(chat_title)
        chat_layout.addWidget(self.chat_display, 1)
        content.addWidget(chat_panel, 3)

        side_panel = QFrame()
        side_panel.setObjectName("Panel")
        side_layout = QVBoxLayout(side_panel)
        side_layout.setContentsMargins(12, 12, 12, 12)
        side_layout.setSpacing(10)

        side_title = QLabel("CONTROLS / STATUS")
        side_title.setObjectName("SectionLabel")
        self.voice_status = QLabel("Voice: idle")
        self.voice_status.setObjectName("InfoLabel")
        self.handsfree_status = QLabel(f"Hands-free ({WAKE_WORD}): off")
        self.handsfree_status.setObjectName("InfoLabel")
        self.ai_status = QLabel("AI: ready")
        self.ai_status.setObjectName("InfoLabel")
        self.error_label = QLabel("")
        self.error_label.setObjectName("ErrorLabel")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        self.mic_button = QPushButton("Mic (Record 5s)")
        self.mic_button.setMinimumHeight(40)
        self.screenshot_button = QPushButton("Screenshot")
        self.screenshot_button.setMinimumHeight(40)
        self.handsfree_button = QPushButton(f"Hands-free ({WAKE_WORD}): Off")
        self.handsfree_button.setMinimumHeight(40)
        self.mute_button = QPushButton("Microphone: Unmuted")
        self.mute_button.setMinimumHeight(40)
        self.stop_button = QPushButton("Stop / Cancel")
        self.stop_button.setMinimumHeight(40)
        self.clear_button = QPushButton("Clear Conversation")
        self.status_button = QPushButton("Refresh Status")
        self.memory_button = QPushButton("Inspect Memory")
        self.delete_memory_button = QPushButton("Delete Memory")
        self.backup_memory_button = QPushButton("Backup Memory")

        side_layout.addWidget(side_title)
        side_layout.addWidget(self.voice_status)
        side_layout.addWidget(self.handsfree_status)
        side_layout.addWidget(self.ai_status)
        side_layout.addSpacing(8)
        side_layout.addWidget(self.mic_button)
        side_layout.addWidget(self.screenshot_button)
        side_layout.addWidget(self.handsfree_button)
        side_layout.addWidget(self.mute_button)
        side_layout.addWidget(self.stop_button)
        side_layout.addWidget(self.clear_button)
        side_layout.addWidget(self.status_button)
        side_layout.addWidget(self.memory_button)
        side_layout.addWidget(self.delete_memory_button)
        side_layout.addWidget(self.backup_memory_button)
        side_layout.addStretch(1)
        sys_label = QLabel("SYSTEM MESSAGES")
        sys_label.setObjectName("SectionLabel")
        side_layout.addWidget(sys_label)
        side_layout.addWidget(self.error_label)
        content.addWidget(side_panel, 1)

        input_panel = QFrame()
        input_panel.setObjectName("Panel")
        input_layout = QVBoxLayout(input_panel)
        input_layout.setContentsMargins(12, 12, 12, 12)
        input_layout.setSpacing(8)
        input_label = QLabel("MESSAGE INPUT")
        input_label.setObjectName("SectionLabel")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Type a message for JARVIS...")
        self.input_field.setMinimumHeight(40)
        self.send_button = QPushButton("Send")
        self.send_button.setMinimumHeight(40)
        self.send_button.setMinimumWidth(100)
        row.addWidget(self.input_field, 1)
        row.addWidget(self.send_button)
        input_layout.addWidget(input_label)
        input_layout.addLayout(row)
        outer.addWidget(input_panel)

        self.setStyleSheet(DARK_QSS)
        self.statusBar().showMessage("Local mode | No cloud | No paid APIs | Actions require approval")

    def _connect_signals(self) -> None:
        self.send_button.clicked.connect(self._on_send_clicked)
        self.input_field.returnPressed.connect(self._on_send_clicked)
        self.mic_button.clicked.connect(self._on_mic_clicked)
        self.handsfree_button.clicked.connect(self._on_handsfree_clicked)
        self.mute_button.clicked.connect(self._on_mute_clicked)
        self.stop_button.clicked.connect(self._on_stop_clicked)
        self.clear_button.clicked.connect(self._on_clear_clicked)
        self.status_button.clicked.connect(self.controller.check_status)
        self.memory_button.clicked.connect(self._on_memory_clicked)
        self.delete_memory_button.clicked.connect(self._on_delete_memory_clicked)
        self.backup_memory_button.clicked.connect(self._on_backup_memory_clicked)
        self.screenshot_button.clicked.connect(self._on_screenshot_button_clicked)

        # Screenshot action is handled by the screenshot button; no global shortcut is installed.

        self.controller.status_changed.connect(self._on_status_changed)
        self.controller.error_occurred.connect(self._on_error)
        self.controller.response_ready.connect(self._on_response_ready)
        self.controller.recording_changed.connect(self._on_recording_changed)
        self.controller.transcription_ready.connect(self._on_transcription_ready)
        self.controller.handsfree_enabled_changed.connect(self._on_handsfree_enabled_changed)
        self.controller.handsfree_status_changed.connect(self._on_handsfree_status)
        self.controller.microphone_mute_changed.connect(self._on_microphone_mute_changed)
        self.controller.speaking_started.connect(lambda: self._set_ai_status("AI: speaking..."))
        self.controller.speaking_finished.connect(lambda: self._set_ai_status("AI: ready"))

    def _on_send_clicked(self) -> None:
        text = self.input_field.text().strip()
        if not text:
            self._on_error("Please enter a message.")
            return
        self._append_user(text)
        self.input_field.clear()
        self._set_ai_status("AI: thinking...")
        self._clear_error()
        self.controller.send_text(text)

    def _on_mic_clicked(self) -> None:
        self._clear_error()
        self._set_ai_status("AI: listening...")
        self.controller.start_voice_input()

    def _on_handsfree_clicked(self) -> None:
        self._clear_error()
        enabled = not self.controller.handsfree_enabled
        if enabled:
            self._set_ai_status(f"AI: waiting for '{WAKE_WORD}'...")
        else:
            self._set_ai_status("AI: ready")
        self.controller.set_handsfree_enabled(enabled)

    def _on_mute_clicked(self) -> None:
        self._clear_error()
        self.controller.set_microphone_muted(not self.controller.microphone_muted)

    def _on_stop_clicked(self) -> None:
        self._clear_error()
        self.controller.cancel_current_action()
        self._set_ai_status("AI: ready")

    def _on_clear_clicked(self) -> None:
        self.controller.clear_conversation()
        self.chat_display.clear()
        self._append_system("Conversation cleared.")
        self._set_ai_status("AI: ready")
        self._clear_error()

    def _on_screenshot_button_clicked(self) -> None:
        self._capture_and_insert_screenshot()

    def _on_paste_shortcut(self) -> None:
        self._capture_and_insert_screenshot()

    def _capture_and_insert_screenshot(self) -> None:
        try:
            path = pyautogui.screenshot()
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{timestamp}.png"
            save_path = str(SCREENSHOTS_DIR / filename)
            path.save(save_path)
            self.input_field.setText(f"[Screenshot] {save_path}")
            self.input_field.setFocus()
        except Exception as e:
            self._on_error(f"Failed to capture screenshot: {e}")

    def _on_memory_clicked(self) -> None:
        try:
            data = self.controller.list_memories()
        except Exception as e:
            self._on_error(f"Could not inspect memory: {e}")
            return
        text = (
            f"Conversation messages: {data.get('conversation_count', 0)}\n\n"
            f"Preferences ({len(data.get('preferences', []))}):\n"
            + "\n".join(f"- {p['key']} = {p['value']} (approved by {p['approved_by']})" for p in data.get("preferences", []))
            + f"\n\nProjects ({len(data.get('projects', []))}):\n"
            + "\n".join(f"- {p['name']}: {p['details']}" for p in data.get("projects", []))
            + f"\n\nFrequent apps ({len(data.get('apps', []))}):\n"
            + "\n".join(f"- {a['app']} ({a['count']})" for a in data.get("apps", []))
        )
        QMessageBox.information(self, "JARVIS Local Memory", text)

    def _on_delete_memory_clicked(self) -> None:
        category, ok = QInputDialog.getItem(
            self,
            "Delete Memory",
            "Category:",
            ["preference", "project", "app", "conversation"],
            0,
            False,
        )
        if not ok:
            return
        key, ok2 = QInputDialog.getText(self, "Delete Memory", "Key/name (blank clears all conversations):")
        if not ok2:
            return
        try:
            deleted = self.controller.delete_memory(category, key)
        except Exception as e:
            self._on_error(f"Could not delete memory: {e}")
            return
        QMessageBox.information(self, "Delete Memory", "Deleted." if deleted else "Nothing found to delete.")

    def _on_backup_memory_clicked(self) -> None:
        try:
            path = self.controller.backup_memory()
        except Exception as e:
            self._on_error(f"Could not back up memory: {e}")
            return
        QMessageBox.information(self, "Memory Backup", f"Backup created:\n{path}")

    def _on_status_changed(self, online: bool, message: str) -> None:
        self.status_label.setText(message)
        self.status_label.setObjectName("StatusOnline" if online else "StatusOffline")
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _on_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()
        self._append_system(f"Error: {message}")
        if "speaking" not in self.ai_status.text().lower():
            self._set_ai_status("AI: ready")

    def _clear_error(self) -> None:
        self.error_label.hide()
        self.error_label.setText("")

    def _on_response_ready(self, text: str) -> None:
        self._append_jarvis(text)
        self._set_ai_status("AI: responding...")

    def _on_recording_changed(self, recording: bool) -> None:
        available = not recording and not self.controller.microphone_muted
        self.mic_button.setEnabled(available)
        self.send_button.setEnabled(not recording)
        self.input_field.setEnabled(not recording)
        if recording:
            self.mic_button.setText("Recording...")
            self.mic_button.setObjectName("MicActive")
            self.voice_status.setText("Voice: recording...")
        else:
            self.mic_button.setText("Mic (Record 5s)")
            self.mic_button.setObjectName("")
            if not self.controller.handsfree_enabled:
                self.voice_status.setText("Voice: idle")
        self.mic_button.style().unpolish(self.mic_button)
        self.mic_button.style().polish(self.mic_button)

    def _on_handsfree_enabled_changed(self, enabled: bool) -> None:
        state = "On" if enabled else "Off"
        self.handsfree_button.setText(f"Hands-free ({WAKE_WORD}): {state}")
        self.handsfree_status.setText(f"Hands-free ({WAKE_WORD}): {'armed' if enabled else 'off'}")
        if not enabled and not self.controller.microphone_muted:
            self.mic_button.setEnabled(True)

    def _on_microphone_mute_changed(self, muted: bool) -> None:
        self.mute_button.setText("Microphone: Muted" if muted else "Microphone: Unmuted")
        self.mic_button.setEnabled(not muted)
        self.handsfree_button.setEnabled(not muted)
        if muted:
            self.voice_status.setText("Voice: muted")
            self.handsfree_status.setText(f"Hands-free ({WAKE_WORD}): blocked (muted)")
        else:
            self.voice_status.setText("Voice: idle")
            enabled = self.controller.handsfree_enabled
            self.handsfree_status.setText(f"Hands-free ({WAKE_WORD}): {'armed' if enabled else 'off'}")

    def _on_handsfree_status(self, status: str) -> None:
        labels = {
            "wake word armed": "Voice: waiting for wake word",
            "wake word detected": "Voice: wake word detected",
            "listening": "Voice: listening hands-free",
            "transcribing": "Voice: transcribing",
            "sending": "Voice: sending to AI",
            "idle": "Voice: waiting for wake word",
            "stopped": "Voice: idle",
        }
        self.voice_status.setText(labels.get(status, f"Voice: {status}"))
        self.handsfree_status.setText(f"Hands-free ({WAKE_WORD}): {status}")
        if status in {"wake word detected", "listening"}:
            self._set_ai_status("AI: listening...")
        elif status in {"transcribing", "sending"}:
            self._set_ai_status("AI: thinking...")

    def _on_transcription_ready(self, text: str) -> None:
        self._append_user(f"[Voice] {text}")
        self._set_ai_status("AI: thinking...")

    def closeEvent(self, event) -> None:
        self.controller.shutdown()
        event.accept()

    def _set_ai_status(self, text: str) -> None:
        self.ai_status.setText(text)

    def _append_user(self, text: str) -> None:
        self._append_block("You", text, "#7df9ff")

    def _append_jarvis(self, text: str) -> None:
        self._append_block("JARVIS", text, "#35f2a6")

    def _append_system(self, text: str) -> None:
        self._append_block("System", text, "#f2c94c")

    def _append_block(self, sender: str, text: str, color: str) -> None:
        safe = (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br>")
        )
        self.chat_display.append(
            f'<p><span style="color:{color}; font-weight:700;">{sender}:</span> '
            f'<span style="color:#d7e6f5;">{safe}</span></p>'
        )
        self.chat_display.verticalScrollBar().setValue(self.chat_display.verticalScrollBar().maximum())


def run_app() -> int:
    from PySide6.QtWidgets import QApplication
    import sys

    app = QApplication(sys.argv)
    app.setApplicationName("JARVIS")
    window = JarvisMainWindow()
    window.show()
    return app.exec()
