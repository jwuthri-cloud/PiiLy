"""Tests of the kind step of the model that need no network: the kind table, the prompt, the checks of an answer, the command."""

import json
from collections import Counter
from types import SimpleNamespace

import pytest

from piily.synth import wide_annotate, wide_kinds
from piily.synth import wide_kind_model as k
from piily.synth.write import LANGUAGES, Rejected
from piily.types import Doc, Span, write_jsonl

USAGE = {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 4000, "output_tokens": 20}
HEAD = "Language: German\nKind of document: Hospital discharge summary"
TEXT = "Patientin: Ida Rau. Befund: Fieber, Metformin 850 mg zweimal täglich. Wohnort: Graz."


def span_of(text: str, value: str, label: str) -> Span:
    start = text.index(value)
    return Span(start, start + len(value), label)


NAME = span_of(TEXT, "Ida Rau", "PERSON_NAME")
FEVER, DOSE, TOWN = span_of(TEXT, "Fieber", "HEALTH"), span_of(TEXT, "Metformin 850 mg zweimal täglich", "HEALTH"), span_of(TEXT, "Graz", "LOCATION")
GOOD = {"kinds": [{"number": 1, "type": "symptom_or_clinical_finding"}, {"number": 2, "type": "medication_dose"}, {"number": 3, "type": "city"}]}


def kinds(*types: str) -> dict:
    """An answer that gives these types to the spans 1, 2, ..."""
    return {"kinds": [{"number": number, "type": kind} for number, kind in enumerate(types, 1)]}


def answers(monkeypatch, *replies: dict | None) -> list[dict]:
    """Make k.ask give these replies in turn. Return the list that collects the calls (prompt, max_tokens)."""
    calls: list[dict] = []
    queue = list(replies)

    def ask(client, prompt, max_tokens):
        calls.append({"prompt": prompt, "max_tokens": max_tokens})
        return queue.pop(0), dict(USAGE)

    monkeypatch.setattr(k, "ask", ask)
    return calls


# ---- the kind table ---------------------------------------------------------------------------------

def test_the_table_has_every_find_family_but_the_two_that_code_types_alone():
    assert set(k.KIND_TYPES) == {
        "AGE", "GENDER", "NATIONALITY", "MARITAL_STATUS", "OCCUPATION", "EDUCATION", "INCOME", "PHYSICAL_DESCRIPTION", "ETHNICITY", "RELIGION",
        "POLITICAL_OR_UNION", "SEXUAL_ORIENTATION", "HEALTH", "CRIMINAL_RECORD", "ORGANIZATION", "LOCATION",
    }
    assert "DATE" not in k.KIND_TYPES and "AMOUNT" not in k.KIND_TYPES  # wide_kinds.code_kind types every date and every amount
    every = [kind for types in k.KIND_TYPES.values() for kind in types]
    assert len(every) == len(set(every)) == 78


def test_the_table_holds_the_eight_types_of_round_5():
    assert {"tobacco_use", "alcohol_use", "drug_use", "substance_use_treatment", "addiction_or_dependence", "psychotherapy_or_psychiatric_care",
            "self_harm_or_suicidality"} <= set(k.KIND_TYPES["HEALTH"])
    assert "supranational_area" in k.KIND_TYPES["LOCATION"]
    assert len(k.KIND_TYPES["HEALTH"]) == 24 and len(k.KIND_TYPES["LOCATION"]) == 7


def test_the_classes_of_the_two_split_families_and_their_general_types():
    general = {name: next(iter(types)) for classes in k.KINDS.values() for name, (_, types) in classes.items()}
    assert list(k.KINDS["HEALTH"]) == ["HEALTH_CONDITION", "MEDICATION", "MEDICAL_PROCEDURE", "MEDICAL_TEST_RESULT", "GENETIC_DATA", "MENTAL_HEALTH",
                                       "SUBSTANCE_USE", "MEDICAL_CODE"]
    assert list(k.KINDS["LOCATION"]) == ["LOCATION", "REGION_OR_COUNTRY", "PLACE_OF_BIRTH"]
    assert general["HEALTH_CONDITION"] == "diagnosis_or_condition" and general["MEDICATION"] == "medication_name"
    assert general["MEDICAL_PROCEDURE"] == "procedure_or_surgery" and general["MENTAL_HEALTH"] == "mental_health_condition"
    assert general["LOCATION"] == "city" and general["REGION_OR_COUNTRY"] == "country" and general["ORGANIZATION"] == "company_name"
    for family, classes in k.KINDS.items():  # a family that was not split has one class with its own name
        if family not in ("HEALTH", "LOCATION"):
            assert list(classes) == [family]
    assert k.KIND_CLASS["medication_dose"] == "MEDICATION" and k.KIND_CLASS["supranational_area"] == "REGION_OR_COUNTRY"
    assert set(k.KIND_CLASS) == {kind for types in k.KIND_TYPES.values() for kind in types}


