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

ALCOA+ controls in this module (see phase3/docs/ROLLBACK_AND_ALCOA_REPORT.md)
  * Original: on SQLite, database triggers make `predictions`, `audit_events`,
    `monitoring_runs` and `feedback_reviews` append-only (UPDATE/DELETE abort), and allow a
    `feedback` row to change only in its review fields. Every review change is also kept
    as its own row in `feedback_reviews` (old status -> new status, who, when).
  * Contemporaneous: audit timestamps are always set here, by the server, in UTC. A caller
    cannot supply its own audit timestamp.
  * Complete / Original: each audit event gets a gap-free sequence number and a SHA-256
    hash that covers its content and the previous event's hash (a hash chain).
    phase3/core/integrity.py re-computes the chain to detect edited, deleted or inserted
    rows. Rows written before this upgrade keep their content and are reported as
    "legacy" (not hash-protected); they are never rewritten.
"""
import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, Column, DateTime, Float, Integer, MetaData, String,
                        Table, Text, and_, create_engine, event, func, inspect, select, text)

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
    # ALCOA+ fields (added 2026-12; NULL on legacy rows written before the upgrade)
    Column("actor_type", String(16)),            # user / system
    Column("action", Text),                      # one readable sentence
    Column("outcome", String(16), index=True),   # success / rejected / denied / failed / dry_run
    Column("reason", Text),                      # why (required for approvals, rollbacks...)
    Column("record_ref", String(128), index=True),  # related prediction/feedback/run/candidate
    Column("seq", Integer, unique=True),         # gap-free sequence number
    Column("prev_hash", String(64)),
    Column("record_hash", String(64)),
)

# One row (id=1): the latest sequence number and hash of the audit chain. Updating it
# first inside the insert transaction serialises concurrent writers.
audit_chain = Table(
    "audit_chain", metadata,
    Column("id", Integer, primary_key=True),
    Column("last_seq", Integer, nullable=False),
    Column("last_hash", String(64), nullable=False),
)

# Every change of a feedback row's review status, kept forever (append-only).
feedback_reviews = Table(
    "feedback_reviews", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("review_id", String(36), nullable=False, unique=True),
    Column("feedback_id", String(36), nullable=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("from_status", String(16)),
    Column("to_status", String(16), nullable=False),
    Column("reviewed_by", String(128), nullable=False),
    Column("notes", Text),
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
GENESIS_HASH = "0" * 64
AUDIT_ALCOA_COLUMNS = ("actor_type", "action", "outcome", "reason", "record_ref", "seq",
                       "prev_hash", "record_hash")
# Fields covered by an audit event's hash (everything except the autoincrement id).
AUDIT_HASHED_FIELDS = ("seq", "event_id", "created_at", "event_type", "actor", "actor_type",
                       "action", "outcome", "reason", "model_name", "model_version",
                       "run_id", "record_ref", "code_version", "details", "prev_hash")

# SQLite triggers that make history tables append-only (ALCOA+ "Original").
APPEND_ONLY_TABLES = ("predictions", "audit_events", "monitoring_runs", "feedback_reviews")
FEEDBACK_IMMUTABLE_COLUMNS = ("feedback_id", "prediction_id", "created_at", "actual_label",
                              "actual_score", "label_source", "feedback_source",
                              "consent_to_store_text", "readme_text", "readme_sha256")
log = logging.getLogger("phase3.storage")


def _guard_sql():
    out = {}
    for t in APPEND_ONLY_TABLES:
        for op in ("UPDATE", "DELETE"):
            name = f"{t}_no_{op.lower()}"
            out[name] = (f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {op} ON {t} "
                         f"BEGIN SELECT RAISE(ABORT, '{t} is append-only ({op} refused)'); END")
    out["feedback_no_delete"] = ("CREATE TRIGGER IF NOT EXISTS feedback_no_delete BEFORE DELETE "
                                 "ON feedback BEGIN SELECT RAISE(ABORT, 'feedback is "
                                 "append-only (DELETE refused)'); END")
    cols = ", ".join(FEEDBACK_IMMUTABLE_COLUMNS)
    out["feedback_original_fields"] = (
        f"CREATE TRIGGER IF NOT EXISTS feedback_original_fields BEFORE UPDATE OF {cols} "
        "ON feedback BEGIN SELECT RAISE(ABORT, 'only the review fields of feedback can "
        "change'); END")
    return out


GUARD_TRIGGERS = _guard_sql()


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


def iso_utc(value):
    """One timestamp format everywhere: 2026-12-03T14:00:50.123456Z (UTC, microseconds)."""
    if value is None:
        return None
    return _as_utc(value).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str,
                      ensure_ascii=False)


def audit_record_hash(row):
    """SHA-256 over an audit event's content and the previous event's hash."""
    payload = {k: row.get(k) for k in AUDIT_HASHED_FIELDS}
    payload["created_at"] = iso_utc(payload["created_at"])
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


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
        self._migrate()

    # ------------------------------------------------------------------ schema upgrade
    @property
    def is_sqlite(self):
        return self.url.startswith("sqlite")

    def _migrate(self):
        """Add the ALCOA+ audit columns to an older database and install the guards.

        Only adds columns/triggers; existing rows are never modified."""
        have = {c["name"] for c in inspect(self.engine).get_columns("audit_events")}
        with self.engine.begin() as c:
            for col in AUDIT_ALCOA_COLUMNS:
                if col not in have:
                    ctype = audit_events.c[col].type.compile(dialect=self.engine.dialect)
                    c.execute(text(f"ALTER TABLE audit_events ADD COLUMN {col} {ctype}"))
            if "seq" not in have:
                c.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ux_audit_events_seq "
                               "ON audit_events (seq)"))
            if c.execute(select(audit_chain.c.id)).first() is None:
                last = c.execute(select(func.max(audit_events.c.seq))).scalar()
                last_hash = GENESIS_HASH
                if last:
                    last_hash = c.execute(select(audit_events.c.record_hash).where(
                        audit_events.c.seq == last)).scalar()
                c.execute(audit_chain.insert().values(id=1, last_seq=last or 0,
                                                      last_hash=last_hash))
            if self.is_sqlite:
                for sql in GUARD_TRIGGERS.values():
                    c.execute(text(sql))
            else:                                       # pragma: no cover - not tested
                log.warning("append-only guards are only installed on SQLite; %s relies on "
                            "the audit hash chain alone", self.engine.dialect.name)

    def installed_guards(self):
        if not self.is_sqlite:
            return []
        with self.engine.connect() as c:
            rows = c.execute(text("SELECT name FROM sqlite_master WHERE type='trigger'")).all()
        return sorted(r[0] for r in rows if r[0] in GUARD_TRIGGERS)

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
        """Only the review fields of a feedback row change; the prediction is untouched.

        The previous status is preserved: every change is also written, in the same
        transaction, as an append-only row in feedback_reviews."""
        if status not in VALIDATION_STATUSES:
            raise ValueError(f"status must be one of {VALIDATION_STATUSES}")
        at = now()
        values = {"validation_status": status, "validated_by": validated_by,
                  "validated_at": at}
        if notes is not None:
            values["notes"] = notes
        with self.engine.begin() as c:
            before = c.execute(select(feedback.c.validation_status).where(
                feedback.c.feedback_id == feedback_id)).scalar()
            res = c.execute(feedback.update().where(feedback.c.feedback_id == feedback_id)
                            .values(**values))
            if res.rowcount:
                c.execute(feedback_reviews.insert().values(
                    review_id=new_id(), feedback_id=feedback_id, created_at=at,
                    from_status=before, to_status=status, reviewed_by=validated_by,
                    notes=notes))
        return res.rowcount

    def get_feedback_reviews(self, feedback_id=None):
        q = select(feedback_reviews)
        if feedback_id:
            q = q.where(feedback_reviews.c.feedback_id == feedback_id)
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q.order_by(feedback_reviews.c.id)).mappings()]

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
        """Append one audit event to the hash chain. Returns its event_id.

        Low-level: phase3.core.audit.record_event validates the fields first. The
        timestamp is always the server's current UTC time (never caller-supplied)."""
        row = dict(record)
        if row.get("created_at") is not None:
            raise ValueError("audit timestamps are set by the server; do not pass created_at")
        row.setdefault("event_id", new_id())
        row.setdefault("outcome", "success")
        row.setdefault("action", str(row.get("event_type", "")).replace("_", " "))
        # store exactly what is hashed (JSON round trip: tuples -> lists, dates -> str)
        row["details"] = json.loads(canonical_json(row.get("details") or {}))
        with self.engine.begin() as c:
            # lock the chain head first (write lock on SQLite, row lock elsewhere)
            c.execute(audit_chain.update().where(audit_chain.c.id == 1)
                      .values(last_seq=audit_chain.c.last_seq + 1))
            seq, prev = c.execute(select(audit_chain.c.last_seq, audit_chain.c.last_hash)
                                  .where(audit_chain.c.id == 1)).one()
            row["created_at"] = now()
            row["seq"], row["prev_hash"] = seq, prev
            row["record_hash"] = audit_record_hash(row)
            c.execute(audit_events.insert().values(**row))
            c.execute(audit_chain.update().where(audit_chain.c.id == 1)
                      .values(last_hash=row["record_hash"]))
        return row["event_id"]

    def audit_head(self):
        with self.engine.connect() as c:
            r = c.execute(select(audit_chain)).mappings().first()
        return dict(r) if r else None

    def query_audit(self, event_type=None, model_name=None, since=None, outcome=None,
                    limit=None, newest_first=False):
        q = select(audit_events)
        conds = []
        if event_type:
            types = [event_type] if isinstance(event_type, str) else list(event_type)
            conds.append(audit_events.c.event_type.in_(types))
        if model_name:
            conds.append(audit_events.c.model_name == model_name)
        if since is not None:
            conds.append(audit_events.c.created_at >= _as_utc(since))
        if outcome:
            outcomes = [outcome] if isinstance(outcome, str) else list(outcome)
            conds.append(audit_events.c.outcome.in_(outcomes))
        if conds:
            q = q.where(and_(*conds))
        q = q.order_by(audit_events.c.id.desc() if newest_first else audit_events.c.id)
        if limit:
            q = q.limit(limit)
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q).mappings()]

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
