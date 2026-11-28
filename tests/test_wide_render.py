"""Tests of synth/wide_render.py: every random block is parsed back with a parser that the renderer does not use.

Three checks on each block:
1. Parse the block (csv, json, yaml, xml.etree, tomllib, configparser, shlex, urllib, or a small reader written here)
   and compare each cell with the value of its field.
2. Each piece, decoded from the escapes of the format, is the labelled part of its value, with its class and entity type.
3. Mask every piece with "9" and parse again: each cell must be its value with exactly the labelled parts masked.

The makers do not give a cue yet on cell layouts, so the values are made on text layouts and the name of the entity
type stands in for the field label.
"""

import configparser
import csv
import datetime
import functools
import html
import io
import json
import random
import re
import shlex
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from urllib.parse import parse_qsl, unquote_plus

import pytest
import yaml

from piily.synth import makers, taxonomy, wide_render
from piily.synth.makers import Context, Made, Part, Person, whole
from piily.synth.train_sheets import load_pools
from piily.synth.wide_render import Config, Delimited, Field, FixedWidth, Hl7, Json, Ldif, Lines, Table, UrlEncoded, VCard, Xml, Yaml

makers.load_all()

POOLS = load_pools()
LANGUAGES = tuple(taxonomy.LANGUAGE_COUNTRIES)
LAYOUTS = sorted(wide_render.FAMILIES)
RENDERS = 250  # per layout and language: 9 x 6 x 250 = 13,500 random blocks
MULTILINE_LAYOUTS = ("csv", "json", "xml", "payload", "config")  # layouts with a style that holds a line break
SHAPE_ID, CUE_ID = "email_address_personal", "customer_number"
# Strings with the characters that the formats escape.
NASTY = ('a"b', "x|y;z,w", "k=v&z=1", "<b>&amp;</b>", "back\\slash", "50 % off + tax", "it's", "çà et là", "tab\there", "#tag: yes", "[x] {y}", "$HOME `id`",
         "- dash", "null", "Zoë 😀", "a]]>b", "\\n", "'single'", "q=1?r=2#frag", "~", "@handle", "x: y #z", "9 to 5")
FILLERS = ("", "", "", "actif", "OK", "3", "12", "0", "007", "-4", "pending", "n/a", "2 x 500 mg", "Sí", "ja")
PLAIN_LABELS = ("Statut", "Quantité", "Bemerkung", "Categoría", "Note", "Tipo", "Qty.", "N°", "Écart-type (%)")


def test_assumptions_about_the_taxonomy():
    assert taxonomy.ENTITY[SHAPE_ID].evidence == "shape" and taxonomy.ENTITY[CUE_ID].evidence == "cue"
    assert set(wide_render.FAMILIES) == makers.CELL_LAYOUTS | makers.FIELD_LAYOUTS


@functools.cache
def made_values(lang: str) -> dict[str, list[Made]]:
    """Entity type id -> four values from its maker, for the countries of one language. A maker that fails is left out."""
    rng = random.Random(f"wide_render values {lang}")
    values: dict[str, list[Made]] = {}
    for entity_id in sorted(makers.MAKERS):
        for _ in range(4):
            country = rng.choice(taxonomy.LANGUAGE_COUNTRIES[lang])
            today = datetime.date(2025, 3, 1)
            pool = POOLS[country]
            birth = today - datetime.timedelta(days=rng.randint(7000, 30000))
            person = Person(rng.choice(pool["given_female"]), rng.choice(pool["surname"]), "F", birth, rng.choice(pool["place"]))
            try:
                made = makers.make(entity_id, rng, Context(lang, country, rng.choice(("prose", "email", "log")), person, pool, today))
            except (ValueError, KeyError, makers.Unfit):
                continue
            if "\n" not in made.value:  # values of several lines: several_lines() below
                values.setdefault(entity_id, []).append(made)
    return values


def test_the_makers_give_values_for_the_tests():
    for lang in LANGUAGES:
        assert len(made_values(lang)) >= 150, lang


def two_parts(rng: random.Random, shape: bool) -> tuple[str, Made]:
    """A value with two labelled pieces and an unlabelled character between them."""
    entity_id = SHAPE_ID if shape else CUE_ID
    first, second = rng.choice(NASTY[:8]), rng.choice(NASTY[:8])
    text = f"{first}/{second}"
    label_class = taxonomy.ENTITY[entity_id].label_class
    return entity_id, Made(text, 0, len(text), "test", parts=(Part(0, len(first), label_class, entity_id), Part(len(first) + 1, len(text), label_class, entity_id)))


def several_lines(rng: random.Random, shape: bool) -> tuple[str, Made]:
    """A value of two or three lines, one piece per line."""
    entity_id = SHAPE_ID if shape else CUE_ID
    lines = [rng.choice(("12 rue des Lilas", "Bât. B", "75011 Paris", 'c/o "Dupont"', "a,b;c")) for _ in range(rng.randint(2, 3))]
    label_class = taxonomy.ENTITY[entity_id].label_class
    parts, start = [], 0
    for line in lines:
        parts.append(Part(start, start + len(line), label_class, entity_id))
        start += len(line) + 1
    return entity_id, Made("\n".join(lines), 0, start - 1, "test", parts=tuple(parts))


def a_column(rng: random.Random, lang: str, shape: bool, multiline: bool):
    """(label, a function that gives the value of one row). Every row of a table has the same columns."""
    roll = rng.random()
    if roll < 0.2:
        return rng.choice(PLAIN_LABELS), lambda: rng.choice(FILLERS + NASTY)
    if roll < 0.3:
        kind = several_lines if multiline and rng.random() < 0.5 else two_parts
        entity_id = SHAPE_ID if shape else CUE_ID
        return rng.choice(PLAIN_LABELS), lambda: Field("", kind(rng, shape)[1], entity_id)
    if roll < 0.4:
        entity_id = SHAPE_ID if shape else CUE_ID
        return "Référence", lambda: Field("", whole(rng.choice(NASTY), "test"), entity_id)
    values = made_values(lang)
    entity_id = rng.choice([entity_id for entity_id in values if not shape or taxonomy.ENTITY[entity_id].evidence == "shape"])
    name = taxonomy.ENTITY[entity_id].name
    label = rng.choice((name, name.title(), f"N° {name}", f"{name} / ID"))
    return label, lambda: "" if rng.random() < 0.1 else Field("", rng.choice(values[entity_id]), entity_id)