# ---- the prompt -------------------------------------------------------------------------------------

def test_the_prompt_holds_every_class_every_type_and_every_rule():
    for family, classes in k.KINDS.items():
        assert f"\nFamily {family}\n" in k.SYSTEM
        for name, (line, types) in classes.items():
            assert f"  {name}: {line}\n" in k.SYSTEM
            for kind, text in types.items():
                assert f"    - {kind}: {text}\n" in k.SYSTEM
    for rule in k.RULES:
        assert f"- {rule}\n" in k.SYSTEM
    assert k.SYSTEM.index("\nFAMILIES, CLASSES AND TYPES\n") < k.SYSTEM.index("\nRULES\n") < k.SYSTEM.index("\nDOCUMENT AND ANSWER\n")
    assert "⟦7:HEALTH|" in k.SYSTEM


def test_the_prompt_holds_the_rules_of_the_health_family_in_their_order():
    rules = k.SYSTEM[k.SYSTEM.index("\nRULES\n"):]
    order = ["only a code", "the allergen", "a drug name", "a measured value: a laboratory", "holds a gene", "states use of tobacco, alcohol or drugs",
             "names a condition of the MENTAL_HEALTH list", "an act of care", "Every other health fact"]
    places = [rules.index(words) for words in order]
    assert places == sorted(places)
    for words in ("also when the allergen is a drug", "Methadone, buprenorphine and nicotine patches by name are medication_name", "dementia", "burnout", "insomnia"):
        assert words in k.SYSTEM


def test_the_prompt_prints_the_mental_health_terms_of_the_six_languages():
    for lang in LANGUAGES:
        assert f"  {lang}: {'; '.join(wide_kinds.MENTAL_HEALTH_TERMS[lang])}\n" in k.SYSTEM


def test_the_prompt_holds_the_rules_of_the_location_family():
    for words in ("Land Berlin", "canton de Genève", "State of New York", "a birth cue in the same sentence", "is city"):
        assert words in k.SYSTEM


def test_the_schema_allows_exactly_the_types_of_the_table():
    entry = k.SCHEMA["properties"]["kinds"]["items"]
    assert entry["properties"]["type"]["enum"] == [kind for types in k.KIND_TYPES.values() for kind in types]
    assert entry["required"] == ["number", "type"] and k.SCHEMA["required"] == ["kinds"]


def test_the_prompt_hash_changes_when_a_rule_line_changes(monkeypatch):
    assert k.PROMPT_SHA == k.prompt_sha(k.system_prompt()) and len(k.PROMPT_SHA) == 64
    monkeypatch.setattr(k, "RULES", (*k.RULES[:-1], k.RULES[-1] + " Also in a list."))
    assert k.prompt_sha(k.system_prompt()) != k.PROMPT_SHA


def test_the_prompt_hash_changes_when_the_table_changes(monkeypatch):
    monkeypatch.setattr(k, "KIND_TYPES", {**k.KIND_TYPES, "AGE": k.KIND_TYPES["AGE"][::-1]})
    assert k.prompt_sha(k.SYSTEM) != k.PROMPT_SHA


def test_ask_sends_the_prompt_of_this_module_with_thinking_and_high_effort():
    sent: dict = {}

    def create(**request):
        sent.update(request)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(GOOD))], stop_reason="end_turn", usage=SimpleNamespace(**USAGE))

    answer, usage = k.ask(SimpleNamespace(messages=SimpleNamespace(create=create)), "the prompt", 9000)
    assert answer == GOOD and usage == USAGE
    assert sent["model"] == "claude-sonnet-5-5" and sent["max_tokens"] == 9000 and sent["thinking"] == {"type": "adaptive"}
    assert sent["system"] == [{"type": "text", "text": k.SYSTEM, "cache_control": {"type": "ephemeral"}}]
    assert sent["system"][0]["text"] != wide_annotate.SYSTEM
    assert sent["output_config"] == {"effort": "high", "format": {"type": "json_schema", "schema": k.SCHEMA}}
    assert sent["messages"] == [{"role": "user", "content": "the prompt"}]


