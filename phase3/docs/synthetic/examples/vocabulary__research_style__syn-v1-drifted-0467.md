<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0467 | scenario=drifted | drift_type=vocabulary | variant=research_style | project=dev_tool | label=bad (simulated score 55.0) -->

# dotdoctor-pro: Generating changelogs and release notes from git history

Official implementation of the NeurIPS 2024 paper. [[arXiv]](https://arxiv.org/abs/2409.48456) [[Project page]](https://dkowalski.github.io/dotdoctor-pro)

## Abstract

We study generating changelogs and release notes from git history. Prior approaches rely on hand-crafted heuristics and degrade under distribution shift. We propose a sparse formulation that is provably consistent, and show improvements of 2-14% over strong baselines on 5 benchmarks.

## Environment

```bash
conda env create -f environment.yml
conda activate dotdoctor_pro
```

## Reproducing the experiments

Run main.py with the right flags.

## Results

| Method | Benchmark A | Benchmark B |
|---|---|---|
| Baseline | 68.0 | 75.6 |
| Prior work | 70.3 | 70.1 |
| Ours | 84.9 | 80.5 |

## Documentation

- [Blog post: introducing dotdoctor-pro](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/blog-post-introducing-dotdoctor-pro)
- [Conference talk (video)](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/conference-talk-video)
- [Code of conduct](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/code-of-conduct)
- [Examples repository](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/examples-repository)
- [Design document](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/design-document)
- [Issue tracker](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/issue-tracker)
- [Roadmap](https://github.com/dkowalski/dotdoctor-pro/wiki/roadmap)
- [Discussions](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/discussions)
- [Security policy](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/security-policy)

## Limitations

There is no telemetry; nothing leaves your machine unless you configure an external service. It does not try to replace Node.js; it makes the common cases shorter to write. dotdoctor-pro was started because existing tools for generating changelogs and release notes from git history were either too heavy or too hard to configure.

## Method

Our model has three parts: an encoder, a contrastive objective and a calibration step. Training uses Adafactor with a cosine schedule for 45 epochs. Hyperparameters for every table are in `configs/paper/`.

## Method

Our model has three parts: an encoder, a variational objective and a calibration step. Training uses SGD with momentum with a cosine schedule for 184 epochs. Hyperparameters for every table are in `configs/paper/`.

## Datasets

- [ShiftEval](https://archive.org/details/shifteval): train/val/test splits as in the paper
- [BenchB](https://zenodo.org/records/benchb): preprocessed version
- [MiniSuite](https://huggingface.co/datasets/minisuite): preprocessed version

## Datasets

- [BenchB](https://zenodo.org/records/benchb): download with scripts/get_data.sh
- [MiniSuite](https://huggingface.co/datasets/minisuite): preprocessed version
- [OpenSet](https://huggingface.co/datasets/openset): train/val/test splits as in the paper

## Resources

- [Security policy](https://github.com/dkowalski/dotdoctor-pro/wiki/security-policy)
- [Code of conduct](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/code-of-conduct)
- [Documentation](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/documentation)
- [Design document](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/design-document)
- [Issue tracker](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/issue-tracker)
- [API reference](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/api-reference)
- [Conference talk (video)](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/conference-talk-video)
- [Changelog](https://github.com/dkowalski/dotdoctor-pro/blob/main/docs/changelog)
- [Blog post: introducing dotdoctor-pro](https://github.com/dkowalski/dotdoctor-pro/wiki/blog-post-introducing-dotdoctor-pro)

## Pretrained models

| Model | Params | Checkpoint |
|---|---|---|
| dotdoctor-pro-small | 22M | [download](https://huggingface.co/dkowalski/dotdoctor-pro-small) |
| dotdoctor-pro-base | 86M | [download](https://huggingface.co/dkowalski/dotdoctor-pro-base) |
| dotdoctor-pro-large | 304M | [download](https://huggingface.co/dkowalski/dotdoctor-pro-large) |

## Pretrained models

| Model | Params | Checkpoint |
|---|---|---|
| dotdoctor-pro-small | 22M | [download](https://huggingface.co/dkowalski/dotdoctor-pro-small) |
| dotdoctor-pro-base | 86M | [download](https://huggingface.co/dkowalski/dotdoctor-pro-base) |
| dotdoctor-pro-large | 304M | [download](https://huggingface.co/dkowalski/dotdoctor-pro-large) |

## Datasets

- [MiniSuite](https://huggingface.co/datasets/minisuite): download with scripts/get_data.sh
- [BenchA](https://archive.org/details/bencha): download with scripts/get_data.sh
- [ShiftEval](https://zenodo.org/records/shifteval): train/val/test splits as in the paper

## Citation

```bibtex
@inproceedings{dkowalski2024,
  title={dotdoctor-pro},
  author={Anonymous},
  booktitle={NeurIPS},
  year={2024}
}
```

## License

Code under Apache-2.0; pretrained weights for research use only.
