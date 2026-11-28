"""Data format of the wide generator: the value sheet of one document, and how its labels reach the Doc.

The sheet builder (wide_sheets.py) writes sheets. The writer side (wide_write.py) reads a sheet, has Claude
Haiku 5.5 or Sonnet 5.5 write the text, and labels the text from the sheet. Both sides share only this module.

From a sheet to spans:
- A SheetValue is one value that code made (makers.make). The writer copies SheetValue.text character for
  character, or writes the placeholder of the value where SheetValue.insert is set and code puts the text
  there after writing.
- SheetValue.pieces are the labelled parts of the text, each with a class and an entity type. With match
  "every_occurrence", every place in the document where the text of a piece stands between boundaries
  becomes a span (a boundary: the neighbour character is not a letter or a digit, when the edge character
  of the piece is one). With match "placed_occurrence", only the pieces inside a copy of the whole
  SheetValue.text become spans.
- SheetValue.forms are other written forms of the same value that get the label of the first piece at every
  occurrence (a given name alone, a surname alone, initials with the surname, a login written with a
  doubled backslash).
- A SheetValue without pieces is a look-alike: a string of the same shape as a personal value that has no
  label (an order number, a build number, a public sample number). The writer copies it too.
- A Block is a part of the document that code rendered (a table, CSV rows, a JSON object, a form section).
  The writer writes the placeholder of the block and code puts the block there. The spans of a block are
  its pieces; a value of the block that the writer repeats in the text is matched by its SheetValue.
  Block.plain gives the places of its cells that are not personal data and no values of the sheet (PlainCell).

The Doc of an accepted document (types.Doc), in label space v2:
- spans: label = the name of a class of taxonomy.CLASSES (70 classes).
- meta["label_space"] = LABEL_SPACE.
- meta["span_types"]: the entity type id of each span, in the order of the sorted spans. Every span has one:
  a span of the sheet the type of its piece, a span of the annotator pass the type that the kind step gave it.
  The class of the span is the class of its entity type.
- meta["span_sources"]: where each span comes from, in the same order: SHEET_SOURCE for a value of the sheet
  and for a URL that code labels by rule, ANNOTATOR_SOURCE for a span of the annotator pass. A span of the
  pass never has a closed class: every value of a closed class is on the sheet.
- meta["annotated_classes"]: the annotated classes that are complete in this document (the annotator pass
  ran for them): the 27 annotated classes. A class that is not listed must not train as "O" on this document.
- meta["no_label"]: [start, end, kind] of each string without a label on purpose: a look-alike of the sheet (kind = its
  name) and a plain cell of a block (kind = "cell of the column <English header>"). No span overlaps one; wide_post moves
  the entries with the text.
- meta also holds country, document_type, domain, layout, writer and the variations of the sheet.
A document of label space v1 that got its v2 labels from wide_remap.py also has meta["relabel"]; only such a
document may hold a span without an entity type, or a span of the pass with a closed class.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path

LABEL_SPACE = "v2"
SHEET_SOURCE, ANNOTATOR_SOURCE = "sheet", "annotator"
SPAN_SOURCES = (SHEET_SOURCE, ANNOTATOR_SOURCE)  # the entries of meta["span_sources"]


def placeholder(key: str) -> str:
    """What the writer writes in place of an inserted value or a block: ⟦V3⟧, ⟦B1⟧."""
    return f"⟦{key}⟧"


@dataclass
class Piece:
    """text[start:end] of a SheetValue or a Block is a span of this class and entity type."""

    start: int
    end: int
    label_class: str
    entity_type: str


@dataclass
class SheetPerson:
    """A person of the document. Values name their person by the index in WideSheet.persons."""

    given: str
    family: str
    sex: str  # "F" or "M"
    birth: str  # ISO date
    role: str  # what the person is in this document, in English: "the patient", "the sender", "a colleague"


@dataclass
class SheetValue:
    key: str  # "V1", "V2", ...: unique in the sheet
    entity_type: str  # taxonomy id; for a look-alike, the entity type it looks like
    name: str  # what the value is, for the writer, in English ("French social security number")
    text: str
    pieces: list[Piece]  # empty: a look-alike with no label
    match: str  # "every_occurrence" or "placed_occurrence"
    format: str
    # The document must show this cue word or field label near the value: in the same line, field or sentence; in a table, a CSV
    # file or a file of fixed-width records also in the header above the column; in a dialogue (chat, transcript, subtitle)
    # also in the line before the value, which is the question that the value answers; in code and markup also in the line
    # directly above the value. A field label of the type in the language of the document counts as the cue.
    # wide_write.check_labels checks this for a type whose class shows only by its cue (EntityType.evidence "cue").
    cue: str = ""
    forms: list[str] = field(default_factory=list)
    insert: bool = False  # code puts the text at placeholder(key) after writing
    block: str | None = None  # key of the Block that holds this value
    person: int | None = None  # index in WideSheet.persons; None: no person (an organisation, a system)
    required: bool = True  # False: the writer may leave the value out (then the document is not rejected)


@dataclass
class PlainCell:
    """text[start:end] of a Block is a cell of a column that is not personal data (wide_sheets.PLAIN_COLUMNS: the number of a row, a
    quantity, a status, a code). It has no label and it is no value of the sheet."""

    start: int
    end: int
    column: str  # the English header of the column in wide_sheets.PLAIN_COLUMNS ("Status", "Qty"), in every language: the kind of the cell


@dataclass
class Block:
    key: str  # "B1", "B2", ...
    layout: str  # one of makers.FIELD_LAYOUTS or makers.CELL_LAYOUTS
    text: str
    pieces: list[Piece]
    # The cells of the block that code filled without a label (lead item C15), sorted by start; they overlap no piece and no other cell.
    # A cell covers the content as the block writes it (the escaped form, without quotes or padding), like a piece. An empty cell has
    # no entry. [] for a block without such a column, and on a sheet of a set that was built before the field existed.
    plain: list[PlainCell] = field(default_factory=list)


@dataclass
class WideSheet:
    id: str
    lang: str  # en, fr, es, de, it, pt
    country: str  # a key of taxonomy.COUNTRY_KEYS
    document_type: str  # id of a taxonomy.DocumentType
    writer: str  # the model that writes: claude-haiku-5-5 or claude-sonnet-5-5
    words: int  # length asked for, without blocks
    date: str  # ISO date of the document
    topic: str  # one line, in English: what this document is about
    persons: list[SheetPerson]
    values: list[SheetValue]
    blocks: list[Block] = field(default_factory=list)
    sheet_variations: list[str] = field(default_factory=list)  # ids of taxonomy.VARIATIONS of stage "sheet" that the values already show
    writer_variations: list[str] = field(default_factory=list)  # ids of stage "writer": instructions for the writer
    post_variations: list[str] = field(default_factory=list)  # ids of stage "post": code transforms after labelling
    # The pattern of every full date in digits of the sheet: a name of makers.DATE_STYLES ("DD/MM/YYYY"). The sheet builder always sets it;
    # "" only on a sheet of a set that was built before the key existed.
    date_style: str = ""
    # The language of the keys that the sheet shows (D18): "en" where its field labels are English keys or the tags of a fixed syntax,
    # else the language of the sheet (labels in words, keys of the document language). A key that the writer adds is to be of this
    # language. The sheet builder always sets it; "" only on a sheet of a set that was built before round 5.
    key_language: str = ""


def write_sheets(path: Path, sheets: Iterable[WideSheet]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as out:
        for sheet in sheets:
            out.write(json.dumps(asdict(sheet), ensure_ascii=False) + "\n")


def read_sheets(path: Path) -> Iterator[WideSheet]:
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            row["persons"] = [SheetPerson(**person) for person in row["persons"]]
            row["values"] = [SheetValue(**{**value, "pieces": [Piece(**piece) for piece in value["pieces"]]}) for value in row["values"]]
            row["blocks"] = [Block(**{**block, "pieces": [Piece(**piece) for piece in block["pieces"]], "plain": [PlainCell(**cell) for cell in block.get("plain", [])]})
                             for block in row["blocks"]]
            yield WideSheet(**row)
