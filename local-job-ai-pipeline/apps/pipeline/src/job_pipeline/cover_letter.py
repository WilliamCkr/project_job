from __future__ import annotations

from sqlite3 import Row

from .llm_ollama import OllamaClient, OllamaError


def fallback_cover_letter(job: Row, resume_text: str) -> str:
    return f"""# Lettre de motivation - {job['company']} / {job['title']}

Madame, Monsieur,

Je vous propose ma candidature pour le poste de **{job['title']}** au sein de **{job['company']}**.
Votre offre retient mon attention par son contexte, ses responsabilités et les compétences attendues.

Mon parcours présente plusieurs points de convergence avec le poste, notamment les expériences et compétences détaillées dans mon CV. Je serais heureux d'échanger avec vous pour préciser comment je peux contribuer concrètement à vos objectifs.

Cordialement,

_Lettre générée en mode repli local. À relire, personnaliser et valider manuellement avant tout envoi._
"""


def generate_cover_letter(job: Row, resume_text: str, client: OllamaClient | None) -> str:
    if client is None:
        return fallback_cover_letter(job, resume_text)
    prompt = f"""
Rédige une lettre de motivation en français, au format Markdown, pour cette offre.
Ton: professionnel, concret, sobre. Ne prétends pas connaître des informations absentes du CV.
Ajoute une note finale demandant une relecture humaine avant envoi.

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
        return client.generate(prompt)
    except OllamaError:
        return fallback_cover_letter(job, resume_text)
