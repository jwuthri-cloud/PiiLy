"""Write synthetic documents with Claude and label them from the value sheets.

    PYTHONPATH=src python -m piily.synth.write --profile test --name test_v0 --per-lang 250 --seed 20261124 \
        --writer claude-sonnet-5-5 --reviewer claude-sonnet-5-5
    PYTHONPATH=src python -m piily.synth.write --profile train --name train_v0 --per-lang 3000 --seed 7 \
        --writer claude-haiku-5-5 claude-sonnet-5-5 --writer-weights 0.6 0.4 \
        --reviewer claude-haiku-5-5 claude-sonnet-5-5

The two profiles use different value sources, document kinds and writer instructions, so
the test set stays a held-out style (see sheets.py and train_sheets.py).

Steps for each sheet: (1) the writer model writes a text that contains every sheet value
character for character; (2) code finds the values and makes the spans, and rejects the
text if a value is missing; (3) the reviewer model lists personal data that is in the
text but not on the sheet, and the text is rejected if any reviewer finds some. Accepted documents
therefore have complete, exact labels. Rejected ones are kept with the reason.

The train profile does more in step 2. An address may run over several lines, and where spans
overlap one is kept (without_overlaps). check_training_text then rejects a longer text without
line breaks, a one-line text with '\\n' written out, a text under half the requested length, and a text where a sheet value stands
unlabelled in another case or without its accents. Its reviewers also get the sheet's ordinary words.

Output in data/synth/<name>/: sheets.jsonl, generated.jsonl (every attempt, with every
reviewer report and what was decided about it), docs.jsonl (accepted documents,
piily.types.Doc), manifest.json. The run resumes where it stopped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import anthropic

from ..policy import MUST_MASK, check_doc
from ..types import Doc, Span
from . import sheets as test_sheets
from . import train_sheets
from .sheets import Item, Sheet

ROOT = Path(__file__).resolve().parents[3]
# Project rule: only Haiku and Sonnet generate data.
ALLOWED_MODELS = {"claude-haiku-5-5", "claude-sonnet-5-5"}
LANGUAGES = {"en": "English", "fr": "French", "es": "Spanish", "de": "German", "it": "Italian", "pt": "Portuguese"}
# The token counts of one call. The three input counts add up to the whole prompt.
USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")

WRITER_SYSTEM = """You write realistic test documents for a benchmark of privacy tools that find personal data in text. All people and values are fictional and are given to you. The benchmark is only correct if you follow the value rules exactly.

Value rules:
1. Use every value under MUST INCLUDE at least once, character for character: same letters, digits, spaces, punctuation and capitalisation. Never reformat, translate, abbreviate, split or correct a value.
2. After a person's full name has appeared, you may refer to that person again by the given name alone or the surname alone, spelled exactly as given.
3. Use the values under CONTEXT where they fit, also character for character.
4. Add no other personal data. No other named people (write "my manager", "the technician", "a colleague"), and no other e-mail addresses, phone numbers, postal addresses, dates of birth, user names, IP addresses, passwords or keys, and no other identity, account, card, customer or reference numbers.
5. You may add ordinary detail freely: products, prices, quantities, times of day, weekdays, job titles, well-known countries.

Writing rules:
- Write the whole text in the requested language, as a native writer from that country would, in the requested kind of document and tone.
- Make it read like a real document of that kind, with its usual layout. No placeholders, no notes about the task, no title that describes the task.
- If MUST INCLUDE is empty, the text contains no personal data at all."""

TRAIN_WRITER_SYSTEM = """You produce training documents for a tool that detects personal data in text. Everything is fictional. You receive a sheet of values and write one document around them. The labels are made by finding the sheet values in your text, so the value rules matter more than anything else.

