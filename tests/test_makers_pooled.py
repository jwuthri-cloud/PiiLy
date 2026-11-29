"""The makers of the pool entity types (makers/pooled.py) and the lists they draw from (data/synth/pools_wide)."""

import ast
import dataclasses
import datetime
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import pytest
from test_taxonomy import CHECKS, german_pzn

from piily.synth import gazetteer, makers, taxonomy, wide_kind_model, wide_kinds, wide_pools
from piily.synth.makers import common, government, pooled
from piily.synth.train_sheets import load_pools

POOL_TYPES = [entity_type.id for entity_type in taxonomy.ENTITY_TYPES if entity_type.source == "pool" and taxonomy.status(entity_type.id) != "planned"]
LANGUAGES = list(taxonomy.LANGUAGE_COUNTRIES)
LANGUAGE_OF = wide_pools.LANGUAGE_OF
DRAWS = 300
PROSE_LAYOUTS, FIELD_LAYOUTS, CELL_LAYOUTS = ("prose", "letter"), ("form", "key_value"), ("table", "json")
LAYOUTS = PROSE_LAYOUTS + FIELD_LAYOUTS + CELL_LAYOUTS  # one third each
TODAY = datetime.date(2026, 11, 24)
POOLS = load_pools()
NEVER_LABELLED = set(taxonomy.NEVER_LABELLED_CONSTANTS) | set(taxonomy.NEVER_LABELLED_ADDRESSES)
# Open sets: the least number of different values that the lists of one language hold (language list and country lists together).
OPEN_SETS = (
    "diagnosis_or_condition", "mental_health_condition", "allergy_or_intolerance", "cause_of_death", "medication_name", "procedure_or_surgery",
    "therapy_or_care_service", "offence_or_charge", "occupation_or_job_title", "degree_or_qualification", "diagnosis_code", "district_or_county",
    "public_body_name", "medical_facility_name", "school_or_university_name", "bank_or_insurer_name", "association_or_club_name",
    "religious_community_name", "care_or_custody_facility_name", "language_spoken", "country", "nationality_or_citizenship", "medical_device_or_implant",
    "professional_firm_name", "person_alias_nickname", "disability_or_impairment", "genetic_finding", "vaccination_status", "immigration_status",
)
MIN_OPEN_SET = 150
# Label space v2 made these lists smaller: the list of mental_health_condition gave its addictions, self-harm terms and sleep problems to other
# lists and lost its mood words; the list of disability_or_impairment gave its official degrees (the country lists) and its mental-health
# terms; the list of genetic_finding keeps two of its six strata; the list of therapy_or_care_service gave psychotherapy, psychological care
# and addiction services (the fix round of wave 2 took the methods and the settings of a psychotherapy out: 131 values are left in Spanish).
# The lead's decision B9 took the contraceptive devices out of the list of medical_device_or_implant: 146 values are left in Spanish.
# Item S11 of batch 5 put the cue noun of an allergy outside the piece: "alergia al gluten" and "gluten" were two values and are one now (the
# allergen). 145 allergens are left in Italian and in Portuguese, 148 in Spanish: the number of different allergens did not change.
# Item 7 of the final step took the bare aids and the needs of care out of the list of disability_or_impairment (the list of
# medical_device_or_implant holds the aids): 112 values are left in English and 115 in German, from 131 and 135.
SMALLER_OPEN_SETS = {"mental_health_condition": 110, "disability_or_impairment": 112, "genetic_finding": 45, "therapy_or_care_service": 130,
                     "medical_device_or_implant": 145, "allergy_or_intolerance": 145}
# The new lists that are open sets, with the least number of different values of one language.
NEW_OPEN_SETS = {"tobacco_use": 60, "alcohol_use": 60, "drug_use": 60, "substance_use_treatment": 55, "psychotherapy_or_psychiatric_care": 65,
                 "self_harm_or_suicidality": 40, "gene_variant_hgvs": 55, "sti_or_hiv_status": 40, "contraception_or_fertility_treatment": 50}
# Entity types where one 3-character prefix has more than half of the values of a country, with the reason: the head word of real names and
# terms. Over all its countries no type has a prefix above 30 % (measured on the draws of this file).
COMMON_PREFIXES = {
    "legal_capacity_status": "French statuses start with 'sous' (sous tutelle, sous curatelle), Swiss German ones with 'unter'",
    "nationality_or_citizenship": "most persons have the nationality of the country of the document (pooled.HOME_NATIONALITY_SHARE)",
    "school_class_or_year": "the classes are 'Year 1' to 'Year 13' (GB, AU) and 'Grade 1' to 'Grade 12' (CA)",
    "association_or_club_name": "sports clubs are 'Club ...' in Spanish and in Quebec",
    "religious_community_name": "parishes of Mexico are 'Parroquia ...'",
    "care_or_custody_facility_name": "'Casa di riposo', 'Casa circondariale' (IT), 'Centro penitenciario', 'Centro de día' (ES, MX)",
    "professional_firm_name": "Italian firms are 'Studio Legale', 'Studio Notarile', 'Studio Dentistico'",
    "district_or_county": "Austrian districts are 'Bezirk ...'",
    "vaccination_status": "Colombian records name a vaccination 'vacuna contra ...'",
    "school_or_university_name": "schools of Quebec are 'École ...', and a person under 17 has a school and no university",
    "country": "the country in which a person lives is the country of the document",
    # wave 3 (decision S05): the first level of a state can be small, and the ISO code of a country is one code
    "region_or_state": "Great Britain has four nations, Ireland four provinces, Belgium three regions, and Québec is one province",
    pooled.CODE_TYPE: "a country whose forms write no code of a region has one code: the ISO code of the country",
    "benefit_received": "Belgian benefits are 'allocations ...'",
    # label space v2: the head word of the terms of a list
    "drug_use": "Spanish records write 'consumo de ...' and 'consumidor de ...'",
    "addiction_or_dependence": "an addiction is 'dépendance à ...' in French and 'dipendenza da ...' in Italian",
    "self_harm_or_suicidality": "German terms start with 'Suizid'",
    "carrier_or_predisposition_status": "French findings are 'mutation ...'",
    "abortion_or_miscarriage": "Portuguese terms are 'aborto ...'",
    "self_help_group_membership": "a country has few real fellowships (Colombia: two)",
    "religious_membership": "parishes are 'St ...' (GB, IE), 'Paroisse ...' (FR), 'Parroquia ...' (ES, MX, CO)",
    "disability_degree_or_care_level": "Mexican statuses are 'discapacidad ...', Austrian care levels 'Pflegestufe ...' and 'Pflegegeld ...'",
    # wave 3 (M05, S09): the head word of the terms of a list
    "crime_victim_status": "the status starts with the word for a victim (victim of ..., víctima de ..., Opfer ...)",
    "protected_witness_or_informant_status": "the terms start with the word for a witness or for an informant",
    "traffic_offence_or_driving_ban": "the terms of a ban start with the word for the licence or for driving (permis ..., Fahr...)",
    "administrative_sanction_or_proceeding": "an order is 'interdiction de ...' in French and 'inhabilitación ...' in Spanish",
    "security_or_supervision_measure": "a measure is 'medida ...' in Spanish and in Portuguese and 'obbligo di ...' in Italian",
}
MAX_PREFIX_SHARE = 0.5
# entity type -> the ages in years (youngest, oldest) of the persons that the draws of this file give it: a pupil for a school class, a person
# above every age of criminal responsibility for an offence, a person who is old enough for a status of adult life or a degree.
AGES = {"school_class_or_year": (6, 15), "person_former_name": (18, 90)} | dict.fromkeys(pooled.CRIMINAL_LAW_TYPES, (18, 90)) | {
    type_id: (youngest, 90) for type_id, youngest in pooled.MIN_AGES.items()} | {  # a person under 18 has the surname of the birth
    "special_needs_plan_or_accommodation": (4, 24), "abortion_or_miscarriage": (16, 49), "contraception_or_fertility_treatment": (16, 51)}
# The special formats of postal_address_full: a home of such a form has no line of street and number, and military mail has no town.
SPECIAL_HOMES = {"GB/IE house name without a number", "FR lieu-dit", "CO/MX landmark address", "BR rural", "US rural route", "US military mail",
                 "AU rural lot", "DE parcel locker (the Postnummer is CUSTOMER_ID)"}
NO_TOWN = {"CO/MX landmark address", "BR rural"}
# Entity types that some persons cannot have: a street line (a home of a special form), a town and a region (military mail), a district (a home
# in a town without a county and without quarters), a short surname without a title in running text (a person under 16). draws() takes another
# person.
# A reproductive status follows the sex and the age (a pregnancy from 15 to 50), and a home for old people the age (from 65): another person has none.
# A religious community is one of the region of the home: a person of a region without one has none. A plan of a workplace is not of a pupil.
UNFIT_FOR_SOME = {"street_address_line", "city", "person_family_name", "district_or_county", "region_or_state", "pregnancy_or_reproductive_status",
                  "care_or_custody_facility_name", "religious_membership", "special_needs_plan_or_accommodation", "contraception_or_fertility_treatment",
                  "family_history_condition"}


def countries_of(type_id: str) -> tuple[str, ...]:
    return taxonomy.ENTITY[type_id].countries or taxonomy.COUNTRY_KEYS


SERVED = [(type_id, country) for type_id in POOL_TYPES for country in countries_of(type_id) if makers.serves(type_id, country, LANGUAGE_OF[country])]
# ---- label space v2 (build round 5, package pools-health): the entity types that are planted from new lists ----
NEW_LISTED = (
    "tobacco_use", "alcohol_use", "drug_use", "substance_use_treatment", "addiction_or_dependence", "psychotherapy_or_psychiatric_care",
    "self_harm_or_suicidality", "gene_variant_hgvs", "karyotype", "carrier_or_predisposition_status", "kinship_test_result",
    "sick_leave_or_work_incapacity", "disability_degree_or_care_level", "administrative_health_status", "special_needs_plan_or_accommodation",
    "sti_or_hiv_status", "abortion_or_miscarriage", "contraception_or_fertility_treatment", "gender_affirming_care", "care_directive_or_donor_status",
)
NEW_OWN = ("self_help_group_membership", "religious_membership", "family_history_condition")  # a maker of their own
NEW_TYPES = NEW_LISTED + NEW_OWN
ONE_SEX = {"abortion_or_miscarriage": "F"}  # entity type -> the sex of every person who can have a value of it
# ---- build round 5, wave 3 (package pools-places) ----
CODE_TYPE = pooled.CODE_TYPE  # the letter code of a region or a country: under a field label only
LEGAL_LISTED = ("administrative_sanction_or_proceeding", "security_or_supervision_measure", "suspicion_or_watchlist_flag", "traffic_offence_or_driving_ban",
                "crime_victim_status", "protected_witness_or_informant_status")  # M05, S09: the kinds of CRIMINAL_RECORD that are no charge and no conviction
WAVE_3_LISTED = ("supranational_area", *LEGAL_LISTED)  # the new lists with carriers
WAVE_3_TYPES = (CODE_TYPE, *WAVE_3_LISTED)
LAYOUTS_OF = {CODE_TYPE: FIELD_LAYOUTS + CELL_LAYOUTS}  # entity type -> the layouts on which it is made, where these are not all layouts
# The pairs whose draws all give one value, by design: Québec is one first-level region, and a country without codes of its regions has
# the ISO code of the country as its one code.
ONE_VALUE = {("region_or_state", "QC")} | {(CODE_TYPE, country) for country in taxonomy.COUNTRY_KEYS if country not in pooled.REGION_CODE_LABELS}
# The countries whose forms name a unit below the first level as the region of a home: that unit is a district (LOCATION), and the region of the
# person is the first-level region around it (in Québec: the province).
BELOW_FIRST_LEVEL = ("GB", "IE", "FR", "BE", "QC", "ES")
TOWN_FORMS = {pooled.STREET_AND_TOWN, *pooled.UNIT_FORMS}  # the forms of a full address without its postal code (decision D40 P1)


def clear_label_caches() -> None:
    """Forget what the makers remember of the field labels: every cache of makers.common and makers.pooled, and where a pool type is served."""
    cached = [value for module in (common, pooled) for value in vars(module).values()] + list(makers.SERVES.values())
    for function in cached:
        if hasattr(function, "cache_clear"):
            function.cache_clear()


def context_for(rng: random.Random, type_id: str, country: str, layout: str, sex: str) -> makers.Context:
    """A document of a country with a new person, of an age that the entity type fits."""
    pools = POOLS[country]
    youngest, oldest = AGES.get(type_id, (1, 90))
    birth = TODAY - datetime.timedelta(days=rng.randint(youngest * 366, oldest * 365))
    family = rng.choice(pools["surname"])
    if country in ("ES", "MX", "CO") and rng.random() < 0.5:  # two surnames
        family += " " + rng.choice(pools["surname"])
    person = makers.Person(rng.choice(pools["given_female" if sex == "F" else "given_male"]), family, sex, birth, rng.choice(pools["place"]))
    return makers.Context(LANGUAGE_OF[country], country, layout, person, pools, TODAY)


