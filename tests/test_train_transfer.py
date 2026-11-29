"""Transfer documents in piily.train (distillation): --transfer, --soft-targets, the loss of a mixed batch, a run.

    cd .cache/stage_one70_distill && nice -n 10 ../../.venv/bin/python -B -m pytest tests/test_train_transfer.py -p no:cacheprovider -q
"""
import json
import math
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from test_train import CLS, SEP, char_tokenizer, run_args, tiny_run  # noqa: F401  (tiny_run is a fixture)
from test_train_partial import company_docs, company_score, full_doc

from piily import train
from piily.train import IGNORE, NO_GOLD, TAG_IDS, TAGS, build_transfer_windows, build_windows, collate, load_teacher, partial_loss, token_labels, train_step, transfer_loss
from piily.types import Doc, write_jsonl

V2 = "v2"
N_TAGS = len(TAGS[V2])
O = TAG_IDS[V2]["O"]


def char_tagger() -> SimpleNamespace:
    """The parts of LocalTokenClassifier that the window functions use: one token per character, windows of 6 content tokens."""
    return SimpleNamespace(tokenizer=char_tokenizer(), window_size=6, spec=SimpleNamespace(overlap_tokens=2), prefix=[CLS], suffix=[SEP], pad_id=0)


def text_only(doc: Doc) -> Doc:
    """The document as a transfer file holds it: no span."""
    return Doc(id=doc.id, source=doc.source, lang=doc.lang, text=doc.text, spans=[], meta={"label_space": V2})


def write_teacher(path, docs: list[Doc], tokenizer, rows: np.ndarray) -> None:
    """A teacher file in the format of the store job: float16 rows, and the float32 rows where P("O") is below 0.99."""
    offsets = [tokenizer.encode(doc.text, add_special_tokens=False).offsets for doc in docs]
    assert len(rows) == sum(map(len, offsets))
    exact_rows = np.flatnonzero(rows[:, O] < 0.99)
    np.savez_compressed(path, ids=np.array([doc.id for doc in docs]), doc_ptr=np.cumsum([0, *map(len, offsets)]),
                        offsets=np.array([pair for doc_offsets in offsets for pair in doc_offsets], dtype=np.int32).reshape(-1, 2),
                        tags=np.array(TAGS[V2]), probs=rows.astype(np.float16), exact_rows=exact_rows, exact_probs=rows[exact_rows].astype(np.float32))


def random_rows(docs: list[Doc], tokenizer, seed: int = 0) -> np.ndarray:
    n_tokens = sum(len(tokenizer.encode(doc.text, add_special_tokens=False).ids) for doc in docs)
    return np.random.default_rng(seed).dirichlet(np.ones(N_TAGS), size=n_tokens).astype(np.float32)


def gold_rows(docs: list[Doc], tokenizer) -> np.ndarray:
    """A teacher that gives 0.97 to the gold tag of each token and shares the rest."""
    labels = [label for doc in docs for label in token_labels(tokenizer.encode(doc.text, add_special_tokens=False).offsets, doc.spans, V2)]
    rows = np.full((len(labels), N_TAGS), 0.03 / (N_TAGS - 1), dtype=np.float32)
    rows[np.arange(len(labels)), labels] = 0.97
    return rows


# --- the loss ---

def test_the_loss_of_a_hand_computed_mixed_batch():
    # 4 tags: O, B-X, I-X, B-Y. Window 0 is a transfer window, window 1 is partly labelled (X is open), window 2 is fully labelled.
    probabilities = [[[0.5, 0.25, 0.125, 0.125], [0.25, 0.25, 0.25, 0.25], [0.7, 0.1, 0.1, 0.1]],
                     [[0.5, 0.25, 0.125, 0.125], [0.25, 0.25, 0.25, 0.25], [0.7, 0.1, 0.1, 0.1]],
                     [[0.5, 0.25, 0.125, 0.125], [0.125, 0.25, 0.5, 0.125], [0.125, 0.125, 0.25, 0.5]]]
    logits = torch.tensor(probabilities).log()
    labels = torch.tensor([[NO_GOLD, NO_GOLD, IGNORE], [O, 3, IGNORE], [O, 1, O]])
    open_mask = torch.tensor([[False] * 4, [False, True, True, False], [False] * 4])
    teacher = torch.zeros((3, 3, 4))
    teacher[0, 0] = torch.tensor([0.5, 0.25, 0.125, 0.125])  # the model is the teacher here: 0
    teacher[0, 1] = torch.tensor([0.0, 1.0, 0.0, 0.0])       # a one-hot teacher: -log(0.25)
    gold = -(math.log(0.875) + math.log(0.25) + math.log(0.5) + math.log(0.25) + math.log(0.125))
    loss = transfer_loss(logits, labels, open_mask, 0, teacher)
    assert loss.dtype == torch.float32 and loss.item() == pytest.approx((0 - math.log(0.25) + gold) / 7, abs=1e-6)
    assert transfer_loss(logits.to(torch.bfloat16), labels, open_mask, 0, teacher).dtype == torch.float32  # logits of the GPU autocast


