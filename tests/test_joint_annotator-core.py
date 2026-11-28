"""Joint tests of package annotator-core (build round 5, wave 1): the annotator with the real kind code of package remap
(wide_kinds, gazetteer) and the real kind call of package kinds (wide_kind_model), without a network. The lead runs them at gate G1."""

import pytest

from piily.synth import taxonomy, wide_kind_model, wide_kinds
from piily.synth import wide_annotate as w
from piily.synth.wide_types import LABEL_SPACE, WideSheet
from piily.types import Span

USAGE = {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 9000, "output_tokens": 40}
SHEET = WideSheet(id="s1", lang="de", country="DE", document_type="health_discharge_summary", writer="claude-haiku-5-5", words=50, date="2025-08-22",
                  topic="a visit", persons=[], values=[])
# What wide_kinds.code_kind can give, by family (decision D37, step 8, rules a to f).
CODE_TYPES = {
    "DATE": ("datetime_timestamp", "date_partial", "date_event"), "AMOUNT": ("monetary_amount",),
    "LOCATION": ("place_of_birth", "country", "region_or_state", "supranational_area"),
    "HEALTH": ("diagnosis_code", "treatment_code", "mental_health_condition"),
}


def span_of(text: str, value: str, label: str) -> Span:
    start = text.index(value)
    return Span(start, start + len(value), label)


def test_the_generator_writes_label_space_v2():
    assert LABEL_SPACE == "v2"  # package gen-names; sheet_spans() and the gate read documents of this space


def test_every_find_family_gets_its_kind_from_code_or_from_the_model():
    """The model types no date and no amount (wide_kind_model raises for such a span), so code must type every span of these families."""
    assert set(wide_kind_model.KIND_TYPES) | {"DATE", "AMOUNT"} == set(w.FIND_CLASSES)
    for text in ("x", "sometime last spring", "24/11/2026", "mars 2024", "2026-11-24T09:14:07+01:00", "about forty quid"):
        for family in ("DATE", "AMOUNT"):
            assert wide_kinds.code_kind(text, Span(0, len(text), family), "prose") in CODE_TYPES[family], (family, text)


@pytest.mark.parametrize("family, kind", [(family, kind) for table in (wide_kind_model.KIND_TYPES, CODE_TYPES) for family, kinds in table.items() for kind in kinds])
def test_every_type_of_the_kind_step_gives_a_class_of_the_family_of_its_span(family, kind):
    """annotate() raises ValueError for a type of another family: no type that code or the model may give can do that."""
    assert w.FAMILY[taxonomy.ENTITY[kind].label_class] == family


def test_the_types_of_the_kind_step_reach_every_annotated_class():
    """A class that no kind can give would get no span of the pass. TIMESTAMP and the health classes come from code and model together."""
    reached = {taxonomy.ENTITY[kind].label_class for table in (wide_kind_model.KIND_TYPES, CODE_TYPES) for kinds in table.values() for kind in kinds}
    assert set(w.ANNOTATED) <= reached and reached - set(w.ANNOTATED) == {"MEDICAL_CODE"}


