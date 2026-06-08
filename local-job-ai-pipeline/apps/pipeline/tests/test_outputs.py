from pathlib import Path

from job_pipeline.cli import cmd_generate_letters
from job_pipeline.config import Settings
from job_pipeline.db import update_job_analysis, upsert_job
from job_pipeline.normalizer import NormalizedJob


def test_generate_output_files(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "jobs.db"
    output_dir = tmp_path / "outputs"
    job_id = upsert_job(
        db_path,
        NormalizedJob(
            title="Data Analyst",
            company="Acme",
            location="Paris",
            url="https://example.com/job",
            description="Python SQL dashboards",
            source="test",
            date_found="2026-06-08",
        ),
    )
    update_job_analysis(
        db_path,
        job_id,
        {
            "score": 82,
            "recommendation": "postuler",
            "summary": "Bon alignement.",
            "strengths": ["Python"],
            "weaknesses": [],
            "missing_keywords": ["dashboards"],
            "cv_advice": ["Quantifier les resultats."],
            "cover_letter_angles": ["Impact data"],
            "risks": [],
            "fallback_used": True,
            "fallback_reason": "test",
        },
    )
    settings = Settings(database_url=f"sqlite:///{db_path}", output_dir=output_dir)
    monkeypatch.setattr("job_pipeline.cli.read_resume", lambda: "CV Python SQL")
    monkeypatch.setattr("job_pipeline.cli.get_client", lambda settings: None)

    cmd_generate_letters(settings)

    folder = output_dir / "acme-data-analyst"
    assert (folder / "job.md").exists()
    assert (folder / "analysis.json").exists()
    assert (folder / "analysis.md").exists()
    assert (folder / "cover_letter.md").exists()
    assert (folder / "cover_letter_short.md").exists()
    assert (folder / "resume_advice.md").exists()
