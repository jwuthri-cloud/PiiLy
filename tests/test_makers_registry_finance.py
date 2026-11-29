"""Tests of makers/registry_finance.py on the maker interface of makers/__init__.py: every entity type of its classes has a maker,
makers.serves() is true exactly where makers.make() gives a value, the draws follow the taxonomy formats and their check rules, every
value has the cue and the carrier that its layout needs, and a value that is cut from another value of the sheet agrees with it.

The check-digit functions come from test_taxonomy.py (CHECKS). The rules that CHECKS does not cover are written here a second
time (EXTRA_CHECKS), in another form than in the maker, and are first tried on the examples of the taxonomy.
"""

import base64
import collections
import dataclasses
import datetime
import functools
import random
import re

import pytest
from test_taxonomy import CARD_PREFIXES, CF_ODD, CHECKS, aba_routing, alnum, base58check, digits, iban, luhn, weighted

from piily.synth import makers, taxonomy
from piily.synth.makers import Context, Made, Part, Person, registry_finance
from piily.synth.makers.common import field_labels
from piily.synth.train_sheets import load_pools

CLASSES = ("COMPANY_ID", "VEHICLE_ID", "BANK_ACCOUNT", "BANK_ROUTING_CODE", "PAYMENT_CARD", "CARD_SECURITY_CODE", "CARD_EXPIRY", "CRYPTO_WALLET",
           "CASE_NUMBER", "PROPERTY_ID", "CUSTOMER_ID", "BIOMETRIC_ID", "EMPLOYEE_STUDENT_ID", "REFERENCE_NUMBER", "TRAVEL_BOOKING_REFERENCE", "PARTIAL_IDENTIFIER")
# Label space v2 moved the number of a civil-registry record from CASE_NUMBER to NATIONAL_ID; its maker stays in this module.
MOVED_TYPES = ("civil_registry_record_number",)
IDS = [entity_type.id for entity_type in taxonomy.ENTITY_TYPES
       if (entity_type.label_class in CLASSES or entity_type.id in MOVED_TYPES) and entity_type.source == "sheet" and taxonomy.status(entity_type.id) != "planned"]
LANGUAGE = {country: language for language, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
LANGUAGES = tuple(taxonomy.LANGUAGE_COUNTRIES)
TODAY = datetime.date(2026, 11, 24)
POOLS = load_pools()
# Sentence, field ("label: value") and cell layouts in turn; chat, log and code are layouts that write a value in the syntax of a program.
LAYOUTS = ("prose", "form", "table", "email", "key_value", "json", "chat", "config", "csv", "log", "letter", "code")
DRAWS = 300
ALL_COUNTRIES = set(taxonomy.COUNTRY_KEYS)
# The countries of an entity type for which the maker has no format, and why.
NOT_SERVED = {
    # the taxonomy has a verified format for a part of the countries only
    "aircraft_or_boat_registration": ALL_COUNTRIES - {"US", "FR", "DE"},
    "vehicle_document_number": ALL_COUNTRIES - {"GB"},
    "prisoner_or_booking_number": ALL_COUNTRIES - {"US"},
    "investment_or_pension_account": ALL_COUNTRIES - {"US", "AU", "FR", "DE", "BR"},
    "authority_file_number": ALL_COUNTRIES - {"GB", "FR", "ES", "DE", "IT"},
    "civil_registry_record_number": ALL_COUNTRIES - {"FR", "DE", "MX", "IT"},
    "court_case_number": ALL_COUNTRIES - {"US", "MX", "GB", "IE", "FR", "BE", "ES", "DE", "AT", "IT", "PT"},  # wave 3: the EU courts, France, Portugal, Mexico
    "land_register_reference": ALL_COUNTRIES - {"ES", "CH_FR", "CH_DE"},
    "instant_payment_alias": {"CO"},
    "cheque_code_line": {"CA", "FR", "GB"},
    "payment_reference_structured": {"BR"},
    # the formats of the taxonomy name languages, and none names the language of these countries
    "customer_number": {"PT", "BR"},
    "employee_number": {"ES", "MX", "CO"},
    "insurance_policy_number": {"US", "AU", "CA", "BR"},  # a green card number is no format of these countries
    # no national creditor number is known for GB, IE and CH
    "sepa_creditor_identifier": {"GB", "IE", "CH_FR", "CH_DE"},
}
# Entity types of which more than half of the values start with the same 3 characters, and the reason: the real format has this start.
KNOWN_PREFIXES = {
    "crypto_extended_public_key": "xpub is the version of the key",
    "ch_uid": "CHE is printed as part of the number",
    "be_ean_supply_point": "541 is the start of the GS1 prefix of the Belgian grid operators",
    "bank_account_fr": "FR76: the clé RIB makes the check digits of every French IBAN 76",
    "bank_account_pt": "PT50: the NIB check makes the check digits of every Portuguese IBAN 50",
    "es_cups": "ES and a distributor code that starts with 0",
    "at_company_numbers": "ATU is the start of every Austrian UID",
    "it_pod_pdr": "IT and a distributor code that starts with 0 (001 is the largest distributor)",
}


def countries_of(entity_type_id: str) -> tuple[str, ...]:
    return taxonomy.ENTITY[entity_type_id].countries or taxonomy.COUNTRY_KEYS


def served(entity_type_id: str) -> list[str]:
    return [country for country in countries_of(entity_type_id) if makers.serves(entity_type_id, country, LANGUAGE[country])]


def person(rng: random.Random, country: str) -> Person:
    pool, sex = POOLS[country], rng.choice("FM")
    birth = datetime.date(rng.randint(1940, 2004), rng.randint(1, 12), rng.randint(1, 28))  # an adult: old enough for every value of the module
    return Person(rng.choice(pool["given_female" if sex == "F" else "given_male"]), rng.choice(pool["surname"]), sex, birth, rng.choice(pool["place"]))


def context(rng: random.Random, country: str, layout: str = "prose", values: dict[str, Made] | None = None) -> Context:
    return Context(LANGUAGE[country], country, layout, person(rng, country), POOLS[country], TODAY, values or {})


@functools.cache
def draws(entity_type_id: str, country: str, seed: int = 7) -> tuple[tuple[Context, Made], ...]:
    """300 values of one entity type for one country, each for a new person and with its context, through makers.make()."""
    rng = random.Random(f"{entity_type_id} {country} {seed}")
    contexts = [context(rng, country, LAYOUTS[index % len(LAYOUTS)]) for index in range(DRAWS)]
    return tuple((one, makers.make(entity_type_id, rng, one)) for one in contexts)


def values(entity_type_id: str, country: str) -> list[Made]:
    return [made for _, made in draws(entity_type_id, country)]


def descriptions(entity_type_id: str, country: str) -> set[str]:
    return {taxonomy.description_of(form) for form in taxonomy.formats_for(entity_type_id, country, LANGUAGE[country])}


def labels_of(entity_type_id: str, made: Made, one: Context) -> tuple[str, ...]:
    """The field labels of the format of a value: those of its Form, or those of the entity type."""
    form = registry_finance.FORMS[entity_type_id][made.format]
    return form.labels[one.lang] if form.labels else field_labels(entity_type_id, one.lang, one.country)


# ---------- check rules that test_taxonomy.CHECKS does not cover, written from the public rules ----------

def french_rib(text: str) -> bool:
    value = alnum(text)[4:].translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "12345678912345678923456789"))
    return 97 - (89 * int(value[:5]) + 15 * int(value[5:10]) + 3 * int(value[10:21])) % 97 == int(value[21:])


def spanish_ccc(text: str) -> bool:
    value = digits(text)[2:]  # the two IBAN check digits are skipped

    def control(part: list[int]) -> int:
        return {11: 0, 10: 1}.get(check := 11 - weighted(part, [2 ** power % 11 for power in range(10)]) % 11, check)

    return control([0, 0] + value[:8]) == value[8] and control(value[10:]) == value[9]


def italian_cin(text: str) -> bool:
    value = alnum(text)[4:]
    total = sum(CF_ODD[char] if index % 2 == 0 else int(char, 36) - (0 if char.isdigit() else 10) for index, char in enumerate(value[1:]))
    return chr(65 + total % 26) == value[0]


def portuguese_nib(text: str) -> bool:
    return alnum(text).startswith("PT50") and int(alnum(text)[4:]) % 97 == 1


def belgian_account(text: str) -> bool:
    value = alnum(text)[4:]
    return (int(value[:10]) % 97 or 97) == int(value[10:])


def argentine_cbu(text: str) -> bool:
    value = digits(text)
    first = (10 - weighted(value[:7], [7, 1, 3, 9, 7, 1, 3]) % 10) % 10
    second = (10 - weighted(value[8:21], [3, 9, 7, 1, 3, 9, 7, 1, 3, 9, 7, 1, 3]) % 10) % 10
    return len(value) == 22 and first == value[7] and second == value[21]


def renavam(text: str) -> bool:
    value = digits(text)
    check = 11 - weighted(value[:10], [3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) % 11
    return len(value) == 11 and (0 if check >= 10 else check) == value[10]


def upn(text: str) -> bool:
    return "ABCDEFGHJKLMNPQRTUVWXYZ"[sum(int(digit) * position for position, digit in enumerate(text[1:], 2)) % 23] == text[0] and len(text) == 13


def gb_vat(text: str) -> bool:
    value = digits(text)
    return len(value) == 9 and weighted(value, [8, 7, 6, 5, 4, 3, 2, 10, 1]) % 97 in (0, 42, 55)


def spanish_cif(text: str) -> bool:
    value = alnum(text).removeprefix("ES")
    body = digits(value[1:8])
    total = sum(body[1::2]) + sum(sum(divmod(2 * digit, 10)) for digit in body[0::2])
    control = (10 - total % 10) % 10
    letter_only, digit_only = value[0] in "NPQRSW", value[0] in "ABEH"
    return len(value) == 9 and ((value[8] == str(control) and not letter_only) or (value[8] == "JABCDEFGHI"[control] and not digit_only))


def mexican_rfc_company(text: str) -> bool:
    order = "0123456789ABCDEFGHIJKLMN&OPQRSTUVWXYZ Ñ"
    check = (11 - sum(order.index(char) * weight for char, weight in zip(" " + text[:11], range(13, 1, -1), strict=True)) % 11) % 11
    return len(text) == 12 and ("A" if check == 10 else str(check)) == text[11]


def german_ust_idnr(text: str) -> bool:
    value = digits(text)[:9]
    product = 10
    for digit in value[:8]:
        total = (digit + product) % 10 or 10
        product = (2 * total) % 11
    return alnum(text).startswith("DE") and (11 - product) % 10 == value[8]


def mpan(text: str) -> bool:
    value = digits(text)
    return len(value) == 13 and weighted(value[:12], [3, 5, 7, 13, 17, 19, 23, 29, 31, 37, 41, 43]) % 11 % 10 == value[12]


def swiss_qr_reference(text: str) -> bool:
    carry = 0
    for digit in digits(text):
        carry = [0, 9, 4, 6, 8, 2, 7, 1, 3, 5][(carry + digit) % 10]
    return len(digits(text)) == 27 and carry == 0


def bech32(text: str) -> bool:
    prefix, _, data = text.rpartition("1")
    numbers = [ord(char) >> 5 for char in prefix] + [0] + [ord(char) & 31 for char in prefix] + ["qpzry9x8gf2tvdw0s3jn54khce6mua7l".index(char) for char in data]
    check = 1
    for number in numbers:
        top = check >> 25
        check = (check & 0x1FFFFFF) << 5 ^ number
        for bit, generator in enumerate((0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)):
            check ^= generator if top >> bit & 1 else 0
    return check == 1


def when_iban(check):
    """Apply `check` to the values that are an IBAN (two letters, two digits, then the account)."""
    return lambda description, value: check(value) if re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", alnum(value)) else None


def where(word: str, check):
    return lambda description, value: check(value) if word in description else None


# entity type id -> function(description, value) that gives True, False, or None when the rule does not cover this format
EXTRA_CHECKS = {
    "bank_account_fr": when_iban(french_rib), "bank_account_es": when_iban(spanish_ccc), "bank_account_it": when_iban(italian_cin),
    "bank_account_pt": when_iban(portuguese_nib), "bank_account_be": when_iban(belgian_account),
    "bank_account_ar": lambda description, value: argentine_cbu(value) and (value.startswith("000") or "CVU" not in description),
    "br_renavam": lambda description, value: renavam(value),
    "gb_upn_uln": where("UPN", upn), "gb_company_and_vat_number": where("VAT", gb_vat), "es_cif": lambda description, value: spanish_cif(value),
    "mx_rfc_company": lambda description, value: mexican_rfc_company(value),
    "de_company_numbers": lambda description, value: None if description == "Handelsregister" else german_ust_idnr(value),
    "gb_mpan_mprn": where("MPAN", mpan), "payment_reference_structured": where("CH QR", swiss_qr_reference),
    "btc_address": where("bech32", bech32),
    "other_chain_address": lambda description, value: (
        bech32(value) if description in ("Cosmos", "Litecoin bech32") else base58check(value) if description in ("Litecoin", "Dogecoin", "TRON") else None),
    "ar_cuit_company": lambda description, value: digits(value)[:2] in ([3, 0], [3, 3], [3, 4]),
    "pt_nipc": lambda description, value: digits(value)[0] == 5,
}

UUID_V4 = r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"  # version 4, variant 8, 9, a or b (RFC 9562)
# entity type id -> the shape of every value, whatever its format
SHAPES = {
    "plate_fr": r"[A-HJ-NP-TV-Z]{2}[- ]?\d{3}[- ]?[A-HJ-NP-TV-Z]{2}|\d{1,4} ?[A-HJ-NP-TV-Z]{2,3} ?\d{2}",
    "plate_gb": r"[A-HJ-PR-Y]{2}\d{2} ?[A-HJ-PR-Z]{3}|[A-HJ-NPR-TV-Y]\d{1,3} ?[A-HJ-PR-Z]{3}|[A-HJ-PR-Y]{2}Z ?\d{4}",
    "plate_ie": r"\d{2,3}[- ][A-Z]{1,2}[- ]\d{1,5}",
    "plate_es": r"\d{4}[- ]?[BCDFGHJ-NPR-TV-Z]{3}|[A-Z]{1,2}[- ]?\d{4}[- ]?[A-Z]{1,2}",
    "plate_it": r"[A-HJ-NPR-TV-Z]{2} ?\d{3} ?[A-HJ-NPR-TV-Z]{2}",
    "plate_de": r"[A-ZÄÖÜ]{1,3}[- ][A-Z]{1,2} [1-9]\d{0,3}E?",
    "plate_ch": r"[A-Z]{2} ?\d{3,6}",
    "plate_br": r"[A-Z]{3}\d[A-Z]\d{2}|[A-Z]{3}[- ]?\d{4}",
    "vin": r"[A-HJ-NPR-Z0-9]{17}",
    "br_renavam": r"\d{11}",
    "vehicle_document_number": r"[1-9]\d{10}",
    "bank_account_gb": r"\d\d-?\d\d-?\d\d \d{8}|(?i:GB\d\d ?[A-Z]{4} ?\d{4} ?\d{4} ?\d{4} ?\d\d)",
    "bank_account_ie": r"(?i:IE\d\d ?[A-Z]{4} ?\d{4} ?\d{4} ?\d{4} ?\d\d)",
    "bank_account_fr": r"(?i:FR\d\d ?\d{4} ?\d{4} ?\d{2}[A-Z0-9]{2} ?[A-Z0-9]{4} ?[A-Z0-9]{4} ?[A-Z0-9]\d\d)",
    "bank_account_be": r"(?i:BE\d\d ?\d{4} ?\d{4} ?\d{4})",
    "bank_account_ch": r"(?i:CH\d\d ?\d{4} ?\d{4} ?\d{4} ?\d{4} ?\d)",
    "bank_account_es": r"(?i:ES\d\d ?\d{4} ?\d{4} ?\d{4} ?\d{4} ?\d{4})",
    "bank_account_de": r"(?i:DE\d\d ?\d{4} ?\d{4} ?\d{4} ?\d{4} ?\d\d)",
    "bank_account_at": r"(?i:AT\d\d ?\d{4} ?\d{4} ?\d{4} ?\d{4})",
    "bank_account_it": r"(?i:IT\d\d ?[A-Z]\d{3} ?\d{4} ?\d{4} ?\d{4} ?\d{4} ?\d{3})",
    "bank_account_pt": r"(?i:PT50 ?\d{4} ?\d{4} ?\d{4} ?\d{4} ?\d{4} ?\d)",
    "bank_account_mx": r"\d{18}",
    "bank_account_ar": r"\d{22}",
    "bank_account_co": r"\d{10,11}",
    "bank_account_us": r"\d{9}( / | )\d{8,12}|\d{8,12}",
    "bank_account_au": r"\d{3}-?\d{3} \d{6,9}",
    "bank_account_ca": r"\d{5}[- ]\d{3}[- ]\d{7,12}",
    "iban_other_country": r"(?i:NL\d\d ?[A-Z]{4} ?\d{4} ?\d{4} ?\d\d|LU\d\d ?\d{4} ?\d{4} ?\d{4} ?\d{4})",
    "cheque_code_line": r"⑆\d{9}⑆ \d{12}⑈ \d{4}",
    "payment_card_number": r"\d{4}([- ]?)\d{4}\1\d{4}\1\d{4}|3[47]\d\d[- ]?\d{6}[- ]?\d{5}",
    "card_track_data": r"%B\d{16}\^[A-Z ]+/[A-Z ]+\^\d{23}\?|;\d{16}=\d{20}\?",
    "card_security_code": r"\d{3,4}",
    "eth_address": r"0x[0-9a-f]{40}",
    "btc_address": r"[13][1-9A-HJ-NP-Za-km-z]{25,34}|bc1q[02-9ac-hj-np-z]{38}",
    "crypto_extended_public_key": r"xpub[1-9A-HJ-NP-Za-km-z]{107}",
    "bic_swift": r"[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?",
    "us_aba_routing_number": r"\d{9}",
    "bank_branch_code": r"\d\d([- ]?)\d\d\1\d\d|\d{3}-?\d{3}|\d{8}|\d{3} \d{3} \d\d|\d{3,5}|\d{5}( / |/| |-)\d{3,5}|\d{4}[ -]\d{4}|\d{3} / \d{4}(-\d)?",
    "us_ein": r"\d\d-?\d{7}",
    "lei": r"[A-Z0-9]{18}\d\d",
    "ch_uid": r"CHE-\d{3}\.\d{3}\.\d{3}( MWST| TVA)?",
    "at_company_numbers": r"ATU\d{8}|FN \d{4,6} ?[a-z]",
    "br_cnpj": r"[A-Z0-9]{2}\.[A-Z0-9]{3}\.[A-Z0-9]{3}/[A-Z0-9]{4}-\d\d|[A-Z0-9]{12}\d\d",
    "mx_rfc_company": r"[A-Z]{3}\d{6}[A-Z0-9]{3}",
    "tracking_number": r"[A-Z]{2}\d{9}[A-Z]{2}|1Z[0-9A-Z]{15}\d",
    "flight_booking_reference": r"[A-HJKMNP-Z2-9]{6}",
    "au_usi": r"(?!\d{10})[A-HJ-NP-Z2-9]{10}",
    "us_dod_id": r"\d{10}",
    "gb_upn_uln": r"[A-HJ-NP-RT-Z]\d{12}|[1-9]\d{9}",
    "ca_oen_pen": r"[1-9]\d{8}",
    "prisoner_or_booking_number": r"\d{5}-\d{3}",
    "court_case_number": r"[1-9]:\d\d-(cv|cr|mj|mc|bk)-\d{5}(-[A-Z]{2,3})?|\d{1,2} [A-Z][A-Za-z]? \d{1,4}/\d\d|\d\d/\d{5}|[1-9]\d{0,3}/\d\d\.\d[A-Z0-9]{5}(\.[A-Z]\d)?"
                         r"|[1-9]\d{0,3}/20\d\d(-[IVX]+)?|([CT][-‑])?[1-9]\d{0,2}/\d\d",
    "case_citation": r".+, (ECLI:)?EU:[CT]:(19|20)\d\d:\d{1,3}, .+|.+, ECLI:(DE|FR|ES|PT):[A-Z]+:20\d\d:[A-Za-z0-9.]+(, Rn\. \d+)?",
    "br_cnj_case_number": r"\d{7}-\d\d\.\d{4}\.[458]\.\d\d\.\d{4}",
    "co_radicado": r"\d{5}-\d\d-\d\d-\d{3}-\d{4}-\d{5}-\d\d|\d{23}",
    "fr_pdl_pce": r"\d{14}|\d{12}",
    "be_ean_supply_point": r"54\d{16}",
    "es_cups": r"ES\d{16}[A-Z]{2}(\d[FPRCXYZ])?|ES( \d{4}){4} [A-Z]{2}",
    "it_pod_pdr": r"IT\d{3}E\d{8}|\d{14}",
    "de_malo_zaehlpunkt": r"[1-9]\d{10}",
    "ie_mprn_gprn": r"10\d{9}|[1-9]\d{6}",
    "au_nmi": r"\d{10,11}",
    "ch_messpunkt": r"CH\d{11}[A-Z0-9]{20}",
    "land_register_reference": r"\d{7} ?[A-Z]{2}\d{4}[A-Z] ?\d{4} ?[A-Z]{2}|CH\d{12}",
    "animal_microchip_number": r"\d{15}",
    # label space v2, package records-bank
    "biometric_enrolment_or_file_number": r"20\d\d/\d{6}|AF-20\d\d-0\d{5}|[1-9]\d{8}|[A-Z]{2}[1-9]\d{7}|VE-\d{8}|VE\d\d-[1-9]\d{5}|VP[1-9]\d{8}|(IR|PV)-\d{7}|BE\d\d-[1-9]\d{5}",
    "biometric_template_encoded_short": r"[A-Za-z0-9+/]{22,64}={0,2}|[0-9a-f]{32,48}",
    "rail_or_bus_ticket_number": r"[1-9]\d{8,11}|[A-HJKMNP-Z2-9]{8}",
    "account_or_user_id_uuid": UUID_V4 + r"|[0-9a-f]{24}|[0-9a-f]{32}",
    "loan_or_credit_account_number": r"\d{8,12}|[1-9]\d{5,6}-\d{3,4}|[1-9]\d\d/\d{7}|[1-9]\d{3}-\d{6}",
    "eticket_number": r"\d{3}[- ]?\d{10}",
    "travel_booking_reference": r"[A-Z]{6}|[1-9]\d{9}|RES-\d{7,8}",
}


# ---------- every entity type has a maker, and makers.serves() tells where it works ----------

def test_every_entity_type_of_the_classes_has_a_maker():
    # 114 of label space v1, the 5 new types of package records-bank, the two travel types that were planned, and the citation of a
    # court decision (package legal-dates)
    assert len(IDS) == 122
    assert set(registry_finance.FORMS) == set(IDS)
    assert set(IDS) <= set(makers.MAKERS)


def test_every_verified_format_has_a_form():
    for entity_type_id in IDS:
        verified = {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_type_id)}
        assert set(registry_finance.FORMS[entity_type_id]) == verified, entity_type_id