def some_records(rng: random.Random, lang: str, layout: str) -> list[list[Field]]:
    shape = rng.random() < 0.35  # only values that show their class by their shape: styles without labels are allowed
    columns = [a_column(rng, lang, shape, layout in MULTILINE_LAYOUTS and rng.random() < 0.3) for _ in range(rng.randint(1, 8))]
    if len(columns) > 1 and rng.random() < 0.15:
        columns[-1] = (columns[0][0], columns[-1][1])  # the same label twice (two phone numbers)
    records = []
    for _ in range(rng.choice((1, 1, 2, 3, 5))):
        row = []
        for label, value in columns:
            made = value()
            row.append(Field(label, made) if isinstance(made, str) else Field(label, made.value, made.entity_type))
        if not any(field.text for field in row):
            row[0] = Field(row[0].label, "x")  # a record with no content at all is not a block
        records.append(row)
    return records


# ---- readers: the cells of a block, record by record, in the order of the fields ----


def split_unescaped(line: str, bar: str = "|") -> list[str]:
    cells, cell, index = [], "", 0
    while index < len(line):
        if line[index] == "\\":
            cell += line[index:index + 2]
            index += 2
        elif line[index] == bar:
            cells.append(cell)
            cell = ""
            index += 1
        else:
            cell += line[index]
            index += 1
    return cells + [cell]


def leaves(node) -> list:
    if isinstance(node, dict):
        return [leaf for child in node.values() for leaf in leaves(child)]
    if isinstance(node, list):
        return [leaf for child in node for leaf in leaves(child)]
    return [node]


def xml_leaves(element: ET.Element, counter: str) -> list[str]:
    own = [value for key, value in element.attrib.items() if key != counter]
    if not own and not len(element):
        return [element.text or ""]
    return own + [leaf for child in element for leaf in xml_leaves(child, counter)]


def unescape_properties(value: str) -> str:
    units = re.sub(r"\\u([0-9A-F]{4})|\\\\", lambda match: chr(int(match[1], 16)) if match[1] else "\\", value)
    return units.encode("utf-16", "surrogatepass").decode("utf-16")


def unescape_hl7(value: str) -> str:
    return re.sub(r"\\([FSTRE])\\", lambda match: {"F": "|", "S": "^", "T": "&", "R": "~", "E": "\\"}[match[1]], value)


def unescape_backslash(value: str) -> str:
    return re.sub(r"\\(.)", lambda match: "\n" if match[1] == "n" else match[1], value)


def read_delimited(style: Delimited, text: str, records) -> list[str]:
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=style.delimiter))
    if style.header:
        assert rows[0] == [field.label for field in records[0]]
    return [cell for row in rows[style.header:] for cell in row]


def read_table(style: Table, text: str, records) -> list[str]:
    lines = text.split("\n")
    if style.kind == "markdown":
        rows = []
        for line in lines[:1] + lines[2:]:
            cells = split_unescaped(line)
            rows.append([unescape_backslash(cell.strip()) for cell in (cells[1:-1] if style.edges else cells)])
        assert re.fullmatch(r"[-| ]+", lines[1]) and (style.header or not any(rows[0]))
    elif style.kind == "rule" and not style.header:  # no rule line: the bars are the only marks
        rows = [[cell.strip() for cell in f"{line[1:]} ".split(" │ " if style.unicode else " | ")] for line in lines]
    else:
        borders = (1,) if style.kind == "rule" else (0, 2, len(lines) - 1) if style.header else (0, len(lines) - 1)
        marks = [index for index, char in enumerate(lines[borders[0]]) if char in "+┼┌┬┐"]
        cuts = [-1, *marks, 10**9] if style.kind == "rule" else marks
        rows = [[line[start + 1:end].strip() for start, end in zip(cuts, cuts[1:])] for number, line in enumerate(lines) if number not in borders]
    head, body = (rows[0], rows[1:]) if style.header or style.kind == "markdown" else (None, rows)
    if style.header:
        assert head == [field.label for field in records[0]]
    return [cell for row in body for cell in row]


def read_tree(style, text: str, records) -> list[str]:
    if isinstance(style, Yaml):
        return leaves(yaml.load(text, Loader=yaml.BaseLoader))
    if isinstance(style, Xml):
        return xml_leaves(ET.fromstring(text.encode()), style.counter)
    nodes = [json.loads(line) for line in text.split("\n")] if style.lines_of_records else json.loads(text)
    return ["" if leaf is None else leaf if isinstance(leaf, str) else str(leaf) for leaf in leaves(nodes)]


def read_config(style: Config, text: str, records) -> list[str]:
    if style.syntax == "toml":
        return leaves(tomllib.loads(text))
    if style.syntax == "ini":
        parser = configparser.RawConfigParser(strict=True, empty_lines_in_values=False)
        parser.optionxform = str
        parser.read_string(text if style.section else f"[top]\n{text}")
        return [value for section in parser.sections() for value in parser[section].values()]
    values = []
    for line in filter(None, text.split("\n")):
        if style.syntax == "env":
            (pair,) = shlex.split(line.removeprefix("export "))
            values.append(pair.partition("=")[2])
        else:
            values.append(unescape_properties(line.partition(style.separator.rstrip())[2].lstrip(" ")))
    return values


def read_url_encoded(style: UrlEncoded, text: str, records) -> list[str]:
    values = []
    for line in text.split("\n"):
        if not line or line.startswith(("POST ", "Content-Type: ")):
            continue
        if style.request == "GET":
            line = re.fullmatch(r"GET (.*) HTTP/1\.1", line)[1]
        if style.path and style.request != "POST":
            assert line.startswith(f"{style.path}?")
            line = line[len(style.path) + 1:]
        values += [value for _, value in parse_qsl(line, keep_blank_values=True, strict_parsing=True)]
    return values


def read_hl7(style: Hl7, text: str, records) -> list[str]:
    values = []
    for line in text.split("\n"):
        parts = line.split("|")
        if style.observation and parts[0] == "OBX":
            values.append(unescape_hl7(parts[5]))
        elif not style.observation:
            values += [unescape_hl7(part) for part in parts[2:]]
    return values


