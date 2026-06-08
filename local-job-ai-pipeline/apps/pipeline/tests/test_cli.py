from pathlib import Path

from job_pipeline.cli import build_parser


def test_cli_accepts_ui_workflow_commands() -> None:
    parser = build_parser()

    fetch = parser.parse_args(
        [
            "fetch-jobs",
            "--query",
            "data analyst",
            "--location",
            "Paris",
            "--results",
            "20",
            "--country",
            "france",
            "--site",
            "linkedin",
        ]
    )
    run_all = parser.parse_args(["run-all", "--input", "data/inbox/jobs_fetched.csv"])
    status = parser.parse_args(["set-status", "--job-id", "1", "--status", "selected"])

    assert fetch.command == "fetch-jobs"
    assert fetch.site == ["linkedin"]
    assert run_all.input == Path("data/inbox/jobs_fetched.csv")
    assert status.status == "selected"
