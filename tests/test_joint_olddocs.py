"""Joint tests of package olddocs (build round 5, wave 3): the steps 3 and 4 of wide_remap with the files of the other packages:
policy.check_doc (plumbing), the real pass wide_annotate.annotate (rules-2) with a fake model, closed_patterns (writer), the
entity types of the class changes in the taxonomy (pools-places adds maintenance_or_garnishment), and the gate script on the
hand lists of round 4. No network."""

import json
import re
from pathlib import Path

import pytest

from piily import policy
from piily.synth import closed_patterns, taxonomy, wide_annotate, wide_kind_model, wide_remap
from piily.types import Span, read_jsonl, write_jsonl
from test_wide_remap import GATE, OLD_TEXT, SMOKES, USAGE, FakeModel, kinds_row, old_doc, place, run_find, run_script, step_2_doc

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "data/synth/wide_pilot4"
BIRTH = "wide_pilot4-en-000056"  # a birth announcement of 139 characters whose 4 spans all come from the sheet


# ---- the tables against the taxonomy ----

def test_every_entity_type_of_the_class_changes_and_of_the_sweep_is_a_type_of_its_class() -> None:
    wide_remap.check_types([*wide_remap.CHANGED_TYPE.items(), ("POLITICAL_OR_UNION", wide_remap.UNION_TYPE), *wide_remap.SWEEP_TYPE.items(),
                            *((name, kind) for (_, name), kind in wide_remap.PATTERN_TYPE.items())])
    assert taxonomy.ENTITY["maintenance_or_garnishment"].label_class == "INCOME"  # package pools-places, task 4


def test_the_classes_of_the_two_steps_are_classes_of_label_space_v2_and_the_patterns_are_those_of_the_writer() -> None:
    classes = policy.classes(policy.V2)
    changed = {name for names in wide_remap.CHANGED_CLASSES.values() for name in names}
    assert {*changed, *wide_remap.CHANGED_CLASSES, *wide_remap.SWEEP_CLASSES, wide_remap.REFERENCE_CLASS, wide_remap.HEALTH_NUMBER_CLASS} <= set(classes)
    assert set(wide_remap.CHANGE_CUE) == set(wide_remap.CHANGED_CLASSES) <= set(wide_annotate.ANNOTATED)
    assert all(not classes[name].annotated for name in wide_remap.SWEEP_CLASSES)  # step 4 gives closed classes only
    assert {pattern for pattern, _ in wide_remap.PATTERN_TYPE} <= set(closed_patterns.PATTERN_NAMES) and wide_remap.REFERENCE_PATTERN not in closed_patterns.PATTERN_NAMES
    assert (wide_remap.OPEN, wide_remap.CLOSE) == (wide_annotate.OPEN, wide_annotate.CLOSE)


