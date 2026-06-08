from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from .config import PROJECT_ROOT, Settings, get_settings
from .cover_letter import generate_cover_letter
from .db import init_db, list_jobs, list_scored_jobs, update_job_score, upsert_jobs
from .llm_ollama import OllamaClient
from .normalizer import normalize_csv
from .resume_advice import generate_resume_advice
from .scorer import score_job


def safe_slug(value: str, max_length: int = 90) -> str:
    cleaned = "".join(char.lower() if char.isalnum() else "-" for char in value)
    parts = [part for part in cleaned.split("-") if part]
    slug = "-".join(parts)[:max_length].strip("-")
    return slug or "job"


def read_resume(path: Path | None = None) -> str:
    resume_path = path or (PROJECT_ROOT / "data/inbox/resume.md")
    if not resume_path.exists():
        example = PROJECT_ROOT / "data/inbox/resume.example.md"
        raise FileNotFoundError(f"CV introuvable: {resume_path}. Exemple disponible: {example}")
    return resume_path.read_text(encoding="utf-8")


def get_client(settings: Settings) -> OllamaClient:
    return OllamaClient(settings=settings)


def cmd_init_db(settings: Settings) -> None:
    init_db(settings.db_path)
    print(f"SQLite prêt: {settings.db_path}")


def cmd_import_csv(settings: Settings, csv_path: Path) -> None:
    jobs = normalize_csv(csv_path)
    count = upsert_jobs(settings.db_path, jobs)
    print(f"{count} offre(s) importée(s) dans {settings.db_path}")


def cmd_score(settings: Settings) -> None:
    resume_text = read_resume()
    client = get_client(settings)
    jobs = list_jobs(settings.db_path)
    for job in jobs:
        analysis = score_job(job, resume_text, client)
        update_job_score(settings.db_path, int(job["id"]), analysis)
        print(f"{job['company']} / {job['title']}: {analysis['score']}/100 - {analysis['recommendation']}")


def _job_output_dir(settings: Settings, company: str, title: str) -> Path:
    return settings.output_dir / safe_slug(f"{company}_{title}")


def cmd_generate_letters(settings: Settings) -> None:
    resume_text = read_resume()
    client = get_client(settings)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    jobs = list_scored_jobs(settings.db_path)
    for job in jobs:
        output_dir = _job_output_dir(settings, str(job["company"]), str(job["title"]))
        output_dir.mkdir(parents=True, exist_ok=True)
        analysis = str(job["analysis_markdown"] or "")
        (output_dir / "analysis.md").write_text(analysis, encoding="utf-8")
        (output_dir / "cover_letter.md").write_text(generate_cover_letter(job, resume_text, client), encoding="utf-8")
        (output_dir / "resume_advice.md").write_text(generate_resume_advice(job, resume_text, client), encoding="utf-8")
        print(f"Sorties écrites: {output_dir}")


def cmd_run_all(settings: Settings) -> None:
    jobs_csv = PROJECT_ROOT / "data/inbox/jobs.csv"
    if not jobs_csv.exists():
        example = PROJECT_ROOT / "data/inbox/jobs.example.csv"
        if example.exists():
            jobs_csv.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(example, jobs_csv)
            print(f"Exemple copié vers {jobs_csv}")
    resume = PROJECT_ROOT / "data/inbox/resume.md"
    if not resume.exists():
        example_resume = PROJECT_ROOT / "data/inbox/resume.example.md"
        if example_resume.exists():
            shutil.copyfile(example_resume, resume)
            print(f"Exemple copié vers {resume}")
    cmd_init_db(settings)
    cmd_import_csv(settings, jobs_csv)
    cmd_score(settings)
    cmd_generate_letters(settings)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pipeline local de recherche d'emploi avec Ollama.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init-db")
    import_parser = subparsers.add_parser("import-csv")
    import_parser.add_argument("csv_path", type=Path)
    subparsers.add_parser("score")
    subparsers.add_parser("generate-letters")
    subparsers.add_parser("run-all")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.command == "init-db":
        cmd_init_db(settings)
    elif args.command == "import-csv":
        cmd_import_csv(settings, args.csv_path)
    elif args.command == "score":
        cmd_score(settings)
    elif args.command == "generate-letters":
        cmd_generate_letters(settings)
    elif args.command == "run-all":
        cmd_run_all(settings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
