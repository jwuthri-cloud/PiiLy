"""Tests of makers/contact.py: names in rendered forms, e-mail, phone, address, position, dates, age and personal attributes."""

import dataclasses
import datetime
import functools
import random
import re
from collections import Counter
from urllib.parse import unquote

import pytest
from test_taxonomy import CHECKS

from piily.synth import makers, taxonomy, train_sheets
from piily.synth.makers import Context, Made, Person, Unfit, common, contact

makers.load_all()  # the tests compare with values of the pool module (the full address, an organisation of the sheet)
# CHECKS holds the independent check-digit functions of the taxonomy tests.
CLASSES = ("PERSON_NAME", "EMAIL", "PHONE", "DATE_OF_BIRTH", "STREET_ADDRESS", "GEO_COORDINATES", "DATE", "TIMESTAMP", "AGE", "INCOME", "MEDICAL_TEST_RESULT",
           "MEDICATION", "RELIGION", "EDUCATION", "PHYSICAL_DESCRIPTION", "MEDICAL_CODE", "GENETIC_DATA")
SCOPE = [entity.id for entity in taxonomy.ENTITY_TYPES
         if entity.label_class in CLASSES and entity.source == "sheet" and taxonomy.status(entity.id) != "planned"]
PLACED = [entity_id for entity_id in SCOPE if taxonomy.ENTITY[entity_id].match == "placed_occurrence"]
CUE_TYPES = [entity_id for entity_id in SCOPE if taxonomy.ENTITY[entity_id].evidence == "cue"]
LANGUAGES = tuple(taxonomy.LANGUAGE_COUNTRIES)
LANGUAGE = {country: lang for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
EVERY_COUNTRY = set(taxonomy.COUNTRY_KEYS)
POOLS = train_sheets.load_pools()
TODAY = datetime.date(2026, 11, 24)
DRAWS = 300
MIN_DISTINCT = 50
LAYOUTS = ("prose", "form", "table")  # a layout for sentences, a field layout and a cell layout
# entity type -> the countries where the maker works, when that is not every country of the type: the countries with a format of a national
# scheme, and the countries with a verified fixed-line format (not Colombia)
SERVED_IN = {
    "address_unit": {"US", "FR", "ES", "AT", "IT", "BR", "AR"}, "religion_admin_code": {"DE", "AT"}, "grade_or_mark": {"FR", "DE", "GB", "IT", "US"},
    "credit_score": {"US", "DE", "BR", "GB"}, "fax_number": EVERY_COUNTRY - {"CO"}, "phone_extension": EVERY_COUNTRY - {"CO"},
}
# entity type -> the languages for which the taxonomy shows no phrasing: the format of a value is then the code of the language
LANGUAGE_GAPS = {
    "age_in_years": {"pt"}, "age_of_infant": {"es", "it"}, "date_of_death": {"es", "it", "pt"}, "phone_extension": {"es", "pt"},
    "salary_or_income": {"es", "it", "pt"}, "balance_or_debt": {"es", "it", "pt"}, "tax_or_asset_fact": {"en", "fr", "de", "it", "pt"},
}
# entity type -> the least number of different values in 300 draws, for the types that are a small closed set
SMALL_SETS = {"religion_admin_code": 3, "grade_or_mark": 14, "age_of_infant": 30, "blood_type": 8}
# entity type -> the age of the person in days that the type needs (a baby, a person of working age, a person of one year or more)
WORKING_LIFE, CREDIT_LIFE = (16 * 366, 95 * 365), (18 * 366, 95 * 365)
AGE_DAYS = {"age_of_infant": (1, 729), "age_in_years": (366, 95 * 365), "credit_score": CREDIT_LIFE} | dict.fromkeys(
    ("date_of_employment", "email_address_work", "phone_extension", "salary_or_income", "balance_or_debt", "tax_or_asset_fact", "fax_number",
     "religion_admin_code"), WORKING_LIFE) | dict.fromkeys(("person_signature_block", "medication_dose"), (12 * 366, 95 * 365))
# Entity types that some persons cannot have: a home of a special form or in a street without numbers has no unit, military mail has no town
NEEDS_A_PLAIN_HOME = {"address_unit", "address_structured_syntax"}
# Entity types whose value has labelled pieces in some format -> the classes of the pieces
PIECES = {
    "person_name_in_identifier": {"PERSON_NAME", "HOSTNAME"}, "email_address_personal": {"PERSON_NAME", "EMAIL"}, "age_in_years": {"PERSON_NAME", "AGE"},
    "address_structured_syntax": {"STREET_ADDRESS", "POSTAL_CODE", "LOCATION", "REGION_OR_COUNTRY"}, "gps_decimal_degrees": {"GEO_COORDINATES"},
}
# Entity types of which more than half of the values of one country start with the same 3 characters -> why the real values do
SAME_START = {
    "phone_in_uri_or_app_id": "the calling code of the country (51% to 56% in 13 countries)",
    "po_box": "the word for a PO box: Postfach in German (100%), Apartado in Portugal (100%), Casella Postale in Italy (70%)",
    "datetime_timestamp": "the first digits of the year in the ISO 8601 form (52% to 65%)",
    "gps_decimal_degrees": "the degrees of latitude of a small country: 46 in the west of Switzerland (62%)",
    "gps_dms": "the degrees of latitude of a small country: 46 in the west of Switzerland (66%)",
    "religion_admin_code": "a closed list: two of the three Austrian confessions start with 'evang.' (64%)",
    "salary_or_income": "the currency sign of Brazil, R$ (68%)",
    "balance_or_debt": "the currency sign of Brazil, R$ (67%)",
    "tax_or_asset_fact": "the currency sign of Brazil, R$ (70%)",
    "pharmacogenetic_or_hla_type": "the prefix of every HLA allele, HLA (one of the two formats), and the gene family CYP of most drug genes",
    "raw_sequence_or_variant_file_line": "the prefix chr of a chromosome in half of the variant files",
}
# country -> the national numbering plan, on a number without "(0)", spaces, dots, hyphens, slashes and brackets
NUMBERING_PLANS = {
    "US": r"(\+?1)?[2-9]\d\d[2-9]\d{6}((x|ext\.?)\d{3,5})?", "CA": r"(\+?1)?[2-9]\d\d[2-9]\d{6}", "QC": r"(\+?1)?[2-9]\d\d[2-9]\d{6}",
    "GB": r"(\+44|0044|0)(7[4-9]\d{8}|20[378]\d{7}|2[3489]\d{8}|1\d{9})",
    "IE": r"(\+353|00353|0)(8[35679]\d{7}|1[2-9]\d{6}|[2-9]\d[2-9]\d{4,6}|[45]04[2-9]\d{4})",
    "AU": r"(\+61|0)(4\d{8}|[2378]\d{8})", "FR": r"(\+33|0033|0)[1-79]\d{8}|\+26269[23]\d{6}",
    "BE": r"(\+32|0032|0)(4[6-9]\d{7}|[2349][2-9]\d{6}|[15-8]\d[2-9]\d{5})",
    "CH_FR": r"(\+41|0041|0)(7[5-9]|[2-9]\d)\d{7}", "CH_DE": r"(\+41|0041|0)(7[5-9]|[2-9]\d)\d{7}",
    "ES": r"(\+34|0034)?[679]\d{8}", "MX": r"(\+52)?1?[1-9]\d{9}", "AR": r"(\+549|0)(11[2-9]\d{7}|\d{3}(15)?[2-9]\d{6}|\d{4}(15)?[2-9]\d{5}|11(15)[2-9]\d{7})", "CO": r"(\+57)?3\d{9}",
    "DE": r"(\+49|0049|0)[1-9]\d{7,13}", "AT": r"(\+43|0043|0)(6\d{9}|1[2-9]\d{6}(\d{2,3}|DW\d\d)?|[2-7]\d{2,3}[2-9]\d{4,5}(\d{2,3}|DW\d\d)?)",
    "IT": r"(\+39|0039)?(3\d{9}|0\d{1,3}[1-9]\d{5,7})",
    "PT": r"(\+351|00351)?(9[1236]\d{7}|2\d{8})", "BR": r"(\+55)?[1-9]\d(9\d{8}|[2-5]\d{7})",
}
# country -> a number of the country as a link holds it: the calling code and the national number without its trunk zero
DIALLED = {
    "US": r"1[2-9]\d\d[2-9]\d{6}", "CA": r"1[2-9]\d\d[2-9]\d{6}", "QC": r"1[2-9]\d\d[2-9]\d{6}", "GB": r"44[1-9]\d{9}", "IE": r"353[1-9]\d{6,8}",
    "AU": r"61[2-478]\d{8}", "FR": r"33[1-79]\d{8}|26269[23]\d{6}", "BE": r"32[1-9]\d{7,8}", "CH_FR": r"41[1-9]\d{8}", "CH_DE": r"41[1-9]\d{8}",
    "ES": r"34[6-9]\d{8}", "MX": r"521?[1-9]\d{9}", "AR": r"549?[1-9]\d{9}", "CO": r"573\d{9}", "DE": r"49[1-9]\d{6,13}", "AT": r"43[1-9]\d{4,13}",
    "IT": r"39(3\d{9}|0\d{8,10})", "PT": r"351[29]\d{8}", "BR": r"55[1-9]\d{9,10}",
}
# country -> the ranges that are reserved for fiction: 555-0100 to 555-0199, and the drama ranges of Ofcom
FICTION_RANGES = dict.fromkeys(("US", "CA", "QC"), r"555[-. ]?01\d\d") | {"GB": r"7700 ?900 ?\d{3}|20\)? ?7946 ?0\d{3}|1[1-6][1-8]\)? ?496 ?0\d{3}"}
# country -> the number of an amount in the number format of the country
AMOUNTS = {"US": r"\d{1,3}(,\d{3})*(\.\d\d)?|\d+(\.\d\d)?", "FR": r"\d{1,3}( \d{3})*(,\d\d)?|\d+(,\d\d)?", "DE": r"\d{1,3}(\.\d{3})*(,\d\d)?|\d+(,\d\d)?",
           "CH_DE": r"\d{1,3}('\d{3})*(\.\d\d)?|\d+(\.\d\d)?", "BR": r"\d{1,3}(\.\d{3})*(,\d\d)?|\d+(,\d\d)?"}


def served(entity_id: str) -> list[str]:
    """The countries where the maker of the type works, in the language of the country."""
    countries = taxonomy.ENTITY[entity_id].countries or taxonomy.COUNTRY_KEYS
    return [country for country in countries if country in SERVED_IN.get(entity_id, EVERY_COUNTRY)]


def a_person(rng: random.Random, country: str, today: datetime.date, age_days: tuple[int, int] | None = None) -> Person:
    """An invented person: an adult in 85% of the draws and a child or a baby in the others, as the birth years of train_sheets."""
    pools, sex = POOLS[country], rng.choice("FM")
    if age_days is None:
        age_days = (18 * 366, 95 * 365) if rng.random() < 0.85 else (0, 18 * 365)
    birth = today - datetime.timedelta(days=rng.randint(*age_days))
    return Person(rng.choice(pools["given_female" if sex == "F" else "given_male"]), rng.choice(pools["surname"]), sex, birth, rng.choice(pools["place"]))


def a_context(rng: random.Random, entity_id: str, country: str, layout: str, lang: str | None = None) -> Context:
    today = TODAY - datetime.timedelta(days=rng.randint(0, 900))
    return Context(lang or LANGUAGE[country], country, layout, a_person(rng, country, today, AGE_DAYS.get(entity_id)), POOLS[country], today)


def draw(entity_id: str, country: str, layout: str, seed: int, count: int = DRAWS) -> list[tuple[Context, Made]]:
    """`count` values, each for a new person. A person whose home has a special form is drawn again for the types of NEEDS_A_PLAIN_HOME."""
    rng, made = random.Random(f"{entity_id}:{country}:{layout}:{seed}"), []
    while len(made) < count:
        context = a_context(rng, entity_id, country, layout)
        try:
            made.append((context, makers.make(entity_id, rng, context)))
        except Unfit:
            if entity_id not in NEEDS_A_PLAIN_HOME:
                raise
    return made


def message_draws(entity_id: str, document_type: str, country: str, count: int) -> list[tuple[Context, Made]]:
    """`count` values on a sheet of a message file, as the sheet builder asks for them: the layout of the document type, field labels in
    words and the ISO date style (wide_sheets gives both to a file of a fixed syntax)."""
    rng, made = random.Random(f"message:{entity_id}:{document_type}:{country}"), []
    for _ in range(count):
        context = dataclasses.replace(a_context(rng, entity_id, country, taxonomy.DOCUMENT[document_type].layout), document_type=document_type,
                                      label_style="words", date_style=common.ISO_DATE_STYLE)
        made.append((context, makers.make(entity_id, rng, context)))
    return made


@functools.cache
def draws(entity_id: str, country: str, layout: str = "prose") -> list[tuple[Context, Made]]:
    return draw(entity_id, country, layout, seed=1)


def every_draw(entity_id: str, country: str) -> list[tuple[Context, Made]]:
    return [pair for layout in LAYOUTS for pair in draws(entity_id, country, layout)]


def with_value(context: Context, entity_id: str, made: Made) -> Context:
    """The context of a sheet that already has this value of the person."""
    return dataclasses.replace(context, values={entity_id: made})


def digits_of(text: str) -> list[int]:
    return [int(number) for number in re.findall(r"\d+", text)]


def completed_years(birth: datetime.date, today: datetime.date) -> int:
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def plain_number(value: str) -> str:
    """A phone number without "(0)", spaces, dots, hyphens, slashes and brackets."""
    return re.sub(r"[ .\-/()]", "", value.replace("(0)", "").replace("ext.", "ext"))


# ------------------------------------------------------------------------------------------ every type


def test_every_type_of_the_scope_has_a_maker_of_this_module():
    assert len(SCOPE) == 62  # 57 of label space v1 and the 5 coded health types of build round 5 (NEW_HEALTH_TYPES)
    assert all(makers.MAKERS[entity_id].__module__ == contact.__name__ for entity_id in SCOPE)
    assert "contact" in makers.MODULES  # makers.load_all() imports this module


@pytest.mark.parametrize("entity_id", SCOPE)
def test_serves_is_true_exactly_where_make_gives_a_value(entity_id):
    """Every pair of a country and a language: make() gives a value where serves() is true and raises ValueError where it is false.
    The makers work in the language of the country, in the countries of SERVED_IN."""
    rng = random.Random(f"serves {entity_id}")
    for country in taxonomy.COUNTRY_KEYS:
        for lang in LANGUAGES:
            expected = lang == LANGUAGE[country] and country in served(entity_id)
            assert makers.serves(entity_id, country, lang) == expected, (country, lang)
            for layout in LAYOUTS:
                context = a_context(rng, entity_id, country, layout, lang)
                if expected:
                    assert makers.make(entity_id, rng, context).value
                else:
                    with pytest.raises(ValueError):
                        makers.make(entity_id, rng, context)


@pytest.mark.parametrize("entity_id", SCOPE)
def test_300_draws_on_three_layouts_follow_the_taxonomy(entity_id):
    entity = taxonomy.ENTITY[entity_id]
    never_labelled = set(taxonomy.NEVER_LABELLED_CONSTANTS + taxonomy.NEVER_LABELLED_ADDRESSES)
    for country in served(entity_id):
        formats = {taxonomy.description_of(form) for form in taxonomy.formats_for(entity_id, country, LANGUAGE[country])}
        for layout in LAYOUTS:
            made = draws(entity_id, country, layout)
            assert len(made) == DRAWS
            for context, value in made:
                assert value.value not in never_labelled and value.text not in never_labelled
                if value.format not in formats:  # a phrasing in a language for which the taxonomy shows no example
                    assert value.format == context.lang and context.lang in LANGUAGE_GAPS[entity_id], (country, value)
                if entity.match == "placed_occurrence" or len(value.value) < taxonomy.MIN_FREE_MATCH_LENGTH:
                    assert value.text != value.value, (country, layout, value)
                if entity_id in CHECKS:
                    assert CHECKS[entity_id](value.format, value.value) is not False, (country, value)


@pytest.mark.parametrize("entity_id", SCOPE)
def test_every_verified_format_is_made(entity_id):
    """Each verified format of the taxonomy comes out for at least one country (a format of a country or a language only there). A date
    in the form of a message file (contact.MESSAGE_DATES) comes out in a document of that file only."""
    made = {value.format for country in served(entity_id) for _, value in every_draw(entity_id, country)}
    assert not contact.MESSAGE_ONLY & made
    for document_type, formats in contact.MESSAGE_DATES.items():
        made |= {value.format for _, value in message_draws(entity_id, document_type, "US", 60)} if formats.get(entity_id) else set()
    assert not {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)} - made


def test_no_type_of_the_scope_has_a_check_digit_function():
    """Measured fact: the taxonomy tests hold a check function for two types of this scope only (build round 5): the Luhn digit of a LOINC code
    and the shape of an rsID. The loop above checks them."""
    assert set(SCOPE) & set(CHECKS) == {"lab_or_billing_code", "genotype_or_rsid"}


@pytest.mark.parametrize("entity_id", SCOPE)
def test_draws_are_the_same_for_a_seed(entity_id):
    country = served(entity_id)[0]
    for layout in LAYOUTS:
        first, again, other = (draw(entity_id, country, layout, seed, 80) for seed in (5, 5, 6))
        assert [made for _, made in first] == [made for _, made in again]
        assert [made for _, made in first] != [made for _, made in other]


@pytest.mark.parametrize("entity_id", SCOPE)
def test_values_vary(entity_id):
    for country in served(entity_id):
        distinct = len({made.value for _, made in draws(entity_id, country)})
        assert distinct >= SMALL_SETS.get(entity_id, MIN_DISTINCT), (country, distinct)


def test_values_do_not_start_the_same_unless_the_real_values_do():
    """The share of the most common first 3 characters of the values of a type in one country. Above one half, the real format has that start."""
    shares = {}
    for entity_id in SCOPE:
        for country in served(entity_id):
            starts = Counter(made.value[:3] for _, made in draws(entity_id, country))
            shares[entity_id, country] = starts.most_common(1)[0][1] / DRAWS
    above = {entity_id for (entity_id, _), share in shares.items() if share > 0.5}
    assert above == set(SAME_START), sorted(above ^ set(SAME_START))


# ------------------------------------------------------------------------------------------ cue, carrier and pieces


@pytest.mark.parametrize("entity_id", SCOPE)
def test_a_field_or_cell_layout_has_the_field_label_as_cue(entity_id):
    """On a field or cell layout every value has a cue. A placed or short value stands in "label: value" with that label."""
    for country in served(entity_id):
        for layout in ("form", "table"):
            for context, made in draws(entity_id, country, layout):
                assert made.cue and made.cue == made.cue.strip(), (country, layout, made)
                if taxonomy.ENTITY[entity_id].match == "placed_occurrence" and not made.parts:
                    colon = " : " if context.lang == "fr" else ": "
                    assert made.text == f"{made.cue}{colon}{made.value}", (country, layout, made)


@pytest.mark.parametrize("entity_id", CUE_TYPES)
def test_a_cue_type_has_its_cue_on_every_layout(entity_id):
    """A type that only a cue shows has a cue in a sentence too. The cue of a placed value stands in its phrase."""
    for country in served(entity_id):
        for _, made in draws(entity_id, country):
            assert made.cue, (country, made)
            if made.text != made.value:
                assert made.cue in made.text, (country, made)


@pytest.mark.parametrize("entity_id", PLACED)
def test_placed_values_have_several_phrases(entity_id):
    for country in served(entity_id):
        made = [value for _, value in draws(entity_id, country)]
        assert all(value.text != value.value and value.text.count(value.value) == 1 for value in made)
        phrases = {value.text.replace(value.value, "[]") for value in made}
        assert len(phrases) >= 2, (country, phrases)
        assert not any(re.fullmatch(r"[^:=]{1,60} ?[:=] ?", value.text[:value.start]) for value in made), country  # no field form in a sentence


def test_the_syntax_of_a_format_is_a_carrier_outside_the_value():
    for entity_id, cues in {"person_signature_block": ("/s/", "Signed:", "Signed by:"), "fax_number": ("Fax:", "Fax", "fax", "Fax no.")}.items():
        for _, made in draws(entity_id, "US"):
            assert made.text.removesuffix(f" {made.value}") in cues and made.cue == made.text.removesuffix(f" {made.value}").rstrip(":"), made
    texts = {made.format: made.text.replace(made.value, "[]") for entity_id in ("person_name_machine_syntax", "email_in_url_or_header", "phone_in_uri_or_app_id",
                                                                               "gps_decimal_degrees", "gps_dms") for _, made in draws(entity_id, "DE")}
    assert texts["vCard"] == "N:[];;;" and re.fullmatch(r"(?i)CN=\[\],OU=\w+,DC=\w+,DC=\w+", texts["LDAP"]) and re.fullmatch(r"\[\] (MR|MRS|MS)", texts["airline reservation"])
    assert texts["mailto link"].startswith("mailto:[]") and re.fullmatch(r"[?&]\w+=\[\]", texts["URL parameter"])
    assert texts["tel link"] == "tel:[]" and texts["WhatsApp JID"] == "[]@s.whatsapp.net" and texts["SIP"].startswith("sip:[]@") and texts["reservation line"] == "SSR CTCM []"
    assert texts["geo URI"] == "geo:[]" and re.fullmatch(r"@\[\],1\dz", texts["map link"]) and texts["GeoJSON order (longitude first)"].endswith("[[]]")
    assert re.fullmatch(r"GPS ?Position: \[\]", texts["EXIF"])


@pytest.mark.parametrize("entity_id", SCOPE)
def test_pieces_have_the_classes_of_their_fields(entity_id):
    """Only the types of PIECES split their span; the pieces are in order, apart, inside the value, and of the expected classes."""
    classes = set()
    for country in served(entity_id):
        for _, made in every_draw(entity_id, country):
            end = made.start
            for part in made.parts:
                assert end <= part.start < part.end <= made.end and made.text[part.start:part.end].strip() == made.text[part.start:part.end], (country, made)
                assert taxonomy.ENTITY[part.entity_type].label_class == part.label_class
                end = part.end
            assert len(made.parts) != 1, made
            classes |= {part.label_class for part in made.parts}
    assert classes == PIECES.get(entity_id, set())


def test_a_structured_address_has_one_piece_per_field():
    for country in ("US", "FR", "DE", "IE", "BR"):
        for context, made in every_draw("address_structured_syntax", country):
            fields = [(part.label_class, made.text[part.start:part.end]) for part in made.parts]
            # The street field is the street line of the home: its street and its house number. Until wave 3 of round 5 the test read the
            # line in the full address of the pool module; the new formats of that address abbreviate the street or put the unit first.
            home = common.home(context)
            assert fields[0][0] == "STREET_ADDRESS" and home.street.upper() in fields[0][1].upper() and home.number.upper() in fields[0][1].upper(), (made, home)
            assert [label for label, _ in fields].count("POSTAL_CODE") == 1 and re.fullmatch(common.POSTCODE_SHAPE[country], dict(fields)["POSTAL_CODE"]), made
            assert all(not re.search(r"[;^\"{}]", text) for _, text in fields), made  # no separator inside a piece
            if made.format == "vCard":
                assert re.fullmatch(r"ADR(;TYPE=(HOME|home))?:;;[^;]+;[^;]+;[^;]*;[^;]+;[^;]+", made.text) and made.value.startswith(";;")
            if made.format == "HL7 v2":
                assert made.text.count("^") == 5 and made.text == made.value
            if made.format == "address split in JSON fields":
                assert re.fullmatch(r'\{"\w+": ?"[^"]+", ?"\w+": ?"[^"]+", ?"\w+": ?"[^"]+"\}', made.text) and len(fields) == 3