Rules about values:
1. Every value under VALUES appears in the text at least once, exactly as written: every character, space, capital letter and punctuation mark. Do not reformat, translate, shorten or correct a value, even when the rest of the text is sloppy.
2. A person line gives the name as this document uses it, then other allowed forms. Use the first form at least once. Most documents name a person once or twice; use another listed form only where a real writer of this document would. Never list, explain or compare the forms and never give them their own fields or table rows. Use no form that is not listed.
3. Values under BACKGROUND are not personal data. Use them where they fit, exactly as written.
4. Words under ORDINARY WORDS appear in their everyday meaning (a thing, a month, a colour, an adjective), never as the name of a person. A word given with a capital letter stands at the start of a sentence, in a heading or in a product name. Use each word once and only where it fits.
5. Invent no other personal data: no further named people, e-mail addresses, phone numbers, birth dates, logins, IP addresses, passwords, keys, or identity, account, card or customer numbers. Refer to other people by their role in this situation.
6. Invent no other address either, not even of a shop, hotel or office: no street names, house numbers or postal codes except the given ones.
7. Invent everything else freely: products, prices, quantities, clock times, weekdays, job titles, well-known cities and countries.
8. Introduce a date of birth the way this kind of document does: sometimes with the full words, sometimes short ('geb.', 'né(e) le', 'n.', 'nato/a il', 'DOB', '*'), in brackets after the name, or as a table cell. Introduce every other date with its own words (hired on, issued on, died on) and never call it a birth date.
9. In a table, list or log each row is a different record from VALUES; values with the same record number go in the same row. Do not add rows that repeat part of a name. In e-mail headers write Name <address> only for a person whose e-mail address is under VALUES; write every other sender or receiver by name or role alone, with no address.
10. In letters, labels and signature blocks write a postal address on separate lines, split only at its commas; change nothing else.

Rules about the text:
- Write in the requested language as a native writer from the requested country.
- The Topic line gives the sector and the situation of the document. When the kind of document fixes the sector (a hospital summary, a school letter), keep only the situation. The document is written at the given date and time; use them where the document shows its own date or time.
- Match the kind of document closely, with its real layout: headers, field names, quoting marks, code, log or file syntax. In structured kinds, put each value in the field where it would really be.
- Use real line breaks as the document would have them: one field per line, one log line per line, one chat turn per line, a blank line between paragraphs. Never put a multi-line document on one line and never use " | " in place of a line break.
- Keep to the requested length; a long text must really be that long. A very small length means a very short text; then only VALUES must appear and BACKGROUND may be left out.
- Vary how values are introduced. Real texts often give a name or a number with no label in front of it.
- No placeholders and no remarks about the task.
- If VALUES is empty, the text contains no personal data at all."""

REVIEWER_SYSTEM = """You check documents for a privacy benchmark. You get a text and the list of values that are already labelled. Find personal data in the text that is NOT covered by that list.

Personal data here means: a name of a person (also a first name or surname alone), an e-mail address, a phone number, a postal street address, a date of birth, a user name or login, an IP or MAC address, a password or secret key, and any identity, tax, health, passport, licence, customer, account or card number.

Not personal data: company names, cities and countries, ordinary dates and times, prices, order or ticket references, product names, job titles, URLs of companies.

Return every such unlisted piece exactly as it is written in the text. If a listed person's given name or surname appears alone, that is covered. Return an empty list when nothing is missing."""

# Differences from REVIEWER_SYSTEM: technical strings are named as not personal, a listed name in another
# form is reported (the code checks whether it is labelled), and every unlisted address is reported.
TRAIN_REVIEWER_SYSTEM = """You check documents for a privacy benchmark. You get a text and the list of values that are already labelled. Find personal data in the text that is NOT covered by that list.

Personal data here means: a name of a person (also a first name or surname alone), an e-mail address, a phone number, a postal street address, a date of birth, a user name or login, an IP or MAC address, a password or secret key, and any identity, tax, health, passport, licence, customer, account or card number.

Not personal data: company names, cities and countries, ordinary dates and times, prices, order or ticket references, product names, job titles, URLs of companies.
Not personal data: row or record numbers in a table or SQL statement, names of service or system accounts (root, admin, svc_..., www-data, noreply, the account of a program in a connection string such as postgres://app:...@db), file names, job names, hashes, checksums, timestamps, version and build numbers.

Return every such unlisted piece exactly as it is written in the text. Also report a listed name of a person that appears alone or in another spelling or case; the code checks if it is labelled. Return an empty list when nothing is missing.

Also report any street address, house number with street name, or postal code that is not listed, even when it belongs to a business or a public place."""

