"""Value makers of the wide taxonomy: one function per entity type whose value code provides.

A maker serves one or more entity types of taxonomy.py with source "sheet" (code makes the value) or "pool"
(the value is drawn from a list that Claude Haiku or Sonnet built once). It returns a Made: the text that goes
into the document character for character, and the part of that text that becomes the labelled span.

Text and value:
- The value (Made.value) is the identifier, name or fact alone. A cue word or a field label is never inside
  the value ("MRN 00482917": the value is "00482917").
- The text is the value itself, or a carrier that holds the value exactly once: a phrase in the language of
  the document ("de nationalité belge"), a "label: value" field (Context.field), or the syntax around the
  value ("CN=Ginevra Bellandi,OU=Staff", "Authorization: Bearer ...", "ssh gbellandi@host"). A carrier is
  required when the entity type has match "placed_occurrence" or the value is shorter than
  MIN_FREE_MATCH_LENGTH: code then labels the value only inside the carrier.
- Made.cue is the cue word or field label of the chosen format, in the language of the document. For an
  entity type with evidence "cue" the document must show it in the same line, field or sentence. On a
  field or cell layout (Context.field, Context.cell) every Made has a cue: a block renderer writes it as the
  field label, the column header or the key, and the value as the field content.
- Made.parts splits the span: several labelled pieces inside the text, each with its own class (a host name
  with a person name in it, a routing number followed by an account number, the lines of an MRZ). A labelled
  piece never crosses a line break.
- Made.insert: code puts the text into the document after writing, because a writer cannot copy it exactly
  (MRZ lines, key blocks, tokens of more than about 60 characters).

Agreement inside one document: a value that a person holds once (a passport number, a login) comes from a
generator seeded by the person (common.owned), so two makers that are called for one person agree. A value
that is cut or derived from another value of the sheet (the last digits of the card, an expiry date after
the issue date) reads that value from Context.values; the maker registers the source types with after=.

Agreement inside one column: in a record set (one row per person under the same field labels) the values of
one column are written the same way. The sheet builder gives the value of the first row in Context.column. The
maker then uses the same taxonomy format (Made.format), the same field label (Made.cue) and the same way of
writing (Made.style: the date pattern, the separators, the case, the grouping of the digits). A maker that
writes a format in more than one way names the way in Made.style. When the person cannot have a value of that
format (an identity card of the old series for a person with a new card), the maker raises Unfit and the cell
stays empty.

Agreement with the document: Context.document_type is the id of the taxonomy.DocumentType of the sheet, and
Context.domain is its domain. A maker that picks an organisation, a profession, a kind of file or a field label
picks one that fits the domain (a water bill names the water company and not a court; a device inventory has no
"Applicant name"). The contact data of an organisation (its e-mail address, its website, its domain) is made
from the name of the organisation that the sheet already holds (Context.values, registered with after=).
Context.label_style is the way every field label of the sheet is written: "words" (Date of birth), "snake"
(date_of_birth) or "camel" (dateOfBirth). A maker takes its field label from common.field_label, which writes
it in this style, so that one form or one file never mixes the styles. A key is a key that a schema holds: a
key of the label list of the entity type, never a long form label turned into a key (clabeDe18Digitos). A file
of a country that does not speak English has English keys (date_of_birth, the most common case) or keys of its
own language (fecha_nacimiento): Context.english_keys says which one a sheet takes. Every key of a sheet has that one
language (the lead's decision D18): a maker raises Unfit when the lists give no key of it, and the sheet builder takes
no value whose key shows the other language (common.key_language).
Context.role is the role of the person in the document, in the words of the scene of the document type ("the
ward doctor who signs the letter"): a number or a title that follows the profession reads it.

Agreement of places: every place value of a person (the street line, the unit, the postal code, the town, the
district or county, the region or state, the country of residence) is a part of the one home of the person
(common.home). A maker never draws a second place for the same person.

Agreement of dates: a sheet writes every full date in digits in one pattern (Context.date_style, one of DATE_STYLES:
the order of day, month and year, the separator, and day and month with two digits or as short as they are). A maker
writes such a date with common.numeric_date, never with a pattern of its own. A date with the month in words may stand
beside it. A machine syntax keeps its own shape (the zone of a passport, an HL7 field, the time stamp of a log line).
Outside a sheet (date_style "") a maker draws a pattern of the country (common.date_styles_for), and
common.numeric_date writes the usual pattern of the country. A two-digit year is a choice of the maker; the ISO pattern
has none (Unfit).

Makers use only the random.Random they are given, so that a seed gives the same sheets again.
"""

