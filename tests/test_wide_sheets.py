"""Tests of the sheet builder of the wide generator (src/piily/synth/wide_sheets.py). No network and no model call.

Two sets are built once for the module: 600 sheets per language (the rules of one sheet; about 15 seconds) and 5,000 per
language (the plan of the first full set; about 2 minutes).
"""

import csv
import datetime
import hashlib
import io
import itertools
import json
import os
import random
import re
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from piily.synth import makers, taxonomy, train_sheets, wide_annotate, wide_render, wide_sheets, wide_write
from piily.synth.makers import common, registry_finance
from piily.synth.wide_types import WideSheet, read_sheets, write_sheets

PER_LANG, PLAN_PER_LANG, SEED = 600, 5000, 11
PAIRS_UNDER_90_MOST = 70  # pairs of a class with its own floor and a language under 90% of the target, in a plan of 5,000 sheets per language
LANGUAGE = {country: lang for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
SRC = str(Path(wide_sheets.__file__).resolve().parents[2])
# Block layouts that write a value with other characters than its own (an escape, a quote that is doubled, URL-encoding).
ESCAPING = {"json", "xml", "payload", "csv", "config", "table"}
# Classes without a sheet value in a language: every entity type is planned or comes from the annotator pass. AMOUNT always. Before the
# makers and the pools of build round 5, wave 2, also the classes of MAY_LACK_A_SHEET_VALUE in some languages (SUBSTANCE_USE in all six,
# DRIVING_LICENCE_NUMBER in es, RESIDENCE_PERMIT in de and it, SOCIAL_SECURITY_NUMBER in it). The state after the wave and the label
# run is pinned in tests/test_joint_sampler.py.
NO_SHEET_VALUE = {lang: {name for name in taxonomy.CLASS if not any(taxonomy.ENTITY[type_id].label_class == name for type_id in wide_sheets.served_types(lang))}
                  for lang in taxonomy.LANGUAGE_COUNTRIES}
MAY_LACK_A_SHEET_VALUE = {"AMOUNT", "SUBSTANCE_USE", "DRIVING_LICENCE_NUMBER", "RESIDENCE_PERMIT", "SOCIAL_SECURITY_NUMBER"}


def is_twin(value) -> bool:
    """True for the twin without a label of a value of the sheet (taxonomy.TWINS)."""
    return not value.pieces and taxonomy.TWINS.get(value.entity_type) == value.name.split(";")[0]


def is_message_number(value, sheet: WideSheet) -> bool:
    """True for a plain number of a bank or trade message (wide_sheets.MESSAGE_NUMBERS)."""
    return not value.pieces and sheet.document_type in wide_sheets.MESSAGE_NUMBER_COUNTS and value.name.endswith(wide_sheets.MESSAGE_NUMBER_NOTE)


@pytest.fixture(scope="module")
def sheets() -> list[WideSheet]:
    return wide_sheets.build_sheets("unit", PER_LANG, SEED)


@pytest.fixture(scope="module")
def plan(sheets) -> dict:
    return wide_sheets.plan(sheets, PER_LANG)


@pytest.fixture(scope="module")
def big_plan() -> dict:
    return wide_sheets.plan(wide_sheets.build_sheets("plan", PLAN_PER_LANG, SEED), PLAN_PER_LANG)


def layout_of(sheet: WideSheet) -> str:
    return taxonomy.DOCUMENT[sheet.document_type].layout


def classes_of(sheet: WideSheet) -> set[str]:
    return {piece.label_class for value in sheet.values for piece in value.pieces}


def has_masked_value(sheet: WideSheet) -> bool:
    return any(taxonomy.masked_by_default(label_class) for label_class in classes_of(sheet))


def names_someone(sheet: WideSheet) -> bool:
    """True if the document type of the sheet lists a name of a person. A sheet of another type (a config file, a log) lists no person."""
    return any(taxonomy.ENTITY[type_id].label_class == "PERSON_NAME" for type_id in taxonomy.DOCUMENT[sheet.document_type].entity_types)


def is_structured(sheet: WideSheet) -> bool:
    return layout_of(sheet) in wide_sheets.STRUCTURED_LAYOUTS


def is_itemised(sheet: WideSheet) -> bool:
    """True for a table or a CSV file about one person: its rows are the items of that person."""
    return wide_sheets._is_itemised(taxonomy.DOCUMENT[sheet.document_type])


def of_the_document(value, sheet: WideSheet) -> bool:
    """True for the signature and the date of the document, for the organisation in the heading of a form that is anonymous by nature and
    for the references of the head of a file: they stand outside the record of the person."""
    if value.entity_type in wide_sheets.ORGANISATION_TYPES and sheet.document_type in wide_sheets.ANONYMOUS_DOCUMENTS:
        return True
    if value.cue in registry_finance.HEAD_REFERENCES.get(sheet.document_type, ()):
        return True  # the id of the message and of the batch stand in the head of a payment file (lead decision B12)
    return value.entity_type == "person_signature_block" or value.entity_type == "date_event" and value.cue.casefold() in wide_sheets.DOCUMENT_DATE_LABELS


def records_of(sheet: WideSheet) -> int:
    """The records of the block of a sheet: the most values that one of its columns holds."""
    return max((len(values) for values in columns_of(sheet).values()), default=0)


def shape(text: str) -> str:
    """The shape of a value: each run of digits is a 9, each run of letters an a."""
    return re.sub(r"[^\W\d_]+", "a", re.sub(r"\d+", "9", text))


def columns_of(sheet: WideSheet) -> dict[tuple[str, str], list]:
    """The columns of the block of a sheet: (entity type, field label) -> its values. A column of a record set holds two values or more."""
    columns = defaultdict(list)
    for value in sheet.values:
        if value.block and value.pieces:
            columns[value.entity_type, value.cue].append(value)
    return columns


def age_of(sheet: WideSheet, person: int) -> int:
    birth, today = datetime.date.fromisoformat(sheet.persons[person].birth), datetime.date.fromisoformat(sheet.date)
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


# ---------- the format of a sheet ----------

def test_the_writer_side_accepts_every_sheet(sheets):
    for sheet in sheets:
        wide_write.check_sheet(sheet)


def test_every_value_follows_the_sheet_format(sheets):
    for sheet in sheets:
        keys = [value.key for value in sheet.values] + [block.key for block in sheet.blocks]
        assert len(set(keys)) == len(keys)
        for value in sheet.values:
            entity, end = taxonomy.ENTITY[value.entity_type], 0
            for piece in value.pieces:
                text = value.text[piece.start:piece.end]
                assert end <= piece.start < piece.end <= len(value.text) and text == text.strip() and "\n" not in text, (sheet.id, value)
                assert taxonomy.ENTITY[piece.entity_type].label_class == piece.label_class
                end = piece.end
            if not value.pieces:  # a look-alike
                assert value.match == "every_occurrence" and not value.forms and not value.insert and value.person is None
                continue
            # final step, item 5: the form of payment of a reservation is the one value that is placed although its entity type is not
            placed_form = value.entity_type == "payment_card_number" and value.format == registry_finance.FOP_CARD_FORMAT
            assert value.match == ("placed_occurrence" if placed_form else entity.match) and value.name == entity.name
            assert value.person is None or 0 <= value.person < len(sheet.persons)
            if wide_write.is_placed(value) and wide_write.is_written(value):
                # (lead decision B16: the unit of an address stands alone under the tag of a file of a fixed syntax; the tag line is its carrier)
                assert wide_write.has_carrier(value) or wide_write.under_its_tag(sheet, value) and value.entity_type in wide_sheets.TAG_CARRIED, (sheet.id, value)
            # the cue of a block value is its field label; a document number in the place of its name has no cue (decision D40 N2)
            in_place = wide_sheets.IN_PLACE_VARIATION in sheet.writer_variations and value.pieces[0].label_class in wide_sheets.IN_PLACE_CLASSES
            if entity.evidence == "cue" and not in_place or value.block is not None:
                assert value.cue, (sheet.id, value)
            if value.forms:
                assert {piece.label_class for piece in value.pieces} == {"PERSON_NAME"}
            assert not (value.insert and value.block)


def test_the_sheet_date_is_the_today_of_the_makers(sheets):
    """No value of a person is dated after the document: the birth of each person is before the date of the sheet."""
    for sheet in sheets:
        assert all(person.birth < sheet.date for person in sheet.persons)
        assert sheet.words >= 4 and sheet.writer in wide_write.ALLOWED_MODELS
        # the topic is the scene of the document type: what it says, who writes it and where; running text also has a register
        scene = taxonomy.SCENE[sheet.document_type]
        assert sheet.topic.startswith(f"{scene.topic} Written by: {scene.writer}. Where: {scene.place}."), sheet.id
        assert ("Register: " in sheet.topic) == (layout_of(sheet) in wide_sheets.REGISTER_LAYOUTS), sheet.id


def parse(layout: str, text: str) -> None:
    """Read a block with the parser of its format; raises when the block is not well formed."""
    if layout == "xml":
        ET.fromstring(wide_write.with_prefixes_bound(text).encode())
    elif layout == "json":
        try:
            json.loads(text)
        except json.JSONDecodeError:  # JSON Lines
            for line in text.splitlines():
                json.loads(line)
    elif layout == "csv":
        delimiter = max(",;\t|", key=text.splitlines()[0].count) if any(sign in text.splitlines()[0] for sign in ",;\t|") else ","
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
        assert len({len(row) for row in rows}) == 1, text


def test_blocks_hold_their_values_and_parse(sheets):
    blocks = Counter()
    for sheet in sheets:
        layout = layout_of(sheet)
        assert bool(sheet.blocks) or layout not in wide_sheets.BLOCK_LAYOUTS, sheet.id
        assert not sheet.blocks or layout not in wide_sheets.WRITTEN_CELL_LAYOUTS, sheet.id  # a message format: the writer writes its syntax
        for block in sheet.blocks:
            blocks[layout] += 1
            assert block.layout == layout and layout in wide_sheets.BLOCK_LAYOUTS | makers.FIELD_LAYOUTS
            parse(layout, block.text)
            end = 0
            for piece in block.pieces:
                assert end <= piece.start < piece.end <= len(block.text) and "\n" not in block.text[piece.start:piece.end]
                end = piece.end
            inside = [value for value in sheet.values if value.block == block.key and value.pieces]
            on_sheet = [(piece.label_class, piece.entity_type, value.text[piece.start:piece.end]) for value in inside for piece in value.pieces]
            in_block = [(piece.label_class, piece.entity_type, block.text[piece.start:piece.end]) for piece in block.pieces]
            # the block holds the pieces of the sheet in the order of a real record (the lead's decision D22); a key of several lines that
            # the block writes on one line with a written "\n" is one piece there (wide_render)
            keys = lambda pieces: sorted(piece[:2] for piece in pieces if piece[0] != "PRIVATE_KEY")
            assert keys(in_block) == keys(on_sheet) and {piece[:2] for piece in in_block} == {piece[:2] for piece in on_sheet}, sheet.id
            assert layout in ESCAPING or sorted(in_block) == sorted(on_sheet), sheet.id
            assert all(value.text in block.text for value in sheet.values if value.block == block.key and not value.pieces) or layout in ESCAPING
        if layout in wide_sheets.BLOCK_LAYOUTS and not is_itemised(sheet):
            # outside the block of a table or a file: a value with a line break, and beside one record the signature and the date of the document
            outside = [value for value in sheet.values if value.pieces and value.block is None and "\n" not in value.text]
            in_head = [value for value in outside if value.cue in registry_finance.HEAD_REFERENCES.get(sheet.document_type, ())]
            assert all(of_the_document(value, sheet) for value in outside) and (len(outside) == len(in_head) or records_of(sheet) == 1), sheet.id
    assert set(blocks) == wide_sheets.BLOCK_LAYOUTS | makers.FIELD_LAYOUTS


def styles_of(cue: str) -> set[str]:
    """The label styles that a field label is written in. A label without a word ("†") has no key form."""
    styles = set()
    for style in makers.LABEL_STYLES:
        try:
            styles |= {style} if cue in makers.labels_in_style([cue], style) else set()
        except ValueError:
            pass
    return styles


def test_a_sheet_writes_its_field_labels_in_one_style(sheets):
    """The pilot: "First:", "lastName:" and "fullName:" on one form. Every field label of a sheet is written in one of makers.LABEL_STYLES:
    in words on a form and a table, in words or as keys (date_of_birth, dateOfBirth) in a data file."""
    by_style = Counter()
    for sheet in sheets:
        layout = layout_of(sheet)
        if layout not in makers.FIELD_LAYOUTS | makers.CELL_LAYOUTS:
            continue
        cues = [value.cue for value in sheet.values if value.cue]
        shared = set(makers.LABEL_STYLES).intersection(*map(styles_of, cues))
        assert shared, (sheet.id, cues)
        only_keys = shared <= {"snake", "camel"}
        assert not only_keys or layout in wide_sheets.KEY_LABEL_LAYOUTS, (sheet.id, cues)  # a paper form and a table name their fields in words
        by_style[layout in wide_sheets.PROGRAM_LAYOUTS, "keys" if only_keys else "words"] += 1
    assert by_style[True, "keys"] > by_style[True, "words"] > 0  # a file that a program writes has keys most often
    assert by_style[False, "words"] > by_style[False, "keys"] > 0
    assert all(abs(sum(weights) - 1) < 1e-9 and len(weights) == len(makers.LABEL_STYLES) for weights in wide_sheets.LABEL_STYLES.values())


def test_the_makers_get_the_document_type_and_the_label_style_of_the_sheet(monkeypatch):
    """The makers fit a value to its document only when the sheet builder says what the document is (Context.document_type), and
    makers.make() refuses a field label that is not written in the label style of the sheet."""
    seen = []
    make = makers.make
    monkeypatch.setattr(makers, "make", lambda type_id, rng, context: seen.append(context) or make(type_id, rng, context))
    quota, pools = wide_sheets.Quota.of("en", 100, {}), train_sheets.load_pools()["US"]
    drafts = [wide_sheets._Draft(random.Random(seed), quota, "US", taxonomy.DOCUMENT["recruitment_application_form"], "named", pools, wide_sheets.WORKING)
              for seed in range(30)]
    for draft in drafts:
        draft.fill()
    assert {context.document_type for context in seen} == {"recruitment_application_form"} and {context.domain for context in seen} == {"recruitment"}
    assert {draft.label_style for draft in drafts} == set(makers.LABEL_STYLES)  # a JSON file: words, snake or camel
    by_draft = defaultdict(set)
    for context in seen:
        by_draft[id(context.pools), context.today, context.person.birth].add((context.label_style, context.date_style))
    assert all(len(styles) == 1 for styles in by_draft.values())
    # one pattern for every full date in digits of a sheet (the lead's decision D13): a pattern of the country, the same in every call
    assert {context.date_style for context in seen} <= set(common.date_styles_for("US", "json")) <= set(makers.DATE_STYLES)
    assert {draft.date_style for draft in drafts} >= {"MM/DD/YYYY", "YYYY-MM-DD"}
    monkeypatch.setattr(makers, "make", make)
    person = wide_sheets.Person("Ada", "Lovelace", "F", datetime.date(1990, 5, 1), pools["place"][0])
    form = makers.Context("en", "US", "form", person, pools, datetime.date(2025, 3, 4), document_type="recruitment_application_form")
    monkeypatch.setitem(makers.MAKERS, "person_given_name", lambda rng, context: makers.whole("Adelaide", "one given name", "first_name"))
    with pytest.raises(ValueError, match="label style"):
        makers.make("person_given_name", random.Random(1), form)
    snake = makers.Context("en", "US", "json", person, pools, datetime.date(2025, 3, 4), document_type="recruitment_application_form", label_style="snake")
    assert makers.make("person_given_name", random.Random(1), snake).cue == "first_name"


def test_forms_and_tables_get_their_minimum_of_values(sheets):
    seen = Counter()
    for sheet in sheets:
        least = taxonomy.MIN_SHEET_VALUES.get(layout_of(sheet))
        if least:
            seen[layout_of(sheet)] += 1
            # (lead decision B2: the plain numbers of a file without a person count, wide_sheets._plain_numbers: an article master file)
            plain = sum(1 for value in sheet.values if is_message_number(value, sheet)) if taxonomy.DOCUMENT[sheet.document_type].no_person else 0
            assert 1 <= sum(1 for value in sheet.values if value.pieces) and sum(1 for value in sheet.values if value.pieces) + plain >= least, sheet.id
            seen["plain"] += bool(plain) and sum(1 for value in sheet.values if value.pieces) < least
    assert set(seen) - {"plain"} == set(taxonomy.MIN_SHEET_VALUES) and seen["plain"] >= 3, seen


# ---------- persons ----------

def listed_types(sheet: WideSheet, tier_or_class: str) -> list[str]:
    """The entity types of a context tier or of a class that the document type of the sheet lists and a maker serves in its country."""
    return [type_id for type_id in wide_sheets._sheet_types(sheet.document_type, sheet.country, sheet.lang)
            if tier_or_class in (taxonomy.ENTITY[type_id].label_class, taxonomy.CLASS[taxonomy.ENTITY[type_id].label_class].tier)]


def of_an_organisation(type_id: str) -> bool:
    """True for the name of an organisation and for a number of an organisation (the classes of wide_sheets.ORGANISATION_CLASSES)."""
    return type_id in wide_sheets.ORGANISATION_TYPES or taxonomy.ENTITY[type_id].label_class in wide_sheets.ORGANISATION_CLASSES


def test_a_document_without_a_person_holds_no_person_value(sheets):
    no_person = without_context = could_hold_one = 0
    for sheet in sheets:
        tiers = {taxonomy.CLASS[label_class].tier for label_class in classes_of(sheet)}
        if taxonomy.DOCUMENT[sheet.document_type].no_person:
            no_person += 1
            context = {label_class.name for label_class in taxonomy.CLASSES if label_class.tier == "context"}
            assert not sheet.persons and classes_of(sheet) <= context | set(taxonomy.NO_PERSON_CLASSES)
        elif not sheet.persons and names_someone(sheet):  # a "bare" sheet; a config file or a log names no one and lists no person (D16)
            assert not has_masked_value(sheet) and "sensitive" not in tiers, sheet.id
        if layout_of(sheet) in taxonomy.MIN_SHEET_VALUES and has_masked_value(sheet) and not taxonomy.DOCUMENT[sheet.document_type].no_person:
            assert "PERSON_NAME" in classes_of(sheet) or not wide_sheets.PRIMARY_NAMES.keys() & set(taxonomy.DOCUMENT[sheet.document_type].entity_types), sheet.id
        if not sheet.persons:
            assert all(value.person is None for value in sheet.values)
            assert not names_someone(sheet) or not {value.entity_type for value in sheet.values if value.pieces} & wide_sheets.PERSONAL_CONTEXT
        # a value that is not masked in every sheet whose document type lists one: after the list reviews of round 3 a dispensing label, a
        # triage note and a credential file list no context type (their only one was a generic date; the lead's decision D12)
        if "no_cue_bare_value" in sheet.writer_variations:
            continue  # a sheet with a bare value holds only values that their shape shows (decision D40 N1): 18 of 3,600
        without_context += "context" not in tiers
        # (a sheet with a date of long ago holds no web address and no host name: wide_sheets.MODERN_CLASSES; decision D40, E1)
        old = sheet.date <= wide_sheets.OLD_DATE_LAST.isoformat()
        # (Lead decision 8 after gate G3: a list of persons whose only context types are the name or the number of an organisation is
        # not counted. The organisation of such a list stands once in its head, not in a column: the sheet builder gives a record set
        # of a domain with one organisation no name of an organisation (_Draft.types), and the number of the company of a social
        # declaration is no fact of a row. With them the count was 39 to 48 in the builds of wave 3, since the document lists of that
        # wave gave the custody record a facility type: payroll_social_declaration 9 and police_custody_record 6 of 39 sheets.)
        document = taxonomy.DOCUMENT[sheet.document_type]
        of_persons = records_of(sheet) > 1 and not is_itemised(sheet) and not document.no_person
        could_hold_one += "context" not in tiers and any((sheet.persons or type_id not in wide_sheets.PERSONAL_CONTEXT)
                                                         and not (old and taxonomy.ENTITY[type_id].label_class in wide_sheets.MODERN_CLASSES)
                                                         and not (of_persons and of_an_organisation(type_id))
                                                         for type_id in listed_types(sheet, "context"))
    # 18 of 3,600 in round 4 (the old and the new sheet builder give the same rate on the makers of round 4: 11 and 8 of 1,800): forms and a
    # social-security declaration whose only context type no draw can make. With one key language per sheet (D18) a date whose label has no
    # key of that language is not taken: 33 of 3,600 (on a plan of 12,000 sheets 0.51% before and 0.68% after).
    # Label space v2 (build round 5): the health classes have floors of their own, so the health domain holds 12% of the sheets (6%
    # before), and its document types without a context type in their list (a triage note, a nursing handover, a dispensing label)
    # get more sheets: 152 to 178 sheets without a context value in four builds of this set, of which 30 to 40 could hold one. The
    # bound on the sheets that could hold one stays; the bound on all of them follows the document lists.
    assert no_person >= 0.03 * len(sheets) and without_context <= 0.055 * len(sheets) and could_hold_one <= 0.011 * len(sheets), (without_context, could_hold_one)


def named_persons(sheet: WideSheet) -> set[int]:
    """The persons of a sheet who have a name on it."""
    return {value.person for value in sheet.values if value.person is not None and any(piece.label_class == "PERSON_NAME" for piece in value.pieces)}


def test_a_person_without_a_name_is_only_spoken_about(sheets):
    """The shortcut "a signature by role only means a document without personal data" of train_v0: documents with named persons hold
    persons by role too. Pilot 2: 37.9% of the sheets held a person with a role and no name, and the writer put the role where a name must
    stand ("Patient: the expectant mother", "Signed: the midwife on duty"). The lead's decision D16: a person who signs, who is addressed or
    who fills a name field has a name. So a further person without a name stands only in running text without a signature, a salutation
    and a name field (ROLE_ONLY_LAYOUTS), one at most, and never in a list of persons."""
    with_names = [sheet for sheet in sheets if "PERSON_NAME" in classes_of(sheet)]
    role_only = Counter()
    for sheet in with_names:
        nameless = set(range(1, len(sheet.persons))) - named_persons(sheet)  # the main person can be without a name: a log lists no name type
        if nameless:
            role_only[layout_of(sheet)] += 1
            assert layout_of(sheet) in wide_sheets.ROLE_ONLY_LAYOUTS and nameless == {len(sheet.persons) - 1} and not sheet.blocks, sheet.id
            role = sheet.persons[-1].role  # never a person who signs, writes or is addressed (D16, D27)
            assert not wide_sheets.ACTING_ROLE.search(role) and role in taxonomy.SCENE[sheet.document_type].other_roles, (sheet.id, role)
    spoken = [sheet for sheet in with_names if layout_of(sheet) in wide_sheets.ROLE_ONLY_LAYOUTS]
    assert set(role_only) <= wide_sheets.ROLE_ONLY_LAYOUTS and 0.02 * len(spoken) <= sum(role_only.values()) <= 0.15 * len(spoken)
    assert all(person.role for sheet in sheets for person in sheet.persons)
    # round 3: 21.8% of the sheets held a person with a role and no name (target 10%). A config file or a log names no one: a sheet whose
    # document type lists no name lists no person, and its values belong to no one.
    nameless_sheets = [sheet for sheet in sheets if set(range(len(sheet.persons))) - named_persons(sheet)]
    assert len(nameless_sheets) <= 0.1 * len(sheets), len(nameless_sheets)
    for sheet in sheets:
        if not any(taxonomy.ENTITY[type_id].label_class == "PERSON_NAME" for type_id in taxonomy.DOCUMENT[sheet.document_type].entity_types):
            assert not sheet.persons and all(value.person is None for value in sheet.values), sheet.id
    assert any(layout_of(sheet) == "config" and has_masked_value(sheet) and not sheet.persons for sheet in sheets)
    # a form, a table or a file about a person is without a name only when it is anonymous by nature: a payroll register, a pick-up
    # list of a nursery, an enrolment form and a marriage certificate name their persons
    for sheet in sheets:
        if is_structured(sheet) and sheet.persons and sheet.document_type not in wide_sheets.ANONYMOUS_DOCUMENTS:
            assert has_masked_value(sheet), sheet.id
    for document_id, country in (("payroll_register", "DE"), ("education_childcare_pickup_list", "FR"), ("education_enrolment_form", "IT"), ("public_marriage_certificate", "GB")):
        assert not wide_sheets._plain_kinds(document_id, country, LANGUAGE[country]), document_id
    assert wide_sheets._plain_kinds("hr_diversity_form", "GB", "en") == ("unnamed",)  # an anonymous monitoring form


def test_every_row_of_a_list_of_persons_has_its_name(monkeypatch):
    """A petition list of round 4 had a row without a signatory: the column held signatures of the form "S. Chevalley", and the maker
    could not write the name of one person that way. The row then goes to another person (the lead's decision D16)."""
    make = wide_sheets._Draft._make

    def no_name_for_some(self, type_id, owner, row=None):
        if owner and taxonomy.ENTITY[type_id].label_class == "PERSON_NAME" and self.people[owner].birth.day % 3 == 0:
            return None  # the name column cannot hold the name of this person
        return make(self, type_id, owner, row)

    monkeypatch.setattr(wide_sheets._Draft, "_make", no_name_for_some)
    pools, lists = train_sheets.load_pools()["FR"], 0
    for seed in range(30):
        draft = wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of("fr", 100, {}), "FR", taxonomy.DOCUMENT["community_petition_signature_list"], "named", pools,
                                   wide_sheets.ADULT)
        draft.fill()
        if not draft.complete():
            continue
        lists += 1
        named = {value.row for value in draft.values if taxonomy.ENTITY[value.type_id].label_class == "PERSON_NAME"}
        assert named == set(range(draft.rows)) and len(draft.people) == draft.rows, seed
        assert not any(person.birth.day % 3 == 0 for person in draft.people[1:]), seed
    assert lists >= 15, lists


def test_an_address_or_a_login_with_a_name_in_it_belongs_to_that_person(sheets):
    """The makers derive an e-mail address and a login from Context.person: the sheet must give the person that the value belongs to."""
    derived = wrong = 0
    for sheet in sheets:
        if len(sheet.persons) < 2 or sheet.blocks:
            continue
        for value in sheet.values:
            if value.person is None or value.entity_type not in ("email_address_personal", "email_address_work", "login_name"):
                continue
            # The surname stands in the part before the "@", or it is a whole word of the domain (review of package sampler-2: the
            # test read only the part before the "@", so a domain with the surname of another person was never seen). A surname
            # inside a longer word of the domain is the name of an organisation: "selim.fink@sozialversicherungsanstalt-bauern.at"
            # on a sheet with a Mr Bauer, 1 of 54 in a build of this set.
            local, _, domain = makers.common.ascii_lower(value.text).partition("@")
            words = set(re.split(r"[.\-_]", domain))
            holders = [index for index, person in enumerate(sheet.persons) if len(person.family) >= 5
                       and (makers.common.ascii_lower(person.family) in local or makers.common.ascii_lower(person.family) in words)]
            derived += bool(holders)
            wrong += bool(holders) and value.person not in holders
    assert derived >= 30 and wrong == 0  # 41 with 6 as the fewest values of a form (more sheets are forms with a block, which this test leaves out)


def test_a_value_is_made_after_the_values_that_its_maker_reads(sheets):
    """makers.AFTER: the values of one person (or of one record) stand on the sheet in the order of making: a value that is made from
    another value (wide_sheets._sources) comes after it. A group in which a type stands twice (the rows of a record set without persons)
    is not checked: the sheet does not tell its rows apart."""
    checked = 0
    for sheet in sheets:
        if layout_of(sheet) in makers.FIELD_LAYOUTS and not sheet.blocks:
            continue  # a form that the writer writes lists its values in the order of the record, not in the order of making (D22)
        groups = defaultdict(list)
        for value in sheet.values:
            if value.pieces:
                groups[value.person].append(value.entity_type)
        for types in groups.values():
            if len(set(types)) < len(types):
                continue
            for position, type_id in enumerate(types):
                later = set(types[position + 1:]) & set(wide_sheets._sources(type_id))  # two types that read each other stand in any order
                assert not {other for other in later if type_id not in makers.AFTER.get(other, ())}, (sheet.id, type_id, later)
                checked += bool(set(types[:position]) & set(wide_sheets._sources(type_id)))
    assert checked >= 100  # values that are made from a value of the sheet


def test_a_value_that_is_only_read_for_agreement_is_no_source(sheets):
    """The makers read the other values of a person to keep them from a contradiction (common.AGREEMENT_READS): a job title reads the
    employment status, a drug the diagnosis. Such a read asks for no value: with it a drug pulled a diagnosis onto the sheet in 70% of
    the cases, and no work value could follow a signature block."""
    assert wide_sheets._sources("medication_dose") == ("medication_name",) and not wide_sheets._sources("person_signature_block")
    assert not wide_sheets._sources("occupation_or_job_title") and not wide_sheets._sources("po_box")
    assert "company_name" in wide_sheets._sources("email_role_mailbox") and wide_sheets._sources("card_last_digits") == ("payment_card_number",)
    quota, pools = wide_sheets.Quota.of("de", 100, {}), train_sheets.load_pools()["DE"]
    signed = 0
    for seed in range(40):
        draft = wide_sheets._Draft(random.Random(seed), quota, "DE", taxonomy.DOCUMENT["hr_work_reference"], "named", pools, wide_sheets.WORKING)
        if draft.add("person_signature_block", 0, again=True):
            signed += 1
            assert draft.add("occupation_or_job_title", 0, again=True), seed  # the work of the person who signed
            assert [value.type_id for value in draft.values] == ["person_signature_block", "occupation_or_job_title"]  # no value was pulled in
    assert signed >= 20
    with_drug = [sheet for sheet in sheets if any(value.entity_type == "medication_name" for value in sheet.values)]
    with_diagnosis = [sheet for sheet in with_drug if any(value.entity_type == "diagnosis_or_condition" for value in sheet.values)]
    assert len(with_drug) >= 60 and len(with_diagnosis) <= 0.6 * len(with_drug)


# ---------- the shortcuts that readers found in train_v0 ----------

def test_a_birth_date_stands_with_another_date_and_in_every_kind_of_layout(sheets):
    with_birth_date = [sheet for sheet in sheets if "DATE_OF_BIRTH" in classes_of(sheet)]
    assert len(with_birth_date) >= 100
    # the other date is a sheet value when the document type lists a date type; else the date of the document, which the writer writes and
    # the annotator pass labels (after the list reviews of round 3 a prescription and a vCard list no date type: the lead's decision D12)
    alone = [sheet for sheet in with_birth_date if not classes_of(sheet) & wide_sheets.OTHER_DATE_CLASSES]  # a day or a time stamp (the DATE family)
    assert len(alone) <= 0.2 * len(with_birth_date)
    assert sum(1 for sheet in alone if listed_types(sheet, "DATE") or listed_types(sheet, "TIMESTAMP")) <= 0.02 * len(with_birth_date)
    layouts = {layout_of(sheet) for sheet in with_birth_date}
    assert layouts & makers.CELL_LAYOUTS and layouts & makers.FIELD_LAYOUTS and layouts & wide_sheets.PROSE_LAYOUTS


def test_no_person_has_many_values_of_one_masked_class(sheets):
    for sheet in sheets:
        if sheet.blocks and (len(sheet.persons) != 1 or is_itemised(sheet)):
            continue  # the rows of a record set without persons cannot be told apart, and the item rows of one person hold a type in each row
        classes = [(value.person, taxonomy.ENTITY[value.entity_type].label_class) for value in sheet.values if value.pieces]
        per_person = Counter((person, taxonomy.family(label_class)) for person, label_class in classes if taxonomy.masked_by_default(label_class))
        assert all(count <= wide_sheets.DEFAULT_MAX_PER_FAMILY for count in per_person.values()), sheet.id
        health = Counter(person for person, label_class in classes if label_class in taxonomy.HEALTH_CLASSES)
        assert all(count <= HEALTH_VALUES for count in health.values()), sheet.id  # the eight health classes share one limit


HEALTH_VALUES = 5  # the most health facts of one person on a sheet, as in label space v1 (one class there, eight classes in v2)


def test_one_person_holds_five_values_of_the_health_classes_at_most():
    """Label space v2 splits the class of health facts into eight classes. The limit of the values of one person is one limit for the
    eight together (wide_sheets.MAX_PER_FAMILY), not one per class: a discharge summary lists 7 health types of 4 classes that a maker serves."""
    assert wide_sheets.MAX_PER_FAMILY == {taxonomy.family("MEDICATION"): HEALTH_VALUES, "DATE_OF_BIRTH": 1}
    assert {taxonomy.family(name) for name in taxonomy.HEALTH_CLASSES} == {taxonomy.family("MEDICATION")} and len(taxonomy.HEALTH_CLASSES) == 8
    most = Counter()
    for seed in range(12):
        draft = draft_of("health_discharge_summary", "GB", seed)
        health = [type_id for type_id in draft.types if taxonomy.ENTITY[type_id].label_class in taxonomy.HEALTH_CLASSES]
        assert len(health) >= 7 and len({taxonomy.ENTITY[type_id].label_class for type_id in health}) >= 4
        for type_id in health:
            draft.add(type_id, 0, again=True)
        held = [value.type_id for value in draft.values if value.owner == 0 and taxonomy.ENTITY[value.type_id].label_class in taxonomy.HEALTH_CLASSES]
        assert len(held) <= HEALTH_VALUES and draft._has_most(0, "GENETIC_DATA") == (len(held) == HEALTH_VALUES), (seed, held)
        most[len(held)] += 1
    assert most[HEALTH_VALUES] >= 6, most
    identity = draft_of("public_id_application", "GB", 1)  # the numbers of the state are one family too: three values, as in v1
    identity.per_family[0, taxonomy.family("TAX_ID")] = wide_sheets.DEFAULT_MAX_PER_FAMILY
    assert identity._has_most(0, "NATIONAL_ID") and identity._has_most(0, "SOCIAL_SECURITY_NUMBER") and not identity._has_most(0, "PASSPORT_NUMBER")


def test_card_numbers_and_lookalikes_are_varied(sheets, plan):
    first_digits = plan["payment_card_first_digits"]
    assert len(first_digits) >= 4 and max(first_digits.values()) <= 0.6 * sum(first_digits.values())
    lookalikes = plan["lookalikes"]
    # the ordinary word that is also a name fits every running text; the other kinds stand only where the document type says their words
    # (round 4), so the word is 15% of the look-alikes of this set
    assert len(lookalikes) >= 30 and max(lookalikes.values()) <= 0.2 * sum(lookalikes.values())
    by_name = {look.name: look for look in wide_sheets.LOOKALIKES}
    for sheet in sheets:  # a look-alike is an item of the domain of the document: no ISIN in a prescription
        domain = taxonomy.DOCUMENT[sheet.document_type].domain
        for value in sheet.values:
            # (a twin stands beside its value in every domain, and a field of a block follows its document type: ITEM_FIELDS)
            look = None if is_twin(value) or value.block else by_name.get(value.name.split(";")[0])
            assert look is None or not look.domains or domain in look.domains, (sheet.id, value.name)
    same_shape = [sheet for sheet in sheets if any("it has the shape of another value" in value.name for value in sheet.values)]
    # one of the kinds of the one look-alike of a sheet: 2.2% to 2.3% of 12,000 sheets in round 3 and round 4 (70 of these 3,600)
    assert len(same_shape) >= 0.015 * len(sheets)
    for sheet in same_shape:  # the look-alike has the shape of a cue type of the sheet and is no value of the sheet
        for value in (value for value in sheet.values if "it has the shape of another value" in value.name):
            assert taxonomy.ENTITY[value.entity_type].evidence == "cue"
            assert value.entity_type in {other.entity_type for other in sheet.values if other.pieces}
    labelled = {(sheet.id, value.text[piece.start:piece.end].casefold()) for sheet in sheets for value in sheet.values for piece in value.pieces}
    assert not any((sheet.id, value.text.casefold()) in labelled for sheet in sheets for value in sheet.values if not value.pieces)
    never = set(taxonomy.NEVER_LABELLED_CONSTANTS) | set(taxonomy.NEVER_LABELLED_ADDRESSES)
    # 44 of 3,600 before the 20 kinds without a label of build round 5, 33 with them: more kinds share the one look-alike of a sheet
    assert sum(1 for sheet in sheets for value in sheet.values if not value.pieces and value.text in never) >= 0.006 * len(sheets)
    assert not any(value.text[piece.start:piece.end] in never for sheet in sheets for value in sheet.values for piece in value.pieces)


def test_one_string_has_one_class_on_a_sheet(sheets):
    """Also inside one value: a structured address whose town has the name of its province ("Santa Cruz de Tenerife", LOCATION and
    REGION_OR_COUNTRY since label space v2) is not taken (1 sheet of 3,600 held one in build round 5, wave 2)."""
    for sheet in sheets:
        classes = defaultdict(set)
        for value in sheet.values:
            for piece in value.pieces:
                classes[value.text[piece.start:piece.end].casefold()].add(piece.label_class)
        assert all(len(found) == 1 for found in classes.values()), sheet.id


# ---------- variations and writers ----------

def test_variations_fit_the_sheet(sheets):
    counts = Counter(len(sheet.writer_variations) for sheet in sheets)
    assert counts[0] + counts[1] >= 0.8 * len(sheets) and counts[0] >= 0.45 * len(sheets) and max(counts) <= 2
    used = {stage: {variation for sheet in sheets for variation in getattr(sheet, f"{stage}_variations")} for stage in taxonomy.STAGES}
    of_stage = {stage: {variation.id for variation in taxonomy.VARIATIONS if variation.stage == stage} for stage in taxonomy.STAGES}
    shown = of_stage["sheet"] - set(wide_sheets.NOT_HONOURED)
    # an e-mail address in words is a format of the makers of wave 2 (package makers-codes): tests/test_joint_sampler.py asks for it
    assert shown - {"spelled_out_email"} <= used["sheet"] <= shown and used["post"] == of_stage["post"]
    honoured = of_stage["writer"] - set(wide_sheets.WRITER_NOT_HONOURED)
    assert honoured - set(wide_sheets.RARE_VARIATIONS) - set(wide_sheets.BARE_VARIATIONS) <= used["writer"] <= honoured
    # Bare numbers (decision D40 N1 and N2), measured on this set of 3,600: 35 sheets with a bare variation (1.0%) and 144 with a
    # document number in the place of its name (4.0%). The bounds of the full plan stand in test_the_plan_of_the_full_set.
    bare = [sheet for sheet in sheets if set(sheet.writer_variations) & set(wide_sheets.BARE_VARIATIONS)]
    in_place = [sheet for sheet in sheets if wide_sheets.IN_PLACE_VARIATION in sheet.writer_variations]
    assert 0.005 * len(sheets) <= len(bare) <= 0.015 * len(sheets) and 0.03 * len(sheets) <= len(in_place) <= 0.05 * len(sheets), (len(bare), len(in_place))
    assert {variation for sheet in bare for variation in sheet.writer_variations} == set(wide_sheets.BARE_VARIATIONS)
    alone = [sheet for sheet in bare if "no_cue_bare_value" in sheet.writer_variations]
    assert {layout_of(sheet) for sheet in alone} == set(wide_sheets.BARE_VALUES) and len(alone) >= 0.3 * len(bare), Counter(map(layout_of, alone))
    for sheet in bare:
        labelled = [value for value in sheet.values if value.pieces]
        assert len(sheet.writer_variations) == 1, sheet.id
        # decision D40 N1: the bare value and the table without a header hold a number that its shape shows, the table as a written value
        numbers = [value for value in labelled if value.pieces[0].label_class in wide_sheets.BARE_NUMBER_CLASSES]
        assert numbers and all(taxonomy.ENTITY[value.entity_type].evidence == "shape" for value in numbers), sheet.id
        if "no_cue_bare_value" in sheet.writer_variations:
            assert 1 <= len(labelled) <= wide_sheets.BARE_VALUES[layout_of(sheet)], sheet.id
        else:
            assert any(value.block is None and not value.insert for value in numbers), sheet.id
    # no class of numbers gives most of the bare numbers (review of build round 5: the card number on 42 of 52 sheets with a bare value
    # and on 1 of 53 with a table without a header). The sampler steers the class of the sheets that it builds, and a prompt
    # with three values shows its number in a table: both variations count. A half of the built sheets of a language, rounded up.
    bare_classes = Counter(label_class for sheet in bare for label_class in classes_of(sheet) & wide_sheets.BARE_NUMBER_CLASSES)
    assert len(bare_classes) >= 3 and max(bare_classes.values()) <= 0.62 * len(bare), bare_classes
    # a file of a fixed syntax is written by a machine: no writer variation
    assert not [sheet.id for sheet in sheets if sheet.document_type in wide_sheets.SYNTAX_FILES and sheet.writer_variations]
    kept = 0  # a sheet of running text whose document number keeps its naming word (no such variation): about as many as those without one
    for sheet in sheets:
        numbers = [value for value in sheet.values if value.pieces and value.block is None and value.pieces[0].label_class in wide_sheets.IN_PLACE_CLASSES]
        if sheet in in_place:
            bare_numbers = [value for value in numbers if not value.cue and not value.insert and value.text == value.text[value.pieces[0].start:value.pieces[0].end]]
            assert sheet.writer_variations == [wide_sheets.IN_PLACE_VARIATION] and layout_of(sheet) in wide_sheets.PROSE_LAYOUTS, sheet.id
            assert 1 <= len(bare_numbers) <= wide_sheets.IN_PLACE_VALUES, (sheet.id, len(bare_numbers))
            # a free-shape number of another country keeps its cue: only the cue tells its class (decision D43)
            assert not [value.entity_type for value in bare_numbers if value.entity_type in wide_sheets.KEEPS_ITS_CUE], sheet.id
        else:
            kept += layout_of(sheet) in wide_sheets.PROSE_LAYOUTS and bool(numbers)
    assert kept >= 0.6 * len(in_place), (kept, len(in_place))
    negatives = sum(1 for sheet in in_place if any("it has the shape of another value" in value.name for value in sheet.values) or "REFERENCE_NUMBER" in classes_of(sheet))
    assert 0.3 * len(in_place) <= negatives <= 0.75 * len(in_place), (negatives, len(in_place))
    for sheet in sheets:
        pieces = variation_pieces(sheet)
        classes = {piece.label_class for piece in pieces}
        for variation in map(taxonomy.VARIATION.get, sheet.writer_variations + sheet.post_variations):
            if variation.id != "sensitive_term_without_person" and variation.id not in wide_sheets.LAYOUT_VARIATIONS:
                assert variation.applies_to == taxonomy.EVERY_CLASS or classes & set(variation.applies_to), (sheet.id, variation.id)
            if variation.evidence == "shape":
                assert pieces and all(taxonomy.ENTITY[piece.entity_type].evidence == "shape" for piece in pieces), (sheet.id, variation.id)
        assert all(layout_of(sheet) == layout for variation, layout in wide_sheets.LAYOUT_VARIATIONS.items() if variation in sheet.post_variations)
        if set(sheet.post_variations) & wide_sheets.TEXT_ONLY_VARIATIONS:  # they break the syntax of a block and of the lines of a file
            assert layout_of(sheet) in wide_sheets.PROSE_LAYOUTS and not sheet.blocks, sheet.id
        if {"table_header_only", "table_without_header"} & set(sheet.writer_variations):
            assert layout_of(sheet) in wide_sheets.TABLE_LAYOUTS, sheet.id
        if "zero_width_or_homoglyph" in sheet.post_variations:  # wide_post changes words outside the values too: not a keyword or a header name
            assert layout_of(sheet) not in wide_sheets.SYNTAX_LINE_LAYOUTS, sheet.id


def test_a_document_of_an_office_is_not_written_casually(sheets):
    """wide_fix2_dry-en-000004: a genetic report in the casual register ("Hi there, ... Cheers"). Casual and hurried texts are messages,
    calls and prompts, and the documents of private life."""
    registers = Counter()
    for sheet in sheets:
        if layout_of(sheet) in wide_sheets.REGISTER_LAYOUTS:
            register = sheet.topic.rsplit(" Register: ", 1)[1].removesuffix(".")
            loose = layout_of(sheet) in wide_sheets.LOOSE_REGISTER_LAYOUTS or taxonomy.DOCUMENT[sheet.document_type].domain in wide_sheets.PRIVATE_DOMAINS
            registers[loose, register] += 1
            assert loose or register in ("formal", "neutral"), (sheet.id, sheet.document_type, sheet.topic)
    assert {register for loose, register in registers if loose} == set(wide_sheets.REGISTERS) and registers[False, "formal"] and registers[False, "neutral"]


def test_one_record_gives_the_street_address_of_a_person_once(sheets):
    """wide_fix2_dry: 5 of 15 documents read had "Street address", "Address line 1" and "Full address" of one home in one form or table."""
    forms = set(taxonomy.ONE_OF_GROUPS["street_address"])
    for sheet in sheets:
        addresses = [value for value in sheet.values if value.pieces and value.person is not None and value.entity_type in forms]
        if is_itemised(sheet):  # a CSV file about one person says the address in each row: one address, one column
            assert len({(value.entity_type, value.text) for value in addresses}) <= 1, (sheet.id, sheet.document_type)
            continue
        held = Counter(value.person for value in addresses)
        assert not [person for person, count in held.items() if count > 1], (sheet.id, sheet.document_type)


def test_a_po_box_and_the_parts_of_a_place_are_rare(sheets):
    """The lead's decisions D10 and D11. Plan of pilot 2: a PO box was 40.7% of the STREET_ADDRESS values and stood beside the street
    address of the same person on 36.4% of the forms, tables and files about persons; 46.4% of them held two or more of district, region
    and country. A PO box stands in place of the street address (the test above: it is in the group street_address)."""
    assert "po_box" in taxonomy.ONE_OF_GROUPS["street_address"] and wide_sheets.RARE_TYPE_SHARE["po_box"] <= 0.06
    about_persons = [sheet for sheet in sheets if is_structured(sheet) and sheet.persons]
    crowded = sum(1 for sheet in about_persons if len({value.entity_type for value in sheet.values if value.pieces} & set(taxonomy.PLACE_PARTS)) >= 2)
    assert len(about_persons) >= 800 and crowded <= 0.10 * len(about_persons), (crowded, len(about_persons))
    addresses = Counter(value.entity_type for sheet in sheets for value in sheet.values
                        if value.pieces and taxonomy.ENTITY[value.entity_type].label_class == "STREET_ADDRESS")
    assert sum(addresses.values()) >= 500 and 5 <= addresses["po_box"] <= 0.08 * sum(addresses.values()), addresses
    assert max(addresses.values()) <= 0.5 * sum(addresses.values()), addresses  # the other address types still share the class
    for sheet in sheets:  # a place part stands only on a sheet whose document type names it
        held = {value.entity_type for value in sheet.values if value.pieces} & set(taxonomy.PLACE_PARTS)
        assert held <= set(taxonomy.DOCUMENT[sheet.document_type].entity_types), sheet.id


def test_a_list_has_three_rows_or_more(sheets):
    """The lead's decision D23. Plan of pilot 2: 8 of 20 class rosters had one row. Pilot 3: a reader found a table or a data file with one
    record, or a box of field and value in place of the rows, in 9 of 100 documents (a password export, a browser history and a dump of
    one row; a vaccination record and a parking invoice with a box about the person in place of the doses and the stays); a plan had one
    record in 53.1% of the tables and 38.8% of the CSV files. Every table and every CSV file holds 3 records or more, and so does a JSON
    or XML file that is not one object by nature."""
    lists = Counter()
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        assert wide_sheets._is_list(document) == (document.layout in wide_sheets.LIST_LAYOUTS or document.layout in ("json", "xml") and document.rows != "one"
                                                  and document.id not in wide_sheets.ONE_OBJECT_DOCUMENTS)
        if wide_sheets._is_list(document):
            lists[document.layout] += 1
            assert sheet.blocks, sheet.id
            block = sheet.blocks[0]  # an inventory lists rooms: rows without a value of the sheet
            rows = records_of(sheet) if block.pieces else sum(1 for line in block.text.splitlines() if re.search(r"\w", line)) - 1
            assert rows >= wide_sheets.RECORD_ROWS[0], (sheet.id, rows)
    assert lists["table"] >= 150 and lists["csv"] >= 100 and lists["json"] >= 20 and lists["xml"] >= 5, lists
    is_list = {document_id: wide_sheets._is_list(taxonomy.DOCUMENT[document_id])
               for document_id in ("education_class_roster", "retail_price_list", "banking_statement", "it_helpdesk_password_export", "gaming_community_export",
                                   "support_chatbot_log", "software_api_payload", "payments_gateway_webhook", "health_intake_form")}
    # the turns of one user with a support bot are one object (round 4: read as a list of four unrelated users)
    assert [document_id for document_id, listed in is_list.items() if not listed] == ["support_chatbot_log", "software_api_payload", "payments_gateway_webhook",
                                                                                       "health_intake_form"]


def test_a_table_about_one_person_lists_its_items(sheets):
    """The lead's decision D23. A statement, a bill, a vaccination record and a password export (rows "one") list the items of one person:
    the rows hold the types of wide_sheets.ITEM_COLUMNS, each row another value, and the other values of the person stand above the table
    (in a CSV file: in the same cell of each row, CONSTANT_COLUMNS such columns at most beside what the document type always holds)."""
    seen, never_twice, with_items = Counter(), ("transaction_reference", "datetime_timestamp", "order_invoice_ticket_number", "btc_address"), 0
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        if not wide_sheets._is_itemised(document):
            continue
        seen[document.id] += 1
        items = set(wide_sheets.ITEM_COLUMNS[document.id])
        in_block = [value for value in sheet.values if value.block and value.pieces]
        columns = columns_of(sheet)
        assert len(sheet.persons) <= 1 and {value.person for value in sheet.values} <= {0, None}, sheet.id
        with_items += any(entity_type in items for entity_type, _ in columns)
        for (entity_type, _), values in columns.items():
            texts = [value.text for value in values]
            if entity_type in never_twice:
                assert len(set(texts)) == len(texts) >= wide_sheets.RECORD_ROWS[0], (sheet.id, entity_type, texts)
        if document.layout == "table":
            assert {value.entity_type for value in in_block} <= items, (sheet.id, {value.entity_type for value in in_block} - items)
            assert not any(value.entity_type in wide_sheets.WHOLE_NAMES | wide_sheets.NAME_PARTS for value in in_block), sheet.id
        else:
            assert all(value.block for value in sheet.values), sheet.id
            fixed = set(taxonomy.MUST_HOLD.get(document.id, ())) | set(taxonomy.CORE_TYPES.get(document.id, ())) | {sheet.values[0].entity_type}
            constant = {entity_type for entity_type, _ in columns} - items - fixed - set(wide_sheets.PRIMARY_NAMES) - wide_sheets.NAME_PARTS
            assert len(constant) <= wide_sheets.CONSTANT_COLUMNS, (sheet.id, constant)
    assert len(seen) >= 18 and sum(seen.values()) >= 120, seen
    assert with_items >= 0.85 * sum(seen.values()), with_items  # the others list rows of columns that are not personal data (the rooms of an inventory)
    assert set(wide_sheets.ITEM_COLUMNS) == {document.id for document in taxonomy.DOCUMENT_TYPES if wide_sheets._is_itemised(document)}


def plain_columns_of(sheet: WideSheet) -> int:
    """The columns of a CSV block that hold no value of the sheet: the fields of its first row without the columns of the labelled
    values and of the look-alike fields."""
    text = sheet.blocks[0].text
    fields = len(wide_write.csv_rows(text, wide_write.csv_delimiter(text))[0])
    return fields - len(columns_of(sheet)) - len({value.name for value in sheet.values if value.block and not value.pieces})


def test_a_list_holds_columns_that_are_not_personal_data(sheets):
    """The lead's decision D23: a list holds 2 to 4 columns that are not personal data (a status, a count, a code), of the kind of the
    file. Code fills them: they are no values of the sheet, and their header stands in the label style and the key language of the sheet."""
    counts = Counter()
    for sheet in sheets:
        if layout_of(sheet) == "csv" and sheet.document_type not in wide_sheets.NO_PLAIN_COLUMNS:
            # the look-alike fields of a list about goods (ITEM_FIELDS: a quantity, an article number) count in, as in the sheet builder
            # (_add_plain_columns) and in the drafts below: 8 of 133 such lists held 1 or 2 of them and fewer than 2 other columns
            counts[plain_columns_of(sheet) + len({value.name for value in sheet.values if value.block and not value.pieces})] += 1
    total = sum(counts.values())
    assert total >= 100 and set(counts) <= set(range(wide_sheets.PLAIN_COLUMN_COUNT[1] + 3)), counts
    assert sum(count for columns, count in counts.items() if columns >= wide_sheets.PLAIN_COLUMN_COUNT[0]) >= 0.95 * total, counts
    pools = train_sheets.load_pools()
    for document_id, country, lang, kind in (("education_class_roster", "GB", "en", "named"), ("telecom_call_detail_records", "DE", "de", "named"),
                                             ("retail_price_list", "FR", "fr", "no_person"), ("banking_statement", "IT", "it", "named")):
        styles, made = set(), 0
        for seed in range(30):
            draft = wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of(lang, 100, {}), country, taxonomy.DOCUMENT[document_id], kind, pools[country], wide_sheets.ADULT)
            draft.fill()
            if not draft.complete():
                continue
            made += 1
            fields = {item.label for item in draft.items if item.label}
            assert wide_sheets.PLAIN_COLUMN_COUNT[0] <= len(draft.plain) + len(fields) <= wide_sheets.PLAIN_COLUMN_COUNT[1] + 2, (document_id, seed)
            own = [column for column, _, _ in draft.plain if column.where]
            assert all(document_id in column.where for column in own) and (own or len(draft.plain) <= wide_sheets.PLAIN_COLUMN_COUNT[0]), document_id
            block = draft._block()
            for column, label, cells in draft.plain:
                assert len(cells) == draft.rows and label in makers.labels_in_style([label], draft.label_style), (document_id, label)
                assert all(cell in block.text and cell.casefold() not in draft.taken for cell in cells), (document_id, label, cells)
                keys_in = "en" if draft.english_keys and draft.label_style != "words" else lang
                assert label == makers.labels_in_style([column.labels[keys_in]], draft.label_style)[0]
            styles.add(draft.label_style)
        assert made >= 15, (document_id, made)
    assert not any(column.where & wide_sheets.NO_PLAIN_COLUMNS for column in wide_sheets.PLAIN_COLUMNS)


def plain_places_hold(block, where) -> None:
    """The places of the plain cells of a block (Block.plain): in the order of the text, none over a piece or over another cell, each
    a written cell of one line under the English header of a plain column."""
    headers = {column.labels["en"] for column in wide_sheets.PLAIN_COLUMNS}
    places = sorted([(cell.start, cell.end) for cell in block.plain] + [(piece.start, piece.end) for piece in block.pieces])
    assert [(cell.start, cell.end) for cell in block.plain] == sorted((cell.start, cell.end) for cell in block.plain), where
    assert all(first_end <= start for (_, first_end), (start, _) in zip(places, places[1:])), where  # no cell overlaps a piece or a cell
    for cell in block.plain:
        written = block.text[cell.start:cell.end]
        assert written and written == written.strip() and "\n" not in written and cell.column in headers, (where, written, cell.column)


def test_a_block_gives_the_place_of_every_cell_of_a_plain_column(sheets, tmp_path):
    """Lead item C15: the cells of the columns that are not personal data (PLAIN_COLUMNS) are no values of the sheet, so the writer side
    could not tell where they stand (a row number, a quantity, a sequence number without a label). Block.plain gives the place of each
    in the text of the block and the English header of its column. The XML block is shown on drafts of the one XML document type with
    plain columns of its own (retail_product_feed_xml: a schema file takes no column of any list): the plan of the fixture holds 2 or
    3 sheets of it, and after a change of the pools none of them had a plain cell (gate 2 of batch 5)."""
    cells = 0
    for sheet in sheets:
        for block in sheet.blocks:
            plain_places_hold(block, sheet.id)
            cells += len(block.plain)
        if layout_of(sheet) == "csv" and sheet.document_type not in wide_sheets.NO_PLAIN_COLUMNS:
            block = sheet.blocks[0]
            rows = wide_write.csv_rows(block.text, wide_write.csv_delimiter(block.text))
            of_values = {value.text for value in sheet.values if value.block}
            # a column of the file whose cells are no values of the sheet is a plain column: every cell of it that is not empty has its place
            plain = [column for column in zip(*rows[1:]) if not of_values & set(column)]
            assert len(plain) == plain_columns_of(sheet), sheet.id
            assert Counter(cell for column in plain for cell in column if cell) == Counter(block.text[cell.start:cell.end] for cell in block.plain), sheet.id
    assert cells >= 3000, cells
    with_cells = [sheet for sheet in sheets if any(block.plain for block in sheet.blocks)]
    assert {layout_of(sheet) for sheet in with_cells} >= {"csv", "table", "json"}
    write_sheets(tmp_path / "sheets.jsonl", with_cells[:20])
    assert [sheet.blocks for sheet in read_sheets(tmp_path / "sheets.jsonl")] == [sheet.blocks for sheet in with_cells[:20]]
    pools = train_sheets.load_pools()
    with_cells_by_layout = Counter()
    for document_id, country, lang, kind in (("education_class_roster", "GB", "en", "named"), ("telecom_call_detail_records", "DE", "de", "named"),
                                             ("banking_statement", "IT", "it", "named"), ("retail_product_feed_xml", "FR", "fr", "no_person")):
        for seed in range(30):
            draft = wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of(lang, 100, {}), country, taxonomy.DOCUMENT[document_id], kind, pools[country], wide_sheets.ADULT)
            draft.fill()
            if not draft.complete():
                continue
            block = draft._block()
            plain_places_hold(block, (document_id, seed))
            with_cells_by_layout[draft.layout] += bool(block.plain)
            for column, _, column_cells in draft.plain:
                written = [block.text[cell.start:cell.end] for cell in block.plain if cell.column == column.labels["en"]]
                assert len(written) == len(column_cells), (document_id, seed, column.labels["en"])
                if draft.layout not in ESCAPING:
                    assert sorted(written) == sorted(column_cells), (document_id, seed)
    assert with_cells_by_layout["xml"] >= 10, with_cells_by_layout  # 21 of the 30 drafts of the product feed


FIELD_KINDS ={"form": {"form", "key_value"}, "list": {"table", "csv"}}


def first_record(sheet: WideSheet) -> list:
    """The labelled values of the first record of the block of a sheet, in the order of the block. The rows of a list stand in the order
    of time, not in the order of the sheet values: the first record holds, for each column, the value that the block writes first."""
    block = sheet.blocks[0]
    places, free = {}, [value for value in sheet.values if value.block and value.pieces]
    for index, piece in enumerate(block.pieces):  # each piece of the block, in its order, is the first piece of the first value that has its type and its text
        written = block.text[piece.start:piece.end]
        owner = next((value for value in free if value.pieces[0].entity_type == piece.entity_type
                      and value.text[value.pieces[0].start:value.pieces[0].end] == written), None)
        if owner is not None:
            places[owner.key] = index
            free.remove(owner)
    in_order = sorted((value for value in sheet.values if value.key in places), key=lambda value: places[value.key])
    if records_of(sheet) == 1:
        return in_order
    columns: dict[tuple[str, str], object] = {}
    for value in in_order:
        columns.setdefault((value.entity_type, value.cue), value)
    return list(columns.values())


def test_the_fields_of_a_record_stand_in_the_order_of_a_real_record(sheets):
    """The lead's decision D22. Pilot 3: the sampled target was the first field of a form or a table and the name the second field in 93.1%
    of the blocks with a name (a plan of round 4 before the change: the target first in 99.8%, the name second in 87.5%). The name leads
    the record of a person; only the reference of a case or an order, or in a file of a program the number of the account, stands before
    it. The target has no place of its own. The date of the document and the signature stand outside the record."""
    name_types = {entity_type.id for entity_type in taxonomy.entity_types_of("PERSON_NAME")}
    dates = wide_sheets.OTHER_DATE_CLASSES
    head = {"words": set(wide_sheets.FIELD_GROUPS["reference"]) | dates, "keys": set(wide_sheets.FIELD_GROUPS["reference"]) | set(wide_sheets.FIELD_GROUPS["identity"]) | dates}
    for kind, layouts in FIELD_KINDS.items():
        named = name_first = target_first = blocks = written = 0
        target_places = Counter()
        for sheet in sheets:
            if layout_of(sheet) not in layouts:
                continue
            # the fields of the block, or the values of the main person of a form that the writer writes, in the order of the sheet
            record = first_record(sheet) if sheet.blocks else [value for value in sheet.values if value.pieces and value.person in (0, None) and not of_the_document(value, sheet)]
            if len(record) < 3:
                continue
            blocks += bool(sheet.blocks)
            written += not sheet.blocks
            names = [index for index, value in enumerate(record) if value.entity_type in name_types]
            program = (any(makers.KEY_LABEL.fullmatch(value.cue) for value in record) or all(re.fullmatch(r"[a-z0-9]+", value.cue) for value in record)
                       or taxonomy.DOCUMENT[sheet.document_type].domain in wide_sheets.TECHNICAL_DOMAINS)
            keys = "keys" if program else "words"  # a record that a program keeps starts with the number of the account
            if names:
                named += 1
                name_first += names[0] == 0
                before = {piece.label_class for value in record[:names[0]] for piece in value.pieces}
                assert before <= head[keys], (sheet.id, before, [value.cue for value in record])
                parts = [index for index in names if record[index].entity_type in wide_sheets.NAME_PARTS]
                assert not parts or parts == list(range(parts[0], parts[0] + len(parts))), (sheet.id, [value.cue for value in record])
            if sheet.blocks and sheet.values[0] in record:  # the first value of a sheet with a block is the sampled target
                target_first += record[0] is sheet.values[0]
                target_places[min(2, 3 * record.index(sheet.values[0]) // len(record))] += 1
            if records_of(sheet) == 1:
                assert not any(of_the_document(value, sheet) for value in record), (sheet.id, [value.cue for value in record])
        # (lists: 270 or more before build round 5, wave 2; 225 and 239 in two runs of the wave: the plan gives 6.5% of its sheets to
        # the floors of the bank files and to the sheets with bare numbers, and holds 363 tables and CSV files in place of 429)
        assert blocks >= 200 and named >= 120 and (written >= 300 or kind == "list"), (kind, blocks, written, named)
        assert name_first >= 0.75 * named, (kind, name_first, named)
        assert target_first <= 0.35 * blocks and min(target_places[third] for third in range(3)) >= 0.15 * sum(target_places.values()), (kind, target_first, target_places)
    outside = sum(1 for sheet in sheets if layout_of(sheet) in FIELD_KINDS["form"] and sheet.blocks
                  for value in sheet.values if not value.block and value.entity_type == "date_event" and of_the_document(value, sheet))
    assert outside >= 20  # a form still has its date: the writer writes it at the head or at the foot
    diversity = [sheet for sheet in sheets if sheet.document_type == "hr_diversity_form" and sheet.blocks]
    employers = [value for sheet in diversity for value in sheet.values if value.entity_type in wide_sheets.ORGANISATION_TYPES]
    assert len(diversity) >= 10 and employers and not any(value.block for value in employers)  # the employer stands in the heading, not between the answers


def test_no_form_label_stands_in_running_text(sheets):
    """The lead's decision D24. Pilot 3: a form label in a sentence, a caption or speech in 18 of 100 read documents ("orientación:
    pansexual" in a pasted mail, "Web address: http://..." in a dating profile). A plan of round 4 before the change: 273 of 18,245 values
    outside a block on these layouts were a "label: value" text (6.7% of the sheets), and 18.9% had a form label as a cue that their class
    does not need. On these layouts no value brings its field label, a class that shows only by its cue keeps the words of the label
    without a pattern hint, and every other value has no cue."""
    checked = with_cue = 0
    for sheet in sheets:
        if layout_of(sheet) not in wide_sheets.SENTENCE_LAYOUTS:
            continue
        for value in sheet.values:
            if value.block or not value.pieces:
                continue
            checked += 1
            assert not re.fullmatch(r"[^\W\d_][^:=\n]*:[ \t]*", value.text[:value.pieces[0].start]), (sheet.id, value.text)
            needs_cue = taxonomy.ENTITY[value.entity_type].evidence == "cue"
            assert needs_cue or not value.cue, (sheet.id, value.entity_type, value.cue)
            assert "(" not in value.cue and value.cue == value.cue.strip(), (sheet.id, value.cue)
            with_cue += bool(value.cue)
    assert checked >= 3800 and with_cue >= 500, (checked, with_cue)
    assert wide_sheets.SENTENCE_LAYOUTS == wide_write.SENTENCE_LAYOUTS  # the writer side rejects a form label on the same layouts
    assert wide_sheets.LABEL_HINT.sub("", "Date of birth (DD/MM/YYYY)") == "Date of birth" and wide_sheets.LABEL_HINT.sub("", "Né(e) le") == "Né le"


def test_a_file_of_a_fixed_syntax_takes_no_form_label_in_key_case_as_a_cue(sheets):
    """The lead's decision D23. Pilot 3: "dob:" and "numero_passaporto:" in a reservation dump, "meeting_id:" and "last_name:" in a calendar
    file (6 of 100 read documents). A plan of round 4 before the change: 1,354 of 3,262 cues of such files were a form label in snake or
    camel case and 11 a tag of the syntax. A file of a fixed syntax has the label style "words", so that the makers give the tag of the
    syntax as the cue where they know one (registry_finance.SYNTAX_TAGS: ":20:", "EndToEndId", "SSR DOCS")."""
    tags = {tag for types in registry_finance.SYNTAX_TAGS.values() for by_format in types.values() for found in by_format.values() for tag in found}
    files, cues, tagged = Counter(), 0, 0
    for sheet in sheets:
        if sheet.document_type in wide_sheets.SYNTAX_FILES:
            files[sheet.document_type] += 1
            for value in sheet.values:
                if value.pieces and value.cue:
                    cues += 1
                    tagged += value.cue in tags
                    assert value.cue in tags or not makers.KEY_LABEL.fullmatch(value.cue), (sheet.id, value.entity_type, value.cue)
    assert len(files) >= 8 and cues >= 500 and tagged >= 0.2 * cues, (files, cues, tagged)
    assert wide_sheets.SYNTAX_FILES == set(registry_finance.SYNTAX_FILES) >= {"banking_swift_mt103", "travel_pnr_dump", "workplace_calendar_ics_export"}
    pools = train_sheets.load_pools()["FR"]
    for document_id in sorted(wide_sheets.SYNTAX_FILES):
        styles = {wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of("fr", 100, {}), "FR", taxonomy.DOCUMENT[document_id], "named", pools,
                                     wide_sheets.ADULT).label_style for seed in range(12)}
        assert styles == {"words"}, (document_id, styles)


def test_a_sheet_without_a_helper_gives_the_target_to_no_helper(monkeypatch):
    """A plan of round 4 stopped with an IndexError: the target was the work e-mail of a property listing, a value of the helper of the
    main person, and the scene of that document type names no other person. Such a sheet has no helper: it refuses the value."""
    document = taxonomy.DOCUMENT["health_discharge_summary"]
    monkeypatch.setitem(taxonomy.SCENE, document.id, replace(taxonomy.SCENE[document.id], other_roles=()))
    of_helper = [type_id for type_id in wide_sheets._sheet_types(document.id, "GB", "en") if wide_sheets._of_further_person(document, type_id)]
    assert of_helper
    draft = wide_sheets._Draft(random.Random(3), wide_sheets.Quota.of("en", 100, {}), "GB", document, "named", train_sheets.load_pools()["GB"], wide_sheets.ADULT)
    assert not draft.helps and len(draft.people) == 1
    for type_id in of_helper:
        assert draft.first_owner(type_id) == 0 and not draft.add(type_id, draft.first_owner(type_id))
    assert len(draft.people) == 1 and draft.cast == [taxonomy.SCENE[document.id].main_person] and not draft.values


def test_a_message_format_and_a_card_ask_for_few_words(sheets):
    """Pilot 3: 4 of 7 "too short" rejects asked 160 to 400 words from a shape of 30 to 50 words (a query string, an MT103, a POST body, a
    business card). A message format and a printed card or slip ask for less than 100 words, so the writer side checks no length."""
    short = Counter()
    for sheet in sheets:
        if layout_of(sheet) in wide_sheets.WRITTEN_CELL_LAYOUTS or sheet.document_type in taxonomy.CARD_DOCUMENTS and layout_of(sheet) != "short_text":
            short[sheet.document_type] += 1
            assert wide_sheets.WORDS["record"][0][0] <= sheet.words < 100, (sheet.id, sheet.words)
    assert sum(short.values()) >= 150 and max(wide_sheets.WORDS["record"][0]) < 100, short
    pools = train_sheets.load_pools()["IT"]
    for document_id in ("adtech_tracking_query_string", "banking_swift_mt103", "marketing_form_post_body", "marketing_business_card"):
        made = 0
        for seed in range(40):
            draft = wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of("it", 100, {}), "IT", taxonomy.DOCUMENT[document_id], "named", pools, wide_sheets.ADULT)
            draft.fill()
            if draft.complete():
                made += 1
                assert wide_sheets.WORDS["record"][0][0] <= draft.sheet(f"{document_id}-{seed}", frozenset()).words < 100, (document_id, seed)
        assert made >= 5, (document_id, made)


def test_a_sheet_writes_its_dates_in_digits_in_one_pattern(sheets):
    """The lead's decision D13. Plan of pilot 2: 41.4% of the sheets with two or more dates in digits mixed patterns ("01-07-2002" and
    "05/12/2020" in one form). The makers write the order and the separator of the date style of the sheet; the sampler keeps the year
    at one width ("10/04/66" does not stand beside "27/02/2026")."""
    several = 0
    for sheet in sheets:
        dates = [value.text[piece.start:piece.end] for value in sheet.values for piece in value.pieces if piece.label_class in wide_sheets.DATE_CLASSES]
        patterns = {(re.sub(r"\d", "", date), len(found.group(1) or found.group(2)), bool(found.group(2)))
                    for date in dates if (found := wide_sheets.NUMERIC_DATE.fullmatch(date))}
        several += sum(1 for date in dates if wide_sheets.NUMERIC_DATE.fullmatch(date)) >= 2
        assert len(patterns) <= 1, (sheet.id, dates)
    assert several >= 60
    quota, pools = wide_sheets.Quota.of("en", 100, {}), train_sheets.load_pools()["GB"]
    widths = Counter()
    # a birth date with a two-digit year, then the other dates of the form: 33 of 600 such drafts before and after the label run of
    # gate G2 (with 60 drafts the test stood on 1 draft, and on 0 after the label run)
    for seed in range(300):
        draft = wide_sheets._Draft(random.Random(seed), quota, "GB", taxonomy.DOCUMENT["public_benefit_application"], "named", pools, wide_sheets.ADULT)
        draft.fill()
        widths[draft.year_digits] += 1
    assert widths[2] >= 4 and widths[4] >= 150 and set(widths) <= {0, 2, 4}, widths


def reads_in_date_style(date: str, style: str) -> bool:
    """True if a full date in digits is written in a date style of makers.DATE_STYLES: the separator, the order (the month is 12 at
    most), day and month with two digits or as short as they are, and a year of two or four digits."""
    separator = next(char for char in style if not char.isalpha())
    numbers = {}
    for part, name in zip(date.split(separator), style.split(separator), strict=True):
        if len(part) not in ((2, 4) if name[0] == "Y" else (2,) if len(name) == 2 else (1, 2)) or len(name) == 1 and part.startswith("0"):
            return False
        numbers[name[0]] = int(part)
    return 1 <= numbers["M"] <= 12 and 1 <= numbers["D"] <= 31


def test_a_sheet_saves_its_date_style_and_every_date_in_digits_has_it(sheets):
    """The lead's decision D25. Pilot 3: 8.3% of the documents with two or more dates in digits mixed patterns, because the writer did
    not know the pattern of the sheet and added dates in its own. The sheet now saves the pattern that it drew (WideSheet.date_style)."""
    assert reads_in_date_style("05.03.1987", "DD.MM.YYYY") and reads_in_date_style("5.3.87", "D.M.YYYY") and reads_in_date_style("1987-03-05", "YYYY-MM-DD")
    assert not reads_in_date_style("05.03.1987", "D.M.YYYY") and not reads_in_date_style("5.3.1987", "DD.MM.YYYY")
    assert not reads_in_date_style("25/03/1987", "MM/DD/YYYY") and not reads_in_date_style("05/03/1987", "DD-MM-YYYY")
    styles, dates = Counter(), 0
    for sheet in sheets:
        assert sheet.date_style in makers.DATE_STYLES, sheet.id
        assert sheet.date_style in common.date_styles_for(sheet.country, layout_of(sheet)), sheet.id
        styles[sheet.date_style] += 1
        for value in sheet.values:
            for piece in value.pieces:
                date = value.text[piece.start:piece.end]
                if piece.label_class in wide_sheets.DATE_CLASSES and wide_sheets.NUMERIC_DATE.fullmatch(date):
                    dates += 1
                    assert reads_in_date_style(date, sheet.date_style), (sheet.id, sheet.date_style, value.entity_type, date)
    assert set(styles) == set(makers.DATE_STYLES) and dates >= 1000, (styles, dates)
    for layout in wide_sheets.WRITTEN_CELL_LAYOUTS:  # a message format writes the ISO pattern
        assert {sheet.date_style for sheet in sheets if layout_of(sheet) == layout} == {common.ISO_DATE_STYLE}


def test_a_full_name_in_running_text_allows_its_short_forms(sheets):
    """9 of 97 rejects of pilot 2 were "unlabelled name of a person": the sheet gave "Fintan Kennedy" without short forms and the letter
    said "Dear Mr. Kennedy". A full name in running text allows the surname and the given name alone."""
    in_text = in_fields = with_forms = 0
    for sheet in sheets:
        for value in sheet.values:
            if value.entity_type != "person_full_name" or value.person is None:
                continue
            person = sheet.persons[value.person]
            if value.text != f"{person.given} {person.family}":
                continue
            if is_structured(sheet):
                in_fields += 1
                with_forms += bool(value.forms)
            else:
                in_text += 1
                assert {name for name in (person.given, person.family) if len(name) >= 3} <= set(value.forms), (sheet.id, value.forms)
    assert in_text >= 300 and 0.55 * in_fields <= with_forms <= 0.85 * in_fields, (in_text, in_fields, with_forms)


def test_a_lookalike_never_has_the_shape_of_a_date(sheets):
    """Plan of pilot 2: 298 of 30,000 sheets held a look-alike that copied a birth date or a card expiry ("Form no. 13.12.1960"). Code
    labels a full date by its shape, so such a string cannot be without a label."""
    lookalikes = [value for sheet in sheets for value in sheet.values if not value.pieces]
    same_shape = [value for value in lookalikes if "shape of another value" in value.name]
    assert len(same_shape) >= 30 and not [value.text for value in same_shape if wide_sheets.DATE_SHAPE.fullmatch(value.text)]
    assert not [value.text for value in lookalikes if wide_annotate.CODE_DATE.fullmatch(value.text)]
    assert all(wide_sheets.DATE_SHAPE.fullmatch(text) for text in ("14/11/1981", "13.12.1960", "08/2028", "2026-11-24", "3-4-24"))
    assert not any(wide_sheets.DATE_SHAPE.fullmatch(text) for text in ("4821 0093", "12.345.678", "0412 345 678"))


def test_a_sheet_holds_what_its_document_type_always_holds(sheets):
    """taxonomy.MUST_HOLD: a sheet with named persons holds every type of the list that its country serves, or the same fact in another
    form. wide_pilot2: a passenger message without the name of the passenger and a form post without the page of the form were rejected
    (7 documents); CORE_TYPES asks for one of its types only."""
    checked = other_form = 0
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        if document.no_person or not has_masked_value(sheet):
            continue  # a sheet without a masked value holds only the types that are not masked
        labelled = [value for value in sheet.values if value.pieces]
        held = {value.entity_type for value in labelled}
        per_family = Counter(taxonomy.family(taxonomy.ENTITY[value.entity_type].label_class) for value in labelled)
        exclusive = taxonomy.exclusive_types(document.id, sheet.country)
        record_set = len({value.person for value in labelled if value.block}) > 1
        for type_id in taxonomy.MUST_HOLD.get(document.id, ()):
            family = taxonomy.family(taxonomy.ENTITY[type_id].label_class)
            if type_id not in wide_sheets._sheet_types(document.id, sheet.country, sheet.lang) or wide_sheets._of_helper(document.domain, type_id):
                continue
            if record_set and type_id in wide_sheets.FOREIGN_TYPES | wide_sheets.ORGANISATION_TYPES:
                continue
            names = wide_sheets.WHOLE_NAMES | wide_sheets.NAME_PARTS | wide_sheets.FULL_NAME_TYPES
            # a form, a table or a file gives a place whole or in parts (_Draft._excluded): the postal code and the region stand for the address
            in_parts = is_structured(sheet) and type_id in wide_sheets.WHOLE_ADDRESSES and held & wide_sheets.ADDRESS_PARTS
            same_fact = (held & exclusive.get(type_id, frozenset()) or type_id in names and held & names or in_parts
                         or per_family[family] >= wide_sheets.MAX_PER_FAMILY.get(family, wide_sheets.DEFAULT_MAX_PER_FAMILY))
            assert type_id in held or same_fact, (sheet.id, document.id, type_id)
            checked += 1
            other_form += type_id not in held
    assert checked >= 1500 and other_form <= 0.2 * checked, (checked, other_form)
    quota, pools = wide_sheets.Quota.of("en", 100, {}), train_sheets.load_pools()["GB"]
    for seed in range(20):  # the card number comes before the value that is made from it
        log = wide_sheets._Draft(random.Random(seed), quota, "GB", taxonomy.DOCUMENT["payments_card_support_chat"], "named", pools, wide_sheets.ADULT)
        assert log.add("card_security_code", 0, again=True) and "payment_card_number" in log.made[0], seed
        log.fill()
        assert log.complete()


def test_the_plan_counts_the_drafts_that_it_drops(monkeypatch):
    """A draft that cannot hold what its document type always holds, or the fewest values of its layout, is dropped. The plan counts it
    for the document type and the country (Quota.dropped): in the weights of the next sheets a dropped draft counts like a sheet, so the
    sampler draws a document type less that the makers cannot fill."""
    complete = wide_sheets._Draft.complete
    monkeypatch.setattr(wide_sheets._Draft, "complete", lambda draft: draft.layout != "form" and complete(draft))
    quota, pools = wide_sheets.Quota.of("it", 100, {}), train_sheets.load_pools()
    sheets = [wide_sheets._sheet(random.Random(seed), f"x-{seed}", quota, pools, frozenset()) for seed in range(120)]
    assert all(layout_of(sheet) != "form" for sheet in sheets) and len(sheets) == 120
    forms = sum(drops for (document_id, country), drops in quota.dropped.items() if taxonomy.DOCUMENT[document_id].layout == "form" and country == "IT")
    assert forms >= 20 and forms >= 0.8 * sum(quota.dropped.values()), quota.dropped.most_common(5)


def test_both_writers_write(sheets):
    writers = Counter(sheet.writer for sheet in sheets)
    assert set(writers) == wide_write.ALLOWED_MODELS and 0.56 <= writers["claude-haiku-5-5"] / len(sheets) <= 0.64


# ---------- the plan ----------

def test_every_language_and_country_appears(sheets, plan):
    assert Counter(sheet.lang for sheet in sheets) == dict.fromkeys(taxonomy.LANGUAGE_COUNTRIES, PER_LANG)
    assert {sheet.country for sheet in sheets} == set(taxonomy.COUNTRY_KEYS) and all(LANGUAGE[sheet.country] == sheet.lang for sheet in sheets)
    assert all(sheet.country in taxonomy.DOCUMENT[sheet.document_type].countries or not taxonomy.DOCUMENT[sheet.document_type].countries for sheet in sheets)
    for sheet in sheets:  # only entity types of the document type or of the background, served in the country
        allowed = {entity.id for entity in taxonomy.sheet_entity_types(sheet.document_type, sheet.country)}
        held = {value.entity_type for value in sheet.values if value.pieces}
        # the labelled twin of a value, or the type that stands in for it, is the one type that the document type need not list
        assert held <= allowed | {twin for type_id in taxonomy.LABELLED_TWINS if type_id in held for twin in wide_sheets.labelled_twins(type_id, sheet.country, sheet.lang)}, sheet.id
        assert all(makers.serves(value.entity_type, sheet.country, sheet.lang) for value in sheet.values if value.pieces)
    # 600 sheets over about 500 document types can miss two small domains (gambling has 3 document types, workplace 6: 0 to 3 sheets each in
    # 500); the plan of 5,000 sheets must use every domain (test_the_plan_of_the_full_set)
    assert all(language["domains_used"] >= len(taxonomy.DOMAINS) - 2 for language in plan["languages"].values())


def test_floors_follow_the_taxonomy():
    for lang in taxonomy.LANGUAGE_COUNTRIES:
        floors, served = wide_sheets.class_floors(lang), wide_sheets.served_types(lang)
        types_of = Counter(taxonomy.ENTITY[type_id].label_class for type_id in served)
        assert floors["PERSON_NAME"] == types_of["PERSON_NAME"] * taxonomy.TYPE_FLOOR >= taxonomy.CLASS_FLOOR_MASKED == floors["CARD_EXPIRY"]
        assert floors["HEALTH_CONDITION"] == types_of["HEALTH_CONDITION"] * taxonomy.TYPE_FLOOR > taxonomy.CLASS_FLOOR_OTHER == floors["GENDER"] == floors["LOCATION"]
        # the product masks company data by default (owner decision of 2026-11-26): the bank code and the company number have the floor of a masked class
        assert floors["BANK_ROUTING_CODE"] == floors["COMPANY_ID"] == taxonomy.CLASS_FLOOR_MASKED and taxonomy.masked_by_default("COMPANY_ID")
        # the classes that label space v2 added have their own floor (decision D41), and one language can have its own (LANGUAGE_FLOORS)
        assert floors["BIOMETRIC_ID"] == floors["TRAVEL_BOOKING_REFERENCE"] == floors["PLACE_OF_BIRTH"] == floors["TAX_ID"] == 3400
        assert floors["MEDICATION"] == floors["GENETIC_DATA"] == floors["SUBSTANCE_USE"] == floors["MEDICAL_CODE"] == 2600
        assert floors["SOCIAL_SECURITY_NUMBER"] == (1300 if lang == "it" else 3400)
        assert all(floor >= types_of[name] * taxonomy.TYPE_FLOOR for name, floor in floors.items() if (name, lang) not in taxonomy.LANGUAGE_FLOORS)
        assert set(floors) == set(taxonomy.CLASS) and len(floors) == 70
        assert not any(taxonomy.ENTITY[type_id].source == "annotator" or taxonomy.status(type_id) == "planned" for type_id in served)
        assert {name for name in floors if not any(taxonomy.ENTITY[type_id].label_class == name for type_id in served)} == NO_SHEET_VALUE[lang]
        assert {"AMOUNT"} <= NO_SHEET_VALUE[lang] <= MAY_LACK_A_SHEET_VALUE, (lang, NO_SHEET_VALUE[lang])


# (Until the document lists of wave 3, package doc-lists, BIOMETRIC_ID stood on one document type and had 5 values per language in this
# set: it was left out of the two checks below. Fix round of wave 3, measured on this set: 27 to 35 values per language, 0.49 to
# 0.74 of the middle class; no class with a floor of its own is under its minimum in a language.)


def test_a_small_plan_fills_every_floor_in_proportion(plan):
    """600 sheets per language reach about 1.5% of the floors. No class with a sheet value and no entity type that enough document types
    list is far below the middle class or type."""
    for lang, language in plan["languages"].items():
        classes = {name: entry["planned"] / entry["floor"] for name, entry in language["classes"].items() if name not in NO_SHEET_VALUE[lang]}
        # a class whose values a sheet holds once (one identity document, one licence) gets no value beside its target sheets; the list
        # reviews of round 3 left the driving licence and the residence permit in few document types (coherence goes before the floors)
        assert min(classes.values()) >= 0.1 * statistics.median(classes.values()), (lang, min(classes, key=classes.get))
        types = {type_id: entry["planned"] / entry["floor"] for type_id, entry in language["types"].items()}
        # nearly every served type is on a sheet: a type without a value is one that few document types list
        without_value = [type_id for type_id, ratio in types.items() if not ratio]
        assert len(without_value) <= 4 and all(language["types"][type_id]["document_types"] <= 6 for type_id in without_value), (lang, without_value)
        wide = {type_id: ratio for type_id, ratio in types.items() if language["types"][type_id]["document_types"] >= 8}
        assert min(wide.values()) >= 0.2 * statistics.median(types.values()), (lang, min(wide, key=wide.get))


def test_the_branch_code_of_a_bank_brings_the_account_that_it_is_cut_from():
    """The Italian bank branch code (ABI and CAB; 16 document types) had 0 values in 3,600 sheets after build round 5, wave 2 (8 to
    19 in the other languages). Its maker cuts it from the account of the person. In Italian the one national account type is over
    its share of BANK_ACCOUNT (the bank files with a floor fill the class with the IBAN of another country), so the sheet took no
    account and the branch code was never made. The account is now a needed value of the branch code (wide_sheets.NEEDS)."""
    assert set(wide_sheets.NEEDS["bank_branch_code"]) == set(makers.AFTER["bank_branch_code"]) and "bank_account_it" in wide_sheets.NEEDS["bank_branch_code"]
    pools, made = train_sheets.load_pools()["IT"], 0
    for seed in range(30):
        quota = wide_sheets.Quota.of("it", 100, {"bank_account_it": 500})
        assert quota.over_share("bank_account_it")
        draft = wide_sheets._Draft(random.Random(seed), quota, "IT", taxonomy.DOCUMENT["banking_details_slip"], "named", pools, wide_sheets.ADULT)
        if draft.add("bank_branch_code", draft.first_owner("bank_branch_code")):
            assert "bank_account_it" in draft.made[0], seed
            made += 1
    assert made >= 20, made  # 0 of 30 before, 28 of 30 after


def test_the_plan_of_the_full_set(plan, big_plan):
    """5,000 sheets per language: most document types are used, none above its cap, and each class and type below its floor has a reason.
    After the list reviews of round 3 some document types list too few entity types for the fewest values of their layout
    (taxonomy.MIN_SHEET_VALUES: 6), in every country or in some: a language uses 93.6% to 97.7% of its document types, the six
    languages together 554 of 564 (with 8 as the fewest values of a form, a table and a CSV file: 87% to 95%, and 541 of 564)."""
    usage = Counter()
    for lang, language in big_plan["languages"].items():
        assert language["document_types_used"] >= 0.92 * language["document_types_available"], lang
        assert language["domains_used"] == len(taxonomy.DOMAINS) and set(language["countries"]) == set(taxonomy.LANGUAGE_COUNTRIES[lang])
        assert 0.15 <= language["sheets_without_masked_value"] / PLAN_PER_LANG <= 0.25
        for group in ("classes", "types"):
            for name, entry in language[group].items():
                assert bool(entry["below_floor"]) == (entry["planned"] < entry["floor"]), (lang, name)
        without = {name for name, entry in language["classes"].items() if entry["below_floor"].startswith("no entity type")}
        assert without == NO_SHEET_VALUE[lang]
        # a small set is a scaled copy of a large one: the spans of a class per sheet are about the same
        small = plan["languages"][lang]["classes"]
        for name, entry in language["classes"].items():
            if entry["planned"] >= 300:
                assert 0.5 <= (small[name]["planned"] / PER_LANG) / (entry["planned"] / PLAN_PER_LANG) <= 2, (lang, name)
        usage[lang] = language["document_type_cap"]
    # A document type with a floor (taxonomy.DOCUMENT_FLOORS, decision D40) is free of the cap and of the rule "at most 5 times the
    # mean": it reaches its floor in every language (to one sheet, the rounding of Quota.under_floor) and stays under 1.2 times its floor
    # or the cap of every type.
    without_floor = {document_id: count for document_id, count in big_plan["document_types"].items() if document_id not in taxonomy.DOCUMENT_FLOORS}
    assert max(without_floor.values()) <= sum(usage.values())  # a document type of every language: the six caps together
    assert len(big_plan["document_types"]) >= 0.97 * len(taxonomy.DOCUMENT_TYPES)
    assert max(without_floor.values()) <= 5 * statistics.mean(big_plan["document_types"].values())
    for lang, language in big_plan["languages"].items():
        for document_id, entry in language["document_floors"].items():
            assert entry["floor_sheets"] - 1 <= entry["planned"] <= entry["cap"], (lang, document_id, entry)
            assert entry["cap"] == max(language["document_type_cap"], -(-1.2 * entry["floor"] * PLAN_PER_LANG // 1)), (lang, document_id, entry)
    # Bare numbers (decision D40): a bare value or a table without a header on 1% of the plan, a document number in the place of its
    # name on 4%
    writers, sheets_of_plan = big_plan["variations"]["writer"], big_plan["sheets"]
    assert 0.005 <= (writers["no_cue_bare_value"] + writers["table_without_header"]) / sheets_of_plan <= 0.015, writers
    assert 0.03 <= writers[wide_sheets.IN_PLACE_VARIATION] / sheets_of_plan <= 0.05, writers
    assert json.loads(json.dumps(big_plan))["sheets"] == PLAN_PER_LANG * len(taxonomy.LANGUAGE_COUNTRIES)
    writer_variations = {variation.id for variation in taxonomy.VARIATIONS if variation.stage == "writer"} - set(wide_sheets.WRITER_NOT_HONOURED)
    assert set(big_plan["variations"]["writer"]) == writer_variations
    # The lead's decision D31. Forms were 11.5% of the plan of round 3 (22.6% in round 2): about 100 form types about persons waited for
    # the plain sheets of the few forms without a person. The zone of a visa had no value: the scan of a passport had to hold the zone of
    # the passport of a national.
    assert big_plan["layouts"]["form"]["share_of_sheets"] >= 0.15, big_plan["layouts"]["form"]
    # Per language too (review of build round 5, plans of 12,000: 10.0% in Italian and 12.7% in Portuguese, because the sheets that the
    # sampler steered for the bare numbers took the place of the draws that give the forms their plain sheets). After the fix a set
    # of 3,600 had 18.5% to 22.7% per language (one seed).
    forms = {lang: language["layout_shares"]["form"] for lang, language in big_plan["languages"].items()}
    assert min(forms.values()) >= 0.13, forms
    # (wave 2, package makers-ids, moves the zone of a visa to its own document type, immigration_visa_page_scan: the count then comes
    # from that type; tests/test_joint_sampler.py checks that such a sheet holds the zone)
    visas = {lang: language["types"]["mrz_td2_or_visa"]["planned"] for lang, language in big_plan["languages"].items()}
    assert min(visas.values()) >= 1 and sum(visas.values()) >= 30, visas  # 91 in a plan of round 4 (seed 21), 7 to 20 per language
    # Build round 5, wave 3 (package legal-dates; never run in the wave). The two document types of case law have a floor of 1% in
    # every language (the loop over document_floors above checks it). Decision D40, E1: 10% or more of the DATE values hold a year before
    # 2010; 5% or more of the birth dates a year from 2010 on; of the dates with a year before 1980, 30% or more are no birth date (in
    # the sets before round 5: 0 of 475). Plans of 300 sheets in the wave: 16.5%, 6.7% and 22.6% (n = 176, 45 and 31 values).
    assert all({"legal_case_law_opinion", "legal_citation_rows"} <= set(language["document_floors"]) for language in big_plan["languages"].values())
    dates = big_plan["dates"]
    assert dates["date_values_before_2010"] >= 0.10 * dates["date_values"], dates
    assert dates["birth_dates_from_2010"] >= 0.05 * dates["birth_dates"], dates
    assert dates["dates_before_1980_not_of_birth"] >= 0.30 * dates["dates_before_1980"], dates
    # Fix round of wave 3 (never run in the wave). Measured on the set of 3,600 sheets after the fix round: 16.3% (303 of 1,864), 6.8%
    # (36 of 530) and 24.4% (82 of 336): the third share is under its bound there, and the bound is a lead decision.
    # The plan-level check of package doc-lists (decision D41.3 and D41.4). Each class with a floor of its own is listed by 8 document
    # types or more and their caps hold 1.5 times its target. The plan does not bring every such class to 90% of its target: the bounds
    # here are those of the plan check of the 30,000-sheet training set. No class is under its minimum (half of its target), and at
    # most PAIRS_UNDER_90_MOST pairs of a class and a language are under 90% (67 in the plan of that set, 69 in this plan, the lowest
    # at 59% of its target).
    under = {}
    for lang, language in big_plan["languages"].items():
        own = {name: entry for name, entry in language["classes"].items() if name in taxonomy.CLASS_FLOORS and entry["served_types"]}
        assert all(entry["listed_by"] >= wide_sheets.LEAST_LISTING and entry["capacity"] >= wide_sheets.CAPACITY_FACTOR * entry["target"] for entry in own.values()), (
            lang, {name: (entry["listed_by"], entry["capacity"], entry["target"]) for name, entry in own.items()})
        assert not [name for name, entry in language["classes"].items() if entry["under_minimum"]], lang
        under.update({(lang, name): entry["ratio_to_target"] for name, entry in own.items() if entry["under_90"]})
    assert len(under) <= PAIRS_UNDER_90_MOST, under


def test_counts_of_an_earlier_run_move_the_plan(sheets):
    """With the values of accepted documents, the sampler goes on from there: fewer sheets get a value of a class that is full.
    Fix round of wave 3 (gate G3: 60 and 50 in English, ratio 0.83). Measured on the English sheets of that tree: without the counts
    21 of 70 such sheets had the type as their target, 44 as a fill value and 5 as a type that the document always holds; with the
    counts 0, 34 and 4 (results/logs/v2_build/legal-dates/fix/counts_mechanism.json). So the ratio is about 0.55 to 0.7, and on the
    60 sheets of one language it moved from 0.55 to 0.83 in five builds (64 and 35, 55 and 38, 58 and 41, 60 and 50, 70 and 38). The
    counts now stand for three languages: three times the sheets, the same bound."""
    counted = ("en", "fr", "es")
    full = {lang: {type_id: 100_000 for type_id in wide_sheets.served_types(lang) if taxonomy.ENTITY[type_id].label_class in ("IP_ADDRESS", "CRYPTO_WALLET", "PRIVATE_KEY")}
            for lang in counted}
    fresh, more = sheets, wide_sheets.build_sheets("unit", PER_LANG, SEED, full)
    new = [sum(1 for sheet in built if sheet.lang in counted and any(piece.entity_type in full[sheet.lang] for value in sheet.values for piece in value.pieces))
           for built in (fresh, more)]
    assert new[0] >= 120 and new[1] < 0.78 * new[0], new
    assert [sheet for sheet in fresh if sheet.lang not in counted] == [sheet for sheet in more if sheet.lang not in counted]
    report = wide_sheets.plan(more, PER_LANG, full)
    assert report["languages"]["en"]["classes"]["IP_ADDRESS"]["planned"] >= 300_000 and not report["languages"]["en"]["classes"]["IP_ADDRESS"]["below_floor"]


# ---------- the fixes after the first build ----------

# Classes of identifiers: a column of one is a numeric identifier when its first value holds no letter.
IDENTIFIER_CLASSES = {
    "NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "HEALTH_ID", "PROFESSIONAL_LICENCE", "VEHICLE_ID", "PASSPORT_NUMBER", "BANK_ACCOUNT", "RESIDENCE_PERMIT",
    "COMPANY_ID", "DRIVING_LICENCE_NUMBER", "PROPERTY_ID", "CUSTOMER_ID", "BIOMETRIC_ID", "EMPLOYEE_STUDENT_ID", "PIN_OR_CODE", "REFERENCE_NUMBER",
    "TRAVEL_BOOKING_REFERENCE", "DEVICE_ID", "CASE_NUMBER", "BANK_ROUTING_CODE", "PARTIAL_IDENTIFIER", "PAYMENT_CARD", "CARD_SECURITY_CODE", "CARD_EXPIRY",
}
# entity type -> the youngest age of a person with such a value (the Unfit rules of makers/contact.py and makers/pooled.py)
MIN_AGE = {
    **dict.fromkeys(("marital_status", "occupation_or_job_title", "employment_status", "security_clearance_or_military_status", "trade_union_membership",
                     "political_party_membership", "payment_default_status", "family_composition", "email_address_work", "phone_extension", "salary_or_income",
                     "tax_or_asset_fact", "balance_or_debt", "date_of_employment"), 16),
    "degree_or_qualification": 17, "credit_score": 18, "pregnancy_or_reproductive_status": 14, "sexual_orientation_term": 14,
}


def test_a_record_set_writes_each_column_like_its_first_row(sheets):
    """The rule "Agreement inside one column" of makers: one format per column, and one shape for dates in digits, phone numbers, amounts
    and numeric identifiers. The first build held several date formats in 571 of 635 date columns."""
    checked = mixed = cells = filled = 0
    for sheet in sheets:
        columns = columns_of(sheet)
        for (type_id, _), values in columns.items():
            assert len({value.format for value in values}) == 1, (sheet.id, type_id, [value.text for value in values])
            label_class, first = taxonomy.ENTITY[type_id].label_class, values[0].text
            digits_only = not any(char.isalpha() for char in first)  # a month in words and a syslog day ("Aug  9") have no fixed shape
            amount = label_class == "INCOME" and any(char.isdigit() for char in first)
            if len(values) >= 2 and (label_class in ("DATE", "TIMESTAMP", "DATE_OF_BIRTH", "PHONE", *IDENTIFIER_CLASSES) and digits_only or amount):
                checked += 1
                # the balances of the accounts of one person differ in size: the groups of digits of an amount count once ("R$ 416", "R$ 4.336")
                shapes = {re.sub(r"9(?:[ .,'’]9)+", "9", shape(value.text)) if amount else shape(value.text) for value in values}
                mixed += len(shapes) > 1
        rows = {value.person for value in sheet.values if value.block and value.pieces and value.person is not None}
        if len(rows) >= 2:  # a record set with persons: the sheet tells its rows apart
            cells += len(columns) * len(rows)
            filled += sum(len(values) for values in columns.values())
    assert checked >= 100 and mixed <= 0.02 * checked, (mixed, checked)
    assert cells >= 2000 and filled >= 0.9 * cells, (filled, cells)


def test_the_layout_does_not_tell_if_a_document_holds_personal_data(sheets):
    """The first build: 99% of the forms and 37% of the prose documents held a masked value, and four layouts had 0.1% to 1% of the sheets."""
    by_layout, sheets_of = defaultdict(list), Counter(layout_of(sheet) for sheet in sheets)
    for sheet in sheets:
        if sheet.document_type not in wide_sheets.OUTSIDE_THE_SHARE:
            by_layout[layout_of(sheet)].append(has_masked_value(sheet))
    assert set(by_layout) == set(taxonomy.LAYOUTS)
    # The product masks the numbers of a company and the bank codes by default (owner decision of 2026-11-26). Every document type of a
    # file of fixed-width records lists one: the layout has no sheet without a masked value (before the decision: the ledger export of
    # a company), and its share is not held. The sampler of wave 2 gives the bank messages their sheets without a masked value (D40).
    # (the lead's answer A5 of build round 5: 30% of the sheets of this layout hold no masked value, MASKED_SHARE, as soon as the taxonomy
    # has a file of fixed-width records without a bank code, an account and the number of a company; then the layout leaves always_masked)
    # Lead decision B2 of gate G2 (answer A5), in the tree since package sampler-2: the article master file of a retailer gives the
    # plain sheets of the layout (its columns are plain numbers of the file), so no layout tells the mask. The bank messages with a
    # floor (MT940, BAI2, MT103) stand outside the share: each holds an account. The article file has a floor of its own
    # (taxonomy.DOCUMENT_FLOORS: the steer of the supply), so the share of the layout is a limit, not a target: at most 70% of the
    # files that are no bank message hold a masked value. Before: 125 of 125 sheets of the layout held a masked value. Without the
    # floor the plan drew 3 article files and the layout fell to 87 sheets. With it (this set): 128 sheets; 30 article files, 60 bank
    # messages and 38 other files; 30 of 128 (23%) hold no masked value, 30 of the 68 that are no bank message (44%).
    assert all(wide_sheets._layouts_with_plain_sheets(lang) == set(taxonomy.LAYOUTS) for lang in LANGUAGE.values())
    assert wide_sheets.MASKED_SHARE["fixed_width"] == 0.70
    assert wide_sheets.OUTSIDE_THE_SHARE == {"banking_mt940_statement", "banking_bai2_file", "banking_swift_mt103"}
    for layout, masked in by_layout.items():
        if layout == "fixed_width":
            assert 0.4 <= sum(masked) / len(masked) <= wide_sheets.MASKED_SHARE[layout] + 0.08, (layout, sum(masked), len(masked))
        else:
            assert abs(sum(masked) / len(masked) - wide_sheets.MASKED_SHARE[layout]) <= 0.08, (layout, sum(masked), len(masked))
        assert sheets_of[layout] >= 0.015 * len(sheets), (layout, sheets_of[layout])
    articles = sum(1 for sheet in sheets if sheet.document_type == "retail_article_master_file")
    assert articles >= 0.9 * taxonomy.DOCUMENT_FLOORS["retail_article_master_file"] * len(sheets), articles  # the floor: 28.8 sheets
    assert sheets_of["fixed_width"] >= 0.03 * len(sheets) and articles >= 0.18 * sheets_of["fixed_width"], (sheets_of["fixed_width"], articles)  # 3.5% of the plan before
    assert 0.70 <= wide_sheets.MASKED_SHARE["prose"] < wide_sheets.MASKED_SHARE["form"] <= 0.90
    plain = [sheet for sheet in sheets if is_structured(sheet) and not has_masked_value(sheet)]
    anonymous = [sheet for sheet in plain if sheet.document_type in wide_sheets.ANONYMOUS_DOCUMENTS]
    assert len(anonymous) >= 5 and len(plain) - len(anonymous) >= 60
    for sheet in plain:  # a form without a masked value is about no person, or it is anonymous by nature (its list has no name: the sheet lists no person)
        assert not sheet.persons and (sheet.document_type in wide_sheets.ANONYMOUS_DOCUMENTS or taxonomy.DOCUMENT[sheet.document_type].no_person), sheet.id


# Label space v2 took the time stamps out of DATE and the regions and the countries out of LOCATION. The generic type of what is left
# gives most of its class. Measured on this set (600 sheets per language, seed 11; 348 to 382 DATE values and 151 to 173 LOCATION values
# per language): date_event 64.7% (de) to 74.5% (en) of DATE (5 served types), city 83.1% (es) to 88.9% (de) of LOCATION (2 served
# types; the other one, the district, stands on few document types). Each bound is the highest measured share plus a few values, so
# that a change of the sampler that raises the share fails here. Who takes an entry out (the bound of every other class is 0.6):
# - LOCATION: package pools-places (wave 3, task 1) moves the departments and the counties to district_or_county; the owner of this
#   file in wave 3 (package legal-dates) measures the share again and lowers or removes the entry.
# - DATE: no package of build round 5 lowers the share of date_event. The plan report of the sampler (wave 2, task 2) flags the class
#   (decision D41.4: above 60% with 3 or more served types); the lead decides at gate G2 if a package gets the task.
# (wave 2: the pools of the district lose labels until the label run of gate G2, and city gives 82% to 93% of LOCATION on the tree of
# the wave, with the sheet builder of before the wave too: 83% to 92%. After the label run of gate G2 the county, the canton and the
# province are labels of district_or_county again: city gives 80% to 92.3% of LOCATION in seven builds of this set (seeds 11 and 12,
# old and new sheet builder; the highest: 131 of 142 in Spanish). The cause is not the labels: LOCATION has two served types, and a
# sheet takes the town beside every street line and every postal code (_Draft.add, again=True), while the district stands on few
# document types. The bound stays 0.95 until package pools-places moves the departments and the counties.)
GENERIC_TYPE_AFTER_SPLIT = {"DATE": ("date_event", 0.78), "LOCATION": ("city", 0.95)}


def test_no_entity_type_takes_most_of_its_class(plan):
    """The first build: date_event gave 79% of the DATE values, order_invoice_ticket_number 89% of REFERENCE_NUMBER, company_name 65% of
    ORGANIZATION. A row of a record set and a value that a sheet needs can go over the share by a few values."""
    checked = 0
    for lang, language in plan["languages"].items():
        by_class = defaultdict(dict)
        for type_id, entry in language["types"].items():
            by_class[entry["class"]][type_id] = entry["planned"]
        for label_class, planned in by_class.items():  # not a class with a type that is rare by decision (test_rare_entity_types_stay_rare)
            # (a class with one common type beside its rare types gives that type no limit; NATIONAL_ID has several common types)
            # (and not a class whose one national type stands beside a generic number of another country: wide_sheets.type_shares)
            common_types = [type_id for type_id in planned if type_id not in wide_sheets.type_shares(lang)]
            if len(planned) >= 2 and sum(planned.values()) >= 100 and len(common_types) >= (1 if len(common_types) == len(planned) else 2):
                checked += 1
                top, share = GENERIC_TYPE_AFTER_SPLIT.get(label_class, ("", 0.6))
                assert max(planned.values()) <= share * sum(planned.values()), (lang, label_class, max(planned, key=planned.get))
                assert not top or max(planned, key=planned.get) == top, (lang, label_class)
    assert checked >= 40
    quota = wide_sheets.Quota.of("en", 100, {"date_event": 60, "datetime_timestamp": 40, "card_expiry_date": 500})
    assert quota.over_share("date_event") and not quota.over_share("datetime_timestamp")
    assert not quota.over_share("card_expiry_date")  # the only served type of its class


def test_a_generic_number_of_another_country_is_rare_beside_a_national_type():
    """Decision D43: the generic types (a cue and a free shape) fill a class where a country has no number of its own. Review of build
    round 5 (plan of 12,000): the generic type gave 30% of the social security numbers in English, 27% in German and 35% in
    Portuguese, where every country has its own number. Its share is now the share of the countries of the language without a
    national type of the class, 10% at least and 45% at most; no limit where it is the only served type of its class."""
    shares = {lang: wide_sheets.type_shares(lang) for lang in taxonomy.LANGUAGE_COUNTRIES}
    assert wide_sheets.GENERIC_TYPES == ("tax_id_other_country", "social_security_number_other_country", "residence_permit_other_country", "health_id_other_country")
    # the health number of another country (wave 3; review of gate G3: no share): a tenth where every country has a health number of
    # its own, more where some have none (Quebec; Mexico and Colombia). It keeps its cue like the other generic numbers.
    health = "health_id_other_country"
    assert [round(shares[lang][health], 2) for lang in ("en", "fr", "es", "de", "it", "pt")] == [0.1, 0.25, 0.45, 0.1, 0.1, 0.1] and health in wide_sheets.KEEPS_ITS_CUE
    assert wide_sheets.Quota.of("de", 100, {"de_kvnr": 500, health: 56}).over_share(health) and not wide_sheets.Quota.of("de", 100, {"de_kvnr": 500, health: 40}).over_share(health)
    assert all(wide_sheets.RARE_TYPE_SHARE.items() <= of_language.items() for of_language in shares.values())
    ssn = "social_security_number_other_country"
    assert shares["en"][ssn] == shares["de"][ssn] == shares["pt"][ssn] == wide_sheets.GENERIC_TYPE_SHARE == 0.1
    assert shares["fr"][ssn] == 0.25 and shares["es"][ssn] == wide_sheets.TOP_TYPE_SHARE  # Belgium has no type of its own; in Spanish only Mexico has one
    assert ssn not in shares["it"]  # the only served type of its class there
    # A visa number is no national residence permit number (review of gate G3: since the visa number is served in German and Italian,
    # the generic permit number had the share 0.10 there, and 8 of 9 and 6 of 7 RESIDENCE_PERMIT values of 3,600 sheets were visa
    # numbers). Only a type of some countries counts as a national type: in German and Italian the generic number has no share of
    # its own and takes turns with the visa number; in French and Portuguese two of four and one of two countries have no permit.
    permit = "residence_permit_other_country"
    assert permit not in shares["de"] and permit not in shares["it"] and not taxonomy.ENTITY["visa_number"].countries
    assert shares["fr"][permit] == shares["pt"][permit] == shares["es"][permit] == wide_sheets.TOP_TYPE_SHARE and round(shares["en"][permit], 6) == 0.2
    for lang in ("de", "it"):
        quota = wide_sheets.Quota.of(lang, 100, {"visa_number": 6, permit: 1})
        assert quota.over_share("visa_number") and not quota.over_share(permit) and quota.ratio(permit) < quota.ratio("visa_number")
    national = next(type_id for type_id in wide_sheets.served_types("de") if taxonomy.ENTITY[type_id].label_class == "SOCIAL_SECURITY_NUMBER" and type_id != ssn)
    assert wide_sheets.Quota.of("de", 100, {national: 500, ssn: 56}).over_share(ssn)  # 57 of 557 is over 10%
    assert not wide_sheets.Quota.of("de", 100, {national: 500, ssn: 40}).over_share(ssn)
    assert not wide_sheets.Quota.of("it", 100, {ssn: 500}).over_share(ssn)
    for lang in taxonomy.LANGUAGE_COUNTRIES:  # each share is a share, and a generic type with a share stands beside a national type
        for type_id in wide_sheets.GENERIC_TYPES:
            national = [other for other in wide_sheets.served_types(lang)
                        if taxonomy.ENTITY[other].countries and taxonomy.ENTITY[other].label_class == taxonomy.ENTITY[type_id].label_class]
            assert (type_id in shares[lang]) == bool(national and type_id in wide_sheets.served_types(lang)), (lang, type_id)
            assert wide_sheets.GENERIC_TYPE_SHARE <= shares[lang].get(type_id, 0.1) <= wide_sheets.TOP_TYPE_SHARE


def test_a_generic_number_gets_a_tenth_in_a_country_with_a_national_type(sheets):
    """Lead decision at gate G2: the share 0.10 of a generic number of another country holds where a national type exists. The share
    of a language (type_shares) counts the countries without a national type, so in a language with such a country the generic
    number also stood in the countries that have their own number: 8 of 22 social security numbers of Mexican sheets and 4 of 10
    permit numbers of Portuguese sheets in 3,600 sheets. One rule for the four generic types (Quota.crowds_out): in a country that
    serves a national type of the class the generic number gets a tenth of the values of the class of that country, counted with
    every row of a list of persons; in a country without one it fills the class as before."""
    ssn, permit = "social_security_number_other_country", "residence_permit_other_country"
    assert wide_sheets._has_national_type("SOCIAL_SECURITY_NUMBER", "MX", "es") and not wide_sheets._has_national_type("SOCIAL_SECURITY_NUMBER", "ES", "es")
    assert not wide_sheets._has_national_type("RESIDENCE_PERMIT", "DE", "de")  # the number of a visa is a type of every country
    quota = wide_sheets.Quota.of("es", 100, {})
    assert not quota.crowds_out(ssn, "ES") and not quota.crowds_out("mx_nss", "MX") and quota.crowds_out(ssn, "MX")  # the national number comes first
    quota.in_country["SOCIAL_SECURITY_NUMBER", "MX"], quota.in_country[ssn, "MX"] = 24, 2
    assert not quota.crowds_out(ssn, "MX") and quota.crowds_out(ssn, "MX", values=2)  # 3 of 25 fit a tenth and the slack; the 2 rows of a list do not
    quota.in_country[ssn, "MX"] = 3
    assert quota.crowds_out(ssn, "MX") and not quota.crowds_out(ssn, "CO")
    draft = draft_of("payroll_question_email", "MX")
    draft.quota.in_country["SOCIAL_SECURITY_NUMBER", "MX"], draft.quota.in_country[ssn, "MX"] = 24, 3
    assert ssn in draft.types and not draft.add(ssn, draft.first_owner(ssn), again=True)  # also for a value that the sheet asks for
    values, generic = Counter(), Counter()
    for sheet in sheets:
        for value in sheet.values:
            for type_id in wide_sheets._value_types(value):
                label_class = taxonomy.ENTITY[type_id].label_class
                if label_class in wide_sheets.GENERIC_CLASSES:
                    key = (label_class, sheet.country, wide_sheets._has_national_type(label_class, sheet.country, sheet.lang))
                    values[key] += 1
                    generic[key] += type_id in wide_sheets.GENERIC_TYPES
    over = {key: (generic[key], total) for key, total in values.items() if key[2] and generic[key] > wide_sheets.GENERIC_TYPE_SHARE * total + 1}
    assert not over, over
    with_own = [key for key in values if key[2]]
    assert len(with_own) >= 40 and sum(generic[key] for key in with_own) <= 0.08 * sum(values[key] for key in with_own)
    # where no national type exists the generic number still fills the class
    without = Counter()
    for key in values:
        without[key[0]] += generic[key] * (not key[2])
    assert all(without[label_class] >= 6 for label_class in ("SOCIAL_SECURITY_NUMBER", "TAX_ID", "RESIDENCE_PERMIT")), without  # 33, 11 and 33 on this plan


def test_a_target_of_a_small_part_of_a_country_gets_a_person_who_lives_there(monkeypatch):
    """Review of gate G3: the Northern Irish health number (gb_hc_number) had 1 value in 600 English sheets. Only a person with a home
    in Northern Ireland holds it (12 of the 216 places of the British pool), and the sampler tried three persons for a target: in
    that set it was the target of 29 sheets, 98 persons were tried and 1 lived there. The sampler now tries more persons for such
    a target (wide_sheets.RARE_HOME_TYPES)."""
    assert set(wide_sheets.RARE_HOME_TYPES) == {"gb_hc_number"}
    pools, targets, document = train_sheets.load_pools(), wide_sheets._targets, taxonomy.DOCUMENT["health_referral_letter"]
    assert "gb_hc_number" in wide_sheets._sheet_types(document.id, "GB", "en")

    def number_first(rng, quota, country):  # the number is the first target of every sheet; then the targets of the plan
        yield "gb_hc_number", document, "named", False, ""
        yield from targets(rng, quota, country)

    monkeypatch.setattr(wide_sheets, "_targets", number_first)
    # the other health numbers have values already, so that the number is not over its share of the class after its first value
    counts = {type_id: 40 for type_id in wide_sheets.served_types("en") if taxonomy.ENTITY[type_id].label_class == "HEALTH_ID" and type_id != "gb_hc_number"}
    quota, rng = wide_sheets.Quota.of("en", 2000, counts), random.Random(4)
    monkeypatch.setattr(quota, "country", lambda rng: "GB")
    built = [wide_sheets._sheet(rng, f"x-{index}", quota, pools, frozenset()) for index in range(30)]
    held = sum(1 for sheet in built if any(value.entity_type == "gb_hc_number" for value in sheet.values))
    assert held >= 24, held


def test_lookalikes_have_several_written_forms(sheets):
    """The first build: 27% of the documents held a duration written "N h MM min" and 19% a free service number in one pattern."""
    forms = Counter()
    for sheet in sheets:
        forms.update({(value.name.split(";")[0], shape(value.text)) for value in sheet.values if not value.pieces and not wide_write.is_name_word(value)})
    assert max(forms.values()) <= 0.08 * len(sheets), forms.most_common(3)
    rng = random.Random(1)
    for by_language in (wide_sheets.DURATIONS, wide_sheets.CLOCK_TIMES, wide_sheets.TIME_RANGES, wide_sheets.QUANTITIES, wide_sheets.PERCENTAGES,
                        wide_sheets.MEASURES, wide_sheets.RATINGS, wide_sheets.PAGE_REFERENCES):
        make = wide_sheets._written(by_language)
        for lang in taxonomy.LANGUAGE_COUNTRIES:
            assert len({shape(make(rng, lang)) for _ in range(300)}) >= 3, (lang, by_language[lang])
    assert set(wide_sheets.FREEPHONE) == set(wide_sheets.SHORT_NUMBERS) == set(taxonomy.COUNTRY_KEYS)
    assert all(len(patterns) >= 3 for patterns in wide_sheets.FREEPHONE.values())
    words = [(sheet.id, value) for sheet in sheets for value in sheet.values if wide_write.is_name_word(value)]
    assert words and not any(value.required for _, value in words)  # the writer may leave out an ordinary word that is also a name
    # 253 of 3,600 sheets (7.0%) with the floors of label space v1, 301 (8.4%) with the floors of v2: the plan holds more running text of
    # the health domain (162 sheets against 123), where few other kinds of look-alike fit. With the kinds without a label of wave 2: 272 (7.6%).
    assert len({sheet_id for sheet_id, _ in words}) <= 0.08 * len(sheets)


def test_a_party_or_a_union_in_the_data_of_a_member_is_a_fact_about_the_member(sheets):
    """Rule 5 of the sensitive classes: "Sigla do partido: PEV" in the record of a member is POLITICAL_OR_UNION. The name of a party or a
    union is ORGANIZATION only where no member stands beside it: in running text and in a document without a person."""
    quota, pools = wide_sheets.Quota.of("pt", 100, {}), train_sheets.load_pools()["PT"]
    made = Counter()
    for seed in range(40):  # on a form about a member the name stands only beside the membership, with the class of the membership
        form = wide_sheets._Draft(random.Random(seed), quota, "PT", taxonomy.DOCUMENT["community_party_form"], "named", pools, wide_sheets.ADULT)
        if form.add("union_or_party_name", None):
            types = [value.type_id for value in form.values]
            assert types[-1] == "union_or_party_name" and set(types[:-1]) & {"political_party_membership", "trade_union_membership"}, types
            assert [piece.label_class for piece in makers.pieces("union_or_party_name", form.values[-1].made)] == ["POLITICAL_OR_UNION"]
            made["member"] += 1
        news = wide_sheets._Draft(random.Random(seed), quota, "PT", taxonomy.DOCUMENT["media_local_news"], "bare", pools, wide_sheets.ADULT)
        if news.add("union_or_party_name", None):  # without a member: an organisation
            assert [piece.label_class for piece in makers.pieces("union_or_party_name", news.values[0].made)] == ["ORGANIZATION"]
            made["organisation"] += 1
    assert made["member"] >= 10 and made["organisation"] >= 30, made
    for sheet in sheets:
        names = [value for value in sheet.values if value.entity_type == "union_or_party_name"]
        if names and sheet.persons and is_structured(sheet):
            memberships = {value.text for value in sheet.values if value.entity_type in ("political_party_membership", "trade_union_membership")}
            assert all({piece.label_class for piece in value.pieces} == {"POLITICAL_OR_UNION"} for value in names) and memberships, sheet.id
    members = [(sheet, value) for sheet in sheets if is_structured(sheet) for value in sheet.values
               if value.entity_type in ("political_party_membership", "trade_union_membership")]
    assert len(members) >= 10 and all([piece.label_class for piece in value.pieces] == ["POLITICAL_OR_UNION"] for _, value in members)
    # the membership is a fact of a person of the sheet; a survey export lists no name, so its sheet lists no person (D16)
    assert all(value.person is not None or not names_someone(sheet) for sheet, value in members)


def test_the_rows_of_a_record_set_fit_the_document_type(sheets):
    """One row per unrelated person stands only in a list or a register. The first build gave a family budget sheet four surnames."""
    one = things = 0
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        rows = {value.person for value in sheet.values if value.block and value.pieces and value.person is not None}
        if document.rows == "one" and sheet.blocks:  # one person or one account: one record, or in a table or a CSV file the items of that person
            one += 1
            assert len(rows) <= 1 and (is_itemised(sheet) or all(len(values) == 1 for values in columns_of(sheet).values())), sheet.id
        if document.no_person and layout_of(sheet) in wide_sheets.BLOCK_LAYOUTS:  # a table without a person holds several records
            things += 1
            assert max(len(values) for values in columns_of(sheet).values()) >= 2, sheet.id
    assert one >= 50 and things >= 30
    pools = train_sheets.load_pools()["FR"]
    for document_id, type_id in (("family_budget_sheet", "person_full_name"), ("smart_home_router_device_list", "mac_address")):
        families = 0
        for seed in range(40):
            draft = wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of("fr", 100, {}), "FR", taxonomy.DOCUMENT[document_id], "named", pools, wide_sheets.CHILD)
            if not draft.family or not draft.add(type_id, 0):
                continue
            families += 1
            draft.fill()
            people, today = draft.people[:draft.rows], draft.today
            assert len({person.family for person in people}) <= 2 and all(person.family == people[0].family for person in people[2:])
            assert all((today - person.birth).days >= 24 * 365 for person in people[:2]) and all((today - person.birth).days < 18 * 366 for person in people[2:])
            column = [value.made.value for value in draft.values if value.type_id == type_id]
            assert len(column) == draft.rows  # every row has the value
            assert len(set(column)) == (1 if type_id in makers.pooled.HOME_TYPES else draft.rows)  # one home for the household, a device for each member
        assert families >= 10, document_id


def test_a_form_or_a_table_holds_only_fields_that_belong(sheets):
    """The first build: a crime statistics table with the columns "Company" and "Issue date", "Employer" and "Country of residence" as
    columns of a rate table, three towns under three labels on one form. The pilot: fields of another domain in 30 of 39 forms and in 57%
    of all documents. A sheet of any layout holds only entity types that its document type lists."""
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        labelled = [value for value in sheet.values if value.pieces]
        held = {value.entity_type for value in labelled}  # the labelled twin of a value need not stand in the list (taxonomy.LABELLED_TWINS)
        twins = {twin for type_id in taxonomy.LABELLED_TWINS if type_id in held for twin in wide_sheets.labelled_twins(type_id, sheet.country, sheet.lang)}
        assert held <= set(document.entity_types) | twins, (sheet.id, held - set(document.entity_types))
        if not is_structured(sheet):
            continue
        if not sheet.persons and (document.no_person or names_someone(sheet)):  # a file that names no one lists no person, and has the labels of its person
            assert not any(wide_sheets.PERSON_LABEL.search(value.cue) for value in labelled), (sheet.id, [value.cue for value in labelled])
        per_owner = Counter((value.person, value.entity_type) for value in labelled if not is_itemised(sheet) and (not sheet.blocks or len(sheet.persons) == 1))
        assert not per_owner or max(per_owner.values()) == 1, sheet.id  # one record does not hold a type twice
    of_person = ("Employeur", "Paese di residenza", "Country of residence", "Wohnort", "Lugar de nacimiento", "Entidade empregadora", "Datore di lavoro")
    assert all(wide_sheets.PERSON_LABEL.search(label) for label in of_person)
    neutral = ("Company name", "Pays", "Città", "Datum", "Localidade", "N° de commande", "Raison sociale", "Organismo", "Website")
    assert not any(wide_sheets.PERSON_LABEL.search(label) for label in neutral)


def test_a_value_fits_the_age_of_its_person(sheets):
    """A sheet with a child holds no value that a child cannot have: the maker raises Unfit and the sheet takes another type. A person
    under wide_sheets.MINOR_AGE holds no value of adult life (the wider rules of the verifier of round 1: 93 of 466 child sheets broke them)."""
    checked = 0
    for sheet in sheets:
        for value in sheet.values:
            if not value.pieces or value.person is None or age_of(sheet, value.person) >= 18:
                continue
            checked += 1
            years = age_of(sheet, value.person)
            least = common.criminal_age(sheet.country) if value.entity_type == "offence_or_charge" else MIN_AGE.get(value.entity_type, 0)
            assert years >= least, (sheet.id, value.entity_type, years)
            adult_life = value.entity_type in wide_sheets.ADULT_LIFE_TYPES or any(piece.label_class in wide_sheets.ADULT_LIFE_CLASSES for piece in value.pieces)
            assert years >= wide_sheets.MINOR_AGE or not adult_life, (sheet.id, value.entity_type, years)
    assert checked >= 300


def test_the_main_person_has_the_age_and_the_role_of_the_document_type(sheets):
    """The pilot: a pupil of grade 6 with a tax number and a salary, a renter born in 1930, a baby with a power of attorney. The birth year
    follows the role: a pupil is a child, an employee is of working age, a pensioner is old; a booking sheet is about the arrested person."""
    seen = Counter()
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        if not sheet.persons:
            continue
        years = age_of(sheet, 0)
        rows = len({value.person for value in sheet.values if value.block and value.person is not None}) > 1
        role = "a member of the household" if rows and document.rows == "family" else taxonomy.SCENE[document.id].main_person
        assert sheet.persons[0].role == (f"{role} (record 1)" if rows else role), (sheet.id, sheet.persons[0].role)
        if document.id in wide_sheets.MAIN_AGES:
            youngest, oldest = wide_sheets.MAIN_AGES[document.id]
            assert youngest <= years <= oldest, (sheet.id, years)
            seen["role"] += 1
        elif document.domain not in wide_sheets.MIXED_AGE_DOMAINS and document.rows != "family":
            youngest, oldest = wide_sheets.AGES_BY_DOMAIN.get(document.domain, wide_sheets.ADULT)
            # (decision D40, E1: a document type that is about a child at times, wide_sheets.YOUNG_DOCUMENTS, has a main person under 12
            # while the plan lacks recent birth dates; fix round: no other document type, see ADULT_ROLE_DOCUMENTS below)
            assert youngest <= years <= oldest or document.id in wide_sheets.YOUNG_DOCUMENTS and years <= wide_sheets.YOUNG[1], (sheet.id, years)
            seen["young"] += years < youngest
            seen["domain"] += 1
        else:
            seen["child" if years < 18 else "adult"] += 1
    assert seen["role"] >= 200 and seen["domain"] >= 1500 and seen["child"] >= 10 and seen["adult"] > 2 * seen["child"]
    # review of gate G3: a voters' register with six voters born in 2014 to 2016. No person of a document whose main role is an adult
    # (a voter, an applicant, a policyholder, a donor) is a child, in a list no row
    of_adults = [sheet for sheet in sheets if sheet.document_type in ADULT_ROLE_DOCUMENTS and sheet.persons]
    assert len(of_adults) >= 20 and all(age_of(sheet, 0) >= 18 for sheet in of_adults), [sheet.id for sheet in of_adults if age_of(sheet, 0) < 18]
    assert all(sheet.persons[index].birth < "2009" for sheet in of_adults if records_of(sheet) > 1 for index in range(len(sheet.persons)))
    # the children of one list (a class, a pick-up list) are of one age; which list types the plan holds with three rows is chance
    ages = []
    for sheet in sheets:
        rows = sorted({value.person for value in sheet.values if value.block and value.person is not None})
        if wide_sheets.MAIN_AGES.get(sheet.document_type, (0, 99))[1] < 18 and len(rows) > 2 and taxonomy.DOCUMENT[sheet.document_type].rows != "family":
            ages.append([age_of(sheet, index) for index in rows])
    assert ages and all(max(row) - min(row) <= 2 for row in ages), ages
    assert all(sheet.persons[0].sex == "F" for sheet in sheets if sheet.document_type == "health_maternity_record" and sheet.persons)
    assert set(wide_sheets.MAIN_AGES) | set(wide_sheets.MAIN_SEX) <= set(taxonomy.DOCUMENT)


def test_the_scene_of_a_sheet_is_the_one_of_its_document_type():
    """The lead's decision D14. Pilot 2: the role of the first person, the topic and the place came from the domain. A driver log was
    about "the recipient of the parcel" in 196 of 196 sheets, a press release about "the person in the story", and "a debt collection
    office" issued an investor questionnaire. For every document type, the main person of 30 sheets is the one of its scene, and the
    other persons have other roles of that scene."""
    pools = train_sheets.load_pools()
    quotas = {lang: wide_sheets.Quota.of(lang, 100, {}) for lang in taxonomy.LANGUAGE_COUNTRIES}
    several = 0
    for document in taxonomy.DOCUMENT_TYPES:
        scene, countries = taxonomy.SCENE[document.id], document.countries or taxonomy.COUNTRY_KEYS
        for seed in range(30):
            country, rng = countries[seed % len(countries)], random.Random(f"{document.id} {seed}")
            draft = wide_sheets._Draft(rng, quotas[LANGUAGE[country]], country, document, "no_person" if document.no_person else "named", pools[country],
                                       wide_sheets._age_options(rng, document)[0])
            sheet = draft.sheet(f"{document.id}-{seed}", frozenset())
            assert sheet.topic.startswith(scene.topic), document.id
            if document.no_person:
                assert not sheet.persons
                continue
            roles = [person.role for person in sheet.persons]
            if not any(taxonomy.ENTITY[type_id].label_class == "PERSON_NAME" for type_id in document.entity_types):
                assert not roles, document.id  # a document type that lists no name: the sheet lists no person (D16)
                continue
            if draft.record_set:
                row_role = "a member of the household" if draft.family else scene.main_person
                assert roles == [f"{row_role} (record {index + 1})" for index in range(draft.rows)], (document.id, roles)
                continue
            cast = draft.cast  # the roles that the sheet dealt out; it lists the main person and the further persons with a value
            assert cast[0] == roles[0] == scene.main_person and set(cast[1:]) <= set(scene.other_roles) and len(set(cast)) == len(cast), (document.id, cast)
            assert set(roles) <= set(cast), (document.id, roles)
            several += len(cast) > 1
    assert several >= 1500
    assert taxonomy.SCENE["logistics_driver_log"].main_person == "the driver" and "press officer" in taxonomy.SCENE["media_press_release"].main_person


def test_a_number_of_the_helper_does_not_belong_to_the_main_person(sheets):
    """The pilot: an NPI number for a patient, a professional licence for the patient of a sick note. In a domain where the main person
    is a client, the registration number, the work address and the badge belong to the person who serves the client, who has a name."""
    checked = 0
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        if document.domain not in wide_sheets.CLIENT_DOMAINS or not sheet.persons:
            continue
        for value in sheet.values:
            if value.pieces and wide_sheets._of_helper(document.domain, value.entity_type):
                checked += 1
                assert value.person and value.block is None, (sheet.id, value.entity_type, value.person)
                assert sheet.persons[value.person].role == taxonomy.SCENE[sheet.document_type].other_roles[0], (sheet.id, sheet.persons[value.person].role)
                assert value.person in named_persons(sheet), sheet.id
    assert checked >= 60
    health, recruitment = taxonomy.DOCUMENT["health_discharge_summary"], taxonomy.DOCUMENT["recruitment_cv"]
    assert wide_sheets._of_further_person(health, "us_npi") and wide_sheets._other_role(health, "us_npi") == taxonomy.SCENE[health.id].other_roles[0]
    assert not wide_sheets._of_further_person(recruitment, "us_npi") and not wide_sheets._of_further_person(health, "us_ssn")
    assert not wide_sheets._person_owned("us_ein") and wide_sheets._person_owned("us_ssn")  # the number of the employer is no number of the employee


def test_one_person_holds_one_number_of_a_role_on_a_sheet(sheets):
    """The pilot: an NHS, a CHI and an H&C number for one person. A form, a table or a file names a person whole or in parts."""
    checked = names = 0
    for sheet in sheets:
        exclusive = taxonomy.exclusive_types(sheet.document_type, sheet.country)
        by_person = defaultdict(set)
        for value in sheet.values:
            if value.pieces and not (sheet.blocks and len(sheet.persons) != 1 and value.person is None):  # the rows of a record set without persons cannot be told apart
                by_person[value.person].add(value.entity_type)
        for person, types in by_person.items():
            checked += len(types & set(exclusive))
            assert not any(exclusive.get(type_id, frozenset()) & types for type_id in types), (sheet.id, person, sorted(types))
            if is_structured(sheet) and types & wide_sheets.WHOLE_NAMES:
                names += 1
                assert len(types & wide_sheets.WHOLE_NAMES) == 1 and not types & wide_sheets.NAME_PARTS, (sheet.id, sorted(types))
    assert checked >= 800 and names >= 300


def test_the_fields_that_the_reading_of_the_new_plan_found_are_gone(sheets):
    """A reading of 90 sheets of the first plan of this round found: a column of phone numbers of another country in a passenger list,
    the military service of the case officer on a visa form, "lives in Sardinia" on a sheet without a person, the label "Medikament"
    twice on one prescription, a court and a flight on the scan of an identity card, a photo in Oviedo with a position in Portugal."""
    checked = Counter()
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        labelled = [value for value in sheet.values if value.pieces]
        types = {value.entity_type for value in labelled}
        rows = {value.person for value in labelled if value.block and value.person is not None}
        if len(rows) > 1:  # a list of persons: no column of values of another country, and three columns or more
            checked["record sets"] += 1
            assert not types & wide_sheets.FOREIGN_TYPES, sheet.id
            assert len(columns_of(sheet)) >= 3, sheet.id
            if document.domain in wide_sheets.ONE_ORGANISATION_DOMAINS:  # the list of one employer, school or ward: no organisation in each row
                checked["lists of one organisation"] += 1
                assert not types & wide_sheets.ORGANISATION_TYPES, sheet.id
        elif is_structured(sheet):
            for value in labelled:  # a further person of a form: a name, a way to reach them, and the numbers of the helper
                if value.person not in (None, 0):
                    checked["further persons"] += 1
                    fields = {piece.label_class for piece in value.pieces} <= wide_sheets.OTHER_PERSON_FIELD_CLASSES
                    assert fields or wide_sheets._of_further_person(document, value.entity_type), (sheet.id, value.entity_type)
            if (sheet.persons or not sheet.blocks) and not is_itemised(sheet):  # one record: no field label twice, and no name of a third person
                labels = Counter((value.person or 0, value.cue) for value in labelled)
                # a tag of a message format holds several values (the account, the name and the address lines of field :50K:)
                assert max(labels.values()) == 1 or sheet.document_type in registry_finance.FILE_TAGS, (sheet.id, labels.most_common(1))
                assert {value.person for value in labelled} <= {None, 0, 1, 2}, sheet.id  # the main person, the helper, and who signs (D27)
        if not sheet.persons and not document.no_person and names_someone(sheet):  # a sheet about no person ("bare"): no place where a person lives
            checked["bare"] += 1
            assert not types & set(taxonomy.PLACE_PARTS), sheet.id
        if document.id in taxonomy.CARD_DOCUMENTS:  # a printed card is short and holds no look-alike beside its fields
            checked["cards"] += 1
            assert sheet.words <= 160 and all(value.pieces or value.block for value in sheet.values), sheet.id
        by_person = defaultdict(set)
        for value in labelled:
            by_person[value.person or 0].add(value.entity_type)
        if sheet.persons or not sheet.blocks:  # a position or the name of a place, not both
            assert not any(held & set(taxonomy.POSITION_TYPES) and held & set(taxonomy.PLACE_NAME_TYPES) for held in by_person.values()), sheet.id
            checked["positions"] += any(held & set(taxonomy.POSITION_TYPES) for held in by_person.values())
    assert checked["record sets"] >= 100 and checked["further persons"] >= 20 and checked["bare"] >= 100 and checked["cards"] >= 10 and checked["positions"] >= 30 and checked["lists of one organisation"] >= 30, checked
    assert not wide_sheets._fits_kind("bare", "region_or_state") and wide_sheets._fits_kind("bare", "city") and wide_sheets._fits_kind("unnamed", "region_or_state")


def test_a_sheet_holds_one_lookalike_at_most_and_it_fits_the_document(sheets):
    """The pilot: an odd sentence around a look-alike in 40% of the documents (a build number, a rating and a flight in one letter), a
    quantity and a barcode column in a visitor log, two public sample strings on 4.6% of the sheets each."""
    strings, kinds = Counter(), Counter()
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        # beyond the one look-alike: the twin of a value (taxonomy.TWINS) and the plain numbers of a bank or trade message
        free = [value for value in sheet.values if not value.pieces and value.block is None and not is_twin(value) and not is_message_number(value, sheet)]
        # a CSV file has none, and a bank or trade message none beside its plain numbers (review of build round 5: opening hours in an MT940)
        assert len(free) <= (0 if document.layout == "csv" or document.id in wide_sheets.MESSAGE_NUMBERS else 1), (sheet.id, [value.name for value in free])
        for value in free:
            strings[value.text] += 1
            kinds[value.name.split(" (")[0]] += 1
            may_be_left_out = wide_write.is_name_word(value) or value.name in (wide_sheets.SAMPLE_NAME, wide_sheets.SENSE_PHRASE_NAME)  # with the phrases of the step before gate G4
            assert value.required == (document.layout in wide_sheets.PROSE_LAYOUTS and not may_be_left_out)
            if value.name == wide_sheets.FREEPHONE_NAME:  # the cue of the country, then a number with a prefix of free numbers
                cue = next(cue for cue in wide_sheets.FREEPHONE_CUES[sheet.country] if value.text.startswith(f"{cue} "))
                digits = "".join(char for char in value.text[len(cue):] if char.isdigit())
                assert digits.removeprefix("1" if sheet.country in ("US", "CA", "QC") else "").startswith(wide_sheets.FREE_PREFIXES[sheet.country]), value.text
                assert document.domain in wide_sheets.FREEPHONE_DOMAINS
            if value.name == wide_sheets.SAMPLE_NAME:
                assert any(text == value.text and document.domain in domains for _, _, text, domains in wide_sheets.SAMPLE_NUMBERS), (sheet.id, value.text)
            if wide_write.is_name_word(value):
                assert value.text.casefold() in wide_sheets.PLAIN_WORDS[sheet.lang] and document.layout in wide_sheets.PROSE_LAYOUTS
        fields = [value for value in sheet.values if not value.pieces and value.block and not is_twin(value)]
        assert not fields or document.id in wide_sheets.GOODS_DOCUMENTS | wide_sheets.BATCH_DOCUMENTS | wide_sheets.VERSION_DOCUMENTS, sheet.id
    with_one = sum(strings.values())
    # 44.6% in round 3, by the domain alone. Round 4: a kind stands only where the document type says its words (LOOKALIKE_WORDS), so fewer
    # sheets hold one
    assert 0.25 * len(sheets) <= with_one <= 0.5 * len(sheets), with_one
    assert max(strings.values()) <= 0.015 * len(sheets), strings.most_common(3)  # no one string on many sheets
    assert {wide_sheets.FREEPHONE_NAME.split(" (")[0], wide_sheets.EMERGENCY_NAME, wide_sheets.SAMPLE_NAME.split(" (")[0], wide_sheets.WORD_NAME} <= set(kinds)
    # an ordinary word that is also a name is no word for a job, a place, a people, a month or a belief: such a word has a label of its own class
    for lang, words in wide_sheets.PLAIN_WORDS.items():
        pool = {word.casefold() for country in taxonomy.LANGUAGE_COUNTRIES[lang] for word in train_sheets.load_pools()[country]["word_name"]}
        assert words <= pool, (lang, sorted(words - pool))
    not_plain = {"en": {"baker", "smith", "may", "june", "king", "faith", "bishop"}, "fr": {"boulanger", "marchand", "allemand", "breton", "mai", "abbé", "lebrun"},
                 "es": {"herrero", "pastor", "granada", "mayo", "cruz", "rubio"}, "de": {"müller", "schneider", "mai", "kaiser", "christ", "krebs"},
                 "it": {"fabbro", "sarto", "maggio", "santo", "biondo"}, "pt": {"ferreiro", "lima", "maio", "santos", "cruz"}}
    assert all(not wide_sheets.PLAIN_WORDS[lang] & words for lang, words in not_plain.items())


def test_a_rating_is_never_above_its_scale():
    """The pilot: 45 documents held a rating like "7.1/5" or "6 stars"."""
    rng, make = random.Random(2), wide_sheets._written(wide_sheets.RATINGS)
    for lang in taxonomy.LANGUAGE_COUNTRIES:
        for _ in range(500):
            text = make(rng, lang)
            if "/100" in text:
                assert 0 < int(text.split("/")[0]) <= 100
                continue
            mark = float(re.match(r"\d+(?:[.,]\d)?", text).group().replace(",", "."))
            assert 1 <= mark <= 5, text
    durations = wide_sheets._written(wide_sheets.DURATIONS)
    hours = [int(match.group(1)) for match in (re.match(r"(\d+)\s?(?:h|hr|hours|heures|horas|Std|Stunden|ore|:)", durations(rng, lang))
                                                for lang in taxonomy.LANGUAGE_COUNTRIES for _ in range(200)) if match]
    assert hours and max(hours) <= 6  # a duration of some hours, not a clock time ("19 h 32 min of officer time")
    # plan of pilot 2: 51% of the opening hours began before 6 o'clock ("3 am - 9 pm"). A shop opens between 6 and 10.
    opening = wide_sheets._written(wide_sheets.TIME_RANGES)
    starts = [int(re.search(r"\d+", opening(rng, lang)).group()) for lang in taxonomy.LANGUAGE_COUNTRIES for _ in range(200)]
    assert min(starts) >= 6 and max(starts) <= 10


def test_rare_entity_types_stay_rare(sheets):
    """Inside a class the entity types follow real frequency: the card number is 80% or more of the PAYMENT_CARD values (track data was
    50%), a gender identity term 15% or less of the GENDER values (it was 49%). A PO box: test_a_po_box_and_the_parts_of_a_place_are_rare."""
    values = Counter(piece.entity_type for sheet in sheets for value in sheet.values for piece in value.pieces if piece.label_class in wide_sheets.RARE_TYPE_CLASSES)
    cards, gender = values["payment_card_number"] + values["card_track_data"], values["gender_or_sex"] + values["gender_identity"]
    assert cards >= 150 and values["card_track_data"] >= 10 and values["payment_card_number"] >= 0.8 * cards, values
    # 10.8% to 15.8% in four plans of round 3: the anonymous diversity form, which always asks the gender identity, is drawn more often
    assert gender >= 150 and 10 <= values["gender_identity"] <= 0.18 * gender, values
    # The number of a donor register and of a disability card (wave 3) are small types of HEALTH_ID: 2% each (backlog of package
    # health-ids; 3 to 6 values of each among the 67 to 120 HEALTH_ID values of a language in this set before the share, and the
    # donor number on 39 of 40 drafts of an advance directive, the only health number that its list holds). The share holds for the
    # class of a language, not for one document type: 6 of the 8 advance directives of this set still hold the donor number.
    for lang in taxonomy.LANGUAGE_COUNTRIES:
        health = Counter(piece.entity_type for sheet in sheets if sheet.lang == lang for value in sheet.values for piece in value.pieces if piece.label_class == "HEALTH_ID")
        for type_id in ("donor_or_transplant_registry_number", "disability_card_number"):
            assert wide_sheets.RARE_TYPE_SHARE[type_id] == 0.02 and 1 <= health[type_id] <= 0.02 * sum(health.values()) + 2, (lang, type_id, health[type_id], sum(health.values()))
    quota = wide_sheets.Quota.of("en", 100, {"payment_card_number": 500, "card_track_data": 80})
    assert not quota.over_share("payment_card_number") and not quota.over_share("card_track_data")  # 81 of 581 is under 15%
    assert wide_sheets.Quota.of("en", 100, {"payment_card_number": 500, "card_track_data": 90}).over_share("card_track_data")


def test_a_list_of_persons_counts_every_row_against_the_share_of_a_type(sheets):
    """Item C14 of gate G2: test_rare_entity_types_stay_rare stood near its bound (gender identity terms 18% of the GENDER values in
    one plan, share 8%; 35 of 244 = 14.3% on 3,600 sheets before this change, 31% in French). A list of persons gives one value of
    a column in every row, and the share of the type was checked for one value: a survey export with 8 rows took the type 8
    values over its share. The check now counts the rows of the list (Quota.over_share, values)."""
    quota = wide_sheets.Quota.of("en", 100, {"gender_or_sex": 100, "gender_identity": 7})
    assert not quota.over_share("gender_identity") and quota.over_share("gender_identity", 4)  # 8 of 108 fit 8% and the slack; 11 of 111 do not
    assert not quota.over_share("gender_or_sex", 8)  # the one common type of its class has no limit
    held = 0
    for seed in range(12):
        draft = draft_of("research_survey_export", "GB", seed)
        assert draft.record_set and draft.rows >= 3
        draft.quota.count("gender_or_sex", 100)
        draft.quota.count("gender_identity", 7)
        assert not draft.add("gender_identity", 0), seed  # one value would fit; the rows of the list do not
        held += draft.add("gender_identity", 0, again=True)
    assert held >= 8, held
    values = Counter(piece.entity_type for sheet in sheets for value in sheet.values for piece in value.pieces if piece.label_class == "GENDER")
    assert values["gender_identity"] <= 0.15 * sum(values.values()), values


def test_a_sheet_holds_what_defines_its_document_type(sheets):
    """The pilot: a password note without a password; an LDAP name as a passenger line of a reservation dump; logs whose host name the
    writer invented."""
    core = syntax = hosts = with_host = 0
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        types = {value.entity_type for value in sheet.values if value.pieces}
        if document.id in taxonomy.CORE_TYPES:
            core += 1
            assert types & set(taxonomy.CORE_TYPES[document.id]), sheet.id
        for value in sheet.values:
            if value.pieces and value.entity_type == "person_name_machine_syntax":
                syntax += 1
                assert value.format in taxonomy.FILE_SYNTAX[document.id], (sheet.id, value.format)
        if document.layout in wide_sheets.HOST_LAYOUTS and set(wide_sheets.HOST_TYPES) & set(document.entity_types):
            hosts += 1
            with_host += bool(types & set(wide_sheets.HOST_TYPES))
    # the maker of a server name is Unfit in a domain that names no company of the pool (a game server): such a sheet has no host name
    assert core >= 400 and syntax >= 30 and hosts >= 100 and with_host >= 0.9 * hosts, (core, syntax, hosts, with_host)
    quota, pools = wide_sheets.Quota.of("en", 100, {}), train_sheets.load_pools()["GB"]
    for seed in range(20):  # a note of the passwords of a household: no sheet without a password, a key or a PIN
        note = wide_sheets._Draft(random.Random(seed), quota, "GB", taxonomy.DOCUMENT["family_password_note"], "named", pools, wide_sheets.ADULT)
        note.fill()
        assert note.complete() and {value.type_id for value in note.values} & set(taxonomy.CORE_TYPES["family_password_note"])
    assert not wide_sheets._plain_kinds("family_password_note", "GB", "en")  # a password is masked: no sheet of this kind without a masked value
    assert wide_sheets._has_core("health_lab_report", "GB", "en", "unnamed") and not wide_sheets._has_core("payments_card_by_phone", "GB", "en", "bare")


def test_a_csv_sheet_holds_every_value_in_its_block(sheets):
    """A CSV file is its rows: no value in a comment line beside them."""
    files = [sheet for sheet in sheets if layout_of(sheet) == "csv"]
    assert len(files) >= 100 and all(value.block == "B1" for sheet in files for value in sheet.values)
    assert all(len(sheet.blocks) == 1 for sheet in files)


def test_only_a_document_that_is_long_by_nature_asks_for_800_words(sheets):
    """The pilot: sheets of 800 words and more without a block were accepted at 56% against 82%. A judgment and a transcript are long; a
    letter, a note and a chat are not."""
    long = [sheet for sheet in sheets if sheet.words >= 800]
    assert all(sheet.document_type in taxonomy.LONG_DOCUMENT_TYPES and not sheet.blocks for sheet in long)
    assert 0.02 * len(sheets) <= len(long) <= 0.08 * len(sheets), len(long)  # 2.75% in round 4: more forms, fewer sheets of running text
    assert all("far_from_cue" not in sheet.writer_variations or sheet.words >= wide_sheets.FAR_FROM_CUE_WORDS for sheet in sheets)


def test_the_plan_counts_values_not_pieces(sheets, plan):
    """The first build counted every line of a key block (30 to 50), so about seven documents filled the floor of a key type."""
    keys = [(sheet, value) for sheet in sheets for value in sheet.values if len(value.pieces) >= 10 and len({piece.entity_type for piece in value.pieces}) == 1]
    assert len(keys) >= 20 and all(wide_sheets._value_types(value) == (value.entity_type,) for _, value in keys)
    quota = wide_sheets.Quota.of(keys[0][0].lang, 100, {})
    quota.count_sheet(keys[0][0])
    assert quota.planned[keys[0][1].entity_type] == 1
    for lang, language in plan["languages"].items():
        values = Counter(type_id for sheet in sheets if sheet.lang == lang for value in sheet.values for type_id in wide_sheets._value_types(value))
        assert all(entry["planned"] == values[type_id] for type_id, entry in language["types"].items()), lang


# ---------- determinism and the command ----------

DIGEST = """
import hashlib, json
from dataclasses import asdict
from piily.synth import wide_sheets
sheets = wide_sheets.build_sheets("same", 40, 5)
print(hashlib.sha256(json.dumps([asdict(sheet) for sheet in sheets], ensure_ascii=False).encode()).hexdigest())
"""


def test_the_same_seed_gives_the_same_sheets():
    """Also in another process with another hash seed: no order of a set and no hash() of a string decides a sheet."""
    digests = [subprocess.run([sys.executable, "-c", DIGEST], env={**os.environ, "PYTHONPATH": SRC, "PYTHONHASHSEED": hash_seed}, capture_output=True,
                              text=True, check=True).stdout.strip() for hash_seed in ("1", "2")]
    here = wide_sheets.build_sheets("same", 40, 5)
    assert digests[0] == digests[1] == hashlib.sha256(json.dumps([asdict(sheet) for sheet in here], ensure_ascii=False).encode()).hexdigest()
    assert wide_sheets.build_sheets("same", 40, 6) != here and wide_sheets.build_sheets("other", 40, 5)[0].values != here[0].values


FLOOR_DIGEST = """
import hashlib, json
from dataclasses import asdict
from piily.synth import taxonomy, wide_sheets
taxonomy.DOCUMENT_FLOORS = {"it_helpdesk_code_message": 0.05}
taxonomy.TWINS = {"one_time_code": wide_sheets.NINE_DIGIT_NAME}
sheets = wide_sheets.build_sheets("same", 40, 5)
twins = sum(1 for sheet in sheets for value in sheet.values if not value.pieces and value.entity_type == "one_time_code")
floor = sum(1 for sheet in sheets if sheet.document_type == "it_helpdesk_code_message")
print(hashlib.sha256(json.dumps([asdict(sheet) for sheet in sheets], ensure_ascii=False).encode()).hexdigest(), twins, floor)
"""


def test_the_same_seed_gives_the_same_sheets_with_a_floor_and_a_twin():
    """Build round 5: a document type with a floor of 5% and a type with a twin without a label. Two processes with two hash seeds
    give the same sheets: the floor draw and the twin draw read no order of a set."""
    runs = [subprocess.run([sys.executable, "-c", FLOOR_DIGEST], env={**os.environ, "PYTHONPATH": SRC, "PYTHONHASHSEED": hash_seed}, capture_output=True,
                           text=True, check=True).stdout.split() for hash_seed in ("1", "2")]
    assert runs[0] == runs[1]
    # 2 sheets of the floor type in a language (one less where the last one waits for a short text with a masked value), 3 at most
    assert int(runs[0][1]) >= 3 and 9 <= int(runs[0][2]) <= 18, runs[0]


def test_the_command_writes_the_sheets_and_the_plan(tmp_path, monkeypatch, sheets):
    """--counts names the folder of an earlier set: the plan goes on from the values of the sheets whose documents were accepted."""
    monkeypatch.setattr(wide_sheets, "ROOT", tmp_path)
    for name, content in (("pools/GB.json", "{}"), ("pools_wide/lang_en.json", "[]")):  # plan.json saves the SHA-256 of every pool file
        (tmp_path / "data" / "synth" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "data" / "synth" / name).write_text(content, encoding="utf-8")
    earlier = tmp_path / "earlier"
    italian = [sheet for sheet in sheets if sheet.lang == "it"][:300]
    write_sheets(earlier / "sheets.jsonl", italian)
    (earlier / "docs.jsonl").write_text("".join(json.dumps({"id": sheet.id}) + "\n" for sheet in italian[:200]), encoding="utf-8")
    counts = wide_sheets.accepted_values(earlier)
    values = Counter(type_id for sheet in italian[:200] for value in sheet.values for type_id in wide_sheets._value_types(value))
    assert counts == {"it": dict(values)} and sum(values.values()) >= 1000
    monkeypatch.setattr(sys, "argv", ["wide_sheets", "--name", "cmd", "--per-lang", "6", "--seed", "3", "--counts", str(earlier)])
    wide_sheets.main()
    out = tmp_path / "data" / "synth" / "cmd"
    assert list(read_sheets(out / "sheets.jsonl")) == wide_sheets.build_sheets("cmd", 6, 3, counts)
    report = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    assert report["name"] == "cmd" and report["seed"] == 3 and report["sheets"] == 36
    assert report["languages"]["it"]["types"]["city"]["planned"] >= values["city"] > 0
    assert {"languages", "layouts", "document_types", "domains", "writers", "variations", "lookalikes"} <= set(report)
    assert report["pools_sha"] == {"data/synth/pools/GB.json": hashlib.sha256(b"{}").hexdigest(), "data/synth/pools_wide/lang_en.json": hashlib.sha256(b"[]").hexdigest()}


# ---- reading of round 3: keys, field lines, dates of a message format, names, kinds of one document type ----

BROKEN_KEY = re.compile(r"i_pv_|iPv\d|ip_v_?\d|whats_app|whatsApp(?![A-Z])|git_hub|wi_fi|wiFi|e_mail|pay_pal|linked_in|you_tube")
KEY_NAME = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)+|[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)+")


def test_the_keys_of_a_sheet_are_keys_of_the_label_lists(sheets):
    """Plan of round 3 (3,000 sheets): 4,030 of 5,372 keys of the sheets that are not English were made from the words of a form label
    (clabeDe18Digitos, erzeugtesPasswort, marca_de_tiempo), and 102 sheets held a broken key (i_pv_6, whats_app, geandert_am)."""
    real = set()
    for language in taxonomy.LANGUAGE_COUNTRIES:
        for by_country in common._type_labels(language).values():
            for labels in by_country.values():
                real |= {makers.labels_in_style([label], "snake")[0] for label in labels if common._is_key(label)}
    keys = [value.cue for sheet in sheets if sheet.lang != "en" for value in sheet.values if value.pieces and KEY_NAME.fullmatch(value.cue)]
    made = [key for key in keys if makers.labels_in_style([key], "snake")[0] not in real]
    assert len(keys) > 3000 and len(made) / len(keys) < 0.4, (len(made), len(keys), Counter(made).most_common(20))
    broken = [value.cue for sheet in sheets for value in sheet.values if BROKEN_KEY.search(value.cue)]
    assert not broken, Counter(broken).most_common(10)
    german = [value.cue for sheet in sheets if sheet.lang == "de" for value in sheet.values if value.pieces and KEY_NAME.fullmatch(value.cue)]
    assert any(re.search("ae|oe|ue", key) for key in german)  # geaendert_am, gueltig_bis
    # a sheet takes English keys or keys of its language where the lists hold both: both kinds of sheet exist in every other language
    english = common._english_keys()
    for language in ("fr", "es", "de", "it", "pt"):
        with_keys = [sheet for sheet in sheets if sheet.lang == language and any(KEY_NAME.fullmatch(value.cue) for value in sheet.values)]
        names = [{makers.labels_in_style([value.cue], "snake")[0] in english for value in sheet.values
                  if value.cue and value.entity_type in ("person_full_name", "date_of_birth_numeric", "person_given_name")} for sheet in with_keys]
        assert {True} in names and {False} in names and {True, False} not in names, language


def test_a_message_format_holds_no_field_line(sheets):
    """Reading of round 3: "sesso: donna" in a PAXLST message, "pais: España" in an EDIFACT order. Plan of round 3: 51 of 142 sheets of a
    message format. Running text, speech and messages: test_no_form_label_stands_in_running_text."""
    def field_line(value) -> bool:
        return bool(value.cue) and value.block is None and re.match(re.escape(value.cue) + " ?: ", value.text) is not None

    by_layout = Counter()
    for sheet in sheets:
        layout = layout_of(sheet)
        lines = [value for value in sheet.values if value.pieces and field_line(value)]
        by_layout[layout] += 1
        if layout in wide_sheets.WRITTEN_CELL_LAYOUTS:
            assert not lines, (sheet.id, [value.text for value in lines])
            plain = sum(1 for value in sheet.values if is_message_number(value, sheet)) if taxonomy.DOCUMENT[sheet.document_type].no_person else 0
            assert sum(1 for value in sheet.values if value.pieces) + plain >= taxonomy.MIN_SHEET_VALUES.get(layout, 0)
    assert all(by_layout[layout] >= 50 for layout in wide_sheets.WRITTEN_CELL_LAYOUTS), by_layout
    # a form still holds field lines of placed values
    assert any(field_line(value) and value.match == "placed_occurrence" for sheet in sheets if layout_of(sheet) == "form" for value in sheet.values)


def test_a_program_writes_no_date_in_words_and_a_message_format_no_date_with_slashes(sheets):
    """Reading of round 3: the order date "02/10/2022" in an EDIFACT message and the expiry "6 luglio 2027" in a PAXLST message (D13)."""
    dated = Counter()
    for sheet in sheets:
        layout = layout_of(sheet)
        dates = [value.text[piece.start:piece.end] for value in sheet.values for piece in value.pieces if piece.label_class in wide_sheets.DATE_CLASSES]
        if layout in common.MACHINE_LAYOUTS:
            assert not [date for date in dates if wide_sheets.WORDS_OF_A_DATE.search(date)], (sheet.id, dates)
        if layout in wide_sheets.WRITTEN_CELL_LAYOUTS:
            dated[layout] += bool(dates)
            assert not [date for date in dates if re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}", date)], (sheet.id, dates)
    assert all(dated[layout] >= 20 for layout in wide_sheets.WRITTEN_CELL_LAYOUTS), dated


def test_a_document_of_an_office_names_no_person_by_the_given_name_alone(sheets):
    """Reading of round 3: the conscript "Miguel" in a call-up notice, the judge "Michela" in a court hearing, the patient "Débora" in a
    discharge letter. Plan of round 3: 221 of 1,808 sheets with a named person outside chat, short text and private life."""
    checked, alone = 0, []
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        casual = (document.layout in wide_sheets.CASUAL_LAYOUTS or document.domain in wide_sheets.PRIVATE_DOMAINS
                  or document.layout in wide_sheets.GIVEN_NAME_LAYOUTS and document.domain not in wide_sheets.FORMAL_DOMAINS)
        if casual or is_structured(sheet) or not set(wide_sheets.SURNAME_NAMES) & set(document.entity_types):
            continue
        names = defaultdict(set)
        for value in sheet.values:
            if value.person is not None and any(piece.label_class == "PERSON_NAME" for piece in value.pieces):
                names[value.person].add(value.entity_type)
        checked += len(names)
        alone += [sheet.id for kinds in names.values() if kinds == {"person_given_name"}]
    assert checked > 800 and len(alone) / checked < 0.01, (len(alone), checked, alone[:10])
    # a chat and a document of private life still name persons by the given name alone
    private = [sheet for sheet in sheets if layout_of(sheet) in wide_sheets.CASUAL_LAYOUTS or taxonomy.DOCUMENT[sheet.document_type].domain in wide_sheets.PRIVATE_DOMAINS]
    assert sum(1 for sheet in private if {value.entity_type for value in sheet.values if any(piece.label_class == "PERSON_NAME" for piece in value.pieces)}
               == {"person_given_name"}) >= 30


def test_one_document_is_one_kind_and_a_list_has_no_column_for_the_date_of_the_document(sheets):
    """Reading of round 3: a party, a church and a club in one sermon; a column "Document date" in a recruitment list; a LEI for a tiler; a
    high school as the maker of a product; "Cognome e nome" over a name with the given name first; "Kontaktperson" on an energy bill."""
    of_the_document = {label.casefold() for event in makers.contact.OF_THE_DOCUMENT for labels in event.labels.values() for label in labels}
    sermons, profiles, pools = 0, 0, train_sheets.load_pools()
    for sheet in sheets:
        document, types = taxonomy.DOCUMENT[sheet.document_type], {value.entity_type for value in sheet.values if value.pieces}
        if document.id in taxonomy.ONE_KIND_OF:
            sermons += 1
            assert len(types & set(taxonomy.ONE_KIND_OF[document.id])) <= 1, sheet.id
        if document.id in ("company_business_profile", "company_registration_form"):
            profiles += 1
            assert "lei" not in types, sheet.id
        for value in sheet.values:
            if value.entity_type == "date_event" and value.block and len({other.person for other in sheet.values if other.block}) > 2:
                assert makers.labels_in_style([value.cue], "words")[0].casefold() not in of_the_document, (sheet.id, value.cue)
            if value.entity_type == "company_name" and document.domain in common.FIRM_DOMAINS:
                # A bank message writes the name in capitals without accents; the legal form that makes "Hospital e Maternidade São
                # Lucas Ltda." a firm is then not read (12 of the 4,059 companies of the pools): the name of the pool decides.
                name = value.text[value.pieces[0].start:value.pieces[0].end]
                assert common._is_firm(name) or any(common._is_firm(company) and common.ascii_lower(company) == common.ascii_lower(name)
                                                    for company in pools[sheet.country]["company"]), (sheet.id, value.text)
            if value.entity_type == "person_full_name" and value.cue:
                assert not makers.pooled.SURNAME_FIRST_LABEL.match(makers.labels_in_style([value.cue], "snake")[0].replace("_", " ")), (sheet.id, value.cue)
            if value.cue and common.SCENE_WORDS[0][0].search(value.cue):
                assert "contact" in common._scene_text(document.id).casefold(), (sheet.id, value.cue)
    assert sermons >= 5 and profiles >= 1  # the sample of 3,600 sheets holds few company profiles and registration forms


# ---------- round 4: one coherent person, fields that belong, names (D18, D21, D27) ----------

def draft_of(document_id: str, country: str = "GB", seed: int = 3, kind: str = "named") -> wide_sheets._Draft:
    document = taxonomy.DOCUMENT[document_id]
    ages = wide_sheets._age_options(random.Random(seed), document)[0]
    return wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of(LANGUAGE[country], 100, {}), country, document, kind, train_sheets.load_pools()[country], ages)


def test_one_person_holds_two_sensitive_facts_that_stand_apart_at_most(sheets):
    """Item C8 of gate G2 (review of build round 5): the facts about substance use, mental health, sexual and reproductive health
    and gender-affirming care stand on few document types, so they piled up on one person in sets that real notes rarely hold: 51
    of 57 persons with gender-affirming care also had a fact of substance use or mental health, and a therapy note held voice
    adaptation, an eating disorder, a self-help group, a suspected amphetamine dependence and nicotine abuse. On 3,600 sheets
    before the cap: 67 of 200 persons with such a fact held 3 to 5 of them. One person now holds two such types at most
    (MOST_APART_FACTS, _Draft._piles_up), and the plan still gets the values of the two classes, on more persons."""
    assert wide_sheets.MOST_APART_FACTS == 2 and wide_sheets.APART_CLASSES == {"SUBSTANCE_USE", "MENTAL_HEALTH"}
    assert wide_sheets.APART_TYPES == {"sti_or_hiv_status", "abortion_or_miscarriage", "contraception_or_fertility_treatment", "gender_affirming_care"}
    assert all(taxonomy.ENTITY[type_id].label_class == "HEALTH_CONDITION" for type_id in wide_sheets.APART_TYPES)
    assert wide_sheets._stands_apart("alcohol_use") and wide_sheets._stands_apart("gender_affirming_care") and not wide_sheets._stands_apart("diagnosis_or_condition")
    # no document type always holds more of them than one person has
    assert all(sum(map(wide_sheets._stands_apart, types)) <= wide_sheets.MOST_APART_FACTS for types in taxonomy.MUST_HOLD.values())
    held, values = defaultdict(set), defaultdict(Counter)
    for sheet in sheets:
        for value in sheet.values:
            for type_id in wide_sheets._value_types(value):
                if wide_sheets._stands_apart(type_id):
                    held[sheet.id, value.person].add(type_id)
                    values[taxonomy.ENTITY[type_id].label_class][sheet.lang] += 1
    counts = Counter(len(types) for types in held.values())
    assert max(counts) == wide_sheets.MOST_APART_FACTS and counts[2] >= 60 and sum(counts.values()) >= 180, counts  # 200 persons before, 67 of them with 3 to 5; 214 to 249 after
    # the cost of the cap: MENTAL_HEALTH 155 values before (22 to 31 per language), 141 after (19 to 27); SUBSTANCE_USE 201 before
    # (28 to 55; one Spanish list held 20), 175 after (26 to 32)
    for label_class in wide_sheets.APART_CLASSES:
        assert all(values[label_class][lang] >= 15 for lang in taxonomy.LANGUAGE_COUNTRIES) and sum(values[label_class].values()) >= 115, values[label_class]
    seen = 0
    for seed in range(30):  # the draw of a note that lists 11 such types
        draft = draft_of("health_therapy_note", "DE", seed)
        draft.fill()
        apart = [value.type_id for value in draft.values if wide_sheets._stands_apart(value.type_id)]
        assert len(apart) <= wide_sheets.MOST_APART_FACTS, (seed, apart)
        seen += len(apart) == wide_sheets.MOST_APART_FACTS
        if apart:
            assert not draft.add("gender_affirming_care", 0, again=True) or len(apart) < wide_sheets.MOST_APART_FACTS
    assert seen >= 5, seen


def test_one_person_holds_facts_of_two_special_categories_at_most(sheets):
    """The lead's decision D21. Pilot 3: a diagnosis, a religion and a sexual orientation of one person in a diary, a conviction beside an
    ethnic origin and a diagnosis in an interview. One record holds facts of two special categories at most; only a document type whose
    scene asks for more (an equal-opportunities form, a survey with demographic answers) holds more."""
    seen = Counter()
    for sheet in sheets:
        per_record = defaultdict(set)
        for value in sheet.values:
            for piece in value.pieces:
                if taxonomy.special_category(piece.entity_type):
                    per_record[value.person or 0].add(taxonomy.special_category(piece.entity_type))
        for categories in per_record.values():
            seen[len(categories)] += 1
            assert len(categories) <= taxonomy.MOST_SPECIAL_CATEGORIES or sheet.document_type in taxonomy.SEVERAL_CATEGORIES, (sheet.id, categories)
    assert seen[1] >= 300 and seen[2] >= 30
    draft = draft_of("immigration_asylum_interview")
    special = [type_id for type_id in draft.types if taxonomy.special_category(type_id)]
    assert len({taxonomy.special_category(type_id) for type_id in special}) > taxonomy.MOST_SPECIAL_CATEGORIES
    for type_id in special:
        draft.add(type_id, 0, again=True)
    held = {taxonomy.special_category(type_id) for type_id in draft.made[0]} - {""}
    assert len(held) == taxonomy.MOST_SPECIAL_CATEGORIES
    assert all(draft._too_special(type_id, 0) == (taxonomy.special_category(type_id) not in held) for type_id in special)


def test_the_charge_of_a_police_report_belongs_to_the_suspect(sheets):
    """Pilot 3 (the annotated-class verifier): "Section 2: Victim Details ... Charge: robbery with violence". The charge, the weight and the
    ethnic origin of a police report describe the suspect; the main person of that document type is the victim who reports. The types of
    ROLE_TYPES go to the person of their role, who has a name; the main person never holds one."""
    checked = 0
    for sheet in sheets:
        role, entity_ids = wide_sheets.ROLE_TYPES.get(sheet.document_type, ("", ()))
        for value in sheet.values:
            if value.pieces and value.entity_type in entity_ids:
                checked += 1
                assert value.person and sheet.persons[value.person].role == role and value.person in named_persons(sheet), (sheet.id, value.entity_type)
    assert checked >= 15
    report = taxonomy.DOCUMENT["police_incident_report"]
    assert wide_sheets._other_role(report, "offence_or_charge") == "the suspect" and not wide_sheets._of_further_person(report, "police_report_number")
    draft = draft_of(report.id)
    assert draft.owner_of("offence_or_charge") == draft.cast.index("the suspect") != 0
    victims = re.compile(r"victim|witness|complainant|who reports")
    # No criminal value on a person whose role is the victim, the witness or the person who reports. Fix round of wave 3: the lists of
    # package pools-places hold two types of the class that are facts of such a person (the status of a victim of a crime, the status
    # of a protected witness), and the person who is heard in a recorded statement can be the suspect: both are left out.
    of_victims = {"crime_victim_status", "protected_witness_or_informant_status"}
    held = Counter()
    for sheet in sheets:
        for value in sheet.values:
            if value.person is not None and any(piece.label_class == "CRIMINAL_RECORD" for piece in value.pieces):
                role = sheet.persons[value.person].role
                held[value.entity_type in of_victims] += 1
                assert value.entity_type in of_victims or "suspect" in role or not victims.search(role), (sheet.id, value.entity_type, role)
    assert held[False] >= 100, held


def test_a_further_person_has_the_profile_of_the_role(sheets):
    """The lead's decision D21. A reader of round 3 found "a grandparent" of 24 years, and the mother of a role could be a man: the further
    persons had the age of any adult and any sex. A role now gives the profile of its person, and a role that cannot stand beside the
    main person is not dealt out (a parent "when the patient is a child" beside an adult)."""
    checked = Counter()
    for sheet in sheets:
        if len(sheet.persons) < 2 or "(record" in sheet.persons[0].role:
            continue
        main = age_of(sheet, 0)
        for index, person in enumerate(sheet.persons[1:], start=1):
            if "grandparent" in person.role and "(" not in person.role:
                checked["grandparent"] += 1
                assert age_of(sheet, index) >= main + 40, (sheet.id, person.role)
            if person.role.startswith("the mother") and " or " not in person.role:
                checked["mother"] += 1
                assert person.sex == "F" and age_of(sheet, index) >= main + 19, (sheet.id, person.role)
            if person.role.startswith("the father") and " or " not in person.role:
                assert person.sex == "M", (sheet.id, person.role)
            if wide_sheets.MINOR_ONLY_ROLE.search(person.role):
                checked["minor"] += 1
                assert main < 18, (sheet.id, person.role)
    grandparents = 0
    for seed in range(12):
        draft = draft_of("family_group_chat", seed=seed)
        main, profile = common.age_on(draft.people[0], draft.today), draft._role_profile("a grandparent")
        assert (profile is None) == (main + 42 > wide_sheets.ROLE_AGE_LIMITS[1]), (seed, main, profile)  # no grandparent beside a person of 60
        if profile:
            grandparents += 1
            assert profile[0] == "" and profile[1][0] == main + 42
    assert grandparents >= 2
    assert draft._role_profile("the mother")[0] == "F" and draft._role_profile("the father")[0] == "M" and draft._role_profile("a neighbour") == ("", wide_sheets.OTHER_ADULT)
    adult = draft_of("pharmacy_prescription")
    assert common.age_on(adult.people[0], adult.today) >= 18 and adult._role_profile("a parent of the patient, when the patient is a child") is None
    assert adult._person_of("a parent of the patient, when the patient is a child") == wide_sheets.NO_OWNER and len(adult.people) == len(adult.cast)
    assert wide_sheets.MAIN_SEX["smart_home_health_app_export"] == "F"  # a cycle tracking app (round 3: a man of 65 with a delivery)


def test_a_signed_document_names_its_addressee_its_signer_and_its_issuer(sheets):
    """The lead's decision D27. Pilot 3: a signer or a main person without a name, or a letter head without a company, in 13 of 100
    documents; on a plan of 30,000 sheets 246 addressees of a letter without a name. A letter, a report, a certificate, a bill and minutes
    with named persons hold the full name of the main person, a name for the person of the scene who signs, and the name of an
    organisation where the document type lists one. No such document is about a person without a name."""
    signed = [sheet for sheet in sheets if wide_sheets._is_signed(taxonomy.DOCUMENT[sheet.document_type])]
    assert len(signed) >= 150
    full, signers, issuers = Counter(), Counter(), Counter()
    for sheet in signed:
        document, scene = taxonomy.DOCUMENT[sheet.document_type], taxonomy.SCENE[sheet.document_type]
        assert not set(range(len(sheet.persons))) - named_persons(sheet) or layout_of(sheet) in wide_sheets.ROLE_ONLY_LAYOUTS, sheet.id
        if "PERSON_NAME" not in classes_of(sheet):
            assert not sheet.persons, sheet.id  # "bare": a circular without a person
            continue
        types = {value.entity_type for value in sheet.values if value.person == 0}
        if not is_structured(sheet) and "person_full_name" in document.entity_types:
            full[bool(types & {"person_full_name", "person_signature_block"})] += 1
        signer = [role for role in scene.other_roles if wide_sheets.SIGNER_ROLE.search(role)][:1]
        if signer and layout_of(sheet) not in wide_sheets.BLOCK_LAYOUTS:
            signers[signer[0] in [person.role for index, person in enumerate(sheet.persons) if index in named_persons(sheet)]] += 1
        if set(document.entity_types) & wide_sheets.ORGANISATION_TYPES and not (records_of(sheet) > 1 and document.domain in wide_sheets.ONE_ORGANISATION_DOMAINS):
            issuers["ORGANIZATION" in classes_of(sheet)] += 1
    assert full[True] >= 40 and full[False] <= 0.03 * full[True], full
    assert signers[True] >= 20 and signers[False] <= 0.05 * signers[True], signers
    assert issuers[True] >= 80 and issuers[False] <= 0.05 * issuers[True], issuers
    assert "unnamed" not in wide_sheets._plain_kinds("military_conscription_notice", "DE", "de")  # a call-up notice to "the conscript"
    assert wide_sheets._is_signed(taxonomy.DOCUMENT["payroll_salary_certificate"]) and wide_sheets._is_signed(taxonomy.DOCUMENT["hr_works_council_minutes"])
    assert not wide_sheets._is_signed(taxonomy.DOCUMENT["gaming_crash_report"]) and not wide_sheets._is_signed(taxonomy.DOCUMENT["media_reporter_notes"])


def test_one_sheet_has_one_key_language(sheets):
    """The lead's decision D18. Pilot 3: keys of two languages in one record in 16 of 100 documents (cod_postal beside user_id); the maker
    agents of round 4 left cle_api and jeton_jwt in files of engineers. The sheet chooses the key language once: English in a document
    type of a technical domain and in code, a config file, a log and a diff; no value shows a key of the other language."""
    keyed, local = 0, Counter()
    for sheet in sheets:
        if sheet.lang == "en":
            continue
        document = taxonomy.DOCUMENT[sheet.document_type]
        languages = {common.key_language(value.cue, sheet.lang) for value in sheet.values if value.pieces and value.cue and (
            makers.KEY_LABEL.fullmatch(value.cue) or document.layout in wide_sheets.KEY_LABEL_LAYOUTS and common.LOWER_CASE_KEY.fullmatch(value.cue))} - {""}
        if languages:
            keyed += 1
            assert len(languages) == 1, (sheet.id, languages)
            local[document.domain in wide_sheets.TECHNICAL_DOMAINS or document.layout in wide_sheets.ENGLISH_KEY_LAYOUTS, languages == {sheet.lang}] += 1
    # a file of engineers has English keys; the few with labels in words (LOCAL_WORDS_SHARE) show the labels of the country, also a
    # label of one word in lower case (the lead's answer A6 of build round 5)
    assert keyed >= 250 and local[True, True] <= 0.1 * local[True, False] and local[True, False] >= 60 and local[False, True] >= 25 and local[False, False] >= 25, local
    assert common.key_language("fecha_nacimiento", "es") == "es" and common.key_language("dateOfBirth", "es") == "en"
    assert common.key_language("nir", "fr") == common.key_language("email", "de") == common.key_language("PID-5", "fr") == common.key_language("zipCode", "en") == ""
    draft = draft_of("devops_service_config", "FR")
    assert draft.english_keys and all(draft_of("devops_service_config", "FR", seed).english_keys for seed in range(8))


def test_a_lookalike_stands_only_where_the_kind_of_document_has_one(sheets):
    """Pilot 3: a look-alike with no link to the story in 12 of 100 documents (a checksum in a notebook cell, opening hours in a laboratory
    report, an ISIN on a page of tax rates, "call 311"). The kinds were drawn by the domain alone. A kind now stands only in a document
    type whose name, notes or scene say a word of the kind (LOOKALIKE_WORDS)."""
    names = {look.name for look in wide_sheets.LOOKALIKES} | {wide_sheets.FREEPHONE_NAME, wide_sheets.EMERGENCY_NAME, wide_sheets.SAMPLE_NAME}
    checked = Counter()
    for sheet in sheets:
        for value in sheet.values:
            name = value.name.split(";")[0]
            if not value.pieces and value.block is None and name in names and not is_twin(value):
                checked[name] += 1
                assert wide_sheets._holds_lookalike(sheet.document_type, name), (sheet.id, name)
                assert not (name in wide_sheets.TIME_LOOKALIKES and layout_of(sheet) == "short_text"), sheet.id
    assert sum(checked.values()) >= 500 and len(checked) >= 25, checked
    holds = wide_sheets._holds_lookalike
    assert not holds("health_lab_report", "opening hours or another range of clock times") and not holds("tax_guidance_page", "ISIN of a public security")
    assert not holds("software_notebook_cell", "file checksum (SHA-256)") and not holds("family_group_chat", "clock time alone")
    assert holds("investment_brokerage_statement", "ISIN of a public security") and holds("devops_ci_log", "git commit hash")
    assert holds("retail_order_confirmation", "article number of a product (not a customer number)")
    # the second reading of round 4: the sample card number 4111 1111 1111 1111 in a note for the courier, a service account in a WHOIS record
    assert not holds("retail_delivery_instruction", wide_sheets.SAMPLE_NAME) and holds("software_readme", wide_sheets.SAMPLE_NAME)
    assert not holds("security_whois_record", "name of a service account (a system account, not a person)")


def test_what_the_reading_of_round_4_found_is_gone(sheets):
    """My reading of 36 sheets of round 4 (results/logs/wide_fix4/sampler-content/read1): the expiry date of a card without the card, the
    no-reply mailbox of a hotel as a value of the guest, five gross salaries on one payslip, a map link in a phone call, a cashier of 77,
    "works as a masseur" for the HR manager who signs, the name of an employer beside "without work"."""
    cards = {"payment_card_number", "card_last_digits"}
    counts = Counter()
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        by_record = defaultdict(set)
        for value in sheet.values:
            if value.pieces:
                by_record[value.person or 0].add(value.entity_type)
                if value.entity_type == "email_role_mailbox" and records_of(sheet) <= 1:
                    counts["mailbox"] += 1
                    assert value.person is None, sheet.id
                if value.entity_type == "occupation_or_job_title" and value.person and records_of(sheet) <= 1:
                    raise AssertionError(f"{sheet.id}: the job of a further person; the role says it")
                if any(piece.label_class == "GEO_COORDINATES" for piece in value.pieces):
                    counts["position"] += 1
                    assert document.layout not in wide_sheets.SPOKEN_LAYOUTS, sheet.id
        for types in by_record.values():
            if types & {"card_expiry_date", "card_security_code"}:
                counts["card"] += 1
                assert types & cards, sheet.id
        if sheet.document_type == "payroll_payslip":
            assert sum(1 for value in sheet.values if value.entity_type == "salary_or_income") == 1 and records_of(sheet) == 0, sheet.id
        if sheet.persons and wide_sheets.WORKER_ROLE.search(sheet.persons[0].role) and sheet.document_type not in wide_sheets.MAIN_AGES:
            if document.domain not in wide_sheets.AGES_BY_DOMAIN and document.domain not in wide_sheets.MIXED_AGE_DOMAINS and "(record" not in sheet.persons[0].role:
                counts["worker"] += 1
                assert 18 <= age_of(sheet, 0) <= 66, (sheet.id, sheet.persons[0].role)
        for value in sheet.values:  # the second reading of round 4: care leave from work at 76
            if value.entity_type == "employment_status" and value.person is not None and age_of(sheet, value.person) >= wide_sheets.RETIREMENT_AGE:
                counts["old"] += 1
                assert common.RETIRED.search(value.text), (sheet.id, value.text)
        status = next((value for value in sheet.values if value.entity_type == "employment_status" and value.person in (0, None)), None)
        if status and document.domain in common.EMPLOYER_DOMAINS and common.NOT_WORKING.search(status.text) and records_of(sheet) <= 1:
            counts["no work"] += 1
            company_after = [value for value in sheet.values if value.entity_type == "company_name" and int(value.key[1:]) > int(status.key[1:])]
            assert not company_after or is_structured(sheet), sheet.id  # a form sorts its fields: the check is on the order of making in text
    # The payslips are built from drafts (lead decision 8 after gate G3): this set held 1 payslip after wave 3, and the guard of 2
    # sheets must not depend on what the plan draws.
    for country in ("GB", "FR", "ES", "DE", "IT", "BR"):
        for seed in range(6):
            draft = draft_of("payroll_payslip", country, seed)
            draft.fill()
            if draft.complete():
                payslip = draft.sheet(f"payslip-{country}-{seed}", frozenset())
                counts["payslip"] += 1
                assert sum(1 for value in payslip.values if value.entity_type == "salary_or_income") == 1 and records_of(payslip) == 0, payslip.id
    assert counts["mailbox"] >= 10 and counts["card"] >= 20 and counts["position"] >= 20 and counts["payslip"] >= 18 and counts["worker"] >= 10, counts
    assert not wide_sheets._person_owned("email_role_mailbox") and wide_sheets._person_owned("email_address_work")
    assert wide_sheets.WORKING == wide_sheets._age_options(random.Random(1), taxonomy.DOCUMENT["support_ticket"])[0] or not wide_sheets.WORKER_ROLE.search(
        taxonomy.SCENE["support_ticket"].main_person)


def test_a_name_with_a_middle_initial_allows_its_short_forms_in_a_talk():
    """Pilot 3 (the closed-class verifier): "Illawarra G. Abdulla" had no short form on the sheet of a meeting transcript, and the text said
    "thanks Illawarra". In a talk a full name with a title or a middle initial allows the given name and the surname alone."""
    draft = draft_of("workplace_meeting_auto_transcript")
    person = draft.people[0]
    made = makers.inside(f"{person.given} G. {person.family}", f"{person.given} G. {person.family}", "with middle initial (en)")
    draft._commit("person_full_name", 0, made)
    assert set(draft.values[-1].forms) >= {name for name in (person.given, person.family) if len(name) >= 3}
    form = draft_of("health_intake_form")
    form._commit("person_full_name", 0, makers.inside(f"{form.people[0].given} G. {form.people[0].family}", f"{form.people[0].given} G. {form.people[0].family}", "x"))
    assert not form.values[-1].forms  # a form names the person once


# ---------- round 4, the reading of 60 sheets by a fresh reader (results/logs/wide_fix4/sheet-reader-1) ----------

def test_a_file_of_a_fixed_syntax_shows_only_tags_of_its_syntax(sheets):
    """The lead's decision D23. Sheet reading of round 4: both files of a fixed syntax held form labels ("Name of company" and "Order date" in
    an EDIFACT order, <nome-completo> in an electronic invoice); on the plan 82 of 83 such sheets did. Every value of such a file stands
    under a tag of the syntax; a value that the syntax has no tag for is not on the sheet."""
    checked = Counter()
    for sheet in sheets:
        of_file = registry_finance.FILE_TAGS.get(sheet.document_type)
        if of_file is None:
            continue
        syntax = registry_finance.SYNTAX_FILES[sheet.document_type]
        tags = {tag for by_format in registry_finance.SYNTAX_TAGS[syntax].values() for found in by_format.values() for tag in found}
        tags |= set(registry_finance.MAKER_TAGS.get(syntax, ()))
        tags |= {tag for found in of_file.values() for tag in (found.values() if isinstance(found, dict) else (found,))}
        tags |= set(registry_finance.HEAD_REFERENCES.get(sheet.document_type, ()))  # MsgId and PmtInfId, in the head of the file (lead decision B12)
        for value in sheet.values:
            if value.pieces:
                checked[sheet.document_type] += 1
                assert value.cue in tags | {""}, (sheet.id, value.entity_type, value.cue)
    assert len(checked) >= 8 and sum(checked.values()) >= 300, checked
    assert draft_of("travel_pnr_dump")._cue("date_event", makers.whole("2024-03-01", "ISO", "Travel date"), None) == ""  # the segment line has no tag
    assert draft_of("health_hl7_message")._cue("occupation_or_job_title", makers.whole("nurse", "en", "Occupation"), 0) is None  # not held: not taken
    assert draft_of("health_intake_form")._cue("date_event", makers.whole("2024-03-01", "ISO", "Travel date"), None) == "Travel date"


def test_the_wifi_and_the_door_code_of_a_rented_flat_belong_to_the_host():
    """Sheet reading of round 4: the Wi-Fi key of the flat of a host was "wifi_fischerlopezrega_2021", made from the surname of the guest
    (3 of 4 such sheets of the plan held a key of the guest)."""
    found = 0
    for seed in range(40):
        draft = draft_of("travel_host_guest_messages", "AR", seed)
        draft.fill()
        for value in draft.values:
            if value.type_id in ("wifi_ssid", "wifi_key", "physical_access_code"):
                found += 1
                assert value.owner and draft.cast[value.owner] == "the host" and draft.per_family[value.owner, "PERSON_NAME"], (seed, value.type_id)
    assert found >= 15


def test_the_rows_of_a_list_of_one_place_live_in_one_town():
    """Sheet reading of round 4: the 8 stops of one driver on one day lay in Guadeloupe, Haute-Savoie, Côtes-d'Armor and five more
    départements (all 14 such lists of the plan held several towns)."""
    for document, country in (("logistics_route_sheet", "FR"), ("education_class_roster", "DE"), ("pharmacy_patient_export", "ES")):
        draft = draft_of(document, country, 5)
        draft.fill()
        assert len(draft.people) >= 3 and len({draft._town(person)["city"] for person in draft.people}) == 1, document
    other = draft_of("support_crm_export", "FR", 5)
    other.fill()
    assert len({other._town(person)["city"] for person in other.people}) > 1
    assert wide_sheets.LOCAL_LISTS <= set(taxonomy.DOCUMENT) and all(taxonomy.DOCUMENT[document].rows == "persons" for document in wide_sheets.LOCAL_LISTS)


def test_a_given_name_of_two_words_starts_with_a_name_of_its_sex(sheets):
    """Sheet reading of round 4: the attendee "Lautaro Inés Mc Kenzie" (F): the list of the women of Argentina holds the name."""
    assert wide_sheets._given_names(("Inés", "Lautaro Inés", "María José", "Ana"), ("Lautaro", "José")) == ("Inés", "María José", "Ana")
    pools = train_sheets.load_pools()
    assert "Lautaro Inés" in pools["AR"]["given_female"] and "Lautaro Inés" not in draft_of("marketing_attendee_list", "AR").given["F"]
    for sheet in sheets:
        women, men = pools[sheet.country]["given_female"], pools[sheet.country]["given_male"]
        for person in sheet.persons:
            own, other = (women, men) if person.sex == "F" else (men, women)
            first = person.given.split()[0]
            assert " " not in person.given or first in own or first not in other, (sheet.id, person.given)


def test_a_form_names_the_drug_of_a_dose_once():
    """Sheet reading of round 4: "Current medications: salbutamol" beside "Medication: salbutamol every 12 hours" on a prescription (21 of
    26 forms and files of the plan with a dose named the drug twice)."""
    for seed in range(25):
        draft = draft_of("pharmacy_prescription", "US", seed)
        draft.fill()
        assert draft.complete()
        names = [value for value in draft.values if value.type_id == "medication_name"]
        doses = [value for value in draft.values if value.type_id == "medication_dose"]
        assert doses and (len(names) == 1) != (doses[0].made.format == "with the drug"), seed
        assert not names or names[0].made.value not in doses[0].made.value
    draft = draft_of("pharmacy_prescription", "US", 1)
    draft._commit("medication_dose", 0, makers.inside("Medication: metformin 850 mg twice daily", "metformin 850 mg twice daily", "with the drug", "Medication"))
    assert draft._excluded("medication_name", 0) and not draft_of("pharmacy_prescription", "US", 1)._excluded("medication_name", 0)


def test_a_list_of_names_and_the_dump_of_a_tool_follow_their_kind():
    """Sheet reading of round 4: a sign-in sheet without a person (only a company and a look-alike word), and "NOMBRE Y APELLIDOS" and
    "SITIO WEB" as the keys of the metadata dump of a photo."""
    assert wide_sheets._plain_kinds("nonprofit_sign_in_sheet", "AR", "es") == ()
    for seed in range(20):
        draft = draft_of("media_photo_metadata", "CO", seed)
        assert draft.label_style != "words" and draft.english_keys



def test_the_xml_block_of_a_fixed_syntax_has_the_elements_of_its_schema(sheets):
    """The lead's decision D23, sheet reading of round 4 (second reader): the block of an ISO 20022 file read "<elementos><elemento><nm>.."
    and held a date with slashes. The block of an XML file of a fixed syntax (registry_finance.XML_RECORDS) holds only elements of the
    paths of its syntax, each name as the schema writes it and in the order of the schema, and its dates are ISO dates."""
    seen = Counter()
    for sheet in sheets:
        if sheet.document_type not in registry_finance.XML_RECORDS:
            continue
        record, records, paths = registry_finance.XML_RECORDS[sheet.document_type]
        root = ET.fromstring(re.sub(r"<(/?)c[ab]c:", r"<\1", sheet.blocks[0].text).encode())  # without the prefixes of UBL, which the root of the file declares
        order = [re.sub(r"c[ab]c:", "", path) for path in paths.values()]
        assert sheet.date_style == common.ISO_DATE_STYLE and root.tag in (record, records), sheet.id
        for element in ([root] if root.tag == record else list(root)):
            assert element.tag == record, sheet.id
            leaves = ["/".join(step.tag for step in chain[1:]) for chain in leaf_chains(element)]
            assert leaves and set(leaves) <= set(order) and leaves == sorted(leaves, key=order.index), (sheet.id, leaves)
            seen[sheet.document_type] += 1
    assert set(seen) == set(registry_finance.XML_RECORDS), seen


def leaf_chains(element: ET.Element, above: tuple = ()) -> list[tuple]:
    """Each element without a child, with the elements above it."""
    chain = (*above, element)
    return [chain] if not len(element) else [found for child in element for found in leaf_chains(child, chain)]


def test_the_rows_of_a_list_stand_in_the_order_of_time(sheets):
    """Sheet reading of round 4 (second reader): the 4 rows of a driver log read 29 Mar, 3 Apr, 11 Mar, 3 Apr; call records, a medication
    record and a brokerage statement were out of order too. On a plan 131 of 133 blocks with 3 or more time stamps were. The rows of a
    list follow their time stamps, else their event dates, when code can read them (wide_sheets._moment)."""
    checked = Counter()
    for sheet in sheets:
        for type_id in wide_sheets.TIME_ORDER_TYPES:
            cells = [value for value in sheet.values if value.block and value.entity_type == type_id and value.pieces]
            moments = [wide_sheets._moment(value.text, sheet.date_style) for value in cells]
            if len(cells) >= 3 and None not in moments and len(cells) == records_of(sheet):
                placed = sorted(zip((sheet.blocks[0].text.find(value.text) for value in cells), moments))
                assert all(place >= 0 for place, _ in placed) and [moment for _, moment in placed] == sorted(moments), (sheet.id, type_id)
                checked[type_id] += 1
                break
    assert checked["datetime_timestamp"] >= 80 and checked["date_event"] >= 5, checked
    assert wide_sheets._moment("2024-03-29T10:15:00-04:00", "DD/MM/YYYY") == datetime.datetime(2024, 3, 29, 14, 15)
    assert wide_sheets._moment("2024-03-29 10:15:00", "") == datetime.datetime(2024, 3, 29, 10, 15)
    assert wide_sheets._moment("3.4.2024", "D.M.YYYY") == datetime.datetime(2024, 4, 3) and wide_sheets._moment("04/03/2024", "MM/DD/YYYY") == datetime.datetime(2024, 4, 3)
    assert wide_sheets._moment("3.4.24", "D.M.YYYY") is None and wide_sheets._moment("3 avril 2024", "DD/MM/YYYY") is None and wide_sheets._moment("31/02/2024", "DD/MM/YYYY") is None


# ---------- round 5: the crash of round 4, the key language of the sheet, the 70 classes ----------

def test_the_first_row_of_a_list_of_one_place_has_its_home_in_a_place_of_the_pool(monkeypatch):
    """The tells verifier of round 4: build_sheets('wide_verify_plan', 2000, 21) stopped with "public_electoral_register: no person of
    5000 has a home in APO". 0.5% of the persons of the United States have a military post office as their home: a place with a postal
    code of its own, which is the home of no second person. The first row of a list of one place now takes a person whose home is an
    entry of the place pool. Here the first person that the draft draws has such a home (the real case: the draft of seed 51)."""
    post_office = {"city": "APO", "postcode": "09642", "region": "AE"}
    real_town, first_drawn = wide_sheets._Draft._town, []

    def town(self, person):
        if not first_drawn:
            first_drawn.append(person)
        return post_office if person is first_drawn[0] else real_town(self, person)

    monkeypatch.setattr(wide_sheets._Draft, "_town", town)
    draft = draft_of("public_electoral_register", "US", 4)
    places = draft.pools["place"]
    assert post_office not in places and first_drawn[0] not in draft.people and len(draft.people) >= 3
    assert draft._town(draft.people[0]) in places and len({draft._town(person)["city"] for person in draft.people}) == 1
    with pytest.raises(RuntimeError, match="no person of 5000 has a home in APO"):  # a later row lives in the town of the first row, or the draft stops
        draft._person(wide_sheets._days(wide_sheets.ADULT), town=post_office)


# The layouts on which the writer is told the language of the keys that it adds (build round 5, package writer, task 3).
WRITER_KEY_LAYOUTS = {"key_value", "config", "json", "xml", "csv", "payload", "code", "log"}


def json_keys(node) -> list[str]:
    """Every key of a parsed JSON text, at every depth."""
    if isinstance(node, dict):
        return [name for key, value in node.items() for name in (key, *json_keys(value))]
    return [name for value in node for name in json_keys(value)] if isinstance(node, list) else []


def keys_of_json_block(text: str) -> list[str]:
    """The keys of a JSON block: one document, or one document per line."""
    try:
        return json_keys(json.loads(text))
    except ValueError:
        return [name for line in text.splitlines() if line.strip() for name in json_keys(json.loads(line))]


def test_a_sheet_saves_the_language_of_its_keys(sheets):
    """The closed-class verifier of round 4: 5 of 163 structured documents that are not English held keys of two languages (de-000055:
    full_name and door_code beside auftrag_nr_typ and termin). The keys of the sheet are of one language (D18); the second language came
    from the keys that the writer adds, and the writer did not know the choice of the sheet. The sheet now saves it
    (WideSheet.key_language): "en", or the language of the sheet.

    Review of round 5: the sheet said "en" whenever its keys would be English (english_keys), also when it wrote its labels in words,
    which are form labels of the country (13 of 16 sheets of another language with a key layout said "en"; 7 of the 13 showed only
    labels of the document language, two of them as the keys of a JSON block: {"identite":..,"dn":..,"cp":..}). The key language is
    the language of the labels that the sheet shows: every cue of a labelled value, not only a cue in a key case, and every key of a
    JSON block. A file of a fixed syntax shows the tags of the syntax: English.
    This set, 831 sheets of another language on a layout with keys: 43 files of a fixed syntax; of the 788 others no sheet with English
    keys shows a cue of the document language (154 sheets of a technical file did before the fix) and 2 of 109 JSON blocks hold a key
    that reads as one ("version" in es, "ean" in pt). 25 of the 410 sheets with labels of the document language also show an English
    label of the label lists of that language (user_id, apikey, IMEISV, "Customer ID") or the carrier of a value ("sig="); 2 JSON
    blocks hold its key."""
    seen, cues, block_keys, of_syntax, technical, local_in_technical = Counter(), Counter(), Counter(), 0, 0, 0
    for sheet in sheets:
        document = taxonomy.DOCUMENT[sheet.document_type]
        assert sheet.key_language in ("en", sheet.lang), sheet.id
        seen[sheet.lang == "en", sheet.key_language == "en"] += 1
        if sheet.lang == "en" or document.layout not in WRITER_KEY_LAYOUTS:
            continue
        if document.id in registry_finance.FILE_TAGS:  # the tags of a syntax (PstCd, NAD+BY) are no words of a language
            assert sheet.key_language == "en", sheet.id
            of_syntax += 1
            continue
        if document.id in wide_sheets.TOOL_FILES:
            assert sheet.key_language == "en", sheet.id
        shown = [value.cue for value in sheet.values if value.pieces and value.cue]
        names = [name for block in sheet.blocks if block.layout == "json" for name in keys_of_json_block(block.text)]
        for counter, labels in ((cues, shown), (block_keys, names)):
            for language in {common.key_language(label, sheet.lang) for label in labels} - {""}:
                counter[language == "en", language == sheet.key_language] += 1  # (the label is English, it is of the key language of the sheet) -> sheets
        if document.domain in wide_sheets.TECHNICAL_DOMAINS or document.layout in wide_sheets.ENGLISH_KEY_LAYOUTS:
            technical += 1
            local_in_technical += sheet.key_language == sheet.lang
    assert not seen[True, False] and seen[False, True] >= 300 and seen[False, False] >= 300, seen
    # A file of engineers with labels in words shows the labels of the country. Real engineers write such a file, but rarely (the
    # lead's answer A6 of build round 5): 154 of 406 such sheets of this set did (38%); the bound is 10% (wide_sheets.LOCAL_WORDS_SHARE).
    assert of_syntax >= 20 and technical >= 300 and 0 < local_in_technical <= 0.1 * technical, (of_syntax, technical, local_in_technical)
    # (228 sheets show a label of the document language since a file of engineers rarely has labels in words; 400 or more before)
    assert cues[True, True] >= 250 and cues[False, True] >= 150 and block_keys[True, True] >= 60 and block_keys[False, True] >= 15, (cues, block_keys)
    assert not cues[False, False] and block_keys[False, False] <= 0.03 * block_keys[True, True], (cues, block_keys)
    # a sheet with labels of the document language shows no English label of the label lists (the key check of _Draft._make; 25 of
    # 410 such sheets did before build round 5, wave 2)
    assert not cues[True, False] and block_keys[True, False] <= 0.08 * block_keys[False, True], (cues, block_keys)


@pytest.mark.parametrize("document_id, country, lang", [
    ("devops_service_config", "FR", "fr"),  # a file of engineers: its keys are always English, its labels in words are French
    ("devops_status_api_response", "IT", "it"),
    ("insurance_quote_request", "FR", "fr"),  # a file of another domain: English keys or French keys, drawn
])
def test_the_key_language_follows_the_labels_that_the_sheet_writes(document_id, country, lang):
    """The rule of _Draft.key_language: English only on a sheet that writes its labels as English keys. A sheet with labels in words
    writes the form labels of the country, also where english_keys is true, and saves the document language. Before the fix the sheet
    saved "en" from english_keys alone."""
    drawn = Counter()
    for seed in range(240):  # a file of engineers writes its labels in words on 8% of the sheets (wide_sheets.LOCAL_WORDS_SHARE)
        draft = draft_of(document_id, country, seed)
        draft.fill()
        sheet = draft.sheet("s", frozenset())
        assert sheet.key_language == ("en" if draft.english_keys and draft.label_style != "words" else lang), (seed, draft.label_style)
        drawn[draft.english_keys, draft.label_style == "words", sheet.key_language] += 1
        for cue in (value.cue for value in sheet.values if value.pieces and value.cue):
            assert common.key_language(cue, lang) in ("", sheet.key_language), (seed, cue)
    assert drawn[True, True, lang] and drawn[True, False, "en"], drawn  # labels in words on a sheet with english_keys: the case of the review
    assert draft.labels_in == draft.key_language  # the item fields and the plain columns take the same language
    if taxonomy.DOCUMENT[document_id].domain in wide_sheets.TECHNICAL_DOMAINS:
        assert not drawn[False, True, lang] and not drawn[False, False, lang], drawn
    else:
        assert drawn[False, False, lang], drawn


def test_a_file_of_a_fixed_syntax_saves_english_keys():
    """The values of such a file stand under the tags of the syntax (registry_finance.FILE_TAGS: Nm, PstCd, cbc:ID, givenName), which
    are of no country, and the file always has the label style "words". Its key language is English also where english_keys is false:
    the writer must not add a tag of Spanish words to an ISO 20022 file."""
    drawn = Counter()
    for document_id, country in (("banking_iso20022_file", "ES"), ("payments_einvoice_xml", "DE"), ("software_ldif_export", "IT"), ("company_edi_order_message", "FR")):
        for seed in range(12):
            draft = draft_of(document_id, country, seed)
            draft.fill()
            assert draft.sheet("s", frozenset()).key_language == "en", (document_id, seed, draft.english_keys)
            assert draft.label_style == "words" and draft.key_language == "en" and draft.labels_in == draft.lang
            drawn[draft.english_keys] += 1
    assert drawn[True] and drawn[False], drawn
    draft = draft_of("it_helpdesk_meeting_invite", "FR")  # a text with "ID réunion" lines around a calendar entry: no tag table, labels in words
    assert draft.document.id in wide_sheets.SYNTAX_FILES and draft.document.id not in registry_finance.FILE_TAGS and draft.key_language == "fr"
    assert draft_of("health_intake_form", "DE").key_language == "de"  # a paper form has labels in words
    assert draft_of("health_intake_form", "GB").key_language == "en"
    assert WideSheet("s", "de", "DE", "health_intake_form", "claude-haiku-5-5", 50, "2026-03-14", "a visit", [], []).key_language == ""  # a sheet of an earlier round


NEW_CLASSES = ("NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "BIOMETRIC_ID", "TRAVEL_BOOKING_REFERENCE", "PLACE_OF_BIRTH", "HEALTH_CONDITION", "MEDICATION",
               "MEDICAL_PROCEDURE", "MEDICAL_TEST_RESULT", "GENETIC_DATA", "MENTAL_HEALTH", "SUBSTANCE_USE", "MEDICAL_CODE", "REGION_OR_COUNTRY", "TIMESTAMP")


def test_a_small_plan_builds_with_the_classes_of_label_space_v2(tmp_path):
    """Build round 5: the sheet builder works on the 70 classes. A plan of 300 sheets ends, every piece has a class of label space v2,
    and the plan report gives each of the 70 classes its floor."""
    built = wide_sheets.build_sheets("v2_names_plan", 50, 21)
    assert len(built) == 300 and len(taxonomy.CLASS) == 70 and set(NEW_CLASSES) <= set(taxonomy.CLASS)
    seen = Counter()
    for sheet in built:
        wide_write.check_sheet(sheet)
        assert sheet.key_language in ("en", sheet.lang)
        for holder in (*sheet.values, *sheet.blocks):
            for piece in holder.pieces:
                assert taxonomy.ENTITY[piece.entity_type].label_class == piece.label_class in taxonomy.CLASS, (sheet.id, piece)
                seen[piece.label_class] += 1
    # 15 of the 16 classes that v2 added have a sheet value; SUBSTANCE_USE has none before the pools of wave 2 (tests/test_joint_sampler.py)
    assert set(NEW_CLASSES) - set(seen) <= {"SUBSTANCE_USE"}, sorted(set(NEW_CLASSES) - set(seen))
    report = wide_sheets.plan(built, 50)
    for lang, language in report["languages"].items():
        assert set(language["classes"]) == set(taxonomy.CLASS)
        assert {name: entry["floor"] for name, entry in language["classes"].items()} == wide_sheets.class_floors(lang)
    write_sheets(tmp_path / "sheets.jsonl", built)
    assert list(read_sheets(tmp_path / "sheets.jsonl")) == built


# ---------- build round 5, wave 2 (package sampler): document floors, the plan report, the kinds without a label, twins, bare numbers ----------

def test_a_document_type_with_a_floor_gets_its_share_and_is_free_of_the_cap(monkeypatch):
    """Decision D40: the machine formats of banks and trade have a floor (taxonomy.DOCUMENT_FLOORS: a share of the sheets of a
    language). The draw takes a floor type first while it is under its share, and its cap is 1.2 times its floor. Before build round 5
    the table was not read: 0 or 1 sheet of the SWIFT message in 150 sheets (the cap of every type: 2)."""
    monkeypatch.setattr(taxonomy, "DOCUMENT_FLOORS", {"banking_swift_mt103": 0.04})
    quota, pools = wide_sheets.Quota.of("en", 150, {}), train_sheets.load_pools()
    assert quota.cap <= 2 and quota.cap_of("banking_swift_mt103") == 8 and quota.cap_of("banking_statement") == quota.cap  # ceil(1.2 x 0.04 x 150) = 8
    built = [wide_sheets._sheet(random.Random(f"floor {index}"), f"x-{index}", quota, pools, frozenset()) for index in range(150)]
    places = [index for index, sheet in enumerate(built) if sheet.document_type == "banking_swift_mt103"]
    assert 6 <= len(places) <= 8, places  # 4% of 150 is 6
    assert places[0] >= 10 and max(later - earlier for earlier, later in zip(places, places[1:])) <= 40, places  # spread over the run, not at its start
    assert max(count for document_id, count in quota.used.items() if document_id != "banking_swift_mt103") <= quota.cap
    report = wide_sheets.plan(built, 150)["languages"]["en"]["document_floors"]
    assert report == {"banking_swift_mt103": {"planned": len(places), "floor": 0.04, "floor_sheets": 6.0, "cap": 8}}
    # a floor of a document type that no country of the language has is not a floor of that language
    assert "banking_swift_mt103" in wide_sheets.Quota.of("fr", 100, {}).document_floors


def test_an_unknown_document_floor_raises(monkeypatch):
    with pytest.raises(ValueError, match="no_such_document"):
        wide_sheets.check_document_floors({"no_such_document": 0.01})
    with pytest.raises(ValueError):
        wide_sheets.check_document_floors({"banking_swift_mt103": 1.5})
    wide_sheets.check_document_floors(taxonomy.DOCUMENT_FLOORS)  # the table of the taxonomy passes (the check runs at import)
    monkeypatch.setattr(taxonomy, "DOCUMENT_FLOORS", {"banking_swift_mt103": 0.003, "no_such_document": 0.01})
    with pytest.raises(ValueError, match="no_such_document"):
        wide_sheets.Quota.of("en", 100, {})


def test_a_large_set_that_misses_a_document_floor_raises(monkeypatch):
    """build_sheets raises when a floor type ends under 50% of its floor in a set of 1,000 sheets per language or more: the makers
    cannot fill its sheets, and a plan without them must not pass in silence. A small set is not checked."""
    monkeypatch.setattr(taxonomy, "DOCUMENT_FLOORS", {"banking_swift_mt103": 0.01})
    quota = wide_sheets.Quota.of("en", 1000, {})
    quota.used["banking_swift_mt103"] = 4  # the floor is 10 sheets
    with pytest.raises(RuntimeError, match="banking_swift_mt103"):
        wide_sheets.check_floors_reached(quota, 1000)
    wide_sheets.check_floors_reached(quota, 999)
    quota.used["banking_swift_mt103"] = 5
    wide_sheets.check_floors_reached(quota, 1000)


@pytest.mark.parametrize("country", ["ES", "IT", "PT"])
def test_a_plain_sheet_of_citation_rows_holds_a_citation_without_a_person(country):
    """Task 20 of the lead after gate G3: a plan of 5,000 sheets per language held 17 Spanish sheets of legal_citation_rows against a
    floor of 50. The cause: a sheet of a plain kind (no person, or a person by role) took one citation, and a citation whose party is a
    person has a piece of a masked class, so 30 to 41 of 100 plain drafts were dropped (0 of 100 named drafts). A value of a type
    whose pieces are of several classes is now made again until its pieces fit the kind (wide_sheets.KIND_TRIES)."""
    document, pools = taxonomy.DOCUMENT["legal_citation_rows"], train_sheets.load_pools()
    for kind in ("bare", "unnamed"):
        complete = 0
        for seed in range(100):
            draft = wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of(LANGUAGE[country], 100, {}), country, document, kind, pools[country], wide_sheets.ADULT)
            draft.fill()
            if draft.complete():
                complete += 1
                classes = {part.label_class for value in draft.values for part in makers.pieces(value.type_id, value.made)}
                assert "case_citation" in {value.type_id for value in draft.values} and not any(map(taxonomy.masked_by_default, classes)), (kind, seed, classes)
        assert complete >= 97, (country, kind, complete)


@pytest.mark.parametrize("dropped_of_four, least, most", [(2, 45, 60), (4, 0, 0)])
def test_a_floor_type_with_some_dropped_drafts_is_drawn_first_in_a_long_plan(monkeypatch, dropped_of_four, least, most):
    """Task 20 of the lead after gate G3: the supply of a floor type did not grow with the plan. The sampler stopped drawing a floor
    type first after FLOOR_TRIES dropped drafts in a country, counted over the whole run: with any share of dropped drafts a long
    plan ran dry (Spanish citation rows: 20 drops after 1,800 sheets, then no sheet). Now only the drafts that were dropped since the
    last sheet of the type in the country count: a type that the makers fill now and then goes on, and a type that they never fill
    is tried FLOOR_TRIES times in each country."""
    document_id, drafts = "legal_citation_rows", itertools.count()
    complete = wide_sheets._Draft.complete
    monkeypatch.setattr(wide_sheets._Draft, "complete", lambda self: complete(self) and (self.document.id != document_id or next(drafts) % 4 >= dropped_of_four))
    monkeypatch.setattr(taxonomy, "DOCUMENT_FLOORS", {document_id: 0.05})
    quota, pools, rng = wide_sheets.Quota.of("pt", 1000, {}), train_sheets.load_pools(), random.Random(5)  # Portugal is the one country of the language with the type
    for index in range(1000):
        wide_sheets._sheet(rng, f"x-{index}", quota, pools, frozenset())
    assert least <= quota.used[document_id] <= most, quota.used[document_id]  # the floor is 50 sheets, the cap 60
    if not most:  # after FLOOR_TRIES drops the type is drawn only like every other type: for a target that it lists, the less the more it was dropped
        assert wide_sheets.FLOOR_TRIES <= quota.dropped[document_id, "PT"] <= 2 * wide_sheets.FLOOR_TRIES, quota.dropped[document_id, "PT"]


PLAN_CLASS_KEYS = {"target", "target_of_this_size", "listed_by", "capacity", "top_type", "top_type_share", "one_type_flag", "below_target", "ratio_to_target",
                   "under_90", "minimum", "under_minimum"}


def test_the_plan_report_gives_the_target_and_the_reason_of_each_class(plan, sheets):
    sheets_of_plan = sheets
    """Decisions D41.3 and D41.4: per class and language the target (floor x 0.117 in a set of 5,000 per language), the document types
    that list the class and the sheets that they hold at their caps, the largest entity type with its share, the flag above 60% with 3
    or more served types, and the reason when the class is below its target. Review of build round 5: the report gave no ratio to
    the target, no flag under 90% of it and no minimum, showed floor x 0.117 for the three classes whose target D41 names, cut the
    name of a look-alike kind at its first semicolon, and said nothing of the rules of decision D40 per language."""
    flags = Counter()
    for lang, language in plan["languages"].items():
        for name, entry in language["classes"].items():
            assert PLAN_CLASS_KEYS <= set(entry), (lang, name)
            assert entry["target"] == wide_sheets.CLASS_TARGETS.get(name, round(entry["floor"] * 0.117)) and entry["target_of_this_size"] == round(entry["target"] * PER_LANG / 5000, 1)
            assert bool(entry["below_target"]) == (entry["planned"] < entry["target"] * PER_LANG / 5000), (lang, name, entry)
            assert entry["ratio_to_target"] == round(entry["planned"] / (entry["target"] * PER_LANG / 5000), 3)
            assert entry["under_90"] == (entry["planned"] < 0.9 * entry["target"] * PER_LANG / 5000) and (not entry["under_90"] or entry["below_target"])
            assert entry["minimum"] == (round(entry["target"] / 2) if name in taxonomy.CLASS_FLOORS else None)
            assert entry["under_minimum"] == (name in taxonomy.CLASS_FLOORS and entry["planned"] < entry["minimum"] * PER_LANG / 5000)
            flags[name, "under_minimum"] += entry["under_minimum"]
            types = {type_id: other["planned"] for type_id, other in language["types"].items() if other["class"] == name}
            assert sum(types.values()) == entry["planned"] and len(types) == entry["served_types"]
            if entry["planned"]:
                assert types[entry["top_type"]] == max(types.values()) and entry["top_type_share"] == round(max(types.values()) / entry["planned"], 4)
            assert entry["one_type_flag"] == (entry["top_type_share"] > 0.6 and entry["served_types"] >= 3)
            flags[name] += entry["one_type_flag"]
            if name in NO_SHEET_VALUE[lang]:
                assert entry["below_target"].startswith("no entity type") and not entry["listed_by"] and not entry["capacity"]
            elif entry["capacity"] < 1.5 * entry["target"] * PER_LANG / 5000 and entry["below_target"]:
                assert "at their caps" in entry["below_target"], (lang, name)
        assert language["classes"]["PERSON_NAME"]["target"] >= 351  # 0.117 x the floor of a masked class
        assert set(language["document_floors"]) == set(taxonomy.DOCUMENT_FLOORS) & set(wide_sheets.document_types_of(lang))
        # decision D41: the targets of the classes with a floor of their own and the three targets that the decision names
        targets = {name: (entry["target"], entry["minimum"]) for name, entry in language["classes"].items()}
        # (a class with many served types has a higher floor: NATIONAL_ID in Spanish, 14 types, 4,200)
        assert targets["TAX_ID"] == targets["BIOMETRIC_ID"] == (398, 199) and targets["MEDICAL_CODE"] == targets["SUBSTANCE_USE"] == (304, 152)
        assert targets["HEALTH_CONDITION"] == targets["REGION_OR_COUNTRY"] == (2000, None) and targets["TIMESTAMP"] == (4000, None)
        # the rules of decision D40 per language, the layouts that tell the mask (answer A5) and the shares of the generic types
        own = [sheet for sheet in sheets_of_plan if sheet.lang == lang]
        variations = Counter(variation for sheet in own for variation in sheet.writer_variations)
        assert language["writer_variations"] == {variation: {"sheets": variations[variation], "share": round(variations[variation] / PER_LANG, 4)}
                                                 for variation in ("no_cue_bare_value", "table_without_header", wide_sheets.IN_PLACE_VARIATION)}
        assert sum(language["bare_number_classes"].values()) >= variations["no_cue_bare_value"] + variations["table_without_header"]
        assert 0 < language["in_place_with_hard_negative"] <= variations[wide_sheets.IN_PLACE_VARIATION]
        assert set(language["twins"]) == set(taxonomy.TWINS) | set(taxonomy.LABELLED_TWINS)
        code = language["twins"]["access_code_long"]
        assert code["sheets"] == code["with_twin"] == sum(1 for sheet in own if any(value.entity_type == "access_code_long" and value.pieces for value in sheet.values))
        assert all(entry["with_twin"] <= entry["sheets"] for entry in language["twins"].values())
        assert {name: entry["target"] for name, entry in language["forms_of_d40"].items()} == {"access_code_long": 300, "phone_extension": 150, "email_in_words": 50}  # lead decision B4
        assert language["forms_of_d40"]["access_code_long"]["planned"] == sum(1 for sheet in own for value in sheet.values if value.entity_type == "access_code_long" and value.pieces)
        assert abs(sum(language["layout_shares"].values()) - 1) < 0.01 and language["layout_shares"]["form"] == round(sum(1 for sheet in own if layout_of(sheet) == "form") / PER_LANG, 4)
        engineers = language["files_of_engineers"]
        assert (engineers["sheets"] == 0) == (lang == "en") and engineers["labels_of_the_document_language"] <= 0.15 * engineers["sheets"], (lang, engineers)
        assert language["layouts_that_tell_the_mask"] == []  # lead decision B2: the article master file gives the plain sheets of fixed_width (it was ["fixed_width"])
        assert language["type_shares"] == {type_id: round(share, 4) for type_id, share in wide_sheets.type_shares(lang).items() if type_id in wide_sheets.served_types(lang)}
    # a kind of look-alike is counted under its whole name, with or without a semicolon in it, a hint or the place of a block after it
    cloud = "name of a cloud resource (account id, ARN or bucket; not a key and not a person)"
    kinds = Counter(wide_sheets.lookalike_kind(value.name) for sheet in sheets_of_plan for value in sheet.values if not value.pieces)
    assert plan["lookalikes"] == dict(kinds.most_common()) and kinds[cloud] >= 1 and kinds[wide_sheets.NINE_DIGIT_NAME] >= 15 and kinds[wide_sheets.SAME_SHAPE_NAME] >= 30
    assert wide_sheets.lookalike_kind(cloud) == cloud and wide_sheets.lookalike_kind(wide_sheets._shown_name(wide_sheets.LOOKALIKE[wide_sheets.NINE_DIGIT_NAME])) == wide_sheets.NINE_DIGIT_NAME
    assert set(kinds) - {wide_sheets.SAME_SHAPE_NAME, wide_sheets.FREEPHONE_NAME, wide_sheets.EMERGENCY_NAME, wide_sheets.SAMPLE_NAME, wide_sheets.WORD_NAME,
                         wide_sheets.SENSE_PHRASE_NAME} <= (
        set(wide_sheets.LOOKALIKE) | {name for rows in wide_sheets.MESSAGE_NUMBERS.values() for name, _, _ in rows} | {name for _, _, name, _, _ in wide_sheets.ITEM_FIELDS}
        | {name for name, _, _ in wide_sheets.RECORD_COUNTS.values()})
    # a class without a floor of its own has no minimum (until the document lists of wave 3 BIOMETRIC_ID stood on one document type and
    # was under its minimum in 4 languages or more; package doc-lists gave it its lists)
    assert not flags["PERSON_NAME", "under_minimum"] and not flags["TIMESTAMP", "under_minimum"], flags
    assert flags["DATE"] >= 4, flags  # date_event gives 65% to 75% of the DATE values of a language (GENERIC_TYPE_AFTER_SPLIT)
    files = wide_sheets.pools_sha()  # the pools of the repository: one digest per file
    assert len(files) >= 40 and all(re.fullmatch(r"data/synth/pools(?:_wide)?/[\w.]+", name) and re.fullmatch(r"[0-9a-f]{64}", digest) for name, digest in files.items())


M10_KINDS = ("nolabel_trace_or_request_uuid", "nolabel_user_agent", "nolabel_client_id_or_publishable_key", "nolabel_certificate", "nolabel_hash_or_checksum",
             "nolabel_encoded_block", "nolabel_security_code", "nolabel_sku_or_model", "nolabel_flight_or_seat", "nolabel_service_phone", "nolabel_legal_citation",
             "nolabel_consent_string", "nolabel_cloud_resource_name")
NEW_KINDS = 20  # the kinds of look-alike that build round 5 added: the last entries of wide_sheets.LOOKALIKES


def test_every_kind_without_a_label_of_the_proposal_has_a_lookalike():
    """Proposal M10 and decisions D40 N3, N4, B2, J3 and J4: each of the 13 kinds without a label maps to kinds of look-alike that the
    sheet builder writes, each with the words of the document types that hold it. A new kind never reads as a date, never passes the
    card check, and is no sample constant."""
    assert set(wide_sheets.NO_LABEL_KINDS) == set(M10_KINDS) and len(M10_KINDS) == 13
    by_name = {look.name: look for look in wide_sheets.LOOKALIKES}
    for kind, names in wide_sheets.NO_LABEL_KINDS.items():
        assert names and all(name in wide_sheets.LOOKALIKE_WORDS for name in names), kind
        assert all(name in by_name or name in (wide_sheets.FREEPHONE_NAME, wide_sheets.EMERGENCY_NAME) for name in names), kind
    new = wide_sheets.LOOKALIKES[-NEW_KINDS:]
    assert new[0].name.startswith("client id") and {name for names in wide_sheets.NO_LABEL_KINDS.values() for name in names} & {look.name for look in new}
    rng, never = random.Random(4), set(taxonomy.NEVER_LABELLED_CONSTANTS) | set(taxonomy.NEVER_LABELLED_ADDRESSES)
    for look in new:
        documents = [document.id for document in taxonomy.DOCUMENT_TYPES if document.domain in look.domains and wide_sheets._holds_lookalike(document.id, look.name)]
        assert documents, look.name  # a kind stands only where the kind of document has one (LOOKALIKE_WORDS)
        for lang in taxonomy.LANGUAGE_COUNTRIES:
            texts = [look.make(rng, lang) for _ in range(300)]
            assert len(set(texts)) >= 15 and all(text and text == text.strip() and "\n" not in text for text in texts), look.name
            assert not [text for text in texts if wide_annotate.CODE_DATE.fullmatch(text) or wide_sheets.DATE_SHAPE.fullmatch(text)], look.name
            assert not [text for text in texts if wide_sheets.passes_card_check(text) or text in never], look.name
    assert wide_sheets.passes_card_check("4539 1488 0343 6467") and wide_sheets.passes_card_check("4539148803436467")
    assert not wide_sheets.passes_card_check("4539 1488 0343 6468") and not wide_sheets.passes_card_check("123456789012") and not wide_sheets.passes_card_check("0x4539148803436467")
    encoded = [by_name["encoded block of ordinary data (Base64 of a page cursor or a setting, not a secret)"].make(rng, "en") for _ in range(200)]
    assert max(map(len, encoded)) < 60
    hashes = [by_name["transaction hash of a public blockchain (not a wallet)"].make(rng, "en") for _ in range(50)]
    assert all(re.fullmatch(r"0x[0-9a-f]{64}", text) for text in hashes)


def test_the_check_digits_of_the_new_kinds_follow_their_schemes():
    """One published example of each scheme passes the rule that its maker uses: the container number CSQU3054383 (ISO 6346), the CAS
    number of water 7732-18-5, the EC number 200-001-8, the CUSIP 037833100, and the GS1 check digit of an 18-digit code."""
    rng = random.Random(6)
    values = [wide_sheets.CONTAINER_VALUES[ord(char) - ord("A")] if char.isalpha() else int(char) for char in "CSQU305438"]
    assert sum(value << place for place, value in enumerate(values)) % 11 % 10 == 3 and len(wide_sheets.CONTAINER_VALUES) == 26
    for _ in range(300):
        container = re.sub(r"[ -]", "", wide_sheets._container(rng, "en"))
        values = [wide_sheets.CONTAINER_VALUES[ord(char) - ord("A")] if char.isalpha() else int(char) for char in container[:10]]
        assert re.fullmatch(r"[A-Z]{3}U\d{7}", container) and sum(value << place for place, value in enumerate(values)) % 11 % 10 == int(container[10])
        cas = wide_sheets._cas(rng, "en")
        digits = cas.replace("-", "")
        assert re.fullmatch(r"\d{5,6}-\d{2}-\d", cas) and sum(place * int(digit) for place, digit in enumerate(reversed(digits[:-1]), 1)) % 10 == int(digits[-1])
        ec = wide_sheets._ec_number(rng, "en").replace("-", "")
        assert len(ec) == 7 and sum(place * int(digit) for place, digit in enumerate(ec[:6], 1)) % 11 == int(ec[6])
        sscc = re.sub(r"\D", "", wide_sheets._sscc(rng))[-18:]
        assert sum(int(digit) * (3 if place % 2 == 0 else 1) for place, digit in enumerate(reversed(sscc[:-1]))) % 10 == -int(sscc[-1]) % 10
        cusip = wide_sheets._cusip(rng, "en")
        assert re.fullmatch(r"[0-9A-Z]{9}", cusip) and not cusip.isdigit()
    assert sum(place * int(digit) for place, digit in enumerate(reversed("773218"), 1)) % 10 == 5  # water
    assert sum(place * int(digit) for place, digit in enumerate("200001", 1)) % 11 == 8
    apple = [int(char, 36) * (2 if index % 2 else 1) for index, char in enumerate("03783310")]
    assert -sum(value // 10 + value % 10 for value in apple) % 10 == 0


NINE_DIGITS = re.compile(r"\d{9}|\d{3}([ .-])\d{3}\1\d{3}")


def test_a_record_number_of_nine_digits_is_never_a_social_security_or_a_routing_number():
    """Decision D40 N3: the twin of a long access code is a record or batch number of 9 digits, plain or in the groups 3-3-3. Never in
    the groups 3-2-4 (a US social security number, which its shape shows) and never with the check sum of a US routing number."""
    rng = random.Random(8)
    texts = [wide_sheets._nine_digits(rng, lang) for lang in taxonomy.LANGUAGE_COUNTRIES for _ in range(500)]
    assert all(NINE_DIGITS.fullmatch(text) for text in texts) and len({re.sub(r"\d", "9", text) for text in texts}) == 4  # plain, and 3-3-3 with a space, a hyphen or a dot
    assert not [text for text in texts if re.fullmatch(r"\d{3}\D\d{2}\D\d{4}", text)]
    assert not [text for text in texts if common.weighted(re.sub(r"\D", "", text), (3, 7, 1) * 3) % 10 == 0]
    look = wide_sheets.LOOKALIKE[wide_sheets.NINE_DIGIT_NAME]
    assert taxonomy.TWINS["access_code_long"] == look.name and "routing" in look.hint and wide_sheets._shown_name(look) == f"{look.name}; {look.hint}"
    assert set(wide_sheets.TWIN_LABELS[look.name]) == set(taxonomy.LANGUAGE_COUNTRIES)


def cues_of_labelled_types() -> dict[str, str]:
    """A cue of five characters or more, in lower case -> an entity type with a sheet value that has it (taxonomy.EntityType.cues)."""
    return {cue.strip().casefold(): entity_type.id for entity_type in taxonomy.ENTITY_TYPES if entity_type.source != "annotator"
            for group in entity_type.cues for cue in group.split(",") if len(cue.strip()) >= 5}


def test_the_twin_of_a_long_access_code_names_no_file_of_a_person():
    """Lead decision 14 of gate G3. The twin was "record or batch number of 9 digits" with the hint "write it with a neutral word
    (record, batch, file)": in 2 of 2 live documents the writer made it the file of the person ("Mon dossier est le 661-271-726",
    "Your record 635.574.647"), a customer number without a label ("record ID" is a cue of customer_number). The kind names a batch,
    a lot or a form; the hint forbids the file, the record and the account of a person and the words "my" and "your"; and the kind
    is no longer drawn as the one look-alike of a document type by the words "record", "files", "ticket" or "claim"."""
    look = wide_sheets.LOOKALIKE[wide_sheets.NINE_DIGIT_NAME]
    kind = look.name.partition("(")[0]
    assert re.search(r"\b(batch|lot|form)\b", kind) and "9 digits" in kind and not re.search(r"\b(record|file|dossier|case|account)\b", kind), look.name
    assert "neutral word" not in look.hint and all(words in look.hint for words in ("batch", "lot", "form", "never as the file, the record", "'my' or 'your'", "routing"))
    # Item S10 of batch 5 (pilot 5: 3 of 51 twins read wrong, all in documents without goods or a form): the two forms of the failure
    assert "never as the number under which a request or a message is registered" in look.hint and "never after 'Ref.'" in look.hint
    assert wide_sheets._shown_name(look).endswith(look.hint) and look.name == wide_sheets.NINE_DIGIT_NAME  # the sheet of every twin shows the hint
    assert not re.search(r"record|files|ticket|claim", wide_sheets.LOOKALIKE_WORDS[look.name].pattern)
    assert taxonomy.TWINS["access_code_long"] == look.name
    assert "record id" in cues_of_labelled_types()  # why "record" is no neutral word


def test_no_neutral_name_of_a_number_is_a_cue_of_a_labelled_type():
    """The same risk as decision 14 in the other texts of the sheet builder: a number of the shape of a value of a person stands
    under a non-personal name (NEUTRAL_NAMES) and has no label. A name that is a cue of a labelled type gives the number that label
    by the rules: "inventory number" is a cue of the asset tag of a device (DEVICE_ID), so "inventory number of a device" was no
    neutral name (found in the check of every twin and look-alike text for decision 14). The same holds for the twin of a long
    access code."""
    cues = cues_of_labelled_types()
    names = [name for name, _ in wide_sheets.NEUTRAL_NAMES] + [wide_sheets.NINE_DIGIT_NAME.partition("(")[0]]
    hits = {name: [cue for cue in cues if re.search(rf"\b{re.escape(cue)}\b", name.casefold())] for name in names}
    assert not {name: found for name, found in hits.items() if found}, hits
    assert len(names) == 8 and cues["inventory number"] == "asset_tag"


@pytest.mark.parametrize("document_id, country, type_id", [
    ("it_helpdesk_code_message", "GB", "one_time_code"), ("it_helpdesk_code_message", "FR", "one_time_code"), ("it_helpdesk_access_ticket", "DE", "one_time_code"),
    ("retail_complaint_form", "IT", "customer_number"), ("retail_complaint_form", "GB", "customer_number"),  # a form: the value stands in a block on half of the sheets
])
def test_every_sheet_with_a_twin_type_holds_its_twin_without_a_label(monkeypatch, document_id, country, type_id):
    """taxonomy.TWINS (decision D40 N3): a sheet with a value of such a type also holds the look-alike that the table names, beyond the
    one look-alike of a sheet: in the text for a value that the writer writes, as a field of the same record for a value in the
    block. The long access code is a type of the makers of wave 2: here a one-time code or a customer number stands in for it."""
    monkeypatch.setattr(taxonomy, "TWINS", {type_id: wide_sheets.NINE_DIGIT_NAME})
    seen = Counter()
    for seed in range(40):
        draft = draft_of(document_id, country, seed)
        if not draft.add(type_id, draft.first_owner(type_id), again=True):
            continue
        draft.fill()
        draft.add_lookalikes()
        draft.add_twins()
        sheet = draft.sheet("s", frozenset())
        wide_write.check_sheet(sheet)
        codes = [value for value in sheet.values if value.entity_type == type_id and value.pieces]
        twins = [value for value in sheet.values if is_twin(value)]
        assert codes and twins and all(not value.pieces and value.required and NINE_DIGITS.fullmatch(value.text) for value in twins), seed
        assert {value.block for value in twins} == {value.block for value in codes}, (seed, [value.block for value in twins])
        for value in twins:
            assert value.name.startswith(wide_sheets.NINE_DIGIT_NAME + "; write it as the number of a batch, of a lot or of a blank form"), value.name
            if value.block:  # a field of the block, under its label in the label style of the sheet
                assert value.text in sheet.blocks[0].text and not any(piece for piece in sheet.blocks[0].pieces if value.text in sheet.blocks[0].text[piece.start:piece.end])
            seen["block" if value.block else "text"] += 1
        others = [value for value in sheet.values if not value.pieces and value.block is None and not is_twin(value)]
        assert len(others) <= 1, seed  # the one look-alike of the sheet stays
    assert seen["text"] >= 5 and (seen["block"] >= 5 or taxonomy.DOCUMENT[document_id].layout not in makers.FIELD_LAYOUTS), seen
    monkeypatch.setattr(taxonomy, "TWINS", {"type_of_a_later_wave": wide_sheets.NINE_DIGIT_NAME})
    draft = draft_of(document_id, country)  # a type that no maker serves yet is skipped by the draw
    draft.fill()
    draft.add_twins()
    assert not [value for value in draft.sheet("s", frozenset()).values if is_twin(value)]


def test_a_file_of_a_fixed_syntax_holds_no_twin_without_a_label(sheets, monkeypatch):
    """Lead decision at gate G2: the twin rule does not hold on a file of a fixed syntax. A machine message has no place for a number
    that its syntax does not name: its numbers without a label are the fields of the message (MESSAGE_NUMBERS). No document type of
    SYNTAX_FILES lists a type of taxonomy.TWINS today; with a later list change the sheet of such a file would get "a batch, lot or
    form number" that the writer must write into an MT103. Such a file has no writer variation either (0 of 139 sheets of 3,600),
    and the labelled neighbour of a booking reference is held only where the syntax has a tag for it."""
    assert set(registry_finance.XML_RECORDS) <= wide_sheets.SYNTAX_FILES
    assert not [document_id for document_id in wide_sheets.SYNTAX_FILES if set(taxonomy.DOCUMENT[document_id].entity_types) & set(taxonomy.TWINS)]
    files = [sheet for sheet in sheets if sheet.document_type in wide_sheets.SYNTAX_FILES]
    assert len(files) >= 100 and not [sheet.id for sheet in files if sheet.writer_variations or any(is_twin(value) for value in sheet.values)]
    monkeypatch.setattr(taxonomy, "TWINS", {"transaction_reference": wide_sheets.NINE_DIGIT_NAME})
    seen = Counter()
    for document_id, country in (("banking_swift_mt103", "DE"), ("banking_iso20022_file", "FR"), ("banking_mt940_statement", "GB"), ("banking_statement", "GB")):
        for seed in range(12):
            draft = draft_of(document_id, country, seed)
            if not draft.add("transaction_reference", draft.first_owner("transaction_reference"), again=True):
                continue
            draft.fill()
            draft.add_twins()
            twins = [item for item in draft.items if item.looks_like == "transaction_reference" and item.name.startswith(wide_sheets.NINE_DIGIT_NAME)]
            assert bool(twins) == (document_id not in wide_sheets.SYNTAX_FILES), (document_id, seed)
            seen[document_id] += 1
    assert min(seen.values()) >= 6 and len(seen) == 4, seen


def test_every_sheet_with_a_labelled_twin_type_holds_its_neighbour(sheets):
    """taxonomy.LABELLED_TWINS (proposals M06 and S08): a sheet with the number of a civil record also holds the file number of a
    court, a sheet with a booking reference an order or invoice number, so that only the cue tells the two apart. The neighbour need
    not stand in the list of the document type. Where no maker serves the named type in the country, or no value of it fits the
    document (wave 3 of round 5: the court file number of Italy has only the form of the courts of the European Union, which a
    registry office does not name), the type that stands in for it is held: the file number of an authority, of the same class
    (wide_sheets.TWIN_STAND_INS; gate G2: 20 of 26 sheets with the number of a civil record held no neighbour). Since wave 3 France
    and Mexico have a court file number, and a reservation dump has the remark line RMK for the invoice beside its booking reference.
    Not held: where no maker serves either, and in a file of a fixed syntax that has no tag for it."""
    held, missing = Counter(), Counter()
    for sheet in sheets:
        types = {value.entity_type for value in sheet.values if value.pieces}
        for type_id in taxonomy.LABELLED_TWINS:
            twins = set(wide_sheets.labelled_twins(type_id, sheet.country, sheet.lang))
            if type_id in types and twins:
                if sheet.document_type in wide_sheets.SYNTAX_FILES and not twins & types:
                    missing[type_id] += 1
                else:
                    assert twins & types, (sheet.id, sheet.document_type, type_id)
                    held[type_id, min(twins & types)] += 1
            elif type_id in types:
                missing[type_id, sheet.country] += 1
    assert held["flight_booking_reference", "order_invoice_ticket_number"] >= 10, (held, missing)
    civil = held["civil_registry_record_number", "authority_file_number"] + held["civil_registry_record_number", "court_case_number"]
    assert civil >= 2 and not [key for key in missing if key[0] == "civil_registry_record_number"], (held, missing)  # every civil record has its neighbour
    assert wide_sheets.TWIN_STAND_INS == {"court_case_number": "authority_file_number"}
    # Item M3 of batch 5 (pilot 5: 13 of 98 travel twin sheets had a ticket word in the cue of the neighbour; "Ticket-Nr." beside a
    # travel ticket reads as the travel reference, which is masked, and the span is REFERENCE_NUMBER): on a sheet with a travel type
    # of the table the order number is never in the format of a support ticket and no cue of it holds a word for one.
    travel = {type_id for type_id, twin in taxonomy.LABELLED_TWINS.items() if twin == "order_invoice_ticket_number"}
    assert travel == {"flight_booking_reference", "eticket_number", "travel_booking_reference", "rail_or_bus_ticket_number"}
    neighbours = [(sheet.id, sheet.document_type, value.format, value.cue) for sheet in sheets if travel & {value.entity_type for value in sheet.values if value.pieces}
                  for value in sheet.values if value.entity_type == "order_invoice_ticket_number" and value.pieces]
    ticket_word = re.compile(r"(?i)ticket|incidencia|vorgang|chamado")
    assert len(neighbours) >= 40 and {form for _, _, form, _ in neighbours} >= {"order", "invoice"}, len(neighbours)
    assert not [neighbour for neighbour in neighbours if neighbour[2] in ("ticket", "ITSM") or ticket_word.search(neighbour[3])]
    assert taxonomy.ENTITY["authority_file_number"].label_class == taxonomy.ENTITY["court_case_number"].label_class == "CASE_NUMBER"
    assert wide_sheets.labelled_twins("civil_registry_record_number", "DE", "de")[0] == "court_case_number"  # the named type goes first
    assert wide_sheets.labelled_twins("civil_registry_record_number", "FR", "fr")[0] == "court_case_number"  # France has a court file number since wave 3
    assert wide_sheets.labelled_twins("civil_registry_record_number", "IT", "it") == ("court_case_number", "authority_file_number")
    for seed in range(12):
        draft = draft_of("public_birth_certificate", "IT", seed)
        if draft.add("civil_registry_record_number", draft.first_owner("civil_registry_record_number"), again=True):
            draft.fill()
            assert "authority_file_number" in {value.type_id for value in draft.values}, seed
            held["stand-in"] += 1
    assert held["stand-in"] >= 6, held
    assert set(taxonomy.LABELLED_TWINS) == {"civil_registry_record_number", "flight_booking_reference", "eticket_number", "travel_booking_reference",
                                            "rail_or_bus_ticket_number"}
    assert "court_case_number" not in taxonomy.DOCUMENT["public_birth_certificate"].entity_types  # the twin goes before the list of the document type
    for seed in range(12):
        draft = draft_of("public_birth_certificate", "DE", seed)
        if draft.add("civil_registry_record_number", draft.first_owner("civil_registry_record_number"), again=True):
            draft.fill()
            types = {value.type_id for value in draft.values}
            assert "court_case_number" in types, seed
            held["unit"] += 1
    assert held["unit"] >= 6, held


def test_the_number_of_a_civil_record_is_a_rare_national_id():
    """Decision D34.3: the number of a civil record moved to NATIONAL_ID, which the legacy policy masks. It keeps a small share of
    its class: 5% (wide_sheets.RARE_TYPE_SHARE)."""
    assert wide_sheets.RARE_TYPE_SHARE["civil_registry_record_number"] == 0.05 and "NATIONAL_ID" in wide_sheets.RARE_TYPE_CLASSES
    other = next(type_id for type_id in wide_sheets.served_types("de") if taxonomy.ENTITY[type_id].label_class == "NATIONAL_ID" and type_id != "civil_registry_record_number")
    assert wide_sheets.Quota.of("de", 100, {other: 500, "civil_registry_record_number": 30}).over_share("civil_registry_record_number")  # 31 of 531 is over 5%
    assert not wide_sheets.Quota.of("de", 100, {other: 500, "civil_registry_record_number": 20}).over_share("civil_registry_record_number")


def numbers_in_place(sheet: WideSheet) -> list:
    return [value for value in sheet.values if value.pieces and value.pieces[0].label_class in wide_sheets.IN_PLACE_CLASSES and not value.cue and value.block is None]


def test_a_document_number_stands_in_the_place_of_its_name_on_its_share_of_the_plan():
    """Decision D40 N2: "send a copy of your L8065620". A sheet of running text with 1 to 3 written document numbers takes the writer
    variation value_in_place_of_its_name while the plan is under 4% (the quota code, on a made-up plan): its numbers get no cue. Such
    a sheet gets the hard negative while fewer than half of these sheets have one. A layout of fields or cells never takes it."""
    assert taxonomy.VARIATION[wide_sheets.IN_PLACE_VARIATION].stage == "writer" and wide_sheets.IN_PLACE_SHARE == 0.04
    assert wide_sheets.IN_PLACE_CLASSES == {"PAYMENT_CARD", "PASSPORT_NUMBER", "DRIVING_LICENCE_NUMBER", "NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER"}
    taken = Counter()
    for seed in range(60):
        for planned, wanted in ((39, True), (40, False)):  # 999 sheets so far: the next one is the 40th of 1,000 or not
            draft = draft_of("travel_agent_chat", "GB", seed)
            draft.quota.sheets["chat"], draft.quota.variations[wide_sheets.IN_PLACE_VARIATION] = 999, planned
            draft.quota.negatives = has_half = 20 * (seed % 2)  # 20 of the 39 sheets so far hold the hard negative, or none
            assert draft.quota.wants((wide_sheets.IN_PLACE_VARIATION,), wide_sheets.IN_PLACE_SHARE) == wanted
            if not draft.add("passport_gb", draft.first_owner("passport_gb"), again=True):
                continue
            draft.fill()
            can_carry = bool(draft.in_place_values())
            negative = draft.place_numbers()
            sheet = draft.sheet("s", frozenset())
            wide_write.check_sheet(sheet)
            if wanted and can_carry:
                assert sheet.writer_variations == [wide_sheets.IN_PLACE_VARIATION], seed
                assert 1 <= len(numbers_in_place(sheet)) <= wide_sheets.IN_PLACE_VALUES and len(numbers_in_place(sheet)) == len(draft.in_place), seed
                assert all(value.text == value.text[value.pieces[0].start:value.pieces[0].end] for value in numbers_in_place(sheet))
                same_shape = [value for value in sheet.values if "it has the shape of another value" in value.name]
                assert negative == bool(same_shape) and all(not value.pieces and value.required for value in same_shape), seed
                assert all(taxonomy.ENTITY[value.entity_type].evidence == "cue" for value in same_shape)
                assert not (has_half and same_shape) and draft.quota.negatives - has_half == (bool(same_shape) or not has_half and "REFERENCE_NUMBER" in classes_of(sheet))
                taken["sheets"] += 1
                taken["open"] += not has_half
                taken["negative"] += draft.quota.negatives - has_half
            else:
                assert wide_sheets.IN_PLACE_VARIATION not in sheet.writer_variations and not draft.in_place and not negative, seed
                taken["kept"] += bool(can_carry)
    assert taken["sheets"] >= 25 and taken["kept"] >= 25 and taken["negative"] >= 0.6 * taken["open"] >= 6, taken
    form = draft_of("travel_lost_baggage_report", "GB")
    form.fill()
    assert not form.in_place_values()  # no layout of running text
    assert wide_sheets._in_place_types("crypto_aml_case_note", "GB", "en") and not wide_sheets._in_place_types("devops_ci_log", "GB", "en")
    # A free-shape number of another country keeps its cue (decision D43; review of build round 5: 52 of 527 values in the place of
    # their name were generic, and the same shape under another name on the same sheet had no label). The type list of every
    # document type leaves them out, and a sheet that holds one beside a national number puts only the national number in place.
    keeps = wide_sheets.KEEPS_ITS_CUE
    assert {"tax_id_other_country", "social_security_number_other_country", "passport_other_country", "identity_document_number_foreign",
            "driving_licence_other_country", "driving_licence_es", "driving_licence_co"} <= keeps
    assert {type_id for type_id, reason in taxonomy.SHAPE_ONLY_TYPES.items() if "D43" in reason and taxonomy.ENTITY[type_id].label_class in wide_sheets.IN_PLACE_CLASSES} <= keeps
    listed = {type_id for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries for document in taxonomy.document_types_for(country)
              for type_id in wide_sheets._in_place_types(document.id, country, lang)}
    assert len(listed) >= 40 and not listed & keeps and {taxonomy.ENTITY[type_id].label_class for type_id in listed} == wide_sheets.IN_PLACE_CLASSES
    mixed = 0
    for seed in range(40):
        draft = draft_of("travel_agent_chat", "GB", seed)
        draft.quota.sheets["chat"] = 999
        if draft.add("passport_gb", draft.first_owner("passport_gb"), again=True):
            text = "KX0492817735"
            draft._commit("tax_id_other_country", 0, makers.Made(text, 0, len(text), "letters and digits, 10 to 12", cue="tax number"))
            if any(value.type_id == "passport_gb" for value in draft.in_place_values()):
                assert not [value.type_id for value in draft.in_place_values() if value.type_id in keeps], seed
                draft.place_numbers()
                cues = {value.entity_type: value.cue for value in draft.sheet("s", frozenset()).values if value.pieces}
                assert cues["passport_gb"] == "" and cues["tax_id_other_country"], seed
                mixed += 1
    assert mixed >= 10, mixed


def test_a_card_number_keeps_its_name_on_a_document_about_the_card(sheets):
    """Lead decision 15 of gate G3. Live smoke: a card payment by phone was rejected by the check of decision D40 N2 ("Je vous écoute
    pour la carte." stands before the card number): a document whose topic is the card says the word "card" near the number, so
    the number cannot stand in the place of its name there. A document type that always holds a card number or that a card number
    defines (taxonomy.MUST_HOLD, CORE_TYPES) is about the card: its sheets do not take the variation (the writer side takes every
    written number of these classes without a cue as one in the place of its name, and a card number has no cue in a sentence).
    Before: 12 of 21 sheets of the two document types in 3,600 sheets, and 48 of 48 drafts under the share."""
    about = {document.id for document in taxonomy.DOCUMENT_TYPES if wide_sheets._is_about_a_card(document.id)}
    assert about == {"payments_card_by_phone", "payments_card_support_chat", "payments_leaking_log"}
    for document_id, country in (("payments_card_by_phone", "GB"), ("payments_card_by_phone", "FR"), ("payments_card_support_chat", "DE"), ("payments_card_support_chat", "IT")):
        assert "payment_card_number" in wide_sheets._sheet_types(document_id, country, LANGUAGE[country])
        assert not wide_sheets._in_place_types(document_id, country, LANGUAGE[country])
        held = 0
        for seed in range(12):
            draft = draft_of(document_id, country, seed)
            draft.quota.sheets["chat"] = 999  # the plan is under the share of the variation
            if not draft.add("payment_card_number", draft.first_owner("payment_card_number"), again=True):
                continue
            draft.fill()
            draft.place_numbers()
            sheet = draft.sheet("s", frozenset())
            wide_write.check_sheet(sheet)
            cards = [value for value in sheet.values if value.pieces and value.pieces[0].label_class == "PAYMENT_CARD" and value.block is None]
            assert cards and not draft.in_place and wide_sheets.IN_PLACE_VARIATION not in sheet.writer_variations, (document_id, seed)
            held += 1
        assert held >= 8, (document_id, held)
    # a document about something else still takes the card number in the place of its name
    assert "payment_card_number" in wide_sheets._in_place_types("support_ticket", "GB", "en") and not wide_sheets._is_about_a_card("support_ticket")
    in_place = [sheet for sheet in sheets if wide_sheets.IN_PLACE_VARIATION in sheet.writer_variations]
    cards_in_place = Counter(sheet.document_type for sheet in in_place for value in numbers_in_place(sheet) if value.pieces[0].label_class == "PAYMENT_CARD")
    assert not about & {sheet.document_type for sheet in in_place} and sum(cards_in_place.values()) >= 10, cards_in_place


def test_no_value_of_a_document_with_sql_literals_holds_an_apostrophe():
    """Lead decision 15 of gate G3. Live smoke: the name "Italo D'Agostino" stood in the literals of an SQL query; the writer doubled
    the apostrophe ('Italo D''Agostino'), which is right SQL and no exact copy of the value, so the document was rejected. A sheet
    of a document type whose values stand in SQL literals (the query and the two dumps of INSERT statements) holds no person, no
    value and no look-alike with an apostrophe."""
    assert wide_sheets.SQL_LITERAL_DOCUMENTS == {"software_sql_query_with_literals", "retail_sql_dump", "devops_database_dump"}
    pools = train_sheets.load_pools()
    assert all(any("'" in surname for surname in pools[country]["surname"]) for country in ("IE", "IT"))  # the rule has a case in these countries
    sheets_seen = 0
    for document_id in sorted(wide_sheets.SQL_LITERAL_DOCUMENTS):
        for country in ("IE", "IT", "FR"):
            for seed in range(40):
                draft = draft_of(document_id, country, seed)
                draft.fill()
                if not draft.complete():
                    continue
                draft.add_lookalikes()
                draft.add_twins()
                sheet = draft.sheet("s", frozenset())
                with_apostrophe = [value.text for value in sheet.values if "'" in value.text] + [person.family for person in sheet.persons if "'" in person.given + person.family]
                assert not with_apostrophe, (document_id, country, seed, with_apostrophe)
                sheets_seen += 1
    assert sheets_seen >= 150, sheets_seen
    other = [draft_of("software_stack_trace", "IE", seed) for seed in range(60)]  # every other document type keeps such names
    assert any("'" in person.family for draft in other for person in draft.people)


def test_a_bare_value_stands_on_a_chat_and_a_prompt_too_and_the_plan_steers_its_share():
    """Decision D40 N1: a number that its shape shows, alone on a line. The writer variation no_cue_bare_value fits a short text with 1
    or 2 values (as before) and now a chat and a prompt with 1 to 3 values of which one is such a number. It and table_without_header
    are given while the plan is under 1% (before: on half of the sheets that could carry one): the table on a half of the share at
    most, the bare value while the two together are under the share. Only a sheet that the sampler built around such a number shows
    the bare value; no class of numbers gets more than a half of these sheets; such a sheet holds what its document type always holds."""
    assert wide_sheets.BARE_VALUES == {"short_text": 2, "chat": 3, "prompt": 3} and wide_sheets.BARE_SHARE == 0.01
    assert "PAYMENT_CARD" in wide_sheets.BARE_NUMBER_CLASSES and "PERSON_NAME" not in wide_sheets.BARE_NUMBER_CLASSES
    given, pools = Counter(), train_sheets.load_pools()["GB"]
    for document_id in ("payments_card_support_chat", "family_note_to_self", "assistant_translation_request"):
        document = taxonomy.DOCUMENT[document_id]
        target = wide_sheets._bare_types(document_id, "GB", "en")[0]
        assert taxonomy.ENTITY[target].evidence == "shape" and taxonomy.ENTITY[target].label_class in wide_sheets.BARE_NUMBER_CLASSES
        for seed in range(40):
            for planned, wanted in ((6, True), (7, False)):  # 999 sheets so far, 3 of them with a table without a header: the two together have the 1% or not
                quota = wide_sheets.Quota.of("en", 100, {})
                quota.sheets[document.layout], quota.variations["no_cue_bare_value"], quota.variations["table_without_header"] = 999, planned, 3
                assert quota.wants(wide_sheets.BARE_VARIATIONS, wide_sheets.BARE_SHARE) == wanted and quota.wants(("table_without_header",), wide_sheets.BARE_SHARE / 2)
                draft = wide_sheets._Draft(random.Random(seed), quota, "GB", document, "named", pools, wide_sheets.ADULT, bare=True)
                if not draft.add(target, draft.first_owner(target)):
                    continue
                draft.fill()
                if not draft.complete():  # a value brought a second one: more values than a sheet with a bare value holds
                    given["dropped"] += 1
                    continue
                sheet = draft.sheet("s", frozenset())
                wide_write.check_sheet(sheet)
                labelled = [value for value in sheet.values if value.pieces]
                assert 1 <= len(labelled) <= wide_sheets.BARE_VALUES[document.layout], (document_id, seed)
                assert len(sheet.persons) <= 2  # the main person, and the person of a further role when a value belongs to that role
                assert all(taxonomy.ENTITY[piece.entity_type].evidence == "shape" for value in labelled for piece in value.pieces), (document_id, seed)
                assert all(not value.cue for value in labelled) and len(sheet.values) == len(labelled)  # no cue, and no look-alike beside the bare value
                # (a prompt with three written values can show the number in a table without a header instead: that variation is under its half)
                assert len(sheet.writer_variations) == 1 and set(sheet.writer_variations) <= set(wide_sheets.BARE_VARIATIONS) if wanted else "no_cue_bare_value" not in sheet.writer_variations
                given["bare value"] += "no_cue_bare_value" in sheet.writer_variations
                given[document.layout, wanted] += 1
    assert all(given[layout, wanted] >= 25 for layout in ("chat", "short_text", "prompt") for wanted in (True, False)) and given["dropped"] <= 30, given
    assert given["bare value"] >= 60, given
    names_only = wide_sheets._Draft(random.Random(1), wide_sheets.Quota.of("en", 100, {}), "GB", taxonomy.DOCUMENT["payments_card_support_chat"], "named", pools,
                                    wide_sheets.ADULT, bare=True)  # a chat with a name alone holds no bare number
    names_only.quota.sheets["chat"] = 999
    names_only.types = ["person_full_name"]
    assert names_only.add("person_full_name", 0, again=True) and "no_cue_bare_value" not in names_only.sheet("s", frozenset()).writer_variations
    by_chance = draft_of("payments_card_support_chat", "GB")  # a chat that holds a card number by chance does not show the bare value: the plan steers its class
    by_chance.quota.sheets["chat"] = 999
    assert by_chance.add("payment_card_number", 0, again=True) and "no_cue_bare_value" not in by_chance.sheet("s", frozenset()).writer_variations
    # a sheet with a bare value holds what its document type always holds (taxonomy.MUST_HOLD), when its shape shows it: gate G2 found
    # a booking chat without its date and a support chat without its time stamp (2 sheets of 3,600)
    for document_id, always in (("travel_agent_chat", "date_event"), ("support_live_chat", "datetime_timestamp")):
        assert always in taxonomy.MUST_HOLD[document_id] and taxonomy.ENTITY[always].evidence == "shape"
        target, held = wide_sheets._bare_types(document_id, "GB", "en")[0], 0
        for seed in range(30):
            draft = wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of("en", 100, {}), "GB", taxonomy.DOCUMENT[document_id], "named", pools, wide_sheets.ADULT, bare=True)
            if draft.add(target, draft.first_owner(target)):
                draft.fill()
                if draft.complete():
                    assert always in {value.type_id for value in draft.values}, (document_id, seed)
                    held += 1
        assert held >= 10, (document_id, held)
    # and a document type that always holds a value that no shape shows gives no sheet with a bare value
    for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        for country in countries:
            for document in taxonomy.document_types_for(country):
                if document.layout in wide_sheets.BARE_VALUES and wide_sheets._bare_types(document.id, country, lang):
                    always = set(taxonomy.MUST_HOLD.get(document.id, ())) & set(wide_sheets._sheet_types(document.id, country, lang))
                    assert all(taxonomy.ENTITY[type_id].evidence == "shape" for type_id in always), (document.id, country)
    by_cue = next(type_id for type_id in wide_sheets._sheet_types("payments_card_support_chat", "GB", "en") if taxonomy.ENTITY[type_id].evidence == "cue")
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(taxonomy.MUST_HOLD, "payments_card_support_chat", (by_cue,))
        wide_sheets._bare_types.cache_clear()
        assert not wide_sheets._bare_types("payments_card_support_chat", "GB", "en")
    wide_sheets._bare_types.cache_clear()
    assert wide_sheets._bare_types("payments_card_support_chat", "GB", "en")
    # the plan builds such a sheet while it is under the share: the targets of the next sheet are bare numbers of a short text, a chat or a prompt
    # (a made-up plan of 1,150 sheets: every layout has its floor and its masked share, the floor types and the numbers in the place
    # of their name have their sheets)
    quota = wide_sheets.Quota.of("en", 100, {})
    quota.sheets.update(dict.fromkeys(taxonomy.LAYOUTS, 50))
    quota.masked.update(dict.fromkeys(taxonomy.LAYOUTS, 35))  # each layout is under its share of sheets with a masked value: the next sheet is "named"
    quota.used.update(dict.fromkeys(quota.document_floors, 20))
    quota.variations[wide_sheets.IN_PLACE_VARIATION] = 60
    def first_target(seed: int) -> tuple:
        return next(wide_sheets._targets(random.Random(seed), quota, "GB"))

    def is_steered(seed: int) -> bool:
        """True if the sheet of this seed would else take the most open entity type: the draw of _targets is over the shares of the
        two draws that take the document type first (the first number of the generator picks the plain kind)."""
        rng = random.Random(seed)
        rng.random()
        return rng.random() >= wide_sheets.WAITING_SHARE + wide_sheets.DOCUMENT_FIRST_SHARE

    seeds = [seed for seed in range(40) if is_steered(seed)]
    assert 20 <= len(seeds) <= 34  # about 68% of the sheets
    for seed in seeds[:8]:
        type_id, document, kind, bare, _ = first_target(seed)
        assert bare and kind == "named" and document.layout in wide_sheets.BARE_VALUES and type_id in wide_sheets._bare_types(document.id, "GB", "en"), seed
    # a sheet that draws its document type first (the forms that wait for a plain sheet, the little used document types) is never
    # steered: while the plan lacked bare sheets, these draws got no sheet, and the forms fell from 22% to 17% of a plan
    for seed in [seed for seed in range(40) if not is_steered(seed)][:6]:
        assert not any(bare for _, _, _, bare, _ in wide_sheets._targets(random.Random(seed), quota, "GB")), seed
    # an identity number of a state goes first (items N1 of gate G2; step before gate G4), then the class that the bare sheets of
    # the plan hold least, and no class gets more than a half of them
    in_country = {taxonomy.ENTITY[other].label_class for listed in taxonomy.document_types_for("GB") if listed.layout in wide_sheets.BARE_VALUES
                  for other in wide_sheets._bare_types(listed.id, "GB", "en")}
    assert in_country == {"PAYMENT_CARD", "BANK_ACCOUNT", "SOCIAL_SECURITY_NUMBER"}
    quota.bare_numbers.update({"BANK_ACCOUNT": 3, "SOCIAL_SECURITY_NUMBER": 6})  # the identity number has more than a half of the 9 bare sheets
    for seed in seeds[:5]:
        type_id, _, _, bare, _ = first_target(seed)
        assert bare and taxonomy.ENTITY[type_id].label_class == "PAYMENT_CARD", seed
    # where the document types of the other classes are at their cap, the card number is the one class of the country: it gets a
    # bare sheet only while it has a half of them or less
    for listed in taxonomy.document_types_for("GB"):
        if listed.layout in wide_sheets.BARE_VALUES and {taxonomy.ENTITY[other].label_class for other in wide_sheets._bare_types(listed.id, "GB", "en")} - {"PAYMENT_CARD"}:
            quota.used[listed.id] = quota.cap_of(listed.id)
    assert wide_sheets.BARE_CLASS_SHARE == 0.5
    for cards, built in ((3, True), (5, False)):  # 4 of 10 is under a half; 6 of 10 is not
        quota.bare_numbers = Counter({"PAYMENT_CARD": cards, "BANK_ACCOUNT": 9 - cards})
        targets = [(type_id, bare) for type_id, _, _, bare, _ in wide_sheets._targets(random.Random(seeds[0]), quota, "GB")]
        assert any(bare for _, bare in targets) == built and all(taxonomy.ENTITY[type_id].label_class == "PAYMENT_CARD" for type_id, bare in targets if bare), cards
    quota.bare_numbers.clear()
    quota.variations["no_cue_bare_value"] = 12  # the two bare variations together have their share (1% of 1,151 sheets)
    assert not any(bare for _, _, _, bare, _ in wide_sheets._targets(random.Random(seeds[0]), quota, "GB"))


@pytest.mark.parametrize("document_id, country, least, most", [("banking_swift_mt103", "GB", 3, 8), ("banking_swift_mt103", "DE", 3, 8),
                                                               ("banking_mt940_statement", "GB", 3, 8), ("banking_mt940_statement", "FR", 3, 8),
                                                               ("banking_iso20022_file", "FR", 1, 1), ("company_edi_order_message", "IT", 2, 5)])
def test_a_bank_or_trade_message_holds_its_plain_numbers(document_id, country, least, most):
    """Decisions D40 B2 and B4: the statement number, the sequence numbers and the control totals of a message have no label. The sheet
    of a banking file of a fixed syntax holds 3 to 8 of them, of an EDIFACT order 2 to 5: the writer writes the message from the tag
    cues of the labelled values and from these numbers. None reads as a date of a message (6 or 8 digits) or passes the card check.
    Each number is a field of that message type (review of build round 5: 25 of 35 MT103 sheets held the statement number of tag :28C:
    and 74 of 112 MT940 sheets a release code in the form of EDIFACT), so a sheet holds as many as its message type has: 3 to 5. An ISO
    20022 file holds 2 (the control sum, and the number of transactions as the count of the records of its block:
    wide_sheets.RECORD_COUNTS): its message id and batch id have a label since wave 3 (lead decision B12;
    test_the_message_id_and_the_batch_id_of_a_payment_file_have_a_label).
    Item M1 of batch 5 (pilot 5: MT103 1 of 22 and MT940 3 of 24 accepted; 39 of 42 rejects came from the plain number "session
    number and sequence number of the basic header", which asked for block 1 and gave no bank code for it): no plain number names
    the basic header. The sheet of an MT103 and of an MT940 gives the line of blocks 1 and 2 whole, as its first value: a labelled
    value under the tag "{1:" with the bank code of the sender and of the receiver as its two pieces, BANK_ROUTING_CODE."""
    assert wide_sheets.MESSAGE_NUMBER_COUNTS[document_id] == (least, most)
    own = {name + wide_sheets.MESSAGE_NUMBER_NOTE for name, _, _ in wide_sheets.MESSAGE_NUMBERS[document_id]}
    if document_id in wide_sheets.RECORD_COUNTS:
        own.add(wide_sheets.RECORD_COUNTS[document_id][0] + wide_sheets.MESSAGE_NUMBER_NOTE)
        least, most = least + 1, most + 1
    counts, names = Counter(), set()
    for seed in range(30):
        draft = draft_of(document_id, country, seed)
        draft.fill()
        if not draft.complete():
            continue
        draft.add_lookalikes()
        draft.add_message_numbers()
        draft.add_swift_header()
        sheet = draft.sheet("s", frozenset())
        wide_write.check_sheet(sheet)
        headers = [value for value in sheet.values if value.format == registry_finance.SWIFT_HEADER_FORMAT or value.cue == "{1:"]
        assert not [value.name for value in sheet.values if "basic header" in value.name or "block 1" in value.name], seed
        if document_id in ("banking_swift_mt103", "banking_mt940_statement"):
            header = sheet.values[0]
            assert headers == [header] and (header.entity_type, header.name, header.cue) == ("bic_swift", "BIC / SWIFT code", "{1:"), seed
            message = "103" if document_id == "banking_swift_mt103" else "940"
            assert re.fullmatch(rf"\{{1:F01[A-Z]{{6}}[A-Z0-9]{{2}}[A-Z]XXX\d{{10}}\}}\{{2:I{message}[A-Z]{{6}}[A-Z0-9]{{2}}XXXXN\}}", header.text) and len(header.text) == 50, header.text
            assert [(piece.start, piece.end, piece.label_class, piece.entity_type) for piece in header.pieces] == [
                (6, 14, "BANK_ROUTING_CODE", "bic_swift"), (36, 44, "BANK_ROUTING_CODE", "bic_swift")]
            assert header.match == "every_occurrence" and header.block is None and not header.insert and header.person is None and header.required
            sender, receiver = header.text[6:14], header.text[36:44]
            # two codes, and each a value of its own: no other string of the sheet holds one (a code of 11 characters with the same start)
            assert sender != receiver and not [value.text for value in sheet.values[1:] if sender in value.text.upper() or receiver in value.text.upper()], seed
        else:
            assert not headers, seed
        numbers = [value for value in sheet.values if is_message_number(value, sheet)]
        assert least <= len(numbers) <= most and len({value.text for value in numbers}) == len(numbers), (seed, len(numbers))
        assert all(value.required and value.block is None and not value.pieces for value in numbers)
        assert not [value.text for value in numbers if re.fullmatch(r"\d{6}|\d{8}", value.text) or wide_annotate.CODE_DATE.fullmatch(value.text)
                    or wide_sheets.DATE_SHAPE.fullmatch(value.text) or wide_sheets.passes_card_check(value.text)]
        counts[len(numbers)] += 1
        names |= {value.name for value in numbers}
        # no look-alike beside the plain numbers, and no writer variation: a machine writes the message
        assert len(numbers) == sum(1 for value in sheet.values if not value.pieces) and not sheet.writer_variations, seed
    assert sum(counts.values()) >= 10 and names == own and least <= len(own) <= most, (counts, names)
    assert "travel_pnr_dump" not in wide_sheets.MESSAGE_NUMBER_COUNTS and not is_message_number(numbers[0], replace(sheet, document_type="travel_pnr_dump"))


def test_the_header_line_of_a_swift_message_is_made_again_a_few_times_only(monkeypatch):
    """Review of batch 5, item M1: add_swift_header made the line again while one of its two codes stood inside a string of the
    sheet, without a limit: a maker that gives one bank code only (a country with one code) would hang the build and raise
    nothing. The line is made KIND_TRIES times at most, like every other value that is made again; then the build stops with an
    error that names the document type. A sheet without such a string still takes the first line."""
    draft = draft_of("banking_swift_mt103", "GB", 0)
    context = wide_sheets.Context(draft.lang, draft.country, draft.layout, draft.people[0], draft.pools, draft.today, document_type=draft.document.id)
    fixed = registry_finance.swift_header(random.Random(7), context)
    calls = []

    def one_code_only(rng, context):
        calls.append(context.document_type)
        assert len(calls) <= wide_sheets.KIND_TRIES, "the header line is made again without a limit"
        return fixed

    monkeypatch.setattr(registry_finance, "swift_header", one_code_only)
    draft.add_swift_header()  # no string of the sheet holds a code of the line: the first line is taken
    assert len(calls) == 1 and draft.values[0].made is fixed
    again = draft_of("banking_swift_mt103", "GB", 0)
    again.taken[fixed.text[fixed.parts[0].start:fixed.parts[0].end].casefold() + "xxx"] = "BANK_ROUTING_CODE"  # the code of 11 characters of the same bank
    calls.clear()
    with pytest.raises(RuntimeError, match=rf"banking_swift_mt103: no header line of {wide_sheets.KIND_TRIES} has two bank codes of its own"):
        again.add_swift_header()
    assert len(calls) == wide_sheets.KIND_TRIES and not again.values


def test_the_plain_numbers_of_a_message_are_fields_of_its_message_type():
    """Review of build round 5: the plain numbers went by the first word of the syntax, so a customer transfer (MT103) held the
    statement number (tag :28C:) and the entry reference (tag :61:) of a statement, and every syntax held a check sum, a batch
    number and a release code that it has no field for. The table now goes by document type."""
    numbers = {document_id: {name for name, _, _ in rows} for document_id, rows in wide_sheets.MESSAGE_NUMBERS.items()}
    assert set(numbers) == set(wide_sheets.MESSAGE_NUMBER_COUNTS) == {"banking_swift_mt103", "banking_mt940_statement", "banking_bai2_file", "banking_iso20022_file",
                                                                    "company_edi_order_message", "retail_article_master_file"}
    assert all("article" in name for name in numbers["retail_article_master_file"]) and len(numbers["retail_article_master_file"]) == 6
    assert not [name for name in numbers["banking_swift_mt103"] if ":28C:" in name or ":61:" in name]
    assert any(":28C:" in name for name in numbers["banking_mt940_statement"]) and any(":61:" in name for name in numbers["banking_mt940_statement"])
    # Item M2 of batch 5 (pilot 5: 8 of 24 MT940 texts invented a second "//" reference): the sheet gives one bank reference, and
    # its name says that only one :61: line takes it
    assert [name for name in numbers["banking_mt940_statement"] if "//" in name] == ["bank reference of one entry (the code after // on one :61: line only)"]
    assert not [name for document_id, names in numbers.items() for name in names if "//" in name and document_id != "banking_mt940_statement"]
    assert all("record" in name for name in numbers["banking_bai2_file"]) and all("segment" in name for name in numbers["company_edi_order_message"])
    assert not [name for names in numbers.values() for name in names if "batch or of the run" in name or "release code" in name or "check sum of the file" in name]
    assert numbers["banking_swift_mt103"] & numbers["banking_mt940_statement"] and not numbers["banking_swift_mt103"] & numbers["banking_bai2_file"]
    rng = random.Random(7)
    for document_id, rows in wide_sheets.MESSAGE_NUMBERS.items():
        for name, looks_like, make in rows:
            texts = [make(rng, "en") for _ in range(400)]
            assert looks_like in taxonomy.ENTITY and len(set(texts)) >= 100, name
            # (two patterns of 14 and 15 digits passed the card check on 4 of 13 sheets of the review)
            assert not [text for text in texts if wide_sheets.passes_card_check(text) or re.fullmatch(r"\d{6}|\d{8}", text) or wide_sheets.DATE_SHAPE.fullmatch(text)
                        or wide_annotate.CODE_DATE.fullmatch(text)], name
            assert not [text for text in texts if re.fullmatch(r"[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}(?:[A-Z0-9]{3})?", text)], name  # no value has the shape of a BIC


def test_the_exports_of_payments_and_crypto_hold_plain_number_columns():
    """Decision D40 N4: a transaction hash, a block number, a sequence number and an amount without its currency have no label. They are
    columns of PLAIN_COLUMNS of the crypto tax report and of the two payment exports: code fills them, they are no values of the sheet."""
    rng = random.Random(3)
    for document_id, labels in (("crypto_tax_report", {"Tx hash", "Block", "Seq. no.", "Amount"}), ("payments_subscription_export", {"Seq. no.", "Amount"}),
                                ("payments_settlement_report", {"Seq. no.", "Amount"})):
        columns = {column.labels["en"]: column for column in wide_sheets.PLAIN_COLUMNS if document_id in column.where}
        assert labels <= set(columns), (document_id, sorted(columns))
        sequence = columns["Seq. no."].values(rng, "en", "GB", 6)
        assert all(re.fullmatch(r"\d{6}", cell) for cell in sequence) and [int(cell) - int(sequence[0]) for cell in sequence] == list(range(6))
        assert all(re.fullmatch(r"\d+\.\d\d", cell) for cell in columns["Amount"].values(rng, "de", "DE", 6))  # no currency sign and no code
    assert all(re.fullmatch(r"0x[0-9a-f]{64}", cell) for cell in columns_of_document("crypto_tax_report")["Tx hash"].values(rng, "en", "US", 5))
    seen = Counter()
    for seed in range(40):
        draft = draft_of("payments_settlement_report", "GB", seed)
        draft.fill()
        seen.update(column.labels["en"] for column, _, _ in draft.plain)
    assert seen["Seq. no."] >= 5 and seen["Amount"] >= 5, seen


def columns_of_document(document_id: str) -> dict:
    return {column.labels["en"]: column for column in wide_sheets.PLAIN_COLUMNS if document_id in column.where}


def test_the_sequence_numbers_of_an_export_are_a_short_running_counter():
    """Item S2 of batch 5 (pilot 5: 19 of 47 sheets with the column "Seq. no." were rejected through the reviewer, and 28 accepted
    documents held 145 such cells without a label): the cell had 12 digits from a random start and stood beside a labelled reference
    column, so it read as a reference. It is a counter of the file: 6 digits with leading zeros, a low start (000001 to 004000),
    each cell one more than the cell before it, also in the block, whose rows stand in the order of time."""
    rng = random.Random(5)
    starts = set()
    for rows in (1, 6, 40):
        for _ in range(200):
            cells = wide_sheets._sequence_numbers(rng, "en", "GB", rows)
            assert all(re.fullmatch(r"\d{6}", cell) for cell in cells) and 1 <= int(cells[0]) <= 4000, cells
            assert [int(cell) for cell in cells] == list(range(int(cells[0]), int(cells[0]) + rows)), cells
            starts.add(cells[0])
    assert len(starts) >= 400  # the start is drawn: no two files of a set need the same counter
    blocks, sorted_blocks = 0, 0
    for document_id in ("payments_settlement_report", "payments_subscription_export", "crypto_tax_report"):
        for seed in range(40):
            draft = draft_of(document_id, "GB", seed)
            draft.fill()
            if not draft.complete() or not any(column.labels["en"] == "Seq. no." for column, _, _ in draft.plain):
                continue
            drawn = next(cells for column, _, cells in draft.plain if column.labels["en"] == "Seq. no.")
            block = draft.sheet("s", frozenset()).blocks[0]
            written = [block.text[cell.start:cell.end] for cell in block.plain if cell.column == "Seq. no."]
            assert len(written) >= 2 and written == drawn, (document_id, seed, written)  # one after the other, from the first record to the last
            blocks += 1
            sorted_blocks += draft._in_time_order(draft._block_rows(), [value for value in draft.values if draft._in_block(value)]) != draft._block_rows()
    assert blocks >= 15 and sorted_blocks >= 3, (blocks, sorted_blocks)  # also in a block whose rows the sheet put in the order of time


def test_an_email_address_in_words_shows_its_sheet_variation():
    """Decision D40 P2: an e-mail address that is said in words ("tessa.morgan at example dot org") is one EMAIL span. The makers of
    wave 2 give it as a format of the e-mail types; a sheet with such a value shows the sheet variation spelled_out_email, which the
    sampler could not ask for before."""
    assert "spelled_out_email" not in wide_sheets.NOT_HONOURED and taxonomy.VARIATION["spelled_out_email"].stage == "sheet"
    shown = {}
    for said in (True, False):
        draft = draft_of("support_call_transcript", "GB")
        text = "tessa.morgan at example dot org" if said else "tessa.morgan@example.org"
        draft._commit("email_address_personal", 0, makers.Made(text, 0, len(text), wide_sheets.EMAIL_IN_WORDS if said else "plain address"))
        shown[said] = draft.sheet("s", frozenset()).sheet_variations
    assert "spelled_out_email" in shown[True] and "spelled_out_email" not in shown[False]


def test_a_file_of_engineers_rarely_writes_its_labels_in_words_of_the_country():
    """The lead's answer A6 of build round 5 (D18): in a country that does not speak English a file of engineers writes its labels in
    words, which are form labels of the country, on 8% of the sheets (38% before); the other sheets have English keys. A document
    in English and a file of another domain keep their label styles."""
    def words_share(document_id: str, country: str) -> float:
        return sum(draft_of(document_id, country, seed).label_style == "words" for seed in range(400)) / 400

    assert 0.04 <= words_share("devops_service_config", "FR") <= 0.12 and 0.04 <= words_share("security_siem_alert", "DE") <= 0.12
    logs = [document.id for document in taxonomy.DOCUMENT_TYPES if document.layout == "log" and document.id not in wide_sheets.SYNTAX_FILES][:2]
    assert all(0.04 <= words_share(document_id, "IT") <= 0.12 and 0.5 <= words_share(document_id, "GB") <= 0.7 for document_id in logs), logs
    assert 0.1 <= words_share("devops_service_config", "GB") <= 0.2 and 0.1 <= words_share("insurance_quote_request", "FR") <= 0.2
    for seed in range(60):  # the labels of such a sheet are of one language: no English key of the label lists beside labels in words
        draft = draft_of("devops_service_config", "FR", seed)
        draft.fill()
        languages = {common.key_language(cue, "fr") for held in draft.labels.values() for cue in held} - {""}
        assert languages <= {draft.labels_in}, (seed, draft.label_style, languages)


def test_a_value_whose_pieces_give_one_string_two_classes_is_not_taken(monkeypatch):
    """One string has one class on a sheet, also inside one value: an address whose town has the name of its province gave
    "Santa Cruz de Tenerife" the classes LOCATION and REGION_OR_COUNTRY (1 sheet of 3,600 in build round 5, wave 2; one class in label
    space v1). The sheet takes such a value only when both pieces have one class."""
    text = "Santa Cruz de Tenerife (Santa Cruz de Tenerife)"
    for region_class, taken in (("LOCATION", True), ("REGION_OR_COUNTRY", False)):
        parts = (makers.Part(0, 22, "LOCATION", "city"), makers.Part(24, 46, region_class, "region_or_state"))
        monkeypatch.setattr(makers, "make", lambda type_id, rng, context, parts=parts: makers.Made(text, 0, len(text), "town and province", parts=parts))
        assert (draft_of("travel_agent_chat", "ES")._make("address_structured_syntax", 0) is not None) == taken, region_class


# ---------- build round 5, wave 3, package legal-dates: case law, event dates, the head of a payment file ----------

EU_LANGUAGE_COUNTRIES = ("GB", "FR", "ES", "DE", "IT", "PT")  # one country of each language whose courts cite the courts of the EU


def test_an_opinion_holds_four_to_ten_citations_and_a_name_in_capitals():
    """Spec tasks 2 and 3 (decision D40, J1 to J6): the sheet of an opinion or a judgment of a higher court holds 4 to 10 citations, each
    a value of its own, and the surname of the advocate general or of the judge in capitals for the heading. The citations count once
    among the values of a class of one owner (MAX_PER_FAMILY), so the case number of the opinion itself still fits."""
    assert wide_sheets.CITATION_COUNTS["legal_case_law_opinion"] == (4, 10) and "legal_case_law_opinion" in taxonomy.LONG_DOCUMENT_TYPES
    built, counts = 0, Counter()
    for country in EU_LANGUAGE_COUNTRIES:
        for seed in range(6):
            draft = draft_of("legal_case_law_opinion", country, seed)
            draft.fill()
            if not draft.complete():
                continue
            sheet = draft.sheet("s", frozenset())
            wide_write.check_sheet(sheet)
            cited = [value for value in sheet.values if value.entity_type == "case_citation"]
            assert 4 <= len(cited) <= 10 and len({value.text for value in cited}) == len(cited), (country, seed, len(cited))
            for value in cited:
                classes = [piece.label_class for piece in value.pieces]
                assert value.match == "every_occurrence" and value.block is None and not value.cue and value.person is None, value
                assert classes[0] == "DATE" and classes[-1] == "CASE_NUMBER" and set(classes[1:-1]) <= {"PERSON_NAME", "ORGANIZATION"}, value
                assert "EU:" in value.text or "ECLI:" in value.text
            titles = wide_sheets.HEADING_TITLES[sheet.lang]
            headings = [value for value in sheet.values if value.entity_type == "person_family_name" and value.text.startswith(titles)]
            assert len(headings) == 1 and headings[0].format == "upper case" and headings[0].text.isupper(), (country, seed)
            (title, piece), judge = headings[0].pieces, sheet.persons[headings[0].person]
            assert piece.label_class == "PERSON_NAME" and headings[0].text[piece.start:piece.end] == judge.family.upper(), (country, seed)
            assert title.label_class == "OCCUPATION" and title.start == 0 and titles[judge.sex == "F"].startswith(headings[0].text[:title.end]), (country, seed)  # final step, item 6
            assert headings[0].text[:piece.start - 1] == titles[judge.sex == "F"] and "advocate general" in judge.role and headings[0].person != 0, (country, seed)
            assert draft.per_family[None, "CASE_NUMBER"] == 2 and {"court_case_number", "public_body_name"} <= {value.entity_type for value in sheet.values}
            assert sheet.words >= 8 * len(cited) and datetime.date.fromisoformat(sheet.date).year >= 2022 and has_masked_value(sheet)
            counts[len(cited)] += 1
            counts["numbered"] += "6 spaces" in sheet.topic
            built += 1
    assert built >= 30 and len(counts) >= 6 and 5 <= counts["numbered"] <= built - 5, (built, counts)


def test_a_few_rows_of_an_opinion_hold_a_citation_or_a_heading_name():
    """Spec task 2: legal_citation_rows is a short text of 1 to 3 rows of an opinion: a footnote row with one citation, a heading row
    with a surname in capitals, a numbered paragraph row. Both legal document types have a floor of 1% and exist where courts cite the
    courts of the European Union."""
    document = taxonomy.DOCUMENT["legal_citation_rows"]
    assert document.layout == "short_text" and taxonomy.DOCUMENT_FLOORS["legal_citation_rows"] == taxonomy.DOCUMENT_FLOORS["legal_case_law_opinion"] == 0.01
    assert set(document.countries) == set(taxonomy.DOCUMENT["legal_case_law_opinion"].countries) == {"GB", "IE", "FR", "BE", "ES", "DE", "AT", "IT", "PT"}
    built, seen = 0, Counter()
    for country in EU_LANGUAGE_COUNTRIES:
        for seed in range(12):
            draft = draft_of("legal_citation_rows", country, seed)
            draft.fill()
            if not draft.complete():
                continue
            sheet = draft.sheet("s", frozenset())
            wide_write.check_sheet(sheet)
            types = [value.entity_type for value in sheet.values if value.pieces]
            assert {"case_citation", "person_family_name"} & set(types) and types.count("case_citation") <= 1 and len(types) <= 6, (country, seed, types)
            seen["citation"] += "case_citation" in types
            seen["capitals"] += any(value.entity_type == "person_family_name" and value.text.startswith(wide_sheets.HEADING_TITLES[sheet.lang]) for value in sheet.values)
            built += 1
    assert built >= 60 and seen["citation"] >= 10 and 10 <= seen["capitals"] <= built - 10, (built, seen)
    held = 0
    for seed in range(12):  # the citation as the target of the sheet: the footnote row
        draft = draft_of("legal_citation_rows", "FR", seed)
        if draft.add("case_citation", draft.first_owner("case_citation")):
            draft.fill()
            held += draft.complete() and sum(1 for value in draft.values if value.type_id == "case_citation") == 1
    assert held >= 10, held


def test_the_date_of_some_letters_and_decisions_is_long_ago(monkeypatch):
    """Spec task 4 (decision D40, E1): the date of 15% of the sheets of a document type that can be old (a letter, a decision, a
    certificate, a statement, minutes, news; no chat, log or export of an app) lies between 1970 and 2015. The persons keep their
    age, so nobody is born after the date of the document, and such a sheet holds no value of a kind that did not exist then."""
    judgment, chat = taxonomy.DOCUMENT["legal_judgment"], next(document for document in taxonomy.DOCUMENT_TYPES if document.layout == "chat")
    assert wide_sheets.OLD_DATE_SHARE == 0.15 and wide_sheets.can_be_old(judgment.id) and not wide_sheets.can_be_old(chat.id)
    old_capable = [document for document in taxonomy.DOCUMENT_TYPES if wide_sheets.can_be_old(document.id)]
    assert {document.layout for document in old_capable} == {"letter", "prose", "ocr_scan", "pdf_text", "form"} and 80 <= len(old_capable) <= 200, len(old_capable)
    assert not [document.id for document in old_capable if document.domain in wide_sheets.TECHNICAL_DOMAINS or document.id in wide_sheets.NEVER_OLD]
    # the citations of the two legal types hold an ECLI code, which no text before 2014 printed; a SEPA mandate is of 2009 or later
    assert wide_sheets.NEVER_OLD == {"legal_case_law_opinion", "legal_citation_rows", "banking_sepa_mandate"}
    rng = random.Random(5)
    # Item S8 of batch 5: a judgment always names a public body, and such a name stands on no sheet before 1990 (LAW_BOUND_TYPES), so
    # its dates of long ago run from 1990 to 2015. A will holds no such value: its dates run from 1970, as those of the judgment did.
    will = taxonomy.DOCUMENT["legal_will"]
    assert wide_sheets.can_be_old(will.id) and wide_sheets.first_old_year(will.id, "GB", "en") == 0 and wide_sheets.first_old_year(judgment.id, "GB", "en") == 1990
    dates = [wide_sheets.document_date(rng, will, wide_sheets.ADULT, "GB", "en") for _ in range(8000)]
    old = [date for date in dates if date.year <= 2015]
    assert 0.135 <= len(old) / len(dates) <= 0.165 and min(old).year == 1970 and max(old).year == 2015, len(old)
    assert min(date for date in dates if date.year > 2015) >= wide_sheets.DATE_START and len({date.year for date in old}) == 46
    assert all(wide_sheets.document_date(rng, chat, wide_sheets.ADULT, "GB", "en") >= wide_sheets.DATE_START for _ in range(3000))
    decided = [wide_sheets.document_date(rng, judgment, wide_sheets.ADULT, "GB", "en") for _ in range(8000)]
    long_ago = [date for date in decided if date.year <= 2015]
    assert 0.135 <= len(long_ago) / len(decided) <= 0.165 and min(long_ago).year == 1990 and max(long_ago).year == 2015 and len({date.year for date in long_ago}) == 26
    # no person is born before the oldest person of a sheet of today (the makers know no earlier birth): a document about a person of
    # 62 years or more is old from 1985 on
    assert wide_sheets.OLDEST_BIRTH == datetime.date(1922, 1, 1)
    pension = [wide_sheets.document_date(rng, will, (62, 95), "GB", "en") for _ in range(4000)]
    assert 1985 == min(date.year for date in pension) and 0.12 <= sum(date.year <= 2015 for date in pension) / 4000 <= 0.18
    assert all(wide_sheets.document_date(rng, will, (95, 99), "GB", "en") >= wide_sheets.DATE_START for _ in range(500))
    monkeypatch.setattr(wide_sheets, "OLD_DATE_SHARE", 1.0)
    built, classes = 0, Counter()
    for country in ("GB", "FR", "DE", "ES", "IT", "BR"):
        for document_id in ("legal_judgment", "public_birth_certificate", "health_referral_letter", "media_court_report"):
            for seed in range(5):
                draft = draft_of(document_id, country, seed)
                assert 1970 <= draft.today.year <= 2015 and draft.old, (document_id, draft.today)
                draft.fill()
                assert all(wide_sheets.OLDEST_BIRTH <= person.birth < draft.today for person in draft.people), (document_id, country, seed)
                if draft.complete():
                    sheet = draft.sheet("s", frozenset())
                    wide_write.check_sheet(sheet)
                    classes.update(piece.label_class for value in sheet.values for piece in value.pieces)
                    assert all(age_of(sheet, index) >= 0 for index in range(len(sheet.persons))), sheet.id
                    built += 1
    assert built >= 60 and not set(classes) & wide_sheets.MODERN_CLASSES and classes["DATE"] >= 30, (built, sorted(set(classes) & wide_sheets.MODERN_CLASSES))
    assert {"EMAIL", "URL", "IP_ADDRESS", "API_KEY_TOKEN", "CRYPTO_WALLET"} <= wide_sheets.MODERN_CLASSES <= set(taxonomy.CLASS)


def test_a_tenth_of_the_birth_dates_are_of_a_child_born_from_2010_on():
    """Spec task 4 (decision D40, E1: the year never decides): 10% of the birth dates of a plan hold a year from 2010 on. While the plan
    is under that share, the main person of a sheet that can be about a child (a document of health, travel, insurance, a club, a
    registry office or immigration with a birth date in its list, without an age of its role) is under 12 years old, and the sheet
    holds the birth date (fix round of package sampler-2: test_the_children_of_the_plan_are_spread_over_the_documents_that_can_be_about_a_child)."""
    quota = wide_sheets.Quota.of("en", 100, {})
    young = [document for document in taxonomy.DOCUMENT_TYPES if wide_sheets.can_be_young(document)]
    assert 20 <= len(young) and not [document.id for document in young if document.id in wide_sheets.MAIN_AGES or document.domain in ("payroll", "hr", "banking")]
    assert wide_sheets.YOUNG_BIRTH_SHARE == 0.10 and wide_sheets.YOUNG_BIRTH_YEAR == 2010 and wide_sheets.DATE_START.year - wide_sheets.YOUNG[1] - 1 >= 2010
    quota.births, quota.young_births = 40, 1
    assert quota.wants_young_birth()
    quota.young_births = 5
    assert not quota.wants_young_birth()
    rng, document = random.Random(9), young[0]
    assert wide_sheets._age_options(rng, document, True)[0] == wide_sheets.YOUNG and wide_sheets.YOUNG not in wide_sheets._age_options(rng, document, False)
    worker = taxonomy.DOCUMENT["payroll_payslip_pdf_text"]
    assert wide_sheets._age_options(rng, worker, True) == wide_sheets._age_options(rng, worker, False)
    counted = 0
    for document in young[:12]:
        types = [type_id for type_id in wide_sheets._sheet_types(document.id, "GB", "en") if taxonomy.ENTITY[type_id].label_class == "DATE_OF_BIRTH"]
        for seed in range(4):
            draft = wide_sheets._Draft(random.Random(seed), quota, "GB", document, "named", train_sheets.load_pools()["GB"], wide_sheets.YOUNG)
            if types and not draft.old and draft.add(types[0], draft.first_owner(types[0]), again=True):
                sheet = draft.sheet("s", frozenset())
                before = (quota.births, quota.young_births)
                quota.count_sheet(sheet)
                assert sheet.persons[0].birth >= "2010" and (quota.births, quota.young_births) == (before[0] + 1, before[1] + 1), (document.id, sheet.persons[0].birth)
                counted += 1
    assert counted >= 10, counted


def test_the_message_id_and_the_batch_id_of_a_payment_file_have_a_label():
    """Lead decision B12: MsgId and PmtInfId of an ISO 20022 file are REFERENCE_NUMBER like ":20:" and EndToEndId. They were plain
    numbers without a label. They stand in the head of the file, outside the records of the block, each under its tag. The plain
    numbers of the file are the two that its syntax has beside them: the control sum and the number of transactions."""
    assert wide_sheets.MESSAGE_NUMBER_COUNTS["banking_iso20022_file"] == (1, 1) and set(wide_sheets.RECORD_COUNTS) == {"banking_iso20022_file"}
    assert not [name for name, _, _ in wide_sheets.MESSAGE_NUMBERS["banking_iso20022_file"] if "MsgId" in name or "PmtInfId" in name]
    built = 0
    for country in ("FR", "DE", "ES", "IT"):
        for seed in range(15):
            draft = draft_of("banking_iso20022_file", country, seed)
            draft.fill()
            if not draft.complete():
                continue
            draft.add_message_numbers()
            draft.add_head_references()
            sheet = draft.sheet("s", frozenset())
            wide_write.check_sheet(sheet)
            head = [value for value in sheet.values if value.cue in ("MsgId", "PmtInfId")]
            assert [value.cue for value in head] == ["MsgId", "PmtInfId"], (country, seed)
            assert all(value.entity_type == "transaction_reference" and [piece.label_class for piece in value.pieces] == ["REFERENCE_NUMBER"] and value.block is None
                       and value.pieces[0].end - value.pieces[0].start == len(value.text) for value in head)
            assert sheet.blocks and not [value.text for value in head if value.text in sheet.blocks[0].text]
            plain = [value.name for value in sheet.values if is_message_number(value, sheet)]
            assert len(plain) == 2 and all("CtrlSum" in name or "NbOfTxs" in name for name in plain), plain
            built += 1
    assert built >= 15, built


def test_the_neighbour_of_a_labelled_twin_is_the_first_type_that_fits_the_sheet():
    """Lead item C4. The number of a civil record gets the file number of a court beside it; where the court number of the country
    does not fit the document (Italy: only a case of the EU courts, which a registry office does not name), the sheet takes the file
    number of an authority. Mexico has a court number now. A booking reference in a reservation dump gets the invoice number of the
    remark line RMK (13 of 61 booking references of a plan stood without their neighbour)."""
    assert wide_sheets.labelled_twins("civil_registry_record_number", "IT", "it") == ("court_case_number", "authority_file_number")
    assert wide_sheets.labelled_twins("civil_registry_record_number", "MX", "es") == ("court_case_number",)
    assert wide_sheets.labelled_twins("civil_registry_record_number", "FR", "fr")[0] == "court_case_number"
    held = Counter()
    for country, twin in (("FR", "court_case_number"), ("DE", "court_case_number"), ("MX", "court_case_number"), ("IT", "authority_file_number")):
        for seed in range(8):
            draft = draft_of("public_birth_certificate", country, seed)
            if draft.add("civil_registry_record_number", draft.first_owner("civil_registry_record_number"), again=True):
                draft.fill()
                assert twin in {value.type_id for value in draft.values}, (country, seed)
                held[country] += 1
    assert min(held[country] for country in ("FR", "DE", "MX", "IT")) >= 3, held
    booked = 0
    for country in ("GB", "FR", "DE", "ES"):
        for seed in range(10):
            draft = draft_of("travel_pnr_dump", country, seed)
            if draft.add("flight_booking_reference", draft.first_owner("flight_booking_reference"), again=True):
                draft.fill()
                twins = [value for value in draft.values if value.type_id == "order_invoice_ticket_number"]
                assert len(twins) == 1 and twins[0].made.cue == "RMK" and twins[0].made.format == "invoice", (country, seed)
                booked += 1
    assert booked >= 30, booked


def test_the_plan_reports_the_years_of_its_dates():
    """Decision D40, E1: the plan report counts the dates by their year, for the three shares that the full set must reach."""
    person = wide_sheets.SheetPerson("Ada", "Moss", "F", "2014-03-02", "the patient")

    def value(key: str, text: str, label_class: str, entity_type: str) -> wide_sheets.SheetValue:
        return wide_sheets.SheetValue(key, entity_type, "", text, [wide_sheets.Piece(0, len(text), label_class, entity_type)], "every_occurrence", "", person=0)

    values = [value("V1", "02/03/2014", "DATE_OF_BIRTH", "date_of_birth_numeric"), value("V2", "9 March 1978", "DATE", "date_event"),
              value("V3", "2024-05-06", "DATE", "date_event"), value("V4", "12.04.1971", "DATE_OF_BIRTH", "date_of_birth_numeric"), value("V5", "14 May", "DATE", "date_event")]
    sheet = WideSheet("s", "en", "GB", "health_referral_letter", "claude-haiku-5-5", 100, "2024-05-06", "", [person], values)
    assert wide_sheets.date_report([sheet]) == {"date_values": 2, "date_values_before_2010": 1, "birth_dates": 2, "birth_dates_from_2010": 1,
                                                "dates_before_1980": 2, "dates_before_1980_not_of_birth": 1, "sheets_with_old_date_and_no_birth_date": 0}


# ---------- build round 5, wave 3, fix round of package legal-dates (the reviews of gate G3) ----------

ADULT_ROLE_DOCUMENTS = ("public_electoral_register", "public_parking_permit_application", "community_church_tax_declaration", "public_social_housing_application",
                        "public_benefit_application", "community_party_form", "nonprofit_donor_export", "insurance_claim_call", "insurance_quote_request",
                        "insurance_policy_schedule", "insurance_policy_schedule_pdf_text", "insurance_claim_form", "health_patient_portal_message",
                        "public_census_form")


def test_a_child_is_the_main_person_only_of_a_document_about_a_child():
    """Review of gate G3: the steer for birth dates of this century made a child under 12 the main person of every document of nine
    domains whose role names no job: a voters' register with six voters born in 2014 to 2016 (sheet review3_iso-fr-000021), an
    insurance claim call, a census form. The document types whose main person can be a child are named (YOUNG_DOCUMENTS): a patient,
    a passenger, the holder of a passport, a new member of a sports club. No list of several persons is one of them: every row of
    a record set has the age of the main person."""
    rng = random.Random(5)
    for document_id in ADULT_ROLE_DOCUMENTS:
        document = taxonomy.DOCUMENT[document_id]
        assert not wide_sheets.can_be_young(document), document_id
        assert wide_sheets.YOUNG not in wide_sheets._age_options(rng, document, True), document_id
    # the patient who writes a message in a portal is an adult, also in the domain whose patients are children at times (the fixture
    # set of the fix round: 6 such sheets with a main person under 12, from the ages of the health domain, MIXED_AGES)
    assert all(ages[0] >= 18 for seed in range(40) for ages in wide_sheets._age_options(random.Random(seed), taxonomy.DOCUMENT["health_patient_portal_message"]))
    for document_id in ("health_vaccination_record", "immigration_passport_scan", "travel_rail_ticket", "community_sports_club_form"):
        assert wide_sheets.can_be_young(taxonomy.DOCUMENT[document_id]) and wide_sheets._age_options(rng, taxonomy.DOCUMENT[document_id], True)[0] == wide_sheets.YOUNG
    young = [taxonomy.DOCUMENT[document_id] for document_id in sorted(wide_sheets.YOUNG_DOCUMENTS)]
    assert len(young) >= 20 and all(wide_sheets.can_be_young(document) for document in young)
    assert not [document.id for document in young if document.rows != "one" and document.layout in wide_sheets.LIST_LAYOUTS]  # no list of persons
    assert not [document.id for document in young if re.search(r"voter|applies|claim|policyholder|donor|who writes|who fills|who calls", taxonomy.SCENE[document.id].main_person)]


def test_a_court_number_is_listed_only_where_a_value_of_it_can_stand():
    """Review of gate G3: in the six countries of EU law without a verified national form the only court number is the one of the EU
    courts, which stands on a text of such a court alone (registry_finance.EU_COURT_DOCUMENTS). A docket or a summons of these
    countries lists no court number, so the plan does not use it there (its core type cannot be made), as before wave 3."""
    for country in ("GB", "IE", "BE", "ES", "AT", "IT"):
        lang = LANGUAGE[country]
        assert "court_case_number" not in wide_sheets._sheet_types("legal_docket", country, lang), country
        assert "court_case_number" in wide_sheets._sheet_types("legal_case_law_opinion", country, lang)
        assert not wide_sheets._has_core("legal_docket", country, lang, "named") and not wide_sheets._has_core("legal_summons", country, lang, "named")
        assert "legal_docket" not in wide_sheets._listing(country, lang).get("court_case_number", ())
    for country in ("FR", "DE", "PT", "US"):
        assert "court_case_number" in wide_sheets._sheet_types("legal_docket", country, LANGUAGE[country]) and wide_sheets._has_core("legal_docket", country, LANGUAGE[country], "named")
    for seed in range(8):  # the sheet of an opinion holds a number of the EU courts or of the supreme court of the country as its own
        draft = draft_of("legal_case_law_opinion", "IT", seed)
        draft.fill()
        own = [value.made for value in draft.values if value.type_id == "court_case_number"]
        assert not draft.coherent or (len(own) == 1 and re.fullmatch(r"[CT][-‑]\d{1,3}/\d\d", own[0].value)), (seed, own)


def test_the_measure_of_a_hearing_belongs_to_the_defendant():
    """Gate G3: the transcript of a hearing lists a security or supervision measure since wave 3 (class CRIMINAL_RECORD), and its main
    person is the witness who is questioned (sheet unit-en-000074). The measure belongs to the defendant; the status of a protected
    witness is a fact of the witness."""
    transcript = taxonomy.DOCUMENT["legal_hearing_transcript"]
    assert wide_sheets._other_role(transcript, "security_or_supervision_measure") == "the defendant or the claimant"
    assert wide_sheets._of_further_person(transcript, "security_or_supervision_measure")
    assert not wide_sheets._of_further_person(transcript, "protected_witness_or_informant_status")
    draft = draft_of(transcript.id)
    assert draft.owner_of("security_or_supervision_measure") == draft.cast.index("the defendant or the claimant") != 0


def test_a_document_with_a_machine_readable_zone_or_a_sepa_mandate_is_never_old():
    """Review of gate G3: a visa page of 1975 with a machine-readable zone (20 of 70 such drafts were usable, against 275 of 490 of
    today), and a SEPA mandate of 2005. The zone of a travel document and the SEPA schemes are of later years than the old dates."""
    for document_id in ("immigration_visa_page_scan", "immigration_passport_scan", "immigration_id_card_scan", "banking_sepa_mandate"):
        assert not wide_sheets.can_be_old(document_id), document_id
        assert all(wide_sheets.document_date(random.Random(seed), taxonomy.DOCUMENT[document_id], wide_sheets.ADULT, "GB", "en") >= wide_sheets.DATE_START for seed in range(200))
    assert wide_sheets.can_be_old("immigration_visa_application") and wide_sheets.can_be_old("legal_summons")


def test_the_twins_of_m10_have_a_field_label_in_the_six_languages():
    """Task 3 of package doc-lists (proposal M10): six more entity types get a twin without a label. The import check of the sheet
    builder asked for the same kinds in taxonomy.TWINS and in TWIN_LABELS, so neither file could go first. The labels of the five
    kinds stand here; taxonomy.TWINS names a kind only when its label is there."""
    kinds = {"request id of a system (a UUID, not the id of a person)", "client id or publishable key of an application (public by design, not a secret)",
             "fingerprint of a certificate or of a public key (not a key)", "encoded block of ordinary data (Base64 of a page cursor or a setting, not a secret)",
             "model or lot number of a medical device (the same for every device of the model, not a serial number)", wide_sheets.NINE_DIGIT_NAME}
    assert set(wide_sheets.TWIN_LABELS) == kinds <= set(wide_sheets.LOOKALIKE) and set(taxonomy.TWINS.values()) <= kinds
    for kind, labels in wide_sheets.TWIN_LABELS.items():
        assert set(labels) == set(taxonomy.LANGUAGE_COUNTRIES) and all(label == label.strip() and label for label in labels.values()), kind
        for lang, label in labels.items():  # the label is of its language or of none: a sheet takes it beside its other keys
            assert common.key_language(label, lang) in ("", lang), (kind, lang, label)
            for style in makers.LABEL_STYLES:
                assert makers.labels_in_style([label], style), (kind, lang, style)
    assert len({labels["en"] for labels in wide_sheets.TWIN_LABELS.values()}) == len(kinds)


def test_the_plan_report_gives_the_sheets_and_the_top_document_type_of_a_class():
    """Review of gate G3 (decision D41 counts values; the capacity counts sheets): 28 of 40 GENETIC_DATA values of a plan came from
    one document type, on 8 sheets. The report gives, per class and language, the sheets that hold the class, the document type
    with the most values of it and its share, and flags a share above 40%."""
    built = wide_sheets.build_sheets("unit_report", 10, 5)
    report = wide_sheets.plan(built, 10)
    assert wide_sheets.FLAG_DOCUMENT_SHARE == 0.4
    checked = 0
    for lang, language in report["languages"].items():
        for label_class, entry in language["classes"].items():
            holding = [sheet for sheet in built if sheet.lang == lang and label_class in classes_of(sheet)]
            by_document = Counter(sheet.document_type for sheet in holding for value in sheet.values
                                  for type_id in wide_sheets._value_types(value) if taxonomy.ENTITY[type_id].label_class == label_class)
            assert entry["sheets"] == len(holding), (lang, label_class)
            if not by_document:
                assert entry["top_document_type"] == "" and entry["top_document_share"] == 0.0 and not entry["one_document_flag"]
                continue
            top = max(by_document.values())
            assert by_document[entry["top_document_type"]] == top and entry["top_document_share"] == round(top / sum(by_document.values()), 4)
            assert entry["one_document_flag"] == (entry["top_document_share"] > 0.4), (lang, label_class, entry)
            checked += 1
    assert checked >= 150


def test_rows_of_a_court_text_have_the_register_of_the_court():
    """Review of gate G3: 13 of 26 sheets of legal_citation_rows had the register "casual" or "hurried, with abbreviations", and one
    the variation of speech recognition: the layout is the one of a short message. The rows are cut from a printed court text."""
    registers, variations = Counter(), Counter()
    for country in ("GB", "FR", "ES", "DE", "IT", "PT"):
        for seed in range(12):
            draft = draft_of("legal_citation_rows", country, seed)
            draft.fill()
            if draft.complete():
                sheet = draft.sheet("rows", frozenset())
                registers[re.search(r"Register: ([^.]+)\.", sheet.topic).group(1)] += 1
                variations.update(sheet.writer_variations)
    assert sum(registers.values()) >= 40 and set(registers) == {"formal", "neutral"}, registers
    assert not variations["speech_recognition_style"], variations


def test_a_region_code_is_a_part_of_an_address():
    """Backlog of package pools-places: the code of a region in an address field is a type of its own since wave 3. A form, a table or
    a file holds no part of an address beside the whole address: the code is such a part, and it stands where the region stands."""
    code = "region_or_country_code_in_address_field"
    assert code in wide_sheets.ADDRESS_PARTS and wide_sheets.FIELD_PLACES[code] == wide_sheets.FIELD_PLACES["region_or_state"]
    listing = next(document.id for document in taxonomy.DOCUMENT_TYPES if code in document.entity_types and "postal_address_full" in document.entity_types
                   and document.layout in wide_sheets.STRUCTURED_LAYOUTS and not document.no_person and document.layout not in wide_sheets.BLOCK_LAYOUTS)
    for seed in range(20):
        draft = draft_of(listing, "US", seed)
        draft.fill()
        held = {value.type_id for value in draft.values}
        assert not (code in held and held & wide_sheets.WHOLE_ADDRESSES), (listing, seed)


def test_the_plain_numbers_of_a_payment_file_agree_with_its_block():
    """Review of gate G3 (sheet review3_iso-en-000011): NbOfTxs = 3953 beside a block of 7 transactions, and a control sum with one
    decimal. The number of transactions is the number of the records of the block, given as its whole element (a count of one digit
    alone would stand at many places of the text); a sum of amounts has two decimals."""
    seen = 0
    for country in ("FR", "DE", "GB", "IT"):
        for seed in range(12):
            draft = draft_of("banking_iso20022_file", country, seed)
            draft.fill()
            if not draft.complete():
                continue
            draft.add_message_numbers()
            sheet = draft.sheet("iso", frozenset())
            numbers = {re.split(r" \(|: ", value.name)[0]: value.text for value in sheet.values if is_message_number(value, sheet)}
            assert set(numbers) == {"control sum of the file", "number of transactions of the file"}, numbers
            records = sheet.blocks[0].text.count("<DrctDbtTxInf>")
            assert records >= 1 and numbers["number of transactions of the file"] == f"<NbOfTxs>{records}</NbOfTxs>", (country, seed, numbers)
            assert re.fullmatch(r"[1-9]\d{2,6}\.\d\d", numbers["control sum of the file"]), numbers
            wide_write.check_sheet(sheet)
            assert numbers["number of transactions of the file"] in wide_write.writer_prompt(sheet)
            seen += 1
    assert seen >= 30


def test_an_article_file_without_a_person_gives_the_plain_sheets_of_the_fixed_width_files():
    """Lead decision B2 (answer A5): no document type of the layout fixed_width gave a sheet without a masked value, so the layout
    told the mask. The article master file lists two types that are not masked and needs six values in one record; its other
    columns (article number, EAN, price, stock, unit, weight) are no entity types. The sheet counts them: they are the plain numbers
    of the file (MESSAGE_NUMBERS), which the writer writes."""
    article = taxonomy.DOCUMENT["retail_article_master_file"]
    assert article.no_person and article.layout == "fixed_width" and wide_sheets.MESSAGE_NUMBER_COUNTS[article.id][0] == 5
    assert all("fixed_width" in wide_sheets._layouts_with_plain_sheets(lang) for lang in taxonomy.LANGUAGE_COUNTRIES)
    built = 0
    for country in ("GB", "FR", "ES", "DE", "IT", "BR"):
        for seed in range(6):
            draft = draft_of(article.id, country, seed, "no_person")
            draft.fill()
            assert draft.complete(), (country, seed)
            draft.add_lookalikes()
            draft.add_message_numbers()
            sheet = draft.sheet("article", frozenset())
            labelled, plain = [value for value in sheet.values if value.pieces], [value for value in sheet.values if is_message_number(value, sheet)]
            assert 1 <= len(labelled) and len(labelled) + len(plain) >= taxonomy.MIN_SHEET_VALUES["fixed_width"] and len(plain) == len(sheet.values) - len(labelled)
            assert not has_masked_value(sheet) and not sheet.persons and not sheet.blocks, (country, seed)
            assert not any(wide_sheets.passes_card_check(value.text) for value in plain), [value.text for value in plain]
            built += 1
    assert built == 36
    # a file about persons still needs its six labelled values, and a bank message with a floor does not wait for a plain sheet
    assert not wide_sheets._one_record(taxonomy.DOCUMENT["family_gedcom_file"], "GB", "en", "named") or wide_sheets._record_size("family_gedcom_file", "GB", "en", "named") >= 6


def test_the_block_of_a_sheet_gets_the_key_language_of_the_sheet(monkeypatch):
    """Lead item C12, second half (review of gate G3): wide_render.render takes the key language of the sheet for the wrapper words of
    a block, but the sheet builder did not pass it, so the renderer read the language from the labels (a block whose keys are
    acronyms got wrapper words of the document language on a sheet with English keys)."""
    passed = []
    real = wide_render.render

    def render(rng, layout, records, lang, elements=None, key_language=""):
        passed.append(key_language)
        return real(rng, layout, records, lang, elements, key_language)

    monkeypatch.setattr(wide_sheets.wide_render, "render", render)
    languages = set()
    for document_id, country in (("banking_iso20022_file", "FR"), ("software_api_payload", "DE"), ("hr_master_data_export", "IT"), ("retail_customer_export_csv", "ES")):
        if document_id not in taxonomy.DOCUMENT:
            continue
        for seed in range(6):
            draft = draft_of(document_id, country, seed)
            draft.fill()
            if draft.complete() and draft.blocked:
                before = len(passed)
                sheet = draft.sheet("block", frozenset())
                if sheet.blocks:
                    assert passed[before:] == [sheet.key_language] and sheet.key_language in ("en", sheet.lang), (document_id, seed)
                    languages.add(sheet.key_language == "en")
    assert len(passed) >= 8 and True in languages


def test_the_written_forms_with_a_target_get_their_share_of_the_plan(sheets):
    """Lead decision B4 of gate G2: the long access code keeps its target of 300 values per language (150 for the phone extension, 50
    for the e-mail address in words) and the plan gets a steer. Before the steer a plan of 3,600 sheets held 4 to 7 long access
    codes per language (36 at this size), 4 to 11 phone extensions (18) and 0 to 2 e-mail addresses in words (6). While a form
    lacks values, the next sheet that would take the most open entity type is drawn among the document types that list a type of
    the form (Quota.lacking_forms, _targets), also when the type has its share of its class. The form that lacks the largest part
    of its share goes first, and a form that no document type of the country can give now leaves the sheet to the next form.
    The steer does not bring every form to its full share: the long access code gets 27 to 36 of the 36 due here (4 seeds, 6
    languages) and got 226 of 300 in English in the plan of the 30,000-sheet training set. The low bound is 75% of the share."""
    quota = wide_sheets.Quota.of("en", 100, {})
    assert quota.lacking_forms() == []  # the first sheet owes no value yet
    quota.sheets["chat"] = 999  # 1,000 sheets with the next one: 60 long codes, 30 extensions and 10 addresses in words are due
    assert set(quota.lacking_forms()) == set(wide_sheets.FORM_TARGETS)
    quota.forms.update({"access_code_long": 60, "phone_extension": 27, "email_in_words": 3})
    assert quota.lacking_forms() == ["email_in_words", "phone_extension"]  # 3 of 10 before 27 of 30
    quota.forms.update({"phone_extension": 3, "email_in_words": 7})
    assert quota.lacking_forms() == [] and set(wide_sheets.FORM_TYPES) == set(wide_sheets.FORM_TARGETS)
    assert wide_sheets._form_types("access_code_long", "it_helpdesk_code_message", "GB", "en") == ("access_code_long",)
    assert not wide_sheets._form_types("access_code_long", "health_lab_report", "GB", "en")
    spoken = [document.id for document in taxonomy.document_types_for("GB") if wide_sheets._form_types("email_in_words", document.id, "GB", "en")]
    assert len(spoken) >= 10 and all(taxonomy.DOCUMENT[document_id].layout in wide_sheets.contact.SPOKEN_LAYOUTS for document_id in spoken)
    assert wide_sheets._is_of_form("email_in_words", "email_address_work", wide_sheets.EMAIL_IN_WORDS) and not wide_sheets._is_of_form("email_in_words", "email_address_work", "name-based")
    held = defaultdict(Counter)
    for sheet in sheets:
        held[sheet.lang].update(wide_sheets.forms_of(sheet))
        code = [value for value in sheet.values if value.pieces and value.entity_type == "access_code_long"]
        assert not code or any(is_twin(value) for value in sheet.values), sheet.id  # every long code keeps its twin without a label
    for lang in taxonomy.LANGUAGE_COUNTRIES:
        for form, target in wide_sheets.FORM_TARGETS.items():
            due = target * PER_LANG / wide_sheets.TARGET_PER_LANG
            assert 0.75 * due <= held[lang][form] <= 1.5 * due + 2, (lang, form, held[lang][form], due)


def test_a_bare_number_is_the_target_of_its_sheet_and_an_identity_number_goes_first(sheets):
    """Items N1 and C13 of gate G2. On 3,600 sheets before: 60 of 91 sheets that the sampler started around a bare number came out
    without one (57 Italian: the one national account type is always over its share of its class, and the target was refused), so
    Italian had 3 bare sheets of 600; 5 of 30 bare sheets held an identity number of a state; 4 sheets had a table without a
    header (0.11%). Now the bare number is taken also when its type has its share, an identity number goes first among the classes
    with the fewest bare sheets, and while the table is under its half of the share the sheet is built for one."""
    bare = [sheet for sheet in sheets if set(sheet.writer_variations) & set(wide_sheets.BARE_VARIATIONS)]
    per_language = Counter(sheet.lang for sheet in bare)
    assert all(5 <= per_language[lang] <= 7 for lang in taxonomy.LANGUAGE_COUNTRIES), per_language  # 1% of 600
    numbers = Counter(value.pieces[0].label_class for sheet in bare for value in sheet.values
                      if value.pieces and value.pieces[0].label_class in wide_sheets.BARE_NUMBER_CLASSES and value.block is None)
    identity = sum(numbers[label_class] for label_class in wide_sheets.IDENTITY_NUMBER_CLASSES)
    assert identity >= 0.35 * len(bare) and numbers["PAYMENT_CARD"] <= 0.5 * len(bare) + 1, numbers
    tables = [sheet for sheet in bare if "table_without_header" in sheet.writer_variations]
    assert 12 <= len(tables) <= 0.5 * len(bare) + 3, len(tables)  # a half of the share: 18 sheets
    for sheet in tables:
        assert layout_of(sheet) in wide_sheets.TABLE_LAYOUTS and sum(1 for value in sheet.values if value.pieces and value.block is None) >= wide_sheets.TABLE_VARIATION_VALUES, sheet.id
    # the quota code: the class with the fewest bare sheets, an identity number before a card or an account
    quota = wide_sheets.Quota.of("it", 100, {})
    quota.sheets.update(dict.fromkeys(taxonomy.LAYOUTS, 50))
    quota.masked.update(dict.fromkeys(taxonomy.LAYOUTS, 35))
    quota.used.update(dict.fromkeys(quota.document_floors, 20))
    quota.variations[wide_sheets.IN_PLACE_VARIATION], quota.variations["table_without_header"] = 60, 10
    quota.forms.update({form: 1000 for form in wide_sheets.FORM_TARGETS})
    quota.count("iban_other_country", 500)  # the national account type is far over its share of its class
    quota.count("bank_account_it", 700)
    assert quota.over_share("bank_account_it")
    classes = Counter()
    for seed in range(60):
        type_id, document, kind, is_bare, form = next(wide_sheets._targets(random.Random(seed), quota, "IT"))
        if is_bare:
            classes[taxonomy.ENTITY[type_id].label_class] += 1
    assert classes["TAX_ID"] >= 30 and set(classes) == {"TAX_ID"}, classes  # the codice fiscale first: no class has a bare sheet yet
    quota.bare_numbers["TAX_ID"] = 1
    account = next(seed for seed in range(200) if (first := next(wide_sheets._targets(random.Random(seed), quota, "IT")))[3] and first[0] == "bank_account_it")
    rng = random.Random(f"bare {account}")
    pools = train_sheets.load_pools()
    with pytest.MonkeyPatch.context() as patch:  # the sheet of that draw: the country and the targets of this seed
        patch.setattr(wide_sheets.Quota, "country", lambda self, rng: "IT")
        patch.setattr(wide_sheets, "_targets", lambda rng, quota, country, _targets=wide_sheets._targets: _targets(random.Random(account), quota, country))
        sheet = wide_sheets._sheet(rng, "s", quota, pools, frozenset())
    assert set(sheet.writer_variations) & set(wide_sheets.BARE_VARIATIONS) and any(value.entity_type == "bank_account_it" and value.pieces for value in sheet.values)


def test_a_phrase_with_a_health_word_in_another_sense_stands_without_a_label(sheets, plan):
    """Lead decision at gate G2 (review of build round 5): no sheet held a word of the health vocabulary in another sense ("a smoking
    ban", "abort the transaction"): 0 of 49 kinds of look-alike were such a word, so every "positive" or "depression" of the set
    was a fact about a person. A sheet of running text can now take a phrase that holds such a word in another sense
    (SENSE_PHRASES), as its one look-alike, at a low weight, in a document of a domain that says such a phrase."""
    phrases = wide_sheets.SENSE_PHRASES
    assert len(phrases) == 9 and wide_sheets.SENSE_PHRASE_WEIGHT == 0.5 < wide_sheets.ORDINARY_WORD_WEIGHT
    assert all(set(by_language) == set(taxonomy.LANGUAGE_COUNTRIES) and domains for _, domains, by_language in phrases)
    assert all(taxonomy.family(taxonomy.ENTITY[looks_like].label_class) == "HEALTH" for looks_like, _, _ in phrases)
    texts = [text for _, _, by_language in phrases for text in by_language.values()]
    assert len(set(texts)) >= 50 and all(len(text.split()) >= 2 or lang == "de" for _, _, by_language in phrases for lang, text in by_language.items())
    assert {by_language["en"] for _, _, by_language in phrases} >= {"smoking ban", "aborted transaction", "positive feedback", "tropical depression"}
    held = [(sheet, value) for sheet in sheets for value in sheet.values if value.name == wide_sheets.SENSE_PHRASE_NAME]
    assert 25 <= len(held) <= 140, len(held)  # 0 before; under 4% of the sheets
    assert all(sum(1 for sheet, _ in held if sheet.lang == lang) >= 2 for lang in taxonomy.LANGUAGE_COUNTRIES)
    for sheet, value in held:
        looks_like, domains, by_language = next(phrase for phrase in phrases if phrase[2][sheet.lang] == value.text)
        assert value.entity_type == looks_like and not value.pieces and not value.required and value.block is None, sheet.id
        assert layout_of(sheet) in wide_sheets.PROSE_LAYOUTS and taxonomy.DOCUMENT[sheet.document_type].domain in domains, sheet.id
        assert sum(1 for other in sheet.values if not other.pieces and other.block is None and not is_twin(other) and not is_message_number(other, sheet)) == 1, sheet.id
    assert plan["lookalikes"][wide_sheets.SENSE_PHRASE_NAME] == len(held)


def test_the_targets_of_the_written_forms_follow_the_lead():
    """Lead decision B4 at gate G2: the long access code keeps 300 values per language; the phone extension gets 150 and the e-mail
    address in words 50."""
    assert wide_sheets.FORM_TARGETS == {"access_code_long": 300, "phone_extension": 150, "email_in_words": 50}


def test_the_account_of_field_59_of_an_mt103_belongs_to_the_beneficiary():
    """Item C3 of gate G2: in 12 of 25 MT103 sheets the account under :59: was an account of the ordering customer (on drafts: 148 of
    148 accounts under :59:), since a sheet held one person and the maker drew the tag. Now the tag follows the role
    (registry_finance.ROLE_TAGS): the account, the name and the address of the ordering customer stand under :50K:, and the IBAN
    of another country is the account of the beneficiary (ROLE_TYPES), a second person with a name, both under :59:."""
    payer, beneficiary = taxonomy.SCENE["banking_swift_mt103"].main_person, taxonomy.SCENE["banking_swift_mt103"].other_roles[0]
    assert wide_sheets.ROLE_TYPES["banking_swift_mt103"] == (beneficiary, ("iban_other_country",))
    assert registry_finance.ROLE_TAGS["banking_swift_mt103"] == {payer: ":50K:", beneficiary: ":59:"}
    seen = Counter()
    for country in ("GB", "DE", "FR", "IT", "ES", "PT", "US"):
        for seed in range(40):
            draft = draft_of("banking_swift_mt103", country, seed)
            draft.fill()
            if not draft.complete():
                continue
            draft.add_message_numbers()
            sheet = draft.sheet("s", frozenset())
            wide_write.check_sheet(sheet)
            wide_write.check_sheet_cues(sheet)
            seen["sheets"] += 1
            for value in sheet.values:
                label_class = value.pieces[0].label_class if value.pieces else ""
                if label_class in ("BANK_ACCOUNT", "PERSON_NAME", "STREET_ADDRESS"):
                    role = sheet.persons[value.person].role
                    assert {payer: ":50K:", beneficiary: ":59:"}[role] == value.cue, (country, seed, value.entity_type, value.cue, role)
                    assert (value.entity_type == "iban_other_country") == (role == beneficiary) or label_class != "BANK_ACCOUNT", (country, seed)
                    seen[label_class, value.cue] += 1
            accounts = [value for value in sheet.values if value.pieces and value.pieces[0].label_class == "BANK_ACCOUNT"]
            assert len({value.person for value in accounts}) == len(accounts) <= 2, (country, seed)  # one account for each party
            seen["two accounts"] += len(accounts) == 2
            # Review of package sampler-2: field :59: holds one beneficiary. Of 380 drafts, 148 held a person and a company under
            # :59:, 54 no account there and 16 nothing. Every sheet now names the beneficiary with the account (ROLE_MUST_HOLD),
            # and no company stands beside that person (ONE_PARTY_FIELDS).
            beneficiary_field = {value.pieces[0].label_class for value in sheet.values if value.pieces and value.cue == ":59:"}
            assert {"PERSON_NAME", "BANK_ACCOUNT"} <= beneficiary_field and "ORGANIZATION" not in beneficiary_field, (country, seed, beneficiary_field)
    assert seen["sheets"] >= 0.95 * 7 * 40, seen
    assert all(seen[key] >= 20 for key in (("BANK_ACCOUNT", ":59:"), ("BANK_ACCOUNT", ":50K:"), ("PERSON_NAME", ":59:"), ("PERSON_NAME", ":50K:"))) and seen["two accounts"] >= 5, seen


def test_the_unit_of_an_address_stands_alone_under_the_tag_of_a_message():
    """Lead decision B16 of gate G2: the unit of an address (a placed type: "Apt 4B" has its label only at its place) was never taken on
    an MT103: the maker gives it in a line "label: value", and a message format holds no such line. In a file of a fixed syntax the
    value stands alone and the line of its tag is the carrier (wide_write.under_its_tag)."""
    added, taken = Counter(), Counter()
    for country in ("FR", "ES", "IT", "US", "AT", "BR", "AR"):  # the countries with a format of the unit
        for seed in range(25):
            draft = draft_of("banking_swift_mt103", country, seed)
            if not draft.add("address_unit", draft.owner_of("address_unit"), again=True):
                continue
            unit = next(value for value in draft.values if value.type_id == "address_unit")
            assert unit.made.text == unit.made.value and unit.made.start == 0 and draft._cue("address_unit", unit.made, unit.owner) == ":50K:", (country, seed, unit.made)
            added[country] += 1
            draft.fill()
            if draft.complete():
                draft.add_message_numbers()
                sheet = draft.sheet("unit", frozenset())
                value = next(value for value in sheet.values if value.entity_type == "address_unit")
                assert value.text == unit.made.value and value.cue == ":50K:" and value.match == "placed_occurrence" and wide_write.under_its_tag(sheet, value)
                wide_write.check_sheet(sheet)
                taken[country] += 1
    # (0 of 150 before the rule. Until package sampler-2 a draft that started with the unit was seldom complete, 6 of 122 in five
    # countries, since half of the drafts of an MT103 were dropped for the bank code; now 9 of 10 or more are sheets.)
    assert sum(added.values()) >= 120 and len(added) >= 5 and sum(taken.values()) >= 0.9 * sum(added.values()), (added, taken)
    # outside a file of a fixed syntax the unit keeps the line of its field, and a short placed value keeps its carrier everywhere
    form = draft_of("banking_kyc_form", "GB", 4)
    if form.add("address_unit", form.owner_of("address_unit"), again=True):
        assert form.values[-1].made.text != form.values[-1].made.value


def test_the_drafts_of_an_mt103_are_complete():
    """Task 12 of gate G3: 47% of the drafts of an MT103 were dropped (394 of 760 complete on the tree before package sampler-2: the
    bank code is must-hold since item B15, and its maker needs an account of the person that the sheet did not always hold). The
    bank code now brings the account (NEEDS): every draft of every country is complete."""
    complete = Counter()
    for country in LANGUAGE:
        for seed in range(20):
            draft = draft_of("banking_swift_mt103", country, seed)
            draft.fill()
            complete[country] += draft.complete()
    assert sum(complete.values()) >= 0.95 * 20 * len(LANGUAGE) and min(complete.values()) >= 17, complete
    assert "bic_swift" in taxonomy.MUST_HOLD["banking_swift_mt103"] and wide_sheets.NEEDS["bic_swift"] == makers.AFTER["bic_swift"]


@pytest.mark.parametrize("document_id", ["payments_card_receipt", "pharmacy_dispensing_label", "logistics_shipping_label"])
def test_a_printed_card_of_a_short_text_is_no_message_of_a_person(document_id):
    """Item S9 of batch 5 (pilot 5: 2 of 16 pharmacy labels were dictated speech or a pick-up message, 9 of 16 had a casual or
    hurried register): the label of a pharmacy, the receipt of a card payment and a shipping label are printed by a shop or a
    pharmacy. Their sheets take no variation of speech recognition and a formal or neutral register, like the rows of a printed
    text (wide_sheets.PRINTED_ROWS)."""
    assert wide_sheets.PRINTED_CARDS == {"payments_card_receipt", "pharmacy_dispensing_label", "logistics_shipping_label"}
    assert wide_sheets.PRINTED_CARDS <= set(taxonomy.CARD_DOCUMENTS) and not wide_sheets.PRINTED_CARDS & wide_sheets.PRINTED_ROWS
    assert all(taxonomy.DOCUMENT[card].layout == "short_text" for card in wide_sheets.PRINTED_CARDS)
    assert "short_text" in wide_sheets.SPEECH_LAYOUTS and "short_text" in wide_sheets.LOOSE_REGISTER_LAYOUTS  # why the two rules are needed
    registers = Counter()
    for country in ("GB", "FR", "DE"):
        for seed in range(30):
            draft = draft_of(document_id, country, seed)
            draft.fill()
            if not draft.complete():
                continue
            sheet = draft.sheet("s", frozenset())
            assert "speech_recognition_style" not in sheet.writer_variations + sheet.post_variations, (country, seed)
            registers[re.search(r" Register: ([^.]+)\.$", sheet.topic).group(1)] += 1
    assert set(registers) == {"formal", "neutral"} and sum(registers.values()) >= 60, registers


def test_no_helper_of_the_twins_is_left_without_a_caller():
    """Task 17 of gate G3: wide_sheets.labelled_twin had no caller under src/ (the draw reads labelled_twins)."""
    assert not hasattr(wide_sheets, "labelled_twin")
    assert wide_sheets.labelled_twins("civil_registry_record_number", "DE", "de")[0] == "court_case_number"


def old_drafts(countries=("GB", "FR", "ES", "DE", "IT", "PT", "CH_DE", "US")):
    """Drafts of every document type that can be old, in some countries, each with another seed (call with OLD_DATE_SHARE 1)."""
    documents = [document for document in taxonomy.DOCUMENT_TYPES if wide_sheets.can_be_old(document.id)]
    for index, document in enumerate(documents):
        for place, country in enumerate(countries):
            if not document.countries or country in document.countries:
                yield draft_of(document.id, country, seed=len(countries) * index + place, kind="no_person" if document.no_person else "named")


# Item S8 of batch 5: the first years that the lead's check of pilot 5 took from a dated source
# (results/logs/wide_r2_6k/lead_g4/pilot5_lead_verify.json, result "old-sheets-years").
LATER_TYPES = {"br_rnm": 2018, "au_ahpra": 2010, "animal_microchip_number": 1996, "phone_pt": 1999}
LAW_BOUND = {"public_body_name", "legal_capacity_status", "care_directive_or_donor_status", "benefit_received", "immigration_status", "gender_identity"}
LATER_FORMATS = {"lab_or_billing_code": {"LOINC": 1994}, "plate_pt": {"since 2020": 2020, "2005-2020": 2005}, "co_cedula_extranjeria": {"PPT": 2021}}
REAL_SIGN = re.compile(r"R\$|\bBRL\b|\breais\b", re.IGNORECASE)


def later_things(type_id: str, made, year: int) -> list[str]:
    """What a made value holds that no paper of the year could hold, by the years of item S8: a type, a format, a cue word, a currency."""
    found = [part.entity_type for part in makers.pieces(type_id, made) if max(LATER_TYPES.get(part.entity_type, 0), 1990 * (part.entity_type in LAW_BOUND)) > year]
    found += [start for start, first in LATER_FORMATS.get(type_id, {}).items() if made.format.startswith(start) and first > year]
    if type_id == "us_immigration_number" and "uscis" in f"{made.cue} {made.text}".casefold() and year < 2003:
        found.append("USCIS")
    if taxonomy.ENTITY[type_id].label_class in ("INCOME", "AMOUNT") and REAL_SIGN.search(made.text) and year < 1994:
        found.append("R$")
    return found


def test_an_old_sheet_holds_no_type_format_cue_or_currency_of_a_later_year(monkeypatch):
    """Item S8 of batch 5 (pilot 5, bound 14c: 19 of 51 old sheets held a later thing, every one from the sheet). The cheap part:
    four more types with a first year, the first year of four formats (the LOINC code, the two forms of a Portuguese plate, the
    PPT of Colombia), no cue with "USCIS" before 2003, no amount in reais before 1994, and no name of a public body and no term
    of five lists that follow the law of today (legal capacity, care directive, benefit, immigration status, gender identity) on
    a sheet before 1990. The years are those of the lead file; no source was opened in this batch."""
    assert {type_id: wide_sheets.FIRST_YEARS[type_id] for type_id in LATER_TYPES} == LATER_TYPES
    assert wide_sheets.FORMAT_YEARS == LATER_FORMATS and wide_sheets.CUE_YEARS == {"us_immigration_number": {"USCIS": 2003}}
    assert wide_sheets.LAW_BOUND_TYPES == LAW_BOUND and wide_sheets.LAW_BOUND_YEAR == 1990 and wide_sheets.REAL_YEAR == 1994
    assert all(wide_sheets.first_year(type_id) == 1990 for type_id in LAW_BOUND) and all(wide_sheets.first_year(type_id) == year for type_id, year in LATER_TYPES.items())
    for text, named in (("R$ 425", True), ("R$425,00", True), ("425 reais", True), ("BRL 425.00", True), ("425 pesos", False), ("EUR 425", False), ("um valor real", False)):
        assert bool(wide_sheets.REAL.search(text)) == named, text
    # one made value: the year of its format, of the word of its cue, of its currency
    form = makers.Made("AB-48-KT", 0, 8, "since 2020", "Matrícula")
    assert wide_sheets._Draft._first_year("plate_pt", form) == 2020 and wide_sheets._Draft._first_year("plate_pt", replace(form, format="2005-2020")) == 2005
    assert wide_sheets._Draft._first_year("lab_or_billing_code", makers.Made("LOINC 4548-4", 6, 12, "LOINC, 3 to 5 digits + hyphen + check digit", "LOINC")) == 1994
    assert wide_sheets._Draft._first_year("lab_or_billing_code", makers.Made("ATC A10BA02", 4, 11, "ATC, 7 characters", "ATC")) == 0
    assert wide_sheets._Draft._first_year("co_cedula_extranjeria", makers.Made("4829175", 0, 7, "PPT (permiso por protección temporal), up to 8 digits, 7 usual", "PPT")) == 2021
    number = makers.Made("A208456913", 0, 10, "A-Number", "USCIS number")
    assert wide_sheets._Draft._first_year("us_immigration_number", number) == 2003 and wide_sheets._Draft._first_year("us_immigration_number", replace(number, cue="A-Number")) == 0
    assert wide_sheets._Draft._first_year("us_immigration_number", makers.Made("USCIS# A208456913", 7, 17, "A-Number", "A-Number")) == 2003
    assert wide_sheets._Draft._first_year("salary_or_income", makers.Made("R$ 4.250,00", 0, 11, "monthly", "Salário")) == 1994
    assert wide_sheets._Draft._first_year("salary_or_income", makers.Made("$ 4,250.00", 0, 10, "monthly", "Salary")) == 0
    # the date of long ago of a sheet is not before what its document type always holds: a plate of Portugal has no format before 2005
    assert wide_sheets.first_old_year("public_vehicle_registration", "PT", "pt") == 2005 and wide_sheets.first_old_year("public_vehicle_registration", "GB", "en") == 0
    assert wide_sheets.first_old_year("payroll_payslip_pdf_text", "BR", "pt") == 1994 and wide_sheets.first_old_year("family_vet_record", "GB", "en") == 1996
    assert wide_sheets.first_old_year("legal_guardianship_order", "GB", "en") == 1990
    monkeypatch.setattr(wide_sheets, "OLD_DATE_SHARE", 1.0)
    seen = Counter()
    for draft in old_drafts(("BR", "CO", "AU", "PT", "US")):
        year = draft.today.year
        draft.fill()
        seen["drafts"] += 1
        if not draft.complete():
            continue
        seen["complete"] += 1
        for value in draft.values:
            assert not later_things(value.type_id, value.made, year), (draft.document.id, draft.country, year, value.type_id, value.made.format, value.made.cue, value.made.text)
            types = {part.entity_type for part in makers.pieces(value.type_id, value.made)}
            seen.update(f"{type_id} from {first}" for type_id, first in LATER_TYPES.items() if type_id in types)
            seen["law-bound terms from 1990"] += bool(types & LAW_BOUND)
            seen.update(f"{value.type_id} {start}" for start in LATER_FORMATS.get(value.type_id, {}) if value.made.format.startswith(start))
            seen["other formats of these types"] += value.type_id in LATER_FORMATS and not any(value.made.format.startswith(start) for start in LATER_FORMATS[value.type_id])
            seen["A-numbers before 2003"] += value.type_id == "us_immigration_number" and year < 2003
            seen["amounts of Brazil before 1994"] += draft.country == "BR" and taxonomy.ENTITY[value.type_id].label_class in ("INCOME", "AMOUNT") and year < 1994
            seen["amounts in reais"] += bool(REAL_SIGN.search(value.made.text)) and taxonomy.ENTITY[value.type_id].label_class in ("INCOME", "AMOUNT")
    # the old sheets keep what was there: the later values stand on the later sheets, an A-number under an older cue, a format without a year
    assert all(seen[key] >= 3 for key in ("phone_pt from 1999", "law-bound terms from 1990", "other formats of these types", "A-numbers before 2003",
                                           "amounts in reais")), seen
    assert seen["complete"] >= 0.85 * seen["drafts"] >= 400, seen


def test_a_sheet_of_long_ago_holds_no_value_of_a_later_time(monkeypatch):
    """Lead item of gate G3 (a sheet dated 1972 held amounts in euros and the words "generated electronically") and the review of
    wave 3 (an IBAN, a mobile number and a long access code on sheets of the 1970s). On drafts with a date of long ago before the
    rule: 182 of 371 amounts that name the euro stood before 1990, and German, Belgian and Portuguese accounts of 1975 were IBANs.
    A sheet takes no value before the first year in which a paper could hold it (wide_sheets.FIRST_YEARS, the euro, the IBAN,
    the mobile number), and its topic tells the writer the year."""
    assert (wide_sheets.EURO_YEAR, wide_sheets.IBAN_YEAR, wide_sheets.MOBILE_YEAR) == (2002, 2003, 1995)
    years = wide_sheets.FIRST_YEARS
    assert set(years) <= set(makers.MAKERS) and all(wide_sheets.OLD_DATE_FIRST.year < year < wide_sheets.DATE_START.year for year in years.values())
    assert (years["ch_ahv"], years["de_steuer_id"], years["ehic_card_number"], years["vaccination_certificate_identifier"], years["access_code_long"]) == (2008, 2008, 2004, 2021, 2010)
    today = wide_sheets.DATE_START.year
    assert wide_sheets.first_year("mrz_passport_td3") == wide_sheets.first_year("email_address_personal") == today and wide_sheets.first_year("city") == 0
    assert "phone_de" in wide_sheets.MOBILE_TYPES and "phone_us" not in wide_sheets.MOBILE_TYPES and len(wide_sheets.MOBILE_TYPES) >= 12
    # a document type that always holds a value of after the last old date is never old
    for document in taxonomy.DOCUMENT_TYPES:
        always = (*taxonomy.MUST_HOLD.get(document.id, ()), *taxonomy.CORE_TYPES.get(document.id, ()))
        assert not (wide_sheets.can_be_old(document.id) and any(wide_sheets.first_year(type_id) > wide_sheets.OLD_DATE_LAST.year for type_id in always)), document.id
    monkeypatch.setattr(wide_sheets, "OLD_DATE_SHARE", 1.0)
    euro, iban = re.compile(r"€|\bEUR\b|\beuros?\b", re.IGNORECASE), re.compile(r"[A-Za-z]{2}\d{2}(?: ?[A-Za-z\d]){11,30}")
    seen = Counter()
    for draft in old_drafts():
        year = draft.today.year
        assert draft.old and 1970 <= year <= 2015
        draft.fill()
        seen["drafts"] += 1
        if not draft.complete():
            continue
        seen["complete"] += 1
        draft.add_lookalikes()
        for item in draft.items:  # a look-alike of a later time: an ECLI code on a judgment of 1984 (60 of 3,561 such drafts), a three-word address
            assert wide_sheets.LOOKALIKE_YEARS.get(item.name.split(";")[0], 0) <= year, (draft.document.id, draft.country, year, item.name, item.text)
            seen["look-alikes"] += 1
        sheet = draft.sheet("s", frozenset())
        wide_write.check_sheet(sheet)
        assert wide_sheets.old_note(year) in sheet.topic and (" Register: " not in sheet.topic or sheet.topic.index(" Register: ") > sheet.topic.index(str(year))), sheet.topic
        for value in draft.values:
            where = (draft.document.id, draft.country, year, value.type_id, value.made.text)
            label_class = taxonomy.ENTITY[value.type_id].label_class
            assert all(wide_sheets.first_year(part.entity_type) <= year for part in makers.pieces(value.type_id, value.made)), where
            assert not later_things(value.type_id, value.made, year), where  # item S8 of batch 5
            if label_class in ("INCOME", "AMOUNT"):
                names_the_euro = euro.search(value.made.text) is not None
                assert not names_the_euro or year >= 2002, where
                seen["amounts before 2002"] += year < 2002
                seen["amounts in euros"] += names_the_euro
            if label_class == "BANK_ACCOUNT":
                assert not iban.fullmatch(value.made.value) or year >= 2003, where
                seen["accounts before 2003"] += year < 2003
                seen["ibans"] += iban.fullmatch(value.made.value) is not None
            if value.type_id in wide_sheets.MOBILE_TYPES:
                assert value.made.format.startswith("landline") or year >= 1995, where
                seen["phones before 1995"] += year < 1995
                seen["mobiles"] += not value.made.format.startswith("landline")
    # the old sheets keep amounts, accounts and phone numbers of their time (a sum in pounds or francs, a sort code with an account
    # number, a landline), and later ones keep the euro, the IBAN and the mobile number
    assert all(seen[key] >= 20 for key in ("amounts before 2002", "amounts in euros", "accounts before 2003", "ibans", "phones before 1995", "mobiles")), seen
    assert seen["complete"] >= 0.9 * seen["drafts"] >= 800 and seen["look-alikes"] >= 300, seen
    assert set(wide_sheets.LOOKALIKE_YEARS) <= set(wide_sheets.LOOKALIKE) and wide_sheets.LOOKALIKE_YEARS["ECLI of a published judgment (a public citation, not a case number)"] == 2014
    # a sheet of today has no such line in its topic
    monkeypatch.setattr(wide_sheets, "OLD_DATE_SHARE", 0.0)
    recent = draft_of("legal_judgment", "FR", 5)
    recent.fill()
    assert not recent.old and "The document is of" not in recent.sheet("s", frozenset()).topic
    # The date of long ago of a sheet is not before what its document type always holds in the country (without the rule 137 of
    # 1,252 such drafts were dropped, 65 before): the makers write the three amounts of EURO_TYPES with the currency of the
    # country, and the accounts of IBAN_TYPES only as an IBAN.
    assert wide_sheets.first_old_year("payroll_payslip_pdf_text", "FR", "fr") == 2002 and wide_sheets.first_old_year("payroll_payslip_pdf_text", "GB", "en") == 0
    assert wide_sheets.first_old_year("banking_transfer_order", "DE", "de") == 2003 and wide_sheets.first_old_year("banking_transfer_order", "US", "en") == 0
    assert wide_sheets.first_old_year("legal_judgment", "FR", "fr") == 1990  # the name of its public body (item S8 of batch 5: LAW_BOUND_TYPES)
    assert wide_sheets.first_old_year("legal_will", "FR", "fr") == 0

    def values_of_today(type_id: str, country: str) -> list:
        """Values of the type on drafts of today of a letter or a form of the country that lists it."""
        document = next(document for document in taxonomy.DOCUMENT_TYPES if document.layout in ("letter", "form", "pdf_text") and not document.no_person
                        and type_id in wide_sheets._sheet_types(document.id, country, LANGUAGE[country]))
        drafts = [draft_of(document.id, country, seed) for seed in range(30)]
        return [value.made for draft in drafts if draft.add(type_id, draft.first_owner(type_id), again=True) for value in draft.values if value.type_id == type_id]

    for type_id in sorted(wide_sheets.EURO_TYPES):
        in_euros, in_pounds = values_of_today(type_id, "FR") + values_of_today(type_id, "IT"), values_of_today(type_id, "GB")
        assert len(in_euros) >= 20 and all(euro.search(made.text) for made in in_euros) and len(in_pounds) >= 10 and not any(euro.search(made.text) for made in in_pounds), type_id
    accounts = [entity_type.id for entity_type in taxonomy.entity_types_of("BANK_ACCOUNT") if entity_type.id.startswith("bank_account_")] + ["iban_other_country"]
    for type_id in accounts:
        country = next(country for country in LANGUAGE if makers.serves(type_id, country, LANGUAGE[country]))
        made = values_of_today(type_id, country)
        assert len(made) >= 10 and (type_id in wide_sheets.IBAN_TYPES) == all(iban.fullmatch(one.value) for one in made), (type_id, country, [one.value for one in made[:5]])


def test_the_heading_of_an_opinion_has_the_form_of_its_language():
    """Review of wave 3 (heading forms per language): the heading was "TITLE SURNAME" with the nominative title in all six languages,
    and the advocate general was 32 to 37 years old. The texts of the Court (titles of the opinions on curia.europa.eu, read on
    2026-11-27) say "Schlussanträge des Generalanwalts ...", "der Generalanwältin ...", "Conclusions de l'avocat général M. ..."
    and "Mme ..." (the title stays masculine), "Conclusiones del Abogado General Sr. ...", "de la Abogada General Sra. ...",
    "Conclusioni dell'avvocato generale ..." for a man and a woman, "Conclusões do advogado-geral ...", "da advogada-geral ...".
    The value holds the title as it stands after the article, then the surname; the last piece is the surname."""
    assert wide_sheets.HEADING_TITLES == {
        "en": ("ADVOCATE GENERAL", "ADVOCATE GENERAL"), "fr": ("AVOCAT GÉNÉRAL M.", "AVOCAT GÉNÉRAL MME"), "es": ("ABOGADO GENERAL SR.", "ABOGADA GENERAL SRA."),
        "de": ("GENERALANWALTS", "GENERALANWÄLTIN"), "it": ("AVVOCATO GENERALE", "AVVOCATO GENERALE"), "pt": ("ADVOGADO-GERAL", "ADVOGADA-GERAL")}
    ages, sexes = [], Counter()
    for country in EU_LANGUAGE_COUNTRIES:
        for seed in range(12):
            draft = draft_of("legal_case_law_opinion", country, seed)
            draft.fill()
            if draft.complete():
                sheet = draft.sheet("s", frozenset())
                heading = next(value for value in sheet.values if value.entity_type == "person_family_name" and value.text.startswith(wide_sheets.HEADING_TITLES[sheet.lang]))
                person, piece = sheet.persons[heading.person], heading.pieces[-1]
                assert heading.text == f"{wide_sheets.HEADING_TITLES[sheet.lang][person.sex == 'F']} {person.family.upper()}" and heading.text[piece.start:] == person.family.upper()
                ages.append(age_of(sheet, heading.person))
                sexes[person.sex] += 1
    assert len(ages) >= 50 and min(sexes.values()) >= 10 and 45 <= min(ages) <= max(ages) <= 70, (len(ages), sexes, min(ages), max(ages))


# The job noun of each heading title (wide_sheets.HEADING_TITLES): the title without the form of address at its end.
HEADING_NOUNS = {"en": ("ADVOCATE GENERAL", "ADVOCATE GENERAL"), "fr": ("AVOCAT GÉNÉRAL", "AVOCAT GÉNÉRAL"), "es": ("ABOGADO GENERAL", "ABOGADA GENERAL"),
                 "de": ("GENERALANWALTS", "GENERALANWÄLTIN"), "it": ("AVVOCATO GENERALE", "AVVOCATO GENERALE"), "pt": ("ADVOGADO-GERAL", "ADVOGADA-GERAL")}


def heading_values(sheet: WideSheet) -> list:
    return [value for value in sheet.values if value.entity_type == wide_sheets.HEADING_TYPE and value.text.startswith(wide_sheets.HEADING_TITLES[sheet.lang])]


def test_the_title_of_a_heading_is_an_occupation_piece():
    """Final step, item 6 (lead decision E3 of 2026-11-28; it replaces decision D40 J5 for headings): pilot 5b labelled the title
    before a name in about one third of the places, and in 28 of 31 documents the sheet wrote the title itself. The heading value of
    an opinion keeps its text ("ADVOCATE GENERAL BELL", "AVOCAT GÉNÉRAL MME VINCENT", "GENERALANWALTS KAISER") and now has two
    pieces: OCCUPATION on the job noun, without the form of address (M., MME, SR., SRA.), and PERSON_NAME on the surname. The plan
    counts the value for its surname alone (fix round 1: test_the_title_of_a_heading_is_no_value_of_the_plan)."""
    assert wide_sheets.HEADING_TITLE_TYPE == "occupation_or_job_title" and wide_sheets.HEADING_ADDRESSES == ("M.", "MME", "SR.", "SRA.")
    assert taxonomy.ENTITY[wide_sheets.HEADING_TITLE_TYPE].label_class == "OCCUPATION"
    assert {lang: tuple(map(wide_sheets._title_noun, titles)) for lang, titles in wide_sheets.HEADING_TITLES.items()} == HEADING_NOUNS
    seen = Counter()
    for document_id, seeds in (("legal_case_law_opinion", 12), ("legal_citation_rows", 24)):
        for country in EU_LANGUAGE_COUNTRIES:
            for seed in range(seeds):
                draft = draft_of(document_id, country, seed)
                draft.fill()
                if not draft.complete():
                    continue
                sheet = draft.sheet("s", frozenset())
                wide_write.check_sheet(sheet)
                headings = heading_values(sheet)
                assert len(headings) <= 1, (document_id, country, seed)
                for heading in headings:
                    person = sheet.persons[heading.person]
                    title, noun, surname = wide_sheets.HEADING_TITLES[sheet.lang][person.sex == "F"], HEADING_NOUNS[sheet.lang][person.sex == "F"], person.family.upper()
                    assert heading.text == f"{title} {surname}", (document_id, country, seed)  # the text of before the step
                    assert [(piece.start, piece.end, piece.label_class, piece.entity_type) for piece in heading.pieces] == [
                        (0, len(noun), "OCCUPATION", "occupation_or_job_title"), (len(title) + 1, len(heading.text), "PERSON_NAME", "person_family_name")], heading
                    assert heading.text[:len(noun)] == noun and heading.text[len(title) + 1:] == surname
                    assert (heading.match, heading.format, heading.cue, heading.forms, heading.insert, heading.block) == ("every_occurrence", "upper case", "", [], False, None), heading
                    assert wide_sheets._value_types(heading) == ("person_family_name",)
                    assert draft.taken[noun.casefold()] == "OCCUPATION" and draft.taken[surname.casefold()] == "PERSON_NAME"
                    seen[document_id] += 1
                    seen[sheet.lang, person.sex] += 1
    assert {key for key in seen if isinstance(key, tuple)} == {(lang, sex) for lang in HEADING_NOUNS for sex in "FM"}, seen
    assert seen["legal_case_law_opinion"] >= 50 and seen["legal_citation_rows"] >= 30, seen


def test_a_heading_title_that_the_sheet_holds_in_another_class_gives_no_heading():
    """Final step, item 6: one string has one class on a sheet. A sheet that holds the job noun of the heading or the surname in
    another class gets no heading value."""
    built = 0
    for country in EU_LANGUAGE_COUNTRIES:
        for seed in range(6):
            for taken in ("noun", "surname", ""):
                draft = draft_of("legal_case_law_opinion", country, seed)
                draft.fill()
                if not draft.complete():
                    continue
                heading = next(value for value in draft.values if value.type_id == wide_sheets.HEADING_TYPE and value.made.format == wide_sheets.HEADING_FORMAT and value.made.parts)
                title, surname = heading.made.parts
                again = draft_of("legal_case_law_opinion", country, seed)
                if taken:
                    part = title if taken == "noun" else surname
                    again.taken[heading.made.text[part.start:part.end].casefold()] = "ORGANIZATION"
                again.fill()
                assert any(value.made.text == heading.made.text for value in again.values) == (not taken), (country, seed, taken)
                built += 1
    assert built >= 90, built


def is_heading_title(value, piece) -> bool:
    """True for the title piece of a heading value (wide_sheets._is_heading_title says the same of a sheet value)."""
    return value.entity_type == wide_sheets.HEADING_TYPE and piece.entity_type == wide_sheets.HEADING_TITLE_TYPE


def test_the_title_of_a_heading_is_no_value_of_the_plan():
    """Fix round 1 of the final step, item 6 (review of package pools): the plan counted the title piece of every heading as a
    value of occupation_or_job_title. That type may hold 45% of the values of its class (TOP_TYPE_SHARE), so the 9 fixed titles took
    the room of the job titles of the pool: 315 pieces before the title piece, 191 with it (4 plans of 1,800 sheets). The heading
    counts for its surname alone, as before the step: the title has its label, and the plan does not steer it."""
    seen = 0
    for country in EU_LANGUAGE_COUNTRIES:
        for seed in range(6):
            draft = draft_of("legal_case_law_opinion", country, seed)
            draft.fill()
            if not draft.complete():
                continue
            sheet = draft.sheet("s", frozenset())
            (heading,) = heading_values(sheet)
            assert any(is_heading_title(heading, piece) for piece in heading.pieces) and wide_sheets._value_types(heading) == ("person_family_name",)
            others = Counter(type_id for value in sheet.values if value is not heading for type_id in wide_sheets._value_types(value))
            quota = wide_sheets.Quota.of(sheet.lang, 100, {})
            quota.count_sheet(sheet)
            assert quota.planned["occupation_or_job_title"] == others["occupation_or_job_title"], (country, seed)
            assert quota.by_class["OCCUPATION"] == sum(count for type_id, count in others.items() if taxonomy.ENTITY[type_id].label_class == "OCCUPATION"), (country, seed)
            assert quota.planned["person_family_name"] == others["person_family_name"] + 1, (country, seed)
            seen += 1
    assert seen >= 30, seen


def test_the_title_of_a_heading_brings_no_sensitive_term_variation():
    """Fix round 1 of the final step, item 6 (reviews of packages pools and scope): with its OCCUPATION piece a heading sheet could
    get the writer variations of a sensitive term (15 of 164 heading sheets). The title has its label only in the heading, so such
    a sheet gave the writer no sensitive value for them: a court opinion was asked for "a job title in an advert". The title piece
    does not count for the variations. Not shown here: a heading sheet with a sensitive value of its own that gets one (2 of 537
    heading sheets of these drafts hold such a value)."""
    sensitive = ("sensitive_term_without_person", "sensitive_term_denied_or_of_relative")
    classes = set(taxonomy.VARIATION[sensitive[0]].applies_to)
    assert "OCCUPATION" in classes and set(taxonomy.VARIATION[sensitive[1]].applies_to) == classes
    seen = Counter()
    for document_id, seeds in (("legal_case_law_opinion", 40), ("legal_citation_rows", 80)):
        for country in EU_LANGUAGE_COUNTRIES:
            for seed in range(1000, 1000 + seeds):
                draft = draft_of(document_id, country, seed)
                draft.fill()
                if not draft.complete():
                    continue
                sheet = draft.sheet("s", frozenset())
                if not heading_values(sheet):
                    continue
                own = classes & {piece.label_class for value in sheet.values for piece in value.pieces if not is_heading_title(value, piece)}
                given = bool(set(sensitive) & set(sheet.writer_variations))
                assert own or not given, (document_id, country, seed, sheet.writer_variations)
                seen[bool(own)] += 1
    assert seen[False] >= 500, seen


def test_the_title_of_a_heading_moves_no_draw_of_the_plan(monkeypatch):
    """Fix round 1 of the final step, item 6: the title piece is a label and nothing more. A plan whose headings have the surname
    piece alone (the heading of before the step) holds the same sheets, piece for piece, but for the title pieces. So the plan
    holds as many job titles of the pool as before the step."""
    def titles_out(sheet: WideSheet) -> WideSheet:
        return replace(sheet, values=[replace(value, pieces=[piece for piece in value.pieces if not is_heading_title(value, piece)]) for value in sheet.values])

    def job_titles(sheets: list[WideSheet]) -> int:
        return sum(1 for sheet in sheets for value in sheet.values for piece in value.pieces if piece.entity_type == "occupation_or_job_title" and not is_heading_title(value, piece))

    with_title = wide_sheets.build_sheets("heading", 150, SEED)
    titles = sum(1 for sheet in with_title for value in sheet.values for piece in value.pieces if is_heading_title(value, piece))
    assert titles >= 6 and titles == sum(len(heading_values(sheet)) for sheet in with_title), titles
    heading_name = wide_sheets._Draft._heading_name

    def surname_alone(draft: wide_sheets._Draft) -> None:
        held = len(draft.values)
        heading_name(draft)
        for value in draft.values[held:]:
            made = replace(value.made, parts=())
            draft.values[-1] = value._replace(made=made)
            draft.made[value.row][value.type_id] = made

    monkeypatch.setattr(wide_sheets._Draft, "_heading_name", surname_alone)
    surname_only = wide_sheets.build_sheets("heading", 150, SEED)
    assert not any(is_heading_title(value, piece) for sheet in surname_only for value in sheet.values for piece in value.pieces)
    assert sum(len(heading_values(sheet)) for sheet in surname_only) >= 6
    assert job_titles(with_title) == job_titles(surname_only), (job_titles(with_title), job_titles(surname_only))
    assert [titles_out(sheet) for sheet in with_title] == surname_only


def variation_pieces(sheet: WideSheet) -> list:
    """The pieces of a sheet that a variation reads (wide_sheets._Draft._variations): every piece but the title of a heading."""
    return [piece for value in sheet.values for piece in value.pieces if not is_heading_title(value, piece)]


def test_the_title_of_a_heading_is_no_piece_of_a_shape_variation(monkeypatch):
    """Fix round 2 of the final step, item 6 (review of the label path): the code leaves the title piece of a heading out of the
    pieces that a variation reads, and the test of the plan read every piece (test_variations_fit_the_sheet asks that a sheet
    with a shape variation holds only values that their shape shows). The title has the evidence "cue". No
    heading sheet of today gets a shape variation, so the plan did not show it (0 of 956 heading sheets of 1,560 drafts): an
    opinion always holds its own case number, which a cue shows (taxonomy.MUST_HOLD), and the rows of an opinion are a short text,
    whose only shape variation is "far_from_cue", from FAR_FROM_CUE_WORDS words on. Here that bound is taken away: a heading sheet
    whose other values are all shown by their shape gets the variation, as a sheet with the surname alone did before the step,
    and the check of the plan test accepts it."""
    assert taxonomy.ENTITY[wide_sheets.HEADING_TITLE_TYPE].evidence == "cue" and taxonomy.VARIATION["far_from_cue"].evidence == "shape"
    assert "court_case_number" in taxonomy.MUST_HOLD["legal_case_law_opinion"] and taxonomy.ENTITY["court_case_number"].evidence == "cue"
    assert taxonomy.DOCUMENT["legal_citation_rows"].layout == "short_text" and max(wide_sheets.WORDS["short"][0]) < wide_sheets.FAR_FROM_CUE_WORDS
    monkeypatch.setattr(wide_sheets, "FAR_FROM_CUE_WORDS", 0)
    seen = Counter()
    for country in EU_LANGUAGE_COUNTRIES:
        for seed in range(3000, 3030):
            draft = draft_of("legal_citation_rows", country, seed)
            draft.fill()
            if not draft.complete():
                continue
            sheet = draft.sheet("s", frozenset())
            if not heading_values(sheet):
                continue
            pieces = variation_pieces(sheet)
            shapes_only = all(taxonomy.ENTITY[piece.entity_type].evidence == "shape" for piece in pieces)
            given = "far_from_cue" in sheet.writer_variations
            assert shapes_only or not given, (country, seed)
            seen[shapes_only, given] += 1
    assert seen[True, True] >= 15 and seen[False, False] >= 5, seen


def test_a_file_of_a_fixed_syntax_gets_no_sign_that_no_program_writes():
    """Backlog of package sampler-2 (40 of 139 sheets of a file of a fixed syntax of 3,600 carried the post variation
    zero_width_or_homoglyph): a machine writes a bank message, with no zero-width sign and no look-alike letter in a tag."""
    seen = Counter()
    for document_id, country in (("banking_swift_mt103", "DE"), ("banking_mt940_statement", "GB"), ("banking_bai2_file", "US"), ("company_edi_order_message", "FR")):
        for seed in range(40):
            draft = draft_of(document_id, country, seed)
            draft.fill()
            if draft.complete():
                draft.add_message_numbers()
                sheet = draft.sheet("s", frozenset())
                assert not sheet.writer_variations and "zero_width_or_homoglyph" not in sheet.post_variations, (document_id, seed, sheet.post_variations)
                seen[document_id] += 1
    assert min(seen.values()) >= 20 and len(seen) == 4, seen
    form = [draft_of("banking_kyc_form", "GB", seed) for seed in range(60)]
    for draft in form:
        draft.fill()
    assert any("zero_width_or_homoglyph" in draft.sheet("s", frozenset()).post_variations for draft in form if draft.complete())


def test_the_plan_counts_what_it_can_count(monkeypatch):
    """Backlog of package sampler-2. (1) The count of the sheets around a bare number got a key with 0 for the class of every
    target. (2) A document type under its floor whose targets cannot start (no draft is made, so none is dropped) stood first in
    the draw of every sheet, and the steered draws were skipped: it now counts as a dropped draft, and after FLOOR_TRIES of them
    the type is no longer drawn first in the country."""
    quota, rng, pools = wide_sheets.Quota.of("en", 60, {}), random.Random(4), train_sheets.load_pools()
    for index in range(40):
        wide_sheets._sheet(rng, f"s{index}", quota, pools, frozenset())
    assert all(quota.bare_numbers.values()), quota.bare_numbers
    floor_type = "banking_swift_mt103"
    monkeypatch.setattr(taxonomy, "DOCUMENT_FLOORS", {floor_type: 0.1})
    monkeypatch.setattr(wide_sheets, "FLOOR_TRIES", 3)
    add = wide_sheets._Draft.add
    monkeypatch.setattr(wide_sheets._Draft, "add", lambda self, type_id, owner, **options: self.document.id != floor_type and add(self, type_id, owner, **options))
    quota, rng = wide_sheets.Quota.of("en", 60, {}), random.Random(4)
    built = [wide_sheets._sheet(rng, f"s{index}", quota, pools, frozenset()) for index in range(60)]
    assert not [sheet.id for sheet in built if sheet.document_type == floor_type]
    in_a_row = {country: quota.dropped_in_a_row[floor_type, country] for country in taxonomy.LANGUAGE_COUNTRIES["en"]}
    assert max(in_a_row.values()) == 3 and sum(in_a_row.values()) >= 9, in_a_row  # counted, and no longer first after FLOOR_TRIES
    assert all(quota.dropped[floor_type, country] == count for country, count in in_a_row.items())


# ---------- fix round of package sampler-2 (review of the first gate) ----------

def test_a_bank_code_stands_beside_the_name_of_a_bank_where_the_document_lists_no_account():
    """Review of package sampler-2: the bank code brought the account of its person on every document type (NEEDS). Three document
    types list the code and no account (a table of rates, the registration form and the ledger file of a company): their sheets
    name a bank, and the maker gives the code of that bank. With the need they never held the code (complete drafts with it, 8
    countries x 15 seeds: 105, 46 and 97 of 120 before the need, 0 after), and the ledger file lost 4 drafts in 10 (116 -> 69 of
    120 complete). The need binds only a sheet that can hold an account (LOOSE_NEEDS)."""
    held, complete, drafts = Counter(), Counter(), Counter()
    for document_id in ("banking_rate_table", "company_registration_form", "company_ledger_export_file"):
        for country in ("GB", "FR", "ES", "DE", "IT", "BR", "US", "MX"):
            assert "bic_swift" in wide_sheets._sheet_types(document_id, country, LANGUAGE[country])
            assert not set(makers.AFTER["bic_swift"]) & set(wide_sheets._sheet_types(document_id, country, LANGUAGE[country]))
            for seed in range(15):
                draft = draft_of(document_id, country, seed, "no_person")
                draft.fill()
                drafts[document_id] += 1
                complete[document_id] += draft.complete()
                held[document_id] += draft.complete() and "bic_swift" in {value.type_id for value in draft.values}
    assert held["banking_rate_table"] >= 0.8 * complete["banking_rate_table"] >= 0.8 * 0.9 * drafts["banking_rate_table"], (held, complete)
    assert held["company_registration_form"] >= 30 and held["company_ledger_export_file"] >= 70, held
    assert complete["company_ledger_export_file"] >= 0.9 * drafts["company_ledger_export_file"], complete
    # a sheet that can hold an account still gets it with the code: the drafts of an MT103 (test_the_drafts_of_an_mt103_are_complete)
    assert wide_sheets.LOOSE_NEEDS == {"bic_swift"} <= set(wide_sheets.NEEDS)


def test_the_rows_of_a_court_text_cite_a_case_with_the_name_of_a_person():
    """Review of package sampler-2: the footnote row with a case that is named after a person (decision D40, J1) was nearly absent
    from the short rows. The type is drawn first for its floor at a moment when its layout is over its masked share (the steered
    sheets of the short texts have names), so 84% of its sheets were plain (1,006 of 1,200 in 4 plans of 30,000), a plain sheet
    takes only a citation whose party is an organisation, and a sheet with names held a citation in 27% of the drafts: 17 of 1,200
    sheets held a person party. A floor type with both kinds now keeps the masked share of its layout among its own sheets
    (Quota.wants_masked_of), and every sheet of the rows holds one citation (CITATION_COUNTS), whose party is a person in a half
    of the sheets with names. One plan before the change (Portuguese, 1,000 sheets, floor 0.1): 100 sheets of the rows, 36
    without a citation, 56 with a masked value, 8 with a person party; after: 0, 75 and 36."""
    document_id = "legal_citation_rows"
    assert set(wide_sheets.CITATION_COUNTS) == {"legal_case_law_opinion", document_id} and wide_sheets.CITATION_COUNTS[document_id] == (1, 1)
    pools, rows = train_sheets.load_pools(), []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(taxonomy, "DOCUMENT_FLOORS", {document_id: 0.1})
        for lang in ("pt", "it"):
            quota, rng = wide_sheets.Quota.of(lang, 1000, {}), random.Random(7)
            built = [wide_sheets._sheet(rng, f"x-{lang}-{index}", quota, pools, frozenset()) for index in range(1000)]
            rows += [sheet for sheet in built if sheet.document_type == document_id]
    cited = [[value for value in sheet.values if value.entity_type == "case_citation" and value.pieces] for sheet in rows]
    with_person = sum(any(piece.label_class == "PERSON_NAME" for value in values for piece in value.pieces) for values in cited)
    masked = sum(map(has_masked_value, rows))
    assert 180 <= len(rows) <= 240 and all(len(values) == 1 for values in cited), (len(rows), Counter(map(len, cited)))
    share = wide_sheets.MASKED_SHARE["short_text"]
    assert (share - 0.08) * len(rows) <= masked <= (share + 0.08) * len(rows), (masked, len(rows))  # 56% before; 16% in the plans of 30,000
    assert with_person >= 0.3 * len(rows), (with_person, len(rows))  # 8% before; 1.4% in the plans of 30,000
    # a plain sheet still holds no name: the party of its citation is an organisation
    assert all(not any(piece.label_class == "PERSON_NAME" for value in sheet.values for piece in value.pieces) for sheet in rows if not has_masked_value(sheet))
    for sheet in rows[:30]:
        wide_write.check_sheet(sheet)


def test_the_children_of_the_plan_are_spread_over_the_documents_that_can_be_about_a_child(monkeypatch):
    """Review of package sampler-2: the steer for birth dates from 2010 on made a child the main person only of a sheet that was
    sure to hold a birth date, and three document types always hold one (the FHIR bundle, the HL7 message, the intake form). In 4
    plans of 30,000, 298 of 339 FHIR bundles (88%) and 364 of 492 intake forms (74%) were about a child: the document type told
    the age. Now every document type that can be about a child takes the steer, with a birth date on the sheet
    (_Draft.holds_birth_date), and no type gets more than MOST_YOUNG_SHARE of its sheets from it (Quota.takes_young)."""
    assert wide_sheets.MOST_YOUNG_SHARE == 0.4
    quota = wide_sheets.Quota.of("en", 100, {})
    taken = []
    for _ in range(10):  # the sheets of one type: the 2nd, 4th, 7th and 9th can be about a child, 4 of 10
        taken.append(quota.takes_young("health_fhir_bundle"))
        quota.used["health_fhir_bundle"] += 1
        quota.young_of["health_fhir_bundle"] += taken[-1]
    assert taken == [False, True, False, True, False, False, True, False, True, False], taken
    # A plan that is always under its share of young births (as the plans of 30,000 are), with floors for four document types
    # that can be about a child: two always hold a birth date, two do not. Before the change: 7 of 12 FHIR bundles and 0 of 8
    # rail tickets were about a child, and a child stood on 5 of the document types that can be about one.
    floors = {"health_fhir_bundle": 0.03, "health_intake_form": 0.03, "health_referral_letter": 0.02, "travel_rail_ticket": 0.02}
    assert set(floors) <= wide_sheets.YOUNG_DOCUMENTS and not any("DATE_OF_BIRTH" in {taxonomy.ENTITY[type_id].label_class for type_id in taxonomy.MUST_HOLD.get(
        document_id, ())} for document_id in ("health_referral_letter", "travel_rail_ticket"))
    monkeypatch.setattr(taxonomy, "DOCUMENT_FLOORS", floors)
    monkeypatch.setattr(wide_sheets.Quota, "wants_young_birth", lambda self: True)
    quota, pools, rng = wide_sheets.Quota.of("en", 400, {}), train_sheets.load_pools(), random.Random(12)
    built = [wide_sheets._sheet(rng, f"y-{index}", quota, pools, frozenset()) for index in range(400)]
    used, young, dated = Counter(sheet.document_type for sheet in built), Counter(), Counter()
    for sheet in built:
        child = bool(sheet.persons) and sheet.persons[0].birth >= str(wide_sheets.YOUNG_BIRTH_YEAR)
        young[sheet.document_type] += child
        dated[sheet.document_type] += child and any(piece.label_class == "DATE_OF_BIRTH" for value in sheet.values if value.person == 0 for piece in value.pieces)
    assert all(young[document_id] == quota.young_of[document_id] for document_id in used)
    for document_id in ("health_fhir_bundle", "health_intake_form"):
        assert used[document_id] >= 11 and 3 <= young[document_id] <= 0.5 * used[document_id], (document_id, young[document_id], used[document_id])
    assert used["travel_rail_ticket"] >= 7 and 2 <= dated["travel_rail_ticket"] <= young["travel_rail_ticket"] <= 0.5 * used["travel_rail_ticket"], (young, dated)
    steered = {document_id for document_id in wide_sheets.YOUNG_DOCUMENTS if young[document_id]}
    assert len(steered) >= 8, sorted(steered)
    assert not [document_id for document_id in steered if young[document_id] > max(1, 0.5 * used[document_id])]
    # the child of the steer has the birth date on the sheet; a child that the ages of the health domain give need not
    assert sum(dated[document_id] for document_id in steered) >= 0.75 * sum(young[document_id] for document_id in steered), (young, dated)


def test_the_note_of_an_old_sheet_names_its_own_year_and_four_more_schemes_have_a_first_year():
    """Review of package sampler-2. (1) The note for the writer gave the example "a text of 1972 ... no computer wrote it" on every
    sheet with a date of long ago, also on a sheet of 1995 or 2012 (at least 33 sheets dated 1999 to 2009 in a plan of 3,600). The
    example now names the year of the sheet and stands only on a sheet before OLD_EXAMPLE_BEFORE. (2) Four types of a later scheme
    stood on old sheets (an Aadhaar number on a form of 1995, an RPPS number on a note of 1991, a voter card of the INE on a record
    of 1976, a pharmacogenetic type in 1986): they have a first year now (from memory, on the late side: decision D43)."""
    assert wide_sheets.OLD_EXAMPLE_BEFORE == 1990
    early, late = wide_sheets.old_note(1985), wide_sheets.old_note(2005)
    assert early.startswith(" The document is of 1985:") and "a text of 1985 names no e-mail" in early and "no computer wrote it" in early and "1972" not in early
    assert late.startswith(" The document is of 2005:") and late.endswith("of that year or earlier.") and "computer" not in late and "e-mail" not in late
    assert wide_sheets.old_note(1989) != wide_sheets.old_note(1990).replace("1990", "1989") and "(" not in wide_sheets.old_note(1990)
    years = {"in_aadhaar": 2010, "fr_rpps_adeli": 2010, "mx_ine_voter_card": 2014, "pharmacogenetic_or_hla_type": 2005}
    assert all(wide_sheets.FIRST_YEARS[type_id] == year == wide_sheets.first_year(type_id) for type_id, year in years.items())
    assert len(wide_sheets.FIRST_YEARS) == 35  # item S8 of batch 5: four more types (test_an_old_sheet_holds_no_type_format_cue_or_currency_of_a_later_year)