# ---- model_kinds ------------------------------------------------------------------------------------

def test_a_kind_answer_gives_each_span_its_type(monkeypatch):
    calls = answers(monkeypatch, GOOD)
    typed, usage = k.model_kinds(None, HEAD, TEXT, [NAME], [TOWN, FEVER, DOSE])
    assert typed == {FEVER: "symptom_or_clinical_finding", DOSE: "medication_dose", TOWN: "city"}
    assert usage == Counter(USAGE, calls=1) and len(calls) == 1
    assert calls[0]["prompt"] == (
        f"{HEAD}\n\nDOCUMENT\nPatientin: ⟦PERSON_NAME|Ida Rau⟧. Befund: ⟦1:HEALTH|Fieber⟧, ⟦2:HEALTH|Metformin 850 mg zweimal täglich⟧. Wohnort: ⟦3:LOCATION|Graz⟧."
    )


def test_a_mark_at_the_place_of_a_numbered_span_is_shown_once(monkeypatch):
    calls = answers(monkeypatch, GOOD)
    typed, _ = k.model_kinds(None, HEAD, TEXT, [NAME, FEVER, DOSE, TOWN], [FEVER, DOSE, TOWN])
    assert len(typed) == 3 and "⟦HEALTH|" not in calls[0]["prompt"] and calls[0]["prompt"].count("⟦") == 4


def test_a_missing_number_asks_once_more_with_the_reason(monkeypatch):
    calls = answers(monkeypatch, kinds("symptom_or_clinical_finding", "medication_dose"), GOOD)
    typed, usage = k.model_kinds(None, HEAD, TEXT, [NAME], [FEVER, DOSE, TOWN])
    assert typed[TOWN] == "city" and usage["calls"] == 2 and usage["input_tokens"] == 200
    assert "An earlier answer was not usable" not in calls[0]["prompt"]
    assert calls[1]["prompt"] == calls[0]["prompt"] + "\n\nAn earlier answer was not usable: no type for the spans 3. Answer again in full."


def test_two_answers_with_a_missing_number_fail_with_the_usage_of_both_calls(monkeypatch):
    answers(monkeypatch, kinds("symptom_or_clinical_finding"), kinds("symptom_or_clinical_finding", "medication_dose"))
    with pytest.raises(wide_annotate.NotPlaced, match="kinds not placed: no type for the spans 3") as failure:
        k.model_kinds(None, HEAD, TEXT, [NAME], [FEVER, DOSE, TOWN])
    assert failure.value.usage == {**{key: 2 * count for key, count in USAGE.items()}, "calls": 2}


def test_a_type_of_another_family_is_a_problem(monkeypatch):
    calls = answers(monkeypatch, kinds("city", "medication_dose", "city"), GOOD)
    typed, usage = k.model_kinds(None, HEAD, TEXT, [NAME], [FEVER, DOSE, TOWN])
    assert typed[FEVER] == "symptom_or_clinical_finding" and usage["calls"] == 2
    assert "span 1: city is no type of the family HEALTH" in calls[1]["prompt"]


def test_a_number_without_a_span_and_two_types_for_one_span_are_problems(monkeypatch):
    twice = {"kinds": [*GOOD["kinds"], {"number": 3, "type": "district_or_county"}, {"number": 0, "type": "city"}, {"number": 4, "type": "city"}]}
    calls = answers(monkeypatch, twice, GOOD)
    k.model_kinds(None, HEAD, TEXT, [NAME], [FEVER, DOSE, TOWN])
    assert "span 3 has the types city, district_or_county" in calls[1]["prompt"]
    # the reason says how far the numbers go: the model gave numbers to marks that have none (seen on tables and JSON)
    assert "no span has the numbers 0, 4: the numbers of the document go from 1 to 3, and a mark without a number gets no entry" in calls[1]["prompt"]