def test_a_name_inside_a_host_name_an_address_or_before_an_age_is_a_piece():
    for country in ("US", "FR", "DE", "ES"):
        for context, made in every_draw("person_name_in_identifier", country):
            if made.format == "device name":
                (name,) = [made.text[part.start:part.end] for part in made.parts if part.label_class == "PERSON_NAME"]
                hosts = "".join(made.text[part.start:part.end] for part in made.parts if part.label_class == "HOSTNAME")
                given = re.split(r"[ -]+", common.latin(context.person.given))
                assert name in given + [f"{word}s" for word in given] and re.search(r"Mac|iP|PC|Laptop|Pad|Porta|Notebook", hosts), made
                assert re.fullmatch(r"[A-Za-z0-9.'-]+", made.value) and made.text == made.value
        for context, made in every_draw("email_address_personal", country):
            if made.format == "with display name":
                name, address = (made.text[part.start:part.end] for part in made.parts)
                assert made.text == f"{name} <{address}>" and name == f"{context.person.given} {context.person.family}"
        news = [(context, made) for context, made in draws("age_in_years", country) if made.format == "news style"]
        assert news and not [made for _, made in draws("age_in_years", country, "form") if made.format == "news style"]
        for context, made in news:
            name, age = (made.text[part.start:part.end] for part in made.parts)
            assert name == made.cue == f"{context.person.given} {context.person.family}" and age == str(completed_years(context.person.birth, context.today))
            assert made.text in (f"{name}, {age},", f"{name} ({age})")
    for country in taxonomy.COUNTRY_KEYS:
        for _, made in every_draw("gps_decimal_degrees", country):
            if made.format == "URL parameters":
                latitude, longitude = (made.text[part.start:part.end] for part in made.parts)
                assert re.fullmatch(rf"lat(itude)?={re.escape(latitude)}&(lon|lng|longitude)={re.escape(longitude)}", made.text)


# ------------------------------------------------------------------------------------------ how often a format comes


def share(entity_id: str, country: str, layout: str, form: str) -> float:
    return sum(made.format == form for _, made in draw(entity_id, country, layout, seed=2, count=600)) / 600


def test_formats_come_as_often_as_real_documents_show_them():
    for country in ("US", "FR", "DE", "BR"):
        assert share("date_of_birth_numeric", country, "letter", "ISO") < 0.08 < 0.25 < share("date_of_birth_numeric", country, "csv", "ISO")
        assert share("date_event", country, "letter", "ISO") < 0.1 < 0.25 < share("date_event", country, "json", "ISO")
        assert share("person_name_listed_form", country, "letter", "all lower case in a chat") < 0.1 < 0.25 < share("person_name_listed_form", country, "chat", "all lower case in a chat")
        assert share("email_address_personal", country, "letter", "plus tag") < 0.1 and share("email_address_personal", country, "letter", "name-based") > 0.3
    for country in ("FR", "DE", "ES", "IT", "BR", "MX", "CH_DE"):  # a salary is monthly outside the English-speaking countries
        assert share("salary_or_income", country, "letter", "yearly") < 0.2
    for country in ("US", "GB", "AU"):
        assert 0.45 < share("salary_or_income", country, "letter", "yearly") < 0.75
    for country, mobile in (("FR", "mobile in pairs"), ("DE", "mobile"), ("GB", "mobile"), ("BR", "mobile")):
        assert share(contact.PHONE_TYPE[country], country, "letter", mobile) > 0.35
    assert share("phone_fr", "FR", "letter", "Réunion mobile") < 0.05


# ------------------------------------------------------------------------------------------ the person


def test_names_agree_with_the_person():
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):
        for context, made in every_draw("person_initials", country):
            person = context.person
            assert made.value.startswith(person.given) or made.value.endswith(person.family) or len(made.value) <= 5, made
        for context, made in every_draw("person_name_listed_form", country):
            folded = common.latin(made.value).casefold()
            assert common.latin(context.person.family.translate(contact.MACHINE_LETTERS)).casefold() in folded or context.person.family.casefold() in made.value.casefold()
            if made.format == "embossed card form" and made.text != made.value and len(made.value) >= 5 and context.layout == "prose":  # the title of a card is outside the span
                assert made.text.removesuffix(made.value) in ("MR ", "MRS ", "MS ", "MISS ", "M ", "MME ", "MLLE "), made
        for context, made in every_draw("person_name_machine_syntax", country):
            if made.format == "MRZ":
                assert re.fullmatch(r"[A-Z<]+<<[A-Z<]+", made.value) and "<<<" not in made.value, made
            if made.format == "airline reservation":
                titles = {"M": {"MR"}, "F": {"MRS", "MS"}} if common.age_in_years(context) >= 12 else {"M": {"MSTR"}, "F": {"MISS"}}
                assert re.fullmatch(r"[A-Z]+/[A-Z]+", made.value) and made.text.removeprefix(made.value).strip() in titles[context.person.sex], made
        for context, made in every_draw("person_signature_block", country):
            assert made.value.endswith(context.person.family) and made.text != made.value, made


def test_e_mail_addresses_have_a_valid_shape_and_use_the_name():
    address = re.compile(r"[A-Za-z0-9._+=-]+@([a-z0-9-]+\.)+[a-z]{2,}")
    for country in taxonomy.COUNTRY_KEYS:
        for entity_id in ("email_address_personal", "email_address_work", "email_role_mailbox", "email_in_url_or_header"):
            for context, made in every_draw(entity_id, country):
                value = unquote(address_of(made))
                if made.format.startswith("airline"):
                    assert re.fullmatch(r"[A-Z0-9./]+//[A-Z0-9./]+", made.value), made
                    value = value.replace("//", "@").replace("./", "-").replace("..", "_").lower()
                assert address.fullmatch(value) and ".." not in value, (entity_id, country, made)
                if entity_id == "email_role_mailbox":
                    assert value.split("@")[0] in {word for words in contact.ROLE_WORDS[context.lang].values() for word in words} | {
                        word for by_lang, _ in contact.TEAM_WORDS.values() for word in by_lang[context.lang]}
                elif made.format != "rewritten return path":
                    words = [common.ascii_lower(word) for word in re.split(r"[ -]+", context.person.family)]
                    kept = [common.ascii_lower(context.person.family), *(word for word in words if len(word) >= 3)]  # never a short particle alone
                    assert any(surname in value.split("@")[0].lower() for surname in kept), (context.person, made)
                if made.format == "URL parameter":
                    assert "@" not in made.value and "%40" in made.value
    reserved = sum(made.value.endswith(contact.RESERVED_DOMAINS) for _, made in draws("email_address_personal", "US"))
    assert 0 < reserved < DRAWS // 4  # a minority of reserved domains


def address_of(made: Made) -> str:
    """The e-mail address of a value: its EMAIL piece, or the value. An address in words is the address that it spells (written again here:
    the word for the at sign and for each dot of the domain, in the six languages)."""
    address = next((made.text[part.start:part.end] for part in made.parts if part.label_class == "EMAIL"), made.value)
    if made.format != "written in words":
        return address
    local, domain = re.split(r" (?:at|arobase|arroba|chiocciola) ", address, maxsplit=1)
    return f"{local}@{re.sub(r' (?:dot|point|punto|Punkt|ponto) ', '.', domain)}"


def test_a_person_has_one_personal_address_and_one_employer():
    """The address that a person holds once is the same for every maker and every draw (common.owned): only the digits and the
    plus tag of a format come after its name part."""
    rng = random.Random(7)
    for country in ("US", "FR", "ES", "DE", "IT", "PT"):
        for _ in range(60):
            context = a_context(rng, "email_address_work", country, "letter")  # a person of working age
            personal = {re.sub(r"(\d+|\+[a-z]+)@", "@", address_of(makers.make("email_address_personal", rng, context))) for _ in range(8)}
            assert len(personal) == 1, personal
            link = makers.make("email_in_url_or_header", rng, context)  # a sheet without an address: the personal address of the person
            if link.format in ("mailto link", "URL parameter"):
                assert {unquote(link.value)} == personal
            assert len({address_of(makers.make("email_address_work", rng, context)).split("@")[1] for _ in range(8)}) == 1


def test_a_link_holds_the_address_of_the_sheet():
    rng = random.Random(8)
    for country in ("US", "FR", "DE", "BR"):
        for entity_id in ("email_address_personal", "email_address_work", "email_role_mailbox"):
            for context, made in draws(entity_id, country)[:60]:
                address = address_of(made)
                link = makers.make("email_in_url_or_header", rng, with_value(context, entity_id, made))
                local, domain = address.split("@")
                expected = {"mailto link": address, "URL parameter": address.replace("@", "%40").replace("+", "%2B"),
                            "airline reservation syntax (SSR CTCE), // for @": address.replace("@", "//").replace("_", "..").replace("-", "./").upper()}
                if link.format == "rewritten return path":
                    assert f"{local}={domain}@" in link.value
                else:
                    assert link.value == expected[link.format], (address, link)
                assert not link.format.startswith("airline") or address == address.lower() and "+" not in address
    assert makers.AFTER["email_in_url_or_header"] == ("email_address_personal", "email_address_work", "email_role_mailbox", *common.ORGANISATION_TYPES)


def test_code_inserts_a_long_header_address():
    """A string of more than 60 characters without a space is put into the document by code (Made.insert); the other links are copied."""
    long_ones = 0
    for country in ("US", "FR", "DE", "BR"):
        for layout in ("prose", "email", "form", "csv"):
            for _, made in draws("email_in_url_or_header", country, layout):
                long = max(map(len, made.text.split())) > 60
                assert made.insert == long, made
                long_ones += long
    assert long_ones > 50


def test_birth_dates_agree_with_the_person():
    for country in taxonomy.COUNTRY_KEYS:
        lang = LANGUAGE[country]
        for context, made in every_draw("date_of_birth_numeric", country):
            birth, numbers = context.person.birth, digits_of(made.value)
            expected = {"ISO": [birth.year, birth.month, birth.day], "US month first": [birth.month, birth.day, birth.year],
                        "two-digit year": [birth.month, birth.day, birth.year % 100] if country == "US" else [birth.day, birth.month, birth.year % 100]}
            assert numbers == expected.get(made.format, [birth.day, birth.month, birth.year]), (country, birth, made)
            assert (made.format == "day first") <= (country != "US") and ("/" in made.value) <= (lang != "de"), (country, made)
        for context, made in every_draw("date_of_birth_written", country):
            birth = context.person.birth
            assert made.format == lang and train_sheets.MONTHS[lang][birth.month - 1] in made.value
            assert sorted(digits_of(made.value)) == sorted([birth.day, birth.year]), (birth, made)
        for context, made in every_draw("date_of_birth_compact", country):
            birth = context.person.birth
            month = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")[birth.month - 1]
            expected = {"HL7 and FHIR": f"{birth:%Y%m%d}", "MRZ field": f"{birth:%y%m%d}", "airline and GEDCOM": f"{birth.day:02d}{month}{birth.year % 100:02d}",
                        "GEDCOM": f"{birth.day} {month} {birth.year}"}
            assert made.value == expected[made.format]
        for context, made in every_draw("birth_year_or_partial_date", country):
            birth = context.person.birth
            assert digits_of(made.value) == ([birth.day] if made.format == "day and month" else [birth.year]), (birth, made)


