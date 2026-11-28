import json
from collections import Counter
from dataclasses import replace

import pytest

from piily import datasets, policy
from piily import eval as ev
from piily.datasets import piily_test_v2
from piily.policy import check_doc, label_space
from piily.types import Doc, Span, read_jsonl, write_jsonl

LANGS = ["de", "en", "es", "fr", "it", "pt"]


def v2_doc(doc_id: str, lang: str, number: int) -> Doc:
    """A v2 document: a mail address and a tax number from the sheet, a company from the annotator pass."""
    mail, tax = f"ana{number}@example.org", f"TX-{1000 + number}"
    text = f"Write to {mail} at Acme about the tax number {tax}."
    spans = [Span(9, 9 + len(mail), "EMAIL"), Span(13 + len(mail), 17 + len(mail), "ORGANIZATION"), Span(len(text) - 1 - len(tax), len(text) - 1, "TAX_ID")]
    meta = {"label_space": "v2", "span_types": ["email_address", "organization_name", "de_steuer_id"], "span_sources": ["sheet", "annotator", "sheet"],
            "annotated_classes": sorted(policy.annotated_classes("v2")), "country": lang.upper()}
    return Doc(id=doc_id, source="wide", lang=lang, text=text, spans=spans, meta=meta)


@pytest.fixture
def frozen(tmp_path, monkeypatch) -> dict[str, Doc]:
    """A temporary frozen v2 set: 8 documents for each language. Returns them by id."""
    docs = [v2_doc(f"{lang}-{number}", lang, number) for lang in LANGS for number in range(8)]
    for doc in docs:
        check_doc(doc)
        assert [doc.text[span.start:span.end] for span in doc.spans][1] == "Acme"
    write_jsonl(tmp_path / "test_v2" / "docs.jsonl", docs)
    monkeypatch.setattr(piily_test_v2, "PATH", tmp_path / "test_v2" / "docs.jsonl")
    return {doc.id: doc for doc in docs}


def test_the_set_is_the_frozen_v2_file():
    assert piily_test_v2.NAME == "piily_test_v2" and piily_test_v2.PATH.parts[-4:] == ("data", "synth", "test_v2", "docs.jsonl")
    assert "piily_test_v2" in ev.plugin_names(datasets) and "piily_test_v1" not in ev.plugin_names(datasets)


def test_build_samples_each_language_and_keeps_the_v2_labels_and_meta(frozen):
    docs = piily_test_v2.build(per_lang=5, seed=0)
    assert Counter(doc.lang for doc in docs) == dict.fromkeys(LANGS, 5) and len({doc.id for doc in docs}) == 30
    for doc in docs:
        source = frozen[doc.id.removeprefix("piily_test_v2-")]
        assert doc.source == "piily_test_v2" and (doc.lang, doc.text, doc.spans, doc.meta) == (source.lang, source.text, source.spans, source.meta)
        assert label_space(doc) == "v2" and all(span.label in policy.classes("v2") for span in doc.spans)
        check_doc(doc)
    assert piily_test_v2.build(per_lang=5, seed=0) == docs  # the sample depends only on the seed
    assert {doc.id for doc in piily_test_v2.build(per_lang=5, seed=1)} != {doc.id for doc in docs}
    assert len(piily_test_v2.build(per_lang=100, seed=0)) == 48  # a language with fewer documents gives all of them


def test_a_document_of_another_label_space_or_without_a_full_annotation_is_an_error(frozen):
    first = next(iter(frozen.values()))
    write_jsonl(piily_test_v2.PATH, [Doc(id="old", source="unit", lang="en", text="Ana Diaz", spans=[Span(0, 8, "PERSON")])])
    with pytest.raises(ValueError, match="old is not a document of the label space v2"):
        piily_test_v2.build(per_lang=5, seed=0)
    v1_meta = {"label_space": "v1", "span_types": [""], "annotated_classes": sorted(policy.annotated_classes("v1"))}
    write_jsonl(piily_test_v2.PATH, [Doc(id="wide1", source="unit", lang="en", text="Ana Diaz", spans=[Span(0, 8, "PERSON_NAME")], meta=v1_meta)])
    with pytest.raises(ValueError, match="wide1 is not a document of the label space v2"):
        piily_test_v2.build(per_lang=5, seed=0)
    write_jsonl(piily_test_v2.PATH, [replace(first, meta={**first.meta, "annotated_classes": sorted(policy.annotated_classes("v2") - {"GENETIC_DATA"})})])
    with pytest.raises(ValueError, match=r"no annotation of the classes \['GENETIC_DATA'\]: a test document must have every annotated class"):
        piily_test_v2.build(per_lang=5, seed=0)
    write_jsonl(piily_test_v2.PATH, [replace(first, meta={**first.meta, "span_sources": ["sheet", "sheet"]})])
    with pytest.raises(ValueError, match="span_sources"):
        piily_test_v2.build(per_lang=5, seed=0)  # check_doc of v2
    piily_test_v2.PATH.unlink()
    with pytest.raises(FileNotFoundError, match="docs.jsonl"):
        piily_test_v2.build(per_lang=5, seed=0)


def test_eval_prepares_predicts_and_scores_the_v2_set(frozen, tmp_path, monkeypatch):
    monkeypatch.setattr(ev, "DATA", tmp_path / "data")
    monkeypatch.setattr(ev, "PREDICTIONS", tmp_path / "predictions")
    monkeypatch.setattr(ev, "SCORES", tmp_path / "eval" / "scores.json")
    ev.prepare("piily_test_v2", per_lang=5, seed=0)
    manifest = json.loads((ev.DATA / "piily_test_v2.manifest.json").read_text())
    assert manifest["dataset"] == "piily_test_v2" and manifest["docs_by_lang"] == dict.fromkeys(LANGS, 5)
    assert manifest["spans_by_label"] == {"EMAIL": 30, "ORGANIZATION": 30, "TAX_ID": 30}
    prepared = list(read_jsonl(ev.DATA / "piily_test_v2.jsonl"))
    assert prepared == piily_test_v2.build(per_lang=5, seed=0)

    ev.predict("regex_rules", "piily_test_v2", threads=1, chunk=32)  # a detector with v0 labels on v2 gold
    ev.score()
    result, = json.loads(ev.SCORES.read_text())
    assert (result["detector"], result["dataset"], result["label_space"]) == ("regex_rules", "piily_test_v2", "v2")
    assert result["by_lang"]["all"]["docs"] == 30 and set(result["by_lang"]) == {"all", *LANGS}
    assert set(result["by_class"]) == {"EMAIL", "ORGANIZATION", "TAX_ID"} and set(result["by_tier"]) == {"direct", "context"}
    assert result["by_class"]["EMAIL"]["span_recall_full"] == 1.0 and result["by_tier"]["direct"]["gold_spans"] == 60  # the mail address and the tax number
