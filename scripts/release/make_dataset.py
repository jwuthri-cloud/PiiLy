"""Build the public training data set of PiiLy: one Parquet file and a short card, from the five training files.

    cd <repo> && .venv/bin/python -I -B scripts/release/make_dataset.py

Writes results/release/piily-dataset/{README.md, data/train-00000-of-00001.parquet} and, for our own records only,
results/logs/one70/release/dataset_id_map.jsonl (public id -> id in the training files).
"""
import collections
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).parent))
from make_cards import ACCOUNT, WHAT  # noqa: E402  (the short description of each class)

FILES = (  # training file, name of the source in the public file
    ("data/synth/wide_r5_30k/train_docs.jsonl", "piily"),
    ("data/synth/train_wide_r3_12k_v2/docs.jsonl", "piily"),
    ("data/synth/train_wide_r2r3_v2s2/docs.jsonl", "piily"),
    ("data/train_v2_partial/final/openpii_12k.jsonl", "openpii"),
    ("data/train_v2_partial/final/nemotron_12k.jsonl", "nemotron"),
)
OUT = Path("results/release/piily-dataset")
ID_MAP = Path("results/logs/one70/release/dataset_id_map.jsonl")
REPO = f"{ACCOUNT}/piily-dataset"
ALL = json.loads(Path("results/release/piily/config.json").read_text())["piily_policies"]["all"]
DEFAULT = set(json.loads(Path("results/release/piily/config.json").read_text())["piily_policies"]["default"])
assert set(ALL) == set(WHAT) and len(ALL) == 70

SCHEMA = pa.schema([
    ("id", pa.string()), ("source", pa.string()), ("language", pa.string()), ("text", pa.string()),
    ("spans", pa.list_(pa.struct([("start", pa.int32()), ("end", pa.int32()), ("label", pa.string())]))),
    ("labelled_classes", pa.list_(pa.string())),
    ("document_type", pa.string()), ("domain", pa.string()), ("country", pa.string()),
])


def rows():
    own = 0
    for path, source in FILES:
        for line in open(path):
            doc = json.loads(line)
            meta = doc["meta"]
            if source == "piily":
                own += 1
                new_id, labelled, country = f"piily-{own:06d}", ALL, meta["country"]
            else:
                assert doc["id"].startswith("pub_")
                new_id, labelled, country = doc["id"][len("pub_"):], meta["labelled_classes"], meta.get("region")
            spans = sorted(({"start": s["start"], "end": s["end"], "label": s["label"]} for s in doc["spans"]), key=lambda s: (s["start"], s["end"]))
            assert all(0 <= s["start"] < s["end"] <= len(doc["text"]) and s["label"] in labelled for s in spans), doc["id"]
            yield doc["id"], {"id": new_id, "source": source, "language": doc["lang"], "text": doc["text"], "spans": spans, "labelled_classes": list(labelled),
                              "document_type": meta.get("document_type"), "domain": meta.get("domain"), "country": country}


