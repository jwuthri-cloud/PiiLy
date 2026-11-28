"""Value sheets for TRAINING documents.

Differences from the test sheets (sheets.py), on purpose:
- names, places, streets, companies and e-mail domains come from the per-country pools
  (pools.py), not from Faker, and cover 19 countries;
- more forms of each value: name orders, a first name or a surname alone, lower-case names,
  written-out dates, several address layouts, and phone, ID, bank and key shapes per country;
- more documents without PII and more look-alikes: ordinary words spelled like names, dates
  that are not birth dates, bare numbers, hashes, row ids and service accounts;
- other document kinds, including very short texts, long texts and record sets (tables,
  lists and logs where every row holds different values);
- a topic and a document date on each sheet, so the scenes vary.
"""

from __future__ import annotations

import json
import random
import re
import string
import uuid
from collections import Counter
from collections.abc import Callable
from typing import NamedTuple

from faker import Faker

from .pools import COUNTRIES, POOLS
from .sheets import Item, Sheet, _ascii

MONTHS = {
    "en": "January February March April May June July August September October November December".split(),
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(),
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split(),
    "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(),
}


class Genre(NamedTuple):
    name: str  # the kind of document, shown to the writer
    family: str  # prose, structured or short: sets the length and the share of PII-free texts
    setting: str  # key of KIND_WEIGHTS: which kinds of PII are likely there
    casual: bool = False  # chats and notes: people are more often named by first name only
    records: tuple[str, ...] | None = None  # may hold a record set of people; the kinds a record can carry besides name and e-mail
    log: bool = False  # may hold a record set of IP addresses and user names
    orders: bool = False  # a parcel tracking number fits here
    clean: bool = False  # mostly without personal data


GENRES = [
    Genre("reply in a long e-mail thread, with a quoted earlier message", "prose", "general", records=()),
    Genre("complaint letter to a company", "prose", "admin"),
    Genre("job application cover letter", "prose", "application"),
    Genre("meeting minutes with action points", "prose", "general", records=()),
    Genre("incident or accident report", "prose", "admin"),
    Genre("school or university administrative letter", "prose", "admin"),
    Genre("tenancy, utility or telecom customer letter", "prose", "admin"),
    Genre("police, court or public-office statement in plain administrative style", "prose", "admin"),
    Genre("doctor's or hospital discharge summary", "prose", "admin"),
    Genre("travel booking confirmation with itinerary", "prose", "admin"),
    Genre("personal blog post or diary entry", "prose", "public"),
    Genre("news-style article about a local event", "prose", "public"),
    Genre("product review or marketplace listing", "prose", "public"),
    Genre("internal wiki page or how-to guide", "prose", "tech"),
    Genre("newsletter or marketing e-mail", "prose", "public"),
    Genre("phone-call notes taken quickly by an agent", "prose", "general", casual=True),
    Genre("text-message conversation between two people", "prose", "general", casual=True),
    Genre("help-desk ticket with a description and several comments", "prose", "tech"),
    Genre("filled-in web form shown as labelled fields", "structured", "admin"),
    Genre("database rows or an SQL insert statement with a comment", "structured", "tech",
          records=("USERNAME", "PHONE", "DATE_OF_BIRTH", "ID_NUMBER", "IP_ADDRESS")),
    Genre("server, access or audit log lines", "structured", "tech", log=True),
    Genre("configuration file (.env, YAML or INI) with comments", "structured", "tech"),
    Genre("JSON API request or response with a note from a developer", "structured", "tech", records=("USERNAME", "PHONE", "IP_ADDRESS")),
    Genre("spreadsheet export with a header row and several rows, tab- or semicolon-separated", "structured", "general",
          records=("PHONE", "ID_NUMBER", "DATE_OF_BIRTH")),
    Genre("source-code snippet with comments and a test fixture", "structured", "tech"),
    Genre("stack trace or bug report pasted in a chat", "structured", "tech", casual=True),
    Genre("e-mail signature block and legal footer", "structured", "admin"),
    Genre("payslip, bank statement lines or receipt", "structured", "admin"),
    Genre("shipping label or delivery tracking history", "structured", "admin", orders=True),
    Genre("inventory or price list as CSV", "structured", "general", clean=True),
    Genre("sensor or metrics log", "structured", "tech", clean=True),
    Genre("order lines or ledger without customer data", "structured", "general", orders=True, clean=True),
    Genre("a single short chat message", "short", "general"),
    Genre("a single survey answer or feedback comment", "short", "general"),
    Genre("a subject line or a notification text", "short", "general"),
    Genre("a list of column titles or form field names", "short", "general"),
    Genre("one or two sentences from a note", "short", "general"),
    Genre("a search query or a short question to an assistant", "short", "general"),
]
GENRE = {genre.name: genre for genre in GENRES}

# family -> (word counts, weights). The two longest prose lengths are 12% of the prose sheets.
WORDS = {
    "prose": ([80, 120, 180, 260, 400, 550, 800, 1200], [15, 15, 15, 15, 14, 14, 6, 6]),
    "structured": ([60, 100, 160, 240, 400], [1, 1, 1, 1, 1]),
    "short": ([4, 8, 15, 25, 40], [1, 1, 1, 1, 1]),
}
WORDS_PER_LINE = 8  # structured kinds are asked for in lines
PII_FREE = {"prose": 0.2, "structured": 0.2, "short": 0.5}
CLEAN_PII_FREE = 0.5  # for the kinds marked clean
SINGLE_ITEM = 0.3  # share of PII sheets with exactly one value
MAX_ITEMS = {"prose": 8, "structured": 8, "short": 2}
RECORD_SET = 0.5  # share of PII sheets with a record set, in the kinds that allow one
REGISTERS = ["formal", "neutral", "casual", "hurried, with abbreviations"]
NO_CAPITALS = "no capital letters at sentence starts and loose punctuation, but every given value exactly as written"
NOISE = [("clean spelling", 0.6), ("a few typos or missing accents in ordinary words, never inside a given value", 0.25), (NO_CAPITALS, 0.15)]
LOWER_NAME, LOWER_NAME_NO_CAPITALS = 0.02, 0.7  # share of names written in lower case
KINDS = ["EMAIL", "PHONE", "ADDRESS", "ID_NUMBER", "FINANCIAL", "DATE_OF_BIRTH", "USERNAME", "IP_ADDRESS", "SECRET"]
KIND_WEIGHTS = {
    "general": [5, 5, 4, 3, 3, 2, 3, 0.7, 1],
    "admin": [4, 5, 6, 6, 4, 5, 1, 0.3, 0.3],
    "application": [4, 5, 6, 6, 0, 5, 1, 0.3, 0.3],
    "tech": [5, 1, 1, 2, 1, 1, 6, 6, 6],
    "public": [5, 4, 1, 0, 0, 0.5, 4, 0, 0],
}

