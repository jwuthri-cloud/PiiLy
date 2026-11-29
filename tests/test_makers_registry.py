"""Coverage and 1,000-draw tests over the whole maker registry (src/piily/synth/makers).

These tests are written from the taxonomy, not from the maker modules:
- SHAPES holds one regular expression per format, from the formats and the check_rule text of taxonomy.py.
- RULES holds the check rules and the agreement with the sheet person, written again here (or taken from
  tests/test_taxonomy.py, which is independent of the makers).
- NOT_SERVED and LANGUAGE_CODE_FORMATS pin the known gaps, so that a new gap or a closed gap fails a test.
"""

import base64
import datetime
import functools
import hashlib
import ipaddress
import json
import random
import re
import unicodedata
import zlib
from collections import Counter

import pytest
from test_taxonomy import CHECKS, alnum, base58check, digits, iban, luhn, weighted

from piily.synth import makers, taxonomy
from piily.synth.makers import Context, Made, Person
from piily.synth.makers.tech import BIP39_WORDS  # the public BIP-39 list; tests/test_makers_tech.py checks its SHA-256
from piily.synth.train_sheets import load_pools

makers.load_all()

DRAWS = 1000
POOLS = load_pools()
LANGUAGE = {country: language for language, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
FIELD_LAYOUTS = sorted(makers.FIELD_LAYOUTS)
PROSE_LAYOUTS = [layout for layout in taxonomy.LAYOUTS if layout not in makers.FIELD_LAYOUTS]
IDS = [entity_type.id for entity_type in taxonomy.ENTITY_TYPES if entity_type.source in ("sheet", "pool") and taxonomy.status(entity_type.id) != "planned"]
# Entity types that need a person of a certain age: (youngest, oldest) in days at the date of the document.
AGE_IN_DAYS = {"age_of_infant": (1, 700), "age_in_years": (366, 32_000), "date_of_employment": (17 * 366, 32_000)}
# The pool module raises Unfit for a school class of an adult and for a status of adult life of a child (makers/pooled.py: AGES).
_ADULT_STATUSES = ("marital_status", "occupation_or_job_title", "employment_status", "security_clearance_or_military_status",
                   "trade_union_membership", "political_party_membership", "payment_default_status")
AGE_IN_DAYS |= {"school_class_or_year": (6 * 366, 16 * 365)} | dict.fromkeys(_ADULT_STATUSES + ("family_composition",), (16 * 366, 32_000))
AGE_IN_DAYS |= dict.fromkeys(("pregnancy_or_reproductive_status", "sexual_orientation_term"), (14 * 366, 32_000))
AGE_IN_DAYS |= {"offence_or_charge": (18 * 366, 32_000), "degree_or_qualification": (17 * 366, 32_000)}  # 18: the highest age of criminal responsibility
# The contact module raises Unfit for what a person under 16 does not have (an employer, a salary, a tax return, a debt) and for a credit score under 18.
AGE_IN_DAYS |= dict.fromkeys(("email_address_work", "phone_extension", "salary_or_income", "balance_or_debt", "tax_or_asset_fact"), (16 * 366, 32_000))
AGE_IN_DAYS |= {"credit_score": (18 * 366, 32_000), "person_former_name": (18 * 366, 32_000)}  # a person under 18 has the surname of the birth
# Types of government.py with a format for a child (the Colombian tarjeta de identidad from 7 to 17, the US ATIN of an adopted child): every age.
AGE_IN_DAYS |= {"co_cedula": (7 * 366, 32_000), "us_itin": (160, 32_000)}
# A fax and a church-tax code of a payslip under 16, a signature and a dose of adults under 12, a status and a benefit of adult law, a home for old
# people and a prison under 18, a religion under 6 (makers/contact.py, makers/pooled.py MIN_AGES).
AGE_IN_DAYS |= dict.fromkeys(("fax_number", "religion_admin_code"), (16 * 366, 32_000)) | dict.fromkeys(("person_signature_block", "medication_dose"), (12 * 366, 32_000))
AGE_IN_DAYS |= dict.fromkeys(("legal_capacity_status", "benefit_received", "care_or_custody_facility_name"), (18 * 366, 32_000)) | {"religion_or_belief": (6 * 366, 32_000)}
# The health and membership types of label space v2 (makers/pooled.py MIN_AGES and ENTRY_AGES, served since the label run of gate 2): no record
# states the tobacco, alcohol or drug use of a child; a treatment, an addiction, a sick leave, a fitness verdict and a sexual-health result
# are of adult life; a directive and a self-help group are of an adult; a plan of a school is of a pupil or a student; an abortion and a
# contraception method are of the fertile years.
AGE_IN_DAYS |= dict.fromkeys(("tobacco_use", "alcohol_use", "drug_use", "self_harm_or_suicidality"), (14 * 366, 32_000))
AGE_IN_DAYS |= dict.fromkeys(("substance_use_treatment", "addiction_or_dependence", "sick_leave_or_work_incapacity", "administrative_health_status",
                              "sti_or_hiv_status", "gender_affirming_care"), (16 * 366, 32_000))
AGE_IN_DAYS |= dict.fromkeys(("self_help_group_membership", "care_directive_or_donor_status"), (18 * 366, 32_000))
AGE_IN_DAYS |= dict.fromkeys(("psychotherapy_or_psychiatric_care", "religious_membership"), (6 * 366, 32_000))
AGE_IN_DAYS |= {"special_needs_plan_or_accommodation": (4 * 366, 24 * 365), "abortion_or_miscarriage": (16 * 366, 49 * 365),
                "contraception_or_fertility_treatment": (16 * 366, 51 * 365)}
# Wave 3, package pools-places (makers/pooled.py MIN_AGES and CRIMINAL_LAW_TYPES): a licence, a trade and a driving licence are of an adult, a
# protected witness is an adult, and a measure or a suspicion of criminal law is not of a child (18: the highest age of criminal responsibility).
AGE_IN_DAYS |= dict.fromkeys(("administrative_sanction_or_proceeding", "traffic_offence_or_driving_ban", "protected_witness_or_informant_status",
                              "security_or_supervision_measure", "suspicion_or_watchlist_flag"), (18 * 366, 32_000))

# PAMI is the health scheme of retired persons: no number for a person under 60 (makers/government.py MIN_AGES).
AGE_IN_DAYS |= {"ar_obra_social_affiliate_number": (61 * 366, 32_000)}

# Pairs for which the taxonomy offers a verified format but the maker raises ValueError. Each entry is a known gap.
NOT_SERVED = {
    # The passport or card number of the country is 'planned', or does not fit the zone (see makers/government.py).
    "mrz_passport_td3": {"CA", "QC", "BE", "CO"},
    "mrz_td2_or_visa": {"US"},  # the visa of the United States has a zone of 2 x 44 characters (makers/government.py)
    "mrz_id_card_td1": {"GB", "IE", "AU", "CA", "BE", "QC", "CO", "PT", "BR"},
    # The national creditor number of these countries has no source in the project.
    "sepa_creditor_identifier": {"GB", "IE", "CH_FR", "CH_DE"},
    # The formats of these types name languages, and none names the language of these countries (a green card number is no format of US, AU, CA and BR).
    "customer_number": {"PT", "BR"}, "employee_number": {"ES", "MX", "CO"}, "insurance_policy_number": {"US", "AU", "CA", "BR"},
    # Colombia has no verified landline format; a fax and a switchboard are fixed lines.
    "fax_number": {"CO"}, "phone_extension": {"CO"},
    # A cash tag and a Venmo name are of the US, and Revolut has no accounts in these countries (makers/tech.py, round 3).
    "payment_handle": {"CA", "QC", "MX", "AR", "CO"},
}
# Pairs whose maker raises makers.Unfit for a part of the persons: the person holds another kind of card (makers/government.py).
UNFIT_FOR_SOME = {("mrz_id_card_td1", country) for country in ("FR", "IT", "AT", "ES")}
# The home of some persons has a special form of postal_address_full (a house name, a rural route, a landmark, military mail): it has no line of
# street and number and no unit; military mail (US) has no town. A home in a street without numbers (ES, AR) has no unit.
SPECIAL_HOME_COUNTRIES = ("GB", "IE", "FR", "CO", "MX", "BR", "US", "AU", "DE")
UNFIT_FOR_SOME |= {("street_address_line", country) for country in SPECIAL_HOME_COUNTRIES} | {("address_unit", country) for country in ("US", "FR", "BR", "ES", "AR")}
UNFIT_FOR_SOME |= {("city", "US"), ("address_structured_syntax", "US"), ("region_or_state", "US")}
# A region whose name is also a town, a country or a plain word (New York, Berlin, Lisboa) stands in running text only in a phrase with the word
# of its level (decision S05, makers/pooled.py _region_phrases): Unfit for a home in such a region whose list entry has no such phrase.
UNFIT_FOR_SOME |= {("region_or_state", country) for country in taxonomy.COUNTRY_KEYS}
# The health number of a person follows the nation of the home (makers/government.py): NHS in England and Wales, CHI in Scotland, H&C in Northern Ireland.
UNFIT_FOR_SOME |= {(entity_id, "GB") for entity_id in ("gb_nhs_number", "gb_chi_number", "gb_hc_number")}
# The number of a Spanish licence is the DNI of its holder: a person with a NIF without DNI (8 in 100 persons, government._es_nif) has none.
UNFIT_FOR_SOME |= {("driving_licence_es", "ES")}
# A home in a town without a county and without quarters has no district.
UNFIT_FOR_SOME |= {("district_or_county", country) for country in taxonomy.COUNTRY_KEYS}
# The letter code of a region or a country stands under a field label only: Unfit in running text (decision S05, makers/pooled.py).
UNFIT_FOR_SOME |= {("region_or_country_code_in_address_field", country) for country in taxonomy.COUNTRY_KEYS}
# A short surname stands after a title in running text, and a person under 16 has no title.
UNFIT_FOR_SOME |= {("person_family_name", country) for country in taxonomy.COUNTRY_KEYS}
# A reproductive status follows the sex and the age of the person (a pregnancy from 15 to 50 years, a method of contraception up to 52).
UNFIT_FOR_SOME |= {("pregnancy_or_reproductive_status", country) for country in taxonomy.COUNTRY_KEYS}
# Label space v2 (makers/pooled.py): an abortion is a fact of a woman, a contraception method follows the sex, a plan of a workplace is not of
# a pupil, a religious community is one of the region of the home, and no phrase about a mother carries a disease of men.
UNFIT_FOR_SOME |= {(entity_id, country) for country in taxonomy.COUNTRY_KEYS for entity_id in (
    "abortion_or_miscarriage", "contraception_or_fertility_treatment", "special_needs_plan_or_accommodation", "religious_membership", "family_history_condition")}
# (entity type, language) for which the taxonomy has no format in that language: the maker serves the language and
# Made.format is the language code, which is not a description of the taxonomy (reported as an interface problem).
LANGUAGE_CODE_FORMATS = {
    "phone_extension": {"es", "pt"}, "date_of_death": {"es", "it", "pt"}, "age_in_years": {"pt"}, "age_of_infant": {"es", "it"},
    "salary_or_income": {"es", "it", "pt"}, "balance_or_debt": {"es", "it", "pt"}, "tax_or_asset_fact": {"en", "fr", "es", "de", "it", "pt"},
}


def countries_of(entity_id: str) -> tuple[str, ...]:
    return taxonomy.ENTITY[entity_id].countries or taxonomy.COUNTRY_KEYS


@functools.cache
def descriptions(entity_id: str, country: str) -> frozenset[str]:
    """The descriptions of the formats that the taxonomy offers to a document of the country in its language."""
    return frozenset(taxonomy.description_of(form) for form in taxonomy.formats_for(entity_id, country, LANGUAGE[country]))


# government.py, registry_finance.py and tech.py raise Unfit below minimum ages of their own, up to 21 years (a plate, a card, a password, a
# professional number); their test files check these ages. This file checks formats: the persons of their types are adults.
MODULES_WITH_OWN_AGE_TESTS = ("government", "registry_finance", "tech")
ADULT_IN_DAYS = (21 * 366, 32_000)


def module_of(entity_id: str) -> str:
    function = makers.MAKERS[entity_id]
    return getattr(function, "func", function).__module__.rsplit(".", 1)[1]


# The four modules that this file checks against the taxonomy, format by format. The types of the pool module get
# the rules of makers.make() and the never-labelled rule only: that module has its own tests.
CHECKED_MODULES = ("government", "registry_finance", "contact", "tech")
CHECKED = [entity_id for entity_id in IDS if entity_id in makers.MAKERS and module_of(entity_id) in CHECKED_MODULES]
# The checked entity types of each module. One module per line: a package that adds makers to a module changes the line of that module.
CHECKED_PER_MODULE = {
    "government": 148,
    "registry_finance": 122,
    "contact": 62,
    "tech": 78,
}
PAIRS = [(entity_id, country) for entity_id in CHECKED for country in countries_of(entity_id)]
# A pair is served when the taxonomy offers a format to the country in its language, or the maker serves the language without a format of its own
# (LANGUAGE_CODE_FORMATS), and the pair is no pinned gap.
SERVED = [(entity_id, country) for entity_id, country in PAIRS
          if (descriptions(entity_id, country) or LANGUAGE[country] in LANGUAGE_CODE_FORMATS.get(entity_id, ())) and country not in NOT_SERVED.get(entity_id, ())]
SAMPLE_VALUES = frozenset(taxonomy.NEVER_LABELLED_CONSTANTS + taxonomy.NEVER_LABELLED_ADDRESSES)
SAMPLE_NUMBERS = frozenset("".join(char for char in constant.upper() if char.isalnum()) for constant in taxonomy.NEVER_LABELLED_CONSTANTS[:10])


def a_person(rng: random.Random, entity_id: str, country: str, today: datetime.date) -> Person:
    pool = POOLS[country]
    sex = rng.choice("FM")
    family = rng.choice(pool["surname"])
    if country in ("ES", "MX", "CO") and rng.random() < 0.7:  # two surnames
        family += " " + rng.choice(pool["surname"])
    youngest, oldest = AGE_IN_DAYS.get(entity_id, ADULT_IN_DAYS if module_of(entity_id) in MODULES_WITH_OWN_AGE_TESTS else (160, 32_000))
    birth = today - datetime.timedelta(days=rng.randint(youngest, oldest))
    return Person(rng.choice(pool["given_female" if sex == "F" else "given_male"]), family, sex, birth, rng.choice(pool["place"]))


def a_context(rng: random.Random, entity_id: str, country: str, layout: str | None = None) -> Context:
    today = datetime.date(2024, 6, 1) + datetime.timedelta(days=rng.randrange(900))
    return Context(LANGUAGE[country], country, layout or rng.choice(taxonomy.LAYOUTS), a_person(rng, entity_id, country, today), POOLS[country], today)


def draws(entity_id: str, country: str, count: int = DRAWS):
    """Draws of one entity type for one country, each for a new person and document."""
    rng = random.Random(f"registry {entity_id} {country}")
    for _ in range(count):
        context = a_context(rng, entity_id, country)
        try:
            yield context, makers.make(entity_id, rng, context)
        except makers.Unfit:
            if (entity_id, country) not in UNFIT_FOR_SOME:
                raise


# ---------- helpers of the rules ----------

def number(text: str) -> str:
    return "".join(char for char in text if char.isdigit())


def fold(text: str) -> str:
    """Capital letters A-Z of a name, without accents."""
    for letter, spelling in {"ß": "SS", "Æ": "AE", "Œ": "OE", "Ø": "O", "Ł": "L", "Đ": "D", "Ð": "D", "Þ": "TH", "ı": "I"}.items():
        text = text.replace(letter, spelling).replace(letter.lower(), spelling)
    text = text.upper()
    return "".join(char for char in unicodedata.normalize("NFKD", text) if "A" <= char <= "Z")


def digit_sums(value: list[int], weights: list[int]) -> int:
    return sum(sum(divmod(digit * weight, 10)) for digit, weight in zip(value, weights, strict=True))


def age(context: Context) -> int:
    birth, today = context.person.birth, context.today
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def months_after(value_year: int, value_month: int, today: datetime.date) -> int:
    return (value_year - today.year) * 12 + value_month - today.month


def bech32_valid(text: str) -> bool:
    prefix, _, data = text.rpartition("1")
    values = ["qpzry9x8gf2tvdw0s3jn54khce6mua7l".index(char) for char in data]
    check = 1
    for value in [ord(char) >> 5 for char in prefix] + [0] + [ord(char) & 31 for char in prefix] + values:
        top = check >> 25
        check = (check & 0x1FFFFFF) << 5 ^ value
        for bit, generator in enumerate((0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)):
            if top >> bit & 1:
                check ^= generator
    return check == 1


# ---------- check rules that tests/test_taxonomy.py does not hold, from the check_rule text of the taxonomy ----------

def austrian_tax_number(value: str) -> bool:
    body = digits(value)
    return (10 - digit_sums(body[:8], [1, 2] * 4) % 10) % 10 == body[8]


def austrian_svnr(value: str) -> bool:
    body = digits(value)
    return weighted(body[:3] + body[4:], [3, 7, 9, 5, 8, 4, 2, 1, 6]) % 11 == body[3]


def german_rvnr(value: str) -> bool:
    text = alnum(value)
    body = digits(text[:8] + f"{ord(text[8]) - 64:02d}" + text[9:11])
    return digit_sums(body, [2, 1, 2, 5, 7, 1, 2, 1, 2, 1, 2, 1]) % 10 == int(text[11])


def german_kvnr(value: str) -> bool:
    body = digits(f"{ord(value[0]) - 64:02d}" + value[1:9])
    return digit_sums(body, [1, 2] * 5) % 10 == int(value[9])


def portuguese_card(value: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(alnum(value))):
        figure = int(char, 36)
        if index % 2:
            figure = figure * 2 - 9 if figure * 2 > 9 else figure * 2
        total += figure
    return total % 10 == 0


def brazilian_titulo(value: str) -> bool:
    body = digits(value)
    low = body[8:10] in ([0, 1], [0, 2])  # SP and MG: a result of 0 becomes 1

    def digit(total: int) -> int:
        rest = total % 11
        return 0 if rest == 10 else 1 if rest == 0 and low else rest

    first = digit(weighted(body[:8], list(range(2, 10))))
    return body[10:] == [first, digit(body[8] * 7 + body[9] * 8 + first * 9)]


def mexican_rfc(value: str) -> bool:
    text = alnum(value).rjust(13)
    total = sum("0123456789ABCDEFGHIJKLMN&OPQRSTUVWXYZ Ñ".index(char) * (13 - index) for index, char in enumerate(text[:12]))
    return "0123456789A"[(11 - total % 11) % 11] == text[12]


def australian_medicare(value: str) -> bool:
    body = digits(value)
    return 2 <= body[0] <= 6 and weighted(body[:8], [1, 3, 7, 9, 1, 3, 7, 9]) % 10 == body[8]


def french_tax_number(value: str) -> bool:
    text = number(value)
    return int(text[:10]) % 511 == int(text[10:])


def bc_phn(value: str) -> bool:
    body = digits(value)
    return 11 - sum(digit * weight % 11 for digit, weight in zip(body[1:9], [2, 4, 8, 5, 10, 9, 7, 3], strict=True)) % 11 == body[9]


def brazilian_cnh(value: str) -> bool:
    body = digits(value)
    first, second = weighted(body[:9], list(range(9, 0, -1))) % 11, weighted(body[:9], list(range(1, 10))) % 11
    return first < 10 and body[9:] == [first, 0 if second == 10 else second]  # the offset case (first = 10) is not made


def us_ssn(value: str) -> bool:
    text = number(value)
    return text[:3] not in ("000", "666") and text[0] != "9" and text[3:5] != "00" and text[5:] != "0000"


def british_nino(value: str) -> bool:
    text = alnum(value)
    return text[0] not in "DFIQUV" and text[1] not in "DFIOQUV" and text[:2] not in ("BG", "GB", "KN", "NK", "NT", "TN", "ZZ")


def itin_group(value: str, form: str) -> bool:
    if form.startswith("PTIN"):
        return True
    group = int(value[4:6])
    return group == 93 if form.startswith("ATIN") else 50 <= group <= 65 or 70 <= group <= 88 or 90 <= group <= 92 or 94 <= group <= 99


def steuer_id_digits(value: str) -> bool:
    counts = sorted(Counter(number(value)[:10]).values())
    return counts[-1] in (2, 3) and counts[-2] == 1


def french_rib(value: str) -> bool:
    bban = alnum(value)[4:]
    account = "".join(char if char.isdigit() else "12345678912345678923456789"[ord(char) - 65] for char in bban[10:21])
    return 97 - (89 * int(bban[:5]) + 15 * int(bban[5:10]) + 3 * int(account)) % 97 == int(bban[21:])


def spanish_ccc(value: str) -> bool:
    bban = digits(alnum(value)[4:])

    def digit(body: list[int]) -> int:
        rest = weighted(body, [1, 2, 4, 8, 5, 10, 9, 7, 3, 6]) % 11
        return rest if rest < 2 else 11 - rest

    return bban[8:10] == [digit([0, 0] + bban[:8]), digit(bban[10:])]


def italian_cin(value: str) -> bool:
    bban = alnum(value)[4:]
    odd = [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23]
    figures = [int(char) if char.isdigit() else ord(char) - 65 for char in bban[1:]]
    return chr(65 + sum(odd[figure] if index % 2 == 0 else figure for index, figure in enumerate(figures)) % 26) == bban[0]


def portuguese_nib(value: str) -> bool:
    text = alnum(value)
    return text.startswith("PT50") and 98 - int(text[4:23] + "00") % 97 == int(text[23:])


def belgian_account(value: str) -> bool:
    bban = alnum(value)[4:]
    return int(bban[10:]) == (int(bban[:10]) % 97 or 97)


def argentine_cbu(value: str) -> bool:
    def block(body: list[int]) -> bool:
        return (10 - sum(digit * weight for digit, weight in zip(reversed(body[:-1]), [3, 1, 7, 9] * 4, strict=False)) % 10) % 10 == body[-1]

    body = digits(value)
    return block(body[:8]) and block(body[8:])


def renavam(value: str) -> bool:
    body = digits(value)
    check = 11 - weighted(body[9::-1], [2, 3, 4, 5, 6, 7, 8, 9, 2, 3]) % 11
    return (0 if check >= 10 else check) == body[10]


def british_upn(value: str) -> bool:
    return "ABCDEFGHJKLMNPQRTUVWXYZ"[weighted(digits(value), list(range(2, 14))) % 23] == value[0]


def british_vat(value: str) -> bool:
    body = digits(value)
    return (weighted(body[:7], [8, 7, 6, 5, 4, 3, 2]) + body[7] * 10 + body[8]) % 97 in (0, 42, 55)


def spanish_cif(value: str) -> bool:
    text = alnum(value).removeprefix("ES")
    control = (10 - digit_sums(digits(text[1:8]), [2, 1, 2, 1, 2, 1, 2]) % 10) % 10
    return text[8] == ("JABCDEFGHI"[control] if text[0] in "PQRSNW" else str(control))


def german_vat(value: str) -> bool:
    body, product = digits(value)[:9], 10
    for digit in body[:8]:
        total = (digit + product) % 10 or 10
        product = 2 * total % 11
    return (11 - product) % 10 == body[8]


def british_mpan(value: str) -> bool:
    body = digits(value)
    return weighted(body[:12], [3, 5, 7, 13, 17, 19, 23, 29, 31, 37, 41, 43]) % 11 % 10 == body[12]


def swiss_qr_reference(value: str) -> bool:
    carry = 0
    for digit in digits(value)[:26]:
        carry = [0, 9, 4, 6, 8, 2, 7, 1, 3, 5][(carry + digit) % 10]
    return (10 - carry) % 10 == digits(value)[26]


def steam_ids(value: str, form: str) -> bool:
    if form.startswith("SteamID64"):
        return int(value) > 76561197960265728
    universe, low_bit, half = value.removeprefix("STEAM_").split(":")
    return universe in "01" and low_bit in "01" and half.isdigit()


def github_token(value: str) -> bool:
    figure, text = zlib.crc32(value[4:34].encode()), ""
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    while figure:
        figure, rest = divmod(figure, 62)
        text = alphabet[rest] + text
    return text.rjust(6, "0") == value[34:]


def jwt_parts(value: str) -> bool:
    header, payload, signature = value.split(".")
    decoded = [json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))) for part in (header, payload)]
    return decoded[0]["typ"] == "JWT" and decoded[1]["exp"] > decoded[1]["iat"] and bool(signature)


