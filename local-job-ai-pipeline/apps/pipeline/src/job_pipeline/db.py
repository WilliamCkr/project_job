from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .normalizer import NormalizedJob


VALID_STATUSES = {
    "new",
    "analyzed",
    "favorite",
    "selected",
    "rejected",
    "response_ready",
    "applied",
    "interview",
    "archived",
}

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
    is_favorite INTEGER NOT NULL DEFAULT 0,
    is_response_generated INTEGER NOT NULL DEFAULT 0,
    response_generated_at TEXT,
    analysis_generated_at TEXT,
    last_seen_at TEXT,
    source_query TEXT DEFAULT '',
    source_site TEXT DEFAULT '',
    archived_reason TEXT DEFAULT '',
    outputs_cleaned INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

EXPECTED_COLUMNS = {
    "status": "TEXT NOT NULL DEFAULT 'new'",
    "analysis_json": "TEXT",
    "is_favorite": "INTEGER NOT NULL DEFAULT 0",
    "is_response_generated": "INTEGER NOT NULL DEFAULT 0",
    "response_generated_at": "TEXT",
    "analysis_generated_at": "TEXT",
    "last_seen_at": "TEXT",
    "source_query": "TEXT DEFAULT ''",
    "source_site": "TEXT DEFAULT ''",
    "archived_reason": "TEXT DEFAULT ''",
    "outputs_cleaned": "INTEGER NOT NULL DEFAULT 0",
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
    conn.execute("UPDATE jobs SET last_seen_at = COALESCE(last_seen_at, updated_at, created_at, CURRENT_TIMESTAMP)")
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


def upsert_job_with_result(
    db_path: Path,
    job: NormalizedJob,
    *,
    source_query: str = "",
    source_site: str = "",
) -> tuple[int, bool]:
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
                    source_query = CASE WHEN ? != '' THEN ? ELSE source_query END,
                    source_site = CASE WHEN ? != '' THEN ? ELSE source_site END,
                    last_seen_at = CURRENT_TIMESTAMP,
                    outputs_cleaned = 0,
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
                    source_query,
                    source_query,
                    source_site,
                    source_site,
                    existing_id,
                ),
            )
            return existing_id, False
        cursor = conn.execute(
            """
            INSERT INTO jobs (
                title, company, location, url, description, source, date_found, status,
                source_query, source_site, last_seen_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'new', ?, ?, CURRENT_TIMESTAMP)
            """,
            (*job.as_db_tuple(), source_query, source_site or job.source),
        )
        return int(cursor.lastrowid), True


def upsert_job(db_path: Path, job: NormalizedJob) -> int:
    job_id, _ = upsert_job_with_result(db_path, job)
    return job_id


def upsert_jobs(db_path: Path, jobs: Iterable[NormalizedJob]) -> int:
    count = 0
    for job in jobs:
        upsert_job(db_path, job)
        count += 1
    return count


def upsert_jobs_with_summary(
    db_path: Path,
    jobs: Iterable[NormalizedJob],
    *,
    source_query: str = "",
    source_site: str = "",
) -> dict[str, int]:
    total = 0
    created = 0
    known = 0
    for job in jobs:
        _, is_created = upsert_job_with_result(
            db_path,
            job,
            source_query=source_query,
            source_site=source_site,
        )
        total += 1
        created += int(is_created)
        known += int(not is_created)
    counts = job_counts(db_path)
    return {"input": total, "created": created, "known": known, "total": counts["total"]}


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
        unanalyzed = conn.execute("SELECT COUNT(*) AS count FROM jobs WHERE analysis_json IS NULL").fetchone()["count"]
        new = conn.execute("SELECT COUNT(*) AS count FROM jobs WHERE status = 'new'").fetchone()["count"]
        favorites = conn.execute("SELECT COUNT(*) AS count FROM jobs WHERE is_favorite = 1").fetchone()["count"]
        selected = conn.execute("SELECT COUNT(*) AS count FROM jobs WHERE status = 'selected'").fetchone()["count"]
        response_ready = conn.execute(
            "SELECT COUNT(*) AS count FROM jobs WHERE status = 'response_ready' OR is_response_generated = 1"
        ).fetchone()["count"]
        applied = conn.execute("SELECT COUNT(*) AS count FROM jobs WHERE status = 'applied'").fetchone()["count"]
        rejected_archived = conn.execute(
            "SELECT COUNT(*) AS count FROM jobs WHERE status IN ('rejected', 'archived')"
        ).fetchone()["count"]
    return {
        "total": int(total),
        "analyzed": int(analyzed),
        "unanalyzed": int(unanalyzed),
        "new": int(new),
        "favorites": int(favorites),
        "selected": int(selected),
        "response_ready": int(response_ready),
        "applied": int(applied),
        "rejected_archived": int(rejected_archived),
    }


