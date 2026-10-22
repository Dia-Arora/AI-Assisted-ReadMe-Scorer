"""Extra README-level features for the Model C experiments (README only, no repo metadata).

Model A already uses TF-IDF words plus the structure features in features.py
(length, headings, code blocks, links, images, lists, tables, badges and
install / usage / licence / contributing sections). This module adds only
features that Model A does NOT already compute, grouped so each small group
can be tested on its own (see train_readme_features.py):

  file_size    size of the README file in bytes (documentation.csv column)
  paragraphs   number of paragraphs and how long they are
  link_types   what links point to: external sites, files in the repo,
               anchors inside the page, empty/placeholder links, bare URLs
  sections     an examples section and a table of contents (Model A's
               "usage" pattern already matches "example" headings, so the
               examples flag here is narrower: a heading about examples only)
  badges_tables  how MANY badges and tables (Model A has only yes/no badges
               and a count of table rows)
  readability  average sentence and word length, Flesch reading ease
  formatting   inline code, deepest heading level, top-level title,
               share of text inside code blocks, share of non-ASCII text

Whether a link is actually broken cannot be checked reliably offline (it
needs a network request per URL and the result changes over time), so only
links that are empty or placeholders ("()" or "(#)") are counted.

Everything is a pure function of one README (file_size is read from the same
row), so nothing is learned across rows and nothing can leak between splits.
"""
import re

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from features import StructureFeatures

# group name -> feature names (file_size is a column, not computed from text)
FEATURE_GROUPS = {
    "file_size": ["file_size"],
    "paragraphs": ["n_paragraphs", "mean_paragraph_words", "max_paragraph_words"],
    "link_types": ["n_external_links", "n_relative_links", "n_anchor_links",
                   "n_empty_links", "n_bare_urls"],
    "sections": ["has_examples_section", "has_toc"],
    "badges_tables": ["n_badges", "n_tables"],
    "readability": ["mean_sentence_words", "mean_word_chars", "flesch_reading_ease"],
    "formatting": ["n_inline_code", "max_heading_depth", "has_title", "code_char_share",
                   "non_ascii_share"],
}
# counts are skewed, so they get log1p before scaling; ratios/scores do not
COUNT_FEATURES = {"file_size", "n_paragraphs", "mean_paragraph_words", "max_paragraph_words",
                  "n_external_links", "n_relative_links", "n_anchor_links", "n_empty_links",
                  "n_bare_urls", "n_badges", "n_tables", "n_inline_code"}

CODE_BLOCK = re.compile(r"```.*?(```|$)", flags=re.S)
LINK_TARGET = re.compile(r"(?<!!)\[[^\]]*\]\(\s*([^)\s]*)[^)]*\)")  # [text](target), not images
BADGE = re.compile(r"shields\.io|badge|badgen\.net", flags=re.I)
IMAGE_URL = re.compile(r"!\[[^\]]*\]\(\s*([^)\s]+)|<img[^>]*\bsrc=[\"']([^\"']+)", flags=re.I)


def _syllables(word):
    """Rough English syllable count (vowel groups), at least 1."""
    return max(1, len(re.findall(r"[aeiouy]+", word.lower())))


