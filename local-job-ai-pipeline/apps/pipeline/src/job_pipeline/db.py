from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from .normalizer import NormalizedJob


VALID_STATUSES = {"new", "analyzed", "selected", "rejected", "applied", "interview", "archived"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT DEFAULT '',
    url TEXT DEFAULT '',
    description TEXT DEFAULT '',
    source TEXT DEFAULT '',
    date_found TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new',
    score INTEGER,
    recommendation TEXT,
    analysis_json TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

EXPECTED_COLUMNS = {
    "status": "TEXT NOT NULL DEFAULT 'new'",
    "analysis_json": "TEXT",
}


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _columns(conn: sqlite3.Connection) -> set[str]:
    return {row["name"] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()}


def _migrate(conn: sqlite3.Connection) -> None:
    existing = _columns(conn)
    for column, definition in EXPECTED_COLUMNS.items():
        if column not in existing:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {column} {definition}")
    conn.execute("UPDATE jobs SET status = 'new' WHERE status IS NULL OR status = ''")
    current = _columns(conn)
    if "analysis_markdown" in current and "analysis_json" in current:
        rows = conn.execute(
            "SELECT id, score, recommendation, analysis_markdown FROM jobs "
            "WHERE analysis_json IS NULL AND analysis_markdown IS NOT NULL"
        ).fetchall()
        for row in rows:
            analysis = {
                "score": row["score"] or 0,
                "recommendation": row["recommendation"] or "a_creuser",
                "summary": "Analyse migree depuis l'ancien champ Markdown.",
                "strengths": [],
                "weaknesses": [],
                "missing_keywords": [],
                "cv_advice": [],
                "cover_letter_angles": [],
                "risks": [],
                "analysis_markdown": row["analysis_markdown"],
                "fallback_used": True,
                "fallback_reason": "migration ancienne base",
            }
            conn.execute("UPDATE jobs SET analysis_json = ? WHERE id = ?", (json.dumps(analysis), row["id"]))


def init_db(db_path: Path) -> None:
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_url_unique "
            "ON jobs(url) WHERE url IS NOT NULL AND url != ''"
        )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_company_title_location_unique "
            "ON jobs(company, title, location) WHERE url IS NULL OR url = ''"
        )


def _find_existing_job_id(conn: sqlite3.Connection, job: NormalizedJob) -> int | None:
    if job.url:
        row = conn.execute("SELECT id FROM jobs WHERE url = ?", (job.url,)).fetchone()
        if row:
            return int(row["id"])
    row = conn.execute(
        """
        SELECT id FROM jobs
        WHERE company = ? AND title = ? AND COALESCE(location, '') = ?
        ORDER BY id LIMIT 1
        """,
        (job.company, job.title, job.location),
    ).fetchone()
    return int(row["id"]) if row else None


def upsert_job(db_path: Path, job: NormalizedJob) -> int:
    init_db(db_path)
    with connect(db_path) as conn:
        existing_id = _find_existing_job_id(conn, job)
        if existing_id is not None:
            conn.execute(
                """
                UPDATE jobs
                SET title = ?,
                    company = ?,
                    location = ?,
                    url = ?,
                    description = ?,
                    source = ?,
                    date_found = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    job.title,
                    job.company,
                    job.location,
                    job.url,
                    job.description,
                    job.source,
                    job.date_found,
                    existing_id,
                ),
            )
            return existing_id
        cursor = conn.execute(
            """
            INSERT INTO jobs (title, company, location, url, description, source, date_found, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'new')
            """,
            job.as_db_tuple(),
        )
        return int(cursor.lastrowid)


def upsert_jobs(db_path: Path, jobs: Iterable[NormalizedJob]) -> int:
    count = 0
    for job in jobs:
        upsert_job(db_path, job)
        count += 1
    return count


def list_jobs(db_path: Path) -> list[sqlite3.Row]:
    init_db(db_path)
    with connect(db_path) as conn:
        return conn.execute("SELECT * FROM jobs ORDER BY id").fetchall()


def get_job(db_path: Path, job_id: int) -> sqlite3.Row | None:
    init_db(db_path)
    with connect(db_path) as conn:
        return conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()


def job_counts(db_path: Path) -> dict[str, int]:
    init_db(db_path)
    with connect(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) AS count FROM jobs").fetchone()["count"]
        analyzed = conn.execute("SELECT COUNT(*) AS count FROM jobs WHERE analysis_json IS NOT NULL").fetchone()["count"]
        new = conn.execute("SELECT COUNT(*) AS count FROM jobs WHERE status = 'new'").fetchone()["count"]
    return {"total": int(total), "analyzed": int(analyzed), "new": int(new)}


def get_jobs_to_score(db_path: Path, include_scored: bool = False) -> list[sqlite3.Row]:
    init_db(db_path)
    where = "status != 'archived'"
    if not include_scored:
        where += " AND score IS NULL"
    with connect(db_path) as conn:
        return conn.execute(f"SELECT * FROM jobs WHERE {where} ORDER BY id").fetchall()


def list_scored_jobs(db_path: Path) -> list[sqlite3.Row]:
    init_db(db_path)
    with connect(db_path) as conn:
        return conn.execute(
            "SELECT * FROM jobs WHERE analysis_json IS NOT NULL ORDER BY score DESC, id"
        ).fetchall()


def update_job_analysis(db_path: Path, job_id: int, analysis: dict[str, object]) -> None:
    score = max(0, min(100, int(analysis.get("score", 0) or 0)))
    recommendation = str(analysis.get("recommendation", "a_creuser"))
    with connect(db_path) as conn:
        conn.execute(
            """
            UPDATE jobs
            SET score = ?,
                recommendation = ?,
                analysis_json = ?,
                status = CASE WHEN status = 'new' THEN 'analyzed' ELSE status END,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (score, recommendation, json.dumps(analysis, ensure_ascii=False, indent=2), job_id),
        )


def update_job_status(db_path: Path, job_id: int, status: str) -> None:
    if status not in VALID_STATUSES:
        allowed = ", ".join(sorted(VALID_STATUSES))
        raise ValueError(f"Statut invalide: {status}. Valeurs permises: {allowed}")
    init_db(db_path)
    with connect(db_path) as conn:
        cursor = conn.execute(
            "UPDATE jobs SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (status, job_id),
        )
        if cursor.rowcount == 0:
            raise ValueError(f"Offre introuvable: id={job_id}")
