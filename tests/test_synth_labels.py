import pytest

from piily.synth.sheets import Item, Sheet
from piily.synth.train_sheets import NO_CAPITALS
from piily.synth.write import (
    Rejected, check_no_overlap, check_training_text, find_spans, judge, reviewer_prompt, train_reviewer_prompt, unlabelled_variant, without_overlaps,
)
from piily.types import Doc, Span

LETTER = "complaint letter to a company"  # a prose kind of the train profile
TABLE = "filled-in web form shown as labelled fields"  # a structured kind


def sheet(items, context=(), noise="clean", ordinary=(), genre="e-mail", words=50):
    return Sheet(id="s", lang="en", locale="en_GB", genre=genre, register="neutral", noise=noise, words=words,
                 items=list(items), context=list(context), ordinary_words=list(ordinary))


def texts(text, spans):
    return [text[span.start:span.end] for span in spans]


PERSON = Item("PERSON", "person", "Ana Diaz", ["Ana", "Diaz"])
ADDRESS = Item("ADDRESS", "postal address", "12 Mill Road, Flat 3, Leeds LS1 2AB")


def test_find_spans_labels_full_names_then_single_forms():
    text = "Ana Diaz called. Later Ana said Diaz was fine."
    assert texts(text, find_spans(text, sheet([PERSON]))) == ["Ana Diaz", "Ana", "Diaz"]


def test_find_spans_does_not_label_a_value_inside_a_longer_value():
    text = "Login adiaz, mail adiaz@x.io"
    spans = find_spans(text, sheet([Item("USERNAME", "login", "adiaz"), Item("EMAIL", "e-mail", "adiaz@x.io")]))
    assert [(text[s.start:s.end], s.label) for s in spans] == [("adiaz", "USERNAME"), ("adiaz@x.io", "EMAIL")]


def test_find_spans_rejects_a_missing_value():
    with pytest.raises(Rejected):
        find_spans("Nothing here.", sheet([PERSON]))


def test_find_spans_needs_word_boundaries():
    with pytest.raises(Rejected):
        find_spans("Diana Diazepam", sheet([Item("PERSON", "person", "Ana", [])]))


def test_find_spans_labels_a_name_written_with_other_capitals():
    text = "ana diaz signed. Ask Diaz or DIAZ again."
    lower = Item("PERSON", "person", "ana diaz", ["ana", "diaz"])
    assert texts(text, find_spans(text, sheet([lower]))) == ["ana diaz", "Diaz", "DIAZ"]


def test_lower_case_names_match_only_under_the_no_capitals_spelling():
    text = "Ana Diaz opened the ticket. later ana said the fix works, thx diaz"
    assert texts(text, find_spans(text, sheet([PERSON]))) == ["Ana Diaz"]
    assert texts(text, find_spans(text, sheet([PERSON], noise=NO_CAPITALS))) == ["Ana Diaz", "ana", "diaz"]
    with pytest.raises(Rejected):
        find_spans("met up w/ ana diaz", sheet([PERSON]))
    assert texts("met up w/ ana diaz", find_spans("met up w/ ana diaz", sheet([PERSON], noise=NO_CAPITALS))) == ["ana diaz"]


def test_first_name_only_and_surname_only_persons_need_no_full_name():
    text = "thanks Tom, Frau Yilmaz hat angerufen. Tom ruft Frau YILMAZ an."
    people = [Item("PERSON", "person, first name only", "Tom"), Item("PERSON", "person, surname only", "Yilmaz")]
    spans = find_spans(text, sheet(people))
    assert texts(text, spans) == ["Tom", "Yilmaz", "Tom", "YILMAZ"] and {span.label for span in spans} == {"PERSON"}


