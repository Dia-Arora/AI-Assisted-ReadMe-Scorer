# README Quality Analyzer: image for Render (built by Render straight from GitHub).
#
# Same app as the root Dockerfile, but the model files, train.csv and the portable MLflow
# registry copy are NOT taken from the Mac. A first "fetch" stage downloads them from the
# DagsHub DVC remote, checks the Model A MD5s, and only the files are copied into the final
# image. The DagsHub token reaches the build as a Render Secret File (BuildKit secret mount):
# it is never stored in an image layer, in git or in the final image.
#
# Render settings (render.yaml at the repository root):
#   dockerfilePath: ./phase2/deploy/render/Dockerfile   dockerContext: .
#   Secret File  dagshub_token      = a DagsHub access token (read access is enough)
#   Env var      DAGSHUB_USER       = DagsHub user name (not secret)
# Local test (Docker Desktop):
#   docker build -f phase2/deploy/render/Dockerfile \
#     --secret id=dagshub_token,src=<file with the token> --build-arg DAGSHUB_USER=<user> .

# ---------- stage 1: download models, data and registry copy with DVC ----------
FROM python:3.12.14-slim AS fetch
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN pip install "dvc==3.67.1"
WORKDIR /repo
# only the DVC metadata (which files, which hashes, which remote); no data, no secrets
COPY .dvc/config .dvc/config
COPY dvc.yaml dvc.lock params.yaml ./
COPY phase2/deploy/bundle/mlflow_registry.dvc phase2/deploy/bundle/mlflow_registry.dvc
COPY phase2/model_checksums.json phase2/model_checksums.json
# selection.json is small and tracked by git (cache: false in dvc.yaml), not by DVC
COPY models/selection.json models/selection.json

ARG DAGSHUB_USER
# The token is only readable during this one RUN; config.local is deleted in the same step
# so it is not kept in the layer.
RUN --mount=type=secret,id=dagshub_token,required=true \
    set -e; \
    test -n "$DAGSHUB_USER" || { echo "DAGSHUB_USER is not set"; exit 1; }; \
    dvc config --local core.no_scm true; \
    dvc remote modify --local dagshub user "$DAGSHUB_USER"; \
    dvc remote modify --local dagshub password "$(tr -d '\r\n' < /run/secrets/dagshub_token)"; \
    dvc pull -r dagshub models/classifier.joblib models/regressor.joblib \
        data/processed/train.csv phase2/deploy/bundle/mlflow_registry.dvc \
      || { rm -f .dvc/config.local; echo "DVC pull failed: check the dagshub_token Secret File and DAGSHUB_USER in Render"; exit 1; }; \
    rm -f .dvc/config.local; \
    rm -rf .dvc/cache /root/.cache

# Same layout build_bundle.py makes; refuse to continue if a model file is different
RUN set -e; mkdir -p /bundle/models /bundle/data/processed; \
    cp models/classifier.joblib models/regressor.joblib models/selection.json /bundle/models/; \
    cp data/processed/train.csv /bundle/data/processed/; \
    cp -r phase2/deploy/bundle/mlflow_registry /bundle/mlflow_registry; \
    python - <<'PY'
import hashlib, json, pathlib
exp = json.loads(pathlib.Path("phase2/model_checksums.json").read_text())
for name, md5 in exp.items():
    got = hashlib.md5(pathlib.Path("/bundle/models", name).read_bytes()).hexdigest()
    assert got == md5, f"{name}: {got} != {md5}"
    print(f"{name}: MD5 OK")
assert pathlib.Path("/bundle/mlflow_registry/mlflow.db").exists(), "registry copy missing"
PY

# ---------- stage 2: the app (same as the root Dockerfile) ----------
FROM python:3.12.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MLFLOW_DISABLE_AGENT_HINT=1

# LightGBM needs the OpenMP runtime (libgomp) on Linux
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# mlflow is pinned to 3.17.1 here: 3.18 cannot read the bundled registry copy
COPY phase2/deploy/requirements-docker.txt /tmp/requirements-docker.txt
RUN pip install -r /tmp/requirements-docker.txt && rm /tmp/requirements-docker.txt

COPY src/features.py src/features.py
COPY phase2/model_checksums.json phase2/model_checksums.json
COPY phase2/src/p2common.py phase2/src/safe_predict.py phase2/src/samples.py phase2/src/
COPY phase2/app/backend/main.py phase2/app/backend/service.py phase2/app/backend/
COPY phase2/app/improvement_suggestions.py phase2/app/improvement_suggestions.py
COPY phase2/app/frontend/index.html phase2/app/frontend/styles.css phase2/app/frontend/
COPY phase2/app/frontend/js/ phase2/app/frontend/js/
COPY phase2/deploy/check_container.py phase2/deploy/check_container.py
# Phase 3 runtime: prediction/audit logging, /metrics, /feedback (phase3/core/integration.py).
# SHAP, NannyML and Streamlit are NOT installed in the image (offline tools).
COPY phase3/__init__.py phase3/__init__.py
COPY phase3/config/phase3.yaml phase3/config/phase3.yaml
COPY phase3/core/ phase3/core/
COPY phase3/pipeline/__init__.py phase3/pipeline/feedback.py phase3/pipeline/

# models -> /app/models, train.csv -> /app/data/processed, registry -> /app/mlflow_registry
COPY --from=fetch /bundle/ /app/

RUN useradd --create-home --uid 1000 app \
 && mkdir -p /app/phase3/outputs \
 && chown -R app:app /app/mlflow_registry /app/phase3/outputs
USER app

# Render sets PORT itself (10000 by default); 8000 is only the fallback
ENV MODEL_SOURCE=registry \
    MLFLOW_TRACKING_URI=sqlite:////app/mlflow_registry/mlflow.db \
    PORT=8000

EXPOSE 8000

CMD ["sh", "-c", "exec uvicorn main:app --app-dir phase2/app/backend --host 0.0.0.0 --port ${PORT}"]
