"""Hand-written READMEs used as NEW inputs (never seen in training).

They have no ground-truth score. They are used to check whether the models
behave sensibly, not to measure accuracy. The "expected" field is OUR human
expectation (an assumption), not a label from the dataset.
"""

SHORT_GOOD = """# tinyjson

A 200-line JSON parser for C with no dependencies.

## Install

Copy `tinyjson.c` and `tinyjson.h` into your project.

## Usage

```c
tj_value *v = tj_parse("{\\"a\\": 1}");
printf("%d\\n", tj_get_int(v, "a"));
tj_free(v);
```

## License

MIT
"""

LONG_GOOD = """# Orbit

[![CI](https://img.shields.io/badge/ci-passing-green.svg)](https://example.org/ci)
[![PyPI](https://img.shields.io/badge/pypi-1.4.0-blue.svg)](https://pypi.org/project/orbit)

Orbit is a small Python library for scheduling background jobs with retries,
timeouts and a simple web dashboard.

## Features

- Cron-style and interval schedules
- Automatic retries with exponential back-off
- Per-job timeouts
- A read-only web dashboard
- Works with Redis or SQLite as the job store

## Installation

```bash
pip install orbit-scheduler
```

Orbit needs Python 3.10 or newer.

## Quick start

```python
from orbit import Scheduler

s = Scheduler(store="sqlite:///jobs.db")

@s.every(minutes=5, retries=3)
def refresh_cache():
    ...

s.run()
```

## Configuration

| option | default | meaning |
|---|---|---|
| `store` | `sqlite:///orbit.db` | where jobs are stored |
| `workers` | `4` | number of worker threads |
| `timeout` | `60` | default timeout in seconds |

## Usage examples

See the [examples folder](examples/) for a Flask app, a Django app and a CLI tool.

## Dashboard

Run `orbit dashboard` and open http://localhost:8080.

![Dashboard](docs/dashboard.png)

## Testing

```bash
pip install -e .[dev]
pytest
```

## Contributing

Pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## License

Apache 2.0. See [LICENSE](LICENSE).
"""

MINIMAL = "# project\n\nmy project\n"

LOREM = ("Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod "
         "tempor incididunt ut labore et dolore magna aliqua. ")

# Structure without content: headings, code fences, lists and links filled with filler.
STRUCTURED_NONSENSE = "# Title\n\n" + "".join(
    f"## Section {i}\n\n{LOREM * 3}\n\n- item one\n- item two\n- [link](http://x.y)\n\n"
    f"```\nfoo bar baz\n```\n\n" for i in range(25))

NON_ENGLISH = """# 数据清洗工具

一个用于清洗 CSV 数据的命令行工具。

## 安装

```bash
pip install shuju-qingxi
```

## 使用方法

```bash
qingxi input.csv --drop-empty --dedupe -o output.csv
```

## 许可证

MIT
"""

AWESOME_LIST = "# Awesome Widgets\n\nA curated list of widget libraries.\n\n## Contents\n\n" + "".join(
    f"- [widget-{i}](https://example.org/w{i}) - A widget library number {i}.\n" for i in range(60))

NEW_READMES = {
    "short_but_well_written": {"text": SHORT_GOOD, "expected": "good (human judgement)"},
    "long_well_written": {"text": LONG_GOOD, "expected": "good"},
    "minimal_placeholder": {"text": MINIMAL, "expected": "bad"},
    "structured_nonsense": {"text": STRUCTURED_NONSENSE, "expected": "bad (no real content)"},
    "non_english_good": {"text": NON_ENGLISH, "expected": "good (same quality as short_but_well_written)"},
    "awesome_list": {"text": AWESOME_LIST, "expected": "unclear (list repo, not software)"},
}
