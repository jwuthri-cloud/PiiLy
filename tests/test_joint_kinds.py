"""Joint tests of package kinds (build round 5): what the kind step of the model shares with the v2 taxonomy (package taxonomy),
with wide_annotate (package annotator-core) and with wide_kinds and wide_remap (package remap). No network."""

import dataclasses
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from piily.synth import taxonomy, wide_annotate, wide_kinds, wide_remap
from piily.synth import wide_kind_model as k
from piily.synth.write import LANGUAGES
from piily.types import Doc, Span, write_jsonl

# The hashes of the kind prompt in build round 5. The prompt prints wide_kinds.MENTAL_HEALTH_TERMS, and that list changed between them.
GATE_PROMPT_SHA = "b9dcfae1dc3bdd0f558857c84bcaf22e1ecc622e958cc45dce41ef4661616da5"  # the kind gate: 300 documents, two runs; its text was not stored
EXTRA_PICK_PROMPT_SHA = "270336bec3c6b9f94f9ceba7904be5c5cefe31d3cc3035c9d3f5fccee3e15ec5"  # 116 documents picked by key words, two runs
# The prompt at the end of the fix round of wave 1: the one of the extra pick. The 300-document gate did not measure it: the lead
# compares the rows of the full kind run with the rows of the gate (results/logs/v2_build/kinds/compare_with_gate.py) before
# `wide_remap apply --kinds`.
FROZEN_PROMPT_SHA = EXTRA_PICK_PROMPT_SHA
GATE_FOLDER = Path(__file__).parents[1] / "results" / "logs" / "v2_build" / "kinds"


def span_of(text: str, value: str, label: str) -> Span:
    start = text.index(value)
    return Span(start, start + len(value), label)


# ---- the prompt is frozen ---------------------------------------------------------------------------

def test_the_prompt_is_the_frozen_one_and_the_kind_gate_measured_another():
    """The kind prompt is frozen after wave 1 (decision D37): a change of a rule, of KINDS or of wide_kinds.MENTAL_HEALTH_TERMS
    changes the hash. Rows of kinds.jsonl made before such a change do not go together with rows made after it (wide_remap refuses
    two hashes). The numbers of the kind gate are those of GATE_PROMPT_SHA, not of this hash. Change this value only together
    with a new kind run on the gate documents and its comparison with the rows of the gate."""
    assert k.PROMPT_SHA == FROZEN_PROMPT_SHA
    assert FROZEN_PROMPT_SHA != GATE_PROMPT_SHA


def kind_rows(folder: str) -> list[dict]:
    return [json.loads(line) for line in (GATE_FOLDER / folder / "kinds.jsonl").read_text(encoding="utf-8").splitlines()]


def test_the_rows_of_the_kind_gate_are_of_the_gate_prompt_and_not_of_the_frozen_one():
    """What ran with which prompt, read from the stored rows: the 300 gate documents with GATE_PROMPT_SHA, the 116 documents of the
    extra pick with EXTRA_PICK_PROMPT_SHA."""
    for folder, documents, sha in (("run_a", 300, GATE_PROMPT_SHA), ("run_b", 300, GATE_PROMPT_SHA),
                                   ("small_a", 116, EXTRA_PICK_PROMPT_SHA), ("small_b", 116, EXTRA_PICK_PROMPT_SHA)):
        rows = kind_rows(folder)
        assert len(rows) == documents and {row["prompt_sha"] for row in rows} == {sha}, folder


def without_terms(prompt: str) -> list[str]:
    """The lines of a kind prompt without the six lines of the mental-health terms."""
    return [line for line in prompt.split("\n") if not line.startswith(tuple(f"  {lang}: " for lang in LANGUAGES))]


def test_the_rule_text_is_the_one_of_the_stored_prompt_of_the_extra_pick():
    """The one prompt text of the gate runs that was stored. All but the term lines of the prompt of today is equal to it, so the
    runs of the extra pick measured the rule text of today, also when the term list changes after them."""
    stored = (GATE_FOLDER / "prompt_270336bec3c6.txt").read_text(encoding="utf-8")
    assert k.prompt_sha(stored) == EXTRA_PICK_PROMPT_SHA
    assert without_terms(stored) == without_terms(k.SYSTEM)
    assert len(stored.split("\n")) - len(without_terms(stored)) == len(LANGUAGES)


