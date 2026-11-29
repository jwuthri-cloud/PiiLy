"""Tests of the writer side of the wide generator (src/piily/synth/wide_write.py). No network: the model calls are replaced."""

import json
import random
import sys
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest

from piily.synth import makers, taxonomy, wide_annotate, wide_render, wide_write, write
from piily.synth.wide_types import Block, Piece, PlainCell, SheetPerson, SheetValue, WideSheet, placeholder, write_sheets
from piily.synth.wide_write import Rejected
from piily.types import Doc, Span

PROSE, FORM, TABLE, TRANSCRIPT = "health_discharge_summary", "health_intake_form", "health_lab_report", "support_call_transcript"
JSON, XML, CSV = "health_fhir_bundle", "banking_iso20022_file", "research_survey_export"


def test_the_document_types_of_the_tests_have_their_layouts():
    layouts = [taxonomy.DOCUMENT[document_type].layout for document_type in (PROSE, FORM, TABLE, TRANSCRIPT, JSON, XML, CSV)]
    assert layouts == ["prose", "form", "table", "transcript", "json", "xml", "csv"]


def value(key: str, entity_type: str, text: str, labelled: str | None = None, **fields) -> SheetValue:
    """A sheet value whose labelled part is `labelled` (default: the whole text). labelled="" makes a look-alike."""
    labelled = text if labelled is None else labelled
    start = text.index(labelled)
    entity = taxonomy.ENTITY[entity_type]
    pieces = [Piece(start, start + len(labelled), entity.label_class, entity_type)] if labelled else []
    return SheetValue(key, entity_type, entity.name, text, pieces, fields.pop("match", entity.match), "test", **fields)


def sheet(values: list[SheetValue], blocks: list[Block] = (), document_type: str = PROSE, words: int = 60, **fields) -> WideSheet:
    persons = [SheetPerson("Ginevra", "Bellandi", "F", "1984-05-02", "the patient")]
    fields.setdefault("date_style", "DD/MM/YYYY")
    fields.setdefault("key_language", "en")  # the language of the sheets of these tests; a sheet of a layout with keys needs it (D18)
    made = WideSheet("s1", "en", "GB", document_type, "claude-haiku-5-5", words, "2026-03-14", "a follow-up visit", persons, list(values), list(blocks), **fields)
    wide_write.check_sheet(made)
    return made


def labels(text: str, made: WideSheet, inserted: dict | None = None) -> list[tuple[str, str, str]]:
    return [(text[span.start:span.end], span.label, entity_type) for span, entity_type in wide_write.label(text, made, inserted or {}).items()]


NAME = value("V1", "person_full_name", "Ginevra Bellandi", person=0)
EMAIL = value("V2", "email_address_personal", "g.bellandi@posteo.example")
CVV = value("V3", "card_security_code", "CVV 482", "482")
SEX = value("V4", "gender_or_sex", "Sex: F", "F")
NUMBER = value("V5", "customer_number", "14999622", cue="Customer no.")
ORDER = value("V6", "order_invoice_ticket_number", "PO-128657", "")
STREET = value("V7", "street_address_line", "14 Harrow Lane")


# ---------- label ----------

def test_every_occurrence_is_labelled_at_each_bounded_place():
    text = "Ginevra Bellandi wrote. Reply to Ginevra Bellandi."
    assert labels(text, sheet([NAME])) == [("Ginevra Bellandi", "PERSON_NAME", "person_full_name")] * 2


def test_a_value_inside_a_longer_word_has_no_label_and_is_missing():
    with pytest.raises(Rejected, match="value missing: customer_number"):
        wide_write.label("ref149996220 and x14999622", sheet([NUMBER]), {})


def test_a_value_glued_with_underscore_or_hyphen_is_labelled():
    text = "scan_14999622.pdf and id-14999622-a"
    assert [found[0] for found in labels(text, sheet([NUMBER]))] == ["14999622", "14999622"]


def test_a_value_at_the_text_end_and_start_is_labelled():
    text = "14999622 is the number 14999622"
    spans = list(wide_write.label(text, sheet([NUMBER]), {}))
    assert [(span.start, span.end) for span in spans] == [(0, 8), (len(text) - 8, len(text))]


def test_a_placed_value_is_labelled_only_inside_its_carrier():
    text = "Card check: CVV 482. Room 482 is free."
    made = sheet([CVV])
    found = wide_write.label(text, made, {})
    assert [(span.start, text[span.start:span.end], span.label) for span in found] == [(16, "482", "CARD_SECURITY_CODE")]
    with pytest.raises(Rejected, match="placed value outside its carrier: card_security_code"):
        wide_write.check_labels(text, made, found, ())


def test_a_placed_value_of_an_annotated_class_may_stand_again():
    text = "Sex: F\nBlock F, second floor."
    made = sheet([SEX])
    found = wide_write.label(text, made, {})
    assert [(span.start, span.label) for span in found] == [(5, "GENDER")]
    wide_write.check_labels(text, made, found, ())  # the annotator pass decides about the second "F"


def test_a_carrier_phrase_at_the_start_of_a_sentence_has_a_capital():
    drug = value("V8", "medication_name", "takes diazepam when anxious", "diazepam")
    assert labels("History: none. Takes diazepam when anxious, not daily.", sheet([drug])) == [("diazepam", "MEDICATION", "medication_name")]
    with pytest.raises(Rejected, match="value missing: medication_name"):
        wide_write.label("TAKES DIAZEPAM WHEN ANXIOUS", sheet([drug]), {})


def test_a_short_value_is_matched_as_placed_whatever_its_type():
    short = value("V8", "person_family_name", "Mrs Roy", "Roy")
    assert short.match == "every_occurrence" and wide_write.is_placed(short)
    text = "Mrs Roy called. Roy will call again."
    made = sheet([short])
    found = wide_write.label(text, made, {})
    assert [span.start for span in found] == [4]
    with pytest.raises(Rejected, match="placed value outside its carrier"):
        wide_write.check_labels(text, made, found, ())


def test_overlapping_values_keep_the_longer_span():
    login = value("V8", "login_name", "g.bellandi")
    text = "Login g.bellandi, mail g.bellandi@posteo.example"
    assert labels(text, sheet([login, EMAIL])) == [("g.bellandi", "USERNAME", "login_name"), ("g.bellandi@posteo.example", "EMAIL", "email_address_personal")]


def test_two_classes_on_the_same_characters_reject():
    town = value("V8", "city", "Florence")
    family = value("V9", "person_family_name", "Florence")
    with pytest.raises(Rejected, match="two labels for one string"):
        wide_write.label("Dear Florence,", sheet([town, family]), {})


def test_a_name_in_upper_case_and_title_case_is_labelled():
    lower = value("V1", "person_name_listed_form", "ginevra bellandi")
    text = "BELLANDI file: GINEVRA BELLANDI, signed Ginevra Bellandi, chat name ginevra bellandi"
    assert [found[0] for found in labels(text, sheet([lower]))] == ["GINEVRA BELLANDI", "Ginevra Bellandi", "ginevra bellandi"]


def test_a_name_in_lower_case_is_labelled_only_in_a_text_without_capitals():
    text = "so ginevra bellandi called again"
    with pytest.raises(Rejected, match="value missing"):
        wide_write.label(text, sheet([NAME]), {})
    assert labels(text, sheet([NAME], writer_variations=["speech_recognition_style"])) == [("ginevra bellandi", "PERSON_NAME", "person_full_name")]


def test_forms_get_the_label_of_the_first_piece():
    name = value("V1", "person_full_name", "Ginevra Bellandi", forms=["Ginevra", "G. Bellandi"])
    text = "Ginevra Bellandi came in. Ginevra was tired. Signed: G. Bellandi"
    assert labels(text, sheet([name])) == [("Ginevra Bellandi", "PERSON_NAME", "person_full_name"), ("Ginevra", "PERSON_NAME", "person_full_name"),
                                           ("G. Bellandi", "PERSON_NAME", "person_full_name")]


def test_a_value_with_several_pieces():
    entity = taxonomy.ENTITY["hostname_personal_device"]
    host = SheetValue("V8", entity.id, entity.name, "gbellandi-laptop.local", [Piece(0, 9, "USERNAME", "login_name"), Piece(10, 22, "HOSTNAME", entity.id)],
                      "every_occurrence", "test")
    assert labels("ping gbellandi-laptop.local", sheet([host])) == [("gbellandi", "USERNAME", "login_name"), ("laptop.local", "HOSTNAME", entity.id)]


def test_a_value_that_may_be_left_out_does_not_reject():
    optional = value("V8", "customer_number", "14999622", required=False)
    assert labels("Nothing here.", sheet([optional])) == []


def test_a_missing_lookalike_rejects():
    with pytest.raises(Rejected, match="value missing: order_invoice_ticket_number"):
        wide_write.label("Ginevra Bellandi", sheet([NAME, ORDER]), {})


def test_a_lookalike_inside_a_longer_string_is_present():
    """A look-alike has no label, so it needs no boundary: a writer puts 'v' before a version number."""
    version = value("V8", "ipv4_public", "10.9.10", "")
    assert labels("Ginevra Bellandi runs v10.9.10.", sheet([NAME, version])) == [("Ginevra Bellandi", "PERSON_NAME", "person_full_name")]


# ---------- insert ----------

TABLE_TEXT = "Name | Sex | Member no.\nGinevra Bellandi | F | 14999622"
BLOCK = Block("B1", "table", TABLE_TEXT, [Piece(24, 40, "PERSON_NAME", "person_full_name"), Piece(43, 44, "GENDER", "gender_or_sex"),
                                           Piece(47, 55, "CUSTOMER_ID", "customer_number")])
IN_BLOCK = [value("V1", "person_full_name", "Ginevra Bellandi", block="B1"), value("V4", "gender_or_sex", "F", block="B1"),
            value("V5", "customer_number", "14999622", block="B1")]


def test_block_pieces_keep_their_offsets_and_a_repeat_in_the_prose_is_matched():
    made = sheet(IN_BLOCK, [BLOCK], TABLE)
    written = f"Results for Ginevra Bellandi, F wing.\n{placeholder('B1')}\nEnd."
    text, inserted, placed, _ = wide_write.insert(written, made)
    assert text == f"Results for Ginevra Bellandi, F wing.\n{TABLE_TEXT}\nEnd."
    found = wide_write.label(text, made, inserted)
    assert [(text[span.start:span.end], span.label) for span in found] == [
        ("Ginevra Bellandi", "PERSON_NAME"), ("Ginevra Bellandi", "PERSON_NAME"), ("F", "GENDER"), ("14999622", "CUSTOMER_ID")]
    assert [span.start for span in found][2] == text.index("| F |") + 2  # the "F" of the prose has no label: no carrier


def test_an_inserted_text_of_several_lines_gets_the_indent_of_the_line_of_its_mark():
    key = SheetValue("V8", "pem_private_key", "PEM private key", "-----BEGIN-----\nMIIEvQ\n-----END-----",
                     [Piece(0, 15, "PRIVATE_KEY", "pem_private_key"), Piece(16, 22, "PRIVATE_KEY", "pem_private_key"), Piece(23, 36, "PRIVATE_KEY", "pem_private_key")],
                     "every_occurrence", "test", insert=True)
    text, inserted, placed, _ = wide_write.insert(f"tls:\n  key: |\n    {placeholder('V8')}\n  port: 443\n", sheet([key]))
    assert text == "tls:\n  key: |\n    -----BEGIN-----\n    MIIEvQ\n    -----END-----\n  port: 443\n"
    assert [text[span.start:span.end] for span in inserted] == ["-----BEGIN-----", "MIIEvQ", "-----END-----"]
    assert list(wide_write.label(text, sheet([key]), inserted)) == sorted(inserted)
    assert placed == [(18, 18 + len("-----BEGIN-----\n    MIIEvQ\n    -----END-----"))]
    block = Block("B1", "json", '{\n  "a": 1\n}', [])
    text, _, placed, _ = wide_write.insert(f'{{\n  "records": {placeholder("B1")}\n}}', sheet([], [block], JSON))
    assert text == '{\n  "records": {\n    "a": 1\n  }\n}' and text[slice(*placed[0])] == '{\n    "a": 1\n  }'  # a mark after a key: the indent of its line


def test_an_inserted_value_glued_to_a_word_keeps_its_label():
    token = value("V8", "generic_api_key", "82KwD6rQJM9UayY20948VGZiHXJnB8dE3xKJm8GA", insert=True)
    made = sheet([token])
    text, inserted, placed, _ = wide_write.insert(f"mysql -p{placeholder('V8')} -h db", made)
    assert [text[span.start:span.end] for span in wide_write.label(text, made, inserted)] == [token.text]


@pytest.mark.parametrize("written, reason", [
    ("No mark here.", "placeholder missing: B1"),
    (f"{placeholder('B1')}\n{placeholder('B1')}", "placeholder twice: B1"),
    (f"{placeholder('B1')} and {placeholder('V1')}", "unknown placeholder: V1"),
])
def test_wrong_marks_reject(written, reason):
    with pytest.raises(Rejected, match=reason):
        wide_write.insert(written, sheet(IN_BLOCK, [BLOCK], TABLE))


# ---------- checks by code ----------

@pytest.mark.parametrize("extra", [
    "ginevra bellandi",  # other case
    "Ginevra Bellàndi",  # other accents
    "Ginevra%20Bellandi",  # URL-encoded
    "Ginevra+Bellandi",
])
def test_a_name_in_another_written_form_rejects(extra):
    made = sheet([NAME])
    text = f"Ginevra Bellandi came in.\nfile: {extra}"
    with pytest.raises(Rejected, match="unlabelled variant: person_full_name"):
        wide_write.check_labels(text, made, wide_write.label(text, made, {}), ())


def test_escaped_spellings_reject_unless_the_sheet_lists_them_as_forms():
    login = value("V8", "windows_or_directory_login", "CORP\\g.bellandi")
    text = 'User CORP\\g.bellandi\nrun_as = "CORP\\\\g.bellandi"'
    with pytest.raises(Rejected, match="unlabelled variant: windows_or_directory_login"):
        wide_write.check_labels(text, sheet([login]), wide_write.label(text, sheet([login]), {}), ())
    login.forms = ["CORP\\\\g.bellandi"]
    found = wide_write.label(text, sheet([login]), {})
    assert [text[span.start:span.end] for span in found] == ["CORP\\g.bellandi", "CORP\\\\g.bellandi"]
    wide_write.check_labels(text, sheet([login]), found, ())

    accent = value("V9", "person_full_name", "Zoé Müller")
    text = 'Zoé Müller\n{"name": "Zo\\u00e9 M\\u00fcller"}'
    with pytest.raises(Rejected, match="unlabelled variant: person_full_name"):
        wide_write.check_labels(text, sheet([accent]), wide_write.label(text, sheet([accent]), {}), ())


@pytest.mark.parametrize("extra, variations, accepted", [
    ("Mrs Bellandi left.", [], False),  # the surname alone is not a form of the sheet
    ("Thanks, Ginevra.", [], False),
    ("BELLANDI, G.", [], False),
    ("The bellandi pump is a product.", [], True),  # no capital: not written as a name
    ("thanks ginevra", ["speech_recognition_style"], False),  # a document without capitals
    ("The patient left.", [], True),
])
def test_a_shortened_name_of_a_sheet_person_rejects(extra, variations, accepted):
    made = sheet([NAME], writer_variations=variations)
    text = f"Ginevra Bellandi came in. {extra}"
    found = wide_write.label(text, made, {})
    if accepted:
        wide_write.check_labels(text, made, found, ())
    else:
        with pytest.raises(Rejected, match="unlabelled name of a person: the patient"):
            wide_write.check_labels(text, made, found, ())


def test_a_listed_form_of_a_name_is_no_shortened_name():
    name = value("V1", "person_full_name", "Ginevra Bellandi", forms=["Ginevra", "Bellandi"])
    text = "Ginevra Bellandi came in. Mrs Bellandi left with GINEVRA."
    found = wide_write.label(text, sheet([name]), {})
    assert len(found) == 3
    wide_write.check_labels(text, sheet([name]), found, ())


def test_a_long_value_glued_to_a_word_rejects():
    made = sheet([NUMBER])
    text = "Customer no. 14999622, file KD14999622X"
    with pytest.raises(Rejected, match="value glued to a word: customer_number"):
        wide_write.check_labels(text, made, wide_write.label(text, made, {}), ())


# The line of blocks 1 and 2 of a SWIFT message as the sheet gives it (item M1 of batch 5): one text with the bank code of the sender and
# of the receiver, each one glued to the letters of its logical-terminal address.
SWIFT_HEADER = "{1:F01QWERUS33AXXX0000123456}{2:I103ZXCVDEFFXXXXN}"
SWIFT_HEADER_PIECES = [Piece(6, 14, "BANK_ROUTING_CODE", "bic_swift"), Piece(36, 44, "BANK_ROUTING_CODE", "bic_swift")]


def swift_header() -> SheetValue:
    return SheetValue("V8", "bic_swift", taxonomy.ENTITY["bic_swift"].name, SWIFT_HEADER, list(SWIFT_HEADER_PIECES), taxonomy.ENTITY["bic_swift"].match,
                      "basic and application header of a SWIFT message", cue="{1:")


def swift_message(code: str) -> str:
    """An MT103 that starts with the header line of the sheet and holds `code` under the tag of the bank of the receiver."""
    return f"{SWIFT_HEADER}{{4:\n:20:REF0412\n:57A:{code}\n:71A:SHA\n-}}"


def test_the_bank_codes_in_the_header_line_that_the_sheet_gives_are_labelled_and_another_header_code_rejects():
    """Item M1 of batch 5 (pilot 5: MT103 1 of 22 and MT940 3 of 24 accepted; 32 of 42 rejects "value glued to a word: bic_swift"). The
    sheet gives the header line as one value: its two codes get a span inside each copy of the whole line, though a letter or a digit
    stands next to them. The glue check is as before: a sheet code in a header that the sheet does not give rejects."""
    header, bank = swift_header(), value("V9", "bic_swift", "HBUKGB4B", cue=":57A:")
    assert header.match == "every_occurrence" and not wide_write.is_placed(header) and wide_write.has_carrier(header)
    made = in_country([header, bank], "en", "US", MT103)
    text = swift_message("HBUKGB4B")
    found = wide_write.label(text, made, {})
    assert [(span.start, span.end, text[span.start:span.end], span.label, kind) for span, kind in found.items()] == [
        (6, 14, "QWERUS33", "BANK_ROUTING_CODE", "bic_swift"), (36, 44, "ZXCVDEFF", "BANK_ROUTING_CODE", "bic_swift"),
        (text.index("HBUKGB4B"), text.index("HBUKGB4B") + 8, "HBUKGB4B", "BANK_ROUTING_CODE", "bic_swift")]
    wide_write.check_labels(text, made, found, ())
    # a sheet without the header value: the writer made a header of its own from the code of the sheet
    no_header = in_country([value("V9", "bic_swift", "QWERUS33", cue=":57A:")], "en", "US", MT103)
    own = swift_message("QWERUS33")
    with pytest.raises(Rejected, match="value glued to a word: bic_swift"):
        wide_write.check_labels(own, no_header, wide_write.label(own, no_header, {}), ())
    # the header of the sheet, and a block of the writer that glues a code of the header to other characters
    third = text.replace("{4:", "{3:{108:QWERUS33X}}{4:")
    with pytest.raises(Rejected, match="value glued to a word: bic_swift"):
        wide_write.check_labels(third, made, wide_write.label(third, made, {}), ())
    with pytest.raises(Rejected, match="value missing: bic_swift"):  # another header than the one of the sheet
        wide_write.label(text.replace("0000123456", "0000999999"), made, {})


def test_a_piece_glued_inside_its_carrier_is_labelled_in_each_copy_of_the_carrier():
    """Item M1 of batch 5: the rule holds for every value that is matched at every occurrence and has a carrier. The same digits glued
    to a word outside a copy of the carrier still reject."""
    file_name = value("V8", "customer_number", "scanKD14999622X.pdf", "14999622")
    assert file_name.match == "every_occurrence" and not wide_write.is_placed(file_name)
    made = sheet([file_name])
    text = "Open scanKD14999622X.pdf, then call customer 14999622 about scanKD14999622X.pdf."
    found = wide_write.label(text, made, {})
    starts = [start for start in range(len(text)) if text.startswith("14999622", start)]
    assert len(starts) == 3 and [(span.start, span.end, span.label) for span in found] == [(start, start + 8, "CUSTOMER_ID") for start in starts]
    wide_write.check_labels(text, made, found, ())
    glued = text + " See also KD14999622Y."
    with pytest.raises(Rejected, match="value glued to a word: customer_number"):
        wide_write.check_labels(glued, made, wide_write.label(glued, made, {}), ())


def test_a_variant_of_an_annotated_class_does_not_reject():
    town = value("V8", "city", "Zürich")
    text = "From Zürich to ZURICH."
    made = sheet([town])
    wide_write.check_labels(text, made, wide_write.label(text, made, {}), ())


@pytest.mark.parametrize("text, document_type, accepted", [
    ("Your customer no. is 14999622.", PROSE, True),
    ("CUSTOMER NO.: 14999622", FORM, True),
    ("Customer no.\n14999622", PROSE, False),  # the cue is in another line
    ("Please quote 14999622.", PROSE, False),
    ("Customer no. | Date\n14999622 | today", TABLE, True),  # the header row counts in a table
    ("Customer no.\n\n14999622 | today", TABLE, False),  # but not over an empty line
    ("Agent: Your customer no.?\nCaller: 14999622.", TRANSCRIPT, True),  # in a dialogue the question of the turn before counts
    ("Agent: Your customer no.?\nCaller: One moment.\nCaller: 14999622.", TRANSCRIPT, False),  # but not two turns before
])
def test_a_required_cue_stands_near_the_value(text, document_type, accepted):
    made = sheet([NUMBER], document_type=document_type)
    found = wide_write.label(text, made, {})
    if accepted:
        wide_write.check_labels(text, made, found, ())
    else:
        with pytest.raises(Rejected, match="cue missing: customer_number"):
            wide_write.check_labels(text, made, found, ())


def test_the_cue_of_a_shape_type_is_not_required():
    mail = value("V2", "email_address_personal", "g.bellandi@posteo.example", cue="E-mail")
    text = "Write to g.bellandi@posteo.example."
    wide_write.check_labels(text, sheet([mail]), wide_write.label(text, sheet([mail]), {}), ())


@pytest.mark.parametrize("text, cut", [
    ("She lives at 14 Harrow Lane and works nearby.", False),
    ("14 Harrow Lane, Leeds LS6 2QT", True),  # a postal code after the town is found by the LOCATION span below
    ("14 Harrow Lane\nLS6 2QT Leeds", True),
    ("14 Harrow Lane, 75011 Paris", True),
    ("14 Harrow Lane\n2026-03-14", False),  # a date is not a postal code
    ("14 Harrow Lane\n\n75011 Paris", False),  # an empty line ends the address
    ("14 Harrow Lane, Yorkshire", True),  # a region or a country after the street: a place of the LOCATION family (v2: REGION_OR_COUNTRY)
])
def test_cut_address(text, cut):
    made = sheet([STREET])
    found = dict(wide_write.label(text, made, {}))
    if "Leeds LS6" in text:
        found[Span(text.index("Leeds"), text.index("Leeds") + 5, "LOCATION")] = "city"  # as the annotator pass gives it
    if "Yorkshire" in text:
        found[Span(text.index("Yorkshire"), len(text), "REGION_OR_COUNTRY")] = "region_or_state"
    assert wide_write.cut_address(text, found, {}) is cut


def test_an_address_that_code_put_in_split_fields_is_not_cut():
    block = Block("B1", "csv", "street,postcode\n14 Harrow Lane,75011", [Piece(16, 30, "STREET_ADDRESS", "street_address_line"), Piece(31, 36, "POSTAL_CODE", "postal_code_fr")])
    made = sheet([value("V7", "street_address_line", "14 Harrow Lane", block="B1")], [block], TABLE)
    text, inserted, placed, _ = wide_write.insert(placeholder("B1"), made)
    assert not wide_write.cut_address(text, wide_write.label(text, made, inserted), inserted)


@pytest.mark.parametrize("written, document_type, words, reason", [
    ("word " * 130, PROSE, 60, "no line breaks"),
    ("word " * 100, PROSE, 60, None),
    ("Field: value " * 20, FORM, 60, "no line breaks"),
    ("a\\nb\\nc", FORM, 60, "no line breaks"),
    ("line\n" * 8, FORM, 200, "too short"),  # 25 lines are asked for
    ("line\n" * 13, FORM, 200, None),
    ("word " * 90 + "\nend", PROSE, 200, "too short"),
])
def test_check_shape(written, document_type, words, reason):
    made = sheet([], document_type=document_type, words=words)
    if reason is None:
        wide_write.check_shape(written, made)
    else:
        with pytest.raises(Rejected, match=reason):
            wide_write.check_shape(written, made)


def test_the_length_is_not_checked_around_a_block():
    """The block is the body of the document: two lines around it are enough, whatever length the sheet asks for."""
    made = sheet(IN_BLOCK, [BLOCK], TABLE, words=200)
    wide_write.check_shape(f"Results of today:\n{placeholder('B1')}\nEnd of the list.", made)


# ---------- sheet errors and prompt ----------

def test_check_sheet_names_errors_of_the_sheet_builder():
    with pytest.raises(ValueError, match="a placed value needs a carrier"):
        sheet([value("V3", "card_security_code", "482")])
    with pytest.raises(ValueError, match="not a variation of stage writer"):
        sheet([NAME], writer_variations=["ocr_noise"])
    with pytest.raises(ValueError, match="a key stands twice"):
        sheet([NAME, NAME])
    with pytest.raises(ValueError, match="unknown block or person"):
        sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B9")])


def test_the_writer_prompt_shows_marks_not_inserted_texts():
    token = value("V8", "generic_api_key", "82KwD6rQJM9UayY20948VGZiHXJnB8dE3xKJm8GA", insert=True, cue="API_KEY")
    made = sheet([*IN_BLOCK[:1], CVV, NUMBER, ORDER, token], [BLOCK], FORM, writer_variations=["typos_near_value"])
    prompt = wide_write.writer_prompt(made)
    assert token.text not in prompt and placeholder("V8") in prompt and placeholder("B1") in prompt
    assert TABLE_TEXT not in prompt
    assert "- P1: the patient (a woman of 41)" in prompt and "1984" not in prompt and "Bellandi" in prompt
    assert 'A phrase: copy it whole, and write "482" nowhere else.' in prompt
    assert 'Cue "Customer no.": it must stand in the same line, field or sentence.' in prompt
    assert prompt.index("ITEMS WITHOUT A LABEL") < prompt.index("PO-128657") < prompt.index("FEATURES OF THIS DOCUMENT")
    assert taxonomy.VARIATION["typos_near_value"].description in prompt
    assert "Length: about 8 lines, without the blocks." in prompt
    assert 'The program writes its header row too: "Name | Sex | Member no.". Do not write this row or its columns again.' in prompt


def test_the_writer_sees_what_stands_around_an_inserted_value():
    key = value("V8", "pem_private_key", '"private_key": "-----BEGIN PRIVATE KEY-----"', "-----BEGIN PRIVATE KEY-----", insert=True)
    token = value("V9", "generic_api_key", "k" * 70, insert=True)
    prompt = wide_write.writer_prompt(sheet([key, token]))
    assert 'the program writes all of "private_key": "…" where … is the value' in prompt and "BEGIN PRIVATE KEY" not in prompt
    assert prompt.count("the program writes all of") == 1  # a value without a carrier has nothing around it


def test_the_first_line_of_a_block_is_shown_only_without_a_labelled_value():
    block = Block("B1", "key_value", "Name: Ginevra Bellandi\nWard: 4", [Piece(6, 22, "PERSON_NAME", "person_full_name")])
    assert "starts with" not in wide_write.block_line(block) and "Ginevra" not in wide_write.block_line(block)


def test_the_writer_sees_the_syntax_of_a_block_without_its_values():
    """wide_pilot-en-000008: a block of .env lines ('export RECORD_IP="..."') in a file whose other lines the writer wrote as 'key = value'.
    wide_pilot-es-000037: a block with ' = ' between key and value and lines of the writer with ': '."""
    env = Block("B1", "config", 'export RECORD_IP="56.41.63.172"\nexport RECORD_DOMAIN="coffs-harbour.net.au"', [Piece(18, 30, "IP_ADDRESS", "ipv4_public")])
    assert wide_write.block_line(env).endswith('Its lines are written like this one, where … is a value: export RECORD_IP="…"')
    nested = Block("B1", "xml", "<records>\n  <name>Ginevra Bellandi</name>\n</records>", [Piece(18, 34, "PERSON_NAME", "person_full_name")])
    line = wide_write.block_line(nested)  # the writer sees the block as it stands in the file: without its outer element
    assert line.endswith("Its lines are written like this one, where … is a value: <name>…</name>") and "<records>" not in line
    one_line = Block("B1", "json", '{"name": "Ginevra Bellandi", "note": "' + "x" * 200 + '"}', [Piece(10, 26, "PERSON_NAME", "person_full_name")])
    line = wide_write.block_line(one_line)
    assert '{"name": "…", "note": "xxx' in line and line.endswith(" ...") and "Ginevra" not in line and len(line.split("value: ")[1]) <= wide_write.SAMPLE_LENGTH + 4
    assert "the same separator, the same quotes, the same case and the same language of the keys" in wide_write.WRITER_SYSTEM
    assert "a value that stands inside a block is not written again in a field or a line of yours." in wide_write.WRITER_SYSTEM  # it-000054, pt-000050


def test_a_variation_that_speaks_about_labels_has_its_own_words_for_the_writer():
    made = sheet([NAME], writer_variations=["name_inside_a_thing", "typos_near_value"])
    prompt = wide_write.writer_prompt(made)
    assert wide_write.WRITER_WORDING["name_inside_a_thing"] in prompt and taxonomy.VARIATION["name_inside_a_thing"].description not in prompt
    assert taxonomy.VARIATION["typos_near_value"].description in prompt
    assert "Max Mustermann" not in wide_write.writer_prompt(sheet([NAME], document_type="support_reply_template"))  # a sample name comes back as an invented name


TEMPLATE, CI_LOG = "support_reply_template", "devops_ci_log"


def test_template_marks_only_in_a_template_and_in_one_style():
    """Lead decision D15. Pilot 2: the two placeholder variations stood on every kind of document; 80 of 111 such documents held a mark and
    36 of them two to four styles ('{{officier_nom}}', '[NOM]', 'XXXX' and '<adresse>' in one marriage extract, wide_pilot2-fr-000124)."""
    both = ["placeholder_or_dummy", "already_redacted_text", "typos_near_value"]
    letter = sheet([NAME], writer_variations=both)  # a discharge summary is no template and no redacted copy
    features = wide_write.writer_prompt(letter).split("FEATURES OF THIS DOCUMENT")[1]
    assert wide_write.shown_variations(letter) == ["typos_near_value"] and "mark" not in features.split("\n", 1)[1] and "XXXX" not in features
    for document_type, variation in ((TEMPLATE, "placeholder_or_dummy"), (CI_LOG, "already_redacted_text")):
        styles = set()
        for number in range(40):
            made = replace(sheet([NAME], document_type=document_type), id=f"s{number}")  # the sheet has no variation: the document type decides
            assert wide_write.shown_variations(made) == [variation]
            style = wide_write.placeholder_styles(made)[variation]
            features = wide_write.writer_prompt(made).split("FEATURES OF THIS DOCUMENT")[1]
            assert features.count("{{") + features.count("XXXX") + features.count("[NAME]") + features.count("<NAME>") + features.count("***") == (
                style.count("{{") + style.count("XXXX") + style.count("[NAME]") + style.count("<NAME>") + style.count("***") + (variation == "already_redacted_text"))
            assert wide_write.placeholder_styles(made) == wide_write.placeholder_styles(made)  # the same style at every call
            styles.add(style)
        assert styles == set(wide_write.PLACEHOLDER_STYLES[variation][document_type])
    assert "No template mark and no mask in place of a value" in wide_write.WRITER_SYSTEM


