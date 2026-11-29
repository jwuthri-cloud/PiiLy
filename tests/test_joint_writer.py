"""Joint tests of package writer (build round 5, wave 3): generate() from end to end with the real annotator pass
(wide_annotate.annotate with its code steps and the kind code; only the model calls are replaced), and the writer side on real sheets
of the sheet builder of this wave. They need the other packages of the wave, so they may be red until gate G3."""

import random
import re
from collections import Counter
from itertools import accumulate

import pytest

from piily import policy
from piily.synth import closed_patterns, taxonomy, wide_annotate, wide_kind_model, wide_post, wide_sheets, wide_write
from piily.synth.makers import registry_finance
from piily.synth.wide_types import LABEL_SPACE, SHEET_SOURCE, Piece, SheetPerson, SheetValue, WideSheet, placeholder
from piily.synth.write import Rejected
from piily.types import Doc, Span

USAGE = {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 10}


def value(key: str, entity_type: str, text: str, labelled: str | None = None, **fields) -> SheetValue:
    labelled = text if labelled is None else labelled
    entity = taxonomy.ENTITY[entity_type]
    pieces = [Piece(text.index(labelled), text.index(labelled) + len(labelled), entity.label_class, entity_type)] if labelled else []
    return SheetValue(key, entity_type, entity.name, text, pieces, entity.match, "test", **fields)


def sheet(values: list[SheetValue], **fields) -> WideSheet:
    persons = [SheetPerson("Ginevra", "Bellandi", "F", "1984-05-02", "the patient")]
    made = WideSheet("j1", "en", "GB", "assistant_summarise_document", "claude-haiku-5-5", 40, "2026-03-14", "a request", persons, values,
                     date_style="DD/MM/YYYY", key_language="en", **fields)
    wide_write.check_sheet(made)
    return made


class Models:
    """The writer and the reviewers (write.call), the find and review steps (wide_annotate.ask) and the kind call (wide_kind_model.ask)."""

    def __init__(self, monkeypatch, written: str, find: dict, kinds: list[dict]):
        self.find, self.kind_calls, self.calls = [find, {"wrong": [], "missed": []}], 0, 0
        self.written, self.kinds = written, kinds
        monkeypatch.setattr(wide_write, "call", self.call)
        monkeypatch.setattr(wide_annotate, "ask", lambda client, prompt, schema, effort, max_tokens: (self.find.pop(0), dict(USAGE)))
        monkeypatch.setattr(wide_kind_model, "ask", self.kind)

    def call(self, client, model, system, prompt, schema, max_tokens):
        self.calls += 1
        return ({"text": self.written} if schema is wide_write.TEXT_SCHEMA else {"unlabelled": [], "name_in_thing": []}), dict(USAGE)

    def kind(self, client, prompt, max_tokens):
        self.kind_calls += 1
        return {"kinds": self.kinds}, dict(USAGE)


NAME = value("V1", "person_full_name", "Ginevra Bellandi", person=0)
PASSPORT = value("V2", "passport_gb", "L8065620")
FORM_NUMBER = value("V3", "passport_gb", "K2209817", "")
WRITTEN = ("Can you check this for me? Ginevra Bellandi was asked to send a copy of her L8065620 to the office in Leeds by 20/03/2026.\n"
           "The clerk wrote Form no. K2209817 on the slip. She has asthma and paid 40 pounds.")
FIND = {"candidates": [{"number": 1, "class": "AMOUNT"}], "spans": [  # code marks the date before the call: the amount is the one candidate
    {"class": "LOCATION", "quote": "Leeds", "context": "office in Leeds by"}, {"class": "HEALTH", "quote": "asthma", "context": "She has asthma and"}]}
KINDS = [{"number": 1, "type": "city"}, {"number": 2, "type": "diagnosis_or_condition"}]


