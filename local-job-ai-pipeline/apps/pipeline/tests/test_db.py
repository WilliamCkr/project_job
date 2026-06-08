from pathlib import Path

from job_pipeline.db import get_job, job_counts, list_jobs, update_job_analysis, update_job_status, upsert_job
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
