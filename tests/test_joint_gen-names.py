"""Joint tests of package gen-names (build round 5, wave 1): the documents of the generator against the format check of
label space v2 in piily.policy (package plumbing). No network and no model call. The lead runs them at gate G1."""

import random

import pytest
from test_wide_post import LANGUAGES, POST_IDS, a_doc, transformed
from test_wide_write import NAME, NUMBER, ORDER, WRITTEN, FakeModels, annotated, sheet

from piily import policy
from piily.synth import taxonomy, wide_annotate, wide_types, wide_write
from piily.types import Doc, Span


def test_the_generator_and_the_policy_name_the_same_space_and_sources():
    assert wide_types.LABEL_SPACE == policy.V2 and wide_types.SPAN_SOURCES == policy.SPAN_SOURCES
    assert set(wide_annotate.ANNOTATED) == set(policy.annotated_classes(policy.V2)) and len(wide_annotate.ANNOTATED) == 27
    assert set(wide_write.CLOSED_CLASSES) == set(policy.classes(policy.V2)) - set(policy.annotated_classes(policy.V2))


def test_the_default_policy_is_what_the_sheet_builder_counts_as_masked():
    """The sheet builder steers the share of the sheets with a masked value by taxonomy.masked_by_default. Owner decision of
    2026-11-26: every direct class and COMPANY_ID (38 classes)."""
    default = policy.policies(policy.V2)["default"]
    assert sorted(default) == sorted(name for name in taxonomy.CLASS if taxonomy.masked_by_default(name)) and len(default) == 38
    assert {"COMPANY_ID", "BANK_ROUTING_CODE", "PLACE_OF_BIRTH", "TRAVEL_BOOKING_REFERENCE"} <= set(default) and "ORGANIZATION" not in default


@pytest.mark.parametrize("variation_id", POST_IDS)
def test_a_document_passes_the_v2_check_after_a_post_transform(variation_id):
    """The check_doc call that tests/test_wide_post.py made in label space v1: a transformed document still has the format of its
    space, with one entity type and one source for each span (a value on two lines gives two spans)."""
    rng = random.Random(f"joint gen-names {variation_id}")
    more_spans = 0
    for number in range(60):
        doc = a_doc(rng, LANGUAGES[number % len(LANGUAGES)], number)
        policy.check_doc(doc)
        _, new = transformed(doc, [variation_id], random.Random(number))
        policy.check_doc(new)
        assert policy.label_space(new) == policy.V2 and len(new.meta["span_sources"]) == len(new.spans)
        more_spans += len(new.spans) > len(doc.spans)
    assert more_spans >= 10 or variation_id != "split_over_lines"  # this transform breaks values over two lines


def generated(monkeypatch, written: str, found: dict[str, str]) -> dict:
    monkeypatch.setattr(wide_write, "call", FakeModels(written).call)
    monkeypatch.setattr(wide_write.wide_annotate, "annotate", lambda client, made, text, spans: annotated(text, found))
    return wide_write.generate(None, sheet([NAME, NUMBER, ORDER]), "wide_test", seed=3)


def test_a_generated_document_passes_the_v2_check(monkeypatch):
    written = WRITTEN + " She is a nurse and has asthma. See https://www.nhs.example/asthma for advice."
    row = generated(monkeypatch, written, {"Leeds": "city", "nurse": "occupation_or_job_title", "asthma": "diagnosis_or_condition"})
    assert row["status"] == "accepted"
    doc = Doc("s1", "wide_test", "en", row["text"], [Span(**span) for span in row["spans"]], row["meta"])
    policy.check_doc(doc)
    assert policy.label_space(doc) == policy.V2 and set(doc.meta["span_sources"]) == set(policy.SPAN_SOURCES)
    legacy = policy.legacy_doc(doc, policy.V2)  # the same document in label space v0: the name and the customer number are masked there
    assert [(written[span.start:span.end], span.label) for span in legacy.spans][:2] == [("Ginevra Bellandi", "PERSON"), ("14999622", "ID_NUMBER")]


def test_both_checks_refuse_a_span_of_the_annotator_with_a_closed_class(monkeypatch):
    """Decision D33: generate rejects the document (the writer invented a value of a closed class), and the format check of the
    policy refuses a new document with such a span."""
    row = generated(monkeypatch, WRITTEN + " Asthma (J45.9) since 2019.", {"Leeds": "city", "J45.9": "diagnosis_code"})
    assert (row["status"], row["reason"]) == ("rejected", "unlisted value of a closed class: MEDICAL_CODE")
    text = "Asthma (J45.9) since 2019."
    meta = {"label_space": "v2", "span_types": ["diagnosis_code"], "span_sources": ["annotator"], "annotated_classes": list(wide_annotate.ANNOTATED)}
    doc = Doc("d", "wide_test", "en", text, [Span(8, 13, "MEDICAL_CODE")], meta)
    wide_write.check_doc(doc)  # the spans are sound; the rule is the one of generate and of the policy
    with pytest.raises(ValueError, match="closed class"):
        policy.check_doc(doc)
    policy.check_doc(Doc("d", "wide_test", "en", text, doc.spans, {**meta, "span_sources": ["sheet"]}))
