"""Joint tests of package sampler (build round 5, wave 2): what the sheet builder shows once the other packages of the wave are in
place and the label run of the lead has given the new entity types their field labels. They may be red in the wave (rule C10).

Needs: makers-ids (the generic types that fill a language; the visa page), makers-codes (the long access code, the e-mail address in
words), records-bank (the MT940 and BAI2 files and their floors), pools-health (the pools of SUBSTANCE_USE). No network, no model call.
"""

import random
from collections import Counter

import pytest

from piily.synth import makers, taxonomy, train_sheets, wide_sheets, wide_write
from piily.synth.makers import contact, registry_finance

LANGUAGE = {country: lang for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}


@pytest.fixture(scope="module")
def sheets() -> list:
    return wide_sheets.build_sheets("joint_sampler", 50, 21)  # 300 sheets (rule C6)


def draft_of(document_id: str, country: str, seed: int) -> wide_sheets._Draft:
    document = taxonomy.DOCUMENT[document_id]
    ages = wide_sheets._age_options(random.Random(seed), document)[0]
    return wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of(LANGUAGE[country], 100, {}), country, document, "named", train_sheets.load_pools()[country], ages)


def test_only_the_amount_has_no_sheet_value_after_wave_2():
    """The pin NO_SHEET_VALUE of tests/test_wide_sheets.py after the wave: makers-ids serves DRIVING_LICENCE_NUMBER in es, RESIDENCE_PERMIT
    in de and it and SOCIAL_SECURITY_NUMBER in it; pools-health serves SUBSTANCE_USE. Only AMOUNT (annotator) has no sheet value."""
    for lang in taxonomy.LANGUAGE_COUNTRIES:
        served = {taxonomy.ENTITY[type_id].label_class for type_id in wide_sheets.served_types(lang)}
        assert set(taxonomy.CLASS) - served == {"AMOUNT"}, (lang, sorted(set(taxonomy.CLASS) - served))


def test_a_small_plan_holds_every_new_class_but_the_thin_one(sheets):
    """300 sheets: each of the 16 classes that label space v2 added has a sheet value, SUBSTANCE_USE too (pools-health). BIOMETRIC_ID
    stands on one document type until the document lists of wave 3 and may be missing."""
    seen = {piece.label_class for sheet in sheets for value in sheet.values for piece in value.pieces}
    new = {"NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "BIOMETRIC_ID", "TRAVEL_BOOKING_REFERENCE", "PLACE_OF_BIRTH", "HEALTH_CONDITION", "MEDICATION",
           "MEDICAL_PROCEDURE", "MEDICAL_TEST_RESULT", "GENETIC_DATA", "MENTAL_HEALTH", "SUBSTANCE_USE", "MEDICAL_CODE", "REGION_OR_COUNTRY", "TIMESTAMP"}
    assert new - seen <= {"BIOMETRIC_ID"}, sorted(new - seen)
    for sheet in sheets:
        wide_write.check_sheet(sheet)


def test_the_zone_of_a_visa_stands_on_the_visa_page():
    """The visa count of test_the_plan_of_the_full_set: makers-ids moves the zone of a visa from the scan of a passport to its own
    document type. A sheet of the visa page holds the zone; a sheet of the passport scan does not."""
    assert "mrz_td2_or_visa" in taxonomy.DOCUMENT["immigration_visa_page_scan"].entity_types
    assert "mrz_td2_or_visa" not in taxonomy.DOCUMENT["immigration_passport_scan"].entity_types
    held = 0
    for country in ("GB", "FR", "ES", "DE", "IT", "PT"):
        for seed in range(10):
            draft = draft_of("immigration_visa_page_scan", country, seed)
            if draft.add("mrz_td2_or_visa", draft.first_owner("mrz_td2_or_visa"), again=True):
                draft.fill()
                held += draft.complete()
    assert held >= 20, held


def test_the_keys_of_the_twin_tables_are_entity_types_and_the_long_code_has_its_twin():
    """taxonomy.TWINS and LABELLED_TWINS name entity types that exist (the table check of the sheet builder leaves the keys out, so that
    a type of another package of the wave can come later). Every sheet with a long access code (makers-codes) holds its twin without
    a label: a record number of 9 digits, never in the groups 3-2-4."""
    assert set(taxonomy.TWINS) | set(taxonomy.LABELLED_TWINS) <= set(taxonomy.ENTITY)
    assert all(wide_sheets.served_types(lang).get("access_code_long") for lang in taxonomy.LANGUAGE_COUNTRIES)
    documents = [document.id for document in taxonomy.DOCUMENT_TYPES if "access_code_long" in document.entity_types]
    assert documents
    checked = 0
    for document_id in documents[:6]:
        for country in ("GB", "FR", "DE"):
            for seed in range(8):
                draft = draft_of(document_id, country, seed)
                if not draft.add("access_code_long", draft.first_owner("access_code_long"), again=True):
                    continue
                draft.fill()
                draft.add_twins()
                sheet = draft.sheet("s", frozenset())
                twins = [value for value in sheet.values if not value.pieces and value.entity_type == "access_code_long"]
                assert twins and all(value.name.startswith(wide_sheets.NINE_DIGIT_NAME) and sum(char.isdigit() for char in value.text) == 9 for value in twins)
                checked += 1
    assert checked >= 20, checked


