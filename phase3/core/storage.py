"""Persistent store for prediction records, feedback, audit events and monitoring runs.

SQLAlchemy Core (already installed with MLflow), so the same code runs on:
  * SQLite  (default: phase3/outputs/phase3.db; one file, no server), and
  * PostgreSQL or another SQL database (set PHASE3_DB_URL; needs that database's driver).

Design rules
  * Prediction records are append-only: nothing in this module updates a prediction row.
  * Feedback lives in its own table and points at a prediction_id. Adding feedback never
    changes the prediction it refers to.
  * README text is NOT stored with predictions (only a SHA-256 hash and numeric features).
    Text is stored only on a feedback row, and only when the submitter consents, because
    retraining needs it.
  * These tables are separate from the Phase 1 training data (data/processed/*.csv).
"""
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, Column, DateTime, Float, Integer, MetaData, String,
                        Table, Text, and_, create_engine, event, func, select)

from .settings import db_url

metadata = MetaData()

predictions = Table(
    "predictions", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("prediction_id", String(36), nullable=False, unique=True, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("endpoint", String(64), nullable=False),
    Column("traffic_type", String(32), nullable=False, index=True),   # production / test / ...
    Column("request_status", String(16), nullable=False, index=True),  # success/rejected/error
    Column("http_status", Integer),
    Column("error_type", String(64)),
    Column("error_message", Text),
    Column("input_sha256", String(64), index=True),
    Column("input_chars", Integer),
    Column("input_words", Integer),
    Column("status_label", String(16)),          # API "status": good / bad / borderline
    Column("classifier_label", String(8)),
    Column("prob_good", Float),
    Column("score", Float),
    Column("regressor_label", String(8)),
    Column("models_agree", Boolean),
    Column("warnings", JSON),
    Column("features", JSON),                    # 14 structure features + text coverage
    Column("model_source", String(16)),
    Column("model_version", String(128), index=True),
    Column("classifier_version", String(64)),
    Column("regressor_version", String(64)),
    Column("app_version", String(32)),
    Column("code_version", String(64)),
    Column("latency_ms", Float),
)

feedback = Table(
    "feedback", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("feedback_id", String(36), nullable=False, unique=True, index=True),
    Column("prediction_id", String(36), nullable=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("actual_label", String(8)),           # good / bad
    Column("actual_score", Float),               # 0-100, optional
    Column("label_source", String(32), nullable=False, index=True),
    Column("feedback_source", String(128), nullable=False),
    Column("validation_status", String(16), nullable=False, index=True),
    Column("validated_by", String(128)),
    Column("validated_at", DateTime(timezone=True)),
    Column("notes", Text),
    Column("consent_to_store_text", Boolean, nullable=False, default=False),
    Column("readme_text", Text),                 # only with consent; used for retraining
    Column("readme_sha256", String(64)),
)

audit_events = Table(
    "audit_events", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("event_id", String(36), nullable=False, unique=True, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("event_type", String(48), nullable=False, index=True),
    Column("actor", String(128), nullable=False),
    Column("model_name", String(128)),
    Column("model_version", String(128), index=True),
    Column("run_id", String(64)),
    Column("code_version", String(64)),
    Column("details", JSON),
)

monitoring_runs = Table(
    "monitoring_runs", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("run_id", String(36), nullable=False, unique=True, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("run_label", String(48), nullable=False, index=True),  # production / baseline_validation / experiment:...
    Column("status", String(24), nullable=False),                  # completed / insufficient_data / failed
    Column("model_version", String(128), index=True),
    Column("n_reference", Integer),
    Column("n_analysis", Integer),
    Column("chunk_size", Integer),
    Column("n_alerts", Integer),
    Column("output_dir", Text),
    Column("summary", JSON),
)

PREDICTION_STATUSES = ("success", "rejected", "error")
LABEL_SOURCES = ("human_validated", "original_dataset", "synthetic_simulated")
VALIDATION_STATUSES = ("pending", "validated", "rejected")
FEEDBACK_STATUSES = ("none", "pending", "validated", "rejected")


def now():
    return datetime.now(timezone.utc)


def new_id():
    return str(uuid.uuid4())


def _as_utc(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class Store:
    """Thin wrapper over a SQLAlchemy engine. Create once per process."""

    def __init__(self, url=None):
        self.url = url or db_url()
        if self.url.startswith("sqlite:///") and self.url != "sqlite:///:memory:":
            from pathlib import Path
            Path(self.url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
        kwargs = {"future": True}
        if self.url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False, "timeout": 10}
        self.engine = create_engine(self.url, **kwargs)
        if self.url.startswith("sqlite"):
            @event.listens_for(self.engine, "connect")
            def _sqlite_pragmas(dbapi_conn, _):          # pragma: no cover - trivial
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA synchronous=NORMAL")
                cur.close()
        metadata.create_all(self.engine)

    # ------------------------------------------------------------------ predictions
    def insert_prediction(self, record):
        row = dict(record)
        row.setdefault("prediction_id", new_id())
        row["created_at"] = _as_utc(row.get("created_at")) or now()
        if row.get("request_status") not in PREDICTION_STATUSES:
            raise ValueError(f"request_status must be one of {PREDICTION_STATUSES}")
        with self.engine.begin() as c:
            c.execute(predictions.insert().values(**row))
        return row["prediction_id"]

    def get_prediction(self, prediction_id):
        with self.engine.connect() as c:
            r = c.execute(select(predictions).where(
                predictions.c.prediction_id == prediction_id)).mappings().first()
        return dict(r) if r else None

    def query_predictions(self, start=None, end=None, model_version=None, request_status=None,
                          feedback_status=None, traffic_type=None, limit=None):
        """Filter by time window, model version, request status and feedback status.

        feedback_status: "none" (no feedback yet), or the validation status of the latest
        feedback row ("pending", "validated", "rejected").
        """
        q = select(predictions)
        conds = []
        if start is not None:
            conds.append(predictions.c.created_at >= _as_utc(start))
        if end is not None:
            conds.append(predictions.c.created_at < _as_utc(end))
        if model_version is not None:
            conds.append(predictions.c.model_version == model_version)
        if request_status is not None:
            conds.append(predictions.c.request_status == request_status)
        if traffic_type is not None:
            conds.append(predictions.c.traffic_type == traffic_type)
        if feedback_status is not None:
            if feedback_status not in FEEDBACK_STATUSES:
                raise ValueError(f"feedback_status must be one of {FEEDBACK_STATUSES}")
            latest = self._latest_feedback_subquery()
            q = q.outerjoin(latest, latest.c.prediction_id == predictions.c.prediction_id)
            if feedback_status == "none":
                conds.append(latest.c.prediction_id.is_(None))
            else:
                conds.append(latest.c.validation_status == feedback_status)
        if conds:
            q = q.where(and_(*conds))
        q = q.order_by(predictions.c.created_at, predictions.c.id)
        if limit:
            q = q.limit(limit)
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q).mappings()]

    def _latest_feedback_subquery(self):
        last = (select(feedback.c.prediction_id, func.max(feedback.c.id).label("max_id"))
                .group_by(feedback.c.prediction_id).subquery())
        return (select(feedback.c.prediction_id, feedback.c.validation_status)
                .join(last, feedback.c.id == last.c.max_id).subquery())

    def count_predictions(self, **filters):
        return len(self.query_predictions(**filters))

    # ------------------------------------------------------------------ feedback
    def insert_feedback(self, record):
        row = dict(record)
        row.setdefault("feedback_id", new_id())
        row["created_at"] = _as_utc(row.get("created_at")) or now()
        with self.engine.begin() as c:
            c.execute(feedback.insert().values(**row))
        return row["feedback_id"]

    def set_feedback_validation(self, feedback_id, status, validated_by, notes=None):
        """Only the review fields of a feedback row change; the prediction is untouched."""
        if status not in VALIDATION_STATUSES:
            raise ValueError(f"status must be one of {VALIDATION_STATUSES}")
        values = {"validation_status": status, "validated_by": validated_by,
                  "validated_at": now()}
        if notes is not None:
            values["notes"] = notes
        with self.engine.begin() as c:
            res = c.execute(feedback.update().where(feedback.c.feedback_id == feedback_id)
                            .values(**values))
        return res.rowcount

    def get_feedback(self, feedback_id=None, prediction_id=None, validation_status=None,
                     label_source=None):
        q = select(feedback)
        conds = []
        if feedback_id:
            conds.append(feedback.c.feedback_id == feedback_id)
        if prediction_id:
            conds.append(feedback.c.prediction_id == prediction_id)
        if validation_status:
            conds.append(feedback.c.validation_status == validation_status)
        if label_source:
            conds.append(feedback.c.label_source == label_source)
        if conds:
            q = q.where(and_(*conds))
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q.order_by(feedback.c.id)).mappings()]

    # ------------------------------------------------------------------ audit
    def insert_audit(self, record):
        row = dict(record)
        row.setdefault("event_id", new_id())
        row["created_at"] = _as_utc(row.get("created_at")) or now()
        with self.engine.begin() as c:
            c.execute(audit_events.insert().values(**row))
        return row["event_id"]

    def query_audit(self, event_type=None, model_name=None, since=None):
        q = select(audit_events)
        conds = []
        if event_type:
            types = [event_type] if isinstance(event_type, str) else list(event_type)
            conds.append(audit_events.c.event_type.in_(types))
        if model_name:
            conds.append(audit_events.c.model_name == model_name)
        if since is not None:
            conds.append(audit_events.c.created_at >= _as_utc(since))
        if conds:
            q = q.where(and_(*conds))
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q.order_by(audit_events.c.id)).mappings()]

    # ------------------------------------------------------------------ monitoring runs
    def insert_monitoring_run(self, record):
        row = dict(record)
        row.setdefault("run_id", new_id())
        row["created_at"] = _as_utc(row.get("created_at")) or now()
        with self.engine.begin() as c:
            c.execute(monitoring_runs.insert().values(**row))
        return row["run_id"]

    def query_monitoring_runs(self, run_label=None):
        q = select(monitoring_runs)
        if run_label:
            q = q.where(monitoring_runs.c.run_label == run_label)
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q.order_by(monitoring_runs.c.id)).mappings()]


def dumps(obj):
    return json.dumps(obj, default=str)