TEXT_SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"], "additionalProperties": False}
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {"unlisted": {"type": "array", "items": {
        "type": "object", "properties": {"text": {"type": "string"}, "kind": {"type": "string"}},
        "required": ["text", "kind"], "additionalProperties": False}}},
    "required": ["unlisted"], "additionalProperties": False,
}


# A reviewer often reports a labelled name together with its title ("Dr. Rossi"); the title is not personal data.
TITLES = {"mr", "mrs", "ms", "miss", "mx", "dr", "prof", "sir", "m", "mme", "mlle", "me", "sr", "sra", "srta", "don", "doña", "d", "dña",
          "herr", "frau", "hr", "fr", "sig", "sigra", "dott", "dottssa", "avv", "ing", "senhor", "senhora", "dra", "eng", "exmo", "exma"}


class Rejected(Exception):
    """The generated text cannot be labelled reliably."""


def writer_prompt(sheet: Sheet) -> str:
    def lines(items) -> str:
        return "\n".join(f"- {item.kind}: {item.value}" for item in items) or "(none)"

    return (
        f"Language: {LANGUAGES[sheet.lang]} (country setting: {sheet.locale})\n"
        f"Kind of document: {sheet.genre}\n"
        f"Tone: {sheet.register}. Spelling: {sheet.noise}.\n"
        f"Length: about {sheet.words} words.\n\n"
        f"MUST INCLUDE\n{lines(sheet.items)}\n\nCONTEXT\n{lines(sheet.context)}"
    )


def train_writer_prompt(sheet: Sheet) -> str:
    def line(item: Item) -> str:
        forms = f" (other allowed forms: {'; '.join(item.parts)})" if item.parts else ""
        return f"- {item.kind}: {item.value}{forms}"

    values = "\n".join(line(item) for item in sheet.items) or "(none)"
    background = "\n".join(f"- {item.kind}: {item.value}" for item in sheet.context) or "(none)"
    ordinary = ", ".join(sheet.ordinary_words) or "(none)"
    structured = train_sheets.GENRE[sheet.genre].family == "structured"
    length = f"{train_sheets.lines_for(sheet.words)} lines" if structured else f"{sheet.words} words"
    return (
        f"Language: {LANGUAGES[sheet.lang]}. Country: {sheet.locale}.\n"
        f"Kind of document: {sheet.genre}\n"
        f"Topic: {sheet.topic}\n"
        f"Document date and time: {sheet.moment}\n"
        f"Tone: {sheet.register}. Spelling: {sheet.noise}.\n"
        f"Length: about {length}.\n\n"
        f"VALUES\n{values}\n\nBACKGROUND\n{background}\n\nORDINARY WORDS (everyday meaning only, never a name)\n{ordinary}"
    )


def reviewer_prompt(sheet: Sheet, text: str) -> str:
    listed = "\n".join(f"- {item.value}" for item in sheet.items + sheet.context) or "(none)"
    return f"LABELLED VALUES\n{listed}\n\nTEXT\n{text}"


def train_reviewer_prompt(sheet: Sheet, text: str) -> str:
    listed = "\n".join(f"- {item.value}" for item in sheet.items + sheet.context) or "(none)"
    ordinary = "\n".join(f"- {word}" for word in sheet.ordinary_words) or "(none)"
    return (
        f"LABELLED VALUES\n{listed}\n\n"
        f"NOT PERSONAL DATA, USED ON PURPOSE (report one only when it is clearly used as the name of a person)\n{ordinary}\n\n"
        f"TEXT\n{text}"
    )


@dataclass(frozen=True)
class Profile:
    writer_system: str
    writer_prompt: Callable[[Sheet], str]
    reviewer_system: str
    reviewer_prompt: Callable[[Sheet, str], str]
    train: bool  # the training rules: address over several lines, check_training_text, reviewer quotes also matched after folding


PROFILES = {
    "test": Profile(WRITER_SYSTEM, writer_prompt, REVIEWER_SYSTEM, reviewer_prompt, train=False),
    "train": Profile(TRAIN_WRITER_SYSTEM, train_writer_prompt, TRAIN_REVIEWER_SYSTEM, train_reviewer_prompt, train=True),
}