@pytest.mark.parametrize("written, document_type, reason", [
    ("Dear {{first_name}},\nthank you, Ginevra Bellandi.", PROSE, "placeholder in the text: {{first_name}}"),
    ("Patient: Ginevra Bellandi\nPhone: XXXX\nSeen today.", FORM, "placeholder in the text: XXXX"),
    ("Ginevra Bellandi wrote to <EMAIL> again.", PROSE, "placeholder in the text: <EMAIL>"),
    ("Ginevra Bellandi, card XXXX XXXX XXXX 4417, ticked [X].", PROSE, None),  # a partly masked value of the sheet; a tick box
])
def test_a_template_mark_that_the_prompt_did_not_ask_for_rejects(written, document_type, reason):
    made = sheet([NAME, value("V8", "card_last_digits", "XXXX XXXX XXXX 4417", "4417", required=False)], document_type=document_type)
    if reason:
        with pytest.raises(Rejected) as problem:
            wide_write.check_placeholders(written, made)
        assert str(problem.value) == reason
    else:
        wide_write.check_placeholders(written, made)


def test_a_template_holds_marks_of_its_own_style_only():
    made = next(made for made in (replace(sheet([NAME], document_type=TEMPLATE), id=f"s{number}") for number in range(40))
                if wide_write.placeholder_styles(made)["placeholder_or_dummy"].startswith("{{"))
    wide_write.check_placeholders("Hello {{first_name}}, your order {{order_id}} is on its way. Ginevra Bellandi", made)
    with pytest.raises(Rejected, match="placeholder in the text: XXXX"):
        wide_write.check_placeholders("Hello {{first_name}}, your order XXXX is on its way. Ginevra Bellandi", made)
    wide_write.check_placeholders("config: host={{ db_host }} Ginevra Bellandi", sheet([NAME], document_type="software_env_file"))  # the syntax of a template language


def test_the_system_prompts_name_every_closed_class():
    closed = [label_class.name for label_class in taxonomy.CLASSES if label_class.completion == "closed"]
    assert list(wide_write.CLOSED_IN_WORDS) == closed and len(closed) == 43  # label space v2: 36 closed classes of v1 stay, 1 was split, 6 are new
    assert {"NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "BIOMETRIC_ID", "TRAVEL_BOOKING_REFERENCE", "MEDICAL_CODE"} <= set(closed)
    assert wide_write.CLOSED_IN_WORDS["NATIONAL_ID"] == "identity-card, population-register, voter or civil-record number of a person"
    assert wide_write.CLOSED_IN_WORDS["MEDICAL_CODE"] == "code of a clinical coding system in the record of a person: ICD, ATC, LOINC, OPS, CCAM, CPT"
    assert "booking" not in wide_write.CLOSED_IN_WORDS["REFERENCE_NUMBER"].split(",")[0] and "flight" in wide_write.CLOSED_IN_WORDS["TRAVEL_BOOKING_REFERENCE"]
    for name, words in wide_write.CLOSED_IN_WORDS.items():
        assert words in wide_write.WRITER_SYSTEM and f"- {name}: {words}" in wide_write.REVIEWER_SYSTEM
    assert wide_write.REVIEW_SCHEMA["properties"]["unlabelled"]["items"]["properties"]["class"]["enum"] == list(wide_write.CLOSED_CLASSES)


def test_a_medical_code_is_no_free_health_fact_in_the_prompts():
    """Review of build round 5: MEDICAL_CODE is a closed class (the writer never invents one, the reviewers report one), but rule 8 let
    the writer invent health facts and the reviewers were told never to report health facts. A code that the writer made then went to
    the annotator pass and gave a reject (unlisted value of a closed class). Both prompts name the exception."""
    writer, reviewer = wide_write.WRITER_SYSTEM, wide_write.REVIEWER_SYSTEM
    assert "A health fact of yours stands in words: a code of a clinical coding system (ICD, ATC, LOINC, OPS, CCAM, CPT) is a value of rule 7" in writer
    assert "health, nationality, religion and other facts about a person, except a code of a clinical coding system (MEDICAL_CODE above)." in reviewer
    assert "family, health, nationality, religion and other facts about a person. Another pass" not in reviewer


# ---------- review, generate, main ----------

class FakeModels:
    """Stands for write.call(): the writer returns `written`; the reviewers return `reports` and `things`."""

    def __init__(self, written: str, reports: list[dict] = (), things: list[str] = ()):
        self.written, self.reports, self.things, self.calls = written, list(reports), list(things), []

    def call(self, client, model, system, prompt, schema, max_tokens):
        self.calls.append((model, system, prompt))
        answer = {"text": self.written} if schema is wide_write.TEXT_SCHEMA else {"unlabelled": self.reports, "name_in_thing": self.things}
        return answer, {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 2400, "output_tokens": 10}


def annotated(text: str, found: dict[str, str], dropped: list[Span] = (), calls: int = 1) -> wide_annotate.Annotated:
    """What the annotator pass gives: quote -> entity type. The class of each span is the one of its entity type."""
    types = {Span(text.index(quote), text.index(quote) + len(quote), taxonomy.ENTITY[entity_type].label_class): entity_type for quote, entity_type in found.items()}
    return wide_annotate.Annotated(dict(sorted(types.items())), list(dropped), {"input_tokens": 500 * calls, "output_tokens": 50 * calls, "calls": calls})


def annotate_town(client, made, text, spans):
    return annotated(text, {"Leeds": "city"})


@pytest.fixture
def models(monkeypatch):
    def install(written: str, reports: list[dict] = (), things: list[str] = ()) -> FakeModels:
        fake = FakeModels(written, reports, things)
        monkeypatch.setattr(wide_write, "call", fake.call)
        monkeypatch.setattr(wide_write.wide_annotate, "annotate", annotate_town)
        return fake
    return install


WRITTEN = "Ginevra Bellandi (customer no. 14999622) moved to Leeds. Order PO-128657 follows, sent from 127.0.0.1."


def test_generate_accepts_and_builds_the_doc(models):
    made = sheet([NAME, NUMBER, ORDER])
    fake = models(WRITTEN, [{"text": "PO-128657", "class": "REFERENCE_NUMBER"}, {"text": "127.0.0.1:8080", "class": "IP_ADDRESS"},
                           {"text": "Ginevra Bellandi", "class": "PERSON_NAME"}, {"text": "Bellandi Ginevra", "class": "PERSON_NAME"}])
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("accepted", None)
    assert [(WRITTEN[span["start"]:span["end"]], span["label"]) for span in row["spans"]] == [
        ("Ginevra Bellandi", "PERSON_NAME"), ("14999622", "CUSTOMER_ID"), ("Leeds", "LOCATION")]
    assert row["span_types"] == ["person_full_name", "customer_number", "city"]
    assert row["meta"]["label_space"] == "v2" and row["meta"]["span_types"] == row["span_types"]
    assert row["meta"]["span_sources"] == ["sheet", "sheet", "annotator"]
    assert row["meta"]["annotated_classes"] == [name for name in taxonomy.CLASS if taxonomy.CLASS[name].completion == "annotated"] and len(row["meta"]["annotated_classes"]) == 27
    assert (row["meta"]["layout"], row["meta"]["domain"], row["meta"]["writer"], row["meta"]["country"]) == ("prose", "health", "claude-haiku-5-5", "GB")
    assert [report["decision"] for report in row["reviews"][0]["reports"]] == ["covered", "never labelled", "covered", "quote not found"]
    assert [model for model, _, _ in fake.calls] == ["claude-haiku-5-5", *wide_write.REVIEWERS]
    assert [usage["step"] for usage in row["usage"]] == ["write", "review", "review", "annotate"]
    labelled = fake.calls[1][2].split("NO LABEL ON PURPOSE")[0]
    assert "- Ginevra Bellandi" in labelled and "PO-128657" not in labelled


def test_one_confirmed_report_rejects(models):
    models(WRITTEN + " Call Marta.", [{"text": "Marta", "class": "PERSON_NAME"}])
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "unlabelled value: PERSON_NAME")
    assert len(row["reviews"]) == 1 and row["text"].endswith("Call Marta.")


@pytest.mark.parametrize("things, decisions, reason", [
    (["Kanzlei Bellandi & Partner"], ["name inside a thing"], "name of a person inside the name of a thing"),
    (["Kanzlei Winter & Partner", "Bellandi", "Studio Riva"], ["no labelled name inside"] * 3, None),  # no labelled name, the name alone, not in the text
])
def test_a_labelled_name_inside_the_name_of_a_thing_rejects(models, things, decisions, reason):
    family = value("V8", "person_family_name", "Bellandi")
    models("To: Kanzlei Bellandi & Partner\nFrom: Kanzlei Winter & Partner\nDear Mrs Bellandi, see you in Leeds.", things=things)
    row = wide_write.generate(None, sheet([family]), "wide_test", seed=3)
    assert row["reason"] == reason
    assert [thing["decision"] for thing in row["reviews"][0]["name_in_thing"]] == decisions


def test_the_owner_in_a_device_name_is_no_name_inside_a_thing(models):
    """The name piece of a split span is right where it stands: a reviewer report of the device name does not reject."""
    device = SheetValue("V8", "hostname_personal_device", "Device name of a person", "iPhone-de-Ginevra", match="every_occurrence", format="test", pieces=[
        Piece(0, 10, "HOSTNAME", "hostname_personal_device"), Piece(10, 17, "PERSON_NAME", "person_given_name")])
    models("Last login from iPhone-de-Ginevra in Leeds.", things=["iPhone-de-Ginevra"])
    row = wide_write.generate(None, sheet([device]), "wide_test", seed=3)
    assert (row["status"], row["reviews"][0]["name_in_thing"][0]["decision"]) == ("accepted", "no labelled name inside")


@pytest.mark.parametrize("written, report, decision", [
    ("Cookie: ajs_anonymous_id=0fb6eae6 sent from Leeds.", "ajs_anonymous_id=0fb6eae6", "covered"),  # the carrier of the value
    ("Customer no. 14999622 of Leeds.", "Customer no. 14999622", "covered"),  # the cue of the value
    ("Customer no. 14999622 and no. 20333811 of Leeds.", "no. 20333811", "unlisted"),
])
def test_a_report_that_adds_the_carrier_or_the_cue_to_a_labelled_string_is_covered(models, written, report, decision):
    cookie = value("V8", "cookie_or_tracking_id", "ajs_anonymous_id=0fb6eae6", "0fb6eae6", cue="ajs_anonymous_id")
    made = sheet([cookie] if "Cookie" in written else [NUMBER])
    models(written, [{"text": report, "class": "CUSTOMER_ID"}])
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert row["reviews"][0]["reports"][0]["decision"] == decision
    assert row["status"] == ("accepted" if decision == "covered" else "rejected")


def test_the_tokens_of_a_rejected_annotation_are_kept(models, monkeypatch):
    def not_placed(client, made, text, spans):
        raise wide_annotate.NotPlaced("annotation not placed: AGE quote '24'", {"input_tokens": 900, "output_tokens": 80, "calls": 2})

    models(WRITTEN)
    monkeypatch.setattr(wide_write.wide_annotate, "annotate", not_placed)
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "annotation not placed: AGE quote '24'")
    assert row["usage"][-1] == {"step": "annotate", "model": wide_annotate.MODEL, "input_tokens": 900, "output_tokens": 80, "calls": 2}


def test_generate_gives_every_span_a_type_and_a_source(models, monkeypatch):
    """Label space v2 (D36, M11): every span of a new document has an entity type, also a span of the annotator pass, so "has a type" no
    longer tells where a span comes from. meta["span_sources"] says it: "sheet" for a value of the sheet and for a URL that code labels
    by rule, "annotator" for a span of the pass."""
    written = WRITTEN + " She is a nurse and has asthma. See https://www.nhs.example/asthma for advice."
    models(written)
    monkeypatch.setattr(wide_write.wide_annotate, "annotate", lambda client, made, text, spans: annotated(
        text, {"Leeds": "city", "nurse": "occupation_or_job_title", "asthma": "diagnosis_or_condition"}, calls=3))
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("accepted", None)
    spans = [(written[span["start"]:span["end"]], span["label"], entity_type, source)
             for span, entity_type, source in zip(row["spans"], row["meta"]["span_types"], row["meta"]["span_sources"], strict=True)]
    assert spans == [
        ("Ginevra Bellandi", "PERSON_NAME", "person_full_name", "sheet"), ("14999622", "CUSTOMER_ID", "customer_number", "sheet"),
        ("Leeds", "LOCATION", "city", "annotator"), ("nurse", "OCCUPATION", "occupation_or_job_title", "annotator"),
        ("asthma", "HEALTH_CONDITION", "diagnosis_or_condition", "annotator"), ("https://www.nhs.example/asthma", "URL", "url_public", "sheet")]
    assert row["urls_by_rule"] == ["https://www.nhs.example/asthma"] and all(row["span_types"]) and row["usage"][-1]["calls"] == 3
    assert all(taxonomy.ENTITY[entity_type].label_class == label_class for _, label_class, entity_type, _ in spans)


@pytest.mark.parametrize("quote, entity_type, reason", [
    ("J45.9", "diagnosis_code", "unlisted value of a closed class: MEDICAL_CODE"),  # a code that the sheet does not list (D33)
    ("PO-128657", "order_invoice_ticket_number", "unlisted value of a closed class: REFERENCE_NUMBER"),
])
def test_a_span_of_the_annotator_of_a_closed_class_rejects(models, monkeypatch, quote, entity_type, reason):
    """Decision D33: every value of a closed class is on the sheet. A span of the pass with a closed class is a value that the sheet
    does not list (the writer invented a diagnosis code): the document goes. The tokens of the pass are kept."""
    models(WRITTEN + " Asthma (J45.9) since 2019.")
    monkeypatch.setattr(wide_write.wide_annotate, "annotate", lambda client, made, text, spans: annotated(text, {"Leeds": "city", quote: entity_type}))
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", reason)
    assert row["usage"][-1] == {"step": "annotate", "model": wide_annotate.MODEL, "input_tokens": 500, "output_tokens": 50, "calls": 1}
    assert "meta" not in row and "MEDICAL_CODE" in wide_write.CLOSED_CLASSES and "MEDICAL_CODE" not in wide_annotate.ANNOTATED


def test_generate_takes_out_the_sheet_spans_that_the_annotator_replaces(models, monkeypatch):
    """Annotated.dropped (D37): the pass replaces a sheet span by a longer span of its own (the day of the sheet inside a time stamp).
    The document holds the span of the pass and not the sheet span under it."""
    day = value("V8", "date_event", "14/03/2026")
    written = "Ginevra Bellandi was seen in Leeds on 14/03/2026 at 09:15 by the ward team."
    models(written)
    start = written.index("14/03/2026")

    def annotate(client, made, text, spans):
        assert Span(start, start + 10, "DATE") in spans
        return annotated(text, {"Leeds": "city", "14/03/2026 at 09:15": "datetime_timestamp"}, dropped=[Span(start, start + 10, "DATE")])

    monkeypatch.setattr(wide_write.wide_annotate, "annotate", annotate)
    row = wide_write.generate(None, sheet([NAME, day]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("accepted", None)
    assert [(written[span["start"]:span["end"]], span["label"], entity_type, source)
            for span, entity_type, source in zip(row["spans"], row["meta"]["span_types"], row["meta"]["span_sources"], strict=True)] == [
        ("Ginevra Bellandi", "PERSON_NAME", "person_full_name", "sheet"), ("Leeds", "LOCATION", "city", "annotator"),
        ("14/03/2026 at 09:15", "TIMESTAMP", "datetime_timestamp", "annotator")]


def test_check_doc_refuses_a_span_without_a_type_or_a_source():
    spans = [Span(0, 16, "PERSON_NAME"), Span(26, 31, "LOCATION")]

    def doc(**meta) -> Doc:
        return Doc("d", "wide_test", "en", "Ginevra Bellandi moved to Leeds.", spans, {"span_types": ["person_full_name", "city"], "span_sources": ["sheet", "annotator"], **meta})

    wide_write.check_doc(doc())
    for meta, problem in (({"span_types": ["person_full_name", ""]}, "entity type"), ({"span_types": ["person_full_name", "country"]}, "entity type"),
                          ({"span_types": ["person_full_name"]}, "span_types"), ({"span_sources": ["sheet"]}, "span_sources"),
                          ({"span_sources": ["sheet", "model"]}, "span_sources")):
        with pytest.raises(ValueError, match=problem):
            wide_write.check_doc(doc(**meta))


def test_a_place_that_the_annotator_finds_after_a_street_rejects(models):
    models("Ginevra Bellandi, 14 Harrow Lane, Leeds")
    row = wide_write.generate(None, sheet([NAME, STREET]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "cut address")


def test_main_writes_the_files_and_resumes(models, monkeypatch, tmp_path, capsys):
    fake = models(WRITTEN)
    folder = tmp_path / "data" / "synth" / "wide_test"
    first, second = sheet([NAME, NUMBER, ORDER]), sheet([NAME, NUMBER, ORDER, value("V9", "email_address_personal", "g.bellandi@posteo.example")])
    second.id, second.lang, second.writer = "s2", "fr", "claude-sonnet-5-5"
    write_sheets(folder / "sheets.jsonl", [first, second])
    (folder / "plan.json").write_text(json.dumps({"pools_sha": wide_write.wide_sheets.pools_sha()}))  # the plan of the sheet builder: check_pools
    monkeypatch.setattr(wide_write, "ROOT", tmp_path)
    monkeypatch.setattr(wide_write.anthropic, "Anthropic", lambda **options: None)
    monkeypatch.setattr(sys, "argv", ["wide_write", "--name", "wide_test", "--workers", "2"])
    wide_write.main()
    assert len(fake.calls) == 4  # s1: writer and two reviewers; s2: the writer only
    wide_write.main()
    assert len(fake.calls) == 4  # the second run writes nothing again

    rows = [json.loads(line) for line in (folder / "generated.jsonl").open()]
    assert [(row["id"], row["status"], row["reason"]) for row in rows] == [("s1", "accepted", None), ("s2", "rejected", "value missing: email_address_personal")]
    docs = [json.loads(line) for line in (folder / "docs.jsonl").open()]
    assert [doc["id"] for doc in docs] == ["s1"] and docs[0]["source"] == "wide_test" and docs[0]["text"] == WRITTEN
    manifest = json.loads((folder / "manifest.json").read_text())
    assert (manifest["attempts"], manifest["accepted"], manifest["rejected_by_reason"]) == (2, 1, {"value missing": 1})
    assert manifest["rejections_by"]["language"] == {"en": {"attempts": 1, "rejected": 0, "reasons": {}}, "fr": {"attempts": 1, "rejected": 1, "reasons": {"value missing": 1}}}
    assert manifest["rejections_by"]["writer"]["claude-sonnet-5-5"]["rejected"] == 1 and manifest["rejections_by"]["layout"]["prose"]["attempts"] == 2
    assert manifest["spans_by_class"] == {"en": {"CUSTOMER_ID": 1, "LOCATION": 1, "PERSON_NAME": 1}}
    assert manifest["spans_by_entity_type"] == {"en": {"city": 1, "customer_number": 1, "person_full_name": 1}}  # also the span of the annotator pass
    assert manifest["docs_without_masked_span"] == 0 and manifest["urls_labelled_by_rule"] == 0
    counts = {"calls": 1, "input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 2400, "output_tokens": 10}
    assert manifest["tokens"]["write"] == {"claude-haiku-5-5": counts, "claude-sonnet-5-5": counts}
    assert manifest["tokens"]["review"] == {"claude-haiku-5-5": counts, "claude-sonnet-5-5": counts}
    assert manifest["tokens"]["annotate"] == {"claude-sonnet-5-5": {"calls": 1, "input_tokens": 500, "output_tokens": 50}}
    assert set(manifest["prompt_sha256"]) == {"writer_system", "writer_prompts", "reviewer_system", "annotator_system"} and manifest["seed"] == 0


# ---------- attacks on the matcher (verifier) ----------

def spans_of(text: str, made: WideSheet, inserted: dict | None = None) -> list[tuple[int, str, str]]:
    return [(span.start, text[span.start:span.end], span.label) for span in wide_write.label(text, made, inserted or {})]


def test_a_value_next_to_a_dot_a_comma_or_an_equals_sign_is_labelled_and_inside_digits_or_letters_is_not():
    text = "id=14999622; file 14999622.pdf, 14999622, x14999622 and 149996220"
    assert spans_of(text, sheet([NUMBER])) == [(3, "14999622", "CUSTOMER_ID"), (18, "14999622", "CUSTOMER_ID"), (32, "14999622", "CUSTOMER_ID")]


def test_an_address_inside_a_longer_address_rejects_the_document():
    text = "write to xg.bellandi@posteo.example or g.bellandi@posteo.example"
    made = sheet([EMAIL])
    found = wide_write.label(text, made, {})
    assert [(span.start, span.label) for span in found] == [(39, "EMAIL")]
    with pytest.raises(Rejected, match="value glued to a word: email_address_personal"):
        wide_write.check_labels(text, made, found, ())


def test_a_value_inside_another_sheet_value_gives_one_label_per_character():
    street, full = STREET, value("V8", "postal_address_full", "14 Harrow Lane, Leeds LS1 4AB")
    text = "Lives at 14 Harrow Lane, Leeds LS1 4AB. Parcel to 14 Harrow Lane."
    assert spans_of(text, sheet([street, full])) == [(9, "14 Harrow Lane, Leeds LS1 4AB", "STREET_ADDRESS"), (50, "14 Harrow Lane", "STREET_ADDRESS")]
    login, mail = value("V8", "login_name", "gbellandi"), value("V9", "email_address_work", "gbellandi@firm.example")
    text = "login gbellandi, mail gbellandi@firm.example, path /home/gbellandi/x"
    assert [found[1:] for found in spans_of(text, sheet([login, mail]))] == [("gbellandi", "USERNAME"), ("gbellandi@firm.example", "EMAIL"), ("gbellandi", "USERNAME")]


def test_a_short_placed_value_at_the_end_of_a_long_value_is_not_labelled_there():
    last = value("V8", "card_last_digits", "ending 9622", "9622")
    text = "Customer no. 14999622, card ending 9622"
    made = sheet([NUMBER, last])
    found = wide_write.label(text, made, {})
    assert [(text[span.start:span.end], span.label) for span in found] == [("14999622", "CUSTOMER_ID"), ("9622", "PARTIAL_IDENTIFIER")]
    wide_write.check_labels(text, made, found, ())


def test_two_persons_with_one_surname_give_one_span_for_the_surname():
    first = value("V1", "person_full_name", "Ginevra Bellandi", person=0, forms=["Ginevra", "Bellandi"])
    second = value("V8", "person_full_name", "Marco Bellandi", person=1, forms=["Marco", "Bellandi"])
    made = WideSheet("s1", "en", "GB", PROSE, "claude-haiku-5-5", 60, "2026-03-14", "a visit",
                     [SheetPerson("Ginevra", "Bellandi", "F", "1984-05-02", "the patient"), SheetPerson("Marco", "Bellandi", "M", "1980-01-01", "the husband")], [first, second])
    wide_write.check_sheet(made)
    text = "Ginevra Bellandi and Marco Bellandi came. Mr Bellandi paid. Marco left, Ginevra stayed."
    found = wide_write.label(text, made, {})
    assert [text[span.start:span.end] for span in found] == ["Ginevra Bellandi", "Marco Bellandi", "Bellandi", "Marco", "Ginevra"]
    assert {span.label for span in found} == {"PERSON_NAME"}
    wide_write.check_labels(text, made, found, ())


def test_a_placed_value_in_its_carrier_and_in_a_block_is_labelled_at_both_places():
    cell = value("V8", "card_security_code", "482", block="B1")
    block = Block("B1", "table", "card | cvv\nVisa card | 482", [Piece(23, 26, "CARD_SECURITY_CODE", "card_security_code")])
    made = sheet([CVV, cell], [block], document_type=TABLE)
    text, inserted, placed, _ = wide_write.insert(f"Card check: CVV 482.\n{placeholder('B1')}\nend", made)
    found = wide_write.label(text, made, inserted)
    assert [(span.start, text[span.start:span.end]) for span in found] == [(16, "482"), (44, "482")]
    wide_write.check_labels(text, made, found, placed)
    text, inserted, placed, _ = wide_write.insert(f"{placeholder('B1')}\nRoom 482 is free.", made)  # the bare value outside the block and without its carrier
    with pytest.raises(Rejected, match="value missing: card_security_code"):
        wide_write.label(text, made, inserted)
    only_cell = sheet([cell], [block], document_type=TABLE)
    found = wide_write.label(text, only_cell, inserted)
    assert [(span.start, text[span.start:span.end]) for span in found] == [(23, "482")]
    with pytest.raises(Rejected, match="placed value outside its carrier: card_security_code"):
        wide_write.check_labels(text, only_cell, found, placed)


def test_a_name_that_is_an_ordinary_word_may_stand_as_that_word_in_lower_case():
    """Known limit (not changed): the word with a capital at the start of a sentence gets the label of the name."""
    rose = value("V1", "person_full_name", "Rose Baker", person=0, forms=["Rose", "Baker"])
    made = sheet([rose])
    text = "Rose Baker called. The baker sold a rose."
    found = wide_write.label(text, made, {})
    assert [text[span.start:span.end] for span in found] == ["Rose Baker"]
    wide_write.check_labels(text, made, found, ())  # "baker" and "rose" are ordinary words of the English pools
    for other in ("Mail rose.baker for a reply.", "Signed: baker-rose"):  # in a login, in a file name
        text = f"Rose Baker called. {other}"
        with pytest.raises(Rejected, match="unlabelled variant: person_full_name"):
            wide_write.check_labels(text, made, wide_write.label(text, made, {}), ())


@pytest.mark.parametrize("extra, reason", [
    ("la dame à côté.", None),  # wide_smoke2-fr-000002: the ordinary word beside the surname
    ("la dame d'à côté, puis rien", None),
    ("la dame à Coté.", "unlabelled variant: person_family_name"),  # a capital and other accents: a name
    ("merci luc", "unlabelled variant: person_given_name"),  # in lower case, but no ordinary word
    ("voir cote_luc.pdf", "unlabelled variant: person_given_name"),
])
def test_a_surname_beside_the_ordinary_word_of_its_spelling(extra, reason):
    made = sheet([value("V1", "person_given_name", "Bonjour Luc", "Luc"), value("V2", "person_family_name", "Monsieur Côté", "Côté")])
    made.lang, made.country = "fr", "QC"
    text = f"Bonjour Luc, ici Monsieur Côté. {extra}"
    found = wide_write.label(text, made, {})
    if reason is None:
        wide_write.check_labels(text, made, found, ())
    else:
        with pytest.raises(Rejected, match=reason):
            wide_write.check_labels(text, made, found, ())


def test_a_name_with_another_accent_is_no_ordinary_word():
    made = sheet([value("V1", "person_full_name", "Maria Bellandi", person=0, forms=["Maria"])])
    for other in ("María", "maría", "maria"):
        text = f"Maria Bellandi came in. Ask {other} again."
        with pytest.raises(Rejected, match="unlabelled variant: person_full_name"):
            wide_write.check_labels(text, made, wide_write.label(text, made, {}), ())


def test_a_header_that_code_wrote_is_no_name_of_a_person():
    """wide_smoke2-pt-000034: the surname Pais beside the column header "País de origem" of the block."""
    block = Block("B1", "table", "Nome | País de origem\nHilário Pais | Chile", [Piece(22, 34, "PERSON_NAME", "person_full_name")])
    made = sheet([value("V1", "person_full_name", "Hilário Pais", block="B1", person=0)], [block], TABLE)
    made.persons = [SheetPerson("Hilário", "Pais", "M", "1984-05-02", "the recipient")]
    text, inserted, placed, _ = wide_write.insert(f"Rota 7\n{placeholder('B1')}\nFim.", made)
    found = wide_write.label(text, made, inserted)
    wide_write.check_labels(text, made, found, placed)
    with pytest.raises(Rejected, match="unlabelled name of a person: the recipient"):
        wide_write.check_labels(text, made, found, ())  # the same words outside a block
    text, inserted, placed, _ = wide_write.insert(f"País: Chile\n{placeholder('B1')}", made)
    with pytest.raises(Rejected, match="unlabelled name of a person: the recipient"):
        wide_write.check_labels(text, made, wide_write.label(text, made, inserted), placed)  # what the writer wrote is still checked


def test_tabs_and_crlf_around_a_value_keep_its_span_and_a_tab_inside_it_is_another_string():
    text = "Name:\tGinevra Bellandi\r\nMail:\tg.bellandi@posteo.example\r\n"
    assert spans_of(text, sheet([NAME, EMAIL])) == [(6, "Ginevra Bellandi", "PERSON_NAME"), (30, "g.bellandi@posteo.example", "EMAIL")]
    with pytest.raises(Rejected, match="value missing: person_full_name"):
        wide_write.label("Ginevra\tBellandi", sheet([NAME]), {})


@pytest.mark.parametrize("line_break", ["\n", "\r\n"])
def test_a_cut_address_is_found_with_either_line_break(line_break):
    for after in (f"{line_break}LS1 4AB Leeds{line_break}", f",{line_break}LS1 4AB{line_break}", f"{line_break}69003 Lyon"):
        text = f"Street: 14 Harrow Lane{after}"
        found = wide_write.label(text, sheet([STREET]), {})
        assert wide_write.cut_address(text, found, []), text
    text = f"Street: 14 Harrow Lane{line_break}{line_break}LS1 4AB Leeds"  # an empty line: another block
    assert not wide_write.cut_address(text, wide_write.label(text, sheet([STREET]), {}), [])


def test_an_emoji_or_a_joiner_next_to_a_value_is_a_boundary():
    text = "👩‍⚕️Ginevra Bellandi🔥 and 📧g.bellandi@posteo.example👍"
    assert [found[1] for found in spans_of(text, sheet([NAME, EMAIL]))] == ["Ginevra Bellandi", "g.bellandi@posteo.example"]


def test_a_combining_accent_after_a_value_makes_another_word():
    plain = value("V1", "person_given_name", "Jose Maria", person=0)
    with pytest.raises(Rejected, match="value missing: person_given_name"):
        wide_write.label("Jose Mariás came", sheet([plain]), {})  # "Jose Mariás": the value is not there
    assert spans_of("Jose Maria came", sheet([plain])) == [(0, "Jose Maria", "PERSON_NAME")]
    composed = value("V1", "person_given_name", "José María", person=0)
    with pytest.raises(Rejected, match="value missing: person_given_name"):
        wide_write.label("José María came", sheet([composed]), {})  # the same name in decomposed characters is not a copy


def test_a_mark_inside_a_code_fence_is_filled_and_a_broken_mark_rejects():
    token = value("V8", "jwt", "eyJhbGciOi.eyJzdWIi.c2ln", insert=True)
    made = sheet([NAME, token], words=10)
    text, inserted, placed, _ = wide_write.insert(f"```\ntoken = \"{placeholder('V8')}\"\n```", made)
    assert text == '```\ntoken = "eyJhbGciOi.eyJzdWIi.c2ln"\n```'
    assert [(text[span.start:span.end], span.label) for span in inserted] == [("eyJhbGciOi.eyJzdWIi.c2ln", "API_KEY_TOKEN")]
    for written, reason in (("token = ⟦ V8 ⟧", "placeholder missing: V8"), (f"{placeholder('V8')} {placeholder('V1')}", "unknown placeholder: V1")):
        with pytest.raises(Rejected, match=reason):
            wide_write.insert(written, made)
    rows = Block("B2", "table", "a | b\nGinevra Bellandi | x", [Piece(6, 22, "PERSON_NAME", "person_full_name")])
    in_block = sheet([value("V1", "person_full_name", "Ginevra Bellandi", person=0, block="B2")], [rows], document_type=TABLE)
    text, inserted, placed, _ = wide_write.insert(f"Intro\n  ```\n  {placeholder('B2')}\n  ```", in_block)
    assert text == "Intro\n  ```\n  a | b\n  Ginevra Bellandi | x\n  ```"
    assert [text[span.start:span.end] for span in inserted] == ["Ginevra Bellandi"]


# ---------- fixes after the first build ----------

WORD = value("V8", "person_given_name", "Violeta", "", required=False)  # an ordinary word that is also a name


def test_an_ordinary_word_that_the_text_uses_as_a_name_rejects(models):
    """wide_smoke2-es-000011: "nieta Violeta" stood in an accepted document, because every look-alike was exempt from reports."""
    written = WRITTEN + " Her niece Violeta paid."
    fake = models(written, [{"text": "PO-128657", "class": "REFERENCE_NUMBER"}, {"text": "Violeta", "class": "USERNAME"}])
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER, WORD]), "wide_test", seed=3)
    assert row["status"] == "accepted" and [report["decision"] for report in row["reviews"][0]["reports"]] == ["covered", "covered"]
    prompt = fake.calls[1][2]
    assert "ORDINARY WORDS\n- Violeta\n" in prompt and "- Violeta" not in prompt.split("ORDINARY WORDS")[0]
    models(written, [{"text": "Violeta", "class": "PERSON_NAME"}])
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER, WORD]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "unlabelled value: PERSON_NAME")
    models(written, [{"text": "PO-128657", "class": "PERSON_NAME"}])  # the other look-alikes stay exempt
    assert wide_write.generate(None, sheet([NAME, NUMBER, ORDER, WORD]), "wide_test", seed=3)["status"] == "accepted"


