"""Agreement inside one column of a record set, for every maker module (the rule "Agreement inside one column" of
src/piily/synth/makers/__init__.py).

A column: a first value on the layout "csv", then ROWS values for ROWS other persons of the same document, each made with
Context.column = {entity type: the first value}. COLUMNS columns per served (entity type, country) pair.

What is checked:
- makers.make() raises no ValueError: every row has the format, the cue and the style of the first row.
- The Unfit rate of an entity type (rows whose person cannot have a value that is written like the first row) is at most
  MAX_UNFIT, or the type stands in UNFIT_REASONS with its reason.
- Shape: for the classes of SHAPE_CLASSES and for every numeric identifier, the shape signature (each digit -> 9, each
  letter -> a) of every row is the one of the first row in at least MIN_AGREEING of the columns. A real format whose
  values do not all have one shape stands in VARIABLE_SHAPE with its reason.

The test ids start with the name of the maker module: "-k contact", "-k pooled", "-k government" select one module.
The persons have an age that the entity type can have (AGE_IN_DAYS of tests/test_makers_registry.py), so that Unfit
counts only what the column causes.
"""

import functools
import random
from dataclasses import dataclass

import pytest
from test_makers_registry import IDS, LANGUAGE, POOLS, a_context, a_person, countries_of, module_of

from piily.synth import makers, taxonomy
from piily.synth.makers import Context, Made

COLUMNS, ROWS = 20, 30
LAYOUT = "csv"
FIRST_ROW_TRIES = 200  # a first row is drawn again when its person does not fit the entity type
MAX_UNFIT = 0.30
MIN_AGREEING = 0.99
SHAPE_CLASSES = frozenset({"DATE", "TIMESTAMP", "DATE_OF_BIRTH", "PHONE", "AMOUNT", "POSTAL_CODE"})
# The classes of identifiers. A column of such a class is a numeric identifier when its first value holds no letter.
IDENTIFIER_CLASSES = frozenset({
    "NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "HEALTH_ID", "PROFESSIONAL_LICENCE", "VEHICLE_ID", "PASSPORT_NUMBER", "BANK_ACCOUNT", "RESIDENCE_PERMIT",
    "COMPANY_ID", "DRIVING_LICENCE_NUMBER", "PROPERTY_ID", "CUSTOMER_ID", "BIOMETRIC_ID", "EMPLOYEE_STUDENT_ID", "PIN_OR_CODE", "REFERENCE_NUMBER",
    "TRAVEL_BOOKING_REFERENCE", "DEVICE_ID", "CASE_NUMBER", "BANK_ROUTING_CODE", "PARTIAL_IDENTIFIER", "PAYMENT_CARD", "CARD_SECURITY_CODE", "CARD_EXPIRY",
})
assert SHAPE_CLASSES | IDENTIFIER_CLASSES <= set(taxonomy.CLASS)  # label space v2
IDENTIFIER_TYPES = frozenset({"treatment_code"})  # identifiers of another class (a drug code is MEDICAL_CODE)
# entity type -> why more than MAX_UNFIT of the rows of its columns can be Unfit.
UNFIT_REASONS: dict[str, str] = {
    "fr_cni_number": "the card series (before or since 2 August 2021) follows the issue day of the documents of the person",
    "be_national_register_number": "the taxonomy has one format for a birth before 2000, one for a birth from 2000 and one for a BIS number",
    "co_cedula": "the document follows the age: tarjeta de identidad from 7 to 17, a cédula of 8 digits for a birth before 1986, a NUIP of 10 digits after",
    "at_personalausweis_zmr": "the card series (the older card of 8 digits, the card since August 2021) follows the issue day of the documents of the person",
    "it_carta_identita_number": "a person holds a paper card or an electronic card, as the issue day of the documents of the person says",
    "gb_chi_number": "the health number follows the nation of the home of the person: a CHI number only for a home in Scotland",
    "gb_hc_number": "the health number follows the nation of the home of the person: an H&C number only for a home in Northern Ireland",
    "district_or_county": "the column holds counties or quarters, as its first row: a home in a town without that unit has an empty cell (most small towns "
                          "have no quarters; Belgium, Colombia and Brazil write no county)",
    "abortion_or_miscarriage": "every entry of the list is a fact of a woman: the cell of a man is empty (makers/pooled.py ENTRY_SEXES)",
}
_DATE_TYPES = ("date_of_birth_numeric", "date_event", "date_of_death", "date_of_care_event", "date_of_issue_or_expiry", "date_of_employment")
_AREA_CODE = "{area}"  # a part of the phone patterns with an area code
# Real formats whose values do not all have one shape: (entity type, format or "" for every format, a part of Made.style or "" for every
# style) -> the reason.
VARIABLE_SHAPE: dict[tuple[str, str, str], str] = {
    ("postal_code_gb", "", ""): "the outward code of a British postcode has 2 to 4 characters (M1, LS6, SW1A)",
    ("postal_code_ie", "", ""): "the unique part of an Eircode holds letters and digits at any place",
    **{(entity_id, "", unpadded): "day and month stand without a leading zero (3/4/2021, 13/11/2021)" for entity_id in _DATE_TYPES
       for unpadded in ('"D/M/YYYY"', '"D.M.YYYY"', '"M/D/YYYY"')},  # the date styles of makers.DATE_STYLES with short day and month
    **{(entity_id, "", '"month in words"'): "the month is a word" for entity_id in _DATE_TYPES},
    ("date_of_birth_written", "", ""): "the month is a word",
    ("birth_year_or_partial_date", "day and month", ""): "the month is a word",
    ("date_of_birth_compact", "GEDCOM", ""): "GEDCOM writes the day without a leading zero (6 JUL 1948)",
    ("date_event", "written", ""): "the month is a word",
    ("date_event", "short", ""): "the day has no leading zero and the short month has 3 to 5 characters",
    ("date_of_care_event", "appointment", ""): "the month is a word",
    ("date_of_employment", "hire", ""): "the month is a word",
    ("datetime_timestamp", "syslog", ""): "RFC 3164 pads the day of the month with a space (Aug  9, Aug 15)",
    ("co_nit_person", "", ""): "the cédula inside the NIT has 8 digits for a birth before 1986 and 10 digits after",
    ("driving_licence_co", "", ""): "the number of the licence is the cédula of the holder: 8 digits for a birth before 1986 and 10 digits after",
    ("cl_rut", "", ""): "a Chilean number has 7 or 8 digits by the year of birth, and its check character is a digit or the letter K",
    ("py_ci", "", ""): "a Paraguayan number has 6 or 7 digits by the year of birth",
    **{(entity_id, "", _AREA_CODE): "the area code is the one of the home of each person: it has 1 to 4 digits, and the line the digits of the plan "
                                    "(020 7946 0958, 0161 496 0123, 01632 960123)"
       for entity_id in ("phone_gb", "phone_ie", "phone_fr", "phone_be", "phone_es", "phone_mx", "phone_ar", "phone_de", "phone_at", "phone_it", "phone_pt",
                         "fax_number", "phone_extension")},
}