def test_ages_agree_with_the_birth_date_and_the_document_date():
    for country in taxonomy.COUNTRY_KEYS:
        for context, made in every_draw("age_in_years", country):
            age = next((made.text[part.start:part.end] for part in made.parts if part.label_class == "AGE"), made.value)
            assert digits_of(age) == [completed_years(context.person.birth, context.today)], (context.person.birth, context.today, made)
            assert made.format != "clinical" or context.lang == "en"
        for context, made in every_draw("age_of_infant", country):
            birth, today = context.person.birth, context.today
            days, months = (today - birth).days, (today.year - birth.year) * 12 + today.month - birth.month - (today.day < birth.day)
            count, unit = digits_of(made.value)[0], made.value.split()[1]
            units = {name: key for key, names in contact.UNIT_WORDS[context.lang].items() for name in names}
            assert count == {"day": days, "week": days // 7, "month": months}[units[unit]], (days, made)
            assert (units[unit] == "day") == (days < 14) and (units[unit] == "month") == (days >= 91), (days, made)


def test_a_person_who_cannot_have_the_value_is_unfit():
    """The sheet builder catches Unfit and picks another entity type. Unfit is no ValueError: a wrong call stays an error."""
    pools = POOLS["US"]
    baby = Person("Tessa", "Morgan", "F", TODAY - datetime.timedelta(days=200), pools["place"][0])
    adult = Person("Tessa", "Morgan", "F", datetime.date(1987, 3, 14), pools["place"][0])
    child = Person("Tessa", "Morgan", "F", datetime.date(2015, 3, 14), pools["place"][0])
    unborn = Person("Tessa", "Morgan", "F", TODAY + datetime.timedelta(days=1), pools["place"][0])
    nameless = Person("玲", "王", "F", datetime.date(1987, 3, 14), pools["place"][0])
    assert not issubclass(Unfit, ValueError)
    for entity_id, person in (("age_in_years", baby), ("age_of_infant", adult), ("date_of_employment", child), ("age_in_years", unborn),
                              ("age_of_infant", unborn), ("height_or_weight", unborn), ("date_of_death", unborn), ("date_of_care_event", unborn),
                              ("email_address_personal", nameless), ("email_address_work", nameless)):
        for layout in LAYOUTS:
            with pytest.raises(Unfit):
                makers.make(entity_id, random.Random(1), Context("en", "US", layout, person, pools, TODAY))
    assert makers.make("age_in_years", random.Random(1), Context("en", "US", "form", adult, pools, TODAY)).value.startswith("39")


def parsed(context: Context, value: str) -> datetime.date:
    """The date that a value in digits or with the month in words spells, in the order of the country."""
    numbers = digits_of(value)
    if len(numbers) == 3:
        first, second, year = numbers
        return datetime.date(year, first, second) if context.country == "US" else datetime.date(year, second, first)
    month = next(index for index, name in enumerate(contact.MONTHS[context.lang], 1) if name in value)
    return datetime.date(max(numbers), month, min(numbers))


def test_dates_of_a_person_keep_their_order():
    for country in ("US", "FR", "DE", "ES", "IT", "BR"):
        for context, made in every_draw("date_of_death", country):
            assert context.person.birth <= parsed(context, made.value) <= context.today, (context.person.birth, context.today, made)
            assert (made.format == "obituary form") == (made.text[0] in "†✝") and made.text.endswith(made.value)
        for context, made in every_draw("date_of_employment", country):
            years = [number for number in digits_of(made.value) if number > 31]
            assert years and all(context.person.birth.year + 16 <= year <= context.today.year for year in years), (context.person.birth, made)
            assert made.format != "range in a CV" or years[0] < years[1]
        for context, made in every_draw("date_of_care_event", country):
            if made.format != "appointment":
                assert context.person.birth <= parsed(context, made.value) <= context.today, made
        for _, made in every_draw("datetime_timestamp", country):
            assert re.search(r"\d\d:\d\d:\d\d", made.value) and (made.format != "ISO 8601" or datetime.datetime.fromisoformat(made.value))
    recent = [(context.today - parsed(context, made.value)).days for context, made in draws("date_of_death", "FR")]
    assert sorted(recent)[len(recent) // 2] < 2 * 365  # a document names a death of the last years


def test_dates_keep_their_order_against_the_date_of_death_of_the_sheet():
    rng = random.Random(9)
    for country in ("US", "FR", "DE", "BR"):
        for entity_id in ("date_of_care_event", "date_of_employment"):
            for context, death in draws("date_of_death", country)[:150]:
                if entity_id == "date_of_employment" and completed_years(context.person.birth, parsed(context, death.value)) < 17:
                    continue
                made = makers.make(entity_id, rng, with_value(context, "date_of_death", death))
                last = parsed(context, death.value)
                if made.format == "range in a CV":
                    assert digits_of(made.value)[-1] <= last.year
                elif made.format == "appointment":  # day and month without the year: inside the 120 days before the death
                    day = parsed(context, f"{made.value} {last.year}")
                    day = day if day <= last else day.replace(year=last.year - 1)
                    assert 0 <= (last - day).days <= 120, (death, made)
                else:
                    assert parsed(context, made.value) <= last, (death, made)
    assert makers.AFTER["date_of_care_event"] == makers.AFTER["date_of_employment"] == ("date_of_death",)


def mrz_date(value: str) -> datetime.date:
    return datetime.date(2000 + int(value[:2]), int(value[2:4]), int(value[4:]))


def test_issue_and_expiry_are_the_days_of_one_document():
    """The issue day and the expiry day of a person are 5 or 10 years apart, the issue day is not after the document date, and the
    expiry day is the one of the machine-readable zone of the sheet."""
    rng = random.Random(10)
    for country in ("US", "FR", "DE", "IT", "BR"):
        for _ in range(150):
            context = a_context(rng, "date_of_issue_or_expiry", country, "letter")
            days = {}
            for made in (makers.make("date_of_issue_or_expiry", rng, context) for _ in range(12)):
                days.setdefault("issue" if made.format == "issue" else "expiry", set()).add(mrz_date(made.value) if made.format == "MRZ form" else parsed(context, made.value))
            assert all(len(found) == 1 for found in days.values()), days
            if len(days) == 2:
                (issue,), (expiry,) = days["issue"], days["expiry"]
                assert context.person.birth <= issue <= context.today and issue < expiry
                assert issue == context.person.birth or expiry.year - issue.year in (5, 10), (issue, expiry)
                assert (issue, expiry) == (common.issue_day(context.person, context.today), common.valid_until(context.person, issue))
    # the lines of a passport zone and of a card zone (ICAO 9303) with the expiry date 11 June 2031 at its place
    zones = {"mrz_passport_td3": "P<UTOMORGAN<<TESSA" + "<" * 26 + "\n" + "L898902C36UTO8703142F3106117" + "<" * 14 + "06",
             "mrz_id_card_td1": "I<UTOD231458907" + "<" * 15 + "\n" + "8703142F3106117UTO" + "<" * 11 + "6\n" + "MORGAN<<TESSA" + "<" * 17}
    for entity_id, zone in zones.items():
        for _ in range(40):
            context = with_value(a_context(rng, "date_of_issue_or_expiry", "FR", "letter"), entity_id, makers.whole(zone, "zone"))
            if common.issue_day_before(context.person, datetime.date(2031, 6, 11)) > context.today:  # the zone is not the one of this person
                with pytest.raises(Unfit):
                    makers.make("date_of_issue_or_expiry", rng, context)
                continue
            made = makers.make("date_of_issue_or_expiry", rng, context)
            if made.format == "MRZ form":
                assert made.value == "310611"
            elif made.format == "expiry":
                assert parsed(context, made.value) == datetime.date(2031, 6, 11)
            else:
                assert context.person.birth <= parsed(context, made.value) <= context.today
    assert set(makers.AFTER["date_of_issue_or_expiry"]) == {"mrz_passport_td3", "mrz_td2_or_visa", "mrz_id_card_td1"}


def test_the_issue_date_and_the_card_number_of_a_person_name_one_issue_day():
    """A French card of 1995 to 2021 starts with the year and the month of its issue. The issue date of the same person, made without
    the card on the sheet, names that month: one function owns the issue day (common.issue_day)."""
    rng, compared = random.Random(12), 0
    for _ in range(400):
        context = a_context(rng, "date_of_issue_or_expiry", "FR", "form")
        card = makers.make("fr_cni_number", rng, context)
        date = makers.make("date_of_issue_or_expiry", rng, context)
        if card.format.startswith("card 1995-2021") and date.format == "issue":
            compared += 1
            assert card.value[:4] == f"{parsed(context, date.value):%y%m}", (card.value, date.value)
    assert compared >= 20


def test_body_sizes_fit_the_age():
    for country in ("US", "FR", "DE", "MX"):
        for context, made in every_draw("height_or_weight", country):
            years = completed_years(context.person.birth, context.today)
            centimetres = re.fullmatch(r"(\d+) cm", made.value)
            if centimetres:
                assert (150 <= int(centimetres[1]) <= 198) if years >= 18 else (40 <= int(centimetres[1]) <= 198), (years, made)
            kilograms = re.fullmatch(r"(\d+)([.,]\d)? kg", made.value)
            if kilograms:
                assert (48 <= int(kilograms[1]) <= 120) if years >= 18 else (2 <= int(kilograms[1]) <= 75), (years, made)
            assert (made.format == "US") <= (country == "US") and (made.format == "de") <= (context.lang == "de")
            heights = {label for labels, _ in contact.HEIGHT_CARRIERS.values() for label in labels}
            if context.layout != "prose":  # a height has a height label and a weight a weight label
                assert (made.cue in heights) == bool(re.search(r" cm$| m$|'|in|ft", made.value)), made


# ------------------------------------------------------------------------------------------ numbering plans and formats


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_phone_numbers_follow_the_numbering_plan(country):
    entity_id = contact.PHONE_TYPE[country]
    values = [made.value if made.format != contact.WITH_EXTENSION or entity_id in OWN_EXTENSION_FORMS else EXTENSION_TAIL.sub("", made.value)
              for _, made in every_draw(entity_id, country)]
    for value in values:
        assert re.fullmatch(NUMBERING_PLANS[country], plain_number(value)), (country, value)
        if country in ("US", "CA", "QC"):
            exchange = re.sub(r"\D", "", value.split("x")[0].split("ext")[0])[-7:-4]
            assert not exchange.endswith("11"), value
    if country in FICTION_RANGES:
        fiction = sum(bool(re.search(FICTION_RANGES[country], value)) for value in values)
        assert 0 < fiction < len(values) // 4, (country, fiction)  # a minority


AREA_IN_EVERY_NUMBER = ("US", "CA", "QC", "MX", "AR", "BR")  # the mobile lines of these plans have an area code too
# The phone types whose format "with extension" has a form of the country (x204 in the US, the extension after a hyphen in Germany and
# Austria): NUMBERING_PLANS holds it. Every other type writes the extension word of the language and the extension behind a fixed line.
OWN_EXTENSION_FORMS = ("phone_us", "phone_de", "phone_at")
EXTENSION_TAIL = re.compile(r",? (?:ext\.?|x|extension|poste|extensión|int\.|Durchwahl|DW|App\.|interno|extensão|ramal|r\.) ?(\d{2,5})$")


def national_digits(country: str, number: str, in_a_link: bool = False) -> str:
    """The digits of a number without the calling code, the trunk zero and the marks of a mobile line (Argentina: 9, Mexico: 1). A link
    holds the digits with the calling code already."""
    digits = (number.lstrip("+") if in_a_link else contact._dialled(country, number))[len(contact.CALLING_CODES[country]):]
    if country == "MX":
        return digits[-10:]
    return digits.removeprefix("9") if country == "AR" else digits.removeprefix("0") if country == "IT" else digits


@pytest.mark.parametrize("country", sorted(contact.REGION_AREAS))
def test_a_number_with_an_area_code_has_a_code_of_the_home(country):
    """The lead's decision D19. Pilot 3: 9 of 12 documents with places that disagree showed a phone of another region ("021" Lausanne for a
    home in Sursee, "0351" Córdoba for Chascomús, "(51)" Porto Alegre for Goiânia); before, only the North American plan had a table. Now
    the phone, the fax, the extension and the number in a link take the area code from the town or the region of the home, in every
    country with area codes. 300 draws per type; a mobile number has no area code in most plans and is not checked there."""
    checked, regions = 0, set()
    for entity_id in (contact.PHONE_TYPE[country], "fax_number", "phone_extension", "phone_in_uri_or_app_id"):
        for index in range(300):
            rng = random.Random(f"area|{entity_id}|{country}|{index}")
            context = a_context(rng, entity_id, country, "prose")
            try:
                made = makers.make(entity_id, rng, context)
            except makers.Unfit:
                continue
            home = common.home(context)
            number = re.split(r",? [^\d\s()+./-]", made.value)[0]  # without the extension word
            with_area = country in AREA_IN_EVERY_NUMBER or entity_id in ("fax_number", "phone_extension") or "landline" in made.format or made.format == "with extension"
            if home.special == common.MILITARY_MAIL or not with_area or (country == "FR" and number.startswith("09")):
                continue
            allowed = contact.TOWN_AREAS.get(country, {}).get(home.place["city"]) or contact.REGION_AREAS[country][
                home.place["region"] if country in contact.STATE_CODE_KEYS else home.area.region]
            national = national_digits(country, number, in_a_link=entity_id == "phone_in_uri_or_app_id")
            assert any(national.startswith(entry.replace(" ", "")) for entry in allowed), (home.place["city"], home.area.region, made.value)
            checked, _ = checked + 1, regions.add(home.area.region)
    assert checked >= 250 and len(regions) >= min(8, len(contact.REGION_AREAS[country]) - 1), (checked, regions)
    linked = common._links(country)[0]
    of_the_pool = {place["region"] if country in contact.STATE_CODE_KEYS else common.area(country, place).region
                   for place in POOLS[country]["place"] if (place["city"], place["postcode"]) in linked}
    assert of_the_pool <= set(contact.REGION_AREAS[country])  # every region of the place pool has its codes


def test_one_person_has_one_area_code_and_a_town_of_the_table_its_own():
    """Hameln has 05151, not 0511 of Hannover in the same Land; the fax of a person has the area code of the phone."""
    assert contact.TOWN_AREAS["DE"]["Hameln"] == ("5151",) and "5151" not in contact.REGION_AREAS["DE"]["Niedersachsen"]
    for country in ("DE", "IT", "BR", "US"):
        for index in range(60):
            rng = random.Random(f"one area|{country}|{index}")
            context = a_context(rng, "fax_number", country, "prose")
            assert len({contact._home_area(context) for _ in range(3)}) == 1 and contact._home_area(context) in contact._home_areas(context)
    assert contact._with_first_digits("(0{area}) N### ####", "79460") == "(0{area}) 7946 0###"


def test_a_fax_and_an_extension_have_a_fixed_line_of_every_area():
    for country in served("fax_number"):
        for _, made in every_draw("fax_number", country):
            assert re.fullmatch(NUMBERING_PLANS[country], plain_number(made.value)), (country, made)
        for _, made in every_draw("phone_extension", country):
            number, word = re.fullmatch(r"(.+?),? ([^\d ]+\.?) ?\d{2,5}", made.value).groups()
            assert re.fullmatch(NUMBERING_PLANS[country], plain_number(number)), (country, made)
            assert made.cue == word or made.text.startswith(made.cue), made  # the extension word, or the field label
    for country in ("BE", "AR", "AT", "PT", "IE", "CH_DE", "IT"):
        found = Counter(national_digits(country, made.value)[:2] for _, made in draws("fax_number", country))
        assert len(found) >= 5 and max(found.values()) < 0.6 * DRAWS, (country, found)  # not one city


def test_a_link_holds_the_number_of_the_sheet():
    """The digits of the sheet number with the calling code and no separators, without the trunk zero and without a US extension."""
    rng = random.Random(11)
    for country in taxonomy.COUNTRY_KEYS:
        entity_id = contact.PHONE_TYPE[country]
        for context, phone in draws(entity_id, country):
            link = makers.make("phone_in_uri_or_app_id", rng, with_value(context, entity_id, phone))
            digits = link.value.lstrip("+")
            national = re.sub(r"\D", "", EXTENSION_TAIL.sub("", phone.value))
            assert re.fullmatch(DIALLED[country], digits), (country, phone, link)
            assert digits.endswith(national[-6:]) and link.value.startswith("+") == (link.format in ("tel link", "SIP")), (phone, link)
        for _, link in draws("phone_in_uri_or_app_id", country):  # a sheet without a phone number: a mobile number of the country
            assert re.fullmatch(DIALLED[country], link.value.lstrip("+")), (country, link)
    assert contact._dialled("FR", "0692 12 34 56") == "262692123456" and contact._dialled("AR", "(0351) 15 423-4567") == "5493514234567"
    assert contact._dialled("IT", "06 1234 5678") == "390612345678" and contact._dialled("GB", "+44 (0)7700 900123") == "447700900123"
    assert contact._dialled("US", "614-555-0147 x204") == "16145550147" and contact._dialled("DE", "030 23125-456") == "493023125456"
    assert set(makers.AFTER["phone_in_uri_or_app_id"]) == set(contact.PHONE_PATTERNS)


def test_foreign_numbers_have_a_calling_code_outside_the_project():
    for country in ("US", "FR", "DE", "BR"):
        for _, made in every_draw("phone_other_country", country):
            assert re.fullmatch(r"(\+|00)(31|48|212|91|90)\d{8,12}", re.sub(r"[ -]", "", made.value)), made


# country -> (south, north, west, east) of a box around the country, in degrees: a region point outside it is a typing error. The islands and
# the lands overseas of France, Spain and Portugal lie outside the box of the main land.
COUNTRY_BOXES = {
    "US": (18.0, 72.0, -180.0, -66.0), "GB": (49.8, 61.0, -8.7, 1.8), "IE": (51.3, 55.5, -10.7, -5.9), "AU": (-44.0, -10.0, 112.0, 154.0),
    "CA": (41.5, 84.0, -141.0, -52.0), "FR": (41.3, 51.2, -5.2, 9.7), "BE": (49.4, 51.6, 2.5, 6.5), "CH_FR": (45.8, 47.9, 5.9, 10.5),
    "QC": (44.9, 62.6, -79.8, -57.0), "ES": (35.9, 43.9, -9.4, 4.4), "MX": (14.5, 32.8, -118.5, -86.6), "AR": (-55.2, -21.7, -73.7, -53.6),
    "CO": (-4.3, 13.5, -82.0, -66.8), "DE": (47.2, 55.1, 5.8, 15.1), "AT": (46.3, 49.1, 9.4, 17.2), "CH_DE": (45.8, 47.9, 5.9, 10.5),
    "IT": (35.4, 47.1, 6.6, 18.6), "PT": (36.9, 42.2, -9.6, -6.1), "BR": (-33.8, 5.3, -74.0, -34.7),
}
OVERSEAS = {"La Réunion", "Mayotte", "Guadeloupe", "Martinique", "Guyane", "Las Palmas", "Santa Cruz de Tenerife", "Ceuta", "Melilla", "Açores", "Madeira"}


def test_positions_are_valid_and_inside_the_region_of_the_home():
    """The lead's decision D19: a position of a person lies in the region of the home (pilot 3: a point in the Entlebuch beside an address
    in Zürich). Before, a point was drawn in a box over the whole country."""
    for country in taxonomy.COUNTRY_KEYS:
        south, north, west, east = COUNTRY_BOXES[country]
        for region, (latitude, longitude) in contact.REGION_POINTS[country].items():
            assert region in OVERSEAS or (south <= latitude <= north and west <= longitude <= east), (country, region)
        linked = common._links(country)[0]
        assert {common.area(country, place).region for place in POOLS[country]["place"] if (place["city"], place["postcode"]) in linked} <= set(
            contact.REGION_POINTS[country])
        regions = set()
        for context, made in every_draw("gps_decimal_degrees", country):
            numbers = [float(number) for number in re.findall(r"-?\d+\.\d{4,}", made.value)]
            latitude, longitude = numbers[::-1] if made.format.startswith("GeoJSON") else numbers
            if common.home(context).special == common.MILITARY_MAIL:
                continue
            of_home = contact.REGION_POINTS[country][common.home(context).area.region]
            assert abs(latitude - of_home[0]) <= contact.POSITION_SPREAD + 1e-4 and abs(longitude - of_home[1]) <= contact.POSITION_SPREAD + 1e-4, (country, made)
            regions.add(common.home(context).area.region)
        assert len(regions) >= min(5, len(contact.REGION_POINTS[country]))
        for context, made in every_draw("gps_dms", country):
            parts = [float(number) for number in re.findall(r"\d+(?:\.\d+)?", made.value)]
            size = 2 if made.format == "decimal minutes" else 3
            assert len(parts) == 2 * size and all(part < 60 for index, part in enumerate(parts) if index % size), made
            if common.home(context).special == common.MILITARY_MAIL:
                continue
            of_home = contact.REGION_POINTS[country][common.home(context).area.region]
            assert abs(parts[0] * (-1 if "S" in made.value else 1) - of_home[0]) <= 1.1, (country, made)  # the whole degrees
        for _, made in every_draw("geo_short_code", country):
            shape = {"plus code": r"[23456789CFGHJMPQRVWX]{8}\+[23456789CFGHJMPQRVWX]{2}", "geohash, 9 characters": r"[0-9b-hjkmnp-z]{9}",
                     "UK grid reference": r"[HNST][A-HJ-Z] ?(\d{3} ?\d{3}|\d{4} ?\d{4}|\d{5} ?\d{5})", "cell id MCC-MNC-LAC-CID": r"\d{3}-\d{2,3}-\d{1,5}-\d{1,9}"}
            assert re.fullmatch(shape[made.format], made.value) and (made.format == "UK grid reference") <= (country == "GB"), (country, made)
            assert made.cue.lower().replace("-", " ").split()[0] in made.format.lower() or made.cue in ("Open Location Code", "OS grid reference", "Grid ref", "CGI"), made


def test_short_codes_match_published_examples():
    """The encoding test data of Open Location Code and the geohash example of Wikipedia."""
    assert contact._plus_code(20.3700625, 2.7821875) == "7FG49QCJ+2V"
    assert contact._plus_code(47.0000625, 8.0000625) == "8FVC2222+22"
    assert contact._plus_code(-41.2730625, 174.7859375) == "4VCPPQGP+Q9"
    assert contact._geohash(57.64911, 10.40744, 11) == "u4pruydqqvj"


def test_amounts_use_the_number_format_of_the_country():
    for country, number in AMOUNTS.items():
        for entity_id in ("salary_or_income", "balance_or_debt", "tax_or_asset_fact"):
            for _, made in every_draw(entity_id, country):
                assert re.fullmatch(rf"\D*?({number})\D*", made.value), (country, made)
    for country in ("US", "DE", "BR", "GB"):
        low, high = {"US": (300, 850), "DE": (0, 100), "BR": (0, 1000), "GB": (0, 999)}[country]
        assert all(low <= float(re.match(r"[\d,]+", made.value)[0].replace(",", ".")) <= high for _, made in every_draw("credit_score", country))


def test_national_scales_and_closed_sets():
    assert {made.value for _, made in every_draw("religion_admin_code", "DE")} == {"rk", "ev", "lt", "rf", "ak", "is", "vd"}
    assert {made.value for _, made in every_draw("religion_admin_code", "AT")} == {"röm.-kath.", "evang. A.B.", "evang. H.B."}
    assert all(re.fullmatch(r"\d{1,2}(,\d{1,2})?/20", made.value) and float(made.value[:-3].replace(",", ".")) <= 20 for _, made in every_draw("grade_or_mark", "FR"))
    assert all(re.fullmatch(r"[1-5](,\d)?[+-]?", made.value) for _, made in every_draw("grade_or_mark", "DE"))
    assert all(2.0 <= float(made.value.split("/")[0]) <= 4.0 and re.search("GPA|Grade point average", made.text) for _, made in every_draw("grade_or_mark", "US"))
    blood = [made.value for _, made in every_draw("blood_type", "US")]
    assert blood and all(re.fullmatch(r"(A|B|AB|O)(\+|-| positive| negative| pos| neg| Rh\+| Rh-)", value) for value in blood)
    for _, made in every_draw("po_box", "DE") + every_draw("po_box", "QC") + every_draw("po_box", "BR"):
        assert re.fullmatch(r"(Postfach|C\.P\.|CP|Case postale|Caixa Postal|Cx\. Postal) [\d ]+", made.value), made
    for country in served("address_unit"):
        assert all(re.search(r"\d", made.value) and len(made.value) > 12 for _, made in every_draw("address_unit", country))


def test_a_dose_is_a_usual_dose_of_the_drug_of_the_sheet():
    rng = random.Random(12)
    amount = re.compile(r"(\d+(?:[.,]\d+)?) (mg|g|µg|mcg|micrograms)")
    for country, name, doses in (("US", "sertraline", {"50", "100"}), ("FR", "lévothyroxine", {"25", "50", "75", "100"}), ("DE", "Amoxicillin", {"500", "1000", "1"}),
                                 ("ES", "amlodipino", {"5", "10"}), ("IT", "bisoprololo", {"2.5", "5", "10"}), ("BR", "sinvastatina", {"10", "20", "40"})):
        drug = makers.inside(f"takes {name}", name, "generic name")
        for layout in LAYOUTS:
            made = [makers.make("medication_dose", rng, with_value(a_context(rng, "medication_dose", country, layout), "medication_name", drug)) for _ in range(120)]
            assert {found[1].replace(",", ".") for value in made for found in [amount.search(value.value)] if found} <= doses, (country, name)
            assert all(value.value.startswith(f"{name} ") for value in made if value.format == "with the drug")
            # beside the field of the drug a form or a table holds the dose alone (the record names the drug once)
            assert {value.format for value in made} >= {"shorthand"} | ({"with the drug"} if layout == "prose" else set())
            assert layout == "prose" or "with the drug" not in {value.format for value in made}
    for country, name in (("US", "statins"), ("FR", "insuline"), ("DE", "Asthmaspray")):  # a class of drugs, a drug without a known dose: no amount
        drug = makers.inside(f"on {name}", name, "class")
        made = [makers.make("medication_dose", rng, with_value(a_context(rng, "medication_dose", country, "letter"), "medication_name", drug)) for _ in range(120)]
        assert not [value for value in made if amount.search(value.value)] and {value.format for value in made} <= {"with the drug", "de"}
        assert all(value.value.startswith(f"{name} ") for value in made if value.format == "with the drug")
    assert makers.AFTER["medication_dose"] == tuple(common.CONDITION_FIELDS) and "medication_name" in common.CONDITION_FIELDS
    assert {contact._drug_stem(name) for name in ("amoxicilline", "Amoxicillin", "amoxicilina", "amoxicillina")} == {"amoxicilin"}


# ---- one column of a record set ----

def a_column(entity_id: str, country: str, seed: int, rows: int = 30) -> tuple[Made, list[tuple[Context, Made]]]:
    """A first value on the layout "csv", then values for other persons of the same document that are made with the first value in Context.column."""
    rng = random.Random(f"column:{entity_id}:{country}:{seed}")
    first_context = a_context(rng, entity_id, country, "csv")
    first, made = makers.make(entity_id, rng, first_context), []
    for _ in range(rows):
        person = a_person(rng, country, first_context.today, AGE_DAYS.get(entity_id, (18 * 366, 95 * 365)))
        context = dataclasses.replace(first_context, person=person, column={entity_id: first})
        try:
            made.append((context, makers.make(entity_id, rng, context)))
        except Unfit:
            pass
    return first, made


DATE_SHAPES = {  # format -> the shape of a value, with "S" for the separator of the first row
    "ISO": r"\d{4}-\d\d-\d\d", "numeric": r"\d{1,2}S\d{1,2}S\d{4}", "day first": r"\d{1,2}S\d{1,2}S\d{4}", "US month first": r"\d{1,2}S\d{1,2}S\d{4}",
    "two-digit year": r"\d{1,2}S\d{1,2}S\d\d", "dotted (de, CH, IT)": r"\d\d\.\d\d\.\d{4}", "ISO 8601": r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d.*",
    "log style": r"\d\d/[A-Z][a-z]{2}/\d{4}:\d\d:\d\d:\d\d [+-]\d{4}", "syslog": r"[A-Z][a-z]{2} [ \d]\d \d\d:\d\d:\d\d", "MRZ form": r"\d{6}",
    "HL7 and FHIR": r"\d{8}", "airline and GEDCOM": r"\d\d[A-Z]{3}\d\d", "MRZ field": r"\d{6}", "GEDCOM": r"\d{1,2} [A-Z]{3} \d{4}",
}


def test_a_date_column_has_one_format_and_one_way_of_writing():
    """Before, 571 of 635 date columns of record sets held more than one format (ISO, syslog and Apache moments in one column)."""
    formats = Counter()
    for entity_id in ("date_event", "datetime_timestamp", "date_of_birth_numeric", "date_of_birth_compact", "date_of_issue_or_expiry", "date_of_care_event",
                      "date_of_death", "date_of_employment"):
        for country in ("US", "FR", "DE", "IT", "BR"):
            for seed in range(25):
                first, made = a_column(entity_id, country, seed)
                assert len(made) >= 25 and all((row.format, row.cue, row.style) == (first.format, first.cue, first.style) for _, row in made)
                formats[entity_id, first.format] += 1
                separator = next((char for char in first.value if not char.isalnum()), "")
                if first.format in DATE_SHAPES and '"month in words"' not in first.style:
                    shape = DATE_SHAPES[first.format].replace("S", re.escape(separator))
                    assert all(re.fullmatch(shape, row.value) for row in (first, *(row for _, row in made))), (first, made[0][1])
                if '"DD' in first.style or '"MM' in first.style or first.format in ("ISO", "ISO 8601", "log style", "dotted (de, CH, IT)"):  # every value has the length of the first row
                    assert {len(row.value) for _, row in made} <= {len(first.value), len(first.value) + 4 * (first.format == "ISO 8601")}, (first, made[0][1])
                words = [bool(re.search(r"[^\W\d]{3}", row.value)) for row in (first, *(row for _, row in made))]
                assert len(set(words)) == 1, (first, made[0][1])  # a month in words in every row, or in none
    # a cell and a field hold no moment in the form of a log line (sheet reading of round 3: a web server stamp in release metadata and in a device message)
    assert {format for entity_id, format in formats if entity_id == "datetime_timestamp"} == {"ISO 8601"}
    rng = random.Random("syslog")
    in_logs = {makers.make("datetime_timestamp", rng, a_context(rng, "datetime_timestamp", "US", "log")).format for _ in range(200)}
    in_forms = {makers.make("datetime_timestamp", rng, a_context(rng, "datetime_timestamp", "US", "form")).format for _ in range(200)}
    assert in_logs == {"ISO 8601", "log style", "syslog"} and in_forms == {"ISO 8601"}
    assert formats["date_event", "ISO"] and formats["date_event", "numeric"] and not formats["date_event", "written"]  # a csv file: a program writes digits


def test_a_column_of_amounts_has_one_currency_form_and_groups_and_cents_as_the_first_row():
    for entity_id in ("salary_or_income", "balance_or_debt", "tax_or_asset_fact"):
        for country in ("US", "FR", "DE", "CH_DE", "BR", "CO"):
            money, ways = contact.MONEY[country], set()
            for seed in range(25):
                first, made = a_column(entity_id, country, seed)
                rows = [first, *(row for _, row in made)]
                ways.add(first.style)
                assert len({re.sub(r"\d[\d.,' ]*\d|\d", "N", row.value) for row in rows}) == 1, (first.value, made[0][1].value)  # the currency and its place
                assert len({bool(re.search(re.escape(money.decimal) + r"\d\d(?!\d)", row.value)) for row in rows}) == 1, (first.value, made[0][1].value)
                grouped = {bool(re.search(r"\d" + re.escape(money.thousands) + r"\d{3}(?!\d)", row.value)) for row in rows if re.search(r"\d{4}|\d\D\d{3}", row.value)}
                assert len(grouped) <= 1, (first.value, [row.value for row in rows[:5]])
                assert len({row.cue for row in rows}) == 1
            assert len(ways) >= 3  # the columns differ from each other (the large amounts of Colombia have three ways)
    yearly = Counter(a_column("salary_or_income", "US", seed)[0].format for seed in range(60))
    assert yearly["yearly"] > 15 and yearly["en"] > 5  # a column is monthly or yearly, not both
    facts = {a_column("tax_or_asset_fact", "DE", seed)[0].cue for seed in range(60)}
    assert {"Steuererstattung", "Nettovermögen", "Zu versteuerndes Einkommen"} & facts and len(facts) >= 4


def test_a_phone_column_has_one_pattern():
    """A column has one way of writing (Made.style). Where the digits of a line follow the area code of the home (Rome 06 + 8 digits, Turin
    011 + 7), the rows of one length of the number have one shape."""
    for country in ("US", "GB", "FR", "ES", "IT", "BR", "AR"):
        entity_id = contact.PHONE_TYPE[country]
        for seed in range(40):
            first, made = a_column(entity_id, country, seed)
            rows = (first, *(row for _, row in made))
            shapes = {re.sub(r"\d", "9", row.value) for row in rows}
            assert len({(row.format, row.style) for row in rows}) == 1 and len(shapes) <= 3 and len(made) == 30, (first.value, shapes)
    fiction = [row.value for seed in range(60) for _, row in a_column("phone_gb", "GB", seed)[1] if re.search(FICTION_RANGES["GB"], row.value)]
    assert 20 < len(fiction) < 400  # a number of a drama range has the shape of its column


def test_a_column_has_one_header_for_women_and_men():
    """A label that agrees with the sex ("Admise le", "Prévenue") is the header of the column: a row of the other sex keeps it."""
    for entity_id, country in (("date_of_care_event", "FR"), ("date_of_employment", "ES"), ("birth_year_or_partial_date", "IT"), ("person_initials", "FR")):
        sexes, agreeing = Counter(), 0
        for seed in range(40):
            first, made = a_column(entity_id, country, seed)
            agreeing += first.cue not in common.field_labels(entity_id, LANGUAGE[country], country) and bool(re.search(r"(e|a|o|os|as)( \w+)?$", first.cue))
            assert all(row.cue == first.cue for _, row in made) and len(made) >= 20
            sexes.update(context.person.sex for context, _ in made)
        assert min(sexes.values()) > 300 and agreeing


def test_a_value_that_cannot_be_written_like_the_first_row_is_unfit():
    rng = random.Random(31)
    adult = a_context(rng, "date_of_employment", "US", "csv")
    first = next(made for made in (makers.make("height_or_weight", rng, adult) for _ in range(200)) if "ft" in made.value or "'" in made.value)
    baby = dataclasses.replace(adult, person=a_person(rng, "US", adult.today, (30, 200)), column={"height_or_weight": first})
    with pytest.raises(Unfit):  # a baby is measured in inches, the column in feet and inches
        makers.make("height_or_weight", rng, baby)
    court = next(made for made in (makers.make("person_initials", rng, adult) for _ in range(200)) if made.format == contact.COURT_INITIALS)
    child = dataclasses.replace(adult, person=a_person(rng, "US", adult.today, (6 * 366, 9 * 365)), column={"person_initials": court})
    with pytest.raises(Unfit):  # a child is no defendant
        makers.make("person_initials", rng, child)
    other = dataclasses.replace(adult, column={"date_event": dataclasses.replace(makers.whole("2026-01-05", "no format of the type", "Date"))})
    with pytest.raises(Unfit):
        makers.make("date_event", rng, other)


def test_a_child_has_no_work_no_salary_no_title_and_no_charge():
    rng = random.Random(32)
    for country in ("US", "FR", "DE", "BR"):
        child = a_context(rng, "date_of_employment", country, "prose")
        child = dataclasses.replace(child, person=a_person(rng, country, child.today, (4 * 366, 9 * 365)))
        for entity_id in ("email_address_work", "phone_extension", "salary_or_income", "balance_or_debt", "tax_or_asset_fact", "credit_score", "date_of_employment"):
            if country in served(entity_id):
                with pytest.raises(Unfit):
                    makers.make(entity_id, rng, child)
        initials = [makers.make("person_initials", rng, child) for _ in range(200)]
        assert {made.format for made in initials} == {"initials with dots", "clinical shorthand"}  # no title, no defendant
        cards = [makers.make("person_name_listed_form", rng, child) for _ in range(300)]
        assert all(made.text == made.value or made.format != "embossed card form" for made in cards)
        tickets = [made for made in (makers.make("person_name_machine_syntax", rng, child) for _ in range(300)) if made.format == "airline reservation"]
        assert tickets and all(made.text.endswith((" MSTR", " MISS")) for made in tickets)


def test_the_words_around_initials_fit_the_domain_and_a_small_child_signs_nothing():
    """wide_pilot-fr-000089 and a sheet of the sampler's reading: "the defendant Prudence R." in a scientific abstract. And "Assinado por"
    over the initials of a baby."""
    rng, accused = random.Random(41), re.compile(r"defendant|accused|suspect|prévenu|angeklagt|beschuldigt", re.IGNORECASE)
    for country in ("US", "FR", "DE"):
        for layout in ("prose", "form"):
            adult = a_context(rng, "person_initials", country, layout)
            adult = dataclasses.replace(adult, person=a_person(rng, country, adult.today, (30 * 366, 60 * 365)))
            study = [makers.make("person_initials", rng, dataclasses.replace(adult, document_type=document_of("research"))) for _ in range(200)]
            assert not [made.text for made in study if accused.search(made.text) or accused.search(made.cue)], (country, layout)
            trial = [makers.make("person_initials", rng, dataclasses.replace(adult, document_type=document_of("legal"))) for _ in range(200)]
            assert any(accused.search(made.text) or accused.search(made.cue) for made in trial), (country, layout)
    for country, signed in (("US", "Signed by"), ("BR", "Assinado por")):
        form = a_context(rng, "person_initials", country, "form")
        baby = dataclasses.replace(form, person=a_person(rng, country, form.today, (1 * 366, 5 * 365)))
        assert not [made.cue for made in (makers.make("person_initials", rng, baby) for _ in range(200)) if made.cue == signed]
        grown = dataclasses.replace(form, person=a_person(rng, country, form.today, (30 * 366, 60 * 365)))
        assert any(made.cue == signed for made in (makers.make("person_initials", rng, grown) for _ in range(300)))


# ---- the document: label style, domain, the organisation of the sheet ----

def document_of(domain: str) -> str:
    return next(document.id for document in taxonomy.DOCUMENT.values() if document.domain == domain)


STYLE_DRAWS = 200
STYLE_SHAPES = {"snake": re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*"), "camel": re.compile(r"[a-z][a-z0-9]*(?:[A-Z][a-z0-9]*)*")}


@pytest.mark.parametrize("style", makers.LABEL_STYLES)
def test_every_field_label_is_written_in_the_label_style_of_the_sheet(style):
    """200 draws per entity type on the layouts form and json: every cue is a label in the style of the sheet (words: not a key; snake and
    camel: the key form). Before, the label was drawn from the words and the keys of the list alike."""
    rng, checked = random.Random(f"style {style}"), 0
    for entity_id in SCOPE:
        countries = served(entity_id)
        for index in range(STYLE_DRAWS):
            context = dataclasses.replace(a_context(rng, entity_id, countries[index % len(countries)], ("form", "json")[index % 2]), label_style=style)
            try:
                made = makers.make(entity_id, rng, context)
            except Unfit:
                continue
            checked += 1
            if style == "words":
                assert not makers.KEY_LABEL.fullmatch(made.cue), (entity_id, made)
            else:
                assert STYLE_SHAPES[style].fullmatch(made.cue), (entity_id, made)
    assert checked > 0.8 * STYLE_DRAWS * len(SCOPE)


def test_the_rows_of_a_staff_list_show_one_employer():
    """wide_fix2_dry-en-000001: the staff directory of one company held the work addresses of 8 persons under 8 company domains. In a domain
    whose lists are the list of one organisation, every row shows the same company; a list of customers has a firm in each row."""
    rng = random.Random(77)
    for country in ("GB", "FR", "DE"):
        for domain, same in (("hr", True), ("payroll", True), ("marketing", False)):
            first = dataclasses.replace(a_context(rng, "email_address_work", country, "table"), document_type=document_of(domain))
            row_one = makers.make("email_address_work", rng, first)
            firms = {row_one.value.rsplit("@", 1)[1]}
            for _ in range(12):
                other = dataclasses.replace(a_context(rng, "email_address_work", country, "table"), document_type=first.document_type, today=first.today,
                                            column={"email_address_work": row_one})
                firms.add(makers.make("email_address_work", rng, other).value.rsplit("@", 1)[1])
            assert (len(firms) == 1) == same, (country, domain, firms)


DOMAIN_DRAWS = 300
ORGANISATION_MAIL = ("email_role_mailbox", "email_address_work")


def registrable_label(address: str) -> str:
    """The first label of the registrable domain of an e-mail address of the makers: the label before the top-level domain of the country."""
    domain = address.rsplit("@", 1)[1].lower()
    suffix = next(tld for tld in sorted({tld for tlds in common.ORGANISATION_TLDS.values() for tld in tlds}, key=len, reverse=True) if domain.endswith("." + tld))
    return domain[:-len(suffix) - 1].rsplit(".", 1)[-1]


@pytest.mark.parametrize("domain", sorted(taxonomy.DOMAIN))
def test_the_mail_of_an_organisation_has_the_domain_of_the_organisation_of_the_sheet(domain):
    """300 draws per domain for the role mailbox and the work address beside an organisation of the sheet: the registrable domain is made from
    the name of that organisation in every draw (the target is 95%). Before, the domain came from a random company of the pool: a water bill
    showed the e-mail domain of a capital firm. Without an organisation on the sheet no role mailbox is made (sheet reading of round 4: the
    mailbox of an engineering firm on the schedule of a motor policy that names no firm)."""
    rng, shared, total = random.Random(f"mail {domain}"), 0, 0
    organisation_types = [type_id for type_id in common.ORGANISATION_TYPES if type_id != "union_or_party_name"]
    for entity_id in ORGANISATION_MAIL:
        for index in range(DOMAIN_DRAWS):
            country = taxonomy.COUNTRY_KEYS[index % len(taxonomy.COUNTRY_KEYS)]
            context = dataclasses.replace(a_context(rng, entity_id, country, ("form", "letter", "csv")[index % 3]), document_type=document_of(domain))
            type_id = organisation_types[index % len(organisation_types)]
            try:
                organisation = makers.make(type_id, rng, context)
                beside = with_value(context, type_id, organisation)
                made = makers.make(entity_id, rng, beside)
            except Unfit:
                continue
            total += 1
            label, words = registrable_label(address_of(made)), [common.ascii_lower(word) for word in re.split(r"\W+", organisation.value)]
            shared += label == common.organisation_domain(organisation.value, country).split(".")[0] and any(word and word in label for word in words)
            assert address_of(made).endswith("@" + common.organisation_domain(organisation.value, country)), (organisation.value, made)
            assert address_of(makers.make(entity_id, rng, beside)).split("@")[1] == address_of(made).split("@")[1]  # one organisation, one domain
    assert total == 0 or shared / total >= 0.95, (shared, total)
    alone = dataclasses.replace(a_context(rng, "email_role_mailbox", "US", "letter"), document_type=document_of(domain))
    with pytest.raises(Unfit):  # no organisation on the sheet: no mailbox of a firm that the document does not name
        makers.make("email_role_mailbox", rng, alone)


def test_the_domain_of_an_organisation_is_made_from_its_name():
    assert common.organisation_domain("Café de la Place", "FR").split(".")[0] in ("cafe-place", "cafeplace")
    assert common.organisation_domain("Keller Logistik GmbH", "DE").split(".")[0] in ("keller-logistik", "kellerlogistik")
    assert common.organisation_domain("Tribunal de Contas", "PT") == common.organisation_domain("Tribunal de Contas", "PT")
    assert {common.organisation_domain(name, "US").rsplit(".", 1)[1] for name in POOLS["US"]["company"]} == {"com", "net", "example"}
    with pytest.raises(Unfit):
        common.organisation_domain("PD", "IT")
    rng = random.Random(41)
    context = a_context(rng, "email_role_mailbox", "DE", "form")
    court = makers.whole("Amtsgericht Leipzig", "de", "Gericht")
    beside = with_value(context, "public_body_name", court)
    assert common.sheet_organisation(beside) == "Amtsgericht Leipzig" and common.sheet_organisation(context) is None
    assert address_of(makers.make("email_role_mailbox", rng, beside)).split("@")[1].startswith(("amtsgericht-leipzig.", "amtsgerichtleipzig."))
    assert set(common.ORGANISATION_TYPES) <= set(makers.AFTER["email_role_mailbox"]) and set(common.ORGANISATION_TYPES) <= set(makers.AFTER["email_address_work"])


def test_a_syntax_of_another_domain_is_not_made():
    """Before, a payment file held an HL7 field and a passenger record an LDAP name: the format was drawn without the domain of the document."""
    rng = random.Random(42)
    for domain, entity_id, never in (("payments", "person_name_machine_syntax", {"HL7 v2", "GEDCOM", "airline reservation", "LDAP"}),
                                     ("travel", "person_name_machine_syntax", {"HL7 v2", "GEDCOM", "LDAP", "vCard"}),
                                     ("health", "address_structured_syntax", {"vCard"}), ("retail", "address_structured_syntax", {"vCard", "HL7 v2"}),
                                     ("banking", "email_in_url_or_header", {"airline reservation syntax (SSR CTCE), // for @"}),
                                     ("health", "phone_in_uri_or_app_id", {"reservation line"})):
        formats = Counter()
        for index in range(DOMAIN_DRAWS):
            context = dataclasses.replace(a_context(rng, entity_id, "US", ("form", "letter", "json")[index % 3]), document_type=document_of(domain))
            try:
                formats[makers.make(entity_id, rng, context).format] += 1
            except Unfit:
                formats["Unfit"] += 1
        assert not set(formats) & never and len(formats) >= 1, (domain, entity_id, formats)
    for entity_id, formats in contact.SYNTAX_DOMAINS.items():
        assert all(domains <= set(taxonomy.DOMAIN) for domains in formats.values()), entity_id


def test_a_machine_syntax_stands_only_in_a_file_of_that_syntax():
    """The pilot: an LDAP name as a passenger line of a reservation dump. The domain allows several syntaxes (a travel document has an MRZ
    name and a reservation name); the document type says which file it is (taxonomy.FILE_SYNTAX)."""
    rng = random.Random(43)

    def formats_in(entity_id: str, document_type: str, layout: str) -> set[str]:
        found = set()
        for _ in range(150):
            context = dataclasses.replace(a_context(rng, entity_id, "US", layout), document_type=document_type)
            try:
                found.add(makers.make(entity_id, rng, context).format)
            except Unfit:
                found.add("Unfit")
        return found

    for document_type, syntax in (("health_hl7_message", "HL7 v2"), ("travel_pnr_dump", "airline reservation"), ("travel_boarding_pass", "airline reservation"),
                                  ("marketing_vcard", "vCard"), ("software_ldif_export", "LDAP"), ("family_gedcom_file", "GEDCOM")):
        assert formats_in("person_name_machine_syntax", document_type, "fixed_width") == {syntax}, document_type
    # a letter of a hospital and an e-ticket form of another kind hold no machine name; a FHIR resource holds no HL7 v2 address
    assert formats_in("person_name_machine_syntax", "health_discharge_summary", "prose") == {"Unfit"}
    assert not formats_in("address_structured_syntax", "health_fhir_bundle", "json") & {"HL7 v2", "vCard"}
    assert formats_in("address_structured_syntax", "health_hl7_message", "fixed_width") & {"HL7 v2"}
    assert "MRZ form" not in formats_in("date_of_issue_or_expiry", "banking_kyc_form", "form")
    for entity_id, formats in contact.SYNTAX_DOMAINS.items():  # every syntax has a file, and the file is of a domain of the syntax
        for description, domains in formats.items():
            files = [document_type for document_type, syntaxes in taxonomy.FILE_SYNTAX.items() if description in syntaxes]
            assert files and all(taxonomy.DOCUMENT[document_type].domain in domains for document_type in files), (entity_id, description)


# ---- a field label names its format ----

def test_a_phone_label_names_the_kind_of_line_of_the_number():
    """Before, "Portable" was the header of a column of French landline numbers: the label named the type, not the format."""
    for country in ("FR", "BE", "CH_FR", "ES", "DE", "IT", "PT", "GB", "AU", "AR"):
        entity_id, kinds = contact.PHONE_TYPE[country], Counter()
        for layout in ("form", "csv"):
            for _, made in draws(entity_id, country, layout):
                mobile, landline = (bool(words.search(made.cue)) for words in contact.LINE_WORDS.values())
                kinds["mobile" if mobile else "landline" if landline else "any"] += 1
                assert not mobile or "mobile" in made.format, (country, made)
                assert not landline or "landline" in made.format, (country, made)
        assert kinds["any"] and kinds["mobile"], (country, kinds)
    labels, english = contact._phone_labels("phone_fr", a_context(random.Random(1), "phone_fr", "FR", "form"), "landline")
    assert english and not any(contact.LINE_WORDS["mobile"].search(label) for label in english)
    assert "Téléphone fixe" in labels and "Téléphone" in labels and not {"Portable", "Mobile", "Téléphone portable", "Tél. mobile"} & set(labels)
    assert set(contact._phone_labels("phone_us", a_context(random.Random(1), "phone_us", "US", "form"), "national")[0]) >= {"Cell phone", "Home phone", "Phone"}


def test_the_next_appointment_is_a_day_after_the_document_date(monkeypatch):
    """Before, "Next appointment" / "Prochain rendez-vous" / "Próxima cita" stood also over a day before the document date."""
    rng, upcoming, seen, days = random.Random(43), 0, Counter(), []
    care_day = contact._care_day
    monkeypatch.setattr(contact, "_care_day", lambda *arguments: days.append(care_day(*arguments)) or days[-1])  # the day that the value writes
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):
        word = contact.NEXT_APPOINTMENT_WORDS[LANGUAGE[country]]
        for index in range(1500):
            context = a_context(rng, "date_of_care_event", country, ("form", "csv", "letter")[index % 3])
            made = makers.make("date_of_care_event", rng, context)
            if made.format != "appointment":
                continue
            day = days[-1]
            assert contact._day_and_month(context, day) == made.value
            seen["after" if day > context.today else "before"] += 1
            if made.cue == word:
                upcoming += 1
                assert day > context.today, (country, made, context.today)
        first = makers.whole("1 January", "appointment", word)
        for _ in range(100):  # a further row of a column under the word: a day after the document date
            context = a_context(rng, "date_of_care_event", country, "csv")
            try:
                made = makers.make("date_of_care_event", rng, dataclasses.replace(context, column={"date_of_care_event": first}))
            except Unfit:
                continue
            assert made.cue == word and days[-1] > context.today and contact._day_and_month(context, days[-1]) == made.value
    assert upcoming > 50 and seen["before"] > 200 and seen["after"] > 200, (upcoming, seen)


# ---- the age and the initial ----

def test_a_child_has_no_fax_no_adult_dose_and_signs_no_document():
    rng = random.Random(44)
    for country in ("US", "FR", "DE", "BR"):
        small = a_context(rng, "date_of_employment", country, "form")
        small = dataclasses.replace(small, person=a_person(rng, country, small.today, (366, 9 * 365)))
        for entity_id in ("fax_number", "medication_dose", "person_signature_block"):
            for _ in range(30):
                with pytest.raises(Unfit):
                    makers.make(entity_id, rng, small)
        teenager = dataclasses.replace(small, person=a_person(rng, country, small.today, (13 * 366, 15 * 365)))
        assert makers.make("person_signature_block", rng, teenager).value and makers.make("medication_dose", rng, teenager).value
        with pytest.raises(Unfit):
            makers.make("fax_number", rng, teenager)
    pupil = dataclasses.replace(a_context(rng, "date_of_employment", "DE", "form"), person=a_person(rng, "DE", TODAY, (8 * 366, 12 * 365)))
    with pytest.raises(Unfit):  # a church-tax code stands on a payslip
        makers.make("religion_admin_code", rng, pupil)
    assert makers.make("religion_admin_code", rng, dataclasses.replace(pupil, country="AT", pools=POOLS["AT"])).value  # the register holds every resident


def test_no_french_surname_stands_after_the_initial_m():
    """"Signature : M. Hoffmann" reads as Monsieur Hoffmann, and the taxonomy keeps the title "M." outside every span. Before, the span of
    Marie-Christine Hoffmann was "M. Hoffmann"."""
    rng, pools = random.Random(45), POOLS["FR"]
    marie = Person("Marie-Christine", "Hoffmann", "F", datetime.date(1980, 2, 2), pools["place"][0])
    claire = dataclasses.replace(marie, given="Claire")
    for layout in ("form", "letter"):
        for person, allowed in ((marie, False), (claire, True)):
            context = Context("fr", "FR", layout, person, pools, TODAY)
            values = {makers.make(entity_id, rng, context).value for entity_id in ("person_signature_block", "person_initials") for _ in range(300)}
            assert (f"{person.given[0]}. Hoffmann" in values) == allowed, (layout, person.given, values)
    german = Context("de", "DE", "form", marie, POOLS["DE"], TODAY)
    assert "M. Hoffmann" in {makers.make("person_signature_block", rng, german).value for _ in range(300)}  # only French reads M. as a title


# ------------------------------------------------------------------------------------------ the date style of a sheet (D13)

# entity type -> the formats that keep a shape of their own: a machine syntax, or a day without a year
OWN_DATE_SHAPES = {"date_of_issue_or_expiry": {"MRZ form"}, "date_of_care_event": {"appointment"}, "date_of_employment": {"range in a CV"}, "date_event": {"short"}}
FULL_DATE = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{2,4}")


def date_shape(style: str) -> str:
    """The shape of a date in digits in a date style; the year has four digits, or two where the maker chose a short year."""
    separator = next(char for char in style if not char.isalpha())
    return re.escape(separator).join({"DD": r"(0[1-9]|[12]\d|3[01])", "D": r"([1-9]|[12]\d|3[01])", "MM": r"(0[1-9]|1[0-2])", "M": r"([1-9]|1[0-2])",
                                      "YYYY": r"(\d{4}|\d\d)"}[part] for part in style.split(separator))


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_every_date_in_digits_of_one_sheet_has_the_date_style_of_the_sheet(country):
    """Pilot 2: one sheet mixed up to 3 patterns of a date in digits (03/04/2024, 3.4.2024, 2024-04-03). 300 draws per country and style."""
    types = ("date_of_birth_numeric", "date_event", "date_of_death", "date_of_care_event", "date_of_issue_or_expiry", "date_of_employment")
    for style in common.date_styles_for(country):
        rng, seen, layouts = random.Random(f"{country}:{style}"), Counter(), ("letter", "form", "csv")
        for index in range(DRAWS):
            entity_id = types[index % len(types)]
            context = dataclasses.replace(a_context(rng, entity_id, country, layouts[index % len(layouts)]), date_style=style)
            for entity_id in types:
                try:
                    made = makers.make(entity_id, rng, context)
                except Unfit:
                    continue
                dates = FULL_DATE.findall(made.value)
                if made.format in OWN_DATE_SHAPES.get(entity_id, ()) or not dates:
                    assert not dates or made.format == "range in a CV", (entity_id, made)
                    continue
                seen[entity_id] += 1
                assert dates == [made.value] and re.fullmatch(date_shape(style), made.value), (style, entity_id, made.value)
                if entity_id == "date_of_birth_numeric":
                    short = made.format == "two-digit year"
                    assert made.value == common.in_date_style(context.person.birth, style, short) and (style != common.ISO_DATE_STYLE or made.format == "ISO")
                assert (made.format == "ISO") == (style == common.ISO_DATE_STYLE) or entity_id not in ("date_of_birth_numeric", "date_event")
        numeric_hire = {"fr", "de"} & set(common.descriptions("date_of_employment", country, LANGUAGE[country]))  # else the hire day is in words
        assert all(seen[entity_id] >= 20 for entity_id in types if entity_id != "date_of_employment" or numeric_hire), (style, seen)


def test_a_date_outside_a_sheet_is_written_in_a_style_of_the_country():
    for country in ("US", "DE", "FR", "IT", "QC"):
        styles = [style for style in common.DATE_STYLE_WEIGHTS[country] if style != common.ISO_DATE_STYLE]
        for context, made in draws("date_of_death", country, "form"):
            if FULL_DATE.fullmatch(made.value):
                assert any(re.fullmatch(date_shape(style), made.value) for style in styles) and context.date_style == ""


# ------------------------------------------------------------------------------------------ dates that make sense (D12)

GENERIC_EVENT = re.compile(r"\bevents?\b|événement|evento|ereignis|suceso", re.IGNORECASE)
OF_THE_DOCUMENT = re.compile(r"^(date|dated|datum|fecha|data|document date|date of document|date du jour|fait le|signed on|con fecha|in data)$|document|dokument|"
                             r"sign|firm|unterzeichn|unterschrift|assin", re.IGNORECASE)


def an_event_date(rng: random.Random, document_type: str, country: str, layout: str | None = None) -> tuple[Context, Made]:
    assert document_type not in contact.MESSAGE_DATES  # a message file writes no ISO date: the loop below would not end
    layout = layout or taxonomy.DOCUMENT[document_type].layout
    context = dataclasses.replace(a_context(rng, "date_event", country, layout), document_type=document_type, date_style=common.ISO_DATE_STYLE)
    made = makers.make("date_event", rng, context)
    while made.format != "ISO":  # a date in digits says its year
        made = makers.make("date_event", rng, context)
    return context, made


def test_no_label_says_only_date_of_the_event():
    """Pilot 2: 74 of 1,103 documents held a field 'Date of event' / 'Data dell'evento' / 'fecha_evento' with a random day."""
    for event in contact.EVENTS:
        assert set(event.labels) == set(LANGUAGES) and event.earliest <= event.latest
        for lang, labels in event.labels.items():
            assert len(labels) >= 2 and not any(GENERIC_EVENT.search(label) for label in labels), (lang, labels)
    for lang in LANGUAGES:
        for country in taxonomy.LANGUAGE_COUNTRIES[lang]:
            assert not any(GENERIC_EVENT.search(label) for label in common.field_labels("date_event", lang, country)), (lang, country)


def test_a_date_of_the_document_or_of_its_signing_is_the_document_date():
    """Plan of pilot 2: 313 dates stood under a label of signing or of the document ('Fait le', 'Data documento'); 0 were the document date."""
    rng, seen = random.Random(12), Counter()
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):
        for document_type in ("real_estate_tenancy_agreement", "banking_loan_application", "family_personal_letter", "hr_employment_contract"):
            for layout in ("form", "letter"):
                for _ in range(50):
                    context, made = an_event_date(rng, document_type, country, layout)
                    if OF_THE_DOCUMENT.search(made.cue):
                        seen[country] += 1
                        assert made.value == context.today.isoformat(), (made.cue, made.value, context.today)
    assert all(seen[country] >= 100 for country in ("US", "FR", "ES", "DE", "IT", "BR")), seen
    assert all(event.earliest == event.latest == 0 for event in contact.OF_THE_DOCUMENT)


@pytest.mark.parametrize("document_type", ["family_funeral_order_form", "social_obituary", "public_death_certificate", "health_autopsy_report"])
def test_a_document_that_follows_a_death_is_dated_in_the_days_after_it(document_type):
    """Sheet reading of round 3: 4 of 4 funeral order forms were dated 5 to 21 months after the death of the person."""
    rng, gaps = random.Random(15), []
    for country in ("GB", "CH_DE", "BR", "IT"):
        for _ in range(40):
            context = dataclasses.replace(a_context(rng, "date_of_death", country, "form"), document_type=document_type, date_style=common.ISO_DATE_STYLE)
            gaps.append((context.today - contact._death_day(context)).days)
    assert 1 <= min(gaps) and max(gaps) <= contact.SOON_AFTER_DEATH_DAYS and len(set(gaps)) >= 5
    letters = [(context.today - contact._death_day(context)).days
               for context in (dataclasses.replace(a_context(rng, "date_of_death", "GB", "letter"), document_type="legal_will") for _ in range(60))]
    assert max(letters) > 365  # a will or a letter may name a death of the last years


@pytest.mark.parametrize(("document_type", "earliest", "latest"), [("hr_onboarding_sheet", -7, 0), ("hr_employment_contract", 0, 30), ("recruitment_offer_letter", 0, 30)])
def test_a_document_of_a_new_job_names_a_first_day_near_its_date(document_type, earliest, latest):
    """Sheet reading of round 3: 4 of 4 onboarding sheets named a first day of the job that was 1 to 33 years before the sheet."""
    rng, gaps = random.Random(16), []
    for country in ("US", "FR", "DE", "BR"):
        for _ in range(60):
            context = dataclasses.replace(a_context(rng, "date_of_employment", country, "form"), document_type=document_type, date_style=common.ISO_DATE_STYLE)
            made = makers.make("date_of_employment", rng, context)
            assert made.format != contact.RANGE  # the years of a position stand in a CV, not in a contract or on a payslip
            if re.fullmatch(r"\d{4}-\d\d-\d\d", made.value):
                gaps.append((datetime.date.fromisoformat(made.value) - context.today).days)
    assert len(gaps) >= 30 and earliest <= min(gaps) and max(gaps) <= latest
    formats = {document_type: {makers.make("date_of_employment", rng, dataclasses.replace(a_context(rng, "date_of_employment", "GB", "prose"), document_type=document_type)).format
                               for _ in range(80)} for document_type in ("payroll_payslip", "recruitment_cv")}
    assert contact.RANGE not in formats["payroll_payslip"] and contact.RANGE in formats["recruitment_cv"]


@pytest.mark.parametrize(("entity_id", "syntax"), [("email_in_url_or_header", "SSR CTCE "), ("phone_in_uri_or_app_id", "SSR CTCM ")])
def test_a_reservation_dump_writes_a_contact_in_its_own_syntax(entity_id, syntax):
    """Sheet readings of round 3: a PNR dump held 'tel:+33779910088', '?mail=...', a 'Return-Path:' header and a wa.me link."""
    rng, made = random.Random(17), []
    for country in ("US", "FR", "DE"):
        for _ in range(60):
            context = dataclasses.replace(a_context(rng, entity_id, country, "fixed_width"), document_type="travel_pnr_dump")
            try:
                made.append(makers.make(entity_id, rng, context))
            except Unfit:  # an address with a capital letter or a plus sign has no reservation form
                continue
    assert len(made) >= 60 and all(syntax in value.text or value.cue in syntax for value in made), [value.text for value in made if syntax not in value.text][:3]
    assert {value.format for value in made} == {"airline reservation syntax (SSR CTCE), // for @" if entity_id.startswith("email") else "reservation line"}


def test_the_date_of_a_form_says_its_year():
    """Sheet reading of round 3: 'Date du jour: 6 janv.' on an application form and 'Unterzeichnet am: 21. Aug.' on a signed form."""
    rng, formats = random.Random(18), Counter()
    for country in ("FR", "DE", "GB", "IT"):
        for _ in range(80):
            context = dataclasses.replace(a_context(rng, "date_event", country, "form"), document_type="it_helpdesk_handover_form", date_style=makers.DATE_STYLES[0])
            made = makers.make("date_event", rng, context)
            formats[made.format] += 1
            assert re.search(r"\d{4}|\d{1,2}[./-]\d{1,2}[./-]\d{2}$", made.value), made
    assert "short" not in formats and formats["written"] and formats["numeric"]
    letter = dataclasses.replace(a_context(rng, "date_event", "FR", "letter"), document_type="it_helpdesk_handover_form", date_style=makers.DATE_STYLES[0])
    assert "short" in {makers.make("date_event", rng, letter).format for _ in range(200)}  # running text may say "le 6 janv."


def test_a_bill_is_not_dated_with_the_formula_of_a_declaration():
    """Sheet reading of round 3: 'Fait le' (the formula of a signed declaration) was the date label of an energy bill, and 'Schreibdatum'
    (no label of a German form) the one of an enrolment form."""
    assert "Fait le" in contact.SIGNING_LABELS["fr"] and "Fait le" not in contact.DOCUMENT_DATE_LABELS["fr"]
    assert "Schreibdatum" not in contact.DOCUMENT_DATE_LABELS["de"]
    rng = random.Random(14)
    cues = {an_event_date(rng, "utilities_energy_bill", "FR", "form")[1].cue for _ in range(150)}
    assert cues and "Fait le" not in cues


def test_an_event_date_is_near_the_document_date_and_fits_the_document_type():
    """Plan of pilot 2: 13.9% of the event dates were after the document date and 56.7% more than a year before it (n = 4,172)."""
    rng, gaps, old_gaps, labels = random.Random(13), [], [], {}
    old_labels = {label for event in contact.OLD_EVENTS for by_lang in event.labels.values() for label in by_lang}
    for document_type in (document_type for document_type in taxonomy.DOCUMENT if document_type not in contact.MESSAGE_DATES):  # those: see wave 3 below
        for country in ("GB", "FR"):
            try:
                context, made = an_event_date(rng, document_type, country)
            except Unfit:
                continue
            gap = (datetime.date.fromisoformat(made.value) - context.today).days
            if made.cue in old_labels:  # an event with a long past (build round 5): a year or more before the document, never after it
                old_gaps.append(gap)
                continue
            gaps.append(gap)
            labels.setdefault(document_type, set()).add(made.cue)
    assert len(gaps) >= 800 and sum(gap < -365 for gap in gaps) / len(gaps) < 0.03 and max(gaps) <= 60 and sum(gap > 0 for gap in gaps) / len(gaps) < 0.25
    assert len(old_gaps) >= 15 and max(old_gaps) <= -365 and min(old_gaps) >= -50 * 366 and sum(gap < -2 * 365 for gap in old_gaps) >= 10
    for _ in range(40):  # a hearing is ahead, an incident is over, a reminder names an appointment that is still to come
        context, made = an_event_date(rng, "legal_summons", "GB", "letter")
        assert made.cue not in contact.HEARING_LABELS["en"] or datetime.date.fromisoformat(made.value) > context.today
        context, made = an_event_date(rng, "police_incident_report", "GB", "form")
        assert made.cue not in contact.INCIDENT_LABELS["en"] or datetime.date.fromisoformat(made.value) <= context.today
        context = dataclasses.replace(a_context(rng, "date_of_care_event", "GB", "letter"), document_type="health_appointment_reminder")
        made = makers.make("date_of_care_event", rng, context)
        ahead = [(parsed(context, f"{made.value} {context.today.year + later}") - context.today).days for later in (0, 1)] if made.format == "appointment" else [1]
        assert any(0 < days <= contact.APPOINTMENT_DAYS for days in ahead), (made.value, context.today)
    with pytest.raises(Unfit):  # a file of a program has no date of the document, and a config file dates no event
        an_event_date(rng, "software_env_file", "US")
    orders = {an_event_date(rng, "retail_order_confirmation", "GB")[1].cue for _ in range(40)}  # two draws can both give the date of the document
    assert orders & {"Delivery date", "Date of delivery", "Order date", "Date of order"}
    assert not orders & set(contact.HEARING_LABELS["en"]) and "Date of event" not in set().union(*labels.values())


def test_the_date_of_the_document_is_no_column_of_a_list_and_no_key_of_a_dump():
    """Reading of round 3: a column "Document date" with the same date in every row of a recruitment list (34 of 411 tables and CSV files),
    and "date_du_document : 19 février 2026" in the metadata dump of a photo."""
    rng, of_the_document = random.Random(31), {label.casefold() for event in contact.OF_THE_DOCUMENT for labels in event.labels.values() for label in labels}

    def cues(document_type: str, layout: str, label_style: str = "words") -> list[Made]:
        made = []
        for _ in range(60):
            context = dataclasses.replace(a_context(rng, "date_event", "FR", layout), document_type=document_type, label_style=label_style)
            try:
                made.append(makers.make("date_event", rng, context))
            except Unfit:
                pass
        return made

    assert taxonomy.DOCUMENT["research_recruitment_list"].rows == "persons"
    assert not cues("research_recruitment_list", "table")  # the list dates no event, and the date of the document is no column
    roster = cues("hr_shift_roster", "table")
    assert len(roster) == 60 and {made.cue for made in roster} <= set(contact.SHIFT_LABELS["fr"])
    letter = cues("family_personal_letter", "letter")
    assert letter and {made.cue.casefold() for made in letter} <= of_the_document  # a letter has its date
    dump = cues("media_photo_metadata", "key_value", "snake")
    assert not any(made.cue.replace("_", " ") in of_the_document for made in dump) and not any(re.search(r"[a-zéû]{3,}", made.value) for made in dump)
    whois = cues("security_whois_record", "key_value", "snake")
    assert len(whois) == 60 and not any(made.cue.replace("_", " ") in of_the_document for made in whois)
    # a list of persons that lists a date has an event to date: the lists that had only the date of the document list no date any more
    events = [event for event in contact.EVENTS if event not in contact.OF_THE_DOCUMENT]
    lists = [document for document in taxonomy.DOCUMENT_TYPES
             if "date_event" in document.entity_types and document.layout == "table" and document.rows != "one" and not document.no_person]
    assert len(lists) >= 10 and all(any(event.documents.search(document.id) for event in events) for document in lists)
    assert "date_event" not in taxonomy.DOCUMENT["research_recruitment_list"].entity_types


def test_a_field_holds_no_mailbox_that_takes_no_reply():
    """Reading of round 3: "correoDeContacto: no-responder@colegionacional.example" as the contact of a policyholder; 3 of 71 role mailboxes."""
    for country in ("ES", "DE", "GB"):
        no_reply = set(contact.ROLE_WORDS[LANGUAGE[country]]["no reply"])
        fields = {made.value.split("@")[0] for layout in ("form", "table") for _, made in draw("email_role_mailbox", country, layout, 5)}
        text = {made.value.split("@")[0] for _, made in draw("email_role_mailbox", country, "prose", 5)}
        assert not fields & no_reply and text & no_reply, country


# ------------------------------------------------------------------------------------------ cues of one trade, the unit line, signing for an organisation


def in_document(context: Context, document_type: str) -> Context:
    return dataclasses.replace(context, document_type=document_type)


def initials_in(rng: random.Random, document_type: str, country: str, layout: str) -> Made | None:
    """The initials of a new person in a document of this type; None for a person who has no format there (a child in a field of a signature)."""
    try:
        return makers.make("person_initials", rng, in_document(a_context(rng, "person_initials", country, layout), document_type))
    except Unfit:
        return None


def test_the_shorthand_of_a_clinic_stands_only_in_a_document_of_care():
    """wide_pilot2-it-000082: a syllabus named its teachers with the cue 'Pz.' (paziente)."""
    rng = random.Random(41)
    for country in ("IT", "FR", "DE", "US"):
        shorthand = {label for label in contact.SHORTHAND_CARRIERS[LANGUAGE[country]][0]}
        for layout in ("form", "prose"):
            school, clinic = ([made for made in (initials_in(rng, document_type, country, layout) for _ in range(DRAWS)) if made is not None]
                              for document_type in ("education_syllabus", "health_progress_note"))
            assert len(school) > 100 and not any(made.format == "clinical shorthand" for made in school)
            assert any(made.format == "clinical shorthand" for made in clinic)
            assert layout != "form" or not shorthand & {made.cue for made in school}


def test_only_a_person_at_work_signs_for_an_organisation():
    """wide_fix2_dry-de-000001: a private client signed a letter to a bank with 'i. A.' (im Auftrag)."""
    rng = random.Random(42)
    for country in ("DE", "AT", "CH_DE"):
        private = a_context(rng, "person_signature_block", country, "letter")
        at_work = with_value(private, "phone_extension", makers.whole("030 4471-218", "with extension", "Durchwahl"))
        cues = {made.cue for made in (makers.make("person_signature_block", rng, private) for _ in range(DRAWS))}
        assert not cues & contact.FOR_AN_ORGANISATION and "gez." in cues
        assert contact.FOR_AN_ORGANISATION <= {made.cue for made in (makers.make("person_signature_block", rng, at_work) for _ in range(DRAWS))}
        assert not contact.FOR_AN_ORGANISATION & set(common.field_labels("person_signature_block", "de", country))
    assert set(makers.AFTER["person_signature_block"]) == set(contact.WORK_VALUES)


@pytest.mark.parametrize("country", sorted(SERVED_IN["address_unit"]))
def test_the_street_line_with_its_unit_stands_under_a_label_of_the_street(country):
    """Pilot 2: 'Address line 2: Calle Mayor 14, Piso 2 Dpto A' under the street line. A label of the second line does not carry the line."""
    rng, cues = random.Random(country), Counter()
    while sum(cues.values()) < DRAWS:
        context = a_context(rng, "address_unit", country, rng.choice(("form", "table")))
        try:
            made = makers.make("address_unit", rng, context)
        except Unfit:
            continue
        cues[made.cue] += 1
        assert made.value == common.street_line(common.Way(rng, context, "address_unit"), context, common.home(context), True)
    assert all(contact.STREET_WORD.search(cue) and not contact.SECOND_LINE.search(cue) for cue in cues), cues
    assert not {"Address line 2", "Address 2", "Adresse ligne 2", "Complément d'adresse", "Adresszusatz", "Adresszeile 2", "Complemento", "Piso y puerta"} & set(cues)


# ------------------------------------------------------------------------------------------ values of one person that contradict


def test_a_label_that_says_a_sex_stands_over_a_person_of_that_sex_and_over_no_column():
    """Plan of pilot 2: a feminine birth label for a man ('Née le', 'Nata il') in 119 of 511 values, a masculine one for a woman in 140 of 528."""
    rng, seen = random.Random(51), Counter()
    for entity_id, country in (("date_of_birth_numeric", "FR"), ("date_of_birth_written", "IT"), ("date_of_birth_written", "ES"), ("date_of_death", "FR"),
                               ("date_of_death", "BR"), ("date_of_employment", "FR")):
        for layout in ("form", "csv"):
            for _ in range(DRAWS):
                context = a_context(rng, entity_id, country, layout)
                made = makers.make(entity_id, rng, context)
                other = "M" if context.person.sex == "F" else "F"
                assert not common.SEXED_LABELS[other].search(made.cue), (context.person.sex, made.cue)
                seen[layout] += bool(common.SEXED_LABELS[context.person.sex].search(made.cue))
    assert seen["form"] > 100 and not seen["csv"]
    assert common.SEXED_LABELS["M"].search("Né le") and not common.SEXED_LABELS["M"].search("Né(e) le") and not common.SEXED_LABELS["M"].search("Nato/a il")
    column = a_context(rng, "date_of_care_event", "FR", "table")
    assert not {made.cue for made in (makers.make("date_of_care_event", rng, column) for _ in range(DRAWS))} & {"Admis le", "Admise le", "Sortie le", "Sorti le"}


def test_a_person_without_work_has_no_salary():
    """wide_pilot2-de-000196: 'Arbeitslose' beside 'Projektleiterin' and a gross salary."""
    rng = random.Random(52)
    for country, status in (("DE", "Arbeitslose"), ("ES", "ama de casa"), ("US", "retired"), ("FR", "étudiante")):
        context = with_value(a_context(rng, "salary_or_income", country, "form"), "employment_status", makers.inside(f"Status: {status}", status, "form field", "Status"))
        with pytest.raises(Unfit):
            makers.make("salary_or_income", rng, context)
        employed = with_value(context, "employment_status", makers.inside("Status: employed", "employed", "form field", "Status"))
        assert makers.make("salary_or_income", rng, employed).value
    assert makers.AFTER["salary_or_income"] == common.STATUS_READS and not common.NOT_WORKING.search("self-employed") and not common.NOT_WORKING.search("Angestellte")


def test_a_person_has_a_po_box_or_a_street_address_on_one_sheet():
    """Pilot 2: a PO box stood beside the street address of the same person in 14.8% of the documents (D10)."""
    rng = random.Random(53)
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):
        context = a_context(rng, "po_box", country, "form")
        box, street = makers.make("po_box", rng, context), makers.make("postal_address_full", rng, context)
        for entity_id in common.STREET_TYPES:
            assert "po_box" in makers.AFTER[entity_id]  # the full address of the pool module also reads the town of the sheet (wave 3 of round 5)
            if makers.serves(entity_id, country, LANGUAGE[country]):
                with pytest.raises(Unfit):
                    makers.make(entity_id, rng, in_document(with_value(context, "po_box", box), "pharmacy_prescription"))
        with pytest.raises(Unfit):
            makers.make("po_box", rng, in_document(with_value(context, "postal_address_full", street), "pharmacy_prescription"))
        assert makers.make("po_box", rng, in_document(with_value(context, "postal_address_full", street), "utilities_move_notification")).value
    assert makers.AFTER["po_box"] == common.STREET_TYPES