from __future__ import annotations

import datetime
import importlib
import itertools
import random
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Callable

from .. import taxonomy

# The modules that register makers. load_all() imports them.
MODULES = ("government", "registry_finance", "contact", "tech", "pooled")
# Layouts whose values stand in "label: value" lines: a carrier of the form "label: value" fits.
FIELD_LAYOUTS = frozenset({"form", "key_value", "config"})
# Layouts whose values stand in cells or under keys, apart from their label. Code renders these as a block.
CELL_LAYOUTS = frozenset({"table", "csv", "json", "xml", "fixed_width", "payload"})
# The ways of writing the field labels of one sheet: Date of birth, date_of_birth, dateOfBirth.
LABEL_STYLES = ("words", "snake", "camel")
# The patterns of a full date in digits: DD and MM have two digits, D and M are as short as the number.
DATE_STYLES = ("DD/MM/YYYY", "D/M/YYYY", "DD.MM.YYYY", "D.M.YYYY", "DD-MM-YYYY", "MM/DD/YYYY", "M/D/YYYY", "MM-DD-YYYY", "YYYY-MM-DD")
KEY_LABEL = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)+|[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)+")  # a label that is a key: date_of_birth, dateOfBirth, ipv6Address
_LABEL_BRACKET = re.compile(r"\([^)]*\)")  # "Né(e) le", "Date of birth (DD/MM/YYYY)": a key leaves the bracket out
# A word of a key: letters with the digits that follow them (ipv6, sha256, line2), or a number alone ("IBAN 2" is iban_2).
_LABEL_WORD = re.compile(r"[A-Z]+(?![a-z])\d*|[A-Z]?[a-z]+\d*|\d+")
# Names that are one word of a key, though they hold a capital letter or a hyphen inside: IPv6, "IP v6" and ip_v6 are ipv6 (not i_pv_6), WhatsApp is
# whatsapp, E-Mail and e_mail are email, Wi-Fi is wifi. A name starts where a word starts: "ApiCloud" holds no iCloud.
_ONE_WORD = re.compile(r"(?:(?<![a-zA-Z])|(?<=[a-z])(?=[A-Z]))(?i:ip[-_ ]?v(?=\d)|whats[-_]?app|git[-_]?hub|git[-_]?lab|pay[-_]?pal|linked[-_]?in|you[-_]?tube|tik[-_]?tok|"
                       r"icloud|oauth|send[-_]?grid|javascript|e[-_]?mail|wi[-_]?fi)")
# A key writes a German umlaut with two letters (geaendert_am, not geandert_am). The Spanish "ü" of "güe" and "güi" is a plain "u".
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
_SPANISH_DIAERESIS = re.compile(r"(?<=[gG])ü(?=[eiEI])")


class Unfit(Exception):
    """The person or the other values of this sheet do not fit the entity type (an age of an infant for an
    adult, an employment date for a child). The sheet builder picks another entity type."""


@dataclass(frozen=True)
class Person:
    """The invented person a value belongs to. Numbers that are derived from a person use these fields."""

    given: str
    family: str
    sex: str  # "F" or "M"
    birth: datetime.date
    birth_place: dict  # an entry of the place pool of the country: city, postcode, region


@dataclass(frozen=True)
class Part:
    """A labelled piece of a Made: text[start:end] is a span of this class and entity type."""

    start: int
    end: int
    label_class: str
    entity_type: str


@dataclass(frozen=True)
class Made:
    """A value for a sheet: the text for the document and the labelled part text[start:end]."""

    text: str
    start: int
    end: int
    format: str  # the description of the taxonomy format that was used; a short name of the form when the taxonomy lists none
    cue: str = ""  # the cue word or field label that goes with the value, in the language of the document
    # when set: the labelled pieces, in place of one span. A maker puts them inside text[start:end] (make checks it). The heading
    # value of wide_sheets._heading_name is built without make and has one piece before start: the job noun of its title.
    parts: tuple[Part, ...] = ()
    insert: bool = False  # code inserts the text after writing
    style: str = ""  # the way of writing inside the format, when the maker has more than one (a date pattern, the separators)

    @property
    def value(self) -> str:
        return self.text[self.start:self.end]


