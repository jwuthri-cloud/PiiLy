"""Joint tests of package annotator-rules (build round 5, wave 2). They need files of other packages or of wave 1, so the lead runs them at
the gate (rule C10): the real kind code (wide_kinds, frozen in this wave), wide_remap.v1_sheets, the pilot set data/synth/wide_pilot4, the
entity types that pools-health and makers-codes add to taxonomy.py, and the bank message tables of records-bank. No test calls a model."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from piily.synth import taxonomy, wide_kinds, wide_remap, wide_sheets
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


# ---- batch 5 (pilot 5): joint with package taxonomy (item M5) and with the real kind code (item M4) ----

OTHER_ENDS_OF_A_RECORD = ("[no convictions]", "[sin antecedentes penales]", "[keine Vorstrafen]", "[nessun precedente penale]", "[Eintragungen: keine]",
                          "[Vorstrafen: keine]", "[casier judiciaire : néant]", "[Antecedentes penales: ninguno]")


def test_no_text_of_the_find_prompt_shows_a_record_statement_with_another_end():
    """Item M5 (lead decision D3 of pilot 5, ruling 5 on the design note). The find prompt prints the rules of wide_annotate.py and three texts
    of taxonomy.py: the class text of CRIMINAL_RECORD, the format examples of its entity types, and rule (2) of the sensitive classes. All of
    them follow the one end rule; package taxonomy changes its three texts."""
    for case in OTHER_ENDS_OF_A_RECORD:
        assert case not in w.SYSTEM, case
    assert "also the status 'no convictions'" not in w.SYSTEM
    formats = taxonomy.ENTITY["conviction_or_sentence"].formats
    assert "fr: [casier judiciaire] : néant" in formats and "es: sin [antecedentes penales]" in formats
    sensitive = w.paragraph("Sensitive classes.")
    assert "as one span (Allergies: none)" in sensitive and "casier judiciaire : néant; Vorstrafen: keine; Allergies" not in sensitive
    # the class text and the rule give the same four things that stay outside
    for text in (taxonomy.CLASS["CRIMINAL_RECORD"].definition, next(text for text in w.SHARPENED_RULES if text.startswith("A fact that the text denies"))):
        assert "the negation, the verb" in text and "a field name that is not the term" in text and "previos, anteriores" in text
    # every span case of the class in the prompt: none starts with a negation word, and the only cases that hold a field with its value are the
    # two fields of licence points and of a driving ban that the class text names as the exception since the final step (item 8, way a of item M5)
    cases = [case for line in w.class_text("CRIMINAL_RECORD").splitlines() for case in re.findall(r"\[([^\[\]]+)\]", line)]
    assert len(cases) >= 45 and not [case for case in cases if re.match(r"(?i)(?:no|sin|keine?|aucune?|nessun[oa]?|sem|sans) ", case)]
    assert [case for case in cases if ":" in case] == ["Punkte in Flensburg: 5", "Permis de conduire : suspendu 6 mois"]


def test_the_only_record_fields_with_the_field_name_inside_the_span_are_the_named_exception_of_points_and_a_ban():
    """Item M5, fix round 1. The test above reads the texts of the taxonomy; this one reads the rules of wide_annotate.py. Four cases of the rule
    'CRIMINAL_RECORD is more than a conviction' hold a field name and its value (set in wave 2, probed live there). The one end rule and that rule
    name them as the one exception, so that no field fits two sentences with two ends."""
    denied = next(text for text in w.SHARPENED_RULES if text.startswith("A fact that the text denies"))
    more = next(text for text in w.SHARPENED_RULES if text.startswith("CRIMINAL_RECORD is more than a conviction."))
    fields = [case for case in re.findall(r"\[([^\[\]]+)\]", more) if re.search(r": ?\S", case)]
    assert fields == ["Punkte in Flensburg: 5", "Points retirés : 4", "Fahrerlaubnis: für 9 Monate entzogen", "Permis de conduire : suspendu 6 mois"]
    start = more.index("Points and a ban in a field are one span from the term to its value: [Punkte in Flensburg: 5]")
    end = more.index("Such a field is the one exception to the end rule of a record statement, where a field name stays outside")
    assert start < end and all(start < more.index(f"[{case}]") < end for case in fields)
    # fix round 2: the exception holds only with a count or a length as the value ("Punkte: keine" is a record field with an empty word)
    assert ("The one exception to the end rule is a field of licence points or of a driving ban with a count or a length as its value: it is one span from the "
            "field name to its value") in denied
    assert all(re.search(r"\d", case) for case in fields)
    # in the rule on denied facts a field with its name and its value in one span is a field of a health class, never of a record
    whole = [case for case in re.findall(r"\[([^\[\]]+)\]", denied) if re.search(r": ?\S", case)]
    assert len(whole) == 9 and not [case for case in whole if re.search(r"(?i)record|casier|antecedente|vorstraf|eintrag|precedent|punkte|points|permis|fahrerlaubnis", case)]


@pytest.mark.parametrize("case", [
    "born and raised in regional [Queensland]", "nació y creció en la provincia de [Mendoza]", "geboren und aufgewachsen in [Kassel]", "nasceu e cresceu em [Joinville]",
    "née et élevée à [Roubaix]", "nato e cresciuto a [Bari]",  # final step, item 1: the French and the Italian case have a cue of code too
])
def test_the_real_kind_code_makes_each_birth_place_case_of_the_find_prompt_a_place_of_birth(case):
    """Item M4: the find prompt shows the place after 'born and raised in' as a span; the kind code (wide_kinds, the real one) gives it the
    class PLACE_OF_BIRTH, which the default policy masks. Final step, item 1: the French and the Italian case of the rule ('née et élevée
    à', 'nato e cresciuto a') had no cue of code in batch 5, and the kind call of the model typed them (pilot 5b: 2 birth places without the
    class). Now code types all six cases of the rule."""
    place = re.search(r"\[([^\]]+)\]", case).group(1)
    line = case.replace("[", "").replace("]", "")
    assert case in w.SYSTEM
    span = Span(line.index(place), line.index(place) + len(place), "LOCATION")
    assert taxonomy.ENTITY[wide_kinds.code_kind(line, span, "prose")].label_class == "PLACE_OF_BIRTH"


# ---- final step, item 8: the ONE small text step, with the class texts of package taxonomy and the heading titles of package sheets ----

SHORT_TITLES, TITLES_IN_FULL = "(Dr., Prof., Me, Ing., Avv., Herr, Mme, Sr.)", "Doctor, Professor and Maître"


def test_the_rule_for_a_title_before_a_name_is_the_same_in_its_three_places():
    """Item 8, P1. Before the step the format line said 'No label: a title before a name (Dr., Prof., Me, Ing., Avv.)' without 'short', the
    class text had four short titles and the rule of the annotator had eight and the three titles in full. Now the class text of OCCUPATION,
    the format line of the entity type and the rule hold the same two lists, and a job noun in full before a name is a span in all three."""
    job = next(text for text in w.SHARPENED_RULES if text.startswith("OCCUPATION."))
    in_class_text = w.class_text("OCCUPATION")
    assert w.SYSTEM.count(SHORT_TITLES) == 3 and w.SYSTEM.count(TITLES_IN_FULL) == 3
    assert job.count(SHORT_TITLES) == 1 and job.count(TITLES_IN_FULL) == 1 and in_class_text.count(SHORT_TITLES) == 2 and in_class_text.count(TITLES_IN_FULL) == 2
    assert "a title before a name (Dr., Prof., Me, Ing., Avv.)" not in w.SYSTEM and "(Dr., Prof., Me, Ing.)" not in w.SYSTEM
    # the heading in capitals: a span case of the rule, and the class text names it
    assert "OPINION OF [ADVOCATE GENERAL] BELL" in job and "OPINION OF ADVOCATE GENERAL BELL" in taxonomy.CLASS["OCCUPATION"].definition


@pytest.mark.parametrize("lang", sorted(wide_sheets.HEADING_TITLES))
def test_the_heading_cases_of_the_rule_show_the_job_noun_that_the_sheet_labels(lang):
    """Items 6 and 8: the sheet gives the heading of a case-law opinion with an OCCUPATION piece on the job noun of its title (package sheets).
    The rule of the annotator shows a heading of each language with the same noun as the span, and the form of address outside."""
    job = next(text for text in w.SHARPENED_RULES if text.startswith("OCCUPATION."))
    sentence = job[job.index("The same holds in a heading in capitals"):job.index("A short title or a form of address before a name is none")]
    spans = re.findall(r"\[([^\[\]]+)\]", sentence)
    parts = [title.rpartition(" ") for title in wide_sheets.HEADING_TITLES[lang]]  # the title of a man and of a woman
    nouns = {noun if last in wide_sheets.HEADING_ADDRESSES else f"{noun}{space}{last}" for noun, space, last in parts}
    assert len(spans) == 6 and len(set(spans) & nouns) == 1, (lang, spans, nouns)
    assert not [address for address in wide_sheets.HEADING_ADDRESSES if any(address in span.split() for span in spans)]


def test_the_class_text_of_a_criminal_record_shows_a_field_of_points_or_of_a_ban_as_one_span_like_the_rule():
    """Item 8, the half sentence for way a of item M5 (package taxonomy): the class text said only that the field name stays outside; the
    rule on CRIMINAL_RECORD shows a field of licence points or of a driving ban as one span with its field name. Both now show it."""
    more = next(text for text in w.SHARPENED_RULES if text.startswith("CRIMINAL_RECORD is more than a conviction."))
    definition = taxonomy.CLASS["CRIMINAL_RECORD"].definition
    for case in ("[Punkte in Flensburg: 5]", "[Permis de conduire : suspendu 6 mois]"):
        assert case in more and case in definition, case
    assert "one span with its field name" in definition


def test_the_new_sentences_on_a_test_and_on_a_specialty_say_what_the_class_text_of_a_procedure_says():
    """Item 8, P3: the class text of MEDICAL_PROCEDURE (package taxonomy; not changed in the step) names 'a test named without a value' and
    'the specialty that treats the person' as spans. The two new sentences of the rule sharpen these words (a group word for tests; the
    specialty in the name of a visit) and show no case that the class text or its entity types deny."""
    health = next(text for text in w.SHARPENED_RULES if text.startswith("HEALTH in a text about one patient."))
    definition = taxonomy.CLASS["MEDICAL_PROCEDURE"].definition
    assert "A group word for tests is a test name too" in health and "an examination or a test named without a value" in definition
    assert "The specialty that a visit names is a span" in health and "the specialty that treats the person" in definition
    health_classes = w.class_text("HEALTH")  # the classes of the family with their entity types
    assert "seen by [oncology]" in health_classes  # the specialty alone is a span case of an entity type of the class
    no_label = " ".join(re.findall(r"No label: [^\n]*", health_classes))
    assert "a clinic price list" in no_label
    for word in ("serology", "pruebas", "Estudios", "pediatria", "Nierenwerte", "glycémie", "Control renal"):
        assert word not in no_label, word