def read_vcard(style: VCard, text: str, records) -> list[str]:
    lines = [line for line in text.split("\n") if line not in ("BEGIN:VCARD", "END:VCARD", f"VERSION:{style.version}")]
    assert all(re.match(r"[A-Z0-9-]+:", line) for line in lines)
    return [unescape_backslash(line.partition(":")[2]) for line in lines]


def read_ldif(style: Ldif, text: str, records) -> list[str]:
    lines = [line for line in text.split("\n") if line and not line.startswith(("version: ", "dn: ", "objectClass: "))]
    return [line.partition(":")[2][1:] for line in lines]


READERS = {Delimited: read_delimited, Table: read_table, Json: read_tree, Yaml: read_tree, Xml: read_tree, Config: read_config, UrlEncoded: read_url_encoded,
           Hl7: read_hl7, VCard: read_vcard, Ldif: read_ldif}
# What decodes the written form of a piece. One of them must give the labelled part of the value.
DECODERS = {
    Delimited: (str, lambda piece: piece.replace('""', '"')),
    Table: (str, unescape_backslash),
    FixedWidth: (str,), Lines: (str,), Ldif: (str,),
    Json: (str, lambda piece: json.loads(f'"{piece}"')),
    Yaml: (str, lambda piece: json.loads(f'"{piece}"'), lambda piece: piece.replace("''", "'")),
    Xml: (str, html.unescape),
    Config: (str, lambda piece: json.loads(f'"{piece}"'), unescape_properties, lambda piece: piece.replace('\\"', '"').replace("\\\\", "\\")),
    UrlEncoded: (unquote_plus,),
    Hl7: (unescape_hl7,),
    VCard: (unescape_backslash,),
}


def decodes(decoder, piece: str, part: str) -> bool:
    try:
        return decoder(piece) == part
    except ValueError:  # the piece is not in this encoding
        return False


def check_lines(style: FixedWidth | Lines, text: str, records, patterns: list[str]) -> None:
    """Fixed-width records and form lines: each line holds the cells of its record in order, with only padding between them."""
    lines = text.split("\n")
    fields = [field for row in records for field in row]
    if isinstance(style, FixedWidth):
        rows = list(lines)
        if style.ruler == "scale":
            assert re.fullmatch(r"[.+0-9]+", rows.pop(0))
        if style.ruler == "dashes":
            assert re.fullmatch(r"[- ]+", rows.pop(1 if style.header else 0))
        if style.header:
            assert re.fullmatch(" *" + " *".join(re.escape(field.label) for field in records[0]) + " *", rows[0])
        width = len(records[0])
        assert len(rows) == len(records) + style.header
        for number, row in enumerate(rows[style.header:]):
            assert re.fullmatch(" *" + " *".join(patterns[number * width:(number + 1) * width]) + " *", row, re.DOTALL), (row, style)
        return
    if style.frame:
        lines = [line[2:-2].rstrip() for line in lines if line.startswith("| ")]
    lines = [line for line in lines if line and not (style.rule and len(records) > 1 and line == style.rule)]
    between = "[" + re.escape(style.separator + " ") + "]*"
    for field, pattern in zip(fields, patterns):
        name = f"{style.bullet}{style.mark}{field.label.upper() if style.upper else field.label}{style.mark}"
        line = lines.pop(0)
        if style.stacked:
            assert line in (name, name + ":")
            line = lines.pop(0) if field.text else ""
            name = ""
        assert line.startswith(name)
        assert re.fullmatch(f"{between}(?:{pattern})", line[len(name):].strip(), re.DOTALL), (line, style)
    assert not lines


def line_runs(field: Field) -> list[list[Part]]:
    """The parts of a field in runs: parts of one class and entity type with only line breaks between them are one run (the lines of
    one value). A format that writes the line break as an escape writes a run as one piece."""
    runs: list[list[Part]] = []
    for part in field.parts:
        last = runs[-1][-1] if runs else None
        between = field.text[last.end:part.start] if last else ""
        if last and between and not between.strip("\r\n") and (last.label_class, last.entity_type) == (part.label_class, part.entity_type):
            runs[-1].append(part)
        else:
            runs.append([part])
    return runs


def check_block(style, text: str, pieces, records) -> None:
    fields = [field for row in records for field in row]
    # 2. each piece is a labelled part of its value, or the lines of one value in one string (line_runs)
    todo = list(pieces)
    end = 0
    for field in fields:
        for run in line_runs(field):
            first = todo[0]
            written = text[first.start:first.end]
            whole_run = field.text[run[0].start:run[-1].end]
            if len(run) > 1 and any(decodes(decoder, written, whole_run) for decoder in DECODERS[type(style)]):
                expected = [(whole_run, run[0])]  # one string with escapes for the line breaks: one piece
            else:
                expected = [(field.text[part.start:part.end], part) for part in run]
            for index, (part_text, part) in enumerate(expected):
                piece = todo.pop(0)
                written = text[piece.start:piece.end]
                assert (piece.label_class, piece.entity_type) == (part.label_class, part.entity_type)
                assert piece.start >= end and written == written.strip() and "\n" not in written
                assert any(decodes(decoder, written, part_text) for decoder in DECODERS[type(style)]), (written, part_text, style)
                assert not index or "\n" in text[end:piece.start], (text[end:piece.start], style)  # two pieces of one value: a real line break between them
                end = piece.end
    assert not todo
    # 3. the same block with every piece masked
    masked = text
    for piece in reversed(pieces):
        masked = masked[:piece.start] + "9" * (piece.end - piece.start) + masked[piece.end:]
    mask_patterns = []
    for field in fields:
        pattern, end = "", 0
        for run in line_runs(field):  # the lines of one value: each line masked, or the whole string with its escapes
            lines = "".join(re.escape(field.text[before.end:part.start]) + "9+" for before, part in zip(run, run[1:]))
            pattern += re.escape(field.text[end:run[0].start]) + f"(?:9+{lines}|9+)"
            end = run[-1].end
        mask_patterns.append(pattern + re.escape(field.text[end:]))
    # 1. and 3.: the cells of the block, and of the masked block
    for block, patterns in ((text, [re.escape(field.text) for field in fields]), (masked, mask_patterns)):
        if isinstance(style, (FixedWidth, Lines)):
            check_lines(style, block, records, patterns)
            continue
        cells = READERS[type(style)](style, block, records)
        assert len(cells) == len(fields), (cells, style)
        for cell, field, pattern in zip(cells, fields, patterns):
            if isinstance(style, Yaml) and not field.text:
                assert cell in ("", "null", "~")
            else:
                assert re.fullmatch(pattern, cell, re.DOTALL), (cell, field.text, style)


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("lang", LANGUAGES)
def test_random_blocks_parse_back(layout, lang):
    rng = random.Random(f"wide_render {layout} {lang}")
    families = Counter()
    for _ in range(RENDERS):
        records = some_records(rng, lang, layout)
        style = wide_render.draw(rng, layout, records, lang)
        text, pieces = wide_render.write(style, records)
        assert text.strip() and not any(line != line.rstrip(" ") for line in text.split("\n"))
        check_block(style, text, pieces, records)
        if len(records[0]) > 1:  # one record on a table layout: field lines (is_head does not tell a table of one column apart)
            assert wide_render.is_head(layout, text) == (layout == "table" and len(records) == 1), text
        if not isinstance(style, Lines) or layout != "table":
            families[type(style).__name__ + getattr(style, "syntax", "")] += 1
    assert len(families) == len(wide_render.FAMILIES[layout]), families