def test_generate_from_end_to_end_with_the_real_annotator_pass(monkeypatch):
    FORM_NUMBER.name = "number of a form template (not personal data; it has the shape of another value on purpose)"
    made = sheet([NAME, PASSPORT, FORM_NUMBER], writer_variations=["value_in_place_of_its_name"])
    models = Models(monkeypatch, WRITTEN, FIND, KINDS)
    row = wide_write.generate(None, made, "wide_joint", seed=1)
    assert (row["status"], row["reason"]) == ("accepted", None)
    text = row["text"]
    found = [(text[span["start"]:span["end"]], span["label"], kind, source)
             for span, kind, source in zip(row["spans"], row["meta"]["span_types"], row["meta"]["span_sources"], strict=True)]
    assert found == [
        ("Ginevra Bellandi", "PERSON_NAME", "person_full_name", "sheet"), ("L8065620", "PASSPORT_NUMBER", "passport_gb", "sheet"),
        ("Leeds", "LOCATION", "city", "annotator"), ("20/03/2026", "DATE", "date_event", "annotator"),
        ("asthma", "HEALTH_CONDITION", "diagnosis_or_condition", "annotator"), ("40 pounds", "AMOUNT", "monetary_amount", "annotator")]
    assert [(text[start:end], kind) for start, end, kind in row["meta"]["no_label"]] == [("K2209817", "number of a form template")]
    policy.check_doc(Doc(row["id"], "wide_joint", "en", text, [Span(**span) for span in row["spans"]], row["meta"]))
    assert [usage["step"] for usage in row["usage"]] == ["write", "review", "review", "annotate"] and (models.calls, models.kind_calls) == (3, 1)


def test_an_invented_code_never_reaches_a_document(monkeypatch):
    """Lead decision B8: a code of a coding system that the sheet does not give rejects the new document. After its cue the closed
    pattern finds it before the annotator pass; without a cue the pass marks it, the kind code makes it MEDICAL_CODE, and generate rejects."""
    made = sheet([NAME])
    models = Models(monkeypatch, "Ginevra Bellandi asks about her asthma, ICD-10 J45.9, in Leeds.", FIND, KINDS)
    row = wide_write.generate(None, made, "wide_joint", seed=1)
    assert row["reason"] == "closed value without a label: medical_code" and len(models.find) == 2  # no call of the pass
    find = {"candidates": [], "spans": [{"class": "HEALTH", "quote": "J45.9", "context": "asthma (J45.9) in"}, {"class": "LOCATION", "quote": "Leeds", "context": "in Leeds."}]}
    models = Models(monkeypatch, "Ginevra Bellandi asks about her asthma (J45.9) in Leeds.", find, [{"number": 1, "type": "city"}])
    row = wide_write.generate(None, made, "wide_joint", seed=1)
    assert row["reason"] == "unlisted value of a closed class: MEDICAL_CODE"


@pytest.fixture(scope="module")
def plan() -> list[WideSheet]:
    return wide_sheets.build_sheets("wide_joint_writer", 50, 31)


def test_every_sheet_of_a_plan_of_this_wave_gets_its_prompt(plan):
    """300 sheets of the sheet builder as the other packages of the wave left it: every one passes check_sheet and gives a prompt; a
    sheet of a key layout says its key language; a sheet with a number in the place of its name says so on the line of that number."""
    assert len(plan) == 300
    keyed = in_place = 0
    for made in plan:
        wide_write.check_sheet(made)
        prompt = wide_write.writer_prompt(made) if not (taxonomy.DOCUMENT[made.document_type].layout == "csv" and made.blocks) else ""
        if taxonomy.DOCUMENT[made.document_type].layout in wide_write.KEY_LAYOUTS and prompt:
            keyed += 1
            assert "every key, tag or column name that you add is" in prompt, made.id
        for number in wide_write.in_place_values(made):
            in_place += 1
            assert "Write it where the sentence would name this document of the person" in wide_write.value_lines(made, number), made.id
            assert number.entity_type not in ("driving_licence_es", "driving_licence_co") and not number.entity_type.endswith("_other_country"), made.id
    assert keyed >= 30 and in_place >= 5


def test_the_wrapper_of_an_xml_block_has_the_key_language_of_its_sheet(plan):
    """Item C12 of gate G2 (reviewer of wave 2: 42 of 150 XML blocks of another language started with a word of the document language
    around English keys). On a plan of this wave, the first element of an XML block of a sheet with English keys is no record word of
    the document language. It needs wide_sheets._Draft._block to pass the key language of the sheet to wide_render.render."""
    from piily.synth import wide_render

    local = {lang: {word for pair in pairs for word in pair} for lang, pairs in wide_render._RECORD_WORDS.items() if lang != "en"}
    wrong = [(made.id, block.text[:40]) for made in plan for block in made.blocks
             if block.layout == "xml" and made.lang != "en" and made.key_language == "en"
             and block.text[1:block.text.index(">")].split()[0].casefold().replace("_", "").replace("-", "") in local[made.lang] - {"element"}]
    assert not wrong, wrong


