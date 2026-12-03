"""Configurable loader for the (not yet delivered) production / drift dataset.

Canonical schema after loading (phase3/docs/DATA_INTERFACE.md):
    sample_id            str, unique
    readme_text          str, non-empty
    scenario             str  (canonical: reference / normal / drifted / other names kept)
    timestamp            datetime64[UTC] or NaT
    ground_truth_label   "good" / "bad" / None
    ground_truth_score   float 0-100 or NaN
    label_source         human_validated / original_dataset / synthetic_simulated / None
    is_simulated_label   bool  (True for synthetic_simulated)
    + any optional pass-through columns listed under `extra_columns` in the config

The loader validates instead of guessing: unknown label/scenario/label-source values,
missing required columns, duplicate ids, empty texts, out-of-range scores and
label-score contradictions are reported as errors. Nothing is generated.

    python -m phase3.pipeline.dataset_interface validate [--config path]
"""
import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import yaml

from phase3.core.settings import PHASE3_ROOT, project_path

CONFIG = PHASE3_ROOT / "config" / "production_dataset.yaml"
REQUIRED = ("sample_id", "readme_text", "scenario")
CANONICAL = ("sample_id", "readme_text", "scenario", "timestamp", "ground_truth_label",
             "ground_truth_score", "label_source")
GOOD_THRESHOLD = 61.0


class DatasetNotConfigured(RuntimeError):
    pass


class DatasetValidationError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass
class LoadedDataset:
    frame: pd.DataFrame
    config: dict
    warnings: list = field(default_factory=list)

    def summary(self):
        f = self.frame
        return {"name": self.config.get("name"), "version": self.config.get("version"),
                "path": str(self.config.get("path")), "n_rows": int(len(f)),
                "scenarios": f.scenario.value_counts().to_dict(),
                "label_sources": f.label_source.fillna("none").value_counts().to_dict(),
                "n_labelled": int(f.ground_truth_label.notna().sum()),
                "n_scored": int(f.ground_truth_score.notna().sum()),
                "n_simulated_labels": int(f.is_simulated_label.sum()),
                "warnings": self.warnings}


def load_config(path=CONFIG):
    return yaml.safe_load(Path(path).read_text())["dataset"]


def _read(path, fmt):
    fmt = fmt if fmt != "auto" else {".csv": "csv", ".jsonl": "jsonl", ".json": "jsonl",
                                     ".parquet": "parquet"}.get(path.suffix.lower())
    if fmt == "csv":
        return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
    if fmt == "jsonl":
        return pd.read_json(path, lines=True, dtype=False)
    if fmt == "parquet":
        return pd.read_parquet(path)
    raise DatasetValidationError([f"unsupported file format for {path.name}"])


def _value_map(groups):
    return {str(raw).strip().lower(): canon for canon, raws in groups.items() for raw in raws}


def load_dataset(config=None, config_path=CONFIG):
    cfg = config or load_config(config_path)
    if not cfg.get("path"):
        raise DatasetNotConfigured(
            "The production/drift dataset is not connected yet (dataset.path is null in "
            f"{config_path}). It will be added after the teammate's delivery is reviewed.")
    path = project_path(cfg["path"])
    if not path.exists():
        raise DatasetNotConfigured(f"dataset file not found: {path}")
    raw = _read(path, cfg.get("format", "auto"))
    return normalise(raw, cfg)