# ------------------------------------------------------------------------------------------ fixes of round 4


def test_a_fax_and_an_exif_position_under_a_field_label_have_no_cue_of_their_own():
    """A reject of pilot 3: the fax value was the carrier "Fax: 0351-4923168" under the cue "Número de fax", and the writer wrote
    "Número de fax: Fax: 0351-4923168". Under a field label the number stands alone; in a sentence the fax cue goes before it."""
    for country in ("ES", "DE", "US", "FR"):
        for layout in ("form", "csv", "key_value"):
            for _, made in draws("fax_number", country, layout):
                assert made.text == made.value and made.cue, (country, made)
        assert all(made.text != made.value and made.text.endswith(made.value) for _, made in draws("fax_number", country, "letter"))
    for _, made in draws("gps_dms", "GB", "form"):
        assert made.text == made.value, made


def test_a_label_states_a_date_pattern_only_over_a_date_in_that_pattern():
    """Plan of round 3: 56 of 126 dates under a label with a pattern hint had another pattern ("Date of Birth (DD/MM/YYYY): 1958-06-10",
    "Data di nascita (gg/mm/aaaa): 19.02.63"). The hint stays only on a sheet with that date style; else the label stands without it."""
    assert contact._hinted_style("Geburtsdatum (TT.MM.JJJJ)") == "DD.MM.YYYY" and contact._hinted_style("Date of Birth (MM/DD/YYYY)") == "MM/DD/YYYY"
    assert contact._hinted_style("Data di nascita (gg/mm/aaaa)") == "DD/MM/YYYY" and contact._hinted_style("Né(e) le") == ""
    hinted = 0
    for country, lang in (("GB", "en"), ("US", "en"), ("DE", "de"), ("IT", "it"), ("AU", "en")):
        assert any(contact.PATTERN_HINT.search(label) for label in common.field_labels("date_of_birth_numeric", lang, country)), country
        for style in sorted(common.date_styles_for(country)):
            for index in range(300):
                rng = random.Random(f"hint|{country}|{style}|{index}")
                context = dataclasses.replace(a_context(rng, "date_of_birth_numeric", country, "form"), date_style=style)
                made = makers.make("date_of_birth_numeric", rng, context)
                if contact.PATTERN_HINT.search(made.cue):
                    hinted += 1
                    assert contact._hinted_style(made.cue) == style and made.value == common.in_date_style(context.person.birth, style), (style, made)
    assert hinted > 50


