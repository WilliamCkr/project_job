from job_pipeline.cli import safe_slug


def test_safe_slug_removes_path_characters() -> None:
    slug = safe_slug("../ACME: Senior/Data Engineer?")

    assert ".." not in slug
    assert "/" not in slug
    assert "\\" not in slug
    assert slug == "acme-senior-data-engineer"
