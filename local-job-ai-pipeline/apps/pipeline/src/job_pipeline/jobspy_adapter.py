from __future__ import annotations

import csv
from pathlib import Path
from typing import Sequence


class JobSpyUnavailable(RuntimeError):
    """Raised when the optional JobSpy dependency is not installed."""


def _normalize_sites(site: Sequence[str] | None) -> list[str] | str | None:
    if not site:
        return None
    values: list[str] = []
    for raw in site:
        values.extend(part.strip() for part in raw.split(",") if part.strip())
    if not values:
        return None
    return values if len(values) > 1 else values[0]


def fetch_jobs_to_csv(
    *,
    query: str,
    location: str,
    results: int,
    country: str,
    hours_old: int | None,
    site,
    output_csv: Path,
    linkedin_fetch_description: bool = False,
    job_type: str | None = None,
    is_remote: bool | None = None,
    google_search_term: str | None = None,
) -> Path:
    try:
        from jobspy import scrape_jobs
    except ImportError as exc:
        raise JobSpyUnavailable(
            "JobSpy n'est pas installe. Installez l'extra optionnel depuis la racine du repo: "
            'python -m pip install -e "./apps/pipeline[jobspy]"'
        ) from exc

    output_csv.parent.mkdir(parents=True, exist_ok=True)

    scrape_kwargs = {
        "site_name": _normalize_sites(site),
        "search_term": query,
        "location": location,
        "results_wanted": results,
        "hours_old": hours_old,
        "country_indeed": country,
        "description_format": "markdown",
        "verbose": 1,
    }

    if linkedin_fetch_description:
        scrape_kwargs["linkedin_fetch_description"] = True
    if job_type:
        scrape_kwargs["job_type"] = job_type
    if is_remote is not None:
        scrape_kwargs["is_remote"] = is_remote
    if google_search_term:
        scrape_kwargs["google_search_term"] = google_search_term

    jobs = scrape_jobs(**scrape_kwargs)
    jobs.to_csv(output_csv, quoting=csv.QUOTE_NONNUMERIC, escapechar="\\", index=False)
    return output_csv



def describe_jobspy_integration(output_csv: Path) -> str:
    return (
        "JobSpy peut alimenter le pipeline en ecrivant un CSV brut dans "
        f"{output_csv}. Si la dependance optionnelle est absente, utilisez le CSV manuel."
    )