def test_every_family_and_many_styles_are_drawn():
    rng = random.Random("variety")
    # only values that show their class by their shape: a style without labels can be drawn (a plain cell always needs its label)
    records = [[Field("E-mail", whole("anna@example.org", "test"), SHAPE_ID), Field("Zweite E-Mail", whole("otto@example.org", "test"), SHAPE_ID)]] * 2
    for layout in LAYOUTS:
        styles = {wide_render.draw(rng, layout, records, "de") for _ in range(400)}
        families = {type(style).__name__ + getattr(style, "syntax", "") for style in styles}
        assert len(families) == len(wide_render.FAMILIES[layout]), (layout, families)
        # a form section follows the 'Field name: value' lines of the writer: one separator, and few other choices
        assert len(styles) >= (12 if layout in ("csv", "form") else 30), (layout, len(styles))
    delimiters = Counter(wide_render.draw(rng, "csv", records, "fr").delimiter for _ in range(300))
    assert set(delimiters) == {",", ";", "\t", "|"} and delimiters[";"] > delimiters[","]
    assert Counter(wide_render.draw(rng, "csv", records, "en").delimiter for _ in range(300)).most_common(1)[0][0] == ","


def test_an_xml_block_is_one_element_without_a_declaration():
    """A block is a part of a file. The XML declaration is the first line of the file, which the writer writes: a block that
    started with it gave a file with two root elements (wide_smoke2-es-000034)."""
    rng = random.Random("xml part")
    for lang in LANGUAGES:
        for _ in range(100):
            text, _ = wide_render.render(rng, "xml", some_records(rng, lang, "xml"), lang)
            assert not text.startswith("<?xml") and "<?xml" not in text
            inside = ET.fromstring(f"<file>\n{text}\n</file>")  # the block as a child of the root element of a file
            assert len(inside) == 1


def test_same_seed_same_block():
    records = some_records(random.Random(3), "fr", "json")
    for layout in LAYOUTS:
        assert wide_render.render(random.Random(11), layout, records, "fr") == wide_render.render(random.Random(11), layout, records, "fr")


def test_a_style_without_labels_needs_values_that_show_their_class():
    rng = random.Random("labels")
    cue = [[Field("N° client", whole("0042", "test"), CUE_ID), Field("E-mail", whole("anna@example.org", "test"), SHAPE_ID)]]
    shape = [[Field("E-mail", whole("anna@example.org", "test"), SHAPE_ID), Field("Autre e-mail", whole("otto@example.org", "test"), SHAPE_ID)]]
    for layout in LAYOUTS:
        assert all(wide_render.draw(rng, layout, cue, "fr").labelled() for _ in range(300)), layout
    for layout in ("csv", "table", "fixed_width", "payload"):
        records = shape * 3 if layout == "table" else shape  # one record on a table layout is field lines, which always show their labels
        assert not all(wide_render.draw(rng, layout, records, "fr").labelled() for _ in range(300)), layout
    with pytest.raises(ValueError, match="do not fit"):
        wide_render.write(Delimited(",", quote_all=False, header=False), cue)
    with pytest.raises(ValueError, match="do not fit"):
        wide_render.write(Hl7("PID", observation=False), cue)
    assert wide_render.write(Delimited(",", quote_all=False, header=False), shape)[0] == "anna@example.org,otto@example.org"
    with pytest.raises(ValueError, match="do not fit"):  # a plain cell says nothing without its header
        wide_render.write(Delimited(",", quote_all=False, header=False), [[shape[0][0], Field("Statut", "actif")]])


def test_a_value_with_a_line_break():
    rng = random.Random("lines")
    entity_id, made = several_lines(rng, shape=True)
    records = [[Field("Adresse", made, entity_id), Field("Statut", "actif")]]
    for layout in ("table", "fixed_width", "form", "key_value"):
        with pytest.raises(ValueError, match="no style"):
            wide_render.draw(rng, layout, records, "fr")
    for layout in MULTILINE_LAYOUTS:
        for _ in range(100):
            style = wide_render.draw(rng, layout, records, "fr")
            text, pieces = wide_render.write(style, records)
            assert len(pieces) in (1, len(made.parts)) and all("\n" not in text[piece.start:piece.end] for piece in pieces)
            check_block(style, text, pieces, records)


def test_bad_input_raises():
    rng = random.Random(0)
    made = whole("anna@example.org", "test")
    good = Field("E-mail", made, SHAPE_ID)
    for layout, records in (("prose", [[good]]), ("csv", []), ("csv", [[]]), ("csv", [[Field("", "x")]]), ("csv", [[Field(" Nom", "x")]]),
                            ("csv", [[Field("E-mail", made)]]), ("csv", [[Field("E-mail", made, "no_such_type")]])):
        with pytest.raises(ValueError):
            wide_render.render(rng, layout, records, "en")
    with pytest.raises(ValueError, match="no key"):
        wide_render.write(Json("snake", False, None, False, False, False, False, "null", False), [[Field("—", "x")]])
    with pytest.raises(ValueError, match="do not fit"):  # one record has no section, several records need one
        wide_render.write(Config("ini", "snake", "=", "", "record", False, False), [[good]])
    with pytest.raises(ValueError, match="child elements"):
        wide_render.write(Xml("camel", False, "contact", "contacts", "seq", None, attributes=True, short_empty=True, references=False, cdata=False), [[good]])


