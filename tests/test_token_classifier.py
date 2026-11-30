import json

import numpy as np
import pytest
from tokenizers import Tokenizer, models, pre_tokenizers, processors

from piily import policy
from piily.detectors import piily_local
from piily.detectors.onnx_token_classifier import mask_spans, merge_windows, softmax, split_tag, tags_to_spans, whole_words, windows
from piily.detectors.piily_local import LocalTokenClassifier
from piily.scoring import score_doc
from piily.types import Doc, Span


def test_split_tag():
    assert split_tag("O") == ("O", None)
    assert split_tag("B-EMAIL") == ("B", "EMAIL")
    assert split_tag("S-first_name") == ("S", "first_name")
    assert split_tag("EMAIL") == ("I", "EMAIL")


def test_windows_cover_every_token_with_overlap():
    assert windows(10, 512, 128) == [(0, 10)]
    parts = windows(1000, 400, 100)
    assert parts == [(0, 400), (300, 700), (600, 1000)]
    assert windows(1023, 1022, 128) == [(0, 1022), (1, 1023)]  # no short tail window
    for n_tokens in (401, 750, 1000, 5000):
        parts = windows(n_tokens, 400, 100)
        assert all(end - start == 400 for start, end in parts)
        assert all(nxt[0] <= cur[1] - 100 for cur, nxt in zip(parts, parts[1:]))
        assert parts[0][0] == 0 and parts[-1][1] == n_tokens


def test_merge_windows_prefers_the_window_with_more_context():
    # two windows overlap on tokens 4..7; left window says tag 1, right window says tag 2
    left = (0, 8, np.full(8, 1))
    right = (4, 12, np.full(8, 2))
    tags = merge_windows(12, [left, right])
    assert tags.tolist() == [1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2]


def test_merge_windows_also_merges_rows_of_values():
    left = (0, 8, np.full((8, 2), 0.25, dtype=np.float32))
    right = (4, 12, np.full((8, 2), 0.75, dtype=np.float32))
    merged = merge_windows(12, [left, right])
    assert merged.shape == (12, 2) and merged.dtype == np.float32
    assert merged[:, 0].tolist() == [0.25] * 6 + [0.75] * 6


def test_tags_to_spans_groups_tokens_and_trims_white_space():
    text = "Mail ana@x.io or Bo Li"
    offsets = [(0, 4), (4, 8), (8, 13), (13, 16), (16, 19), (19, 22)]
    tags = ["O", "B-EMAIL", "I-EMAIL", "O", "B-NAME", "I-NAME"]
    assert tags_to_spans(text, offsets, tags, "none") == [(5, 13, "EMAIL"), (17, 22, "NAME")]


def test_b_tag_starts_a_new_span_of_the_same_type():
    text = "Ana Bo"
    assert tags_to_spans(text, [(0, 3), (4, 6)], ["B-NAME", "B-NAME"], "none") == [(0, 3, "NAME"), (4, 6, "NAME")]


def test_first_word_aggregation_extends_the_first_token_tag_over_the_word():
    text = "Hi Rodriguez ok"
    offsets = [(0, 2), (3, 6), (6, 12), (13, 15)]  # "Rod" + "riguez" form one word
    tags = ["O", "B-NAME", "O", "O"]
    assert tags_to_spans(text, offsets, tags, "none") == [(3, 6, "NAME")]
    assert tags_to_spans(text, offsets, tags, "first") == [(3, 12, "NAME")]


def test_a_prefix_token_that_shares_its_start_with_the_next_token_is_ignored():
    text = "At 12 rue X"
    offsets = [(0, 2), (3, 4), (3, 5), (6, 9), (10, 11)]  # (3, 4) is the tokenizer's own prefix for "12"
    tags = ["O", "B-ADDR", "O", "O", "O"]
    assert tags_to_spans(text, offsets, tags, "none") == []
    tags = ["O", "O", "B-ADDR", "I-ADDR", "I-ADDR"]
    assert tags_to_spans(text, offsets, tags, "none") == [(3, 11, "ADDR")]


def test_softmax_gives_probabilities_over_the_last_axis():
    logits = np.array([[[0.0, 0.0], [1000.0, 0.0]], [[np.log(3.0), 0.0], [-1000.0, 0.0]]], dtype=np.float32)
    assert np.allclose(softmax(logits), [[[0.5, 0.5], [1.0, 0.0]], [[0.75, 0.25], [0.0, 1.0]]])