def test_a_transfer_token_costs_the_kl_divergence_to_the_teacher():
    generator = torch.Generator().manual_seed(0)
    logits = torch.randn((2, 5, 7), generator=generator) * 3
    teacher = torch.softmax(torch.randn((2, 5, 7), generator=generator), dim=-1)
    labels = torch.full((2, 5), NO_GOLD)
    labels[:, 0] = labels[1, 3:] = IGNORE
    content = labels != IGNORE
    expected = (teacher * (teacher.log() - torch.log_softmax(logits, dim=-1))).sum(-1)[content].mean()
    no_open = torch.zeros((2, 7), dtype=torch.bool)
    assert transfer_loss(logits, labels, no_open, 0, teacher).item() == pytest.approx(expected.item(), rel=1e-6)
    assert transfer_loss(teacher.log(), labels, no_open, 0, teacher).item() == pytest.approx(0.0, abs=1e-6)


def test_without_a_transfer_token_the_loss_is_the_partial_loss_and_its_gradient():
    generator = torch.Generator().manual_seed(1)
    logits = torch.randn((3, 6, 9), generator=generator) * 3
    labels = torch.randint(0, 9, (3, 6), generator=generator)
    labels[:, 0] = labels[2, 4:] = IGNORE
    open_mask = torch.zeros((3, 9), dtype=torch.bool)
    open_mask[1, [3, 4, 7]] = True
    ours, theirs = logits.clone().requires_grad_(), logits.clone().requires_grad_()
    loss, old = transfer_loss(ours, labels, open_mask, 0, torch.zeros((3, 6, 9))), partial_loss(theirs, labels, open_mask, 0)
    assert loss.item() == pytest.approx(old.item(), rel=1e-6)
    loss.backward()
    old.backward()
    assert torch.allclose(ours.grad, theirs.grad, atol=1e-7)


def test_a_transfer_token_gets_no_gradient_from_a_gold_tag():
    logits = torch.zeros((1, 2, 4), requires_grad=True)
    labels = torch.tensor([[NO_GOLD, 2]])
    teacher = torch.zeros((1, 2, 4))
    teacher[0, 0] = 0.25  # the model (uniform) is the teacher on the transfer token
    transfer_loss(logits, labels, torch.zeros((1, 4), dtype=torch.bool), 0, teacher).backward()
    assert torch.allclose(logits.grad[0, 0], torch.zeros(4), atol=1e-7) and logits.grad[0, 1, 2] < 0


# --- windows and batches ---

def test_transfer_windows_are_the_windows_of_the_text_with_the_teacher_rows_of_their_tokens(tmp_path):
    tagger = char_tagger()
    docs = [text_only(full_doc("t1", text="Hi Ana Diaz ok")), text_only(full_doc("t2", text="Bo")), text_only(full_doc("t3", text=" "))]
    rows = random_rows(docs, tagger.tokenizer)
    write_teacher(tmp_path / "t.npz", docs, tagger.tokenizer, rows)
    teacher = load_teacher([tmp_path / "t.npz"], V2)
    n_first = len(tagger.tokenizer.encode(docs[0].text, add_special_tokens=False).ids)
    assert np.allclose(teacher["t1"][1], rows[:n_first] / rows[:n_first].sum(axis=1, keepdims=True), atol=1e-6)
    data, teacher_rows, n_tokens = build_transfer_windows(docs, tagger, teacher)
    hard, hard_tokens = build_windows(docs, tagger, V2)
    assert [ids for ids, _ in data] == [ids for ids, _ in hard] and n_tokens == hard_tokens
    assert all(labels == [IGNORE] + [NO_GOLD] * (len(ids) - 2) + [IGNORE] for ids, labels in data)
    assert [len(part) for part in teacher_rows] == [len(ids) - 2 for ids, _ in data]
    assert np.array_equal(teacher_rows[1], teacher["t1"][1][4:10]) and np.array_equal(teacher_rows[-1], teacher["t2"][1])  # windows [0, 6), [4, 10), ...


