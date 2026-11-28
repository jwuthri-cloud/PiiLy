import copy
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from piily import policy
from piily.synth import wide_remap
from piily.synth.wide_remap import KIND_CLASS, V1_TYPE_CLASS, apply, relabel, relabel_doc, v1_sheets
from piily.types import Doc, Span, read_jsonl, write_jsonl

ROOT = Path(__file__).resolve().parents[1]
V1_ANNOTATED = ["AGE", "GENDER", "NATIONALITY", "MARITAL_STATUS", "OCCUPATION", "EDUCATION", "INCOME", "PHYSICAL_DESCRIPTION", "ETHNICITY", "RELIGION",
                "POLITICAL_OR_UNION", "SEXUAL_ORIENTATION", "HEALTH", "CRIMINAL_RECORD", "ORGANIZATION", "LOCATION", "DATE", "AMOUNT"]
PROMPT = "a" * 64


def v1_doc(parts: list[tuple[str, str, str]], doc_id: str = "t-0", country: str = "DE", layout: str = "prose", lang: str = "de") -> Doc:
    """A v1 document whose text is the values with their class and entity type ("" for a span of the annotator pass), one per line."""
    text, spans, types = "", [], []
    for value, label, entity_type in parts:
        text += f"Wert {len(spans)}: "
        spans.append(Span(len(text), len(text) + len(value), label))
        types.append(entity_type)
        text += value + " .\n"
    meta = {"label_space": "v1", "span_types": types, "annotated_classes": list(V1_ANNOTATED), "country": country,
            "document_type": "health_discharge_summary", "domain": "health", "layout": layout, "writer": "claude-sonnet-5-5", "variations": [], "post_applied": []}
    return Doc(doc_id, "wide_test", lang, text, spans, meta)


def labels(doc: Doc) -> list[tuple[str, str, str, str]]:
    """(text, class, entity type, source) of each span."""
    return [(doc.text[span.start:span.end], span.label, kind, source)
            for span, kind, source in zip(doc.spans, doc.meta["span_types"], doc.meta["span_sources"], strict=True)]


def kinds_row(doc: Doc, types: dict[str, str], prompt: str = PROMPT) -> dict:
    return {"id": doc.id, "text_sha256": hashlib.sha256(doc.text.encode()).hexdigest(), "prompt_sha": prompt, "types": types, "usage": {}}


# ---- the tables ----

def test_the_table_of_moved_types_has_the_76_ids_of_the_architect_file() -> None:
    moves = json.loads((ROOT / "results/logs/v2_build/architect/v1_type_moves.json").read_text())
    assert len(V1_TYPE_CLASS) == 76
    assert V1_TYPE_CLASS == {entity_type: move["v2_class"] for entity_type, move in moves.items()}


def test_a_type_of_both_tables_has_one_class() -> None:
    assert all(V1_TYPE_CLASS[kind] == KIND_CLASS[kind] for kind in set(V1_TYPE_CLASS) & set(KIND_CLASS))
    assert {"datetime_timestamp", "date_event", "date_partial", "monetary_amount", "place_of_birth", "country", "region_or_state", "supranational_area",
            "diagnosis_code", "treatment_code", "mental_health_condition", "addiction_or_dependence", "district_or_county"} <= set(KIND_CLASS)


# ---- relabel_doc: one span per rule ----