def text_features(text):
    """Dict of the text-based extra features for one README."""
    text = text or ""
    prose = CODE_BLOCK.sub(" ", text)  # text outside fenced code blocks
    headings = re.findall(r"^\s*(#{1,6})\s+(.*)$", text, flags=re.M)
    heading_text = " ".join(h[1] for h in headings).lower()

    # paragraphs: blocks of prose separated by blank lines, ignoring headings,
    # lists, tables, images-only and HTML-only blocks
    paras = []
    for block in re.split(r"\n\s*\n", prose):
        lines = [ln for ln in block.strip().splitlines()
                 if ln.strip() and not re.match(r"\s*(#|[-*+]\s|\d+\.\s|\||<|!\[|\[!\[)", ln)]
        words = " ".join(lines).split()
        if len(words) >= 3:
            paras.append(len(words))

    targets = LINK_TARGET.findall(prose)
    external = [t for t in targets if re.match(r"https?://", t, flags=re.I)]
    anchors = [t for t in targets if t.startswith("#") and len(t) > 1]
    empty = [t for t in targets if t in ("", "#")]
    relative = [t for t in targets if t and not t.startswith("#")
                and not re.match(r"[a-z]+:", t, flags=re.I)]
    # bare URLs: plain text, after removing link/image targets and HTML attributes
    plain = re.sub(r"\]\([^)]*\)|\b(?:src|href)=[\"'][^\"']*[\"']", " ", prose, flags=re.I)
    bare = re.findall(r"https?://[^\s)<>\]\"']+", plain)

    sentences = [s for s in re.split(r"[.!?]+\s", " ".join(
        ln for ln in prose.splitlines() if not re.match(r"\s*(#|\||<|!\[|\[!\[)", ln)))
        if len(s.split()) >= 3]
    words = re.findall(r"[A-Za-z]+", " ".join(sentences))
    if sentences and words:
        wps = len(words) / len(sentences)
        spw = sum(_syllables(w) for w in words) / len(words)
        mean_word = sum(len(w) for w in words) / len(words)
        flesch = 206.835 - 1.015 * wps - 84.6 * spw
    else:
        wps = mean_word = flesch = 0.0

    code_chars = sum(len(m.group(0)) for m in CODE_BLOCK.finditer(text))
    tables = re.findall(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$", text, flags=re.M)
    return {
        "n_paragraphs": len(paras),
        "mean_paragraph_words": float(np.mean(paras)) if paras else 0.0,
        "max_paragraph_words": max(paras) if paras else 0,
        "n_external_links": len(external),
        "n_relative_links": len(relative),
        "n_anchor_links": len(anchors),
        "n_empty_links": len(empty),
        "n_bare_urls": len(bare),
        "has_examples_section": int(bool(re.search(r"\bexamples?\b|\bdemo\b", heading_text))),
        "has_toc": int(bool(re.search(r"table of contents|\bcontents\b|\btoc\b", heading_text))
                       or len(anchors) >= 5),
        # badges = images whose URL looks like a badge service (one per image)
        "n_badges": sum(bool(BADGE.search(a or b)) for a, b in IMAGE_URL.findall(text)),
        "n_tables": len(tables),
        "mean_sentence_words": wps,
        "mean_word_chars": mean_word,
        "flesch_reading_ease": float(np.clip(flesch, -100, 150)),
        "n_inline_code": len(re.findall(r"(?<!`)`[^`\n]+`(?!`)", prose)),
        "max_heading_depth": max((len(h[0]) for h in headings), default=0),
        "has_title": int(bool(re.search(r"^\s*#\s+\S|<h1", text, flags=re.M | re.I))),
        "code_char_share": code_chars / len(text) if text else 0.0,
        "non_ascii_share": sum(ord(c) > 127 for c in text) / len(text) if text else 0.0,
    }


def extra_frame(texts):
    """Text-based extra features for many READMEs as a DataFrame."""
    return pd.DataFrame([text_features(t) for t in texts])


class ExtraTextFeatures(BaseEstimator, TransformerMixin):
    """scikit-learn transformer: README text -> chosen extra features.

    Counts are log1p-transformed (like Model A's structure features); ratios
    and scores are passed as they are. Scaling happens in the next step.
    """

    def __init__(self, features=()):
        self.features = features

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        df = extra_frame(list(X))[list(self.features)].astype(float)
        for c in df.columns:
            if c in COUNT_FEATURES:
                df[c] = np.log1p(df[c])
        return df.to_numpy()

    def get_feature_names_out(self, input_features=None):
        return np.array(list(self.features))


def features_for(groups):
    """Feature names for a list of group names, in a fixed order."""
    unknown = sorted(set(groups) - set(FEATURE_GROUPS))
    if unknown:
        raise ValueError(f"unknown feature groups: {unknown}")
    return [f for g in FEATURE_GROUPS if g in groups for f in FEATURE_GROUPS[g]]


def readme_transformer(groups, tfidf_vectorizer):
    """ColumnTransformer: Model A's TF-IDF + structure, plus the chosen extra groups.

    An empty `groups` list reproduces Model A's features exactly. Scaler means
    and the TF-IDF vocabulary are learned in .fit(), i.e. from training rows only.
    """
    feats = features_for(groups)
    text_feats = [f for f in feats if f != "file_size"]
    parts = [("tfidf", tfidf_vectorizer, "content"),
             ("structure", make_pipeline(StructureFeatures(), StandardScaler()), "content")]
    if text_feats:
        parts.append(("extra", make_pipeline(ExtraTextFeatures(tuple(text_feats)),
                                             StandardScaler()), "content"))
    if "file_size" in feats:
        parts.append(("file_size", make_pipeline(
            FunctionTransformer(np.log1p, feature_names_out="one-to-one"),
            StandardScaler()), ["file_size"]))
    return ColumnTransformer(parts, sparse_threshold=1.0)