def test_the_writer_is_told_how_to_use_an_ordinary_word_that_is_also_a_name():
    prompt = wide_write.writer_prompt(sheet([NAME, ORDER, WORD]))
    lines = prompt.split("ITEMS WITHOUT A LABEL")[1]
    assert ("- an ordinary word of the language that is also a name of persons. Use it only when a sentence that the document has anyway holds this word in "
            "its ordinary meaning, never as the name of a person, an animal or a thing. Add no sentence and no detail for it: else leave it out.\n  text: Violeta") in lines
    assert 'no "the ivy on the back wall"' in wide_write.WRITER_SYSTEM  # pilot 2: a forced sentence for an optional ordinary word
    assert lines.count("never as the name") == 1  # not for the order number
    assert "never as the name of a person, an animal, a company, a product or any other thing" in wide_write.WRITER_SYSTEM
    with pytest.raises(ValueError, match="must be a value that the writer may leave out"):
        sheet([NAME, value("V8", "person_given_name", "Violeta", "")])


@pytest.mark.parametrize("written, reason", [
    ("Affected user: P1\nGinevra Bellandi, order PO-128657.", "sheet mark in the text: P1"),  # wide_smoke2-de-000028
    ("# Exported by support, (P1) on shift\nGinevra Bellandi, order PO-128657.", "sheet mark in the text: P1"),
    ("Ginevra Bellandi, order PO-128657: wrong records, see V9 and the key.", "sheet mark in the text: V9"),  # the key of an inserted value
    ("Priority: P2, level B1, engine V6, room P10, part V8\nGinevra Bellandi, order PO-128657.", None),  # no marks that the writer saw
    ("Ginevra Bellandi, order PO-128657, pump type P1-88.", None),  # inside a text of the sheet
])
def test_a_mark_of_the_sheet_in_the_text_rejects(written, reason):
    token = value("V9", "generic_api_key", "82KwD6rQJM9UayY20948VGZiHXJnB8dE3xKJm8GA", insert=True)
    made = sheet([NAME, ORDER, value("V8", "ipv4_public", "type P1-88", "", required=False), token])
    if reason is None:
        wide_write.check_marks(written, made, [])
    else:
        with pytest.raises(Rejected, match=reason.replace("(", "\\(")):
            wide_write.check_marks(written, made, [])


def test_a_mark_inside_a_block_is_a_real_code_and_the_prompt_shows_no_key_of_a_copied_value(models):
    block = Block("B1", "table", "Name | Priority\nGinevra Bellandi | P1", [Piece(16, 32, "PERSON_NAME", "person_full_name")])
    made = sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0), NUMBER, ORDER], [block], TABLE)
    text, _, placed, _ = wide_write.insert(f"Tickets\n{placeholder('B1')}", made)
    wide_write.check_marks(text, made, placed)
    with pytest.raises(Rejected, match="sheet mark in the text: P1"):
        wide_write.check_marks(text, made, [])
    with pytest.raises(Rejected, match="sheet mark in the text: B1"):  # the live check: "see B1 lines" in a note of the writer
        wide_write.check_marks(text + "\nNote: wrong records, see B1 lines.", made, placed)
    prompt = wide_write.writer_prompt(made)
    assert not any(f"{key}:" in prompt or f"{key} " in prompt for key in ("V1", "V5", "V6", "B1")) and placeholder("B1") in prompt
    models("Ginevra Bellandi (customer no. 14999622), order PO-128657. Contact: P1 in Leeds.")
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "sheet mark in the text: P1")


URL_TEXT = ("Ginevra Bellandi, see https://www.keller-logistik.example/kontakt.\n"
            '"system": "http://terminology.hl7.org/CodeSystem/v3-ObservationValue",\n(www.hl7.org/fhir). Local: http://127.0.0.1/sync')
SITE = value("V8", "url_public", "https://www.keller-logistik.example/kontakt")


def test_a_url_that_the_writer_added_gets_the_label_url():
    """wide_smoke2-es-000020: the URL of a code system in a FHIR bundle had no label."""
    made = sheet([NAME, SITE])
    found = wide_write.label(URL_TEXT, made, {})
    urls = wide_write.label_urls(URL_TEXT, made, found)
    assert [(URL_TEXT[span.start:span.end], span.label, entity_type) for span, entity_type in urls.items()] == [
        ("http://terminology.hl7.org/CodeSystem/v3-ObservationValue", "URL", "url_public"), ("www.hl7.org/fhir", "URL", "url_public")]
    assert wide_write.label_urls("Mail g.bellandi@posteo.example or see x.example/www.pdf", sheet([NAME, EMAIL]), []) == {}  # no scheme and no www: no URL


REQUEST = ("POST /oauth/callback HTTP/1.1\nHost: auth.keller-logistik.example\nX-Forwarded-Host: cdn.example\nContent-Type: application/json\n\n"
           '{"note": "Host: api.example is the old one"}\n\nGET /health HTTP/1.1\nHost: shop.example:8443\n\nGET / HTTP/1.1\nHost: db-prod-02.internal.example.com\n'
           "\nGET / HTTP/1.1\nHost: 10.0.0.5\n\nGET / HTTP/1.1\nHost: www.keller-logistik.example\n")


def test_the_host_header_of_a_request_gets_the_label_url(models):
    """wide_pilot: 10 of 26 sheets of the layout payload got a Host header with a domain of the writer. 8 were rejected for it (unlabelled value:
    URL) and 2 were accepted with the domain unlabelled."""
    made = sheet([NAME])
    urls = wide_write.label_urls(REQUEST, made, [])
    assert [(REQUEST[span.start:span.end], span.label, entity_type) for span, entity_type in urls.items()] == [
        ("auth.keller-logistik.example", "URL", "domain_name"), ("shop.example", "URL", "domain_name"), ("www.keller-logistik.example", "URL", "url_public")]
    of_sheet = Span(REQUEST.index("auth."), REQUEST.index("auth.") + len("auth.keller-logistik.example"), "URL")  # a domain of the sheet keeps its span
    assert "auth.keller-logistik.example" not in [REQUEST[span.start:span.end] for span in wide_write.label_urls(REQUEST, made, [of_sheet])]
    with pytest.raises(Rejected, match="URL with a name or a login of a person of the sheet"):
        wide_write.label_urls("GET / HTTP/1.1\nHost: bellandi.example\n", made, [])
    written = "POST /orders HTTP/1.1\nHost: shop.example:8443\n\n" + WRITTEN
    models(written, [{"text": "shop.example", "class": "URL"}])
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert row["status"] == "accepted" and row["urls_by_rule"] == ["shop.example"] and row["reviews"][0]["reports"][0]["decision"] == "covered"
    assert ("shop.example", "URL", "domain_name") in [(written[span["start"]:span["end"]], span["label"], entity_type) for span, entity_type in zip(row["spans"], row["span_types"])]
    other = written.replace("shop.example", "shop.keller-logistik.com")
    models(other, [{"text": "shop.keller-logistik.com", "class": "HOSTNAME"}])  # the reviewers still judge it: a name inside a network is no URL
    assert wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)["reason"] == "unlabelled value: HOSTNAME"


@pytest.mark.parametrize("url", [
    "https://www.ginevra-bellandi.example",  # the page of the person
    "https://uni.example/staff/G.BELLANDI",
    "https://app.example/users/gbell87/orders",  # the login of the person
    "https://news.example/unsubscribe?m=g.bellandi%40posteo.example",  # the e-mail address, URL-encoded
])
def test_a_url_with_a_name_a_login_or_an_address_of_a_sheet_person_rejects(url):
    made = sheet([NAME, EMAIL, value("V8", "login_name", "gbell87")])
    text = f"Ginevra Bellandi, g.bellandi@posteo.example, login gbell87. Link: {url}"
    with pytest.raises(Rejected, match="URL with a name or a login of a person of the sheet"):
        wide_write.label_urls(text, made, wide_write.label(text, made, {}))


def test_the_reviewers_still_judge_a_url_that_code_labelled(models):
    written = WRITTEN + " Code system: http://terminology.hl7.org/CodeSystem/v3."
    url = "http://terminology.hl7.org/CodeSystem/v3"
    fake = models(written, [{"text": url, "class": "URL"}, {"text": "terminology.hl7.org", "class": "URL"}, {"text": "http://127.0.0.1:8080/x", "class": "URL"}])
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert row["status"] == "accepted" and [report["decision"] for report in row["reviews"][0]["reports"]] == ["covered", "covered", "never labelled"]
    assert (url, "URL", "url_public") in [(written[span["start"]:span["end"]], span["label"], entity_type) for span, entity_type in zip(row["spans"], row["span_types"])]
    prompt = fake.calls[1][2]
    assert f"PUBLIC URLS\n- {url}\n" in prompt and url not in prompt.split("PUBLIC URLS")[0]
    assert row["urls_by_rule"] == [url]
    for label_class in ("PROFILE_URL", "API_KEY_TOKEN"):  # more than a public address: the page of a person, a secret
        models(written, [{"text": url, "class": label_class}])
        row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
        assert (row["status"], row["reason"]) == ("rejected", f"unlabelled value: {label_class}")


def german(values: list[SheetValue]) -> WideSheet:
    made = sheet(values)
    made.lang, made.country = "de", "DE"
    return made


FAMILY = value("V8", "person_family_name", "Kaiser", person=0)
PARTY = value("V9", "union_or_party_name", "Schweizerische Volkspartei")
PARISH = value("V9", "religious_community_name", "Katholische Kirchengemeinde St. Bonifatius Kranichfeld")


def test_a_german_name_before_a_genitive_s_is_labelled_without_the_s():
    """wide_smoke3-de-000001: "Kaisers Ansprüche" had no label and a reviewer rejected the document."""
    text = "Familienname: Kaiser\nKaisers Ansprüche werden geprüft, auch in Kaiserslautern und bei Kaiserschmarrn."
    assert spans_of(text, german([FAMILY])) == [(14, "Kaiser", "PERSON_NAME"), (21, "Kaiser", "PERSON_NAME")]
    wide_write.check_labels(text, german([FAMILY]), wide_write.label(text, german([FAMILY]), {}), ())
    assert spans_of(text, sheet([FAMILY])) == [(14, "Kaiser", "PERSON_NAME")]  # English: no genitive "s" without an apostrophe
    long_name = value("V8", "person_family_name", "Schneider", person=0)
    text = "Name: Schneider. Schneiders Antrag liegt vor."
    assert [found[1] for found in spans_of(text, german([long_name]))] == ["Schneider", "Schneider"]
    wide_write.check_labels(text, german([long_name]), wide_write.label(text, german([long_name]), {}), ())  # not "glued to a word"
    carried = value("V8", "person_family_name", "Herrn Kaiser", "Kaiser", person=0)
    assert spans_of("Wir prüfen Herrn Kaisers Ansprüche.", german([carried])) == [(17, "Kaiser", "PERSON_NAME")]


@pytest.mark.parametrize("org, text, labelled", [
    (PARTY, "ein Inserat der Schweizerischen Volkspartei zur Spitalpolitik", "Schweizerischen Volkspartei"),  # wide_smoke2-de-000034
    (PARISH, "willkommen in der Katholischen Kirchengemeinde St. Bonifatius Kranichfeld.", "Katholischen Kirchengemeinde St. Bonifatius Kranichfeld"),
    (PARTY, "die Schweizerische Volkspartei lädt ein", "Schweizerische Volkspartei"),
    (PARTY, "die Schweizerischer Volksparteien", None),  # the last word takes no ending
    (PARTY, "die Schweizerischste Volkspartei", None),
    (value("V9", "company_name", "Verein der Freunde"), "beim Verein den Freunde", None),  # "der" is no adjective
])
def test_a_german_organisation_name_with_an_inflected_adjective_is_labelled_as_written(org, text, labelled):
    if labelled is None:
        with pytest.raises(Rejected, match=f"value missing: {org.entity_type}"):
            wide_write.label(text, german([org]), {})
    else:
        assert labels(text, german([org])) == [(labelled, "ORGANIZATION", org.entity_type)]
        if labelled != org.text:
            with pytest.raises(Rejected, match=f"value missing: {org.entity_type}"):
                wide_write.label(text, sheet([org]), {})  # only in a German document


def test_a_report_of_a_german_name_with_its_genitive_s_is_covered(models):
    written = "Herr Kaiser hat geschrieben.\nKaisers Ansprüche werden in Leeds geprüft."  # a prose document: no field label before the name
    models(written, [{"text": "Kaisers", "class": "PERSON_NAME"}])
    row = wide_write.generate(None, german([FAMILY]), "wide_test", seed=3)
    assert (row["status"], row["reviews"][0]["reports"][0]["decision"]) == ("accepted", "covered")
    models(written.replace("Kaisers Ansprüche", "Kaisersohns Ansprüche"), [{"text": "Kaisersohns", "class": "PERSON_NAME"}])
    assert wide_write.generate(None, german([FAMILY]), "wide_test", seed=3)["reason"] == "unlabelled value: PERSON_NAME"


ANSWER, THINKING = SimpleNamespace(type="text", text='{"text": "ok"}'), SimpleNamespace(type="thinking", thinking="")


class FakeClient:
    """Stands for the Anthropic client: keeps the request and gives one response."""

    def __init__(self, stop_reason: str, content: list):
        self.messages, self.stop_reason, self.content, self.request = self, stop_reason, content, None

    def create(self, **request):
        self.request = request
        usage = SimpleNamespace(input_tokens=665, cache_creation_input_tokens=None, cache_read_input_tokens=2697, output_tokens=49)
        return SimpleNamespace(stop_reason=self.stop_reason, content=self.content, usage=usage)


def test_call_marks_the_system_prompt_for_the_cache_and_counts_the_cache_tokens():
    client = FakeClient("end_turn", [THINKING, ANSWER])
    answer, usage = write.call(client, "claude-sonnet-5-5", "SYSTEM", "PROMPT", write.TEXT_SCHEMA, max_tokens=3000)
    assert answer == {"text": "ok"}
    assert usage == {"input_tokens": 665, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 2697, "output_tokens": 49}
    assert client.request["system"] == [{"type": "text", "text": "SYSTEM", "cache_control": {"type": "ephemeral"}}]
    assert client.request["max_tokens"] == 3000 and "thinking" not in client.request  # the model decides how much it thinks


@pytest.mark.parametrize("stop_reason, content, accepted", [
    ("max_tokens", [ANSWER, THINKING], True),  # wide_smoke3-en-000007: Sonnet thought after its answer, up to the limit
    ("max_tokens", [THINKING, ANSWER, THINKING], True),
    ("max_tokens", [THINKING], False),  # cut before the answer
    ("max_tokens", [THINKING, SimpleNamespace(type="text", text='{"text": "o')], False),  # cut inside the answer
    ("refusal", [ANSWER, THINKING], False),
])
def test_a_response_that_is_cut_after_its_answer_counts(stop_reason, content, accepted):
    client = FakeClient(stop_reason, content)
    if accepted:
        assert write.call(client, "claude-sonnet-5-5", "SYSTEM", "PROMPT", write.TEXT_SCHEMA, max_tokens=3000)[0] == {"text": "ok"}
    else:
        with pytest.raises(Rejected, match=f"stop_reason {stop_reason}"):  # no retry and no other model
            write.call(client, "claude-sonnet-5-5", "SYSTEM", "PROMPT", write.TEXT_SCHEMA, max_tokens=3000)


@pytest.mark.parametrize("layout, text, table, problem", [
    ("json", '{"a": [1, 2]}', "", ""),
    ("json", '{"a": 1}\n{"a": 2}\n', "", ""),  # JSON Lines
    ("json", '{"users": [\n{"a": 1}\n{"a": 2}\n]}', "", "Expecting ',' delimiter at line 3"),  # wide_smoke2-en-000019: JSON Lines inside an array
    ("json", 'Export of today\n{"a": 1}', "", "Expecting value at line 1"),
    ("json", '{"a": 1}\n[2]', "", "Extra data at line 2"),  # lines that are no objects
    ("xml", '<?xml version="1.0" encoding="UTF-8"?>\n<a><b x="1"/></a>\n<!-- end -->', "", ""),
    ("xml", "<b/>\n<a></a>", "", "junk after document element: line 2, column 0"),  # wide_smoke2-es-000034: two root elements
    ("csv", "# export of today\na;b\n\n1;2\n\"x;y\";3\n", "a;b\n1;2", ""),
    ("csv", "id,note\n1,ok\na|b\n1|2", "a|b\n1|2", "rows of 1 and 2 columns"),  # wide_smoke2-it-000011: a block with another delimiter
    ("csv", "Dear all, here it is, the export:\na,b\n1,2", "a,b\n1,2", "rows of 2 and 3 columns"),
    ("csv", "a,b\n1,2\n3", "a,b\n1,2\n3", "rows of 1 and 2 columns"),
])
def test_file_problem(layout, text, table, problem):
    assert wide_write.file_problem(text, layout, table) == problem


def test_a_data_file_that_does_not_parse_rejects(models):
    block = Block("B1", "json", '{"name": "Ginevra Bellandi"}\n{"name": ""}', [Piece(10, 26, "PERSON_NAME", "person_full_name")])
    made = sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0)], [block], JSON)
    models(f'{{"town": "Leeds", "users": [\n{placeholder("B1")}\n]}}')
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "file does not parse: json: Expecting ',' delimiter at line 3")
    models(f'{{"town": "Leeds"}}\n{placeholder("B1")}')
    assert wide_write.generate(None, made, "wide_test", seed=3)["status"] == "accepted"
    models(f"Results of Leeds\n{placeholder('B1')}")  # the same block in a document that is no data file
    assert wide_write.generate(None, sheet(made.values, [Block("B1", "table", block.text, block.pieces)], TABLE), "wide_test", seed=3)["status"] == "accepted"
    with pytest.raises(ValueError, match="B1: the block is no valid json"):
        sheet(made.values, [Block("B1", "json", '{"name": "Ginevra Bellandi"', block.pieces)], JSON)


def test_a_post_transform_that_breaks_a_data_file_rejects(models, monkeypatch):
    """wide_smoke-it-000015: typographic_noise put "<" and ">" around a value of an XML file. The transform of the test stands for any
    transform that leaves a file that does not parse."""
    block = Block("B1", "xml", "<name>Ginevra Bellandi</name>", [Piece(6, 22, "PERSON_NAME", "person_full_name")])
    made = sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0)], [block], XML, post_variations=["typographic_noise"])
    models(f"<export>\n  <town>Leeds</town>\n  {placeholder('B1')}\n</export>")
    assert wide_write.generate(None, made, "wide_test", seed=3)["status"] == "accepted"
    monkeypatch.setattr(wide_write.wide_post, "apply", lambda doc, variations, rng: replace(doc, text=doc.text[:-1] + "<"))
    assert wide_write.generate(None, made, "wide_test", seed=3)["reason"].startswith("file does not parse after a post transform: xml: ")


def test_the_line_of_a_block_says_how_the_block_stands_in_the_file():
    mark = placeholder("B1")
    assert wide_write.block_line(Block("B1", "json", '{\n  "a": 1\n}', [])) == (
        f'- {mark}: one JSON object with the fields of one record (3 lines). Write the mark where a JSON value stands: after a key of yours and its colon, '
        "not between quotes, with a comma after it only when another key follows. Your key says what the block is in this file (the person by role, the "
        'order, the device, the list of entries): never a word such as record, data, item or result. A program puts it there. It starts with the line "{".')
    assert "starts with" not in wide_write.block_line(Block("B1", "json", '{"a": 1}', []))  # the first line of a block of one line is the whole block
    assert "one JSON array of records (6 characters on one line)" in wide_write.block_line(Block("B1", "json", "[1, 2]", []))
    lines = wide_write.block_line(Block("B1", "json", '{"a": 1}\n{"a": 2}', []))
    assert "JSON Lines (2 lines, one JSON object on each line). The whole file is JSON Lines: write the mark alone on its line" in lines
    assert "inside the element of yours that holds them" in wide_write.block_line(Block("B1", "xml", "<a>\n  <b>1</b>\n</a>", []))
    table = wide_write.block_line(Block("B1", "csv", 'Nom, prénom;Âge\n"x;y";3\nz;4', []))
    # The header row is no record: a writer that reads "3 rows" writes "Records: 3" over two records (wide_pilot-es-000054, es-000172, it-000140).
    assert "the rows of the file (a header row and 2 records, 2 columns; the delimiter is a semicolon)" in table
    assert "The block is the whole file: write the mark alone on its line and nothing else." in table and "no count of the rows" in table  # lead decision D2
    rows = Block("B1", "csv", "Name,Age\nGinevra Bellandi,41", [Piece(9, 25, "PERSON_NAME", "person_full_name")])
    prompt = wide_write.writer_prompt(sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0)], [rows], CSV, words=400))
    assert "Length: the block alone.\n" in prompt  # not 50 lines of comments
    outside = [value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0), ORDER, value("V8", "ipv4_public", "10.9.10", "", required=False)]
    with pytest.raises(ValueError, match="a CSV sheet with a text outside its block: V6, V8"):  # lead decision D2: no value in a comment line
        wide_write.writer_prompt(sheet(outside, [rows], CSV, words=400))
    assert "comment line that" not in table and "No comment line" in table
    bare = Block("B1", "csv", "Ginevra Bellandi,41\nBo Li,39", [Piece(0, 16, "PERSON_NAME", "person_full_name")])
    assert "(2 records without a header row, 2 columns" in wide_write.block_line(bare) and "header row too" not in wide_write.block_line(bare)
    assert wide_write.block_line(BLOCK).startswith(f"- {mark}: a part in the layout 'table' (2 lines). Write the mark alone on its line. A program puts it there.")


@pytest.mark.parametrize("layout", ["json", "xml", "csv"])
def test_a_rendered_block_put_in_as_its_line_says_gives_a_valid_file(layout):
    """Blocks of wide_render in every style of the data-file layouts: the file that the writer prompt asks for parses."""
    records = [[wide_render.Field("Name", 'Zoë "Zed" O\'Hara'), wide_render.Field("Note", "a;b,c|d"), wide_render.Field("Qty", "3")],
               [wide_render.Field("Name", "Bo"), wide_render.Field("Note", ""), wide_render.Field("Qty", "12")]]
    rng = random.Random(f"block in a file {layout}")
    seen = set()
    for _ in range(200):
        block = Block("B1", layout, wide_render.render(rng, layout, records[:rng.randint(1, 2)], "fr")[0], [])
        mark, line = placeholder("B1"), wide_write.block_line(block)
        if layout == "xml":
            assert not block.text.startswith("<?xml")  # the declaration is the first line of the file, never of a block
            written = f'<?xml version="1.0" encoding="UTF-8"?>\n<export>\n  <date>2026-03-14</date>\n  {mark}\n</export>'
        elif layout == "csv":
            written = f"# export of 2026-03-14\n{mark}\n# end"
        elif "JSON Lines" in line:
            written = f'{{"export": "2026-03-14"}}\n{mark}'
        else:
            written = f'{{\n  "export": "2026-03-14",\n  "records": {mark}\n}}'
        made = sheet([], [block], {"json": JSON, "xml": XML, "csv": CSV}[layout])
        wide_write.check_file(wide_write.insert(written, made)[0], made, after_post=False)
        seen.add(line.split("(")[0])
    assert len(seen) == (3 if layout == "json" else 1)  # json: an object, an array and JSON Lines


def test_the_reviewers_are_told_what_is_no_name_of_a_person():
    system = wide_write.REVIEWER_SYSTEM
    for words in ("a word of a dialect or of slang, a typing error", "a word that stands for a person without a name (Anon.", "the name of an animal",
                  "a name that commemorates a person in the name of a school, a hospital", "Ospedale Giuseppe Moscati", "Praxis Dr. Anna Keller",
                  "flight and train numbers", "a mark or a mask that stands in place of a whole value ([NAME], <EMAIL>, XXXX, ***, [MASKED])"):
        assert words in system


# ---------- round 2: cue check, reviewer decision, names, German genitive, look-alikes, inserted texts ----------

CODE, MARKUP, LOG = "software_source_fixture", "support_kb_article", "telecom_radius_log"


def in_country(values: list[SheetValue], lang: str, country: str, document_type: str = PROSE) -> WideSheet:
    made = sheet(values, document_type=document_type)
    made.lang, made.country = lang, country
    return made


def test_the_document_types_of_round_2_have_their_layouts():
    assert [taxonomy.DOCUMENT[document_type].layout for document_type in (CODE, MARKUP, LOG)] == ["code", "markup", "log"]


@pytest.mark.parametrize("text, document_type, accepted", [
    ('<label for="n">Customer no.</label>\n<input id="n" value="14999622">', MARKUP, True),  # wide_pilot-it-000118: the label element above its input
    ("# Customer no. of the test account\nACCOUNT = '14999622'", CODE, True),  # wide_pilot-pt-000175: a comment line above an assignment
    ("   name  Customer no.\n0  Bo    14999622", CODE, True),  # wide_pilot-pt-000188: the header of a printed data frame
    ("# Customer no.\n\nACCOUNT = '14999622'", CODE, False),  # not over an empty line
    ("# Customer no.\nimport os\nACCOUNT = '14999622'", CODE, False),  # not two lines above
    ("Customer no.\n14999622", FORM, False),  # only code and markup
])
def test_in_code_and_markup_the_cue_may_stand_in_the_line_above(text, document_type, accepted):
    made = sheet([NUMBER], document_type=document_type)
    found = wide_write.label(text, made, {})
    if accepted:
        wide_write.check_labels(text, made, found, ())
    else:
        with pytest.raises(Rejected, match="cue missing: customer_number"):
            wide_write.check_labels(text, made, found, ())


@pytest.mark.parametrize("lang, country, entity_type, cue, secret, text, accepted", [
    ("fr", "QC", "password_human_chosen", "password", "stephen123.", "- **Mot de passe partagé** : stephen123.", True),  # wide_pilot-fr-000112
    ("pt", "PT", "login_name", "user", "pacheco.fernao", "Utilizador: pacheco.fernao", True),  # wide_pilot-pt-000161
    ("pt", "PT", "login_name", "user", "pacheco.fernao", "Conta: pacheco.fernao", False),  # no field label of the type
    ("fr", "QC", "password_human_chosen", "password", "stephen123.", "Le mot de passerelle : stephen123.", False),  # a label inside a longer word is no label
    ("en", "GB", "login_name", "user", "pacheco.fernao", "Utilizador: pacheco.fernao", False),  # a label of another language
])
def test_a_field_label_of_the_type_in_the_language_of_the_document_is_a_cue(lang, country, entity_type, cue, secret, text, accepted):
    """The sheet cue is an English key word and the writer wrote the field label of the document language. The labels come from the pools
    of the makers (makers.common.field_labels), the lists from which a maker draws the cue of such a value."""
    made = in_country([value("V8", entity_type, secret, cue=cue)], lang, country)
    found = wide_write.label(text, made, {})
    if accepted:
        wide_write.check_labels(text, made, found, ())
    else:
        with pytest.raises(Rejected, match=f"cue missing: {entity_type}"):
            wide_write.check_labels(text, made, found, ())


@pytest.mark.parametrize("report, decision", [
    ({"text": "91", "class": "DATE_OF_BIRTH"}, "an age, no date"),  # wide_pilot-en-000110: "frankly at 91 you've earned a rest"
    ({"text": "1991", "class": "DATE_OF_BIRTH"}, "unlisted"),  # a year of birth
    ({"text": "91", "class": "PIN_OR_CODE"}, "unlisted"),
    ({"text": "example.invalid", "class": "URL"}, "never labelled"),  # wide_pilot-en-000117
    ({"text": "db.shop.test:5432", "class": "HOSTNAME"}, "never labelled"),
    ({"text": "localhost", "class": "HOSTNAME"}, "never labelled"),
    ({"text": "oncall@localhost", "class": "EMAIL"}, "unlisted"),  # wide_pilot-it-000013: a mailbox is a value
    ({"text": "example.invalid.attacker.com", "class": "URL"}, "unlisted"),  # a real domain
    ({"text": "https://clinic.example/patients/448213", "class": "PROFILE_URL"}, "unlisted"),  # the record of a person
    ({"text": "23/5/2022", "class": "PERSON_NAME"}, "a date, no name"),  # wide_fix4_writer-pt-000010: '"ultimo_contacto": "23/5/2022"'
    ({"text": "Marta 23/5/2022", "class": "PERSON_NAME"}, "unlisted"),  # a name beside the date is still a name
    ({"text": "23/5/2022", "class": "PIN_OR_CODE"}, "unlisted"),  # a date can be a code
])
def test_reports_that_do_not_reject(models, report, decision):
    written = (WRITTEN + " At 91 or since 1991, see example.invalid, db.shop.test:5432, localhost, oncall@localhost, example.invalid.attacker.com "
               "and the page of the patient, https://clinic.example/patients/448213 in short. Last contact with Marta 23/5/2022.")
    models(written, [report])
    made = sheet([NAME, NUMBER, ORDER])
    made.sheet_variations = []
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert row["reviews"][0]["reports"][0]["decision"] == decision
    assert (row["status"] == "accepted") == (decision != "unlisted")


def test_a_name_that_the_sheet_put_inside_a_thing_is_no_name_inside_a_thing(models):
    """wide_pilot-en-000110: a reviewer gave "Divya's AirPods backup.pdf" as the name of a thing around the labelled name. The sheet value
    person_name_in_identifier is "Divya's AirPods": the sheet put the name there, and the name piece has its label."""
    device = value("V8", "person_name_in_identifier", "Ginevra's AirPods", "Ginevra", person=0)
    written = WRITTEN + " The file Ginevra's AirPods backup.pdf is attached."
    models(written, things=["Ginevra's AirPods backup.pdf"])
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER, device]), "wide_test", seed=3)
    assert (row["status"], row["reviews"][0]["name_in_thing"][0]["decision"]) == ("accepted", "no labelled name inside")
    models(WRITTEN + " Send it to Bellandi Logistics Ltd.", things=["Bellandi Logistics Ltd"])  # a name that the writer put inside a thing
    family = value("V9", "person_family_name", "Bellandi", person=0)
    assert wide_write.generate(None, sheet([NAME, NUMBER, ORDER, family]), "wide_test", seed=3)["reason"] == "name of a person inside the name of a thing"


GIVEN, SURNAME = value("V8", "person_given_name", "Peppino", person=0), value("V9", "person_family_name", "Agnelli", person=0)


@pytest.mark.parametrize("text, expected", [
    ("A: Peppino Agnelli", [("Peppino Agnelli", "PERSON_NAME", "person_full_name")]),  # wide_pilot-it-000012
    ("Agnelli, Peppino wrote.", [("Agnelli, Peppino", "PERSON_NAME", "person_full_name")]),  # wide_pilot-es-000184 "Moreno, Julia"
    ("PEPPINO AGNELLI", [("PEPPINO AGNELLI", "PERSON_NAME", "person_full_name")]),
    ("Peppino | Agnelli", [("Peppino", "PERSON_NAME", "person_given_name"), ("Agnelli", "PERSON_NAME", "person_family_name")]),  # two cells
    ("Peppino\nAgnelli", [("Peppino", "PERSON_NAME", "person_given_name"), ("Agnelli", "PERSON_NAME", "person_family_name")]),  # two lines
    ("Peppino and Agnelli", [("Peppino", "PERSON_NAME", "person_given_name"), ("Agnelli", "PERSON_NAME", "person_family_name")]),
])
def test_two_names_of_one_person_next_to_each_other_are_one_span(text, expected):
    assert labels(text, sheet([GIVEN, SURNAME])) == expected


