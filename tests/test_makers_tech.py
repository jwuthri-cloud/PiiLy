"""Tests of the value makers of the technical classes (piily.synth.makers.tech).

The checks here are written from the public rules, not copied from the makers: check digits come from
tests/test_taxonomy.py, shapes are regular expressions, structures are decoded with the standard library.
The values of other modules that a maker reads from the sheet (phone, network name, login, password, e-mail
address, company name) are written here by hand. One test needs another maker module: the role mailbox of an
organisation comes from makers/contact.py, to check that it shows the same domain as the values of this module.
"""

import base64
import datetime
import functools
import hashlib
import importlib
import ipaddress
import json
import random
import re
import urllib.parse
import zlib
from collections import Counter

import pytest
from test_taxonomy import CHECKS, french_rio

from piily.synth import makers, taxonomy
import dataclasses

from piily.synth.makers import Context, Made, Person, common
from piily.synth.train_sheets import load_pools

tech = importlib.import_module("piily.synth.makers.tech")
makers.load_all()  # the tests of the organisation of a sheet read the role mailbox that makers/contact.py makes

SCOPE_CLASSES = ("API_KEY_TOKEN", "PASSWORD", "PRIVATE_KEY", "USERNAME", "DEVICE_ID", "PIN_OR_CODE", "PROFILE_URL", "IP_ADDRESS", "ONLINE_ID", "URL",
                 "HOSTNAME")
SCOPE = [entity.id for entity in taxonomy.ENTITY_TYPES
         if entity.label_class in SCOPE_CLASSES and entity.source == "sheet" and taxonomy.status(entity.id) != "planned"]
COUNTRIES = taxonomy.COUNTRY_KEYS
LANGUAGES = tuple(taxonomy.LANGUAGE_COUNTRIES)
LANGUAGE_OF = {country: language for language, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
SERVED = [(entity_id, country) for entity_id in SCOPE for country in COUNTRIES if makers.serves(entity_id, country, LANGUAGE_OF[country])]
# The layouts of the three kinds: outside a field, in a 'label: value' field, in a cell.
LAYOUTS = {"prose": ("prose", "email", "chat", "code", "log"), "field": tuple(sorted(makers.FIELD_LAYOUTS)), "cell": tuple(sorted(makers.CELL_LAYOUTS))}
POOLS = load_pools()
TODAY = datetime.date(2026, 11, 24)
DRAWS = 300
MIN_DIFFERENT = 50
NEVER_LABELLED = set(taxonomy.NEVER_LABELLED_CONSTANTS) | set(taxonomy.NEVER_LABELLED_ADDRESSES)
NO_PRODUCT = {("payment_handle", country) for country in ("CA", "QC", "MX", "AR", "CO")}  # no payment service of the formats serves these countries
# Pairs with a format in the taxonomy and no field labels in the pool: not served until a label run asks the labels (rule C11). None since
# the label step of build round 5 gave the Italian labels of the code of a prescription.
WITHOUT_LABELS = {(entity_id, country) for entity_id in SCOPE for country in (taxonomy.ENTITY[entity_id].countries or COUNTRIES)
                  if country not in common._type_labels(LANGUAGE_OF[country]).get(entity_id, {})}
RIO = "FR RIO of a mobile line, 12 characters = operator 2 + E or P + contract 6 + key 3 (the example goes with the number 06 39 98 12 34)"
QR = "QR payload (only the P part)"
PLACE = {"city": "Bergamo", "postcode": "24121", "region": "BG"}


def some_person(rng: random.Random, country: str) -> Person:
    pools = POOLS[country]
    sex = rng.choice("FM")
    birth = datetime.date(rng.randint(1940, 2006), rng.randint(1, 12), rng.randint(1, 28))
    return Person(rng.choice(pools["given_female" if sex == "F" else "given_male"]), rng.choice(pools["surname"]), sex, birth, rng.choice(pools["place"]))


def sheet_values(rng: random.Random, country: str) -> dict[str, Made]:
    """Values of other makers that a sheet can hold: a network name, a login, a password, an e-mail address and, in France, a phone number."""
    values = {
        "wifi_ssid": makers.whole(f"Livebox-{rng.randrange(16 ** 4):04X}", "router default", "SSID"),
        "login_name": makers.whole(f"sheet.login{rng.randrange(1000)}", "dotted", "login"),
        "password_human_chosen": makers.whole(f"Sheet{rng.randrange(10000)}!", "word + digits + symbol", "password"),
        "email_address_personal": makers.whole(f"sheet{rng.randrange(1000)}@example.org", "plain", "e-mail"),
    }
    if country == "FR":
        pairs = [f"{rng.randrange(100):02d}" for _pair in range(4)]
        form = rng.choice(("06 {} {} {} {}", "+33 6 {} {} {} {}", "07.{}.{}.{}.{}", "01 {} {} {} {}"))
        values["phone_fr"] = makers.whole(form.format(*pairs), "mobile in pairs", "Tél.")
    return values


def context_for(country: str, person: Person, layout: str, values: dict[str, Made] | None = None) -> Context:
    return Context(LANGUAGE_OF[country], country, layout, person, POOLS[country], TODAY, values or {})


def draw(entity_id: str, country: str, seed: int, kind: str = "prose", person: Person | None = None, count: int = DRAWS) -> list[tuple[Made, Context]]:
    """`count` values through makers.make() on the layouts of one kind, each for another person (or for `person`). Every third document
    holds sheet values of other makers."""
    rng = random.Random(f"{entity_id}/{country}/{kind}/{seed}")
    draws = []
    for index in range(count):
        values = sheet_values(rng, country) if index % 3 == 0 else None
        context = context_for(country, person or some_person(rng, country), rng.choice(LAYOUTS[kind]), values)
        draws.append((makers.make(entity_id, rng, context), context))
    return draws


@functools.cache
def drawn(entity_id: str, country: str) -> tuple[tuple[Made, Context], ...]:
    """300 values outside a field or a cell."""
    return tuple(draw(entity_id, country, seed=0))


def string(entity_id: str, made: Made) -> str:
    """The string of the entity type in a Made: its one piece, or the whole value when the value is split in lines or in a name and a host."""
    own = [made.text[part.start:part.end] for part in makers.pieces(entity_id, made) if part.entity_type == entity_id]
    return own[0] if len(own) == 1 and entity_id != "hostname_personal_device" else made.value


def of_format(entity_id: str, description: str) -> list[str]:
    """The strings of one format, from the draws of every served country."""
    return [string(entity_id, made) for country in COUNTRIES if (entity_id, country) in SERVED for made, _ in drawn(entity_id, country) if made.format == description]


def descriptions(entity_id: str) -> set[str]:
    return {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)}


def fold(text: str) -> str:
    return common.latin(text).lower()


# ---------- the contract of the task ----------

def test_every_type_of_the_scope_has_a_maker_of_this_module():
    assert len(SCOPE) == 78  # 66 of label space v1 and the 12 types of build round 5 (NEW_TYPES)
    assert set(SCOPE) == set(tech.FORMATS)
    assert not [entity_id for entity_id in SCOPE if entity_id not in makers.MAKERS]
    assert set(tech.READS) <= set(SCOPE) and all(makers.AFTER[entity_id] == sources for entity_id, sources in tech.READS.items())


def test_the_tables_name_the_formats_of_the_taxonomy():
    for entity_id, table in tech.FORMATS.items():
        assert set(table) == descriptions(entity_id), entity_id
    for entity_id, names in tech.FORMAT_NAMES.items():
        for start, (pattern, _label) in names.items():
            assert not start or any(description.startswith(start) for description in tech.FORMATS[entity_id]), (entity_id, start)
            re.compile(pattern)
    for entity_id, description in tech.RARE_FORMATS:
        assert description in tech.FORMATS[entity_id]


def test_the_phrases_of_the_codes():
    for key, table in tech.CARRIERS.items():
        for labels, phrases in table.values():
            assert len(set(phrases)) >= 3 and all(phrase.count("{}") == 1 and phrase.partition("{}")[0].strip() for phrase in phrases), key
            assert labels and (key == "pwd" or len(set(labels)) >= 3) and not [label for label in labels if "{" in label or label != label.strip()], key


def test_serves_is_true_exactly_where_make_gives_a_value():
    rng = random.Random(0)
    for entity_id in SCOPE:
        open_countries = taxonomy.ENTITY[entity_id].countries or COUNTRIES
        for country in COUNTRIES + ("NL",):
            for language in LANGUAGES + ("nl",):
                expected = country in open_countries and LANGUAGE_OF.get(country) == language and bool(taxonomy.formats_for(entity_id, country, language))
                expected = expected and (entity_id, country) not in NO_PRODUCT | WITHOUT_LABELS
                assert makers.serves(entity_id, country, language) == expected, (entity_id, country, language)
                pools_of = country if country in POOLS else "FR"
                context = Context(language, country, rng.choice(taxonomy.LAYOUTS), some_person(rng, pools_of), POOLS[pools_of], TODAY)
                if expected:
                    makers.make(entity_id, rng, context)
                else:
                    with pytest.raises(ValueError):
                        makers.make(entity_id, rng, context)
    assert not makers.serves("eid_card_access_number", "BE", "fr") and not makers.serves("eid_card_access_number", "AT", "de")
    # the access number of an identity card: 4 of 19 countries; the access code of an electronic prescription: Germany and Italy
    assert not WITHOUT_LABELS
    assert len(SERVED) == 78 * 19 - 15 - 17 - len(NO_PRODUCT) == 1445


@functools.cache
def formats_of(entity_id: str, country: str) -> frozenset[str]:
    """The descriptions of the formats that the taxonomy gives a document of this country."""
    return frozenset(taxonomy.description_of(form) for form in taxonomy.formats_for(entity_id, country, LANGUAGE_OF[country]))


def check_made(entity_id: str, made: Made, context: Context, kind: str) -> None:
    """The rules of the maker interface that makers.make() does not check."""
    entity_type = taxonomy.ENTITY[entity_id]
    assert made.format in formats_of(entity_id, context.country)
    parts = makers.pieces(entity_id, made)
    assert any(part.entity_type == entity_id for part in parts)
    assert not [made.text[part.start:part.end] for part in parts if made.text[part.start:part.end] in NEVER_LABELLED]
    if kind != "prose" or entity_type.evidence == "cue":
        assert made.cue
    if kind == "prose" and made.text != made.value and entity_type.evidence == "cue":
        assert fold(made.cue) in fold(made.text)  # a syntax or a phrase shows its cue
    if kind != "prose" and made.text != made.value:
        assert made.text.startswith(f"{made.cue} : " if context.lang == "fr" else f"{made.cue}: ")  # a 'label: value' field
    assert made.insert == (len(made.text) > tech.INSERT_LENGTH or "\n" in made.text or (made.format == "glued to -p" and kind == "prose"))
    assert "\n" not in made.text or all(line == "" or any(made.text[part.start:part.end] == line for part in parts) for line in made.value.split("\n"))


@pytest.mark.parametrize(("entity_id", "country"), SERVED)
def test_300_draws_on_three_kinds_of_layout(entity_id, country):
    for kind in LAYOUTS:
        draws = drawn(entity_id, country) if kind == "prose" else draw(entity_id, country, seed=0, kind=kind)
        assert len(draws) == DRAWS
        for made, context in draws:
            check_made(entity_id, made, context, kind)
        assert len({string(entity_id, made) for made, _ in draws}) >= MIN_DIFFERENT
        if entity_id in CHECKS and entity_id != "sim_or_porting_code":  # the RIO has its own test: its key needs the phone number
            results = [CHECKS[entity_id](made.format, string(entity_id, made)) for made, _ in draws]
            assert not [string(entity_id, made) for (made, _), result in zip(draws, results, strict=True) if result is False]
            assert any(result is True for result in results)


@pytest.mark.parametrize("entity_id", SCOPE)
def test_every_format_is_made_in_some_country(entity_id):
    """Every format of the taxonomy, without the formats of a country that waits for its field labels (WITHOUT_LABELS: no pair today)."""
    served_formats = {description for country in COUNTRIES if (entity_id, country) in SERVED for description in formats_of(entity_id, country)}
    waiting = {description for other, country in WITHOUT_LABELS if other == entity_id for description in formats_of(entity_id, country)} - served_formats
    assert {made.format for country in COUNTRIES if (entity_id, country) in SERVED for made, _ in drawn(entity_id, country)} == descriptions(entity_id) - waiting


@pytest.mark.parametrize("entity_id", SCOPE)
def test_draws_are_deterministic(entity_id):
    country = "DE" if (entity_id, "DE") in SERVED else "FR"
    first = [made for made, _ in drawn(entity_id, country)[:40]]
    assert [made for made, _ in draw(entity_id, country, seed=0, count=40)] == first
    assert [made for made, _ in draw(entity_id, country, seed=1, count=40)] != first


@pytest.mark.parametrize("entity_id", SCOPE)
def test_very_short_and_very_long_names(entity_id):
    people = [Person("Li", "Wu", "F", datetime.date(1987, 3, 14), PLACE), Person("Ng", "Ek", "M", datetime.date(2001, 1, 1), PLACE),
              Person("Jean-François", "de la Tour d'Auvergne-Lauraguais", "M", datetime.date(1950, 12, 31), PLACE),
              Person("Øyvind", "Strauß-Łukasiewicz", "M", datetime.date(1999, 9, 9), PLACE)]
    for country in ("US", "FR", "MX", "DE", "IT", "BR"):
        for person in people:
            if (entity_id, country) in SERVED:
                for kind in LAYOUTS:
                    draw(entity_id, country, seed=3, kind=kind, person=person, count=20)


def test_formats_of_one_language_or_country_stay_there():
    made_in: dict[tuple[str, str], set[str]] = {}
    for entity_id, country in SERVED:
        for made, _ in drawn(entity_id, country):
            made_in.setdefault((entity_id, made.format), set()).add(country)
    german, french = {"DE", "AT", "CH_DE"}, {"FR", "BE", "CH_FR", "QC"}
    assert made_in["password_human_chosen", "German"] == german and made_in["asset_tag", "de"] == german and made_in["one_time_code", "German banking"] == german
    assert made_in["password_temporary", "fr"] == french and made_in["physical_access_code", "French digicode"] == french
    assert made_in["password_temporary", "en"] == {"US", "GB", "IE", "AU", "CA"}
    assert made_in["pin_numeric", "QC and MX word"] == {"QC", "MX"}
    assert made_in["social_profile_url", "Xing (DE, AT, CH)"] == german | {"CH_FR"}
    assert made_in["imei", "MEID of a CDMA phone (US, CA), 14 hex, the first 2 are A0 or higher"] == {"US", "CA", "QC"}
    assert made_in["login_name", "GB Government Gateway user ID, up to 12 characters, usually 12 digits"] == {"GB"}
    assert made_in["sim_or_porting_code", RIO] == {"FR"}
    assert {country for (entity_id, _), countries in made_in.items() if entity_id == "eid_card_access_number" for country in countries} == {"DE", "IT", "ES", "PT"}
    for entity_id in ("imsi", "iccid"):  # one format per country; Quebec and both Swiss keys share one
        for country in COUNTRIES:
            token = {"QC": "CA", "CH_FR": "CH", "CH_DE": "CH"}.get(country, country)
            assert {made.format.split(",")[0].split(" ")[0] for made, _ in drawn(entity_id, country)} == {token}


# ---------- cues, labels and carriers ----------

def test_field_labels_fit_the_format():
    """A label of the pool that names another format of the type is not used: no RIO under 'PUK', no MEID under 'IMEI'."""
    wrong = {
        ("sim_or_porting_code", "PUK, 8 digits"): r"rio|esim|activ|port|transfer", ("sim_or_porting_code", RIO): r"puk|esim|activ",
        ("imei", "15 digits"): r"imeisv|^meid|esn", ("imei", "IMEISV, 16 digits, no check digit"): r"meid|esn|imei\b",
        ("os_device_id", "Android ID, 16 hex"): r"udid|machine|hardware",
        ("cookie_or_tracking_id", "Meta, fb + subdomain index + creation time in ms + random number"): r"_ga|anonym",
        ("basic_auth_encoded", "basic auth header"): r"bearer|session|refresh", ("pin_numeric", "4 digits"): r"\bnip\b", ("one_time_code", "6 digits"): r"\btan\b",
        ("network_shared_secret", "SNMP"): r"radius|psk|pre.?shared", ("disk_recovery_key", "FileVault, 24 letters and digits, shown in 6 groups of 4"): r"bitlocker",
        ("eid_card_access_number", "DE transport PIN, 5 digits"): r"\bcan\b|zugangsnummer",
    }
    seen = Counter()
    for (entity_id, description), pattern in wrong.items():
        for country in COUNTRIES:
            if (entity_id, country) in SERVED:
                for made, _ in draw(entity_id, country, seed=5, kind="cell", count=150):
                    if made.format == description:
                        assert not re.search(pattern, fold(made.cue)), (entity_id, description, made.cue)
                        seen[entity_id, description] += 1
    assert set(seen) == set(wrong)


