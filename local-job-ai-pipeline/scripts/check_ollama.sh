#!/usr/bin/env bash
set -u

BASE_URL="${OLLAMA_BASE_URL:-http://localhost:11434}"

echo "Vérification Ollama sur ${BASE_URL}"

if ! command -v curl >/dev/null 2>&1; then
  echo "Erreur: curl est requis pour ce script."
  exit 1
fi

if ! curl -fsS "${BASE_URL}/api/tags" >/tmp/ollama-tags.json; then
  echo "Erreur: Ollama ne répond pas sur ${BASE_URL}."
  echo "Démarrez Ollama, puis vérifiez: ollama list"
  exit 1
fi

echo "Ollama répond. Modèles disponibles:"
if command -v python >/dev/null 2>&1; then
  python - <<'PY'
import json
from pathlib import Path

data = json.loads(Path("/tmp/ollama-tags.json").read_text(encoding="utf-8"))
models = data.get("models", [])
if not models:
    print("- aucun modèle détecté")
for model in models:
    print(f"- {model.get('name', 'modèle sans nom')}")
PY
else
  cat /tmp/ollama-tags.json
fi
