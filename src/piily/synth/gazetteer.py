"""Which place names are a country, a first-level region of a state or a larger area: the border between LOCATION and
REGION_OR_COUNTRY that code can decide without the text around the name.

The names stand in data/synth/gazetteer/v1.json (made by results/logs/v2_build/remap/make_gazetteer.py):
- "countries": the country names of the pool lists in en, fr, es, de, it, pt, with the official long names and the short forms
  of the 17 states of the project (USA, UK). The codes of three letters of a form (FRA) are not in the file: a code of two or
  three letters can also be a region, an airport or a word.
- "regions": the first level of each of the 17 states (state, province, Land, canton, region, comunidad autónoma), with the
  local name and the common names in the six languages, and a few areas of a state that are larger than its first level
  (Patagonia, Suisse romande). A département, a county, a province of Spain or of Belgium and a region of Québec are below
  the first level: they are not in the file, and a place that is not in the file is a LOCATION.
- "areas": continents and unions of states (Europe, EU, Schengen, Benelux, Mercosur).
- "ties": names that are also a town (Berlin, Genève, New York, Luxembourg) or a plain word (Norte, Centro). The name alone does
  not say which one the text means, so kind() gives None and the text decides (the kind step of the annotator).

region_of() answers for a value that the sheet gives as a region (the entity type region_or_state of an old document): there
the type says that the name is no town, so a tie name of the region list of its state is a region (Kanton: Bern).

kind() matches the whole name without case. Accents count (Franca is a town of Brazil, França a country), but for a name in
capitals, which is often written without them (REPUBLICA ARGENTINA).
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "synth" / "gazetteer" / "v1.json"
COUNTRY, REGION, AREA = "country", "region_or_state", "supranational_area"
HIDDEN = re.compile("[\u00ad\u200b\u200c\u200d\u2060\ufeff]")  # soft hyphen and zero-width characters
SIGNS = str.maketrans({"\u2019": "'", "\u2018": "'", "\u2013": "-", "\u2014": "-", "\u2011": "-", "\u00a0": " ", "\u202f": " "})  # apostrophes, dashes, hard spaces


UMLAUT = re.compile("([aouAOU])\u0308")  # ä, ö, ü after the Unicode decomposition


def normal(name: str) -> str:
    """The name without case and hidden characters, with plain apostrophes, hyphens and spaces."""
    return " ".join(HIDDEN.sub("", name).translate(SIGNS).casefold().split())


def folded(name: str) -> str:
    """normal(name) without accents. The umlauts stay: Münster is a town and Munster a province of Ireland."""
    plain = UMLAUT.sub("\\1\ue000", unicodedata.normalize("NFKD", normal(name)))
    letters = "".join(character for character in plain if not unicodedata.combining(character)).replace("\ue000", "\u0308")
    return unicodedata.normalize("NFC", letters)


@cache
def _kinds() -> tuple[dict[str, str | None], dict[str, str | None]]:
    """Name -> kind, by normal(name) and by folded(name). A tie has the kind None. A name that is a country and a region
    (Georgia) is a country."""
    data = json.loads(PATH.read_text(encoding="utf-8"))
    exact: dict[str, str | None] = {}
    without_accents: dict[str, str | None] = {}
    for kind, names in ((AREA, data["areas"]), (REGION, [name for names in data["regions"].values() for name in names]),
                        (COUNTRY, data["countries"]), (None, data["ties"])):
        exact.update({normal(name): kind for name in names})
        without_accents.update({folded(name): kind for name in names})
    return exact, without_accents


def state(country: str) -> str:
    """The state of a country key of the taxonomy: both Swiss keys are one state, and Québec is a province of Canada."""
    return "CA" if country == "QC" else country.split("_")[0]


@cache
def _regions() -> dict[str, tuple[frozenset[str], frozenset[str]]]:
    """State -> the names of its region list, by normal(name) and by folded(name)."""
    regions = json.loads(PATH.read_text(encoding="utf-8"))["regions"]
    return {key: (frozenset(map(normal, names)), frozenset(map(folded, names))) for key, names in regions.items()}


def region_of(name: str, country: str) -> bool:
    """True if the whole name is a first-level region or a larger area of the state of this country key, also when it is a tie
    name (Bern in a Swiss document, Buenos Aires in an Argentine one). For a name that is known to be a region, not a town.
    Case and accents as in kind()."""
    exact, without_accents = _regions().get(state(country), (frozenset(), frozenset()))
    return normal(name) in exact or name.isupper() and folded(name) in without_accents


def kind(name: str) -> str | None:
    """ "country", "region_or_state" or "supranational_area" when the whole name is one; None for a tie name and for every other string.

    The match is without case. A name in capitals also matches without its accents (REPUBLICA ARGENTINA, MEXICO); in lower case the
    accents count: Franca is a town of Brazil and França a country.
    """
    exact, without_accents = _kinds()
    key = normal(name)
    if key in exact:
        return exact[key]
    return without_accents.get(folded(name)) if name.isupper() else None
