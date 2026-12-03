"""Feedback: link a validated label (and optionally a score) to an existing prediction.

Rules enforced here
  * The prediction must exist; its record is never modified.
  * label_source must say where the label came from:
        human_validated      a person checked the README (the only source eligible
                             for retraining and "actual performance")
        original_dataset     the label from the Phase 1 dataset's rule-based score
        synthetic_simulated  a simulated label (experiments only; never ground truth)
    The model's own prediction is never accepted as a label source.
  * New feedback starts as validation_status="pending". A reviewer marks it
    "validated" or "rejected" with `validate_feedback` (recorded in the audit trail).
  * README text is stored only if consent_to_store_text=True (retraining needs text).

CLI (project root, venv active):
    python -m phase3.pipeline.feedback add --prediction-id ID --label good --score 72 \
        --source "course reviewer" --label-source human_validated
    python -m phase3.pipeline.feedback validate --feedback-id FID --by "Reviewer name"
    python -m phase3.pipeline.feedback list [--status pending]
"""
import argparse
import json

from phase3.core.audit import record_event
from phase3.core.prediction_logger import input_hash
from phase3.core.storage import LABEL_SOURCES, Store

GOOD_THRESHOLD = 61.0          # Model A threshold; used only for a consistency check


class FeedbackError(ValueError):
    pass


def normalise_label(label):
    if label is None:
        return None
    s = str(label).strip().lower()
    if s in ("good", "1", "true"):
        return "good"
    if s in ("bad", "0", "false"):
        return "bad"
    raise FeedbackError(f"label must be 'good' or 'bad', not {label!r}")


def submit_feedback(prediction_id, *, actual_label=None, actual_score=None, label_source,
                    feedback_source, notes=None, readme_text=None, consent_to_store_text=False,
                    store=None, actor="api"):
    store = store or Store()
    if label_source == "model_prediction":
        raise FeedbackError("the model's own prediction can never be used as a label")
    if label_source not in LABEL_SOURCES:
        raise FeedbackError(f"label_source must be one of {LABEL_SOURCES}")
    if not feedback_source or not str(feedback_source).strip():
        raise FeedbackError("feedback_source is required (who or what provided the label)")
    label = normalise_label(actual_label)
    if actual_score is not None:
        actual_score = float(actual_score)
        if not 0 <= actual_score <= 100:
            raise FeedbackError("actual_score must be between 0 and 100")
    if label is None and actual_score is None:
        raise FeedbackError("give actual_label, actual_score, or both")
    if label is not None and actual_score is not None:
        if label != ("good" if actual_score >= GOOD_THRESHOLD else "bad"):
            raise FeedbackError(f"label '{label}' contradicts score {actual_score:g} at the "
                                f"threshold of {GOOD_THRESHOLD:g}")
    pred = store.get_prediction(prediction_id)
    if pred is None:
        raise FeedbackError(f"unknown prediction_id {prediction_id}")
    if pred["request_status"] != "success":
        raise FeedbackError("feedback can only be attached to a successful prediction")

    text = None
    text_hash = None
    if readme_text is not None:
        text_hash = input_hash(readme_text)
        if pred.get("input_sha256") and text_hash != pred["input_sha256"]:
            raise FeedbackError("readme_text does not match the README of this prediction")
        if consent_to_store_text:
            text = readme_text
    fid = store.insert_feedback({
        "prediction_id": prediction_id, "actual_label": label, "actual_score": actual_score,
        "label_source": label_source, "feedback_source": str(feedback_source)[:128],
        "validation_status": "pending", "notes": notes,
        "consent_to_store_text": bool(consent_to_store_text and text is not None),
        "readme_text": text, "readme_sha256": text_hash})
    record_event("feedback_added", actor, store=store, record_ref=fid,
                 action=f"Feedback ({label_source}) added to prediction {prediction_id}; "
                        "pending review", details={
        "feedback_id": fid, "prediction_id": prediction_id, "label_source": label_source,
        "has_label": label is not None, "has_score": actual_score is not None,
        "text_stored": text is not None})
    return fid


def validate_feedback(feedback_id, status, validated_by, notes=None, store=None):
    store = store or Store()
    if not validated_by:
        raise FeedbackError("validated_by is required")
    rows = store.get_feedback(feedback_id=feedback_id)
    if not rows:
        raise FeedbackError(f"unknown feedback_id {feedback_id}")
    if status == "validated" and rows[0]["label_source"] == "synthetic_simulated":
        # simulated labels can be reviewed but never become human-validated ground truth
        notes = (notes or "") + " [synthetic label: validated as a simulation record only]"
    previous = rows[0]["validation_status"]
    store.set_feedback_validation(feedback_id, status, validated_by, notes)
    record_event("feedback_validated", validated_by, store=store, actor_type="user",
                 record_ref=feedback_id, reason=notes,
                 action=f"Feedback {feedback_id} review status {previous} -> {status}",
                 details={"feedback_id": feedback_id, "status": status,
                          "previous_status": previous, "prediction_id": rows[0]["prediction_id"],
                          "label_source": rows[0]["label_source"]})
    return status


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--prediction-id", required=True)
    a.add_argument("--label")
    a.add_argument("--score", type=float)
    a.add_argument("--source", required=True, help="who/what provided the label")
    a.add_argument("--label-source", required=True, choices=LABEL_SOURCES)
    a.add_argument("--notes")
    a.add_argument("--readme-file", help="README text, stored only with --consent")
    a.add_argument("--consent", action="store_true")
    v = sub.add_parser("validate")
    v.add_argument("--feedback-id", required=True)
    v.add_argument("--by", required=True)
    v.add_argument("--status", default="validated", choices=["validated", "rejected"])
    v.add_argument("--notes")
    li = sub.add_parser("list")
    li.add_argument("--status")
    args = p.parse_args(argv)
    if args.cmd == "add":
        text = open(args.readme_file, encoding="utf-8").read() if args.readme_file else None
        fid = submit_feedback(args.prediction_id, actual_label=args.label,
                              actual_score=args.score, label_source=args.label_source,
                              feedback_source=args.source, notes=args.notes, readme_text=text,
                              consent_to_store_text=args.consent, actor="cli")
        print(f"feedback {fid} stored (pending validation)")
    elif args.cmd == "validate":
        validate_feedback(args.feedback_id, args.status, args.by, args.notes)
        print(f"feedback {args.feedback_id} -> {args.status}")
    else:
        for r in Store().get_feedback(validation_status=args.status):
            r.pop("readme_text", None)
            print(json.dumps(r, default=str))


if __name__ == "__main__":
    main()
