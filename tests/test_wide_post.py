"""Tests of synth/wide_post.py: after any post transform the spans still hold the values, and only the values.

The property checks read Draft.chars, which keeps for every character where it came from (Char.source) and which
span it belongs to (Char.span):
- every span is on one line, has no white space at its ends, and holds characters of one old span only, in their old
  order with none left out; its class and its entries in meta["span_types"] and meta["span_sources"] are those of the old span;
- inside a span, an inserted character is a zero-width character or a soft hyphen: no quote mark, hyphen, stamp or
  other noise is labelled;
- every character of an old span that is not white space is inside a new span (a value is never unlabelled);
- the text of a span without the inserted characters is the old text (split_over_lines, typographic_noise), or
  the old text with look-alike characters (the other three).

The tests on data/synth/wide_pilot/docs.jsonl (the accepted documents of the pilot) check two more things:
- a mark does not give the label away: about half of the marks of zero_width_or_homoglyph, typographic_noise and
  split_over_lines stand outside every span (marks());
- a data file (json, xml, csv, config) is still valid after every transform (file_shape()).
"""

import configparser
import csv
import io
import json
import random
import re
import tomllib
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from itertools import accumulate
from pathlib import Path

import pytest
from test_wide_render import LANGUAGES, made_values

from piily.synth import makers, taxonomy, wide_annotate, wide_post, wide_sheets
from piily.synth.wide_post import Draft
from piily.types import Doc, Span, read_jsonl

PILOT = Path(__file__).resolve().parents[1] / "data" / "synth" / "wide_pilot" / "docs.jsonl"

POST_IDS = [variation.id for variation in taxonomy.VARIATIONS if variation.stage == "post"]
EXACT = ("split_over_lines", "typographic_noise")  # these transforms change no character of a value
DOCS = 60  # per language and variation; the mixed test adds 100 per language
WORDS = {
    "en": "the office confirmed that file was different after our final review and staff will offer a refund for this difficult case please find attached",
    "fr": "le dossier a été vérifié après réception et nous confirmons que la différence sera réglée dès que possible afin de finaliser votre demande officielle",
    "es": "la oficina confirmó que el expediente fue revisado después de la reunión y la diferencia será pagada según el contrato definitivo señalado aquí",
    "de": "die Prüfung der Unterlagen wurde abgeschlossen und wir bestätigen dass die Differenz gemäß Vertrag überwiesen wird sobald die Frist offiziell endet",
    "it": "l'ufficio ha confermato che la pratica è stata verificata dopo la riunione e la differenza sarà pagata secondo il contratto definitivo più recente",
    "pt": "o escritório confirmou que o processo foi verificado após a reunião e a diferença será paga conforme o contrato definitivo já assinado ontem",
}
LABELS = ("Name", "Nom", "Ref.", "N°", "Kontakt", "Dirección", "Dati", "ID")


def typed(types: list[str]) -> dict:
    """The meta entries of the spans of a document whose values all come from the sheet."""
    return {"span_types": types, "span_sources": ["sheet"] * len(types)}


def a_value(rng: random.Random, lang: str, long_values: bool):
    """(text, pieces): the text of a maker value and its labelled parts, as (start, end, class, entity type)."""
    values = made_values(lang)
    classes = taxonomy.VARIATION["split_over_lines"].applies_to + taxonomy.VARIATION["zero_width_or_homoglyph"].applies_to
    entity_id = rng.choice([entity_id for entity_id in values if not long_values or taxonomy.ENTITY[entity_id].label_class in classes])
    made = rng.choice(values[entity_id])
    return made.text, [(part.start, part.end, part.label_class, part.entity_type) for part in makers.pieces(entity_id, made)]


