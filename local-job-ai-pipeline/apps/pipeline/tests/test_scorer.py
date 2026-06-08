from job_pipeline.scorer import fallback_score


def test_fallback_score_when_ollama_unavailable() -> None:
    job = {
        "title": "Python Developer",
        "company": "Acme",
        "description": "Python SQL Docker APIs",
    }

    analysis = fallback_score(job, "Python SQL dashboards", "Ollama indisponible")

    assert 0 <= analysis["score"] <= 100
    assert analysis["recommendation"] in {"postuler", "à creuser", "faible priorité"}
    assert "analysis_markdown" in analysis
