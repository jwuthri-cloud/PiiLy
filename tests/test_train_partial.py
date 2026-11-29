"""Partly labelled documents in piily.train: meta["labelled_classes"], the open tags, the loss, the validation split."""
import json
import math
import random
from types import SimpleNamespace

import pytest
import torch
from test_train import CLS, SEP, char_tokenizer, run_args, tiny_run  # noqa: F401  (tiny_run is a fixture)
from transformers import AutoModelForTokenClassification, BertConfig, BertForTokenClassification

from piily import policy, train
from piily.train import IGNORE, TAG_IDS, TAGS, build_partial_windows, collate, load_docs, open_tags, partial_loss, split_docs
from piily.types import Doc, Span, write_jsonl

V2 = "v2"
ANNOTATED = sorted(policy.annotated_classes(V2))
O = TAG_IDS[V2]["O"]


def full_doc(doc_id: str, text: str = "Hi Ana Diaz ok", spans=(Span(3, 11, "PERSON_NAME"),), types=("person_full_name",)) -> Doc:
    meta = {"label_space": "v2", "span_types": list(types), "span_sources": ["sheet"] * len(spans), "annotated_classes": ANNOTATED}
    return Doc(id=doc_id, source="own", lang="en", text=text, spans=list(spans), meta=meta)


def partial_doc(doc_id: str, labelled: list[str], source: str = "pub", **doc_fields) -> Doc:
    """A document of a public source that labels only `labelled`: its annotated_classes are the annotated classes of that list."""
    doc = full_doc(doc_id, **doc_fields)
    meta = {**doc.meta, "annotated_classes": sorted(set(ANNOTATED) & set(labelled)), "labelled_classes": labelled}
    return Doc(id=doc.id, source=source, lang=doc.lang, text=doc.text, spans=doc.spans, meta=meta)


def log_of(probabilities: list[list[list[float]]]) -> torch.Tensor:
    """Logits whose softmax is the given probabilities."""
    return torch.tensor(probabilities).log()


# --- the open tags of a document ---

def test_a_fully_labelled_document_has_no_open_tag_and_a_partial_one_has_the_tags_of_the_other_classes():
    assert open_tags(full_doc("a"), V2) == frozenset()
    tags = open_tags(partial_doc("b", ["PERSON_NAME", "EMAIL"]), V2)
    assert {TAGS[V2][tag] for tag in tags} == {f"{prefix}-{name}" for name in policy.classes(V2) if name not in ("PERSON_NAME", "EMAIL") for prefix in "BI"}
    assert len(tags) == 2 * 68 and O not in tags
    assert open_tags(partial_doc("c", sorted(policy.classes(V2))), V2) == frozenset()  # a list with every class: nothing is open


def test_each_window_carries_the_open_tags_of_its_document():
    tagger = SimpleNamespace(tokenizer=char_tokenizer(), window_size=6, spec=SimpleNamespace(overlap_tokens=2), prefix=[CLS], suffix=[SEP])
    long_text = {"text": "Hi Ana Diaz ok and then the report is late again today"}
    no_text = {"text": " ", "spans": (), "types": ()}  # no token: the document gives no window
    docs = [full_doc("a"), partial_doc("b", ["PERSON_NAME"], **long_text), partial_doc("c", ["PERSON_NAME"], source="pub2"), partial_doc("d", ["EMAIL"], **no_text),
            full_doc("e", **long_text), partial_doc("f", ["PERSON_NAME", "EMAIL"])]
    data, open_sets, n_tokens = build_partial_windows(docs, tagger, V2)
    per_doc = [train.build_windows([doc], tagger, V2) for doc in docs]
    assert data == [window for windows, _ in per_doc for window in windows] == train.build_windows(docs, tagger, V2)[0]  # the windows of the old function
    assert n_tokens == sum(tokens for _, tokens in per_doc) == 11 + 43 + 11 + 0 + 43 + 11
    counts = [len(windows) for windows, _ in per_doc]
    assert counts[3] == 0 and counts[1] > counts[0] > 1 and len(set(counts)) == 3  # documents with 0, a few and many windows
    assert open_sets == [open_tags(doc, V2) for doc, n_windows in zip(docs, counts, strict=True) for _ in range(n_windows)]
    assert [len(tags) for tags in open_sets] == [0] * counts[0] + [138] * (counts[1] + counts[2]) + [0] * counts[4] + [136] * counts[5]
    assert open_sets[counts[0]] is open_sets[counts[0] + counts[1]]  # two documents with the same list share one set


# --- load_docs ---

