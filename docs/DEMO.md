# Showing DVC and MLflow working

## Screenshots in `docs/screenshots/`

All of these come from real commands run on this project on 14 Oct 2026.

- The `mlflow_*` images are browser screenshots of the MLflow UI, taken at 1600×950.
- The `dvc_*` images show the real terminal output of each command, drawn in a terminal-style frame.
  For a screenshot of your own Terminal window, follow the live demo below and press
  **Cmd + Shift + 4**, then **Space**, then click the window.

| file | what it shows |
|---|---|
| `dvc_1_setup_status_remote.png` | `dvc status`, `dvc remote list`, `dvc push`, `dvc status -c`, the `data/raw.dvc` pointer file, and the files DVC tracks |
| `dvc_2_pipeline_dag.png` | `dvc dag`: the 8-stage pipeline graph |
| `dvc_3_repro.png` | `dvc repro` skipping unchanged stages, then a forced rerun of the `eda` stage |
| `dvc_4_metrics_params.png` | `dvc metrics show` (test results) and `dvc params diff` (Phase 1 vs round 2 settings) |
| `dvc_5_checkout_restore.png` | Delete a data file, then `dvc status` detects it and `dvc checkout` restores it |
| `mlflow_1_runs_list.png` | The 38 round-2 runs in experiment `readme-quality-phase1` |
| `mlflow_2_selected_runs.png` | Only the two selected models (`tags.selected = "true"`) |
| `mlflow_3_selected_regression_run.png` | One run's page: train/val/test metrics, hyperparameters, data-hash and split tags, `selected: true` |
| `mlflow_4_compare_regression_runs.png` | Compare view of the 6 LightGBM regression runs (parallel coordinates plot) |
| `mlflow_5_chart_view.png` | Chart view: validation MAE / R² / RMSE bars for the regression runs |

## Live demo (about 5 minutes)

Open Terminal:

```bash
cd ~/Documents/mlops
source .venv/bin/activate
```

**DVC**

```bash
dvc status                 # "Data and pipelines are up to date."
dvc dag                    # pipeline graph
dvc repro                  # every stage skipped: nothing changed
dvc metrics show --json reports/test_metrics.json | python -m json.tool
dvc remote list            # localremote -> ~/dvc-storage/mlops
dvc status -c              # cache and remote in sync

# Restore demo: DVC brings back a deleted file
rm data/processed/train.csv
dvc status                 # reports train.csv as deleted
dvc checkout               # "A  data/processed/train.csv"
dvc status                 # up to date again
```

Optional: `dvc repro --force --single-item eda` reruns one stage (about 10 s, no new MLflow runs).

**MLflow**

```bash
mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000
```

1. Open http://127.0.0.1:5000 and click **Model training** at the top left. If the page opens
   in GenAI mode, switch it here.
2. Click the experiment **readme-quality-phase1**.
3. In the search box, type `tags.experiment_round = "2"` and press Enter to see the 38 runs.
4. Click a run, for example `regression-tfidf_structure_lightgbm`, to see its metrics, parameters and tags.
5. Tick 2–6 runs and click **Compare** to see the side-by-side and parallel-coordinates view.
6. Click the chart icon next to the list icon and type `val_` in "Search metric charts" to see the
   validation bar charts.

Stop the UI with **Ctrl + C**.

Avoid running `python src/train.py` during the demo. It works, but it adds 38 more runs to MLflow.