def test_every_pattern_of_the_writer_has_its_classes_and_a_hit_gets_no_other_class(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Fix round of wave 3: the class of a hit comes from the table of closed_patterns, the model only says yes or no."""
    assert set(wide_remap.PATTERN_CLASSES) == {*closed_patterns.PATTERN_NAMES, wide_remap.REFERENCE_PATTERN}
    assert all(set(names) <= set(wide_remap.SWEEP_CLASSES) for names in wide_remap.PATTERN_CLASSES.values())
    model = FakeModel(monkeypatch, decisions={1: "API_KEY_TOKEN"})  # the real pattern basic_auth; the class of v1 for such a value
    doc = step_2_doc("GET /\nAuthorization: Basic dXNlcjpwYXNz\nBefund: Fieber", [("Fieber", "HEALTH", "")], {"0": "symptom_or_clinical_finding"})
    write_jsonl(tmp_path / "in" / "docs.jsonl", [doc])
    report = wide_remap.sweep(None, tmp_path / "in" / "docs.jsonl", tmp_path / "swept", workers=1)
    (kept,) = read_jsonl(tmp_path / "swept" / "docs.jsonl")
    assert kept == doc and list(report["failed"]) == ["t-0"] and "candidate ?1 can be PASSWORD or NONE, not API_KEY_TOKEN" in model.prompts[1]
    assert model.systems[0] == (wide_annotate.MODEL, wide_remap.DECISION_SYSTEM) and wide_annotate.MODEL == "claude-sonnet-5-5"


# ---- policy.check_doc on the outputs ----

def test_the_documents_of_find_and_of_sweep_pass_the_check_of_label_space_v2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    FakeModel(monkeypatch, additions={"t-0": {place(OLD_TEXT, SMOKES, "SUBSTANCE_USE"): "tobacco_use"}},
              decisions={1: "POLITICAL_OR_UNION", 2: "RELIGION", 3: "INCOME"}, errors={"t-1": wide_remap.Rejected("DATE after a birth cue: 'x'")})
    text = OLD_TEXT + "\nAuthorization: Basic dXNlcjpwYXNz\nICD-10: F32.1"
    health = step_2_doc(text, [("Fieber", "HEALTH", "")], {"0": "symptom_or_clinical_finding"}, "t-2")
    _, found = run_find(tmp_path, [old_doc("t-0"), old_doc("t-1"), health])
    write_jsonl(tmp_path / "in" / "docs.jsonl", found)
    FakeModel(monkeypatch, decisions={1: "PASSWORD"})
    report = wide_remap.sweep(None, tmp_path / "in" / "docs.jsonl", tmp_path / "swept", workers=1)
    swept = list(read_jsonl(tmp_path / "swept" / "docs.jsonl"))
    for doc in (*found, *swept):
        policy.check_doc(doc)
        assert set(doc.meta["annotated_classes"]) == policy.annotated_classes(policy.V2)
    assert [doc.meta["relabel"]["steps"] for doc in swept] == [[1, 2, 3, 4], [1, 2, 4], [1, 2, 3, 4]]
    # The real patterns of package writer: the Basic value and the code after the name of its system are hits; the fake model gives
    # the first candidate the class PASSWORD.
    assert report["per_pattern"] == {"basic_auth": {"hits": 1, "decisions": {"PASSWORD": 1}}, "medical_code": {"hits": 1, "decisions": {"NONE": 1}}}
    new = [(text[span.start:span.end], span.label, kind, source) for span, kind, source in
           zip(swept[2].spans, swept[2].meta["span_types"], swept[2].meta["span_sources"], strict=True) if span not in found[2].spans]
    assert new == [("dXNlcjpwYXNz", "PASSWORD", "basic_auth_encoded", "annotator")]


def test_a_class_change_of_step_3_changes_no_mask_of_the_legacy_policy_and_a_moved_reference_number_is_masked() -> None:
    legacy = set(policy.policies(policy.V2)["legacy"])
    assert not legacy & {name for old, names in wide_remap.CHANGED_CLASSES.items() for name in (old, *names)}
    # Step 4 by design: a number of one patient that v1 left as REFERENCE_NUMBER (not masked) becomes a HEALTH_ID (masked).
    assert wide_remap.REFERENCE_CLASS not in legacy and wide_remap.HEALTH_NUMBER_CLASS in legacy


def test_a_closed_span_of_the_sweep_is_allowed_only_in_an_old_document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    FakeModel(monkeypatch, decisions={1: "PASSWORD"})
    doc = step_2_doc("GET /\nAuthorization: Basic dXNlcjpwYXNz\nBefund: Fieber", [("Fieber", "HEALTH", "")], {"0": "symptom_or_clinical_finding"})
    write_jsonl(tmp_path / "in" / "docs.jsonl", [doc])
    wide_remap.sweep(None, tmp_path / "in" / "docs.jsonl", tmp_path / "swept", workers=1)
    (swept,) = read_jsonl(tmp_path / "swept" / "docs.jsonl")
    policy.check_doc(swept)
    del swept.meta["relabel"]
    with pytest.raises(ValueError, match="closed class PASSWORD comes from the annotator pass"):
        policy.check_doc(swept)


# ---- the real pass with a fake model ----

def test_find_with_the_real_pass_adds_a_span_of_the_model_to_a_pilot_document_and_keeps_every_span(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (v1,) = [doc for doc in read_jsonl(PILOT / "docs.jsonl") if doc.id == BIRTH]
    doc = wide_remap.relabel_doc(v1, kinds_row(v1, {}))  # code types every span of this document: the row of the kind step is empty
    write_jsonl(tmp_path / "v2" / "docs.jsonl", [doc])
    (tmp_path / "sheets.jsonl").write_text(next(line for line in (PILOT / "sheets.jsonl").read_text().splitlines() if json.loads(line)["id"] == BIRTH) + "\n")
    prompts = []

    def ask(client: object, prompt: str, schema: dict, effort: str, max_tokens: int) -> tuple[dict, dict]:
        prompts.append(prompt)
        if "wrong" in schema["properties"]:  # the review: nothing wrong, nothing missed
            return {"wrong": [], "missed": []}, dict(USAGE)
        numbers = [int(number) for number in re.findall(r"⟦\?(\d+)\|", prompt)]
        return {"candidates": [{"number": number, "class": "NONE"} for number in numbers],
                "spans": [{"class": "GENDER", "quote": "girl", "context": "Its a girl!!"}]}, dict(USAGE)

    monkeypatch.setattr(wide_annotate, "ask", ask)
    monkeypatch.setattr(wide_kind_model, "ask", lambda client, prompt, max_tokens: ({"kinds": [{"number": 1, "type": "gender_or_sex"}]}, dict(USAGE)))
    report = wide_remap.find(None, tmp_path / "v2" / "docs.jsonl", tmp_path / "sheets.jsonl", tmp_path / "found", workers=1)
    (new,) = read_jsonl(tmp_path / "found" / "docs.jsonl")
    policy.check_doc(new)
    girl = Span(v1.text.index("girl"), v1.text.index("girl") + 4, "GENDER")
    assert new.spans == sorted([*doc.spans, girl]) and new.text == v1.text and report["failed"] == {}
    at = new.spans.index(girl)
    assert (new.meta["span_types"][at], new.meta["span_sources"][at]) == ("gender_or_sex", "annotator")
    assert [kind for index, kind in enumerate(new.meta["span_types"]) if index != at] == doc.meta["span_types"]
    assert new.meta["relabel"]["steps"] == [1, 2, 3] and report["calls"] == 3 and report["additions"]["per_class"] == {"GENDER": 1}
    # Every span of the document was a given mark of the first step: the name and the weight of the sheet, with their classes.
    assert "⟦PERSON_NAME|Diane MacDonell⟧" in prompts[0] and "⟦PHYSICAL_DESCRIPTION|5.3 kg⟧" in prompts[0] and "girl⟧" not in prompts[0]


def test_the_candidates_of_the_sweep_on_the_real_patterns_do_not_overlap(tmp_path: Path) -> None:
    text = "PNR: XK4T9Q flight AF1234\nAuthorization: Basic dXNlcjpwYXNz\nclient_secret=k3J9xQ2mLp7Z\nPatient/3f2b8c1e-9d4a-4b6f-8e2a-1c5d7f9a0b3e"
    doc = step_2_doc(text, [("AF1234", "REFERENCE_NUMBER", "order_invoice_ticket_number")], {})
    candidates = wide_remap.sweep_candidates(doc)
    assert [candidate.label for candidate, _ in candidates] == [f"?{number}" for number in range(1, len(candidates) + 1)]
    assert all(one.end <= other.start for (one, _), (other, _) in zip(candidates, candidates[1:], strict=False))
    assert {name for _, name in candidates} <= set(closed_patterns.PATTERN_NAMES) and {"basic_auth", "client_secret"} <= {name for _, name in candidates}
    assert not any(candidate.start < doc.spans[0].end and doc.spans[0].start < candidate.end for candidate, _ in candidates)


# ---- the gate script on the hand lists of round 4 ----

@pytest.mark.parametrize(("name", "lines"), [
    ("wide_pilot3", ["verify list (116 documents): before 115/127 = 90.6%, after 115/127 = 90.6%; round 4: 115/127 = 90.6%",
                     "dense list (14 documents): before 153/243 = 63.0%, after 153/243 = 63.0%; round 4: 153/243 = 63.0%"]),
    ("wide_pilot4", ["verify list (108 documents): before 188/195 = 96.4%, after 188/195 = 96.4%; round 4: 188/195 = 96.4%"]),
])
def test_the_gate_script_reads_the_hand_lists_of_round_4_with_the_numbers_of_round_4(tmp_path: Path, name: str, lines: list[str]) -> None:
    """On the documents of step 1 (no pass ran) the recall after is the recall before, and both are the numbers that round 4 measured."""
    wide_remap.apply(ROOT / "data/synth" / name / "docs.jsonl", tmp_path / "v2")
    docs = list(read_jsonl(ROOT / "data/synth" / name / "docs.jsonl"))[:3]
    for run in ("a", "b"):  # two kind runs of 3 documents: the gate of 300 spans fails, the lists are read before
        (tmp_path / f"kinds_{run}.jsonl").write_text("".join(json.dumps(kinds_row(doc, {})) + "\n" for doc in docs))
    result = run_script(GATE, "--set", name, "--docs", str(tmp_path / "v2" / "docs.jsonl"), "--kinds", str(tmp_path / "kinds_a.jsonl"),
                        "--kinds-again", str(tmp_path / "kinds_b.jsonl"))
    assert "ok: every v1 span is there with the same offsets" in result.stdout, result.stdout + result.stderr
    for line in lines:
        assert f"2. health family recall, {line}" in result.stdout
    assert "NOT the number of this script" not in result.stdout and "not placed: none" in result.stdout
    assert result.returncode == 1 and result.stdout.rstrip().endswith("GATE FAILED: the two kind runs typed 0 spans in both: fewer than 300")