def test_the_served_countries_are_the_expected_ones():
    assert not set(NOT_SERVED) - set(IDS)
    for entity_type_id in IDS:
        assert set(served(entity_type_id)) == set(countries_of(entity_type_id)) - NOT_SERVED.get(entity_type_id, set()), entity_type_id
        assert served(entity_type_id), entity_type_id


def test_a_document_has_the_language_of_its_country():
    for entity_type_id in IDS:
        for country in taxonomy.COUNTRY_KEYS:
            assert not [language for language in LANGUAGES if language != LANGUAGE[country] and makers.serves(entity_type_id, country, language)]


@pytest.mark.parametrize("entity_type_id", IDS)
def test_make_raises_where_serves_is_false(entity_type_id):
    rng = random.Random(3)
    for country in set(taxonomy.COUNTRY_KEYS) - set(served(entity_type_id)):
        with pytest.raises(ValueError, match="not served"):
            makers.make(entity_type_id, rng, context(rng, country))
    country = served(entity_type_id)[0]
    with pytest.raises(ValueError, match="not served"):
        makers.make(entity_type_id, rng, Context("fr" if LANGUAGE[country] != "fr" else "de", country, "prose", person(rng, country), POOLS[country], TODAY))


def test_a_document_uses_the_formats_of_its_language_and_country():
    def usable(entity_type_id: str, country: str) -> set[str]:
        return set(registry_finance.formats_of(entity_type_id, country, LANGUAGE[country]))

    assert usable("customer_number", "FR") == {"fr"} and usable("customer_number", "CH_DE") == {"de"} and not usable("customer_number", "BR")
    assert usable("meter_serial_number", "US") == {"generic"} and usable("meter_serial_number", "DE") == {"DE", "generic"}
    assert usable("meter_serial_number", "FR") == {"fr", "generic"}
    assert usable("insurance_policy_number", "GB") == {"green card number"} and usable("insurance_policy_number", "ES") == {"es", "green card number"}
    assert usable("insurance_policy_number", "MX") == {"es"} and not usable("insurance_policy_number", "US")
    assert usable("card_security_code", "DE") == {"3 digits", "Amex, 4 digits"} and "fr" in usable("card_security_code", "FR")
    assert usable("employee_number", "AR") == {"AR"} and usable("employee_number", "BR") == {"pt"}
    assert "English month" in usable("card_expiry_date", "IE") and "English month" not in usable("card_expiry_date", "IT")
    assert "NEQ, 10 digits" in usable("ca_bn_neq", "QC") and "NEQ, 10 digits" not in usable("ca_bn_neq", "CA")
    assert usable("membership_or_loyalty_number", "AR") - usable("membership_or_loyalty_number", "ES") == {"AR SUBE transport card, 16 digits"}


# ---------- the draws ----------

@pytest.mark.parametrize("entity_type_id", IDS)
def test_draws_follow_the_formats_of_the_country(entity_type_id):
    reserved = set(taxonomy.NEVER_LABELLED_CONSTANTS + taxonomy.NEVER_LABELLED_ADDRESSES)
    for country in served(entity_type_id):
        made = values(entity_type_id, country)
        assert len(made) == DRAWS
        assert {one.format for one in made} <= descriptions(entity_type_id, country), country
        assert not {one.value for one in made} & reserved
        usable = registry_finance.formats_of(entity_type_id, country, LANGUAGE[country])
        assert len({one.format for one in made}) >= min(2, len(usable)), f"{country}: one format only"


@pytest.mark.parametrize("entity_type_id", sorted(set(IDS) & (set(CHECKS) | set(EXTRA_CHECKS))))
def test_draws_pass_the_check_rule(entity_type_id):
    checks = [table[entity_type_id] for table in (CHECKS, EXTRA_CHECKS) if entity_type_id in table]
    for country in served(entity_type_id):
        results = [check(one.format, one.value) for one in values(entity_type_id, country) for check in checks]
        assert not [one for one in results if one is False], country
        assert any(results), f"{country}: no value was checked"


@pytest.mark.parametrize("entity_type_id", sorted(EXTRA_CHECKS))
def test_extra_checks_agree_with_the_taxonomy_examples(entity_type_id):
    examples = [(taxonomy.description_of(form), taxonomy.spans_of(form)[0]) for form in taxonomy.verified_formats(entity_type_id)]
    results = {example: EXTRA_CHECKS[entity_type_id](description, example) for description, example in examples}
    assert not [example for example, result in results.items() if result is False]
    assert any(results.values())


def test_extra_checks_reject_wrong_values():
    assert not french_rib("FR76 2717 3531 8423 2217 7425 208") and not spanish_ccc("ES57 2084 9953 1195 9893 2803")
    assert not italian_cin("IT90 M018 4359 4380 0000 1800 534") and not portuguese_nib("PT50 0010 0147 8460 0157 6114 3")
    assert not belgian_account("BE87 2647 2554 1895") and not argentine_cbu("0174830420118114866910") and not renavam("76184301697")
    assert not upn("C801200005001") and not gb_vat("GB 370 1596 03") and not spanish_cif("B91440637") and not mexican_rfc_company("TLA9903154K9")
    assert not german_ust_idnr("DE947779498") and not mpan("12 0077 2837 831") and not swiss_qr_reference("11 39309 55972 97926 22439 33289")
    assert not bech32("bc1qszcwlfuajdsewnndkl2n6dfktff062rtkpr74p")


@pytest.mark.parametrize("entity_type_id", sorted(SHAPES))
def test_draws_have_the_shape_of_the_entity_type(entity_type_id):
    for country in served(entity_type_id):
        wrong = [one.value for one in values(entity_type_id, country) if not re.fullmatch(SHAPES[entity_type_id], one.value)]
        assert not wrong, f"{country}: {wrong[:3]}"


@pytest.mark.parametrize("entity_type_id", IDS)
def test_draws_are_the_same_for_the_same_seed(entity_type_id):
    country = served(entity_type_id)[0]
    draws.cache_clear()
    first, other_seed = values(entity_type_id, country), [made for _, made in draws(entity_type_id, country, 8)]
    draws.cache_clear()
    assert values(entity_type_id, country) == first
    assert other_seed != first


@pytest.mark.parametrize("entity_type_id", IDS)
def test_draws_are_varied(entity_type_id):
    for country in served(entity_type_id):
        assert len({one.value for one in values(entity_type_id, country)}) >= 50, country


def test_no_start_is_a_tell_unless_the_real_format_has_it():
    """The share of the most common first 3 characters among all values of an entity type is above one half only where the real format has that start."""
    above = {}
    for entity_type_id in IDS:
        starts = collections.Counter(one.value[:3] for country in served(entity_type_id) for one in values(entity_type_id, country))
        start, count = starts.most_common(1)[0]
        if count > starts.total() / 2:
            above[entity_type_id] = start
    assert set(above) == set(KNOWN_PREFIXES), above


@pytest.mark.parametrize("entity_type_id, country, forms", [
    ("bank_account_de", "DE", (r"DE\d\d( \d{4}){4} \d\d", r"DE\d{20}", r"de\d{20}")),
    ("bank_account_it", "IT", (r"IT\d\d [A-Z]\d{3}.*", r"IT\d\d[A-Z]\d{22}", r"it\d\d[a-z]\d{22}")),
    ("payment_card_number", "US", (r"\d{4}( \d{4}){3}", r"\d{4}(-\d{4}){3}", r"\d{16}", r"\d{4} \d{6} \d{5}")),
    ("plate_fr", "FR", (r"[A-Z]{2}-\d{3}-[A-Z]{2}", r"[A-Z]{2} \d{3} [A-Z]{2}", r"[A-Z]{2}\d{3}[A-Z]{2}")),
    ("fr_siren_siret_tva", "FR", (r"\d{3} \d{3} \d{3}", r"\d{9}", r"\d{14}", r"FR\d{11}", r"FR \d\d \d{9}", r"RCS .+ [AB] \d{3} \d{3} \d{3}")),
    ("br_cnpj", "BR", (r"\d\d\.\d{3}\.\d{3}/\d{4}-\d\d", r"\d{14}", r".*[A-Z].*")),
    ("ar_cuit_company", "AR", (r"3[034]-\d{8}-\d", r"3[034]\d{9}")),
    ("meeting_id", "GB", (r"\d{3} \d{3,4} \d{3,4}", r"\d{9,11}", r"[a-z]{3}-[a-z]{4}-[a-z]{3}")),
    ("card_last_digits", "ES", (r"[*•]{4}( [*•]{4}){2} \d{4}", r"\d{4}", r"(?i:x{4}-x{4}-x{4}-\d{4})", r"\d{6}[*X]{6}\d{4}")),
    ("staff_badge_number", "US", (r"\d{6}", r"\d{4}:\d{5}", r"[0-9A-F]{2}(:[0-9A-F]{2}){3,6}", r"[0-9a-f]{8}|[0-9a-f]{14}")),
    ("membership_or_loyalty_number", "DE", (r"7081( \d{4}){3}", r"7081\d{12}", r"\d{9,12}")),
    ("es_cups", "ES", (r"ES\d{16}[A-Z]{2}", r"ES( \d{4}){4} [A-Z]{2}", r"ES\d{16}[A-Z]{2}\d[FPRCXYZ]")),
    ("land_register_reference", "ES", (r"\d{7} \S{7} \d{4} [A-Z]{2}", r"\S{20}")),
])
def test_values_come_in_the_surface_forms_people_write(entity_type_id, country, forms):
    written = [one.value for one in values(entity_type_id, country)]
    for form in forms:
        assert any(re.fullmatch(form, value) for value in written), form


# ---------- cue, carrier, pieces and insert ----------

@pytest.mark.parametrize("entity_type_id", IDS)
def test_every_value_has_the_cue_and_the_carrier_of_its_layout(entity_type_id):
    entity_type = taxonomy.ENTITY[entity_type_id]
    for country in served(entity_type_id):
        without_cue = 0
        for one, made in draws(entity_type_id, country):
            form = registry_finance.FORMS[entity_type_id][made.format]
            placed = entity_type.match == "placed_occurrence" or len(made.value) < taxonomy.MIN_FREE_MATCH_LENGTH
            cues = registry_finance.PHRASES[form.phrases][one.lang] if form.phrases else labels_of(entity_type_id, made, one)  # in a sentence
            if one.field or one.cell:
                assert made.cue in labels_of(entity_type_id, made, one), (country, made)
                assert made.text == (f"{made.cue}{' :' if one.lang == 'fr' else ':'} {made.value}" if placed else made.value), (country, made)
            elif form.syntax and (one.layout in registry_finance.SYNTAX_LAYOUTS or entity_type.match == "placed_occurrence"):
                assert made.text != made.value and made.text.startswith(made.cue) and made.text[:made.start].rstrip("=: ") == made.cue, (country, made)
            elif placed:
                assert made.text == f"{made.cue} {made.value}", (country, made)
                assert made.cue in cues, (country, made)
            else:
                assert made.text == made.value and (not made.cue or made.cue in cues), (country, made)
                assert not registry_finance.KEY_NAME.fullmatch(made.cue), (country, made)
            assert made.cue or entity_type.evidence == "shape", (country, made)
            without_cue += not made.cue
        if entity_type.evidence == "shape" and entity_type.match == "every_occurrence":
            assert DRAWS // 8 < without_cue < DRAWS // 2, country  # about half of the sentences, and no field or cell


def test_the_labels_of_a_form_are_complete():
    for entity_type_id, forms in registry_finance.FORMS.items():
        for description, form in forms.items():
            for language, labels in (form.labels or {}).items():
                assert language in LANGUAGES and len(set(labels)) == len(labels) >= 1, (entity_type_id, description)
                assert all(label == label.strip() and not label.endswith(":") for label in labels), (entity_type_id, description)
                assert [label for label in labels if not registry_finance.KEY_NAME.fullmatch(label)], (entity_type_id, description, language)


def test_the_cue_phrases_are_complete():
    used = collections.defaultdict(set)
    for entity_type_id, forms in registry_finance.FORMS.items():
        for description, form in forms.items():
            for country in served(entity_type_id):
                if form.phrases and description in registry_finance.formats_of(entity_type_id, country, LANGUAGE[country]):
                    used[form.phrases].add(LANGUAGE[country])
    assert {name: set(by_language) for name, by_language in registry_finance.PHRASES.items()} == dict(used)
    for name, by_language in registry_finance.PHRASES.items():
        for language, phrases in by_language.items():
            assert len(set(phrases)) == len(phrases) >= 3 and all(phrase == phrase.strip() and ":" not in phrase for phrase in phrases), (name, language)
    placed = {entity_type_id for entity_type_id in IDS if taxonomy.ENTITY[entity_type_id].match == "placed_occurrence"}
    in_syntax = {"account_or_user_id_uuid", "biometric_template_encoded_short"}  # placed in the field or the path of their syntax, on every layout
    assert placed == {"study_participant_code", "card_security_code", "card_expiry_date", "card_last_digits"} | in_syntax
    assert all(form.phrases for entity_type_id in placed - in_syntax for form in registry_finance.FORMS[entity_type_id].values())
    assert all(form.syntax and not form.phrases for entity_type_id in in_syntax for form in registry_finance.FORMS[entity_type_id].values())


def test_a_us_routing_number_and_its_account_are_two_pieces():
    split = [made for _, made in draws("bank_account_us", "US") if made.format == "routing + account"]
    whole = [made for _, made in draws("bank_account_us", "US") if made.format == "labelled"]
    assert len(split) > 50 and len(whole) > 50 and not [made for made in whole if made.parts]
    for made in split:
        routing, account = makers.pieces("bank_account_us", made)
        assert (routing.label_class, routing.entity_type) == ("BANK_ROUTING_CODE", "us_aba_routing_number")
        assert (account.label_class, account.entity_type) == ("BANK_ACCOUNT", "bank_account_us")
        assert aba_routing(made.text[routing.start:routing.end]) and re.fullmatch(r"\d{8,12}", made.text[account.start:account.end])
        assert made.value == made.text[routing.start:account.end] and made.text[routing.end:account.start] in (" / ", " ")
    # every other value is one piece, but the citation of a court decision (its date, its parties, its case number: Split)
    assert {len(makers.pieces(entity_type_id, made)) for entity_type_id in IDS if entity_type_id not in ("bank_account_us", "case_citation")
            for made in values(entity_type_id, served(entity_type_id)[0])} == {1}
    assert {len(makers.pieces("case_citation", made)) for made in values("case_citation", "FR")} == {2, 3, 4}


def test_values_stand_in_the_syntax_of_a_program_on_its_layouts():
    texts = collections.defaultdict(set)
    for one, made in draws("account_or_user_id", "US") + draws("biometric_template_reference", "DE"):
        if one.layout in registry_finance.SYNTAX_LAYOUTS and made.text != made.value:
            texts[made.format].add(made.text.replace(made.value, "{}"))
    assert texts["Slack member id in a mention"] == {"<@{}>"}
    assert texts["plain"] <= {"user_id={}", "uid={}", "account_id={}", "userId={}", "user_id: {}"} and len(texts["plain"]) >= 3
    assert texts["hash in a named field"] and all(text.startswith(("face_template_hash", "fingerprint_hash", "biometric_hash")) for text in texts["hash in a named field"])
    arns = texts["AWS account id, 12 digits, in an ARN (the user name inside is USERNAME)"]
    assert arns and all(re.fullmatch(r"arn:aws:(iam::\{\}:(root|role/\w+)|s[nq]s:[a-z0-9-]+:\{\}:\w+)", arn) for arn in arns)
    assert set(texts) == {"Slack member id in a mention", "plain", "hash in a named field",
                          "AWS account id, 12 digits, in an ARN (the user name inside is USERNAME)"}


def test_values_that_a_writer_cannot_copy_are_inserted():
    inserted = {(entity_type_id, made.format) for entity_type_id in IDS for made in values(entity_type_id, served(entity_type_id)[0]) if made.insert}
    assert inserted == {("card_track_data", "track 1"), ("card_track_data", "track 2"), ("crypto_extended_public_key", "xpub + 107 characters"),
                        ("biometric_template_reference", "hash in a named field"), ("cheque_code_line", "US MICR line in OCR text"),
                        ("biometric_template_encoded_short", "base64 of 56 to 64 characters in a field that names the template")}
    # A citation of a court decision is longer and is copied all the same: the writer must read it, to name the cited case by its
    # party later in the text (decision D40, J1: "In Bidar, the Court"). An inserted value is a mark without its text for the writer.
    longest = max(len(made.value) for entity_type_id in IDS if entity_type_id != "case_citation"
                  for made in values(entity_type_id, served(entity_type_id)[0]) if not made.insert)
    assert longest <= 60 and 60 < max(len(made.value) for made in values("case_citation", "FR")) <= 200


# ---------- columns of a record set ----------

def a_column(entity_type_id: str, country: str, seed: int, layout: str = "csv", rows: int = 30) -> tuple[Made, list[Made], int]:
    """The first row of a column, the further rows for other persons of the same document, and the number of Unfit rows."""
    rng = random.Random(f"column {entity_type_id} {country} {seed}")
    first = makers.make(entity_type_id, rng, context(rng, country, layout))
    made, unfit = [], 0
    for _ in range(rows):
        row = Context(LANGUAGE[country], country, layout, person(rng, country), POOLS[country], TODAY, column={entity_type_id: first})
        try:
            made.append(makers.make(entity_type_id, rng, row))
        except makers.Unfit:
            unfit += 1
    return first, made, unfit


def shape(value: str) -> str:
    return re.sub(r"[^\W\d_]", "a", re.sub(r"\d", "9", value))


def test_the_style_names_the_way_a_value_is_written():
    style_of = registry_finance._style_of
    assert style_of("12-34-56 12345678") == "99-99-99 99999999" and style_of("GB29 NWBK 6016 1331 9268 19") == "upper [ ]" and style_of("gb29nwbk60161331926819") == "lower []"
    assert style_of("AB12 CDE") != style_of("AB12CDE") and style_of("K-4829175") != style_of("KD4829175")
    for entity_type_id in IDS[::4]:
        for country in served(entity_type_id)[:2]:
            forms = registry_finance.FORMS[entity_type_id]  # a format that names its style (track 1 of a card) has that style
            assert all(made.style == (forms[made.format].style or style_of(made.value)) for made in values(entity_type_id, country)), entity_type_id
    assert len({made.style for made in values("plate_gb", "GB")}) >= 2 and len({made.style for made in values("bank_account_gb", "GB")}) >= 3


@pytest.mark.parametrize(("entity_type_id", "country"), [
    ("plate_gb", "GB"), ("plate_fr", "FR"), ("plate_ie", "IE"), ("bank_account_gb", "GB"), ("bank_account_de", "DE"), ("bank_account_us", "US"),
    ("bank_account_fr", "FR"), ("payment_card_number", "US"), ("card_expiry_date", "IT"), ("fr_siren_siret_tva", "FR"), ("customer_number", "DE"),
    ("employee_number", "IT"), ("utility_or_telecom_account_number", "ES"), ("insurance_policy_number", "MX"), ("authority_file_number", "FR"),
    ("order_invoice_ticket_number", "FR"), ("account_or_user_id", "US"), ("staff_badge_number", "GB"), ("bank_branch_code", "GB"), ("vin", "DE"),
    ("membership_or_loyalty_number", "AU"), ("student_number", "BR"), ("tracking_number", "PT"), ("btc_address", "CH_DE")])
def test_a_further_row_of_a_column_is_written_like_the_first_row(entity_type_id, country):
    unfit_rows = 0
    for seed in range(12):
        first, made, unfit = a_column(entity_type_id, country, seed)
        unfit_rows += unfit
        assert {(one.format, one.cue, one.style) for one in made} <= {(first.format, first.cue, first.style)}
        if not any(char.isalpha() for char in first.value):
            assert {shape(one.value) for one in made} <= {shape(first.value)}
        assert len({one.value for one in made}) > len(made) / 2  # other rows, other values
    assert unfit_rows <= 0.05 * 12 * 30, unfit_rows


def test_a_column_keeps_its_cue_on_every_kind_of_layout():
    """A sentence layout (a cue phrase or no cue), a field layout and a layout that writes the syntax of a program."""
    for entity_type_id, country, layout in [("gb_company_and_vat_number", "GB", "prose"), ("card_last_digits", "FR", "letter"), ("account_or_user_id", "US", "log"),
                                            ("account_or_user_id", "DE", "chat"), ("employee_number", "AR", "email"), ("vin", "IT", "prose"),
                                            ("card_security_code", "ES", "form"), ("study_participant_code", "GB", "prose")]:
        for seed in range(8):
            first, made, _ = a_column(entity_type_id, country, seed, layout)
            assert made and {(one.format, one.cue, one.style) for one in made} == {(first.format, first.cue, first.style)}, (entity_type_id, layout)
            assert all(not first.cue or first.cue in one.text or one.text == one.value for one in made)


def test_a_format_that_does_not_fit_the_sheet_of_the_row_is_unfit_in_a_column():
    """A column of 4-digit security codes (American Express): a row whose sheet holds a Visa card has no such code."""
    rng = random.Random(8)
    amex = {"payment_card_number": makers.make("payment_card_number", rng, context(rng, "US", "csv"))}
    while not amex["payment_card_number"].format.startswith("Amex"):
        amex = {"payment_card_number": makers.make("payment_card_number", rng, context(rng, "US", "csv"))}
    first = makers.make("card_security_code", rng, context(rng, "US", "csv", amex))
    assert len(first.value) == 4
    visa = {"payment_card_number": Made("4111 1111 1111 1111", 0, 19, "Visa", "Card number")}
    with pytest.raises(makers.Unfit):
        makers.make("card_security_code", rng, Context("en", "US", "csv", person(rng, "US"), POOLS["US"], TODAY, visa, {"card_security_code": first}))
    made = makers.make("card_security_code", rng, Context("en", "US", "csv", person(rng, "US"), POOLS["US"], TODAY, amex, {"card_security_code": first}))
    assert (made.format, made.cue, made.style) == (first.format, first.cue, first.style)