# Between the parts of a postal address: the comma of the sheet value, or a line break (the comma may stay at the line end).
ADDRESS_BREAK = r"(?:, |,?[ \t]*\r?\n[ \t]*)"


def find_spans(text: str, sheet: Sheet, address_lines: bool = False) -> list[Span]:
    """Label every occurrence of the sheet values. Raise Rejected if a must-include value is absent.

    A name of a person also matches in title case and in upper case, and in lower case when the sheet asks
    for a text without capital letters. With `address_lines`, a postal address may be split over several
    lines at its commas; the span then covers the whole address with the line breaks.
    """
    found: list[Span] = []
    lower_names = sheet.noise.startswith("no capital")

    def occurrences(value: str, label: str, any_capitals: bool = False) -> int:
        # A writer sometimes changes the capitals of a name ("traoré" -> "Traoré", "Diaz" -> "DIAZ"): still that person.
        forms = {value, value.title(), value.upper()} if any_capitals else {value}
        if any_capitals and lower_names:
            forms.add(value.lower())
        if address_lines and label == "ADDRESS":
            patterns = [ADDRESS_BREAK.join(re.escape(part) for part in form.split(", ")) for form in forms]
        else:
            patterns = [re.escape(form) for form in sorted(forms, key=len, reverse=True)]
        count = 0
        for match in re.finditer(rf"(?<!\w)(?:{'|'.join(patterns)})(?!\w)", text):
            inside_other = any(span.start <= match.start() and match.end() <= span.end for span in found)
            if not inside_other:
                found.append(Span(match.start(), match.end(), label))
                count += 1
        return count

    # longest values first, so a value inside a longer one (a user name inside an e-mail) is not labelled twice
    for item in sorted(sheet.items, key=lambda item: -len(item.value)):
        if occurrences(item.value, item.label, any_capitals=item.label == "PERSON") == 0:
            raise Rejected(f"value missing: {item.kind}")
    for item in sheet.items:
        for part in sorted(item.parts, key=len, reverse=True):  # "A. Diaz" before "Diaz"
            occurrences(part, item.label, any_capitals=True)
    for item in sorted(sheet.context, key=lambda item: -len(item.value)):
        occurrences(item.value, item.label)
    return sorted(found)


def without_overlaps(spans: list[Span]) -> list[Span]:
    """Keep one label per character: MUST_MASK spans win over OPTIONAL ones, then the longest span wins."""
    kept: list[Span] = []
    for span in sorted(spans, key=lambda span: (span.label not in MUST_MASK, span.start - span.end, span)):
        if all(span.end <= other.start or other.end <= span.start for other in kept):
            kept.append(span)
    return sorted(kept)


def check_no_overlap(doc: Doc) -> None:
    """Raise if two spans of a document share a character."""
    spans = sorted(doc.spans)
    for first, second in zip(spans, spans[1:], strict=False):
        if second.start < first.end:
            raise ValueError(f"{doc.source}/{doc.id}: spans {first} and {second} overlap")


def fold(text: str) -> tuple[str, list[int]]:
    """`text` in lower case, without accents and with single spaces, and the index in `text` of each character of the result."""
    chars: list[str] = []
    origin: list[int] = []
    for index, ch in enumerate(text):
        plain = " " if ch.isspace() else "".join(c for c in unicodedata.normalize("NFKD", ch.casefold()) if not unicodedata.combining(c))
        if plain == " " and chars and chars[-1] == " ":
            continue
        chars.extend(plain)
        origin.extend([index] * len(plain))
    return "".join(chars), origin


def unlabelled_variant(text: str, sheet: Sheet, spans: list[Span]) -> Item | None:
    """The first must-mask item with a value or name form (3+ characters) that stands in the text, in any case
    and with or without accents, where no span covers it. A form that is also one of the sheet's ordinary words is skipped."""
    folded, origin = fold(text)
    labelled = [False] * len(text)
    for span in spans:
        labelled[span.start:span.end] = [True] * (span.end - span.start)
    ordinary = {fold(word)[0] for word in sheet.ordinary_words}
    for item in sheet.items:
        for form in (item.value, *item.parts):
            needle = fold(form)[0]
            if len(form) < 3 or needle in ordinary:
                continue
            for match in re.finditer(rf"(?<!\w){re.escape(needle)}(?!\w)", folded):
                start, end = origin[match.start()], origin[match.end() - 1] + 1
                if any(not labelled[position] and not text[position].isspace() for position in range(start, end)):
                    return item
    return None