def test_a_label_in_a_written_text_is_no_key_name():
    for entity_id in ("imei", "password_temporary", "iccid", "backup_recovery_codes", "passphrase"):
        for country in ("US", "FR", "ES", "DE", "IT", "BR"):
            rng = random.Random(6)
            cues = {makers.make(entity_id, rng, context_for(country, some_person(rng, country), "letter")).cue for _ in range(80)}
            assert cues and not [cue for cue in cues if "_" in cue], (entity_id, country)


@pytest.mark.parametrize("country", ["US", "FR", "QC", "ES", "MX", "DE", "IT", "PT"])
@pytest.mark.parametrize("entity_id", ["pin_numeric", "one_time_code", "physical_access_code", "meeting_passcode", "eid_card_access_number"])
def test_a_code_stands_in_a_phrase_or_behind_its_label(entity_id, country):
    if (entity_id, country) not in SERVED:
        return
    language = LANGUAGE_OF[country]
    phrases = {phrase for table in tech.CARRIERS.values() if language in table for phrase in table[language][1]}
    carriers: dict[str, set[str]] = {}
    for made, _ in drawn(entity_id, country):
        assert made.text.count(made.value) == 1 and made.text != made.value and not made.parts
        carriers.setdefault(made.format, set()).add(made.text.replace(made.value, "{}"))
    assert all(len(forms) >= 3 for forms in carriers.values()), carriers
    assert set().union(*carriers.values()) <= phrases
    for made, context in draw(entity_id, country, seed=2, kind="field") + draw(entity_id, country, seed=2, kind="cell"):
        assert made.text == f"{made.cue}{' :' if context.lang == 'fr' else ':'} {made.value}"


def test_a_home_directory_path_stays_whole_in_a_field_and_a_cell():
    """The field labels of the pool name the path, so the content of the field is the path and the login is its one labelled piece."""
    for kind in ("field", "cell"):
        for made, context in draw("home_directory_login", "FR", seed=10, kind=kind, count=100):
            (login,) = [part for part in made.parts if part.label_class == "USERNAME"]
            assert made.value == made.text and re.fullmatch(r"(/home/|/Users/|C:\\Users\\|\\\\[a-z0-9-]+\\[a-z$]+\\).+", made.text)
            assert made.text[login.start:login.end].lower() == tech._login(context)
            assert not re.search(r"^nom d'utilisateur|^identifiant|^compte|username", fold(made.cue)), made.cue  # these labels name the login


def test_a_syntax_holds_no_unlabelled_host_login_or_address():
    """What stands around the pieces of a syntax: no IP address, no internal host name and no login of the person."""
    address = re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b|[0-9a-f]{1,4}(:[0-9a-f]{1,4}){3}")
    for entity_id in ("login_name", "connection_string_password", "inline_command_password", "home_directory_login", "wifi_key", "windows_or_directory_login"):
        for country in ("US", "FR", "DE"):
            for made, context in drawn(entity_id, country):
                parts = makers.pieces(entity_id, made)
                rest = "".join("\x00" if any(part.start <= index < part.end for part in parts) else char for index, char in enumerate(made.text))
                assert not address.search(rest), made.text
                assert tech._login(context) not in rest and not re.search(r"\.(internal|local|lan|intranet|corp)\b|\b(srv|db|web|app)-", rest), made.text


# ---------- shapes ----------

UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
SAFE = r"[A-Za-z0-9_-]"
CARD = r"[A-HJ-NP-Z2-9]"
LOGIN = r"[a-z]+(\.[a-z]+)?\d*"
# The mobile country code (ITU E.212) and the country calling code of each format of an IMSI and an ICCID, from the check rules of the taxonomy.
MOBILE = {"FR": ("208", "33"), "US": ("310", "1"), "GB": ("234", "44"), "IE": ("272", "353"), "AU": ("505", "61"), "CA": ("302", "1"), "BE": ("206", "32"),
          "CH": ("228", "41"), "ES": ("214", "34"), "MX": ("334", "52"), "AR": ("722", "54"), "CO": ("732", "57"), "DE": ("262", "49"), "AT": ("232", "43"),
          "IT": ("222", "39"), "PT": ("268", "351"), "BR": ("724", "55")}
ICCID_DIGITS = {country: 20 if country == "DE" else 19 for country in MOBILE}
# entity type -> description -> the shape of every string of that format
SHAPES = {
    "login_name": {"initial + surname": r"[a-z]+\d*", "dotted": r"[a-z]+\.[a-z]+\d*", "numbered": r"[uaxmpe]\d{5,7}", "in a shell prompt": LOGIN, "ssh target": LOGIN,
                   "GB Government Gateway user ID, up to 12 characters, usually 12 digits": r"[1-9]\d{11}"},
    "windows_or_directory_login": {"domain login": rf"[A-Za-z]+\\{LOGIN}", "UPN": rf"{LOGIN}@[a-z0-9.-]+", "LDAP uid": LOGIN, "Kerberos": rf"{LOGIN}@[A-Z0-9.-]+"},
    "home_directory_login": dict.fromkeys(("Linux", "macOS", "Windows", "share"), r"[A-Za-z]+(\.[A-Za-z]+)?\d*"),
    "social_handle": {"at-form": r"@\w{4,15}", "dotted": r"@[a-z]+\.[a-z]+\d*", "forum": r"u/[a-z]+[_-]?[a-z]+\d*", "federated": r"@[a-z_]+\d*@[a-z.]+",
                      "with platform cue": r"[a-z]+[._]?[a-z]*\d*"},
    "messaging_account_id": {"Matrix, @localpart:server, lower case": r"@[a-z0-9._=/-]+:[a-z0-9.-]+",
                             "Signal username, name + . + 2 or more digits": r"[a-z0-9_]{3,32}\.\d{2,}"},
    "gaming_handle": {"BattleTag, name of 3-12 letters or digits (not a digit first) + # + number": r"[A-Za-z][A-Za-z0-9]{2,11}#\d{4,5}",
                      "console name": r"\w{5,}", "in-game name": r"[A-Z][a-z]+[_-]?[A-Z][a-z]+\d*"},
    "payment_handle": {"cash tag": r"\$[A-Za-z]+\d*", "Venmo": r"@[A-Za-z]+(-[A-Za-z]+)?(-?\d+)?", "Revolut": r"@[a-z]+\d*"},
    "social_profile_url": {
        "LinkedIn": r"(https://)?(www\.)?linkedin\.com/in/[a-z]+-[a-z]+(-[0-9a-f]{8,9})?/?",
        "GitHub": r"(https://)?github\.com/[a-z]+(-[a-z]+)?\d*",
        "Instagram": r"(https://)?(www\.)?instagram\.com/[a-z]+[._]?[a-z]*\d*/?",
        "Facebook": r"(https://)?(www\.|m\.)?facebook\.com/profile\.php\?id=1000\d{11}",
        "Xing (DE, AT, CH)": r"https://www\.xing\.com/profile/[A-Za-z-]+_[A-Za-z-]+\d*",
    },
    "mac_address": {"colons": r"(?i)([0-9a-f]{2}:){5}[0-9a-f]{2}", "hyphens": r"(?i)([0-9a-f]{2}-){5}[0-9a-f]{2}", "Cisco form": r"([0-9a-f]{4}\.){2}[0-9a-f]{4}",
                    "randomised (locally administered)": r"(?i)[0-9a-f][26ae](:[0-9a-f]{2}){5}"},
    "imei": {"15 digits": r"\d{15}", "grouped": r"\d{2}([- ])\d{6}\1\d{6}\1\d", "IMEISV, 16 digits, no check digit": r"\d{16}",
             "MEID of a CDMA phone (US, CA), 14 hex, the first 2 are A0 or higher": r"[A-F][0-9A-F]{13}"},
    "imsi": {f"{country} (MCC {mobile_code})": rf"{mobile_code}\d{{12}}" for country, (mobile_code, _) in MOBILE.items()},
    "iccid": {f"{country}, {ICCID_DIGITS[country]} digits": rf"(?=(\d ?){{{ICCID_DIGITS[country]}}}$)89{calling_code[0]} ?{' ?'.join(calling_code[1:])}[\d ]+"
              for country, (_, calling_code) in MOBILE.items()},
    "esim_eid": {"32 digits, the last 2 are check digits (legacy EIDs start 89 + 3-digit country code)": r"89\d{30}"},
    "asset_tag": {"with prefix": r"([A-Z]{2,3}-)?[A-Z]{2,3}-\d{5,6}", "labelled": r"0{0,2}[1-9]\d{4,5}", "de": r"20\d\d-\d{5}"},
    "os_device_id": {"Android ID, 16 hex": r"[0-9a-f]{16}", "machine-id, 32 lower-case hex": r"[0-9a-f]{32}"},
    "advertising_id": {"Android (lower case UUID)": UUID, "Apple IDFA (upper case UUID)": UUID.upper()},
    "push_notification_token": {"APNs device token, usually 64 hex (the length can change)": r"[0-9a-f]{64}", "Expo": r"ExponentPushToken\[[A-Za-z0-9]{22}\]"},
    "cookie_or_tracking_id": {
        "Google Analytics, GA1 + domain depth + random number + Unix time in seconds": r"GA1\.[123]\.\d{9,10}\.\d{10}",
        "Meta, fb + subdomain index + creation time in ms + random number": r"fb\.[12]\.\d{13}\.\d{9,10}", "anonymous id of Segment, a UUID": UUID,
    },
    "browser_fingerprint": {"visitor id, 20 characters": r"[A-Za-z0-9]{20}", "32 hex": r"[0-9a-f]{32}"},
    "password_generated": {"16 random printable characters": r"[!-~]{16}", "grouped": r"[A-Za-z0-9]{3,6}(-[A-Za-z0-9]{4,6}){2,3}"},
    "password_temporary": {"en": r"[A-Za-z]+\d+[!#.]?", "fr": r"[A-Za-z]+\d+[!#.]?", "de": r"[A-Za-z]+\d+[!#.]?", "numbered": r"[A-Za-z]+[#_@-]?\d{4,6}"},
    "connection_string_password": {"URI": r"([A-Za-z0-9._~-]|%[0-9A-F]{2})+", "ADO.NET": r"[^;='\"\s]+", "JDBC": r"([A-Za-z0-9._~-]|%[0-9A-F]{2})+"},
    "inline_command_password": {"curl": r"[^\s:'\"]+", "glued to -p": r"[^\s'\"]+", "URL": r"([A-Za-z0-9._~-]|%[0-9A-F]{2})+", ".netrc": r"\S+"},
    "network_shared_secret": {"SNMP": r"[A-Za-z0-9]{8,16}", "RADIUS": r"[A-Za-z0-9!#%*+_-]{12,24}", "Cisco type 7": r"(0\d|1[0-5])([0-9A-F]{2}){5,12}"},
    "pin_numeric": {"4 digits": r"\d{4}", "6 digits": r"\d{6}", "QC and MX word": r"\d{4}"},
    "one_time_code": {"6 digits": r"\d{6}", "spaced": r"\d{3} \d{3}|\d{4} \d{4}", "with prefix": r"G-\d{6}|FB-\d{5}", "German banking": r"\d{6}"},
    "backup_recovery_codes": {"Google backup code, 8 digits in two groups": r"\d{4} \d{4}"},
    "physical_access_code": {"digits": r"\d{4,6}", "French digicode": r"(?=\d*[AB]\d*$)[0-9AB]{5}", "with hash keys": r"#\d{4}#|\d{4}#|\*\d{4}#|#\d{4}",
                             "lock combination": r"[0-3]\d-[0-3]\d-[0-3]\d"},
    "meeting_passcode": {"passcode": r"\d{6}|[A-Za-z0-9]{6,10}", "pwd parameter of a join link": r"[A-Za-z0-9+/]{30}09", "dial-in PIN": r"\d{4,8}#",
                         "booking PIN, 4 digits": r"\d{4}"},
    "sim_or_porting_code": {"PUK, 8 digits": r"\d{8}", "eSIM activation code, LPA:1$ + SM-DP+ address + $ + matching ID": r"LPA:1\$[a-z0-9.-]+\$[A-Z0-9-]{14,24}",
                            RIO: r"0[1-4][EP][A-Z0-9]{6}[A-Z0-9+]{3}"},
    "prepaid_voucher_pin": {"16 digits in 4 groups": r"\d{4}([ -])\d{4}\1\d{4}\1\d{4}", "gift card code": rf"{CARD}{{4}}-({CARD}{{4}}-{CARD}{{4}}|{CARD}{{6}})-{CARD}{{4}}"},
    "eid_card_access_number": {
        "DE card access number (CAN), 6 digits": r"\d{6}", "DE transport PIN, 5 digits": r"\d{5}", "IT CIE PIN, 8 digits": r"\d{8}",
        "ES DNIe PIN, 8 to 16 letters and digits": r"[A-Za-z0-9]{8,16}", "PT Cartão de Cidadão PIN de autenticação, 4 digits": r"\d{4}",
    },
    "generic_api_key": {"32 hex in a key field": r"[0-9a-f]{32}", "40 letters and digits in a header": r"[A-Za-z0-9]{40}"},
    "aws_access_key": {"key id, AKIA or ASIA + 16 characters from A-Z and 2-7": r"(AKIA|ASIA)[A-Z2-7]{16}",
                       "secret access key, 40 characters from A-Z a-z 0-9 / +": r"[A-Za-z0-9/+]{40}"},
    "cloud_provider_key": {
        "Google API key, AIza + 35 characters": rf"AIza{SAFE}{{35}}", "Azure storage account key, 88 Base64 characters": r"[A-Za-z0-9+/]{86}==",
        "Azure AD client secret (3 characters + digit + Q~ + 31-34)": r"[A-Za-z0-9]{3}\dQ~[A-Za-z0-9_~.-]{31,34}", "DigitalOcean": r"dop_v1_[0-9a-f]{64}",
    },
    "source_forge_token": {"GitHub classic token, ghp_ + 36 letters and digits": r"ghp_[A-Za-z0-9]{36}", "GitHub fine-grained": r"github_pat_\w{82}",
                           "GitLab": rf"glpat-{SAFE}{{20}}", "Atlassian": r"ATATT3[A-Za-z0-9_=-]{186}"},
    "package_or_ci_token": {"npm": r"npm_[A-Za-z0-9]{36}", "PyPI": rf"pypi-AgEIcHlwaS5vcmc{SAFE}{{70,}}", "Docker Hub": rf"dckr_pat_{SAFE}{{27}}",
                            "Vault": rf"hvs\.{SAFE}{{90,120}}", "in .npmrc": r"npm_[A-Za-z0-9]{36}"},
    "messaging_bot_token": {"Slack bot token": r"xoxb-\d{10,13}-\d{10,13}-[A-Za-z0-9]{24}",
                            "Telegram bot token, bot id + ':' + 35 characters": rf"[1-9]\d{{7,9}}:AA{SAFE}{{33}}",
                            "Discord bot token": rf"[MNO]{SAFE}{{23,25}}\.{SAFE}{{6}}\.{SAFE}{{27,38}}"},
    "payment_provider_key": {"Stripe secret key": r"sk_live_([A-Za-z0-9]{24}|[A-Za-z0-9]{99})", "Stripe test key": r"sk_test_([A-Za-z0-9]{24}|[A-Za-z0-9]{99})",
                             "Stripe webhook secret": r"whsec_[A-Za-z0-9]{32,}",
                             "Shopify": r"shpat_[0-9a-f]{32}", "Square": rf"sq0atp-{SAFE}{{22}}"},
    "ai_provider_key": {"OpenAI project key": rf"sk-proj-({SAFE}{{58}}|{SAFE}{{74}})T3BlbkFJ({SAFE}{{58}}|{SAFE}{{74}})", "Anthropic": rf"sk-ant-api03-{SAFE}{{93}}AA",
                        "Hugging Face": r"hf_[A-Za-z]{34}", "Groq": r"gsk_[A-Za-z0-9]{52}"},
    "saas_or_monitoring_token": {"SendGrid": rf"SG\.{SAFE}{{22}}\.{SAFE}{{43}}", "Twilio API key SID": r"SK[0-9a-f]{32}", "Sentry": r"sntryu_[0-9a-f]{64}",
                                 "Notion": r"ntn_\d{11}[A-Za-z0-9]{35}", "Datadog API key, 32 hex in a named field": r"[0-9a-f]{32}"},
    "app_signing_secret": {"Django SECRET_KEY, 50 characters of lower-case letters, digits and symbols": r"[a-z0-9!@#$%^&*(\-_=+)]{50}",
                           "Laravel": r"base64:[A-Za-z0-9+/]{43}=", "JWT secret": r"[A-Za-z0-9]{20,64}"},
    "bearer_or_session_token": {"bearer header": rf"{SAFE}{{28,48}}", "session cookie": r"[0-9A-F]{32}", "PHP session": r"[0-9a-v]{26}|[0-9a-v]{32}"},
    "basic_auth_encoded": {"basic auth header": r"[A-Za-z0-9+/]+=*", "Docker config auth field": r"[A-Za-z0-9+/]+=*", "npm _auth": r"[A-Za-z0-9+/]+=*"},
    "secret_url_token": {"reset link": r"[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64}", "signed URL": r"[0-9a-f]{64}", "Azure SAS": r"([A-Za-z0-9]|%2B|%2F){43}%3D",
                         "invite link": r"[A-Za-z0-9]{8,22}"},
    "webhook_url": {
        "Slack": r"https://hooks\.slack\.com/services/T[A-Z0-9]{8,10}/B[A-Z0-9]{8,10}/[A-Za-z0-9]{24}",
        "Discord": rf"https://discord\.com/api/webhooks/\d{{18,19}}/{SAFE}{{68}}",
        "Teams": rf"https://[a-z0-9]+\.webhook\.office\.com/webhookb2/{UUID}@{UUID}/IncomingWebhook/[0-9a-f]{{32}}/{UUID}",
    },
    "software_licence_key": {"5 groups of 5": r"[BCDFGHJKMPQRTVWXY2346789]{5}(-[BCDFGHJKMPQRTVWXY2346789]{5}){4}", "4 groups of 4": r"[A-Z0-9]{4}(-[A-Z0-9]{4}){3}"},
    "wallet_private_key": {"Bitcoin WIF, 52 characters starting K or L": r"[KL][1-9A-HJ-NP-Za-km-z]{51}", "Ethereum, 64 hex in a key field": r"(0x)?[0-9a-f]{64}"},
    "vpn_or_tunnel_key": {"WireGuard, 44 Base64 characters": r"[A-Za-z0-9+/]{43}=", "age": r"AGE-SECRET-KEY-1[QPZRY9X8GF2TVDW0S3JN54KHCE6MUA7L]{58}"},
    "disk_recovery_key": {"BitLocker, 48 digits in 8 groups of 6": r"\d{6}(-\d{6}){7}",
                          "FileVault, 24 letters and digits, shown in 6 groups of 4": r"[A-Z0-9]{4}(-[A-Z0-9]{4}){5}"},
    "hostname_personal_device": {"with a name": r"(?i)[a-z0-9-]+(\.local)?", "with a login": r"[A-Z0-9-]{5,15}|[a-z0-9-]{5,15}",
                                 "Windows default": r"(DESKTOP|LAPTOP)-[A-Z0-9]{7}", "phone": r"[A-Za-z0-9-]+"},
    "hostname_internal_server": {
        "FQDN": r"[a-z0-9-]+(\.[a-z0-9-]+){2,}", "Windows domain": r"[a-z0-9-]+\.[a-z]+\.(local|lan|internal|intranet)",
        "cloud": r"ip-(10-0|172-31)-\d+-\d+\.[a-z]+-[a-z]+-\d\.compute\.internal",
        "with an embedded public address (one HOSTNAME span)": r"ec2-\d+-\d+-\d+-\d+\.[a-z]+-[a-z]+-\d\.compute\.amazonaws\.com",
        "bare machine name": r"[a-z]+(-[a-z0-9]+){1,2}",
    },
}


