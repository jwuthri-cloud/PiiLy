"""PII-TRACE (Perplexity AI): synthetic multi-turn chat conversations with exact PII spans.

Source: https://huggingface.co/datasets/perplexity-ai/PII-TRACE, public and not gated.
Licence: MIT, read in the card (`license: mit`, section "License") and in the LICENSE file
(https://huggingface.co/datasets/perplexity-ai/PII-TRACE/blob/1c3eb67bbd43e8571b4433a9d3d76271f9970eb9/LICENSE).
File used: data/train.parquet (205,267 bytes), the only data file: 500 conversations of 4 or
5 turns, 2,653 spans, 50 conversations without any span.

Split: the repo has one split, named "train". It is not a training split of a larger public
set: the card calls the release "a 500-conversation subset" of a "controlled benchmark" and
gives an evaluation protocol for it. The card also allows training on it, so a detector may
have seen these conversations.

Languages: English only (card: `language: en`, "Its English conversations"). The paper
(arXiv:2609.22200) describes 13 languages, but only the English subset is published. The
loader returns "en" documents and nothing for fr, es, de, it, pt.

One document is one whole conversation: the messages in source order (user, assistant, user,
...) joined by one blank line. Each message is unchanged and no role name is added, so every
visible character of Doc.text is a source character. Source offsets count Unicode code
points inside one message; the loader shifts them by the message start and checks the text.

Label mapping (source label, card description, what the values look like in this file):
    private_person   "Person name": full, given, "Surname, Given" or "L. Surname"         -> PERSON
    private_email    "Email address": also "a @ b" and "a at b dot com" forms             -> EMAIL
    private_phone    "Telephone number": with the extension when one is written           -> PHONE
    private_address  "Mailing or location address": all 222 values are unit + building
                     number + street + city                                               -> ADDRESS
    account_number   "Account or reference number": all 224 values look like AC-3HF4-AC6Z-Q8YX
                     or PR...; the text calls them "reference number" of a person's record -> ID_NUMBER
    other_pii        "Other identifier": all 211 values look like MB-2FD2-QZ9VV2 or MD...;
                     the text calls them "ID"                                             -> ID_NUMBER
    secret           "Access code or credential-like value": all 210 values are 9 digits;
                     the text calls them "code" or "access code"                          -> SECRET
    private_date     "Date": plain dates, years 2070 to 2092, no birth context            -> DATE
    private_url      "Link or route"                                                      -> URL
`account_number` is ID_NUMBER, not FINANCIAL: no text has a bank or card-number context.
`account_number` and `other_pii` are not OTHER: the source defines both as identifiers of a
person's record and every value has an identifier format. Doc.meta "labels" keeps the source
label of each span, in span order.

One span kind is added by this loader, not by the source: a name-like user-interface title
(meta label "ui_title_name") -> OTHER, so it is not scored either way. 50 conversations hold
one sentence such as "The display token 'Quorin Kestrelfen' is the literal title of a
synthetic layout preset" (5 fixed sentence forms, 10 conversations each). The source leaves
the quoted name without a span on purpose (a context test). The harness policy maps any
person's name to PERSON and does not look at context: in 25 of these conversations the
quoted title is the same full name as a gold `private_person` span of that conversation, and
the other 25 are half of the 50 conversations without spans. Left as ordinary text, these
names would charge every name-masking detector with over-masking and with a flagged clean
document in 25 of 50 clean documents. That would measure the source's convention, not the
detector. To score the source's context test instead, remove TITLE_NAME.

Known limits:
- Never annotated by the source: FINANCIAL, DATE_OF_BIRTH, USERNAME, IP_ADDRESS (must-mask)
  and ORG, LOCATION, AGE, OTHER (optional). A search of all 500 texts found no IP address and
  none of the words birth, born, bank, IBAN, password, passport, username. Outside the gold
  spans the 500 texts hold no digit run, no email, no link and no capitalised name other
  than the 50 user-interface titles above.
- The source's context test (name-like titles are not PII) is not scored: see above.
- All gold spans are in user messages; no assistant message repeats an annotated value.
- Synthetic and very regular: invented names, example.com/.org/.net domains, 202-555-01xx
  and 7700 900xxx phone numbers, a few fixed value formats. Scores here say little about
  real text. Only 500 documents exist, in one language.
"""

from __future__ import annotations

import random
import re
from typing import Any

import pyarrow.parquet as pq

from ..hub import hf_file
from ..types import Doc, Span

NAME = "pii_trace"
LICENSE = "MIT"
REPO = "perplexity-ai/PII-TRACE"
REVISION = "1c3eb67bbd43e8571b4433a9d3d76271f9970eb9"
FILE = "data/train.parquet"
SOURCE = f"https://huggingface.co/datasets/{REPO} @ {REVISION} ({FILE})"

LANG = "en"
ROLES = ("user", "assistant")  # order of the two messages inside one turn
SEPARATOR = "\n\n"

LABEL_MAP = {
    "private_person": "PERSON",
    "private_email": "EMAIL",
    "private_phone": "PHONE",
    "private_address": "ADDRESS",
    "account_number": "ID_NUMBER",
    "other_pii": "ID_NUMBER",
    "secret": "SECRET",
    "private_date": "DATE",
    "private_url": "URL",
}
# A person-like name quoted as a user-interface title; the source gives it no span (see docstring).
TITLE_NAME = re.compile(r"(?:title|token|specimen) '([A-Z][a-z]+ [A-Z][A-Za-z-]+)'")
TITLE_LABEL = "ui_title_name"


def _doc(row: dict[str, Any]) -> Doc:
    """One conversation as one text, with its spans moved to conversation offsets."""
    messages: dict[tuple[int, str], str] = {}
    for index, turn in enumerate(row["turns"]):
        if turn["turn"] != index:
            raise ValueError(f"{row['id']}: turn {turn['turn']} is at position {index}")
        for role in ROLES:
            messages[(index, role)] = turn[role]
    starts: dict[tuple[int, str], int] = {}
    at = 0
    for key, message in messages.items():
        starts[key] = at
        at += len(message) + len(SEPARATOR)

    labelled: list[tuple[Span, str]] = []
    for source in row["spans"]:
        key = (source["turn"], source["source"])
        value = messages[key][source["start"]:source["end"]]
        if value != source["text"] or value != value.strip():
            raise ValueError(f"{row['id']}: span {source} does not match the message text {value!r}")
        start = starts[key] + source["start"]
        labelled.append((Span(start, start + len(value), LABEL_MAP[source["label"]]), source["label"]))
    text = SEPARATOR.join(messages.values())
    labelled.extend((Span(*title.span(1), "OTHER"), TITLE_LABEL) for title in TITLE_NAME.finditer(text))
    labelled.sort()
    for (before, _), (after, _) in zip(labelled, labelled[1:]):
        if after.start < before.end:
            raise ValueError(f"{row['id']}: spans {before} and {after} overlap")

    return Doc(
        id=f"{NAME}-{LANG}-{row['id']}",
        source=NAME,
        lang=LANG,
        text=text,
        spans=[span for span, _ in labelled],
        meta={"labels": [label for _, label in labelled]},
    )


def build(per_lang: int, seed: int) -> list[Doc]:
    path = hf_file(REPO, REVISION, FILE, repo_type="dataset")
    rows = sorted(pq.read_table(path).to_pylist(), key=lambda row: row["id"])
    chosen = random.Random(seed).sample(rows, min(per_lang, len(rows)))
    return [_doc(row) for row in sorted(chosen, key=lambda row: row["id"])]