def test_names_of_two_persons_next_to_each_other_stay_two_spans():
    made = sheet([GIVEN])
    made.persons.append(SheetPerson("Bo", "Lindqvist", "M", "1990-01-01", "a colleague"))
    made.values.append(value("V9", "person_family_name", "Lindqvist", person=1))
    assert [found[0] for found in labels("Present: Peppino, Lindqvist", made)] == ["Peppino", "Lindqvist"]
    town = value("V9", "city", "Agnelli")  # a place after the name of a person is no part of the name
    assert [found[:2] for found in labels("Peppino Agnelli", sheet([GIVEN, town]))] == [("Peppino", "PERSON_NAME"), ("Agnelli", "LOCATION")]


def test_in_a_french_document_m_before_a_surname_is_the_title():
    """wide_pilot-fr-000016: "Signature : M. Hoffmann" had the span "M. Hoffmann", made from the initial of Marie-Christine. A French
    reader reads Monsieur Hoffmann, and a title stays outside the span."""
    signature = value("V8", "person_signature_block", "Signature : M. Hoffmann", "M. Hoffmann", person=0)
    text = "Lu et approuvé. Signature : M. Hoffmann"
    french = in_country([signature], "fr", "FR")
    assert spans_of(text, french) == [(text.index("Hoffmann"), "Hoffmann", "PERSON_NAME")]
    wide_write.check_labels(text, french, wide_write.label(text, french, {}), ())  # "M." without a label is no unlabelled variant
    assert [found[1] for found in spans_of(text, sheet([signature]))] == ["M. Hoffmann"]  # English: an initial
    other = value("V8", "person_signature_block", "Signature : J. Hoffmann", "J. Hoffmann", person=0)
    assert [found[1] for found in spans_of("Signature : J. Hoffmann", in_country([other], "fr", "FR"))] == ["J. Hoffmann"]


COURT = value("V9", "public_body_name", "Appellationsgericht Basel-Stadt")


@pytest.mark.parametrize("org, text, labelled", [
    (COURT, "Das Schreiben des Appellationsgerichts Basel-Stadt liegt vor.", "Appellationsgerichts Basel-Stadt"),  # wide_pilot-de-000142
    (value("V9", "public_body_name", "Regionalgericht Berner Jura-Seeland"), "Die Anfrage des Regionalgerichts Berner Jura-Seeland ist offen.",
     "Regionalgerichts Berner Jura-Seeland"),  # wide_pilot-de-000161
    (value("V9", "company_name", "Deutsches Rotes Kreuz"), "ein Helfer des Deutschen Roten Kreuzes kam", "Deutschen Roten Kreuzes"),
    (value("V9", "public_body_name", "Bundesamt für Statistik"), "laut Zahlen des Bundesamtes für Statistik", "Bundesamtes für Statistik"),
    (value("V9", "public_body_name", "Bundeskriminalamt"), "ein Bericht des Bundeskriminalamts.", "Bundeskriminalamts"),
    (COURT, "am Appellationsgericht Basel-Stadt", "Appellationsgericht Basel-Stadt"),
    (COURT, "die Appellationsgerichte Basel-Stadt", None),  # a plural is another thing
    (COURT, "der Appellationsgerichtshof Basel-Stadt", None),  # a longer word
    (COURT, "des Appellationsgericht Basel-Stadts", None),  # only the head noun takes the ending
    (value("V9", "company_name", "SBB Cargo"), "die Züge des SBBs Cargo", None),  # an acronym is no head noun
])
def test_a_german_organisation_name_with_its_head_noun_in_the_genitive_is_labelled_as_written(org, text, labelled):
    if labelled is None:
        with pytest.raises(Rejected, match=f"value missing: {org.entity_type}"):
            wide_write.label(text, german([org]), {})
    else:
        assert labels(text, german([org])) == [(labelled, "ORGANIZATION", org.entity_type)]
        if labelled != org.text:
            with pytest.raises(Rejected, match=f"value missing: {org.entity_type}"):
                wide_write.label(text, sheet([org]), {})  # only in a German document


WEIGHT = value("V8", "height_or_weight", "33 kg", "", required=False)
CLOCK = value("V9", "datetime_timestamp", "17:55", "")
SHORT_NUMBER = value("V10", "phone_us", "15", "", required=False)  # an emergency number


@pytest.mark.parametrize("text, quote, label_class, reason", [
    ("Weight at last check: 33 kg", "33 kg", "PHYSICAL_DESCRIPTION", "annotated span on a look-alike: PHYSICAL_DESCRIPTION"),  # wide_pilot-en-000029
    ("Weight at last check: 33 kg", "last check: 33", "HEALTH_CONDITION", "annotated span on a look-alike: HEALTH_CONDITION"),  # a part is enough
    ("The parcel of 33 kg left Leeds.", "Leeds", "LOCATION", None),
    ("Parcel 133 kg, lane 4", "133 kg", "AMOUNT", None),  # the look-alike inside a longer number is another string
    ("Created on 17.02.2025, 17:55", "17.02.2025, 17:55", "TIMESTAMP", None),  # wide_pilot-de-000089: a time stamp with its day is one span (v2: TIMESTAMP)
    ("Created on 17.02.2025, 17:55", "17.02.2025, 17:55", "DATE", None),  # the same span with the other class of the DATE family
    ("Opens at 17:55 sharp", "17:55", "TIMESTAMP", "annotated span on a look-alike: TIMESTAMP"),  # a time of day alone has no label
    ("Opens at 17:55 sharp", "17:55", "DATE", "annotated span on a look-alike: DATE"),
    ("Appel du 15/10/2025", "15/10/2025", "DATE", None),  # wide_pilot-fr-000158: the day of a date is not the emergency number 15
    ("Appel du 03.10.15", "03.10.15", "DATE", None),
    ("Faites le 15, puis attendez.", "15", "AGE", "annotated span on a look-alike: AGE"),  # a comma before a space joins nothing
])
def test_a_span_of_the_annotator_on_a_lookalike_rejects(text, quote, label_class, reason):
    """Lead decision D3. wide_pilot: 6 of 760 accepted documents that could be replayed; 3 are time stamps, which are right."""
    start = text.index(quote)
    annotated = [Span(start, start + len(quote), label_class)]
    made = sheet([WEIGHT, CLOCK, SHORT_NUMBER], words=10)
    if reason is None:
        wide_write.check_lookalikes(text, made, annotated, ())
    else:
        with pytest.raises(Rejected, match=reason):
            wide_write.check_lookalikes(text, made, annotated, ())


def test_generate_rejects_a_span_of_the_annotator_on_a_lookalike(models, monkeypatch):
    written = WRITTEN + " Her weight at the last check was 33 kg."
    models(written)
    monkeypatch.setattr(wide_write.wide_annotate, "annotate", lambda client, made, text, spans: annotated(text, {"33 kg": "height_or_weight"}))
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER, WEIGHT]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "annotated span on a look-alike: PHYSICAL_DESCRIPTION")
    assert row["usage"][-1]["step"] == "annotate"  # the tokens of the annotation are kept
    assert "Each one is a fact about a thing, a process or the organisation and never about a person" in wide_write.WRITER_SYSTEM


PEM = value("V8", "pem_private_key", '"private_key": "-----BEGIN PRIVATE KEY-----"', "-----BEGIN PRIVATE KEY-----", insert=True)


@pytest.mark.parametrize("written, text", [
    ('{\n  "project": "x",\n  "private_key": "⟦V8⟧"\n}', '{\n  "project": "x",\n  "private_key": "-----BEGIN PRIVATE KEY-----"\n}'),  # wide_pilot-it-000084
    ('{\n  "project": "x",\n  ⟦V8⟧\n}', '{\n  "project": "x",\n  "private_key": "-----BEGIN PRIVATE KEY-----"\n}'),  # as the prompt asks
])
def test_the_carrier_of_an_inserted_value_stands_once(written, text):
    """wide_pilot: 14 of 27 inserted values with a carrier had the carrier twice ('"private_key": ""private_key": "-----BEGIN ...""',
    'JWT_SECRET="JWT_SECRET="..."'), 10 of them in accepted documents."""
    made = sheet([PEM])
    final, inserted, placed, _ = wide_write.insert(written, made)
    assert final == text
    assert [(final[span.start:span.end], span.label) for span in inserted] == [("-----BEGIN PRIVATE KEY-----", "PRIVATE_KEY")]
    assert [final[start:end] for start, end in placed] == [PEM.text]


@pytest.mark.parametrize("written", [
    'private_key = "⟦V8⟧"',  # wide_pilot-en-000062: the key in another syntax
    '"private_key": ⟦V8⟧',
    "'private_key': '⟦V8⟧'",
])
def test_a_carrier_that_the_writer_wrote_in_part_rejects(written):
    with pytest.raises(Rejected, match="carrier written twice: pem_private_key"):
        wide_write.insert(written, sheet([PEM]))


def test_two_inserted_values_side_by_side_keep_their_own_carriers():
    first = value("V8", "generic_api_key", "A=" + "k" * 30, "k" * 30, insert=True)
    second = value("V9", "generic_api_key", "B=" + "m" * 30, "m" * 30, insert=True)
    final, inserted, _, _ = wide_write.insert("A=⟦V8⟧;B=⟦V9⟧", sheet([first, second]))
    assert final == f"A={'k' * 30};B={'m' * 30}" and [final[span.start:span.end] for span in inserted] == ["k" * 30, "m" * 30]


CSV_BLOCK = Block("B1", "csv", '"Name";"Age"\n"Ginevra Bellandi";"41"', [Piece(14, 30, "PERSON_NAME", "person_full_name")])
MARKDOWN_BLOCK = Block("B1", "table", "| Field | Value |\n| --- | --- |\n| Name | Ginevra Bellandi |", [Piece(41, 57, "PERSON_NAME", "person_full_name")])
IN_ROWS = [value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0)]


@pytest.mark.parametrize("block, document_type, written, text", [
    (CSV_BLOCK, CSV, '"Name";"Age"\n⟦B1⟧', CSV_BLOCK.text),  # wide_pilot-es-000057
    (CSV_BLOCK, CSV, 'name;age\n⟦B1⟧', CSV_BLOCK.text),  # the same row without quotes and capitals
    (MARKDOWN_BLOCK, TABLE, "Log of today\nField | Value\n⟦B1⟧\nEnd.", f"Log of today\n{MARKDOWN_BLOCK.text}\nEnd."),  # wide_pilot-fr-000129
    (MARKDOWN_BLOCK, TABLE, "Log\n| Field | Value |\n|---|---|\n⟦B1⟧", f"Log\n{MARKDOWN_BLOCK.text}"),  # the rule line too
    (MARKDOWN_BLOCK, TABLE, "Field and value\n⟦B1⟧", f"Field and value\n{MARKDOWN_BLOCK.text}"),  # another line stays
])
def test_a_header_row_that_the_writer_wrote_above_the_mark_is_taken_out(block, document_type, written, text):
    """wide_pilot: 6 of 49 CSV documents and 1 table had the header row twice."""
    made = sheet(IN_ROWS, [block], document_type)
    final, inserted, _, _ = wide_write.insert(written, made)
    assert final == text and [final[span.start:span.end] for span in inserted] == ["Ginevra Bellandi"]
    wide_write.check_blocks(final, made)


def test_a_header_row_at_another_place_rejects():
    made = sheet(IN_ROWS, [MARKDOWN_BLOCK], TABLE)
    final = wide_write.insert("| Field | Value |\n\nSee below.\n⟦B1⟧", made)[0]
    with pytest.raises(Rejected, match="header row of a block twice: B1"):
        wide_write.check_blocks(final, made)
    wide_write.check_blocks(wide_write.insert("Fields and values\n⟦B1⟧\n| --- | --- |", made)[0], made)  # a rule line has no letter: no header row


def test_the_persons_lines_say_how_to_name_each_person():
    """wide_pilot: 12 rejects for an invented name in transcripts and chats, 9 for a shortened name in e-mails and fixed-width files."""
    full = value("V1", "person_full_name", "Ginevra Bellandi", person=0, forms=["Ginevra", "Ms Bellandi"])
    made = sheet([full], document_type=TRANSCRIPT)
    made.persons += [SheetPerson("Bo", "Lindqvist", "M", "1990-01-01", "the agent"), SheetPerson("Ada", "Okoye", "F", "1975-01-01", "a witness")]
    made.values.append(value("V8", "person_signature_block", "Signed: B. Lindqvist", "B. Lindqvist", person=1))
    wide_write.check_sheet(made)
    prompt = wide_write.writer_prompt(made)
    assert "- P1: the patient (a woman of 41). Named only as: Ginevra Bellandi; Ginevra; Ms Bellandi." in prompt
    no_name = "No name to write: in running text the role, in the words of the language of the document; a field for the name of this person stays empty."
    assert f"- P2: the agent (a man of 36). {no_name}" in prompt  # a name in a carrier only
    assert f"- P3: a witness (a woman of 51). {no_name}" in prompt


def test_the_layout_notes_say_what_to_write_where_the_sheet_gives_no_value():
    notes = wide_write.LAYOUT_NOTES
    assert "A field for a host, an address, a user, a session, a token or a device id that the sheet cannot fill is no field of this log" in notes["log"]
    assert "no ticket, batch, job or order number of your own" in notes["log"]
    assert "never a name that you invent" in notes["chat"] and "a speaker label that is a role" in notes["transcript"]
    assert "never spells a name, a plate or a number letter by letter" in notes["transcript"]  # en-000162, pt-000194, it-000109
    assert "a voicemail, a dictation or a voice note has one speaker and is no dialogue" in notes["transcript"]  # es-000017
    assert "a person without a name signs with the role or the team" in notes["email"]
    assert "never English header words in a mail of another language" in notes["email"]  # wide_fix4_writer-fr-000015: "From :", "Subject :" in a French mail
    assert "in one syntax from the first line to the last" in notes["config"]  # en-000008
    assert "Only header lines that the protocol has" in notes["payload"]  # fr-000018: "X-Form-Label: Prénom : Léa"
    assert "localhost, and a host or domain name alone that ends in .example" in wide_write.REVIEWER_SYSTEM


def test_writer_and_reviewers_know_the_three_boundaries_of_the_taxonomy():
    """The boundary sentences of HOSTNAME, CUSTOMER_ID and GEO_COORDINATES (taxonomy.CLASSES) stand in both prompts: the pass on the
    annotated classes works by them, and a reviewer that does not know them rejects a right document (wide_pilot-fr-000075)."""
    reviewer, writer = wide_write.REVIEWER_SYSTEM, wide_write.WRITER_SYSTEM
    assert "the name that a cluster generates for a pod or a container (billing-0b4995d7cc-963a2)" in reviewer
    assert "a bare row key or a counter of a table (id, #, No., pos: 1, 2, 3)" in reviewer
    assert "a pair of coordinates in which no number has three or more decimal places (lat 46.2, lon 6.1)" in reviewer
    assert "the key of a row in a table of persons when its column or field names the person" in wide_write.CLOSED_IN_WORDS["CUSTOMER_ID"]
    assert "shows no position that the sheet does not give, also no rounded one" in writer
    # after the pilot wide_pilot2: 4 accepted documents held a network range of the writer (allowed_ips = 10.8.0.0/16); no reviewer reported one
    assert "the address of a network range (10.8.0.0/16: the address without the prefix length)" in wide_write.CLOSED_IN_WORDS["IP_ADDRESS"]
    assert "A network range that the sheet does not give (10.0.0.0/8, 100.64.0.0/10) is an invented address too" in writer
    assert "has no column that names the person by a number (id_cliente, user_id) unless the sheet gives that number" in writer


def test_the_writer_is_told_to_write_a_believable_document_first():
    system = wide_write.WRITER_SYSTEM
    assert system.index("it needs both") < system.index("The document:") < system.index("Rules about values:")
    for words in ("Never write a sentence or a field whose only purpose is to hold a text of the sheet",
                  'The one exception is a text that the sheet marks "You may leave it out"',
                  "A text message is terse, an official letter is formal",
                  "The facts of the document agree with each other and with the sheet",
                  # wide_fix2_writer, first run: 5 of 120 sheets lost a required text and 12 got an invented value, most with Sonnet as the writer
                  "It is never a reason to leave a text out, to change it, or to add a name, a number or an address.",
                  "Yours does not: it speaks of them by role or function, or leaves the field empty.",
                  "the file shows the ones of the sheet, and a line, a field or a setting that would need another one is left out",
                  "two persons each have their own fields"):
        assert words in system
    assert "square" not in wide_write.WRITER_WORDING["name_inside_a_thing"].split("Never")[0]  # en-000000: "Location: Robert Burns Square" is an address
    assert "You may leave it out." in wide_write.item_lines(WEIGHT) and "You may leave it out." not in wide_write.item_lines(CLOCK)


def test_a_url_whose_host_is_a_variable_or_localhost_gets_no_label(models):
    """wide_fix2_writer-pt-000014 (first run): 'https://$HOST/api/pedido' got the label URL. It names no host. The writer is told to write a
    variable or localhost where the sheet gives no host, so such URLs come more often."""
    text = "curl https://$HOST/api/pedido and http://${API_HOST}:8080/v1, then http://localhost:3000/health and https://{tenant}.app/login; docs at https://docs.keller-logistik.com/api."
    assert [text[span.start:span.end] for span in wide_write.label_urls(text, sheet([NAME]), [])] == ["https://docs.keller-logistik.com/api"]
    models(WRITTEN + " " + text, [{"text": "https://$HOST/api/pedido", "class": "URL"}, {"text": "http://localhost:3000/health", "class": "URL"}])
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert row["status"] == "accepted" and [report["decision"] for report in row["reviews"][0]["reports"]] == ["never labelled"] * 2


def test_a_word_of_the_prompt_about_labels_in_the_text_rejects():
    """wide_fix2_writer-it-000002 (second run, accepted): "Lotto: look-alike, non riportato". The notes of its document type say "Batch numbers
    are look-alikes" (70 of 564 document types have such a note)."""
    with pytest.raises(Rejected, match="word of the prompt in the text: look-alike"):
        wide_write.check_shape("Lotto: look-alike, non riportato\nFarmaco: Cardioaspirin", sheet([NAME], words=10))
    game = value("V8", "company_name", "Lookalike Games Ltd")
    wide_write.check_shape("Ginevra Bellandi works at Lookalike Games Ltd.", sheet([NAME, game], words=10))  # a text of the sheet
    made = sheet([NAME], document_type="pharmacy_adverse_reaction_report")
    assert "look-alike" in taxonomy.DOCUMENT[made.document_type].notes
    assert "Notes on this kind of document: Patient by initials; reporter by full name.\n" in wide_write.writer_prompt(made)


LABEL_WORDS = ("look-alike", "lookalike", "negative", "labelled", "no label", "not a label", "annotator", "detector", "the variation", "pool name", "context value")


def test_the_notes_of_a_document_type_reach_the_writer_without_words_about_labels():
    """Pilot 2: 137 of 564 notes speak about labels ("look-alike", "negative", "is labelled", a class name) and the writer copied such words
    ("Lotto: look-alike"). The writer gets the sentences that do not speak about labels."""
    notes = {document.id: wide_write.writer_notes(document.notes) for document in taxonomy.DOCUMENT_TYPES}
    assert sum(any(word in document.notes.casefold() for word in LABEL_WORDS) for document in taxonomy.DOCUMENT_TYPES) > 100  # the taxonomy still has them
    for document_id, note in notes.items():
        assert not any(word in note.casefold() for word in LABEL_WORDS), (document_id, note)
        assert not any(label_class.name in note for label_class in taxonomy.CLASSES if "_" in label_class.name), (document_id, note)
    assert notes["logistics_barcode_payload"] == "Application identifiers in round brackets before each value."  # the sentence of the look-alikes goes
    assert notes["public_blank_form"] == "Field names only: 'Name', 'Geburtsdatum', 'N° de sécurité sociale', 'Codice fiscale'."
    assert notes["gambling_transaction_log"] == ""  # "bet ids are look-alikes": the writer invented bet ids and a reviewer reported them
    assert notes["banking_rate_table"] == "" and "Notes on this kind" not in wide_write.writer_prompt(sheet([NAME], document_type="banking_rate_table"))
    assert notes["marketing_vcard"] == taxonomy.DOCUMENT["marketing_vcard"].notes  # "TEL, EMAIL, ADR" are properties of a vCard, not classes
    assert sum(note == taxonomy.DOCUMENT[document_id].notes for document_id, note in notes.items()) > 400  # most notes say nothing about labels


def test_the_line_of_a_json_block_gives_no_key_to_copy():
    """wide_fix2_writer-es-000002: '"records": {"Records": [...]}'; wide_pilot2-fr-000055: '"enregistrement": {"enregistrement": {...}}'. The
    writer copied the key of the example in the prompt. The prompt gives no example key: the writer names what the block is."""
    for block in (Block("B1", "json", '{\n  "Records": [\n    {"a": 1}\n  ]\n}', []), Block("B1", "json", '[\n  {"a": 1}\n]', [])):
        line = wide_write.block_line(block)
        assert f'": {placeholder("B1")}' not in line and "never a word such as record, data, item or result" in line


def test_finished_answer_is_the_reading_of_a_response_for_every_caller():
    def response(stop_reason, content):
        return SimpleNamespace(stop_reason=stop_reason, content=content)

    assert write.finished_answer(response("end_turn", [THINKING, ANSWER])) == '{"text": "ok"}'
    cut_after = response("max_tokens", [ANSWER, THINKING])  # cut inside a thinking block after the answer
    # Final step, item 3: a stop at the token limit is no finished answer, also after a text block (the annotator and the kind call ask
    # again). Only write.call() takes the answer before the cut: the writer and the reviewers have one call and no retry.
    assert write.finished_answer(cut_after) is None and write.finished_answer(cut_after, cut_after_answer=True) == '{"text": "ok"}'
    assert write.finished_answer(response("max_tokens", [THINKING])) is None  # cut before the answer: the caller may ask again
    cut_inside = response("max_tokens", [THINKING, SimpleNamespace(type="text", text='{"te')])
    assert write.finished_answer(cut_inside) is None and write.finished_answer(cut_inside, cut_after_answer=True) is None
    with pytest.raises(Rejected, match="stop_reason refusal"):
        write.finished_answer(response("refusal", [ANSWER]))


# ---------- round 3: blocks that fit their file ----------

RECORD_XML = "<ficha>\n\t<full_name>Ginevra Bellandi</full_name>\n\t<estado>PR</estado>\n</ficha>"
RECORD_BLOCK = Block("B1", "xml", RECORD_XML, [Piece(20, 36, "PERSON_NAME", "person_full_name")])
IN_RECORD = [value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0)]


def test_an_xml_block_stands_in_the_element_of_the_writer():
    """wide_pilot2-pt-000004: '<ficha>' at the left margin, with tabs, inside '<Cliente>' of a file with two spaces per level; it-000118: '<voce>'.
    The block is the content of the element that the writer wrote: no element of its own, the indent and the unit of the file."""
    made = sheet(IN_RECORD, [RECORD_BLOCK], XML)
    written = f"<Fatura>\n  <Cliente>\n    <Tipo>Pessoa física</Tipo>\n{placeholder('B1')}\n  </Cliente>\n</Fatura>"
    text, spans, placed, _ = wide_write.insert(written, made)
    assert text == ("<Fatura>\n  <Cliente>\n    <Tipo>Pessoa física</Tipo>\n    <full_name>Ginevra Bellandi</full_name>\n    <estado>PR</estado>\n"
                    "  </Cliente>\n</Fatura>")
    assert [(text[span.start:span.end], span.label) for span in spans] == [("Ginevra Bellandi", "PERSON_NAME")]
    assert text[placed[0][0]:placed[0][1]] == "    <full_name>Ginevra Bellandi</full_name>\n    <estado>PR</estado>"
    wide_write.check_file(text, made, after_post=False)
    opened = f"<Fatura>\n  <Cliente>\n{placeholder('B1')}\n  </Cliente>\n</Fatura>"  # the line above the mark opens the element
    assert wide_write.insert(opened, made)[0].split("\n")[2:4] == ["    <full_name>Ginevra Bellandi</full_name>", "    <estado>PR</estado>"]
    indented = f"<Fatura>\n    <Cliente>\n        {placeholder('B1')}\n    </Cliente>\n</Fatura>"  # the indent of the mark, the unit of the file
    assert wide_write.insert(indented, made)[0].split("\n")[2:4] == ["        <full_name>Ginevra Bellandi</full_name>", "        <estado>PR</estado>"]


def test_the_records_of_an_xml_list_keep_their_elements_and_take_the_unit_of_the_file():
    rows = "<registroList>\n\t<registro>\n\t\t<nome>Ginevra Bellandi</nome>\n\t</registro>\n\t<registro>\n\t\t<nome>Bo</nome>\n\t</registro>\n</registroList>"
    made = sheet(IN_RECORD, [Block("B1", "xml", rows, [Piece(rows.index("Ginevra"), rows.index("Ginevra") + 16, "PERSON_NAME", "person_full_name")])], XML)
    text, spans, _, _ = wide_write.insert(f"<clientes>\n  {placeholder('B1')}\n</clientes>", made)
    assert text == ("<clientes>\n  <registro>\n    <nome>Ginevra Bellandi</nome>\n  </registro>\n  <registro>\n    <nome>Bo</nome>\n  </registro>\n</clientes>")
    assert [text[span.start:span.end] for span in spans] == ["Ginevra Bellandi"]


def test_an_outer_element_that_carries_content_stays():
    for kept in ('<contact name="Ginevra Bellandi"/>', "<name>Ginevra Bellandi</name>", '<list n="2">\n  <name>Ginevra Bellandi</name>\n</list>',
                 "<name><![CDATA[Ginevra Bellandi]]></name>"):
        start = kept.index("Ginevra")
        block = Block("B1", "xml", kept, [Piece(start, start + 16, "PERSON_NAME", "person_full_name")])
        assert wide_write.unwrapped(block) is block, kept
    table = Block("B1", "table", "<a>\n  <b>1</b>\n</a>", [])
    assert wide_write.unwrapped(table) is table  # only an XML block


def test_a_json_block_takes_the_indentation_of_the_file():
    """wide_pilot2-de-000135, fr-000055, pt-000118: a block with tabs inside a file with two spaces per level."""
    record = '{\n\t"latLon": "46.6941, 7.5287",\n\t"owner": {\n\t\t"name": "Ginevra Bellandi"\n\t}\n}'
    start = record.index("Ginevra")
    made = sheet(IN_RECORD, [Block("B1", "json", record, [Piece(start, start + 16, "PERSON_NAME", "person_full_name")])], JSON)
    text, spans, _, _ = wide_write.insert('{\n  "service": "Paketdienst",\n  "stop": ' + placeholder("B1") + "\n}", made)
    assert text == ('{\n  "service": "Paketdienst",\n  "stop": {\n    "latLon": "46.6941, 7.5287",\n    "owner": {\n      "name": "Ginevra Bellandi"\n    }\n  }\n}')
    assert [text[span.start:span.end] for span in spans] == ["Ginevra Bellandi"] and json.loads(text)["stop"]["owner"]["name"] == "Ginevra Bellandi"
    flat = '{\n"stop": ' + placeholder("B1") + "\n}"  # a file without an indented line: the block keeps its own unit
    assert "\n\t\t\"name\"" in wide_write.insert(flat, made)[0]


def test_a_further_line_of_a_value_keeps_its_white_space():
    address = "<a>\n\t<adresse>12 rue Haute\n  75001 Paris</adresse>\n</a>"
    made = sheet(IN_RECORD, [Block("B1", "xml", address, [Piece(14, 26, "STREET_ADDRESS", "street_address_line")])], XML)
    text, spans, _, _ = wide_write.insert(f"<x>\n    <y>1</y>\n    {placeholder('B1')}\n</x>", made)
    assert text == "<x>\n    <y>1</y>\n    <adresse>12 rue Haute\n      75001 Paris</adresse>\n</x>"  # only the indent of the mark is added, as for every text
    assert [text[span.start:span.end] for span in spans] == ["12 rue Haute"]