def test_formats_whose_numbers_all_had_one_shape_have_several_now():
    """The tells of the first build: one length in every draw of a country."""
    for entity_type_id, country, least in [("utility_or_telecom_account_number", "US", 4), ("utility_or_telecom_account_number", "ES", 4),
                                           ("insurance_policy_number", "MX", 3), ("employee_number", "IT", 3), ("authority_file_number", "FR", 2)]:
        lengths = collections.Counter(len(alnum(made.value)) for made in values(entity_type_id, country))
        assert len(lengths) >= least and max(lengths.values()) < 0.8 * DRAWS, (entity_type_id, country, lengths)


# ---------- values that agree with the other values of the sheet ----------

def test_the_source_types_are_registered():
    for entity_type_id, sources in registry_finance.AFTER.items():
        assert makers.AFTER[entity_type_id] == sources and set(sources) <= set(taxonomy.ENTITY), entity_type_id
    assert not [entity_type_id for entity_type_id in IDS if entity_type_id in makers.AFTER and entity_type_id not in registry_finance.AFTER]


# Values of the source types that other modules make: written here, so that these tests need the makers of this module only.
OTHER_SOURCES = {
    "phone_de": ("+49 170 4829175", "0170 4829175", "0049 30 48291756"), "phone_fr": ("+33 6 48 29 17 56", "06 48 29 17 56", "07.48.29.17.56"),
    "phone_us": ("614-482-9175 x204", "(504) 227-2419 ext. 642", "415-235-7715"),
    "us_ssn": ("729-29-7058", "729297058", "729 29 7058"), "br_cpf": ("745.951.422-50", "74595142250"),
    "email_address_personal": ("ginevra.bellandi@posta-esempio.it", "g.bellandi87@libero.it"),
    "email_address_work": ("gbellandi@studio-rossi.example", "amministrazione@ditta.example"),
}


def with_sheet(entity_type_id: str, country: str, sources: tuple[str, ...], count: int = 150, layout: str = "form"):
    """Draws of an entity type for sheets that already hold values of the source types: (the sheet values, the new value)."""
    rng = random.Random(f"{entity_type_id} {country} sheet")
    for _ in range(count):
        sheet = {}
        for source in sources:
            written = makers.whole(rng.choice(OTHER_SOURCES[source]), "written in the test") if source in OTHER_SOURCES else None
            sheet[source] = written or makers.make(source, rng, context(rng, country, layout))
        yield sheet, makers.make(entity_type_id, rng, context(rng, country, layout, sheet))


def only_digits(text: str) -> str:
    return "".join(char for char in text if char.isdigit())


def test_the_last_digits_are_those_of_the_card_of_the_sheet():
    formats = set()
    for sheet, made in with_sheet("card_last_digits", "FR", ("payment_card_number",)):
        pan = only_digits(sheet["payment_card_number"].value)
        assert only_digits(made.value)[-4:] == pan[-4:], made
        if made.format == "first six and last four":
            assert made.value[:6] == pan[:6] and len(made.value) == len(pan)
        formats.add(made.format)
    assert formats == {"masked", "phrase", "X form", "first six and last four"}


def test_the_security_code_and_the_track_agree_with_the_card_of_the_sheet():
    lengths = collections.Counter()
    for sheet, made in with_sheet("card_security_code", "US", ("payment_card_number",), 300):
        amex = re.fullmatch(r"3[47]\d{13}", only_digits(sheet["payment_card_number"].value)) is not None
        assert len(made.value) == (4 if amex else 3) and (made.format == "Amex, 4 digits") == amex, (sheet, made)
        lengths[len(made.value)] += 1
    assert lengths[3] > 100 and lengths[4] > 10
    months = {name[:3]: number for number, name in enumerate(registry_finance.ENGLISH_MONTHS, 1)}
    for sheet, made in with_sheet("card_track_data", "GB", ("payment_card_number", "card_expiry_date")):
        expiry = sheet["card_expiry_date"]
        if expiry.format == "English month":
            month, year = months[expiry.value[:3]], int(expiry.value[-2:])
        else:
            month, year = int(only_digits(expiry.value)[:2]), int(only_digits(expiry.value)[-2:])
        pan = only_digits(sheet["payment_card_number"].value)
        assert made.value.startswith((f"%B{pan}^", f";{pan}=")) and f"{year:02d}{month:02d}" == re.split(r"[\^=]", made.value)[-1][:4], (sheet, made)


def test_masked_values_are_cut_from_the_values_of_the_sheet():
    for sheet, made in with_sheet("masked_account_or_id", "DE", ("bank_account_de", "phone_de")):
        account, phone = alnum(sheet["bank_account_de"].value).upper(), only_digits(sheet["phone_de"].value)
        if made.format == "IBAN":
            assert alnum(made.value)[:4] == account[:4] and alnum(made.value)[-4:] == account[-4:] and len(alnum(made.value)) + made.value.count("*") == 22
        else:
            assert made.format == "phone" and only_digits(made.value)[-2:] == phone[-2:], (sheet, made)
    national = collections.Counter()  # an account in its national form: the masked IBAN ends as the account does
    for sheet, made in with_sheet("masked_account_or_id", "GB", ("bank_account_gb",), 300):
        if made.format == "IBAN" and sheet["bank_account_gb"].format == "sort code + account":
            national["GB"] += 1
            assert alnum(made.value)[-4:] == only_digits(sheet["bank_account_gb"].value)[-4:], (sheet, made)
    for sheet, made in with_sheet("masked_account_or_id", "BR", ("bank_account_br",), 300):
        if made.format == "IBAN" and sheet["bank_account_br"].format == "agência + conta":
            national["BR"] += 1
            assert alnum(made.value)[-4:-2] == alnum(sheet["bank_account_br"].value)[-2:].upper().replace("X", "0"), (sheet, made)
    assert min(national["GB"], national["BR"]) > 20
    shown = collections.Counter()  # an extension is no part of the masked number
    for sheet, made in with_sheet("masked_account_or_id", "US", ("phone_us",), 300):
        if made.format == "phone":
            number = sheet["phone_us"].value.split(" x")[0].split(" ext")[0]
            shown[made.value[-2:] == only_digits(number)[-2:]] += 1
    assert shown[True] > 50 and not shown[False]
    for sheet, made in with_sheet("masked_account_or_id", "US", ("us_ssn",)):
        assert made.format != "SSN" or made.value[-4:] == only_digits(sheet["us_ssn"].value)[-4:]
    for sheet, made in with_sheet("masked_account_or_id", "BR", ("br_cpf",)):
        assert made.format != "CPF in a public document" or only_digits(made.value) == only_digits(sheet["br_cpf"].value)[3:9]
    for sheet, made in with_sheet("masked_account_or_id", "FR", ("phone_fr",)):
        if made.format == "phone" and re.fullmatch(r"(\+33 |0)\d \*\*.*", made.value):
            assert only_digits(made.value).removeprefix("33").removeprefix("0")[0] == only_digits(sheet["phone_fr"].value).removeprefix("33").removeprefix("0")[0]
    for source in ("email_address_personal", "email_address_work"):
        for sheet, made in with_sheet("masked_email_or_name", "IT", (source,)):
            local, _, domain = sheet[source].value.rpartition("@")
            assert made.format == "name" or (made.value[0] == local[0] and made.value.endswith("@" + domain)), (sheet, made)
            assert made.format != "first letter and domain" or made.value.split("@")[0][-1] == local[-1]


def test_bank_codes_are_those_of_the_account_of_the_sheet():
    for sheet, made in with_sheet("bank_account_us", "US", ("us_aba_routing_number",)):
        assert made.format == "labelled" or made.value.startswith(sheet["us_aba_routing_number"].value)
    for sheet, made in with_sheet("cheque_code_line", "US", ("us_aba_routing_number", "bank_account_us")):
        account = sheet["bank_account_us"]
        number = only_digits(account.value)[9:] if account.parts else account.value
        assert made.value.startswith(f"⑆{sheet['us_aba_routing_number'].value}⑆ {number.zfill(12)}⑈"), (sheet, made)
    with_routing = 0  # the sheet holds only the account, written with its routing number: the cheque keeps that routing number
    for sheet, made in with_sheet("cheque_code_line", "US", ("bank_account_us",)):
        account = sheet["bank_account_us"]
        if account.parts:
            with_routing += 1
            assert made.value.startswith(f"⑆{only_digits(account.value)[:9]}⑆ {only_digits(account.value)[9:].zfill(12)}⑈"), (sheet, made)
    assert with_routing > 20
    cuts = {"GB": (8, 14), "IE": (8, 14), "DE": (4, 12), "AT": (4, 9), "FR": (4, 14), "ES": (4, 12), "IT": (5, 15), "CH_DE": (4, 9)}
    for country, (start, end) in cuts.items():
        account_type = f"bank_account_{country[:2].lower()}"
        for sheet, made in with_sheet("bank_branch_code", country, (account_type,), 60):
            account = alnum(sheet[account_type].value).upper()
            code = account[start:end] if iban(account) else account[:6]
            assert alnum(made.value) == (code.lstrip("0") if country == "CH_DE" else code), (sheet, made)
    for country, size in (("AU", 6), ("CA", 8)):
        account_type = f"bank_account_{country.lower()}"
        assert all(only_digits(made.value) == only_digits(sheet[account_type].value)[:size] for sheet, made in with_sheet("bank_branch_code", country, (account_type,), 60))
    agreeing = [made.value.endswith("/ " + re.search(r"\d{4}(-\d)?", sheet["bank_account_br"].value).group())
                for sheet, made in with_sheet("bank_branch_code", "BR", ("bank_account_br",)) if sheet["bank_account_br"].format == "agência + conta"]
    assert len(agreeing) > 100 and all(agreeing)
    in_iban = [made.value.endswith("/ " + alnum(sheet["bank_account_br"].value)[13:17])
               for sheet, made in with_sheet("bank_branch_code", "BR", ("bank_account_br",), 600) if sheet["bank_account_br"].format.startswith("IBAN")]
    assert len(in_iban) > 20 and all(in_iban)


def test_the_creditor_identifier_holds_the_company_number_of_the_sheet():
    for country, source in (("ES", "es_cif"), ("BE", "be_bce_number")):
        for sheet, made in with_sheet("sepa_creditor_identifier", country, (source,), 60):
            assert made.value[7:] == alnum(sheet[source].value).removeprefix(country) and CHECKS["sepa_creditor_identifier"](made.format, made.value)


# ---------- values that agree with the person and the date of the document ----------

def fixed_context(country: str, layout: str = "prose") -> Context:
    someone = Person("María José", "Núñez-Ortega", "F", datetime.date(1987, 3, 14), POOLS[country]["place"][0])
    return Context(LANGUAGE[country], country, layout, someone, POOLS[country], TODAY)


def fixed_draws(entity_type_id: str, country: str, count: int = 200) -> list[Made]:
    rng = random.Random(5)
    return [makers.make(entity_type_id, rng, fixed_context(country)) for _ in range(count)]


def months_after_today(year: int, month: int) -> int:
    return (year - TODAY.year) * 12 + month - TODAY.month


def test_card_expiry_is_one_to_five_years_after_the_document():
    months = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    for one in values("card_expiry_date", "US") + values("card_expiry_date", "DE"):
        if one.format == "English month":
            name, year = one.value.split()
            month, year = months[name[:3].lower()], int(year)
        else:
            month, year = int(one.value[:2]), int(one.value[-2:]) + 2000
        assert 1 <= month <= 12 and 12 <= months_after_today(year, month) <= 60, one.value
    assert "English month" not in {one.format for one in values("card_expiry_date", "DE")}


def test_track_data_holds_the_name_of_the_person_and_a_valid_expiry():
    for one in fixed_draws("card_track_data", "ES"):
        if one.format == "track 1":
            assert one.value.split("^")[1] == "NUNEZ ORTEGA/MARIA JOSE"
        expiry = one.value.split("^")[2][:4] if one.format == "track 1" else one.value.split("=")[1][:4]
        assert 12 <= months_after_today(2000 + int(expiry[:2]), int(expiry[2:])) <= 60


def test_names_of_wallets_and_masked_values_come_from_the_person():
    handles = {"mariajose", "mariajosenunezortega", "mnunezortega", "mariajose87"}
    for one in fixed_draws("crypto_name_alias", "ES"):
        assert re.split(r"[.@]", one.value)[0] in handles, one.value
    for one in fixed_draws("masked_email_or_name", "ES"):
        if one.format == "name":
            assert one.value in ("M*** N***", "M********* N***********")
        else:
            local, domain = one.value.split("@")
            assert re.fullmatch(r"m(\*{3,5}|(…|\.\.\.)[ae7])", local) and domain in POOLS["ES"]["email_domain"], one.value


def test_register_and_school_numbers_agree_with_the_birth_date():
    assert all(one.value.endswith("/1987") for one in fixed_draws("civil_registry_record_number", "DE"))
    assert {one.value[8:10] for one in fixed_draws("gb_upn_uln", "GB") if one.format.startswith("UPN")} == {"91", "92"}  # the number is given at the age of 4 or 5
    years = {int(one.value[:4]) for one in fixed_draws("student_number", "BR") if one.format == "BR RA"}
    assert years and min(years) >= TODAY.year - 6 and max(years) <= TODAY.year
    applications = {int(one.value[:2]) for one in fixed_draws("student_number", "IE") if one.format.startswith("IE CAO")}
    assert applications and applications <= set(range(20, 27))


def test_dated_values_are_not_after_the_document():
    for one in values("plate_gb", "GB"):
        if one.format.startswith("since 2001"):
            assert int(one.value[2:4]) in {*range(2, 27), *range(51, 77)}, one.value
    assert all(int(re.match(r"\d\d", one.value).group()) <= 26 for one in values("plate_ie", "IE") if one.format.startswith("year"))
    for entity_type_id, country in (("insurance_claim_number", "IT"), ("authority_file_number", "FR"), ("order_invoice_ticket_number", "FR")):
        years = {int(year) for one in values(entity_type_id, country) for year in re.findall(r"(?<!\d)20\d\d(?!\d)", one.value)}
        assert years and years <= {2024, 2025, 2026}, entity_type_id
    filed = {int(only_digits(one.value)[12:16]) for one in values("co_radicado", "CO")} | {int(one.value.split(".")[1]) for one in values("br_cnj_case_number", "BR")}
    assert max(filed) == 2026 and min(filed) >= 2014
    starts = {one.value[:4] for one in values("insurance_claim_number", "US")}
    assert {"2024", "2025", "2026"} < starts  # dated numbers, and numbers that do not start with the year
    assert all(one.value[3:5] <= "26" or one.value[3:5] >= "50" for one in values("mx_rfc_company", "MX"))
    assert {one.value.split("/")[-1] for one in values("court_case_number", "DE") if one.format.startswith("DE,")} <= {f"{year}" for year in range(21, 27)}


def test_codes_agree_with_the_country():
    assert {one.value[4:6] for one in values("bic_swift", "CH_FR")} == {"CH"} and {one.value[4:6] for one in values("bic_swift", "QC")} == {"CA"}
    assert {one.value[-2:] for one in values("tracking_number", "PT") if "S10" in one.format} == {"PT"}
    assert {one.value[:2] for one in values("sepa_creditor_identifier", "AT")} == {"AT"}
    assert {one.value[-4:] for one in values("ch_uid", "CH_FR") if one.format == "with VAT suffix"} == {" TVA"}
    assert {one.value[:2] for one in values("plate_ch", "CH_FR")} <= {"VD", "GE", "NE", "FR", "VS", "JU", "BE"}
    assert all(one.value.startswith("9") for one in values("bank_branch_code", "IE"))
    steam = [int(one.value) - 76561197960265728 for one in values("account_or_user_id", "US") if one.format.startswith("SteamID64")]
    assert steam and all(0 < account < 2 ** 32 for account in steam)
    chips = {one.value[:3] for one in values("animal_microchip_number", "FR")}
    assert "250" in chips and all(start == "250" or 900 <= int(start) <= 998 for start in chips)
    references = [one.value for one in values("transaction_reference", "AU") if "BPAY" in one.format]
    assert references and all(luhn(reference) and 6 <= len(reference) <= 12 for reference in references)  # the check digit of the maker is the Luhn digit


# ---------- agreement with the document: label style, domain, age ----------

def document_of(domain: str) -> str:
    """The id of a document type of the domain."""
    return next(document.id for document in taxonomy.DOCUMENT_TYPES if document.domain == domain)


def in_document(rng: random.Random, country: str, layout: str = "form", **fields) -> Context:
    one = context(rng, country, layout)
    return Context(one.lang, country, layout, one.person, one.pools, TODAY, **fields)


def aged(one: Context, years: int) -> Context:
    """The context with a person who had the birthday of this age one day before the date of the document."""
    person = one.person
    birth = TODAY.replace(year=TODAY.year - years) - datetime.timedelta(days=1)
    return Context(one.lang, one.country, one.layout, Person(person.given, person.family, person.sex, birth, person.birth_place), one.pools, TODAY,
                   one.values, one.column, one.document_type, one.label_style)


def fits_style(cue: str, style: str) -> bool:
    """True if a field label is written in a label style: a key with underscores, a key with capitals inside, or for "words" no key."""
    keys = {"snake": r"[a-z0-9]+(_[a-z0-9]+)*", "camel": r"[a-z0-9]+([A-Z][a-z0-9]*)*"}
    return makers.KEY_LABEL.fullmatch(cue) is None if style == "words" else re.fullmatch(keys[style], cue) is not None


@pytest.mark.parametrize("style", makers.LABEL_STYLES)
def test_every_field_label_is_written_in_the_label_style_of_the_sheet(style):
    """A value whose label lists hold no key of the key language of the sheet is Unfit (D18, common.labels_for): never a key of the other
    language. Measured after the D18 change of common.py: 2.6% of the draws on a sheet with keys of the document language."""
    wrong, pairs, draws, no_key = [], 0, 0, 0
    for entity_type_id in IDS:
        for country in served(entity_type_id):
            pairs += 1
            for layout in ("form", "json"):
                rng = random.Random(f"style {style} {entity_type_id} {country} {layout}")
                for _ in range(200):
                    draws += 1
                    try:
                        made = makers.make(entity_type_id, rng, in_document(rng, country, layout, label_style=style))
                    except makers.Unfit:
                        no_key += 1
                        continue
                    if not fits_style(made.cue, style):
                        wrong.append((entity_type_id, country, layout, made.cue))
    assert pairs > 500 and not wrong, f"{len(wrong)} cues are not written in the style {style}: {wrong[:8]}"
    assert no_key < (0.08 * draws if style != "words" else 1), (style, no_key, draws)


def test_a_sentence_takes_a_label_of_the_style_too():
    rng = random.Random(2)
    cues = {makers.make("lei", rng, in_document(rng, "DE", "prose", label_style="snake")).cue for _ in range(60)}
    assert cues - {""} and all(fits_style(cue, "snake") for cue in cues - {""}), cues


def formats_in(entity_type_id: str, country: str, domain: str, count: int = 300, age: int | None = None) -> collections.Counter:
    """The formats of the values of a type in a document of a domain ("" for none); the key "Unfit" counts the draws without a value."""
    rng, found = random.Random(f"domain {entity_type_id} {country} {domain} {age}"), collections.Counter()
    for _ in range(count):
        one = in_document(rng, country, document_type=document_of(domain) if domain else "")
        try:
            found[makers.make(entity_type_id, rng, one if age is None else aged(one, age)).format] += 1
        except makers.Unfit:
            found["Unfit"] += 1
    return found


def test_the_domains_of_a_format_are_domains_of_the_taxonomy():
    named = [(entity_type_id, name) for entity_type_id, forms in registry_finance.FORMS.items() for name, form in forms.items() if form.domains]
    assert len(named) > 25
    assert all(registry_finance.FORMS[entity_type_id][name].domains <= set(taxonomy.DOMAIN) for entity_type_id, name in named)
    # the formats that leave open domains out: two samples of a body, and the notice of a council (no file of another authority)
    narrow = {"forensic DNA profile (locus and alleles)", "EEG or neural recording id", "GB penalty charge notice, 2 letters + 8 digits (differs by council)"}
    assert all(registry_finance.OPEN_DOMAINS <= registry_finance.FORMS[entity_type_id][name].domains for entity_type_id, name in named if name not in narrow)


def test_a_format_is_made_only_in_the_documents_of_its_domains():
    for entity_type_id, forms in registry_finance.FORMS.items():
        for country in served(entity_type_id)[:3]:
            usable = set(registry_finance.formats_of(entity_type_id, country, LANGUAGE[country]))
            for domain in ("health", "gaming", "travel", "payroll", "devops"):
                found = formats_in(entity_type_id, country, domain, count=60)
                misplaced = [name for name in found if name != "Unfit" and forms[name].domains and domain not in forms[name].domains]
                assert not misplaced, (entity_type_id, country, domain, misplaced)
                if not any(not forms[name].domains or domain in forms[name].domains for name in usable):
                    assert set(found) == {"Unfit"}, (entity_type_id, country, domain, found)
    assert set(formats_in("account_or_user_id", "US", "")) >= {"SteamID64, 17 digits", "Windows SID", "plain"}  # outside a sheet every format is made


def test_examples_of_formats_that_fit_a_domain():
    steam = {"SteamID64, 17 digits", "Steam text form"}
    assert steam <= set(formats_in("account_or_user_id", "US", "gaming")) and not steam & set(formats_in("account_or_user_id", "US", "health"))
    assert set(formats_in("membership_or_loyalty_number", "FR", "travel")) == {"frequent flyer", "loyalty card, 13 digits"}
    assert set(formats_in("order_invoice_ticket_number", "DE", "health")) == {"invoice"}  # a background type: every business writes invoices
    assert "ITSM" in formats_in("order_invoice_ticket_number", "DE", "it_helpdesk") and "ITSM" not in formats_in("order_invoice_ticket_number", "DE", "retail")
    assert set(formats_in("authority_file_number", "GB", "immigration")) == {"Unfit"}  # the one British format is a parking notice
    assert "Unfit" not in formats_in("authority_file_number", "GB", "police")
    assert set(formats_in("insurance_policy_number", "PT", "telecom")) == {"Unfit"} and set(formats_in("insurance_policy_number", "PT", "insurance")) == {"green card number"}
    assert set(formats_in("transaction_reference", "US", "payroll")) == {"Unfit"} and "SEPA end-to-end id" in formats_in("transaction_reference", "DE", "payroll")


