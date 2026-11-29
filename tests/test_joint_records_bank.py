"""Joint tests of package records-bank (build round 5, wave 2; rule C10): what needs the sheet builder of package sampler (the floors of
taxonomy.DOCUMENT_FLOORS, the plain numbers of a bank message) or the label run of the lead (the label lists of the pool). The lead runs
them at gate G2. The tests of the makers alone are in tests/test_makers_registry_finance.py.
"""

import collections
import math
import re

import pytest
from test_makers_registry_finance import BAI2, MT103, MT940, NEW_TYPES, table_tags

from piily.synth import date_shapes, taxonomy, wide_sheets, wide_write
from piily.synth.makers import common, registry_finance

TEST_FLOOR = 0.04  # of the sheets of a language, in place of 0.009 and 0.005: a plan of 300 sheets then holds 2 sheets of each type per language
# The floors of the document types of case law (package legal-dates, wave 3) stay out of the test plans: the floors of a plan sum to 10% at most.
OTHER_FLOORS = {document_id: share for document_id, share in taxonomy.DOCUMENT_FLOORS.items() if not document_id.startswith("legal_")}
PER_LANGUAGE = 50  # rule C6: a plan of a package has 300 sheets at most
LANGUAGES = tuple(taxonomy.LANGUAGE_COUNTRIES)


@pytest.fixture(scope="module")
def plan():
    """A plan of 300 sheets with a test floor for the two bank document types of this package."""
    patch = pytest.MonkeyPatch()
    patch.setattr(taxonomy, "DOCUMENT_FLOORS", {**OTHER_FLOORS, MT940: TEST_FLOOR, BAI2: TEST_FLOOR})
    try:
        return wide_sheets.build_sheets("joint_records_bank", PER_LANGUAGE, 5)
    finally:
        patch.undo()


@pytest.fixture(scope="module")
def transfers():
    """A plan of 300 sheets with a test floor for the MT103 (its floor of 0.3% gives 0 or 1 sheet in 300; the floors of a plan sum to
    10% at most, so the type has a plan of its own)."""
    patch = pytest.MonkeyPatch()
    patch.setattr(taxonomy, "DOCUMENT_FLOORS", {**OTHER_FLOORS, MT103: TEST_FLOOR})
    try:
        return [sheet for sheet in wide_sheets.build_sheets("joint_records_bank_mt103", PER_LANGUAGE, 5) if sheet.document_type == MT103]
    finally:
        patch.undo()


def test_the_two_travel_and_biometric_classes_have_three_served_types_in_each_language():
    """Decision D41: a class with a floor of its own needs several types, else one type gives all its values."""
    for lang in LANGUAGES:
        served = collections.Counter(taxonomy.ENTITY[type_id].label_class for type_id in wide_sheets.served_types(lang))
        assert served["TRAVEL_BOOKING_REFERENCE"] >= 3 and served["BIOMETRIC_ID"] >= 3, (lang, served["TRAVEL_BOOKING_REFERENCE"], served["BIOMETRIC_ID"])


def test_the_floors_of_the_bank_messages_are_those_of_decision_d40():
    assert taxonomy.DOCUMENT_FLOORS[MT940] == 0.009 and taxonomy.DOCUMENT_FLOORS[BAI2] == 0.005 and taxonomy.DOCUMENT_FLOORS[MT103] == 0.003
    for lang in LANGUAGES:  # a sheet of both types can be built in every language: the floor of a language is a share of its sheets
        assert {MT940, BAI2} <= set(wide_sheets.document_types_of(lang)), lang


def test_a_plan_with_a_test_floor_holds_sheets_of_both_new_document_types(plan):
    held = collections.Counter((sheet.lang, sheet.document_type) for sheet in plan)
    most = math.ceil(wide_sheets.FLOOR_CAP * TEST_FLOOR * PER_LANGUAGE)
    for lang in LANGUAGES:
        for document_type in (MT940, BAI2):
            assert 1 <= held[lang, document_type] <= most, (lang, document_type, held[lang, document_type])


