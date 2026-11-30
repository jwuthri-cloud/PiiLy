"""A PiiLy model from a local folder (written by piily.train, exported by piily.export_onnx).

    PIILY_MODEL_DIR=<folder> PYTHONPATH=src python -m piily.eval predict piily_local piily_test
    PIILY_MODEL_DIR=<folder> PIILY_POLICY=default PYTHONPATH=src python -m piily.eval predict piily_local piily_test_v2

The name of the folder is the name of the model: piily.eval writes it, with the policy, into the path and the
content of the prediction and score files.

The folder holds model.onnx, tokenizer.json and config.json. config.json gives:
    id2label                                  the BIO tags of the model (21 for the label space v0, 113 for v1, 141 for v2)
    piily_label_space                         "v0", "v1" or "v2" (see piily.policy); another value is an error
    piily_policies                            mask policy name -> its classes ("legacy", "default", "all"; a v2 model
                                              also has the presets of piily.policy.PRESETS, such as "gdpr_art9")
    piily_threshold                           picked on the validation documents by piily.train
    piily_max_tokens, piily_overlap_tokens    the window settings the model was trained with

Decision (the same in piily.train validation and in piily.export_onnx): the detector computes the softmax of the
logits itself. For each token, P(mask) is the summed probability of all B- and I- tags of the classes of the
policy. A token is masked when P(mask) > piily_threshold, also when its top tag is "O" or a class outside the
policy. The label of a masked token is the class of the policy with the highest probability. Neighbouring masked
tokens with the same label form one span; a span ends where the label changes (mask_spans). A span then grows
to whole words, and the pieces of one key or token become one span (whole_words). With the policy
"legacy" a v1 or v2 model gives v0 labels (policy.to_legacy with the label space of the model): the classes with
the same v0 label count together, so the classes that v2 split from one v1 class still mask as one.
A policy that holds the default policy and more classes ("all", or the preset "hipaa_safe_harbor" of a v2 model)
keeps the decisions of the default policy: a token that the default policy masks takes the class that the default
policy gives it. So "all" masks what "default" masks, with the same labels, and more.
PIILY_POLICY names the policy; without it the policy is "legacy", the one that scores the old test sets.
piily.eval refuses a policy that does not fit the label space of the data set (policy.check_policy).
A folder without piily_threshold is an error: there is no threshold in the code.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from ..policy import LABEL_SPACES, V0, to_legacy
from ..types import Span
from .onnx_token_classifier import OnnxTokenClassifier, TokenClassifierSpec, mask_spans, softmax, split_tag, whole_words

NAME = "piily_local"
ENV, POLICY_ENV = "PIILY_MODEL_DIR", "PIILY_POLICY"
EVAL_POLICY = "legacy"  # the policy of load() when PIILY_POLICY is not set
MODEL_FILE, TOKENIZER_FILE, CONFIG_FILE = "model.onnx", "tokenizer.json", "config.json"
INPUT_NAMES = ["input_ids", "attention_mask"]
CONFIG_KEYS = ("id2label", "piily_label_space", "piily_policies", "piily_max_tokens", "piily_overlap_tokens")

TokenScores = tuple[list[tuple[int, int]], np.ndarray | None]  # the character offsets of the tokens, and (tokens x classes) probabilities


class Session(Protocol):
    """The part of onnxruntime.InferenceSession that OnnxTokenClassifier uses."""

    def run(self, output_names: None, feeds: dict[str, np.ndarray]) -> list[np.ndarray]: ...


def read_config(folder: Path) -> dict:
    """config.json of a model folder. A folder written before the mask policies (no label space, no policies) is an error, and so is an unknown label space."""
    config = json.loads((folder / CONFIG_FILE).read_text())
    if missing := [key for key in CONFIG_KEYS if key not in config]:
        raise ValueError(f"{folder / CONFIG_FILE} has no {missing}: train the model again with this version of piily.train")
    if config["piily_label_space"] not in LABEL_SPACES:
        raise ValueError(f"{folder / CONFIG_FILE}: unknown label space {config['piily_label_space']!r}: this version of piily knows {LABEL_SPACES}")
    return config


def model_threshold(config: dict) -> float:
    """The mask threshold of the model. There is no default: a config without one is an error."""
    if "piily_threshold" not in config:
        raise ValueError("the model config has no piily_threshold: piily.train writes it with the kept epoch")
    return config["piily_threshold"]


def policy_membership(config: dict, policy: str) -> tuple[list[str], np.ndarray]:
    """The classes of one mask policy of the model, and the (tags x classes) matrix that is 1 where the tag is a B- or I- tag of the class."""
    if policy not in config["piily_policies"]:
        raise ValueError(f"unknown mask policy {policy!r}: the model has {sorted(config['piily_policies'])}")
    classes = config["piily_policies"][policy]
    entities = [split_tag(config["id2label"][str(index)])[1] for index in range(len(config["id2label"]))]
    if missing := sorted(set(classes) - set(entities)):
        raise ValueError(f"the mask policy {policy!r} holds classes without a tag in the model: {missing}")
    return classes, np.array([[entity == name for name in classes] for entity in entities], dtype=np.float32)


class LocalTokenClassifier(OnnxTokenClassifier):
    """OnnxTokenClassifier that reads tokenizer.json and config.json from a folder, not from the hub, and masks by policy.

    `session` runs the model: an ONNX Runtime session here, the PyTorch model in
    piily.train, so validation during training goes through the same windows and the same decision as inference.
    `threshold` is None in piily.train, where the model has none yet: it calls token_scores() and spans().
    """

    def __init__(self, folder: Path, session: Session, policy: str, threshold: float | None, batch_size: int = 8) -> None:
        config = read_config(folder)
        self.spec = TokenClassifierSpec(
            name=NAME, repo=str(folder), revision="local",
            model_file=MODEL_FILE, tokenizer_file=TOKENIZER_FILE, config_file=CONFIG_FILE,
            label_map={},  # not used: the labels come from the mask policy
            max_tokens=config["piily_max_tokens"], overlap_tokens=config["piily_overlap_tokens"],
        )
        self.name = NAME
        self.folder = Path(os.path.abspath(folder))  # a symbolic link keeps its own name
        self.model_name = self.folder.name
        self.policy = policy
        self.label_space = config["piily_label_space"]
        self.batch_size = batch_size
        self.threshold = threshold
        classes, self.membership = policy_membership(config, policy)
        default = set(policy_membership(config, "default")[0])
        self.first = np.array([name in default for name in classes]) if default < set(classes) else None  # see mask_spans
        # "legacy" gives v0 labels: a v0 model has them as its classes, a model of another label space maps each class
        self.labels = [to_legacy(name, self.label_space) for name in classes] if policy == "legacy" and self.label_space != V0 else classes

        self.tokenizer = Tokenizer.from_file(str(folder / TOKENIZER_FILE))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        self.pad_id = config.get("pad_token_id")  # the same rule as OnnxTokenClassifier
        if self.pad_id is None:
            self.pad_id = next((i for i in map(self.tokenizer.token_to_id, ("<pad>", "[PAD]")) if i is not None), None)
        if self.pad_id is None:
            raise ValueError(f"{folder}: no pad_token_id in {CONFIG_FILE} and no <pad> or [PAD] token in {TOKENIZER_FILE}")
        bare = self.tokenizer.encode("a", add_special_tokens=False).ids
        full = self.tokenizer.encode("a", add_special_tokens=True).ids
        at = next(i for i in range(len(full)) if full[i:i + len(bare)] == bare)
        self.prefix, self.suffix = full[:at], full[at + len(bare):]
        self.window_size = self.spec.max_tokens - len(self.prefix) - len(self.suffix)

        self.session = session
        self.input_names = INPUT_NAMES

    def _run(self, batch: list[list[int]]) -> np.ndarray:
        """The probability of each class of the policy for each window of content tokens, shape (len(batch), longest window, classes)."""
        return softmax(self._logits(batch)) @ self.membership

    def token_scores(self, texts: list[str]) -> list[TokenScores]:
        """Per text: the offsets of its tokens and the probability of each class of the policy for each token (None for a text without tokens)."""
        return self._merged(texts)

    def spans(self, text: str, offsets: list[tuple[int, int]], class_probabilities: np.ndarray | None, threshold: float) -> list[Span]:
        """The masked spans of one text at this threshold, from its token_scores(): whole words (whole_words)."""
        if class_probabilities is None:
            return []
        return [Span(*span) for span in whole_words(text, mask_spans(text, offsets, class_probabilities, self.labels, threshold, self.first))]

    def detect(self, texts: list[str]) -> list[list[Span]]:
        if self.threshold is None:
            raise RuntimeError("this tagger has no threshold: use token_scores() and spans()")
        return [self.spans(text, *scores, self.threshold) for text, scores in zip(texts, self.token_scores(texts), strict=True)]


def load(threads: int = 4) -> LocalTokenClassifier:
    folder = os.environ.get(ENV)
    if not folder:
        raise RuntimeError(f"set {ENV} to a folder with {MODEL_FILE}, {TOKENIZER_FILE} and {CONFIG_FILE} (see piily.export_onnx)")
    threshold = model_threshold(read_config(Path(folder)))
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(Path(folder) / MODEL_FILE), options, providers=["CPUExecutionProvider"])
    return LocalTokenClassifier(Path(folder), session, os.environ.get(POLICY_ENV, EVAL_POLICY), threshold)