def piece_texts(text: str, pieces) -> list[str]:
    return [text[piece.start:piece.end] for piece in pieces]


def test_the_piece_covers_the_escaped_form():
    name = Field("Name", whole('Zoë "Zed" O\'Hara', "test"), "person_full_name")
    mail = Field("E-mail", whole("zoe+z@example.org", "test"), SHAPE_ID)
    records = [[name, mail]]
    text, pieces = wide_render.write(Json("label", False, None, True, True, False, False, "null", False), records)
    assert text == '{"Name":"Zo\\u00eb \\"Zed\\" O\'Hara","E-mail":"zoe+z@example.org"}'
    assert piece_texts(text, pieces) == ['Zo\\u00eb \\"Zed\\" O\'Hara', "zoe+z@example.org"]
    text, pieces = wide_render.write(UrlEncoded("snake", plus=True, safe="", request="GET", path="/search"), records)
    assert text == "GET /search?name=Zo%C3%AB+%22Zed%22+O%27Hara&e_mail=zoe%2Bz%40example.org HTTP/1.1"
    assert piece_texts(text, pieces) == ["Zo%C3%AB+%22Zed%22+O%27Hara", "zoe%2Bz%40example.org"]
    text, pieces = wide_render.write(Xml("camel", False, "contact", "contacts", "seq", None, attributes=True, short_empty=True, references=True, cdata=False), records * 2)
    one = '<contact name="Zo&#235; &quot;Zed&quot; O\'Hara" eMail="zoe+z@example.org"/>'
    assert text == f"<contacts>{one}{one}</contacts>"
    assert piece_texts(text, pieces) == ["Zo&#235; &quot;Zed&quot; O'Hara", "zoe+z@example.org"] * 2
    text, pieces = wide_render.write(Delimited(",", quote_all=False, header=True), records)
    assert text == 'Name,E-mail\n"Zoë ""Zed"" O\'Hara",zoe+z@example.org'
    assert piece_texts(text, pieces) == ['Zoë ""Zed"" O\'Hara', "zoe+z@example.org"]
    assert {(piece.label_class, piece.entity_type) for piece in pieces} == {("PERSON_NAME", "person_full_name"), ("EMAIL", SHAPE_ID)}


def test_the_value_of_a_carrier_stands_alone_in_its_cell():
    placed = Field("Code", makers.inside("le code 482 de la carte", "482", "test"), CUE_ID)
    text, pieces = wide_render.write(Delimited(";", quote_all=False, header=True), [[placed, Field("Sexe", "F")]])
    assert text == "Code;Sexe\n482;F" and piece_texts(text, pieces) == ["482"]


def test_rows_with_other_columns_get_empty_cells():
    first = [Field("Name", whole("Ana Ruiz", "test"), "person_full_name"), Field("Tel", "111"), Field("Tel", "222")]
    second = [Field("Tel", "333"), Field("City", "Lugo")]
    text, pieces = wide_render.write(Delimited(",", quote_all=False, header=True), [first, second])
    assert text == "Name,Tel,Tel,City\nAna Ruiz,111,222,\n,333,,Lugo"
    assert piece_texts(text, pieces) == ["Ana Ruiz"]
    text, _ = wide_render.write(Json("snake", False, None, True, False, False, True, "null", False), [first])
    assert text == '{"name":"Ana Ruiz","tel":111,"tel_2":222}'


def test_one_record_on_a_table_layout_is_the_head_of_the_document_and_no_table():
    """Lead decision D23. Pilot 3: a lab report, a vaccination record and a parking invoice showed a "field | value" box in place of the rows
    that the document promises (fr-000026, pt-000030, it-000040), and a short record stood as a table of one row. One record on a table
    layout is written as field lines, in the order of the sheet; the writer writes the table of the document."""
    record = [Field(f"Field {number:02d}", f"value-{number:02d}") for number in range(12)]
    for size in (3, 12):
        for seed in range(60):
            text = wide_render.render(random.Random(seed), "table", [record[:size]], "fr")[0]
            lines = text.split("\n")
            assert [re.fullmatch(r"(Field \d\d) ?: (value-\d\d)", line).groups() for line in lines] == [(field.label, field.text) for field in record[:size]], text
            assert wide_render.is_head("table", text) and not wide_render.is_head("form", text)


def test_a_table_holds_one_row_per_record_and_never_rows_of_label_and_value():
    """Lead decision D23: every record of the sheet is a row of the table, under one header row at most."""
    rng = random.Random("rows")
    for _ in range(300):
        size = rng.randint(2, 8)
        records = [[Field("E-mail", whole(f"anna{row}@example.org", "test"), SHAPE_ID), Field("Statut", f"actif-{row}"), Field("Ville", f"Lyon-{row}")] for row in range(size)]
        style = wide_render.draw(rng, "table", records, "fr")
        text, pieces = wide_render.write(style, records)
        rows = [line for line in text.split("\n") if "@example.org" in line]
        assert len(rows) == size == len(pieces) and all(f"actif-{row}" in line and f"Lyon-{row}" in line for row, line in enumerate(rows)), text
        assert text.count("E-mail") == style.labelled() and not wide_render.is_head("table", text), text


def test_fixed_width_columns_are_aligned():
    records = [[Field("Name", whole("Ana Ruiz", "test"), "person_full_name"), Field("Qty", "7"), Field("City", "Lugo")],
               [Field("Name", whole("Bartolomé Díaz", "test"), "person_full_name"), Field("Qty", "120"), Field("City", "")]]
    text, pieces = wide_render.write(FixedWidth(gutter=2, slack=0, ruler="dashes", header=True, right_numbers=True), records)
    assert text.split("\n") == ["Name            Qty  City", "--------------  ---  ----", "Ana Ruiz          7  Lugo", "Bartolomé Díaz  120"]
    assert piece_texts(text, pieces) == ["Ana Ruiz", "Bartolomé Díaz"]
    records = [[Field("E-mail", whole("a@example.org", "test"), SHAPE_ID), Field("Copy", whole("b@example.org", "test"), SHAPE_ID)]]
    text, _ = wide_render.write(FixedWidth(gutter=0, slack=1, ruler="scale", header=False, right_numbers=False), records)
    assert text.split("\n") == ["....+....1....+....2....+...", "a@example.org b@example.org"]


