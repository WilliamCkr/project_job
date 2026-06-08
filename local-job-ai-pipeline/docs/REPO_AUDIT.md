# Audit des depots externes

<!-- bootstrap-summary:start -->
## Resume bootstrap

Derniere execution du bootstrap: 2026-06-08T14:57:17Z

> Section generee automatiquement par le script. L'audit detaille plus bas reste manuel.


### Resume-Matcher

- URL: https://github.com/srbhr/Resume-Matcher
- Statut bootstrap: present
- README detecte: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/Resume-Matcher/README.md
- Licence detectee: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/Resume-Matcher/LICENSE
- Fichiers stack detectes: Dockerfile,apps/backend/pyproject.toml,apps/backend/requirements.txt,apps/frontend/package.json,docker-compose.yml

### JobSpy

- URL: https://github.com/speedyapply/JobSpy
- Statut bootstrap: present
- README detecte: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/JobSpy/README.md
- Licence detectee: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/JobSpy/LICENSE
- Fichiers stack detectes: pyproject.toml

### jobsync

- URL: https://github.com/Gsync/jobsync
- Statut bootstrap: present
- README detecte: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/jobsync/README.md
- Licence detectee: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/jobsync/LICENSE
- Fichiers stack detectes: Dockerfile,docker-compose.yml,package.json

### open-resume

- URL: https://github.com/xitanggg/open-resume
- Statut bootstrap: present
- README detecte: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/open-resume/README.md
- Licence detectee: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/open-resume/LICENSE
- Fichiers stack detectes: Dockerfile,package.json

### reactive-resume

- URL: https://github.com/amruthpillai/reactive-resume
- Statut bootstrap: present
- README detecte: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/reactive-resume/README.md
- Licence detectee: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/reactive-resume/LICENSE
- Fichiers stack detectes: Dockerfile,apps/server/package.json,apps/web/package.json,compose.dev.yml,compose.yml,package.json,packages/ai/package.json,packages/api/package.json,packages/auth/package.json,packages/config/package.json,packages/db/package.json,packages/docx/package.json,packages/email/package.json,packages/env/package.json,packages/fonts/package.json,packages/import/package.json,packages/mcp/package.json,packages/pdf/package.json,packages/resume/package.json,packages/schema/package.json,packages/ui/package.json,packages/utils/package.json,tooling/package.json

### open-webui

- URL: https://github.com/open-webui/open-webui
- Statut bootstrap: present
- README detecte: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/open-webui/README.md
- Licence detectee: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/open-webui/LICENSE
- Fichiers stack detectes: Dockerfile,backend/requirements-min.txt,backend/requirements.txt,docker-compose.a1111-test.yaml,docker-compose.amdgpu.yaml,docker-compose.api.yaml,docker-compose.data.yaml,docker-compose.gpu.yaml,docker-compose.otel.yaml,docker-compose.playwright.yaml,docker-compose.yaml,package.json,pyproject.toml

### ollama

- URL: https://github.com/ollama/ollama
- Statut bootstrap: present
- README detecte: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/ollama/README.md
- Licence detectee: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/ollama/LICENSE
- Fichiers stack detectes: Dockerfile,go.mod

### linkedIn_auto_jobs_applier_with_AI

- URL: https://github.com/feder-cr/linkedIn_auto_jobs_applier_with_AI
- Statut bootstrap: present
- README detecte: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/linkedIn_auto_jobs_applier_with_AI/README.md
- Licence detectee: /c/Users/william/Documents/Project job/local-job-ai-pipeline/external/linkedIn_auto_jobs_applier_with_AI/LICENSE
- Fichiers stack detectes: requirements.txt
<!-- bootstrap-summary:end -->

## Audit detaille

### Resume-Matcher

