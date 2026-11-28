"""Joint tests of package taxonomy (build round 5): what the class texts and the entity types of label space v2 promise, checked on the
code of the other packages of wave 1 (gen-names, annotator-core, remap, kinds). They may be red inside the wave; the lead runs them at
gate G1. No network."""

import pytest

from piily.synth import taxonomy

ANNOTATED = [label_class.name for label_class in taxonomy.CLASSES if label_class.completion == "annotated"]
NEW_HEALTH_TYPES = ("tobacco_use", "alcohol_use", "drug_use", "substance_use_treatment", "addiction_or_dependence", "psychotherapy_or_psychiatric_care",
                    "self_harm_or_suicidality")


def spans_of(entity_id: str) -> list[str]:
    return [span for form in taxonomy.ENTITY[entity_id].formats for span in taxonomy.spans_of(form)]


def test_the_generator_imports_with_the_v2_taxonomy():
    """The import checks of the sheet builder, the writer and the annotator pass read the class list (package gen-names, annotator-core)."""
    import piily.synth.makers  # noqa: F401
    import piily.synth.wide_annotate  # noqa: F401
    import piily.synth.wide_post  # noqa: F401
    import piily.synth.wide_sheets  # noqa: F401
    import piily.synth.wide_write  # noqa: F401


def test_the_annotator_finds_by_family_and_labels_the_27_annotated_classes():
    from piily.synth import wide_annotate

    assert list(wide_annotate.ANNOTATED) == ANNOTATED and len(ANNOTATED) == 27
    families = list(dict.fromkeys(taxonomy.family(name) for name in ANNOTATED))
    assert sorted(wide_annotate.FIND_CLASSES) == sorted(families) and len(families) == 18


def test_the_find_prompt_is_the_one_that_the_find_gate_measured():
    """Lead decision 1 of gate G3: the find prompt is frozen for the pilot. Its text is built from taxonomy.py (the class texts, the
    module text, the names, notes, formats and examples of the entity types of the annotated classes), so an edit there can move it
    without a word. The find gate (results/logs/v2_build/find_gate3/, 249 documents, about 1,900 model calls) measured this hash: a
    prompt with another hash needs the gate again, and then this line takes the new hash."""
    import hashlib

    from piily.synth import wide_annotate

    assert hashlib.sha256(wide_annotate.SYSTEM.encode()).hexdigest()[:12] == "fa5c7ad17e17", len(wide_annotate.SYSTEM)


def test_the_kind_step_can_give_every_annotated_class_and_every_new_type():
    """SUBSTANCE_USE has annotator types only: a span of it exists only when the kind step offers its types."""
    from piily.synth import wide_kind_model, wide_kinds

    offered = {kind for kinds in wide_kind_model.KIND_TYPES.values() for kind in kinds}
    assert set(NEW_HEALTH_TYPES) <= set(wide_kind_model.KIND_TYPES["HEALTH"])
    by_model = {taxonomy.ENTITY[kind].label_class for kind in offered}
    by_code = {"TIMESTAMP", "DATE", taxonomy.ENTITY[wide_kinds.ONE_TYPE["AMOUNT"]].label_class, "REGION_OR_COUNTRY", "PLACE_OF_BIRTH"}  # rules a to d of the code step
    assert set(ANNOTATED) <= by_model | by_code, sorted(set(ANNOTATED) - by_model - by_code)


@pytest.mark.parametrize("term", ["depression", "anxiety disorder", "bipolar disorder", "schizophrenia", "eating disorder", "dementia", "ADHD",
                                  "autism spectrum disorder", "dyslexia", "burnout", *spans_of("psychotherapy_or_psychiatric_care"),
                                  *spans_of("self_harm_or_suicidality"), *spans_of("mental_health_condition")])
def test_the_fixed_list_of_the_kind_step_holds_the_terms_of_the_class_text(term):
    from piily.synth import wide_kinds

    assert wide_kinds.is_mental_health_term(term)


@pytest.mark.parametrize("term", ["Alzheimer's disease", "Parkinson's disease", "insomnia", "stressed", "type 2 diabetes", *spans_of("addiction_or_dependence"),
                                  *spans_of("therapy_or_care_service")])
def test_the_fixed_list_of_the_kind_step_leaves_out_what_the_class_text_puts_elsewhere(term):
    from piily.synth import wide_kinds

    assert not wide_kinds.is_mental_health_term(term)


def test_the_gazetteer_types_the_examples_of_the_place_classes():
    from piily.synth import gazetteer

    for area in spans_of("supranational_area"):
        assert gazetteer.kind(area) == "supranational_area", area
    assert gazetteer.kind("Deutschland") == "country" and gazetteer.kind("Ohio") == "region_or_state"
    for tie in ("Berlin", "Genève", "New York", "Luxembourg"):  # a name that is a town and a region is LOCATION unless the text marks the region
        assert gazetteer.kind(tie) is None, tie
    assert gazetteer.kind("Lyon") is None


def test_code_types_a_date_as_the_class_texts_say():
    from piily.synth import wide_kinds

    for stamp in ("2025-03-04T10:22:01Z", "11-29 09:14:02.113", "20220227101500", "3 Mar 2026 09:14:02 +0100", "9/23/26, 8:58 PM", "15/01/2023, 21.28 h",
                  *spans_of("datetime_timestamp")):
        assert stamp in taxonomy.CLASS["TIMESTAMP"].definition or stamp in spans_of("datetime_timestamp")
        assert wide_kinds.date_kind(stamp) == "datetime_timestamp", stamp
    for date in ("24/11/2026", "24 novembre 2026", "2026-11-24", "30/09/2024"):  # no clock time inside the span: DATE
        assert taxonomy.ENTITY[wide_kinds.date_kind(date)].label_class == "DATE", date
    assert wide_kinds.date_kind("mars 2024") == "date_partial"
