"""SHAP compatibility with Model A (exactness, additivity, the sparse-input pitfall)."""
import numpy as np
import pytest

from phase3.tests.conftest import needs_models

pytestmark = needs_models
README = "# tool\n\n## Install\n\npip install tool\n\n## Usage\n\n```\ntool run\n```\n"


@pytest.fixture(scope="module")
def sx():
    from phase3.explain import shap_explainer
    return shap_explainer


def test_explain_text_structure_and_consistency(sx):
    import p2common
    r = sx.explain_text(README, top_k=5)
    clf, reg = p2common.load_models()
    assert abs(r["classifier"]["probability_good"] - clf.predict_proba([README])[0, 1]) < 1e-3
    assert abs(r["regressor"]["raw_output"] - reg.predict([README])[0]) < 1e-3
    assert len(r["regressor"]["raising_score"]) <= 5
    g = r["regressor"]["groups_points"]
    total = g["words_and_phrases_combined"] + g["structure_features_combined"]
    assert abs(r["regressor"]["base_value"] + total - r["regressor"]["raw_output"]) < 1e-3
    assert "SHAP explains" in r["caveat"]


def test_regressor_shap_matches_lightgbm_contributions(sx):
    import p2common
    _, reg = p2common.load_models()
    texts = p2common.load_split("val")["content"].tolist()[:15]
    vals, base, raw, _ = sx._regressor_shap(texts)
    contrib = reg[-1].predict(reg[:-1].transform(texts).toarray(), pred_contrib=True)
    assert np.allclose(vals, contrib[:, :-1], atol=1e-6)


def test_sparse_and_dense_inputs_agree(sx):
    """SHAP returns a sparse matrix for sparse input; values equal the dense path."""
    import p2common
    _, reg, _, tree, _, _ = sx._explainers()
    texts = p2common.load_split("val")["content"].tolist()[:20]
    X = reg[:-1].transform(texts)
    sparse_vals = tree(X).values
    sparse_vals = sparse_vals.toarray() if hasattr(sparse_vals, "toarray") else sparse_vals
    assert np.allclose(sparse_vals, np.asarray(tree(X.toarray()).values), atol=1e-9)


def test_classifier_shap_additive(sx):
    import p2common
    texts = p2common.load_split("val")["content"].tolist()[:20]
    vals, base, logit, names = sx._classifier_shap(texts)
    assert vals.shape == (20, len(names)) and np.allclose(vals.sum(1) + base, logit)


def test_global_importance_written(sx, tmp_path):
    s = sx.write_global("val", out_dir=tmp_path)
    assert s["n_rows"] == 139
    for task in ("classifier", "regressor"):
        assert (tmp_path / f"global_importance_{task}.csv").exists()
        share = s["tasks"][task]["group_share_of_mean_abs_shap"]
        assert abs(sum(share.values()) - 1) < 1e-3
