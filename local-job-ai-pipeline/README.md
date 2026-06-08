# local-job-ai-pipeline

Pipeline local et privé pour organiser une recherche d'emploi: import d'offres, normalisation, scoring CV/offre, génération de lettres de motivation, conseils d'adaptation CV et suivi progressif des candidatures.

Le projet privilégie un usage local/offline sur PC personnel avec GPU NVIDIA et Ollama. Les données personnelles restent dans `data/`, qui est ignoré par Git pour les fichiers sensibles et générés.

## Prérequis

- Python 3.10+
- Git
- SQLite, via la bibliothèque standard Python
- Ollama installé localement
- Un modèle Ollama disponible, par exemple `qwen3:8b`

## Installation locale

```bash
cd local-job-ai-pipeline/apps/pipeline
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

Sous PowerShell :

```powershell
cd local-job-ai-pipeline\apps\pipeline
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Copiez ensuite la configuration :

```bash
cp ../../.env.example ../../.env
```

## Ollama

Démarrez Ollama, puis installez le modèle configuré :

```bash
ollama pull qwen3:8b
../../scripts/check_ollama.sh
```

Le modèle et l'endpoint sont configurables dans `.env` :

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
```

Si Ollama est indisponible, le pipeline produit une analyse de repli locale moins fine, pour rester utilisable sans réseau ni service externe.

## Workflow complet

Placez vos fichiers privés ici :

- CV: `data/inbox/resume.md`
- Offres: `data/inbox/jobs.csv`

Colonnes CSV normalisées :

- `title`
- `company`
- `location`
- `url`
- `description`
- `source`
- `date_found`

Lancez ensuite :

```bash
cd apps/pipeline
python -m job_pipeline.cli run-all
```

Commandes séparées :

```bash
python -m job_pipeline.cli init-db
python -m job_pipeline.cli import-csv ../../data/inbox/jobs.csv
python -m job_pipeline.cli score
python -m job_pipeline.cli generate-letters
```

Les sorties sont écrites dans `data/outputs/<company>_<title>/` :

- `analysis.md`
- `cover_letter.md`
- `resume_advice.md`

## Données d'exemple

Des fichiers sans données personnelles sont fournis :

- `data/inbox/resume.example.md`
- `data/inbox/jobs.example.csv`

`run-all` les copie automatiquement vers `resume.md` et `jobs.csv` si ces fichiers n'existent pas.

## Dépôts externes

Les projets open source utiles sont clonés dans `external/` par :

```bash
scripts/bootstrap_external_repos.sh
```

Ils ne sont pas vendus dans l'application principale. L'objectif est de lire leurs README, licences, stacks et modes d'intégration, puis de décider s'il faut les utiliser via CLI/API/fichiers, les wrapper, s'en inspirer, ou les ignorer.

## Open WebUI

Docker n'est pas requis pour le pipeline Python. Un profil optionnel permet de lancer Open WebUI contre Ollama local :

```bash
docker compose --profile webui up -d
```

Interface: http://localhost:3000

## Limites connues

- Le scoring de repli est lexical et moins fiable qu'une analyse LLM.
- La génération de lettres doit toujours être relue et validée manuellement.
- Aucune candidature automatique n'est envoyée.
- L'intégration LinkedIn/auto-apply reste volontairement limitée à la lecture/analyse pour l'instant.
- Les licences des dépôts externes doivent être vérifiées avant toute réutilisation de code.

## Prochaine étape

Priorité recommandée: consolider l'import JobSpy en CSV/JSON, enrichir le schéma SQLite pour le suivi de candidatures, puis ajouter une interface locale simple.
