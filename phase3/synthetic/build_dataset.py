"""Generate, label and validate the synthetic production dataset (MAIN venv).

    python -m phase3.synthetic.build_dataset generate     # texts + recorded attributes, no labels
    python -m phase3.synthetic.build_dataset label        # apply the labeling rubric (v1)
    python -m phase3.synthetic.build_dataset validate     # checks + summary report + examples

Output (DVC-tracked folder data/synthetic/):
    production_synthetic_v1.csv     the dataset (one row per README)
    generation_manifest.json        seed, versions, counts, file hash
    validation_report.json          every validation check and its result
Documentation (Git): phase3/docs/synthetic/DATASET_SUMMARY.md and examples/.

Simulated data only. It never touches data/processed (Phase 1) or Model A.
"""
import argparse
import hashlib
import json
import random
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from phase3.core.settings import PHASE3_ROOT, PROJECT_ROOT
from phase3.core.versioning import code_version, file_md5
from phase3.synthetic import generator as G
from phase3.synthetic import rubric as R

if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))
from features import structure_frame  # noqa: E402  (Phase 1 code, unchanged)

SEED = 20261202
OUT_DIR = PROJECT_ROOT / "data" / "synthetic"
DATA_FILE = OUT_DIR / "production_synthetic_v1.csv"
MANIFEST = OUT_DIR / "generation_manifest.json"
VALIDATION = OUT_DIR / "validation_report.json"
DOCS = PHASE3_ROOT / "docs" / "synthetic"
COLUMNS = ["sample_id", "timestamp", "scenario", "drift_type", "drift_variant", "project_type",
           "quality_tier", "readme_text", "ground_truth_label", "ground_truth_score",
           "label_source", "rubric_version", "rubric_components", "quality_attributes",
           "generation_seed", "generator_version"]


def _hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _timestamps(rng, n, start, days):
    secs = sorted(rng.uniform(0, days * 86400) for _ in range(n))
    return [(start + timedelta(seconds=s)).isoformat() for s in secs]


def generate(seed=SEED, n_normal=500, n_drifted=500):
    seen, rows = set(), []

    def unique(make, key):
        for attempt in range(20):
            rng = random.Random(f"{seed}-{key}-{attempt}")
            text, attrs, meta = make(rng)
            h = _hash(text.strip().lower())
            if h not in seen:
                seen.add(h)
                return text, attrs, meta
        raise RuntimeError(f"could not generate a unique README for {key}")

    for i in range(n_normal):
        text, attrs, meta = unique(G.generate_normal, f"normal-{i}")
        rows.append({"sample_id": f"syn-v1-normal-{i + 1:04d}", "scenario": "normal",
                     "readme_text": text, "qattrs": attrs, **meta})
    per_type = n_drifted // len(G.DRIFT_TYPES)
    drift_types = [t for t in G.DRIFT_TYPES for _ in range(per_type)]
    drift_types += G.DRIFT_TYPES[: n_drifted - len(drift_types)]
    random.Random(f"{seed}-drift-order").shuffle(drift_types)
    for i, dt in enumerate(drift_types):
        text, attrs, meta = unique(lambda r, dt=dt: G.generate_drifted(r, dt), f"drifted-{i}")
        rows.append({"sample_id": f"syn-v1-drifted-{i + 1:04d}", "scenario": "drifted",
                     "readme_text": text, "qattrs": attrs, **meta})
    df = pd.DataFrame(rows)
    trng = random.Random(f"{seed}-time")
    t0 = datetime(2026, 11, 1, tzinfo=timezone.utc)
    df.loc[df.scenario == "normal", "timestamp"] = _timestamps(trng, n_normal, t0, 15)
    df.loc[df.scenario == "drifted", "timestamp"] = _timestamps(trng, n_drifted, t0 + timedelta(days=15), 15)
    out = pd.DataFrame({
        "sample_id": df.sample_id, "timestamp": df.timestamp, "scenario": df.scenario,
        "drift_type": df.drift_type, "drift_variant": df.drift_variant,
        "project_type": df.project_type, "quality_tier": df.tier, "readme_text": df.readme_text,
        "ground_truth_label": None, "ground_truth_score": np.nan, "label_source": None,
        "rubric_version": None, "rubric_components": None,
        "quality_attributes": df.qattrs.map(G.attrs_json), "generation_seed": seed,
        "generator_version": G.GENERATOR_VERSION})
    return out[COLUMNS]


def apply_labels(df):
    df = df.copy()
    labs = [R.label(t) for t in df.readme_text]
    df["ground_truth_score"] = [x["ground_truth_score"] for x in labs]
    df["ground_truth_label"] = [x["ground_truth_label"] for x in labs]
    df["rubric_components"] = [json.dumps(x["rubric_components"]) for x in labs]
    df["rubric_version"] = R.RUBRIC_VERSION
    df["label_source"] = "synthetic_simulated"
    return df