def test_every_cue_of_a_bank_message_sheet_is_a_tag_of_its_table(plan):
    """Decision D23: a file of a fixed syntax shows every value of the sheet under a tag of its syntax, never under a form label."""
    messages = [sheet for sheet in plan if sheet.document_type in (MT103, MT940, BAI2)]
    assert len(messages) >= 2 * 2 * len(LANGUAGES)
    for sheet in messages:
        # the line of blocks 1 and 2 of a SWIFT message stands under the tag that its maker gives (item M1 of batch 5)
        own = set(registry_finance.MAKER_TAGS.get(registry_finance.SYNTAX_FILES[sheet.document_type], ()))
        assert own == ({"{1:"} if sheet.document_type in registry_finance.SWIFT_HEADERS else set()), sheet.document_type
        for value in sheet.values:
            if value.pieces:
                assert value.cue in table_tags(sheet.document_type) | own, (sheet.id, value.entity_type, value.cue)
                assert (value.cue in own) == (value is sheet.values[0] and sheet.document_type in registry_finance.SWIFT_HEADERS), (sheet.id, value.cue)


def test_a_statement_and_a_bai2_file_hold_their_account_and_three_plain_numbers(plan):
    """Decision D40, B1, B2 and B4: the account of the statement stands under :25: (an account of a BAI2 file in a record 03) and is
    BANK_ACCOUNT; the sheet holds 3 or more numbers without a label (the statement number of :28C:, a sequence number, a control total),
    which package sampler gives; the reference of field :20: is on every statement."""
    seen_references = 0
    for document_type, account_tag in ((MT940, ":25:"), (BAI2, "03")):
        sheets = [sheet for sheet in plan if sheet.document_type == document_type]
        for sheet in sheets:
            labelled, plain = [value for value in sheet.values if value.pieces], [value for value in sheet.values if not value.pieces]
            accounts = [value for value in labelled if value.cue == account_tag]
            assert accounts and all(value.pieces[-1].label_class == "BANK_ACCOUNT" for value in accounts), sheet.id
            assert len(plain) >= 3, (sheet.id, len(plain))
            assert len(labelled) >= taxonomy.MIN_SHEET_VALUES["fixed_width"], (sheet.id, len(labelled))
            if document_type == MT940:
                assert len(accounts) == 1 and [value for value in labelled if value.cue == ":20:" and value.entity_type == "transaction_reference"], sheet.id
                # Item M2 of batch 5 (pilot 5: 8 of 24 MT940 texts invented a second "//" reference; 4 of 4 that reached the reviewer
                # were rejected): the sheet gives one bank reference at most, and its name says that one :61: line takes it
                bank_references = [value.name for value in plain if "//" in value.name]
                assert len(bank_references) <= 1 and all(name.startswith("bank reference of one entry (the code after // on one :61: line only)") for name in bank_references), sheet.id
                seen_references += len(bank_references)
    assert seen_references >= len(LANGUAGES)
    # the notes of the statement say the same to the writer (package taxonomy)
    notes = wide_write.writer_notes(taxonomy.DOCUMENT[MT940].notes)
    # final step, item 4 (pilot 5b: 10 of 10 MT940 rejects sat on the reference after the transaction code of a :61: line, where the
    # notes said "every other :61: line ends after its own reference"; Sonnet 6 of 15 accepted): NONREF unless the sheet gives one
    assert ("'//' and a reference of the bank stand only on the :61: line that takes the bank reference of the sheet, and no line has '//' when the sheet gives "
            "no bank reference. The reference right after the transaction code of a :61: line is NONREF, unless the sheet gives a reference for that line: "
            "never copy a value of :20: or :86: there, and never make a reference up.") in notes
    assert "ends after its own reference" not in notes
    assert "a transaction code such as NTRF, a reference)" in notes and "then // and the reference of the bank" not in taxonomy.DOCUMENT[MT940].notes


