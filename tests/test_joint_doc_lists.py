"""Joint tests of package doc-lists (wave 3 of build round 5) and of package lists-2 (the step before gate G4): what the document lists
of taxonomy.py promise, checked on the code of the other packages (the sheet builder, the makers, the writer checks) and on tables that
another package fills. They may be red inside the step; the lead runs them at the gate. No network, no model call.

What waited for package sampler-2 in the step before gate G4 and is green since its changes:
- test_the_twin_of_a_long_access_code_is_a_batch_a_lot_or_a_form_number (decision 14: the wording of taxonomy.TWINS["access_code_long"],
  with the same name in wide_sheets.LOOKALIKE and wide_sheets.TWIN_LABELS);
- test_a_file_of_fixed_width_records_does_not_tell_the_mask (item B2)."""

import re
from collections import Counter

import pytest

from piily.synth import taxonomy

# Proposal M10 (package doc-lists, task 3): entity type -> the kind of look-alike that stands beside it without a label. The kinds are
# those of wide_sheets.LOOKALIKES, and wide_sheets.TWIN_LABELS gives the field label of each (the two tables landed in the fix round
# of wave 3: the labels first, then the entries). The twin of a long access code is older (wave 2) and has its own test below.
TWINS_OF_M10 = {
    "account_or_user_id_uuid": "request id of a system (a UUID, not the id of a person)",
    "oauth_client_secret": "client id or publishable key of an application (public by design, not a secret)",
    "pem_private_key_escaped_one_line": "fingerprint of a certificate or of a public key (not a key)",
    "basic_auth_encoded": "encoded block of ordinary data (Base64 of a page cursor or a setting, not a secret)",
    "biometric_template_encoded_short": "encoded block of ordinary data (Base64 of a page cursor or a setting, not a secret)",
    "medical_device_serial_or_udi": "model or lot number of a medical device (the same for every device of the model, not a serial number)",
}


@pytest.fixture(scope="module")
def plan_sheets():
    """A plan of 300 sheets (rule C6 of the build: 50 per language) with the lists of the working tree."""
    from piily.synth import wide_sheets

    return wide_sheets.build_sheets("wide_joint_doc_lists", 50, 61)


def test_the_look_alike_kinds_of_m10_exist_and_the_twins_name_them():
    from piily.synth import wide_sheets

    assert set(TWINS_OF_M10) <= set(taxonomy.ENTITY) and set(TWINS_OF_M10.values()) <= set(wide_sheets.LOOKALIKE)
    assert taxonomy.TWINS == {"access_code_long": taxonomy.TWINS["access_code_long"], **TWINS_OF_M10}
    assert set(wide_sheets.TWIN_LABELS) == set(taxonomy.TWINS.values())


def test_the_twin_of_a_long_access_code_is_a_batch_a_lot_or_a_form_number():
    """Decision 14 of the lead at gate G3. The twin was "record or batch number of 9 digits": in 2 of 2 documents of the live smoke
    the writer made it the file number of the person ("Mon dossier est le 661-271-726", "Your record 635.574.647"), so a number of
    the person stood without a label. The new kind names a batch, a lot or a form and no record. Engineer b of package sampler-2
    changes the name in taxonomy.TWINS and in the two tables of the sheet builder in one write."""
    from piily.synth import wide_sheets

    twin = taxonomy.TWINS["access_code_long"]
    assert twin in wide_sheets.LOOKALIKE and twin in wide_sheets.TWIN_LABELS
    assert "9 digits" in twin and re.search(r"\b(batch|lot|form)\b", twin) and not twin.startswith("record"), twin


def test_the_floors_of_the_legal_document_types_are_there():
    """Package legal-dates adds the two document types of legal citations at 1% each (decision D40); the pin of
    tests/test_taxonomy.py::test_the_floors_of_label_space_v2 takes them when they are there."""
    assert taxonomy.DOCUMENT_FLOORS["legal_case_law_opinion"] == taxonomy.DOCUMENT_FLOORS["legal_citation_rows"] == 0.01
    assert len(taxonomy.DOCUMENT_FLOORS) == 7  # with the floor of the article master file (engineer a of package sampler-2, step before gate G4)


def test_a_plan_with_the_lists_of_round_5_passes_the_checks_of_the_writer(plan_sheets):
    """Every sheet of a small plan passes the sheet checks of the writer, and the plan holds the types on the document types that
    package doc-lists listed them on: the makers serve them there on the real field labels (rule C11)."""
    from piily.synth import wide_write

    for sheet in plan_sheets:
        wide_write.check_sheet(sheet)
        wide_write.check_sheet_cues(sheet)
        wide_write.writer_prompt(sheet)
    round_5 = {(document_id, entity_id) for entity_id, documents in taxonomy._ALSO_LISTED_ROUND_5.items() for document_id in documents}
    held = Counter((sheet.document_type.removesuffix("_pdf_text"), value.entity_type) for sheet in plan_sheets for value in sheet.values if value.pieces)
    assert len(round_5 & set(held)) >= 25, len(round_5 & set(held))


def test_a_ticket_of_a_train_or_a_coach_has_an_order_number_beside_it(plan_sheets):
    """taxonomy.LABELLED_TWINS (proposal M10): only the cue tells the ticket number from the number of the order."""
    from piily.synth import wide_sheets

    with_ticket = [sheet for sheet in plan_sheets if any(value.pieces and value.entity_type == "rail_or_bus_ticket_number" for value in sheet.values)]
    for sheet in with_ticket:
        twins = wide_sheets.labelled_twins("rail_or_bus_ticket_number", sheet.country, sheet.lang)  # the order number, or its stand-in
        assert not twins or any(value.pieces and value.entity_type in twins for value in sheet.values), sheet.id


