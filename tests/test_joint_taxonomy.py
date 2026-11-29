"""Joint tests of package taxonomy (build round 5): what the class texts and the entity types of label space v2 promise, checked on the
code of the other packages of wave 1 (gen-names, annotator-core, remap, kinds). They may be red inside the wave; the lead runs them at
gate G1. No network."""

import re

import pytest

from piily.synth import taxonomy

ANNOTATED = [label_class.name for label_class in taxonomy.CLASSES if label_class.completion == "annotated"]
NEW_HEALTH_TYPES = ("tobacco_use", "alcohol_use", "drug_use", "substance_use_treatment", "addiction_or_dependence", "psychotherapy_or_psychiatric_care",
                    "self_harm_or_suicidality")


def spans_of(entity_id: str) -> list[str]:
    return [span for form in taxonomy.ENTITY[entity_id].formats for span in taxonomy.spans_of(form)]


def test_the_generator_imports_with_the_v2_taxonomy():
    """The import checks of the sheet builder, the writer and the annotator pass read the class list (package gen-names, annotator-core)."""
    import piily.synth.makers  # noqa: F401
    import piily.synth.wide_annotate  # noqa: F401
    import piily.synth.wide_post  # noqa: F401
    import piily.synth.wide_sheets  # noqa: F401
    import piily.synth.wide_write  # noqa: F401


def test_the_annotator_finds_by_family_and_labels_the_27_annotated_classes():
    from piily.synth import wide_annotate

    assert list(wide_annotate.ANNOTATED) == ANNOTATED and len(ANNOTATED) == 27
    families = list(dict.fromkeys(taxonomy.family(name) for name in ANNOTATED))
    assert sorted(wide_annotate.FIND_CLASSES) == sorted(families) and len(families) == 18


def test_the_find_prompt_has_its_pinned_hash():
    """The pin of the find prompt. Its text is built from taxonomy.py (the class texts, the module text, the names, notes, formats
    and examples of the entity types of the annotated classes), so an edit there can move it without a word. This hash is the find
    prompt of the final step before the run (lead decision of 2026-11-28, items 1 to 8). No gate has measured it yet: the paired gate
    on the 300 pilot-5 documents measures it after the freeze. A prompt with another hash needs that gate again, and then this line
    takes the new hash."""
    import hashlib

    from piily.synth import wide_annotate

    assert hashlib.sha256(wide_annotate.SYSTEM.encode()).hexdigest()[:12] == "a8baac68e932", len(wide_annotate.SYSTEM)


def test_the_kind_step_can_give_every_annotated_class_and_every_new_type():
    """SUBSTANCE_USE has annotator types only: a span of it exists only when the kind step offers its types."""
    from piily.synth import wide_kind_model, wide_kinds

    offered = {kind for kinds in wide_kind_model.KIND_TYPES.values() for kind in kinds}
    assert set(NEW_HEALTH_TYPES) <= set(wide_kind_model.KIND_TYPES["HEALTH"])
    by_model = {taxonomy.ENTITY[kind].label_class for kind in offered}
    by_code = {"TIMESTAMP", "DATE", taxonomy.ENTITY[wide_kinds.ONE_TYPE["AMOUNT"]].label_class, "REGION_OR_COUNTRY", "PLACE_OF_BIRTH"}  # rules a to d of the code step
    assert set(ANNOTATED) <= by_model | by_code, sorted(set(ANNOTATED) - by_model - by_code)


@pytest.mark.parametrize("term", ["depression", "anxiety disorder", "bipolar disorder", "schizophrenia", "eating disorder", "dementia", "ADHD",
                                  "autism spectrum disorder", "dyslexia", "burnout", *spans_of("psychotherapy_or_psychiatric_care"),
                                  *spans_of("self_harm_or_suicidality"), *spans_of("mental_health_condition")])
def test_the_fixed_list_of_the_kind_step_holds_the_terms_of_the_class_text(term):
    from piily.synth import wide_kinds

    assert wide_kinds.is_mental_health_term(term)


@pytest.mark.parametrize("term", ["Alzheimer's disease", "Parkinson's disease", "insomnia", "stressed", "type 2 diabetes", *spans_of("addiction_or_dependence"),
                                  *spans_of("therapy_or_care_service")])
def test_the_fixed_list_of_the_kind_step_leaves_out_what_the_class_text_puts_elsewhere(term):
    from piily.synth import wide_kinds

    assert not wide_kinds.is_mental_health_term(term)