@pytest.mark.parametrize("entity_id", sorted(SHAPES))
def test_shapes(entity_id):
    assert set(SHAPES[entity_id]) == descriptions(entity_id)
    for description, shape in SHAPES[entity_id].items():
        values = of_format(entity_id, description)
        assert values and not [value for value in values if not re.fullmatch(shape, value)], description


# ---------- check digits and checksums ----------

def test_luhn_digit_and_grouped_forms():
    assert common.luhn_digit("35928504020487") == "1"  # the IMEI example of the taxonomy: 359285040204871
    assert any(" " in value for value in of_format("iccid", "FR, 19 digits"))
    assert any(" " not in value for value in of_format("iccid", "DE, 20 digits"))


def test_eid_rio_and_bitlocker_key():
    assert all(int(value) % 97 == 1 for value in of_format("esim_eid", "32 digits, the last 2 are check digits (legacy EIDs start 89 + 3-digit country code)"))
    groups = [group for value in of_format("disk_recovery_key", "BitLocker, 48 digits in 8 groups of 6") for group in value.split("-")]
    assert all(int(group) % 11 == 0 and int(group) <= 720885 for group in groups)
    assert french_rio("02P4K7W2Q6DT", "06 39 98 12 34")  # the example of the taxonomy
    codes = 0
    for made, context in drawn("sim_or_porting_code", "FR"):
        phone = context.values["phone_fr"].value if context.values else ""
        mobile = re.sub(r"\D", "", phone)[-9:][:1] in ("6", "7")
        assert (made.format == RIO) <= mobile  # a RIO only with a mobile number on the sheet
        if made.format == RIO:
            assert french_rio(made.value, f"0{re.sub(r'[^0-9]', '', phone)[-9:]}")
            codes += 1
    assert codes > 10


def test_github_token_has_its_crc32():
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    for token in of_format("source_forge_token", "GitHub classic token, ghp_ + 36 letters and digits"):
        number = 0
        for char in token[-6:]:
            number = number * 62 + alphabet.index(char)
        assert number == zlib.crc32(token[4:-6].encode())


def test_cisco_type_7():
    key = "dsfd;kfoA,.iyewrkldJKDHSUBsgvca69834ncxv9873254k;fg87"
    assert tech._cisco_type7(8, "cisco") == "0822455D0A16"  # the example of the taxonomy
    for value in of_format("network_shared_secret", "Cisco type 7"):
        start, encoded = int(value[:2]), bytes.fromhex(value[2:])
        assert "".join(chr(byte ^ ord(key[(start + index) % len(key)])) for index, byte in enumerate(encoded)).isalnum()


def decode_bip39(phrase: str) -> bytes | None:
    """The entropy of a 12-word phrase, or None if a word or the checksum is wrong."""
    words = phrase.split(" ")
    if len(words) != 12 or any(word not in tech.BIP39_WORDS for word in words):
        return None
    bits = 0
    for word in words:
        bits = bits << 11 | tech.BIP39_WORDS.index(word)
    entropy = (bits >> 4).to_bytes(16, "big")
    return entropy if hashlib.sha256(entropy).digest()[0] >> 4 == bits & 15 else None


def test_seed_phrases():
    assert hashlib.sha256("".join(f"{word}\n" for word in tech.BIP39_WORDS).encode()).hexdigest() == "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda"
    vectors = {  # the test vectors of BIP-39
        "00": "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about",
        "7f": "legal winner thank year wave sausage worth useful legal winner thank yellow",
        "80": "letter advice cage absurd amount doctor acoustic avoid letter advice cage above",
        "ff": "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong",
    }
    for byte, phrase in vectors.items():
        assert tech._bip39(bytes.fromhex(byte * 16)) == phrase
    phrases = of_format("seed_phrase", "12 lower-case words from the BIP-39 list, with spaces")
    assert all(decode_bip39(phrase) for phrase in phrases) and vectors["00"] not in phrases
    assert decode_bip39(vectors["7f"].replace("yellow", "year")) is None


def test_wireguard_keys_are_clamped():
    for value in of_format("vpn_or_tunnel_key", "WireGuard, 44 Base64 characters"):
        key = base64.b64decode(value, validate=True)
        assert len(key) == 32 and key[0] & 7 == 0 and key[31] & 0xC0 == 0x40


# ---------- key blocks ----------

def body_of(block: str, label: str) -> bytes:
    """The decoded body of a complete key block with this label."""
    lines = block.split("\n")
    assert lines[0] == f"-----BEGIN {label}-----" and lines[-1] == f"-----END {label}-----"
    return base64.b64decode("".join(lines[1:-1]), validate=True)


def check_pem(block: str) -> None:
    label = re.fullmatch(r"-----BEGIN ((RSA |EC )?PRIVATE KEY)-----", block.split("\n")[0]).group(1)
    der = body_of(block, label)
    assert all(len(line) <= 64 for line in block.split("\n")[1:-1])
    declared = der[1] if der[1] < 0x80 else int.from_bytes(der[2:4], "big")
    assert der[0] == 0x30 and declared == len(der) - (2 if der[1] < 0x80 else 4)
    assert base64.b64encode(der)[:2].decode() == ("MH" if label == "EC PRIVATE KEY" else "MI")


def test_pem_blocks():
    blocks = of_format("pem_private_key", "multi-line block")
    cut = [block for block in blocks if "-----END" not in block]
    assert 0.03 < len(cut) / len(blocks) < 0.3
    for block in cut:
        lines = block.split("\n")
        assert re.fullmatch(r"-----BEGIN (RSA )?PRIVATE KEY-----", lines[0]) and 2 <= len(lines) - 1 <= 5
        assert all(re.fullmatch(r"[A-Za-z0-9+/]{64}", line) for line in lines[1:])
    for block in blocks:
        if block not in cut:
            check_pem(block)
    assert {block.split("\n")[0][11:-5] for block in blocks} == {"RSA PRIVATE KEY", "PRIVATE KEY", "EC PRIVATE KEY"}
    for value in of_format("pem_private_key", "one line with written \\n inside JSON (service-account file)"):
        assert "\n" not in value and value.startswith("-----BEGIN PRIVATE KEY-----\\nMIIEv")
        check_pem(json.loads(f'"{value}"'))


def test_a_key_block_is_inserted_with_one_piece_per_line():
    for entity_id in ("pem_private_key", "ssh_or_pgp_private_key"):
        for kind in LAYOUTS:
            for made, _ in draw(entity_id, "ES", seed=7, kind=kind, count=60):
                if "\n" in made.value:
                    lines = [made.text[part.start:part.end] for part in made.parts]
                    assert made.insert and lines == [line for line in made.value.split("\n") if line]
                    assert {(part.label_class, part.entity_type) for part in made.parts} == {("PRIVATE_KEY", entity_id)}


def test_ssh_and_pgp_blocks():
    for block in of_format("ssh_or_pgp_private_key", "OpenSSH"):
        assert block.split("\n")[1].startswith("b3BlbnNzaC1rZXktdjE") and all(len(line) <= 70 for line in block.split("\n"))
        assert body_of(block, "OPENSSH PRIVATE KEY").startswith(b"openssh-key-v1\x00\x00\x00\x00\x04none\x00\x00\x00\x04none\x00\x00\x00\x00\x00\x00\x00\x01")
    assert tech._crc24(b"123456789") == 0x21CF02  # the check value of CRC-24/OPENPGP
    for block in of_format("ssh_or_pgp_private_key", "PGP"):
        lines = block.split("\n")
        assert lines[0] == "-----BEGIN PGP PRIVATE KEY BLOCK-----" and lines[-1] == "-----END PGP PRIVATE KEY BLOCK-----"
        blank = lines.index("")
        assert all(line.startswith("Version: ") for line in lines[1:blank]) and lines[-2].startswith("=") and len(lines[-2]) == 5
        data = base64.b64decode("".join(lines[blank + 1:-2]), validate=True)
        assert base64.b64decode(lines[-2][1:]) == tech._crc24(data).to_bytes(3, "big")
        created = datetime.datetime.fromtimestamp(int.from_bytes(data[3:7], "big"), datetime.UTC).date()
        assert data[0] == 0x94 and created < TODAY


def test_encoded_secret_material_is_the_base64_of_a_pem_file():
    for description in descriptions("encoded_secret_material"):
        for value in of_format("encoded_secret_material", description):
            text = base64.b64decode(value, validate=True).decode()
            assert value.startswith("LS0tLS1CRUdJTi") and text.endswith("\n")
            check_pem(text[:-1])


def test_wallet_keys_have_the_wif_frame():
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    for value in of_format("wallet_private_key", "Bitcoin WIF, 52 characters starting K or L"):
        number = 0
        for char in value:
            number = number * 58 + alphabet.index(char)
        raw = number.to_bytes(38, "big")
        assert raw[0] == 0x80 and raw[33] == 0x01


# ---------- agreement with the person and the sheet ----------

PERSON = Person("Ginevra", "Bellandi", "F", datetime.date(1987, 3, 14), PLACE)
NAMED = ("login_name", "windows_or_directory_login", "home_directory_login", "social_handle", "messaging_account_id", "payment_handle", "social_profile_url",
         "personal_page_url", "url_with_person_identifier", "hostname_personal_device", "wifi_key")


def for_person(entity_id: str, country: str = "IT", kind: str = "prose") -> list[tuple[Made, Context]]:
    return draw(entity_id, country, seed=4, kind=kind, person=PERSON)