def test_the_bank_statement_files_hold_plain_numbers_and_have_a_floor():
    """records-bank adds the MT940 statement and the BAI2 file as files of a fixed syntax of the banking domain, each with a floor
    (taxonomy.DOCUMENT_FLOORS). Their sheets hold 3 or more numbers without a label (the statement number of :28C:, a control total)."""
    for document_id in ("banking_mt940_statement", "banking_bai2_file"):
        assert document_id in registry_finance.SYNTAX_FILES and wide_sheets.MESSAGE_NUMBER_COUNTS[document_id] == (3, 8)
        assert taxonomy.DOCUMENT_FLOORS[document_id] > 0
        assert len(wide_sheets.MESSAGE_NUMBERS[document_id]) >= 3  # the plain numbers of this message type (the fix round keyed the table by document type)
        built = 0
        for seed in range(30):
            draft = draft_of(document_id, "GB", seed)
            draft.fill()
            if draft.complete():
                draft.add_message_numbers()
                sheet = draft.sheet("s", frozenset())
                wide_write.check_sheet(sheet)
                assert sum(1 for value in sheet.values if not value.pieces) >= 3, (document_id, seed)
                built += 1
        assert built >= 8, (document_id, built)
    wide_sheets.check_document_floors(taxonomy.DOCUMENT_FLOORS)


def test_an_email_address_in_words_is_shown_on_real_sheets(sheets):
    """makers-codes gives the e-mail types the format "written in words" on speech layouts, letters, e-mails and prose. The sheet builder
    reads the name of the format from the maker and shows the sheet variation spelled_out_email."""
    assert wide_sheets.EMAIL_IN_WORDS == contact.IN_WORDS
    shown = Counter()
    for seed in range(300):
        draft = draft_of("support_call_transcript", "GB", seed)
        if draft.add("email_address_personal", draft.first_owner("email_address_personal"), again=True):
            sheet = draft.sheet("s", frozenset())
            value = next(value for value in sheet.values if value.entity_type == "email_address_personal")
            assert ("spelled_out_email" in sheet.sheet_variations) == ("@" not in value.text), (seed, value.text)
            shown["@" not in value.text] += 1
    assert shown[True] >= 3 and shown[False] >= 100, shown


def test_the_labelled_twin_of_a_civil_record_is_served_in_its_countries():
    """taxonomy.LABELLED_TWINS: the number of a civil record gets the file number of a court beside it. The civil record has makers in
    FR, MX, DE and IT; the court file number in US and DE only (gate G2: 20 of 26 sheets with a civil record got no neighbour). The
    draw skips a twin that no maker serves (the spec), so the sheet builder takes the file number of an authority, of the same
    class, where the court file number has no maker or no value that fits the document (wide_sheets.TWIN_STAND_INS). Wave 3 (package
    legal-dates): France and Mexico have a court file number; Italy has only the form of the courts of the European Union, which a
    registry office does not name, so its sheets take the stand-in. No country with a civil record is without a neighbour."""
    twin = taxonomy.LABELLED_TWINS["civil_registry_record_number"]
    assert twin == "court_case_number" and taxonomy.ENTITY[wide_sheets.TWIN_STAND_INS[twin]].label_class == taxonomy.ENTITY[twin].label_class
    without, with_twin = set(), {}
    for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        for country in countries:
            if makers.serves("civil_registry_record_number", country, lang):
                neighbours = wide_sheets.labelled_twins("civil_registry_record_number", country, lang)
                if neighbours:
                    with_twin[country] = neighbours[0]
                else:
                    without.add(country)
    assert not without and with_twin == dict.fromkeys(("FR", "MX", "DE", "IT"), "court_case_number"), with_twin
    assert wide_sheets.labelled_twins("civil_registry_record_number", "IT", "it") == ("court_case_number", "authority_file_number")
    held = 0
    for country, neighbour in (("FR", "court_case_number"), ("DE", "court_case_number"), ("MX", "court_case_number"), ("IT", "authority_file_number")):
        for seed in range(8):
            draft = draft_of("public_birth_certificate", country, seed)
            if draft.add("civil_registry_record_number", draft.first_owner("civil_registry_record_number"), again=True):
                draft.fill()
                assert neighbour in {value.type_id for value in draft.values}, (country, seed)
                held += 1
    assert held >= 12, held