def test_a_partial_document_loads_without_the_full_list_of_annotated_classes(tmp_path):
    write_jsonl(tmp_path / "mix.jsonl", [full_doc("a"), partial_doc("b", ["PERSON_NAME"]), partial_doc("c", ["PERSON_NAME", "AGE"])])
    docs, space = load_docs([tmp_path / "mix.jsonl"])
    assert space == V2 and [doc.id for doc in docs] == ["a", "b", "c"]
    not_partial = partial_doc("d", ["PERSON_NAME"])
    del not_partial.meta["labelled_classes"]  # the same document without the list: the old rule holds
    write_jsonl(tmp_path / "old_rule.jsonl", [not_partial])
    with pytest.raises(ValueError, match="pub/d: the classes .* are not annotated: a v2 model trains only on fully annotated documents"):
        load_docs([tmp_path / "old_rule.jsonl"])


def test_a_wrong_list_of_labelled_classes_is_an_error(tmp_path):
    write_jsonl(tmp_path / "unknown.jsonl", [full_doc("a"), partial_doc("b", ["PERSON_NAME", "GOVERNMENT_ID", "NOT_A_CLASS"])])  # GOVERNMENT_ID is a v1 class
    with pytest.raises(ValueError, match=r"pub/b: meta\['labelled_classes'\] names \['GOVERNMENT_ID', 'NOT_A_CLASS'\], which are not classes of v2"):
        load_docs([tmp_path / "unknown.jsonl"])
    write_jsonl(tmp_path / "span.jsonl", [partial_doc("c", ["EMAIL", "AGE"])])  # the document has a PERSON_NAME span
    with pytest.raises(ValueError, match=r"pub/c: the document has spans of \['PERSON_NAME'\], which are not in meta\['labelled_classes'\]"):
        load_docs([tmp_path / "span.jsonl"])
    v0 = Doc(id="e", source="t", lang="en", text="Hi Ana Diaz ok", spans=[Span(3, 11, "PERSON")], meta={"labelled_classes": ["PERSON"]})
    write_jsonl(tmp_path / "v0.jsonl", [v0])
    with pytest.raises(ValueError, match=r"t/e: meta\['labelled_classes'\] needs a label space with classes, and the document is v0"):
        load_docs([tmp_path / "v0.jsonl"])
    for index, wrong in enumerate(("", [], {}, {"PERSON_NAME": 1}, None, 5, "PERSON_NAME", [["PERSON_NAME"]])):  # not a list of one or more names
        doc = partial_doc("f", ["PERSON_NAME"])
        doc.meta["labelled_classes"] = wrong
        write_jsonl(tmp_path / f"wrong{index}.jsonl", [doc])
        with pytest.raises(ValueError, match=r"pub/f: meta\['labelled_classes'\] must be a list of one or more class names, not "):
            load_docs([tmp_path / f"wrong{index}.jsonl"])
    both = partial_doc("g", ["PERSON_NAME", "AGE"])
    both.meta["annotated_classes"] = ["AGE", "GENDER", "ORGANIZATION"]  # the document says "annotated" for classes that it does not label
    write_jsonl(tmp_path / "both.jsonl", [both])
    with pytest.raises(ValueError, match=r"pub/g: meta\['annotated_classes'\] names \['GENDER', 'ORGANIZATION'\], which are not in meta\['labelled_classes'\]"):
        load_docs([tmp_path / "both.jsonl"])


def test_a_run_with_partial_documents_only_is_an_error(tiny_run):
    write_jsonl(tiny_run / "only_partial.jsonl", company_docs(8, 4, "pub_a", ["PERSON_NAME"]))
    with pytest.raises(ValueError, match="every --train document is partly labelled: validation needs fully labelled documents"):
        train.train(train.parse_args(run_args(tiny_run, "only_partial", **{"--train": tiny_run / "only_partial.jsonl"})))
    assert not (tiny_run / "only_partial" / "run.json").exists()


# --- the loss ---

