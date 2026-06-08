from __future__ import annotations

import json
import re
from sqlite3 import Row
from typing import Any

from .llm_ollama import OllamaClient, OllamaError


RECOMMENDATIONS = {"postuler", "a_creuser", "faible_priorite"}
MAX_RESUME_CHARS = 7000
MAX_DESCRIPTION_CHARS = 9000


def _keywords(text: str) -> set[str]:
    stopwords = {
        "avec",
        "dans",
        "des",
        "les",
        "pour",
        "une",
        "vous",
        "your",
        "and",
        "the",
        "that",
        "will",
        "nous",
        "notre",
        "sur",
        "aux",
        "de",
        "la",
        "le",
        "du",
        "en",
        "un",
        "au",
    }
    return {
        word.lower()
        for word in re.findall(r"[A-Za-zÀ-ÿ0-9+#.-]{3,}", text)
        if word.lower() not in stopwords
    }


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [line.strip("- ").strip() for line in value.splitlines() if line.strip()]
    return []


def _recommendation_from_score(score: int) -> str:
    if score >= 75:
        return "postuler"
    if score >= 50:
        return "a_creuser"
    return "faible_priorite"


def fallback_score(job: Row | dict[str, str], resume_text: str, reason: str = "") -> dict[str, object]:
    description = str(job["description"] or "")
    resume_keywords = _keywords(resume_text)
    job_keywords = _keywords(description)
    overlap = sorted(resume_keywords & job_keywords)
    missing = sorted(job_keywords - resume_keywords)[:12]
    score = min(95, max(20, int((len(overlap) / max(len(job_keywords), 1)) * 100) + 25))
    return normalize_analysis(
        {
            "score": score,
            "recommendation": _recommendation_from_score(score),
            "summary": "Analyse de repli locale basee sur le recouvrement de mots-cles.",
            "strengths": overlap[:8] or ["Competences transferables detectees dans le CV."],
            "weaknesses": missing[:8] or ["Peu d'ecarts evidents detectes par l'analyse locale."],
            "missing_keywords": missing[:8],
            "cv_advice": [
                "Reprendre le vocabulaire exact de l'offre uniquement quand il correspond a une experience reelle.",
                "Mettre en avant des resultats mesurables proches des responsabilites du poste.",
            ],
            "cover_letter_angles": [
                "Insister sur les competences communes entre le CV et l'offre.",
                "Rester concret et demander un echange pour valider l'adequation.",
            ],
            "risks": ["Analyse moins fine car Ollama n'a pas ete utilise."],
            "fallback_used": True,
            "fallback_reason": reason or "Ollama indisponible ou JSON invalide",
        },
        fallback_reason=reason,
    )


def extract_json_object(text: str) -> dict[str, object]:
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    candidate = fenced.group(1) if fenced else text.strip()
    if "{" in candidate and "}" in candidate:
        candidate = candidate[candidate.find("{") : candidate.rfind("}") + 1]
    parsed = json.loads(candidate)
    if not isinstance(parsed, dict):
        raise ValueError("Ollama JSON root must be an object")
    return parsed


def normalize_analysis(parsed: dict[str, object], *, raw_text: str = "", fallback_reason: str = "") -> dict[str, object]:
    try:
        score = int(parsed.get("score", 0) or 0)
    except (TypeError, ValueError):
        score = 0
    score = max(0, min(100, score))
    recommendation = str(parsed.get("recommendation") or _recommendation_from_score(score)).strip()
    recommendation = recommendation.replace("à", "a").replace("é", "e").replace(" ", "_").replace("-", "_")
    if recommendation not in RECOMMENDATIONS:
        recommendation = _recommendation_from_score(score)

    analysis = {
        "score": score,
        "recommendation": recommendation,
        "summary": str(parsed.get("summary") or "").strip(),
        "strengths": _as_list(parsed.get("strengths")),
        "weaknesses": _as_list(parsed.get("weaknesses")),
        "missing_keywords": _as_list(parsed.get("missing_keywords") or parsed.get("keywords")),
        "cv_advice": _as_list(parsed.get("cv_advice")),
        "cover_letter_angles": _as_list(parsed.get("cover_letter_angles")),
        "risks": _as_list(parsed.get("risks")),
        "fallback_used": bool(parsed.get("fallback_used", False)),
        "fallback_reason": str(parsed.get("fallback_reason") or fallback_reason).strip(),
    }
    if raw_text:
        analysis["raw_response"] = raw_text[:4000]
    if not analysis["summary"]:
        analysis["summary"] = "Analyse structuree generee pour comparer le CV et l'offre."
    return analysis


def analysis_to_markdown(job: Row | dict[str, object], analysis: dict[str, object]) -> str:
    def bullet(items: object) -> str:
        values = _as_list(items)
        return "\n".join(f"- {item}" for item in values) if values else "- Aucun element notable."

    fallback_note = ""
    if analysis.get("fallback_used"):
        reason = str(analysis.get("fallback_reason") or "Ollama indisponible ou reponse invalide").rstrip(".")
        fallback_note = (
            "\n\n> Analyse generee avec le fallback local. "
            f"Raison: {reason}. Relancez avec Ollama pour une evaluation plus fine.\n"
        )

    return f"""# Analyse - {job['company']} / {job['title']}

Score: **{analysis.get('score', 0)}/100**

Recommandation: **{analysis.get('recommendation', 'a_creuser')}**

## Resume du fit

{analysis.get('summary', '')}

## Points forts

{bullet(analysis.get('strengths'))}

## Points faibles

{bullet(analysis.get('weaknesses'))}

## Mots-cles manquants

{bullet(analysis.get('missing_keywords'))}

## Conseils CV rapides

{bullet(analysis.get('cv_advice'))}

## Angles pour la lettre

{bullet(analysis.get('cover_letter_angles'))}

## Risques

{bullet(analysis.get('risks'))}{fallback_note}
"""


def build_scoring_prompt(job: Row, resume_text: str) -> str:
    return f"""
Tu es un assistant local de recherche d'emploi. Compare le CV et l'offre.
Reponds uniquement avec un objet JSON valide, sans Markdown, sans commentaire.

Schema obligatoire:
{{
  "score": 0,
  "recommendation": "postuler | a_creuser | faible_priorite",
  "summary": "",
  "strengths": [],
  "weaknesses": [],
  "missing_keywords": [],
  "cv_advice": [],
  "cover_letter_angles": [],
  "risks": []
}}

Contraintes:
- score est un entier entre 0 et 100.
- recommendation doit etre exactement une des valeurs: postuler, a_creuser, faible_priorite.
- N'invente aucune experience absente du CV.
- Ecris en francais.

CV:
{resume_text[:MAX_RESUME_CHARS]}

Offre:
Titre: {job['title']}
Entreprise: {job['company']}
Lieu: {job['location']}
Source: {job['source']}
Description:
{str(job['description'])[:MAX_DESCRIPTION_CHARS]}
""".strip()


def score_job(job: Row, resume_text: str, client: OllamaClient | None) -> dict[str, object]:
    if client is None:
        print("Scoring: client Ollama non configure, fallback local.")
        return fallback_score(job, resume_text, "client Ollama non configure")

    prompt = build_scoring_prompt(job, resume_text)
    try:
        raw = client.generate(prompt, format_json=True)
        return normalize_analysis(extract_json_object(raw), raw_text=raw)
    except (OllamaError, json.JSONDecodeError, ValueError) as exc:
        print(f"Scoring: fallback local pour job #{job['id']} ({exc})")
        return fallback_score(job, resume_text, str(exc))
