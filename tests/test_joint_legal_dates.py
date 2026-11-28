"""Joint tests of package legal-dates (build round 5, wave 3): what the citations, the two document types of case law and the event
dates show once the other packages of the wave are in place (rule C10). They may be red in the wave; the lead runs them at the gate.

Needs: rules-2 (date_shapes: the code rule for the dates of a text), writer (closed_patterns), doc-lists (the document lists and the
table checks of tests/test_taxonomy.py). No network, no model call.
"""

import random
import re
from collections import Counter

import pytest

from piily.synth import date_shapes, makers, taxonomy, train_sheets, wide_sheets, wide_write
from piily.synth.makers import Context, Person

EU_LAW = ("GB", "IE", "FR", "BE", "ES", "DE", "AT", "IT", "PT")
LANGUAGE = {country: lang for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
TEST_FLOOR = 0.03  # of the sheets of a language: the two document types of case law in a plan of 50 sheets (their floor is 1%)


def citations(country: str, count: int = 200) -> list:
    rng, pools = random.Random(f"joint citations {country}"), train_sheets.load_pools()[country]
    person = Person("Ada", "Moss", "F", wide_sheets.DATE_START.replace(year=1980), pools["place"][0])
    context = Context(LANGUAGE[country], country, "prose", person, pools, wide_sheets.DATE_START, document_type="legal_case_law_opinion")
    return [makers.make("case_citation", rng, context) for _ in range(count)]


@pytest.fixture(scope="module")
def sheets() -> list:
    floors = taxonomy.DOCUMENT_FLOORS
    taxonomy.DOCUMENT_FLOORS = {**floors, "legal_case_law_opinion": TEST_FLOOR, "legal_citation_rows": TEST_FLOOR}
    try:
        return wide_sheets.build_sheets("joint_legal_dates", 50, 23)  # 300 sheets (rule C6)
    finally:
        taxonomy.DOCUMENT_FLOORS = floors


@pytest.mark.parametrize("country", EU_LAW)
def test_the_code_rule_for_dates_finds_no_date_in_a_citation(country):
    """The annotator pass labels a full date in digits by its shape (date_shapes.CODE_DATE, owner rules-2). A citation writes its date
    with the month in words, and its case number ("12/77"), its ECLI code and its paragraph number are no date: the code rule finds
    nothing in the string, so no piece of the sheet gets a second span."""
    for made in citations(country):
        assert made.parts[0].label_class == "DATE" and not list(date_shapes.CODE_DATE.finditer(made.text)), (country, made.text)


@pytest.mark.parametrize("country", EU_LAW)
def test_no_closed_pattern_takes_a_piece_of_a_citation(country):
    """closed_patterns.hits (package writer) finds a closed value that stands outside every span. A citation holds a case number, an
    ECLI code and a paragraph number: none of them is a booking reference, a medical code or a loan number."""
    from piily.synth import closed_patterns
    for made in citations(country, 100):
        assert not closed_patterns.hits(f"See {made.text}.", []), (country, made.text)


def test_a_small_plan_holds_both_document_types_of_case_law(sheets):
    """Done-when of the package: a plan of 300 sheets with a test floor holds sheets of both new document types, in each language; every
    sheet passes the check of the writer side, an opinion holds 4 to 10 citations, and the dates of the plan are counted."""
    held = Counter((sheet.document_type, sheet.lang) for sheet in sheets if sheet.document_type in ("legal_case_law_opinion", "legal_citation_rows"))
    assert all(held[document_id, lang] >= 1 for document_id in ("legal_case_law_opinion", "legal_citation_rows") for lang in taxonomy.LANGUAGE_COUNTRIES), held
    for sheet in sheets:
        wide_write.check_sheet(sheet)
        cited = sum(1 for value in sheet.values if value.entity_type == "case_citation")
        assert cited <= 10 and (sheet.document_type != "legal_case_law_opinion" or cited >= 4), (sheet.id, cited)
        assert sheet.country in EU_LAW or not cited, sheet.id
    report = wide_sheets.plan(sheets, 50)["dates"]
    assert report["date_values_before_2010"] >= 10 and report["dates_before_1980_not_of_birth"] >= 3, report


def test_the_table_checks_of_the_taxonomy_hold_for_the_new_ids():
    """The tables of the taxonomy name the citation and the two document types (the checks of tests/test_taxonomy.py, owner doc-lists,
    run on the whole tables at the gate)."""
    assert taxonomy.ENTITY["case_citation"].label_class == "CASE_NUMBER" and taxonomy.status("case_citation") == "shape_only"
    for document_id in ("legal_case_law_opinion", "legal_citation_rows"):
        document = taxonomy.DOCUMENT[document_id]
        assert document.domain == "legal" and taxonomy.DOCUMENT_FLOORS[document_id] == 0.01 and "case_citation" in taxonomy.CORE_TYPES[document_id]
        assert taxonomy.SCENE[document_id].main_person and set(document.countries) == set(EU_LAW)
    assert "legal_case_law_opinion" in taxonomy.LONG_DOCUMENT_TYPES and "legal_citation_rows" not in taxonomy.LONG_DOCUMENT_TYPES
    listing = {document.id for document in taxonomy.DOCUMENT_TYPES if "case_citation" in document.entity_types}
    assert listing == {"legal_case_law_opinion", "legal_citation_rows", "legal_judgment", "legal_pleading", "media_court_report"}


def test_the_writer_of_an_opinion_reads_about_the_short_form_of_a_cited_case():
    """Review of gate G3 (decision D40, J1; spec task 1): the notes told the short form of a cited case ("In Bidar, the Court") in one
    sentence with label talk, and wide_write.writer_notes drops such a sentence: the writer never read it. The name of a test set and
    words about spans stood in the prompt. The sentence about the short form is one of its own now."""
    shown = wide_write.writer_notes(taxonomy.DOCUMENT["legal_case_law_opinion"].notes)
    assert "A later paragraph names one or two of the cited cases by the name of the party alone" in shown
    assert "Each citation of the sheet is copied as it stands." in shown and "Footnote rows at the end" in shown
    assert not re.search(r"MAPA|span|label|ECLI", shown), shown
    assert "MAPA" not in taxonomy.DOCUMENT["legal_citation_rows"].notes and not re.search(r"MAPA|span", wide_write.writer_notes(taxonomy.DOCUMENT["legal_citation_rows"].notes))