def write(df, step):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA_FILE, index=False)
    labelled = df.ground_truth_label.notna().any()
    manifest = {
        "dataset": "production_synthetic_v1", "file": str(DATA_FILE.relative_to(PROJECT_ROOT)),
        "md5": file_md5(DATA_FILE), "n_rows": int(len(df)),
        "scenarios": df.scenario.value_counts().to_dict(),
        "drift_types": df.drift_type.value_counts().to_dict(),
        "generation_seed": int(df.generation_seed.iloc[0]), "generator_version": G.GENERATOR_VERSION,
        "rubric_version": R.RUBRIC_VERSION if labelled else None,
        "label_source": "synthetic_simulated" if labelled else None,
        "labelled": bool(labelled), "last_step": step,
        "created_at": datetime.now(timezone.utc).isoformat(), "code_version": code_version(),
        "note": "SIMULATED data: synthetic READMEs with rubric-based simulated labels. Not "
                "production traffic, not human annotations, never for retraining."}
    MANIFEST.write_text(json.dumps(manifest, indent=2))
    return manifest


# ---------------------------------------------------------------- validation
def validate(df, reference_texts=None):
    checks = {}
    errors = []
    checks["n_rows"] = int(len(df))
    checks["scenario_counts"] = df.scenario.value_counts().to_dict()
    checks["drift_type_counts"] = df[df.scenario == "drifted"].drift_type.value_counts().to_dict()
    checks["drift_variant_counts"] = df[df.scenario == "drifted"].groupby(["drift_type", "drift_variant"]).size().rename("n").reset_index().to_dict(orient="records")
    checks["project_type_counts"] = df.project_type.value_counts().to_dict()
    if len(df) != 1000 or checks["scenario_counts"] != {"normal": 500, "drifted": 500}:
        errors.append("expected 500 normal + 500 drifted rows")
    norm_text = df.readme_text.str.strip().str.lower()
    checks["duplicate_texts"] = int(norm_text.duplicated().sum())
    checks["duplicate_sample_ids"] = int(df.sample_id.duplicated().sum())
    checks["empty_texts"] = int((df.readme_text.fillna("").str.strip() == "").sum())
    # near-duplicates: identical first 300 characters
    checks["same_first_300_chars"] = int(norm_text.str[:300].duplicated().sum())
    required = ["sample_id", "timestamp", "scenario", "readme_text", "quality_attributes",
                "generation_seed", "generator_version"]
    checks["missing_values_required"] = {c: int(df[c].isna().sum()) for c in required}
    for k in ("duplicate_texts", "duplicate_sample_ids", "empty_texts"):
        if checks[k]:
            errors.append(f"{k}: {checks[k]}")
    if any(checks["missing_values_required"].values()):
        errors.append("missing values in required columns")

    feats = structure_frame(df.readme_text.tolist())
    feats["scenario"] = df.scenario.to_numpy()
    feats["drift_type"] = df.drift_type.to_numpy()
    cols = [c for c in feats.columns if c not in ("scenario", "drift_type")]
    checks["length_words"] = feats.groupby("scenario").n_words.describe().round(1).to_dict(orient="index")
    checks["feature_means_by_scenario"] = feats.groupby("scenario")[cols].mean().round(3).to_dict(orient="index")
    checks["feature_medians_by_drift_type"] = feats.groupby("drift_type")[cols].median().round(2).to_dict(orient="index")
    from scipy.stats import ks_2samp
    shift = {}
    for c in cols:
        a, b = feats.loc[feats.scenario == "normal", c], feats.loc[feats.scenario == "drifted", c]
        ks = ks_2samp(a, b)
        shift[c] = {"ks": round(float(ks.statistic), 3), "p": float(ks.pvalue)}
    checks["normal_vs_drifted_ks"] = shift
    checks["n_features_differing_p_lt_0.01"] = int(sum(v["p"] < 0.01 for v in shift.values()))
    if checks["n_features_differing_p_lt_0.01"] == 0:
        errors.append("normal and drifted data do not differ in any structure feature")
    if reference_texts is not None:
        rf = structure_frame(reference_texts)
        checks["phase1_reference_feature_means"] = rf[cols].mean().round(3).to_dict()
        checks["normal_vs_phase1_reference_ks"] = {
            c: round(float(ks_2samp(rf[c], feats.loc[feats.scenario == "normal", c]).statistic), 3) for c in cols}

    # labels
    lab = df.ground_truth_label.notna()
    checks["labelled_rows"] = int(lab.sum())
    if lab.any():
        checks["label_source_values"] = df.label_source.value_counts(dropna=False).to_dict()
        if set(df.loc[lab, "label_source"]) != {"synthetic_simulated"}:
            errors.append("labelled rows must all be label_source=synthetic_simulated")
        checks["label_distribution"] = df[lab].groupby("scenario").ground_truth_label.value_counts().unstack(fill_value=0).to_dict(orient="index")
        checks["label_distribution_by_drift_type"] = df[lab].groupby("drift_type").ground_truth_label.value_counts().unstack(fill_value=0).to_dict(orient="index")
        checks["score_describe"] = df[lab].groupby("scenario").ground_truth_score.describe().round(2).to_dict(orient="index")
        # rubric re-computation and consistency
        recomputed = [R.label(t) for t in df.loc[lab, "readme_text"]]
        mism = sum(r["ground_truth_score"] != s or r["ground_truth_label"] != l for r, s, l in
                   zip(recomputed, df.loc[lab, "ground_truth_score"], df.loc[lab, "ground_truth_label"]))
        checks["rubric_recompute_mismatches"] = int(mism)
        contra = ((df.loc[lab, "ground_truth_score"] >= R.GOOD_THRESHOLD).map({True: "good", False: "bad"})
                  != df.loc[lab, "ground_truth_label"]).sum()
        checks["label_score_contradictions"] = int(contra)
        if mism or contra:
            errors.append("labels do not follow the rubric")
        good_share = df[lab & (df.scenario == "normal")].ground_truth_label.eq("good").mean()
        checks["normal_good_share"] = round(float(good_share), 3)
        if not 0.25 <= good_share <= 0.75:
            errors.append(f"normal data good share {good_share:.2f} outside 0.25-0.75")
    # text-level consistency of recorded attributes (catches generator bugs)
    attrs = df.quality_attributes.map(json.loads)
    has_code = df.readme_text.str.contains("```", regex=False)
    complete_install = attrs.map(lambda a: a["install"] == "complete")
    checks["complete_install_without_any_command"] = int((complete_install & ~has_code &
                                                          ~df.readme_text.str.contains("Copy the", regex=False) &
                                                          ~df.readme_text.str.contains("Android Studio", regex=False)).sum())
    if checks["complete_install_without_any_command"]:
        errors.append("rows marked 'complete install' without commands")

    # interface validator (the existing loader, unchanged contract)
    from phase3.pipeline.dataset_interface import load_config, normalise
    cfg = load_config()
    try:
        ds = normalise(df, cfg)
        checks["dataset_interface"] = {"status": "passed", "summary": ds.summary()}
    except Exception as e:  # DatasetValidationError
        checks["dataset_interface"] = {"status": "failed", "error": str(e)}
        errors.append(f"dataset interface validator: {e}")
    checks["errors"] = errors
    checks["passed"] = not errors
    return checks, feats


