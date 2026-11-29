"""Joint tests of package rules-2 (build round 5, wave 3). They need what other packages of the wave add (rule C10), so the lead runs them at
gate G3: the reference tags of a bank message in the tables of package legal-dates (lead decision B12: SYNTAX_TAGS and HEAD_REFERENCES) and the INCOME entity type for a
maintenance payment or a garnishment of package pools-places. No test calls a model."""

import datetime
import hashlib
import random
import re
from types import SimpleNamespace

import pytest

from piily.synth import taxonomy
from piily.synth import wide_annotate as w
from piily.synth.makers import registry_finance


@pytest.mark.parametrize("tag", [":20:", "MsgId", "PmtInfId", "EndToEndId"])
def test_the_makers_write_a_reference_number_under_each_reference_tag_of_a_bank_message(tag):
    """Lead decision B12: ':20:', MsgId, PmtInfId and EndToEndId are REFERENCE_NUMBER. The class text says so (package rules-2); the tables of
    the makers (package legal-dates) must put an entity type of that class under each tag, so that code labels the value from the sheet."""
    assert f"'{tag}'" in taxonomy.CLASS["REFERENCE_NUMBER"].definition or tag in taxonomy.CLASS["REFERENCE_NUMBER"].definition
    classes = {taxonomy.ENTITY[entity_type].label_class for tags_of_types in registry_finance.SYNTAX_TAGS.values()
               for entity_type, formats in tags_of_types.items() if any(tag in tags for tags in formats.values())}
    # the references in the head of a file, outside its records (MsgId and PmtInfId of an ISO 20022 file), stand in a table of their own
    classes |= {taxonomy.ENTITY[registry_finance.HEAD_REFERENCE_TYPE].label_class for tags in registry_finance.HEAD_REFERENCES.values() if tag in tags}
    assert classes == {"REFERENCE_NUMBER"}, (tag, classes)


def test_the_sheet_builder_gets_the_head_references_of_a_payment_file_as_reference_numbers():
    """The fix round of wave 3: legal-dates built MsgId and PmtInfId in registry_finance.HEAD_REFERENCES (head_references makes one value of
    HEAD_REFERENCE_TYPE per tag, with the tag as its cue), not in SYNTAX_TAGS, which the test above read alone."""
    context = SimpleNamespace(document_type="banking_iso20022_file", today=datetime.date(2026, 3, 18))
    made = registry_finance.head_references(random.Random(5), context)
    assert [value.cue for value in made] == ["MsgId", "PmtInfId"] and all(value.value for value in made)
    assert taxonomy.ENTITY[registry_finance.HEAD_REFERENCE_TYPE].label_class == "REFERENCE_NUMBER"
    assert registry_finance.head_references(random.Random(5), SimpleNamespace(document_type="banking_mt940_statement", today=context.today)) == []


def test_the_income_type_for_a_maintenance_payment_or_a_garnishment_stands_in_the_find_prompt_and_fits_the_rule():
    """Lead decision at gate G2 (rules-2 batch): a maintenance payment and a garnishment of wages are INCOME. The class text of INCOME and the
    rule 'More kinds of status' say so; package pools-places adds the entity type, and the find prompt prints it with the class.
    Fix round: the examples of the type show the term as the span ('verse une [pension alimentaire]'), and the rule of wave 2 showed the amount
    alone. One form now, as the spec says for the type (the term) and for the candidate (the amount): both are INCOME spans. So no example
    may show an amount outside a span."""
    entity_type = taxonomy.ENTITY["maintenance_or_garnishment"]
    assert entity_type.label_class == "INCOME" and f"  - {entity_type.name}: " in w.class_text("INCOME")
    assert "a maintenance payment and a garnishment of the wages of a person" in taxonomy.CLASS["INCOME"].definition
    rule = next(text for text in w.SHARPENED_RULES if text.startswith("More kinds of status."))
    assert "A maintenance payment and a garnishment of the wages of one person are INCOME, not AMOUNT" in rule
    assert "The term is a span too, as the examples of INCOME show, and the amount after it is a span of its own" in rule
    for form in entity_type.formats:  # as in the cases of the rule ("[maintenance] of [£350] a month")
        assert taxonomy.spans_of(form) and not re.search(r"\d", re.sub(r"\[[^\]]*\]", "", form.partition(": ")[2])), form


def test_the_find_prompt_is_frozen_for_the_pilot():
    """The pin of the find prompt of the annotator (wide_annotate.SYSTEM): its hash and its length. taxonomy.py builds a part of the
    text (the class texts, HEALTH_COMMON, three paragraphs of the module text, and the names, notes, formats and examples of the entity
    types of the annotated classes), so an edit there moves the hash without an edit of wide_annotate.py."""
    # the find prompt of the final step before the run (lead decision of 2026-11-28, items 1 to 8); no gate has measured this hash
    # yet: the paired gate on the 300 pilot-5 documents measures it after the freeze. A later change of the hash needs that gate again
    assert (hashlib.sha256(w.SYSTEM.encode()).hexdigest()[:12], len(w.SYSTEM)) == ("a8baac68e932", 115749)
