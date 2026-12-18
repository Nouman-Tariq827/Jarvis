from __future__ import annotations

import sys
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))
PROJECT_ROOT = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"
SCREENSHOTS_DIR = DATA_DIR / "screenshots"
CONFIG_PATH = DATA_DIR / "config.json"
AUDIT_LOG_PATH = PROJECT_ROOT / "security" / "audit.log"
MEMORY_DB_PATH = DATA_DIR / "jarvis_memory.sqlite3"
MEMORY_BACKUP_DIR = DATA_DIR / "memory_backups"
LOG_FILE_PATH = LOGS_DIR / "jarvis.log"
LOG_LEVEL = "INFO"
LOG_MAX_BYTES = 5_000_000
LOG_BACKUP_COUNT = 3

STARTUP_SHORTCUT_ENABLED = False
STARTUP_SHORTCUT_NAME = "JARVIS"

OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_GENERATE_ENDPOINT = f"{OLLAMA_BASE_URL}/api/generate"
OLLAMA_CHAT_ENDPOINT = f"{OLLAMA_BASE_URL}/api/chat"
OLLAMA_TAGS_ENDPOINT = f"{OLLAMA_BASE_URL}/api/tags"

DEFAULT_MODEL = "llama3.2:3b"

REQUEST_TIMEOUT_SECONDS = 120

SYSTEM_PROMPT = (
    "You are JARVIS, a local desktop AI assistant running on the user's Windows PC. "
    "Be helpful, clear, and conversational in normal English. "
    "Answer follow-up questions using the conversation context. "
    "If you do not know something, say so honestly. "
    "You can assist with desktop actions only when the user explicitly asks and the action is confirmed."
)
MAX_HISTORY_MESSAGES = 20

AUDIO_SAMPLE_RATE = 16000
AUDIO_CHANNELS = 1
AUDIO_DTYPE = "float32"
AUDIO_BLOCKSIZE = 1024
DEFAULT_RECORD_SECONDS = 5
MAX_RECORD_SECONDS = 30
SILENCE_RMS_THRESHOLD = 0.01

WAKE_WORD_ENABLED = False
WAKE_WORD = "jarvis"
WAKE_WORD_ENGINE = "openwakeword"
WAKE_WORD_MODEL_PATH = PROJECT_ROOT / "models" / "wake" / "hey_jarvis.tflite"
WAKE_WORD_THRESHOLD = 0.5
WAKE_WORD_COOLDOWN_SECONDS = 2.0
WAKE_WORD_FRAME_SAMPLES = 1280

HANDSFREE_MAX_RECORD_SECONDS = 12
HANDSFREE_SILENCE_TIMEOUT_SECONDS = 1.2
HANDSFREE_MIN_SPEECH_SECONDS = 0.2
HANDSFREE_POLL_SECONDS = 0.1
MICROPHONE_MUTED = False

WHISPER_MODEL_SIZE = "base.en"
WHISPER_DEVICE = "cpu"
WHISPER_COMPUTE_TYPE = "int8"
WHISPER_DOWNLOAD_ROOT = str(PROJECT_ROOT / "models" / "whisper")

TTS_MODEL_NAME = "en_US-lessac-medium"
TTS_MODEL_PATH = PROJECT_ROOT / "models" / "piper" / "en_US-lessac-medium.onnx"
TTS_CONFIG_PATH = PROJECT_ROOT / "models" / "piper" / "en_US-lessac-medium.onnx.json"
TTS_SPEED = 1.0
TTS_SPEAKER_ID = None
TTS_USE_CUDA = False

AUTOMATION_ALLOWED_APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
}
AUTOMATION_ALLOWED_FOLDERS = [
    str(Path.home()),
    str(Path.home() / "Desktop"),
    str(Path.home() / "Documents"),
    str(Path.home() / "Downloads"),
    str(PROJECT_ROOT),
]
AUTOMATION_ALLOW_ANY_LOCAL_APP_PATH = False
AUTOMATION_CONFIRM_BEFORE_TYPING = True
