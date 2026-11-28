"""Joint tests of package annotator-rules (build round 5, wave 2). They need files of other packages or of wave 1, so the lead runs them at
the gate (rule C10): the real kind code (wide_kinds, frozen in this wave), wide_remap.v1_sheets, the pilot set data/synth/wide_pilot4, the
entity types that pools-health and makers-codes add to taxonomy.py, and the bank message tables of records-bank. No test calls a model."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from piily.synth import taxonomy, wide_kinds, wide_remap
from piily.synth import wide_annotate as w
from piily.synth.makers import registry_finance
from piily.types import Span

PILOT = Path(__file__).parents[1] / "data" / "synth" / "wide_pilot4"
HEAD_STAMP_DOCUMENTS = ("wide_pilot4-de-000037", "wide_pilot4-fr-000041", "wide_pilot4-pt-000000")  # rejected in round 4: "sheet date inside a longer time stamp"
USAGE = {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 9000, "output_tokens": 40}


def no_span_model(monkeypatch) -> list[str]:
    """Make w.ask answer every step with no span: each candidate of the prompt gets NONE. Return the list that collects the prompts."""
    prompts: list[str] = []

    def ask(client, prompt, schema, effort, max_tokens):
        prompts.append(prompt)
        if schema is w.SCHEMA:
            return {"candidates": [{"number": int(number), "class": "NONE"} for number in re.findall(r"⟦\?(\d+)\|", prompt)], "spans": []}, dict(USAGE)
        return {"wrong": [], "missed": []}, dict(USAGE)

    monkeypatch.setattr(w, "ask", ask)
    return prompts


@pytest.mark.parametrize("doc_id", HEAD_STAMP_DOCUMENTS)
def test_a_chat_of_wide_pilot4_with_the_sheet_day_in_its_head_stamps_is_not_rejected_and_each_head_is_one_time_stamp(doc_id, monkeypatch):
    """Task 1 of the package on the three real documents, with the real kind code: the pass replaces every sheet DATE inside a head stamp by
    the whole stamp (TIMESTAMP, datetime_timestamp), and wide_write.generate takes the sheet spans of `dropped` out."""
    row = next(row for row in map(json.loads, (PILOT / "generated.jsonl").open()) if row["id"] == doc_id)
    sheet = next(sheet for sheet in wide_remap.v1_sheets(PILOT / "sheets.jsonl") if sheet.id == doc_id)
    assert row["status"] == "rejected" and row["reason"].startswith("sheet date inside a longer time stamp")
    text = row["text"]
    of_sheet = [Span(span["start"], span["end"], taxonomy.ENTITY[kind].label_class) for span, kind in zip(row["spans"], row["span_types"], strict=True)]
    prompts = no_span_model(monkeypatch)
    monkeypatch.setattr(w.wide_kind_model, "model_kinds", lambda *arguments: pytest.fail("code types every date: no kind call"))
    result = w.annotate(None, sheet, text, of_sheet)
    heads = [(match.start(1), match.end(1)) for match in re.finditer(r"^\[([^\]\n]+)\]", text, re.MULTILINE)]
    assert len(heads) >= 10 and len(prompts) == 2
    stamps = {(span.start, span.end): (span.label, kind) for span, kind in result.types.items()}
    assert all(stamps.get(head) == ("TIMESTAMP", "datetime_timestamp") for head in heads)  # every head line has the whole stamp as one span
    in_a_head = [span for span in of_sheet if span.label == "DATE" and any(start <= span.start and span.end <= end for start, end in heads)]
    assert len(in_a_head) == len(heads) and result.dropped == in_a_head
    kept = [span for span in of_sheet if span not in result.dropped]
    final = sorted([*kept, *result.types])
    assert all(one.end <= other.start for one, other in zip(final, final[1:]))  # what generate keeps: no two spans overlap
    assert Counter(span.label for span in result.types)["TIMESTAMP"] == len(heads)


def test_the_real_kind_code_gives_a_bank_message_date_the_class_date():
    text = ":20:STMT260318\n:60F:C260317EUR1234,56\n:61:2603180318D250,00NTRFNONREF//B26031800017\n:62F:C260318EUR984,56"
    sheet = next(iter(wide_remap.v1_sheets(PILOT / "sheets.jsonl")))
    dates = w.date_spans(sheet, text, [])
    assert [text[span.start:span.end] for span in dates] == ["260317", "260318", "260318"]
    for span in dates:
        assert taxonomy.ENTITY[wide_kinds.code_kind(text, span, "fixed_width")].label_class == "DATE"


@pytest.mark.xfail(strict=True, reason="backlog of annotator-rules: wide_kinds.HOLDS_FULL_DAY (frozen in wave 2, answer A3) has no YYMMDD shape, so a bank "
                                       "message date gets the type date_partial; the class DATE is right")
def test_the_real_kind_code_types_a_bank_message_date_as_a_full_date():
    text = ":60F:C260317EUR1234,56"
    assert wide_kinds.code_kind(text, Span(6, 12, "DATE"), "fixed_width") == "date_event"


# Entity types that other packages of wave 2 add for the kinds that the rules of this package name -> the find family that the rule gives.
NEW_KINDS = {
    "family_history_condition": "HEALTH", "sick_leave_or_work_incapacity": "HEALTH", "disability_degree_or_care_level": "HEALTH",
    "administrative_health_status": "HEALTH", "care_directive_or_donor_status": "HEALTH", "blood_type": "HEALTH", "tobacco_use": "HEALTH",
    "alcohol_use": "HEALTH", "drug_use": "HEALTH", "self_help_group_membership": "HEALTH", "religious_membership": "RELIGION",
}


@pytest.mark.parametrize("entity_type, family", sorted(NEW_KINDS.items()))
def test_the_family_that_a_rule_gives_a_new_kind_is_the_family_of_its_entity_type(entity_type, family):
    """pools-health and makers-codes add these entity types (blood_type: makers-codes). The find prompt prints them with their class."""
    label_class = taxonomy.ENTITY[entity_type].label_class
    assert w.FAMILY[label_class] == family and (label_class not in w.ANNOTATED or f"  - {taxonomy.ENTITY[entity_type].name}: " in w.SYSTEM)


def test_no_entity_type_of_the_taxonomy_shows_a_case_that_a_rule_forbids():
    """The class texts and the rules are one prompt: an example of an entity type must not be a no-span case of a rule."""
    for entity_type in taxonomy.ENTITY_TYPES:
        if entity_type.label_class in w.ANNOTATED:
            for form in entity_type.formats:
                assert not re.search(r"\[(?:yes|no|none|oui|non|ja|nein|sí|si|não|nao)\]", form, re.IGNORECASE), (entity_type.id, form)  # a bare yes or no is never a span


# The tags of a SWIFT message that hold a YYMMDD date, by document type of records-bank (decision D40 B3), each with a line of its format.
# records-bank gives the MT940 no DATE tag in registry_finance.FILE_TAGS on purpose: the writer writes the date of a statement tag as
# YYMMDD and code labels it. So this test names the tags itself (gate of wave 2: the lookup in FILE_TAGS found no tag and failed).
DATE_TAGS = {
    "banking_swift_mt103": {":32A:": ":32A:260317EUR250,00"},
    "banking_mt940_statement": {":60F:": ":60F:C260317EUR250,00", ":61:": ":61:2603170317D250,00NTRFNONREF", ":62F:": ":62F:C260317EUR250,00"},
}


@pytest.mark.parametrize("document_type, tag", [(document_type, tag) for document_type, tags in DATE_TAGS.items() for tag in tags])
def test_code_reads_the_date_of_every_date_tag_of_a_swift_message_of_records_bank(document_type, tag):
    """date_shapes.BANK_DATE reads the YYMMDD date after each date tag of the two SWIFT document types of records-bank, with the date glued
    to the tag and with one space after the tag (wide_r2_6k-fr-000180 writes ':32A: 260317CHF1250,00')."""
    assert document_type in taxonomy.DOCUMENT and document_type in registry_finance.FILE_TAGS
    sheet = next(iter(wide_remap.v1_sheets(PILOT / "sheets.jsonl")))
    line = DATE_TAGS[document_type][tag]
    for written in (line, line.replace(tag, tag + " ")):
        assert [written[span.start:span.end] for span in w.date_spans(sheet, written, [])] == ["260317"], written


# A code of a coding system without a mark, as the rule of the find prompt shows it (fix round of wave 2) -> its line in a document.
UNMARKED_CODES = [
    ("ICD-10 [F32.1]", "ICD-10 F32.1"), ("CIM-10 : [J45.0]", "CIM-10 : J45.0"), ("Código CIE-10 adicional: [E66.9]", "Código CIE-10 adicional: E66.9"),
    ("OPS [5-511.11]", "OPS 5-511.11"), ("ATC: [C09AA05]", "ATC: C09AA05"), ("CID-10 [I10]", "CID-10 I10"),
]


@pytest.mark.parametrize("case, line", UNMARKED_CODES)
def test_the_real_kind_code_gives_each_code_case_of_the_rule_the_closed_class(case, line):
    """The rule asks the model for a HEALTH span on a code without a mark. The frozen kind code must type each case of the rule as a code,
    so that wide_write.generate rejects the new document (decision D33.3)."""
    code = re.search(r"\[([^\]]+)\]", case).group(1)
    assert case in w.SYSTEM and case.replace("[", "").replace("]", "") == line
    span = Span(line.index(code), line.index(code) + len(code), "HEALTH")
    assert taxonomy.ENTITY[wide_kinds.code_kind(line, span, "prose")].label_class == "MEDICAL_CODE"


def test_the_amount_candidates_of_the_stored_mt103_documents_have_the_ends_of_their_stored_amount_spans():
    """The 14 ':32A:' lines of train_wide_r2r3_v2s2 as the fix round found them: the stored AMOUNT span after the date is the currency code
    with the number ('CHF1250,00'). The candidate of code has the same ends, with and without a space after the tag."""
    for line, amount in ((":32A: 260317CHF1250,00", "CHF1250,00"), (":32A:231215CHF1250,00", "CHF1250,00"), (":32A:240731AUD1850,00", "AUD1850,00"),
                         (":32A:230222BRL1500,00", "BRL1500,00"), (":32A:250217CHF4820,50", "CHF4820,50")):
        sheet = next(iter(wide_remap.v1_sheets(PILOT / "sheets.jsonl")))
        dated = w.date_spans(sheet, line, [])
        assert [line[span.start:span.end] for span in w.candidates(line, dated)] == [amount] and len(dated) == 1


def test_the_bai2_file_of_records_bank_is_a_document_type_and_code_reads_its_dates():
    assert "banking_bai2_file" in taxonomy.DOCUMENT
    text = "01,0004,12345,260317,1249,1,,,2/\n02,12345,0004,1,260316,2359,USD,2/\n03,0975312468,USD,010,500000,,,/\n16,165,1500000,V,260318,,REF/\n49,2010000,4/"
    sheet = next(iter(wide_remap.v1_sheets(PILOT / "sheets.jsonl")))
    assert [text[span.start:span.end] for span in w.date_spans(sheet, text, [])] == ["260317", "260316", "260318"]
