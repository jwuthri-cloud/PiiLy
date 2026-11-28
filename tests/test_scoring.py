import pytest

from piily.policy import check_doc
from piily.scoring import score_doc, score_docs
from piily.types import Doc, Span

TEXT = "Call Ana Diaz at Acme on 555 0101 now."
#       0123456789012345678901234567890123456
PERSON = Span(5, 13, "PERSON")
ORG = Span(17, 21, "ORG")
PHONE = Span(25, 33, "PHONE")


def doc(spans):
    return Doc(id="d", source="unit", lang="en", text=TEXT, spans=spans)


def test_spans_point_at_the_expected_text():
    assert TEXT[5:13] == "Ana Diaz" and TEXT[17:21] == "Acme" and TEXT[25:33] == "555 0101"
    check_doc(doc([PERSON, ORG, PHONE]))


def test_perfect_prediction_has_no_miss_and_no_overmask():
    total = score_doc(doc([PERSON, ORG, PHONE]), [PERSON, PHONE]).total
    assert total.missed_chars == 0 and total.overmasked_chars == 0
    assert total.must_chars == 7 + 7  # only letters and digits are counted
    assert total.gold_spans == total.gold_spans_full == 2
    assert total.pred_spans_hit == 2 and total.pred_spans_false == 0


def test_partial_cover_counts_missed_characters_and_touched_span():
    total = score_doc(doc([PERSON]), [Span(5, 8, "PERSON")]).total  # only "Ana"
    assert total.missed_chars == 4
    assert total.gold_spans_full == 0 and total.gold_spans_touched == 1


def test_masking_an_optional_span_is_neither_hit_nor_overmask():
    total = score_doc(doc([PERSON, ORG]), [PERSON, Span(17, 21, "PERSON")]).total
    assert total.overmasked_chars == 0 and total.pred_spans_false == 0 and total.pred_spans_hit == 1


def test_masking_ordinary_text_is_overmask_and_flags_a_clean_document():
    total = score_doc(doc([]), [Span(0, 4, "PERSON")]).total  # "Call"
    assert total.overmasked_chars == 4 and total.pred_spans_false == 1
    assert total.clean_docs == 1 and total.clean_docs_flagged == 1


def test_predictions_with_optional_labels_are_not_masked():
    total = score_doc(doc([PERSON]), [Span(0, 4, "DATE"), PERSON]).total
    assert total.overmasked_chars == 0 and total.pred_spans_false == 0


def test_score_docs_reports_rates_per_language_and_label():
    result = score_docs([doc([PERSON, PHONE])], {"d": [PERSON]})
    assert result["by_lang"]["en"]["miss_rate"] == pytest.approx(0.5)
    assert result["by_label"]["PHONE"]["miss_rate"] == 1.0
    assert result["by_label"]["PERSON"]["span_recall_full"] == 1.0


def test_check_doc_rejects_bad_spans():
    with pytest.raises(ValueError):
        check_doc(doc([Span(5, 13, "NAME")]))
    with pytest.raises(ValueError):
        check_doc(doc([Span(30, 99, "PHONE")]))
    with pytest.raises(ValueError):
        check_doc(doc([Span(4, 5, "PERSON")]))


def test_punctuation_inside_a_span_is_not_counted():
    text = "Send to 12, Main St."
    address = Span(8, 20, "ADDRESS")
    parts = [Span(8, 10, "ADDRESS"), Span(12, 19, "ADDRESS")]  # comma and final dot left unmasked
    total = score_doc(Doc(id="d", source="unit", lang="en", text=text, spans=[address]), parts).total
    assert total.missed_chars == 0 and total.gold_spans_full == 1


def v1_doc(spans, doc_id="d", lang="en"):
    meta = {"label_space": "v1", "span_types": [""] * len(spans), "annotated_classes": []}
    return Doc(id=doc_id, source="unit", lang=lang, text=TEXT, spans=spans, meta=meta)


NAME = Span(5, 13, "PERSON_NAME")
COMPANY = Span(17, 21, "ORGANIZATION")


def test_a_v1_document_is_scored_over_the_default_policy():
    gold = v1_doc([NAME, COMPANY, PHONE])
    check_doc(gold)
    total = score_doc(gold, [NAME]).total
    assert (total.must_chars, total.missed_chars, total.gold_spans, total.gold_spans_full) == (14, 7, 2, 1)
    assert total.ordinary_chars == 11 and total.overmasked_chars == 0  # Call, at, on, now; "Acme" is neutral, not ordinary text
    assert score_doc(gold, [Span(0, 4, "PERSON_NAME"), Span(17, 21, "PERSON_NAME")]).total.overmasked_chars == 4  # "Call"


def test_a_v1_class_outside_the_default_policy_is_neutral_and_one_inside_it_is_scored():
    routing = v1_doc([Span(25, 33, "BANK_ROUTING_CODE")])  # FINANCIAL in v0, not masked by default
    total = score_doc(routing, []).total
    assert total.must_chars == 0 and total.clean_docs == 1 and total.clean_docs_flagged == 0
    assert score_doc(routing, [Span(25, 33, "FINANCIAL")]).total.overmasked_chars == 0
    parcel = v1_doc([Span(25, 33, "PROPERTY_ID")])  # OTHER in v0, masked by default
    assert score_doc(parcel, []).total.missed_chars == 7
    assert score_doc(parcel, [Span(25, 33, "PROPERTY_ID")]).total.missed_chars == 0