# ---- the kind table against the taxonomy ------------------------------------------------------------

@pytest.mark.parametrize("family", sorted(k.KIND_TYPES))
def test_every_type_of_the_table_is_in_the_taxonomy_and_its_class_is_in_the_family(family):
    for kind in k.KIND_TYPES[family]:
        assert kind in taxonomy.ENTITY, kind
        assert taxonomy.family(taxonomy.ENTITY[kind].label_class) == family, kind
        assert taxonomy.ENTITY[kind].label_class == k.KIND_CLASS[kind], kind


def test_the_classes_of_each_family_are_those_of_the_taxonomy():
    for family, classes in k.KINDS.items():
        assert set(classes) == set(taxonomy.FAMILIES.get(family, [family])), family
        for name in classes:
            assert name in taxonomy.CLASS


def test_the_table_has_every_find_family_of_the_annotator_but_date_and_amount():
    assert set(k.KIND_TYPES) == set(wide_annotate.FIND_CLASSES) - {"DATE", "AMOUNT"}


# Decision 10 of the lead at gate G3 (build round 5): the five annotator types of change S13 (wave 3, package pools-places) that the table
# of the kind step does not hold. wide_kind_model.py is frozen at PROMPT_SHA: a type in KIND_TYPES stands in the kind prompt, so adding
# one changes the hash, and the kind rows of the gate would not go together with new rows. Until the end of the freeze the kind step
# gives a span of such a type another type of its class (decision D37 accepts it). At the end of the freeze the five go into KIND_TYPES
# and this set must be empty: the check fails for a type of the set that the table holds.
NOT_IN_THE_FROZEN_TABLE = frozenset({
    "custody_adoption_or_care_status",  # MARITAL_STATUS
    "leave_or_absence_record",  # OCCUPATION
    "enrolment_status_or_field_of_study", "attendance_or_discipline_record",  # EDUCATION
    "maintenance_or_garnishment",  # INCOME
})


def check_the_table(kind_types: dict[str, tuple[str, ...]], entity_types: list) -> None:
    """An entity type with the source "annotator" has no value on a sheet, so only the kind step can give it: the table of the kind
    step holds every such type of its families, but the named exceptions of the freeze (NOT_IN_THE_FROZEN_TABLE), and none of those."""
    listed = {kind for types in kind_types.values() for kind in types}
    missing = {entity.id for entity in entity_types
               if entity.source == "annotator" and taxonomy.family(entity.label_class) in kind_types and entity.id not in listed}
    assert missing == NOT_IN_THE_FROZEN_TABLE, sorted(missing ^ NOT_IN_THE_FROZEN_TABLE)


def test_the_table_holds_every_annotator_type_that_the_taxonomy_has_today_in_these_families():
    check_the_table(k.KIND_TYPES, taxonomy.ENTITY_TYPES)


def test_the_check_of_the_table_fails_for_a_sixth_missing_type_and_for_an_exception_that_is_in_the_table():
    """The exception list is exact: a further annotator type that the table does not hold fails the check, and so does a type of the
    list once the table holds it (the list then must lose it)."""
    one = taxonomy.ENTITY["maintenance_or_garnishment"]
    assert one.id in NOT_IN_THE_FROZEN_TABLE and one.source == "annotator"
    with pytest.raises(AssertionError, match="a_sixth_type"):
        check_the_table(k.KIND_TYPES, [*taxonomy.ENTITY_TYPES, dataclasses.replace(one, id="a_sixth_type")])
    family = taxonomy.family(one.label_class)
    with pytest.raises(AssertionError, match=one.id):
        check_the_table({**k.KIND_TYPES, family: (*k.KIND_TYPES[family], one.id)}, taxonomy.ENTITY_TYPES)
    for entity_id in NOT_IN_THE_FROZEN_TABLE:  # each exception is an annotator type of a family of the table
        assert taxonomy.ENTITY[entity_id].source == "annotator" and taxonomy.family(taxonomy.ENTITY[entity_id].label_class) in k.KIND_TYPES, entity_id


# ---- code first: wide_kinds --------------------------------------------------------------------------