def test_a_vcard_holds_no_birth_date_in_the_form_of_a_gedcom_file():
    """A reject of pilot 3: a vCard with the cue "BIRT" and the value "10 JUL 1958"; the writer added BDAY:1958-07-10 beside it."""
    for document_type, tags, shape in (("marketing_vcard", {"BDAY"}, r"\d{8}"), ("family_gedcom_file", {"BIRT", "2 DATE", "BIRT DATE"}, r"\d{1,2} [A-Z]{3} \d{4}"),
                                       ("health_hl7_message", {"PID-7"}, r"\d{8}"), ("travel_pnr_dump", {"DOCS"}, r"\d{2}[A-Z]{3}\d{2}")):
        for index in range(100):
            rng = random.Random(f"syntax|{document_type}|{index}")
            context = in_document(a_context(rng, "date_of_birth_compact", "US", taxonomy.DOCUMENT[document_type].layout), document_type)
            made = makers.make("date_of_birth_compact", rng, context)
            assert made.cue in tags and re.fullmatch(shape, made.value), (document_type, made)


def test_the_blood_pressure_follows_the_age():
    """Plan of round 3: 34 of 45 blood pressures of children under 10 were 130 or more (an infant with 155/99)."""
    for low, high, limit in ((1, 9, 112), (10, 17, 128), (18, 90, 190)):
        values = []
        for index in range(300):
            rng = random.Random(f"pressure|{low}|{index}")
            context = a_context(rng, "lab_result_or_vital", "US", "prose")
            birth = context.today - datetime.timedelta(days=rng.randint(low * 366, high * 365))
            context = dataclasses.replace(context, person=dataclasses.replace(context.person, birth=birth))
            made = makers.make("lab_result_or_vital", rng, context)
            if made.format == "blood pressure":
                values.append(int(re.search(r"(\d+)/\d+", made.value)[1]))
        assert len(values) > 30 and max(values) <= limit and (high < 18 or max(values) > 150), (low, max(values))


