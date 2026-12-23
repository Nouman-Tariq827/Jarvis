# JARVIS (Local Windows AI Desktop Assistant)

## Objective
Build a fully local, free JARVIS-style AI desktop assistant for Windows 11 using Python 3.12.

## Core goals
- Run fully locally with no paid APIs and no cloud dependency for core features
- Support voice and text interaction
- Provide desktop automation and system assistance
- Keep user data private with local memory/storage
- Maintain a modular, testable Python codebase

## Project structure
- `config/` - configuration and settings
- `core/` - orchestration, command routing, app lifecycle
- `speech/` - wake-word, speech-to-text, and text-to-speech components
- `interface/` - CLI/GUI interaction layer
- `memory/` - local conversation/context storage
- `automation/` - Windows automation tasks
- `security/` - permissions, safety checks, secrets handling
- `tests/` - automated tests
- `main.py` - application entry point
- `requirements.txt` - Python dependencies

## Optional hands-free mode
- Uses local openWakeWord with a local model file; no cloud wake-word service is used.
- Hands-free starts off. Enable it with the `Hands-free (jarvis): Off` button or set `WAKE_WORD_ENABLED = True` in `config/settings.py`.
- Place a free openWakeWord `hey_jarvis` model at `models\wake\hey_jarvis.tflite`, or configure `WAKE_WORD_MODEL_PATH`.
- Wake-word audio frames are processed in memory and discarded. Recording starts only after detection and stops after silence or the configured maximum duration.
- Use `Microphone: Muted` for privacy, `Stop / Cancel` to interrupt, and the `Mic (Record 5s)` button for normal push-to-talk.
- Press the **Screenshot** button (or run the shortcut) to insert the text `[Screenshot]` into the chat; the local AI model can refer to this placeholder when generating a response.

## Setup status
- Project structure created
- Python virtual environment created (`.venv`)
- No AI models or unnecessary dependencies installed yet
