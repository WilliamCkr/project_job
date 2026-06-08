#!/usr/bin/env bash
set -euo pipefail

OLLAMA_BASE_URL="${OLLAMA_BASE_URL:-http://localhost:11434}"

echo "Verification Ollama sur ${OLLAMA_BASE_URL}"

python - "$OLLAMA_BASE_URL" <<'PY'
import json
import sys
import urllib.request

base_url = sys.argv[1].rstrip("/")

try:
    with urllib.request.urlopen(base_url + "/api/tags", timeout=5) as response:
        data = json.loads(response.read().decode("utf-8"))
except Exception as exc:
    print(f"Ollama ne repond pas: {exc}")
    print("Verifiez que Ollama est lance.")
    sys.exit(1)

print("Ollama repond. Modeles disponibles:")

models = data.get("models", [])
if not models:
    print("- aucun modele installe")
else:
    for model in models:
        print(f"- {model.get('name', 'modele inconnu')}")
PY
