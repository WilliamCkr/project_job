# Confidentialité et sécurité

## Règles de base

- Ne jamais commiter de CV réel, token, cookie, mot de passe, login ou donnée personnelle.
- Garder les fichiers privés dans `data/inbox/`, `data/sqlite/` et `data/outputs/`.
- Utiliser `.env` pour la configuration locale, jamais pour des secrets versionnés.
- Vérifier les licences avant de réutiliser du code externe.

## LLM

- Ollama est l'option prioritaire.
- L'endpoint est configurable via `OLLAMA_BASE_URL`.
- Le modèle est configurable via `OLLAMA_MODEL`.
- Toute compatibilité OpenAI-compatible API future devra être explicite et désactivée par défaut.

## Candidatures

- Aucune candidature ne doit être envoyée automatiquement.
- Les lettres générées doivent être relues.
- Les conseils CV ne doivent jamais inventer de compétences ou d'expériences.
- Le module LinkedIn/auto-apply reste en lecture/analyse jusqu'à nouvel ordre.

## Dépôts externes

Les dépôts dans `external/` sont des dépendances étudiées localement. Ils ne font pas partie du code applicatif principal et peuvent avoir leurs propres risques :

- licences incompatibles,
- dépendances lourdes,
- automatisations risquées,
- collecte ou traitement de données personnelles,
- modèles ou services distants par défaut.