SECTORS = [
    "dental practice", "bakery", "car repair shop", "public library", "football club", "housing cooperative", "insurance broker",
    "online bookshop", "veterinary clinic", "architecture office", "language school", "municipal waterworks", "farm cooperative",
    "law firm", "pharmacy", "hotel", "music festival", "software start-up", "logistics warehouse", "university department",
    "tax adviser", "fitness studio", "travel agency", "primary school", "hospital ward", "telecom provider", "bank branch",
    "museum", "construction company", "charity", "town hall", "bus company", "electricity supplier", "furniture shop", "recruitment agency",
]
SITUATIONS = [
    "a first contact", "a follow-up after no answer", "a mistake that must be corrected", "a missed deadline", "a change of plans",
    "a request for a document", "a routine case with nothing special", "a complaint", "a cancellation", "a handover to a colleague",
    "an urgent problem", "a yearly review", "thanks after good service", "a new registration", "a move to a new system",
]

PERSON_KIND = "person (the name as this document uses it, then other allowed forms)"
BIRTH_YEARS = ([(1930, 2007), (2008, 2025)], [0.85, 0.15])  # adults, children
EVENT_YEARS, OLD_YEARS = (2019, 2026), (1950, 2018)
OLD_DATE_KINDS = [
    "date the person was hired", "contract start date", "date of death", "issue date of an identity document",
    "expiry date of a document", "founding date of the company", "graduation date", "date of an old invoice",
]
DOTTED_DATES = {"CH_FR", "IT"}  # write dd.mm.yyyy beside dd/mm/yyyy; German-language sheets write only the dotted form

# country -> (share of numbers made from these patterns, patterns). The rest comes from Faker, which has no
# numbers of its own for IE, BE, QC and MX, only the +34 form for ES and no mobile form for BR.
# '#' is any digit, 'N' a digit from 2 to 9.
PHONE_PATTERNS = {
    "IE": (1.0, ["087 ### ####", "086 ### ####", "085 ### ####", "083 ### ####", "+353 87 ### ####", "+353 86 ### ####",
                 "+353 1 ### ####", "01 ### ####", "(021) ### ####", "+353 85#######"]),
    "BE": (1.0, ["047# ## ## ##", "048# ## ## ##", "049# ## ## ##", "047#/## ## ##", "+32 47# ## ## ##", "+32 48# ## ## ##",
                 "+32 2 ### ## ##", "02 ### ## ##", "04 ### ## ##", "+3249#######"]),
    "QC": (1.0, ["514-N##-####", "(418) N##-####", "+1 438 N##-####", "450 N##-####", "1-819-N##-####", "(581) N##-####", "514 N## ####"]),
    "MX": (1.0, ["+52 55 #### ####", "55 #### ####", "(33) #### ####", "+52 81 #### ####", "664 ### ####", "55-####-####"]),
    "ES": (0.5, ["6## ## ## ##", "6## ### ###", "9## ## ## ##", "9## ### ###", "7## ### ###", "6########"]),
    "BR": (0.4, ["(N#) 9####-####", "N# 9####-####", "+55 N# 9####-####", "(N#) 9#### ####"]),
}

# Countries for which Faker's IBAN starts with the country's own code and where people use IBANs.
IBAN_COUNTRIES = {"GB", "IE", "FR", "CH_FR", "CH_DE", "ES", "DE", "AT", "IT", "PT", "BR"}
NINO_FIRST, NINO_SECOND = "ABCEGHJKLMNOPRSTWXYZ", "ABCEGHJKLMNPRSTWXYZ"
DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"  # check letter of a Spanish DNI or NIE: number modulo 23
NINO_UNUSED = {"BG", "GB", "KN", "NK", "NT", "TN", "ZZ"}

PO_BOX = {
    "US": "PO Box", "CA": "PO Box", "AU": "PO Box", "GB": "PO Box", "IE": "PO Box", "FR": "BP", "BE": "BP", "CH_FR": "Case postale",
    "QC": "C.P.", "ES": "Apartado de Correos", "MX": "Apartado Postal", "AR": "Casilla de Correo", "CO": "Apartado Aéreo",
    "DE": "Postfach", "AT": "Postfach", "CH_DE": "Postfach", "IT": "Casella Postale", "PT": "Apartado", "BR": "Caixa Postal",
}
COLONIAS = ["Centro", "Roma Norte", "Del Valle", "Juárez", "Las Flores", "San Rafael", "Jardines del Sur", "Lomas Verdes", "El Mirador", "Santa María"]

