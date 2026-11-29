"""Value makers for registrations and money: company numbers, vehicles, bank accounts and bank codes, payment cards,
crypto wallets, case numbers, supply points, customer, staff and student numbers, biometric file numbers, references, travel
bookings and tickets, and masked identifiers.

FORMS is the table of this module: entity type id -> description of a taxonomy format -> Form (how to build a value
of that format and what a document calls it). FORMS holds exactly the verified formats of the taxonomy.

Which formats a document can use (formats_of; makers.serves() is true where there is one):
- taxonomy.formats_for(id, country, language): the formats that name the country or the language of the document
  and the formats that name none.
- Form.countries narrows a format that names no country in its description but belongs to some countries (a
  green card number, the Quebec NEQ, a creditor identifier whose national number is known).
- The document has the language of its country (taxonomy.LANGUAGE_COUNTRIES): the field labels exist for no other pair.

How a value is made (_make):
- Format: one usable format is drawn by its weight. Form.fits leaves out a format that does not agree with
  another value of the sheet (a 4-digit card code for a card that is not an American Express card) or with the
  kind of its document (the booking of a train on a hotel confirmation).
- Value: the identifier alone. A cue word of a taxonomy example ("customer no. K-4829175") stays outside. A builder
  reads Context.values where its value is cut or derived from another value of the sheet (AFTER): the last digits of
  the card, a masked IBAN, the bank code of the account. Without that value on the sheet it makes a new one.
- Cue. On a field or cell layout: a field label, from Form.labels where the format is a number with a name of its
  own (SIREN, SIRET and TVA; MPAN and MPRN), else a label of the entity type (common.field_labels). In a
  sentence: a cue phrase of PHRASES where the form has one, else a label that is not the name of a key. An entity
  type with evidence "shape" has no cue in half of the sentences.
- Text: the value alone. A placed or short value (see makers/__init__.py) stands in a carrier: "label: value" on a
  field or cell layout, "cue value" in a sentence. On the layouts of SYNTAX_LAYOUTS a form with Form.syntax writes
  the syntax around the value ("user_id=84213377", "<@U024BE7LH>", "arn:aws:iam::482917560384:root") and the cue is
  the start of that syntax. A placed type whose form has a syntax stands in that syntax on every layout that is no field
  or cell layout: the UUID of a person and a short encoded template have a label only in the field or the path that
  names them ('"user_id": "3f2a9c1e-..."', "/users/3f2a9c1e-...", 'iris_template="kR3m..."'), never alone in a sentence.
- Form.pieces splits a value in labelled pieces (a US routing number and its account number). Where the pieces have several entity
  types the builder gives them itself (Split): the card number and the expiry of the form of payment of a reservation.
- Form.insert marks a value that a writer cannot copy: track data, a 64-character hash, an extended public key and
  the special characters of a cheque code line.
- Made.style names the way the value is written (_style_of): the shape of a value without letters ("99-99-99"), else the
  case of its letters and the signs between them. A format whose values hold the words of a name (track 1 of a card)
  names its style itself (Form.style). In a column of a record set (Context.column) the format and the
  cue are those of the first row, and the value is built again until it has the style of the first row. Unfit when
  the format does not fit the sheet of the person or no value has that style.
- Field labels are those that the sheet can show (common.labels_for): no word of another domain, written in the label style of the
  sheet (Context.label_style, makers.labels_in_style) and, as keys, in the one key language of the sheet (D18: the maker gives
  labels_for the English labels of the field, and it raises Unfit when the lists hold no key of that language).
- Files of a fixed syntax (the lead's decision D23; SYNTAX_FILES, SYNTAX_TAGS, syntax_tags). In an MT103, an ISO 20022 file, an EDIFACT
  message, an electronic invoice, an HL7 message, a reservation dump, a calendar file, a directory export or a vCard the cue of a value
  is the tag, the field code or the segment code under which the syntax writes it (":20:", "EndToEndId", "RFF+ON", "PID-19"), never a
  form label. A tag is written as it is. A type that the syntax holds in some of its formats only is made in those formats (the
  reference of field :20:, never a card authorisation code). The three registry modules read the one table of this module.
  Bank messages (decision D40, B1 to B4): the writer writes an MT103, an MT940 statement and a BAI2 file from the tags of the sheet.
  An account string is BANK_ACCOUNT under every tag, also for a company (:25:, the account line of :50K: and :59:, an IBAN in :86:,
  record 03). No value of the sheet stands under the tag of a statement number (:28C:), of a statement line (:61:), of a balance or of
  a header or trailer record of a BAI2 file (01, 02, 49, 98, 99): the sheet builder gives their numbers as plain numbers, and the dates
  of these files (also the value date of field :32A: of an MT103) are written by the writer as YYMMDD and labelled by a code rule of
  the annotator pass.
  A file of a fixed syntax holds an account as its syntax writes it, not as a letter prints it: an IBAN is unbroken and in capitals
  in every such file, and a bank message (BANK_MESSAGES) holds no account in a form with words or with "/" ("Ag. 8260 C/C 01345-7",
  "021000021 / 4829175603", a sort code beside the account): "/" starts the account line of an MT103 and ends a record of a BAI2 file.
  An Australian account stands there as BSB and account number in one string. The Canadian account keeps its print form (transit,
  institution and account with hyphens or spaces): no source was read for its form in a message.
  The label style of the sheet decides if a tag can be the cue: makers.make() takes a cue only in the label style of the sheet, and
  a tag in snake or camel case is no tag. So a sheet whose style is "words" gets the tag, and a sheet whose style writes keys gets a
  key of the label list as before: the sheet builder gives a file of a fixed syntax the style "words" (wide_sheets.SYNTAX_FILES).
  What the block renderer must do with a tag (wide_render.py, not done on 2026-11-25: it wrote <endtoendid>, <mndtid> and
  <CacPayeefinancialaccountCbcId>): write the cue of a sheet of SYNTAX_FILES as it is, in no key case; "A/B" as the element B
  inside the element A; an MT103 field as a line ":20:value"; an EDIFACT tag as a segment "RFF+ON:value'"; "PID-3 MR" as the
  field 3 of the PID segment with the identifier type MR; a reservation tag as the start of its line ("SSR DOCS ...").
- Agreement with the document (Form.domains): a format that names a product, a platform or a kind of file (a Steam id, a
  frequent-flyer number, an ITSM ticket, a notarial deed) is used only in the documents of the domains that hold it,
  and Form.documents names the document types where they are fewer (the control number of a cash transfer).
  OPEN_DOMAINS are the domains whose documents quote data of any origin: every format fits them. Unfit when no format fits.
- Age (MIN_AGES, Form.min_age): a person below the youngest age of a value does not hold it (a vehicle, a payment card, an
  employee number, a cheque book, an account on a platform). Unfit when no format fits the age of the person.
- A number of an organisation or of a bank stands beside what it is the number of (HELD_WITH). On a sheet a company number or an LEI
  is made only when the sheet holds the name of an organisation, or when the person is the business (a sole trader, a farmer:
  OWN_BUSINESS_ROLE); a sort code or a routing number only beside the account of the person; a BIC only beside an account or the name
  of a bank. A BIC stands in a salary file of a SEPA transfer only (no BIC in a NACHA or a BACS file). The makers register the name
  of the company and the account with after=, so that the sheet builder puts them on the sheet first. Unfit else: a ledger line with a BIC and no
  account, an LEI for each private payer of a payment file and a VAT number without a firm were read in round 3.
- One coherent profile (D21): a staff number or a badge number is not made for a person whose sheet says that the person has no
  work (WORK_NUMBERS, common.has_work).
- The citation of a court decision (case_citation; decision D40, J1 to J6) is one string with several labelled pieces (Split): the date
  (DATE), the name of each party (PERSON_NAME for a person: the surname alone or initials; ORGANIZATION for a company without its legal
  form, an association or a public body; half each) and the case number (CASE_NUMBER). The ECLI code, the number of the paragraph, the
  name of the court and the words "and Others" have no piece. A text of each language cites the courts of the European Union in the
  form of that language (EU_CITATIONS); a German, French, Spanish or Portuguese text also cites its own supreme court. The day of a
  cited decision lies between 1960 and the day of the document, the year of the ECLI code is the year of that day, and a case was filed
  one to three years before its decision. A document with a date before ECLI_SINCE holds no citation: no court printed the code then.
  The own case number of a document has a form of the EU courts only on an opinion or a judgment of a higher court and on the rows
  cut from one (EU_COURT_DOCUMENTS); held_by tells the sheet builder where a type has no format for a document type.
- The number of a civil record (civil_registry_record_number) is the number of the record of its document (RECORD_KINDS): a birth
  record, but the record of a marriage on a marriage certificate and of a death on a death certificate and on a certificate of
  inheritance. No cue names another kind of record (Form.keeps), and the German number starts with the letter of its register
  (G, E, S) and ends with the year of the event.
- The references that stand in the head of a file, outside its records (HEAD_REFERENCES; lead decision B12): the id of the message
  and of the batch of an ISO 20022 file are REFERENCE_NUMBER like field :20: and EndToEndId. The sheet builder puts them on the sheet
  (head_references), each under its tag.
- The line of blocks 1 and 2 of a SWIFT message (SWIFT_HEADERS; batch 5, item M1): the MT103 and the MT940 start with it. The sheet
  builder puts it on the sheet whole (swift_header); the bank codes of the sender and of the receiver are its two labelled pieces.

Values are random and fictional; check digits are computed here from the public rules. Bank, maker, court and county
codes come from short lists of real public codes, because they are part of the format.
"""

from __future__ import annotations

import base64
import datetime
import functools
import random
import re
import string
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from .. import taxonomy
from . import Context, Made, Part, Person, Unfit, contact, labels_in_style, maker
from .common import (
    FILL_CLASSES, WORKING_AGE, age_in_years, ascii_lower, base58, base58check, cuil_digit, cut, english_labels, field_labels, fill, has_work,
    in_groups, iso7064_mod11_10_digit, labels_for, luhn_digit, nif_digit, nit_digit, ppsn_letter, random_digits, rfc_digit, sheet_organisation, token, uuid4, weighted,
)

Builder = Callable[[random.Random, Context], str]
Labels = dict[str, tuple[str, ...]]  # language -> the field labels of a format

DIGITS = string.digits
UPPER = string.ascii_uppercase
LOWER = string.ascii_lowercase
HEX = "0123456789abcdef"
ALNUM = DIGITS + UPPER
LETTERS_NO_I_O = "ABCDEFGHJKLMNPQRSTUVWXYZ"
CLEAR_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ"  # no I, L, O
CLEAR = CLEAR_LETTERS + "23456789"  # letters and digits that are not mistaken for each other
LANGUAGES = tuple(taxonomy.LANGUAGE_COUNTRIES)
ISO_CODES = {"CH_FR": "CH", "CH_DE": "CH", "QC": "CA"}  # country key -> ISO 3166 code, where they differ
IBAN_KEYS = ("GB", "IE", "FR", "BE", "CH_FR", "CH_DE", "ES", "DE", "AT", "IT", "PT", "BR")
GREEN_CARD_KEYS = ("GB", "IE", "FR", "BE", "CH_FR", "CH_DE", "ES", "DE", "AT", "IT", "PT")
RESERVED = frozenset(taxonomy.NEVER_LABELLED_CONSTANTS + taxonomy.NEVER_LABELLED_ADDRESSES)
RESERVED_BARE = frozenset("".join(char for char in value if char.isalnum()) for value in taxonomy.NEVER_LABELLED_CONSTANTS)
SYNTAX_LAYOUTS = frozenset({"code", "log", "diff", "prompt", "chat"})  # layouts that write a value in the syntax of a program or a platform
COLUMN_TRIES = 120  # a further row of a column: how often a value is built again until it is written like the first row
KEY_NAME = re.compile(r"[a-z][A-Za-z0-9_]*")  # a label that is the name of a key or a column: user_id, iban, objectId
# Domains whose documents quote data of any origin (a prompt, an audit, a court file, a household file, a press text, an incident report):
# every format fits them.
OPEN_DOMAINS = frozenset({"assistant", "compliance", "llm_ops", "legal", "family", "media", "security"})
# The youngest age, in completed years, of a person who holds a value. These ages are from memory of the public rules, not checked against a
# source; each one is at or below the usual age, so that the rule only removes a clear break.
ADULT = 18
DRIVING_AGE = 16  # the holder of a vehicle: the age of a licence for a car or a light motorcycle
CARD_AGE = 13  # a payment card in the own name (banks give a junior debit card from about this age)
ONLINE_AGE = 13  # the youngest age at which the large platforms give an account
SCHOOL_AGE = 6
# entity type -> the youngest age of its holder (see the rule "Age" in the module text). A type that is not here has no age rule;
# Form.min_age is the age of one format where it is above the age of its type.
MIN_AGES: dict[str, int] = {
    **{entity_type.id: DRIVING_AGE for entity_type in taxonomy.ENTITY_TYPES if entity_type.label_class == "VEHICLE_ID"},
    **dict.fromkeys(("payment_card_number", "card_track_data", "card_security_code", "card_expiry_date", "card_last_digits"), CARD_AGE),
    **{entity_type.id: ONLINE_AGE for entity_type in taxonomy.ENTITY_TYPES if entity_type.label_class == "CRYPTO_WALLET"},
    # products and contracts that need full age
    **dict.fromkeys(("investment_or_pension_account", "cheque_code_line", "sepa_mandate_reference", "utility_or_telecom_account_number",
                     "prisoner_or_booking_number", "loan_or_credit_account_number"), ADULT),
    **dict.fromkeys(("employee_number", "staff_badge_number", "benefit_claimant_number"), WORKING_AGE),
    "us_dod_id": 17,  # the youngest age of enlistment (the number of a dependant is not made)
    "student_number": SCHOOL_AGE, "gb_upn_uln": 4, "ca_oen_pen": 4, "au_usi": 14,  # the school gives the pupil number in the first year
}


def _at(*domains: str) -> frozenset[str]:
    """The domains of a format (Form.domains): the named ones and OPEN_DOMAINS."""
    return frozenset(domains) | OPEN_DOMAINS


@dataclass(frozen=True)
class Form:
    """How to make the values of one taxonomy format of an entity type."""

    build: Builder
    weight: float = 1.0  # share among the formats that a document can use
    labels: Labels | None = None  # the field labels of the format, where the labels of the entity type also name other numbers
    phrases: str = ""  # key of PHRASES: the cue phrases that carry the value in a sentence
    syntax: tuple[str, ...] = ()  # the value in the syntax of a program or a platform, with {} for the value
    pieces: tuple[str, tuple[str, ...]] | None = None  # a split value: a pattern with one group per piece, and the entity type of each piece
    fits: Callable[[Context], bool] | None = None  # False when the format does not agree with another value or with the document type of the sheet
    countries: tuple[str, ...] = ()  # the countries of the format, where its taxonomy description names none
    insert: bool = False  # code puts the value into the document after writing (makers.Made.insert)
    domains: frozenset[str] = frozenset()  # the domains whose documents hold the format (taxonomy.DOMAINS); empty: every domain
    documents: frozenset[str] = frozenset()  # the document types that hold the format, where they are fewer than those of its domains; empty: all of them
    min_age: int = 0  # the youngest age, in completed years, of a person who holds a value of the format
    style: str = ""  # the way of writing that every value of the format has (Made.style); empty: read from the value (_style_of)
    keeps: Callable[[Context, str], bool] | None = None  # False for a cue of the format that this document does not show (the label of a marriage record on a birth certificate)


class Split(str):
    """A built value with labelled pieces of several entity types: the string, and (start, end, entity type id) of each piece."""

    pieces: tuple[tuple[int, int, str], ...]

    def __new__(cls, segments: Sequence[tuple[str, str]]) -> Split:
        """segments: the parts of the value in order, each with the entity type of its piece ("" for the text between the pieces)."""
        value = super().__new__(cls, "".join(part for part, _ in segments))
        pieces, end = [], 0
        for part, entity_type_id in segments:
            if entity_type_id:
                pieces.append((end, end + len(part), entity_type_id))
            end += len(part)
        value.pieces = tuple(pieces)
        return value


# ---------- text helpers ----------

def _fill(rng: random.Random, pattern: str, letters: str = UPPER) -> str:
    """The pattern with '#' as a digit, '%' as a digit from 1 to 9 and '@' as one of the letters."""
    return fill(rng, pattern, FILL_CLASSES | {"@": letters})


def _shape(*patterns: str) -> Builder:
    """A builder that fills one of the patterns (see _fill). '{yyyy}' and '{yy}' are a year up to 2 years before the document."""

    def build(rng: random.Random, context: Context) -> str:
        pattern = rng.choice(patterns)
        if "{" in pattern:
            year = context.today.year - rng.randint(0, 2)
            pattern = pattern.format(yyyy=year, yy=f"{year % 100:02d}")
        return _fill(rng, pattern)

    return build


def _parts(separators: Sequence[str], *patterns: str, letters: str = UPPER) -> Builder:
    """A builder that fills each pattern and joins the parts with one of the separators."""

    def build(rng: random.Random, context: Context) -> str:
        return rng.choice(separators).join(_fill(rng, pattern, letters) for pattern in patterns)

    return build


def _iso(context: Context) -> str:
    return ISO_CODES.get(context.country, context.country)


def _plain(text: str) -> str:
    """The letters and digits of the text in lower-case ASCII (é -> e, ß -> ss, ı -> i)."""
    plain = ascii_lower(text)
    if not plain:
        raise ValueError(f"{text!r} has no ASCII form")
    return plain


def _handles(person: Person) -> list[str]:
    """Account names that a person makes from the own name, of 3 characters or more."""
    given, family = _plain(person.given), _plain(person.family)
    return [handle for handle in (given, given + family, given[0] + family, f"{given}{person.birth.year % 100:02d}") if len(handle) >= 3]


def _days_before(rng: random.Random, context: Context, most: int) -> datetime.date:
    return context.today - datetime.timedelta(days=rng.randint(0, most))


def _alone(make: Callable[[random.Random], str]) -> Builder:
    """A builder from a function that needs only the random generator."""
    return lambda rng, context: make(rng)


def _region_code(rng: random.Random, context: Context) -> str:
    """The two-letter code of a region of the country (US state, Swiss canton, Italian province), from the place pool."""
    region = rng.choice(context.pools["place"])["region"]
    if len(region) != 2 or not region.isupper():
        raise ValueError(f"{context.country}: the region {region!r} of the place pool is not a two-letter code")
    return region


# ---------- check digits ----------

def _mod97(text: str) -> int:
    """The number that the text spells (A = 10 .. Z = 35), modulo 97 (ISO 7064 mod 97-10)."""
    return int("".join(str(int(char, 36)) for char in text)) % 97


# ---------- vehicles ----------

GB_AREA_LETTERS = "ABCDEFGHJKLMNOPRSTUVWXY"  # no I, Q, Z
GB_LETTERS = GB_AREA_LETTERS + "Z"
FR_PLATE_LETTERS = "ABCDEFGHJKLMNPQRSTVWXYZ"  # no I, O, U
ES_PLATE_LETTERS = "BCDFGHJKLMNPRSTVWXYZ"  # no vowels, no Ñ, no Q
IT_PLATE_LETTERS = "ABCDEFGHJKLMNPRSTVWXYZ"  # no I, O, Q, U
IE_COUNTIES = ("C", "CE", "CN", "CW", "D", "DL", "G", "KE", "KK", "KY", "L", "LD", "LH", "LM", "LS", "MH", "MN", "MO", "OY", "RN", "SO", "T", "W", "WH", "WX", "WW")
ES_PROVINCES = ("M", "B", "V", "SE", "MA", "BI", "Z", "A", "PM", "GC", "TF", "MU", "O", "C", "VA", "GR", "CA", "NA", "SS", "T")
DE_DISTRICTS = ("B", "M", "HH", "K", "F", "S", "D", "DO", "E", "L", "DD", "H", "N", "HB", "BN", "MS", "KA", "MA", "WI", "A", "AC", "KI", "HL", "MD", "EF", "R",
                "WÜ", "FR", "OS", "SB", "HRO", "MTK", "ERZ")
AT_DISTRICTS = ("WU", "BN", "MD", "GU", "LL", "SL", "IL", "KU", "VB", "WL", "BR", "DO", "FK", "KS", "AM", "TU", "WN", "KO", "ME", "GF", "BL")
VIN_ALPHABET = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789"  # no I, O, Q
VIN_VALUES = dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ", (1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 7, 9, 2, 3, 4, 5, 6, 7, 8, 9), strict=True))
VIN_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)
VIN_YEAR_CODES = "123456789ABCDEFGHJKLMNPRSTVWXY"  # model years 2001 to 2030; the 30 codes repeat
VIN_MAKERS_NORTH_AMERICA = ("1G1", "1FA", "1HG", "1N4", "2HG", "2T1", "3VW", "3FA", "4T1", "5YJ", "5NP")
VIN_MAKERS_EUROPE = ("VF1", "VF3", "VF7", "WVW", "WBA", "WDB", "WAU", "W0L", "ZFA", "ZAR", "VSS", "TMB", "SAL", "SAJ", "YV1")


def _plate_us_with_state(rng: random.Random, context: Context) -> str:
    return f"{_region_code(rng, context)} {_fill(rng, '@@@')} {_fill(rng, '####')}"


def _plate_gb_current(rng: random.Random, context: Context) -> str:
    """Area, age identifier and three letters. The age identifier is the year from March and the year + 50 from September."""
    ages = [year % 100 + offset for year in range(2001, context.today.year + 1) for month, offset in ((3, 0), (9, 50))
            if datetime.date(2001, 9, 1) <= datetime.date(year, month, 1) <= context.today]
    return rng.choice((" ", " ", "")).join((token(rng, GB_AREA_LETTERS, 2) + f"{rng.choice(ages):02d}", token(rng, GB_LETTERS, 3)))


def _plate_gb_older(rng: random.Random, context: Context) -> str:
    return rng.choice((" ", " ", "")).join((rng.choice("ABCDEFGHJKLMNPRSTVWXY") + str(rng.randint(1, 999)), token(rng, GB_LETTERS, 3)))


def _plate_ie(rng: random.Random, period: str) -> str:
    """Period, county and a number of up to five digits, with hyphens or, less often, with spaces."""
    return rng.choice(("-", "-", "-", " ")).join((period, rng.choice(IE_COUNTIES), str(rng.randint(1, 99999))))


def _plate_ie_current(rng: random.Random, context: Context) -> str:
    """Since 2013 the year is followed by 1 (January to June) or 2 (July to December)."""
    periods = [f"{year % 100}{half}" for year in range(2013, context.today.year + 1) for half, month in ((1, 1), (2, 7))
               if datetime.date(year, month, 1) <= context.today]
    return _plate_ie(rng, rng.choice(periods))


def _plate_ie_old(rng: random.Random, context: Context) -> str:
    return _plate_ie(rng, f"{rng.randint(1987, min(2012, context.today.year)) % 100:02d}")


def _plate_fr_old(rng: random.Random, context: Context) -> str:
    department = rng.choice([number for number in range(1, 96) if number != 20])
    parts = (str(rng.randint(1, 9999)), token(rng, FR_PLATE_LETTERS, rng.randint(2, 3)), f"{department:02d}")
    return rng.choice((" ", " ", "")).join(parts)


def _plate_be_current(rng: random.Random, context: Context) -> str:
    return rng.choice(("-", "-", "-", " ", "")).join((rng.choice("12"), _fill(rng, "@@@"), _fill(rng, "###")))


def _plate_ch(low: int, high: int) -> Builder:
    def build(rng: random.Random, context: Context) -> str:
        return f"{_region_code(rng, context)}{rng.choice((' ', ' ', ''))}{rng.randint(low, high)}"

    return build


def _plate_es_old(rng: random.Random, context: Context) -> str:
    parts = (rng.choice(ES_PROVINCES), random_digits(rng, 4), token(rng, ES_PLATE_LETTERS + "AEU", rng.randint(1, 2)))
    return rng.choice((" ", " ", "-", "")).join(parts)


def _plate_de(hyphen: bool, electric: bool) -> Builder:
    """District, one or two letters and a number. Letters and digits together are at most 8 characters."""

    def build(rng: random.Random, context: Context) -> str:
        district, letters = rng.choice(DE_DISTRICTS), token(rng, UPPER, rng.randint(1, 2))
        room = min(4, 8 - len(district) - len(letters) - electric)
        return f"{district}{'-' if hyphen else ' '}{letters} {rng.randint(1, 10 ** room - 1)}{'E' if electric else ''}"

    return build


def _plate_at_vienna(rng: random.Random, context: Context) -> str:
    return f"W{rng.choice('-- ')}{rng.randint(10000, 99999)}{rng.choice(UPPER)}"


def _plate_at_district(rng: random.Random, context: Context) -> str:
    return f"{rng.choice(AT_DISTRICTS)}{rng.choice('-- ')}{_fill(rng, '%##@@')}"


def _vin(makers: Sequence[str], checked: bool) -> Builder:
    """A VIN: maker (3), description (5), check position, model year, plant, serial (6). Position 9 is the check digit in North America."""

    def build(rng: random.Random, context: Context) -> str:
        year = context.today.year + 1 - rng.randint(0, 20)
        head = rng.choice(makers) + token(rng, VIN_ALPHABET, 5)
        tail = VIN_YEAR_CODES[(year - 2001) % 30] + rng.choice(VIN_ALPHABET) + random_digits(rng, 6)
        if not checked:
            return head + rng.choice(VIN_ALPHABET) + tail
        total = sum((int(char) if char.isdigit() else VIN_VALUES[char]) * weight for char, weight in zip(head + "0" + tail, VIN_WEIGHTS, strict=True))
        return head + "0123456789X"[total % 11] + tail

    return build


def _renavam(rng: random.Random, context: Context) -> str:
    body = random_digits(rng, 10)
    check = 11 - weighted(body[::-1], (2, 3, 4, 5, 6, 7, 8, 9, 2, 3)) % 11
    return body + str(0 if check >= 10 else check)


def _aircraft_us(rng: random.Random, context: Context) -> str:
    """N, then digits, then up to two letters (no I, O): 4 or 5 characters after the N."""
    letters = rng.randint(0, 2)
    digits = rng.randint(4, 5) - letters
    return "N" + rng.choice("123456789") + random_digits(rng, digits - 1) + token(rng, LETTERS_NO_I_O, letters)


# ---------- customer, staff and student numbers ----------

DNA_LOCI = {"D3S1358": (12, 19), "vWA": (11, 21), "FGA": (17, 28), "D8S1179": (8, 17), "D21S11": (27, 34), "D18S51": (10, 22), "D5S818": (7, 15),
            "D13S317": (8, 15), "D7S820": (7, 14), "TH01": (5, 10), "TPOX": (6, 12), "CSF1PO": (8, 14), "D16S539": (8, 14)}  # locus -> range of the repeat counts
STEAM_BASE = 76561197960265728  # SteamID64 of the account number 0
# An AWS account id inside an ARN. The ARNs name the account or a role, not a user: a user name would be a second personal value.
AWS_ARNS = ("arn:aws:iam::{}:root", "arn:aws:iam::{}:role/ReadOnlyAccess", "arn:aws:iam::{}:role/deploy", "arn:aws:sns:eu-west-1:{}:alerts", "arn:aws:sqs:us-east-1:{}:jobs")
UPN_LETTERS = "ABCDEFGHJKLMNPQRTUVWXYZ"
USI_ALPHABET = LETTERS_NO_I_O + "23456789"  # no 0, 1, I, O


def _plain_user_id(rng: random.Random, context: Context) -> str:
    return str(rng.randint(10 ** 5, 10 ** 10 - 1))


def _platform_customer_id(rng: random.Random, context: Context) -> str:
    return "cus_" + token(rng, string.ascii_letters + DIGITS, 14)


def _identity_provider_id(rng: random.Random, context: Context) -> str:
    return rng.choice(("auth0|" + token(rng, HEX, 24), "google-oauth2|1" + random_digits(rng, 20)))


def _windows_sid(rng: random.Random, context: Context) -> str:
    domain = "-".join(str(rng.randrange(10 ** 7, 2 ** 32)) for _ in range(3))
    return f"S-1-5-21-{domain}-{rng.randint(1000, 99999)}"


def _record_reference(rng: random.Random, context: Context) -> str:
    return "-".join((token(rng, UPPER, 2), *(token(rng, CLEAR, 4) for _ in range(3))))


def _steam_account(rng: random.Random) -> int:
    return rng.randint(10 ** 4, 17 * 10 ** 8)


def _steam_id64(rng: random.Random, context: Context) -> str:
    return str(STEAM_BASE + _steam_account(rng))


def _steam_text_id(rng: random.Random, context: Context) -> str:
    account = _steam_account(rng)
    return f"STEAM_{rng.choice('01')}:{account % 2}:{account // 2}"


def _slack_member_id(rng: random.Random, context: Context) -> str:
    return rng.choice("UUUW") + token(rng, ALNUM, rng.randint(8, 10))


def _skype_id(rng: random.Random, context: Context) -> str:
    return "live:.cid." + token(rng, HEX, 16)


def _aws_account_id(rng: random.Random, context: Context) -> str:
    return random_digits(rng, 12)


def _loyalty_card(rng: random.Random, context: Context) -> str:
    return rng.choice((" ", " ", "")).join(cut(_fill(rng, "%############"), (4, 4, 4, 1)))


def _card_of_16(prefix: str) -> Builder:
    """A builder of 16-digit card numbers that start with the prefix, in groups of four or unbroken."""

    def build(rng: random.Random, context: Context) -> str:
        number = prefix + random_digits(rng, 16 - len(prefix))
        return rng.choice((in_groups(number, 4), in_groups(number, 4), number))

    return build


def _green_card_number(rng: random.Random, context: Context) -> str:
    return f"{_iso(context)}/{random_digits(rng, 3)}/{random_digits(rng, 8)}"


def _template_hash(rng: random.Random, context: Context) -> str:
    return token(rng, HEX, 64)


def _encoded_template(*sizes: int) -> Builder:
    """A builder of the base64 text of a template of one of these sizes in bytes (4 characters for 3 bytes, '=' fills the last group)."""

    def build(rng: random.Random, context: Context) -> str:
        return base64.b64encode(rng.randbytes(rng.choice(sizes))).decode()

    return build


def _hex_of(*lengths: int) -> Builder:
    """A builder of lower-case hex strings of one of these lengths."""
    return lambda rng, context: token(rng, HEX, rng.choice(lengths))


def _dna_profile(rng: random.Random, context: Context) -> str:
    locus = rng.choice(sorted(DNA_LOCI))
    first, second = sorted(rng.randint(*DNA_LOCI[locus]) for _ in range(2))
    return f"{locus} {first},{second}"


def _interview_code(rng: random.Random, context: Context) -> str:
    return f"P{rng.randint(1, 60):02d}"


def _legajo(rng: random.Random, context: Context) -> str:
    return str(rng.randint(100, 99999))


def _facility_card(rng: random.Random, context: Context) -> str:
    return f"{rng.randint(1, 255):04d}:{rng.randint(1, 65535):05d}"


def _card_uid(rng: random.Random, context: Context) -> str:
    """The UID of a contactless card: 4 bytes, or 7 bytes that start with the maker byte 04."""
    uid = rng.choice((token(rng, HEX, 8), "04" + token(rng, HEX, 12)))
    return in_groups(rng.choice((uid, uid.upper())), 2, rng.choice((":", ":", "")))


def _enrolment_year(rng: random.Random, context: Context) -> int:
    """A year in which the person can have enrolled: from the age of 17, at most 6 years before the document."""
    first = max(context.person.birth.year + 17, context.today.year - 6)
    return rng.randint(min(first, context.today.year), context.today.year)


def _student_ra(rng: random.Random, context: Context) -> str:
    return f"{_enrolment_year(rng, context)}{random_digits(rng, 6)}"


def _exam_candidate(rng: random.Random, context: Context) -> str:
    return f"{rng.randint(1, 9999):04d}"


def _upn(rng: random.Random, context: Context) -> str:
    """Check letter, local authority (3), school (4), year of allocation (2), serial (3). A pupil gets the number at the age of 4 or 5."""
    year = min(context.person.birth.year + rng.randint(4, 5), context.today.year)
    body = f"{rng.randint(201, 938)}{random_digits(rng, 4)}{year % 100:02d}{random_digits(rng, 3)}"
    return UPN_LETTERS[weighted(body, range(2, 14)) % 23] + body


