"""Blocks of the wide generator: tables, CSV rows, JSON, YAML, XML, fixed-width records, payloads and form sections that code writes.

In a table, a CSV export, a JSON object or an API payload a value stands in a cell or under a key, apart from
its label. A language model does not copy 8 to 40 values into such a structure exactly, and code cannot find a
one-letter cell ("F" under "Sex") by search. So code renders these parts and the writer writes only the
placeholder of the block (wide_types.Block).

    style = draw(rng, layout, records, lang)   # the form of the block: a small frozen dataclass, drawn at random
    text, pieces = write(style, records)       # the block and its labelled pieces
    text, pieces = render(rng, layout, records, lang)   # both steps

records is a list of rows (a block of several persons has one row per person) and a row is a list of Field.

Rules:
- The content of a cell is Made.value. The carrier of a placed value is not used: the label of the field
  (Made.cue, in the language of the document) is the column header, the key or the label of the line.
- A piece covers the value as the block writes it. Where the format escapes a character (a JSON string with a
  quote, URL-encoding, an XML entity), the piece covers the escaped form. A piece has no white space at its
  ends and no line break inside; the pieces are sorted and disjoint.
- A style that shows no label (CSV without a header row, a positional HL7 segment) is drawn only when every
  labelled value has evidence "shape": a cue type without its cue has no label (taxonomy.py).
- A value with a line break (an address block, the lines of a key) fits only the styles that can hold one
  (a quoted CSV cell, a JSON, YAML or TOML string, XML, URL-encoding, vCard). draw() raises when the layout has none.
- A block adds no personal value of its own: no name, date, number, URL or host name beyond the records.
- A block is a part of a file that the writer writes around it (wide_write.py tells the writer how the block stands in
  the file). So a block never holds what a file has once: an XML block is one element without the XML declaration,
  and the writer puts it inside the root element of the file.
- Keys: the label as it is, or the label in snake_case, camelCase, PascalCase, kebab-case or UPPER_CASE. Never
  the entity type id of the taxonomy: such a key names the class and stands in no real file. An English key in
  a document of another language comes from the label of the maker (the label lists hold export keys).
- A block fits the file around it (pilot 2: 35 of 120 read documents had a block that did not). It brings no
  container of its own: no key over the record ("record", "ficha"), no group of fields ("details"), no section
  for one record, no "Field | Value" header, no brackets around the values. The writer names the key or the
  element that holds the block. An XML block is still one element (a part of a file must parse alone); the writer
  side takes that outer element away when it puts the block into the element of the writer (wide_write.in_file).
  Only a list of several records names its rows.
- One language for the keys and the words of a block (lead decision D18). The words that a block adds itself (the name of
  a row in a list, a section name, the path of a request) are English in a block whose labels are English keys of the
  label lists of the makers, else words of the language of the document (_words_language).
- The fields of a record keep the order of the sheet (lead decision D22: the sheet builder orders them as a real form does,
  with the name first). A block never moves a field.
- A table holds one row per record and never one record as rows of label and value (lead decision D23: a "Field | Value" box
  in place of the rows was a tell of pilot 3). One record on a table layout is no table: it is written as the field lines
  at the head of the document (is_head), and the writer writes the table of the document (wide_write.block_form).
- A value of several lines that the format writes in one string with an escape for the line break (a key in a JSON or YAML
  string) is one piece: the pieces of its lines are joined (_cell).
- An XML file of a fixed syntax (an ISO 20022 payment file, a UBL invoice; lead decision D23) keeps its tags: draw(..., elements=)
  gives the element names of one record and of the list, the label of each field is the path of its element inside the record
  ("Dbtr/PstlAdr/TwnNm"), and the block writes every name as it stands (Xml with the keys "label").
"""

from __future__ import annotations

import functools
import json
import random
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import accumulate
from urllib.parse import quote
from xml.sax.saxutils import escape as xml_escape

from . import makers, taxonomy
from .makers import Made
from .makers.common import ENGLISH, field_labels, key_language, latin
from .wide_types import Piece


@dataclass(frozen=True)
class Field:
    """One cell or field of a record."""

    label: str  # the field label in the language of the document (Made.cue): the header, the key or the label of the line
    value: Made | str  # a str: a cell with no label class (a look-alike, a quantity, a status); "": an empty cell
    entity_type: str = ""  # taxonomy id of a Made

    @property
    def text(self) -> str:
        return self.value if isinstance(self.value, str) else self.value.value

    @property
    def parts(self) -> tuple[makers.Part, ...]:
        """The labelled pieces, with offsets in self.text."""
        if isinstance(self.value, str):
            return ()
        start = self.value.start
        return tuple(makers.Part(part.start - start, part.end - start, part.label_class, part.entity_type) for part in makers.pieces(self.entity_type, self.value))


@dataclass(frozen=True)
class _Cell:
    """A value as the block writes it, with its pieces (offsets in text)."""

    text: str
    pieces: tuple[Piece, ...] = ()


Item = str | _Cell
Line = list[Item]
Escape = Callable[[str], str]  # one character of a value -> how the format writes it


def _cell(field: Field | str, escape: Escape = str) -> _Cell:
    """The written form of a field (or of a plain string) and where its pieces stand in it."""
    if isinstance(field, str):
        return _Cell("".join(map(escape, field)))
    written = [escape(char) for char in field.text]
    offsets = list(accumulate(map(len, written), initial=0))
    text = "".join(written)
    pieces: list[Piece] = []
    part_end = 0
    for part in field.parts:
        piece = Piece(offsets[part.start], offsets[part.end], part.label_class, part.entity_type)
        last = pieces[-1] if pieces else None
        between = field.text[part_end:part.start]  # what the value holds between this part and the part before it
        # The parts of a value of several lines (a key block) stand in one string when the format writes the line break as an escape
        # ("\\n", "&#10;", "%0A"): they are one span. Three documents of pilot 3 had one span per line and the escapes between them unlabelled.
        one_string = (last is not None and (last.label_class, last.entity_type) == (piece.label_class, piece.entity_type)
                      and bool(between) and not between.strip("\r\n") and "\n" not in text[last.end:piece.start])
        if one_string:
            pieces[-1] = Piece(last.start, piece.end, piece.label_class, piece.entity_type)
        else:
            pieces.append(piece)
        part_end = part.end
    return _Cell(text, tuple(pieces))


def _table(mapping: dict[str, str]) -> Escape:
    return lambda char: mapping.get(char, char)


def _json_escape(ascii_only: bool, slashes: bool = False) -> Escape:
    return lambda char: "\\/" if slashes and char == "/" else json.dumps(char, ensure_ascii=ascii_only)[1:-1]