def decode_part(part: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def test_jwt_holds_real_json_about_the_person_the_day_and_the_sheet():
    seen = set()
    login = tech._login(context_for("IT", PERSON, "prose"))
    for made, context in for_person("jwt"):
        header, payload, signature = made.value.split(".")
        assert re.fullmatch(r"[A-Za-z0-9_-]+", signature) and len(signature) in (43, 86, 342)
        assert decode_part(header)["typ"] == "JWT" and decode_part(header)["alg"] in ("HS256", "RS256", "ES256")
        claims = decode_part(payload)
        assert datetime.datetime.fromtimestamp(claims["iat"], datetime.UTC).date() == TODAY and claims["exp"] > claims["iat"]
        assert claims.get("name", "Ginevra Bellandi") == "Ginevra Bellandi"
        assert claims["sub"] == login or re.fullmatch(r"u-\d{5}|[0-9a-f-]{36}", claims["sub"])
        if "email" in claims:  # only the address that the sheet holds
            assert claims["email"] == context.values["email_address_personal"].value
        seen |= set(claims)
    assert seen == {"sub", "iat", "exp", "iss", "email", "name"}


def test_the_basic_header_encodes_the_login_and_the_password_of_the_sheet():
    login = tech._login(context_for("IT", PERSON, "prose"))
    held, from_sheet = set(), 0
    assert "basic auth header" not in tech.FORMATS["bearer_or_session_token"]  # the encoded login and password are a PASSWORD (change M07)
    assert set(tech.FORMATS["basic_auth_encoded"]) == {"basic auth header", "Docker config auth field", "npm _auth"}
    formats = set()
    for made, context in for_person("basic_auth_encoded") + for_person("basic_auth_encoded", kind="cell"):
        formats.add(made.format)
        assert makers.pieces("basic_auth_encoded", made)[0].label_class == "PASSWORD"
        user, _, password = base64.b64decode(string("basic_auth_encoded", made), validate=True).decode().partition(":")
        if context.values:
            assert (user, password) == (context.values["login_name"].value, context.values["password_human_chosen"].value)
            from_sheet += 1
        else:
            assert user == login
            held.add(password)
    assert from_sheet > 20 and len(held) == 1  # without a sheet value: the login and one password that the person holds
    assert formats == set(tech.FORMATS["basic_auth_encoded"])


def test_a_person_holds_one_login_and_one_value_of_each_handle():
    """Every maker gives the same login for one person in one document, and a second call gives the same handle, link and device name again.
    The documents of two countries can follow two login conventions."""
    logins = {country: tech._login(context_for(country, PERSON, "prose")) for country in ("IT", "DE")}
    assert set(logins.values()) <= {"gbellandi", "gbellandi87", "bellandig", "ginevra.bellandi", "bellandi.ginevra", "g.bellandi"}
    by_format: dict[tuple[str, str], set[str]] = {}
    for entity_id in NAMED:
        for country in ("IT", "DE"):
            in_country: dict[str, set[str]] = {}
            for made, _ in for_person(entity_id, country) + for_person(entity_id, country, "field"):
                in_country.setdefault(made.format, set()).add(string(entity_id, made))
            for description, values in in_country.items():
                assert entity_id == "wifi_key" or len(values) == 1, (entity_id, description, values)  # held once: every call gives it again
                by_format.setdefault((entity_id, description), set()).update(values)
            if entity_id == "login_name":  # the plain login of the document has the one convention of the document
                login = logins[country]
                assert in_country["dotted" if "." in login else "initial + surname"] == {login}
                assert ("initial + surname" if "." in login else "dotted") not in in_country
    held = set(logins.values())
    for key in (("login_name", "in a shell prompt"), ("login_name", "ssh target"), ("windows_or_directory_login", "LDAP uid"), ("home_directory_login", "Linux"),
                ("home_directory_login", "macOS"), ("home_directory_login", "share")):
        assert by_format[key] == held, key
    assert {value.lower() for value in by_format["home_directory_login", "Windows"]} == held
    assert {value.partition("\\")[2] for value in by_format["windows_or_directory_login", "domain login"]} == held
    assert all(value.partition("@")[0] in held for key in (("windows_or_directory_login", "UPN"), ("windows_or_directory_login", "Kerberos")) for value in by_format[key])
    assert all(any(login in value for login in held) for key in (("url_with_person_identifier", "user path"), ("url_with_person_identifier", "query"))
               for value in by_format[key])
    (instagram,) = by_format["social_handle", "with platform cue"]  # the same handle in both countries: the person holds it
    assert all(value.rstrip("/").endswith(f"/{instagram}") for value in by_format["social_profile_url", "Instagram"])
    named = [key for key in by_format if key not in (
        ("login_name", "numbered"), ("social_handle", "forum"), ("social_handle", "at-form"), ("social_profile_url", "Facebook"),
        ("url_with_person_identifier", "record path"),
        ("hostname_personal_device", "Windows default"), ("wifi_key", "router default"), ("wifi_key", QR))]
    # 31 formats that hold the name (Venmo and Cash App are made in the United States only), and both plain login formats when the two
    # documents differ in convention
    assert len(named) == 31 + len({"." in login for login in logins.values()})
    for key in named:
        cut = key == ("hostname_personal_device", "with a login")  # a NetBIOS name is cut at 15 characters
        assert all(re.search(r"(?i)gbell|bellan|ginev" if cut else r"(?i)ginevra|bellandi|gin\.bll|ginbll", value) for value in by_format[key]), key
    assert all(2015 <= int(value[-4:]) <= TODAY.year for value in by_format["wifi_key", "home-made"])


def test_the_logins_of_one_document_follow_one_convention():
    """One country and one date: the logins are all dotted or all not. Over many dates both conventions are made."""
    conventions = set()
    for day in range(40):
        today = TODAY + datetime.timedelta(days=day)
        rng = random.Random(day)
        logins = [tech._login(Context("fr", "FR", "prose", some_person(rng, "FR"), POOLS["FR"], today)) for _ in range(25)]
        assert len({"." in login for login in logins}) == 1, logins
        conventions.add("." in logins[0])
        made = [makers.make("login_name", rng, Context("fr", "FR", "csv", some_person(rng, "FR"), POOLS["FR"], today)) for _ in range(25)]
        assert len({one.format for one in made if one.format in ("dotted", "initial + surname")}) <= 1
    assert conventions == {True, False}


# ---------- columns of a record set ----------

def a_column(entity_id: str, country: str, seed: int, rows: int = 30) -> tuple[Made, list[Made], int]:
    """The first row of a column on the layout csv, the further rows for other persons of the same document, and the number of Unfit rows."""
    rng = random.Random(f"column {entity_id} {country} {seed}")
    first = makers.make(entity_id, rng, context_for(country, some_person(rng, country), "csv"))
    made, unfit = [], 0
    for _ in range(rows):
        row = Context(LANGUAGE_OF[country], country, "csv", some_person(rng, country), POOLS[country], TODAY, column={entity_id: first})
        try:
            made.append(makers.make(entity_id, rng, row))
        except makers.Unfit:
            unfit += 1
    return first, made, unfit


def shape(value: str) -> str:
    return re.sub(r"[^\W\d_]", "a", re.sub(r"\d", "9", value))


def test_the_style_names_the_way_a_value_is_written():
    style_of = tech._style_of
    assert style_of("482 917", "PIN_OR_CODE") == "999 999" and style_of("482917", "PIN_OR_CODE") == "999999"
    assert style_of("00:1A:2B:3C:4D:5E", "DEVICE_ID") == "upper [:]" and style_of("00-1a-2b-3c-4d-5e", "DEVICE_ID") == "lower [-]"
    assert style_of("192.168.1.20", "IP_ADDRESS") == style_of("10.0.0.7", "IP_ADDRESS") == "9.9.9.9"  # the numbers of an address have 1 to 3 digits
    assert style_of("m.dupont", "USERNAME") == "lower [.]" and style_of("mdupont", "USERNAME") == "lower []"
    assert style_of("bloP8vvM#NPKC0w", "PASSWORD") == style_of("x7!Kq92mLp-A", "PASSWORD") == "mixed"  # the signs of a secret are its content
    for entity_id, country in SERVED[::40]:
        label_class = taxonomy.ENTITY[entity_id].label_class
        assert all(made.style == style_of(made.value, label_class) for made, _ in draw(entity_id, country, seed=2, kind="cell", count=60)), entity_id


@pytest.mark.parametrize(("entity_id", "country"), [
    ("login_name", "FR"), ("windows_or_directory_login", "DE"), ("home_directory_login", "GB"), ("social_handle", "ES"), ("gaming_handle", "US"),
    ("payment_handle", "BR"), ("messaging_account_id", "IT"), ("social_profile_url", "AT"), ("personal_page_url", "PT"), ("url_with_person_identifier", "CA"),
    ("hostname_personal_device", "FR"), ("hostname_internal_server", "DE"), ("mac_address", "US"), ("imei", "GB"), ("iccid", "DE"), ("pin_numeric", "QC"),
    ("one_time_code", "DE"), ("meeting_passcode", "US"), ("prepaid_voucher_pin", "MX"), ("password_generated", "IE"), ("password_human_chosen", "DE"),
    ("connection_string_password", "US"), ("generic_api_key", "AU"), ("app_signing_secret", "CH_FR"), ("bearer_or_session_token", "CO"),
    ("ipv4_public", "AR"), ("ipv6_address", "BE"), ("url_public", "IT"), ("domain_name", "CH_DE"), ("wifi_key", "FR"), ("disk_recovery_key", "US")])
def test_a_further_row_of_a_column_is_written_like_the_first_row(entity_id, country):
    unfit_rows = 0
    for seed in range(12):
        first, made, unfit = a_column(entity_id, country, seed)
        unfit_rows += unfit
        assert {(one.format, one.cue, one.style) for one in made} <= {(first.format, first.cue, first.style)}
        if not any(char.isalpha() for char in first.value) and entity_id != "ipv4_public":
            assert {shape(one.value) for one in made} <= {shape(first.value)}
        assert len({one.value for one in made}) > len(made) / 2  # other persons, other values
    # the Instagram handle is held by the person (the handle and the link show it), and a Xing link keeps the hyphen of a double name
    assert unfit_rows <= (0.25 if entity_id in ("social_handle", "social_profile_url") else 0.05) * 12 * 30, unfit_rows


def test_in_a_record_set_a_handle_is_drawn_for_the_row():
    """Outside a record set a person holds one handle. In a record set the person stands in one row: the handle follows the column."""
    rng = random.Random(11)
    person = some_person(rng, "GB")
    alone = {makers.make("gaming_handle", random.Random(seed), context_for("GB", person, "csv")).value for seed in range(40)}
    formats = {makers.make("gaming_handle", random.Random(seed), context_for("GB", person, "csv")).format for seed in range(40)}
    assert len(alone) == len(formats)  # one value of each format
    first = makers.make("gaming_handle", rng, context_for("GB", some_person(rng, "GB"), "csv"))
    row = Context("en", "GB", "csv", person, POOLS["GB"], TODAY, column={"gaming_handle": first})
    in_column = [makers.make("gaming_handle", random.Random(seed), row) for seed in range(40)]
    assert {(one.format, one.cue, one.style) for one in in_column} == {(first.format, first.cue, first.style)}


# ---------- secrets inside a URL ----------

PERCENT_CODE = re.compile(r"%[0-9A-Fa-f]{2}")
SECRET_TYPES = [entity_id for entity_id in SCOPE if taxonomy.ENTITY[entity_id].label_class in ("PASSWORD", "API_KEY_TOKEN")]


def test_a_secret_is_percent_encoded_only_inside_a_url():
    """2,000 draws per layout. On a field or cell layout the secret stands alone: never percent-encoded. In a text the encoded form stands
    inside a URL or a query string."""
    for layout in ("form", "json", "csv", "prose"):
        rng = random.Random(f"percent {layout}")
        encoded = 0
        for _ in range(2000):
            entity_id, country = rng.choice([pair for pair in SERVED if pair[0] in SECRET_TYPES])
            made = makers.make(entity_id, rng, context_for(country, some_person(rng, country), layout))
            if PERCENT_CODE.search(made.value):
                encoded += 1
                before = made.text[:made.start]
                assert layout == "prose" and ("://" in before or "&" in before or "?" in before), (entity_id, layout, made.text)
        assert (encoded > 20) == (layout == "prose"), (layout, encoded)
    for entity_id, description in (("connection_string_password", "URI"), ("connection_string_password", "JDBC"), ("inline_command_password", "URL"),
                                   ("secret_url_token", "Azure SAS")):
        inside = [made for made, _ in draw(entity_id, "US", seed=3, count=400) if made.format.startswith(description)]
        assert inside and any(PERCENT_CODE.search(made.value) for made in inside), (entity_id, description)  # the encoded form is still made in a URL
        assert all(urllib.parse.unquote(made.value) != made.value or not PERCENT_CODE.search(made.value) for made in inside)


def test_a_device_name_is_split_in_a_name_or_login_piece_and_a_host_piece():
    classes: dict[str, set[tuple[str, ...]]] = {}
    for country in ("GB", "IT", "DE", "FR"):
        for kind in LAYOUTS:
            for made, _ in for_person("hostname_personal_device", country, kind):
                classes.setdefault(made.format, set()).add(tuple(part.label_class for part in made.parts))
                names = [made.text[part.start:part.end] for part in made.parts if part.label_class == "PERSON_NAME"]
                logins = [made.text[part.start:part.end] for part in made.parts if part.label_class == "USERNAME"]
                hosts = [made.text[part.start:part.end] for part in made.parts if part.label_class == "HOSTNAME"]
                assert "".join(made.text[part.start:part.end] for part in made.parts) == made.value or not made.parts
                assert all(name.lower() == ("ginevras" if country == "GB" else "ginevra") for name in names)
                assert all(re.fullmatch(r"(?i)gbellan(di)?|belland(ig?)?|ginevra", login) for login in logins) and "ginevra" not in "".join(hosts).lower()
    assert {("PERSON_NAME", "HOSTNAME")} < classes["with a name"] <= {("PERSON_NAME", "HOSTNAME"), ("HOSTNAME", "PERSON_NAME"), ("HOSTNAME", "PERSON_NAME", "HOSTNAME")}
    assert classes["phone"] == {("PERSON_NAME", "HOSTNAME"), ("HOSTNAME", "PERSON_NAME")}
    assert classes["with a login"] == {("HOSTNAME", "USERNAME")} and classes["Windows default"] == {()}
    italian = {made.value.lower().removesuffix(".local") for made, _ in for_person("hostname_personal_device") if made.format == "with a name"}
    assert len(italian) == 1 and italian.pop().endswith("-di-ginevra")


def test_the_qr_code_holds_the_network_name_of_the_sheet():
    codes = 0
    for made, context in drawn("wifi_key", "FR"):
        assert (made.format == QR) <= bool(context.values)
        if made.format == QR:
            ssid = context.values["wifi_ssid"].value
            assert made.text == f"WIFI:T:WPA;S:{ssid};P:{string('wifi_key', made)};;" and made.cue == "WIFI:"
            assert [(made.text[part.start:part.end], part.label_class, part.entity_type) for part in made.parts][0] == (ssid, "HOSTNAME", "wifi_ssid")
            codes += 1
    assert codes > 10
    rng = random.Random(9)
    split = Made("iPhone de Léa", 0, 13, "phone hotspot", "SSID", (makers.Part(0, 9, "HOSTNAME", "wifi_ssid"), makers.Part(10, 13, "PERSON_NAME", "person_given_name")))
    for name in (split, makers.whole("Livebox;A1B2", "router default", "SSID")):  # a name of two pieces, a name with a character that the payload escapes
        context = context_for("FR", PERSON, "prose", {"wifi_ssid": name})
        assert QR not in {makers.make("wifi_key", rng, context).format for _ in range(60)}


def test_chosen_passwords_use_the_language_the_keyboard_and_the_person():
    words = {language: {word.lower() for word in tech.PASSWORD_WORDS[language]} | {"ginevra"} for language in tech.PASSWORD_WORDS}
    for country in ("IT", "FR", "DE", "CH_FR", "GB"):
        for made, _ in for_person("password_human_chosen", country):
            if made.format in ("word + digits + symbol", "German"):
                assert re.match(r"[a-z]+", made.value.lower()).group() in words[LANGUAGE_OF[country]], made.value
            if made.format == "keyboard walk":
                assert ("azerty" in made.value.lower() or "qwerty" in made.value.lower() or "qwertz" in made.value.lower()) <= (
                    {"IT": "qwerty", "FR": "azerty", "DE": "qwertz", "CH_FR": "qwertz", "GB": "qwerty"}[country] in made.value.lower())
    assert any("1987" in made.value for made, _ in for_person("password_human_chosen"))
    assert any(made.value.startswith(str(TODAY.year), -5) or made.value.endswith(str(TODAY.year)) for made, _ in for_person("password_temporary", "GB"))


def test_passphrases_and_wifi_keys():
    for country in COUNTRIES:
        words = {word.lower() for word in tech.PASSPHRASE_WORDS[LANGUAGE_OF[country]]}
        for made, _ in drawn("passphrase", country):
            parts = re.split(r"[-._ ]", made.value)
            assert 4 <= len(parts) == len(set(parts)) <= 6 and {part.lower() for part in parts} <= words
            assert (" " in made.value) == (made.format == "with spaces")
        assert all(8 <= len(string("wifi_key", made)) <= 63 for made, _ in drawn("wifi_key", country))
    assert "correct horse battery staple" not in {made.value for country in COUNTRIES for made, _ in drawn("passphrase", country)}


def test_codes_are_not_years():
    for entity_id in ("pin_numeric", "one_time_code", "physical_access_code", "meeting_passcode", "eid_card_access_number"):
        for country in COUNTRIES:
            if (entity_id, country) in SERVED:
                assert not [made.value for made, _ in drawn(entity_id, country) if re.fullmatch(r"\d{4}", made.value) and 1900 <= int(made.value) <= 2099]


def test_cookie_times_lie_before_the_document():
    for made, _ in drawn("cookie_or_tracking_id", "US"):
        fields = made.value.split(".")
        if made.format.startswith(("Google", "Meta")):
            seconds = int(fields[3]) if made.format.startswith("Google") else int(fields[2]) // 1000
            assert TODAY - datetime.timedelta(days=702) <= datetime.datetime.fromtimestamp(seconds, datetime.UTC).date() < TODAY


# ---------- addresses, URLs and host names ----------

DOCUMENTATION = [ipaddress.ip_network(network) for network in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]
PRIVATE = [ipaddress.ip_network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")]
ADDRESS_TYPES = ("ipv4_public", "ipv4_private", "ipv6_address")


def test_an_address_is_the_address_alone():
    """The port, the prefix length, the zone and the brackets stand around the address outside a field or a cell; there the address stands alone."""
    around = {("ipv4_public", "with port"): r"\x00:\d{2,5}", ("ipv4_private", "CIDR"): r"\x00/(1[6-9]|2[0-8])", ("ipv6_address", "with port"): r"\[\x00\]:\d{2,5}",
              ("ipv6_address", "link-local with zone"): r"\x00%[a-z0-9]+",
              ("ipv4_public", "in a mail header"): r"(Received: from (unknown \()?|X-Originating-IP: )\[\x00\]\)?"}
    seen = set()
    for entity_id in ADDRESS_TYPES:
        for kind in LAYOUTS:
            for made, _ in draw(entity_id, "US", seed=8, kind=kind) + draw(entity_id, "DE", seed=8, kind=kind):
                address = string(entity_id, made)
                ipaddress.ip_address(address)  # raises for a port, a prefix length, a zone or a bracket
                key = (entity_id, made.format)
                assert made.value == address and not made.parts
                if key in around and kind == "prose":
                    assert re.fullmatch(around[key], made.text.replace(address, "\x00")), made.text
                    seen.add(key)
                else:
                    assert made.text == address
    assert seen == set(around)


def test_public_ipv4():
    values = [ipaddress.IPv4Address(string("ipv4_public", made)) for country in COUNTRIES for made, _ in drawn("ipv4_public", country)]
    documentation = [address for address in values if any(address in network for network in DOCUMENTATION)]
    assert all((address.is_global and not address.is_multicast) or address in documentation for address in values)
    assert 0.05 < len(documentation) / len(values) < 0.25


def test_private_ipv4():
    for country in COUNTRIES:
        for made, _ in drawn("ipv4_private", country):
            network = ipaddress.ip_network(made.text if made.format == "CIDR" else made.value, strict=True)
            assert (network.prefixlen < 32) == (made.format == "CIDR")
            ranges = {"10/8": PRIVATE[:1], "192.168/16": PRIVATE[2:3], "CGNAT": PRIVATE[3:], "CIDR": PRIVATE[:3]}[made.format]
            assert any(network.subnet_of(wide) for wide in ranges)


def test_ipv6():
    for country in COUNTRIES:
        for made, _ in drawn("ipv6_address", country):
            address = ipaddress.IPv6Address(made.value)
            if made.format == "full":
                assert made.value.count(":") == 7 and "::" not in made.value and address.is_global
            if made.format == "compressed, documentation range":
                assert made.value.count("::") == 1 and address in ipaddress.ip_network("2001:db8::/32")
            if made.format == "link-local with zone":
                assert address.is_link_local and made.text.partition("%")[2] in tech.INTERFACES


def test_mac_addresses():
    documentation = 0
    for country in COUNTRIES:
        for made, _ in drawn("mac_address", country):
            raw = bytes.fromhex(re.sub(r"[-:.]", "", made.value))
            assert len(raw) == 6 and raw[0] & 1 == 0 and raw != bytes(6)
            assert bool(raw[0] & 2) == (made.format == "randomised (locally administered)")
            documentation += raw[:5] == bytes.fromhex("00005e0053")
    assert documentation > 0


LABEL = r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
DOMAIN = rf"{LABEL}(\.{LABEL})+"


def test_urls_and_domains():
    for entity_id in ("url_public", "personal_page_url", "url_with_person_identifier", "social_profile_url"):
        for country in COUNTRIES:
            for made, _ in drawn(entity_id, country):
                parts = urllib.parse.urlsplit(made.value if "://" in made.value else f"https://{made.value}")
                assert parts.scheme in ("https", "http") and re.fullmatch(DOMAIN, parts.hostname), made.value
                assert re.fullmatch(r"[A-Za-z0-9._~/?=&-]*", made.value.split("://")[-1][len(parts.hostname):]), made.value
                if entity_id == "url_public":
                    assert ("://" in made.value) != (made.format == "without scheme") and ("?" in made.value) == (made.format == "with query")
    internationalised = 0
    for country in COUNTRIES:
        tlds = common.ORGANISATION_TLDS[country]
        values = [made for made, _ in drawn("domain_name", country)]
        assert all(re.fullmatch(DOMAIN, made.value) and made.value.endswith(tuple(f".{tld}" for tld in tlds)) for made in values)
        idn = [made.value for made in values if made.format == "internationalised"]
        assert all("xn--" in value and not value.encode().decode("idna").isascii() for value in idn)
        assert not idn or any(tech._idn_label(company) for company in POOLS[country]["company"])  # only a company whose name needs it
        assert len(idn) < 0.3 * len(values)
        internationalised += len(idn)
        reserved = sum(made.value.endswith(".example") for made in values) / len(values)
        assert 0.15 < reserved < 0.45
    assert internationalised > 30


def test_every_pool_company_gives_a_domain_label():
    for country in COUNTRIES:
        assert all(re.fullmatch(DOMAIN, common.organisation_domain(company, country)) for company in POOLS[country]["company"])
        assert all(tech._fold(name) for key in ("given_female", "given_male", "surname") for name in POOLS[country][key])


# ---------- variety ----------

# Entity types whose most common start of 3 characters holds more than 55 % of the values of all countries, with the reason.
FIXED_STARTS = {
    "webhook_url": "a webhook URL starts https://",
    "url_with_person_identifier": "the URL starts https://",
    "personal_page_url": "most links start https://",
    "url_public": "most URLs start https://",
    "social_profile_url": "most links start https://",
    "pem_private_key": "a key block starts with five hyphens and BEGIN",
    "ssh_or_pgp_private_key": "a key block starts with five hyphens and BEGIN",
    "encoded_secret_material": "the Base64 of the five hyphens of a key block starts LS0",
    "jwt": "the Base64 of a JSON header starts eyJ",
    "esim_eid": "an EID starts 89 and the country code of the chip maker, which starts 0 for a code of one or two digits",
    "pem_private_key_escaped_one_line": "a key block starts with five hyphens and BEGIN",
    "one_line_private_key_other_format": "an age identity starts AGE-SECRET-KEY-1",
    "medical_device_serial_or_udi": "a GS1 UDI starts with the application identifier (01)",
}
# Entity types with one start per country: the mobile country code, and 89 + the country calling code.
FIXED_STARTS_PER_COUNTRY = ("imsi", "iccid")


def test_no_fixed_start_but_where_the_real_format_has_one():
    """The share of the most common first 3 characters per entity type. Two formats of which one has a fixed start (LPA:1$, AGE-SECRET-KEY-1,
    ExponentPushToken, sk-) stay near one half."""
    above, per_country = set(), set()
    for entity_id in SCOPE:
        starts = [Counter(string(entity_id, made)[:3] for made, _ in drawn(entity_id, country)) for country in COUNTRIES if (entity_id, country) in SERVED]
        pooled = sum(starts, Counter())
        if pooled.most_common(1)[0][1] > 0.55 * sum(pooled.values()):
            above.add(entity_id)
        elif all(country.most_common(1)[0][1] == DRAWS for country in starts):
            per_country.add(entity_id)
    assert above == set(FIXED_STARTS)
    assert per_country == set(FIXED_STARTS_PER_COUNTRY)


# ---------- agreement with the document: label style, the organisation of the sheet, domain, age ----------

SUFFIXES = sorted({suffix for suffixes in common.ORGANISATION_TLDS.values() for suffix in suffixes}, key=len, reverse=True)
ORGANISATION = {"US": "Harbor Street Dental Group", "FR": "Boulangerie Aux Deux Épis", "DE": "Elektro Brandt GmbH", "ES": "Talleres Hermanos Vidal S.L."}


def document_of(domain: str) -> str:
    """The id of a document type of the domain."""
    return next(document.id for document in taxonomy.DOCUMENT_TYPES if document.domain == domain)


def aged(context: Context, years: int) -> Context:
    """The context with a person who had the birthday of this age one day before the date of the document."""
    person = context.person
    birth = context.today.replace(year=context.today.year - years) - datetime.timedelta(days=1)
    return Context(context.lang, context.country, context.layout, Person(person.given, person.family, person.sex, birth, person.birth_place), context.pools,
                   context.today, context.values, context.column, context.document_type, context.label_style)


def fits_style(cue: str, style: str) -> bool:
    """True if a field label is written in a label style: a key with underscores, a key with capitals inside, or for "words" no key."""
    keys = {"snake": r"[a-z0-9]+(_[a-z0-9]+)*", "camel": r"[a-z0-9]+([A-Z][a-z0-9]*)*"}
    return makers.KEY_LABEL.fullmatch(cue) is None if style == "words" else re.fullmatch(keys[style], cue) is not None


@pytest.mark.parametrize("style", makers.LABEL_STYLES)
def test_every_field_label_is_written_in_the_label_style_of_the_sheet(style):
    """A value whose label lists hold no key of the key language of the sheet is Unfit (D18, common.labels_for): never a key of the other
    language. Measured after the D18 change of common.py: 1.3% of the draws on a sheet with keys of the document language."""
    wrong, draws, no_key = [], 0, 0
    for entity_id, country in SERVED:
        for layout in ("form", "json"):
            rng = random.Random(f"style {style} {entity_id} {country} {layout}")
            for index in range(200):
                values = sheet_values(rng, country) if index % 3 == 0 else {}
                context = Context(LANGUAGE_OF[country], country, layout, some_person(rng, country), POOLS[country], TODAY, values, label_style=style)
                draws += 1
                try:
                    made = makers.make(entity_id, rng, context)
                except makers.Unfit:
                    no_key += 1
                    continue
                if not fits_style(made.cue, style):
                    wrong.append((entity_id, country, layout, made.cue))
    assert not wrong, f"{len(wrong)} cues are not written in the style {style}: {wrong[:8]}"
    assert no_key < (0.05 * draws if style != "words" else 1), (style, no_key, draws)


def registrable(text: str) -> str:
    """The registrable domain of the host in an e-mail address, a URL or a host name: the label in front of a public suffix, and that suffix."""
    host = re.sub(r"^[a-z]+://", "", text.rpartition("@")[2].lower()).partition("/")[0]
    suffix = next(suffix for suffix in SUFFIXES if host.endswith(f".{suffix}"))
    return f"{host[:-len(suffix) - 1].rpartition('.')[2]}.{suffix}"


def organisation_sheet(rng: random.Random, country: str, order: tuple[str, ...]) -> dict[str, str]:
    """One sheet with an organisation: its name first, then its role mailbox, a page of its website, its domain and one of its servers, made
    in this order with the values before them. Entity type -> the registrable domain that its value shows."""
    person, shown = some_person(rng, country), {}
    values = {"company_name": makers.whole(rng.choice(POOLS[country]["company"]), "company", "Company")}
    for entity_id in order:
        made = makers.make(entity_id, rng, context_for(country, person, "form", values))
        while entity_id == "hostname_internal_server" and made.format != "FQDN":  # the other formats are a bare name, a local name or a cloud name
            made = makers.make(entity_id, rng, context_for(country, person, "form", values))
        values[entity_id] = made
        shown[entity_id] = registrable(string(entity_id, made))
    return shown | {"name": values["company_name"].value}


@pytest.mark.parametrize("country", COUNTRIES)
def test_the_mailbox_the_website_the_domain_and_the_server_of_one_organisation_share_a_domain(country):
    rng, agreeing, own = random.Random(f"organisation {country}"), 0, 0
    for index in range(300):
        order = ["email_role_mailbox", "url_public", "domain_name", "hostname_internal_server"]
        rng.shuffle(order)
        shown = organisation_sheet(rng, country, tuple(order))
        expected = common.organisation_domain(shown["name"], country)
        own += {shown["url_public"], shown["domain_name"], shown["hostname_internal_server"]} == {expected}
        agreeing += {shown[entity_id] for entity_id in order} == {expected}
    assert own == 300, f"website, domain and server agree with the name of the organisation in {own} of 300 sheets"
    assert agreeing >= 0.95 * 300, f"the four values share one domain in {agreeing} of 300 sheets"


def pooled_labels(country: str) -> set[str]:
    """The domain labels of the pooled companies of a country, with and without their hyphen."""
    labels = {common.organisation_domain(name, country).partition(".")[0] for name in POOLS[country]["company"]}
    return labels | {label.replace("-", "") for label in labels}


def test_every_host_of_an_organisation_is_made_from_its_name():
    """A sheet with a company: its pages, directory, servers, repository, tenant and bucket show its domain or its label, and no value
    shows the domain of a pooled company."""
    with_domain = ("domain_name", "url_public", "url_with_person_identifier", "inline_command_password", "webhook_url")
    for country, name in ORGANISATION.items():
        domain = common.organisation_domain(name, country)
        label, values, rng = domain.partition(".")[0], {"company_name": makers.whole(name, "company", "Company")}, random.Random(country)
        unrelated, found = pooled_labels(country) - {label, label.replace("-", "")}, Counter()
        for entity_id in (*with_domain, "personal_page_url", "windows_or_directory_login", "hostname_internal_server", "connection_string_password",
                          "secret_url_token", "messaging_account_id"):
            assert set(common.ORGANISATION_TYPES) <= set(makers.AFTER[entity_id])  # the sheet builder makes the organisation first
            for layout in ("prose", "log", "form"):
                for _ in range(60):
                    text = makers.make(entity_id, rng, context_for(country, some_person(rng, country), layout, values)).text.lower()
                    words = set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text))
                    assert not words & unrelated, (entity_id, text, sorted(words & unrelated))
                    found[entity_id] += domain in text or label.replace("-", "") in text
        assert all(found[entity_id] == 180 for entity_id in ("domain_name", "url_public")) and all(found[entity_id] > 40 for entity_id in with_domain), found
        assert not any(makers.make("domain_name", rng, context_for(country, some_person(rng, country), "form", values)).format == "internationalised" for _ in range(200))