def test_a_rented_car_is_picked_up_and_a_roster_names_no_suspect():
    """Plan of round 3: 39 of about 70 dates of the car rental sheets stood under a hotel label ("Check-in date", "Anreisedatum"), and
    "Detenida" was the label of 7 employees of a shift roster."""
    labels = Counter()
    for country in ("US", "DE", "ES", "IT"):
        for index in range(300):
            rng = random.Random(f"rental|{country}|{index}")
            made = makers.make("date_event", rng, in_document(a_context(rng, "date_event", country, "form"), "travel_car_rental"))
            labels[made.cue] += 1
    assert not any(re.search(r"arriv|check-in|anreise|llegada|entrada|arrivo", label, re.IGNORECASE) for label in labels), labels
    assert any(re.search(r"pick-up|abhol|recogida|ritiro", label, re.IGNORECASE) for label in labels), labels
    police_words = re.compile(r"suspect|defendant|accus|detenid|acusad|prévenu|beschuldigt|angeklagt|imputat|indagat|suspeit", re.IGNORECASE)
    for country in ("ES", "FR", "DE", "IT", "PT", "US"):
        for document_type in ("hr_shift_roster", "health_medication_administration_record"):
            for index in range(100):
                made = initials_in(random.Random(f"roster|{country}|{document_type}|{index}"), document_type, country, "table")
                assert made is None or not police_words.search(made.cue), (document_type, made)
        assert any(police_words.search(made.cue) for made in (initials_in(random.Random(f"police|{country}|{index}"), "police_incident_report", country, "form")
                                                              for index in range(200)) if made is not None), country


def test_a_person_without_capacity_or_in_a_home_for_old_people_has_no_salary():
    """The lead's decision D21. Pilot 3: "incapacitado" beside "director general" with a salary; a pension, a guardianship and a home for
    the elderly beside maternity leave."""
    for index in range(300):
        rng = random.Random(f"salary|{index}")
        context = a_context(rng, "salary_or_income", "ES", "form")
        for entity_id, value in (("legal_capacity_status", "incapacitado judicialmente"), ("care_or_custody_facility_name", "Residencia de Mayores San Blas"),
                                 ("employment_status", "jubilada")):
            with pytest.raises(Unfit):
                makers.make("salary_or_income", rng, with_value(context, entity_id, makers.whole(value, "form field", "Estado")))
        assert makers.make("salary_or_income", rng, with_value(context, "legal_capacity_status", makers.whole("emancipado", "form field", "Estado")))
    assert set(common.STATUS_READS) <= set(makers.AFTER["salary_or_income"])


# ---------- round 4, the reading of 60 sheets by a fresh reader (results/logs/wide_fix4/sheet-reader-1) ----------

def test_the_mailbox_of_a_team_stands_in_the_documents_of_its_work():
    """Sheet reading of round 4: "jobs@" and "sales@" on the schedule of an insurance policy; on the plan 7 of 45 role mailboxes were the mailbox
    of a team that the document has nothing to do with. The team of a mailbox is one that the documents of the domain write to."""
    rng = random.Random(4)
    staff = {word for by_lang, _ in (contact.TEAM_WORDS["staff"], contact.TEAM_WORDS["sales"]) for word in by_lang["en"]}
    for document, expected in (("insurance_policy_schedule", False), ("hr_onboarding_sheet", True)):
        context = dataclasses.replace(a_context(rng, "email_role_mailbox", "IE", "form"), document_type=document)
        beside = with_value(context, "company_name", makers.whole("Maigue Engineering Ltd", "plain name", "Company"))
        locals_ = {makers.make("email_role_mailbox", rng, beside).value.split("@")[0] for _ in range(200)}
        assert bool(locals_ & {"hr", "jobs"}) == expected and not (locals_ & staff and not expected), (document, locals_)
        assert all(makers.make("email_role_mailbox", rng, beside).value.endswith("@" + common.organisation_domain("Maigue Engineering Ltd", "IE")) for _ in range(20))
    assert all(domains <= set(taxonomy.DOMAIN) for _, domains in contact.TEAM_WORDS.values())
    assert all(set(by_lang) == set(LANGUAGES) for by_lang, _ in contact.TEAM_WORDS.values())


def test_the_issue_date_of_a_policy_is_the_day_of_the_policy():
    """Sheet reading of round 4: a motor policy schedule of March 2022 "issued" on 28 August 2012, the issue day of the identity card of the
    policyholder (22 such dates in the insurance documents of the plan). A document type that lists no identity document dates itself."""
    rng = random.Random(5)
    for _ in range(100):
        context = a_context(rng, "date_of_issue_or_expiry", "IE", "form")
        own = dataclasses.replace(context, document_type="insurance_policy_schedule")
        issued, expiry = contact._document_days(own)
        assert 0 <= (own.today - issued).days < 365 and (expiry - issued).days == contact.DEFAULT_VALIDITY_DAYS
        quote = contact._document_days(dataclasses.replace(context, document_type="insurance_quote_request"))
        assert 0 <= (context.today - quote[0]).days < 30 and (quote[1] - quote[0]).days == 30
        passport = dataclasses.replace(context, document_type="immigration_passport_scan")
        assert contact._document_days(passport) == contact._document_days(context) == (
            common.issue_day(context.person, context.today), common.valid_until(context.person, common.issue_day(context.person, context.today)))


def test_a_tax_refund_stands_in_a_tax_document():
    """Sheet reading of round 4: "Remboursement d'impôt : 3 305 $ CA" on the statement of a broker."""
    rng, refunds = random.Random(6), set(contact.TAX_REFUND_CARRIERS["es"][0])
    cues = {}
    for document in ("investment_brokerage_statement", "tax_income_return", "banking_loan_application"):
        context = dataclasses.replace(a_context(rng, "tax_or_asset_fact", "ES", "form"), document_type=document)
        cues[document] = {makers.make("tax_or_asset_fact", rng, context).cue for _ in range(80)}
    assert not cues["investment_brokerage_statement"] & refunds and not cues["banking_loan_application"] & refunds and cues["tax_income_return"] & refunds
    assert set(contact.TAX_FACT_DOMAINS) == set(contact.TAX_FACTS)
    with pytest.raises(Unfit):
        makers.make("tax_or_asset_fact", rng, dataclasses.replace(a_context(rng, "tax_or_asset_fact", "ES", "form"), document_type="payroll_payslip"))


def test_the_lines_of_a_credit_report_are_dated_over_years():
    """Sheet reading of round 4: a car loan, two mortgages and a credit card of one report were all "applied for" in the 8 weeks before the
    report. The date of a line is the day the account was opened: up to 15 years back."""
    events = [event for event in contact.EVENTS if event.documents.search("banking_credit_report") and event not in contact.OF_THE_DOCUMENT]
    assert len(events) == 1 and events[0].earliest <= -10 * 365 and events[0].latest <= -30 and events[0].labels == contact.ACCOUNT_OPENED_LABELS
    rng, years, opened_labels = random.Random(8), set(), contact.ACCOUNT_OPENED_LABELS["de"]
    base = dataclasses.replace(a_context(rng, "date_event", "DE", "table"), document_type="banking_credit_report")
    person = base.person

    def aged(years_old: int) -> Context:
        return dataclasses.replace(base, person=Person(person.given, person.family, person.sex, base.today - datetime.timedelta(days=years_old * 365 + 200), person.birth_place))

    for sheet in (aged(45), aged(19)) * 150:  # a young adult opened no account as a child
        made = makers.make("date_event", rng, sheet)
        assert made.format != "short" or made.cue not in opened_labels  # a day of years ago is written with its year
        if made.cue in opened_labels and made.format == "numeric":
            day, month, year = (int(number) for number in re.findall(r"\d+", made.value)[:3])
            opened = datetime.date(year if year > 99 else 2000 + year, month, day)
            assert common.age_on(sheet.person, opened) >= common.ADULT_AGE and 90 <= (sheet.today - opened).days <= 15 * 365, (sheet.person.birth, made)
            years.add(opened.year)
    assert len(years) >= 10
    cues = {makers.make("date_event", rng, aged(17)).cue for _ in range(60)}  # no account of a person of 17: the date of the document stays
    assert cues and not cues & set(opened_labels)
    opening = next(event for event in contact.EVENTS if event.labels == contact.ACCOUNT_OPENED_LABELS)
    assert opening.of_an_adult and not any(event.of_an_adult for event in contact.EVENTS if event is not opening and event not in contact.OLD_EVENTS)


def test_a_record_names_the_drug_once():
    """Sheet reading of round 4: "Current medications: salbutamol" beside "Medication: salbutamol every 12 hours" on a prescription; 21 of 26
    forms and files of the plan with a dose named the drug twice. Beside the field of the drug the dose stands alone; without that
    field the dose names the drug. Running text may say the drug again."""
    rng = random.Random(7)
    form = dataclasses.replace(a_context(rng, "medication_dose", "US", "form"), document_type="pharmacy_prescription")
    beside = with_value(form, "medication_name", makers.whole("metformin", "generic name", "Medication"))
    doses = [makers.make("medication_dose", rng, beside) for _ in range(60)]
    assert {made.format for made in doses} == {"shorthand"} and not any("metformin" in made.text for made in doses)
    with pytest.raises(Unfit):  # no dose of this drug is known: the dose would name the drug again
        makers.make("medication_dose", rng, with_value(form, "medication_name", makers.whole("Tylenol", "brand name", "Medication")))
    alone = [makers.make("medication_dose", rng, form) for _ in range(60)]
    assert {made.format for made in alone} == {contact.DOSE_WITH_DRUG}
    letter = with_value(dataclasses.replace(form, layout="letter"), "medication_name", makers.whole("metformin", "generic name"))
    assert contact.DOSE_WITH_DRUG in {makers.make("medication_dose", rng, letter).format for _ in range(60)}
    assert contact.has_known_dose("Metformin") and contact.has_known_dose("amoxicilline") and not contact.has_known_dose("Tylenol")


def test_a_geohash_stands_where_a_program_writes_it():
    """Sheet reading of round 4: a geohash in the messages of a host and a guest. A geohash and the id of a radio cell are codes of a
    program; a person shares a plus code of a map."""
    rng, formats = random.Random(9), {}
    for document, layout in (("travel_host_guest_messages", "chat"), ("retail_delivery_instruction", "short_text"), ("telecom_call_detail_records", "csv")):
        sheet = dataclasses.replace(a_context(rng, "geo_short_code", "AR", layout), document_type=document)
        formats[document] = {makers.make("geo_short_code", rng, sheet).format for _ in range(120)}
    assert formats["travel_host_guest_messages"] == formats["retail_delivery_instruction"] == {"plus code"}
    assert formats["telecom_call_detail_records"] >= {"geohash, 9 characters", "cell id MCC-MNC-LAC-CID"}



def test_the_time_stamps_of_one_document_have_one_time_zone_with_its_summer_time():
    """Sheet reading of round 4 (second reader): "-04:00" and "-08:00" in the rows of one Canadian driver log, "-08:00" in April (Pacific
    summer time is -07:00), "+01:00" in August in Italy. On a plan 41 of 133 blocks with 3 or more time stamps showed two or more
    offsets. A document has one zone, and a day in summer time shows the offset of summer time."""
    rng = random.Random("one zone")
    for country, summer, winter in (("IT", {"+02:00"}, {"+01:00"}), ("GB", {"+01:00"}, {"+00:00"}), ("CA", {"-04:00", "-06:00", "-07:00"}, {"-05:00", "-07:00", "-08:00"}),
                                    ("AU", {"+10:00", "+09:30", "+08:00"}, {"+11:00", "+10:30", "+08:00"}), ("MX", {"-06:00"}, {"-06:00"})):
        for today, offsets in ((datetime.date(2024, 8, 20), summer), (datetime.date(2025, 1, 25), winter)):
            seen = set()
            for document in ("logistics_driver_log", "telecom_call_detail_records", "security_siem_alert", "software_api_payload", "llm_trace_record"):
                context = dataclasses.replace(a_context(rng, "datetime_timestamp", country, "csv"), today=today, document_type=document)
                of_document = set()
                for _ in range(40):
                    made = makers.make("datetime_timestamp", rng, dataclasses.replace(context, person=a_person(rng, country, today)))
                    if made.value[-6] in "+-":
                        of_document.add(made.value[-6:])
                assert len(of_document) == 1, (country, document, of_document)
                seen |= of_document
            assert seen <= offsets, (country, today, seen)
    assert contact._sunday(2024, 3, -1) == datetime.date(2024, 3, 31) and contact._sunday(2024, 10, -1) == datetime.date(2024, 10, 27)
    assert contact._sunday(2025, 3, 2) == datetime.date(2025, 3, 9) and contact._sunday(2025, 11, 1) == datetime.date(2025, 11, 2)
    italy = dataclasses.replace(a_context(rng, "datetime_timestamp", "IT", "csv"), document_type="logistics_driver_log")
    assert contact._utc_offset(rng, italy, datetime.date(2024, 3, 30)) == "+01:00" and contact._utc_offset(rng, italy, datetime.date(2024, 3, 31)) == "+02:00"
    assert contact._utc_offset(rng, italy, datetime.date(2024, 10, 26)) == "+02:00" and contact._utc_offset(rng, italy, datetime.date(2024, 10, 27)) == "+01:00"


def test_a_reminder_of_an_appointment_holds_only_the_appointment_to_come():
    """Sheet reading of round 4 (second reader): the appointment "25-07-2025" in a reminder dated 2025-07-26. On a plan 5 of 5 reminders held an
    admission date of the past. The care date of a reminder is the appointment, and it lies after the date of the document."""
    rng = random.Random("reminder")
    for country in ("US", "FR", "DE", "ES", "IT", "BR"):
        formats = set()
        for _ in range(60):
            context = dataclasses.replace(a_context(rng, "date_of_care_event", country, rng.choice(("short_text", "form"))), document_type="health_appointment_reminder")
            formats.add(makers.make("date_of_care_event", rng, context).format)
        assert formats == {"appointment"}, (country, formats)
        other = dataclasses.replace(a_context(rng, "date_of_care_event", country, "prose"), document_type="health_discharge_summary")
        assert len({makers.make("date_of_care_event", rng, other).format for _ in range(60)}) >= 2, country


def test_the_persons_of_one_town_share_the_area_code_of_a_town_without_a_line_in_the_table():
    """Dry run of round 4: the six pupils of one class in Mödling had landlines with the area codes of St. Pölten, Wiener Neustadt and
    Krems. A town without a line of its own in contact.TOWN_AREAS takes one code of its region, the same for every person of the town."""
    rng = random.Random("one town")
    for country in ("AT", "DE", "IT", "US", "AR", "BR"):
        codes, known = {}, contact.TOWN_AREAS.get(country, {})
        for _ in range(600):
            context = a_context(rng, "phone_" + country.lower(), country, "form")
            home = common.home(context)
            if home.special != common.MILITARY_MAIL and home.place["city"] not in known:
                codes.setdefault((home.place["region"], home.place["city"]), set()).add(contact._home_area(context))
        assert len(codes) >= 10 and all(len(found) == 1 for found in codes.values()), (country, {town: found for town, found in codes.items() if len(found) > 1})
        assert len({code for found in codes.values() for code in found}) >= 3, country


def test_no_plus_tag_in_the_mail_address_of_a_cell_or_of_a_child():
    """Dry run of round 4: the four pupils of a class list (CSV) had the addresses "nour-locascio+netflix@...", "...+newsletter@...",
    "szhang+work@...", "...+newsletter@...": every row of a column takes the format of its first row. A plus tag stands in no cell and in
    no address of a child; a form of an adult still shows one now and then."""
    rng = random.Random("plus tag")
    for country in ("IT", "US", "DE"):
        for layout in ("csv", "table", "json"):
            assert not any("+" in makers.make("email_address_personal", rng, a_context(rng, "email_address_personal", country, layout)).value for _ in range(400)), (country, layout)
        children = (dataclasses.replace(context, person=a_person(rng, country, context.today, (6 * 366, 15 * 365)))
                    for context in (a_context(rng, "email_address_personal", country, "form") for _ in range(400)))
        assert not any("+" in makers.make("email_address_personal", rng, context).value for context in children), country
        adults = (dataclasses.replace(context, person=a_person(rng, country, context.today, (20 * 366, 70 * 365)))
                  for context in (a_context(rng, "email_address_personal", country, "form") for _ in range(1500)))
        assert any("+" in makers.make("email_address_personal", rng, context).value for context in adults), country


def test_the_date_of_an_event_in_a_field_or_a_cell_says_its_year():
    """Sheet reading of round 4: "Data della domanda: 13 apr" on a registration form; dry run: "Fecha de entrada: 30 abr" on an arrival card.
    Round 3 gave the year to the date of the document; every event date of a field or a cell says its year now. Running text may still
    write "on 30 April"."""
    rng = random.Random("year in a field")
    for country in ("IT", "CO", "GB", "DE", "FR", "BR"):
        for layout, document in (("form", "immigration_arrival_card"), ("form", "company_registration_form"), ("table", "logistics_driver_log"), ("key_value", "travel_eticket")):
            for _ in range(150):
                context = dataclasses.replace(a_context(rng, "date_event", country, layout), document_type=document)
                try:
                    made = makers.make("date_event", rng, context)
                except Unfit:
                    continue
                assert made.format != "short" and re.search(r"\d{4}|\b\d{1,2}\D\d{1,2}\D\d{2}\b", made.value), (country, document, made.value)
    letters = (dataclasses.replace(a_context(rng, "date_event", "GB", "prose"), document_type="travel_hotel_confirmation") for _ in range(400))
    assert "short" in {made.format for made in (makers.make("date_event", rng, context) for context in letters)}


# ------------------------------------------------------------------------------------------ build round 5: label space v2

NEW_HEALTH_TYPES = ("lab_or_billing_code", "blood_type", "genotype_or_rsid", "pharmacogenetic_or_hla_type", "raw_sequence_or_variant_file_line")
ADDRESS = re.compile(r"[A-Za-z0-9._+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+")
WORDS_OF = {"en": ("at", "dot"), "fr": ("arobase", "point"), "es": ("arroba", "punto"), "de": ("at", "Punkt"), "it": ("chiocciola", "punto"), "pt": ("arroba", "ponto")}
BIRTH_CUE = re.compile(r"born|birth|\bn[ée]e?\b|naiss|nacid|nacim|gebor|geburt|\bnat[oa]\b|nascit|nascid|nascim", re.IGNORECASE)


def test_the_new_health_types_are_in_the_scope():
    assert set(NEW_HEALTH_TYPES) <= set(SCOPE) and all(taxonomy.ENTITY[entity_id].match == "placed_occurrence" for entity_id in NEW_HEALTH_TYPES)
    assert {taxonomy.ENTITY[entity_id].label_class for entity_id in NEW_HEALTH_TYPES} == {"MEDICAL_CODE", "MEDICAL_TEST_RESULT", "GENETIC_DATA"}
    for entity_id in NEW_HEALTH_TYPES:  # a special-category type stands on no form, table or file through _ALSO_LISTED
        assert taxonomy._ALSO_LISTED[entity_id] and not [document for document in taxonomy._ALSO_LISTED[entity_id]
                                                        if taxonomy.DOCUMENT[document].layout in taxonomy.RECORD_LAYOUTS]


@pytest.mark.parametrize("entity_id", ["email_address_personal", "email_address_work"])
@pytest.mark.parametrize("country", ["US", "FR", "ES", "DE", "IT", "BR"])
def test_an_address_in_words_is_one_email_value_that_maps_back_to_the_address(entity_id, country):
    lang = LANGUAGE[country]
    at_word, dot_word = WORDS_OF[lang]
    spoken = [(context, made) for layout in ("transcript", "subtitle", "chat", "short_text", "prompt") for context, made in draw(entity_id, country, layout, seed=3, count=200)
              if made.format == "written in words"]
    assert 0.18 < len(spoken) / 1000 < 0.42  # three addresses in ten where a person speaks or types a message
    for context, made in spoken:
        assert "@" not in made.value and not made.parts and made.text == made.value  # one EMAIL value over the whole phrase
        assert makers.pieces(entity_id, made)[0].label_class == "EMAIL"
        local, at, domain = made.value.partition(f" {at_word} ")
        assert at and f" {dot_word} " in domain and " " not in local
        address = f"{local}@{domain.replace(f' {dot_word} ', '.')}"
        assert ADDRESS.fullmatch(address), made.value
        if entity_id == "email_address_personal":  # the address of the person, as every other maker gives it
            assert address == contact._personal_address(context)
    for layout in ("form", "table", "csv", "json", "log", "config", "key_value"):  # a form, a table and a file hold the address itself
        assert not [made for _, made in draw(entity_id, country, layout, seed=3, count=150) if made.format == "written in words"]
    assert contact._in_words("tessa.morgan@example.org", "en") == "tessa.morgan at example dot org"
    assert contact._in_words("a.b@mail.example.co.uk", "de") == "a.b at mail Punkt example Punkt co Punkt uk"


def test_an_extension_has_2_to_5_digits_and_is_inside_the_one_phone_value():
    five = Counter()
    for country in served("phone_extension"):
        for context, made in every_draw("phone_extension", country):
            extension = re.search(r"(?:ext\.?|x|extension|poste|extensión|int\.|Durchwahl|DW|App\.|interno|extensão|ramal|r\.) ?(\d+)$", made.value)
            assert extension and 2 <= len(extension[1]) <= 5 and not made.parts, made.value
            assert makers.pieces("phone_extension", made)[0].label_class == "PHONE"
            five[context.lang] += len(extension[1]) == 5
    assert set(five) == set(LANGUAGES) and all(count >= 20 for count in five.values()), five
    american = [made.value for _, made in draw("phone_us", "US", "prose", seed=4, count=600) if made.format == "with extension"]
    assert 0.12 < len(american) / 600 < 0.3 and any(re.search(r"(ext |x)\d{5}$", value) for value in american)
    assert all(not makers.pieces("phone_us", made)[1:] for _, made in draws("phone_us", "US"))


OLD_EVENT_DOCUMENTS = ("real_estate_land_registry_extract", "legal_inheritance_certificate", "legal_divorce_petition", "legal_name_change_decree", "legal_judgment",
                       "education_diploma_scan", "recruitment_cv", "public_vehicle_registration", "automotive_repair_order", "real_estate_eviction_notice",
                       "tax_property_bill", "legal_demand_letter")