def _utf16_escape(char: str) -> str:
    """A character that is not ASCII as \\uXXXX (Java properties)."""
    if char.isascii():
        return char
    units = char.encode("utf-16-be")
    return "".join(f"\\u{units[index] << 8 | units[index + 1]:04X}" for index in range(0, len(units), 2))


_CSV_QUOTED = _table({'"': '""'})
_MARKDOWN = _table({"|": "\\|", "\\": "\\\\"})
_HL7 = _table({"|": "\\F\\", "^": "\\S\\", "&": "\\T\\", "~": "\\R\\", "\\": "\\E\\"})
_VCARD = _table({"\\": "\\\\", ",": "\\,", ";": "\\;", "\n": "\\n"})
_BACKSLASH = _table({"\\": "\\\\", '"': '\\"'})
_YAML_SINGLE = _table({"'": "''"})
_NUMBER = re.compile(r"-?(0|[1-9]\d{0,14})")
# A YAML scalar that needs no quotes in a block mapping.
_YAML_PLAIN = re.compile(r"(?!(?:null|true|false|yes|no|on|off|~)$)[^\s\-?:,\[\]{}#&*!|>'\"%@`=](?:(?!: | #)[^\n\t])*(?<!:)", re.IGNORECASE)
_ENV_BARE = re.compile(r"[^\s\"'#$\\`]+")

KEY_CASES = ("label", "snake", "camel", "pascal", "kebab", "upper")
_JOINERS = {"label": " ", "snake": "_", "kebab": "-", "upper": "_", "camel": "", "pascal": ""}


def _cased(words: Sequence[str], case: str) -> str:
    """Lower-case words as one key of this case."""
    if case in ("camel", "pascal"):
        return "".join(word if case == "camel" and not index else word.capitalize() for index, word in enumerate(words))
    key = _JOINERS[case].join(words)
    return key.upper() if case == "upper" else key.capitalize() if case == "label" else key


# a camel-case key can hold a word of one letter (partidoODepartamento, eMail)
_CAMEL_KEY, _SNAKE_KEY, _ONE_WORD_KEY = re.compile(r"[a-z][a-z0-9]*(?:[A-Z][a-z0-9]*)+"), re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)+"), re.compile(r"[a-z][a-z0-9]*")
KEY_CASE_DRAWS = 20  # draws of the styles of a layout, to find one that writes keys in the case of the labels


def _label_words(label: str) -> list[str]:
    """The lower-case words of a label. A camel-case key gives its words (fullName: full, name), not one word."""
    if _CAMEL_KEY.fullmatch(label):
        return [word.lower() for word in re.findall(r"[a-z][a-z0-9]*|[A-Z][a-z0-9]*", label)]
    return re.findall(r"[a-z0-9]+", latin(label).lower())


def _key_case(records: Sequence[Sequence[Field]]) -> str | None:
    """The case in which the labels of the records are keys already: "camel" or "snake" (the label style of the sheet). None for labels in
    words and for labels in more than one case. A key of one lower-case word fits both cases."""
    labels = [field.label for row in records for field in row]
    for case, shape in (("camel", _CAMEL_KEY), ("snake", _SNAKE_KEY)):
        if all(shape.fullmatch(label) or _ONE_WORD_KEY.fullmatch(label) for label in labels) and any(shape.fullmatch(label) for label in labels):
            return case
    return None


def _key(field: Field, case: str) -> str:
    """The key of a field: its label as it is, or the words of its label in a case. Only a label without a letter or a digit gives the words of
    the entity type id: an id of the taxonomy as a key ("date_of_birth_written") would tell a model the class, and no real file has such keys."""
    if case == "label":
        return field.label
    of_label = _label_words(field.label)
    of_type = [word for word in field.entity_type.split("_") if word]
    words = of_label or of_type
    if not words:
        raise ValueError(f"the label {field.label!r} gives no key and the field has no entity type")
    return _cased(words, case)


def _keys(row: Sequence[Field], case: str, more: Sequence[str] = ()) -> list[str]:
    """One key per field (then the keys of `more`), all different: the second 'tel' becomes 'tel_2'."""
    seen: Counter[str] = Counter()
    keys = []
    for key in [_key(field, case) for field in row] + list(more):
        seen[key] += 1
        keys.append(key if seen[key] == 1 else f"{key}{_JOINERS[case]}{seen[key]}")
    if len(set(keys)) != len(keys):
        raise ValueError(f"the labels of a record give the same key twice: {keys}")
    return keys


def _columns(rows: Sequence[Sequence[Field]]) -> tuple[list[str], list[list[Field | str]]]:
    """The column headers of a table and one cell per column for each row. A row without a column gets an empty cell."""
    columns: dict[tuple[str, int], None] = {}
    keyed = []
    for row in rows:
        seen: Counter[str] = Counter()
        by_column = {}
        for field in row:
            by_column[field.label, seen[field.label]] = field
            seen[field.label] += 1
        columns.update(dict.fromkeys(by_column))
        keyed.append(by_column)
    return [label for label, _ in columns], [[by_column.get(column, "") for column in columns] for by_column in keyed]


def _padded(cell: _Cell, width: int, right: bool = False) -> Line:
    space = " " * (width - len(cell.text))
    return [space, cell] if right else [cell, space]


def _joined(parts: Sequence[Line], separator: str) -> Line:
    line: Line = []
    for index, part in enumerate(parts):
        line += ([separator] if index else []) + part
    return line


def _shape_only(rows: Sequence[Sequence[Field]]) -> bool:
    """True if every labelled value shows its class by its shape and no cell is plain text: the block may leave the labels out. A column
    that is not personal data (a quantity, a status, a code) says nothing without its header: in the dry run of round 4 a driver log was
    a table of the bare columns "7.5 | 10 | 2026-05-06T03:38:35.673Z"."""
    if any(isinstance(field.value, str) and field.value for row in rows for field in row):
        return False
    return all(taxonomy.ENTITY[part.entity_type].evidence == "shape" for row in rows for field in row for part in field.parts)


class _Style:
    """What every style offers: lines(rows) writes the block, fits(rows) tells if the rows can stand in it."""

    multiline = False  # a value with a line break can stand in this style

    def labelled(self) -> bool:
        """True if the block shows the label of every value (a header, a key, a field name)."""
        return True

    def fits(self, rows: Sequence[Sequence[Field]]) -> bool:
        return (self.multiline or not any("\n" in field.text for row in rows for field in row)) and (self.labelled() or _shape_only(rows))

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        raise NotImplementedError