def test_a_brain_recording_and_a_dna_profile_stand_only_where_such_a_sample_is_taken():
    """wide_pilot-en-000127 and a sheet of the sampler's reading: "EEG recording ID" in a badge access log and in a police booking sheet."""
    eeg, dna = "EEG or neural recording id", "forensic DNA profile (locus and alleles)"
    in_security, in_police = formats_in("biometric_template_reference", "DE", "security"), formats_in("biometric_template_reference", "DE", "police")
    assert not {eeg, dna} & set(in_security) and {"template id", "voiceprint id"} <= set(in_security)
    assert eeg not in in_police and dna in in_police
    assert eeg in formats_in("biometric_template_reference", "DE", "health")


AGE_TYPES = sorted(set(registry_finance.MIN_AGES) & set(IDS))


def test_the_age_table_names_the_values_of_the_rule():
    assert {taxonomy.ENTITY[entity_type_id].label_class for entity_type_id in AGE_TYPES} >= {"VEHICLE_ID", "PAYMENT_CARD", "CRYPTO_WALLET", "EMPLOYEE_STUDENT_ID"}
    assert all(entity_type_id in registry_finance.MIN_AGES for entity_type_id in IDS if taxonomy.ENTITY[entity_type_id].label_class in ("VEHICLE_ID", "PAYMENT_CARD"))
    assert registry_finance.MIN_AGES["payment_card_number"] == 13 and registry_finance.MIN_AGES["vin"] == 16 and registry_finance.MIN_AGES["cheque_code_line"] == 18


@pytest.mark.parametrize("entity_type_id", AGE_TYPES)
def test_a_person_below_the_age_of_a_value_does_not_hold_it(entity_type_id):
    least = registry_finance.MIN_AGES[entity_type_id]
    for country in served(entity_type_id):
        rng = random.Random(f"age {entity_type_id} {country}")
        for layout in LAYOUTS:
            one = context(rng, country, layout)
            with pytest.raises(makers.Unfit, match="years old"):
                makers.make(entity_type_id, rng, aged(one, least - 1))
            with pytest.raises(makers.Unfit, match="years old"):
                makers.make(entity_type_id, rng, aged(one, rng.randint(0, least - 1)))
            assert makers.make(entity_type_id, rng, aged(one, least)).value  # on the birthday of that age the person can hold the value


def test_a_format_has_its_own_age():
    university = ("university", "DE/AT Matrikelnummer, 6-8 digits")
    assert set(formats_in("student_number", "DE", "", age=12)) == {"exam"} and set(formats_in("student_number", "DE", "", age=17)) == {"exam", *university}
    assert set(formats_in("student_number", "ES", "", age=8)) == {"exam", "ES NIA"} and set(formats_in("student_number", "ES", "", age=5)) == {"Unfit"}
    assert set(formats_in("gb_upn_uln", "GB", "", age=9)) == {"UPN, check letter + 12 digits"} and len(formats_in("gb_upn_uln", "GB", "", age=14)) == 2
    assert set(formats_in("account_or_user_id", "FR", "", age=12)) == {"record reference of a person"}  # no account on a platform under 13
    assert len(formats_in("account_or_user_id", "FR", "", age=13)) > 8
    assert all(form.min_age >= registry_finance.MIN_AGES.get(entity_type_id, 0) for entity_type_id, forms in registry_finance.FORMS.items()
               for form in forms.values() if form.min_age)


def test_a_column_of_track_1_takes_every_cardholder_name():
    one, hyphen, two = Person("Ana", "Ruiz", "F", datetime.date(1980, 5, 4), POOLS["ES"]["place"][0]), "García-López", "de la Cruz Morales"
    for seed in range(40):
        rng = random.Random(seed)
        first_context = Context("es", "ES", "csv", one, POOLS["ES"], TODAY)
        first = None
        while first is None or first.format != "track 1":
            first = makers.make("card_track_data", rng, first_context)
        assert first.style == "track 1"
        for family in (hyphen, two, "Ruiz"):
            person_row = Person("María José", family, "F", datetime.date(1975, 1, 2), POOLS["ES"]["place"][1])
            row = makers.make("card_track_data", rng, Context("es", "ES", "csv", person_row, POOLS["ES"], TODAY, column={"card_track_data": first}))
            assert (row.format, row.style, row.cue) == (first.format, first.style, first.cue) and row.value.startswith("%B")


def test_the_account_numbers_of_two_energy_suppliers():
    british, mexican = "GB British Gas customer number, 85 + 10 digits", "MX CFE número de servicio, 12 digits"
    gb, mx = formats_in("utility_or_telecom_account_number", "GB", "utilities"), formats_in("utility_or_telecom_account_number", "MX", "utilities")
    assert gb[british] > 30 and mx[mexican] > 30 and british not in mx and mexican not in gb
    assert british not in formats_in("utility_or_telecom_account_number", "GB", "telecom")  # the number of an energy supplier
    rng = random.Random(6)
    for country, name, shape in (("GB", british, r"85\d{10}"), ("MX", mexican, r"\d{12}")):
        found = [made for made in (makers.make("utility_or_telecom_account_number", rng, in_document(rng, country)) for _ in range(300)) if made.format == name]
        assert found and all(re.fullmatch(shape, made.value) for made in found)
        assert {made.cue for made in found} <= set(registry_finance.FORMS["utility_or_telecom_account_number"][name].labels[LANGUAGE[country]])


# ---------- round 3: a format stands where a document of its kind holds it ----------

def test_a_payment_reference_stands_where_such_a_payment_is_made():
    """Measured in wide_pilot2: a SEPA end-to-end id in two crypto documents (es-000151, it-000080) and a card authorisation code in a bank
    statement (it-000126). The reference of a crypto document is the hash of its transaction, which is no format of this type."""
    assert set(formats_in("transaction_reference", "IT", "crypto")) == {"Unfit"} and set(formats_in("transaction_reference", "ES", "crypto")) == {"Unfit"}
    assert set(formats_in("transaction_reference", "ES", "tax")) == {"Unfit"}
    assert set(formats_in("transaction_reference", "IT", "banking")) == {"SEPA end-to-end id", "IT bank transfer"}
    assert set(formats_in("transaction_reference", "IT", "retail")) == {"card authorisation code", "payment intent"}
    assert set(formats_in("transaction_reference", "AU", "tax")) == {"AU BPAY customer reference number, 2 to 20 digits with a check digit at the end"}
    assert set(formats_in("transaction_reference", "MX", "tax")) == {"MX folio fiscal of a CFDI (UUID)"}
    for country in ("US", "CA", "QC", "MX", "AR", "CO", "BR", "AU"):  # no country outside the SEPA area gets a SEPA reference
        assert "SEPA end-to-end id" not in registry_finance.formats_of("transaction_reference", country, LANGUAGE[country])


def test_examples_of_formats_that_stay_out_of_a_document_of_another_kind():
    pcn = "GB penalty charge notice, 2 letters + 8 digits (differs by council)"
    for domain in ("compliance", "security", "tax", "health", "immigration", "investment"):  # the files of another authority
        assert set(formats_in("authority_file_number", "GB", domain, count=100)) == {"Unfit"}, domain
    assert set(formats_in("authority_file_number", "GB", "public_admin", count=100)) == {pcn}
    six_and_four = "first six and last four"
    assert six_and_four in formats_in("card_last_digits", "FR", "payments") and six_and_four in formats_in("card_last_digits", "FR", "compliance")
    assert not {six_and_four, "Unfit"} & set(formats_in("card_last_digits", "FR", "payroll")) and six_and_four not in formats_in("card_last_digits", "FR", "logistics")
    invariant = "numéro fiscal du local (invariant), 12 digits, the first 2 are the department"
    assert invariant in formats_in("fr_pdl_pce", "FR", "tax") and not {invariant, "Unfit"} & set(formats_in("fr_pdl_pce", "FR", "utilities"))
    readers = {"facility:card form", "card UID in hex"}
    assert readers <= set(formats_in("staff_badge_number", "DE", "security"))
    assert set(formats_in("staff_badge_number", "DE", "hr")) == set(formats_in("staff_badge_number", "DE", "company_registry")) == {"badge"}
    caf = "FR CAF numéro allocataire, 7 digits"
    assert caf in formats_in("benefit_claimant_number", "FR", "public_admin")
    assert set(formats_in("benefit_claimant_number", "FR", "health")) == set(formats_in("benefit_claimant_number", "FR", "military")) == {"generic"}
    for domain in ("devops", "software", "it_helpdesk", "workplace"):  # a release note or a task board names a ticket, no invoice
        assert "invoice" not in formats_in("order_invoice_ticket_number", "DE", domain, count=200), domain
    assert set(formats_in("order_invoice_ticket_number", "DE", "banking")) == {"invoice"}
    for country in served("payment_card_number"):
        assert ("Discover" in registry_finance.formats_of("payment_card_number", country, LANGUAGE[country])) == (country == "US")


def test_how_many_formats_have_a_rule():
    """The formats of this module that name the documents where they may stand: by their domains, by their countries or by a value of the sheet."""
    forms = [form for forms in registry_finance.FORMS.values() for form in forms.values()]
    assert sum(bool(form.domains) for form in forms) >= 40 and sum(bool(form.countries) for form in forms) >= 7


def test_the_control_number_of_a_cash_transfer_stands_on_the_form_of_such_a_transfer():
    """Before: every draw of transaction_reference in investment_remittance_form was Unfit in AR, BR, CA, CO, QC and US (no format of these
    countries fits the form). The form of a cash transfer shows the 10-digit control number that the service prints on the receipt."""
    mtcn = "money transfer control number of a cash transfer to a person, 10 digits"
    document = taxonomy.DOCUMENT["investment_remittance_form"]
    assert "transaction_reference" in document.entity_types
    for country in [country for country in taxonomy.COUNTRY_KEYS if not document.countries or country in document.countries]:
        rng, found = random.Random(f"mtcn {country}"), collections.Counter()
        for _ in range(100):
            made = makers.make("transaction_reference", rng, in_document(rng, country, document.layout, document_type=document.id))
            found[made.format] += 1
            assert made.format != mtcn or re.fullmatch(r"[1-9]\d{2}-?\d{3}-?\d{4}", made.value) and "MTCN" in made.cue or made.cue
        assert found[mtcn] >= 15, (country, found)
    for other in ("investment_brokerage_statement", "banking_statement", "payments_card_receipt"):
        rng = random.Random(other)
        for _ in range(200):
            try:
                assert makers.make("transaction_reference", rng, in_document(rng, "US", "form", document_type=other)).format != mtcn
            except makers.Unfit:
                pass
    assert mtcn in formats_in("transaction_reference", "US", "")  # outside a sheet every format is made


def test_a_library_card_stands_only_in_the_record_of_a_library():
    """Reading of round 3: "N.º de leitor" (a reader number of a library) on the membership form of a union."""
    forms = registry_finance.FORMS["membership_or_loyalty_number"]
    assert forms["library card"].documents == frozenset({"public_library_loan_record"})

    def formats(document_type: str, country: str) -> set[str]:
        rng, made = random.Random(document_type), set()
        for _ in range(80):
            made.add(makers.make("membership_or_loyalty_number", rng, dataclasses.replace(context(rng, country, "form"), document_type=document_type)).format)
        return made

    for document_type in ("community_union_form", "community_sports_club_form", "community_match_sheet"):
        assert formats(document_type, "PT") == {"club member"}, document_type
    assert formats("public_library_loan_record", "GB") == {"library card"}  # and no Oyster card
    # plan after round 3: a BahnCard on a flight e-ticket; a card of public transport stands on a rail ticket, a frequent flyer number on a flight ticket
    assert "DE BahnCard, 16 digits starting 7081" not in formats("travel_eticket", "DE") and "frequent flyer" in formats("travel_eticket", "DE")
    assert "DE BahnCard, 16 digits starting 7081" in formats("travel_rail_ticket", "DE") and "frequent flyer" not in formats("travel_rail_ticket", "DE")


# ---------- round 4 (D23): a file of a fixed syntax shows the tags of its syntax, never a form label ----------

SYNTAX_COUNTRIES = ("US", "GB", "FR", "DE", "ES", "IT", "BR", "MX")
ALSO_FIELD_LABELS = {"IBAN", "LEI", "BIC", "URL", "uid", "sAMAccountName", "userPrincipalName", "employeeNumber"}  # tags that the label lists hold too


def in_file(rng: random.Random, country: str, document_type: str, style: str = "words") -> Context:
    return in_document(rng, country, taxonomy.DOCUMENT[document_type].layout, document_type=document_type, label_style=style)


def test_the_syntax_table_names_document_types_entity_types_and_formats_of_the_taxonomy():
    makers.load_all()  # the table also holds the tags of the numbers of makers/government.py and makers/tech.py
    assert set(registry_finance.SYNTAX_FILES.values()) == set(registry_finance.SYNTAX_TAGS)
    # the references of the head of a file (lead decision B12) have a row with a format of their own: head_references makes them
    of_head = {f"{tag} of the file" for tags in registry_finance.HEAD_REFERENCES.values() for tag in tags}
    for document_type, syntax in registry_finance.SYNTAX_FILES.items():
        document = taxonomy.DOCUMENT[document_type]
        assert document.layout in makers.FIELD_LAYOUTS | makers.CELL_LAYOUTS, document_type  # a layout whose values stand under a label
        assert set(document.entity_types) & set(registry_finance.SYNTAX_TAGS[syntax]) or syntax == "iCalendar", document_type
    for syntax, types in registry_finance.SYNTAX_TAGS.items():
        for entity_type_id, by_format in types.items():
            assert entity_type_id in makers.MAKERS, (syntax, entity_type_id)
            formats = [taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_type_id)]
            for start, tags in by_format.items():
                assert tags and all(tag and tag == tag.strip() and "_" not in tag for tag in tags), (syntax, entity_type_id, tags)
                # only the attribute names of a directory are keys in camel case: a sheet in words cannot show them (see syntax_tags)
                assert syntax == "LDIF" or all(makers.KEY_LABEL.fullmatch(tag) is None for tag in tags), (syntax, entity_type_id, tags)
                assert start in ("", "IBAN") or start in of_head or any(description.startswith(start) for description in formats), (syntax, entity_type_id, start)
            assert list(by_format)[-1] == "" or "" not in by_format  # the start that fits every format stands last
    listed = sum(len(set(taxonomy.DOCUMENT[document_type].entity_types) & set(registry_finance.SYNTAX_TAGS[syntax]))
                 for document_type, syntax in registry_finance.SYNTAX_FILES.items())
    assert listed >= 140  # the pairs of a document type and an entity type that it lists and that has a tag


@pytest.mark.parametrize("document_type", sorted(registry_finance.SYNTAX_FILES))
def test_a_file_of_a_fixed_syntax_shows_the_tags_of_its_syntax(document_type):
    """D23. Pilot 3: 'numero_passaporto: YB1674922' and 'FOP CC card_number 6263...' in a reservation dump, invented tags in a pain.008
    file (6 of 100 documents read). On a sheet whose label style is "words" every value of a type with a tag has that tag as its cue:
    0 form labels in 30 draws per type and country. The same types show no tag in a document that is no such file. A directory export
    is read in the style "camel": its attribute names are keys in camel case."""
    makers.load_all()
    syntax = registry_finance.SYNTAX_FILES[document_type]
    document, tagged = taxonomy.DOCUMENT[document_type], registry_finance.SYNTAX_TAGS[syntax]
    rng, made_tags = random.Random(f"syntax {document_type}"), collections.Counter()
    for country in SYNTAX_COUNTRIES:
        if document.countries and country not in document.countries:
            continue
        for entity_type_id in sorted(set(document.entity_types) & set(tagged)):
            if not makers.serves(entity_type_id, country, LANGUAGE[country]):
                continue
            all_tags = {tag for tags in tagged[entity_type_id].values() for tag in tags}
            account = f"bank_account_{registry_finance.ISO_CODES.get(country, country).lower()}"
            for _ in range(30):
                one = in_file(rng, country, document_type, "camel" if syntax == "LDIF" else "words")
                beside = {} if entity_type_id in (account, "company_name") else {**company(), account: makers.make(account, rng, dataclasses.replace(one, document_type="", label_style="words"))}
                try:  # the sheet holds a company and an account: a company number and a bank code stand beside them
                    made = makers.make(entity_type_id, rng, dataclasses.replace(one, values=beside))
                except makers.Unfit:  # no format of the country fits the file, or the person has no such number
                    continue
                assert made.cue in all_tags or made.format == "domain login" and syntax == "LDIF", (country, entity_type_id, made.cue, made.format)
                assert registry_finance.in_syntax(document_type, entity_type_id, made.format)
                made_tags[made.cue] += 1
                other = dataclasses.replace(in_file(rng, country, document_type), document_type="")
                try:
                    assert makers.make(entity_type_id, rng, other).cue not in all_tags - ALSO_FIELD_LABELS
                except makers.Unfit:
                    pass
    assert made_tags or document_type == "workplace_calendar_ics_export"  # the calendar export lists no type of the table
    if document_type in ("banking_swift_mt103", "banking_iso20022_file", "payments_einvoice_xml"):
        assert made_tags.keys() & {":52A:", ":57A:", ":53A:", ":56A:", "BICFI", "BIC", "cac:FinancialInstitutionBranch/cbc:ID"}  # the bank code was made


def test_the_tags_of_a_payment_message():
    """An MT103 has a reference for :20: in every country (wide_pilot3-fr-000048 had none and the writer made one), the account stands
    under :50K: or :59: and the bank code under a field of a bank. An ISO 20022 file names an IBAN <IBAN> and another account <Othr><Id>."""
    rng = random.Random(41)
    for country in taxonomy.COUNTRY_KEYS:
        account = f"bank_account_{registry_finance.ISO_CODES.get(country, country).lower()}"
        for _ in range(40):
            reference = makers.make("transaction_reference", rng, in_file(rng, country, "banking_swift_mt103"))
            assert reference.cue == ":20:" and reference.format.startswith("SWIFT sender's reference")
            assert re.fullmatch(r"[A-Z0-9]{8,16}", reference.value), reference.value
            in_message = in_file(rng, country, "banking_swift_mt103")
            held = makers.make(account, rng, in_message)
            assert held.cue in (":50K:", ":59:")
            assert makers.make("bic_swift", rng, dataclasses.replace(in_message, values={account: held})).cue in (":52A:", ":57A:", ":53A:", ":56A:")
            in_iso = makers.make(account, rng, in_file(rng, country, "banking_iso20022_file"))
            is_iban = re.fullmatch(r"[A-Za-z]{2}\d{2}[A-Za-z0-9 ]+", in_iso.value) is not None
            assert in_iso.cue == ("IBAN" if is_iban else "Othr/Id"), (country, in_iso)
    assert "transaction_reference" in taxonomy.DOCUMENT["banking_swift_mt103"].entity_types
    sender = "SWIFT sender's reference, field 20 of an MT103 or an MT940 and customer reference of a BAI2 record 16, up to 16 capital letters and digits"
    assert registry_finance.FORMS["transaction_reference"][sender].documents == frozenset({"banking_swift_mt103", "banking_mt940_statement", "banking_bai2_file"})
    for other in ("banking_statement", "banking_iso20022_file", "payments_card_receipt"):
        for _ in range(100):
            try:
                assert makers.make("transaction_reference", rng, in_file(rng, "FR", other)).format != sender
            except makers.Unfit:
                pass
    assert {makers.make("transaction_reference", rng, in_file(rng, "FR", "banking_iso20022_file")).cue for _ in range(40)} == {"EndToEndId"}
    assert sender in formats_in("transaction_reference", "US", "")  # outside a sheet every format is made


def test_a_tag_is_the_cue_only_where_the_label_style_of_the_sheet_keeps_it():
    """makers.make() takes a cue only in the label style of the sheet. A sheet with a key style gets a key of the label list (the sheet
    builder must give these document types the style "words"); a tag is never written in snake or camel case."""
    rng = random.Random(42)
    sheet = {**company(), "bank_account_fr": makers.whole("FR7630006000011234567890189", "unbroken", "IBAN")}
    for style in ("snake", "camel"):
        for document_type, entity_type_id, tags in [("banking_swift_mt103", "bic_swift", (":52A:", ":57A:")), ("banking_iso20022_file", "sepa_mandate_reference", ("MndtId",)),
                                                    ("company_edi_order_message", "fr_siren_siret_tva", ("RFF+VA", "RFF+XA"))]:
            for _ in range(40):
                made = makers.make(entity_type_id, rng, dataclasses.replace(in_file(rng, "FR", document_type, style), values=sheet))
                assert fits_style(made.cue, style) and not any(re.sub(r"\W", "", tag).lower() == re.sub(r"[\W_]", "", made.cue).lower() for tag in tags), made.cue
    assert registry_finance.syntax_tags(in_file(rng, "FR", "banking_iso20022_file", "snake"), "lei", "20 letters and digits", "5493001KJTIIGC8Y1R12") == ()
    assert registry_finance.syntax_tags(in_file(rng, "FR", "banking_iso20022_file"), "lei", "20 letters and digits", "5493001KJTIIGC8Y1R12") == ("LEI",)
    prose = dataclasses.replace(in_file(rng, "FR", "banking_iso20022_file"), layout="prose")
    assert registry_finance.syntax_tags(prose, "lei", "20 letters and digits", "5493001KJTIIGC8Y1R12") == ()  # a sentence about the file shows no tag


def test_a_column_of_a_file_of_a_fixed_syntax_keeps_the_tag_of_its_first_row():
    rng = random.Random(43)
    for _ in range(30):
        first_context = in_file(rng, "DE", "banking_swift_mt103")
        first = makers.make("bank_account_de", rng, first_context)
        row = dataclasses.replace(in_file(rng, "DE", "banking_swift_mt103"), column={"bank_account_de": first})
        try:
            assert makers.make("bank_account_de", rng, row).cue == first.cue
        except makers.Unfit:  # no value of the row is written like the first row
            pass