def card(count: dict, languages: dict, labelled: dict, span_count: dict, documents: int) -> str:
    class_rows = [f"| `{name}` | {WHAT[name]} | {'yes' if name in DEFAULT else 'no'} | {span_count[name]:,} |" for name in sorted(ALL)]
    return "\n".join([
        "---", "license: cc-by-4.0", "task_categories:", "  - token-classification", "language:", *[f"  - {code}" for code in ("en", "fr", "es", "de", "it", "pt")],
        "tags:", *[f"  - {tag}" for tag in ("pii", "privacy", "synthetic", "ner", "data-masking")], "pretty_name: PiiLy training data", "size_categories:", "  - 10K<n<100K", "---", "",
        "# PiiLy training data", "",
        f"{documents:,} synthetic documents with PII labels: character spans, 70 classes, 6 languages (English, French, Spanish, German, Italian, Portuguese).",
        f"It is the training data of the models [PiiLy](https://huggingface.co/{ACCOUNT}/piily-medium) and [PiiLy small](https://huggingface.co/{ACCOUNT}/piily-small).", "",
        "**No real personal data.** Every name, number, address, password and key in the texts is made up.", "",
        "## Load it", "",
        "```python", "from datasets import load_dataset", "", f'data = load_dataset("{REPO}", split="train")', "row = data[0]",
        'for span in row["spans"]:', '    print(span["label"], repr(row["text"][span["start"]:span["end"]]))', "```", "",
        "## What is inside", "",
        "| source | documents | languages | classes with labels | what it is |", "|---|---|---|---|---|",
        f"| `piily` | {count['piily']:,} | all 6, about the same number each | all 70 | Documents written by Claude models for this project: forms, letters, e-mails, chats, logs, records. "
        "Code made the personal values and their labels; a Claude model labelled the free-text classes (health, job, ...). |",
        f"| `openpii` | {count['openpii']:,} | all 6, {languages['openpii']['en']:,} each | {labelled['openpii']} | Rows of [OpenPII 1M](https://huggingface.co/datasets/ai4privacy/pii-masking-openpii-1m). "
        "We mapped their labels to our classes. |",
        f"| `nemotron` | {count['nemotron']:,} | English | {labelled['nemotron']} | Rows of [Nemotron-PII](https://huggingface.co/datasets/nvidia/Nemotron-PII). We mapped their labels to our classes. |", "",
        "## Columns", "",
        "| column | what it is |", "|---|---|",
        "| `id` | id of the document |", "| `source` | `piily`, `openpii` or `nemotron` |", "| `language` | `en`, `fr`, `es`, `de`, `it` or `pt` |", "| `text` | the document |",
        "| `spans` | the labels: `start` and `end` (character positions in `text`) and `label` (one of the 70 classes) |",
        "| `labelled_classes` | the classes that this document has labels for |",
        "| `document_type`, `domain`, `country` | what kind of document it is (empty where the source does not say) |", "",
        "**Read `labelled_classes` before you train.** An `openpii` or `nemotron` document has labels for some classes only. "
        "A value of another class can be in its text without a label, so do not teach a model that the rest of such a text is \"not PII\". "
        "A `piily` document has labels for all 70 classes.", "",
        "## The 70 classes", "",
        "\"Masked by default\" = the PiiLy models mask the class when you change nothing.", "",
        "| class | what it is | masked by default | spans |", "|---|---|---|---|", *class_rows, "",
        "## Good to know", "",
        "- The texts are synthetic. A value that matches a real person, phone number or key does so by chance. The API keys and passwords only look real.",
        "- The labels were made by code and by a language model. Nobody checked every document by hand. In a blind check of 300 of the newest documents, about 1% of the spans were wrong.",
        "- There is one split, `train`. The PiiLy models used 2,423 of these documents for validation.",
        "- A detector trained on this data is not a guarantee: add a human check where a miss causes harm.", "",
        "## Licence", "",
        "CC BY 4.0. Credit \"The PiiLy authors\" and keep the credits of the two sources:", "",
        "- OpenPII 1M, © 2026 Ai Suisse SA (Ai4Privacy), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: a sample of the train rows; labels mapped to our classes; some labels not used.",
        "- Nemotron-PII, NVIDIA Corporation, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: a sample of the train documents; labels mapped to our classes; some labels not used.", "",
    ])


if __name__ == "__main__":
    (OUT / "data").mkdir(parents=True, exist_ok=True)
    count, languages, labelled = collections.Counter(), collections.defaultdict(collections.Counter), {}
    span_count = collections.Counter({name: 0 for name in ALL})
    table, seen = [], set()
    with ID_MAP.open("w") as id_map:
        for old_id, row in rows():
            assert row["id"] not in seen
            seen.add(row["id"])
            id_map.write(json.dumps({"id": row["id"], "training_id": old_id}) + "\n")
            count[row["source"]] += 1
            languages[row["source"]][row["language"]] += 1
            labelled.setdefault(row["source"], len(row["labelled_classes"]))
            assert labelled[row["source"]] == len(row["labelled_classes"])
            span_count.update(span["label"] for span in row["spans"])
            table.append(row)
    pq.write_table(pa.Table.from_pylist(table, schema=SCHEMA), OUT / "data" / "train-00000-of-00001.parquet", compression="zstd")
    (OUT / "README.md").write_text(card(count, languages, labelled, span_count, len(table)))
    print(len(table), "documents", dict(count), "| spans", sum(span_count.values()), "| classes without a span:", [name for name in ALL if not span_count[name]])