def test_a_document_without_an_organisation_shows_one_pooled_company():
    """The sheet names no organisation: every value of the person shows the domain of one company of the pool, and that company fits the
    domain of the document. With a role mailbox or a work address on the sheet, the values show the domain of that address."""
    rng, firms, pooled = random.Random(9), set(), pooled_labels("DE")
    for _ in range(150):
        person = some_person(rng, "DE")
        (company,) = common.own_companies(context_for("DE", person, "form"))  # outside a record set: the one company of the person
        domain = common.organisation_domain(company, "DE")
        label = domain.partition(".")[0]
        firms.add(company)
        for entity_id in ("domain_name", "url_public", "url_with_person_identifier", "inline_command_password", "webhook_url", "secret_url_token"):
            made = makers.make(entity_id, rng, context_for("DE", person, rng.choice(("form", "prose", "log"))))
            text = made.text.lower()
            unrelated = set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text)) & (pooled - {label, label.replace("-", "")})
            assert not unrelated, (entity_id, made.text, domain, unrelated)  # no value shows another company of the pool
            if entity_id in ("domain_name", "url_public", "url_with_person_identifier"):  # every format of these types shows the domain
                assert domain in text or made.format == "internationalised" and tech._idn_label(company) in text, (entity_id, made.text, domain)
        for entity_id in ("email_role_mailbox", "email_address_work"):  # contact.py takes the same company as this module, in every order
            assert domain in makers.make(entity_id, rng, context_for("DE", person, "form")).text.lower(), (entity_id, domain)
        mailbox = {"email_role_mailbox": makers.whole("kontakt@praxis-am-park.example", "role", "E-Mail")}
        assert makers.make("domain_name", rng, context_for("DE", person, "form", mailbox)).value == "praxis-am-park.example"
        assert "praxis-am-park.example" in makers.make("url_public", rng, context_for("DE", person, "prose", mailbox)).value
    assert len(firms) > 60
    health = Context("de", "DE", "form", some_person(rng, "DE"), POOLS["DE"], TODAY, document_type=document_of("health"))
    assert common.own_companies(health)[0] in common.companies_for(health) and len(common.companies_for(health)) < len(POOLS["DE"]["company"])
    in_column = Context("de", "DE", "csv", health.person, POOLS["DE"], TODAY, column={"domain_name": makers.whole("a-b.de", "company domain", "Domain")})
    firms = [name for name in POOLS["DE"]["company"] if not common.names_its_owner(name, *common.pool_names(POOLS["DE"]))]  # D28: no firm with the name of its owner
    assert common.own_companies(in_column) == firms and len(firms) > 0.9 * len(POOLS["DE"]["company"])  # a further row of a record set: the company is drawn for the row
    no_firm = next(domain.key for domain in taxonomy.DOMAINS if not common.companies_for(Context("de", "DE", "form", health.person, POOLS["DE"], TODAY,
                                                                                               document_type=document_of(domain.key))))
    with pytest.raises(makers.Unfit, match="no company of the pool"):
        makers.make("domain_name", rng, Context("de", "DE", "form", health.person, POOLS["DE"], TODAY, document_type=document_of(no_firm)))
    with_body = {"public_body_name": makers.whole("Stadtverwaltung Musterhausen", "body", "Behörde")}
    made = makers.make("url_public", rng, Context("de", "DE", "form", health.person, POOLS["DE"], TODAY, with_body, document_type=document_of(no_firm)))
    assert common.organisation_domain("Stadtverwaltung Musterhausen", "DE") in made.value


def test_the_login_convention_follows_the_organisation_and_the_document_type():
    """One document: one convention. Two organisations, or two document types, on one day: both conventions are made over some of them."""
    person_rng = random.Random(1)
    people = [some_person(person_rng, "FR") for _ in range(12)]

    def conventions(values: dict[str, Made], document_type: str = "", column: dict[str, Made] | None = None) -> set[bool]:
        return {"." in tech._login(Context("fr", "FR", "csv", person, POOLS["FR"], TODAY, values, column or {}, document_type)) for person in people}

    by_organisation = [conventions({"company_name": makers.whole(f"Atelier Numéro {index}", "company", "Société")}) for index in range(30)]
    assert all(len(found) == 1 for found in by_organisation) and set().union(*by_organisation) == {True, False}
    documents = [document.id for document in taxonomy.DOCUMENT_TYPES[:30]]
    by_document = [conventions({}, document) for document in documents]
    assert all(len(found) == 1 for found in by_document) and set().union(*by_document) == {True, False}
    # a further row of a record set has the organisation of the first row in Context.column: the same convention as the first row
    for index in range(30):
        first_row = {"company_name": makers.whole(f"Atelier Numéro {index}", "company", "Société")}
        assert conventions(first_row) == conventions({}, column=first_row) == conventions({"company_name": makers.whole("Autre Maison", "company", "Société")}, column=first_row)


def test_a_column_of_instagram_handles_or_links_has_no_unfit_row():
    """In a record set the handle is drawn for the row; the link takes the handle of its row from the sheet."""
    handle_format, link_format = "with platform cue", "Instagram"
    for entity_id, wanted in (("social_handle", handle_format), ("social_profile_url", link_format)):
        columns = unfit = 0
        for seed in range(400):
            first, made, failed = a_column(entity_id, "FR", seed, rows=10)
            if first.format == wanted:
                columns, unfit = columns + 1, unfit + failed
                assert all((row.format, row.style) == (first.format, first.style) for row in made)
        assert columns >= 20 and unfit == 0, (entity_id, columns, unfit)
    rng = random.Random(3)
    for _ in range(100):  # the link of a row holds the handle of that row
        person = some_person(rng, "IT")
        handle = makers.make("social_handle", rng, Context("it", "IT", "csv", person, POOLS["IT"], TODAY, column={"x": makers.whole("x", "x", "x")}))
        if handle.format != handle_format:
            continue
        values = {"social_handle": handle}
        link = None
        while link is None or link.format != link_format:
            link = makers.make("social_profile_url", rng, Context("it", "IT", "csv", person, POOLS["IT"], TODAY, values, column={"x": makers.whole("x", "x", "x")}))
        assert link.value.rstrip("/").endswith(f"/{handle.value}"), (link.value, handle.value)
    assert makers.AFTER["social_profile_url"][0] == "social_handle"


