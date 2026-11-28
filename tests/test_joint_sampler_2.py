"""Joint tests of package sampler-2 (build round 5, the step after gate G3). They need what another package of the step gives:
the lists of package lists-2 (taxonomy.MUST_HOLD) and the makers of package ids-2 (government.py). No network and no model call."""

import random

import pytest

from piily.synth import taxonomy, train_sheets, wide_sheets

LANGUAGE = {country: lang for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
SCHENGEN = ("FR", "BE", "CH_FR", "ES", "DE", "AT", "CH_DE", "IT", "PT")  # the country keys with a verified format of the visa sticker
VISA_PAGE = "immigration_visa_page_scan"


def visa_page_drafts(country: str, seeds: int) -> list[wide_sheets._Draft]:
    """The complete drafts of a visa page of the country, as the sampler builds a named sheet."""
    document, pools, complete = taxonomy.DOCUMENT[VISA_PAGE], train_sheets.load_pools()[country], []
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
