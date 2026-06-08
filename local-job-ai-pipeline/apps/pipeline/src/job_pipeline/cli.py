from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from .config import PROJECT_ROOT, Settings, get_settings
from .cover_letter import generate_cover_letter, generate_cover_letter_short
from .db import (
    VALID_STATUSES,
    get_jobs_to_score,
    init_db,
    list_jobs,
    list_scored_jobs,
    update_job_analysis,
    update_job_status,
    upsert_jobs,
)
from .jobspy_adapter import JobSpyUnavailable, fetch_jobs_to_csv
from .llm_ollama import OllamaClient
from .normalizer import normalize_csv
from .profile import get_profile, profile_to_resume_context
from .resume_advice import generate_resume_advice
from .scorer import analysis_to_markdown, score_job


def safe_slug(value: str, max_length: int = 90) -> str:
    cleaned = "".join(char.lower() if char.isalnum() else "-" for char in value)
    parts = [part for part in cleaned.split("-") if part]
    slug = "-".join(parts)[:max_length].strip("-")
    return slug or "job"


def resolve_project_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    if path.exists():
        return path
    return PROJECT_ROOT / path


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
    print(f"SQLite pret: {settings.db_path}")


def cmd_fetch_jobs(args: argparse.Namespace) -> int:
    output = resolve_project_path(args.output)
    try:
        path = fetch_jobs_to_csv(
            query=args.query,
            location=args.location,
            results=args.results,
            country=args.country,
            hours_old=args.hours_old,
            site=args.site,
            output_csv=output,
        )
    except JobSpyUnavailable as exc:
        print(str(exc))
        print("Fallback possible: placez un CSV manuel dans data/inbox/jobs.csv puis lancez import-csv ou run-all.")
        return 0
    except Exception as exc:
        print(f"JobSpy n'a pas pu recuperer les offres: {exc}")
        print("Fallback possible: placez un CSV manuel dans data/inbox/jobs.csv puis lancez import-csv ou run-all.")
        return 0
    print(f"Offres JobSpy ecrites: {path}")
    return 0


def cmd_import_csv(settings: Settings, csv_path: Path) -> None:
    path = resolve_project_path(csv_path)
    jobs = normalize_csv(path)
    count = upsert_jobs(settings.db_path, jobs)
    print(f"{count} offre(s) importee(s) ou mise(s) a jour dans {settings.db_path}")


def cmd_list_jobs(settings: Settings) -> None:
    rows = list_jobs(settings.db_path)
    if not rows:
        print("Aucune offre en base.")
        return
    for row in rows:
        score = row["score"] if row["score"] is not None else "-"
        print(
            f"#{row['id']} [{row['status']}] {row['company']} - {row['title']} "
            f"({row['location'] or 'lieu non precise'}) score={score} recommendation={row['recommendation'] or '-'}"
        )


def cmd_score(settings: Settings, include_scored: bool = False) -> None:
    resume_text = read_resume()
    profile_context = profile_to_resume_context(get_profile())
    if profile_context.strip():
        resume_text = f"{profile_context}\n\n# CV\n{resume_text}"
    client = get_client(settings)
    jobs = get_jobs_to_score(settings.db_path, include_scored=include_scored)
    if not jobs:
        print("Aucune offre a scorer.")
        return
    for job in jobs:
        analysis = score_job(job, resume_text, client)
        update_job_analysis(settings.db_path, int(job["id"]), analysis)
        print(f"#{job['id']} {job['company']} / {job['title']}: {analysis['score']}/100 - {analysis['recommendation']}")


def _job_output_dir(settings: Settings, company: str, title: str) -> Path:
    return settings.output_dir / safe_slug(f"{company}_{title}")


def _load_analysis(job: object) -> dict[str, object]:
    raw = job["analysis_json"] or "{}"
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = {}
    return parsed if isinstance(parsed, dict) else {}


def _write_job_markdown(path: Path, job: object) -> None:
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