def long_text(text: str, family: str) -> bool:
    """True for a text that a real document of this family would spread over several lines."""
    words = len(text.split())
    return family == "structured" and words >= 40 or family == "prose" and words >= 120


def check_training_text(text: str, sheet: Sheet, spans: list[Span]) -> None:
    """Raise Rejected for a training text that is on one line although it is long or holds a written-out '\\n'
    (the two characters, which a writer sometimes puts in place of every line break), that is far too short,
    or that has a sheet value in an unlabelled form."""
    family = train_sheets.GENRE[sheet.genre].family
    if "\n" not in text and (long_text(text, family) or "\\n" in text):
        raise Rejected("no line breaks")
    if sheet.words >= 100:
        if family == "structured":  # asked for in lines, and table rows have few words
            got, wanted = sum(1 for line in text.splitlines() if line.strip()), train_sheets.lines_for(sheet.words)
        else:
            got, wanted = len(text.split()), sheet.words
        if got < 0.5 * wanted:
            raise Rejected("too short")
    variant = unlabelled_variant(text, sheet, spans)
    if variant:
        raise Rejected(f"unlabelled variant: {variant.kind}")


def judge(reported: str, text: str, spans: list[Span], folded: bool) -> str:
    """What a reviewer report is worth.

    'covered': every place where the reported string stands is labelled already, apart from titles.
    'unlisted': some of it has no label. 'quote not found': the string is not in the text; with `folded`
    it is searched again without case, accents and repeated white space before this is said.
    """
    places = [match.span() for match in re.finditer(re.escape(reported), text)]
    if not places and folded:
        folded_text, origin = fold(text)
        needle = fold(reported)[0].strip()
        if needle:
            places = [(origin[match.start()], origin[match.end() - 1] + 1) for match in re.finditer(re.escape(needle), folded_text)]
    if not places:
        return "quote not found"  # the reviewer did not quote the text; nothing to locate
    for start, end in places:
        rest = "".join(" " if any(span.start <= position < span.end for span in spans) else text[position] for position in range(start, end))
        if any(word.lower() not in TITLES for word in re.findall(r"\w+", rest)):
            return "unlisted"
    return "covered"


def call(client: anthropic.Anthropic, model: str, system: str, prompt: str, schema: dict, max_tokens: int) -> tuple[dict, dict]:
    """One model call with a JSON answer of this schema: (the answer, the token counts of USAGE_KEYS).

    The system prompt is marked for the prompt cache: it is the same for every document of a step, so only the first calls
    pay for it in full. input_tokens counts only the tokens that were not read from or written to the cache.

    The answer is the finished answer of the response (finished_answer; a stop at the token limit after the answer counts, because
    this call has no retry). A response without one rejects the sheet.
    Tried and dropped: thinking "between_tools" for Sonnet as reviewer. No thinking block came any more (16 of 16 calls), but
    Sonnet then reported plain dates as dates of birth (8 of 120 documents of a live run; 0 of 9 calls with the default thinking).
    """
    response = client.messages.create(
        model=model, max_tokens=max_tokens, system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
    )
    text = finished_answer(response, cut_after_answer=True)
    if text is None:
        # No fallback model on purpose: a cut-off answer is recorded and the sheet is rejected.
        raise Rejected(f"stop_reason {response.stop_reason}")
    return json.loads(text), {key: getattr(response.usage, key) or 0 for key in USAGE_KEYS}