# ---------- round 4: a number of a company or of a bank stands beside what it is the number of; a staff number needs a job ----------

COMPANY_NUMBERS = [entity_type_id for entity_type_id in IDS if taxonomy.ENTITY[entity_type_id].label_class == "COMPANY_ID" and entity_type_id != "sepa_creditor_identifier"]


def company(name: str = "Atelier Mercier SARL") -> dict[str, Made]:
    return {"company_name": makers.whole(name, "with legal form", "Company")}


def test_a_company_number_stands_beside_its_organisation():
    """Plan of 30,000 sheets before the fix: 361 of 1,813 company numbers stood on a sheet without the name of an organisation (an LEI
    for each private payer of a payment file: 194). On a sheet a company number needs the name of an organisation, or a person who is
    the business. The makers register the name of the company with after=, so that the sheet builder puts it first."""
    assert "lei" in COMPANY_NUMBERS and len(COMPANY_NUMBERS) == 18
    rng = random.Random(51)
    for entity_type_id in COMPANY_NUMBERS:
        assert makers.AFTER[entity_type_id] == ("company_name",)
        for country in served(entity_type_id)[:3]:
            for _ in range(20):
                alone = in_document(rng, country, "form", document_type="company_registration_form")
                with pytest.raises(makers.Unfit, match="does not hold the name of an organisation"):
                    makers.make(entity_type_id, rng, alone)
                assert makers.make(entity_type_id, rng, dataclasses.replace(alone, values=company())).value
                assert makers.make(entity_type_id, rng, dataclasses.replace(alone, values={"public_body_name": makers.whole("Ville de Tours", "town hall", "Body")})).value
                assert makers.make(entity_type_id, rng, dataclasses.replace(alone, role="the sole trader (the owner of the business)")).value
                assert makers.make(entity_type_id, rng, dataclasses.replace(alone, document_type="")).value  # outside a sheet
    roles = {role for scene in taxonomy.SCENE.values() for role in (scene.main_person, *scene.other_roles)}
    assert {role for role in roles if registry_finance.OWN_BUSINESS_ROLE.search(role)} >= {"the sole trader (the owner of the business)", "the farmer who applies"}


def test_a_bank_code_stands_beside_its_account():
    """Plan before the fix: 263 of 915 bank codes on a sheet without an account (a BIC in the lines of a ledger export, a sort code on a
    loan form without the account). A sort code and a routing number need the account of the person; a BIC needs an account or the
    name of a bank; a salary file holds a BIC only where it is a SEPA transfer (a NACHA file with a BIC was read in round 3)."""
    rng = random.Random(52)
    bank = {"bank_or_insurer_name": makers.whole("Banque Populaire du Nord", "bank", "Banque")}
    for country, code in [("GB", "bank_branch_code"), ("DE", "bank_branch_code"), ("FR", "bic_swift"), ("US", "us_aba_routing_number"), ("US", "bic_swift"), ("AU", "bank_branch_code")]:
        account_type = f"bank_account_{country.lower()}"
        assert account_type in makers.AFTER[code]
        for _ in range(40):
            alone = in_document(rng, country, "form", document_type="payments_refund_request")
            with pytest.raises(makers.Unfit, match="does not hold"):
                makers.make(code, rng, alone)
            account = makers.make(account_type, rng, alone)
            assert makers.make(code, rng, dataclasses.replace(alone, values={account_type: account})).value
            assert makers.make(code, rng, dataclasses.replace(alone, document_type="")).value  # outside a sheet
            if code == "bic_swift":
                assert makers.make(code, rng, dataclasses.replace(alone, values=bank)).value
                in_salary_file = dataclasses.replace(alone, document_type="payroll_payment_file", values={account_type: account})
                if country == "FR":
                    assert makers.make(code, rng, in_salary_file).value
                else:
                    with pytest.raises(makers.Unfit, match="salary file"):
                        makers.make(code, rng, in_salary_file)
            else:
                with pytest.raises(makers.Unfit):
                    makers.make(code, rng, dataclasses.replace(alone, values=bank))
    assert registry_finance.SEPA_FILE_COUNTRIES == frozenset(taxonomy.SEPA) - {"GB"}


def test_a_bic_holds_the_bank_letters_of_the_iban_of_the_sheet():
    rng = random.Random(53)
    for country in ("GB", "IE"):
        for _ in range(60):
            one = in_document(rng, country, "form", document_type="payments_refund_request")
            account = makers.make(f"bank_account_{country.lower()}", rng, one)
            bic = makers.make("bic_swift", rng, dataclasses.replace(one, values={f"bank_account_{country.lower()}": account})).value
            bare = alnum(account.value).upper()
            if re.fullmatch(rf"{country}\d\d[A-Z]{{4}}\d+", bare):
                assert bic[:4] == bare[4:8] and bic[4:6] == country, (account.value, bic)
            assert re.fullmatch(r"[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?", bic)


def test_a_staff_number_is_not_made_for_a_person_without_work():
    """D21. A person whose sheet says 'retired' or 'out of work', or who lives in a home for old people, has no employee number and no
    staff badge on the same sheet."""
    rng = random.Random(54)
    for country, status, works in [("GB", "retired", False), ("FR", "sans emploi", False), ("DE", "Rentnerin", False), ("GB", "employed full-time", True),
                                   ("FR", "salariée en CDI", True)]:
        sheet = {"employment_status": makers.inside(f"Status: {status}", status, "general", "Status")}
        for entity_type_id in registry_finance.WORK_NUMBERS:
            for _ in range(30):
                one = dataclasses.replace(in_document(rng, country, "form", document_type="hr_onboarding_sheet"), values=sheet)
                if works:
                    assert makers.make(entity_type_id, rng, one).value
                else:
                    with pytest.raises(makers.Unfit, match="has no work"):
                        makers.make(entity_type_id, rng, one)
                assert makers.make(entity_type_id, rng, dataclasses.replace(one, values={})).value


def test_a_routing_number_is_the_one_of_the_account_of_the_sheet():
    """An account that is written with its routing number in front has one routing number: the field of the routing number repeats it."""
    rng = random.Random(55)
    shown = 0
    for _ in range(200):
        one = in_document(rng, "US", "form", document_type="payments_refund_request")
        account = makers.make("bank_account_us", rng, one)
        routing = makers.make("us_aba_routing_number", rng, dataclasses.replace(one, values={"bank_account_us": account}))
        assert aba_routing(routing.value)
        if account.format.startswith("routing + account"):
            shown += 1
            assert account.value.startswith(routing.value)
    assert shown > 40


# ---------- round 4, the reading of 60 sheets by a fresh reader (results/logs/wide_fix4/sheet-reader-1) ----------

def test_the_letter_of_a_spanish_nif_follows_the_legal_form_of_the_name():
    """Sheet reading of round 4: the NIF D77828465 (D: a limited partnership) for a cultural association; the letter was drawn at random."""
    rng = random.Random(9)
    for name, letter in (("Asociación Cultural Tertulia Literaria La Pluma Azul", "G"), ("Talleres Ruiz S.L.", "B"), ("Banco de Levante S.A.", "A"),
                         ("Fundación Aurora", "G"), ("Ayuntamiento de Lepe", "P"), ("Cooperativa Agrícola San Isidro", "F")):
        values = [registry_finance._cif(rng, name) for _ in range(40)]
        assert {value[0] for value in values} == {letter} and all(spanish_cif(value) for value in values), name
    assert {registry_finance._cif(rng)[0] for _ in range(200)} == {registry_finance._cif(rng, "Ferretería El Clavo")[0] for _ in range(200)} == {"A", "B"}
    sheet = dataclasses.replace(context(rng, "ES", "form"), document_type="public_organisation_grant_application",
                                values={"association_or_club_name": makers.whole("Asociación Cultural La Pluma Azul", "civic", "Asociación")})
    assert {makers.make("es_cif", rng, sheet).value.removeprefix("ES")[0] for _ in range(40)} == {"G"}
    # the town hall that gets the application is not the organisation of the number; a travel agency is a firm, not a public agency
    beside = dataclasses.replace(sheet, values={"public_body_name": makers.whole("Ayuntamiento de Ibiza", "administration", "Ayuntamiento"), **sheet.values})
    assert {makers.make("es_cif", rng, beside).value.removeprefix("ES")[0] for _ in range(40)} == {"G"}
    assert {registry_finance._cif(rng, "Agencia de Viajes Rutas del Sur")[0] for _ in range(100)} == {"A", "B"} and registry_finance._cif(rng, "Agencia Tributaria")[0] == "Q"


def test_a_settlement_batch_holds_no_code_of_one_card_payment():
    """Sheet reading of round 4: each batch row of a settlement report (475 operations) held one card authorisation code."""
    rng = random.Random(10)
    formats = {}
    for document in ("payments_settlement_report", "payments_card_receipt"):
        sheet = dataclasses.replace(context(rng, "FR", "table"), document_type=document)
        formats[document] = {makers.make("transaction_reference", rng, sheet).format for _ in range(150)}
    assert "card authorisation code" in formats["payments_card_receipt"]
    assert formats["payments_settlement_report"] and not {"card authorisation code", "payment intent"} & formats["payments_settlement_report"]


def test_a_file_of_a_fixed_syntax_shows_every_value_under_a_tag():
    """The lead's decision D23. Sheet reading of round 4: "Name of company", "Order date" and "Address" in an EDIFACT order, <nome-completo>
    in an electronic invoice; on the plan 82 of 83 files of a fixed syntax held a form label."""
    tag = registry_finance.file_tag
    assert tag("company_edi_order_message", "company_name", makers.whole("Paragon Ridge Ltd", "plain name", "Name of company")) == "NAD+BY"
    assert tag("company_edi_order_message", "date_event", makers.whole("2024-02-08", "ISO", "Order date")) == "DTM+137"
    assert tag("company_edi_order_message", "order_invoice_ticket_number", makers.whole("SO-448120", "order", "BGM+220")) == "BGM+220"  # the tag of the maker stays
    assert tag("payments_einvoice_xml", "person_full_name", makers.whole("Rita Gallo", "given name + surname", "Nome completo")) == "cac:Contact/cbc:Name"
    assert tag("payments_einvoice_xml", "postal_code_it", makers.whole("52100", "5 digits", "C.A.P.")) == "cbc:PostalZone"
    assert tag("health_hl7_message", "person_name_machine_syntax", makers.whole("GALLO^RITA", "HL7 v2", "PID-5")) == "PID-5"
    assert tag("travel_paxlst_message", "date_of_issue_or_expiry", makers.whole("2031-05-02", "expiry", "Date of expiry")) == "DTM+36"
    assert tag("travel_paxlst_message", "date_of_issue_or_expiry", makers.whole("2021-05-03", "issue", "Issued")) == "DTM+182"
    assert tag("travel_pnr_dump", "date_event", makers.whole("2024-03-01", "ISO", "Travel date")) == ""  # the line of the flight segment has no tag
    assert tag("health_hl7_message", "date_event", makers.whole("2024-03-01", "ISO", "Date")) is None  # the syntax does not hold it: the sheet takes no such value
    assert tag("health_intake_form", "person_full_name", makers.whole("Rita Gallo", "given name + surname", "Nome e cognome")) == "Nome e cognome"
    assert set(registry_finance.FILE_TAGS) < set(registry_finance.SYNTAX_FILES)  # the invitation to a meeting keeps its "Meeting ID" lines
    # Label space v2: the tag of a class that was split holds every class of its family. The country of the beneficiary of a SWIFT
    # message and of the delivery place of an order is REGION_OR_COUNTRY now, the time stamp of an order TIMESTAMP.
    assert taxonomy.ENTITY["country"].label_class == "REGION_OR_COUNTRY" and taxonomy.ENTITY["datetime_timestamp"].label_class == "TIMESTAMP"
    assert tag("banking_swift_mt103", "country", makers.whole("Italia", "name", "Paese")) == tag("banking_swift_mt103", "city", makers.whole("Arezzo", "name", "Città")) == ":59:"
    assert tag("company_edi_order_message", "country", makers.whole("Italia", "name", "Paese")) == "LOC+7"
    assert tag("company_edi_order_message", "datetime_timestamp", makers.whole("2024-02-08T09:14:00", "ISO", "Created")) == "DTM+137"
    assert tag("banking_iso20022_file", "country", makers.whole("IT", "code", "Paese")) == "Ctry"  # the tag of the entity type goes first
    assert tag("health_hl7_message", "country", makers.whole("Italia", "name", "Paese")) is None


# ---------- build round 5, package records-bank: the types of label space v2 and the bank messages of decision D40 ----------

NEW_TYPES = ("account_or_user_id_uuid", "biometric_enrolment_or_file_number", "biometric_template_encoded_short", "loan_or_credit_account_number",
             "rail_or_bus_ticket_number")
ROUND_5_TYPES = NEW_TYPES + ("eticket_number", "travel_booking_reference")  # the two travel types were planned in label space v1
ONE_COUNTRY_PER_LANGUAGE = ("US", "FR", "ES", "DE", "IT", "BR")
MT103, MT940, BAI2 = "banking_swift_mt103", "banking_mt940_statement", "banking_bai2_file"


def thousand(entity_type_id: str, country: str) -> list[tuple[Context, Made]]:
    """1,000 values of one entity type for one country, on every layout of the taxonomy in turn, each for a new person."""
    rng = random.Random(f"thousand {entity_type_id} {country}")
    contexts = [context(rng, country, taxonomy.LAYOUTS[index % len(taxonomy.LAYOUTS)]) for index in range(1000)]
    return [(one, makers.make(entity_type_id, rng, one)) for one in contexts]


def formats_on(rng: random.Random, entity_type_id: str, document_type: str, country: str = "DE", count: int = 120) -> set[str]:
    """The formats of the values of a type on the sheets of one document type; "Unfit" stands for a draw without a value."""
    found = set()
    for _ in range(count):
        one = in_document(rng, country, taxonomy.DOCUMENT[document_type].layout, document_type=document_type)
        try:
            found.add(makers.make(entity_type_id, rng, one).format)
        except makers.Unfit:
            found.add("Unfit")
    return found


def test_the_types_of_round_5_have_a_maker_in_every_country():
    """Each format has field labels of its own in the six languages, so the types are served before the label run of the lead (rule C11)."""
    assert {entity_type_id: taxonomy.ENTITY[entity_type_id].label_class for entity_type_id in ROUND_5_TYPES} == {
        "account_or_user_id_uuid": "CUSTOMER_ID", "biometric_enrolment_or_file_number": "BIOMETRIC_ID", "biometric_template_encoded_short": "BIOMETRIC_ID",
        "loan_or_credit_account_number": "BANK_ACCOUNT", "rail_or_bus_ticket_number": "TRAVEL_BOOKING_REFERENCE", "eticket_number": "TRAVEL_BOOKING_REFERENCE",
        "travel_booking_reference": "TRAVEL_BOOKING_REFERENCE"}
    assert {entity_type_id: taxonomy.status(entity_type_id) for entity_type_id in ROUND_5_TYPES} == {**dict.fromkeys(ROUND_5_TYPES, "ready"), "eticket_number": "shape_only"}
    for entity_type_id in ROUND_5_TYPES:
        assert set(served(entity_type_id)) == ALL_COUNTRIES, entity_type_id
        assert taxonomy.ENTITY[entity_type_id].evidence == "cue", entity_type_id
        assert all(set(form.labels) == set(LANGUAGES) for form in registry_finance.FORMS[entity_type_id].values()), entity_type_id


@pytest.mark.parametrize("entity_type_id", ROUND_5_TYPES)
def test_1000_draws_of_a_type_of_round_5(entity_type_id):
    for country in ONE_COUNTRY_PER_LANGUAGE:
        made = thousand(entity_type_id, country)
        assert {value.format for _, value in made} == set(registry_finance.FORMS[entity_type_id]), country  # outside a sheet every format is made
        for one, value in made:
            assert re.fullmatch(SHAPES[entity_type_id], value.value), (country, value)
            assert value.cue and value.text.count(value.value) == 1, (country, value)  # a cue type: never a value without its cue
            assert value.insert == (entity_type_id == "biometric_template_encoded_short" and len(value.value) > 48), (country, value)
        assert len({value.value for _, value in made}) >= 950, country


def test_the_uuid_of_a_person_always_stands_in_a_field_or_a_path_that_names_the_person():
    """Rule M08 of the proposal: a UUID or a hash-like id is CUSTOMER_ID only where the field or the path names the person; the same string
    alone or under request_id has no label. So the type is placed: on every layout the text is "key: value", "key=value" or a path. Off
    a form, a table or a file the field stands with its quotes, as a text quotes a file: a bare "user_id: ..." there is the line of a
    form (tests/test_makers_registry.py: a placed value is in a field form on field layouts only)."""
    entity_type, forms = taxonomy.ENTITY["account_or_user_id_uuid"], registry_finance.FORMS["account_or_user_id_uuid"]
    assert entity_type.match == "placed_occurrence"
    carriers = collections.Counter()
    for country in (*ONE_COUNTRY_PER_LANGUAGE, "MX", "CH_DE"):
        labels = {label for form in forms.values() for label in form.labels[LANGUAGE[country]]}
        for one, made in thousand("account_or_user_id_uuid", country):
            before, after = made.text[:made.start], made.text[made.end:]
            if one.field or one.cell:
                assert made.cue in labels and before == f"{made.cue}{' :' if one.lang == 'fr' else ':'} " and not after, (country, made)
                carriers["label: value"] += 1
            elif re.fullmatch(r'"(user_id|userId|member_id|customer_id)": "', before):
                assert after == '"', (country, made)
                carriers['"key": "value"'] += 1
            elif re.fullmatch(r'(user_id|customer_id)="', before):
                assert after == '"', (country, made)
                carriers['key="value"'] += 1
            else:
                assert re.fullmatch(r"(/api/v\d)?/(users|members|customers)/", before) and not after, (country, made)
                carriers["path"] += 1
            assert re.fullmatch(UUID_V4 if made.format.startswith("UUID") else r"[0-9a-f]{24}|[0-9a-f]{32}", made.value), (country, made)
    assert set(carriers) == {"label: value", '"key": "value"', 'key="value"', "path"} and min(carriers.values()) > 300, carriers
    # no label and no syntax names a thing that is no person
    names = [label for form in forms.values() for labels in form.labels.values() for label in labels] + [syntax for form in forms.values() for syntax in form.syntax]
    assert not [name for name in names if re.search(r"request|trace|session|span|build|tenant|order|device|account", name, re.IGNORECASE)]


def test_a_short_encoded_template_stands_in_the_field_that_names_it():
    """Rule M04: only when the field name and the whole value fit in one window. The value has 24 to 64 characters; code inserts a string
    of more than 48 characters, which a writer does not copy exactly."""
    forms = registry_finance.FORMS["biometric_template_encoded_short"]
    assert taxonomy.ENTITY["biometric_template_encoded_short"].match == "placed_occurrence"
    lengths = collections.Counter()
    for country in ("GB", "FR", "DE", "BR"):
        named = {label for form in forms.values() for label in form.labels[LANGUAGE[country]]} | {syntax.partition("{}")[0].strip('"=: ') for form in forms.values() for syntax in form.syntax}
        assert all(re.search(r"(?i)template|gabarit|plantilla|vorlage|modelo", name) for name in named), named
        for one, made in thousand("biometric_template_encoded_short", country):
            assert made.text[:made.start].strip('"=: ') in named and made.text[made.end:] in ("", '"'), (country, made)
            if made.format.startswith("base64"):
                assert len(base64.b64decode(made.value, validate=True)) in (18, 24, 30, 32, 33, 42, 45, 46, 48), made
            else:
                assert re.fullmatch(r"[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{48}", made.value), made
            lengths[len(made.value)] += 1
    assert min(lengths) == 24 and max(lengths) == 64 and set(lengths) <= {24, 32, 40, 44, 48, 56, 60, 64}, lengths


def test_an_eticket_number_holds_the_code_of_an_airline():
    """13 digits: the accounting code of the airline and 10 digits. The optional check digit is not written (shape_only)."""
    written = collections.Counter()
    for _, made in thousand("eticket_number", "FR"):
        number = re.sub(r"[- ]", "", made.value)
        assert len(number) == 13 and number[:3] in registry_finance.AIRLINE_CODES, made
        written[re.sub(r"\d", "9", made.value)] += 1
    assert set(written) == {"999-9999999999", "999 9999999999", "9999999999999"}
    assert "eticket_number" in taxonomy.SHAPE_ONLY_TYPES and "UNVERIFIED" not in taxonomy.ENTITY["eticket_number"].notes
    assert set(formats_in("eticket_number", "FR", "travel")) == {"3-digit airline code + 10 digits"} and set(formats_in("eticket_number", "FR", "health")) == {"Unfit"}


def test_a_booking_and_a_ticket_stand_where_such_a_journey_is_named():
    rng = random.Random(61)
    rail, hotel, rental = "rail, 6 letters", "hotel confirmation, 10 digits", "rental"
    assert formats_on(rng, "travel_booking_reference", "travel_hotel_confirmation") == {hotel}
    assert formats_on(rng, "travel_booking_reference", "travel_rail_ticket") == {rail}
    assert formats_on(rng, "travel_booking_reference", "travel_car_rental") == {rental}
    assert formats_on(rng, "travel_booking_reference", "travel_agent_chat") == {rail, hotel, rental}
    by_rail, by_bus, code = "rail ticket number, 9 to 12 digits", "bus or coach ticket number, 10 digits", "ticket code of 8 capital letters and digits"
    assert formats_on(rng, "rail_or_bus_ticket_number", "travel_rail_ticket") == {by_rail, code}  # no bus ticket on a rail ticket
    assert formats_on(rng, "rail_or_bus_ticket_number", "travel_agent_chat") == {by_rail, by_bus, code}
    assert formats_on(rng, "rail_or_bus_ticket_number", "payroll_expense_claim") == {by_rail, by_bus}  # "Ticket code" alone names a ticket of travel only there
    assert "UNVERIFIED" not in taxonomy.ENTITY["travel_booking_reference"].notes


def test_a_biometric_file_number_stands_where_such_a_file_is_kept():
    afis, voice, iris = "fingerprint file number", "voiceprint enrolment id", "iris or palm enrolment id"
    number = "biometric_enrolment_or_file_number"
    assert set(formats_in(number, "FR", "police")) == {afis} and set(formats_in(number, "FR", "banking")) == {voice}
    # (fix round of wave 3: an immigration office keeps a fingerprint file; the iris and the palm are read at the gate of an airport)
    assert set(formats_in(number, "FR", "workplace")) == {iris} and set(formats_in(number, "FR", "immigration")) == {afis} and iris in formats_in(number, "FR", "travel")
    assert set(formats_in(number, "FR", "retail")) == {"Unfit"} and set(formats_in(number, "FR", "security")) == {afis, voice, iris}


