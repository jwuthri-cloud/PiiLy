"""Tests of the makers of the government-document classes (src/piily/synth/makers/government.py).

Every draw goes through makers.make(), on a prose layout, a field layout and a cell layout. The check-digit functions
come from tests/test_taxonomy.py where one exists; for the other check rules this file has its own functions, written
from the check_rule text of the taxonomy and first tried on the taxonomy example.
"""

import dataclasses
import datetime
import functools
import random
import re
import unicodedata
from collections import Counter

import pytest
from test_taxonomy import CHECKS, alnum, digits, mrz_digit, weighted

from piily.synth import makers, taxonomy
from piily.synth.makers import Context, Made, Person, Unfit, common, government, pooled, whole
from piily.synth.makers.common import age_in_years, field_labels, home
from piily.synth.train_sheets import load_pools

IDENTITY_NUMBERS = ("NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER")  # the numbers that a state gives to a person (one class in label space v1)
SCOPE = (*IDENTITY_NUMBERS, "PASSPORT_NUMBER", "HEALTH_ID", "DRIVING_LICENCE_NUMBER", "RESIDENCE_PERMIT", "PROFESSIONAL_LICENCE")
# Label space v2 moved the number of a civil-registry record from CASE_NUMBER to NATIONAL_ID; its maker stays in registry_finance.py.
OTHER_MODULE = ("civil_registry_record_number",)
IDS = [entity_type.id for entity_type in taxonomy.ENTITY_TYPES
       if entity_type.label_class in SCOPE and entity_type.source == "sheet" and taxonomy.status(entity_type.id) != "planned" and entity_type.id not in OTHER_MODULE]