# What the first sentences of the notes of both message types tell the writer (package taxonomy owns the wording)
SWIFT_HEADER_NOTE = ("The message starts with the line", "that the sheet gives whole (its text starts with {1:F01): copy it as the first line, then {4: opens the",
                     "Write no other", "and no bank code in a")


def swift_message(sheet) -> str:
    """A message that follows the sheet: the header line of the sheet first, then block 4 with each other value under its tag (a
    plain number on a line of its own)."""
    header, *others = sheet.values
    return header.text + "{4:\n" + "\n".join(f"{value.cue}{value.text}" for value in others) + "\n-}"


def test_the_sheet_of_a_swift_message_gives_the_header_line_and_code_labels_its_two_bank_codes(plan, transfers):
    """Item M1 of batch 5 (pilot 5: MT103 1 of 22 and MT940 3 of 24 accepted; 39 of 42 rejects came from the header: 32 texts glued a
    bank code of the sheet into block 1, 7 invented a sender code). The sheet asked for block 1 and gave no bank code for it. Every
    sheet of the two message types now gives the line of blocks 1 and 2 whole, as its first value (package makers:
    registry_finance.swift_header; package sheets: _Draft.add_swift_header): the bank codes of the sender and of the receiver are
    its two pieces, BANK_ROUTING_CODE. The label code gives each code its span inside the copy of the line (package writer), the
    glue check is as before, and the notes of both document types tell the writer to copy the line (package taxonomy)."""
    messages = [sheet for sheet in plan if sheet.document_type == MT940] + transfers
    held = collections.Counter(sheet.document_type for sheet in messages)
    assert held[MT940] >= len(LANGUAGES) and held[MT103] >= len(LANGUAGES), held
    assert registry_finance.SWIFT_HEADERS == {MT103: "103", MT940: "940"} and registry_finance.SWIFT_HEADER_TYPE == "bic_swift"
    for sheet in messages:
        header = sheet.values[0]
        assert [value.key for value in sheet.values if value.cue == registry_finance.SWIFT_HEADER_TAG or value.format == registry_finance.SWIFT_HEADER_FORMAT] == [header.key], sheet.id
        assert not [value.name for value in sheet.values if "basic header" in value.name], sheet.id  # no plain number asks for block 1
        message = registry_finance.SWIFT_HEADERS[sheet.document_type]
        assert re.fullmatch(rf"\{{1:F01[A-Z]{{6}}[A-Z0-9]{{2}}[A-Z]XXX\d{{10}}\}}\{{2:I{message}[A-Z]{{6}}[A-Z0-9]{{2}}XXXXN\}}", header.text) and len(header.text) == 50, (sheet.id, header.text)
        assert (header.entity_type, header.name, header.cue, header.format) == ("bic_swift", taxonomy.ENTITY["bic_swift"].name, "{1:", registry_finance.SWIFT_HEADER_FORMAT)
        assert [(piece.start, piece.end, piece.label_class, piece.entity_type) for piece in header.pieces] == [
            (6, 14, "BANK_ROUTING_CODE", "bic_swift"), (36, 44, "BANK_ROUTING_CODE", "bic_swift")], sheet.id
        assert header.match == "every_occurrence" and header.block is None and not header.insert and header.person is None and header.required, sheet.id
        sender, receiver = header.text[6:14], header.text[36:44]
        assert sender != receiver and not [value.text for value in sheet.values[1:] if sender in value.text.upper() or receiver in value.text.upper()], sheet.id
        wide_write.check_sheet(sheet)
        text = swift_message(sheet)
        found = wide_write.label(text, sheet, {})
        codes = {(span.start, span.end): kind for span, kind in found.items() if span.label == "BANK_ROUTING_CODE"}
        assert codes.get((6, 14)) == codes.get((36, 44)) == "bic_swift", (sheet.id, codes)
        wide_write.check_labels(text, sheet, found, ())
        # a header of the writer's own with a bank code of the sheet in it still rejects (the glue check is unchanged)
        own = text.replace("{4:", f"{{3:{{108:{sender}X}}}}{{4:", 1)
        with pytest.raises(wide_write.Rejected, match="value glued to a word: bic_swift"):
            wide_write.check_labels(own, sheet, wide_write.label(own, sheet, {}), ())
    for document_type in (MT103, MT940):
        notes = taxonomy.DOCUMENT[document_type].notes
        shown = wide_write.writer_notes(notes)
        places = [shown.find(words) for words in SWIFT_HEADER_NOTE]
        assert places[0] == 0 and -1 not in places and places == sorted(places) and places[-1] < shown.index("Tagged fields"), (document_type, places)