def bip39(value: str, words: list[str]) -> bool:
    indexes = [words.index(word) for word in value.split(" ")]
    bits = "".join(f"{index:011b}" for index in indexes)
    entropy = int(bits[:128], 2).to_bytes(16, "big")
    return len(indexes) == 12 and bits[128:] == f"{hashlib.sha256(entropy).digest()[0] >> 4:04b}"


def pem_block(value: str) -> bool:
    lines = value.replace("\\n", "\n").split("\n")
    begin = re.fullmatch(r"-----BEGIN ([A-Z ]+)-----", lines[0])
    if not begin:
        return False
    cut = not lines[-1].startswith("-----END")  # a block pasted with its first lines only
    body = lines[1:] if cut else lines[1:-1]
    return (cut or lines[-1] == f"-----END {begin.group(1)}-----") and all(re.fullmatch(r"[A-Za-z0-9+/=]*|Version: .+", line) for line in body)


# ---------- agreement with the sheet person ----------

def belgian_person(value: str, context: Context) -> bool:
    text, person = number(value), context.person
    month = int(text[2:4])
    return (text[:2] == f"{person.birth:%y}" and month % 20 == person.birth.month and text[4:6] == f"{person.birth:%d}"
            and (int(text[6:9]) % 2 == 1) == (person.sex == "M"))


def curp_person(value: str, context: Context) -> bool:
    person = context.person
    return value[4:10] == f"{person.birth:%y%m%d}" and value[10] == ("H" if person.sex == "M" else "M") and value[16].isdigit() == (person.birth.year < 2000)


def voter_key_person(value: str, form: str, context: Context) -> bool:
    person = context.person
    return not form.startswith("clave") or (value[6:12] == f"{person.birth:%y%m%d}" and value[14] == ("H" if person.sex == "M" else "M"))


def codice_fiscale_person(value: str, context: Context) -> bool:
    text, person = value.upper(), context.person
    plain = "".join(str("LMNPQRSTUV".index(char)) if index in (6, 7, 9, 10, 12, 13, 14) and char.isalpha() else char for index, char in enumerate(text))
    day = int(plain[9:11])
    return (plain[6:8] == f"{person.birth:%y}" and "ABCDEHLMPRST".index(plain[8]) + 1 == person.birth.month
            and day % 40 == person.birth.day and (day > 40) == (person.sex == "F"))