def test_the_same_type_given_twice_for_a_span_is_no_problem(monkeypatch):
    calls = answers(monkeypatch, {"kinds": [*GOOD["kinds"], GOOD["kinds"][0]]})
    assert len(k.model_kinds(None, HEAD, TEXT, [NAME], [FEVER, DOSE, TOWN])[0]) == 3 and len(calls) == 1


def test_an_answer_that_stopped_at_the_token_limit_is_asked_again(monkeypatch):
    calls = answers(monkeypatch, None, GOOD)
    assert len(k.model_kinds(None, HEAD, TEXT, [NAME], [FEVER, DOSE, TOWN])[0]) == 3
    assert calls[1]["prompt"].endswith(f"An earlier answer was not usable: {wide_annotate.CUT_OFF}. Answer again in full.")
    answers(monkeypatch, None, None)
    with pytest.raises(wide_annotate.NotPlaced, match="token limit"):
        k.model_kinds(None, HEAD, TEXT, [NAME], [FEVER, DOSE, TOWN])


def test_no_span_makes_no_call(monkeypatch):
    calls = answers(monkeypatch)
    assert k.model_kinds(None, HEAD, TEXT, [NAME], []) == ({}, Counter()) and not calls


def test_a_span_of_a_family_that_code_types_alone_is_an_error(monkeypatch):
    answers(monkeypatch, GOOD)
    with pytest.raises(ValueError, match="DATE"):
        k.model_kinds(None, HEAD, "Am 3. Mai in Graz.", [], [Span(3, 9, "DATE"), Span(13, 17, "LOCATION")])


def test_a_text_with_a_mark_character_is_rejected(monkeypatch):
    calls = answers(monkeypatch, GOOD)
    with pytest.raises(Rejected, match="mark character"):
        k.model_kinds(None, HEAD, "Ort: ⟦Graz", [], [Span(6, 10, "LOCATION")])
    assert not calls


# ---- the birth cue of place_of_birth ----------------------------------------------------------------

WITH_CUE = [
    "Frau Rau, geboren am 12. Mai 1975 in Linz, wohnt in Wels.",  # the sentence; the day with its dot ends no sentence
    "M. Roux est né le 3 mars 1980 à Linz. Il vit à Lyon.",
    "She grew up abroad. Linz is where she was born.",
    "Geburtsort: Linz",  # the field
    "Lugar de nacimiento .......... Linz",
    '{"name": "Ida Rau", "birthPlace": "Linz"}',
    "<luogoNascita>Linz</luogoNascita>",
    "Naturalidade\nLinz\nNacionalidade\naustríaca",  # the name of the field in the line above the lone value
    "person:\n  birth:\n    date: 1975-05-12\n    place: Linz\n  home: Wels",  # the key of the field above it
    "name;place of birth;town\nIda Rau;Linz;Wels",  # the header of the column
    "| Nom | Lieu de naissance | Ville |\n|---|---|---|\n| Ida Rau | Linz | Wels |",
    'name,born in,town\n"Rau, Ida",Linz,Wels',
    "Place of Birth:\n| Linz |\nCity:\n| Wels |",  # a form with marks around the lone value
    "Né(e) à:\n[ Linz ]\nTéléphone:\n[ 041 555 01 01 ]",
    "NATURALIDADE (CONCELHO):\n[ Linz ]",
    "Nascita: 07.12.1963\nNaturale di: Linz",  # Italian form of "natural de"
    "LUGAR NAC.: [Linz]",  # the short form of "lugar de nacimiento"
    "Il est natif de la petite ville de Linz.",  # the cues that only wide_kinds had
    "Nativo di un piccolo paese vicino a Linz.",
    "Segun el acta nacio en Linz.",
]
WITHOUT_CUE = [
    "Frau Rau wohnt in Linz.",
    "Born in 1975. Linz has been her home since 2001.",  # the cue stands in another sentence
    "Geburtsort: Wels\nWohnort: Linz",
    "name;place of birth;town\nIda Rau;Wels;Linz",  # the cue stands over another column
    "person:\n  birth:\n    place: Wels\n  home: Linz",
    "Naturalidade\nWels\nResidência\nLinz",
    "Ne pas envoyer à Linz.",  # "ne" without its accent is no cue
    "She celebrated her birthday in Linz.",  # a birthday is no birth
    "Zum Geburtstag fuhr sie nach Linz.",
    "Nac.: austríaca, residente en Linz.",  # "nac." alone is also the nationality
]
# The check is a weak guard (has_birth_cue): these places pass, though the birth word names a date, another place or a key of a
# line above. The model decides them (LOCATION family, step 1); a strict test would refuse right answers of the same forms.
PASSES_THE_WEAK_GUARD = [
    "Geburtsdatum: 12.05.1980, wohnhaft in Linz",
    "Born in Wels in 1975, she moved to Linz in 2001.",
    "Date of birth: 12 May 1980\n  Linz",
    "Naissance : le 3 mars 1980 à Linz",  # right as a place of birth, and without a birth-place cue of wide_kinds
    "Geburtsdatum/-ort: 12.05.1980, Linz",
]