HEX = "0123456789abcdef"
ALNUM = string.ascii_letters + string.digits
PASSWORD_WORDS = {
    "en": ["Summer", "Winter", "Sunshine", "Dragon", "Monkey", "Liverpool", "Welcome", "Football", "Princess", "London"],
    "fr": ["Soleil", "Marseille", "Bonjour", "Doudou", "Loulou", "Vacances", "Printemps", "Chocolat", "Azerty", "Paris"],
    "es": ["Verano", "Madrid", "Sevilla", "Tequiero", "Estrella", "Mariposa", "Futbol", "Princesa", "Chocolate", "Bonita"],
    "de": ["Sommer", "Winter", "Hamburg", "Schatz", "Passwort", "Fussball", "Sonnenschein", "Berlin", "Hallo", "Kuchen"],
    "it": ["Estate", "Juventus", "Napoli", "Amore", "Ciao", "Stella", "Milano", "Cucciolo", "Pizza", "Forza"],
    "pt": ["Verao", "Benfica", "Lisboa", "Flamengo", "Amor", "Estrela", "Saudade", "Porto", "Brasil", "Familia"],
}
HANDLE_WORDS = ["shadow", "pixel", "turbo", "ninja", "lucky", "storm", "cosmic", "retro", "night", "rocket", "pizza", "panda", "wolf", "ghost", "drift", "nova"]
WINDOWS_DOMAINS = ["CORP", "AD", "INTRA", "OFFICE", "HQ"]
SERVICE_ACCOUNTS = ["root", "admin", "www-data", "noreply", "postgres", "jenkins", "deploy", "nobody", "svc_backup", "svc_audit", "svc_mailer", "ci-runner", "backup-bot"]


def load_pools() -> dict[str, dict]:
    """Read the pools. A street entry loses its ', Town' tail (GB and BE entries have one): the town comes from the place pool."""
    pools = {}
    for key in COUNTRIES:
        pool = json.loads((POOLS / f"{key}.json").read_text())["pools"]
        pool["street"] = list(dict.fromkeys(street.split(", ")[0] for street in pool["street"]))
        pools[key] = pool
    return pools


def lines_for(words: int) -> int:
    """The number of lines asked for in place of `words` in a structured document."""
    return max(3, round(words / WORDS_PER_LINE))


def _token(rng: random.Random, alphabet: str, length: int) -> str:
    return "".join(rng.choice(alphabet) for _ in range(length))


def _opaque(rng: random.Random, length: int) -> str:
    """A URL-safe token: letters, digits, '-' and '_', with a letter or digit at both ends."""
    return _token(rng, ALNUM, 1) + _token(rng, ALNUM + "-_", length - 2) + _token(rng, ALNUM, 1)


def _fill(rng: random.Random, pattern: str) -> str:
    return "".join(rng.choice(string.digits) if ch == "#" else rng.choice("23456789") if ch == "N" else ch for ch in pattern)


def _fresh(make: Callable[[], Item], taken: set[str]) -> Item:
    """Draw until no form of the item is on the sheet yet, so one string never has two meanings in a document."""
    while True:
        item = make()
        forms = {form.casefold() for form in (item.value, *item.parts)}
        if not forms & taken:
            taken |= forms
            return item


def _mention_style(rng: random.Random, casual: bool) -> str:
    """How a document names a person: first name only, surname only, 'Surname, Given' or the full name."""
    given_only = 0.4 if casual else 0.2
    roll = rng.random()
    if roll < given_only:
        return "given"
    if roll < given_only + 0.1:
        return "surname"
    if roll < given_only + 0.15:
        return "listed"
    return "full"


def _full_name(rng: random.Random, lang: str, given: str, surname: str) -> tuple[str, list[str]]:
    roll = rng.random()
    if roll < 0.06:
        full = f"{surname} {given}"
    elif roll < (0.16 if lang == "fr" else 0.10):
        surname = surname.upper()
        full = rng.choice([f"{given} {surname}", f"{surname} {given}"])
    elif roll < 0.18 and lang == "en":
        full = f"{given} {rng.choice(string.ascii_uppercase)}. {surname}"
    else:
        full = f"{given} {surname}"
    forms = [given, surname]
    if rng.random() < 0.3:
        forms.append(f"{given[0]}. {surname}")
    return full, forms


def _person(rng: random.Random, pools: dict, lang: str, style: str, lower: bool) -> Item:
    given = rng.choice(pools["given_female"] if rng.random() < 0.5 else pools["given_male"])
    surname = rng.choice(pools["surname"])
    if lang in ("es", "pt") and rng.random() < 0.45:
        surname = f"{surname} {rng.choice(pools['surname'])}"
    if style == "given":
        person = Item("PERSON", "person, first name only: write no surname for this person", given)
    elif style == "surname":
        person = Item("PERSON", "person, surname only, written after a title such as Herr, Mme, Sig., Mr: write no first name", surname)
    elif style == "listed":
        person = Item("PERSON", PERSON_KIND, f"{rng.choice([surname, surname.upper()])}, {given}", [given, surname])
    else:
        person = Item("PERSON", PERSON_KIND, *_full_name(rng, lang, given, surname))
    if lower:
        person.value, person.parts = person.value.lower(), [part.lower() for part in person.parts]
    return person


def _written_date(rng: random.Random, lang: str, year: int, month: int, day: int) -> str:
    name = MONTHS[lang][month - 1]
    if lang == "en":
        return rng.choice([f"{name} {day}, {year}", f"{day} {name} {year}", f"{name[:3]} {day}, {year}"])
    if lang == "de":
        return f"{day}. {name} {year}"
    if lang in ("es", "pt"):
        return f"{day} de {name} de {year}"
    return f"{day} {name} {year}"