def test_masks_of_a_v1_document_are_default_classes_or_v0_must_mask_labels():
    gold = v1_doc([NAME, PHONE])
    assert score_doc(gold, [Span(5, 13, "PERSON"), Span(25, 33, "PHONE")]).total.missed_chars == 0  # a detector with v0 labels
    for not_a_mask in ("ORGANIZATION", "ORG", "BANK_ROUTING_CODE", "HEALTH"):
        total = score_doc(gold, [Span(5, 13, not_a_mask), Span(0, 4, not_a_mask)]).total
        assert total.missed_chars == 14 and total.overmasked_chars == 0 and total.pred_spans_false == 0


def test_v1_scores_give_the_recall_of_every_class_and_tier():
    health = Span(34, 37, "HEALTH")  # "now" stands for a health term
    gold = v1_doc([NAME, COMPANY, PHONE, health])
    result = score_docs([gold], {"d": [NAME, Span(17, 21, "ORGANIZATION")]})
    assert result["label_space"] == "v1" and "by_label" not in result
    assert result["by_lang"]["all"]["miss_rate"] == pytest.approx(0.5) and result["by_lang"]["en"]["overmask_rate"] == 0.0
    by_class, by_tier = result["by_class"], result["by_tier"]
    assert set(by_class) == {"PERSON_NAME", "ORGANIZATION", "PHONE", "HEALTH"} and set(by_tier) == {"direct", "sensitive", "context"}
    assert by_class["PERSON_NAME"]["miss_rate"] == 0.0 and by_class["PHONE"]["span_recall_full"] == 0.0
    assert by_class["ORGANIZATION"] == {"gold_spans": 1, "must_chars": 4, "miss_rate": 0.0, "span_recall_full": 1.0, "span_recall_touched": 1.0}
    assert by_class["HEALTH"]["miss_rate"] == 1.0
    assert by_tier["direct"] == {"gold_spans": 2, "must_chars": 14, "miss_rate": 0.5, "span_recall_full": 0.5, "span_recall_touched": 0.5}
    assert by_tier["context"]["span_recall_full"] == 1.0 and by_tier["sensitive"]["span_recall_touched"] == 0.0


def v2_doc(spans, doc_id="d", lang="en"):
    meta = {"label_space": "v2", "span_types": ["some_type"] * len(spans), "span_sources": ["sheet"] * len(spans), "annotated_classes": []}
    return Doc(id=doc_id, source="unit", lang=lang, text=TEXT, spans=spans, meta=meta)


BIRTHPLACE = Span(5, 13, "PLACE_OF_BIRTH")  # LOCATION in v0
BOOKING = Span(25, 33, "TRAVEL_BOOKING_REFERENCE")  # OTHER in v0
MOOD = Span(34, 37, "MENTAL_HEALTH")


def test_a_v2_document_is_scored_over_the_default_policy_of_v2():
    gold = v2_doc([BIRTHPLACE, COMPANY, BOOKING, MOOD])
    check_doc(gold)
    total = score_doc(gold, []).total
    assert (total.must_chars, total.missed_chars, total.gold_spans, total.clean_docs) == (14, 14, 2, 0)  # the birth place and the booking reference
    assert total.ordinary_chars == 8  # Call, at, on; the company and the health term are neutral
    total = score_doc(gold, [Span(5, 13, "PLACE_OF_BIRTH"), Span(25, 33, "TRAVEL_BOOKING_REFERENCE"), Span(17, 21, "ORGANIZATION"), Span(0, 4, "MENTAL_HEALTH")]).total
    assert (total.missed_chars, total.overmasked_chars, total.pred_spans_hit, total.pred_spans_false) == (0, 0, 2, 0)  # the two last labels are no masks
    assert score_doc(gold, [Span(5, 13, "LOCATION"), Span(25, 33, "REFERENCE_NUMBER")]).total.missed_chars == 14  # the v1 parents are no masks
    assert score_doc(gold, [Span(5, 13, "ID_NUMBER"), Span(25, 33, "SECRET")]).total.missed_chars == 0  # a detector with v0 labels


def test_company_and_bank_routing_codes_are_masked_by_default_in_v2_only():
    spans = [Span(5, 13, "COMPANY_ID"), Span(25, 33, "BANK_ROUTING_CODE"), Span(17, 21, "ORGANIZATION")]
    v1, v2 = v1_doc(spans), v2_doc(spans)
    assert score_doc(v1, []).total.must_chars == 0 and score_doc(v1, []).total.clean_docs == 1  # v1 is frozen: both classes are neutral
    total = score_doc(v2, [Span(5, 13, "COMPANY_ID")]).total
    assert (total.must_chars, total.missed_chars, total.gold_spans, total.gold_spans_full) == (14, 7, 2, 1)
    predicted = [Span(5, 13, "COMPANY_ID"), Span(25, 33, "BANK_ROUTING_CODE"), Span(0, 4, "COMPANY_ID")]
    assert score_doc(v1, predicted).total.overmasked_chars == 0 and score_doc(v2, predicted).total.overmasked_chars == 4  # "Call"