LANGUAGE = {country: language for language, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
# (entity type, country) that a maker serves in some language. The field labels exist in the language of the country only.
SERVED = [(entity_id, country) for entity_id in IDS for country in taxonomy.COUNTRY_KEYS
          if any(makers.serves(entity_id, country, language) for language in taxonomy.LANGUAGE_WORDS)]
SCHENGEN_COUNTRIES = ("FR", "BE", "CH_FR", "CH_DE", "ES", "DE", "AT", "IT", "PT")  # the project countries whose visa has the uniform sticker
# Pairs of an all-country entity type that no maker serves, with the reason.
NOT_SERVED = {
    "bar_or_notary_number": set(taxonomy.COUNTRY_KEYS) - {"US", "GB", "FR"},  # the taxonomy has a format for three countries only
    "visa_number": set(taxonomy.COUNTRY_KEYS) - {"US", *SCHENGEN_COUNTRIES},  # only the two US traveler numbers and the Schengen sticker are verified
    "mrz_passport_td3": {"CA", "QC", "BE", "CO"},  # the passport number of the country is planned
    # no identity card, a planned card number, or a number of 12 characters that needs the long-number layout (PT, BE)
    "mrz_id_card_td1": {"GB", "IE", "AU", "CA", "QC", "BE", "CO", "PT", "BR"},
    "mrz_td2_or_visa": {"US"},  # a visa of the United States has a zone of 2 x 44 characters, and no card of the country has one of 2 x 36
}
# The makers of a card zone that raise Unfit for a person who holds another card (an older card, a NIF without DNI).
MAY_BE_UNFIT = {("mrz_id_card_td1", "FR"), ("mrz_id_card_td1", "IT"), ("mrz_id_card_td1", "AT"), ("mrz_id_card_td1", "ES")}
# A person in the United Kingdom holds one of the three health numbers, by the nation of the home; a Mexican voter card belongs to an adult.
MAY_BE_UNFIT |= {("gb_nhs_number", "GB"), ("gb_chi_number", "GB"), ("gb_hc_number", "GB"), ("mrz_id_card_td1", "MX")}
# The number of a Spanish licence is the DNI of its holder: a person with a NIF without DNI has none.
MAY_BE_UNFIT |= {("driving_licence_es", "ES")}
# A field label that names another number of a patient than the number of a visit: an accession, a specimen, an order, a prescription, an
# authorisation, a referral (the six languages; written from the label lists of before build round 5, not from the maker).
OTHER_PATIENT_NUMBER = re.compile(
    r"accession|eingang|accettazione|specimen|sample|prélèvement|échantillon|muestra|probe|campione|amostra|prescription|\brx\b|ordonnance|receta|rezept|"
    r"ricetta|prescrizione|receita|prescrição|authori[sz]ation|autorisation|autorización|genehmigung|autorizzazione|autorização|senha|referral|volante|"
    r"überweisung|impegnativa|credencial|guia|orden\b|order|requisi|pedido|dossier patient|abrechnung", re.IGNORECASE)
# Formats whose cue word is part of the format: outside field and cell layouts the text is "cue value".
OWN_CUES = {
    "br_conselho_registration": ("doctor", "lawyer", "nurse"), "it_albo_iscrizione": ("doctor",), "professional_licence_generic": ("CH/AT doctor",),
    "health_insurance_member_number": ("US group + member",),
}
# Entity type -> why more than half of its values of a country start with the same 3 characters. Each one is the real format.
FIXED_PREFIXES = {
    "ch_ahv": "756 is the country code of every AHV number", "au_ihi": "every IHI starts with 800360", "au_hpi_i": "every HPI-I starts with 800361",
    "ehic_card_number": "80 + the ISO number of the state", "ch_versichertenkarte": "80756: the EHIC number of Switzerland",
    "it_tessera_sanitaria": "80380: the EHIC number of Italy", "orcid_id": "ORCID gives out 0000-0001 to 0000-0003 and 0009-0000",
    "mrz_passport_td3": "P< + the state", "mrz_id_card_td1": "the document code + the state",
    "mrz_td2_or_visa": "V< + the state of the document, which issued the visa",
    "vaccination_certificate_identifier": "URN:UVCI:01 in front of the state of every certificate identifier",
}
# Entity types whose value stands inside a piece of syntax on a prose layout (a reference "Patient/<id>", a quoted field): the start of
# the carrier is the cue. On a field or cell layout the carrier is "label: value".
CARRIED_IN_SYNTAX = ("fhir_patient_reference_id",)
# The fewest values in 300 draws of a number that a small part of the persons holds: about 14 in 100 homes of the pool are in Scotland and 6 in
# 100 in Northern Ireland.
FEWEST = {("gb_chi_number", "GB"): 20, ("gb_hc_number", "GB"): 5}
LAYOUTS = ("prose", "form", "table")  # a prose layout, a field layout, a cell layout
POOLS = load_pools()
DRAWS = 300


def place(country: str, **fields) -> dict:
    """The first entry of the place pool of a country that has these fields."""
    return next(entry for entry in POOLS[country]["place"] if all(entry[key] == value for key, value in fields.items()))


def a_person(rng: random.Random, country: str, entity_id: str = "") -> Person:
    """A person born from 1935 to 2023; for an entity type with an age rule (government.MIN_AGES) one who has that age at every document date of this file."""
    pool = POOLS[country]
    sex = rng.choice("FM")
    family = rng.choice(pool["surname"])
    if country in ("ES", "MX", "CO") and rng.random() < 0.7:  # two surnames
        family += " " + rng.choice(pool["surname"])
    least = government.MIN_AGES.get(entity_id, 0)
    birth = datetime.date(1935, 1, 1) + datetime.timedelta(days=rng.randrange(32_500 - 366 * (least + 1) if least else 32_500))
    return Person(rng.choice(pool["given_female" if sex == "F" else "given_male"]), family, sex, birth, rng.choice(pool["place"]))


def a_context(rng: random.Random, country: str, layout: str = "prose", person: Person | None = None, values: dict | None = None, entity_id: str = "") -> Context:
    """A document from June 2024 on. entity_id: the person is old enough for this entity type."""
    today = datetime.date(2024, 6, 1) + datetime.timedelta(days=rng.randrange(900))
    return Context(LANGUAGE[country], country, layout, person or a_person(rng, country, entity_id), POOLS[country], today, values or {})


def with_person(country: str, given: str, family: str, sex: str, birth: datetime.date, birth_place: dict) -> Context:
    return a_context(random.Random(1), country, person=Person(given, family, sex, birth, birth_place))


@functools.cache
def draws(entity_id: str, country: str, layout: str = "prose", seed: int = 0) -> tuple[tuple[Context, Made], ...]:
    """The draws of one entity type for one country on one layout, each for a new person and document. A draw that is
    Unfit is left out; only the pairs of MAY_BE_UNFIT may have one."""
    rng = random.Random(f"{entity_id} {country} {layout} {seed}")
    made = []
    for _ in range(DRAWS):
        context = a_context(rng, country, layout, entity_id=entity_id)
        try:
            made.append((context, makers.make(entity_id, rng, context)))
        except Unfit:
            assert (entity_id, country) in MAY_BE_UNFIT, (entity_id, country)
    return tuple(made)


def values(entity_id: str, country: str) -> list[str]:
    return [made.value for _, made in draws(entity_id, country)]


def formats_of(entity_id: str, country: str) -> set[str]:
    return {taxonomy.description_of(form) for form in taxonomy.formats_for(entity_id, country, LANGUAGE[country])}


def zone(made: Made) -> str:
    """A machine-readable zone as the check functions of the taxonomy tests take it."""
    return made.value.replace("\n", " / ")


# ---------- check rules that tests/test_taxonomy.py does not hold, written from the check_rule of the taxonomy ----------

def digit_sums(value: list[int], weights: list[int]) -> int:
    return sum(sum(divmod(digit * weight, 10)) for digit, weight in zip(value, weights, strict=True))


def at_steuernummer(text: str) -> bool:
    value = digits(text)
    return len(value) == 9 and (10 - (sum(value[0:8:2]) + digit_sums(value[1:8:2], [2] * 4)) % 10) % 10 == value[8]


def at_svnr(text: str) -> bool:
    value = digits(text)
    return len(value) == 10 and weighted(value[:3] + value[4:], [3, 7, 9, 5, 8, 4, 2, 1, 6]) % 11 == value[3]


def de_rvnr(text: str) -> bool:
    value = alnum(text)
    numbers = digits(value[:8] + f"{ord(value[8]) - 64:02d}" + value[9:])
    return len(value) == 12 and digit_sums(numbers[:12], [2, 1, 2, 5, 7, 1, 2, 1, 2, 1, 2, 1]) % 10 == numbers[12]


def de_kvnr(text: str) -> bool:
    numbers = digits(f"{ord(text[0]) - 64:02d}" + text[1:])
    return len(text) == 10 and digit_sums(numbers[:10], [1, 2] * 5) % 10 == numbers[10]


def pt_cartao_cidadao(text: str) -> bool:
    value = [int(char, 36) for char in reversed(alnum(text))]
    doubled = [number * 2 - 9 if number * 2 > 9 else number * 2 for number in value[1::2]]
    return len(value) == 12 and (sum(value[0::2]) + sum(doubled)) % 10 == 0


def br_titulo(text: str) -> bool:
    value = digits(text)

    def digit(total: int) -> int:
        rest = total % 11
        return 0 if rest == 10 else 1 if rest == 0 and value[8:10] in ([0, 1], [0, 2]) else rest

    first = digit(weighted(value[:8], list(range(2, 10))))
    return len(value) == 12 and value[10:] == [first, digit(value[8] * 7 + value[9] * 8 + first * 9)]


def mx_rfc(text: str) -> bool:
    value = text.replace("-", "")
    total = sum("0123456789ABCDEFGHIJKLMN&OPQRSTUVWXYZ Ñ".index(char) * (13 - index) for index, char in enumerate(value[:12]))
    return len(value) == 13 and "0123456789A"[(11 - total % 11) % 11] == value[12]


def au_medicare(text: str) -> bool:
    value = digits(text)
    return len(value) in (10, 11) and 2 <= value[0] <= 6 and weighted(value[:8], [1, 3, 7, 9, 1, 3, 7, 9]) % 10 == value[8] and 0 not in value[9:]


def fr_numero_fiscal(text: str) -> bool:
    value = "".join(map(str, digits(text)))
    return len(value) == 13 and value[0] in "0123" and int(value[:10]) % 511 == int(value[10:])


def bc_phn(text: str) -> bool:
    value = digits(text)
    return len(value) == 10 and value[0] == 9 and 11 - sum(digit * weight % 11 for digit, weight in zip(value[1:9], [2, 4, 8, 5, 10, 9, 7, 3], strict=True)) % 11 == value[9]


def br_cnh(text: str) -> bool:
    value = digits(text)
    first, second = weighted(value[:9], list(range(9, 0, -1))) % 11, weighted(value[:9], list(range(1, 10))) % 11
    return len(value) == 11 and first < 10 and value[9:] == [first, 0 if second == 10 else second]  # the offset case (first = 10) is not made


def matches(pattern: str):
    return lambda text: re.fullmatch(pattern, text) is not None


SSN = r"(?!000|666|9)\d{3}([- ]?)(?!00)\d{2}\1(?!0000)\d{4}"
MBI_LETTER = "[AC-HJKMNP-RT-Y]"
NO_O = "[A-NP-Z]"
# entity type -> (start of the format description the rule is for, check function)
OWN_CHECKS = {
    "at_steuernummer": ("", at_steuernummer), "at_svnr": ("", at_svnr), "de_rvnr": ("", de_rvnr), "de_kvnr": ("", de_kvnr),
    "pt_cartao_cidadao_number": ("", pt_cartao_cidadao), "br_titulo_eleitor": ("", br_titulo), "mx_rfc_person": ("", mx_rfc),
    "au_medicare_number": ("", au_medicare), "fr_numero_fiscal": ("", fr_numero_fiscal), "ca_health_card_number": ("British Columbia", bc_phn),
    "driving_licence_br_cnh": ("", br_cnh),
    "us_ssn": ("", matches(SSN)),
    "gb_nino": ("", lambda text: matches(r"(?!BG|GB|KN|NK|NT|TN|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\d{6}[A-D]")(alnum(text))),
    "us_medicare_mbi": ("", lambda text: matches(rf"[1-9]{MBI_LETTER}({MBI_LETTER}|\d)\d{MBI_LETTER}({MBI_LETTER}|\d)\d{MBI_LETTER}{{2}}\d\d")(text.replace("-", ""))),
    "de_personalausweis_number": ("", matches(r"[LMNPRTVWXY][0-9CFGHJKLMNPRTVWXYZ]{8}\d?")),
    "passport_de": ("", matches(r"[CFGHJK][0-9CFGHJKLMNPRTVWXYZ]{8}\d?")),
    # the types that became ready after the first build: the shape that the format and the check_rule give
    "ch_identity_card_number": ("", matches(r"[A-HJ-NP-Z]\d[A-HJ-NP-Z]\d\d[A-HJ-NP-Z]\d\d")),
    "ehic_card_number": ("", matches(r"80(380|276|250|724|040|056|620|372|756|826)\d{15}")),
    "ch_versichertenkarte": ("", matches(r"80756\d{15}")), "it_tessera_sanitaria": ("", matches(r"80380\d{15}")),
    "us_medicare_hicn": ("", matches(rf"{SSN}(A|B|B1|C1|D|E1|J1|M|T|TA|W|W1)")),
    "au_dva_file_number": ("", lambda text: len(text) == 8 and matches(r"[NVQSWT][A-Z]{1,3}\d+")(text)),
    "passport_gb": ("", matches(r"\d{9}")),
    "driving_licence_it": ("", matches(r"U1[A-Z0-9]{7}[A-Z]")),
    "driving_licence_qc": ("", lambda text: matches(r"[A-Z]\d{12}")(text.replace("-", ""))),
    "driving_licence_ca": ("Ontario", lambda text: matches(r"[A-Z]\d{14}")(text.replace("-", ""))),
    "gb_brp_share_code": ("BRP", matches(r"[A-Z]{2}[0-9X]\d{6}")), "au_visa_grant_immicard": ("ImmiCard", matches(r"(AMS|EIS|PRE)\d{6}")),
    "ca_uci_permit_number": ("UCI", matches(r"\d{4}-?\d{4}|\d\d-?\d{4}-?\d{4}")), "br_rnm": ("", matches(r"[A-Z]\d{6}-?\d")),
    "at_aerztekammer_number": ("Vertragspartnernummer", matches(r"\d{6}")),
    "at_personalausweis_zmr": ("ZMR-Zahl", matches(r"\d{12}")),
    "gb_gmc_nmc": ("NMC", matches(r"\d\d[A-L]\d{4}[A-Z]")),
    "passport_other_country": ("NL", matches(rf"{NO_O}{{2}}({NO_O}|\d){{6}}\d")),
    "es_tarjeta_sanitaria": ("Catalan CIP", lambda text: matches(r"[A-Z]{4}[01]\d{9}")(text.replace(" ", ""))),
}
ITIN_GROUP = r"(5\d|6[0-5]|7\d|8[0-8]|9[0-2]|9[4-9])"
KTN = r"(10|1[3-7]|50|70|80|95|98|99)\d{7}|(TT|TE|AC)[A-Z0-9]{7,8}"


def example_of(entity_id: str, start: str) -> str:
    form = next(form for form in taxonomy.ENTITY[entity_id].formats if form.startswith(start))
    return taxonomy.spans_of(form)[0]


# ---------- every type, every country, three layouts ----------

def test_every_ready_type_of_the_six_classes_has_a_maker_of_this_module():
    assert len(IDS) == 148  # 121 before build round 5, the 16 types of ROUND_5 and the 11 types of HEALTH_ROUND_5
    assert {entity_id for entity_id in IDS if entity_id not in makers.MAKERS or makers.MAKERS[entity_id].__module__ != government.__name__} == set()


def test_a_type_is_served_in_the_language_of_the_country_and_the_gaps_are_the_known_ones():
    for entity_id, country in SERVED:
        assert [language for language in taxonomy.LANGUAGE_WORDS if makers.serves(entity_id, country, language)] == [LANGUAGE[country]]
    gaps = {}
    for entity_id in IDS:
        missing = {country for country in taxonomy.ENTITY[entity_id].countries or taxonomy.COUNTRY_KEYS if (entity_id, country) not in SERVED}
        if missing:
            gaps[entity_id] = missing
    # Since the label recheck of gate G3 every type of build round 5 has field labels, and the number of a visit has a label of a visit in
    # each of the 19 countries: the gaps are the listed ones (until then this test took the unlabelled types and countries as computed gaps).
    assert gaps == NOT_SERVED


def test_make_raises_where_a_type_is_not_served():
    rng = random.Random(0)
    for entity_id in IDS:
        for country in taxonomy.COUNTRY_KEYS:
            for language in taxonomy.LANGUAGE_WORDS:
                if not makers.serves(entity_id, country, language):
                    context = Context(language, country, "form", a_person(rng, country), POOLS[country], datetime.date(2025, 3, 1))
                    with pytest.raises(ValueError):
                        makers.make(entity_id, rng, context)


@pytest.mark.parametrize(("entity_id", "country"), SERVED)
def test_300_draws_on_three_layouts_follow_the_interface(entity_id, country):
    entity_type, formats = taxonomy.ENTITY[entity_id], formats_of(entity_id, country)
    labels = set(field_labels(entity_id, LANGUAGE[country], country))
    for layout in LAYOUTS:
        made = [one for _, one in draws(entity_id, country, layout)]
        assert len(made) >= FEWEST.get((entity_id, country), 60 if (entity_id, country) in MAY_BE_UNFIT else DRAWS)
        assert {one.format for one in made} <= formats
        for one in made:
            own_cue = one.format in OWN_CUES.get(entity_id, ())
            assert one.text[one.start:one.end] == one.value and one.text.count(one.value) == 1
            in_syntax = entity_id in CARRIED_IN_SYNTAX and layout == "prose"
            assert own_cue or in_syntax or not one.cue or one.cue in labels
            if layout != "prose" or entity_type.evidence == "cue":
                assert one.cue, (layout, one)
            if in_syntax:
                assert one.text == one.cue + one.text[one.start:], one  # the start of the carrier is the cue
            elif layout == "prose":
                assert not re.fullmatch(r"[a-z0-9_]+", one.cue), one  # a key of a data format is no cue word of a sentence
                carried = own_cue or len(one.value) < taxonomy.MIN_FREE_MATCH_LENGTH
                assert one.text.endswith(f"{one.cue} {one.value}") if carried else one.text == one.value
            elif len(one.value) < taxonomy.MIN_FREE_MATCH_LENGTH or entity_id in CARRIED_IN_SYNTAX:
                assert one.text == f"{one.cue}: {one.value}"
            else:
                assert one.text == one.value
            pieces = makers.pieces(entity_id, one)
            assert all(piece.label_class == entity_type.label_class and piece.entity_type == entity_id for piece in pieces)
            assert one.insert == entity_id.startswith("mrz_")
    assert len({one.value for _, one in draws(entity_id, country)}) >= FEWEST.get((entity_id, country), 30 if (entity_id, country) in MAY_BE_UNFIT else 50)


@pytest.mark.parametrize(("entity_id", "country"), [pair for pair in SERVED if pair[0] in CHECKS])
def test_the_check_function_of_the_taxonomy_tests_accepts_every_draw(entity_id, country):
    results = [CHECKS[entity_id](made.format, zone(made)) for layout in LAYOUTS for _, made in draws(entity_id, country, layout)]
    assert False not in results
    assert True in results


@pytest.mark.parametrize("entity_id", sorted(OWN_CHECKS))
def test_the_check_rules_of_this_file_accept_the_taxonomy_example_and_every_draw(entity_id):
    start, check = OWN_CHECKS[entity_id]
    assert check(example_of(entity_id, start).split(",")[0])  # the Medicare example ends with ", IRN 3"
    countries = [country for served_id, country in SERVED if served_id == entity_id]
    assert countries
    for country in countries:
        made = [one.value for _, one in draws(entity_id, country) if one.format.startswith(start)]
        assert made and not [value for value in made if not check(value)]


def test_numbers_with_a_rule_on_their_first_digits_follow_it():
    for _, made in draws("us_itin", "US"):
        group = "93" if made.format.startswith("ATIN") else ITIN_GROUP
        assert re.fullmatch(r"P\d{8}" if made.format.startswith("PTIN") else rf"9\d\d-{group}-\d{{4}}", made.value), made
    assert all(re.fullmatch(KTN, value) for value in values("visa_number", "US"))
    assert all(value[0] in "12" for value in values("pt_niss", "PT") + values("br_pis_nis", "BR"))


def test_every_verified_format_is_made():
    """A type whose kinds a label must name (government.NAMED_KINDS) lacks a format only where no written label of the country names the
    kind; tests/test_joint_health_ids.py asks a label for every kind in every country."""
    for entity_id, country in SERVED:
        made = {one.format for _, one in draws(entity_id, country)}
        unnamed = {name for name in formats_of(entity_id, country) if entity_id in government.NAMED_KINDS
                   and not government._labels(entity_id, country, LANGUAGE[country], next(kind for kind in government.NUMBER_LABELS[entity_id] if name.startswith(kind)))[1]}
        assert formats_of(entity_id, country) - made == unnamed, (entity_id, country)


def test_draws_are_the_same_for_the_same_seed():
    for entity_id, country in SERVED[::7]:
        first, again, other = (tuple(made for _, made in draws.__wrapped__(entity_id, country, "form", seed)) for seed in (5, 5, 6))
        assert first == again
        assert first != other


def test_no_sample_number_of_public_documentation_is_made():
    samples = {alnum(constant) for constant in taxonomy.NEVER_LABELLED_CONSTANTS}
    for entity_id, country in SERVED:
        assert not samples & {alnum(value) for value in values(entity_id, country)}, entity_id


def test_surface_forms_vary_inside_the_format():
    for entity_id, country in [("us_ssn", "US"), ("es_dni", "ES"), ("br_cpf", "BR"), ("fr_nir", "FR"), ("gb_nino", "GB"), ("ch_ahv", "CH_DE"),
                               ("ar_dni", "AR"), ("ca_sin", "QC"), ("de_steuer_id", "DE"), ("at_svnr", "AT"), ("gb_nhs_number", "GB"),
                               ("br_cns", "BR"), ("ca_uci_permit_number", "CA"), ("driving_licence_qc", "QC"), ("us_medicare_hicn", "US")]:
        made = values(entity_id, country)
        assert any(value.isalnum() for value in made) and any(not value.isalnum() for value in made), entity_id
    assert any(value.islower() for value in values("es_dni", "ES")) and any(value.isupper() for value in values("es_dni", "ES"))


def test_a_fixed_prefix_is_the_real_format():
    """The share of the most common first 3 characters, per type and country: above one half only where the real number has that start."""
    fixed = set()
    for entity_id, country in SERVED:
        starts = Counter(value[:3] for value in values(entity_id, country))
        if starts.most_common(1)[0][1] > len(values(entity_id, country)) / 2:
            fixed.add(entity_id)
    assert fixed == set(FIXED_PREFIXES)


# ---------- cues and carriers ----------

def test_a_cue_names_the_number_of_the_format():
    wrong = {  # (entity type, country, start of the format) -> words that name another number of the type
        ("us_itin", "US", "ITIN"): ("PTIN", "ATIN"), ("us_itin", "US", "PTIN"): ("ITIN", "Taxpayer"), ("es_dni", "ES", "8 digits"): ("soporte",),
        ("es_dni", "ES", "card support"): ("DNI", "NIF"), ("es_dni", "ES", "NIF without"): ("DNI", "soporte"),
        ("mx_ine_voter_card", "MX", "CIC"): ("Clave", "OCR"), ("at_personalausweis_zmr", "AT", "ZMR"): ("ausweis",),
        ("at_personalausweis_zmr", "AT", "Personalausweis"): ("ZMR", "Melderegister"), ("fr_rpps_adeli", "FR", "RPPS"): ("ADELI",),
        ("gb_gmc_nmc", "GB", "NMC"): ("GMC",), ("au_ahpra", "AU", "Ahpra"): ("rovider", "rescriber"), ("passport_us", "US", "passport card"): ("book",),
        ("healthcare_visit_number", "FR", ""): ("prélèvement", "ordonnance", "échantillon", "autorisation", "dossier"),
        ("healthcare_visit_number", "BR", ""): ("receita", "guia", "senha", "pedido", "amostra"),
        ("visa_number", "US", ""): ("Visa", "ESTA", "Application"), ("gb_brp_share_code", "GB", ""): ("hare", "Home Office"),
        ("visa_number", "FR", ""): ("demande", "autorisation"), ("visa_number", "DE", ""): ("Antrag", "ESTA", "ETIAS"),
        ("visa_number", "IT", ""): ("autorizzazione", "pratica", "ETIAS"), ("visa_number", "PT", ""): ("pedido", "autorização", "ETIAS", "ESTA"),
        ("ca_uci_permit_number", "QC", ""): ("CSQ", "carte"), ("it_carta_identita_number", "IT", "paper"): ("CIE", "elettronica"),
        ("bar_or_notary_number", "GB", ""): ("Bar", "Notary", "Law Society"), ("bar_or_notary_number", "FR", ""): ("arreau",),
        ("health_insurance_member_number", "ES", ""): ("Seguridad Social", "sanitaria", "CIP"), ("it_albo_iscrizione", "IT", "iscrizione"): ("Iscritto",),
        ("be_national_register_number", "BE", "YY"): ("BIS",), ("us_voter_registration_number", "US", "state"): ("VUID",),
        ("orcid_id", "DE", "16 characters"): ("Link",), ("br_titulo_eleitor", "BR", ""): ("Zona",), ("ar_dni", "AR", ""): ("Tipo",),
    }
    for (entity_id, country, start), words in wrong.items():
        cues = {made.cue for layout in LAYOUTS for _, made in draws(entity_id, country, layout) if made.format.startswith(start)}
        assert cues and not [cue for cue in cues if any(word in cue for word in words)], (entity_id, start, cues)


def test_a_short_value_stands_in_a_carrier_with_its_field_label():
    for layout, pattern in [("prose", r"(.+) (\d{4})"), ("form", r"(.+): (\d{4})"), ("table", r"(.+): (\d{4})")]:
        short = [made for _, made in draws("it_albo_iscrizione", "IT", layout) if len(made.value) < taxonomy.MIN_FREE_MATCH_LENGTH]
        assert len(short) > 30
        for made in short:
            cue, value = re.fullmatch(pattern, made.text).groups()
            assert (cue, value) == (made.cue, made.value) and cue in field_labels("it_albo_iscrizione", "it", "IT")
        assert len({made.cue for made in short}) >= 3


def test_a_format_with_its_own_cue_word_carries_it_outside_field_and_cell_layouts():
    councils = {made.format: made for _, made in draws("br_conselho_registration", "BR")}
    assert re.fullmatch(r"CRM/[A-Z]{2} \d{5,6}", councils["doctor"].text) and re.fullmatch(r"OAB/[A-Z]{2} [\d.]+", councils["lawyer"].text)
    assert re.fullmatch(r"COREN-[A-Z]{2} [\d.]+", councils["nurse"].text)
    for _, made in draws("br_conselho_registration", "BR", "form"):
        assert made.text == made.value and re.fullmatch(r"(CRM|OAB)/[A-Z]{2}|COREN-[A-Z]{2}", made.cue)
    assert {made.text[:4] for _, made in draws("professional_licence_generic", "CH_DE") if made.format == "CH/AT doctor"} == {"GLN "}
    groups = [made for _, made in draws("health_insurance_member_number", "US") if made.format == "US group + member"]
    assert groups and all(re.fullmatch(r"GRP \d{5} / MBR \d{8,10}", made.text) and made.cue == "MBR" and made.text.endswith(made.value) for made in groups)
    assert all(made.text == made.value for _, made in draws("health_insurance_member_number", "US", "table"))


# ---------- numbers that depend on the person ----------

MILANO, MEXICO_CITY = place("IT", city="Milano"), place("MX", region="CDMX")
GINEVRA = with_person("IT", "Ginevra", "Bellandi", "F", datetime.date(1987, 3, 14), MILANO)
CARMEN = with_person("MX", "María del Carmen", "Gómez Morales", "F", datetime.date(1985, 3, 12), MEXICO_CITY)


def make(entity_id: str, context: Context, seed: int = 0) -> str:
    return makers.make(entity_id, random.Random(seed), context).value


def test_codice_fiscale_is_built_from_the_person():
    plain = {make("it_codice_fiscale", GINEVRA, seed).upper() for seed in range(40)}
    assert "BLLGVR87C54F205M" in plain  # the taxonomy example: Ginevra Bellandi, woman, 14 March 1987, Milano
    assert all(value.startswith("BLLGVR") and value[8] == "C" for value in plain) and len(plain) > 1  # omocodia changes digits only
    man = with_person("IT", "Maria Grazia", "De Luca", "M", datetime.date(2001, 12, 3), place("IT", city="Roma"))
    assert make("it_codice_fiscale", man, 1).upper().startswith(("DLCMGR01T03H501", "DLCMGR01T03H50M"))


def test_mexican_numbers_are_built_from_the_person():
    curp = make("mx_curp", CARMEN)
    assert re.fullmatch(r"GOMC850312MDFMRR\d\d", curp)  # 'María del' is passed over; the taxonomy example has the same start
    assert make("mx_rfc_person", CARMEN).replace("-", "")[:10] == curp[:10]
    claves = {make("mx_ine_voter_card", CARMEN, seed) for seed in range(30)}
    assert any(re.fullmatch(r"GMMRCR85031209M\d{3}", value) for value in claves)
    one_surname = with_person("MX", "Íñigo", "De la O", "M", datetime.date(2004, 7, 9), place("MX", region="Jal."))
    assert re.fullmatch(r"OXXI040709HJCXXX[A-Z]\d", make("mx_curp", one_surname))
    forbidden = with_person("MX", "Oscar", "Pérez Díaz", "M", datetime.date(1990, 1, 2), MEXICO_CITY)
    assert make("mx_curp", forbidden).startswith("PXDO900102HDF")  # PEDO is not allowed: the second letter becomes X
    for context, made in draws("mx_nss", "MX"):
        assert made.value[4:6] == f"{context.person.birth:%y}" and len(made.value) == 11


def test_numbers_hold_the_birth_date_the_sex_and_the_name():
    for context, made in draws("fr_nir", "FR"):
        person, value = context.person, alnum(made.value)
        assert value[0] == ("1" if person.sex == "M" else "2") and value[1:5] == f"{person.birth:%y%m}"
        assert value[5:7] in (person.birth_place["postcode"][:2], "2A", "2B")
    for context, made in draws("be_national_register_number", "BE"):
        person, value = context.person, "".join(map(str, digits(made.value)))
        assert value[:2] + value[4:6] == f"{person.birth:%y%d}" and (int(value[2:4]) - person.birth.month) in (0, 20, 40)
        assert int(value[6:9]) % 2 == (person.sex == "M")
    for context, made in draws("at_svnr", "AT"):
        assert alnum(made.value)[4:] == f"{context.person.birth:%d%m%y}"
    for context, made in draws("de_rvnr", "DE"):
        person, value = context.person, alnum(made.value)
        assert value[2:8] == f"{person.birth:%d%m%y}" and (int(value[9:11]) >= 50) == (person.sex == "F")
    for context, made in draws("gb_chi_number", "GB"):
        person, value = context.person, alnum(made.value)
        assert value[:6] == f"{person.birth:%d%m%y}" and int(value[8]) % 2 == (person.sex == "M")
    def initial(context: Context) -> str:
        return unicodedata.normalize("NFKD", context.person.family.upper())[0]

    for context, made in draws("us_dea_number", "US"):
        assert made.value[1] == initial(context)
    for context, made in draws("driving_licence_ca", "CA"):
        assert made.value[0] == initial(context) and alnum(made.value)[9:] == f"{context.person.birth:%y%m%d}"
    for context, made in draws("driving_licence_qc", "QC"):
        assert made.value[0] == initial(context) and alnum(made.value)[5:11] == f"{context.person.birth:%d%m%y}"
    for context, made in draws("driving_licence_us", "US"):
        assert made.value[0] == initial(context) or not made.format.startswith(("Florida", "Illinois"))
    for context, made in draws("es_tarjeta_sanitaria", "ES"):
        if made.format.startswith("Catalan"):
            assert alnum(made.value)[4:11] == f"{0 if context.person.sex == 'M' else 1}{context.person.birth:%y%m%d}"


def test_corsica_and_the_overseas_departments_have_their_nir_codes():
    for postcode, year, start in [("20000", 1990, "2A"), ("20200", 1990, "2B"), ("20000", 1970, "20"), ("97200", 1990, "972")]:
        context = with_person("FR", "Lucie", "Martin", "F", datetime.date(year, 6, 2), place("FR", postcode=postcode))
        value = alnum(make("fr_nir", context))
        assert value[5:5 + len(start)] == start and len(value) == 15 and CHECKS["fr_nir"]("", value)


def test_names_with_accents_particles_and_umlauts():
    mueller = with_person("DE", "Jörg", "Müller", "M", datetime.date(1974, 8, 12), place("DE", city="Berlin"))
    assert alnum(make("de_rvnr", mueller))[8] == "M"
    assert make("mrz_passport_td3", mueller).split("\n")[0] == "P<D<<MUELLER<<JOERG".ljust(44, "<")
    obrien = with_person("GB", "Mary-Jane", "O'Brien", "F", datetime.date(1987, 3, 14), place("GB", city="London"))
    assert re.fullmatch(r"OBRIE853147MJ9[A-Z]{2}", make("driving_licence_gb", obrien).replace(" ", ""))
    morgan = with_person("GB", "Sarah", "Morgan", "M", datetime.date(1962, 11, 5), place("GB", city="London"))
    assert re.fullmatch(r"MORGA611052S99[A-Z]{2}", make("driving_licence_gb", morgan).replace(" ", ""))
    belfast = with_person("GB", "Sarah", "Fox", "F", datetime.date(1962, 11, 5), place("GB", region="County Antrim"))
    assert re.fullmatch(r"[1-9]\d{7}", make("driving_licence_gb", belfast))
    gomez = with_person("ES", "Marta", "Gómez Marín", "F", datetime.date(1987, 3, 14), place("ES", city="Barcelona"))
    assert {alnum(make("es_tarjeta_sanitaria", gomez, seed))[:11] for seed in range(30)} >= {"GOMA1870314"}  # the start of the taxonomy example


def test_the_colombian_document_follows_the_age():
    for context, made in draws("co_cedula", "CO"):
        person, today = context.person, context.today
        age = today.year - person.birth.year - ((today.month, today.day) < (person.birth.month, person.birth.day))
        assert made.format.startswith("tarjeta") == (7 <= age <= 17)
        assert (len(digits(made.value)) == 10) == (person.birth.year >= 1986)
        assert not (age < 18 and ("C.C." in made.cue or "dula" in made.cue))  # a minor has no cédula de ciudadanía


# ---------- agreement of the numbers of one person ----------

def number_of(entity_id: str, context: Context, start: str, seeds: int = 60) -> str:
    """The letters and digits of the value of one person in the format that starts with `start`."""
    found = {alnum(made.value) for made in (makers.make(entity_id, random.Random(seed), context) for seed in range(seeds)) if made.format.startswith(start)}
    assert len(found) == 1, (entity_id, start, found)
    return found.pop()


def test_numbers_of_one_person_agree_across_makers():
    for context, made in draws("ar_cuil_cuit", "AR"):
        cuil = "".join(map(str, digits(made.value)))
        assert cuil[2:10] == "".join(map(str, digits(make("ar_dni", context)))).zfill(8)
        assert cuil[:2] in (("20", "23") if context.person.sex == "M" else ("27", "23"))
    for context, made in draws("co_nit_person", "CO"):
        assert digits(made.value)[:-1] == digits(make("co_cedula", context))
    for context, made in draws("mx_rfc_person", "MX"):
        assert made.value.replace("-", "")[:10] == make("mx_curp", context)[:10]
    own_account = [(context, made) for context, made in draws("us_medicare_hicn", "US") if re.search(r"\d(A|M|T|TA|J1)$", made.value)]
    assert len(own_account) > 60 and all(alnum(made.value)[:9] == alnum(make("us_ssn", context)) for context, made in own_account)
    definitive = [(context, made) for context, made in draws("br_cns", "BR") if made.format.startswith("definitive")]
    assert len(definitive) > 60 and all(alnum(made.value)[:11] == alnum(make("br_pis_nis", context)) for context, made in definitive)
    assert all(age_in_years(context) >= government.MIN_AGES["br_pis_nis"] for context, _ in definitive)  # a child has no PIS: no number that holds one
    for country, card in [("CH_FR", "ch_versichertenkarte"), ("CH_DE", "ch_versichertenkarte"), ("IT", "it_tessera_sanitaria")]:
        assert all(made.value == make(card, context) for context, made in draws("ehic_card_number", country)[:60])


def test_one_person_holds_one_number_of_each_document():
    for entity_id, country in [("us_ssn", "US"), ("es_dni", "ES"), ("ar_dni", "AR"), ("br_pis_nis", "BR"), ("passport_gb", "GB"), ("passport_fr", "FR"),
                               ("fr_cni_number", "FR"), ("ch_identity_card_number", "CH_DE"), ("ehic_card_number", "DE"), ("mrz_td2_or_visa", "DE")]:
        context = a_context(random.Random(entity_id), country)
        made = [makers.make(entity_id, random.Random(seed), context) for seed in range(40)]
        for start in {one.format for one in made}:
            assert len({alnum(one.value) for one in made if one.format == start}) == 1, (entity_id, start)


def test_the_card_of_a_person_follows_its_issue_day():
    for context, made in draws("fr_cni_number", "FR"):
        issued = common.issue_day(context.person, context.today)
        assert made.format.startswith("card since 2021") == (issued >= datetime.date(2021, 8, 2))
        assert made.format.startswith("card since") or made.value[:4] == f"{issued:%y%m}"
        assert context.person.birth <= issued <= context.today < common.valid_until(context.person, issued)
    assert {made.format[:20] for _, made in draws("at_personalausweis_zmr", "AT")} == {"Personalausweis, car", "Personalausweis, old", "ZMR-Zahl (resident r"}
    for context, made in draws("passport_fr", "FR"):
        assert made.value[:2] == f"{common.issue_day(context.person, context.today):%y}"


# ---------- columns of a record set ----------

def a_column(entity_id: str, country: str, seed: int, rows: int = 30) -> tuple[Made, list[Made], int]:
    """The first row of a column on the layout csv, the further rows for other persons of the same document, and the number of Unfit rows."""
    rng = random.Random(f"column {entity_id} {country} {seed}")
    first = None
    while first is None:  # a first row is drawn again when its person does not hold the number
        context = a_context(rng, country, "csv", entity_id=entity_id)
        try:
            first = makers.make(entity_id, rng, context)
        except Unfit:
            assert (entity_id, country) in MAY_BE_UNFIT
    made, unfit = [], 0
    for _ in range(rows):
        row = Context(context.lang, country, "csv", a_person(rng, country, entity_id), POOLS[country], context.today, column={entity_id: first})
        try:
            made.append(makers.make(entity_id, rng, row))
        except Unfit:
            unfit += 1
    return first, made, unfit


def shape(value: str) -> str:
    return re.sub(r"[^\W\d_]", "a", re.sub(r"\d", "9", value))


# Types whose style names the separators only (government._separated): the length of the number or a letter as its check character follows
# the person (8 or 10 digits of a Colombian cédula by the age, 7 or 8 digits of a Chilean and of a Venezuelan number by the year of birth).
SEPARATORS_ONLY = ("co_nit_person", "driving_licence_co", "cl_rut", "ve_ci", "py_ci")


def test_the_style_names_the_way_a_number_is_written():
    """Every served pair is read (the gate of wave 2: a slice of the pairs did not hold cl_rut before the label run, and held it after)."""
    assert government._style_of("482-91-7560") == "999-99-9999" and government._style_of("48.291.756-0") == "99.999.999-9"
    assert government._style_of("X4829175B") == "upper []" and government._style_of("x-4829175-b") == "lower [-]" and government._style_of("AB 12 34 56 C") == "upper [ ]"
    for entity_id, country in SERVED:
        styles = {made.style for _, made in draws(entity_id, country, "table")}
        if entity_id in SEPARATORS_ONLY:
            assert styles == {"with dots", "plain"}, (entity_id, country, styles)
        else:
            assert all(made.style == government._style_of(made.value) for _, made in draws(entity_id, country, "table")), (entity_id, country)
    assert {entity_id for entity_id, _ in SERVED} >= set(SEPARATORS_ONLY)
    assert {made.style for _, made in draws("us_ssn", "US")} == {"999-99-9999", "999999999", "999 99 9999"}


@pytest.mark.parametrize(("entity_id", "country"), [
    ("us_ssn", "US"), ("es_nie", "ES"), ("fr_nir", "FR"), ("gb_nhs_number", "GB"), ("br_cpf", "BR"), ("de_steuer_id", "DE"), ("ca_sin", "QC"), ("au_tfn", "AU"),
    ("us_voter_registration_number", "US"), ("medical_record_number", "IT"), ("healthcare_visit_number", "FR"), ("us_immigration_number", "US"),
    ("br_conselho_registration", "BR"), ("passport_us", "US"), ("passport_au", "AU"), ("driving_licence_us", "US"), ("it_codice_fiscale", "IT"),
    ("co_nit_person", "CO"), ("ch_ahv", "CH_FR"), ("mx_ine_voter_card", "MX"), ("professional_licence_generic", "FR"), ("orcid_id", "PT"),
    ("cl_rut", "ES"), ("ve_ci", "MX"), ("uy_ci", "AR"), ("driving_licence_co", "CO")])
def test_a_further_row_of_a_column_is_written_like_the_first_row(entity_id, country):
    unfit_rows, lengths = 0, set()
    for seed in range(12):
        first, made, unfit = a_column(entity_id, country, seed)
        unfit_rows += unfit
        assert {(one.format, one.cue, one.style) for one in made} <= {(first.format, first.cue, first.style)}
        lengths |= {len(alnum(one.value)) for one in made}
        if not any(char.isalpha() for char in first.value) and entity_id not in SEPARATORS_ONLY:
            assert {shape(one.value) for one in made} <= {shape(first.value)}
        assert len({one.value for one in made}) > len(made) / 2  # other persons, other numbers
    # a column of numbers whose length follows the person holds the number of every person: no row is Unfit, and the lengths differ
    assert entity_id not in SEPARATORS_ONLY or (unfit_rows == 0 and len(lengths) > 1), (unfit_rows, lengths)
    # a row whose person lives in Scotland or in Northern Ireland holds no NHS number: about 20 in 100 rows
    assert unfit_rows <= (0.30 if entity_id == "gb_nhs_number" else 0.05) * 12 * 30, unfit_rows


def test_a_person_with_a_number_of_another_format_is_unfit_in_a_column():
    """The card series follows the issue day of the person and the format of a Belgian number follows the birth year: no other format is made."""
    for entity_id, country in [("fr_cni_number", "FR"), ("be_national_register_number", "BE"), ("co_cedula", "CO")]:
        unfit_rows = 0
        for seed in range(12):
            first, made, unfit = a_column(entity_id, country, seed)
            unfit_rows += unfit
            assert {one.format for one in made} <= {first.format}
        assert unfit_rows > 12, entity_id


def test_a_passport_book_has_the_format_of_the_first_row_of_its_column():
    for entity_id, country in (("passport_us", "US"), ("passport_au", "AU")):
        formats = set()
        for seed in range(30):
            first, made, unfit = a_column(entity_id, country, seed)
            formats.add(first.format)
            assert unfit == 0 or first.format.startswith("passport card")
            # the zone of the row holds the passport number of the row
            person_row = Context(LANGUAGE[country], country, "csv", a_person(random.Random(seed), country), POOLS[country], datetime.date(2025, 1, 1),
                                 column={entity_id: first})
            if not first.format.startswith("passport card"):
                number = makers.make(entity_id, random.Random(seed), person_row).value
                assert makers.make("mrz_passport_td3", random.Random(seed), person_row).value.split("\n")[1].startswith(number[:9])
        assert len(formats) >= 2


# ---------- machine-readable zones ----------

def lines_of(made: Made) -> list[str]:
    """The lines of a zone, read from its labelled parts: one PASSPORT_NUMBER part per line, no part over a line break."""
    assert made.insert and made.start == 0 and made.end == len(made.text)
    lines = [made.text[part.start:part.end] for part in made.parts]
    assert "\n".join(lines) == made.text and all(re.fullmatch(r"[A-Z0-9<]+", line) for line in lines)
    assert all(part.label_class == "PASSPORT_NUMBER" for part in made.parts)
    return lines


@pytest.mark.parametrize("country", sorted(government.PASSPORTS))
def test_a_passport_zone_holds_the_person_and_the_passport_number_of_the_person(country):
    entity_id, state = government.PASSPORTS[country], government.STATES[country]
    for context, made in draws("mrz_passport_td3", country)[:100]:
        person, (first, second) = context.person, lines_of(made)
        assert len(first) == len(second) == 44 and first.startswith(f"P<{state}") and second[10:13] == state
        assert second[13:19] == f"{person.birth:%y%m%d}" and second[20] == person.sex
        books = {alnum(one.value)[:9] for one in (makers.make(entity_id, random.Random(seed), context) for seed in range(40)) if "card" not in one.format}
        assert books == {second[:9].rstrip("<")}  # the German number may show its check digit
        expiry = datetime.datetime.strptime(second[21:27], "%y%m%d").date()
        assert context.today < expiry <= context.today + datetime.timedelta(days=3653)


@pytest.mark.parametrize(("country", "entity_id", "start", "code"), [
    ("DE", "de_personalausweis_number", "9 characters", "IDD<<"), ("FR", "fr_cni_number", "card since 2021", "IDFRA"),
    ("IT", "it_carta_identita_number", "electronic card", "C<ITA"), ("US", "passport_us", "passport card", "IPUSA"),
    ("MX", "mx_ine_voter_card", "CIC", "IDMEX"), ("AR", "ar_dni", "", "IDARG"), ("ES", "es_dni", "card support number", "IDESP"),
    ("AT", "at_personalausweis_zmr", "Personalausweis, card since", "IDAUT"), ("CH_FR", "ch_identity_card_number", "", "IDCHE"),
    ("CH_DE", "ch_identity_card_number", "", "IDCHE")])
def test_a_card_zone_holds_the_person_and_the_card_number_of_the_person(country, entity_id, start, code):
    state = government.STATES[country]
    for context, made in draws("mrz_id_card_td1", country)[:60]:
        person, (first, second, third) = context.person, lines_of(made)
        assert len(first) == len(second) == len(third) == 30 and first.startswith(code) and second[15:18] == state
        assert second[:6] == f"{person.birth:%y%m%d}" and second[7] == person.sex and third.startswith(government._mrz_name(person, 30)[:8])
        assert first[5:14].rstrip("<") == number_of(entity_id, context, start, seeds=120)[:9]
        if country == "ES":
            assert first[15:24] == number_of("es_dni", context, "8 digits")


def test_a_person_with_another_card_is_unfit_for_the_card_zone():
    unfit = Counter()
    for country, entity_id, start in [("FR", "fr_cni_number", "card 1995"), ("IT", "it_carta_identita_number", "paper"),
                                      ("AT", "at_personalausweis_zmr", "Personalausweis, older"), ("ES", "es_dni", "NIF without")]:
        rng = random.Random(country)
        for _ in range(200):
            context = a_context(rng, country)
            other_card = any(makers.make(entity_id, random.Random(seed), context).format.startswith(start) for seed in range(12))
            try:
                makers.make("mrz_id_card_td1", rng, context)
                assert not other_card
            except Unfit:
                assert other_card
                unfit[country] += 1
    assert set(unfit) == {"FR", "IT", "AT", "ES"}


def test_the_german_card_zone_of_the_taxonomy_example_person():
    jonas = with_person("DE", "Jonas", "Schneider", "M", datetime.date(1974, 8, 12), place("DE", city="Berlin"))
    first, second, third = make("mrz_id_card_td1", jonas).split("\n")
    assert second.startswith("7408122M") and second[15:18] == "D<<" and third == "SCHNEIDER<<JONAS".ljust(30, "<")
    assert make("mrz_id_card_td1", jonas, 1) == make("mrz_id_card_td1", jonas, 2)  # one person, one card


def test_the_zones_of_two_lines():
    """The zone of a visa (D20): line 1 names the state of the document as the issuer, line 2 the number of the visa sticker in a Schengen
    state and the passport of the foreigner elsewhere, and the state of origin of the person as the nationality. Never the state of the
    document as the nationality."""
    kinds, origins = Counter(), Counter()
    for country in ("FR", "DE", "GB", "BR"):
        state = government.STATES[country]
        for context, made in draws("mrz_td2_or_visa", country):
            person, (first, second) = context.person, lines_of(made)
            kinds[made.format[:8]] += 1
            assert len(first) == len(second) == 36
            if made.format.startswith("FR identity card"):
                card = number_of("fr_cni_number", context, "card 1995")
                assert first.startswith("IDFRA") and second[:12] == card and second[27:33] == f"{person.birth:%y%m%d}" and second[34] == person.sex
                continue
            assert made.format.startswith("visa") and government.status_of("mrz_td2_or_visa", made) == government.FOREIGNER
            assert first[:5] == f"V<{state}" and second[10:13] != state and second[13:19] == f"{person.birth:%y%m%d}" and second[20] == person.sex
            assert second[10:13].replace("D<<", "DEU") == government.origin_state(context) != government.HOME_STATES[country] and second[28:] == "<" * 8
            number = "visa_number" if country in SCHENGEN_COUNTRIES else "passport_other_country"
            assert second[:9] == makers.make(number, random.Random(1), context).value[:9].ljust(9, "<") and mrz_digit(second[:9]) == second[9]
            origins[second[10:13]] += 1
    assert set(kinds) == {"visa MRV", "FR ident"} and min(kinds.values()) > 30 and len(origins) > 25


def test_a_zone_of_two_lines_never_holds_a_card_that_the_sheet_does_not_hold():
    """A person whose identity card number stands on the sheet gets no second card with another number: 0 of 300 draws per country."""
    cards = [entity_id for entity_id in IDS if taxonomy.ENTITY[entity_id].label_class in IDENTITY_NUMBERS]
    for country in taxonomy.COUNTRY_KEYS:
        rng = random.Random(f"two lines {country}")
        old_cards = 0
        for _ in range(300):
            context, sheet = a_context(rng, country), {}
            for entity_id in cards:
                if makers.serves(entity_id, country, LANGUAGE[country]):
                    try:
                        sheet[entity_id] = makers.make(entity_id, rng, context)
                    except Unfit:  # a number that the person is too young for
                        assert entity_id in government.MIN_AGES
            context = a_context(rng, country, person=context.person, values=sheet)
            national = any(government.status_of(entity_id, made) == government.NATIONAL for entity_id, made in sheet.items())
            try:
                first, second = lines_of(makers.make("mrz_td2_or_visa", rng, context))
            except (Unfit, ValueError):  # a national with a newer card holds no such zone (D20: no visa for a national); the US serve none
                assert national or country == "US", country
                continue
            assert first.startswith("IDFRA" if national else "V<"), (country, first)
            if first.startswith("IDFRA"):
                old_cards += 1
                assert sheet["fr_cni_number"].format.startswith("card 1995-2021") and second[:12] == sheet["fr_cni_number"].value
        assert (old_cards > 30) == (country == "FR")


def sheet_date(value: str, start: str) -> dict:
    return {"date_of_issue_or_expiry": whole(value, start)}


def test_a_zone_follows_the_numbers_and_the_date_of_the_sheet():
    rng = random.Random(3)
    person = Person("Lucie", "Martin", "F", datetime.date(1990, 6, 2), place("FR", city="Lyon"))
    for value, start, country, expiry in [
            ("11.06.2031", "expiry", "DE", "310611"), ("2031-06-11", "expiry", "FR", "310611"), ("310611", "MRZ form", "IT", "310611"),
            ("06/11/2031", "expiry", "US", "310611"), ("11/06/2031", "expiry", "GB", "310611"), ("11-6-31", "expiry", "ES", "310611"),
            ("12/06/2021", "issue", "FR", "310612"), ("29.02.2024", "issue", "DE", "340228")]:
        context = a_context(rng, country, person=person, values=sheet_date(value, start))
        second = makers.make("mrz_passport_td3", rng, context).value.split("\n")[1]
        assert second[21:27] == expiry and second[27] == mrz_digit(expiry), (value, second)
        if country != "US":  # the United States are not served
            assert makers.make("mrz_td2_or_visa", rng, context).value.split("\n")[1][21:27] == expiry
    child = Person("Lucie", "Martin", "F", datetime.date(2015, 6, 2), place("FR", city="Lyon"))
    context = a_context(rng, "FR", person=child, values=sheet_date("12/06/2023", "issue"))
    assert makers.make("mrz_passport_td3", rng, context).value.split("\n")[1][21:27] == "280612"  # the document of a minor is valid 5 years
    for value in ("14 mars 2031", "March 14, 2031", "31/02/2031"):
        with pytest.raises(Unfit):
            makers.make("mrz_passport_td3", rng, a_context(rng, "FR", person=person, values=sheet_date(value, "expiry")))
    # a passport number and a card number of the sheet stand in the zone, also when they are not the numbers that this module gives the person
    context = a_context(rng, "DE", person=person, values={"passport_de": whole("C01X00T478", "with printed check digit")})
    assert makers.make("mrz_passport_td3", rng, context).value.split("\n")[1][:10] == "C01X00T478"
    context = a_context(rng, "AR", person=person, values={"ar_dni": whole("38.482.917", "with dots")})
    assert makers.make("mrz_id_card_td1", rng, context).value.startswith("IDARG38482917<")
    context = a_context(rng, "US", person=person, values={"passport_us": whole("C48291756", "passport card, C + 8 digits")})
    assert makers.make("mrz_passport_td3", rng, context).value.split("\n")[1][:9] != "C48291756"  # the card is not the book
    assert makers.make("mrz_id_card_td1", rng, context).value.startswith("IPUSAC48291756")
    for entity_id in ("mrz_passport_td3", "mrz_id_card_td1", "mrz_td2_or_visa"):
        assert "date_of_issue_or_expiry" in makers.AFTER[entity_id]
    assert {"passport_de", "passport_gb"} <= set(makers.AFTER["mrz_passport_td3"]) and {"es_dni", "ch_identity_card_number"} <= set(makers.AFTER["mrz_id_card_td1"])


def test_a_derived_number_holds_the_number_of_the_sheet():
    """Also a number that this module would not give to the person: the sheet decides."""
    rng = random.Random(4)
    for country, entity_id, source, shown, start, expected in [
            ("AR", "ar_cuil_cuit", "ar_dni", "38.482.917", "with dots", r"2[037]38482917\d"),
            ("CO", "co_nit_person", "co_cedula", "52.482.917", "older cédula", r"52482917\d"),
            ("BR", "br_cns", "br_pis_nis", "160.72386.21-1", "11 digits", r"1607238621100[01]\d"),
            ("US", "us_medicare_hicn", "us_ssn", "729-29-7058", "AAA-GG-SSSS", r"729297058(A|M|T|TA|J1)")]:
        assert makers.AFTER[entity_id] == (source,)
        person = Person("Ana", "Sosa", "F", datetime.date(1990, 6, 2), place(country))
        context = a_context(rng, country, person=person, values={source: whole(shown, start)})
        made = [alnum(makers.make(entity_id, rng, context).value) for _ in range(60)]
        derived = [value for value in made if re.fullmatch(expected, value)]
        assert len(derived) > 15 and (entity_id in ("br_cns", "us_medicare_hicn") or len(derived) == 60), (entity_id, made[:3])


# ---------- agreement with the document: label style, profession, age, one health number ----------

def document_of(domain: str, entity_id: str = "", country: str = "") -> str:
    """The id of a document type of the domain: one that lists the entity type and exists in the country, when they are given."""
    return next(document.id for document in taxonomy.DOCUMENT_TYPES if document.domain == domain
                and (not entity_id or entity_id in document.entity_types) and (not country or not document.countries or country in document.countries))


def adult_context(rng: random.Random, country: str, layout: str, **fields) -> Context:
    """A context whose person is old enough for every number of this module."""
    today = datetime.date(2025, 6, 1)
    person = a_person(rng, country)
    person = Person(person.given, person.family, person.sex, today - datetime.timedelta(days=rng.randint(22 * 366, 30_000)), person.birth_place)
    return Context(LANGUAGE[country], country, layout, person, POOLS[country], today, **fields)


def fits_style(cue: str, style: str) -> bool:
    """True if a field label is written in a label style: a key with underscores, a key with capitals inside, or for "words" no key."""
    keys = {"snake": r"[a-z0-9]+(_[a-z0-9]+)*", "camel": r"[a-z0-9]+([A-Z][a-z0-9]*)*"}
    return makers.KEY_LABEL.fullmatch(cue) is None if style == "words" else re.fullmatch(keys[style], cue) is not None


@pytest.mark.parametrize("style", makers.LABEL_STYLES)
def test_every_field_label_is_written_in_the_label_style_of_the_sheet(style):
    """In a key style a number whose label lists hold no key of the key language of the sheet is Unfit (D18, common.labels_for): never a
    key of the other language. Such pairs of a type and a country are few; in words every pair gets values."""
    wrong, empty = [], []
    for entity_id, country in SERVED:
        for layout in ("form", "json"):
            rng, made_count = random.Random(f"style {style} {entity_id} {country} {layout}"), 0
            for _ in range(200):
                try:
                    made = makers.make(entity_id, rng, adult_context(rng, country, layout, label_style=style))
                except Unfit:
                    continue
                made_count += 1
                if not fits_style(made.cue, style):
                    wrong.append((entity_id, country, layout, made.cue))
            if not made_count:
                empty.append((entity_id, country, layout))
    assert not wrong, f"{len(wrong)} cues are not written in the style {style}: {wrong[:8]}"
    assert len(empty) <= (0.1 * 2 * len(SERVED) if style != "words" else 0), f"no value in 200 draws: {len(empty)} of {2 * len(SERVED)}: {empty[:40]}"


def test_the_cue_word_of_a_format_follows_the_label_style_and_a_column_keeps_its_council():
    rng = random.Random(5)
    first = makers.make("br_conselho_registration", rng, adult_context(rng, "BR", "json", label_style="snake"))
    assert re.fullmatch(r"(crm|oab|coren)_[a-z]{2}", first.cue), first.cue
    for _ in range(40):
        row = adult_context(rng, "BR", "json", label_style="snake", column={"br_conselho_registration": first})
        assert makers.make("br_conselho_registration", rng, row).cue == first.cue
    prose = makers.make("br_conselho_registration", rng, adult_context(rng, "BR", "prose", label_style="snake"))  # a sentence keeps the cue word
    assert re.fullmatch(r"(CRM/|OAB/|COREN-)[A-Z]{2}", prose.cue), prose.cue


def formats_in(entity_id: str, country: str, domain: str, count: int = 200) -> Counter:
    """The formats of the values of a type in a document of a domain; the key "Unfit" counts the draws without a value."""
    rng, found = random.Random(f"domain {entity_id} {country} {domain}"), Counter()
    for _ in range(count):
        try:
            found[makers.make(entity_id, rng, adult_context(rng, country, "form", document_type=document_of(domain) if domain else "")).format] += 1
        except Unfit:
            found["Unfit"] += 1
    return found


def test_a_registration_names_the_profession_of_the_document():
    doctor, lawyer = "doctor, 9 digits", "lawyer"
    assert set(formats_in("es_colegiado", "ES", "health")) == {doctor} and set(formats_in("es_colegiado", "ES", "legal")) == {lawyer}
    assert set(formats_in("es_colegiado", "ES", "hr")) == {doctor, lawyer} == set(formats_in("es_colegiado", "ES", ""))  # a CV, and a value outside a sheet
    assert set(formats_in("bar_or_notary_number", "US", "health")) == {"Unfit"} and "Unfit" not in formats_in("bar_or_notary_number", "US", "legal")
    assert "Unfit" not in formats_in("bar_or_notary_number", "FR", "real_estate")  # the notary of a deed
    councils = {domain: set(formats_in("br_conselho_registration", "BR", domain)) for domain in ("pharmacy", "police", "tax")}
    assert councils == {"pharmacy": {"doctor", "nurse"}, "police": {"lawyer"}, "tax": {"doctor", "nurse", "lawyer"}}
    assert set(formats_in("professional_licence_generic", "FR", "real_estate")) == {"estate agent (FR)"}
    assert set(formats_in("professional_licence_generic", "DE", "real_estate")) == {"Unfit"}
    assert set(formats_in("professional_licence_generic", "FR", "pharmacy")) == {"nurse"} and "pilot" in formats_in("professional_licence_generic", "FR", "travel")
    assert set(formats_in("pt_cedula_profissional", "PT", "legal")) == {"cédula profissional"}  # the number of a doctor is not in a court file
    assert set(formats_in("co_tarjeta_profesional", "CO", "legal")) == {"tarjeta profesional"}
    for entity_id, professions in government.PROFESSIONS.items():  # the table names formats of the taxonomy
        starts = [taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)]
        assert all(any(description.startswith(start) for description in starts) for start in professions), entity_id


