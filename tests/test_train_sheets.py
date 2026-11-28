import random
import re
from collections import Counter

import pytest

from piily.policy import MUST_MASK, OPTIONAL
from piily.synth import train_sheets
from piily.synth.pools import COUNTRIES
from piily.synth.train_sheets import GENRE, NO_CAPITALS, build_sheets
from piily.synth.write import train_writer_prompt

WRITERS = ["claude-haiku-5-5", "claude-sonnet-5-5"]
COUNTRY = {shown: key for key, (_, _, shown, _) in COUNTRIES.items()}


@pytest.fixture(scope="module")
def sheets():
    return build_sheets("unit", 400, 11, WRITERS, [0.6, 0.4])


def items_of(sheets, label, source="items"):
    return [(sheet, item) for sheet in sheets for item in getattr(sheet, source) if item.label == label]


def year(value):
    found = re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", value)
    return int(found[0]) if found else None


def digits(value):
    return re.sub(r"\D", "", value)


def test_sheets_are_the_same_for_the_same_seed(sheets):
    first, again, other_seed = (build_sheets("unit", 30, seed, WRITERS, [0.6, 0.4]) for seed in (11, 11, 12))
    assert [sheet.to_json() for sheet in first] == [sheet.to_json() for sheet in again]
    assert [sheet.to_json() for sheet in first[:30]] == [sheet.to_json() for sheet in sheets[:30]]  # the first language
    assert [sheet.to_json() for sheet in first] != [sheet.to_json() for sheet in other_seed]


def test_labels_follow_the_policy_and_every_sheet_makes_a_prompt(sheets):
    for sheet in sheets:
        assert all(item.label in MUST_MASK for item in sheet.items) and all(item.label in OPTIONAL for item in sheet.context)
        assert sheet.topic in train_writer_prompt(sheet) and sheet.moment in train_writer_prompt(sheet)
    structured = next(sheet for sheet in sheets if GENRE[sheet.genre].family == "structured" and sheet.words == 240)
    assert "Length: about 30 lines." in train_writer_prompt(structured)


def test_no_string_has_two_meanings_on_a_sheet(sheets):
    for sheet in sheets:
        forms = [form.casefold() for item in sheet.items + sheet.context for form in (item.value, *item.parts)]
        assert len(forms) == len(set(forms)), sheet.id
        names = {form.casefold() for item in sheet.items if item.label == "PERSON" for form in (item.value, *item.parts)}
        assert not names & {word.casefold() for word in sheet.ordinary_words}, sheet.id
        assert sheet.moment.rsplit(", ", 1)[0].casefold() not in forms  # the document date, which gets no label


def test_birth_dates_and_other_dates_share_their_years(sheets):
    births = [year(item.value) for _, item in items_of(sheets, "DATE_OF_BIRTH")]
    others = [year(item.value) for _, item in items_of(sheets, "DATE", "context")]
    births, others = [y for y in births if y], [y for y in others if y]
    assert 1930 <= min(births) and max(births) <= 2025 and 1930 <= min(others) and max(others) <= 2026
    assert 0.10 < sum(y > 2007 for y in births) / len(births) < 0.20  # children
    assert 0.35 < sum(y < 2008 for y in others) / len(others) < 0.55
    for sheet in sheets:
        if any(item.label == "DATE_OF_BIRTH" for item in sheet.items):
            assert any(item.label == "DATE" and item.kind.endswith("(not a birth date)") for item in sheet.context), sheet.id


def test_dotted_dates_stay_in_the_countries_that_write_them(sheets):
    for sheet in sheets:
        for item in sheet.items + sheet.context:
            if item.label in ("DATE", "DATE_OF_BIRTH") and re.fullmatch(r"\d\d\.\d\d\.\d{4}", item.value):
                assert sheet.lang == "de" or COUNTRY[sheet.locale] in ("CH_FR", "IT"), (sheet.id, item.value)


def test_names_alone_and_lower_case_names(sheets):
    people = [item for sheet in sheets if not sheet.record_set for item in sheet.items if item.label == "PERSON"]
    kinds = Counter(item.kind.split(":")[0].split(",")[1].strip() if item.kind.startswith("person,") else "full" for item in people)
    assert 0.2 < kinds["first name only"] / len(people) < 0.35 and 0.06 < kinds["surname only"] / len(people) < 0.14
    assert all(not item.parts for item in people if item.kind.startswith("person,"))
    assert all(len(item.parts) >= 2 for item in people if not item.kind.startswith("person,"))
    assert any(re.fullmatch(r"[^,]+, [^,]+", item.value) for item in people)  # 'Surname, Given'
    for no_capitals, low, high in [(True, 0.6, 0.8), (False, 0.0, 0.05)]:
        names = [item.value for sheet in sheets if (sheet.noise == NO_CAPITALS) == no_capitals for item in sheet.items if item.label == "PERSON"]
        assert low <= sum(name == name.lower() for name in names) / len(names) <= high


def test_no_capitals_sheets_take_no_name_that_is_also_a_word(sheets):
    pools = train_sheets.load_pools()
    for sheet in sheets:
        if sheet.noise == NO_CAPITALS:
            words = {word.casefold() for key, value in COUNTRIES.items() if value[0] == sheet.lang for word in pools[key]["word_name"]}
            words |= {month.casefold() for month in train_sheets.MONTHS[sheet.lang]}
            names = {form.casefold() for item in sheet.items if item.label == "PERSON" for form in (item.value, *item.parts)}
            assert not names & words, sheet.id