def _date(rng: random.Random, lang: str, country: str, years: tuple[int, int]) -> str:
    year, month, day = rng.randint(*years), rng.randint(1, 12), rng.randint(1, 28)
    if rng.random() < 0.4:
        return _written_date(rng, lang, year, month, day)
    if country in ("US", "CA"):
        local, short = [f"{month:02d}/{day:02d}/{year}"], f"{month}/{day}/{year % 100:02d}"
    elif lang == "de":
        local, short = [f"{day:02d}.{month:02d}.{year}"], f"{day}.{month}.{year % 100:02d}"
    else:
        second = f"{day:02d}.{month:02d}.{year}" if country in DOTTED_DATES else f"{day:02d}-{month:02d}-{year}"
        local, short = [f"{day:02d}/{month:02d}/{year}", second], f"{day:02d}/{month:02d}/{year % 100:02d}"
    return rng.choices([f"{year}-{month:02d}-{day:02d}", rng.choice(local), short], [2, 7, 1])[0]


def _birth_years(rng: random.Random) -> tuple[int, int]:
    return rng.choices(*BIRTH_YEARS)[0]


def _other_date(rng: random.Random, lang: str, country: str, birth_years: bool) -> Item:
    """A date that is not a birth date: a recent event, or an older date with its own meaning.

    With `birth_years` the year comes from the birth-date range, so the year alone does not tell the two apart.
    """
    if not birth_years and rng.random() < 0.5:
        return Item("DATE", "date of an event (not a birth date)", _date(rng, lang, country, EVENT_YEARS))
    years = _birth_years(rng) if birth_years else OLD_YEARS
    return Item("DATE", f"{rng.choice(OLD_DATE_KINDS)} (not a birth date)", _date(rng, lang, country, years))


def _street_line(rng: random.Random, country: str, street: str) -> str:
    """Street and house number in the country's order, sometimes with a flat, floor or door."""
    number = str(rng.randint(1, 240)) + (rng.choice(["A", "B", " bis"]) if rng.random() < 0.05 else "")
    extra = rng.random()
    if country in ("US", "CA", "AU", "GB", "IE"):
        return f"{number} {street}" + (f", {rng.choice(['Apt', 'Unit', 'Flat'])} {rng.randint(1, 60)}" if extra < 0.15 else "")
    if country in ("FR", "BE", "CH_FR", "QC"):
        line = rng.choice([f"{number} {street}", f"{number}, {street}"])
        return line + (rng.choice([f", Appt {rng.randint(1, 80)}", f", Bât. {rng.choice('ABCD')}", f", {rng.randint(2, 9)}e étage"]) if extra < 0.08 else "")
    if country == "ES":
        return f"{street} {number}" + (f", {rng.randint(1, 9)}º {rng.choice('ABCD')}" if extra < 0.3 else "")
    if country == "MX":
        return f"{street} {number}, Col. {rng.choice(COLONIAS)}"
    if country == "AR":
        return f"{street} {number}" + (f", Piso {rng.randint(1, 15)} Dpto {rng.choice('ABCDEF')}" if extra < 0.3 else "")
    if country == "CO":
        return f"{street} # {rng.randint(1, 120)}-{rng.randint(1, 99)}" + (f", Apto {rng.randint(101, 1204)}" if extra < 0.3 else "")
    if country == "AT":
        return f"{street} {number}" + (f"/{rng.randint(1, 40)}" if extra < 0.2 else "")
    if country in ("DE", "CH_DE"):
        return f"{street} {number}" + (f", {rng.randint(1, 6)}. {rng.choice(['OG', 'Stock'])}" if extra < 0.05 else "")
    if country == "IT":
        line = rng.choice([f"{street} {number}", f"{street}, {number}"])
        return line + (rng.choice([f", int. {rng.randint(1, 30)}", f", scala {rng.choice('ABC')}"]) if extra < 0.1 else "")
    if country == "PT":
        return f"{street} {number}" + (f", {rng.randint(1, 8)}.º {rng.choice(['Esq.', 'Dto.'])}" if extra < 0.3 else "")
    if country == "BR":
        return f"{street}, {number}" + (rng.choice([f", apto {rng.randint(11, 1504)}", f", bloco {rng.choice('ABCD')}"]) if extra < 0.25 else "")
    raise ValueError(f"no address layout for {country}")


def _town_line(rng: random.Random, country: str, place: dict) -> str:
    city, postcode, region = place["city"], place["postcode"], place["region"]
    if country == "IE" and len(postcode) == 3:  # the pool often holds only the first half of an Eircode
        postcode = f"{postcode} {_token(rng, string.ascii_uppercase + string.digits, 4)}"
    if country in ("US", "CA", "AU") and region:
        return f"{city}, {region} {postcode}"
    if country in ("US", "CA", "AU", "GB", "IE"):
        return rng.choice([f"{city} {postcode}", f"{city}, {postcode}"])
    if country == "QC" and region:
        return f"{city} ({region}) {postcode}"
    if country == "IT":
        return f"{postcode} {city}" + (f" ({region})" if region else "")
    if country == "BR":
        return f"{city} - {region}, {postcode}" if region else f"{city}, {postcode}"
    if country == "MX":
        return f"C.P. {postcode} {city}" + (f", {region}" if region and rng.random() < 0.5 else "")
    if country == "CO":
        return f"{city}, {region}" if region and rng.random() < 0.5 else city
    return f"{postcode} {city}"


def _address(rng: random.Random, pools: dict, country: str) -> str:
    place, street = rng.choice(pools["place"]), rng.choice(pools["street"])
    town = _town_line(rng, country, place)
    roll = rng.random()
    if roll < 0.03:
        return f"{PO_BOX[country]} {rng.randint(10, 9999)}, {town}"
    line = _street_line(rng, country, street)
    return line if roll < 0.18 else f"{line}, {town}"


def _phone(fake: Faker, rng: random.Random, country: str) -> str:
    share, patterns = PHONE_PATTERNS.get(country, (0.0, []))
    if rng.random() < share:
        phone = _fill(rng, rng.choice(patterns))
    else:
        phone = fake.phone_number()
        if not (country in ("US", "CA") and rng.random() < 0.05):
            phone = re.split(r"\s*x", phone)[0]  # Faker adds an 'x1234' extension to most North American numbers
    if rng.random() < 0.12:
        phone = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    return phone


