"""README Quality Analyzer API (Phase 2).

Run from the project root (venv active):
    uvicorn main:app --app-dir phase2/app/backend --port 8000
Swagger UI: http://127.0.0.1:8000/docs   Frontend: http://127.0.0.1:8000/ui/

Every prediction goes through phase2/src/safe_predict.py (see service.py).

Phase 3 (phase3/core/integration.py) adds prediction/audit logging, Prometheus metrics
(GET /metrics), POST /feedback and POST /explain. It is optional: if it cannot be imported
the API runs exactly as in Phase 2. Response bodies are unchanged; a successful prediction
also gets an X-Prediction-ID header.
"""
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from service import (BORDERLINE_HIGH, BORDERLINE_LOW, DISCLAIMER, MAX_CHARS, THRESHOLD,
                     InputRejected, ModelService)

VERSION = "1.0.0"
FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
ALLOWED_EXTENSIONS = (".md", ".markdown", ".txt", ".rst")
MAX_UPLOAD_BYTES = 4 * MAX_CHARS          # 1M characters can take up to 4 bytes each in UTF-8
MAX_BODY_BYTES = 6 * MAX_CHARS            # JSON escaping can grow the text; hard stop above this

service = ModelService()

# ---------------------------------------------------------------- Phase 3 (optional)
PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
try:
    from phase3.core.integration import Phase3Integration
    phase3 = Phase3Integration(service=service, app_version=VERSION)
except Exception:                          # Phase 3 missing/broken: serve Phase 2 unchanged
    logging.getLogger(__name__).exception("Phase 3 integration disabled")
    phase3 = None


@asynccontextmanager
async def lifespan(app):
    service.load()                         # fail fast if models are missing or changed
    if phase3 is not None:
        phase3.on_startup()
    yield


