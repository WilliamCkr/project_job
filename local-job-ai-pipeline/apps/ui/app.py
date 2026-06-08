from __future__ import annotations

import contextlib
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
PIPELINE_SRC = (ROOT_DIR / "apps" / "pipeline" / "src").resolve()
PIPELINE_SRC_STR = str(PIPELINE_SRC)
sys.path = [path for path in sys.path if path != PIPELINE_SRC_STR]
sys.path.insert(0, PIPELINE_SRC_STR)

# Streamlit garde les modules importés entre deux reruns.
# On force donc l'import local depuis apps/pipeline/src à chaque lancement.
for module_name in list(sys.modules):
    if module_name == "job_pipeline" or module_name.startswith("job_pipeline."):
        del sys.modules[module_name]

from job_pipeline.cli import cmd_generate_letters, cmd_run_all, cmd_score  # noqa: E402
from job_pipeline.config import get_settings  # noqa: E402
import job_pipeline.db as job_db  # noqa: E402
from job_pipeline.jobspy_adapter import JobSpyUnavailable, fetch_jobs_to_csv  # noqa: E402
from job_pipeline.normalizer import normalize_csv  # noqa: E402
from job_pipeline.profile import (  # noqa: E402
    build_search_query_from_profile,
    get_profile,
    save_profile,
)


# Compatibility layer for Streamlit hot-reload:
# if an old Streamlit process has already imported an older job_pipeline.db module,
# direct imports such as `from job_pipeline.db import list_filtered_jobs` can crash
# before the UI even starts. Import the module, add missing helpers if needed,
# then import workflow safely.
def _db_has_column(row: object, column: str) -> bool:
    try:
        return column in row.keys()
    except AttributeError:
        return False


def _compat_job_counts(db_path: Path) -> dict[str, int]:
    rows = job_db.list_jobs(db_path)
    total = len(rows)
    analyzed = sum(1 for row in rows if row["analysis_json"] is not None)
    unanalyzed = total - analyzed
    new = sum(1 for row in rows if row["status"] == "new")
    favorites = sum(1 for row in rows if _db_has_column(row, "is_favorite") and row["is_favorite"])
    selected = sum(1 for row in rows if row["status"] == "selected")
    response_ready = sum(
        1
        for row in rows
        if row["status"] == "response_ready"
        or (_db_has_column(row, "is_response_generated") and row["is_response_generated"])
    )
    applied = sum(1 for row in rows if row["status"] == "applied")
    rejected_archived = sum(1 for row in rows if row["status"] in {"rejected", "archived"})
    return {
        "total": total,
        "analyzed": analyzed,
        "unanalyzed": unanalyzed,
        "new": new,
        "favorites": favorites,
        "selected": selected,
        "response_ready": response_ready,
        "applied": applied,
        "rejected_archived": rejected_archived,
    }


def _compat_list_filtered_jobs(
    db_path: Path,
    *,
    min_score: int = 0,
    recommendations: list[str] | None = None,
    statuses: list[str] | None = None,
    favorite_only: bool = False,
    unanswered_only: bool = False,
    company: str = "",
    title_keyword: str = "",
    analysis_state: str = "all",
):
    rows = job_db.list_jobs(db_path)
    filtered = []
    for row in rows:
        score = row["score"]
        if score is not None and int(score) < min_score:
            continue
        if score is None and min_score > 0:
            continue
        if recommendations and row["recommendation"] not in recommendations:
            continue
        if statuses and row["status"] not in statuses:
            continue
        if favorite_only and (not _db_has_column(row, "is_favorite") or not row["is_favorite"]):
            continue
        if unanswered_only and _db_has_column(row, "is_response_generated") and row["is_response_generated"]:
            continue
        if company and company.lower() not in str(row["company"]).lower():
            continue
        if title_keyword and title_keyword.lower() not in str(row["title"]).lower():
            continue
        if analysis_state == "new" and row["status"] != "new":
            continue
        if analysis_state == "analyzed" and row["analysis_json"] is None:
            continue
        if analysis_state == "unanalyzed" and row["analysis_json"] is not None:
            continue
        filtered.append(row)
    return filtered


def _compat_set_favorite(db_path: Path, job_id: int, is_favorite: bool) -> None:
    job_db.init_db(db_path)
    with job_db.connect(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET is_favorite = ?, status = CASE WHEN ? = 1 THEN 'favorite' ELSE status END, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (1 if is_favorite else 0, 1 if is_favorite else 0, job_id),
        )


def _compat_mark_response_generated(db_path: Path, job_id: int) -> None:
    job_db.init_db(db_path)
    with job_db.connect(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET is_response_generated = 1, response_generated_at = CURRENT_TIMESTAMP, status = 'response_ready', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (job_id,),
        )


def _compat_mark_outputs_cleaned(db_path: Path, job_id: int) -> None:
    job_db.init_db(db_path)
    with job_db.connect(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET outputs_cleaned = 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (job_id,),
        )


if not hasattr(job_db, "job_counts"):
    job_db.job_counts = _compat_job_counts
if not hasattr(job_db, "get_job_counts"):
    job_db.get_job_counts = job_db.job_counts
if not hasattr(job_db, "list_filtered_jobs"):
    job_db.list_filtered_jobs = _compat_list_filtered_jobs
if not hasattr(job_db, "set_favorite"):
    job_db.set_favorite = _compat_set_favorite
if not hasattr(job_db, "mark_response_generated"):
    job_db.mark_response_generated = _compat_mark_response_generated
if not hasattr(job_db, "mark_outputs_cleaned"):
    job_db.mark_outputs_cleaned = _compat_mark_outputs_cleaned