def test_an_old_event_is_an_act_of_an_adult_before_the_document_and_names_no_birth():
    """Decision D40 E1. Measured before: 1 of 29 kinds of event reached back more than 2 years."""
    assert len(contact.OLD_EVENTS) == 8 and all(event in contact.EVENTS and event.of_an_adult for event in contact.OLD_EVENTS)
    long_past = [event for event in contact.EVENTS if event.earliest < -2 * 365]
    assert len(long_past) == 9 and len(contact.EVENTS) == 37
    for event in contact.OLD_EVENTS:
        assert event.latest <= -365 and -50 * 365 <= event.earliest <= -25 * 365
        assert set(event.labels) == set(LANGUAGES) and all(len(labels) >= 2 for labels in event.labels.values())
        assert not [label for labels in event.labels.values() for label in labels if BIRTH_CUE.search(label)]
        assert [document for document in taxonomy.DOCUMENT if event.documents.search(document)]  # the event has document types
    old_labels = {label for event in contact.OLD_EVENTS for labels in event.labels.values() for label in labels}
    other_labels = {label for event in contact.EVENTS if event not in contact.OLD_EVENTS for labels in event.labels.values() for label in labels}
    assert not old_labels & other_labels  # the cue of a date tells which event it is
    rng, old, minors = random.Random("old events"), 0, 0
    for document_type in OLD_EVENT_DOCUMENTS:
        for country in ("US", "FR", "ES", "DE", "IT", "BR"):
            for layout in ("letter", "form"):
                for _ in range(40):
                    today = TODAY - datetime.timedelta(days=rng.randint(0, 900))
                    person = a_person(rng, country, today)
                    context = Context(LANGUAGE[country], country, layout, person, POOLS[country], today, document_type=document_type, date_style="YYYY-MM-DD")
                    try:
                        made = makers.make("date_event", rng, context)
                    except Unfit:
                        continue
                    if made.cue not in old_labels:
                        continue
                    old += 1
                    assert not BIRTH_CUE.search(made.cue) and not BIRTH_CUE.search(made.text.replace(made.value, ""))
                    year = int(re.search(r"\d{4}", made.value)[0])  # every old event shows its year
                    adult = common.shifted(person.birth, 18)
                    assert adult.year <= year <= today.year - 1 or (year == today.year and False), (made.text, person.birth, today)
                    minors += completed_years(person.birth, today) < 19
    assert old > 600 and minors == 0  # a person under 19 has no act of an adult that is a year old


def test_an_old_event_in_digits_lies_between_the_18th_birthday_and_the_document():
    rng, checked = random.Random("old event days"), 0
    for _ in range(4000):
        today = TODAY - datetime.timedelta(days=rng.randint(0, 900))
        person = a_person(rng, "DE", today, (18 * 366, 95 * 365))
        context = Context("de", "DE", "json", person, POOLS["DE"], today, document_type="public_vehicle_registration", date_style="YYYY-MM-DD", label_style="snake")
        try:
            made = makers.make("date_event", rng, context)
        except Unfit:
            continue
        if "erstzulassung" in made.cue:
            day = datetime.date.fromisoformat(made.value)
            assert common.shifted(person.birth, 18) <= day <= today - datetime.timedelta(days=365), (day, person.birth, today)
            checked += 1
    assert checked > 100


def test_an_employment_date_reaches_back_as_far_as_the_working_life():
    far = 0
    for context, made in draw("date_of_employment", "FR", "json", seed=5, count=400):
        years = re.findall(r"(?:19|20)\d{2}", made.value)
        far += bool(years) and context.today.year - int(years[0]) > 30
        assert not years or int(years[0]) >= context.person.birth.year + 16
    assert far > 20  # of 400 persons of working age


def test_1000_draws_of_a_lab_result_give_no_blood_type():
    formats = set()
    for layout in ("prose", "form", "table", "csv", "letter"):
        for country in ("US", "FR", "DE", "ES", "IT"):
            for _, made in draw("lab_result_or_vital", country, layout, seed=6, count=40):
                formats.add(made.format)
                assert not re.fullmatch(r"(A|B|AB|O|0)( ?(\+|-|Rh.*|pos.*|neg.*))", made.value) and not re.search(r"blood|sangu|blutgruppe", made.text, re.IGNORECASE), made.text
    assert formats == {"lab value", "blood pressure", "body-mass index"}
    assert not [form for form in taxonomy.ENTITY["lab_result_or_vital"].formats if "blood type" in form or "Blutgruppe" in form]


@pytest.mark.parametrize("country", ["US", "FR", "ES", "DE", "IT", "BR"])
def test_a_blood_type_is_a_group_with_its_rhesus_factor_behind_a_cue(country):
    formats = Counter()
    for _, made in every_draw("blood_type", country):
        formats[made.format] += 1
        assert re.fullmatch(r"(A|B|AB|O|0)(\+|-| Rh\+| Rh-| Rh-positiv| Rh-negativ| Rh pos\.| Rh neg\.| pos| neg| posi[a-z]+| n[ée]ga[a-z]+)", made.value), made.value
        assert made.text != made.value and made.cue and re.search(r"blood|sangu|blutgruppe|groupe|grupo|gruppo|tipo", made.cue, re.IGNORECASE)
        assert {"with a sign": made.value[-1] in "+-" and "Rh" not in made.value, "with Rh": "Rh" in made.value}.get(made.format, made.value[-1].isalpha() or made.value.endswith("."))
    assert set(formats) == {"with a sign", "in words", "with Rh"}


def luhn_is_valid(number: str) -> bool:
    return sum(sum(divmod(int(digit) * (2 if index % 2 else 1), 10)) for index, digit in enumerate(reversed(number))) % 10 == 0


CODE_SHAPES = {"LOINC": r"\d{3,5}-\d", "ATC": r"[ABCDGHJLMNPRSV]\d{2}[A-Z]{2}\d{2}", "US MS-DRG": r"\d{3}", "DE G-DRG": r"[A-Z]\d{2}[A-IZ]", "FR GHM": r"\d{2}[CKMZ]\d{2}[1-4A-DJTZ]",
               "DE EBM": r"\d{5}", "CH TARMED": r"\d{2}\.\d{4}", "GB HRG": r"[A-Z]{2}\d{2}[A-Z]", "IE, AU Australian Refined DRG": r"[A-Z]\d{2}[ABCDZ]",
               "IT DRG": r"[0-5]\d{2}", "ES APR-GRD": r"[1-9]\d{1,2}", "BE INAMI": r"[1-9]\d{5}"}


def test_a_code_of_a_laboratory_or_billing_system_stands_behind_the_name_of_its_system():
    assert luhn_is_valid("45484") and luhn_is_valid("23457") and luhn_is_valid("7187") and luhn_is_valid("123455") and not luhn_is_valid("45485")  # LOINC 4548-4, 2345-7, 718-7
    systems = Counter()
    for country in ("US", "FR", "DE", "CH_DE", "CH_FR", "IT", "GB", "IE", "AU", "ES", "BE", "BR"):
        for context, made in every_draw("lab_or_billing_code", country):
            start = next(start for start in CODE_SHAPES if made.format.startswith(start))
            systems[country, start] += 1
            assert re.fullmatch(CODE_SHAPES[start], made.value) and not made.parts, (made.format, made.value)
            assert start != "ATC" or int(made.value[1:3]) in ATC_SECOND_LEVELS[made.value[0]], made.value  # the subgroup exists in its main group
            assert start != "LOINC" or luhn_is_valid(made.value.replace("-", ""))
            before = made.text[:made.start]  # the name of the system is the cue, in the same line and in front of the code
            assert made.cue and "\n" not in made.text and re.sub(r"[^a-z]", "", made.cue.lower()) in re.sub(r"[^a-z]", "", before.lower()), made.text
            assert re.search(r"loinc|atc|drg|ghm|gop|ebm|tarmed|hrg|grd|nomenclature", made.cue, re.IGNORECASE)
            assert start != "IT DRG" or 1 <= int(made.value) <= 579  # the 538 groups of version 24 have numbers from 001 to 579
    assert {start for country, start in systems if country == "US"} == {"LOINC", "ATC", "US MS-DRG"}
    assert {start for country, start in systems if country == "DE"} == {"LOINC", "ATC", "DE G-DRG", "DE EBM"}
    assert {start for country, start in systems if country == "FR"} == {"LOINC", "ATC", "FR GHM"} and ("CH_DE", "CH TARMED") in systems and ("CH_FR", "CH TARMED") in systems
    # build round 5, package misc-2: six more country keys have the case group or the tariff position of their bills
    national = {"GB": "GB HRG", "IE": "IE, AU Australian Refined DRG", "AU": "IE, AU Australian Refined DRG", "IT": "IT DRG", "ES": "ES APR-GRD", "BE": "BE INAMI"}
    for country, start in national.items():
        assert {found for key, found in systems if key == country} == {"LOINC", "ATC", start}, country
    assert {start for country, start in systems if country == "BR"} == {"LOINC", "ATC"}
    assert taxonomy.status("lab_or_billing_code") == "shape_only" and taxonomy.CLASS["MEDICAL_CODE"].completion == "closed"


# gene -> its allele groups (the first field of an allele name) in the IPD-IMGT/HLA database, release 3.66.0 (list of P groups, hla_nom_p.txt)
HLA_GROUPS = {
    "A": "01 02 03 11 23 24 25 26 29 30 31 32 33 34 36 43 66 68 69 74 80",
    "B": "07 08 13 14 15 18 27 35 37 38 39 40 41 42 44 45 46 47 48 49 50 51 52 53 54 55 56 57 58 59 67 73 78 81 82 83",
    "C": "01 02 03 04 05 06 07 08 12 14 15 16 17 18", "DRB1": "01 03 04 07 08 09 10 11 12 13 14 15 16", "DQB1": "02 03 04 05 06", "DQA1": "01 02 03 04 05 06",
}
# chromosome -> its length in the assembly GRCh38, in million bases, rounded down (ncbi.nlm.nih.gov/grc/human/data)
CHROMOSOME_MEGABASES = {"1": 248, "2": 242, "3": 198, "4": 190, "5": 181, "6": 170, "7": 159, "8": 145, "9": 138, "10": 133, "11": 135, "12": 133, "13": 114, "14": 107,
                        "15": 101, "16": 90, "17": 83, "18": 80, "19": 58, "20": 64, "21": 46, "22": 50, "X": 156}
# main group of the ATC system -> the therapeutic subgroups that it has (ATC/DDD index of the WHO Collaborating Centre, atcddd.fhi.no)
ATC_SECOND_LEVELS = {"A": range(1, 17), "B": (1, 2, 3, 5, 6), "C": (1, 2, 3, 4, 5, 7, 8, 9, 10), "D": range(1, 12), "G": range(1, 5), "H": range(1, 6),
                     "J": (1, 2, 4, 5, 6, 7), "L": range(1, 5), "M": (1, 2, 3, 4, 5, 9), "N": range(1, 8), "P": range(1, 4), "R": (1, 2, 3, 5, 6, 7), "S": range(1, 4),
                     "V": (1, 3, 4, 6, 7, 8, 9, 10, 20)}


def test_coded_genetic_values_have_their_shape():
    for country in ("US", "FR", "DE", "BR"):
        for _, made in every_draw("genotype_or_rsid", country):
            shapes = {"rsID with the two alleles": r"rs[1-9]\d{2,8} [ACGT]/[ACGT]", "rsID with the genotype in brackets": r"rs[1-9]\d{2,8}\([ACGT];[ACGT]\)",
                      "APOE genotype": r"APOE ([εeE])[234]/\1[234]"}
            assert re.fullmatch(shapes[made.format], made.value) and made.text != made.value and not made.parts, made.value
        for _, made in every_draw("pharmacogenetic_or_hla_type", country):
            shape = r"HLA-(A|B|C|DRB1|DQB1|DQA1)\*\d{2}:\d{2}" if made.format == "HLA allele" else r"[A-Z0-9]+ \*\d+[A-Z]?/\*\d+[A-Z]?"
            assert re.fullmatch(shape, made.value) and made.text != made.value, made.value
            if made.format == "HLA allele":  # the allele group exists for its gene
                gene, _, fields = made.value[4:].partition("*")
                assert fields[:2] in HLA_GROUPS[gene].split(), made.value
            assert made.format == "HLA allele" or made.value.split(" ")[0] in contact.STAR_ALLELES  # the gene is inside the value
        for _, made in every_draw("raw_sequence_or_variant_file_line", country):
            fields = made.value.split("\t")
            assert len(fields) == 10 and re.fullmatch(r"(chr)?(\d{1,2}|X)", fields[0]) and fields[1].isdigit() and re.fullmatch(r"rs\d+|\.", fields[2])
            assert re.fullmatch(r"[ACGT]", fields[3]) and re.fullmatch(r"[ACGT]{1,2}", fields[4]) and fields[3] != fields[4][0] and fields[6] == "PASS"
            assert re.fullmatch(r"[01][/|]1:\d+", fields[9]) and fields[8] == "GT:DP" and fields[7] == f"DP={fields[9].split(':')[1]}"
            assert 0 < int(fields[1]) < (CHROMOSOME_MEGABASES[fields[0].removeprefix("chr")] + 1) * 1_000_000, fields[:2]  # the position lies on its chromosome
            assert made.insert and not made.parts and "\n" not in made.text and len(made.value) < 120  # one span on one line, far below 512 tokens


# ------------------------------------------------------------------------------------------ fix round of wave 2


@pytest.mark.parametrize("entity_id", ["email_address_personal", "email_address_work"])
def test_an_address_in_words_is_common_where_a_person_speaks_and_rare_in_a_letter(entity_id):
    """Review of wave 2. Measured before: 58 of 253 personal addresses of an e-mail and 38 of 98 of a letter were in words, as many as in a
    transcript. Decision D40 P2 names about 4% of all e-mail values."""
    for layouts, low, high in ((("transcript", "subtitle", "chat", "short_text", "prompt"), 0.22, 0.40), (("letter", "email", "prose"), 0.02, 0.09)):
        made = [made for layout in layouts for country in ("US", "FR", "DE", "BR") for _, made in draw(entity_id, country, layout, seed=11, count=150)]
        assert low < sum(one.format == "written in words" for one in made) / len(made) < high, layouts
    assert contact.SPOKEN_LAYOUTS | contact.WRITTEN_LAYOUTS == contact.WORDS_LAYOUTS and not contact.SPOKEN_LAYOUTS & contact.WRITTEN_LAYOUTS


BANK_MESSAGES = ("banking_swift_mt103", "banking_mt940_statement", "banking_bai2_file")


@pytest.mark.parametrize("document_type", BANK_MESSAGES)
def test_a_bank_message_writes_the_name_of_a_person_in_capitals(document_type):
    """Decision D40 B3 and the review of wave 2. Measured before (760 draws per message): 147, 148 and 138 names in full capitals; the others
    were 'Baca, Charles', 'PARK Verna' and 'cynthia van halen', and a card form came with a title ('MRS JOYCE ZHANG')."""
    assert set(BANK_MESSAGES) == contact.BANK_MESSAGES and all(taxonomy.DOCUMENT[document].layout == "fixed_width" for document in BANK_MESSAGES)
    rng, formats, surname_first = random.Random(document_type), Counter(), 0
    for country in taxonomy.COUNTRY_KEYS:
        for _ in range(40):
            person = a_person(rng, country, TODAY)
            context = Context(LANGUAGE[country], country, "fixed_width", person, POOLS[country], TODAY, document_type=document_type, label_style="words")
            made = makers.make("person_name_listed_form", rng, context)
            formats[made.format] += 1
            assert not made.parts and (made.text == made.value or len(made.value) < contact.MIN_LENGTH and made.text == f"{made.cue}: {made.value}")  # no title
            assert made.value == made.value.upper() and made.value.isascii() and "," not in made.value, made.value
            family = common.latin(person.family.translate(contact.MACHINE_LETTERS)).upper()
            assert family in made.value, (made.value, person.family)
            surname_first += made.value.startswith(family)
    assert set(formats) == {"surname first, upper case", "embossed card form"} and min(formats.values()) > 150
    assert 400 < surname_first < 760  # both orders occur
    order = [made.value for _, made in ((None, makers.make("person_name_listed_form", rng, Context("en", "US", "form", a_person(rng, "US", TODAY), POOLS["US"], TODAY,
                                                                                               document_type="banking_transfer_order"))) for _ in range(300))]
    assert any("," in value for value in order) and any(value != value.upper() for value in order)  # a form of a bank keeps the forms of a list


# ------------------------------------------------------------------------------------------ build round 5, wave 3 (package misc)

MESSAGE_COUNTRIES = ("US", "FR", "ES", "DE", "IT", "BR")


def test_an_edifact_order_writes_its_date_as_ccyymmdd_before_the_format_code_102():
    """Lead item C2. Measured before: 300 of 300 dates of an EDIFACT order were ISO dates under DTM+137 ("DTM+137:2026-08-15"). The segment
    is DTM+137:CCYYMMDD:102 (GS1 EANCOM: DTM+137:20021008:102'): the value is the eight digits, and the text of the sheet holds the format
    code behind it, so that the writer copies both."""
    for country in MESSAGE_COUNTRIES:
        for context, made in message_draws("date_event", "company_edi_order_message", country, 50):
            assert made.format == contact.EDIFACT_DAY and re.fullmatch(r"20\d{6}", made.value) and made.text == f"{made.value}:102", made
            day = datetime.datetime.strptime(made.value, "%Y%m%d").date()
            assert abs((day - context.today).days) <= 120 and not made.parts and made.cue
            assert makers.pieces("date_event", made)[0].label_class == "DATE"


def test_a_passenger_list_message_writes_its_dates_as_yymmdd():
    """Lead item C2. Measured before (300 draws per type): the birth date stood as 14MAR87 under DTM+329, 218 issue and expiry dates as ISO
    dates and 82 with the month in words under DTM+182 and DTM+36, and 300 ISO dates under DTM+189. The PAXLST implementation guide of
    WCO, IATA and ICAO writes DTM+329:640217', DTM+36:150723' and DTM+182:121006': six digits, no format code. DTM+189 holds the departure
    with its clock time (DTM+189:1303221615:201'): a date alone does not stand there, so the message gets no date_event."""
    for country in MESSAGE_COUNTRIES:
        for context, made in message_draws("date_of_birth_compact", "travel_paxlst_message", country, 50):
            assert made.value == f"{context.person.birth:%y%m%d}" and made.text == made.value and made.cue == "DTM+329", made
        days = {}
        for context, made in message_draws("date_of_issue_or_expiry", "travel_paxlst_message", country, 80):
            assert re.fullmatch(r"\d{6}", made.value) and made.text == made.value and made.format in (contact.PAXLST_ISSUE, contact.PAXLST_EXPIRY), made
            day = datetime.datetime.strptime(made.value, "%y%m%d").date()
            assert (day <= context.today) == (made.format == contact.PAXLST_ISSUE) or day == context.today, (context.today, made)
            days[made.format] = days.get(made.format, 0) + 1
        assert set(days) == {contact.PAXLST_ISSUE, contact.PAXLST_EXPIRY} and min(days.values()) >= 15, days
        rng = random.Random(f"departure {country}")
        context = dataclasses.replace(a_context(rng, "date_event", country, "payload"), document_type="travel_paxlst_message", label_style="words",
                                      date_style=common.ISO_DATE_STYLE)
        with pytest.raises(Unfit):
            makers.make("date_event", rng, context)
    assert contact.PAXLST_ISSUE.startswith("issue") and not contact.PAXLST_EXPIRY.startswith("issue")  # registry_finance.FILE_TAGS reads the start


def test_a_reservation_dump_writes_the_day_of_a_flight_as_in_its_segment_line():
    """Lead item C2. Measured before: 300 of 300 flight days of a reservation dump were ISO dates. The line of a flight segment writes the
    day and the English short month in capitals, without the year ("2 AF 006 Y 24NOV 2 CDGJFK HK1"), in every language."""
    months = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
    for country in MESSAGE_COUNTRIES:
        for context, made in message_draws("date_event", "travel_pnr_dump", country, 50):
            assert made.format == contact.SEGMENT_DAY and re.fullmatch(r"\d{2}[A-Z]{3}", made.value) and made.text == made.value, made
            day = datetime.date(context.today.year, months[made.value[2:]], int(made.value[:2]))
            assert min(abs((day.replace(year=year) - context.today).days) for year in (context.today.year - 1, context.today.year, context.today.year + 1)
                       if (day.month, day.day) != (2, 29) or year % 4 == 0) <= 200, (context.today, made)


def test_a_date_in_the_form_of_a_message_stands_in_that_message_only():
    """The three forms belong to their file: a letter, a form and a table never hold one, and outside a sheet no draw gives one."""
    in_messages = {"date_event": {contact.EDIFACT_DAY, contact.SEGMENT_DAY}, "date_of_issue_or_expiry": {contact.PAXLST_ISSUE, contact.PAXLST_EXPIRY}}
    assert {entity_id: {description for formats in contact.MESSAGE_DATES.values() for description in formats.get(entity_id, ())} - {"MRZ field"}
            for entity_id in ("date_event", "date_of_issue_or_expiry")} == in_messages
    assert set(contact.MESSAGE_DATES) == {"company_edi_order_message", "travel_paxlst_message", "travel_pnr_dump"} <= set(taxonomy.DOCUMENT)
    rng = random.Random("no message date")
    for entity_id, formats in in_messages.items():
        assert formats <= {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)}
        for document_type, layout in (("", "prose"), ("", "csv"), ("legal_summons", "letter"), ("retail_order_confirmation", "email"), ("travel_eticket", "form")):
            for _ in range(150):
                context = dataclasses.replace(a_context(rng, entity_id, "US", layout), document_type=document_type)
                try:
                    assert makers.make(entity_id, rng, context).format not in formats, (entity_id, document_type)
                except Unfit:
                    pass


def test_the_stale_entries_of_the_taxonomy_name_what_label_space_v2_left_them():
    """Lead item C10. Label space v2 moved formats to new entity types; the old entries still showed them, so the find prompt of the
    annotator gave one example under two types (reports of pools-health, makers-codes and records-bank of wave 2)."""
    def examples(entity_id: str) -> str:
        return " | ".join(taxonomy.ENTITY[entity_id].formats)

    genetic = taxonomy.ENTITY["genetic_finding"]
    assert not re.search(r"HGVS|karyotype|trisomy|c\.\d", examples("genetic_finding")) and "SNP genotype" in examples("genetic_finding")
    assert "HGVS" not in genetic.check_rule and "caryotype" not in " ".join(genetic.cues)
    assert all(moved in genetic.notes for moved in ("gene_variant_hgvs", "karyotype", "carrier_or_predisposition_status"))
    assert not re.search(r"GdB|Pflegegrad|RQTH|invalidità civile|care level|degree", examples("disability_or_impairment"))
    assert "disability_degree_or_care_level" in taxonomy.ENTITY["disability_or_impairment"].notes
    assert not re.search(r"IVF|contracepti", examples("pregnancy_or_reproductive_status"))
    assert "contraception_or_fertility_treatment" in taxonomy.ENTITY["pregnancy_or_reproductive_status"].notes
    # the formats that the pool module reads keep their descriptions (makers/pooled.py finds a format by its description)
    assert {taxonomy.description_of(form) for form in taxonomy.ENTITY["disability_or_impairment"].formats} == {"en", "fr", "it"}
    assert {taxonomy.description_of(form) for form in taxonomy.ENTITY["pregnancy_or_reproductive_status"].formats} == {"en", "fr", "de", "es"}
    assert {taxonomy.description_of(form) for form in genetic.formats} == {"SNP genotype", "in words"}
    # each example of a moved format stands under its new type only
    for moved, pattern in (("gene_variant_hgvs", r"c\.\d"), ("karyotype", r"47,XXY"), ("disability_degree_or_care_level", r"GdB|Pflegegrad"),
                           ("contraception_or_fertility_treatment", r"IVF")):
        assert re.search(pattern, examples(moved)), moved
    reference = taxonomy.ENTITY["transaction_reference"]
    assert "MT940" in reference.notes and "BAI2" in reference.notes  # the sender's reference of a bank message stands in three files