def test_the_number_of_a_loan_is_no_account_of_a_payment():
    """Rule M07: BANK_ACCOUNT. But it has no bank code and no tag in a payment file: a sort code, a routing number and a BIC need another
    account on the sheet."""
    loan = "loan_or_credit_account_number"
    assert loan not in registry_finance._ACCOUNTS and loan not in makers.AFTER["bic_swift"]
    assert not [syntax for syntax, types in registry_finance.SYNTAX_TAGS.items() if loan in types]
    assert registry_finance.MIN_AGES[loan] == registry_finance.ADULT
    rng = random.Random(62)
    for country, code in (("GB", "bank_branch_code"), ("FR", "bic_swift"), ("US", "us_aba_routing_number")):
        for _ in range(40):
            one = in_document(rng, country, "form", document_type="banking_loan_application")
            beside = dataclasses.replace(one, values={loan: makers.make(loan, rng, one)})
            with pytest.raises(makers.Unfit, match="does not hold"):
                makers.make(code, rng, beside)
    minor = aged(in_document(rng, "DE", "form"), 17)
    with pytest.raises(makers.Unfit, match="under 18"):
        makers.make(loan, rng, minor)


def table_tags(document_type: str) -> set[str]:
    """Every tag under which the tables of the module show a value of the sheet in a file of this document type."""
    tags = {tag for by_format in registry_finance.SYNTAX_TAGS[registry_finance.SYNTAX_FILES[document_type]].values() for of_format in by_format.values() for tag in of_format}
    for tag in registry_finance.FILE_TAGS.get(document_type, {}).values():
        tags |= {tag} if isinstance(tag, str) else set(tag.values())
    return tags


def test_no_value_of_the_sheet_stands_under_a_tag_without_a_label():
    """Decision D40, B2: the number of a statement (:28C:), the references and the balances of a statement line, the ids of the header
    records and the control totals of the trailer records of a BAI2 file have no label. The sheet builder gives them as plain numbers:
    the tables of this module show no value of the sheet under their tags, and no date of the sheet (the files write YYMMDD).
    Fix round of wave 2: the same holds for the value date of an MT103. Until then the sheet gave it under :32A: in the date style of
    the sheet (22 of 22 sheets of three plans: ":32A:2026-08-15"), and the code rule for YYMMDD could never read a new MT103."""
    assert table_tags(MT940) == {":20:", ":25:", ":86:"} and table_tags(BAI2) == {"03", "16", "88"}
    assert table_tags(MT103) == {":20:", ":50K:", ":59:", ":70:", ":52A:", ":57A:", ":53A:", ":56A:"}
    assert not table_tags(MT940) & {":28C:", ":60F:", ":61:", ":62F:", ":64:"} and not table_tags(BAI2) & {"01", "02", "49", "98", "99"}
    for document_type in (MT103, MT940, BAI2):
        assert registry_finance.file_tag(document_type, "date_event", makers.whole("2026-03-17", "ISO", "Date")) is None
        assert registry_finance.file_tag(document_type, "datetime_timestamp", makers.whole("2026-03-17T09:14:00", "ISO", "Created")) is None
        assert "date_event" in taxonomy.DOCUMENT[document_type].entity_types  # a background type of the list: the syntax has no tag for it
    notes = taxonomy.DOCUMENT[MT103].notes  # the writer writes the field: the notes say its form
    assert ":32A:" in notes and "YYMMDD" in notes


def test_an_mt103_holds_the_invoice_of_its_remittance_information_and_a_company_as_the_beneficiary():
    """Fix round of wave 2. Without the date of the sheet an MT103 sheet held 5 values where a file of fixed-width records needs 6
    (taxonomy.MIN_SHEET_VALUES): a plan of 300 sheets with a test floor of 4% held 0 sheets of the type. Field :70: (remittance
    information) names the invoice or the payment reference, and the beneficiary of field :59: can be a company (decision D40, B3: a
    name in capitals is PERSON_NAME or ORGANIZATION). The reference of the message keeps the tag :20: of its maker."""
    tag, rng = registry_finance.file_tag, random.Random(75)
    assert {"company_name", "order_invoice_ticket_number", "payment_reference_structured"} <= set(taxonomy.DOCUMENT[MT103].entity_types)
    assert tag(MT103, "company_name", makers.whole("Keller Logistik GmbH", "with legal form", "Firma")) == ":59:"
    for country in ("FR", "DE", "IT", "BR"):
        one = in_file(rng, country, MT103)
        invoice, reference = makers.make("order_invoice_ticket_number", rng, one), makers.make("transaction_reference", rng, one)
        assert invoice.format == "invoice" and tag(MT103, "order_invoice_ticket_number", invoice) == ":70:", (country, invoice)
        if makers.serves("payment_reference_structured", country, LANGUAGE[country]):  # the structured reference of a SEPA country
            assert tag(MT103, "payment_reference_structured", makers.make("payment_reference_structured", rng, one)) == ":70:"
        assert reference.cue == tag(MT103, "transaction_reference", reference) == ":20:"
    # the types that a sheet of the type can hold at once, each under a tag: 6 or more in every country of the project
    for country in taxonomy.COUNTRY_KEYS:
        types = {entity_type.id for entity_type in taxonomy.sheet_entity_types(MT103, country) if makers.serves(entity_type.id, country, LANGUAGE[country])}
        account = f"bank_account_{registry_finance.ISO_CODES.get(country, country).lower()}"
        assert {"transaction_reference", "person_name_listed_form", "postal_address_full", account, "bic_swift", "company_name", "order_invoice_ticket_number"} <= types, country
    assert taxonomy.MIN_SHEET_VALUES[taxonomy.DOCUMENT[MT103].layout] == 6


def test_the_tags_of_a_statement_and_of_a_bai2_file():
    """Decision D40, B1 and B3. An account string is BANK_ACCOUNT under every tag: the account of the statement under :25: (an IBAN in the
    countries that have one), the IBAN of the other party in :86:, an account of a BAI2 file in a record 03. The reference of field :20:
    is REFERENCE_NUMBER and the BIC is BANK_ROUTING_CODE. The maker gives the tag of the reference and of the account of the country;
    the values of the line of information keep the cue of their maker, and the sheet shows them under the tag (file_tag): the sheet
    builder takes the cue of a maker once on a sheet, and a statement holds several lines of information."""
    rng, ibans, tag = random.Random(63), 0, registry_finance.file_tag
    for country in taxonomy.COUNTRY_KEYS:
        account_type = f"bank_account_{registry_finance.ISO_CODES.get(country, country).lower()}"
        for _ in range(30):
            in_statement, in_bai = in_file(rng, country, MT940), in_file(rng, country, BAI2)
            for one, of_reference in ((in_statement, ":20:"), (in_bai, "16")):
                reference = makers.make("transaction_reference", rng, one)
                assert reference.cue == of_reference and reference.format.startswith("SWIFT sender's reference") and re.fullmatch(r"[A-Z0-9]{8,16}", reference.value)
                assert tag(one.document_type, "transaction_reference", reference) == of_reference
            account, other = makers.make(account_type, rng, in_statement), makers.make("iban_other_country", rng, in_statement)
            assert account.cue == tag(MT940, account_type, account) == ":25:" and makers.pieces(account_type, account)[-1].label_class == "BANK_ACCOUNT", (country, account)
            assert tag(MT940, "iban_other_country", other) == ":86:" and makers.pieces("iban_other_country", other)[0].label_class == "BANK_ACCOUNT"
            ibans += registry_finance.IBAN_VALUE.fullmatch(account.value) is not None
            assert makers.make(account_type, rng, in_bai).cue == tag(BAI2, "iban_other_country", makers.make("iban_other_country", rng, in_bai)) == "03"
            bic = makers.make("bic_swift", rng, dataclasses.replace(in_statement, values={account_type: account}))
            assert tag(MT940, "bic_swift", bic) == ":86:" and tag(BAI2, "bic_swift", bic) == "88" and makers.pieces("bic_swift", bic)[0].label_class == "BANK_ROUTING_CODE"
            invoice = makers.make("order_invoice_ticket_number", rng, in_statement)
            assert invoice.format == "invoice" and tag(MT940, "order_invoice_ticket_number", invoice) == ":86:" and tag(BAI2, "order_invoice_ticket_number", invoice) == "88"
            cues = {account.cue, other.cue, bic.cue, invoice.cue, reference.cue}
            assert len(cues) == 5, cues  # five cues of makers: one sheet can hold the five values
    assert ibans > 250  # 12 of the 19 countries write their account as an IBAN
    name, firm = makers.whole("KELLER MARTA", "embossed card form", "Name"), makers.whole("Keller Logistik GmbH", "with legal form", "Firma")
    assert registry_finance.file_tag(MT940, "person_name_listed_form", name) == registry_finance.file_tag(MT940, "company_name", firm) == ":86:"
    assert registry_finance.file_tag(BAI2, "person_name_listed_form", name) == registry_finance.file_tag(BAI2, "company_name", firm) == "88"
    # the sheet builder takes a cue once on a sheet, the tags that it shows too: the cue 16 of the reference is the tag of no other value
    assert "16" not in registry_finance.FILE_TAGS[BAI2].values() and ":20:" not in registry_finance.FILE_TAGS[MT940].values()
    assert not {":25:", "03"} & {tag for document_type in (MT940, BAI2) for key, tag in registry_finance.FILE_TAGS[document_type].items() if key != "iban_other_country"}
    assert registry_finance.SYNTAX_FILES[MT940] == "SWIFT MT940" and registry_finance.SYNTAX_FILES[BAI2] == "BAI2"
    assert taxonomy.DOCUMENT[MT940].layout == taxonomy.DOCUMENT[BAI2].layout == "fixed_width"
    assert set(taxonomy.CORE_TYPES[MT940]) == {f"bank_account_{iso.lower()}" for iso in registry_finance.BBANS if iso not in ("NL", "LU")} | {
        "bank_account_us", "bank_account_au", "bank_account_ca", "bank_account_mx", "bank_account_ar", "bank_account_co"}


@pytest.mark.parametrize("document_type", (MT103, MT940, BAI2))
def test_every_value_of_a_bank_message_stands_under_a_tag_of_its_table(document_type):
    """Every entity type that a sheet of the document type can draw is shown under a tag of the tables, or the sheet does not take it
    (file_tag None): never under a form label."""
    makers.load_all()
    rng, shown, left_out = random.Random(f"tags {document_type}"), collections.Counter(), set()
    for country in SYNTAX_COUNTRIES:
        account = f"bank_account_{registry_finance.ISO_CODES.get(country, country).lower()}"
        for entity_type in taxonomy.sheet_entity_types(document_type, country):
            if entity_type.source == "annotator" or not makers.serves(entity_type.id, country, LANGUAGE[country]):
                continue
            for _ in range(30):
                one = in_file(rng, country, document_type)
                beside = {} if entity_type.id in (account, "company_name") else {
                    **company(), account: makers.make(account, rng, dataclasses.replace(one, document_type="", label_style="words"))}
                try:
                    made = makers.make(entity_type.id, rng, dataclasses.replace(one, values=beside))
                except makers.Unfit:
                    continue
                tag = registry_finance.file_tag(document_type, entity_type.id, made)
                if tag is None:
                    left_out.add(entity_type.id)
                else:
                    assert tag in table_tags(document_type), (country, entity_type.id, tag)
                    shown[entity_type.id] += 1
    assert left_out <= {"date_event"}  # a bank message has no tag for a date of the sheet
    always = {"transaction_reference", "bic_swift", "iban_other_country", "person_name_listed_form"}
    others = {MT103: {"person_family_name", "address_unit", "city", "country", "company_name", "order_invoice_ticket_number"},
              MT940: {"company_name", "order_invoice_ticket_number"},
              BAI2: {"company_name", "order_invoice_ticket_number", "bank_or_insurer_name"}}
    assert always | others[document_type] <= set(shown)


def test_the_tag_of_a_party_of_an_mt103_follows_the_role_of_its_person():
    """Item C3 of gate G2: the maker drew the tag of an account of an MT103 from :50K: and :59:, so the account of the ordering
    customer stood under the field of the beneficiary. ROLE_TAGS names the field of each party: a value of a person with such a
    role stands under the tag of that role (syntax_tags for an account, file_tag for a name or an address). A context without a
    role keeps both tags, as before."""
    payer, beneficiary = taxonomy.SCENE[MT103].main_person, taxonomy.SCENE[MT103].other_roles[0]
    assert registry_finance.ROLE_TAGS == {MT103: {payer: ":50K:", beneficiary: ":59:"}}
    rng = random.Random(77)
    for country in ("DE", "FR", "GB", "US", "BR"):
        account = f"bank_account_{registry_finance.ISO_CODES.get(country, country).lower()}"
        for role, tag in ((payer, ":50K:"), (beneficiary, ":59:")):
            in_message = dataclasses.replace(in_file(rng, country, MT103), role=role)
            assert {makers.make(type_id, rng, in_message).cue for type_id in (account, "iban_other_country") for _ in range(20)} == {tag}
            name = makers.make("person_name_listed_form", rng, in_message)
            assert registry_finance.file_tag(MT103, "person_name_listed_form", name, role) == tag
            assert registry_finance.file_tag(MT103, account, makers.make(account, rng, in_message), role) == tag
        assert {makers.make(account, rng, in_file(rng, country, MT103)).cue for _ in range(60)} == {":50K:", ":59:"}  # no role: either field
    firm = makers.whole("MARLOW FENWICK GROUP LIMITED", "upper case", "Company")
    assert registry_finance.file_tag(MT103, "company_name", firm) == ":59:"  # a company without a person is the beneficiary
    assert registry_finance.file_tag(MT103, "transaction_reference", makers.whole("QM202268969350", "SWIFT sender's reference", ":20:"), beneficiary) == ":20:"
    assert registry_finance.file_tag(MT940, "person_name_listed_form", makers.whole("ANNA BERG", "upper case", "Name"), "the account holder") == ":86:"


def test_an_mt103_names_a_party_by_the_surname_alone_and_its_street_with_the_flat():
    """ranked.md, action 6: a surname alone and a street address with a flat number stand in the party fields of a payment message. The
    region of the beneficiary has the tag :59: like the town and the country (label space v2 split LOCATION)."""
    assert {"person_family_name", "address_unit", "person_name_listed_form", "postal_address_full"} <= set(taxonomy.DOCUMENT[MT103].entity_types)
    tag, rng = registry_finance.file_tag, random.Random(64)
    for country in ("US", "FR", "ES", "IT", "BR"):
        one = in_file(rng, country, MT103)
        assert tag(MT103, "person_family_name", makers.make("person_family_name", rng, one)) == ":50K:"
        assert tag(MT103, "address_unit", makers.make("address_unit", rng, one)) == ":50K:"
    assert taxonomy.ENTITY["region_or_state"].label_class == "REGION_OR_COUNTRY"
    assert tag(MT103, "region_or_state", makers.whole("Toscana", "name", "Regione")) == tag(MT103, "country", makers.whole("Italia", "name", "Paese")) == ":59:"


# ---------- fix round of wave 2 ----------

def test_a_file_of_a_fixed_syntax_holds_an_account_as_one_string_of_the_syntax():
    """Review of wave 2. Three plans of 300 sheets: 58 of 85 IBANs of the three bank messages had the groups of four of a letter or were
    in lower case (":25:DE09 4095 0576 3631 4990 53", "nl44rabo8269586435" in a record 03), and 3 accounts held "/" ("Ag. 8260 C/C
    01345-7", "625425400 / 5144427162"), which starts the account line of an MT103 and ends a record of a BAI2 file. In a file of a
    fixed syntax an IBAN is unbroken and in capitals; a bank message holds the account alone, without a routing number piece (decision
    D40, B1: the account string is BANK_ACCOUNT)."""
    rng, ibans, shapes = random.Random(71), collections.Counter(), collections.Counter()
    for country in taxonomy.COUNTRY_KEYS:
        account_type = f"bank_account_{registry_finance.ISO_CODES.get(country, country).lower()}"
        for document_type in (*registry_finance.BANK_MESSAGES, "banking_iso20022_file", "payments_einvoice_xml"):
            for entity_type_id in (account_type, "iban_other_country"):
                for _ in range(40):
                    made = makers.make(entity_type_id, rng, in_file(rng, country, document_type))
                    if registry_finance.IBAN_VALUE.fullmatch(made.value):
                        assert re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", made.value), (country, document_type, made)
                        ibans[document_type] += 1
                    if document_type in registry_finance.BANK_MESSAGES:
                        assert not re.search(r"[/,a-z]", made.value), (country, document_type, made)
                        assert [piece.label_class for piece in makers.pieces(entity_type_id, made)] == ["BANK_ACCOUNT"], (country, document_type, made)
                        shapes[made.format] += 1
    assert min(ibans.values()) > 900 and set(ibans) == {*registry_finance.BANK_MESSAGES, "banking_iso20022_file", "payments_einvoice_xml"}
    assert not {"routing + account", "sort code + account", "agência + conta"} & set(shapes)
    for document_type in registry_finance.BANK_MESSAGES:  # BSB and account number in one string (":25:032002123465")
        assert all(re.fullmatch(r"\d{12,15}", makers.make("bank_account_au", rng, in_file(rng, "AU", document_type)).value) for _ in range(40))
    assert any(" " in makers.make("bank_account_au", rng, in_document(rng, "AU", "form", document_type="banking_transfer_order")).value for _ in range(40))
    assert {"labelled", "IBAN, 22 characters", "IBAN, 29 characters (rare)"} <= set(shapes)  # the account of the US, of Great Britain and of Brazil in a message
    assert set(registry_finance.BANK_MESSAGES) == {MT103, MT940, BAI2}
    # a letter, a form and a statement keep the print forms
    printed = [makers.make("bank_account_de", rng, in_document(rng, "DE", "form", document_type="banking_transfer_order")).value for _ in range(100)]
    assert any(" " in value for value in printed) and any(value.islower() for value in printed)
    on_form = formats_on(rng, "bank_account_us", "banking_transfer_order", "US") | formats_on(rng, "bank_account_gb", "banking_transfer_order", "GB")
    assert {"routing + account", "sort code + account"} <= on_form and "agência + conta" in formats_on(rng, "bank_account_br", "banking_transfer_order", "BR")


def test_an_eticket_number_never_passes_the_check_of_a_card_number():
    """Review of wave 2: 29 of 300 e-ticket numbers (310 of 3,000 in the fix round) passed the Luhn check of a card number in 13 digits.
    The rule of the sheet builder says that such a string is a card number under every name (wide_sheets.passes_card_check)."""
    rng = random.Random(72)
    values = [makers.make("eticket_number", rng, context(rng, "FR", "form")).value for _ in range(3000)]
    assert not [value for value in values if luhn(re.sub(r"[- ]", "", value))]
    assert len({value[-1] for value in values}) == 10 and len(set(values)) == 3000  # every last digit is still made


def test_the_masked_address_of_an_address_in_words():
    """Review of wave 2: an e-mail value that the sheet says in words holds no "@" (decision D40, P2: "tessa.morgan at example dot
    org"), and the masked address was built from an empty local part: IndexError. It is read as the address that it spells."""
    rng = random.Random(73)
    spoken = {"en": "tessa.morgan at example dot org", "fr": "tessa.morgan arobase example point org", "de": "tessa.morgan at example Punkt org"}
    for country, lang in (("GB", "en"), ("FR", "fr"), ("DE", "de")):
        sheet = dataclasses.replace(context(rng, country, "transcript"), values={"email_address_personal": makers.whole(spoken[lang], "in words", "E-mail")})
        assert re.fullmatch(r"t\*{3,5}@example\.org", registry_finance._masked_email(rng, sheet))
        assert re.fullmatch(r"t(…|\.\.\.)n@example\.org", registry_finance._masked_email_ends(rng, sheet))
        written = dataclasses.replace(sheet, values={"email_address_work": makers.whole("t.morgan@firm.example", "initial.surname", "E-mail")})
        assert registry_finance._mailbox(rng, written) == ("t.morgan", "firm.example")


def test_every_format_of_a_type_of_round_5_has_a_document_type_that_holds_it():
    """Review of wave 2: each new type stood on one document type, and three types had formats that no listed document type could
    make (300 of 300 biometric file numbers were "fingerprint file number"; "rental" and "bus or coach ticket number" 0 of 300). The
    class then shows one constant format. Each format now has a document type; the list reviews of wave 3 add the others."""
    rng = random.Random(74)
    for entity_type_id in ROUND_5_TYPES:
        listing = [document.id for document in taxonomy.DOCUMENT_TYPES if entity_type_id in document.entity_types]
        made = set().union(*(formats_on(rng, entity_type_id, document_type, country, 60) for document_type in listing for country in ("DE", "US")))
        assert made - {"Unfit"} == set(registry_finance.FORMS[entity_type_id]), (entity_type_id, listing)
    number, voice, iris = "biometric_enrolment_or_file_number", "voiceprint enrolment id", "iris or palm enrolment id"
    assert formats_on(rng, number, "support_identity_verification") == {voice} and formats_on(rng, number, "it_helpdesk_access_ticket") == {iris}
    assert formats_on(rng, "travel_booking_reference", "travel_car_rental") == {"rental"}
    assert "bus or coach ticket number, 10 digits" in formats_on(rng, "rail_or_bus_ticket_number", "payroll_expense_claim")
    # (until wave 3 no form, table or file listed a biometric number; the document lists of wave 3, package doc-lists, put the file
    # number on the forms of the police and of identity documents, where a real form holds it)


def test_the_account_of_a_statement_belongs_to_the_holder_of_the_account():
    """Review of wave 2: the sheet builder gives every value of a file to the main person of its scene, and the scenes named "the
    counterparty of one movement" and "the payer or the payee of one transaction": the account of field :25: and of a record 03
    belonged to the other party on every sheet (26 of 26 statement sheets and 28 of 28 BAI2 sheets of three plans). The main person
    is the holder of the account; the line that names the person is a transfer between two accounts of the holder."""
    statement, file = taxonomy.SCENE[MT940], taxonomy.SCENE[BAI2]
    assert statement.main_person.startswith("the account holder (field :25:") and ":86:" in statement.main_person and not statement.other_roles
    assert file.main_person.startswith("the holder of an account of the file (record 03") and not file.other_roles
    for scene in (statement, file):
        assert not re.search(r"counterparty|payer|payee", scene.main_person) and "transfer" in scene.main_person
    assert "company" not in file.topic