def aged(context: Context, years: int, days: int = 0) -> Context:
    """The context with a person who is `years` years and `days` days old at the date of the document."""
    person = context.person
    birth = context.today.replace(year=context.today.year - years) - datetime.timedelta(days=days)
    return Context(context.lang, context.country, context.layout, Person(person.given, person.family, person.sex, birth, person.birth_place), context.pools,
                   context.today, context.values, context.column, context.document_type, context.label_style)


AGE_PAIRS = [(entity_id, country) for entity_id, country in SERVED if entity_id in government.MIN_AGES]


def test_the_age_table_names_the_classes_and_the_numbers_of_the_rule():
    classes = {taxonomy.ENTITY[entity_id].label_class for entity_id in government.MIN_AGES}
    assert {"DRIVING_LICENCE_NUMBER", "PROFESSIONAL_LICENCE"} <= classes
    assert all(taxonomy.ENTITY[entity_id].label_class in ("DRIVING_LICENCE_NUMBER", "PROFESSIONAL_LICENCE") and entity_id in government.MIN_AGES
               or taxonomy.ENTITY[entity_id].label_class not in ("DRIVING_LICENCE_NUMBER", "PROFESSIONAL_LICENCE") for entity_id in IDS)
    assert len(AGE_PAIRS) > 60 and government.MIN_AGES["gb_nino"] == 16 and government.MIN_AGES["driving_licence_fr"] == 16


@pytest.mark.parametrize(("entity_id", "country"), AGE_PAIRS)
def test_a_person_below_the_age_of_a_number_does_not_hold_it(entity_id, country):
    least, rng = government.MIN_AGES[entity_id], random.Random(f"age {entity_id} {country}")
    for _ in range(40):
        context = adult_context(rng, country, rng.choice(LAYOUTS))
        with pytest.raises(Unfit, match="years old"):
            makers.make(entity_id, rng, aged(context, least - 1, days=rng.randint(1, 360)))
        with pytest.raises(Unfit, match="years old"):
            makers.make(entity_id, rng, aged(context, rng.randint(0, least - 1), days=1))
    made = 0
    for _ in range(40):  # on the birthday of that age the person can hold the number (another rule can still say Unfit for some persons)
        try:
            makers.make(entity_id, rng, aged(adult_context(rng, country, "form"), least))
            made += 1
        except Unfit as error:
            assert "years old" not in str(error)
    assert made or (entity_id, country) in MAY_BE_UNFIT


