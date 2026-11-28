"""Score predicted spans against gold spans.

All character counts use letters and digits only. White space and punctuation are not
counted, so a comma left visible inside a masked address is not a miss. Predictions are
label-agnostic: a character is masked or it is not. Gold spans with an OPTIONAL label
are a neutral zone (see policy).

    miss rate        share of MUST_MASK characters left unmasked           (privacy)
    over-mask rate   share of ordinary characters that were masked         (usefulness)
    span recall      share of MUST_MASK spans fully masked / touched at all
    span precision   share of predicted spans that touch a MUST_MASK span
    clean flagged    share of documents without MUST_MASK spans that got a mask

A v1 or v2 gold document (the 56 or the 70 classes, see policy) is scored over the default policy of its label
space: the classes of policy.policies(space)["default"] take the place of the MUST_MASK labels in every rate above,
the other classes are the neutral zone, and a predicted span is a mask when policy.masked_spans(.., space) keeps
it. Per class and per tier it also gets the recall of EVERY class, counted against all predicted spans, whatever
their label: for a class outside the default policy this needs predictions that hold such spans (the "all" policy
of a PiiLy model). The default policies of v1 and v2 differ (v2 also masks BANK_ROUTING_CODE and COMPANY_ID), so
rates of a v1 set and of a v2 set are not comparable.
A v0 gold document is scored as before.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from .policy import LABEL_SPACES, V0, classes, label_space, masked_spans, policies
from .types import Doc, Span

MUST_LABELS = {space: frozenset(policies(space)["default"]) for space in LABEL_SPACES}  # per label space of the gold documents: the labels that must be masked


@dataclass
class Counts:
    docs: int = 0
    must_chars: int = 0
    missed_chars: int = 0
    ordinary_chars: int = 0
    overmasked_chars: int = 0
    gold_spans: int = 0
    gold_spans_full: int = 0
    gold_spans_touched: int = 0
    pred_spans_hit: int = 0
    pred_spans_false: int = 0
    clean_docs: int = 0
    clean_docs_flagged: int = 0

    def add(self, other: "Counts") -> None:
        for name in vars(self):
            setattr(self, name, getattr(self, name) + getattr(other, name))

    def rates(self) -> dict[str, float | None]:
        def ratio(part: int, whole: int) -> float | None:
            return part / whole if whole else None

        return {
            "miss_rate": ratio(self.missed_chars, self.must_chars),
            "overmask_rate": ratio(self.overmasked_chars, self.ordinary_chars),
            "span_recall_full": ratio(self.gold_spans_full, self.gold_spans),
            "span_recall_touched": ratio(self.gold_spans_touched, self.gold_spans),
            "span_precision": ratio(self.pred_spans_hit, self.pred_spans_hit + self.pred_spans_false),
            "clean_flagged_rate": ratio(self.clean_docs_flagged, self.clean_docs),
        }


@dataclass
class DocScore:
    total: Counts
    by_label: dict[str, Counts] = field(default_factory=dict)  # gold-side counts only; v0: MUST_MASK labels, v1 and v2: every class


def _mask(length: int, spans: list[Span]) -> np.ndarray:
    mask = np.zeros(length, dtype=bool)
    for span in spans:
        mask[span.start:span.end] = True
    return mask


def _add_span(counts: Counts, span: Span, visible: np.ndarray, covered: np.ndarray) -> tuple[int, int]:
    """Count one gold span. Returns the number of its characters and how many of them are covered."""
    n_chars, n_covered = int(visible[span.start:span.end].sum()), int(covered[span.start:span.end].sum())
    counts.gold_spans += 1
    counts.gold_spans_full += n_covered == n_chars
    counts.gold_spans_touched += n_covered > 0
    return n_chars, n_covered


def score_doc(doc: Doc, predicted: list[Span]) -> DocScore:
    text = doc.text
    space = label_space(doc)
    must_labels = MUST_LABELS[space]
    visible = np.fromiter((ch.isalnum() for ch in text), dtype=bool, count=len(text))
    gold_must = [span for span in doc.spans if span.label in must_labels]
    gold_optional = [span for span in doc.spans if span.label not in must_labels]
    found = _mask(len(text), predicted) & visible  # v1 and v2 only: every predicted span, for the recall of each class
    predicted = masked_spans(predicted, space)

    must = _mask(len(text), gold_must) & visible
    optional = _mask(len(text), gold_optional) & visible & ~must
    pred = _mask(len(text), predicted) & visible
    ordinary = visible & ~must & ~optional

    total = Counts(
        docs=1,
        must_chars=int(must.sum()),
        missed_chars=int((must & ~pred).sum()),
        ordinary_chars=int(ordinary.sum()),
        overmasked_chars=int((pred & ordinary).sum()),
    )
    by_label: dict[str, Counts] = defaultdict(Counts)
    for span in gold_must:
        _add_span(total, span, visible, pred)
    for span in gold_must if space == V0 else doc.spans:
        label = by_label[span.label]
        n_chars, n_covered = _add_span(label, span, visible, pred if space == V0 else found)
        label.must_chars += n_chars
        label.missed_chars += n_chars - n_covered
    for span in predicted:
        if must[span.start:span.end].any():
            total.pred_spans_hit += 1
        elif not optional[span.start:span.end].any():
            total.pred_spans_false += 1
    if not gold_must:
        total.clean_docs = 1
        total.clean_docs_flagged = int((pred & ordinary).any())
    return DocScore(total, dict(by_label))


def bootstrap_interval(scores: list[Counts], rate: str, resamples: int = 1000, seed: int = 0) -> tuple[float, float] | None:
    """95% interval of one rate, resampling documents with replacement."""
    part_name, whole_name = {
        "miss_rate": ("missed_chars", "must_chars"),
        "overmask_rate": ("overmasked_chars", "ordinary_chars"),
    }[rate]
    part = np.array([getattr(s, part_name) for s in scores], dtype=np.float64)
    whole = np.array([getattr(s, whole_name) for s in scores], dtype=np.float64)
    if whole.sum() == 0:
        return None
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(scores), size=(resamples, len(scores)))
    wholes = whole[picks].sum(axis=1)
    values = part[picks].sum(axis=1)[wholes > 0] / wholes[wholes > 0]
    low, high = np.percentile(values, [2.5, 97.5])
    return float(low), float(high)


def _recall(counts: Counts) -> dict:
    """The gold-side numbers of one label, class or tier."""
    rates = counts.rates()
    return {"gold_spans": counts.gold_spans, "must_chars": counts.must_chars,
            **{rate: rates[rate] for rate in ("miss_rate", "span_recall_full", "span_recall_touched")}}


def score_docs(docs: list[Doc], predictions: dict[str, list[Span]]) -> dict:
    """Aggregate scores for one detector on one dataset, overall, per language and per label.

    The documents are of one label space. A v1 or v2 set gives "by_class" and "by_tier" in place of "by_label", and
    "label_space": in them "must_chars" counts the characters of the class or tier, masked by default or not.
    """
    spaces = sorted({label_space(doc) for doc in docs})
    if len(spaces) > 1:
        raise ValueError(f"the documents mix the label spaces {spaces}: score each label space as its own set")
    per_doc: dict[str, list[Counts]] = defaultdict(list)
    by_label: dict[str, Counts] = defaultdict(Counts)
    for doc in docs:
        scored = score_doc(doc, predictions[doc.id])
        per_doc["all"].append(scored.total)
        per_doc[doc.lang].append(scored.total)
        for label, counts in scored.by_label.items():
            by_label[label].add(counts)

    def summary(scores: list[Counts]) -> dict:
        total = Counts()
        for counts in scores:
            total.add(counts)
        return {
            **vars(total),
            **total.rates(),
            "miss_rate_ci95": bootstrap_interval(scores, "miss_rate"),
            "overmask_rate_ci95": bootstrap_interval(scores, "overmask_rate"),
        }

    by_lang = {lang: summary(scores) for lang, scores in sorted(per_doc.items())}
    if spaces in ([], [V0]):
        return {"by_lang": by_lang, "by_label": {label: _recall(counts) for label, counts in sorted(by_label.items())}}
    space, = spaces
    by_tier: dict[str, Counts] = defaultdict(Counts)
    for label, counts in by_label.items():
        by_tier[classes(space)[label].tier].add(counts)
    return {
        "label_space": space,
        "by_lang": by_lang,
        "by_class": {label: _recall(counts) for label, counts in sorted(by_label.items())},
        "by_tier": {tier: _recall(counts) for tier, counts in sorted(by_tier.items())},
    }