def test_a_file_of_fixed_width_records_does_not_tell_the_mask():
    """Answer A5 and decision B2 of the lead: the layout fixed_width has a document type whose sheets hold no masked value. Open after
    the fix round of wave 3. The article master file listed two types that are not masked (the supplier and the country of origin)
    and needs six values; its other columns (article number, EAN, price, stock, weight, group of goods) are no entity types. The
    sheet builder must count them as plain numbers of the file, or the file lists more types that are not masked: package
    legal-dates built the first, measured it and took it out again, because the plan then also needs a steer of the supply (its
    script and numbers: results/logs/v2_build/legal-dates/fix/b2_article_file.py). Engineer a of package sampler-2 built it in the
    step before gate G4 (item a4): the numbers of the columns without a label (wide_sheets.MESSAGE_NUMBERS) and a document floor
    (taxonomy.DOCUMENT_FLOORS). The list of the file did not change."""
    from piily.synth import wide_sheets

    article = taxonomy.DOCUMENT["retail_article_master_file"]
    assert set(article.entity_types) == {"company_name", "country"} and article.no_person and article.layout == "fixed_width"
    assert not any(taxonomy.masked_by_default(taxonomy.ENTITY[entity_id].label_class) for entity_id in article.entity_types)
    assert all("fixed_width" in wide_sheets._layouts_with_plain_sheets(lang) for lang in taxonomy.LANGUAGE_COUNTRIES)


# Fix round of wave 3: document type -> the number that each of its sheets holds (taxonomy.MUST_HOLD).
OWN_NUMBER = {
    "banking_swift_mt103": "transaction_reference", "health_lab_report": "order_accession_specimen_or_report_number",
    "health_pathology_report": "order_accession_specimen_or_report_number", "health_genetic_report": "order_accession_specimen_or_report_number",
    "health_radiology_report": "imaging_study_identifier",
}


@pytest.mark.parametrize("document_id", sorted(OWN_NUMBER))
def test_every_sheet_of_a_message_or_a_report_holds_its_own_number(document_id):
    """Field 20 of an MT103 is mandatory (a writer that gets no reference writes one that no span covers), and a report of a laboratory
    or of an imaging study carries its own number. Measured before on the drafts that the sheet builder would use: 16 of 350 MT103
    drafts held no reference, 739 of 805 drafts of a lab report no number of the report. Needs the makers of package health-ids on
    the real field labels."""
    import random

    from piily.synth import train_sheets, wide_sheets

    pools, document, number, complete = train_sheets.load_pools(), taxonomy.DOCUMENT[document_id], OWN_NUMBER[document_id], 0
    for country, lang in (("US", "en"), ("FR", "fr"), ("ES", "es"), ("DE", "de"), ("IT", "it"), ("BR", "pt")):
        rng, quota = random.Random(f"{document_id} {country}"), wide_sheets.Quota.of(lang, 50, {})
        assert number in wide_sheets._sheet_types(document_id, country, lang), country
        for target in wide_sheets._sheet_types(document_id, country, lang):
            for _ in range(4):
                draft = wide_sheets._Draft(rng, quota, country, document, "named", pools[country], rng.choice(wide_sheets._age_options(rng, document)))
                if draft.add(target, draft.first_owner(target)):
                    draft.fill()
                    if draft.complete():
                        complete += 1
                        assert number in {value.type_id for value in draft.values}, (country, target)
    assert complete >= 80, complete


# Package lists-2 (decision 8 of the lead at gate G3): the document types that got a named date beside the birth date
# (tests/test_taxonomy.py: NAMED_DATE).
WITH_A_NAMED_DATE = ("health_intake_form", "gambling_account_kyc", "public_id_application", "banking_loan_application", "health_fhir_bundle",
                     "software_xml_message", "police_custody_record")


@pytest.mark.parametrize("document_id", WITH_A_NAMED_DATE)
def test_a_sheet_with_a_birth_date_holds_the_named_date_of_its_document_type(document_id):
    """A birth date as the only date of a sheet teaches that a date is a birth date. Measured before the lists changed, on the fixture
    of tests/test_wide_sheets.py: 118 of 520 sheets with a birth date held no other date, 114 of them on document types that listed
    none. The sheet builder gives such a sheet a date of its list (_Draft: the step after the fill), so the list entry is enough
    where a maker serves the date: measured on these drafts with the new lists, 215 of 216 to 216 of 216 per document type. Needs
    the makers of the dates on the real field labels."""
    import random

    from piily.synth import train_sheets, wide_sheets

    pools, document, other_dates, complete, with_a_date = train_sheets.load_pools(), taxonomy.DOCUMENT[document_id], set(taxonomy.FAMILIES["DATE"]), 0, 0
    for country, lang in (("US", "en"), ("FR", "fr"), ("ES", "es"), ("DE", "de"), ("IT", "it"), ("BR", "pt")):
        rng, quota = random.Random(f"{document_id} {country}"), wide_sheets.Quota.of(lang, 50, {})
        births = [type_id for type_id in wide_sheets._sheet_types(document_id, country, lang) if taxonomy.ENTITY[type_id].label_class == "DATE_OF_BIRTH"]
        assert births, country
        for target in births:
            for _ in range(6):
                draft = wide_sheets._Draft(rng, quota, country, document, "named", pools[country], rng.choice(wide_sheets._age_options(rng, document)))
                if draft.add(target, draft.first_owner(target)):
                    draft.fill()
                    if draft.complete():
                        complete += 1
                        with_a_date += any(taxonomy.ENTITY[value.type_id].label_class in other_dates for value in draft.values)
    assert complete >= 30 and with_a_date >= 0.95 * complete, (complete, with_a_date)