def test_the_loss_of_a_hand_computed_case():
    # 4 tags: O, B-X, I-X, B-Y. Window 0 is partly labelled: X is not labelled (tags 1 and 2 are open). Window 1 is fully labelled.
    logits = log_of([[[0.5, 0.25, 0.125, 0.125],     # "O" in the partial window: -log(0.5 + 0.25 + 0.125)
                      [0.25, 0.25, 0.25, 0.25],      # inside a span of Y: -log(0.25)
                      [0.7, 0.1, 0.1, 0.1]],         # a special position: not counted
                     [[0.5, 0.25, 0.125, 0.125],     # "O" in the full window: -log(0.5)
                      [0.125, 0.25, 0.5, 0.125],     # inside a span of X: -log(0.25)
                      [0.125, 0.125, 0.25, 0.5]]])   # "O" in the full window: -log(0.125)
    labels = torch.tensor([[0, 3, IGNORE], [0, 1, 0]])
    open_mask = torch.tensor([[False, True, True, False], [False, False, False, False]])
    expected = -(math.log(0.875) + math.log(0.25) + math.log(0.5) + math.log(0.25) + math.log(0.125)) / 5
    loss = partial_loss(logits, labels, open_mask, outside=0)
    assert loss.dtype == torch.float32 and loss.item() == pytest.approx(expected, abs=1e-6)
    assert partial_loss(logits.to(torch.bfloat16), labels, open_mask, outside=0).dtype == torch.float32  # logits of the GPU autocast


def test_without_open_tags_the_loss_is_the_cross_entropy_of_the_model():
    torch.manual_seed(0)
    n_tags = len(TAGS[V2])
    logits = 5 * torch.randn(3, 9, n_tags)
    labels = torch.randint(0, n_tags, (3, 9))
    labels[:, 0] = labels[:, -1] = labels[2, 5:] = IGNORE
    labels[0, 1:4] = O
    nothing_open = torch.zeros(3, n_tags, dtype=torch.bool)
    old = torch.nn.functional.cross_entropy(logits.view(-1, n_tags), labels.view(-1), ignore_index=IGNORE)
    assert partial_loss(logits, labels, nothing_open, O).item() == pytest.approx(old.item(), abs=1e-6)
    # the same on a model: the loss that train_step() used for every batch before partial documents existed
    model = BertForTokenClassification(BertConfig(vocab_size=50, hidden_size=32, num_hidden_layers=1, num_attention_heads=2, intermediate_size=64, num_labels=n_tags))
    batch = {"input_ids": torch.randint(4, 50, (3, 9)), "attention_mask": torch.ones(3, 9, dtype=torch.long), "labels": labels}
    output = model(**batch)
    assert partial_loss(output.logits, labels, nothing_open, O).item() == pytest.approx(output.loss.item(), abs=1e-6)
    # a mixed batch: row 1 is a window with open tags (the tags 5 to 8) and three "O" tokens; rows 0 and 2 are full windows
    labels[1, 2:5] = O
    open_mask = nothing_open.clone()
    open_mask[1, [5, 6, 7, 8]] = True
    full_rows = torch.tensor([0, 2])
    n_tokens = (labels != IGNORE).sum()
    mixed = partial_loss(logits, labels, open_mask, O) * n_tokens
    all_full = torch.nn.functional.cross_entropy(logits.view(-1, n_tags), labels.view(-1), ignore_index=IGNORE) * n_tokens
    only_full = torch.nn.functional.cross_entropy(logits[full_rows].view(-1, n_tags), labels[full_rows].view(-1), ignore_index=IGNORE, reduction="sum")
    only_partial = partial_loss(logits[1:2], labels[1:2], open_mask[1:2], O) * (labels[1:2] != IGNORE).sum()
    assert mixed.item() == pytest.approx((only_full + only_partial).item(), rel=1e-6)  # the full rows keep the cross-entropy
    log_probs = torch.log_softmax(logits[1, 2:5], dim=-1)
    relaxed = -torch.logsumexp(log_probs[:, [O, 5, 6, 7, 8]], dim=-1).sum()  # the three "O" tokens of row 1, by hand
    assert (all_full - mixed).item() == pytest.approx((-log_probs[:, O].sum() - relaxed).item(), rel=1e-5) and (all_full - mixed).item() > 0.1


def test_an_o_token_costs_about_zero_on_an_open_tag_and_the_full_price_on_a_labelled_tag():
    # 5 tags: O, B-X, I-X (X is not labelled), B-Y, I-Y (Y is labelled). One "O" token per case.
    open_mask = torch.tensor([[False, True, True, False, False]])
    label = torch.tensor([[0]])

    def loss(logits: list[float], mask=open_mask) -> float:
        return partial_loss(torch.tensor([[logits]]), label, mask, outside=0).item()

    assert loss([0.0, 20.0, 0.0, 0.0, 0.0]) < 1e-6    # the model says B-X: no cost
    assert loss([0.0, 0.0, 20.0, 0.0, 0.0]) < 1e-6    # the model says I-X: no cost
    assert loss([20.0, 0.0, 0.0, 0.0, 0.0]) < 1e-6    # the model says O: no cost
    assert loss([0.0, 10.0, 10.0, 0.0, 0.0]) < 1e-3   # the model is split over B-X and I-X: no cost
    on_labelled = loss([0.0, 0.0, 0.0, 20.0, 0.0])    # the model says B-Y, a labelled class: punished
    assert on_labelled == pytest.approx(20.0 - math.log(3), abs=1e-4)  # -log((1 + 1 + 1) / (e^20 + 4))
    assert on_labelled > 18
    nothing_open = torch.zeros(1, 5, dtype=torch.bool)
    assert loss([0.0, 20.0, 0.0, 0.0, 0.0], nothing_open) == pytest.approx(20.0, abs=1e-4)  # in a full document B-X on an "O" token is punished


