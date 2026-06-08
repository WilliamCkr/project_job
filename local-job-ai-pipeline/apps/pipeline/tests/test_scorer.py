import json

from job_pipeline.scorer import extract_json_object, fallback_score, score_job


def test_fallback_score_when_ollama_unavailable() -> None:
    job = {
        "title": "Python Developer",
        "company": "Acme",
        "description": "Python SQL Docker APIs",
    }

    analysis = fallback_score(job, "Python SQL dashboards", "Ollama indisponible")

    assert 0 <= analysis["score"] <= 100
    assert analysis["recommendation"] in {"postuler", "a_creuser", "faible_priorite"}
    assert analysis["fallback_used"] is True
    assert "missing_keywords" in analysis


def test_extract_json_object_from_markdown() -> None:
    parsed = extract_json_object(
        '```json\n{"score": 81, "recommendation": "postuler", "summary": "Bon fit"}\n```'
    )

    assert parsed["score"] == 81
    assert parsed["recommendation"] == "postuler"


class InvalidJsonClient:
    def generate(self, prompt: str, *, format_json: bool = False) -> str:
        return "pas du json"


def test_score_fallback_when_ollama_json_invalid() -> None:
    job = {
        "id": 1,
        "title": "Python Developer",
        "company": "Acme",
        "location": "Paris",
        "source": "test",
        "description": "Python SQL Docker APIs",
    }

    analysis = score_job(job, "Python SQL dashboards", InvalidJsonClient())  # type: ignore[arg-type]

    assert analysis["fallback_used"] is True
    assert json.dumps(analysis)