@pytest.mark.parametrize(("value", "v1_class", "entity_type", "country", "expected"), [
    # 1. the table of moved types; every other type keeps its class
    ("078-05-1120", "GOVERNMENT_ID", "us_ssn", "US", ("SOCIAL_SECURITY_NUMBER", "us_ssn")),
    ("12 345 678 901", "GOVERNMENT_ID", "de_steuer_id", "DE", ("TAX_ID", "de_steuer_id")),
    ("G 2459/2002", "CASE_NUMBER", "civil_registry_record_number", "DE", ("NATIONAL_ID", "civil_registry_record_number")),
    ("BIO-77120", "CUSTOMER_ID", "biometric_template_reference", "DE", ("BIOMETRIC_ID", "biometric_template_reference")),
    ("XK4T9Q", "REFERENCE_NUMBER", "flight_booking_reference", "DE", ("TRAVEL_BOOKING_REFERENCE", "flight_booking_reference")),
    ("Kassel", "LOCATION", "place_of_birth", "DE", ("PLACE_OF_BIRTH", "place_of_birth")),
    ("Italien", "LOCATION", "country", "DE", ("REGION_OR_COUNTRY", "country")),
    ("ITA", "LOCATION", "country", "DE", ("REGION_OR_COUNTRY", "country")),
    ("Metformin", "HEALTH", "medication_name", "DE", ("MEDICATION", "medication_name")),
    ("E11.9", "HEALTH", "diagnosis_code", "DE", ("MEDICAL_CODE", "diagnosis_code")),
    ("Ida Rau", "PERSON_NAME", "person_full_name", "DE", ("PERSON_NAME", "person_full_name")),
    ("Graz", "LOCATION", "city", "AT", ("LOCATION", "city")),
    ("03.05.2024", "DATE", "date_of_care_event", "DE", ("DATE", "date_of_care_event")),
    # 2. region_or_state: the gazetteer, a code, or below the first level
    ("Bayern", "LOCATION", "region_or_state", "DE", ("REGION_OR_COUNTRY", "region_or_state")),
    ("BY", "LOCATION", "region_or_state", "DE", ("REGION_OR_COUNTRY", "region_or_state")),
    ("NSW", "LOCATION", "region_or_state", "AU", ("REGION_OR_COUNTRY", "region_or_state")),
    ("St", "LOCATION", "region_or_state", "AT", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Baden-W&#252;rttemberg", "LOCATION", "region_or_state", "DE", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Georgia", "LOCATION", "region_or_state", "US", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Haute-Savoie", "LOCATION", "region_or_state", "FR", ("LOCATION", "district_or_county")),
    ("Burgos", "LOCATION", "region_or_state", "ES", ("LOCATION", "district_or_county")),
    ("St", "LOCATION", "region_or_state", "DE", ("LOCATION", "district_or_county")),
    # a region of the state of the document that is also a town or a plain word: the type says that it is the region
    ("Zürich", "LOCATION", "region_or_state", "CH_DE", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Bern", "LOCATION", "region_or_state", "CH_DE", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Genève", "LOCATION", "region_or_state", "CH_FR", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Buenos Aires", "LOCATION", "region_or_state", "AR", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Victoria", "LOCATION", "region_or_state", "AU", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Norte", "LOCATION", "region_or_state", "PT", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Sul", "LOCATION", "region_or_state", "BR", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Zürich", "LOCATION", "region_or_state", "DE", ("LOCATION", "district_or_county")),  # no region of this state
    ("Luxembourg", "LOCATION", "region_or_state", "BE", ("LOCATION", "district_or_county")),  # a province of Belgium
    ("Córdoba", "LOCATION", "region_or_state", "ES", ("LOCATION", "district_or_county")),  # a province of Spain, a region of Argentina
    # 3. a time stamp without a clock time
    ("2026-11-24T09:14:07+01:00", "DATE", "datetime_timestamp", "DE", ("TIMESTAMP", "datetime_timestamp")),
    ("20261124T091407Z", "DATE", "datetime_timestamp", "DE", ("TIMESTAMP", "datetime_timestamp")),
    ("2026-11-24", "DATE", "datetime_timestamp", "DE", ("DATE", "date_event")),
    # 4. the two health rules by text
    ("Alkoholabhängigkeit", "HEALTH", "mental_health_condition", "DE", ("SUBSTANCE_USE", "addiction_or_dependence")),
    ("alcohol dependence", "HEALTH", "mental_health_condition", "US", ("SUBSTANCE_USE", "addiction_or_dependence")),
    ("Spielsucht", "HEALTH", "mental_health_condition", "DE", ("MENTAL_HEALTH", "mental_health_condition")),
    ("Depression", "HEALTH", "mental_health_condition", "DE", ("MENTAL_HEALTH", "mental_health_condition")),
    ("TDAH", "HEALTH", "diagnosis_or_condition", "FR", ("MENTAL_HEALTH", "mental_health_condition")),
    ("dyslexia", "HEALTH", "disability_or_impairment", "US", ("MENTAL_HEALTH", "mental_health_condition")),
    ("Diabetes mellitus Typ 2", "HEALTH", "diagnosis_or_condition", "DE", ("HEALTH_CONDITION", "diagnosis_or_condition")),
    ("postpartum depression", "HEALTH", "pregnancy_or_reproductive_status", "US", ("HEALTH_CONDITION", "pregnancy_or_reproductive_status")),
    ("suicidal ideation", "HEALTH", "diagnosis_or_condition", "US", ("MENTAL_HEALTH", "self_harm_or_suicidality")),
    # decision D44 puts a substance fact and a score with its value before the list, and a sleep problem outside it
    ("alcohol-induced psychotic disorder", "HEALTH", "diagnosis_or_condition", "US", ("HEALTH_CONDITION", "diagnosis_or_condition")),
    ("PHQ-9 depression score 19", "HEALTH", "diagnosis_or_condition", "US", ("HEALTH_CONDITION", "diagnosis_or_condition")),
    ("respiratory depression", "HEALTH", "diagnosis_or_condition", "US", ("HEALTH_CONDITION", "diagnosis_or_condition")),
    ("insomnia", "HEALTH", "mental_health_condition", "US", ("HEALTH_CONDITION", "diagnosis_or_condition")),
    ("pesadillas", "HEALTH", "mental_health_condition", "ES", ("HEALTH_CONDITION", "diagnosis_or_condition")),
    ("Alzheimer's disease", "HEALTH", "mental_health_condition", "US", ("HEALTH_CONDITION", "diagnosis_or_condition")),
    ("Alzheimer-Demenz", "HEALTH", "mental_health_condition", "DE", ("MENTAL_HEALTH", "mental_health_condition")),  # the word dementia decides
    ("Prüfungsangst", "HEALTH", "mental_health_condition", "DE", ("MENTAL_HEALTH", "mental_health_condition")),
])
def test_a_span_of_the_sheet_gets_the_class_of_its_rule(value: str, v1_class: str, entity_type: str, country: str, expected: tuple[str, str]) -> None:
    new = relabel_doc(v1_doc([(value, v1_class, entity_type)], country=country))
    assert labels(new) == [(value, *expected, "sheet")]
    assert new.meta["relabel"] == {"from": "v1", "steps": [1], "residual": 0}


@pytest.mark.parametrize(("value", "v1_class", "expected"), [
    ("2026-11-24T09:14:07+01:00", "DATE", ("TIMESTAMP", "datetime_timestamp")),
    ("24.11.2026", "DATE", ("DATE", "date_event")),
    ("März 2027", "DATE", ("DATE", "date_partial")),
    ("40,00 EUR", "AMOUNT", ("AMOUNT", "monetary_amount")),
    ("Brasil", "LOCATION", ("REGION_OR_COUNTRY", "country")),
    ("Sachsen", "LOCATION", ("REGION_OR_COUNTRY", "region_or_state")),
    ("Europa", "LOCATION", ("REGION_OR_COUNTRY", "supranational_area")),
    ("F32.1", "HEALTH", ("MEDICAL_CODE", "diagnosis_code")),
    ("Demenz", "HEALTH", ("MENTAL_HEALTH", "mental_health_condition")),
])
def test_a_span_of_the_annotator_gets_the_type_of_the_code_rules(value: str, v1_class: str, expected: tuple[str, str]) -> None:
    new = relabel_doc(v1_doc([(value, v1_class, "")]))
    assert labels(new) == [(value, *expected, "annotator")]
    assert new.meta["relabel"]["residual"] == 0


@pytest.mark.parametrize(("value", "v1_class", "expected"), [
    ("Fieber", "HEALTH", "HEALTH_CONDITION"), ("Graz", "LOCATION", "LOCATION"), ("Berlin", "LOCATION", "LOCATION"),
    ("Pflegerin", "OCCUPATION", "OCCUPATION"), ("Caritas", "ORGANIZATION", "ORGANIZATION"), ("34 Jahre", "AGE", "AGE"),
])
def test_step_1_puts_a_span_that_code_cannot_type_into_the_residual_class_and_counts_it(value: str, v1_class: str, expected: str) -> None:
    new = relabel_doc(v1_doc([(value, v1_class, ""), ("Ida Rau", "PERSON_NAME", "person_full_name")]))
    assert labels(new) == [(value, expected, "", "annotator"), ("Ida Rau", "PERSON_NAME", "person_full_name", "sheet")]
    assert new.meta["relabel"] == {"from": "v1", "steps": [1], "residual": 1}


def test_a_place_after_a_birth_cue_in_its_field_is_a_place_of_birth() -> None:
    doc = v1_doc([("Kassel", "LOCATION", "")])
    doc.text = doc.text.replace("Wert 0: ", "Geburt: ")  # same length: the offsets hold
    assert labels(relabel_doc(doc))[0][1] == "LOCATION"
    text = "Geburtsort: Kassel\nWohnort: Graz"
    doc = replace_text(doc, text, [("Kassel", "LOCATION", ""), ("Graz", "LOCATION", "")])
    assert labels(relabel_doc(doc)) == [("Kassel", "PLACE_OF_BIRTH", "place_of_birth", "annotator"), ("Graz", "LOCATION", "", "annotator")]


def test_a_place_of_the_sheet_right_after_a_birth_place_cue_is_a_place_of_birth() -> None:
    text = ("Pays de naissance : France\nPays de résidence : Suisse\nVille de naissance ........ [ Sion ]\nCanton : Bern\n"
            "She was born and raised in Shreveport, the second of three. Sue died in Louisville.\nBorn: 12/03/1987 Residence: Braga")
    parts = [("France", "LOCATION", "country"), ("Suisse", "LOCATION", "country"), ("Sion", "LOCATION", "city"), ("Bern", "LOCATION", "region_or_state"),
             ("Shreveport", "LOCATION", "city"), ("Louisville", "LOCATION", "city"), ("Braga", "LOCATION", "city")]
    new, found = relabel(replace_text(v1_doc([], country="CH_DE", layout="form"), text, parts))
    assert labels(new) == [
        ("France", "PLACE_OF_BIRTH", "place_of_birth", "sheet"), ("Suisse", "REGION_OR_COUNTRY", "country", "sheet"),
        ("Sion", "PLACE_OF_BIRTH", "place_of_birth", "sheet"), ("Bern", "REGION_OR_COUNTRY", "region_or_state", "sheet"),
        ("Shreveport", "PLACE_OF_BIRTH", "place_of_birth", "sheet"), ("Louisville", "LOCATION", "city", "sheet"), ("Braga", "LOCATION", "city", "sheet")]
    assert [item.rule for item in found] == ["birth_place_cue", "type_table", "birth_place_cue", "region_also_a_town", "birth_place_cue", "kept", "kept"]
    assert policy.legacy_doc(new, policy.V2).spans == policy.legacy_doc(replace_text(v1_doc([], layout="form"), text, parts), policy.V1).spans


def test_relabel_gives_the_document_of_relabel_doc_and_the_rule_of_each_span() -> None:
    doc = v1_doc(MIXED)
    for row in (None, kinds_row(doc, ROW_TYPES)):
        new, found = relabel(doc, row)
        assert new == relabel_doc(doc, row) and [item.span for item in found] == new.spans
        assert [item.entity_type for item in found] == new.meta["span_types"] and [item.source for item in found] == new.meta["span_sources"]
    assert [item.rule for item in relabel(doc)[1]] == ["kept", "type_table", "residual", "residual", "residual", "code_kind", "code_kind", "residual", "region"]
    assert [item.rule for item in relabel(doc, kinds_row(doc, ROW_TYPES))[1]].count("kinds") == 4


def replace_text(doc: Doc, text: str, parts: list[tuple[str, str, str]]) -> Doc:
    spans = [Span(text.index(value), text.index(value) + len(value), label) for value, label, _ in parts]
    return Doc(doc.id, doc.source, doc.lang, text, spans, {**doc.meta, "span_types": [kind for _, _, kind in parts]})


MIXED = [("Ida Rau", "PERSON_NAME", "person_full_name"), ("078-05-1120", "GOVERNMENT_ID", "us_ssn"), ("Fieber", "HEALTH", ""),
         ("Metformin 850 mg", "HEALTH", ""), ("Graz", "LOCATION", ""), ("Österreich", "LOCATION", ""), ("24.11.2026", "DATE", ""),
         ("Pflegerin", "OCCUPATION", ""), ("BY", "LOCATION", "region_or_state")]


def test_the_text_the_offsets_the_ids_and_the_order_do_not_change_and_the_meta_is_that_of_a_v2_document() -> None:
    doc = v1_doc(MIXED)
    before = copy.deepcopy(doc)
    new = relabel_doc(doc)
    assert doc == before  # the input is not changed
    assert (new.id, new.source, new.lang, new.text) == (doc.id, doc.source, doc.lang, doc.text)
    assert [(span.start, span.end) for span in new.spans] == [(span.start, span.end) for span in doc.spans]
    assert [span.label for span in new.spans] == ["PERSON_NAME", "SOCIAL_SECURITY_NUMBER", "HEALTH_CONDITION", "HEALTH_CONDITION", "LOCATION",
                                                  "REGION_OR_COUNTRY", "DATE", "OCCUPATION", "REGION_OR_COUNTRY"]
    assert new.meta["label_space"] == "v2"
    assert new.meta["span_types"] == ["person_full_name", "us_ssn", "", "", "", "country", "date_event", "", "region_or_state"]
    assert new.meta["span_sources"] == ["sheet", "sheet", "annotator", "annotator", "annotator", "annotator", "annotator", "annotator", "sheet"]
    assert new.meta["relabel"] == {"from": "v1", "steps": [1], "residual": 4}
    annotated = new.meta["annotated_classes"]
    assert len(annotated) == len(set(annotated)) == 27 and "HEALTH" not in annotated and "MEDICAL_CODE" not in annotated  # a closed class
    assert {"PLACE_OF_BIRTH", "REGION_OR_COUNTRY", "TIMESTAMP", "MENTAL_HEALTH", "SUBSTANCE_USE", "HEALTH_CONDITION", "AMOUNT"} <= set(annotated)
    kept = ("country", "document_type", "domain", "layout", "writer", "variations", "post_applied")
    assert {key: new.meta[key] for key in kept} == {key: doc.meta[key] for key in kept}


def test_a_document_with_fewer_annotated_classes_lists_only_the_classes_of_those_families() -> None:
    doc = v1_doc(MIXED)
    doc.meta["annotated_classes"] = ["AGE", "DATE"]
    assert relabel_doc(doc).meta["annotated_classes"] == ["AGE", "DATE", "TIMESTAMP"]


def test_an_unknown_entity_type_a_v2_input_and_a_broken_type_list_raise() -> None:
    with pytest.raises(ValueError, match="unknown entity type 'us_ssn_2'"):
        relabel_doc(v1_doc([("078-05-1120", "GOVERNMENT_ID", "us_ssn_2")]))
    new = relabel_doc(v1_doc(MIXED))
    with pytest.raises(ValueError, match="only a v1 document"):
        relabel_doc(new)
    v0 = v1_doc(MIXED)
    del v0.meta["label_space"]
    with pytest.raises(ValueError, match="only a v1 document"):
        relabel_doc(v0)
    short = v1_doc(MIXED)
    short.meta["span_types"] = short.meta["span_types"][:-1]
    with pytest.raises(ValueError, match="one entry for each"):
        relabel_doc(short)
    unsorted = v1_doc(MIXED)
    unsorted.spans.reverse()
    with pytest.raises(ValueError, match="sorted"):
        relabel_doc(unsorted)


# ---- step 2: the kinds row ----

def test_step_2_takes_the_type_of_a_span_from_the_row_where_code_gives_none() -> None:
    doc = v1_doc(MIXED)
    row = kinds_row(doc, {"2": "symptom_or_clinical_finding", "3": "medication_dose", "4": "city", "7": "occupation_or_job_title", "5": "city"})
    new = relabel_doc(doc, row)
    assert labels(new)[2:8] == [
        ("Fieber", "HEALTH_CONDITION", "symptom_or_clinical_finding", "annotator"), ("Metformin 850 mg", "MEDICATION", "medication_dose", "annotator"),
        ("Graz", "LOCATION", "city", "annotator"), ("Österreich", "REGION_OR_COUNTRY", "country", "annotator"),  # code wins over the row
        ("24.11.2026", "DATE", "date_event", "annotator"), ("Pflegerin", "OCCUPATION", "occupation_or_job_title", "annotator")]
    assert new.meta["relabel"] == {"from": "v1", "steps": [1, 2], "residual": 0}
    assert "" not in new.meta["span_types"]


def test_a_row_of_another_text_a_type_of_another_family_and_a_missing_type_raise() -> None:
    doc = v1_doc(MIXED)
    types = {"2": "symptom_or_clinical_finding", "3": "medication_dose", "4": "city", "7": "occupation_or_job_title"}
    with pytest.raises(ValueError, match="another text"):
        relabel_doc(doc, {**kinds_row(doc, types), "text_sha256": "0" * 64})
    with pytest.raises(ValueError, match="another document"):
        relabel_doc(doc, {**kinds_row(doc, types), "id": "t-1"})
    with pytest.raises(ValueError, match="the type 'city'"):
        relabel_doc(doc, kinds_row(doc, {**types, "2": "city"}))
    with pytest.raises(ValueError, match="the type 'fever'"):
        relabel_doc(doc, kinds_row(doc, {**types, "2": "fever"}))
    with pytest.raises(wide_remap.RowDoesNotFit, match="no type for span 7"):
        relabel_doc(doc, kinds_row(doc, {key: value for key, value in types.items() if key != "7"}))


# ---- apply ----

def write_set(folder: Path, count: int) -> list[Doc]:
    docs = [v1_doc(MIXED, doc_id=f"t-{number:03d}", lang=("de", "en", "fr")[number % 3]) for number in range(count)]
    write_jsonl(folder / "v1" / "docs.jsonl", docs)
    return docs


ROW_TYPES = {"2": "symptom_or_clinical_finding", "3": "medication_dose", "4": "city", "7": "occupation_or_job_title"}


def write_kinds(folder: Path, docs: list[Doc], prompts: tuple[str, ...] = (PROMPT,), types: dict[str, str] = ROW_TYPES) -> Path:
    path = folder / "kinds.jsonl"
    path.write_text("".join(json.dumps(kinds_row(doc, types, prompts[index % len(prompts)])) + "\n" for index, doc in enumerate(docs)))
    return path


def test_apply_writes_every_document_and_a_manifest_whose_counts_add_up(tmp_path: Path) -> None:
    docs = write_set(tmp_path, 7)
    manifest = apply(tmp_path / "v1" / "docs.jsonl", tmp_path / "v2")
    written = list(read_jsonl(tmp_path / "v2" / "docs.jsonl"))
    assert written == [relabel_doc(doc) for doc in docs]
    assert manifest == json.loads((tmp_path / "v2" / "manifest.json").read_text())
    spans = sum(len(doc.spans) for doc in docs)
    assert manifest["input"] == {"path": str(tmp_path / "v1" / "docs.jsonl"), "documents": 7, "spans": spans,
                                 "sha256": hashlib.sha256((tmp_path / "v1" / "docs.jsonl").read_bytes()).hexdigest()}
    assert manifest["kinds"] is None and manifest["documents_per_steps"] == {"1": 7}
    for key in ("spans_per_v1_class", "spans_per_v2_class", "spans_per_rule"):
        assert sum(manifest[key].values()) == spans, key
    assert sum(move["spans"] for move in manifest["moves"]) == spans
    assert sum(count for by_language in manifest["spans_per_v2_class_and_language"].values() for count in by_language.values()) == spans
    assert manifest["spans_per_v2_class_and_language"]["SOCIAL_SECURITY_NUMBER"] == {"de": 3, "en": 2, "fr": 2}
    assert manifest["residual_spans"] == {"total": 28, "per_v2_class": {"HEALTH_CONDITION": 14, "LOCATION": 7, "OCCUPATION": 7}}
    assert manifest["spans_per_rule"] == {"code_kind": 14, "kept": 7, "region": 7, "residual": 28, "type_table": 7}
    assert {"v1_class": "GOVERNMENT_ID", "v2_class": "SOCIAL_SECURITY_NUMBER", "rule": "type_table", "spans": 7} in manifest["moves"]
    assert manifest["spans_per_v1_class"]["HEALTH"] == 14 and "HEALTH" not in manifest["spans_per_v2_class"]


def test_apply_writes_what_relabel_gives_also_for_a_row_that_does_not_fit_and_counts_the_stamps_that_v1_cut_short(tmp_path: Path) -> None:
    text = "[6/3/25, 8:03 AM] Ida: ok\n[15/01/2023, 21:28 h] Ida: ja\n2026-11-24T09:14:07+01:00 login\nam 09.01.2024, 14:02 Uhr\nFieber"
    parts = [("6/3/25, 8:03", "DATE", ""), ("15/01/2023, 21:28", "DATE", ""), ("2026-11-24T09:14:07+01:00", "DATE", ""), ("09.01.2024, 14:02", "DATE", ""),
             ("Fieber", "HEALTH", "")]
    docs = [replace_text(v1_doc([], doc_id=f"t-{number}", layout="chat"), text, parts) for number in range(100)]
    write_jsonl(tmp_path / "v1" / "docs.jsonl", docs)
    rows = [kinds_row(doc, {"4": "symptom_or_clinical_finding"} if index else {}) for index, doc in enumerate(docs)]
    (tmp_path / "kinds.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    manifest = apply(tmp_path / "v1" / "docs.jsonl", tmp_path / "v2", tmp_path / "kinds.jsonl")
    written = list(read_jsonl(tmp_path / "v2" / "docs.jsonl"))
    assert written == [relabel_doc(docs[0]), *(relabel_doc(doc, row) for doc, row in zip(docs[1:], rows[1:], strict=True))]
    assert [span.label for span in written[0].spans] == ["TIMESTAMP"] * 4 + ["HEALTH_CONDITION"]
    assert manifest["timestamp_spans_with_unit_or_zone_after"] == 300  # AM, h and Uhr; the zone of the ISO stamp is inside the span
    assert manifest["documents_per_steps"] == {"1": 1, "1,2": 99} and manifest["spans_per_rule"] == {"code_kind": 400, "kinds": 99, "residual": 1}


def test_apply_with_kinds_is_step_2_and_a_set_is_written_once(tmp_path: Path) -> None:
    docs = write_set(tmp_path, 5)
    kinds = write_kinds(tmp_path, docs)
    manifest = apply(tmp_path / "v1" / "docs.jsonl", tmp_path / "v2", kinds)
    assert manifest["documents_per_steps"] == {"1,2": 5} and manifest["residual_spans"]["total"] == 0
    assert manifest["kinds"] == {"path": str(kinds), "sha256": hashlib.sha256(kinds.read_bytes()).hexdigest(), "rows": 5, "prompt_sha": PROMPT,
                                 "documents_without_row": [], "documents_with_a_row_that_does_not_fit": []}
    assert manifest["spans_per_rule"]["kinds"] == 20
    assert all(doc.meta["relabel"]["steps"] == [1, 2] and "" not in doc.meta["span_types"] for doc in read_jsonl(tmp_path / "v2" / "docs.jsonl"))
    with pytest.raises(ValueError, match="written once"):
        apply(tmp_path / "v1" / "docs.jsonl", tmp_path / "v2", kinds)


def test_a_document_without_a_row_keeps_its_step_1_labels_and_is_counted(tmp_path: Path) -> None:
    docs = write_set(tmp_path, 200)
    kinds = write_kinds(tmp_path, docs[:-2])  # 1% of the documents have no row
    manifest = apply(tmp_path / "v1" / "docs.jsonl", tmp_path / "v2", kinds)
    assert manifest["documents_per_steps"] == {"1": 2, "1,2": 198}
    assert manifest["kinds"]["documents_without_row"] == ["t-198", "t-199"]
    written = list(read_jsonl(tmp_path / "v2" / "docs.jsonl"))
    assert len(written) == 200 and written[-1] == relabel_doc(docs[-1]) and written[-1].meta["relabel"] == {"from": "v1", "steps": [1], "residual": 4}
    assert manifest["residual_spans"]["total"] == 8


def test_a_row_that_does_not_type_every_span_counts_as_a_document_without_a_row(tmp_path: Path) -> None:
    docs = write_set(tmp_path, 100)
    rows = [kinds_row(doc, ROW_TYPES if index else {"2": "symptom_or_clinical_finding"}) for index, doc in enumerate(docs)]
    (tmp_path / "kinds.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    manifest = apply(tmp_path / "v1" / "docs.jsonl", tmp_path / "v2", tmp_path / "kinds.jsonl")
    assert manifest["kinds"]["documents_with_a_row_that_does_not_fit"] == ["t-000"] and manifest["documents_per_steps"] == {"1": 1, "1,2": 99}


def test_apply_stops_on_too_many_missing_rows_on_two_prompt_hashes_and_on_another_text(tmp_path: Path) -> None:
    docs = write_set(tmp_path, 100)
    source = tmp_path / "v1" / "docs.jsonl"
    with pytest.raises(ValueError, match="2 of 100 documents have no kinds row"):
        apply(source, tmp_path / "a", write_kinds(tmp_path, docs[:-2]))
    with pytest.raises(ValueError, match="2 prompt hashes"):
        apply(source, tmp_path / "b", write_kinds(tmp_path, docs, prompts=(PROMPT, "b" * 64)))
    changed = [Doc(doc.id, doc.source, doc.lang, doc.text + " ", doc.spans, doc.meta) if doc.id == "t-050" else doc for doc in docs]
    with pytest.raises(ValueError, match="t-050: the kinds row is of another document or of another text"):
        apply(source, tmp_path / "c", write_kinds(tmp_path, changed))
    twice = write_kinds(tmp_path, [*docs, docs[0]])
    with pytest.raises(ValueError, match="two rows for the document 't-000'"):
        apply(source, tmp_path / "d", twice)
    assert not any((tmp_path / name).exists() for name in "abcd")  # nothing is written when apply stops


def test_apply_refuses_a_v2_set(tmp_path: Path) -> None:
    write_set(tmp_path, 3)
    apply(tmp_path / "v1" / "docs.jsonl", tmp_path / "v2")
    with pytest.raises(ValueError, match="only a v1 document"):
        apply(tmp_path / "v2" / "docs.jsonl", tmp_path / "v3")
    assert not (tmp_path / "v3").exists()


def test_the_command_line_runs_apply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    write_set(tmp_path, 3)
    monkeypatch.setattr(sys, "argv", ["wide_remap", "apply", "--docs", str(tmp_path / "v1" / "docs.jsonl"), "--out", str(tmp_path / "v2")])
    wide_remap.main()
    assert json.loads(capsys.readouterr().out)["documents_per_steps"] == {"1": 3}
    assert (tmp_path / "v2" / "manifest.json").exists()


# ---- v1 sheets ----

def test_the_pieces_of_a_v1_sheet_get_v2_classes() -> None:
    sheets = list(v1_sheets(ROOT / "data/synth/wide_pilot4/sheets.jsonl"))
    pieces = [(piece, holder.text[piece.start:piece.end]) for sheet in sheets for holder in (*sheet.values, *sheet.blocks) for piece in holder.pieces]
    assert len(sheets) == 360 and len(pieces) == 4632
    classes = {piece.label_class for piece, _ in pieces}
    assert not classes & {"HEALTH", "GOVERNMENT_ID"}
    assert {"NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "PLACE_OF_BIRTH", "REGION_OR_COUNTRY", "TIMESTAMP", "MEDICATION", "MENTAL_HEALTH"} <= classes
    assert all(sheet.key_language == "" for sheet in sheets)
    for piece, text in pieces:
        if piece.entity_type == "district_or_county":
            assert piece.label_class == "LOCATION"
        if piece.entity_type == "addiction_or_dependence":
            assert piece.label_class == "SUBSTANCE_USE"
        if piece.entity_type == "region_or_state":
            assert piece.label_class == "REGION_OR_COUNTRY"
    # A region of the state of the sheet that is also a town keeps the region type; the pilot holds some (Bern, Buenos Aires).
    assert any(piece.entity_type == "region_or_state" and wide_remap.gazetteer.kind(text) is None and not text.isupper() and len(text) > 3
               for piece, text in pieces)
    assert any(piece.entity_type == "addiction_or_dependence" for piece, _ in pieces)


# ---- steps 3 and 4 (wave 3): find and sweep on old documents; the model is a fake ----

PILOT_SHEETS = ROOT / "data/synth/wide_pilot4/sheets.jsonl"
USAGE = {"input_tokens": 10, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 500, "output_tokens": 20}
OLD_TEXT = ("Patientin: Ida Rau\nDiagnose: Fieber\nSie raucht seit 2010 täglich.\n"
            "Sie ist Mitglied der Gewerkschaft ver.di und der Pfarrei St. Martin.\nArbeitgeber: Caritas\n"
            "Unterhalt: 320,00 EUR im Monat\nMiete: 900,00 EUR\nMitglied im Verein Lindenhof")
OLD_PARTS = [("Ida Rau", "PERSON_NAME", "person_full_name"), ("Fieber", "HEALTH", ""), ("ver.di", "ORGANIZATION", ""), ("St. Martin", "ORGANIZATION", ""),
             ("Caritas", "ORGANIZATION", ""), ("320,00 EUR", "AMOUNT", ""), ("900,00 EUR", "AMOUNT", ""), ("Lindenhof", "ORGANIZATION", "association_or_club_name")]
OLD_KINDS = {"1": "symptom_or_clinical_finding", "2": "union_or_party_name", "3": "religious_community_name", "4": "association_or_club_name"}
SMOKES = "raucht seit 2010 täglich"


def step_2_doc(text: str, parts: list[tuple[str, str, str]], types: dict[str, str], doc_id: str = "t-0", **meta: str) -> Doc:
    """A v2 document after step 2 (an old document): the v1 document of the text and the parts, with the types of a kinds row."""
    doc = replace_text(v1_doc([], doc_id=doc_id, **meta), text, parts)
    return relabel_doc(doc, kinds_row(doc, types))


def old_doc(doc_id: str = "t-0") -> Doc:
    return step_2_doc(OLD_TEXT, OLD_PARTS, OLD_KINDS, doc_id)


def write_old_set(folder: Path, docs: list[Doc]) -> tuple[Path, Path]:
    """<folder>/v2/docs.jsonl with the documents, and a v1 sheets.jsonl with one sheet of wide_pilot4 under the id of each document."""
    write_jsonl(folder / "v2" / "docs.jsonl", docs)
    lines = PILOT_SHEETS.read_text(encoding="utf-8").splitlines()
    sheets = folder / "sheets.jsonl"
    sheets.write_text("".join(json.dumps({**json.loads(line), "id": doc.id}) + "\n" for line, doc in zip(lines, docs, strict=False)))
    return folder / "v2" / "docs.jsonl", sheets


def place(text: str, value: str, label: str) -> Span:
    return Span(text.index(value), text.index(value) + len(value), label)


class FakeModel:
    """The pass of wide_annotate and the decision call of wide_remap: annotate adds the spans of `additions` (document id -> span ->
    type) or raises the error of `errors`; call gives the classes of `decisions` (candidate number -> class) to the candidates of its prompt."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, additions: dict | None = None, decisions: dict[int, str] | None = None,
                 errors: dict | None = None, dropped: dict | None = None) -> None:
        self.additions, self.decisions, self.errors, self.dropped = additions or {}, decisions or {}, errors or {}, dropped or {}
        self.passes: list[tuple] = []
        self.prompts: list[str] = []
        self.systems: list[tuple[str, str]] = []
        monkeypatch.setattr(wide_remap.wide_annotate, "annotate", self.annotate)
        monkeypatch.setattr(wide_remap, "call", self.call)
        monkeypatch.setitem(wide_remap.CHANGED_TYPE, "INCOME", "benefit_received")  # the type of package pools-places is in the joint file

    def annotate(self, client: object, sheet: object, text: str, spans: list[Span]) -> object:
        self.passes.append((sheet, text, list(spans)))
        if sheet.id in self.errors:
            raise self.errors[sheet.id]
        return wide_remap.wide_annotate.Annotated(dict(self.additions.get(sheet.id, {})), list(self.dropped.get(sheet.id, [])), {**USAGE, "calls": 3})

    def call(self, client: object, model: str, system: str, prompt: str, schema: dict, max_tokens: int) -> tuple[dict, dict]:
        self.prompts.append(prompt)
        self.systems.append((model, system))
        numbers = sorted({int(number) for number in re.findall(r"⟦\?(\d+)\|", prompt)})
        allowed = schema["properties"]["candidates"]["items"]["properties"]["class"]["enum"]
        answer = [{"number": number, "class": self.decisions.get(number, "NONE")} for number in numbers]
        assert all(entry["class"] in allowed for entry in answer), (answer, allowed)
        return {"candidates": answer}, dict(USAGE)


def run_find(tmp_path: Path, docs: list[Doc], out: str = "found") -> tuple[dict, list[Doc]]:
    source, sheets = write_old_set(tmp_path, docs)
    report = wide_remap.find(None, source, sheets, tmp_path / out, workers=2)
    return report, list(read_jsonl(tmp_path / out / "docs.jsonl"))


def test_find_adds_the_spans_of_the_pass_and_changes_no_span_of_the_document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docs = [old_doc("t-0"), old_doc("t-1")]
    added = place(OLD_TEXT, SMOKES, "SUBSTANCE_USE")
    model = FakeModel(monkeypatch, additions={"t-0": {added: "tobacco_use"}})
    report, written = run_find(tmp_path, docs)
    assert [doc.id for doc in written] == ["t-0", "t-1"] and all(new.text == old.text for new, old in zip(written, docs, strict=True))
    first, second = written
    assert labels(first) == sorted([*labels(docs[0]), (SMOKES, "SUBSTANCE_USE", "tobacco_use", "annotator")], key=lambda item: OLD_TEXT.index(item[0]))
    assert first.spans == sorted([*docs[0].spans, added]) and second.spans == docs[1].spans and labels(second) == labels(docs[1])
    assert first.meta["relabel"] == second.meta["relabel"] == {"from": "v1", "steps": [1, 2, 3], "residual": 0}
    assert {key: value for key, value in second.meta.items() if key != "relabel"} == {key: value for key, value in docs[1].meta.items() if key != "relabel"}
    # The pass got every span of the document as a given span, and the v1 sheet of the document with v2 classes.
    assert sorted((sheet.id, text == OLD_TEXT, spans == docs[0].spans) for sheet, text, spans in model.passes) == [("t-0", True, True), ("t-1", True, True)]
    assert not {piece.label_class for sheet, _, _ in model.passes for value in sheet.values for piece in value.pieces} & {"HEALTH", "GOVERNMENT_ID"}
    assert report == json.loads((tmp_path / "found" / "find_report.json").read_text())
    assert report["documents"] == 2 and report["failed"] == {} and report["calls"] == 6 + 2  # 3 calls of the pass and 1 decision call each
    assert report["additions"] == {"total": 1, "per_class": {"SUBSTANCE_USE": 1}, "per_entity_type": {"tobacco_use": 1}, "per_language": {"de": 1},
                                   "per_source_set": {"wide_test": 1}}
    assert report["class_changes"]["candidates"] == 6 and report["class_changes"]["total"] == 0
    assert (tmp_path / "found" / "failed.jsonl").read_text() == ""


def test_find_changes_the_class_of_a_membership_and_of_a_maintenance_span_that_the_model_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(monkeypatch, decisions={1: "POLITICAL_OR_UNION", 2: "RELIGION", 3: "INCOME"})
    doc = old_doc()
    report, (new,) = run_find(tmp_path, [doc])
    # Only the spans of the annotator pass after a cue are candidates: not the employer, not the rent, not the club of the sheet.
    assert len(model.prompts) == 1 and "⟦?1|ver.di⟧" in model.prompts[0] and "⟦?2|St. Martin⟧" in model.prompts[0] and "⟦?3|320,00 EUR⟧" in model.prompts[0]
    assert "?4" not in model.prompts[0] and "⟦ORGANIZATION|Caritas⟧" in model.prompts[0] and "⟦AMOUNT|900,00 EUR⟧" in model.prompts[0]
    assert "?1 is ORGANIZATION" in model.prompts[0] and "?3 is AMOUNT" in model.prompts[0]
    before, after = dict((item[0], item[1:]) for item in labels(doc)), dict((item[0], item[1:]) for item in labels(new))
    assert after["ver.di"] == ("POLITICAL_OR_UNION", "trade_union_membership", "annotator")  # the word Gewerkschaft before the name
    assert after["St. Martin"] == ("RELIGION", "religious_membership", "annotator")
    assert after["320,00 EUR"] == ("INCOME", wide_remap.CHANGED_TYPE["INCOME"], "annotator")
    changed = {"ver.di", "St. Martin", "320,00 EUR"}
    assert {value: after[value] for value in after if value not in changed} == {value: before[value] for value in before if value not in changed}
    assert [(span.start, span.end) for span in new.spans] == [(span.start, span.end) for span in doc.spans]
    assert report["class_changes"] == {
        "candidates": 3, "total": 3, "per_change": {"AMOUNT -> INCOME": 1, "ORGANIZATION -> POLITICAL_OR_UNION": 1, "ORGANIZATION -> RELIGION": 1},
        "per_entity_type": {wide_remap.CHANGED_TYPE["INCOME"]: 1, "religious_membership": 1, "trade_union_membership": 1},
        "per_language": {"de": 3}, "per_source_set": {"wide_test": 3}}


def test_a_party_has_the_party_type_and_a_class_of_the_other_case_is_no_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text = "She is a member of the Green Party.\nChild support: 450 USD"
    doc = step_2_doc(text, [("Green Party", "ORGANIZATION", ""), ("450 USD", "AMOUNT", "")], {"0": "union_or_party_name"}, lang="en")
    FakeModel(monkeypatch, decisions={1: "POLITICAL_OR_UNION"})
    _, (new,) = run_find(tmp_path, [doc], "a")
    assert labels(new) == [("Green Party", "POLITICAL_OR_UNION", "political_party_membership", "annotator"), ("450 USD", "AMOUNT", "monetary_amount", "annotator")]
    model = FakeModel(monkeypatch, decisions={1: "INCOME", 2: "RELIGION"})  # an organisation is no income, an amount no religion
    report, (kept,) = run_find(tmp_path, [doc], "b")
    assert len(model.prompts) == 2 and "An earlier answer was not usable" in model.prompts[1] and "?1" in model.prompts[1]
    assert kept == doc and list(report["failed"]) == ["t-0"] and "decisions not placed" in report["failed"]["t-0"]


@pytest.mark.parametrize(("line", "label", "kind", "candidate"), [
    ("member of the Lutheran Church", "ORGANIZATION", "religious_community_name", True),
    ("membre du syndicat CGT Cheminots", "ORGANIZATION", "union_or_party_name", True),
    ("miembro de la Iglesia Evangélica", "ORGANIZATION", "religious_community_name", True),
    ("membro della parrocchia San Carlo", "ORGANIZATION", "religious_community_name", True),
    ("é membro do Partido Verde", "ORGANIZATION", "union_or_party_name", True),
    ("Parish: St Mary", "ORGANIZATION", "religious_community_name", True),
    ("of the congregation Beth Shalom", "ORGANIZATION", "religious_community_name", True),
    ("Employer: Lutheran Church", "ORGANIZATION", "religious_community_name", False),
    ("He remembers the Lutheran Church", "ORGANIZATION", "religious_community_name", False),
    ("member of the board since 2019, long before the merger with the Lutheran Church", "ORGANIZATION", "religious_community_name", False),  # the cue is far
    ("alimony of 300 USD", "AMOUNT", "", True),
    ("Pfändung in Höhe von 200,00 EUR", "AMOUNT", "", True),
    ("pension alimentaire : 250 €", "AMOUNT", "", True),
    ("saisie sur salaire de 180 €", "AMOUNT", "", True),
    ("pensión alimenticia de 300 €", "AMOUNT", "", True),
    ("embargo de 150 €", "AMOUNT", "", True),
    ("alimenti: 400 €", "AMOUNT", "", True),
    ("pignoramento di 220 €", "AMOUNT", "", True),
    ("pensão de alimentos: 280 €", "AMOUNT", "", True),
    ("penhora de 190 €", "AMOUNT", "", True),
    ("Monthly rent: 900 USD", "AMOUNT", "", False),
])
def test_the_candidates_of_a_class_change_are_the_annotator_spans_after_a_cue(line: str, label: str, kind: str, candidate: bool) -> None:
    value = line.split(": ")[-1] if label == "AMOUNT" and ":" in line else " ".join(line.split()[-2:])
    doc = step_2_doc(f"Note\n{line}\nEnd", [(value, label, "")], {"0": kind} if kind else {})
    assert [doc.text[span.start:span.end] for span, _ in wide_remap.class_candidates(doc)] == ([value] if candidate else [])


def test_find_keeps_a_document_that_the_pass_rejects_and_lists_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docs = [old_doc(f"t-{number}") for number in range(4)]
    added = place(OLD_TEXT, SMOKES, "SUBSTANCE_USE")
    not_placed = wide_remap.wide_annotate.NotPlaced("review not placed: no first-step span has the numbers 9", {**USAGE, "calls": 4})
    model = FakeModel(monkeypatch, additions={doc.id: {added: "tobacco_use"} for doc in docs},
                      errors={"t-1": wide_remap.Rejected("DATE after a birth cue: 'geb. 01.02.1990'"), "t-2": not_placed})
    report, written = run_find(tmp_path, docs)
    assert written[1] == docs[1] and written[2] == docs[2]  # as they are: no new span, no step 3
    assert [doc.meta["relabel"]["steps"] for doc in written] == [[1, 2, 3], [1, 2], [1, 2], [1, 2, 3]] and len(written[0].spans) == len(docs[0].spans) + 1
    failed = [json.loads(line) for line in (tmp_path / "found" / "failed.jsonl").read_text().splitlines()]
    assert [(row["id"], row["reason"]) for row in failed] == [("t-1", "DATE after a birth cue: 'geb. 01.02.1990'"),
                                                              ("t-2", "review not placed: no first-step span has the numbers 9")]
    assert report["failed"] == {row["id"]: row["reason"] for row in failed}
    assert report["failed_per_cause"] == {"DATE after a birth cue": 1, "review not placed": 1}
    assert report["calls"] == 2 * (3 + 1) + 4 and report["additions"]["total"] == 2  # the calls of the failed pass count
    assert len(model.prompts) == 2  # no decision call for a rejected document


def test_find_raises_on_a_missing_sheet_before_any_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(monkeypatch)
    source, sheets = write_old_set(tmp_path, [old_doc("t-0"), old_doc("t-1")])
    sheets.write_text(sheets.read_text().splitlines()[0] + "\n")
    with pytest.raises(ValueError, match="no sheet for 1 of 2 documents: t-1"):
        wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    assert not model.passes and not (tmp_path / "found" / "docs.jsonl").exists()


def test_a_second_run_of_find_makes_no_call_and_a_stopped_run_goes_on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docs = [old_doc(f"t-{number}") for number in range(5)]
    added = place(OLD_TEXT, SMOKES, "SUBSTANCE_USE")
    additions = {doc.id: {added: "tobacco_use"} for doc in docs}
    model = FakeModel(monkeypatch, additions=additions, decisions={1: "POLITICAL_OR_UNION"}, errors={"t-4": RuntimeError("the API is down")})
    source, sheets = write_old_set(tmp_path, docs)
    with pytest.raises(RuntimeError, match="the API is down"):  # an error that is no reject stops the run; the rows of the documents done stay
        wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    done = [json.loads(line)["id"] for line in (tmp_path / "found" / "found.jsonl").read_text().splitlines()]
    assert done == ["t-0", "t-1", "t-2", "t-3"] and not (tmp_path / "found" / "docs.jsonl").exists() and len(model.prompts) == 4
    model = FakeModel(monkeypatch, additions=additions, decisions={1: "POLITICAL_OR_UNION"}, errors={"t-4": wide_remap.Rejected("the text holds a mark character")})
    first = wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    assert [sheet.id for sheet, _, _ in model.passes] == ["t-4"] and not model.prompts  # only the document without a row
    files = {name: (tmp_path / "found" / name).read_bytes() for name in ("docs.jsonl", "failed.jsonl", "find_report.json", "found.jsonl")}
    model = FakeModel(monkeypatch, additions=additions)
    again = wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    assert not model.passes and not model.prompts  # 0 calls: also the rejected document has its row
    assert again == first and files == {name: (tmp_path / "found" / name).read_bytes() for name in files}
    assert list(first["failed"]) == ["t-4"] and first["additions"]["total"] == 4 and first["class_changes"]["total"] == 4


def test_find_leaves_a_document_of_step_1_as_it_is_and_refuses_a_set_that_is_not_at_step_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(monkeypatch)
    v1 = replace_text(v1_doc([], doc_id="t-1"), OLD_TEXT, OLD_PARTS)
    step_1 = relabel_doc(v1)
    report, written = run_find(tmp_path, [old_doc("t-0"), step_1])
    assert written[1] == step_1 and written[0].meta["relabel"]["steps"] == [1, 2, 3]
    assert report["failed"] == {"t-1": "not at step 2: the steps of the document are [1]"} and [sheet.id for sheet, _, _ in model.passes] == ["t-0"]
    for name, docs, problem in (("v1", [v1], "only an old document of label space v2"), ("done", [written[0]], r"step 3 needs a document with the steps \[1, 2\]"),
                                ("twice", [old_doc("t-0"), old_doc("t-0")], "two documents have the id t-0")):
        source, sheets = write_old_set(tmp_path / name, docs)
        with pytest.raises(ValueError, match=problem):
            wide_remap.find(None, source, sheets, tmp_path / name / "out", workers=1)
    source, sheets = write_old_set(tmp_path / "same", [old_doc("t-0")])
    with pytest.raises(ValueError, match="the output folder holds the input"):
        wide_remap.find(None, source, sheets, source.parent, workers=1)


def test_find_keeps_a_date_of_the_document_that_the_pass_would_replace_by_its_stamp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text = "[09.01.2024, 14:02] Ida: ok\nSie raucht."
    doc = step_2_doc(text, [("09.01.2024", "DATE", "date_event"), ("Ida", "PERSON_NAME", "person_given_name")], {}, layout="chat")
    stamp, smokes = place(text, "09.01.2024, 14:02", "TIMESTAMP"), place(text, "raucht", "SUBSTANCE_USE")
    FakeModel(monkeypatch, additions={"t-0": {stamp: "datetime_timestamp", smokes: "tobacco_use"}}, dropped={"t-0": [doc.spans[0]]})
    report, (new,) = run_find(tmp_path, [doc])
    assert labels(new) == [*labels(doc), ("raucht", "SUBSTANCE_USE", "tobacco_use", "annotator")]
    assert report["additions"]["total"] == 1 and report["stamps_not_replaced"] == 1


def test_find_refuses_the_rows_of_another_prompt_and_of_another_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    FakeModel(monkeypatch)
    source, sheets = write_old_set(tmp_path, [old_doc("t-0")])
    wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    monkeypatch.setattr(wide_remap.wide_annotate, "SYSTEM", wide_remap.wide_annotate.SYSTEM + " One more rule.")
    with pytest.raises(ValueError, match="rows of another prompt"):
        wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    monkeypatch.undo()
    FakeModel(monkeypatch)
    changed = old_doc("t-0")
    changed.text += " "
    write_jsonl(source, [changed])
    with pytest.raises(ValueError, match="t-0: the row is of another text"):
        wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)


def test_the_types_of_the_class_changes_are_checked_before_a_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(monkeypatch)
    monkeypatch.setitem(wide_remap.CHANGED_TYPE, "INCOME", "no_such_type")
    source, sheets = write_old_set(tmp_path, [old_doc("t-0")])
    with pytest.raises(ValueError, match=r"no_such_type \(INCOME\)"):
        wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    assert not model.passes
    for name, kind in (*wide_remap.CHANGED_TYPE.items(), ("POLITICAL_OR_UNION", wide_remap.UNION_TYPE), *wide_remap.SWEEP_TYPE.items()):
        if name != "INCOME":  # the type of INCOME comes with package pools-places: the joint file tests it
            assert wide_remap.taxonomy.ENTITY[kind].label_class == name, kind
    assert set(wide_remap.CHANGED_TYPE) == {name for names in wide_remap.CHANGED_CLASSES.values() for name in names}
    assert set(wide_remap.SWEEP_TYPE) == set(wide_remap.SWEEP_CLASSES)


# ---- step 4: sweep ----

SWEEP_TEXT = ("POST /login\nAuthorization: Basic dXNlcjpwYXNz\nX-Trace: 4f9a\nclient_secret=k3J9xQ2mLp7Z\n"
              "Accession no.: ACC-2024-00917\nRx 4471902\nOrder ref: ORD-55120\nICD-10: F32.1")
SWEEP_PARTS = [("ACC-2024-00917", "REFERENCE_NUMBER", "order_invoice_ticket_number"), ("4471902", "REFERENCE_NUMBER", "order_invoice_ticket_number"),
               ("ORD-55120", "REFERENCE_NUMBER", "order_invoice_ticket_number")]
SWEEP_HITS = [("dXNlcjpwYXNz", "basic_auth"), ("k3J9xQ2mLp7Z", "client_secret"), ("F32.1", "medical_code")]


def sweep_doc(doc_id: str = "t-0", domain: str = "health") -> Doc:
    doc = step_2_doc(SWEEP_TEXT, SWEEP_PARTS, {}, doc_id, lang="en")
    doc.meta["domain"] = domain
    return doc


def fake_hits(text: str, spans: list[Span]) -> list[tuple[int, int, str]]:
    """What closed_patterns.hits gives for the test text: the three values of SWEEP_HITS that no span touches."""
    found = [(text.index(value), text.index(value) + len(value), name) for value, name in SWEEP_HITS if value in text]
    return sorted(hit for hit in found if not any(span.start < hit[1] and hit[0] < span.end for span in spans))


def run_sweep(tmp_path: Path, docs: list[Doc], monkeypatch: pytest.MonkeyPatch, out: str = "swept") -> tuple[dict, list[Doc]]:
    monkeypatch.setattr(wide_remap.closed_patterns, "hits", fake_hits)
    write_jsonl(tmp_path / out / "in" / "docs.jsonl", docs)
    report = wide_remap.sweep(None, tmp_path / out / "in" / "docs.jsonl", tmp_path / out, workers=2)
    return report, list(read_jsonl(tmp_path / out / "docs.jsonl"))


def test_sweep_adds_a_span_for_a_hit_with_a_class_and_none_for_a_decision_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(monkeypatch, decisions={1: "PASSWORD", 3: "HEALTH_ID"})  # 2 the client secret, 4 the Rx number, 5 the code: NONE
    doc = sweep_doc()
    report, (new,) = run_sweep(tmp_path, [doc], monkeypatch)
    prompt = model.prompts[0]
    assert len(model.prompts) == 1 and all(mark in prompt for mark in ("⟦?1|dXNlcjpwYXNz⟧", "⟦?2|k3J9xQ2mLp7Z⟧", "⟦?3|ACC-2024-00917⟧", "⟦?4|4471902⟧", "⟦?5|F32.1⟧"))
    assert "?6" not in prompt and "⟦REFERENCE_NUMBER|ORD-55120⟧" in prompt  # "Order ref" is no cue of a health number: the span stays a plain mark
    assert "?3 is REFERENCE_NUMBER" in prompt and "?4 is REFERENCE_NUMBER" in prompt and "?1 is REFERENCE_NUMBER" not in prompt
    assert labels(new) == [
        ("dXNlcjpwYXNz", "PASSWORD", "basic_auth_encoded", "annotator"),
        ("ACC-2024-00917", "HEALTH_ID", "order_accession_specimen_or_report_number", "sheet"),  # the span of the sheet moved, with its offsets
        ("4471902", "REFERENCE_NUMBER", "order_invoice_ticket_number", "sheet"), ("ORD-55120", "REFERENCE_NUMBER", "order_invoice_ticket_number", "sheet")]
    assert [(span.start, span.end) for span in new.spans][1:] == [(span.start, span.end) for span in doc.spans]
    assert new.meta["relabel"] == {"from": "v1", "steps": [1, 2, 4], "residual": 0} and new.text == doc.text
    assert report == json.loads((tmp_path / "swept" / "sweep_report.json").read_text())
    assert report["documents"] == 1 and report["documents_with_a_candidate"] == 1 and report["calls"] == 1 and report["failed"] == {}
    assert report["per_pattern"] == {
        "basic_auth": {"hits": 1, "decisions": {"PASSWORD": 1}}, "client_secret": {"hits": 1, "decisions": {"NONE": 1}},
        "medical_code": {"hits": 1, "decisions": {"NONE": 1}},
        "reference_number_after_health_cue": {"hits": 2, "decisions": {"HEALTH_ID": 1, "NONE": 1}}}
    assert report["new_spans_per_class"] == {"PASSWORD": 1} and report["moved_reference_numbers"] == 1


def test_sweep_types_a_code_by_its_shape_and_asks_no_reference_number_outside_health(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(monkeypatch, decisions={3: "MEDICAL_CODE", 2: "API_KEY_TOKEN"})
    report, (new,) = run_sweep(tmp_path, [sweep_doc(domain="retail")], monkeypatch)
    assert "?4" not in model.prompts[0] and "⟦REFERENCE_NUMBER|ACC-2024-00917⟧" in model.prompts[0]
    assert labels(new)[0] == ("k3J9xQ2mLp7Z", "API_KEY_TOKEN", "oauth_client_secret", "annotator") and labels(new)[-1] == ("F32.1", "MEDICAL_CODE", "diagnosis_code", "annotator")
    assert report["new_spans_per_class"] == {"API_KEY_TOKEN": 1, "MEDICAL_CODE": 1} and report["moved_reference_numbers"] == 0


def test_sweep_makes_no_call_without_a_candidate_and_none_on_a_second_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    plain = step_2_doc("Order ref: ORD-55120\nFieber", [("ORD-55120", "REFERENCE_NUMBER", "order_invoice_ticket_number")], {}, "t-1")
    model = FakeModel(monkeypatch, decisions={1: "PASSWORD"})
    first, written = run_sweep(tmp_path, [sweep_doc(), plain], monkeypatch)
    assert len(model.prompts) == 1 and first["documents_with_a_candidate"] == 1
    assert labels(written[1]) == labels(plain) and written[1].meta["relabel"]["steps"] == [1, 2, 4]
    files = {name: (tmp_path / "swept" / name).read_bytes() for name in ("docs.jsonl", "failed.jsonl", "sweep_report.json", "swept.jsonl")}
    model = FakeModel(monkeypatch)
    assert wide_remap.sweep(None, tmp_path / "swept" / "in" / "docs.jsonl", tmp_path / "swept", workers=1) == first and not model.prompts
    assert files == {name: (tmp_path / "swept" / name).read_bytes() for name in files}


def test_sweep_keeps_a_document_whose_decisions_cannot_be_used_and_lists_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(monkeypatch, decisions={3: "PASSWORD"})  # a reference number of the sheet can only become a HEALTH_ID
    doc = sweep_doc()
    report, (new,) = run_sweep(tmp_path, [doc], monkeypatch)
    assert new == doc and len(model.prompts) == 2 and "candidate ?3 can be HEALTH_ID or NONE, not PASSWORD" in model.prompts[1]
    assert list(report["failed"]) == ["t-0"] and report["calls"] == 2 and report["per_pattern"]["basic_auth"] == {"hits": 1, "decisions": {}}
    assert [json.loads(line)["id"] for line in (tmp_path / "swept" / "failed.jsonl").read_text().splitlines()] == ["t-0"]


def test_the_steps_are_1_2_3_then_1_2_4_or_1_2_3_4_and_sweep_runs_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    FakeModel(monkeypatch, decisions={1: "PASSWORD"}, errors={"t-1": wide_remap.Rejected("DATE after a birth cue: 'x'")})
    _, found = run_find(tmp_path, [sweep_doc("t-0"), sweep_doc("t-1")])
    assert [doc.meta["relabel"]["steps"] for doc in found] == [[1, 2, 3], [1, 2]]
    _, swept = run_sweep(tmp_path, found, monkeypatch)
    assert [doc.meta["relabel"]["steps"] for doc in swept] == [[1, 2, 3, 4], [1, 2, 4]]
    assert all(("dXNlcjpwYXNz", "PASSWORD", "basic_auth_encoded", "annotator") in labels(doc) for doc in swept)
    with pytest.raises(ValueError, match=r"step 4 needs a document with the steps \[1, 2\] or \[1, 2, 3\]"):
        run_sweep(tmp_path, swept, monkeypatch, "again")
    step_1 = relabel_doc(replace_text(v1_doc([], doc_id="t-9"), SWEEP_TEXT, SWEEP_PARTS))
    report, (kept,) = run_sweep(tmp_path, [step_1], monkeypatch, "step_1")
    assert kept == step_1 and report["failed"] == {"t-9": "not at step 2: the steps of the document are [1]"}


def test_the_command_line_runs_find_and_sweep(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    model = FakeModel(monkeypatch, decisions={1: "PASSWORD"})
    monkeypatch.setattr(wide_remap.closed_patterns, "hits", fake_hits)
    monkeypatch.setattr(wide_remap.anthropic, "Anthropic", lambda max_retries: None)
    source, sheets = write_old_set(tmp_path, [sweep_doc()])
    monkeypatch.setattr(sys, "argv", ["wide_remap", "find", "--docs", str(source), "--sheets", str(sheets), "--out", str(tmp_path / "f"), "--workers", "1"])
    wide_remap.main()
    assert json.loads(capsys.readouterr().out)["documents"] == 1 and len(model.passes) == 1
    monkeypatch.setattr(sys, "argv", ["wide_remap", "sweep", "--docs", str(tmp_path / "f" / "docs.jsonl"), "--out", str(tmp_path / "s"), "--workers", "1"])
    wide_remap.main()
    assert json.loads(capsys.readouterr().out)["new_spans_per_class"] == {"PASSWORD": 1}
    assert next(iter(read_jsonl(tmp_path / "s" / "docs.jsonl"))).meta["relabel"]["steps"] == [1, 2, 3, 4]


# ---- the fix round of wave 3: what the reviewers broke ----

def test_a_decision_call_has_its_own_short_system_text_and_not_the_one_of_the_find_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    find_model = FakeModel(monkeypatch, decisions={1: "POLITICAL_OR_UNION"})
    run_find(tmp_path, [old_doc()])
    sweep_model = FakeModel(monkeypatch, decisions={1: "PASSWORD"})
    run_sweep(tmp_path, [sweep_doc()], monkeypatch)
    assert find_model.systems == sweep_model.systems == [(wide_remap.wide_annotate.MODEL, wide_remap.DECISION_SYSTEM)]
    # The system text of the pass says that a numbered mark is a date or an amount; the decision calls give other classes.
    assert "DATE" not in wide_remap.DECISION_SYSTEM and len(wide_remap.DECISION_SYSTEM) < 1500 and "⟦?number|" in wide_remap.DECISION_SYSTEM
    swept = json.loads((tmp_path / "swept" / "swept.jsonl").read_text().splitlines()[0])
    monkeypatch.setattr(wide_remap.wide_annotate, "SYSTEM", wide_remap.wide_annotate.SYSTEM + " One more rule.")
    FakeModel(monkeypatch)
    wide_remap.sweep(None, tmp_path / "swept" / "in" / "docs.jsonl", tmp_path / "swept", workers=1)  # the rows of the sweep do not hang on the find prompt
    assert swept["sweep_prompt_sha"] == wide_remap.prompt_sha(wide_remap.DECISION_SYSTEM, wide_remap.SWEEP_HEAD, wide_remap.SWEEP_RULES)


def test_a_hit_of_a_pattern_can_only_get_the_class_of_its_pattern(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert set(wide_remap.PATTERN_CLASSES) == {*wide_remap.closed_patterns.PATTERN_NAMES, wide_remap.REFERENCE_PATTERN}
    assert {name for names in wide_remap.PATTERN_CLASSES.values() for name in names} == set(wide_remap.SWEEP_CLASSES)
    model = FakeModel(monkeypatch, decisions={1: "API_KEY_TOKEN"})  # the habit of v1: the Basic value as a token
    doc = sweep_doc()
    report, (new,) = run_sweep(tmp_path, [doc], monkeypatch)
    assert "?1 can be PASSWORD or NONE." in model.prompts[0] and "?5 can be MEDICAL_CODE or NONE." in model.prompts[0]
    assert new == doc and len(model.prompts) == 2 and "candidate ?1 can be PASSWORD or NONE, not API_KEY_TOKEN" in model.prompts[1]
    assert list(report["failed"]) == ["t-0"]
    monkeypatch.setattr(wide_remap.closed_patterns, "hits", lambda text, spans: [(text.index("4f9a"), text.index("4f9a") + 4, "person_record_id")])
    FakeModel(monkeypatch, decisions={1: "HEALTH_ID"})  # an id of a person record is a CUSTOMER_ID or, in a patient record, a HEALTH_ID
    write_jsonl(tmp_path / "two" / "in" / "docs.jsonl", [doc])
    wide_remap.sweep(None, tmp_path / "two" / "in" / "docs.jsonl", tmp_path / "two", workers=1)
    (new,) = read_jsonl(tmp_path / "two" / "docs.jsonl")
    assert ("4f9a", "HEALTH_ID", "fhir_patient_reference_id", "annotator") in labels(new)


def test_a_row_that_a_stopped_run_cut_is_asked_again_and_a_line_that_is_no_row_is_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    docs = [old_doc("t-0"), old_doc("t-1"), old_doc("t-2")]
    # A reason can hold a line separator of the text: U+2028 is no line end of the row file.
    model = FakeModel(monkeypatch, errors={"t-0": wide_remap.Rejected("DATE after a birth cue: 'geb.\u2028 01.02.1990'")})
    source, sheets = write_old_set(tmp_path, docs)
    wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    rows = tmp_path / "found" / "found.jsonl"
    whole = rows.read_text(encoding="utf-8")
    first, second, third = whole.split("\n")[:3]
    rows.write_text(first + "\n" + second + "\n" + third[:40], encoding="utf-8")  # the run was killed inside the last row
    model = FakeModel(monkeypatch)
    report = wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    assert [sheet.id for sheet, _, _ in model.passes] == ["t-2"] and list(report["failed"]) == ["t-0"]
    assert rows.read_text(encoding="utf-8") == whole and "found.jsonl: the last row has no line end" in capsys.readouterr().err
    rows.write_text(first + "\n" + "{not a row}\n" + third + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"found\.jsonl: line 2 is no row"):
        wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)


def test_a_row_is_bound_to_the_spans_of_its_document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    FakeModel(monkeypatch, decisions={1: "POLITICAL_OR_UNION"})
    source, sheets = write_old_set(tmp_path, [old_doc()])
    report = wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    assert report["class_changes"]["total"] == 1
    relabelled = old_doc()  # the same text after another step 2: the union is a place now
    at = next(index for index, span in enumerate(relabelled.spans) if relabelled.text[span.start:span.end] == "ver.di")
    relabelled.spans[at] = Span(relabelled.spans[at].start, relabelled.spans[at].end, "LOCATION")
    relabelled.meta["span_types"][at] = "city"
    write_jsonl(source, [relabelled])
    model = FakeModel(monkeypatch)
    with pytest.raises(ValueError, match="t-0: the row is of other spans"):
        wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    assert not model.passes
    doc = old_doc()
    with pytest.raises(ValueError, match="is no span of the document"):
        wide_remap.with_labels(doc, {}, {Span(0, 3, "ORGANIZATION"): ("RELIGION", "religious_membership")}, 3)


@pytest.mark.parametrize(("line", "name", "kind"), [
    ("Mitglied der Christlich Demokratischen Union", "Christlich Demokratischen Union", "political_party_membership"),
    ("membre de l'Union pour un mouvement populaire", "Union pour un mouvement populaire", "political_party_membership"),
    ("member of the European Union Youth Party", "European Union Youth Party", "political_party_membership"),
    ("Mitglied der Jungen Union und der CDU", "CDU", "political_party_membership"),
    ("miembro de la Unión Cívica Radical", "Unión Cívica Radical", "political_party_membership"),
    ("Mitglied der Gewerkschaft ver.di", "ver.di", "trade_union_membership"),
    ("member of the trade union Unite", "Unite", "trade_union_membership"),
    ("member of the labour union Unite", "Unite", "trade_union_membership"),
    ("membre du syndicat CGT Cheminots", "CGT Cheminots", "trade_union_membership"),
    ("afiliado al sindicato UGT", "UGT", "trade_union_membership"),
    ("iscritto al sindacato CGIL", "CGIL", "trade_union_membership"),
    ("filiado no Sindicato dos Bancários", "Sindicato dos Bancários", "trade_union_membership"),  # the word is in the name
])
def test_a_union_has_the_union_type_by_a_word_of_a_trade_union_and_not_by_the_word_union(line: str, name: str, kind: str) -> None:
    doc = step_2_doc(f"Note\n{line}\nEnd", [(name, "ORGANIZATION", "")], {"0": "union_or_party_name"})
    assert wide_remap.changed_type(doc, doc.spans[0], "POLITICAL_OR_UNION") == kind
    assert wide_remap.changed_type(doc, doc.spans[0], "RELIGION") == "religious_membership"


def test_find_fails_a_document_whose_new_spans_cannot_be_written_and_runs_again_without_a_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docs = [old_doc(f"t-{number}") for number in range(3)]
    smokes, since = place(OLD_TEXT, SMOKES, "SUBSTANCE_USE"), place(OLD_TEXT, "seit 2010", "DATE")
    line_break = Span(OLD_TEXT.index("\nSie raucht"), OLD_TEXT.index("\nSie raucht") + 11, "SUBSTANCE_USE")
    model = FakeModel(monkeypatch, additions={"t-0": {smokes: "tobacco_use", since: "date_partial"}, "t-1": {line_break: "tobacco_use"}, "t-2": {smokes: "tobacco_use"}})
    report, written = run_find(tmp_path, docs)
    assert written[0] == docs[0] and written[1] == docs[1] and written[2].meta["relabel"]["steps"] == [1, 2, 3]
    assert list(report["failed"]) == ["t-0", "t-1"] and report["failed_per_cause"] == {"labels not written": 2} and report["additions"]["total"] == 1
    assert "touches the span" in report["failed"]["t-0"] and "starts or ends on white space" in report["failed"]["t-1"]
    assert report["calls"] == 3 * (3 + 1)  # the calls of the failed documents count
    model = FakeModel(monkeypatch)
    assert wide_remap.find(None, tmp_path / "v2" / "docs.jsonl", tmp_path / "sheets.jsonl", tmp_path / "found", workers=1) == report and not model.passes


def test_find_counts_a_span_of_the_pass_on_a_span_of_the_document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    doc = old_doc()
    on_the_name = place(OLD_TEXT, "Patientin: Ida", "OCCUPATION")  # no time stamp over a date: the pass should never give it
    FakeModel(monkeypatch, additions={"t-0": {on_the_name: "occupation_or_job_title", place(OLD_TEXT, SMOKES, "SUBSTANCE_USE"): "tobacco_use"}})
    report, (new,) = run_find(tmp_path, [doc])
    assert len(new.spans) == len(doc.spans) + 1 and report["additions"]["total"] == 1
    assert report["additions_on_a_span"] == 1 and report["stamps_not_replaced"] == 0
    row = json.loads((tmp_path / "found" / "found.jsonl").read_text())
    assert row["on_a_span"] == [{"start": on_the_name.start, "end": on_the_name.end, "label": "OCCUPATION", "type": "occupation_or_job_title"}]


def test_find_refuses_a_sheet_id_that_stands_twice_and_a_document_that_breaks_the_format_before_any_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(monkeypatch)
    source, sheets = write_old_set(tmp_path, [old_doc("t-0"), old_doc("t-1")])
    sheets.write_text(sheets.read_text() + sheets.read_text().splitlines()[0] + "\n")
    with pytest.raises(ValueError, match="two sheets have the id t-0"):
        wide_remap.find(None, source, sheets, tmp_path / "found", workers=1)
    broken = old_doc("t-0")
    broken.meta["span_sources"][0] = "writer"
    source, sheets = write_old_set(tmp_path / "broken", [broken])
    with pytest.raises(ValueError, match=r"meta\['span_sources'\]"):
        wide_remap.find(None, source, sheets, tmp_path / "broken" / "found", workers=1)
    assert not model.passes


# ---- the scripts of package olddocs: the gate of step 5 and the count of what v1 left without a label ----

GATE = ROOT / "results/logs/v2_build/olddocs/step5_gate.py"
COUNT = ROOT / "results/logs/v2_build/olddocs/count_unlabelled.py"
GATE_DOCS = [
    ("g-0", "Befund: Fieber und Husten.\nKeine Ödeme.", [("Fieber", "HEALTH", ""), ("Husten", "HEALTH", "")],
     {"0": "symptom_or_clinical_finding", "1": "symptom_or_clinical_finding"}, {"0": "symptom_or_clinical_finding", "1": "diagnosis_or_condition"}),
    ("g-1", "Diagnose: Asthma\nOrt: Graz", [("Asthma", "HEALTH", "diagnosis_or_condition"), ("Graz", "LOCATION", "city")], {}, {}),
    ("g-2", "Name: Ida Rau\nBeruf: Pflegerin", [("Ida Rau", "PERSON_NAME", "person_full_name"), ("Pflegerin", "OCCUPATION", "")],
     {"1": "occupation_or_job_title"}, {"1": "employment_status"}),
]


def gate_fixture(folder: Path, add_the_missed_fact: bool = True) -> tuple[list[Doc], list[str]]:
    """Three old documents with their v1 file, two kind runs and a verify list (3 HEALTH spans, 1 missed fact) in `folder`; the documents
    after step 3 (the missed fact "Ödeme" is a new span) and the arguments of the gate script."""
    old = [replace_text(v1_doc([], doc_id=doc_id), text, parts) for doc_id, text, parts, _, _ in GATE_DOCS]
    write_jsonl(folder / "v1.jsonl", old)
    for name, column in (("kinds.jsonl", 3), ("kinds_again.jsonl", 4)):
        (folder / name).write_text("".join(json.dumps(kinds_row(doc, entry[column])) + "\n" for doc, entry in zip(old, GATE_DOCS, strict=True)))
    new = [relabel_doc(doc, kinds_row(doc, entry[3])) for doc, entry in zip(old, GATE_DOCS, strict=True)]
    missed = {place(GATE_DOCS[0][1], "Ödeme", "HEALTH_CONDITION"): "symptom_or_clinical_finding"} if add_the_missed_fact else {}
    new = [wide_remap.with_labels(doc, missed if doc.id == "g-0" else {}, {}, 3) for doc in new]
    rows = [{"doc": doc.id, "kind": "=", "gold": span.label, "text": doc.text[span.start:span.end], "source": "annot"} for doc in old for span in doc.spans]
    (folder / "list").mkdir()
    (folder / "list" / "diff.json").write_text(json.dumps(rows))
    (folder / "list" / "judgements.json").write_text(json.dumps({"wrong": [], "missed": [{"doc": "g-0", "class": "HEALTH", "text": "Ödeme (second line)"}]}))
    arguments = ["--set", "fixture", "--v1", str(folder / "v1.jsonl"), "--docs", str(folder / "out.jsonl"), "--kinds", str(folder / "kinds.jsonl"),
                 "--kinds-again", str(folder / "kinds_again.jsonl"), "--verify", str(folder / "list"), "--min-kind-spans", "3"]
    return new, arguments


def run_script(script: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *arguments], capture_output=True, text=True, check=False, env={"PYTHONPATH": str(ROOT / "src")})


def test_the_gate_script_prints_the_health_recall_and_the_agreement_of_two_kind_runs(tmp_path: Path) -> None:
    new, arguments = gate_fixture(tmp_path)
    write_jsonl(tmp_path / "out.jsonl", new)
    result = run_script(GATE, *arguments)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1. v1 spans: 6 spans in 3 documents; 3 output documents; steps {'[1, 2, 3]': 3}" in result.stdout and "ok: every v1 span is there" in result.stdout
    assert "2. health family recall, verify list (3 documents): before 3/4 = 75.0%, after 4/4 = 100.0%" in result.stdout
    assert "3 HEALTH spans of the v1 documents (3 rows of the list), 1 missed facts, not placed: none" in result.stdout
    assert "the agreement of two kind runs on 3 spans that the model typed in both" in result.stdout
    assert f"{'HEALTH_CONDITION':<26}{4:>7}{2:>7}{2:>7}{2:>7}{'1.000':>8}" in result.stdout  # 4 spans in the documents; both runs gave the class to 2
    assert result.stdout.rstrip().endswith("GATE PASSED")
    few = run_script(GATE, *arguments[:-1], "300")
    assert few.returncode == 1 and "FAILED: the two kind runs typed 3 spans in both: fewer than 300" in few.stdout


def test_the_gate_script_fails_when_a_v1_span_is_gone_and_when_the_health_recall_falls(tmp_path: Path) -> None:
    new, arguments = gate_fixture(tmp_path)
    broken = new[0]
    broken.spans, broken.meta["span_types"], broken.meta["span_sources"] = broken.spans[1:], broken.meta["span_types"][1:], broken.meta["span_sources"][1:]
    write_jsonl(tmp_path / "out.jsonl", new)
    result = run_script(GATE, *arguments)
    assert result.returncode == 1 and "g-0: v1 span HEALTH [8:14] 'Fieber' is gone" in result.stdout
    assert result.stdout.rstrip().endswith("GATE FAILED: 1 v1 spans or documents are gone or changed")
    new, arguments = gate_fixture(tmp_path / "moved", add_the_missed_fact=False)
    span = new[1].spans[0]
    new[1].spans[0] = Span(span.start, span.end, "OCCUPATION")  # the span is there, but it left the health family
    write_jsonl(tmp_path / "moved" / "out.jsonl", new)
    result = run_script(GATE, *arguments)
    assert result.returncode == 1 and "before 3/4 = 75.0%, after 2/4 = 50.0%" in result.stdout
    assert "FAILED: the health recall on the verify list fell from 3 to 2 of 4" in result.stdout
    write_jsonl(tmp_path / "moved" / "out.jsonl", new[:2])
    assert "document g-2 is missing" in run_script(GATE, *arguments).stdout


def test_the_count_script_lists_the_documents_with_a_word_of_a_new_kind_outside_every_span(tmp_path: Path) -> None:
    docs = [replace_text(v1_doc([], doc_id="c-0"), "Sie raucht täglich.\nBefund: Fieber", [("Fieber", "HEALTH", "")]),
            replace_text(v1_doc([], doc_id="c-1"), "Status: Raucherin\nKrankschreibung bis 03.05.2024", [("Raucherin", "HEALTH", ""), ("03.05.2024", "DATE", "")]),
            replace_text(v1_doc([], doc_id="c-2"), "Befund: Fieber", [("Fieber", "HEALTH", "")])]
    docs[2].source = "wide_other"
    write_jsonl(tmp_path / "docs.jsonl", docs)
    result = run_script(COUNT, "--docs", str(tmp_path / "docs.jsonl"), "--out", str(tmp_path / "out"))
    assert result.returncode == 0, result.stdout + result.stderr
    counts = json.loads((tmp_path / "out" / "counts.json").read_text())
    assert counts == json.loads(result.stdout) and counts["documents"] == {"wide_other": 1, "wide_test": 2, "all": 3}
    hits = counts["documents_with_a_hit"]
    assert hits["substance_use"] == {"wide_other": 0, "wide_test": 1, "all": 1} and hits["sick_leave"] == {"wide_other": 0, "wide_test": 1, "all": 1}
    assert hits["closed_patterns"]["all"] == 0 and hits["victim_status"]["all"] == 0
    assert counts["documents_with_a_word_of_any_kind_of_step_3"] == {"wide_other": 0, "wide_test": 2, "all": 2}
    assert (tmp_path / "out" / "substance_use.ids.txt").read_text() == "c-0\n" and (tmp_path / "out" / "sick_leave.ids.txt").read_text() == "c-1\n"
    assert (tmp_path / "out" / "family_history.ids.txt").read_text() == ""


def test_the_gate_script_fails_on_an_old_span_with_another_class_and_counts_the_three_changes_of_d38(tmp_path: Path) -> None:
    new, arguments = gate_fixture(tmp_path)
    # One more old document with the three cases: a body after a word of membership, a sum after a word of maintenance, a health number.
    text = "Mitglied der Pfarrei St. Martin\nUnterhalt: 320,00 EUR\nRezept-Nr.: 4471902"
    parts = [("St. Martin", "ORGANIZATION", ""), ("320,00 EUR", "AMOUNT", ""), ("4471902", "REFERENCE_NUMBER", "order_invoice_ticket_number")]
    v1 = replace_text(v1_doc([], doc_id="g-3"), text, parts)
    write_jsonl(tmp_path / "v1.jsonl", [*read_jsonl(tmp_path / "v1.jsonl"), v1])
    row = kinds_row(v1, {"0": "religious_community_name"})
    for name in ("kinds.jsonl", "kinds_again.jsonl"):
        (tmp_path / name).write_text((tmp_path / name).read_text() + json.dumps(row) + "\n")
    parish, sum_, number = relabel_doc(v1, row).spans
    found = wide_remap.with_labels(relabel_doc(v1, row), {}, {parish: ("RELIGION", "religious_membership"), sum_: ("INCOME", "maintenance_or_garnishment")}, 3)
    swept = wide_remap.with_labels(found, {}, {number: ("HEALTH_ID", "order_accession_specimen_or_report_number")}, 4)
    write_jsonl(tmp_path / "out.jsonl", [*new, swept])
    result = run_script(GATE, *arguments[:-1], "4")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "class changes that decision D38 allows: {'AMOUNT -> INCOME': 1, 'ORGANIZATION -> RELIGION': 1, 'REFERENCE_NUMBER -> HEALTH_ID': 1}" in result.stdout
    assert "ok: every other old span has the class, the entity type and the source of step 2" in result.stdout
    # The same changes in a document that did not have the step, a name that became a place, and a document that stands twice.
    wrong = copy.deepcopy(new)
    name = wrong[2].spans[0]
    wrong[2].spans[0], wrong[2].meta["span_types"][0] = Span(name.start, name.end, "LOCATION"), "city"
    early = wide_remap.with_labels(relabel_doc(v1, row), {}, {number: ("HEALTH_ID", "order_accession_specimen_or_report_number")}, 3)
    write_jsonl(tmp_path / "out.jsonl", [*wrong, early])
    result = run_script(GATE, *arguments[:-1], "4")
    assert result.returncode == 1 and "ok: every v1 span is there with the same offsets" in result.stdout
    assert "g-2: old span [6:13] 'Ida Rau' is PERSON_NAME/person_full_name/sheet after step 2 and LOCATION/city/sheet in the output" in result.stdout
    assert "'4471902' is REFERENCE_NUMBER/order_invoice_ticket_number/sheet after step 2 and HEALTH_ID/order_accession_specimen_or_report_number/sheet" in result.stdout
    assert "FAILED: 2 old spans have another class, entity type or source than after step 2" in result.stdout and "health family recall" in result.stdout
    write_jsonl(tmp_path / "out.jsonl", [*new, swept, swept])
    result = run_script(GATE, *arguments[:-1], "4")
    assert result.returncode == 1 and "document g-3 stands 2 times in the output" in result.stdout and "5 output documents" in result.stdout


def test_the_count_script_skips_titles_general_texts_the_cue_of_a_labelled_fact_and_words_of_another_sense(tmp_path: Path) -> None:
    fever = ("Fieber", "HEALTH", "")
    far = "Familienanamnese: unauffällig, zu den Eltern und den Geschwistern liegen keine Angaben vor, siehe Vorbericht. Diabetes"
    cases = [
        ("n-0", "KRANKSCHREIBUNG\nÄrztliches Zeugnis über Arbeitsunfähigkeit\n3. Familienanamnese\nBefund: Fieber", [fever], "health_discharge_summary"),  # titles and a heading
        ("n-1", "Sie raucht täglich.\nBefund: Fieber", [fever], "health_public_leaflet"),  # a document type without a person
        ("n-2", "Sie raucht täglich.\nBefund: Fieber", [fever], "community_sermon_or_rules"),
        ("n-3", "Familienanamnese: Mutter mit Diabetes\nBefund: Fieber", [("Diabetes", "HEALTH", ""), fever], "health_discharge_summary"),  # the cue of a span
        ("n-4", "Der Lebensunterhalt ist gesichert, 2 unterhaltsberechtigte Kinder.\nUfficio custodia: in custody since Monday.\nInscrit à la newsletter. "
                "Le budget est adopté. Device enrolment passed.\nBefund: Fieber", [fever], "health_discharge_summary"),  # other senses
        ("n-5", "Er zahlt Kindesunterhalt.\nShe has joint custody of the children.\nBefund: Fieber", [fever], "health_discharge_summary"),
        ("n-6", far, [("Diabetes", "HEALTH", "")], "health_discharge_summary"),  # the next span is far: the word is no cue of it
    ]
    docs = []
    for doc_id, text, parts, document_type in cases:
        doc = replace_text(v1_doc([], doc_id=doc_id), text, parts)
        doc.meta["document_type"] = document_type
        docs.append(doc)
    write_jsonl(tmp_path / "docs.jsonl", docs)
    (tmp_path / "read.tsv").write_text("maintenance_or_garnishment\tn-5\tfact\tpays child maintenance\ncustody_adoption_or_care_status\tn-5\tno\t\n")
    result = run_script(COUNT, "--docs", str(tmp_path / "docs.jsonl"), "--out", str(tmp_path / "out"), "--hand-read", str(tmp_path / "read.tsv"))
    assert result.returncode == 0, result.stdout + result.stderr
    counts = json.loads((tmp_path / "out" / "counts.json").read_text())
    with_a_hit = {kind: entry["all"] for kind, entry in counts["documents_with_a_hit"].items() if entry["all"]}
    assert with_a_hit == {"custody_adoption_or_care_status": 1, "maintenance_or_garnishment": 1, "family_history": 1}
    assert (tmp_path / "out" / "family_history.ids.txt").read_text() == "n-6\n" and (tmp_path / "out" / "maintenance_or_garnishment.ids.txt").read_text() == "n-5\n"
    assert counts["hand_read"] == {"file": str(tmp_path / "read.tsv"), "hits_read": 2, "fact": 1, "doubtful": 0, "no": 1, "precision": 0.5,
                                   "per_kind": {"custody_adoption_or_care_status": {"no": 1}, "maintenance_or_garnishment": {"fact": 1}}}
    (tmp_path / "read.tsv").write_text("sick_leave\tn-0\tfact\ta title\n")
    result = run_script(COUNT, "--docs", str(tmp_path / "docs.jsonl"), "--out", str(tmp_path / "out"), "--hand-read", str(tmp_path / "read.tsv"))
    assert result.returncode != 0 and "n-0 is no hit of the kind 'sick_leave' in this run" in result.stderr


@pytest.mark.parametrize(("line", "candidate"), [
    ("Specimen ID: S-20240917", True), ("Rezept-Nr.: 4471902", True), ("N° d'ordonnance : 4471902", True), ("Nº de receta: 4471902", True),
    ("Numero ricetta: 4471902", True), ("Receita n.º 4471902", True), ("Échantillon n° 4471902", True), ("Muestra: 4471902", True),
    ("Invoice no.: 4471902", False), ("Lot: 4471902", False), ("Prescriber: Dr. Rau, phone 030 1234, fax 030 1235, ref 4471902", False),
])
def test_a_reference_number_of_the_sheet_after_a_word_of_a_health_number_is_a_candidate_of_the_sweep(monkeypatch: pytest.MonkeyPatch, line: str, candidate: bool) -> None:
    monkeypatch.setattr(wide_remap.closed_patterns, "hits", lambda text, spans: [])
    value = line.split()[-1]
    doc = step_2_doc(f"Befund\n{line}\nEnde", [(value, "REFERENCE_NUMBER", "order_invoice_ticket_number")], {})
    assert [(doc.text[span.start:span.end], name) for span, name in wide_remap.sweep_candidates(doc)] == ([(value, "reference_number_after_health_cue")] if candidate else [])
    doc.meta["domain"] = "retail"
    assert wide_remap.sweep_candidates(doc) == []


# ---- gate G4: the decision texts after their first probe against the model (results/logs/v2_build/olddocs-2/probe) ----

def test_the_class_check_tells_the_members_of_a_body_as_a_group_from_the_membership_of_a_person() -> None:
    """Probe of the first text: "Les membres du syndicat CGT Cheminots ont distribué des tracts" got POLITICAL_OR_UNION in 2 of 2 runs and
    "Les membres de la paroisse Saint-Jean ont prêté la salle" got RELIGION in 1 of 2. No private person is named there: the body stays."""
    rules = wide_remap.CLASS_CHECK_RULES
    assert "a certain person" in rules and "The members of a body as a group are no certain person" in rules
    assert "\"the members of the union handed out leaflets\"" in rules and "\"members of the parish lent the hall\"" in rules
    assert "a professional body or chamber" in rules  # the boundary of the class POLITICAL_OR_UNION: a bar association has no label
    # Second probe: "a member of Gamblers Anonymous" got SUBSTANCE_USE in 2 of 2 runs; an addiction without a substance is not of that class.
    assert "not one for gambling, gaming or another habit without a substance" in rules
    for name in (*wide_remap.CHANGED_CLASSES["ORGANIZATION"], *wide_remap.CHANGED_CLASSES["AMOUNT"]):
        assert name in rules


def test_the_sweep_rules_give_the_id_of_a_patient_to_health_id_and_no_class_to_a_credit_note() -> None:
    """Probe of the first text: the UUID after "Patient/" got CUSTOMER_ID in 2 of 2 runs (the class text of HEALTH_ID names this id), and
    the number of a credit note after "crédit n°" got BANK_ACCOUNT in 1 of 2."""
    rules = {line.split(":")[0].lstrip("- "): line for line in wide_remap.SWEEP_RULES.split("\n") if line.startswith("- ")}
    assert set(rules) == set(wide_remap.SWEEP_CLASSES)
    assert "Patient/" in rules["HEALTH_ID"] and "patient_id" in rules["HEALTH_ID"] and "UUID" in rules["HEALTH_ID"]
    assert "Not the id of a patient: that is HEALTH_ID" in rules["CUSTOMER_ID"]
    assert "credit note" in rules["BANK_ACCOUNT"] and "NONE" in rules["BANK_ACCOUNT"]


def test_the_decision_texts_are_those_that_the_probe_read() -> None:
    """The texts of the decision calls in the state that ran against the model (2 runs each, results/logs/v2_build/olddocs-2/probe/*_tally.json:
    class check 88 of 88 decisions right in both runs, sweep 41 of 41). A text that changes needs a new probe; then its new hash goes here."""
    assert wide_remap.prompt_sha(wide_remap.DECISION_SYSTEM, wide_remap.CLASS_CHECK_HEAD, wide_remap.CLASS_CHECK_RULES)[:12] == "e560304869ff"
    assert wide_remap.prompt_sha(wide_remap.DECISION_SYSTEM, wide_remap.SWEEP_HEAD, wide_remap.SWEEP_RULES)[:12] == "9e127607bc12"


# ---- fix round of gate G4: two readers judged 135 hits of the word lists on train_wide_21k (olddocs-2/hand_read_105.tsv, review4-data/hand_read_30.tsv) ----

NOT_A_FACT = [
    ("x-0", "INFO chat pid=4131 user=- msg='Sie raucht täglich, krankgeschrieben'", "log"),  # a line of a machine log: a chat, a search query, a smoke test
    ("x-1", "Prestation demandée : [x] Chômage   [ ] Famille   [ ] Invalidité", "form"),  # the box of the word is not ticked
    ("x-2", "Type de prestation: ☒ Assurance-emploi ☐ Logement ☐ Invalidité\n[ ] Fit for work with modified duties", "form"),
    ("x-3", "La studentessa di seguito indicata ha riportato i voti.\nSono uno studente di nazionalità messicana.", "prose"),
]
A_FACT = [
    ("y-0", "Sie raucht täglich.", "prose", "substance_use"),
    ("y-1", "Prestation demandée : [ ] Chômage   [x] Invalidité", "form", "administrative_health_status"),  # the box of the word is ticked
    ("y-2", "In my opinion the patient is:\n[x] Unfit for work\n[ ] Fit for normal duties", "form", "administrative_health_status"),  # a line of a ticked box is no heading
    ("y-3", "È una studentessa di Medicina.", "prose", "enrolment_status_or_field_of_study"),
    # Label space v2 labels the term of a denied fact (find prompt, rule 2 of the sensitive classes: "[Diabetes]: [ ] Sim [x] Não"; the
    # example "form line with a no: [Smoking]: no" of tobacco_use), so an old document with such a line lacks a label: the word stays a hit.
    ("y-4", "Fumador: [ ] Sí  [x] No", "form", "substance_use"),
    ("y-5", "Pensão alimentícia recebida: [ ] Sim  [X] Não", "form", "maintenance_or_garnishment"),
    ("y-6", "He does not smoke.", "prose", "substance_use"),
    ("y-7", "Toxicology screening was negative for alcohol.", "prose", "substance_use"),
]


def test_the_count_script_skips_a_log_and_a_box_that_is_not_ticked_and_keeps_a_denied_fact(tmp_path: Path) -> None:
    docs = []
    for doc_id, text, layout, *_ in (*NOT_A_FACT, *A_FACT):
        docs.append(replace_text(v1_doc([], doc_id=doc_id, layout=layout), text + "\nBefund: Fieber", [("Fieber", "HEALTH", "")]))
    write_jsonl(tmp_path / "docs.jsonl", docs)
    result = run_script(COUNT, "--docs", str(tmp_path / "docs.jsonl"), "--out", str(tmp_path / "out"))
    assert result.returncode == 0, result.stdout + result.stderr
    found = {kind: (tmp_path / "out" / f"{kind}.ids.txt").read_text().split() for kind in json.loads(result.stdout)["documents_with_a_hit"]}
    wanted: dict[str, list[str]] = {}
    for doc_id, _, _, kind in A_FACT:
        wanted.setdefault(kind, []).append(doc_id)
    assert {kind: ids for kind, ids in found.items() if ids} == wanted
