"""Joint tests of package makers-ids (build round 5, wave 2): they need the field labels of the label run of the lead (rule C11) or the
work of another package of the wave. They may be red in the wave; the lead runs them at gate G2.

What they wait for:
- the label run (`wide_pools --types field_labels`): a maker of government.py is served only where its entity type has field labels;
- package sampler: no test here reads its code, but its pins NO_SHEET_VALUE follow the served types that the first test counts.
"""

import datetime
import random
import re
from collections import Counter

import pytest

from piily.synth import makers, taxonomy
from piily.synth.makers import Context, Person, Unfit, common, government
from piily.synth.train_sheets import load_pools

makers.load_all()

POOLS = load_pools()
LANGUAGE = {country: language for language, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
# The entity types of package makers-ids that have a maker (status ready or shape_only).
ROUND_5 = ("tax_id_other_country", "social_security_number_other_country", "residence_permit_other_country", "driving_licence_es", "driving_licence_co",
           "cl_rut", "pe_dni", "ec_cedula", "uy_ci", "ve_ci", "py_ci", "nl_bsn", "pl_pesel", "in_aadhaar", "us_state_id_card_number",
           "tachograph_driver_card_number")
# Pairs whose maker raises Unfit for a part of the persons: a person with a NIF without DNI holds no licence number in the DNI form.
UNFIT_FOR_SOME = {("driving_licence_es", "ES")}
DRAWS = 1000


def countries_of(entity_id: str) -> tuple[str, ...]:
    return taxonomy.ENTITY[entity_id].countries or taxonomy.COUNTRY_KEYS


def served_types(label_class: str, language: str) -> set[str]:
    """The entity types of a class that a maker serves in a country of the language."""
    return {entity_type.id for entity_type in taxonomy.entity_types_of(label_class) if entity_type.id in makers.MAKERS
            and any(makers.serves(entity_type.id, country, language) for country in taxonomy.LANGUAGE_COUNTRIES[language])}


def a_context(rng: random.Random, country: str, layout: str) -> Context:
    """A document of the country about an adult of 22 years or more."""
    pool, today = POOLS[country], datetime.date(2025, 6, 1)
    sex = rng.choice("FM")
    birth = today - datetime.timedelta(days=rng.randint(22 * 366, 30_000))
    person = Person(rng.choice(pool["given_female" if sex == "F" else "given_male"]), rng.choice(pool["surname"]), sex, birth, rng.choice(pool["place"]))
    return Context(LANGUAGE[country], country, layout, person, pool, today)


@pytest.mark.parametrize("language", sorted(taxonomy.LANGUAGE_COUNTRIES))
def test_every_language_has_served_types_of_the_five_classes(language):
    """Decision L6 and change S01: a social-insurance number, a driving licence number and a residence permit in each of the six languages,
    and two or more types of NATIONAL_ID and of TAX_ID. Before build round 5: no SOCIAL_SECURITY_NUMBER in Italian, no
    DRIVING_LICENCE_NUMBER in Spanish, no RESIDENCE_PERMIT in German and Italian."""
    for label_class in ("SOCIAL_SECURITY_NUMBER", "DRIVING_LICENCE_NUMBER", "RESIDENCE_PERMIT"):
        assert served_types(label_class, language), (label_class, language)
    for label_class in ("NATIONAL_ID", "TAX_ID"):
        assert len(served_types(label_class, language)) >= 2, (label_class, language, served_types(label_class, language))


def test_the_types_that_fill_a_language_are_the_generic_ones():
    assert "social_security_number_other_country" in served_types("SOCIAL_SECURITY_NUMBER", "it")
    assert {"driving_licence_es", "driving_licence_co"} <= served_types("DRIVING_LICENCE_NUMBER", "es")
    assert "residence_permit_other_country" in served_types("RESIDENCE_PERMIT", "de") & served_types("RESIDENCE_PERMIT", "it")
    assert "tax_id_other_country" in served_types("TAX_ID", "fr") & served_types("TAX_ID", "it")


@pytest.mark.parametrize("entity_id", ROUND_5)
def test_a_type_of_round_5_has_field_labels_in_every_country_of_its_list(entity_id):
    """The label run gives every type labels in each country where it exists; the maker is then served there, in the language of the country."""
    for country in countries_of(entity_id):
        labels = common.field_labels(entity_id, LANGUAGE[country], country)
        assert len(labels) >= 3 and any(not makers.KEY_LABEL.fullmatch(label) for label in labels), (entity_id, country, labels)
        assert [language for language in taxonomy.LANGUAGE_WORDS if makers.serves(entity_id, country, language)] == [LANGUAGE[country]], (entity_id, country)


@pytest.mark.parametrize("entity_id", ROUND_5)
def test_coverage_of_every_country_on_every_layout_with_the_real_labels(entity_id):
    """The coverage test of tests/test_makers_registry.py for the types of this package: two draws per country and layout."""
    rng = random.Random(f"joint layouts {entity_id}")
    for country in countries_of(entity_id):
        for layout in taxonomy.LAYOUTS:
            for _ in range(2):
                context = a_context(rng, country, layout)
                try:
                    made = makers.make(entity_id, rng, context)
                except Unfit:
                    assert (entity_id, country) in UNFIT_FOR_SOME, (country, layout)
                    continue
                assert made.text == made.value and made.cue in common.field_labels(entity_id, LANGUAGE[country], country), (country, layout, made)
                assert (layout not in makers.FIELD_LAYOUTS | makers.CELL_LAYOUTS) <= (not re.fullmatch(r"[a-z0-9_]+", made.cue)), (country, layout, made.cue)


@pytest.mark.parametrize("entity_id", ROUND_5)
def test_1000_draws_with_the_real_labels_follow_the_taxonomy(entity_id):
    """Every verified format is made, the values differ, and a real label never names the number of another kind of the type."""
    formats, values, cues = Counter(), set(), Counter()
    countries = countries_of(entity_id)
    rng = random.Random(f"joint draws {entity_id}")
    for index in range(DRAWS):
        country = countries[index % len(countries)]
        try:
            made = makers.make(entity_id, rng, a_context(rng, country, rng.choice(taxonomy.LAYOUTS)))
        except Unfit:
            assert (entity_id, country) in UNFIT_FOR_SOME
            continue
        formats[made.format] += 1
        values.add(made.value)
        cues[made.cue] += 1
    assert set(formats) == {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)}, formats
    assert len(values) > 0.8 * sum(formats.values()) and len(cues) >= 2, (len(values), cues)  # the label varies: no type has one label only


def test_a_number_of_a_country_of_origin_and_the_nationality_of_the_real_pools_agree():
    """With the real pools: the nationality that is made beside the identity number of a country of origin names that country, in every
    language of the type. A language whose nationality list does not hold the state gives Unfit, which the sheet builder takes as "no value"."""
    rng, missing = random.Random("joint origin"), set()
    for entity_id, state in government.ORIGIN_TYPES.items():
        for country in countries_of(entity_id):
            for _ in range(20):
                context = a_context(rng, country, "form")
                number = makers.make(entity_id, rng, context)
                sheet = Context(context.lang, country, "form", context.person, context.pools, context.today, {entity_id: number}, document_type="banking_kyc_form")
                try:
                    named = makers.make("nationality_or_citizenship", rng, sheet)
                except Unfit:
                    missing.add((state, LANGUAGE[country]))
                    continue
                assert government.state_named(named.value) == state, (entity_id, country, named.value)
    assert not missing, sorted(missing)
