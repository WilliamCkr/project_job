# Interface locale Streamlit

Interface locale simple pour utiliser `local-job-ai-pipeline` sans terminal.

## Installation

Depuis la racine du repo:

```bash
python -m pip install -e "./apps/pipeline[dev,jobspy,ui]"
```

## Lancement

```bash
streamlit run apps/ui/app.py
```

Ou:

```bash
scripts/run_ui.sh
```

## Modes

`Mode simple` est selectionne par defaut. Il guide l'utilisatrice en quatre etapes:

1. Recuperer offres
2. Analyser
3. Choisir
4. Generer reponse

`Mode avance` conserve les pages plus techniques: statut, CV brut, recherche, import CSV, offres, scoring/generation, detail.

## Profil et CV

La page `Profil / CV` enregistre:

- profil local: `data/inbox/profile.json`
- CV complet: `data/inbox/resume.md`

Le profil sert a pre-remplir la recherche JobSpy et a donner plus de contexte au scoring.

## Reponses aux offres

Aucune reponse n'est generee automatiquement pendant le scoring.
Les fichiers suivants sont crees seulement quand l'utilisatrice clique sur `Generer la reponse a cette offre`:

- `cover_letter.md`
- `cover_letter_short.md`
- `resume_advice.md`

Aucune candidature n'est envoyee automatiquement.

## Nettoyage

La page `Nettoyage` supprime les dossiers dans `data/outputs/<offre>/` pour les offres rejetees ou archivees.
Elle ne supprime pas les lignes SQLite: titre, entreprise, URL, statut, score et recommandation restent dans l'historique.