def test_mask_spans_masks_a_token_when_the_classes_together_pass_the_threshold():
    text = "Mail ana@x.io or Bo Li"
    offsets = [(0, 4), (4, 8), (8, 13), (13, 16), (16, 19), (19, 22)]
    scores = np.array([[0.1, 0.1], [0.3, 0.3], [0.9, 0.0], [0.25, 0.25], [0.0, 0.6], [0.5, 0.2]])  # columns: EMAIL, NAME
    assert mask_spans(text, offsets, scores, ["EMAIL", "NAME"], 0.5) == [(5, 13, "EMAIL"), (17, 19, "NAME"), (20, 22, "EMAIL")]  # white space is trimmed
    assert mask_spans(text, offsets, scores, ["EMAIL", "NAME"], 0.55) == [(5, 13, "EMAIL"), (17, 19, "NAME"), (20, 22, "EMAIL")]
    assert mask_spans(text, offsets, scores, ["EMAIL", "NAME"], 0.65) == [(8, 13, "EMAIL"), (20, 22, "EMAIL")]
    assert mask_spans(text, offsets, scores, ["EMAIL", "NAME"], 0.9) == []  # the decision is "above the threshold"
    # neighbouring masked tokens with the same label are one span; a tie between two labels goes to the first one
    assert mask_spans(text, offsets, scores, ["EMAIL", "NAME"], 0.15) == [(0, 16, "EMAIL"), (17, 19, "NAME"), (20, 22, "EMAIL")]


def test_mask_spans_ends_a_span_where_the_label_changes_and_counts_classes_with_one_label_together():
    text = "Ana Diaz 10115 Berlin"
    offsets = [(0, 3), (4, 8), (9, 14), (15, 21)]
    scores = np.array([[0.9, 0.0, 0.0], [0.4, 0.3, 0.3], [0.0, 0.9, 0.0], [0.0, 0.0, 0.9]], dtype=np.float32)
    assert mask_spans(text, offsets, scores, ["NAME", "ZIP", "CITY"], 0.5) == [(0, 8, "NAME"), (9, 14, "ZIP"), (15, 21, "CITY")]
    # ZIP and CITY share the label ADDRESS: "Diaz" has 0.6 for ADDRESS against 0.4 for NAME
    assert mask_spans(text, offsets, scores, ["NAME", "ADDRESS", "ADDRESS"], 0.5) == [(0, 3, "NAME"), (4, 21, "ADDRESS")]
    for labels in (["NAME", "ZIP", "CITY"], ["NAME", "ADDRESS", "ADDRESS"], ["ONE", "ONE", "ONE"]):  # a split never unmasks a letter or a digit
        masked = {index for start, end, _ in mask_spans(text, offsets, scores, labels, 0.5) for index in range(start, end)}
        assert {index for index in masked if text[index].isalnum()} == {index for index, ch in enumerate(text) if ch.isalnum()}


def test_mask_spans_ignores_a_prefix_token_that_shares_its_start_with_the_next_token():
    text = "At 12 rue X"
    offsets = [(0, 2), (3, 4), (3, 5), (6, 9), (10, 11)]  # (3, 4) is the tokenizer's own prefix for "12"
    assert mask_spans(text, offsets, np.array([[0.0], [0.9], [0.1], [0.1], [0.1]]), ["ADDRESS"], 0.5) == []
    assert mask_spans(text, offsets, np.array([[0.0], [0.0], [0.9], [0.9], [0.9]]), ["ADDRESS"], 0.5) == [(3, 11, "ADDRESS")]


# ---- the mask decision of a PiiLy model, from logits to spans ----

