<!-- SYNTHETIC EXAMPLE: syn-v1-normal-0008 | scenario=normal | drift_type=none | variant=none | project=ml_project | label=bad (simulated score 48.0) -->

# Tabular Denoiser

![Version](https://img.shields.io/badge/version-3.0.7-green)

Tabular Denoiser is a machine learning project for detecting defects on PCB images with a lightweight YOLO model. It is intended for manufacturing teams.

Stack: PyTorch, scikit-learn, Hydra. 

Example:

Train a model with the default config:

```bash
python train.py --config configs/resnet50.yaml --seed 42
```

Evaluate and predict:

```bash
python evaluate.py --checkpoint runs/best.ckpt
python predict.py --input samples/ --output predictions.csv
```

Metrics and plots are written to `runs/`.

**Changelog**

- **2.4.0**: improved error messages
- **1.3.0**: improved error messages
- **0.2.0**: reworked configuration loading
- **0.1.0**: improved the CLI

Full history: [CHANGELOG.md](https://github.com/ravi-n/tabular_denoiser/blob/main/CHANGELOG.md)

**What you get**

- **Docker image for inference**: See [the architecture notes](docs/architecture.md) for a diagram of the components.
- **Evaluation scripts and plots**: It does not try to replace PyTorch; it makes the common cases shorter to write.
- **Reproducible training with fixed seeds**: Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs.
- **Experiment tracking with MLflow**: Compared with similar tools, Tabular Denoiser focuses on predictable behaviour rather than on the longest feature list.
- **Mixed-precision training**: Compared with similar tools, Tabular Denoiser focuses on predictable behaviour rather than on the longest feature list.
- **Data versioning with DVC**: Before 1.0 the configuration format may still change; we will provide a migration script.
- **ONNX export**: Before 1.0 the configuration format may still change; we will provide a migration script.
- **Pretrained checkpoints**: Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs.

**Background**

Large inputs are split into batches of 500 items, which keeps latency low under load. Most of the heavy lifting is done by PyTorch. Tabular Denoiser adds a thin layer for configuration, logging and error reporting.

Most of the heavy lifting is done by PyTorch. Tabular Denoiser adds a thin layer for configuration, logging and error reporting. The data model has three main objects: projects, runs and results. Each run belongs to one project.

Configuration is validated at start-up, and invalid values stop the program with a clear message. We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 12 ms. The reproducible training with fixed seeds feature was added after feedback from manufacturing teams. Large inputs are split into batches of 64 items, which keeps latency low under load. Most of the heavy lifting is done by PyTorch. Tabular Denoiser adds a thin layer for configuration, logging and error reporting.

RUNNING TESTS

```bash
pytest -q
```

CI runs the same command on every pull request.

**🤝 Contributing**

Pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.

**Licence**

This project is licensed under the BSD-3-Clause License - see [LICENSE](LICENSE).