def test_a_transfer_document_without_teacher_rows_or_with_other_tokens_is_an_error(tmp_path):
    tagger = char_tagger()
    docs = [text_only(full_doc("t1", text="Hi Ana"))]
    write_teacher(tmp_path / "t.npz", docs, tagger.tokenizer, random_rows(docs, tagger.tokenizer))
    teacher = load_teacher([tmp_path / "t.npz"], V2)
    with pytest.raises(ValueError, match="no rows"):
        build_transfer_windows([text_only(full_doc("t9", text="Hi Ana"))], tagger, teacher)
    with pytest.raises(ValueError, match="not the tokens"):
        build_transfer_windows([text_only(full_doc("t1", text="Hi  Ana"))], tagger, teacher)
    with pytest.raises(ValueError, match="repeat"):
        load_teacher([tmp_path / "t.npz", tmp_path / "t.npz"], V2)
    np.savez_compressed(tmp_path / "v1.npz", ids=np.array(["x"]), doc_ptr=np.array([0, 1]), offsets=np.zeros((1, 2), dtype=np.int32), tags=np.array(TAGS["v1"]),
                        probs=np.zeros((1, len(TAGS["v1"])), dtype=np.float16), exact_rows=np.array([], dtype=np.int64), exact_probs=np.zeros((0, len(TAGS["v1"])), dtype=np.float32))
    with pytest.raises(ValueError, match="not the 141 tags"):
        load_teacher([tmp_path / "v1.npz"], V2)


def test_collate_gives_the_teacher_only_for_a_batch_with_a_transfer_window():
    windows = [([CLS, 5, 6, 7, SEP], [IGNORE, O, 3, O, IGNORE]), ([CLS, 8, 9, SEP], [IGNORE, NO_GOLD, NO_GOLD, IGNORE])]
    rows = np.random.default_rng(0).dirichlet(np.ones(N_TAGS), size=2).astype(np.float32)
    device = torch.device("cpu")
    plain = collate(windows[:1], [frozenset()], N_TAGS, 0, device, [None], 1)
    assert set(plain) == {"input_ids", "attention_mask", "labels"}  # no transfer window: the batch of the trainer without --transfer
    assert all(torch.equal(plain[name], values) for name, values in collate(windows[:1], [frozenset()], N_TAGS, 0, device).items())
    mixed = collate(windows, [frozenset({5, 6}), frozenset()], N_TAGS, 0, device, [None, rows], 1)
    assert mixed["teacher"].shape == (2, 5, N_TAGS) and mixed["teacher"].dtype == torch.float32
    assert mixed["teacher"][0].sum() == 0 and torch.equal(mixed["teacher"][1, 1:3], torch.from_numpy(rows))
    assert mixed["teacher"][1, 0].sum() == 0 and mixed["teacher"][1, 3:].sum() == 0  # special and padding positions
    assert mixed["open_tags"][0].nonzero().flatten().tolist() == [5, 6] and mixed["open_tags"][1].sum() == 0
    alone = collate(windows[1:], [frozenset()], N_TAGS, 0, device, [rows], 1)
    assert alone["open_tags"].sum() == 0 and torch.equal(alone["teacher"][0, 1:3], torch.from_numpy(rows))


class TinyModel(torch.nn.Module):
    """A token classifier with the call interface of a Hugging Face model."""

    def __init__(self) -> None:
        super().__init__()
        torch.manual_seed(0)
        self.embed = torch.nn.Embedding(20, 7)
        self.config = SimpleNamespace(label2id={"O": 0})

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor, labels: torch.Tensor | None = None) -> SimpleNamespace:
        logits = self.embed(input_ids)
        loss = None if labels is None else torch.nn.CrossEntropyLoss()(logits.view(-1, 7), labels.view(-1))
        return SimpleNamespace(logits=logits, loss=loss)


def step(as_transfer: bool) -> tuple[float, torch.Tensor]:
    """One update on the same tokens: with their gold tags, or as transfer tokens with a one-hot teacher on these tags."""
    model = TinyModel()
    optimizer = torch.optim.SGD(model.parameters(), lr=0.1)
    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda _: 1.0)
    labels = torch.randint(0, 7, (3, 9), generator=torch.Generator().manual_seed(8))
    labels[:, 0] = labels[:, -1] = IGNORE
    tensors = {"input_ids": torch.arange(27).view(3, 9) % 20, "attention_mask": (labels != IGNORE).long(), "labels": labels}
    if as_transfer:
        teacher = torch.nn.functional.one_hot(labels.clamp(min=0), 7).float()
        teacher[labels == IGNORE] = 0
        tensors |= {"labels": torch.where(labels == IGNORE, IGNORE, NO_GOLD), "teacher": teacher, "open_tags": torch.zeros((3, 7), dtype=torch.bool)}
    return train_step(model, optimizer, scheduler, tensors, torch.device("cpu")), model.embed.weight.detach().clone()