def _nino(rng: random.Random) -> str:
    prefix = "ZZ"
    while prefix in NINO_UNUSED:
        prefix = rng.choice(NINO_FIRST) + rng.choice(NINO_SECOND)
    digits, suffix = _token(rng, string.digits, 6), rng.choice("ABCD")
    return rng.choice([f"{prefix}{digits}{suffix}", f"{prefix} {digits[:2]} {digits[2:4]} {digits[4:]} {suffix}"])


def _national_id(fake: Faker, rng: random.Random, country: str) -> tuple[str, str]:
    if country == "US":
        return "social security number", fake.ssn()
    if country == "GB":
        return "National Insurance number", _nino(rng)
    if country == "IE":
        return "PPS number", _token(rng, string.digits, 7) + rng.choice("ABCDEFGHIJKLMNOPQRSTUVW") + (rng.choice("ABHW") if rng.random() < 0.2 else "")
    if country == "FR":
        number = fake.ssn()
        spaced = f"{number[0]} {number[1:3]} {number[3:5]} {number[5:7]} {number[7:10]} {number[10:13]} {number[13:]}"
        return "numéro de sécurité sociale", rng.choice([number, spaced])
    if country == "ES":  # by hand: Faker draws these two from the global random state, which the seed does not fix
        foreigner = rng.random() < 0.5
        first = rng.choice("XYZ") if foreigner else ""
        body = _token(rng, string.digits, 7 if foreigner else 8)
        letter = DNI_LETTERS[int(f"{'XYZ'.index(first)}{body}" if foreigner else body) % 23]
        return ("NIE" if foreigner else "DNI"), f"{first}{body}{letter}"
    if country == "IT":
        return "codice fiscale", fake.ssn()
    if country == "BR":
        return "CPF", fake.cpf()
    if country == "DE":
        digits = _token(rng, string.digits, 11)
        return "Steuer-Identifikationsnummer", rng.choice([digits, f"{digits[:2]} {digits[2:5]} {digits[5:8]} {digits[8:]}"])
    if country == "PT":
        return "NIF", _token(rng, "1235689", 1) + _token(rng, string.digits, 8)
    return "national identity number", _token(rng, string.digits, rng.choice([8, 9, 10, 11]))


def _id_number(fake: Faker, rng: random.Random, country: str, roll: float) -> Item:
    """An identifier of a person. `roll` in [0, 1) picks the type, so the rows of a table can share one."""
    if roll < 0.45:
        return Item("ID_NUMBER", *_national_id(fake, rng, country))
    if roll < 0.6:
        return Item("ID_NUMBER", "passport number", _token(rng, string.ascii_uppercase, rng.choice([0, 1, 2])) + _token(rng, string.digits, rng.choice([7, 8, 9])))
    if roll < 0.72:
        return Item("ID_NUMBER", "vehicle licence plate", fake.license_plate())
    if roll < 0.86:
        # without a prefix, only the words around the number tell a customer number from an order number
        prefix = "" if rng.random() < 0.4 else rng.choice(["C", "K", "CL", "CUST-", "KD-", "M-", "ID"])
        return Item("ID_NUMBER", "customer or member number of the person", prefix + _token(rng, string.digits, rng.randint(6, 10)))
    if roll < 0.93:
        return Item("ID_NUMBER", "employee or student number of the person", rng.choice(["EMP", "E-", "S", "MAT-"]) + _token(rng, string.digits, rng.randint(5, 8)))
    return Item("ID_NUMBER", "health insurance or patient number", _token(rng, string.ascii_uppercase, rng.choice([0, 1])) + _token(rng, string.digits, rng.randint(9, 12)))


def _bank_account(fake: Faker, rng: random.Random, country: str) -> tuple[str, str]:
    """The account identifier people of this country give: an IBAN where IBANs are used, else the local form."""
    digits = string.digits
    if country in IBAN_COUNTRIES or country == "BE":
        if country == "BE":  # Faker has no Belgian IBAN: 12 digits and the two IBAN check digits ('B' = 11, 'E' = 14)
            account = _token(rng, digits, 12)
            iban = f"BE{98 - int(account + '111400') % 97:02d}{account}"
        else:
            iban = fake.iban()
        return "IBAN", " ".join(iban[i:i + 4] for i in range(0, len(iban), 4)) if rng.random() < 0.5 else iban
    if country == "US":
        return "bank routing number and account number, written together like this", f"{rng.choice('0123')}{_token(rng, digits, 8)} {_token(rng, digits, rng.randint(8, 12))}"
    if country in ("CA", "QC"):
        return "bank account as transit-institution-account", f"{_token(rng, digits, 5)}-{_token(rng, digits, 3)}-{_token(rng, digits, 7)}"
    if country == "AU":
        return "BSB and bank account number, written together like this", f"{_token(rng, digits, 3)}-{_token(rng, digits, 3)} {_token(rng, digits, rng.randint(8, 9))}"
    if country == "MX":
        return "CLABE (bank account number)", _token(rng, digits, 18)
    if country == "AR":
        return "CBU (bank account number)", _token(rng, digits, 22)
    if country == "CO":
        return "bank account number", _token(rng, digits, rng.randint(10, 11))
    raise ValueError(f"no bank account form for {country}")


def _card(rng: random.Random) -> str:
    """A card number with a valid check digit: 16 digits written 4-4-4-4 (85%) or 15 digits written 4-6-5."""
    if rng.random() < 0.85:
        prefix, groups = rng.choice(["4", "4", "51", "52", "53", "54", "55", "6011"]), [4, 4, 4, 4]
    else:
        prefix, groups = rng.choice(["34", "37"]), [4, 6, 5]
    body = prefix + _token(rng, string.digits, sum(groups) - len(prefix) - 1)
    # Luhn check digit: double every second digit from the right, add the digits of the results
    total = sum(sum(divmod(int(digit) * (2 if index % 2 == 0 else 1), 10)) for index, digit in enumerate(reversed(body)))
    card = body + str(-total % 10)
    starts = [sum(groups[:index]) for index in range(len(groups))]
    return rng.choice(["", " ", " ", "-"]).join(card[start:start + size] for start, size in zip(starts, groups, strict=True))