def test_the_longest_name_form_is_matched_first():
    text = "Amra Mac Donald is in. Ask A. Mac Donald or Mac Donald."
    person = Item("PERSON", "person", "Amra Mac Donald", ["Amra", "Mac Donald", "A. Mac Donald"])
    assert texts(text, find_spans(text, sheet([person]))) == ["Amra Mac Donald", "A. Mac Donald", "Mac Donald"]


def test_an_address_may_run_over_lines_and_the_span_covers_the_line_breaks():
    text = "Ship to:\n  12 Mill Road,\n  Flat 3\n  Leeds LS1 2AB\nThanks"
    with pytest.raises(Rejected):
        find_spans(text, sheet([ADDRESS]))
    (span,) = find_spans(text, sheet([ADDRESS]), address_lines=True)
    assert text[span.start:span.end] == "12 Mill Road,\n  Flat 3\n  Leeds LS1 2AB" and span.label == "ADDRESS"
    one_line = "Ship to 12 Mill Road, Flat 3, Leeds LS1 2AB today"
    assert texts(one_line, find_spans(one_line, sheet([ADDRESS]), address_lines=True)) == [ADDRESS.value]


def test_an_address_is_split_only_at_its_commas():
    with pytest.raises(Rejected):
        find_spans("12 Mill\nRoad, Flat 3, Leeds LS1 2AB", sheet([ADDRESS]), address_lines=True)
    with pytest.raises(Rejected):
        find_spans("12 Mill Road\n\nFlat 3\nLeeds LS1 2AB", sheet([ADDRESS]), address_lines=True)


def test_without_overlaps_keeps_the_longest_span_and_prefers_must_mask_labels():
    nested = [Span(0, 13, "PERSON"), Span(3, 13, "PERSON"), Span(20, 24, "PERSON")]
    assert without_overlaps(nested) == [Span(0, 13, "PERSON"), Span(20, 24, "PERSON")]
    partial = [Span(0, 6, "PHONE"), Span(4, 14, "ID_NUMBER")]
    assert without_overlaps(partial) == [Span(4, 14, "ID_NUMBER")]
    login_in_url = [Span(8, 13, "USERNAME"), Span(0, 20, "URL")]
    assert without_overlaps(login_in_url) == [Span(8, 13, "USERNAME")]


def test_training_spans_of_a_real_case_do_not_overlap():
    text = "Ask Diaz at Diaz Consulting, see https://adiaz.io/adiaz or adiaz."
    items = [PERSON, Item("USERNAME", "login", "adiaz")]
    context = [Item("ORG", "company", "Diaz Consulting"), Item("URL", "web address", "https://adiaz.io/adiaz")]
    with pytest.raises(Rejected):  # the full name is not in the text
        find_spans(text, sheet(items, context))
    spans = find_spans("Ana Diaz. " + text, sheet(items, context))
    doc = Doc(id="d", source="unit", lang="en", text="Ana Diaz. " + text, spans=spans)
    with pytest.raises(ValueError, match="overlap"):
        check_no_overlap(doc)
    doc.spans = without_overlaps(spans)
    check_no_overlap(doc)
    assert [(doc.text[s.start:s.end], s.label) for s in doc.spans] == [
        ("Ana Diaz", "PERSON"), ("Diaz", "PERSON"), ("Diaz", "PERSON"), ("adiaz", "USERNAME"), ("adiaz", "USERNAME"), ("adiaz", "USERNAME")]


def test_unlabelled_variant_finds_other_case_and_missing_accents_outside_spans():
    person = Item("PERSON", "person", "José Traoré", ["José", "Traoré"])
    for text in ["José Traoré wrote. then jose left", "José Traoré wrote. TRAORE left", "José Traoré wrote. Ask josé  traoré"]:
        assert unlabelled_variant(text, sheet([person]), find_spans(text, sheet([person]))) is person
    clean = "José Traoré wrote. José left, see jose.traore@x.io"
    mail = Item("EMAIL", "e-mail", "jose.traore@x.io")
    assert unlabelled_variant(clean, sheet([person, mail]), find_spans(clean, sheet([person, mail]))) is None


