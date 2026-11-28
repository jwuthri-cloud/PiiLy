"""Our own synthetic test set of the label space v2 (the 70 classes): data/synth/test_v2/docs.jsonl.

Source: the wide generator (piily.synth.wide_*). Code makes one value sheet per document, claude-haiku-5-5 or
claude-sonnet-5-5 writes the text around the sheet, code labels the sheet values by exact match, two reviewers
reject a text with an unlisted value of a closed class, an annotator pass labels the annotated classes and gives
each of its spans an entity type, and post transforms add noise. The set is frozen: it is built once with its own
seed and is never used for training.

The documents keep their meta (label_space "v2", span_types, span_sources, annotated_classes, no_label), so
piily.eval scores them over the default mask policy of v2 and per class (piily.scoring). A document of another
label space is an error. So is a document that lacks an annotated class: its unlabelled values of that class would
count as ordinary text, and a mask on them as over-masking.

Known limits: all text is LLM-written, and the values come from the same makers as the training data.
"""

from __future__ import annotations

import random
from collections import defaultdict
from pathlib import Path

from ..policy import V2, annotated_classes, check_doc, label_space
from ..types import Doc, read_jsonl

NAME = "piily_test_v2"
LICENSE = "own data (generated for this project)"
SOURCE = "data/synth/test_v2/docs.jsonl (piily.synth wide generator, frozen test set)"
PATH = Path(__file__).resolve().parents[3] / "data" / "synth" / "test_v2" / "docs.jsonl"


def build(per_lang: int, seed: int) -> list[Doc]:
    by_lang: dict[str, list[Doc]] = defaultdict(list)
    for doc in read_jsonl(PATH):
        if label_space(doc) != V2:
            raise ValueError(f"{PATH}: {doc.id} is not a document of the label space {V2}")
        check_doc(doc)
        if missing := sorted(annotated_classes(V2) - set(doc.meta["annotated_classes"])):
            raise ValueError(f"{PATH}: {doc.id} has no annotation of the classes {missing}: a test document must have every annotated class")
        by_lang[doc.lang].append(doc)
    rng = random.Random(seed)
    docs: list[Doc] = []
    for lang in sorted(by_lang):
        pool = sorted(by_lang[lang], key=lambda doc: doc.id)
        for doc in rng.sample(pool, min(per_lang, len(pool))):
            docs.append(Doc(id=f"{NAME}-{doc.id}", source=NAME, lang=doc.lang, text=doc.text, spans=doc.spans, meta=doc.meta))
    return docs
