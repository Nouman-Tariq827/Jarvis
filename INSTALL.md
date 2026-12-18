# JARVIS Installation and Setup Guide

## Objective
Build a fully local, free AI desktop assistant for Windows 11 using Python 3.12, local Ollama, Faster-Whisper STT, Piper TTS, PySide6 UI, secure desktop automation, and persistent local SQLite memory.

## Core Goals
- Run fully locally with no paid APIs and no cloud dependency for core features
- Support voice and text interaction
- Provide desktop automation and system assistance
- Keep user data private with local memory/storage
- Maintain a modular, testable Python codebase

## Project Structure
- `config/` – central configuration and constants
- `core/` – orchestration, Ollama client, conversation engine
- `speech/` – wake-word detection, speech‑to‑text, text‑to‑speech
- `interface/` – PySide6 GUI layer
- `memory/` – SQLite persistence, redaction, backup/restore
- `automation/` – Windows automation (apps, folders, web, screen, system info)
- `security/` – permission manager, audit log, safe/sensitive/dangerous actions
- `tests/` – automated unit and integration tests
- `main.py` – application entry point
- `requirements.txt` – Python dependencies
- `README.md` – project goals and status
- `logging_config.py` – JSON‑structured logging
- `config/manager.py` – persistent JSON configuration
- `startup.py` – Windows startup‑shortcut manager (disabled by default)

## Installation

### 1. Prerequisites
- Windows 11 (tested) or a recent Windows version
- Python 3.12 installed
- A Python virtual environment (recommended)

```powershell
# Create and activate the virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies
```powershell
# Upgrade pip and install the required packages
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```
The declared dependencies are:
- `PySide6>=6.6.0` – GUI framework
- `faster-whisper>=1.0.0` – local STT
- `sounddevice>=0.4.6` – audio I/O
- `numpy>=1.26.0` – numeric operations
- `piper-tts>=1.2.0` – local TTS
- `PyAutoGUI>=0.9.54` – screen/keyboard/mouse automation
- `psutil>=5.9.0` – system‑info (optional fallback)
- `openwakeword>=0.5.1` – optional local wake‑word engine

### 3. Local Models (offline‑first)
All processing is local; no paid APIs are required. The following model files must be placed under `models/` relative to the project root:

| Feature | Model / File | Description |
|---|---|---|
| **Wake‑word** | `models\wake\hey_jarvis.tflite` (or `hey_jarvis.onnx`) | Free openWakeWord model for the phrase "Jarvis". If absent, hands‑free mode starts disabled and logs a warning. |
| **Piper TTS** | `models\piper\en_US-lessac-medium.onnx` <br> `models\piper\en_US-lessac-medium.onnx.json` | English voice model; download from the [Piper voices](https://rhasspy.github.io/piper-voices/) repo on Hugging Face and place at the paths configured in `config/settings.py`. |
| **Faster‑Whisper** | `models\whisper\base.en` (or `medium.en`, etc.) | Whisper model cached by `faster-whisper` on first use. Set `WHISPER_DOWNLOAD_ROOT` in `config/settings.py` (default: `PROJECT_ROOT/models/whisper`) to centralise caching. On subsequent runs the model is loaded from cache, requiring no network. |

> **Note** – The first time Whisper or Piper runs it may download the model from Hugging Face. After the cache exists everything works offline. To avoid any network at first run you can manually download the model archives and put them under the `models/` folder before starting JARVIS.

### 4. Optional: Windows Startup Shortcut
JARVIS can be configured to start automatically with Windows. This feature is **disabled by default**.

```powershell
# Enable the shortcut (runs the build‑in manager)
python -c "from startup import StartupShortcutManager; mgr = StartupShortcutManager(); mgr.set_enabled(True)"
```
To disable later:
```powershell
python -c "from startup import StartupShortcutManager; mgr = StartupShortcutManager(); mgr.set_enabled(False)"
```

The manager creates a `.lnk` shortcut in the Windows Startup folder that launches `python main.py` (or the frozen `JARVIS.exe` if you build an executable; see the PyInstaller section below).

### 5. Launch JARVIS
```powershell
python main.py
```
The first run will:
- Initialise the GUI and system checks
- Configure JSON logging to `data/logs/jarvis.log`
- Load the configured AI model (if Ollama is not reachable, the UI will report “Offline” and voice input will use the offline fallback)

### 6. Using JARVIS
- **Text input**: type a message and press **Send**, or press **Enter**.
- **Push‑to‑talk**: click the **Mic (Record 5s)** button; speak, then release.
- **Hands‑free** (optional): click **Hands‑free (jarvis): Off** to enable wake‑word detection. When the configured wake word is heard, JARVIS will start listening, transcribe, send the text to the AI, and speak the response. Press **Stop / Cancel** to end the current session.
- **Microphone mute**: click **Microphone: Unmuted** to toggle mute; when muted the microphone is completely disabled.
- **Memory**: use **Inspect Memory**, **Delete Memory**, and **Backup Memory** to view, remove, or back up stored preferences, projects, frequent apps, and conversation history.
- **Automation**: ask JARVIS to “open notepad”, “type hello”, “take a screenshot”, etc.; sensitive actions will prompt for desktop approval.

### 7. Building a Windows Executable with PyInstaller (optional)
If you want a standalone `.exe` that can run without a Python installation:

```powershell
# Install PyInstaller (once)
python -m pip install pyinstaller

# Build the executable (run from the project root)
python -m PyInstaller --noconfirm --clean jarvis.spec
```
A `jarvis.spec` file is provided in the repository with the correct hidden imports, data paths, and frozen‑mode handling. The resulting executable will be in the `dist/` folder. The shortcut manager works with the executable as well (`sys.executable` resolves to the exe path).

### 8. Offline Verification
- Confirm that no network traffic is generated after the initial model cache is present.
- Run `python -c "from security.permission_manager import PermissionManager; pm = PermissionManager()"`. No external calls should occur.
- Check `data/logs/jarvis.log` – it should contain only JSON‑structured entries local to the machine.

## Troubleshooting
| Symptom | Likely Cause | Fix |
|---|---|---|
| “No module named ‘PySide6’” | Dependencies not installed | Re‑run `pip install -r requirements.txt` |
| “Piper voice model not found” | TTS model files missing or at wrong paths | Place `en_US-lessac-medium.onnx` and `.json` under `models/piper/` as shown above |
| “Wake‑word model not found” | Wake‑word `.tflite`/`.onnx` missing | Place `hey_jarvis.tflite`/`.onnx` under `models/wake/` or enable `WAKE_WORD_ENABLED = True` only after the file exists |
| “Ollama not reachable” | Ollama service not running or model not pulled | Start `ollama serve` and `ollama pull llama3.2:3b`; or keep JARVIS in offline mode (text‑only) |
| “Start‑with‑Windows fails” | Not on Windows or shortcut already locked by admin | Run PowerShell as admin and manually create/remove the `.lnk` in `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup` |
| Log file empty or missing | Logging not initialised (e.g., run from a different CWD) | Always launch from the project root folder (`C:\Users\Dell\Desktop\Jarvis`) or use the provided `python main.py` shortcut |

## Offline and Paid‑API Guarantee
- **No paid API keys** are required anywhere in the source code; the only external service is optional Ollama (`http://localhost:11434`) which runs locally.
- **Whisper** and **Piper** models are downloaded once from Hugging Face (free) and then cached locally.
- **Wake‑word** uses the open‑source `openWakeWord` package with a user‑provided model file; no cloud involvement.
- All automation, memory, and permission handling is entirely local.

---
*End of Installation Guide*