def test_the_gradient_frees_the_open_tags_and_pushes_down_the_labelled_tags():
    open_mask = torch.tensor([[False, True, True, False, False]])
    logits = torch.tensor([[[0.3, 1.2, -0.4, 0.9, 0.1]]], requires_grad=True)
    partial_loss(logits, torch.tensor([[0]]), open_mask, outside=0).backward()
    gradient = logits.grad[0, 0]
    probabilities = torch.softmax(logits.detach()[0, 0], dim=-1)
    allowed = probabilities[:3].sum()
    assert torch.allclose(gradient[3:], probabilities[3:], atol=1e-6) and (gradient[3:] > 0).all()  # the labelled class Y goes down, as in the cross-entropy
    assert torch.allclose(gradient[:3], probabilities[:3] - probabilities[:3] / allowed, atol=1e-6) and (gradient[:3] < 0).all()  # "O" and X go up together
    assert torch.allclose(gradient[:3] / probabilities[:3], gradient[0] / probabilities[0] * torch.ones(3), atol=1e-6)  # ... in proportion: no push from X to "O"


def test_a_span_token_of_a_partial_document_keeps_the_cross_entropy():
    open_mask = torch.tensor([[False, True, True, False, False]])
    logits = torch.tensor([[[0.0, 20.0, 0.0, 0.0, 0.0], [1.0, 2.0, 3.0, 4.0, 5.0]]])
    labels = torch.tensor([[3, 4]])  # B-Y, I-Y: a span of the labelled class Y; the model says B-X on its first token
    old = torch.nn.functional.cross_entropy(logits[0], labels[0])
    assert partial_loss(logits, labels, open_mask, outside=0).item() == pytest.approx(old.item(), abs=1e-6) and old.item() > 10


def test_collate_gives_open_tags_only_for_a_batch_with_a_partial_window():
    windows = [([CLS, 5, 6, SEP], [IGNORE, O, 3, IGNORE]), ([CLS, 7, SEP], [IGNORE, O, IGNORE])]
    device = torch.device("cpu")
    full = collate(windows, [frozenset(), frozenset()], 141, pad_id=0, device=device)
    assert set(full) == {"input_ids", "attention_mask", "labels"}  # train_step() then takes the loss of the model, as before
    assert full["labels"].tolist() == [[IGNORE, O, 3, IGNORE], [IGNORE, O, IGNORE, IGNORE]] and full["attention_mask"].tolist() == [[1, 1, 1, 1], [1, 1, 1, 0]]
    mixed = collate(windows, [frozenset(), frozenset({5, 6, 140})], 141, pad_id=0, device=device)
    assert {name: mixed[name].tolist() for name in full} == {name: full[name].tolist() for name in full}
    assert mixed["open_tags"].dtype == torch.bool and mixed["open_tags"].shape == (2, 141)
    assert mixed["open_tags"][0].sum() == 0 and mixed["open_tags"][1].nonzero().flatten().tolist() == [5, 6, 140]


# --- the validation split ---

def test_a_partial_document_is_never_held_out():
    full = [full_doc(f"f{i}") for i in range(40)]
    partial = [partial_doc(f"p{i}", ["PERSON_NAME"]) for i in range(160)]
    for seed in range(5):
        train_docs, val_docs = split_docs(full + partial, 0.25, seed)
        assert len(val_docs) == 10 and all("labelled_classes" not in doc.meta for doc in val_docs)  # 25% of the 40 full documents, not of the 200
        assert sorted(doc.id for doc in train_docs + val_docs) == sorted(doc.id for doc in full + partial)
        assert [doc.id for doc in val_docs] == [doc.id for doc in split_docs(full, 0.25, seed)[1]]  # the held-out documents of the full documents alone
        shuffled = full + partial
        random.Random(seed).shuffle(shuffled)
        assert [[doc.id for doc in part] for part in split_docs(shuffled, 0.25, seed)] == [[doc.id for doc in part] for part in (train_docs, val_docs)]