def test_unlabelled_variant_ignores_short_values_and_parts_of_words():
    person = Item("PERSON", "person", "Al Rosa", ["Al", "Rosa"])
    text = "Al Rosa signed. al fresco dining, prosa and rosaries"
    assert unlabelled_variant(text, sheet([person]), find_spans(text, sheet([person]))) is None


def test_unlabelled_variant_skips_a_form_that_is_an_ordinary_word_of_the_sheet():
    login = Item("USERNAME", "login", "Baron")
    text = "Login Baron is locked. The job baron runs at night."
    spans = find_spans(text, sheet([login]))
    assert unlabelled_variant(text, sheet([login]), spans) is login
    assert unlabelled_variant(text, sheet([login], ordinary=["baron"]), spans) is None
    assert unlabelled_variant(text, sheet([login], ordinary=["Baron"]), spans) is None


def test_check_training_text_rejects_one_line_texts_short_texts_and_variants():
    prose = " ".join(["word"] * 130)
    with pytest.raises(Rejected, match="no line breaks"):
        check_training_text(prose, sheet([], genre=LETTER, words=120), [])
    check_training_text(prose.replace(" ", "\n", 1), sheet([], genre=LETTER, words=120), [])
    written_out = "Call notes\\nCustomer asked for a copy\\nSent today"  # short, but '\n' stands as two characters
    with pytest.raises(Rejected, match="no line breaks"):
        check_training_text(written_out, sheet([], genre=LETTER, words=80), [])
    check_training_text(written_out + "\nprint('a\\n')", sheet([], genre=LETTER, words=80), [])  # real line breaks: '\n' in code is fine
    with pytest.raises(Rejected, match="too short"):
        check_training_text("only\nthis much", sheet([], genre=LETTER, words=120), [])
    check_training_text("only this much", sheet([], genre=LETTER, words=80), [])  # under 100 words there is no length check
    rows = "\n".join(f"field{number}: x" for number in range(10))
    with pytest.raises(Rejected, match="too short"):
        check_training_text(rows, sheet([], genre=TABLE, words=240), [])  # 30 lines asked
    check_training_text(rows, sheet([], genre=TABLE, words=160), [])  # 20 lines asked
    text = "Ana Diaz called.\nthen ana left"
    with pytest.raises(Rejected, match="unlabelled variant: person"):
        check_training_text(text, sheet([PERSON], genre=LETTER), find_spans(text, sheet([PERSON])))


def test_judge_ignores_titles_around_a_labelled_name():
    text = "Dear Dr. Diaz, thank you."
    spans = [Span(9, 13, "PERSON")]
    assert judge("Dr. Diaz", text, spans, folded=False) == "covered"
    assert judge("Dr. Diaz, thank", text, spans, folded=False) == "unlisted"
    assert judge("Dear", text, spans, folded=False) == "unlisted"


def test_judge_searches_a_changed_quote_again_only_when_folded():
    text = "Call Rahel\nStefano or josé."
    spans = [Span(5, 10, "PERSON")]
    assert judge("Jose", text, spans, folded=False) == "quote not found"
    assert judge("Jose", text, spans, folded=True) == "unlisted"
    assert judge("rahel", text, spans, folded=True) == "covered"
    assert judge("Rahel Stefano", text, spans, folded=True) == "unlisted"
    assert judge("Miriam", text, spans, folded=True) == "quote not found"


def test_only_the_train_reviewer_is_told_the_ordinary_words():
    with_words = sheet([PERSON], ordinary=["jasmin"])
    assert reviewer_prompt(with_words, "T") == "LABELLED VALUES\n- Ana Diaz\n\nTEXT\nT"
    assert "USED ON PURPOSE (report one only when it is clearly used as the name of a person)\n- jasmin\n\nTEXT\nT" in train_reviewer_prompt(with_words, "T")