def get_job_counts(db_path: Path) -> dict[str, int]:
    return job_counts(db_path)


def get_jobs_to_score(db_path: Path, include_scored: bool = False) -> list[sqlite3.Row]:
    init_db(db_path)
    where = "status != 'archived'"
    if not include_scored:
        where += " AND analysis_json IS NULL"
    with connect(db_path) as conn:
        return conn.execute(f"SELECT * FROM jobs WHERE {where} ORDER BY id").fetchall()


def get_unanalyzed_jobs(db_path: Path) -> list[sqlite3.Row]:
    return get_jobs_to_score(db_path, include_scored=False)


def list_scored_jobs(db_path: Path) -> list[sqlite3.Row]:
    init_db(db_path)
    with connect(db_path) as conn:
        return conn.execute(
            "SELECT * FROM jobs WHERE analysis_json IS NOT NULL ORDER BY score DESC, id"
        ).fetchall()


def list_filtered_jobs(
    db_path: Path,
    *,
    min_score: int = 0,
    recommendations: list[str] | None = None,
    statuses: list[str] | None = None,
    favorite_only: bool = False,
    unanswered_only: bool = False,
    company: str = "",
    title_keyword: str = "",
    analysis_state: str = "all",
) -> list[sqlite3.Row]:
    rows = list_jobs(db_path)
    filtered = []
    for row in rows:
        score = row["score"]
        if score is not None and int(score) < min_score:
            continue
        if score is None and min_score > 0:
            continue
        if recommendations and row["recommendation"] not in recommendations:
            continue
        if statuses and row["status"] not in statuses:
            continue
        if favorite_only and not row["is_favorite"]:
            continue
        if unanswered_only and row["is_response_generated"]:
            continue
        if company and company.lower() not in str(row["company"]).lower():
            continue
        if title_keyword and title_keyword.lower() not in str(row["title"]).lower():
            continue
        if analysis_state == "new" and row["status"] != "new":
            continue
        if analysis_state == "analyzed" and row["analysis_json"] is None:
            continue
        if analysis_state == "unanalyzed" and row["analysis_json"] is not None:
            continue
        filtered.append(row)
    return filtered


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
                analysis_generated_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (score, recommendation, json.dumps(analysis, ensure_ascii=False, indent=2), job_id),
        )


def update_job_status(db_path: Path, job_id: int, status: str, archived_reason: str = "") -> None:
    if status not in VALID_STATUSES:
        allowed = ", ".join(sorted(VALID_STATUSES))
        raise ValueError(f"Statut invalide: {status}. Valeurs permises: {allowed}")
    init_db(db_path)
    with connect(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE jobs
            SET status = ?,
                archived_reason = CASE WHEN ? != '' THEN ? ELSE archived_reason END,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (status, archived_reason, archived_reason, job_id),
        )
        if cursor.rowcount == 0:
            raise ValueError(f"Offre introuvable: id={job_id}")


def set_favorite(db_path: Path, job_id: int, is_favorite: bool) -> None:
    init_db(db_path)
    with connect(db_path) as conn:
        row = conn.execute("SELECT status, analysis_json FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise ValueError(f"Offre introuvable: id={job_id}")
        if is_favorite and row["status"] in {"new", "analyzed"}:
            status = "favorite"
        elif not is_favorite and row["status"] == "favorite":
            status = "analyzed" if row["analysis_json"] else "new"
        else:
            status = row["status"]
        conn.execute(
            """
            UPDATE jobs
            SET is_favorite = ?, status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (1 if is_favorite else 0, status, job_id),
        )


def mark_response_generated(db_path: Path, job_id: int) -> None:
    init_db(db_path)
    with connect(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE jobs
            SET is_response_generated = 1,
                response_generated_at = CURRENT_TIMESTAMP,
                status = 'response_ready',
                outputs_cleaned = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (job_id,),
        )
        if cursor.rowcount == 0:
            raise ValueError(f"Offre introuvable: id={job_id}")


def mark_outputs_cleaned(db_path: Path, job_id: int) -> None:
    init_db(db_path)
    with connect(db_path) as conn:
        conn.execute(
            """
            UPDATE jobs
            SET outputs_cleaned = 1,
                is_response_generated = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (job_id,),
        )