def test_annotate_runs_the_find_steps_the_kind_code_and_the_kind_call(monkeypatch):
    text = ("2026-03-02 09:14:07 Anna Keller aus Bayern, geboren in Kassel, wohnt in Graz. Metformin 850 mg, Depression, Husten.\n"
            "Termin am 3. März 2026, 40 Euro.")
    given = [span_of(text, "Anna Keller", "PERSON_NAME"), span_of(text, "Metformin 850 mg", "MEDICATION")]
    first = {"candidates": [{"number": 1, "class": "DATE"}, {"number": 2, "class": "AMOUNT"}], "spans": [
        {"class": "LOCATION", "quote": "Bayern", "context": "Keller aus Bayern, geboren"}, {"class": "LOCATION", "quote": "Kassel", "context": "geboren in Kassel,"},
        {"class": "LOCATION", "quote": "Graz", "context": "wohnt in Graz."}, {"class": "HEALTH", "quote": "Depression", "context": "850 mg, Depression, Husten"},
        {"class": "HEALTH", "quote": "Husten", "context": "Depression, Husten."}]}
    find_answers, kind_prompts = [first, {"wrong": [], "missed": []}], []
    monkeypatch.setattr(w, "ask", lambda client, prompt, schema, effort, max_tokens: (find_answers.pop(0), dict(USAGE)))

    def kind_ask(client, prompt, max_tokens):
        kind_prompts.append(prompt)
        return {"kinds": [{"number": 1, "type": "city"}, {"number": 2, "type": "symptom_or_clinical_finding"}]}, dict(USAGE)

    monkeypatch.setattr(wide_kind_model, "ask", kind_ask)
    result = w.annotate(None, SHEET, text, given)
    assert [(span.label, text[span.start:span.end], kind) for span, kind in result.types.items()] == [
        ("TIMESTAMP", "2026-03-02 09:14:07", "datetime_timestamp"), ("REGION_OR_COUNTRY", "Bayern", "region_or_state"),
        ("PLACE_OF_BIRTH", "Kassel", "place_of_birth"), ("LOCATION", "Graz", "city"), ("MENTAL_HEALTH", "Depression", "mental_health_condition"),
        ("HEALTH_CONDITION", "Husten", "symptom_or_clinical_finding"), ("DATE", "3. März 2026", "date_event"), ("AMOUNT", "40 Euro", "monetary_amount")]
    assert result.dropped == [] and result.usage == {key: 3 * count for key, count in USAGE.items()} | {"calls": 3}
    # code typed 6 of the 8 new spans; the one kind call numbers the other two and shows the rest of the document as marks with family names
    assert len(kind_prompts) == 1 and "wohnt in ⟦1:LOCATION|Graz⟧. ⟦HEALTH|Metformin 850 mg⟧, ⟦HEALTH|Depression⟧, ⟦2:HEALTH|Husten⟧." in kind_prompts[0]
    assert "⟦DATE|2026-03-02 09:14:07⟧ ⟦PERSON_NAME|Anna Keller⟧ aus ⟦LOCATION|Bayern⟧, geboren in ⟦LOCATION|Kassel⟧" in kind_prompts[0]


def test_a_document_of_dates_and_amounts_reaches_no_kind_call(monkeypatch):
    text = "2026-03-02 09:14:07 paid EUR 35.00 on 22 August 2025, due mars 2026."
    first = {"candidates": [{"number": 1, "class": "AMOUNT"}, {"number": 2, "class": "DATE"}, {"number": 3, "class": "DATE"}], "spans": []}
    find_answers = [first, {"wrong": [], "missed": []}]
    monkeypatch.setattr(w, "ask", lambda client, prompt, schema, effort, max_tokens: (find_answers.pop(0), dict(USAGE)))
    monkeypatch.setattr(wide_kind_model, "ask", lambda client, prompt, max_tokens: pytest.fail("a kind call was made"))
    result = w.annotate(None, SHEET, text, [])
    assert [(span.label, kind) for span, kind in result.types.items()] == [
        ("TIMESTAMP", "datetime_timestamp"), ("AMOUNT", "monetary_amount"), ("DATE", "date_event"), ("DATE", "date_partial")]
    assert result.usage["calls"] == 2


def test_the_kind_call_that_fails_twice_gives_the_tokens_of_all_calls(monkeypatch):
    text = "Anna Keller wohnt in Graz."
    first = {"candidates": [], "spans": [{"class": "LOCATION", "quote": "Graz", "context": "wohnt in Graz."}]}
    find_answers = [first, {"wrong": [], "missed": []}]
    monkeypatch.setattr(w, "ask", lambda client, prompt, schema, effort, max_tokens: (find_answers.pop(0), dict(USAGE)))
    monkeypatch.setattr(wide_kind_model, "ask", lambda client, prompt, max_tokens: ({"kinds": [{"number": 1, "type": "diagnosis_or_condition"}]}, dict(USAGE)))
    with pytest.raises(w.NotPlaced, match="kinds not placed") as problem:
        w.annotate(None, SHEET, text, [span_of(text, "Anna Keller", "PERSON_NAME")])
    assert problem.value.usage["calls"] == 4 and problem.value.usage["output_tokens"] == 160