def _uln(rng: random.Random, context: Context) -> str:
    """Ten digits, the first not 0. The last digit is 10 minus the weighted sum of the first nine mod 11; a rest of 0 is not issued."""
    body, rest = "", 0
    while rest == 0:
        body = _fill(rng, "%########")
        rest = weighted(body, range(10, 1, -1)) % 11
    return f"{body}{10 - rest}"


def _cao_number(rng: random.Random, context: Context) -> str:
    """The year of the application (2 digits) and six digits."""
    return f"{_enrolment_year(rng, context) % 100:02d}{random_digits(rng, 6)}"


def _usi(rng: random.Random, context: Context) -> str:
    """Ten letters and digits, never all digits."""
    letter_at = rng.randrange(10)
    return "".join(rng.choice(LETTERS_NO_I_O if index == letter_at else USI_ALPHABET) for index in range(10))


# ---------- bank codes and accounts ----------

GB_BANKS = ("BARC", "NWBK", "LOYD", "MIDL", "HBUK", "ABBY", "RBOS")
IE_BANKS = ("AIBK", "BOFI", "IPBS", "ULSB")
NL_BANKS = ("ABNA", "INGB", "RABO", "TRIO", "SNSB")
CA_INSTITUTIONS = ("001", "002", "003", "004", "006", "010", "016", "815")
MX_BANKS = ("002", "012", "014", "021", "044", "072", "127")
BR_BANKS = ("001", "033", "104", "237", "341", "260", "077")
ABA_PREFIXES = tuple(f"{number:02d}" for number in (*range(0, 13), *range(21, 33), *range(61, 73), 80))
RIB_LETTER_VALUES = "12345678912345678923456789"  # the value of A .. Z in the clé RIB
CIN_ODD_VALUES = (1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23)  # by the value of the character (0-9, A=0 .. Z=25)
IBAN_GROUPED = ("grouped",)
IBAN_UNBROKEN = ("unbroken", "unbroken", "unbroken", "unbroken", "lower")
IBAN_EITHER = ("grouped", "grouped", "grouped", "unbroken", "unbroken", "lower")
# The messages that a bank writes from tags (decision D40, B4). They hold an account as one string of the message (see the module text).
BANK_MESSAGES = ("banking_swift_mt103", "banking_mt940_statement", "banking_bai2_file")


def _sort_code(rng: random.Random, iso: str) -> str:
    """Six digits. An Irish sort code starts with 9."""
    return "9" + random_digits(rng, 5) if iso == "IE" else random_digits(rng, 6)


def _bsb(rng: random.Random) -> str:
    return _fill(rng, rng.choice(("0#####", "0#####", "%#####")))


def _blz(rng: random.Random) -> str:
    return _fill(rng, "%#######")


def _iid(rng: random.Random) -> str:
    """The Swiss bank clearing number (IID, BC-Nr.): 3 to 5 digits."""
    return str(rng.randint(100, 9999)) if rng.random() < 0.8 else "8" + random_digits(rng, 4)


def _agencia(rng: random.Random) -> str:
    return random_digits(rng, 4) + rng.choice(("", "", "-" + rng.choice(DIGITS)))


def _aba_routing(rng: random.Random) -> str:
    body = rng.choice(ABA_PREFIXES) + random_digits(rng, 6)
    return body + str(-weighted(body, (3, 7, 1, 3, 7, 1, 3, 7)) % 10)


def _bban_gb(rng: random.Random) -> str:
    return rng.choice(GB_BANKS) + _sort_code(rng, "GB") + random_digits(rng, 8)


def _bban_ie(rng: random.Random) -> str:
    return rng.choice(IE_BANKS) + _sort_code(rng, "IE") + random_digits(rng, 8)


def _bban_fr(rng: random.Random) -> str:
    """Bank (5), branch (5), account (11 letters or digits) and the clé RIB."""
    bank, branch, account = random_digits(rng, 5), random_digits(rng, 5), random_digits(rng, 11)
    if rng.random() < 0.15:
        account = account[:5] + rng.choice(UPPER) + account[6:]
    number = "".join(char if char.isdigit() else RIB_LETTER_VALUES[ord(char) - 65] for char in account)
    return f"{bank}{branch}{account}{97 - (89 * int(bank) + 15 * int(branch) + 3 * int(number)) % 97:02d}"


def _bban_be(rng: random.Random) -> str:
    body = random_digits(rng, 10)
    return f"{body}{int(body) % 97 or 97:02d}"


def _bban_ch(rng: random.Random) -> str:
    return _iid(rng).zfill(5) + random_digits(rng, 12)


def _ccc_digit(digits: str) -> str:
    rest = weighted(digits, (1, 2, 4, 8, 5, 10, 9, 7, 3, 6)) % 11
    return str(rest if rest < 2 else 11 - rest)


def _bban_es(rng: random.Random) -> str:
    bank, branch, account = random_digits(rng, 4), random_digits(rng, 4), random_digits(rng, 10)
    return bank + branch + _ccc_digit("00" + bank + branch) + _ccc_digit(account) + account


def _bban_de(rng: random.Random) -> str:
    return _blz(rng) + random_digits(rng, rng.randint(7, 10)).zfill(10)


def _bban_at(rng: random.Random) -> str:
    return _fill(rng, "%####") + random_digits(rng, rng.randint(8, 11)).zfill(11)


def _bban_it(rng: random.Random) -> str:
    """CIN letter, ABI (5), CAB (5), account (12)."""
    body = random_digits(rng, 5) + random_digits(rng, 5) + random_digits(rng, rng.randint(6, 12)).zfill(12)
    values = [int(char) for char in body]
    return chr(65 + sum(CIN_ODD_VALUES[value] if index % 2 == 0 else value for index, value in enumerate(values)) % 26) + body


def _bban_pt(rng: random.Random) -> str:
    body = random_digits(rng, 19)
    return f"{body}{98 - int(body + '00') % 97:02d}"


def _bban_br(rng: random.Random) -> str:
    """Bank (8), branch (5), account (10), account type (a letter), owner (a letter or a digit)."""
    return random_digits(rng, 8) + random_digits(rng, 5) + random_digits(rng, 10) + rng.choice("CPT") + rng.choice("1234")


def _bban_nl(rng: random.Random) -> str:
    return rng.choice(NL_BANKS) + random_digits(rng, 10)


def _bban_lu(rng: random.Random) -> str:
    return random_digits(rng, 3) + random_digits(rng, 13)


BBANS: dict[str, Callable[[random.Random], str]] = {
    "GB": _bban_gb, "IE": _bban_ie, "FR": _bban_fr, "BE": _bban_be, "CH": _bban_ch, "ES": _bban_es, "DE": _bban_de, "AT": _bban_at, "IT": _bban_it,
    "PT": _bban_pt, "BR": _bban_br, "NL": _bban_nl, "LU": _bban_lu,
}


def _iban(rng: random.Random, iso: str) -> str:
    """An IBAN of the country, unbroken: country code, two check digits (ISO 13616), national account number."""
    bban = BBANS[iso](rng)
    return f"{iso}{98 - _mod97(bban + iso + '00'):02d}{bban}"


def _iban_form(iso: str, layouts: Sequence[str]) -> Builder:
    """A builder of IBANs in one of the layouts: 'grouped' in fours as printed, 'unbroken', or 'lower' (unbroken, as typed in lower case).
    In a file of a fixed syntax (SYNTAX_FILES) the IBAN is unbroken and in capitals: the groups of four are the print form of a
    letter, and the fix round of wave 2 of round 5 read ":25:DE09 4095 0576 3631 4990 53" and "nl44rabo8269586435" in a record 03."""

    def build(rng: random.Random, context: Context) -> str:
        iban, layout = _iban(rng, iso), rng.choice(layouts)
        if context.document_type in SYNTAX_FILES:
            return iban
        return {"grouped": in_groups(iban, 4), "unbroken": iban, "lower": iban.lower()}[layout]

    return build


def _sheet_account(context: Context) -> str:
    """The letters and digits of the bank account that the sheet holds for this country, in capitals; '' when it holds none."""
    made = context.values.get(f"bank_account_{_iso(context).lower()}")
    return "".join(char for char in made.value.upper() if char.isalnum()) if made else ""


def _is_iban(iso: str, account: str) -> bool:
    return re.fullmatch(rf"{iso}\d\d[A-Z0-9]{{11,30}}", account) is not None


def _sheet_routing(rng: random.Random, context: Context) -> str:
    """The routing number of the sheet: the routing number that the sheet holds, else the one in front of the account of the sheet
    ("021000021 / 4829175603"), else a new one."""
    made, account = context.values.get("us_aba_routing_number"), context.values.get("bank_account_us")
    if made is not None:
        return made.value
    return account.value[:9] if account is not None and account.format.startswith("routing + account") else _aba_routing(rng)


def _account_us_with_routing(rng: random.Random, context: Context) -> str:
    return f"{_sheet_routing(rng, context)}{rng.choice((' / ', ' / ', ' '))}{random_digits(rng, rng.randint(8, 12))}"


def _account_us(rng: random.Random, context: Context) -> str:
    return rng.choice("123456789") + random_digits(rng, rng.randint(7, 11))


def _account_gb(rng: random.Random, context: Context) -> str:
    sort_code = _sort_code(rng, "GB")
    return f"{rng.choice((in_groups(sort_code, 2, '-'), in_groups(sort_code, 2, '-'), sort_code))} {random_digits(rng, 8)}"


def _account_au(rng: random.Random, context: Context) -> str:
    """BSB and account number as a form prints them ("032-002 123465"). A bank message holds them as one string: field :25: of a
    statement is ":25:032002123465" (read in https://bankrec.westpac.com.au/docs/statements/mt940 on 2026-11-26)."""
    bsb = _bsb(rng)
    printed, account = rng.choice((in_groups(bsb, 3, "-"), in_groups(bsb, 3, "-"), bsb)), random_digits(rng, rng.randint(6, 9))
    return bsb + account if context.document_type in BANK_MESSAGES else f"{printed} {account}"


def _transit_and_institution(rng: random.Random) -> tuple[str, str]:
    return random_digits(rng, 5), rng.choice(CA_INSTITUTIONS)


def _account_ca(rng: random.Random, context: Context) -> str:
    return rng.choice(("-", "-", " ")).join((*_transit_and_institution(rng), random_digits(rng, rng.randint(7, 12))))


def _clabe(rng: random.Random, context: Context) -> str:
    body = rng.choice(MX_BANKS) + random_digits(rng, 14)
    return body + str(-sum(int(digit) * weight % 10 for digit, weight in zip(body, (3, 7, 1) * 6, strict=False)) % 10)


def _cbu_block(body: str) -> str:
    """A block of a CBU with its check digit: weights 3, 1, 7, 9 from the right."""
    return body + str(-sum(int(digit) * weight for digit, weight in zip(reversed(body), (3, 1, 7, 9) * 4, strict=False)) % 10)


def _cbu(rng: random.Random, context: Context) -> str:
    return _cbu_block(random_digits(rng, 7)) + _cbu_block(random_digits(rng, 13))


def _cvu(rng: random.Random, context: Context) -> str:
    return _cbu_block("000" + random_digits(rng, 4)) + _cbu_block(random_digits(rng, 13))


def _account_co(rng: random.Random, context: Context) -> str:
    return rng.choice("123456789") + random_digits(rng, rng.randint(9, 10))


def _account_br(rng: random.Random, context: Context) -> str:
    agencia, conta = _agencia(rng), f"{random_digits(rng, rng.randint(5, 8))}-{rng.choice(DIGITS + 'X')}"
    return rng.choice((f"Ag. {agencia} C/C {conta}", f"Ag {agencia} C/C {conta}", f"Agência {agencia} Conta {conta}", f"{agencia} / {conta}"))


def _alias_ar(rng: random.Random, context: Context) -> str:
    """Three words with dots, 6 to 20 characters."""
    words = sorted({_plain(word) for word in context.pools["word_name"]})
    alias = ""
    while not 6 <= len(alias) <= 20:
        alias = ".".join(rng.sample(words, 3))
    return alias


def _cheque_line_us(rng: random.Random, context: Context) -> str:
    """Routing number, account number and cheque number between the MICR signs. The account is the US account of the sheet, or else a new one.
    Without a routing number on the sheet, an account that the sheet writes with its routing number keeps that one."""
    made = context.values.get("bank_account_us")
    digits = _digits_of(made.value) if made else random_digits(rng, rng.randint(8, 10))
    with_routing = made is not None and bool(made.parts)  # a value with a routing number starts with its 9 digits
    routing = digits[:9] if with_routing and "us_aba_routing_number" not in context.values else _sheet_routing(rng, context)
    return f"⑆{routing}⑆ {digits[9 if with_routing else 0:].zfill(12)}⑈ {rng.randint(101, 9999):04d}"


def _bic(branch: bool) -> Builder:
    """Bank (4 letters), country, place (2 letters or digits, not 0 or 1 at the end), and a branch (XXX is the head office). The bank
    letters are those of the IBAN of the sheet where the IBAN holds them (GB, IE: "NWBK" in GB29 NWBK 6016 1331 9268 19)."""

    def build(rng: random.Random, context: Context) -> str:
        account = _sheet_account(context)
        bank = account[4:8] if _is_iban(_iso(context), account) and account[4:8].isalpha() else token(rng, UPPER, 4)
        code = bank + _iso(context) + _fill(rng, rng.choice(("@@", "@@", "@@", "%@")))
        return code + rng.choice(("XXX", token(rng, ALNUM, 3))) if branch else code

    return build


# ISO code -> where the bank and branch codes stand in the national part of the IBAN (the characters after the first four)
BRANCH_IN_BBAN = {"GB": (4, 10), "IE": (4, 10), "DE": (0, 8), "AT": (0, 5), "CH": (0, 5), "FR": (0, 10), "ES": (0, 8), "IT": (1, 11)}
# ISO code -> the number of digits of the bank and branch codes at the start of an account number that is no IBAN
BRANCH_IN_ACCOUNT = {"GB": 6, "AU": 6, "CA": 8}


def _branch_code(context: Context, new: str) -> str:
    """The digits of the bank and branch codes of the account that the sheet holds for this country; without such an account, the `new` code."""
    iso, account = _iso(context), _sheet_account(context)
    if iso in BRANCH_IN_BBAN and _is_iban(iso, account):
        start, end = BRANCH_IN_BBAN[iso]
        return account[4 + start:4 + end]
    return account[:BRANCH_IN_ACCOUNT[iso]] if iso in BRANCH_IN_ACCOUNT and account.isdigit() else new


def _branch_gb_ie(rng: random.Random, context: Context) -> str:
    return in_groups(_branch_code(context, _sort_code(rng, _iso(context))), 2, rng.choice(("-", "-", "-", "", " ")))


def _branch_au(rng: random.Random, context: Context) -> str:
    return in_groups(_branch_code(context, _bsb(rng)), 3, rng.choice(("-", "-", "")))


def _branch_de(rng: random.Random, context: Context) -> str:
    blz = _branch_code(context, _blz(rng))
    return rng.choice((blz, blz, blz, " ".join(cut(blz, (3, 3, 2)))))


def _branch_at(rng: random.Random, context: Context) -> str:
    return _branch_code(context, _fill(rng, "%####"))


def _branch_ch(rng: random.Random, context: Context) -> str:
    """The clearing number is written without the zeros that fill it to five digits in the IBAN."""
    return _branch_code(context, _iid(rng)).lstrip("0")


def _branch_it(rng: random.Random, context: Context) -> str:
    return rng.choice((" / ", " / ", "/", " ")).join(cut(_branch_code(context, random_digits(rng, 10)), (5, 5)))


def _branch_fr(rng: random.Random, context: Context) -> str:
    return " ".join(cut(_branch_code(context, random_digits(rng, 10)), (5, 5)))


def _branch_es(rng: random.Random, context: Context) -> str:
    return rng.choice((" ", " ", "-")).join(cut(_branch_code(context, random_digits(rng, 8)), (4, 4)))


def _branch_ca(rng: random.Random, context: Context) -> str:
    return "-".join(cut(_branch_code(context, "".join(_transit_and_institution(rng))), (5, 3)))


def _branch_br(rng: random.Random, context: Context) -> str:
    """Bank and agência. The agência is the one of the account that the sheet holds: the start of the form agência + conta, or the last four
    of the five branch digits of an IBAN (after the country, the check digits and the eight digits of the bank)."""
    made, account = context.values.get("bank_account_br"), _sheet_account(context)
    if made and _is_iban("BR", account):
        agencia = account[13:17]
    elif made:
        agencia = re.search(r"\d{4}(-\d)?", made.value).group()  # the account starts with the agência
    else:
        agencia = _agencia(rng)
    return f"{rng.choice(BR_BANKS)} / {agencia}"


# ---------- payment cards ----------

VISA = ("4",)
MASTERCARD = ("51", "52", "53", "54", "55", "2221", "2223", "2300", "2450", "2500", "2600", "2700", "2720")
AMEX = ("34", "37")
DISCOVER = ("6011", "65")
MAESTRO = ("5018", "5020", "5038", "6304", "6759", "6761", "6763")
JCB = ("3528", "3530", "3540", "3566", "3589")
ELO = ("636297", "636298", "636368", "627780", "65500", "651652", "651653")
ENGLISH_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
TRACK_SERVICE_CODES = ("101", "201", "221", "120")
TRACK_NAME_LENGTH = 26


def _pan(rng: random.Random, prefixes: Sequence[str], length: int) -> str:
    """A card number with this start and length; the last digit is the Luhn check digit."""
    body = rng.choice(prefixes)
    body += random_digits(rng, length - len(body) - 1)
    return body + luhn_digit(body)


def _card(prefixes: Sequence[str], sizes: Sequence[int] = (4, 4, 4, 4)) -> Builder:
    def build(rng: random.Random, context: Context) -> str:
        return rng.choice((" ", " ", " ", "-")).join(cut(_pan(rng, prefixes, sum(sizes)), sizes))

    return build


def _card_unbroken(rng: random.Random, context: Context) -> str:
    prefixes, length = rng.choice(((VISA, 16), (VISA, 16), (MASTERCARD, 16), (MASTERCARD, 16), (AMEX, 15), (DISCOVER, 16)))
    return _pan(rng, prefixes, length)


def _expiry(rng: random.Random, context: Context) -> tuple[int, int]:
    """Year and month of a card expiry: 1 to 5 years after the document."""
    months = context.today.year * 12 + context.today.month - 1 + rng.randint(12, 60)
    return months // 12, months % 12 + 1


# The line of the form of payment of a reservation (FOP) holds a card payment as one string: "CC", the two letters of the card scheme,
# the card number without a space, "/" and the expiry as MMYY ("CCVI4200297727693105/0929"). The form and the three codes are from
# memory: no source was read (the writers of pilots 5 and 5b wrote no other code of two letters on the 58 FOP lines of their
# reservation dumps). Item 5 of the final step: the sheet gives the string whole, with the number and the expiry as its two labelled
# pieces. Until then the sheet gave the number alone: in pilot 5b 6 of 38 FOP lines had a tail glued to the number and 4 documents
# were rejected "value missing: payment_card_number".
FOP_CARD_FORMAT = "form of payment of a reservation"
# The code of a card scheme on that line -> the starts and the length of its numbers, and its share (the weights of the formats of
# these schemes in FORMS). A scheme without a sure code is not made on a reservation: Discover, Maestro, JCB, UnionPay, Elo, Hipercard
# and Carnet.
FOP_SCHEMES = {"VI": (VISA, 16, 4), "CA": (MASTERCARD, 16, 3), "AX": (AMEX, 15, 1)}


def _fop_card(rng: random.Random, context: Context) -> Split:
    """The card of the form of payment of a reservation, with the code of the scheme of its number: the number and the expiry (MMYY) are
    the two labelled pieces. The number is drawn again until it is no sample number of public documentation: _built looks at the
    whole value, which is never one."""
    code = rng.choices(tuple(FOP_SCHEMES), weights=[share for _, _, share in FOP_SCHEMES.values()])[0]
    prefixes, length, _ = FOP_SCHEMES[code]
    number = _pan(rng, prefixes, length)
    while _is_reserved(number):
        number = _pan(rng, prefixes, length)
    year, month = _expiry(rng, context)
    return Split([(f"CC{code}", ""), (number, "payment_card_number"), ("/", ""), (f"{month:02d}{year % 100:02d}", "card_expiry_date")])


def _in_reservation(context: Context) -> bool:
    """True on the sheet of a reservation dump (a file of the syntax PNR). No other document holds a line of the form of payment, and a
    value that is made outside a sheet is no such line."""
    return SYNTAX_FILES.get(context.document_type) == "PNR"


def _expiry_text(template: str) -> Builder:
    def build(rng: random.Random, context: Context) -> str:
        year, month = _expiry(rng, context)
        return template.format(mm=f"{month:02d}", yy=f"{year % 100:02d}", yyyy=year)

    return build


def _expiry_english(rng: random.Random, context: Context) -> str:
    year, month = _expiry(rng, context)
    name = ENGLISH_MONTHS[month - 1]
    return f"{rng.choice((name, name[:3]))} {year}"


def _track_name(person: Person) -> str:
    """The cardholder name of track 1: FAMILY/GIVEN in capital ASCII letters, at most 26 characters with at least the first letter of the given name."""
    family, given = (" ".join(_plain(word) for word in re.split(r"[\s'’-]+", name) if word).upper() for name in (person.family, person.given))
    family = family[:TRACK_NAME_LENGTH - 2].strip()
    return f"{family}/{given[:TRACK_NAME_LENGTH - 1 - len(family)].strip()}"


def _sheet_expiry(rng: random.Random, context: Context) -> tuple[int, int]:
    """Year and month of the card expiry of the sheet, or else of a new expiry."""
    made = context.values.get("card_expiry_date")
    if made is None:
        return _expiry(rng, context)
    if made.format == "English month":
        name, year = made.value.split()
        return int(year), next(number for number, month in enumerate(ENGLISH_MONTHS, 1) if month.startswith(name))
    digits = _digits_of(made.value)  # MMYY or MMYYYY
    return 2000 + int(digits[-2:]), int(digits[:2])


def _track_1(rng: random.Random, context: Context) -> str:
    """Track 1 of the card of the sheet: card number, name of the cardholder, expiry (YYMM), service code and the data of the issuer."""
    year, month = _sheet_expiry(rng, context)
    return f"%B{_sheet_pan(rng, context)}^{_track_name(context.person)}^{year % 100:02d}{month:02d}{rng.choice(TRACK_SERVICE_CODES)}{random_digits(rng, 16)}?"


def _track_2(rng: random.Random, context: Context) -> str:
    year, month = _sheet_expiry(rng, context)
    return f";{_sheet_pan(rng, context)}={year % 100:02d}{month:02d}{rng.choice(TRACK_SERVICE_CODES)}{random_digits(rng, 13)}?"


# ---------- crypto wallets ----------

BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
BECH32_GENERATORS = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
XPUB_VERSION = bytes.fromhex("0488b21e")
LIGHTNING_DOMAINS = ("getalby.com", "walletofsatoshi.com", "strike.me", "coinos.io", "wallet.example")
UNSTOPPABLE_ENDINGS = ("crypto", "wallet", "nft", "x", "dao")


def _bech32_polymod(values: Sequence[int]) -> int:
    check = 1
    for value in values:
        top = check >> 25
        check = (check & 0x1FFFFFF) << 5 ^ value
        for bit, generator in enumerate(BECH32_GENERATORS):
            if top >> bit & 1:
                check ^= generator
    return check


def _five_bit_groups(raw: bytes) -> list[int]:
    bits = "".join(f"{byte:08b}" for byte in raw)
    bits += "0" * (-len(bits) % 5)
    return [int(bits[start:start + 5], 2) for start in range(0, len(bits), 5)]


def _bech32(prefix: str, data: list[int]) -> str:
    """Bech32 (BIP-173): prefix, '1', the 5-bit groups and a checksum of 6 characters."""
    expanded = [ord(char) >> 5 for char in prefix] + [0] + [ord(char) & 31 for char in prefix]
    polymod = _bech32_polymod(expanded + data + [0] * 6) ^ 1
    checksum = [polymod >> 5 * (5 - index) & 31 for index in range(6)]
    return prefix + "1" + "".join(BECH32[value] for value in data + checksum)


def _base58_address(version: int) -> Builder:
    """An address of a version byte and a 20-byte hash that nobody owns."""

    def build(rng: random.Random, context: Context) -> str:
        return base58check(bytes([version]) + rng.randbytes(20))

    return build


def _segwit_address(prefix: str) -> Builder:
    """A witness version 0 address of a 20-byte hash."""

    def build(rng: random.Random, context: Context) -> str:
        return _bech32(prefix, [0] + _five_bit_groups(rng.randbytes(20)))

    return build


def _eth_address(rng: random.Random, context: Context) -> str:
    return "0x" + token(rng, HEX, 40)


def _solana_address(rng: random.Random, context: Context) -> str:
    """A 32-byte public key in base 58; it has no check digits."""
    return base58(rng.randbytes(32))


def _cosmos_address(rng: random.Random, context: Context) -> str:
    return _bech32("cosmos", _five_bit_groups(rng.randbytes(20)))


def _xpub(rng: random.Random, context: Context) -> str:
    """An account-level extended public key (depth 3): version, depth, parent fingerprint, child number, chain code, public key."""
    child = (0x80000000 + rng.randint(0, 9)).to_bytes(4, "big")
    return base58check(XPUB_VERSION + b"\x03" + rng.randbytes(4) + child + rng.randbytes(32) + rng.choice((b"\x02", b"\x03")) + rng.randbytes(32))


def _ens_name(rng: random.Random, context: Context) -> str:
    return rng.choice(_handles(context.person)) + ".eth"


def _lightning_address(rng: random.Random, context: Context) -> str:
    return f"{rng.choice(_handles(context.person))}@{rng.choice(LIGHTNING_DOMAINS)}"


def _unstoppable_domain(rng: random.Random, context: Context) -> str:
    return f"{rng.choice(_handles(context.person))}.{rng.choice(UNSTOPPABLE_ENDINGS)}"


# ---------- company numbers ----------

EIN_PREFIXES = tuple(f"{number:02d}" for number in (
    *range(1, 7), *range(10, 17), *range(20, 28), *range(30, 40), *range(40, 49), *range(50, 60), *range(60, 69), *range(71, 78), *range(80, 89),
    *range(90, 96), 98, 99))  # the prefixes that the IRS campuses have issued
CIF_LETTER_CONTROL = "NPQRSW"  # these organisation letters take a control letter, the others a digit
RFC_HOMOCLAVE = "123456789ABCDEFGHIJKLMNPQRSTUVWXYZ"
LEI_ISSUERS = ("5493", "2138", "5299", "9695", "3157", "8156", "2549", "7245", "4469", "9845", "1629")  # prefixes of the issuing organisations


def _ein(rng: random.Random, context: Context) -> str:
    return rng.choice(EIN_PREFIXES) + rng.choice(("-",) * 9 + ("",)) + random_digits(rng, 7)


def _vat_gb(rng: random.Random, context: Context) -> str:
    """Nine digits; the weighted sum plus the last two digits is 0 mod 97 (old numbers) or 42 mod 97 (newer numbers)."""
    body = _fill(rng, "%######")
    number = f"{body}{(rng.choice((0, 42)) - weighted(body, (8, 7, 6, 5, 4, 3, 2))) % 97 or 97:02d}"
    spaced = " ".join(cut(number, (3, 4, 2)))
    return rng.choice((f"GB {spaced}", f"GB {spaced}", f"GB{number}", spaced))


def _cro_number(rng: random.Random, context: Context) -> str:
    return str(rng.randint(10 ** 4, 10 ** 6 - 1))


def _vat_ie(rng: random.Random, context: Context) -> str:
    """Seven digits, the check letter of the PPSN rule, and for newer numbers a second letter (A = 1, H = 8)."""
    digits, second = random_digits(rng, 7), rng.choice(("", "A", "H"))
    number = digits + ppsn_letter(digits, second or "W") + second
    return rng.choice(("IE", "IE", "IE ", "")) + number


def _abn(rng: random.Random, context: Context) -> str:
    """Two check digits and nine digits: with 1 taken from the first digit, the weighted sum is 0 mod 89."""
    body = random_digits(rng, 9)
    number = f"{10 + -weighted(body, (3, 5, 7, 9, 11, 13, 15, 17, 19)) % 89}{body}"
    return rng.choice((" ".join(cut(number, (2, 3, 3, 3))), " ".join(cut(number, (2, 3, 3, 3))), number))


def _acn(rng: random.Random, context: Context) -> str:
    body = random_digits(rng, 8)
    number = body + str(-weighted(body, (8, 7, 6, 5, 4, 3, 2, 1)) % 10)
    return rng.choice((in_groups(number, 3), in_groups(number, 3), number))


def _bn_program_account(rng: random.Random, context: Context) -> str:
    body = _fill(rng, "%#######")
    return f"{body}{luhn_digit(body)} {rng.choice(('RT', 'RT', 'RP', 'RC', 'RM'))}000{rng.choice('1112')}"


def _siren(rng: random.Random) -> str:
    body = _fill(rng, "%#######")
    return body + luhn_digit(body)


def _siren_shown(rng: random.Random, context: Context) -> str:
    siren = _siren(rng)
    return rng.choice((in_groups(siren, 3), in_groups(siren, 3), siren))


def _siret(rng: random.Random, context: Context) -> str:
    body = _siren(rng) + "000" + rng.choice(DIGITS)
    siret = body + luhn_digit(body)
    return rng.choice((" ".join(cut(siret, (3, 3, 3, 5))), siret, siret))


def _tva_fr(rng: random.Random, context: Context) -> str:
    siren = _siren(rng)
    key = f"{(12 + 3 * (int(siren) % 97)) % 97:02d}"
    return rng.choice((f"FR{key}{siren}", f"FR{key}{siren}", f"FR {key} {siren}", f"FR {key} {in_groups(siren, 3)}"))


def _rcs(rng: random.Random, context: Context) -> str:
    city = rng.choice(context.pools["place"])["city"]
    if any(char.isdigit() for char in city):
        raise ValueError(f"the city {city!r} holds a digit: no RCS reference")
    return f"RCS {city} {rng.choice('BBBA')} {in_groups(_siren(rng), 3)}"


def _bce(rng: random.Random) -> str:
    body = rng.choice("01") + random_digits(rng, 7)
    return f"{body}{97 - int(body) % 97:02d}"


def _bce_shown(rng: random.Random, context: Context) -> str:
    return rng.choice((".", ".", "", " ")).join(cut(_bce(rng), (4, 3, 3)))


def _tva_be(rng: random.Random, context: Context) -> str:
    number = _bce(rng)
    return rng.choice((f"BE {'.'.join(cut(number, (4, 3, 3)))}", f"BE {'.'.join(cut(number, (4, 3, 3)))}", f"BE{number}"))


def _uid_ch(rng: random.Random) -> str:
    """CHE and nine digits; a body whose check digit would be 10 is not issued."""
    body, check = "", 10
    while check == 10:
        body = random_digits(rng, 8)
        check = -weighted(body, (5, 4, 3, 2, 7, 6, 5, 4)) % 11
    return "CHE-" + ".".join(cut(f"{body}{check}", (3, 3, 3)))


def _uid_ch_vat(rng: random.Random, context: Context) -> str:
    return f"{_uid_ch(rng)} {'TVA' if context.country == 'CH_FR' else 'MWST'}"