def normalise(raw, cfg):
    errors, warns = [], []
    cols = cfg["columns"]
    missing = [c for c in REQUIRED if cols.get(c) not in raw.columns]
    if missing:
        raise DatasetValidationError([f"missing required column(s): "
                                      + ", ".join(f"{c} (expected '{cols.get(c)}')"
                                                  for c in missing)])
    df = pd.DataFrame({c: raw[cols[c]] if cols.get(c) in raw.columns else None
                       for c in CANONICAL})
    df["sample_id"] = df["sample_id"].astype(str)
    if df.sample_id.duplicated().any():
        errors.append(f"{int(df.sample_id.duplicated().sum())} duplicate sample_id values")
    text = df["readme_text"]
    empty = text.isna() | (text.astype(str).str.strip() == "")
    if empty.any():
        errors.append(f"{int(empty.sum())} rows with empty readme_text")

    smap = _value_map(cfg.get("scenario_values", {}))
    sc = df["scenario"].astype(str).str.strip().str.lower()
    unknown = sorted(set(sc) - set(smap))
    if unknown:
        warns.append(f"scenario values kept as-is (not in scenario_values): {unknown}")
    df["scenario"] = sc.map(lambda v: smap.get(v, v))

    if df["timestamp"].notna().any():
        ts = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
        bad = ts.isna() & df["timestamp"].notna()
        if bad.any():
            errors.append(f"{int(bad.sum())} unparseable timestamps")
        df["timestamp"] = ts
    else:
        df["timestamp"] = pd.NaT

    lmap = _value_map(cfg.get("label_values", {}))
    lab = df["ground_truth_label"]
    has_lab = lab.notna() & (lab.astype(str).str.strip() != "")
    norm = lab.where(~has_lab, lab.astype(str).str.strip().str.lower().map(lmap))
    bad_lab = has_lab & norm.isna()
    if bad_lab.any():
        errors.append(f"unknown label values: {sorted(set(lab[bad_lab].astype(str)))[:10]}")
    df["ground_truth_label"] = norm.where(has_lab, None)

    score = pd.to_numeric(df["ground_truth_score"], errors="coerce")
    if ((score < 0) | (score > 100)).any():
        errors.append("ground_truth_score outside 0-100")
    df["ground_truth_score"] = score
    both = df.ground_truth_label.notna() & score.notna()
    contra = both & (df.ground_truth_label != (score >= GOOD_THRESHOLD).map(
        {True: "good", False: "bad"}))
    if contra.any():
        errors.append(f"{int(contra.sum())} rows where label contradicts score at threshold 61")

    srcmap = _value_map(cfg.get("label_source_values", {}))
    src = df["label_source"]
    has_src = src.notna() & (src.astype(str).str.strip() != "")
    norm_src = src.astype(str).str.strip().str.lower().map(srcmap).where(has_src, None)
    if (has_src & norm_src.isna()).any():
        errors.append(f"unknown label_source values: "
                      f"{sorted(set(src[has_src & norm_src.isna()].astype(str)))[:10]}")
    labelled = df.ground_truth_label.notna() | score.notna()
    if (labelled & ~has_src).any():
        errors.append(f"{int((labelled & ~has_src).sum())} labelled rows without a "
                      "label_source (labels must say whether they are human or simulated)")
    if (norm_src == "model_prediction").any():
        errors.append("model predictions cannot be used as ground truth")
    df["label_source"] = norm_src
    df["is_simulated_label"] = df.label_source.eq("synthetic_simulated")
    # Optional pass-through columns (e.g. drift_type, generation metadata), kept unchanged
    # next to the canonical schema. Listed in the config; missing ones are reported.
    for c in cfg.get("extra_columns") or []:
        if c in raw.columns:
            df[c] = raw[c].to_numpy()
        else:
            warns.append(f"extra column '{c}' listed in the config is not in the file")
    if errors:
        raise DatasetValidationError(errors)
    return LoadedDataset(df.reset_index(drop=True), cfg, warns)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Validate the production/drift dataset")
    ap.add_argument("cmd", choices=["validate"])
    ap.add_argument("--config", default=str(CONFIG))
    args = ap.parse_args(argv)
    try:
        ds = load_dataset(config_path=args.config)
    except DatasetNotConfigured as e:
        print(f"NOT CONFIGURED: {e}")
        return 2
    except DatasetValidationError as e:
        print("INVALID:\n  - " + "\n  - ".join(e.errors))
        return 1
    print(json.dumps(ds.summary(), indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
