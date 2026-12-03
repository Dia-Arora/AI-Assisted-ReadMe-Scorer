#!/bin/bash
# Double-click in Finder to start the rollback + audit demo (macOS opens it in Terminal).
#
# Starts the API on http://127.0.0.1:8012 serving the DEMO registry's `production` alias
# (phase3/outputs/rollback_demo/, a copy - the project's mlflow.db is never changed) and
# opens the admin page in your browser. Close the Terminal window (or press Ctrl+C) to stop.
#
# Every start rebuilds a FRESH demo copy (version 2 in use, ready to roll back to version 1).
# Keep the previous demo copy and its records instead:   KEEP=1 ./phase3/scripts/rollback_demo.command
set -e
cd "$(dirname "$0")/../.."
ROOT="$(pwd)"
DEMO="$ROOT/phase3/outputs/rollback_demo"
PORT=8012

if [ ! -f .venv/bin/activate ]; then
  echo "The project's Python environment (.venv) was not found. See phase3/README.md."
  read -r -p "Press Return to close." _
  exit 1
fi
source .venv/bin/activate
export MLFLOW_DISABLE_AGENT_HINT=1

if [ "${KEEP:-0}" = "1" ]; then
  python phase3/scripts/rollback_demo.py
else
  python phase3/scripts/rollback_demo.py --reset
fi

# Fresh random tokens for this session only (never written to the repository).
ADMIN_TOKEN="admin-$(python -c 'import secrets; print(secrets.token_hex(6))')"
AUDITOR_TOKEN="auditor-$(python -c 'import secrets; print(secrets.token_hex(6))')"
printf 'Administrator (DA): %s\nAuditor: %s\n' "$ADMIN_TOKEN" "$AUDITOR_TOKEN" > "$DEMO/tokens.txt"

export MODEL_SOURCE=registry
export MODEL_REGISTRY_ALIAS=production
export MLFLOW_TRACKING_URI="sqlite:///$DEMO/mlflow.db"
export PHASE3_DB_URL="sqlite:///$DEMO/phase3_demo.db"
export PHASE3_TRAFFIC_TYPE=demo
export PHASE3_ENVIRONMENT=demo
export PHASE3_ADMIN_TOKENS="DA=$ADMIN_TOKEN"
export PHASE3_AUDITOR_TOKENS="Auditor=$AUDITOR_TOKEN"

echo
echo "================================================================"
echo " Rollback demo  -  http://127.0.0.1:$PORT/ui/#/admin/rollback"
echo
echo " Administrator token (can roll back): $ADMIN_TOKEN"
echo " Auditor token (read only):           $AUDITOR_TOKEN"
echo " (also saved in phase3/outputs/rollback_demo/tokens.txt)"
echo
echo " Close this window to stop the demo."
echo "================================================================"
echo

(sleep 6 && open "http://127.0.0.1:$PORT/ui/#/admin/rollback") &
exec uvicorn main:app --app-dir phase2/app/backend --host 127.0.0.1 --port $PORT