def test_a_step_on_a_one_hot_teacher_is_the_step_on_the_gold_tags():
    (hard_loss, hard_weights), (soft_loss, soft_weights) = step(False), step(True)
    assert math.isfinite(hard_loss) and soft_loss == pytest.approx(hard_loss, rel=1e-6)
    assert torch.allclose(hard_weights, soft_weights, atol=1e-7)


# --- a run ---

def name_docs(n: int) -> list[Doc]:
    """Fully labelled documents with a name and no company."""
    names = ["Ana Diaz", "Bo Li", "Carla Rossi"]
    return [full_doc(f"own{i}", text=f"the report of {names[i % 3]} is late again", spans=(train.Span(14, 14 + len(names[i % 3]), "PERSON_NAME"),)) for i in range(n)]


def test_the_two_options_go_together_and_a_repeated_id_is_an_error(tiny_run):
    write_jsonl(tiny_run / "names.jsonl", name_docs(16))
    write_jsonl(tiny_run / "same_ids.jsonl", [text_only(doc) for doc in name_docs(2)])
    write_teacher(tiny_run / "same_ids.npz", name_docs(2), char_tokenizer(), random_rows(name_docs(2), char_tokenizer()))
    base = {"--train": tiny_run / "names.jsonl"}
    with pytest.raises(ValueError, match="go together"):
        train.train(train.parse_args(run_args(tiny_run, "only_transfer", **base, **{"--transfer": tiny_run / "same_ids.jsonl"})))
    with pytest.raises(ValueError, match="go together"):
        train.train(train.parse_args(run_args(tiny_run, "only_teacher", **base, **{"--soft-targets": tiny_run / "same_ids.npz"})))
    with pytest.raises(ValueError, match="repeat a document id"):
        train.train(train.parse_args(run_args(tiny_run, "same_ids", **base, **{"--transfer": tiny_run / "same_ids.jsonl", "--soft-targets": tiny_run / "same_ids.npz"})))


def test_a_run_learns_from_the_teacher_a_class_that_no_training_document_has(tiny_run):
    write_jsonl(tiny_run / "names.jsonl", name_docs(16))
    companies = company_docs(32, 2, "tr", None)  # with spans, for the teacher rows only
    write_jsonl(tiny_run / "transfer.jsonl", [text_only(doc) for doc in companies])
    write_teacher(tiny_run / "teacher.npz", companies, char_tokenizer(), gold_rows(companies, char_tokenizer()))
    changes = {"--train": tiny_run / "names.jsonl", "--epochs": 6, "--lr": 1e-2}
    train.train(train.parse_args(run_args(tiny_run, "with_transfer", **changes, **{"--transfer": tiny_run / "transfer.jsonl", "--soft-targets": tiny_run / "teacher.npz"})))
    train.train(train.parse_args(run_args(tiny_run, "names_only", **changes)))

    run, plain = (json.loads((tiny_run / name / "run.json").read_text()) for name in ("with_transfer", "names_only"))
    assert (run["train_docs"], run["val_docs"]) == (plain["train_docs"], plain["val_docs"]) == (12, 4)  # no transfer document is held out or counted as a training document
    assert run["transfer_docs"] == 32 and run["transfer_windows"] > 32 and run["train_windows"] == plain["train_windows"] + run["transfer_windows"]
    assert run["spans_per_class"]["ORGANIZATION"] == 0 and list(run["soft_targets_sha256"]) == [str(tiny_run / "teacher.npz")]
    assert "transfer_docs" not in plain and plain["args"]["transfer"] == [] and plain["args"]["soft_targets"] == []
    losses = [json.loads(line) for line in (tiny_run / "with_transfer" / "metrics.jsonl").read_text().splitlines()]
    assert all(math.isfinite(row["loss"]) for row in losses if "loss" in row)
    # no training document has a company: the model finds it only when the teacher shows it on the transfer text
    assert company_score(tiny_run / "with_transfer") > 0.9 > 0.1 > company_score(tiny_run / "names_only")