def _financial(fake: Faker, rng: random.Random, country: str) -> Item:
    roll = rng.random()
    if roll < 0.5:
        return Item("FINANCIAL", *_bank_account(fake, rng, country))
    if roll < 0.85:
        return Item("FINANCIAL", "payment card number", _card(rng))
    return Item("FINANCIAL", "bank account number", _token(rng, string.digits, rng.randint(8, 12)))


def _pin(rng: random.Random) -> str:
    pin = _token(rng, string.digits, rng.choice([4, 5, 6]))
    while len(pin) == 4 and 1900 <= int(pin) <= 2099:  # would also match a year in the text
        pin = _token(rng, string.digits, 4)
    return pin


def _secret(fake: Faker, rng: random.Random, lang: str) -> Item:
    jwt = f"eyJ{_token(rng, ALNUM, 33)}.eyJ{_token(rng, ALNUM, rng.randint(60, 140))}.{_opaque(rng, 43)}"
    human = f"{rng.choice(PASSWORD_WORDS[lang])}{rng.choice([str(rng.randint(1970, 2026)), str(rng.randint(1, 99)), '123'])}{rng.choice(['!', '!', '?', '#', '*', '$', '+', ''])}"
    return rng.choice([
        Item("SECRET", "password", fake.password(length=rng.randint(9, 18))),
        Item("SECRET", "password chosen by a person", human),
        Item("SECRET", "API key", "sk-" + _token(rng, ALNUM, 40)),
        Item("SECRET", "access token", "ghp_" + _token(rng, ALNUM, 36)),
        Item("SECRET", "bot token", f"xoxb-{_token(rng, string.digits, 12)}-{_token(rng, string.digits, 13)}-{_token(rng, ALNUM, 24)}"),
        Item("SECRET", "cloud access key", "AKIA" + _token(rng, string.ascii_uppercase + string.digits, 16)),
        Item("SECRET", "secret token (hex)", _token(rng, HEX, rng.choice([32, 40, 64]))),
        Item("SECRET", "JSON web token (JWT)", jwt),
        Item("SECRET", "access token, written after the word Bearer in an Authorization header", _opaque(rng, rng.randint(28, 48))),
        Item("SECRET", "database password in a connection string", _token(rng, ALNUM + "!#%+", rng.randint(12, 20))),
        Item("SECRET", "database password, written inside a connection URL such as postgres://app:<password>@db/prod", _opaque(rng, rng.randint(12, 20))),
        Item("SECRET", "PIN, introduce it clearly as a PIN or code", _pin(rng)),
    ])


def _email(fake: Faker, rng: random.Random, pools: dict, person: Item | None, from_name: bool) -> Item:
    domain = rng.choice(pools["email_domain"]) if rng.random() < 0.7 else fake.domain_name()
    if person and from_name:
        given, surname = _ascii(person.parts[0]), _ascii(person.parts[1])
        local = rng.choice(["{g}.{s}", "{g}{s}", "{i}{s}", "{g}_{s}", "{s}.{g}", "{g}{n}", "{i}.{s}{n}"]).format(g=given, s=surname, i=given[:1], n=rng.randint(1, 99))
    else:
        local = fake.user_name()
    return Item("EMAIL", "e-mail address", f"{local}@{domain}")


def _username(fake: Faker, rng: random.Random, person: Item | None) -> Item:
    if person and person.parts and rng.random() < 0.5:
        given, surname = _ascii(person.parts[0]), _ascii(person.parts[1])
        name = rng.choice(["{g}{s}", "{i}{s}", "{g}.{s}", "{g}_{n}", "{s}{n}", "{i}{s}{n}"]).format(g=given, s=surname, i=given[:1], n=rng.randint(1, 999))
    else:
        name = fake.user_name()
    roll = rng.random()
    if roll < 0.15:  # a handle that is not a name
        name = f"{rng.choice(HANDLE_WORDS)}{rng.choice(['', '_', '.'])}{rng.randint(1, 9999)}"
    elif roll < 0.23:
        name = rng.choice("uaxm") + _token(rng, string.digits, rng.choice([5, 6, 7]))
    elif roll < 0.30:
        name = f"{name}{rng.choice(['-adm', '_adm', '.admin', '-ext'])}"
    elif roll < 0.35:
        return Item("USERNAME", "Windows login with its domain", f"{rng.choice(WINDOWS_DOMAINS)}\\{name}")
    return Item("USERNAME", "user name / login / handle", rng.choice(["", "", "", "@"]) + name)


def _short_ipv6(rng: random.Random) -> str:
    def groups(count: int) -> str:
        return ":".join(f"{rng.getrandbits(16):x}" for _ in range(count))

    return f"{rng.choice(['2001:db8', 'fe80', '2a02:' + groups(1), '2606:' + groups(2)])}::{groups(rng.randint(1, 3))}"


def _ip_address(fake: Faker, rng: random.Random) -> Item:
    mac = fake.mac_address()
    return rng.choice([
        Item("IP_ADDRESS", "IPv4 address", fake.ipv4()),
        Item("IP_ADDRESS", "IPv4 address", fake.ipv4_private()),
        Item("IP_ADDRESS", "IPv4 address, write a port after it (for example :8443)", fake.ipv4()),
        Item("IP_ADDRESS", "IPv6 address", fake.ipv6()),
        Item("IP_ADDRESS", "IPv6 address", _short_ipv6(rng)),
        Item("IP_ADDRESS", "MAC address", rng.choice([mac, mac.upper(), mac.replace(":", "-"), mac.upper().replace(":", "-")])),
    ])


