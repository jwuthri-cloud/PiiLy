"""Build the value sheet of each synthetic document.

Code, not the language model, picks every PII value, so values vary, follow each
country's format, and their labels are known exactly.
"""

from __future__ import annotations

import random
import unicodedata
from dataclasses import asdict, dataclass, field

from faker import Faker

LOCALES = {"en": ["en_US", "en_GB"], "fr": ["fr_FR"], "es": ["es_ES"], "de": ["de_DE"], "it": ["it_IT"], "pt": ["pt_PT", "pt_BR"]}

# genre -> PII kinds that are especially natural there (sampled three times as often)
GENRES = {
    "e-mail between colleagues or to a customer": ["EMAIL", "PHONE"],
    "customer-support chat transcript with several turns": ["EMAIL", "PHONE", "ID_NUMBER"],
    "CRM or customer record as 'field: value' lines with a free-text note": ["EMAIL", "PHONE", "ADDRESS", "DATE_OF_BIRTH"],
    "HR letter or employment document": ["ADDRESS", "DATE_OF_BIRTH", "ID_NUMBER"],
    "invoice, order confirmation or delivery note": ["ADDRESS", "FINANCIAL"],
    "bank or insurance correspondence": ["FINANCIAL", "ID_NUMBER", "ADDRESS"],
    "medical appointment note or referral letter": ["DATE_OF_BIRTH", "ID_NUMBER", "PHONE"],
    "application log lines or an error report from an engineer": ["USERNAME", "IP_ADDRESS", "EMAIL", "SECRET"],
    "JSON or YAML payload with a short human comment around it": ["USERNAME", "IP_ADDRESS", "EMAIL", "SECRET"],
    "CSV or table export with a header row and a few rows": ["EMAIL", "PHONE", "ADDRESS"],
    "informal team chat message with abbreviations": ["USERNAME", "PHONE", "SECRET"],
    "voicemail or call transcript written as spoken": ["PHONE", "ADDRESS"],
    "contract clause or legal notice": ["ADDRESS", "ID_NUMBER", "DATE_OF_BIRTH"],
    "social media post or forum question": ["USERNAME", "EMAIL"],
}
REGISTERS = ["formal", "neutral", "casual"]
NOISE = [("clean spelling", 0.65), ("a few typos or missing accents in ordinary words, never inside a given value", 0.35)]
OTHER_KINDS = ["EMAIL", "PHONE", "ADDRESS", "ID_NUMBER", "FINANCIAL", "DATE_OF_BIRTH", "USERNAME", "IP_ADDRESS", "SECRET"]
PII_FREE_SHARE = 0.15


@dataclass
class Item:
    label: str  # piily.policy label
    kind: str  # shown to the writer, e.g. "IBAN"
    value: str
    parts: list[str] = field(default_factory=list)  # PERSON only: given name, surname


@dataclass
class Sheet:
    id: str
    lang: str
    locale: str
    genre: str
    register: str
    noise: str
    words: int
    items: list[Item]  # must be masked
    context: list[Item]  # known values that are not PII under the policy (OPTIONAL labels)
    ordinary_words: list[str] = field(default_factory=list)  # words spelled like names, to use in their everyday meaning
    writer: str | None = None  # model that writes this document
    topic: str | None = None  # training sheets: sector and situation the document is about
    moment: str | None = None  # training sheets: date and clock time at which the document is written
    record_set: bool = False  # training sheets: the items are the rows of a table, list or log

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, row: dict) -> "Sheet":
        row = dict(row)
        row["items"] = [Item(**item) for item in row["items"]]
        row["context"] = [Item(**item) for item in row["context"]]
        return cls(**row)