def test_a_preparer_number_belongs_to_an_adult_and_an_adoption_number_to_a_child():
    rng, kinds = random.Random(3), {True: Counter(), False: Counter()}
    for _ in range(600):
        context = a_context(rng, "US", "form")
        child = age_in_years(context) < 18
        kinds[child][makers.make("us_itin", rng, context).format.split(",")[0].split(" ")[0]] += 1
    assert "PTIN" not in kinds[True] and "ATIN" not in kinds[False] and kinds[True]["ATIN"] > 10 and kinds[False]["PTIN"] > 30, kinds


def test_a_child_holds_no_card_zone_of_a_voter_card():
    rng = random.Random(4)
    child = aged(adult_context(rng, "MX", "prose"), 12)
    with pytest.raises(Unfit, match="years old"):
        makers.make("mrz_id_card_td1", rng, child)
    assert makers.make("mrz_id_card_td1", rng, aged(child, 30)).insert


BRITISH_HEALTH_NUMBERS = ("gb_nhs_number", "gb_chi_number", "gb_hc_number")


def test_a_person_in_the_united_kingdom_holds_one_health_number():
    rng, held = random.Random(8), Counter()
    for _ in range(600):
        context = a_context(rng, "GB", rng.choice(LAYOUTS))
        made = []
        for entity_id in BRITISH_HEALTH_NUMBERS:
            try:
                makers.make(entity_id, rng, context)
                made.append(entity_id)
            except Unfit:
                pass
        assert made == [government.british_health_number(context)], made
        area = re.match(r"[A-Z]+", home(context).postcode).group()
        assert (made[0] == "gb_chi_number") == (area in government.SCOTTISH_AREAS) and (made[0] == "gb_hc_number") == (area == "BT")
        around = home(context).area.around
        assert not around or {"Scotland": "gb_chi_number", "Northern Ireland": "gb_hc_number"}.get(around[0], "gb_nhs_number") == made[0], (around, made)
        held[made[0]] += 1
    assert held["gb_nhs_number"] > 400 and held["gb_chi_number"] > 30 and held["gb_hc_number"] > 10, held


def test_no_visa_of_the_united_states_and_no_td2_card():
    assert not makers.serves("mrz_td2_or_visa", "US", "en") and makers.serves("mrz_td2_or_visa", "GB", "en")
    assert not any(taxonomy.description_of(form).startswith("TD2") for form in taxonomy.ENTITY["mrz_td2_or_visa"].formats)


# ---------- round 3: a number stands where a document of its kind holds it; one person has one status; the date style of the sheet ----------

def test_the_rule_tables_name_formats_domains_and_document_types_of_the_taxonomy():
    for (entity_id, start), domains in government.FORMAT_DOMAINS.items():
        descriptions = [taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)]
        assert sum(description.startswith(start) for description in descriptions) == 1, (entity_id, start)
        assert domains and domains <= set(taxonomy.DOMAIN), (entity_id, start)
    for entity_id, documents in government.KIND_DOCUMENTS.items():  # a number of one patient: the kinds that a document type holds
        kinds = set(government.IMAGING_KINDS if entity_id == "imaging_study_identifier" else government.PATIENT_NUMBER_PATTERNS[entity_id])
        assert all(set(held) <= kinds and entity_id in taxonomy.DOCUMENT[document].entity_types for document, held in documents.items()), entity_id
    for entity_id, patterns in government.PATIENT_NUMBER_PATTERNS.items():  # each kind is the start of one format of the taxonomy
        descriptions = [taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)]
        assert all(sum(description.startswith(kind) for description in descriptions) == 1 for kind in patterns), entity_id
    assert all(documents <= set(taxonomy.DOCUMENT) for documents in government.ZONE_DOCUMENTS.values())
    assert set(government.FOREIGNER_FORMATS) <= set(IDS)


@pytest.mark.parametrize(("entity_id", "start"), sorted(government.FORMAT_DOMAINS))
def test_a_format_with_a_domain_rule_is_made_only_in_the_documents_of_its_domains(entity_id, start):
    country = taxonomy.ENTITY[entity_id].countries[0]
    description = next(taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id) if taxonomy.description_of(form).startswith(start))
    domains = government.FORMAT_DOMAINS[entity_id, start]
    assert formats_in(entity_id, country, sorted(domains)[-1], count=DRAWS)[description] >= 8 and formats_in(entity_id, country, "", count=DRAWS)[description] >= 8
    for outside in sorted(set(taxonomy.DOMAIN) - domains)[:8]:
        found = formats_in(entity_id, country, outside, count=150)
        assert description not in found and "Unfit" not in found, (description, outside, found)  # the other formats of the type are made


def test_the_measured_examples_of_a_number_in_a_document_of_another_kind():
    """A preparer number on a loan application (a third of the tax numbers of an adult before), a student visa file on a rental application."""
    assert not any(name.startswith("PTIN") for name in formats_in("us_itin", "US", "banking", count=DRAWS))
    assert any(name.startswith("PTIN") for name in formats_in("us_itin", "US", "tax", count=DRAWS))
    found = formats_in("us_immigration_number", "US", "real_estate", count=DRAWS)
    assert {"A-Number", "spaced", "I-94, 11 digits"} == set(found), found
    assert not any(name.startswith("NEPH") for name in formats_in("driving_licence_fr", "FR", "travel", count=DRAWS))


def test_a_zone_of_a_visa_or_of_an_old_card_stands_only_in_a_document_that_shows_it():
    """Measured in wide_pilot2: 'V<IDN' on the scan of a Brazilian passport (pt-000021), 'V<ZAF' as a field of a visa application (it-000113)."""
    made = Counter()
    for country in ("FR", "IT", "BR", "GB", "DE"):
        for document in ("immigration_passport_scan", "immigration_visa_application", "immigration_id_card_scan", "immigration_visa_page_scan"):
            rng = random.Random(f"zone {country} {document}")
            for _ in range(DRAWS):
                try:
                    zone = makers.make("mrz_td2_or_visa", rng, adult_context(rng, country, "ocr_scan", document_type=document))
                except Unfit:
                    made[country, document, "Unfit"] += 1
                    continue
                kind = "card" if zone.format.startswith("FR identity card") else "visa"
                assert (document, kind) in {("immigration_id_card_scan", "card"), ("immigration_visa_page_scan", "visa")}, (country, document, zone.format)
                assert zone.text.startswith("IDFRA" if kind == "card" else f"V<{government.STATES[country]}")
                made[country, document, kind] += 1
    assert made["FR", "immigration_id_card_scan", "card"] > 60 and sum(count for key, count in made.items() if key[2] == "card") == made["FR", "immigration_id_card_scan", "card"]
    # the scan of the visa page in the passport of a foreigner; the passport scan is the passport of a national and shows no visa (build round 5)
    assert all(made[country, "immigration_visa_page_scan", "visa"] == made[country, "immigration_passport_scan", "Unfit"] == DRAWS for country in ("FR", "IT", "BR", "GB", "DE"))
    rng = random.Random(4)
    kinds = Counter(makers.make("mrz_td2_or_visa", rng, adult_context(rng, "FR", "ocr_scan")).format[:4] for _ in range(DRAWS))
    assert set(kinds) == {"visa", "FR i"} and min(kinds.values()) > 30  # outside a sheet both kinds are made


NATIONAL_NUMBERS = {"FR": "fr_cni_number", "DE": "de_personalausweis_number", "ES": "es_dni", "IT": "it_carta_identita_number", "PT": "pt_cartao_cidadao_number",
                    "US": "passport_us", "GB": "passport_gb", "BR": "br_titulo_eleitor", "CO": "co_cedula", "MX": "mx_ine_voter_card", "AU": "passport_au"}
FOREIGNER_NUMBERS = {"FR": "fr_numero_etranger", "ES": "es_tie_card", "US": "us_immigration_number", "GB": "gb_brp_share_code", "BR": "br_rnm",
                     "CO": "co_cedula_extranjeria", "AU": "au_visa_grant_immicard", "DE": "passport_other_country", "IT": "passport_other_country",
                     "PT": "identity_document_number_foreign", "MX": "passport_other_country"}


@pytest.mark.parametrize("country", sorted(NATIONAL_NUMBERS))
def test_one_person_is_a_national_or_a_foreigner(country):
    """A residence permit or a foreigner number is never made for a person whose sheet holds a number of a national of the country, and the
    other way round: 0 of 300 draws in each order. Alone, both are made."""
    national, foreigner = NATIONAL_NUMBERS[country], FOREIGNER_NUMBERS[country]
    rng = random.Random(f"status {country}")
    for first, second in ((national, foreigner), (foreigner, national)):
        for _ in range(DRAWS):
            context = adult_context(rng, country, rng.choice(LAYOUTS))
            held = makers.make(first, rng, context)
            assert government.status_of(first, held) == (government.NATIONAL if first == national else government.FOREIGNER)
            with_first = Context(context.lang, country, context.layout, context.person, context.pools, context.today, {first: held})
            with pytest.raises(Unfit, match="for a person whose sheet says"):
                makers.make(second, rng, with_first)
            assert makers.make("orcid_id", rng, with_first).value  # a number without a status is made beside both


def test_the_status_of_a_number_follows_its_format():
    rng = random.Random(8)
    contexts = [adult_context(rng, "US", "form") for _ in range(DRAWS)]
    numbers = [makers.make("us_itin", rng, context) for context in contexts]
    passports = [makers.make("passport_us", rng, context) for context in contexts]
    assert {government.status_of("us_itin", made) for made in numbers if made.format.startswith("ITIN")} == {government.FOREIGNER}
    assert {government.status_of("us_itin", made) for made in numbers if made.format.startswith("PTIN")} == {""}  # a preparer is a national or not
    for context, number, passport in zip(contexts, numbers, passports, strict=True):
        beside_passport = Context("en", "US", "form", context.person, context.pools, context.today, {"passport_us": passport})
        beside_number = Context("en", "US", "form", context.person, context.pools, context.today, {"us_itin": number})
        if number.format.startswith("ITIN"):
            with pytest.raises(Unfit):
                makers.make("passport_us", rng, beside_number)
        else:
            assert makers.make("passport_us", rng, beside_number).value
        try:
            assert not makers.make("us_itin", rng, beside_passport).format.startswith("ITIN")
        except Unfit as unfit:
            assert "for a person whose sheet says national (passport_us)" in str(unfit)
    resident = [made for made in (makers.make("ar_dni", rng, adult_context(rng, "AR", "form")) for _ in range(600))]
    assert {government.status_of("ar_dni", made) for made in resident if made.format.startswith("foreign resident")} == {government.FOREIGNER}
    assert {government.status_of("ar_dni", made) for made in resident if not made.format.startswith("foreign resident")} == {government.NATIONAL}
    assert government.status_of("us_ssn", whole("078-05-1120", "AAA-GG-SSSS")) == government.status_of("date_event", whole("x", "y")) == ""


ZONE_COUNTRIES = sorted(government.PASSPORTS)


@pytest.mark.parametrize("country", ZONE_COUNTRIES)
def test_a_zone_reads_the_date_of_the_sheet_in_every_date_style_of_the_country(country):
    """300 draws per country and date style (makers.DATE_STYLES, as common.date_styles_for gives them to the sheets of the country): the expiry
    day of the passport zone is the expiry day that the sheet shows in that style, or the end of the validity after the issue day of the sheet."""
    styles = common.date_styles_for(country)
    assert set(styles) <= set(makers.DATE_STYLES) and len(styles) >= 3
    for style in styles:
        rng = random.Random(f"date style {country} {style}")
        for _ in range(DRAWS):
            context = adult_context(rng, country, "form", date_style=style)
            day = context.today + datetime.timedelta(days=rng.randint(-3000, 3000))
            start = "expiry" if day > context.today else "issue"
            sheet = {"date_of_issue_or_expiry": whole(common.numeric_date(context, day), start)}
            with_date = Context(context.lang, country, "form", context.person, context.pools, context.today, sheet, date_style=style)
            expected = day if start == "expiry" else common.valid_until(context.person, day)
            second = lines_of(makers.make("mrz_passport_td3", rng, with_date))[1]
            assert second[21:27] == f"{expected:%y%m%d}", (style, sheet["date_of_issue_or_expiry"].value, second)


# ---- reading of round 3: the number of a profession follows the role, a foreign number the nationality ----

def test_the_number_of_a_profession_follows_the_role_of_the_person():
    """Reading of round 3: the ward doctor who signs a Brazilian discharge letter had a COREN number (the council of nurses); 7 of 9 council
    numbers of a person whose role names a doctor were not of the CRM."""
    rng = random.Random(8)
    councils = {"the ward doctor who signs the letter": "CRM", "the surgeon": "CRM", "the nurse who gives the injection": "COREN", "the lawyer": "OAB"}
    for role, council in councils.items():
        document = "legal_power_of_attorney" if council == "OAB" else "health_discharge_summary"
        for _ in range(60):
            context = dataclasses.replace(a_context(rng, "BR", "form", entity_id="br_conselho_registration"), document_type=document, role=role)
            assert makers.make("br_conselho_registration", rng, context).cue.startswith(council), role
    without_role = dataclasses.replace(a_context(rng, "BR", "form", entity_id="br_conselho_registration"), document_type="health_discharge_summary")
    assert {makers.make("br_conselho_registration", rng, without_role).cue[:3] for _ in range(80)} == {"CRM", "COR"}
    assert government._fits_role("br_conselho_registration", "nurse", "the pharmacist or pharmacy assistant")  # the role names no profession of the table
    assert not government._fits_role("professional_licence_generic", "pilot", "the family doctor who refers")
    nurse = dataclasses.replace(a_context(rng, "IT", "form", entity_id="it_albo_iscrizione"), document_type="health_discharge_summary", role="the nurse on duty")
    doctor = dataclasses.replace(nurse, role="the doctor who signs")
    assert not any(makers.make("it_albo_iscrizione", rng, nurse).cue.startswith("Ordine dei Medici") for _ in range(60))  # the register of doctors
    assert any(makers.make("it_albo_iscrizione", rng, doctor).cue.startswith("Ordine dei Medici") for _ in range(60))


def test_a_foreign_identity_number_without_a_country_shows_no_state():
    """Reading of round 3: a Dutch BSN for a guest with Czech citizenship; 9 of 12 such numbers of a named country stood beside another
    nationality. Since build round 5 the generic type has no format of a named country: the Dutch and the Polish number are types of their
    own, which follow the origin of the person (test_a_number_of_a_country_of_origin_agrees_with_the_nationality)."""
    rng = random.Random(9)

    def kinds(nationality: str | None) -> set[str]:
        held = {} if nationality is None else {"nationality_or_citizenship": makers.inside(f"Nationality: {nationality}", nationality, "europe", "Nationality")}
        return {makers.make("identity_document_number_foreign", rng, a_context(rng, "GB", "form", values=held)).format.split(",")[0] for _ in range(60)}

    assert kinds(None) == kinds("Czech") == kinds("Dutch") == kinds("NLD") == kinds("Polish") == kinds("Bhutanese") == {"generic field"}
    assert "identity_document_number_foreign" not in makers.AFTER


# ---------- round 4 (D20): the nationality, the identity documents and the zones of one person name one state ----------

def nationality(value: str) -> dict:
    return {"nationality_or_citizenship": makers.inside(f"Nationality: {value}", value, "europe", "Nationality")}


def pool_nationalities(language: str) -> list[str]:
    return [entry["value"] for entry in pooled._lists(f"lang_{language}")["nationality_or_citizenship"]["entries"]]


def test_the_nationality_table_reads_the_nationalities_of_the_pools():
    """Every nationality of the six lists names one state or none, each list names the state of every country of its language, and at least
    7 of 10 entries of a list name a state that the table knows."""
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        values = pool_nationalities(language)
        plain = [common.latin(value).lower() for value in values]
        assert all(sum(bool(words.search(value)) for words in government._NATIONALITY.values()) <= 1 for value in plain)
        named = Counter(government.state_named(value) for value in values)
        assert named[""] < 0.3 * len(values), (language, named[""])
        assert all(named[government.HOME_STATES[country]] for country in countries), language
    for value, state in [("française", "FRA"), ("French", "FRA"), ("FRA", "FRA"), ("alemán", "DEU"), ("deutsch", "DEU"), ("schweizerisch", "CHE"), ("suíço", "CHE"),
                         ("estadounidense", "USA"), ("inglese", "GBR"), ("nigérian", "NGA"), ("nigérien", ""), ("Turkmen", ""), ("Congolese", ""), ("india", "IND"),
                         ("indonesia", "IDN"), ("Nepalese", "NPL"), ("österreichisch", "AUT"), ("australiana", "AUS"), ("sérvio", "SRB"), ("Bhutanese", "")]:
        assert government.state_named(value) == state, value
    assert set(government.HOME_STATES.values()) <= set(government.NATIONALITY_WORDS) and government.HOME_STATES["DE"] == "DEU"


@pytest.mark.parametrize("country", sorted(NATIONAL_NUMBERS))
def test_a_document_of_a_national_agrees_with_the_nationality_of_the_sheet(country):
    """D20. Plan of 30,000 sheets before the fix: 792 of 810 persons with a nationality and a document of a national showed another
    nationality (a Swiss passport beside 'de nationalité brésilienne'). A document of a national is not made beside a nationality of
    another state, and a document of a foreigner is not made beside the nationality of the state of the document: 0 of 300 each."""
    national, foreigner, state = NATIONAL_NUMBERS[country], FOREIGNER_NUMBERS[country], government.HOME_STATES[country]
    values = pool_nationalities(LANGUAGE[country])
    home = [value for value in values if government.state_named(value) == state]
    abroad = [value for value in values if government.state_named(value) != state]
    assert home and len(abroad) > 100
    rng = random.Random(f"nationality {country}")
    for _ in range(DRAWS):
        context = adult_context(rng, country, rng.choice(LAYOUTS))
        at_home = dataclasses.replace(context, values=nationality(rng.choice(home)))
        from_abroad = dataclasses.replace(context, values=nationality(rng.choice(abroad)))
        assert government.status_shown(at_home) == (government.NATIONAL, "nationality_or_citizenship")
        assert government.status_shown(from_abroad) == (government.FOREIGNER, "nationality_or_citizenship")
        assert makers.make(national, rng, at_home).value and makers.make(foreigner, rng, from_abroad).value
        for entity_id, sheet in ((national, from_abroad), (foreigner, at_home)):
            with pytest.raises(Unfit, match=r"whose sheet says \w+ \(nationality_or_citizenship\)"):
                makers.make(entity_id, rng, sheet)
        assert makers.make("orcid_id", rng, from_abroad).value  # a number without a status stands beside every nationality


@pytest.mark.parametrize("country", sorted(government.PASSPORTS))
def test_no_zone_of_a_national_beside_another_nationality(country):
    """The zone of a passport or of a card names the state of the document as the nationality of the holder: Unfit beside another one
    (wide_pilot3-fr-000095: zone 'P<CHE ... CHE' and 'de nationalité brésilienne')."""
    rng = random.Random(f"zone nationality {country}")
    abroad = [value for value in pool_nationalities(LANGUAGE[country]) if government.state_named(value) != government.HOME_STATES[country]]
    zones = ["mrz_passport_td3"] + ["mrz_id_card_td1"] * (country in government.TD1_CARDS and (("mrz_id_card_td1", country) not in MAY_BE_UNFIT or country == "MX"))
    for _ in range(100):
        context = adult_context(rng, country, "ocr_scan")
        for entity_id in zones:
            assert government.STATES[country] in lines_of(makers.make(entity_id, rng, context))[1]
            with pytest.raises(Unfit, match="whose sheet says foreigner"):
                makers.make(entity_id, rng, dataclasses.replace(context, values=nationality(rng.choice(abroad))))


def test_the_role_of_the_scene_says_who_is_a_foreigner():
    """An asylum seeker, a foreign applicant and an applicant for citizenship hold no document of a national; a voter and a conscript hold
    no document of a foreigner. The roles are the ones of taxonomy.SCENE."""
    roles = {role for scene in taxonomy.SCENE.values() for role in (scene.main_person, *scene.other_roles)}
    foreigners = {role for role in roles if government.FOREIGNER_ROLE.search(role)}
    assert foreigners == {"the visa applicant (a foreign national who lives abroad)", "the foreign applicant", "the asylum seeker", "the foreign worker who is sponsored",
                          "the applicant for citizenship", "the refugee or asylum seeker (the client)", "the visa holder (a foreign national)"}
    assert {role for role in roles if government.NATIONAL_ROLE.search(role)} == {"a voter", "the conscript or reservist who is called up"}
    rng = random.Random(11)
    for country in sorted(NATIONAL_NUMBERS):
        for role in sorted(foreigners):
            context = adult_context(rng, country, "form", role=role)
            assert government.status_shown(context) == (government.FOREIGNER, "role")
            with pytest.raises(Unfit, match=r"whose sheet says foreigner \(role\)"):
                makers.make(NATIONAL_NUMBERS[country], rng, context)
            assert makers.make(FOREIGNER_NUMBERS[country], rng, context).value
        voter = adult_context(rng, country, "form", role="a voter")
        with pytest.raises(Unfit, match=r"whose sheet says national \(role\)"):
            makers.make(FOREIGNER_NUMBERS[country], rng, voter)
        assert makers.make(NATIONAL_NUMBERS[country], rng, voter).value
        assert government.status_shown(adult_context(rng, country, "form", role="the employer or sponsor")) == ("", "")