def _item(kind: str, fake: Faker, rng: random.Random, pools: dict, lang: str, country: str, person: Item | None) -> Item:
    if kind == "EMAIL":
        return _email(fake, rng, pools, person, from_name=bool(person and person.parts) and rng.random() < 0.65)
    if kind == "PHONE":
        return Item("PHONE", "phone number", _phone(fake, rng, country))
    if kind == "ADDRESS":
        return Item("ADDRESS", "postal address", _address(rng, pools, country))
    if kind == "ID_NUMBER":
        return _id_number(fake, rng, country, rng.random())
    if kind == "FINANCIAL":
        return _financial(fake, rng, country)
    if kind == "DATE_OF_BIRTH":
        return Item("DATE_OF_BIRTH", "date of birth", _date(rng, lang, country, _birth_years(rng)))
    if kind == "USERNAME":
        return _username(fake, rng, person)
    if kind == "IP_ADDRESS":
        return _ip_address(fake, rng)
    if kind == "SECRET":
        return _secret(fake, rng, lang)
    raise ValueError(f"unknown kind {kind}")


def _ean13(rng: random.Random) -> str:
    digits = [rng.randint(0, 9) for _ in range(12)]
    check = -sum(digit * (3 if index % 2 else 1) for index, digit in enumerate(digits)) % 10
    return "".join(map(str, digits)) + str(check)


# Strings shaped like PII that are not PII: (kind shown to the writer, maker). They get the OPTIONAL label OTHER.
LOOKALIKES: list[tuple[str, Callable[[random.Random], str]]] = [
    ("order, invoice or article number", lambda rng: _token(rng, "123456789", 1) + _token(rng, string.digits, rng.randint(5, 11))),
    ("EAN-13 barcode of a product", _ean13),
    ("Unix timestamp", lambda rng: str(rng.randint(1_550_000_000, 1_790_000_000))),
    ("git commit hash", lambda rng: _token(rng, HEX, rng.choice([7, 40]))),
    ("file checksum", lambda rng: _token(rng, HEX, rng.choice([32, 64]))),
    ("request id (UUID)", lambda rng: str(uuid.UUID(int=rng.getrandbits(128), version=4))),
    ("build number", lambda rng: f"{rng.randint(1, 12)}.{rng.randint(0, 9)}.{rng.randint(1000, 29999)}.{rng.randint(1, 5000)}"),
    ("software version", lambda rng: f"{rng.randint(0, 12)}.{rng.randint(0, 30)}.{rng.randint(0, 40)}"),
    ("name of a service account (a system account, not a person)", lambda rng: rng.choice(SERVICE_ACCOUNTS)),
    ("row id in a table", lambda rng: str(rng.randint(100, 99999))),
]


def _reference(rng: random.Random, orders: bool) -> tuple[str, str]:
    kind = rng.choice(["order", "product", "version", "tracking", "tracking"] if orders else ["order", "product", "version"])
    if kind == "order":
        prefix = "" if rng.random() < 0.4 else rng.choice(["ORD", "TCK", "REF", "INV", "CMD", "RE", "FAC", "PED"]) + rng.choice(["-", "", "/"])
        return "order, ticket or invoice reference", prefix + _token(rng, string.digits, rng.randint(5, 9))
    if kind == "product":
        return "product or part code", _token(rng, string.ascii_uppercase, rng.randint(2, 4)) + "-" + _token(rng, string.digits, rng.randint(3, 5))
    if kind == "version":
        return "software version", f"v{rng.randint(0, 12)}.{rng.randint(0, 30)}.{rng.randint(0, 40)}"
    return "parcel tracking number", _token(rng, string.ascii_uppercase, 2) + _token(rng, string.digits, 9) + _token(rng, string.ascii_uppercase, 2)


def _context(fake: Faker, rng: random.Random, pools: dict, lang: str, country: str, genre: Genre, birth_date: bool, taken: set[str]) -> list[Item]:
    """Background values that are not PII. A sheet with a birth date always gets another date as well."""
    makers = {
        "ORG": lambda: Item("ORG", "company or institution name", rng.choice(pools["company"])),
        "LOCATION": lambda: Item("LOCATION", "city (as a place, not an address)", rng.choice(pools["place"])["city"]),
        "DATE": lambda: _other_date(rng, lang, country, birth_years=birth_date and rng.random() < 0.5),
        "OTHER": lambda: Item("OTHER", *_reference(rng, genre.orders)),
        "URL": lambda: Item("URL", "web address", f"https://{rng.choice(['www.', '', 'app.', 'support.'])}{fake.domain_name()}/{fake.uri_path()}"),
    }
    chosen = rng.sample(list(makers), k=rng.randint(1, 4))
    if birth_date and "DATE" not in chosen:
        chosen.append("DATE")
    technical = genre.setting == "tech" or genre.family == "structured"
    lookalikes = rng.sample(LOOKALIKES, k=rng.randint(1, 3)) if technical or rng.random() < 0.6 else []
    context = [_fresh(makers[name], taken) for name in chosen]
    return context + [_fresh(lambda kind=kind, make=make: Item("OTHER", kind, make(rng)), taken) for kind, make in lookalikes]