TAGS = {space: ["O"] + [f"{prefix}-{name}" for name in policy.trained_labels(space) for prefix in "BI"] for space in ("v1", "v2")}
# word -> the probabilities of its tags in a v1 model; the rest of the mass is on "O"
WORDS = {
    "o": {},
    "top_o": {"B-PERSON_NAME": 0.35, "B-USERNAME": 0.25},  # the top tag is "O" (0.4), the masked classes have 0.6
    "top_org": {"B-ORGANIZATION": 0.4, "B-EMAIL": 0.35, "I-USERNAME": 0.25},  # the top tag is a class that is not masked
    "split": {"B-PERSON_NAME": 0.3, "I-PERSON_NAME": 0.16, "B-USERNAME": 0.44},  # two masked classes split the mass: none has 0.5
    "weak": {"B-PERSON_NAME": 0.4},
    "routing": {"B-BANK_ROUTING_CODE": 0.9},  # masked by the legacy policy only
    "parcel": {"B-PROPERTY_ID": 0.9},  # masked by the default policy only
    "health": {"B-HEALTH": 0.9},  # masked by no policy but "all"
    "first": {"B-PERSON_NAME": 0.6, "B-USERNAME": 0.3},
    "second": {"I-PERSON_NAME": 0.2, "I-USERNAME": 0.75},
    "street": {"B-STREET_ADDRESS": 0.9},
    "zip": {"B-POSTAL_CODE": 0.9},
    "bigorg": {"B-ORGANIZATION": 0.9},
    "weakpin": {"B-PIN_OR_CODE": 0.6},
    "lowname": {"B-PERSON_NAME": 0.35, "B-ORGANIZATION": 0.25},  # masked by "all" only (0.6); the top class is one that "default" holds
    "govid": {"B-GOVERNMENT_ID": 0.9},  # a class that only v1 has
}
# the same words in a v2 model, where the classes HEALTH and GOVERNMENT_ID are split, and words for the classes that v2 adds
V2_WORDS = {
    **WORDS,
    "health": {"B-MENTAL_HEALTH": 0.9},
    "govid": {"B-NATIONAL_ID": 0.9},
    "idsplit": {"B-NATIONAL_ID": 0.22, "B-TAX_ID": 0.2, "I-SOCIAL_SECURITY_NUMBER": 0.2},  # three masked classes split the mass: 0.62 together
    "biometric": {"B-BIOMETRIC_ID": 0.9},
    "birthplace": {"B-PLACE_OF_BIRTH": 0.9},
    "company": {"B-COMPANY_ID": 0.9},
    "city": {"B-LOCATION": 0.9},
}
SPACE_WORDS = {"v1": WORDS, "v2": V2_WORDS}
SPECIALS = ["[PAD]", "[UNK]", "[CLS]", "[SEP]"]
VOCAB = {token: index for index, token in enumerate(SPECIALS + list(V2_WORDS))}


class TableSession:
    """A model of one label space whose logits depend on the token only: the logarithm of the probabilities in WORDS or V2_WORDS."""

    def __init__(self, space: str = "v1") -> None:
        self.table = np.full((len(VOCAB), len(TAGS[space])), 1e-12)
        for word, tags in SPACE_WORDS[space].items():
            for tag, probability in tags.items():
                self.table[VOCAB[word], TAGS[space].index(tag)] = probability
        self.table[:, 0] = np.maximum(1.0 - self.table[:, 1:].sum(axis=1), 1e-12)

    def run(self, output_names, feeds):
        return [np.log(self.table[feeds["input_ids"]]).astype(np.float32)]


def model_folder(root, threshold=0.5, space="v1", **changes):
    root.mkdir(parents=True, exist_ok=True)
    tokenizer = Tokenizer(models.WordLevel(VOCAB, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
    tokenizer.post_processor = processors.TemplateProcessing(single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 2), ("[SEP]", 3)])
    tokenizer.save(str(root / "tokenizer.json"))
    config = {"id2label": {str(index): tag for index, tag in enumerate(TAGS[space])}, "piily_label_space": space, "piily_policies": policy.policies(space),
              "piily_max_tokens": 16, "piily_overlap_tokens": 4, "piily_threshold": threshold, **changes}
    (root / "config.json").write_text(json.dumps({key: value for key, value in config.items() if value is not None}))
    return root


def found(folder, policy_name, text, threshold=0.5):
    space = json.loads((folder / "config.json").read_text())["piily_label_space"]
    spans = LocalTokenClassifier(folder, TableSession(space), policy_name, threshold).detect([text])[0]
    return [(text[span.start:span.end], span.label) for span in spans]


TEXT = "o top_o o top_org o split o weak o routing o parcel o health o"


def test_a_token_is_masked_by_the_summed_probability_of_the_policy_not_by_its_top_tag(tmp_path):
    folder = model_folder(tmp_path)
    assert found(folder, "default", TEXT) == [("top_o", "PERSON_NAME"), ("top_org", "EMAIL"), ("split", "PERSON_NAME"), ("parcel", "PROPERTY_ID")]
    assert found(folder, "default", TEXT, threshold=0.7) == [("split", "PERSON_NAME"), ("parcel", "PROPERTY_ID")]
    assert found(folder, "default", TEXT, threshold=0.3) == [("top_o", "PERSON_NAME"), ("top_org", "EMAIL"), ("split", "PERSON_NAME"), ("weak", "PERSON_NAME"),
                                                             ("parcel", "PROPERTY_ID")]