def test_the_gazetteer_types_the_examples_of_the_place_classes():
    from piily.synth import gazetteer

    for area in spans_of("supranational_area"):
        assert gazetteer.kind(area) == "supranational_area", area
    assert gazetteer.kind("Deutschland") == "country" and gazetteer.kind("Ohio") == "region_or_state"
    for tie in ("Berlin", "Genève", "New York", "Luxembourg"):  # a name that is a town and a region is LOCATION unless the text marks the region
        assert gazetteer.kind(tie) is None, tie
    assert gazetteer.kind("Lyon") is None


def test_code_types_a_date_as_the_class_texts_say():
    from piily.synth import wide_kinds

    for stamp in ("2025-03-04T10:22:01Z", "11-29 09:14:02.113", "20220227101500", "3 Mar 2026 09:14:02 +0100", "9/23/26, 8:58 PM", "15/01/2023, 21.28 h",
                  *spans_of("datetime_timestamp")):
        assert stamp in taxonomy.CLASS["TIMESTAMP"].definition or stamp in spans_of("datetime_timestamp")
        assert wide_kinds.date_kind(stamp) == "datetime_timestamp", stamp
    for date in ("24/11/2026", "24 novembre 2026", "2026-11-24", "30/09/2024"):  # no clock time inside the span: DATE
        assert taxonomy.ENTITY[wide_kinds.date_kind(date)].label_class == "DATE", date
    assert wide_kinds.date_kind("mars 2024") == "date_partial"


# ---------- batch 5 (after pilot 5): the texts of package taxonomy on the code of the other packages ----------

def test_the_writer_reads_the_header_and_the_bank_reference_sentences_of_a_swift_message():
    """Items M1 and M2: the writer gets the notes of a document type without the sentences that speak about labels (wide_write.writer_notes).
    The two new sentences reach the writer whole, and the old words on '//' are gone."""
    from test_taxonomy import ONE_BANK_REFERENCE_NOTE, SWIFT_HEADER_NOTE

    from piily.synth import wide_write

    for document_id in ("banking_swift_mt103", "banking_mt940_statement"):
        assert wide_write.writer_notes(taxonomy.DOCUMENT[document_id].notes).startswith(f"{SWIFT_HEADER_NOTE} Tagged fields"), document_id
    statement = wide_write.writer_notes(taxonomy.DOCUMENT["banking_mt940_statement"].notes)
    assert ONE_BANK_REFERENCE_NOTE in statement and "then // and the reference of the bank" not in statement


def test_the_find_prompt_shows_no_criminal_record_example_with_another_end():
    """Item M5, with package annotator (the rules of the find prompt). The find prompt prints the class text, the format examples and rule
    (2) of the sensitive classes of taxonomy.py, and its own rules: no part shows a record status as one span with its negation or with
    its field."""
    from piily.synth import wide_annotate

    for old in ("[sin antecedentes penales]", "[casier judiciaire : néant]", "[no convictions]", "[keine Vorstrafen]", "[Vorstrafen: keine]",
                "[nessun precedente penale]", "[Antecedentes penales: ninguno]", "also the status 'no convictions'"):
        assert old not in wide_annotate.SYSTEM, old
    assert "sin [antecedentes penales]" in wide_annotate.SYSTEM and "[casier judiciaire] : néant" in wide_annotate.SYSTEM
    assert "One end rule for every record statement, stated or denied" in wide_annotate.SYSTEM


def test_the_find_prompt_names_a_denied_conviction_only_with_the_span_on_its_term():
    """Item M5 (review of batch 5): the find prompt prints rule (2) of the sensitive classes. Its list of denied facts held 'no
    convictions' beside 'the span is the term or the status phrase'. The words stand once now, in the exception for a criminal record."""
    from piily.synth import wide_annotate

    places = [wide_annotate.SYSTEM[found.start():found.start() + 40] for found in re.finditer("no convictions", wide_annotate.SYSTEM)]
    assert places == ["no convictions: the span is convictions;"]


def test_the_class_text_of_a_job_follows_the_rule_of_the_find_prompt_for_a_job_noun_before_a_name():
    """Item M6, with package annotator: the rule of the find prompt and the class text of OCCUPATION, which the find prompt prints, give the
    same example and the same short titles."""
    from piily.synth import wide_annotate

    assert "der [Generalanwalt] Jonas Brandt" in wide_annotate.SYSTEM  # the rule of package annotator
    # the class text (item 8 of the final step added the heading in capitals and the full list of the short titles)
    assert "written in full right before a name, also in a heading in capitals (der Generalanwalt Jonas Brandt; OPINION OF ADVOCATE GENERAL BELL)" in wide_annotate.SYSTEM
    assert "a short title or a form of address before a name (Dr., Prof., Me, Ing., Avv., Herr, Mme, Sr.)" in wide_annotate.SYSTEM
    assert "A short title or a form of address before a name is none (Dr., Prof., Me, Ing.," in wide_annotate.SYSTEM