def finished_answer(response: anthropic.types.Message, cut_after_answer: bool = False) -> str | None:
    """The text of the finished answer of a response; None when the response stopped at the token limit.

    The answer is the first text block. Sonnet 5.5 sometimes opens a thinking block after its finished answer and writes it up
    to the token limit (2 of 120 reviews of wide_smoke3; a limit of 16,000 tokens was filled too). With `cut_after_answer` such a
    response counts as finished and its answer is returned: call() asks for this, because the writer and the reviewer have one
    call and no retry. Without it every stop at the limit gives None, also with a text block before the cut: the annotator and
    the kind call ask once more (final step, item 3: pilot 5b accepted 3 documents after such a response, and no log could show
    that the text block was whole). Raise Rejected for every other response that does not end by itself (a refusal).
    Every caller of messages.create that asks for a JSON answer reads the response through this function.
    """
    kinds = [block.type for block in response.content]
    after_answer = cut_after_answer and response.stop_reason == "max_tokens" and "text" in kinds[:-1] and kinds[-1] == "thinking"
    if response.stop_reason == "end_turn" or after_answer:
        return next(block.text for block in response.content if block.type == "text")
    if response.stop_reason == "max_tokens":
        return None
    raise Rejected(f"stop_reason {response.stop_reason}")


def generate(client: anthropic.Anthropic, sheet: Sheet, profile: Profile, reviewers: list[str]) -> dict:
    row = {"id": sheet.id, "writer": sheet.writer, "reviewers": reviewers, "status": "accepted", "reason": None, "text": None, "spans": [], "usage": [], "reviews": []}
    try:
        written, usage = call(client, sheet.writer, profile.writer_system, profile.writer_prompt(sheet), TEXT_SCHEMA, max_tokens=max(8000, 10 * sheet.words))
        row["text"], row["usage"] = written["text"], [usage]
        spans = find_spans(row["text"], sheet, address_lines=profile.train)
        if profile.train:
            spans = without_overlaps(spans)
        row["spans"] = [asdict(span) for span in spans]
        if profile.train:
            check_training_text(row["text"], sheet, spans)
        for reviewer in reviewers:
            review, usage = call(client, reviewer, profile.reviewer_system, profile.reviewer_prompt(sheet, row["text"]), REVIEW_SCHEMA, max_tokens=3000)
            row["usage"].append(usage)
            reports = [{**entry, "decision": judge(entry["text"], row["text"], spans, folded=profile.train)} for entry in review["unlisted"]]
            row["reviews"].append({"reviewer": reviewer, "reports": reports})
            unlisted = [{"text": entry["text"], "kind": entry["kind"]} for entry in reports if entry["decision"] == "unlisted"]
            if unlisted:
                row["unlisted"], row["flagged_by"] = unlisted, reviewer
                raise Rejected(f"unlisted personal data: {unlisted[0]['kind']}")
    except Rejected as problem:
        row["status"], row["reason"] = "rejected", str(problem)
    return row


