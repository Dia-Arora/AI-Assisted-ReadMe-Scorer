# README Quality Analyzer (Phase 2): FastAPI backend + React frontend + Model A.
#
# Build the bundle first (copies Model A files and a portable copy of the MLflow registry):
#     python phase2/deploy/build_bundle.py
#     docker compose up --build
# Full instructions: phase2/deploy/DOCKER.md
#
# No secrets are baked in. The image contains only the files listed below; everything
# else is excluded by .dockerignore.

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

# 1. dependencies (cached layer: only rebuilt when the requirements change)
COPY phase2/deploy/requirements-docker.txt /tmp/requirements-docker.txt
RUN pip install -r /tmp/requirements-docker.txt && rm /tmp/requirements-docker.txt

# 2. application code (same folder layout as the repository, so no path changes are needed)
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

# 3. models, train.csv and the portable registry (made by build_bundle.py):
#    bundle/models -> /app/models, bundle/data -> /app/data, bundle/mlflow_registry -> /app/mlflow_registry
COPY phase2/deploy/bundle/ /app/

# 4. run as a non-root user; MLflow opens the sqlite registry read/write, so it owns that folder
RUN useradd --create-home --uid 1000 app \
 && mkdir -p /app/mlflow_registry /app/phase3/outputs \
 && chown -R app:app /app/mlflow_registry /app/phase3/outputs
USER app

# MODEL_SOURCE=registry loads models:/readme-quality-{classifier,regressor}@candidate.
# Set MODEL_SOURCE=files to load /app/models/*.joblib instead (same models, MD5-checked).
# PORT can be overridden by the hosting platform.
ENV MODEL_SOURCE=registry \
    MLFLOW_TRACKING_URI=sqlite:////app/mlflow_registry/mlflow.db \
    PORT=8000

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import os,urllib.request,json; r=json.load(urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health')); exit(0 if r['models_loaded'] else 1)"

CMD ["sh", "-c", "exec uvicorn main:app --app-dir phase2/app/backend --host 0.0.0.0 --port ${PORT}"]