# ---------- build round 5, wave 3, package legal-dates: citations, court numbers, civil records, the head of a payment file ----------

EU_LAW = ("GB", "IE", "FR", "BE", "ES", "DE", "AT", "IT", "PT")
CITATION_CLASSES = {"date_event": "DATE", "person_family_name": "PERSON_NAME", "person_initials": "PERSON_NAME", "company_name": "ORGANIZATION",
                    "case_citation": "CASE_NUMBER"}
OTHERS = {"en": " and Others", "fr": " e.a.", "es": " y otros", "de": " u. a.", "it": " e a.", "pt": " e o."}
BETWEEN_PARTIES = {"en": " and ", "fr": " et ", "es": " y ", "de": " und ", "it": " e ", "pt": " e "}
OTHER_RECORDS = {"birth": r"mariage|marriage|heirat|ehe|matrimonio|casamento|décès|death|sterbe|morte|óbito|defunción",
                 "marriage": r"naissance|birth|geburt|nascita|nascimento|nacimiento|décès|death|sterbe|morte|óbito|defunción",
                 "death": r"naissance|birth|geburt|nascita|nascimento|nacimiento|mariage|marriage|heirat|ehe|matrimonio|casamento"}


def year_of_filing(number: str) -> int:
    """The year in which a case of the EU courts was filed: the court took its first case in 1954."""
    two_digits = int(number[-2:])
    return (1900 if two_digits >= 54 else 2000) + two_digits


def test_the_numbers_of_the_eu_courts_and_of_three_more_countries():
    """Spec task 1 and lead item C4: court_case_number gets the forms of the courts of the European Union (decision D40, J2:
    "C‑209/03", "T‑12/19") and, after the web check, the forms of France, Portugal and Mexico. A case of the EU courts is
    the own case of an opinion or a judgment of a higher court and of the rows cut from one (fix round: registry_finance.EU_COURT_DOCUMENTS;
    its test is test_a_case_of_the_eu_courts_is_the_own_case_only_of_a_text_of_such_a_court); every other document has the national form.
    Batch 5, item S7: the third form of decision D40 ("106/77", the years before 1989) is no own number any more; a citation keeps it."""
    assert set(served("court_case_number")) == {"US", "MX", *EU_LAW}
    forms = registry_finance.FORMS["court_case_number"]
    court, general = (next(name for name in forms if name.startswith(start)) for start in ("EU Court of Justice", "EU General Court"))
    rng, shapes = random.Random(80), {court: r"C[-‑][1-9]\d{0,2}/\d\d", general: r"T[-‑][1-9]\d{0,2}/\d\d"}
    seen = collections.Counter()
    for country in EU_LAW:
        for _ in range(300):
            made = makers.make("court_case_number", rng, in_document(rng, country, "short_text", document_type="legal_citation_rows"))
            seen[country, made.format.split(",")[0].split(" (")[0]] += 1
            if made.format in shapes:
                assert re.fullmatch(shapes[made.format], made.value), made
                assert 1989 <= year_of_filing(made.value) <= TODAY.year, made
    assert all(seen[country, "EU Court of Justice"] >= 20 and seen[country, "EU General Court"] >= 5 for country in EU_LAW)
    assert not [key for key in seen if key[1].startswith("EU Court before")], seen  # item S7
    # 1 of 4 such texts is of the supreme court of the country, where the country has a verified form
    assert all(45 <= seen[country, country] <= 110 for country in ("FR", "PT", "DE")) and "‑" in "".join(sorted(shapes.values())), seen
    for country in ("FR", "PT", "DE"):
        judgment = [makers.make("court_case_number", rng, in_document(rng, country, "prose", document_type="legal_judgment")) for _ in range(100)]
        assert all(made.format.startswith(f"{country},") for made in judgment), country
    values = {country: [makers.make("court_case_number", rng, in_document(rng, country, "form", document_type="public_birth_certificate")) for _ in range(60)]
              for country in ("FR", "PT", "MX")}
    assert all(re.fullmatch(r"\d\d/\d{5}", made.value) and made.format.startswith("FR,") for made in values["FR"])
    assert all(re.fullmatch(r"[1-9]\d{0,3}/\d\d\.\d[A-Z0-9]{5}(\.[A-Z]\d)?", made.value) for made in values["PT"])
    assert all(re.fullmatch(r"[1-9]\d{0,3}/20\d\d(-[IVX]+)?", made.value) for made in values["MX"]) and any("-" in made.value for made in values["MX"])
    for country in ("IT", "ES", "GB"):  # no national form: the certificate of a registry office names no case of the EU courts
        with pytest.raises(makers.Unfit):
            makers.make("court_case_number", rng, in_document(rng, country, "form", document_type="public_birth_certificate"))


def citations(country: str, count: int = 400) -> list[Made]:
    rng = random.Random(f"citations {country}")
    return [makers.make("case_citation", rng, in_document(rng, country, "prose", document_type="legal_case_law_opinion")) for _ in range(count)]


@pytest.mark.parametrize("country", EU_LAW)
def test_a_citation_has_a_date_its_parties_and_a_case_number(country):
    """Spec task 1 (decision D40, J1 to J6): one citation string with the pieces date (DATE), party (PERSON_NAME or ORGANIZATION, half
    each; two parties are two pieces; "and Others" stays outside) and case number (CASE_NUMBER). The ECLI code and the number of the
    paragraph have no piece. The year of the ECLI code is the year of the date, and the case was not filed after it."""
    lang, seen = LANGUAGE[country], collections.Counter()
    assert taxonomy.ENTITY["case_citation"].label_class == "CASE_NUMBER" and taxonomy.ENTITY["case_citation"].match == "every_occurrence"
    for made in citations(country):
        text, parts = made.text, [(made.text[part.start:part.end], part.label_class, part.entity_type) for part in made.parts]
        assert made.value == text and all(CITATION_CLASSES[entity_type] == label_class for _, label_class, entity_type in parts), made
        classes = [label_class for _, label_class, _ in parts]
        assert classes[0] == "DATE" and classes[-1] == "CASE_NUMBER" and classes.count("DATE") == classes.count("CASE_NUMBER") == 1, made
        ecli = re.search(r"(?:ECLI:)?EU:[CT]:((?:19|20)\d\d):\d{1,3}\b|ECLI:(?:DE|FR|ES|PT):[A-Z]+:((?:19|20)\d\d):[A-Za-z0-9.]+", text)
        assert ecli and all(part.end <= ecli.start() or part.start >= ecli.end() for part in made.parts), made  # the ECLI code has no piece
        year = int(re.search(r"(?:19|20)\d\d", parts[0][0]).group())
        assert int(ecli.group(1) or ecli.group(2)) == year and 1960 <= year <= TODAY.year, made
        number = parts[-1][0]
        if made.format != registry_finance.eu_citation_format(lang):
            assert classes == ["DATE", "CASE_NUMBER"] and made.format.startswith(country), made
            seen["national"] += 1
            continue
        assert country in made.format.removeprefix("EU court (").rstrip(")").split(", ") and re.fullmatch(r"(?:[CT][-‑])?[1-9]\d{0,2}/\d\d", number), made
        assert year_of_filing(number) <= year and (number[0] in "CT") == (year_of_filing(number) >= 1989), made
        names = parts[1:-1]
        assert 1 <= len(names) <= 2 and {label_class for _, label_class, _ in names} <= {"PERSON_NAME", "ORGANIZATION"}, made
        assert not any(re.search(r"\b(?:GmbH|Ltd|SARL|S\.A|S\.L|S\.p\.A|Lda|Ltda)\.?$|,", name) for name, _, _ in names), made
        after = text[made.parts[1].end:]
        if len(names) == 2:
            assert text[made.parts[1].end:made.parts[2].start] == BETWEEN_PARTIES[lang] and names[0][0] != names[1][0], made
        elif after.startswith(OTHERS[lang]):
            seen["and others"] += 1
        seen[len(names)] += 1
        seen[names[0][1]] += 1
        seen[names[0][2]] += 1
        seen["before 1989"] += year < 1989
        seen["before 1980"] += year < 1980
    eu = seen[1] + seen[2]
    assert 0.38 <= seen["PERSON_NAME"] / eu <= 0.62 and seen[2] >= 30 and seen["and others"] >= 30 and seen["person_initials"] >= 8, seen
    assert seen["before 1989"] >= 20 and seen["before 1980"] >= 5 and (seen["national"] >= 60) == (country in ("DE", "FR", "ES", "PT")), seen
    if country not in ("DE", "FR", "ES", "PT"):
        assert not seen["national"]


def test_a_citation_stands_in_a_recent_document_and_has_a_label_on_a_form():
    """A document with a date before 2014 holds no citation (no court printed an ECLI code then). On a form or in a table the citation
    stands under a field label of its language; in running text it has no carrier."""
    rng = random.Random(85)
    early = Context("fr", "FR", "prose", person(rng, "FR"), POOLS["FR"], datetime.date(1998, 5, 4), document_type="legal_judgment")
    with pytest.raises(makers.Unfit):
        makers.make("case_citation", rng, early)
    for country in EU_LAW:
        made = makers.make("case_citation", rng, in_document(rng, country, "form", document_type="legal_pleading"))
        assert made.cue in registry_finance.CITATION_LABELS[LANGUAGE[country]] and made.text == made.value and made.style == "citation"
    assert set(served("case_citation")) == set(EU_LAW) and taxonomy.status("case_citation") == "shape_only"


def test_no_maker_of_the_module_fails_on_a_date_of_long_ago():
    """Spec task 4 (decision D40, E1): the date of some letters, decisions and certificates lies between 1970 and 2015. A maker reads
    the date of the sheet as today: every type of the module gives a value or makers.Unfit on such a date, never another error. A
    scan of all makers found two: the British plate of the format of 2001 and the Irish plates had no year to draw before their start."""
    rng, made = random.Random(86), collections.Counter()
    for today in (datetime.date(1970, 3, 1), datetime.date(1986, 7, 15), datetime.date(1999, 12, 31), datetime.date(2008, 2, 29), datetime.date(2015, 12, 31)):
        for entity_type_id in IDS:
            for country in served(entity_type_id):
                one = person(rng, country)
                adult = Person(one.given, one.family, one.sex, today.replace(year=today.year - 40, day=1), one.birth_place)
                for layout in ("prose", "form"):
                    try:
                        value = makers.make(entity_type_id, rng, Context(LANGUAGE[country], country, layout, adult, POOLS[country], today))
                    except makers.Unfit:
                        made[entity_type_id, today.year, "unfit"] += 1
                        continue
                    made[entity_type_id, today.year, value.format] += 1
    assert made["plate_gb", 1986, "older"] == 2 and not made["plate_gb", 1999, "since 2001, area + age + 3 letters"] and made["plate_ie", 1970, "unfit"] == 2
    assert made["plate_ie", 1999, "before 2013"] == 2 and made["plate_ie", 2015, "year + period, county, number"] + made["plate_ie", 2015, "before 2013"] == 2
    assert not [key for key in made if key[0] == "case_citation" and key[2] != "unfit" and key[1] < 2014]


def test_the_number_of_a_civil_record_names_the_record_of_its_document():
    """Lead item C6. Review of build round 5: 5 of 26 numbers of a civil record stood under the cue of another record ("Acte de
    naissance n°" on a marriage certificate, "Atto di morte n." on a name change decree), and every German number was one of the
    register of births ("G 3249/1980" on a death certificate)."""
    rng, letters = random.Random(82), collections.Counter()
    kinds = {"public_birth_certificate": "birth", "public_marriage_certificate": "marriage", "public_death_certificate": "death",
             "legal_inheritance_certificate": "death", "legal_name_change_decree": "birth", "community_parish_register": "birth"}
    for document_type, kind in kinds.items():
        for country in ("FR", "DE", "IT", "MX"):
            for layout in (taxonomy.DOCUMENT[document_type].layout, "prose"):
                for _ in range(40):
                    one = in_document(rng, country, layout, document_type=document_type)
                    made = makers.make("civil_registry_record_number", rng, one)
                    assert not re.search(OTHER_RECORDS[kind], made.cue, re.IGNORECASE), (document_type, country, made)
                    if country == "DE":
                        letter, year = made.value[0], int(made.value.rpartition("/")[2])
                        assert letter == {"birth": "G", "marriage": "E", "death": "S"}[kind], (document_type, made)
                        assert {"birth": year == one.person.birth.year, "marriage": one.person.birth.year + 18 <= year <= TODAY.year,
                                "death": TODAY.year - 1 <= year <= TODAY.year}[kind], (document_type, made, one.person.birth)
                        letters[letter] += 1
    assert min(letters[letter] for letter in "GES") >= 80, letters
    child = aged(in_document(rng, "DE", "form", document_type="public_marriage_certificate"), 9)
    with pytest.raises(makers.Unfit):
        makers.make("civil_registry_record_number", rng, child)


def test_a_reservation_dump_has_a_line_for_the_invoice_beside_the_booking_reference():
    """Lead item C4: the labelled neighbour of a booking reference (taxonomy.LABELLED_TWINS: an order or invoice number) had no tag in
    a reservation dump, so the sheet took none (13 of 61 booking references of a plan). The remark line RMK holds the invoice number."""
    assert taxonomy.LABELLED_TWINS["flight_booking_reference"] == "order_invoice_ticket_number"
    rng = random.Random(83)
    for country in ("GB", "FR", "DE", "BR"):
        made = [makers.make("order_invoice_ticket_number", rng, in_file(rng, country, "travel_pnr_dump")) for _ in range(40)]
        assert {one.cue for one in made} == {"RMK"} and {one.format for one in made} == {"invoice"}, country
        assert all(registry_finance.file_tag("travel_pnr_dump", "order_invoice_ticket_number", one) == "RMK" and one.text == one.value for one in made)


def test_the_message_id_and_the_batch_id_of_a_payment_file_are_references():
    """Lead decision B12 (one rule): ":20:", MsgId, PmtInfId and EndToEndId are REFERENCE_NUMBER. The id of the message and of the batch
    of an ISO 20022 file stand in the head of the file, outside the record of a payment: the module gives them with their tag as cue."""
    rng = random.Random(84)
    assert taxonomy.ENTITY[registry_finance.HEAD_REFERENCE_TYPE].label_class == "REFERENCE_NUMBER"
    assert {document: tuple(tags) for document, tags in registry_finance.HEAD_REFERENCES.items()} == {"banking_iso20022_file": ("MsgId", "PmtInfId")}
    values = collections.Counter()
    for _ in range(300):
        made = registry_finance.head_references(rng, in_file(rng, "FR", "banking_iso20022_file"))
        assert [one.cue for one in made] == ["MsgId", "PmtInfId"] and all(one.text == one.value and not one.parts for one in made)
        for one in made:
            assert re.fullmatch(r"[A-Z0-9-]{8,35}", one.value) and not one.value.replace("-", "").isdigit(), one  # never the digits of a card number
            assert registry_finance.file_tag("banking_iso20022_file", "transaction_reference", one) == one.cue
            values[one.cue, one.value] += 1
    assert len(values) >= 560
    assert registry_finance.head_references(rng, in_file(rng, "FR", MT103)) == [] and registry_finance.head_references(rng, context(rng, "FR")) == []
    end_to_end = makers.make("transaction_reference", rng, in_file(rng, "FR", "banking_iso20022_file"))
    assert end_to_end.cue == "EndToEndId" and registry_finance.file_tag("banking_iso20022_file", "transaction_reference", end_to_end) == "EndToEndId"


# ---------- build round 5, wave 3, fix round of package legal-dates (the reviews of gate G3) ----------

EU_FORM = r"(?:[CT][-‑])?[1-9]\d{0,2}/\d\d"
NO_NATIONAL_FORM = ("GB", "IE", "BE", "ES", "AT", "IT")  # the countries of EU law whose national court number is not verified


def test_a_case_of_the_eu_courts_is_the_own_case_only_of_a_text_of_such_a_court():
    """Review of gate G3: 51 of 61 court numbers of 1,500 sheets had a form of the EU courts, 38 of 38 in the six countries without
    a national form: "Case reference 197/73" on a British summons of 2022, eight rows "208/58" to "475/83" under "Numéro de rôle
    général" in a French docket. A number of the EU courts is the own number of an opinion or a judgment of a higher court and of the
    rows that were cut from one. Every other document has the national form of its country, or no court number.
    Batch 5, item S7 (pilot 5: 8 wrong, 5 unclear, 2 ok of 15 old-form own numbers of row sheets): the form of the years before 1989
    ("106/77") is no own number of a sheet. Its year, 1954 to 1988, had no link to the date of the sheet, and a row sheet is never
    old. An old number stays in a citation (test_a_citation_has_a_date_its_parties_and_a_case_number)."""
    rng = random.Random(90)
    court, general = (next(name for name in registry_finance.FORMS["court_case_number"] if name.startswith(start))
                      for start in ("EU Court of Justice", "EU General Court"))
    assert not [name for name in registry_finance.FORMS["court_case_number"] if "before 1989" in name]
    assert not [form for form in taxonomy.ENTITY["court_case_number"].formats if "before 1989" in form or form.endswith("106/77")]
    assert not hasattr(registry_finance, "EU_OLD_CASE_DOCUMENTS") and not hasattr(registry_finance, "_eu_case_before_1989")
    assert registry_finance.EU_COURT_DOCUMENTS == {"legal_case_law_opinion", "legal_citation_rows"}
    for document_type in ("legal_docket", "legal_summons", "legal_insolvency_filing", "legal_judgment", "legal_hearing_transcript", "legal_guardianship_order"):
        layout = taxonomy.DOCUMENT[document_type].layout
        for country in NO_NATIONAL_FORM:
            assert not registry_finance.held_by("court_case_number", document_type, country, LANGUAGE[country]), (document_type, country)
            with pytest.raises(makers.Unfit):
                makers.make("court_case_number", rng, in_document(rng, country, layout, document_type=document_type))
        for country in ("FR", "DE", "PT"):
            assert registry_finance.held_by("court_case_number", document_type, country, LANGUAGE[country])
            made = [makers.make("court_case_number", rng, in_document(rng, country, layout, document_type=document_type)) for _ in range(60)]
            assert all(one.format.startswith(f"{country},") and not re.fullmatch(EU_FORM, one.value) for one in made), (document_type, country)
    seen = collections.Counter()
    for country in EU_LAW:
        for document_type in sorted(registry_finance.EU_COURT_DOCUMENTS):
            assert registry_finance.held_by("court_case_number", document_type, country, LANGUAGE[country])
            for _ in range(200):
                made = makers.make("court_case_number", rng, in_document(rng, country, taxonomy.DOCUMENT[document_type].layout, document_type=document_type))
                seen[document_type, made.format] += 1
                assert made.format in (court, general) or made.format.startswith(f"{country},"), made
                if made.format in (court, general):  # the own case of a text of today was filed in the last years: never the form without a letter
                    assert re.fullmatch(r"[CT][-‑][1-9]\d{0,2}/\d\d", made.value) and TODAY.year - 5 <= year_of_filing(made.value) <= TODAY.year, made
    for document_type in sorted(registry_finance.EU_COURT_DOCUMENTS):
        assert seen[document_type, court] >= 600 and seen[document_type, general] >= 100, seen
    # a type without a format that names its documents stands in every document
    assert registry_finance.held_by("lei", "legal_docket", "GB", "en") and registry_finance.held_by("person_full_name", "legal_docket", "GB", "en")
    assert registry_finance.held_by("membership_or_loyalty_number", "retail_loyalty_statement" if "retail_loyalty_statement" in taxonomy.DOCUMENT else "legal_docket", "FR", "fr")


def test_the_details_of_a_citation_follow_the_texts_of_the_courts():
    """Review of gate G3 (120 citations read against the opinions of the Court of Justice): serials of old years were too high
    ("583/57", "EU:C:1960:915"), 1 case of 4 was decided in the year of its filing, Italian wrote "del 8 luglio" (the texts write
    "dell’8" and "dell’11"), the appeals of the criminal chamber of the Cour de cassation had a second group of 10 to 26 (9 of 9 real
    numbers: 80 to 87), the Bundesgerichtshof had ECLI codes on decisions of 2005 (it gives them from 2016 on), a Portuguese court
    code of the court map of 2014 stood on a case of 2007, and 22% of the codes of the EU courts started with "ECLI:" (0 of 289 in
    the opinions)."""
    eu, national, italian = collections.Counter(), collections.Counter(), collections.Counter()
    for country in EU_LAW:
        lang = LANGUAGE[country]
        for made in citations(country, 600):
            parts = [made.text[part.start:part.end] for part in made.parts]
            year, number = int(re.search(r"(?:19|20)\d\d", parts[0]).group()), parts[-1]
            if made.format == registry_finance.eu_citation_format(lang):
                assert "ECLI:" not in made.text, made
                filed, serial = year_of_filing(number), int(number.rpartition("/")[0].lstrip("CT-‑"))
                code = int(re.search(r"EU:[CT]:\d{4}:(\d+)", made.text).group(1))
                assert max(year - 3, 1954) <= filed <= year - 1, made  # filed 1 to 3 years before the decision
                assert serial <= (60 if filed < 1970 else 200 if filed < 1990 else 620) and code <= (90 if year < 1970 else 460 if year < 1990 else 999), made
                eu[filed < 1970] += 1
                if lang == "it":
                    day = int(parts[0].split()[0].rstrip("°º"))
                    before = made.text[:made.parts[0].start]
                    assert before.endswith("dell’" if day in (8, 11) else "del "), made
                    italian[day in (8, 11)] += 1
                continue
            national[country] += 1
            filed = 2000 + int(number.split("/")[1][:2] if country == "PT" else number[:2] if country == "FR" else number[-2:])
            assert year - 3 <= filed <= year - 1, made
            if country == "DE":
                assert year >= 2016, made
            if country == "PT":
                assert filed >= 2014 and year >= 2017, made
            if country == "FR":
                group = int(number.split("-")[1].split(".")[0])
                assert (80 <= group <= 87) == ("crim." in made.text) and (10 <= group <= 26 or "crim." in made.text), made
                national["FR crim."] += "crim." in made.text
    assert eu[True] >= 100 and italian[True] >= 20 and italian[False] >= 300 and national["FR crim."] >= 10, (eu, italian, national)
    assert all(national[country] >= 60 for country in ("DE", "FR", "ES", "PT")), national
    # a document of a year before the ECLI codes of its supreme court cites the EU courts alone (a document type that can have a date
    # of long ago lists the citation: a judgment of 2015)
    rng = random.Random(93)
    for country, since in (("DE", 2016), ("PT", 2017)):
        early = Context(LANGUAGE[country], country, "prose", person(rng, country), POOLS[country], datetime.date(since - 1, 12, 31), document_type="legal_judgment")
        assert {makers.make("case_citation", rng, early).format for _ in range(150)} == {registry_finance.eu_citation_format(LANGUAGE[country])}
        first = Context(LANGUAGE[country], country, "prose", person(rng, country), POOLS[country], datetime.date(since, 1, 1), document_type="legal_judgment")
        assert len({makers.make("case_citation", rng, first).format for _ in range(150)}) == 2


