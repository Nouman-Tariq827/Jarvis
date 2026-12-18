"""Basic connectivity test for the local Ollama integration.

This test sends a real prompt to the local Ollama API.
If Ollama is not installed/running, it reports a handled connection error.
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.ollama_client import OllamaClient, OllamaConnectionError, OllamaError

def main() -> int:
    client = OllamaClient()
    prompt = "Reply with one short sentence: say hello from local JARVIS."

    print(f"Model: {client.model}")
    print(f"Endpoint: {client.generate_url}")

    if not client.is_available():
        print("STATUS: Ollama service not reachable at localhost:11434.")
        print("Handled gracefully: start Ollama and pull the model, then rerun this test.")
        print("Suggested commands:")
        print("  ollama serve")
        print(f"  ollama pull {client.model}")
        return 0

    try:
        response = client.generate(prompt)
    except OllamaConnectionError as e:
        print(f"STATUS: Connection error (handled). {e}")
        return 0
    except OllamaError as e:
        print(f"STATUS: Ollama error (handled). {e}")
        return 1

    print("STATUS: Response received.")
    print(f"AI response: {response}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