def test_the_class_texts_of_batch_5_stand_in_the_find_prompt():
    """Items S1 and S12: MEDICAL_TEST_RESULT, LOCATION and REGION_OR_COUNTRY are annotated classes, so their class texts are a part of the
    find prompt (its hash moves by design)."""
    from piily.synth import wide_annotate

    assert "the cue word stays outside the span (blood type [A+]; Blutgruppe: [0 negativ])" in wide_annotate.SYSTEM
    assert "the province code of an Italian address: Rimini;RN;47921" in wide_annotate.SYSTEM and "(RN in 47921 Rimini RN): the slot decides" in wide_annotate.SYSTEM


def test_the_maker_gives_the_province_code_in_the_region_slot_the_class_of_the_slot():
    """Item S12, conflict 3, with package makers. The class texts say that a letter code in the region slot of an address is
    REGION_OR_COUNTRY, also the province code of an Italian address. The maker (makers/contact.py, _region_slot_type) gives the code
    the code type of the slot, in place of district_or_county, class LOCATION (decision 12 of gate G3, which item S12 replaces)."""
    from collections import Counter

    from test_makers_contact import draw

    from piily.synth.makers import common

    slots = Counter()
    for context, made in draw("address_structured_syntax", "IT", "form", seed=12, count=60):
        province = common.home(context).place["region"]
        slots.update((part.entity_type, part.label_class) for part in made.parts if made.text[part.start:part.end].upper() == province)
    assert set(slots) == {("region_or_country_code_in_address_field", "REGION_OR_COUNTRY")} and sum(slots.values()) >= 30, slots


def test_the_new_sentences_of_the_swift_notes_bring_no_look_alike_kind():
    """Items M1 and M2, with package sheets: the sheet builder reads the notes of a document type to choose its kinds of look-alike
    (wide_sheets.LOOKALIKE_WORDS). The sentence of the design note for M1 held 'header' and 'block': an MT103 then took the user-agent
    string, the Base64 block and the block number of a blockchain as look-alikes. With the sentences that stand in the notes, each of
    the two document types fits the same kinds as without them."""
    from test_taxonomy import (
        FOP_NOTE,
        ONE_BANK_REFERENCE_NOTE,
        OWNER_REFERENCE_NOTE,
        SWIFT_HEADER_NOTE,
    )

    from piily.synth import wide_sheets

    def kinds(document_id: str, notes: str) -> set[str]:
        text = f"{taxonomy.DOCUMENT[document_id].name} {notes} {taxonomy.SCENE[document_id].topic}".lower()
        return {name for name, words in wide_sheets.LOOKALIKE_WORDS.items() if words.search(text)}

    for document_id in ("banking_swift_mt103", "banking_mt940_statement"):
        notes = taxonomy.DOCUMENT[document_id].notes
        assert SWIFT_HEADER_NOTE in notes
        without = notes.replace(SWIFT_HEADER_NOTE, "").replace(ONE_BANK_REFERENCE_NOTE, "").replace(OWNER_REFERENCE_NOTE, "")
        assert kinds(document_id, notes) == kinds(document_id, without), (document_id, kinds(document_id, notes) - kinds(document_id, without))
    # item 5 of the final step: the sentence on the FOP line of a reservation dump
    reservation = taxonomy.DOCUMENT["travel_pnr_dump"].notes
    assert FOP_NOTE in reservation and kinds("travel_pnr_dump", reservation) == kinds("travel_pnr_dump", reservation.replace(FOP_NOTE, ""))


def test_the_format_of_an_italian_postal_code_with_its_town_gives_the_province_code_the_class_of_the_class_text():
    """Item S12, conflict 3, with package pools (makers/pooled.py, _digit_postcode). The class text of POSTAL_CODE says of '24121 Bergamo BG':
    REGION_OR_COUNTRY on the province code. The format of postal_code_it said 'town and province are LOCATION'. The maker holds the same
    words (the registry compares them at import), so one script changed both files."""
    forms = [taxonomy.description_of(form) for form in taxonomy.ENTITY["postal_code_it"].formats]
    assert "with its town (town and province are LOCATION)" not in forms
    assert "with its town (the town is LOCATION, the province code is REGION_OR_COUNTRY)" in forms


# ---------- final step (after pilot 5b): the texts of package taxonomy on the code of the other packages ----------