def _ascii(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(ch for ch in folded.lower() if ch.isalnum())


def _national_id(fake: Faker, locale: str) -> tuple[str, str]:
    if locale == "en_US":
        return "social security number", fake.ssn()
    if locale == "en_GB":
        return "National Insurance number", fake.ssn()
    if locale == "fr_FR":
        return "numéro de sécurité sociale", fake.ssn()
    if locale == "es_ES":
        return "DNI/NIF", fake.nif()
    if locale == "it_IT":
        return "codice fiscale", fake.ssn()
    if locale == "pt_BR":
        return "CPF", fake.cpf()
    if locale in ("de_DE", "pt_PT"):
        return "passport number", fake.passport_number()
    raise ValueError(f"no national identifier defined for locale {locale}")


def _date(fake: Faker, rng: random.Random, locale: str, start_age: int, end_age: int) -> str:
    day = fake.date_of_birth(minimum_age=start_age, maximum_age=end_age)
    formats = ["%Y-%m-%d", "%m/%d/%Y"] if locale == "en_US" else ["%d.%m.%Y", "%Y-%m-%d"] if locale == "de_DE" else ["%d/%m/%Y", "%Y-%m-%d"]
    return day.strftime(rng.choice(formats))


def _item(kind: str, fake: Faker, rng: random.Random, locale: str, person: Item | None) -> Item:
    if kind == "PERSON":
        given, surname = fake.first_name(), fake.last_name()
        return Item("PERSON", "person's full name", f"{given} {surname}", [given, surname])
    if kind == "EMAIL":
        if person and rng.random() < 0.6:
            local = rng.choice(["{g}.{s}", "{g}{s}", "{i}{s}", "{g}_{s}"]).format(g=_ascii(person.parts[0]), s=_ascii(person.parts[1]), i=_ascii(person.parts[0])[:1])
            return Item("EMAIL", "e-mail address", f"{local}@{fake.free_email_domain()}")
        return Item("EMAIL", "e-mail address", fake.email())
    if kind == "PHONE":
        return Item("PHONE", "phone number", fake.phone_number())
    if kind == "ADDRESS":
        return Item("ADDRESS", "postal address", ", ".join(part.strip() for part in fake.address().split("\n")))
    if kind == "ID_NUMBER":
        if rng.random() < 0.7:
            name, value = _national_id(fake, locale)
            return Item("ID_NUMBER", name, value)
        return Item("ID_NUMBER", "vehicle licence plate", fake.license_plate())
    if kind == "FINANCIAL":
        if rng.random() < 0.6:
            return Item("FINANCIAL", "IBAN", fake.iban())
        return Item("FINANCIAL", "payment card number", fake.credit_card_number())
    if kind == "DATE_OF_BIRTH":
        return Item("DATE_OF_BIRTH", "date of birth", _date(fake, rng, locale, 18, 85))
    if kind == "USERNAME":
        return Item("USERNAME", "user name / login", fake.user_name())
    if kind == "IP_ADDRESS":
        return rng.choice([Item("IP_ADDRESS", "IPv4 address", fake.ipv4_public()), Item("IP_ADDRESS", "IPv6 address", fake.ipv6()), Item("IP_ADDRESS", "MAC address", fake.mac_address())])
    if kind == "SECRET":
        return rng.choice([Item("SECRET", "password", fake.password(length=rng.randint(10, 16))), Item("SECRET", "API key", "sk_live_" + fake.sha1()[:28])])
    raise ValueError(f"unknown kind {kind}")


def _context(fake: Faker, rng: random.Random, locale: str) -> list[Item]:
    pool = [
        Item("ORG", "company name", fake.company()),
        Item("LOCATION", "city", fake.city()),
        Item("DATE", "date of the event (not a birth date)", _date(fake, rng, locale, 0, 2)),
        Item("OTHER", "order or ticket reference", rng.choice(["ORD", "TCK", "REF", "INV"]) + "-" + str(rng.randint(10000, 999999))),
        Item("URL", "web address", f"https://www.{fake.domain_name()}/{fake.uri_path()}"),
    ]
    return rng.sample(pool, k=rng.randint(2, 4))


def build_sheets(name: str, per_lang: int, seed: int) -> list[Sheet]:
    rng = random.Random(seed)
    sheets = []
    for lang, locales in LOCALES.items():
        for index in range(per_lang):
            locale = locales[index % len(locales)]
            fake = Faker(locale)
            fake.seed_instance(rng.getrandbits(32))
            genre = rng.choice(list(GENRES))
            items: list[Item] = []
            if rng.random() >= PII_FREE_SHARE:
                person = _item("PERSON", fake, rng, locale, None) if rng.random() < 0.85 else None
                if person:
                    items.append(person)
                    if rng.random() < 0.3:
                        items.append(_item("PERSON", fake, rng, locale, None))
                weights = [3 if kind in GENRES[genre] else 1 for kind in OTHER_KINDS]
                wanted = rng.randint(1, 4) if person else rng.randint(2, 4)
                kinds: list[str] = []
                while len(kinds) < wanted:
                    kind = rng.choices(OTHER_KINDS, weights)[0]
                    if kind not in kinds:
                        kinds.append(kind)
                items += [_item(kind, fake, rng, locale, person) for kind in kinds]
            sheets.append(Sheet(
                id=f"{name}-{lang}-{index:05d}", lang=lang, locale=locale, genre=genre,
                register=rng.choice(REGISTERS), noise=rng.choices([n for n, _ in NOISE], [w for _, w in NOISE])[0],
                words=rng.choice([60, 100, 150, 220, 300]), items=items, context=_context(fake, rng, locale),
            ))
    return sheets