GENERIC_WORDS = re.compile(r"\b(?:records?|entry|items?|results|details|attributes|profile|data|field|value|" + "|".join(
    word for pairs in wide_render._RECORD_WORDS.values() for pair in pairs for word in pair) + r"|champ|valeur|campo|valor|valore|feld|wert)\b", re.IGNORECASE)


def one_record() -> list[list[Field]]:
    return [[Field("E-mail", whole("anna@example.org", "test"), SHAPE_ID), Field("Statut", "actif"), Field("Ville", "Lyon"), Field("Note", "x")]]


@pytest.mark.parametrize("layout", ["json", "xml", "config", "payload", "form", "key_value", "table"])
def test_a_block_of_one_record_brings_no_container_of_its_own(layout):
    """Pilot 2, blind reader: 35 of 120 documents had a block that did not fit its file. '<ficha>', '<voce>', 'record', 'enregistrement'
    inside 'enregistrement', '[record]' in an ini file, 'scheda.ghToken=' in an env file, an English '<attributes>' group, 'Record 1',
    a 'Field | Value' header. One record holds its fields and nothing else: the writer names the key or the element around it."""
    rng = random.Random(f"no container {layout}")
    record = one_record()
    for lang in LANGUAGES:
        for _ in range(150):
            style = wide_render.draw(rng, layout, record, lang)
            text, _ = wide_render.write(style, record)
            if isinstance(style, (Hl7, VCard, Ldif, UrlEncoded)):  # message formats with names of their own
                continue
            assert not GENERIC_WORDS.search(text if not isinstance(style, Xml) else re.sub(r"\A<[^>]+>|</[^>]+>\Z", "", text)), (text, style)
            if isinstance(style, Json):
                assert list(json.loads(text)) == wide_render._keys(record[0], style.keys)
            elif isinstance(style, Yaml):
                assert list(yaml.load(text, Loader=yaml.BaseLoader)) == wide_render._keys(record[0], style.keys)
            elif isinstance(style, Xml):
                root = ET.fromstring(text)
                assert [child.tag for child in root] == wide_render._keys(record[0], style.keys) and not root.attrib and not any(len(child) for child in root)
            elif isinstance(style, Config):
                assert not style.section and len(text.split("\n")) == len(record[0])


def test_no_brackets_around_the_values_of_a_form():
    """wide_pilot2-de-000151, es-000127: every value of a form section in [square brackets] or between bars."""
    rng = random.Random("no box")
    record = one_record()
    for layout in ("form", "key_value"):
        for _ in range(300):
            style = wide_render.draw(rng, layout, record, "es")
            text, _ = wide_render.write(style, record)
            assert "[" not in text and (style.frame or "|" not in text), text


def test_the_rows_of_several_records_are_named_in_the_language_of_the_document():
    """wide_pilot2-pt-000004, pt-000118: keys of two languages in one block. Half of the blocks took their neutral words from English."""
    rng = random.Random("row names")
    records = one_record() * 3
    for lang in LANGUAGES:
        singular, plural = ({pair[index] for pair in wide_render._RECORD_WORDS[lang]} for index in (0, 1))
        for _ in range(100):
            style = wide_render.draw(rng, "xml", records, lang)
            assert style.item.casefold().replace("_", "") in singular and style.wrapper.casefold().replace("_", "") in plural, (lang, style)
            assert style.counter.casefold() == wide_render._COUNTERS[lang]
        sections = {getattr(wide_render.draw(rng, "config", records, lang), "section", "").casefold() for _ in range(100)} - {""}
        assert sections and sections <= singular, (lang, sections)


ENGLISH_WORDS = re.compile(r"record|entr(?:y|ies)|item|seq\b|/submit|/search|/form/save|/lookup|list\b", re.IGNORECASE)
LOCAL_WORDS = re.compile("|".join(word for lang, pairs in wide_render._RECORD_WORDS.items() if lang != "en" for pair in pairs for word in pair if word != "element")
                         + r"|/envoi|/recherche|/formulaire|/enviar|/buscar|/formulario|/consulta|/absenden|/suche|/formular|/invia|/cerca|/modulo|/pesquisa", re.IGNORECASE)


@pytest.mark.parametrize("layout", ["xml", "config", "payload"])
def test_the_words_of_a_block_have_the_language_of_its_keys(layout):
    """Lead decision D18: one key language per block. Pilot 3: '<elemento>' and '<fiche>' rows around English keys, an English 'List' after
    a local word ('fichaList'), '/api/v1/records' before French fields. A block of a French document with English keys of the label lists
    names its rows, its sections and its paths in English; with French labels, in French."""
    def record(labels: tuple[str, str, str], row: int) -> list[Field]:
        return [Field(labels[0], whole(f"anna{row}@example.org", "test"), "email_address_personal"), Field(labels[1], whole(f"Anna Roux{row}", "test"), "person_full_name"),
                Field(labels[2], whole("Lyon", "test"), "city")]

    english, french = ("email", "full_name", "city"), ("courriel", "nom_complet", "ville")
    assert all(tuple(key.split("_")) in wide_render._english_labels(entity_type) for key, entity_type in zip(english, ("email_address_personal", "person_full_name", "city")))
    rng = random.Random(f"key language {layout}")
    for rows in (1, 3):
        for _ in range(150):
            with_english = wide_render.render(rng, layout, [record(english, row) for row in range(rows)], "fr")[0]
            with_french = wide_render.render(rng, layout, [record(french, row) for row in range(rows)], "fr")[0]
            assert not LOCAL_WORDS.search(with_english), with_english
            assert not ENGLISH_WORDS.search(re.sub(r"dc=example,dc=org|ou=people|cn=entry-\d|x-www-form-urlencoded", "", with_french)), with_french


def test_a_block_keeps_the_order_of_the_fields_of_the_sheet():
    """Lead decision D22: the sheet builder orders the fields of a record as a real form does, and a block never moves one. In pilot 3 the
    renderer moved the parts of an address to the first of them (a place of birth drew the street and the town before the identity
    numbers), and the name was the second field after the sampled target in 93.1% of the blocks."""
    def made(text: str, entity_id: str) -> Field:
        return Field(entity_id, whole(text, "test"), entity_id)

    row = [made("Ana Ruiz", "person_full_name"), made("Lisboa", "place_of_birth"), made("14999622", CUE_ID), made("Rua Augusta 12", "street_address_line"),
           made("1100-048", "postal_code_pt"), made("Porto", "city"), made("ana@example.org", SHAPE_ID), Field("Statut", "actif"), made("Quintela", "person_family_name")]
    order = [field.text for field in row]
    for layout in ("form", "key_value", "table", "csv", "json", "config"):
        for records in ([row], [row] * 3):
            for seed in range(40):
                text, _ = wide_render.render(random.Random(seed), layout, records, "pt")
                first = text[:text.index("Quintela") + 8]  # the first record, up to its last field
                assert sorted(order, key=first.index) == order, (layout, text)