def test_the_note_on_the_owner_reference_reaches_the_writer_and_no_note_is_a_part_of_the_find_prompt():
    """Item 4. The writer gets the two sentences on the references of a :61: line whole (wide_write.writer_notes drops the sentences that
    speak about labels). The annotator gets the name of a document type only (wide_annotate.head_of), and the find prompt is built from
    the module text, the class texts and the entity types of the annotated classes: no note of a document type is a part of it, so
    this item does not move its hash."""
    from test_taxonomy import ONE_BANK_REFERENCE_NOTE, OWNER_REFERENCE_NOTE

    from piily.synth import wide_annotate, wide_write

    statement = wide_write.writer_notes(taxonomy.DOCUMENT["banking_mt940_statement"].notes)
    assert f":62F: closing balance. {ONE_BANK_REFERENCE_NOTE} {OWNER_REFERENCE_NOTE}" in statement and "ends after its own reference" not in statement
    for document_id in ("banking_mt940_statement", "travel_pnr_dump"):  # the two notes that the final step changed
        for sentence in wide_write.SENTENCE_END.split(taxonomy.DOCUMENT[document_id].notes):
            assert sentence not in wide_annotate.SYSTEM and sentence not in wide_write.WRITER_SYSTEM, sentence


def test_the_note_on_the_fop_line_reaches_the_writer_and_names_the_format_of_the_maker():
    """Item 5, with packages makers and writer. The writer gets both sentences of the notes of a reservation dump. The words 'form of
    payment' of the note are the words of the format that the maker draws on such a sheet only (makers/registry_finance.py,
    FOP_CARD_FORMAT), and the cue of that value is the tag of the line that the note names."""
    from test_taxonomy import FOP_NOTE

    from piily.synth import wide_write
    from piily.synth.makers import registry_finance

    assert wide_write.writer_notes(taxonomy.DOCUMENT["travel_pnr_dump"].notes) == f"Cryptic numbered lines: SSR DOCS, CTCE, CTCM, FOP. {FOP_NOTE}"
    assert registry_finance.FOP_CARD_FORMAT == "form of payment of a reservation" and "the form of payment of the sheet" in FOP_NOTE
    assert registry_finance.FOP_CARD_FORMAT in {taxonomy.description_of(form) for form in taxonomy.ENTITY["payment_card_number"].formats}
    assert registry_finance.SYNTAX_TAGS["PNR"]["payment_card_number"] == {registry_finance.FOP_CARD_FORMAT: ("FOP",)}


def test_the_find_prompt_has_one_rule_for_a_title_before_a_name_at_its_three_places():
    """Item 8, P1, with package annotator (the OCCUPATION rule of the find prompt). The class text of OCCUPATION, the look-alike line of
    the job title ('No label: ...') and the rule give the same two lists: the short titles and forms of address, and the three titles
    that have no label in full. The old look-alike line 'a title before a name', without 'short', is gone."""
    from test_taxonomy import FULL_TITLES, SHORT_TITLES

    from piily.synth import wide_annotate

    assert wide_annotate.SYSTEM.count(SHORT_TITLES) == 3 and wide_annotate.SYSTEM.count(FULL_TITLES) == 3
    assert wide_annotate.SYSTEM.count("(Dr., Prof., Me, Ing.") == 3  # no shorter list
    assert "; a title before a name" not in wide_annotate.SYSTEM and "No label: a title before a name" not in wide_annotate.SYSTEM
    assert (f"; a short title or a form of address before a name {SHORT_TITLES}, and {FULL_TITLES} in full (le docteur Lefèvre); job titles in an "
            "advert") in wide_annotate.SYSTEM  # the look-alike line as the find prompt prints it
    assert "also in a heading in capitals (der Generalanwalt Jonas Brandt; OPINION OF ADVOCATE GENERAL BELL)" in wide_annotate.SYSTEM


def test_the_find_prompt_holds_the_exception_for_a_licence_field_and_the_court_of_a_citation():
    """Item 8, way a and P5. The class texts of CRIMINAL_RECORD and ORGANIZATION are a part of the find prompt (its hash moves by design).
    The half sentence of the class text shows two of the field examples of the rule of the find prompt, with the same ends."""
    from test_taxonomy import COURT_OF_A_CITATION, LICENCE_FIELD

    from piily.synth import wide_annotate

    assert LICENCE_FIELD in wide_annotate.SYSTEM and COURT_OF_A_CITATION in wide_annotate.SYSTEM
    for example in ("[Punkte in Flensburg: 5]", "[Permis de conduire : suspendu 6 mois]"):
        assert wide_annotate.SYSTEM.count(example) >= 2, example  # the class text and the rule
    assert "a field of licence points or of a driving ban with a count or a length" in "".join(wide_annotate.SHARPENED_RULES)