def formats_in(entity_id: str, country: str, domain: str, count: int = 300) -> Counter:
    rng, found = random.Random(f"domain {entity_id} {country} {domain}"), Counter()
    for _ in range(count):
        context = Context(LANGUAGE_OF[country], country, "prose", some_person(rng, country), POOLS[country], TODAY, document_type=document_of(domain) if domain else "")
        found[makers.make(entity_id, rng, context).format] += 1
    return found


def test_a_cv_names_no_private_profile_and_a_record_path_names_a_collection_of_the_domain():
    private = {"Instagram", "Facebook"}
    assert private <= set(formats_in("social_profile_url", "FR", "social")) and private <= set(formats_in("social_profile_url", "FR", ""))
    assert not private & set(formats_in("social_profile_url", "FR", "recruitment")) and "LinkedIn" in formats_in("social_profile_url", "FR", "recruitment")
    assert not {"payment page", "link hub"} & set(formats_in("personal_page_url", "DE", "hr")) and "link hub" in formats_in("personal_page_url", "DE", "marketing")
    rng = random.Random(2)

    def collections(domain: str) -> set[str]:
        context = Context("en", "US", "prose", some_person(rng, "US"), POOLS["US"], TODAY, document_type=document_of(domain) if domain else "")
        return {tech._record_path(rng, context).split("/")[3] for _ in range(200)}

    general = {"customers", "members", "clients"}
    assert collections("health") == general | {"patients"} and collections("education") == general | {"students"} and collections("devops") == general
    assert collections("") == general | {"patients", "students", "employees"}


AGE_TYPES = sorted(tech.MIN_AGES)


def test_the_age_table_names_the_accounts_and_the_secrets():
    classes = {taxonomy.ENTITY[entity_id].label_class for entity_id in AGE_TYPES}
    assert classes == {"USERNAME", "PASSWORD", "API_KEY_TOKEN", "PRIVATE_KEY", "PROFILE_URL"}
    assert tech.MIN_AGES["social_handle"] == tech.MIN_AGES["jwt"] == 13 and tech.MIN_AGES["login_name"] == tech.MIN_AGES["wifi_key"] == 6
    assert all(entity_id in tech.MIN_AGES for entity_id in SCOPE if taxonomy.ENTITY[entity_id].label_class in classes)


@pytest.mark.parametrize("entity_id", AGE_TYPES)
def test_a_person_below_the_age_of_a_value_does_not_hold_it(entity_id):
    least = tech.MIN_AGES[entity_id]
    for country in [country for country in COUNTRIES if (entity_id, country) in SERVED][:6]:
        rng = random.Random(f"age {entity_id} {country}")
        for layouts in LAYOUTS.values():
            context = context_for(country, some_person(rng, country), rng.choice(layouts), sheet_values(rng, country))
            with pytest.raises(makers.Unfit, match="years old"):
                makers.make(entity_id, rng, aged(context, least - 1))
            with pytest.raises(makers.Unfit, match="years old"):
                makers.make(entity_id, rng, aged(context, rng.randint(0, least - 1)))
            assert makers.make(entity_id, rng, aged(context, least)).value  # on the birthday of that age the person can hold the value


# ---------- a format, a product and a system label stand only where a document holds them ----------

TEXT_LAYOUTS = ("prose", "letter", "email", "chat", "transcript", "short_text")
NO_COMPANY_DOMAINS = ("gaming", "automotive", "smart_home", "police")  # no pooled company is of their trade, in every or in some countries


def in_document(country: str, layout: str, domain: str, rng: random.Random, values: dict[str, Made] | None = None) -> Context:
    return Context(LANGUAGE_OF[country], country, layout, some_person(rng, country), POOLS[country], TODAY, values or {}, document_type=document_of(domain))


def formats_made(entity_id: str, country: str, layout: str, domain: str, count: int = DRAWS) -> Counter:
    """The formats of `count` draws in a document of the domain; an Unfit draw counts under None."""
    rng, found = random.Random(f"rule {entity_id} {country} {layout} {domain}"), Counter()
    for _ in range(count):
        try:
            found[makers.make(entity_id, rng, in_document(country, layout, domain, rng)).format] += 1
        except makers.Unfit:
            found[None] += 1
    return found


def test_the_rule_tables_name_formats_domains_and_countries_of_the_taxonomy():
    for entity_id, start in (*tech.FORMAT_DOMAINS, *tech.FORMAT_COUNTRIES):
        assert sum(description.startswith(start) for description in tech.FORMATS[entity_id]) == 1, (entity_id, start)
    assert all(domains and domains <= set(taxonomy.DOMAIN) for domains in tech.FORMAT_DOMAINS.values())
    assert all(domains <= set(taxonomy.DOMAIN) for _, domains in tech.LABEL_DOMAINS)
    assert all(countries and countries <= set(COUNTRIES) for countries in tech.FORMAT_COUNTRIES.values())


@pytest.mark.parametrize(("entity_id", "start"), sorted(tech.FORMAT_DOMAINS))
def test_a_format_stands_only_in_the_documents_of_its_domains(entity_id, start):
    """Every format with a domain rule: it is made in a document of one of its domains and never in a document of another domain."""
    description = next(description for description in tech.FORMATS[entity_id] if description.startswith(start))
    country = next(country for country in COUNTRIES if description in tech._served(entity_id, country, LANGUAGE_OF[country]))
    domains = tech.FORMAT_DOMAINS[entity_id, start]
    inside = "travel" if "travel" in domains else sorted(domains)[0]
    values = sheet_values(random.Random(0), country)  # the sheet values that some formats read
    rng, made_inside = random.Random(f"inside {entity_id} {start}"), Counter()
    for _ in range(DRAWS):
        made_inside[makers.make(entity_id, rng, in_document(country, "prose", inside, rng, values)).format] += 1
    assert made_inside[description] >= 10, (inside, made_inside)
    for outside in sorted(set(taxonomy.DOMAIN) - domains)[:6]:
        assert description not in formats_made(entity_id, country, "prose", outside, 150), (description, outside)
        assert description not in formats_made(entity_id, country, "form", outside, 150), (description, outside)
    assert description in {made.format for made, _ in draw(entity_id, country, seed=5)}  # outside a sheet (domain "") every format is made


def test_a_login_in_a_forum_thread_or_a_customer_dump_stands_without_a_shell():
    """Measured before the rule: 40% of the logins of a French prose text were 'ssh login@host' or a shell prompt, in every domain."""
    shell = {"in a shell prompt", "ssh target"}
    for country in ("FR", "ES", "DE", "IT", "BR", "US"):
        for domain in ("social", "retail", "gambling", "family", "telecom", "education"):
            assert not shell & set(formats_made("login_name", country, "prose", domain, 200)), (country, domain)
        assert shell <= set(formats_made("login_name", country, "prose", "devops", 200))


def test_a_login_or_a_password_in_a_text_of_another_language_has_a_cue_of_that_language():
    """Outside the documents of a system, a text that people write names a login or a password with a field label of the language pool that is
    no key name: never 'password', 'username', 'user_login' or the word of a command."""
    for entity_id in ("login_name", "password_human_chosen", "password_generated", "password_temporary", "passphrase", "wifi_key"):
        for country in [country for country in COUNTRIES if LANGUAGE_OF[country] != "en" and (entity_id, country) in SERVED]:
            labels = set(common.field_labels(entity_id, LANGUAGE_OF[country], country))
            words = {label for label in labels if not makers.KEY_LABEL.fullmatch(label) and not common.LOWER_CASE_KEY.fullmatch(label)}
            rng = random.Random(f"words {entity_id} {country}")
            for _ in range(120):
                made = makers.make(entity_id, rng, in_document(country, rng.choice(TEXT_LAYOUTS), "family", rng))
                assert made.cue in words, (entity_id, country, made.format, made.cue)


def test_venmo_and_cash_app_are_made_in_the_united_states_only():
    us_only = {"cash tag", "Venmo"}
    assert us_only | {"Revolut"} == set(formats_made("payment_handle", "US", "chat", "retail"))
    for country in COUNTRIES:
        served = set(tech._served("payment_handle", country, LANGUAGE_OF[country]))
        assert (us_only <= served) == (country == "US") and makers.serves("payment_handle", country, LANGUAGE_OF[country]) == bool(served)
        if served and country != "US":
            for kind in LAYOUTS:
                for made, _ in draw("payment_handle", country, seed=7, kind=kind, count=150):
                    assert made.format == "Revolut" and not re.search(r"venmo|cash", made.cue, re.IGNORECASE), (country, made.format, made.cue)
            assert formats_made("payment_handle", country, "email", "payments", 100) == Counter({"Revolut": 100})
    assert not any(makers.serves("payment_handle", country, LANGUAGE_OF[country]) for country in ("CA", "QC", "MX", "AR", "CO"))


def test_the_name_of_an_http_header_or_of_a_tool_output_is_a_label_in_the_files_of_a_system_only():
    """Measured in wide_pilot2-it-000080: 'X-Forwarded-For' as the field label of the address on a withdrawal confirmation."""
    system_word = re.compile(r"x-forwarded|hwaddr|^ether$|^inet6?$", re.IGNORECASE)

    def cues(entity_id: str, country: str, domain: str) -> set[str]:
        rng = random.Random(f"label {entity_id} {country} {domain}")
        return {makers.make(entity_id, rng, in_document(country, "key_value", domain, rng)).cue for _ in range(DRAWS)}

    for entity_id, country, outside, inside in (("ipv4_public", "IT", "crypto", "devops"), ("ipv4_public", "US", "retail", "adtech"),
                                                ("mac_address", "US", "smart_home", "telecom"), ("mac_address", "IT", "automotive", "devops")):
        assert any(system_word.search(label) for label in common.field_labels(entity_id, LANGUAGE_OF[country], country)), (entity_id, country)
        assert not any(system_word.search(cue) for cue in cues(entity_id, country, outside)), (entity_id, country, outside)
        assert any(system_word.search(cue) for cue in cues(entity_id, country, inside)), (entity_id, country, inside)
    plain = Context("it", "IT", "key_value", some_person(random.Random(1), "IT"), POOLS["IT"], TODAY)  # outside a sheet: every label
    assert "X-Forwarded-For" in {makers.make("ipv4_public", random.Random(seed), plain).cue for seed in range(DRAWS)}


@pytest.mark.parametrize("domain", NO_COMPANY_DOMAINS)
def test_a_log_of_a_domain_without_a_pooled_company_names_its_servers(domain):
    """Before: 'no company of the pool' in a part of the draws. Now a server of such a document has a bare or a local name, half of them with
    a role of the systems of the domain; with an organisation on the sheet its full name ends with the domain of that organisation."""
    roles, unfit, without = Counter(), Counter(), 0
    for country in ("US", "FR", "DE", "BR"):
        rng = random.Random(f"servers {domain} {country}")
        no_company = not common.companies_for(in_document(country, "log", domain, rng))
        without += no_company
        for entity_id in ("hostname_internal_server", "connection_string_password", "login_name"):
            for _ in range(DRAWS):
                context = in_document(country, "log", domain, rng)
                try:
                    made = makers.make(entity_id, rng, context)
                except makers.Unfit:
                    unfit[entity_id] += 1
                    continue
                assert not no_company or entity_id != "hostname_internal_server" or made.format != "FQDN"
                host = next((made.text[part.start:part.end] for part in makers.pieces(entity_id, made) if part.entity_type == "hostname_internal_server"), "")
                roles[bool(set(re.split(r"[-.\d]+", host)) & set(tech.DOMAIN_SERVER_ROLES[domain]))] += bool(host)
        named = {"company_name": makers.whole(ORGANISATION[country] if country in ORGANISATION else POOLS[country]["company"][0], "company", "Company")}
        full = [makers.make("hostname_internal_server", rng, in_document(country, "log", domain, rng, named)) for _ in range(DRAWS)]
        ending = common.organisation_domain(named["company_name"].value, country)
        assert sum(made.format == "FQDN" for made in full) >= 30 and all(made.value.endswith(f".{ending}") for made in full if made.format == "FQDN")
    assert not unfit and (without == 4 or domain in ("automotive", "smart_home")), (unfit, without)  # these two have a firm in some countries
    assert roles[True] >= 0.25 * sum(roles.values()) and roles[False] >= 0.25 * sum(roles.values()), roles


def test_no_code_of_this_module_reads_as_a_date():
    """Measured before: 391 of 872 lock combinations had the shape and the numbers of a date (24-08-13), which no label rule can tell from a
    date. Now no order of day, month and year fits a combination, and no code is a full date in digits."""
    full_date = re.compile(r"(?:\d{1,2}[./-]\d{1,2}[./-](?:\d{4}|\d{2})|\d{4}-\d{2}-\d{2})")

    def reads_as_date(text: str) -> bool:
        first, second, third = map(int, text.split("-"))
        return second <= 12 and first <= 31 or first <= 12 and second <= 31 or second <= 12 and third <= 31

    combinations = set()
    for country in COUNTRIES:
        combinations |= {string("physical_access_code", made) for made, _ in drawn("physical_access_code", country) if made.format == "lock combination"}
    assert len(combinations) > 300 and not [text for text in combinations if reads_as_date(text)]
    for entity_id in [entity_id for entity_id in SCOPE if taxonomy.ENTITY[entity_id].label_class == "PIN_OR_CODE"]:
        for country in [country for country in COUNTRIES if (entity_id, country) in SERVED][:4]:
            dates = [string(entity_id, made) for made, _ in drawn(entity_id, country) if full_date.fullmatch(string(entity_id, made)) and made.format != "lock combination"]
            assert not dates, (entity_id, country, dates[:5])


# ---------- round 4 (D26): a log, a configuration file and a program file show the systems of one site ----------

def site_context(rng: random.Random, country: str, document_type: str, day: int = 0, values: dict[str, Made] | None = None, layout: str = "") -> Context:
    """A value of one sheet: the same document type, country and date, another person for every row."""
    today = TODAY - datetime.timedelta(days=day)
    return Context(LANGUAGE_OF[country], country, layout or taxonomy.DOCUMENT[document_type].layout, some_person(rng, country), POOLS[country], today, values or {},
                   document_type=document_type)


def networks_of(addresses: list[tuple[str, str]]) -> dict[str, set[ipaddress.IPv4Network]]:
    """Format -> the /16 networks (10/8) or /24 networks (the other blocks) of the addresses of that format."""
    found: dict[str, set[ipaddress.IPv4Network]] = {}
    for description, address in addresses:
        found.setdefault(description, set()).add(ipaddress.ip_network(f"{address}/{16 if description == '10/8' else 22}", strict=False))
    return found


@pytest.mark.parametrize("document_type", ["devops_network_config", "devops_access_log", "telecom_radius_log"])
def test_the_private_addresses_of_one_document_lie_in_one_network(document_type):
    """D26. Before: each private address of a sheet was drawn from the whole block (10.3.44.5 beside 10.212.9.80), so the clients of one
    log came from 60 networks in 60 draws. Now every address of one block of a document lies in the network of its site, and a CIDR value
    is that network. Another document has another site."""
    rng = random.Random(f"site {document_type}")
    sites = set()
    for day in range(12):
        made = [makers.make("ipv4_private", rng, site_context(rng, "DE", document_type, day, layout="log")) for _ in range(80)]  # a line shows the prefix of a range
        addresses = [(one.format, one.value) for one in made if one.format != "CIDR"]
        by_format = networks_of(addresses)
        assert len(addresses) > 30 and all(len(networks) <= 2 for networks in by_format.values()), by_format  # a /23 site spans two /24: both inside one /22
        for cidr in (one for one in made if one.format == "CIDR"):
            network = ipaddress.ip_network(cidr.text)
            block = next(name for name in tech.SITE_PREFIXES if network.subnet_of(ipaddress.ip_network(name)))
            same_block = [ipaddress.ip_address(address) for description, address in addresses
                          if ipaddress.ip_address(address) in ipaddress.ip_network(block) and description != "CGNAT"]
            assert all(address in network for address in same_block), (cidr.text, same_block[:3])
        sites.add(frozenset(network for networks in by_format.values() for network in networks))
    assert len(sites) >= 10  # 12 documents: nearly every one has its own networks
    company = {"company_name": makers.whole("Nordlicht Logistik GmbH", "with legal form", "Firma")}
    before, after = ([makers.make("ipv4_private", rng, site_context(rng, "DE", document_type, 0, values, "log")) for _ in range(60)] for values in ({}, company))
    one_block = networks_of([(one.format, one.value) for one in before + after if one.format == "10/8"])
    assert len(one_block["10/8"]) == 1  # the site stays when the sheet gets its organisation between two values
    outside = networks_of([(one.format, one.value) for one in (makers.make("ipv4_private", rng, context_for("DE", some_person(rng, "DE"), "log")) for _ in range(80))
                           if one.format != "CIDR"])
    assert len(outside["10/8"]) > 10  # a value that is made outside a sheet draws its own network


SERVER_ROLE = re.compile(rf"\b(?:{'|'.join(sorted({*tech.SERVER_ROLES, *(role for roles in tech.DOMAIN_SERVER_ROLES.values() for role in roles)}, key=len, reverse=True))})(?=[-\d]|$)")