def _compat_upsert_jobs_with_summary(
    db_path: Path,
    jobs,
    *,
    source_query: str = "",
    source_site: str = "",
) -> dict[str, int]:
    total = 0
    created = 0
    known = 0

    for job in jobs:
        total += 1
        already_known = False

        try:
            job_db.init_db(db_path)
            with job_db.connect(db_path) as conn:
                row = None
                if getattr(job, "url", ""):
                    row = conn.execute("SELECT id FROM jobs WHERE url = ?", (job.url,)).fetchone()
                if row is None:
                    row = conn.execute(
                        """
                        SELECT id FROM jobs
                        WHERE company = ? AND title = ? AND COALESCE(location, '') = ?
                        ORDER BY id LIMIT 1
                        """,
                        (job.company, job.title, job.location),
                    ).fetchone()
                already_known = row is not None
        except Exception:
            already_known = False

        if hasattr(job_db, "upsert_job_with_result"):
            _, is_created = job_db.upsert_job_with_result(
                db_path,
                job,
                source_query=source_query,
                source_site=source_site,
            )
            created += int(is_created)
            known += int(not is_created)
        else:
            job_db.upsert_job(db_path, job)
            created += int(not already_known)
            known += int(already_known)

    counts = job_db.job_counts(db_path) if hasattr(job_db, "job_counts") else _compat_job_counts(db_path)
    return {
        "input": total,
        "created": created,
        "known": known,
        "total": counts.get("total", total),
    }


if not hasattr(job_db, "upsert_jobs_with_summary"):
    job_db.upsert_jobs_with_summary = _compat_upsert_jobs_with_summary

VALID_STATUSES = job_db.VALID_STATUSES
get_job = job_db.get_job
job_counts = job_db.job_counts
list_filtered_jobs = job_db.list_filtered_jobs
list_jobs = job_db.list_jobs
set_favorite = job_db.set_favorite
update_job_status = job_db.update_job_status
upsert_jobs = job_db.upsert_jobs
upsert_jobs_with_summary = job_db.upsert_jobs_with_summary

from job_pipeline.workflow import (  # noqa: E402
    clean_outputs_for_rejected_jobs,
    generate_response_for_job,
    load_analysis,
    output_dir_for_job,
    write_analysis_outputs,
)


st.set_page_config(page_title="Pipeline emploi local", layout="wide")

SETTINGS = get_settings()
RESUME_PATH = ROOT_DIR / "data" / "inbox" / "resume.md"
JOBS_CSV_PATH = ROOT_DIR / "data" / "inbox" / "jobs.csv"
FETCHED_CSV_PATH = ROOT_DIR / "data" / "inbox" / "jobs_fetched.csv"


def ui_state_path() -> Path:
    return ROOT_DIR / "data" / "inbox" / "ui_state.json"


def _json_safe(value):
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, (tuple, set)):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    return str(value)


