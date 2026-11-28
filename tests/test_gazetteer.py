import json

import pytest

from piily.synth import gazetteer

LANGUAGES = ("en", "fr", "es", "de", "it", "pt")
COUNTRY_KEYS = ("AR", "AT", "AU", "BE", "BR", "CA", "CH_DE", "CH_FR", "CO", "DE", "ES", "FR", "GB", "IE", "IT", "MX", "PT", "QC", "US")


@pytest.fixture(scope="module")
def data() -> dict:
    return json.loads(gazetteer.PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize(("name", "kind"), [
    ("Bayern", "region_or_state"), ("Bavière", "region_or_state"), ("Bavaria", "region_or_state"), ("Baviera", "region_or_state"),
    ("Ontario", "region_or_state"), ("Nordrhein-Westfalen", "region_or_state"), ("Valle d'Aosta", "region_or_state"),
    ("Brasil", "country"), ("Deutschland", "country"), ("Niederlanden", "country"), ("Estados Unidos Mexicanos", "country"),
    ("Europe", "supranational_area"), ("Schengen", "supranational_area"), ("Benelux", "supranational_area"),
    ("Mercosur", "supranational_area"), ("EU", "supranational_area"),
])
def test_a_country_a_first_level_region_and_a_larger_area_have_their_kind(name: str, kind: str) -> None:
    assert gazetteer.kind(name) == kind


@pytest.mark.parametrize("name", ["Berlin", "Hamburg", "Wien", "Genève", "Zürich", "Luxembourg", "New York", "Madrid", "São Paulo",
                                  "Rio de Janeiro", "Buenos Aires", "Québec"])
def test_a_name_that_is_also_a_town_has_no_kind(name: str) -> None:
    assert gazetteer.kind(name) is None


@pytest.mark.parametrize("name", ["Haute-Savoie", "Burgos", "West Yorkshire", "Montérégie", "Lyon", "Oberbayern", "RM", "FRA", "", "Norte"])
def test_a_place_below_the_first_level_a_code_and_a_town_have_no_kind(name: str) -> None:
    assert gazetteer.kind(name) is None


@pytest.mark.parametrize(("name", "country"), [
    ("Bern", "CH_DE"), ("Berne", "CH_FR"), ("Zürich", "CH_DE"), ("ZURICH", "CH_DE"), ("Buenos Aires", "AR"), ("Québec", "QC"), ("Quebec", "CA"),
    ("Salzburg", "AT"), ("Victoria", "AU"), ("Oaxaca", "MX"), ("Leiria", "PT"), ("Norte", "PT"), ("Centro", "PT"), ("Sul", "BR"), ("Norte", "BR"),
    ("Aargau", "CH_DE"), ("Bayern", "DE"), ("Madrid", "ES"),
])
def test_a_name_of_the_region_list_of_its_state_is_a_region_also_when_it_is_a_tie_name(name: str, country: str) -> None:
    assert gazetteer.region_of(name, country)


@pytest.mark.parametrize(("name", "country"), [
    ("Luxembourg", "BE"), ("Córdoba", "ES"), ("Granada", "ES"), ("Bern", "DE"), ("Zürich", "AT"), ("Haute-Savoie", "FR"), ("Lyon", "FR"),
    ("Centro", "BR"), ("Sul", "PT"), ("Norte", "ES"), ("Bayern", "AT"), ("", "DE"), ("Kanton Bern", "CH_DE"),
])
def test_a_tie_name_of_another_state_and_a_place_below_the_first_level_are_no_region_of_the_state(name: str, country: str) -> None:
    assert not gazetteer.region_of(name, country)


def test_a_plain_word_that_is_an_area_of_a_state_has_no_kind_and_the_state_of_a_country_key() -> None:
    assert [gazetteer.kind(name) for name in ("Norte", "Sul", "Centro")] == [None, None, None]
    assert [gazetteer.state(key) for key in ("CH_DE", "CH_FR", "QC", "CA", "DE")] == ["CH", "CH", "CA", "CA", "DE"]


def test_the_whole_name_is_matched_without_case_accents_and_hidden_characters() -> None:
    assert gazetteer.kind("BAYERN") == "region_or_state"
    assert gazetteer.kind("REPUBLICA ARGENTINA") == "country" and gazetteer.kind("MEXICO") == "country"  # capitals without the accent
    assert gazetteer.kind("França") == "country" and gazetteer.kind("Franca") is None  # in lower case the accent counts: a town of Brazil
    assert gazetteer.kind("GENEVE") is None and gazetteer.kind("QUEBEC") is None  # a tie name stays a tie without its accent
    assert gazetteer.kind(" Basili\u00adcata ") == "region_or_state"  # soft hyphen of a post transform
    assert gazetteer.kind("Valle d\u2019Aosta") == "region_or_state"  # typographic apostrophe
    assert gazetteer.kind("Munster") == "region_or_state" and gazetteer.kind("Münster") is None  # the umlaut is a letter of its own
    assert gazetteer.kind("OBERÖSTERREICH") == "region_or_state" and gazetteer.kind("Kärnten") == "region_or_state"
    assert gazetteer.kind("Bayern München") is None
    assert gazetteer.kind("in Bayern") is None


def test_every_state_of_the_country_keys_has_a_name_in_each_language(data: dict) -> None:
    assert tuple(sorted(data["states"])) == COUNTRY_KEYS
    for key, names in data["states"].items():
        assert tuple(names) == LANGUAGES, key
        for name in names.values():
            assert gazetteer.kind(name) == "country", (key, name)


def test_every_country_name_of_the_pools_is_in_the_file(data: dict) -> None:
    known = set(data["countries"])
    for lang in LANGUAGES:
        pool = json.loads((gazetteer.PATH.parents[1] / "pools_wide" / f"lang_{lang}.json").read_text(encoding="utf-8"))
        entries = pool["lists"]["country"]["entries"]
        names = {entry["value"] for entry in entries if entry["stratum"] != "iso"}
        assert len(names) > 150 and names <= known, (lang, sorted(names - known)[:5])
        # A code of three letters is in the file only as the short name of a state or of a union (USA, EUA).
        codes = {entry["value"] for entry in entries if entry["stratum"] == "iso"}
        assert all(gazetteer.kind(code) is None for code in codes - {"USA"}), lang


def test_no_tie_name_is_typed_and_every_region_list_belongs_to_a_state(data: dict) -> None:
    assert len(data["ties"]) > 50
    assert all(gazetteer.kind(name) is None for name in data["ties"])
    states = {key.split("_")[0] for key in COUNTRY_KEYS} - {"QC"}  # Québec is a province of Canada; both Swiss keys are one state
    assert set(data["regions"]) == states and len(states) == 17
    for names in data["regions"].values():
        assert all(gazetteer.kind(name) in ("region_or_state", "country", None) for name in names)
    typed = [name for names in data["regions"].values() for name in names if gazetteer.kind(name) == "region_or_state"]
    assert len(typed) > 400