def naming_of(server: str) -> str:
    """The pattern of the machine name of a server: its role as R, each number as 9 ('R-prod-9')."""
    return re.sub(r"\d+", "9", SERVER_ROLE.sub("R", server.partition(".")[0]))


def test_the_servers_of_one_document_follow_one_naming():
    """The host names of one document have one pattern, one stage and one internal domain ('db-prod-01.corp.firm.de' beside
    'web-prod-07.corp.firm.de', not beside 'srv-ci16.hq.intranet'). Before: 5 patterns and 6 stages in the names of one sheet."""
    rng = random.Random("naming")
    company = {"company_name": makers.whole("Nordlicht Logistik GmbH", "with legal form", "Firma")}
    patterns = set()
    for day in range(12):
        made = [makers.make("hostname_internal_server", rng, site_context(rng, "DE", "devops_network_config", day, company)) for _ in range(60)]
        machines = [one for one in made if one.format in ("FQDN", "Windows domain", "bare machine name")]
        namings = {naming_of(one.value) for one in machines}
        assert len(machines) > 20 and len(namings) == 1, namings
        for description in ("FQDN", "Windows domain"):
            assert len({one.value.partition(".")[2] for one in machines if one.format == description}) == 1
        patterns |= namings
    assert len(patterns) >= 3  # the documents differ
    outside = {naming_of(makers.make("hostname_internal_server", rng, context_for("DE", some_person(rng, "DE"), "log", company)).value) for _ in range(60)}
    assert len(outside) > 5  # a value that is made outside a sheet draws its own pattern


def test_connection_strings_name_the_service_accounts_of_the_site():
    """The accounts and the databases of the connection strings and commands of one document are the few ones of its site, and
    tech.file_names() gives them to the sheet builder, with the environment variables of the services of the domain."""
    rng = random.Random("accounts")
    for day in range(10):
        one = site_context(rng, "FR", "devops_kubernetes_manifest", day, layout="code")
        names = tech.file_names(one)
        assert names == tech.file_names(site_context(rng, "FR", "devops_kubernetes_manifest", day, layout="code"))  # one site per document
        assert len(names.service_accounts) == 3 and len(names.databases) == 2 and set(names.service_accounts) <= set(tech.SERVICE_LOGINS)
        assert {"DB_HOST", "DB_PORT", "DB_USER", "DB_NAME"} <= set(names.variables) and all(re.fullmatch(r"[A-Z]+(_[A-Z]+)+", name) for name in names.variables)
        seen = set()
        for _ in range(60):
            made = makers.make("connection_string_password", rng, site_context(rng, "FR", "devops_kubernetes_manifest", day, layout="code"))
            found = re.search(r"(?:://|User I[dD]=|user=|-u )([a-z_]+)[:;& ]", made.text)
            if found:
                seen.add(found.group(1))
        assert seen and seen <= set(names.service_accounts), (seen, names.service_accounts)
    gaming = tech.file_names(Context("en", "GB", "log", some_person(rng, "GB"), POOLS["GB"], TODAY, document_type=document_of("gaming")))
    assert {name.partition("_")[0].lower() for name in gaming.variables} - {"db", "log"} <= set(tech.DOMAIN_SERVER_ROLES["gaming"])


def test_a_directory_export_holds_the_login_formats_of_a_directory():
    """D23: the attributes of an LDIF file are uid, sAMAccountName and userPrincipalName; a Kerberos principal is no attribute of an entry."""
    rng = random.Random("ldif")
    formats = Counter()
    for _ in range(200):
        made = makers.make("windows_or_directory_login", rng, site_context(rng, "US", "software_ldif_export"))
        formats[made.format] += 1
        assert made.cue in ("uid", "sAMAccountName") or made.format == "UPN"  # "userPrincipalName" is a key in camel case: only a sheet in that style shows it
    assert set(formats) == {"LDAP uid", "domain login", "UPN"}
    camel = dataclasses.replace(site_context(rng, "US", "software_ldif_export"), label_style="camel")
    assert {makers.make("windows_or_directory_login", rng, camel).cue for _ in range(80)} >= {"uid", "userPrincipalName"}
    assert "Kerberos" in {makers.make("windows_or_directory_login", rng, context_for("US", some_person(rng, "US"), "key_value")).format for _ in range(200)}


def test_a_deployment_file_holds_no_session_cookie_of_a_browser():
    """Reading of round 3 (es-000363): 'JSESSIONID' in a Kubernetes manifest. A configuration file holds the token of a service."""
    rng = random.Random("session")
    manifest = {makers.make("bearer_or_session_token", rng, site_context(rng, "ES", "devops_kubernetes_manifest")).format for _ in range(200)}
    assert manifest and not manifest & {"session cookie", "PHP session"}
    log = {makers.make("bearer_or_session_token", rng, site_context(rng, "ES", "adtech_http_dump")).format for _ in range(200)}
    assert {"session cookie", "PHP session"} <= log
    assert all(any(description.startswith(start) for description in tech.FORMATS[entity_id]) for entity_id, start in tech.FORMAT_NOT_ON_LAYOUTS)


# ---------- round 4, the reading of 60 sheets by a fresh reader (results/logs/wide_fix4/sheet-reader-1) ----------

def test_a_link_with_a_query_stands_in_no_website_field():
    """Sheet reading of round 4: "Sitio web = https://www.supermercadoahorro.com/buscar?q=ancla" in the metadata of a photo and
    ".../suche?q=jacke&page=4" as the website of a software release; on the plan 27 of 90 forms and files with a public link held a query."""
    rng = random.Random(11)
    person = Person("Jonas", "Bucheli", "M", datetime.date(1990, 5, 1), POOLS["CH_DE"]["place"][0])
    formats = {}
    for layout, document in (("key_value", "software_release_metadata"), ("form", "retail_complaint_form"), ("csv", "adtech_browser_history_export"),
                             ("prose", "software_release_metadata")):
        sheet = dataclasses.replace(context_for("CH_DE", person, layout), document_type=document)
        formats[layout, document] = {makers.make("url_public", rng, sheet).format for _ in range(150)}
    assert "with query" not in formats["key_value", "software_release_metadata"] and "with query" not in formats["form", "retail_complaint_form"]
    assert "with query" in formats["csv", "adtech_browser_history_export"] and "with query" in formats["prose", "software_release_metadata"]


def test_an_ethereum_build_config_holds_no_bitcoin_key():
    """Sheet reading of round 4: a Bitcoin key in the wallet import format as the privateKey of a Hardhat config (5 of 13 on the plan)."""
    rng = random.Random(12)
    person = Person("Lucie", "Morel", "F", datetime.date(1992, 3, 9), POOLS["FR"]["place"][0])
    config = dataclasses.replace(context_for("FR", person, "config"), document_type="crypto_web3_config")
    chat = dataclasses.replace(context_for("FR", person, "chat"), document_type="crypto_wallet_support_chat")
    assert {makers.make("wallet_private_key", rng, config).format.split()[0] for _ in range(60)} == {"Ethereum,"}
    assert any(makers.make("wallet_private_key", rng, chat).format.startswith("Bitcoin") for _ in range(60))


# ---------- build round 5: label space v2 (decisions D40 N3, changes M07, S10, S11) ----------

NEW_TYPES = ("access_code_long", "device_pairing_or_setup_code", "eprescription_access_code", "basic_auth_encoded", "oauth_client_secret", "identity_provider_token",
             "secret_manager_token", "totp_seed_or_otpauth_uri", "master_or_unseal_key", "pem_private_key_escaped_one_line", "one_line_private_key_other_format",
             "medical_device_serial_or_udi")
NEW_SECRETS = [entity_id for entity_id in NEW_TYPES if taxonomy.ENTITY[entity_id].label_class in ("PASSWORD", "API_KEY_TOKEN", "PRIVATE_KEY")]
LONG_CODE_SHAPES = {
    "9 digits": r"[1-9]\d{8}", "9 digits with spaces": r"[1-9]\d{2} \d{3} \d{3}", "9 digits with hyphens": r"[1-9]\d{2}-\d{3}-\d{3}",
    "9 digits with dots": r"[1-9]\d{2}\.\d{3}\.\d{3}", "8 digits": r"[1-9]\d{7}", "10 digits": r"[1-9]\d{9}", "12 digits": r"[1-9]\d{11}",
}


def every_string(entity_id: str) -> list[tuple[str, Made, Context]]:
    """The strings of a type from the draws of every served country (300 each, outside a field or a cell)."""
    return [(string(entity_id, made), made, context) for country in COUNTRIES if (entity_id, country) in SERVED for made, context in drawn(entity_id, country)]


def is_day(year: int, month: int, day: int) -> bool:
    try:
        datetime.date(year, month, day)
    except ValueError:
        return False
    return 1900 <= year <= 2099


def test_the_new_types_of_round_5_are_in_the_scope():
    assert set(NEW_TYPES) <= set(SCOPE) and len(SCOPE) - len(NEW_TYPES) == 66
    assert {taxonomy.ENTITY[entity_id].label_class for entity_id in NEW_TYPES} == {"PIN_OR_CODE", "PASSWORD", "API_KEY_TOKEN", "PRIVATE_KEY", "DEVICE_ID"}
    assert sorted(country for country in COUNTRIES if ("eprescription_access_code", country) in SERVED) == ["DE", "IT"]
    with pytest.raises(KeyError):  # a type without a label list in the pool is an error, not a type with the labels of the module only
        tech._labels("no_type_of_the_pool", "9 digits", (), "en", "US")


def test_a_long_access_code_has_8_to_12_digits_its_grouping_and_no_date_shape():
    strings = every_string("access_code_long")
    assert {made.format for _, made, _ in strings} == set(LONG_CODE_SHAPES)
    nine = sum(made.format.startswith("9 digits") for _, made, _ in strings) / len(strings)
    assert 0.58 < nine < 0.62  # decision D40 N3: six in ten are 9-digit forms (an even draw of the 7 formats gives 0.571)
    counts = {description: tech.DRAW_COUNTS["access_code_long", description] for description in tech.FORMATS["access_code_long"]}
    assert sum(count for description, count in counts.items() if description.startswith("9 digits")) / sum(counts.values()) == 0.6
    assert all(description in tech.FORMATS[entity_id] for entity_id, description in tech.DRAW_COUNTS)
    for code, made, context in strings:
        digits = re.sub(r"\D", "", code)
        assert re.fullmatch(LONG_CODE_SHAPES[made.format], code) and 8 <= len(digits) <= 12, (made.format, code)
        assert not re.fullmatch(r"\d{3}[- ]\d{2}[- ]\d{4}", code)  # never the 3-2-4 form of a social security number
        for run in (digits[:8], digits[-8:]):  # no full day in digits: 20240317, 17032024, 03172024
            first, second, third, fourth = int(run[:2]), int(run[2:4]), int(run[4:6]), int(run[6:])
            assert not is_day(first * 100 + second, third, fourth) and not is_day(third * 100 + fourth, second, first) and not is_day(third * 100 + fourth, first, second), code
        assert made.text != code and fold(made.cue) in fold(made.text)  # the code cue stands in the same phrase
        assert re.search(r"code|c[oó]dig|codice", fold(made.cue)), made.cue
    assert tech._reads_as_day("20240317") and tech._reads_as_day("917032024") and tech._reads_as_day("031720241") and not tech._reads_as_day("308188605")
    assert taxonomy.ENTITY["access_code_long"].match == "placed_occurrence" and taxonomy.ENTITY["access_code_long"].evidence == "cue"
    assert {"it_helpdesk_code_message", "it_helpdesk_access_ticket"} <= set(taxonomy._ALSO_LISTED["access_code_long"])  # where one_time_code stands
    # Capacity: the document types of the type, each at 4 times the mean of a plan of 5,000 sheets per language, hold the 300 codes of
    # decision D40 (458 sheets with 13 of 567 document types: 1.5 times the target, decision D41.3). Before the fix round: 5 types, 176 sheets.
    listed = taxonomy._ALSO_LISTED["access_code_long"]
    assert len(set(listed)) == len(listed) and len(listed) * 4 * 5000 / len(taxonomy.DOCUMENT_TYPES) >= 300
    # running text only, never a form, a table or a file; wave 3 of round 5 (package doc-lists) added two letters of an authority
    assert all(taxonomy.DOCUMENT[document].layout in ("transcript", "chat", "short_text", "email", "prose", "prompt", "letter") for document in listed)


@pytest.mark.parametrize("country", ["US", "FR", "DE", "BR"])
def test_a_column_of_long_access_codes_keeps_one_format(country):
    for seed in range(12):
        first, rows, unfit = a_column("access_code_long", country, seed)
        assert not unfit and len(rows) == 30
        assert {(made.format, made.cue, made.style) for made in rows} == {(first.format, first.cue, first.style)}
        assert len({re.sub(r"\d", "9", made.value) for made in rows}) == 1  # one grouping in the whole column


def test_pairing_codes_and_the_access_code_of_a_prescription():
    for code, made, _ in every_string("device_pairing_or_setup_code"):
        shape = r"\d{6}" if made.format.startswith("Bluetooth") else rf"[{tech.DEVICE_CODE}]{{4}}-[{tech.DEVICE_CODE}]{{4}}"
        assert re.fullmatch(shape, code), (made.format, code)
    for code, made, context in every_string("eprescription_access_code"):
        if context.country == "DE":
            assert re.fullmatch(r"[0-9a-f]{64}", code) and made.insert
        else:
            assert context.country == "IT" and re.fullmatch(r"\d{4}", code) and not 1900 <= int(code) <= 2099 and not made.insert


def test_an_encoded_secret_takes_the_class_that_its_field_name_tells():
    """Rule S11: the Base64 of login:password under 'Authorization: Basic', 'auth' or '_auth' is a PASSWORD; a seed, a master key and a private key
    on one line are PRIVATE_KEY; a client secret is API_KEY_TOKEN. Each stands behind a name that tells it."""
    names = {
        "basic_auth_encoded": ("PASSWORD", r"authorization: basic|auth"), "totp_seed_or_otpauth_uri": ("PRIVATE_KEY", r"secret|key|cle|clave|schlussel|chiave|chave"),
        "master_or_unseal_key": ("PRIVATE_KEY", r"unseal key|master_key"), "pem_private_key_escaped_one_line": ("PRIVATE_KEY", r"private_?key"),
        "one_line_private_key_other_format": ("PRIVATE_KEY", r"age"), "oauth_client_secret": ("API_KEY_TOKEN", r"client_?secret"),
        "identity_provider_token": ("API_KEY_TOKEN", r"ssws|okta"),
    }
    for entity_id, (label_class, words) in names.items():
        for value, made, _ in every_string(entity_id):
            own = [part for part in makers.pieces(entity_id, made) if part.entity_type == entity_id]
            assert len(own) == 1 and own[0].label_class == label_class and made.text[own[0].start:own[0].end] == value
            assert made.cue and re.search(words, fold(made.cue)) and fold(made.cue) in fold(made.text), (entity_id, made.cue)
            assert made.cue not in value


def test_the_key_part_of_a_connection_string_is_one_key_span():
    """Rule S11: the key part of a connection string is API_KEY_TOKEN, and only the key is in the span."""
    keys = [(made, context) for made, context in drawn("cloud_provider_key", "US") if made.format.startswith("Azure storage account key")]
    assert len(keys) > 30
    for made, _ in keys:
        assert not made.parts and re.fullmatch(r"[A-Za-z0-9+/]{86}==", made.value) and made.text.count("AccountKey=") <= 1
        assert taxonomy.ENTITY["cloud_provider_key"].label_class == "API_KEY_TOKEN" and "AccountKey" not in made.value


PLACEHOLDER = re.compile(r"x{6,}|\*{3,}|<[^>]+>|\$\{|\{\{|changeme|your[_-]|example|redacted|placeholder|dummy|0{12,}|1234567", re.IGNORECASE)
CLIENT_ID = re.compile(rf"{UUID}|\.apps\.googleusercontent\.com$|^0oa[A-Za-z0-9]{{17}}$|^pk_(live|test)_")
FINGERPRINT = re.compile(r"^SHA256:|^(?:[0-9A-Fa-f]{2}:){15,}[0-9A-Fa-f]{2}$|^age1[a-z0-9]{58}$")


@pytest.mark.parametrize("entity_id", NEW_SECRETS)
def test_no_new_secret_is_a_placeholder_a_client_id_or_a_fingerprint(entity_id):
    """Rule S11: a placeholder, a client id, a publishable key and a fingerprint have no label, so no maker gives one. No draw is a sample constant."""
    for value, made, _ in every_string(entity_id):
        assert value not in NEVER_LABELLED and not CLIENT_ID.search(value) and not FINGERPRINT.search(value), (entity_id, value[:60])
        assert made.format.startswith(("basic auth", "Docker", "npm", "in a", "in an")) or not PLACEHOLDER.search(value), (entity_id, value[:60])