def test_the_real_code_types_every_date_and_amount_so_such_a_document_makes_no_call(tmp_path, monkeypatch):
    text = "Am 24.11.2026 um 2026-11-24T09:14:07+01:00 zahlte Ida Rau 40,00 EUR. Fällig im März 2027."
    values = [("24.11.2026", "DATE"), ("2026-11-24T09:14:07+01:00", "DATE"), ("Ida Rau", "PERSON_NAME"), ("40,00 EUR", "AMOUNT"), ("März 2027", "DATE")]
    spans = sorted(span_of(text, value, label) for value, label in values)
    types = ["person_full_name" if span.label == "PERSON_NAME" else "" for span in spans]
    doc = Doc("t-0", "wide_test", "de", text, spans, {"label_space": "v1", "span_types": types, "document_type": "health_discharge_summary", "layout": "prose"})
    write_jsonl(tmp_path / "docs.jsonl", [doc])

    def ask(client, prompt, max_tokens):
        raise AssertionError("a document of dates and amounts makes no call")

    monkeypatch.setattr(k, "ask", ask)
    summary = k.run(None, tmp_path / "docs.jsonl", tmp_path / "out", workers=1)
    assert summary["written"] == 1 and summary["calls"] == 0 and summary["failed"] == 0


@pytest.mark.parametrize(("text", "value", "layout"), [
    ("Geburtsort: Kassel", "Kassel", "form"),
    ("M. Roux, né à Lille, habite Lyon.", "Lille", "prose"),
    ("nombre,lugar de nacimiento,ciudad\nAna Ruiz,Puebla,Toluca", "Puebla", "csv"),
    # final step, item 1: the cue forms that code reads since the step
    ("Née et élevée à Roubaix, elle vit seule.", "Roubaix", "prose"),
    ("La signora è nata e cresciuta in provincia di Rovigo.", "Rovigo", "prose"),
    ("Nací y me crié en Rosario.", "Rosario", "prose"),
    ("Nasci e cresci na cidade de Salto.", "Salto", "prose"),
])
def test_where_code_sees_a_birth_place_the_check_of_the_model_answer_sees_the_cue_too(text, value, layout):
    place = span_of(text, value, "LOCATION")
    assert wide_kinds.code_kind(text, place, layout) == "place_of_birth"
    assert k.has_birth_cue(text, place)


@pytest.mark.parametrize(("text", "value"), [
    ("Geb.-Ort: Kassel", "Kassel"),
    ("Natif de Bretagne, il a étudié à Rennes.", "Rennes"),  # code: a cue farther back; the check had no word "natif"
    ("Nativo di un piccolo paese vicino a Bari.", "Bari"),
    ("Segun el acta nacio en Puebla.", "Puebla"),
    ("Edson relata ter nascido em cidade do interior de Minas Gerais.", "Minas Gerais"),
    ("She was born in Leeds and lives in York.", "York"),
    ("Place of Birth:\n| Flagstaff |", "Flagstaff"),
    ("birthCountry: Chile", "Chile"),
    ("Sie ist in Graz geboren.", "Graz"),
    ("date of birth 1990, lives in Leeds", "Leeds"),  # no cue for code; the weak guard of the check lets it pass
])
def test_a_place_with_a_birth_place_cue_of_code_near_or_far_passes_the_check_of_the_model_answer(text, value):
    """Code leaves a place with a cue farther back to the model. If the model then says place_of_birth, the check must not refuse it
    for the lack of a cue. (Measured on train_wide_r2r3 in the fix round: 0 of 419 places with a cue of code fail the check.)"""
    place = span_of(text, value, "LOCATION")
    if wide_kinds.birth_place_cue(text, place, "form") is not None:
        assert k.has_birth_cue(text, place)


def test_the_cue_forms_of_code_are_cue_forms_of_the_check():
    for words in ("native of Leeds", "natif de Lille", "nativo di Bari", "nacio en Puebla", "Geburtsland", "naturalidade", "lieu de naissance"):
        assert wide_kinds.BIRTH_PLACE_CUE.search(words) and k.birth_word(words), words