def test_record_sets_hold_different_people_with_their_own_values(sheets):
    record_sets = [sheet for sheet in sheets if sheet.record_set]
    allowed = [sheet for sheet in sheets if sheet.items and (GENRE[sheet.genre].log or GENRE[sheet.genre].records is not None)]
    assert all(sheet in allowed for sheet in record_sets) and 0.35 < len(record_sets) / len(allowed) < 0.65
    for sheet in record_sets:
        assert len(sheet.items) <= 40
        by_label = Counter(item.label for item in sheet.items)
        lines = train_sheets.lines_for(sheet.words)
        if GENRE[sheet.genre].log:
            assert 4 <= by_label["IP_ADDRESS"] <= 12 and 2 <= by_label["USERNAME"] <= 5 and len(by_label) == 2
            assert lines >= by_label["IP_ADDRESS"] + 2
            continue
        if GENRE[sheet.genre].family == "structured":  # a table: one line for each person and a few more
            assert by_label["PERSON"] + 2 <= lines <= by_label["PERSON"] + 6
        else:
            assert sheet.words >= 6 * len(sheet.items)
        assert 3 <= by_label["PERSON"] <= 12 and by_label["EMAIL"] == by_label["PERSON"]
        assert set(by_label) - {"PERSON", "EMAIL"} <= set(GENRE[sheet.genre].records) and len(by_label) <= 3
        rows = Counter(re.match(r"record (\d+): ", item.kind).group(1) for item in sheet.items)
        assert sorted(rows, key=int) == [str(number) for number in range(1, by_label["PERSON"] + 1)] and len(set(rows.values())) == 1
    ordinary = [sheet for sheet in sheets if not sheet.record_set]
    assert all(len(sheet.items) <= 8 and not any(item.kind.startswith("record ") for item in sheet.items) for sheet in ordinary)
    assert 0.25 < sum(len(sheet.items) == 1 for sheet in ordinary if sheet.items) / sum(1 for sheet in ordinary if sheet.items) < 0.45


def test_kinds_of_pii_fit_the_kind_of_document(sheets):
    for sheet in sheets:
        labels = {item.label for item in sheet.items}
        if GENRE[sheet.genre].setting == "public":
            assert not labels & {"ID_NUMBER", "FINANCIAL", "IP_ADDRESS", "SECRET"}, sheet.id
        if sheet.genre == "job application cover letter":
            assert "FINANCIAL" not in labels
        if any(item.kind == "parcel tracking number" for item in sheet.context):
            assert GENRE[sheet.genre].orders, sheet.id
        if GENRE[sheet.genre].setting == "tech" or GENRE[sheet.genre].family == "structured":
            assert any(item.kind in {kind for kind, _ in train_sheets.LOOKALIKES} for item in sheet.context), sheet.id
    assert len({sheet.topic for sheet in sheets}) > 300


def test_country_formats(sheets):
    for sheet, item in items_of(sheets, "PHONE"):
        country = COUNTRY[sheet.locale]
        assert "x" not in item.value or country in ("US", "CA"), item.value
        if country in ("IE", "BE") and item.value.startswith("+"):
            assert item.value.startswith({"IE": "+353", "BE": "+32"}[country])
    assert any(not item.value.startswith("+34") for sheet, item in items_of(sheets, "PHONE") if COUNTRY[sheet.locale] == "ES")
    for sheet, item in items_of(sheets, "FINANCIAL"):
        country = COUNTRY[sheet.locale]
        if item.kind.endswith("payment card number"):
            number = digits(item.value)
            doubled = sum(sum(divmod(int(digit) * (2 if index % 2 else 1), 10)) for index, digit in enumerate(reversed(number)))
            assert len(number) in (15, 16) and doubled % 10 == 0, item.value
            assert re.fullmatch(r"\d{4}([ -]?)\d{4}\1\d{4}\1\d{4}|\d{4}([ -]?)\d{6}\2\d{5}", item.value), item.value
        if item.kind.endswith("IBAN"):
            assert item.value[:2] == country[:2], (country, item.value)
            assert country not in ("US", "CA", "QC", "AU", "MX", "AR", "CO")
    for _, item in items_of(sheets, "ID_NUMBER"):
        if item.kind.endswith("National Insurance number"):
            assert re.fullmatch(r"[A-Z]{2} ?(\d\d ?){3}[A-D]", item.value) and not item.value.startswith("ZZ")
        if item.kind.endswith("PPS number"):
            assert re.fullmatch(r"\d{7}[A-W][ABHW]?", item.value)


def test_belgian_iban_has_valid_check_digits():
    rng = random.Random(5)
    for _ in range(20):
        kind, iban = train_sheets._bank_account(None, rng, "BE")
        plain = iban.replace(" ", "")
        assert kind == "IBAN" and len(plain) == 16 and int(plain[4:] + "1114" + plain[2:4]) % 97 == 1


def test_street_entries_have_no_town():
    pools = train_sheets.load_pools()
    assert all(", " not in street for pool in pools.values() for street in pool["street"])
    assert "Cathedral Square" in pools["GB"]["street"]


def test_addresses_of_latin_america_have_their_own_layout(sheets):
    by_country = {country: [item.value for sheet, item in items_of(sheets, "ADDRESS") if COUNTRY[sheet.locale] == country] for country in ("CO", "MX", "AR")}
    street_lines = {country: [value for value in values if not value.startswith(train_sheets.PO_BOX[country])] for country, values in by_country.items()}
    assert all(re.search(r" # \d+-\d+", value) for value in street_lines["CO"]) and street_lines["CO"]
    assert all(", Col. " in value for value in street_lines["MX"]) and street_lines["MX"]
    assert any("Piso " in value for value in street_lines["AR"])
