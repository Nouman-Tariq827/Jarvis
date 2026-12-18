from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main() -> int:
    try:
        from interface.app import run_app
    except Exception as e:
        print("JARVIS desktop UI could not start.")
        print(f"Reason: {e}")
        print("Install dependencies with: .\\.venv\\Scripts\\pip install -r requirements.txt")
        return 1
    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
