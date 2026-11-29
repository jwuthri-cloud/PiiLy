"""Joint tests of package sampler-2 (build round 5, the step after gate G3). They need what another package of the step gives:
the lists of package lists-2 (taxonomy.MUST_HOLD) and the makers of package ids-2 (government.py). The final step before the run of
30,000 sheets (2026-11-28) adds the joint test of its item 5: it needs the form of payment of package makers
(registry_finance.FOP_CARD_FORMAT). No network and no model call."""

import random
import re
from collections import Counter

import pytest

from piily.synth import taxonomy, train_sheets, wide_sheets, wide_write
from piily.synth.makers import registry_finance

LANGUAGE = {country: lang for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
SCHENGEN = ("FR", "BE", "CH_FR", "ES", "DE", "AT", "CH_DE", "IT", "PT")  # the country keys with a verified format of the visa sticker
VISA_PAGE = "immigration_visa_page_scan"


def visa_page_drafts(country: str, seeds: int) -> list[wide_sheets._Draft]:
    """The complete drafts of a visa page of the country, as the sampler builds a named sheet."""
    return complete_drafts(VISA_PAGE, country, seeds)


def complete_drafts(document_id: str, country: str, seeds: int) -> list[wide_sheets._Draft]:
    """The complete drafts of a document type in a country, as the sampler builds a named sheet."""
    document, pools, complete = taxonomy.DOCUMENT[document_id], train_sheets.load_pools()[country], []
    for seed in range(seeds):
        rng = random.Random(seed)
        draft = wide_sheets._Draft(rng, wide_sheets.Quota.of(LANGUAGE[country], 100, {}), country, document, "named", pools, wide_sheets._age_options(rng, document)[0])
        draft.fill()
        if draft.complete():
            complete.append(draft)
    return complete


@pytest.mark.parametrize("country", SCHENGEN)
def test_the_visa_page_of_a_schengen_state_holds_the_number_of_the_visa(country):
    """Decision 11 of the lead after gate G3: 0 of 35 coherent Schengen drafts of the visa page held visa_number (6 of 119 complete
    drafts on the tree before this step, 20 seeds in 9 country keys). The number is a must-hold of the page (package lists-2), and
    the zone holds the same number (package ids-2). The must-hold costs no draft: 119 of 180 are complete before and after."""
    assert "visa_number" in taxonomy.MUST_HOLD[VISA_PAGE] and taxonomy.CORE_TYPES[VISA_PAGE] == ("mrz_td2_or_visa",)
    drafts = visa_page_drafts(country, 20)
    assert len(drafts) >= 8, len(drafts)  # 10 to 17 of 20 in the nine country keys
    for draft in drafts:
        held = {value.type_id: value.made for value in draft.values}
        assert {"visa_number", "mrz_td2_or_visa", "passport_other_country", "nationality_or_citizenship"} <= set(held), sorted(held)
        assert held["visa_number"].value in held["mrz_td2_or_visa"].value  # one sticker: the number stands in line 2 of the zone


def test_the_visa_page_of_a_country_without_a_visa_format_is_still_built():
    """A must-hold type that the country does not serve is skipped: the visa page of the other countries holds the zone and no number
    of the visa (no confirmed format there)."""
    complete = 0
    for country in ("GB", "IE", "AR", "BR", "MX"):
        assert "visa_number" not in wide_sheets._sheet_types(VISA_PAGE, country, LANGUAGE[country])
        drafts = visa_page_drafts(country, 20)
        assert all("mrz_td2_or_visa" in {value.type_id for value in draft.values} for draft in drafts), country
        complete += len(drafts)
    assert complete >= 45, complete  # 58 of 100 before and after the must-hold (6 of 20 in the United Kingdom)


# ---------- the final step before the run of 30,000 sheets (2026-11-28), item 5: the form of payment of a reservation ----------

PNR, CARD = "travel_pnr_dump", "payment_card_number"
CARD_FACTS = {"card_expiry_date", "card_security_code", "card_last_digits"}  # the types that read the digits of the card value of the sheet


def test_the_form_of_payment_of_a_reservation_is_one_placed_value_with_two_pieces():
    """Final step, item 5 (lead decision E3 of 2026-11-28; pilot 5b: 4 PNR documents "value missing: payment_card_number", 6 of 38
    FOP lines with a glued tail). The card of a PNR sheet is one value "CC<scheme><number>/<MMYY>" under the tag FOP, with a piece
    for the card number and one for the expiry date. The sheet gives it the match "placed_occurrence" (the nearest design of the
    design note): its pieces have a label only inside a copy of the whole text, so the four digits of the expiry at another place
    (a flight time) are never a CARD_EXPIRY span. A PNR sheet holds no expiry date, security code or last digits of its own: no
    maker reads the digits of this value. A card number of every other document type keeps the match of its entity type."""
    assert not CARD_FACTS & set(taxonomy.DOCUMENT[PNR].entity_types) and taxonomy.ENTITY[CARD].match == "every_occurrence"
    schemes = Counter()
    for country in taxonomy.COUNTRY_KEYS:
        for draft in complete_drafts(PNR, country, 12):
            sheet = draft.sheet("s", frozenset())
            wide_write.check_sheet(sheet)  # a placed value has a carrier
            assert not CARD_FACTS & {value.entity_type for value in sheet.values}, (country, sheet.values)
            cards = [value for value in sheet.values if value.entity_type == CARD]
            assert len(cards) <= 1, (country, cards)
            for value in cards:
                code, number = re.fullmatch(r"CC(VI|CA|AX)(\d{15,16})/\d{4}", value.text).groups()
                assert [(piece.start, piece.end, piece.label_class, piece.entity_type) for piece in value.pieces] == [
                    (4, 4 + len(number), "PAYMENT_CARD", CARD), (len(value.text) - 4, len(value.text), "CARD_EXPIRY", "card_expiry_date")], value
                assert (value.match, value.format, value.cue, value.block, value.insert, value.forms, value.required) == (
                    "placed_occurrence", registry_finance.FOP_CARD_FORMAT, "FOP", None, False, [], True), value
                assert wide_sheets._value_types(value) == (CARD, "card_expiry_date")
                schemes[code] += 1
    assert sum(schemes.values()) >= 150 and set(schemes) == {"VI", "CA", "AX"}, schemes
    cards = 0  # only this form is a placed value: a card number of another document type has one piece and the match of its entity type
    for document_id, country in (("payments_card_support_chat", "GB"), ("payments_card_by_phone", "FR"), ("payments_leaking_log", "DE"), ("travel_agent_chat", "ES")):
        for draft in complete_drafts(document_id, country, 12):
            for value in draft.sheet("s", frozenset()).values:
                if value.entity_type == CARD and value.pieces:
                    assert value.match == "every_occurrence" and value.format != registry_finance.FOP_CARD_FORMAT and len(value.pieces) == 1, (document_id, value)
                    cards += 1
    assert cards >= 20, cards