# The first letter of a Spanish NIF of an organisation says its legal form: (the words of the name, the letter). From memory of the rule of
# the tax office (Orden EHA/451/2008), not checked: A a public limited company, B a limited company, F a cooperative, G an association or a
# foundation, H a community of owners, P a local authority, Q a public body, R a religious body. Sheet reading of round 4: the letter D
# (a limited partnership) for a cultural association.
CIF_LETTERS = (
    (re.compile(r"\bS\.? ?A\.?(?: ?U\.?)?$|sociedad anónima", re.IGNORECASE), "A"),
    (re.compile(r"\bS\.? ?L\.?(?: ?[UL]\.?)?$|sociedad limitada|\bS\.? ?L\.? ?P\.?$", re.IGNORECASE), "B"),
    (re.compile(r"\bS\.? ?Coop|cooperativa", re.IGNORECASE), "F"),
    (re.compile(r"comunidad de (?:propietarios|vecinos)", re.IGNORECASE), "H"),
    (re.compile(r"ayuntamiento|diputaci[oó]n|cabildo|consell insular|mancomunidad", re.IGNORECASE), "P"),
    (re.compile(r"parroquia|iglesia|di[oó]cesis|obispado|congregaci[oó]n|hermandad|cofrad[ií]a", re.IGNORECASE), "R"),
    (re.compile(r"asociaci[oó]n|fundaci[oó]n|\bclub\b|peña\b|federaci[oó]n|sindicato|partido|agrupaci[oó]n|ateneo|\bAMPA\b|\bONG\b|colegio (?:oficial|profesional)|"
                r"c[aá]mara de comercio|uni[oó]n\b", re.IGNORECASE), "G"),
    (re.compile(r"ministerio|agencia (?:tributaria|estatal)|tesorer[ií]a general|universidad|consejer[ií]a|junta de (?!vecinos)|generalitat|xunta|gobierno|"
                r"servicio \w+ de (?:empleo|salud)|instituto nacional|tribunal|juzgado|audiencia|direcci[oó]n general|delegaci[oó]n del gobierno|comisar[ií]a|"
                r"jefatura|guardia civil|polic[ií]a", re.IGNORECASE), "Q"),
)
CIF_FIRM_LETTERS = "BBBBBA"  # a firm whose name shows no legal form: a limited company most often


def _cif(rng: random.Random, name: str | None = None) -> str:
    """Organisation letter, 7 digits and the control: the Luhn digit, or its letter for some organisation letters. The letter follows
    the legal form that the name of the organisation shows (CIF_LETTERS); a firm without such a word is a company (CIF_FIRM_LETTERS)."""
    letter = next((letter for words, letter in CIF_LETTERS if name and words.search(name)), None) or rng.choice(CIF_FIRM_LETTERS)
    body = random_digits(rng, 7)
    control = int(luhn_digit(body))
    return letter + body + ("JABCDEFGHI"[control] if letter in CIF_LETTER_CONTROL else str(control))


def _cif_of_sheet(rng: random.Random, context: Context) -> str:
    """The NIF of the organisation that the sheet names: of the company, the association or the bank before a public body, which a
    document names as the office that it goes to (the town hall of a grant application)."""
    own = replace(context, values={type_id: made for type_id, made in context.values.items() if type_id != "public_body_name"})
    return _cif(rng, sheet_organisation(own) or sheet_organisation(context))


def _cif_vat(rng: random.Random, context: Context) -> str:
    return "ES" + _cif_of_sheet(rng, context)


def _rfc_company(rng: random.Random, context: Context) -> str:
    """Three letters, the date of incorporation, two homoclave characters and the check character of the RFC rule (padded with a space)."""
    founded = _days_before(rng, context, 60 * 365)
    body = f"{token(rng, UPPER, 3)}{founded:%y%m%d}{token(rng, RFC_HOMOCLAVE, 2)}"
    return body + rfc_digit(" " + body)


def _cuit_company(rng: random.Random, context: Context) -> str:
    """Prefix 30, 33 or 34, eight digits and the check digit; a body whose check digit would be 10 is not issued."""
    body, check = "", None
    while check is None:
        body = rng.choice(("30", "30", "33", "34")) + random_digits(rng, 8)
        check = cuil_digit(body)
    return rng.choice(("-", "-", "")).join((body[:2], body[2:], check))


def _nit_company(rng: random.Random, context: Context) -> str:
    body = rng.choice("89") + random_digits(rng, 8)
    return f"{rng.choice((in_groups(body, 3, '.'), in_groups(body, 3, '.'), body))}-{nit_digit(body)}"


def _ust_idnr(rng: random.Random) -> str:
    """DE and nine digits; the last one is the ISO 7064 MOD 11,10 check digit."""
    body = _fill(rng, "%#######")
    return f"DE{body}{iso7064_mod11_10_digit(body)}"


def _ust_idnr_shown(rng: random.Random, context: Context) -> str:
    number = _ust_idnr(rng)
    return rng.choice((number, number, f"DE {number[2:]}", f"DE {in_groups(number[2:], 3)}"))


def _w_idnr(rng: random.Random, context: Context) -> str:
    return f"{_ust_idnr(rng)}-0000{rng.choice('1112')}"


def _uid_at(rng: random.Random, context: Context) -> str:
    """ATU and eight digits. The last one is the check digit: 6 minus the sum of the first seven, of which each second one is doubled and reduced to its digit sum."""
    body = random_digits(rng, 7)
    total = sum(sum(divmod(2 * int(digit), 10)) if index % 2 else int(digit) for index, digit in enumerate(body))
    return f"ATU{body}{(6 - total) % 10}"


def _firmenbuch(rng: random.Random, context: Context) -> str:
    """FN, up to six digits and a lower-case control letter, whose rule is not published."""
    return f"FN {rng.randint(1000, 999999)}{rng.choice((' ', ' ', ''))}{rng.choice(LOWER)}"


def _partita_iva(rng: random.Random) -> str:
    """Seven digits, the province office (001 to 100, 120, 121) and the Luhn check digit."""
    body = random_digits(rng, 7) + f"{rng.choice((*range(1, 101), 120, 121)):03d}"
    return body + luhn_digit(body)


def _rea(rng: random.Random, context: Context) -> str:
    return f"{_region_code(rng, context)}{rng.choice(('-', '-', ' ', ' - '))}{rng.randint(10 ** 5, 10 ** 7 - 1)}"


def _nipc(rng: random.Random, context: Context) -> str:
    """Nine digits that start with 5; the check digit follows the NIF rule."""
    body = "5" + random_digits(rng, 7)
    number = body + nif_digit(body)
    return rng.choice((number, number, in_groups(number, 3)))


def _cnpj(rng: random.Random, root: str) -> str:
    """Root (8), branch (4) and two check digits; the value of a character is its ASCII code - 48."""
    body = root + rng.choice(("0001", "0001", "0001", "0002"))
    for weights in ((5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2), (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)):
        rest = sum((ord(char) - 48) * weight for char, weight in zip(body, weights, strict=True)) % 11
        body += str(0 if rest < 2 else 11 - rest)
    return body


