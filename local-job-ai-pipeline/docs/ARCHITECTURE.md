# Architecture

## Principes

- Local-first: CV, offres, analyses et lettres restent dans le dossier du projet.
- Ollama d'abord: les appels LLM passent par un endpoint local configurable.
- Pas d'auto-apply agressif: toute candidature reste validée manuellement.
- Intégration par frontières simples: CLI, API locale, CSV, JSON, SQLite.
- Aucun code externe copié sans justification et vérification de licence.

## Phase 1: pipeline minimal

```mermaid
flowchart LR
    A["JobSpy ou CSV manuel"] --> B["Normalisation des offres"]
    B --> C["Stockage SQLite"]
    C --> D["Scoring local avec Ollama"]
    D --> E["Lettre de motivation Markdown"]
    D --> F["Conseils d'adaptation CV"]
    E --> G["Export data/outputs/"]
    F --> G
```

Modules actuels :

- `normalizer.py`: accepte un CSV et mappe les colonnes vers le format commun.
- `db.py`: persiste les offres et analyses dans SQLite.
- `llm_ollama.py`: client HTTP minimal pour `/api/generate`.
- `scorer.py`: produit score, recommandation, points forts/faibles et mots-clés.
- `cover_letter.py`: génère une lettre Markdown.
- `resume_advice.py`: génère des conseils CV Markdown.
- `cli.py`: orchestre le workflow.

## Phase 2: interface locale

Objectif :

- Dashboard local des offres et candidatures.
- Statuts: repérée, à analyser, prête, envoyée, relance, refus, entretien.
- Intégration Resume Matcher comme outil spécialisé plutôt qu'import de code direct.
- Exports PDF éventuels pour lettres et conseils.

## Phase 3: automatisation contrôlée

Objectif :

- Pré-remplissage uniquement.
- Validation humaine avant toute candidature.
- Journaux d'action lisibles.
- Déduplication et garde-fous anti-spam.
- Module LinkedIn en lecture/analyse tant que les risques de compte, conformité et confidentialité ne sont pas traités.

## Données

```mermaid
flowchart TD
    A["data/inbox/resume.md"] --> C["apps/pipeline"]
    B["data/inbox/jobs.csv"] --> C
    C --> D["data/sqlite/jobs.db"]
    C --> E["data/outputs/company-title/*.md"]
```

Le dossier `data/` contient des fichiers personnels et générés. Les exemples sont versionnés, les fichiers privés ne le sont pas.
