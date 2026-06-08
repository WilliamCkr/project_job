from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from pathlib import Path

from .normalizer import NormalizedJob


SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT,
    url TEXT,
    description TEXT,
    source TEXT,
    date_found TEXT,
    score INTEGER,
    recommendation TEXT,
    strengths TEXT,
    weaknesses TEXT,
    keywords TEXT,
    analysis_markdown TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(title, company, url)
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path) -> None:
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)


def upsert_jobs(db_path: Path, jobs: Iterable[NormalizedJob]) -> int:
    init_db(db_path)
    rows = [job.as_db_tuple() for job in jobs]
    if not rows:
        return 0
    with connect(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO jobs (title, company, location, url, description, source, date_found)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(title, company, url) DO UPDATE SET
                location = excluded.location,
                description = excluded.description,
                source = excluded.source,
                date_found = excluded.date_found,
                updated_at = CURRENT_TIMESTAMP
            """,
            rows,
        )
    return len(rows)


def list_jobs(db_path: Path) -> list[sqlite3.Row]:
    init_db(db_path)
    with connect(db_path) as conn:
        return conn.execute("SELECT * FROM jobs ORDER BY id").fetchall()


def list_scored_jobs(db_path: Path) -> list[sqlite3.Row]:
    init_db(db_path)
    with connect(db_path) as conn:
        return conn.execute("SELECT * FROM jobs WHERE score IS NOT NULL ORDER BY score DESC, id").fetchall()


def update_job_score(db_path: Path, job_id: int, analysis: dict[str, object]) -> None:
    with connect(db_path) as conn:
        conn.execute(
            """
            UPDATE jobs
            SET score = ?,
                recommendation = ?,
                strengths = ?,
                weaknesses = ?,
                keywords = ?,
                analysis_markdown = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                int(analysis.get("score", 0)),
                str(analysis.get("recommendation", "")),
                "\n".join(analysis.get("strengths", []) or []),
                "\n".join(analysis.get("weaknesses", []) or []),
                "\n".join(analysis.get("keywords", []) or []),
                str(analysis.get("analysis_markdown", "")),
                job_id,
            ),
        )