def draws(type_id: str, country: str, seed: int = 0, count: int = DRAWS, layouts: tuple[str, ...] = ()) -> list[tuple[makers.Context, makers.Made]]:
    """Values of one entity type in one country, each for a new person: every layout (of LAYOUTS_OF, else of LAYOUTS) and sex in turn."""
    rng, made, layouts = random.Random(f"{type_id}-{country}-{seed}"), [], layouts or LAYOUTS_OF.get(type_id, LAYOUTS)
    while len(made) < count:
        index = len(made)
        context = context_for(rng, type_id, country, layouts[index % len(layouts)], ONE_SEX.get(type_id, "FM"[index // len(layouts) % 2]))
        try:
            made.append((context, makers.make(type_id, rng, context)))
        except makers.Unfit:
            if type_id not in UNFIT_FOR_SOME:
                raise
    return made


def structured(context: makers.Context) -> bool:
    return context.field or context.cell


def own_formats(type_id: str) -> set[str]:
    """The short names that Made.format may have in place of a description of the taxonomy: of the module, and the strata of the list."""
    pool = wide_pools.POOL.get(type_id)
    strata = {stratum.key.replace("_", " ") for stratum in pool.lang + pool.country} if pool else set()
    return set(pooled.OWN_FORMATS.get(type_id, ())) | strata


# ---- the registry ----

def test_every_pool_type_has_a_maker_that_says_where_it_works():
    # label space v2: 7 types of wave 1 that were annotator types, 16 new ones of wave 2, and the types of wave 3
    assert len(POOL_TYPES) == 79 + len(NEW_TYPES) + len(WAVE_3_TYPES) and set(NEW_TYPES) | set(WAVE_3_TYPES) <= set(POOL_TYPES)
    assert set(WAVE_3_LISTED) <= set(pooled.LISTED_PLACED_TYPES) and CODE_TYPE not in pooled.LISTED_PLACED_TYPES
    assert set(NEW_LISTED) <= set(pooled.LISTED_PLACED_TYPES) and not set(NEW_OWN) & set(pooled.LISTED_PLACED_TYPES)
    assert not [type_id for type_id in POOL_TYPES if type_id not in makers.MAKERS or type_id not in makers.SERVES]
    assert "pooled" in makers.MODULES
    owned_types = pooled.ONCE_TYPES | set(pooled.MIN_AGES) | set(pooled.OWN_FORMATS)
    assert owned_types <= set(POOL_TYPES)


def test_a_pair_is_served_in_the_language_of_the_country_only():
    unserved = {(type_id, country) for type_id in POOL_TYPES for country in countries_of(type_id)} - set(SERVED)
    assert unserved == {("treatment_code", country) for country in taxonomy.COUNTRY_KEYS if country != "DE"}  # the taxonomy has one verified format: the PZN
    rng = random.Random(2)
    for type_id, country in sorted(unserved):
        assert not taxonomy.formats_for(type_id, country, LANGUAGE_OF[country])
        with pytest.raises(ValueError, match="not served"):
            makers.make(type_id, rng, context_for(rng, type_id, country, "form", "F"))
    for type_id in POOL_TYPES:
        for country in countries_of(type_id):
            for language in LANGUAGES:
                served = (type_id, country) in SERVED and language == LANGUAGE_OF[country]
                assert makers.serves(type_id, country, language) == served, (type_id, country, language)
    context = context_for(rng, "city", "US", "prose", "F")
    with pytest.raises(ValueError, match="not served"):
        makers.make("city", rng, makers.Context("fr", "US", "prose", context.person, context.pools, TODAY))
    assert not makers.serves("city", "US", "tlh")  # a language that the project does not have


@pytest.mark.parametrize("type_id,country", SERVED)
def test_300_draws(type_id, country):
    """Every draw of a served pair keeps the rules of makers.make(), of the cue, of the carrier and of Made.format."""
    check_300_draws(type_id, country)


def test_every_list_of_label_space_v2_is_served_in_every_country():
    """The label runs of gate 2 and of gate 3 gave the new lists their field labels: test_300_draws makes each of them in each country with the
    real labels (a type of one sex or of some ages: for the persons who can have it)."""
    assert not [(type_id, country) for type_id in (*NEW_TYPES, *WAVE_3_TYPES) for country in taxonomy.COUNTRY_KEYS if (type_id, country) not in SERVED]


def check_300_draws(type_id: str, country: str) -> None:
    entity_type, language = taxonomy.ENTITY[type_id], LANGUAGE_OF[country]
    offered = {taxonomy.description_of(form) for form in taxonomy.formats_for(type_id, country, language)}
    of_others = {taxonomy.description_of(form) for form in entity_type.formats} - offered
    separator = pooled.FIELD_SEPARATOR.get(language, ": ")
    values, prefixes = set(), Counter()
    for context, made in draws(type_id, country):
        assert made.value not in NEVER_LABELLED, made
        assert "[" not in made.text and "{" not in made.text, made
        assert made.format in offered | own_formats(type_id) and made.format not in of_others, made
        if type_id in CHECKS:
            assert CHECKS[type_id](made.format, made.value) is not False, made
        if entity_type.evidence == "cue":
            assert made.cue, made
        if structured(context):  # under a field label: the value alone, or "label: value"
            assert made.cue and made.text in (made.value, f"{made.cue}{separator}{made.value}"), (context.layout, made)
            assert not made.parts or made.text == made.value, made
        elif made.text != made.value:  # a phrase: the writer copies it, so the cue stands with the value
            assert made.cue and made.cue in made.text and made.value not in made.cue, made
        for part in made.parts:
            assert taxonomy.ENTITY[part.entity_type].label_class == part.label_class and made.text[part.start:part.end].strip(), made
        values.add(made.value)
        prefixes[made.value[:3]] += 1
    assert (len(values) > 1) != ((type_id, country) in ONE_VALUE), values
    prefix, count = prefixes.most_common(1)[0]
    assert count / DRAWS <= MAX_PREFIX_SHARE or type_id in COMMON_PREFIXES, (prefix, count)


@pytest.mark.parametrize("language", LANGUAGES)
def test_same_seed_same_values(language):
    country = taxonomy.LANGUAGE_COUNTRIES[language][0]
    for type_id in POOL_TYPES:
        if (type_id, country) in SERVED:
            first = [made for _, made in draws(type_id, country, seed=3, count=40)]
            assert first == [made for _, made in draws(type_id, country, seed=3, count=40)]
            assert first != [made for _, made in draws(type_id, country, seed=4, count=40)]


def test_treatment_code_is_a_german_pzn():
    for context, made in draws("treatment_code", "DE"):
        assert re.fullmatch(r"\d{8}", made.value) and german_pzn(made.value), made
        assert made.text != made.value and made.format == "DE PZN, 8 digits"
        assert made.cue in pooled.PZN_LABELS  # never the label of another code (OPS)


def test_a_person_outside_the_age_of_an_entity_type_is_unfit():
    rng = random.Random(6)
    context = context_for(rng, "city", "DE", "form", "F")
    adult = makers.Context("de", "DE", "form", makers.Person("Anna", "Keller", "F", datetime.date(1980, 5, 1), context.person.birth_place), context.pools, TODAY)
    child = makers.Context("de", "DE", "form", makers.Person("Mia", "Keller", "F", datetime.date(2018, 5, 1), context.person.birth_place), context.pools, TODAY)
    with pytest.raises(makers.Unfit):
        makers.make("school_class_or_year", rng, adult)
    assert makers.make("school_class_or_year", rng, child).value in ("2. Klasse", "3. Klasse")  # eight years old
    small = makers.Context("de", "DE", "form", makers.Person("Mia", "Keller", "F", datetime.date(2023, 5, 1), context.person.birth_place), context.pools, TODAY)
    for type_id in (*pooled.MIN_AGES, "offence_or_charge"):
        with pytest.raises(makers.Unfit):
            makers.make(type_id, rng, small if pooled.MIN_AGES.get(type_id, 99) <= 8 else child)
        assert makers.make(type_id, rng, adult).value
    assert makers.make("religion_or_belief", rng, child).value  # a school form states the religion of a pupil of eight years
    assert pooled.MIN_AGES["legal_capacity_status"] == pooled.MIN_AGES["benefit_received"] == pooled.MIN_AGES["care_or_custody_facility_name"] == 18


# ---- cue, carrier and format ----

def test_made_format_is_a_format_of_the_document_or_a_short_name():
    """The formats that the first build reported with the name of another country or language."""
    formats = {(type_id, country): {made.format for _, made in draws(type_id, country, count=120)}
               for type_id in ("postal_address_full", "street_address_line", "region_or_state", "school_class_or_year", "benefit_received",
                               "diagnosis_or_condition", "place_of_birth", "district_or_county") for country in ("US", "AU", "BE", "CH_FR", "ES", "AT", "IT", "BR")}
    assert formats["postal_address_full", "AU"] - SPECIAL_HOMES - TOWN_FORMS == {"standard layout"}
    assert formats["postal_address_full", "BE"] == {"standard layout", pooled.STREET_AND_TOWN}  # the forms with the unit first are English
    assert "number last" in formats["street_address_line", "BE"] and "number last (DE, AT, CH, ES, IT, PT, BR, MX, AR, CO)" in formats["street_address_line", "CH_FR"]
    assert formats["region_or_state", "US"] == {"US state"} and formats["region_or_state", "ES"] == {"names", "further names"}
    assert formats["region_or_state", "IT"] == {"names"} and formats["region_or_state", "BR"] == {"names", "further names"}  # a code is no region value
    assert formats["postal_address_full", "US"] - SPECIAL_HOMES - TOWN_FORMS == {"US"} and formats["postal_address_full", "AT"] - TOWN_FORMS == {"standard layout"}
    assert formats["school_class_or_year", "AU"] == {"values"} and formats["benefit_received", "BR"] == {"BR"} and formats["benefit_received", "AT"] == {"values"}
    assert "en" in formats["diagnosis_or_condition", "US"] and "en" not in formats["diagnosis_or_condition", "ES"]
    assert formats["place_of_birth", "IT"] == {"place of birth"} and formats["place_of_birth", "BR"] == {"pt"}
    assert formats["district_or_county", "US"] == {"US", "quarter"} and formats["district_or_county", "AU"] == {"county", "quarter"}
    assert formats["district_or_county", "BR"] == {"BR"} and formats["district_or_county", "IT"] == {"county", "quarter"}


def test_the_cue_of_a_phrase_is_its_words_outside_the_value():
    assert pooled.cue_of("wegen Diebstahls angeklagt", 6, 16) == "wegen"
    assert pooled.cue_of("CDU-Mitglied", 0, 3) == "Mitglied"
    assert pooled.cue_of("langue maternelle : arabe", 20, 25) == "langue maternelle"
    assert pooled.cue_of("(F)", 1, 2) == "" and pooled.cue_of("geb. Schuster", 5, 13) == "geb." and pooled.cue_of("ist verwitwet.", 4, 13) == "ist"
    phrase = pooled._phrase("security answer (first pet): [Domino]", "any")
    assert (phrase.text, phrase.text[phrase.start:phrase.end], phrase.cue) == ("security answer (first pet): Domino", "Domino", "security answer (first pet")
    for language in LANGUAGES:  # every phrase of the lists that a maker can draw has a cue
        country = taxonomy.LANGUAGE_COUNTRIES[language][0]
        for type_id in pooled.LISTED_PLACED_TYPES + ("family_composition", "person_alias_nickname"):
            assert all(phrase.cue for entry in pooled._found(type_id, language, country) for phrase in entry.phrases)


def test_a_cue_word_of_running_text_is_no_export_key():
    rng = random.Random(8)
    for type_id, country in (("wifi_ssid", "US"), ("wifi_ssid", "DE"), ("postal_code_fr", "FR"), ("postal_code_us", "US"), ("postal_code_de", "DE")):
        cues = {made.cue for context, made in draws(type_id, country, layouts=PROSE_LAYOUTS) if made.cue != context.person.birth_place["city"]}
        assert cues and not any(pooled.EXPORT_KEY.fullmatch(cue) for cue in cues), cues
        labels = {made.cue for _, made in draws(type_id, country, layouts=FIELD_LAYOUTS + CELL_LAYOUTS)}
        assert labels <= set(common.field_labels(type_id, LANGUAGE_OF[country], country)), labels
    context = context_for(rng, "postal_code_fr", "FR", "prose", "F")
    assert {pooled._cue_word(rng, "postal_code_fr", context) for _ in range(50)} <= {"code postal", "Code Postal", "code postal de la commune"}
    assert "PLZ" in {pooled._cue_word(rng, "postal_code_de", context_for(rng, "postal_code_de", "DE", "prose", "F")) for _ in range(50)}


def test_a_wifi_name_with_a_name_of_the_person_is_a_split_span():
    formats = Counter()
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):
        for context, made in draws("wifi_ssid", country):
            formats[made.format] += 1
            pieces = [(made.text[part.start:part.end], part.label_class, part.entity_type) for part in makers.pieces("wifi_ssid", made)]
            if made.format == "with a family name":
                assert (context.person.family, "PERSON_NAME", "person_family_name") in pieces and len(pieces) == 2, made
            elif made.format == "phone hotspot":
                assert (context.person.given, "PERSON_NAME", "person_given_name") in pieces and len(pieces) == 2, made
            else:
                assert pieces == [(made.text, "HOSTNAME", "wifi_ssid")] and made.format in ("router default", "DE"), made
            hosts = [piece for piece, label_class, _ in pieces if label_class == "HOSTNAME"]
            assert len(hosts) == 1 and not hosts[0][0].isspace() and not hosts[0][-1].isspace()
            if len(pieces) == 2:  # a sign or a space stands between the name and the rest: each piece has a boundary
                assert "".join(piece for piece, _, _ in pieces) in (made.text, made.text.replace(" ", "", 1)) or made.text.count(" ") > 1, made
                name = next(piece for piece, label_class, _ in pieces if label_class == "PERSON_NAME")
                index = made.text.index(name)
                assert not made.text[index - 1:index].isalnum() and not made.text[index + len(name):index + len(name) + 1].isalnum(), made
    total = sum(formats.values())
    assert 0.05 < formats["with a family name"] / total < 0.2 and 0.1 < formats["phone hotspot"] / total < 0.2 and formats["DE"]


# ---- agreement ----

def test_values_of_one_person_agree():
    """Two makers that are called for one person give values that hold each other, also with another generator."""
    rng = random.Random(9)
    for country in taxonomy.COUNTRY_KEYS:
        postal_type = next(type_id for type_id in pooled.POSTAL_CODE_TYPES if country in taxonomy.ENTITY[type_id].countries)
        for _ in range(40):
            context = context_for(rng, "person_former_name", country, "form", rng.choice("FM"))  # an adult of 18 years or more
            other = random.Random(rng.random())
            full = makers.make("postal_address_full", rng, context)
            address = full.value
            assert makers.make("postal_address_full", other, context).value == address
            if full.format in SPECIAL_HOMES | TOWN_FORMS:  # tests/test_makers_common.py checks the homes of a special form; a form without a postal code: below
                continue
            assert address.startswith(makers.make("street_address_line", rng, context).value + ", ")
            assert makers.make("city", other, context).value in address
            code = makers.make(postal_type, other, context)
            if code.format not in ("ZIP+4", "with country prefix", "without hyphen") and country != "CO":  # Colombian addresses hold no postal code
                assert code.value in address, (address, code)
            for type_id in ("person_former_name", "person_alias_nickname", "marital_status", "nationality_or_citizenship", "gender_or_sex"):
                found = defaultdict(set)
                for made in (makers.make(type_id, other, context) for _ in range(12)):
                    found[made.format == "mother's maiden name"].add(made.value)  # the maiden name of the mother is another name than the birth name
                assert all(len(values) == 1 for values in found.values()) and len(set.union(*found.values())) == len(found), (type_id, found)
    for _ in range(200):
        context = context_for(rng, "person_middle_name", "US", "prose", "M")
        middle = makers.make("person_middle_name", rng, context).value
        name = makers.make("person_full_name", rng, context)
        assert middle != context.person.given and middle in context.pools["given_male"]
        assert name.format != "with middle initial (en)" or name.value == f"{context.person.given} {middle[0]}. {context.person.family}"
    street = [context_for(rng, "street_address_line", "ES", "prose", "F") for _ in range(300)]
    kinds = Counter(makers.make("street_address_line", rng, context).format for context in street)
    assert kinds["street name alone in prose"] and kinds["intersection"] and kinds["without number"]


def test_the_address_follows_the_order_of_the_country():
    rng = random.Random(10)
    shapes = {  # a home with street and number: the number, the unit when the address shows it, the town line
        "US": r"\d+[AB]? .+, .+, [A-Z]{2} \d{5}", "GB": r"\d+[AB]? .+,? [A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}", "FR": r"\d+(?:[AB]| bis| ter)?,? .+, \d{5} .+",
        "BE": r"\D+ \d+(?:[AB]| bis)?(?: bte \d+)?, \d{4} .+", "CH_FR": r"\D+ \d+[AB]?, \d{4} .+", "DE": r"\D+ \d+[abc]?(?:, \d\. (?:OG|Stock))?, \d{5} .+",
        "AT": r"\D+ \d+[ab]?(?:/\d/\d+|/Top \d+|, (?:Stiege \d, )?(?:Top|Tür) \d+)?, \d{4} .+", "IT": r"\D+,? \d+.*, \d{5} .+",
        "PT": r".+ \d+.*, \d{4}-\d{3} .+", "BR": r".+, \d+.*, .+, \d{5}-\d{3}", "MX": r".+ (?:\d+[AB]?|s/n), Col\. .+, C\.P\. \d{5} .+",
        "CO": r".+ # \d+-\d+(?:, (?:Torre \d )?Apto \d+)?, .+", "ES": r".+?,? (?:\d+(?:[AB]| bis)?(?:, .+)?|s/n), \d{5} .+",
    }
    for country, shape in shapes.items():
        for _ in range(150):
            made = makers.make("postal_address_full", rng, context_for(rng, "postal_address_full", country, "letter", "F"))
            assert re.fullmatch(shape, made.value) or made.format in SPECIAL_HOMES | TOWN_FORMS, (country, made.value)


# ---- sex agreement ----

def listed_sexes(type_id: str, context: makers.Context) -> tuple[dict, dict]:
    """(phrase text, value) -> pairs (sex of the entry, sex of the phrase); value -> sexes of its entries."""
    phrases, entries = defaultdict(set), defaultdict(set)
    for entry in pooled._entries(type_id, context.lang, context.country):
        entries[entry.value].add(entry.sex)
        for phrase in entry.phrases:
            phrases[phrase.text, phrase.text[phrase.start:phrase.end]].add((entry.sex, phrase.sex))
    return phrases, entries


@pytest.mark.parametrize("language", LANGUAGES)
def test_listed_values_agree_with_the_sex_of_the_person(language):
    gendered = 0
    for type_id in pooled.LISTED_PLACED_TYPES + ("family_composition", "person_alias_nickname"):
        for country in taxonomy.LANGUAGE_COUNTRIES[language]:
            if (type_id, country) not in SERVED:
                continue
            for context, made in draws(type_id, country, count=120):
                phrases, entries = listed_sexes(type_id, context)
                fits = {"any", context.person.sex}
                if type_id == "family_composition" and made.value.isdigit():  # a number of dependent children
                    continue
                if structured(context):
                    assert entries[made.value] & fits, (context.person.sex, made)
                else:  # a phrase of the list: its span may be an inflected form of the value
                    assert any(entry_sex in fits and phrase_sex in fits for entry_sex, phrase_sex in phrases[made.text, made.value]), (context.person.sex, made)
                    gendered += all("any" not in pair for pair in phrases[made.text, made.value])
    assert gendered > 0 or language in ("en", "de")  # the test saw phrases that fit one sex only


@pytest.mark.parametrize("language", LANGUAGES)
def test_most_gender_values_state_the_sex_of_the_person(language):
    """A draw over all entries gave 50% to 72% of the persons "non-binary", "X" or "other" (measured, 400 to 2,000 values per language)."""
    other = total = 0
    for country in taxonomy.LANGUAGE_COUNTRIES[language]:
        for context, made in draws("gender_or_sex", country, count=600):
            if structured(context):
                _, entries = listed_sexes("gender_or_sex", context)
                total += 1
                other += context.person.sex not in entries[made.value]
    assert 0.5 * pooled.OTHER_GENDER_SHARE < other / total < 1.5 * pooled.OTHER_GENDER_SHARE, (other, total)


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_grammar_of_a_phrase_agrees_with_the_sex_of_the_person(language):
    """Over 1,000 draws per entity type: no phrase whose head word or pronoun shows the other sex (wide_pools.agreement)."""
    shown = 0
    for type_id in pooled.LISTED_PLACED_TYPES + ("family_composition",):
        countries = [country for country in taxonomy.LANGUAGE_COUNTRIES[language] if (type_id, country) in SERVED]
        for country in countries:
            for context, made in draws(type_id, country, seed=5, count=1000 // len(countries), layouts=("prose", "letter", "chat")):
                sex = wide_pools.agreement(f"{made.text[:made.start]}[{made.value}]{made.text[made.end:]}", language)
                assert sex is None or sex[0] == context.person.sex or sex[1] is None and language != "en", (context.person.sex, made)
                shown += sex is not None
    assert shown > 0


def test_agreement_gives_the_sex_and_the_feminine_twin():
    assert wide_pools.agreement("domicilié au [Guatemala]", "fr") == ("M", "domiciliée au [Guatemala]")
    assert wide_pools.agreement("est installé en [Algérie]", "fr") == ("M", "est installée en [Algérie]")
    assert wide_pools.agreement("è stato ricoverato per [asma]", "it") == ("M", "è stata ricoverata per [asma]")
    assert wide_pools.agreement("Träger eines [Herzschrittmachers]", "de") == ("M", "Trägerin eines [Herzschrittmachers]")
    assert wide_pools.agreement("cittadino [francese]", "it") == ("M", "cittadina [francese]")
    assert wide_pools.agreement("patient [paraplégique] suivi en rééducation", "fr") == ("M", None)  # a second agreeing word: no twin
    assert wide_pools.agreement("his mum calls him [Nicky]", "en") == ("M", None) and wide_pools.agreement("she takes [Premarin] daily", "en") == ("F", None)
    for text, language in (("nommé ou nommée [commissaire de police]", "fr"), ("suivi de [grossesse]", "fr"), ("genre déclaré : [non binaire]", "fr"),
                           ("a suivi une [chimiothérapie]", "fr"), ("foi registado [esquema vacinal incompleto]", "pt"), ("takes [metformin]", "en"),
                           ("con [stent] implantado", "es"), ("Mitglied der [SPD]", "de")):
        assert wide_pools.agreement(text, language) is None, text
    fixed, entry = wide_pools.Counter(), {"value": "Guatemala", "sex": "any", "carriers": [{"text": "domicilié au [Guatemala]", "sex": "any"}, {"text": "vit au [Guatemala]", "sex": "any"}]}
    assert wide_pools.with_agreement(entry, "fr", False, fixed) == [
        {"text": "domicilié au [Guatemala]", "sex": "M"}, {"text": "domiciliée au [Guatemala]", "sex": "F"}, {"text": "vit au [Guatemala]", "sex": "any"}]
    assert fixed == {"sex_set": 1, "twin_added": 1}
    assert wide_pools.with_agreement({**entry, "sex": "M"}, "fr", False, wide_pools.Counter())[0]["sex"] == "M"  # an entry for men: no twin
    assert [carrier["text"] for carrier in wide_pools.with_agreement({**entry, "sex": "F"}, "fr", False, wide_pools.Counter())] == [
        "domiciliée au [Guatemala]", "vit au [Guatemala]"]  # an entry for women: the feminine form only


def test_hand_written_carriers_agree_with_the_sex_of_the_person():
    rng = random.Random(5)
    marks = {"FR": ("née à", "né à"), "ES": ("nacida en", "nacido en"), "IT": ("nata a", "nato a")}
    for country, (female, male) in marks.items():
        for sex, mark in (("F", female), ("M", male)):
            for _ in range(50):
                made = makers.make("place_of_birth", rng, context_for(rng, "place_of_birth", country, "letter", sex))
                assert made.text.startswith(mark + " ") and made.cue == mark or made.text.startswith(made.cue + " : "), made  # "né à Le Havre" is wrong
    titles = Counter()
    for sex, fitting in (("F", ("Frau",)), ("M", ("Herr", "Herrn"))):
        for _ in range(300):
            made = makers.make("person_family_name", rng, context_for(rng, "occupation_or_job_title", "DE", "letter", sex))  # a person of 16 or more
            assert made.text == made.value or made.cue in fitting and (made.format == "surname after a title" or len(made.value) < 5), made
            titles[made.format] += 1
    assert titles["surname after a title"] > 100 and titles["surname alone"] > 100 and titles["upper case"] > 30  # a long surname stands after a title too
    for _ in range(100):
        context = context_for(rng, "person_middle_name", "US", "form", "F")
        made = makers.make("person_middle_name", rng, context)
        assert made.value.rstrip(".") != context.person.given
        assert (made.format == "middle initial in a form field") == bool(re.fullmatch(r"[A-Z]\.", made.value)) == bool(pooled.INITIAL_LABEL.search(made.cue)), made


# ---- regional spelling and labels ----

def test_a_language_list_is_spelled_as_the_country_spells():
    for country, foreign in pooled.FOREIGN_SPELLING.items():
        language = LANGUAGE_OF[country]
        for type_id in pooled.LISTED_PLACED_TYPES:
            if (type_id, country) not in SERVED:
                continue
            for entry in pooled._entries(type_id, language, country):
                texts = [entry.value, *(phrase.text for phrase in entry.phrases)]
                assert entry.local or not any(foreign.search(text) for text in texts), (country, type_id, entry.value)
                if entry.labels and entry.labels not in pooled.COUNTRY_LABELS:
                    assert not any(foreign.search(label) or foreign.search(label.lower()) for label in pooled._labels(entry.labels, language, country))
    assert set(pooled.FOREIGN_SPELLING) == set(taxonomy.COUNTRY_KEYS) - {"CA", "FR", "IT"}  # Canada writes both English forms; France and Italy are the reference
    # "do doente" names the patient in Portugal only ("N.º da conta do doente"); a person who is ill is "doente" in both countries
    brazil = pooled.FOREIGN_SPELLING["BR"]
    assert brazil.search("N.º da conta do doente") and brazil.search("processo da doente") and not brazil.search("está doente") and not brazil.search("Conta do paciente n.º")
    assert not any("ß" in entry.value or any("ß" in phrase.text for phrase in entry.phrases)
                   for type_id in pooled.LISTED_PLACED_TYPES for entry in pooled._found(type_id, "de", "CH_DE"))
    assert any("ß" in entry.value for entry in pooled._entries("occupation_or_job_title", "de", "DE"))
    assert pooled.BRITISH_SPELLING.search("paediatric cardiology") and not pooled.BRITISH_SPELLING.search("pediatric cardiology")
    assert pooled.BRITISH_SPELLING.search("gonorrhoea") and pooled.BRITISH_SPELLING.search("is unionised") and pooled.BRITISH_SPELLING.search("passed A-levels")
    assert pooled.AMERICAN_SPELLING.search("fully immunized") and pooled.AMERICAN_SPELLING.search("gonorrhea") and not pooled.AMERICAN_SPELLING.search("colorectal cancer")
    assert pooled.BRAZILIAN_SPELLING.search("gênero") and not pooled.BRAZILIAN_SPELLING.search("estômago") and not pooled.BRAZILIAN_SPELLING.search("género")
    assert pooled.BRAZILIAN_SPELLING.search("Apelido") and not pooled.BRAZILIAN_SPELLING.search("apelidada de Bia")  # "apelido" is the surname in Portugal
    assert pooled.EUROPEAN_PORTUGUESE_SPELLING.search("oxigénio") and not pooled.EUROPEAN_PORTUGUESE_SPELLING.search("oxigênio")
    assert pooled.SPAIN_SPELLING.search("sufrió un ictus") and not pooled.SPAIN_SPELLING.search("primer coche") and not pooled.SPAIN_SPELLING.search("paro cardiaco")
    assert pooled.SPAIN_SPELLING_AND_COCHE.search("primer coche") and pooled.FRANCE_SPELLING.search("a décroché son bac") and not pooled.FRANCE_SPELLING.search("bactérie")
    assert pooled.GERMANY_SPELLING_FOR_AUSTRIA.search("hat das Abitur bestanden") and pooled.AUSTRIAN_SWISS_SPELLING.search("hat die Matura bestanden")
    values = {country: {entry.value for entry in pooled._entries("diagnosis_or_condition", LANGUAGE_OF[country], country)} for country in taxonomy.COUNTRY_KEYS}
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():  # the filter drops a small share
        assert min(len(values[country]) for country in countries) > 0.9 * max(len(values[country]) for country in countries), language
    assert "Apelido" in pooled._labels("person_alias_nickname", "pt", "BR") and "Apelido" not in pooled._labels("person_alias_nickname", "pt", "PT")
    assert "Offence" not in pooled._labels("offence_or_charge", "en", "US") and "Offense" not in pooled._labels("offence_or_charge", "en", "GB")


def test_a_payslip_term_stands_in_phrases_only():
    terms = {entry.value for entry in pooled._entries("trade_union_membership", "en", "GB") if not entry.labels}
    assert terms
    in_fields = {made.value for _, made in draws("trade_union_membership", "GB", count=600, layouts=FIELD_LAYOUTS + CELL_LAYOUTS)}
    in_phrases = {made.value for _, made in draws("trade_union_membership", "GB", count=600, layouts=PROSE_LAYOUTS)}
    assert not terms & in_fields and terms & in_phrases
    assert pooled._carries("Union deduction", "union dues") and not pooled._carries("Union dues", "union dues") and pooled._carries("Civil status", "S")


def test_a_value_stands_under_the_label_of_its_level_format_or_stratum():
    regions = {"US": {"State"}, "GB": {"Nation", "Region"}, "FR": {"Région"}, "CH_DE": {"Kanton"}, "IT": {"Regione"}, "BR": {"Estado", "Região"},
               "CO": {"Departamento"}, "ES": {"Comunidad autónoma", "Comunidad o ciudad autónoma"}, "QC": {"Province"}}
    for country, labels in regions.items():  # the label of the first level: never the label of a unit below it (County, Département, Provincia)
        assert {made.cue for _, made in draws("region_or_state", country, layouts=("form", "table"))} == labels, country
    for _, made in draws(CODE_TYPE, "IT", layouts=("table",)):  # no code of a province: "Provincia" is the label of its name only (class LOCATION)
        assert made.format == pooled.ISO_CODE and made.value == "ITA" and not made.cue.startswith("Prov"), made
    cities = {made.value: made.cue for _, made in draws("region_or_state", "ES", count=900, layouts=("form",)) if made.value in ("Ceuta", "Melilla")}
    assert cities and set(cities.values()) <= {"Ciudad autónoma", "Comunidad o ciudad autónoma"}, cities  # an autonomous city is no community
    for country, labels in pooled.SCHOOL_LABELS.items():
        assert {made.cue for _, made in draws("school_class_or_year", country, count=60, layouts=("form", "csv"))} <= set(labels), country
    assert set(pooled.SCHOOL_LABELS) == set(pooled.REGION_LABELS) == set(taxonomy.COUNTRY_KEYS)
    clearance = re.compile(r"clear|vetting", re.IGNORECASE)
    for country in ("US", "GB"):  # a clearance under a clearance label, a military status under a military label
        for _, made in draws("security_clearance_or_military_status", country, layouts=("form", "json")):
            entry = next(entry for entry in pooled._entries("security_clearance_or_military_status", "en", country) if entry.value == made.value)
            assert (entry.stratum == "clearance") == bool(clearance.search(made.cue)), made
    for _, made in draws("family_composition", "US", layouts=("form",)):
        assert made.value.isdigit() == (made.cue in pooled.DEPENDANTS_LABELS["en"]), made
    for _, made in draws("person_former_name", "FR", layouts=("form", "prose")):
        assert (made.format == "mother's maiden name") == (made.cue == pooled.MOTHER_MAIDEN_NAME["fr"]), made
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):  # a union under a union label, a party under a party label
        unions = {entry.value for entry in pooled._entries("trade_union_membership", LANGUAGE_OF[country], country)}
        parties = {entry.value for entry in pooled._entries("political_party_membership", LANGUAGE_OF[country], country)}
        for _, made in draws("union_or_party_name", country, layouts=("form", "csv")):
            assert not (made.value in unions - parties and pooled.KIND_WORDS["party"].search(made.cue) and not pooled.KIND_WORDS["union"].search(made.cue)), made
            assert not (made.value in parties - unions and pooled.KIND_WORDS["union"].search(made.cue) and not pooled.KIND_WORDS["party"].search(made.cue)), made
    for country, levels in pooled.DISTRICT_LABELS.items():  # a county under a label of counties, a quarter under a label of quarters
        assert not set(levels.get(pooled.COUNTY, ())) & set(levels[pooled.QUARTER]) and not set(levels.get(pooled.REGION_LEVEL, ())) & set(levels[pooled.QUARTER]), country
        for context, made in draws("district_or_county", country, count=90, layouts=("form", "csv")):
            home = common.home(context)
            names = {pooled.REGION_LEVEL: home.area.region, pooled.COUNTY: home.area.county, pooled.QUARTER: home.quarter}
            fitting = [level for level, labels in levels.items() if made.cue in labels and names[level] and (
                names[level] == made.value or names[level].endswith((" " + made.value, "'" + made.value))
                or made.value == pooled._under_head_word(names[level], labels))]
            assert fitting and made.format in (*fitting, country), (country, made)
    assert set(pooled.DISTRICT_LABELS) == set(taxonomy.COUNTRY_KEYS)


# (entity type, country, a word of the field label) -> what the name under such a label must hold. The six pairs that a reader of the sheets
# found: "Nursing home: Thunder Bay Jail", "Apotheke: Physio Zentrum Limmat", "Farmacia: Notaria Sanchez y del Amo", "Bufete: Molina Ingenieria
# y Arquitectura", "Tribunal: Superintendencia de Sociedades", "Bank: Goldcrest Dental Benefits Plan".
LABEL_NEEDS = [
    ("care_or_custody_facility_name", "CA", "Nursing home", r"Nursing|Care|Senior|Retire|Residence|Elder|Assisted"),
    ("care_or_custody_facility_name", "US", "prison", r"Prison|Penitentiary|Correction|Jail|Detention"),
    ("professional_firm_name", "CH_DE", "Apotheke", r"Apotheke|Pharma|Drogerie"),
    ("professional_firm_name", "ES", "Farmacia", r"Farmacia"),
    ("professional_firm_name", "CO", "Bufete", r"Bufete|Abogad|Jur[ií]dic|Legal|Asociados|Derecho"),
    ("public_body_name", "CO", "Tribunal", r"Tribunal|Corte|Juzgado|Judicial"),
    ("bank_or_insurer_name", "US", "Bank", r"Bank|Credit Union|Savings|Trust|Loan|Financial"),
    ("bank_or_insurer_name", "FR", "Banque", r"Banque|Crédit|Caisse"),
    ("bank_or_insurer_name", "CH_DE", "Kreditinstitut", r"bank|kredit|sparkasse|raiffeisen|kasse"),  # dry run of round 3: "Kreditinstitut: Pensionskasse Murtental"
    ("religious_community_name", "GB", "Mosque", r"Mosque|Masjid|Islam|Muslim"),
    ("school_or_university_name", "US", "University", r"University|Institute of Technology|Tech|Rutgers|College"),
]


@pytest.mark.parametrize("type_id, country, word, needed", LABEL_NEEDS)
def test_a_label_that_names_a_kind_of_organisation_carries_a_name_of_that_kind(type_id, country, word, needed):
    under = [made.value for _, made in draws(type_id, country, count=600, layouts=("form", "table")) if word.casefold() in made.cue.casefold()]
    assert len(under) >= 5, (type_id, country, word, len(under))
    assert not [name for name in under if not re.search(needed, name, re.IGNORECASE)]


@pytest.mark.parametrize("country", ["CH_DE", "FR", "GB", "IT"])
def test_a_document_about_a_vehicle_names_no_insurer_of_persons(country):
    """Dry run and sheet reading of round 3: a pension fund as the insurer of driver A, a health plan on a car accident statement."""
    rng, names = random.Random(71), []
    for index in range(120):
        context = dataclasses.replace(context_for(rng, "bank_or_insurer_name", country, ("form", "letter")[index % 2], "FM"[index % 2]),
                                      document_type="insurance_accident_statement")
        names.append(makers.make("bank_or_insurer_name", rng, context).value)
    assert not [name for name in names if pooled._kinds("bank_or_insurer_name", name) & pooled.PERSON_INSURERS]
    assert len(set(names)) >= 5
    other = dataclasses.replace(context_for(rng, "bank_or_insurer_name", country, "letter", "F"), document_type="health_referral_letter")
    assert any(pooled._kinds("bank_or_insurer_name", makers.make("bank_or_insurer_name", rng, other).value) & pooled.PERSON_INSURERS for _ in range(150))


def test_every_kind_table_names_the_strata_of_its_list_and_most_names_keep_a_label():
    assert set(pooled.ORGANISATION_KINDS) == set(pooled.STRATUM_KINDS) == {*pooled.LISTED_NAME_TYPES, "professional_firm_name"}
    names = without = 0
    for type_id, strata in pooled.STRATUM_KINDS.items():
        assert all(kinds <= set(pooled.ORGANISATION_KINDS[type_id]) for kinds in strata.values()), type_id
        for country in taxonomy.COUNTRY_KEYS:
            entries = pooled._entries(type_id, LANGUAGE_OF[country], country)
            assert {entry.stratum for entry in entries} <= set(strata), (type_id, country)
            names += len(entries)
            without += sum(1 for entry in entries if not pooled._name_labels(type_id, LANGUAGE_OF[country], country, entry.value, entry.stratum))
    assert without / names < 0.04, (without, names)  # a name without a label stands in running text only


def test_every_label_id_of_an_entry_has_labels():
    """An entry names the key of its field labels: the language file holds that key, and nearly every entry has a label that can carry it."""
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        keys = set(json.loads(pooled.scope_file(language).read_text())["lists"][wide_pools.FIELD_LABELS]["labels"])
        assert keys == set(wide_pools.label_subjects(language))
        for country in countries:
            entries = [(pool.type_id, entry) for pool in wide_pools.POOLS if pool.kind == "placed" and country in countries_of(pool.type_id)
                       for entry in pooled._found(pool.type_id, language, country)]
            assert {entry.labels for _, entry in entries} - {""} <= keys
            assert all(entry.labels or entry.phrases for _, entry in entries)
            unlabelled = [(type_id, entry.value) for type_id, entry in entries if entry.labels and not pooled._entry_labels(entry, language, country)]
            of_a_kind = [pair for pair in unlabelled if pair[0] in pooled.ENTRY_KINDS]  # every label of the stratum names another kind ("Imagerie" over a coloscopie)
            assert len(unlabelled) - len(of_a_kind) <= 3, (country, unlabelled)  # a value that every label of its list holds ("militaire" under "Situation militaire")
            assert len(of_a_kind) <= 0.08 * sum(type_id in pooled.ENTRY_KINDS for type_id, _ in entries), (country, of_a_kind)


# ---- values of the country pools ----

@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_postal_codes_are_codes_of_the_place_pool(country):
    type_id = next(type_id for type_id in pooled.POSTAL_CODE_TYPES if country in taxonomy.ENTITY[type_id].countries)
    codes = {place["postcode"] for place in POOLS[country]["place"]}
    # codes that the pool does not hold: the ZIP codes of military mail, the routing keys of Dublin (the pool has one Dublin entry)
    other_codes = {"US": r"(09[0-8]|96[2-6]|340)\d\d(-\d{4})?", "IE": r"D(0[1-9]|1[0-8]|2[024]|6W) [0-9AC-FHKNPRTV-Y]{4}"}.get(country, "(?!)")
    for context, made in draws(type_id, country):
        assert re.fullmatch(pooled.POSTCODE_SHAPE[country], made.value) or made.format in ("ZIP+4", "with country prefix", "without hyphen", "CPA, letter + 4 digits + 3 letters"), made
        core = re.sub(r"^(B|CH|D|A)-", "", made.value) if made.format == "with country prefix" else made.value
        assert any(core.replace("-", "").startswith(code.replace("-", "")[:3 if country == "IE" else None]) for code in codes) or re.fullmatch(other_codes, core), made
        placed = taxonomy.ENTITY[type_id].match == "placed_occurrence" or len(made.value) < taxonomy.MIN_FREE_MATCH_LENGTH
        assert (made.text != made.value) == placed, made  # a digit code of a placed type never stands alone


def test_names_come_from_the_person():
    rng = random.Random(9)
    context = context_for(rng, "person_full_name", "ES", "prose", "F")
    assert makers.make("person_full_name", rng, context).value == f"{context.person.given} {context.person.family}"
    assert makers.make("person_given_name", rng, context).value == context.person.given
    assert makers.make("person_family_name", rng, context).value.casefold() == context.person.family.casefold()
    assert makers.make("place_of_birth", rng, context).value == context.person.birth_place["city"]
    assert makers.make("person_former_name", rng, context).value != context.person.family


def test_short_free_values_get_a_carrier():
    for type_id, country in (("person_given_name", "US"), ("person_family_name", "AU"), ("city", "AT"), ("union_or_party_name", "FR")):
        short = 0
        for _, made in draws(type_id, country, count=900):
            assert made.text != made.value or len(made.value) >= taxonomy.MIN_FREE_MATCH_LENGTH, made
            short += len(made.value) < taxonomy.MIN_FREE_MATCH_LENGTH
        assert short, type_id
    for _, made in draws("person_alias_nickname", "ES", layouts=PROSE_LAYOUTS):  # a nickname shows only by its cue: always in a phrase
        assert made.text != made.value and made.cue, made


# ---- the lists ----

def scopes() -> list[str]:
    return LANGUAGES + list(taxonomy.COUNTRY_KEYS)


@pytest.mark.parametrize(("lang", "country", "type_id", "label"), [
    ("de", "DE", "person_given_name", "Taufname"), ("it", "IT", "person_given_name", "Primo nome"), ("it", "IT", "person_given_name", "Nome di battesimo"),
    ("es", "AR", "person_family_name", "Primer apellido"), ("pt", "BR", "person_full_name", "Nome e apelido"), ("pt", "BR", "person_given_name", "Nome próprio"),
    ("it", "IT", "gender_or_sex", "Sex"), ("de", "DE", "date_of_birth_written", "Datum der Geburt"),
])
def test_name_labels_that_the_sheet_reading_found_odd_are_gone(lang, country, type_id, label):
    """Sheet reading of round 3 (60 sheets): 'Taufname' on the IT form of a company, 'Nome e apelido' (European Portuguese) on Brazilian forms,
    'Primo nome' on an Italian hospital bill, 'Primer apellido' over a value with both surnames."""
    assert label not in common.field_labels(type_id, lang, country)
    assert "Nome próprio" in common.field_labels("person_given_name", "pt", "PT")  # the label of Portugal stays in Portugal


@pytest.mark.parametrize("scope", scopes())
def test_lists_are_complete_and_well_formed(scope):
    lists = json.loads(pooled.scope_file(scope).read_text())["lists"]
    wanted = {pool.type_id for pool in wide_pools.POOLS if wide_pools.strata_of(pool, scope)}
    wanted |= {wide_pools.FIELD_LABELS} if scope in LANGUAGES else {common.PLACE_LINKS, common.TRADE_FIRMS}
    assert set(lists) == wanted | ({common.ADDRESS_PARTS} if scope in wide_pools.PART_STRATA else set())
    language = wide_pools.language_of(scope)
    for list_id, record in lists.items():
        if list_id in (common.PLACE_LINKS, common.ADDRESS_PARTS, common.TRADE_FIRMS):  # tests/test_makers_common.py checks the place links, the address parts and the firms
            continue
        assert record["model"] in ("claude-haiku-5-5", "claude-sonnet-5-5") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", record["date"]), list_id
        assert record["prompts"] and all(prompt["prompt"] for prompt in record["prompts"]) and record["counts"], list_id
        if list_id == wide_pools.FIELD_LABELS:
            assert all(len(labels) >= wide_pools.MIN_LABELS for labels in record["labels"].values())
            assert wide_pools.recheck_labels(record, scope)["labels"] == record["labels"]  # no label of REVIEWED_OUT_LABELS
            continue
        entries, names, pool = record["entries"], wide_pools.POOL[list_id].names, wide_pools.POOL[list_id]
        assert record["counts"]["entries"] == len(entries), list_id
        assert {asked["stratum"] for asked in record["prompts"]} == {stratum.key for stratum in wide_pools.strata_of(pool, scope)}, list_id
        keys = [(entry["value"].casefold(), entry.get("sex")) for entry in entries]
        assert len(keys) == len(set(keys)), list_id
        descriptions = {taxonomy.description_of(form) for form in taxonomy.verified_formats(list_id)}
        for entry in entries:
            assert entry["value"] == entry["value"].strip() and not wide_pools.value_fault(wide_pools.SLOT.sub("x", entry["value"]), language, names), (list_id, entry)
            assert entry["format"] in descriptions | {""}, (list_id, entry)
            for carrier in entry.get("carriers", ()):
                assert not wide_pools.carrier_fault(carrier["text"], carrier["sex"], entry, language, names), (list_id, entry)
                phrase = pooled._phrase(carrier["text"], carrier["sex"])
                assert phrase.text.count(phrase.text[phrase.start:phrase.end]) == 1 and phrase.text != phrase.text[phrase.start:phrase.end], (list_id, entry)
        # the checks and the corrections of today change nothing: no value of REVIEWED_OUT, every carrier has the sex that its grammar shows
        assert wide_pools.recheck(record, pool, scope)["entries"] == entries, list_id


# An answer that states nothing ("religion: not stated") is no fact of a person: rule 2 of the sensitive classes gives it no label.
EMPTY_ANSWER = re.compile(r"not stated|non déclar|non dichiarat|no declarad|não declarad|keine angabe|unknown|prefer not", re.IGNORECASE)
BARE_NONE = re.compile(r"none|aucune?|ningun[oa]|keine?|nessun[oa]|nenhum[a]?", re.IGNORECASE)  # "Religion: None" (review of wave 2: 5 such entries)


@pytest.mark.parametrize("scope", scopes())
def test_no_value_of_a_sensitive_list_is_an_empty_answer(scope):
    """Hand check of pilot 4: "Confession : non déclarée" had the label RELIGION (3 such entries in the six language files)."""
    lists = json.loads(pooled.scope_file(scope).read_text())["lists"]
    sensitive = [list_id for list_id in lists if list_id in wide_pools.POOL and taxonomy.CLASS[taxonomy.ENTITY[list_id].label_class].tier == "sensitive"]
    assert sensitive
    empty = [(list_id, entry["value"]) for list_id in sensitive for entry in lists[list_id]["entries"]
             if EMPTY_ANSWER.search(entry["value"]) or BARE_NONE.fullmatch(entry["value"])]
    assert not empty


@pytest.mark.parametrize("language", LANGUAGES)
def test_open_sets_are_large(language):
    sizes = {}
    for type_id in (*OPEN_SETS, *NEW_OPEN_SETS):
        values = set()
        for scope in [language, *taxonomy.LANGUAGE_COUNTRIES[language]]:
            record = json.loads(pooled.scope_file(scope).read_text())["lists"].get(type_id)
            values |= {entry["value"].casefold() for entry in record["entries"]} if record else set()
        sizes[type_id] = len(values)
    assert not {type_id: size for type_id, size in sizes.items() if size < (SMALLER_OPEN_SETS | NEW_OPEN_SETS).get(type_id, MIN_OPEN_SET)}


def test_checks_reject_bad_answers():
    entry = {"value": "asthme", "sex": "any"}
    assert wide_pools.carrier_fault("souffre d'[asthme]", "any", entry, "fr") == ""
    assert wide_pools.carrier_fault("souffre d'asthme", "any", entry, "fr") == "brackets"
    assert wide_pools.carrier_fault("[asthme]", "any", entry, "fr") == "no_cue"
    assert wide_pools.carrier_fault("souffre [d'asthme]", "any", entry, "fr") == "span_boundary"
    assert wide_pools.carrier_fault("asthme : souffre d'[asthme]", "any", entry, "fr") == "value_twice"
    assert wide_pools.carrier_fault("souffre d'[eczéma]", "any", entry, "fr") == "span_is_not_the_value"
    assert wide_pools.carrier_fault("à 45 ans, souffre d'[asthme]", "any", entry, "fr") == "other_data"
    assert wide_pools.carrier_fault("est [divorcé]", "M", {"value": "divorcée", "sex": "F"}, "fr") == "sex_mismatch"
    assert wide_pools.carrier_fault("wegen [Diebstahls] angeklagt", "any", {"value": "Diebstahl", "sex": "any"}, "de") == ""
    assert wide_pools.carrier_fault("frequenta la [quarta elementare] con la maestra Rossi", "any", {"value": "quarta elementare", "sex": "any"}, "it") == "person_name"
    assert wide_pools.carrier_fault("chiamata [Ritina] dai nipoti", "F", {"value": "Tina", "sex": "F"}, "it", names=True) == "span_is_not_the_value"
    assert wide_pools.carrier_fault("alias [le Belge]", "any", {"value": "Le Belge", "sex": "any"}, "fr", names=True) == ""
    assert wide_pools.value_fault("une dépression", "fr") == "article" and wide_pools.value_fault("Die Linke", "de") == ""
    assert wide_pools.value_fault("le Belge", "fr") == "article" and wide_pools.value_fault("le Belge", "fr", names=True) == ""
    assert wide_pools._invented_finance("Crédit Agricole du Jura", "") == "real_brand" and wide_pools._invented_finance("Sparkasse Lindental", "") == ""
    assert wide_pools._icd10("E11.9", "") == "" and wide_pools._icd10("E119", "") == "shape"
    assert wide_pools._genetic("TTR p.Val50Met", "hgvs_further") == "" and wide_pools._genetic("a heart variant", "hgvs_further") == "shape"
    assert wide_pools._genetic("HFE C282Y homozygot", "gene_status") == "" and wide_pools._genetic("erblich belastet", "gene_status") == "shape"
    assert wide_pools._ssid("Livebox-{h}{h}{h}{h}", "") == "" and wide_pools._ssid("Livebox-{x}", "") == "unknown_slot"
    assert wide_pools._foreign_address("ul. Długa {n}, 31-147 Kraków", "") == "" and wide_pools._foreign_address("ul. Długa 7, 31-147 Kraków", "") == "slot_count"
    assert wide_pools._foreign_address("Calle Mayor {n}, 28013 Madrid", "") == "project_country"  # Spain is a country of the project
    assert wide_pools._foreign_address("Adeola Odeku Street {n}, 101241 Lagos", "") == ""  # Lagos in Nigeria: not the postal code of Portugal


def test_recheck_drops_what_fails_now():
    good, bad = {"text": "souffre d'[asthme]", "sex": "any"}, {"text": "à 45 ans, souffre d'[asthme]", "sex": "any"}
    entries = [
        {"value": "asthme", "sex": "any", "stratum": "respiratory_infectious", "format": "", "labels": "diagnosis_or_condition", "carriers": [good, bad]},
        {"value": "un eczéma", "sex": "any", "stratum": "musculoskeletal_skin", "format": "", "labels": "diagnosis_or_condition", "carriers": [good]},
    ]
    record = {"kind": "placed", "entries": entries, "counts": {"entries": 2, "carriers": 3, "dropped": {"entry:repeat": 4}, "fixed": {}}}
    checked = wide_pools.recheck(record, wide_pools.POOL["diagnosis_or_condition"], "fr")
    assert [entry["value"] for entry in checked["entries"]] == ["asthme"] and checked["entries"][0]["carriers"] == [good]
    assert checked["counts"] == {"entries": 1, "carriers": 1, "dropped": {"carrier:other_data": 1, "carrier:span_is_not_the_value": 1, "entry:article": 1, "entry:repeat": 4},
                                 "fixed": {}}


def test_recheck_corrects_the_sex_and_applies_the_hand_review():
    def record(entries):
        return {"kind": "placed", "entries": entries, "counts": {"entries": len(entries), "carriers": 0, "dropped": {}, "fixed": {}}}

    def entry(value, stratum, labels, *carriers, format=""):
        return {"value": value, "sex": "any", "stratum": stratum, "format": format, "labels": labels, "carriers": [{"text": text, "sex": "any"} for text in carriers]}

    words = wide_pools.recheck(record([entry("été", "word", "security_question_answer", "mot mémorable : [été]"),
                                       entry("tournesol", "word", "security_question_answer", "mot mémorable : [tournesol]")]),
                               wide_pools.POOL["security_question_answer"], "fr")
    assert [kept["value"] for kept in words["entries"]] == ["tournesol"] and words["counts"]["dropped"] == {"entry:reviewed_out": 1}
    assert words["entries"][0]["format"] == "memorable word"  # the stratum gives the format
    names = wide_pools.recheck(record([entry("Jojo", "diminutive_male", "person_alias_nickname", "surnommé [Jojo] par ses proches")]),
                               wide_pools.POOL["person_alias_nickname"], "fr")
    assert names["entries"][0]["sex"] == "M" and names["counts"]["fixed"] == {"entry_sex_set": 1, "sex_set": 1}  # the stratum fits men only
    dues = wide_pools.recheck(record([entry("union dues", "payslip", "trade_union_membership/payslip", "[union dues] deducted")]),
                              wide_pools.POOL["trade_union_membership"], "en")
    assert dues["entries"][0]["labels"] == ""  # a payslip term stands in phrases only
    pronouns = wide_pools.recheck(record([entry("they/them", "pronouns", "gender_identity", "pronouns: [they/them]", format="stated pronouns: pronouns")]),
                                  wide_pools.POOL["gender_identity"], "en")
    assert (pronouns["entries"][0]["labels"], pronouns["entries"][0]["format"]) == ("gender_identity/pronouns", "stated pronouns")
    status = wide_pools.recheck(record([entry("divorziato/a", "values", "marital_status", "stato civile: [divorziato/a]", "barrare se [divorziato/a]")]),
                                wide_pools.POOL["marital_status"], "it")
    assert [carrier["text"] for carrier in status["entries"][0]["carriers"]] == ["stato civile: [divorziato/a]"]
    labels = {"kind": "labels", "labels": {"gender_or_sex": ["Geschlecht", "Gechl.", "Geschl."], "tobacco_use": ["Raucherstatus", "Tabakkonsum"]},
              "counts": {"labels": 5, "dropped": {}}}
    assert wide_pools.recheck_labels(labels, "de")["labels"] == {"gender_or_sex": ["Geschlecht", "Geschl."], "tobacco_use": ["Raucherstatus", "Tabakkonsum"]}
    # decision 13 of gate G3: "Sex" is an English key in a German form. One label is left, fewer than MIN_LABELS: the label id leaves the
    # record, and the next run of the builder asks it again
    english = {**labels, "labels": {**labels["labels"], "gender_or_sex": ["Geschlecht", "Sex"]}}
    assert wide_pools.recheck_labels(english, "de")["labels"] == {"tobacco_use": ["Raucherstatus", "Tabakkonsum"]}
    assert wide_pools.recheck_labels(english, "de")["counts"]["dropped"] == {"label": 1, "label_id_short": 1}
    assert "Sex" in wide_pools.LABEL_NOTES["gender_or_sex"] and "gender_or_sex" in wide_pools.label_subjects("de")


def test_a_rerun_asks_only_what_is_missing():
    files = {scope: wide_pools.read_scope(scope) for scope in scopes()}
    wanted = [pool.type_id for pool in wide_pools.POOLS] + [wide_pools.FIELD_LABELS]
    assert wide_pools.jobs_for(scopes(), wanted, False, files) == []
    del files["fr"]["lists"]["marital_status"]
    files["DE"]["lists"]["offence_or_charge"]["prompts"] = []
    del files["it"]["lists"][wide_pools.FIELD_LABELS]["labels"]["vaccination_status/status"]  # a label id that the record lacks
    assert not wide_pools.is_complete(files["it"]["lists"][wide_pools.FIELD_LABELS], wide_pools.FIELD_LABELS, "it")
    assert wide_pools.jobs_for(scopes(), wanted, False, files) == [("fr", "marital_status"), ("it", wide_pools.FIELD_LABELS), ("DE", "offence_or_charge")]


# ---- formats that the first build never made, the age, one column ----

def test_the_special_formats_of_the_taxonomy_are_made():
    """0 of 1,000 draws before: the eight special forms of a full address, the code of two letters of a region, the special key of an Eircode."""
    wanted = {"GB": ("GB/IE house name without a number",), "IE": ("GB/IE house name without a number",), "FR": ("FR lieu-dit",), "CO": ("CO/MX landmark address",),
              "MX": ("CO/MX landmark address",), "BR": ("BR rural",), "US": ("US rural route", "US military mail"), "AU": ("AU rural lot",),
              "DE": ("DE parcel locker (the Postnummer is CUSTOMER_ID)",)}
    assert {special for specials in wanted.values() for special in specials} == SPECIAL_HOMES
    for country, specials in wanted.items():
        made = draws("postal_address_full", country, seed=20, count=3000)
        formats = Counter(value.format for _, value in made)
        for special in specials:
            assert 0.002 < formats[special] / len(made) < 0.12, (country, special, formats)
        assert set(formats) - set(specials) - TOWN_FORMS in ({country}, {"standard layout"})  # the other homes have the layout of the country
        assert all((", " in value.value) or value.format in NO_TOWN | {pooled.MIDDLE_DOTS} for _, value in made)
    examples = {value.format: value.value for country in wanted for _, value in draws("postal_address_full", country, seed=20, count=3000)}
    assert re.fullmatch(r"RR \d Box \d+, .+, [A-Z]{2} \d{5}", examples["US rural route"]) and re.fullmatch(r"(PSC|Unit) \d+ Box \d+, [AF]PO A[EPA] \d{5}", examples["US military mail"])
    assert re.fullmatch(r"Packstation \d{3}, \d{5} .+", examples["DE parcel locker (the Postnummer is CUSTOMER_ID)"]) and re.fullmatch(r"Lieu-dit .+, \d{5} .+", examples["FR lieu-dit"])
    assert re.fullmatch(r"Lot \d+ .+, .+ [A-Z]{2,3} \d{4}", examples["AU rural lot"]) and re.fullmatch(r"Rodovia BR-\d{3}, km \d+", examples["BR rural"])
    for country in ("US", "CA"):  # a code of two letters stands under a field label only: a list has no phrase for it
        formats = Counter(value.format for _, value in draws(CODE_TYPE, country, seed=20, count=600))
        assert formats["two-letter code"] / 600 > 0.1 and "codes" not in formats, formats
    assert "codes" in {value.format for _, value in draws(CODE_TYPE, "AU", seed=20, count=120)}  # NSW, VIC: no code of two letters
    keys = Counter(value.format for _, value in draws("postal_code_ie", "IE", seed=20, count=3000))
    assert 0.002 < keys["special key"] / 3000 < 0.05 and keys["routing key + unique part"] > keys["special key"] and keys["non-Dublin"] > 1500, keys
    assert all(value.value.startswith("D6W ") == (value.format == "special key") for _, value in draws("postal_code_ie", "IE", seed=20, count=3000))


def test_every_school_class_of_the_lists_has_an_age_and_every_pupil_a_class():
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        for country in countries:
            classes = {entry.value for entry in pooled._found("school_class_or_year", language, country)}
            assert classes == set(pooled.SCHOOL_AGES[country]), country
            starts = set(pooled.SCHOOL_AGES[country].values())
            assert all(any(0 <= age - start <= pooled.SCHOOL_YEARS for start in starts) for age in range(6, 17)), country
    rng = random.Random(21)
    for country, classes in (("GB", {"Year 2", "Year 3", "Year 4"}), ("FR", {"CP", "CE1", "CE2"}), ("IT", {"prima elementare", "seconda elementare", "terza elementare"})):
        pool = POOLS[country]
        child = makers.Person(pool["given_female"][0], pool["surname"][0], "F", TODAY - datetime.timedelta(days=8 * 365 + 100), pool["place"][0])  # eight years old
        made = {makers.make("school_class_or_year", rng, makers.Context(LANGUAGE_OF[country], country, layout, child, pool, TODAY)).value for layout in LAYOUTS}
        assert len(made) == 1 and made <= classes, (country, made)  # one class for the person, of the age of the person


def test_a_person_under_17_has_a_school_and_no_university():
    higher = {entry.value for entry in pooled._found("school_or_university_name", "en", "GB") if entry.stratum == pooled.HIGHER_STRATUM}
    rng, pool = random.Random(22), POOLS["GB"]
    for years, expected in ((9, False), (16, False), (30, True)):
        person = makers.Person("Ada", "Marsh", "F", TODAY - datetime.timedelta(days=years * 365 + 200), pool["place"][0])
        names = {makers.make("school_or_university_name", rng, makers.Context("en", "GB", "form", person, pool, TODAY)).value for _ in range(200)}
        assert bool(names & higher) == expected and names - higher, years


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_a_region_is_the_region_of_the_home_on_every_layout(country):
    """The region of a person is the first-level region of the home (common.Area): its name or a wider region around it, with or without an
    address on the sheet. Before, a region in running text was a free draw of the list: 0 of about 300 agreed in US, AU, CA, CH, IT and BR."""
    rng, shown = random.Random(f"region {country}"), Counter()
    for index in range(300):
        context = context_for(rng, "region_or_state", country, ("form", "csv", "letter", "chat")[index % 4], rng.choice("FM"))
        lies = common.home(context).area
        named = [entry for entry in pooled._found("region_or_state", LANGUAGE_OF[country], country) if entry.value in (lies.region, *lies.around)]
        # no region: a military post office; in running text: a home whose region has no phrase that shows its level (Berlin, New York: fix round of wave 3)
        if not lies.region or not structured(context) and not any(pooled._region_phrases(entry, context) for entry in named):
            with pytest.raises(makers.Unfit):
                makers.make("region_or_state", rng, context)
            shown["unfit"] += bool(lies.region)
            continue
        made = makers.make("region_or_state", rng, context)
        assert made.value in (lies.region, *lies.around) and gazetteer.region_of(made.value, country), (context.layout, made, lies)
        assert structured(context) or not pooled.ELSEWHERE_PHRASE.search(made.text), made  # not "moved here from [Virginia]" for a home in Virginia
        shown["name" if made.value == lies.region else "around"] += 1
    # where a form names a unit below the first level, the region of the person is the region around that unit (decision S05)
    assert shown["name"] > 100 or country in BELOW_FIRST_LEVEL and shown["around"] > 200, shown
    assert shown["unfit"] <= 5, shown  # of the 150 homes in running text (measured: 1 in Spain, a home in Ceuta or Melilla; none in the 18 other countries)
    for phrase, elsewhere in (("moved here from Virginia", True), ("stammt aus Hamburg", True), ("originaire de l'Ain", True), ("natural do Acre", True),
                              ("lives in Kent", False), ("vit dans l'Ain", False), ("wohnhaft im Kanton Aargau", False), ("residente en Álava", False)):
        assert bool(pooled.ELSEWHERE_PHRASE.search(phrase)) == elsewhere, phrase
    assert "region_or_state" not in makers.AFTER and {"region_or_state", "district_or_county"} <= set(pooled.HOME_TYPES)
    assert set(pooled.HOUSEHOLD_TYPES) == {*pooled.HOME_TYPES, "wifi_ssid"}


def test_a_country_is_the_country_of_the_home_and_another_country_only_after_a_stay():
    """Before, "Country: Denmark" stood over an address in Toledo OH: the country was a free draw of the list."""
    for country, (name, code) in common.COUNTRY_NAMES.items():
        for context, made in draws("country", country, count=120, layouts=("form", "csv", "letter", "chat")):
            if structured(context):
                assert made.value == name and made.format == pooled.COUNTRY_NAME, made  # the ISO code of a form is a value of CODE_TYPE
            else:
                assert made.value == name or pooled.VISIT_PHRASE.search(made.cue), made
    others = [made.value for _, made in draws("country", "US", count=300, layouts=("letter",)) if made.value != "United States"]
    assert 60 < len(others) < 150 and len(set(others)) > 20  # other countries stay in the training data, after "stayed in", "travelled to"
    codes = Counter(made.format for _, made in draws(CODE_TYPE, "FR", count=300, layouts=("form",)))
    assert set(codes) == {pooled.ISO_CODE} and {made.value for _, made in draws(CODE_TYPE, "FR", count=60, layouts=("form",))} == {"FRA"}
    codes = Counter(made.format for _, made in draws(CODE_TYPE, "US", count=300, layouts=("form",)))
    assert 0.15 < codes[pooled.ISO_CODE] / 300 < 0.45 and codes["two-letter code"] > 150, codes


def document_of(domain: str) -> str:
    return next(document.id for document in taxonomy.DOCUMENT.values() if document.domain == domain)


def in_domain(context: makers.Context, domain: str, **changes) -> makers.Context:
    return dataclasses.replace(context, document_type=document_of(domain) if domain else "", **changes)


DOMAIN_DRAWS = 300
DOMAIN_TYPES = (*pooled.STRATUM_DOMAINS, "company_name", "union_or_party_name")


def strata_of_values(type_id: str, language: str, country: str) -> dict[str, str]:
    """value of a list entry -> its stratum; for a firm pattern: the pattern. The span of a phrase of the entry counts too: it can be an
    inflected form of the value ("Gegenstand eines [Aufsichtsverfahrens]")."""
    entries = pooled._found(type_id, language, country)
    spans = {phrase.text[phrase.start:phrase.end]: entry.stratum for entry in entries for phrase in entry.phrases}
    return spans | {entry.value: entry.stratum for entry in entries}


@pytest.mark.parametrize("domain", sorted(taxonomy.DOMAIN))
def test_an_organisation_or_a_profession_fits_the_domain_of_the_document(domain):
    """300 draws per domain for each type that picks an organisation, a firm, a public body or a profession: no pick of a stratum, a trade or a
    kind that documents of the domain do not name. Before, a water bill named a federal court and a telecom chat a beauty institute."""
    rng, made_count = random.Random(f"domain {domain}"), Counter()
    for type_id in DOMAIN_TYPES:
        countries = [country for country in countries_of(type_id) if (type_id, country) in SERVED]
        for index in range(DOMAIN_DRAWS):
            country = countries[index % len(countries)]
            context = in_domain(context_for(rng, type_id, country, ("form", "letter", "csv")[index % 3], rng.choice("FM")), domain)
            try:
                made = makers.make(type_id, rng, context)
            except makers.Unfit:
                continue
            made_count[type_id] += 1
            if type_id == "company_name":
                assert (domain in common.ANY_COMPANY_DOMAINS or common.COMPANY_TRADES[domain].search(made.value)
                        or made.value in common.trade_firms(country, common.TRADE_OF_DOMAIN[domain])), made
            elif type_id == "union_or_party_name":
                assert domain in pooled.UNION_OR_PARTY_DOMAINS, made
            elif type_id == "professional_firm_name":
                fitting = [entry for entry in pooled._firm_patterns(context.lang, country) if domain in pooled.STRATUM_DOMAINS[type_id][entry.stratum]]
                assert any(re.fullmatch(pooled.SLOT.sub(".+", re.escape(entry.value).replace("\\{", "{").replace("\\}", "}")), made.value) for entry in fitting), made
            else:
                strata = strata_of_values(type_id, context.lang, country)
                if made.value not in strata:  # the town hall of the home: a town hall of the list with the town of the home in its name
                    assert type_id == "public_body_name" and "council" in pooled._kinds(type_id, made.value) and common.home(context).place["city"] in made.value, made
                stratum = strata.get(made.value, "administration")
                assert domain in pooled.STRATUM_DOMAINS[type_id][stratum], made
    for type_id in DOMAIN_TYPES:  # a type is made exactly in the domains that the tables name
        strata = pooled.STRATUM_DOMAINS.get(type_id, {})
        fits = any(domain in domains for domains in strata.values()) if strata else (
            domain in common.ANY_COMPANY_DOMAINS or domain in common.COMPANY_TRADES if type_id == "company_name" else domain in pooled.UNION_OR_PARTY_DOMAINS)
        assert (made_count[type_id] > 0) == fits or type_id == "company_name" and fits, (type_id, made_count[type_id])


def test_the_domain_tables_name_every_stratum_and_the_known_cases():
    for type_id, strata in pooled.STRATUM_DOMAINS.items():
        for country in taxonomy.COUNTRY_KEYS:
            assert {entry.stratum for entry in pooled._found(type_id, LANGUAGE_OF[country], country)} <= set(strata), (type_id, country)
        assert all(domains <= set(taxonomy.DOMAIN) for domains in strata.values())
    assert common.ANY_COMPANY_DOMAINS | set(common.COMPANY_TRADES) | pooled.UNION_OR_PARTY_DOMAINS <= set(taxonomy.DOMAIN)
    rng = random.Random(31)
    adult = context_for(rng, "occupation_or_job_title", "US", "letter", "F")
    courts = {entry.value for entry in pooled._found("public_body_name", "en", "US") if entry.stratum == "justice_police"}
    with pytest.raises(makers.Unfit):  # a water bill names no public body of the lists
        makers.make("public_body_name", rng, in_domain(adult, "utilities"))
    assert {makers.make("public_body_name", rng, in_domain(adult, "tax")).value for _ in range(200)}.isdisjoint(courts)
    assert {makers.make("public_body_name", rng, in_domain(adult, "police")).value for _ in range(200)} <= courts
    french = context_for(rng, "company_name", "FR", "chat", "F")
    with pytest.raises(makers.Unfit):  # a telecom support chat names no baker and no beauty institute
        for _ in range(50):
            firm = makers.make("company_name", rng, in_domain(french, "telecom")).value
            assert common.COMPANY_TRADES["telecom"].search(firm) or firm in common.trade_firms("FR", "telecom")
        raise makers.Unfit("the pools of France hold a firm of the trade")
    assert len({makers.make("company_name", rng, in_domain(french, "retail")).value for _ in range(200)}) > 50
    trades = {entry.value for entry in pooled._found("occupation_or_job_title", "en", "US") if entry.stratum in ("trades", "care_education", "services")}
    assert {makers.make("occupation_or_job_title", rng, in_domain(adult, "devops")).value for _ in range(300)}.isdisjoint(trades)
    assert {makers.make("occupation_or_job_title", rng, in_domain(adult, "health")).value for _ in range(300)} & trades
    assert makers.make("public_body_name", rng, adult).value and makers.make("company_name", rng, french).value  # outside a sheet: any choice


def test_a_party_or_union_in_the_data_of_a_member_is_political_or_union():
    """Rule 5 of the taxonomy: the name of the party or the union of which the person is a member is POLITICAL_OR_UNION. Before, every
    union_or_party_name was ORGANIZATION, also beside "member of [Unite]"."""
    rng = random.Random(32)
    assert set(makers.AFTER["union_or_party_name"]) == {"political_party_membership", "trade_union_membership"}
    for country in ("GB", "FR", "ES", "DE", "IT", "BR"):
        members = others = 0
        for index in range(300):
            context = context_for(rng, "trade_union_membership", country, ("form", "letter", "csv")[index % 3], rng.choice("FM"))  # an adult
            alone = makers.make("union_or_party_name", rng, context)
            assert [part.label_class for part in makers.pieces("union_or_party_name", alone)] == ["ORGANIZATION"] and not alone.parts
            others += 1
            membership_type = ("trade_union_membership", "political_party_membership")[index % 2]
            membership = makers.make(membership_type, rng, context)
            beside = dataclasses.replace(context, values={membership_type: membership})
            try:
                named = makers.make("union_or_party_name", rng, beside)
            except makers.Unfit:  # the membership names no party and no union ("union dues", "socialiste")
                continue
            members += 1
            piece, = makers.pieces("union_or_party_name", named)
            assert (piece.label_class, piece.entity_type) == ("POLITICAL_OR_UNION", membership_type), named
            assert named.text[piece.start:piece.end] == named.value == membership.value, (named, membership)
        assert others == 300 and members > 60, (country, members)


def test_one_household_has_one_network_name():
    """Before, each call drew a new network name: the rows of one household had different names."""
    rng = random.Random(33)
    for country in ("US", "FR", "DE", "BR"):
        for index in range(100):
            context = context_for(rng, "wifi_ssid", country, ("form", "letter", "csv")[index % 3], rng.choice("FM"))
            names = {makers.make("wifi_ssid", random.Random(seed), context).value for seed in range(5)}
            assert len(names) == 1, names
        assert len({makers.make("wifi_ssid", rng, context_for(rng, "wifi_ssid", country, "form", "F")).value for _ in range(100)}) > 60


STYLE_DRAWS = 200
STYLE_SHAPES = {"snake": re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*"), "camel": re.compile(r"[a-z][a-z0-9]*(?:[A-Z][a-z0-9]*)*")}


@pytest.mark.parametrize("style", makers.LABEL_STYLES)
def test_every_field_label_is_written_in_the_label_style_of_the_sheet(style):
    """200 draws per pool type on the layouts form and json: every cue is a label in the style of the sheet. Before, one form held "Date of
    birth" beside "full_name", and a JSON file keys with spaces beside snake_case keys."""
    rng, checked = random.Random(f"style {style}"), 0
    for type_id in POOL_TYPES:
        countries = [country for country in countries_of(type_id) if (type_id, country) in SERVED]
        for index in range(STYLE_DRAWS if countries else 0):
            context = dataclasses.replace(context_for(rng, type_id, countries[index % len(countries)], ("form", "json")[index % 2], rng.choice("FM")), label_style=style)
            try:
                made = makers.make(type_id, rng, context)
            except makers.Unfit:
                continue
            checked += 1
            if style == "words":
                assert not makers.KEY_LABEL.fullmatch(made.cue), (type_id, made)
            else:
                assert STYLE_SHAPES[style].fullmatch(made.cue), (type_id, made)
    assert checked > 0.8 * STYLE_DRAWS * len({type_id for type_id, _ in SERVED})


def in_column(context: makers.Context, type_id: str, first: makers.Made) -> makers.Context:
    return makers.Context(context.lang, context.country, context.layout, context.person, context.pools, context.today, column={type_id: first})


def test_what_the_person_brings_stands_in_a_column_as_it_is():
    """A column of names holds a surname with a particle and a double surname side by side, a column of towns a town of two words: the value
    is the one of the person and Made.format is the format of the first row."""
    rng = random.Random(24)
    for type_id, country in (("person_full_name", "ES"), ("person_family_name", "ES"), ("person_given_name", "FR"), ("city", "FR"), ("postal_code_gb", "GB"),
                             ("postal_address_full", "US"), ("postal_code_ca", "CA")):
        first_context = context_for(rng, "marital_status", country, "csv", "F")
        first = makers.make(type_id, rng, first_context)
        own_formats = set()
        for _ in range(300):
            context = context_for(rng, "marital_status", country, "csv", rng.choice("FM"))
            alone, row = makers.make(type_id, random.Random(1), context), makers.make(type_id, random.Random(1), in_column(context, type_id, first))
            own_formats.add(alone.format)
            assert (row.format, row.cue, row.style) == (first.format, first.cue, first.style)
            # the maker chooses: a column of surnames in upper case writes every surname so, and a column of addresses has or has not the postal code
            assert row.value.casefold() == alone.value.casefold() or type_id in ("person_family_name", "postal_address_full")
        assert len(own_formats) > 1, type_id  # the persons bring values of more than one format


def test_what_the_maker_chooses_it_chooses_like_the_first_row():
    rng = random.Random(25)
    shapes = {"ZIP+4": r"\d{5}-\d{4}", "5 digits": r"\d{5}", "without hyphen": r"\d{8}", "5 + 3 digits": r"\d{5}-\d{3}", "with country prefix": r"D-\d{5}",
              "old 4-digit form": r"\d{4}", "CPA, letter + 4 digits + 3 letters": r"[A-Z]\d{4}[A-Z]{3}", "upper case": r"[^a-z]+", "with middle initial (en)": r".+ [A-Z]\. .+",
              "middle initial in a form field": r"[A-Z]\.", "mother's maiden name": r".+", "German sick note with certainty letter": r".+ [GVAZ]"}
    seen = set()
    for type_id, country in (("postal_code_us", "US"), ("postal_code_br", "BR"), ("postal_code_de", "DE"), ("postal_code_ar", "AR"), ("person_family_name", "US"),
                             ("person_full_name", "US"), ("person_middle_name", "US"), ("person_former_name", "DE"), ("diagnosis_code", "DE")):
        for _ in range(40):
            first = makers.make(type_id, rng, context_for(rng, "marital_status", country, "csv", "F"))
            rows = []
            for _ in range(30):
                context = in_column(context_for(rng, "marital_status", country, "csv", rng.choice("FM")), type_id, first)
                try:
                    rows.append(makers.make(type_id, rng, context))
                except makers.Unfit:  # an old Argentine code has no letters; the label "Legal last name" holds the surname "Le"
                    continue
            assert all(row.format == first.format and row.cue == first.cue for row in rows) and len(rows) > 10
            if first.format in shapes:
                seen.add(first.format)
                assert all(re.fullmatch(shapes[first.format], row.value) for row in [first, *rows]), (first, rows[:3])
    assert seen == set(shapes)
    for country in ("US", "GB", "FR", "DE", "BR"):  # a list entry: one stratum and one label per column, and the entry that the person has once
        for type_id in ("gender_or_sex", "marital_status", "region_or_state", "union_or_party_name", "company_name", "school_or_university_name"):
            first = makers.make(type_id, rng, context_for(rng, type_id, country, "csv", "F"))
            for _ in range(60):
                context = in_column(context_for(rng, type_id, country, "csv", rng.choice("FM")), type_id, first)
                try:
                    row = makers.make(type_id, rng, context)
                except makers.Unfit:
                    continue
                assert (row.format, row.cue, row.style) == (first.format, first.cue, first.style)
                if type_id in pooled.ONCE_TYPES:
                    assert makers.make(type_id, random.Random(0), context).value == row.value


# ---- the label follows the entry, and the health values of one patient fit one group of illnesses ----


def test_a_label_that_names_a_kind_of_procedure_carries_an_entry_of_that_kind():
    """Pilot 2: 'Test diagnostique : ablation d'un grain de beauté'. The labels of a stratum stood over every entry of the stratum."""
    labels = {(language, entry.value): pooled._entry_labels(entry, language, country)
              for language, country in (("fr", "FR"), ("en", "US"), ("de", "DE"), ("es", "ES"))
              for entry in pooled._found("procedure_or_surgery", language, country)}
    assert labels["fr", "ablation d'un grain de beauté"] == ("Acte",)
    assert labels["en", "mole removal"] == ("Procedure",) and "Test" in labels["en", "liver biopsy"]
    assert "Surgery" in labels["en", "cataract surgery"] and not {"Imaging", "Test"} & set(labels["en", "cataract surgery"])
    assert "Surgical history" not in labels["en", "ECG"] and "Surgery" not in labels["en", "cystoscopy"]
    assert "Untersuchung" in labels["de", "Bronchoskopie"] and "Operation" not in labels["de", "Bronchoskopie"]
    assert "Estudio realizado" not in labels["es", "extirpación de lunar"]
    surgery, test = pooled.ENTRY_KINDS["procedure_or_surgery"]["surgery"], pooled.ENTRY_KINDS["procedure_or_surgery"]["test"]
    for country in ("FR", "US", "DE", "IT"):
        for context, made in draws("procedure_or_surgery", country, layouts=FIELD_LAYOUTS):
            if surgery.search(made.cue) and not pooled.LABEL_ALTERNATIVES.search(made.cue):
                assert not test.search(made.value) or surgery.search(made.value), (made.cue, made.value)
    visa = pooled.ENTRY_KINDS["immigration_status"]["visa"]
    for context, made in draws("immigration_status", "US", layouts=FIELD_LAYOUTS):
        assert not visa.search(made.cue) or visa.search(made.value), (made.cue, made.value)  # "Visa type: permanent resident" was made
    assert set(pooled.ENTRY_STRATUM_KINDS) <= set(pooled.ENTRY_KINDS) and not set(pooled.ENTRY_KINDS) & set(pooled.ORGANISATION_KINDS)


HEALTH_TYPES = tuple(common.CONDITION_FIELDS)


def test_the_health_values_of_one_patient_fit_one_group_of_illnesses():
    """Pilot 2: an ICD code and a drug of other illnesses on one sheet (C50.9 with atorvastatin for a man of 24). Every health value that
    is made after another one belongs to a group of illnesses that the other one shows too; a value alone can be any value of the list."""
    rng, seen = random.Random(31), Counter()
    for country in ("US", "FR", "DE", "ES", "IT", "BR"):
        for _ in range(DRAWS):
            context, order = context_for(rng, "medication_name", country, rng.choice(FIELD_LAYOUTS), rng.choice("FM")), rng.sample(HEALTH_TYPES, 4)
            values: dict[str, makers.Made] = {}
            for type_id in order:
                try:
                    values[type_id] = makers.make(type_id, rng, dataclasses.replace(context, values=dict(values)))
                except makers.Unfit:
                    continue
            groups = [common._groups(common.CONDITION_FIELDS[type_id], made.value) for type_id, made in values.items()]
            seen[len(values)] += 1
            assert len(values) == 1 or frozenset.intersection(*groups), {type_id: made.value for type_id, made in values.items()}
    assert seen[4] > 0.6 * sum(seen.values()) and seen[1] < 0.2 * sum(seen.values()), seen
    makers.load_all()  # the dose is a maker of another module
    for type_id in HEALTH_TYPES:  # the dose names its drug: every health value but the name of the drug reads it
        assert set(makers.AFTER[type_id]) == set(HEALTH_TYPES) - {type_id} | ({common.DOSE} if type_id != "medication_name" else set())
    assert set(makers.AFTER[common.DOSE]) == set(HEALTH_TYPES)
    context = context_for(rng, "diagnosis_code", "US", "form", "M")
    person = context.person  # a man of 50 years: every illness of the three doses is one of his age
    context = dataclasses.replace(context, person=makers.Person(person.given, person.family, "M", TODAY - datetime.timedelta(days=50 * 365), person.birth_place))
    for dose, heart in (("ramipril 5 mg once a day", True), ("1-0-1", None), ("sertraline 50 mg at night", False)):
        beside = dataclasses.replace(context, values={common.DOSE: makers.inside(f"Rx: {dose}", dose, "with the drug", "Rx")})
        codes = {makers.make("diagnosis_code", rng, beside).value[0] for _ in range(100)}
        assert codes <= {"I", "E", "R"} if heart else codes == {"F"} if heart is False else len(codes) > 5, (dose, codes)


def test_a_health_value_fits_the_age_and_the_sex_of_the_person():
    rng = random.Random(32)
    heart, women = common.CONDITIONS[1], next(condition for condition in common.CONDITIONS if condition.sex == "F")
    for country in ("US", "DE", "FR"):
        young = dataclasses.replace(context_for(rng, "medication_name", country, "form", "M"),
                                    person=dataclasses.replace(context_for(rng, "medication_name", country, "form", "M").person, birth=datetime.date(2002, 5, 1)))
        for _ in range(DRAWS):
            drug, code = makers.make("medication_name", rng, young).value, makers.make("diagnosis_code", rng, young).value
            assert not (common._groups("drugs", drug) and common._groups("drugs", drug) <= {1}), drug  # no heart drug at 24
            assert not pooled.SEXED_CODES["F"].search(code) and not code.startswith(("O", "P")) and not women.codes.search(code), code
            assert not (common._groups("codes", code) and common._groups("codes", code) <= {1}), code
    assert heart.min_age == 30 and heart.drugs.search("atorvastatin") and heart.codes.search("I25.1") and not heart.drugs.search("aripiprazol")
    assert common._groups("procedures", "Magenbypass") and 1 not in common._groups("procedures", "Magenbypass")
    known = [bool(common._groups(field, entry.value)) for type_id, field in common.CONDITION_FIELDS.items() for entry in pooled._found(type_id, "en", "US")]
    assert sum(known) / len(known) > 0.85  # the share of the English list entries that the table knows


# ---- values of one person that contradict ----


def test_the_status_and_the_job_of_a_person_fit_the_age_and_each_other():
    """Plan of pilot 2: 'retired' under 50 years in 34 of 961 employment status values; a staff list with a head teacher of 18;
    wide_pilot2-es-000057 'ama de casa' beside 'administrativa'."""
    rng = random.Random(61)
    retired, senior = common.RETIRED, pooled.ENTRY_AGES["occupation_or_job_title"][1][0]
    for country in ("US", "GB", "FR", "DE", "ES", "IT", "BR"):
        for _ in range(DRAWS):
            context = context_for(rng, "employment_status", country, rng.choice(LAYOUTS), rng.choice("FM"))
            age = common.age_in_years(context)
            status, job = makers.make("employment_status", rng, context), makers.make("occupation_or_job_title", rng, context)
            assert age >= 50 or not retired.search(status.value), (age, status.value)
            assert age >= 30 or not senior.search(job.value), (age, job.value)
            with_job = dataclasses.replace(context, values={"occupation_or_job_title": job})
            assert not common.NOT_WORKING.search(makers.make("employment_status", rng, with_job).value)
            if common.NOT_WORKING.search(status.value):
                with pytest.raises(makers.Unfit):
                    makers.make("occupation_or_job_title", rng, dataclasses.replace(context, values={"employment_status": status}))
    assert senior.search("head teacher") and senior.search("Schulleiterin") and not senior.search("cashier")
    # plan of round 3: "in Pension" for a person of 32 (the Austrian and Swiss word; the list held only "in pensione")
    assert retired.search("in Pension") and retired.search("in pensione") and common.NOT_WORKING.search("ist schon in Pension")
    assert retired.search("pensionné") and common.NOT_WORKING.search("pensionnée")  # the Belgian and Swiss word: plan of round 3, "pensionné" at 47
    assert set(common.WORK_FACTS) <= set(makers.AFTER["employment_status"]) and makers.AFTER["occupation_or_job_title"] == common.STATUS_READS


def test_a_district_under_its_label_is_the_name_alone():
    """wide_pilot2-it-000123: 'Provincia: dell'Aquila'. The labelled piece began with the preposition of the link."""
    assert pooled._under_head_word("provincia dell'Aquila", ("Provincia",)) == "L'Aquila"
    assert pooled._under_head_word("provincia della Spezia", ("Provincia",)) == "La Spezia"
    assert pooled._under_head_word("provincia di Lucca", ("Provincia",)) == "Lucca" and pooled._under_head_word("district de la Sarine", ("District",)) == "Sarine"
    rng = random.Random(71)
    for country in ("IT", "FR", "ES", "PT"):
        for _ in range(DRAWS):
            context = context_for(rng, "district_or_county", country, "form", rng.choice("FM"))
            try:
                made = makers.make("district_or_county", rng, context)
            except makers.Unfit:
                continue
            assert not re.match(r"(?:dell'|della |dello |delle |degli |dei |del |di |de |du |des |d'|do |da )", made.value), made.value
    assert not common.OWNER_TITLE.search("Carnicería Hermanos Ruiz") and common.OWNER_TITLE.search("Carnicería Don Ernesto")


def test_a_greeting_with_a_short_given_name_stands_only_where_people_write_to_each_other():
    """wide_pilot2-it-000045: the sheet asked 'Ciao Omar' in a decision on a public benefit; the writer left it out and the row was rejected."""
    rng = random.Random(72)
    person = dataclasses.replace(context_for(rng, "person_given_name", "IT", "letter", "M").person, given="Omar")
    decision = dataclasses.replace(context_for(rng, "person_given_name", "IT", "letter", "M"), person=person, document_type="public_benefit_decision")
    with pytest.raises(makers.Unfit):
        makers.make("person_given_name", rng, decision)
    chat = dataclasses.replace(decision, layout="chat", document_type="support_live_chat")
    assert makers.make("person_given_name", rng, chat).text in ("Ciao Omar", "Grazie Omar")
    assert makers.make("person_given_name", rng, dataclasses.replace(decision, document_type="family_personal_letter")).value == "Omar"
    assert makers.make("person_given_name", rng, dataclasses.replace(decision, layout="form")).value == "Omar"  # under its field label


def test_an_immigration_status_fits_the_age_of_the_person():
    """wide_pilot2-pt-000118: 'menor não acompanhado' for an adult. The status of a child stands with a child; a student, an au pair and
    a working holiday maker are young."""
    minor, young = (words for words, _, _ in pooled.ENTRY_AGES["immigration_status"])
    assert minor.search("unaccompanied minor") and minor.search("menor não acompanhado") and minor.search("unbegleitete Minderjährige")
    assert young.search("student visa holder") and young.search("jeune fille au pair") and not minor.search("asylum seeker") and not young.search("refugee")
    rng, seen = random.Random(81), Counter()
    for country in ("GB", "FR", "ES", "DE", "IT", "BR"):
        for _ in range(DRAWS):
            context = context_for(rng, "immigration_status", country, rng.choice(LAYOUTS), rng.choice("FM"))
            age, value = common.age_in_years(context), makers.make("immigration_status", rng, context).value
            assert age < 18 or not minor.search(value), (age, value)
            assert 17 <= age <= 35 or not young.search(value), (age, value)
            seen["minor" if minor.search(value) else "young" if young.search(value) else "other"] += 1
    assert seen["minor"] >= 1 and seen["young"] >= 8 and seen["other"] >= 1000, seen  # the persons are 1 to 90 years old


def test_the_staff_list_of_one_firm_holds_jobs_of_one_trade():
    """Pilot 2: the staff list of one firm held a tiler, a cashier and a head teacher. A further row of a column of job titles in a
    document of one organisation (common.ONE_ORGANISATION_DOMAINS) takes a job of the stratum of the first row."""
    rng, strata = random.Random(82), {}
    for country in ("US", "FR", "DE", "ES"):
        stratum_of = {entry.value: entry.stratum for entry in pooled._found("occupation_or_job_title", LANGUAGE_OF[country], country)}
        for _ in range(60):
            first_row = dataclasses.replace(context_for(rng, "occupation_or_job_title", country, "csv", rng.choice("FM")), document_type="hr_staff_directory")
            first = makers.make("occupation_or_job_title", rng, first_row)
            for _ in range(8):
                row = dataclasses.replace(context_for(rng, "occupation_or_job_title", country, "csv", rng.choice("FM")), document_type="hr_staff_directory",
                                          column={"occupation_or_job_title": first})
                try:
                    job = makers.make("occupation_or_job_title", rng, row)
                except makers.Unfit:
                    continue
                assert stratum_of[job.value] == stratum_of[first.value], (first.value, job.value)
                strata[stratum_of[job.value]] = strata.get(stratum_of[job.value], 0) + 1
    assert len(strata) >= 5 and min(strata.values()) >= 20, strata
    # the persons of a list of clients have jobs of every trade
    client = dataclasses.replace(context_for(rng, "occupation_or_job_title", "US", "csv", "F"), document_type="marketing_mailing_list")
    first = makers.make("occupation_or_job_title", rng, client)
    others = {stratum_of_us[makers.make("occupation_or_job_title", rng, dataclasses.replace(client, column={"occupation_or_job_title": first})).value]
              for stratum_of_us in [{entry.value: entry.stratum for entry in pooled._found("occupation_or_job_title", "en", "US")}] for _ in range(60)}
    assert len(others) >= 3


# ---- reading of round 3: the label of a full name, the public body of a call-up notice ----

def test_a_full_name_stands_under_no_label_that_puts_the_surname_first():
    """Reading of round 3: "Cognome e nome" over "Nicoletta De Angelis" and "apellidos_y_nombre" over "Andrés Ramírez": 111 of 3,000 sheets.
    The value of person_full_name starts with the given name; a label with the surname first is one of person_name_listed_form."""
    surname_first = {"IT": "Cognome e nome", "DE": "Name, Vorname", "FR": "Nom et prénom", "ES": "Apellidos y nombre"}
    for country, label in surname_first.items():
        assert label in common.field_labels("person_full_name", LANGUAGE_OF[country], country)
        for style in makers.LABEL_STYLES:
            rng, key = random.Random(f"{country} {style}"), makers.labels_in_style([label], style)[0]
            for sex in "FM" * 60:
                context = dataclasses.replace(context_for(rng, "person_full_name", country, "form", sex), label_style=style)
                made = makers.make("person_full_name", rng, context)
                assert made.value.startswith(context.person.given) and made.cue != key, (country, style, made.cue)
    for label in ("Cognome e nome", "cognome_e_nome", "cognomeENome", "Name, Vorname", "Nom, prénom", "apellidos_y_nombre", "Surname and first name"):
        assert pooled.SURNAME_FIRST_LABEL.match(makers.labels_in_style([label], "snake")[0].replace("_", " ")), label
    for label in ("Nome e cognome", "Nombre y apellidos", "Vor- und Nachname", "Name", "Nome completo", "Nom complet"):
        assert not pooled.SURNAME_FIRST_LABEL.match(makers.labels_in_style([label], "snake")[0].replace("_", " ")), label


def test_a_document_of_the_military_names_no_court_and_no_police():
    """Reading of round 3: "London Police Service" in a call-up notice to a man in Medicine Hat."""
    assert not pooled._in_domain("public_body_name", "justice_police", "military") and pooled._in_domain("public_body_name", "administration", "military")
    rng = random.Random(4)
    for country in ("CA", "DE", "FR"):
        justice = {entry.value for entry in pooled._found("public_body_name", LANGUAGE_OF[country], country) if entry.stratum == "justice_police"}
        assert justice
        for sex in "FM" * 40:
            context = dataclasses.replace(context_for(rng, "public_body_name", country, "letter", sex), document_type="military_conscription_notice")
            assert makers.make("public_body_name", rng, context).value not in justice


# ---- fixes of round 4: one coherent profile per person, organisations of the home region, no company with the name of its owner ----


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_a_gender_column_has_one_way_of_writing(country):
    """The maker contract ("Agreement inside one column") and the lead's decision D21. Plan of round 3: 79 of 94 gender columns with 3 rows
    or more mixed a letter and a word ("M, M, female, M, female"; "femmina, F, maschio, M, uomo"), and 60 held 3 or more different words."""
    styles = pooled._gender_styles("gender_or_sex", LANGUAGE_OF[country], country)
    assert len(styles) >= 2 and all((len(woman.value) <= pooled.LETTER_CODE) == (len(man.value) <= pooled.LETTER_CODE) for woman, man in styles.values())
    seen = set()
    for column in range(30):
        rng = random.Random(f"gender column|{country}|{column}")
        first_context = context_for(rng, "gender_or_sex", country, "csv", "FM"[column % 2])
        first = makers.make("gender_or_sex", rng, first_context)
        rows = [first]
        for row in range(10):
            context = dataclasses.replace(context_for(rng, "gender_or_sex", country, "csv", "FM"[row % 2]), column={"gender_or_sex": first})
            rows.append(makers.make("gender_or_sex", rng, context))
        values = {row.value for row in rows}
        assert len({row.style for row in rows}) == 1 and first.style and len(values) <= 3, (country, values)
        assert len({len(value) <= pooled.LETTER_CODE for value in values}) == 1, (country, values)  # letter codes or words, never both
        seen.add(first.style)
    assert len(seen) >= 2  # the columns of a set do not all take one way
    person = context_for(random.Random(3), "gender_or_sex", country, "form", "F")
    assert len({makers.make("gender_or_sex", random.Random(seed), person).value for seed in range(20)}) == 1  # one value per person


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_a_reproductive_status_fits_the_sex_and_the_age(country):
    """D21. Plan of round 3: a status of a woman only ("gravidanza", "post partum", "parto cesareo") stood with a man in 11 of 62 values and
    with a woman above 55 or a girl under 13 in 18 of 62. 300 draws."""
    pregnancy, of_women, of_men = re.compile(pooled._PREGNANCY, re.IGNORECASE), *pooled.ENTRY_SEXES["pregnancy_or_reproductive_status"].values()
    made_count = Counter()
    for context, made in draws("pregnancy_or_reproductive_status", country):
        age, sex = common.age_in_years(context), context.person.sex
        made_count[sex] += 1
        assert not ((of_women if sex == "M" else of_men).search(made.value)), (sex, made.value)
        assert not pregnancy.search(made.value) or 15 <= age <= 50, (age, made.value)
        assert not re.search(pooled._MENOPAUSE, made.value, re.IGNORECASE) or age >= 42, (age, made.value)
    assert min(made_count["F"], made_count["M"]) >= 30, made_count
    assert of_women.search("post partum") and of_women.search("parto cesareo") and of_women.search("gravidanza") and not of_women.search("vasectomia")


def test_work_pension_care_home_and_legal_capacity_of_one_person_agree():
    """D21. Pilot 3 (es-000087, es-000024): maternity leave beside a pension and a home for the elderly at 47; "incapacitado" beside "director
    general" and a salary. Each rule over 300 draws, in both directions."""
    def having(context, **values):
        return dataclasses.replace(context, values={type_id: makers.whole(value, "form field", "x") for type_id, value in values.items()})

    for country in ("ES", "DE", "GB", "IT", "BR", "FR"):
        care_homes = [entry.value for entry in pooled._found("care_or_custody_facility_name", LANGUAGE_OF[country], country) if common.CARE_HOME.search(entry.value)]
        pensions = [entry.value for entry in pooled._found("benefit_received", LANGUAGE_OF[country], country) if common.OLD_AGE_PENSION.search(entry.value)]
        without = [entry.value for entry in pooled._found("legal_capacity_status", LANGUAGE_OF[country], country) if common.INCAPACITY.search(entry.value)]
        jobs = [entry.value for entry in pooled._found("occupation_or_job_title", LANGUAGE_OF[country], country)]
        assert care_homes and pensions and without, country
        counts = Counter()
        for index in range(300):
            rng = random.Random(f"profile|{country}|{index}")
            context = context_for(rng, "employment_status", country, "form", "FM"[index % 2])
            age = common.age_in_years(context)
            for held, test in (({"care_or_custody_facility_name": rng.choice(care_homes)}, common.RETIRED.search),
                               ({"benefit_received": rng.choice(pensions)}, common.RETIRED.search),
                               ({"legal_capacity_status": rng.choice(without)}, common.NOT_WORKING.search),
                               ({"occupation_or_job_title": rng.choice(jobs)}, lambda value: not common.NOT_WORKING.search(value))):
                try:
                    status = makers.make("employment_status", rng, having(context, **held)).value
                except makers.Unfit:
                    continue
                counts[next(iter(held))] += 1
                assert test(status), (held, status)
            working = having(context, occupation_or_job_title=rng.choice(jobs))
            for type_id, words in (("legal_capacity_status", common.INCAPACITY), ("benefit_received", common.OLD_AGE_PENSION)):
                try:
                    assert not words.search(makers.make(type_id, rng, working).value)
                    counts[type_id] += 1
                except makers.Unfit:
                    pass
            try:
                home = makers.make("care_or_custody_facility_name", rng, context).value
                assert not common.CARE_HOME.search(home) or age >= common.CARE_HOME_AGE, (age, home)
                assert not common.CARE_HOME.search(makers.make("care_or_custody_facility_name", rng, working).value)
                counts["home"] += 1
            except makers.Unfit:
                pass
            try:
                pension = makers.make("benefit_received", rng, context).value
                assert not common.OLD_AGE_PENSION.search(pension) or age >= 60, (age, pension)
            except makers.Unfit:
                pass
            for held in ({"legal_capacity_status": rng.choice(without)}, {"care_or_custody_facility_name": rng.choice(care_homes)}):
                with pytest.raises(makers.Unfit):
                    makers.make("occupation_or_job_title", rng, having(context, **held))
        assert counts["legal_capacity_status"] > 100 and counts["occupation_or_job_title"] > 100 and counts["home"] > 50, (country, counts)
    for reader, sources in pooled._STATUS_READS.items():
        assert set(sources) <= set(makers.AFTER[reader]), reader


def test_the_nationality_is_the_one_of_the_identity_document_of_the_sheet():
    """The lead's decision D20. Plan of round 3: 792 of 810 persons with a nationality and a document of a national (passport of the country,
    identity card, voter card, MRZ) showed another nationality ("Swiss passport, MRZ CHE, de nationalité brésilienne")."""
    from piily.synth.makers import government

    for country, held in (("FR", "fr_cni_number"), ("DE", "de_personalausweis_number"), ("ES", "es_dni"), ("IT", "it_carta_identita_number"),
                          ("CH_FR", "ch_identity_card_number"), ("US", "passport_us"), ("BR", "passport_br"), ("AT", "mrz_passport_td3")):
        assert held in taxonomy.CITIZEN_TYPES
        foreign, of_the_state = 0, 0
        for index in range(300):
            rng = random.Random(f"nationality|{country}|{index}")
            context = context_for(rng, "nationality_or_citizenship", country, ("form", "prose")[index % 2], "FM"[index % 2])
            with_document = dataclasses.replace(context, values={held: makers.whole("X1234567", "x", "x")})
            # every list names the nationality of its countries with a phrase (the Spanish list since the integration of round 4)
            assert government.state_named(makers.make("nationality_or_citizenship", rng, with_document).value) == government.HOME_STATES[country]
            of_the_state += 1
            foreign += government.state_named(makers.make("nationality_or_citizenship", rng, context).value) != government.HOME_STATES[country]
        assert 20 <= foreign <= 110 and of_the_state == 300  # without such a document some persons are foreigners
    assert set(taxonomy.CITIZEN_TYPES) <= set(makers.AFTER["nationality_or_citizenship"])


def test_a_person_is_a_national_unless_the_sheet_says_otherwise():
    """Dry run of round 4: the five passengers of a German ferry list (Christoph zum Felde, Frauke Detjen ...) were Ukrainian, Turkish,
    Luxembourgish, Belarusian and Finnish: the nationality list is about 96% foreign. A sheet that says nothing gives most persons the
    nationality of the country; a role or a document of a foreigner never gives it (the lead's decision D20)."""
    from piily.synth.makers import government

    for country in ("DE", "FR", "IT", "GB", "BR", "ES"):
        home = foreigners = 0
        for index in range(200):
            rng = random.Random(f"national|{country}|{index}")
            context = dataclasses.replace(context_for(rng, "nationality_or_citizenship", country, ("table", "prose")[index % 2], "FM"[index % 2]),
                                          document_type="travel_passenger_manifest")
            first = makers.make("nationality_or_citizenship", rng, context).value
            assert government.state_named(makers.make("nationality_or_citizenship", rng, context).value) == government.state_named(first) or \
                government.state_named(first) != government.HOME_STATES[country]  # the choice of the home nationality belongs to the person
            home += government.state_named(first) == government.HOME_STATES[country]
            seeker = dataclasses.replace(context, role="the asylum seeker who is interviewed")
            foreigners += government.state_named(makers.make("nationality_or_citizenship", rng, seeker).value) != government.HOME_STATES[country]
        assert 150 <= home <= 190 and foreigners == 200, (country, home, foreigners)
        # a document of the immigration office is about foreigners as often as the list says: the zone of a visa needs one (D31); the scan
        # of a passport or of an identity card of the country shows a national (build round 5, package makers-ids: government.NATIONAL_SCANS)
        foreign = {}
        for document_type in ("immigration_visa_page_scan", "immigration_passport_scan"):
            scans = [dataclasses.replace(context_for(random.Random(f"scan|{country}|{index}"), "nationality_or_citizenship", country, "ocr_scan", "F"),
                                         document_type=document_type) for index in range(100)]
            foreign[document_type] = sum(government.state_named(makers.make("nationality_or_citizenship", random.Random(index), scan).value)
                                         != government.HOME_STATES[country] for index, scan in enumerate(scans))
        assert foreign["immigration_visa_page_scan"] >= 70 and foreign["immigration_passport_scan"] == 0, (country, foreign)


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_an_organisation_with_a_place_in_its_name_is_of_the_region_of_the_home(country):
    """The lead's decision D19. Plan of round 3: 488 of 497 organisations with a town in the name were of another town than the sheet
    ("Ayuntamiento de Sevilla" bills a property in Vic; a marriage certificate of the "City of Calgary" for Gimli). A university, a
    hospital and a prison keep their town: people of other regions go there."""
    pattern, regions, _ = pooled._places_of(country)
    named = Counter()
    for type_id in ("public_body_name", "school_or_university_name", "association_or_club_name", "religious_community_name", "medical_facility_name",
                    "company_name", "bank_or_insurer_name"):
        if not makers.serves(type_id, country, LANGUAGE_OF[country]):
            continue
        far = {entry.value for entry in pooled._found(type_id, LANGUAGE_OF[country], country) if entry.stratum in pooled.FAR_STRATA.get(type_id, ())}
        for context, made in draws(type_id, country, count=120):
            place, home = pattern.search(made.value), common.home(context)
            if place is None or made.value in far:
                continue
            named[type_id] += 1
            assert home.area.region in regions[place[0]] or place[0] == home.place["city"], (type_id, home.place["city"], home.area.region, made.value)
    assert named, country  # some names of the home region are made


def test_a_town_hall_is_the_one_of_the_home_and_a_court_of_another_region_is_left_out():
    """D19: every town has a town hall, so "Ayuntamiento de Sevilla" beside a home in another province becomes the town hall of the home; a
    court, a school or a firm with the town of another region in its name is not taken; a name without a place stays."""
    rng = random.Random(8)
    context = next(context for context in (context_for(rng, "public_body_name", "ES", "letter", "F") for _ in range(200))
                   if common.home(context).area.region not in ("Sevilla", "Madrid") and common.home(context).place["city"][0] not in "AEIOUÁÉ"
                   and not common.home(context).special)
    town = common.home(context).place["city"]
    assert pooled._at_home(context, "public_body_name", "Ayuntamiento de Sevilla", common.home(context)) == f"Ayuntamiento de {town}"
    assert pooled._at_home(context, "public_body_name", "Juzgado de Primera Instancia n.º 3 de Sevilla", common.home(context)) is None
    assert pooled._at_home(context, "company_name", "Talleres Sevilla S.L.", common.home(context)) is None
    assert pooled._at_home(context, "public_body_name", "Agencia Tributaria", common.home(context)) == "Agencia Tributaria"
    assert pooled._at_home(context, "public_body_name", f"Ayuntamiento de {town}", common.home(context)) == f"Ayuntamiento de {town}"
    english = next(context for context in (context_for(rng, "public_body_name", "IE", "letter", "M") for _ in range(200))
                   if common.home(context).area.region != "Galway" and not common.home(context).special)
    assert pooled._at_home(english, "public_body_name", "Galway City Council", common.home(english)) == f"{common.home(english).place['city']} City Council"
    portuguese = next(context for context in (context_for(rng, "public_body_name", "PT", "letter", "M") for _ in range(200))
                      if common.home(context).area.region != "Porto")
    assert pooled._at_home(portuguese, "public_body_name", "Câmara Municipal do Porto", common.home(portuguese)) is None  # the link word follows the gender of the town


def test_no_company_holds_the_name_of_its_owner():
    """The lead's decision D28. The one certain closed-class label error of the pilot 3 sample: "Canalizações Rui Pereira" as one ORGANIZATION
    span. The country pools hold 37 such names; the makers skip them and the builder of the trade firms drops them."""
    owners = {"DE": "Zahnarztpraxis Dr. Vogel", "PT": "Canalizações Rui Pereira", "ES": "Modista Carmen Vidal", "AR": "Carnicería Don Ernesto",
              "MX": "Llantera Don Beto", "BR": "Quitanda Dona Maria", "IT": "Tappezzeria Salvatore Longo"}
    found = 0
    for country in taxonomy.COUNTRY_KEYS:
        given_names, surnames = common.pool_names(POOLS[country])
        of_owners = {name for name in POOLS[country]["company"] if common.names_its_owner(name, given_names, surnames)}
        found += len(of_owners)
        assert owners.get(country, next(iter(of_owners), "")) in of_owners | {""}, country
        context = context_for(random.Random(country), "company_name", country, "prose", "F")
        assert not of_owners & set(common.companies_for(context)) and len(common.companies_for(context)) >= 200, country
        for trade in common.TRADES:
            firms = common.trade_firms(country, trade)
            assert len(firms) >= wide_pools.MIN_TRADE_FIRMS and not any(common.names_its_owner(name, given_names, surnames) for name in firms), (country, trade)
        for _, made in draws("company_name", country, count=300):
            assert not common.names_its_owner(made.value, given_names, surnames), made
    assert 30 <= found <= 45
    given_names, surnames = common.pool_names(POOLS["IT"])
    assert not common.names_its_owner("Polisportiva Don Bosco", given_names, surnames) and not common.names_its_owner("Liceo Alessandro Volta", given_names, surnames)
    assert wide_pools.firm_fault("Explicadora Ana Lopes Centro de Estudos", "PT") == "person" and wide_pools.firm_fault("Oficina Dr. Costa Lda", "PT") == "person"


def test_a_status_of_a_child_who_can_be_adopted_is_no_status_of_an_adult():
    """A reading of round 4: "Régimen de protección: en situación de adoptabilidad" for a resident of a care home of 72 years. The status of
    a child who can be adopted is a status of a minor (ENTRY_AGES), like the status of a ward."""
    for value in ("en situación de adoptabilidad", "in stato di adottabilità", "menor en acogimiento", "pupille de l'État"):
        assert not pooled._of_age("legal_capacity_status", value, 72) and pooled._of_age("legal_capacity_status", value, 12), value
    assert pooled._of_age("legal_capacity_status", "bajo curatela", 72)


# ---------- round 4, the reading of 60 sheets by a fresh reader (results/logs/wide_fix4/sheet-reader-1) ----------

def test_a_person_under_18_has_the_surname_of_the_birth():
    """Sheet reading of round 4: "Cognome alla nascita: Del Grande" for a boy of 5 named Amato; 6 of 40 birth surnames of the plan."""
    rng, formats = random.Random(13), set()
    for layout in ("form", "prose"):
        for _ in range(60):
            adult = context_for(rng, "person_former_name", "IT", layout, rng.choice("FM"))
            person = adult.person
            child = dataclasses.replace(adult, person=makers.Person(person.given, person.family, person.sex, TODAY - datetime.timedelta(days=5 * 365), person.birth_place))
            try:
                formats.add(makers.make("person_former_name", rng, child).format)
            except makers.Unfit:
                formats.add("unfit")
    assert formats == {"mother's maiden name", "unfit"}


def test_a_court_stands_in_a_document_whose_scene_has_one():
    """Sheet reading of round 4: "Tribunal: Tribunal Supremo" on the grant application of a cultural association, with the website of the
    court; on the plan 25 of 118 such documents named a court or a police office."""
    rng, strata = random.Random(14), {}
    for document in ("public_organisation_grant_application", "legal_summons", "immigration_decision_letter"):
        strata[document] = set()
        for _ in range(150):
            sheet = dataclasses.replace(context_for(rng, "public_body_name", "ES", "form", rng.choice("FM")), document_type=document)
            try:
                made = makers.make("public_body_name", rng, sheet)
            except makers.Unfit:
                continue
            strata[document] |= {entry.stratum for entry in pooled._entries("public_body_name", "es", "ES") if entry.value == made.value}
    assert strata["public_organisation_grant_application"] == {"administration"}
    assert "justice_police" in strata["legal_summons"] and "justice_police" in strata["immigration_decision_letter"]


def test_a_document_without_a_person_holds_no_phrase_about_a_person():
    """Sheet reading of round 4: "mora na região Norte do país" and "viajou para o Chade" in a weather report; a country stands only in a
    phrase about a person ("lives in"), so running text of a document type without a person names none."""
    rng = random.Random(15)
    for country, lang in (("BR", "pt"), ("DE", "de"), ("GB", "en")):
        weather = dataclasses.replace(context_for(rng, "country", country, "prose", "F"), document_type="media_weather_or_listing")
        with pytest.raises(makers.Unfit):
            makers.make("country", rng, weather)
        for _ in range(40):
            try:
                made = makers.make("region_or_state", rng, dataclasses.replace(context_for(rng, "region_or_state", country, "prose", "F"),
                                                                                document_type="media_weather_or_listing"))
            except makers.Unfit:
                continue
            assert made.text == made.value, made
        note = dataclasses.replace(context_for(rng, "country", country, "prose", "F"), document_type="nonprofit_case_note")
        assert makers.make("country", rng, note).text != makers.make("country", rng, note).value


def test_a_phrase_with_a_word_of_another_document_is_not_used():
    """Sheet reading of round 4: "Patient, männlich" on the data page of a passport."""
    rng = random.Random(16)
    texts = {"immigration_passport_scan": set(), "health_scanned_note": set()}
    for document, found in texts.items():
        for _ in range(300):
            sheet = dataclasses.replace(context_for(rng, "gender_or_sex", "CH_DE", "ocr_scan", rng.choice("FM")), document_type=document)
            found.add(makers.make("gender_or_sex", rng, sheet).text)
    assert not any("atient" in text for text in texts["immigration_passport_scan"]) and any("atient" in text for text in texts["health_scanned_note"])


def test_a_document_of_the_united_states_names_no_drug_by_its_name_of_other_countries():
    """Sheet reading of round 4: salbutamol on a prescription of a doctor in the United States, where the drug is albuterol."""
    rng = random.Random(17)
    names = {country: {makers.make("medication_name", rng, context_for(rng, "medication_name", country, "form", rng.choice("FM"))).value for _ in range(900)}
             for country in ("US", "GB")}
    assert not any(common.NOT_IN_THE_US.search(name) for name in names["US"]) and any(common.NOT_IN_THE_US.search(name) for name in names["GB"])
    assert common.drug_of_country("salbutamol", "GB") and not common.drug_of_country("Salbutamol 100 mcg", "US") and common.drug_of_country("albuterol", "US")


def test_a_form_that_always_holds_the_dose_names_a_drug_with_a_known_dose():
    """A prescription holds the drug and its dose in two fields (the drug stands once): the dose of the drug must be one that can be
    written without the name of the drug."""
    rng = random.Random(18)
    names = {}
    for document in ("pharmacy_prescription", "health_intake_form"):
        names[document] = set()
        for _ in range(300):
            sheet = dataclasses.replace(context_for(rng, "medication_name", "GB", "form", rng.choice("FM")), document_type=document)
            names[document].add(makers.make("medication_name", rng, sheet).value)
    assert len(names["pharmacy_prescription"]) >= 15 and all(pooled.contact.has_known_dose(name) for name in names["pharmacy_prescription"])
    assert not all(pooled.contact.has_known_dose(name) for name in names["health_intake_form"])


def test_an_iso_20022_file_holds_the_country_as_two_letters():
    """Reading of the plan after the fixes of round 4: <Ctry>Schweiz in a payment file; the element holds the code of ISO 3166."""
    rng = random.Random(19)
    for country, code in (("CH_DE", "CH"), ("QC", "CA"), ("DE", "DE"), ("BR", "BR")):
        sheet = dataclasses.replace(context_for(rng, "country", country, "xml", "F"), document_type="banking_iso20022_file")
        assert {makers.make("country", rng, sheet).value for _ in range(30)} == {code}
        form = dataclasses.replace(sheet, layout="form", document_type="banking_kyc_form")
        assert code not in {makers.make("country", rng, form).value for _ in range(60)}



# ---- label space v2 (build round 5, package pools-health): the lists and the makers of the new kinds ----

YES_OR_NO = re.compile(r"(?:yes|no|none|never|oui|non|aucune?|jamais|sí|si|ningun[oa]?|nunca|ja|nein|keine?|nie|sì|nessun[oa]?|mai|sim|não|nenhum[a]?)", re.IGNORECASE)
RELATION_NOUN = re.compile(
    r"\b(?:mother|father|sister|brother|parents?|grand\w+|mère|père|sœur|frère|madre|padre|hermana|hermano|mutter|vater|schwester|bruder|sorella|fratello|mãe|pai|"
    r"irmã|irmão|family|familiaux|familiares|familien\w*|familiare|familiarità|FHx|ATCD)\b", re.IGNORECASE)
FROZEN_ADDICTION = json.loads((pooled.WIDE_POOLS.parent / "remap" / "v1_strata.json").read_text())["addiction"]  # the copy that wide_remap reads


def saved_entries(scope: str, list_id: str) -> list[dict]:
    return json.loads(pooled.scope_file(scope).read_text())["lists"][list_id]["entries"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_substance_use_span_is_never_only_yes_or_no(language):
    """Class text of SUBSTANCE_USE: the span holds the substance or the status word ("Smoker: no" has no span on "no")."""
    for list_id in ("tobacco_use", "alcohol_use", "drug_use"):
        entries = saved_entries(language, list_id)
        assert len({entry["stratum"] for entry in entries}) == 3 and len(entries) >= 60, list_id  # 3 strata of 30 to 45 asked entries
        for entry in entries:
            spans = [entry["value"], *(re.search(r"\[(.*)\]", carrier["text"])[1] for carrier in entry["carriers"])]
            assert not any(YES_OR_NO.fullmatch(span.strip()) for span in spans), (list_id, entry)
            assert all(re.search(r"[^\W\d_]{3}", span) for span in spans), (list_id, entry)  # a word, not a number alone


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_addictions_to_a_substance_have_their_own_list(language):
    """Decision D44 and the lead's answer A2: the list of mental_health_condition has no stratum "addiction"; its entries with a substance are
    the list of addiction_or_dependence (SUBSTANCE_USE); an addiction without a substance stays MENTAL_HEALTH."""
    mental, addiction = saved_entries(language, "mental_health_condition"), saved_entries(language, "addiction_or_dependence")
    assert "addiction" not in {entry["stratum"] for entry in mental} and "addiction" not in {stratum.key for stratum in wide_pools.POOL["mental_health_condition"].lang}
    behaviour = {entry["value"] for entry in mental if entry["stratum"] == "behavioural_addiction"}
    # The entries of the v1 list without a substance stay in this stratum. Decision 21 of gate G3 (item C9) asked the short stratum again
    # (7 to 13 entries before): it now also holds 6 to 10 entries that the v1 list did not have, and none of them names a substance.
    frozen, since = set(FROZEN_ADDICTION["behaviour"][language]), {"en": 7, "fr": 6, "es": 8, "de": 10, "it": 7, "pt": 7}
    assert len(behaviour & frozen) >= 7 and len(behaviour - frozen) == since[language] and not behaviour & set(FROZEN_ADDICTION["substance"][language])
    assert not [value for value in behaviour - frozen if wide_pools._mental_health(value, "shorthand") == "substance"]
    values = {entry["value"] for entry in addiction}
    assert len(values) >= 20 and not values & set(FROZEN_ADDICTION["behaviour"][language])
    from_the_stratum = values & set(FROZEN_ADDICTION["substance"][language])
    assert len(from_the_stratum) >= 0.75 * len(values)  # the others: a substance word in another stratum of the v1 list ("alcoholismo", "Junkie")
    assert all(wide_pools._mental_health(value, "shorthand") == "substance" for value in values - from_the_stratum), values - from_the_stratum
    assert not any(wide_pools._mental_health(entry["value"], entry["stratum"]) for entry in mental)  # no substance, sleep or mood word is left


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_borders_of_the_health_lists(language):
    """Decision D44: a term of the fixed mental-health list is no entry of the lists of diagnoses, disabilities, reproductive states and care
    services; psychotherapy and an addiction service have their lists; an abortion, a contraception method, a sick leave and a maternity leave
    are no entry of the v1 lists that held them."""
    for list_id in ("diagnosis_or_condition", "disability_or_impairment", "pregnancy_or_reproductive_status", "therapy_or_care_service"):
        assert not [entry["value"] for entry in saved_entries(language, list_id) if wide_kinds.is_mental_health_term(entry["value"])], list_id
    assert not [entry["value"] for entry in saved_entries(language, "therapy_or_care_service") if wide_pools._care_service(entry["value"], entry["stratum"])]
    assert not [entry["value"] for entry in saved_entries(language, "pregnancy_or_reproductive_status") if wide_pools._reproductive(entry["value"], "")]
    for scope in (language, *taxonomy.LANGUAGE_COUNTRIES[language]):
        assert not [entry["value"] for entry in saved_entries(scope, "employment_status") if wide_pools._at_work(entry["value"], "")], scope
    care = {entry["value"]: wide_kinds.mental_health_kind(entry["value"]) for entry in saved_entries(language, "psychotherapy_or_psychiatric_care")}
    assert len(care) >= 60 and sum(kind is not None for kind in care.values()) >= 0.4 * len(care)  # the fixed list knows many of them
    self_harm = [entry["value"] for entry in saved_entries(language, "self_harm_or_suicidality")]
    assert len(self_harm) >= 40 and sum(bool(wide_kinds.SELF_HARM.search(wide_kinds.without_accents(value))) for value in self_harm) >= 0.6 * len(self_harm)
    assert not [value for value in self_harm if wide_pools._self_harm(value, "")]  # no word that excludes the fact, no detail of a method
    assert wide_pools._mental_health("Schlafstörungen", "states") == wide_pools._mental_health("maladie d'Alzheimer", "age_rare") == "not_mental_health"
    assert wide_pools._mental_health("depressed", "states") == "mood_word" and wide_pools._mental_health("SAD", "shorthand") == ""
    assert wide_pools._mental_health("Alzheimer-Demenz", "age_rare") == "" and wide_pools._mental_health("ludopatía", "behavioural_addiction") == ""
    assert wide_pools._not_mental_health("respiratory depression", "") == "" and wide_pools._not_mental_health("dyslexia", "") == "mental_health"
    assert wide_pools._care_service("cardiac rehab", "") == "" and wide_pools._care_service("terapia ormonale sostitutiva", "") == ""
    assert wide_pools._care_service("Suchtberatung", "") == "substance" and wide_pools._care_service("psychiatrie", "") == "mental_health"
    assert wide_pools._reproductive("infertility", "") == "" and wide_pools._reproductive("fausse couche", "") == wide_pools._reproductive("IUD", "") == "own_list"
    assert wide_pools._at_work("on parental leave", "") == "" and wide_pools._at_work("krankgeschrieben", "") == wide_pools._at_work("Mutterschutz", "") == "health_fact"


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_genetic_lists_are_the_strata_of_the_v1_list(language):
    """S02: variants in HGVS form, karyotypes and carrier statuses have entity types of their own; genetic_finding keeps the SNP genotypes and
    holds the genetic facts in other words."""
    assert {entry["stratum"] for entry in saved_entries(language, "genetic_finding")} == {"snp", "in_words"}
    assert all(re.search(r"\b[cgmnp]\.\S", entry["value"]) and entry["format"] == "variant in HGVS form" for entry in saved_entries(language, "gene_variant_hgvs"))
    assert all(entry["format"] == "karyotype finding" for entry in saved_entries(language, "karyotype"))
    assert all(re.search(wide_pools.GENETIC_WORD, entry["value"]) for entry in saved_entries(language, "genetic_finding") if entry["stratum"] == "in_words")
    sizes = {list_id: len(saved_entries(language, list_id)) for list_id in ("gene_variant_hgvs", "karyotype", "carrier_or_predisposition_status", "kinship_test_result")}
    assert min(sizes.values()) >= 20, sizes


def test_a_list_without_field_labels_is_not_served(monkeypatch):
    """Rule C11: a list that is newer than the label run of the builder has entries and no field labels. Its entity type is not served
    until the labels are there, and no maker raises."""
    read_lists, read_type_labels = pooled._lists, common._type_labels

    def without_labels(scope: str) -> dict:
        saved = read_lists(scope)
        if scope not in LANGUAGES:
            return saved
        labels = {label_id: found for label_id, found in saved[wide_pools.FIELD_LABELS]["labels"].items() if label_id.split("/")[0] not in NEW_TYPES}
        return {**saved, wide_pools.FIELD_LABELS: {**saved[wide_pools.FIELD_LABELS], "labels": labels}}

    monkeypatch.setattr(pooled, "_lists", without_labels)
    monkeypatch.setattr(common, "_type_labels", lambda lang: {type_id: found for type_id, found in read_type_labels(lang).items() if type_id not in NEW_TYPES})
    clear_label_caches()
    try:
        assert not any(makers.serves(type_id, country, LANGUAGE_OF[country]) for type_id in NEW_TYPES for country in taxonomy.COUNTRY_KEYS)
        assert makers.serves("diagnosis_or_condition", "FR", "fr") and makers.serves("union_or_party_name", "DE", "de")
        with pytest.raises(ValueError, match="not served"):
            makers.make("tobacco_use", random.Random(1), context_for(random.Random(1), "tobacco_use", "US", "form", "F"))
    finally:
        monkeypatch.undo()
        clear_label_caches()


def test_the_relation_noun_of_a_family_history_is_outside_the_span():
    """M02: the disease of the relative is the span. A phrase that names a mother carries no disease of men."""
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):
        language = LANGUAGE_OF[country]
        conditions = {entry.value for entry in pooled._entries("diagnosis_or_condition", language, country) if entry.stratum in pooled.FAMILY_HISTORY_STRATA}
        with_relation = 0
        for context, made in draws("family_history_condition", country, count=240):
            assert made.value in conditions and not RELATION_NOUN.search(made.value), made
            assert taxonomy.ENTITY["family_history_condition"].label_class == "HEALTH_CONDITION" and not made.parts
            if not structured(context):
                assert RELATION_NOUN.search(made.cue) and made.cue in made.text and made.value not in made.cue, made
                with_relation += 1
                relative = "F" if re.search(r"mother|sister|mère|madre|hermana|mutter|sorella|mãe|irmã", made.cue, re.IGNORECASE) else \
                           "M" if re.search(r"father|brother|père|padre|vater|pai\b", made.cue, re.IGNORECASE) else pooled.ANY
                assert relative in (pooled.ANY, pooled._relatives_with(made.value)) or pooled._relatives_with(made.value) == pooled.ANY, made
        assert with_relation == 80
    assert pooled._relatives_with("prostate cancer") == "M" and pooled._relatives_with("asthma") == pooled.ANY
    assert pooled._relatives_with("cancer du sein") == pooled._relatives_with("Eierstockkrebs") == pooled._relatives_with("endometriosis") == "F"


def test_a_membership_puts_the_span_on_the_body_with_the_class_of_the_category():
    """M09: a self-help group for a substance problem of which the person is a member is a SUBSTANCE_USE span, a religious community of which
    the person is a member a RELIGION span. The body is the span; the membership word stays outside."""
    for type_id, list_id, label_class in (("self_help_group_membership", "self_help_group_membership", "SUBSTANCE_USE"),
                                          ("religious_membership", "religious_community_name", "RELIGION")):
        for country in ("GB", "QC", "MX", "AT", "IT", "PT"):
            names = {entry.value for entry in pooled._entries(list_id, LANGUAGE_OF[country], country)}
            for context, made in draws(type_id, country, count=120):
                (part,) = makers.pieces(type_id, made)
                assert part.label_class == label_class and made.text[part.start:part.end] == made.value, made
                assert made.value in names or type_id == "religious_membership", made  # a town hall is the only name that _at_home rewrites
                assert made.cue and made.text != made.value, made  # placed: in a membership phrase or under a field label
                if not structured(context):
                    assert re.search(r"memb|miemb|mitglied|appart|pertenec|pertence|attends|goes to|belongs|particip|asiste|besucht|frequenta", made.cue, re.IGNORECASE), made
    assert not wide_pools.POOL["self_help_group_membership"].lang and wide_pools.POOL["self_help_group_membership"].kind == "plain"


def test_the_new_health_facts_fit_the_age_and_the_sex_of_the_person():
    rng = random.Random(12)
    for type_id in ("abortion_or_miscarriage",):
        man = context_for(rng, type_id, "FR", "prose", "M")
        with pytest.raises(makers.Unfit):
            makers.make(type_id, rng, man)
    for context, made in draws("contraception_or_fertility_treatment", "ES"):
        other = pooled.ENTRY_SEXES["contraception_or_fertility_treatment"]["M" if context.person.sex == "F" else "F"]
        assert not other.search(made.value) and 15 <= common.age_in_years(context) <= 52, (context.person.sex, made)
    assert all(3 <= common.age_in_years(context) for context, _ in draws("special_needs_plan_or_accommodation", "GB", count=60))
    child = makers.Context("en", "GB", "prose", makers.Person("Mia", "Keller", "F", datetime.date(2016, 5, 1), POOLS["GB"]["place"][0]), POOLS["GB"], TODAY)
    for type_id in ("tobacco_use", "alcohol_use", "drug_use", "sick_leave_or_work_incapacity", "self_help_group_membership", "care_directive_or_donor_status"):
        with pytest.raises(makers.Unfit):
            makers.make(type_id, rng, child)
    assert makers.make("psychotherapy_or_psychiatric_care", rng, child).value and makers.make("disability_degree_or_care_level", rng, child).value


# ---- the fix round of wave 2 (review of 2026-11-26, results/logs/v2_build/review2-health) ----

# The pairs of lists that a border of decision D44 or a class text separates: (list, list of another class). No value stands in both, in the
# list of the language or in the list of one of its countries. The pairs of the lead's decisions of gate G2 (B9, B11, benefit names): a
# contraception method, an abortion and a fertility treatment against the lists of procedures, devices and drugs (49 values stood in both); a
# suicide and a dementia as a cause of death (12); a named benefit as an employment status or as a public body (10).
BORDERS = (
    ("contraception_or_fertility_treatment", "medical_device_or_implant"), ("contraception_or_fertility_treatment", "procedure_or_surgery"),
    ("contraception_or_fertility_treatment", "medication_name"), ("abortion_or_miscarriage", "procedure_or_surgery"),
    ("cause_of_death", "self_harm_or_suicidality"), ("cause_of_death", "mental_health_condition"),
    ("benefit_received", "employment_status"), ("benefit_received", "public_body_name"),
    # wave 3: the lists of CRIMINAL_RECORD against the lists of immigration statuses (an order to leave the country, a victim of trafficking), of
    # psychiatric care (a treatment by order) and of legal capacity
    *((list_id, "immigration_status") for list_id in LEGAL_LISTED), ("security_or_supervision_measure", "psychotherapy_or_psychiatric_care"),
    ("protected_witness_or_informant_status", "legal_capacity_status"), ("administrative_sanction_or_proceeding", "employment_status"),
    # review of wave 3: a default at a bank and a personal insolvency (INCOME) stood among the sanctions and the flags (liquidation judiciaire,
    # interdiction bancaire, Warnliste, blacklisted), and "excess alcohol" among the traffic offences and the alcohol use
    *((list_id, "payment_default_status") for list_id in LEGAL_LISTED), ("traffic_offence_or_driving_ban", "alcohol_use"),
    ("psychotherapy_or_psychiatric_care", "therapy_or_care_service"), ("psychotherapy_or_psychiatric_care", "substance_use_treatment"),
    ("psychotherapy_or_psychiatric_care", "occupation_or_job_title"), ("substance_use_treatment", "therapy_or_care_service"),
    ("mental_health_condition", "disability_or_impairment"), ("mental_health_condition", "disability_degree_or_care_level"),
    ("mental_health_condition", "diagnosis_or_condition"), ("mental_health_condition", "addiction_or_dependence"),
    ("benefit_received", "disability_degree_or_care_level"), ("benefit_received", "administrative_health_status"),
    ("benefit_received", "sick_leave_or_work_incapacity"), ("benefit_received", "special_needs_plan_or_accommodation"),
    ("employment_status", "sick_leave_or_work_incapacity"), ("employment_status", "disability_degree_or_care_level"),
    ("employment_status", "administrative_health_status"), ("employment_status", "disability_or_impairment"),
    ("karyotype", "disability_or_impairment"), ("karyotype", "diagnosis_or_condition"),
    ("therapy_or_care_service", "disability_degree_or_care_level"), ("therapy_or_care_service", "administrative_health_status"),
)


def folded(value: str) -> str:
    return re.sub(r"[\s\-–'’./]+", " ", wide_kinds.without_accents(value).casefold()).strip()


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_value_stands_on_both_sides_of_a_border(language):
    """Review of wave 2: 65 values stood in the lists of psychotherapy (MENTAL_HEALTH) and of other therapies (MEDICAL_PROCEDURE), 62 benefit
    names in a health list and in the list of benefits (INCOME), 38 syndromes in the list of karyotypes (GENETIC_DATA)."""
    assert all(taxonomy.ENTITY[one].label_class != taxonomy.ENTITY[other].label_class for one, other in BORDERS)
    shared = {}
    for country in taxonomy.LANGUAGE_COUNTRIES[language]:
        values = {list_id: {folded(entry["value"]) for scope in (language, country)
                            for entry in json.loads(pooled.scope_file(scope).read_text())["lists"].get(list_id, {"entries": ()})["entries"]}
                  for list_id in {list_id for pair in BORDERS for list_id in pair}}
        shared |= {(one, other, country): sorted(values[one] & values[other]) for one, other in BORDERS if values[one] & values[other]}
    assert not shared


def test_the_checks_of_the_fix_round_hold_the_borders():
    """Each example stood in a list on 2026-11-26."""
    care, psychiatric = wide_pools._care_service, wide_pools._psychiatric_care
    assert care("CBT", "") == care("family therapy", "") == care("psychanalyse", "") == care("consulta de psicología", "") == care("CSM", "") == "mental_health"
    assert care("substance misuse programme", "") == care("inpatient rehab", "") == care("centro antifumo", "") == care("Ser.D.", "") == "substance"
    assert care("cardiac rehab", "") == care("pulmonary rehabilitation", "") == care("neuropsychologie", "") == care("physiotherapy", "") == ""
    assert psychiatric("CAPS AD", "official") == "" and psychiatric("Suchtberatung", "official") == psychiatric("comunità terapeutica", "") == "substance"
    for value in ("Ergotherapie", "terapia ocupacional", "betreutes Wohnen", "Tagesklinik", "Psychiater", "psychiatre", "therapy", "counselling", "art therapy"):
        assert psychiatric(value, "") == "not_psychiatric", value
    assert psychiatric("psychiatrische Tagesklinik", "") == psychiatric("grief counselling", "") == psychiatric("Kinder- und Jugendpsychiatrie", "") == ""
    degree, status = wide_pools._degree, wide_pools._administrative
    for value in ("Personal Independence Payment", "Attendance Allowance", "rente AI entière", "Hilflosenentschädigung leichten Grades", "auxílio-doença",
                  "pensione di inabilità", "ODSP recipient", "BPC", "IV-Rentnerin"):
        assert degree(value, "official") == "benefit", value
    for value in ("Level 3 autism", "discapacidad intelectual", "discapacidad psicosocial", "déficience intellectuelle légère"):
        assert degree(value, "official") == "mental_health", value
    for value in ("GdB 50", "Pflegegrad 3", "RQTH", "invalidità civile 75%", "Blue Badge holder", "NDIS participant", "Home Care Package Level 3"):
        assert degree(value, "official") == "", value
    assert status("Medicaid", "official") == status("statut BIM", "official") == status("Ergänzungsleistungen", "official") == status("Illness Benefit", "") == "benefit"
    assert status("licencia por maternidad", "official") == status("Mutterschutz", "official") == "maternity"
    assert status("Befreiung von der Zuzahlung", "official") == status("ALD 30", "official") == status("esenzione 048", "official") == status("fit for work", "fitness") == ""
    mental = wide_pools._not_mental_health
    for value in ("learning disabled", "mentally handicapped", "handicap psychique", "geistig behindert", "lernbehindert", "Borderline-Störung",
                  "disabile intellettiva", "disturbo post-traumatico da stress", "síndrome do pânico", "stresse pós-traumático", "developmental coordination disorder"):
        assert mental(value, "") == "mental_health", value
    assert mental("developmentally delayed", "") == mental("traumatic brain injury", "") == mental("pancreatitis", "") == mental("wheelchair user", "") == ""
    genetic = wide_pools._genetic
    assert genetic("sindrome di Williams", "karyotype") == genetic("Klinefelter-Syndrom", "karyotype") == "diagnosis"
    assert genetic("47,XXY", "karyotype") == genetic("trisomie 21", "karyotype") == genetic("délétion 22q11.2", "karyotype") == ""
    assert genetic("HER2 positiv", "gene_status") == genetic("KRAS mutado", "gene_status") == "tumour_marker" and genetic("BRCA2-Mutation", "gene_status") == ""
    assert wide_pools._kinship("père biologique", "") == wide_pools._kinship("Halbgeschwister", "") == "no_result"
    assert wide_pools._kinship("paternité exclue", "") == wide_pools._kinship("paternity not excluded", "") == wide_pools._kinship("paternidade 99,99%", "") == ""
    assert wide_pools._kinship("not the biological father", "") == "free_negation"  # the lead's decision of gate G2: before, the check kept it"
    assert wide_pools._use("tabagisme passif", "status") == "not_a_use"
    assert wide_pools._at_work("unable to work", "") == wide_pools._at_work("de baja", "") == wide_pools._at_work("rentier AI", "") == "health_fact"
    assert wide_pools._at_work("Mutterschaftsurlaub", "") == wide_pools._at_work("disabled", "") == "health_fact" and wide_pools._at_work("disabled veteran", "") == ""


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_new_lists_hold_no_entry_of_another_class_or_type(language):
    """Review of wave 2: a benefit and a card without a health fact in the lists of disability degrees and of administrative statuses, a named
    hospital and an addiction service in the list of psychiatric care, a syndrome in the list of karyotypes, a tumour marker in the list of
    carrier statuses, a kinship without a result."""
    for country in taxonomy.LANGUAGE_COUNTRIES[language]:
        for list_id in ("disability_degree_or_care_level", "administrative_health_status"):
            entries = saved_entries(country, list_id)
            assert entries and not [entry["value"] for entry in entries if wide_pools.BENEFIT_WORD.search(entry["value"])], (country, list_id)
        official = [entry["value"] for entry in saved_entries(country, "psychotherapy_or_psychiatric_care")]
        assert not [value for value in official if re.search(r"^(?:Hospital|Instituto|Psychiatrische Universitätsklinik) |\b(?:Act|Tribunal|loi)\b", value)], country
    assert not [entry["value"] for entry in saved_entries(language, "karyotype") if wide_pools.SYNDROME_WORD.search(entry["value"])]
    assert not [entry["value"] for entry in saved_entries(language, "carrier_or_predisposition_status") if wide_pools.TUMOUR_MARKER.search(entry["value"])]
    assert not [entry["value"] for entry in saved_entries(language, "kinship_test_result") if wide_pools._kinship(entry["value"], "")]
    assert not [entry["value"] for entry in saved_entries(language, "psychotherapy_or_psychiatric_care") if wide_pools._psychiatric_care(entry["value"], entry["stratum"])]
    assert not [entry["value"] for entry in saved_entries(language, "disability_or_impairment") if wide_pools._not_mental_health(entry["value"], "")]


# (entity type, country, entry, a label of the other half of its list that stood over it, a label of its own half)
OTHER_HALF = [
    ("contraception_or_fertility_treatment", "US", "frozen embryo transfer", "Contraception", "Fertility treatment"),
    ("contraception_or_fertility_treatment", "BR", "vasectomia", "Tratamento de fertilidade", "Método contraceptivo"),
    ("care_directive_or_donor_status", "DE", "Patientenverfügung", "Organspendeausweis", "Vorsorgeverfügung"),
    ("care_directive_or_donor_status", "GB", "organ donation", "Resuscitation status", "Organ donor status"),
    ("gender_affirming_care", "FR", "vaginoplastie", "Hormonothérapie", "Parcours de transition"),
    ("sti_or_hiv_status", "ES", "sífilis tratada", "Resultado de VIH", "Infección de transmisión sexual"),
    ("sti_or_hiv_status", "DE", "Feigwarzen", "HIV-Status", "Geschlechtskrankheit"),  # an entry of the stratum "hiv" that names another infection
    ("psychotherapy_or_psychiatric_care", "ES", "ingreso involuntario", "Psicoterapia", "Atención psiquiátrica"),
    ("abortion_or_miscarriage", "FR", "fausses couches à répétition", "Interruption de grossesse", "Fausse couche"),
    ("self_harm_or_suicidality", "FR", "idées suicidaires", "Automutilation", "Risque suicidaire"),
    ("administrative_health_status", "ES", "apto con limitaciones", "Exención", "Aptitud laboral"),
    ("disability_degree_or_care_level", "ES", "minusválido", "Grado de dependencia", "Situación de discapacidad"),
    # wave 3 (review): a union of states under the label of a continent, a continent under the label of a union, a suspect under the label of a list
    ("supranational_area", "US", "European Union", "Continent", "Economic area"),
    ("supranational_area", "DE", "Europa", "Wirtschaftsraum", "Kontinent"),
    ("supranational_area", "BR", "Mercosul", "Continente", "Região do mundo"),
    ("suspicion_or_watchlist_flag", "GB", "prime suspect", "Watchlist status", "Suspicion flag"),
    ("suspicion_or_watchlist_flag", "ES", "sospechoso", "Marca de vigilancia", "Situación de sospecha"),
]


@pytest.mark.parametrize("type_id, country, value, wrong, right", OTHER_HALF)
def test_a_label_of_one_half_of_a_list_carries_no_entry_of_the_other_half(type_id, country, value, wrong, right):
    """Review of wave 2: one label id serves a list of two unlike halves, and 21% to 54% of the form draws of five types stood under a label of
    the other half ("Contraception: frozen embryo transfer", "Organspendeausweis: Patientenverfügung", "Hormonothérapie: vaginoplastie")."""
    language = LANGUAGE_OF[country]
    all_labels = json.loads(pooled.scope_file(language).read_text())["lists"][wide_pools.FIELD_LABELS]["labels"][type_id]
    assert wrong in all_labels and right in all_labels  # the labels of the label run: the test says nothing when they change
    entry = next(entry for entry in pooled._found(type_id, language, country) if entry.value == value)
    labels = pooled._entry_labels(entry, language, country)
    assert right in labels and wrong not in labels, labels
    kinds = pooled.ENTRY_KINDS[type_id]
    for context, made in draws(type_id, country, count=120, layouts=FIELD_LAYOUTS):
        named = {kind for kind, words in kinds.items() if words.search(made.cue)}
        drawn = next(entry for entry in pooled._found(type_id, language, country) if entry.value == made.value)
        shown = {kind for kind, words in kinds.items() if words.search(made.value)} or pooled.ENTRY_STRATUM_KINDS.get(type_id, {}).get(drawn.stratum, frozenset())
        assert context.english_keys or named <= shown, (made.cue, made.value)


def test_the_years_of_a_tobacco_value_fit_the_age_of_the_person():
    """Review of wave 2: 129 of 2,400 tobacco values of persons of 14 to 19 years held more years of smoking than the person can have ("heavy
    smoker with 40 pack-years" at 17)."""
    assert pooled._smoked_since("smoker for 20 years", 34) and not pooled._smoked_since("smoker for 20 years", 33)
    assert not pooled._smoked_since("heavy smoker with 40 pack-years", 17) and not pooled._smoked_since("fumeur à 30 paquets-année", 19)
    assert not pooled._smoked_since("seit 15 Jahren Raucher", 20) and pooled._smoked_since("20 cigarettes a day", 15) and pooled._smoked_since("non-smoker", 14)
    rng = random.Random(4)
    for country in ("US", "FR", "ES", "DE", "IT", "BR"):
        stated = [entry.value for entry in pooled._found("tobacco_use", LANGUAGE_OF[country], country) if pooled.SMOKING_YEARS.search(entry.value)]
        assert stated, country  # the lists hold such values
        for index in range(300):
            pools, age = POOLS[country], 14 + index % 8
            person = makers.Person(rng.choice(pools["given_female"]), rng.choice(pools["surname"]), "F", TODAY - datetime.timedelta(days=age * 366 + 30),
                                   rng.choice(pools["place"]))
            made = makers.make("tobacco_use", rng, makers.Context(LANGUAGE_OF[country], country, LAYOUTS[index % len(LAYOUTS)], person, pools, TODAY))
            years = [int(years) for years in pooled.SMOKING_YEARS.findall(made.value)]
            assert all(count + pooled.TEENAGER <= age for count in years), (age, made)
    old = [made.value for _, made in draws("tobacco_use", "US", count=600) if pooled.SMOKING_YEARS.search(made.value)]
    assert old  # an older person still gets them


def test_a_family_history_names_a_disease_and_no_everyday_complaint():
    """Review of wave 2: 117 of 2,400 draws were a minor complaint of the strata of the nerves, the senses and the digestive system ("family
    history of sciatica", "acouphènes", "hemorroides (padre)")."""
    assert pooled.FAMILY_HISTORY_STRATA == {"cardio_metabolic", "cancer_blood"}
    for country in ("GB", "FR", "ES"):
        diseases = {entry.value for entry in pooled._entries("diagnosis_or_condition", LANGUAGE_OF[country], country) if entry.stratum in pooled.FAMILY_HISTORY_STRATA}
        complaints = {entry.value for entry in pooled._entries("diagnosis_or_condition", LANGUAGE_OF[country], country)
                      if entry.stratum in ("neuro_senses", "digestive_urogenital", "symptoms")} - diseases
        assert len(complaints) > 60 and not complaints & {made.value for _, made in draws("family_history_condition", country, count=240)}


# ---- build round 5, wave 3 (package pools-places): the border of REGION_OR_COUNTRY and LOCATION, addresses without a postal code, birth cues ----

@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_the_region_list_holds_the_first_level_only(country):
    """Decision S05. Before, the pool of region_or_state held 101 départements for France and the counties of Great Britain and Ireland, the
    provinces of Spain and of Belgium and the regions of Québec, all with the class REGION_OR_COUNTRY."""
    language = LANGUAGE_OF[country]
    regions = pooled._found("region_or_state", language, country)
    assert regions and all(gazetteer.region_of(entry.value, country) and entry.phrases for entry in regions), country
    assert {entry.stratum for entry in regions} == set(pooled.REGION_LABELS[country])  # every stratum has the labels of its level
    below = pooled._region_level(language, country)
    assert not any(gazetteer.region_of(name, country) for name in below) and not set(below) & {entry.value for entry in regions}
    assert (pooled.REGION_LEVEL in pooled.DISTRICT_LABELS[country]) == any(place["region"] in below for place in common._links(country)[0].values())
    assert taxonomy.ENTITY["region_or_state"].label_class == "REGION_OR_COUNTRY" and taxonomy.ENTITY["district_or_county"].label_class == "LOCATION"
    made = {value.value for _, value in draws("region_or_state", country)}
    assert made <= {entry.value for entry in regions} and not made & set(below), country
    for label in (label for labels in pooled.REGION_LABELS[country].values() for label in labels):  # the label shows the class
        assert label not in pooled.DISTRICT_LABELS[country].get(pooled.REGION_LEVEL, ()) + pooled.DISTRICT_LABELS[country].get(pooled.COUNTY, ()), (country, label)


def test_a_departement_and_a_county_are_districts():
    below = {country: pooled._region_level(LANGUAGE_OF[country], country) for country in BELOW_FIRST_LEVEL}
    assert len(below["FR"]) >= 96 and {"Ain", "Finistère", "Haute-Savoie"} <= set(below["FR"]) and {"Kent", "Essex", "Greater Manchester"} <= set(below["GB"])
    assert {"Sevilla", "Barcelona"} <= set(below["ES"]) and "Montérégie" in below["QC"] and "Hainaut" in below["BE"] and "Kerry" in below["IE"]
    assert not {"Bretagne", "Scotland", "Cataluña", "Wallonie", "Munster"} & {name for names in below.values() for name in names}
    assert {entry.value for entry in pooled._found("region_or_state", "fr", "QC")} == {"Québec"}  # the names of the gazetteer; the carriers of a model call
    labels = {"FR": "Département", "GB": "County", "ES": "Provincia", "BE": "Province", "QC": "Région", "IE": "County"}
    for country, label in labels.items():
        level = [(context, made) for context, made in draws("district_or_county", country) if made.format == pooled.REGION_LEVEL]
        assert len(level) > 60 and all(common.home(context).area.region in below[country] for context, _ in level), country
        for context, made in level:  # the unit of the home, never of another town; without its head word under a label that is the head word
            region = common.home(context).area.region
            assert made.value in (region, pooled._under_head_word(region, pooled.DISTRICT_LABELS[country][pooled.REGION_LEVEL])), made
            assert made.cue.startswith(label) if structured(context) else made.text == made.value or made.cue, made
            assert structured(context) or made.text != made.value or len(made.value) >= taxonomy.MIN_FREE_MATCH_LENGTH, made  # "Ain", "Lot", "Kent": in a phrase
            assert structured(context) or not pooled.ELSEWHERE_PHRASE.search(made.text), made
    assert "Distrito" not in {made.cue for _, made in draws("district_or_county", "PT")}  # a Portuguese distrito is a first-level region
    assert wide_pools.COUNTY_LEVELS["PT"] is None and not any(link["county"] for link in common._links("PT")[0].values())


def test_the_checks_of_the_place_lists_know_the_country():
    region, district, codes = (wide_pools.POOL[list_id] for list_id in ("region_or_state", "district_or_county", CODE_TYPE))
    assert wide_pools.list_fault(region, "Finistère", "names", "FR") == wide_pools.list_fault(region, "Kent", "names", "GB") == "below_first_level"
    assert not wide_pools.list_fault(region, "Bretagne", "further_names", "FR") and not wide_pools.list_fault(region, "Bern", "names", "CH_DE")  # a tie name of the gazetteer
    assert wide_pools.list_fault(district, "Bretagne", wide_pools.REGION_LEVEL_STRATUM, "FR") == "first_level"
    assert not wide_pools.list_fault(district, "Finistère", wide_pools.REGION_LEVEL_STRATUM, "FR") and not wide_pools.list_fault(district, "Centro", "quarter", "PT")
    assert wide_pools.list_fault(district, "calle {n}", "quarter", "ES") == "slot"
    assert wide_pools.list_fault(codes, "Ohio", "codes", "US") == "shape" and not wide_pools.list_fault(codes, "NSW", "codes", "AU")
    assert {stratum.key for stratum in region.country} == {"names", "further_names"} and not wide_pools.POOL["country"].lang[-1].field_only
    for country in taxonomy.COUNTRY_KEYS:  # the place links read the regions of a home from both lists: a recheck changes nothing
        record = wide_pools.read_scope(country)["lists"][common.PLACE_LINKS]
        assert {place["region"] for place in record["places"]} <= set(wide_pools.region_names(country)), country
        assert wide_pools.checked_links(country, record["prompts"])["places"] == record["places"], country
    assert wide_pools.link_level("FR") == "Département" and wide_pools.link_level("US") == "State" and wide_pools.link_level("GB") == "County"


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_a_region_code_is_made_only_on_field_and_cell_layouts(country):
    """Decision S05: the code of a region or a country stands under a region or a country field label, never in running text."""
    assert taxonomy.ENTITY[CODE_TYPE].label_class == "REGION_OR_COUNTRY" and taxonomy.ENTITY[CODE_TYPE].match == "placed_occurrence"
    rng = random.Random(f"code {country}")
    for layout in taxonomy.LAYOUTS:
        context = context_for(rng, CODE_TYPE, country, layout, "F")
        if structured(context):
            continue
        with pytest.raises(makers.Unfit):
            makers.make(CODE_TYPE, rng, context)
    language, iso = LANGUAGE_OF[country], common.COUNTRY_NAMES[country][1]
    region_codes = {entry.value for entry in pooled._found(CODE_TYPE, language, country) if entry.stratum == pooled.CODES_STRATUM}
    # Italy: the list holds the codes of the provinces for the place links, and the maker makes none (a province is below the first level)
    assert bool(region_codes) == (country in pooled.REGION_CODE_LABELS or country == "IT") and "IT" not in pooled.REGION_CODE_LABELS
    assert not [entry.value for type_id in ("region_or_state", "country") for entry in pooled._found(type_id, language, country) if not entry.phrases]
    seen = Counter()
    for context, made in draws(CODE_TYPE, country):
        lies, separator = common.home(context).area, pooled.FIELD_SEPARATOR.get(language, ": ")
        assert structured(context) and made.text == f"{made.cue}{separator}{made.value}", made
        if made.format == pooled.ISO_CODE:
            assert made.value == iso and made.cue in makers.labels_in_style(list(pooled._labels("country", language, country)), "words"), made
        else:
            assert made.value == lies.code and made.value in region_codes and made.cue in pooled.REGION_CODE_LABELS[country], made
            assert gazetteer.region_of(lies.region, country) and common.first_level_code(country, lies) == lies.code, made  # the code of a first-level region
        seen[made.format == pooled.ISO_CODE] += 1
    assert seen[True] and (seen[False] > seen[True]) == (country in pooled.REGION_CODE_LABELS), seen


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_a_region_in_running_text_shows_its_level(country):
    """Decision S05, review of wave 3: 104 phrases of 95 region names that are also a town, a country or a plain word held no word of the
    level ("wohnhaft in [Berlin]", "lives in [New York]", "residente em [Lisboa]": the maker of a town writes the same string with the class
    LOCATION), and 8 Spanish regions stood in "vive en la provincia de [Madrid]", which names a province (a district, LOCATION)."""
    language, (first_level, below) = LANGUAGE_OF[country], pooled._level_words(country)
    seen = Counter()
    for context, made in draws("region_or_state", country, count=150, layouts=PROSE_LAYOUTS):
        outside = made.text[:made.start] + " " + made.text[made.end:]
        assert made.text != made.value and not below.search(outside), made
        tie = gazetteer.kind(made.value) != gazetteer.REGION
        seen[tie] += 1
        if tie:
            assert first_level.search(outside) or made.text[:made.start].endswith(pooled.REGION_ARTICLES.get(country, ("\0",))), made
    # the 36 tie names without such a phrase got two each from one model call per country (level_carriers.py of the fix round): 14 states of Mexico
    assert sum(seen.values()) == 150 and (country != "MX" or seen[True] > 30), (country, seen)
    spans = {entry.value: [phrase.text for phrase in entry.phrases] for entry in pooled._found("region_or_state", language, country)}
    assert not [texts for texts in spans.get("Ciudad de México", []) if "estado de" in texts]  # a federal entity, no state


def test_the_phrases_of_a_region_that_is_also_a_town():
    def phrases(country: str, name: str, *carriers: str) -> list[str]:
        """The phrases that a person of the country can have in running text: of these carriers, or of the saved entry of the name."""
        rng = random.Random(f"{country} {name}")
        entry = pooled.Entry(name, "any", "names", "", "region_or_state", True, tuple(pooled._phrase(text, "any") for text in carriers))
        entry = entry if carriers else next(entry for entry in pooled._found("region_or_state", LANGUAGE_OF[country], country) if entry.value == name)
        return sorted({phrase.text for sex in "FM" for phrase in pooled._region_phrases(entry, context_for(rng, "region_or_state", country, "prose", sex))})

    # the carriers of the lists before the fix round: a tie name without a word of the first level had no phrase left
    assert phrases("DE", "Berlin", "wohnhaft in [Berlin]", "zieht von [Berlin] nach Köln") == phrases("US", "New York", "lives in [New York]", "resident of [New York]") == []
    assert phrases("ES", "Madrid", "vive en la provincia de [Madrid]", "residente en [Madrid]") == phrases("MX", "Puebla", "residente en [Puebla]") == []
    assert phrases("ES", "Asturias", "vive en la provincia de [Asturias]", "residente en [Asturias]") == ["residente en Asturias"]  # no tie name
    assert phrases("DE", "Berlin", "wohnhaft in [Berlin]", "lebt im Bundesland [Berlin]", "stammt aus dem Bundesland [Berlin]") == ["lebt im Bundesland Berlin"]
    assert phrases("QC", "Québec", "réside au [Québec]", "habite à [Québec]") == ["réside au Québec"]
    assert phrases("AR", "Córdoba", "residente en la provincia de [Córdoba]", "vive en [Córdoba]") == ["residente en la provincia de Córdoba"]  # the first level there
    # the saved lists: every phrase of a tie name that is used holds the word of its level
    assert phrases("CH_DE", "Bern") == ["lebt im Kanton Bern"] and phrases("AT", "Salzburg") == ["wohnhaft im Bundesland Salzburg"]
    assert phrases("QC", "Québec") == ["réside au Québec"] and phrases("PT", "Aveiro") == ["residente no distrito de Aveiro"]
    assert phrases("US", "New York") and all("state of new york" in text.casefold() for text in phrases("US", "New York"))
    assert phrases("MX", "Puebla") and all("estado de Puebla" in text for text in phrases("MX", "Puebla")) and phrases("MX", "Ciudad de México") == []
    assert phrases("DE", "Berlin") and all("Bundesland Berlin" in text for text in phrases("DE", "Berlin")) and phrases("ES", "Ceuta") == []
    first_level, below = pooled._level_words("ES")
    assert first_level.search("vive en la comunidad autónoma de") and below.search("vive en la provincia de") and not below.search("provincial")
    assert pooled._level_words("PT")[1].search("distrito de") is None and pooled._level_words("FR")[1].search("dans le département de l'")
    lombardia, ohio = common.Area("Lombardia", "MI", (), "provincia di Milano", ()), common.Area("Ohio", "OH", (), "Franklin County", ())
    assert common.first_level_code("IT", lombardia) == "" and common.first_level_code("US", ohio) == "OH"


def test_the_parts_of_a_structured_address_have_the_classes_of_their_fields():
    """The class text of STREET_ADDRESS: in split fields the street is STREET_ADDRESS, the code POSTAL_CODE, the town LOCATION, the region and
    the country REGION_OR_COUNTRY. Item S12 of batch 5, in place of decision 12 of gate G3: the region slot of an Italian address holds the code
    of the province, a unit below the first level, and that code has the class of its slot: REGION_OR_COUNTRY under the code type
    (makers/contact.py; before: a district_or_county, class LOCATION, as the town)."""
    rng, seen, province_codes = random.Random("parts"), Counter(), 0
    for country in ("US", "IT", "DE", "BR"):
        for _ in range(60):
            context = context_for(rng, "address_structured_syntax", country, "json", rng.choice("FM"))
            try:
                made = makers.make("address_structured_syntax", rng, context)
            except makers.Unfit:
                continue
            home = common.home(context)
            for part in made.parts:
                piece = made.text[part.start:part.end]
                seen[part.label_class] += 1
                if part.label_class == "LOCATION":
                    assert piece.casefold() == home.place["city"].casefold() and part.entity_type == "city", made
                if part.label_class == "POSTAL_CODE":
                    assert piece == home.postcode, made
                if part.label_class == "REGION_OR_COUNTRY" and country == "IT" and piece.casefold() == home.place["region"].casefold():
                    assert part.entity_type == CODE_TYPE and wide_pools.PLACE_CODE.fullmatch(home.place["region"]), made
                    province_codes += 1
                elif part.label_class == "REGION_OR_COUNTRY" and country == "IT":  # the country: its name, or its code under the code type
                    assert piece.casefold() in {name.casefold() for name in common.COUNTRY_NAMES["IT"]}, made
    assert set(seen) == {"STREET_ADDRESS", "POSTAL_CODE", "LOCATION", "REGION_OR_COUNTRY"} and province_codes >= 20, (seen, province_codes)


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_areas_larger_than_a_country_are_a_closed_list(language):
    record = wide_pools.read_scope(language)["lists"]["supranational_area"]
    values = {entry["value"] for entry in record["entries"]}
    assert len(values) >= 15 and all(gazetteer.kind(value) == gazetteer.AREA for value in values), language
    assert {"en": {"Europe", "European Union", "EU", "Schengen area", "Benelux", "Mercosur"}, "fr": {"Europe", "Union européenne", "UE", "espace Schengen", "Benelux", "Mercosur"},
            "es": {"Europa", "Unión Europea", "UE", "espacio Schengen", "Benelux", "Mercosur"}, "de": {"Europa", "Europäische Union", "EU", "Schengen-Raum", "Benelux", "Mercosur"},
            "it": {"Europa", "Unione Europea", "UE", "Spazio Schengen", "Benelux", "Mercosur"},
            "pt": {"Europa", "União Europeia", "UE", "espaço Schengen", "Benelux", "Mercosul"}}[language] <= values
    assert wide_pools.list_fault(wide_pools.POOL["supranational_area"], "France", "areas", language) == "not_an_area"
    assert taxonomy.ENTITY["supranational_area"].source == "pool" and taxonomy.ENTITY["supranational_area"].label_class == "REGION_OR_COUNTRY"
    country = taxonomy.LANGUAGE_COUNTRIES[language][0]
    spans = {carrier["text"][carrier["text"].index("[") + 1:carrier["text"].index("]")] for entry in record["entries"] for carrier in entry["carriers"]}
    for context, made in draws("supranational_area", country, count=120):  # "EU" is found only inside its carrier; a span may be inflected (im Nahen Osten)
        assert made.value in (values if structured(context) else spans) and made.text != made.value and made.cue, made


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_a_full_address_without_postal_code_is_one_street_address(country):
    """Decision D40 P1 (the kinds of pii_trace): street and town in one string without a postal code; in English also the unit first, "unit/number",
    the unit after an abbreviated street and the parts between middle dots. Before, every full address held its postal code."""
    english = country in pooled.ENGLISH_ADDRESS
    made = draws("postal_address_full", country, seed=31, count=1200)
    forms = Counter(value.format for _, value in made)
    assert set(forms) & TOWN_FORMS == (TOWN_FORMS if english else {pooled.STREET_AND_TOWN}), forms
    share = sum(forms[form] for form in TOWN_FORMS) / len(made)
    assert (0.4 < share < 0.6) if english else (0.08 < share < 0.18), (country, share)  # about 300 of 585 in English, 60 of 500 in the other languages
    assert not english or all(forms[form] > 0.06 * len(made) for form in TOWN_FORMS), forms
    assert [taxonomy.description_of(form) for form in taxonomy.verified_formats("postal_address_full")][-5:] == [pooled.STREET_AND_TOWN, *pooled.UNIT_FORMS]
    for context, value in made:
        if value.format not in TOWN_FORMS:
            continue
        home = common.home(context)
        assert value.value.endswith(home.place["city"]) and home.postcode not in value.value and not home.special, value
        assert home.street in value.value or pooled._abbreviated(home.street, "") in value.value, value
        assert [part.label_class for part in makers.pieces("postal_address_full", value)] == ["STREET_ADDRESS"], value
        assert ("·" in value.value) == (value.format == pooled.MIDDLE_DOTS) and (value.format == pooled.STREET_AND_TOWN or home.unit.removeprefix(", ").rpartition(" ")[2] in value.value), value
        if value.format == pooled.UNIT_FIRST:
            assert value.value.startswith(home.unit.removeprefix(", ") + ", " + home.number + " "), value
        if value.format == pooled.UNIT_SLASH:
            assert re.match(r"\w+/\w+ ", value.value) and value.value.split("/")[1].startswith(home.number + " "), value


def test_a_full_address_holds_the_town_only_without_a_town_value_of_the_person():
    rng, forms = random.Random("town once"), Counter()
    for country in ("US", "GB", "FR", "DE", "MX"):
        for index in range(300):
            context = context_for(rng, "postal_address_full", country, LAYOUTS[index % len(LAYOUTS)], "FM"[index % 2])
            town = makers.make("city", rng, dataclasses.replace(context, layout="form")) if common.home(context).special != common.MILITARY_MAIL else None
            if town is not None:
                forms[makers.make("postal_address_full", rng, dataclasses.replace(context, values={"city": town})).format in TOWN_FORMS] += 1
    assert forms[False] > 1400 and not forms[True], forms
    assert makers.AFTER["postal_address_full"] == ("po_box", *pooled.PARTS_OF_A_FULL_ADDRESS) and "city" not in makers.AFTER["street_address_line"]
    for part in ("street_address_line", "address_unit"):  # the street is written in one way: no "Oak Ave." beside "Oak Avenue"
        context = context_for(rng, "postal_address_full", "US", "prose", "F")
        line = makers.make("city", rng, dataclasses.replace(context, layout="form"))  # any value of the person under the key of the part
        assert {makers.make("postal_address_full", rng, dataclasses.replace(context, values={part: line})).format for _ in range(40)} <= {"US", *SPECIAL_HOMES}
    first = next(made for _, made in draws("postal_address_full", "US", seed=5, count=200, layouts=("csv",)) if made.format == pooled.UNIT_SLASH)
    rows = []
    for _ in range(80):  # a column: every row has the form of the first row, or the special form that its home has
        context = in_column(context_for(rng, "postal_address_full", "US", "csv", rng.choice("FM")), "postal_address_full", first)
        rows.append((common.home(context).special, makers.make("postal_address_full", rng, context)))
    assert all(row.format == first.format and (special or re.match(r"\w+/\w+ ", row.value)) for special, row in rows) and len(rows) == 80
    assert pooled._abbreviated("Oak Avenue", ".") == "Oak Ave." and pooled._abbreviated("Long Wharf", ".") == "Long Wharf" and pooled._abbreviated("Broadway", "") == "Broadway"


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_every_place_of_birth_stands_with_a_birth_word(country):
    """Decision S06: a place is PLACE_OF_BIRTH only with a birth cue in its sentence, field or column header (the rule of the kind step,
    wide_kind_model.birth_word). Every field label and every carrier of the maker holds one."""
    language = LANGUAGE_OF[country]
    assert all(wide_kind_model.birth_word(label) for label in common.field_labels("place_of_birth", language, country))
    assert all(wide_kind_model.birth_word(text.replace("{v}", "")) for text, _ in pooled.CARRIERS["birth"][language])
    for context, made in draws("place_of_birth", country):
        outside = made.text[:made.start] + " " + made.text[made.end:]
        assert made.cue and wide_kind_model.birth_word(made.cue) and (structured(context) or wide_kind_model.birth_word(outside)), made
    assert wide_pools.type_label_fault({"en": "Home town", "fr": "Lieu d'origine", "es": "Procedencia", "de": "Heimatort", "it": "Provenienza",
                                        "pt": "Origem"}[language], "place_of_birth", language, country) == "no_birth_cue"
    assert not wide_pools.type_label_fault(common.field_labels("place_of_birth", language, country)[0], "place_of_birth", language, country)


# ---- the lead's decisions of gate G2 on the health lists and on the labels (package pools-places) ----

def test_the_checks_of_the_lead_decisions_hold_the_borders():
    """B9 (option A): a contraception method, a fertility treatment and an abortion are no entry of the lists of procedures, devices and drugs.
    B11: a term of the fixed MENTAL_HEALTH list is no cause of death. A free negated form and a bare accident word are no status."""
    reproductive, death = wide_pools._not_reproductive, wide_pools._cause_of_death
    for value in ("IUD", "contraceptive implant", "stérilet", "Kupferspirale", "dispositivo intrauterino", "vasectomy", "ligadura de trompas", "FIV", "ICSI", "IVG",
                  "interruption volontaire de grossesse", "contraceptive pill", "pillola del giorno dopo", "Verhütungspille", "laqueação de trompas"):
        assert reproductive(value, "") == "own_list", value
    for value in ("dental implant", "cochlear implant", "Zahnimplantat", "implante mamario", "dilation and curettage", "legrado uterino", "hysterectomy",
                  "metformin", "sleeping pills", "pacemaker implantation", "interruption du traitement"):
        assert reproductive(value, "") == "", value
    for pool_id in ("procedure_or_surgery", "medical_device_or_implant", "medication_name"):
        assert wide_pools.POOL[pool_id].check is reproductive
    assert death("suicide", "external") == death("Suizid", "") == death("vascular dementia", "other") == death("Alzheimer-Demenz", "") == "mental_health"
    assert death("myocardial infarction", "") == death("overdose", "external") == death("maladie d'Alzheimer", "other") == death("accidental drowning", "") == ""
    directive, status = wide_pools._directive, wide_pools._administrative
    assert directive("not an organ donor", "") == directive("no donante", "") == directive("não doadora de órgãos", "") == "free_negation"
    assert directive("do not resuscitate", "") == directive("Not For Resuscitation", "") == directive("ne pas réanimer", "") == directive("no intubar", "") == ""
    assert status("not medically cleared", "fitness") == "free_negation" and status("no apto", "fitness") == status("nicht tauglich", "") == status("non idonea", "") == ""
    for value in ("accident du travail", "accident de trajet", "Arbeitsunfall", "Nichtberufsunfall", "accidente in itinere", "infortunio sul lavoro", "acidente de trabalho"):
        assert status(value, "official") == "event_word", value
    assert status("accident du travail reconnu", "official") == status("Arbeitsunfall anerkannt", "official") == ""
    assert wide_pools._kinship("n'est pas le père biologique", "") == wide_pools._kinship("nicht der biologische Vater", "") == "free_negation"
    assert wide_pools._kinship("Vaterschaft nicht ausgeschlossen", "") == wide_pools._kinship("non-paternité", "") == ""


# Entries of the special-needs lists that name no need: a tool, a helper or a room by its bare name (review of wave 2: about 25 of 206).
BARE_TOOLS = {"reader", "scribe", "small room", "word processor", "lecteur", "ordinateur portable", "salle séparée", "vorleser", "calcolatrice", "lettore",
              "sintesi vocale", "ledor", "transcritor"}


@pytest.mark.parametrize("scope", scopes())
def test_the_lists_follow_the_lead_decisions(scope):
    """The lead's decisions of gate G2: a generic addict names no substance; a free negated form is no status and a fixed negated term stays;
    a bare accident word is no status and a fitness verdict stays; a suicide and a dementia are no cause of death; a special-needs entry
    names the need; a bare therapy setting is no psychotherapy; a bare "none" is no religion."""
    lists = json.loads(pooled.scope_file(scope).read_text())["lists"]
    values = {list_id: [entry["value"] for entry in lists.get(list_id, {"entries": ()})["entries"]] for list_id in wide_pools.POOL}
    assert not [value for value in values["addiction_or_dependence"] if re.fullmatch(r"addicts?|adict[oa]s?", value, re.IGNORECASE)]
    for list_id in ("administrative_health_status", "care_directive_or_donor_status", "kinship_test_result"):
        assert not [value for value in values[list_id] if wide_pools.FREE_NEGATION.search(value)], list_id
    assert not [value for value in values["administrative_health_status"] if wide_pools.BARE_ACCIDENT.fullmatch(value)]
    assert not [value for value in values["cause_of_death"] if wide_pools._cause_of_death(value, "")]
    assert not [value for value in values["special_needs_plan_or_accommodation"] if value.casefold() in BARE_TOOLS]
    assert not [value for value in values["psychotherapy_or_psychiatric_care"] if re.fullmatch(r"individual therapy|thérapie individuelle|Einzeltherapie", value)]
    assert not [value for value in values["religion_or_belief"] if BARE_NONE.fullmatch(value)]
    genetic = [list_id for list_id in wide_pools.POOL if taxonomy.ENTITY[list_id].label_class == "GENETIC_DATA"]
    named = re.compile(r"down\b|turner|klinefelter|edwards|patau|di ?george|williams|prader|angelman|cri[- ]du[- ]chat", re.IGNORECASE)  # a chromosome syndrome by name
    assert len(genetic) == 5 and not [value for list_id in genetic for value in values[list_id] if named.search(value)]
    kept = {"es": ("administrative_health_status", "no apto"), "en": ("care_directive_or_donor_status", "do not resuscitate"), "de": ("administrative_health_status", "nicht tauglich"),
            "FR": ("administrative_health_status", "accident du travail reconnu"), "pt": ("kinship_test_result", "paternidade não excluída"),
            "it": ("administrative_health_status", "non idoneo"), "fr": ("administrative_health_status", "apte")}
    if scope in kept:
        assert kept[scope][1] in values[kept[scope][0]], kept[scope]


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_labels_follow_the_lead_decisions(language):
    """The label checks of today on the saved answers, in memory (the label recheck of the files is a step of the lead, rule C11): no reviewed
    label stands under entity types of two classes (before: fr Département, de Betreuung, it Qualifica and Prestazione), and no type has a
    label that is a path or a file name, a bare word, the cue "second code" or English in another language."""
    record = wide_pools.read_scope(language)["lists"][wide_pools.FIELD_LABELS]
    reviewed = wide_pools.recheck_labels(record, language)["labels"]
    classes = defaultdict(set)
    for label_id, labels in reviewed.items():
        for label in labels:
            classes[label.casefold()].add(taxonomy.ENTITY[label_id.split("/")[0]].label_class)
    assert not {label: found for label, found in classes.items() if len(found) > 1}
    # The same with the field labels of the tables of the maker: there the country decides the level of a word ("Provincia" is a region in
    # Argentina and a district in Spain), so the labels of the lists of regions, districts and codes are not read (the maker never uses them).
    # Before the fix round: fr "Département" and es "Departamento" (a hospital department), es "Partido" (a party), de "Region" (an area).
    of_lists = defaultdict(set)
    for label_id, labels in reviewed.items():
        if label_id not in (CODE_TYPE, "region_or_state", "district_or_county"):
            for label in labels:
                of_lists[label.casefold()].add(taxonomy.ENTITY[label_id.split("/")[0]].label_class)
    for country in taxonomy.LANGUAGE_COUNTRIES[language]:
        of_country = defaultdict(set, {label: set(found) for label, found in of_lists.items()})
        for labels in (*pooled.REGION_LABELS[country].values(), *pooled.REGION_LABELS_OF_NAME.get(country, {}).values(), pooled.REGION_CODE_LABELS.get(country, ())):
            for label in labels:
                of_country[label.casefold()].add("REGION_OR_COUNTRY")
        for labels in pooled.DISTRICT_LABELS[country].values():
            for label in labels:
                of_country[label.casefold()].add("LOCATION")
        assert not {label: found for label, found in of_country.items() if len(found) > 1}, country
    labels = wide_pools.checked_type_labels(language, record["prompts"], reviewed).labels
    held = {type_id: {label for found in by_country.values() for label in found} for type_id, by_country in labels.items()}
    assert not [(type_id, label) for type_id, found in held.items() for label in found if wide_pools.PATH_OR_FILE_NAME.fullmatch(label)]
    gone = {"access_code_long": {"Code", "Código", "Second code", "Segundo código", "Secondo codice", "Zweitcode"}, "addiction_or_dependence": {"Dependencia"},
            "one_line_private_key_other_format": {"Secret key", "Chiave segreta"}, "psychotherapy_or_psychiatric_care": {"Therapy"},
            "region_or_state": {"County", "Département", "Provincia", "Prov."}, "meeting_id": {"Meeting ID"} if language != "en" else set(),
            "residence_permit_other_country": {"Residence permit no."} if language != "en" else set(),
            "totp_seed_or_otpauth_uri": {"secret"}, "identity_document_number_foreign": {"ID no.", "National ID"} if language != "en" else set(),
            # the fix round of wave 3
            "driving_licence_us": {"Driver's license or state ID number", "State ID number"}, "fhir_patient_reference_id": {"Patient"},
            "disability_card_number": {"Parking card number", "parking_card_number"}, "prescription_number": {"NRE"},
            "app_signing_secret": {"Clave de configuración TOTP", "Chiave di configurazione"},
            # decision 13 of gate G3: an English key in a German form; four labels of a visit that one reader doubted (no German hospital form
            # was read for them)
            "gender_or_sex": {"Sex"} if language in ("de", "it") else set(),
            "healthcare_visit_number": {"Besuchsnummer", "Besuchs-Nr.", "Episodennummer", "Fallnummer Aufenthalt"}}
    if language == "de":  # the number of a visit keeps six labels: it is not asked again
        assert all(len(found) == 6 for found in labels["healthcare_visit_number"].values()) and "healthcare_visit_number" not in wide_pools.short_types("de", labels)
        # "Sex" left one label, fewer than MIN_LABELS: the recheck drops the label id and the builder asks it again (the label step of the lead)
        assert "Sex" not in reviewed.get("gender_or_sex", ()) and set(reviewed) | {"gender_or_sex"} == set(record["labels"])
    if language == "pt":  # in Brazil the patient of a form is "o paciente": "N.º da conta do doente" is a label of Portugal (backlog of wave 3)
        assert not [label for by_country in labels.values() for label in by_country.get("BR", ()) if "doente" in label.lower()]
        assert sum("doente" in label for label in labels["patient_billing_account_number"]["PT"]) == 2 and len(labels["patient_billing_account_number"]["BR"]) == 6
    assert "Residence Permit No." not in held.get("residence_permit_other_country", set()) or language == "en"  # a reviewed label is out in every case
    other_numbers = government.NUMBER_LABELS["healthcare_visit_number"]["-"]  # accession, specimen, prescription, authorisation, referral, claim
    assert not [label for label in held.get("healthcare_visit_number", ()) if government._holds(label, other_numbers)]
    spelled_otherwise = pooled.FOREIGN_SPELLING["US"]  # a label of the list of traffic offences must serve the United States too
    assert not [label for label in reviewed.get("traffic_offence_or_driving_ban", ()) if language == "en" and spelled_otherwise.search(label.lower())]
    if language == "es":  # a province of Argentina is a first-level region: the label of the maker (pooled.REGION_LABELS), not of the list of the language
        assert "Provincia" in pooled.REGION_LABELS["AR"]["names"]
    assert not {type_id: sorted(held.get(type_id, set()) & labels) for type_id, labels in gone.items() if held.get(type_id, set()) & labels}
    assert wide_pools.type_label_fault("master.key", "master_or_unseal_key", language, taxonomy.LANGUAGE_COUNTRIES[language][0]) == "path_or_file_name"
    assert wide_pools.type_label_fault("/users/", "account_or_user_id_uuid", language, taxonomy.LANGUAGE_COUNTRIES[language][0]) == "path_or_file_name"
    assert not wide_pools.PATH_OR_FILE_NAME.fullmatch("PayPal.Me") and not wide_pools.PATH_OR_FILE_NAME.fullmatch("Bât./Étage") and not wide_pools.PATH_OR_FILE_NAME.fullmatch("N.I.F.")


def test_a_name_on_a_bank_message_stands_in_capitals():
    """C1 of the gate of wave 2 (decision D40 B3: a name in capitals is PERSON_NAME or ORGANIZATION): 13 of 14 company, bank and family names
    on MT103, MT940 and BAI2 sheets stood in mixed case."""
    rng, mixed = random.Random("capitals"), 0
    for document_type in sorted(pooled.BANK_MESSAGES):
        assert taxonomy.DOCUMENT[document_type].layout == "fixed_width"
        for type_id, country in (("company_name", "DE"), ("company_name", "US"), ("bank_or_insurer_name", "FR"), ("bank_or_insurer_name", "BR"),
                                 ("person_family_name", "ES"), ("person_family_name", "AT")):
            for _ in range(40):
                context = dataclasses.replace(context_for(rng, type_id, country, "fixed_width", rng.choice("FM")), document_type=document_type)
                try:
                    made = makers.make(type_id, rng, context)
                except makers.Unfit:
                    continue
                assert made.value == common.latin(made.value).upper() and made.value.isascii() and made.text[made.start:made.end] == made.value, (document_type, made)
                assert type_id != "person_family_name" or made.format == "upper case", made
    for type_id, country in (("company_name", "DE"), ("bank_or_insurer_name", "FR")):  # every other document keeps the case of the name
        context = dataclasses.replace(context_for(rng, type_id, country, "prose", "F"), document_type="banking_adviser_note")
        mixed += sum(makers.make(type_id, rng, context).value != makers.make(type_id, rng, context).value.upper() for _ in range(30))
    assert mixed > 50


# ---- wave 3, task 3 (M05, S09): the lists of CRIMINAL_RECORD that are no charge and no conviction ----

OFFENCE_AGAINST_PROPERTY = re.compile(r"theft|fraud|scam|burglar|robb|vol\b|escroquer|cambriol|arnaque|robo|estafa|hurto|diebstahl|betrug|einbruch|furto|truffa|rapina|roubo|burla|golpe",
                                      re.IGNORECASE)
PARKING_OR_AMOUNT = re.compile(r"parking|stationnement|aparcamiento|estacionamiento|falschpark|parkverstoß|parcheggio|sosta|estacionamento|[€$£]|\b(?:eur|euros?|usd|chf)\b",
                                  re.IGNORECASE)


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_legal_lists_of_wave_3(language):
    """Each list has 3 strata per language (a closed list: 2 or more) with entries and carriers, and holds the border of its entity type: a
    victim status names an offence against the person, a sanction is no fine as an amount and no parking fine, a flag is no negative result."""
    lists = json.loads(pooled.scope_file(language).read_text())["lists"]
    for type_id in LEGAL_LISTED:
        pool, entries = wide_pools.POOL[type_id], lists[type_id]["entries"]
        assert taxonomy.ENTITY[type_id].label_class == "CRIMINAL_RECORD" and taxonomy.ENTITY[type_id].source == "pool" and len(taxonomy.ENTITY[type_id].lookalikes) >= 4
        assert len(pool.lang) == 3 and {entry["stratum"] for entry in entries} == {stratum.key for stratum in pool.lang}, type_id
        # measured after the checks, the two hand reviews and the removal of the terms of another list: 53 to 82 entries per language, and 19
        # to 34 in the closed list of the statuses of a witness (the spec asks 30 to 45 per stratum: the report of the package names the gap)
        least = 18 if type_id == "protected_witness_or_informant_status" else 50
        assert len(entries) >= least and all(entry["carriers"] for entry in entries), (type_id, len(entries))
        assert not [entry["value"] for entry in entries if PARKING_OR_AMOUNT.search(entry["value"])], type_id
        assert set(pooled.STRATUM_DOMAINS[type_id]) == {stratum.key for stratum in pool.lang + pool.country}, type_id
    assert not [entry["value"] for entry in lists["crime_victim_status"]["entries"] if OFFENCE_AGAINST_PROPERTY.search(entry["value"])]
    assert not [entry["value"] for entry in lists["suspicion_or_watchlist_flag"]["entries"]
                if re.search(r"\bno (?:hit|match)|cleared|sin coincidencia|kein treffer|aucune correspondance|nessun riscontro|sem correspondência", entry["value"], re.IGNORECASE)]
    held = {type_id: {folded(entry["value"]) for entry in lists[type_id]["entries"]} for type_id in (*LEGAL_LISTED, "offence_or_charge", "immigration_status", "employment_status")}
    for type_id in LEGAL_LISTED:  # one string has one class (BORDERS: also with the lists of the countries), and one list of the class
        assert not held[type_id] & held["immigration_status"] and not held[type_id] & held["employment_status"], type_id
        assert not [other for other in (*LEGAL_LISTED, "offence_or_charge") if other != type_id and held[type_id] & held[other]], type_id
    assert wide_pools._immigration("under a removal order", "") == wide_pools._immigration("Abschiebehaft", "") == wide_pools._immigration("vittima di tratta", "") == "criminal_record"
    assert wide_pools._immigration("asylum seeker", "") == wide_pools._immigration("titre de séjour pluriannuel", "") == wide_pools._immigration("Duldung", "") == ""
    country = taxonomy.LANGUAGE_COUNTRIES[language][0]
    assert {stratum.key for stratum in wide_pools.POOL["traffic_offence_or_driving_ban"].country} == {"points"}
    points = [entry["value"] for entry in json.loads(pooled.scope_file(country).read_text())["lists"]["traffic_offence_or_driving_ban"]["entries"]]
    assert len(points) >= 8, (country, points)


def test_the_new_legal_facts_fit_the_age_of_the_person():
    rng = random.Random("legal ages")
    context = context_for(rng, "city", "DE", "prose", "M")
    child = makers.Context("de", "DE", "prose", makers.Person("Jonas", "Keller", "M", datetime.date(2019, 5, 1), context.person.birth_place), context.pools, TODAY)
    for type_id in ("administrative_sanction_or_proceeding", "security_or_supervision_measure", "suspicion_or_watchlist_flag", "traffic_offence_or_driving_ban",
                    "protected_witness_or_informant_status"):
        with pytest.raises(makers.Unfit):
            makers.make(type_id, rng, child)
    assert makers.make("crime_victim_status", rng, child).value  # a child can be the victim of an offence
    assert pooled._min_age("security_or_supervision_measure", "DE") == common.criminal_age("DE") and pooled.MIN_AGES["traffic_offence_or_driving_ban"] == 18


def test_the_checks_of_the_fix_round_of_wave_3():
    """The review of wave 3 (each example stood in a list on 2026-11-27)."""
    assert wide_pools._cause_of_death("Selbsttötung", "external") == wide_pools._cause_of_death("Freitod", "") == "mental_health"
    order, licence = {"value": "protective order", "sex": "any"}, {"value": "business licence revoked", "sex": "any"}
    assert wide_pools.carrier_fault("has a [protective order] against", "any", order, "en") == "reviewed_out"  # the protected person
    assert wide_pools.carrier_fault("is subject to a [protective order]", "any", order, "en") == wide_pools.carrier_fault("a [protective order] was made against", "any", order, "en") == ""
    assert wide_pools.carrier_fault("has a [business licence revoked] on file", "any", licence, "en") == "reviewed_out"
    assert wide_pools.carrier_fault("had a [business licence revoked]", "any", licence, "en") == ""
    assert wide_pools.carrier_fault("lives in [Mexico] City", "any", {"value": "Mexico", "sex": "any"}, "en") == "reviewed_out"
    assert wide_pools.carrier_fault("zieht von [Berlin] nach Köln", "any", {"value": "Berlin", "sex": "any"}, "de") == "reviewed_out"
    assert wide_pools.label_reviewed_out("de", "residence_permit_other_country", "Residence Permit No.")  # the table holds "Residence permit no."
    assert wide_pools.type_label_fault("Residence Permit No.", "residence_permit_other_country", "de", "DE") == "reviewed_out"
    assert wide_pools.type_label_fault("Driver's license or state ID number", "driving_licence_us", "en", "US") == "reviewed_out"
    # a label id that the review leaves with one label is left out of the record, and the next run asks it again
    labels = {"kind": "labels", "labels": {"traffic_offence_or_driving_ban": ["Driving offence", "Traffic offence", "Licence status", "Driving restriction"],
                                           "gender_or_sex": ["Sex", "Gender"]}, "counts": {"labels": 6, "dropped": {}}}
    checked = wide_pools.recheck_labels(labels, "en")
    assert checked["labels"] == {"gender_or_sex": ["Sex", "Gender"]} and checked["counts"]["dropped"] == {"label": 3, "label_id_short": 1}
    assert "traffic_offence_or_driving_ban" in wide_pools.label_subjects("en") and "spell alike" in wide_pools.label_subjects("en")["traffic_offence_or_driving_ban"]
    for scope, list_id, value in (("de", "security_or_supervision_measure", "Hausverbot"), ("it", "suspicion_or_watchlist_flag", "persona informata dei fatti"),
                                  ("US", "security_or_supervision_measure", "civil commitment"), ("CH_FR", "administrative_sanction_or_proceeding", "mise sous curatelle"),
                                  ("fr", "traffic_offence_or_driving_ban", "permis à points"), ("pt", "administrative_sanction_or_proceeding", "processo disciplinar"),
                                  ("FR", "administrative_sanction_or_proceeding", "liquidation judiciaire"), ("en", "traffic_offence_or_driving_ban", "excess alcohol")):
        assert wide_pools.reviewed_out(scope, list_id, value) and value not in [entry["value"] for entry in saved_entries(scope, list_id)], (scope, value)
    carriers = [carrier["text"] for scope in ("en", "US", "GB", "IE", "AU", "CA") for list_id in ("security_or_supervision_measure", "administrative_sanction_or_proceeding")
                for entry in saved_entries(scope, list_id) for carrier in entry["carriers"]]
    assert len(carriers) > 300 and not [text for text in carriers if re.search(r"\b(?:has|had|granted) an? \[[^\]]*\] against$", text)]


def test_the_review_tables_hold_no_key_twice():
    """A dict literal keeps the last value of a key that is written twice: a second entry of ("CA", "public_body_name") silently took the first one
    out (found in wave 3). The reviews of wave 3 stand in their own table, which adds to the first one."""
    tree = ast.parse(Path(wide_pools.__file__).read_text(encoding="utf-8"))
    tables = {node.targets[0].id: node.value for node in ast.walk(tree) if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id in ("REVIEWED_OUT", "REVIEWED_OUT_WAVE_3")}
    assert set(tables) == {"REVIEWED_OUT", "REVIEWED_OUT_WAVE_3"}
    for name, table in tables.items():
        keys = Counter(ast.literal_eval(key) for key in table.keys if key is not None)  # the keys of the comprehensions: one list id each
        assert not [key for key, count in keys.items() if count > 1], name
    assert {"Superior Court of Justice", "Ontario Works"} <= wide_pools.REVIEWED_OUT["CA", "public_body_name"]
    assert {"EHCP", "reader"} <= wide_pools.REVIEWED_OUT["en", "special_needs_plan_or_accommodation"]
    assert {"CAMHS", "intensive outpatient program"} <= wide_pools.REVIEWED_OUT["US", "psychotherapy_or_psychiatric_care"]


# Item S11 of batch 5: the labelled piece of a list entry of an annotated class is the term alone, as the find prompt of the annotator pass asks.
ANNOTATED_LISTS = [pool.type_id for pool in wide_pools.POOLS if pool.kind == "placed"
                   and taxonomy.CLASS[taxonomy.ENTITY[pool.type_id].label_class].completion == "annotated"]


def pieces_of(scope: str) -> list[tuple[str, str]]:
    """(list id, piece) of every value and of every span of a carrier of the placed lists of the annotated classes in the file of a scope."""
    lists = json.loads(pooled.scope_file(scope).read_text())["lists"]
    return [(list_id, piece) for list_id in ANNOTATED_LISTS if list_id in lists for entry in lists[list_id]["entries"]
            for piece in (entry["value"], *(carrier["text"][carrier["text"].index("[") + 1:carrier["text"].index("]")] for carrier in entry["carriers"]))]


def test_the_outside_words_and_the_whole_terms_are_well_formed():
    assert len(ANNOTATED_LISTS) == 64 and "drug_use" in ANNOTATED_LISTS and "person_alias_nickname" not in ANNOTATED_LISTS
    assert set(pooled.OUTSIDE_FIRST_WORDS) == set(pooled.WHOLE_STATUS_TERMS) == set(LANGUAGES)
    for language in LANGUAGES:
        words, terms = pooled.OUTSIDE_FIRST_WORDS[language], pooled.WHOLE_STATUS_TERMS[language]
        assert len(words) >= 15 and all(word == word.casefold() and re.fullmatch(r"[^\W\d_]+", word) for word in words), language
        # a whole term is on the list because its first word is an outside word, and it is written once
        assert len(set(terms)) == len(terms) and all(term == term.casefold() and term.split(" ")[0] in words and " " in term for term in terms), language


@pytest.mark.parametrize(("piece", "language", "word"), [
    ("inyecta heroína", "es", "inyecta"), ("fuma puros", "es", "fuma"), ("usa bengala", "pt", "usa"), ("sem vacinas", "pt", "sem"),
    ("utilizza la sedia a rotelle", "it", "utilizza"), ("si inietta eroina", "it", "si"), ("Yes, Torres Strait Islander", "en", "yes"),
    ("No, not Aboriginal or Torres Strait Islander", "en", "no"), ("smokes 10 a day", "en", "smokes"), ("no convictions", "en", "no"),
    ("sin antecedentes penales", "es", "sin"), ("keine Vorstrafen", "de", "keine"), ("nicht vorbestraft", "de", "nicht"),
    ("aucune condamnation", "fr", "aucune"), ("pas d'allergie connue", "fr", "pas"), ("n'a jamais fumé", "fr", "n"), ("boit du vin", "fr", "boit"),
    ("nessun precedente penale", "it", "nessun"), ("Nicht geimpfte Person", "de", "nicht"), ("marche avec une canne", "fr", "marche"),
])
def test_a_piece_that_starts_with_a_verb_an_answer_word_or_a_negation_word_is_named(piece, language, word):
    """The pairs of the gate of pilot 5 (lead file, result "recount-gate"): the sheet span held the verb, the answer word or the negation word, the
    annotator labelled the term alone."""
    assert pooled.outside_word(piece, language) == word


@pytest.mark.parametrize(("piece", "language"), [
    ("heroína", "es"), ("puros", "es"), ("bengala", "pt"), ("vacinas", "pt"), ("Torres Strait Islander", "en"), ("antecedentes penales", "es"),
    # one word: a hyphen joins, and a word is its own term
    ("non-smoker", "en"), ("no-fly list", "en"), ("sans-papiers", "fr"), ("non-lieu", "fr"), ("Nichtraucher", "de"), ("no", "es"), ("usa", "it"),
    # a status that is one term (WHOLE_STATUS_TERMS), also when it goes on
    ("no fumadora", "es"), ("no apta para conducir", "es"), ("No apto", "es"), ("sans emploi", "fr"), ("non vacciné contre la grippe", "fr"),
    ("never married", "en"), ("Not Hispanic or Latino", "en"), ("lacks capacity", "en"), ("smoke inhalation", "en"), ("nicht erwerbstätig", "de"),
    ("Nicht reanimieren", "de"), ("non vedente", "it"), ("mai fumato", "it"), ("sem filhos", "pt"), ("não binário", "pt"),
    # the word of another language is no outside word
    ("sin City", "en"), ("sem filhos", "es"),
])
def test_a_term_and_a_whole_status_keep_their_first_word(piece, language):
    assert pooled.outside_word(piece, language) == ""
    assert pooled.outside_word("no aptamente", "es") == "no" and pooled.outside_word("never marries", "en") == "never"  # not the term itself


@pytest.mark.parametrize("scope", scopes())
def test_no_piece_of_an_annotated_list_starts_with_a_word_that_stays_outside(scope):
    """Gate of pilot 5: 47 of 93 missed sheet spans were the same thing with other ends ('inyecta heroína' / 'heroína', 'sem vacinas' /
    'vacinas', 'Yes, Torres Strait Islander' / 'Torres Strait Islander'). No value and no span of a carrier starts with a verb, an answer word
    or a negation word of pooled.OUTSIDE_FIRST_WORDS, but for the statuses of pooled.WHOLE_STATUS_TERMS."""
    pieces = pieces_of(scope)
    assert len(pieces) > 1000
    assert not [(list_id, piece) for list_id, piece in pieces if pooled.outside_word(piece, wide_pools.language_of(scope))]


def test_every_whole_status_term_is_in_a_list():
    """The list of whole terms holds no term that the lists do not hold: a term that left the lists leaves this list too."""
    for language in LANGUAGES:
        pieces = {piece.casefold() for scope in (language, *taxonomy.LANGUAGE_COUNTRIES[language]) for _, piece in pieces_of(scope)}
        assert not [term for term in pooled.WHOLE_STATUS_TERMS[language] if not any(piece == term or piece.startswith(term + " ") for piece in pieces)], language


@pytest.mark.parametrize(("scope", "list_id", "old", "value", "carrier"), [
    # the verb, the answer word, the negation word and the cue noun stand outside the span
    ("es", "drug_use", "inyecta heroína", "heroína", "refiere que inyecta [heroína]"),
    ("es", "tobacco_use", "fuma puros", "puros", "refiere que fuma [puros] en reuniones"),
    ("pt", "vaccination_status", "sem vacinas", "vacinas", "ficha: sem [vacinas]"),
    ("it", "allergy_or_intolerance", "allergia al glutine", "glutine", "sospetta allergia al [glutine]"),
    ("it", "allergy_or_intolerance", "allergia alla frutta secca", "frutta secca", "soffre di allergia alla [frutta secca]"),
    ("it", "drug_use", "uso di ketamina nei locali", "ketamina", "riferito uso di [ketamina] nei locali"),
    ("AU", "ethnicity_census_category", "Yes, Torres Strait Islander", "Torres Strait Islander", "Indigenous origin: Yes, [Torres Strait Islander]"),
    ("GB", "political_party_membership", "Labour supporter", "Labour", "a lifelong [Labour] supporter"),
    ("es", "offence_or_charge", "sin antecedentes penales", "antecedentes penales", "consta sin [antecedentes penales]"),
    ("en", "offence_or_charge", "no convictions", "convictions", ""),
    ("de", "offence_or_charge", "keine Vorstrafen", "Vorstrafen", ""),
    # the whole noun phrase where the span was cut
    ("es", "offence_or_charge", "", "antecedentes penales", "cuenta con [antecedentes penales]"),
    ("en", "sti_or_hiv_status", "", "HPV infection", "known [HPV infection]"),
    ("it", "diagnosis_or_condition", "", "AR sieropositiva", "storia di [AR sieropositiva]"),
    ("fr", "degree_or_qualification", "", "CAP en cuisine", "a passé son [CAP en cuisine]"),
    ("pt", "degree_or_qualification", "", "doutora em história", "é [doutora em história]"),
    ("es", "traffic_offence_or_driving_ban", "", "3 puntos", "consta con [3 puntos menos] en el registro de conducir"),
])
def test_the_pieces_of_the_gate_of_pilot_5_have_the_ends_of_the_annotator(scope, list_id, old, value, carrier):
    """The pairs that the lead file names (pilot5_lead_verify.json, result "recount-gate"): the list now holds the piece that the annotator gave."""
    values = [entry["value"] for entry in saved_entries(scope, list_id)]
    assert old not in values and value in values
    carriers = [carrier["text"] for entry in saved_entries(scope, list_id) for carrier in entry["carriers"]]
    assert not old or old not in [text[text.index("[") + 1:text.index("]")] for text in carriers]
    assert not carrier or carrier in carriers  # the span of a carrier may be longer than the value of its entry ("cuenta con [antecedentes penales]")


@pytest.mark.parametrize(("scope", "value"), [("es", "labilidad emocional"), ("pt", "labilidade emocional"), ("it", "labilità emotiva")])
def test_emotional_lability_is_no_entry_of_the_mental_health_list(scope, value):
    """Blind read of pilot 5: the span 'labilidad emocional' had the class MENTAL_HEALTH and is no term of the fixed list of the class."""
    assert wide_pools.reviewed_out(scope, "mental_health_condition", value)
    assert value not in [entry["value"] for entry in saved_entries(scope, "mental_health_condition")]
    assert not wide_kinds.is_mental_health_term(value)  # the fixed list of the class does not hold it


def test_the_builder_drops_a_piece_that_starts_with_a_word_that_stays_outside():
    """The check of the builder and of --recheck (wide_pools.piece_fault): a rebuild cannot bring such a piece back."""
    pool, stratum = wide_pools.POOL["drug_use"], wide_pools.POOL["drug_use"].lang[0]
    assert wide_pools.piece_fault(pool, "inyecta heroína", "es") == "outside_word" and wide_pools.piece_fault(pool, "heroína", "es") == ""
    assert wide_pools.piece_fault(wide_pools.POOL["tobacco_use"], "no fumadora", "es") == ""  # a status that is one term
    assert wide_pools.piece_fault(wide_pools.POOL["person_alias_nickname"], "No Way", "en") == ""  # PERSON_NAME is a closed class: a name is a name
    items = [{"value": "inyecta heroína", "sex": "any", "carriers": [{"text": "refiere que [inyecta heroína]", "sex": "any"}]},
             {"value": "heroína", "sex": "any", "carriers": [{"text": "refiere que [inyecta heroína]", "sex": "any"}, {"text": "refiere que inyecta [heroína]", "sex": "any"}]}]
    dropped = Counter()
    kept = wide_pools.clean_placed(pool, stratum, items, "es", dropped, Counter())
    assert [(entry["value"], [carrier["text"] for carrier in entry["carriers"]]) for entry in kept] == [("heroína", ["refiere que inyecta [heroína]"])]
    assert dropped == {"entry:outside_word": 1, "carrier:outside_word": 1}
    saved = [{"value": item["value"], "sex": "any", "stratum": stratum.key, "format": stratum.format, "labels": "drug_use", "carriers": item["carriers"]} for item in items]
    record = {"kind": "placed", "entries": saved, "counts": {"entries": 2, "carriers": 3, "dropped": {}, "fixed": {}}}
    checked = wide_pools.recheck(record, pool, "es")
    assert [entry["value"] for entry in checked["entries"]] == ["heroína"] and checked["counts"]["dropped"] == {"carrier:outside_word": 2, "entry:outside_word": 1}  # with the carrier of the dropped entry


# Fix round 1 of batch 5 (item S11): what the review of the scripted edit found.
def test_no_piece_of_an_annotated_list_is_one_word_that_stays_outside():
    """A piece that is one bare verb passed the rule of the first word ('smokes', 'vapes', 'fuma' in the lists of tobacco_use: 12 pieces of 4
    entries), and the same edit dropped 'smokes occasionally'. No value and no span of a carrier is, as it is written, one word of
    pooled.OUTSIDE_FIRST_WORDS. A code in capitals is no such word ('USA' in the Italian list of nationalities is not the verb 'usa')."""
    bare = [(scope, list_id, piece) for scope in scopes() for list_id, piece in pieces_of(scope) if piece in pooled.OUTSIDE_FIRST_WORDS[wide_pools.language_of(scope)]]
    assert not bare
    assert "USA" in [piece for _, piece in pieces_of("it")] and "usa" in pooled.OUTSIDE_FIRST_WORDS["it"]
    # the builder and --recheck drop such a piece
    assert wide_pools.piece_fault(wide_pools.POOL["tobacco_use"], "smokes", "en") == wide_pools.piece_fault(wide_pools.POOL["tobacco_use"], "fuma", "pt") == "outside_word"
    assert wide_pools.piece_fault(wide_pools.POOL["nationality_or_citizenship"], "USA", "it") == ""
    assert wide_pools.piece_fault(wide_pools.POOL["tobacco_use"], "Smokes", "en") == ""  # only the word as a text writes it: no guess about a capital


@pytest.mark.parametrize(("scope", "list_id", "gone", "value", "carrier"), [
    # a bare verb is no term
    ("en", "tobacco_use", "smokes", "", ""), ("en", "tobacco_use", "vapes", "", ""), ("it", "tobacco_use", "fuma", "", ""), ("pt", "tobacco_use", "fuma", "", ""),
    # the verb carried the fact: the term that is left states another one (a carer, a permit that the person does not hold yet)
    ("en", "disability_or_impairment", "carer", "", ""), ("en", "disability_or_impairment", "supervision", "", ""),
    ("pt", "immigration_status", "cartão de residência", "", ""),
    # a word of time stays outside the span of a criminal record (find prompt: prior, previous)
    ("en", "offence_or_charge", "previous convictions", "convictions", "has previous [convictions]"),
    # an adjective whose head noun stands outside the span takes no word of degree in
    ("pt", "self_harm_or_suicidality", "suicidário persistente", "suicidário", "paciente com estado [suicidário] persistente"),
    ("pt", "self_harm_or_suicidality", "suicidário agudo", "suicidário", "quadro [suicidário] agudo"),
])
def test_the_pieces_that_the_review_of_the_edit_named(scope, list_id, gone, value, carrier):
    entries = saved_entries(scope, list_id)
    pieces = [entry["value"] for entry in entries] + [text[text.index("[") + 1:text.index("]")] for entry in entries for carrier_ in entry["carriers"] for text in [carrier_["text"]]]
    assert gone not in pieces
    assert not value or value in [entry["value"] for entry in entries]
    assert not carrier or carrier in [carrier_["text"] for entry in entries for carrier_ in entry["carriers"]]


@pytest.mark.parametrize(("carrier", "language", "denied"), [
    ("has no [convictions]", "en", True), ("Befund: kein [Impfschutz]", "de", True), ("ficha: sem [vacinas]", "pt", True),
    ("segue sem [pontos perdidos]", "pt", True), ("a suo carico nessuna [condanna]", "it", True),
    ("pas d'[antécédents judiciaires]", "fr", True), ("is not an [organ donor]", "en", True), ("non risulta [iperattivo]", "it", True),  # one word between
    ("has previous [convictions]", "en", False), ("einschlägige [Vorstrafen] vorhanden", "de", False), ("persona con [antecedentes penales]", "es", False),
    ("[vaccinations] up to date", "en", False), ("no fixed address, has a [criminal record]", "en", False),  # the negation word is not about the term
    ("sin [puntos]", "pt", False),  # the word of another language
])
def test_a_negation_word_before_the_span_of_a_carrier_denies_the_term(carrier, language, denied):
    assert pooled.denies(carrier[:carrier.index("[")], language) is denied


# The different (language, list, term) that only denying phrases hold: 16 of the 25 values that lost a negation word (the other 9 are one entry
# with a term that a phrase states: "has a [criminal record]"), and 3 that the lists held before ("non risulta [iperattivo]"). Fix round 2: 22
# before, with the three licences without points ("sin puntos", "sin puntos en el carné", "sem pontos na carta"), which are whole terms again.
# Item 7 of the final step: 19 before; pooled.denies() reads the phrases of denial too, which adds the 6 terms of the lead check of batch 5 that
# only a verb denies ('denies [illicit drug use]', 'no evidence of [homicidal ideation]', 'nega [consumo de álcool]', 'kein Anhalt für
# [Harnwegsinfekt]' in Austria, 'Ausschluss eines [Aborts]', 'nega [tentativa de suicídio prévia]' in Brazil).
DENIED_TERMS = 25


def test_a_term_that_every_phrase_denies_stands_in_phrases_only():
    """Item S11 put the negation word of a denied fact outside the piece: the entry 'no convictions' is the term 'convictions' in the phrases
    'has no [convictions]'. Under a field label and in a cell the term then stood alone and stated the opposite fact ('Offence: convictions';
    review of the edit: 29 values, and the cell 'Impfschutz' in the column 'Impfstand' of a plan of 1,800 sheets, where the entry was 'kein
    Impfschutz'). An entry whose every phrase denies its term has no field labels: it stands in phrases only."""
    denied = set()
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        for country in countries:
            for list_id in ANNOTATED_LISTS:
                under_a_label = {id(entry) for sex in "FM" for entry in pooled._usable(list_id, language, country, sex, True)}
                in_a_phrase = {id(entry) for sex in "FM" for entry in pooled._usable(list_id, language, country, sex, False)}
                for entry in pooled._found(list_id, language, country):
                    if entry.phrases and all(pooled.denies(phrase.text[:phrase.start], language) for phrase in entry.phrases):
                        denied.add((language, list_id, entry.value))
                        assert entry.labels == "" and id(entry) not in under_a_label and id(entry) in in_a_phrase, (country, list_id, entry.value)
    assert {("de", "vaccination_status", "Impfschutz"), ("pt", "vaccination_status", "vacinas"), ("en", "vaccination_status", "vaccinations"),
            ("es", "offence_or_charge", "condenas"), ("it", "offence_or_charge", "precedente penale"), ("fr", "offence_or_charge", "condamnation"),
            ("en", "traffic_offence_or_driving_ban", "driving convictions"), ("pt", "traffic_offence_or_driving_ban", "pontos perdidos")} <= denied
    assert len(denied) == DENIED_TERMS, sorted(denied)
    # an entry with a phrase that states the term keeps its labels: the term under the label is a fact that the list holds
    stated = next(entry for entry in pooled._found("offence_or_charge", "de", "DE") if entry.value == "vorbestraft")
    assert stated.labels and [phrase.text for phrase in stated.phrases if pooled.denies(phrase.text[:phrase.start], "de")] == ["gilt als nicht vorbestraft", "ist nicht vorbestraft"]
    assert len(stated.phrases) == 4


@pytest.mark.parametrize(("country", "list_id", "term"), [
    ("DE", "vaccination_status", "Impfschutz"), ("PT", "vaccination_status", "vacinas"), ("US", "traffic_offence_or_driving_ban", "driving convictions"),
    ("IT", "offence_or_charge", "precedente penale"),
])
def test_a_denied_term_is_made_after_its_negation_word_and_never_under_a_label(country, list_id, term):
    language = LANGUAGE_OF[country]
    structured = [made for _, made in draws(list_id, country, seed=5, count=900, layouts=FIELD_LAYOUTS + CELL_LAYOUTS)]
    assert term not in {made.value for made in structured}
    in_text = [made for _, made in draws(list_id, country, seed=5, count=900, layouts=PROSE_LAYOUTS) if made.value == term]
    assert in_text and all(pooled.denies(made.text[:made.start], language) for made in in_text)


# Fix round 2 of batch 5 (item S11): what the second review of the scripted edit found.
@pytest.mark.parametrize(("scope", "list_id", "value", "stratum", "labels", "carrier"), [
    # the denied twin stood first in the list and gave its stratum and its labels: the record term stood under the labels of a charge
    # ('Tatvorwurf: Vorstrafen', 'Delito: antecedentes penales', 'Crime: antecedentes criminais')
    ("de", "offence_or_charge", "Vorstrafen", "sentences", "offence_or_charge/sentences", "laut Auszug keine [Vorstrafen]"),
    ("es", "offence_or_charge", "antecedentes penales", "sentences", "offence_or_charge/sentences", "consta sin [antecedentes penales]"),
    ("pt", "offence_or_charge", "antecedentes criminais", "sentences", "offence_or_charge/sentences", "declara estar sem [antecedentes criminais]"),
    # no entry held the term before the edit: the twin that states the record gives the fields ('previous convictions'), not the denied one
    ("en", "offence_or_charge", "convictions", "sentences", "offence_or_charge/sentences", "declares no [convictions]"),
    # the other terms that took in a twin of another stratum
    ("it", "drug_use", "ketamina", "route_frequency", "drug_use", "riferito uso di [ketamina] nei locali"),
    ("it", "drug_use", "droghe pesanti", "route_frequency", "drug_use", ""),
    ("it", "drug_use", "droghe per via endovenosa", "route_frequency", "drug_use", ""),
    ("pt", "sti_or_hiv_status", "HIV", "sti", "sti_or_hiv_status", ""),
])
def test_a_term_that_took_in_a_twin_keeps_its_stratum_and_its_labels(scope, list_id, value, stratum, labels, carrier):
    """The edit of item S11 makes one entry of a term and its twin ('keine Vorstrafen' -> 'Vorstrafen', beside the entry 'Vorstrafen'). The
    entry that held the term before the edit gives the stratum, the format and the label key; the twin gives only its carriers."""
    kept = [entry for entry in saved_entries(scope, list_id) if entry["value"] == value]
    assert [(entry["stratum"], entry["labels"]) for entry in kept] == [(stratum, labels)]
    assert kept[0]["format"] == next(part.format for part in wide_pools.POOL[list_id].lang if part.key == stratum)
    assert not carrier or carrier in [saved["text"] for saved in kept[0]["carriers"]]  # the carriers of the twin stand in the entry


def test_a_record_term_is_made_under_the_label_of_a_record():
    """'Vorstrafen' is no charge: under a field label it has a label of the stratum of sentences and records, as before the batch."""
    labels = {made.cue for _, made in draws("offence_or_charge", "DE", seed=7, count=3000, layouts=FIELD_LAYOUTS) if made.value == "Vorstrafen"}
    of_a_record, of_a_charge = (set(pooled._labels(key, "de", "DE")) for key in ("offence_or_charge/sentences", "offence_or_charge"))
    assert "Tatvorwurf" in of_a_charge and not of_a_record & of_a_charge
    assert labels and labels <= of_a_record


@pytest.mark.parametrize(("scope", "value", "carrier", "cut"), [
    ("ES", "sin puntos", "se ha quedado [sin puntos] en el carné", "puntos"),
    ("es", "sin puntos en el carné", "se quedó [sin puntos en el carné]", "puntos en el carné"),
    ("PT", "sem pontos na carta", "ficou [sem pontos na carta]", "pontos na carta"),
])
def test_a_licence_without_points_is_a_stated_fact_and_keeps_its_first_word(scope, value, carrier, cut):
    """In Spain and in Portugal a driver has a balance of points and loses the licence at zero: 'sin puntos en el carné' states a traffic fact,
    it denies none. The first edit read 'sin' and 'sem' as the negation word of a denied fact and left the bare noun 'puntos' as the piece
    of a CRIMINAL_RECORD span. The status is one term (pooled.WHOLE_STATUS_TERMS); a record without lost points is still a denied fact."""
    language = wide_pools.language_of(scope)
    assert pooled.outside_word(value, language) == ""
    entries = saved_entries(scope, "traffic_offence_or_driving_ban")
    assert value in [entry["value"] for entry in entries] and cut not in [entry["value"] for entry in entries]
    assert carrier in [saved["text"] for entry in entries for saved in entry["carriers"]]
    country = scope if scope in LANGUAGE_OF else taxonomy.LANGUAGE_COUNTRIES[scope][0]
    assert next(entry for entry in pooled._found("traffic_offence_or_driving_ban", language, country) if entry.value == value).labels  # no denied term
    assert pooled.outside_word("sem pontos perdidos", "pt") == "sem" and pooled.outside_word("no penalty points", "en") == "no"
    assert "pontos perdidos" in [entry["value"] for entry in saved_entries("pt", "traffic_offence_or_driving_ban")]


# Final step before the run of 30,000 sheets, item 7: an aid, a device and a care need are no impairment; the wrong tails, the values of two
# terms and the verbs of denial of the lead check of batch 5 (results/logs/wide_r2_6k/lead_g4/batch5_lead_verify.json, result "pool-edits").
def spans_of(entry: dict) -> list[str]:
    return [carrier["text"][carrier["text"].index("[") + 1:carrier["text"].index("]")] for carrier in entry["carriers"]]


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_value_of_the_disability_list_is_a_value_of_the_device_list(language):
    """The find prompt gives 'an implant or an aid in words (pacemaker, hearing aid)' the class MEDICAL_PROCEDURE, and the list of
    medical_device_or_implant holds the aids with that class. The list of disability_or_impairment (HEALTH_CONDITION) held the same strings
    ('hearing aid', 'Hörgerät', 'canne blanche', 'bastón', 'sedia a rotelle', 'bengala'): one string, two classes."""
    devices = {entry["value"].casefold() for entry in saved_entries(language, "medical_device_or_implant")}
    assert len(devices) >= SMALLER_OPEN_SETS["medical_device_or_implant"]
    entries = saved_entries(language, "disability_or_impairment")
    assert not [entry["value"] for entry in entries if entry["value"].casefold() in devices]
    assert not [span for entry in entries for span in spans_of(entry) if span.casefold() in devices]


# A shorthand of the Portuguese lists with two meanings: 'IC' is heart failure (insuficiência cardíaca) and a cochlear implant (implante
# coclear); 'DAV' is an advance directive (diretivas antecipadas de vontade) and a ventricular assist device.
SHORTHAND_WITH_TWO_MEANINGS = {("pt", "ic"), ("pt", "dav")}


def test_no_piece_of_a_health_list_is_a_value_of_the_device_list():
    """Fix round 1 of the final step: the same rule for every list of the classes HEALTH_CONDITION and MENTAL_HEALTH, in the file of the
    language and in the files of its countries. The German list of diagnoses held the device 'Cochlea-Implantat' with the carrier of the device
    list ('mit [Cochlea-Implantat] versorgt')."""
    in_both, lists_read = [], set()
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        devices = {entry["value"].casefold() for entry in saved_entries(language, "medical_device_or_implant")}
        for scope in (language, *countries):
            for list_id, record in json.loads(pooled.scope_file(scope).read_text())["lists"].items():
                if list_id not in ANNOTATED_LISTS or taxonomy.ENTITY[list_id].label_class not in ("HEALTH_CONDITION", "MENTAL_HEALTH"):
                    continue
                lists_read.add(list_id)
                in_both += [(scope, list_id, piece) for entry in record["entries"] for piece in dict.fromkeys((entry["value"], *spans_of(entry)))
                            if piece.casefold() in devices and (language, piece.casefold()) not in SHORTHAND_WITH_TWO_MEANINGS]
    assert {"diagnosis_or_condition", "disability_or_impairment", "mental_health_condition", "care_directive_or_donor_status"} <= lists_read
    assert not in_both


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_piece_of_the_disability_list_is_a_bare_aid(language):
    """The word list of the builder (wide_pools.BARE_AID): no value and no span of a carrier names an aid, a device, a guide dog or a sign
    language alone. The person who uses one is a term of the list ('wheelchair user', 'Rollstuhlfahrer', 'usuaria de andador')."""
    entries = saved_entries(language, "disability_or_impairment")
    assert not [piece for entry in entries for piece in (entry["value"], *spans_of(entry)) if wide_pools._impairment(piece, entry["stratum"])]
    user = {"en": "hearing aid user", "fr": "personne en fauteuil roulant", "es": "usuaria de andador", "de": "Rollstuhlfahrer", "it": "utente in carrozzina",
            "pt": "utilizador de cadeira de rodas"}[language]
    assert user in [entry["value"] for entry in entries]


@pytest.mark.parametrize(("scope", "old", "aid"), [
    ("pt", "usa bengala", "bengala"), ("it", "utilizza la sedia a rotelle", "sedia a rotelle"), ("fr", "marche avec une canne", "canne"),
])
def test_the_aids_of_the_gate_of_pilot_5_left_the_disability_list(scope, old, aid):
    """Item S11 of batch 5 put the verb of these values outside and left the bare aid as a piece of class HEALTH_CONDITION ('usa [bengala]');
    the lead check of the batch found the conflict with the find prompt. Neither form is a piece of the list now."""
    pieces = [piece for entry in saved_entries(scope, "disability_or_impairment") for piece in (entry["value"], *spans_of(entry))]
    assert old not in pieces and aid not in pieces


@pytest.mark.parametrize("value", [
    "hearing aid", "walking frame", "white cane", "hoist for transfers", "sign language", "mobility scooter", "wheelchair", "Hörgerät", "Elektrorollstuhl",
    "Prothese am Bein", "Blindenführhund", "Gebärdensprache", "Unterarmgehstützen", "canne", "canne blanche", "fauteuil roulant", "prothèse auditive",
    "lève-personne", "bastón", "muletas", "audífono", "silla de ruedas", "sedia a rotelle", "sollevatore per i trasferimenti", "lingua dei segni",
    "ausilio acustico", "bengala", "prótese de perna", "aparelho auditivo", "cadeira de rodas",
])
def test_a_bare_aid_is_no_impairment(value):
    assert wide_pools._impairment(value, "functional") == "aid_or_device"


@pytest.mark.parametrize("value", [
    "wheelchair user", "hearing aid user", "cane user", "sign language user", "guide dog user", "wheelchair-bound", "hearing loss", "Rollstuhlfahrer",
    "Rollstuhlnutzer", "auf den Rollstuhl angewiesen", "gehbehindert", "personne en fauteuil roulant", "utilisatrice de fauteuil roulant",
    "locuteur de la langue des signes", "appareillé auditif", "usuario de silla de ruedas", "usuaria de andador", "usuario de lengua de signos",
    "utente in carrozzina", "in carrozzina", "portatore di protesi acustica", "utilizador de cadeira de rodas", "usuária de Libras", "cadeirante",
    "amputado da perna", "dependente de oxigénio",
])
def test_a_term_of_the_person_who_uses_an_aid_is_an_impairment(value):
    assert wide_pools._impairment(value, "terms") == ""


def test_a_mental_health_term_is_still_no_entry_of_the_disability_list():
    assert wide_pools.POOL["disability_or_impairment"].check is wide_pools._impairment
    assert wide_pools._impairment("autism", "named") == wide_pools._not_mental_health("autism", "named") == "mental_health"


def test_the_builder_drops_a_bare_aid_and_keeps_its_user():
    """The check of the builder and of --recheck: a rebuild cannot bring a bare aid back, and the examples of the builder ask for none."""
    pool = wide_pools.POOL["disability_or_impairment"]
    stratum = next(part for part in pool.lang if part.key == "functional")
    items = [{"value": "hearing aid", "sex": "any", "carriers": [{"text": "the pupil uses a [hearing aid] in class", "sex": "any"}]},
             {"value": "hearing aid user", "sex": "any", "carriers": [{"text": "is a [hearing aid user]", "sex": "any"}]}]
    dropped = Counter()
    kept = wide_pools.clean_placed(pool, stratum, items, "en", dropped, Counter())
    assert [entry["value"] for entry in kept] == ["hearing aid user"] and dropped == {"entry:aid_or_device": 1}
    saved = [{"value": item["value"], "sex": "any", "stratum": stratum.key, "format": stratum.format, "labels": "disability_or_impairment", "carriers": item["carriers"]}
             for item in items]
    checked = wide_pools.recheck({"kind": "placed", "entries": saved, "counts": {"entries": 2, "carriers": 2, "dropped": {}, "fixed": {}}}, pool, "en")
    assert [entry["value"] for entry in checked["entries"]] == ["hearing aid user"] and checked["counts"]["dropped"] == {"entry:aid_or_device": 1}
    asked = " ".join(part.ask for part in pool.lang) + pool.rules
    assert "walking frame" in pool.rules and "medical_device_or_implant" in pool.rules  # the rule names the list of the aids
    assert not re.search(r"uses a walking frame|needs help with transfers", asked)  # the two examples that asked for the values of this item


@pytest.mark.parametrize(("scope", "list_id", "value"), [
    # a need of care or of support without its verb is no impairment (lead check: 15 values; fix round 1 of batch 5 dropped 'requires supervision')
    ("en", "disability_or_impairment", "full-time care"), ("en", "disability_or_impairment", "help with transfers"),
    ("en", "disability_or_impairment", "assistance with dressing"), ("en", "disability_or_impairment", "assistance with toileting"),
    ("en", "disability_or_impairment", "prompting to eat"), ("en", "disability_or_impairment", "24-hour care"),
    ("en", "disability_or_impairment", "help with feeding"), ("es", "disability_or_impairment", "ayuda para las transferencias"),
    ("es", "disability_or_impairment", "ayuda para vestirse"), ("es", "disability_or_impairment", "ayuda para comer"),
    ("it", "disability_or_impairment", "aiuto nei trasferimenti"), ("it", "disability_or_impairment", "assistenza per l'igiene personale"),
    ("it", "disability_or_impairment", "postazione ergonomica"), ("pt", "disability_or_impairment", "ajuda nas transferências"),
    ("pt", "disability_or_impairment", "supervisão constante"),
    # the same kind in German, older than batch 5 (the scan of this step)
    ("de", "disability_or_impairment", "Hilfe beim Transfer"), ("de", "disability_or_impairment", "Hilfe bei der Körperpflege"),
    ("de", "disability_or_impairment", "Hilfe beim Essen"), ("de", "disability_or_impairment", "Hilfe beim Ankleiden"),
    ("de", "disability_or_impairment", "Lagerungshilfe"), ("de", "disability_or_impairment", "Gebärdensprachdolmetscher"),
    # the same kind in French, stated with its need word (fix round 1 of the step: one rule for the six languages)
    ("fr", "disability_or_impairment", "aide aux transferts nécessaire"), ("fr", "disability_or_impairment", "besoin d'aide pour les repas"),
    # a device in the German list of diagnoses: it stays a value of the device list (fix round 1 of the step)
    ("de", "diagnosis_or_condition", "Cochlea-Implantat"),
    # two substances in one piece: the find prompt gives each substance its own span (lead check: the first two; the scan of this step: the others)
    ("en", "drug_use", "cocaine and alcohol"), ("it", "drug_use", "cocaina e cannabis"), ("it", "drug_use", "cocaina e alcol"),
    ("de", "drug_use", "Kokain und Alkohol"),
    # 'ocasional' is the frequency of the use, no part of the substance: the carriers stand in the entry 'alcohol' with the short span
    ("es", "alcohol_use", "alcohol ocasional"),
])
def test_the_values_that_the_final_step_took_out_by_hand(scope, list_id, value):
    assert wide_pools.reviewed_out(scope, list_id, value)
    assert value not in [piece for entry in saved_entries(scope, list_id) for piece in (entry["value"], *spans_of(entry))]


@pytest.mark.parametrize(("scope", "list_id", "value", "carrier", "wrong"), [
    ("pt", "allergy_or_intolerance", "marisco", "com alergia ao [marisco] grave", "marisco grave"),
    ("pt", "self_harm_or_suicidality", "autolesão", "episódios de [autolesão] recorrentes", "autolesão recorrentes"),
    ("pt", "self_harm_or_suicidality", "suicidária", "apresenta ideação [suicidária] grave", "suicidária grave"),
    ("es", "alcohol_use", "alcohol", "consumo de [alcohol] ocasional", "alcohol ocasional"),
    ("es", "alcohol_use", "alcohol", "refiere [alcohol] ocasional", "alcohol ocasional"),
])
def test_a_word_of_another_noun_stands_outside_the_span(scope, list_id, value, carrier, wrong):
    """The tail rule of item S11 took a word of degree or of frequency into the span where it belongs to a noun outside the span: 'alergia ...
    grave' (the allergy is severe, not the shellfish), 'episódios ... recorrentes' (plural: the episodes), 'ideação ... grave' (the head noun
    stands outside), 'consumo ... ocasional' (the use). 3 carriers of lang_pt.json made by the batch and 1 older entry of lang_es.json."""
    entries = saved_entries(scope, list_id)
    assert carrier in [saved["text"] for entry in entries if entry["value"] == value for saved in entry["carriers"]]
    assert wrong not in [span for entry in entries for span in spans_of(entry)]
    assert len([entry for entry in entries if entry["value"] == value]) == 1


@pytest.mark.parametrize(("carrier", "language", "denied"), [
    ("denies [illicit drug use]", "en", True), ("no evidence of [homicidal ideation]", "en", True), ("denies having a [suicidal plan]", "en", True),
    ("nega [consumo de álcool]", "pt", True), ("nega a existência de [pensamentos suicidas]", "pt", True),
    ("kein Anhalt für [Harnwegsinfekt]", "de", True), ("keine Hinweise auf [Alkoholkonsum]", "de", True), ("Ausschluss eines [Aborts]", "de", True),
    ("nie toute consommation de [drogues illicites]", "fr", True), ("absence d'[idéation suicidaire]", "fr", True),
    ("niega consumo de [tabaco]", "es", True), ("esclusa la presenza di [intenzioni suicidarie]", "it", True),
    # the phrase of denial stands in another clause, is part of a longer word, or is the word of another language
    ("denies the theft, admits [cannabis use]", "en", False), ("admits [illicit drug use]", "en", False), ("avec ironie, parle de [cannabis]", "fr", False),
    ("génie précoce avec [dyslexie]", "fr", False), ("denies [Kokain-Konsum]", "de", False), ("evidence of [homicidal ideation]", "en", False),
    # fix round 1 of the step. The span is the cause of the denied thing (a new clause starts at the word of cause) or the means of the
    # denial (the word of means stands between the phrase and the span): the term is stated. The first two are carriers of the lists.
    ("credito negato perché [segnalato in Experian]", "it", False), ("se descarta con [HLA-B27 negativo]", "es", False),
    ("transplant ruled out because of [alcohol dependence]", "en", False), ("infection ruled out with [negative HIV test]", "en", False),
    ("Ausschluss vom Wehrdienst weil [untauglich]", "de", False), ("Ausschluss mit [unauffälligem MRT]", "de", False),
    ("absence de suivi car [sans papiers]", "fr", False), ("absence de suivi parce que [sans papiers]", "fr", False), ("nie avec [aplomb]", "fr", False),
    ("visado descartado porque [antecedentes penales]", "es", False), ("mutuo negato poiché [protestato]", "it", False),
    ("diagnosi esclusa con [risonanza negativa]", "it", False), ("crédito descartado porque [insolvente]", "pt", False),
    ("infeção descartada com [teste negativo]", "pt", False),
    # the bound of that rule: with more words between the phrase and the span, the phrase denies the span (the first is a carrier of the lists)
    ("escluso un uso problematico con [dipendenza da cannabis]", "it", True), ("nie avec force toute consommation de [drogues]", "fr", True),
])
def test_a_phrase_of_denial_before_the_span_of_a_carrier_denies_the_term(carrier, language, denied):
    """Lead check of batch 5: pooled.denies() read only negation words, so an entry whose every phrase denies its term with a verb ('denies
    [illicit drug use]', 'nega [consumo de álcool]') stood under a field label and stated the opposite fact ('Drug use: illicit drug use')."""
    assert pooled.denies(carrier[:carrier.index("[")], language) is denied


def test_every_phrase_of_denial_stands_in_a_carrier():
    """The list holds what the carriers of the lists write: no phrase without a carrier, and no negation word (they have their own rule)."""
    for language, phrases in pooled.DENIAL_PHRASES.items():
        scopes_of_language = (language, *taxonomy.LANGUAGE_COUNTRIES[language])
        before = [" ".join(pooled._WORD.findall(carrier["text"][:carrier["text"].index("[")].casefold())) for scope in scopes_of_language
                  for list_id in ANNOTATED_LISTS for entry in json.loads(pooled.scope_file(scope).read_text())["lists"].get(list_id, {"entries": ()})["entries"]
                  for carrier in entry["carriers"]]
        assert not [phrase for phrase in phrases if not any(f" {phrase} " in f" {words} " for words in before)], language
        assert not set(phrases) & pooled.NEGATION_WORDS[language] and all(phrase == phrase.casefold() for phrase in phrases)


@pytest.mark.parametrize(("country", "list_id", "term", "label_key"), [
    ("US", "drug_use", "illicit drug use", "drug_use"), ("GB", "mental_health_condition", "homicidal ideation", "mental_health_condition"),
    ("PT", "alcohol_use", "consumo de álcool", "alcohol_use"), ("AT", "diagnosis_or_condition", "Harnwegsinfekt", "diagnosis_or_condition"),
    ("BR", "self_harm_or_suicidality", "tentativa de suicídio prévia", "self_harm_or_suicidality"),
])
def test_a_term_that_only_verbs_deny_is_never_made_under_a_label(country, list_id, term, label_key):
    """The entries of the lead check (3 in every country of their language, 2 after the spelling filter of one country; the German 'Abort' has
    a twin that states it): the saved entry keeps its label key, the maker gives it none and makes the term only after its phrase of denial."""
    language = LANGUAGE_OF[country]
    assert label_key in {entry["labels"] for entry in saved_entries(language, list_id) if entry["value"] == term}
    found = [entry for entry in pooled._found(list_id, language, country) if entry.value == term]
    assert found and all(entry.labels == "" for entry in found)
    assert term not in {made.value for _, made in draws(list_id, country, seed=5, count=900, layouts=FIELD_LAYOUTS + CELL_LAYOUTS)}
    in_text = [made for _, made in draws(list_id, country, seed=5, count=900, layouts=PROSE_LAYOUTS) if made.value == term]
    assert all(pooled.denies(made.text[:made.start], language) for made in in_text)
