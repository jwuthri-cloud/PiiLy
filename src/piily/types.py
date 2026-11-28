"""Shared data format: a document with character spans."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True, order=True)
class Span:
    """Characters text[start:end] carry `label` (a name from piily.policy)."""

    start: int
    end: int
    label: str


@dataclass
class Doc:
    id: str
    source: str  # dataset name
    lang: str  # ISO 639-1 code
    text: str
    spans: list[Span]
    meta: dict = field(default_factory=dict)


def write_jsonl(path: Path, docs: Iterable[Doc]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as out:
        for doc in docs:
            out.write(json.dumps(asdict(doc), ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> Iterator[Doc]:
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            row["spans"] = [Span(**span) for span in row["spans"]]
            yield Doc(**row)
