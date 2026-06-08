from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import PROJECT_ROOT


PROFILE_PATH = PROJECT_ROOT / "data" / "inbox" / "profile.json"

DEFAULT_PROFILE: dict[str, Any] = {
    "first_name": "",
    "target_role": "",
    "target_location": "",
    "job_types": [],
    "business_keywords": [],
    "experience_level": "",
    "main_skills": [],
    "target_sectors": [],
    "avoid_sectors": [],
    "constraints": {
        "remote": False,
        "hybrid": True,
        "full_time": True,
        "alternance": False,
        "internship": False,
        "cdi": True,
        "cdd": False,
    },
}


def get_profile(path: Path = PROFILE_PATH) -> dict[str, Any]:
    if not path.exists():
        return dict(DEFAULT_PROFILE)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return dict(DEFAULT_PROFILE)
    profile = dict(DEFAULT_PROFILE)
    profile.update(loaded if isinstance(loaded, dict) else {})
    profile["constraints"] = {**DEFAULT_PROFILE["constraints"], **profile.get("constraints", {})}
    return profile


def save_profile(profile: dict[str, Any], path: Path = PROFILE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")


def _list_values(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [part.strip() for part in value.replace("\n", ",").split(",") if part.strip()]
    return []


def build_search_query_from_profile(profile: dict[str, Any]) -> str:
    parts: list[str] = []
    role = str(profile.get("target_role") or "").strip()
    if role:
        parts.append(role)
    skills = _list_values(profile.get("main_skills"))
    if not skills:
        skills = _list_values(profile.get("business_keywords"))
    for value in skills[:2]:
        if value.lower() not in {part.lower() for part in parts}:
            parts.append(value)
    return " ".join(parts).strip() or "data analyst"


def profile_to_resume_context(profile: dict[str, Any]) -> str:
    return "\n".join(
        [
            "# Profil de recherche",
            f"Prenom: {profile.get('first_name', '')}",
            f"Metier recherche: {profile.get('target_role', '')}",
            f"Localisation recherchee: {profile.get('target_location', '')}",
            f"Types de poste: {', '.join(_list_values(profile.get('job_types')))}",
            f"Mots-cles metier: {', '.join(_list_values(profile.get('business_keywords')))}",
            f"Niveau d'experience: {profile.get('experience_level', '')}",
            f"Competences principales: {', '.join(_list_values(profile.get('main_skills')))}",
            f"Secteurs souhaites: {', '.join(_list_values(profile.get('target_sectors')))}",
            f"Secteurs a eviter: {', '.join(_list_values(profile.get('avoid_sectors')))}",
        ]
    )
