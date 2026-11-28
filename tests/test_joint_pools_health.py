"""Package pools-health (build round 5, wave 2): the tests that need the field labels of the label run of the lead (rules C10 and C11).

The lists of label space v2 (tests/test_makers_pooled.py NEW_TYPES) got their field labels with the label run of gate 2. Since then
tests/test_makers_pooled.py makes every new type in every country with the real labels (test_300_draws) and checks the label ids and the
jobs of the builder in the strict form; this file keeps what joins this package with the others.
"""

import pytest
import test_makers_pooled as pooled_tests

from piily.synth import makers, taxonomy
from piily.synth.makers import common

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