- URL: https://github.com/srbhr/Resume-Matcher
- Objectif: creer un CV maitre, analyser une description de poste, proposer des ameliorations ciblees, generer une lettre et exporter un CV adapte.
- Stack technique: backend Python FastAPI, SQLAlchemy/SQLite, TinyDB, LiteLLM, parsing PDF/DOCX; frontend Next.js/React/Tailwind; Docker Compose fourni.
- Installation: README oriente application complete; backend Python `>=3.13`, frontend Node/Next, Docker disponible.
- Dependances lourdes: Playwright, pdfminer, markitdown, python-docx, Next 16/React 19, LiteLLM.
- Usage possible dans notre pipeline: bon candidat pour inspiration fonctionnelle et integration future via wrapper/API locale. Ne pas copier de code avant analyse fine des modules de scoring/parsing.
- Maturite estimee: elevee et active, produit complet avec docs, multi-langue, Docker et tests.
- Risques: surface applicative large, dependance Python tres recente, beaucoup de logique UI, risque de doublonner notre pipeline minimal.
- Licence detectee: Apache-2.0.
- Decision: wrapper / s'inspirer. Integrer en Phase 2 pour enrichir le matching CV/offre.

### JobSpy

- URL: https://github.com/speedyapply/JobSpy
- Objectif: agreger des offres depuis LinkedIn, Indeed, Glassdoor, Google, ZipRecruiter, Bayt, Naukri et autres sources.
- Stack technique: bibliotheque Python `python-jobspy`, pandas, requests, BeautifulSoup, pydantic, tls-client, markdownify.
- Installation: `pip install -U python-jobspy`; Python `>=3.10`.
- Dependances lourdes: pandas/numpy; scraping multi-sites pouvant declencher blocages, captchas ou limites.
- Usage possible dans notre pipeline: source prioritaire d'import via CSV/JSON. La sortie dataframe peut etre exportee vers `data/inbox/jobs.csv`, puis normalisee.
- Maturite estimee: bonne pour une librairie ciblee; API simple et README exploitable.
- Risques: scraping fragile, conditions d'utilisation des sites, proxies parfois necessaires, descriptions LinkedIn plus couteuses en requetes.
- Licence detectee: MIT.
- Decision: utiliser via wrapper CLI/API, sans stocker d'identifiants ni cookies.

### jobsync

- URL: https://github.com/Gsync/jobsync
- Objectif: application web locale/self-hosted pour suivre candidatures, CV, taches, activites, dashboard et matching IA.
- Stack technique: Next.js 15/React 19, Prisma, SQLite, NextAuth, Vercel AI SDK, providers OpenAI/Gemini/DeepSeek/OpenRouter, Ollama provider, Docker.
- Installation: `docker compose up`, application sur `http://localhost:3737`.
- Dependances lourdes: pile web complete, Prisma, authentification, exports PDF, nombreuses dependances UI.
- Usage possible dans notre pipeline: forte inspiration pour le dashboard de candidatures et le modele de statuts. Possible wrapper separe, mais pas a fusionner maintenant.
- Maturite estimee: moyenne a bonne; produit coherent, self-hosted, Docker simple.
- Risques: secrets (`AUTH_SECRET`, cles API), parametres cloud visibles dans compose, modele de donnees different du notre.
- Licence detectee: MIT.
- Decision: s'inspirer / wrapper eventuel en Phase 2 pour le suivi de candidatures.

### open-resume

- URL: https://github.com/xitanggg/open-resume
- Objectif: builder et parser de CV cote navigateur, avec rendu PDF et analyse ATS.
- Stack technique: Next.js 13, React 18, Redux Toolkit, Tailwind, PDF.js, React PDF.
- Installation: `npm install`, `npm run dev`, ou Docker.
- Dependances lourdes: pile frontend, parsing PDF cote client, rendu PDF.
- Usage possible dans notre pipeline: inspiration pour parsing/structure CV et export PDF; utile si une UI CV locale est ajoutee.
- Maturite estimee: bonne cote produit, mais stack plus ancienne que les projets React recents.
- Risques: licence AGPL-3.0, donc eviter toute copie de code dans l'app principale sans decision juridique explicite.
- Licence detectee: AGPL-3.0.
- Decision: seulement s'inspirer pour l'instant.

### reactive-resume

- URL: https://github.com/amruthpillai/reactive-resume
- Objectif: builder de CV complet, self-hostable, avec templates, exports PDF/JSON/DOCX, partage et integrations IA.
- Stack technique: monorepo pnpm/turbo, apps web/server, packages internes, PostgreSQL, Redis, SeaweedFS, Docker Compose.
- Installation: Docker Compose ou environnement Node/pnpm; services PostgreSQL/Redis/stockage necessaires.
- Dependances lourdes: Postgres, Redis, SeaweedFS/S3, monorepo large, authentification et stockage.
- Usage possible dans notre pipeline: excellent candidat si l'on veut une gestion avancee de CV, mais a garder comme application externe.
- Maturite estimee: elevee, projet connu, documentation self-hosting et nombreux exports.
- Risques: complexite d'exploitation locale plus forte que notre Phase 1; donnees CV dans plusieurs services; integrations IA cloud a desactiver si confidentialite stricte.
- Licence detectee: MIT.
- Decision: wrapper / utiliser comme service separe en Phase 2 ou 3.

