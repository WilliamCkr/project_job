from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[4]


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _env(name: str, default: str) -> str:
    file_values = _read_env_file(PROJECT_ROOT / ".env")
    return os.environ.get(name, file_values.get(name, default))


def _resolve_project_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def database_path(database_url: str) -> Path:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        raise ValueError("Only sqlite:/// DATABASE_URL values are supported for now.")
    return _resolve_project_path(database_url.removeprefix(prefix))


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str = _env("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_model: str = _env("OLLAMA_MODEL", "qwen3:8b")
    database_url: str = _env("DATABASE_URL", "sqlite:///data/sqlite/jobs.db")
    user_language: str = _env("USER_LANGUAGE", "fr")
    output_dir: Path = _resolve_project_path(_env("OUTPUT_DIR", "data/outputs"))

    @property
    def db_path(self) -> Path:
        return database_path(self.database_url)


def get_settings() -> Settings:
    return Settings()
