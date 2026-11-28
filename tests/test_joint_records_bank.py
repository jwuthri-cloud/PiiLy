"""Joint tests of package records-bank (build round 5, wave 2; rule C10): what needs the sheet builder of package sampler (the floors of
taxonomy.DOCUMENT_FLOORS, the plain numbers of a bank message) or the label run of the lead (the label lists of the pool). The lead runs
them at gate G2. The tests of the makers alone are in tests/test_makers_registry_finance.py.
"""

import collections
import math
import re

import pytest
from test_makers_registry_finance import BAI2, MT103, MT940, NEW_TYPES, table_tags

from piily.synth import date_shapes, taxonomy, wide_sheets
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
        for value in sheet.values:
            if value.pieces:
                assert value.cue in table_tags(sheet.document_type), (sheet.id, value.entity_type, value.cue)


def test_a_statement_and_a_bai2_file_hold_their_account_and_three_plain_numbers(plan):
    """Decision D40, B1, B2 and B4: the account of the statement stands under :25: (an account of a BAI2 file in a record 03) and is
    BANK_ACCOUNT; the sheet holds 3 or more numbers without a label (the statement number of :28C:, a sequence number, a control total),
    which package sampler gives; the reference of field :20: is on every statement."""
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