def test_the_legacy_policy_masks_the_must_mask_classes_and_gives_v0_labels(tmp_path):
    folder = model_folder(tmp_path)
    assert found(folder, "legacy", TEXT) == [("top_o", "PERSON"), ("top_org", "EMAIL"), ("split", "PERSON"), ("routing", "FINANCIAL")]


def test_the_policy_all_masks_every_class(tmp_path):
    assert found(model_folder(tmp_path), "all", TEXT) == [
        ("top_o", "PERSON_NAME"), ("top_org", "EMAIL"), ("split", "PERSON_NAME"), ("routing", "BANK_ROUTING_CODE"), ("parcel", "PROPERTY_ID"),
        ("health", "HEALTH")]


def test_the_policy_all_keeps_the_spans_and_the_labels_of_the_default_policy_and_adds_more(tmp_path):
    folder = model_folder(tmp_path)
    text = TEXT + " lowname o first second o street zip bigorg weakpin o top_org bigorg"
    by_default, by_all = found(folder, "default", text), found(folder, "all", text)
    assert ("top_org", "EMAIL") in by_default and ("top_org", "ORGANIZATION") not in by_all  # the top class of top_org is ORGANIZATION (0.4)
    assert [span for span in by_all if span[1] in policy.policies("v1")["default"] and span != ("lowname", "PERSON_NAME")] == by_default
    assert [span for span in by_all if span not in by_default] == [
        ("routing", "BANK_ROUTING_CODE"), ("health", "HEALTH"), ("lowname", "PERSON_NAME"), ("bigorg", "ORGANIZATION"), ("bigorg", "ORGANIZATION")]
    assert LocalTokenClassifier(folder, TableSession(), "default", 0.5).first is None  # only a policy with more classes than "default" has it
    assert LocalTokenClassifier(folder, TableSession(), "legacy", 0.5).first is None


def test_mask_spans_lets_the_classes_marked_first_decide_the_label_of_the_tokens_that_they_mask():
    text = "Acme Ana Bo"
    offsets = [(0, 4), (5, 8), (9, 11)]
    scores = np.array([[0.3, 0.3, 0.4], [0.2, 0.1, 0.5], [0.0, 0.0, 0.9]], dtype=np.float32)  # columns: NAME, USER, ORG
    first = np.array([True, True, False])
    assert mask_spans(text, offsets, scores, ["NAME", "USER", "ORG"], 0.5) == [(0, 11, "ORG")]
    # "Acme": NAME and USER together have 0.6, so the token is theirs; "Ana": they have 0.3, so the top class of all decides
    assert mask_spans(text, offsets, scores, ["NAME", "USER", "ORG"], 0.5, first) == [(0, 4, "NAME"), (5, 11, "ORG")]
    assert mask_spans(text, offsets, scores[:, :2], ["NAME", "USER"], 0.5) == [(0, 4, "NAME")]  # the smaller policy alone


def masked(text, spans):
    for start, end, label in sorted(whole_words(text, spans), reverse=True):
        text = text[:start] + f"[{label}]" + text[end:]
    return text


def test_whole_words_grows_a_span_to_the_edge_of_its_word():
    text = "born in 1955 in Bern"
    assert whole_words(text, [(9, 12, "DATE")]) == [(8, 12, "DATE")]  # "955": the first digit is in the word
    assert whole_words(text, [(8, 10, "DATE")]) == [(8, 12, "DATE")]
    assert whole_words(text, [(8, 12, "DATE"), (16, 20, "CITY")]) == [(8, 12, "DATE"), (16, 20, "CITY")]  # whole words stay
    assert masked("Zoë Müller-Ößten", [(1, 5, "NAME")]) == "[NAME]-Ößten"  # letters of any alphabet; a hyphen ends a word
    assert whole_words("", []) == []