def _cnpj_shown(alphabet: str) -> Builder:
    def build(rng: random.Random, context: Context) -> str:
        cnpj = _cnpj(rng, token(rng, alphabet, 8))
        return rng.choice((f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}",) * 3 + (cnpj,))

    return build


def _lei(rng: random.Random, context: Context) -> str:
    body = rng.choice(LEI_ISSUERS) + "00" + token(rng, ALNUM, 12)
    return f"{body}{98 - _mod97(body + '00'):02d}"


def _creditor_id(iso: str, national: str) -> str:
    """Country, two check digits over the national number, the business code ZZZ and the national creditor number."""
    return f"{iso}{98 - _mod97(national + iso + '00'):02d}ZZZ{national}"


def _creditor_id_de(rng: random.Random, context: Context) -> str:
    return _creditor_id("DE", "0" + random_digits(rng, 10))


def _creditor_id_fr(rng: random.Random, context: Context) -> str:
    return _creditor_id("FR", token(rng, ALNUM, 6))


# The national creditor number by country: ES the NIF (as in the taxonomy); AT 11 digits, BE the company number, IT 16 characters and
# PT 6 digits are written from memory of the EPC list, no source in the taxonomy confirms them.
CREDITOR_NUMBERS: dict[str, Callable[[random.Random], str]] = {
    "ES": _cif, "AT": lambda rng: random_digits(rng, 11), "BE": _bce, "IT": lambda rng: "00000" + _partita_iva(rng), "PT": lambda rng: _fill(rng, "%#####"),
}


CREDITOR_SOURCES = {"ES": "es_cif", "BE": "be_bce_number"}  # country -> the company number that is its national creditor number


def _creditor_id_sepa(rng: random.Random, context: Context) -> str:
    """The national creditor number is the company number of the sheet where the country uses that number, or else a new one."""
    made = context.values.get(CREDITOR_SOURCES.get(context.country, ""))
    if made:
        national = "".join(char for char in made.value if char.isalnum()).removeprefix(context.country)  # the VAT form starts with the country code
    else:
        national = CREDITOR_NUMBERS[context.country](rng)
    return _creditor_id(context.country, national)


# ---------- references, cases, supply points ----------

INVOICE_PREFIXES = {"en": ("INV",), "fr": ("FAC", "FA"), "es": ("FAC", "FRA"), "de": ("RE", "RG"), "it": ("FATT", "FT"), "pt": ("FT", "FAT")}
QR_TABLE = (0, 9, 4, 6, 8, 2, 7, 1, 3, 5)
S10_LETTER_MAIL = ("RR", "RA", "RB", "RC", "LX", "LA", "EE", "EA", "EM")
S10_PARCEL = ("CP", "CC", "CD", "CX", "CA")
S10_CHECK_DIGITS = {10: 0, 11: 5}  # a check value of 10 is written 0, of 11 is written 5
MPAN_WEIGHTS = (3, 5, 7, 13, 17, 19, 23, 29, 31, 37, 41, 43)
METER_MAKERS_DE = ("ESY", "EMH", "ITR", "LGZ", "ISK", "EBZ", "DZG")
UPS_SERVICES = ("01", "02", "03", "12", "13", "42", "66", "68", "A8", "YW")
# Accounting codes of airlines, the first 3 digits of a ticket number. From memory; 001, 006, 016 and 125 stood in the search results
# of 2026-11-26 (iata.org/en/services/codes lists the codes; the page was not opened).
AIRLINE_CODES = ("001", "006", "014", "016", "044", "045", "047", "053", "055", "057", "075", "081", "082", "125", "134", "139", "220", "257", "724")
RAIL_DOCUMENTS = ("travel_rail_ticket", "travel_transport_pass_application")
HOTEL_DOCUMENTS = ("travel_hotel_confirmation", "travel_hotel_registration", "travel_host_guest_messages", "travel_guest_review", "travel_rooming_list")
RENTAL_DOCUMENTS = ("travel_car_rental",)
US_CASE_TYPES = ("cv", "cv", "cv", "cr", "cr", "mj", "mc", "bk")
DE_REGISTER_SIGNS = ("O", "O", "C", "C", "S", "T", "U", "F", "K", "M", "Ds", "Ls", "Cs", "Ks", "OH", "Ca", "Sa")
BR_JUSTICE_BRANCHES = (("8", 27), ("8", 27), ("8", 27), ("4", 6), ("5", 24))  # the digit of the branch (8 state, 4 federal, 5 labour) and the number of its courts
CO_MUNICIPALITIES = ("11001", "05001", "76001", "08001", "13001", "68001", "54001", "17001", "66001", "73001", "50001", "52001")  # DANE codes of large cities
CO_CORPORATIONS = ("31", "31", "40", "40", "41", "22", "23", "33")
CO_SPECIALITIES = ("03", "03", "05", "09", "10", "04", "07", "33")
CUPS_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
CUPS_DISTRIBUTORS = ("0021", "0021", "0022", "0026", "0027", "0031", "0031", "0033", "0218", "0230")
POD_DISTRIBUTORS = ("001", "001", "001", "001", "002", "003", "012", "020")
NMI_FIRST_DIGITS = "234678"
CATASTRO_ALPHABET = "ABCDEFGHIJKLMNÑOPQRSTUVWXYZ"
CATASTRO_CONTROL = "MQWERTYUIOPASDFGHJKLBZX"
CATASTRO_WEIGHTS = (13, 15, 12, 5, 4, 17, 9, 21, 3, 7, 1)
ISO_NUMBERS = {"US": "840", "GB": "826", "IE": "372", "AU": "036", "CA": "124", "FR": "250", "BE": "056", "CH": "756", "ES": "724", "MX": "484", "AR": "032",
               "CO": "170", "DE": "276", "AT": "040", "IT": "380", "PT": "620", "BR": "076"}  # ISO 3166-1 numeric, by ISO code


def _invoice_number(rng: random.Random, context: Context) -> str:
    separator = rng.choice(("/", "/", "-"))
    return separator.join((rng.choice(INVOICE_PREFIXES[context.lang]), str(context.today.year - rng.randint(0, 1)), random_digits(rng, 5)))


def _ticket_number(rng: random.Random, context: Context) -> str:
    return "#" + str(rng.randint(10 ** 4, 10 ** 7 - 1))


def _end_to_end_id(rng: random.Random, context: Context) -> str:
    return f"E2E-{_days_before(rng, context, 10):%Y%m%d}-{random_digits(rng, 6)}"


# Document types whose rows are batches of payments: a row holds no code of one card payment (sheet reading of round 4: one card
# authorisation code for each settlement batch of 475 operations).
BATCH_DOCUMENTS = frozenset({"payments_settlement_report"})


def _is_one_payment(context: Context) -> bool:
    """False in a document about batches of payments (BATCH_DOCUMENTS): the code of one payment does not stand there."""
    return context.document_type not in BATCH_DOCUMENTS


def _payment_intent(rng: random.Random, context: Context) -> str:
    return "pi_3" + token(rng, string.ascii_letters + DIGITS, rng.choice((15, 23)))


def _folio_fiscal(rng: random.Random, context: Context) -> str:
    return uuid4(rng).upper()


RF_CREDITOR_REFERENCE = _shape("{yyyy}INV#####", "{yyyy}%#######", "INV%######", "%###########", "%#######")


def _rf_reference(rng: random.Random, context: Context) -> str:
    """ISO 11649: RF, two check digits (mod 97-10 like an IBAN) and the reference of the creditor."""
    reference = RF_CREDITOR_REFERENCE(rng, context)
    text = f"RF{98 - _mod97(reference + 'RF00'):02d}{reference}"
    return rng.choice((text, text, in_groups(text, 4)))


def _structured_communication(rng: random.Random, context: Context) -> str:
    body = random_digits(rng, 10)
    marks = rng.choice(("+++", "+++", "+++", "***"))
    return marks + "/".join(cut(f"{body}{int(body) % 97 or 97:02d}", (3, 4, 5))) + marks


def _qr_reference(rng: random.Random, context: Context) -> str:
    """26 digits and the check digit of the recursive modulo 10 rule."""
    body, carry = random_digits(rng, 26), 0
    for digit in body:
        carry = QR_TABLE[(carry + int(digit)) % 10]
    reference = f"{body}{-carry % 10}"
    return rng.choice((" ".join(cut(reference, (2, 5, 5, 5, 5, 5))), " ".join(cut(reference, (2, 5, 5, 5, 5, 5))), reference))


def _s10(services: Sequence[str]) -> Builder:
    """UPU S10: service letters, eight digits, a check digit and the country of the sending post."""

    def build(rng: random.Random, context: Context) -> str:
        body = random_digits(rng, 8)
        check = 11 - weighted(body, (8, 6, 4, 2, 3, 5, 9, 7)) % 11
        return f"{rng.choice(services)}{body}{S10_CHECK_DIGITS.get(check, check)}{_iso(context)}"

    return build


def _eticket(rng: random.Random, context: Context) -> str:
    """The accounting code of an airline and the 10 digits of the ticket: with a hyphen, with a space or unbroken. The 13 digits never
    pass the check of a card number (the Luhn digit): a detector of card numbers takes such a string under every name, and 1 of 10
    random numbers passed."""
    code, serial = rng.choice(AIRLINE_CODES), random_digits(rng, 10)
    while luhn_digit(code + serial[:-1]) == serial[-1]:
        serial = random_digits(rng, 10)
    return rng.choice(("-", "-", " ", "")).join((code, serial))


def _ticket_code(rng: random.Random, context: Context) -> str:
    return token(rng, CLEAR, 8)


def _outside(*document_types: str) -> Callable[[Context], bool]:
    """A test for Form.fits: the sheet is of none of these document types (a hotel confirmation holds no booking of a train)."""
    return lambda context: context.document_type not in document_types


def _booking_reference(rng: random.Random, context: Context) -> str:
    return token(rng, rng.choice((CLEAR, CLEAR_LETTERS)), 6)


def _meeting_digits(rng: random.Random, context: Context) -> str:
    sizes = rng.choice(((3, 3, 3), (3, 3, 4), (3, 4, 4)))
    return rng.choice((" ", " ", " ", "", "-")).join(cut(_fill(rng, "%" + "#" * (sum(sizes) - 1)), sizes))


def _meeting_letters(rng: random.Random, context: Context) -> str:
    return "-".join(token(rng, LOWER, size) for size in (3, 4, 3))


def _file_number_de(rng: random.Random, context: Context) -> str:
    return f"{rng.choice(('I', 'II', 'III', 'IV', 'V', 'VI'))} {rng.choice('ABCDE')} {rng.randint(1, 9)} - {rng.randint(1, 9999)}/{context.today.year % 100:02d}"


def _birth_act_fr(rng: random.Random, context: Context) -> str:
    return str(rng.randint(1, 4999))


# Document type -> the kind of civil record whose number it holds, where that is not the record of a birth (review of build round 5:
# 5 of 26 numbers stood under the cue of another record, "Acte de naissance n°" on a marriage certificate, and every German number
# was one of the register of births). The words of a cue that name each kind; the letter of the German register of each kind, from
# memory (Geburtenregister, Eheregister, Sterberegister; decision D43).
RECORD_KINDS = {"public_marriage_certificate": "marriage", "public_death_certificate": "death", "legal_inheritance_certificate": "death"}
RECORD_KIND_WORDS = {"birth": re.compile(r"naissance|birth|geburt|nascita|nascimento|nacimiento", re.IGNORECASE),
                     "marriage": re.compile(r"mariage|marriage|heirat|eheregister|matrimonio|casamento", re.IGNORECASE),
                     "death": re.compile(r"décès|death|sterbe|morte|óbito|defunción", re.IGNORECASE)}
DE_REGISTER_LETTERS = {"birth": "G", "marriage": "E", "death": "S"}
if not set(RECORD_KINDS) <= {document.id for document in taxonomy.DOCUMENT_TYPES if "civil_registry_record_number" in document.entity_types}:
    raise ValueError("RECORD_KINDS names a document type that lists no number of a civil record")


def _record_kind(context: Context) -> str:
    return RECORD_KINDS.get(context.document_type, "birth")


def _names_the_record(context: Context, cue: str) -> bool:
    """False for a cue that names another kind of civil record than the one of the document (Form.keeps)."""
    return not any(words.search(cue) for kind, words in RECORD_KIND_WORDS.items() if kind != _record_kind(context))


def _civil_register_de(rng: random.Random, context: Context) -> str:
    """The letter of the register, the serial and the year of the event: the birth of the person, a marriage of the adult person, a
    death in the year of the document or the year before."""
    kind, birth_year = _record_kind(context), context.person.birth.year
    if kind == "marriage" and birth_year + ADULT > context.today.year:
        raise Unfit("civil_registry_record_number: the person is too young for the record of a marriage")
    if kind == "marriage":
        year = rng.randint(birth_year + ADULT, context.today.year)
    else:
        year = birth_year if kind == "birth" else context.today.year - rng.randint(0, 1)
    return f"{DE_REGISTER_LETTERS[kind]} {rng.randint(1, 4999)}/{year}"


def _birth_act_it(rng: random.Random, context: Context) -> str:
    return f"{rng.randint(1, 999)}, parte {rng.choice(('I', 'I', 'II'))}, serie {rng.choice('AAB')}"


def _mpan(rng: random.Random, context: Context) -> str:
    """Distributor (10 to 23), ten digits and the check digit."""
    body = f"{rng.randint(10, 23)}{random_digits(rng, 10)}"
    number = f"{body}{weighted(body, MPAN_WEIGHTS) % 11 % 10}"
    return rng.choice((" ".join(cut(number, (2, 4, 4, 3))), " ".join(cut(number, (2, 4, 4, 3))), number))


def _meter_de(rng: random.Random, context: Context) -> str:
    return f"1{rng.choice(METER_MAKERS_DE)}{random_digits(rng, 10)}"


def _ups_tracking(rng: random.Random, context: Context) -> str:
    """1Z, the shipper (6), the service (2), the package (7) and a check digit; a letter counts as (its ASCII code - 63) mod 10."""
    body = token(rng, ALNUM, 6) + rng.choice(UPS_SERVICES) + random_digits(rng, 7)
    values = [int(char) if char.isdigit() else (ord(char) - 63) % 10 for char in body]
    return f"1Z{body}{-(sum(values[0::2]) + 2 * sum(values[1::2])) % 10}"


def _bpay_reference(rng: random.Random, context: Context) -> str:
    """Six to twelve digits. The biller chooses the rule of the last digit; here it is the Luhn digit."""
    body = _fill(rng, "%" + "#" * rng.randint(4, 10))
    return body + luhn_digit(body)


def _court_year(rng: random.Random, context: Context) -> int:
    """The year in which a case was filed: up to 5 years before the document."""
    return context.today.year - rng.randint(0, 5)


def _court_case_us(rng: random.Random, context: Context) -> str:
    """Office, year, case type and serial; some courts add the initials of the judge."""
    case = f"{rng.randint(1, 9)}:{_court_year(rng, context) % 100:02d}-{rng.choice(US_CASE_TYPES)}-{rng.randint(1, 9999):05d}"
    return case + rng.choice(("", "", f"-{token(rng, UPPER, rng.randint(2, 3))}"))


def _court_case_de(rng: random.Random, context: Context) -> str:
    return f"{rng.randint(1, 60)} {rng.choice(DE_REGISTER_SIGNS)} {rng.randint(1, 2999)}/{_court_year(rng, context) % 100:02d}"


# The courts of the European Union (curia.europa.eu, "Case names and citations": https://curia.europa.eu/site/jcms/d2_5132/en/): a case
# has the serial of its year, a slash and the 2-digit year; from 1989 on the letter of the court and a hyphen stand in front (C for the
# Court of Justice, T for the General Court). The texts of the Court write the non-breaking hyphen, other texts the plain one.
EU_COURT_SINCE = 1989
EU_HYPHENS = ("\u2011", "\u2011", "\u2011", "-")
# The document types whose own case is a case of the EU courts: an opinion or a judgment of a higher court, and the rows that were cut
# from one. Review of gate G3: with every document of the domains legal and media, 51 of 61 court numbers of 1,500 sheets had a form
# of the EU courts ("Case reference 197/73" on a British summons, "R.G. C‑137/22" in an Italian text), 38 of 38 in the six countries
# of EU law without a verified national form. Every other document has the national form of its country, or no court number.
# Batch 5, item S7: the own number never has the form of the years before 1989 ("106/77"). Until then the rows cut from a judgment
# could hold it, and in pilot 5 it read wrong on 8 of 15 such sheets (5 unclear, 2 ok): its year, 1954 to 1988, had no link to the
# date of the sheet, and a row sheet is never old. A citation keeps the old numbers (_eu_citation).
EU_COURT_DOCUMENTS = frozenset({"legal_case_law_opinion", "legal_citation_rows"})
if not EU_COURT_DOCUMENTS <= {document.id for document in taxonomy.DOCUMENT_TYPES if "court_case_number" in document.entity_types}:
    raise ValueError("EU_COURT_DOCUMENTS names a document type that does not list court_case_number")
PT_COURT_CODES = ("T8LSB", "T8PRT", "T8CBR", "T8BRG", "T8FAR", "T8STB", "T8VIS", "T8AVR", "T9LSB", "YRLSB")  # from memory (decision D43)
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")


# The cases that the EU courts took in a year: (the years before this one, the highest serial of a case, the highest serial of the ECLI
# code of a decision). The Court had a few dozen cases a year in the 1960s and a few hundred in the 1980s (the opinions name 26/62
# with EU:C:1963:1 and 106/77 with EU:C:1978:49); the bounds are from memory (decision D43). Review of gate G3: "583/57" and
# "EU:C:1960:915" stood in the citations.
EU_SERIALS = ((1970, 60, 90), (1990, 200, 460), (9999, 620, 999))


def _eu_serials(year: int) -> tuple[int, int]:
    """The highest serial of a case that was filed in this year and of the ECLI code of a decision of this year (EU_SERIALS)."""
    return next((case, code) for before, case, code in EU_SERIALS if year < before)


def _eu_number(rng: random.Random, court: str, year: int) -> str:
    """The number of a case that was filed at a court of the European Union in this year."""
    serial = f"{rng.randint(1, _eu_serials(year)[0])}/{year % 100:02d}"
    return serial if year < EU_COURT_SINCE else f"{court}{rng.choice(EU_HYPHENS)}{serial}"


def _eu_case(court: str) -> Builder:
    return lambda rng, context: _eu_number(rng, court, _court_year(rng, context))


def _since(year: int) -> Callable[[Context], bool]:
    """A test for Form.fits: the document has a date in this year or later."""
    return lambda context: context.today.year >= year


def _pt_process(rng: random.Random, year: int) -> str:
    """Portugal: serial, 2-digit year, a check digit and the code of the court (the ECLI page of Portugal on e-justice.europa.eu shows
    ECLI:PT:TRC:2017:198.15.3GCACB.C1: the number 198/15.3GCACB.C1 with dots)."""
    return f"{rng.randint(1, 4999)}/{year % 100:02d}.{rng.randint(0, 9)}{rng.choice(PT_COURT_CODES)}"


def _court_case_pt(rng: random.Random, context: Context) -> str:
    return _pt_process(rng, _court_year(rng, context)) + rng.choice(("", "", "", ".L1", ".P1", ".C1"))


def _court_case_mx(rng: random.Random, context: Context) -> str:
    """Mexico: serial and year; some courts add the number of their desk in Roman numerals (an order of the Suprema Corte cites the
    amparo "591/2022-VII"; its search form asks "Expediente / Año": https://www2.scjn.gob.mx/ConsultaTematica/PaginasPub/TematicaPub.aspx)."""
    return f"{rng.randint(1, 2999)}/{_court_year(rng, context)}" + rng.choice(("", "", f"-{rng.choice(ROMAN)}"))


# ---------- citations of court decisions (decision D40, J1 to J6) ----------

CITED = "case_citation"  # the entity type of the case number inside a citation
CITATION_FROM = 1960  # the oldest year of a cited decision
ECLI_SINCE = 2014  # the courts print the ECLI code in their citations from about this year on (from memory)
CITATION_STYLE = "citation"  # one way of writing: the words of a citation differ from value to value
PERSON_PARTY_SHARE, INITIALS_SHARE, TWO_PARTIES_SHARE, OTHERS_SHARE, GENERAL_COURT_SHARE = 0.5, 0.2, 0.2, 0.2, 0.2
FILED_BEFORE = (1, 3)  # a case was filed this many years before its decision (review of gate G3: 1 of 4 was decided in the year of its filing)
NATIONAL_YEARS = 20  # a text cites the decisions of a supreme court of the last years
# The first year of the decisions that a text cites with the ECLI code of a national court, where the court has such codes only
# from a year on. The Bundesgerichtshof gives them from 2016 on (the ECLI page of Germany on e-justice.europa.eu, as the review of
# gate G3 read it). The Portuguese court codes of the form T8LSB are those of the court map of 2014 (from memory, decision D43):
# a case with such a code was filed in 2014 or later, so its decision is of 2017 or later (FILED_BEFORE).
NATIONAL_SINCE = {"DE": 2016, "PT": 2017}
# The initial of a party whose name the court does not give ("Z."): no letter that a language of the project writes with a full stop
# as an abbreviation (M., S., N., D., P., V., R., L.), because every occurrence of the piece gets the label.
PARTY_INITIALS = "KQWXYZ"
LEGAL_FORM_END = re.compile(r",? (?:Ltd|Limited|plc|LLP|LLC|Inc|GmbH(?: & Co\. KG)?|AG|KG|SE|e\. ?V|SAS?|S\.A\.S?|SARL|S\.r\.l|S\.p\.A|S\.L(?:\.U)?|Ltda|Lda|S\.A)\.?$")
NO_PARTY_NAME = re.compile(r"\b(?:Dr|Prof|Dott|Avv|Me|Maître|Mag|Dra)\b|[,()]")  # the name of a person with a title is PERSON_NAME; a comma would break the citation
# Language -> how a text cites a decision of the EU courts, the word between two parties and the words for "and Others" (read in the
# opinions of the Court of Justice in the six languages).
# Italian elides the article in front of a day that starts with a vowel: "dell’8 settembre 2009", "dell’11 dicembre 2013" (so do
# the opinions of the Court); the article stays outside the piece of the date.
EU_CITATIONS = {
    "en": ("judgment of {date}, {parties}, {number}, {ecli}, paragraph {paragraph}", " and ", " and Others"),
    "fr": ("arrêt du {date}, {parties} ({number}, {ecli}, point {paragraph})", " et ", " e.a."),
    "es": ("sentencia de {date}, {parties} ({number}, {ecli}, apartado {paragraph})", " y ", " y otros"),
    "de": ("Urteil vom {date}, {parties} ({number}, {ecli}, Rn. {paragraph})", " und ", " u. a."),
    "it": ("sentenza del {date}, {parties}, {number}, {ecli}, punto {paragraph}", " e ", " e a."),
    "pt": ("Acórdão de {date}, {parties} ({number}, {ecli}, {sign} {paragraph})", " e ", " e o."),
}
# Language -> the ways in which its texts write the sign of a number before a paragraph ({sign} in EU_CITATIONS), and their
# weights. Portuguese: "n.°" in the texts of the Court of Justice; "n.o" in the text layer of EUR-Lex, which gives the raised o
# as a letter (review of gate G3: 36 times in the Portuguese texts of the mapa test set; every citation of the sheets had
# "n.°"); "n.º" with the ordinal sign. The weights are a choice (decision D43): no count of the three forms was made.
NUMBER_SIGNS = {"pt": (("n.°", "n.o", "n.º"), (5, 3, 2))}
# The chambers of the French Cour de cassation with the letters of their ECLI codes (e-justice.europa.eu shows ECLI:FR:CCASS:2013:CR00710
# for the criminal chamber; the other letters are from memory) and the range of the second group of the number of an appeal: 80 to 87
# for a criminal appeal (review of gate G3: 9 of 9 numbers found on the web, 22-80.654, 21-83.820, 25-80.688), 10 to 26 for the others.
FR_CIVIL_APPEALS, FR_CRIMINAL_APPEALS = (10, 26), (80, 87)
FR_CHAMBERS = (("1re civ.", "C1", FR_CIVIL_APPEALS), ("2e civ.", "C2", FR_CIVIL_APPEALS), ("3e civ.", "C3", FR_CIVIL_APPEALS), ("com.", "CO", FR_CIVIL_APPEALS),
               ("soc.", "SO", FR_CIVIL_APPEALS), ("crim.", "CR", FR_CRIMINAL_APPEALS))
ITALIAN_ELISION = {8, 11}  # the days of a month in front of which Italian writes "dell’"
CITATION_LABELS = {
    "en": ("Case cited", "Case law cited", "Authority cited", "Decision cited"),
    "fr": ("Jurisprudence citée", "Décision citée", "Arrêt cité"),
    "es": ("Jurisprudencia citada", "Sentencia citada", "Resolución citada"),
    "de": ("Zitierte Entscheidung", "Zitierte Rechtsprechung", "Angeführte Entscheidung"),
    "it": ("Giurisprudenza citata", "Sentenza citata", "Decisione citata"),
    "pt": ("Jurisprudência citada", "Acórdão citado", "Decisão citada"),
}


def _decision_date(context: Context, day: datetime.date) -> str:
    """The day of a decision with the month in words, as the citations of the language write it."""
    lang = context.lang
    number = contact.FIRST_DAY.get(lang, "1") if day.day == 1 else day.day
    return f"{contact.DAY_AND_MONTH[lang].format(day=number, month=contact.MONTHS[lang][day.month - 1])}{contact.YEAR_JOIN.get(lang, ' ')}{day.year}"


def _decision_day(rng: random.Random, context: Context, first: datetime.date) -> datetime.date:
    """The day of a cited decision: from `first` to the day of the document. Every year is as likely as another: about 3 of 10 cited
    decisions of the EU courts (from CITATION_FROM on) have a year before 1980, a date of long ago that is no birth date (decision
    D40, E1)."""
    return first + datetime.timedelta(days=rng.randint(0, (context.today - first).days))


@functools.cache
def _cited_organisations(companies: tuple[str, ...]) -> tuple[str, ...]:
    """The organisations of a company pool as a citation names them: without the legal form, and none with the name of a titled person."""
    names = (LEGAL_FORM_END.sub("", name) for name in companies if not NO_PARTY_NAME.search(name))
    return tuple(dict.fromkeys(name for name in names if len(name) >= taxonomy.MIN_FREE_MATCH_LENGTH))


def _party(rng: random.Random, context: Context, taken: Sequence[str]) -> tuple[str, str]:
    """One party of a cited case, with the entity type of its piece: a person (the surname alone, or an initial) or an organisation.
    Never the surname of the person of the sheet, a short surname or a name that the citation already holds."""
    if rng.random() >= PERSON_PARTY_SHARE:
        return rng.choice([name for name in _cited_organisations(tuple(context.pools["company"])) if name not in taken]), "company_name"
    if rng.random() < INITIALS_SHARE:
        return rng.choice([f"{letter}." for letter in PARTY_INITIALS if f"{letter}." not in taken]), "person_initials"
    surnames = [name for name in context.pools["surname"]
                if name != context.person.family and name not in taken and len(name) >= taxonomy.MIN_FREE_MATCH_LENGTH]
    return rng.choice(surnames), "person_family_name"


def _segments(form: str, fields: dict[str, list[tuple[str, str]]]) -> Split:
    """A citation from its form: the words of the form, and the segments of each {field} (Split)."""
    parts = re.split(r"\{(\w+)\}", form)
    return Split([segment for index, part in enumerate(parts) for segment in (fields[part] if index % 2 else [(part, "")]) if segment[0]])


def _eu_citation(rng: random.Random, context: Context) -> Split:
    """A decision of a court of the European Union, in the form of the language of the document: one party, two parties (two pieces)
    or one party "and Others" (the words stay outside the piece). A language with several ways to write the sign of a number
    (NUMBER_SIGNS) gets one of them before the paragraph."""
    form, joins, others = EU_CITATIONS[context.lang]
    day = _decision_day(rng, context, datetime.date(CITATION_FROM, 1, 1))
    if context.lang == "it" and day.day in ITALIAN_ELISION:
        form = form.replace("del {date}", "dell’{date}")
    filed = day.year - rng.randint(*FILED_BEFORE)
    court = "T" if filed >= EU_COURT_SINCE and rng.random() < GENERAL_COURT_SHARE else "C"
    parties, draw = [_party(rng, context, ())], rng.random()
    if draw < TWO_PARTIES_SHARE:
        parties += [(joins, ""), _party(rng, context, (parties[0][0],))]
    elif draw < TWO_PARTIES_SHARE + OTHERS_SHARE:
        parties.append((others, ""))
    ecli = f"EU:{court}:{day.year}:{rng.randint(1, _eu_serials(day.year)[1])}"  # the texts of the Court write the code without "ECLI:"
    sign = {"sign": [(rng.choices(*NUMBER_SIGNS[context.lang])[0], "")]} if context.lang in NUMBER_SIGNS else {}
    return _segments(form, {"date": [(_decision_date(context, day), "date_event")], "parties": parties, "number": [(_eu_number(rng, court, filed), CITED)],
                            "ecli": [(ecli, "")], "paragraph": [(str(rng.randint(1, 140)), "")], **sign})


def _national_citation(rng: random.Random, context: Context, form: str, number: Callable[[int], str], ecli: Callable[[datetime.date, str, int], str]) -> Split:
    """A decision of a supreme court of the last NATIONAL_YEARS years, and not before the court had ECLI codes (NATIONAL_SINCE):
    `number` makes the case number from the year in which the case was filed, `ecli` the ECLI code from the day of the decision,
    that number and that year."""
    first = max(context.today - datetime.timedelta(days=365 * NATIONAL_YEARS), datetime.date(NATIONAL_SINCE.get(context.country, CITATION_FROM), 1, 1))
    day = _decision_day(rng, context, first)
    filed = day.year - rng.randint(*FILED_BEFORE)
    case = number(filed)
    return _segments(form, {"date": [(_decision_date(context, day), "date_event")], "number": [(case, CITED)], "ecli": [(ecli(day, case, filed), "")],
                            "paragraph": [(str(rng.randint(1, 60)), "")]})


def _citation_de(rng: random.Random, context: Context) -> Split:
    """Bundesgerichtshof: the senate, the register sign ZR, the serial and the year. The ECLI code holds the day, the kind of decision
    (U: Urteil) and the number without spaces (the ECLI page of Germany on e-justice.europa.eu, search extract)."""
    senate, serial = rng.choice(ROMAN), rng.randint(1, 420)
    return _national_citation(rng, context, "BGH, Urteil vom {date} – {number}, {ecli}, Rn. {paragraph}", lambda filed: f"{senate} ZR {serial}/{filed % 100:02d}",
                              lambda day, case, filed: f"ECLI:DE:BGH:{day.year}:{day:%d%m%y}U{senate}ZR{serial}.{filed % 100:02d}.0")


def _citation_fr(rng: random.Random, context: Context) -> Split:
    """Cour de cassation: the number of the appeal (2-digit year, a hyphen, 2 digits, a dot, 3 digits) and the ECLI code of the chamber."""
    chamber, letters, appeals = rng.choice(FR_CHAMBERS)
    return _national_citation(rng, context, f"Cass. {chamber}, {{date}}, pourvoi n° {{number}}, {{ecli}}",
                              lambda filed: f"{filed % 100:02d}-{rng.randint(*appeals)}.{rng.randint(0, 999):03d}",
                              lambda day, case, filed: f"ECLI:FR:CCASS:{day.year}:{letters}{rng.randint(1, 1999):05d}")


def _citation_es(rng: random.Random, context: Context) -> Split:
    """Tribunal Supremo: the number of the appeal and its year; the serial of the ECLI code is the one of the ROJ of the decision."""
    return _national_citation(rng, context, "STS de {date}, recurso n.º {number}, {ecli}", lambda filed: f"{rng.randint(1, 6999)}/{filed}",
                              lambda day, case, filed: f"ECLI:ES:TS:{day.year}:{rng.randint(1, 5999)}")


def _citation_pt(rng: random.Random, context: Context) -> Split:
    """Supremo Tribunal de Justiça: the number of the case with the letters of the appeal courts; its ECLI code holds the number with dots."""
    return _national_citation(rng, context, "acórdão do STJ de {date}, processo n.º {number}, {ecli}",
                              lambda filed: f"{_pt_process(rng, filed)}.{rng.choice(('L1', 'P1', 'C1', 'E1', 'G1'))}.S1",
                              lambda day, case, filed: f"ECLI:PT:STJ:{day.year}:{case.replace('/', '.')}")


def eu_citation_format(lang: str) -> str:
    """The taxonomy format of a citation of the EU courts in the texts of a language: it names the countries of EU law of that language."""
    countries = ", ".join(country for country in taxonomy.LANGUAGE_COUNTRIES[lang] if country in taxonomy.EU_LAW_COUNTRIES)
    return f"EU court ({countries})"


def _citation(build: Builder, weight: float = 1.0, since: int = ECLI_SINCE) -> Form:
    """The form of a citation: a document with a date in the year `since` or later holds it (the first year of the ECLI codes of the
    court: no document cites a decision that is not yet given)."""
    return Form(build, weight=weight, labels=CITATION_LABELS, fits=_since(since), style=CITATION_STYLE)


def _cnj_case(rng: random.Random, context: Context) -> str:
    """Serial (7), check digits (2), year, branch of justice, court and court of origin (4). The check digits are 98 - (the other digits and '00') mod 97."""
    branch, courts = rng.choice(BR_JUSTICE_BRANCHES)
    serial, year, court, origin = random_digits(rng, 7), context.today.year - rng.randint(0, 12), f"{rng.randint(1, courts):02d}", random_digits(rng, 4)
    return f"{serial}-{98 - int(f'{serial}{year}{branch}{court}{origin}00') % 97:02d}.{year}.{branch}.{court}.{origin}"


def _radicado(separator: str) -> Builder:
    """A builder of radicados: municipality, corporation, speciality, office, year, serial and appeal, joined by the separator."""

    def build(rng: random.Random, context: Context) -> str:
        court = (rng.choice(CO_MUNICIPALITIES), rng.choice(CO_CORPORATIONS), rng.choice(CO_SPECIALITIES), f"{rng.randint(1, 60):03d}")
        return separator.join((*court, str(context.today.year - rng.randint(0, 8)), f"{rng.randint(1, 1500):05d}", rng.choice(("00", "00", "00", "01", "02"))))

    return build


def _local_tax_number(rng: random.Random, context: Context) -> str:
    """The department (01 to 95, not 20) and ten digits. The letter key that follows on a tax notice is not written."""
    department = rng.choice([number for number in range(1, 96) if number != 20])
    return f"{department:02d}{random_digits(rng, 10)}"


def _ean_supply_point(rng: random.Random, context: Context) -> str:
    """The prefix of the Belgian grid operators (54144 and 8 or 9), eleven digits and the GS1 check digit: weights 3, 1, 3, ... from the right."""
    body = "54144" + rng.choice("89") + random_digits(rng, 11)
    return body + str(-sum(int(digit) * (3 if index % 2 == 0 else 1) for index, digit in enumerate(reversed(body))) % 10)


def _cups(rng: random.Random) -> str:
    """ES, the distributor (4), twelve digits and two control letters: the number mod 529, written in base 23 with the letters of the DNI."""
    number = rng.choice(CUPS_DISTRIBUTORS) + random_digits(rng, 12)
    rest = int(number) % 529
    return f"ES{number}{CUPS_LETTERS[rest // 23]}{CUPS_LETTERS[rest % 23]}"


def _cups_unbroken(rng: random.Random, context: Context) -> str:
    return _cups(rng)


def _cups_spaced(rng: random.Random, context: Context) -> str:
    return " ".join(cut(_cups(rng), (2, 4, 4, 4, 4, 2)))


def _cups_with_border_point(rng: random.Random, context: Context) -> str:
    return _cups(rng) + rng.choice(DIGITS) + rng.choice("FPRCXYZ")


def _pod(rng: random.Random, context: Context) -> str:
    return f"IT{rng.choice(POD_DISTRIBUTORS)}E{random_digits(rng, 8)}"


def _malo(rng: random.Random, context: Context) -> str:
    """Ten digits, the first not 0, and the check digit: the digits in odd positions plus twice those in even positions, up to the next multiple of 10."""
    body = _fill(rng, "%#########")
    return body + str(-(sum(map(int, body[0::2])) + 2 * sum(map(int, body[1::2]))) % 10)


def _nmi(rng: random.Random, context: Context) -> str:
    return rng.choice(NMI_FIRST_DIGITS) + random_digits(rng, 9)


def _nmi_with_checksum(rng: random.Random, context: Context) -> str:
    """The checksum: the ASCII value of each character, doubled for the last one and for each second one before it; the sum of the digits of these values."""
    nmi = _nmi(rng, context)
    values = "".join(str(ord(char) * (2 if index % 2 == 0 else 1)) for index, char in enumerate(reversed(nmi)))
    return nmi + str(-sum(map(int, values)) % 10)


def _messpunkt(rng: random.Random, context: Context) -> str:
    """CH, the 11-digit identifier of the grid operator and the number of the metering point, filled with zeros to 20 characters."""
    return "CH" + _fill(rng, "%##########") + str(rng.randint(10 ** 4, 10 ** 10 - 1)).zfill(20)


def _catastro_letter(part: str) -> str:
    """A control letter of the Spanish cadastral reference over 11 characters; a letter counts as its position in the alphabet with Ñ."""
    values = (int(char) if char.isdigit() else CATASTRO_ALPHABET.index(char) + 1 for char in part)
    return CATASTRO_CONTROL[sum(value * weight for value, weight in zip(values, CATASTRO_WEIGHTS, strict=True)) % 23]


def _referencia_catastral(rng: random.Random, context: Context) -> str:
    """Parcel (7 digits), map sheet (2 letters, 4 digits, a letter), unit (4 digits) and two control letters, each over one of the first two parts and the unit."""
    parcel, sheet, unit = random_digits(rng, 7), _fill(rng, "@@####@"), f"{rng.randint(1, 250):04d}"
    return rng.choice((" ", " ", "")).join((parcel, sheet, unit, _catastro_letter(parcel + unit) + _catastro_letter(sheet + unit)))


def _egrid(rng: random.Random, context: Context) -> str:
    body = random_digits(rng, 10)
    return f"CH{body}{97 - int(body) % 97:02d}"


def _microchip(rng: random.Random, context: Context) -> str:
    """The ISO 3166 number of the country or a maker code (900 to 998; 999 is a test code), and twelve digits."""
    return rng.choice((ISO_NUMBERS[_iso(context)], str(rng.randint(900, 998)))) + random_digits(rng, 12)


# ---------- masked identifiers: the visible part is cut from the value of the sheet ----------

DIAL_CODES = {"US": "1", "CA": "1", "GB": "44", "IE": "353", "AU": "61", "FR": "33", "BE": "32", "CH": "41", "ES": "34", "MX": "52", "AR": "54", "CO": "57",
              "DE": "49", "AT": "43", "IT": "39", "PT": "351", "BR": "55"}  # by ISO code
PHONE_MASKS = ("+{code} *** *** {last4}", "+{code} ****** {last2}", "******{last4}")
PHONE_MASKS_IN_PAIRS = ("+{code} {first} ** ** ** {last2}", "0{first} ** ** ** {last2}")  # FR, BE, CH_FR write phone numbers in pairs of digits
PHONE_MASKS_NORTH_AMERICA = ("***-***-{last4}", "(***) ***-{last4}")
PAIRED_PHONE_KEYS = ("FR", "BE", "CH_FR")
NORTH_AMERICA_KEYS = ("US", "CA", "QC")
EMAIL_TYPES = ("email_address_personal", "email_address_work")


def _digits_of(text: str) -> str:
    return "".join(char for char in text if char.isdigit())


def _sheet_pan(rng: random.Random, context: Context) -> str:
    """The digits of the card of the sheet. A sheet without a card number shows the last digits of a card that it does not hold."""
    made = context.values.get("payment_card_number")
    return _digits_of(made.value) if made else _pan(rng, VISA + MASTERCARD, 16)


def _card_masked(rng: random.Random, context: Context) -> str:
    mask, last = rng.choice("**•") * 4, _sheet_pan(rng, context)[-4:]
    return rng.choice((f"{mask} {mask} {mask} {last}", f"{mask} {mask} {mask} {last}", f"{mask} {last}", f"{mask}{last}"))


def _card_last_four(rng: random.Random, context: Context) -> str:
    return _sheet_pan(rng, context)[-4:]


def _card_x_form(rng: random.Random, context: Context) -> str:
    mask, last = rng.choice(("XXXX", "XXXX", "xxxx")), _sheet_pan(rng, context)[-4:]
    return rng.choice(("-", "-", " ", "")).join((mask, mask, mask, last))


def _card_first_six_last_four(rng: random.Random, context: Context) -> str:
    pan = _sheet_pan(rng, context)
    return pan[:6] + rng.choice("**X") * (len(pan) - 10) + pan[-4:]


def _masked_iban(rng: random.Random, context: Context) -> str:
    """The IBAN of the sheet, or else a new IBAN of the country, with only its first and last four characters. An account that the sheet writes in
    its national form gives the end: an IBAN ends in the account number (BR: in the account number, the account type and the owner digit)."""
    iso, account = _iso(context), _sheet_account(context)
    iban = account if _is_iban(iso, account) else _iban(rng, iso)
    if account and iban != account:
        iban = iban[:-4] + (account[-2:].replace("X", "0") + iban[-2:] if iso == "BR" else account[-4:])
    hidden = iban[:4] + rng.choice("**X") * (len(iban) - 8) + iban[-4:]
    return rng.choice((in_groups(hidden, 4), in_groups(hidden, 4), hidden))


def _masked_ssn(rng: random.Random, context: Context) -> str:
    made = context.values.get("us_ssn")
    last = _digits_of(made.value)[-4:] if made else random_digits(rng, 4)
    return rng.choice(("***-**-", "***-**-", "XXX-XX-")) + last


def _masked_cpf(rng: random.Random, context: Context) -> str:
    """The six digits in the middle of the CPF, as public registers print it."""
    made = context.values.get("br_cpf")
    middle = _digits_of(made.value)[3:9] if made else random_digits(rng, 6)
    return f"***.{middle[:3]}.{middle[3:]}-**"


def _masked_phone(rng: random.Random, context: Context) -> str:
    """A phone number of which only the country code and the last digits show, in the grouping of the country."""
    code = DIAL_CODES[_iso(context)]
    made = context.values.get(f"phone_{_iso(context).lower()}")
    number = re.split(r"[A-Za-z]", made.value)[0] if made else ""  # without an extension that follows a word (x204, ext. 204)
    national = _digits_of(number).removeprefix(code).removeprefix("0") if made else _fill(rng, "%########")
    masks = PHONE_MASKS + (PHONE_MASKS_IN_PAIRS if context.country in PAIRED_PHONE_KEYS else ()) + (PHONE_MASKS_NORTH_AMERICA if context.country in NORTH_AMERICA_KEYS else ())
    return rng.choice(masks).format(code=code, first=national[0], last4=national[-4:], last2=national[-2:])


def _mailbox(rng: random.Random, context: Context) -> tuple[str, str]:
    """Local part and domain of the e-mail address of the sheet, or else of an address made from the name of the person."""
    made = next((context.values[entity_type_id] for entity_type_id in EMAIL_TYPES if entity_type_id in context.values), None)
    if made:
        # contact.py registers its makers when it is imported: the import stands here so that the order of makers.MAKERS stays as it is
        from .contact import written_address

        local, _, domain = written_address(made.value, context.lang).rpartition("@")  # the sheet can say the address in words (D40 P2)
        return local, domain
    return rng.choice(_handles(context.person)), rng.choice(context.pools["email_domain"])


def _masked_email(rng: random.Random, context: Context) -> str:
    local, domain = _mailbox(rng, context)
    return f"{local[0]}{'*' * rng.randint(3, 5)}@{domain}"


def _masked_email_ends(rng: random.Random, context: Context) -> str:
    local, domain = _mailbox(rng, context)
    return f"{local[0]}{rng.choice(('…', '…', '...'))}{local[-1]}@{domain}"


def _masked_name(rng: random.Random, context: Context) -> str:
    """The first letter of the given name and of the family name, each with stars: three, or one per hidden letter."""
    fixed = rng.random() < 0.5
    return " ".join(name[0] + "*" * (3 if fixed else max(1, len(name) - 1)) for name in (context.person.given, context.person.family))


# ---------- cue phrases: name -> language -> the words that carry a placed or short value in a sentence ----------

PHRASES: dict[str, dict[str, tuple[str, ...]]] = {
    "security_code": {
        "en": ("the security code", "CVV", "the CVC", "the card security code"),
        "fr": ("le cryptogramme", "le code de sécurité", "CVV", "le cryptogramme visuel"),
        "es": ("el código de seguridad", "el CVV", "con CVC"),
        "de": ("die Prüfziffer", "der CVC-Code", "die Kartenprüfnummer"),
        "it": ("il codice di sicurezza", "il CVV", "con CVC"),
        "pt": ("o código de segurança", "o CVV", "com CVC"),
    },
    "amex_code": {
        "en": ("the CID", "the four-digit security code", "CID"),
        "fr": ("le CID", "le cryptogramme à quatre chiffres", "CID"),
        "es": ("el CID", "el código de seguridad de cuatro dígitos", "CID"),
        "de": ("die CID", "die vierstellige Kartenprüfnummer", "CID"),
        "it": ("il CID", "il codice di sicurezza a quattro cifre", "CID"),
        "pt": ("o CID", "o código de segurança de quatro dígitos", "CID"),
    },
    "expiry": {
        "en": ("exp", "expiry", "valid thru", "expiry date"),
        "fr": ("expire fin", "date d'expiration", "validité"),
        "es": ("caducidad", "vencimiento", "con fecha de caducidad", "válida hasta"),
        "de": ("gültig bis", "Ablaufdatum", "mit Ablaufdatum"),
        "it": ("scadenza", "con scadenza", "valida fino al"),
        "pt": ("validade", "com validade", "válido até"),
    },
    "participant": {
        "en": ("participant", "subject", "respondent"),
        "fr": ("le participant", "le sujet", "le code participant"),
        "es": ("participante", "el sujeto", "el código de participante"),
        "de": ("Proband", "Teilnehmer", "der Probandencode"),
        "it": ("il soggetto", "partecipante", "il codice partecipante"),
        "pt": ("participante", "o sujeito", "o código do participante"),
    },
    "card_masked": {
        "en": ("card", "the card", "card number"),
        "fr": ("la carte", "carte", "la carte bancaire"),
        "es": ("la tarjeta", "tarjeta", "la tarjeta número"),
        "de": ("die Karte", "Karte", "die Kartennummer"),
        "it": ("la carta", "carta", "la carta numero"),
        "pt": ("o cartão", "cartão", "o cartão número"),
    },
    "card_ending": {
        "en": ("card ending in", "the card ending", "last four digits", "ending in"),
        "fr": ("la carte se terminant par", "se terminant par", "carte finissant par"),
        "es": ("la tarjeta terminada en", "terminada en", "tarjeta acabada en"),
        "de": ("die Karte mit den Endziffern", "endet auf", "Karte mit Endziffern"),
        "it": ("la carta che termina con", "che termina con", "carta con finale"),
        "pt": ("o cartão com final", "cartão terminado em", "final"),
    },
    "registry_act": {"fr": ("l'acte n°", "acte de naissance n°", "l'acte de naissance numéro", "acte de mariage n°", "l'acte de mariage numéro", "acte de décès n°",
                            "l'acte de décès numéro")},
    "legajo": {"es": ("el legajo", "legajo n.º", "el número de legajo")},
    "exam_candidate": {
        "en": ("candidate", "candidate number", "candidate no."),
        "fr": ("le candidat n°", "numéro de candidat", "le numéro de candidat"),
        "es": ("el candidato n.º", "número de candidato", "el número de candidato"),
        "de": ("die Kandidatennummer", "Prüfungsnummer", "mit der Prüflingsnummer"),
        "it": ("il candidato n.", "numero candidato", "il numero di candidato"),
        "pt": ("o candidato n.º", "número de candidato", "o número de candidato"),
    },
    "bank_clearing": {"fr": ("le numéro de clearing", "IID", "le clearing bancaire"), "de": ("die BC-Nr.", "IID", "die Clearing-Nummer")},
}


# ---------- field labels of the formats that are a number with a name of its own (see the module text) ----------

def _every(*labels: str) -> Labels:
    """Labels that the documents of every language write in the same words (names of products and of keys)."""
    return dict.fromkeys(LANGUAGES, labels)


def _chain_labels(name: str, ticker: str) -> Labels:
    """The labels of an address on one blockchain."""
    return {"en": (f"{name} address", f"{ticker} address", f"{ticker} wallet address"), "fr": (f"Adresse {name}", f"Adresse {ticker}"),
            "es": (f"Dirección {name}", f"Dirección {ticker}"), "de": (f"{name}-Adresse", f"{ticker}-Adresse"),
            "it": (f"Indirizzo {name}", f"Indirizzo {ticker}"), "pt": (f"Endereço {name}", f"Endereço {ticker}")}


def _track_labels(number: int) -> Labels:
    return {"en": (f"Track {number}", f"Track {number} data"), "fr": (f"Piste {number}", f"Track {number}"), "es": (f"Pista {number}", f"Track {number}"),
            "de": (f"Spur {number}", f"Track {number}"), "it": (f"Traccia {number}", f"Track {number}"), "pt": (f"Trilha {number}", f"Track {number}")}


USER_ID_LABELS = {
    "en": ("User ID", "Account ID", "user_id", "account_id", "uid"), "fr": ("ID utilisateur", "Identifiant du compte", "user_id", "account_id"),
    "es": ("ID de usuario", "ID de cuenta", "user_id", "account_id"), "de": ("Benutzer-ID", "Konto-ID", "Nutzer-ID", "user_id", "account_id"),
    "it": ("ID utente", "ID account", "user_id", "account_id"), "pt": ("ID da conta", "Identificador da conta", "user_id", "account_id"),
}
PLATFORM_CUSTOMER_LABELS = {
    "en": ("Customer ID", "Customer", "customer_id"), "fr": ("ID client", "Customer ID", "customer_id"), "es": ("ID de cliente", "Customer ID", "customer_id"),
    "de": ("Kunden-ID", "Customer ID", "customer_id"), "it": ("ID cliente", "Customer ID", "customer_id"), "pt": ("ID do cliente", "Customer ID", "customer_id"),
}
RECORD_REFERENCE_LABELS = {
    "en": ("Reference number", "Record ID", "Reference no.", "Record reference", "Your reference"),
    "fr": ("Numéro de référence", "N° de référence", "Référence du dossier", "ID du dossier"),
    "es": ("Número de referencia", "N.º de referencia", "Referencia del expediente", "ID de registro"),
    "de": ("Referenznummer", "Referenz-Nr.", "Datensatz-ID", "Ihre Referenz"),
    "it": ("Numero di riferimento", "N. di riferimento", "Riferimento pratica", "ID della pratica"),
    "pt": ("Número de referência", "N.º de referência", "Referência do registo", "ID do registo"),
}
# the fields and the paths of a UUID or a hash-like id of a person: each one names the person (rule M08)
PERSON_ID_LABELS = {
    "en": ("User ID", "Member ID", "Customer ID", "user_id", "member_id", "customer_id"),
    "fr": ("ID utilisateur", "ID membre", "ID client", "user_id", "member_id", "customer_id"),
    "es": ("ID de usuario", "ID de miembro", "ID de cliente", "user_id", "member_id", "customer_id"),
    "de": ("Benutzer-ID", "Mitglieds-ID", "Kunden-ID", "user_id", "member_id", "customer_id"),
    "it": ("ID utente", "ID membro", "ID cliente", "user_id", "member_id", "customer_id"),
    "pt": ("ID do utilizador", "ID de membro", "ID do cliente", "user_id", "member_id", "customer_id"),
}
# The field of a file as a text quotes it. A bare "user_id: ..." is the line of a form, which no running text holds (the sheet builder
# takes no such carrier there), so the field stands with its quotes.
PERSON_ID_SYNTAX = ('"user_id": "{}"', '"userId": "{}"', '"member_id": "{}"', '"customer_id": "{}"', 'user_id="{}"', 'customer_id="{}"')
PERSON_PATH_SYNTAX = ("/users/{}", "/members/{}", "/customers/{}", "/api/v1/users/{}", "/api/v2/customers/{}")
DISCORD_LABELS = {"en": ("Discord user ID", "Discord ID"), "fr": ("ID Discord", "Identifiant Discord"), "es": ("ID de Discord", "ID de usuario de Discord"),
                  "de": ("Discord-ID", "Discord-Nutzer-ID"), "it": ("ID Discord", "ID utente Discord"), "pt": ("ID do Discord", "ID de utilizador do Discord")}
SLACK_LABELS = {"en": ("Slack member ID", "Member ID", "Slack ID"), "fr": ("ID de membre Slack", "ID Slack"), "es": ("ID de miembro de Slack", "ID de Slack"),
                "de": ("Slack-Mitglieds-ID", "Slack-ID"), "it": ("ID membro Slack", "ID Slack"), "pt": ("ID de membro do Slack", "ID do Slack")}
SKYPE_LABELS = {"en": ("Skype ID", "Skype name"), "fr": ("ID Skype", "Identifiant Skype"), "es": ("ID de Skype", "Nombre de Skype"),
                "de": ("Skype-ID", "Skype-Name"), "it": ("ID Skype", "Nome Skype"), "pt": ("ID do Skype", "Nome Skype")}
FRIEND_CODE_LABELS = {"en": ("Friend code", "Switch friend code"), "fr": ("Code ami", "Code ami Switch"), "es": ("Código de amigo", "Código de amigo de Switch"),
                      "de": ("Freundescode", "Switch-Freundescode"), "it": ("Codice amico", "Codice amico Switch"), "pt": ("Código de amigo", "Código de amigo da Switch")}
AWS_ACCOUNT_LABELS = {
    "en": ("AWS account ID", "Account ID", "AWS account number"), "fr": ("ID de compte AWS", "Identifiant du compte AWS"),
    "es": ("ID de cuenta de AWS", "ID de la cuenta AWS"),
    "de": ("AWS-Konto-ID", "AWS-Kontonummer"), "it": ("ID account AWS", "ID dell'account AWS"), "pt": ("ID da conta AWS", "ID de conta da AWS"),
}
FREQUENT_FLYER_LABELS = {
    "en": ("Frequent flyer number", "Frequent flyer no.", "FF", "Mileage account number"),
    "fr": ("Numéro de voyageur fréquent", "N° grand voyageur", "Numéro de carte de fidélité aérienne"),
    "es": ("Número de viajero frecuente", "N.º de viajero frecuente", "Número de pasajero frecuente"),
    "de": ("Vielfliegernummer", "Meilenkonto-Nr.", "Vielflieger-Nr."),
    "it": ("Numero frequent flyer", "Codice frequent flyer", "Numero programma fedeltà"),
    "pt": ("Número de passageiro frequente", "N.º de passageiro frequente", "Número do programa de milhas"),
}
LOYALTY_CARD_LABELS = {
    "en": ("Loyalty card number", "Rewards number", "Loyalty no.", "Rewards card number"),
    "fr": ("Numéro de carte de fidélité", "N° de carte de fidélité", "N° de fidélité", "Carte de fidélité n°"),
    "es": ("Número de tarjeta de fidelidad", "N.º de tarjeta de cliente", "Tarjeta de fidelización", "Número de tarjeta de puntos"),
    "de": ("Kundenkartennummer", "Kundenkarte", "Kundenkarten-Nr.", "Bonuskartennummer"),
    "it": ("Numero carta fedeltà", "Carta fedeltà", "Codice carta fedeltà", "N. carta fedeltà"),
    "pt": ("Cartão cliente", "N.º do cartão de cliente", "Cartão de fidelização", "Número do cartão fidelidade"),
}
CLUB_MEMBER_LABELS = {
    "en": ("Membership number", "Member no.", "Membership no.", "Member number"), "fr": ("Numéro d'adhérent", "N° d'adhérent", "Numéro de membre", "N° de membre"),
    "es": ("Número de socio", "N.º de socio", "Nº de socio", "Número de asociado"), "de": ("Mitgliedsnummer", "Mitgliedsnr.", "Mitglieds-Nr."),
    "it": ("Numero socio", "Numero tessera", "Tessera n.", "Codice socio"), "pt": ("Número de sócio", "N.º de sócio", "N.º de associado", "Número do associado"),
}
LIBRARY_CARD_LABELS = {
    "en": ("Library card number", "Library card no.", "Borrower number"), "fr": ("Numéro de carte de bibliothèque", "N° de lecteur", "Numéro d'abonné de la bibliothèque"),
    "es": ("Número de carnet de biblioteca", "N.º de carnet de biblioteca", "Número de lector"),
    "de": ("Bibliotheksausweis-Nr.", "Bibliotheksausweisnummer", "Lesernummer", "Benutzernummer der Bibliothek"),
    "it": ("Numero tessera biblioteca", "Tessera della biblioteca n.", "Codice utente biblioteca"),
    "pt": ("N.º de leitor", "Número de leitor", "Número do cartão da biblioteca"),
}
GREEN_CARD_LABELS = {
    "en": ("Green card number", "Green Card no.", "International motor insurance card no."), "fr": ("Numéro de carte verte", "Carte verte n°", "N° de carte verte"),
    "es": ("Número de carta verde", "Carta verde n.º", "N.º de carta verde"), "de": ("Grüne-Karte-Nummer", "Nummer der Grünen Karte", "Grüne Karte Nr."),
    "it": ("Numero carta verde", "Carta verde n.", "N. carta verde"), "pt": ("Carta Verde n.º", "Número da Carta Verde", "N.º da Carta Verde"),
}
FINGERPRINT_LABELS = {
    "en": ("Fingerprint template", "Fingerprint template ID", "Biometric template ID", "Fingerprint ID"),
    "fr": ("Gabarit d'empreinte digitale", "Identifiant du gabarit biométrique", "Empreinte digitale", "ID du gabarit"),
    "es": ("Plantilla de huella dactilar", "ID de plantilla biométrica", "Huella dactilar", "Identificador biométrico"),
    "de": ("Fingerabdruck-Vorlage", "Fingerabdruck-ID", "Biometrische Vorlage", "Template-ID"),
    "it": ("Template impronta digitale", "ID template biometrico", "Impronta digitale", "Codice impronta digitale"),
    "pt": ("Modelo de impressão digital", "ID do modelo biométrico", "Impressão digital", "Identificador biométrico"),
}
TEMPLATE_HASH_LABELS = {
    "en": ("Face template hash", "Biometric template hash"), "fr": ("Hachage du gabarit facial", "Empreinte du gabarit biométrique"),
    "es": ("Hash de la plantilla facial", "Hash de la plantilla biométrica"), "de": ("Hash der Gesichtsvorlage", "Hash der biometrischen Vorlage"),
    "it": ("Hash del template facciale", "Hash del template biometrico"), "pt": ("Hash do modelo facial", "Hash do modelo biométrico"),
}
VOICEPRINT_LABELS = {
    "en": ("Voiceprint ID", "Voiceprint", "Voice profile ID"), "fr": ("Empreinte vocale", "Identifiant d'empreinte vocale", "ID d'empreinte vocale"),
    "es": ("Huella de voz", "ID de huella de voz", "Identificador de huella vocal"), "de": ("Stimmprofil-ID", "Stimmabdruck-ID", "Stimmprofil"),
    "it": ("Impronta vocale", "ID impronta vocale", "Codice impronta vocale"), "pt": ("Impressão vocal", "ID de impressão vocal", "Identificador de voz"),
}
DNA_PROFILE_LABELS = {"en": ("DNA profile", "DNA profile (STR)", "STR profile"), "fr": ("Profil ADN", "Profil génétique", "Profil ADN (STR)"),
                      "es": ("Perfil de ADN", "Perfil genético", "Perfil de ADN (STR)"), "de": ("DNA-Profil", "DNA-Identifizierungsmuster", "STR-Profil"),
                      "it": ("Profilo DNA", "Profilo genetico", "Profilo del DNA (STR)"), "pt": ("Perfil de ADN", "Perfil genético", "Perfil de DNA")}
AFIS_LABELS = {
    "en": ("AFIS number", "AFIS no.", "Fingerprint file number", "Fingerprint record no."),
    "fr": ("Numéro AFIS", "N° AFIS", "Numéro de fiche dactyloscopique", "N° du fichier d'empreintes"),
    "es": ("Número AFIS", "N.º AFIS", "Número de ficha dactilar", "N.º de reseña dactilar"),
    "de": ("AFIS-Nummer", "AFIS-Nr.", "Fingerabdruck-Aktennummer", "Nummer des Fingerabdruckblatts"),
    "it": ("Numero AFIS", "N. AFIS", "Numero della scheda dattiloscopica", "Codice AFIS"),
    "pt": ("Número AFIS", "N.º AFIS", "Número da ficha datiloscópica", "N.º do registo de impressões digitais"),
}
VOICE_ENROLMENT_LABELS = {
    "en": ("Voiceprint enrolment ID", "Voice enrolment ID", "Voice ID enrolment no."),
    "fr": ("Identifiant d'enrôlement vocal", "ID d'enrôlement vocal", "N° d'enrôlement vocal"),
    "es": ("ID de registro de voz", "Identificador de registro vocal", "N.º de registro de voz"),
    "de": ("Stimmregistrierungs-ID", "Sprachbiometrie-ID", "Stimmregistrierungsnummer"),
    "it": ("ID di registrazione vocale", "Codice di registrazione vocale", "N. registrazione vocale"),
    "pt": ("ID de registo de voz", "Identificador de registo vocal", "N.º de registo de voz"),
}
BIOMETRIC_ENROLMENT_LABELS = {
    "en": ("Iris enrolment no.", "Iris enrolment ID", "Palm enrolment ID", "Biometric enrolment ID"),
    "fr": ("N° d'enrôlement de l'iris", "ID d'enrôlement biométrique", "Identifiant d'enrôlement palmaire", "Numéro d'enrôlement biométrique"),
    "es": ("N.º de registro del iris", "ID de registro biométrico", "Identificador de registro palmar", "Número de registro biométrico"),
    "de": ("Iris-Registrierungsnummer", "Biometrie-Registrierungs-ID", "Handvenen-Registrierungs-ID", "Biometrische Registrierungsnummer"),
    "it": ("N. registrazione dell'iride", "ID di registrazione biometrica", "ID registrazione palmare", "Numero di registrazione biometrica"),
    "pt": ("N.º de registo da íris", "ID de registo biométrico", "Identificador de registo palmar", "Número de registo biométrico"),
}
# the field names of a short encoded template: each one names the template, so that the field shows the class of the string
ENCODED_TEMPLATE_LABELS = {
    "en": ("Iris template", "Fingerprint template", "Palm template", "Voice template", "iris_template", "fingerprint_template", "palm_template", "voice_template"),
    "fr": ("Gabarit de l'iris", "Gabarit d'empreinte digitale", "Gabarit palmaire", "Gabarit vocal", "iris_template", "fingerprint_template"),
    "es": ("Plantilla del iris", "Plantilla de huella dactilar", "Plantilla palmar", "Plantilla de voz", "iris_template", "fingerprint_template"),
    "de": ("Iris-Vorlage", "Fingerabdruck-Vorlage", "Handflächen-Vorlage", "Stimmvorlage", "iris_template", "fingerprint_template"),
    "it": ("Template dell'iride", "Template dell'impronta digitale", "Template del palmo", "Template vocale", "iris_template", "fingerprint_template"),
    "pt": ("Modelo da íris", "Modelo de impressão digital", "Modelo da palma", "Modelo de voz", "iris_template", "fingerprint_template"),
}
ENCODED_TEMPLATE_SYNTAX = ('"iris_template": "{}"', '"fingerprint_template": "{}"', '"palm_template": "{}"', '"voice_template": "{}"', 'iris_template="{}"',
                           'fp_template="{}"')  # the field as a text quotes it (see PERSON_ID_SYNTAX)
EEG_LABELS = {"en": ("EEG recording ID", "EEG record", "Neural recording ID"), "fr": ("Enregistrement EEG", "ID d'enregistrement EEG", "Identifiant EEG"),
              "es": ("Registro EEG", "ID de registro EEG", "Identificador de EEG"), "de": ("EEG-Aufzeichnung", "EEG-Aufzeichnungs-ID", "EEG-ID"),
              "it": ("Registrazione EEG", "ID registrazione EEG", "Codice EEG"), "pt": ("Exame EEG", "ID do EEG", "ID de gravação EEG")}
STUDENT_LABELS = {
    "en": ("Student ID", "Student number", "Student no.", "Student ID number"), "fr": ("Numéro d'étudiant", "N° étudiant", "N° d'étudiant", "Matricule étudiant"),
    "es": ("Número de estudiante", "Código de estudiante", "Número de alumno", "N.º de estudiante"),
    "de": ("Matrikelnummer", "Studierendennummer", "Studentennummer", "Matrikel-Nr."), "it": ("Matricola studente", "Numero matricola", "Codice studente", "Matr."),
    "pt": ("Número de estudante", "N.º de estudante", "Número de aluno", "N.º de aluno"),
}
EXAM_CANDIDATE_LABELS = {
    "en": ("Candidate number", "Candidate no.", "Exam candidate number"), "fr": ("Numéro de candidat", "N° de candidat", "N° candidat"),
    "es": ("Número de candidato", "N.º de candidato", "Número de aspirante"), "de": ("Kandidatennummer", "Prüfungsnummer", "Prüflingsnummer"),
    "it": ("Numero candidato", "N. candidato", "Codice candidato"), "pt": ("Número de candidato", "N.º de candidato", "Número do candidato"),
}
AMEX_CODE_LABELS = {"en": ("CID", "Card ID", "4-digit security code"), "fr": ("CID", "Cryptogramme à 4 chiffres", "Code de sécurité"),
                    "es": ("CID", "Código de seguridad", "Código CID"), "de": ("CID", "Kartenprüfnummer", "Sicherheitscode"),
                    "it": ("CID", "Codice di sicurezza", "Codice CID"), "pt": ("CID", "Código de segurança", "Código CID")}
ENS_LABELS = {"en": ("ENS name", "ENS domain"), "fr": ("Nom ENS", "Domaine ENS"), "es": ("Nombre ENS", "Dominio ENS"), "de": ("ENS-Name", "ENS-Domain"),
              "it": ("Nome ENS", "Dominio ENS"), "pt": ("Nome ENS", "Domínio ENS")}
LIGHTNING_LABELS = {"en": ("Lightning address",), "fr": ("Adresse Lightning",), "es": ("Dirección Lightning",), "de": ("Lightning-Adresse",),
                    "it": ("Indirizzo Lightning",), "pt": ("Endereço Lightning",)}
CRYPTO_DOMAIN_LABELS = {"en": ("Crypto domain", "Unstoppable domain", "Wallet domain"), "fr": ("Domaine crypto", "Nom de domaine crypto"),
                        "es": ("Dominio cripto", "Dominio de la billetera"), "de": ("Krypto-Domain", "Wallet-Domain"), "it": ("Dominio crypto", "Dominio del wallet"),
                        "pt": ("Domínio cripto", "Domínio da carteira")}
LOAN_LABELS = {
    "en": ("Loan account number", "Loan number", "Mortgage account number", "Credit agreement number", "Loan account no."),
    "fr": ("Numéro de prêt", "N° de prêt", "Numéro de contrat de crédit", "Numéro du crédit immobilier", "Référence du prêt"),
    "es": ("Número de préstamo", "N.º de préstamo", "Número de hipoteca", "Número de contrato de crédito"),
    "de": ("Darlehensnummer", "Kreditkontonummer", "Kreditvertragsnummer", "Darlehenskonto-Nr."),
    "it": ("Numero del mutuo", "Numero del finanziamento", "Numero del contratto di credito", "N. prestito"),
    "pt": ("Número do empréstimo", "N.º do empréstimo", "Número do contrato de crédito", "Número do crédito habitação"),
}
ETICKET_LABELS = {
    "en": ("E-ticket number", "Electronic ticket number", "ETKT", "Airline ticket number", "e-Ticket no."),
    "fr": ("Numéro de billet électronique", "N° de billet électronique", "Numéro e-ticket", "ETKT", "Numéro de billet d'avion"),
    "es": ("Número de billete electrónico", "N.º de billete electrónico", "Número de e-ticket", "ETKT", "Número de boleto electrónico"),
    "de": ("E-Ticket-Nummer", "Flugscheinnummer", "ETKT", "Flugticketnummer"),
    "it": ("Numero del biglietto elettronico", "Numero e-ticket", "ETKT", "Numero biglietto aereo"),
    "pt": ("Número do bilhete eletrónico", "Número do e-ticket", "ETKT", "Número do bilhete de avião"),
}
RAIL_TICKET_LABELS = {
    "en": ("Rail ticket number", "Train ticket number", "Rail ticket no.", "Train ticket no."),
    "fr": ("Numéro de billet de train", "N° de billet de train", "Numéro du billet ferroviaire"),
    "es": ("Número de billete de tren", "N.º de billete de tren", "Número de boleto de tren"),
    "de": ("Fahrkartennummer", "Zugticket-Nummer", "Fahrschein-Nr.", "Bahnticket-Nummer"),
    "it": ("Numero del biglietto del treno", "N. biglietto ferroviario", "Numero biglietto treno"),
    "pt": ("Número do bilhete de comboio", "N.º do bilhete de comboio", "Número da passagem de trem"),
}
BUS_TICKET_LABELS = {
    "en": ("Bus ticket number", "Coach ticket number", "Bus ticket no."),
    "fr": ("Numéro de billet de car", "N° de billet de bus", "Numéro de billet d'autocar"),
    "es": ("Número de billete de autobús", "N.º de billete de autobús", "Número de boleto de autobús"),
    "de": ("Busticket-Nummer", "Fernbus-Ticketnummer", "Busfahrschein-Nr."),
    "it": ("Numero del biglietto dell'autobus", "N. biglietto autobus", "Numero biglietto pullman"),
    "pt": ("Número do bilhete de autocarro", "N.º do bilhete de autocarro", "Número da passagem de ônibus"),
}
TICKET_CODE_LABELS = {
    "en": ("Ticket code", "E-ticket code", "Mobile ticket code"), "fr": ("Code du billet", "Code e-billet", "Code du billet électronique"),
    "es": ("Código del billete", "Código del billete electrónico", "Código del boleto"), "de": ("Ticketcode", "Online-Ticket-Code", "Handyticket-Code"),
    "it": ("Codice biglietto", "Codice del biglietto elettronico", "Codice titolo di viaggio"),
    "pt": ("Código do bilhete", "Código do bilhete eletrónico", "Código da passagem"),
}
RAIL_BOOKING_LABELS = {
    "en": ("Rail booking reference", "Train booking reference", "Booking reference (rail)"),
    "fr": ("Référence dossier", "Référence du dossier voyage", "Référence de réservation train"),
    "es": ("Localizador del tren", "Localizador de la reserva de tren", "Referencia de reserva de tren"),
    "de": ("Bahn-Buchungscode", "Buchungscode der Zugfahrt", "Auftragsnummer der Bahnbuchung"),
    "it": ("Codice prenotazione treno", "PNR del treno", "Codice di prenotazione ferroviaria"),
    "pt": ("Referência da reserva de comboio", "Código de reserva do comboio", "Localizador da reserva de trem"),
}
HOTEL_CONFIRMATION_LABELS = {
    "en": ("Hotel confirmation number", "Confirmation number", "Reservation number", "Hotel booking number"),
    "fr": ("Numéro de confirmation", "Numéro de réservation", "N° de réservation de l'hôtel", "Numéro de confirmation de l'hôtel"),
    "es": ("Número de confirmación", "Número de reserva", "N.º de reserva del hotel", "Número de confirmación del hotel"),
    "de": ("Bestätigungsnummer", "Reservierungsnummer", "Hotel-Buchungsnummer", "Reservierungsnummer des Hotels"),
    "it": ("Numero di conferma", "Numero di prenotazione", "N. prenotazione hotel", "Numero di conferma dell'hotel"),
    "pt": ("Número de confirmação", "Número da reserva", "N.º da reserva do hotel", "Número de confirmação do hotel"),
}
RENTAL_BOOKING_LABELS = {
    "en": ("Rental confirmation number", "Rental reservation number", "Car rental booking number"),
    "fr": ("Numéro de réservation de location", "N° de réservation du véhicule", "Référence de location"),
    "es": ("Número de reserva de alquiler", "N.º de reserva del vehículo", "Referencia del alquiler"),
    "de": ("Mietwagen-Reservierungsnummer", "Reservierungsnummer der Anmietung", "Mietwagen-Buchungsnummer"),
    "it": ("Numero di prenotazione del noleggio", "N. prenotazione noleggio", "Riferimento del noleggio"),
    "pt": ("Número da reserva de aluguer", "N.º da reserva do veículo", "Referência do aluguer"),
}
ORDER_LABELS = {
    "en": ("Order number", "Order no.", "Order ID", "Order #"), "fr": ("N° de commande", "Numéro de commande", "Commande n°", "Référence de commande"),
    "es": ("N.º de pedido", "Número de pedido", "Pedido", "Nº de pedido"), "de": ("Bestellnummer", "Bestell-Nr.", "Auftragsnummer", "Bestellung Nr."),
    "it": ("Numero ordine", "N. ordine", "Ordine n.", "Numero d'ordine"), "pt": ("Número do pedido", "N.º da encomenda", "Número da encomenda", "Pedido n.º"),
}
INVOICE_LABELS = {
    "en": ("Invoice number", "Invoice no.", "Invoice #", "Invoice"), "fr": ("N° de facture", "Numéro de facture", "Facture n°", "Facture"),
    "es": ("Número de factura", "N.º de factura", "Factura n.º", "Factura"), "de": ("Rechnungsnummer", "Rechnungs-Nr.", "Rechnung Nr.", "Rechnungsnr."),
    "it": ("Numero fattura", "N. fattura", "Fattura n.", "Fattura"), "pt": ("Número da fatura", "N.º da fatura", "Fatura n.º", "Fatura"),
}
TICKET_LABELS = {
    "en": ("Ticket number", "Ticket no.", "Support ticket number", "Ticket", "Ticket ID"), "fr": ("N° de ticket", "Numéro de ticket", "Ticket n°", "Ticket"),
    "es": ("Número de ticket", "Nº de ticket", "N.º de incidencia", "Ticket"), "de": ("Ticketnummer", "Ticket-Nr.", "Vorgangsnummer", "Ticket"),
    "it": ("Numero ticket", "N. ticket", "Ticket n.", "Ticket"), "pt": ("Número do ticket", "N.º do ticket", "Número do chamado", "Ticket"),
}
AUTH_CODE_LABELS = {
    "en": ("Auth code", "Authorisation code", "Authorization code", "Approval code"), "fr": ("Code d'autorisation", "N° d'autorisation", "Numéro d'autorisation"),
    "es": ("Código de autorización", "N.º de autorización", "Número de autorización"), "de": ("Autorisierungscode", "Autorisierungsnummer", "Genehmigungsnummer"),
    "it": ("Codice autorizzazione", "Codice di autorizzazione", "N. autorizzazione"), "pt": ("Código de autorização", "N.º de autorização", "Número de autorização"),
}
END_TO_END_LABELS = {
    "en": ("End-to-end ID", "End-to-end reference", "E2E reference"), "fr": ("Référence de bout en bout", "Identifiant de bout en bout", "Référence end-to-end"),
    "es": ("Referencia de extremo a extremo", "Identificador end-to-end", "Referencia end-to-end"), "de": ("End-to-End-ID", "Ende-zu-Ende-Referenz", "End-to-End-Referenz"),
    "it": ("Identificativo end-to-end", "Riferimento end-to-end", "ID end-to-end"), "pt": ("Referência end-to-end", "Identificador end-to-end", "ID end-to-end"),
}
MTCN_LABELS = {
    "en": ("MTCN", "Money transfer control number", "Tracking number (MTCN)", "Transfer control number"),
    "fr": ("MTCN", "Numéro de contrôle du transfert", "Numéro de suivi (MTCN)", "Numéro de contrôle du transfert d'argent"),
    "es": ("MTCN", "Número de control de la transferencia", "Número de seguimiento (MTCN)", "Número de control del envío"),
    "de": ("MTCN", "Transfernummer (MTCN)", "Geldtransfer-Kontrollnummer", "Tracking-Nummer (MTCN)"),
    "it": ("MTCN", "Numero di controllo del trasferimento", "Codice MTCN", "Numero di tracciamento (MTCN)"),
    "pt": ("MTCN", "Referência da transferência (MTCN)", "Número de rastreio (MTCN)", "Código MTCN"),
}
SENDER_REFERENCE_LABELS = {
    "en": ("Sender's reference", "Sender reference", "Transaction reference number"), "fr": ("Référence de l'émetteur", "Référence de l'expéditeur"),
    "es": ("Referencia del remitente", "Referencia del ordenante"), "de": ("Referenz des Absenders", "Absenderreferenz"),
    "it": ("Riferimento del mittente", "Riferimento dell'ordinante"), "pt": ("Referência do remetente", "Referência do ordenante"),
}
PAYMENT_ID_LABELS = {
    "en": ("Payment ID", "Payment intent", "Payment intent ID", "Transaction ID"), "fr": ("ID de paiement", "Identifiant du paiement", "ID de transaction"),
    "es": ("ID de pago", "Identificador del pago", "ID de transacción"), "de": ("Zahlungs-ID", "Transaktions-ID", "Payment-ID"),
    "it": ("ID pagamento", "ID transazione", "Identificativo del pagamento"), "pt": ("ID do pagamento", "ID da transação", "Identificador do pagamento"),
}
RF_REFERENCE_LABELS = {
    "en": ("Payment reference", "Creditor reference", "RF reference", "Structured reference", "Reference"),
    "fr": ("Référence de paiement", "Référence structurée", "Référence créancier", "Référence RF"),
    "es": ("Referencia de pago", "Referencia estructurada", "Referencia del acreedor", "Referencia RF"),
    "de": ("Zahlungsreferenz", "Referenznummer", "Verwendungszweck", "Creditor Reference", "RF-Referenz"),
    "it": ("Riferimento pagamento", "Riferimento creditore", "Riferimento RF", "Causale"),
    "pt": ("Referência de pagamento", "Referência RF", "Referência do credor", "Referência estruturada"),
}
BENEFIT_LABELS = {
    "en": ("Claimant reference", "Claimant number", "Benefit claim number", "Claimant ref", "Benefit reference number"),
    "fr": ("Numéro de bénéficiaire", "N° de bénéficiaire", "Numéro de dossier de prestations", "Référence allocataire"),
    "es": ("Número de beneficiario", "Expediente de prestación", "Número de expediente de prestación", "N.º de beneficiario"),
    "de": ("Leistungsnummer", "Dossiernummer", "Klientennummer", "Aktenzeichen Leistungsakte"),
    "it": ("Numero pratica prestazione", "Codice pratica", "Numero domanda", "Protocollo domanda"),
    "pt": ("N.º de beneficiário", "Número do benefício", "Referência do requerente", "N.º do processo de prestação"),
}
CARD_ENDING_LABELS = {
    "en": ("Card ending in", "Last four digits", "Last 4 digits", "Card ending"),
    "fr": ("Carte se terminant par", "Quatre derniers chiffres", "Carte finissant par", "4 derniers chiffres"),
    "es": ("Tarjeta terminada en", "Últimos cuatro dígitos", "Tarjeta acabada en", "Últimos 4 dígitos"),
    "de": ("Karte endet auf", "Letzte vier Ziffern", "Kartenendziffern", "Letzte 4 Ziffern der Karte"),
    "it": ("Carta che termina con", "Ultime quattro cifre", "Carta con finale", "Ultime 4 cifre"),
    "pt": ("Cartão com final", "Últimos quatro dígitos", "Cartão terminado em", "Últimos 4 dígitos"),
}
MASKED_CARD_LABELS = {
    "en": ("Card", "Card number", "Payment card", "Masked card number"), "fr": ("Carte", "N° de carte", "Carte bancaire", "Numéro de carte masqué"),
    "es": ("Tarjeta", "N.º de tarjeta", "Número de tarjeta", "Número de tarjeta enmascarado"), "de": ("Karte", "Kartennummer", "Kreditkarte", "Kartennummer (maskiert)"),
    "it": ("Carta", "Numero carta", "Carta di pagamento", "Numero carta mascherato"), "pt": ("Cartão", "N.º do cartão", "Número do cartão", "Cartão de pagamento"),
}
MASKED_IBAN_LABELS = {"en": ("IBAN", "Masked IBAN", "Account (IBAN)", "IBAN (masked)"), "fr": ("IBAN", "IBAN masqué", "Compte (IBAN)"),
                      "es": ("IBAN", "IBAN enmascarado", "Cuenta (IBAN)"), "de": ("IBAN", "IBAN (maskiert)", "Konto (IBAN)"),
                      "it": ("IBAN", "IBAN mascherato", "Conto (IBAN)"), "pt": ("IBAN", "IBAN mascarado", "Conta (IBAN)")}
MASKED_PHONE_LABELS = {
    "en": ("Phone", "Phone number", "Mobile number", "Masked phone number"), "fr": ("Téléphone", "Numéro de téléphone", "N° de mobile", "Téléphone masqué"),
    "es": ("Teléfono", "Número de teléfono", "Móvil", "Teléfono enmascarado"), "de": ("Telefon", "Telefonnummer", "Mobilnummer", "Telefonnummer (maskiert)"),
    "it": ("Telefono", "Numero di telefono", "Cellulare", "Telefono mascherato"), "pt": ("Telefone", "Número de telefone", "Telefone mascarado"),
}
MASKED_EMAIL_LABELS = {
    "en": ("Email", "Sent to", "Email address", "Masked email"), "fr": ("E-mail", "Envoyé à", "Adresse e-mail", "E-mail masqué"),
    "es": ("Correo electrónico", "Enviado a", "Email", "Correo enmascarado"), "de": ("E-Mail", "Gesendet an", "E-Mail-Adresse", "E-Mail (maskiert)"),
    "it": ("E-mail", "Inviato a", "Indirizzo e-mail", "E-mail mascherata"), "pt": ("E-mail", "Enviado para", "Endereço de e-mail", "E-mail mascarado"),
}
MASKED_NAME_LABELS = {"en": ("Name", "Recipient", "Account holder", "Masked name"), "fr": ("Nom", "Destinataire", "Titulaire", "Nom masqué"),
                      "es": ("Nombre", "Destinatario", "Titular", "Nombre enmascarado"), "de": ("Name", "Empfänger", "Kontoinhaber", "Name (maskiert)"),
                      "it": ("Nome", "Destinatario", "Intestatario", "Nome mascherato"), "pt": ("Nome", "Destinatário", "Titular", "Nome mascarado")}
COMPANIES_HOUSE_LABELS = {"en": ("Company number", "Company No.", "Company registration number", "Registered number", "CRN")}
NMI_LABELS = {"en": ("NMI", "National Metering Identifier", "NMI number", "NMI no.")}
EGRID_LABELS = {"fr": ("E-GRID", "EGRID", "Numéro E-GRID", "N° E-GRID"), "de": ("E-GRID", "EGRID", "E-GRID-Nr.", "E-GRID-Nummer")}


# ---------- formats that must agree with another value of the sheet ----------

def _amex_on_sheet(context: Context) -> bool | None:
    """True if the card of the sheet is an American Express card (its code has 4 digits), False if it is another card, None when the sheet has no card."""
    made = context.values.get("payment_card_number")
    return None if made is None else re.fullmatch(r"3[47]\d{13}", _digits_of(made.value)) is not None


def _fits_amex(context: Context) -> bool:
    return _amex_on_sheet(context) is not False


def _fits_other_cards(context: Context) -> bool:
    return _amex_on_sheet(context) is not True


# ---------- the domains and the ages of the formats (Form.domains, Form.min_age) ----------

HIGHER_EDUCATION_AGE = 17  # a first-year student, as in _enrolment_year
TRANSPORT_DOMAINS = _at("travel", "logistics")  # a card of public transport; not public_admin: its one document with a member number is the record of a library
# The documents of rail and local transport, and of a flight: a BahnCard stands on a rail ticket, not on a flight e-ticket, and a frequent
# flyer number on no rail ticket (reading of the plan after round 3).
TRANSPORT_DOCUMENTS = frozenset({"travel_rail_ticket", "travel_transport_pass_application"})
FLIGHT_DOCUMENTS = frozenset({"travel_eticket", "travel_boarding_pass"})
ORDER_DOMAINS = _at("retail", "logistics", "payments", "support", "automotive", "pharmacy", "travel", "company_registry", "marketing", "it_helpdesk",
                    "workplace", "telecom", "utilities", "smart_home")
ENERGY_DOMAINS = _at("utilities", "real_estate", "smart_home")  # the account at an energy supplier
TICKET_DOMAINS = _at("support", "it_helpdesk", "software", "devops", "workplace", "telecom")  # a service desk
# A credit transfer between bank accounts: a wage, an invoice, a premium, a rent. Not the documents of a crypto exchange (their reference is
# the hash of the transaction) and not a tax file (measured in wide_pilot2: a SEPA end-to-end id in a crypto tax report).
TRANSFER_DOMAINS = _at("banking", "payments", "payroll", "investment", "company_registry", "utilities", "insurance", "real_estate")
CARD_SALE_DOMAINS = _at("payments", "retail", "support", "gaming", "gambling", "travel")  # a payment by card at a till or in a shop on the web
SOFTWARE_DOMAINS = frozenset({"software", "devops", "it_helpdesk", "workplace"})  # their documents name a ticket or an order, never an invoice
ACCESS_DOMAINS = _at("security", "it_helpdesk", "police", "smart_home", "workplace", "real_estate")  # the files of a door or badge system
DEED_DOMAINS = _at("real_estate", "banking", "tax", "public_admin", "investment")  # the deed of a notary: a sale, a loan, a will, a company
# The formats of order_invoice_ticket_number whose cue names a ticket of a service desk (TICKET_LABELS), and the document types that
# list a travel number with this type as its labelled neighbour (taxonomy.LABELLED_TWINS). Item M3 of batch 5: in pilot 5, 13 of 98
# sheets with such a pair had a ticket word as the cue of the neighbour ("Ticket-Nr." beside the number of a travel ticket). It
# reads as a TRAVEL_BOOKING_REFERENCE (masked) and the span is REFERENCE_NUMBER (not masked): 3 of the 10 accepted texts were wrong
# for sure. No ticket format fits such a document type; "order" and "invoice" serve the neighbour there. The rule is by document
# type: a maker sees the values of one person alone, and the order number can stand on the sheet before the travel number.
TICKET_FORMATS = ("ticket", "ITSM")
TRAVEL_TWIN_DOCUMENTS = frozenset(document.id for document in taxonomy.DOCUMENT_TYPES
                                  if any(taxonomy.LABELLED_TWINS.get(entity_type_id) == "order_invoice_ticket_number" for entity_type_id in document.entity_types))
_no_travel_twin = _outside(*TRAVEL_TWIN_DOCUMENTS)


# ---------- the formats: entity type id -> description of the taxonomy format -> Form ----------

FORMS: dict[str, dict[str, Form]] = {
    # VEHICLE_ID
    "plate_us": {
        "California": Form(_parts(("",), "%@@@###", letters="ABCDEFGHJKLMNPRSTUVWXYZ")),
        "New York, Texas": Form(_parts(("-", "-", " ", ""), "@@@", "####")),
        "with state": Form(_plate_us_with_state),
    },
    "plate_gb": {
        # a document with a date of long ago (wide_sheets, decision D40 E1) holds no plate of a later format
        "since 2001, area + age + 3 letters": Form(_plate_gb_current, weight=5, fits=_since(2002)),
        "older": Form(_plate_gb_older),
        "Northern Ireland": Form(_parts((" ", " ", ""), "@@Z", "%###", letters=GB_AREA_LETTERS)),
    },
    "plate_ie": {"year + period, county, number": Form(_plate_ie_current, weight=2, fits=_since(2013)), "before 2013": Form(_plate_ie_old, fits=_since(1987))},
    "plate_fr": {
        "SIV since 2009": Form(_parts(("-", "-", "-", " ", ""), "@@", "###", "@@", letters=FR_PLATE_LETTERS), weight=5),
        "old FNI form": Form(_plate_fr_old),
    },
    "plate_be": {"since 2010": Form(_plate_be_current, weight=3), "older": Form(_parts(("-", "-", " ", ""), "@@@", "###"))},
    "plate_ch": {"canton + up to 6 digits": Form(_plate_ch(100000, 999999)), "short": Form(_plate_ch(100, 99999))},
    "plate_es": {
        "since 2000, 4 digits + 3 consonants": Form(_parts((" ", " ", "", "-"), "####", "@@@", letters=ES_PLATE_LETTERS), weight=5),
        "old province form": Form(_plate_es_old),
    },
    "plate_ar": {"Mercosur since 2016": Form(_parts((" ", " ", ""), "@@", "###", "@@")), "1995-2016": Form(_parts((" ", " ", ""), "@@@", "###"))},
    "plate_co": {"cars": Form(_parts((" ", " ", "", "-"), "@@@", "###"), weight=3), "motorcycles": Form(_parts((" ", " ", ""), "@@@", "##@"))},
    "plate_de": {
        "district + letters + digits": Form(_plate_de(hyphen=True, electric=False), weight=5),
        "electric": Form(_plate_de(hyphen=True, electric=True)),
        "with space": Form(_plate_de(hyphen=False, electric=False), weight=3),
    },
    "plate_at": {"Vienna": Form(_plate_at_vienna), "district": Form(_plate_at_district, weight=2)},
    "plate_it": {
        "since 1994": Form(_parts((" ",), "@@", "###", "@@", letters=IT_PLATE_LETTERS)),
        "unbroken": Form(_parts(("",), "@@", "###", "@@", letters=IT_PLATE_LETTERS)),
    },
    "plate_pt": {"since 2020": Form(_parts(("-", "-", "-", " "), "@@", "##", "@@")), "2005-2020": Form(_parts(("-", "-", "-", " "), "##", "@@", "##"))},
    "plate_br": {"Mercosul since 2018": Form(_shape("@@@#@##")), "old": Form(_parts(("-", "-", "", " "), "@@@", "####"))},
    "vin": {
        "17 characters, North American check digit": Form(_vin(VIN_MAKERS_NORTH_AMERICA, checked=True)),
        "European maker (position 9 free)": Form(_vin(VIN_MAKERS_EUROPE, checked=False)),
    },
    "br_renavam": {"11 digits": Form(_renavam)},
    "aircraft_or_boat_registration": {
        "FR aircraft": Form(_shape("F-G@@@", "F-G@@@", "F-H@@@", "F-B@@@", "F-C@@@", "F-P@@@"),
                            labels={"fr": ("Immatriculation de l'aéronef", "Immatriculation de l'avion", "Immatriculation", "Marques d'immatriculation")}),
        "DE aircraft": Form(_shape("D-E@@@", "D-E@@@", "D-K@@@", "D-M@@@", "D-H@@@", "D-A@@@"),
                            labels={"de": ("Luftfahrzeugkennzeichen", "Flugzeugkennzeichen", "Kennzeichen", "Kennzeichen des Luftfahrzeugs")}),
        "US aircraft": Form(_aircraft_us, labels={"en": ("Tail number", "Aircraft registration", "N-number", "Registration")}),
    },
    "vehicle_document_number": {
        "GB V5C document reference number, 11 digits": Form(
            _shape("%##########"), labels={"en": ("V5C document reference number", "Document reference number", "V5C reference", "V5C number", "Logbook reference number")}),
    },
    # CUSTOMER_ID
    "customer_number": {
        "en": Form(_shape("@-#######", "@#######", "%######", "%#######", "CUST-######", "C-######")),
        "de": Form(_shape("%######", "%#####", "%#########")),
        "fr": Form(_shape("0#######", "%#######", "%########")),
        "it": Form(_shape("%#######", "0#######", "%########")),
        "es": Form(_shape("%######", "%#######", "0######")),
    },
    "account_or_user_id": {
        # an account on a platform needs the age of the platform; the reference of a record does not
        "plain": Form(_plain_user_id, weight=3, labels=USER_ID_LABELS, syntax=("user_id={}", "uid={}", "account_id={}", "userId={}", "user_id: {}"), min_age=ONLINE_AGE),
        "payment platform customer": Form(_platform_customer_id, labels=PLATFORM_CUSTOMER_LABELS, min_age=ONLINE_AGE,
                                          domains=_at("payments", "retail", "software", "support", "adtech", "gambling", "gaming", "nonprofit")),
        "identity provider": Form(_identity_provider_id, labels=_every("User ID", "Subject", "sub", "user_id"), min_age=ONLINE_AGE,
                                  domains=_at("software", "devops", "adtech", "support", "payments", "retail", "gaming", "gambling")),
        "Windows SID": Form(_windows_sid, labels=_every("SID", "Security identifier", "User SID", "objectSid"), min_age=ONLINE_AGE,
                            domains=_at("software", "devops", "it_helpdesk", "workplace")),
        "record reference of a person": Form(_record_reference, weight=2, labels=RECORD_REFERENCE_LABELS),
        "SteamID64, 17 digits": Form(_steam_id64, labels=_every("Steam ID", "SteamID64", "SteamID", "steam_id"), min_age=ONLINE_AGE,
                                     domains=_at("gaming", "gambling", "social", "support")),
        "Steam text form": Form(_steam_text_id, labels=_every("Steam ID", "SteamID", "steam_id"), min_age=ONLINE_AGE, domains=_at("gaming", "gambling", "social", "support")),
        "Discord user id, 18 digits": Form(_shape("%#################"), labels=DISCORD_LABELS, min_age=ONLINE_AGE,
                                           domains=_at("gaming", "gambling", "social", "software", "support")),
        "Slack member id in a mention": Form(_slack_member_id, labels=SLACK_LABELS, syntax=("<@{}>",), min_age=ONLINE_AGE,
                                             domains=_at("software", "devops", "support", "workplace", "recruitment", "it_helpdesk")),
        "Skype": Form(_skype_id, labels=SKYPE_LABELS, min_age=ONLINE_AGE, domains=_at("social", "recruitment", "support", "workplace")),
        "console friend code": Form(_shape("SW-####-####-####"), labels=FRIEND_CODE_LABELS, min_age=ONLINE_AGE, domains=_at("gaming", "social")),
        "AWS account id, 12 digits, in an ARN (the user name inside is USERNAME)": Form(_aws_account_id, labels=AWS_ACCOUNT_LABELS, syntax=AWS_ARNS, min_age=ONLINE_AGE,
                                                                                         domains=_at("software", "devops", "it_helpdesk")),
    },
    # The id of the record of a person as a UUID or a hash-like string (rule M08). A placed type: its value stands in "key: value" on a field
    # or cell layout and in the field or the path of its syntax on every other layout, so the field or the path always names the person.
    "account_or_user_id_uuid": {
        "UUID v4 in a field that names the person": Form(_alone(uuid4), weight=3, labels=PERSON_ID_LABELS, syntax=PERSON_ID_SYNTAX, min_age=ONLINE_AGE),
        "UUID v4 in a path that names the person": Form(_alone(uuid4), weight=2, labels=PERSON_ID_LABELS, syntax=PERSON_PATH_SYNTAX, min_age=ONLINE_AGE),
        "hash-like id of 24 or 32 hex characters in a field that names the person": Form(_hex_of(24, 32), labels=PERSON_ID_LABELS, syntax=PERSON_ID_SYNTAX,
                                                                                         min_age=ONLINE_AGE),
    },
    "membership_or_loyalty_number": {
        "frequent flyer": Form(_shape("%########", "%#########", "%##########", "%###########"), labels=FREQUENT_FLYER_LABELS, domains=_at("travel"),
                               documents=FLIGHT_DOCUMENTS),
        "loyalty card, 13 digits": Form(_loyalty_card, labels=LOYALTY_CARD_LABELS, domains=_at("retail", "marketing", "travel", "automotive", "support")),
        "club member": Form(_shape("00%###", "0%####", "%#####"), labels=CLUB_MEMBER_LABELS, domains=_at("community", "nonprofit", "automotive", "gaming", "education")),
        # only in the record of a library: a union form and the match sheet of a club ask for no reader number (reading of round 3)
        "library card": Form(_shape("2##########"), labels=LIBRARY_CARD_LABELS, domains=_at("public_admin", "education", "community", "nonprofit"),
                             documents=frozenset({"public_library_loan_record"})),
        "AR SUBE transport card, 16 digits": Form(_card_of_16("6061"), labels={"es": ("Número de tarjeta SUBE", "N.º de tarjeta SUBE", "Tarjeta SUBE", "SUBE")},
                                                  domains=TRANSPORT_DOMAINS, documents=TRANSPORT_DOCUMENTS),
        "GB Oyster card, 12 digits": Form(_shape("0###########"), labels={"en": ("Oyster card number", "Oyster card no.", "Oyster number", "Oyster card")},
                                          domains=TRANSPORT_DOMAINS, documents=TRANSPORT_DOCUMENTS),
        "DE BahnCard, 16 digits starting 7081": Form(_card_of_16("7081"), labels={"de": ("BahnCard-Nummer", "BahnCard-Nr.", "BahnCard", "BahnCard Nummer")},
                                                     domains=TRANSPORT_DOMAINS, documents=TRANSPORT_DOCUMENTS),
    },
    "insurance_policy_number": {
        "fr": Form(_parts((".", ".", ""), "%#", "###", "###")),
        "de": Form(_shape("%######-@", "%#######-@"),
                   labels={"de": ("Versicherungsschein-Nr.", "Versicherungsscheinnummer", "Policennummer", "Vertragsnummer", "Versicherungsnummer", "Polizzennummer")}),
        "es": Form(_shape("00######", "0#######", "%#######", "%########", "%#########")),
        "green card number": Form(_green_card_number, weight=0.3, labels=GREEN_CARD_LABELS, countries=GREEN_CARD_KEYS,
                                  domains=_at("insurance", "automotive", "travel", "police")),
    },
    "utility_or_telecom_account_number": {
        "contract account": Form(_shape("%###########", "3###########", "%##########", "%#########", "%########", "20########")),
        "fr": Form(_parts((" ", " ", ""), "%", "###", "###", "###")),
        "de": Form(_shape("%#########", "20########")),
        "it": Form(_shape("%########")),
        "MX CFE número de servicio, 12 digits": Form(
            _shape("%###########", "0%##########"), labels={"es": ("Número de servicio", "No. de servicio", "N.º de servicio CFE", "RPU")}, domains=ENERGY_DOMAINS),
        "GB British Gas customer number, 85 + 10 digits": Form(
            _shape("85##########"), labels={"en": ("Customer number", "British Gas customer number", "Customer reference number", "Customer no.")},
            domains=ENERGY_DOMAINS),
    },
    "biometric_template_reference": {
        # Review of gate G3: 28 of 78 template references of the access log of a door lock and 29 of 77 of the takeout of a platform
        # were voiceprint ids. A lock reads a finger or a face; a platform keeps a face template (the hash); a voice is enrolled
        # where a caller is checked, and a database of engineers or the report of an incident can hold any of the three.
        "template id": Form(_shape("FP-#####-@", "FP-######", "FT-#####-@"), labels=FINGERPRINT_LABELS, domains=_at("smart_home", "police", "devops")),
        "hash in a named field": Form(_template_hash, labels=TEMPLATE_HASH_LABELS, insert=True,
                                      syntax=("face_template_hash={}", "fingerprint_hash={}", "biometric_hash={}", "face_template_hash: {}")),
        "voiceprint id": Form(_shape("VP-{yyyy}-0#####", "VP-{yyyy}-######"), labels=VOICEPRINT_LABELS, domains=_at("police", "devops")),
        # not in the domain security: the badge log of a security team holds a fingerprint or a face template, never a DNA profile or a brain recording
        "forensic DNA profile (locus and alleles)": Form(_dna_profile, labels=DNA_PROFILE_LABELS,
                                                         domains=_at("police", "immigration", "health", "research") - {"security"}),
        "EEG or neural recording id": Form(_shape("EEG-{yyyy}-00###", "EEG-{yyyy}-0####"), labels=EEG_LABELS, domains=_at("health", "research") - {"security", "legal"}),
    },
    # The number of a biometric file: free shapes (taxonomy notes, D43). A fingerprint file is kept by the police, a border or a registry
    # office; a voice is enrolled for the phone login of a bank, an operator or an insurer; an iris or a palm for the gate of an airport,
    # a door or a clock. An immigration office keeps a fingerprint file (review of gate G3: 38 of 80 file numbers of an asylum interview
    # were iris or palm-vein ids).
    "biometric_enrolment_or_file_number": {
        "fingerprint file number": Form(_shape("{yyyy}/0#####", "{yyyy}/%#####", "AF-{yyyy}-0#####", "%########", "@@%#######"), labels=AFIS_LABELS,
                                        domains=_at("police", "immigration", "public_admin", "military")),
        "voiceprint enrolment id": Form(_shape("VE-########", "VE{yy}-%#####", "VP%########"), labels=VOICE_ENROLMENT_LABELS,
                                        domains=_at("banking", "payments", "telecom", "support", "insurance", "investment")),
        "iris or palm enrolment id": Form(_shape("IR-0######", "IR-%######", "PV-%######", "BE{yy}-%#####"), labels=BIOMETRIC_ENROLMENT_LABELS,
                                          domains=_at("travel", "workplace", "hr", "smart_home", "real_estate", "it_helpdesk", "health")),
    },
    # A short encoded template: placed, so the field that names the template always stands in front of the string. A writer copies a string
    # of up to 48 characters; code inserts a longer one.
    "biometric_template_encoded_short": {
        "base64 of 24 to 44 characters in a field that names the template": Form(
            _encoded_template(18, 24, 30, 32, 33), weight=2, labels=ENCODED_TEMPLATE_LABELS, syntax=ENCODED_TEMPLATE_SYNTAX, style="base64"),
        "base64 of 56 to 64 characters in a field that names the template": Form(
            _encoded_template(42, 45, 46, 48), labels=ENCODED_TEMPLATE_LABELS, syntax=ENCODED_TEMPLATE_SYNTAX, insert=True, style="base64"),
        "hex of 32 to 48 characters in a field that names the template": Form(
            _hex_of(32, 40, 48), weight=2, labels=ENCODED_TEMPLATE_LABELS, syntax=ENCODED_TEMPLATE_SYNTAX),
    },
    "study_participant_code": {
        "interview code": Form(_interview_code, phrases="participant"),
        "site-subject": Form(_shape("%###-###", "%###-0##"), phrases="participant"),
        "survey respondent": Form(_shape("R-######", "R-00####", "R######"), phrases="participant"),
    },
    "benefit_claimant_number": {
        "FR CAF numéro allocataire, 7 digits": Form(
            _shape("%######", "%######", "0######"), labels={"fr": ("Numéro allocataire", "N° allocataire", "N° d'allocataire CAF", "Numéro d'allocataire")},
            # the family benefits office: not the file of a care assessment or of a veteran
            domains=_at("public_admin", "nonprofit", "real_estate", "banking", "education", "tax")),
        "generic": Form(_shape("%#######", "%######", "%########", "@@%#####", "@%######"), labels=BENEFIT_LABELS),
    },
    "prisoner_or_booking_number": {"US federal register number, 5 digits - 3 digits": Form(_shape("#####-###"))},
    # EMPLOYEE_STUDENT_ID
    "employee_number": {
        "en": Form(_shape("EMP-######", "EMP######", "E######", "E-#####", "%#####")),
        "fr": Form(_shape("%#####", "0#####", "%######")),
        "de": Form(_shape("%####", "%#####", "0#####")),
        "it": Form(_shape("0#####", "%#####", "%####", "%######")),
        "AR": Form(_legajo, weight=5, phrases="legajo"),
        "pt": Form(_shape("%####", "%#####")),
    },
    "staff_badge_number": {
        "badge": Form(_shape("00####", "0#####", "%#####")),
        # what a badge reader stores: an onboarding sheet or a visitor log shows the printed badge number
        "facility:card form": Form(_facility_card, domains=ACCESS_DOMAINS),
        "card UID in hex": Form(_card_uid, domains=ACCESS_DOMAINS),
    },
    "student_number": {
        # a number of higher education: from the age of a first-year student (_enrolment_year); a pupil has an exam number or the Spanish NIA
        "university": Form(_shape("s#######", "S#######", "u#######", "z#######", "s######"), weight=2, labels=STUDENT_LABELS, min_age=HIGHER_EDUCATION_AGE),
        "DE/AT Matrikelnummer, 6-8 digits": Form(
            _shape("%#####", "%######", "%#######"), weight=2, labels={"de": ("Matrikelnummer", "Matrikel-Nr.", "Matr.-Nr.", "Matrikelnr.")},
            min_age=HIGHER_EDUCATION_AGE),
        "IT matricola": Form(_shape("%#####", "0#####"), weight=2, labels={"it": ("Matricola", "Matricola studente", "Numero matricola", "N. matricola")},
                             min_age=HIGHER_EDUCATION_AGE),
        "ES NIA": Form(_shape("100######"), weight=2, labels={"es": ("NIA", "Número de identificación del alumno", "NIA del estudiante")}),
        "BR RA": Form(_student_ra, weight=2, labels={"pt": ("RA", "Registro Acadêmico", "RA do aluno", "Registro Acadêmico (RA)")}, min_age=HIGHER_EDUCATION_AGE),
        "exam": Form(_exam_candidate, labels=EXAM_CANDIDATE_LABELS, phrases="exam_candidate"),
        "IE CAO number, 8 digits starting with the 2-digit year": Form(_cao_number, weight=2, labels={"en": ("CAO number", "CAO application number", "CAO no.")},
                                                                       min_age=HIGHER_EDUCATION_AGE - 1),
    },
    "gb_upn_uln": {
        "UPN, check letter + 12 digits": Form(_upn, labels={"en": ("UPN", "Unique Pupil Number", "Pupil number (UPN)")}),
        "ULN, 10 digits": Form(_uln, labels={"en": ("ULN", "Unique Learner Number", "Learner number")}, min_age=14),  # a learner gets it from the age of 14
    },
    "au_usi": {"10 letters and digits, never all digits": Form(_usi)},
    "us_dod_id": {"10 digits": Form(_shape("1#########"))},
    "ca_oen_pen": {
        "Ontario OEN, 9 digits (8 digits + check digit)": Form(
            _shape("%########"), labels={"en": ("OEN", "Ontario Education Number", "OEN number", "Student number (OEN)")}),
    },
    # BANK_ACCOUNT
    "bank_account_us": {
        "routing + account": Form(_account_us_with_routing, labels={"en": ("Routing and account number", "Routing/Account", "Routing & account no.", "ABA/Account")},
                                  pieces=(r"(\d{9})\D+(\d+)", ("us_aba_routing_number", "bank_account_us")), fits=_outside(*BANK_MESSAGES)),
        "labelled": Form(_account_us, labels={"en": ("Acct #", "Account number", "Bank account number", "Account no.", "Checking account number")}),
    },
    "bank_account_gb": {
        "sort code + account": Form(_account_gb, labels={"en": ("Sort code and account number", "Sort code / Account number", "Sort code & account no.", "Bank details")},
                                    fits=_outside(*BANK_MESSAGES)),
        "IBAN, 22 characters": Form(_iban_form("GB", IBAN_EITHER), labels={"en": ("IBAN", "IBAN number", "Account IBAN")}),
    },
    "bank_account_ie": {"22 characters": Form(_iban_form("IE", IBAN_EITHER))},
    "bank_account_au": {"BSB + account": Form(_account_au)},
    "bank_account_ca": {
        "transit-institution-account": Form(_account_ca, labels={
            "en": ("Transit, institution and account number", "Transit/Institution/Account", "Transit-Institution-Account", "Bank account details"),
            "fr": ("Transit, institution et compte", "Transit/Institution/Compte", "Coordonnées bancaires", "Numéro de transit, d'institution et de compte")}),
    },
    "bank_account_fr": {"IBAN, 27 characters": Form(_iban_form("FR", IBAN_GROUPED), weight=3), "unbroken": Form(_iban_form("FR", IBAN_UNBROKEN), weight=2)},
    "bank_account_be": {"16 characters": Form(_iban_form("BE", IBAN_EITHER))},
    "bank_account_ch": {"21 characters": Form(_iban_form("CH", IBAN_EITHER))},
    "bank_account_es": {"24 characters": Form(_iban_form("ES", IBAN_EITHER))},
    "bank_account_mx": {"18 digits = bank (3) + plaza (3) + account (11) + check": Form(_clabe)},
    "bank_account_ar": {
        "CBU, 22 digits": Form(_cbu, weight=3, labels={"es": ("CBU", "Clave Bancaria Uniforme", "N° de CBU", "Número de CBU")}),
        "CVU of a wallet (starts 000)": Form(_cvu, labels={"es": ("CVU", "Clave Virtual Uniforme", "N° de CVU", "Número de CVU")}),
    },
    "bank_account_co": {"savings account, 11 digits": Form(_account_co)},
    "bank_account_de": {"22 characters": Form(_iban_form("DE", IBAN_GROUPED), weight=3), "unbroken": Form(_iban_form("DE", IBAN_UNBROKEN), weight=2)},
    "bank_account_at": {"20 characters": Form(_iban_form("AT", IBAN_EITHER))},
    "bank_account_it": {"27 characters": Form(_iban_form("IT", IBAN_EITHER))},
    "bank_account_pt": {"25 characters": Form(_iban_form("PT", IBAN_EITHER))},
    "bank_account_br": {
        "agência + conta": Form(_account_br, labels={"pt": ("Agência e conta", "Ag./Conta", "Agência/Conta", "Dados bancários", "Conta bancária")},
                                fits=_outside(*BANK_MESSAGES)),
        "IBAN, 29 characters (rare)": Form(_iban_form("BR", IBAN_EITHER), weight=0.1, labels={"pt": ("IBAN", "Código IBAN", "IBAN da conta")}),
    },
    "iban_other_country": {"NL, 18 characters": Form(_iban_form("NL", IBAN_EITHER)), "LU, 20 characters": Form(_iban_form("LU", IBAN_EITHER))},
    "instant_payment_alias": {"BR random Pix key (UUID)": Form(_alone(uuid4)), "AR alias of 3 words": Form(_alias_ar)},
    "cheque_code_line": {"US MICR line in OCR text": Form(_cheque_line_us, insert=True)},
    # free shapes (taxonomy notes, D43): each lender numbers its loans itself
    "loan_or_credit_account_number": {
        "8 to 12 digits": Form(_shape("%#######", "%#########", "%###########", "0%########"), weight=2, labels=LOAN_LABELS),
        "digits with a hyphen or a slash": Form(_shape("%#####-####", "%######-###", "%##/#######", "%###-######"), labels=LOAN_LABELS),
    },
    "investment_or_pension_account": {
        "DE Depotnummer": Form(_shape("%#########", "%########", "%#######")),
        "AU super member no.": Form(_shape("%########", "%#######")),
        "US brokerage account": Form(_shape("@##-######", "%##-######")),
        "FR contrat d'assurance-vie n°": Form(_shape("%####### @", "%#######@")),
        "BR conta de custódia": Form(_shape("%#####-#", "%######-#")),
    },
    # PAYMENT_CARD, CARD_SECURITY_CODE, CARD_EXPIRY
    "payment_card_number": {
        "Visa, 16 digits": Form(_card(VISA), weight=4),
        "Mastercard": Form(_card(MASTERCARD), weight=3),
        "Amex, 15 digits shown 4-6-5": Form(_card(AMEX, (4, 6, 5))),
        "unbroken": Form(_card_unbroken, weight=2),
        FOP_CARD_FORMAT: Form(_fop_card, fits=_in_reservation),
        "Discover": Form(_card(DISCOVER), weight=0.5, countries=("US",)),  # issued in the United States (from memory, not checked against a source)
        "Maestro": Form(_card(MAESTRO), weight=0.5),
        "JCB": Form(_card(JCB), weight=0.5),
        "UnionPay": Form(_card(("62",)), weight=0.5),
        "Elo (BR)": Form(_card(ELO)),
        "Hipercard (BR)": Form(_card(("606282",))),
        "Carnet (MX)": Form(_card(("506221",))),
    },
    # track 1 holds the name of the cardholder, whose words and signs differ from card to card: the format names its style
    "card_track_data": {"track 1": Form(_track_1, labels=_track_labels(1), insert=True, style="track 1"),
                        "track 2": Form(_track_2, labels=_track_labels(2), insert=True)},
    "card_security_code": {
        "3 digits": Form(_shape("###"), weight=4, phrases="security_code", fits=_fits_other_cards),
        "Amex, 4 digits": Form(_shape("####"), labels=AMEX_CODE_LABELS, phrases="amex_code", fits=_fits_amex),
        "fr": Form(_shape("###"), weight=2, phrases="security_code", fits=_fits_other_cards),
    },
    "card_expiry_date": {
        "MM/YY": Form(_expiry_text("{mm}/{yy}"), weight=5, phrases="expiry"),
        "MM/YYYY": Form(_expiry_text("{mm}/{yyyy}"), weight=2, phrases="expiry"),
        "after a cue": Form(_expiry_text("{mm}{yy}"), phrases="expiry"),
        "English month": Form(_expiry_english, phrases="expiry"),
    },
    # CRYPTO_WALLET
    "btc_address": {
        "P2PKH, starts 1": Form(_base58_address(0x00)),
        "P2SH, starts 3": Form(_base58_address(0x05)),
        "bech32, starts bc1q": Form(_segwit_address("bc"), weight=1.5),
    },
    "eth_address": {"0x + 40 hex, lower case": Form(_eth_address)},
    "other_chain_address": {
        "Litecoin": Form(_base58_address(0x30), labels=_chain_labels("Litecoin", "LTC")),
        "Dogecoin": Form(_base58_address(0x1E), labels=_chain_labels("Dogecoin", "DOGE")),
        "TRON": Form(_base58_address(0x41), weight=2, labels=_chain_labels("TRON", "TRX")),
        "Solana": Form(_solana_address, weight=2, labels=_chain_labels("Solana", "SOL")),
        "Cosmos": Form(_cosmos_address, labels=_chain_labels("Cosmos", "ATOM")),
        "Litecoin bech32": Form(_segwit_address("ltc"), labels=_chain_labels("Litecoin", "LTC")),
    },
    "crypto_extended_public_key": {"xpub + 107 characters": Form(_xpub, insert=True)},
    "crypto_name_alias": {
        "ENS name": Form(_ens_name, weight=2, labels=ENS_LABELS),
        "Lightning address": Form(_lightning_address, labels=LIGHTNING_LABELS),
        "Unstoppable domain": Form(_unstoppable_domain, labels=CRYPTO_DOMAIN_LABELS),
    },
    # BANK_ROUTING_CODE
    "bic_swift": {"11 characters": Form(_bic(branch=True)), "8 characters": Form(_bic(branch=False))},
    "us_aba_routing_number": {"9 digits": Form(_sheet_routing)},
    "bank_branch_code": {
        "GB/IE sort code": Form(_branch_gb_ie),
        "AU BSB": Form(_branch_au),
        "DE Bankleitzahl, 8 digits": Form(_branch_de),
        "IT ABI / CAB": Form(_branch_it, labels={"it": ("ABI/CAB", "ABI e CAB", "Codice ABI e CAB", "Coordinate ABI/CAB", "ABI-CAB")}),
        "AT Bankleitzahl, 5 digits": Form(_branch_at),
        "CA transit + institution": Form(_branch_ca, labels={
            "en": ("Transit and institution number", "Transit/Institution", "Branch transit and institution no."),
            "fr": ("Numéro de transit et d'institution", "Transit et institution", "Transit/Institution")}),
        "FR code banque + code guichet": Form(
            _branch_fr, labels={"fr": ("Code banque et code guichet", "Code banque / code guichet", "Code banque/guichet", "Banque et guichet")}),
        "ES entidad + oficina": Form(_branch_es, labels={"es": ("Entidad y oficina", "Código de entidad y oficina", "Entidad / Oficina", "Entidad-Oficina")}),
        "BR banco + agência": Form(_branch_br),
        "CH IID / BC-Nr.": Form(_branch_ch, phrases="bank_clearing"),
    },
    # COMPANY_ID
    "us_ein": {"NN-NNNNNNN": Form(_ein)},
    "gb_company_and_vat_number": {
        "Companies House, 8 digits": Form(_shape("0%######", "0%######", "1%######"), weight=2, labels=COMPANIES_HOUSE_LABELS),
        "Scottish": Form(_shape("SC%#####"), weight=0.5, labels=COMPANIES_HOUSE_LABELS),
        "VAT": Form(_vat_gb, weight=2, labels={"en": ("VAT registration number", "VAT reg no.", "VAT number", "VAT no.")}),
    },
    "ie_cro_and_vat_number": {
        "CRO, up to 6 digits": Form(_cro_number, labels={"en": ("CRO number", "CRO no.", "Company number", "Company registration number", "Registered number")}),
        "VAT": Form(_vat_ie, labels={"en": ("VAT number", "VAT no.", "VAT registration number", "VAT reg. no.")}),
    },
    "au_abn_acn": {
        "ABN, 11 digits 2-3-3-3": Form(_abn, weight=2, labels={"en": ("ABN", "Australian Business Number", "ABN number")}),
        "ACN, 9 digits 3-3-3": Form(_acn, labels={"en": ("ACN", "Australian Company Number", "ACN number")}),
    },
    "ca_bn_neq": {
        "BN + program account": Form(_bn_program_account, labels={
            "en": ("Business Number", "BN", "GST/HST number", "GST/HST no.", "GST/HST account number"),
            "fr": ("Numéro d'entreprise", "NE", "Numéro de compte TPS/TVH", "Numéro de TPS", "Numéro d'entreprise (NE)")}),
        "NEQ, 10 digits": Form(_shape("11########", "11########", "22########", "33########"), countries=("QC",),
                               labels={"fr": ("NEQ", "Numéro d'entreprise du Québec", "Numéro d'entreprise du Québec (NEQ)")}),
    },
    "fr_siren_siret_tva": {
        "SIREN, 9 digits": Form(_siren_shown, labels={"fr": ("SIREN", "N° SIREN", "Numéro SIREN")}),
        "SIRET, 14 digits": Form(_siret, weight=2, labels={"fr": ("SIRET", "N° SIRET", "Numéro SIRET")}),
        "TVA": Form(_tva_fr, labels={"fr": ("N° de TVA intracommunautaire", "TVA intracom.", "N° TVA", "Numéro de TVA", "TVA intracommunautaire")}),
        "RCS": Form(_rcs, labels={"fr": ("Immatriculation", "Immatriculation au RCS", "Registre du commerce", "N° RCS")}),
    },
    "be_bce_number": {
        "10 digits, first 0 or 1": Form(_bce_shown, labels={"fr": ("Numéro d'entreprise", "N° d'entreprise", "BCE", "N° BCE", "Numéro BCE")}),
        "TVA": Form(_tva_be, labels={"fr": ("N° de TVA", "Numéro de TVA", "TVA", "N° TVA")}),
    },
    "ch_uid": {
        "CHE + 9 digits": Form(_alone(_uid_ch), weight=2, labels={
            "fr": ("IDE", "N° IDE", "Numéro IDE", "N° d'identification des entreprises"), "de": ("UID", "UID-Nr.", "UID-Nummer", "Unternehmens-Identifikationsnummer")}),
        "with VAT suffix": Form(_uid_ch_vat, labels={"fr": ("N° TVA", "Numéro de TVA", "N° de TVA"), "de": ("MWST-Nr.", "MWST-Nummer", "Mehrwertsteuernummer")}),
    },
    "es_cif": {"letter + 7 digits + control": Form(_cif_of_sheet, weight=3), "VAT form": Form(_cif_vat)},
    "mx_rfc_company": {"12 characters = 3 letters + YYMMDD + 3": Form(_rfc_company)},
    "ar_cuit_company": {"prefix 30, 33 or 34": Form(_cuit_company)},
    "co_nit_company": {"9 digits + check digit": Form(_nit_company)},
    "de_company_numbers": {
        "USt-IdNr.": Form(_ust_idnr_shown, weight=3, labels={"de": ("USt-IdNr.", "Umsatzsteuer-Identifikationsnummer", "USt-ID", "Umsatzsteuer-ID")}),
        "Handelsregister": Form(_shape("HRB %#####", "HRB %####", "HRB %###", "HRA %####"), weight=3,
                                labels={"de": ("Handelsregister", "Handelsregisternummer", "Registernummer", "HR-Nummer", "Handelsregistereintrag")}),
        "W-IdNr. (since Nov 2024)": Form(_w_idnr, labels={"de": ("W-IdNr.", "Wirtschafts-Identifikationsnummer", "Wirtschafts-IdNr.")}),
    },
    "at_company_numbers": {
        "UID, ATU + 8 digits": Form(_uid_at, weight=2, labels={"de": ("UID", "UID-Nr.", "UID-Nummer", "Umsatzsteuer-Identifikationsnummer")}),
        "Firmenbuch, FN + up to 6 digits + 1 lower-case control letter": Form(_firmenbuch, labels={"de": ("Firmenbuchnummer", "Firmenbuch-Nr.", "Firmenbuch", "FB-Nr.")}),
    },
    "it_partita_iva": {
        "partita IVA, 11 digits": Form(_alone(_partita_iva), weight=3, labels={"it": ("Partita IVA", "P.IVA", "P. IVA", "Numero di partita IVA")}),
        "REA": Form(_rea, labels={"it": ("REA", "N. REA", "Numero REA", "Codice REA")}),
    },
    "pt_nipc": {"9 digits, first 5": Form(_nipc)},
    "br_cnpj": {"numeric": Form(_cnpj_shown(DIGITS), weight=4), "alphanumeric (since July 2026)": Form(_cnpj_shown(ALNUM))},
    "lei": {"20 letters and digits": Form(_lei)},
    "sepa_creditor_identifier": {
        "DE, 18 characters": Form(_creditor_id_de),
        "FR, 13 characters": Form(_creditor_id_fr),
        "any SEPA country, country code + 2 check digits + ZZZ + national creditor number": Form(_creditor_id_sepa, countries=tuple(CREDITOR_NUMBERS)),
    },
    # REFERENCE_NUMBER
    "order_invoice_ticket_number": {
        # every business writes invoices; an order belongs to trade, a ticket to a service desk
        "order": Form(_shape("ORD-######", "ORD-#######", "ORD######", "SO-######", "PO-######"), weight=2, labels=ORDER_LABELS, domains=ORDER_DOMAINS),
        "marketplace style": Form(_shape("%##-#######-#######"), labels=ORDER_LABELS, domains=_at("retail", "logistics", "payments", "support", "marketing")),
        "invoice": Form(_invoice_number, weight=2, labels=INVOICE_LABELS, domains=frozenset(taxonomy.DOMAIN) - SOFTWARE_DOMAINS),
        "ticket": Form(_ticket_number, labels=TICKET_LABELS, fits=_no_travel_twin,
                       domains=TICKET_DOMAINS | _at("retail", "travel", "logistics", "payments", "automotive", "utilities", "smart_home", "gaming", "gambling", "social")),
        "ITSM": Form(_shape("INC00#####", "INC0######", "REQ00#####", "CHG00#####", "RITM0######"), labels=TICKET_LABELS, fits=_no_travel_twin,
                     domains=TICKET_DOMAINS),
    },
    "transaction_reference": {
        # a card payment belongs to a sale (a bank statement shows no authorisation code), a credit transfer to an account, a wage or an invoice
        "card authorisation code": Form(_shape("######", "######", "#####@", "##@###"), labels=AUTH_CODE_LABELS, domains=CARD_SALE_DOMAINS, fits=_is_one_payment),
        "SEPA end-to-end id": Form(_end_to_end_id, labels=END_TO_END_LABELS, domains=TRANSFER_DOMAINS),
        "payment intent": Form(_payment_intent, labels=PAYMENT_ID_LABELS, domains=_at("payments", "retail", "support", "gaming", "gambling", "software"),
                               fits=_is_one_payment),
        "IT bank transfer": Form(_shape("%##########"), labels={"it": ("CRO", "Codice CRO", "Numero CRO", "CRO bonifico")}, domains=TRANSFER_DOMAINS),
        "AU BPAY customer reference number, 2 to 20 digits with a check digit at the end": Form(
            _bpay_reference, labels={"en": ("BPAY customer reference number", "CRN", "BPAY reference", "Customer reference number", "BPAY Ref")},
            domains=TRANSFER_DOMAINS | {"telecom", "tax"}),  # the reference of a bill, also of a tax bill
        "MX folio fiscal of a CFDI (UUID)": Form(_folio_fiscal, labels={"es": ("Folio fiscal", "Folio fiscal (UUID)", "UUID del CFDI", "Folio fiscal del CFDI")},
                                                 domains=TRANSFER_DOMAINS | {"retail", "support", "tax"}),  # the number of a tax invoice
        # the number that a money transfer service prints on the receipt of a transfer in cash: on the form of such a transfer only
        "money transfer control number of a cash transfer to a person, 10 digits": Form(
            _parts(("", "", "-"), "%##", "###", "####"), labels=MTCN_LABELS, documents=frozenset({"investment_remittance_form"})),
        # field :20: of a SWIFT payment message: the reference that the sending bank gives the message (wide_pilot3-fr-000048: an MT103
        # without a value for :20:, so the writer made one)
        # Field 20 has the same form (16x) in an MT940 statement, where it is the reference of the statement. In a BAI2 file the customer
        # reference of a detail record (16) of a wire is the reference that the sending bank gave the payment.
        "SWIFT sender's reference, field 20 of an MT103 or an MT940 and customer reference of a BAI2 record 16, up to 16 capital letters and digits": Form(
            _shape("FT{yy}%##########", "TRF{yy}%#########", "@@{yyyy}%#######", "%###############", "REF%###########", "@@@%##########"),
            labels=SENDER_REFERENCE_LABELS, documents=frozenset({"banking_swift_mt103", "banking_mt940_statement", "banking_bai2_file"})),
    },
    "payment_reference_structured": {
        "ISO 11649 (all SEPA countries)": Form(_rf_reference, labels=RF_REFERENCE_LABELS),
        "BE structured communication": Form(
            _structured_communication, weight=3, labels={"fr": ("Communication structurée", "Communication", "Communication structurée de paiement")}),
        "CH QR reference, 27 digits": Form(_qr_reference, weight=3, labels={
            "fr": ("Référence QR", "Numéro de référence", "N° de référence", "Référence"), "de": ("QR-Referenz", "Referenznummer", "Referenz", "Referenznr.")}),
    },
    "sepa_mandate_reference": {
        "free form up to 35 characters": Form(_shape("MNDT-{yyyy}-000####", "MNDT-{yyyy}-#######", "MD-{yyyy}-######", "SEPA-%#######-001")),
        "short": Form(_shape("M000######", "M#########", "MR########")),
    },
    "tracking_number": {
        "UPU S10, 13 characters": Form(_s10(S10_LETTER_MAIL)),
        "S10, parcel": Form(_s10(S10_PARCEL)),
        "UPS, 1Z + 6 characters (shipper) + 2 (service) + 7 (package) + 1 check digit": Form(_ups_tracking),
    },
    "flight_booking_reference": {"6 capital letters and digits": Form(_booking_reference)},
    "eticket_number": {"3-digit airline code + 10 digits": Form(_eticket, labels=ETICKET_LABELS, domains=_at("travel", "insurance", "payroll", "support"))},
    # free shapes (taxonomy notes, D43): each provider numbers its bookings itself. A format stands only where such a booking is named.
    "travel_booking_reference": {
        "rail, 6 letters": Form(_shape("@@@@@@"), labels=RAIL_BOOKING_LABELS, fits=_outside(*HOTEL_DOCUMENTS, *RENTAL_DOCUMENTS)),
        "hotel confirmation, 10 digits": Form(_shape("%#########"), weight=2, labels=HOTEL_CONFIRMATION_LABELS, fits=_outside(*RAIL_DOCUMENTS, *RENTAL_DOCUMENTS)),
        "rental": Form(_shape("RES-########", "RES-%######"), labels=RENTAL_BOOKING_LABELS, fits=_outside(*RAIL_DOCUMENTS, *HOTEL_DOCUMENTS)),
    },
    # free shapes (taxonomy notes, D43): each carrier numbers its tickets itself
    "rail_or_bus_ticket_number": {
        "rail ticket number, 9 to 12 digits": Form(_shape("%########", "%#########", "%##########", "%###########"), weight=2, labels=RAIL_TICKET_LABELS),
        "bus or coach ticket number, 10 digits": Form(_shape("%#########"), labels=BUS_TICKET_LABELS, fits=_outside(*RAIL_DOCUMENTS)),
        "ticket code of 8 capital letters and digits": Form(_ticket_code, labels=TICKET_CODE_LABELS, domains=_at("travel")),
    },
    "meeting_id": {"9-11 digits in groups": Form(_meeting_digits, weight=3), "letters": Form(_meeting_letters)},
    # CASE_NUMBER
    "insurance_claim_number": {
        "claim": Form(_shape("{yyyy}#########", "{yyyy}#########", "%############", "%#########", "{yy}%#######")),
        "fr": Form(_shape("{yy}-0#####", "{yy}-######")),
        "de": Form(_shape("%#-{yy}-0#####", "%#-{yy}-######")),
        "it": Form(_shape("{yyyy}/######")),
    },
    "authority_file_number": {
        "FR": Form(_shape("{yyyy}-0#####", "{yyyy}-######", "{yyyy}-0####", "{yyyy}-%####"), labels={"fr": ("Dossier n°", "N° de dossier", "Numéro de dossier", "Réf. dossier", "Notre référence")}),
        "DE": Form(_file_number_de, labels={"de": ("Geschäftszeichen", "Aktenzeichen", "Az.", "Unser Zeichen", "GZ")}),
        "ES": Form(_shape("%###/{yyyy}", "%##/{yyyy}", "%####/{yyyy}"),
                   labels={"es": ("Expediente", "N.º de expediente", "Número de expediente", "Núm. de expediente", "Expte.")}),
        "IT": Form(_shape("00#####/{yyyy}", "0######/{yyyy}"), labels={"it": ("Protocollo n.", "Protocollo", "Numero di protocollo", "Prot. n.")}),
        "DE notary deed roll": Form(_shape("%###/{yyyy}", "%##/{yyyy}"), labels={"de": ("UR-Nr.", "Urkundenrolle Nr.", "Urkundenrollennummer", "URNr.")},
                                    domains=DEED_DOMAINS),
        "IT notarial deed": Form(_shape("%####/%###", "%###/%###"), labels={"it": ("Rep. n.", "Repertorio n.", "Numero di repertorio", "Repertorio")},
                                 domains=DEED_DOMAINS),
        "GB penalty charge notice, 2 letters + 8 digits (differs by council)": Form(
            _shape("@@########"), labels={"en": ("PCN", "PCN number", "Penalty charge notice number", "Penalty Charge Notice no.", "PCN reference")},
            # a parking or traffic notice of a council: not the file of a data protection or tax authority, so not every domain that quotes data
            domains=frozenset({"police", "automotive", "public_admin", "legal", "family", "assistant"})),
    },
    "civil_registry_record_number": {
        "FR": Form(_birth_act_fr, phrases="registry_act", keeps=_names_the_record),
        "DE": Form(_civil_register_de, keeps=_names_the_record, labels={"de": (
            "Geburtenregister Nr.", "Geburtenregister-Nr.", "Registernummer", "Geburtsregisternummer", "Eheregister-Nr.", "Eheregister Nr.", "Sterberegister-Nr.",
            "Sterberegister Nr.")}),
        "MX": Form(_shape("%######", "%#######"), keeps=_names_the_record),
        "IT": Form(_birth_act_it, keeps=_names_the_record),
    },
    "court_case_number": {
        "US federal district court, office digit + colon + 2-digit year + case type + serial of up to 5 digits, judge initials optional": Form(_court_case_us),
        "FR, répertoire général, 2-digit year + slash + 5-digit serial": Form(_shape("{yy}/0####", "{yy}/%####"), weight=3),
        "DE, division + register sign + serial/2-digit year": Form(_court_case_de, weight=3),
        "PT, serial/2-digit year + dot + check digit + court code of 5 characters, with the letters of the appeal courts at some": Form(_court_case_pt, weight=3),
        "MX, serial/4-digit year, at some courts with the desk of the court in Roman numerals": Form(_court_case_mx),
        # a case of the courts of the European Union is the own case of a document only where such a court writes (EU_COURT_DOCUMENTS);
        # there 3 of 4 texts are of the EU courts and 1 is of the supreme court of the country, like the citations (the weights)
        "EU Court of Justice (GB, IE, FR, BE, ES, DE, AT, IT, PT), C + hyphen + serial/2-digit year": Form(
            _eu_case("C"), weight=7, documents=EU_COURT_DOCUMENTS, fits=_since(EU_COURT_SINCE + 5)),
        "EU General Court (GB, IE, FR, BE, ES, DE, AT, IT, PT), T + hyphen + serial/2-digit year": Form(
            _eu_case("T"), weight=1.5, documents=EU_COURT_DOCUMENTS, fits=_since(EU_COURT_SINCE + 5)),
    },
    "case_citation": {
        # 3 of 4 citations of a country with a supreme-court form are of the EU courts: their dates reach back to 1960 (decision D40, E1)
        **{eu_citation_format(lang): _citation(_eu_citation, 3) for lang in LANGUAGES},
        "DE Federal Court of Justice": _citation(_citation_de, since=NATIONAL_SINCE["DE"]), "FR Cour de cassation": _citation(_citation_fr),
        "ES Tribunal Supremo": _citation(_citation_es), "PT Supremo Tribunal de Justiça": _citation(_citation_pt, since=NATIONAL_SINCE["PT"]),
    },
    "br_cnj_case_number": {"NNNNNNN-DD.AAAA.J.TR.OOOO": Form(_cnj_case)},
    "co_radicado": {
        "23 digits = municipality 5 + court 7 (corporation 2 + speciality 2 + office 3) + year 4 + serial 5 + appeal 2": Form(_radicado("-"), weight=2),
        "unbroken": Form(_radicado("")),
    },
    # PROPERTY_ID
    "gb_mpan_mprn": {
        "MPAN core, 13 digits": Form(_mpan, labels={"en": ("MPAN", "Supply number", "MPAN core", "Meter point administration number", "S number")}),
        "gas MPRN, 10 digits": Form(_shape("%#########"), labels={"en": ("MPRN", "Meter point reference number", "Gas MPRN", "Gas meter point reference")}),
    },
    "ie_mprn_gprn": {
        "electricity MPRN, 11 digits starting 10": Form(_shape("10#########"), labels={"en": ("MPRN", "MPRN number", "Electricity MPRN", "Meter point reference number")}),
        "gas GPRN, 7 digits": Form(_shape("%######"), labels={"en": ("GPRN", "Gas GPRN", "Gas point reference number", "GPRN number")}),
    },
    "fr_pdl_pce": {
        "PDL or PRM, 14 digits": Form(_shape("%#############", "0#############"), weight=2,
                                      labels={"fr": ("PDL", "Numéro PDL", "Point de livraison", "PRM", "Numéro de point de livraison", "N° PRM")}),
        "gas PCE, 14 digits": Form(_shape("21############", "21############", "%#############", "0#############"),
                                   labels={"fr": ("PCE", "Numéro PCE", "Point de comptage et d'estimation", "N° PCE")}),
        "numéro fiscal du local (invariant), 12 digits, the first 2 are the department": Form(
            _local_tax_number, labels={"fr": ("Invariant", "Numéro fiscal du local", "N° fiscal du local", "Numéro invariant")},
            domains=_at("tax", "real_estate", "public_admin")),  # the number of the premises at the tax office: no energy bill shows it
    },
    "be_ean_supply_point": {"18 digits starting 54 (Brussels 5414489), the last digit is the GS1 check digit": Form(_ean_supply_point)},
    "es_cups": {
        "CUPS, ES + 16 digits + 2 letters": Form(_cups_unbroken, weight=3),
        "spaced": Form(_cups_spaced),
        "with border point (1 digit + one letter of F P R C X Y Z), 22 characters": Form(_cups_with_border_point),
    },
    "it_pod_pdr": {
        "POD, IT + 3 digits (distributor, 001 = E-Distribuzione) + E + 8 digits": Form(
            _pod, weight=2, labels={"it": ("POD", "Codice POD", "Punto di prelievo", "Codice POD (luce)")}),
        "gas PDR, 14 digits (4 distributor + 10 supply point)": Form(
            _shape("00%###########", "0%############", "%#############"), labels={"it": ("PDR", "Codice PDR", "Punto di riconsegna", "Codice PDR (gas)")}),
    },
    "de_malo_zaehlpunkt": {
        "MaLo-ID, 11 digits, the first digit is 1-9": Form(
            _malo, labels={"de": ("MaLo-ID", "Marktlokation", "Marktlokations-ID", "Marktlokations-Identifikationsnummer", "MaLo")}),
    },
    "au_nmi": {
        "10 characters, digits only for new NMIs (old ones can hold letters, never O or I)": Form(_nmi, weight=2, labels=NMI_LABELS),
        "with the checksum as 11th character": Form(_nmi_with_checksum, labels=NMI_LABELS),
    },
    "ch_messpunkt": {
        "CH + 11 digits (the identifier that the VSE gives to the grid operator) + 20 capital letters or digits, 33 characters": Form(_messpunkt),
    },
    "meter_serial_number": {
        "DE": Form(_meter_de),
        "fr": Form(_parts((" ", " ", ""), "0##", "###", "###")),
        "generic": Form(_shape("%#######", "%######", "%########", "@%#######")),
    },
    "land_register_reference": {
        "ES referencia catastral, 20 characters (7 + 7 + 4 + 2 control letters)": Form(
            _referencia_catastral, labels={"es": ("Referencia catastral", "Ref. catastral", "Referencia catastral del inmueble")}),
        "CH E-GRID, CH + 10 digits + 2 check digits": Form(_egrid, labels=EGRID_LABELS),
    },
    "animal_microchip_number": {"15 digits = 3-digit ISO 3166 country code (or maker code 900-998) + 12 digits": Form(_microchip)},
    # PARTIAL_IDENTIFIER
    "card_last_digits": {
        "masked": Form(_card_masked, weight=2, labels=MASKED_CARD_LABELS, phrases="card_masked"),
        "phrase": Form(_card_last_four, weight=3, labels=CARD_ENDING_LABELS, phrases="card_ending"),
        "X form": Form(_card_x_form, labels=MASKED_CARD_LABELS, phrases="card_masked"),
        # the form of a payment system: an expense claim or a trip receipt shows the last four digits only
        "first six and last four": Form(_card_first_six_last_four, labels=MASKED_CARD_LABELS, phrases="card_masked",
                                        domains=_at("payments", "retail", "banking", "support", "gambling")),
    },
    "masked_account_or_id": {
        "IBAN": Form(_masked_iban, weight=2, labels=MASKED_IBAN_LABELS, countries=IBAN_KEYS),
        "SSN": Form(_masked_ssn, weight=2, labels={"en": ("SSN", "Social Security number", "SSN (last 4)", "Masked SSN")}, countries=("US",)),
        "CPF in a public document": Form(_masked_cpf, weight=2, labels={"pt": ("CPF", "CPF do beneficiário", "CPF (parcial)", "CPF mascarado")}, countries=("BR",)),
        "phone": Form(_masked_phone, labels=MASKED_PHONE_LABELS),
    },
    "masked_email_or_name": {
        "e-mail": Form(_masked_email, weight=2, labels=MASKED_EMAIL_LABELS),
        "name": Form(_masked_name, labels=MASKED_NAME_LABELS),
        "first letter and domain": Form(_masked_email_ends, labels=MASKED_EMAIL_LABELS),
    },
}
if any((form.labels is TICKET_LABELS) != (name in TICKET_FORMATS) or (name in TICKET_FORMATS) != (form.fits is _no_travel_twin)
       for name, form in FORMS["order_invoice_ticket_number"].items()):
    raise ValueError("order_invoice_ticket_number: TICKET_FORMATS must name the formats with a ticket word as their cue, and only they are kept off TRAVEL_TWIN_DOCUMENTS")

# ---------- a number stands beside what it is the number of ----------

OWN_BUSINESS_ROLE = re.compile(r"sole trader|owner of the business|self-employed|freelance|\bfarmer\b", re.IGNORECASE)  # roles of taxonomy.SCENE
# Countries whose salary payment file is a SEPA credit transfer (pain.001), which names the bank of each account by its BIC. A NACHA file
# (US), a BACS file (GB) and the files of the other countries hold bank codes of their own and no BIC.
SEPA_FILE_COUNTRIES = frozenset(taxonomy.SEPA) - {"GB"}


def _has_account(context: Context) -> bool:
    return any(entity_type_id in _ACCOUNTS for entity_type_id in context.values)


def _has_account_or_bank(context: Context) -> bool:
    in_salary_file = context.document_type != "payroll_payment_file" or context.country in SEPA_FILE_COUNTRIES
    return in_salary_file and (_has_account(context) or "bank_or_insurer_name" in context.values)


def _has_organisation(context: Context) -> bool:
    return sheet_organisation(context) is not None or OWN_BUSINESS_ROLE.search(context.role) is not None


# entity type -> (what a sheet must hold beside a value of the type, in words for the Unfit text; the test of it). A value that is made
# outside a sheet (document type "") needs nothing.
# Numbers that an employer gives a person who works for it (D21: one coherent profile). They are not made for a person whose sheet
# says "retired", "out of work", "under guardianship" or names a home for old people (common.has_work). The rule reads Context.values
# without after=: with it the sheet builder would put a status in front of 7 of 10 staff numbers.
WORK_NUMBERS = ("employee_number", "staff_badge_number")
# the accounts that a payment goes to or comes from; the number of a loan is no such account: it has no bank code and no tag in a payment file
_ACCOUNTS = tuple(entity_type.id for entity_type in taxonomy.ENTITY_TYPES
                  if entity_type.label_class == "BANK_ACCOUNT" and entity_type.id in FORMS and entity_type.id != "loan_or_credit_account_number")
_NATIONAL_ACCOUNTS = tuple(entity_type_id for entity_type_id in _ACCOUNTS if entity_type_id.startswith("bank_account_"))  # the account of a country of the project
# the numbers of a company in a register or at the tax office (the creditor identifier of a mandate has a rule of its own: CREDITOR_SOURCES)
_COMPANY_NUMBERS = tuple(entity_type.id for entity_type in taxonomy.ENTITY_TYPES
                         if entity_type.label_class == "COMPANY_ID" and entity_type.id in FORMS and entity_type.id not in ("lei", "sepa_creditor_identifier"))
HELD_WITH: dict[str, tuple[str, Callable[[Context], bool]]] = {
    **dict.fromkeys((*_COMPANY_NUMBERS, "lei"), ("the name of an organisation", _has_organisation)),
    "bank_branch_code": ("the account of the person", _has_account), "us_aba_routing_number": ("the account of the person", _has_account),
    "bic_swift": ("an account or the name of a bank (and no salary file outside the SEPA area)", _has_account_or_bank),
}

# entity type id -> the entity types whose sheet value its builders read (makers.AFTER)
AFTER: dict[str, tuple[str, ...]] = {
    "card_last_digits": ("payment_card_number",),
    "card_security_code": ("payment_card_number",),
    "card_track_data": ("payment_card_number", "card_expiry_date"),
    "bank_account_us": ("us_aba_routing_number",),
    "us_aba_routing_number": ("bank_account_us",),
    "cheque_code_line": ("us_aba_routing_number", "bank_account_us"),
    "bank_branch_code": tuple(f"bank_account_{iso.lower()}" for iso in dict.fromkeys((*BRANCH_IN_BBAN, *BRANCH_IN_ACCOUNT, "BR"))),
    "bic_swift": _ACCOUNTS,
    # the company first; the name of another kind of organisation (an association, a public body) also carries a company number, but it
    # is no source here: the sheet builder puts no other organisation on a sheet after a value that is made from it
    **dict.fromkeys((*_COMPANY_NUMBERS, "lei"), ("company_name",)),
    "sepa_creditor_identifier": tuple(CREDITOR_SOURCES.values()),
    "masked_account_or_id": (*(f"bank_account_{iso.lower()}" for iso in dict.fromkeys(ISO_CODES.get(key, key) for key in IBAN_KEYS)), "us_ssn", "br_cpf",
                             *(f"phone_{iso.lower()}" for iso in DIAL_CODES)),
    "masked_email_or_name": EMAIL_TYPES,
}


# ---------- files of a fixed syntax (D23) ----------

# Document type -> the syntax of its file. A document type that writes its values by position alone (a QR payload, a boarding pass, a
# NACHA or BACS file) has no tag and is not here.
SYNTAX_FILES = {
    "banking_swift_mt103": "SWIFT MT103", "banking_mt940_statement": "SWIFT MT940", "banking_bai2_file": "BAI2",
    "banking_iso20022_file": "ISO 20022", "company_edi_order_message": "EDIFACT", "travel_paxlst_message": "EDIFACT",
    "payments_einvoice_xml": "UBL", "health_hl7_message": "HL7 v2", "travel_pnr_dump": "PNR", "workplace_calendar_ics_export": "iCalendar",
    "it_helpdesk_meeting_invite": "iCalendar", "software_ldif_export": "LDIF", "marketing_vcard": "vCard",
}
if not set(BANK_MESSAGES) <= set(SYNTAX_FILES):
    raise ValueError(f"BANK_MESSAGES names document types that are no file of a fixed syntax: {sorted(set(BANK_MESSAGES) - set(SYNTAX_FILES))}")
_PASSPORTS = tuple(entity_type.id for entity_type in taxonomy.ENTITY_TYPES if entity_type.id.startswith("passport_") and taxonomy.status(entity_type.id) != "planned")
_SOCIAL_INSURANCE = frozenset(entity_id for coverage in taxonomy.COUNTRY_COVERAGE.values() for entity_id in coverage["social_security"])
_HL7_PATIENT_NUMBERS = tuple(dict.fromkeys(entity_id for coverage in taxonomy.COUNTRY_COVERAGE.values() for role in ("national_id", "tax_id", "social_security")
                                           for entity_id in coverage[role] if entity_id != "us_ssn" and taxonomy.status(entity_id) != "planned"))
VAT_NUMBER = re.compile(r"VAT|TVA|USt|UID|IVA")  # the description of a format of a company number that is the VAT number
IBAN_VALUE = re.compile(r"[A-Za-z]{2}\d{2} ?[A-Za-z0-9 ]{11,38}")


def _company_tags(vat: str, register: str) -> dict[str, dict[str, tuple[str, ...]]]:
    """The tags of every company number: `vat` for a format that is the VAT number, `register` for the number of a company register or of
    the tax office."""
    return {entity_id: {description: (vat if VAT_NUMBER.search(description) else register,) for description in FORMS[entity_id]} for entity_id in _COMPANY_NUMBERS}


# Syntax -> entity type -> start of the description of a format ("" for every format; "IBAN" for a value that is an IBAN) -> the tags of
# the syntax for the value. The first start that fits decides. A type that names its formats is made in these formats only in a file of
# the syntax. "A/B" is the element B inside the element A; "PID-3 MR" is the field PID-3 with the identifier type MR (HL7 table 0203).
# Sources, all from memory but for field 20 (iso20022.org/15022/uhb, field 20: format 16x): the SWIFT MT103 field tags, the element names
# of pain.001 and pain.008 (ISO 20022), the qualifiers of the EDIFACT segments BGM, RFF and DOC, the UBL 2.1 invoice, HL7 v2 PID, the
# SSR DOCS and FOP lines of a reservation, RFC 5545 (iCalendar), RFC 6350 (vCard), the LDAP attributes of inetOrgPerson and Active
# Directory.
# Web check of 2026-11-26 (decision D43; the syntax of the three bank messages is else from memory):
# - MT103, fields 50K and 59: an optional account line, then up to four lines of name and address ([/34x] 4*35x). Search result of the
#   SWIFT payments market practice guidance, https://www.swift.com/sites/default/files/documents/pmpg_structured_customer_data_mpg.pdf
#   (the page was not opened).
# - MT940: 20 reference (16 characters), 25 account, 28C statement and sequence number, 60F opening balance, 61 statement line (value
#   date YYMMDD, entry date MMDD, C or D, amount, transaction code, reference of the account owner, "//" and the reference of the bank),
#   86 narrative, 62F closing balance, 64 available balance. Read in https://bankrec.westpac.com.au/docs/statements/mt940
# - BAI2: 01 file header, 02 group header, 03 account identifier (the customer account number is its second field), 16 transaction
#   detail (type code, amount, funds type, bank reference, customer reference, text), 88 continuation, 49 account trailer, 98 group
#   trailer and 99 file trailer, each with a control total and a count. Read in
#   https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/article_0706020435.html
_SENDER_REFERENCE = "SWIFT sender's reference"  # the start of the format of transaction_reference that a bank message holds
# The references of the head of an ISO 20022 file (lead decision B12; HEAD_REFERENCES): the tag of each, and the format of its value.
# No format of FORMS has such a start: the maker of the type never gives one as a field of the record of a payment.
_ISO_HEAD_TAGS, _HEAD_FORMAT = ("MsgId", "PmtInfId"), "{} of the file"
SYNTAX_TAGS: dict[str, dict[str, dict[str, tuple[str, ...]]]] = {
    "SWIFT MT103": {
        "transaction_reference": {_SENDER_REFERENCE: (":20:",)},
        **dict.fromkeys(_ACCOUNTS, {"": (":50K:", ":59:")}),  # the account line of the ordering customer or of the beneficiary
        "bic_swift": {"": (":52A:", ":57A:", ":53A:", ":56A:")},
    },
    # Field 20 holds the reference of the statement and field 25 its account: the account of the country. What the line of information
    # of a movement holds (field 86) has its tag in FILE_TAGS.
    "SWIFT MT940": {"transaction_reference": {_SENDER_REFERENCE: (":20:",)}, **dict.fromkeys(_NATIONAL_ACCOUNTS, {"": (":25:",)})},
    # Record 03 names an account of the file; the customer reference of a detail record (16) is the reference of the payment. What the
    # text of a detail record holds has the tag of its continuation (88) in FILE_TAGS.
    "BAI2": {**dict.fromkeys(_NATIONAL_ACCOUNTS, {"": ("03",)}), "transaction_reference": {_SENDER_REFERENCE: ("16",)}},
    "ISO 20022": {
        "transaction_reference": {"SEPA end-to-end id": ("EndToEndId",), **{_HEAD_FORMAT.format(tag): (tag,) for tag in _ISO_HEAD_TAGS}},
        "sepa_mandate_reference": {"": ("MndtId",)}, "lei": {"": ("LEI",)},
        "bic_swift": {"": ("BICFI", "BIC")}, **dict.fromkeys(_ACCOUNTS, {"IBAN": ("IBAN",), "": ("Othr/Id",)}),
    },
    "EDIFACT": {
        "order_invoice_ticket_number": {"order": ("BGM+220", "RFF+ON"), "invoice": ("RFF+IV",)}, **_company_tags("RFF+VA", "RFF+XA"),
        **dict.fromkeys(_PASSPORTS, {"": ("DOC+P",)}), "flight_booking_reference": {"": ("RFF+AVF",)},
    },
    "UBL": {
        "order_invoice_ticket_number": {"invoice": ("Invoice/cbc:ID",), "order": ("cac:OrderReference/cbc:ID",)},
        "payment_reference_structured": {"": ("cac:PaymentMeans/cbc:PaymentID",)}, "bic_swift": {"": ("cac:FinancialInstitutionBranch/cbc:ID",)},
        **dict.fromkeys(_ACCOUNTS, {"": ("cac:PayeeFinancialAccount/cbc:ID",)}),
        **_company_tags("cac:PartyTaxScheme/cbc:CompanyID", "cac:PartyLegalEntity/cbc:CompanyID"),
    },
    # PID-18 is the account number of the patient; OBR-2 the order number of the sender, OBR-3 the number that the laboratory gives
    # the order (its accession number), SPM-2 the id of the specimen (all from memory, decision D43). The number of a report has no
    # field of its own in the message.
    "HL7 v2": {
        "medical_record_number": {"": ("PID-3 MR",)}, "us_ssn": {"": ("PID-19",)}, "patient_billing_account_number": {"": ("PID-18",)},
        "order_accession_specimen_or_report_number": {"order": ("OBR-2",), "accession": ("OBR-3",), "specimen": ("SPM-2",)},
        **{entity_id: {"": ("PID-3 SS" if entity_id in _SOCIAL_INSURANCE else "PID-3 NI",)} for entity_id in _HL7_PATIENT_NUMBERS},
    },
    # FOP is the line of the form of payment: it holds a card as one string with the code of its scheme and its expiry ("FOP
    # CCVI4869.../0929"; from memory, decision D43), so a reservation takes only that format of a card number (FOP_CARD_FORMAT). Item
    # S3 of batch 5 gave the sheet the unbroken number alone: in pilot 5, 7 of 18 reservation dumps wrote the true form and were
    # rejected, and the 8 accepted texts with a card wrote an untrue form with groups of digits. Item 5 of the final step gives the
    # sheet the whole string.
    # RMK is a remark line of a reservation: an agency writes the number of its invoice there (from memory, decision D43; the tag RM
    # of one reservation system reads as a Spanish key, common.key_language, and is not used). It is the line of the labelled neighbour
    # of the booking reference (taxonomy.LABELLED_TWINS): until wave 3 of round 5 the syntax had no tag for it, and 13 of 61 booking
    # references of a plan stood without their neighbour.
    "PNR": {**dict.fromkeys(_PASSPORTS, {"": ("SSR DOCS",)}), "payment_card_number": {FOP_CARD_FORMAT: ("FOP",)}, "flight_booking_reference": {"": ("RLOC",)},
            "order_invoice_ticket_number": {"invoice": ("RMK",)}},
    "iCalendar": {"url_public": {"": ("URL", "LOCATION")}},
    "LDIF": {"windows_or_directory_login": {"LDAP uid": ("uid",), "domain login": ("sAMAccountName",), "UPN": ("userPrincipalName",)},
             "employee_number": {"": ("employeeNumber",)}},
    "vCard": {"social_profile_url": {"": ("X-SOCIALPROFILE", "URL")}, "personal_page_url": {"": ("URL",)}},
}


def _tags_by_format(document_type: str, entity_type_id: str) -> dict[str, tuple[str, ...]]:
    return SYNTAX_TAGS.get(SYNTAX_FILES.get(document_type, ""), {}).get(entity_type_id, {})


def in_syntax(document_type: str, entity_type_id: str, description: str) -> bool:
    """False for a format that the file of the document type does not hold: the syntax of the file has tags for some formats of the entity
    type, and none for this one (a card authorisation code in an MT103)."""
    by_format = _tags_by_format(document_type, entity_type_id)
    return not by_format or "" in by_format or any(description.startswith(start) for start in by_format)


def syntax_tags(context: Context, entity_type_id: str, description: str, value: str) -> tuple[str, ...]:
    """The tags of the syntax of the file of the document for a value of this type and format, where the sheet shows a cue as it is: on
    a field or cell layout with a label style that leaves the tag as it stands. Empty for a document that is no file of a fixed syntax,
    for a type or a format without a tag in the syntax, and for a sheet whose label style would write the tag as a key (see "Files of a
    fixed syntax" in the module text). In a message with a field for each party (ROLE_TAGS) a value of a person with the role of a
    party has the tag of that party alone."""
    if not (context.field or context.cell):
        return ()
    by_format = _tags_by_format(context.document_type, entity_type_id)
    kind = "IBAN" if "IBAN" in by_format and IBAN_VALUE.fullmatch(value) else description
    tags = next((tags for start, tags in by_format.items() if kind.startswith(start)), ())
    party = ROLE_TAGS.get(context.document_type, {}).get(context.role)
    if party in tags:  # the field of the party that the person is: the account of the beneficiary stands under :59:
        tags = (party,)
    return tuple(tag for tag in tags if tag in labels_in_style((tag,), context.label_style))


# The tags of the values that the other maker modules make with a form label (a name, an address, a date, a phone number): document type
# of SYNTAX_FILES -> entity type id, else label class -> the tag, or the start of the description of a format -> the tag. The tag of
# a class that label space v2 split holds every class of its family (taxonomy.family): the tag of LOCATION also a region or a country
# (REGION_OR_COUNTRY), the tag of DATE also a time stamp (TIMESTAMP). The sheet
# builder shows such a value under this tag (file_tag), and takes no value that the syntax has no tag for: in the sheet reading of round 4
# both files of a fixed syntax held form labels ("Name of company" and "Order date" in an EDIFACT order, <nome-completo> in an electronic
# invoice), and on the plan all 94 such sheets did. A document type that is not here keeps the cues of the makers (the invitation to a
# meeting is a text with "Meeting ID" and "Passcode" lines around a calendar entry). The tag "": the syntax holds the value in a line
# without a tag, and the sheet shows the value without a cue.
# Sources, all from memory: the SWIFT MT103 fields 50K and 59; the element names of pain.001 (Nm, PstlAdr with StrtNm, PstCd, TwnNm,
# CtrySubDvsn, Ctry, AdrLine) and of pain.008 (DtOfSgntr, the date of the mandate); the EDIFACT segments NAD, DTM, LOC, ATT and NAT with their qualifiers (ORDERS: buyer BY,
# delivery party DP, document date 137; PAXLST: passenger FL, birth 329, expiry 36, issue 182, departure 189); the UBL 2.1 invoice; the
# HL7 v2 PID fields 8 and 13; RFC 5545 (iCalendar); RFC 6350 (vCard); the LDAP attributes of inetOrgPerson.
# The line of information of a movement of an MT940 statement (field 86) names the other party: a person or a company, its IBAN of
# another country, the code of its bank, the number of its invoice or its payment reference. A BAI2 file names the party, its bank and
# its invoice in the text of a detail record, which goes on in a continuation record (88); a second account of the file stands in a
# record 03 of its own. These values have their tag here and not in SYNTAX_TAGS: the sheet builder takes the cue of a maker once on a
# sheet, and one statement holds several lines of information. The tag 16 is the cue of the reference alone: a tag that a sheet shows
# is taken, so the text of the record has the tag of its continuation. The three bank messages have no tag for a date of the sheet: the
# syntax writes its dates as YYMMDD inside a balance, a statement line or field :32A: (value date, currency, amount), the writer writes
# them so, and a code rule of the annotator pass labels them (date_shapes.BANK_DATE). Until the fix round of wave 2 of round 5 the MT103
# showed the date of the sheet under :32A: in the date style of the sheet (":32A:2026-08-15" on 22 of 22 sheets). In its place the
# MT103 holds what the remittance information of field :70: names (the number of an invoice, a structured payment reference; the
# reference of field :20: keeps the tag of its maker) and a company as the beneficiary of field :59:. Fields 32A (6!n3!a15d: value date,
# currency, amount) and 70 (4*35x) were read in https://docs.oracle.com/cd/E64763_01/html/MS/MS13_SWIFT_Messages.htm on 2026-11-26;
# that the remittance information names an invoice is from memory.
_MT103_PARTY, _ISO_ADDRESS = ":50K:", {"postal_address_full": "AdrLine", "STREET_ADDRESS": "StrtNm", "POSTAL_CODE": "PstCd", "city": "TwnNm",
                                       "region_or_state": "CtrySubDvsn", "country": "Ctry"}
FILE_TAGS: dict[str, dict[str, str | dict[str, str]]] = {
    "banking_swift_mt103": {"PERSON_NAME": _MT103_PARTY, "STREET_ADDRESS": _MT103_PARTY, "LOCATION": ":59:", "ORGANIZATION": ":59:", "REFERENCE_NUMBER": ":70:"},
    "banking_mt940_statement": {"PERSON_NAME": ":86:", "ORGANIZATION": ":86:", "iban_other_country": ":86:", "BANK_ROUTING_CODE": ":86:", "REFERENCE_NUMBER": ":86:"},
    "banking_bai2_file": {"PERSON_NAME": "88", "ORGANIZATION": "88", "iban_other_country": "03", "BANK_ROUTING_CODE": "88", "REFERENCE_NUMBER": "88"},
    "banking_iso20022_file": {"PERSON_NAME": "Nm", **_ISO_ADDRESS, "DATE": "DtOfSgntr"},
    "company_edi_order_message": {"ORGANIZATION": "NAD+BY", "STREET_ADDRESS": "NAD+DP", "LOCATION": "LOC+7", "DATE": "DTM+137"},
    "travel_paxlst_message": {"person_name_machine_syntax": "NAD+FL", "date_of_birth_compact": "DTM+329", "gender_or_sex": "ATT+2",
                              "nationality_or_citizenship": "NAT+2", "date_of_issue_or_expiry": {"issue": "DTM+182", "": "DTM+36"},
                              "date_event": "DTM+189"},
    "payments_einvoice_xml": {"PERSON_NAME": "cac:Contact/cbc:Name", "ORGANIZATION": "cac:PartyName/cbc:Name", "STREET_ADDRESS": "cbc:StreetName",
                              "city": "cbc:CityName", "POSTAL_CODE": "cbc:PostalZone", "region_or_state": "cbc:CountrySubentity",
                              "country": "cac:Country/cbc:Name", "EMAIL": "cbc:ElectronicMail", "PHONE": "cbc:Telephone", "DATE": "cbc:IssueDate"},
    "health_hl7_message": {"PHONE": "PID-13", "gender_or_sex": "PID-8"},
    "travel_pnr_dump": {"date_event": ""},  # the day of the flight stands in the line of its segment, which has no tag: no cue
    "workplace_calendar_ics_export": {"PERSON_NAME": "CN", "EMAIL": "ATTENDEE", "datetime_timestamp": "DTSTART", "STREET_ADDRESS": "LOCATION",
                                      "city": "LOCATION", "meeting_id": "DESCRIPTION", "meeting_passcode": "DESCRIPTION"},
    "marketing_vcard": {"person_name_machine_syntax": "N", "address_structured_syntax": "ADR", "PHONE": "TEL", "EMAIL": "EMAIL", "ORGANIZATION": "ORG",
                        "OCCUPATION": "TITLE", "city": "ADR"},
    "software_ldif_export": {"person_full_name": "cn", "person_given_name": "givenName", "person_family_name": "sn", "EMAIL": "mail",
                             "PHONE": "telephoneNumber", "password_hash": "userPassword"},
}
# The line of blocks 1 and 2 of a SWIFT message (the basic header and the application header), which stands in front of the block of
# the tagged fields: document type -> the message type that block 2 names. Item M1 of batch 5: in pilot 5, 1 of 22 MT103 and 3 of 24
# MT940 texts were accepted, and 39 of 42 rejects came from this line (32 texts glued a bank code of the sheet into "{1:F01...}", 7
# invented a sender code): the sheet asked for block 1 and gave no bank code for it. The module gives the line whole (swift_header),
# as one value of SWIFT_HEADER_TYPE with the tag of block 1 as its cue; the bank codes of the sender and of the receiver are its
# two labelled pieces. The tag is a tag of the maker (MAKER_TAGS): a row of SYNTAX_TAGS with the format of the line alone would
# refuse every ordinary format of a bank code (in_syntax), and the ":86:" code would leave the MT940.
# The layout, from memory (decision D43): "{1:" F 01, the address of the sender (bank code of 8 characters, the letter of its logical
# terminal, the branch XXX), a session number of 4 digits and a sequence number of 6 digits; "{2:" I for a message that the sender
# gives in, the message type, the address of the receiver (bank code, X, branch XXX) and the priority N. A statement that a bank
# has sent shows the output form of block 2 at the receiver; the line keeps the input form for both messages.
SWIFT_HEADER_TYPE = "bic_swift"
SWIFT_HEADER_TAG = "{1:"
SWIFT_HEADER_FORMAT = "basic and application header of a SWIFT message"
SWIFT_HEADERS = {"banking_swift_mt103": "103", "banking_mt940_statement": "940"}
_SWIFT_BANK_CODE = "8 characters"  # the format of SWIFT_HEADER_TYPE of the two bank codes of the line
SWIFT_RECEIVER_TRIES = 10  # how often the code of the receiver is drawn until it differs from the code of the sender
if not set(SWIFT_HEADERS) <= set(SYNTAX_FILES) or taxonomy.ENTITY[SWIFT_HEADER_TYPE].label_class != "BANK_ROUTING_CODE":
    raise ValueError("SWIFT_HEADERS names a document type that is no file of a fixed syntax, or its type is no bank code")
# The tags that the makers give by themselves, by syntax: they are kept. The makers of the machine formats (contact.py), and the line
# of blocks 1 and 2 of a SWIFT message (swift_header).
MAKER_TAGS = {"HL7 v2": ("PID-5", "PID.5", "PID-7", "PID-11", "PID.11", "XAD"), "PNR": ("PAX", "DOCS", "SSR CTCM", "CTCM", "SSR CTCE", "CTCE"),
              "vCard": ("N", "ADR", "BDAY"), "LDIF": ("CN", "DN"), **{SYNTAX_FILES[document_id]: (SWIFT_HEADER_TAG,) for document_id in SWIFT_HEADERS}}
# A message with one field for each party: document type -> the role of a person in its scene (taxonomy.SCENE) -> the tag of the
# field of that party. The field holds the account line, the name and the address of the party (MT103: [/34x] 4*35x, see
# SYNTAX_TAGS), so every value of a person with such a role stands under the tag of the role (syntax_tags, file_tag). Item C3 of
# gate G2: the maker drew the tag of an account from :50K: and :59:, and 12 of 25 accounts under :59: were accounts of the
# ordering customer. A value without a person keeps the tag of FILE_TAGS (a company and its town are the beneficiary).
ROLE_TAGS: dict[str, dict[str, str]] = {
    "banking_swift_mt103": {taxonomy.SCENE["banking_swift_mt103"].main_person: _MT103_PARTY, taxonomy.SCENE["banking_swift_mt103"].other_roles[0]: ":59:"},
}
if not set(FILE_TAGS) <= set(SYNTAX_FILES) or not set(ROLE_TAGS) <= set(FILE_TAGS):
    raise ValueError(f"FILE_TAGS or ROLE_TAGS names document types that are no file of a fixed syntax: {sorted((set(FILE_TAGS) | set(ROLE_TAGS)) - set(SYNTAX_FILES))}")
for _document_id, _tags in FILE_TAGS.items():
    _held = set(taxonomy.DOCUMENT[_document_id].entity_types)
    _held |= {taxonomy.ENTITY[_entity_id].label_class for _entity_id in _held}
    if not set(_tags) <= _held:
        raise ValueError(f"FILE_TAGS: {_document_id} does not list {sorted(set(_tags) - _held)}")


# The references that stand in the head of a file, outside its records: document type -> the tag of the syntax -> the builder of the
# value. Lead decision B12 (one rule): the id of the message (MsgId, in the group header) and the id of the batch of payments
# (PmtInfId) of an ISO 20022 file are REFERENCE_NUMBER, like field :20: of a SWIFT message and EndToEndId. Until wave 3 of round 5
# the sheet gave both as plain numbers. Both are free text of up to 35 characters (Max35Text, from memory); no value is a plain
# number of 13 to 19 digits, which could pass the check of a card number. Each tag has its row in SYNTAX_TAGS (the format
# _HEAD_FORMAT of the type), so the tables name one entity type under every reference tag of a bank message.
HEAD_REFERENCE_TYPE = "transaction_reference"
HEAD_REFERENCES: dict[str, dict[str, Builder]] = {
    "banking_iso20022_file": {"MsgId": _shape("MSG-{yyyy}-%########", "MSGID{yy}%#########", "@@@-{yyyy}%#####-%##"),
                              "PmtInfId": _shape("PMTINF-%#####", "BATCH{yy}%#####", "PMT-{yyyy}-%####-P#")},
}
if not set(HEAD_REFERENCES) <= set(SYNTAX_FILES) or taxonomy.ENTITY[HEAD_REFERENCE_TYPE].label_class != "REFERENCE_NUMBER":
    raise ValueError("HEAD_REFERENCES names a document type that is no file of a fixed syntax, or its type is no reference number")
for _document_id, _references in HEAD_REFERENCES.items():
    if any(SYNTAX_TAGS[SYNTAX_FILES[_document_id]][HEAD_REFERENCE_TYPE].get(_HEAD_FORMAT.format(_tag)) != (_tag,) for _tag in _references):
        raise ValueError(f"HEAD_REFERENCES: SYNTAX_TAGS has no row for a reference of the head of {_document_id}")


def head_references(rng: random.Random, context: Context) -> list[Made]:
    """The references of the head of the file of the document (HEAD_REFERENCES), each a value of HEAD_REFERENCE_TYPE with its tag as
    the cue. None for every other document."""
    made = []
    for tag, build in HEAD_REFERENCES.get(context.document_type, {}).items():
        value = build(rng, context)
        made.append(Made(value, 0, len(value), _HEAD_FORMAT.format(tag), tag, style=_style_of(value)))
    return made


def swift_header(rng: random.Random, context: Context) -> Made | None:
    """The line of blocks 1 and 2 of the SWIFT message of the document (SWIFT_HEADERS), as one value of SWIFT_HEADER_TYPE with
    SWIFT_HEADER_TAG as the cue: the bank code of the sender and the bank code of the receiver, two different codes, are its two
    pieces. None for every other document. The code of the receiver is drawn SWIFT_RECEIVER_TRIES times at most: a format of the bank
    code that gives one code only stops the build with an error."""
    message = SWIFT_HEADERS.get(context.document_type)
    if message is None:
        return None
    code = FORMS[SWIFT_HEADER_TYPE][_SWIFT_BANK_CODE]
    sender = _built(code, rng, context, None)
    for _ in range(SWIFT_RECEIVER_TRIES):
        receiver = _built(code, rng, context, None)
        if receiver != sender:
            break
    else:
        raise RuntimeError(f"{context.document_type}: {SWIFT_RECEIVER_TRIES} draws of the bank code of the receiver all gave the code of the sender {sender!r}")
    line = Split([("{1:F01", ""), (sender, SWIFT_HEADER_TYPE), (f"{rng.choice(UPPER)}XXX{random_digits(rng, 10)}}}{{2:I{message}", ""),
                  (receiver, SWIFT_HEADER_TYPE), ("XXXXN}", "")])
    parts = _pieces(code, line, 0)
    return Made(str(line), parts[0].start, parts[-1].end, SWIFT_HEADER_FORMAT, SWIFT_HEADER_TAG, parts)


def file_tag(document_type: str, entity_type_id: str, made: Made, role: str = "") -> str | None:
    """The cue under which a sheet shows a value: in a file of a fixed syntax with FILE_TAGS the tag of the syntax, for every other
    document the cue of the maker. The tag: the cue of the maker when it is a tag of the syntax already (SYNTAX_TAGS, MAKER_TAGS), else
    the tag of FILE_TAGS for the entity type, else for its label class, else for the family of its class ("" for a value that the
    syntax holds without a tag). None when the syntax does not hold the value: the sheet does not take it.
    `role`: the role of the person of the value in the scene of the document. In a message with a field for each party (ROLE_TAGS)
    a value that FILE_TAGS puts into the field of a party stands in the field of the party that its person is."""
    tags = FILE_TAGS.get(document_type)
    if tags is None:
        return made.cue
    syntax = SYNTAX_FILES[document_type]
    if made.cue in MAKER_TAGS.get(syntax, ()) or any(made.cue in of_format for by_format in SYNTAX_TAGS[syntax].values() for of_format in by_format.values()):
        return made.cue
    label_class = taxonomy.ENTITY[entity_type_id].label_class
    tag = tags.get(entity_type_id, tags.get(label_class, tags.get(taxonomy.family(label_class))))
    if isinstance(tag, dict):
        tag = next((of_format for start, of_format in tag.items() if made.format.startswith(start)), None)
    parties = ROLE_TAGS.get(document_type, {})
    return parties[role] if tag in parties.values() and role in parties else tag


# The XML files of a fixed syntax: document type -> (the element of one record, the element of the list of records, the tag of a value
# -> the path of its element inside the record). "A/B" is the element B inside A. A block writes these names as they stand and its
# fields in the order of this table: a schema fixes the order of its elements, and a record with <Nm> first is a form, not a payment.
# The sheet reading of round 4 saw "<elementos><elemento><nm>..<pstcd>..<iban>" for an ISO 20022 file, and on a plan of 3,000 sheets
# all 13 such blocks had their tags in a key case (<endtoendid>, <CacPayeefinancialaccountCbcId>).
# The record of the ISO 20022 file is one direct debit of a collection (pain.008): its person is the debtor. The record of the UBL
# invoice is the invoice: the person is the customer, the company is the supplier. Sources, from memory: pain.008.001.02, UBL 2.1.
_UBL_SUPPLIER, _UBL_CUSTOMER, _UBL_PAYMENT = "cac:AccountingSupplierParty/cac:Party", "cac:AccountingCustomerParty/cac:Party", "cac:PaymentMeans"
XML_RECORDS: dict[str, tuple[str, str, dict[str, str]]] = {
    "banking_iso20022_file": ("DrctDbtTxInf", "PmtInf", {
        "EndToEndId": "PmtId/EndToEndId", "MndtId": "DrctDbtTx/MndtRltdInf/MndtId", "DtOfSgntr": "DrctDbtTx/MndtRltdInf/DtOfSgntr",
        "BICFI": "DbtrAgt/FinInstnId/BICFI", "BIC": "DbtrAgt/FinInstnId/BIC", "Nm": "Dbtr/Nm", "StrtNm": "Dbtr/PstlAdr/StrtNm",
        "PstCd": "Dbtr/PstlAdr/PstCd", "TwnNm": "Dbtr/PstlAdr/TwnNm", "CtrySubDvsn": "Dbtr/PstlAdr/CtrySubDvsn", "Ctry": "Dbtr/PstlAdr/Ctry",
        "AdrLine": "Dbtr/PstlAdr/AdrLine", "LEI": "Dbtr/Id/OrgId/LEI", "IBAN": "DbtrAcct/Id/IBAN", "Othr/Id": "DbtrAcct/Id/Othr/Id"}),
    "payments_einvoice_xml": ("Invoice", "Invoices", {
        "Invoice/cbc:ID": "cbc:ID", "cbc:IssueDate": "cbc:IssueDate", "cac:OrderReference/cbc:ID": "cac:OrderReference/cbc:ID",
        "cac:PartyName/cbc:Name": f"{_UBL_SUPPLIER}/cac:PartyName/cbc:Name",
        "cac:PartyTaxScheme/cbc:CompanyID": f"{_UBL_SUPPLIER}/cac:PartyTaxScheme/cbc:CompanyID",
        "cac:PartyLegalEntity/cbc:CompanyID": f"{_UBL_SUPPLIER}/cac:PartyLegalEntity/cbc:CompanyID",
        "cbc:StreetName": f"{_UBL_CUSTOMER}/cac:PostalAddress/cbc:StreetName", "cbc:CityName": f"{_UBL_CUSTOMER}/cac:PostalAddress/cbc:CityName",
        "cbc:PostalZone": f"{_UBL_CUSTOMER}/cac:PostalAddress/cbc:PostalZone",
        "cbc:CountrySubentity": f"{_UBL_CUSTOMER}/cac:PostalAddress/cbc:CountrySubentity",
        "cac:Country/cbc:Name": f"{_UBL_CUSTOMER}/cac:PostalAddress/cac:Country/cbc:Name",
        "cac:Contact/cbc:Name": f"{_UBL_CUSTOMER}/cac:Contact/cbc:Name", "cbc:Telephone": f"{_UBL_CUSTOMER}/cac:Contact/cbc:Telephone",
        "cbc:ElectronicMail": f"{_UBL_CUSTOMER}/cac:Contact/cbc:ElectronicMail", "cac:PaymentMeans/cbc:PaymentID": f"{_UBL_PAYMENT}/cbc:PaymentID",
        "cac:PayeeFinancialAccount/cbc:ID": f"{_UBL_PAYMENT}/cac:PayeeFinancialAccount/cbc:ID",
        "cac:FinancialInstitutionBranch/cbc:ID": f"{_UBL_PAYMENT}/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID"}),
}
for _document_id, (_, _, _paths) in XML_RECORDS.items():
    _shown = {tag for by_format in SYNTAX_TAGS[SYNTAX_FILES[_document_id]].values() for tags in by_format.values() for tag in tags}
    _shown -= set(HEAD_REFERENCES.get(_document_id, ()))  # the head of the file is no part of a record
    _shown |= {tag for tags in FILE_TAGS[_document_id].values() for tag in ([tags] if isinstance(tags, str) else tags.values())}
    if taxonomy.DOCUMENT[_document_id].layout != "xml" or _shown != set(_paths):
        raise ValueError(f"XML_RECORDS: {_document_id} is no XML file, or its paths are not the tags of the syntax: {sorted(_shown ^ set(_paths))}")


# ---------- the makers ----------

@functools.cache
def formats_of(entity_type_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The descriptions of the formats that the maker can use for a document of this country and language (see the module text)."""
    if country not in taxonomy.LANGUAGE_COUNTRIES[lang]:
        return ()
    forms = FORMS[entity_type_id]
    offered = [taxonomy.description_of(form) for form in taxonomy.formats_for(entity_type_id, country, lang)]
    return tuple(name for name in offered if (not forms[name].countries or country in forms[name].countries) and (forms[name].labels is None or lang in forms[name].labels))


def _serves(entity_type_id: str, country: str, lang: str) -> bool:
    return bool(formats_of(entity_type_id, country, lang))


@functools.cache
def held_by(entity_type_id: str, document_type: str, country: str, lang: str) -> bool:
    """False if every format of the entity type for this country and language names its document types (Form.documents) and none names
    this one: no value of the type can stand in such a document (the number of a court of a country whose only verified form is the
    one of the EU courts, in a summons). True for a type of another maker module. The sheet builder lists the type only where this is
    true, so that a document type whose core is such a type is not planned there."""
    forms = FORMS.get(entity_type_id)
    return forms is None or any(not forms[name].documents or document_type in forms[name].documents for name in formats_of(entity_type_id, country, lang))


def _is_reserved(value: str) -> bool:
    """True for a sample value of public documentation, with or without its separators: such a value is never labelled."""
    return value in RESERVED or "".join(char for char in value if char.isalnum()) in RESERVED_BARE


def _sentence_cues(labels: Sequence[str]) -> list[str]:
    """The labels that a sentence can hold: those that are not the name of a key or a column."""
    return [label for label in labels if not KEY_NAME.fullmatch(label)]


def _pieces(form: Form, value: str, start: int) -> tuple[Part, ...]:
    """The labelled pieces of a split value, with offsets in a text that holds the value at `start`: the pieces that the builder gave
    (Split), else those that the pattern of the format finds (Form.pieces)."""
    if isinstance(value, Split):
        return tuple(Part(start + low, start + high, taxonomy.ENTITY[entity_type_id].label_class, entity_type_id) for low, high, entity_type_id in value.pieces)
    if form.pieces is None:
        return ()
    pattern, entity_type_ids = form.pieces
    match = re.fullmatch(pattern, value)
    return tuple(Part(start + match.start(group), start + match.end(group), taxonomy.ENTITY[entity_type_id].label_class, entity_type_id)
                 for group, entity_type_id in enumerate(entity_type_ids, 1))


def _style_of(value: str) -> str:
    """The way a value is written (Made.style). A value without a letter: its shape, each digit as a 9 ('99-99-99'). A value with letters: the
    case of its letters and the signs that it holds ('upper [-]'); its letters and digits can stand at other places in the next value of the format."""
    if not any(char.isalpha() for char in value):
        return "".join("9" if char.isdigit() else char for char in value)
    case = "upper" if value.isupper() else "lower" if value.islower() else "mixed"
    return f"{case} [{''.join(sorted({char for char in value if not char.isalnum()}))}]"


def _fits(form: Form, context: Context, age: int) -> bool:
    """True if the format agrees with the other values of the sheet, with the domain and the type of the document and with the age of the
    person. A value that is made outside a sheet (domain "") has no domain and no document type: every format fits it but one whose
    own rule says no (Form.fits: the form of payment of a reservation)."""
    in_domain = not form.domains or not context.domain or context.domain in form.domains
    in_document = not form.documents or not context.document_type or context.document_type in form.documents
    return in_domain and in_document and age >= form.min_age and (form.fits is None or form.fits(context))


def _built(form: Form, rng: random.Random, context: Context, first: Made | None) -> str:
    """A value of the format that is no sample value of public documentation. For a further row of a column it is built again, up to
    COLUMN_TRIES times, until it is written like the first row; Unfit when no value is."""
    for _ in range(COLUMN_TRIES if first is not None else 1):
        value = form.build(rng, context)
        while _is_reserved(value):
            value = form.build(rng, context)
        if first is None or (form.style or _style_of(value)) == first.style:
            return value
    raise Unfit(f"no value of the format {first.format!r} is written like the first row of the column ({first.style!r})")


def _make(entity_type_id: str, rng: random.Random, context: Context) -> Made:
    """Draw a format that fits the sheet, build its value and give it with its cue and, where the value needs one, in a carrier (see the module text).
    In a column (Context.column) the format, the cue and the style are those of the first row."""
    forms, entity_type, age = FORMS[entity_type_id], taxonomy.ENTITY[entity_type_id], age_in_years(context)
    if age < MIN_AGES.get(entity_type_id, 0):
        raise Unfit(f"{entity_type_id}: the person is under {MIN_AGES[entity_type_id]} years old")
    needed, held = HELD_WITH.get(entity_type_id, ("", None))
    if held is not None and context.document_type and not held(context):
        raise Unfit(f"{entity_type_id}: the sheet does not hold {needed}")
    if entity_type_id in WORK_NUMBERS and not has_work(context):
        raise Unfit(f"{entity_type_id}: the sheet says that the person has no work (the employment status, a status without legal capacity or a home for old people)")
    first = context.column.get(entity_type_id)
    fitting = [name for name in formats_of(entity_type_id, context.country, context.lang)
               if _fits(forms[name], context, age) and in_syntax(context.document_type, entity_type_id, name)]
    if first is not None:
        fitting = [name for name in fitting if name == first.format]
    if not fitting:
        raise Unfit(f"{entity_type_id}: no format fits the other values of the sheet, the domain {context.domain!r} of the document and the age of the person"
                    + (" and the first row of the column" if first is not None else ""))
    description = rng.choices(fitting, weights=[forms[name].weight for name in fitting])[0]
    form = forms[description]
    value = _built(form, rng, context, first)
    labels = syntax_tags(context, entity_type_id, description, value)
    if not labels and form.labels:  # the keys of a sheet have one language (D18): the English labels of the format serve a sheet with English keys
        labels = labels_for(form.labels[context.lang], context, form.labels.get("en", ()))
    elif not labels:
        labels = labels_for(field_labels(entity_type_id, context.lang, context.country), context, english_labels(entity_type_id))
    phrases = PHRASES[form.phrases][context.lang] if form.phrases else ()
    if form.keeps is not None:  # the cues that this document shows (the labels of the record of a birth on a birth certificate)
        labels, phrases = tuple(label for label in labels if form.keeps(context, label)), tuple(phrase for phrase in phrases if form.keeps(context, phrase))
        if not labels or form.phrases and not phrases:
            raise Unfit(f"{entity_type_id}: no cue of the format {description!r} fits the document type {context.document_type!r}")
    placed = entity_type.match == "placed_occurrence" or len(value) < taxonomy.MIN_FREE_MATCH_LENGTH
    before, after = "", ""  # what the carrier writes around the value
    if context.field or context.cell:
        cue = first.cue if first is not None else rng.choice(labels)
        if placed:
            before = f"{cue} : " if context.lang == "fr" else f"{cue}: "
    elif form.syntax and (context.layout in SYNTAX_LAYOUTS or entity_type.match == "placed_occurrence"):
        syntax = [syntax for syntax in form.syntax if first is None or syntax.partition("{}")[0].rstrip("=: ") == first.cue]
        if not syntax:
            raise Unfit(f"{entity_type_id}: no syntax of the format {description!r} has the cue {first.cue!r} of the first row of the column")
        before, _, after = rng.choice(syntax).partition("{}")
        cue = before.rstrip("=: ")
    else:
        if first is not None:
            cue = first.cue
        else:
            cue = rng.choice(phrases or (_sentence_cues(labels) if context.label_style == "words" else labels))
            if not placed and entity_type.evidence == "shape" and rng.random() < 0.5:
                cue = ""
        if placed:
            if not cue:
                raise Unfit(f"{entity_type_id}: the value {value!r} needs a cue in front of it and the first row of the column has none")
            before = f"{cue} "
    start = len(before)
    return Made(before + value + after, start, start + len(value), description, cue, _pieces(form, value, start), form.insert, form.style or _style_of(value))


def _register(entity_type_id: str) -> None:
    """Register the maker of an entity type. FORMS must hold exactly the verified formats of the taxonomy, and a format names domains of the taxonomy."""
    verified = {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_type_id)}
    if verified != set(FORMS[entity_type_id]):
        raise ValueError(f"{entity_type_id}: FORMS and the verified formats of the taxonomy differ: {sorted(verified ^ set(FORMS[entity_type_id]))}")
    unknown = {domain for form in FORMS[entity_type_id].values() for domain in form.domains} - set(taxonomy.DOMAIN)
    if unknown:
        raise ValueError(f"{entity_type_id}: {sorted(unknown)} are no domains of the taxonomy")
    register = maker(entity_type_id, serves=functools.partial(_serves, entity_type_id), after=AFTER.get(entity_type_id, ()))
    register(functools.partial(_make, entity_type_id))


for _entity_type_id in FORMS:
    _register(_entity_type_id)