@pytest.mark.parametrize("words", ["née et élevée à Lille", "né et a grandi à Lille", "nato e cresciuto a Bari", "nací en Puebla", "nasci em Braga"])
def test_the_cue_forms_of_the_final_step_are_cue_forms_of_code_and_of_the_check(words):
    """Final step, item 1: the frozen kind model reads the cue of code (birth_word), so a new form of code is a form of the check too."""
    assert wide_kinds.BIRTH_PLACE_CUE.search(words) and k.birth_word(words), words


def test_the_types_that_code_gives_in_the_two_split_families_are_types_of_the_table():
    cases = [("Diagnose: E11.9", "E11.9", "HEALTH"), ("Befund: Demenz", "Demenz", "HEALTH"), ("Land: Brasil", "Brasil", "LOCATION"),
             ("Region: Bayern", "Bayern", "LOCATION"), ("Reise durch Europe", "Europe", "LOCATION"), ("Geburtsort: Kassel", "Kassel", "LOCATION")]
    for text, value, family in cases:
        kind = wide_kinds.code_kind(text, span_of(text, value, family), "form")
        assert kind in k.KIND_TYPES[family], (value, kind)


def test_the_prompt_prints_every_mental_health_term_of_wide_kinds():
    for terms in wide_kinds.MENTAL_HEALTH_TERMS.values():
        for term in terms:
            assert term in k.SYSTEM


def test_the_kind_call_gives_no_answer_at_the_token_limit_also_when_a_text_block_stands_before_the_cut():
    """Final step, item 3: the kind call (frozen in this step) reads its response through write.finished_answer, whose rule is now strict
    for every caller that does not ask for the old rule. A cut after a text block is an unusable answer: model_kinds asks once more."""
    usage = SimpleNamespace(input_tokens=7, cache_creation_input_tokens=None, cache_read_input_tokens=9000, output_tokens=3)
    content = [SimpleNamespace(type="text", text='{"kinds": []}'), SimpleNamespace(type="thinking", thinking="...")]
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **request: SimpleNamespace(stop_reason="max_tokens", content=content, usage=usage)))
    answer, used = k.ask(client, "the prompt", max_tokens=9000)
    assert answer is None and used["output_tokens"] == 3


# ---- the rows of the command and wide_remap ----------------------------------------------------------

def test_a_row_of_the_command_types_the_spans_of_the_document_in_wide_remap(tmp_path, monkeypatch):
    text = "Patientin: Ida Rau. Befund: Fieber, Metformin 850 mg zweimal täglich. Wohnort: Graz, Österreich."
    values = [("Ida Rau", "PERSON_NAME", "person_full_name"), ("Fieber", "HEALTH", ""), ("Metformin 850 mg zweimal täglich", "HEALTH", ""),
              ("Graz", "LOCATION", ""), ("Österreich", "LOCATION", "")]
    spans = sorted(span_of(text, value, label) for value, label, _ in values)
    meta = {"label_space": "v1", "span_types": [kind for _, _, kind in values], "document_type": "health_discharge_summary", "layout": "prose",
            "annotated_classes": ["HEALTH", "LOCATION"]}
    doc = Doc("t-0", "wide_test", "de", text, spans, meta)
    write_jsonl(tmp_path / "docs.jsonl", [doc])
    answer = {"kinds": [{"number": 1, "type": "symptom_or_clinical_finding"}, {"number": 2, "type": "medication_dose"}, {"number": 3, "type": "city"}]}
    monkeypatch.setattr(k, "ask", lambda client, prompt, max_tokens: (answer, {"input_tokens": 1, "output_tokens": 1}))
    assert k.run(None, tmp_path / "docs.jsonl", tmp_path / "out", workers=1)["failed"] == 0
    row = json.loads((tmp_path / "out" / "kinds.jsonl").read_text())
    assert row["types"] == {"1": "symptom_or_clinical_finding", "2": "medication_dose", "3": "city"}  # the country has its type from code

    relabelled = wide_remap.relabel_doc(doc, row)
    assert [span.label for span in sorted(relabelled.spans)] == ["PERSON_NAME", "HEALTH_CONDITION", "MEDICATION", "LOCATION", "REGION_OR_COUNTRY"]
    assert relabelled.meta["span_types"] == ["person_full_name", "symptom_or_clinical_finding", "medication_dose", "city", "country"]
    assert relabelled.meta["relabel"]["steps"] == [1, 2]
