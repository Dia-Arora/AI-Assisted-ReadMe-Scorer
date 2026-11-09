#!/bin/sh
# Build the Docker image, start it, test it, stop it, and save the results.
#
# Run from the project root with the venv active and Docker Desktop running:
#     sh phase2/deploy/docker_smoke_test.sh
# Results: phase2/deploy/results/docker_build_test.txt
#
# Tests both model sources: MODEL_SOURCE=registry (default) and MODEL_SOURCE=files.
# Uses port 8000 on 127.0.0.1 (set HOST_PORT=8001 if 8000 is taken).
set -u
cd "$(dirname "$0")/../.."
OUT=phase2/deploy/results/docker_build_test.txt
PORT=${HOST_PORT:-8000}
URL=http://127.0.0.1:$PORT
mkdir -p phase2/deploy/results
FAIL=0

log() { echo "$@" | tee -a "$OUT"; }
check() {  # check <description> <command...>
  desc=$1; shift
  if "$@" >>"$OUT" 2>&1; then log "PASS  $desc"; else log "FAIL  $desc"; FAIL=1; fi
}
wait_healthy() {
  i=0
  while [ $i -lt 90 ]; do
    curl -sf "$URL/health" 2>/dev/null | grep -q '"models_loaded":true' && return 0
    i=$((i + 1)); sleep 2
  done
  return 1
}

: > "$OUT"
log "Docker build and test, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
log "$(docker --version)"
log "$(docker compose version)"
log ""

check "build bundle (models + portable registry copy)" python phase2/deploy/build_bundle.py
check "docker compose build" docker compose build
log "image size: $(docker image inspect readme-quality-analyzer:local --format '{{.Size}}' | awk '{printf "%.0f MB", $1/1e6}')"

for SOURCE in registry files; do
  log ""
  log "== MODEL_SOURCE=$SOURCE"
  MODEL_SOURCE=$SOURCE docker compose up -d >>"$OUT" 2>&1
  check "container becomes healthy (models loaded)" wait_healthy
  check "GET /health reports source=$SOURCE" sh -c "curl -sf $URL/health | tee /dev/stderr | grep -q '\"source\":\"$SOURCE\"'"
  check "GET / (app info)" curl -sf -o /dev/null "$URL/"
  check "POST /predict" sh -c "curl -sf -X POST $URL/predict -H 'content-type: application/json' --data-binary @phase2/app/backend/examples/good_val_readme.request.json | head -c 300"
  check "POST /predict/file" sh -c "printf '# Demo\n\n## Install\n\npip install demo\n' > /tmp/rqa_demo.md && curl -sf -F file=@/tmp/rqa_demo.md $URL/predict/file | head -c 200"
  check "POST /predict empty text -> 422" sh -c "test \"\$(curl -s -o /dev/null -w '%{http_code}' -X POST $URL/predict -H 'content-type: application/json' -d '{\"text\":\"\"}')\" = 422"
  check "GET /ui/ (React frontend)" curl -sf -o /dev/null "$URL/ui/"
  check "GET /ui/app.js" curl -sf -o /dev/null "$URL/ui/app.js"
  check "GET /docs (Swagger)" curl -sf -o /dev/null "$URL/docs"
  check "both registered models load in the container and match the files" \
        docker compose exec -T app python phase2/deploy/check_container.py
  log "memory: $(docker stats --no-stream --format '{{.MemUsage}}' readme-quality-analyzer)"
  docker compose down >>"$OUT" 2>&1
done

log ""
if [ $FAIL -eq 0 ]; then log "ALL DOCKER CHECKS PASSED"; else log "SOME DOCKER CHECKS FAILED (details above)"; fi
exit $FAIL
