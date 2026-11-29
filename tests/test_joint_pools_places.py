"""Package pools-places (build round 5, wave 3): the tests that wait for the gate (rules C10 and C11).

They need the label run and the label recheck of the lead (the field labels of the new lists; the labels that REVIEWED_OUT_LABELS and the
path rule of wide_pools take out), or a file of another package (the region slot of a structured address: makers/contact.py).
"""

import random
from collections import Counter

import pytest
import test_makers_pooled as pooled_tests

from piily.synth import gazetteer, makers, taxonomy, wide_pools
from piily.synth.makers import common, pooled

LANGUAGES = list(taxonomy.LANGUAGE_COUNTRIES)


def test_every_list_of_wave_3_is_served_with_the_real_labels():
    """After the label run tests/test_makers_pooled.py::test_300_draws makes each list of wave 3 in each country with the real labels."""
    pairs = [(type_id, country) for type_id in pooled_tests.WAVE_3_TYPES for country in taxonomy.COUNTRY_KEYS]
    assert not [pair for pair in pairs if not makers.serves(pair[0], pair[1], pooled_tests.LANGUAGE_OF[pair[1]])]
    assert not [pair for pair in pairs if len(common.field_labels(pair[0], pooled_tests.LANGUAGE_OF[pair[1]], pair[1])) < 2]


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_label_files_hold_what_the_checks_of_today_give(language):
    """The label run asked the label ids of the new lists, and the label recheck took out the labels of the lead's decisions of gate G2 (a
    county, a département and a province under region_or_state, "Dependencia", "Code", "Second code", paths and file names, English labels)."""
    record = wide_pools.read_scope(language)["lists"][wide_pools.FIELD_LABELS]
    assert set(record["labels"]) == set(wide_pools.label_subjects(language))
    assert wide_pools.recheck_labels(record, language)["labels"] == record["labels"]
    assert wide_pools.with_type_labels(record, language, record["prompts"])[common.TYPE_LABELS] == record[common.TYPE_LABELS]
    assert wide_pools.is_complete(record, wide_pools.FIELD_LABELS, language)
    for country in taxonomy.LANGUAGE_COUNTRIES[language]:  # the label of a place of birth holds a birth word (decision S06)
        assert all(pooled_tests.wide_kind_model.birth_word(label) for label in common.field_labels("place_of_birth", language, country))


@pytest.mark.parametrize("country", ["US", "ES", "FR", "IT", "GB"])
def test_the_region_slot_of_a_structured_address_has_the_type_of_its_value(country):
    """Decision S05, the part of makers/contact.py (address_structured_syntax; not a file of this package): in the region slot a letter code is a
    value of region_or_country_code_in_address_field, a first-level region of region_or_state, and a unit below the first level (a province
    of Spain) of district_or_county, class LOCATION."""
    rng = random.Random(f"slot {country}")
    for _ in range(80):
        context = pooled_tests.context_for(rng, "address_structured_syntax", country, "json", rng.choice("FM"))
        try:
            made = makers.make("address_structured_syntax", rng, context)
        except makers.Unfit:
            continue
        for part in made.parts:
            piece = made.text[part.start:part.end]
            if part.entity_type == "region_or_state":
                assert gazetteer.region_of(piece, country), (piece, made.text)
            if wide_pools.PLACE_CODE.fullmatch(piece) and part.label_class == "REGION_OR_COUNTRY":
                assert part.entity_type == pooled.CODE_TYPE, (piece, made.text)


def test_a_province_code_of_italy_has_the_class_of_its_slot():
    """Item S12 of batch 5, in place of decision 12 of gate G3: the letter code in the region slot of an address has the class of the slot
    (class texts of LOCATION, REGION_OR_COUNTRY and POSTAL_CODE). The code of an Italian province (MI, RM, NU) in the region slot of a
    structured address is a value of the code type, class REGION_OR_COUNTRY ('NU' in 'ADR:;;Via Roma 12;Nuoro;NU;08100;Italia'; makers/contact.py,
    not a file of this package). Before, it was a district_or_county, class LOCATION, and the class text of POSTAL_CODE said REGION_OR_COUNTRY.
    The makers of this package make no province code under a label of a region: the list keeps the 110 codes only for the place links."""
    provinces = set(wide_pools.region_codes("IT"))
    assert len(provinces) >= 100 and {"MI", "RM", "NU"} <= provinces
    rng, in_the_slot = random.Random("province code"), Counter()
    region_types = [entity_type.id for entity_type in taxonomy.entity_types_of("REGION_OR_COUNTRY") if makers.serves(entity_type.id, "IT", "it")]
    assert {pooled.CODE_TYPE, "region_or_state", "country"} <= set(region_types)
    for type_id in (*region_types, "address_structured_syntax"):
        for index in range(600):
            context = pooled_tests.context_for(rng, type_id, "IT", taxonomy.LAYOUTS[index % len(taxonomy.LAYOUTS)], "FM"[index % 2])
            try:
                made = makers.make(type_id, rng, context)
            except makers.Unfit:
                continue
            spans = made.parts or (makers.Part(made.start, made.end, taxonomy.ENTITY[type_id].label_class, type_id),)
            in_the_slot.update((type_id, part.entity_type, part.label_class) for part in spans if made.text[part.start:part.end] in provinces)
    # only the region slot of the address holds the code of a province, and there it has the class of the slot
    assert set(in_the_slot) == {("address_structured_syntax", pooled.CODE_TYPE, "REGION_OR_COUNTRY")}, in_the_slot
    assert in_the_slot["address_structured_syntax", pooled.CODE_TYPE, "REGION_OR_COUNTRY"] >= 100, in_the_slot