def test_the_tags_of_the_head_of_a_payment_file_stand_in_the_syntax_table():
    """Lead decision B12 and the joint test of package rules-2: the syntax table names an entity type of the class REFERENCE_NUMBER
    for each reference tag of a bank message. MsgId and PmtInfId stood only in HEAD_REFERENCES."""
    for tag in (":20:", "MsgId", "PmtInfId", "EndToEndId"):
        types = {entity_type for tags_of_types in registry_finance.SYNTAX_TAGS.values() for entity_type, formats in tags_of_types.items()
                 if any(tag in tags for tags in formats.values())}
        assert types == {registry_finance.HEAD_REFERENCE_TYPE}, (tag, types)
    rng = random.Random(91)
    made = registry_finance.head_references(rng, in_file(rng, "DE", "banking_iso20022_file"))
    by_format = registry_finance.SYNTAX_TAGS["ISO 20022"][registry_finance.HEAD_REFERENCE_TYPE]
    assert [by_format[one.format] for one in made] == [("MsgId",), ("PmtInfId",)]  # the format of each reference is its row of the table
    # no reference of the head is a field of the record of a payment: the maker of the type gives only the reference of the payment
    assert formats_on(rng, "transaction_reference", "banking_iso20022_file") == {"SEPA end-to-end id"}
    assert not {"MsgId", "PmtInfId"} & set(registry_finance.XML_RECORDS["banking_iso20022_file"][2])


def test_a_biometric_number_has_the_kind_of_the_device_or_office_of_its_document():
    """Review of gate G3 (draws per document type): 28 of 78 template references of the access log of a door lock and 29 of 77 of the
    takeout of a platform were voiceprint ids, and 38 of 80 file numbers of an asylum interview were iris or palm-vein ids. A lock
    reads a finger or a face, a platform keeps a face template, and an immigration office keeps a fingerprint file."""
    rng = random.Random(92)
    template, hashed, voice = "template id", "hash in a named field", "voiceprint id"
    reference, number = "biometric_template_reference", "biometric_enrolment_or_file_number"
    assert formats_on(rng, reference, "smart_home_lock_access_log", count=300) == {template, hashed}
    assert formats_on(rng, reference, "social_data_takeout", count=300) == {hashed}
    assert voice in formats_on(rng, reference, "devops_database_dump", count=300) and voice in formats_on(rng, reference, "security_incident_report", count=300)
    assert formats_on(rng, number, "immigration_asylum_interview", "FR", 300) == {"fingerprint file number"}
    assert formats_on(rng, number, "immigration_visa_application", "FR", 300) == {"fingerprint file number"}
    assert formats_on(rng, number, "it_helpdesk_access_ticket", "FR", 300) == {"iris or palm enrolment id"}


def test_the_message_of_a_laboratory_has_a_tag_for_the_account_and_the_order_of_a_patient():
    """Backlog of package health-ids: the HL7 v2 syntax had no tag for the account number of a patient (PID-18) and for the numbers
    of an order (OBR-2 the order of the sender, OBR-3 the number of the laboratory, SPM-2 the specimen); the tags are from memory
    (decision D43). The number of a report has no field of its own in the message."""
    tags = registry_finance.SYNTAX_TAGS["HL7 v2"]
    assert tags["patient_billing_account_number"] == {"": ("PID-18",)}
    assert tags["order_accession_specimen_or_report_number"] == {"order": ("OBR-2",), "accession": ("OBR-3",), "specimen": ("SPM-2",)}
    assert not registry_finance.in_syntax("health_hl7_message", "order_accession_specimen_or_report_number", "report")
    assert registry_finance.in_syntax("health_hl7_message", "order_accession_specimen_or_report_number", "accession")


def test_a_uuid_is_the_id_of_a_person_only_in_a_field_or_path_that_names_the_person():
    """Backlog of package misc (rule M08): account_or_user_id had the format "UUID in a field named user_id", whose value has a
    label at every place of the text. The id of a person as a UUID is the placed type account_or_user_id_uuid: the field or the path
    that names the person always stands in front of it. The old format is gone."""
    uuid = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
    assert not [name for name in registry_finance.FORMS["account_or_user_id"] if "UUID" in name]
    assert not [form for form in taxonomy.ENTITY["account_or_user_id"].formats if "UUID" in form]
    for country in ("US", "DE", "FR"):
        assert not [made for made in values("account_or_user_id", country) if uuid.fullmatch(made.value)], country
        assert any(uuid.fullmatch(made.value) for made in values("account_or_user_id_uuid", country)), country
    assert taxonomy.ENTITY["account_or_user_id_uuid"].match == "placed_occurrence"


def test_the_reference_of_a_bank_message_names_its_three_messages():
    """Backlog of package misc: the format of the reference of field :20: named the MT103 alone; the same format is the reference of
    an MT940 statement and the customer reference of a detail record of a BAI2 file (SYNTAX_TAGS)."""
    sender = next(name for name in registry_finance.FORMS["transaction_reference"] if name.startswith("SWIFT sender's reference"))
    assert all(message in sender for message in ("MT103", "MT940", "BAI2")), sender
    assert registry_finance.FORMS["transaction_reference"][sender].documents == frozenset(registry_finance.BANK_MESSAGES)
    assert any(taxonomy.description_of(form) == sender for form in taxonomy.ENTITY["transaction_reference"].formats)


def test_a_portuguese_citation_writes_the_sign_of_a_number_in_the_ways_of_the_texts():
    """Review of gate G3: every Portuguese citation of the EU courts wrote "n.° 23" before the paragraph. The texts write the sign in
    three ways: "n.°" (the texts of the Court), "n.o" (the text layer of EUR-Lex gives the raised o as a letter: the reviewer
    counted it 36 times in the Portuguese texts of the mapa test set) and "n.º". The sign and the paragraph have no piece."""
    signs = collections.Counter()
    for made in citations("PT", 600):
        if made.format == registry_finance.eu_citation_format("pt"):
            found = re.search(r", (n\.\S) (\d+)\)$", made.text)
            assert found and all(part.end <= found.start() for part in made.parts), made
            signs[found.group(1)] += 1
    assert set(signs) == {"n.°", "n.o", "n.º"} and signs["n.°"] > signs["n.o"] > signs["n.º"] >= 30, signs
    assert registry_finance.NUMBER_SIGNS == {"pt": (("n.°", "n.o", "n.º"), (5, 3, 2))}
    for country in ("FR", "DE", "ES", "IT", "GB"):  # the other languages have one form
        assert not [made.text for made in citations(country, 100) if "n.o" in made.text or "{sign}" in made.text]


# ---------- batch 5 after pilot 5 (lead decisions of 2026-11-28 09:25 UTC: items M1, M3 and S3; item S7 is in the tests of the EU courts) ----------

SWIFT_HEAD = re.compile(r"\{1:F01([A-Z]{6}[A-Z0-9]{2})[A-Z]XXX\d{10}\}\{2:I(\d{3})([A-Z]{6}[A-Z0-9]{2})XXXXN\}")
TICKET_CUE = re.compile(r"(?i)ticket|incidencia|vorgang|chamado")
TRAVEL_TWINS = frozenset(document.id for document in taxonomy.DOCUMENT_TYPES
                         if any(taxonomy.LABELLED_TWINS.get(entity_type_id) == "order_invoice_ticket_number" for entity_type_id in document.entity_types))


def test_the_head_of_a_swift_message_gives_its_two_bank_codes():
    """Item M1. Pilot 5: 1 of 22 MT103 and 3 of 24 MT940 texts were accepted; 39 of 42 rejects came from the header (32 with a bank
    code of the sheet glued into "{1:F01...}", 7 with an invented sender code): the sheet asked for block 1 and gave no bank code for
    it. The module gives the line of blocks 1 and 2 whole: its two bank codes (sender, receiver) are the two BANK_ROUTING_CODE pieces.
    The tag "{1:" is a tag of the maker (MAKER_TAGS), not of SYNTAX_TAGS: a row there would take the ":86:" code off the MT940."""
    rng, heads = random.Random(85), set()
    assert registry_finance.SWIFT_HEADERS == {MT103: "103", MT940: "940"} and registry_finance.SWIFT_HEADER_TYPE == "bic_swift"
    for document_type, message in registry_finance.SWIFT_HEADERS.items():
        for country in taxonomy.COUNTRY_KEYS:
            for _ in range(20):
                made = registry_finance.swift_header(rng, in_file(rng, country, document_type))
                found = SWIFT_HEAD.fullmatch(made.text)
                assert found and len(made.text) == 50 and found.group(2) == message, made
                sender, receiver = found.group(1), found.group(3)
                assert sender != receiver and sender[4:6] == receiver[4:6] == registry_finance.ISO_CODES.get(country, country), made
                assert (made.start, made.end, made.format, made.cue, made.insert) == (6, 44, registry_finance.SWIFT_HEADER_FORMAT, "{1:", False), made
                assert made.parts == (Part(6, 14, "BANK_ROUTING_CODE", "bic_swift"), Part(36, 44, "BANK_ROUTING_CODE", "bic_swift"))
                assert [made.text[part.start:part.end] for part in makers.pieces("bic_swift", made)] == [sender, receiver]
                assert not {sender, receiver} & set(taxonomy.NEVER_LABELLED_CONSTANTS)
                assert registry_finance.file_tag(document_type, "bic_swift", made) == "{1:"
                heads.add(made.text)
    assert len(heads) == 2 * len(taxonomy.COUNTRY_KEYS) * 20
    # the bank letters are those of the IBAN of the sheet, as in every bank code of the module
    held = {"bank_account_gb": makers.whole("GB29NWBK60161331926819", "unbroken", "IBAN")}
    of_sheet = registry_finance.swift_header(rng, dataclasses.replace(in_file(rng, "GB", MT103), values=held))
    assert of_sheet.text[6:12] == of_sheet.text[36:42] == "NWBKGB" and of_sheet.text[6:14] != of_sheet.text[36:44]
    # no other document has such a line
    for document_type in (BAI2, "banking_iso20022_file", "payments_einvoice_xml", "legal_docket"):
        assert registry_finance.swift_header(rng, in_file(rng, "FR", document_type)) is None
    assert registry_finance.swift_header(rng, context(rng, "FR")) is None
    # the tables: the tag is kept as a tag of the maker; SYNTAX_TAGS says nothing new, so the ordinary code keeps its formats and its tags
    assert registry_finance.MAKER_TAGS["SWIFT MT103"] == registry_finance.MAKER_TAGS["SWIFT MT940"] == ("{1:",)
    assert "bic_swift" not in registry_finance.SYNTAX_TAGS["SWIFT MT940"] and "{1:" not in table_tags(MT103) | table_tags(MT940)
    assert registry_finance.SYNTAX_TAGS["SWIFT MT103"]["bic_swift"] == {"": (":52A:", ":57A:", ":53A:", ":56A:")}
    formats = collections.Counter()
    for country in ("FR", "DE", "GB", "US"):
        account_type = f"bank_account_{country.lower()}"
        for _ in range(40):
            in_statement, in_transfer = in_file(rng, country, MT940), in_file(rng, country, MT103)
            code = makers.make("bic_swift", rng, dataclasses.replace(in_statement, values={account_type: makers.make(account_type, rng, in_statement)}))
            assert registry_finance.file_tag(MT940, "bic_swift", code) == ":86:" and not code.parts, code
            formats[code.format] += 1
            code = makers.make("bic_swift", rng, dataclasses.replace(in_transfer, values={account_type: makers.make(account_type, rng, in_transfer)}))
            assert registry_finance.file_tag(MT103, "bic_swift", code) == code.cue and code.cue in (":52A:", ":57A:", ":53A:", ":56A:"), code
    assert set(formats) == {"11 characters", "8 characters"} and min(formats.values()) >= 40, formats


def test_the_head_of_a_swift_message_stops_with_an_error_when_its_two_codes_cannot_differ(monkeypatch):
    """Item M1, fix round 2. The code of the receiver is drawn again while it is the code of the sender. The draw had no limit: a bank
    code without a random part (a later change of its format) would hang the build of every MT103 and MT940 sheet. The receiver is
    drawn SWIFT_RECEIVER_TRIES times at most; then the maker stops with an error, like the sheet builder (wide_sheets.add_swift_header)."""
    draws = []

    def fixed(rng: random.Random, context: Context) -> str:
        draws.append(context.document_type)
        assert len(draws) <= 1000, "the draw of the receiver code has no limit"
        return "ABCDFRPP"

    forms = registry_finance.FORMS[registry_finance.SWIFT_HEADER_TYPE]
    monkeypatch.setitem(forms, "8 characters", dataclasses.replace(forms["8 characters"], build=fixed))
    rng = random.Random(86)
    with pytest.raises(RuntimeError, match=r"banking_mt940_statement: .*'ABCDFRPP'"):
        registry_finance.swift_header(rng, in_file(rng, "FR", MT940))
    assert registry_finance.SWIFT_RECEIVER_TRIES == 10 and len(draws) == 1 + registry_finance.SWIFT_RECEIVER_TRIES
    # a document without such a line asks for no code
    assert registry_finance.swift_header(rng, in_file(rng, "FR", BAI2)) is None and len(draws) == 11


def test_the_order_number_beside_a_travel_number_is_never_a_ticket():
    """Item M3. Pilot 5: 13 of 98 sheets with a travel number and its labelled neighbour (taxonomy.LABELLED_TWINS) had a ticket word as
    the cue of the neighbour ("Ticket-Nr." beside the number of a travel ticket); 3 of the 10 accepted texts were wrong for sure. The
    reader takes such a number for a TRAVEL_BOOKING_REFERENCE (masked), the span is REFERENCE_NUMBER (not masked). The formats "ticket"
    and "ITSM" fit no document type that lists a travel type of LABELLED_TWINS; "order" and "invoice" serve the neighbour there."""
    rng, seen = random.Random(86), collections.Counter()
    for document_type in sorted(TRAVEL_TWINS):
        for index in range(200):
            made = makers.make("order_invoice_ticket_number", rng, in_file(rng, taxonomy.COUNTRY_KEYS[index % len(taxonomy.COUNTRY_KEYS)], document_type))
            assert made.format not in ("ticket", "ITSM") and not TICKET_CUE.search(made.cue), (document_type, made)
            seen[document_type, made.format] += 1
    assert all(seen[document_type, "invoice"] >= 40 for document_type in TRAVEL_TWINS), seen
    assert sum(1 for document_type in TRAVEL_TWINS if seen[document_type, "order"] >= 40) >= 15, seen
    assert registry_finance.TICKET_FORMATS == ("ticket", "ITSM") and registry_finance.TRAVEL_TWIN_DOCUMENTS == TRAVEL_TWINS
    assert len(TRAVEL_TWINS) == 20 and {"travel_boarding_pass", "travel_pnr_dump", "travel_rail_ticket", "payroll_expense_claim", "family_group_chat"} <= TRAVEL_TWINS
    # a service desk keeps its tickets: the rule is by document type, not by domain
    for document_type, formats in (("support_ticket", {"ticket"}), ("it_helpdesk_change_request", {"ticket", "ITSM"}), ("telecom_support_chat", {"ticket", "ITSM"})):
        assert document_type not in TRAVEL_TWINS and "order_invoice_ticket_number" in taxonomy.DOCUMENT[document_type].entity_types
        made = [makers.make("order_invoice_ticket_number", rng, in_file(rng, country, document_type)) for country in ("GB", "FR", "ES", "DE", "IT", "BR") for _ in range(40)]
        found = collections.Counter(one.format for one in made)
        assert all(found[name] >= 15 for name in formats), (document_type, found)
        assert sum(1 for one in made if TICKET_CUE.search(one.cue)) >= 15, document_type


# The code of a card scheme on the line of the form of payment -> the first digits and the length of its numbers (the first digits
# as in test_taxonomy.CARD_PREFIXES).
FOP_SCHEMES = {"VI": (CARD_PREFIXES["Visa"], 16), "CA": (CARD_PREFIXES["Mastercard"], 16), "AX": (CARD_PREFIXES["Amex"], 15)}
FOP_VALUE = r"CC(VI|CA|AX)(\d{15,16})/(\d\d)(\d\d)"


def test_a_reservation_dump_writes_the_card_as_its_form_of_payment():
    """Item 5 of the final step (it replaces item S3 of batch 5, "a reservation takes only the unbroken format"). Pilot 5b: 6 of 38
    FOP lines had a tail glued to the number, 4 documents were rejected "value missing: payment_card_number", and 22 of the 28
    accepted lines wrote an untrue form with a space. The card of a reservation is one value "CC<scheme><number>/<MMYY>" with two
    labelled pieces, the number (PAYMENT_CARD) and the expiry (CARD_EXPIRY), and the code of the scheme fits the number."""
    rng, fop, codes = random.Random(87), registry_finance.FOP_CARD_FORMAT, collections.Counter()
    assert fop == "form of payment of a reservation" and registry_finance.SYNTAX_TAGS["PNR"]["payment_card_number"] == {fop: ("FOP",)}
    assert [name for name in registry_finance.FORMS["payment_card_number"] if registry_finance.in_syntax("travel_pnr_dump", "payment_card_number", name)] == [fop]
    for index in range(300):
        one = in_file(rng, taxonomy.COUNTRY_KEYS[index % len(taxonomy.COUNTRY_KEYS)], "travel_pnr_dump")
        made = makers.make("payment_card_number", rng, one)
        match = re.fullmatch(FOP_VALUE, made.text)
        assert match and made.value == made.text and (made.format, made.cue, made.insert) == (fop, "FOP", False), made
        code, number, month, year = match.groups()
        start, length = FOP_SCHEMES[code]
        assert re.match(start, number) and len(number) == length and luhn(number), made
        assert made.parts == (Part(4, 4 + length, "PAYMENT_CARD", "payment_card_number"),
                              Part(len(made.text) - 4, len(made.text), "CARD_EXPIRY", "card_expiry_date")), made
        assert 1 <= int(month) <= 12 and 12 <= (2000 + int(year)) * 12 + int(month) - (one.today.year * 12 + one.today.month) <= 60, made
        assert registry_finance.file_tag("travel_pnr_dump", "payment_card_number", made) == "FOP", made
        codes[code] += 1
    assert codes["VI"] > codes["CA"] > codes["AX"] >= 15, codes  # the shares of the formats of the three schemes: 4, 3 and 1
    # the example of the taxonomy has this form and these two pieces
    (example,) = [form for form in taxonomy.verified_formats("payment_card_number") if taxonomy.description_of(form) == fop]
    code, number, _, _ = re.fullmatch(FOP_VALUE, taxonomy.example_of(example)).groups()
    assert taxonomy.spans_of(example) == (number, taxonomy.example_of(example)[-4:]) and re.match(FOP_SCHEMES[code][0], number) and luhn(number)
    # a reservation lists no type that reads the card or the expiry of the sheet: such a builder would read the digits of the whole value
    derived = {entity_type_id for entity_type_id, sources in registry_finance.AFTER.items() if "payment_card_number" in sources}
    assert derived == {"card_last_digits", "card_security_code", "card_track_data"}
    assert not (derived | {"card_expiry_date"}) & set(taxonomy.DOCUMENT["travel_pnr_dump"].entity_types)


def test_no_other_document_writes_a_card_as_a_form_of_payment():
    """Item 5 of the final step: the form of payment is the form of the FOP line of a reservation alone. No other document type that
    lists a card number, and no value that is made outside a sheet, gets it; they keep the formats with groups of digits."""
    rng, fop = random.Random(88), registry_finance.FOP_CARD_FORMAT
    assert [document_type for document_type, syntax in registry_finance.SYNTAX_FILES.items() if syntax == "PNR"] == ["travel_pnr_dump"]
    listing = [document.id for document in taxonomy.DOCUMENT_TYPES if "payment_card_number" in document.entity_types and document.id != "travel_pnr_dump"]
    assert len(listing) >= 15
    for document_type in listing:
        made = [makers.make("payment_card_number", rng, in_file(rng, country, document_type)) for country in ("GB", "FR", "ES", "DE", "IT", "BR") for _ in range(20)]
        assert not [one for one in made if one.format == fop or one.parts or "CC" in one.text], document_type
    elsewhere = collections.Counter(makers.make("payment_card_number", rng, in_file(rng, "GB", "travel_agent_chat")).format for _ in range(200))
    assert len(elsewhere) >= 5 and elsewhere["unbroken"] <= 60, elsewhere
    assert fop in registry_finance.formats_of("payment_card_number", "US", "en")
    assert fop not in {made.format for country in ("US", "DE", "BR") for made in values("payment_card_number", country)}


def test_the_card_of_a_form_of_payment_is_no_sample_number(monkeypatch):
    """The rule "no sample value of public documentation" looks at a whole value (_built), and here the card number is a piece of
    it: the builder draws the number again until it is no sample number."""
    sample, numbers = "4111111111111111", iter(["4111111111111111", "4111111111111111", "4200297727693105"])
    assert sample in registry_finance.RESERVED_BARE
    monkeypatch.setattr(registry_finance, "_pan", lambda rng, prefixes, length: next(numbers))
    rng = random.Random(89)
    made = makers.make("payment_card_number", rng, in_file(rng, "GB", "travel_pnr_dump"))
    assert made.text[made.parts[0].start:made.parts[0].end] == "4200297727693105" and sample not in made.text and next(numbers, None) is None