def nir_person(value: str, context: Context) -> bool:
    text, person = value.replace(" ", ""), context.person
    postcode = person.birth_place["postcode"]
    department = text[5:8] if postcode.startswith("97") else text[5:7]
    expected = postcode[:3] if postcode.startswith("97") else ("2A", "2B", "20") if postcode.startswith("20") else postcode[:2]
    return text[0] == ("1" if person.sex == "M" else "2") and text[1:5] == f"{person.birth:%y%m}" and department in expected


def rvnr_person(value: str, context: Context) -> bool:
    text, person = alnum(value), context.person
    return text[2:8] == f"{person.birth:%d%m%y}" and text[8] == fold(person.family)[0] and (int(text[9:11]) >= 50) == (person.sex == "F")


def chi_person(value: str, context: Context) -> bool:
    text, person = number(value), context.person
    return text[:6] == f"{person.birth:%d%m%y}" and (int(text[8]) % 2 == 1) == (person.sex == "M")


def dvla_person(value: str, form: str, context: Context) -> bool:
    if form.startswith("Northern Ireland"):
        return True
    text, person = value.replace(" ", ""), context.person
    surname = fold(person.family)
    surname = "MC" + surname[3:] if surname.startswith("MAC") else surname
    month = person.birth.month + (50 if person.sex == "F" else 0)
    return (text[:5] == surname[:5].ljust(5, "9") and text[5] == str(person.birth.year // 10 % 10) and text[6:8] == f"{month:02d}"
            and text[8:10] == f"{person.birth:%d}" and text[10] == str(person.birth.year % 10) and text[11] == fold(person.given)[0])


def pesel_person(value: str, form: str, context: Context) -> bool:
    person = context.person
    month = person.birth.month + (20 if person.birth.year >= 2000 else 0)
    return not form.startswith("PL") or (value[:6] == f"{person.birth:%y}{month:02d}{person.birth:%d}" and (int(value[9]) % 2 == 1) == (person.sex == "M"))


def mrz_person(value: str, context: Context) -> bool:
    """The name line, the birth date, the sex and an expiry date after the document date, in both layouts."""
    lines, person = value.split("\n"), context.person
    if len(lines) == 2:
        name, birth, sex, expiry = lines[0][5:], lines[1][13:19], lines[1][20], lines[1][21:27]
    else:
        name, birth, sex, expiry = lines[2], lines[1][0:6], lines[1][7], lines[1][8:14]
    family, _, given = name.rstrip("<").partition("<<")
    expires = datetime.datetime.strptime(expiry, "%y%m%d").date()
    return (birth == f"{person.birth:%y%m%d}" and sex == person.sex and context.today < expires <= context.today + datetime.timedelta(days=3660)
            and mrz_fold(person.family).startswith(family.replace("<", "")) and given != "" and mrz_fold(person.given).startswith(given.replace("<", "")))


def mrz_fold(name: str) -> str:
    """The letters of a name as a machine-readable zone spells them: Ä, Ö, Ü as AE, OE, UE."""
    return fold(name.upper().replace("Ä", "AE").replace("Ö", "OE").replace("Ü", "UE"))


def parsed_date(value: str, form: str, context: Context) -> datetime.date | None:
    """The date that a value of the birth date types spells, or None if it spells none."""
    months = {name.lower(): index for names in MONTH_NAMES.values() for index, name in enumerate(names, 1)}
    if found := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value):
        year, month, day = map(int, found.groups())
    elif found := re.fullmatch(r"(\d{1,2})([./-])(\d{1,2})\2(\d{2}|\d{4})", value):
        first, second, year = int(found.group(1)), int(found.group(3)), int(found.group(4))
        month, day = (first, second) if context.country == "US" else (second, first)
        if year < 100:
            year += 1900 if year > context.today.year % 100 or 1900 + year >= context.person.birth.year else 2000
    elif found := re.fullmatch(r"(\d{4})(\d{2})(\d{2})", value):
        year, month, day = map(int, found.groups())
    elif found := re.fullmatch(r"(\d{2})(\d{2})(\d{2})", value):
        year, month, day = context.person.birth.year // 100 * 100 + int(found.group(1)), int(found.group(2)), int(found.group(3))
    elif found := re.fullmatch(r"(\d{1,2}) ?([A-Z]{3}) ?(\d{2}|\d{4})", value):
        day, month, year = int(found.group(1)), "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split().index(found.group(2)) + 1, int(found.group(3))
        if year < 100:
            year += context.person.birth.year // 100 * 100
    elif found := re.fullmatch(r"(\w+) (\d{1,2}), (\d{4})", value):
        month, day, year = months[found.group(1).lower()], int(found.group(2)), int(found.group(3))
    elif found := re.fullmatch(r"(\d{1,2}|1er|1º)\.? (?:de )?(\w+) (?:de )?(\d{4})", value):
        day, month, year = int(found.group(1).rstrip("erº")), months[found.group(2).lower()], int(found.group(3))
    else:
        return None
    return datetime.date(year, month, day)


MONTH_NAMES = {
    "en": "January February March April May June July August September October November December".split(),
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(),
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split(),
    "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(),
}


def is_birth_date(value: str, form: str, context: Context) -> bool:
    return parsed_date(value, form, context) == context.person.birth


def birth_part(value: str, form: str, context: Context) -> bool:
    birth = context.person.birth
    if form in ("year only", "CV line"):
        return value == str(birth.year)
    return str(birth.day) in re.findall(r"\d+", value) and MONTH_NAMES[context.lang][birth.month - 1] in value


def age_value(value: str, context: Context) -> bool:
    return re.search(r"\d+", value).group() == str(age(context))  # in the news style the age follows the name ("Anna Keller, 45")