@pytest.mark.parametrize("layout, document_type", [("xml", XML), ("json", JSON)])
def test_a_rendered_block_fits_a_file_of_any_indentation(layout, document_type):
    """Every style of wide_render in files of three indentations: the file parses, every piece is at its place, and no line of the block
    has another indentation unit than the file."""
    rng = random.Random(f"fit {layout}")
    for number in range(150):
        records = [[wide_render.Field("fullName", wide_render.Made("Ginevra Bellandi", 0, 16, "test"), "person_full_name"), wide_render.Field("note", "a<b & c"),
                    wide_render.Field("qty", "3")]] * rng.choice((1, 1, 3))
        block = Block("B1", layout, *wide_render.render(rng, layout, records, "pt"))
        if layout == "json" and wide_write.is_json_lines(block.text):
            continue
        made = sheet(IN_RECORD, [block], document_type)
        unit = rng.choice(("  ", "    ", "\t"))
        mark = placeholder("B1")
        written = (f"<file>\n{unit}<head>x</head>\n{unit}<part>\n{unit * 2}{mark}\n{unit}</part>\n</file>" if layout == "xml"
                   else f'{{\n{unit}"head": "x",\n{unit}"part": {mark}\n}}')
        text, spans, _, _ = wide_write.insert(written, made)
        wide_write.check_file(text, made, after_post=False)
        assert all(text[span.start:span.end] == "Ginevra Bellandi" for span in spans) and len(spans) == len(records)
        for line in text.split("\n"):
            space = line[:len(line) - len(line.lstrip())]
            assert space == unit * (len(space) // len(unit)), (text, unit)
        assert "List>" not in text and "list>" not in text and "LIST>" not in text and not any(f"<{word}>" in text.casefold() for word in ("ficha", "registro", "elemento")) or len(records) > 1


def test_the_prompt_names_the_case_of_the_keys_of_a_block():
    """Pilot 2: snake-case keys of the writer around camel-case blocks (de-000135, pt-000036, it-000129)."""
    camel = Block("B1", "json", '{\n\t"latLon": "46.6941, 7.5287",\n\t"vin": "1FASBVLE3CT670156"\n}', [])
    assert wide_write.key_case(camel) == ("camelCase", "latLon")
    assert "Its keys are written in camelCase (latLon): write every key and every element name of yours in camelCase too." in wide_write.block_line(camel)
    for text, layout, case in (("vin: 1\nfull_name: x", "config", ("snake_case", "full_name")), ("<a>\n  <FullName>x</FullName>\n</a>", "xml", ("PascalCase", "FullName")),
                               ('DB_USER="x"\nexport DB_HOST="y"', "config", ("UPPER_CASE", "DB_USER")), ("wifi-ssid = x", "config", ("kebab-case", "wifi-ssid")),
                               ("Nome: x\nvin: y", "key_value", None), ("Nome | x", "table", None), ("fullName: x", "form", None)):
        assert wide_write.key_case(Block("B1", layout, text, [])) == case, text


# ---------- round 3: tone and content ----------

def test_the_writer_is_told_what_made_the_documents_of_pilot_2_read_as_made_up():
    """Blind reader of pilot 2, code T in 65 of 120 documents and code L in 34. One assertion for each group of reasons."""
    system = wide_write.WRITER_SYSTEM
    assert "The document says nothing about what it does not hold and nothing about the sheet" in system  # es-000038, en-000036, en-000114
    assert 'never put a label of your own before it ("Work history: Employment status: employed" is wrong' in system  # es-000057, en-000119
    assert "In a sentence, in a message and in speech nobody says a field label" in system  # es-000113, fr-000110, es-000065
    assert 'a role is never the value of a name field (no "Patient: the expectant mother"' in system  # en-000170, es-000001, fr-000055
    assert "never the English words of the PERSONS line in a document of another language" in system  # it-000187: sender "Fellow traveller"
    assert "the given name alone only in private or informal writing" in system  # de-000189, pt-000047
    assert "a CV is written by the candidate" in system and "They never change what kind of document it is" in system  # en-000059, fr-000171, pt-000055
    assert "never explain an item, and never say that it is a sample" in system  # en-000167
    assert "a text under two thirds of the requested length cannot be used" in system and "they are no reason to write less" in system  # live check of round 3
    assert 'add no clock time right after it ("09/11/2022, 13:04")' in system  # wide_fix3_writer-fr-000012
    assert 'never put "https://", "www.", a path, a query or a file name around it' in system  # es-000022, en-000110
    assert "a document is never a title, a block and a closing line" in system  # de-000034, it-000126
    assert "state no count and no total of its rows, and refer to no column, code or legend of it" in system  # wide_fix3_writer-fr-000005: "Total : 8 signatures" over one
    notes = wide_write.LAYOUT_NOTES
    assert "Nobody says a field label aloud" in notes["transcript"] and "Nobody types a field label in a message" in notes["chat"]
    assert "never as a field label in words on a line of its own" in notes["log"]  # en-000006: 'Machine name:' in a log
    assert "stays empty" in notes["form"] and "the lines that such a document has above its table" in notes["table"]
    assert "No Referer, Origin or Location header" in notes["payload"]  # es-000021, pt-000059: an invented page URL in a form post
    assert "never the whole source on one line" in notes["markup"]  # live check of round 3: 3 "no line breaks" rejects of HTML pages in 240 documents


@pytest.mark.parametrize("line, document_type, rejected", [
    ("Historial laboral: Employment status: employed", FORM, True),  # wide_pilot2-es-000057: a label before a phrase that brings its label
    ("It was recorded that she has the following legal standing: Employment status: employed.", PROSE, True),  # en-000119
    ("Remarks: Customer no.: 14999622", FORM, True),  # a label before the cue
    ("Employment status: employed", FORM, False),
    ("Customer no.: 14999622", FORM, False),
    ("snippet_2: Customer no.: 14999622", FORM, False),  # a key before a quoted line (a DLP alert)
    ("Agent: Employment status: employed", TRANSCRIPT, False),  # a speaker label
    ("At 10:30 Employment status: employed", FORM, False),
])
def test_two_labels_before_one_value_reject(line, document_type, rejected):
    status = value("V8", "employment_status", "Employment status: employed", "employed")
    made = sheet([NAME, status, NUMBER], document_type=document_type)
    text = f"Ginevra Bellandi\n{line}\nEmployment status: employed and Customer no. 14999622 on file."
    if rejected:
        with pytest.raises(Rejected, match="two labels before one value: (?:employment_status|customer_number)"):
            wide_write.check_double_labels(text, made)
    else:
        wide_write.check_double_labels(text, made)


# ---------- round 3: label code of the closed classes ----------

@pytest.mark.parametrize("text, cut", [
    ("Visite www.software-soluciones.com/contacto hoy.", "www.software-soluciones.com"),  # wide_pilot2-es-000022: a path after the span
    ("<a href='https://www.northernlights.example/about-us'>", "www.northernlights.example/about-us"),  # en-000110: a scheme before the span
    ("Portal: www.northernlights.example", "northernlights.example"),  # "www." before the span
    ("See www.software-soluciones.com/ or www.software-soluciones.com.", None),
])
def test_a_span_of_a_web_address_that_leaves_a_part_outside_rejects(text, cut):
    start = text.index(cut or "www.software-soluciones.com")
    spans = [Span(start, start + len(cut or "www.software-soluciones.com"), "URL")]
    if cut:
        with pytest.raises(Rejected, match="web address cut by its label: " + cut.replace(".", "[.]")):
            wide_write.check_url_spans(text, spans)
    else:
        wide_write.check_url_spans(text, spans)
    wide_write.check_url_spans(text, [Span(span.start, span.end, "HOSTNAME") for span in spans])  # only the classes of web addresses


def test_generate_rejects_a_sheet_domain_with_a_scheme_of_the_writer(models):
    domain = value("V8", "domain_name", "northernlights.example")
    models("Ginevra Bellandi, see https://northernlights.example for Leeds.")
    assert wide_write.generate(None, sheet([NAME, domain]), "wide_test", seed=3)["reason"] == "web address cut by its label: northernlights.example"


@pytest.mark.parametrize("text, address", [
    ("AllowedIPs = 10.8.0.0/16, 10.9.0.0/16", "10.8.0.0"),  # wide_pilot2-pt-000083: a network range of the writer
    ("route 100.64.0.0/10 via tun0", "100.64.0.0"),  # es-000017
    ("deny from 10.0.0.0/8", "10.0.0.0"),  # en-000117
    ("client 192.168.4.17:8443 connected", "192.168.4.17"),
    ("listen [2001:db8::2690:689e]:443", "2001:db8::2690:689e"),
    ("bind 127.0.0.1 and ::1, dns 8.8.8.8, mask 255.255.255.0, any 0.0.0.0/0", None),  # never labelled (taxonomy)
    ("Chrome/120.0.0.0 on build 4.74.7 at 09:14:07, phone 06.12.34.56.78, MAC aa:bb:cc:dd:ee:ff", None),  # a version, a clock time, a phone number, a MAC address
    ("agent v10.9.10.1 started", None),  # the look-alike of the sheet
])
def test_a_valid_ip_address_without_a_span_rejects(text, address):
    """Lead decision D17: the address of a network range is an IP_ADDRESS value like every valid address, and code rejects one without a span."""
    made = sheet([NAME, value("V8", "ipv4_public", "10.9.10.1", "", required=False)])
    if address:
        with pytest.raises(Rejected) as problem:
            wide_write.check_addresses(text, made, [], [])
        assert str(problem.value) == f"IP address without a label: {address}"
        start = text.index(address)
        wide_write.check_addresses(text.replace("10.9.0.0", "x"), made, [Span(start, start + len(address), "IP_ADDRESS")], [])  # with its span
        wide_write.check_addresses(text.replace("10.9.0.0", "x"), made, [], [(0, len(text))])  # inside a block
    else:
        wide_write.check_addresses(text, made, [], [])


def test_generate_rejects_an_invented_network_range(models):
    models("Ginevra Bellandi in Leeds: AllowedIPs = 10.8.0.0/16")
    assert wide_write.generate(None, sheet([NAME]), "wide_test", seed=3)["reason"] == "IP address without a label: 10.8.0.0"
    assert "Four numbers with dots read as an IP address" in wide_write.WRITER_SYSTEM


@pytest.mark.parametrize("line, labelled", [
    ("DESCRIPTION:Join the call\\nState: North Carolina\\nSee you", "North Carolina"),  # wide_pilot2-en-000020
    ("DESCRIPTION:Lien de la réunion\\npwd : c0tQUmpsU2luOFVVc2NHU2taL2R6dz09", "c0tQUmpsU2luOFVVc2NHU2taL2R6dz09"),  # fr-000088
    ('"note": "Zugang\\tEinwahl-PIN: 2901#"', "2901"),  # de-000023, after a written tab
])
def test_a_written_line_break_before_a_value_is_a_boundary(line, labelled):
    """3 of the 18 "value missing" rejects of pilot 2: the carrier stands right after the two characters of a written line break in an iCalendar
    DESCRIPTION, and the letter n counted as a letter of a word."""
    carrier = line.split("\\n")[1] if "\\n" in line else line.split("\\t")[1].rstrip('"')
    placed = value("V8", "meeting_passcode", carrier, labelled)
    assert [found[0] for found in labels(f"Ginevra Bellandi\n{line}", sheet([NAME, placed]))] == ["Ginevra Bellandi", labelled]
    with pytest.raises(Rejected, match="value missing"):  # a letter of a word before the value is still no boundary
        wide_write.label(f"Ginevra Bellandi\n{line}".replace("\\n", "an").replace("\\t", "at"), sheet([NAME, placed]), {})


def test_a_url_made_of_texts_of_the_sheet_is_no_page_of_a_person():
    """wide_pilot2-fr-000046, fr-000089 (sheet variation value_in_url): two sheet values side by side were rejected as a URL with the address
    of a person. A URL with a part of the writer around a login is still the page of that person."""
    page = value("V8", "url_public", "https://quincaillerie.example/contact")
    mail = value("V9", "email_in_url_or_header", "?mail=g.bellandi%40posteo.example", "g.bellandi%40posteo.example")
    made = sheet([NAME, page, mail])
    text = "Ginevra Bellandi\nGET https://quincaillerie.example/contact?mail=g.bellandi%40posteo.example HTTP/1.1"
    found = wide_write.label(text, made, {})
    assert wide_write.label_urls(text, made, found) == {}
    with pytest.raises(Rejected, match="URL with a name or a login of a person of the sheet"):
        wide_write.label_urls(text.replace("?mail=", "&ref=bellandi?mail="), made, wide_write.label(text.replace("?mail=", "&ref=bellandi?mail="), made, {}))


@pytest.mark.parametrize("written, report, document_type, variations, decision", [
    ("De: Asesoría Fiscal Leeds\nPara: Ginevra Bellandi\nFecha: 26/07/2025\nAsunto: queja", {"text": "26/07/2025", "class": "PARTIAL_IDENTIFIER"}, PROSE, [],
     "a date without the cue of the class"),  # wide_pilot2-es-000010
    ("Persona entrevistada: Ginevra Bellandi\nFecha: 19-02-2026\nTema: copia en Leeds", {"text": "Fecha: 19-02-2026", "class": "DATE_OF_BIRTH"}, PROSE, [],
     "a date without the cue of the class"),  # es-000045
    ("# gerado em 2025-02-19 pelo engenheiro em Leeds\nuser: Ginevra Bellandi", {"text": "2025-02-19", "class": "DATE_OF_BIRTH"}, PROSE, [],
     "a date without the cue of the class"),  # pt-000029
    ("Ginevra Bellandi\nIssued 3 March 2026 in Leeds.", {"text": "3 March 2026", "class": "CARD_EXPIRY"}, PROSE, [], "a date without the cue of the class"),
    ("Ginevra Bellandi, Leeds\nFecha de nacimiento: 14/03/2019\nColor: Atigrado", {"text": "14/03/2019", "class": "DATE_OF_BIRTH"}, PROSE, [], "unlisted"),  # a birth cue in the line
    ("Ginevra Bellandi, Leeds\nborn\n14/03/1984", {"text": "14/03/1984", "class": "DATE_OF_BIRTH"}, PROSE, [], "unlisted"),  # in the line before
    ("Name | DOB\nGinevra Bellandi | Leeds\nAda | 14/03/1984", {"text": "14/03/1984", "class": "DATE_OF_BIRTH"}, TABLE, [], "unlisted"),  # in the header of the table
    ("Ginevra Bellandi, Leeds\nCard valid until 31/12/2027", {"text": "31/12/2027", "class": "CARD_EXPIRY"}, PROSE, [], "unlisted"),
    ("Ginevra Bellandi, Leeds\nFecha: 26/07/2025 ref 4417", {"text": "26/07/2025 ref 4417", "class": "PARTIAL_IDENTIFIER"}, PROSE, [], "unlisted"),  # more than a date
    ("Ginevra Bellandi aus Leeds trinkt Tannentee oder auch nur violeta als Kräutermischung.", {"text": "violeta", "class": "PERSON_NAME"}, PROSE, [],
     "covered"),  # de-000004: the ordinary word of the sheet in lower case
    ("Ginevra Bellandi aus Leeds trinkt Violetatee am Abend.", {"text": "Violeta", "class": "PERSON_NAME"}, PROSE, [], "covered"),  # inside a longer word
    ("Ginevra Bellandi and her niece Violeta came to Leeds.", {"text": "Violeta", "class": "PERSON_NAME"}, PROSE, [], "unlisted"),  # used as a name
])
def test_false_reports_of_a_reviewer_are_not_confirmed(models, written, report, document_type, variations, decision):
    """6 of the 43 "unlabelled value" rejects of pilot 2 were false reports, all of the Sonnet reviewer: a plain date as a date of birth or
    a partly masked value, the ordinary word of the sheet as a name. A report with the cue of its class near the date stays."""
    made = sheet([NAME, WORD], document_type=document_type, words=10, writer_variations=variations)
    models(written, [report])
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert row["reviews"][0]["reports"][0]["decision"] == decision, row
    assert (row["reason"] is not None) == (decision == "unlisted")


def test_a_reviewer_is_told_that_the_text_has_typing_errors_on_purpose(models):
    """wide_pilot2-fr-000029: 'Cahet du service' (cachet) reported as the name of a person; the sheet asked for typing errors."""
    made = sheet([NAME], writer_variations=["typos_near_value"])
    assert wide_write.reviewer_prompt("Ginevra Bellandi, Cahet du service", made, [Span(0, 16, "PERSON_NAME")], []).startswith(
        "NOTE\nThe writer of this text made typing errors in ordinary words on purpose. A misspelled ordinary word is no name of a person.\n\nLABELLED\n")
    assert wide_write.reviewer_prompt("Ginevra Bellandi", sheet([NAME]), [Span(0, 16, "PERSON_NAME")], []).startswith("LABELLED\n")


def test_a_short_form_of_a_name_is_accepted_when_the_sheet_lists_it():
    """9 of 97 rejects of pilot 2: 'Dear Mr. Kennedy,' for a full name without an allowed short form. The sheet builder of round 3 lists the family
    name and the given name alone; the writer side labels a listed form and still rejects a form that is not listed."""
    text = "Ginevra Bellandi\n\nDear Ms Bellandi,\nwe recall your vehicle. Ginevra, please call us."
    listed = sheet([value("V1", "person_full_name", "Ginevra Bellandi", person=0, forms=["Bellandi", "Ginevra"])], document_type="automotive_recall_letter")
    found = wide_write.label(text, listed, {})
    assert [text[span.start:span.end] for span in found] == ["Ginevra Bellandi", "Bellandi", "Ginevra"]
    wide_write.check_labels(text, listed, found, ())
    assert "Named only as: Ginevra Bellandi; Bellandi; Ginevra." in wide_write.writer_prompt(listed)
    alone = sheet([NAME], document_type="automotive_recall_letter")
    with pytest.raises(Rejected, match="unlabelled name of a person: the patient"):
        wide_write.check_labels(text, alone, wide_write.label(text, alone, {}), ())


@pytest.mark.parametrize("layout, document_type", [("xml", XML), ("json", JSON)])
def test_a_block_of_one_line_in_an_indented_file_is_written_over_several_lines(layout, document_type):
    """Live check of round 3 (wide_fix3_writer-fr-000014, pt-000007): a record of ten fields on one line inside a file with one field per line."""
    rng = random.Random(f"spread {layout}")
    spread = 0
    for _ in range(300):
        records = [[wide_render.Field("fullName", wide_render.Made("Ginevra Bellandi", 0, 16, "test"), "person_full_name"), wide_render.Field("note", 'a<b & "c", {d}: [e]'),
                    wide_render.Field("qty", "3"), wide_render.Field("empty", "")]] * rng.choice((1, 2))
        block = Block("B1", layout, *wide_render.render(rng, layout, records, "en"))
        if "\n" in block.text:
            continue
        spread += 1
        made = sheet(IN_RECORD, [block], document_type)
        mark = placeholder("B1")
        written = f"<file>\n  <head>x</head>\n  <part>\n    {mark}\n  </part>\n</file>" if layout == "xml" else f'{{\n  "head": "x",\n  "part": {mark}\n}}'
        text, spans, _, _ = wide_write.insert(written, made)
        wide_write.check_file(text, made, after_post=False)
        assert all(text[span.start:span.end] == "Ginevra Bellandi" for span in spans) and len(spans) == len(records)
        assert max(map(len, text.split("\n"))) < 60 or 'fullName="' in text, text  # one field per line, or one record with its attributes per line
        assert all((len(line) - len(line.lstrip(" "))) % 2 == 0 for line in text.split("\n")), text
        flat = wide_write.insert(f"<file><part>{mark}</part></file>" if layout == "xml" else f'{{"part": {mark}}}', made)[0]
        assert "\n" not in flat  # a file on one line keeps the block on one line
    assert spread > 40
    assert wide_write.spread_json('{"a":"x, {y}: \\"q\\"","b":[1,{}],"c":[]}', "  ")[0] == '{\n  "a": "x, {y}: \\"q\\"",\n  "b": [\n    1,\n    {}\n  ],\n  "c": []\n}'
    assert wide_write.spread_xml('<r><a>1</a><b><![CDATA[x<y>z]]></b><c/><e><f>2</f></e></r>', "\t")[0] == "<r>\n\t<a>1</a>\n\t<b><![CDATA[x<y>z]]></b>\n\t<c/>\n\t<e>\n\t\t<f>2</f>\n\t</e>\n</r>"


@pytest.mark.parametrize("layout, document_type", [("xml", XML), ("json", JSON)])
def test_a_block_of_several_lines_in_a_file_on_one_line_goes_on_that_line(layout, document_type):
    """Live check of round 3 (wide_fix3_writer-de-000008, fr-000001): Haiku wrote the JSON file on one line, and the block stood in it with
    ten lines and tabs."""
    rng = random.Random(f"one line {layout}")
    joined = 0
    for _ in range(300):
        records = [[wide_render.Field("fullName", wide_render.Made("Ginevra Bellandi", 0, 16, "test"), "person_full_name"), wide_render.Field("note", 'a<b & "c", {d}: [e]'),
                    wide_render.Field("qty", "3"), wide_render.Field("empty", "")]] * rng.choice((1, 2))
        block = Block("B1", layout, *wide_render.render(rng, layout, records, "en"))
        if "\n" not in block.text or layout == "json" and wide_write.is_json_lines(block.text):
            continue
        joined += 1
        made = sheet(IN_RECORD, [block], document_type)
        mark = placeholder("B1")
        text, spans, _, _ = wide_write.insert(f"<file><head>x</head><part>{mark}</part></file>" if layout == "xml" else f'{{"head": "x", "part": {mark}, "n": 1}}', made)
        wide_write.check_file(text, made, after_post=False)
        assert "\n" not in text and "\t" not in text and "  " not in text, text
        assert all(text[span.start:span.end] == "Ginevra Bellandi" for span in spans) and len(spans) == len(records)
    assert joined > 100
    record = Block("B1", "json", '{\n\t"a": "x",\n\t"b": {\n\t\t"c": 1\n\t}\n}', [Piece(9, 10, "PERSON_NAME", "person_full_name")])
    assert wide_write.on_one_line(record).text == '{"a": "x", "b": {"c": 1}}' and wide_write.on_one_line(record).pieces == [Piece(7, 8, "PERSON_NAME", "person_full_name")]
    address = Block("B1", "xml", "<a>\n  <b>12 rue Haute\n75001 Paris</b>\n</a>", [])
    assert wide_write.on_one_line(address) is address  # a value with a line break keeps its lines


# ---------- round 4: lead decisions D24 (form labels), D25 (date pattern), D26 (logs and configuration files) ----------

PROMPT, SHORT_TEXT, CHAT, LOG, CONFIG = "assistant_summarise_document", "health_appointment_reminder", "hr_chat_thread", "devops_ci_log", "software_env_file"
WEBSITE = value("V8", "url_public", "http://www.perth-hills.example/about", cue="Web address")


def test_the_document_types_of_round_4_have_their_layouts():
    layouts = [taxonomy.DOCUMENT[document_type].layout for document_type in (PROMPT, SHORT_TEXT, CHAT, LOG, CONFIG)]
    assert layouts == ["prompt", "short_text", "chat", "log", "config"]
    assert wide_write.SENTENCE_LAYOUTS <= set(taxonomy.LAYOUTS)


@pytest.mark.parametrize("text, document_type, rejected", [
    ("Side project.\nWeb address: http://www.perth-hills.example/about (ask me over coffee)", PROSE, True),  # wide_pilot3-en-000004, a dating profile
    ('He said: web address : "http://www.perth-hills.example/about".', TRANSCRIPT, True),  # without case, with a quote mark
    ("Thanks. Website: http://www.perth-hills.example/about", PROSE, True),  # another field label of the type, from the pools of the makers
    ("My side project lives at http://www.perth-hills.example/about, ask me.", PROSE, False),
    ("The web address is http://www.perth-hills.example/about.", PROSE, False),  # the words of the cue in a sentence
    ("Agent: http://www.perth-hills.example/about", TRANSCRIPT, False),  # a speaker label is no field label of the value
    ("[09:34] Website: http://www.perth-hills.example/about is our page, see you there", CHAT, False),  # the sender of a line that goes on
    ("[09:34] Website: http://www.perth-hills.example/about", CHAT, True),  # a line that ends with the value is a form field (wide_pilot3-es-000067)
    ("[09:34] Edmund: I can pay there. Website: http://www.perth-hills.example/about", CHAT, True),  # wide_pilot3-pt-000037: inside the message
    ("Website: http://www.perth-hills.example/about", "media_subtitle_file", True),  # a caption has no speaker label (es-000010)
    ("Web address: http://www.perth-hills.example/about", FORM, False),  # a form has field labels
])
def test_a_form_label_before_a_value_in_running_text_rejects(text, document_type, rejected):
    """Lead decision D24. Pilot 3: 18 of 100 read documents held a form cue in prose, speech or a message, and the check rejects 57 of
    the 136 accepted documents of these layouts."""
    made = sheet([WEBSITE], document_type=document_type)
    assert "Website" in wide_write.pool_labels("url_public", made)
    if rejected:
        with pytest.raises(Rejected, match="form label in running text: url_public"):
            wide_write.check_form_cues(text, made)
    else:
        wide_write.check_form_cues(text, made)


def test_a_header_line_in_the_head_of_a_mail_is_no_form_label():
    made = sheet([value("V9", "date_event", "09/07/2022", cue="Date")], document_type=PROMPT)
    wide_write.check_form_cues("Summarise this mail for me:\n\nFrom: the landlord\nDate: 09/07/2022\nSubject: the boiler\n\nThe boiler is fixed.", made)
    wide_write.check_form_cues("> Von: Hausverwaltung\n> Datum: 09/07/2022\n\nok", made)
    for text in ("Summarise this:\n\nDate: 09/07/2022\n\nThe boiler is fixed.", "From what I see, the date: 09/07/2022"):  # one line alone is no head of a mail
        with pytest.raises(Rejected, match="form label in running text: date_event"):
            wide_write.check_form_cues(text, made)


def test_the_writer_gets_no_field_label_to_copy_in_running_text():
    """Lead decision D24: on a layout of running text the prompt gives the value and what it is; a cue that the class needs is asked
    for as words of the sentence."""
    on_form = wide_write.writer_prompt(sheet([WEBSITE, NUMBER], document_type=FORM))
    assert 'Usual label: "Web address".' in on_form and 'Cue "Customer no.": it must stand in the same line, field or sentence.' in on_form
    for document_type in (PROSE, TRANSCRIPT, CHAT, PROMPT, SHORT_TEXT):
        made = sheet([WEBSITE, NUMBER], document_type=document_type)
        assert "Web address" not in wide_write.value_lines(made, WEBSITE) and "Usual label" not in wide_write.writer_prompt(made), document_type
        assert ('Its cue word "Customer no." stands in the same sentence or the same turn, as ordinary words of that sentence, without the capital letter '
                'of a field label (a name, an abbreviation and a German noun keep theirs): never as a label with a colon' in wide_write.value_lines(made, NUMBER))
    for layout in ("prose", "short_text", "prompt", "subtitle", "chat", "transcript"):
        assert "field label" in wide_write.LAYOUT_NOTES[layout], layout


def test_a_sheet_text_with_a_form_label_for_running_text_rejects_before_any_call(models):
    """The writer must copy "creencia: racionalista" as it is, so the document would hold a form field in running text: the sheet goes
    without a model call (6.2% of the sheets of these layouts on a plan of 1,200 at the start of round 4)."""
    belief = value("V8", "religion_or_belief", "belief: rationalist", "rationalist")
    fake = models("She wrote that her belief: rationalist, guides her in Leeds.")
    row = wide_write.generate(None, sheet([belief]), "wide_test", seed=3)
    assert (row["status"], row["reason"], fake.calls) == ("rejected", "sheet text with a form label for running text: religion_or_belief", [])
    models("Belief: rationalist\nTown: Leeds")
    assert wide_write.generate(None, sheet([belief], document_type=FORM), "wide_test", seed=3)["status"] == "accepted"
    optional = replace(belief, required=False)
    assert wide_write.generate(None, sheet([optional]), "wide_test", seed=3)["reason"] != "sheet text with a form label for running text: religion_or_belief"


def test_generate_rejects_a_form_label_in_running_text(models):
    models("Ginevra Bellandi moved to Leeds.\nWeb address: http://www.perth-hills.example/about")
    row = wide_write.generate(None, sheet([NAME, WEBSITE]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "form label in running text: url_public")


@pytest.mark.parametrize("style, words, example", [
    ("DD.MM.YYYY", "the day, the month and the year with a dot between them, day and month with two digits (DD.MM.YYYY)", "is 04.03.2026"),
    ("D/M/YYYY", "the day, the month and the year with a slash between them, day and month without a zero in front (5, not 05) (D/M/YYYY)", "is 4/3/2026"),
    ("MM-DD-YYYY", "the month, the day and the year with a hyphen between them, month and day with two digits (MM-DD-YYYY)", "is 03-04-2026"),
    ("YYYY-MM-DD", "the year, the month and the day with a hyphen between them, month and day with two digits (YYYY-MM-DD)", "is 2026-03-04"),
])
def test_the_writer_is_told_the_date_pattern_of_the_sheet(style, words, example):
    """Lead decision D25: the pattern in words, the date of the document as the example, and the rule for the dates that the writer adds."""
    made = sheet([NAME], date_style=style)
    made.date = "2026-03-04"
    prompt = wide_write.writer_prompt(made)
    assert "Date of the document: 2026-03-04\n" in prompt and words in prompt and example in prompt
    assert "Every date that you add yourself has this pattern or has its month in words" in prompt
    assert set(makers.DATE_STYLES) == {*wide_write.DAY_MONTH_STYLES, "YYYY-MM-DD"}


def test_a_sheet_with_a_date_in_digits_needs_its_date_style():
    birth = value("V8", "date_of_birth_numeric", "02/05/1984", person=0)
    assert wide_write.numeric_dates(sheet([NAME, birth])) == ["02/05/1984"]
    with pytest.raises(ValueError, match="no date_style on a sheet with a date in digits"):
        sheet([NAME, birth], date_style="")
    with pytest.raises(ValueError, match="is not a date style"):
        sheet([NAME], date_style="DD/MM/YY")
    made = sheet([NAME, value("V8", "date_of_birth_written", "2 May 1984", person=0)], date_style="")  # a set of before round 4 without a date in digits
    assert "Dates in digits" not in wide_write.writer_prompt(made) and "Date of the document: 2026-03-14\n" in wide_write.writer_prompt(made)


@pytest.mark.parametrize("dates, rejected", [
    (("29.03.2024", "10.1.2020"), True),  # wide_pilot3-de-000006: two digits and as short as the number
    (("15/06/2026", "12-07-2026"), True),  # fr-000084: the bill date of the writer beside the due date of the sheet
    (("12/11/2022", "19.02.63"), True),  # it-000077
    (("03/25/2026", "25/03/2026"), True),  # month first and day first
    (("15.11.2026", "5.3.2024"), False),  # 15.11. reads in D.M.YYYY too
    (("19.02.63", "20.02.2026"), False),  # a two-digit year is a choice of the maker
    (("04/05/2026", "2026-05-04", "2026-05-04T09:14:07Z"), False),  # the ISO pattern is the shape of a machine syntax
    (("04/05/2026",), False),
])
def test_two_patterns_of_a_date_in_digits_reject(dates, rejected):
    """Lead decision D25. Pilot 3: 14 of 82 accepted documents with two such dates = 17.1%."""
    text = " and ".join(dates)
    spans = [Span(text.index(date), text.index(date) + len(date), "DATE_OF_BIRTH" if index else "DATE") for index, date in enumerate(dates)]
    if rejected:
        with pytest.raises(Rejected, match=f"two patterns of a date in digits: {dates[0]} and {dates[1]}"):
            wide_write.check_date_patterns(text, spans)
    else:
        wide_write.check_date_patterns(text, spans)
    wide_write.check_date_patterns(text, [Span(span.start, span.end, "REFERENCE_NUMBER") for span in spans])  # only the spans of dates count


def test_generate_rejects_a_date_of_the_writer_in_another_pattern(models, monkeypatch):
    birth = value("V8", "date_of_birth_numeric", "02/05/1984", person=0, cue="born")
    written = "Ginevra Bellandi, born 02/05/1984, was seen in Leeds on 14.03.2026."
    monkeypatch.setattr(wide_write, "call", FakeModels(written).call)
    monkeypatch.setattr(wide_write.wide_annotate, "annotate", lambda client, made, text, spans: annotated(text, {"14.03.2026": "date_event"}))
    row = wide_write.generate(None, sheet([NAME, birth]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "two patterns of a date in digits: 02/05/1984 and 14.03.2026")


LOG_LINE = "2026-03-14T09:14:{second:02d}Z INFO auth login ok {fields}"


@pytest.mark.parametrize("fields, filled, rejected", [
    ("host=localhost user=- session=-", 12, True),  # wide_pilot3-de-000035: on every line
    ("ip=127.0.0.1", 4, True),  # on a third of the lines
    ("user=-", 2, False),  # two lines of twelve
    ("host=web-01 user=gbellandi", 12, False),
    ("build=-1 ratio=-0.5 host=localhost.example", 12, False),  # no empty field
])
def test_a_log_with_a_filler_field_on_its_lines_rejects(fields, filled, rejected):
    """Lead decision D26. Pilot 3: 13 of 15 logs held host=localhost, 127.0.0.1 or user=-, 9 of them on a fifth of the lines or more."""
    text = "\n".join(LOG_LINE.format(second=second, fields=fields if second < filled else "request=ok") for second in range(12))
    made = sheet([], document_type=LOG)
    if rejected:
        with pytest.raises(Rejected, match="filler field on the lines of a log: " + fields.split()[0]):
            wide_write.check_fillers(text, made, [], [])
    else:
        wide_write.check_fillers(text, made, [], [])
    wide_write.check_fillers(text, sheet([], document_type=PROSE), [], [])


def test_a_variable_beside_a_secret_in_clear_rejects_in_a_configuration_file():
    """Lead decision D26. Pilot 3: 23 of 29 configuration files held a ${VAR} beside a secret in clear (it-000090: db_password as a variable
    and then in clear)."""
    secret = value("V8", "password_generated", "DB_PASSWORD=Tmp297011", "Tmp297011")
    template = value("V9", "url_public", "https://${TENANT}.shop.example/login")
    made = sheet([secret], document_type=CONFIG)
    text = "APP_ENV=production\nDB_HOST=${DB_HOST}\nDB_PASSWORD=Tmp297011"
    spans = list(wide_write.label(text, made, {}))
    assert [span.label for span in spans] == ["PASSWORD"]
    with pytest.raises(Rejected, match=r"variable beside a secret in clear: \$\{DB_HOST\}"):
        wide_write.check_fillers(text, made, spans, [])
    wide_write.check_fillers("APP_ENV=production\nDB_HOST=${DB_HOST}\nDB_PASSWORD=${DB_PASSWORD}", made, [], [])  # a template: every secret is a variable
    wide_write.check_fillers("APP_ENV=production\nDB_PASSWORD=Tmp297011", made, spans, [])
    text = "SHOP_URL=https://${TENANT}.shop.example/login\nDB_PASSWORD=Tmp297011"  # the variable is a text of the sheet
    made = sheet([secret, template], document_type=CONFIG)
    wide_write.check_fillers(text, made, list(wide_write.label(text, made, {})), [])
    wide_write.check_fillers("echo ${HOME}\nDB_PASSWORD=Tmp297011", sheet([secret], document_type="devops_ssh_key_paste"), spans, [])  # a shell script has variables


def test_the_writer_is_told_not_to_fill_logs_and_files_with_empty_fields():
    system, notes = wide_write.WRITER_SYSTEM, wide_write.LAYOUT_NOTES
    assert 'a log with "host=localhost user=-" on every line is no real log' in system
    assert "A file that shows a value of the sheet in clear holds no variable in place of another value" in system
    assert "every line of yours has a tag or a code of the same syntax" in system
    assert "write a variable" not in system and "${VPN_SUBNET}" not in system
    assert "never fill it with localhost, 127.0.0.1 or '-' on line after line" in notes["log"] and "write localhost" not in notes["log"]
    assert "holds no variable (${DB_HOST})" in notes["config"] and "never a key of your own in snake_case or camelCase" in notes["fixed_width"]


# ---------- round 4: rejects that were wrong ----------

@pytest.mark.parametrize("lang, country, name, text, reason", [
    ("es", "ES", "Marco", "Marco abre la clase. Módulo 1: marco teórico. Empiezo con el marco teórico.", None),  # wide_pilot3-es-000042
    ("it", "IT", "Nella", "Nella firma. Gli elettori iscritti nella sezione indicata.", None),  # wide_pilot3-it-000089
    ("it", "IT", "Sara", "Sara firma. La consegna sarà domani.", None),
    ("it", "IT", "Nella", "Nella firma. Poi chiede a nella di firmare ancora, Nella.", None),  # lower case in running text: the reviewers judge it
    ("it", "IT", "Nella", "Nella firma. Vedi nella_moretti.pdf", "unlabelled variant: person_full_name"),  # in a file name
    ("es", "ES", "Marco", "Marco abre la clase. Gracias MARCO.", None),  # in capitals the name has its label
    ("es", "ES", "Yolanda", "Yolanda abre la clase. Gracias yolanda.", "unlabelled variant: person_full_name"),  # no common word
])
def test_a_name_that_is_a_common_word_may_stand_as_that_word(lang, country, name, text, reason):
    made = sheet([value("V1", "person_full_name", f"{name} Moretti", forms=[name])])
    made.lang, made.country = lang, country
    text = f"{name} Moretti. {text}"
    found = wide_write.label(text, made, {})
    assert all(text[span.start].isupper() for span in found)  # the word in lower case has no label
    if reason is None:
        wide_write.check_labels(text, made, found, ())
    else:
        with pytest.raises(Rejected, match=reason):
            wide_write.check_labels(text, made, found, ())


def test_the_name_words_are_names_of_the_pools_of_their_language():
    pools = wide_write.load_pools()
    for lang, words in wide_write.NAME_WORDS.items():
        names = {write.fold(name)[0] for country in taxonomy.LANGUAGE_COUNTRIES[lang] for pool in ("given_female", "given_male", "surname") for name in pools[country][pool]}
        assert set(words.split()) <= names, (lang, sorted(set(words.split()) - names))
        assert set(words.split()) <= wide_write.ordinary_words(lang) and sorted(words.split()) == words.split()


@pytest.mark.parametrize("name, head", [
    ("Galway City Council", "GALWAY CITY COUNCIL"),  # wide_pilot3-en-000087
    ("Instituto Nacional de Migración", "INSTITUTO NACIONAL DE MIGRACIÓN"),  # es-000039
])
def test_the_name_of_an_organisation_in_capitals_is_present_and_labelled(name, head):
    """The 3 "value missing: public_body_name" rejects of pilot 3 held the name in capitals in the head of the letter."""
    body = value("V8", "public_body_name", name)
    text = f"{head}\nHousing section\n\nDear Ginevra Bellandi,\nthe council wrote to you."
    assert labels(text, sheet([NAME, body], document_type="public_benefit_decision"))[0] == (head, "ORGANIZATION", "public_body_name")
    with pytest.raises(Rejected, match="value missing: public_body_name"):
        wide_write.label(text.replace(head, head.lower()), sheet([NAME, body]), {})
    street = value("V9", "street_address_line", "14 Harrow Lane")
    with pytest.raises(Rejected, match="value missing: street_address_line"):  # only a name of a person or an organisation has a form in capitals
        wide_write.label("14 HARROW LANE", sheet([street]), {})


def test_the_reviewers_are_told_three_more_things_that_are_no_value():
    """3 of the 24 "unlabelled value" rejects of pilot 3 were false reports: it-000057, de-000090, fr-000002."""
    system = wide_write.REVIEWER_SYSTEM
    for words in ("the display name of a mailbox of a team, a department or an organisation", "the name of an AI assistant, a chat bot or a voice assistant",
                  "a place word inside the name of a shop, a practice or a company"):
        assert words in system


# ---------- round 4: the one record of a table layout is the head of the document (lead decision D23) ----------

def test_the_one_record_of_a_table_layout_is_a_head_and_the_writer_writes_the_table():
    fields = [wide_render.Field("Name", makers.whole("Ginevra Bellandi", "test"), "person_full_name"),
              wide_render.Field("Member no.", makers.whole("14999622", "test"), "customer_number"), wide_render.Field("Ward", "B2")]
    text, pieces = wide_render.render(random.Random(4), "table", [fields], "en")
    assert text == "Name: Ginevra Bellandi\nMember no.: 14999622\nWard: B2"
    head = Block("B1", "table", text, pieces)
    values = [value("V1", "person_full_name", "Ginevra Bellandi", person=0, block="B1"), value("V2", "customer_number", "14999622", block="B1", cue="Member no.")]
    made = sheet(values, [head], TABLE)
    line = wide_write.block_line(head)
    assert wide_write.header_lines(head) == [] and "header row" not in line.split("The table of the document is yours")[0]
    assert "the head of the document (3 lines)" in line and "three or more rows" in line and "Its lines are written like this one, where … is a value: Name: …" in line
    assert "Every field line of yours is written the same way" in line
    written = f"Ward round list\n{placeholder('B1')}\n\nTest | Result\nHb | 13.1\nCRP | 4\nNa | 139"
    final, inserted, placed, _ = wide_write.insert(written, made)
    assert final.startswith("Ward round list\nName: Ginevra Bellandi\nMember no.: 14999622\nWard: B2\n\nTest | Result")
    wide_write.check_blocks(final, made)
    wide_write.check_labels(final, made, wide_write.label(final, made, inserted), placed)
    rows = [[*fields]] * 3
    table = Block("B1", "table", *wide_render.write(wide_render.Table("rule", True, True, False, header=True), rows))
    assert wide_write.header_lines(table) and "The program writes its header row too" in wide_write.block_line(table)


def test_an_xml_block_with_namespace_prefixes_is_checked_and_shown_as_a_part_of_its_file():
    """Lead decision D23: the block of a UBL invoice keeps the tags of the syntax (<cbc:ID>). Its prefixes are declared by the root element
    of the file, so the block does not parse alone: the sheet check binds them, and the line of the block tells the writer to declare
    them."""
    text = "<Invoice>\n  <cbc:ID>INV-7</cbc:ID>\n  <cac:PaymentMeans>\n    <cbc:PaymentID>RF18</cbc:PaymentID>\n  </cac:PaymentMeans>\n</Invoice>"
    assert wide_write.xml_prefixes(text) == ["cbc", "cac"] and wide_write.xml_prefixes("<a><b>1</b></a>") == []
    assert wide_write.file_problem(text, "xml", text) and not wide_write.file_problem(wide_write.with_prefixes_bound(text), "xml", text)
    assert wide_write.with_prefixes_bound("<a><b>1</b></a>") == "<a><b>1</b></a>"
    line = wide_write.block_line(Block("B1", "xml", text, [Piece(20, 25, "REFERENCE_NUMBER", "order_invoice_ticket_number")]))
    assert 'namespace prefixes cbc, cac: the root element of your file declares each of them (xmlns:cbc="...")' in line
    assert "namespace prefixes" not in wide_write.block_line(Block("B1", "xml", "<a>\n  <b>1</b>\n</a>", []))


# ---------- build round 5, wave 3 (package writer) ----------

HL7 = "health_hl7_message"
HL7_TEXT = ("MSH|^~\\&|ADT_OSP|OSPEDALE|REG_CLIN|OSPEDALE|20231106|| ADT^A01|MSG0001|P|2.5\n"
            "EVN|A01|20231106\n"
            "PID|1||5668579^^^MR~GLLBCM74L54E178N^^^SS||GALLIZIO^BIANCA MARIA||19740714|F|||VIA DEI GIARDINI 159^^FIRENZE^FI^50122^ITA||055 202 1465\n"
            "PV1|1|I|||||||||||||||||15082102")


def hl7_sheet() -> WideSheet:
    """The sheet of wide_pilot4-it-000005 (data/synth/wide_pilot4/sheets.jsonl, read with wide_remap.v1_sheets): a real HL7 message that
    round 4 rejected with "cue missing: medical_record_number"."""
    address = SheetValue("V4", "address_structured_syntax", "Address in a machine syntax", "VIA DEI GIARDINI 159^^FIRENZE^FI^50122^ITA", cue="PID.11",
                         match="every_occurrence", format="test", pieces=[
                             Piece(0, 20, "STREET_ADDRESS", "address_structured_syntax"), Piece(22, 29, "LOCATION", "city"),
                             Piece(30, 32, "REGION_OR_COUNTRY", "region_or_state"), Piece(33, 38, "POSTAL_CODE", "postal_code_it"),
                             Piece(39, 42, "REGION_OR_COUNTRY", "country")])
    values = [value("V1", "medical_record_number", "5668579", cue="PID-3 MR"), value("V2", "person_name_machine_syntax", "GALLIZIO^BIANCA MARIA", cue="PID-5"),
              value("V3", "date_of_birth_compact", "19740714", cue="PID-7"), address, value("V5", "it_codice_fiscale", "GLLBCM74L54E178N", cue="PID-3 SS"),
              value("V6", "phone_it", "055 202 1465", cue="PID-13"), value("V7", "medical_record_number", "15082102", "")]
    made = WideSheet("wide_pilot4-it-000005", "it", "IT", HL7, "claude-haiku-5-5", 36, "2023-11-06", "an admission", [
        SheetPerson("Bianca Maria", "Gallizio", "F", "1974-07-14", "the patient")], values, date_style="YYYY-MM-DD")
    wide_write.check_sheet(made)
    return made


def checked(text: str, made: WideSheet) -> None:
    wide_write.check_labels(text, made, wide_write.label(text, made, {}), ())


def test_a_value_in_the_field_that_its_hl7_cue_names_has_its_cue():
    """Round 4, verify.closed defect 0: the cue "PID-3 MR" says where the value stands in the message; the words "PID-3 MR" stand in no
    real HL7 line. 1 of 1 HL7 sheets of pilot 4 was rejected for it."""
    assert taxonomy.DOCUMENT[HL7].layout == "fixed_width"
    made = hl7_sheet()
    checked(HL7_TEXT, made)
    number = HL7_TEXT.index("5668579")
    assert wide_write.hl7_cue_present(HL7_TEXT, number, number + 7, "PID-3 MR") and wide_write.hl7_cue_present(HL7_TEXT, number, number + 7, "PID.3")
    assert not wide_write.hl7_cue_present(HL7_TEXT, number, number + 7, "PID-3 SS") and not wide_write.hl7_cue_present(HL7_TEXT, number, number + 7, "PID-4")
    assert not wide_write.hl7_cue_present(HL7_TEXT, number, number + 7, "NK1-3") and not wide_write.hl7_cue_present(HL7_TEXT, number, number + 7, "Numero paziente")
    second = HL7_TEXT.index("GLLBCM74L54E178N")
    assert wide_write.hl7_cue_present(HL7_TEXT, second, second + 16, "PID-3 SS") and not wide_write.hl7_cue_present(HL7_TEXT, second, second + 16, "PID-3 MR")
    moved = HL7_TEXT.replace("5668579^^^MR~", "").replace("||055 202 1465", "||055 202 1465|||||5668579^^^MR")  # the number in PID-18
    with pytest.raises(Rejected, match="cue missing: medical_record_number"):
        checked(moved, made)
    with pytest.raises(Rejected, match="cue missing: medical_record_number"):
        checked(HL7_TEXT.replace("5668579^^^MR", "5668579^^^SS"), made)  # the identifier type of another number
    with pytest.raises(Rejected, match="cue missing: date_of_birth_compact"):
        checked(HL7_TEXT.replace("||19740714|F", "|19740714||F"), made)  # the date in PID-6
    msh = "MSH|^~\\&|ADT|OSP|REG|OSP|20231106"
    assert wide_write.hl7_cue_present(msh, msh.index("2023"), len(msh), "MSH-7")  # the field separator is MSH-1


def test_the_identifier_type_of_an_hl7_cue_is_the_type_code_of_the_value_alone():
    """Review of wave 3: "5668579^^^MR^SS" passed for the cue "PID-3 MR" (MR is the assigning authority there, SS the type), and so
    did the value "5668579" inside "5668579-2^^^MR". A real message ends its segments with a carriage return."""
    def present(line: str, cue: str = "PID-3 MR") -> bool:
        return wide_write.hl7_cue_present(line, line.index("5668579"), line.index("5668579") + 7, cue)

    assert present("PID|1||5668579^^^MR") and present("PID|1||5668579^^^HOSP^MR") and present("PID|1||5668579^^^HOSP^MR^extra")
    assert not present("PID|1||5668579^^^MR^SS")  # five components: the type code is the fifth
    assert not present("PID|1||5668579-2^^^MR")  # the value does not end its component
    assert not present("PID|1||5668579^MR") and not present("PID|1||5668579^^^^^MR")
    assert present("MSH|^~\\&|A|B\rPID|1||5668579^^^MR") and not present("MSH|^~\\&|A|B\rPV1|1||5668579^^^MR")


def test_the_positional_cue_counts_only_in_an_hl7_message():
    """Other syntaxes do not change: the same line in a file that is no HL7 message needs the words of the cue."""
    number = value("V1", "medical_record_number", "5668579", cue="PID-3 MR")
    line = "PID|1||5668579^^^MR||"
    with pytest.raises(Rejected, match="cue missing: medical_record_number"):
        checked(line, in_country([number], "it", "IT", "banking_swift_mt103"))
    checked(line, in_country([number], "it", "IT", HL7))


DICTATION = ("Dictation by the consultant, outpatient clinic, St. Dunstan Hillcrest Hospital, Boise\nDate: 06-24-2023\n\nDear colleague,\n\n"
             "Thanks for referring Mordecai Di Caprio to clinic. He came in today on his own.\n\nKind regards,\nOutpatient consultant dermatology")
INTERVIEW = ("Transkript Leitfadeninterview\nInstitut für Soziologie, Universität Wien\nDatum: 16.06.2022\nAufnahme: Einzelinterview, Dauer ca. 62 Minuten\n\n"
             "Interviewer: Guten Tag, danke, dass Sie sich heute die Zeit genommen haben.\n\nInterviewte: Ja, gerne. Also ich wohne noch bei meinen Eltern.\n\n"
             "Interviewer: Und am Wochenende?\n\nInterviewte: Am Wochenende arbeite ich zwei Tage im Supermarkt.")


def test_a_date_line_in_the_head_of_a_document_is_no_form_label():
    """Round 4, verify.closed defect 2: both rejects of the new check of pilot 4 were the date line in the head of a dictated letter
    (wide_pilot4-en-000000) and of an interview transcript (de-000025). Inside the body the check stays."""
    english = in_country([value("V1", "date_event", "06-24-2023")], "en", "US", "health_dictated_letter")
    german_sheet = in_country([value("V6", "date_event", "16.06.2022")], "de", "AT", "research_interview_transcript")
    assert "Date" in wide_write.pool_labels("date_event", english) and "Datum" in wide_write.pool_labels("date_event", german_sheet)
    wide_write.check_form_cues(DICTATION, english)
    wide_write.check_form_cues(INTERVIEW, german_sheet)
    wide_write.check_form_cues(INTERVIEW.replace("Minuten\n\nInterviewer", "Minuten\nInterviewer"), german_sheet)  # no empty line: the lines before the first turn
    in_the_body = INTERVIEW.replace("Interviewer: Und am Wochenende?", "Datum: 16.06.2022").replace("\nDatum: 16.06.2022\nAufnahme", "\nAufnahme")
    assert in_the_body.count("Datum: 16.06.2022") == 1
    with pytest.raises(Rejected, match="form label in running text: date_event"):
        wide_write.check_form_cues(in_the_body, german_sheet)
    with pytest.raises(Rejected, match="form label in running text: date_event"):  # a head line again below the first paragraph
        wide_write.check_form_cues(DICTATION.replace("\n\nKind regards", "\n\nDate: 06-24-2023\n\nKind regards").replace("Boise\nDate: 06-24-2023", "Boise"), english)


@pytest.mark.parametrize("text, document_type", [
    ("[09:30] Me: did you get the letter?\nDocument date: 18/02/2025\n[09:31] Support: yes, we have it\n[09:32] Me: thanks", "hr_chat_thread"),  # between two turns
    ("[09:30] Bot: welcome to the HR chat\nDocument date: 18/02/2025\n[09:31] Me: hello\n[09:32] Support: hi\n[09:33] Me: bye\n[09:34] Support: bye",
     "hr_chat_thread"),  # review of wave 3: after the turn of a sender that speaks once (its line has the time stamp of a turn)
    ("[09:30] Me: did you get it?\n[09:31] Support: yes\nDocument date: 18/02/2025\n\n[09:40] Me: thanks\n[09:41] Support: bye", "hr_chat_thread"),  # in the first block, after a turn
    ("Our ref 12\nDocument date: 18/02/2025\nThank you.", PROSE),  # one block of 3 lines: no text follows it
    ("Document date: 18/02/2025\n" + "A long line of the body that says a lot of things about the visit and goes on. " * 2 + "\n\nMore text.", PROSE),  # a line over 100 characters
    ("\n".join(["Line of the head"] * 8) + "\nDocument date: 18/02/2025\n\nMore text.", PROSE),  # a block of 9 lines
])
def test_a_form_label_outside_the_head_still_rejects(text, document_type):
    made = sheet([value("V9", "date_event", "18/02/2025")], document_type=document_type)
    assert "Document date" in wide_write.pool_labels("date_event", made)
    with pytest.raises(Rejected, match="form label in running text: date_event"):
        wide_write.check_form_cues(text, made)


def test_in_head_names_the_lines_of_the_head():
    lines = INTERVIEW.split("\n")
    starts = [sum(len(line) + 1 for line in lines[:number]) for number in range(len(lines))]
    nobody = frozenset()  # no speaker that the sheet knows: the rules of the text alone
    assert [wide_write.in_head(INTERVIEW, start, "transcript", nobody) for start in starts[:7]] == [True, True, True, True, True, False, False]
    chat = "Export of the chat\n[09:30] Me: hello\n[09:31] You: hi\n[09:32] Me: bye"
    assert [wide_write.in_head(chat, chat.index(line), "chat", nobody) for line in chat.split("\n")] == [True, False, False, False]
    assert not wide_write.in_head("One line\nTwo lines", 0, "prose", nobody) and wide_write.in_head("One line\n\nBody", 0, "prose", nobody)
    once = "Export\n[09:30] Bot: welcome\n[09:31] Me: hello\n[09:32] You: hi\n[09:33] Me: bye"
    assert wide_write.first_turn(once, nobody) == once.index("[09:30]") and wide_write.first_turn(chat, nobody) == chat.index("[09:30]")
    assert wide_write.first_turn(INTERVIEW, nobody) == INTERVIEW.index("Interviewer:") and wide_write.first_turn(DICTATION, nobody) is None


GERMAN_JSON = '{\n  "vollstaendiger_name": "Ginevra Bellandi"\n}'
ENGLISH_JSON = '{\n  "full_name": "Ginevra Bellandi"\n}'


def keyed(document_type: str, key_language: str, lang: str = "de", block_text: str = GERMAN_JSON) -> WideSheet:
    start = block_text.index("Ginevra")
    block = Block("B1", "json", block_text, [Piece(start, start + 16, "PERSON_NAME", "person_full_name")])
    made = sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0)], [block], document_type)
    made.lang, made.country, made.key_language = lang, {"de": "DE", "en": "GB"}[lang], key_language
    wide_write.check_sheet(made)
    return made