@pytest.mark.parametrize("text", WITH_CUE)
def test_a_place_of_birth_with_a_birth_cue_in_its_sentence_field_or_header_is_taken(text, monkeypatch):
    assert k.has_birth_cue(text, span_of(text, "Linz", "LOCATION"))
    calls = answers(monkeypatch, kinds("place_of_birth"))
    place = span_of(text, "Linz", "LOCATION")
    assert k.model_kinds(None, HEAD, text, [], [place])[0] == {place: "place_of_birth"} and len(calls) == 1


@pytest.mark.parametrize("text", WITHOUT_CUE)
def test_a_place_of_birth_without_a_birth_cue_is_a_problem(text, monkeypatch):
    place = span_of(text, "Linz", "LOCATION")
    assert not k.has_birth_cue(text, place)
    calls = answers(monkeypatch, kinds("place_of_birth"), kinds("city"))
    assert k.model_kinds(None, HEAD, text, [], [place])[0] == {place: "city"}
    assert "span 1: place_of_birth without a birth cue in its sentence, its field or its column header" in calls[1]["prompt"]


@pytest.mark.parametrize("text", PASSES_THE_WEAK_GUARD)
def test_the_birth_cue_is_a_weak_guard_a_birth_word_for_a_date_or_another_place_passes(text):
    assert k.has_birth_cue(text, span_of(text, "Linz", "LOCATION"))


def test_the_check_takes_every_birth_place_cue_of_code():
    """birth_word holds the cue of wide_kinds, so a new cue form of code needs no second entry here."""
    for words in ("native of Linz", "natif de Linz", "native de Linz", "nativo di Linz", "nacio en Linz", "birthCountry", "Geburtskanton", "freguesia de nascimento"):
        assert wide_kinds.BIRTH_PLACE_CUE.search(wide_kinds.KEY_PARTS.sub(" ", words)), words
        assert k.birth_word(words), words
    assert not k.birth_word("gas natural de Bolivia") and not k.birth_word("wohnhaft in Linz")


# ---- the command ------------------------------------------------------------------------------------

def v1_doc(doc_id: str, text: str, *values: tuple[str, str, str]) -> Doc:
    """A v1 document with one span per (value, class, entity type); an empty type is a span of the annotator pass."""
    spans = sorted(span_of(text, value, label) for value, label, _ in values)
    types = {span_of(text, value, label): kind for value, label, kind in values}
    meta = {"label_space": "v1", "span_types": [types[span] for span in spans], "document_type": "health_discharge_summary", "layout": "prose"}
    return Doc(doc_id, "wide_test", "de", text, spans, meta)


DATED = "Am 24.11.2026 zahlte Ida Rau 40,00 EUR."
DOCS = [
    v1_doc("t-0", TEXT, ("Ida Rau", "PERSON_NAME", "person_full_name"), ("Fieber", "HEALTH", ""), ("Metformin 850 mg zweimal täglich", "HEALTH", "medication_dose"),
           ("Graz", "LOCATION", "")),
    v1_doc("t-1", DATED, ("24.11.2026", "DATE", ""), ("Ida Rau", "PERSON_NAME", "person_full_name"), ("40,00 EUR", "AMOUNT", "")),
    v1_doc("t-2", "Diagnose: Asthma. Land: Österreich.", ("Asthma", "HEALTH", ""), ("Österreich", "LOCATION", "")),
]


def code_kind(text: str, span: Span, layout: str) -> str | None:
    """A stand-in for wide_kinds.code_kind: it types the dates, the amounts and one country."""
    if text[span.start:span.end] == "Österreich":
        return "country"
    return {"DATE": "date_event", "AMOUNT": "monetary_amount"}.get(span.label)