@dataclass(frozen=True)
class Context:
    """What a maker knows about the document it makes a value for."""

    lang: str  # en, fr, es, de, it, pt
    country: str  # a key of taxonomy.COUNTRY_KEYS
    layout: str  # one of taxonomy.LAYOUTS
    person: Person
    pools: dict  # the pools of the country, as train_sheets.load_pools() gives them
    today: datetime.date  # the date of the document
    values: Mapping[str, Made] = field(default_factory=dict)  # entity type id -> the value this person already has on this sheet
    column: Mapping[str, Made] = field(default_factory=dict)  # entity type id -> the value of the first row of the record set
    document_type: str = ""  # id of the taxonomy.DocumentType of the sheet; "" for a value that is made outside a sheet
    label_style: str = "words"  # one of LABEL_STYLES: how every field label of the sheet is written
    date_style: str = ""  # one of DATE_STYLES: how every full date in digits of the sheet is written; "" for a value that is made outside a sheet
    english_keys: bool = False  # the keys of the sheet are English; else every key is of the document language
    role: str = ""  # the role of the person in the document, as the scene of the document type words it; "" when the sheet gives the person none

    def __post_init__(self) -> None:
        if self.date_style and self.date_style not in DATE_STYLES:
            raise ValueError(f"{self.date_style!r} is not a date style")

    @property
    def domain(self) -> str:
        """The key of the taxonomy.Domain of the document; "" for a value that is made outside a sheet."""
        return taxonomy.DOCUMENT[self.document_type].domain if self.document_type else ""

    @property
    def field(self) -> bool:
        return self.layout in FIELD_LAYOUTS

    @property
    def cell(self) -> bool:
        return self.layout in CELL_LAYOUTS


Maker = Callable[[random.Random, Context], Made]
Serves = Callable[[str, str], bool]  # (country, language of the document) -> the maker can make a value
MAKERS: dict[str, Maker] = {}
SERVES: dict[str, Serves] = {}
AFTER: dict[str, tuple[str, ...]] = {}  # entity type id -> the entity types it reads from Context.values


def whole(value: str, format: str, cue: str = "") -> Made:
    """A value that is its own text."""
    return Made(value, 0, len(value), format, cue)


def inside(carrier: str, value: str, format: str, cue: str = "") -> Made:
    """A value inside its carrier. The carrier must hold the value exactly once."""
    if carrier.count(value) != 1:
        raise ValueError(f"carrier {carrier!r} must hold the value {value!r} exactly once")
    start = carrier.index(value)
    return Made(carrier, start, start + len(value), format, cue)


def _joined_letters(words: list[str]) -> list[str]:
    """The words of a key with each run of single letters as one word: c, u, i, l -> cuil; sexe, a, l, etat -> sexe, al, etat."""
    joined: list[str] = []
    for alone, run in itertools.groupby(words, key=lambda word: len(word) == 1 and word.isalpha()):
        joined += ["".join(run)] if alone else list(run)
    return joined


def _in_style(label: str, style: str) -> str:
    """One field label in a label style. A key keeps its words: dateOfBirth <-> date_of_birth <-> Date of birth. In a key, letters that
    stand alone one after the other are one word ("C.U.I.L." is cuil, "Sexe à l'état civil" is sexeAlEtatCivil): a key of single letters
    reads back as other words (cUIL as c + uil), and a label in a style must be the same when it is written in the style again."""
    if style == "words" and not KEY_LABEL.fullmatch(label):
        return label
    plain = _SPANISH_DIAERESIS.sub("u", _LABEL_BRACKET.sub("", label)).translate(_UMLAUTS)
    plain = _ONE_WORD.sub(lambda name: " " + re.sub("[-_ ]", "", name.group()).lower(), unicodedata.normalize("NFKD", plain).encode("ascii", "ignore").decode())
    words = [word.lower() for word in _LABEL_WORD.findall(plain)]
    if not words:
        raise ValueError(f"the field label {label!r} has no word to make a key of")
    if style == "words":
        return " ".join(words).capitalize()
    words = _joined_letters(words)
    return "_".join(words) if style == "snake" else words[0] + "".join(word.capitalize() for word in words[1:])


def labels_in_style(labels: Sequence[str], style: str) -> tuple[str, ...]:
    """The field labels of a list that a sheet of this label style can show (Context.label_style).

    "words": the labels of the list that are not keys. "snake" and "camel": the keys of the list, written in the style.
    When the list has no label of the wanted kind, every label is written in the style ("Date de naissance" becomes
    date_de_naissance or dateDeNaissance; the key api_key becomes "Api key").
    """
    if style not in LABEL_STYLES:
        raise ValueError(f"{style!r} is not a label style")
    keys = [label for label in labels if KEY_LABEL.fullmatch(label)]
    fitting = keys if style != "words" else [label for label in labels if label not in keys]
    return tuple(dict.fromkeys(_in_style(label, style) for label in fitting or labels))