def write_docs(df, checks, feats, examples_per_variant=1):
    ex_dir = DOCS / "examples"
    ex_dir.mkdir(parents=True, exist_ok=True)
    for old in ex_dir.glob("*.md"):
        old.unlink()
    picks = []
    rng = random.Random(SEED)
    norm = df[df.scenario == "normal"]
    for tier in ["excellent", "good", "fair", "poor", "minimal"]:
        part = norm[norm.quality_tier == tier]
        if len(part):
            picks.append(("normal", tier, part.iloc[rng.randrange(len(part))]))
    dr = df[df.scenario == "drifted"]
    for (dt, var), part in dr.groupby(["drift_type", "drift_variant"]):
        for _ in range(examples_per_variant):
            picks.append((dt, var, part.iloc[rng.randrange(len(part))]))
    for scen, var, row in picks:
        lab = (f"{row.ground_truth_label} (simulated score {row.ground_truth_score})"
               if isinstance(row.ground_truth_label, str) else "not labelled")
        head = (f"<!-- SYNTHETIC EXAMPLE: {row.sample_id} | scenario={row.scenario} | "
                f"drift_type={row.drift_type} | variant={row.drift_variant} | "
                f"project={row.project_type} | label={lab} -->\n\n")
        (ex_dir / f"{scen}__{var}__{row.sample_id}.md").write_text(head + row.readme_text)

    lines = ["# Synthetic production dataset v1: summary", "",
             "**SIMULATED DATA.** Generated READMEs with rubric-based simulated labels "
             "(`label_source = synthetic_simulated`). Not real production traffic and not "
             "human annotations. Never used for retraining.", "",
             f"Generated by `python -m phase3.synthetic.build_dataset` (seed {SEED}, "
             f"generator {G.GENERATOR_VERSION}, rubric {R.RUBRIC_VERSION}).", "",
             f"Validation: **{'PASSED' if checks['passed'] else 'FAILED'}**"
             + ("" if checks["passed"] else " - " + "; ".join(checks["errors"])), "",
             "## Counts", "", f"* Rows: {checks['n_rows']}",
             f"* Scenarios: {checks['scenario_counts']}",
             f"* Drift types (100 each): {checks['drift_type_counts']}",
             f"* Duplicate texts: {checks['duplicate_texts']}, duplicate ids: "
             f"{checks['duplicate_sample_ids']}, empty texts: {checks['empty_texts']}, same first "
             f"300 characters: {checks['same_first_300_chars']}", ""]
    if checks.get("labelled_rows"):
        lines += ["## Labels (simulated)", "", "| Scenario | good | bad | good share |", "|---|---|---|---|"]
        for s, d in checks["label_distribution"].items():
            g, b = d.get("good", 0), d.get("bad", 0)
            lines.append(f"| {s} | {g} | {b} | {g / (g + b):.0%} |")
        lines += ["", "| Drift type | good | bad |", "|---|---|---|"]
        for s, d in checks["label_distribution_by_drift_type"].items():
            lines.append(f"| {s} | {d.get('good', 0)} | {d.get('bad', 0)} |")
        lines += ["", f"Rubric recomputation mismatches: {checks['rubric_recompute_mismatches']}; "
                  f"label/score contradictions: {checks['label_score_contradictions']}.", ""]
    else:
        lines += ["## Labels", "", "Not labelled yet.", ""]
    lines += ["## README length (words)", "", "| Scenario | mean | median | min | max |", "|---|---|---|---|---|"]
    for s, d in checks["length_words"].items():
        lines.append(f"| {s} | {d['mean']} | {d['50%']} | {d['min']:.0f} | {d['max']:.0f} |")
    lines += ["", "## Structure features: normal vs drifted", "",
              "| Feature | mean normal | mean drifted | KS | p |", "|---|---|---|---|---|"]
    fm = checks["feature_means_by_scenario"]
    for c, v in checks["normal_vs_drifted_ks"].items():
        lines.append(f"| {c} | {fm['normal'][c]} | {fm['drifted'][c]} | {v['ks']} | {v['p']:.2g} |")
    if "phase1_reference_feature_means" in checks:
        lines += ["", "## Normal synthetic vs Phase 1 reference (val + test)", "",
                  "| Feature | mean Phase 1 | mean normal synthetic | KS |", "|---|---|---|---|"]
        for c, v in checks["phase1_reference_feature_means"].items():
            lines.append(f"| {c} | {v} | {fm['normal'][c]} | {checks['normal_vs_phase1_reference_ks'][c]} |")
    lines += ["", "## Median structure features by drift type", "",
              "| Drift type | words | headings | code blocks | links | lists | tables | install | usage |",
              "|---|---|---|---|---|---|---|---|---|"]
    for t, v in checks["feature_medians_by_drift_type"].items():
        lines.append(f"| {t} | {v['n_words']} | {v['n_headings']} | {v['n_code_blocks']} | {v['n_links']} | "
                     f"{v['n_list_items']} | {v['n_table_rows']} | {v['has_install_section']} | {v['has_usage_section']} |")
    lines += ["", f"Dataset interface validator: **{checks['dataset_interface']['status']}**.", "",
              "Examples for manual inspection: `phase3/docs/synthetic/examples/` (one per normal "
              "quality tier and per drift variant).", "",
              "See `phase3/docs/synthetic/LABELING_RUBRIC.md` for the rubric and its limitations."]
    (DOCS / "DATASET_SUMMARY.md").write_text("\n".join(lines) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("cmd", choices=["generate", "label", "validate"])
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)
    if args.cmd == "generate":
        df = generate(args.seed)
        print(json.dumps(write(df, "generate"), indent=2))
    elif args.cmd == "label":
        df = pd.read_csv(DATA_FILE)
        df = apply_labels(df)
        print(json.dumps(write(df, "label"), indent=2))
    else:
        df = pd.read_csv(DATA_FILE)
        ref = pd.concat([pd.read_csv(PROJECT_ROOT / "data" / "processed" / f"{s}.csv") for s in ("val", "test")])
        checks, feats = validate(df, ref["content"].fillna("").astype(str).tolist())
        VALIDATION.write_text(json.dumps(checks, indent=2, default=str))
        write_docs(df, checks, feats)
        print(json.dumps({"passed": checks["passed"], "errors": checks["errors"]}, indent=2))
        return 0 if checks["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