def test_closed_patterns_find_nothing_on_the_values_that_the_makers_give(plan):
    """A sheet value that a pattern would hit outside its piece would reject every document of its sheet. Each written value of a plan,
    with its pieces as the spans, gives no hit."""
    wrong = []
    for made in plan:
        for held in made.values:
            if held.pieces and held.block is None:
                spans = [Span(piece.start, piece.end, piece.label_class) for piece in held.pieces]
                wrong += [(made.id, held.entity_type, held.text, hit) for hit in closed_patterns.hits(held.text, spans)]
    assert not wrong, wrong[:5]


# ---------- sampler-2 step: the plain cells of the blocks (lead item C15) and the post step (lead decision 20 of gate G3) ----------

def made_up(made: WideSheet) -> str:
    """A text for a sheet without a model: every value on its own line (its text, or its mark where code inserts it), then the mark of
    every block (the made-up text of the smoke of gate G3)."""
    lines = [f"Made-up text of sheet {made.id}."]
    lines += [placeholder(held.key) if held.insert else held.text for held in made.values if held.block is None]
    return "\n".join(lines + [placeholder(block.key) for block in made.blocks]) + "\n"


def labelled(made: WideSheet) -> tuple[Doc, list[tuple[int, int, str]]]:
    """The document that generate would build from the made-up text of a sheet, without the model steps (every span comes from the
    sheet), and the places of the plain cells of its blocks."""
    document = taxonomy.DOCUMENT[made.document_type]
    text, inserted, placed, plain = wide_write.insert(made_up(made), made)
    types = wide_write.label(text, made, inserted)
    return Doc(made.id, "wide_joint_writer", made.lang, text, list(types), {
        "label_space": LABEL_SPACE, "span_types": list(types.values()), "span_sources": [SHEET_SOURCE] * len(types),
        "annotated_classes": list(wide_annotate.ANNOTATED), "no_label": wide_write.no_label(text, made, types, placed, plain),
        "country": made.country, "document_type": made.document_type, "domain": document.domain, "layout": document.layout,
        "writer": made.writer, "variations": made.sheet_variations + wide_write.shown_variations(made) + made.post_variations}), plain


POST_IDS = sorted(wide_post.TRANSFORMS)


def test_every_plain_cell_of_a_plan_has_its_place_without_a_label_also_after_the_post_step(plan):
    """Lead item C15 and lead decision 20 of gate G3, on the 300 sheets of a plan with made-up texts. Every cell of a plain column of a
    block (Block.plain of the sheet builder) has its entry in meta["no_label"], with the header of its column as its kind. After each
    post transform, and after the post variations of the sheet, policy.check_doc passes and every character of a cell that still shows
    something stands in an entry of the kind of its column."""
    cells = Counter()
    for made in plan:
        try:
            doc, plain = labelled(made)
        except Rejected:  # a made-up text that the label step does not take: it says nothing about the cells
            cells["rejected"] += 1
            continue
        wide_write.check_doc(doc)
        policy.check_doc(doc)
        wanted = sorted((block.text[cell.start:cell.end], cell.column) for block in made.blocks for cell in block.plain)
        assert sorted((doc.text[start:end], column) for start, end, column in plain) == wanted, made.id
        entries = {(start, end): kind for start, end, kind in doc.meta["no_label"]}
        assert all(entries.get((start, end)) == wide_write.PLAIN_KIND.format(column) for start, end, column in plain), made.id
        cells["cells"] += len(plain)
        cells["blocks_with_cells"] += sum(bool(block.plain) for block in made.blocks)
        for ids in [[variation] for variation in POST_IDS] + [made.post_variations]:
            draft = wide_post.Draft(doc)
            new = draft.doc([variation for variation in ids if wide_post.transform(draft, variation, random.Random(f"{made.id} {ids}"))])
            wide_write.check_doc(new)
            policy.check_doc(new)
            cells["post_changed"] += new.text != doc.text
            offsets = list(accumulate((len(char.text) for char in draft.chars), initial=0))
            at = {char.source: offsets[index] for index, char in enumerate(draft.chars) if char.source is not None and char.text.strip()}
            for start, end, column in plain:
                kind = wide_write.PLAIN_KIND.format(column)
                shown = [at[source] for source in range(start, end) if source in at]
                assert shown and all(any(first <= offset < last and kind == name for first, last, name in new.meta["no_label"]) for offset in shown), (made.id, ids, column)
    assert cells["rejected"] <= 10 and cells["cells"] >= 200 and cells["blocks_with_cells"] >= 15 and cells["post_changed"] >= 300, cells