def maker(*entity_type_ids: str, serves: Serves | None = None, after: tuple[str, ...] = ()) -> Callable[[Maker], Maker]:
    """Register a function as the maker of these entity types.

    serves: where the maker works, when that is less than every country of the entity type in every language.
    after: the entity types whose sheet value the maker reads from Context.values when the sheet has one.
    """

    def register(function: Maker) -> Maker:
        for entity_type_id in entity_type_ids:
            if taxonomy.ENTITY[entity_type_id].source == "annotator":
                raise ValueError(f"{entity_type_id}: an annotator entity type has no maker")
            if taxonomy.status(entity_type_id) == "planned":
                raise ValueError(f"{entity_type_id}: a planned entity type has no maker")
            if entity_type_id in MAKERS:
                raise ValueError(f"{entity_type_id}: a second maker")
            MAKERS[entity_type_id] = function
            if serves is not None:
                SERVES[entity_type_id] = serves
            if after:
                AFTER[entity_type_id] = after
        return function

    return register


def load_all() -> None:
    """Import every maker module, so that MAKERS is complete."""
    for module in MODULES:
        importlib.import_module(f"{__name__}.{module}")


def serves(entity_type_id: str, country: str, lang: str) -> bool:
    """True if make() can give a value of this entity type for a document of this country and language."""
    entity_type = taxonomy.ENTITY[entity_type_id]
    if entity_type.countries and country not in entity_type.countries:
        return False
    return SERVES[entity_type_id](country, lang) if entity_type_id in SERVES else True


def pieces(entity_type_id: str, made: Made) -> tuple[Part, ...]:
    """The labelled pieces of a Made: its parts, or the one span of the entity type."""
    return made.parts or (Part(made.start, made.end, taxonomy.ENTITY[entity_type_id].label_class, entity_type_id),)


def make(entity_type_id: str, rng: random.Random, context: Context) -> Made:
    """Make one value of an entity type and check that it follows the rules of this module."""
    entity_type = taxonomy.ENTITY[entity_type_id]
    if not serves(entity_type_id, context.country, context.lang):
        raise ValueError(f"{entity_type_id}: not served for {context.country} in {context.lang}")
    made = MAKERS[entity_type_id](rng, context)
    value = made.value
    if not value or value != value.strip():
        raise ValueError(f"{entity_type_id}: the value {value!r} is empty or has white space at an end")
    if made.text.count(value) != 1:
        raise ValueError(f"{entity_type_id}: the text {made.text!r} must hold the value {value!r} exactly once")
    placed = entity_type.match == "placed_occurrence" or len(value) < taxonomy.MIN_FREE_MATCH_LENGTH
    if placed and made.text == value:
        raise ValueError(f"{entity_type_id}: the value {value!r} needs a carrier")
    if (context.field or context.cell) and not made.cue:
        raise ValueError(f"{entity_type_id}: a value on the layout {context.layout} needs a cue (the field label)")
    if (context.field or context.cell) and made.cue not in labels_in_style([made.cue], context.label_style):
        raise ValueError(f"{entity_type_id}: the field label {made.cue!r} is not written in the label style {context.label_style!r} of the sheet")
    if made.cue and made.cue != made.cue.strip():
        raise ValueError(f"{entity_type_id}: the cue {made.cue!r} has white space at an end")
    end = made.start
    for part in made.parts:
        piece = made.text[part.start:part.end]
        if not (end <= part.start < part.end <= made.end) or piece != piece.strip() or "\n" in piece:
            raise ValueError(f"{entity_type_id}: the part {piece!r} is out of order, outside the value, or holds white space at an end or a line break")
        if taxonomy.ENTITY[part.entity_type].label_class != part.label_class:
            raise ValueError(f"{entity_type_id}: the part {piece!r} names the class {part.label_class}, not the class of {part.entity_type}")
        end = part.end
    if not made.parts and "\n" in value:
        raise ValueError(f"{entity_type_id}: a value with a line break needs one part per line")
    first = context.column.get(entity_type_id)
    if first is not None and (made.format, made.cue, made.style) != (first.format, first.cue, first.style):
        raise ValueError(f"{entity_type_id}: {(made.format, made.cue, made.style)} is not written like the first row of its column {(first.format, first.cue, first.style)}")
    return made