def test_the_writer_is_told_the_language_of_the_keys_that_it_adds():
    """Round 4, verify.closed defect 6 (D18): 5 of 163 structured documents of another language held keys of two languages; the second
    language came from the keys that the writer added. The prompt names the key language of the sheet."""
    local = "every key, tag or column name that you add is made of German words in the style of the given keys; no English key"
    english = "every key, tag or column name that you add is an English key in the style of the given keys"
    prompt = wide_write.writer_prompt(keyed(JSON, "de"))
    assert local in prompt and english not in prompt
    prompt = wide_write.writer_prompt(keyed(JSON, "en", block_text=ENGLISH_JSON))
    assert english in prompt and "German words" not in prompt
    assert english in wide_write.writer_prompt(keyed(JSON, "en", lang="en", block_text=ENGLISH_JSON))
    for document_type in (PROSE, FORM, TABLE, TRANSCRIPT, "health_hl7_message"):
        prompt = wide_write.writer_prompt(sheet([NAME], document_type=document_type))
        assert "every key, tag or column name that you add" not in prompt, document_type
    assert wide_write.KEY_LAYOUTS == {"key_value", "config", "json", "xml", "csv", "payload", "code", "log"}
    for layout in wide_write.KEY_LAYOUTS:
        document_type = next(document.id for document in taxonomy.DOCUMENT_TYPES if document.layout == layout)
        made = sheet([NAME], document_type=document_type) if layout != "csv" else None
        assert made is None or english in wide_write.writer_prompt(made), layout


def test_a_sheet_of_a_key_layout_needs_its_key_language():
    made = keyed(JSON, "de")
    for wrong, problem in (("", "no key_language"), ("fr", "key_language")):
        made.key_language = wrong
        with pytest.raises(ValueError, match=problem):
            wide_write.check_sheet(made)
    old = sheet([NAME], key_language="")  # a prose sheet of a set that was built before round 5
    wide_write.check_sheet(old)


def test_the_speaker_labels_are_words_of_the_language_of_the_document():
    """Round 4, verify.closed defect 10: 6 of 19 chats and transcripts of another language used English speaker or sender labels
    ("Agent:" and "Caller:" on every turn of a Spanish call, "Me:" in a French chat)."""
    assert set(wide_write.SPEAKER_WORDS) == set(wide_write.LANGUAGES) and all(len(words) == 6 for words in wide_write.SPEAKER_WORDS.values())
    assert wide_write.SPEAKER_WORDS["pt"] == ("Atendente", "Cliente", "Eu", "Tu", "Suporte", "Contacto desconhecido")
    never = "never an English label in a document of another language"
    chat = in_country([NAME], "es", "ES", "hr_chat_thread")
    prompt = wide_write.writer_prompt(chat)
    assert "Yo, Tú, Soporte, Agente 2, Contacto desconocido" in prompt and never in prompt
    assert "Caller" not in prompt and "Unknown contact" not in prompt and "(Me, You" not in prompt
    call = wide_write.writer_prompt(in_country([NAME], "es", "ES", TRANSCRIPT))
    assert "a speaker label that is a role (Agente, Cliente" in call and never in call and "Caller" not in call
    english = wide_write.writer_prompt(sheet([NAME], document_type=TRANSCRIPT))
    assert "a speaker label that is a role (Agent, Caller" in english and never not in english
    german_call = wide_write.writer_prompt(in_country([NAME], "de", "DE", TRANSCRIPT))
    assert "(Berater, Anrufer" in german_call
    mixed = in_country([NAME], "es", "ES", "hr_chat_thread")
    mixed.writer_variations = ["mixed_languages"]
    assert never not in wide_write.writer_prompt(mixed) and "Yo, Tú, Soporte" in wide_write.writer_prompt(mixed)  # the free choice stays
    rule_5 = wide_write.WRITER_SYSTEM.split("\n5. ")[1].split("\n6. ")[0]
    assert "(Agent, Caller, Me)" not in wide_write.WRITER_SYSTEM and "Caller" not in rule_5
    assert "a speaker label or a chat sender is a short role in the words of the language of the document" in rule_5


def test_generate_gives_the_places_of_the_lookalikes_of_the_sheet(models):
    """Decision D36: meta["no_label"] holds [start, end, kind] for each look-alike of the sheet in the text, kind = its name without the
    notes for the writer. policy.check_doc reads it: no span overlaps an entry."""
    from piily import policy

    batch = value("V8", "access_code_long", "984596264", "")
    batch.name = "batch, lot or form number of 9 digits (a number of goods or of a blank form, not a code and not a file of a person)"
    written = WRITTEN + " Batch 984596264 was closed. The rose garden is open."
    models(written)
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER, batch, WORD_ROSE]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("accepted", None)
    assert [(written[start:end], kind) for start, end, kind in row["meta"]["no_label"]] == [
        ("PO-128657", ORDER.name), ("984596264", "batch, lot or form number of 9 digits"), ("rose", "ordinary word that is also a name")]
    doc = Doc(row["id"], "wide_test", "en", row["text"], [Span(**span) for span in row["spans"]], row["meta"])
    policy.check_doc(doc)
    models(WRITTEN)
    assert wide_write.generate(None, sheet([NAME, NUMBER]), "wide_test", seed=3)["meta"]["no_label"] == []


WORD_ROSE = value("V11", "person_given_name", "rose", "", required=False)


def test_a_span_on_a_lookalike_rejects_and_a_span_around_it_is_its_label():
    text = "Order PO-128657 and file PO-128657-A of Leeds, 33 kg."
    made = sheet([ORDER, WEIGHT], words=10)
    assert [(text[start:end], kind) for start, end, kind in wide_write.no_label(text, made, [], (), ())] == [
        ("PO-128657", ORDER.name), ("PO-128657", ORDER.name), ("33 kg", WEIGHT.name)]
    around = Span(text.index("PO-128657-A"), text.index("PO-128657-A") + 11, "REFERENCE_NUMBER")  # a longer value of the sheet holds the string
    assert [text[start:end] for start, end, _ in wide_write.no_label(text, made, [around], (), ())] == ["PO-128657", "33 kg"]
    with pytest.raises(Rejected, match="span on a look-alike: CASE_NUMBER"):
        wide_write.no_label(text, made, [Span(0, 9, "CASE_NUMBER")], (), ())  # "Order PO-": a part of the look-alike
    with pytest.raises(Rejected, match="span on a look-alike: PHYSICAL_DESCRIPTION"):
        wide_write.no_label(text, made, [Span(text.index("33"), text.index("33") + 2, "PHYSICAL_DESCRIPTION")], (), ())


def test_a_lookalike_of_a_block_has_its_place_only_inside_the_block():
    """A look-alike field of a block ("quantity; it stands in B1": 44) is a short string. Outside the block the same digits are another
    thing: the age of a person there keeps its label."""
    block = Block("B1", "csv", "name;qty\nGinevra Bellandi;44", [Piece(9, 25, "PERSON_NAME", "person_full_name")])
    quantity = value("V8", "height_or_weight", "44", "", block="B1", required=False)
    quantity.name = "quantity; it stands in ⟦B1⟧"
    made = sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0), quantity], [block], CSV)
    text, _, placed, _ = wide_write.insert(f"# aged 44\n{placeholder('B1')}", made)
    age = Span(text.index("44"), text.index("44") + 2, "AGE")
    assert [(start, text[start:end], kind) for start, end, kind in wide_write.no_label(text, made, [age], placed, ())] == [(text.rindex("44"), "44", "quantity")]
    wide_write.check_lookalikes(text, made, [age], placed)
    with pytest.raises(Rejected, match="annotated span on a look-alike: AGE"):
        wide_write.check_lookalikes(text, made, [Span(text.rindex("44"), text.rindex("44") + 2, "AGE")], placed)


def test_the_places_without_a_label_follow_the_text_through_the_post_transforms(models):
    """wide_post changes the text after labelling. The entries of meta["no_label"] are the places of the look-alikes in the final text:
    a look-alike that a transform broke over two lines gives one entry per line, as a span does."""
    from piily import policy

    body = " ".join(f"The team met in Leeds for review {number} of the plan and wrote a long note about it." for number in range(12))
    written = f"{WRITTEN}\n\n{body}\n\nBatch reference PO-128657 was closed again."
    for variation in ("pdf_text_layer", "zero_width_or_homoglyph", "ocr_noise"):
        for seed in range(6):
            models(written)
            made = sheet([NAME, NUMBER, ORDER], post_variations=[variation], words=200, document_type="health_referral_letter")
            row = wide_write.generate(None, made, "wide_test", seed=seed)
            assert row["status"] == "accepted", (variation, seed, row["reason"])
            doc = Doc(row["id"], "wide_test", "en", row["text"], [Span(**span) for span in row["spans"]], row["meta"])
            policy.check_doc(doc)
            shown = ["".join(char for char in row["text"][start:end] if char.isalnum() or char == "-") for start, end, _ in row["meta"]["no_label"]]
            assert len(shown) >= 2 and all(len(piece) >= 1 and "\n" not in row["text"][start:end] for piece, (start, end, _) in zip(shown, row["meta"]["no_label"]))
            assert {kind for _, _, kind in row["meta"]["no_label"]} == {ORDER.name}
            if row["meta"]["post_applied"] == []:
                assert shown == ["PO-128657", "PO-128657"]


def test_a_run_starts_only_with_the_pools_of_its_plan(models, monkeypatch, tmp_path):
    """A plan is the same only with the same pools (wide_sheets.pools_sha): labels and values of a sheet come from them. A run on a
    folder whose plan.json names other pool files, or that has no plan.json, stops before any call."""
    fake = models(WRITTEN)
    folder = tmp_path / "data" / "synth" / "wide_test"
    write_sheets(folder / "sheets.jsonl", [sheet([NAME, NUMBER, ORDER])])
    monkeypatch.setattr(wide_write, "ROOT", tmp_path)
    monkeypatch.setattr(wide_write.anthropic, "Anthropic", lambda **options: None)
    monkeypatch.setattr(sys, "argv", ["wide_write", "--name", "wide_test", "--workers", "1"])
    with pytest.raises(ValueError, match="no plan.json"):
        wide_write.main()
    today = wide_write.wide_sheets.pools_sha()
    assert len(today) > 10 and all(path.startswith("data/synth/pools") for path in today)
    changed, gone = sorted(today)[0], sorted(today)[1]
    (folder / "plan.json").write_text(json.dumps({"pools_sha": {**{path: sha for path, sha in today.items() if path != gone}, changed: "0" * 64, "data/synth/pools_wide/old.json": "1" * 64}}))
    with pytest.raises(ValueError) as problem:
        wide_write.main()
    assert f"changed: {changed}" in str(problem.value) and f"new: {gone}" in str(problem.value) and "gone: data/synth/pools_wide/old.json" in str(problem.value)
    (folder / "plan.json").write_text(json.dumps({"name": "wide_test"}))
    with pytest.raises(ValueError, match="no pools_sha"):
        wide_write.main()
    assert fake.calls == []
    (folder / "plan.json").write_text(json.dumps({"pools_sha": today}))
    wide_write.main()
    assert len(fake.calls) == 3


BASIC = "Authorization: Basic dXNlcjpwYXNz"


def test_generate_rejects_a_closed_value_that_a_pattern_finds_outside_the_spans(models):
    """Lead decision B8 of gate G2: no generation run before closed_patterns is in generate. The check runs right after the reviewers
    (they reported nothing here) and before the annotator pass."""
    fake = models(f"{WRITTEN}\n{BASIC}")
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("rejected", "closed value without a label: basic_auth")
    assert [usage["step"] for usage in row["usage"]] == ["write", "review", "review"] and len(fake.calls) == 3
    given = value("V8", "basic_auth_encoded", BASIC, "dXNlcjpwYXNz", cue="Authorization: Basic")
    models(f"{WRITTEN}\n{BASIC}")
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER, given]), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("accepted", None)  # the sheet gives it: it has its span
    block = value("V8", "basic_auth_encoded", "dXNlcjpwYXNz", "")  # the look-alike of the sheet: an encoded block
    models(f"{WRITTEN}\n{BASIC}")
    assert wide_write.generate(None, sheet([NAME, NUMBER, ORDER, block]), "wide_test", seed=3)["status"] == "accepted"
    models(f"{WRITTEN} Asthma, ICD-10 J45.9, since 2019.")
    row = wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)
    assert row["reason"] == "closed value without a label: medical_code"  # a code that the annotator would give no mark


