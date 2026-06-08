from pathlib import Path

from job_pipeline.normalizer import normalize_csv


def test_normalize_csv_with_aliases(tmp_path: Path) -> None:
    csv_path = tmp_path / "jobs.csv"
    csv_path.write_text(
        "poste,entreprise,ville,lien,annonce,site\n"
        "Data Analyst,Acme,Paris,https://example.com,Analyse SQL et Python,manual\n",
        encoding="utf-8",
    )

    jobs = normalize_csv(csv_path)

    assert len(jobs) == 1
    assert jobs[0].title == "Data Analyst"
    assert jobs[0].company == "Acme"
    assert jobs[0].location == "Paris"
    assert jobs[0].source == "manual"


def test_normalize_jobspy_csv_location_from_city_state(tmp_path: Path) -> None:
    csv_path = tmp_path / "jobs.csv"
    csv_path.write_text(
        "SITE,TITLE,COMPANY,CITY,STATE,JOB_URL,DESCRIPTION\n"
        "indeed,Data Analyst,Acme,Paris,IDF,https://example.com,Python SQL\n",
        encoding="utf-8",
    )

    jobs = normalize_csv(csv_path)

    assert jobs[0].source == "indeed"
    assert jobs[0].location == "Paris"


def test_normalize_real_jobspy_linkedin_csv_without_description(tmp_path: Path) -> None:
    csv_path = tmp_path / "jobs_fetched.csv"
    csv_path.write_text(
        "id,site,job_url,job_url_direct,title,company,location,date_posted,description,skills\n"
        "li-1,linkedin,https://www.linkedin.com/jobs/view/1,,Data Analyst,NEXTON,\"Paris, France\",2026-06-05,,SQL Python\n",
        encoding="utf-8",
    )

    jobs = normalize_csv(csv_path)

    assert len(jobs) == 1
    assert jobs[0].source == "linkedin"
    assert jobs[0].url == "https://www.linkedin.com/jobs/view/1"
    assert jobs[0].date_found == "2026-06-05"
    assert jobs[0].description