def test_the_one_line_pem_key_has_no_line_break_and_one_span():
    strings = every_string("pem_private_key_escaped_one_line")
    assert {made.format for _, made, _ in strings} == {"in an environment variable", "in a JSON or YAML string"}
    for value, made, _ in strings[::7]:
        assert "\n" not in made.text and "\\n" in value and not made.parts and made.insert
        assert made.text.count(value) == 1 and (made.start, made.end) != (0, len(made.text))
        check_pem(value.replace("\\n", "\n"))  # the block that the string spells


def bech32_is_valid(text: str) -> bool:
    """The Bech32 check of BIP-173, written again here."""
    prefix, _, data = text.lower().rpartition("1")
    checksum = 1
    for value in [ord(char) >> 5 for char in prefix] + [0] + [ord(char) & 31 for char in prefix] + ["qpzry9x8gf2tvdw0s3jn54khce6mua7l".index(char) for char in data]:
        top = checksum >> 25
        checksum = (checksum & 0x1FFFFFF) << 5 ^ value
        for index, generator in enumerate((0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)):
            checksum ^= generator if top >> index & 1 else 0
    return checksum == 1


def test_an_age_identity_has_its_bech32_checksum():
    # public valid strings: two test vectors of BIP-173 and two addresses of its examples
    for valid in ("A12UEL5L", "abcdef1qpzry9x8gf2tvdw0s3jn54khce6mua7lmqqqxw", "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4", "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"):
        assert bech32_is_valid(valid)
    assert tech._bech32("a", b"") == "a12uel5l" and not bech32_is_valid("a12uel5m")
    for value, _, _ in every_string("one_line_private_key_other_format")[::5]:
        assert re.fullmatch(r"AGE-SECRET-KEY-1[02-9AC-HJ-NP-Z]{58}", value) and bech32_is_valid(value), value


def gs1_is_valid(number: str) -> bool:
    return sum(int(digit) * (3 if index % 2 else 1) for index, digit in enumerate(reversed(number))) % 10 == 0


def test_a_udi_holds_a_valid_gtin_a_serial_part_and_dates_around_the_document():
    assert gs1_is_valid("04012345678901") and not gs1_is_valid("04012345678902") and gs1_is_valid("51022222233336")  # the example of the FDA guidance
    for example in map(taxonomy.example_of, taxonomy.verified_formats("medical_device_serial_or_udi")):
        assert gs1_is_valid(example[4:18]) and "(21)" in example
    for udi, made, context in every_string("medical_device_serial_or_udi"):
        parsed = re.fullmatch(r"\(01\)(\d{14})(?:\(11\)(\d{6})|\(17\)(\d{6})\(10\)([A-Z]{1,2}\d{4,6}))\(21\)([A-Z0-9]{6,10})", udi)
        assert parsed and gs1_is_valid(parsed[1]) and not made.parts, udi
        assert parsed[1][0] != "9", udi  # the indicator digit 9 is an item of variable measure, never a device
        day = datetime.datetime.strptime(parsed[2] or parsed[3], "%y%m%d").date()
        assert day < context.today if parsed[2] else day > context.today
        assert makers.pieces("medical_device_serial_or_udi", made)[0].label_class == "DEVICE_ID"


def test_a_totp_seed_is_base32_and_in_a_uri_the_span_is_the_secret_parameter():
    strings = every_string("totp_seed_or_otpauth_uri")
    assert {made.format for _, made, _ in strings} == set(tech.FORMATS["totp_seed_or_otpauth_uri"])
    for seed, made, context in strings:
        plain = seed.replace(" ", "").upper()
        assert re.fullmatch(r"[A-Z2-7]+", plain) and len(plain) in (16, 26, 32) and plain != "JBSWY3DPEHPK3PXP", seed
        if made.format.startswith("otpauth URI"):
            assert re.fullmatch(rf"otpauth://totp/[a-z0-9-]+:[^?]+\?secret={seed}&issuer=[a-z0-9-]+(&[a-z]+=[A-Z0-9]+)*", made.text), made.text
            classes = {made.text[part.start:part.end]: part.label_class for part in made.parts}
            assert classes[seed] == "PRIVATE_KEY" and set(classes.values()) == {"PRIVATE_KEY", "USERNAME"}
            assert made.text.partition(":" + [text for text in classes if text != seed][0])[0].startswith("otpauth://totp/")  # the account is the login piece
        elif made.format.startswith("setup key"):
            assert re.fullmatch(r"[a-z2-7]{4}( [a-z2-7]{4})+", seed) and not made.parts


def test_the_tokens_of_identity_providers_and_secret_managers_have_the_shapes_of_the_scanner_rules():
    """The shapes of the gitleaks rules (read on 2026-11-26)."""
    shapes = {
        ("identity_provider_token", "Okta"): r"00[\w=-]{40}", ("secret_manager_token", "Vault batch"): r"hvb\.[\w-]{138,300}",
        ("secret_manager_token", "Vault legacy"): r"s\.[A-Za-z0-9]{24}", ("secret_manager_token", "Doppler"): r"dp\.pt\.[A-Za-z0-9]{43}",
        ("secret_manager_token", "1Password"): r"ops_eyJ[a-zA-Z0-9+/]{250,}", ("master_or_unseal_key", "Vault unseal key"): r"[A-Za-z0-9+/]{43}[A-Za-z0-9+/=]",
        ("master_or_unseal_key", "Rails master key"): r"[0-9a-f]{32}", ("oauth_client_secret", "40 hex"): r"[0-9a-f]{40}",
        ("oauth_client_secret", "letters and digits"): r"[A-Za-z0-9]{32,48}",
    }
    made_formats = set()
    for entity_id in {entity_id for entity_id, _ in shapes}:
        for value, made, _ in every_string(entity_id):
            start = next(start for (type_id, start) in shapes if type_id == entity_id and made.format.startswith(start))
            made_formats.add((entity_id, start))
            assert re.fullmatch(shapes[entity_id, start], value), (entity_id, made.format, value[:50])
    assert made_formats == set(shapes)


# Words of a field label, in lower case as the label lists of the six languages write them -> the start of the format that the label names.
# None: the label names a format that is not made, or the whole string around the value, and stands over no value.
LABEL_WORDS = {
    "master_or_unseal_key": {
        r"unseal_keys": None, r"unseal|vault|descellement|déverrouillage|desbloqueo|entsiegelung|sblocco|desbloqueio": "Vault unseal key",
        r"rails|master|maîtresse|principale|maestra|mestra": "Rails master key",
    },
    "secret_manager_token": {
        r"vault": "Vault", r"doppler": "Doppler",
        r"1password|service.account|compte de service|cuenta de servicio|account di servizio|conta de serviço": "1Password",
    },
    "totp_seed_or_otpauth_uri": {r"otpauth": None},
    "medical_device_serial_or_udi": {r"udi[-_ ][dp]i\b": None},
    "device_pairing_or_setup_code": {r"wps|homekit": None, r"bluetooth": "Bluetooth passkey"},
    "oauth_client_secret": {r"google": None},
    "identity_provider_token": {r"google|oauth|refresh|access|accès|acceso|accesso|acesso|zugriff|actualis|actualiz|aktualisier|aggiornamento": None},
    "one_line_private_key_other_format": {r"nostr|stellar|seed|graine": None},
    "pem_private_key_escaped_one_line": {r"ssh": None},
    "basic_auth_encoded": {r"header|cabeçalho|authorization|autorización|autorizzazione|autorização": "basic auth header"},
}


@pytest.mark.parametrize("entity_id", sorted(LABEL_WORDS))
def test_a_label_of_one_product_or_part_stands_over_no_value_of_another_one(entity_id):
    """Review of wave 2, on the labels of the label run. Measured before (300 draws per type): 5 unseal labels over a Rails key ('Clé de
    déverrouillage du coffre'), 4 'Service-Account-Token' over a Doppler or Vault token, 'otpauth URI' over the bare seed, 37 full UDI
    strings under 'UDI-DI' or 'UDI-PI'."""
    in_pool = {label.lower() for country in COUNTRIES if (entity_id, country) in SERVED for label in common.field_labels(entity_id, LANGUAGE_OF[country], country)}
    for words in LABEL_WORDS[entity_id]:  # each rule of the table is about labels that the pool holds
        assert any(re.search(rf"(?<![a-zà-ÿ])(?:{words})", label) for label in in_pool), words
    cues, formats = Counter(), set()
    for country in COUNTRIES:
        if (entity_id, country) not in SERVED:
            continue
        for kind in ("field", "cell"):
            for made, _ in draw(entity_id, country, seed=7, kind=kind):
                cues[made.cue] += 1
                formats.add(made.format)
                for words, start in LABEL_WORDS[entity_id].items():
                    if re.search(rf"(?<![a-zà-ÿ])(?:{words})", made.cue.lower()):
                        assert start is not None and made.format.startswith(start), (made.cue, made.format)
    assert formats == set(tech.FORMATS[entity_id]) and len(cues) >= 4  # every format still finds a label, in more than one wording


# ---------- build round 5, wave 3 (package misc) ----------

def test_a_test_key_of_a_payment_provider_is_made_in_its_full_format():
    """Change S11, lead item B14: a test key in full format is labelled like a live key (the class text of API_KEY_TOKEN names sk_test_), so
    the maker gives one: the prefix sk_test_ and the body of a live key, under a label of the secret key and never under a label of the
    webhook secret, of Shopify or of Square. A publishable key (pk_test_) is never made."""
    assert "Stripe test key" in descriptions("payment_provider_key") and "sk_test_" in taxonomy.CLASS["API_KEY_TOKEN"].definition
    strings = every_string("payment_provider_key")
    test_keys = [(value, made) for value, made, _ in strings if made.format == "Stripe test key"]
    live_keys = [value for value, made, _ in strings if made.format == "Stripe secret key"]
    assert 0.1 < len(test_keys) / len(strings) < 0.3 and 0.1 < len(live_keys) / len(strings) < 0.3, (len(test_keys), len(live_keys), len(strings))
    for value, made in test_keys:
        assert re.fullmatch(r"sk_test_([A-Za-z0-9]{24}|[A-Za-z0-9]{99})", value) and not made.parts and made.value == value, value
        assert taxonomy.ENTITY["payment_provider_key"].label_class == "API_KEY_TOKEN"
    assert {len(value) for value, _ in test_keys} == {len("sk_test_") + 24, len("sk_test_") + 99}
    assert not [value for value, _, _ in strings if value.startswith(("pk_", "rk_"))]
    cues = Counter()
    for country in COUNTRIES:
        for kind in ("field", "cell"):
            for made, _ in draw("payment_provider_key", country, seed=11, kind=kind, count=150):
                if made.format == "Stripe test key":
                    cues[fold(made.cue)] += 1
    assert len(cues) >= 4 and not [cue for cue in cues if re.search(r"webhook|shopify|square", cue)], cues


def test_the_signing_secret_of_an_application_is_no_seed_of_a_one_time_password_generator():
    """Lead item C10: the seed of a one-time-password generator is PRIVATE_KEY (totp_seed_or_otpauth_uri, change S11). The entry of the
    signing secret (API_KEY_TOKEN) names no TOTP format and no TOTP cue any more: one string had two classes in the taxonomy."""
    secret, seed = taxonomy.ENTITY["app_signing_secret"], taxonomy.ENTITY["totp_seed_or_otpauth_uri"]
    assert secret.label_class == "API_KEY_TOKEN" and seed.label_class == "PRIVATE_KEY"
    assert {taxonomy.description_of(form).split(",")[0].split()[0] for form in secret.formats} == {"Django", "Laravel", "JWT"}
    words = " ".join((*secret.formats, secret.check_rule, *secret.cues)).lower()
    assert not re.search(r"totp|otpauth|setup key|base32", words), words
    assert "totp_seed_or_otpauth_uri" in " ".join(secret.lookalikes) + secret.notes  # the entry points to the type of the seed
    assert set(tech.FORMATS["app_signing_secret"]) == {taxonomy.description_of(form) for form in secret.formats}


def test_the_access_code_of_a_prescription_is_of_germany_and_italy_and_says_why():
    """Lead item C10: the proposal names IT and GB too. Web check of 2026-11-27. England: the prescription id of the Electronic
    Prescription Service (18 characters, printed as a barcode on the token) is a number of the prescription (HEALTH_ID); there is no
    access code. Italy: the ricetta bianca elettronica has a short number of four digits, the PIN-NRBE, beside its number (NRBE). The
    entry has the Italian format since package misc-2 (gate G3); the label step of build round 5 gave the Italian field labels of the type."""
    entry = taxonomy.ENTITY["eprescription_access_code"]
    assert entry.countries == ("DE", "IT") and [taxonomy.description_of(form).split()[0] for form in entry.formats] == ["DE", "IT"]
    assert "PIN-NRBE" in entry.notes and "GB" in entry.notes and "HEALTH_ID" in entry.notes and "PIN-NRBE" in " ".join(entry.cues)
    assert set(tech.FORMATS["eprescription_access_code"]) == {taxonomy.description_of(form) for form in entry.formats}
    assert "it" in tech.CARRIERS["erezept"] and "de" in tech.CARRIERS["erezept"]


# ---------- build round 5, package misc-2 (after gate G3) ----------

ITALIAN_PIN_LABELS = ["PIN-NRBE", "PIN della ricetta", "PIN ricetta bianca", "Codice PIN ricetta"]  # test labels (rule C11), not the labels of the pool


@pytest.fixture
def italian_labels(monkeypatch):
    """The field labels of the Italian pool as a table that the test can change (rule C11). The caches of makers/tech.py that read the labels
    are cleared before and after; the key words of the Italian lists (common._key_vocabulary) are read before the change, so that no other
    test sees the test labels."""
    real = common._type_labels
    common._key_vocabulary("it")
    labels = {type_id: dict(by_country) for type_id, by_country in real("it").items()}
    monkeypatch.setattr(common, "_type_labels", lambda lang: labels if lang == "it" else real(lang))
    for cache in (tech._labels, tech._served):
        cache.cache_clear()
    yield labels
    for cache in (tech._labels, tech._served):
        cache.cache_clear()


def test_the_pin_of_an_italian_prescription_is_made_when_the_pool_has_its_labels(italian_labels):
    """Backlog of wave 3 (package misc): the PIN-NRBE of a ricetta bianca elettronica, four digits. With field labels of the Italian pool
    the maker serves Italy: the code stands behind its name in a sentence and under a label of the type in a field, it is never a year,
    and it is not inserted by code (the German code of 64 characters is)."""
    italian_labels["eprescription_access_code"] = {"IT": ITALIAN_PIN_LABELS}
    assert makers.serves("eprescription_access_code", "IT", "it") and makers.serves("eprescription_access_code", "DE", "de")
    for kind in LAYOUTS:
        for made, context in draw("eprescription_access_code", "IT", seed=21, kind=kind, count=120):
            code = string("eprescription_access_code", made)
            assert made.format == "IT PIN-NRBE of a ricetta bianca elettronica, 4 digits" and re.fullmatch(r"\d{4}", code), made
            assert not 1900 <= int(code) <= 2099 and not made.insert and made.cue, made
            if kind == "prose":
                assert re.search(r"PIN", made.cue) and made.text.index(made.cue) < made.start, made
            elif context.label_style == "words" and not context.english_keys:
                assert made.cue in (*ITALIAN_PIN_LABELS, *tech.CARRIERS["erezept"]["it"][0], "pin_nrbe"), made  # pin_nrbe: the key of the module
    german = {made.format for made, _ in draw("eprescription_access_code", "DE", seed=21, count=40)}
    assert german == {"DE E-Rezept access code, 64 hex"}


def test_a_type_is_not_served_in_a_country_whose_pool_has_no_labels_of_it(italian_labels):
    """A format of a new country is in the taxonomy before a label run. Until the pool has the field labels of the type for that country
    the maker does not serve it there (as makers/government.py and makers/pooled.py do), so that a sheet of the country is built without
    the type and without an error."""
    italian_labels.pop("eprescription_access_code", None)
    assert not makers.serves("eprescription_access_code", "IT", "it") and makers.serves("eprescription_access_code", "DE", "de")
    assert tech._served("eprescription_access_code", "IT", "it") == () and tech._served("eprescription_access_code", "DE", "de")
    with pytest.raises(ValueError, match="not served"):
        makers.make("eprescription_access_code", random.Random(1), context_for("IT", some_person(random.Random(1), "IT"), "form"))
    with pytest.raises(KeyError):  # a type that is unknown to the pool of every language stays an error
        tech._labels("no_type_of_the_pool", "9 digits", (), "en", "US")


def test_a_pool_that_cannot_be_read_is_an_error_and_not_a_type_without_labels(monkeypatch):
    """Review of package misc-2 (fix round): the label rule of tech._served took every KeyError of the label lists as "no labels", so a
    pool file without its label table read as "not served" without a word. Only the missing list of the type or of the country is "no
    labels"; any other missing key is the error of the pool file."""
    def broken(lang: str) -> dict:
        raise KeyError("field_labels")

    monkeypatch.setattr(common, "_type_labels", broken)
    tech._served.cache_clear()
    try:
        with pytest.raises(KeyError, match="field_labels"):
            makers.serves("eprescription_access_code", "IT", "it")
    finally:
        tech._served.cache_clear()