def test_every_phone_type_with_a_fixed_line_has_the_format_with_an_extension():
    """Lead item C10: the format "with extension" stood in the entries of the US, Germany and Austria only. Now every phone type with a
    verified fixed line has it (not Colombia). The US writes x204, Germany and Austria the extension after a hyphen; every other country
    the extension word of the language behind a fixed line, as phone_extension does. One PHONE span holds the number and the extension."""
    with_extension = {entity_id for entity_id in contact.PHONE_PATTERNS
                      if contact.WITH_EXTENSION in {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)}}
    assert with_extension == set(contact.LANDLINE_FORMATS) == set(contact.PHONE_PATTERNS) - {"phone_co"}
    words = {"en": r"ext\.?|x|extension", "fr": r"poste", "es": r"ext\.|extensión|int\.", "de": r"Durchwahl|DW|App\.", "it": r"int\.|interno", "pt": r"ext\.|extensão|ramal|r\."}
    for country in served("phone_extension"):
        entity_id = contact.PHONE_TYPE[country]
        made = [made for context, made in draw(entity_id, country, "prose", seed=6, count=600) if made.format == contact.WITH_EXTENSION]
        assert 0.04 < len(made) / 600 < 0.3, (country, len(made))
        for value in made:
            assert not value.parts and value.text == value.value and makers.pieces(entity_id, value)[0].label_class == "PHONE"
            if entity_id not in OWN_EXTENSION_FORMS:
                tail = EXTENSION_TAIL.search(value.value)
                assert tail and re.fullmatch(words[LANGUAGE[country]], re.sub(r"[ ,\d]", "", tail[0])), (country, value.value)
                assert re.fullmatch(NUMBERING_PLANS[country], plain_number(EXTENSION_TAIL.sub("", value.value))), (country, value.value)
    assert contact._dialled("FR", "01 23 45 67 89 poste 4417") == "33123456789" and contact._dialled("BR", "(21) 2345-6789, ramal 417") == "552123456789"
    assert contact._dialled("GB", "020 7946 0958 ext. 4417") == "442079460958" and contact._dialled("IT", "06 1234 5678 int. 417") == "390612345678"


def test_a_child_has_no_number_with_an_extension():
    """A person under 16 has no extension of a switchboard (the rule of phone_extension), also not as a format of the phone number."""
    rng = random.Random("child extension")
    for country in ("US", "DE", "FR", "GB", "BR"):
        entity_id = contact.PHONE_TYPE[country]
        for _ in range(300):
            today = TODAY - datetime.timedelta(days=rng.randint(0, 900))
            context = Context(LANGUAGE[country], country, "prose", a_person(rng, country, today, (6 * 366, 15 * 365)), POOLS[country], today)
            assert makers.make(entity_id, rng, context).format != contact.WITH_EXTENSION



# ---------- build round 5, wave 3, fix round of package misc ----------

CODE_TYPE = "region_or_country_code_in_address_field"
PLACE_CODE = r"[A-ZÄÖÜ][A-Za-zÄÖÜ]{0,2}"  # the shape of a letter code of wide_pools.PLACE_CODE (OH, NSW, ANT)
# country -> the entity types of the values in the region slot of a structured address (measured on the place pool, fix round of wave 3):
# a letter code or an abbreviation of a first-level region (SD, NSW, Jal.), the name of a first-level region (Buenos Aires, Madrid), a unit
# below the first level by its name (County Down, Co. Mayo, Burgos). In Italy the slot holds the code of the province (MI, NU), a letter code
# as every other code of the slot (item S12 of batch 5). No value: the slot is empty in France, Belgium, Germany and Austria.
REGION_SLOT = {
    "US": {CODE_TYPE}, "AU": {CODE_TYPE}, "CA": {CODE_TYPE}, "QC": {CODE_TYPE}, "CH_FR": {CODE_TYPE}, "CH_DE": {CODE_TYPE}, "IT": {CODE_TYPE},
    "BR": {CODE_TYPE}, "MX": {CODE_TYPE}, "CO": {CODE_TYPE, "region_or_state"}, "AR": {"region_or_state"},
    "ES": {"region_or_state", "district_or_county"}, "GB": {"district_or_county"}, "IE": {"district_or_county"}, "FR": set(), "BE": set(), "DE": set(),
    "AT": set(), "PT": set(),
}
# country -> the type of a value that 1 to 6 places of the pool have (CDMX among the abbreviations of the Mexican states; Açores and Madeira,
# the two regions of Portugal that an address names)
RARE_IN_REGION_SLOT = {"MX": {"region_or_state"}, "PT": {"region_or_state"}}
# The countries whose addresses write the letter code of a unit below the first level in the region slot. The slot decides the class of
# such a code too (item S12 of batch 5, in place of lead decision 12 of gate G3): it is a value of the code type as every other letter code.
CODE_BELOW_FIRST_LEVEL = {"IT"}


@pytest.mark.parametrize("country", sorted(REGION_SLOT))
def test_the_region_and_country_slots_of_a_structured_address_have_the_type_of_their_value(country):
    """Decision S05 of label space v2 (gate G3: the slot typed every value region_or_state, and the ISO code of the country `country`). A
    letter code in the slot is a value of region_or_country_code_in_address_field (the code of a first-level region, and the code of an
    Italian province: item S12 of batch 5), the name of a first-level region of region_or_state, and the name of a unit below the first
    level (a county, a province of Spain) of district_or_county with the class LOCATION."""
    from piily.synth import gazetteer

    name, iso = common.COUNTRY_NAMES[country]
    seen = set()
    for context, made in draw("address_structured_syntax", country, "form", seed=11, count=400):
        region = common.home(context).place["region"]
        places = [part for part in made.parts if part.entity_type in ("region_or_state", "district_or_county", CODE_TYPE, "country")]
        if made.format == "address split in JSON fields":
            assert not places, made
            continue
        *slot, land = places  # the country slot is the last field of a vCard address and of an HL7 address
        land_text = made.text[land.start:land.end]
        assert (land.entity_type, land_text.casefold()) in ((CODE_TYPE, iso.casefold()), ("country", name.casefold())), made
        assert land.label_class == "REGION_OR_COUNTRY" and len(slot) == bool(region), made
        for part in slot:
            piece = made.text[part.start:part.end]
            seen.add(part.entity_type)
            assert piece.casefold() == region.casefold(), made
            short = bool(re.fullmatch(PLACE_CODE, region)) or "." in region and gazetteer.region_of(common.home(context).area.region, country)
            if part.entity_type == "region_or_state":
                assert gazetteer.region_of(piece, country) and part.label_class == "REGION_OR_COUNTRY", (piece, made.text)
            elif part.entity_type == CODE_TYPE:
                assert short and not gazetteer.region_of(piece, country), (piece, made.text)
                assert part.label_class == "REGION_OR_COUNTRY", (piece, made.text)
            else:
                assert not short and not gazetteer.region_of(piece, country), (piece, made.text)
                assert part.label_class == "LOCATION", (piece, made.text)
    assert REGION_SLOT[country] <= seen <= REGION_SLOT[country] | RARE_IN_REGION_SLOT.get(country, set()), seen


def code_draws(document_type: str, country: str, count: int = 120) -> Counter:
    """The code systems of `count` values of lab_or_billing_code on a sheet of this document type; "Unfit" for a value that the document
    cannot hold."""
    rng, systems = random.Random(f"code system:{document_type}:{country}"), Counter()
    for _ in range(count):
        context = dataclasses.replace(a_context(rng, "lab_or_billing_code", country, taxonomy.DOCUMENT[document_type].layout), document_type=document_type)
        try:
            made = makers.make("lab_or_billing_code", rng, context)
        except Unfit:
            systems["Unfit"] += 1
            continue
        systems[next(start for start in CODE_SHAPES if made.format.startswith(start))] += 1
    return systems


def test_a_code_system_stands_only_in_the_documents_of_its_trade():
    """Review of wave 3: the maker drew the code system without the document type, so a lab report held ATC and DRG codes (44 of 80 draws)
    and a bill or a statement of benefits LOINC codes (46 and 40 of 80). A lab report names its tests with LOINC; a bill and a statement of
    benefits give the case group or the tariff position of the country (none where the taxonomy shows no such system: the value is Unfit);
    a clinical note gives the LOINC code of a test and the ATC code of a drug."""
    billing = {"US": {"US MS-DRG"}, "DE": {"DE G-DRG", "DE EBM"}, "FR": {"FR GHM"}, "CH_DE": {"CH TARMED"}, "IT": {"IT DRG"}, "ES": {"ES APR-GRD"},
               "GB": {"GB HRG"}, "IE": {"IE, AU Australian Refined DRG"}, "AU": {"IE, AU Australian Refined DRG"}, "BE": {"BE INAMI"}, "PT": {"Unfit"},
               "BR": {"Unfit"}}
    for country, systems in billing.items():
        assert set(code_draws("health_lab_report", country)) == {"LOINC"}, country
        for document_type in ("health_patient_bill", "insurance_explanation_of_benefits"):
            assert set(code_draws(document_type, country)) == systems, (document_type, country)
        for document_type in ("health_discharge_summary", "health_discharge_summary_pdf_text", "health_progress_note", "health_referral_letter"):
            assert set(code_draws(document_type, country)) == {"LOINC", "ATC"}, (document_type, country)
    # every document type that lists the type is a document of one of the trades: a new one must get its code systems here
    listed = {document.id for document in taxonomy.DOCUMENT_TYPES if "lab_or_billing_code" in document.entity_types}
    assert listed == set().union(*contact.FORMAT_DOCUMENTS["lab_or_billing_code"].values())
    assert set(contact.FORMAT_DOCUMENTS["lab_or_billing_code"]) == set(contact.CODE_SYSTEMS)


def test_the_extension_word_of_austria_stands_only_behind_an_austrian_number():
    """Review of wave 3: "DW" is the Austrian short form of Durchwahl; a Swiss number got it ('0719281026 DW 66978'), and a German one too."""
    def words(entity_id: str, country: str) -> Counter:
        made = [made for _, made in draw(entity_id, country, "prose", seed=8, count=600) if entity_id == "phone_extension" or made.format == contact.WITH_EXTENSION]
        return Counter(bool(re.search(r"\bDW\b", value.value)) for value in made)

    for country in ("CH_DE", "DE"):
        for entity_id in ("phone_extension", contact.PHONE_TYPE[country]):
            assert words(entity_id, country)[True] == 0, (entity_id, country)
    assert words("phone_extension", "AT")[True] > 20 and words("phone_extension", "AT")[False] > 20


def test_the_entry_of_a_genetic_finding_names_the_type_of_a_drawn_rs_genotype():
    """Review of wave 3: the pool list of genetic_finding (stratum snp) and the sheet type genotype_or_rsid both give 'rs429358 C/T'. The
    stratum is a part of the pool builder (not a file of this package), so the entry says which type is which."""
    assert "genotype_or_rsid" in taxonomy.ENTITY["genetic_finding"].notes


# ---------- build round 5, package misc-2 (after gate G3) ----------

def test_the_code_of_an_italian_province_in_the_region_slot_has_the_code_type():
    """Item S12 of batch 5, conflict 3 (in place of lead decision 12 of gate G3; blind read of pilot 5: 'RN' in
    'ADR;TYPE=home:;;Via San Pietro, 49/A;Rimini;RN;47921;Italia', LOCATION, ruled the wrong class). The region slot of an Italian address
    holds the code of the province (NU, MI), a unit below the first level. The slot decides the class of a letter code: the code is a
    value of the code type with the class REGION_OR_COUNTRY, as the class texts say, and no piece of the address is a
    district_or_county. The code of the country in the country slot keeps the code type."""
    slots = Counter()
    for context, made in draw("address_structured_syntax", "IT", "form", seed=12, count=300):
        province = common.home(context).place["region"]
        assert re.fullmatch("[A-Z]{2}", province), province
        for part in made.parts:
            piece = made.text[part.start:part.end]
            if piece.upper() == province:
                slots[part.entity_type, part.label_class] += 1
            assert part.entity_type != CODE_TYPE or piece.upper() in (province, "ITA"), made
            assert part.entity_type != "district_or_county", made
    assert set(slots) == {(CODE_TYPE, "REGION_OR_COUNTRY")} and slots[CODE_TYPE, "REGION_OR_COUNTRY"] > 150, slots


def test_only_italy_writes_the_code_of_a_unit_below_the_first_level_in_the_region_slot():
    """Item S12 of batch 5, every country of the slot. The place links say what a letter code of the place pool names: a region with one
    code has its own code (OH for Ohio), a region with several codes has the codes of its smaller units (MI and BG in Lombardia). Only
    Italian places have a code of a smaller unit, and no place lies in a region below the first level that has a code of its own (a
    territory of the United States). In Italy every code is the code of a province, also AO (the one province of the Valle d'Aosta): the
    slot is the province of the address. A code of every other country names a first-level region. Every letter code of the slot has the
    code type: the slot decides, not the level of the unit."""
    from piily.synth import gazetteer

    below, types = Counter(), Counter()
    for country in taxonomy.COUNTRY_KEYS:
        for place in POOLS[country]["place"]:
            value = place["region"]
            if not re.fullmatch(PLACE_CODE, value) or (place["city"], place["postcode"]) not in common._links(country)[0]:
                continue
            lies = common.area(country, place)
            first_level = gazetteer.region_of(lies.region, country)
            below[country] += value == lies.code and not (first_level and common.first_level_code(country, lies))
            types[country, contact._region_slot_type(value, country, lies)] += 1
    assert {country for country, count in below.items() if count} == CODE_BELOW_FIRST_LEVEL and below["IT"] > 100, below
    coded = {country for country, _ in types}
    assert coded == {"US", "AU", "CA", "QC", "CH_FR", "CH_DE", "IT", "BR", "CO"}, coded
    assert set(types) == {(country, CODE_TYPE) for country in coded}, types
    # the shape of a letter code is defined in the pool builder and again in makers/contact.py (the builder imports the makers): the two stay equal
    from piily.synth import wide_pools

    assert contact.PLACE_CODE.pattern == wide_pools.PLACE_CODE.pattern == PLACE_CODE
    aosta, ohio, jalisco = common.Area("Valle d'Aosta", "AO", (), "", ()), common.Area("Ohio", "OH", (), "", ()), common.Area("Jalisco", "JAL", (), "", ())
    assert contact._region_slot_type("AO", "IT", aosta) == CODE_TYPE and contact._region_slot_type("OH", "US", ohio) == CODE_TYPE
    assert not hasattr(contact, "SMALLER_UNIT_CODES")  # no country has a rule of its own for a letter code
    assert contact._region_slot_type("Jal.", "MX", jalisco) == CODE_TYPE and contact._region_slot_type("Lombardia", "IT", aosta) == "region_or_state"


# The country keys whose bills hold a billing code: the five of wave 3 and the six whose code system a public source confirmed in package
# misc-2 (the sources stand in makers/contact.py). No source was found for the other eight: a bill of these countries holds no such code.
BILLING_CODE_COUNTRIES = {"US", "DE", "FR", "CH_DE", "CH_FR", "GB", "IE", "AU", "IT", "ES", "BE"}


def test_a_bill_holds_a_billing_code_in_eleven_country_keys():
    """Gate G3, backlog of package misc: lab_or_billing_code was Unfit on a bill and on a statement of benefits in 14 of the 19 country keys
    (80 of 80 draws for Italy and Spain). A bill of the United Kingdom now gives the HRG, of Ireland and Australia the AR-DRG, of Italy the
    DRG, of Spain the APR-GRD and of Belgium the number of the INAMI nomenclature; in the eight keys without a confirmed system the
    document still holds no such code."""
    for country in taxonomy.COUNTRY_KEYS:
        for document_type in ("health_patient_bill", "insurance_explanation_of_benefits"):
            systems = code_draws(document_type, country, 40)
            if country in BILLING_CODE_COUNTRIES:
                assert "Unfit" not in systems and not {"LOINC", "ATC"} & set(systems), (country, document_type, systems)
            else:
                assert set(systems) == {"Unfit"}, (country, document_type, systems)
    assert len(BILLING_CODE_COUNTRIES) == 11 and len(set(taxonomy.COUNTRY_KEYS) - BILLING_CODE_COUNTRIES) == 8


def test_the_format_of_the_australian_code_system_names_no_other_country():
    """The description of a format names its countries by their codes, and "AR" is the code of Argentina: the description of the AR-DRG
    format spells the name of the system out, so that an Argentine and a Colombian document do not get it."""
    described = {country: [text for text in common.descriptions("lab_or_billing_code", country, LANGUAGE[country]) if "DRG" in text or "GRD" in text]
                 for country in taxonomy.COUNTRY_KEYS}
    assert described["IE"] == described["AU"] == ["IE, AU Australian Refined DRG, letter + 2 digits + letter"]
    assert described["IT"] == ["IT DRG, 3 digits"] and described["ES"] == ["ES APR-GRD, up to 3 digits"] and described["US"] == ["US MS-DRG, 3 digits"]
    assert not described["AR"] and not described["CO"] and not described["MX"] and not described["AT"] and not described["PT"]
    rng = random.Random("levels")  # the complexity level D is rare (5 of the 801 code strings of the price list): 4,000 codes show it
    letters = Counter(contact._ar_drg(rng)[-1] for _ in range(4000))
    assert set(letters) == set("ABCDZ") and letters["A"] > letters["C"] > letters["D"] and letters["B"] > letters["Z"] > letters["D"], letters
    assert {made.value[-1] for _, made in draw("lab_or_billing_code", "IE", "form", seed=13, count=300) if made.format.startswith("IE, AU")} <= set("ABCDZ")


# ---------- build round 5, package misc-2, fix round after the first gate ----------

def test_no_name_of_a_code_system_is_a_field_label_of_another_type_in_its_country():
    """Review of package misc-2: the bare word "INAMI" was a name of the Belgian nomenclature number (MEDICAL_CODE) and is a field label of
    be_inami_riziv, the number of a care provider (PROFESSIONAL_LICENCE). One cue must not stand over two classes on the same kind of
    document: the Belgian names say "nomenclature"."""
    shared = []
    for country in taxonomy.COUNTRY_KEYS:
        lang = LANGUAGE[country]
        names = {name.casefold() for description in common.descriptions("lab_or_billing_code", country, lang) for name in contact.CODE_SYSTEMS[description][0]}
        for entity_id, by_country in common._type_labels(lang).items():
            if entity_id != "lab_or_billing_code":
                shared += [(country, entity_id, label) for label in by_country.get(country, ()) if label.casefold() in names]
    assert not shared, shared
    belgian = {made.cue for document_type in ("health_patient_bill", "insurance_explanation_of_benefits")
               for made in (makers.make("lab_or_billing_code", rng, dataclasses.replace(a_context(rng, "lab_or_billing_code", "BE", layout), document_type=document_type))
                            for rng in [random.Random(f"belgian bill:{document_type}")] for layout in ("form", "prose") for _ in range(150))}
    assert belgian and all("nomenclature" in cue.lower() for cue in belgian), belgian
    assert "INAMI" not in [cue.strip() for cue in taxonomy.ENTITY["lab_or_billing_code"].cues[0].split(",")]


def test_a_form_that_is_filled_in_before_the_care_holds_no_discharge_date():
    """Review of package misc-2: on a patient registration form (health_intake_form, a list entry of package lists-2) 176 of 900 care dates
    stood under a word of a discharge ("Date de sortie: 30/12/2025" on a form of the day after). The form is filled in before the care: it
    holds an admission or an appointment. A discharge summary keeps its discharge date."""
    discharge = re.compile(r"discharge|sorti|\balta\b|entlass|dimission", re.IGNORECASE)
    assert all(discharge.search(word) for words in contact.DISCHARGE_WORDS.values() for word in words)
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):
        rng, cues = random.Random(f"intake:{country}"), Counter()
        for index in range(300):
            context = dataclasses.replace(a_context(rng, "date_of_care_event", country, ("form", "prose")[index % 2]), document_type="health_intake_form")
            made = makers.make("date_of_care_event", rng, context)
            assert not discharge.search(made.cue) and not discharge.search(made.text[:made.start]), (country, made)
            cues[made.format] += 1
        assert len(cues) >= 2, cues  # an admission and an appointment
        other = dataclasses.replace(a_context(rng, "date_of_care_event", country, "form"), document_type="health_discharge_summary")
        assert any(discharge.search(makers.make("date_of_care_event", rng, other).cue) for _ in range(300)), country


def stamps_on(document_type: str, country: str, count: int = 300) -> Counter:
    """The forms of `count` time stamps on a sheet of a document type: the format, with the kind of ISO form."""
    rng, forms = random.Random(f"stamps:{document_type}:{country}"), Counter()
    for _ in range(count):
        context = dataclasses.replace(a_context(rng, "datetime_timestamp", country, taxonomy.DOCUMENT[document_type].layout), document_type=document_type)
        made = makers.make("datetime_timestamp", rng, context)
        forms[made.format if made.format != "ISO 8601" else "ISO with T" if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d.*", made.value) else "ISO with a space"] += 1
    return forms


def test_a_file_whose_syntax_fixes_the_form_of_a_moment_writes_it_with_the_letter_t():
    """Review of package misc-2: 187 of 900 stamps of a FHIR bundle and 198 of 900 of an XML message had the form "2026-11-24 10:15:00".
    A FHIR instant and an xsd:dateTime of an XML file take the letter T between day and time. A JSON payload of a program and a row of a
    CSV export keep the form with a space."""
    for document_type in ("health_fhir_bundle", "software_xml_message", "security_saml_assertion", "travel_gps_track_file", "media_feed_or_sitemap"):
        for country in ("US", "DE", "BR"):
            assert set(stamps_on(document_type, country)) == {"ISO with T"}, (document_type, country)
    for document_type in ("software_api_payload", "telecom_call_detail_records"):
        forms = stamps_on(document_type, "US")
        assert set(forms) == {"ISO with T", "ISO with a space"} and forms["ISO with a space"] >= 30, forms


def test_a_literal_of_source_code_has_no_time_stamp_in_the_form_of_a_log_line():
    """Backlog of package lists-2: a fixture row, a notebook cell, a query with literals and a diff of fixtures hold a time stamp as a literal
    of the code. The forms of a log line (the syslog form without a year, the form of a web server log) stand in the lines of a log and in
    running text, not in such a literal. A log keeps them."""
    for document_type in ("software_source_fixture", "software_notebook_cell", "software_sql_query_with_literals", "software_fixture_diff", "devops_database_dump"):
        assert taxonomy.DOCUMENT[document_type].layout in contact.LITERAL_LAYOUTS
        assert not set(stamps_on(document_type, "US")) & contact.LOG_LINE_STAMPS, document_type
    log = next(document_type.id for document_type in taxonomy.DOCUMENT_TYPES if document_type.layout == "log" and "datetime_timestamp" in document_type.entity_types)
    assert set(stamps_on(log, "US")) >= contact.LOG_LINE_STAMPS
