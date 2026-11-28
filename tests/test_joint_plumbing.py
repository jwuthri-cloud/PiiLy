"""Tests of the package plumbing that need the v2 taxonomy of the generator (build round 5, run at gate G1).

piily.policy holds a copy of the class table so that training and inference do not import piily.synth. These tests
fail when the copy and the taxonomy differ.
"""
import json
from pathlib import Path

from piily import policy, train
from piily.synth import taxonomy
from piily.synth.wide_types import LABEL_SPACE
from piily.types import read_jsonl

ROOT = Path(__file__).resolve().parents[1]
TYPE_MOVES = ROOT / "results" / "logs" / "v2_build" / "architect" / "v1_type_moves.json"
V1_SET = ROOT / "data" / "synth" / "train_wide_r2r3" / "docs.jsonl"
REMAPPED_SET = ROOT / "data" / "synth" / "train_wide_r2r3_v2s1" / "docs.jsonl"  # written by package remap (wide_remap apply, step 1)
L5_EXCEPTION = "civil_registry_record_number"  # the one entity type whose legacy decision changes (CASE_NUMBER -> NATIONAL_ID)


def test_the_generator_writes_the_label_space_v2():
    assert policy.V2 == LABEL_SPACE


def test_the_v2_table_is_a_copy_of_the_taxonomy():
    copied = sorted(tuple(wide) for wide in policy.classes(policy.V2).values())
    source = sorted((c.name, c.tier, c.legacy_label, taxonomy.masked_by_default(c.name), c.completion == "annotated") for c in taxonomy.CLASSES)
    assert copied == source and len(source) == 70


def test_the_policies_of_v2_follow_the_taxonomy():
    v2 = policy.policies(policy.V2)
    assert v2["legacy"] == sorted(c.name for c in taxonomy.CLASSES if c.legacy_label in policy.MUST_MASK) and len(v2["legacy"]) == 30
    assert v2["default"] == sorted(c.name for c in taxonomy.CLASSES if taxonomy.masked_by_default(c.name)) and len(v2["default"]) == 38
    assert v2["default"] == sorted(c.name for c in taxonomy.CLASSES if c.tier == "direct" or c.name == "COMPANY_ID")
    assert policy.annotated_classes(policy.V2) == {c.name for c in taxonomy.CLASSES if c.completion == "annotated"}


def test_v1_parent_is_the_family_map_of_the_taxonomy():
    families = {parent: {parent, *(name for name, other in policy.V1_PARENT.items() if other == parent)} & set(policy.classes(policy.V2))
                for parent in set(policy.V1_PARENT.values())}
    assert {parent: set(members) for parent, members in taxonomy.FAMILIES.items()} == families and len(families) == 6
    for name in policy.classes(policy.V2):
        assert taxonomy.family(name) == policy.V1_PARENT.get(name, name), name
        assert set(policy.from_v1([taxonomy.family(name)])) == families.get(taxonomy.family(name), {name}), name


def test_every_moved_entity_type_keeps_its_legacy_label_except_the_named_one():
    moves = json.loads(TYPE_MOVES.read_text())
    assert len(moves) == 76 and L5_EXCEPTION in moves
    changed = {}
    for type_id, move in moves.items():
        assert taxonomy.ENTITY[type_id].label_class == move["v2_class"], type_id
        before, after = policy.to_legacy(move["v1_class"], policy.V1), policy.to_legacy(move["v2_class"], policy.V2)
        if before != after:
            changed[type_id] = (before, after)
    assert changed == {L5_EXCEPTION: ("OTHER", "ID_NUMBER")}  # decision L5: no other type changes what "legacy" masks


def test_every_entity_type_has_a_v2_class_and_its_legacy_label():
    assert len(taxonomy.ENTITY) > 76
    for type_id, entity in taxonomy.ENTITY.items():
        assert entity.label_class in policy.classes(policy.V2), type_id
        assert taxonomy.legacy_label(type_id) == policy.to_legacy(entity.label_class, policy.V2), type_id


def test_the_trainer_takes_the_remapped_set_and_its_legacy_labels_are_those_of_the_v1_set():
    """Decisions L4 and L5 on real data: arm B1 of the A/B test trains on this file, and validation scores its legacy labels."""
    remapped, space = train.load_docs([REMAPPED_SET])  # check_doc on every document, and every annotated class of v2 is listed
    assert space == policy.V2 and len(remapped) == 10865
    assert set(train.span_counts(remapped, space)["relabel_steps"]) == {"1"}
    moved = other = 0
    for old, new in zip(read_jsonl(V1_SET), remapped, strict=True):
        assert (old.id, old.text, len(old.spans)) == (new.id, new.text, len(new.spans)), old.id
        before, after = policy.legacy_doc(old, policy.V1), policy.legacy_doc(new, policy.V2)
        types = [new.meta["span_types"][sorted(new.spans).index(span)] for span in new.spans]
        for span, legacy, type_id in zip(before.spans, after.spans, types, strict=True):
            if type_id == L5_EXCEPTION:
                assert (span.label, legacy.label, legacy.start, legacy.end) == ("OTHER", "ID_NUMBER", span.start, span.end), old.id
                moved += 1
            else:
                assert span == legacy, old.id
                other += 1
    assert (moved, other) == (50, 148_820)  # the 148,870 spans of the v1 set; 50 are civil registry record numbers (counted on 2026-11-26)