# ---------- batch 5 after pilot 5: the printed cards (item S9); final step after pilot 5b: the form of payment of a PNR (item 5) and the
# heading of a case-law text (item 6), on sheets of the sheet builder ----------

PNR = "travel_pnr_dump"
CARD_FLOORS = {PNR: 0.04, "payments_card_receipt": 0.02, "pharmacy_dispensing_label": 0.02, "logistics_shipping_label": 0.02}


HEADING_FLOORS = {document_type: 0.05 for document_type in wide_sheets.HEADING_NAMES}


def plan_with_floors(name: str, floors: dict[str, float]) -> list[WideSheet]:
    """A plan of 300 sheets with test floors for some document types (the floors of a plan sum to 10% at most)."""
    patch = pytest.MonkeyPatch()
    patch.setattr(taxonomy, "DOCUMENT_FLOORS", floors)
    try:
        return wide_sheets.build_sheets(name, 50, 31)
    finally:
        patch.undo()


@pytest.fixture(scope="module")
def card_plan() -> list[WideSheet]:
    """A plan with a test floor for the PNR and for the three printed cards of the layout short_text: 2 PNR sheets and 1 sheet of each
    card per language, or more."""
    return plan_with_floors("wide_joint_writer_cards", CARD_FLOORS)


@pytest.fixture(scope="module")
def heading_plan() -> list[WideSheet]:
    """A plan with a test floor for the two document types with a heading name (wide_sheets.HEADING_NAMES): 2 sheets of each per
    language, or more."""
    return plan_with_floors("wide_joint_writer_headings", HEADING_FLOORS)


FOP_VALUE = re.compile(r"CC(VI|CA|AX)(\d{15,16})/(\d{4})")
CARD_CLASSES = ("PAYMENT_CARD", "CARD_EXPIRY", "CARD_SECURITY_CODE")
AFTER_FOP = "text after the last span of a FOP line"


def test_the_form_of_payment_of_a_pnr_sheet_has_both_labels_and_ends_its_line(card_plan):
    """Item 5 of the final step, with the makers (a PNR takes only the format registry_finance.FOP_CARD_FORMAT of a card number, under
    the cue FOP: "CC<scheme><number>/<MMYY>" with the number and the expiry as its pieces) and the sheet builder (the value is placed,
    and the sheet holds no other card value). The made-up text of each PNR sheet with a card, with the value on a line of the form of
    payment: the line has exactly the PAYMENT_CARD span and the CARD_EXPIRY span, and it passes the check of the line. The number in
    another shape is no copy ("value missing"), and a tail behind the value rejects the text (check_fop_lines). The writer prompt says
    that the value is copied whole and that nothing follows it on its line. This test replaces the test of item S3 of batch 5 (the
    number alone, found right after the card code)."""
    assert registry_finance.SYNTAX_TAGS["PNR"]["payment_card_number"] == {registry_finance.FOP_CARD_FORMAT: (wide_write.FOP_CUE,)}
    cards = [(made, held) for made in card_plan if made.document_type == PNR for held in made.values if held.entity_type == "payment_card_number"]
    assert len(cards) >= 6
    for made, held in cards:
        shape = FOP_VALUE.fullmatch(held.text)
        assert shape and (held.format, held.cue, held.match, held.insert, held.block) == (registry_finance.FOP_CARD_FORMAT, "FOP", "placed_occurrence", False, None), made.id
        number, expiry = shape.group(2), shape.group(3)
        wanted = [(number, "PAYMENT_CARD", "payment_card_number"), (expiry, "CARD_EXPIRY", "card_expiry_date")]
        assert [(held.text[piece.start:piece.end], piece.label_class, piece.entity_type) for piece in held.pieces] == wanted, made.id
        assert not [other.key for other in made.values if other is not held and any(piece.label_class in CARD_CLASSES for piece in other.pieces)], made.id
        prompt = wide_write.writer_prompt(made)  # the writer is told to copy the value whole and to end the line there (the note of the taxonomy)
        assert f'A phrase: copy it whole, and write "{number}"; "{expiry}" nowhere else.' in prompt and "nothing follows it on its line" in prompt, made.id
        base = made_up(made)
        assert base.count(f"\n{held.text}\n") == 1, made.id
        for line, reason in ((f"FOP {held.text}", None), (f"5 FOP {held.text}  ", None), (f"FOP CC VI {number}", "value missing: payment_card_number"),
                             (f"FOP CC{shape.group(1)}{number}", "value missing: payment_card_number"), (f"FOP {held.text}/N123", AFTER_FOP),
                             (f"FOP {held.text}/EXP", AFTER_FOP), (f"FOP {held.text} EXP 1128", AFTER_FOP)):
            final, inserted, _, _ = wide_write.insert(base.replace(f"\n{held.text}\n", f"\n{line}\n"), made)
            if reason and reason != AFTER_FOP:
                with pytest.raises(Rejected, match=reason):
                    wide_write.label(final, made, inserted)
                continue
            types = wide_write.label(final, made, inserted)
            assert [(final[span.start:span.end], span.label, kind) for span, kind in types.items() if span.label in CARD_CLASSES] == wanted, (made.id, line)
            if reason:
                with pytest.raises(Rejected, match=AFTER_FOP):
                    wide_write.check_fop_lines(final, made, types)
            else:
                wide_write.check_fop_lines(final, made, types)