app = FastAPI(
    title="README Quality Analyzer API",
    version=VERSION,
    description=(
        "Predicts a README's quality score (0-100) and a Good/Bad label with the final "
        "Phase 1 Model A (TF-IDF + README structure features; Logistic Regression "
        "classifier and LightGBM regressor). Inputs are validated by the Phase 2 wrapper "
        "`safe_predict.py`.\n\n**Limitation:** " + DISCLAIMER),
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"], allow_headers=["*"])


# ---------------------------------------------------------------- schemas
class PredictRequest(BaseModel):
    text: str = Field(..., description="Full README content (Markdown or plain text)",
                      examples=["# my-tool\n\nA CLI that does X.\n\n## Installation\n\n"
                                "pip install my-tool\n\n## Usage\n\nmy-tool --help\n"])


class Warning_(BaseModel):
    code: str
    message: str


class ClassifierOut(BaseModel):
    label: str = Field(..., description="'good' or 'bad' from the Logistic Regression classifier")
    probability_good: float = Field(..., description="Classifier probability of 'good'")


class RegressorOut(BaseModel):
    score: float = Field(..., description="LightGBM regressor score, clipped to 0-100")
    label_at_threshold: str = Field(..., description="'good' if score >= 61, else 'bad'")


class Suggestion(BaseModel):
    id: str = Field(..., description="Check id, e.g. 'installation'")
    section: str = Field(..., description="Human-readable name of the missing section")
    priority: str = Field(..., description="'high', 'medium' or 'low'")
    status: str = Field(..., description="'missing' or 'empty' (heading without content)")
    why: str = Field(..., description="Why this section matters")
    suggestion: str = Field(..., description="Practical suggestion")


class SectionCheck(BaseModel):
    id: str
    label: str
    present: bool
    status: str = Field(..., description="'present', 'empty' or 'missing'")


class ImprovementSuggestions(BaseModel):
    status: str = Field(..., description="'ok', or 'empty' when there is nothing to analyse")
    comprehensive: bool = Field(..., description="True when no high/medium suggestion is left")
    summary: str
    checks: List[SectionCheck]
    missing_sections: List[str]
    suggestions: List[Suggestion] = Field(..., description="Sorted high -> medium -> low")


class PredictResponse(BaseModel):
    status: str = Field(..., description="'good', 'bad' or 'borderline' (score 56-66)")
    score: float
    threshold: float
    borderline_band: List[float]
    classifier: ClassifierOut
    regressor: RegressorOut
    models_agree: bool
    disagreement: Optional[str] = None
    warnings: List[Warning_]
    input_stats: dict
    disclaimer: str
    model: dict
    improvement_suggestions: Optional[ImprovementSuggestions] = Field(
        None, description="Rule-based README improvement suggestions. Added after the "
                          "prediction; they never influence the score or the label.")


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


ERRORS = {400: {"model": ErrorResponse}, 413: {"model": ErrorResponse},
          415: {"model": ErrorResponse}, 422: {"model": ErrorResponse}}


def error(status, code, message):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


# ---------------------------------------------------------------- error handling
@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
        return error(413, "payload_too_large",
                     f"Request body is {int(length):,} bytes; the limit is {MAX_BODY_BYTES:,}.")
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def validation_handler(request, exc):
    parts = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", []) if x != "body") or "body"
        parts.append(f"{loc}: {e.get('msg')}")
    return error(422, "invalid_request",
                 "Invalid request. Send JSON like {\"text\": \"# My README ...\"}. "
                 + "; ".join(parts))


@app.exception_handler(InputRejected)
async def rejected_handler(request, exc):
    if exc.too_large:
        return error(413, "input_too_large", exc.reason)
    return error(422, "invalid_input", exc.reason)


@app.exception_handler(Exception)
async def unexpected_handler(request, exc):
    return error(500, "internal_error", "Prediction failed unexpectedly. Please try again.")


# ---------------------------------------------------------------- endpoints
@app.get("/", summary="Basic application information")
def root():
    return {
        "name": "README Quality Analyzer API",
        "version": VERSION,
        "model": "Model A (final): TF-IDF + README structure features; "
                 "Logistic Regression classifier + LightGBM regressor",
        "deployment_status": "candidate (not production-approved)",
        "threshold": THRESHOLD,
        "borderline_band": [BORDERLINE_LOW, BORDERLINE_HIGH],
        "max_characters": MAX_CHARS,
        "endpoints": {"GET /health": "health check", "POST /predict": "JSON {text}",
                      "POST /predict/file": "multipart upload of a README file",
                      "GET /docs": "Swagger UI", "GET /ui/": "web frontend"},
        "disclaimer": DISCLAIMER,
    }


@app.get("/health", summary="Health check")
def health():
    return {"status": "ok" if getattr(service, "loaded", False) else "loading",
            "models_loaded": getattr(service, "loaded", False), "model": service.info}


@app.post("/predict", response_model=PredictResponse, responses=ERRORS,
          summary="Predict from README text")
def predict(req: PredictRequest, response: Response):
    if phase3 is None:
        return service.predict(req.text)
    return phase3.predict("/predict", req.text, service.predict, response)


@app.post("/predict/file", response_model=PredictResponse, responses=ERRORS,
          summary="Predict from an uploaded README file (.md, .markdown, .txt, .rst)")
def predict_file(response: Response,
                 file: UploadFile = File(..., description="README file, UTF-8")):
    name = file.filename or ""
    if not name.lower().endswith(ALLOWED_EXTENSIONS):
        return _rejected(415, "unsupported_file_type",
                         f"'{name}' is not a README text file. Allowed: "
                         + ", ".join(ALLOWED_EXTENSIONS))
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return _rejected(413, "input_too_large",
                         f"File is larger than {MAX_UPLOAD_BYTES:,} bytes.")
    if not data:
        return _rejected(422, "invalid_input", "The uploaded file is empty.")
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]                     # strip UTF-8 BOM
    if phase3 is None:
        return service.predict(data)        # bytes are decoded/validated by safe_predict
    return phase3.predict("/predict/file", data, service.predict, response)


def _rejected(status, code, message):
    """Error response for /predict/file's own checks (also recorded by Phase 3)."""
    if phase3 is not None:
        phase3.log_rejection("/predict/file", status, message)
    return error(status, code, message)


@app.get("/ui", include_in_schema=False)
def ui_redirect():
    return RedirectResponse("/ui/")


if phase3 is not None:
    phase3.install(app)                     # /metrics, /feedback, /explain, HTTP metrics

if FRONTEND_DIR.exists():
    app.mount("/ui", StaticFiles(directory=FRONTEND_DIR, html=True), name="ui")
