#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXTERNAL_DIR="${ROOT_DIR}/external"
AUDIT_FILE="${ROOT_DIR}/docs/REPO_AUDIT.md"
SUMMARY_TMP="${ROOT_DIR}/docs/.repo_audit_bootstrap.tmp"

mkdir -p "${EXTERNAL_DIR}" "$(dirname "${AUDIT_FILE}")"

REPOS=(
  "Resume-Matcher|https://github.com/srbhr/Resume-Matcher"
  "JobSpy|https://github.com/speedyapply/JobSpy"
  "jobsync|https://github.com/Gsync/jobsync"
  "open-resume|https://github.com/xitanggg/open-resume"
  "reactive-resume|https://github.com/amruthpillai/reactive-resume"
  "open-webui|https://github.com/open-webui/open-webui"
  "ollama|https://github.com/ollama/ollama"
  "linkedIn_auto_jobs_applier_with_AI|https://github.com/feder-cr/linkedIn_auto_jobs_applier_with_AI"
)

{
  echo "<!-- bootstrap-summary:start -->"
  echo "## Resume bootstrap"
  echo
  echo "Derniere execution du bootstrap: $(date -u +"%Y-%m-%dT%H:%M:%SZ")"
  echo
  echo "> Section generee automatiquement par le script. L'audit detaille plus bas reste manuel."
  echo
} > "${SUMMARY_TMP}"

for item in "${REPOS[@]}"; do
  name="${item%%|*}"
  url="${item#*|}"
  target="${EXTERNAL_DIR}/${name}"

  echo
  echo "== ${name} =="
  if [ -d "${target}/.git" ]; then
    echo "Mise a jour de ${name}"
    if ! git -C "${target}" pull --ff-only; then
      echo "Avertissement: impossible de mettre a jour ${name}, poursuite du bootstrap."
    fi
  else
    echo "Clonage de ${url}"
    if ! git clone --depth 1 "${url}" "${target}"; then
      echo "Avertissement: impossible de cloner ${url}, poursuite du bootstrap."
      {
        echo
        echo "### ${name}"
        echo
        echo "- URL: ${url}"
        echo "- Statut bootstrap: indisponible ou echec de clone"
      } >> "${SUMMARY_TMP}"
      continue
    fi
  fi

  license_file="$(find "${target}" -maxdepth 2 \( -iname 'LICENSE*' -o -iname 'COPYING*' \) | head -n 1 || true)"
  if [ -f "${target}/README.md" ]; then
    readme_file="${target}/README.md"
  else
    readme_file="$(find "${target}" -maxdepth 2 -iname 'README*' | sort | head -n 1 || true)"
  fi
  stack_files="$(find "${target}" -maxdepth 3 \( -iname 'package.json' -o -iname 'pyproject.toml' -o -iname 'requirements*.txt' -o -iname 'go.mod' -o -iname 'Dockerfile' -o -iname 'docker-compose*.yml' -o -iname 'docker-compose*.yaml' -o -iname 'compose*.yml' -o -iname 'compose*.yaml' \) | sed "s#${target}/##" | sort | tr '\n' ',' | sed 's/,$//' || true)"

  {
    echo
    echo "### ${name}"
    echo
    echo "- URL: ${url}"
    echo "- Statut bootstrap: present"
    echo "- README detecte: ${readme_file:-non detecte}"
    echo "- Licence detectee: ${license_file:-non detectee}"
    echo "- Fichiers stack detectes: ${stack_files:-non detectes}"
  } >> "${SUMMARY_TMP}"
done

echo "<!-- bootstrap-summary:end -->" >> "${SUMMARY_TMP}"

if [ -f "${AUDIT_FILE}" ] && grep -q "<!-- bootstrap-summary:start -->" "${AUDIT_FILE}"; then
  awk -v summary="${SUMMARY_TMP}" '
    BEGIN {
      while ((getline line < summary) > 0) replacement = replacement line "\n"
      close(summary)
    }
    /<!-- bootstrap-summary:start -->/ {
      printf "%s", replacement
      skipping = 1
      next
    }
    /<!-- bootstrap-summary:end -->/ {
      skipping = 0
      next
    }
    !skipping { print }
  ' "${AUDIT_FILE}" > "${AUDIT_FILE}.tmp" && mv "${AUDIT_FILE}.tmp" "${AUDIT_FILE}"
else
  {
    echo "# Audit des depots externes"
    echo
    cat "${SUMMARY_TMP}"
    if [ -f "${AUDIT_FILE}" ]; then
      echo
      sed '1{/^# Audit des depots externes$/d;}' "${AUDIT_FILE}"
    fi
  } > "${AUDIT_FILE}.tmp" && mv "${AUDIT_FILE}.tmp" "${AUDIT_FILE}"
fi

rm -f "${SUMMARY_TMP}"

echo
echo "Bootstrap termine. Voir ${AUDIT_FILE}"