HEADING_NOUNS = {"en": {"ADVOCATE GENERAL"}, "fr": {"AVOCAT GÉNÉRAL"}, "es": {"ABOGADO GENERAL", "ABOGADA GENERAL"}, "de": {"GENERALANWALTS", "GENERALANWÄLTIN"},
                 "it": {"AVVOCATO GENERALE"}, "pt": {"ADVOGADO-GERAL", "ADVOGADA-GERAL"}}


def test_the_heading_of_a_case_law_sheet_has_its_title_and_its_surname_labelled(heading_plan):
    """Item 6 of the final step, with the sheet builder (wide_sheets._heading_name: the heading name has the job noun of its title as
    an OCCUPATION piece before the surname). In the made-up text of each sheet of a plan with a heading name: the line of the heading
    has the OCCUPATION span on the noun and the PERSON_NAME span on the surname, and the noun alone on a line of its own has no span
    from the sheet."""
    headings = [(made, held) for made in heading_plan if made.document_type in wide_sheets.HEADING_NAMES for held in made.values
                if held.entity_type == wide_sheets.HEADING_TYPE and held.format == wide_sheets.HEADING_FORMAT and held.text.startswith(wide_sheets.HEADING_TITLES[made.lang])]
    assert len(headings) >= 12 and {made.lang for made, _ in headings} == set(HEADING_NOUNS)
    for made, held in headings:
        title, name = held.pieces
        noun, surname = held.text[title.start:title.end], held.text[name.start:name.end]
        assert (title.start, title.label_class, title.entity_type, name.end) == (0, "OCCUPATION", wide_sheets.HEADING_TITLE_TYPE, len(held.text)), made.id
        assert noun in HEADING_NOUNS[made.lang] and surname == made.persons[held.person].family.upper() and wide_write.has_carrier(held), made.id
        base = made_up(made)
        assert base.count(f"\n{held.text}\n") == 1, made.id
        final, inserted, _, _ = wide_write.insert(base + noun + "\n", made)
        types = wide_write.label(final, made, inserted)
        start = final.index(f"\n{held.text}\n") + 1
        in_heading = [(final[span.start:span.end], span.label, kind) for span, kind in types.items() if start <= span.start < start + len(held.text)]
        # the type of the name span is the one of the first sheet value that holds the surname (an allowed form of the full name)
        assert [found[:2] for found in in_heading] == [(noun, "OCCUPATION"), (surname, "PERSON_NAME")] and in_heading[0][2] == wide_sheets.HEADING_TITLE_TYPE, made.id
        assert not [span for span in types if span.start >= len(final) - len(noun) - 1], made.id


def test_a_printed_card_of_a_plan_gets_the_note_of_a_printed_label_and_is_no_message_of_a_person(card_plan):
    """Item S9 of batch 5, with the sheet builder (wide_sheets.PRINTED_CARDS): each sheet of a pharmacy label, a card receipt or a
    shipping label has the layout line of a printed label, no variation of speech recognition and a formal or neutral register."""
    held = Counter()
    for made in card_plan:
        if made.document_type not in wide_sheets.PRINTED_CARDS:
            continue
        held[made.document_type] += 1
        prompt = wide_write.writer_prompt(made)
        assert f"Layout: {wide_write.PRINTED_CARD_NOTE}.\n" in prompt and "one short message: an SMS" not in prompt, made.id
        assert wide_write.LOWER_CASE_VARIATION not in made.writer_variations, made.id
        assert made.topic.endswith(("Register: formal.", "Register: neutral.")), (made.id, made.topic)
    assert set(held) == wide_sheets.PRINTED_CARDS and min(held.values()) >= 6, held
