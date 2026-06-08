from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path


FIELD_ALIASES = {
    "title": {"title", "job_title", "poste", "role", "position", "intitule"},
    "company": {"company", "company_name", "entreprise", "employer", "societe"},
    "location": {"location", "lieu", "city", "ville", "remote", "localisation"},
    "url": {"url", "job_url", "link", "lien", "apply_link"},
    "description": {"description", "job_description", "details", "summary", "annonce"},
    "source": {"source", "site", "job_board", "platform"},
    "date_found": {"date_found", "found_at", "date", "scraped_at", "publication_date"},
}


@dataclass(frozen=True)
class NormalizedJob:
    title: str
    company: str
    location: str
    url: str
    description: str
    source: str
    date_found: str

    def as_db_tuple(self) -> tuple[str, str, str, str, str, str, str]:
        return (
            self.title,
            self.company,
            self.location,
            self.url,
            self.description,
            self.source,
            self.date_found,
        )


def _clean_header(value: str) -> str:
    return value.strip().lower().replace(" ", "_").replace("-", "_")


def _build_header_map(headers: list[str]) -> dict[str, str]:
    cleaned = {_clean_header(header): header for header in headers}
    mapping: dict[str, str] = {}
    for target, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in cleaned:
                mapping[target] = cleaned[alias]
                break
    return mapping


def _value(row: dict[str, str], mapping: dict[str, str], field: str, default: str = "") -> str:
    source = mapping.get(field)
    if not source:
        return default
    return (row.get(source) or default).strip()


def _jobspy_location(row: dict[str, str]) -> str:
    parts = []
    for key in ("city", "state", "country"):
        value = row.get(key) or row.get(key.upper()) or ""
        if value and str(value).strip():
            parts.append(str(value).strip())
    return ", ".join(parts)


def normalize_csv(csv_path: Path) -> list[NormalizedJob]:
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        mapping = _build_header_map(headers)
        required = {"title", "company", "description"}
        missing = sorted(required - set(mapping))
        if missing:
            raise ValueError(f"CSV is missing required fields or aliases: {', '.join(missing)}")

        jobs: list[NormalizedJob] = []
        for row in reader:
            title = _value(row, mapping, "title")
            company = _value(row, mapping, "company")
            description = _value(row, mapping, "description")
            if not title or not company or not description:
                continue
            jobs.append(
                NormalizedJob(
                    title=title,
                    company=company,
                    location=_value(row, mapping, "location") or _jobspy_location(row),
                    url=_value(row, mapping, "url"),
                    description=description,
                    source=_value(row, mapping, "source", "csv"),
                    date_found=_value(row, mapping, "date_found", date.today().isoformat()),
                )
            )
    return jobs