def a_doc(rng: random.Random, lang: str, number: int = 0) -> Doc:
    """A document of 12 to 50 lines: a title, sentences with values, 'label: value' lines, lines of columns, empty lines.
    One word in ten outside the values is a number."""
    words = WORDS[lang].split() + [str(rng.randint(2, 10 ** rng.randint(1, 6))) for _ in range(len(WORDS[lang].split()) // 9)]
    text, spans = " ".join(rng.sample(words, 4)).capitalize() + "\n\n", []

    def add(piece: str, pieces=()) -> None:
        nonlocal text
        spans.extend((Span(len(text) + start, len(text) + end, label_class), entity_type) for start, end, label_class, entity_type in pieces)
        text += piece

    for _ in range(rng.randint(12, 50)):
        kind = rng.choice(("sentence", "sentence", "sentence", "field", "field", "columns", "empty"))
        if kind == "sentence":
            for index in range(rng.randint(6, 40)):
                add(" " if index else "")
                if rng.random() < 0.12:
                    add(*a_value(rng, lang, rng.random() < 0.7))
                    add(rng.choice(("", "", ",", ".", ")")))
                else:
                    add(rng.choice(words))
            add(".")
        elif kind == "field":
            add(rng.choice(LABELS) + rng.choice((": ", ":\t", " : ", ":   ", "    ")))
            add(*a_value(rng, lang, rng.random() < 0.7))
        elif kind == "columns":
            for index in range(rng.randint(2, 4)):
                add(rng.choice(("   ", "\t", "  |  ")) if index else "")
                add(*a_value(rng, lang, False)) if rng.random() < 0.6 else add(rng.choice(words))
        add("\n")
    if not spans:
        add("ID: ")
        add(*a_value(rng, lang, True))
    types = [entity_type for _, entity_type in spans]
    sources = [rng.choice(("sheet", "annotator")) if taxonomy.ENTITY[entity_type].label_class in wide_annotate.ANNOTATED else "sheet" for entity_type in types]
    meta = {"label_space": "v2", "span_types": types, "span_sources": sources, "annotated_classes": list(wide_annotate.ANNOTATED), "layout": "letter", "domain": "family"}
    return Doc(f"doc-{lang}-{number}", "test", lang, text, [span for span, _ in spans], meta)


LATIN = {new: old for old, new in wide_post.HOMOGLYPHS.items()} | {new: old for old, new in wide_post.FULL_WIDTH_DIGITS.items()}


def fold(char: str) -> str:
    """A character without what the transforms may do to it: look-alike letter, full-width digit, OCR confusion, lost accent."""
    char = unicodedata.normalize("NFD", LATIN.get(char, char))[:1]
    return {"0": "O", "1": "l", "I": "l", "5": "S", "8": "B", "2": "Z"}.get(char, char)


def same_character(old: str, shown: str) -> bool:
    if shown in wide_post.LIGATURES.values() or not shown:  # a ligature shows two letters as one: the first holds both, the second is empty
        return fold(old) in ("f", "i", "l")  # also "1" that the OCR noise turned into "l" before
    return (shown == "rn" and old == "m") or fold(old) == fold(shown)


def check(old: Doc, draft: Draft, new: Doc, exact: bool) -> None:
    chars = draft.chars
    assert "".join(char.text for char in chars) == new.text
    assert max(Counter(char.source for char in chars if char.source is not None).values()) == 1  # no character stands twice
    assert all(char.text == "\n" or "\n" not in char.text for char in chars)
    types, origins = new.meta["span_types"], new.meta["span_sources"]
    assert len(types) == len(origins) == len(new.spans) and new.spans == sorted(new.spans)
    offsets = list(accumulate((len(char.text) for char in chars), initial=0))
    first_at = {offsets[index]: index for index in reversed(range(len(chars))) if chars[index].text}  # offset -> the first Char with text that starts there
    covered, end = set(), 0
    for span, entity_type, origin in zip(new.spans, types, origins):
        text = new.text[span.start:span.end]
        assert span.start >= end and text and text == text.strip() and "\n" not in text, (text, span)
        inside = chars[first_at[span.start]:first_at.get(span.end, len(chars))]
        kept = [char for char in inside if char.source is not None]
        (number,) = {char.span for char in inside}  # one old span, also for the inserted characters
        assert (span.label, entity_type, origin) == (old.spans[number].label, old.meta["span_types"][number], old.meta["span_sources"][number])
        sources = [char.source for char in kept]
        assert sources == list(range(sources[0], sources[0] + len(sources))) and old.spans[number].start <= sources[0] and sources[-1] < old.spans[number].end
        assert all(char.text in wide_post.ZERO_WIDTH + (wide_post.SOFT_HYPHEN,) for char in inside if char.source is None), text
        if exact:
            assert "".join(char.text for char in kept) == old.text[sources[0]:sources[-1] + 1]
        else:
            assert all(char.text == old.text[char.source] or same_character(old.text[char.source], char.text) for char in kept), text
        covered.update(sources)
        end = span.end
    shown = {char.source: char.text for char in chars if char.source is not None}
    for span in old.spans:  # the second letter of a ligature shows nothing: its first letter must be covered
        missing = [source for source in range(span.start, span.end)
                   if not old.text[source].isspace() and source not in covered and (shown[source] or source - 1 not in covered)]
        assert not missing, (old.text[span.start:span.end], missing)


def transformed(doc: Doc, ids: list[str], rng: random.Random) -> tuple[Draft, Doc]:
    """What apply() does, with the Draft kept for the checks."""
    draft = Draft(doc)
    return draft, draft.doc([variation_id for variation_id in ids if wide_post.transform(draft, variation_id, rng)])


def test_every_post_variation_of_the_taxonomy_has_a_transform():
    assert sorted(wide_post.TRANSFORMS) == sorted(POST_IDS) and len(POST_IDS) == 5
    assert set(wide_post.STAMPS) == set(wide_post.PAGE_NUMBERS) == set(LANGUAGES)


@pytest.mark.parametrize("variation_id", POST_IDS)
@pytest.mark.parametrize("lang", LANGUAGES)
def test_one_transform_keeps_the_labels(variation_id, lang):
    rng = random.Random(f"wide_post {variation_id} {lang}")
    applied = 0
    for number in range(DOCS):
        doc = a_doc(rng, lang, number)
        seed = rng.random()
        draft, new = transformed(doc, [variation_id], random.Random(seed))
        check(doc, draft, new, variation_id in EXACT)
        assert new == wide_post.apply(doc, [variation_id], random.Random(seed))
        assert (new.text != doc.text) == (new.meta["post_applied"] == [variation_id])
        applied += new.text != doc.text
    assert applied >= 0.9 * DOCS, applied


@pytest.mark.parametrize("lang", LANGUAGES)
def test_several_transforms_keep_the_labels(lang):
    rng = random.Random(f"wide_post mixed {lang}")
    for number in range(100):
        doc = a_doc(rng, lang, number)
        ids = rng.sample(POST_IDS, rng.randint(2, 5))
        draft, new = transformed(doc, ids, random.Random(rng.random()))
        check(doc, draft, new, exact=set(ids) <= set(EXACT))
        assert set(new.meta["post_applied"]) <= set(ids)


def documents(variation_id: str, count: int = 120):
    rng = random.Random(f"effects {variation_id}")
    for number in range(count):
        doc = a_doc(rng, LANGUAGES[number % len(LANGUAGES)], number)
        yield doc, wide_post.apply(doc, [variation_id], random.Random(number))


def span_texts(doc: Doc) -> list[str]:
    return [doc.text[span.start:span.end] for span in doc.spans]


def outside_the_spans(doc: Doc) -> str:
    inside = bytearray(len(doc.text))
    for span in doc.spans:
        inside[span.start:span.end] = b"\x01" * (span.end - span.start)
    return "".join(char for char, labelled in zip(doc.text, inside) if not labelled)


NOISE = {ord(char): None for char in wide_post.ZERO_WIDTH} | {ord(new): old for old, new in wide_post.HOMOGLYPHS.items()} | {
    ord(new): old for old, new in wide_post.FULL_WIDTH_DIGITS.items()}  # str.translate table: the text without the noise of zero_width_or_homoglyph


def test_zero_width_or_homoglyph_changes_values_of_its_classes_and_words_outside_the_spans():
    classes = taxonomy.VARIATION["zero_width_or_homoglyph"].applies_to
    kinds = Counter()
    for doc, new in documents("zero_width_or_homoglyph"):
        assert len(new.spans) == len(doc.spans)
        assert new.text.translate(NOISE) == doc.text.translate(NOISE)
        for before, after, span in zip(span_texts(doc), span_texts(new), new.spans):
            if before != after:
                assert span.label in classes
                kinds["zero_width"] += any(char in after for char in wide_post.ZERO_WIDTH)
                kinds["homoglyph"] += any(char in after for char in wide_post.HOMOGLYPHS.values())
                kinds["full_width"] += any(char in after for char in wide_post.FULL_WIDTH_DIGITS.values())
        assert (outside_the_spans(new) != outside_the_spans(doc)) == (span_texts(new) != span_texts(doc))  # a value changes only with a stretch outside
    assert min(kinds["zero_width"], kinds["homoglyph"], kinds["full_width"]) >= 10, kinds


def test_zero_width_or_homoglyph_keeps_the_escapes_of_a_data_file_whole():
    """A block writes a name with character references (XML) or backslash escapes (JSON). A zero-width character or a full-width digit inside
    an escape made the file invalid, and the document was rejected after the post step (1 of the first 300 sheets of wide_pilot)."""
    files = (
        ("<fiche><nom>Am&#233;lie H&#233;bert</nom><tel>514 555 0142</tel><note>dossier 4821 complet, rappeler d&#232;s 18 h au poste 2204</note></fiche>",
         "xml", ET.fromstring, {"Am&#233;lie H&#233;bert": "PERSON_NAME", "514 555 0142": "PHONE"}),
        ('{"nom": "Am\\u00e9lie H\\u00e9bert", "carte": "4126\\/1132\\/7947", "note": "dossier 4821 re\\u00e7u, rappeler avant 18 h au poste 2204"}',
         "json", json.loads, {"Am\\u00e9lie H\\u00e9bert": "PERSON_NAME", "4126\\/1132\\/7947": "PAYMENT_CARD"}),
    )
    for text, layout, parse, values in files:
        spans = sorted(Span(text.index(value), text.index(value) + len(value), label) for value, label in values.items())
        doc = Doc("a", "test", "fr", text, spans, {**typed([""] * len(spans)), "layout": layout, "domain": "family"})
        kinds = Counter()
        for seed in range(200):
            new = wide_post.apply(doc, ["zero_width_or_homoglyph"], random.Random(seed))
            parse(new.text)  # raises for a file that is not valid any more
            assert [match.group() for match in wide_post.ESCAPE.finditer(new.text)] == [match.group() for match in wide_post.ESCAPE.finditer(text)]
            kinds["zero_width"] += any(char in new.text for char in wide_post.ZERO_WIDTH)
            kinds["homoglyph"] += any(char in new.text for char in wide_post.HOMOGLYPHS.values())
            kinds["full_width"] += any(char in new.text for char in wide_post.FULL_WIDTH_DIGITS.values())
        assert min(kinds.values()) >= 10 and len(kinds) == 3, kinds  # the values still get every kind of noise
    whole = Doc("a", "test", "fr", "<n>&#233;&#233;</n><t>avis de passage</t>", [Span(3, 15, "PERSON_NAME")], {**typed([""]), "layout": "xml", "domain": "family"})
    for seed in range(50):  # a value of escapes only has no place for the noise
        assert wide_post.apply(whole, ["zero_width_or_homoglyph"], random.Random(seed)).text == whole.text


def test_split_over_lines_gives_one_span_per_line():
    classes = taxonomy.VARIATION["split_over_lines"].applies_to
    marks = Counter()
    for doc, new in documents("split_over_lines"):
        if new.meta["post_applied"]:
            assert len(new.spans) > len(doc.spans)
        assert set(Counter(span.label for span in new.spans) - Counter(span.label for span in doc.spans)) <= set(classes)
        assert re.sub(r"[\s>-]", "", new.text) == re.sub(r"[\s>-]", "", doc.text)  # only white space, '>' and '-' were added
        marks["quote"] += "\n> " in new.text
        marks["hyphen"] += "-\n" in new.text
        marks["column"] += bool(re.search(r"\n {5,}\S", new.text))
    assert min(marks["quote"], marks["hyphen"], marks["column"]) >= 5, marks


def test_split_breaks_a_few_values_and_quotes_one_paragraph():
    """A list has one span per line: a real text wraps a few of its lines, not half of them, and is quoted once."""
    lines = [f"{index + 10} Mill Lane, Leeds LS1 4AP" for index in range(40)]
    head = "\n".join(["The addresses below were found in the delivery list of the depot and must be checked before the next round"] * 4) + "\n\n"
    text, start, spans = head + "\n".join(lines), len(head), []
    for line in lines:
        spans.append(Span(start, start + len(line), "STREET_ADDRESS"))
        start += len(line) + 1
    doc = Doc("k", "test", "en", text, spans, {**typed(["postal_address_full"] * len(spans)), "layout": "prose", "domain": "family"})
    for seed in range(40):
        new = wide_post.apply(doc, ["split_over_lines"], random.Random(seed))
        assert len(doc.spans) < len(new.spans) <= len(doc.spans) + wide_post.MAX_SPLITS
        assert len(new.spans) - len(doc.spans) == new.text.count("\n", 0, new.spans[0].start) - head.count("\n")  # as many breaks outside as in values
        assert "> > " not in new.text


def test_split_of_an_address():
    text = "Adresse : 12 rue des Lilas, 75011 Paris\nMerci de sonner deux fois chez le gardien"
    address = Span(10, text.index("\n"), "STREET_ADDRESS")
    doc = Doc("a", "test", "fr", text, [address], {**typed(["postal_address_full"]), "layout": "letter", "domain": "family"})
    for seed in range(50):
        new = wide_post.apply(doc, ["split_over_lines"], random.Random(seed))
        pieces = span_texts(new)
        assert len(pieces) == 2 and new.meta["span_types"] == ["postal_address_full"] * 2 and {span.label for span in new.spans} == {"STREET_ADDRESS"}
        assert new.meta["span_sources"] == ["sheet"] * 2
        assert "".join(pieces).replace(" ", "").replace("-", "") == text[10:address.end].replace(" ", "")
        assert re.fullmatch(r"-?\n(?:> | *)", new.text[new.spans[0].end:new.spans[1].start])
        assert new.text.count("\n") == 3 and "\n" in new.text[new.spans[1].end + 1:]  # the other break is in the words after the address
    alone = Doc("a", "test", "fr", text[:address.end], [address], {**typed(["postal_address_full"]), "layout": "letter", "domain": "family"})
    for seed in range(50):  # no stretch of two words outside the span: a break would stand only inside the value
        new = wide_post.apply(alone, ["split_over_lines"], random.Random(seed))
        assert (new.text, new.spans, new.meta["post_applied"]) == (alone.text, alone.spans, [])


def test_typographic_noise_touches_values_and_stays_outside():
    touched = Counter()
    for doc, new in documents("typographic_noise"):
        assert span_texts(new) == span_texts(doc) and len(new.text) > len(doc.text)
        for span in new.spans:
            around = new.text[max(span.start - 2, 0):span.start] + " " + new.text[span.end:span.end + 3]
            touched["quote"] += any(char in around for char in "«»“”„‘’")
            touched["emoji"] += any(char in around for char in wide_post.EMOJI)
            touched["hashtag"] += new.text[max(span.start - 1, 0):span.start] == "#"
    assert min(touched["quote"], touched["emoji"], touched["hashtag"]) >= 20, touched


def accents(text: str) -> int:
    return sum(bool(unicodedata.combining(char)) for char in unicodedata.normalize("NFD", text))


def test_ocr_noise_shows_every_effect():
    effects = Counter()
    for doc, new in documents("ocr_noise"):
        effects["stamp"] += any(f" {stamp} " in new.text and f" {stamp} " not in doc.text for stamp in wide_post.STAMPS[doc.lang])
        effects["columns"] += new.text.count("\n") > doc.text.count("\n")
        effects["accents"] += accents(new.text) < accents(doc.text)
        effects["confusion"] += "rn" in new.text and new.text.count("rn") > doc.text.count("rn")
    assert min(effects.values()) >= 20 and len(effects) == 4, effects


def test_pdf_text_layer_shows_every_effect():
    effects = Counter()
    for doc, new in documents("pdf_text_layer"):
        effects["wrapped"] += max(map(len, new.text.split("\n"))) < max(map(len, doc.text.split("\n")))
        effects["split value"] += len(new.spans) > len(doc.spans)
        effects["ligature"] += any(ligature in new.text for ligature in wide_post.LIGATURES.values())
        effects["soft hyphen"] += wide_post.SOFT_HYPHEN in new.text
        effects["page number"] += bool(re.search(r"\n(Page|Página|Seite|Pagina|Pág\.|Pag\.|-) \d+", new.text))
        effects["running head"] += new.text.count(doc.text.split("\n")[0]) > 1
        gaps = [sum(bool(re.search(r"\S {3,}\S", line)) for line in text.split("\n")) for text in (doc.text, new.text)]
        effects["two columns"] += gaps[1] > gaps[0] + 8
    assert min(effects.values()) >= 10 and len(effects) == 7, effects


def test_bad_input_raises():
    doc = a_doc(random.Random(1), "en")
    for ids in (["no_such_variation"], ["spoken_digits"], ["typographic_noise", "typos_near_value"]):
        with pytest.raises(ValueError, match="no post transform"):
            wide_post.apply(doc, ids, random.Random(0))
    with pytest.raises(ValueError, match="span_types"):
        wide_post.apply(Doc("a", "test", "en", "Anna Keller", [Span(0, 11, "PERSON_NAME")], {"span_types": [], "span_sources": ["sheet"]}), ["ocr_noise"], random.Random(0))
    with pytest.raises(ValueError, match="span_types"):
        wide_post.apply(Doc("a", "test", "en", "Anna Keller", [Span(0, 11, "PERSON_NAME")], {}), [], random.Random(0))
    for sources in ({}, {"span_sources": []}, {"span_sources": "sheet"}):  # a document of label space v2 says where each span comes from
        with pytest.raises(ValueError, match="span_sources"):
            wide_post.apply(Doc("a", "test", "en", "Anna Keller", [Span(0, 11, "PERSON_NAME")], {"span_types": ["person_full_name"], **sources}), [], random.Random(0))
    overlapping = [Span(0, 11, "PERSON_NAME"), Span(5, 11, "PERSON_NAME")]
    with pytest.raises(ValueError, match="overlaps"):
        wide_post.apply(Doc("a", "test", "en", "Anna Keller", overlapping, {**typed(["person_full_name"] * 2), "layout": "prose", "domain": "family"}), [], random.Random(0))
    for meta in (typed(["person_full_name"]), {**typed(["person_full_name"]), "layout": "page"}):
        with pytest.raises(ValueError, match="layout"):
            wide_post.apply(Doc("a", "test", "en", "Anna Keller", [Span(0, 11, "PERSON_NAME")], meta), [], random.Random(0))
    for meta in ({**typed(["person_full_name"]), "layout": "prose"}, {**typed(["person_full_name"]), "layout": "prose", "domain": "weather"}):
        with pytest.raises(ValueError, match="domain"):  # the domain says if the register is casual
            wide_post.apply(Doc("a", "test", "en", "Anna Keller", [Span(0, 11, "PERSON_NAME")], meta), [], random.Random(0))


def test_no_variation_and_nothing_to_change():
    doc = a_doc(random.Random(2), "de")
    same = wide_post.apply(doc, [], random.Random(0))
    assert (same.text, same.spans, same.meta["span_types"], same.meta["post_applied"]) == (doc.text, doc.spans, doc.meta["span_types"], [])
    assert {key: value for key, value in same.meta.items() if key != "post_applied"} == doc.meta
    plain = Doc("a", "test", "en", "Total due: 120 EUR", [Span(11, 18, "AMOUNT")], {**typed([""]), "layout": "prose", "domain": "family"})
    for variation_id in ("zero_width_or_homoglyph", "split_over_lines"):  # no span of their classes
        new = wide_post.apply(plain, [variation_id], random.Random(0))
        assert (new.text, new.spans, new.meta["post_applied"]) == (plain.text, plain.spans, [])


def test_a_span_over_two_lines_becomes_one_span_per_line():
    text = "Send to:\n12 Mill Lane\nLeeds LS1 4AP\nThanks"
    doc = Doc("a", "test", "en", text, [Span(9, 35, "STREET_ADDRESS")], {**typed(["postal_address_full"]), "layout": "letter", "domain": "family"})
    new = wide_post.apply(doc, [], random.Random(0))
    assert span_texts(new) == ["12 Mill Lane", "Leeds LS1 4AP"] and new.meta["span_types"] == ["postal_address_full"] * 2
    assert new.meta["span_sources"] == ["sheet"] * 2


def test_split_over_lines_keeps_class_type_and_source_on_both_pieces():
    """Label space v2 (D36): every span has an entity type and a source. A value that a transform breaks over two lines gives two
    spans: both have the class, the type and the source of the value, also a span of the annotator pass."""
    text = ("Seen today by Ginevra Maddalena Bellandi on the ward for her usual review.\nSend the report to 12 Mill Lane, Leeds LS1 4AP by post.\n"
            "No further visit is planned for this year and the file can be closed now")
    spans = [Span(text.index("Ginevra"), text.index(" on the ward"), "PERSON_NAME"), Span(text.index("12 Mill"), text.index(" by post"), "STREET_ADDRESS")]
    meta = {"label_space": "v2", "span_types": ["person_full_name", "postal_address_full"], "span_sources": ["annotator", "sheet"], "layout": "letter", "domain": "health"}
    doc = Doc("a", "test", "en", text, spans, meta)
    broken = Counter()
    for seed in range(40):
        new = wide_post.apply(doc, ["split_over_lines"], random.Random(seed))
        rows = list(zip((span.label for span in new.spans), new.meta["span_types"], new.meta["span_sources"], strict=True))
        assert set(rows) == {("PERSON_NAME", "person_full_name", "annotator"), ("STREET_ADDRESS", "postal_address_full", "sheet")}
        assert rows == sorted(rows) and "".join(span_texts(new)).replace(" ", "").replace("-", "") == "".join(span_texts(doc)).replace(" ", "")
        broken.update(label for label, count in Counter(row[0] for row in rows).items() if count == 2)
    assert broken["PERSON_NAME"] >= 5 and broken["STREET_ADDRESS"] >= 5, broken


def test_every_class_that_the_transforms_name_is_a_class_of_label_space_v2():
    named = {*wide_post.WORD_CLASSES, wide_post.KEY_CLASS}
    for variation_id in POST_IDS:
        named |= set(taxonomy.VARIATION[variation_id].applies_to) - set(taxonomy.EVERY_CLASS)
    assert named <= set(taxonomy.CLASS) and len(taxonomy.CLASS) == 70


def test_typographic_noise_puts_no_mark_inside_a_value_that_stands_on_two_lines():
    """split_over_lines makes two spans of one value. A quote mark or an emoji at the inner end of a part would stand inside the value."""
    text = "Dear team,\nthe subscriber Ginevra Maddalena Bellandi called about the line again.\nRegards"
    start = text.index("Ginevra")
    doc = Doc("d", "test", "en", text, [Span(start, start + len("Ginevra Maddalena Bellandi"), "PERSON_NAME")], {**typed(["person_full_name"]), "layout": "email", "domain": "family"})
    noisy = 0
    for seed in range(300):
        out = wide_post.apply(doc, ["split_over_lines", "typographic_noise"], random.Random(seed))
        assert len(out.spans) == 2 and "split_over_lines" in out.meta["post_applied"]
        between = out.text[out.spans[0].end:out.spans[1].start]
        assert re.fullmatch(r"-?\n(?:> | *)", between), (seed, between)
        noisy += "typographic_noise" in out.meta["post_applied"]
    assert noisy == 0  # the only value of the document stands on two lines


CHATS = (  # (text, regex of the head of each line)
    ("[18.4.2026, 8:45] Erich: Servus Nikola, der Termin mit Elvis wird leider verschoben auf morgen, bitte gib kurz Bescheid.\n"
     "[18.4.2026, 8:47] Nikola: Passt, danke Erich, sag bitte auch Elvis Bescheid, wir treffen uns dann in der Ruprechtstraße 14, 80331 München.",
     r"^\[18\.4\.2026, 8:4\d\] (?:Erich|Nikola): "),
    ("18/04/2026 08:45 - Erich: Servus Nikola, der Termin mit Elvis wird leider verschoben auf morgen, bitte gib kurz Bescheid.\n"
     "18/04/2026 08:47 - Nikola: Passt, danke Erich, sag bitte auch Elvis Bescheid, wir treffen uns dann in der Ruprechtstraße 14, 80331 München.",
     r"^18/04/2026 08:4\d - (?:Erich|Nikola): "),
    ("[18/04/2026, 08.45 h] Erich: Servus Nikola, der Termin mit Elvis wird leider verschoben auf morgen, bitte gib kurz Bescheid.\n"
     "[18/04/2026, 08.47 h] Nikola: Passt, danke Erich, sag bitte auch Elvis Bescheid, wir treffen uns dann in der Ruprechtstraße 14, 80331 München.",
     r"^\[18/04/2026, 08\.4\d h\] (?:Erich|Nikola): "),
)


def chat(text: str, layout: str) -> Doc:
    """A chat with a DATE span on each time stamp (in the third chat on the date alone, as in wide_pilot2-es-000108), a PERSON_NAME span
    on each name and a STREET_ADDRESS span on the address."""
    classes = {"1": "DATE", "R": "STREET_ADDRESS"}
    spans = sorted(Span(match.start(), match.end(), classes.get(match.group()[0], "PERSON_NAME"))
                   for match in re.finditer(r"18[./]0?4[./]2026(?:, 8:4\d| 08:4\d)?|Erich|Nikola|Elvis|Ruprechtstraße 14, 80331 München", text))
    return Doc("c", "test", "de", text, spans, {**typed([""] * len(spans)), "layout": layout, "domain": "family"})


@pytest.mark.parametrize("variation_id", ["typographic_noise", "split_over_lines", "zero_width_or_homoglyph"])
@pytest.mark.parametrize("text, head", CHATS)
def test_the_head_of_a_line_of_a_dialogue_stays_as_it_is(variation_id, text, head):
    """wide_fix2_dry-de-000002: "[**18.4.2026, 8:55**] Nikola:". wide_pilot2-es-000115: "02/08/2022 09:40? - Vendedor:" and "09:20 - *Christian*:".
    wide_pilot2-es-000108: "[<15/01/2023>, 21.31 h] Me:". The program that shows the chat writes the time stamp and the speaker before the
    first ": " of a line; the values inside the message still get noise."""
    heads = re.compile(head, re.MULTILINE)
    assert len(heads.findall(text)) == 2
    doc, noisy = chat(text, "chat"), 0
    for seed in range(200):
        out = wide_post.apply(doc, [variation_id], random.Random(seed))
        assert len(heads.findall(out.text)) == 2, (seed, out.text)
        assert not re.search(r"^> ", out.text, re.MULTILINE)  # no line of a chat is a quoted mail
        noisy += variation_id in out.meta["post_applied"]
    assert noisy > 100, noisy  # the names inside the messages still change
    letter = chat(text, "letter")  # the rule is for dialogues only
    assert any(len(heads.findall(wide_post.apply(letter, [variation_id], random.Random(seed)).text)) < 2 for seed in range(200))


def test_typographic_noise_only_where_the_register_is_casual():
    """Blind reader of wide_pilot2: emoji and '#' in a pathology report and in the letter of an office. The marks of someone who types
    stand only in the layouts and the domains where a person writes casually."""
    assert wide_post.CASUAL_LAYOUTS == wide_sheets.LOOSE_REGISTER_LAYOUTS and wide_post.CASUAL_DOMAINS == wide_sheets.PRIVATE_DOMAINS
    text = "Dear Anna Keller, the results of the review are ready and the office will call 0151 555 0142 before noon to explain them."
    spans = [Span(5, 16, "PERSON_NAME"), Span(79, 92, "PHONE")]
    assert [text[span.start:span.end] for span in spans] == ["Anna Keller", "0151 555 0142"]
    for layout, domain, casual in (("letter", "health", False), ("prose", "public_admin", False), ("pdf_text", "legal", False),
                                   ("letter", "family", True), ("prose", "gaming", True), ("email", "health", True), ("chat", "banking", True)):
        doc = Doc("a", "test", "en", text, spans, {**typed([""] * 2), "layout": layout, "domain": domain})
        changed = sum(wide_post.apply(doc, ["typographic_noise"], random.Random(seed)).text != text for seed in range(40))
        assert (changed == 40) if casual else (changed == 0), (layout, domain, changed)
    formal = Doc("a", "test", "en", text, spans, {**typed([""] * 2), "layout": "letter", "domain": "health"})
    assert wide_post.apply(formal, ["typographic_noise"], random.Random(0)).meta["post_applied"] == []


def test_split_never_cuts_a_value_inside_a_word_without_a_hyphen():
    """wide_pilot2 (12 of 1,103 documents): "Nich\\n olas", "https://w\\nww.sana-joshi.uk", "22210417\\n82347648", "Jacque\\n> line". A value
    breaks at one of its spaces; inside a word only a name or an address, with a hyphen. A value of one word without letters to
    hyphenate stays whole."""
    words = "please confirm the delivery window with the depot before the driver leaves the yard this afternoon"
    values = {"https://www.sana-joshi.uk/profile": "URL", "2221041782347648": "PAYMENT_CARD", "dresdner-mikroelektronik.de": "HOSTNAME",
              "Jacqueline": "PERSON_NAME", "Celestino Henriques": "PERSON_NAME", "Ruprechtstraße 14": "STREET_ADDRESS"}
    text = "\n".join(f"{words} {value} {words}" for value in values)
    spans = sorted(Span(text.index(value), text.index(value) + len(value), label) for value, label in values.items())
    doc = Doc("a", "test", "en", text, spans, {"label_space": "v2", **typed([""] * len(spans)), "annotated_classes": [], "layout": "letter", "domain": "family"})
    broken = Counter()
    for seed in range(300):
        draft, new = transformed(doc, ["split_over_lines"], random.Random(seed))
        check(doc, draft, new, exact=True)
        for index, char in enumerate(draft.chars):
            if char.source is None and char.text == "\n":  # an inserted line break: only after the hyphen that the transform put inside a word
                assert draft.chars[index - 1].source is None and draft.chars[index - 1].text == "-", (seed, new.text)
        for value, label in values.items():
            if value not in new.text:
                broken[value] += 1
                pieces = [new.text[span.start:span.end] for span in new.spans if new.text[span.start:span.end] in value]
                assert label in wide_post.WORD_CLASSES and len(pieces) == 2 and "".join(pieces) in (value, value.replace(" ", "")), (seed, value, pieces)
    assert set(broken) == {"Jacqueline", "Celestino Henriques", "Ruprechtstraße 14"} and min(broken.values()) >= 10, broken


FORM = (
    "ANTRAG AUF KOSTENERSTATTUNG\n"
    "Vertrag über die Lieferung von Strom für Haushalte im Netzgebiet\n"
    "Angaben zur Person\n"
    "Name, Vorname: Bellandi, Ginevra\n"
    "Telefonnummer : 0151 555 0142\n"
    "Aktenzeichen = 4821-0042\n"
    "Sachbearbeitung: Abteilung Erstattung, Zimmer 204 im zweiten Stock\n"
    "[x] Erstantrag   [ ] Folgeantrag\n"
    "| Posten | Betrag | Belegnummer |\n"
    "| ------ | ------ | ----------- |\n"
    "| Fahrtkosten | 48,20 EUR | 2204 |\n"
    "Kostenstelle      Beschreibung der Position      Summe\n"
    "Die Antragstellerin hat alle Belege im Original beigelegt und bittet um Auszahlung bis zum Monatsende auf das Konto 7741."
)
FORM_VALUES = {"Bellandi, Ginevra": "PERSON_NAME", "0151 555 0142": "PHONE"}
# What is printed on the form: the title, the section head, the labels with their separators, the line of boxes, the rows of the table.
FORM_PRINTED = ("ANTRAG AUF KOSTENERSTATTUNG\n", "Vertrag über die Lieferung von Strom für Haushalte im Netzgebiet\n", "Angaben zur Person\n", "Name, Vorname:", "Telefonnummer :", "Aktenzeichen =", "Sachbearbeitung:",
                "[x] Erstantrag   [ ] Folgeantrag\n", "| Posten | Betrag | Belegnummer |\n", "| Fahrtkosten | 48,20 EUR | 2204 |\n",
                "Kostenstelle      Beschreibung der Position      Summe\n")


@pytest.mark.parametrize("layout", ["form", "table", "key_value"])
def test_no_noise_inside_a_field_label_or_a_column_header(layout):
    """wide_pilot-en-000029: "Telеphоne number:" with two Cyrillic letters. Round 2 gave the words outside the spans the same noise as the
    values; in a form these words are mostly labels and headers, which are printed. The values, the unlabelled value of a field and a
    sentence of the form still get the noise."""
    spans = sorted(Span(FORM.index(value), FORM.index(value) + len(value), label) for value, label in FORM_VALUES.items())
    doc = Doc("f", "test", "de", FORM, spans, {**typed([""] * len(spans)), "layout": layout, "domain": "public_admin"})
    assert all(FORM.count(printed) == 1 for printed in FORM_PRINTED)
    kinds, free = Counter(), Counter()
    for seed in range(300):
        new = wide_post.apply(doc, ["zero_width_or_homoglyph"], random.Random(seed))
        assert all(printed in new.text for printed in FORM_PRINTED), (seed, new.text)
        kinds["value"] += span_texts(new) != span_texts(doc)
        free["field value"] += "Abteilung Erstattung, Zimmer 204 im zweiten Stock" not in new.text
        free["sentence"] += FORM.rsplit("\n", 1)[1] not in new.text
    assert min(kinds["value"], free["field value"], free["sentence"]) >= 20, (kinds, free)


def test_a_file_of_fixed_width_records_gets_no_noise_outside_the_values_and_so_none_at_all():
    """The tags of a record format are its labels (":70:", "1 NAME", the header line of the columns): nothing outside the spans may change, so
    no value finds a stretch for the same noise and the file stays as it is."""
    text = ("POST DATE  VOUCHER    REMARK                                   AMOUNT\n"
            "2025-08-26 JV004412   Ginevra Bellandi, visitor badge desk 2    48.75\n"
            ":70:Bank account number 082-255 31197445\n"
            "1 NOTE Revisado a las 17:31 h por la oficina de la calle Mayor")
    spans = [Span(text.index("Ginevra Bellandi"), text.index("Ginevra Bellandi") + 16, "PERSON_NAME"), Span(text.index("31197445"), text.index("31197445") + 8, "BANK_ACCOUNT")]
    doc = Doc("w", "test", "en", text, spans, {**typed([""] * 2), "layout": "fixed_width", "domain": "banking"})
    for variation_id in ("zero_width_or_homoglyph", "split_over_lines", "typographic_noise"):
        for seed in range(100):
            new = wide_post.apply(doc, [variation_id], random.Random(seed))
            assert (new.text, new.spans, new.meta["post_applied"]) == (doc.text, doc.spans, [])


# ---- the marks of a transform do not give the label away (data/synth/wide_pilot) ----

# What a transform puts into a text, for marks(). '> ' is the mark of a whole paragraph: it is not counted.
SIGNS = {"emoji": wide_post.EMOJI, "hashtag": ("#",), "punctuation": wide_post.TRAILING, "hyphen": ("-",),
         "pair": tuple({sign for pair in wide_post.PAIRS for sign in pair} - {"#", "-", *wide_post.TRAILING})}
MARKS = {  # the kinds of marks of a transform; the first ones are the same at a value and outside in every document, by construction
    "zero_width_or_homoglyph": (("zero_width", "homoglyph", "full_width"), ()),
    "typographic_noise": (("emoji", "hashtag", "punctuation", "pair"), ()),
    "split_over_lines": (("line_break",), ("hyphen", "indentation")),
}


def kind_of_mark(char: wide_post.Char, old: str | None) -> str | None:
    """The kind of the mark that a Char shows; None for a character of the old text that did not change. `old` is None for an inserted Char."""
    text = char.text
    if text == old or text == "> ":
        return None
    if text in wide_post.ZERO_WIDTH:
        return "zero_width"
    if text in wide_post.HOMOGLYPHS.values():
        return "homoglyph"
    if text in wide_post.FULL_WIDTH_DIGITS.values():
        return "full_width"
    if text == "\n":
        return "line_break"
    if old is None and not text.strip():
        return "indentation"
    (kind,) = [kind for kind, signs in SIGNS.items() if old is None and text in signs]
    return kind


def marks(doc: Doc, draft: Draft) -> Counter:
    """(kind, at a value) -> how many Chars a transform inserted or changed. A mark is at a value when it belongs to a span, or when the nearest
    character of the old text before it or after it belongs to one (a quote mark around a value, a line break inside a value)."""
    chars = draft.chars
    kept = [index for index, char in enumerate(chars) if char.source is not None and char.text]
    found = Counter()
    for index, char in enumerate(chars):
        kind = kind_of_mark(char, None if char.source is None else doc.text[char.source])
        if kind:
            before = max((place for place in kept if place < index), default=None)
            after = min((place for place in kept if place > index), default=None)
            found[kind, any(chars[place].span is not None for place in (before, index, after) if place is not None)] += 1
    return found


@pytest.fixture(scope="module")
def pilot() -> list[Doc]:
    """The documents of the first pilot. They are of label space v1, where a span of the annotator pass has no entity type: the source of
    each span is read from that (the rule of wide_remap)."""
    docs = list(read_jsonl(PILOT))
    for doc in docs:
        doc.meta["span_sources"] = ["sheet" if entity_type else "annotator" for entity_type in doc.meta["span_types"]]
    return docs


@pytest.mark.parametrize("variation_id", MARKS)
def test_about_half_of_the_marks_stand_outside_every_span(pilot, variation_id):
    """wide_pilot: every zero-width character (326), look-alike letter (318) and full-width digit (264) stood inside a span, and 53 of 55 emoji
    touched one: the mark gave the label away. Now each value that a transform changes has a stretch outside the spans with the same noise."""
    layouts = wide_sheets.PROSE_LAYOUTS if variation_id in wide_sheets.TEXT_ONLY_VARIATIONS else taxonomy.LAYOUTS  # where the sampler gives the variation
    docs = [doc for doc in pilot if doc.meta["layout"] in layouts and variation_id not in doc.meta["post_applied"]
            and (variation_id != "typographic_noise" or Draft(doc).casual)][:300]  # typographic_noise changes only a casual document
    assert len(docs) == (121 if variation_id == "typographic_noise" else 300)
    paired, loose = MARKS[variation_id]
    total, changed = Counter(), 0
    for doc in docs:
        same = wide_post.apply(doc, [], random.Random(doc.id))  # without the transform the document is unchanged
        assert (same.text, same.spans, same.meta["span_types"]) == (doc.text, doc.spans, doc.meta["span_types"])
        draft, new = transformed(doc, [variation_id], random.Random(doc.id))
        check(doc, draft, new, variation_id in EXACT)  # every span still covers its value
        found = marks(doc, draft)
        assert {kind for kind, _ in found} <= {*paired, *loose}
        assert bool(found) == (new.meta["post_applied"] == [variation_id]) == (new.text != doc.text)
        for kind in paired:  # in each document: as many marks outside as at the values; full-width digits, 35% to 65% outside
            at_value, outside = found[kind, True], found[kind, False]
            assert outside == at_value or kind == "full_width" and 0.35 <= outside / (at_value + outside) <= 0.65, (doc.id, found)
        total += found
        changed += bool(found)
    assert changed >= len(docs) // 2, changed  # split_over_lines: 175 of 300, since a value of one word stays whole
    for kind in (*paired, *loose):
        at_value, outside = total[kind, True], total[kind, False]
        assert at_value >= 20 and 0.35 <= outside / (at_value + outside) <= 0.65, (kind, at_value, outside)  # 27 punctuation marks in the 121 casual documents


def test_a_value_without_a_stretch_outside_the_spans_stays_as_it_is():
    """The only words outside the spans touch a value or are too few: a mark would stand only at the values."""
    text = "Anna Keller\n0151 555 0142\nanna.keller@example.org"
    spans = [Span(0, 11, "PERSON_NAME"), Span(12, 25, "PHONE"), Span(26, len(text), "EMAIL")]
    doc = Doc("a", "test", "en", text, spans, {**typed([""] * 3), "layout": "short_text", "domain": "family"})
    for variation_id in MARKS:
        for seed in range(30):
            new = wide_post.apply(doc, [variation_id], random.Random(seed))
            assert (new.text, new.spans, new.meta["post_applied"]) == (doc.text, doc.spans, [])
    words = Doc("a", "test", "en", f"{text}\nplease call back before noon", spans, {**typed([""] * 3), "layout": "short_text", "domain": "family"})
    for variation_id in MARKS:  # with words outside the spans the values change, and the words with them
        changed = [wide_post.apply(words, [variation_id], random.Random(seed)) for seed in range(30)]
        assert all(new.meta["post_applied"] == [variation_id] and new.text.split("\n")[3] != "please call back before noon" for new in changed), variation_id
        assert not any("０" in new.text for new in changed)  # no digit outside the spans: no full-width digit in the telephone number


# ---- a data file stays valid ----


def shape(value):
    """A parsed JSON value with "" in place of every string value: the keys, the numbers, true, false and null of the file."""
    if isinstance(value, dict):
        return {key: shape(item) for key, item in value.items()}
    return [shape(item) for item in value] if isinstance(value, list) else "" if isinstance(value, str) else value


def config_line(line: str) -> tuple[str, str]:
    """(what stands before the value, the value if it is a number or a bare word) of a line of a config file: what a program reads as it is.
    A value in quote marks and a value of several words are free text."""
    if not line.strip() or line.lstrip()[0] in "#;[" or line.lstrip().startswith("//"):
        return line if line.lstrip()[:1] == "[" else line[:len(line) - len(line.lstrip()) + 1], ""
    key = re.match(r"[^=:]*?(?:=|:(?=\s|$))|\s*\S+", line).group()
    value = line[len(key):].strip()
    return key, value if re.fullmatch(r"[-+]?[\d.,_]+|true|false|null|yes|no|on|off", value, re.IGNORECASE) else ""


def csv_table(text: str, delimiter: str) -> list[list[str]]:
    """The rows of a CSV file without its comment lines; no rows if the delimiter does not fit the quote marks of the file."""
    rows = "\n".join(line for line in text.split("\n") if not line.startswith("#"))
    try:
        return [row for row in csv.reader(io.StringIO(rows), delimiter=delimiter, strict=True) if row]
    except csv.Error:
        return []


def file_shape(text: str, layout: str):
    """What a program reads from a data file without its free text. Raises if the file is not valid.
    json: the value, or one object per line (shape()). xml: the tags and attributes of the one root and its elements.
    csv: the delimiter, the first row and the number of columns, which every row has. config: config_line() of every line; a file that
    tomllib or configparser reads also gives its tables and keys."""
    if layout == "json":
        try:
            return shape(json.loads(text))
        except json.JSONDecodeError:
            objects = [json.loads(line) for line in text.split("\n") if line.strip()]
            assert len(objects) >= 2 and all(isinstance(found, dict) for found in objects)
            return shape(objects)
    if layout == "xml":
        return [(element.tag, sorted(element.attrib.items())) for element in ET.fromstring(text).iter()]
    if layout == "csv":
        tables = {delimiter: csv_table(text, delimiter) for delimiter in ",;\t|"}
        delimiter = max(tables, key=lambda delimiter: len(tables[delimiter][:1] and tables[delimiter][0]))
        assert len({len(row) for row in tables[delimiter]}) == 1
        return delimiter, tables[delimiter][0], len(tables[delimiter])
    read = [config_line(line) for line in text.split("\n")]
    try:
        read.append(shape(tomllib.loads(text)))
    except tomllib.TOMLDecodeError:
        pass
    try:
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(text)
        read.append({section: sorted(parser[section]) for section in parser})
    except configparser.Error:
        pass
    return read


@pytest.mark.parametrize("layout", sorted(wide_post.DATA_FILES))
def test_a_data_file_of_the_pilot_stays_valid_after_every_transform(pilot, layout):
    """wide_pilot: a full-width digit in a bare JSON number rejected one document after the post step; typographic_noise put '<' and '>' into
    an XML file (wide_smoke-it-000015). Every data file of the pilot must be the same file for a program after each transform."""
    docs = [doc for doc in pilot if doc.meta["layout"] == layout]
    assert len(docs) >= 25
    classes = taxonomy.VARIATION["zero_width_or_homoglyph"].applies_to
    with_value = sum(any(span.label in classes for span in doc.spans) for doc in docs)
    changed = Counter()
    for doc in docs:
        before = file_shape(doc.text, layout)
        for variation_id in POST_IDS:
            for seed in range(4):
                draft, new = transformed(doc, [variation_id], random.Random(f"{doc.id} {seed}"))
                check(doc, draft, new, variation_id in EXACT)
                assert file_shape(new.text, layout) == before, (doc.id, variation_id, seed)
                assert new.text.translate(NOISE) == doc.text.translate(NOISE) and len(new.spans) == len(doc.spans)
                assert variation_id in wide_post.DATA_FILE_VARIATIONS or new.text == doc.text
                changed[variation_id] += new.text != doc.text
    assert with_value >= 10 and changed["zero_width_or_homoglyph"] >= 3 * with_value, changed  # 4 seeds: most files with a value still get the noise


def test_what_a_program_reads_from_a_data_file_never_changes():
    """One file of each layout with a value in every place that a transform must leave: a bare number, a key, a tag, an attribute,
    a column name, a switch."""
    files = {
        "json": ('{"name": "Ginevra Bellandi", "card": 4126113279471234, "active": true, "note": "call 0151 back before 12 or after 18", "phone": "0151 555 0142"}',
                 {"Ginevra Bellandi": "PERSON_NAME", "4126113279471234": "PAYMENT_CARD", "0151 555 0142": "PHONE"}),
        "xml": ('<?xml version="1.0"?>\n<export code="12"><!-- 2 pieces --><name>Ginevra Bellandi</name><phone type="home">0151 555 0142</phone>'
                "<note>call 0151 back before 12 or after 18</note></export>", {"Ginevra Bellandi": "PERSON_NAME", "0151 555 0142": "PHONE"}),
        "csv": ('name;phone;pieces;note\n"Ginevra Bellandi";0151 555 0142;12;"call 0151 back; before 12 or after 18"\n"Aldo ""Dino"" Conti";0151 555 0199;7;sent 4 boxes',
                {"Ginevra Bellandi": "PERSON_NAME", "0151 555 0142": "PHONE", 'Aldo ""Dino"" Conti': "PERSON_NAME", "0151 555 0199": "PHONE"}),
        "config": ("# call 0151 back before 12 or after 18\n[owner]\nname = Ginevra Bellandi\nphone = 01515550142\nmobile = \"0151 555 0142\"\nmode = strict\nretries: 12\n"
                   "export CONTACT='Ginevra Bellandi, desk 12 of 18'\nHost bastion", {"Ginevra Bellandi": "PERSON_NAME", "01515550142": "PHONE", "0151 555 0142": "PHONE"}),
    }
    for layout, (text, values) in files.items():
        spans = sorted(Span(match.start(), match.end(), label) for value, label in values.items() for match in re.finditer(re.escape(value), text))
        doc = Doc("a", "test", "en", text, spans, {**typed([""] * len(spans)), "layout": layout, "domain": "family"})
        before = file_shape(text, layout)
        kinds = Counter()
        for variation_id in POST_IDS:
            for seed in range(150):
                new = wide_post.apply(doc, [variation_id], random.Random(seed))
                assert file_shape(new.text, layout) == before, (layout, variation_id, seed, new.text)
                assert (new.text != text) == (new.meta["post_applied"] == [variation_id]) and (variation_id in wide_post.DATA_FILE_VARIATIONS or new.text == text)
                kinds["zero_width"] += any(char in new.text for char in wide_post.ZERO_WIDTH)
                kinds["homoglyph"] += any(char in new.text for char in wide_post.HOMOGLYPHS.values())
                kinds["full_width"] += any(char in new.text for char in wide_post.FULL_WIDTH_DIGITS.values())
        assert min(kinds.values()) >= 10 and len(kinds) == 3, (layout, kinds)


# ---- round 4: a page mark of the writer, the lines of a key block, a value inside a string with a syntax, the cleaned text ----

def long_doc(first_lines: str, layout: str = "pdf_text") -> Doc:
    """A document of 40 lines with one name: enough lines for a page break."""
    text = first_lines + "\n" + "\n".join(f"Line {number} of the policy text with some more words." for number in range(40)) + "\nSigned: Anna Keller"
    start = text.index("Anna Keller")
    return Doc("a", "test", "en", text, [Span(start, start + 11, "PERSON_NAME")], {**typed(["person_full_name"]), "layout": layout, "domain": "insurance"})


@pytest.mark.parametrize("mark", ["Attestation d'assurance – page 1/1", "Pagina 1 di 2", "Seite 3", "Pág. 2 de 4", "Página 1 de 1", "- 1 -"])
def test_pdf_text_layer_adds_no_page_numbers_to_a_text_with_a_page_mark(mark):
    """wide_pilot3-fr-000042: the writer wrote 'Page 1/1' and the transform added 'Page 1 sur 3', 'Page 2 sur 3', 'Page 3 sur 3'.
    it-000020: 'Pagina 1 di 1' with '- 1 -' and '- 2 -'."""
    assert wide_post.PAGE_MARK.search(mark)
    numbers = re.compile(r"^(?:Page \d+(?: of \d+)?|- \d+ -)$", re.MULTILINE)  # the page numbers that the transform writes into an English text
    plain, marked = long_doc("Policy schedule"), long_doc(f"Policy schedule\n{mark}")
    with_numbers = marked_with_numbers = 0
    for seed in range(60):
        with_numbers += bool(numbers.search(wide_post.apply(plain, ["pdf_text_layer"], random.Random(seed)).text))
        new = wide_post.apply(marked, ["pdf_text_layer"], random.Random(seed))
        marked_with_numbers += len(numbers.findall(new.text)) > len(numbers.findall(marked.text))
    assert with_numbers >= 15 and marked_with_numbers == 0, (with_numbers, marked_with_numbers)


def test_a_page_mark_is_not_a_word_that_ends_in_page_or_a_number_alone():
    for text in ("the homepage 2 was down", "see paragraph 12", "- item -", "3 - 4 - 5", "Pagination 3"):
        assert not wide_post.PAGE_MARK.search(text), text


KEY_LINES = ["-----BEGIN OPENSSH PRIVATE KEY-----", "b3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAABAAABHQAAAAdzc2gtcn",
             "NhAAABDr8PhOvGbJOIVDq1tycm+SxK7fo3JnnY9lsIeX50YSGuozQgQzJ73RDRN6hVz2JZ", "v45olpTWzh7JQDPI7w8ZshAm5EYLlqqlz96Lh1yWHWN6qw1UIARuP6cZ915/J0mkjITl6i",
             "VRlMAHyN5WBYNuhaQV184Mo85+V3aXZr8M5ycGi5CF5CUsA3n8/WTYmBNpNmxtbS2/wM4B", "-----END OPENSSH PRIVATE KEY-----"]


def key_doc() -> Doc:
    """A prompt with two names and an SSH key block: one PRIVATE_KEY span per line, as the labeller gives them."""
    text = ("hey can you check why Anna Keller cannot log in, she says Jonas Weber changed the key last week\n\n" + "\n".join(KEY_LINES)
            + "\n\nthe old key of the same host was in the wiki, thanks a lot for looking into this problem today")
    spans = [Span(text.index(name), text.index(name) + len(name), "PERSON_NAME") for name in ("Anna Keller", "Jonas Weber")]
    spans += [Span(text.index(line), text.index(line) + len(line), "PRIVATE_KEY") for line in KEY_LINES]
    return Doc("a", "test", "en", text, spans, {**typed(["person_full_name"] * 2 + ["ssh_or_pgp_private_key"] * len(KEY_LINES)), "layout": "prompt", "domain": "assistant"})


def test_typographic_noise_leaves_the_lines_of_a_key_block_as_they_are():
    """wide_pilot3-fr-000032: 15 lines of an SSH key ended or started with an emoji, '#', a quote mark, '**' or '...'."""
    doc = key_doc()
    changed = 0
    for seed in range(100):
        new = wide_post.apply(doc, ["typographic_noise"], random.Random(seed))
        assert all(line in new.text.split("\n") for line in KEY_LINES), seed  # every line of the block is whole and alone on its line
        changed += new.text != doc.text
    assert changed == 100  # the names in the sentences still get marks


def test_a_key_line_is_a_line_with_a_private_key_span_or_an_end_of_a_block():
    doc = key_doc()
    draft = Draft(doc)
    keys = draft.key_lines()
    lines = doc.text.split("\n")
    assert sorted({"".join(char.text for char in draft.chars[start:end]) for start, end in draft.lines() if draft.chars[start] in keys}) == sorted(KEY_LINES)
    unlabelled = Doc("a", "test", "en", doc.text, doc.spans[:2], {**doc.meta, **typed(doc.meta["span_types"][:2])})
    ends = Draft(unlabelled).key_lines()  # without the spans only the BEGIN and END lines are known
    assert len(ends) == len(lines[2]) + len(lines[7])


def test_typographic_noise_puts_no_mark_around_a_value_inside_a_string_with_a_syntax():
    """wide_pilot3-fr-000032: 'jdbc:mysql://**cache-stg-05.prod.association-residents.ca**:3306/analytics?user=postgres&password=...'."""
    text = ("so the db string is jdbc:mysql://cache-stg-05.example.org:3306/analytics?user=postgres&password=6xImwL0mwymX and the admin "
            "is Anna Keller, please tell me what is wrong with this setup because the login fails every single morning")
    values = {"cache-stg-05.example.org": "HOSTNAME", "postgres": "USERNAME", "6xImwL0mwymX": "PASSWORD", "Anna Keller": "PERSON_NAME"}
    spans = sorted(Span(text.index(value), text.index(value) + len(value), label) for value, label in values.items())
    doc = Doc("a", "test", "en", text, spans, {**typed([""] * len(spans)), "layout": "prompt", "domain": "assistant"})
    url = "jdbc:mysql://cache-stg-05.example.org:3306/analytics?user=postgres&password=6xImwL0mwymX"
    changed = 0
    for seed in range(100):
        new = wide_post.apply(doc, ["typographic_noise"], random.Random(seed))
        assert url in new.text, new.text
        changed += new.text != text
    assert changed == 100  # the name after the string still gets marks


def test_zero_width_or_homoglyph_gives_the_old_text_back_when_its_marks_are_cleaned():
    """A realism reader of wide_pilot3 rated 13 of 19 documents with this transform 'strong' against 26 of 81 without, on cleaned texts. Measured:
    the cleaned text was equal to the text before the transform in all 29 rated documents of the two readers that had no other transform, and
    the second reader rated 6 of 14 against 47 of 86. This test keeps it so: no letter is lost, no word is broken, no mark stays."""
    back = LATIN | dict.fromkeys(wide_post.ZERO_WIDTH, "")
    for lang in LANGUAGES:
        for number in range(40):
            doc = a_doc(random.Random(f"{lang} {number}"), lang, number)
            new = wide_post.apply(doc, ["zero_width_or_homoglyph"], random.Random(number))
            assert "".join(back.get(char, char) for char in new.text) == doc.text


# ---- sampler-2 step: the places without a label (meta["no_label"]) follow the text like the spans (lead decision 20 of gate G3) ----

PLACE_KIND = "made-up look-alike"
THREE_VARIATIONS = ("pdf_text_layer", "ocr_noise", "zero_width_or_homoglyph")  # the three that the writer side ran before (18 post runs)


def with_places(doc: Doc, rng: random.Random) -> Doc:
    """The document with up to 8 places without a label: words and stretches of two or three words outside the spans, none twice."""
    labelled = {index for span in doc.spans for index in range(span.start, span.end)}
    words = [found for found in re.finditer(r"\w+(?: \w+){0,2}", doc.text) if not labelled & set(range(found.start() - 1, found.end() + 1))]
    entries, end = [], 0
    for found in sorted(rng.sample(words, min(8, len(words))), key=lambda found: found.start()):
        if found.start() >= end:
            entries.append([found.start(), found.end(), PLACE_KIND])
            end = found.end()
    return Doc(doc.id, doc.source, doc.lang, doc.text, doc.spans, {**doc.meta, "no_label": entries})


def check_places(old: Doc, draft: Draft, new: Doc) -> None:
    """Every character of an old place that still shows something stands in one new place of the same kind; a new place is on one line,
    has no white space at its ends, starts on a character of an old place and overlaps no span."""
    offsets = list(accumulate((len(char.text) for char in draft.chars), initial=0))
    at = {char.source: offsets[index] for index, char in enumerate(draft.chars) if char.source is not None and char.text.strip()}
    places = new.meta["no_label"]
    assert places == sorted(places) and all(len(place) == 3 for place in places)
    in_place = {source for start, end, _ in old.meta["no_label"] for source in range(start, end)}
    for start, end, kind in places:
        text = new.text[start:end]
        assert text and text == text.strip() and "\n" not in text, (text, start, end)
        assert kind == PLACE_KIND and not any(span.start < end and start < span.end for span in new.spans), (text, kind)
        assert {source for source, offset in at.items() if offset == start} <= in_place, text  # it starts on a character of an old place
    covered = [sum(start <= at[source] < end for start, end, _ in places) for source in sorted(in_place) if source in at]
    assert covered and set(covered) == {1}, Counter(covered)
    first_and_last = {at[source] for start, end, _ in old.meta["no_label"] for source in (start, end - 1) if source in at}
    assert all(any(start <= offset < end for start, end, _ in places) for offset in first_and_last)


def test_the_places_without_a_label_follow_the_text_of_300_made_up_documents():
    """Gate G3: wide_post.apply on a document that carries meta["no_label"] kept the offsets of the old text (17 of 300 documents of the
    smoke then failed policy.check_doc). 300 made-up documents, each with three variations one by one and with the three together."""
    from piily import policy

    changed = Counter()
    for number in range(300):
        lang = LANGUAGES[number % len(LANGUAGES)]
        rng = random.Random(f"no_label {number}")
        doc = with_places(a_doc(rng, lang, number), rng)
        assert doc.meta["no_label"]
        policy.check_doc(doc)
        for ids in ([THREE_VARIATIONS[0]], [THREE_VARIATIONS[1]], [THREE_VARIATIONS[2]], list(THREE_VARIATIONS), ["split_over_lines", "typographic_noise"]):
            seed = rng.random()
            draft, new = transformed(doc, ids, random.Random(seed))
            assert new == wide_post.apply(doc, ids, random.Random(seed))
            policy.check_doc(new)
            check_places(doc, draft, new)
            check(doc, draft, new, exact=set(ids) <= set(EXACT))
            moved = [new.text[start:end] for start, end, _ in new.meta["no_label"]] != [doc.text[start:end] for start, end, _ in doc.meta["no_label"]]
            changed[" ".join(ids)] += moved or new.meta["no_label"] != doc.meta["no_label"]
    assert all(changed[variation] >= 150 for variation in THREE_VARIATIONS[:2]), changed  # the places moved in this many documents


def stress_doc() -> Doc:
    """30 lines with the look-alike "482 915 603" (results/logs/v2_build/review3-spec/post_stress.py)."""
    filler = "The clerk wrote the note in the morning and sent it to the office of the city with the papers of the week. "
    lines = [(filler * (1 + number % 3))[:40 + 7 * (number % 9)] + " batch 482 915 603 was closed, then " + filler[:30 + number] for number in range(30)]
    text = "\n".join(lines) + "\n"
    entries = [[at, at + 11, "batch, lot or form number of 9 digits"] for at in range(len(text)) if text.startswith("482 915 603", at)]
    assert len(entries) == 30
    return Doc("x", "wide_test", "en", text, [], {
        "label_space": "v2", "span_types": [], "span_sources": [], "annotated_classes": list(wide_annotate.ANNOTATED), "no_label": entries, "country": "US",
        "document_type": "health_referral_letter", "domain": "health", "layout": "letter", "writer": "claude-haiku-5-5", "variations": []})


def test_a_place_with_a_space_follows_a_page_of_two_columns():
    """Review of wave 3 (blocker of the writer side, whose code this was until gate G4): pdf_text_layer wraps a line at a space inside a
    look-alike; its two columns then drop the line breaks of the old text. A place gives one entry per line, in the order of the page."""
    doc = stress_doc()
    broken = 0
    for seed in range(200):
        changed = wide_post.apply(doc, ["pdf_text_layer"], random.Random(seed))
        pieces = [changed.text[start:end] for start, end, _ in changed.meta["no_label"]]
        assert all(piece and piece == piece.strip() and "\n" not in piece for piece in pieces), seed
        assert set(pieces) <= {"482 915 603", "482 915", "915 603", "482", "915", "603"}, (seed, set(pieces))
        assert sorted("".join(pieces).replace(" ", "")) == sorted("482915603" * 30), seed
        assert changed.meta["no_label"] == sorted(changed.meta["no_label"]) and {kind for _, _, kind in changed.meta["no_label"]} == {"batch, lot or form number of 9 digits"}
        broken += len(pieces) > 30
    assert broken >= 20, broken  # the wrap broke a look-alike over two lines in this many runs


def test_a_document_without_places_gets_none_and_a_wrong_place_raises():
    doc = a_doc(random.Random(5), "en")
    assert "no_label" not in doc.meta and "no_label" not in wide_post.apply(doc, ["ocr_noise"], random.Random(0)).meta
    empty = Doc(doc.id, doc.source, doc.lang, doc.text, doc.spans, {**doc.meta, "no_label": []})
    assert wide_post.apply(empty, ["ocr_noise"], random.Random(0)).meta["no_label"] == []
    span = doc.spans[0]
    for wrong in ("0-4", [[0, 4]], [[4, 0, "x"]], [[0, len(doc.text) + 1, "x"]], [[span.start, span.end, "x"]], [[max(span.start - 1, 0), span.start + 1, "x"]]):
        with pytest.raises(ValueError, match="no_label"):
            wide_post.apply(Doc(doc.id, doc.source, doc.lang, doc.text, doc.spans, {**doc.meta, "no_label": wrong}), [], random.Random(0))


def test_a_place_that_is_no_whole_number_shows_nothing_or_stands_twice_raises():
    """Review of the sampler-2 step: an offset 0.0 gave TypeError, True was taken as 1, two entries on the same characters stayed
    double, an entry of white space went away without a word, and None was kept although policy.check_doc refuses it."""
    doc = a_doc(random.Random(5), "en")
    free = next(found for found in re.finditer(r"\w{4,} \w{4,}", doc.text) if not any(span.start < found.end() + 1 and found.start() - 1 < span.end for span in doc.spans))
    start, end, space = free.start(), free.end(), free.group().index(" ") + free.start()
    wide_post.apply(Doc(doc.id, doc.source, doc.lang, doc.text, doc.spans, {**doc.meta, "no_label": [[start, space, "x"], [space + 1, end, "y"]]}), [], random.Random(0))
    for wrong in (None, [[float(start), end, "x"]], [[start, float(end), "x"]], [[True, end, "x"]], [[space, space + 1, "x"]],
                  [[start, end, "x"], [start, end, "x"]], [[start, end, "x"], [space + 1, end, "y"]], [[space - 1, end, "x"], [start, space, "y"]]):
        with pytest.raises(ValueError, match="no_label"):
            wide_post.apply(Doc(doc.id, doc.source, doc.lang, doc.text, doc.spans, {**doc.meta, "no_label": wrong}), [], random.Random(0))


def test_the_stamp_word_never_goes_into_a_place_without_a_label():
    """Review of the sampler-2 step: the stamp of ocr_noise went into a space inside a place ("185 ORIGINAL min", kind duration;
    "pending RECEIVED final", a cell of the column Status), so the entry held a word that a transform added. A span was safe already."""
    cells = ["185 min", "5 GHz", "pending final", "on hold", "2 x 40 ml", "not in stock"]
    text = "Stock-list\n" + "\n".join(cells * 3) + "\nSigned: Anna Keller\nThanks again."
    entries, at = [], 0
    for cell in cells * 3:
        at = text.index(cell, at)
        entries.append([at, at + len(cell), "cell of the column Status"])
        at += len(cell)
    name = text.index("Anna Keller")
    doc = Doc("a", "test", "en", text, [Span(name, name + 11, "PERSON_NAME")], {**typed(["person_full_name"]), "layout": "letter", "domain": "retail", "no_label": entries})
    stamped = 0
    for seed in range(300):
        new = wide_post.apply(doc, ["ocr_noise"], random.Random(seed))
        words = [word for word in wide_post.STAMPS["en"] if word in new.text]
        stamped += bool(words)
        assert not [new.text[start:end] for start, end, _ in new.meta["no_label"] if any(word in new.text[start:end] for word in words)], seed
    assert stamped >= 30, stamped  # the stamp still stands in the two spaces outside the places


def test_a_first_line_with_a_place_without_a_label_is_no_running_head():
    """Review of the sampler-2 step: pdf_text_layer repeats the first line at the head of each next page. A look-alike of that line
    then stood in the text more often than meta["no_label"] says (73 of 300 runs on a letter of 62 lines): the same defect as the
    copy of a look-alike that the writer writes outside its block. Such a line is not repeated, as a line with a span is not."""
    first = "Delivery note PO-128657 of the depot"
    with_place, without = long_doc(first), long_doc(first)
    with_place.meta["no_label"] = [[first.index("PO-128657"), first.index("PO-128657") + 9, "order number of goods"]]
    heads = 0
    for seed in range(300):
        new = wide_post.apply(with_place, ["pdf_text_layer"], random.Random(seed))
        assert [new.text[start:end] for start, end, _ in new.meta["no_label"]] == ["PO-128657"] and new.text.count("PO-128657") == 1, seed
        heads += wide_post.apply(without, ["pdf_text_layer"], random.Random(seed)).text.count("PO-128657") > 1
    assert heads >= 40, heads  # a first line without a place is still the running head


def test_a_transform_puts_no_mark_and_no_word_inside_a_place_without_a_label():
    """The rule of a span, for a place: an inserted character inside it is a zero-width character or a soft hyphen. A stretch of
    typographic_noise started or ended inside a place of two words ("and 9 #our", "Refund \"after 993": 549 of 9,600 entries of
    1,200 runs on these documents), as the stamp word did."""
    quiet = set(wide_post.ZERO_WIDTH) | {wide_post.SOFT_HYPHEN}
    marked = Counter()
    for number in range(120):
        lang = LANGUAGES[number % len(LANGUAGES)]
        rng = random.Random(f"no_label {number}")
        doc = with_places(a_doc(rng, lang, number), rng)
        for variation in POST_IDS:
            draft, new = transformed(doc, [variation], random.Random(f"{number} {variation}"))
            offsets = list(accumulate((len(char.text) for char in draft.chars), initial=0))
            for start, end, _ in new.meta["no_label"]:
                inside = [char.text for index, char in enumerate(draft.chars) if start <= offsets[index] < end and char.source is None and char.text]
                assert set(inside) <= quiet, (variation, number, new.text[start:end], inside)
            marked[variation] += any(char.source is None and char.text and char.text not in quiet for char in draft.chars)
    assert marked["typographic_noise"] >= 40 and marked["ocr_noise"] >= 10, marked  # the transforms still put their marks and stamps elsewhere
