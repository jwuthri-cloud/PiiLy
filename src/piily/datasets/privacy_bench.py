"""PrivacyBench v2.5 (Tonic AI): synthetic workplace messages and document pages, human-corrected PII spans.

Source: https://huggingface.co/datasets/TonicAI/Privacy-Bench at the commit in REVISION.
Licence: CC BY 4.0, read in the dataset card at that URL (README.md front matter "license: cc-by-4.0";
the repo has no separate licence file). Attribution: Tonic AI, "PrivacyBench: A Benchmark for
Synthesizing Personal Workplace Data", 2026. All data is synthetic (the card says so).

Files used, for the six workspaces whose generated spans were corrected by human annotators:
    human_annotations/<workspace>.jsonl            one row per email body or Slack message
    human_annotations/<workspace>_documents.jsonl  one row per PDF page or DOCX page segment
The dataset has no train / validation / test split: every file is evaluation data. The 15 workspaces
with machine-generated spans only (ground_truth/) and the XLSX / CSV files are not used.

One document is one row: one email body, one Slack message or one document page. English only.
At this revision: 5,854 rows = 677 emails + 4,521 Slack messages + 656 pages. Average length in
characters: email 549, Slack message 115, page 2,598.
Sampling: the 18 groups (workspace x email / slack / page) are shuffled, then documents are taken one
per group in turn. So a third of the sample is pages (until the pages run out), and pages carry most
of the characters.

Label mapping:
    NAME_GIVEN, NAME_FAMILY -> PERSON (kept as two spans, as in the source)
    EMAIL_ADDRESS -> EMAIL, PHONE_NUMBER -> PHONE, EMPLOYEE_ID -> ID_NUMBER, ORGANIZATION -> ORG, URL -> URL
    LOCATION_ADDRESS -> ADDRESS: the values are street addresses, with or without city, state and ZIP code,
        street names and crossings; 3 of 419 spans are a city, state or region alone.
        Exception: a restaurant label with a store number, such as "#2431 Boulder Pearl St", -> LOCATION
        (OPTIONAL). It names a shop, not a postal address, and the annotators marked only 30 of the 125
        labels of this shape, so as MUST_MASK it would create false misses.
    ACCOUNT_NUMBER -> ID_NUMBER: most values are customer, policy and provider identifiers; 29 of 167
        spans are brokerage account numbers, which would be FINANCIAL. Both labels are MUST_MASK.
    USERNAME -> USERNAME: Slack user ids. The source span of a Slack mention is "<@U02CARLOS>"; the span
        here is "U02CARLOS", without the "<@" and ">" markup, so the markup is never a missed character.
Span repairs (Doc.text is never changed):
- White space is trimmed at both ends (143 source spans start with a space).
- The separators in EDGE_NOISE are trimmed at both ends, and a bracket with no partner inside the span
  is dropped: "(1275409863" -> "1275409863", "Beckstead," -> "Beckstead" (34 spans).
- A street address directly followed by ", City, ST 12345" is extended over that tail (48 spans), as in
  the other 280 full addresses of the source and as the ADDRESS policy asks.

Known limits:
- The source has 10 labels. It does not annotate dates, dates of birth, ages, a city, state or country
  written alone, passwords, or identifiers other than employee and account numbers (deal, policy-memo and
  document references). Over-mask numbers are inflated for a detector that masks those as MUST_MASK labels.
- Gold that is missing, found with pattern searches over the 5,854 rows: 6 emails (3 are shared
  mailboxes), 1 phone number (in an email signature; the message files carry only names, organisations,
  emails and user names), 8 of 20 provider (NPI) numbers, 5 of 6 mentions of a child's enrollment id,
  1 date of birth, 1 password written twice, 13 postal addresses (10 times "Lilly Corporate Center,
  Drop Code 1836, Indianapolis, IN 46285") and at most 1% of the mentions of names that are annotated
  elsewhere. "City, ST 12345" written without a street (12 cases) has no span.
- Gold that is wrong: about 20 PERSON spans are ordinary words ("denver" 9 times, "eod", "nah", "fyi"),
  3 ID_NUMBER spans are sales-opportunity references ("OPP-2026-0418"; 25 more have no span), and 6 spans
  are shifted by two characters ("d G." for "G.", "I 1730582946"). 2 emails keep a final full stop.
- 50 of 25,855 spans start or end inside a word; most are names inside plurals or file names such as
  "ChrisOkeke_Review".
- Names repeat: each workspace has a small cast of synthetic people and companies in all its documents.
"""

from __future__ import annotations

import json
import random
import re
from collections import defaultdict
from itertools import zip_longest

from ..hub import hf_file
from ..types import Doc, Span