def test_the_lines_of_a_value_in_one_string_are_one_piece():
    """wide_pilot3-pt-000021, en-000012, de-000078: a private key in one quoted string of a YAML file, with the two characters "\\n" for each
    line break, had one PRIVATE_KEY span per line and the escapes between the lines had no label. One string is one span; a value whose lines
    stand on lines of the file (a quoted CSV cell) keeps one piece per line."""
    lines = ["-----BEGIN PRIVATE KEY-----", "MIIEvwIBADANBgkqhkiG9w0BAQEFAASCBKkwggSlAgEAAoIBAQDlqWUpwkvcvya3", "-----END PRIVATE KEY-----"]
    starts = [0, len(lines[0]) + 1, len(lines[0]) + len(lines[1]) + 2]
    key = Made("\n".join(lines), 0, len("\n".join(lines)), "test", parts=tuple(Part(start, start + len(line), "PRIVATE_KEY", "pem_private_key") for start, line in zip(starts, lines)))
    records = [[Field("id_rsa", key, "pem_private_key"), Field("Statut", "actif")]]
    text, pieces = wide_render.write(Yaml("label", False, "  ", '"', ""), records)
    assert piece_texts(text, pieces) == ["\\n".join(lines)] and text.startswith('id_rsa: "-----BEGIN PRIVATE KEY-----\\nMIIE')
    text, pieces = wide_render.write(Json("label", False, "  ", False, False, False, False, "null", False), records)
    assert piece_texts(text, pieces) == ["\\n".join(lines)]
    text, pieces = wide_render.write(Delimited(",", quote_all=True, header=True), records)
    assert piece_texts(text, pieces) == lines  # real line breaks inside the quoted cell: a labelled piece never crosses one
    two = Made("a/b", 0, 3, "test", parts=(Part(0, 1, "EMAIL", SHAPE_ID), Part(2, 3, "EMAIL", SHAPE_ID)))
    assert piece_texts(*wide_render.write(Json("label", False, None, True, False, False, False, "null", False), [[Field("x", two, SHAPE_ID)]])) == ["a", "b"]


def test_a_markdown_table_always_has_its_header_row():
    """wide_pilot-fr-000128, es-000150: a table that starts with a row of empty cells, '|  |  |' (5 of 76 table blocks of the pilot)."""
    rng = random.Random("markdown head")
    shape = [[Field("E-mail", whole("anna@example.org", "test"), SHAPE_ID), Field("Autre e-mail", whole("otto@example.org", "test"), SHAPE_ID)]] * 3
    kinds = Counter()
    for _ in range(600):
        style = wide_render.draw(rng, "table", shape, "fr")
        if isinstance(style, Table):
            kinds[style.kind, style.header] += 1
            text, _ = wide_render.write(style, shape)
            assert not re.match(r"[| ]*\n", text), text
    assert kinds["markdown", True] > 100 and ("markdown", False) not in kinds and kinds["grid", False] > 0  # other kinds still come without a header
    with pytest.raises(ValueError, match="a markdown table needs its header row"):
        wide_render.write(Table("markdown", True, True, False, header=False), shape)


@pytest.mark.parametrize("layout", ["json", "xml", "payload", "config"])
def test_a_block_keeps_the_key_case_of_the_labels_of_the_sheet(layout):
    """wide_fix2_dry-es-000000: the camel-case cues of the sheet (fullName, customerId) stood in the JSON block as "fullname" and "customerid".
    Labels that are keys in one case keep it, in every style of the layout that writes keys in that case."""
    camel = [[Field("fullName", "Ana Ruiz"), Field("customerId", "0042"), Field("tel", "111"), Field("direccionLinea1", "Calle Mayor 3")]]
    snake = [[Field("full_name", "Ana Ruiz"), Field("customer_id", "0042"), Field("tel", "111"), Field("direccion_linea_1", "Calle Mayor 3")]]
    kept = Counter()
    for seed in range(60):
        for records in (camel, snake):
            text, _ = wide_render.render(random.Random(seed), layout, records, "es")
            kept[records is camel] += all(field.label in text for field in records[0])
            assert "fullname" not in text and "customerid" not in text, text
    least = 15 if layout == "payload" else 50  # an HL7 segment, a vCard and an LDIF entry of the layout payload have names of their own
    assert kept[True] >= least and kept[False] >= least, kept


def test_the_words_of_a_camel_case_label_are_its_words_in_every_case():
    field = Field("fullName", "Ana Ruiz")
    assert [wide_render._key(field, case) for case in ("snake", "kebab", "upper", "pascal", "camel")] == ["full_name", "full-name", "FULL_NAME", "FullName", "fullName"]
    assert wide_render._key(Field("N° SS", "1"), "snake") == "n_ss" and wide_render._key(Field("IPv4", "1"), "snake") == "ipv4"
    for key in ("partidoODepartamento", "eMail", "direccionLinea2", "nSs"):  # the keys that makers.labels_in_style writes
        assert wide_render._key(Field(key, "1"), "camel") == key and wide_render._key_case([[Field(key, "1")]]) == "camel", key
    assert wide_render._key(Field("partidoODepartamento", "1"), "kebab") == "partido-o-departamento"
    assert wide_render._key_case([[Field("fullName", "x"), Field("tel", "x")]]) == "camel" and wide_render._key_case([[Field("full_name", "x")]]) == "snake"
    assert wide_render._key_case([[Field("Full name", "x"), Field("tel", "x")]]) is None and wide_render._key_case([[Field("fullName", "x"), Field("tax_id", "x")]]) is None


