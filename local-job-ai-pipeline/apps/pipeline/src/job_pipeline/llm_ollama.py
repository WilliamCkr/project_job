from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .config import Settings


class OllamaError(RuntimeError):
    """Raised when Ollama cannot satisfy a generation request."""


@dataclass(frozen=True)
class OllamaClient:
    settings: Settings
    timeout_seconds: int = 120

    def generate(self, prompt: str) -> str:
        url = self.settings.ollama_base_url.rstrip("/") + "/api/generate"
        payload = {
            "model": self.settings.ollama_model,
            "prompt": prompt,
            "stream": False,
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            if exc.code == 404:
                raise OllamaError(
                    f"Le modèle Ollama '{self.settings.ollama_model}' est introuvable. "
                    f"Lancez: ollama pull {self.settings.ollama_model}"
                ) from exc
            raise OllamaError(f"Ollama a répondu avec HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise OllamaError(
                "Ollama ne répond pas. Vérifiez qu'il est lancé et accessible via "
                f"{self.settings.ollama_base_url}."
            ) from exc
        except json.JSONDecodeError as exc:
            raise OllamaError("Réponse Ollama illisible: JSON invalide.") from exc

        text = body.get("response")
        if not isinstance(text, str) or not text.strip():
            raise OllamaError("Réponse Ollama vide ou inattendue.")
        return text.strip()