def test_whole_words_does_not_grow_a_span_over_a_long_rest_of_the_word():
    text = "IT52I0306909655100NADLIT75AXXX end"  # a record without spaces: the fields touch
    assert whole_words(text, [(0, 18, "ACCOUNT")]) == [(0, 18, "ACCOUNT")]  # 12 more characters: another field
    assert whole_words(text, [(8, 22, "ACCOUNT")]) == [(0, 30, "ACCOUNT")]  # 8 characters on each side: the limit
    assert whole_words(text, [(9, 22, "ACCOUNT")]) == [(9, 30, "ACCOUNT")]  # 9 on the left: no growth on that side


def test_whole_words_counts_a_number_with_a_point_or_a_comma_as_one_word():
    text = "over the limit ($2.17 of $2.00)."
    assert masked(text, [(15, 19, "AMOUNT"), (24, 29, "AMOUNT")]) == "over the limit [AMOUNT] of [AMOUNT])."  # "($2.1" grows to "($2.17"
    assert masked(text, [(17, 18, "AMOUNT")]) == "over the limit ($[AMOUNT] of $2.00)."
    assert masked("total 1,250.50. Next", [(6, 7, "AMOUNT")]) == "total [AMOUNT]. Next"  # the point of the sentence is not in the number
    assert masked("see 3, 4", [(4, 5, "PAGE")]) == "see [PAGE], 4"


def test_whole_words_joins_the_pieces_of_one_key_or_token():
    text = "KEY=sk-or-v1-0a1b2c3d4e_AbCd5 end"
    pieces = [(4, 6, "KEY"), (7, 9, "KEY"), (24, 29, "KEY")]  # "sk", "or" and "AbCd5": the middle is not tagged
    assert masked(text, pieces) == "KEY=[KEY] end"
    assert masked(text, [(15, 16, "KEY"), (19, 20, "SECRET"), (26, 27, "KEY")]) == "KEY=sk-or-v1-[KEY] end"  # the first span keeps the shared word
    assert masked("Bearer eyJhbGci.eyJzdWIi.dozjgNry", [(7, 15, "KEY"), (25, 33, "KEY")]) == "Bearer [KEY]"  # a point is part of a token
    assert masked("Anna Anna", [(0, 4, "NAME"), (5, 9, "NAME")]) == "[NAME] [NAME]"  # white space keeps two spans apart
    assert masked("anna@x.org,061 555", [(0, 10, "EMAIL"), (11, 18, "PHONE")]) == "[EMAIL],[PHONE]"  # another label is not joined


def test_whole_words_does_not_join_over_a_comma_a_quote_or_an_equals_sign():
    assert masked("a@x.org,active,b@x.org", [(0, 7, "EMAIL"), (15, 22, "EMAIL")]) == "[EMAIL],active,[EMAIL]"
    assert masked('{"to":"a@x.org","state":"ok","cc":"b@x.org"}', [(7, 14, "EMAIL"), (35, 42, "EMAIL")]) == '{"to":"[EMAIL]","state":"ok","cc":"[EMAIL]"}'
    assert masked("?mail=a@x.org&ref=home&cc=b@x.org", [(6, 13, "EMAIL"), (26, 33, "EMAIL")]) == "?mail=[EMAIL]&ref=home&cc=[EMAIL]"


def test_whole_words_gives_a_shared_word_to_the_first_span():
    text = "AB12 Main Street"
    assert whole_words(text, [(0, 2, "ID"), (2, 16, "ADDRESS")]) == [(0, 4, "ID"), (5, 16, "ADDRESS")]
    assert whole_words("AB12", [(0, 2, "ID"), (2, 4, "ZIP")]) == [(0, 4, "ID")]


def test_the_helper_file_of_a_released_model_has_the_same_whole_words():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("piily_onnx", Path(__file__).resolve().parents[1] / "scripts/release/piily_onnx.py")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    text = "KEY=sk-or-v1-0a1b2c3d4e_AbCd5 ($2.17 of $2.00) born 1955, AB12 Main Street"
    cuts = [0, 4, 5, 8, 15, 16, 19, 26, 32, 33, 34, 36, 42, 44, 53, 54, 58, 60, 66, 74]
    for step in (1, 2, 3):
        spans = [(start, end, "A" if index % 3 else "B") for index, (start, end) in enumerate(zip(cuts[::step], cuts[1::step]))]
        for chosen in (spans, spans[::2], spans[1::2]):
            assert helper.whole_words(text, chosen) == whole_words(text, chosen)
            assert whole_words(text, chosen) != chosen


