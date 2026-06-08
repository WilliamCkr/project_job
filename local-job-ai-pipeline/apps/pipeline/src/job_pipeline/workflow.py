from __future__ import annotations

import json
import shutil
from pathlib import Path
from sqlite3 import Row

from .config import Settings
from .cover_letter import generate_cover_letter, generate_cover_letter_short
from .db import (
    get_job,
    list_filtered_jobs,
    mark_outputs_cleaned,
    mark_response_generated,
)
from .llm_ollama import OllamaClient
from .resume_advice import generate_resume_advice
from .scorer import analysis_to_markdown


def safe_slug(value: str, max_length: int = 90) -> str:
    cleaned = "".join(char.lower() if char.isalnum() else "-" for char in value)
    parts = [part for part in cleaned.split("-") if part]
    slug = "-".join(parts)[:max_length].strip("-")
    return slug or "job"


def output_dir_for_job(settings: Settings, job: Row | dict[str, object]) -> Path:
    return settings.output_dir / safe_slug(f"{job['company']}_{job['title']}")


def load_analysis(job: Row | dict[str, object]) -> dict[str, object]:
    raw = job["analysis_json"] or "{}"
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def write_job_markdown(path: Path, job: Row | dict[str, object]) -> None:
    path.write_text(
        f"""# Offre - {job['company']} / {job['title']}

- Titre: {job['title']}
- Entreprise: {job['company']}
- Localisation: {job['location'] or ''}
- URL: {job['url'] or ''}
- Source: {job['source'] or ''}
- Date trouvee: {job['date_found'] or ''}
- Statut: {job['status']}

## Description

{job['description'] or ''}
""",
        encoding="utf-8",
    )


def write_analysis_outputs(settings: Settings, job: Row | dict[str, object]) -> Path:
    output_dir = output_dir_for_job(settings, job)
    output_dir.mkdir(parents=True, exist_ok=True)
    analysis = load_analysis(job)
    write_job_markdown(output_dir / "job.md", job)
    (output_dir / "analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "analysis.md").write_text(analysis_to_markdown(job, analysis), encoding="utf-8")
    return output_dir


def generate_response_for_job(
    settings: Settings,
    job_id: int,
    resume_text: str,
    *,
    client: OllamaClient | None = None,
) -> Path:
    row = get_job(settings.db_path, job_id)
    if row is None:
        raise ValueError(f"Offre introuvable: id={job_id}")
    output_dir = write_analysis_outputs(settings, row)
    analysis = load_analysis(row)
    if client is None:
        client = OllamaClient(settings=settings)
    (output_dir / "cover_letter.md").write_text(
        generate_cover_letter(row, resume_text, client, analysis),
        encoding="utf-8",
    )
    (output_dir / "cover_letter_short.md").write_text(
        generate_cover_letter_short(row, resume_text, client, analysis),
        encoding="utf-8",
    )
    (output_dir / "resume_advice.md").write_text(
        generate_resume_advice(row, resume_text, client, analysis),
        encoding="utf-8",
    )
    mark_response_generated(settings.db_path, job_id)
    return output_dir


def clean_outputs_for_job(settings: Settings, job_id: int) -> bool:
    row = get_job(settings.db_path, job_id)
    if row is None:
        raise ValueError(f"Offre introuvable: id={job_id}")
    output_dir = output_dir_for_job(settings, row)
    removed = False
    if output_dir.exists():
        shutil.rmtree(output_dir)
        removed = True
    mark_outputs_cleaned(settings.db_path, job_id)
    return removed


def clean_outputs_for_rejected_jobs(settings: Settings, *, only_non_favorites: bool = True) -> dict[str, int]:
    rows = list_filtered_jobs(settings.db_path, statuses=["rejected", "archived"])
    cleaned = 0
    skipped = 0
    for row in rows:
        if only_non_favorites and row["is_favorite"]:
            skipped += 1
            continue
        clean_outputs_for_job(settings, int(row["id"]))
        cleaned += 1
    return {"cleaned": cleaned, "skipped": skipped}
