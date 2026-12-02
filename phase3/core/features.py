"""Monitoring features of one README: numeric only, no text.

* The 14 structure features exactly as Model A computes them (src/features.py,
  before Model A's log-scaling), so drift is measured on the model's real inputs.
* vocab_coverage: share of the README's TF-IDF tokens that are in Model A's vocabulary
  (a cheap signal for new topics / languages, which the 20,000 TF-IDF columns can't show
  one by one).
* tfidf_nonzero: how many of the 20,000 TF-IDF columns are non-zero.
"""
import sys

from .settings import PROJECT_ROOT

if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from features import structure_features  # noqa: E402  (Phase 1 code, unchanged)

STRUCTURE_COLUMNS = list(structure_features("").keys())


def _tfidf(classifier):
    """The fitted TfidfVectorizer inside Model A's classifier pipeline."""
    union = classifier.named_steps["features"]
    return dict(union.transformer_list)["tfidf"]


def text_coverage(text, classifier):
    vec = _tfidf(classifier)
    tokens = vec.build_analyzer()(text)
    vocab = vec.vocabulary_
    coverage = (sum(t in vocab for t in tokens) / len(tokens)) if tokens else 0.0
    nonzero = int(vec.transform([text]).nnz)
    return round(float(coverage), 6), nonzero


def monitoring_features(text, classifier=None):
    feats = {k: int(v) for k, v in structure_features(text).items()}
    if classifier is not None:
        feats["vocab_coverage"], feats["tfidf_nonzero"] = text_coverage(text, classifier)
    return feats


def monitoring_frame(texts, classifier):
    import pandas as pd
    return pd.DataFrame([monitoring_features(t, classifier) for t in texts])
