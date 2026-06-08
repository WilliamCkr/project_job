from pathlib import Path

from job_pipeline.config import Settings
from job_pipeline.db import get_job, update_job_analysis, update_job_status, upsert_job
from job_pipeline.llm_ollama import OllamaError
from job_pipeline.normalizer import NormalizedJob
from job_pipeline.profile import build_search_query_from_profile, get_profile, save_profile
from job_pipeline.workflow import clean_outputs_for_job, generate_response_for_job, output_dir_for_job


class FailingClient:
    def generate(self, prompt: str, *, format_json: bool = False) -> str:
        raise OllamaError("offline")


def test_profile_read_write_and_search_query(tmp_path: Path) -> None:
    profile_path = tmp_path / "profile.json"
    profile = {
        "first_name": "Camille",
        "target_role": "Data analyst",
        "main_skills": ["SQL", "Python"],
        "business_keywords": ["CRM"],
    }

    save_profile(profile, profile_path)
    loaded = get_profile(profile_path)

    assert loaded["first_name"] == "Camille"
    assert build_search_query_from_profile(loaded) == "Data analyst SQL Python"


def test_response_generated_only_on_explicit_call_and_cleanup_keeps_history(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    output_dir = tmp_path / "outputs"
    settings = Settings(database_url=f"sqlite:///{db_path}", output_dir=output_dir)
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
        },
    )

    assert get_job(db_path, job_id)["is_response_generated"] == 0
    folder = generate_response_for_job(settings, job_id, "CV Python SQL", client=FailingClient())
    row = get_job(db_path, job_id)
    assert row["is_response_generated"] == 1
    assert row["status"] == "response_ready"
    assert (folder / "cover_letter.md").exists()

    update_job_status(db_path, job_id, "rejected")
    assert clean_outputs_for_job(settings, job_id) is True
    assert get_job(db_path, job_id) is not None
    assert get_job(db_path, job_id)["outputs_cleaned"] == 1
    assert not output_dir_for_job(settings, get_job(db_path, job_id)).exists()