def test_a_foreigner_has_one_origin():
    """The identity number, the passport and the visa of a foreigner show one state: the one of the nationality of the sheet, else one
    state that the person keeps in every maker."""
    rng = random.Random(12)
    seen = Counter()
    for sheet, state in [(nationality("Dutch"), "NLD"), (nationality("polnisch"), "POL"), (nationality("syrienne"), "SYR"), (nationality("DEU"), "DEU"), ({}, None)] * 60:
        context = adult_context(rng, rng.choice(("GB", "FR", "IT", "ES", "BR")), "form", values=sheet)
        origin = government.origin_state(context)
        assert origin == (state or origin) and origin != government.HOME_STATES[context.country] and origin in government.NATIONALITY_WORDS
        number, passport = (makers.make(entity_id, rng, context) for entity_id in ("identity_document_number_foreign", "passport_other_country"))
        assert number.format.startswith("generic field") and passport.format.startswith(government.FOREIGN_PASSPORTS.get(origin, "generic"))
        assert passport.value == makers.make("passport_other_country", rng, context).value  # one passport
        second = lines_of(makers.make("mrz_td2_or_visa", rng, dataclasses.replace(context, values={**sheet, "passport_other_country": passport})))[1]
        assert second[10:13].replace("D<<", "DEU") == origin
        assert second[:9] == (government._visa_sticker(context.person) if context.country in SCHENGEN_COUNTRIES else passport.value[:9].ljust(9, "<"))
        seen[origin if state is None else "sheet"] += 1
    assert len(seen) > 15
    origins = Counter(government.origin_state(adult_context(rng, "FR", "form")) for _ in range(2000))
    weights = sum(weight for state, weight in government.ORIGIN_WEIGHTS.items() if state != "FRA")
    share = origins["NLD"] / 2000  # the state whose passport has a format of its own: 5 of the weights of a French sheet
    assert 0.5 * 5 / weights < share < 1.6 * 5 / weights and "FRA" not in origins and len(origins) == len(government.NATIONALITY_WORDS) - 1
    unknown = adult_context(rng, "FR", "form", values=nationality("bhoutanaise"))
    assert government.origin_state(unknown) == "" and makers.make("passport_other_country", rng, unknown).format.startswith("generic")
    with pytest.raises(Unfit, match="names no state"):
        makers.make("mrz_td2_or_visa", rng, unknown)
    assert {"nationality_or_citizenship"} <= set(makers.AFTER["passport_other_country"]) & set(makers.AFTER["mrz_td2_or_visa"])
    assert not any("nationality_or_citizenship" in makers.AFTER.get(entity_id, ()) for entity_id in taxonomy.CITIZEN_TYPES)  # see government._one_status


def test_a_visa_and_a_card_zone_say_the_status_of_the_person():
    """A visa number and the zone of a visa are documents of a foreigner; the zone of the old French card is a document of a national."""
    rng = random.Random(13)
    context = adult_context(rng, "US", "form")
    visa_number = makers.make("visa_number", rng, context)
    assert government.status_of("visa_number", visa_number) == government.FOREIGNER
    with pytest.raises(Unfit, match="whose sheet says foreigner"):
        makers.make("passport_us", rng, dataclasses.replace(context, values={"visa_number": visa_number}))
    with pytest.raises(Unfit, match="whose sheet says national"):
        makers.make("visa_number", rng, dataclasses.replace(context, values={"passport_us": makers.make("passport_us", rng, context)}))
    for _ in range(DRAWS):
        french = adult_context(rng, "FR", "ocr_scan", document_type="immigration_id_card_scan")
        card = makers.make("fr_cni_number", rng, french)
        with_card = dataclasses.replace(french, values={"fr_cni_number": card})
        if card.format.startswith("card 1995-2021"):
            zone = makers.make("mrz_td2_or_visa", rng, with_card)
            assert government.status_of("mrz_td2_or_visa", zone) == government.NATIONAL
            with pytest.raises(Unfit, match="whose sheet says foreigner"):  # outside a scan of the country: the holder of a card is no foreigner
                makers.make("mrz_td2_or_visa", rng, dataclasses.replace(french, document_type="immigration_visa_application", values=nationality("marocaine")))
        scan = dataclasses.replace(french, document_type="immigration_passport_scan", values={"fr_cni_number": card})
        with pytest.raises(Unfit, match="whose sheet says national"):
            makers.make("mrz_td2_or_visa", rng, scan)


# ---------- round 4 (D21): the code of a Medicare claim number fits its holder ----------

def test_the_code_of_a_medicare_claim_number_fits_the_sex_and_the_age_of_its_holder():
    """Before: 'B' (the aged wife of the worker) and 'D' (the aged widow) were drawn for a man of 30, and both Medicare numbers for a
    child. Every code is drawn for a holder of its sex and age, and no person under 18 holds a Medicare number."""
    rng, seen = random.Random(15), Counter()
    for _ in range(4000):
        context = a_context(rng, "US", "form")
        age, sex = age_in_years(context), context.person.sex
        try:
            made = makers.make("us_medicare_hicn", rng, context)
        except Unfit:
            assert age < government.ADULT
            continue
        code = re.search(r"[A-Z]\d?$|[A-Z]{2}$", made.value).group()
        holder_sex, youngest, oldest = government.HICN_HOLDERS.get(code, ("", government.ADULT, 130))
        assert holder_sex in ("", sex) and youngest <= age <= oldest, (code, sex, age)
        seen[code, sex] += 1
    assert {code for code, _ in seen} == set(government.HICN_CODES)
    assert not {("B", "M"), ("D", "M"), ("W", "M"), ("E1", "M"), ("B1", "F"), ("W1", "F")} & set(seen)
    assert set(government.HICN_HOLDERS) < set(government.HICN_CODES)
    for entity_id in ("us_medicare_mbi", "us_medicare_hicn", "fr_nne", "be_eid_card_number"):
        assert entity_id in government.MIN_AGES


def test_a_column_of_foreign_passports_keeps_the_format_of_its_first_row():
    """A column whose first row has a number without a known shape takes that format for every row (such a number shows no state); a
    column that starts with a Dutch passport holds only persons of that origin."""
    rng = random.Random(16)
    assert {makers.make("identity_document_number_foreign", rng, adult_context(rng, "DE", "table", values=nationality(word))).format[:7]
            for word in ("syrisch", "niederländisch", "polnisch")} == {"generic"}  # the generic identity number shows no state
    for entity_id in ("passport_other_country",):
        generic = makers.make(entity_id, rng, adult_context(rng, "DE", "table", values=nationality("syrisch")))
        dutch = makers.make(entity_id, rng, adult_context(rng, "DE", "table", values=nationality("niederländisch")))
        assert generic.format.startswith("generic") and dutch.format.startswith("NL")
        for sheet in (nationality("niederländisch"), nationality("polnisch"), nationality("türkisch"), {}):
            row = adult_context(rng, "DE", "table", values=sheet, column={entity_id: generic})
            assert makers.make(entity_id, rng, row).format == generic.format
        with pytest.raises(Unfit):
            makers.make(entity_id, rng, adult_context(rng, "DE", "table", values=nationality("türkisch"), column={entity_id: dutch}))
        assert makers.make(entity_id, rng, adult_context(rng, "DE", "table", values=nationality("NLD"), column={entity_id: dutch})).format == dutch.format


def test_an_argentine_dni_follows_the_year_of_birth():
    """Sheet reading of round 4: the DNI 43.421.842 for a man born in 1985 (a number of about 2001); all 5 DNIs of the plan were more than
    6 million from the numbers of their birth year. The number is given in the order of the births."""
    rng = random.Random(8)
    for year, expected in ((1962, 15_500_000), (1985, 31_500_000), (2005, 46_000_000), (1940, 10_200_000)):  # 8 digits also for the oldest
        numbers = []
        for _ in range(300):
            person = a_person(rng, "AR")
            numbers.append(government._ar_dni(Person(person.given, person.family, person.sex, datetime.date(year, 6, 30), person.birth_place)))
        nationals = [number for number in numbers if number < 92_000_000]
        assert len(nationals) >= 250 and all(abs(number - expected) <= 1_500_000 for number in nationals), (year, min(nationals), max(nationals))
        assert all(92_000_000 <= number <= 95_999_999 for number in numbers if number not in nationals)
    assert [year for year, _ in government.AR_DNI_BY_BIRTH] == sorted(year for year, _ in government.AR_DNI_BY_BIRTH)


# ---------- build round 5 (label space v2, change S12): generic numbers, identity numbers of a country of origin, identity scans ----------

# The entity types that package makers-ids added. Their field labels come with the label run of the lead; until then the fixture
# `test_labels` gives labels to the tests of this section (rule C11 of the build), and tests/test_joint_makers_ids.py reads the real ones.
ROUND_5 = ("tax_id_other_country", "social_security_number_other_country", "residence_permit_other_country", "driving_licence_es", "driving_licence_co",
           "cl_rut", "pe_dni", "ec_cedula", "uy_ci", "ve_ci", "py_ci", "nl_bsn", "pl_pesel", "in_aadhaar", "us_state_id_card_number",
           "tachograph_driver_card_number")
ROUND_5_PLANNED = {"driving_licence_ar": "the number of the licence is not confirmed to be the DNI",
                   "sponsorship_or_application_reference": "no shape has a source"}
# language -> (a label in words, a short label, a key of a data export) around the name of the number
LABEL_FORMS = {"en": ("{} number", "{} no.", "{}_number"), "fr": ("Numéro de {}", "N° {}", "num_{}"), "es": ("Número de {}", "N.º {}", "num_{}"),
               "de": ("{}-Nummer", "{}-Nr.", "{}_nr"), "it": ("Numero {}", "N. {}", "num_{}"), "pt": ("Número de {}", "N.º {}", "num_{}")}
LABEL_NAMES = {
    "tax_id_other_country": "TIN", "social_security_number_other_country": "INS", "residence_permit_other_country": "ARC", "driving_licence_es": "permiso",
    "driving_licence_co": "licencia", "cl_rut": "RUT", "pe_dni": "DNI Perú", "ec_cedula": "cédula Ecuador", "uy_ci": "cédula Uruguay", "ve_ci": "cédula Venezuela",
    "py_ci": "cédula Paraguay", "nl_bsn": "BSN", "pl_pesel": "PESEL", "in_aadhaar": "Aadhaar", "us_state_id_card_number": "State ID",
    "tachograph_driver_card_number": "tacho",
}
LABEL_CACHES = (government._labelled, government._labels, government._english_labels, common.english_labels, common._english_keys, common._key_vocabulary,
                common.shown_labels)


def labels_for_test(entity_id: str, language: str, names: dict[str, str] = LABEL_NAMES) -> list[str]:
    name = names[entity_id]
    return [form.format(common.ascii_lower(name).replace(" ", "_") if form.islower() or "_" in form else name) for form in LABEL_FORMS[language]]


@pytest.fixture
def test_labels():
    """Field labels for the entity types of ROUND_5 that the label lists do not hold yet, in every country of the type."""
    real = common._type_labels

    @functools.cache
    def with_test_labels(language: str) -> dict:
        lists = dict(real(language))
        for entity_id in ROUND_5:
            countries = [country for country in taxonomy.LANGUAGE_COUNTRIES[language] if country in (taxonomy.ENTITY[entity_id].countries or taxonomy.COUNTRY_KEYS)]
            if countries and entity_id not in lists:
                lists[entity_id] = {country: labels_for_test(entity_id, language) for country in countries}
        return lists

    common._type_labels = with_test_labels
    for cache in LABEL_CACHES:
        cache.cache_clear()
    yield
    common._type_labels = real
    for cache in LABEL_CACHES:
        cache.cache_clear()


@pytest.fixture
def no_labels_of_round_5():
    """The label lists as they were before the label run of round 5: without the entity types of ROUND_5 and HEALTH_ROUND_5."""
    real = common._type_labels

    @functools.cache
    def without_round_5(language: str) -> dict:
        return {entity_id: lists for entity_id, lists in real(language).items() if entity_id not in (*ROUND_5, *HEALTH_ROUND_5)}

    common._type_labels = without_round_5
    for cache in LABEL_CACHES:
        cache.cache_clear()
    yield
    common._type_labels = real
    for cache in LABEL_CACHES:
        cache.cache_clear()