def train_audit(rows: list[dict], by_id: dict[str, Sheet]) -> dict:
    """Manifest fields of a training run that show where the filters cut: rejections by sheet property, the fate
    of the reviewer reports, and the share of longer texts that each writer put on one line."""
    def rejections(key: Callable[[dict], str]) -> dict[str, dict]:
        groups: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            groups[key(row)].append(row)
        return {name: {
            "attempts": len(group), "rejected": sum(row["status"] == "rejected" for row in group),
            "rate": round(sum(row["status"] == "rejected" for row in group) / len(group), 3),
            "reasons": dict(Counter(row["reason"].split(":")[0] for row in group if row["status"] == "rejected")),
        } for name, group in sorted(groups.items())}

    one_line: dict[str, dict] = {}
    for writer in sorted({row["writer"] for row in rows}):
        long_texts = [row["text"] for row in rows if row["writer"] == writer and row["text"] and long_text(row["text"], train_sheets.GENRE[by_id[row["id"]].genre].family)]
        without = sum("\n" not in text for text in long_texts)
        one_line[writer] = {"long_texts": len(long_texts), "without_line_break": without, "rate": round(without / len(long_texts), 3) if long_texts else None}
    return {
        "rejections_by": {
            "language": rejections(lambda row: by_id[row["id"]].lang),
            "kind_of_document": rejections(lambda row: by_id[row["id"]].genre),
            "writer": rejections(lambda row: row["writer"]),
            "ordinary_words": rejections(lambda row: "with" if by_id[row["id"]].ordinary_words else "without"),
            "record_set": rejections(lambda row: "yes" if by_id[row["id"]].record_set else "no"),
        },
        "rejected_by_reported_kind": dict(Counter(row["reason"].split(": ", 1)[1] for row in rows if row["status"] == "rejected" and row["reason"].startswith("unlisted personal data"))),
        "reviewer_reports": dict(Counter(report["decision"] for row in rows for review in row["reviews"] for report in review["reports"])),
        "long_texts_without_line_break": one_line,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True)
    parser.add_argument("--per-lang", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--profile", required=True, choices=sorted(PROFILES))
    parser.add_argument("--writer", required=True, nargs="+", choices=sorted(ALLOWED_MODELS))
    parser.add_argument("--writer-weights", type=float, nargs="+")
    parser.add_argument("--reviewer", required=True, nargs="+", choices=sorted(ALLOWED_MODELS), help="each reviewer checks every text; one flag rejects it")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    out = ROOT / "data" / "synth" / args.name
    out.mkdir(parents=True, exist_ok=True)
    weights = args.writer_weights or [1.0] * len(args.writer)
    if len(weights) != len(args.writer):
        raise SystemExit("--writer-weights needs one weight per --writer")
    if args.profile == "test":
        if len(args.writer) != 1:
            raise SystemExit("the test profile takes exactly one writer")
        sheets = test_sheets.build_sheets(args.name, args.per_lang, args.seed)
        for sheet in sheets:
            sheet.writer = args.writer[0]
    else:
        sheets = train_sheets.build_sheets(args.name, args.per_lang, args.seed, args.writer, weights)
    (out / "sheets.jsonl").write_text("".join(json.dumps(sheet.to_json(), ensure_ascii=False) + "\n" for sheet in sheets))

    generated_path = out / "generated.jsonl"
    done = {json.loads(line)["id"] for line in generated_path.open()} if generated_path.exists() else set()
    todo = [sheet for sheet in sheets if sheet.id not in done]
    print(f"{len(sheets)} sheets, {len(done)} already generated, {len(todo)} to do")

    profile = PROFILES[args.profile]
    client = anthropic.Anthropic(max_retries=6)
    with generated_path.open("a", encoding="utf-8") as log, ThreadPoolExecutor(args.workers) as pool:
        for count, row in enumerate(pool.map(lambda sheet: generate(client, sheet, profile, args.reviewer), todo), 1):
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
            log.flush()
            if count % 50 == 0:
                print(f"{count}/{len(todo)}", flush=True)

    by_id = {sheet.id: sheet for sheet in sheets}
    rows = [json.loads(line) for line in generated_path.open()]
    docs = []
    for row in rows:
        if row["status"] == "accepted" and row["id"] in by_id:
            sheet = by_id[row["id"]]
            doc = Doc(id=row["id"], source=args.name, lang=sheet.lang, text=row["text"], spans=[Span(**span) for span in row["spans"]],
                      meta={"genre": sheet.genre, "locale": sheet.locale, "writer": row["writer"]})
            check_doc(doc)
            if profile.train:
                check_no_overlap(doc)
            docs.append(doc)
    (out / "docs.jsonl").write_text("".join(json.dumps(asdict(doc), ensure_ascii=False) + "\n" for doc in docs))
    manifest = {
        "name": args.name, "profile": args.profile, "seed": args.seed, "per_lang": args.per_lang,
        "writers": dict(Counter(row["writer"] for row in rows)), "reviewer": args.reviewer,
        "prompt_sha256": hashlib.sha256((profile.writer_system + profile.reviewer_system).encode()).hexdigest(),
        "attempts": len(rows), "accepted": len(docs),
        "rejected_by_reason": dict(Counter(row["reason"].split(":")[0] for row in rows if row["status"] == "rejected")),
        "accepted_by_lang": dict(Counter(doc.lang for doc in docs)),
        "spans_by_label": dict(Counter(span.label for doc in docs for span in doc.spans)),
        "docs_without_pii": sum(1 for doc in docs if not any(span.label in MUST_MASK for span in doc.spans)),
        # the whole prompts; a row from before the prompt cache has no cache counts
        "input_tokens": sum(u.get(key, 0) for row in rows for u in row["usage"] for key in USAGE_KEYS[:3]),
        "output_tokens": sum(u["output_tokens"] for row in rows for u in row["usage"]),
    }
    if profile.train:
        manifest.update(train_audit([row for row in rows if row["id"] in by_id], by_id))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