def load_ui_state() -> dict:
    path = ui_state_path()
    if not path.exists():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def save_ui_state(state: dict) -> None:
    path = ui_state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    serializable = {str(key): _json_safe(value) for key, value in state.items()}
    path.write_text(json.dumps(serializable, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def init_ui_state(defaults: dict) -> None:
    loaded_key = "_persistent_ui_state"
    if loaded_key not in st.session_state:
        st.session_state[loaded_key] = load_ui_state()
    saved = st.session_state[loaded_key]
    for key, default in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = saved.get(key, default)


def persist_ui_state(keys: list[str]) -> None:
    state = load_ui_state()

    memory_state = st.session_state.get("_persistent_ui_state", {})
    if isinstance(memory_state, dict):
        state.update(memory_state)

    for key in keys:
        if key in st.session_state:
            state[key] = _json_safe(st.session_state[key])

    save_ui_state(state)
    st.session_state["_persistent_ui_state"] = state


def restore_ui_state_from_disk(keys: list[str]) -> None:
    saved = load_ui_state()
    if not saved:
        return

    for key in keys:
        if key in saved:
            st.session_state[key] = saved[key]

    memory_state = st.session_state.get("_persistent_ui_state", {})
    if not isinstance(memory_state, dict):
        memory_state = {}
    memory_state.update({key: saved[key] for key in keys if key in saved})
    st.session_state["_persistent_ui_state"] = memory_state


def autosave_ui_state() -> None:
    persist_ui_state(PERSISTED_UI_KEYS)


def sync_ui_state_for_run() -> None:
    # Si la session existe déjà, on écrit d'abord les dernières valeurs en mémoire.
    # Puis on recharge depuis le fichier projet pour que tous les onglets soient cohérents,
    # même après refresh navigateur.
    if "_persistent_ui_state" in st.session_state:
        persist_ui_state(PERSISTED_UI_KEYS)

    init_ui_state(default_ui_state())
    restore_ui_state_from_disk(PERSISTED_UI_KEYS)

def get_counts() -> dict[str, int]:
    return job_counts(SETTINGS.db_path)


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
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path, nrows=rows, encoding="utf-8-sig")
    except pd.errors.EmptyDataError:
        return pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def rows_as_dicts(rows=None) -> list[dict[str, object]]:
    source = rows if rows is not None else list_jobs(SETTINGS.db_path)
    return [dict(row) for row in source]


def csv_has_minimum_job_columns(path: Path) -> tuple[bool, str]:
    preview = read_csv_preview(path, rows=5)
    if preview.empty:
        return False, "Aucune offre récupérée. Le site a peut-être bloqué la recherche ou renvoyé 0 résultat."

    normalized_columns = {str(column).strip().lower() for column in preview.columns}
    has_title = bool({"title", "job_title", "position"} & normalized_columns)
    has_company = bool({"company", "company_name", "employer"} & normalized_columns)

    if not has_title or not has_company:
        return False, (
            "Le CSV récupéré ne contient pas les colonnes minimales attendues "
            "(titre et entreprise). Essayez avec LinkedIn seul, ou une requête plus simple."
        )

    return True, ""




def read_resume() -> str:
    return RESUME_PATH.read_text(encoding="utf-8") if RESUME_PATH.exists() else ""


FETCH_UI_KEYS = [
    "fetch_query",
    "fetch_city",
    "fetch_region",
    "fetch_country",
    "fetch_sites",
    "fetch_period",
    "fetch_job_type",
    "fetch_remote",
    "fetch_linkedin_fetch_description",
]
ANALYZE_UI_KEYS = ["analyze_force_reanalyze"]
CONSULT_UI_KEYS = [
    "consult_min_score",
    "consult_recommendations",
    "consult_statuses",
    "consult_favorites_only",
    "consult_unanswered_only",
    "consult_company",
    "consult_title_keyword",
    "consult_analysis_state",
    "consult_selected_offer",
]
RESPONSE_UI_KEYS = ["response_threshold", "response_selected_offer"]
PROFILE_UI_KEYS = [
    "profile_first_name",
    "profile_target_role",
    "profile_target_location",
    "profile_experience_level",
    "profile_job_types",
    "profile_business_keywords",
    "profile_main_skills",
    "profile_target_sectors",
    "profile_avoid_sectors",
    "profile_constraint_remote",
    "profile_constraint_hybrid",
    "profile_constraint_full_time",
    "profile_constraint_alternance",
    "profile_constraint_internship",
    "profile_constraint_cdi",
    "profile_constraint_cdd",
    "profile_resume_text",
]
CLEANUP_UI_KEYS = [
    "cleanup_delete_mode",
    "cleanup_delete_outputs",
    "cleanup_only_non_favorites",
]
NAVIGATION_UI_KEYS = ["ui_mode", "ui_page_simple", "ui_page_advanced"]
PERSISTED_UI_KEYS = (
    FETCH_UI_KEYS
    + ANALYZE_UI_KEYS
    + CONSULT_UI_KEYS
    + RESPONSE_UI_KEYS
    + PROFILE_UI_KEYS
    + CLEANUP_UI_KEYS
    + NAVIGATION_UI_KEYS
)


def default_ui_state() -> dict:
    profile = get_profile()
    constraints = dict(profile.get("constraints", {}))
    return {
        "ui_mode": "Mode simple",
        "ui_page_simple": "Tableau de bord",
        "ui_page_advanced": "Accueil / statut",
        "fetch_query": build_search_query_from_profile(profile) or "data analyst",
        "fetch_city": profile.get("target_location") or "Paris",
        "fetch_region": "",
        "fetch_country": profile.get("target_country") or "France",
        "fetch_sites": ["linkedin", "indeed", "glassdoor"],
        "fetch_period": "all",
        "fetch_job_type": "any",
        "fetch_remote": "any",
        "fetch_linkedin_fetch_description": True,
        "analyze_force_reanalyze": False,
        "consult_min_score": 0,
        "consult_recommendations": [],
        "consult_statuses": [],
        "consult_favorites_only": False,
        "consult_unanswered_only": False,
        "consult_company": "",
        "consult_title_keyword": "",
        "consult_analysis_state": "all",
        "consult_selected_offer": None,
        "response_threshold": 75,
        "response_selected_offer": None,
        "profile_first_name": profile.get("first_name", ""),
        "profile_target_role": profile.get("target_role", ""),
        "profile_target_location": profile.get("target_location", ""),
        "profile_experience_level": profile.get("experience_level", ""),
        "profile_job_types": ", ".join(profile.get("job_types", [])),
        "profile_business_keywords": ", ".join(profile.get("business_keywords", [])),
        "profile_main_skills": ", ".join(profile.get("main_skills", [])),
        "profile_target_sectors": ", ".join(profile.get("target_sectors", [])),
        "profile_avoid_sectors": ", ".join(profile.get("avoid_sectors", [])),
        "profile_constraint_remote": bool(constraints.get("remote")),
        "profile_constraint_hybrid": bool(constraints.get("hybrid", True)),
        "profile_constraint_full_time": bool(constraints.get("full_time", True)),
        "profile_constraint_alternance": bool(constraints.get("alternance")),
        "profile_constraint_internship": bool(constraints.get("internship")),
        "profile_constraint_cdi": bool(constraints.get("cdi", True)),
        "profile_constraint_cdd": bool(constraints.get("cdd")),
        "profile_resume_text": read_resume(),
        "cleanup_delete_mode": "none",
        "cleanup_delete_outputs": True,
        "cleanup_only_non_favorites": True,
    }


def keep_valid_selection(key: str, options: list[str], default: str) -> None:
    if st.session_state.get(key) not in options:
        st.session_state[key] = default


def keep_valid_multiselect(key: str, options: list[str]) -> None:
    values = st.session_state.get(key, [])
    if not isinstance(values, list):
        st.session_state[key] = []
        return
    st.session_state[key] = [value for value in values if value in options]


def select_job(label: str = "Choisir une offre", rows=None, *, key: str = "selected_job") -> int | None:
    values = rows_as_dicts(rows)
    if not values:
        st.info("Aucune offre disponible.")
        return None
    options = {f"#{row['id']} - {row['company']} - {row['title']}": int(row["id"]) for row in values}
    option_labels = list(options.keys())
    if st.session_state.get(key) not in option_labels:
        st.session_state[key] = option_labels[0]
    choice = st.selectbox(label, option_labels, key=key)
    return options[choice]


def show_markdown_file(path: Path, title: str, missing: str | None = None) -> None:
    st.subheader(title)
    if path.exists():
        st.markdown(path.read_text(encoding="utf-8"))
    else:
        st.info(missing or f"Fichier absent: {path.relative_to(ROOT_DIR)}")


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


def table_for_rows(rows: list[dict[str, object]]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    table = pd.DataFrame(rows)
    table["Favori"] = table["is_favorite"].map(lambda value: "oui" if value else "non")
    table["Deja repondu ?"] = table["is_response_generated"].map(lambda value: "oui" if value else "non")
    return table


def page_simple_dashboard() -> None:
    st.title("Tableau de bord")
    counts = get_counts()
    labels = [
        ("Offres totales", "total"),
        ("Nouvelles offres", "new"),
        ("A analyser", "unanalyzed"),
        ("Analysees", "analyzed"),
        ("Favorites", "favorites"),
        ("Selectionnees", "selected"),
        ("Reponses pretes", "response_ready"),
        ("Postulees", "applied"),
        ("Rejetees / archivees", "rejected_archived"),
    ]
    cols = st.columns(3)
    for idx, (label, key) in enumerate(labels):
        cols[idx % 3].metric(label, counts.get(key, 0))

    st.subheader("Prochaines actions conseillees")
    profile = get_profile()
    actions = []
    if not profile.get("target_role"):
        actions.append("Renseigner le profil")
    if counts.get("total", 0) == 0:
        actions.append("Recuperer des offres")
    if counts.get("unanalyzed", 0) > 0:
        actions.append("Analyser les nouvelles offres")
    if counts.get("analyzed", 0) > 0 and counts.get("favorites", 0) == 0 and counts.get("selected", 0) == 0:
        actions.append("Choisir les meilleures offres")
    if counts.get("favorites", 0) or counts.get("selected", 0):
        actions.append("Generer les reponses pour les offres choisies")
    if actions:
        for action in actions:
            st.markdown(f"- {action}")
    else:
        st.info("Continuer a suivre les statuts et postuler manuellement.")


def split_profile_text(value: str) -> list[str]:
    return [part.strip() for part in str(value or "").replace("\n", ",").split(",") if part.strip()]


def profile_payload_from_session() -> dict:
    constraints = {
        "remote": bool(st.session_state.get("profile_constraint_remote", False)),
        "hybrid": bool(st.session_state.get("profile_constraint_hybrid", False)),
        "full_time": bool(st.session_state.get("profile_constraint_full_time", False)),
        "alternance": bool(st.session_state.get("profile_constraint_alternance", False)),
        "internship": bool(st.session_state.get("profile_constraint_internship", False)),
        "cdi": bool(st.session_state.get("profile_constraint_cdi", False)),
        "cdd": bool(st.session_state.get("profile_constraint_cdd", False)),
    }

    return {
        "first_name": st.session_state.get("profile_first_name", ""),
        "target_role": st.session_state.get("profile_target_role", ""),
        "target_location": st.session_state.get("profile_target_location", ""),
        "experience_level": st.session_state.get("profile_experience_level", ""),
        "job_types": split_profile_text(st.session_state.get("profile_job_types", "")),
        "business_keywords": split_profile_text(st.session_state.get("profile_business_keywords", "")),
        "main_skills": split_profile_text(st.session_state.get("profile_main_skills", "")),
        "target_sectors": split_profile_text(st.session_state.get("profile_target_sectors", "")),
        "avoid_sectors": split_profile_text(st.session_state.get("profile_avoid_sectors", "")),
        "constraints": constraints,
    }


def autosave_profile_and_cv() -> None:
    persist_ui_state(PROFILE_UI_KEYS)
    save_profile(profile_payload_from_session())

    RESUME_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESUME_PATH.write_text(str(st.session_state.get("profile_resume_text", "")), encoding="utf-8")


def page_simple_profile() -> None:
    restore_ui_state_from_disk(PROFILE_UI_KEYS)

    st.title("Profil / CV")
    col1, col2 = st.columns(2)

    with col1:
        st.text_input("Prenom", key="profile_first_name", on_change=autosave_profile_and_cv)
        st.text_input("Metier recherche", key="profile_target_role", on_change=autosave_profile_and_cv)
        st.text_input("Localisation recherchee", key="profile_target_location", on_change=autosave_profile_and_cv)
        st.text_input("Niveau d'experience", key="profile_experience_level", on_change=autosave_profile_and_cv)
        st.text_area("Types de poste recherches", key="profile_job_types", on_change=autosave_profile_and_cv)
        st.text_area("Mots-cles metier", key="profile_business_keywords", on_change=autosave_profile_and_cv)

    with col2:
        st.text_area("Competences principales", key="profile_main_skills", on_change=autosave_profile_and_cv)
        st.text_area("Secteurs souhaites", key="profile_target_sectors", on_change=autosave_profile_and_cv)
        st.text_area("Secteurs a eviter", key="profile_avoid_sectors", on_change=autosave_profile_and_cv)
        st.checkbox("Remote", key="profile_constraint_remote", on_change=autosave_profile_and_cv)
        st.checkbox("Hybride", key="profile_constraint_hybrid", on_change=autosave_profile_and_cv)
        st.checkbox("Temps plein", key="profile_constraint_full_time", on_change=autosave_profile_and_cv)
        st.checkbox("Alternance", key="profile_constraint_alternance", on_change=autosave_profile_and_cv)
        st.checkbox("Stage", key="profile_constraint_internship", on_change=autosave_profile_and_cv)
        st.checkbox("CDI", key="profile_constraint_cdi", on_change=autosave_profile_and_cv)
        st.checkbox("CDD", key="profile_constraint_cdd", on_change=autosave_profile_and_cv)

    st.text_area("Texte complet du CV", height=360, key="profile_resume_text", on_change=autosave_profile_and_cv)

    autosave_profile_and_cv()
    st.caption("Sauvegarde automatique active dans data/inbox/profile.json, data/inbox/resume.md et data/inbox/ui_state.json.")

def page_simple_fetch() -> None:
    st.title("1. Recuperer des offres")
    restore_ui_state_from_disk(FETCH_UI_KEYS)

    site_labels = {
        "linkedin": "LinkedIn",
        "indeed": "Indeed",
        "glassdoor": "Glassdoor",
        "google": "Google Jobs",
    }

    keep_valid_multiselect("fetch_sites", list(site_labels.keys()))
    keep_valid_selection("fetch_period", ["all", "24h", "72h", "7d", "30d"], "all")
    keep_valid_selection("fetch_job_type", ["any", "fulltime", "parttime", "internship", "contract"], "any")
    keep_valid_selection("fetch_remote", ["any", "remote", "onsite"], "any")

    query = st.text_input("Poste recherche", key="fetch_query", on_change=autosave_ui_state)

    col1, col2, col3 = st.columns(3)
    with col1:
        city = st.text_input("Ville", key="fetch_city", on_change=autosave_ui_state)
    with col2:
        region = st.text_input("Region", key="fetch_region", on_change=autosave_ui_state)
    with col3:
        country = st.text_input("Pays", key="fetch_country", on_change=autosave_ui_state)

    sites = st.multiselect(
        "Sites a interroger",
        options=list(site_labels.keys()),
        format_func=lambda value: site_labels.get(value, value),
        key="fetch_sites",
        on_change=autosave_ui_state,
    )

    st.caption(
        "Le volume est regle automatiquement sur le maximum raisonnable. "
        "Le nombre reel depend des limites et blocages de chaque site."
    )

    period = st.selectbox(
        "Periode de publication",
        options=["all", "24h", "72h", "7d", "30d"],
        format_func=lambda value: {
            "all": "Toutes les dates disponibles",
            "24h": "Dernieres 24 heures",
            "72h": "Dernieres 72 heures",
            "7d": "Derniers 7 jours",
            "30d": "Derniers 30 jours",
        }[value],
        key="fetch_period",
        on_change=autosave_ui_state,
    )

    period_filter_active = period != "all"

    if period_filter_active:
        st.caption(
            "Quand une periode est choisie, les filtres type de contrat / teletravail "
            "sont laisses sur 'Peu importe' pour respecter les limites JobSpy."
        )

    col4, col5 = st.columns(2)
    with col4:
        job_type = st.selectbox(
            "Type de contrat",
            options=["any", "fulltime", "parttime", "internship", "contract"],
            format_func=lambda value: {
                "any": "Peu importe",
                "fulltime": "CDI / temps plein",
                "parttime": "Temps partiel",
                "internship": "Stage",
                "contract": "Contrat / freelance",
            }[value],
            disabled=period_filter_active,
            key="fetch_job_type",
            on_change=autosave_ui_state,
        )
    with col5:
        remote = st.selectbox(
            "Teletravail",
            options=["any", "remote", "onsite"],
            format_func=lambda value: {
                "any": "Peu importe",
                "remote": "Remote uniquement",
                "onsite": "Pas de filtre remote",
            }[value],
            disabled=period_filter_active,
            key="fetch_remote",
            on_change=autosave_ui_state,
        )

    linkedin_fetch_description = st.checkbox(
        "Recuperer les descriptions LinkedIn completes",
        help="Plus utile pour le scoring, mais plus lent et plus susceptible d'etre limite par LinkedIn.",
        key="fetch_linkedin_fetch_description",
        on_change=autosave_ui_state,
    )

    persist_ui_state(FETCH_UI_KEYS)
    submitted = st.button("Recuperer les offres", type="primary", key="fetch_submit_button")

    if submitted:
        if not query.strip():
            st.warning("Renseignez un poste recherche.")
            return
        if not sites:
            st.warning("Choisissez au moins un site.")
            return

        location_parts = [city.strip(), region.strip(), country.strip()]
        location = ", ".join(part for part in location_parts if part)

        hours_old = {
            "all": None,
            "24h": 24,
            "72h": 72,
            "7d": 24 * 7,
            "30d": 24 * 30,
        }[period]

        is_remote = None
        if not period_filter_active and remote == "remote":
            is_remote = True

        selected_job_type = None if period_filter_active or job_type == "any" else job_type

        google_search_term = None
        if "google" in sites:
            google_search_term = f"{query.strip()} jobs near {location}"

        try:
            fetch_jobs_to_csv(
                query=query.strip(),
                location=location,
                results=1000,
                country=country.strip() or "France",
                hours_old=hours_old,
                site=sites,
                output_csv=FETCHED_CSV_PATH,
                linkedin_fetch_description=linkedin_fetch_description,
                job_type=selected_job_type,
                is_remote=is_remote,
                google_search_term=google_search_term,
            )
            csv_ok, csv_message = csv_has_minimum_job_columns(FETCHED_CSV_PATH)
            if not csv_ok:
                st.warning(csv_message)
                return

            jobs = normalize_csv(FETCHED_CSV_PATH)
            if not jobs:
                st.warning("Aucune offre exploitable n'a été trouvée dans le CSV récupéré.")
                return

            summary = upsert_jobs_with_summary(
                SETTINGS.db_path,
                jobs,
                source_query=query.strip(),
                source_site=", ".join(sites),
            )
            st.success("Offres recuperees et ajoutees a l'historique.")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Recuperees", summary["input"])
            c2.metric("Nouvelles", summary["created"])
            c3.metric("Deja connues", summary["known"])
            c4.metric("Total historique", summary["total"])
        except JobSpyUnavailable as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Recherche impossible: {exc}")

    st.subheader("Apercu du dernier CSV")
    preview = read_csv_preview(FETCHED_CSV_PATH)
    st.dataframe(preview, use_container_width=True) if not preview.empty else st.info("Aucun CSV recupere.")


def page_simple_analyze() -> None:
    st.title("2. Analyser les offres")
    counts = get_counts()
    c1, c2, c3 = st.columns(3)
    c1.metric("Non analysees", counts.get("unanalyzed", 0))
    c2.metric("Deja analysees", counts.get("analyzed", 0))
    c3.metric("Favorites", counts.get("favorites", 0))
    reanalyze = st.checkbox(
        "Option avancee: reanalyser les offres deja analysees",
        key="analyze_force_reanalyze",
    )
    persist_ui_state(ANALYZE_UI_KEYS)
    if st.button(
        "Analyser uniquement les nouvelles offres" if not reanalyze else "Reanalyser les offres",
        type="primary",
        key="analyze_submit_button",
    ):
        _, logs = capture_logs(cmd_score, SETTINGS, reanalyze)
        for row in list_filtered_jobs(SETTINGS.db_path, analysis_state="analyzed"):
            write_analysis_outputs(SETTINGS, row)
        st.code(logs or "Analyse terminee.")
        st.info("Aucune lettre n'a ete generee. Les reponses se preparent uniquement a l'etape 4.")


def filtered_offer_rows() -> list[dict[str, object]]:
    recommendation_options = ["postuler", "a_creuser", "faible_priorite"]
    status_options = sorted(VALID_STATUSES)
    analysis_options = ["all", "new", "analyzed", "unanalyzed"]
    keep_valid_multiselect("consult_recommendations", recommendation_options)
    keep_valid_multiselect("consult_statuses", status_options)
    keep_valid_selection("consult_analysis_state", analysis_options, "all")

    min_score = st.slider("Score minimum", 0, 100, key="consult_min_score")
    recommendations = st.multiselect("Recommandation", recommendation_options, key="consult_recommendations")
    statuses = st.multiselect("Statut", status_options, key="consult_statuses")
    favorite_only = st.checkbox("Favoris uniquement", key="consult_favorites_only")
    unanswered_only = st.checkbox("Non repondu uniquement", key="consult_unanswered_only")
    company = st.text_input("Entreprise", key="consult_company")
    title_keyword = st.text_input("Mot-cle dans le titre", key="consult_title_keyword")
    analysis_state = st.selectbox("Offres", analysis_options, format_func=lambda x: {
        "all": "Toutes",
        "new": "Nouvelles",
        "analyzed": "Analysees",
        "unanalyzed": "Non analysees",
    }[x], key="consult_analysis_state")
    persist_ui_state(CONSULT_UI_KEYS)
    rows = list_filtered_jobs(
        SETTINGS.db_path,
        min_score=min_score,
        recommendations=recommendations,
        statuses=statuses,
        favorite_only=favorite_only,
        unanswered_only=unanswered_only,
        company=company,
        title_keyword=title_keyword,
        analysis_state=analysis_state,
    )
    return rows_as_dicts(rows)


def page_simple_offers() -> None:
    st.title("3. Consulter les offres")
    rows = filtered_offer_rows()
    table = table_for_rows(rows)
    columns = [
        "Favori",
        "score",
        "recommendation",
        "title",
        "company",
        "location",
        "status",
        "Deja repondu ?",
        "url",
    ]
    st.dataframe(table[columns] if not table.empty else table, use_container_width=True)
    job_id = select_job("Choisir une offre pour agir", rows, key="consult_selected_offer")
    persist_ui_state(CONSULT_UI_KEYS)
    if job_id is None:
        return
    row = dict(get_job(SETTINGS.db_path, job_id))
    cols = st.columns(5)
    if cols[0].button(
        "Mettre en favori" if not row["is_favorite"] else "Retirer favori",
        key="consult_toggle_favorite_button",
    ):
        set_favorite(SETTINGS.db_path, job_id, not bool(row["is_favorite"]))
        st.rerun()
    if cols[1].button("Retenir", key="consult_select_button"):
        update_job_status(SETTINGS.db_path, job_id, "selected")
        st.rerun()
    if cols[2].button("Rejeter", key="consult_reject_button"):
        update_job_status(SETTINGS.db_path, job_id, "rejected")
        st.rerun()
    if cols[3].button("Archiver", key="consult_archive_button"):
        update_job_status(SETTINGS.db_path, job_id, "archived")
        st.rerun()
    if cols[4].button("Voir detail", key="consult_view_detail_button"):
        st.session_state["detail_job_id"] = job_id
        st.info("Ouvrez la page 'Detail d'une offre' pour consulter le detail.")


def response_candidates(threshold: int) -> list[dict[str, object]]:
    rows = []
    for row in rows_as_dicts():
        score = row["score"] if row["score"] is not None else 0
        if row["is_favorite"] or row["status"] in {"selected", "favorite"} or int(score) >= threshold:
            rows.append(row)
    return rows


def page_simple_prepare_response() -> None:
    st.title("4. Preparer une reponse")
    threshold = st.slider(
        "Inclure aussi les offres avec un score superieur a",
        0,
        100,
        key="response_threshold",
    )
    rows = response_candidates(threshold)
    persist_ui_state(RESPONSE_UI_KEYS)

    if not rows:
        st.info("Aucune offre candidate. Mettez une offre en favori, retenez-la, ou baissez le seuil.")
        return

    job_id = select_job("Offre pour laquelle preparer une reponse", rows, key="response_selected_offer")
    persist_ui_state(RESPONSE_UI_KEYS)
    if job_id is None:
        return

    row = dict(get_job(SETTINGS.db_path, job_id))
    analysis = load_analysis(row)

    st.metric("Score", row["score"] or 0)
    st.write(f"Recommandation: `{row['recommendation'] or '-'}`")
    st.write(analysis.get("summary") or "Pas encore de resume d'analyse.")
    st.write("Points forts:", analysis.get("strengths") or [])
    st.write("Points faibles:", analysis.get("weaknesses") or [])

    if row.get("url"):
        st.link_button("Ouvrir l'offre", str(row["url"]))

    already = bool(row["is_response_generated"])
    if not already:
        if st.button("Generer la reponse a cette offre", type="primary", key="response_generate_button"):
            folder = generate_response_for_job(SETTINGS, job_id, read_resume())
            st.success(f"Reponse generee dans `{folder.relative_to(ROOT_DIR)}`.")
            st.rerun()
    else:
        st.success("Une reponse existe deja pour cette offre.")
        if st.button("Regenerer la reponse", key="response_regenerate_button"):
            folder = generate_response_for_job(SETTINGS, job_id, read_resume())
            st.success(f"Reponse regeneree dans `{folder.relative_to(ROOT_DIR)}`.")
            st.rerun()


def delete_jobs_by_analysis_state(db_path, mode, *, delete_outputs: bool = False):
    import shutil
    import sqlite3

    where_by_mode = {
        "unanalyzed": """
            (
                COALESCE(status, 'new') IN ('new', 'imported', 'fetched')
                OR (
                    score IS NULL
                    AND recommendation IS NULL
                    AND analysis_json IS NULL
                    AND COALESCE(status, 'new') NOT IN (
                        'analyzed', 'selected', 'favorite',
                        'applied', 'rejected', 'archived'
                    )
                )
            )
        """,
        "analyzed": """
            (
                analysis_json IS NOT NULL
                OR score IS NOT NULL
                OR recommendation IS NOT NULL
                OR COALESCE(status, 'new') IN (
                    'analyzed', 'selected', 'favorite',
                    'applied', 'rejected', 'archived'
                )
            )
        """,
        "all": "1 = 1",
    }

    if mode not in where_by_mode:
        raise ValueError(f"Mode de suppression inconnu: {mode}")

    where_clause = where_by_mode[mode]
    outputs_deleted = 0

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(f"SELECT * FROM jobs WHERE {where_clause}").fetchall()
        ids = [int(row["id"]) for row in rows]

        if not ids:
            return {"deleted": 0, "outputs_deleted": 0}

        if delete_outputs:
            for row in rows:
                output_dir = output_dir_for_job(SETTINGS, row)
                if output_dir.exists():
                    if output_dir.is_dir():
                        shutil.rmtree(output_dir)
                    else:
                        output_dir.unlink()
                    outputs_deleted += 1

        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM jobs WHERE id IN ({placeholders})", ids)
        conn.commit()

    return {"deleted": len(ids), "outputs_deleted": outputs_deleted}


def orphan_output_items() -> list[Path]:
    output_root = SETTINGS.output_dir
    if not output_root.exists():
        return []

    expected = set()
    for row in list_jobs(SETTINGS.db_path):
        expected.add(output_dir_for_job(SETTINGS, row).resolve())

    items = []
    for item in output_root.iterdir():
        if item.name == ".gitkeep":
            continue
        if item.resolve() not in expected:
            items.append(item)

    return items


def delete_orphan_output_items() -> dict[str, int]:
    import shutil

    deleted = 0
    for item in orphan_output_items():
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()
        deleted += 1

    return {"deleted": deleted}


def page_simple_cleanup() -> None:
    st.title("Gestion / suppression des offres")

    counts = get_counts()

    st.subheader("Offres en base")
    col1, col2, col3 = st.columns(3)
    col1.metric("Total", counts.get("total", 0))
    col2.metric("Analysees", counts.get("analyzed", 0))
    col3.metric("Non analysees", counts.get("unanalyzed", 0))

    st.divider()

    st.subheader("Supprimer des offres de la base")
    st.write("Cette action retire les offres de SQLite. Elle ne lance aucune recherche et aucune analyse.")

    delete_options = ["none", "unanalyzed", "analyzed", "all"]
    keep_valid_selection("cleanup_delete_mode", delete_options, "none")
    delete_mode = st.radio(
        "Quelles offres supprimer ?",
        options=delete_options,
        format_func=lambda value: {
            "none": "Ne rien supprimer",
            "unanalyzed": "Supprimer uniquement les offres non analysees",
            "analyzed": "Supprimer uniquement les offres analysees",
            "all": "Supprimer toutes les offres",
        }[value],
        key="cleanup_delete_mode",
    )

    target_count = {
        "none": 0,
        "unanalyzed": counts.get("unanalyzed", 0),
        "analyzed": counts.get("analyzed", 0),
        "all": counts.get("total", 0),
    }[delete_mode]

    delete_outputs = False
    if delete_mode != "none":
        st.warning(f"{target_count} offre(s) seront supprimee(s) de la base.")
        delete_outputs = st.checkbox(
            "Supprimer aussi les dossiers d'analyse correspondants dans data/outputs",
            key="cleanup_delete_outputs",
        )

        if st.button(
            "Supprimer les offres selectionnees",
            type="primary",
            disabled=target_count <= 0,
            key="cleanup_delete_jobs_button",
        ):
            result = delete_jobs_by_analysis_state(
                SETTINGS.db_path,
                delete_mode,
                delete_outputs=delete_outputs,
            )
            st.success(
                f"Suppression terminee: {result['deleted']} offre(s) supprimee(s), "
                f"{result['outputs_deleted']} dossier(s) d'analyse supprime(s)."
            )
            st.rerun()

    st.divider()

    st.subheader("Nettoyer les anciennes analyses sans offre en base")
    orphan_items = orphan_output_items()

    if orphan_items:
        st.warning(f"{len(orphan_items)} ancien(s) dossier(s)/fichier(s) d'analyse existent sans offre en base.")
        if st.button("Supprimer les anciennes analyses orphelines", type="secondary", key="cleanup_delete_orphans_button"):
            result = delete_orphan_output_items()
            st.success(f"Nettoyage termine: {result['deleted']} element(s) supprime(s).")
            st.rerun()
    else:
        st.info("Aucune ancienne analyse orpheline a nettoyer.")

    st.divider()

    st.subheader("Nettoyer les fichiers des offres rejetees / archivees")
    st.write("Cette action supprime seulement les fichiers generes pour les offres rejetees ou archivees.")

    rejected_archived = counts.get("rejected_archived", 0)

    if rejected_archived <= 0:
        st.info("Aucune offre rejetee ou archivee a nettoyer.")
        persist_ui_state(CLEANUP_UI_KEYS)
        return

    st.write(f"{rejected_archived} offre(s) rejetee(s) ou archivee(s) peuvent etre nettoyee(s).")
    only_non_favorites = st.checkbox(
        "Nettoyer seulement les offres non favorites",
        key="cleanup_only_non_favorites",
    )
    persist_ui_state(CLEANUP_UI_KEYS)

    if st.button("Nettoyer les fichiers", type="secondary", key="cleanup_clean_rejected_button"):
        result = clean_outputs_for_rejected_jobs(SETTINGS, only_non_favorites=only_non_favorites)
        st.success(f"Nettoyage termine: {result['cleaned']} offre(s), {result['skipped']} ignoree(s).")


def page_status() -> None:
    st.title("Accueil / statut")
    ok, models, message = ollama_info()
    counts = get_counts()
    col1, col2, col3 = st.columns(3)
    col1.metric("Offres en base", counts.get("total", 0))
    col2.metric("Offres analysees", counts.get("analyzed", 0))
    col3.metric("Nouvelles offres", counts.get("new", 0))
    st.subheader("Ollama")
    st.write(message)
    st.write(f"Modele utilise: `{SETTINGS.ollama_model}`")
    if ok:
        st.success("Ollama est disponible.")
        st.write(models or "Aucun modele detecte.")
    else:
        st.warning("Le scoring utilisera le fallback local tant qu'Ollama est indisponible.")


def page_cv() -> None:
    restore_ui_state_from_disk(["profile_resume_text"])

    st.title("CV")
    st.write(f"Fichier local: `{RESUME_PATH.relative_to(ROOT_DIR)}`")
    st.text_area(
        "Contenu du CV Markdown",
        height=520,
        key="profile_resume_text",
        on_change=autosave_profile_and_cv,
    )

    autosave_profile_and_cv()
    st.caption("Sauvegarde automatique active dans data/inbox/resume.md.")

def page_fetch_jobs() -> None:
    st.title("Recherche d'offres")
    page_simple_fetch()


def page_import_csv() -> None:
    st.title("Import CSV")
    uploaded = st.file_uploader("Uploader un CSV d'offres", type=["csv"], key="import_csv_upload")
    if uploaded is not None:
        JOBS_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
        JOBS_CSV_PATH.write_bytes(uploaded.getvalue())
        st.success(f"CSV sauvegarde dans `{JOBS_CSV_PATH.relative_to(ROOT_DIR)}`")
    preview = read_csv_preview(JOBS_CSV_PATH)
    st.dataframe(preview, use_container_width=True) if not preview.empty else st.info("Aucun CSV a afficher.")
    if st.button("Importer dans la base", type="primary", key="import_csv_button"):
        jobs = normalize_csv(JOBS_CSV_PATH)
        count = upsert_jobs(SETTINGS.db_path, jobs)
        st.success(f"{count} offre(s) importee(s) ou mise(s) a jour.")


def page_jobs() -> None:
    st.title("Offres")
    page_simple_offers()


def page_generation() -> None:
    st.title("Scoring / generation")
    if st.button("Analyser toutes les nouvelles offres", type="primary", key="generation_score_button"):
        _, logs = capture_logs(cmd_score, SETTINGS, False)
        st.code(logs or "Termine.")
    if st.button("Regenerer les sorties et les lettres", key="generation_letters_button"):
        _, logs = capture_logs(cmd_generate_letters, SETTINGS)
        st.code(logs or "Termine.")
    default_input = FETCHED_CSV_PATH if FETCHED_CSV_PATH.exists() else JOBS_CSV_PATH
    if st.button("Lancer le pipeline complet", key="generation_run_all_button"):
        _, logs = capture_logs(cmd_run_all, SETTINGS, default_input)
        st.code(logs or "Termine.")


def page_job_detail() -> None:
    st.title("Detail d'une offre")
    preferred = st.session_state.get("detail_job_id")
    rows = rows_as_dicts()
    if not rows:
        st.info("Aucune offre en base.")
        return
    if preferred and get_job(SETTINGS.db_path, int(preferred)):
        job_id = int(preferred)
        st.caption(f"Offre selectionnee depuis la page consulter: #{job_id}")
    else:
        job_id = select_job(key="detail_selected_offer")
    if job_id is None:
        return
    row = get_job(SETTINGS.db_path, job_id)
    if row is None:
        st.error("Offre introuvable.")
        return
    job = dict(row)
    folder = output_dir_for_job(SETTINGS, job)
    cols = st.columns(6)
    if cols[0].button("Favori" if not job["is_favorite"] else "Retirer favori", key="detail_toggle_favorite_button"):
        set_favorite(SETTINGS.db_path, job_id, not bool(job["is_favorite"]))
        st.rerun()
    if cols[1].button("Retenir", key="detail_select_button"):
        update_job_status(SETTINGS.db_path, job_id, "selected")
        st.rerun()
    if cols[2].button("Rejeter", key="detail_reject_button"):
        update_job_status(SETTINGS.db_path, job_id, "rejected")
        st.rerun()
    if cols[3].button("Archiver", key="detail_archive_button"):
        update_job_status(SETTINGS.db_path, job_id, "archived")
        st.rerun()
    if cols[4].button("Generer reponse", key="detail_generate_response_button"):
        generate_response_for_job(SETTINGS, job_id, read_resume())
        st.rerun()
    if job.get("url"):
        cols[5].link_button("Ouvrir URL", str(job["url"]))

    show_markdown_file(folder / "job.md", "Offre", "Le fichier job.md n'existe pas encore.")
    show_markdown_file(folder / "analysis.md", "Analyse", "Analyse absente. Lancez l'analyse des offres.")
    if (folder / "analysis.json").exists():
        st.subheader("Analyse JSON")
        st.json(json.loads((folder / "analysis.json").read_text(encoding="utf-8")))
    if not job["is_response_generated"]:
        st.info("Cliquez sur Generer la reponse si vous voulez preparer une candidature pour cette offre.")
    else:
        cover_short = folder / "cover_letter_short.md"
        cover = folder / "cover_letter.md"
        advice = folder / "resume_advice.md"
        show_markdown_file(advice, "Conseils CV")
        show_markdown_file(cover_short, "Lettre courte")
        if cover_short.exists():
            copy_button("Copier la lettre courte", cover_short.read_text(encoding="utf-8"), "copy-short")
        show_markdown_file(cover, "Lettre complete")
        if cover.exists():
            copy_button("Copier la lettre complete", cover.read_text(encoding="utf-8"), "copy-full")


SIMPLE_PAGES = {
    "Tableau de bord": page_simple_dashboard,
    "1. Recuperer des offres": page_simple_fetch,
    "2. Analyser les offres": page_simple_analyze,
    "3. Consulter les offres": page_simple_offers,
    "4. Preparer une reponse": page_simple_prepare_response,
    "Profil / CV": page_simple_profile,
    "Nettoyage": page_simple_cleanup,
}

ADVANCED_PAGES = {
    "Accueil / statut": page_status,
    "CV": page_cv,
    "Recherche d'offres": page_fetch_jobs,
    "Import CSV": page_import_csv,
    "Offres": page_jobs,
    "Scoring / generation": page_generation,
    "Detail d'une offre": page_job_detail,
}


st.sidebar.title("Pipeline emploi local")
sync_ui_state_for_run()

keep_valid_selection("ui_mode", ["Mode simple", "Mode avance"], "Mode simple")
mode = st.sidebar.radio(
    "Mode",
    ["Mode simple", "Mode avance"],
    key="ui_mode",
    on_change=autosave_ui_state,
)

pages = SIMPLE_PAGES if mode == "Mode simple" else ADVANCED_PAGES
page_key = "ui_page_simple" if mode == "Mode simple" else "ui_page_advanced"

keep_valid_selection(page_key, list(pages.keys()), list(pages.keys())[0])
page_name = st.sidebar.radio(
    "Navigation",
    list(pages.keys()),
    key=page_key,
    on_change=autosave_ui_state,
)

st.sidebar.caption("Aucune candidature automatique. Les reponses sont generees seulement sur clic.")
_ = pages[page_name]()
persist_ui_state(PERSISTED_UI_KEYS)