def cmd_generate_letters(settings: Settings) -> None:
    resume_text = read_resume()
    client = get_client(settings)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    jobs = list_scored_jobs(settings.db_path)
    if not jobs:
        print("Aucune offre analysee. Lancez d'abord score ou run-all.")
        return
    for job in jobs:
        analysis = _load_analysis(job)
        output_dir = _job_output_dir(settings, str(job["company"]), str(job["title"]))
        output_dir.mkdir(parents=True, exist_ok=True)
        _write_job_markdown(output_dir / "job.md", job)
        (output_dir / "analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
        (output_dir / "analysis.md").write_text(analysis_to_markdown(job, analysis), encoding="utf-8")
        (output_dir / "cover_letter.md").write_text(
            generate_cover_letter(job, resume_text, client, analysis),
            encoding="utf-8",
        )
        (output_dir / "cover_letter_short.md").write_text(
            generate_cover_letter_short(job, resume_text, client, analysis),
            encoding="utf-8",
        )
        (output_dir / "resume_advice.md").write_text(
            generate_resume_advice(job, resume_text, client, analysis),
            encoding="utf-8",
        )
        print(f"Sorties ecrites: {output_dir}")


def cmd_set_status(settings: Settings, job_id: int, status: str) -> None:
    update_job_status(settings.db_path, job_id, status)
    print(f"Statut mis a jour: job #{job_id} -> {status}")


def _ensure_example_inputs(input_path: Path | None) -> Path:
    if input_path is not None:
        return resolve_project_path(input_path)
    jobs_csv = PROJECT_ROOT / "data/inbox/jobs.csv"
    if not jobs_csv.exists():
        example = PROJECT_ROOT / "data/inbox/jobs.example.csv"
        if example.exists():
            jobs_csv.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(example, jobs_csv)
            print(f"Exemple copie vers {jobs_csv}")
    resume = PROJECT_ROOT / "data/inbox/resume.md"
    if not resume.exists():
        example_resume = PROJECT_ROOT / "data/inbox/resume.example.md"
        if example_resume.exists():
            shutil.copyfile(example_resume, resume)
            print(f"Exemple copie vers {resume}")
    return jobs_csv


def cmd_run_all(settings: Settings, input_path: Path | None) -> None:
    jobs_csv = _ensure_example_inputs(input_path)
    cmd_init_db(settings)
    cmd_import_csv(settings, jobs_csv)
    cmd_score(settings, include_scored=True)
    cmd_generate_letters(settings)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pipeline local de recherche d'emploi avec Ollama.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init-db")

    fetch_parser = subparsers.add_parser("fetch-jobs")
    fetch_parser.add_argument("--query", required=True)
    fetch_parser.add_argument("--location", default="")
    fetch_parser.add_argument("--results", type=int, default=20)
    fetch_parser.add_argument("--country", default="france")
    fetch_parser.add_argument("--hours-old", type=int, default=None)
    fetch_parser.add_argument("--site", action="append", help="Site JobSpy, repetable ou separe par virgule.")
    fetch_parser.add_argument("--output", type=Path, default=Path("data/inbox/jobs_fetched.csv"))

    import_parser = subparsers.add_parser("import-csv")
    import_parser.add_argument("csv_path", type=Path)

    subparsers.add_parser("list-jobs")

    score_parser = subparsers.add_parser("score")
    score_parser.add_argument("--all", action="store_true", help="Re-scorer aussi les offres deja analysees.")

    subparsers.add_parser("generate-letters")

    status_parser = subparsers.add_parser("set-status")
    status_parser.add_argument("--job-id", type=int, required=True)
    status_parser.add_argument("--status", required=True, choices=sorted(VALID_STATUSES))

    run_parser = subparsers.add_parser("run-all")
    run_parser.add_argument("--input", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.command == "init-db":
        cmd_init_db(settings)
    elif args.command == "fetch-jobs":
        return cmd_fetch_jobs(args)
    elif args.command == "import-csv":
        cmd_import_csv(settings, args.csv_path)
    elif args.command == "list-jobs":
        cmd_list_jobs(settings)
    elif args.command == "score":
        cmd_score(settings, include_scored=args.all)
    elif args.command == "generate-letters":
        cmd_generate_letters(settings)
    elif args.command == "set-status":
        cmd_set_status(settings, args.job_id, args.status)
    elif args.command == "run-all":
        cmd_run_all(settings, args.input)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
