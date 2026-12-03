#!/bin/bash
# Double-click in Finder to start the README Quality Analyzer with its MLOps Control Centre.
# (macOS opens it in Terminal. Close that window, or press Ctrl+C, to stop.)
#
#   Public site:            http://127.0.0.1:8020/ui/
#   MLOps Control Centre:   http://127.0.0.1:8020/ui/#/admin/overview
#
# It serves Model A from the project's MLflow registry (alias @candidate, as on Render) and
# reads the project's real Phase 3 store. Predictions you make here are labelled "local",
# so they never count as production traffic. Fresh admin/auditor tokens are created for
# this session only and printed below (and saved in phase3/outputs/control_centre_tokens.txt).
#
# To demonstrate a rollback, use phase3/scripts/rollback_demo.command instead (a copy of
# the registry, so the real one is never changed).
set -e
cd "$(dirname "$0")"
PORT=8020

if [ ! -f .venv/bin/activate ]; then
  echo "The project's Python environment (.venv) was not found. See README.md (setup)."
  read -r -p "Press Return to close." _
  exit 1
fi
source .venv/bin/activate
export MLFLOW_DISABLE_AGENT_HINT=1

ADMIN_TOKEN="admin-$(python -c 'import secrets; print(secrets.token_hex(6))')"
AUDITOR_TOKEN="auditor-$(python -c 'import secrets; print(secrets.token_hex(6))')"
mkdir -p phase3/outputs
printf 'Administrator (DA): %s\nAuditor: %s\n' "$ADMIN_TOKEN" "$AUDITOR_TOKEN" > phase3/outputs/control_centre_tokens.txt

export MODEL_SOURCE=registry
export MODEL_REGISTRY_ALIAS=candidate
export PHASE3_TRAFFIC_TYPE=local
export PHASE3_ADMIN_TOKENS="DA=$ADMIN_TOKEN"
export PHASE3_AUDITOR_TOKENS="Auditor=$AUDITOR_TOKEN"

echo
echo "================================================================"
echo " README Quality Analyzer        http://127.0.0.1:$PORT/ui/"
echo " MLOps Control Centre           http://127.0.0.1:$PORT/ui/#/admin/overview"
echo
echo " Administrator token: $ADMIN_TOKEN"
echo " Auditor token:       $AUDITOR_TOKEN"
echo " (also saved in phase3/outputs/control_centre_tokens.txt)"
echo
echo " Close this window to stop."
echo "================================================================"
echo

(sleep 6 && open "http://127.0.0.1:$PORT/ui/") &
exec uvicorn main:app --app-dir phase2/app/backend --host 127.0.0.1 --port $PORT