def infant_age(value: str, context: Context) -> bool:
    count, days = int(re.match(r"\d+", value).group()), (context.today - context.person.birth).days
    return count in (days, days // 7) or abs(count - days / 30.44) < 1.5


def death_date(value: str, form: str, context: Context) -> bool:
    day = parsed_date(value, form, context)
    return day is not None and context.person.birth <= day <= context.today


def employment_date(value: str, form: str, context: Context) -> bool:
    sixteen = context.person.birth.year + 16
    if form == "range in a CV":
        first, last = map(int, re.findall(r"\d{4}", value))
        return sixteen <= first < last <= context.today.year
    day = parsed_date(value, form, context)
    return day is not None and datetime.date(sixteen, 1, 1) <= day <= context.today


def card_expiry(value: str, form: str, context: Context) -> bool:
    if found := re.fullmatch(r"(\d{2})/?(\d{2}|\d{4})", value):
        month, year = int(found.group(1)), int(found.group(2))
        year += 2000 if year < 100 else 0
    else:
        name, year = value.split(" ")
        month, year = [index for index, full in enumerate(MONTH_NAMES["en"], 1) if full.startswith(name)][0], int(year)
    return 1 <= month <= 12 and 12 <= months_after(year, month, context.today) <= 60


def track_person(value: str, form: str, context: Context) -> bool:
    if form == "track 2":
        return True
    family, given = value.split("^")[1].split("/")
    return family.replace(" ", "")[:6] == fold(context.person.family)[:6] and given[:1] == fold(context.person.given)[:1]


def family_in_address(value: str, context: Context) -> bool:
    """The local part of an e-mail address of the person holds the family name, or its longest word, in ASCII."""
    local = re.split(r"[@=]|%40", value.lower().removeprefix("bounce+").removeprefix("bounces+").removeprefix("news-bounces+").removeprefix("return-"))[0]
    words = [fold(word).lower() for word in re.split(r"[ -]+", context.person.family)]
    return fold(context.person.family).lower() in local or any(len(word) >= 3 and word not in PARTICLES and word in local for word in words)


PARTICLES = frozenset("de del della di da das do dos du des le la las los el van von der den zu y e te ten ter".split())


# country -> (calling code, trunk prefix, regular expression of the national number without the trunk prefix)
PHONE_PLANS = {
    "US": ("1", "", r"[2-9]\d{2}[2-9]\d{6}"), "CA": ("1", "", r"[2-9]\d{2}[2-9]\d{6}"), "QC": ("1", "", r"[2-9]\d{2}[2-9]\d{6}"),
    # an area code is the code of the home of the person (makers/contact.py REGION_AREAS): 2 to 5 digits with the line in the lengths of the plan
    "GB": ("44", "0", r"7[4-9]\d{8}|2[03489]\d{8}|1\d{9}"), "IE": ("353", "0", r"8[35679]\d{7}|1\d{7}|[2-9]\d{6,8}"),
    "AU": ("61", "0", r"4\d{8}|[2378]\d{8}"), "FR": ("33", "0", r"[1-79]\d{8}"), "BE": ("32", "0", r"4[6-9]\d{7}|[2349]\d{7}|[15-8]\d{7}"),
    "CH_FR": ("41", "0", r"7[5-9]\d{7}|[2-9]\d{8}"), "CH_DE": ("41", "0", r"7[5-9]\d{7}|[2-9]\d{8}"),
    "ES": ("34", "", r"[6789]\d{8}"), "MX": ("52", "", r"1?\d{10}"), "AR": ("54", "0", r"9?(11(15)?\d{8}|[2-3]\d{2}(15)?\d{7}|[2-3]\d{3}(15)?\d{6})"),
    "CO": ("57", "", r"3\d{9}"), "DE": ("49", "0", r"1[5-7]\d{8,9}|[2-9]\d{6,11}"), "AT": ("43", "0", r"6[5-9]\d{8,9}|1\d{4,8}|[2-7]\d{7,8}"),
    "IT": ("39", "", r"3\d{9}|0\d{9}"), "PT": ("351", "", r"9[1236]\d{7}|2\d{8}"), "BR": ("55", "", r"[1-9]\d(9\d{8}|[2-5]\d{7})"),
}
EXTENSION = re.compile(r"(,? ?(x|ext\.?|extension|poste|extensión|int\.|interno|extensão|ramal|r\.|Durchwahl|DW|App\.) ?\d{2,5}|-\d{1,3})$")  # 2 to 5 digits (D40 P3)


def national_number(value: str, country: str, extension: bool = False) -> str | None:
    """The digits of a phone number of the country without calling code and trunk prefix, or None if the plan does not hold them."""
    code, trunk, plan = PHONE_PLANS[country]
    text = EXTENSION.sub("", value) if extension else value
    text = text.replace("(0)", "")
    international = re.match(rf"\(?(\+|00){code}\)?", text.replace(" ", "")) is not None or (code == "1" and re.match(r"1-", text) is not None)
    figures = number(text)
    if international:
        figures = figures.removeprefix("00").removeprefix(code)
    elif trunk:
        if not figures.startswith(trunk):
            return None
        figures = figures[len(trunk):]
    return figures if re.fullmatch(plan, figures) else None


def phone_plan(value: str, form: str, context: Context) -> bool:
    if form == "Réunion, international":  # an overseas department has a calling code of its own
        return re.fullmatch(r"\+26269[23]\d{6}", value.replace(" ", "")) is not None
    return national_number(value, context.country, extension="extension" in form) is not None


def e164(value: str, form: str, context: Context) -> bool:
    code = PHONE_PLANS[context.country][0]
    return value.lstrip("+").startswith(code) and national_number("+" + value.lstrip("+"), context.country) is not None


def position_in_country(value: str, form: str, context: Context) -> bool:
    first, second = (float(figure) for figure in re.findall(r"-?\d+\.\d+", value))
    latitude, longitude = (second, first) if form.startswith("GeoJSON") else (first, second)
    # from Tierra del Fuego to Nunavut and from Hawaii to Queensland: a position lies in the region of the home (makers/contact.py REGION_POINTS)
    return -56 <= latitude <= 65 and -159 <= longitude <= 154 and all(len(figure.split(".")[1]) >= 4 for figure in re.findall(r"-?\d+\.\d+", value))


def public_address(value: str, form: str, context: Context) -> bool:
    address = ipaddress.ip_address(value.split(":")[0])
    documentation = any(address in ipaddress.ip_network(network) for network in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24"))
    return documentation or address.is_global


def private_address(value: str, form: str, context: Context) -> bool:
    address = ipaddress.ip_address(value.split("/")[0])
    return any(address in ipaddress.ip_network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10"))


def ipv6(value: str, form: str, context: Context) -> bool:
    ipaddress.IPv6Address(value)  # the address alone: a zone or a bracket raises
    return value.count("::") <= 1


# The mobile country code (ITU E.212) and the country calling code, by the country code that starts an IMSI or ICCID format of the taxonomy.
MOBILE_CODES = {"FR": ("208", "33"), "US": ("310", "1"), "GB": ("234", "44"), "IE": ("272", "353"), "AU": ("505", "61"), "CA": ("302", "1"), "BE": ("206", "32"),
                "CH": ("228", "41"), "ES": ("214", "34"), "MX": ("334", "52"), "AR": ("722", "54"), "CO": ("732", "57"), "DE": ("262", "49"), "AT": ("232", "43"),
                "IT": ("222", "39"), "PT": ("268", "351"), "BR": ("724", "55")}
HEX = "[0-9a-f]"
B58 = "[1-9A-HJ-NP-Za-km-z]"
B64URL = "[A-Za-z0-9_-]"
IBAN_BODY = {"GB": r"[A-Z]{4}\d{14}", "IE": r"[A-Z]{4}\d{14}", "FR": r"\d{10}[0-9A-Z]{11}\d{2}", "BE": r"\d{12}", "CH": r"\d{17}", "ES": r"\d{20}",
             "DE": r"\d{18}", "AT": r"\d{16}", "IT": r"[A-Z]\d{22}", "PT": r"\d{21}", "BR": r"\d{23}[A-Z][0-9A-Z]", "NL": r"[A-Z]{4}\d{10}", "LU": r"\d{16}"}


IBAN_SURFACE = r"(?i)[A-Z0-9]+|([A-Z0-9]{4} )+[A-Z0-9]{1,4}"  # unbroken, or in groups of four as printed


def iban_of(*codes: str):
    """A rule: the value is an IBAN of one of these countries, with the national length and a valid check."""
    return lambda value, form, context: any(re.fullmatch(rf"{code}\d{{2}}{IBAN_BODY[code]}", alnum(value)) for code in codes) and iban(value)


# entity type -> function(value, format, context) that is True for a value that follows the rule
RULES = {
    # government
    "at_steuernummer": lambda value, form, context: austrian_tax_number(value),
    "at_svnr": lambda value, form, context: austrian_svnr(value) and number(value)[4:] == f"{context.person.birth:%d%m%y}",
    "de_rvnr": lambda value, form, context: german_rvnr(value) and rvnr_person(value, context),
    "de_kvnr": lambda value, form, context: german_kvnr(value),
    "pt_cartao_cidadao_number": lambda value, form, context: portuguese_card(value),
    "br_titulo_eleitor": lambda value, form, context: brazilian_titulo(value),
    "mx_rfc_person": lambda value, form, context: mexican_rfc(value) and alnum(value)[4:10] == f"{context.person.birth:%y%m%d}",
    "au_medicare_number": lambda value, form, context: australian_medicare(value),
    "fr_numero_fiscal": lambda value, form, context: french_tax_number(value),
    "ca_health_card_number": lambda value, form, context: not form.startswith("British Columbia") or bc_phn(value),
    "driving_licence_br_cnh": lambda value, form, context: brazilian_cnh(value),
    "us_ssn": lambda value, form, context: us_ssn(value),
    "gb_nino": lambda value, form, context: british_nino(value),
    "us_itin": lambda value, form, context: itin_group(value, form),
    "de_steuer_id": lambda value, form, context: steuer_id_digits(value),
    "be_national_register_number": lambda value, form, context: belgian_person(value, context),
    "mx_curp": lambda value, form, context: curp_person(value, context),
    "mx_ine_voter_card": lambda value, form, context: voter_key_person(value, form, context),
    "it_codice_fiscale": lambda value, form, context: codice_fiscale_person(value, context),
    "fr_nir": lambda value, form, context: nir_person(value, context),
    "gb_chi_number": lambda value, form, context: chi_person(value, context),
    "driving_licence_gb": dvla_person,
    "identity_document_number_foreign": pesel_person,
    "us_dea_number": lambda value, form, context: value[1] == fold(context.person.family)[0],
    "mrz_passport_td3": lambda value, form, context: mrz_person(value, context),
    "mrz_id_card_td1": lambda value, form, context: mrz_person(value, context),
    "ar_cuil_cuit": lambda value, form, context: alnum(value)[:2] in ("23", "20" if context.person.sex == "M" else "27"),
    "gb_hc_number": lambda value, form, context: 320_000_001 <= int(number(value)[:9]) <= 399_999_999,
    "professional_licence_generic": lambda value, form, context: not form.startswith("CH/AT") or CHECKS["ch_ahv"]("13 digits", value) is True,
    # registry and finance
    "bank_account_fr": lambda value, form, context: iban_of("FR")(value, form, context) and french_rib(value),
    "bank_account_es": lambda value, form, context: iban_of("ES")(value, form, context) and spanish_ccc(value),
    "bank_account_it": lambda value, form, context: iban_of("IT")(value, form, context) and italian_cin(value),
    "bank_account_pt": lambda value, form, context: iban_of("PT")(value, form, context) and portuguese_nib(value),
    "bank_account_be": lambda value, form, context: iban_of("BE")(value, form, context) and belgian_account(value),
    "bank_account_ar": lambda value, form, context: argentine_cbu(value),
    "bank_account_gb": lambda value, form, context: not form.startswith("IBAN") or iban_of("GB")(value, form, context),
    "bank_account_br": lambda value, form, context: not form.startswith("IBAN") or iban_of("BR")(value, form, context),
    "bank_account_ie": iban_of("IE"), "bank_account_ch": iban_of("CH"), "bank_account_de": iban_of("DE"), "bank_account_at": iban_of("AT"),
    "br_renavam": lambda value, form, context: renavam(value),
    "gb_upn_uln": lambda value, form, context: not form.startswith("UPN") or british_upn(value),
    "gb_company_and_vat_number": lambda value, form, context: form != "VAT" or british_vat(value),
    "es_cif": lambda value, form, context: spanish_cif(value),
    "mx_rfc_company": lambda value, form, context: mexican_rfc(value),
    "de_company_numbers": lambda value, form, context: form.startswith("Handelsregister") or german_vat(value),
    "gb_mpan_mprn": lambda value, form, context: not form.startswith("MPAN") or british_mpan(value),
    "payment_reference_structured": lambda value, form, context: not form.startswith("CH") or swiss_qr_reference(value),
    "account_or_user_id": lambda value, form, context: not form.startswith("Steam") or steam_ids(value, form),
    "btc_address": lambda value, form, context: not form.startswith("bech32") or bech32_valid(value),
    "other_chain_address": lambda value, form, context: (
        bech32_valid(value) if form in ("Cosmos", "Litecoin bech32") else form == "Solana" or base58check(value)),
    "payment_card_number": lambda value, form, context: len(number(value)) == (15 if number(value)[:2] in ("34", "37") else 16),
    "card_expiry_date": card_expiry,
    "card_track_data": track_person,
    "civil_registry_record_number": lambda value, form, context: form != "DE" or value.endswith(f"/{context.person.birth.year}"),
    "iban_other_country": iban_of("NL", "LU"),
    "cheque_code_line": lambda value, form, context: CHECKS["us_aba_routing_number"]("9 digits", value[1:10]) is True,
    "bank_account_us": lambda value, form, context: form != "routing + account" or number(value)[:2] in [f"{figure:02d}" for figure in (*range(13), *range(21, 33), *range(61, 73), 80)],
    # contact
    "date_of_birth_numeric": is_birth_date, "date_of_birth_written": is_birth_date, "date_of_birth_compact": is_birth_date,
    "birth_year_or_partial_date": birth_part,
    "age_in_years": lambda value, form, context: age_value(value, context),
    "age_of_infant": lambda value, form, context: infant_age(value, context),
    "date_of_death": death_date,
    "date_of_employment": employment_date,
    "email_address_personal": lambda value, form, context: family_in_address(value, context),
    "email_address_work": lambda value, form, context: family_in_address(value, context),
    "email_in_url_or_header": lambda value, form, context: family_in_address(value, context),
    "phone_in_uri_or_app_id": e164,
    "fax_number": phone_plan,
    "gps_decimal_degrees": position_in_country,
    **{entity_id: phone_plan for entity_id in IDS if re.fullmatch(r"phone_[a-z]{2}", entity_id)},
    # tech
    "ipv4_public": public_address, "ipv4_private": private_address, "ipv6_address": ipv6,
    "imei": lambda value, form, context: form.startswith(("IMEISV", "MEID")) or luhn(value),  # an IMEISV and an MEID are written without a check digit
    "source_forge_token": lambda value, form, context: not form.startswith("GitHub classic") or github_token(value),
    "jwt": lambda value, form, context: jwt_parts(value),
    "pem_private_key": lambda value, form, context: pem_block(value),
    "ssh_or_pgp_private_key": lambda value, form, context: pem_block(value.replace("\n\n", "\n")),
    "seed_phrase": lambda value, form, context: bip39(value, BIP39_WORDS),
    "wallet_private_key": lambda value, form, context: not form.startswith("Bitcoin") or (len(value) == 52 and value[0] in "KL"),
    "pin_numeric": lambda value, form, context: len(value) != 4 or not 1900 <= int(value) <= 2099,
    "mac_address": lambda value, form, context: (int(alnum(value)[:2], 16) & 2 == 2) == form.startswith("randomised") and int(alnum(value)[:2], 16) & 1 == 0,
}

# entity type -> start of a format description ("" is every format) -> regular expression of the whole value
SHAPES: dict[str, dict[str, str]] = {
    # ---- government documents ----
    "ie_ppsn": {"7 digits": r"\d{7}[A-W][ABH]", "old form": r"\d{7}[A-W]"},
    "fr_cni_number": {"card since 2021": r"(?=.*\d)(?=.*[A-Z])[A-Z0-9]{9}", "card 1995": r"\d{12}"},
    "be_national_register_number": {"": r"\d{2}\.\d{2}\.\d{2}-\d{3}\.\d{2}|\d{11}"},
    "be_eid_card_number": {"": r"\d{3}-\d{7}-\d{2}|\d{12}"},
    "es_dni": {"8 digits": r"\d{8}[A-Za-z]", "with separators": r"(\d{8}|\d{2}\.\d{3}\.\d{3})[- ]?[A-Z]", "NIF without DNI": r"[KLM]\d{7}[A-Z]",
               "card support number": r"[A-Z]{3}\d{6}"},
    "es_nie": {"": r"[XYZ]-?\d{7}-?[A-Z]|[xyz]\d{7}[a-z]"},
    "mx_curp": {"": r"[A-Z]{4}\d{6}[HM][A-Z]{2}[B-DF-HJ-NP-TV-Z]{3}[0-9A-Z]\d"},
    "mx_ine_voter_card": {"clave": r"[A-Z]{6}\d{6}(0[1-9]|[12]\d|3[0-2])[HM]\d{3}", "CIC": r"\d{9}", "OCR": r"\d{13}"},
    "ar_dni": {"with dots": r"[1-5]\d\.\d{3}\.\d{3}", "plain": r"[1-5]\d{7}", "foreign resident": r"9[2-9]\.?\d{3}\.?\d{3}"},
    "co_cedula": {"NUIP": r"1\.\d{3}\.\d{3}\.\d{3}", "older": r"\d{1,2}\.\d{3}\.\d{3}|\d{7,8}", "tarjeta": r"1\d{9}|1\.\d{3}\.\d{3}\.\d{3}"},
    "de_personalausweis_number": {"9 characters": r"[LMNPRTVWXY][1-9CFGHJKLMNPRTVWXYZ]{8}", "with printed": r"[LMNPRTVWXY][1-9CFGHJKLMNPRTVWXYZ]{8}\d"},
    "it_carta_identita_number": {"electronic": r"C[A-Z]\d{5}[A-Z]{2}", "paper": r"[A-Z]{2} ?\d{7}"},
    "it_tessera_elettorale": {"": r"\d{9}"},
    "pt_cartao_cidadao_number": {"": r"\d{8} ?\d ?[A-Z0-9]{2}\d"},
    "br_cpf": {"with separators": r"\d{3}\.\d{3}\.\d{3}-\d{2}", "plain": r"\d{11}"},
    "br_titulo_eleitor": {"": r"\d{4} \d{4} \d{4}|\d{12}"},
    "gb_electoral_roll_number": {"polling": r"[A-Z]{2,3}\d?-\d{3,4}", "with suffix": r"[A-Z]{2,3}\d? \d{3,4}/\d"},
    "us_voter_registration_number": {"state": r"\d{7,12}", "Texas": r"\d{10}"},
    "identity_document_number_foreign": {"NL": r"\d{9}", "PL": r"\d{11}", "generic": r"\d{8,10}"},
    "us_itin": {"ITIN": r"9\d{2}-\d{2}-\d{4}", "ATIN": r"9\d{2}-93-\d{4}", "PTIN": r"P\d{8}"},
    "gb_utr": {"10 digits": r"\d{10}|\d{5} \d{5}", "with K": r"\d{10}K"},
    "au_tfn": {"": r"\d{3}([ -]?)\d{3}\1\d{3}"},
    "fr_numero_fiscal": {"": r"[0-3]\d \d{2} \d{3} \d{3} \d{3}|[0-3]\d{12}"},
    "de_steuer_id": {"": r"[1-9]\d \d{3} \d{3} \d{3}|[1-9]\d{10}"},
    "at_steuernummer": {"": r"\d{2}[- ]\d{3}/\d{4}|\d{9}"},
    "it_codice_fiscale": {"16 characters": r"(?i)[A-Z]{6}\d{2}[A-EHLMPRST]\d{2}[A-Z]\d{3}[A-Z]", "omocodia": r"[A-Z]{6}[\dL-V]{2}[A-EHLMPRST][\dL-V]{2}[A-Z][\dL-V]{3}[A-Z]"},
    "pt_nif": {"9 digits": r"[123]\d{8}|[123]\d{2} \d{3} \d{3}", "with country": r"PT[123]\d{8}"},
    "mx_rfc_person": {"": r"[A-Z]{4}(-?)\d{6}\1[A-Z0-9]{3}"},
    "ar_cuil_cuit": {"XX-": r"2[0347]-\d{8}-\d", "plain": r"2[0347]\d{9}"},
    "co_nit_person": {"": r"(\d{1,3}(\.\d{3})+|\d{7,10})-\d"},
    "us_ssn": {"AAA": r"\d{3}-\d{2}-\d{4}", "plain": r"\d{9}", "with spaces": r"\d{3} \d{2} \d{4}"},
    "gb_nino": {"2 letters": r"[A-Z]{2} \d{2} \d{2} \d{2} [A-D]", "plain": r"(?i)[A-Z]{2}\d{6}[A-D]"},
    "ca_sin": {"": r"\d{3}([ -]?)\d{3}\1\d{3}"},
    "au_centrelink_crn": {"": r"\d{3} \d{3} \d{3}[A-Z]|\d{9}[A-Z]"},
    "fr_nir": {"15 characters": r"[12] \d{2} (0[1-9]|1[0-2]) (\d{2}|2[AB]) \d{3} \d{3} \d{2}", "plain": r"[12]\d{2}(0[1-9]|1[0-2])(\d{2}|2[AB])\d{8}"},
    "ch_ahv": {"": r"756\.\d{4}\.\d{4}\.\d{2}|756\d{10}"},
    "de_rvnr": {"12 characters": r"\d{8}[A-Z]\d{3}", "with spaces": r"\d{2} \d{6} [A-Z] \d{3}"},
    "at_svnr": {"": r"\d{4} ?\d{6}"},
    "br_pis_nis": {"": r"\d{3}\.\d{5}\.\d{2}-\d|\d{11}"},
    "fr_nne": {"": r"\d{8,9}"},
    "us_medicare_mbi": {"": r"[1-9][AC-HJKMNP-RT-Y][AC-HJKMNP-RT-Y0-9]\d(-?)[AC-HJKMNP-RT-Y][AC-HJKMNP-RT-Y0-9]\d\1[AC-HJKMNP-RT-Y]{2}\d{2}"},
    "gb_nhs_number": {"10 digits": r"\d{3}([ -]?)\d{3}\1\d{4}", "never-issued": r"999([ -]?)\d{3}\1\d{4}"},
    "gb_chi_number": {"": r"\d{10}|\d{6} \d{4}"},
    "au_medicare_number": {"": r"[2-6]\d{3} \d{5} \d|[2-6]\d{9,10}"},
    "au_ihi": {"": r"8003 60\d{2} \d{4} \d{4}|800360\d{10}"},
    "au_hpi_i": {"": r"8003 61\d{2} \d{4} \d{4}|800361\d{10}"},
    "ca_health_card_number": {"Ontario": r"\d{4}([- ]?)\d{3}\1\d{3}\1[A-Z]{2}", "British Columbia": r"9\d{3} \d{3} \d{3}|9\d{9}", "Alberta": r"\d{5}-?\d{4}",
                              "Manitoba": r"\d{9}"},
    "de_kvnr": {"": r"[A-Z]\d{9}"},
    "gb_hc_number": {"": r"3[2-9]\d([ -]?)\d{3}\1\d{4}"},
    "passport_us": {"9 digits": r"\d{9}", "newer book": r"[A-Z]\d{8}", "passport card": r"C\d{8}"},
    "passport_ie": {"": r"[A-Z]{2}\d{7}"}, "passport_au": {"1 letter": r"[NEDFACX]\d{7}", "2 letters": r"(P[A-Z]|R[A-Z])\d{7}"},
    "passport_fr": {"": r"\d{2}[A-Z]{2}\d{5}"}, "passport_ch": {"": r"[A-Z]\d{7}"}, "passport_es": {"": r"[A-Z]{3}\d{6}"},
    "passport_mx": {"": r"[A-Z]\d{8}"}, "passport_ar": {"": r"[A-Z]{3}\d{6}"},
    "passport_de": {"9 characters": r"[CFGHJK][1-9CFGHJKLMNPRTVWXYZ]{8}", "with printed": r"[CFGHJK][1-9CFGHJKLMNPRTVWXYZ]{8}\d"},
    "passport_at": {"": r"[A-Z]\d{7}"}, "passport_it": {"": r"[A-Z]{2}\d{7}"}, "passport_pt": {"": r"[A-Z]{2}\d{6}"}, "passport_br": {"": r"[A-Z]{2}\d{6}"},
    "mrz_passport_td3": {"": r"P<[A-Z<]{42}\n[A-Z0-9<]{9}\d[A-Z<]{3}\d{7}[MF]\d{7}[A-Z0-9<]{14}\d\d"},
    "mrz_id_card_td1": {"": r"[IAC][A-Z<][A-Z<]{3}[A-Z0-9<]{9}\d[A-Z0-9<]{15}\n\d{7}[MF]\d{7}[A-Z<]{3}[A-Z0-9<]{11}\d\n[A-Z<]{30}"},
    "driving_licence_gb": {"16 characters": r"[A-Z9]{5} ?\d{6} ?[A-Z][A-Z9]\d[A-Z]{2}", "Northern Ireland": r"\d{8}"},
    "driving_licence_au": {"NSW": r"\d{8}", "Victoria": r"\d{9}", "Queensland": r"\d{9}", "Western": r"\d{7}"},
    "driving_licence_fr": {"card since 2013": r"\d{2}[A-Z]{2}\d{5}", "NEPH": r"\d{12}"},
    "driving_licence_at": {"": r"\d{8}"}, "driving_licence_br_cnh": {"": r"\d{11}"},
    "us_immigration_number": {"A-Number": r"A\d{9}", "spaced": r"A-\d{3} \d{3} \d{3}", "receipt": r"(EAC|WAC|LIN|SRC|MSC|IOE|NBC)\d{10}",
                              "I-94": r"\d{11}", "SEVIS": r"N\d{10}"},
    "fr_numero_etranger": {"numéro": r"\d{10}", "card number": r"[A-Z0-9]{9}"}, "es_tie_card": {"": r"E\d{8}"},
    "co_cedula_extranjeria": {"cédula": r"\d{6,7}", "PPT": r"\d{6,8}"}, "us_npi": {"": r"[12]\d{9}"}, "us_dea_number": {"": r"[ABFGMPR][A-Z]\d{7}"},
    "es_colegiado": {"doctor": r"(0[1-9]|[1-4]\d|5[0-2])\d{7}", "lawyer": r"\d{1,3}\.\d{3}|\d{5,6}"},
    "orcid_id": {"16 characters": r"000[09]-00\d{2}-\d{4}-\d{3}[\dX]", "as URL": r"https://orcid\.org/000[09]-00\d{2}-\d{4}-\d{3}[\dX]"},
    "bar_or_notary_number": {"US": r"\d{5,7}", "FR": r"[A-Z]\d{4}", "GB": r"\d{6,7}"},
    # ---- registrations and money ----
    "plate_us": {"California": r"[1-9][A-Z]{3}\d{3}", "New York": r"[A-Z]{3}[- ]?\d{4}", "with state": r"[A-Z]{2} [A-Z]{3} \d{4}"},
    "plate_gb": {"since 2001": r"[A-HJ-PR-Y]{2}(0[2-9]|[1-7]\d) ?[A-HJ-PR-Z]{3}", "older": r"[A-HJ-NPR-TV-Y]\d{1,3} ?[A-HJ-PR-Z]{3}", "Northern": r"[A-HJ-PR-Z]{2}Z ?\d{4}"},
    "plate_ie": {"year": r"(1[3-9]|2\d)[12]([- ])[A-Z]{1,2}\2\d{1,6}", "before": r"\d{2}([- ])[A-Z]{1,2}\1\d{1,6}"},
    "plate_fr": {"SIV": r"[A-HJ-NP-TV-Z]{2}([- ]?)\d{3}\1[A-HJ-NP-TV-Z]{2}", "old": r"\d{1,4} ?[A-Z]{2,3} ?\d{2}"},
    "plate_be": {"since 2010": r"[12]([- ]?)[A-Z]{3}\1\d{3}", "older": r"[A-Z]{3}[- ]?\d{3}"},
    "plate_ch": {"": r"[A-Z]{2} ?\d{3,6}"},
    "plate_es": {"since 2000": r"\d{4}[- ]?[B-DF-HJ-NPR-TV-Z]{3}", "old": r"[A-Z]{1,2}([- ]?)\d{4}\1[A-Z]{1,2}"},
    "plate_ar": {"Mercosur": r"[A-Z]{2} ?\d{3} ?[A-Z]{2}", "1995": r"[A-Z]{3} ?\d{3}"},
    "plate_co": {"cars": r"[A-Z]{3}[- ]?\d{3}", "motorcycles": r"[A-Z]{3} ?\d{2}[A-Z]"},
    "plate_de": {"district": r"[A-ZÄÖÜ]{1,3}-[A-Z]{1,2} \d{1,4}", "electric": r"[A-ZÄÖÜ]{1,3}-[A-Z]{1,2} \d{1,4}E", "with space": r"[A-ZÄÖÜ]{1,3} [A-Z]{1,2} \d{1,4}"},
    "plate_at": {"Vienna": r"W[- ]\d{5}[A-Z]", "district": r"[A-Z]{2}[- ]\d{3}[A-Z]{2}"},
    "plate_it": {"since 1994": r"[A-HJ-NPR-TV-Z]{2} \d{3} [A-HJ-NPR-TV-Z]{2}", "unbroken": r"[A-HJ-NPR-TV-Z]{2}\d{3}[A-HJ-NPR-TV-Z]{2}"},
    "plate_pt": {"since 2020": r"[A-Z]{2}([- ])\d{2}\1[A-Z]{2}", "2005": r"\d{2}([- ])[A-Z]{2}\1\d{2}"},
    "plate_br": {"Mercosul": r"[A-Z]{3}\d[A-Z]\d{2}", "old": r"[A-Z]{3}[- ]?\d{4}"},
    "vin": {"": r"[A-HJ-NPR-Z0-9]{17}"}, "br_renavam": {"": r"\d{11}"},
    "aircraft_or_boat_registration": {"FR": r"F-[A-Z]{4}", "DE": r"D-[A-Z]{4}", "US": r"N[1-9](\d{0,4}|\d{0,3}[A-HJ-NP-Z]|\d{0,2}[A-HJ-NP-Z]{2})"},
    "gb_upn_uln": {"UPN": r"[A-HJ-NP-RT-Z]\d{12}", "ULN": r"[1-9]\d{9}"}, "au_usi": {"": r"(?!\d{10})[A-HJ-NP-Z2-9]{10}"}, "us_dod_id": {"": r"\d{10}"},
    "bank_account_us": {"routing": r"\d{9}( / | )\d{8,12}", "labelled": r"\d{8,12}"},
    "bank_account_gb": {"sort code": r"(\d{2}-\d{2}-\d{2}|\d{6}) \d{8}", "IBAN": IBAN_SURFACE},
    "bank_account_ie": {"": IBAN_SURFACE}, "bank_account_fr": {"": IBAN_SURFACE}, "bank_account_be": {"": IBAN_SURFACE},
    "bank_account_ch": {"": IBAN_SURFACE}, "bank_account_es": {"": IBAN_SURFACE}, "bank_account_de": {"": IBAN_SURFACE},
    "bank_account_at": {"": IBAN_SURFACE}, "bank_account_it": {"": IBAN_SURFACE}, "bank_account_pt": {"": IBAN_SURFACE},
    "iban_other_country": {"NL": IBAN_SURFACE, "LU": IBAN_SURFACE},
    "bank_account_au": {"": r"(\d{3}-\d{3}|\d{6}) \d{6,9}"}, "bank_account_ca": {"": r"\d{5}([- ])\d{3}\1\d{7,12}"},
    "bank_account_mx": {"": r"\d{18}"}, "bank_account_ar": {"CBU": r"\d{22}", "CVU": r"000\d{19}"}, "bank_account_co": {"": r"\d{10,11}"},
    "bank_account_br": {"agência": r"(Ag\.? |Agência )?\d{4}(-\d)? (C/C|Conta|/) \d{5,8}-[\dX]", "IBAN": IBAN_SURFACE},
    "instant_payment_alias": {"BR": rf"{HEX}{{8}}-{HEX}{{4}}-4{HEX}{{3}}-[89ab]{HEX}{{3}}-{HEX}{{12}}", "AR": r"[a-z0-9]+\.[a-z0-9]+\.[a-z0-9]+"},
    "cheque_code_line": {"": r"⑆\d{9}⑆ \d{12}⑈ \d{4}"},
    "payment_card_number": {
        "Visa": r"4\d{3}([ -])\d{4}\1\d{4}\1\d{4}", "Mastercard": r"(5[1-5]\d{2}|2[2-7]\d{2})([ -])\d{4}\2\d{4}\2\d{4}", "Amex": r"3[47]\d{2}([ -])\d{6}\1\d{5}",
        "unbroken": r"\d{15,16}", "Discover": r"(6011|65\d{2})([ -])\d{4}\2\d{4}\2\d{4}", "Maestro": r"(50|5[6-9]|6\d)\d{2}([ -])\d{4}\2\d{4}\2\d{4}",
        "JCB": r"35[2-8]\d([ -])\d{4}\1\d{4}\1\d{4}", "UnionPay": r"62\d{2}([ -])\d{4}\1\d{4}\1\d{4}", "Elo": r"(6362[ -]9[78]|6363[ -]68|6277[ -]80|6550[ -]0\d|6516[ -]5[23])\d{2}([ -])\d{4}\2\d{4}",
        "Hipercard": r"6062([ -])82\d{2}\1\d{4}\1\d{4}", "Carnet": r"5062([ -])21\d{2}\1\d{4}\1\d{4}",
    },
    "card_track_data": {"track 1": r"%B\d{16}\^[A-Z ]{1,26}/[A-Z ]{1,25}\^\d{4}\d{3}\d{16}\?", "track 2": r";\d{16}=\d{4}\d{3}\d{13}\?"},
    "card_security_code": {"3 digits": r"\d{3}", "Amex": r"\d{4}", "fr": r"\d{3}"},
    "card_expiry_date": {"MM/YY": r"(0[1-9]|1[0-2])/\d{2}", "MM/YYYY": r"(0[1-9]|1[0-2])/20\d{2}", "after a cue": r"(0[1-9]|1[0-2])\d{2}", "English": r"[A-Z][a-z]{2,8} 20\d{2}"},
    "btc_address": {"P2PKH": rf"1{B58}{{25,33}}", "P2SH": rf"3{B58}{{33}}", "bech32": r"bc1q[02-9ac-hj-np-z]{38}"},
    "eth_address": {"": rf"0x{HEX}{{40}}"},
    "other_chain_address": {"Litecoin bech32": r"ltc1q[02-9ac-hj-np-z]{38}", "Litecoin": rf"L{B58}{{33}}", "Dogecoin": rf"D{B58}{{33}}", "TRON": rf"T{B58}{{33}}",
                            "Solana": rf"{B58}{{32,44}}", "Cosmos": r"cosmos1[02-9ac-hj-np-z]{38}"},
    "crypto_extended_public_key": {"": rf"xpub{B58}{{107}}"},
    "bic_swift": {"11": r"[A-Z]{6}[A-Z0-9]{5}", "8": r"[A-Z]{6}[A-Z0-9]{2}"}, "us_aba_routing_number": {"": r"\d{9}"},
    "us_ein": {"": r"\d{2}-?\d{7}"},
    "gb_company_and_vat_number": {"Companies House": r"\d{8}", "Scottish": r"SC\d{6}", "VAT": r"(GB ?)?(\d{3} \d{4} \d{2}|\d{9})"},
    "ie_cro_and_vat_number": {"CRO": r"\d{5,6}", "VAT": r"(IE ?)?\d{7}[A-W][AH]?"},
    "au_abn_acn": {"ABN": r"\d{2} \d{3} \d{3} \d{3}|\d{11}", "ACN": r"\d{3} \d{3} \d{3}|\d{9}"},
    "ca_bn_neq": {"BN": r"\d{9} R[TPCM]000\d", "NEQ": r"(11|22|33)\d{8}"},
    "fr_siren_siret_tva": {"SIREN": r"\d{3} \d{3} \d{3}|\d{9}", "SIRET": r"\d{3} \d{3} \d{3} \d{5}|\d{14}", "TVA": r"FR ?\d{2} ?(\d{3} \d{3} \d{3}|\d{9})",
                           "RCS": r"RCS [^\d]+ [AB] \d{3} \d{3} \d{3}"},
    "be_bce_number": {"10 digits": r"[01]\d{3}([. ]?)\d{3}\1\d{3}", "TVA": r"BE ?[01]\d{3}\.?\d{3}\.?\d{3}"},
    "ch_uid": {"CHE": r"CHE-\d{3}\.\d{3}\.\d{3}", "with VAT": r"CHE-\d{3}\.\d{3}\.\d{3} (MWST|TVA)"},
    "es_cif": {"letter": r"[A-HJNP-SUVW]\d{7}[0-9A-J]", "VAT": r"ES[A-HJNP-SUVW]\d{7}[0-9A-J]"},
    "mx_rfc_company": {"": r"[A-Z]{3}\d{6}[A-Z0-9]{2}[0-9A]"}, "ar_cuit_company": {"": r"3[034](-?)\d{8}\1\d"},
    "co_nit_company": {"": r"[89](\d{2}\.\d{3}\.\d{3}|\d{8})-\d"},
    "de_company_numbers": {"USt": r"DE ?\d{9}|DE \d{3} \d{3} \d{3}", "Handelsregister": r"HR[AB] \d{3,6}", "W-IdNr": r"DE\d{9}-\d{5}"},
    "it_partita_iva": {"partita": r"\d{11}", "REA": r"[A-Z]{2}( - |-| )\d{6,7}"}, "pt_nipc": {"": r"5\d{8}|5\d{2} \d{3} \d{3}"},
    "br_cnpj": {"numeric": r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{14}", "alphanumeric": r"[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/\d{4}-\d{2}|[0-9A-Z]{8}\d{6}"},
    "lei": {"": r"[0-9A-Z]{18}\d{2}"},
    "sepa_creditor_identifier": {"DE": r"DE\d{2}ZZZ0\d{10}", "FR": r"FR\d{2}ZZZ[A-Z0-9]{6}", "any": r"(ES|AT|BE|IT|PT)\d{2}ZZZ[A-Z0-9]{6,16}"},
    "payment_reference_structured": {"ISO": r"RF\d{2}[A-Z0-9]{1,21}|RF\d{2}( [A-Z0-9]{1,4}){1,6}", "BE": r"(\+{3}|\*{3})\d{3}/\d{4}/\d{5}(\+{3}|\*{3})",
                                     "CH": r"\d{27}|\d{2}( \d{5}){5}"},
    "tracking_number": {"": r"[A-Z]{2}\d{9}[A-Z]{2}", "UPS": r"1Z[0-9A-Z]{15}\d"}, "flight_booking_reference": {"": r"[A-Z2-9]{6}"},
    "meeting_id": {"9-11": r"\d{3}([ -]?)\d{3,4}\1\d{3,4}", "letters": r"[a-z]{3}-[a-z]{4}-[a-z]{3}"},
    "gb_mpan_mprn": {"MPAN": r"\d{2} \d{4} \d{4} \d{3}|\d{13}", "gas": r"\d{10}"},
    "masked_account_or_id": {"SSN": r"(\*{3}-\*{2}|XXX-XX)-\d{4}", "CPF": r"\*{3}\.\d{3}\.\d{3}-\*{2}", "IBAN": r"[A-Z]{2}\d{2} ?([*X]{1,4} ?)+[0-9A-Z ]{4,5}",
                             "phone": r"(\+\d{1,3} )?[\d*() -]+\d{2}"},
    "card_last_digits": {"masked": r"([*•]{4} ?){1,3}\d{4}", "phrase": r"\d{4}", "X form": r"((XXXX|xxxx)[- ]?){3}\d{4}", "first six": r"\d{6}[*X]{6}\d{4}"},
    # ---- contact ----
    "po_box": {"": r"[A-ZÀ-ÿa-z. ]+ \d{2,5}|Postfach \d{2} \d{2} \d{2}"},
    "gps_decimal_degrees": {"pair": r"-?\d{1,3}\.\d{4,6}, ?-?\d{1,3}\.\d{4,6}", "URL": r"lat(itude)?=-?\d{1,3}\.\d{4,6}&(lon|lng|longitude)=-?\d{1,3}\.\d{4,6}",
                            "geo URI": r"-?\d{1,3}\.\d{4,6},-?\d{1,3}\.\d{4,6}", "GeoJSON": r"-?\d{1,3}\.\d{4,6}, ?-?\d{1,3}\.\d{4,6}",
                            "map link": r"-?\d{1,3}\.\d{4,6},-?\d{1,3}\.\d{4,6}"},
    "gps_dms": {"DMS": r"\d{1,3}° ?[0-5]?\d' ?[0-5]?\d\.\d\" ?[NS],? \d{1,3}° ?[0-5]?\d' ?[0-5]?\d\.\d\" ?[EW]",
                "decimal minutes": r"\d{1,3}°[0-5]\d\.\d{3}'[NS],? \d{1,3}°[0-5]\d\.\d{3}'[EW]",
                "EXIF": r"\d{1,3} deg [0-5]?\d' [0-5]?\d\.\d{2}\" [NS], \d{1,3} deg [0-5]?\d' [0-5]?\d\.\d{2}\" [EW]"},
    "geo_short_code": {"plus code": r"[23456789CFGHJMPQRVWX]{8}\+[23456789CFGHJMPQRVWX]{2}", "geohash": r"[0-9b-hjkmnp-z]{9}",
                       "UK grid": r"[A-Z]{2} ?(\d{3} ?\d{3}|\d{4} ?\d{4}|\d{5} ?\d{5})", "cell id": r"\d{3}-\d{2,3}-\d{1,5}-\d{1,9}"},
    "date_of_birth_numeric": {"ISO": r"\d{4}-\d{2}-\d{2}", "two-digit": r"\d{1,2}([./-])\d{1,2}\1\d{2}", "dotted": r"\d{2}\.\d{2}\.\d{4}",
                              "": r"\d{1,2}([./-])\d{1,2}\1\d{4}"},
    "date_of_birth_compact": {"HL7": r"(19|20)\d{6}", "airline": r"\d{2}[A-Z]{3}\d{2}", "MRZ": r"\d{6}", "GEDCOM": r"\d{1,2} [A-Z]{3} \d{4}"},
    "datetime_timestamp": {"ISO": r"20\d{2}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d{3})?(Z|[+-]\d{2}:\d{2})?", "log style": r"\d{2}/[A-Z][a-z]{2}/20\d{2}:\d{2}:\d{2}:\d{2} [+-]\d{4}",
                           "syslog": r"[A-Z][a-z]{2} [ \d]\d \d{2}:\d{2}:\d{2}"},
    "email_address_personal": {"": r"[A-Za-z0-9._+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+", "with display name": r"[^<>]+ <[A-Za-z0-9._+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+>",
                               "written in words": r"[A-Za-z0-9._+-]+ (at|arobase|arroba|chiocciola) [a-z0-9-]+( (dot|point|punto|Punkt|ponto) [a-z0-9-]+)+"},
    "email_address_work": {"": r"[A-Za-z0-9._-]+@[a-z0-9-]+(\.[a-z0-9-]+)+",
                           "written in words": r"[A-Za-z0-9._-]+ (at|arobase|arroba|chiocciola) [a-z0-9-]+( (dot|point|punto|Punkt|ponto) [a-z0-9-]+)+"},
    "email_role_mailbox": {"": r"[a-z-]+@[a-z0-9-]+(\.[a-z0-9-]+)+"},
    "phone_in_uri_or_app_id": {"tel": r"\+\d{10,13}", "SIP": r"\+\d{10,13}", "": r"\d{10,13}"},
    "phone_other_country": {"NL": r"(\+|00)31 ?6.*", "PL": r"(\+|00)48.*", "MA": r"(\+|00)212.*", "IN": r"\+91.*", "TR": r"(\+|00)90.*"},
    # ---- tech ----
    # The value is the address alone: the port, the prefix length, the zone and the brackets stand in the carrier.
    "ipv4_public": {"": r"\d{1,3}(\.\d{1,3}){3}"},
    "ipv4_private": {"10/8": r"10(\.\d{1,3}){3}", "192.168": r"192\.168(\.\d{1,3}){2}", "CIDR": r"\d{1,3}(\.\d{1,3}){3}", "CGNAT": r"100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])(\.\d{1,3}){2}"},
    "ipv6_address": {"full": r"(?i)[0-9a-f]{1,4}(:[0-9a-f]{1,4}){7}", "compressed": r"(?i)2001:db8(:[0-9a-f]{1,4}){0,2}::[0-9a-f]{1,4}(:[0-9a-f]{1,4})?",
                     "with port": r"(?i)[0-9a-f:]+", "link-local": r"fe80::[0-9a-f:]+"},
    "mac_address": {"colons": r"(?i)[0-9a-f]{2}(:[0-9a-f]{2}){5}", "hyphens": r"(?i)[0-9a-f]{2}(-[0-9a-f]{2}){5}", "Cisco": rf"{HEX}{{4}}\.{HEX}{{4}}\.{HEX}{{4}}",
                    "randomised": r"(?i)[0-9a-f]{2}(:[0-9a-f]{2}){5}"},
    "imei": {"15 digits": r"\d{15}", "grouped": r"\d{2}([- ])\d{6}\1\d{6}\1\d", "IMEISV": r"\d{16}", "MEID": r"[A-F][0-9A-F]{13}"},
    "imsi": {country: rf"{mobile_code}\d{{12}}" for country, (mobile_code, _) in MOBILE_CODES.items()},  # one format per country: 'FR (MCC 208)'
    "iccid": {country: rf"(?=(\d ?){{{20 if country == 'DE' else 19}}}$){' ?'.join(f'89{calling_code}')}[\d ]+" for country, (_, calling_code) in MOBILE_CODES.items()},
    "advertising_id": {"Android": rf"{HEX}{{8}}-{HEX}{{4}}-4{HEX}{{3}}-[89ab]{HEX}{{3}}-{HEX}{{12}}", "Apple": r"[0-9A-F]{8}-[0-9A-F]{4}-4[0-9A-F]{3}-[89AB][0-9A-F]{3}-[0-9A-F]{12}"},
    "browser_fingerprint": {"visitor": r"[A-Za-z0-9]{20}", "32 hex": rf"{HEX}{{32}}"},
    "generic_api_key": {"32 hex": rf"{HEX}{{32}}", "40": r"[A-Za-z0-9]{40}"},
    "aws_access_key": {"key id": r"(AKIA|ASIA)[A-Z2-7]{16}", "secret": r"[A-Za-z0-9/+]{40}"},
    "cloud_provider_key": {"Google": rf"AIza{B64URL}{{35}}", "Azure storage": r"[A-Za-z0-9+/]{86}==", "Azure AD": r"[A-Za-z0-9]{3}\dQ~[A-Za-z0-9_~.-]{31,34}",
                           "DigitalOcean": rf"dop_v1_{HEX}{{64}}"},
    "source_forge_token": {"GitHub classic": r"ghp_[A-Za-z0-9]{36}", "GitHub fine": r"github_pat_[A-Za-z0-9_]{82}", "GitLab": rf"glpat-{B64URL}{{20}}",
                           "Atlassian": r"ATATT3[A-Za-z0-9_=-]{186}"},
    "package_or_ci_token": {"npm": r"npm_[A-Za-z0-9]{36}", "PyPI": rf"pypi-AgEIcHlwaS5vcmc{B64URL}{{70,}}", "Docker": rf"dckr_pat_{B64URL}{{27}}",
                            "Vault": rf"hvs\.{B64URL}{{90,120}}", "in .npmrc": r"npm_[A-Za-z0-9]{36}"},
    "messaging_bot_token": {"Slack": r"xoxb-\d+-\d+-[A-Za-z0-9]{24}", "Telegram": rf"\d{{8,10}}:{B64URL}{{35}}", "Discord": rf"[MNO]{B64URL}+\.{B64URL}+\.{B64URL}+"},
    "payment_provider_key": {"Stripe secret": r"sk_live_([A-Za-z0-9]{24}|[A-Za-z0-9]{99})", "Stripe test": r"sk_test_([A-Za-z0-9]{24}|[A-Za-z0-9]{99})",
                             "Stripe webhook": r"whsec_[A-Za-z0-9]{32,}", "Shopify": rf"shpat_{HEX}{{32}}", "Square": rf"sq0atp-{B64URL}{{22}}"},
    "ai_provider_key": {"OpenAI": rf"sk-proj-({B64URL}{{58}}|{B64URL}{{74}})T3BlbkFJ({B64URL}{{58}}|{B64URL}{{74}})", "Anthropic": rf"sk-ant-api03-{B64URL}{{93}}AA",
                        "Hugging": r"hf_[A-Za-z]{34}", "Groq": r"gsk_[A-Za-z0-9]{52}"},
    "saas_or_monitoring_token": {"SendGrid": rf"SG\.{B64URL}{{22}}\.{B64URL}{{43}}", "Twilio": rf"SK{HEX}{{32}}", "Sentry": rf"sntryu_{HEX}{{64}}",
                                 "Notion": r"ntn_\d{11}[A-Za-z0-9]{35}", "Datadog": rf"{HEX}{{32}}"},
    "webhook_url": {"Slack": r"https://hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]{24}", "Discord": rf"https://discord\.com/api/webhooks/\d{{18,19}}/{B64URL}{{68}}",
                    "Teams": rf"https://[a-z0-9-]+\.webhook\.office\.com/webhookb2/[0-9a-f-]{{36}}@[0-9a-f-]{{36}}/IncomingWebhook/{HEX}{{32}}/[0-9a-f-]{{36}}"},
    "software_licence_key": {"5 groups": r"[A-Z0-9]{5}(-[A-Z0-9]{5}){4}", "4 groups": r"[A-Z0-9]{4}(-[A-Z0-9]{4}){3}"},
    "vpn_or_tunnel_key": {"WireGuard": r"[A-Za-z0-9+/]{43}=", "age": r"AGE-SECRET-KEY-1[02-9AC-HJ-NP-Z]{58}"},
    "prepaid_voucher_pin": {"16 digits": r"\d{4}([ -])\d{4}\1\d{4}\1\d{4}", "gift": r"[A-Z0-9]{4}(-[A-Z0-9]{4,6}){2,3}"},
    "pin_numeric": {"4 digits": r"\d{4}", "6 digits": r"\d{6}", "QC": r"\d{4}"},
    "one_time_code": {"6 digits": r"\d{6}", "spaced": r"\d{3} \d{3}|\d{4} \d{4}", "with prefix": r"[A-Z]{1,2}-\d{4,8}", "German": r"\d{6}"},
    "physical_access_code": {"digits": r"\d{4,6}", "French": r"[\dAB]{5}", "with hash": r"[#*]?\d{4}#?", "lock": r"\d{2}-\d{2}-\d{2}"},
    "tax_id_other_country": {"digits": r"[1-9]\d{9,11}", "letters and digits": r"(?=.*[A-Z])(?=.*\d)[A-Z0-9]{10,12}"},
    "social_security_number_other_country": {"digits": r"[1-9]\d{9,11}", "letters and digits": r"(?=.*[A-Z])(?=.*\d)[A-Z0-9]{10,12}"},
    "residence_permit_other_country": {"2 letters": r"[A-Z]{2}\d{7}", "9 letters": r"(?=.*[A-Z])(?=.*\d)[A-Z0-9]{9}"},
    "driving_licence_es": {"": r"\d{8}[A-Z]"}, "driving_licence_co": {"with dots": r"\d{2}\.\d{3}\.\d{3}|1\.\d{3}\.\d{3}\.\d{3}", "plain": r"\d{8}|1\d{9}"},
    "cl_rut": {"with dots": r"\d{1,2}\.\d{3}\.\d{3}-[\dK]", "plain": r"\d{7,8}-[\dK]"}, "pe_dni": {"": r"[0-7]\d{7}"},
    "ec_cedula": {"10 digits": r"(0[1-9]|1\d|2[0-4])[0-5]\d{7}", "with a hyphen": r"(0[1-9]|1\d|2[0-4])[0-5]\d{6}-\d"},
    "uy_ci": {"with dots": r"[1-6]\.\d{3}\.\d{3}-\d", "plain": r"[1-6]\d{7}"},
    "ve_ci": {"V and the number": r"V-\d{1,2}\.\d{3}\.\d{3}", "V and the plain": r"V\d{7,8}"}, "py_ci": {"with dots": r"(\d\.)?\d{3}\.\d{3}", "plain": r"\d{6,7}"},
    "nl_bsn": {"": r"[1-9]\d{8}"}, "pl_pesel": {"": r"\d{11}"}, "in_aadhaar": {"12 digits": r"[2-9]\d{3} \d{4} \d{4}", "plain": r"[2-9]\d{11}"},
    "us_state_id_card_number": {"Texas": r"[0-3]\d{7}", "New York": r"\d{3} \d{3} \d{3}|\d{9}"},
    "tachograph_driver_card_number": {"": r"[A-Z]{1,2}\d{12,13}[0-3]{2}"},
    "access_code_long": {"9 digits": r"[1-9]\d{8}", "9 digits with spaces": r"[1-9]\d{2} \d{3} \d{3}", "9 digits with hyphens": r"[1-9]\d{2}-\d{3}-\d{3}",
                         "9 digits with dots": r"[1-9]\d{2}\.\d{3}\.\d{3}", "8 digits": r"[1-9]\d{7}", "10 digits": r"[1-9]\d{9}", "12 digits": r"[1-9]\d{11}"},
    "device_pairing_or_setup_code": {"Bluetooth": r"\d{6}", "device login": r"[B-DF-HJ-NP-TV-XZ]{4}-[B-DF-HJ-NP-TV-XZ]{4}"},
    "eprescription_access_code": {"DE E-Rezept": rf"{HEX}{{64}}", "IT PIN-NRBE": r"\d{4}"},
    "basic_auth_encoded": {"": r"[A-Za-z0-9+/]+={0,2}"},
    "oauth_client_secret": {"40 hex": rf"{HEX}{{40}}", "letters": r"[A-Za-z0-9]{32,48}"},
    "identity_provider_token": {"Okta": rf"00{B64URL}{{40}}"},
    "secret_manager_token": {"Vault batch": rf"hvb\.{B64URL}{{138,300}}", "Vault legacy": r"s\.[A-Za-z0-9]{24}", "Doppler": r"dp\.pt\.[A-Za-z0-9]{43}",
                             "1Password": r"ops_eyJ[A-Za-z0-9+/]{250,}"},
    # in an otpauth URI the value runs from the login piece to the secret piece; in a field or a cell it is the secret alone
    "totp_seed_or_otpauth_uri": {"otpauth": r"([^?\s]+\?secret=)?[A-Z2-7]{16,32}", "setup key": r"[a-z2-7]{4}( [a-z2-7]{4}){3,7}", "Base32": r"[A-Z2-7]{16,32}"},
    "master_or_unseal_key": {"Vault": r"[A-Za-z0-9+/]{43}[A-Za-z0-9+/=]", "Rails": rf"{HEX}{{32}}"},
    "pem_private_key_escaped_one_line": {"": r"-{5}BEGIN (RSA |EC )?PRIVATE KEY-{5}(\\n[A-Za-z0-9+/=]+)+\\n-{5}END (RSA |EC )?PRIVATE KEY-{5}"},
    "one_line_private_key_other_format": {"age": r"AGE-SECRET-KEY-1[02-9AC-HJ-NP-Z]{58}"},
    "medical_device_serial_or_udi": {"GS1 UDI with a serial": r"\(01\)\d{14}\(17\)\d{6}\(10\)[A-Z]{1,2}\d{4,6}\(21\)[A-Z0-9]{6,10}",
                                     "GS1 UDI with production": r"\(01\)\d{14}\(11\)\d{6}\(21\)[A-Z0-9]{6,10}"},
    "lab_or_billing_code": {"LOINC": r"\d{3,5}-\d", "ATC": r"[ABCDGHJLMNPRSV]\d{2}[A-Z]{2}\d{2}", "US MS-DRG": r"\d{3}", "DE G-DRG": r"[A-Z]\d{2}[A-IZ]",
                            "FR GHM": r"\d{2}[CKMZ]\d{2}[1-4A-DJTZ]", "DE EBM": r"\d{5}", "CH TARMED": r"\d{2}\.\d{4}", "GB HRG": r"[A-Z]{2}\d{2}[A-Z]",
                            "IE, AU Australian Refined DRG": r"[A-Z]\d{2}[ABCDZ]", "IT DRG": r"[0-5]\d{2}", "ES APR-GRD": r"[1-9]\d{1,2}", "BE INAMI": r"[1-9]\d{5}"},
    "blood_type": {"with a sign": r"(A|B|AB|O|0)[+-]", "in words": r"(A|B|AB|O|0) [a-zé]{3,8}", "with Rh": r"(A|B|AB|O|0) Rh[-+ ]?[a-z.]{0,7}"},
    "genotype_or_rsid": {"rsID with the two": r"rs[1-9]\d{2,8} [ACGT]/[ACGT]", "rsID with the genotype": r"rs[1-9]\d{2,8}\([ACGT];[ACGT]\)",
                         "APOE": r"APOE ([εeE])[234]/\1[234]"},
    "pharmacogenetic_or_hla_type": {"star": r"[A-Z0-9]+ \*\d+[A-Z]?/\*\d+[A-Z]?", "HLA": r"HLA-[A-Z0-9]+\*\d{2}:\d{2}"},
    "raw_sequence_or_variant_file_line": {"": r"(chr)?(\d{1,2}|X)\t\d+\t(rs\d+|\.)\t[ACGT]\t[ACGT]{1,2}\t\d+\tPASS\tDP=\d+\tGT:DP\t[01][/|]1:\d+"},
    "biometric_enrolment_or_file_number": {"fingerprint": r"20\d\d/\d{6}|AF-20\d\d-0\d{5}|[1-9]\d{8}|[A-Z]{2}[1-9]\d{7}", "voiceprint": r"VE-\d{8}|VE\d\d-[1-9]\d{5}|VP[1-9]\d{8}",
                                           "iris": r"(IR|PV)-\d{7}|BE\d\d-[1-9]\d{5}"},
    "biometric_template_encoded_short": {"base64 of 24": r"[A-Za-z0-9+/]{24}|[A-Za-z0-9+/]{32}|[A-Za-z0-9+/]{40}|[A-Za-z0-9+/]{43}=|[A-Za-z0-9+/]{44}",
                                         "base64 of 56": r"[A-Za-z0-9+/]{56}|[A-Za-z0-9+/]{60}|[A-Za-z0-9+/]{62}==|[A-Za-z0-9+/]{64}", "hex": rf"{HEX}{{32}}|{HEX}{{40}}|{HEX}{{48}}"},
    "rail_or_bus_ticket_number": {"rail": r"[1-9]\d{8,11}", "bus": r"[1-9]\d{9}", "ticket code": r"[A-HJKMNP-Z2-9]{8}"},
    "account_or_user_id_uuid": {"UUID": rf"{HEX}{{8}}-{HEX}{{4}}-4{HEX}{{3}}-[89ab]{HEX}{{3}}-{HEX}{{12}}", "hash-like": rf"{HEX}{{24}}|{HEX}{{32}}"},
    "loan_or_credit_account_number": {"8 to 12": r"\d{8,12}", "digits with": r"[1-9]\d{5,6}-\d{3,4}|[1-9]\d\d/\d{7}|[1-9]\d{3}-\d{6}"},
    "eticket_number": {"": r"\d{3}[- ]?\d{10}"},
    "travel_booking_reference": {"rail": r"[A-Z]{6}", "hotel": r"[1-9]\d{9}", "rental": r"RES-\d{7,8}"},
    "healthcare_visit_number": {"digits": r"[1-9]\d{7,9}", "year and serial": r"20\d\d-\d{7}|\d\d-[1-9]\d{6}"},
    "order_accession_specimen_or_report_number": {"accession": r"[LH]\d\d-0\d{6}|\d\d-LAB-00\d{5}", "specimen": r"S\d\d-[1-9]\d{3,4}", "order": r"[1-9]\d{7,8}",
                                                  "report": r"R-20\d\d-\d{6}"},
    "prescription_number": {"": r"[1-9]\d{6,8}"},
    "imaging_study_identifier": {"accession": r"\d\d-(CT|MR|US|XR|NM)-0\d{6}", "DICOM": r"2\.25\.[1-9]\d{38}"},
    "patient_billing_account_number": {"digits": r"[1-9]\d{7,11}", "letter": r"[HVAP][1-9]\d{8}"},
    "health_authorisation_or_referral_number": {"prior": r"PA-0\d{7}|AUTH[1-9]\d{7}|[1-9]\d{8}", "referral": r"RFL-[1-9]\d{5}|REF[1-9]\d{6}|[1-9]\d{7}"},
    "vaccination_certificate_identifier": {"": r"URN:UVCI:01:(GB|IE|FR|BE|CH|ES|AT|IT|PT):([A-Z0-9]{3,4}/)?[A-Z0-9]{11,20}(#[A-Z0-9])?|"
                                               r"URN:UVCI:01DE/([A-Z0-9]{8}/)?[A-Z0-9]{22}#[A-Z0-9]"},  # Germany: no colons around the state
    "fhir_patient_reference_id": {"UUID": rf"{HEX}{{8}}-{HEX}{{4}}-4{HEX}{{3}}-[89ab]{HEX}{{3}}-{HEX}{{12}}", "opaque": r"[a-z][a-z0-9]{11,23}"},
    "health_id_other_country": {"digits": r"[1-9]\d{8,11}", "letters and digits": r"(?=.*[A-Z])(?=.*\d)[A-Z0-9]{9,12}"},
    "ar_obra_social_affiliate_number": {"": r"[1-9]\d{11}0\d"},
    "donor_or_transplant_registry_number": {"digits": r"[1-9]\d{5,8}", "letters": r"[A-Z]{2}-?[1-9]\d{5,6}"},
    "disability_card_number": {"digits": r"[1-9]\d{7,9}", "letters": r"[A-Z]{1,2}[1-9]\d{7,8}"},
    "visa_number": {"Schengen": r"\d{9}", "US Known": r"(10|1[3-7]|50|70|80|95|98|99)\d{7}", "US TSA": r"(TT|TE|AC)[A-Z0-9]{7,8}"},
    # a citation: the words of its language, then the date, the parties, the case number, the ECLI code and the paragraph
    "case_citation": {
        "EU court (GB": r"judgment of \d{1,2} [A-Z][a-z]+ (19|20)\d\d, .+, ([CT][-‑])?[1-9]\d{0,2}/\d\d, (ECLI:)?EU:[CT]:(19|20)\d\d:\d{1,3}, paragraph \d{1,3}",
        "EU court (FR": r"arrêt du (1er|\d{1,2}) [a-zéû]+ (19|20)\d\d, .+ \(([CT][-‑])?[1-9]\d{0,2}/\d\d, (ECLI:)?EU:[CT]:(19|20)\d\d:\d{1,3}, point \d{1,3}\)",
        "EU court (DE": r"Urteil vom \d{1,2}\. [A-Z][a-zä]+ (19|20)\d\d, .+ \(([CT][-‑])?[1-9]\d{0,2}/\d\d, (ECLI:)?EU:[CT]:(19|20)\d\d:\d{1,3}, Rn\. \d{1,3}\)",
        "EU court (ES": r"sentencia de \d{1,2} de [a-z]+ de (19|20)\d\d, .+ \(([CT][-‑])?[1-9]\d{0,2}/\d\d, (ECLI:)?EU:[CT]:(19|20)\d\d:\d{1,3}, apartado \d{1,3}\)",
        # (fix round of wave 3: Italian elides the article in front of 8 and 11, as the opinions of the Court do)
        "EU court (IT": r"sentenza (del (1º|\d{1,2})|dell’(8|11)) [a-z]+ (19|20)\d\d, .+, ([CT][-‑])?[1-9]\d{0,2}/\d\d, EU:[CT]:(19|20)\d\d:\d{1,3}, punto \d{1,3}",
        # (fix round of sampler-2: the sign for "number" has three written forms, registry_finance.NUMBER_SIGNS)
        "EU court (PT": r"Acórdão de \d{1,2} de [a-zç]+ de (19|20)\d\d, .+ \(([CT][-‑])?[1-9]\d{0,2}/\d\d, (ECLI:)?EU:[CT]:(19|20)\d\d:\d{1,3}, n\.[°oº] \d{1,3}\)",
        "DE Federal": r"BGH, Urteil vom \d{1,2}\. [A-Z][a-zä]+ 20\d\d – [IVX]+ ZR \d{1,3}/\d\d, ECLI:DE:BGH:20\d\d:\d{6}U[IVX]+ZR\d{1,3}\.\d\d\.0, Rn\. \d{1,2}",
        "FR Cour": r"Cass\. (1re civ|2e civ|3e civ|com|soc|crim)\., (1er|\d{1,2}) [a-zéû]+ 20\d\d, pourvoi n° \d\d-\d\d\.\d{3}, ECLI:FR:CCASS:20\d\d:(C[123O]|SO|CR)\d{5}",
        "ES Tribunal": r"STS de \d{1,2} de [a-z]+ de 20\d\d, recurso n\.º [1-9]\d{0,3}/20\d\d, ECLI:ES:TS:20\d\d:[1-9]\d{0,3}",
        "PT Supremo": r"acórdão do STJ de \d{1,2} de [a-zç]+ de 20\d\d, processo n\.º ([1-9]\d{0,3})/(\d\d\.\d[A-Z0-9]{5}\.[A-Z]1\.S1), ECLI:PT:STJ:20\d\d:\1\.\2",
    },
}

# Phone numbers: FICTION[country] matches a number of a range that is reserved for fiction. The share must be a minority.
FICTION = {"US": r"555[ .)-]*01\d{2}", "CA": r"555[ .)-]*01\d{2}", "QC": r"555[ .)-]*01\d{2}", "GB": r"7700 ?900|7946 ?0|496 ?0|1632 ?960"}


# Entity types whose value may stand in lower case: the check functions take the capital form.
CASE_FREE = {"es_dni", "es_nie", "it_codice_fiscale", "gb_nino"} | {entity_id for entity_id in IDS if entity_id.startswith(("bank_account_", "iban_"))}
# Verified formats that no maker builds for a value outside a sheet (the draws of this file). The form of payment of a reservation is
# made on the sheet of a reservation dump alone (item 5 of the final step; tests/test_makers_registry_finance.py checks its values).
NEVER_MADE: dict[str, set[str]] = {"payment_card_number": {"form of payment of a reservation"}}
# The least number of different values in 1,000 draws for one country. Types with a small closed set of values are pinned.
DIFFERENT_VALUES = 50
SMALL_SETS = {"religion_admin_code": 3, "grade_or_mark": 16, "age_of_infant": 20, "blood_type": 16}  # the Austrian residence register has three confessions


def broken_rules(entity_id: str, made: Made) -> list[str]:
    """The rules that hold for every maker of the registry."""
    value, found = made.value, []
    if value in SAMPLE_VALUES:
        found.append("a value that is never labelled")
    if "".join(char for char in value.upper() if char.isalnum()) in SAMPLE_NUMBERS:
        found.append("a sample value of public documentation, without its separators")
    if made.text.count(value) != 1 or made.text[made.start:made.end] != value:
        found.append("the text does not hold the value exactly once")
    return found


def problems(entity_id: str, context: Context, made: Made) -> list[str]:
    """What is wrong with one draw of a checked module, by the rules of this file (an empty list for a good draw)."""
    value, form, found = made.value, made.format, broken_rules(entity_id, made)
    if form not in descriptions(entity_id, context.country) and not (form == context.lang and context.lang in LANGUAGE_CODE_FORMATS.get(entity_id, ())):
        found.append(f"the format {form!r} is not a format of the taxonomy for {context.country}")
    shapes = SHAPES.get(entity_id)
    if shapes:
        keys = [key for key in shapes if key and form.startswith(key)] or [key for key in shapes if not key]
        if not keys:
            found.append(f"no expression for the format {form!r}")
        elif not re.fullmatch(shapes[max(keys, key=len)], value):
            found.append(f"shape of the format {form!r}")
    if entity_id in CHECKS:
        subject = value.replace("\n", " / ") if entity_id.startswith("mrz") else value.upper() if entity_id in CASE_FREE else value
        if CHECKS[entity_id](form, subject) is False:
            found.append("check rule of tests/test_taxonomy.py")
    if entity_id in RULES and not RULES[entity_id](value, form, context):
        found.append("check rule or person agreement of this file")
    return found


def is_field_form(made: Made) -> bool:
    """True for a carrier of the form 'label: value' or 'label=value'."""
    return re.fullmatch(r"[^:=]{1,60} ?[:=] ?", made.text[:made.start]) is not None and made.end == len(made.text)


# ---------- the tests ----------

def test_the_registry_is_complete():
    assert sorted(makers.MAKERS) == sorted(IDS)
    assert len(SHAPES) >= 60 and Counter(module_of(entity_id) for entity_id in CHECKED) == CHECKED_PER_MODULE
    assert not set(SHAPES) - set(CHECKED) and not set(RULES) - set(CHECKED) and not set(NOT_SERVED) - set(CHECKED)


@pytest.mark.parametrize("entity_id", CHECKED)
def test_coverage_of_every_country_on_field_and_prose_layouts(entity_id):
    """A pair that the taxonomy offers a format to is served on every layout. A country without a verified format,
    and a pinned gap, raise ValueError: never a made-up format."""
    rng = random.Random(f"layouts {entity_id}")
    for country in countries_of(entity_id):
        for layout in taxonomy.LAYOUTS:
            for _ in range(2):
                context = a_context(rng, entity_id, country, layout)
                if (entity_id, country) in SERVED:
                    try:
                        made = makers.make(entity_id, rng, context)
                    except makers.Unfit:
                        assert (entity_id, country) in UNFIT_FOR_SOME, (country, layout)
                        continue
                    assert not broken_rules(entity_id, made), (country, layout, made)
                else:
                    with pytest.raises(ValueError):
                        makers.make(entity_id, rng, context)


@pytest.mark.parametrize("entity_id", CHECKED)
def test_1000_draws_follow_the_taxonomy(entity_id):
    wrong, formats = Counter(), set()
    for country in countries_of(entity_id):
        if (entity_id, country) not in SERVED:
            continue
        values = set()
        for context, made in draws(entity_id, country):
            formats.add(made.format)
            values.add(made.value)
            for problem in problems(entity_id, context, made):
                wrong[country, problem] += 1
                wrong.setdefault((country, problem, "first", made.text, str(context.person)), 1)
        if len(values) < SMALL_SETS.get(entity_id, DIFFERENT_VALUES):
            wrong[country, f"only {len(values)} different values"] += 1
    assert not wrong, dict(wrong)
    if entity_id in SHAPES:  # each verified format of the taxonomy is made for one country at least
        assert {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)} <= formats | NEVER_MADE.get(entity_id, set())


@pytest.mark.parametrize("entity_id", [entity_id for entity_id in IDS if entity_id not in CHECKED])
def test_1000_draws_of_the_pool_module(entity_id):
    """The pool module: every draw of a served country keeps the rules of the registry."""
    wrong = Counter()
    for country in countries_of(entity_id):
        try:
            for _, made in draws(entity_id, country):
                for problem in broken_rules(entity_id, made):
                    wrong[country, problem] += 1
        except ValueError as error:  # a country, a language or a person that the maker does not serve
            if "carrier" in str(error) or "white space" in str(error) or "must be its own text" in str(error):
                wrong[country, str(error)] += 1
    assert not wrong, dict(wrong)


@pytest.mark.parametrize("entity_id", [entity_id for entity_id in CHECKED if taxonomy.ENTITY[entity_id].match == "placed_occurrence"])
def test_placed_values_stand_in_a_field_form_on_field_layouts(entity_id):
    """On a field layout the carrier is 'label: value'; on a prose layout it is a phrase. A join link parameter is the same on both."""
    rng = random.Random(f"carriers {entity_id}")
    for country in countries_of(entity_id):
        if (entity_id, country) not in SERVED:
            continue
        for layout in (*FIELD_LAYOUTS, *PROSE_LAYOUTS):
            for _ in range(10):
                try:
                    made = makers.make(entity_id, rng, a_context(rng, entity_id, country, layout))
                except makers.Unfit:
                    assert (entity_id, country) in UNFIT_FOR_SOME, (country, layout)
                    continue
                assert made.text != made.value
                if not made.format.startswith("pwd parameter"):
                    assert is_field_form(made) == (layout in makers.FIELD_LAYOUTS or layout in makers.CELL_LAYOUTS), (country, layout, made.text)


@pytest.mark.parametrize("country", ["US", "CA", "QC", "GB"])
def test_fiction_phone_numbers_are_a_minority(country):
    entity_id = {"US": "phone_us", "GB": "phone_gb"}.get(country, "phone_ca")
    share = sum(re.search(FICTION[country], made.value) is not None for _, made in draws(entity_id, country)) / DRAWS
    assert 0.03 < share < 0.25


def test_same_seed_same_draws():
    for entity_id, country in SERVED[::40]:
        assert [made for _, made in draws(entity_id, country, 50)] == [made for _, made in draws(entity_id, country, 50)]


def test_numbers_of_one_person_agree():
    """Two makers called for the same person give numbers that hold each other."""
    rng = random.Random("one person")
    for _ in range(100):
        context = a_context(rng, "ar_dni", "AR")
        assert number(makers.make("ar_dni", rng, context).value) == number(makers.make("ar_cuil_cuit", rng, context).value)[2:10]
        context = a_context(rng, "co_nit_person", "CO")  # an adult: a child has a tarjeta de identidad and no NIT
        assert number(makers.make("co_cedula", rng, context).value) == number(makers.make("co_nit_person", rng, context).value)[:-1]
        context = a_context(rng, "mx_curp", "MX")
        assert makers.make("mx_curp", rng, context).value[:10] == alnum(makers.make("mx_rfc_person", rng, context).value)[:10]
        for country, passport in (("FR", "passport_fr"), ("IT", "passport_it"), ("BR", "passport_br")):
            context = a_context(rng, passport, country)
            assert makers.make("mrz_passport_td3", rng, context).value.split("\n")[1].startswith(makers.make(passport, rng, context).value)
