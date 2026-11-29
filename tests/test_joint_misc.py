"""Joint tests of package misc (build round 5, wave 3). They need files of other packages of the wave: the sheet builder (wide_sheets.py,
package legal-dates), the tag tables of makers/registry_finance.py (legal-dates) and the label step of wide_write.py (package writer).
They may be red in the wave; the lead runs them at gate G3."""

import random
import re
from collections import Counter

import pytest
from test_taxonomy import luhn

from piily.synth import makers, taxonomy, train_sheets, wide_sheets, wide_write
from piily.synth.makers import common, contact, registry_finance

makers.load_all()
LANGUAGE = {country: lang for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
POOLS = train_sheets.load_pools()
DATE_CLASSES = ("DATE", "DATE_OF_BIRTH", "TIMESTAMP")
COUNTRIES = ("US", "FR", "ES", "DE", "IT", "BR")
SEEDS = range(8)


def sheet_of(document_id: str, country: str, seed: int):
    """One sheet of a document type, built as tests/test_wide_sheets.py builds a draft."""
    document = taxonomy.DOCUMENT[document_id]
    ages = wide_sheets._age_options(random.Random(seed), document)[0]
    draft = wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of(LANGUAGE[country], 100, {}), country, document, "named", POOLS[country], ages)
    draft.fill()
    return draft.sheet(f"joint_misc-{document_id}-{country}-{seed}", frozenset())


def dates_of(sheet) -> list:
    return [value for value in sheet.values if value.pieces and value.pieces[0].label_class in DATE_CLASSES]


@pytest.mark.parametrize("country", COUNTRIES)
def test_the_sheet_of_an_edifact_order_shows_its_date_as_the_segment_writes_it(country):
    """Lead item C2: the date stands under DTM+137 as eight digits with the format code 102 behind them; the labelled piece is the date."""
    seen = 0
    for seed in SEEDS:
        sheet = sheet_of("company_edi_order_message", country, seed)
        wide_write.check_sheet(sheet)
        for value in dates_of(sheet):
            piece = value.pieces[0]
            assert value.cue == "DTM+137" and re.fullmatch(r"20\d{6}:102", value.text) and value.text[piece.start:piece.end] == value.text[:8], (sheet.id, value)
            assert len(value.pieces) == 1 and piece.label_class == "DATE" and value.match == "every_occurrence"
            seen += 1
    assert seen >= len(SEEDS) // 2  # MUST_HOLD of the document type holds date_event


@pytest.mark.parametrize("country", COUNTRIES)
def test_the_sheet_of_a_passenger_list_message_shows_six_digits_under_its_dtm_tags(country):
    """Lead item C2: birth (DTM+329), expiry (DTM+36) and issue (DTM+182) are six digits; no date of the sheet stands under DTM+189."""
    cues = Counter()
    for seed in SEEDS:
        sheet = sheet_of("travel_paxlst_message", country, seed)
        wide_write.check_sheet(sheet)
        for value in dates_of(sheet):
            assert value.cue in ("DTM+329", "DTM+36", "DTM+182") and re.fullmatch(r"\d{6}", value.text), (sheet.id, value)
            cues[value.cue] += 1
    assert cues["DTM+329"] >= len(SEEDS) // 2 and cues["DTM+36"] + cues["DTM+182"] >= len(SEEDS) // 2, cues


@pytest.mark.parametrize("country", COUNTRIES)
def test_the_sheet_of_a_reservation_dump_shows_the_flight_day_without_a_tag(country):
    """Lead item C2: the day of a flight has the form of its segment line (24NOV) and no cue; the birth date keeps the DOCS form."""
    forms = Counter()
    for seed in SEEDS:
        sheet = sheet_of("travel_pnr_dump", country, seed)
        wide_write.check_sheet(sheet)
        for value in dates_of(sheet):
            if value.entity_type == "date_event":
                assert value.cue == "" and re.fullmatch(r"\d{2}[A-Z]{3}", value.text), (sheet.id, value)
            else:
                assert value.entity_type == "date_of_birth_compact" and re.fullmatch(r"\d{2}[A-Z]{3}\d{2}", value.text), (sheet.id, value)
            forms[value.entity_type] += 1
    assert forms["date_event"] >= 1, forms


def test_the_label_step_finds_the_date_of_an_edifact_segment_and_wants_its_format_code():
    """The writer copies the text of the sheet ("20261124:102") behind the tag: the label is on the eight digits. A segment without the
    format code does not hold the text of the sheet, so the document is rejected."""
    sheet = next(sheet for seed in range(40) for sheet in [sheet_of("company_edi_order_message", "FR", seed)] if dates_of(sheet))
    date = dates_of(sheet)[0]
    day = date.text[:8]
    lines = [f"{value.cue}:{value.text}'" if value.cue else value.text for value in sheet.values if not value.insert and value.block is None]
    text = "UNH+1+ORDERS:D:96A:UN'\n" + "\n".join(lines) + "\nUNT+9+1'"
    spans = {span: entity_type for span, entity_type in wide_write.label(text, sheet, {}).items() if entity_type == date.entity_type}
    assert [text[span.start:span.end] for span in spans] == [day] and f"DTM+137:{day}:102'" in text
    with pytest.raises(wide_write.Rejected):
        wide_write.label(text.replace(f"{day}:102", day), sheet, {})