def test_the_prompts_name_the_new_kinds_of_closed_values():
    """M07, M08, S10, S11: the kinds that build round 5 added to closed classes, in the words of the writer (never invent one) and of the
    reviewers (report one)."""
    words = wide_write.CLOSED_IN_WORDS
    for name, parts in {
        "HEALTH_ID": ("accession, specimen or order number of a laboratory", "prescription number", "prior-authorisation or referral number"),
        "PASSWORD": ("the Base64 of a login and its password after 'Authorization: Basic'",),
        "DEVICE_ID": ("unique device identifier (UDI) of the device of one patient",),
        "BANK_ACCOUNT": ("number of a loan, a mortgage or a credit agreement",),
        "CUSTOMER_ID": ("the UUID or the hash of the record or the account of one person",),
        "PIN_OR_CODE": ("access or security code of 8 to 12 digits", "pairing or setup code of a device"),
        "API_KEY_TOKEN": ("client secret of an application", "token of an identity provider or of a secret manager"),
        "PRIVATE_KEY": ("seed of a one-time-password generator (TOTP)", "master or unseal key of a secret store"),
    }.items():
        for part in parts:
            assert part in words[name], (name, part)
            assert part in wide_write.WRITER_SYSTEM and part in wide_write.REVIEWER_SYSTEM
    reviewer = wide_write.REVIEWER_SYSTEM
    assert ("hashes, UUIDs (except the id of the record or the account of one person whose field or path names the person: user_id=..., "
            "/members/..., Patient/...: a CUSTOMER_ID, or a HEALTH_ID for a patient), trace and request ids") in reviewer
    assert "except a code of a clinical coding system (MEDICAL_CODE above)" in reviewer


PASSPORT = value("V8", "passport_gb", "L8065620")
IN_PLACE = "value_in_place_of_its_name"


def named(text: str, made: WideSheet) -> list[str]:
    """The numbers in the place of their name that the text names all the same (item S6 of batch 5: wide_write.named_in_place). The
    text passes the label checks with or without a naming word: until batch 5 a naming word was the reject "naming word before a
    value without its name"."""
    checked(text, made)
    return wide_write.named_in_place(text, made)


def test_a_document_number_in_the_place_of_its_name_is_labelled_and_a_naming_word_before_it_is_found():
    """Decision D40 N2: "send a copy of your L8065620". The number of such a sheet has no cue and stands without the word that names
    it. 0 of 12 such prompts of the review of wave 2 named the variation. Item S6 of batch 5: a naming word before the number does
    not reject the text (the span on the number is right: 17 of 17 such rejects of pilot 5); named_in_place() names the number."""
    assert taxonomy.ENTITY["passport_gb"].label_class in taxonomy.VARIATION[IN_PLACE].applies_to and not PASSPORT.cue
    made = sheet([NAME, PASSPORT], document_type=PROMPT, writer_variations=[IN_PLACE])
    assert "Passport number" in wide_write.pool_labels("passport_gb", made)
    text = "Ginevra Bellandi here. Please send a copy of your L8065620 before Friday."
    assert ("L8065620", "PASSPORT_NUMBER", "passport_gb") in labels(text, made)
    assert named(text, made) == []
    for wrong in ("Please send a copy of your passport number L8065620 before Friday.", "My Passport No. is still L8065620, Ginevra Bellandi."):
        assert named(f"Ginevra Bellandi here. {wrong}", made) == ["passport_gb"]
    far = "The passport number is needed, I know, and I will look for the paper tonight. Ginevra Bellandi here: L8065620 is what you asked for."
    assert named(far, made) == []  # the naming word stands more than 45 characters before the value
    plain = sheet([NAME, PASSPORT], document_type=PROMPT)
    assert named("Ginevra Bellandi, passport number L8065620.", plain) == []  # a sheet without the variation keeps the naming word
    prompt = wide_write.writer_prompt(made)
    assert wide_write.WRITER_WORDING[IN_PLACE] in prompt and taxonomy.VARIATION[IN_PLACE].description not in prompt
    assert "without the word for it: 'send a copy of your <value>'" in wide_write.WRITER_WORDING[IN_PLACE]
    line = wide_write.value_lines(made, PASSPORT)
    assert "Write it where the sentence would name this document of the person, without the word that names it" in line
    assert "Write it where" not in wide_write.value_lines(made, NAME) and "Write it where" not in wide_write.value_lines(plain, PASSPORT)


def test_a_short_naming_word_counts_only_in_its_own_case():
    """A label of 4 characters or less is an acronym (PAN, NIR, DNI): the Spanish word "pan" before a card number is no naming word."""
    card = value("V8", "payment_card_number", "4356741907331384")
    made = in_country([card], "es", "ES", PROMPT)
    made.writer_variations = [IN_PLACE]
    assert "PAN" in wide_write.pool_labels("payment_card_number", made)
    assert named("Compré pan y pagué con 4356741907331384 en la tienda.", made) == []
    assert named("El PAN 4356741907331384 no pasa.", made) == ["payment_card_number"]


@pytest.mark.parametrize("sentence, numbers, shown", [
    ("Please send a copy of your L8065620 before Friday.", [], True),
    ("Please send a copy of your passport number L8065620 before Friday.", ["passport_gb"], False),
])
def test_generate_keeps_a_document_with_a_naming_word_before_a_number_in_place_and_leaves_the_variation_out(models, sentence, numbers, shown):
    """Item S6 of batch 5 (pilot 5: 17 rejects of 87 in-place sheets, Sonnet 14 of 33; the span on the number was right in 17 of 17).
    The document is kept. Its meta lists the variation only when the text shows it, the row names the numbers that the text named,
    and the manifest counts the sheets, the accepted documents and the documents that show the variation."""
    made = sheet([NAME, PASSPORT], document_type=PROMPT, writer_variations=[IN_PLACE, "typos_near_value"])
    models(f"Ginevra Bellandi here, writing from Leeds.\n{sentence}")
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert (row["status"], row["reason"], row["named_in_place"]) == ("accepted", None, numbers)
    assert ("L8065620", "PASSPORT_NUMBER") in [(row["text"][span["start"]:span["end"]], span["label"]) for span in row["spans"]]
    assert row["meta"]["variations"] == ([IN_PLACE] if shown else []) + ["typos_near_value"]
    plain = sheet([NAME, PASSPORT], document_type=PROMPT)  # a sheet without the variation is not counted
    plain.id = "s2"
    rows = [row, wide_write.generate(None, plain, "wide_test", seed=3)]
    assert (rows[1]["status"], rows[1]["named_in_place"], rows[1]["meta"]["variations"]) == ("accepted", [], [])
    assert wide_write.build_manifest("wide_test", 3, rows, {"s1": made, "s2": plain})["in_place_numbers"] == {"sheets": 1, "accepted": 1, "shown": int(shown)}


def test_the_writer_puts_the_bare_number_of_a_table_without_a_header_into_the_table():
    """Backlog of package sampler (wave 2): the taxonomy text of the variation speaks about classes and names no place for the number
    ("only the shape of each value shows its class"). The writer is told where the number of the sheet stands."""
    card = value("V8", "payment_card_number", "4356741907331384")
    prompt = wide_write.writer_prompt(sheet([NAME, card, EMAIL], document_type=TABLE, writer_variations=["table_without_header"]))
    assert wide_write.WRITER_WORDING["table_without_header"] in prompt and taxonomy.VARIATION["table_without_header"].description not in prompt
    assert "stand in the cells of its rows, with no label and no naming word beside them" in prompt


@pytest.mark.parametrize("text", [
    "My passport is L8065620.", "My passport L8065620 expires soon.", "Passport: L8065620.", "The number in my passport reads L8065620.",
    "My UK passport (L8065620) is lost."])
def test_the_name_of_the_document_without_its_number_word_is_a_naming_word(text):
    """Review of wave 3: only a whole label of the pools counted ("passport number"), so 8 of 13 texts with a naming word before the
    number passed. The label without its number word names the document too."""
    made = sheet([PASSPORT], document_type=PROMPT, writer_variations=[IN_PLACE])
    assert named(text, made) == ["passport_gb"]


def test_the_names_of_a_document_are_its_labels_without_their_number_words():
    made = sheet([PASSPORT], document_type=PROMPT, writer_variations=[IN_PLACE])
    assert wide_write.document_names(wide_write.pool_labels("passport_gb", made)) == ("Passport", "UK passport", "passport")
    assert wide_write.document_names(("N° de carte bancaire", "Numéro de la carte", "Reisepass-Nr.", "Reisepassnummer", "Nummer des Reisepasses", "reisepass_nr",
                                      "Social Security #", "N.º de DNI", "cc_number", "Codice fiscale", "Passeport n°")) == (
        "carte bancaire", "carte", "Reisepass", "Reisepasses", "reisepass", "Social Security", "Passeport")  # no name of 3 characters or less; a label without a number word is a label
    card = value("V8", "payment_card_number", "4356741907331384")
    cards = sheet([card], document_type=PROMPT, writer_variations=[IN_PLACE])
    for wrong in ("I paid with my credit card 4356741907331384 yesterday.", "My card 4356741907331384 was declined."):
        assert named(wrong, cards) == ["payment_card_number"]
    assert named("I paid 40 pounds with 4356741907331384 yesterday and it was declined.", cards) == []
    german = in_country([value("V8", "passport_de", "C01X00T47")], "de", "DE", PROMPT)
    german.writer_variations = [IN_PLACE]
    assert named("Mein Reisepass C01X00T47 ist abgelaufen.", german) == ["passport_de"]
    french = in_country([value("V8", "passport_fr", "14AB12345")], "fr", "FR", PROMPT)
    french.writer_variations = [IN_PLACE]
    assert named("Mon passeport 14AB12345 est périmé.", french) == ["passport_fr"]
    assert named("Merci d'envoyer une copie de votre 14AB12345 avant vendredi.", french) == []


def test_the_reviewers_do_not_report_the_numbers_of_a_legal_text():
    """Decision D40, J2 to J4: a court case number, own or cited, is CASE_NUMBER; an ECLI code and paragraph, footnote, page, article,
    directive and regulation numbers have no label. Without these words a reviewer can report "Regulation (EC) No 883/2004" or an ECLI
    code as an unlisted CASE_NUMBER and reject every opinion (backlog of package legal-dates; review of wave 3)."""
    no_number = "ECLI codes; paragraph, footnote, page and article numbers; numbers of directives, regulations and laws (Regulation (EC) No 883/2004)"
    never = wide_write.REVIEWER_SYSTEM.split("Never report:")[1].split("ORDINARY WORDS:")[0]
    assert f"- {no_number}: no value of any kind above, also in a legal text" in never
    assert wide_write.CLOSED_IN_WORDS["CASE_NUMBER"] == ("case, file, claim or deed number, number of a court case that a legal text cites (C-209/03); not an ECLI code, "
                                                         "and not the number of a paragraph, an article or a law")
    rule_8 = wide_write.WRITER_SYSTEM.split("\n8. ")[1].split("\n\nRules about the form")[0]
    assert "In a legal text the numbers of paragraphs, footnotes, pages, articles, directives, regulations and laws are yours too" in rule_8
    assert "the number of a court case is a value of rule 7 and comes only from the sheet" in rule_8


MT103 = "banking_swift_mt103"


def test_a_placed_value_stands_alone_under_its_tag_in_a_file_of_a_fixed_syntax():
    """Lead decision B16 of gate G2: the makers give a street line with its flat as "label: value", and a message format holds no such
    line. In a file of a fixed syntax the value stands alone and the line of its tag is its carrier: the sheet check takes it, and
    each copy of the whole text has its label."""
    unit = value("V8", "address_unit", "12 RUE DES LILAS, BAT C", cue=":50K:")
    assert unit.match == "placed_occurrence" and wide_write.is_placed(unit) and not wide_write.has_carrier(unit) and MT103 in wide_write.SYNTAX_FILES
    made = in_country([NAME, unit], "fr", "FR", MT103)
    assert wide_write.under_its_tag(made, unit)
    text = ":20:REF0412\n:50K:/FR7630006000011234567890189\nGINEVRA BELLANDI\n12 RUE DES LILAS, BAT C\n75011 PARIS\n:71A:SHA"
    assert ("12 RUE DES LILAS, BAT C", "STREET_ADDRESS", "address_unit") in labels(text, made)
    checked(text, made)
    line = wide_write.value_lines(made, unit)
    assert "A phrase" not in line and "nowhere else" not in line and "text: 12 RUE DES LILAS, BAT C" in line
    with pytest.raises(Rejected, match="value missing: address_unit"):
        labels(text.replace(", BAT C", ""), made)
    for wrong, document_type in ((value("V8", "address_unit", "12 RUE DES LILAS, BAT C"), MT103),  # no tag
                                 (unit, "health_referral_letter"),  # no file of a fixed syntax
                                 (value("V8", "gender_or_sex", "F", cue=":50K:"), MT103)):  # a short value: a bare "F" is no value at every place
        assert not wide_write.under_its_tag(sheet([NAME], document_type=document_type), wrong)
        with pytest.raises(ValueError, match="a placed value needs a carrier, a block or insert"):
            sheet([NAME, wrong], document_type=document_type)


def test_a_short_lookalike_of_the_sheet_hides_no_closed_value():
    """Review of wave 3: the look-alikes were searched without boundaries, so the look-alike "44" hid each hit whose value holds
    these two characters. A look-alike has its places between boundaries (lookalike_places), and one of a block only inside the block."""
    quantity = value("V8", "height_or_weight", "44", "", required=False)
    text = "Ginevra Bellandi took 44 units. Authorization: Basic dXNlcjpwYXNz44"
    with pytest.raises(Rejected, match="closed value without a label: basic_auth"):
        wide_write.check_closed_patterns(text, sheet([NAME, quantity]), [], ())
    block = value("V9", "basic_auth_encoded", "dXNlcjpwYXNz44", "")  # the encoded block of the sheet after the cue is the look-alike itself
    wide_write.check_closed_patterns(text, sheet([NAME, quantity, block]), [], ())


def test_the_prompts_name_the_health_numbers_of_wave_3():
    """Package health-ids of wave 3 added three kinds of HEALTH_ID that the words of the class did not name: a writer could invent
    one, and a reviewer had no kind to report it under."""
    for part in ("account number of a patient on a bill", "donor-register or transplant-list number", "number of a disability card or badge"):
        assert part in wide_write.CLOSED_IN_WORDS["HEALTH_ID"] and part in wide_write.WRITER_SYSTEM and part in wide_write.REVIEWER_SYSTEM
    for entity_type in ("patient_billing_account_number", "donor_or_transplant_registry_number", "disability_card_number"):
        assert taxonomy.ENTITY[entity_type].label_class == "HEALTH_ID"


# ---------- sampler-2 step: the plain cells of a block (lead item C15), a long look-alike of a block outside it ----------

def cell(text: str, string: str, column: str) -> PlainCell:
    """The cell of a plain column that holds `string`, where it stands in the text of a block for the first time after its header."""
    start = text.index(string, text.index("\n") + 1 if "\n" in text else 0)
    return PlainCell(start, start + len(string), column)


def cells_of(text: str, plain: list) -> list[tuple[str, str]]:
    return [(text[start:end], column) for start, end, column in plain]


ROWS_TEXT = "No. | Name | Status\n1 | Ginevra Bellandi | active\n2 | Bo | on hold"
ROWS = Block("B1", "table", ROWS_TEXT, [Piece(ROWS_TEXT.index("Ginevra"), ROWS_TEXT.index("Ginevra") + 16, "PERSON_NAME", "person_full_name")],
             [cell(ROWS_TEXT, "1", "No."), cell(ROWS_TEXT, "active", "Status"), cell(ROWS_TEXT, "2", "No."), cell(ROWS_TEXT, "on hold", "Status")])
ROWS_CELLS = [("1", "No."), ("active", "Status"), ("2", "No."), ("on hold", "Status")]


def test_insert_gives_the_places_of_the_plain_cells_of_a_block():
    """Lead item C15: a block says where its cells of plain columns stand (Block.plain, wide_sheets.PLAIN_COLUMNS). insert gives their
    places in the final text, as it gives the spans of the pieces: also in a block that got the indent of the line of its mark."""
    made = sheet(IN_ROWS, [ROWS], TABLE)
    text, inserted, placed, plain = wide_write.insert(f"Ward list of Leeds\n  {placeholder('B1')}\nEnd.", made)
    assert text == "Ward list of Leeds\n  No. | Name | Status\n  1 | Ginevra Bellandi | active\n  2 | Bo | on hold\nEnd."
    assert cells_of(text, plain) == ROWS_CELLS and plain == sorted(plain)
    assert [text[span.start:span.end] for span in inserted] == ["Ginevra Bellandi"]
    assert wide_write.insert("No block here.", sheet([NAME]))[3] == []


def test_the_plain_cells_of_a_block_move_with_the_block_into_the_file():
    """A block changes for the file of the writer in four ways (in_file): an XML block loses its outer element, a block of several
    lines takes the indentation unit of the file, a block of one line is spread over lines, a block of several lines goes on one line.
    The plain cells move with their characters each time, like the pieces."""
    rows = "<list>\n\t<row>\n\t\t<name>Ginevra Bellandi</name>\n\t\t<status>active</status>\n\t\t<qty>3</qty>\n\t</row>\n</list>"
    block = Block("B1", "xml", rows, [Piece(rows.index("Ginevra"), rows.index("Ginevra") + 16, "PERSON_NAME", "person_full_name")],
                  [cell(rows, "active", "Status"), cell(rows, "3", "Qty")])
    wanted = [("active", "Status"), ("3", "Qty")]
    bare = wide_write.unwrapped(block)
    assert bare.text.startswith("<row>") and [(bare.text[one.start:one.end], one.column) for one in bare.plain] == wanted
    made = sheet(IN_RECORD, [block], XML)
    text, spans, _, plain = wide_write.insert(f"<clients>\n  {placeholder('B1')}\n</clients>", made)  # the unit of the file: two spaces
    assert "\n    <status>active</status>\n" in text and cells_of(text, plain) == wanted and [text[span.start:span.end] for span in spans] == ["Ginevra Bellandi"]
    text, spans, _, plain = wide_write.insert(f"<clients>{placeholder('B1')}</clients>", made)  # a file on one line
    assert "\n" not in text and cells_of(text, plain) == wanted and [text[span.start:span.end] for span in spans] == ["Ginevra Bellandi"]
    record = '{"name": "Ginevra Bellandi", "status": "active", "qty": 3}'
    flat = Block("B1", "json", record, [Piece(10, 26, "PERSON_NAME", "person_full_name")], [cell(record, "active", "Status"), cell(record, "3", "Qty")])
    text, spans, _, plain = wide_write.insert('{\n  "head": "x",\n  "part": ' + placeholder("B1") + "\n}", sheet(IN_RECORD, [flat], JSON))  # spread over lines
    assert '\n    "status": "active",\n    "qty": 3\n  }' in text and cells_of(text, plain) == wanted and [text[span.start:span.end] for span in spans] == ["Ginevra Bellandi"]
    tabs = Block("B1", "json", '{\n\t"name": "Ginevra Bellandi",\n\t"status": "active",\n\t"qty": 3\n}', [Piece(12, 28, "PERSON_NAME", "person_full_name")], [])
    tabs.plain = [cell(tabs.text, "active", "Status"), cell(tabs.text, "3", "Qty")]
    text, spans, _, plain = wide_write.insert('{\n  "head": "x",\n  "part": ' + placeholder("B1") + "\n}", sheet(IN_RECORD, [tabs], JSON))  # tabs to two spaces
    assert "\t" not in text and cells_of(text, plain) == wanted and [text[span.start:span.end] for span in spans] == ["Ginevra Bellandi"]


def test_a_bare_number_at_the_end_of_a_json_record_keeps_its_place_when_the_record_is_spread():
    """Found with the plain cells: the end of a piece was read at the place of the character after it, and a closing brace moves to
    the next line when a record of one line is spread. A bare number before the brace then had the line break and the indent inside."""
    record = '{"name": "Ginevra Bellandi", "age": 41}'
    block = Block("B1", "json", record, [Piece(10, 26, "PERSON_NAME", "person_full_name"), Piece(36, 38, "AGE", "age_in_years")])
    assert record[36:38] == "41"
    spread = wide_write.spread(block, "  ")
    assert [spread.text[piece.start:piece.end] for piece in spread.pieces] == ["Ginevra Bellandi", "41"]


def test_generate_puts_the_plain_cells_of_a_block_into_the_places_without_a_label(models):
    """Lead item C15: meta["no_label"] holds each cell of a plain column of a block, with the English header of its column as its kind;
    policy.check_doc then says that no span stands on one. The places follow the text through the post transforms."""
    from piily import policy

    written = f"Ward list of the clinic in Leeds, bed 1 is active again.\n\n{placeholder('B1')}\n\nEnd of the list."
    models(written)
    row = wide_write.generate(None, sheet(IN_ROWS, [ROWS], TABLE), "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("accepted", None)
    text = row["text"]
    assert [(text[start:end], kind) for start, end, kind in row["meta"]["no_label"]] == [
        ("1", "cell of the column No."), ("active", "cell of the column Status"), ("2", "cell of the column No."), ("on hold", "cell of the column Status")]
    assert all(start > text.index("No. | Name") for start, _, _ in row["meta"]["no_label"])  # "1" and "active" of the first line are words of the writer
    policy.check_doc(Doc(row["id"], "wide_test", "en", text, [Span(**span) for span in row["spans"]], row["meta"]))
    body = " ".join(f"The team met in Leeds for review {number} of the plan and wrote a long note about it." for number in range(12))
    for variation in ("pdf_text_layer", "ocr_noise", "zero_width_or_homoglyph"):
        for seed in range(6):
            models(f"{body}\n\n{placeholder('B1')}\n\nEnd of the list.")
            row = wide_write.generate(None, sheet(IN_ROWS, [ROWS], TABLE, post_variations=[variation], words=200), "wide_test", seed=seed)
            assert row["status"] == "accepted", (variation, seed, row["reason"])
            policy.check_doc(Doc(row["id"], "wide_test", "en", row["text"], [Span(**span) for span in row["spans"]], row["meta"]))
            kinds = Counter(kind for _, _, kind in row["meta"]["no_label"])
            assert kinds["cell of the column No."] == 2 and kinds["cell of the column Status"] >= 2, (variation, seed, row["meta"]["no_label"])


def test_a_span_on_a_plain_cell_rejects():
    """A cell of a plain column is no personal data by design. A span on it is a wrong label (the age 41 of the sheet on the quantity
    41 of a row) or says that the cell reads as a fact about a person: the document goes, as for a look-alike of the sheet."""
    text = "Ward list\nNo. | Name | Status\n1 | Ginevra Bellandi | active"
    made = sheet(IN_ROWS, [ROWS], TABLE)
    plain = [(text.index("1 |"), text.index("1 |") + 1, "No."), (text.index("active"), text.index("active") + 6, "Status")]
    assert [(text[start:end], kind) for start, end, kind in wide_write.no_label(text, made, [], (), plain)] == [("1", "cell of the column No."), ("active", "cell of the column Status")]
    with pytest.raises(Rejected, match="span on a plain cell: HEALTH_CONDITION"):
        wide_write.no_label(text, made, [Span(text.index("active"), text.index("active") + 6, "HEALTH_CONDITION")], (), plain)
    with pytest.raises(Rejected, match="span on a plain cell: AGE"):
        wide_write.no_label(text, made, [Span(text.index("1 |"), text.index("1 |") + 1, "AGE")], (), plain)
    with pytest.raises(Rejected, match="span on a plain cell: PERSON_NAME"):  # a span that holds the cell and more
        wide_write.no_label(text, made, [Span(text.index("Ginevra"), len(text), "PERSON_NAME")], (), plain)


def test_a_lookalike_and_a_plain_cell_at_one_place_give_one_entry():
    quantity = value("V8", "height_or_weight", "44", "", block="B1", required=False)
    quantity.name = "quantity; it stands in ⟦B1⟧"
    table = "Name | Qty | Units\nGinevra Bellandi | 44 | 44"
    block = Block("B1", "table", table, [Piece(19, 35, "PERSON_NAME", "person_full_name")], [PlainCell(len(table) - 2, len(table), "Units")])
    made = sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0), quantity], [block], TABLE)
    text, _, placed, plain = wide_write.insert(f"Stock of Leeds\n{placeholder('B1')}", made)
    assert [(text[start:end], kind) for start, end, kind in wide_write.no_label(text, made, [], placed, plain)] == [("44", "quantity"), ("44", "cell of the column Units")]
    assert len({(start, end) for start, end, _ in wide_write.no_label(text, made, [], placed, plain)}) == 2


CURSOR = "eyJvZmZzZXQiOjQwLCJsaW1pdCI6MjB9"


def test_a_long_lookalike_of_a_block_counts_at_every_place():
    """Seen live at gate G3: the writer wrote the Base64 page cursor of a block a second time outside the block, and that copy had no
    place in meta["no_label"] (a look-alike of a block counted only inside a text that code put). A string of 8 characters or more is
    no chance match: it counts at every place. A short one (the quantity 44) still counts only inside the block."""
    cursor = value("V8", "generic_api_key", CURSOR, "", block="B1", required=False)
    cursor.name = "page cursor of an API response; it stands in ⟦B1⟧"
    quantity = value("V9", "height_or_weight", "44", "", block="B1", required=False)
    quantity.name = "quantity; it stands in ⟦B1⟧"
    record = f'{{"name": "Ginevra Bellandi", "qty": 44, "next": "{CURSOR}"}}'
    block = Block("B1", "json", record, [Piece(10, 26, "PERSON_NAME", "person_full_name")])
    made = sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0), cursor, quantity], [block], PROSE)
    text, _, placed, plain = wide_write.insert(f"The next page is {CURSOR}, she is 44.\n{placeholder('B1')}", made)
    assert text.count(CURSOR) == 2 and text.count("44") == 2
    places = wide_write.lookalike_places(text, made, placed)
    assert [(start, text[start:end]) for start, end, _ in places] == [(text.index(CURSOR), CURSOR), (text.rindex("44"), "44"), (text.rindex(CURSOR), CURSOR)]
    age = Span(text.index("44"), text.index("44") + 2, "AGE")
    assert [(text[start:end], kind) for start, end, kind in wide_write.no_label(text, made, [age], placed, plain)] == [
        (CURSOR, "page cursor of an API response"), ("44", "quantity"), (CURSOR, "page cursor of an API response")]
    with pytest.raises(Rejected, match="annotated span on a look-alike: API_KEY_TOKEN"):  # a span on the copy outside the block
        wide_write.check_lookalikes(text, made, [Span(text.index(CURSOR), text.index(CURSOR) + len(CURSOR), "API_KEY_TOKEN")], placed)
    seven = value("V8", "generic_api_key", "eyJvZmZ", "", block="B1", required=False)
    short = sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0), seven], [Block("B1", "json", record.replace(CURSOR, "eyJvZmZ"), block.pieces)], PROSE)
    text, _, placed, _ = wide_write.insert(f"The next page is eyJvZmZ.\n{placeholder('B1')}", short)
    assert [start for start, _, _ in wide_write.lookalike_places(text, short, placed)] == [text.rindex("eyJvZmZ")]  # 7 characters: only inside the block
    assert wide_write.LONG_LOOKALIKE == 8


REQUEST_ID = "7c4fb08b-fe73-4f88-9da5-3ffedd018222"


def test_a_long_lookalike_of_a_block_hides_no_closed_value_outside_the_block():
    """Review of the sampler-2 step: the rule of the long look-alike also freed its copy outside the block from the closed patterns. A
    page cursor of a block that the writer writes again as a credential, or a request id again as the id of a user, is an invented
    value of a closed class there (lead decision B8 of gate G2): the document goes, as before the rule. Inside the block the look-alike
    still answers the pattern, and a copy that no pattern finds keeps its place without a label."""
    cursor = value("V8", "generic_api_key", CURSOR, "", block="B1", required=False)
    cursor.name = "encoded block of ordinary data (Base64 of a page cursor or a setting, not a key); it stands in ⟦B1⟧"
    request = value("V9", "generic_api_key", REQUEST_ID, "", block="B1", required=False)
    request.name = "request id of a system (a UUID, not the id of a person); it stands in ⟦B1⟧"
    record = f'{{"name": "Ginevra Bellandi", "next": "{CURSOR}", "user_id": "{REQUEST_ID}"}}'
    block = Block("B1", "json", record, [Piece(10, 26, "PERSON_NAME", "person_full_name")])
    made = sheet([value("V1", "person_full_name", "Ginevra Bellandi", block="B1", person=0), cursor, request], [block], PROSE)
    head = f"The export of Ginevra Bellandi.\n{placeholder('B1')}\n"
    for written, reason in ((f"Then call it with 'Authorization: Basic {CURSOR}' in the header.", "basic_auth"),
                            (f"Look up user_id: {REQUEST_ID} in the admin tool.", "person_record_id")):
        text, inserted, placed, _ = wide_write.insert(head + written, made)
        with pytest.raises(Rejected, match=f"closed value without a label: {reason}"):
            wide_write.check_closed_patterns(text, made, wide_write.label(text, made, inserted), placed)
    text, inserted, placed, plain = wide_write.insert(head + f"The request {REQUEST_ID} took 40 ms.", made)
    spans = wide_write.label(text, made, inserted)
    assert [name for start, _, name in wide_write.closed_patterns.hits(text, list(spans))] == ["person_record_id"]  # the field of the block
    wide_write.check_closed_patterns(text, made, spans, placed)
    assert [text[start:end] for start, end, _ in wide_write.no_label(text, made, spans, placed, plain)] == [CURSOR, REQUEST_ID, REQUEST_ID]


def test_a_lookalike_inside_a_longer_lookalike_gives_one_entry(models):
    """The post step refuses two places without a label on the same characters (wide_post.Draft). The batch number "482 915 603" and
    the quantity "603" of one sheet gave two entries on the last three digits: the longer look-alike says what stands there."""
    batch = value("V8", "access_code_long", "482 915 603", "", required=False)
    batch.name = "batch number of 9 digits (no label)"
    quantity = value("V9", "height_or_weight", "603", "", required=False)
    quantity.name = "quantity"
    made = sheet([NAME, batch, quantity])
    text = "Ginevra Bellandi signed for batch 482 915 603 and for 603 boxes in Leeds."
    assert [(text[start:end], kind) for start, end, kind in wide_write.no_label(text, made, [], (), ())] == [
        ("482 915 603", "batch number of 9 digits"), ("603", "quantity")]
    models(text)
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert (row["status"], row["reason"]) == ("accepted", None)
    assert [text[start:end] for start, end, _ in row["meta"]["no_label"]] == ["482 915 603", "603"]


# ---------- sampler-2 step: backlog of wave 3 (rows of a printed text, the first turn of a dialogue) ----------

def test_rows_of_a_printed_text_get_the_layout_line_of_a_printed_text():
    """Review of wave 3: the rows of a court text are a short text, and their prompt said "one short message: an SMS, a note, ...; no
    heading" while the notes of the document type ask a heading row in capitals."""
    assert wide_write.wide_sheets.PRINTED_ROWS == {"legal_citation_rows"}
    prompt = wide_write.writer_prompt(sheet([NAME], document_type="legal_citation_rows"))
    layout = next(line for line in prompt.split("\n") if line.startswith("Layout: "))
    assert layout == f"Layout: {wide_write.PRINTED_ROWS_NOTE}." and "SMS" not in prompt and "no heading" not in prompt
    assert "rows cut from a printed text" in layout and "no field label" in layout and "a heading row (a title in capitals" in prompt
    message = wide_write.writer_prompt(sheet([NAME], document_type="health_appointment_reminder"))
    assert "Layout: one short message: an SMS, a note, a search query or a comment field; no heading and no field label" in message
    # item S9 of batch 5 (pilot 5: 2 of 16 pharmacy labels were dictated speech or a pick-up message): a printed card or slip of the
    # layout short_text is no message of a person either, and it gets the layout line of a printed label
    assert wide_write.wide_sheets.PRINTED_CARDS == {"payments_card_receipt", "pharmacy_dispensing_label", "logistics_shipping_label"}
    for document_type in sorted(wide_write.wide_sheets.PRINTED_CARDS):
        assert taxonomy.DOCUMENT[document_type].layout == "short_text"
        printed = wide_write.writer_prompt(sheet([NAME], document_type=document_type))
        layout = next(line for line in printed.split("\n") if line.startswith("Layout: "))
        assert layout == f"Layout: {wide_write.PRINTED_CARD_NOTE}." and "SMS" not in printed and "rows cut from a printed text" not in printed
    note = wide_write.PRINTED_CARD_NOTE
    assert "prints on a label, a slip or a receipt" in note and "no message of a person, no greeting, no speech" in note
    assert "no field label with a colon" in note and "Field name: value" not in note  # check_form_cues rejects a sheet value after its label and a colon
    assert message.split("\n")[3].startswith("Layout: one short message")  # every other short text keeps the note of a message


CHAT, DAY = "hr_chat_thread", value("V9", "date_event", "18/02/2025")


