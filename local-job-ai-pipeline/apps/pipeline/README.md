# Pipeline Python local

Cette app importe des offres depuis un CSV, les normalise, les stocke dans SQLite, puis génère une analyse, une lettre de motivation et des conseils CV avec Ollama quand il est disponible.

## Installation

```bash
cd apps/pipeline
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

Sous PowerShell :

```powershell
cd apps/pipeline
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

## Commandes

```bash
python -m job_pipeline.cli init-db
python -m job_pipeline.cli import-csv ../../data/inbox/jobs.csv
python -m job_pipeline.cli score
python -m job_pipeline.cli generate-letters
python -m job_pipeline.cli run-all
```

Pour tester avec les exemples :

```bash
cp ../../data/inbox/jobs.example.csv ../../data/inbox/jobs.csv
cp ../../data/inbox/resume.example.md ../../data/inbox/resume.md
python -m job_pipeline.cli run-all
```
