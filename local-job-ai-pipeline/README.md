# local-job-ai-pipeline

Pipeline local et prive pour organiser une recherche d'emploi: recuperation d'offres, import CSV, normalisation, stockage SQLite, scoring CV/offre avec Ollama quand il est disponible, generation de lettres de motivation, conseils d'adaptation CV et suivi manuel des statuts.

Le projet est concu pour tourner sur un PC personnel. Docker est optionnel, Ollama est prioritaire pour le LLM, et le pipeline reste utilisable sans Ollama grace a un fallback local.

## Prerequis

- Python 3.10+
- Git
- Ollama installe localement pour le scoring LLM
- Un modele Ollama, par exemple `qwen3:8b`
- Optionnel: Docker pour Open WebUI seulement
- Optionnel: JobSpy pour recuperer des offres automatiquement

## Installation

```bash
cd local-job-ai-pipeline
python -m pip install -e "./apps/pipeline[dev]"
```

Avec l'integration JobSpy optionnelle:

```bash
python -m pip install -e "./apps/pipeline[dev,jobspy]"
```

Copier la configuration locale:

```bash
cp .env.example .env
```

Variables principales:

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
DATABASE_URL=sqlite:///data/sqlite/jobs.db
USER_LANGUAGE=fr
OUTPUT_DIR=data/outputs
```

## Ollama

Installer ou lancer Ollama, puis telecharger un modele:

```bash
ollama pull qwen3:8b
scripts/check_ollama.sh
```

Si Ollama ne repond pas, le pipeline ne s'arrete pas: il utilise un scoring lexical local et indique clairement dans `analysis.md` que le fallback a ete utilise.

## Import CSV

Placer les fichiers prives ici:

- CV: `data/inbox/resume.md`
- Offres: `data/inbox/jobs.csv`

Colonnes acceptees ou alias:

- `title`
- `company`
- `location`
- `url`
- `description`
- `source`
- `date_found`

Importer:

```bash
python -m job_pipeline.cli import-csv data/inbox/jobs.csv
```

## Fetch JobSpy

Si l'extra `jobspy` est installe:

```bash
python -m job_pipeline.cli fetch-jobs --query "crm data analyst" --location "Paris" --results 20 --country france
```

Options utiles:

- `--site indeed`
- `--site linkedin`
- `--hours-old 72`
- `--output data/inbox/jobs_fetched.csv`

Puis lancer le pipeline sur le CSV recupere:

```bash
python -m job_pipeline.cli run-all --input data/inbox/jobs_fetched.csv
```

Si JobSpy n'est pas installe ou echoue, utilisez le CSV manuel. Aucun identifiant, cookie ou token n'est requis.

## Interface locale

Une premiere interface Streamlit est disponible pour utiliser le pipeline sans terminal.
Elle propose deux modes:

- `Mode simple`, par defaut, pour une utilisatrice non technique.
- `Mode avance`, qui conserve les pages existantes et les commandes plus directes.

Installation:

```bash
python -m pip install -e "./apps/pipeline[dev,jobspy,ui]"
```

Lancement:

```bash
streamlit run apps/ui/app.py
```

Ou:

```bash
scripts/run_ui.sh
```

Workflow utilisateur non technique:

1. `Profil / CV`: renseigner le profil et coller le CV. Le profil est stocke dans `data/inbox/profile.json`, le CV dans `data/inbox/resume.md`.
2. `1. Recuperer des offres`: chercher des offres, LinkedIn par defaut, puis importer dans l'historique local.
3. `2. Analyser les offres`: analyser seulement les nouvelles offres par defaut. Les offres deja analysees ne sont pas relancees sans action explicite.
4. `3. Consulter les offres`: filtrer, mettre en favori, retenir, rejeter ou archiver.
5. `4. Preparer une reponse`: generer une lettre et des conseils uniquement pour une offre choisie, seulement apres clic utilisateur.
6. `Nettoyage`: supprimer les fichiers generes des offres rejetees/archivees sans supprimer l'historique SQLite.

Rien n'est postule automatiquement. Une reponse a une offre n'est jamais generee pendant le scoring; elle est creee uniquement via le bouton `Generer la reponse a cette offre`.

Le CV n'est jamais envoye ailleurs par l'interface. Les seules communications reseau prevues sont Ollama local et, si utilise, JobSpy vers les sites d'offres.

## Commandes CLI

```bash
python -m job_pipeline.cli init-db
python -m job_pipeline.cli fetch-jobs --query "crm data analyst" --location "Paris" --results 20 --country france
python -m job_pipeline.cli import-csv data/inbox/jobs.csv
python -m job_pipeline.cli list-jobs
python -m job_pipeline.cli score
python -m job_pipeline.cli generate-letters
python -m job_pipeline.cli set-status --job-id 1 --status selected
python -m job_pipeline.cli run-all --input data/inbox/jobs.csv
```

Statuts possibles:

- `new`
- `analyzed`
- `selected`
- `rejected`
- `applied`
- `interview`
- `archived`

## Sorties

Pour chaque offre analysee:

```text
data/outputs/<safe-company-title>/
  job.md
  analysis.json
  analysis.md
  cover_letter.md
  cover_letter_short.md
  resume_advice.md
```

`analysis.json` contient le format structure:

```json
{
  "score": 0,
  "recommendation": "postuler | a_creuser | faible_priorite",
  "summary": "",
  "strengths": [],
  "weaknesses": [],
  "missing_keywords": [],
  "cv_advice": [],
  "cover_letter_angles": [],
  "risks": []
}
```

## Workflow recommande

1. Recuperer les offres avec JobSpy ou preparer `data/inbox/jobs.csv`.
2. Scorer les offres avec Ollama, ou avec le fallback local si Ollama est absent.
3. Lire `analysis.md` et `analysis.json`.
4. Selectionner manuellement les offres interessantes.
5. Adapter le CV et la lettre a partir des conseils.
6. Postuler manuellement.
7. Changer le statut avec `set-status`.

## Open WebUI optionnel

Docker n'est pas obligatoire. Pour lancer Open WebUI contre Ollama local:

```bash
docker compose --profile webui up -d
```

Interface: http://localhost:3000

## Tests

```bash
python -m pytest apps/pipeline/tests
```

## Limites connues

- Le fallback local est lexical et moins fin qu'un vrai LLM.
- Les lettres doivent toujours etre relues et validees manuellement.
- Aucune candidature automatique n'est envoyee.
- JobSpy depend du scraping et peut etre limite par les sites cibles.
- Le module LinkedIn/auto-apply reste exclu de l'execution: lecture/analyse uniquement.
- Aucun code AGPL n'est copie dans l'app principale.
