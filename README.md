# PiiLy

PiiLy finds personal data (PII) in text, so that you can mask it: names, e-mails, phone numbers, addresses, IDs, bank data,
passwords, health facts and more.

- **70 classes**, 6 languages: English, French, Spanish, German, Italian, Portuguese.
- Small: it runs on a CPU. The smallest file is 72.9 MB.
- Trained on synthetic text only. No real personal data.

This repository holds the code. The models and the training data are on Hugging Face:

| what | where |
|---|---|
| PiiLy (22 layers) | [Jwuthrich/piily-medium](https://huggingface.co/Jwuthrich/piily-medium) |
| PiiLy small (11 layers) | [Jwuthrich/piily-small](https://huggingface.co/Jwuthrich/piily-small) |
| PiiLy large (22 layers, wider): the most accurate, about 2 times slower than PiiLy | [Jwuthrich/piily-large](https://huggingface.co/Jwuthrich/piily-large) |
| Training data, 72,461 documents | [Jwuthrich/piily-dataset](https://huggingface.co/datasets/Jwuthrich/piily-dataset) |

Each model page has the scores for every class and a comparison with another public model.

## Use a model

```bash
pip install onnxruntime==1.32.0 tokenizers==0.23.3 numpy==2.5.5 huggingface_hub
hf download Jwuthrich/piily-medium --local-dir piily
cd piily
```

```python
from piily_onnx import PiiLy, mask

piily = PiiLy(".")
text = "Dear Ms Keller, we will call +41 44 555 01 23 or write to anna.keller@example.com."
spans = piily.detect(text)   # [(start, end, class), ...]
print(mask(text, spans))
```

The model page shows how to choose the classes to mask.

## What is in this repository

| path | what it is |
|---|---|
| `src/piily/detectors` | PiiLy and the models we compare it with, behind one interface |
| `src/piily/datasets` | loaders of the public test sets |
| `src/piily/scoring.py`, `eval.py` | scoring per character: what is missed, what is masked without need |
| `src/piily/policy.py` | the mask policies: which classes are masked |
| `src/piily/synth` | the generator of the synthetic documents and their labels (it calls Claude models) |
| `src/piily/train.py`, `export_onnx.py` | training, training from a teacher (distillation), ONNX export |
| `scripts/release` | `piily_onnx.py` (the helper file inside each model), and the builders of the model pages and of the data set |
| `scripts/train.sbatch`, `scripts/stage_cluster.sh` | a Slurm training job and the script that copies the code to a cluster |
| `bench` | CPU speed benchmark |
| `tests` | unit tests |

The data sets, the trained models and the result logs are not in git.

## Set up

The versions are pinned in `uv.lock`. Each part has its own dependency group in `pyproject.toml`: `eval`, `train`, `generate`, `bench`.

```bash
uv sync --frozen --group eval
```

```bash
uv run --group eval pytest
```

Some tests read data files that are not in git. They fail without these files.

## Licence

Apache-2.0, see [LICENSE](LICENSE). Copyright 2026 The PiiLy authors.
