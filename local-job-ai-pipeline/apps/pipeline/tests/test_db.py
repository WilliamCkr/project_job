from pathlib import Path

from job_pipeline.db import (
    get_job,
    get_jobs_to_score,
    job_counts,
    list_jobs,
    set_favorite,
    update_job_analysis,
    update_job_status,
    upsert_job,
    upsert_jobs_with_summary,
)
from job_pipeline.normalizer import NormalizedJob


def test_upsert_deduplicates_by_url(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    job = NormalizedJob(
        title="Data Analyst",
        company="Acme",
        location="Paris",
        url="https://example.com/job",
        description="Python SQL",
        source="test",
        date_found="2026-06-08",
    )

    first_id = upsert_job(db_path, job)
    second_id = upsert_job(db_path, job)

    assert first_id == second_id
    assert len(list_jobs(db_path)) == 1


def test_update_job_status_and_analysis(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    job_id = upsert_job(
        db_path,
        NormalizedJob(
            title="Data Engineer",
            company="Acme",
            location="Remote",
            url="",
            description="Python pipelines",
            source="test",
            date_found="2026-06-08",
        ),
    )

    update_job_analysis(db_path, job_id, {"score": 77, "recommendation": "postuler", "summary": "Bon fit"})
    update_job_status(db_path, job_id, "selected")
    row = list_jobs(db_path)[0]

    assert row["score"] == 77
    assert row["status"] == "selected"
    assert row["analysis_json"]
    assert get_job(db_path, job_id)["title"] == "Data Engineer"
    assert job_counts(db_path)["analyzed"] == 1


def test_history_import_does_not_duplicate_and_tracks_known(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    job = NormalizedJob(
        title="Data Analyst",
        company="Acme",
        location="Paris",
        url="https://example.com/job",
        description="Python SQL",
        source="linkedin",
        date_found="2026-06-08",
    )

    first = upsert_jobs_with_summary(db_path, [job], source_query="data analyst", source_site="linkedin")
    second = upsert_jobs_with_summary(db_path, [job], source_query="data analyst", source_site="linkedin")

    assert first["created"] == 1
    assert second["created"] == 0
    assert second["known"] == 1
    assert len(list_jobs(db_path)) == 1


def test_analyzed_job_is_not_scored_again_by_default(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    job_id = upsert_job(
        db_path,
        NormalizedJob("Analyst", "Acme", "Paris", "https://example.com/a", "SQL", "test", "2026-06-08"),
    )
    update_job_analysis(db_path, job_id, {"score": 80, "recommendation": "postuler"})

    assert get_jobs_to_score(db_path) == []
    assert len(get_jobs_to_score(db_path, include_scored=True)) == 1


def test_set_favorite_on_off(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    job_id = upsert_job(
        db_path,
        NormalizedJob("Analyst", "Acme", "Paris", "", "SQL", "test", "2026-06-08"),
    )

    set_favorite(db_path, job_id, True)
    assert get_job(db_path, job_id)["is_favorite"] == 1
    assert get_job(db_path, job_id)["status"] == "favorite"
    set_favorite(db_path, job_id, False)
    assert get_job(db_path, job_id)["is_favorite"] == 0