def test_v2_scores_give_the_recall_of_every_class_and_tier_of_v2():
    gold = v2_doc([BIRTHPLACE, COMPANY, BOOKING, MOOD])
    result = score_docs([gold], {"d": [BIRTHPLACE, Span(34, 37, "MENTAL_HEALTH")]})
    assert result["label_space"] == "v2" and list(result) == ["label_space", "by_lang", "by_class", "by_tier"]
    assert result["by_lang"]["all"]["miss_rate"] == pytest.approx(0.5)
    by_class, by_tier = result["by_class"], result["by_tier"]
    assert set(by_class) == {"PLACE_OF_BIRTH", "ORGANIZATION", "TRAVEL_BOOKING_REFERENCE", "MENTAL_HEALTH"}
    assert by_class["MENTAL_HEALTH"]["span_recall_full"] == 1.0 and by_class["TRAVEL_BOOKING_REFERENCE"]["miss_rate"] == 1.0
    assert by_tier["direct"] == {"gold_spans": 2, "must_chars": 14, "miss_rate": 0.5, "span_recall_full": 0.5, "span_recall_touched": 0.5}  # v1 has both parents in "context"
    assert by_tier["sensitive"]["span_recall_full"] == 1.0 and by_tier["context"]["span_recall_touched"] == 0.0


def test_a_set_that_mixes_the_label_spaces_is_an_error():
    with pytest.raises(ValueError, match=r"mix the label spaces \['v0', 'v1'\]"):
        score_docs([doc([PERSON]), v1_doc([NAME], doc_id="e")], {"d": [], "e": []})
    with pytest.raises(ValueError, match=r"mix the label spaces \['v1', 'v2'\]"):
        score_docs([v1_doc([NAME]), v2_doc([NAME], doc_id="e")], {"d": [], "e": []})


def test_a_v0_result_keeps_its_keys():
    result = score_docs([doc([PERSON, ORG, PHONE])], {"d": [PERSON]})
    assert set(result) == {"by_lang", "by_label"} and set(result["by_label"]) == {"PERSON", "PHONE"}
    assert set(result["by_label"]["PERSON"]) == {"gold_spans", "must_chars", "miss_rate", "span_recall_full", "span_recall_touched"}


def test_a_v0_set_scores_to_the_counts_of_the_code_before_the_label_space_v2():
    """The numbers below were computed with the scoring code of 2026-11-25 (before v2): stored prediction files must keep their scores."""
    docs = [doc([PERSON, ORG, PHONE]), Doc(id="b", source="unit", lang="fr", text=TEXT, spans=[ORG]),
            Doc(id="c", source="unit", lang="fr", text=TEXT, spans=[Span(25, 33, "FINANCIAL"), Span(34, 37, "OTHER")])]
    docs[0].id = "a"
    predictions = {"a": [Span(5, 8, "PERSON"), Span(0, 4, "PERSON"), Span(17, 21, "ORG")], "b": [Span(0, 4, "EMAIL"), Span(17, 21, "PERSON")],
                   "c": [Span(25, 33, "ID_NUMBER"), Span(34, 37, "DATE")]}
    result = score_docs(docs, predictions)
    assert list(result) == ["by_lang", "by_label"]
    counts = ("docs", "must_chars", "missed_chars", "ordinary_chars", "overmasked_chars", "gold_spans", "gold_spans_full", "gold_spans_touched",
              "pred_spans_hit", "pred_spans_false", "clean_docs", "clean_docs_flagged")
    assert {lang: [row[name] for name in counts] for lang, row in result["by_lang"].items()} == {
        "all": [3, 21, 11, 55, 8, 3, 1, 2, 2, 2, 1, 1], "en": [1, 14, 11, 11, 4, 2, 0, 1, 1, 1, 0, 0], "fr": [2, 7, 0, 44, 4, 1, 1, 1, 1, 1, 1, 1]}
    everything = result["by_lang"]["all"]
    assert (everything["miss_rate"], everything["overmask_rate"]) == (pytest.approx(11 / 21), pytest.approx(8 / 55))
    assert everything["miss_rate_ci95"] == pytest.approx([0.0, 0.7857142857142857]) and everything["overmask_rate_ci95"] == pytest.approx([0.0, 0.36363636363636365])
    assert result["by_label"] == {
        "FINANCIAL": {"gold_spans": 1, "must_chars": 7, "miss_rate": 0.0, "span_recall_full": 1.0, "span_recall_touched": 1.0},
        "PERSON": {"gold_spans": 1, "must_chars": 7, "miss_rate": pytest.approx(4 / 7), "span_recall_full": 0.0, "span_recall_touched": 1.0},
        "PHONE": {"gold_spans": 1, "must_chars": 7, "miss_rate": 1.0, "span_recall_full": 0.0, "span_recall_touched": 0.0}}