# ---- rows and columns ----


@dataclass(frozen=True)
class Delimited(_Style):
    """CSV and TSV rows."""

    delimiter: str  # ",", ";", a tab or "|"
    quote_all: bool  # every cell in double quotes; else only a cell with the delimiter, a quote or a line break
    header: bool  # the first row holds the labels

    multiline = True

    def labelled(self) -> bool:
        return self.header

    def _row(self, cells: Sequence[Field | str]) -> Line:
        parts = []
        for cell in cells:
            text = cell if isinstance(cell, str) else cell.text
            alone = not text and len(cells) == 1  # an empty line is not a row
            quoted = self.quote_all or alone or any(char in text for char in (self.delimiter, '"', "\n"))
            parts.append(['"', _cell(cell, _CSV_QUOTED), '"'] if quoted else [_cell(cell)])
        return _joined(parts, self.delimiter)

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        labels, grid = _columns(rows)
        return [self._row(row) for row in ([labels] if self.header else []) + grid]


def _grid(rows: Sequence[Sequence[Field]], header: bool, escape: Escape = str) -> list[list[_Cell]]:
    """The cells of a table, the header row first: one row per record."""
    labels, grid = _columns(rows)
    return [[_cell(cell, escape) for cell in row] for row in ([labels] if header else []) + grid]