NAME = "privacy_bench"
LICENSE = "CC BY 4.0"
REPO = "TonicAI/Privacy-Bench"
REVISION = "a558605ebae33fa8251661cbdec01f27984f3bfc"
SOURCE = f"https://huggingface.co/datasets/{REPO} @ {REVISION} (human_annotations/*.jsonl)"

LANG = "en"
WORKSPACES = (
    "daniel_lincoln_financial_group",
    "isabella_chipotle",
    "megan_donovan_eli_lilly",
    "morgan_morgan_stanley",
    "nora_caterpillar",
    "renee_tyson_foods",
)
LABELS = {
    "NAME_GIVEN": "PERSON",
    "NAME_FAMILY": "PERSON",
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
    "LOCATION_ADDRESS": "ADDRESS",
    "EMPLOYEE_ID": "ID_NUMBER",
    "ACCOUNT_NUMBER": "ID_NUMBER",
    "USERNAME": "USERNAME",
    "ORGANIZATION": "ORG",
    "URL": "URL",
}
EDGE_NOISE = ",|—:!'"  # separators that the annotators left at a span edge; never part of a value
STORE_NUMBER = re.compile(r"#\d{4}\b")
CITY_STATE_ZIP = re.compile(r", [A-Z][a-z]+(?: [A-Z][a-z]+)*, [A-Z]{2} \d{5}\b")


def _rows(filename: str) -> list[dict]:
    path = hf_file(REPO, REVISION, filename, repo_type="dataset")
    with path.open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines]


def _message_kind(meta: dict) -> str:
    """Emails carry a thread_id, Slack messages a thread_ts."""
    is_email, is_slack = "thread_id" in meta, "thread_ts" in meta
    if is_email == is_slack:
        raise ValueError(f"{NAME}: row {meta['row_id']} is not clearly an email or a Slack message")
    return "email" if is_email else "slack"


def _is_noise(char: str) -> bool:
    return char.isspace() or char in EDGE_NOISE


def _span(text: str, raw: dict) -> Span:
    start, end, source = raw["start"], raw["end"], raw["label"]
    if text[start:end] != raw["text"]:
        raise ValueError(f"{NAME}: span {raw} does not match the text {text[start:end]!r}")
    while start < end and _is_noise(text[start]):
        start += 1
    while start < end and _is_noise(text[end - 1]):
        end -= 1
    value = text[start:end]
    if value.startswith("(") and ")" not in value:
        start += 1
    if value.endswith(")") and "(" not in value:
        end -= 1
    label = LABELS[source]
    if source == "USERNAME" and value.startswith("<@") and value.endswith(">"):
        start, end = start + 2, end - 1
    elif source == "LOCATION_ADDRESS":
        if STORE_NUMBER.search(value):
            label = "LOCATION"
        elif tail := CITY_STATE_ZIP.match(text, end):
            end = tail.end()
    return Span(start, end, label)


def _doc(workspace: str, kind: str, row: dict) -> Doc:
    meta, text = row["meta"], row["text"]
    row_id = f"{meta['row_id']}-p{meta['page']}" if kind == "page" else meta["row_id"]
    doc_id = f"{NAME}-{LANG}-{workspace}-{row_id}"
    raw_spans = sorted(row["ground_truth_spans"], key=lambda raw: raw["start"])
    spans = [_span(text, raw) for raw in raw_spans]
    for left, right in zip(spans, spans[1:]):
        if right.start < left.end:
            raise ValueError(f"{doc_id}: spans {left} and {right} overlap")
    labels = [raw["label"] for raw in raw_spans]
    return Doc(id=doc_id, source=NAME, lang=LANG, text=text, spans=spans,
               meta={"workspace": workspace, "kind": kind, "labels": labels})


def build(per_lang: int, seed: int) -> list[Doc]:
    groups: dict[tuple[str, str], list[Doc]] = defaultdict(list)
    for workspace in WORKSPACES:
        for row in _rows(f"human_annotations/{workspace}.jsonl"):
            kind = _message_kind(row["meta"])
            groups[workspace, kind].append(_doc(workspace, kind, row))
        for row in _rows(f"human_annotations/{workspace}_documents.jsonl"):
            groups[workspace, "page"].append(_doc(workspace, "page", row))

    rng = random.Random(seed)
    queues = []
    for key in sorted(groups):
        docs = sorted(groups[key], key=lambda doc: doc.id)
        rng.shuffle(docs)
        queues.append(docs)
    rng.shuffle(queues)
    in_turn = (doc for one_per_group in zip_longest(*queues) for doc in one_per_group if doc is not None)
    return [doc for doc, _ in zip(in_turn, range(per_lang))]
