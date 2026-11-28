import contextlib
import io
import json
import random
import shutil
import string
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from safetensors.torch import load_file
from tokenizers import Tokenizer, models, pre_tokenizers, processors
from transformers import BertConfig, BertModel, PreTrainedTokenizerFast

from piily import export_onnx, policy, train
from piily.detectors import piily_local
from piily.detectors.onnx_token_classifier import mask_spans, softmax, windows
from piily.export_onnx import export
from piily.policy import MUST_MASK
from piily.train import IGNORE, TAG_IDS, TAGS, THRESHOLDS, best_epoch, cut_windows, epoch_batches, load_docs, split_docs, token_labels, training_spans
from piily.types import Doc, Span, write_jsonl

V0, V1, V2 = "v0", "v1", "v2"
SPECIALS = ["[PAD]", "[UNK]", "[CLS]", "[SEP]"]
CLS, SEP = 2, 3


def char_tokenizer() -> Tokenizer:
    """WordPiece that knows single characters only, so every word is cut into one token per character."""
    characters = string.ascii_letters + string.digits + "@.,"
    vocab = SPECIALS + list(characters) + [f"##{ch}" for ch in characters]
    tokenizer = Tokenizer(models.WordPiece({token: index for index, token in enumerate(vocab)}, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
    tokenizer.post_processor = processors.TemplateProcessing(single="[CLS] $A [SEP]", special_tokens=[("[CLS]", CLS), ("[SEP]", SEP)])
    return tokenizer


def encode(text: str):
    return char_tokenizer().encode(text, add_special_tokens=False)


def tags(text: str, spans: list[Span], space: str = V0) -> list[str]:
    return [TAGS[space][label] for label in token_labels(encode(text).offsets, spans, space)]


def test_tags_are_bio_over_the_must_mask_labels_or_over_the_classes_of_the_label_space():
    assert len(TAGS[V0]) == 21 and TAGS[V0][0] == "O"
    assert TAG_IDS[V0]["I-PERSON"] == TAG_IDS[V0]["B-PERSON"] + 1
    for space, n_tags in ((V1, 113), (V2, 141)):
        assert len(TAGS[space]) == n_tags and TAGS[space][0] == "O"
        assert {tag[2:] for tag in TAGS[space][1:]} == set(policy.classes(space))
        assert TAG_IDS[space]["I-PERSON_NAME"] == TAG_IDS[space]["B-PERSON_NAME"] + 1
    assert "B-GOVERNMENT_ID" in TAGS[V1] and "B-GOVERNMENT_ID" not in TAGS[V2] and "I-SOCIAL_SECURITY_NUMBER" in TAGS[V2]


def test_a_span_over_several_sub_word_tokens_gets_one_b_then_i():
    text = "Hi Ana Diaz ok"  # tokens: H i | A n a | D i a z | o k
    assert tags(text, [Span(3, 11, "PERSON")]) == ["O", "O", "B-PERSON"] + ["I-PERSON"] * 6 + ["O", "O"]


def test_a_token_partly_inside_a_span_takes_its_tag():
    offsets = [(0, 2), (2, 7), (7, 9)]  # the middle token covers characters 2..6, the span only 3..5
    assert [TAGS[V0][label] for label in token_labels(offsets, [Span(3, 6, "EMAIL")], V0)] == ["O", "B-EMAIL", "O"]


def test_optional_labels_become_o():
    text = "Acme in Paris"
    assert tags(text, [Span(0, 4, "ORG"), Span(8, 13, "LOCATION")]) == ["O"] * 11


def test_of_two_overlapping_spans_the_longer_one_stays():
    text = "Hi Ana Diaz ok"
    nested = [Span(7, 11, "PERSON"), Span(3, 11, "PERSON")]
    assert training_spans(nested, V0) == [Span(3, 11, "PERSON")]
    assert tags(text, nested) == tags(text, [Span(3, 11, "PERSON")])
    assert training_spans([Span(0, 4, "USERNAME"), Span(2, 9, "EMAIL"), Span(9, 12, "PERSON")], V0) == [Span(2, 9, "EMAIL"), Span(9, 12, "PERSON")]


def test_an_optional_span_does_not_remove_the_must_mask_span_inside_it():
    assert training_spans([Span(0, 20, "ORG"), Span(4, 12, "PERSON")], V0) == [Span(4, 12, "PERSON")]


def test_a_v1_document_trains_every_class():
    text = "Acme in Paris for Ana Diaz"
    spans = [Span(0, 4, "ORGANIZATION"), Span(8, 13, "LOCATION"), Span(18, 26, "PERSON_NAME")]
    organization, location, name = ["B-ORGANIZATION"] + ["I-ORGANIZATION"] * 3, ["B-LOCATION"] + ["I-LOCATION"] * 4, ["B-PERSON_NAME"] + ["I-PERSON_NAME"] * 6
    assert tags(text, spans, V1) == organization + ["O", "O"] + location + ["O"] * 3 + name


def test_a_split_span_of_a_v1_document_gives_one_b_tag_per_piece():
    text = "ssh anakeller.lab now"  # tokens: s s h | a n a k e l l e r | . | l a b | n o w; the host name holds a login
    split = [Span(4, 13, "USERNAME"), Span(13, 17, "HOSTNAME")]
    assert tags(text, split, V1) == ["O"] * 3 + ["B-USERNAME"] + ["I-USERNAME"] * 8 + ["B-HOSTNAME"] + ["I-HOSTNAME"] * 3 + ["O"] * 3


def test_a_token_that_two_v1_spans_share_goes_to_the_class_of_a_mask_policy():
    offsets = [(0, 3), (4, 16), (17, 20)]  # one token holds the login (4..9) and the rest of the host name (9..16)
    for space in (V1, V2):
        assert "USERNAME" in policy.policies(space)["legacy"] and "HOSTNAME" not in policy.policies(space)["legacy"] + policy.policies(space)["default"]
    for spans in ([Span(4, 9, "USERNAME"), Span(9, 16, "HOSTNAME")], [Span(4, 9, "HOSTNAME"), Span(9, 16, "USERNAME")]):
        assert [TAGS[V1][label] for label in token_labels(offsets, spans, V1)] == ["O", "B-USERNAME", "O"]
    two_tokens = [(0, 3), (4, 12), (12, 16)]  # the host name keeps the token that it does not share
    assert [TAGS[V1][label] for label in token_labels(two_tokens, [Span(4, 9, "USERNAME"), Span(9, 16, "HOSTNAME")], V1)] == ["O", "B-USERNAME", "B-HOSTNAME"]


def test_of_two_overlapping_v1_spans_the_class_of_a_mask_policy_stays():
    nested = [Span(0, 22, "ORGANIZATION"), Span(11, 21, "PERSON_NAME")]  # "Praxis Dr. Anna Keller": the name is shorter but it is masked
    assert training_spans(nested, V1) == [Span(11, 21, "PERSON_NAME")]
    assert training_spans([Span(0, 22, "ORGANIZATION"), Span(11, 21, "LOCATION")], V1) == [Span(0, 22, "ORGANIZATION")]


def test_a_v2_document_trains_the_classes_of_v2_and_a_default_class_wins_an_overlap():
    text = "Acme in Paris for Ana Diaz"
    spans = [Span(0, 4, "COMPANY_ID"), Span(8, 13, "PLACE_OF_BIRTH"), Span(18, 26, "MENTAL_HEALTH")]
    company, place, mood = ["B-COMPANY_ID"] + ["I-COMPANY_ID"] * 3, ["B-PLACE_OF_BIRTH"] + ["I-PLACE_OF_BIRTH"] * 4, ["B-MENTAL_HEALTH"] + ["I-MENTAL_HEALTH"] * 6
    assert tags(text, spans, V2) == company + ["O", "O"] + place + ["O"] * 3 + mood
    # the company id is masked by default in v2 (not in v1), so it wins over a longer span that no policy masks
    nested = [Span(0, 22, "ORGANIZATION"), Span(11, 21, "COMPANY_ID")]
    assert training_spans(nested, V2) == [Span(11, 21, "COMPANY_ID")] and training_spans(nested, V1) == [Span(0, 22, "ORGANIZATION")]


V1_WINDOWS = [  # computed with piily.train of 2026-11-25 (before the label space v2): ids and tags of each window
    ([2, 30, 71, 81, 73, 12, 82, 45, 69, 86, 77, 87, 9, 83, 86, 3],
     ["-", "B-ORGANIZATION", "I-ORGANIZATION", "I-ORGANIZATION", "I-ORGANIZATION", "O", "O", "B-LOCATION", "I-LOCATION", "I-LOCATION", "I-LOCATION", "I-LOCATION",
      "O", "O", "O", "-"]),
    ([2, 87, 9, 83, 86, 30, 82, 69, 33, 77, 69, 94, 4, 88, 4, 3],
     ["-", "I-LOCATION", "O", "O", "O", "B-PERSON_NAME", "I-PERSON_NAME", "I-PERSON_NAME", "I-PERSON_NAME", "I-PERSON_NAME", "I-PERSON_NAME", "I-PERSON_NAME",
      "O", "O", "B-EMAIL", "-"]),
    ([2, 33, 77, 69, 94, 4, 88, 4, 82, 69, 66, 27, 67, 12, 83, 3],
     ["-", "I-PERSON_NAME", "I-PERSON_NAME", "I-PERSON_NAME", "I-PERSON_NAME", "O", "O", "B-EMAIL", "I-EMAIL", "I-EMAIL", "I-EMAIL", "I-EMAIL", "I-EMAIL",
      "I-EMAIL", "I-EMAIL", "-"]),
]


def test_a_v1_document_gives_the_windows_of_the_trainer_before_v2():
    text = "Acme in Paris for Ana Diaz at ana@x.io"
    spans = [Span(0, 4, "ORGANIZATION"), Span(8, 13, "LOCATION"), Span(18, 26, "PERSON_NAME"), Span(30, 38, "EMAIL")]
    doc = Doc(id="w", source="t", lang="en", text=text, spans=spans,
              meta={"label_space": "v1", "span_types": ["", "", "person_full_name", "email_address"], "annotated_classes": []})
    tagger = SimpleNamespace(tokenizer=char_tokenizer(), window_size=14, spec=SimpleNamespace(overlap_tokens=4), prefix=[CLS], suffix=[SEP])
    data, n_tokens = train.build_windows([doc], tagger, V1)
    assert n_tokens == 31
    assert [(ids, ["-" if label == IGNORE else TAGS[V1][label] for label in labels]) for ids, labels in data] == V1_WINDOWS
    assert [TAGS[V1].index(tag) for tag in ("O", "B-EMAIL", "I-EMAIL", "B-PERSON_NAME", "B-LOCATION", "B-ORGANIZATION")] == [0, 35, 36, 77, 57, 67]  # the tag ids too


def test_windows_are_the_inference_ranges_with_special_tokens_ignored():
    ids = list(range(100, 120))
    labels = [TAG_IDS[V0]["O"]] * 20
    cut = cut_windows(ids, labels, size=8, overlap=2, prefix=[CLS], suffix=[SEP])
    ranges = windows(20, 8, 2)
    assert len(ranges) > 1 and len(cut) == len(ranges)
    for (start, end), (window_ids, window_labels) in zip(ranges, cut):
        assert window_ids == [CLS] + ids[start:end] + [SEP]
        assert window_labels == [IGNORE] + labels[start:end] + [IGNORE]
    assert cut_windows(ids[:5], labels[:5], size=8, overlap=2, prefix=[CLS], suffix=[SEP]) == [([CLS] + ids[:5] + [SEP], [IGNORE] + labels[:5] + [IGNORE])]


def test_a_span_cut_by_a_window_edge_continues_with_i_in_the_next_window():
    text = "Hi Ana Diaz ok"  # 11 tokens; the name is tokens 2..8
    encoding = encode(text)
    labels = token_labels(encoding.offsets, [Span(3, 11, "PERSON")], V0)
    first, second = cut_windows(encoding.ids, labels, size=6, overlap=2, prefix=[CLS], suffix=[SEP])[:2]
    assert [TAGS[V0][label] for label in first[1][1:-1]] == ["O", "O", "B-PERSON", "I-PERSON", "I-PERSON", "I-PERSON"]
    assert [TAGS[V0][label] for label in second[1][1:-1]] == ["I-PERSON"] * 5 + ["O"]  # tokens 4..9: starts inside the name


def v1_doc(doc_id: str, annotated=None) -> Doc:
    meta = {"label_space": "v1", "span_types": ["person_full_name"], "annotated_classes": sorted(policy.annotated_classes(V1)) if annotated is None else annotated}
    return Doc(id=doc_id, source="t", lang="en", text="Hi Ana Diaz ok", spans=[Span(3, 11, "PERSON_NAME")], meta=meta)


def v2_doc(doc_id: str, annotated=None) -> Doc:
    meta = {"label_space": "v2", "span_types": ["person_full_name"], "span_sources": ["sheet"],
            "annotated_classes": sorted(policy.annotated_classes(V2)) if annotated is None else annotated}
    return Doc(id=doc_id, source="t", lang="en", text="Hi Ana Diaz ok", spans=[Span(3, 11, "PERSON_NAME")], meta=meta)


def test_the_data_chooses_the_label_space_and_a_mix_is_an_error(tmp_path):
    v0 = Doc(id="a", source="t", lang="en", text="Hi Ana Diaz ok", spans=[Span(3, 11, "PERSON")])
    write_jsonl(tmp_path / "v0.jsonl", [v0])
    write_jsonl(tmp_path / "v1.jsonl", [v1_doc("b"), v1_doc("c")])
    write_jsonl(tmp_path / "v2.jsonl", [v2_doc("d"), v2_doc("e")])
    assert load_docs([tmp_path / "v0.jsonl"])[1] == V0
    docs, space = load_docs([tmp_path / "v1.jsonl"])
    assert space == V1 and len(docs) == 2
    docs, space = load_docs([tmp_path / "v2.jsonl"])
    assert space == V2 and len(docs) == 2
    with pytest.raises(ValueError, match=r"one label space, found \['v0', 'v1'\]"):
        load_docs([tmp_path / "v0.jsonl", tmp_path / "v1.jsonl"])
    with pytest.raises(ValueError, match=r"one label space, found \['v1', 'v2'\]"):
        load_docs([tmp_path / "v1.jsonl", tmp_path / "v2.jsonl"])


def test_a_document_with_a_class_that_is_not_annotated_is_an_error(tmp_path):
    write_jsonl(tmp_path / "partial.jsonl", [v1_doc("a"), v1_doc("b", annotated=sorted(policy.annotated_classes(V1) - {"HEALTH"}))])
    with pytest.raises(ValueError, match=r"t/b: the classes \['HEALTH'\] are not annotated: a v1 model"):
        load_docs([tmp_path / "partial.jsonl"])
    write_jsonl(tmp_path / "partial2.jsonl", [v2_doc("a"), v2_doc("b", annotated=sorted(policy.annotated_classes(V2) - {"MENTAL_HEALTH", "TIMESTAMP"}))])
    with pytest.raises(ValueError, match=r"t/b: the classes \['MENTAL_HEALTH', 'TIMESTAMP'\] are not annotated: a v2 model"):
        load_docs([tmp_path / "partial2.jsonl"])
    write_jsonl(tmp_path / "old_list.jsonl", [v2_doc("a", annotated=sorted(policy.annotated_classes(V1) - {"HEALTH"}))])  # the 17 classes that v1 and v2 share
    with pytest.raises(ValueError, match="t/a: the classes .*'SUBSTANCE_USE'.* are not annotated"):
        load_docs([tmp_path / "old_list.jsonl"])


def test_span_counts_list_every_trained_label_and_the_relabel_steps():
    v0 = Doc(id="a", source="t", lang="en", text="Hi Ana Diaz ok", spans=[Span(3, 11, "PERSON"), Span(0, 2, "ORG")])
    counts = train.span_counts([v0, v0], V0)
    assert counts["spans_per_class"] == {**dict.fromkeys(sorted(MUST_MASK), 0), "PERSON": 2} and counts["relabel_steps"] == {"none": 2}  # ORG does not train
    old = v2_doc("b")
    old.meta["relabel"] = {"from": "v1", "steps": [1, 2], "residual": 0}
    first = v2_doc("c")
    first.meta["relabel"] = {"from": "v1", "steps": [1], "residual": 0}
    first.spans.append(Span(5, 9, "ORGANIZATION"))  # overlaps the name: it does not train
    counts = train.span_counts([v2_doc("a"), old, old, first], V2)
    assert list(counts["spans_per_class"]) == policy.trained_labels(V2) and len(counts["spans_per_class"]) == 70
    assert counts["spans_per_class"]["PERSON_NAME"] == 4 and sum(counts["spans_per_class"].values()) == 4
    assert counts["relabel_steps"] == {"1": 1, "1,2": 2, "none": 1}


def docs(n: int) -> list[Doc]:
    return [Doc(id=f"d{i}", source="t", lang="en", text="x", spans=[]) for i in range(n)]


def test_validation_split_is_stable():
    all_docs = docs(50)
    train_docs, val_docs = split_docs(all_docs, 0.2, seed=1)
    assert len(val_docs) == 10 and len(train_docs) == 40
    assert {doc.id for doc in train_docs} | {doc.id for doc in val_docs} == {doc.id for doc in all_docs}

    shuffled = list(all_docs)
    random.Random(0).shuffle(shuffled)
    again_train, again_val = split_docs(shuffled, 0.2, seed=1)
    assert [doc.id for doc in again_val] == [doc.id for doc in val_docs]
    assert [doc.id for doc in again_train] == [doc.id for doc in train_docs]

    other_seed = split_docs(all_docs, 0.2, seed=2)[1]
    assert {doc.id for doc in other_seed} != {doc.id for doc in val_docs}


def test_epoch_batches_use_every_window_once_and_depend_only_on_seed_and_epoch():
    lengths = [random.Random(3).randint(5, 60) for _ in range(203)]
    batches = epoch_batches(lengths, batch_size=4, seed=7, epoch=0)
    assert sorted(i for batch in batches for i in batch) == list(range(203))
    assert len(batches) == 51 and max(len(batch) for batch in batches) == 4
    assert batches == epoch_batches(lengths, batch_size=4, seed=7, epoch=0)
    assert batches != epoch_batches(lengths, batch_size=4, seed=7, epoch=1)


def test_epoch_batches_group_windows_of_similar_length():
    rng = random.Random(5)
    lengths = [rng.randint(5, 500) for _ in range(400)]
    batches = epoch_batches(lengths, batch_size=8, seed=0, epoch=0)
    padded = sum(max(lengths[i] for i in batch) * len(batch) for batch in batches)
    unsorted = sum(max(lengths[i:i + 8]) * len(lengths[i:i + 8]) for i in range(0, 400, 8))
    assert padded < 0.75 * unsorted


def test_best_epoch_has_the_lowest_miss_rate_plus_ten_times_the_over_mask_rate():
    history = [
        {"epoch": 1, "threshold": 0.5, "miss_rate": 1.00, "overmask_rate": 0.0000},  # masks nothing: score 1.00
        {"epoch": 2, "threshold": 0.3, "miss_rate": 0.10, "overmask_rate": 0.0020},  # score 0.12
        {"epoch": 3, "threshold": 0.5, "miss_rate": 0.05, "overmask_rate": 0.0200},  # lower miss rate, but masks too much: score 0.25
    ]
    assert best_epoch(history) == history[1]
    assert best_epoch(history + [{"epoch": 4, "threshold": 0.2, "miss_rate": 0.10, "overmask_rate": 0.0020}]) == history[1]  # tie: the earlier epoch


class FixedScores:
    """A tagger whose token scores are given: one token per word, one class."""

    def __init__(self, probabilities: list[float]) -> None:
        self.probabilities = probabilities

    def token_scores(self, texts):
        return [([(0, 3), (4, 7), (8, 10)], np.array(self.probabilities, dtype=np.float32).reshape(3, 1)) for _ in texts]

    def spans(self, text, offsets, class_probabilities, threshold):
        return [Span(start, end, "PERSON") for start, end, _ in mask_spans(text, offsets, class_probabilities, ["PERSON"], threshold)]


def test_validation_takes_the_threshold_with_the_lowest_keep_score():
    doc = Doc(id="d", source="t", lang="en", text="Ana Bob ok", spans=[Span(0, 3, "PERSON"), Span(4, 7, "PERSON")])
    model = torch.nn.Linear(1, 1)
    # "Ana" 0.95, "Bob" 0.45, "ok" 0.25: below 0.3 "ok" is masked too (2 of 2 ordinary characters), from 0.5 "Bob" is missed
    threshold, scores, keep_scores = train.validate(FixedScores([0.95, 0.45, 0.25]), model, [doc])
    assert set(keep_scores) == {f"{value:g}" for value in THRESHOLDS}
    assert keep_scores["0.2"] == pytest.approx(10.0) and keep_scores["0.3"] == 0.0 and keep_scores["0.5"] == pytest.approx(0.5)
    assert threshold == 0.3 and scores["all"]["miss_rate"] == 0.0 and scores["en"]["overmask_rate"] == 0.0  # 0.3 and 0.4 tie: the lower one
    assert model.training


def test_the_validation_logits_are_float32_before_the_softmax_and_the_sum():
    class HalfPrecisionModel(torch.nn.Module):
        """Logits in bfloat16, as a model gives them under the autocast of a GPU."""

        def forward(self, input_ids, attention_mask):
            return SimpleNamespace(logits=torch.full((*input_ids.shape, 3), 0.3, dtype=torch.bfloat16))

    feeds = {"input_ids": np.zeros((2, 4), dtype=np.int64), "attention_mask": np.ones((2, 4), dtype=np.int64)}
    logits, = train.TorchSession(HalfPrecisionModel(), torch.device("cpu")).run(None, feeds)
    assert logits.dtype == np.float32 and logits.shape == (2, 4, 3)
    assert (softmax(logits) @ np.ones((3, 2), dtype=np.float32)).sum(axis=-1).dtype == np.float32  # the decision of LocalTokenClassifier


class Preempted(Exception):
    pass


@pytest.fixture(scope="module")
def tiny_run(tmp_path_factory):
    """A random one-layer BERT with the character tokenizer, and a small training file."""
    root = tmp_path_factory.mktemp("tiny")
    tokenizer = char_tokenizer()
    PreTrainedTokenizerFast(tokenizer_object=tokenizer, unk_token="[UNK]", pad_token="[PAD]", cls_token="[CLS]", sep_token="[SEP]").save_pretrained(root / "model")
    torch.manual_seed(0)
    config = BertConfig(vocab_size=tokenizer.get_vocab_size(), hidden_size=32, num_hidden_layers=1, num_attention_heads=2,
                        intermediate_size=64, max_position_embeddings=128)
    BertModel(config).save_pretrained(root / "model")

    rng = random.Random(0)
    names = ["Ana Diaz", "Bo Li", "Carla Rossi", "Dieter Braun"]
    training_docs = []
    for i in range(16):
        name = rng.choice(names)
        filler = " ".join(rng.choice(["the", "report", "is", "late", "again", "today"]) for _ in range(rng.randint(3, 12)))
        text = f"{filler} {name} {filler}"
        training_docs.append(Doc(id=f"d{i}", source="t", lang="en", text=text, spans=[Span(len(filler) + 1, len(filler) + 1 + len(name), "PERSON")]))
    write_jsonl(root / "docs.jsonl", training_docs)
    return root


def run_args(root, out: str, **changes) -> list[str]:
    values = {"--train": root / "docs.jsonl", "--model": root / "model", "--out": root / out, "--max-tokens": 32, "--overlap-tokens": 8,
              "--epochs": 2, "--lr": 1e-3, "--batch-size": 4, "--val-share": 0.25, "--threads": 1, "--log-steps": 2, "--save-steps": 3, **changes}
    return [str(part) for pair in values.items() for part in pair]


def metric_rows(folder) -> list[dict]:
    return [json.loads(line) for line in (folder / "metrics.jsonl").read_text().splitlines()]


@pytest.fixture(scope="module")
def full_run(tiny_run):
    train.train(train.parse_args(run_args(tiny_run, "full")))
    return tiny_run / "full"


def test_training_writes_the_model_the_metrics_and_the_run_file(full_run):
    for name in ("model.safetensors", "config.json", "tokenizer.json", "metrics.jsonl", "run.json", "checkpoint.pt"):
        assert (full_run / name).exists(), name
    config = json.loads((full_run / "config.json").read_text())
    assert [config["id2label"][str(i)] for i in range(21)] == TAGS[V0]
    assert (config["piily_max_tokens"], config["piily_overlap_tokens"]) == (32, 8)
    assert config["piily_label_space"] == "v0" and config["piily_policies"] == {name: sorted(MUST_MASK) for name in ("legacy", "default", "all")}
    run = json.loads((full_run / "run.json").read_text())
    assert run["spans_per_class"] == {**dict.fromkeys(sorted(MUST_MASK), 0), "PERSON": 12} and run["relabel_steps"] == {"none": 12}
    assert run["train_docs"] == 12 and run["val_docs"] == 4 and run["train_windows"] > 12 and run["args"]["seed"] == 0
    rows = metric_rows(full_run)
    epochs = [row for row in rows if "val" in row]
    assert [row["epoch"] for row in epochs] == [1, 2] and set(epochs[0]["val"]) == {"all", "en"}
    assert all(row["threshold"] in THRESHOLDS and len(row["keep_scores"]) == len(THRESHOLDS) for row in epochs)
    assert config["piily_threshold"] == next(row["threshold"] for row in epochs if row["epoch"] == epochs[-1]["best_epoch"])
    assert run["label_space"] == "v0" and run["tags"] == 21
    assert all({"step", "epoch", "loss", "lr"} <= set(row) for row in rows if "val" not in row)


@pytest.mark.parametrize(("stop_in_step", "checkpoint_step"), [(5, 3), (17, 15)])  # 11 steps per epoch, a save every 3
def test_a_stopped_run_resumes_to_the_same_result(tiny_run, full_run, monkeypatch, capsys, stop_in_step, checkpoint_step):
    out = tiny_run / f"stopped{stop_in_step}"
    step = train.train_step
    calls = []

    def step_or_stop(*arguments):
        calls.append(1)
        if len(calls) == stop_in_step:
            raise Preempted
        return step(*arguments)

    monkeypatch.setattr(train, "train_step", step_or_stop)
    with pytest.raises(Preempted):
        train.train(train.parse_args(run_args(tiny_run, out.name)))
    monkeypatch.setattr(train, "train_step", step)
    assert metric_rows(out)[-1]["step"] == stop_in_step - 1  # a line written after the last checkpoint

    train.train(train.parse_args(run_args(tiny_run, out.name)))
    assert f"at step {checkpoint_step} of 22" in capsys.readouterr().out
    rows, expected = metric_rows(out), metric_rows(full_run)
    assert [row["step"] for row in rows] == [row["step"] for row in expected]
    assert [row["loss"] for row in rows if "loss" in row] == pytest.approx([row["loss"] for row in expected if "loss" in row], rel=1e-5)
    assert [row["val"] for row in rows if "val" in row] == [row["val"] for row in expected if "val" in row]
    assert (out / "config.json").read_text() == (full_run / "config.json").read_text()  # also the threshold of the kept epoch
    weights, expected_weights = load_file(out / "model.safetensors"), load_file(full_run / "model.safetensors")
    assert all(torch.allclose(weights[name], expected_weights[name], atol=1e-6) for name in expected_weights)


def test_a_finished_run_does_nothing_when_run_again_and_refuses_other_arguments(tiny_run, full_run):
    def written() -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in full_run.iterdir() if path.suffix in (".json", ".jsonl", ".safetensors")}

    before = written()
    train.train(train.parse_args(run_args(tiny_run, "full")))
    assert written() == before
    with pytest.raises(ValueError, match="max_tokens"):
        train.train(train.parse_args(run_args(tiny_run, "full", **{"--max-tokens": 16})))
    assert written() == before  # the refused command did not touch config.json (window settings) or run.json


def test_a_run_made_before_the_mask_threshold_existed_is_a_clear_error(tiny_run, full_run):
    old = tiny_run / "old"
    shutil.copytree(full_run, old)
    state = torch.load(old / "checkpoint.pt", map_location="cpu", weights_only=True)
    state["args"]["out"] = str(old)
    for row in state["progress"]["history"]:
        del row["threshold"]  # the epoch rows of the older piily.train
    torch.save(state, old / "checkpoint.pt")
    before = {path.name: path.read_bytes() for path in old.iterdir()}
    with pytest.raises(ValueError, match="before piily.train picked a mask threshold") as error:
        train.train(train.parse_args(run_args(tiny_run, "old")))
    assert str(old) in str(error.value) and "another --out" in str(error.value)  # the run folder, and what to do
    assert {path.name: path.read_bytes() for path in old.iterdir()} == before


def test_export_matches_pytorch_and_the_local_detector_runs_the_exported_model(full_run, monkeypatch):
    report = export(full_run)
    assert report["checked_tokens"] > 0
    assert set(report["bytes"]) == {"model.safetensors", "model.onnx", "model_fp16.onnx"} and all(report["bytes"].values())
    monkeypatch.setenv("PIILY_MODEL_DIR", str(full_run))
    detector = piily_local.load(threads=1)
    assert (detector.spec.max_tokens, detector.spec.overlap_tokens, detector.window_size) == (32, 8, 30)
    assert (detector.prefix, detector.suffix, detector.pad_id) == ([CLS], [SEP], SPECIALS.index("[PAD]"))
    found = detector.detect(["the report is late again today Ana Diaz the report is late again today the report is late", ""])
    assert len(found) == 2 and found[1] == [] and all(span.label in MUST_MASK for span in found[0])


def test_the_local_detector_needs_the_model_folder_variable(monkeypatch):
    monkeypatch.delenv("PIILY_MODEL_DIR", raising=False)
    with pytest.raises(RuntimeError, match="PIILY_MODEL_DIR"):
        piily_local.load()


def test_export_refuses_a_folder_without_threshold(full_run, tmp_path):
    config = json.loads((full_run / "config.json").read_text())
    del config["piily_threshold"]
    (tmp_path / "config.json").write_text(json.dumps(config))
    with pytest.raises(ValueError, match="no piily_threshold"):
        export(tmp_path)


@pytest.fixture(scope="module")
def v1_run(tiny_run):
    """One epoch on v1 documents: a name (PERSON_NAME) and a company (ORGANIZATION) in each."""
    rng = random.Random(1)
    training_docs = []
    for i in range(16):
        name, company = rng.choice(["Ana Diaz", "Bo Li", "Carla Rossi"]), rng.choice(["Acme", "Globex"])
        text = f"the report of {name} at {company} is late again"
        spans = [Span(14, 14 + len(name), "PERSON_NAME"), Span(18 + len(name), 18 + len(name) + len(company), "ORGANIZATION")]
        meta = {"label_space": "v1", "span_types": ["person_full_name", ""], "annotated_classes": sorted(policy.annotated_classes(V1))}
        training_docs.append(Doc(id=f"w{i}", source="t", lang="en", text=text, spans=spans, meta=meta))
    write_jsonl(tiny_run / "wide.jsonl", training_docs)
    train.train(train.parse_args(run_args(tiny_run, "wide", **{"--train": tiny_run / "wide.jsonl", "--epochs": 1})))
    return tiny_run / "wide"


def test_a_v1_run_trains_113_tags_and_writes_the_policies_and_the_threshold(v1_run):
    config = json.loads((v1_run / "config.json").read_text())
    assert [config["id2label"][str(i)] for i in range(113)] == TAGS[V1] and len(config["id2label"]) == 113
    assert config["piily_label_space"] == "v1" and config["piily_threshold"] in THRESHOLDS
    assert config["piily_policies"] == policy.policies(V1) and sorted(config["piily_policies"]) == ["all", "default", "legacy"]
    assert "GOVERNMENT_ID" in config["piily_policies"]["legacy"] and "BANK_ROUTING_CODE" not in config["piily_policies"]["default"]
    run = json.loads((v1_run / "run.json").read_text())
    assert run["label_space"] == "v1" and run["tags"] == 113
    assert len(run["spans_per_class"]) == 56 and {name: n for name, n in run["spans_per_class"].items() if n} == {"ORGANIZATION": 12, "PERSON_NAME": 12}
    assert load_file(v1_run / "model.safetensors")["classifier.weight"].shape[0] == 113
    row = metric_rows(v1_run)[-1]
    assert row["threshold"] == config["piily_threshold"] and row["val"]["all"]["miss_rate"] is not None  # validation scored v0 labels


def test_the_local_detector_runs_an_exported_v1_model_with_each_policy(v1_run, monkeypatch):
    assert export(v1_run)["checked_tokens"] > 0
    monkeypatch.setenv("PIILY_MODEL_DIR", str(v1_run))
    text = "the report of Ana Diaz at Acme is late again"
    monkeypatch.delenv("PIILY_POLICY", raising=False)
    assert all(span.label in MUST_MASK for span in piily_local.load(threads=1).detect([text])[0])  # no PIILY_POLICY: legacy
    for name, labels in (("legacy", MUST_MASK), ("default", set(policy.policies(V1)["default"])), ("all", set(policy.classes(V1)))):
        monkeypatch.setenv("PIILY_POLICY", name)
        detector = piily_local.load(threads=1)
        assert set(detector.labels) <= labels and detector.threshold in THRESHOLDS
        assert all(span.label in labels for span in detector.detect([text])[0])
    for name in ("strict", "gdpr_art9"):  # a v1 model has no presets
        monkeypatch.setenv("PIILY_POLICY", name)
        with pytest.raises(ValueError, match="unknown mask policy"):
            piily_local.load(threads=1)


@pytest.fixture(scope="module")
def v2_run(tiny_run):
    """One epoch on v2 documents: a name (PERSON_NAME, from the sheet) and a company (ORGANIZATION, from the annotator) in each.

    The first 4 documents are old documents after remap step 1, the next 4 after step 2. Returns the folder and what the run printed.
    """
    rng = random.Random(1)
    training_docs = []
    for i in range(16):
        name, company = rng.choice(["Ana Diaz", "Bo Li", "Carla Rossi"]), rng.choice(["Acme", "Globex"])
        text = f"the report of {name} at {company} is late again"
        spans = [Span(14, 14 + len(name), "PERSON_NAME"), Span(18 + len(name), 18 + len(name) + len(company), "ORGANIZATION")]
        meta = {"label_space": "v2", "span_types": ["person_full_name", "organization_name"], "span_sources": ["sheet", "annotator"],
                "annotated_classes": sorted(policy.annotated_classes(V2))}
        if i < 8:
            meta["relabel"] = {"from": "v1", "steps": [1] if i < 4 else [1, 2], "residual": 0}
        training_docs.append(Doc(id=f"w{i}", source="t", lang="en", text=text, spans=spans, meta=meta))
    write_jsonl(tiny_run / "v2.jsonl", training_docs)
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        train.train(train.parse_args(run_args(tiny_run, "v2", **{"--train": tiny_run / "v2.jsonl", "--epochs": 1})))
    return tiny_run / "v2", printed.getvalue()


def test_a_v2_run_trains_141_tags_and_writes_13_policies_and_the_span_counts(v2_run, tiny_run):
    folder, printed = v2_run
    config = json.loads((folder / "config.json").read_text())
    assert [config["id2label"][str(i)] for i in range(141)] == TAGS[V2] and len(config["id2label"]) == 141
    assert config["piily_label_space"] == "v2" and config["piily_threshold"] in THRESHOLDS
    assert config["piily_policies"] == policy.policies(V2) and len(config["piily_policies"]) == 13
    assert set(config["piily_policies"]) == {"legacy", "default", "all", *policy.PRESETS} and "PHYSICAL_DESCRIPTION" in config["piily_policies"]["gdpr_art9"]
    assert load_file(folder / "model.safetensors")["classifier.weight"].shape[0] == 141
    run = json.loads((folder / "run.json").read_text())
    assert run["label_space"] == "v2" and run["tags"] == 141 and run["train_docs"] == 12
    assert list(run["spans_per_class"]) == policy.trained_labels(V2)
    assert {name: n for name, n in run["spans_per_class"].items() if n} == {"ORGANIZATION": 12, "PERSON_NAME": 12} and run["spans_per_class"]["NATIONAL_ID"] == 0
    training_docs = split_docs(load_docs([tiny_run / "v2.jsonl"])[0], 0.25, 0)[0]
    steps = [",".join(map(str, doc.meta["relabel"]["steps"])) if "relabel" in doc.meta else "none" for doc in training_docs]
    assert run["relabel_steps"] == {key: steps.count(key) for key in sorted(set(steps))} and sum(run["relabel_steps"].values()) == 12
    assert "68 of the 70 classes have no span in the training documents: AGE, AMOUNT, API_KEY_TOKEN" in printed
    row = metric_rows(folder)[-1]
    assert row["threshold"] == config["piily_threshold"] and row["val"]["all"]["miss_rate"] is not None  # validation scored v0 labels


def test_the_exporter_checks_the_13_policies_of_a_v2_model_and_the_detector_runs_each(v2_run, monkeypatch):
    folder, _ = v2_run
    checked = []
    membership = export_onnx.policy_membership
    monkeypatch.setattr(export_onnx, "policy_membership", lambda config, name: checked.append(name) or membership(config, name))
    assert export(folder)["checked_tokens"] > 0
    assert sorted(checked) == sorted(policy.policies(V2)) and len(checked) == 13  # config.json stores the policies in the order of their names
    monkeypatch.setenv("PIILY_MODEL_DIR", str(folder))
    text = "the report of Ana Diaz at Acme is late again"
    monkeypatch.delenv("PIILY_POLICY", raising=False)
    legacy = piily_local.load(threads=1)  # no PIILY_POLICY: legacy, with v0 labels
    assert legacy.label_space == "v2" and set(legacy.labels) == MUST_MASK and all(span.label in MUST_MASK for span in legacy.detect([text])[0])
    for name, members in policy.policies(V2).items():
        if name == "legacy":
            continue
        monkeypatch.setenv("PIILY_POLICY", name)
        detector = piily_local.load(threads=1)
        assert detector.labels == members and detector.threshold in THRESHOLDS
        assert all(span.label in members for span in detector.detect([text])[0]), name
    monkeypatch.setenv("PIILY_POLICY", "gdpr_art9")
    art9 = set(policy.PRESETS["gdpr_art9"])
    low = piily_local.LocalTokenClassifier(folder, piily_local.load(threads=1).session, "gdpr_art9", threshold=0.001)  # a threshold that masks nearly every token
    found = low.detect([text])[0]
    assert found and {span.label for span in found} <= art9 and "PERSON_NAME" not in art9


def test_an_encoder_stored_in_half_precision_trains_in_float32(tiny_run, tmp_path):
    shutil.copytree(tiny_run / "model", tmp_path / "model")
    BertModel.from_pretrained(tiny_run / "model").half().save_pretrained(tmp_path / "model")
    assert {tensor.dtype for tensor in load_file(tmp_path / "model" / "model.safetensors").values()} == {torch.float16}
    train.train(train.parse_args(run_args(tiny_run, "half", **{"--model": tmp_path / "model", "--epochs": 1})))
    assert {tensor.dtype for tensor in load_file(tiny_run / "half" / "model.safetensors").values()} == {torch.float32}
    export(tiny_run / "half")  # the ONNX export loads the trained folder in float32 too