@dataclass(frozen=True)
class Table(_Style):
    """Markdown tables and tables drawn with characters."""

    kind: str  # "markdown": | a | b | over a |---| line; "rule": a | b over a ---+--- line; "grid": a box around every cell
    aligned: bool  # markdown: the cells of a column are padded to one width (rule and grid are always padded)
    edges: bool  # markdown: a "|" at both ends of each line
    unicode: bool  # rule and grid: box-drawing characters in place of "|", "-" and "+"
    header: bool  # a header row; a markdown table always has one (its syntax needs the row, and no tool writes a row of empty cells there)

    def labelled(self) -> bool:
        return self.header

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        if self.kind == "markdown":
            if not self.header:
                raise ValueError("a markdown table needs its header row")
            return self._markdown(rows)
        table = _grid(rows, self.header)
        widths = [max(len(row[column].text) for row in table) for column in range(len(table[0]))]
        bar, dash = ("│", "─") if self.unicode else ("|", "-")
        body = [_joined([_padded(cell, width) for cell, width in zip(row, widths)], f" {bar} ") for row in table]
        if self.kind == "rule":
            rule = ("┼" if self.unicode else "+").join(dash * (width + 2) for width in widths)
            return [[" ", *line] for line in body[:1]] + ([[rule]] if self.header else []) + [[" ", *line] for line in body[1:]]
        top, middle, bottom = ("┌┬┐", "├┼┤", "└┴┘") if self.unicode else ("+++", "+++", "+++")
        border = [[left + cross.join(dash * (width + 2) for width in widths) + right] for left, cross, right in (top, middle, bottom)]
        framed = [[f"{bar} ", *line, f" {bar}"] for line in body]
        return [border[0], *framed[:1], *([border[1]] if self.header else []), *framed[1:], border[2]]

    def _markdown(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        table = _grid(rows, True, _MARKDOWN)
        widths = [max(3, *(len(row[column].text) for row in table)) if self.aligned else 3 for column in range(len(table[0]))]
        left, right = ("| ", " |") if self.edges else ("", "")
        lines = [[left, *_joined([_padded(cell, width) if self.aligned else [cell] for cell, width in zip(row, widths)], " | "), right] for row in table]
        return [lines[0], [left + " | ".join("-" * width for width in widths) + right], *lines[1:]]


@dataclass(frozen=True)
class FixedWidth(_Style):
    """Records in columns of a fixed width, with spaces as padding."""

    gutter: int  # spaces between two columns
    slack: int  # spaces that a column is wider than its longest cell (gutter + slack is 1 or more: two values never touch)
    ruler: str  # "": none; "dashes": a line of dashes under the header; "scale": a column scale ....+....1 above the records
    header: bool
    right_numbers: bool  # a column of numbers is aligned to the right

    def labelled(self) -> bool:
        return self.header

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        table = _grid(rows, self.header)
        body = table[1:] if self.header else table
        columns = range(len(table[0]))
        widths = [max(len(row[column].text) for row in table) + self.slack for column in columns]
        right = [self.right_numbers and all(not row[column].text or row[column].text[-1].isdigit() for row in body) for column in columns]
        gap = " " * self.gutter
        lines = [_joined([_padded(row[column], widths[column], right[column]) for column in columns], gap) for row in table]
        if self.ruler == "dashes":
            lines.insert(1 if self.header else 0, [gap.join("-" * width for width in widths)])
        if self.ruler == "scale":
            length = sum(widths) + self.gutter * (len(widths) - 1)
            lines.insert(0, ["".join(f"....+....{ten % 10}" for ten in range(1, length // 10 + 2))[:length]])
        return lines


# ---- trees: JSON, YAML, XML ----

Node = Field | dict | list  # a dict maps keys to nodes; a list holds the records


@dataclass(frozen=True)
class _Tree(_Style):
    """Records as nested objects."""

    keys: str  # one of KEY_CASES
    numbered: bool  # several records: an object with the row numbers as keys (XML: a number attribute) in place of a plain list

    multiline = True

    def record(self, row: Sequence[Field]) -> dict[str, Field]:
        """The fields of one record under their keys, all at one level: the block has no group of its own."""
        return dict(zip(_keys(row, self.keys), row))

    def top(self, rows: Sequence[Sequence[Field]]) -> dict | list:
        """The record, or the records as a list or under their row numbers. No key over it: the writer names the key that holds the block."""
        records = [self.record(row) for row in rows]
        return records[0] if len(records) == 1 else {str(number): record for number, record in enumerate(records, 1)} if self.numbered else records


@dataclass(frozen=True)
class Json(_Tree):
    indent: str | None  # None: one line; else the indentation of one level
    compact: bool  # one line without spaces after "," and ":"
    ascii_only: bool  # characters that are not ASCII as \uXXXX
    slashes: bool  # "/" as "\/"
    numbers: bool  # a value that is a whole number without a leading zero stands without quotes
    null: str  # an empty value: 'null' or '""'
    lines_of_records: bool  # JSON Lines: one record per line

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        if not self.lines_of_records:
            return self._node([[]], self.top(rows), 0, self.indent)
        return [self._node([[]], self.record(row), 0, None)[0] for row in rows]

    def _node(self, out: list[Line], node: Node, depth: int, indent: str | None) -> list[Line]:
        escape = _json_escape(self.ascii_only, self.slashes)
        if isinstance(node, Field):
            bare = self.numbers and _NUMBER.fullmatch(node.text)
            out[-1] += [self.null] if not node.text else [_cell(node)] if bare else ['"', _cell(node, escape), '"']
            return out
        children = list(node.items()) if isinstance(node, dict) else [(None, child) for child in node]
        out[-1].append("{" if isinstance(node, dict) else "[")
        for index, (key, child) in enumerate(children):
            if index:
                out[-1].append("," if self.compact or indent is not None else ", ")
            if indent is not None:
                out.append([indent * (depth + 1)])
            if key is not None:
                out[-1] += ['"', _cell(key, escape), '"', ":" if self.compact else ": "]
            self._node(out, child, depth + 1, indent)
        if indent is not None:
            out.append([indent * depth])
        out[-1].append("}" if isinstance(node, dict) else "]")
        return out


@dataclass(frozen=True)
class Yaml(_Tree):
    indent: str  # the indentation of one level
    quote: str  # "": quotes only where YAML needs them; '"' or "'": every value in quotes
    null: str  # an empty value: "", " null", " ~" or ' ""' (with its space)

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        out: list[Line] = []
        self._node(out, self.top(rows), "")
        return out

    def _node(self, out: list[Line], node: dict | list, pad: str) -> None:
        if isinstance(node, dict):
            self._mapping(out, node, pad, pad)
        else:
            for record in node:
                self._mapping(out, record, pad + "- ", pad + "  ")

    def _mapping(self, out: list[Line], node: dict[str, Node], first: str, pad: str) -> None:
        for index, (key, child) in enumerate(node.items()):
            out.append([pad if index else first, *self._scalar(key, ""), ":"])
            if isinstance(child, Field):
                out[-1] += [" ", *self._scalar(child, self.quote)] if child.text else [self.null]
            else:
                self._node(out, child, pad + self.indent)

    def _scalar(self, value: Field | str, quote: str) -> Line:
        text = value if isinstance(value, str) else value.text
        if not quote and _YAML_PLAIN.fullmatch(text):
            return [_cell(value)]
        if quote == "'" and "\n" not in text:
            return ["'", _cell(value, _YAML_SINGLE), "'"]
        return ['"', _cell(value, _json_escape(False)), '"']


_XML_NAME = re.compile(r"[A-Za-z_][\w.-]*(?::[A-Za-z_][\w.-]*)?")  # an element name, with or without a namespace prefix
_Group = list  # the children of an element of a fixed syntax, in order: (element name, Field or _Group) pairs


@dataclass(frozen=True)
class Xml(_Tree):
    """One element: the record, or the element that holds the records. Never an XML declaration: that is the first line of the file.
    The outer element only makes the block a well-formed part: the writer side drops it and the element of the writer holds the fields or
    the records (wide_write.in_file)."""

    item: str  # the element name of one record
    wrapper: str  # the element name of a list of records: the plural of the item
    counter: str  # several numbered records: the name of the attribute with the row number
    indent: str | None  # None: one line; else the indentation of one level
    attributes: bool  # several records: the fields of a record are attributes of its element; else child elements
    short_empty: bool  # an empty element as <a/>; else <a></a>
    references: bool  # characters that are not ASCII as &#233;
    cdata: bool  # the text of an element stands in <![CDATA[ ]]>

    def record(self, row: Sequence[Field]) -> dict[str, Field] | _Group:
        """The keys "label" are for a file of a fixed syntax: each label is the path of the element of its field ("Dbtr/PstlAdr/TwnNm"),
        and every name stands as it is. Fields that follow each other under the same parent share that parent element. Two fields at
        one path are two elements of that name, which XML allows."""
        if self.keys != "label":
            return super().record(row)
        record: _Group = []
        for field in row:
            *parents, leaf = field.label.split("/")
            if not all(_XML_NAME.fullmatch(name) for name in (*parents, leaf)):
                raise ValueError(f"the label {field.label!r} is no path of XML element names")
            group = record
            for name in parents:
                if not group or group[-1][0] != name or isinstance(group[-1][1], Field):
                    group.append((name, []))
                group = group[-1][1]
            group.append((leaf, field))
        return record

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        if self.keys == "label" and (self.attributes or self.numbered):
            raise ValueError("a file of a fixed syntax has no attributes and no row numbers of the block")
        if self.attributes and len(rows) == 1:
            raise ValueError("one record has child elements: its outer element is dropped, and attributes would go with it")
        out: list[Line] = [[]] if self.indent is None else []
        records = [self.record(row) for row in rows]
        if len(records) == 1:
            self._element(out, self.item, records[0], 0)
        else:
            self._put(out, ["<", self.wrapper, ">"])
            for number, record in enumerate(records, 1):
                self._element(out, self.item, record, 1, number if self.numbered else 0)
            self._put(out, ["</", self.wrapper, ">"])
        return out

    def _put(self, out: list[Line], line: Line) -> None:
        if self.indent is None:
            out[-1] += line
        else:
            out.append(line)

    def _escape(self, quoted: bool) -> Escape:
        entities = {'"': "&quot;", "\n": "&#10;", "\t": "&#9;"} if quoted else {}  # a parser turns a bare line break or tab of an attribute into a space
        return lambda char: xml_escape(char, entities) if char.isascii() or not self.references else f"&#{ord(char)};"

    def _element(self, out: list[Line], key: str, node: Field | dict | _Group, depth: int, number: int = 0) -> None:
        name = f"_{key}" if key[0].isdigit() else key
        # no row number beside a field of the same name: an element holds an attribute once
        numbered = number and not (self.attributes and isinstance(node, dict) and self.counter in node)
        start: Line = [(self.indent or "") * depth, "<", name] + ([f' {self.counter}="{number}"'] if numbered else [])
        if isinstance(node, Field):
            if not node.text:
                self._put(out, start + (["/>"] if self.short_empty else ["></", name, ">"]))
            elif self.cdata and "]]>" not in node.text:
                self._put(out, start + ["><![CDATA[", _cell(node), "]]></", name, ">"])
            else:
                self._put(out, start + [">", _cell(node, self._escape(False)), "</", name, ">"])
            return
        children = list(node.items()) if isinstance(node, dict) else node
        if self.attributes:
            for child_key, child in children:
                if isinstance(child, Field):
                    start += [" ", f"_{child_key}" if child_key[0].isdigit() else child_key, '="', _cell(child, self._escape(True)), '"']
            children = [(child_key, child) for child_key, child in children if not isinstance(child, Field)]
        if not children:
            self._put(out, start + ["/>"])
            return
        self._put(out, start + [">"])
        for child_key, child in children:
            self._element(out, child_key, child, depth + 1)
        self._put(out, [(self.indent or "") * depth, "</", name, ">"])


# ---- fields: forms, key-value lists, configuration files ----


@dataclass(frozen=True)
class Lines(_Style):
    """A form section or a key-value list: one field per line, or the label on one line and the value on the next."""

    separator: str  # between the label and the value: ": ", " : ", " = ", "=", a tab
    bullet: str  # before each label: "", "- ", "* ", "• "
    mark: str  # around each label: "" or "**" (Markdown bold)
    upper: bool  # the labels in capitals
    stacked: bool  # the value stands on the line below its label
    frame: bool  # a box of "+", "-" and "|" around each record
    rule: str  # "": an empty line between two records; else also this line of dashes before each record

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        out: list[Line] = []
        for number, row in enumerate(rows, 1):
            if number > 1:
                out.append([])
            if self.rule and len(rows) > 1:
                out.append([self.rule])
            out += self._framed(self._record(row)) if self.frame else self._record(row)
        return out

    def _record(self, row: Sequence[Field]) -> list[Line]:
        names = [f"{self.bullet}{self.mark}{field.label.upper() if self.upper else field.label}{self.mark}" for field in row]
        lines: list[Line] = []
        for name, field in zip(names, row):
            value: Line = [_cell(field)] if field.text else []
            if self.stacked:
                lines += [[name + (":" if ":" in self.separator else "")]] + ([[" " * len(self.bullet), *value]] if value else [])
            elif value:
                lines.append([name, self.separator, *value])
            else:
                lines.append([name + self.separator.rstrip()])
        return lines

    @staticmethod
    def _framed(lines: list[Line]) -> list[Line]:
        sizes = [sum(len(item if isinstance(item, str) else item.text) for item in line) for line in lines]
        border: Line = ["+" + "-" * (max(sizes) + 2) + "+"]
        return [border, *(["| ", *line, " " * (max(sizes) - size), " |"] for line, size in zip(lines, sizes)), border]


@dataclass(frozen=True)
class Config(_Style):
    """A configuration file: .env, INI, Java properties or TOML."""

    syntax: str  # "env", "ini", "properties" or "toml"
    keys: str  # one of KEY_CASES ("label" only for INI)
    separator: str  # between key and value: "=", " = ", ": " (.env: "="; TOML: " = ")
    quote: str  # .env and TOML: '"' or "'" around every value; .env also "": quotes only where the value needs them
    section: str  # "": one record, with no section; else the section name (INI, TOML) or the key prefix (.env, properties) of each of several records
    export: bool  # .env: "export " before each key
    unicode_escapes: bool  # properties: characters that are not ASCII as \uXXXX

    @property
    def multiline(self) -> bool:  # a TOML string writes a line break as \n
        return self.syntax == "toml"

    def fits(self, rows: Sequence[Sequence[Field]]) -> bool:
        if self.syntax == "ini" and self.keys == "label" and any(re.search(r"[=:]|^[\[#;]", field.label) for row in rows for field in row):
            return False  # such a label is not an INI key
        return super().fits(rows) and bool(self.section) == (len(rows) > 1)

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        out: list[Line] = []
        many = len(rows) > 1
        for number, row in enumerate(rows, 1):
            prefix = ""
            if number > 1:
                out.append([])
            if self.syntax == "toml" and self.section:
                out.append([f"[[{self.section}]]" if many else f"[{self.section}]"])
            elif self.syntax == "ini" and self.section:
                out.append([f"[{self.section}{number if many else ''}]"])
            elif self.section:
                joiner = "_" if self.syntax == "env" else "."
                prefix = f"{self.section}{joiner}{number}{joiner}" if many else f"{self.section}{joiner}"
            for key, field in zip(_keys(row, self.keys), row):
                name = ("export " if self.export else "") + prefix + key
                out.append([name + self.separator, *self._value(field)] if field.text or self.syntax == "toml" else [name + self.separator.rstrip()])
        return out

    def _value(self, field: Field) -> Line:
        if self.syntax == "ini":
            return [_cell(field)]
        if self.syntax == "properties":
            return [_cell(field, lambda char: "\\\\" if char == "\\" else _utf16_escape(char) if self.unicode_escapes else char)]
        if self.syntax == "toml":
            literal = self.quote == "'" and "'" not in field.text and "\n" not in field.text
            return ["'", _cell(field), "'"] if literal else ['"', _cell(field, _json_escape(False)), '"']
        if not self.quote and _ENV_BARE.fullmatch(field.text):
            return [_cell(field)]
        if self.quote == "'" and "'" not in field.text:
            return ["'", _cell(field), "'"]
        return ['"', _cell(field, _BACKSLASH), '"']


# ---- payloads ----


@dataclass(frozen=True)
class UrlEncoded(_Style):
    """key=value pairs with URL-encoding: a form body or a query string, one line per record."""

    keys: str  # one of KEY_CASES
    plus: bool  # a space as "+"; else as %20
    safe: str  # the reserved characters that stay as they are ("" or "@:,/")
    request: str  # "": the pairs alone; "GET": a request line with the pairs as its query string; "POST": a request head, then the body
    path: str  # "": none; else the path before "?" (always with a request)

    multiline = True

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        def encode(char: str) -> str:
            return "+" if self.plus and char == " " else quote(char, safe=self.safe)

        out: list[Line] = []
        for number, row in enumerate(rows):
            pairs = _joined([[_cell(key, encode), "=", _cell(field, encode)] for key, field in zip(_keys(row, self.keys), row)], "&")
            if self.request == "POST":
                out += ([[]] if number else []) + [[f"POST {self.path} HTTP/1.1"], ["Content-Type: application/x-www-form-urlencoded"], [], pairs]
            else:
                query: Line = [f"{self.path}?", *pairs] if self.path else pairs
                out.append(["GET ", *query, " HTTP/1.1"] if self.request else query)
        return out


@dataclass(frozen=True)
class Hl7(_Style):
    """Segments with "|" between the fields, as in an HL7 v2 message."""

    segment: str  # the segment that starts a record: "PID", "NK1", ...
    observation: bool  # one OBX segment per field, with the label and the value; else the values in the fields of the record segment, without labels

    def labelled(self) -> bool:
        return self.observation

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        out: list[Line] = []
        for number, row in enumerate(rows, 1):
            if self.observation:
                out.append([f"{self.segment}|{number}"])
                out += [[f"OBX|{index}|ST|", _cell(field.label, _HL7), "||", _cell(field, _HL7)] for index, field in enumerate(row, 1)]
            else:
                out.append(_joined([[f"{self.segment}|{number}"], *([_cell(field, _HL7)] for field in row)], "|"))
        return out


# vCard properties by the class of a value; a field of another class is written as an X- property named by its label.
_VCARD_PROPERTIES = {
    "PERSON_NAME": "FN", "EMAIL": "EMAIL", "PHONE": "TEL", "DATE_OF_BIRTH": "BDAY", "ORGANIZATION": "ORG", "URL": "URL", "PROFILE_URL": "URL",
    "OCCUPATION": "TITLE",
}


@dataclass(frozen=True)
class VCard(_Style):
    """One vCard per record."""

    version: str  # "3.0" or "4.0"

    multiline = True

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        out: list[Line] = []
        for row in rows:
            out += [["BEGIN:VCARD"], [f"VERSION:{self.version}"]]
            for field in row:
                label_class = field.parts[0].label_class if field.parts else ""
                out.append([_VCARD_PROPERTIES.get(label_class) or f"X-{_key(field, 'kebab').upper()}", ":", _cell(field, _VCARD)])
            out.append(["END:VCARD"])
        return out


@dataclass(frozen=True)
class Ldif(_Style):
    """One LDIF entry per record. Values stand as text, also with letters that are not ASCII (RFC 2849 asks for Base64 there)."""

    version: bool  # a first line "version: 1"
    object_class: str  # "": none; else the objectClass line of each entry

    def fits(self, rows: Sequence[Sequence[Field]]) -> bool:
        return super().fits(rows) and not any(field.text[:1] in (":", "<") for row in rows for field in row)

    def lines(self, rows: Sequence[Sequence[Field]]) -> list[Line]:
        out: list[Line] = [["version: 1"], []] if self.version else []
        for number, row in enumerate(rows, 1):
            out += ([[]] if number > 1 else []) + [[f"dn: cn=entry-{number},ou=people,dc=example,dc=org"]]
            if self.object_class:
                out.append([f"objectClass: {self.object_class}"])
            out += [[f"{key}: ", _cell(field)] if field.text else [f"{key}:"] for key, field in zip(_keys(row, "camel"), row)]
        return out


# ---- drawing a style ----


# The words that a block adds itself, by the language of its words (_words_language), in ASCII lower case.
# The name of one record in a list of several records (the rows of an XML list, the sections of a configuration file) and the name of the
# list. One record alone gets no such name: the writer names what holds it.
_RECORD_WORDS = {
    "en": (("record", "records"), ("entry", "entries"), ("item", "items")),
    "fr": (("enregistrement", "enregistrements"), ("fiche", "fiches"), ("ligne", "lignes")),
    "es": (("registro", "registros"), ("ficha", "fichas"), ("elemento", "elementos")),
    "de": (("datensatz", "datensaetze"), ("eintrag", "eintraege"), ("element", "elemente")),
    "it": (("scheda", "schede"), ("voce", "voci"), ("elemento", "elementi")),
    "pt": (("registro", "registros"), ("ficha", "fichas"), ("elemento", "elementos")),
}
_COUNTERS = {"en": "seq", "fr": "num", "es": "num", "de": "nr", "it": "num", "pt": "num"}  # the attribute with the number of a row
_PATHS = {  # the path of a request with URL-encoded fields
    "en": ("/api/v1/records", "/api/v2/lookup", "/submit", "/search", "/form/save", "/export"),
    "fr": ("/api/v1/fiches", "/api/v2/recherche", "/envoi", "/recherche", "/formulaire/enregistrer", "/export"),
    "es": ("/api/v1/registros", "/api/v2/consulta", "/enviar", "/buscar", "/formulario/guardar", "/exportar"),
    "de": ("/api/v1/datensaetze", "/api/v2/suche", "/absenden", "/suche", "/formular/speichern", "/export"),
    "it": ("/api/v1/schede", "/api/v2/ricerca", "/invia", "/cerca", "/modulo/salva", "/esporta"),
    "pt": ("/api/v1/registros", "/api/v2/consulta", "/enviar", "/pesquisa", "/formulario/guardar", "/exportar"),
}
_SEGMENTS = ("PID", "NK1", "PV1", "IN1", "GT1")
# (rng, language of the document, language of the words of the block, several records, a style without labels is allowed) -> style
Draw = Callable[[random.Random, str, str, bool, bool], _Style]


@functools.cache
def _english_labels(entity_type: str) -> frozenset[tuple[str, ...]]:
    """The field labels of an entity type in the English label lists of the makers, each as its lower-case words."""
    labels: list[str] = []
    for country in taxonomy.LANGUAGE_COUNTRIES["en"]:
        try:
            labels += field_labels(entity_type, "en", country)
        except KeyError:  # the type has no English label in this country
            continue
    return frozenset(tuple(_label_words(label)) for label in labels)


def _words_language(records: Sequence[Sequence[Field]], lang: str) -> str:
    """The language of the words that a block adds itself, read from its labels (lead decision D18: one language for the keys of a
    block), for a caller that does not name the key language of its sheet. English when the labels of the block are keys (full_name,
    fullName, city), no key shows the language of the document, and a key shows English (makers.common.key_language) or the label of
    every value is a label of the English lists of its entity type: a file with English keys in a document of another language. A key
    that shows no language (the acronym niss beside full_name) takes no side: in the review of build round 5, 42 of 150 XML blocks of
    another language had a record word of the document language around English keys. Else the language of the document: labels in
    words are the labels of a form of that language ("E-mail", "IBAN")."""
    if lang == ENGLISH:
        return ENGLISH
    labels = [field.label for row in records for field in row]
    keys = all(_CAMEL_KEY.fullmatch(label) or _SNAKE_KEY.fullmatch(label) or _ONE_WORD_KEY.fullmatch(label) for label in labels)
    shown = {key_language(label, lang) for label in labels}
    of_values = [(tuple(_label_words(field.label)), field.entity_type) for row in records for field in row if field.entity_type]
    english = ENGLISH in shown or bool(of_values) and all(words in _english_labels(entity_type) for words, entity_type in of_values)
    return ENGLISH if keys and lang not in shown and english else lang


def _tree(rng: random.Random, cases: Sequence[str]) -> dict:
    """The options that JSON, YAML and XML share."""
    return {"keys": rng.choice(cases), "numbered": rng.random() < 0.2}


def _draw_delimited(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Delimited:
    weights = (6, 1, 2, 1) if lang == "en" else (3, 5, 2, 1)  # exports of fr, de, es, it and pt spreadsheets use ";"
    return Delimited(rng.choices((",", ";", "\t", "|"), weights)[0], quote_all=rng.random() < 0.25, header=not (bare and rng.random() < 0.3))


def _draw_table(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Table:
    kind = rng.choices(("markdown", "rule", "grid"), (5, 2, 3))[0]
    # A markdown table always has its header row: without one it would start with a row of empty cells ("|  |  |"), which no tool writes.
    return Table(kind, aligned=rng.random() < 0.5, edges=rng.random() < 0.8, unicode=rng.random() < 0.3,
                 header=kind == "markdown" or not (bare and rng.random() < 0.3))


def _draw_fixed_width(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> FixedWidth:
    header = not (bare and rng.random() < 0.4)
    gutter = rng.choice((0, 1, 1, 2, 2, 3, 4))
    return FixedWidth(gutter, slack=rng.randint(0 if gutter else 1, 4) if rng.random() < 0.5 else int(not gutter),
                      ruler=rng.choice(("", "", "dashes", "scale") if header else ("", "", "scale")), header=header, right_numbers=rng.random() < 0.4)


def _draw_json(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Json:
    indent = rng.choice((None, None, "  ", "  ", "    ", "\t"))
    lines_of_records = many and indent is None and rng.random() < 0.5
    options = _tree(rng, ("label", "snake", "snake", "camel", "camel", "kebab"))
    if lines_of_records:
        options |= {"numbered": False}
    return Json(**options, indent=indent, compact=indent is None and rng.random() < 0.5, ascii_only=rng.random() < 0.3, slashes=rng.random() < 0.15,
                numbers=rng.random() < 0.4, null=rng.choice(("null", '""')), lines_of_records=lines_of_records)


def _draw_yaml(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Yaml:
    options = _tree(rng, ("label", "snake", "snake", "camel", "kebab"))
    return Yaml(**options, indent=rng.choice(("  ", "  ", "    ")), quote=rng.choice(("", "", "", '"', "'")), null=rng.choice(("", " null", " ~", ' ""')))


def _draw_xml(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Xml:
    options = _tree(rng, ("snake", "camel", "camel", "pascal", "pascal", "kebab", "upper"))
    item, wrapper = rng.choice(_RECORD_WORDS[words])
    return Xml(**options, item=_cased([item], options["keys"]), wrapper=_cased([wrapper], options["keys"]), counter=_cased([_COUNTERS[words]], options["keys"]),
               indent=rng.choice((None, "  ", "  ", "    ", "\t")),
               attributes=many and rng.random() < 0.3, short_empty=rng.random() < 0.5, references=rng.random() < 0.2, cdata=rng.random() < 0.15)


def _draw_form(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Lines:
    # A colon in every form: the lines that a writer adds around the section are 'Field name: value' lines (wide_write.LAYOUT_NOTES). The
    # writers did not follow a dotted leader, a tab, labels padded to one width or capitals of the block (live check of round 3: 3 of 4 form
    # and key-value blocks stood in lines of another separator), so the block follows the writers.
    separator = " : " if lang == "fr" and rng.random() < 0.5 else ": "
    return Lines(separator, bullet="", mark="", upper=rng.random() < 0.1, stacked=rng.random() < 0.15, frame=rng.random() < 0.05,
                 rule=rng.choice(("", "", "-" * rng.choice((3, 20, 40)))))


def _draw_key_value(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Lines:
    bullet = rng.choice(("", "", "", "- ", "* ", "• "))
    return Lines(rng.choice((": ", ": ", ": ", " : " if lang == "fr" else ": ", " = ", "=", "\t")), bullet=bullet,
                 mark="**" if bullet in ("- ", "* ") and rng.random() < 0.4 else "", upper=rng.random() < 0.1, stacked=False, frame=False,
                 rule=rng.choice(("", "", "---")))


def _section(rng: random.Random, words: str, many: bool, case: str) -> str:
    """The section name or key prefix of each of several records; one record has none: its settings stand in the file of the writer."""
    return _cased([rng.choice(_RECORD_WORDS[words])[0]], case) if many else ""


def _draw_env(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Config:
    return Config("env", "upper", "=", quote=rng.choice(("", "", '"', "'")), section=_section(rng, words, many, "upper"), export=rng.random() < 0.2,
                  unicode_escapes=False)


def _draw_ini(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Config:
    keys = rng.choice(("label", "snake", "snake", "camel", "kebab"))
    return Config("ini", keys, rng.choice(("=", " = ", " = ", ": ")), quote="", section=_section(rng, words, many, "snake"), export=False, unicode_escapes=False)


def _draw_properties(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Config:
    keys = rng.choice(("snake", "camel", "camel", "kebab"))
    return Config("properties", keys, rng.choice(("=", "=", " = ", ": ")), quote="", section=_section(rng, words, many, "camel"), export=False,
                  unicode_escapes=rng.random() < 0.5)


def _draw_toml(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Config:
    keys = rng.choice(("snake", "snake", "kebab", "camel"))
    return Config("toml", keys, " = ", quote=rng.choice(('"', '"', "'")), section=_section(rng, words, many, "snake"), export=False, unicode_escapes=False)


def _draw_url_encoded(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> UrlEncoded:
    request = rng.choice(("", "", "GET", "POST"))
    return UrlEncoded(rng.choice(("label", "snake", "snake", "camel")), plus=rng.random() < 0.5, safe=rng.choice(("", "", "@:,/")),
                      request=request, path=rng.choice(_PATHS[words]) if request or rng.random() < 0.3 else "")


def _draw_hl7(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Hl7:
    return Hl7(rng.choice(_SEGMENTS), observation=not (bare and rng.random() < 0.5))


def _draw_vcard(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> VCard:
    return VCard(rng.choice(("3.0", "4.0")))


def _draw_ldif(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> Ldif:
    return Ldif(version=rng.random() < 0.3, object_class=rng.choice(("", "person", "inetOrgPerson")))


def _draw_plain_table(rng: random.Random, lang: str, words: str, many: bool, bare: bool) -> FixedWidth:
    """A table without lines: columns with two or more spaces between them, with or without dashes under the header."""
    return FixedWidth(rng.randint(2, 4), slack=0, ruler=rng.choice(("", "dashes")), header=True, right_numbers=rng.random() < 0.4)


HEAD_LAYOUT = "table"  # the layout whose block of one record is the head of the document, not a table (lead decision D23)
# "Label: value", "Label :" (an empty field). A row of a table with two or more columns has a bar between them, or no label before a colon.
_HEAD_LINE = re.compile(r"(?!.* [|│] )[^:|│\n]+:(?: .*)?")


def _draw_head(rng: random.Random, lang: str) -> Lines:
    """The one record of a table layout as the field lines at the head of the document: "Label: value", one field per line. The table
    of such a document lists things of the record (results, doses, stays, charges), which the sheet does not hold: the writer writes it."""
    return Lines(" : " if lang == "fr" and rng.random() < 0.5 else ": ", bullet="", mark="", upper=False, stacked=False, frame=False, rule="")


def is_head(layout: str, text: str) -> bool:
    """True for the block that render() wrote for one record on a table layout: field lines (_draw_head), no table. Not told apart: a table
    of one column without a header row whose cells all read as "word: text"."""
    return layout == HEAD_LAYOUT and all(_HEAD_LINE.fullmatch(line) for line in text.split("\n"))


# layout -> the families of styles it draws from, with their weights
FAMILIES: dict[str, tuple[tuple[Draw, int], ...]] = {
    "csv": ((_draw_delimited, 1),),
    "table": ((_draw_table, 4), (_draw_plain_table, 1)),
    "fixed_width": ((_draw_fixed_width, 1),),
    "json": ((_draw_json, 1),),
    "xml": ((_draw_xml, 1),),
    "payload": ((_draw_url_encoded, 4), (_draw_json, 4), (_draw_hl7, 2), (_draw_vcard, 2), (_draw_ldif, 2), (_draw_yaml, 2), (_draw_env, 1)),
    "form": ((_draw_form, 1),),
    "key_value": ((_draw_key_value, 1),),
    "config": ((_draw_env, 3), (_draw_ini, 3), (_draw_properties, 2), (_draw_toml, 2), (_draw_yaml, 3)),
}


def _check_records(records: Sequence[Sequence[Field]]) -> None:
    if not records or not all(records):
        raise ValueError("a block needs one record or more, and one field or more in each record")
    for field in (field for row in records for field in row):
        if not field.label or field.label != field.label.strip() or "\n" in field.label:
            raise ValueError(f"the label {field.label!r} is empty, has white space at an end or holds a line break")
        if isinstance(field.value, Made) and field.entity_type not in taxonomy.ENTITY:
            raise ValueError(f"the field {field.label!r} holds a Made and names no entity type of the taxonomy")


def draw(rng: random.Random, layout: str, records: Sequence[Sequence[Field]], lang: str, elements: tuple[str, str] | None = None,
         key_language: str = "") -> _Style:
    """Draw the style of a block of this layout that fits the records. ValueError when no style of the layout fits them.

    `key_language` is the key language of the sheet (WideSheet.key_language: English or the language of the document; lead decision
    D18): the words that the block adds itself (the name of a record and of a list, a counter, a path) have this language, like the
    keys. "": the caller does not know it, and the labels of the records tell it as far as they can (_words_language).

    `elements` is for an XML file of a fixed syntax (lead decision D23): the element names of one record and of the list of records.
    The labels of the fields are then the paths of their elements inside the record, and the block writes every name as it stands.

    Labels that are keys in one case already (the label style of the sheet: fullName, birthDate) keep that case: the styles are drawn again,
    up to KEY_CASE_DRAWS times, until one writes its keys in it. So the keys of the block are the cues of the sheet, and the lines that the
    writer adds around the block have one style to follow. A layout whose styles do not offer the case (an .env file) keeps its own.
    One record on a table layout gets the field lines of a head (_draw_head): a table holds one row per record, and one row is no table.
    """
    if layout not in FAMILIES:
        raise ValueError(f"no block renderer for the layout {layout!r}")
    if key_language not in ("", ENGLISH, lang):
        raise ValueError(f"the key language {key_language!r} is neither English nor the language of the document ({lang})")
    _check_records(records)
    if elements:
        if layout != "xml":
            raise ValueError(f"element names of a fixed syntax are for an XML block, not for the layout {layout!r}")
        return replace(_draw_xml(rng, lang, "en", len(records) > 1, False), keys="label", numbered=False, attributes=False, item=elements[0], wrapper=elements[1])
    case, words = _key_case(records), key_language or _words_language(records, lang)
    head = layout == HEAD_LAYOUT and len(records) == 1  # one record is no table (lead decision D23)
    for _ in range(KEY_CASE_DRAWS if case else 1):
        drawn = [(_draw_head(rng, lang), 1)] if head else [(family(rng, lang, words, len(records) > 1, _shape_only(records)), weight) for family, weight in FAMILIES[layout]]
        fitting = [(style, weight) for style, weight in drawn if style.fits(records)]
        if not fitting:
            raise ValueError(f"no style of the layout {layout!r} fits these records (a value with a line break?)")
        in_case = [(style, weight) for style, weight in fitting if case and getattr(style, "keys", case) == case]
        if in_case:
            fitting = in_case
            break
    return rng.choices([style for style, _ in fitting], [weight for _, weight in fitting])[0]


def write(style: _Style, records: Sequence[Sequence[Field]]) -> tuple[str, list[Piece]]:
    """The text of the block in this style and its labelled pieces."""
    _check_records(records)
    if not style.fits(records):
        raise ValueError(f"the records do not fit the style {style}")
    chunks: list[str] = []
    pieces: list[Piece] = []
    size = 0
    for number, line in enumerate(style.lines(records)):
        while line and not (line[-1] if isinstance(line[-1], str) else line[-1].text).strip(" "):
            line.pop()  # spaces of the padding or an empty cell at the end of a line
        if line and isinstance(line[-1], str):
            line[-1] = line[-1].rstrip(" ")
        for item in (["\n"] if number else []) + line:
            if isinstance(item, _Cell):
                pieces += [Piece(size + piece.start, size + piece.end, piece.label_class, piece.entity_type) for piece in item.pieces]
                item = item.text
            chunks.append(item)
            size += len(item)
    text = "".join(chunks)
    end = 0
    for piece in pieces:
        written = text[piece.start:piece.end]
        if piece.start < end or not written or written != written.strip() or "\n" in written:
            raise ValueError(f"the piece {written!r} of the block overlaps the piece before it, is empty, or holds white space at an end or a line break")
        end = piece.end
    return text, pieces


def render(rng: random.Random, layout: str, records: Sequence[Sequence[Field]], lang: str, elements: tuple[str, str] | None = None,
           key_language: str = "") -> tuple[str, list[Piece]]:
    """A block of this layout in a style drawn at random: (Block.text, Block.pieces). The fields of each record stand in the order of the
    sheet (lead decision D22). `elements`, `key_language`: see draw()."""
    return write(draw(rng, layout, records, lang, elements, key_language), records)