def test_an_xml_block_of_a_fixed_syntax_keeps_its_tags_and_nests_their_paths():
    """Lead decision D23, sheet reading of round 4: the block of an ISO 20022 file read "<elementos><elemento><nm>..<pstcd>..<iban>", and
    on a plan of 3,000 sheets all 13 XML blocks of a fixed syntax had their tags in a key case (<endtoendid>, <CacPayeefinancialaccountCbcId>).
    With the element names of the syntax a label is the path of its element, and every name stands as it is."""
    rng = random.Random("fixed syntax")
    row = [Field("PmtId/EndToEndId", "E2E-1"), Field("Dbtr/Nm", makers.whole("Ana Diaz", "full", "Nm"), "person_full_name"),
           Field("Dbtr/PstlAdr/TwnNm", "Vigo"), Field("Dbtr/PstlAdr/AdrLine", "Rua 1"), Field("Dbtr/PstlAdr/AdrLine", "Piso 2"), Field("DbtrAcct/Id/IBAN", "ES7921000813610123456789")]
    for many in (False, True):
        for _ in range(40):
            text, pieces = wide_render.render(rng, "xml", [row] * (3 if many else 1), "es", ("DrctDbtTxInf", "PmtInf"))
            root = ET.fromstring(text.encode())
            records = list(root) if many else [root]
            assert root.tag == ("PmtInf" if many else "DrctDbtTxInf") and len(records) == (3 if many else 1) and not root.attrib
            for record in records:
                assert record.tag == "DrctDbtTxInf" and [child.tag for child in record] == ["PmtId", "Dbtr", "DbtrAcct"] and not record.attrib
                assert [child.tag for child in record.find("Dbtr/PstlAdr")] == ["TwnNm", "AdrLine", "AdrLine"]
                assert record.findtext("Dbtr/Nm") == "Ana Diaz" and record.findtext("DbtrAcct/Id/IBAN") == "ES7921000813610123456789"
            assert [text[piece.start:piece.end] for piece in pieces] == ["Ana Diaz"] * len(records)
    prefixed, _ = wide_render.render(rng, "xml", [[Field("cac:PaymentMeans/cbc:PaymentID", "RF18")]], "en", ("Invoice", "Invoices"))
    assert "<cac:PaymentMeans>" in prefixed and "<cbc:PaymentID>RF18</cbc:PaymentID>" in prefixed
    with pytest.raises(ValueError, match="no path of XML element names"):
        wide_render.render(rng, "xml", [[Field("Name of debtor", "Ana Diaz")]], "en", ("DrctDbtTxInf", "PmtInf"))
    with pytest.raises(ValueError, match="for an XML block"):
        wide_render.render(rng, "json", [row], "en", ("DrctDbtTxInf", "PmtInf"))


def test_a_block_with_a_plain_column_always_shows_its_labels():
    """Dry run of round 4: a driver log was a table without a header row, with the bare columns "7.5 | 10 | 2026-05-06T03:38:35.673Z". A cell
    that is not personal data (a quantity, a status) says nothing without its header: such a block always shows its labels."""
    rng = random.Random("plain columns")
    stamp = lambda text: Field("Time stamp", makers.whole(text, "ISO 8601", "Time stamp"), "datetime_timestamp")
    rows = [[Field("Hours", "7.5"), Field("Stops", "10"), stamp("2026-05-06T03:38:35Z")], [Field("Hours", "4"), Field("Stops", "12"), stamp("2026-05-07T06:07:34Z")],
            [Field("Hours", "8"), Field("Stops", ""), stamp("2026-05-13T21:14:01Z")]]
    only_stamps = [[row[2]] for row in rows]
    assert taxonomy.ENTITY["datetime_timestamp"].evidence == "shape"
    for layout in ("table", "csv", "fixed_width"):
        with_header = Counter(wide_render.draw(rng, layout, rows, "en").labelled() for _ in range(200))
        assert with_header == {True: 200}, (layout, with_header)
        assert Counter(wide_render.draw(rng, layout, only_stamps, "en").labelled() for _ in range(200))[False] >= 20, layout  # shapes alone may stand bare
        assert all("Hours" in wide_render.render(rng, layout, rows, "en")[0] for _ in range(50)), layout


# ---------- build round 5, wave 3: the words of a block follow the key language of the sheet (item C12 of gate G2) ----------

def keyed_record(labels: tuple[str, str], row: int = 0) -> list[Field]:
    return [Field(labels[0], whole(f"Anna Roux{row}", "test"), "person_full_name"), Field(labels[1], whole(f"85.07.30-033.{row:02d}", "test"), "be_national_register_number")]


def test_a_key_that_shows_no_language_takes_no_side():
    """Reviewer of wave 2: 42 of 150 XML blocks of another language started with a word of the document language around English keys
    ('<enregistrement><niss>...'). The key of an acronym is no English label of its type, and the old rule asked every key to be one."""
    assert wide_render._words_language([keyed_record(("full_name", "niss"))], "fr") == "en"  # one English key, one acronym
    assert wide_render._words_language([keyed_record(("nom_complet", "niss"))], "fr") == "fr"
    assert wide_render._words_language([keyed_record(("Nom complet", "NISS"))], "fr") == "fr"  # labels in words are form labels of the country
    assert wide_render._words_language([keyed_record(("nom_complet", "niss"))], "en") == "en"


def test_the_words_of_a_block_follow_the_key_language_that_the_sheet_names():
    """One key language per sheet (D18). The sheet builder knows it (WideSheet.key_language); keys that show no language (acronyms)
    cannot tell it, so render() takes it as an argument."""
    rng = random.Random("key language of the sheet")
    records = [[Field("niss", whole(f"85.07.30-033.{row:02d}", "test"), "be_national_register_number"), Field("iban", whole(f"BE68 5390 0754 70{row:02d}", "test"), "bank_account_be")]
               for row in range(3)]
    english = {word for pair in wide_render._RECORD_WORDS["en"] for word in pair}
    french = {word for pair in wide_render._RECORD_WORDS["fr"] for word in pair}
    for _ in range(60):
        for key_language, words in (("en", english), ("fr", french)):
            text, _ = wide_render.render(rng, "xml", records, "fr", key_language=key_language)
            tags = {tag.casefold().replace("_", "").replace("-", "") for tag in re.findall(r"<([A-Za-z_-]+)", text)} - {"niss", "iban"}
            assert tags and tags <= words, (key_language, text)
    with pytest.raises(ValueError, match="key language"):
        wide_render.render(rng, "xml", records, "fr", key_language="de")
