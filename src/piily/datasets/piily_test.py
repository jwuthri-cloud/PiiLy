"""Our own synthetic test set: data/synth/test_v0/docs.jsonl.

Source: written by claude-sonnet-5-5 from value sheets that code generated (Faker 40.54.0
values per country), then checked by a second claude-sonnet-5-5 pass that rejects any
text with personal data that is not on its sheet. Build it with `python -m
piily.synth.write` (see that module). Labels come from exact string matches of the sheet
values, so they are complete for the accepted documents.

Known limits: all text is LLM-written; names and cities come from Faker pools, and Faker
city names are often invented; about 15% of documents have no PII on purpose.
"""

from __future__ import annotations

import random
from collections import defaultdict
from pathlib import Path

from ..types import Doc, read_jsonl

NAME = "piily_test"
LICENSE = "own data (generated for this project)"
SOURCE = "data/synth/test_v0/docs.jsonl (piily.synth.write, seed 20261124)"
_PATH = Path(__file__).resolve().parents[3] / "data" / "synth" / "test_v0" / "docs.jsonl"


def build(per_lang: int, seed: int) -> list[Doc]:
    by_lang: dict[str, list[Doc]] = defaultdict(list)
    for doc in read_jsonl(_PATH):
        by_lang[doc.lang].append(doc)
    rng = random.Random(seed)
    docs: list[Doc] = []
    for lang in sorted(by_lang):
        pool = sorted(by_lang[lang], key=lambda doc: doc.id)
        for doc in rng.sample(pool, min(per_lang, len(pool))):
            docs.append(Doc(id=f"{NAME}-{doc.id}", source=NAME, lang=doc.lang, text=doc.text, spans=doc.spans, meta=doc.meta))
    return docs