SERVED = [(entity_id, country) for entity_id in IDS if entity_id in makers.MAKERS for country in countries_of(entity_id)
          if makers.serves(entity_id, country, LANGUAGE[country])]
TYPES = sorted({entity_id for entity_id, _ in SERVED}, key=IDS.index)


@dataclass(frozen=True)
class Column:
    """What the checks need of one column."""

    first: Made
    values: tuple[str, ...]  # the values of the rows that were made
    unfit: int  # the rows whose person cannot have a value that is written like the first row


def signature(value: str) -> str:
    """The shape of a value: each digit is a 9, each letter an a, every other character stays."""
    return "".join("9" if char.isdigit() else "a" if char.isalpha() else char for char in value)


def column(entity_id: str, country: str, index: int) -> Column:
    """One column: the first row, then ROWS rows for other persons of the same document."""
    rng = random.Random(f"column {entity_id} {country} {index}")
    for _ in range(FIRST_ROW_TRIES):
        context = a_context(rng, entity_id, country, LAYOUT)
        try:
            first = makers.make(entity_id, rng, context)
            break
        except makers.Unfit:
            continue
    else:
        raise AssertionError(f"{entity_id} {country}: no first row in {FIRST_ROW_TRIES} tries")
    values, unfit = [], 0
    for _ in range(ROWS):
        person = a_person(rng, entity_id, country, context.today)
        row = Context(context.lang, country, LAYOUT, person, POOLS[country], context.today, column={entity_id: first})
        try:
            values.append(makers.make(entity_id, rng, row).value)
        except makers.Unfit:
            unfit += 1
    return Column(first, tuple(values), unfit)


@functools.cache
def columns(entity_id: str, country: str) -> tuple[Column, ...]:
    return tuple(column(entity_id, country, index) for index in range(COLUMNS))


def has_fixed_shape(entity_id: str, first: Made) -> bool:
    """True if every row of the column of this first value must have its shape signature."""
    label_class = taxonomy.ENTITY[entity_id].label_class
    numeric_identifier = (label_class in IDENTIFIER_CLASSES or entity_id in IDENTIFIER_TYPES) and not any(char.isalpha() for char in first.value)
    if label_class not in SHAPE_CLASSES and not numeric_identifier:
        return False
    return not any(entity_id == type_id and format in ("", first.format) and part in first.style for type_id, format, part in VARIABLE_SHAPE)


def unfit_rate(entity_id: str) -> tuple[int, int]:
    """(Unfit rows, all rows) of an entity type over its served countries."""
    made = [column for type_id, country in SERVED if type_id == entity_id for column in columns(type_id, country)]
    return sum(column.unfit for column in made), len(made) * ROWS


@pytest.mark.parametrize(("entity_id", "country"), SERVED, ids=[f"{module_of(entity_id)}-{entity_id}-{country}" for entity_id, country in SERVED])
def test_a_column_is_written_like_its_first_row(entity_id, country):
    made = columns(entity_id, country)  # makers.make() raises ValueError for a row that is not written like the first row
    checked = [column for column in made if has_fixed_shape(entity_id, column.first)]
    broken = [(column.first.format, column.first.style, column.first.value, value) for column in checked for value in column.values
              if signature(value) != signature(column.first.value)]
    disagreeing = sum(any(signature(value) != signature(column.first.value) for value in column.values) for column in checked)
    assert not checked or 1 - disagreeing / len(checked) >= MIN_AGREEING, (
        f"{disagreeing} of {len(checked)} columns hold a value with another shape than the first row: (format, style, first row, other row) {broken[:5]}")


@pytest.mark.parametrize("entity_id", TYPES, ids=[f"{module_of(entity_id)}-{entity_id}" for entity_id in TYPES])
def test_few_rows_of_a_column_are_unfit(entity_id):
    unfit, rows = unfit_rate(entity_id)
    assert unfit / rows <= MAX_UNFIT or entity_id in UNFIT_REASONS, f"{unfit} of {rows} rows are Unfit and UNFIT_REASONS has no reason"


def test_the_reason_tables_name_served_types():
    assert set(UNFIT_REASONS) <= set(TYPES)
    assert {entity_id for entity_id, _, _ in VARIABLE_SHAPE} <= set(TYPES)
