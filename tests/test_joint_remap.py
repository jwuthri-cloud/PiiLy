"""Joint tests of package remap (build round 5): what wide_remap, wide_kinds and the gazetteer share with the v2 taxonomy (package
taxonomy), with policy (package plumbing), with the kind table of the model (package kinds) and with the annotator (package
annotator-core). The tests on the set read data/synth/train_wide_r2r3_v2s1, the output of step 1 on train_wide_r2r3. No network."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from piily import policy
from piily.synth import gazetteer, taxonomy, wide_annotate, wide_kind_model, wide_kinds, wide_remap
from piily.types import Doc, Span, read_jsonl, write_jsonl
from test_wide_remap import MIXED, ROW_TYPES, kinds_row, v1_doc

ROOT = Path(__file__).resolve().parents[1]
V1_SET = ROOT / "data/synth/train_wide_r2r3/docs.jsonl"
V2_SET = ROOT / "data/synth/train_wide_r2r3_v2s1"
CHECK = ROOT / "results/logs/v2_ab/check_ab_sets.py"
EXCEPTION = "civil_registry_record_number"
# Final step, item 1 (2026-11-28): code reads three more birth cues ("Sono nata e cresciuta a", "è nata e cresciuta in", "Nasci em"), so
# three places of the set are a place of birth by the code of today. The stored set is closed (pinned in
# results/logs/v2_build/batch5/extra_pin.sha256) and holds them as the code before the step wrote them:
# id -> the index of the span, its text, its class and its entity type in the stored set, and the residual count of the stored document.
BEFORE_THE_BIRTH_CUES = {
    "wide_r2_6k-it-000015": (4, "Otranto", "LOCATION", "city", 0),
    "wide_r3_6k-it-000490": (7, "Italia", "REGION_OR_COUNTRY", "country", 5),
    "wide_r3_6k-pt-000411": (5, "Benguela", "LOCATION", "", 6),
}


# ---- the tables against the taxonomy and the kind table of the model ----

def test_every_type_of_both_tables_has_that_class_in_the_taxonomy() -> None:
    for table in (wide_remap.V1_TYPE_CLASS, wide_remap.KIND_CLASS):
        assert {kind: taxonomy.ENTITY[kind].label_class for kind in table} == table


def test_every_type_that_the_model_and_the_code_can_give_has_its_class_in_the_kind_table() -> None:
    assert wide_kind_model.KIND_CLASS.items() <= wide_remap.KIND_CLASS.items()
    by_code = {"date_event", "date_partial", "datetime_timestamp", *wide_kinds.ONE_TYPE.values(), "place_of_birth", gazetteer.COUNTRY, gazetteer.REGION,
               gazetteer.AREA, "diagnosis_code", "treatment_code", "mental_health_condition", "self_harm_or_suicidality",
               "psychotherapy_or_psychiatric_care"}
    assert by_code <= set(wide_remap.KIND_CLASS)
    assert set(wide_remap.KIND_CLASS) == set(wide_kind_model.KIND_CLASS) | by_code
    for kind, name in wide_remap.KIND_CLASS.items():
        assert taxonomy.family(name) in wide_annotate.FIND_CLASSES, kind


def test_the_families_with_one_entity_type_are_those_that_code_types_alone() -> None:
    types: dict[str, list[str]] = {}
    for entity in taxonomy.ENTITY_TYPES:
        types.setdefault(taxonomy.family(entity.label_class), []).append(entity.id)
    alone = {family: kinds[0] for family, kinds in types.items() if family in wide_annotate.FIND_CLASSES and len(kinds) == 1}
    assert alone == wide_kinds.ONE_TYPE


def test_a_moved_type_of_a_removed_class_is_in_the_table_and_the_residual_class_is_in_its_family() -> None:
    removed = {"HEALTH", "GOVERNMENT_ID"}
    assert not removed & set(policy.classes(policy.V2)) and removed <= set(policy.classes(policy.V1))
    for family, name in wide_remap.RESIDUAL.items():
        assert name in taxonomy.FAMILIES[family] and taxonomy.CLASS[name].completion == "annotated"
    # Every family that lost its name has a residual class or only typed spans (the three identity classes are closed).
    assert {family for family in taxonomy.FAMILIES if family not in taxonomy.CLASS} == {"HEALTH", "GOVERNMENT_ID"}


def test_the_states_of_the_gazetteer_are_the_country_keys_of_the_taxonomy() -> None:
    assert set(json.loads(gazetteer.PATH.read_text(encoding="utf-8"))["states"]) == set(taxonomy.COUNTRY_KEYS)


# ---- documents ----

def test_a_relabelled_document_passes_the_check_of_its_label_space_in_both_steps() -> None:
    doc = v1_doc(MIXED)
    policy.check_doc(doc)
    for new in (wide_remap.relabel_doc(doc), wide_remap.relabel_doc(doc, kinds_row(doc, ROW_TYPES))):
        policy.check_doc(new)
        assert set(new.meta["annotated_classes"]) == policy.annotated_classes(policy.V2) == set(wide_annotate.ANNOTATED)
        assert policy.legacy_doc(new, policy.V2).spans == policy.legacy_doc(doc, policy.V1).spans


def test_the_named_exception_is_the_only_change_of_the_legacy_projection() -> None:
    doc = v1_doc([("G 2459/2002", "CASE_NUMBER", EXCEPTION), ("AZ 4 C 112/24", "CASE_NUMBER", "court_case_number")])
    old, new = policy.legacy_doc(doc, policy.V1).spans, policy.legacy_doc(wide_remap.relabel_doc(doc), policy.V2).spans
    assert [span.label for span in old] == ["OTHER", "OTHER"] and [span.label for span in new] == ["ID_NUMBER", "OTHER"]


@pytest.fixture(scope="module")
def sets() -> tuple[list[Doc], list[Doc]]:
    return list(read_jsonl(V1_SET)), list(read_jsonl(V2_SET / "docs.jsonl"))


def test_the_set_of_step_1_holds_every_document_and_each_passes_check_doc(sets: tuple[list[Doc], list[Doc]]) -> None:
    old, new = sets
    assert len(old) == len(new) == 10865
    for doc in new:
        policy.check_doc(doc)
        assert doc.meta["relabel"]["steps"] == [1]
    # The set is what the code of today writes, but for the three places of BEFORE_THE_BIRTH_CUES.
    today = [wide_remap.relabel_doc(doc) for doc in old]
    assert {made.id for stored, made in zip(new, today, strict=True) if stored != made} == set(BEFORE_THE_BIRTH_CUES)
    for stored, made in zip(new, today, strict=True):
        if stored.id in BEFORE_THE_BIRTH_CUES:
            index, text, label, kind, residual = BEFORE_THE_BIRTH_CUES[stored.id]
            span = made.spans[index]
            assert (made.text[span.start:span.end], span.label, made.meta["span_types"][index]) == (text, "PLACE_OF_BIRTH", "place_of_birth")
            spans = [*made.spans[:index], Span(span.start, span.end, label), *made.spans[index + 1:]]
            types = [*made.meta["span_types"][:index], kind, *made.meta["span_types"][index + 1:]]
            meta = {**made.meta, "span_types": types, "relabel": {**made.meta["relabel"], "residual": residual}}
            assert stored == replace(made, spans=spans, meta=meta), stored.id


def test_the_legacy_projection_of_the_set_is_equal_but_for_the_named_exception(sets: tuple[list[Doc], list[Doc]]) -> None:
    exceptions = 0
    for a, b in zip(*sets, strict=True):
        assert (a.id, a.text) == (b.id, b.text)
        before, after = policy.legacy_doc(a, policy.V1).spans, policy.legacy_doc(b, policy.V2).spans
        if before != after:
            differing = [kind for kind, old, new in zip(a.meta["span_types"], before, after, strict=True) if old != new]
            assert set(differing) == {EXCEPTION}, a.id
            exceptions += len(differing)
    assert exceptions == 50


def test_the_counts_of_the_manifest_are_those_that_the_scout_measured() -> None:
    manifest = json.loads((V2_SET / "manifest.json").read_text())
    spans = manifest["spans_per_v2_class"]
    assert manifest["input"]["documents"] == 10865 and sum(spans.values()) == manifest["input"]["spans"]
    assert {name: spans[name] for name in ("NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "BIOMETRIC_ID", "TRAVEL_BOOKING_REFERENCE")} == {
        "NATIONAL_ID": 682 + 50, "TAX_ID": 444, "SOCIAL_SECURITY_NUMBER": 362, "BIOMETRIC_ID": 86, "TRAVEL_BOOKING_REFERENCE": 127}
    moves = {(move["v1_class"], move["v2_class"], move["rule"]): move["spans"] for move in manifest["moves"]}
    assert moves["DATE", "TIMESTAMP", "type_table"] == 2608 and moves["LOCATION", "PLACE_OF_BIRTH", "type_table"] == 337
    # The fix round of wave 1: 57 places of the sheet right after a birth-place cue are a place of birth (47 countries, 10 towns),
    # and 308 regions that are also a town or a plain word are a region.
    assert moves["LOCATION", "PLACE_OF_BIRTH", "birth_place_cue"] == 57 and moves["LOCATION", "REGION_OR_COUNTRY", "type_table"] == 2697 - 47
    regions = [moves["LOCATION", "REGION_OR_COUNTRY", "region"], moves["LOCATION", "REGION_OR_COUNTRY", "region_also_a_town"],
               moves["LOCATION", "LOCATION", "region_below_first_level"]]
    assert regions == [1585, 308, 372] and sum(regions) == 2265
    assert moves["LOCATION", "PLACE_OF_BIRTH", "code_kind"] == 42 and spans["PLACE_OF_BIRTH"] == 337 + 57 + 42
    assert moves["HEALTH", "HEALTH_CONDITION", "outside_mental_health"] == 4
    assert manifest["timestamp_spans_with_unit_or_zone_after"] == 232 and spans["TIMESTAMP"] == 14700
    assert set(spans) <= set(policy.classes(policy.V2))


def test_every_span_of_the_set_with_a_type_has_the_class_of_its_type(sets: tuple[list[Doc], list[Doc]]) -> None:
    old, new = sets
    for a, b in zip(old, new, strict=True):
        for span, before, kind, source in zip(b.spans, a.meta["span_types"], b.meta["span_types"], b.meta["span_sources"], strict=True):
            assert source == ("sheet" if before else "annotator") and bool(kind) >= bool(before), b.id
            assert not kind or taxonomy.ENTITY[kind].label_class == span.label, (b.id, kind, span.label)


# ---- the check script of the A/B sets ----

def check(a: Path, b: Path, *more: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CHECK), "--a", str(a), "--b", str(b), *more], capture_output=True, text=True, check=False)


def test_the_check_script_passes_a_set_of_step_1_and_step_2_and_names_the_exception(tmp_path: Path) -> None:
    docs = [v1_doc([*MIXED, ("G 2459/2002", "CASE_NUMBER", EXCEPTION)], doc_id=f"t-{number}", lang=("de", "fr")[number % 2]) for number in range(4)]
    write_jsonl(tmp_path / "a.jsonl", docs)
    write_jsonl(tmp_path / "b1.jsonl", [wide_remap.relabel_doc(doc) for doc in docs])
    write_jsonl(tmp_path / "b2.jsonl", [wide_remap.relabel_doc(doc, kinds_row(doc, ROW_TYPES)) for doc in docs])
    for name, steps in (("b1.jsonl", "'[1]': 4"), ("b2.jsonl", "'[1, 2]': 4")):
        result = check(tmp_path / "a.jsonl", tmp_path / name, "--documents", "4", "--exceptions", "4")
        assert result.returncode == 0, result.stdout + result.stderr
        assert "OK:" in result.stdout and f"documents per relabel.steps: {{{steps}}}" in result.stdout
        assert "OTHER -> ID_NUMBER): 4 {('NATIONAL_ID', 'de'): 2, ('NATIONAL_ID', 'fr'): 2}" in result.stdout
        assert f"{'SOCIAL_SECURITY_NUMBER':28}{0:>8}{2:>8}{0:>8}{2:>8}{0:>8}{0:>8}{4:>9}" in result.stdout  # en, fr, es, de, it, pt, all


@pytest.mark.parametrize("change", ["label", "text", "offset", "order", "missing", "meta", "exception", "class", "date", "type", "source", "relabel",
                                    "documents", "exceptions"])
def test_the_check_script_fails_on_any_other_difference(tmp_path: Path, change: str) -> None:
    docs = [v1_doc([*MIXED, ("G 2459/2002", "CASE_NUMBER", EXCEPTION)], doc_id=f"t-{number}") for number in range(3)]
    new = [wide_remap.relabel_doc(doc, kinds_row(doc, ROW_TYPES) if change == "relabel" else None) for doc in docs]
    broken, more = new[1], ()
    if change == "label":  # a class of another legacy label: a person name that became an organisation
        broken.spans[0] = type(broken.spans[0])(broken.spans[0].start, broken.spans[0].end, "ORGANIZATION")
    elif change == "text":
        broken.text = broken.text.replace("Wert 0", "Wort 0")
    elif change == "offset":
        broken.spans[0] = type(broken.spans[0])(broken.spans[0].start, broken.spans[0].end - 1, broken.spans[0].label)
    elif change == "order":
        new[0], new[1] = new[1], new[0]
    elif change == "missing":
        del new[2]
    elif change == "meta":
        broken.meta["span_sources"] = broken.meta["span_sources"][:-1]
    elif change == "class":  # another class of the same legacy label: the type us_ssn is no tax number
        broken.spans[1] = type(broken.spans[1])(broken.spans[1].start, broken.spans[1].end, "TAX_ID")
    elif change == "date":  # the date_event of the annotator pass with the class of a time stamp
        broken.spans[6] = type(broken.spans[6])(broken.spans[6].start, broken.spans[6].end, "TIMESTAMP")
    elif change == "type":  # a span of the sheet that lost its entity type
        broken.meta["span_types"][0] = ""
    elif change == "source":
        broken.meta["span_sources"][2] = "sheet"
    elif change == "relabel":  # a v2 document that is no relabelled v1 document
        del broken.meta["relabel"]
    elif change == "documents":
        more = ("--documents", "10865")
    elif change == "exceptions":
        more = ("--exceptions", "50")
    else:  # the type of the exception with another class than NATIONAL_ID
        broken.spans[-1] = type(broken.spans[-1])(broken.spans[-1].start, broken.spans[-1].end, "PERSON_NAME")
    write_jsonl(tmp_path / "a.jsonl", docs)
    write_jsonl(tmp_path / "b.jsonl", new)
    result = check(tmp_path / "a.jsonl", tmp_path / "b.jsonl", *more)
    assert result.returncode == 1 and "FAILED" in result.stdout, result.stdout + result.stderr


def test_the_check_script_passes_the_set_of_step_1() -> None:
    result = check(V1_SET, V2_SET / "docs.jsonl", "--documents", "10865", "--exceptions", "50")
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr
    assert "documents in both arms: 10865" in result.stdout and "): 50 {" in result.stdout
