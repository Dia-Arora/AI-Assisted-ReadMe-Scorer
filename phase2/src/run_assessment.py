"""Run the whole Phase 2 model risk and quality assessment.

Usage (project root, venv active):  python phase2/src/run_assessment.py
Writes only to phase2/reports/. Reads Phase 1 models and data without changing them,
and checks the model checksums before and after to prove it.
"""
import json
import platform
import sys
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

import bias  # noqa: E402
import edge_cases  # noqa: E402
import reliability  # noqa: E402
import threshold_analysis  # noqa: E402
from p2common import FIG_DIR, REPORT_DIR, load_split, model_checksums, save_json, threshold  # noqa: E402

EXPECTED_CHECKSUMS = json.loads((REPORT_DIR.parent / "model_checksums.json").read_text())


def main():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    before = model_checksums()
    assert before == EXPECTED_CHECKSUMS, f"Model files differ from Phase 1: {before}"

    print("1/4 edge cases")
    edge = edge_cases.run()
    edge.to_csv(REPORT_DIR / "edge_cases.csv", index=False)

    print("2/4 reliability")
    pert = reliability.perturbation_results()
    pert.to_csv(REPORT_DIR / "perturbation_details.csv", index=False)
    pert_sum = reliability.summarise_perturbations(pert)
    pert_sum.to_csv(REPORT_DIR / "perturbation_summary.csv", index=False)
    cons = reliability.consistency("val")
    save_json(cons, REPORT_DIR / "consistency_val.json")
    new = reliability.new_readme_results()
    new.to_csv(REPORT_DIR / "new_readmes.csv", index=False)

    print("3/4 bias and limitations")
    b = bias.run()
    save_json(b, REPORT_DIR / "bias.json")
    for view, res in b.items():
        for key in ("by_language", "by_length_band", "by_repo_type"):
            pd.DataFrame(res[key]).to_csv(REPORT_DIR / f"bias_{key}_{view}.csv", index=False)

    print("4/4 threshold (validation only)")
    th = threshold_analysis.run()
    th["label_sweep"].to_csv(REPORT_DIR / "threshold_label_sweep_val.csv", index=False)
    th["decision_sweep"].to_csv(REPORT_DIR / "threshold_decision_sweep_val.csv", index=False)
    save_json({k: v for k, v in th.items() if k not in ("label_sweep", "decision_sweep")},
              REPORT_DIR / "threshold_val.json")

    figures(pert, th)

    after = model_checksums()
    save_json({
        "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": sys.version.split()[0], "platform": platform.platform(),
        "model_checksums_before": before, "model_checksums_after": after,
        "models_unchanged": before == after == EXPECTED_CHECKSUMS,
        "test_set_used_for_threshold": False,
        "edge_cases_raw_crashes": int(edge.raw_crashed.sum()),
        "edge_cases_wrapper_crashes": int(edge.wrapper_crashed.sum()),
    }, REPORT_DIR / "run_summary.json")
    print("done; models unchanged:", before == after)


def figures(pert, th):
    thr = threshold()
    val = load_split("val")

    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.hist(val.readme_quality_score, bins=range(0, 101, 5), color="#4C78A8", edgecolor="white")
    ax.axvline(thr, color="#E45756", lw=2, label=f"threshold {thr:g}")
    ax.axvspan(thr - 5, thr + 5, color="#E45756", alpha=0.12, label="±5 points")
    ax.set(xlabel="readme_quality_score", ylabel="READMEs", title="Validation score distribution")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG_DIR / "val_score_distribution.png", dpi=120)
    plt.close(fig)

    lab = th["label_sweep"]
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    ax.plot(lab["T"], lab.reg_f1_macro, label="regressor score ≥ T (macro F1)", color="#4C78A8")
    ax.plot(lab["T"], lab.clf61_f1_macro_vs_labels_at_T, label="saved classifier (trained at 61)",
            color="#F58518")
    ax2 = ax.twinx()
    ax2.bar(lab["T"], lab.n_true_within_2, alpha=0.2, color="gray")
    ax2.set_ylabel("val READMEs within ±2 of T", color="gray")
    ax.axvline(thr, color="#E45756", ls="--")
    ax.set(xlabel="label threshold T", ylabel="macro F1 (validation)",
           title="Label threshold sweep (validation only)")
    ax.legend(loc="lower left", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "threshold_label_sweep.png", dpi=120)
    plt.close(fig)

    dec = th["decision_sweep"]
    fig, ax = plt.subplots(figsize=(6, 3.5))
    for col, c in [("precision_good", "#4C78A8"), ("recall_good", "#F58518"),
                   ("f1_macro", "#54A24B")]:
        ax.plot(dec.prob_cut, dec[col], marker="o", ms=3, label=col, color=c)
    ax.axvline(0.5, color="gray", ls="--")
    ax.set(xlabel="classifier probability cut-off", title="Decision threshold sweep (labels at 61)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "threshold_decision_sweep.png", dpi=120)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 3.8))
    order = list(reliability.PERTURBATIONS)
    ax.boxplot([pert.loc[pert.perturbation == p, "delta_score"] for p in order],
               showfliers=True, orientation="horizontal")
    ax.set_yticks(range(1, len(order) + 1), order, fontsize=8)
    ax.axvline(0, color="gray", lw=0.8)
    ax.set(xlabel="change in regressor score", title="Score change after each edit (validation)")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "perturbation_deltas.png", dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    main()
