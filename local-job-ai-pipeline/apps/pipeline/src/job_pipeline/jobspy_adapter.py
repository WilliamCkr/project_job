from __future__ import annotations

from pathlib import Path


def describe_jobspy_integration(output_csv: Path) -> str:
    return (
        "JobSpy sera intégré en priorité comme source CSV/JSON externe. "
        f"Le pipeline attend ensuite un fichier normalisé ou brut à importer: {output_csv}."
    )