def test_the_label_run_gave_the_new_types_their_labels():
    """The makers of the new types take the field labels of their formats (registry_finance.FORMS). The label lists of the pool serve the
    cue check of the writer side (wide_write.pool_labels): they hold the new types after the label run of gate G2 (rule C11)."""
    for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        for entity_type_id in NEW_TYPES:
            for country in countries:
                assert common.field_labels(entity_type_id, lang, country), (entity_type_id, lang, country)


def test_no_bank_message_holds_a_date_of_the_sheet_and_code_reads_the_date_that_the_writer_writes(plan, transfers):
    """Decision D40, B3 and B4: the dates of a bank message are YYMMDD, the writer writes them and code labels them (date_shapes.BANK_DATE
    of package annotator-rules). Review of wave 2: every MT103 sheet gave the value date under :32A: in the date style of the sheet
    (22 of 22 sheets of three plans: "2022-12-01"), which the writer copies, and the code rule cannot read ":32A:2022-12-01"."""
    messages = [sheet for sheet in plan if sheet.document_type in (MT940, BAI2)] + transfers
    assert len(transfers) >= len(LANGUAGES) and {sheet.lang for sheet in transfers} == set(LANGUAGES)
    for sheet in messages:
        dated = [value for value in sheet.values if {piece.label_class for piece in value.pieces} & {"DATE", "TIMESTAMP", "DATE_OF_BIRTH"}]
        assert not dated, (sheet.id, [(value.cue, value.text) for value in dated])
    for line in (":32A:260815EUR1250,00", ":60F:C260815EUR1250,00", ":61:2608150815D250,00NTRFNONREF", "16,165,1500000,V,260815,,REF/"):
        found = date_shapes.BANK_DATE.search(line)
        assert found and next(group for group in found.groups() if group) == "260815", line
    assert not date_shapes.BANK_DATE.search(":32A:2026-08-15") and not date_shapes.BANK_DATE.search(":32A:15/08/2026EUR1250,00")


def test_the_accounts_of_the_bank_message_sheets_are_strings_of_the_message(plan, transfers):
    """Review of wave 2 (three plans: 58 of 85 IBANs of bank message sheets with spaces or in lower case, 3 accounts with "/"): on a
    sheet an IBAN of a bank message is unbroken and in capitals, no account holds "/" or "," (the signs of an account line and of a
    BAI2 record), and the account value has one piece, BANK_ACCOUNT (decision D40, B1)."""
    messages = [sheet for sheet in plan if sheet.document_type in (MT940, BAI2)] + transfers
    accounts = [(sheet.id, value) for sheet in messages for value in sheet.values if "BANK_ACCOUNT" in {piece.label_class for piece in value.pieces}]
    ibans = [value for _, value in accounts if registry_finance.IBAN_VALUE.fullmatch(value.text)]
    assert len(accounts) >= 3 * 2 * len(LANGUAGES) and len(ibans) >= len(accounts) // 2
    for sheet_id, value in accounts:
        assert not re.search(r"[/,a-z]", value.text), (sheet_id, value.cue, value.text)
        assert [piece.label_class for piece in value.pieces] == ["BANK_ACCOUNT"], (sheet_id, value.cue, value.text)
    assert not [value.text for value in ibans if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", value.text)]