@pytest.mark.parametrize("text, document_type", [
    # backlog of wave 3, case 3: no speaker twice, a short first block and text after it: the first-block rule took the turn as a head
    ("Me: did you get it?\nDocument date: 18/02/2025\n\nSupport: yes, thanks for asking, we have it here.", CHAT),
    # case 2: two senders that speak once each before the label line; they are a person of the sheet and a role word of the language
    ("Ginevra: hi\nSupport: hello\nDocument date: 18/02/2025\nCarla: ok\nDan: fine\nCarla: bye\nDan: bye", CHAT),
    ("Ginevra Bellandi: hi\nBellandi: sorry, wrong phone\nDocument date: 18/02/2025\nCarla: ok\nDan: fine\nCarla: bye\nDan: bye", CHAT),
    ("Agent: hello\nDocument date: 18/02/2025\n\nCaller: hi\nNurse: one moment\nCaller: thanks\nNurse: bye", TRANSCRIPT),  # a role word in the first block
])
def test_a_known_speaker_that_speaks_once_starts_the_turns(text, document_type):
    made = sheet([DAY], document_type=document_type)
    assert {"Me", "Support", "Agent", "Ginevra", "Bellandi", "Ginevra Bellandi"} <= wide_write.speakers(made)
    assert wide_write.first_turn(text, wide_write.speakers(made)) == 0
    with pytest.raises(Rejected, match="form label in running text: date_event"):
        wide_write.check_form_cues(text, made)


def test_one_known_speaker_alone_and_a_head_line_that_names_a_speaker_are_no_turns():
    """A voicemail has a head that says who speaks ("Caller: ..."): one such line makes no dialogue. Case 4 of the backlog of wave 3: a
    line of the head that names a speaker of the turns below ("Interviewer: Dr. Kern") is a field of the head, when the first block of
    lines holds no label twice and no time stamp before a label (a known speaker only under a title line: see the test below)."""
    voicemail = "Voicemail\nCaller: Ginevra Bellandi\nDocument date: 18/02/2025\n\nHello, this is a message for you about the letter."
    made = sheet([NAME, DAY], document_type=TRANSCRIPT)
    assert wide_write.first_turn(voicemail, wide_write.speakers(made)) is None
    wide_write.check_form_cues(voicemail, made)
    german = in_country([value("V6", "date_event", "16.06.2022")], "de", "AT", "research_interview_transcript")
    named = INTERVIEW.replace("Datum: 16.06.2022", "Interviewer: Dr. Kern\nDatum: 16.06.2022")
    assert wide_write.first_turn(named, wide_write.speakers(german)) == named.index("Interviewer: Guten Tag")
    wide_write.check_form_cues(named, german)
    stamped = named.replace("Interviewer: Dr. Kern", "[10:02] Interviewer: Dr. Kern")  # a time stamp before the label: a turn
    assert wide_write.first_turn(stamped, wide_write.speakers(german)) == stamped.index("[10:02]")
    twice = named.replace("Interviewer: Dr. Kern", "Interviewer: Guten Tag.\nInterviewte: Hallo.\nInterviewer: Los geht es.")  # turns in the first block
    assert wide_write.first_turn(twice, wide_write.speakers(german)) == twice.index("Interviewer: Guten Tag.")
    with pytest.raises(Rejected, match="form label in running text: date_event"):
        wide_write.check_form_cues(twice, german)


CALL_HEAD = "Call transcript\nAgent: Maria Lopez\nCaller: Ginevra Bellandi\nDocument date: 18/02/2025\n\n"


@pytest.mark.parametrize("text, turn", [
    # the head names the roles, the turns use the names: a person of the sheet and another
    (CALL_HEAD + "Maria: Hello, how can I help you today?\nGinevra: Hi, I have a question about my letter.\nMaria: Sure, go ahead.\nGinevra: Thanks a lot.", "Maria: Hello"),
    # the head names the roles, the turns use the same role words (rejected before the sampler-2 step too)
    (CALL_HEAD + "Agent: Hello, how can I help you today?\nCaller: Hi, I have a question about my letter.\nAgent: Sure, go ahead.\nCaller: Thanks a lot.", "Agent: Hello"),
    # a voicemail with two role lines in its head: no turn at all
    ("Voicemail\nCaller: Ginevra Bellandi\nAgent: Tom Reed\nDocument date: 18/02/2025\n\nHello, this is a message for you about the letter.", None),
    # a head line that names a person of the sheet, then turns of other speakers
    ("Interview notes\nGinevra Bellandi: the patient\nDocument date: 18/02/2025\n\nDoctor: How are you?\nPatient: Fine.\nDoctor: Good.\nPatient: Thanks.", "Doctor: How"),
])
def test_a_head_under_a_title_line_may_name_the_speakers_that_the_sheet_knows(text, turn):
    """Review of the sampler-2 step: a known speaker label (a role word of the language, a name of a person of the sheet) made a turn
    also in the head of a transcript, so "Agent: Maria Lopez" over "Document date: ..." rejected the document (3 of 10 probe texts
    that passed before; old documents hold such heads: "Cliente: [NOME]", "Operatore: [MASKED]", "Caller: Sukhpreet"). A first block
    that starts with a line without a label (a title) is the head also with such lines. A first block that starts with a known
    speaker is a turn, as before (test_a_known_speaker_that_speaks_once_starts_the_turns)."""
    made = sheet([NAME, DAY], document_type=TRANSCRIPT)
    assert wide_write.first_turn(text, wide_write.speakers(made)) == (None if turn is None else text.index(turn))
    wide_write.check_form_cues(text, made)
    stamped = text.replace("Agent: Maria Lopez", "[10:02] Agent: Maria Lopez").replace("Ginevra Bellandi: the patient", "[10:02] Ginevra Bellandi: the patient")
    if stamped != text:  # a time stamp before the label of a line of the first block: the turns start there
        assert wide_write.first_turn(stamped, wide_write.speakers(made)) == stamped.index("[10:02]")
        with pytest.raises(Rejected, match="form label in running text: date_event"):
            wide_write.check_form_cues(stamped, made)


# ---------- batch 5 after pilot 5: the token limit of the writer (item S5) ----------

def test_the_token_limit_of_the_write_call_holds_a_long_answer_and_stays_under_the_limit_of_a_call_without_streaming():
    """Item S5 of batch 5 (pilot 5: 6 writer answers cut at the limit max(8000, 10 x words), all by Haiku, 4 of them on 13 case-law
    sheets; the limit holds the thinking of the model). The limit is max(16000, 16 x words) for every sheet length of the plan, and
    21,333 at most: above it the SDK refuses a call without streaming."""
    lengths = sorted({length for lengths, _ in wide_write.wide_sheets.WORDS.values() for length in lengths})
    assert lengths[0] == 4 and lengths[-1] == 1200
    limits = {}
    for words in [*lengths, 1333, 1334, 5000]:  # a sheet with many written values asks for more words than the lengths of the plan
        client = FakeClient("end_turn", [ANSWER])
        row = wide_write.generate(client, sheet([NAME], words=words), "wide_test", seed=3)
        assert row["status"] == "rejected" and client.request["model"] == "claude-haiku-5-5"  # the one call is the write call
        limits[words] = client.request["max_tokens"]
    assert all(limits[words] == max(16000, 16 * words) for words in lengths) and all(16000 <= limit <= 21333 for limit in limits.values())
    assert (limits[4], limits[800], limits[1200], limits[1333], limits[1334], limits[5000]) == (16000, 16000, 19200, 21328, 21333, 21333)


# ---------- final step after pilot 5b: the form of payment of a PNR (item 5), the title in the heading of a case-law text (item 6), a case
# name of the sheet is no thing (item 2), the token limit of the reviewers and the unusable answers of the annotator on the row (item 3) ----------

PNR, CARD_DIGITS, EXPIRY = "travel_pnr_dump", "4138074276006808", "0929"
PNR_HEAD = "RP/LONU12345/LONU12345 AA/SU 14MAR26/0912Z K7XQ2M\n1 BA 117 Y 20MAR 5 LHRJFK HK1 0825 1105\n"
FOP_TEXT = f"CCVI{CARD_DIGITS}/{EXPIRY}"
CARD_SPAN, EXPIRY_SPAN = (CARD_DIGITS, "PAYMENT_CARD", "payment_card_number"), (EXPIRY, "CARD_EXPIRY", "card_expiry_date")
AFTER_FOP = "text after the last span of a FOP line"


def fop_card() -> SheetValue:
    """The form of payment of a PNR sheet as the makers and the sheet builder give it (item 5): one placed value "CC<scheme><number>/<MMYY>"
    under the cue FOP, with the card number and the expiry as its two pieces."""
    pieces = [Piece(4, 20, "PAYMENT_CARD", "payment_card_number"), Piece(21, 25, "CARD_EXPIRY", "card_expiry_date")]
    return SheetValue("V8", "payment_card_number", "payment card number", FOP_TEXT, pieces, "placed_occurrence", "form of payment of a reservation", cue="FOP")


def test_both_pieces_of_the_form_of_payment_of_a_pnr_are_labelled_in_every_whole_copy_and_nowhere_else():
    """Item 5 of the final step (pilot 5b: 6 of 38 FOP lines had a glued tail, 4 of them an empty expiry stub). The sheet gives the whole
    form of payment; each whole copy holds the PAYMENT_CARD span and the CARD_EXPIRY span, and the line of the form of payment ends after
    them (check_fop_lines). The value is placed: the card digits or the four expiry digits at another place reject the document, and a
    form of payment in another shape is no copy."""
    made = sheet([fop_card()], document_type=PNR)
    text = PNR_HEAD + f"5 FOP {FOP_TEXT}\n6 RMK PAID WITH {FOP_TEXT} BY PHONE\n"
    found = wide_write.label(text, made, {})
    assert [(text[span.start:span.end], span.label, kind) for span, kind in found.items()] == [CARD_SPAN, EXPIRY_SPAN] * 2
    assert [span.start for span in found] == [text.index(CARD_DIGITS), text.index(EXPIRY, text.index(CARD_DIGITS)), text.rindex(CARD_DIGITS), text.rindex(EXPIRY)]
    wide_write.check_labels(text, made, found, ())
    wide_write.check_fop_lines(text, made, found)
    assert f'A phrase: copy it whole, and write "{CARD_DIGITS}"; "{EXPIRY}" nowhere else.' in wide_write.value_lines(made, made.values[0])
    for line in (f"RMK CARD {CARD_DIGITS} CHECKED", f"2 BA 118 Y 27MAR 5 JFKLHR HK1 {EXPIRY} 2105"):  # the number alone; a flight time equal to the expiry
        other = PNR_HEAD + f"FOP {FOP_TEXT}\n{line}\n"
        spans = wide_write.label(other, made, {})
        assert [(other[span.start:span.end], span.label, kind) for span, kind in spans.items()] == [CARD_SPAN, EXPIRY_SPAN]
        with pytest.raises(Rejected, match="placed value outside its carrier: payment_card_number"):
            wide_write.check_labels(other, made, spans, ())
    for line in (f"FOP CCVI{CARD_DIGITS}", f"FOP CC VI {CARD_DIGITS}", f"FOP CC{CARD_DIGITS}/{EXPIRY}", f"FOP CCVI{CARD_DIGITS} EXP {EXPIRY}", f"FOP CCVI{CARD_DIGITS}/{EXPIRY}28"):
        with pytest.raises(Rejected, match="value missing: payment_card_number"):
            wide_write.label(PNR_HEAD + line + "\n", made, {})


@pytest.mark.parametrize("tail", ["/N123", "/EXP", "/EXP-", "*D1128", " EXP 1128", " EUR 412.60", "\tOK", " /"])
def test_text_after_the_last_span_of_a_fop_line_of_a_pnr_rejects(tail, models):
    """Item 5 of the final step: the ONE check of the line of the form of payment. Pilot 5b: tails "/EXP", "/EXP-", "/EXP0829", "/1229"
    glued behind the card number; the lead check of 18:40 UTC: an expiry after a space passed without a span. Whatever follows the last
    span of a FOP line is a field that no label covers: the document is rejected, by check_fop_lines and by generate()."""
    made = sheet([fop_card()], document_type=PNR, words=4)
    text = PNR_HEAD + f"5 FOP {FOP_TEXT}{tail}\n6 TK OK14MAR/LONU12345\n"
    found = wide_write.label(text, made, {})
    assert [(text[span.start:span.end], span.label, kind) for span, kind in found.items()] == [CARD_SPAN, EXPIRY_SPAN]
    wide_write.check_labels(text, made, found, ())
    with pytest.raises(Rejected, match=AFTER_FOP):
        wide_write.check_fop_lines(text, made, found)
    models(text)
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert (row["status"], row["reason"], row["reviews"]) == ("rejected", AFTER_FOP, [])  # before the reviewers and the annotator
    clean = text.replace(tail, "")
    wide_write.check_fop_lines(clean, made, wide_write.label(clean, made, {}))


def test_the_check_of_the_fop_line_holds_for_every_span_and_only_on_a_fop_line_of_a_pnr():
    """Item 5 of the final step: the line of the form of payment of a PNR sheet goes from FOP between boundaries to the end of its line,
    and it is checked when a span stands in it. Its end may be white space. Not checked: a line without a span after FOP (FOP CASH; a
    remark with a span before the word FOP: "6 RMK FA-2025-00257 FOP/CC" of wide_pilot5-fr-004431), a line that is no FOP line and a
    sheet that is no PNR. The check holds for the span of every value: a card number that the sheet gives alone (a sheet of before the
    step) with an expiry after a space is rejected too."""
    made = sheet([fop_card()], document_type=PNR)
    passing = [f"FOP {FOP_TEXT}", f"5.FOP {FOP_TEXT}  \r", f" 6  FOP {FOP_TEXT}\t", f"FOP CASH\n7 RMK {FOP_TEXT} CHARGED", f"NOFOP {FOP_TEXT} CHARGED",
               f"FOPS {FOP_TEXT} CHARGED", f"fop {FOP_TEXT} charged", f"6 RMK {FOP_TEXT} FOP/CC", f"6 RMK {FOP_TEXT} FOP CASH"]
    for line in passing:
        for text in (PNR_HEAD + line + "\n8 TK OK14MAR", PNR_HEAD + line):  # also as the last line of the text
            wide_write.check_fop_lines(text, made, wide_write.label(text, made, {}))
    prose = "Booking note. FOP " + FOP_TEXT + " was charged on 14 March."
    wide_write.check_fop_lines(prose, sheet([fop_card()]), wide_write.label(prose, sheet([fop_card()]), {}))
    bare = sheet([value("V8", "payment_card_number", CARD_DIGITS, cue="FOP")], document_type=PNR)
    for line, rejected in ((f"FOP CC {CARD_DIGITS}", False), (f"FOP CC {CARD_DIGITS} EXP 1128", True), (f"FOP VI {CARD_DIGITS}/1128", True)):
        text = PNR_HEAD + line + "\n"
        found = wide_write.label(text, bare, {})
        assert len(found) == 1
        if rejected:
            with pytest.raises(Rejected, match=AFTER_FOP):
                wide_write.check_fop_lines(text, bare, found)
        else:
            wide_write.check_fop_lines(text, bare, found)


@pytest.mark.parametrize("tail", ["/CVV 123 K7XQ2M", " EXP 1128 K7XQ2M", " K7XQ2M", "/K7XQ2M"])
def test_a_value_of_the_sheet_later_on_a_fop_line_does_not_hide_a_tail_after_the_form_of_payment(tail):
    """Item 5 of the final step, fix round 1 (reviewer: "FOP CCVI4229144221790978/1225/CVV 123 6NYSYV" passed on 72 of 72 PNR sheets,
    because the booking reference was the last span of the line). The check measures from the end of the form of payment: the last
    PAYMENT_CARD or CARD_EXPIRY span of the FOP line. The writer is told that the line ends there, so a value of the sheet after it
    rejects too. A value before the form of payment does not. A FOP line without a span of the form of payment is checked from its
    last span, as before."""
    reference = value("V9", "flight_booking_reference", "K7XQ2M")
    made = sheet([fop_card(), reference], document_type=PNR)
    text = PNR_HEAD + f"5 FOP {FOP_TEXT}{tail}\n6 TK OK14MAR/LONU12345\n"
    found = wide_write.label(text, made, {})
    assert [text[span.start:span.end] for span in found] == ["K7XQ2M", CARD_DIGITS, EXPIRY, "K7XQ2M"]  # the last span of the line is the reference
    wide_write.check_labels(text, made, found, ())
    with pytest.raises(Rejected, match=AFTER_FOP):
        wide_write.check_fop_lines(text, made, found)
    before = PNR_HEAD + f"5 FOP K7XQ2M {FOP_TEXT}\n"
    wide_write.check_fop_lines(before, made, wide_write.label(before, made, {}))
    other = PNR_HEAD + f"5 FOP {FOP_TEXT}\n6 FOP CASH K7XQ2M PAID\n"
    with pytest.raises(Rejected, match=AFTER_FOP):
        wide_write.check_fop_lines(other, made, wide_write.label(other, made, {}))


@pytest.mark.parametrize("between", ["/CVV 123 ", "/N123456 FOP ", " FOP ", " ", "/"])
def test_a_second_copy_of_the_form_of_payment_on_a_fop_line_does_not_hide_what_follows_the_first(between):
    """Item 5 of the final step, fix round 2 (reviewer: "FOP <value>/CVV 123 <value>" and "FOP <value>/N123456 FOP <value>" passed on
    60 of 60 new PNR sheets, because the check read only the text after the last span of the line). The check reads the text after
    every expiry of a FOP line, up to the next span of a form of payment or the end of the line. The writer is told that the line ends
    after the form of payment, so a second copy on the same line rejects too, also without a tail between the copies. Two copies on
    two FOP lines pass, and so does a second copy on a line that is no FOP line."""
    made = sheet([fop_card()], document_type=PNR)
    text = PNR_HEAD + f"5 FOP {FOP_TEXT}{between}{FOP_TEXT}\n6 TK OK14MAR/LONU12345\n"
    found = wide_write.label(text, made, {})
    assert [(text[span.start:span.end], span.label, kind) for span, kind in found.items()] == [CARD_SPAN, EXPIRY_SPAN] * 2
    wide_write.check_labels(text, made, found, ())
    with pytest.raises(Rejected, match=AFTER_FOP):
        wide_write.check_fop_lines(text, made, found)
    for lines in (f"5 FOP {FOP_TEXT}\n6 FOP {FOP_TEXT}\n", f"5 FOP {FOP_TEXT}\n6 RMK {FOP_TEXT}{between}{FOP_TEXT}\n"):
        wide_write.check_fop_lines(PNR_HEAD + lines, made, wide_write.label(PNR_HEAD + lines, made, {}))


def test_a_card_number_glued_to_the_card_code_of_a_fop_line_is_no_copy_of_a_number_that_the_sheet_gives_alone():
    """Item 5 of the final step takes the rule of item S3 of batch 5 out (card_code_forms: a card number that the sheet gives alone was
    found right after "FOP CC" and "FOP CCVI", where it ended its group). The sheet now gives the whole form of payment, so a number
    is found between boundaries only, as on every other sheet. The four tests of item S3 went with the rule."""
    assert wide_write.SYNTAX_FILES[PNR] == wide_write.PNR_SYNTAX == "PNR" and wide_write.FOP_CUE == "FOP"
    bare = sheet([value("V8", "payment_card_number", CARD_DIGITS, cue="FOP")], document_type=PNR)
    for line in (f"FOP CC{CARD_DIGITS}", f"FOP CCVI{CARD_DIGITS}", f"5 FOP CCCA{CARD_DIGITS} EUR 412.60"):
        with pytest.raises(Rejected, match="value missing: payment_card_number"):
            wide_write.label(PNR_HEAD + line + "\n", bare, {})
    text = PNR_HEAD + f"FOP CC {CARD_DIGITS}\n"
    assert [text[span.start:span.end] for span in wide_write.label(text, bare, {})] == [CARD_DIGITS]


CASE_LAW = "legal_case_law_opinion"
TITLE_SPAN = ("ADVOCATE GENERAL", "OCCUPATION", "occupation_or_job_title")


def heading(title: str, surname: str, noun: str | None = None, pieces: int = 2) -> SheetValue:
    """The heading name of a case-law sheet (wide_sheets._heading_name): the title in capitals and the surname. After item 6 of the final
    step its pieces are the title noun (OCCUPATION) and the surname; `pieces=1` gives the value of before the step, the surname alone.
    `noun`: the title without its form of address ("AVOCAT GÉNÉRAL" of "AVOCAT GÉNÉRAL M.")."""
    text = f"{title} {surname}"
    name = Piece(len(text) - len(surname), len(text), "PERSON_NAME", "person_family_name")
    job = Piece(0, len(title if noun is None else noun), "OCCUPATION", "occupation_or_job_title")
    return SheetValue("V8", "person_family_name", "family name", text, [job, name][2 - pieces:], "every_occurrence", "upper case", person=0)


def test_the_title_of_a_case_law_heading_is_labelled_only_inside_a_whole_copy_of_the_heading():
    """Item 6 of the final step (this replaces decision D40 J5 for headings; pilot 5b: "Advocate General" before a name had an OCCUPATION
    span in 9 of 27 places, and the sheet writes the title itself in 28 of 31 documents). The title has its span in each whole copy of the
    heading. The title alone, and the heading in another form, get no span from the sheet (the annotator pass reads them). The surname
    keeps its span at every place, in its written forms."""
    made = sheet([heading("ADVOCATE GENERAL", "BELLANDI")], document_type=CASE_LAW)
    text = ("OPINION OF ADVOCATE GENERAL BELLANDI\ndelivered on 14 March 2026\n\nAs Advocate General Bellandi noted, the ADVOCATE GENERAL of a case "
            "is heard first. BELLANDI agreed, and ADVOCATE GENERAL BELLANDI wrote it down.")
    found = wide_write.label(text, made, {})
    name = ("BELLANDI", "PERSON_NAME", "person_family_name")
    assert [(text[span.start:span.end], span.label, kind) for span, kind in found.items()] == [
        TITLE_SPAN, name, ("Bellandi", "PERSON_NAME", "person_family_name"), name, TITLE_SPAN, name]
    titles = [span.start for span in found if span.label == "OCCUPATION"]
    assert titles == [text.index("ADVOCATE GENERAL BELLANDI"), text.rindex("ADVOCATE GENERAL BELLANDI")]
    wide_write.check_labels(text, made, found, ())
    alone = "The ADVOCATE GENERAL spoke first. Then BELLANDI answered."
    with pytest.raises(Rejected, match="value missing: person_family_name"):  # the title and the surname apart are no copy of the heading
        wide_write.label(alone, made, {})


def test_the_title_of_a_case_law_heading_leaves_the_rules_of_its_surname_as_they_were():
    """Item 6 of the final step: the title piece changes nothing for the surname. A short surname is still matched as placed (its span
    stands only in the heading, "write it nowhere else"), the heading still has a carrier, the heading is no name with which the writer
    may name the person, and the writer gets the same lines as for the value of before the step."""
    for surname, placed in (("BELLANDI", False), ("BELL", True)):
        new, old = heading("ADVOCATE GENERAL", surname), heading("ADVOCATE GENERAL", surname, pieces=1)
        made, before = sheet([new], document_type=CASE_LAW), sheet([old], document_type=CASE_LAW)
        assert (wide_write.is_placed(new), wide_write.has_carrier(new)) == (wide_write.is_placed(old), wide_write.has_carrier(old)) == (placed, True)
        assert wide_write.value_lines(made, new) == wide_write.value_lines(before, old) and wide_write.writer_prompt(made) == wide_write.writer_prompt(before)
        assert wide_write.person_names(made, 0) == wide_write.person_names(before, 0) == []
    made = sheet([heading("ADVOCATE GENERAL", "BELL")], document_type=CASE_LAW)
    assert 'A phrase: copy it whole, and write "BELL" nowhere else.' in wide_write.value_lines(made, made.values[0])
    text = "OPINION OF ADVOCATE GENERAL BELL\n\nThe Court heard Bell and the Advocate General."
    found = wide_write.label(text, made, {})
    assert [(span.start, text[span.start:span.end], span.label) for span in found] == [(11, "ADVOCATE GENERAL", "OCCUPATION"), (28, "BELL", "PERSON_NAME")]


def test_the_title_of_a_case_law_heading_in_german_and_in_french():
    """Item 6 of the final step: the German genitive word as written is the span, also in a copy with a genitive "s" after the surname
    (copies); in a French heading the form of address between the title and the surname stays outside both spans."""
    made = sheet([heading("GENERALANWALTS", "KAISER")], document_type=CASE_LAW)
    made.lang, made.country = "de", "DE"
    text = ("SCHLUSSANTRÄGE DES GENERALANWALTS KAISER\nvom 14. März 2026\n\nNach GENERALANWALTS KAISERs Auffassung trägt Generalanwalt Kaiser die "
            "Gründe vor. DIE ROLLE DES GENERALANWALTS IST BEKANNT.")
    found = [(text[span.start:span.end], span.label) for span in wide_write.label(text, made, {})]
    assert found == [("GENERALANWALTS", "OCCUPATION"), ("KAISER", "PERSON_NAME")] * 2 + [("Kaiser", "PERSON_NAME")]
    french = in_country([heading("AVOCAT GÉNÉRAL M.", "VINCENT", noun="AVOCAT GÉNÉRAL")], "fr", "FR", CASE_LAW)
    text = "CONCLUSIONS DE L'AVOCAT GÉNÉRAL M. VINCENT\nprésentées le 14 mars 2026\n\nL'avocat général M. Vincent rappelle l'arrêt. L'AVOCAT GÉNÉRAL CONCLUT."
    found = [(text[span.start:span.end], span.label) for span in wide_write.label(text, french, {})]
    assert found == [("AVOCAT GÉNÉRAL", "OCCUPATION"), ("VINCENT", "PERSON_NAME"), ("Vincent", "PERSON_NAME")]


CITATION_TEXT = "Urteil vom 7. September 2003, Waldviertler Backwaren und Jurić (C-437/01, EU:C:2003:635, Rn. 36)"
CASE_NAME = "Waldviertler Backwaren und Jurić"


def citation() -> SheetValue:
    """A citation of a court decision as the sheet builder gives it (wide_pilot5b-de-004451): the date, the two parties and the case number
    are its pieces."""
    parts = [("7. September 2003", "DATE", "date_event"), ("Waldviertler Backwaren", "ORGANIZATION", "company_name"),
             ("Jurić", "PERSON_NAME", "person_family_name"), ("C-437/01", "CASE_NUMBER", "case_citation")]
    pieces = [Piece(CITATION_TEXT.index(part), CITATION_TEXT.index(part) + len(part), label_class, kind) for part, label_class, kind in parts]
    return SheetValue("V8", "case_citation", "citation of a court decision", CITATION_TEXT, pieces, "every_occurrence", "test")


THINGS_OF_A_CASE_LAW_TEXT = [
    (CASE_NAME, False),  # the 6 false rejects of pilot 5b: the short name of a case of the sheet, each party with its span
    ("Backwaren und Jurić (C-437/01", False),  # another part of the citation, inside a whole copy
    ("Bäckerei Jurić", True),  # the name of the party inside the name of another thing
    ("Rechtssache " + CASE_NAME, True),  # more than the sheet gives
    ("Bellandi Lane", True),  # a part of an address of the sheet, but the address has no name piece there: the span of the surname is wrong
    ("boulevard Bellandi", True),  # a true reject of pilot 5b: "boulevard Saint-Laurent"
]


def test_a_case_name_of_the_sheet_is_no_thing_and_a_street_with_a_labelled_surname_still_is(models):
    """Item 2 of the final step (pilot 5b: 6 of 6 "name of a person inside the name of a thing" rejects on case-law sheets were false,
    2 of 2 on other sheets true; case-law accept 24 of 41). A reported thing that is a part of the text of a sheet value with several
    pieces, with each labelled name inside it on a name piece of that value, is a name that the sheet made: not confirmed. Confirmed as
    before: a thing that is no part of such a value, and a street with the span of a surname inside, also when the street is a part of an
    address of the sheet with several pieces."""
    family = value("V9", "person_family_name", "Bellandi", person=0)
    address_text = "14 Bellandi Lane (customer no. 14999622)"
    address = SheetValue("V10", "street_address_line", "address", address_text, match="every_occurrence", format="test", pieces=[
        Piece(0, 16, "STREET_ADDRESS", "street_address_line"), Piece(31, 39, "CUSTOMER_ID", "customer_number")])
    written = (f"Der Gerichtshof verweist auf das {CITATION_TEXT}. In {CASE_NAME} ging es um Leeds. Die Bäckerei Jurić war nicht Partei, die "
               f"Rechtssache {CASE_NAME} ist erledigt. Frau Bellandi wohnt in 14 Bellandi Lane (customer no. 14999622); der Laden in der "
               "Bellandi Lane ist zu, der am boulevard Bellandi auch.")
    made = sheet([citation(), family, address], document_type=CASE_LAW)
    for thing, confirmed in THINGS_OF_A_CASE_LAW_TEXT:
        models(written, things=[thing])
        row = wide_write.generate(None, made, "wide_test", seed=3)
        decision, reason = ("name inside a thing", "name of a person inside the name of a thing") if confirmed else ("no labelled name inside", None)
        assert (row["reviews"][0]["name_in_thing"], row["reason"]) == ([{"text": thing, "decision": decision}], reason), thing


def test_a_reviewer_call_has_a_limit_of_6000_tokens(monkeypatch):
    """Item 3 of the final step (pilot 5b: 1 of 2,433 reviewer answers was cut at the limit of 3,000 tokens and cost a reject; 2 used more
    than 2,000)."""
    limits = []

    def call(client, model, system, prompt, schema, max_tokens):
        limits.append((schema is wide_write.REVIEW_SCHEMA, max_tokens))
        answer = {"text": WRITTEN} if schema is wide_write.TEXT_SCHEMA else {"unlabelled": [], "name_in_thing": []}
        return answer, {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 10}

    monkeypatch.setattr(wide_write, "call", call)
    monkeypatch.setattr(wide_write.wide_annotate, "annotate", annotate_town)
    assert wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)["status"] == "accepted"
    assert wide_write.REVIEW_TOKENS == 6000 and limits == [(False, 16000)] + [(True, 6000)] * len(wide_write.REVIEWERS)


UNUSABLE = [{"step": "find", "stop_reason": "max_tokens", "problems": []},
            {"step": "review", "stop_reason": "end_turn", "problems": ["annotation not placed: AGE quote '24'"]}]


def test_the_row_logs_every_unusable_answer_of_the_annotator(models, monkeypatch):
    """Item 3 of the final step (pilot 5b: 20 of 1,184 generation passes needed a second find answer, and the kind of the first answers
    was not logged). The row holds the entries that the annotator package returns, in call order: for an accepted document (the second
    answer of a step was usable), for a document that the annotator rejects (two unusable answers of one step), and an empty list for a
    document without such an answer or without an annotator call."""
    made = sheet([NAME, NUMBER, ORDER])
    models(WRITTEN)
    assert wide_write.generate(None, made, "wide_test", seed=3)["annotator_unusable"] == []

    def second_answer(client, made, text, spans):
        found = annotate_town(client, made, text, spans)
        return wide_annotate.Annotated(found.types, found.dropped, found.usage, unusable=(UNUSABLE[0],))

    monkeypatch.setattr(wide_write.wide_annotate, "annotate", second_answer)
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert (row["status"], row["annotator_unusable"]) == ("accepted", UNUSABLE[:1])

    def not_placed(client, made, text, spans):
        raise wide_annotate.NotPlaced("annotation not placed: AGE quote '24'", {"input_tokens": 900, "output_tokens": 80, "calls": 2}, unusable=tuple(UNUSABLE))

    monkeypatch.setattr(wide_write.wide_annotate, "annotate", not_placed)
    row = wide_write.generate(None, made, "wide_test", seed=3)
    assert (row["status"], row["reason"], row["annotator_unusable"]) == ("rejected", "annotation not placed: AGE quote '24'", UNUSABLE)
    assert json.loads(json.dumps(row))["annotator_unusable"] == UNUSABLE  # the row is a line of generated.jsonl
    models(WRITTEN + " Call Marta.", [{"text": "Marta", "class": "PERSON_NAME"}])  # rejected by a reviewer: no annotator call
    assert wide_write.generate(None, made, "wide_test", seed=3)["annotator_unusable"] == []