# --- a run ---

def company_docs(n: int, seed: int, source: str, labelled: list[str] | None) -> list[Doc]:
    """n documents with a name and a company. labelled=None: fully labelled. A list without ORGANIZATION: the company has no span."""
    rng = random.Random(seed)
    made = []
    for i in range(n):
        name, company = rng.choice(["Ana Diaz", "Bo Li", "Carla Rossi"]), rng.choice(["Acme", "Globex"])
        text = f"the report of {name} at {company} is late again"
        spans = [Span(14, 14 + len(name), "PERSON_NAME"), Span(18 + len(name), 18 + len(name) + len(company), "ORGANIZATION")]
        types = ["person_full_name", "organization_name"]
        keep = [index for index, span in enumerate(spans) if labelled is None or span.label in labelled]
        meta = {"label_space": "v2", "span_types": [types[index] for index in keep], "span_sources": ["sheet"] * len(keep),
                "annotated_classes": ANNOTATED if labelled is None else sorted(set(ANNOTATED) & set(labelled))}
        if labelled is not None:
            meta["labelled_classes"] = labelled
        made.append(Doc(id=f"{source}{i}", source=source, lang="en", text=text, spans=[spans[index] for index in keep], meta=meta))
    return made


def company_score(folder) -> float:
    """The mean probability of the ORGANIZATION tags on the characters of "Globex" in a text, with the weights of the last step.

    The last step, not the kept epoch: validation scores v0 labels, where a company is not scored, so the kept epoch can be an early one.
    """
    model = AutoModelForTokenClassification.from_pretrained(folder).eval()
    model.load_state_dict(torch.load(folder / "checkpoint.pt", weights_only=True)["model"])
    encoding = char_tokenizer().encode("the report of Bo Li at Globex is late again")
    tokens = [index for index, (start, end) in enumerate(encoding.offsets) if 23 <= start and end <= 29]
    assert len(tokens) == 6
    with torch.no_grad():
        probabilities = torch.softmax(model(input_ids=torch.tensor([encoding.ids])).logits[0], dim=-1)
    return probabilities[tokens][:, [TAG_IDS[V2]["B-ORGANIZATION"], TAG_IDS[V2]["I-ORGANIZATION"]]].sum(dim=-1).mean().item()


def test_a_run_with_partial_documents_keeps_the_class_that_they_do_not_label(tiny_run):
    own = company_docs(16, 1, "own", None)
    public = company_docs(24, 2, "pub_a", ["PERSON_NAME"]) + company_docs(8, 3, "pub_b", ["PERSON_NAME", "EMAIL"])  # no span on the companies
    write_jsonl(tiny_run / "partial_mix.jsonl", own + public)
    old_view = []  # the same documents with every class declared: the company of a public document trains as "O"
    for doc in public:
        meta = {key: value for key, value in doc.meta.items() if key != "labelled_classes"} | {"annotated_classes": ANNOTATED}
        old_view.append(Doc(id=doc.id, source=doc.source, lang=doc.lang, text=doc.text, spans=doc.spans, meta=meta))
    write_jsonl(tiny_run / "old_view_mix.jsonl", own + old_view)
    changes = {"--epochs": 6, "--lr": 1e-2}
    train.train(train.parse_args(run_args(tiny_run, "partial_mix", **{"--train": tiny_run / "partial_mix.jsonl", **changes})))
    train.train(train.parse_args(run_args(tiny_run, "old_view_mix", **{"--train": tiny_run / "old_view_mix.jsonl", **changes})))

    run = json.loads((tiny_run / "partial_mix" / "run.json").read_text())
    assert run["partial_docs"] == {"pub_a": 24, "pub_b": 8}
    assert run["val_docs"] == 4 and run["train_docs"] == 12 + 32  # 25% of the 16 own documents are held out, no public one
    assert run["spans_per_class"]["ORGANIZATION"] == 12 and run["spans_per_class"]["PERSON_NAME"] == 12 + 32
    old_run = json.loads((tiny_run / "old_view_mix" / "run.json").read_text())
    assert old_run["partial_docs"] == {} and old_run["val_docs"] == 12 and old_run["train_docs"] == 36
    losses = [json.loads(line) for line in (tiny_run / "partial_mix" / "metrics.jsonl").read_text().splitlines()]
    assert all(math.isfinite(row["loss"]) for row in losses if "loss" in row)
    # 12 documents label the company, 32 do not: with the open tags the model still finds it, with the old view it does not
    assert company_score(tiny_run / "partial_mix") > 0.9 > 0.4 > company_score(tiny_run / "old_view_mix")
