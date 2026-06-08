from __future__ import annotations

import json
import re
from sqlite3 import Row

from .llm_ollama import OllamaClient, OllamaError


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
    }
    return {
        word.lower()
        for word in re.findall(r"[A-Za-zÀ-ÿ0-9+#.-]{3,}", text)
        if word.lower() not in stopwords
    }


def fallback_score(job: Row | dict[str, str], resume_text: str, reason: str = "") -> dict[str, object]:
    description = str(job["description"] or "")
    resume_keywords = _keywords(resume_text)
    job_keywords = _keywords(description)
    overlap = sorted(resume_keywords & job_keywords)
    missing = sorted(job_keywords - resume_keywords)[:12]
    score = min(95, max(20, int((len(overlap) / max(len(job_keywords), 1)) * 100) + 25))
    recommendation = "postuler" if score >= 75 else "à creuser" if score >= 50 else "faible priorité"
    note = f"\n\n> Analyse de repli hors ligne: {reason}" if reason else ""
    return {
        "score": score,
        "recommendation": recommendation,
        "strengths": overlap[:8] or ["Quelques compétences transférables détectées dans le CV."],
        "weaknesses": missing[:8] or ["Peu d'écarts évidents détectés par l'analyse locale."],
        "keywords": missing[:8],
        "analysis_markdown": (
            f"# Analyse - {job['company']} / {job['title']}\n\n"
            f"Score estimé: **{score}/100**\n\n"
            f"Recommandation: **{recommendation}**\n\n"
            "Cette analyse utilise un calcul lexical local. Relancez avec Ollama pour une analyse plus fine."
            f"{note}\n"
        ),
    }


def _extract_json(text: str) -> dict[str, object]:
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    candidate = fenced.group(1) if fenced else text
    if "{" in candidate and "}" in candidate:
        candidate = candidate[candidate.find("{") : candidate.rfind("}") + 1]
    parsed = json.loads(candidate)
    if not isinstance(parsed, dict):
        raise ValueError("Expected a JSON object")
    return parsed


def _normalize_analysis(parsed: dict[str, object], raw_text: str) -> dict[str, object]:
    def as_list(value: object) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [line.strip("- ").strip() for line in value.splitlines() if line.strip()]
        return []

    score = int(parsed.get("score", 0) or 0)
    return {
        "score": max(0, min(100, score)),
        "recommendation": str(parsed.get("recommendation", "à creuser")),
        "strengths": as_list(parsed.get("strengths") or parsed.get("points_forts")),
        "weaknesses": as_list(parsed.get("weaknesses") or parsed.get("points_faibles")),
        "keywords": as_list(parsed.get("keywords") or parsed.get("mots_cles")),
        "analysis_markdown": str(parsed.get("analysis_markdown") or raw_text).strip(),
    }


def score_job(job: Row, resume_text: str, client: OllamaClient | None) -> dict[str, object]:
    if client is None:
        return fallback_score(job, resume_text, "client Ollama non configuré")

    prompt = f"""
Tu es un assistant local de recherche d'emploi. Analyse l'adéquation entre ce CV et cette offre.
Réponds uniquement en JSON valide avec les clés:
score (nombre 0-100), recommendation ("postuler", "à creuser" ou "faible priorité"),
strengths (liste), weaknesses (liste), keywords (liste de mots-clés à ajouter au CV),
analysis_markdown (analyse courte en français au format Markdown).

CV:
{resume_text[:8000]}

Offre:
Titre: {job['title']}
Entreprise: {job['company']}
Lieu: {job['location']}
Description:
{str(job['description'])[:10000]}
""".strip()

    try:
        raw = client.generate(prompt)
        return _normalize_analysis(_extract_json(raw), raw)
    except (OllamaError, json.JSONDecodeError, ValueError) as exc:
        return fallback_score(job, resume_text, str(exc))
