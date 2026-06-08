from __future__ import annotations

import contextlib
import csv
import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components


ROOT_DIR = Path(__file__).resolve().parents[2]
PIPELINE_SRC = ROOT_DIR / "apps" / "pipeline" / "src"
if str(PIPELINE_SRC) not in sys.path:
    sys.path.insert(0, str(PIPELINE_SRC))

from job_pipeline.cli import (  # noqa: E402
    cmd_generate_letters,
    cmd_run_all,
    cmd_score,
    safe_slug,
)
from job_pipeline.config import get_settings  # noqa: E402
from job_pipeline.db import (  # noqa: E402
    VALID_STATUSES,
    get_job,
    job_counts,
    list_jobs,
    update_job_status,
    upsert_jobs,
)
from job_pipeline.jobspy_adapter import JobSpyUnavailable, fetch_jobs_to_csv  # noqa: E402
from job_pipeline.normalizer import normalize_csv  # noqa: E402


st.set_page_config(page_title="Pipeline emploi local", layout="wide")

SETTINGS = get_settings()
RESUME_PATH = ROOT_DIR / "data" / "inbox" / "resume.md"
JOBS_CSV_PATH = ROOT_DIR / "data" / "inbox" / "jobs.csv"
FETCHED_CSV_PATH = ROOT_DIR / "data" / "inbox" / "jobs_fetched.csv"


def capture_logs(func, *args, **kwargs) -> tuple[object, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        result = func(*args, **kwargs)
    return result, buffer.getvalue()


def ollama_info() -> tuple[bool, list[str], str]:
    url = SETTINGS.ollama_base_url.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=4) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return False, [], "Ollama ne repond pas."
    models = [model.get("name", "") for model in data.get("models", []) if model.get("name")]
    return True, models, "Ollama repond."


def read_csv_preview(path: Path, rows: int = 20) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, nrows=rows, encoding="utf-8-sig")


def rows_as_dicts() -> list[dict[str, object]]:
    return [dict(row) for row in list_jobs(SETTINGS.db_path)]


def select_job(label: str = "Choisir une offre") -> int | None:
    rows = rows_as_dicts()
    if not rows:
        st.info("Aucune offre en base.")
        return None
    options = {f"#{row['id']} - {row['company']} - {row['title']}": int(row["id"]) for row in rows}
    choice = st.selectbox(label, list(options.keys()))
    return options[choice]


def output_dir_for_job(job: dict[str, object]) -> Path:
    return SETTINGS.output_dir / safe_slug(f"{job.get('company', '')}_{job.get('title', '')}")


def show_markdown_file(path: Path, title: str) -> None:
    st.subheader(title)
    if path.exists():
        st.markdown(path.read_text(encoding="utf-8"))
    else:
        st.info(f"Fichier absent: {path.relative_to(ROOT_DIR)}")


def copy_button(label: str, text: str, key: str) -> None:
    escaped = json.dumps(text)
    components.html(
        f"""
        <button id="{key}" style="padding:0.5rem 0.75rem;border:1px solid #ddd;border-radius:6px;background:white;cursor:pointer;">
          {label}
        </button>
        <span id="{key}-status" style="margin-left:0.5rem;color:#0f766e;"></span>
        <script>
        const btn = document.getElementById("{key}");
        btn.onclick = async () => {{
          await navigator.clipboard.writeText({escaped});
          document.getElementById("{key}-status").innerText = "Copie";
        }};
        </script>
        """,
        height=45,
    )


def page_status() -> None:
    st.title("Accueil")
    ok, models, message = ollama_info()
    counts = job_counts(SETTINGS.db_path)
    col1, col2, col3 = st.columns(3)
    col1.metric("Offres en base", counts["total"])
    col2.metric("Offres analysees", counts["analyzed"])
    col3.metric("Nouvelles offres", counts["new"])

    st.subheader("Ollama")
    st.write(message)
    st.write(f"Modele utilise: `{SETTINGS.ollama_model}`")
    if ok:
        st.success("Ollama est disponible.")
        st.write("Modeles disponibles:")
        st.write(models or "Aucun modele detecte.")
    else:
        st.warning("Le scoring utilisera le fallback local tant qu'Ollama est indisponible.")


def page_cv() -> None:
    st.title("CV")
    st.write(f"Fichier local: `{RESUME_PATH.relative_to(ROOT_DIR)}`")
    exists = RESUME_PATH.exists()
    st.success("CV trouve.") if exists else st.warning("Aucun CV trouve pour le moment.")
    content = RESUME_PATH.read_text(encoding="utf-8") if exists else ""
    new_content = st.text_area("Contenu du CV Markdown", value=content, height=520)
    if st.button("Enregistrer le CV", type="primary"):
        RESUME_PATH.parent.mkdir(parents=True, exist_ok=True)
        RESUME_PATH.write_text(new_content, encoding="utf-8")
        st.success("CV enregistre localement.")


def page_fetch_jobs() -> None:
    st.title("Recherche d'offres")
    with st.form("fetch_jobs"):
        query = st.text_input("Recherche / query", value="data analyst")
        location = st.text_input("Localisation", value="Paris")
        country = st.text_input("Pays", value="france")
        results = st.number_input("Nombre de resultats", min_value=1, max_value=100, value=20)
        site = st.text_input("Site", value="linkedin")
        submitted = st.form_submit_button("Rechercher des offres", type="primary")

    if submitted:
        try:
            _, logs = capture_logs(
                fetch_jobs_to_csv,
                query=query,
                location=location,
                results=int(results),
                country=country,
                hours_old=None,
                site=[site or "linkedin"],
                output_csv=FETCHED_CSV_PATH,
            )
            st.success(f"Recherche terminee: {FETCHED_CSV_PATH.relative_to(ROOT_DIR)}")
            if logs:
                st.code(logs)
        except JobSpyUnavailable as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"JobSpy a echoue: {exc}")

    st.subheader("Apercu du CSV recupere")
    preview = read_csv_preview(FETCHED_CSV_PATH)
    if preview.empty:
        st.info("Aucun fichier recupere ou aucun resultat.")
    else:
        st.dataframe(preview, use_container_width=True)