def test_neighbouring_masked_tokens_are_one_span_per_label(tmp_path):
    folder = model_folder(tmp_path)
    assert found(folder, "default", "o first first o") == [("first first", "PERSON_NAME")]
    assert found(folder, "default", "o first second o") == [("first", "PERSON_NAME"), ("second", "USERNAME")]  # the top class changes
    assert found(folder, "default", "o first o second") == [("first", "PERSON_NAME"), ("second", "USERNAME")]
    assert found(folder, "legacy", "first second top_o") == [("first", "PERSON"), ("second", "USERNAME"), ("top_o", "PERSON")]
    assert found(folder, "default", "o street zip o") == [("street", "STREET_ADDRESS"), ("zip", "POSTAL_CODE")]
    assert found(folder, "legacy", "o street zip o") == [("street zip", "ADDRESS")]  # two classes, one v0 label


def test_with_the_policy_all_a_masked_value_next_to_a_value_that_is_not_masked_is_not_a_miss(tmp_path):
    folder = model_folder(tmp_path)
    text = "o bigorg weakpin o"
    assert found(folder, "all", text) == [("bigorg", "ORGANIZATION"), ("weakpin", "PIN_OR_CODE")]
    gold = Doc(id="d", source="unit", lang="en", text=text, spans=[Span(2, 8, "ORGANIZATION"), Span(9, 16, "PIN_OR_CODE")],
               meta={"label_space": "v1", "span_types": ["", ""], "annotated_classes": sorted(policy.annotated_classes("v1"))})
    for policy_name in ("default", "all"):
        spans = LocalTokenClassifier(folder, TableSession(), policy_name, 0.5).detect([text])[0]
        total = score_doc(gold, spans).total
        assert (total.must_chars, total.missed_chars, total.overmasked_chars) == (7, 0, 0), policy_name


def test_the_decision_is_the_same_when_the_text_is_cut_into_windows(tmp_path):
    folder = model_folder(tmp_path)
    words = ["o", "split", "o", "o", "top_o", "weak", "o", "routing", "first", "second", "o"] * 5  # 55 tokens, windows of 14
    text = " ".join(words)
    tagger = LocalTokenClassifier(folder, TableSession(), "default", 0.5, batch_size=2)
    assert len(windows(len(words), tagger.window_size, 4)) > 4
    spans, no_spans = tagger.detect([text, ""])
    assert [(text[span.start:span.end], span.label) for span in spans] == [
        ("split", "PERSON_NAME"), ("top_o", "PERSON_NAME"), ("first", "PERSON_NAME"), ("second", "USERNAME")] * 5
    assert no_spans == []


def test_a_model_without_threshold_is_an_error(tmp_path, monkeypatch):
    folder = model_folder(tmp_path, threshold=None)
    monkeypatch.setenv("PIILY_MODEL_DIR", str(folder))
    with pytest.raises(ValueError, match="no piily_threshold"):
        piily_local.load()
    tagger = LocalTokenClassifier(folder, TableSession(), "default", threshold=None)  # piily.train: scores first, the threshold later
    with pytest.raises(RuntimeError, match="no threshold"):
        tagger.detect(["o top_o"])
    (offsets, scores), = tagger.token_scores(["o top_o"])
    assert tagger.spans("o top_o", offsets, scores, 0.5) == [Span(2, 7, "PERSON_NAME")]


def test_an_unknown_policy_and_a_folder_of_an_older_version_are_errors(tmp_path):
    with pytest.raises(ValueError, match="unknown mask policy 'strict'"):
        LocalTokenClassifier(model_folder(tmp_path), TableSession(), "strict", 0.5)
    with pytest.raises(ValueError, match="piily_policies"):
        LocalTokenClassifier(model_folder(tmp_path, piily_policies=None), TableSession(), "default", 0.5)
    with pytest.raises(ValueError, match="without a tag in the model"):
        LocalTokenClassifier(model_folder(tmp_path, piily_policies={"default": ["PERSON_NAME", "SHOE_SIZE"]}), TableSession(), "default", 0.5)


# ---- the label spaces of a model folder ----

V2_TEXT = "o top_o o idsplit o routing o parcel o health o biometric o birthplace o company o city o"


