from __future__ import annotations

import json
from dataclasses import dataclass

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from automation.command_parser import CommandParser
from automation.dispatcher import AutomationDispatcher
from config.settings import AUTOMATION_ALLOWED_APPS, MICROPHONE_MUTED
from core.assistant import Assistant
from memory.store import MemoryDatabase
from security.permission_manager import ApprovalDecision, PermissionManager
from speech.handsfree import HandsFreeListener
from speech.microphone import MicrophoneRecorder
from speech.recognition import SpeechRecognizer
from speech.voice import LocalTTS
from speech.wake_word import WakeWordDetector


class WorkerSignals(QObject):
    finished = Signal(object)
    error = Signal(str)


class TaskWorker(QRunnable):
    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()

    @Slot()
    def run(self):
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as e:
            self.signals.error.emit(str(e))
        else:
            self.signals.finished.emit(result)


@dataclass
class VoiceInputResult:
    text: str


class JarvisController(QObject):
    response_ready = Signal(str)
    error_occurred = Signal(str)
    status_changed = Signal(bool, str)
    recording_changed = Signal(bool)
    transcription_ready = Signal(str)
    speaking_started = Signal()
    speaking_finished = Signal()
    handsfree_status_changed = Signal(str)
    handsfree_enabled_changed = Signal(bool)
    microphone_mute_changed = Signal(bool)

    def __init__(
        self,
        assistant: Assistant | None = None,
        recorder: MicrophoneRecorder | None = None,
        recognizer: SpeechRecognizer | None = None,
        tts: LocalTTS | None = None,
        permission_manager: PermissionManager | None = None,
        automation: AutomationDispatcher | None = None,
        memory: MemoryDatabase | None = None,
        detector: WakeWordDetector | None = None,
        handsfree: HandsFreeListener | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.permission_manager = permission_manager or PermissionManager()
        self.memory = memory or MemoryDatabase()
        self.assistant = assistant or Assistant(memory=self.memory)
        self.recorder = recorder or MicrophoneRecorder()
        self.recognizer = recognizer or SpeechRecognizer()
        self.tts = tts or LocalTTS()
        self.automation = automation or AutomationDispatcher(permission_manager=self.permission_manager)
        self.command_parser = CommandParser(known_apps=set(AUTOMATION_ALLOWED_APPS.keys()))
        self.approval_callback = None
        self.pool = QThreadPool.globalInstance()
        self._record_duration = 5.0
        self._busy = False
        self.detector = detector or WakeWordDetector()
        self.handsfree = handsfree or HandsFreeListener(
            detector=self.detector,
            recorder=self.recorder,
            recognizer=self.recognizer,
        )
        self._microphone_muted = bool(MICROPHONE_MUTED)
        self._handsfree_enabled = False

    def set_approval_callback(self, callback) -> None:
        self.approval_callback = callback

    def request_action_approval(self, action: str, params: dict | None = None, source: str = "ai", description: str = "", risk=None) -> ApprovalDecision:
        request = self.permission_manager.build_request(
            action=action,
            params=params or {},
            source=source,
            description=description,
            risk=risk,
        )
        return self.permission_manager.authorize(request, approver=self.approval_callback)

    def ensure_shell_command_allowed(self, command: str, source: str = "ai") -> ApprovalDecision:
        return self.permission_manager.ensure_shell_allowed(command, approver=self.approval_callback, source=source)

    def set_record_duration(self, seconds: float) -> None:
        self._record_duration = float(seconds)

    @property
    def microphone_muted(self) -> bool:
        return self._microphone_muted

    @property
    def handsfree_enabled(self) -> bool:
        return self._handsfree_enabled

    def set_microphone_muted(self, muted: bool) -> None:
        muted = bool(muted)
        if muted:
            if self.handsfree.is_running:
                self.handsfree.stop()
            if self.recorder.is_recording:
                try:
                    self.recorder.stop()
                except Exception:
                    pass
            self._handsfree_enabled = False
            self.handsfree_enabled_changed.emit(False)
        self._microphone_muted = muted
        self.microphone_mute_changed.emit(muted)

    def set_handsfree_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if not enabled:
            self._handsfree_enabled = False
            self.handsfree.stop()
            self.handsfree_enabled_changed.emit(False)
            return
        if self._microphone_muted:
            self.error_occurred.emit("Microphone is muted. Unmute it before enabling hands-free mode.")
            self.handsfree_enabled_changed.emit(False)
            return
        worker = TaskWorker(self._start_handsfree)
        worker.signals.finished.connect(self._on_handsfree_enabled)
        worker.signals.error.connect(self._on_handsfree_error)
        self.pool.start(worker)

    def _start_handsfree(self) -> bool:
        self.handsfree.start(
            on_speech=self._on_handsfree_speech,
            on_error=self._on_handsfree_error,
            on_status=self._on_handsfree_status,
        )
        return True

    @Slot(object)
    def _on_handsfree_enabled(self, _result: object) -> None:
        self._handsfree_enabled = True
        self.handsfree_enabled_changed.emit(True)

    @Slot(str)
    def _on_handsfree_error(self, msg: str) -> None:
        if "Failed to start wake-word listener" in msg or "model not found" in msg:
            self._handsfree_enabled = False
            self.handsfree_enabled_changed.emit(False)
        self.error_occurred.emit(msg)

    @Slot(str)
    def _on_handsfree_status(self, status: str) -> None:
        if status in {"wake word detected", "listening"}:
            self.recording_changed.emit(True)
        elif status in {"transcribing", "sending", "idle", "stopped"}:
            self.recording_changed.emit(False)
        self.handsfree_status_changed.emit(status)

    @Slot(str)
    def _on_handsfree_speech(self, text: str) -> None:
        message = (text or "").strip()
        if not message:
            return
        self.transcription_ready.emit(message)
        self.send_text(message)

    def cancel_current_action(self) -> None:
        self.handsfree.cancel_current()
        self.tts.stop()
        if self.recorder.is_recording:
            try:
                self.recorder.stop()
            except Exception:
                pass
        self.error_occurred.emit("Cancelled. Microphone and speech output stopped.")

    def check_status(self) -> None:
        worker = TaskWorker(self._check_status)
        worker.signals.finished.connect(self._on_status_result)
        worker.signals.error.connect(lambda msg: self.status_changed.emit(False, f"Offline: {msg}"))
        self.pool.start(worker)

    def _check_status(self) -> dict:
        ollama_ok = bool(self.assistant.client.is_available())
        return {
            "ollama": ollama_ok,
            "model": self.assistant.client.model,
        }

    @Slot(object)
    def _on_status_result(self, result: object) -> None:
        data = result if isinstance(result, dict) else {}
        ok = bool(data.get("ollama"))
        model = data.get("model", "")
        if ok:
            self.status_changed.emit(True, f"Online (Ollama: {model})")
        else:
            self.status_changed.emit(False, f"Offline (Ollama not reachable: {model})")

    def send_text(self, text: str) -> None:
        message = (text or "").strip()
        if not message:
            self.error_occurred.emit("Please enter a message.")
            return
        if self._busy:
            self.error_occurred.emit("JARVIS is busy. Please wait for the current response.")
            return
        self._busy = True
        parsed = self.command_parser.parse(message)
        if parsed:
            worker = TaskWorker(self._run_automation, parsed)
            worker.signals.finished.connect(self._on_automation_finished)
            worker.signals.error.connect(self._on_reply_error)
        else:
            worker = TaskWorker(self.assistant.reply, message)
            worker.signals.finished.connect(self._on_reply_finished)
            worker.signals.error.connect(self._on_reply_error)
        self.pool.start(worker)

    def _run_automation(self, parsed):
        fn = getattr(self.automation, parsed.action, None)
        if fn is None:
            return type("R", (), {"ok": False, "message": f"Unsupported action: {parsed.action}", "data": None})()
        return fn(approver=self.approval_callback, source="user", **parsed.params)

    @Slot(object)
    def _on_automation_finished(self, result: object) -> None:
        self._busy = False
        ok = getattr(result, "ok", False)
        message = getattr(result, "message", "")
        data = getattr(result, "data", None) or {}
        if ok:
            details = ""
            if isinstance(data, dict):
                if data.get("path"):
                    details = f"\nPath: {data['path']}"
                elif data.get("url"):
                    details = f"\nURL: {data['url']}"
                elif data.get("info"):
                    details = f"\n{data['info']}"
            text = f"{message}{details}".strip()
            self.response_ready.emit(text)
            self.speak_async(message)
        else:
            self.error_occurred.emit(str(message or "Automation action failed."))

    @Slot(object)
    def _on_reply_finished(self, result: object) -> None:
        self._busy = False
        ok = getattr(result, "ok", False)
        text = getattr(result, "text", "")
        error = getattr(result, "error", None)
        if ok:
            self.response_ready.emit(str(text))
            self.speak_async(str(text))
        else:
            self.error_occurred.emit(str(error or "Unknown assistant error."))

    @Slot(str)
    def _on_reply_error(self, msg: str) -> None:
        self._busy = False
        self.error_occurred.emit(f"Assistant/automation error: {msg}")

    def start_voice_input(self) -> None:
        if self._microphone_muted:
            self.error_occurred.emit("Microphone is muted. Unmute it to use voice input.")
            return
        if self.handsfree.is_running:
            self.error_occurred.emit("Hands-free is active. Press Stop/Cancel or turn it off first.")
            return
        if self.recorder.is_recording:
            self.error_occurred.emit("Already recording.")
            return
        if self._busy:
            self.error_occurred.emit("JARVIS is busy. Please wait for the current response.")
            return
        self.recording_changed.emit(True)
        worker = TaskWorker(self._record_and_transcribe, self._record_duration)
        worker.signals.finished.connect(self._on_transcription_finished)
        worker.signals.error.connect(self._on_transcription_error)
        self.pool.start(worker)

    def _record_and_transcribe(self, seconds: float) -> VoiceInputResult:
        audio = self.recorder.record(seconds)
        result = self.recognizer.transcribe(audio)
        return VoiceInputResult(text=(result.text or "").strip())

    @Slot(object)
    def _on_transcription_finished(self, result: object) -> None:
        self.recording_changed.emit(False)
        text = getattr(result, "text", "").strip()
        if not text:
            self.error_occurred.emit("No speech detected. Please try again.")
            return
        self.transcription_ready.emit(text)
        self.send_text(text)

    @Slot(str)
    def _on_transcription_error(self, msg: str) -> None:
        self.recording_changed.emit(False)
        self.error_occurred.emit(f"Voice input error: {msg}")

    def speak_async(self, text: str) -> None:
        msg = (text or "").strip()
        if not msg:
            return
        worker = TaskWorker(self._speak_blocking, msg)
        worker.signals.finished.connect(lambda _: self.speaking_finished.emit())
        worker.signals.error.connect(lambda err: self.error_occurred.emit(f"TTS error: {err}"))
        self.speaking_started.emit()
        self.pool.start(worker)

    def _speak_blocking(self, text: str) -> bool:
        self.tts.speak_blocking(text)
        return True

    def clear_conversation(self) -> None:
        self.assistant.reset()

    def list_memories(self) -> dict:
        return self.memory.list_memories()

    def delete_memory(self, category: str, key: str) -> bool:
        return self.memory.delete_memory(category, key)

    def backup_memory(self, name: str | None = None) -> str:
        return str(self.memory.backup(name))

    def shutdown(self) -> None:
        self.set_handsfree_enabled(False)
        self.tts.stop()