def page_import_csv() -> None:
    st.title("Import CSV")
    uploaded = st.file_uploader("Uploader un CSV d'offres", type=["csv"])
    if uploaded is not None:
        JOBS_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
        JOBS_CSV_PATH.write_bytes(uploaded.getvalue())
        st.success(f"CSV sauvegarde dans `{JOBS_CSV_PATH.relative_to(ROOT_DIR)}`")

    st.subheader("Apercu")
    preview = read_csv_preview(JOBS_CSV_PATH)
    if preview.empty:
        st.info("Aucun CSV a afficher.")
    else:
        st.dataframe(preview, use_container_width=True)

    if st.button("Importer dans la base", type="primary"):
        try:
            jobs = normalize_csv(JOBS_CSV_PATH)
            count = upsert_jobs(SETTINGS.db_path, jobs)
            st.success(f"{count} offre(s) importee(s) ou mise(s) a jour.")
        except Exception as exc:
            st.error(f"Import impossible: {exc}")


def page_jobs() -> None:
    st.title("Offres")
    rows = rows_as_dicts()
    if not rows:
        st.info("Aucune offre en base.")
        return

    status_filter = st.multiselect("Filtrer par statut", sorted(VALID_STATUSES))
    min_score = st.slider("Score minimum", 0, 100, 0)
    recommendation_filter = st.multiselect("Recommandation", ["postuler", "a_creuser", "faible_priorite"])

    filtered = []
    for row in rows:
        if status_filter and row["status"] not in status_filter:
            continue
        if row["score"] is not None and int(row["score"]) < min_score:
            continue
        if row["score"] is None and min_score > 0:
            continue
        if recommendation_filter and row["recommendation"] not in recommendation_filter:
            continue
        filtered.append(row)

    table = pd.DataFrame(filtered)
    columns = ["id", "title", "company", "location", "score", "recommendation", "status", "url"]
    st.dataframe(table[columns] if not table.empty else table, use_container_width=True)

    job_id = select_job("Selectionner une offre a mettre a jour")
    if job_id is None:
        return
    cols = st.columns(5)
    for col, status in zip(cols, ["selected", "rejected", "applied", "interview", "archived"]):
        if col.button(status):
            update_job_status(SETTINGS.db_path, job_id, status)
            st.success(f"Statut mis a jour: {status}")
            st.rerun()


def page_generation() -> None:
    st.title("Scoring / generation")
    st.write("Ollama sera utilise si disponible. Sinon le fallback local est indique dans les analyses.")

    if st.button("Analyser toutes les nouvelles offres", type="primary"):
        _, logs = capture_logs(cmd_score, SETTINGS, False)
        st.code(logs or "Termine.")

    if st.button("Regenerer les sorties"):
        _, logs = capture_logs(cmd_generate_letters, SETTINGS)
        st.code(logs or "Termine.")

    default_input = FETCHED_CSV_PATH if FETCHED_CSV_PATH.exists() else JOBS_CSV_PATH
    st.caption(f"Pipeline complet avec: {default_input.relative_to(ROOT_DIR)}")
    if st.button("Lancer le pipeline complet"):
        _, logs = capture_logs(cmd_run_all, SETTINGS, default_input)
        st.code(logs or "Termine.")


def page_job_detail() -> None:
    st.title("Detail d'une offre")
    job_id = select_job()
    if job_id is None:
        return
    row = get_job(SETTINGS.db_path, job_id)
    if row is None:
        st.error("Offre introuvable.")
        return
    job = dict(row)
    if job.get("url"):
        st.link_button("Ouvrir l'offre", str(job["url"]))
    folder = output_dir_for_job(job)
    st.caption(f"Dossier de sortie: `{folder.relative_to(ROOT_DIR)}`")

    show_markdown_file(folder / "job.md", "Offre")
    show_markdown_file(folder / "analysis.md", "Analyse")

    st.subheader("Analyse JSON")
    analysis_json = folder / "analysis.json"
    if analysis_json.exists():
        try:
            st.json(json.loads(analysis_json.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            st.code(analysis_json.read_text(encoding="utf-8"))
    else:
        st.info("analysis.json absent.")

    cover = folder / "cover_letter.md"
    cover_short = folder / "cover_letter_short.md"
    show_markdown_file(cover, "Lettre complete")
    if cover.exists():
        copy_button("Copier la lettre complete", cover.read_text(encoding="utf-8"), "copy-full")
    show_markdown_file(cover_short, "Lettre courte")
    if cover_short.exists():
        copy_button("Copier la lettre courte", cover_short.read_text(encoding="utf-8"), "copy-short")
    show_markdown_file(folder / "resume_advice.md", "Conseils CV")


PAGES = {
    "Accueil / statut": page_status,
    "CV": page_cv,
    "Recherche d'offres": page_fetch_jobs,
    "Import CSV": page_import_csv,
    "Offres": page_jobs,
    "Scoring / generation": page_generation,
    "Detail d'une offre": page_job_detail,
}


st.sidebar.title("Pipeline emploi local")
page_name = st.sidebar.radio("Navigation", list(PAGES.keys()))
st.sidebar.caption("Aucune candidature automatique. Tout reste local et manuel.")
PAGES[page_name]()