VERHOEFF_D = ((0, 1, 2, 3, 4, 5, 6, 7, 8, 9), (1, 2, 3, 4, 0, 6, 7, 8, 9, 5), (2, 3, 4, 0, 1, 7, 8, 9, 5, 6), (3, 4, 0, 1, 2, 8, 9, 5, 6, 7), (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
              (5, 9, 8, 7, 6, 0, 4, 3, 2, 1), (6, 5, 9, 8, 7, 1, 0, 4, 3, 2), (7, 6, 5, 9, 8, 2, 1, 0, 4, 3), (8, 7, 6, 5, 9, 3, 2, 1, 0, 4), (9, 8, 7, 6, 5, 4, 3, 2, 1, 0))
VERHOEFF_P = ((0, 1, 2, 3, 4, 5, 6, 7, 8, 9), (1, 5, 7, 6, 2, 8, 3, 0, 9, 4), (5, 8, 0, 3, 7, 9, 6, 1, 4, 2), (8, 9, 1, 6, 0, 4, 3, 5, 2, 7), (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
              (4, 2, 8, 6, 5, 7, 3, 9, 0, 1), (2, 7, 9, 3, 8, 0, 6, 4, 1, 5), (7, 0, 4, 6, 9, 1, 3, 2, 5, 8))


def verhoeff(text: str) -> bool:
    """The Verhoeff check of a number with its check digit at the end (written from the public tables of the algorithm)."""
    check = 0
    for index, digit in enumerate(reversed(digits(text))):
        check = VERHOEFF_D[check][VERHOEFF_P[index % 8][digit]]
    return check == 0


def chilean_rut(text: str) -> bool:
    value = alnum(text)
    total = sum(int(char) * (2 + index % 6) for index, char in enumerate(reversed(value[:-1])))
    return "0123456789K"[-total % 11] == value[-1]


def ecuadorian_cedula(text: str) -> bool:
    value = digits(text)
    return len(value) == 10 and 1 <= value[0] * 10 + value[1] <= 24 and value[2] < 6 and -digit_sums(value[:9], [2, 1] * 4 + [2]) % 10 == value[9]


def uruguayan_ci(text: str) -> bool:
    value = digits(text)
    return len(value) == 8 and -weighted(value[:7], [2, 9, 8, 7, 6, 3, 4]) % 10 == value[7]


def dutch_bsn(text: str) -> bool:
    value = digits(text)
    return len(value) == 9 and weighted(value, [9, 8, 7, 6, 5, 4, 3, 2, -1]) % 11 == 0


def polish_pesel(text: str) -> bool:
    value = digits(text)
    return len(value) == 11 and -weighted(value[:10], [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]) % 10 == value[10]


def aadhaar(text: str) -> bool:
    return len(digits(text)) == 12 and digits(text)[0] >= 2 and verhoeff(text)


# entity type -> (its check function, a public test value of the scheme that the function accepts, a value with one wrong digit)
ROUND_5_CHECKS = {
    "cl_rut": (chilean_rut, "30.686.957-4", "30.686.957-5"), "ec_cedula": (ecuadorian_cedula, "1710034065", "1710034066"),
    "uy_ci": (uruguayan_ci, "1.234.567-2", "1.234.567-3"), "nl_bsn": (dutch_bsn, "111222333", "111222334"),
    "pl_pesel": (polish_pesel, "44051401359", "44051401358"), "in_aadhaar": (aadhaar, "4829 1756 0383", "4829 1756 0384"),
    "driving_licence_es": (lambda text: text[8] == government.dni_letter(int(text[:8])), "48291756J", "48291756K"),
}
# entity type -> start of a format description ("" is every format) -> regular expression of the whole value
ROUND_5_SHAPES = {
    "tax_id_other_country": {"digits": r"[1-9]\d{9,11}", "letters and digits": r"(?=.*[A-Z])(?=.*\d)[A-Z0-9]{10,12}"},
    "social_security_number_other_country": {"digits": r"[1-9]\d{9,11}", "letters and digits": r"(?=.*[A-Z])(?=.*\d)[A-Z0-9]{10,12}"},
    "residence_permit_other_country": {"2 letters": r"[A-Z]{2}\d{7}", "9 letters": r"[A-Z0-9]{9}"},
    "driving_licence_es": {"": r"\d{8}[A-Z]"}, "driving_licence_co": {"with dots": r"\d{2}\.\d{3}\.\d{3}|1\.\d{3}\.\d{3}\.\d{3}", "plain": r"\d{8}|1\d{9}"},
    "cl_rut": {"with dots": r"\d{1,2}\.\d{3}\.\d{3}-[\dK]", "plain": r"\d{7,8}-[\dK]"}, "pe_dni": {"": r"\d{8}"},
    "ec_cedula": {"10 digits": r"\d{10}", "with a hyphen": r"\d{9}-\d"}, "uy_ci": {"with dots": r"\d\.\d{3}\.\d{3}-\d", "plain": r"\d{8}"},
    "ve_ci": {"V and the number": r"V-\d{1,2}\.\d{3}\.\d{3}", "V and the plain": r"V\d{7,8}"}, "py_ci": {"with dots": r"(\d\.)?\d{3}\.\d{3}", "plain": r"\d{6,7}"},
    "nl_bsn": {"": r"\d{9}"}, "pl_pesel": {"": r"\d{11}"}, "in_aadhaar": {"12 digits": r"[2-9]\d{3} \d{4} \d{4}", "plain": r"[2-9]\d{11}"},
    "us_state_id_card_number": {"Texas": r"[0-3]\d{7}", "New York": r"\d{3} \d{3} \d{3}|\d{9}"},
    "tachograph_driver_card_number": {"": r"(?=.*[A-Z])[A-Z0-9]{14}[0-3]{2}"},
}
ROUND_5_DRAWS = 1000


def round_5_countries(entity_id: str) -> tuple[str, ...]:
    return taxonomy.ENTITY[entity_id].countries or taxonomy.COUNTRY_KEYS


def test_the_types_of_round_5_are_ready_or_planned_with_a_reason():
    assert {entity_id: taxonomy.status(entity_id) for entity_id in ROUND_5_PLANNED} == dict.fromkeys(ROUND_5_PLANNED, "planned")
    assert all("UNVERIFIED" in taxonomy.ENTITY[entity_id].notes and entity_id not in makers.MAKERS for entity_id in ROUND_5_PLANNED)
    shape_only = {"tax_id_other_country", "social_security_number_other_country", "residence_permit_other_country", "ve_ci", "py_ci", "us_state_id_card_number",
                  "tachograph_driver_card_number"}
    assert {entity_id for entity_id in ROUND_5 if taxonomy.status(entity_id) == "shape_only"} == shape_only
    assert {entity_id for entity_id in ROUND_5 if taxonomy.status(entity_id) == "ready"} == set(ROUND_5) - shape_only
    assert all(makers.MAKERS[entity_id].__module__ == government.__name__ for entity_id in ROUND_5)
    classes = {name: {entity_id for entity_id in (*ROUND_5, *ROUND_5_PLANNED) if taxonomy.ENTITY[entity_id].label_class == name} for name in SCOPE}
    assert classes["TAX_ID"] == {"tax_id_other_country"} and classes["SOCIAL_SECURITY_NUMBER"] == {"social_security_number_other_country"}
    assert classes["RESIDENCE_PERMIT"] == {"residence_permit_other_country", "sponsorship_or_application_reference"}
    assert classes["DRIVING_LICENCE_NUMBER"] == {"driving_licence_es", "driving_licence_ar", "driving_licence_co", "tachograph_driver_card_number"}
    assert len(classes["NATIONAL_ID"]) == 10 and not classes["PASSPORT_NUMBER"] | classes["HEALTH_ID"] | classes["PROFESSIONAL_LICENCE"]
    # the Dutch and the Polish number left the generic type: each is a type with its real check now
    assert [taxonomy.description_of(form) for form in taxonomy.ENTITY["identity_document_number_foreign"].formats] == ["generic field"]
    # a generic type has a format for every project country and names no country and no language
    for entity_id in ("tax_id_other_country", "social_security_number_other_country", "residence_permit_other_country"):
        assert all(len(taxonomy.formats_for(entity_id, country, LANGUAGE[country])) == 2 for country in taxonomy.COUNTRY_KEYS), entity_id
        assert taxonomy.ENTITY[entity_id].evidence == "cue" and "D43" in taxonomy.SHAPE_ONLY_TYPES[entity_id]


@pytest.mark.parametrize("entity_id", sorted(ROUND_5_CHECKS))
def test_a_check_function_of_round_5_takes_the_true_example_and_refuses_a_wrong_value(entity_id):
    check, public, wrong = ROUND_5_CHECKS[entity_id]
    assert check(public) and not check(wrong)
    examples = [taxonomy.spans_of(form)[0] for form in taxonomy.verified_formats(entity_id)]
    assert examples and all(check(example) for example in examples), examples
    assert not check(examples[0][:-1] + ("0" if examples[0][-1] != "0" else "1"))  # another last character


def test_without_field_labels_a_type_of_round_5_is_not_served(no_labels_of_round_5):
    """Rule C11: a type whose labels the label run has not made yet is served nowhere, and make() raises for it. Every type has labels
    since the label run of wave 3 (the loop ran over no type then): the fixture takes them away."""
    rng = random.Random(0)
    for entity_id in ROUND_5:
        country = round_5_countries(entity_id)[0]
        assert not makers.serves(entity_id, country, LANGUAGE[country])
        with pytest.raises(ValueError, match="not served"):
            makers.make(entity_id, rng, a_context(rng, country))


@pytest.mark.parametrize("entity_id", ROUND_5)
def test_1000_draws_of_a_type_of_round_5_on_prose_and_field_layouts(entity_id, test_labels):
    """Every draw has a format of the taxonomy, the shape of that format, the check digit of the scheme and a field label of the type as its
    cue: on a prose layout too, because every type of round 5 has the evidence "cue"."""
    entity_type, countries = taxonomy.ENTITY[entity_id], round_5_countries(entity_id)
    assert entity_type.evidence == "cue" and all(makers.serves(entity_id, country, LANGUAGE[country]) for country in countries)
    check = ROUND_5_CHECKS.get(entity_id, (None,))[0]
    for layout in LAYOUTS:
        rng, found, seen = random.Random(f"round 5 {entity_id} {layout}"), Counter(), set()
        for index in range(ROUND_5_DRAWS):
            country = countries[index % len(countries)]
            context = a_context(rng, country, layout, entity_id=entity_id)
            try:
                made = makers.make(entity_id, rng, context)
            except Unfit:
                assert entity_id == "driving_licence_es"  # a person with a NIF without DNI
                found["Unfit"] += 1
                continue
            assert made.format in formats_of(entity_id, country) and made.text == made.value and not made.parts and not made.insert, made
            shapes = ROUND_5_SHAPES[entity_id]
            start = max((key for key in shapes if made.format.startswith(key)), key=len)
            assert re.fullmatch(shapes[start], made.value), made
            assert check is None or check(made.value), made
            assert made.cue in labels_of_test(entity_id, country) and (layout != "prose" or not re.fullmatch(r"[a-z0-9_]+", made.cue)), made
            found[made.format] += 1
            seen.add(made.value)
        assert set(found) - {"Unfit"} == {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)}, found
        assert found["Unfit"] < 0.15 * ROUND_5_DRAWS and len(seen) > 0.9 * (ROUND_5_DRAWS - found["Unfit"]), (layout, found, len(seen))


def labels_of_test(entity_id: str, country: str) -> set[str]:
    return set(field_labels(entity_id, LANGUAGE[country], country))


def test_a_number_of_round_5_agrees_with_the_person(test_labels):
    """A PESEL holds the birth date and the sex of the person; the Spanish and the Colombian licence have the identity number of the holder;
    a Chilean number follows the year of birth; one person has one such number."""
    rng = random.Random(51)
    for _ in range(300):
        context = a_context(rng, "DE", "form")
        person, pesel = context.person, makers.make("pl_pesel", rng, context).value
        month = person.birth.month + (20 if person.birth.year >= 2000 else 0)
        assert pesel[:6] == f"{person.birth:%y}{month:02d}{person.birth:%d}" and int(pesel[9]) % 2 == (person.sex == "M")
        spanish = a_context(rng, "ES", "form", entity_id="driving_licence_es")
        if government._es_nif(spanish.person)[0] not in "KLM":
            assert makers.make("driving_licence_es", rng, spanish).value == government._es_nif(spanish.person)
        colombian = a_context(rng, "CO", "form", entity_id="driving_licence_co")
        assert int(alnum(makers.make("driving_licence_co", rng, colombian).value)) == government._co_cedula(colombian.person)
        chilean = a_context(rng, "AR", "form")
        first, second = (alnum(makers.make("cl_rut", random.Random(seed), chilean).value) for seed in (1, 2))
        assert first == second  # one person, one number
    for year, expected in ((1962, 9_000_000), (1985, 15_500_000), (2005, 21_500_000)):
        person = a_person(rng, "ES")
        numbers = [int(alnum(makers.make("cl_rut", rng, a_context(rng, "ES", person=Person(given, person.family, "F", datetime.date(year, 6, 30), person.birth_place))).value)[:-1])
                   for given in POOLS["ES"]["given_female"][:60]]
        assert all(abs(number - expected) <= 1_500_000 for number in numbers), (year, min(numbers), max(numbers))
    assert government.MIN_AGES["tachograph_driver_card_number"] == government.ADULT and government.MIN_AGES["driving_licence_es"] == government.DRIVING_AGE


def test_one_person_holds_one_number_of_a_role_in_round_5():
    """The role tables: a Spanish licence number or the DNI in its place, a state identification card or a driver license, one identity number of
    the country of origin, one residence permit."""
    for country, licence, identity in (("ES", "driving_licence_es", "es_dni"), ("CO", "driving_licence_co", "co_cedula")):
        assert taxonomy.COUNTRY_COVERAGE[country]["driving_licence"] == (identity, licence)
        rental = taxonomy.exclusive_types("travel_car_rental", country)
        assert identity in rental[licence] and licence in rental[identity]
        assert licence in taxonomy.DOCUMENT["travel_car_rental"].entity_types and licence in taxonomy.DOCUMENT["insurance_accident_statement"].entity_types
    kyc = taxonomy.exclusive_types("banking_kyc_form", "US")
    assert "driving_licence_us" in kyc["us_state_id_card_number"] and "us_state_id_card_number" in kyc["driving_licence_us"]
    origin_numbers = set(government.ORIGIN_TYPES)
    hotel = taxonomy.exclusive_types("travel_hotel_registration", "ES")
    for entity_id in origin_numbers:
        assert (origin_numbers | {"identity_document_number_foreign", "phone_other_country", "iban_other_country"}) - {entity_id} <= hotel[entity_id], entity_id
        assert "passport_other_country" not in hotel[entity_id]  # an application names the passport and the identity number of one country
    permit = taxonomy.exclusive_types("immigration_right_to_work_check", "FR")
    assert "fr_numero_etranger" in permit["residence_permit_other_country"] and "residence_permit_other_country" in permit["fr_numero_etranger"]
    # every type of round 5 stands in a document type that fits it
    for entity_id in (*ROUND_5, *ROUND_5_PLANNED):
        listing = [document.id for document in taxonomy.DOCUMENT_TYPES if entity_id in document.entity_types]
        assert listing and not any(taxonomy.DOCUMENT[document_id].no_person for document_id in listing), entity_id


def test_a_number_of_a_country_of_origin_agrees_with_the_nationality(test_labels):
    """One origin of a foreigner: the identity number of a state is made for a person of that state only, it says "foreigner", and the
    nationality that is made after it names the same state."""
    rng = random.Random(52)
    assert set(government.ORIGIN_TYPES.values()) <= set(government.NATIONALITY_WORDS)
    assert set(government.ORIGIN_TYPES) == {entity_id for entity_id in ROUND_5 if taxonomy.ENTITY[entity_id].label_class == "NATIONAL_ID"} - {"us_state_id_card_number"}
    words = {"CHL": "chilena", "PER": "peruana", "ECU": "ecuatoriana", "URY": "uruguaya", "VEN": "venezolana", "PRY": "paraguaya", "NLD": "Dutch", "POL": "Polish",
             "IND": "Indian"}
    for entity_id, state in government.ORIGIN_TYPES.items():
        country = round_5_countries(entity_id)[0]
        for _ in range(40):
            context = adult_context(rng, country, "form")
            made = makers.make(entity_id, rng, context)
            assert government.status_of(entity_id, made) == government.FOREIGNER
            with_number = dataclasses.replace(context, values={entity_id: made})
            assert government.origin_state(with_number) == government.origin_shown(with_number) == state
            assert makers.make(entity_id, rng, dataclasses.replace(context, values=nationality(words[state]))).value
            other = next(word for other_state, word in words.items() if other_state != state)
            for sheet in (nationality(other), nationality("bhoutanaise")):
                with pytest.raises(Unfit, match="state of origin"):
                    makers.make(entity_id, rng, dataclasses.replace(context, values=sheet))
            with pytest.raises(Unfit, match="state of origin"):  # the nationality of the state of the document
                makers.make(entity_id, rng, dataclasses.replace(context, values=nationality(government.HOME_STATES[country])))
            citizen = NATIONAL_NUMBERS.get(country)
            if citizen:
                with pytest.raises(Unfit, match="whose sheet says national"):
                    makers.make(entity_id, rng, dataclasses.replace(context, values={citizen: makers.make(citizen, rng, context)}))
            another = next(other_id for other_id in government.ORIGIN_TYPES if other_id != entity_id and country in round_5_countries(other_id))
            with pytest.raises(Unfit, match="state of origin"):
                makers.make(another, rng, with_number)
            # the passport of the same person names no other state, and the nationality of the sheet is the one of the number
            assert makers.make("passport_other_country", rng, with_number).format.startswith("NL" if state == "NLD" else "generic")
            document = "banking_kyc_form"
            named = makers.make("nationality_or_citizenship", rng, dataclasses.replace(with_number, document_type=document))
            assert government.state_named(named.value) == state, (entity_id, named.value)
    assert government.origin_shown(adult_context(rng, "FR", "form")) is None
    assert "nationality_or_citizenship" not in makers.AFTER.get("cl_rut", ()) and "identity_document_number_foreign" not in makers.AFTER


SCANS = ("immigration_passport_scan", "immigration_id_card_scan")


def test_an_identity_scan_shows_a_national_and_the_visa_zone_stands_on_the_visa_page(test_labels):
    """D20 for identity scans (wide_pilot4: a Spanish passport scan with 'nacionalidad argentina' and a visa zone, an Austrian identity card
    with 'Staatsangehörigkeit: britisch'). On both scan types the nationality is the one of the state of the sheet and no number of a
    foreigner is made; the zone of a visa stands on the visa page in the passport of a foreigner."""
    assert government.NATIONAL_SCANS == frozenset(SCANS) and government.ZONE_DOCUMENTS["visa"] == frozenset({"immigration_visa_page_scan"})
    passport_scan, visa_page = taxonomy.DOCUMENT["immigration_passport_scan"], taxonomy.DOCUMENT["immigration_visa_page_scan"]
    assert not {"mrz_td2_or_visa", "passport_other_country"} & (set(passport_scan.entity_types) | set(taxonomy.CORE_TYPES["immigration_passport_scan"]))
    assert {"mrz_td2_or_visa", "passport_other_country", "visa_number", "nationality_or_citizenship", "date_of_issue_or_expiry", "person_full_name",
            "date_of_birth_numeric"} <= set(visa_page.entity_types)
    assert visa_page.layout == "ocr_scan" and "US" not in visa_page.countries and len(visa_page.countries) == len(taxonomy.COUNTRY_KEYS) - 1
    assert taxonomy.CORE_TYPES["immigration_visa_page_scan"] == ("mrz_td2_or_visa",) and "immigration_visa_page_scan" in taxonomy.CARD_DOCUMENTS
    assert government.FOREIGNER_ROLE.search(taxonomy.SCENE["immigration_visa_page_scan"].main_person)
    rng = random.Random(53)
    for country in taxonomy.COUNTRY_KEYS:
        state = government.HOME_STATES[country]
        for document in SCANS:
            for _ in range(60):
                context = adult_context(rng, country, "ocr_scan", document_type=document)
                assert government.status_shown(context) == (government.NATIONAL, "document type")
                assert government.state_named(makers.make("nationality_or_citizenship", rng, context).value) == state, (country, document)
                if country != "US":
                    try:
                        zone = makers.make("mrz_td2_or_visa", rng, context)
                    except Unfit:
                        continue
                    assert (country, document) == ("FR", "immigration_id_card_scan") and zone.format.startswith("FR identity card"), (country, document, zone.format)
        if country == "US":
            continue
        role = taxonomy.SCENE["immigration_visa_page_scan"].main_person
        for _ in range(40):
            context = adult_context(rng, country, "ocr_scan", document_type="immigration_visa_page_scan", role=role)
            assert government.status_shown(context) == (government.FOREIGNER, "role")
            named = makers.make("nationality_or_citizenship", rng, context)
            origin = government.state_named(named.value)
            assert origin != state
            sheet = dataclasses.replace(context, values={"nationality_or_citizenship": named})
            if not origin:
                with pytest.raises(Unfit, match="names no state"):
                    makers.make("mrz_td2_or_visa", rng, sheet)
                continue
            first, second = lines_of(makers.make("mrz_td2_or_visa", rng, sheet))
            assert first.startswith(f"V<{government.STATES[country]}") and second[10:13].replace("D<<", "DEU") == origin
    # a number of a foreigner is not made on the scan of an identity card of the country
    spanish = adult_context(rng, "ES", "ocr_scan", document_type="immigration_id_card_scan")
    with pytest.raises(Unfit, match=r"whose sheet says national \(document type\)"):
        makers.make("es_nie", rng, spanish)
    assert makers.make("es_dni", rng, spanish).value


# ---------- fix round of wave 2 ----------

def test_a_uruguayan_and_a_venezuelan_number_follow_the_year_of_birth(test_labels):
    """Wave 2 review: "V-23.683.729" for a birth in 1946, "V-11.905.534" for a birth in 2003 and "6.945.673-1" for a birth in 1971. The
    number of an older person is lower, and one person has one number."""
    rng = random.Random(54)
    person = a_person(rng, "ES")
    for entity_id, by_birth, expected in (("ve_ci", government.VE_CI_BY_BIRTH, {1946: 3_050_000, 1971: 10_700_000, 2003: 29_400_000}),
                                          ("uy_ci", government.UY_CI_BY_BIRTH, {1946: 1_270_000, 1971: 2_100_000, 2003: 5_100_000})):
        assert [year for year, _ in by_birth] == sorted(year for year, _ in by_birth) and [number for _, number in by_birth] == sorted(number for _, number in by_birth)
        medians = []
        for year, near in expected.items():
            numbers = []
            for given in POOLS["ES"]["given_female"][:60]:
                context = a_context(rng, "ES", "form", person=Person(given, person.family, "F", datetime.date(year, 6, 30), person.birth_place))
                first, second = (makers.make(entity_id, random.Random(seed), context).value for seed in (1, 2))
                numbers.append(int(digits_of_number(entity_id, first)))
                assert numbers[-1] == int(digits_of_number(entity_id, second))  # one person, one number
            assert all(abs(number - near) <= 700_000 for number in numbers), (entity_id, year, min(numbers), max(numbers))
            medians.append(sorted(numbers)[len(numbers) // 2])
        assert medians == sorted(medians) and len(set(numbers)) > 50, (entity_id, medians)
    # 7 digits and the check digit for every person, and "V" with 7 or 8 digits
    assert all(uruguayan_ci(made.value) and 1_000_000 <= int(digits_of_number("uy_ci", made.value)) < 7_000_000 for _, made in draws("uy_ci", "AR", "form"))
    assert all(1_000_000 <= int(digits_of_number("ve_ci", made.value)) < 40_000_000 for _, made in draws("ve_ci", "CO", "form"))


def digits_of_number(entity_id: str, value: str) -> str:
    """The digits of the number itself: without the check digit of a Uruguayan cédula."""
    return "".join(str(digit) for digit in digits(value))[:-1 if entity_id == "uy_ci" else None]


@pytest.mark.parametrize("entity_id", sorted(government.ENGLISH_LABELS_OF))
def test_a_cedula_of_a_country_of_origin_has_a_key_in_a_file_with_english_keys(entity_id, test_labels):
    """After the label run 149 of 449 draws of ec_cedula were Unfit ("no field label fits the key language"): the Spanish labels of the four
    cédula types hold no short name that is a key in every language. In a file with English keys the number stands under an English key of
    the identity number of another country, never under a key with a Spanish word; a file with Spanish keys keeps the keys of the type."""
    english = {makers.labels_in_style([label], style)[0] for label in common.english_labels("identity_document_number_foreign") for style in ("snake", "camel")}
    assert not common.english_labels(entity_id) and english
    for style in ("snake", "camel"):
        rng = random.Random(f"english keys {entity_id} {style}")
        for country in round_5_countries(entity_id):
            cues = {makers.make(entity_id, rng, adult_context(rng, country, "json", label_style=style, english_keys=True)).cue for _ in range(40)}
            assert cues and cues <= english and all(common.key_language(cue, "es") != "es" for cue in cues), (country, style, cues)
            local = {makers.make(entity_id, rng, adult_context(rng, country, "json", label_style=style)).cue for _ in range(40)}
            assert local and not local & english, (country, style, local)
    for entity_id_with_a_short_name, key in (("cl_rut", "ru[nt]"), ("pe_dni", "dni")):  # the short name of the number stays the key
        made = makers.make(entity_id_with_a_short_name, rng, adult_context(rng, "ES", "json", label_style="snake", english_keys=True))
        assert re.fullmatch(key, made.cue), made.cue


def test_a_visa_page_names_no_national_of_a_state_of_free_movement(test_labels):
    """Wave 2 review: 6 of 55 visa pages of a Schengen state showed a national of the European Union or of EFTA in the zone (BE/LUX, AT/IRL,
    CH_DE/BGR, IT/POL). Such a person needs no visa: on the visa page of a state of FREE_MOVEMENT the nationality, the state of origin of
    the person and the zone name another state, and the Dutch and the Polish number are Unfit. Elsewhere nothing changes."""
    free = government.FREE_MOVEMENT
    assert len(free) == 31 and {"FRA", "DEU", "CHE", "IRL", "ISL", "BGR", "LUX", "POL", "NLD"} <= free and not {"GBR", "USA", "TUR", "UKR", "SRB"} & free
    page, role = "immigration_visa_page_scan", taxonomy.SCENE["immigration_visa_page_scan"].main_person
    rng, named_free = random.Random(55), Counter()
    for country in taxonomy.DOCUMENT[page].countries:
        home_is_free = government.HOME_STATES[country] in free
        for _ in range(150):
            context = adult_context(rng, country, "ocr_scan", document_type=page, role=role)
            origin = government.state_named(makers.make("nationality_or_citizenship", rng, context).value)
            drawn = government.origin_state(context)
            named_free[country] += (origin in free) + (drawn in free)
            assert not home_is_free or not {origin, drawn} & free, (country, origin, drawn)
            assert lines_of(makers.make("mrz_td2_or_visa", rng, context))[1][10:13].replace("D<<", "DEU") == drawn
        # a nationality that the sheet got in another way: the zone is not made
        dutch = dataclasses.replace(context, values=nationality("NLD"))
        if home_is_free:
            with pytest.raises(Unfit, match="holds no visa"):
                makers.make("mrz_td2_or_visa", rng, dutch)
        else:
            assert lines_of(makers.make("mrz_td2_or_visa", rng, dutch))[1][10:13] == "NLD"
    assert all(named_free[country] == 0 for country in ("FR", "BE", "CH_DE", "ES", "DE", "AT", "IT", "PT", "IE")) and named_free["GB"] > 20 and named_free["BR"] > 20
    # the number of a Dutch or a Polish person on a visa page of Germany; on a German hotel registration it is made
    for entity_id in ("nl_bsn", "pl_pesel"):
        with pytest.raises(Unfit, match="holds no visa"):
            makers.make(entity_id, rng, adult_context(rng, "DE", "ocr_scan", document_type=page, role=role))
        assert makers.make(entity_id, rng, adult_context(rng, "DE", "form", document_type="travel_hotel_registration")).value
        assert makers.make(entity_id, rng, adult_context(rng, "GB", "ocr_scan", document_type=page, role=role)).value
    # outside a visa page a foreigner of a state of free movement is drawn as before
    states = Counter(government.origin_state(adult_context(rng, "DE", "form", document_type="travel_hotel_registration")) for _ in range(400))
    assert sum(count for state, count in states.items() if state in free) > 100


# ---------- build round 5, package health-ids: the numbers of one patient, the id of a patient record, the health numbers of change S10 ----------

# The entity types of package health-ids that have a maker; the types without a made value, with the reason.
HEALTH_ROUND_5 = ("order_accession_specimen_or_report_number", "prescription_number", "imaging_study_identifier", "patient_billing_account_number",
                  "health_authorisation_or_referral_number", "vaccination_certificate_identifier", "fhir_patient_reference_id", "health_id_other_country",
                  "ar_obra_social_affiliate_number", "donor_or_transplant_registry_number", "disability_card_number")
HEALTH_SHAPE_ONLY = {"health_id_other_country", "ar_obra_social_affiliate_number", "donor_or_transplant_registry_number", "disability_card_number",
                     "vaccination_certificate_identifier"}
HEALTH_PLANNED = {
    "fr_carte_vitale_or_ins_number": "the number is the NIR: fr_nir", "be_mutualite_number": "no source gave a format",
    "at_ecard_number": "the front shows the SVNR and the back the European card: at_svnr, ehic_card_number",
    "mx_imss_issste_affiliate_number": "the number is the NSS: mx_nss", "co_eps_affiliate_number": "no source gave a format",
}
# The name of each number in its test labels (LABEL_FORMS). No name holds a word of one kind of number: such a label of a type whose
# kinds show in the number (government.NAMED_KINDS) stands over no number.
HEALTH_LABEL_NAMES = {
    "order_accession_specimen_or_report_number": "lab", "prescription_number": "Rx", "imaging_study_identifier": "study",
    "patient_billing_account_number": "patient account", "health_authorisation_or_referral_number": "request",
    "vaccination_certificate_identifier": "UVCI", "fhir_patient_reference_id": "patient", "health_id_other_country": "foreign health card",
    "ar_obra_social_affiliate_number": "afiliado PAMI", "donor_or_transplant_registry_number": "donor registry", "disability_card_number": "disability card",
    "healthcare_visit_number": "visit",
}
# English test labels that name one kind of number, or a number that the type does not hold (a claim, an invoice, a field without the patient).
HEALTH_KIND_LABELS = {
    "order_accession_specimen_or_report_number": ["Accession number", "Specimen number", "Lab order number", "Report number"],
    "imaging_study_identifier": ["Accession number", "Study Instance UID"],
    "health_authorisation_or_referral_number": ["Prior authorization number", "Referral number", "Claim authorization number", "Claim number"],
    "patient_billing_account_number": ["Invoice number"],
    "fhir_patient_reference_id": ["Subject reference", "Record ID", "subject_reference"],
}
UUID_V4 = r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
PATIENT_WORD = re.compile(r"patient|pacient|pazient|utente|doente", re.IGNORECASE)
CLAIM_WORD = re.compile(r"claim|sinistr|siniestro|reclam|schaden|leistungsfall|reembolso|remboursement", re.IGNORECASE)
# A German certificate identifier as it is written: no colons around the state, the issuer of 8 characters in front of some, 22 characters
# and always the check character (the three German certificates of the test data of the EU certificate project,
# https://github.com/eu-digital-green-certificates/dgc-testdata/tree/main/DE/2DCode/raw: files 1 to 4).
GERMAN_UVCI = r"URN:UVCI:01DE/([A-Z0-9]{8}/)?[A-Z0-9]{22}#[A-Z0-9]"
# entity type -> start of a format description ("" is every format) -> regular expression of the whole value
HEALTH_SHAPES = {
    "order_accession_specimen_or_report_number": {"accession": r"[LH]\d\d-0\d{6}|\d\d-LAB-00\d{5}", "specimen": r"S\d\d-[1-9]\d{3,4}", "order": r"[1-9]\d{7,8}",
                                                  "report": r"R-20\d\d-\d{6}"},
    "prescription_number": {"": r"[1-9]\d{6,8}"},
    "imaging_study_identifier": {"accession": r"\d\d-(CT|MR|US|XR|NM)-0\d{6}", "DICOM": r"2\.25\.[1-9]\d{38}"},
    "patient_billing_account_number": {"digits": r"[1-9]\d{7,11}", "letter": r"[HVAP][1-9]\d{8}"},
    "health_authorisation_or_referral_number": {"prior": r"PA-0\d{7}|AUTH[1-9]\d{7}|[1-9]\d{8}", "referral": r"RFL-[1-9]\d{5}|REF[1-9]\d{6}|[1-9]\d{7}"},
    "vaccination_certificate_identifier": {"": rf"URN:UVCI:01:(GB|IE|FR|BE|CH|ES|AT|IT|PT):([A-Z0-9]{{3,4}}/)?[A-Z0-9]{{11,20}}(#[A-Z0-9])?|{GERMAN_UVCI}"},
    "fhir_patient_reference_id": {"UUID": UUID_V4, "opaque": r"[a-z][a-z0-9]{11,23}"},
    "health_id_other_country": {"digits": r"[1-9]\d{8,11}", "letters and digits": r"(?=.*[A-Z])(?=.*\d)[A-Z0-9]{9,12}"},
    "ar_obra_social_affiliate_number": {"": r"[1-9]\d{11}0\d"},
    "donor_or_transplant_registry_number": {"digits": r"[1-9]\d{5,8}", "letters": r"[A-Z]{2}-?[1-9]\d{5,6}"},
    "disability_card_number": {"digits": r"[1-9]\d{7,9}", "letters": r"[A-Z]{1,2}[1-9]\d{7,8}"},
}


def dicom_uid(text: str) -> bool:
    """DICOM PS3.5 chapter 9 and section B.2: digits and dots, no component starts with 0 unless it is 0, 64 characters at most; the
    root 2.25 holds one number below 2 to the power 128."""
    parts = text.split(".")
    plain = len(text) <= 64 and len(parts) >= 2 and all(part.isdigit() and (part == "0" or part[0] != "0") for part in parts)
    return plain and (parts[:2] != ["2", "25"] or (len(parts) == 3 and int(parts[2]) < 2 ** 128))


def uvci(text: str) -> bool:
    """Annex III of Implementing Decision (EU) 2021/1073: URN:UVCI, the version 01, the two letters of the state and an opaque string of
    capital letters and digits whose parts a '/' separates; a checksum after '#' is no part of the identifier. Germany writes the state
    without colons and a '/' after it (GERMAN_UVCI)."""
    return re.fullmatch(r"URN:UVCI:01(:(?!DE)[A-Z]{2}:|DE/)[A-Z0-9]+(/[A-Z0-9]+)*", text) is not None


def printed_uvci(text: str) -> bool:
    """A certificate identifier as it is written: the identifier (uvci) and, in print, one '#' and one capital letter or digit after it."""
    identifier, sign, check = text.partition("#")
    return uvci(identifier) and (not sign or re.fullmatch(r"[A-Z0-9]", check) is not None)


# entity type -> (start of the format that the rule covers, the check function, a value that it refuses)
HEALTH_CHECKS = {
    "fhir_patient_reference_id": ("UUID", lambda text: re.fullmatch(UUID_V4, text) is not None, "3f2a9c1e-7b4d-1e8a-9c6f-1d2e3f4a5b6c"),
    "imaging_study_identifier": ("DICOM", dicom_uid, "2.25.0329800735698586629295641978511506172918"),
    "vaccination_certificate_identifier": ("", printed_uvci, "URN:UVCI:02:FR:t5dwtjys4zr8"),
}


@pytest.fixture
def health_labels():
    """Field labels for the entity types of HEALTH_ROUND_5 and for the number of a visit, in every country of the type, after the labels
    that the lists hold: test labels that fit every kind of the number, and in English the labels of HEALTH_KIND_LABELS."""
    real = common._type_labels

    @functools.cache
    def with_health_labels(language: str) -> dict:
        lists = dict(real(language))
        for entity_id in HEALTH_LABEL_NAMES:
            added = labels_for_test(entity_id, language, HEALTH_LABEL_NAMES) + (HEALTH_KIND_LABELS.get(entity_id, []) if language == "en" else [])
            countries = [country for country in taxonomy.LANGUAGE_COUNTRIES[language] if country in round_5_countries(entity_id)]
            if countries:
                lists[entity_id] = {country: [*lists.get(entity_id, {}).get(country, []), *added] for country in countries}
        return lists

    common._type_labels = with_health_labels
    for cache in LABEL_CACHES:
        cache.cache_clear()
    yield
    common._type_labels = real
    for cache in LABEL_CACHES:
        cache.cache_clear()


def test_the_health_types_of_round_5_are_ready_shape_only_or_planned_with_a_reason():
    statuses = {entity_id: taxonomy.status(entity_id) for entity_id in (*HEALTH_ROUND_5, *HEALTH_PLANNED)}
    assert {entity_id for entity_id, status in statuses.items() if status == "planned"} == set(HEALTH_PLANNED)
    assert {entity_id for entity_id, status in statuses.items() if status == "shape_only"} == HEALTH_SHAPE_ONLY
    assert all("UNVERIFIED" in taxonomy.ENTITY[entity_id].notes and entity_id not in makers.MAKERS for entity_id in HEALTH_PLANNED)
    assert all(makers.MAKERS[entity_id].__module__ == government.__name__ for entity_id in HEALTH_ROUND_5)
    assert all(taxonomy.ENTITY[entity_id].label_class == "HEALTH_ID" and taxonomy.ENTITY[entity_id].source == "sheet" for entity_id in statuses)
    # the generic number of another country and the two very small types have a free shape that only the cue shows (decision D43)
    for entity_id in ("health_id_other_country", "donor_or_transplant_registry_number", "disability_card_number"):
        assert taxonomy.ENTITY[entity_id].evidence == "cue" and "D43" in taxonomy.SHAPE_ONLY_TYPES[entity_id] and not taxonomy.ENTITY[entity_id].countries
        assert all(len(taxonomy.formats_for(entity_id, country, LANGUAGE[country])) == 2 for country in taxonomy.COUNTRY_KEYS), entity_id
    # a national type exists in its country only, and a certificate identifier in the states of the European certificate
    assert {entity_id: taxonomy.ENTITY[entity_id].countries for entity_id in statuses if taxonomy.ENTITY[entity_id].countries} == {
        "vaccination_certificate_identifier": taxonomy.SEPA, "ar_obra_social_affiliate_number": ("AR",), "fr_carte_vitale_or_ins_number": ("FR",),
        "be_mutualite_number": ("BE",), "at_ecard_number": ("AT",), "mx_imss_issste_affiliate_number": ("MX",), "co_eps_affiliate_number": ("CO",)}
    assert taxonomy.ENTITY["fhir_patient_reference_id"].match == "placed_occurrence" and taxonomy.ENTITY["fhir_patient_reference_id"].evidence == "cue"
    assert taxonomy.ENTITY["vaccination_certificate_identifier"].evidence == "shape"
    # every type stands in a document type with persons, and a claim number stays a case number (decision D34.3)
    for entity_id in statuses:
        listing = [document.id for document in taxonomy.DOCUMENT_TYPES if entity_id in document.entity_types]
        assert listing and not any(taxonomy.DOCUMENT[document_id].no_person for document_id in listing), entity_id
    assert taxonomy.ENTITY["insurance_claim_number"].label_class == "CASE_NUMBER"
    assert not any(CLAIM_WORD.search(form) for form in taxonomy.ENTITY["health_authorisation_or_referral_number"].formats)


@pytest.mark.parametrize("entity_id", sorted(HEALTH_CHECKS))
def test_a_check_function_of_a_health_scheme_takes_the_taxonomy_example_and_refuses_a_wrong_value(entity_id):
    start, check, wrong = HEALTH_CHECKS[entity_id]
    examples = [taxonomy.spans_of(form)[0] for form in taxonomy.verified_formats(entity_id) if taxonomy.description_of(form).startswith(start)]
    assert examples and all(check(example) for example in examples), examples
    assert not check(wrong) and not check(examples[0] + ".") and not check(examples[0].replace("-", "").replace(".", "").replace(":", ""))


def test_without_field_labels_a_health_type_of_round_5_is_not_served(no_labels_of_round_5):
    """Rule C11: a type whose labels the label run has not made yet is served nowhere, and make() raises for it. Every type has labels
    since the label run of wave 3 (the loop ran over no type then): the fixture takes them away."""
    rng = random.Random(0)
    for entity_id in HEALTH_ROUND_5:
        country = round_5_countries(entity_id)[0]
        assert not makers.serves(entity_id, country, LANGUAGE[country])
        with pytest.raises(ValueError, match="not served"):
            makers.make(entity_id, rng, a_context(rng, country))


@pytest.mark.parametrize("entity_id", HEALTH_ROUND_5)
def test_1000_draws_of_a_health_type_of_round_5_on_prose_and_field_layouts(entity_id, health_labels):
    """Every draw has a format of the taxonomy, the shape of that format and, where the scheme has one, its structure. On a field and a
    cell layout the cue is a field label of the type; on a prose layout too for a type with the evidence "cue". The id of a patient record
    stands in its carrier."""
    entity_type, countries = taxonomy.ENTITY[entity_id], round_5_countries(entity_id)
    assert all(makers.serves(entity_id, country, LANGUAGE[country]) for country in countries)
    start_of_check, check, _ = HEALTH_CHECKS.get(entity_id, ("", None, ""))
    in_syntax = entity_id in CARRIED_IN_SYNTAX
    for layout in LAYOUTS:
        rng, found, seen = random.Random(f"health round 5 {entity_id} {layout}"), Counter(), set()
        for index in range(ROUND_5_DRAWS):
            country = countries[index % len(countries)]
            made = makers.make(entity_id, rng, a_context(rng, country, layout, entity_id=entity_id))
            assert made.format in formats_of(entity_id, country) and not made.parts and not made.insert, made
            shapes = HEALTH_SHAPES[entity_id]
            assert re.fullmatch(shapes[max((key for key in shapes if made.format.startswith(key)), key=len)], made.value), made
            assert check is None or not made.format.startswith(start_of_check) or check(made.value), made
            if layout != "prose":
                assert made.cue in labels_of_test(entity_id, country) and made.text == (f"{made.cue}: {made.value}" if in_syntax else made.value), made
            elif in_syntax:
                assert made.text == made.cue + made.value + made.text[made.end:] and made.text[made.end:] in ("", '"'), made
                assert not re.fullmatch(r"[^:=]{1,60} ?[:=] ?", made.cue), made  # no line of a form in a running text
            else:
                assert made.text == made.value and (made.cue in labels_of_test(entity_id, country) if entity_type.evidence == "cue" else not made.cue), made
                assert not re.fullmatch(r"[a-z0-9_]+", made.cue), made
            found[made.format] += 1
            seen.add(made.value)
        formats = {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)}
        assert set(found) == ({name for name in formats if "under a key" in name} if in_syntax and layout != "prose" else formats), (layout, found)
        assert len(seen) > 0.9 * ROUND_5_DRAWS, (layout, len(seen))


def test_a_number_of_several_kinds_stands_under_a_label_of_its_kind(health_labels):
    """The labels of HEALTH_KIND_LABELS: an accession number never stands under "Specimen number", a study UID never under "Accession
    number", a referral number never under "Prior authorization number". A label that names an invoice is never used, and a label that
    names no kind ("lab number", "request number") stands over no number (review of wave 3)."""
    kinds = {
        "order_accession_specimen_or_report_number": {"Accession number": "accession", "Specimen number": "specimen", "Lab order number": "order",
                                                      "Report number": "report"},
        "imaging_study_identifier": {"Accession number": "accession", "Study Instance UID": "DICOM"},
        "health_authorisation_or_referral_number": {"Prior authorization number": "prior authorisation", "Referral number": "referral"},
    }
    assert set(kinds) == government.NAMED_KINDS
    for entity_id, starts in kinds.items():
        generic = set(labels_for_test(entity_id, "en", HEALTH_LABEL_NAMES))
        assert generic <= set(field_labels(entity_id, "en", "US"))
        for layout in LAYOUTS:
            made = [one for _, one in draws(entity_id, "US", layout, seed=7)]
            by_cue = {cue: {one.format for one in made if one.cue == cue} for cue in starts}
            assert all(formats and all(name.startswith(starts[cue]) for name in formats) for cue, formats in by_cue.items()), (entity_id, layout, by_cue)
            assert not [one for one in made if one.cue in generic], (entity_id, layout)
            assert {one.format for one in made} == formats_of(entity_id, "US"), (entity_id, layout)
    assert not any(one.cue == "Invoice number" for layout in LAYOUTS for _, one in draws("patient_billing_account_number", "US", layout, seed=7))
    assert "Invoice number" in field_labels("patient_billing_account_number", "en", "US")


def test_no_carrier_of_an_authorisation_or_referral_number_holds_a_claim_word(health_labels):
    """Decision D34.3: a claim number stays insurance_claim_number (CASE_NUMBER). No text and no cue of the HEALTH_ID type names a claim,
    also when the label lists hold such a label; and a document type holds the kind of number that it is about."""
    entity_id = "health_authorisation_or_referral_number"
    assert {"Claim authorization number", "Claim number"} <= set(field_labels(entity_id, "en", "US"))
    for country in taxonomy.COUNTRY_KEYS:
        for layout in LAYOUTS:
            made = [one for _, one in draws(entity_id, country, layout, seed=8)]
            assert len(made) == DRAWS and not [one for one in made if CLAIM_WORD.search(one.text) or CLAIM_WORD.search(one.cue)], (country, layout)
    assert all(CLAIM_WORD.search(word) for word in government.CLAIM_WORDS) and government.NUMBER_LABELS[entity_id]["-"] == government.CLAIM_WORDS
    rng = random.Random(56)
    for document, kind in (("pharmacy_prior_authorisation", "prior authorisation"), ("health_referral_letter", "referral")):
        formats = {makers.make(entity_id, rng, adult_context(rng, country, "form", document_type=document)).format for country in ("US", "FR", "DE", "BR") for _ in range(60)}
        assert formats == {kind}, (document, formats)
    both = {makers.make(entity_id, rng, adult_context(rng, "US", "form", document_type="health_patient_bill")).format for _ in range(60)}
    assert both == {"prior authorisation", "referral"}


def test_a_visit_number_is_the_number_of_a_visit_only(health_labels):
    """Change S10: the accession, specimen, prescription, authorisation and referral numbers left healthcare_visit_number. The type gives
    no value in one of their shapes and no cue that names one of them, also where the label lists still hold such labels. No rule of the
    makers keeps the number off a document of a pharmacy any more: the lists of the pharmacy document types do not name it (the joint test
    test_no_document_type_of_a_pharmacy_lists_the_number_of_a_visit), so the table of the kinds holds no document type without a kind."""
    entity_type = taxonomy.ENTITY["healthcare_visit_number"]
    assert [taxonomy.description_of(form) for form in entity_type.formats] == ["digits, 8 to 10", "year and serial"]
    assert "a lab code on the same document (lab_or_billing_code: MEDICAL_CODE)" in entity_type.lookalikes and not any("LOINC" in text for text in entity_type.lookalikes)
    assert not OTHER_PATIENT_NUMBER.search(entity_type.name) and not any(OTHER_PATIENT_NUMBER.search(cue) for cue in entity_type.cues)
    moved = re.compile(r"\d\d-(CT|MR|US|XR|NM|LAB)-|[SLH]\d\d-|PA-|RFL-|AUTH|REF")
    for country in taxonomy.COUNTRY_KEYS:
        old_labels = [label for label in field_labels("healthcare_visit_number", LANGUAGE[country], country) if OTHER_PATIENT_NUMBER.search(label)]
        for layout in LAYOUTS:
            made = [one for _, one in draws("healthcare_visit_number", country, layout, seed=9)]
            assert len(made) == DRAWS and {one.format for one in made} == {"digits, 8 to 10", "year and serial"}, (country, layout)
            assert all(re.fullmatch(r"[1-9]\d{7,9}|20\d\d-\d{7}|\d\d-[1-9]\d{6}", one.value) and not moved.match(one.value) for one in made), (country, layout)
            assert not [one.cue for one in made if one.cue in old_labels or OTHER_PATIENT_NUMBER.search(one.cue)], (country, layout)
    rng = random.Random(57)
    assert "healthcare_visit_number" not in government.KIND_DOCUMENTS
    assert all(kinds for documents in government.KIND_DOCUMENTS.values() for kinds in documents.values())
    assert makers.make("healthcare_visit_number", rng, adult_context(rng, "FR", "form", document_type="health_radiology_report")).value
    # each number that left the type stands on the document types that hold it
    lists = {"order_accession_specimen_or_report_number": "health_lab_report", "imaging_study_identifier": "health_radiology_report",
             "prescription_number": "pharmacy_prescription", "health_authorisation_or_referral_number": "pharmacy_prior_authorisation"}
    assert all(entity_id in taxonomy.DOCUMENT[document].entity_types for entity_id, document in lists.items())
    assert "prescription_number" not in taxonomy.DOCUMENT["health_lab_report"].entity_types


def test_the_id_of_a_patient_record_stands_after_patient_or_under_a_patient_key(health_labels):
    """Rule M08: the id is labelled only in a reference "Patient/<id>" or under a key that names the patient. On a prose and a log layout
    the carrier is the reference or a quoted field with a patient key; on a field and a cell layout the field label names the patient,
    and a label of the lists that names none ("Subject reference", "Record ID") is never used."""
    entity_id = "fhir_patient_reference_id"
    assert {"Subject reference", "Record ID", "subject_reference"} <= set(field_labels(entity_id, "en", "US"))
    reference = re.compile(r'(?:^|[/=" ])Patient/$')
    key = re.compile(r'^"?patient_?[iI]d"?(?:: |=)"$')  # a quoted field: a bare "patientId=..." is the line of a form
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):
        for layout in ("prose", "log", "form", "json", "csv"):
            rng, carriers = random.Random(f"patient id {country} {layout}"), Counter()
            for _ in range(300):
                made = makers.make(entity_id, rng, adult_context(rng, country, layout))
                before = made.text[:made.start]
                if layout in ("prose", "log"):
                    assert before == made.cue and (reference.search(before) or key.search(before)), made
                    assert ("in a reference" in made.format) == bool(reference.search(before)) and ("under a key" in made.format) == bool(key.search(before)), made
                    carriers["reference" if reference.search(before) else "key"] += 1
                else:
                    assert made.text == f"{made.cue}: {made.value}" and PATIENT_WORD.search(made.cue) and "under a key" in made.format, made
                    carriers[made.cue] += 1
                assert re.fullmatch(UUID_V4 if made.format.startswith("UUID") else r"[a-z][a-z0-9]{11,23}", made.value), made
            assert len(carriers) >= 2 and min(carriers.values()) >= 20, (country, layout, carriers)
    assert all(pattern.search("patient") for pattern in government.LABEL_MUST_NAME.values())
    # a list without a label that names the patient serves nothing
    assert government.of_kind(entity_id, "", ("Subject reference", "Record ID", "subject_reference")) == ()
    assert government.of_kind(entity_id, "", ("Patient ID", "ID du patient", "Subject reference")) == ("Patient ID", "ID du patient")


def test_one_person_holds_one_health_number_of_a_role_in_round_5():
    """The role tables: the health number of another country, the number of a national scheme, the insurance member number and the
    European card are one health cover of a person on a sheet. One pair stands together (taxonomy.HELD_TOGETHER, package lists-2 before
    gate G4): a PAMI prescription shows the DNI and the affiliate number of its holder, and the DNI is the health number of Argentina."""
    cover = set(taxonomy.ONE_OF_GROUPS["health_cover"])
    assert {"health_id_other_country", "ar_obra_social_affiliate_number", "health_insurance_member_number", "ehic_card_number", *HEALTH_PLANNED} <= cover
    together = {"ar_obra_social_affiliate_number": {"ar_dni"}}
    assert all((other, entity_id) in taxonomy.HELD_TOGETHER or (entity_id, other) in taxonomy.HELD_TOGETHER for entity_id, others in together.items() for other in others)
    for document, country, entity_id in (("health_patient_bill", "FR", "health_id_other_country"), ("health_patient_bill", "AR", "ar_obra_social_affiliate_number")):
        exclusive = taxonomy.exclusive_types(document, country)
        beside = together.get(entity_id, set())
        others = {"health_insurance_member_number", "ehic_card_number", *taxonomy.COUNTRY_COVERAGE[country]["health_id"]} - beside
        assert others <= exclusive[entity_id] and all(entity_id in exclusive[other] for other in others), (document, country)
        assert not beside & exclusive[entity_id] and not any(entity_id in exclusive.get(other, ()) for other in beside), (document, country)
    # a number of one study, order or bill is no health cover: it stands beside the health number of the patient
    assert not cover & {"order_accession_specimen_or_report_number", "prescription_number", "imaging_study_identifier", "patient_billing_account_number",
                        "health_authorisation_or_referral_number", "vaccination_certificate_identifier", "fhir_patient_reference_id", "healthcare_visit_number"}
    # the scheme of retired persons: no number for a person under 60
    assert government.MIN_AGES["ar_obra_social_affiliate_number"] == 60


def test_a_health_number_agrees_with_the_document(health_labels):
    """A certificate identifier names the state of the document; a person under 60 holds no PAMI number; one study in about four has
    its UID and the others their accession number."""
    for country in taxonomy.SEPA:
        start = "URN:UVCI:01DE/" if country == "DE" else f"URN:UVCI:01:{country[:2]}:"  # the state of the document, in the way of that state
        assert all(made.value.startswith(start) for _, made in draws("vaccination_certificate_identifier", country, "form", seed=10)), country
    rng = random.Random(58)
    young = aged(a_context(rng, "AR", "form"), 59, 300)
    with pytest.raises(Unfit, match="under 60"):
        makers.make("ar_obra_social_affiliate_number", rng, young)
    assert makers.make("ar_obra_social_affiliate_number", rng, aged(young, 60, 1)).value
    studies = Counter(made.format.split(",")[0] for _, made in draws("imaging_study_identifier", "FR", "form", seed=10))
    assert 0.15 * DRAWS < studies["DICOM study instance UID"] < 0.35 * DRAWS and set(studies) == {"accession", "DICOM study instance UID"}, studies


# ---------- the items of the lead at gate G2: B1, C5, C7 ----------

def test_the_class_rule_names_the_licence_number_that_is_an_identity_number():
    """Lead decision B1: the Spanish and the Colombian licence keep the true number of the holder (the DNI, the cédula) under a cue of the
    licence. The rule text of the taxonomy states the exception in one sentence, and the two types keep their cue in every sheet."""
    from piily.synth import wide_sheets

    text = " ".join(taxonomy.__doc__.split())
    rule = text[text.index("The class follows the number scheme, never the owner and never the cue word."):]
    rule = rule[:rule.index("- Shape decides, not the owner.")]
    sentences = [sentence for sentence in rule.split(". ") if "driving_licence_es" in sentence]
    assert len(sentences) == 1 and sentences[0].startswith("One exception:")
    assert all(word in sentences[0] for word in ("Spanish", "Colombian", "DNI", "cédula", "DRIVING_LICENCE_NUMBER", "driving_licence_co", "NATIONAL_ID"))
    assert {"driving_licence_es", "driving_licence_co"} <= wide_sheets.KEEPS_ITS_CUE
    for licence, identity, country in (("driving_licence_es", "es_dni", "ES"), ("driving_licence_co", "co_cedula", "CO")):
        assert taxonomy.ENTITY[licence].label_class == "DRIVING_LICENCE_NUMBER" and taxonomy.ENTITY[identity].label_class == "NATIONAL_ID"
        assert taxonomy.ENTITY[licence].evidence == "cue" and identity in taxonomy.exclusive_types("travel_car_rental", country)[licence]


def test_a_state_id_is_no_driver_license_and_a_visa_page_of_a_schengen_state_shows_a_visa_number():
    """Item C5 of gate G2. The name and the cues of driving_licence_us hold no "state ID": us_state_id_card_number is the type of a state
    identification card. The visa page showed no visa number, because only the two US traveller numbers had a verified format: the sticker
    of a Schengen state has a national number of 9 digits (Regulation (EC) No 1683/95), one per person, under a label that names the visa
    and no application or travel authorisation."""
    licence, card = taxonomy.ENTITY["driving_licence_us"], taxonomy.ENTITY["us_state_id_card_number"]
    assert "state ID" not in licence.name and not any("state ID" in cue for cue in licence.cues) and any("State ID" in cue for cue in card.cues)
    assert any("us_state_id_card_number" in text for text in licence.lookalikes)
    page, role = "immigration_visa_page_scan", taxonomy.SCENE["immigration_visa_page_scan"].main_person
    assert "visa_number" in taxonomy.DOCUMENT[page].entity_types
    assert {country for country in taxonomy.COUNTRY_KEYS if makers.serves("visa_number", country, LANGUAGE[country])} == {"US", *SCHENGEN_COUNTRIES}
    other = re.compile(r"demande|autorisation|solicitud|autorización|antrag|pratica|autorizzazione|pedido|autorização|application|ESTA|ETIAS|eTA\b", re.IGNORECASE)
    rng = random.Random(59)
    for country in SCHENGEN_COUNTRIES:
        cues = set()
        for layout in ("ocr_scan", "form"):
            for _ in range(100):
                context = adult_context(rng, country, layout, document_type=page, role=role)
                made = makers.make("visa_number", rng, context)
                assert re.fullmatch(r"\d{9}", made.value) and made.format.startswith("Schengen visa sticker") and made.text == made.value, made
                assert made.cue and not other.search(made.cue), (country, made.cue)
                assert government.status_of("visa_number", made) == government.FOREIGNER
                assert makers.make("visa_number", random.Random(1), context).value == made.value  # one person, one visa
                cues.add(made.cue)
        assert len(cues) >= 2, (country, cues)
        # a national of a state of free movement holds no visa of a Schengen state; a national of another state does
        context = adult_context(rng, country, "form", document_type="immigration_permit_application")
        with pytest.raises(Unfit, match="holds no visa"):
            makers.make("visa_number", rng, dataclasses.replace(context, values=nationality("POL")))
        assert makers.make("visa_number", rng, dataclasses.replace(context, values=nationality("TUR"))).value
    assert len({makers.make("visa_number", rng, adult_context(rng, "FR", "form")).value for _ in range(200)}) > 190


def test_a_paraguayan_and_a_peruvian_number_follow_the_year_of_birth():
    """Item C7 of gate G2 (review of wave 2): py_ci and pe_dni did not follow the birth year. The number of an older person is lower, and
    one person has one number. The tables are from memory, as the taxonomy says."""
    rng = random.Random(60)
    person = a_person(rng, "ES")
    assert [number for _, number in government.PY_CI_BY_BIRTH] == sorted(number for _, number in government.PY_CI_BY_BIRTH)
    expected = {"py_ci": {1950: (380_000, 480_000), 1985: (3_100_000, 3_400_000), 2005: (5_900_000, 6_200_000)},
                "pe_dni": {1960: (0, 30_000_000), 1985: (43_000_000, 44_000_000), 2005: (71_500_000, 73_000_000)}}
    for entity_id, by_year in expected.items():
        medians = []
        for year, (low, high) in by_year.items():
            numbers = []
            for given in POOLS["ES"]["given_female"][:60]:
                context = a_context(rng, "ES", "form", person=Person(given, person.family, "F", datetime.date(year, 6, 30), person.birth_place))
                first, second = (makers.make(entity_id, random.Random(seed), context).value for seed in (1, 2))
                numbers.append(int(alnum(first)))
                assert numbers[-1] == int(alnum(second))  # one person, one number
            assert all(low <= number <= high for number in numbers) and len(set(numbers)) > 50, (entity_id, year, min(numbers), max(numbers))
            medians.append(sorted(numbers)[len(numbers) // 2])
        assert medians == sorted(medians), (entity_id, medians)
    # 6 digits for a birth before about 1965 and 7 digits later; 8 digits for every Peruvian number, with 0, 1 or 2 in front for the first register
    old, young = (a_context(rng, "AR", "form", person=Person(person.given, person.family, "M", datetime.date(year, 2, 1), person.birth_place)) for year in (1948, 1990))
    assert {len(alnum(makers.make("py_ci", random.Random(seed), old).value)) for seed in range(20)} == {6}
    assert {len(alnum(makers.make("py_ci", random.Random(seed), young).value)) for seed in range(20)} == {7}
    assert {made.style for _, made in draws("py_ci", "CO", "table")} == {"with dots", "plain"}
    assert all(re.fullmatch(r"[0-2]\d{7}", makers.make("pe_dni", random.Random(seed), old).value) for seed in range(20))
    assert all(re.fullmatch(r"4\d{7}", makers.make("pe_dni", random.Random(seed), young).value) for seed in range(20))


# ---------- fix round of wave 3 (review of the health numbers) ----------

def test_a_label_names_one_kind_of_a_number_with_kinds_or_stands_over_no_number():
    """Review of wave 3: 48 of 300 authorisation and referral numbers stood under a label of the other kind ('Prior approval number' ->
    'RFL-615276', 'Bewilligungsnummer' -> 'RFL-707276'), because a label without a listed word fitted every kind. A label of a type
    of NAMED_KINDS fits the kind that it names, without regard to accents and to the underscores of a key, and no kind when it names none
    or two."""
    cases = {
        "health_authorisation_or_referral_number": {
            "prior authorisation": ("Prior approval number", "Prior auth #", "Bewilligungsnummer", "Kostengutsprache-Nr.", "num_accord_prealable"),
            "referral": ("Zuweisungsnummer", "Número de remisión", "Número de referencia médica", "N° de demande de consultation", "Numero richiesta di visita",
                         "N.º da referenciação", "Número do pedido de consulta",
                         # backlog of wave 3: the Italian prescription of a specialist visit is the impegnativa; it named no kind
                         "Numero prescrizione specialistica"),
            None: ("Request number", "N° de référence de la demande", "Referral or authorisation number", "Claim authorization number", "Numero prescrizione",
                   "N.º da requisição"),
        },
        "order_accession_specimen_or_report_number": {
            "accession": ("Número de acceso", "N.º de acesso", "Numéro d'accession"), "order": ("Laborauftragsnummer", "N° de demande d'examen"),
            "specimen": ("num_prelevement", "Sample ID"), "report": ("N° de compte rendu",),
            None: ("N° de dossier de laboratoire", "Probennummer/Auftragsnummer", "Lab number"),
        },
        "imaging_study_identifier": {
            "accession": ("Study ID", "study_id", "Número de estudio", "Untersuchungs-Nr.", "N° d'examen d'imagerie", "Numero esame", "Nº de acesso do exame",
                          "Identifiant de l'étude", "Exam accession number"),
            government.STUDY_UID: ("Study Instance UID", "study_uid", "UID de l'étude"),
            None: ("Imaging number", "Series number"),
        },
    }
    assert set(cases) == government.NAMED_KINDS
    for entity_id, by_kind in cases.items():
        labels = [label for found in by_kind.values() for label in found]
        kinds = [kind for kind in government.NUMBER_LABELS[entity_id] if kind != "-"]
        assert set(kinds) == set(by_kind) - {None}
        for kind in kinds:
            assert government.of_kind(entity_id, kind, labels) == by_kind[kind], (entity_id, kind)
    # a type whose kinds do not show in the number keeps the labels that name no kind: every label of a DNI that names no support number
    assert government.of_kind("es_dni", "DNI", ("Número de documento", "Nº de soporte")) == ("Número de documento",)


def test_a_pami_number_never_passes_the_check_of_a_card_number(health_labels):
    """Review of wave 3: 31 of 300 PAMI numbers of 14 digits passed the Luhn check of a payment card. The lead rule for such a number
    (e-ticket numbers at gate G2): it is drawn again."""
    rng = random.Random(61)
    numbers = [makers.make("ar_obra_social_affiliate_number", rng, a_context(rng, "AR", layout, entity_id="ar_obra_social_affiliate_number")).value
               for layout in LAYOUTS for _ in range(400)]
    assert all(re.fullmatch(r"[1-9]\d{11}0\d", number) for number in numbers) and len(set(numbers)) > 1190
    assert not [number for number in numbers if common.luhn_digit(number[:-1]) == number[-1]]


def test_a_birth_outside_the_table_of_a_register_raises_an_error_that_names_the_year(test_labels):
    """Review of wave 3: a bare next() gave StopIteration for a birth before 1920 (seen for ve_ci on a sheet dated 1975)."""
    rng = random.Random(62)
    person = a_person(rng, "AR")
    for entity_id in ("py_ci", "ve_ci", "uy_ci", "pe_dni"):
        for year in (1915, 2041):
            context = a_context(rng, "AR", "form", person=dataclasses.replace(person, birth=datetime.date(year, 5, 5)))
            context = dataclasses.replace(context, today=datetime.date(year + 30, 1, 1))
            if entity_id == "pe_dni" and year == 1915:
                assert makers.make(entity_id, rng, context).value  # a number of the first register: no table by birth
                continue
            with pytest.raises(ValueError, match=str(year)):
                makers.make(entity_id, rng, context)


def test_the_letters_of_a_donor_register_number_name_no_kind_of_register(health_labels):
    """Review of wave 3: the prefixes TX-, DR-, WL and OD- read as 'transplant', 'donor', 'waiting list' and 'organ donor', and 87 of 300
    stood under a label of another kind ('Organ donor registry number' -> 'WL8153430'). The letters are drawn at random."""
    made = [one for layout in LAYOUTS for _, one in draws("donor_or_transplant_registry_number", "GB", layout, seed=11)]
    lettered = [one.value for one in made if one.format.startswith("letters and digits")]
    assert len(lettered) > 200 and all(re.fullmatch(r"[A-Z]{2}-?[1-9]\d{5,6}", value) for value in lettered)
    starts = Counter(value[:2] for value in lettered)
    assert len(starts) > 150 and starts.most_common(1)[0][1] < 10, starts.most_common(3)


def test_a_certificate_identifier_has_the_forms_of_its_registration(health_labels):
    """Review of wave 3: 0 of 300 identifiers held a '#'. The registration of the URN namespace names three forms of the string after
    the state (1: letters and digits; 2: issuer '/' letters and digits; 3: issuer '/' vaccine '/' letters and digits, 'not observed in
    active use' and not made) and a checksum after '#' for an identifier in print. No source gives the alphabet of the checksum, so the
    type is shape_only."""
    values = [made.value for country in ("FR", "AT", "IT") for layout in LAYOUTS for _, made in draws("vaccination_certificate_identifier", country, layout, seed=12)]
    assert all(printed_uvci(value) for value in values)
    with_check, with_issuer = [value for value in values if "#" in value], [value for value in values if "/" in value]
    assert 0.3 * len(values) < len(with_check) < 0.7 * len(values) and 0.2 * len(values) < len(with_issuer) < 0.6 * len(values)
    assert all(value.count("/") == 1 for value in with_issuer) and len({value[-1] for value in with_check}) > 20
    assert taxonomy.status("vaccination_certificate_identifier") == "shape_only" and "'#'" in taxonomy.SHAPE_ONLY_TYPES["vaccination_certificate_identifier"]
    assert printed_uvci("URN:UVCI:01:FR:T5DWTJYS4ZR8#4") and not printed_uvci("URN:UVCI:01:FR:T5DWTJYS4ZR8#") and not printed_uvci("URN:UVCI:01:FR:T5DW#4#4")


def test_a_german_certificate_identifier_has_the_form_of_the_german_certificates(health_labels):
    """Backlog of wave 3: a German identifier was written like the one of every other state (URN:UVCI:01:DE:...). The certificates of
    the Robert Koch-Institut in the test data of the EU certificate project write URN:UVCI:01DE/, for a vaccination and a test the
    issuer of 8 characters and a '/', 22 characters, and '#' with the check character: URN:UVCI:01DE/IZ12345A/5CWLU12RNOB9RXSEOP6FG8#W
    and, for a recovery, URN:UVCI:01DE/5CWLU12RNOB9RXSEOP6FG8#W. No value is one of these samples; every other state keeps its colons."""
    values = [made.value for layout in LAYOUTS for _, made in draws("vaccination_certificate_identifier", "DE", layout, seed=13)]
    assert len(values) == len(LAYOUTS) * DRAWS and all(re.fullmatch(GERMAN_UVCI, value) and printed_uvci(value) for value in values)
    with_issuer = [value for value in values if value.count("/") == 2]
    assert 0.5 * len(values) < len(with_issuer) < 0.8 * len(values) and len({value[-1] for value in values}) > 20
    assert len(set(values)) == len(values) and not [value for value in values if "5CWLU12RNOB9RXSEOP6FG8" in value or "IZ12345A" in value]
    assert re.fullmatch(GERMAN_UVCI, "URN:UVCI:01DE/IZ12345A/5CWLU12RNOB9RXSEOP6FG8#W") and re.fullmatch(GERMAN_UVCI, "URN:UVCI:01DE/5CWLU12RNOB9RXSEOP6FG8#W")
    assert not uvci("URN:UVCI:01:DE:T5DWTJYS4ZR8") and not uvci("URN:UVCI:01FR/T5DWTJYS4ZR8")
    for country in sorted(set(taxonomy.SEPA) - {"DE"}):  # Austria and the German part of Switzerland write the state between colons
        others = [made.value for _, made in draws("vaccination_certificate_identifier", country, "form", seed=13)]
        assert all(value.startswith(f"URN:UVCI:01:{country[:2]}:") and not re.fullmatch(GERMAN_UVCI, value) for value in others), country


def test_the_health_numbers_that_no_source_confirms_are_marked_with_decision_d43():
    """Decision 22 of gate G3. Five numbers of one patient have invented shapes (each site numbers its records itself) and stay "ready", as
    medical_record_number is: the notes of the taxonomy and the text of the makers name decision D43 for them, the mark of every format
    that no source confirms. The span of a certificate identifier holds '#' and the check character, and the notes say that the lead
    accepted it; they also give the German form and its source."""
    invented = ("healthcare_visit_number", "order_accession_specimen_or_report_number", "prescription_number", "patient_billing_account_number",
                "health_authorisation_or_referral_number")
    for entity_id in invented:
        entity_type = taxonomy.ENTITY[entity_id]
        assert taxonomy.status(entity_id) == "ready" and entity_type.evidence == "cue" and entity_id not in taxonomy.SHAPE_ONLY_TYPES, entity_id
        assert "invented" in entity_type.notes and "decision D43" in entity_type.notes and "UNVERIFIED" not in entity_type.notes, entity_id
    assert "the shapes are invented (decision D43" in " ".join(government.__doc__.split())
    certificate = taxonomy.ENTITY["vaccination_certificate_identifier"]
    assert "decision 22 of gate G3" in certificate.notes and "URN:UVCI:01DE/" in certificate.check_rule and "dgc-testdata" in certificate.notes
    assert "decision D43" in certificate.notes and taxonomy.status("vaccination_certificate_identifier") == "shape_only"


def test_the_zone_of_a_schengen_visa_holds_the_number_of_the_sticker(test_labels):
    """Review of wave 3 (item C5): the zone of a visa held the passport number in every state. Regulation (EC) No 856/2008 puts the visa
    number in the second line of the zone of the uniform visa, in nine positions: the zone of a Schengen state holds the number of the
    one sticker of the person, in both orders of the number and the zone; the zone of another state the passport number as before."""
    page, role = "immigration_visa_page_scan", taxonomy.SCENE["immigration_visa_page_scan"].main_person
    rng = random.Random(63)
    for country in (*SCHENGEN_COUNTRIES, "GB", "BR", "MX"):
        for _ in range(40):
            context = adult_context(rng, country, "ocr_scan", document_type=page, role=role)
            passport = makers.make("passport_other_country", rng, context).value[:9].ljust(9, "<")
            zone = makers.make("mrz_td2_or_visa", rng, context)
            second = lines_of(zone)[1]
            assert second[9] == mrz_digit(second[:9]), (country, second)
            if country not in SCHENGEN_COUNTRIES:
                assert second[:9] == passport, (country, second)
                continue
            # the number after the zone and the zone after the number: the same sticker
            after_zone = makers.make("visa_number", rng, dataclasses.replace(context, values={"mrz_td2_or_visa": zone})).value
            assert re.fullmatch(r"\d{9}", after_zone) and second[:9] == after_zone != passport, (country, second, after_zone)
            sheet = dataclasses.replace(context, values={"visa_number": makers.make("visa_number", rng, context)})
            assert lines_of(makers.make("mrz_td2_or_visa", rng, sheet))[1][:10] == second[:10]
    # the sheet builder takes no value that a value of the sheet reads: the number of the visa must fit after the zone, the core type of the page
    assert "visa_number" not in makers.AFTER["mrz_td2_or_visa"] and taxonomy.CORE_TYPES[page] == ("mrz_td2_or_visa",)
    example = taxonomy.spans_of(next(form for form in taxonomy.ENTITY["mrz_td2_or_visa"].formats if form.startswith("visa")))[1]
    assert example[:9] == taxonomy.spans_of(taxonomy.ENTITY["visa_number"].formats[0])[0]


def test_a_made_health_type_stands_on_three_document_types_and_a_generic_number_is_not_the_only_health_number():
    """Review of wave 3: imaging_study_identifier and vaccination_certificate_identifier stood on 1 document type, the billing account and
    the id of a patient record on 2 (a document type holds 36 sheets at most in 5,000). health_id_other_country was the only HEALTH_ID
    type of insurance_claim_form and stood on 25 of 40 sheets of it."""
    listing = {entity_id: [document.id for document in taxonomy.DOCUMENT_TYPES if entity_id in document.entity_types] for entity_id in HEALTH_ROUND_5}
    assert {entity_id: len(documents) for entity_id, documents in listing.items() if len(documents) < 3} == {}
    assert "insurance_claim_form" not in listing["health_id_other_country"]
    for document_id in listing["health_id_other_country"]:  # beside a generic number the document type lists other health numbers
        others = [entity_id for entity_id in taxonomy.DOCUMENT[document_id].entity_types
                  if taxonomy.ENTITY[entity_id].label_class == "HEALTH_ID" and entity_id != "health_id_other_country" and taxonomy.status(entity_id) != "planned"]
        assert len(others) >= 3, (document_id, others)


def test_a_planned_health_type_has_no_cue_of_the_number_that_serves_its_role():
    """Review of wave 3: the planned types had the names of the social-security number as cues, so the label run gave them the labels
    'Número de seguridad social IMSS' and 'Numéro d'inscription au répertoire' and took 'Número de afiliación IMSS' from mx_nss."""
    def cue_words(entity_id: str) -> set[str]:
        return {word.strip().lower() for cue in taxonomy.ENTITY[entity_id].cues for word in cue.split(",")}

    for planned, served in (("fr_carte_vitale_or_ins_number", "fr_nir"), ("mx_imss_issste_affiliate_number", "mx_nss")):
        assert cue_words(planned) and not cue_words(planned) & cue_words(served), (planned, cue_words(planned) & cue_words(served))
        assert not re.search(r"\bINS\b|IMSS|seguridad social|sécurité sociale", " ".join(taxonomy.ENTITY[planned].cues)), planned
    assert "matricule ins" in cue_words("fr_nir") and "número de afiliación imss" in cue_words("mx_nss")
