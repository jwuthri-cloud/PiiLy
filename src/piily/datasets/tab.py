"""TAB, the Text Anonymization Benchmark: court judgments of the European Court of Human Rights.

Source   https://github.com/NorskRegnesentral/text-anonymization-benchmark (v1.0), file echr_test.json
         at commit 558e09e26d6b36f5f78440074e6a233946d98bd9. It is the official test split: 127 judgments,
         English only, real text with real names, 1,511 to 12,760 characters each. Documents are kept whole.
Licence  MIT, read in LICENSE.txt and in the "License" section of README.md of that commit
         (https://github.com/NorskRegnesentral/text-anonymization-benchmark/blob/558e09e26d6b36f5f78440074e6a233946d98bd9/LICENSE.txt).
         The README says it allows "both commercial and non-commercial use".

Each judgment has 1 to 10 annotators. A mention has an entity_type and character offsets. We ignore
identifier_type (DIRECT / QUASI / NO_MASK): it says whether a span helps to re-identify the applicant, and our
policy masks by kind of data, so the name of a judge is a PERSON like any other.

How annotators are combined
- Union of mentions: a span marked by any annotator is kept.
- Type of one exact span: PERSON when more than half of the annotators who marked it chose PERSON; otherwise
  the most common other type. A tie gives the OPTIONAL reading, so a doubtful vote never creates a miss.
- Overlapping spans with the same policy class (PERSON, or OPTIONAL) are joined into one span. A joined
  OPTIONAL span takes the label of its longest member.
- Two mentions are dropped as annotation errors: in 001-90200 one of three annotators has the article "A" at
  the start of two sentences as PERSON (the same entity as the co-accused "A").

Label mapping
- PERSON -> PERSON for the name words only. The guidelines put titles inside the mention ("Mr Gestur Jónsson")
  and annotators also used PERSON for roles ("prosecutor", "his wife"). Titles, ranks, roles and post-nominals
  ("QC", "LJ", "J") are not names: those words become OTHER spans, so masking them or not is neutral. A
  possessive ending ("Schieck’s") is left out of the span. The word lists below were made by reading every
  PERSON mention of this file.
- CODE -> OTHER. Of the 362 distinct CODE spans in this file, 290 (80%) are ECHR application numbers, 51 (14%)
  land-registry plot and plan numbers, 12 (3%) law, report and judgment citations, 3 are ECHR case numbers and
  6 are other things (a count, initials of co-accused, a house number). None is a phone, identity, passport or
  plate number.
- LOC -> LOCATION. The source uses LOC for countries and cities and also for street addresses, so the OPTIONAL
  label is chosen.
- DATETIME -> DATE. The source has no date-of-birth label ("born in 1947" is a DATETIME), so the OPTIONAL
  label is chosen.
- ORG -> ORG; DEM, QUANTITY, MISC -> OTHER.

Known limits
- PERSON is the only MUST_MASK label in the gold: the set measures person names only. Years of birth ("born
  in 1973") are DATE and any street address is LOCATION (see above), so a detector gets no credit and no
  penalty for them. A keyword search of the 127 texts found no phone number, e-mail address or identity number.
- An OPTIONAL span can contain a PERSON span (a case title that holds a surname); PERSON has priority.
- A name inside a span that the annotators' vote gave to ORG or MISC (a law firm named after its partners, a
  cited case) is OPTIONAL, not PERSON.
- Initials that the Court used to hide a name ("W.K.", "Sergeant H") are PERSON: 74 of the 1,074 PERSON
  spans are one or two characters long. A surname that names a cited case ("the Mellor case") is PERSON when
  an annotator marked it so.
- Three OPTIONAL spans end one letter before the end of a word, as in the source ("the 1967 Ac").
- One language (en), one domain (legal), 127 documents: wide confidence intervals.
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict

from .. import hub
from ..types import Doc, Span

NAME = "tab"
LICENSE = "MIT"
_COMMIT = "558e09e26d6b36f5f78440074e6a233946d98bd9"
SOURCE = f"github.com/NorskRegnesentral/text-anonymization-benchmark@{_COMMIT} (echr_test.json)"
_URL = f"https://raw.githubusercontent.com/NorskRegnesentral/text-anonymization-benchmark/{_COMMIT}/echr_test.json"
_SHA256 = "cd0f0f15f84a8739654c7cf30c6be8ce27b051ef73974d39d792a0cb8c846379"

_ENTITY_LABELS = {  # source entity_type -> policy label
    "PERSON": "PERSON", "CODE": "OTHER", "LOC": "LOCATION", "ORG": "ORG",
    "DEM": "OTHER", "DATETIME": "DATE", "QUANTITY": "OTHER", "MISC": "OTHER",
}
_NOT_A_NAME = "PERSON (not a name)"  # a title, rank or role word inside a PERSON mention
_LABELS = {**_ENTITY_LABELS, _NOT_A_NAME: "OTHER"}
# Capitalised words inside PERSON mentions of this file that are not names. "Regina" is the Crown in a case title.
_NOT_NAMES = frozenset({
    "Mr", "Mr.", "Mrs", "Ms", "Miss", "Dr", "Doctor", "Professor", "Sir", "Lord", "Judge", "Justice",
    "Captain", "Corporal", "Sergeant", "Detective", "Constable", "Advocate", "General", "Guard", "Commander",
    "Parliamentary", "Ombudsman", "Counsel", "Solicitor", "QC", "LJ", "JA", "Regina",
})
# Annotation errors, as (doc_id, start offset): the article "A" marked PERSON (see the module docstring).
_NOT_MENTIONS = frozenset({("001-90200", 7396), ("001-90200", 8397)})
_JUDGE_SUFFIX = frozenset({"J", "J."})  # "Tugendhat J"; but the "J" of "Captain J" is an initial
_PARTICLES = frozenset({"von", "of"})  # lower-case words that belong to a name: "Anna von Beispiel"
_WORD = re.compile(r"[^\W\d_](?:[\w.\-‑’']*[\w.])?")  # a letter, then letters, dots, hyphens, apostrophes
_POSSESSIVE = re.compile(r"[’']s$")

_Mention = tuple[int, int, str]  # start, end, source type


def _voted(row: dict) -> list[_Mention]:
    """One mention per distinct span, with the type the annotators voted for."""
    votes: dict[tuple[int, int], Counter[str]] = defaultdict(Counter)
    for annotation in row["annotations"].values():
        for mention in annotation["entity_mentions"]:
            start, end = mention["start_offset"], mention["end_offset"]
            found = row["text"][start:end]
            if found != mention["span_text"] or found != found.strip() or not found:
                raise ValueError(f"{row['doc_id']}: {start}:{end} is {found!r}, not {mention['span_text']!r}")
            if mention["entity_type"] not in _ENTITY_LABELS:
                raise ValueError(f"{row['doc_id']}: unknown entity_type {mention['entity_type']!r}")
            if (row["doc_id"], start) in _NOT_MENTIONS:
                continue
            votes[start, end][mention["entity_type"]] += 1
    mentions = []
    for (start, end), types in votes.items():
        if 2 * types["PERSON"] > types.total():
            mentions.append((start, end, "PERSON"))
        else:
            del types["PERSON"]
            mentions.append((start, end, min(types, key=lambda kind: (-types[kind], kind))))
    return mentions


def _joined(mentions: list[_Mention]) -> list[_Mention]:
    """Join overlapping mentions; the joined span keeps the type of its longest member."""
    joined: list[_Mention] = []
    longest = 0
    for start, end, kind in sorted(mentions):
        if joined and start < joined[-1][1]:
            last_start, last_end, last_kind = joined[-1]
            if end - start > longest:
                longest, last_kind = end - start, kind
            joined[-1] = (last_start, max(last_end, end), last_kind)
        else:
            joined.append((start, end, kind))
            longest = end - start
    return joined


def _name_parts(text: str, start: int, end: int) -> list[_Mention]:
    """Split a PERSON mention into runs of name words ("PERSON") and runs of other words."""
    matches = list(_WORD.finditer(text, start, end))
    if not matches:
        raise ValueError(f"PERSON mention without a word: {text[start:end]!r}")
    words = [_POSSESSIVE.sub("", match.group()) for match in matches]
    named = [word[0].isupper() and word not in _NOT_NAMES for word in words]
    last = len(words) - 1
    if last > 0 and words[last] in _JUDGE_SUFFIX and named[last - 1]:
        named[last] = False
    for at in range(1, last):
        if words[at] in _PARTICLES and named[at - 1] and named[at + 1]:
            named[at] = True
    parts: list[_Mention] = []
    for match, word, is_name in zip(matches, words, named, strict=True):
        kind = "PERSON" if is_name else _NOT_A_NAME
        word_end = match.start() + len(word) if is_name else match.end()
        if parts and parts[-1][2] == kind and not text[parts[-1][1]:match.start()].strip():
            parts[-1] = (parts[-1][0], word_end, kind)
        else:
            parts.append((match.start(), word_end, kind))
    return parts


def _doc(row: dict) -> Doc:
    text = row["text"]
    mentions = _voted(row)
    people = _joined([mention for mention in mentions if mention[2] == "PERSON"])
    parts = [part for start, end, _ in people for part in _name_parts(text, start, end)]
    names = [part for part in parts if part[2] == "PERSON"]
    optional = _joined([m for m in mentions if m[2] != "PERSON"] + [p for p in parts if p[2] != "PERSON"])
    final = sorted(names + optional)
    return Doc(
        id=f"{NAME}-en-{row['doc_id']}", source=NAME, lang="en", text=text,
        spans=[Span(start, end, _LABELS[kind]) for start, end, kind in final],
        meta={"labels": [kind for _, _, kind in final]},
    )


def build(per_lang: int, seed: int) -> list[Doc]:
    rows = json.loads(hub.url_file(_URL, _SHA256).read_text(encoding="utf-8"))
    if wrong := {row["dataset_type"] for row in rows} - {"test"}:
        raise ValueError(f"echr_test.json holds rows of other splits: {sorted(wrong)}")
    rows.sort(key=lambda row: row["doc_id"])
    chosen = random.Random(seed).sample(rows, min(per_lang, len(rows)))
    return [_doc(row) for row in chosen]
