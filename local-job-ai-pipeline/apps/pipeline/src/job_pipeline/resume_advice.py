from __future__ import annotations

from sqlite3 import Row

from .llm_ollama import OllamaClient, OllamaError


def fallback_resume_advice(job: Row) -> str:
    keywords = str(job["keywords"] or "").splitlines()
    keyword_lines = "\n".join(f"- {keyword}" for keyword in keywords if keyword.strip()) or "- Aucun mot-clé manquant évident."
    return f"""# Conseils CV - {job['company']} / {job['title']}

## Mots-clés à vérifier

{keyword_lines}

## Adaptations suggérées

- Reprendre le vocabulaire exact de l'offre quand il correspond à une expérience réelle.
- Mettre en avant 2 à 3 résultats mesurables liés au poste.
- Supprimer les formulations génériques qui ne renforcent pas cette candidature.

_Conseils générés en mode repli local. Ne pas ajouter de compétence non maîtrisée._
"""


def generate_resume_advice(job: Row, resume_text: str, client: OllamaClient | None) -> str:
    if client is None:
        return fallback_resume_advice(job)
    prompt = f"""
Tu aides à adapter un CV à une offre, sans inventer d'expérience.
Rédige des conseils en français au format Markdown:
- résumé de l'adéquation
- mots-clés à intégrer seulement s'ils sont vrais
- sections du CV à renforcer
- formulation de 3 bullets possibles

CV:
{resume_text[:8000]}

Offre:
Titre: {job['title']}
Entreprise: {job['company']}
Description:
{str(job['description'])[:10000]}
""".strip()
    try:
        return client.generate(prompt)
    except OllamaError:
        return fallback_resume_advice(job)