def test_the_tags_of_the_file_tables_fit_the_forms_of_the_dates():
    """registry_finance.FILE_TAGS reads the start of the format of an issue date; the forms of package misc keep it."""
    made = makers.Made("210612", 0, 6, contact.PAXLST_ISSUE, "Issued")
    assert registry_finance.file_tag("travel_paxlst_message", "date_of_issue_or_expiry", made) == "DTM+182"
    made = makers.Made("310611", 0, 6, contact.PAXLST_EXPIRY, "Expires")
    assert registry_finance.file_tag("travel_paxlst_message", "date_of_issue_or_expiry", made) == "DTM+36"
    assert set(contact.MESSAGE_DATES) <= set(registry_finance.SYNTAX_FILES)


# ---------- build round 5, package misc-2 (after gate G3) ----------

def test_the_pin_of_an_italian_prescription_has_its_labels_after_the_label_step():
    """Package misc-2 put the Italian format of eprescription_access_code (PIN-NRBE, four digits) into the taxonomy and into makers/tech.py.
    The maker serves Italy since the pool holds the Italian field labels of the type (label step of build round 5, rule C11). On a sheet the
    value is the code alone or "label: code" (a field outside a block): its one piece is the code of four digits, a PIN_OR_CODE."""
    assert makers.serves("eprescription_access_code", "IT", "it")
    assert len(common.field_labels("eprescription_access_code", "it", "IT")) >= 2
    codes = [value for seed in SEEDS for value in sheet_of("pharmacy_home_delivery_order", "IT", seed).values if value.entity_type == "eprescription_access_code"]
    assert len(codes) >= 3, codes
    for value in codes:
        (piece,) = value.pieces
        assert re.fullmatch(r"\d{4}", value.text[piece.start:piece.end]) and piece.label_class == "PIN_OR_CODE", value
        assert not 1900 <= int(value.text[piece.start:piece.end]) <= 2099, value


@pytest.mark.parametrize("document", ["health_hl7_message", "marketing_vcard"])
def test_the_province_code_of_an_italian_address_is_a_region_code_on_the_sheet_and_in_the_labelled_text(document):
    """Item S12 of batch 5 (in place of lead decision 12 of gate G3), on the sheet (wide_sheets.py) and in the label step (wide_write.py):
    the code of the province in the region slot of a structured address of an Italian sheet is a piece of the code type with the class
    REGION_OR_COUNTRY (the slot decides the class of a letter code), no piece of the address is a district_or_county, the sheet passes
    check_sheet, and the label step puts a REGION_OR_COUNTRY span on the code in a text that holds the address as the sheet shows it."""
    seen = 0
    for seed in range(20):
        sheet = sheet_of(document, "IT", seed)
        wide_write.check_sheet(sheet)
        for value in sheet.values:
            if value.entity_type != "address_structured_syntax":
                continue
            pieces = {value.text[piece.start:piece.end]: piece for piece in value.pieces}
            province, *country_code = [text for text, piece in pieces.items() if piece.entity_type == "region_or_country_code_in_address_field"]
            assert re.fullmatch("[A-Z]{2}", province) and pieces[province].label_class == "REGION_OR_COUNTRY", value
            assert country_code in ([], ["ITA"]), value  # the other value of the code type is the ISO code of the country (HL7)
            assert "district_or_county" not in {piece.entity_type for piece in value.pieces}, value
            text = "\n".join(f"{other.cue}: {other.text}" if other.cue else other.text for other in sheet.values if not other.insert and other.block is None)
            found = {(text[span.start:span.end], span.label) for span in wide_write.label(text, sheet, {})}
            assert {(piece_text, piece.label_class) for piece_text, piece in pieces.items()} <= found, (sheet.id, value.text)
            seen += 1
    assert seen >= 8


# The code of a card scheme on the line of the form of payment of a reservation -> the first digits and the length of its numbers.
FOP_SCHEMES = {"VI": ("4", 16), "CA": ("5[1-5]|2[2-7]", 16), "AX": ("3[47]", 15)}


@pytest.mark.parametrize("country", COUNTRIES)
def test_the_sheet_of_a_reservation_dump_shows_the_card_as_its_form_of_payment(country):
    """Item 5 of the final step, with the sheet builder (wide_sheets.py, package sheets). The card of a reservation is one sheet value
    "CC<scheme><number>/<MMYY>" under the cue FOP (registry_finance.FOP_CARD_FORMAT) with two pieces, the number (PAYMENT_CARD) and
    the expiry (CARD_EXPIRY), and the code of the scheme fits the number. The sheet builder makes it a placed value (the nearest
    design of the design note: the four digits of the expiry get a span only inside a copy of the whole value). The sheet holds no
    other card value: an expiry, a code or last digits of its own would not agree with the line."""
    seen = 0
    for seed in range(30):
        sheet = sheet_of("travel_pnr_dump", country, seed)
        wide_write.check_sheet(sheet)
        assert not [value for value in sheet.values if value.entity_type.startswith("card_")], sheet.id
        for value in sheet.values:
            if value.entity_type != "payment_card_number":
                continue
            code, number, expiry = re.fullmatch(r"CC(VI|CA|AX)(\d{15,16})/(\d{4})", value.text).groups()
            start, length = FOP_SCHEMES[code]
            assert re.match(start, number) and len(number) == length and luhn(number), (sheet.id, value.text)
            assert [(value.text[piece.start:piece.end], piece.label_class, piece.entity_type) for piece in value.pieces] == [
                (number, "PAYMENT_CARD", "payment_card_number"), (expiry, "CARD_EXPIRY", "card_expiry_date")], (sheet.id, value)
            assert (value.cue, value.format, value.insert) == ("FOP", registry_finance.FOP_CARD_FORMAT, False), (sheet.id, value)
            assert value.match == "placed_occurrence", (sheet.id, value)  # the part of package sheets
            seen += 1
    assert seen >= 5
