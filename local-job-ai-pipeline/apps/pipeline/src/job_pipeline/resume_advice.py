from __future__ import annotations

from sqlite3 import Row

from .llm_ollama import OllamaClient, OllamaError


def _bullets(values: object, fallback: str) -> str:
    if isinstance(values, list):
        items = [str(item).strip() for item in values if str(item).strip()]
    elif isinstance(values, str) and values.strip():
        items = [line.strip("- ").strip() for line in values.splitlines() if line.strip()]
    else:
        items = []
    return "\n".join(f"- {item}" for item in items) if items else f"- {fallback}"


def fallback_resume_advice(job: Row, analysis: dict[str, object] | None = None) -> str:
    analysis = analysis or {}
    return f"""# Conseils CV - {job['company']} / {job['title']}

## Resume du fit

{analysis.get('summary') or "Le fit doit etre valide manuellement a partir du CV et de l'offre."}

## Mots-cles a ajouter

{_bullets(analysis.get('missing_keywords'), "Aucun mot-cle manquant evident dans l'analyse locale.")}

## Lignes du CV a renforcer

{_bullets(analysis.get('cv_advice'), "Ajouter des resultats mesurables et reprendre le vocabulaire exact de l'offre quand il est vrai.")}

## Experiences a mettre en avant

{_bullets(analysis.get('strengths'), "Mettre en avant les experiences les plus proches des responsabilites du poste.")}

## Points a ne pas sur-vendre

{_bullets(analysis.get('risks'), "Ne pas ajouter de competence non maitrisee ni transformer une exposition ponctuelle en expertise.")}

## Profil LinkedIn court adapte

Professionnel oriente impact, avec un parcours a relier aux besoins du poste **{job['title']}** chez **{job['company']}**. Mettre en avant les competences reellement pratiquees, les resultats mesurables et les contextes proches de l'offre.

_Conseils generes localement. Toute adaptation doit rester fidele au parcours reel._
"""


def generate_resume_advice(
    job: Row,
    resume_text: str,
    client: OllamaClient | None,
    analysis: dict[str, object] | None = None,
) -> str:
    if client is None:
        return fallback_resume_advice(job, analysis)
    prompt = f"""
Tu aides a adapter un CV a une offre, sans inventer d'experience.
Redige en francais un fichier Markdown avec exactement ces sections:
- Resume du fit
- Mots-cles a ajouter
- Lignes du CV a renforcer
- Experiences a mettre en avant
- Points a ne pas sur-vendre
- Profil LinkedIn court adapte

Contraintes:
- Ne jamais suggerer d'ajouter une competence fausse.
- Formuler des conseils concrets et actionnables.
- Rester sobre.

Analyse structuree:
{analysis or {}}

CV:
{resume_text[:7000]}

Offre:
Titre: {job['title']}
Entreprise: {job['company']}
Description:
{str(job['description'])[:9000]}
""".strip()
    try:
        return client.generate(prompt)
    except OllamaError:
        return fallback_resume_advice(job, analysis)
