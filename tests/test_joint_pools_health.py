"""Package pools-health (build round 5, wave 2): the tests that need the field labels of the label run of the lead (rules C10 and C11).

The lists of label space v2 (tests/test_makers_pooled.py NEW_TYPES) got their field labels with the label run of gate 2. Since then
tests/test_makers_pooled.py makes every new type in every country with the real labels (test_300_draws) and checks the label ids and the
jobs of the builder in the strict form; this file keeps what joins this package with the others.
"""

import pytest
import test_makers_pooled as pooled_tests

from piily.synth import makers, taxonomy, wide_pools, wide_sheets
from piily.synth.makers import common, pooled

NEW_PAIRS = [(type_id, country) for type_id in pooled_tests.NEW_TYPES for country in taxonomy.COUNTRY_KEYS]
# The classes that the new lists serve: decision D41 gives each a target per language.
PLANTED_CLASSES = ("SUBSTANCE_USE", "MENTAL_HEALTH", "GENETIC_DATA")


def test_every_new_list_is_served_with_the_real_labels():
    unserved = [pair for pair in NEW_PAIRS if not makers.serves(pair[0], pair[1], pooled_tests.LANGUAGE_OF[pair[1]])]
    assert not unserved
    assert not [pair for pair in NEW_PAIRS if len(common.field_labels(pair[0], pooled_tests.LANGUAGE_OF[pair[1]], pair[1])) < 2]


@pytest.mark.parametrize("label_class", PLANTED_CLASSES)
def test_a_planted_class_has_three_served_types_in_every_language(label_class):
    """Pins of package sampler (NO_SHEET_VALUE): SUBSTANCE_USE has sheet values in the six languages after this package and the label run."""
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        served = [entity_type.id for entity_type in taxonomy.entity_types_of(label_class) if entity_type.source == "pool"
                  and all(makers.serves(entity_type.id, country, language) for country in countries)]
        assert len(served) >= 3, (label_class, language, served)


@pytest.fixture(scope="module")
def plan():
    return wide_sheets.build_sheets("joint_pools_pieces", 300, 11)  # 1,800 sheets, in memory only


def test_no_sheet_piece_of_an_annotated_list_starts_with_a_word_that_stays_outside(plan):
    """Item S11 of batch 5, with package sheets (the sheet builder copies the piece of the maker). Gate of pilot 5: 47 of 93 missed sheet spans
    were the same thing with other ends, because the sheet piece held a verb, an answer word or a negation word ('inyecta heroína' / 'heroína',
    'sem vacinas' / 'vacinas'). No labelled piece of a list type of an annotated class starts with a word of pooled.OUTSIDE_FIRST_WORDS, in a
    value and in a block, but for the statuses of pooled.WHOLE_STATUS_TERMS."""
    lists = set(pooled_tests.ANNOTATED_LISTS)
    pieces = [(sheet.lang, piece.entity_type, holder.text[piece.start:piece.end]) for sheet in plan for holder in (*sheet.values, *sheet.blocks)
              for piece in holder.pieces if piece.entity_type in lists]
    assert len(pieces) > 2000 and len({entity_type for _, entity_type, _ in pieces}) > 50  # measured: 2,641 pieces
    assert not [piece for piece in pieces if pooled.outside_word(piece[2], piece[0])]


def test_no_sheet_piece_of_a_disability_is_an_aid_or_a_device(plan):
    """Item 7 of the final step, with package sheets. Pilot 5b: the sheet span 'Beeinträchtigung: [Toilettenstuhl]' had the class
    HEALTH_CONDITION, and the find prompt gives an aid in words the class MEDICAL_PROCEDURE (1 of 16 planned disability values; the plan of this
    test held 4 such pieces with the lists before the step: 'canne blanche', 'bastón' and 'prótese de perna' twice). No piece of
    disability_or_impairment on a plan is a value of the list of medical_device_or_implant of its language, and none is a bare aid by the word
    list of the builder."""
    devices = {language: {entry["value"].casefold() for entry in pooled_tests.saved_entries(language, "medical_device_or_implant")} for language in taxonomy.LANGUAGE_COUNTRIES}
    pieces = [(sheet.lang, holder.text[piece.start:piece.end]) for sheet in plan for holder in (*sheet.values, *sheet.blocks)
              for piece in holder.pieces if piece.entity_type == "disability_or_impairment"]
    assert len(pieces) >= 30 and {language for language, _ in pieces} == set(taxonomy.LANGUAGE_COUNTRIES)
    assert not [piece for piece in pieces if piece[1].casefold() in devices[piece[0]]]
    assert not [piece for piece in pieces if wide_pools.BARE_AID.match(piece[1])]