def test_the_legacy_policy_of_a_v2_model_gives_v0_labels_and_counts_the_split_classes_together(tmp_path):
    folder = model_folder(tmp_path, space="v2")
    tagger = LocalTokenClassifier(folder, TableSession("v2"), "legacy", 0.5)
    assert tagger.label_space == "v2" and set(tagger.labels) == policy.MUST_MASK and len(tagger.labels) == 30
    # NATIONAL_ID, TAX_ID and SOCIAL_SECURITY_NUMBER have about 0.2 each: no class passes 0.5, the three together do, as GOVERNMENT_ID did in v1
    assert found(folder, "legacy", "o idsplit o") == [("idsplit", "ID_NUMBER")]
    assert found(folder, "legacy", "o idsplit govid biometric o") == [("idsplit govid biometric", "ID_NUMBER")]  # one span: one v0 label
    assert found(folder, "legacy", V2_TEXT) == [("top_o", "PERSON"), ("idsplit", "ID_NUMBER"), ("routing", "FINANCIAL"), ("biometric", "ID_NUMBER")]
    assert found(folder, "default", "o idsplit o") == [("idsplit", "NATIONAL_ID")]  # the top class of the three
    assert found(folder, "legacy", "o idsplit o", threshold=0.7) == []


def test_a_v1_model_folder_that_names_government_id_still_gives_id_number(tmp_path):
    folder = model_folder(tmp_path)  # the config of a stored v1 model: 113 tags, GOVERNMENT_ID and HEALTH in its policies
    config = json.loads((folder / "config.json").read_text())
    assert "GOVERNMENT_ID" in config["piily_policies"]["legacy"] and "B-HEALTH" in config["id2label"].values() and len(config["id2label"]) == 113
    assert found(folder, "legacy", "o govid o top_o o health") == [("govid", "ID_NUMBER"), ("top_o", "PERSON")]
    assert found(folder, "default", "o govid o") == [("govid", "GOVERNMENT_ID")]
    assert set(LocalTokenClassifier(folder, TableSession(), "legacy", 0.5).labels) == policy.MUST_MASK


def test_the_default_policy_of_a_v2_model_masks_company_ids_and_bank_routing_codes(tmp_path):
    assert found(model_folder(tmp_path / "v2", space="v2"), "default", V2_TEXT) == [
        ("top_o", "PERSON_NAME"), ("idsplit", "NATIONAL_ID"), ("routing", "BANK_ROUTING_CODE"), ("parcel", "PROPERTY_ID"), ("biometric", "BIOMETRIC_ID"),
        ("birthplace", "PLACE_OF_BIRTH"), ("company", "COMPANY_ID")]
    assert found(model_folder(tmp_path / "v1"), "default", "o routing o parcel o") == [("parcel", "PROPERTY_ID")]  # v1 is frozen


def test_a_preset_of_a_v2_model_masks_only_its_classes(tmp_path):
    folder = model_folder(tmp_path, space="v2")
    assert found(folder, "gdpr_art9", V2_TEXT) == [("health", "MENTAL_HEALTH"), ("biometric", "BIOMETRIC_ID")]
    assert found(folder, "secrets", V2_TEXT + " weakpin") == [("weakpin", "PIN_OR_CODE")]
    for name, members in policy.PRESETS.items():
        tagger = LocalTokenClassifier(folder, TableSession("v2"), name, 0.5)
        assert tagger.labels == members and all(span.label in members for span in tagger.detect([V2_TEXT + " weakpin lowname bigorg"])[0]), name
    # a preset that holds the default policy and more keeps the decisions of the default policy, like "all"
    wide = LocalTokenClassifier(folder, TableSession("v2"), "hipaa_safe_harbor", 0.5)
    assert wide.first is not None and LocalTokenClassifier(folder, TableSession("v2"), "gdpr_art9", 0.5).first is None
    by_default, by_preset = found(folder, "default", V2_TEXT), found(folder, "hipaa_safe_harbor", V2_TEXT)
    assert [span for span in by_preset if span not in by_default] == [("city", "LOCATION")] and [span for span in by_preset if span in by_default] == by_default
    with pytest.raises(ValueError, match="unknown mask policy 'gdpr_art9'"):
        LocalTokenClassifier(model_folder(tmp_path / "v1"), TableSession(), "gdpr_art9", 0.5)  # a v1 model has no presets


def test_a_model_folder_of_an_unknown_label_space_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="unknown label space 'v9'"):
        LocalTokenClassifier(model_folder(tmp_path, piily_label_space="v9"), TableSession(), "legacy", 0.5)
    with pytest.raises(ValueError, match="unknown label space 'v9'"):
        piily_local.read_config(tmp_path)