@pytest.fixture
def docs_path(tmp_path, monkeypatch):
    monkeypatch.setattr(k.wide_kinds, "code_kind", code_kind)
    path = tmp_path / "v1" / "docs.jsonl"
    write_jsonl(path, DOCS)
    return path


def rows(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_the_command_writes_one_row_per_document_with_the_types_of_the_model_by_span_index(docs_path, tmp_path, monkeypatch):
    calls = answers(monkeypatch, kinds("symptom_or_clinical_finding", "city"), kinds("diagnosis_or_condition"))
    summary = k.run(None, docs_path, tmp_path / "out", workers=1)
    written = {row["id"]: row for row in rows(tmp_path / "out" / "kinds.jsonl")}
    assert list(written) == ["t-0", "t-1", "t-2"]
    assert written["t-0"]["types"] == {"1": "symptom_or_clinical_finding", "3": "city"}  # the indices in the sorted spans; span 2 has its type from the sheet
    assert written["t-2"]["types"] == {"0": "diagnosis_or_condition"}  # the country has its type from code
    assert written["t-0"]["usage"] == {**USAGE, "calls": 1}
    assert all(row["prompt_sha"] == k.PROMPT_SHA and set(row) == {"id", "text_sha256", "prompt_sha", "types", "usage"} for row in written.values())
    assert written["t-0"]["text_sha256"] == k.hashlib.sha256(TEXT.encode()).hexdigest()
    assert calls[0]["prompt"].startswith("Language: German\nKind of document: Hospital discharge summary")
    assert "⟦1:HEALTH|Fieber⟧, ⟦HEALTH|Metformin 850 mg zweimal täglich⟧. Wohnort: ⟦2:LOCATION|Graz⟧" in calls[0]["prompt"]
    assert "⟦1:HEALTH|Asthma⟧. Land: ⟦LOCATION|Österreich⟧" in calls[1]["prompt"]
    assert summary == {"documents": 3, "skipped": 0, "written": 3, "failed": 0, "calls": 2, "typed_by_model": 3,
                       "tokens": {key: 2 * count for key, count in USAGE.items()}}
    assert (tmp_path / "out" / "failed.jsonl").read_text() == ""


def test_the_command_stores_the_text_of_the_prompt_of_its_rows(docs_path, tmp_path, monkeypatch):
    """The kind gate of round 5 ran with a prompt whose text was not kept; a run now keeps the text that its hash stands for."""
    answers(monkeypatch, kinds("symptom_or_clinical_finding", "city"), kinds("diagnosis_or_condition"))
    k.run(None, docs_path, tmp_path / "out", workers=1)
    stored = tmp_path / "out" / f"prompt_{k.PROMPT_SHA[:12]}.txt"
    assert stored.read_text(encoding="utf-8") == k.SYSTEM
    assert {row["prompt_sha"] for row in rows(tmp_path / "out" / "kinds.jsonl")} == {k.prompt_sha(stored.read_text(encoding="utf-8"))}
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["failed.jsonl", "kinds.jsonl", stored.name]


def test_a_document_whose_untyped_spans_are_all_dates_and_amounts_makes_no_call(docs_path, tmp_path, monkeypatch):
    write_jsonl(docs_path, DOCS[1:2])
    calls = answers(monkeypatch)
    k.run(None, docs_path, tmp_path / "out", workers=1)
    assert not calls
    assert rows(tmp_path / "out" / "kinds.jsonl") == [
        {"id": "t-1", "text_sha256": k.hashlib.sha256(DATED.encode()).hexdigest(), "prompt_sha": k.PROMPT_SHA, "types": {}, "usage": {}},
    ]


def test_the_command_is_resumable(docs_path, tmp_path, monkeypatch):
    answers(monkeypatch, kinds("symptom_or_clinical_finding", "city"), kinds("diagnosis_or_condition"))
    k.run(None, docs_path, tmp_path / "out", workers=1)
    first = (tmp_path / "out" / "kinds.jsonl").read_text()
    calls = answers(monkeypatch)
    summary = k.run(None, docs_path, tmp_path / "out", workers=1)
    assert not calls and summary["skipped"] == 3 and summary["written"] == 0 and summary["calls"] == 0
    assert (tmp_path / "out" / "kinds.jsonl").read_text() == first


def test_a_failed_document_goes_to_failed_jsonl_and_is_asked_again_in_the_next_run(docs_path, tmp_path, monkeypatch):
    answers(monkeypatch, kinds("city", "city"), kinds("city", "city"), kinds("diagnosis_or_condition"))
    summary = k.run(None, docs_path, tmp_path / "out", workers=1)
    assert summary["failed"] == 1 and summary["written"] == 2 and summary["calls"] == 3
    assert [row["id"] for row in rows(tmp_path / "out" / "kinds.jsonl")] == ["t-1", "t-2"]
    failed = rows(tmp_path / "out" / "failed.jsonl")
    assert [(row["id"], row["usage"]["calls"]) for row in failed] == [("t-0", 2)]
    assert failed[0]["reason"] == "kinds not placed: span 1: city is no type of the family HEALTH"
    calls = answers(monkeypatch, kinds("symptom_or_clinical_finding", "city"))
    summary = k.run(None, docs_path, tmp_path / "out", workers=1)
    assert len(calls) == 1 and summary == {**summary, "skipped": 2, "written": 1, "failed": 0}
    assert [row["id"] for row in rows(tmp_path / "out" / "kinds.jsonl")] == ["t-1", "t-2", "t-0"]
    assert (tmp_path / "out" / "failed.jsonl").read_text() == ""


def test_a_refusal_of_the_model_is_a_failure_of_its_document(docs_path, tmp_path, monkeypatch):
    def ask(client, prompt, max_tokens):
        raise Rejected("stop_reason refusal")

    monkeypatch.setattr(k, "ask", ask)
    summary = k.run(None, docs_path, tmp_path / "out", workers=2)
    assert summary["failed"] == 2 and summary["written"] == 1
    assert sorted((row["id"], row["reason"]) for row in rows(tmp_path / "out" / "failed.jsonl")) == [("t-0", "stop_reason refusal"), ("t-2", "stop_reason refusal")]


def test_a_date_that_code_does_not_type_is_a_failure_of_its_document(docs_path, tmp_path, monkeypatch):
    monkeypatch.setattr(k.wide_kinds, "code_kind", lambda text, span, layout: None)
    write_jsonl(docs_path, DOCS[1:2])
    calls = answers(monkeypatch)
    summary = k.run(None, docs_path, tmp_path / "out", workers=1)
    assert summary["failed"] == 1 and not calls
    assert rows(tmp_path / "out" / "failed.jsonl")[0]["reason"] == "code gives no type to the DATE span '24.11.2026' and the model types no span of this family"


def test_the_command_ends_with_exit_code_1_while_a_document_failed(docs_path, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(k.anthropic, "Anthropic", lambda max_retries: None)
    arguments = ["wide_kind_model", "--docs", str(docs_path), "--out", str(tmp_path / "out"), "--workers", "1"]
    monkeypatch.setattr(k.sys, "argv", arguments)
    answers(monkeypatch, kinds("city", "city"), kinds("city", "city"), kinds("diagnosis_or_condition"))
    with pytest.raises(SystemExit) as stop:
        k.main()
    assert stop.value.code == 1 and json.loads(capsys.readouterr().out)["failed"] == 1
    answers(monkeypatch, kinds("symptom_or_clinical_finding", "city"))
    k.main()  # no failure: the command ends without an error
    assert json.loads(capsys.readouterr().out)["failed"] == 0


def test_rows_of_another_prompt_in_the_folder_are_an_error(docs_path, tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    (out / "kinds.jsonl").write_text(json.dumps({"id": "t-1", "text_sha256": "", "prompt_sha": "0" * 64, "types": {}, "usage": {}}) + "\n")
    calls = answers(monkeypatch)
    with pytest.raises(ValueError, match="another prompt"):
        k.run(None, docs_path, out, workers=1)
    assert not calls and [path.name for path in out.iterdir()] == ["kinds.jsonl"]  # a refused folder gets no file


def test_a_document_that_is_not_v1_is_an_error(docs_path, tmp_path, monkeypatch):
    doc = v1_doc("t-9", TEXT, ("Fieber", "HEALTH", ""))
    doc.meta["label_space"] = "v2"
    write_jsonl(docs_path, [doc])
    answers(monkeypatch)
    with pytest.raises(ValueError, match="t-9.*v1"):
        k.run(None, docs_path, tmp_path / "out", workers=1)