def _record_set(fake: Faker, rng: random.Random, pools: dict, lang: str, country: str, genre: Genre, lower_share: float, taken: set[str]) -> list[Item]:
    """Rows of different values: people with an e-mail address and one more column, or the addresses and logins of a log."""
    if genre.log:
        addresses = [_fresh(lambda: Item("IP_ADDRESS", "IPv4 address", rng.choice([fake.ipv4, fake.ipv4_private])()), taken) for _ in range(rng.randint(4, 12))]
        return addresses + [_fresh(lambda: _username(fake, rng, None), taken) for _ in range(rng.randint(2, 5))]
    column = rng.choice(genre.records) if genre.records and rng.random() < 0.7 else None
    id_type = rng.random()
    items = []
    for number in range(1, rng.randint(3, 12) + 1):
        person = _fresh(lambda: _person(rng, pools, lang, "full", rng.random() < lower_share), taken)
        row = [person, _fresh(lambda person=person: _email(fake, rng, pools, person, from_name=True), taken)]
        if column == "ID_NUMBER":
            row.append(_fresh(lambda: _id_number(fake, rng, country, id_type), taken))
        elif column:
            row.append(_fresh(lambda person=person: _item(column, fake, rng, pools, lang, country, person), taken))
        person.kind = "person"
        for item in row:
            item.kind = f"record {number}: {item.kind}"
        items += row
    return items


def _record_words(rng: random.Random, genre: Genre, items: list[Item], words: int) -> int:
    """The length of a record-set document. A table has one line for each record and a few more, because the
    writer must not invent more people; a log or a prose text has at least room for every value."""
    if genre.family != "structured":
        return max(words, 6 * len(items))
    rows = max(Counter(item.label for item in items).values())
    if genre.log:
        return max(words, WORDS_PER_LINE * (rows + 2))
    return WORDS_PER_LINE * (rows + rng.randint(2, 6))


def _items(fake: Faker, rng: random.Random, pools: dict, lang: str, country: str, genre: Genre, lower_share: float, taken: set[str]) -> list[Item]:
    """The PII of an ordinary sheet: some people and some other kinds, or exactly one value."""
    if rng.random() < SINGLE_ITEM:
        people_count, wanted = rng.choice([(1, 0), (0, 1)])
    else:
        people_count = rng.choices([0, 1, 2, 3, 4], [10, 55, 22, 9, 4])[0]
        wanted = rng.randint(0 if people_count else 1, 5)
    casual = genre.casual or genre.family == "short"
    people = [_fresh(lambda: _person(rng, pools, lang, _mention_style(rng, casual), rng.random() < lower_share), taken) for _ in range(people_count)]
    kinds: list[str] = []
    while len(kinds) < wanted:
        kind = rng.choices(KINDS, KIND_WEIGHTS[genre.setting])[0]
        if kind not in kinds:
            kinds.append(kind)
    first = people[0] if people else None
    items = people + [_fresh(lambda kind=kind: _item(kind, fake, rng, pools, lang, country, first), taken) for kind in kinds]
    rng.shuffle(items)
    return items[:MAX_ITEMS[genre.family]]


def _ordinary_words(rng: random.Random, pools: dict, items: list[Item]) -> list[str]:
    """Words spelled like names, half of them with a capital letter. A word that is a name on this sheet is left out."""
    if rng.random() >= 0.5:
        return []
    names = {form.casefold() for item in items if item.label == "PERSON" for form in (item.value, *item.parts)}
    words = [word for word in rng.sample(pools["word_name"], k=rng.randint(1, 3)) if word.casefold() not in names]
    return [word[:1].upper() + word[1:] if rng.random() < 0.5 else word for word in words]


def build_sheets(name: str, per_lang: int, seed: int, writers: list[str], writer_weights: list[float]) -> list[Sheet]:
    rng = random.Random(seed)
    all_pools = load_pools()
    fakers = {locale: Faker(locale) for _, locale, _, _ in COUNTRIES.values()}  # one per locale, seeded again for each sheet: making one is slow
    sheets = []
    for lang in sorted({language for language, _, _, _ in COUNTRIES.values()}):
        countries = [key for key, value in COUNTRIES.items() if value[0] == lang]
        weights = [COUNTRIES[key][3] for key in countries]
        # In a text without capitals a name that is also a word cannot be told from the word, so such sheets take no such name.
        name_words = {word.casefold() for key in countries for word in all_pools[key]["word_name"]} | {month.casefold() for month in MONTHS[lang]}
        for index in range(per_lang):
            country = rng.choices(countries, weights)[0]
            pools, locale = all_pools[country], COUNTRIES[country][1]
            fake = fakers[locale]
            fake.seed_instance(rng.getrandbits(32))
            genre = rng.choice(GENRES)
            noise = rng.choices([n for n, _ in NOISE], [w for _, w in NOISE])[0]
            words = rng.choices(*WORDS[genre.family])[0]
            taken = set(name_words) if noise == NO_CAPITALS else set()
            items: list[Item] = []
            record_set = False
            if rng.random() >= (CLEAN_PII_FREE if genre.clean else PII_FREE[genre.family]):
                record_set = (genre.log or genre.records is not None) and rng.random() < RECORD_SET
                build = _record_set if record_set else _items
                items = build(fake, rng, pools, lang, country, genre, LOWER_NAME_NO_CAPITALS if noise == NO_CAPITALS else LOWER_NAME, taken)
                if record_set:
                    words = _record_words(rng, genre, items, words)
            birth_date = any(item.label == "DATE_OF_BIRTH" for item in items)
            context = _context(fake, rng, pools, lang, country, genre, birth_date, taken)
            moment = _date(rng, lang, country, EVENT_YEARS)
            while moment.casefold() in taken:  # the document date is not labelled, so it must not equal a sheet value
                moment = _date(rng, lang, country, EVENT_YEARS)
            sheets.append(Sheet(
                id=f"{name}-{lang}-{index:06d}", lang=lang, locale=f"{COUNTRIES[country][2]}", genre=genre.name,
                register=rng.choice(REGISTERS), noise=noise, words=words, items=items, context=context,
                ordinary_words=_ordinary_words(rng, pools, items), writer=rng.choices(writers, writer_weights)[0],
                topic=f"{rng.choice(SECTORS)}; {rng.choice(SITUATIONS)}", moment=f"{moment}, {rng.randint(6, 21):02d}:{rng.randint(0, 59):02d}",
                record_set=record_set,
            ))
    return sheets
