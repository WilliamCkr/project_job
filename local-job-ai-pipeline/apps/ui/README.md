# Interface locale Streamlit

Interface locale simple pour utiliser `local-job-ai-pipeline` sans terminal.

## Installation

Depuis la racine du repo:

```bash
python -m pip install -e "./apps/pipeline[dev,jobspy,ui]"
python -m pip install -r apps/ui/requirements.txt
```

## Lancement

```bash
streamlit run apps/ui/app.py
```

Ou:

```bash
scripts/run_ui.sh
```

## Notes

- Le CV reste stocke localement dans `data/inbox/resume.md`.
- Les offres recuperees par JobSpy sont ecrites dans `data/inbox/jobs_fetched.csv`.
- Aucune candidature n'est envoyee automatiquement.
- Les lettres et conseils restent a relire et valider manuellement.