### open-webui

- URL: https://github.com/open-webui/open-webui
- Objectif: interface self-hosted complete pour discuter avec Ollama et APIs OpenAI-compatibles, RAG, outils et gestion de modeles.
- Stack technique: backend Python FastAPI, frontend Node/Svelte, SQLite/Postgres, Redis optionnel, nombreuses dependances RAG/OCR/audio, Docker.
- Installation: `pip install open-webui` ou Docker; image officielle disponible.
- Dependances lourdes: transformers, sentence-transformers, ChromaDB, OCR, Whisper, connecteurs cloud, stockage persistant.
- Usage possible dans notre pipeline: interface LLM optionnelle, pas dependance du pipeline. Le `docker-compose.yml` du projet expose un profil `webui`.
- Maturite estimee: elevee, produit tres actif et riche.
- Risques: licence specifique avec restrictions de branding, tres grosse surface de dependances, fonctionnalites cloud/RAG a configurer prudemment.
- Licence detectee: licence Open WebUI specifique, classee `Other/Proprietary License` dans le pyproject.
- Decision: utiliser seulement comme service optionnel via Docker, sans copier de code.

### ollama

- URL: https://github.com/ollama/ollama
- Objectif: runtime local pour telecharger, executer et servir des modeles ouverts via CLI et API REST.
- Stack technique: Go, API HTTP, runners natifs, Docker disponible, clients Python/JS officiels separes.
- Installation: installateur Windows/macOS/Linux, Docker possible; API locale par defaut sur `localhost:11434`.
- Dependances lourdes: modeles LLM eux-memes, GPU/VRAM, stockage local des modeles.
- Usage possible dans notre pipeline: dependance prioritaire pour tout appel LLM via `llm_ollama.py`.
- Maturite estimee: elevee.
- Risques: choix modele/contexte/VRAM, hallucinations possibles, temps de generation local.
- Licence detectee: MIT.
- Decision: utiliser directement via API HTTP locale.

### linkedIn_auto_jobs_applier_with_AI

- URL: https://github.com/feder-cr/linkedIn_auto_jobs_applier_with_AI
- Objectif: agent IA oriente candidature automatique, historiquement lie a LinkedIn/AIHawk.
- Stack technique: Python, Selenium, undetected-chromedriver, LangChain, providers OpenAI/Anthropic/Gemini/Ollama, generation CV/PDF.
- Installation: `requirements.txt` Python, dependances navigateur/driver, configuration de providers.
- Dependances lourdes: Selenium, webdriver-manager, undetected-chromedriver, LangChain, dependance Git externe `lib_resume_builder_AIHawk`.
- Usage possible dans notre pipeline: lecture/analyse uniquement pour comprendre les champs de candidature et les risques. Pas d'automatisation operationnelle.
- Maturite estimee: experimentale/risquee pour notre usage, meme si mediatisee.
- Risques: violation de conditions d'utilisation, blocage de compte, candidature de masse, captchas, cookies/logins, donnees personnelles, licence AGPL-3.0.
- Licence detectee: AGPL-3.0.
- Decision: ignorer pour l'instant cote execution; seulement s'inspirer des garde-fous et formats en lecture.

## Synthese d'integration

Priorite immediate:

- JobSpy comme source d'offres, export CSV/JSON vers `data/inbox/`.
- Ollama comme backend LLM local.
- Open WebUI comme interface optionnelle via Docker.

A etudier ensuite:

- Resume-Matcher pour ameliorer les prompts et workflows de matching.
- jobsync pour le suivi de candidatures et dashboard local.
- Reactive Resume comme service externe si un vrai builder CV devient necessaire.

A eviter pour l'instant:

- Copie de code AGPL depuis OpenResume ou AIHawk/LinkedIn auto-applier.
- Toute automatisation de candidature sans validation humaine explicite.
- Stockage de cookies, sessions LinkedIn, tokens ou cles API dans le repo.
