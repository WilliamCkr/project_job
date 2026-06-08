from __future__ import annotations

from sqlite3 import Row

from .llm_ollama import OllamaClient, OllamaError


def _analysis_lines(analysis: dict[str, object] | None, key: str) -> str:
    if not analysis:
        return ""
    value = analysis.get(key, [])
    if isinstance(value, list):
        return "\n".join(f"- {item}" for item in value if str(item).strip())
    return str(value)


def fallback_cover_letter(job: Row, resume_text: str, analysis: dict[str, object] | None = None) -> str:
    angles = _analysis_lines(analysis, "cover_letter_angles")
    strengths = _analysis_lines(analysis, "strengths")
    return f"""# Lettre de motivation - {job['company']} / {job['title']}

Madame, Monsieur,

Je vous propose ma candidature pour le poste de **{job['title']}** au sein de **{job['company']}**. Votre offre retient mon attention par son contexte, les responsabilites decrites et les competences attendues.

Mon parcours presente plusieurs points de convergence avec le poste, notamment les elements suivants issus de l'analyse locale:

{strengths or "- Competences et experiences a rapprocher manuellement de l'offre."}

Pour personnaliser cette candidature, je recommande de construire la lettre autour de ces angles:

{angles or "- Contribution concrete, apprentissage rapide et adequation avec les priorites du poste."}

Je serais heureux d'echanger avec vous pour preciser comment mon experience peut contribuer concretement a vos objectifs.

Cordialement,

_Lettre generee localement. A relire, personnaliser et valider manuellement avant tout envoi._
"""


def fallback_cover_letter_short(job: Row, analysis: dict[str, object] | None = None) -> str:
    summary = str((analysis or {}).get("summary") or "mon profil presente plusieurs points de convergence avec votre besoin")
    return f"""# Lettre courte - {job['company']} / {job['title']}

Madame, Monsieur,

Je souhaite vous proposer ma candidature pour le poste de **{job['title']}** chez **{job['company']}**. Apres lecture de l'offre, {summary.lower()}.

Je peux apporter une contribution concrete en m'appuyant sur les competences deja presentes dans mon CV, tout en restant attentif aux priorites specifiques du poste. Je serais heureux d'echanger afin de verifier l'adequation entre votre besoin et mon parcours.

Cordialement,

_Version courte generee localement, a relire avant envoi._
"""


def generate_cover_letter(
    job: Row,
    resume_text: str,
    client: OllamaClient | None,
    analysis: dict[str, object] | None = None,
) -> str:
    if client is None:
        return fallback_cover_letter(job, resume_text, analysis)
    prompt = f"""
Redige une lettre de motivation en francais, au format Markdown, pour cette offre.
Contraintes:
- 250 a 400 mots maximum.
- Ton sobre, professionnel et concret.
- Ne pas inventer d'experience absente du CV.
- Personnaliser selon l'entreprise, le poste et les angles d'analyse.
- Finir par une invitation a echanger.

Analyse structuree:
{analysis or {}}

CV:
{resume_text[:7000]}

Offre:
Titre: {job['title']}
Entreprise: {job['company']}
Lieu: {job['location']}
Description:
{str(job['description'])[:9000]}
""".strip()
    try:
        return client.generate(prompt)
    except OllamaError:
        return fallback_cover_letter(job, resume_text, analysis)


def generate_cover_letter_short(
    job: Row,
    resume_text: str,
    client: OllamaClient | None,
    analysis: dict[str, object] | None = None,
) -> str:
    if client is None:
        return fallback_cover_letter_short(job, analysis)
    prompt = f"""
Redige une lettre de motivation courte en francais, au format Markdown.
Contraintes:
- 120 a 180 mots maximum.
- Ton sobre et professionnel.
- Ne pas inventer d'experience absente du CV.
- Adapter au poste et a l'entreprise.

Analyse structuree:
{analysis or {}}

CV:
{resume_text[:5000]}

Offre:
Titre: {job['title']}
Entreprise: {job['company']}
Description:
{str(job['description'])[:7000]}
""".strip()
    try:
        return client.generate(prompt)
    except OllamaError:
        return fallback_cover_letter_short(job, analysis)
