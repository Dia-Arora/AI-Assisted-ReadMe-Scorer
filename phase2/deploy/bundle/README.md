# Docker bundle (generated, not committed)

`python phase2/deploy/build_bundle.py` fills this folder with the Model A files,
`data/processed/train.csv` and a portable copy of the MLflow registry. The Dockerfile copies
it to `/app`. Only this README, `.gitignore` and `mlflow_registry.dvc` are tracked by git; the
registry copy itself is in DVC (DagsHub) so the Render build can download it.
