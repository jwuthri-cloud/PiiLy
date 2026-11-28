"""Makers of names in rendered forms, e-mail, phone, address, position, dates, age and personal attributes.

One maker for every entity type with source "sheet" of the classes PERSON_NAME, EMAIL, PHONE, STREET_ADDRESS,
GEO_COORDINATES, DATE_OF_BIRTH, DATE, TIMESTAMP, AGE, RELIGION, MEDICAL_TEST_RESULT, MEDICAL_CODE, GENETIC_DATA, MEDICATION,
EDUCATION, INCOME and PHYSICAL_DESCRIPTION.

Rules of this module:
- Where a maker works (serves=). Every maker serves a document in the language of its country only (_home): the
  field labels of common.field_labels and the phrases of this module exist for these pairs. A national scheme
  (grade scale, credit bureau, church-tax code, flat number) is served only where the taxonomy lists a format
  for the country (_where). A fax and an extension need a verified fixed-line format (not Colombia).
- Formats. A maker draws one of the formats that taxonomy.formats_for() offers to the country and the language
  of the document (_pick), by FORMAT_WEIGHTS (how often real documents show the format) and HOME_WEIGHTS (how
  often on the layouts where the format is at home: an ISO birth date in an export, a lower-case name in a
  chat). Made.format is the description of the format. A table keyed by descriptions is checked at import
  (_known). Where the taxonomy shows a plain phrasing for some languages only (an age, a salary amount, a date
  of death), the other languages are served too and Made.format is then the code of the language (_phrasing).
- Text and cue. On a field or cell layout the cue is the field label: of the entity type (common.field_labels),
  or of the format where the formats of a type have labels of their own (a blood type and a lab value, a height
  and a weight). A placed or short value then stands in "label: value". On the other layouts a placed value
  stands in a phrase of the language: square brackets mark the value and angle brackets the cue
  ("<aged> [34]", "who is [34 <years old>]"). A value that lives in the syntax of a data format keeps that
  syntax as its carrier on every layout ("mailto:", "/s/", "CN=", "tel:").
- Split spans (Made.parts): the fields of a structured address, the two numbers of a position in URL
  parameters, a name with the host name or the e-mail address it stands in, a name before an age.
- The person. Values that derive from the person use context.person and context.today: names, birth dates,
  ages, body sizes. A value that the person holds once (the personal and the work e-mail address, the date of
  death, the dates of the identity document) comes from common.owned, so two makers agree. The line with its unit
  and the structured address are parts of the one home address of the person (common.home), like the address
  values of the pool module. A value that encodes another value of the sheet reads it from Context.values
  (after=): the address in a link, the number in a link, the drug of a dose, the expiry date of a
  machine-readable zone, the date of death as the last day of the other dates.
- The document (Context.document_type, Context.label_style). A field label is one that the sheet can show
  (common.labels_for: no word of another domain, the label style of the sheet). A format whose syntax belongs to
  the files of some domains (an HL7 field, a reservation line, an LDAP name) is made only in a document of such a
  domain (SYNTAX_DOMAINS). The e-mail address of an organisation and the work address have the domain of the
  organisation that the sheet holds (common.sheet_organisation, after=), else of a pool company that fits the
  domain of the document; Unfit when there is none.
- A field label names its format: a label for a mobile or a fixed line stands only over a number of that kind
  (_phone_labels), and the label for the next appointment only over a day after the document date. The street line
  with its unit stands under a label of the street, never under a label of the second address line alone.
- Dates. Every full date in digits is written in the date style of the sheet (Context.date_style, _local_numeric);
  the ISO format is the format of the ISO style. A date_event is a date that the document type dates (EVENTS): the
  date of the document or of its signing is Context.today, and the day of an event stands days or weeks from it,
  before or after as the event asks (a delivery ahead, an incident behind). Its label names what happened; no label
  says only "date of the event". A file of a program holds no date of the document.
- A cue of one trade stands only in a document of that trade (FORMAT_DOMAINS: "Pz." for a patient). A person signs
  for an organisation ("i. A.") only when the sheet shows the work of that person (WORK_VALUES).
- Values of one person agree: a dose is the dose of a drug that fits the other health values of the sheet
  (common.of_the_patient), and a person whose employment status says "no work" has no salary (common.has_work). A
  label that agrees with a sex stands over a person of that sex and is no header of a column.
- The age. A person who cannot have the value raises Unfit: an age in years under one year, an age in weeks from
  two years on, a name without an ASCII form for an address; under 16 years (common.WORKING_AGE) an employment
  date, a work address, a salary, a tax fact, a debt, a switchboard extension, a fax and a church-tax code of a
  payslip; under 18 years a credit score; under 12 years a signature and a dose of the table of adult doses.
  A person under 16 gets no title before the name (common.TITLE_AGE), a passenger under 12 the airline title of
  a child, and a person under the age of criminal responsibility of the country is no defendant.
- One column (Context.column holds the entity type): the value has the format (_pick), the field label
  (_field_label) and the way of writing of the first row. Every choice of a pattern, a separator, a case or a
  unit goes through common.Way, and Made.style is the list of these choices.
- Fiction. All values are invented. FICTION_SHARE of the phone numbers of the US, Canada and the UK come from
  the ranges that are reserved for fiction; the others follow the real numbering plan.
- Places of one person (the lead's decision D19). A phone number with an area code has the code of the town or the
  region of the home (REGION_AREAS, TOWN_AREAS), in every country with area codes; a person has one area code. A
  position lies near the main town of the region of the home (REGION_POINTS).
- Keys of one language (D18). A field label is a key of the key language of the sheet (common.labels_for). A maker
  that holds the labels of a format gives the labels of the same format in English too (the "en" entry of a table,
  _tags for the tags of a machine format), from which a file of another language with English keys takes its key.
- Label space v2 (build round 5). An e-mail address that a person says or types in words ("tessa.morgan at example dot org") is one EMAIL
  value over the whole phrase, on the layouts of speech and of running text only (WORDS_LAYOUTS): three addresses in ten where a person
  speaks or types a message, one in twenty in a letter, an e-mail and running text. A bank message (BANK_MESSAGES: MT103, MT940, BAI2)
  writes a name in capitals without accents, with no comma and no title (D40 B3). An extension has 2 to 5 digits. An event
  with a long past (OLD_EVENTS: a deed, a marriage, a diploma) is an act of an adult: never before the 18th birthday and never after the
  document date; its label never names a birth. The coded health values (a laboratory or billing code, a blood type, a genotype, a line of
  a variant file) hold the field labels of each format in this module, so they need no list of the pool, and stand behind the name of
  their system or their cue in the same line.
- A label fits its value: a label with a date pattern stands only over a date in that pattern (_hint_checked), a fax
  number under a field label has no second cue, and a file of one syntax holds the birth date in the form of that
  syntax (FILE_BIRTH_DATES).
- A message file writes a date in the form of its syntax (MESSAGE_DATES; wave 3 of build round 5): an EDIFACT order as CCYYMMDD before
  the format code 102, a passenger list message as six digits, a reservation dump as day and short month in the line of the flight.
  These forms stand in no other document. Every phone type with a fixed line has the format "with extension": the form of the country
  where it has one (x204, the extension after a hyphen), else a fixed line with the extension word of the language (_with_extension).
"""

from __future__ import annotations

import datetime
import random
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from urllib.parse import quote

from .. import gazetteer, taxonomy
from . import Context, Made, Part, Person, Serves, Unfit, common, inside, maker, pieces, whole
from .common import Way, ascii_lower, field_labels, fill_pattern, latin, owned

LANGUAGES = tuple(taxonomy.LANGUAGE_COUNTRIES)
LANGUAGE_OF = {country: lang for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
MIN_LENGTH = taxonomy.MIN_FREE_MATCH_LENGTH
INSERT_LENGTH = 60  # code puts a longer unbroken string into the document: a writer does not copy it exactly
FICTION_SHARE = 0.1  # share of the phone numbers from a range that is reserved for fiction, where one is confirmed
MACHINE_LAYOUTS = common.MACHINE_LAYOUTS
CHAT_LAYOUTS = frozenset({"chat", "short_text", "transcript", "subtitle"})
# lang -> (field labels; none: the labels of the entity type in common.field_labels, phrases for a sentence).
# In a phrase, square brackets mark the value and angle brackets the cue.
Carriers = dict[str, tuple[tuple[str, ...], tuple[str, ...]]]
MARKS = str.maketrans("", "", "[]<>")
# A value in the syntax of a data format: what stands before the value, the segments of the value (_split), what stands after it.
Syntax = tuple[str, list[tuple[str, str]], str]


# ---------------------------------------------------------------------------------------------- formats

# entity type -> format -> how often real documents show it, against 1 for a format that is not listed
FORMAT_WEIGHTS = {
    "person_initials": {"clinical shorthand": 0.5},
    "person_name_listed_form": {"surname first, upper case": 3, "surname, given": 3, "embossed card form": 1.5, "all lower case in a chat": 0.3},
    "email_address_personal": {"name-based": 5, "name + digits": 3, "plus tag": 0.4, "with display name": 0.6, "written in words": 0},
    "email_address_work": {"first.last at a company domain": 3, "written in words": 0},
    "email_role_mailbox": {"no reply": 0.5},
    "email_in_url_or_header": {"mailto link": 4, "URL parameter": 2, "rewritten return path": 1.5, "airline reservation syntax (SSR CTCE), // for @": 0.5},
    "phone_us": {"national": 5, "international": 1.5, "dashes": 4, "with extension": 2.5},
    "phone_ca": {"international": 0.5, "with extension": 0.4},
    "phone_gb": {"mobile": 5, "international": 1.5, "landline": 4, "with extension": 1.2},
    "phone_ie": {"mobile": 5, "international": 1.5, "landline": 3, "with extension": 1.2},
    "phone_au": {"mobile": 5, "international": 1.5, "landline with area code": 2.5, "with extension": 1.2},
    "phone_fr": {"mobile in pairs": 5, "international": 1.5, "landline": 2.5, "dots": 1.5, "Réunion mobile": 0.15, "Réunion, international": 0.05,
                 "with extension": 1.2},
    "phone_be": {"mobile": 4, "with slash": 1.5, "international": 1.5, "landline": 3, "with extension": 1.2},
    "phone_ch": {"mobile": 5, "international": 1.5, "landline": 3, "with extension": 1.2},
    "phone_es": {"mobile": 3, "mobile in threes": 3, "international": 1.5, "landline": 2.5, "with extension": 1.2},
    "phone_mx": {"spaced": 4, "international": 1.5, "brackets": 2, "dashes": 2, "with extension": 1.2},
    "phone_ar": {"mobile, international": 3, "mobile, national": 3, "landline": 3, "with extension": 1.2},
    "phone_co": {"mobile": 4, "international": 1.5},
    "phone_de": {"mobile": 5, "international": 1.5, "landline": 3, "with extension": 2.5},
    "phone_at": {"mobile": 5, "international": 1.5, "landline": 2.7, "with extension": 2.2},
    "phone_it": {"mobile": 5, "international": 1.5, "landline": 3.5, "with extension": 1.2},
    "phone_pt": {"mobile": 5, "international": 1.5, "landline": 2.8, "with extension": 1.2},
    "phone_br": {"mobile": 5, "international": 1.5, "landline": 2, "with extension": 1.2},
    "phone_in_uri_or_app_id": {"tel link": 4, "WhatsApp link": 3, "WhatsApp JID": 1.5, "reservation line": 0.5},
    "gps_decimal_degrees": {"pair": 5, "map link": 1.5},
    "gps_dms": {"DMS": 3, "decimal minutes": 1.5},
    "geo_short_code": {"plus code": 2},
    "date_of_birth_numeric": {"day first": 6, "US month first": 6, "dotted (de, CH, IT)": 6, "ISO": 0.3, "two-digit year": 1.2},
    "date_event": {"numeric": 5, "written": 4, "ISO": 0.4},
    "date_of_care_event": {"admission": 4, "de": 4, "appointment": 2.5},
    "date_of_issue_or_expiry": {"issue": 4, "expiry": 5, "MRZ form": 0.4},
    "date_of_employment": {"hire": 3, "fr": 3, "de": 3},
    "datetime_timestamp": {"ISO 8601": 3},
    "lab_result_or_vital": {"lab value": 5, "blood pressure": 3, "body-mass index": 1.5},
    "blood_type": {"with a sign": 2, "in words": 1, "with Rh": 1},
    "lab_or_billing_code": {"LOINC, 3 to 5 digits + hyphen + check digit": 2},
    "medication_dose": {"with the drug": 4, "fr": 2, "de": 2, "shorthand": 2},
    "height_or_weight": {"metric": 5, "de": 5, "US": 12},
}
# The layouts where an e-mail address stands in words (decision D40 P2). A person says it so (a call, captions), types it so in a chat or a
# short message, and pastes such a text into a prompt: three addresses in ten there (SPOKEN_LAYOUTS). In a letter, an e-mail and running
# text an address in words is rare: one in twenty (WRITTEN_LAYOUTS). A form, a table and a file hold the address itself.
SPOKEN_LAYOUTS = frozenset({"transcript", "subtitle", "chat", "short_text", "prompt"})
WRITTEN_LAYOUTS = frozenset({"letter", "email", "prose"})
WORDS_LAYOUTS = SPOKEN_LAYOUTS | WRITTEN_LAYOUTS
IN_WORDS = "written in words"  # the format of both e-mail types: outside WORDS_LAYOUTS its weight is 0
# entity type -> format -> (the layouts where the format is at home, its weight there), one pair for each group of layouts
HOME_WEIGHTS = {
    "person_name_listed_form": {"all lower case in a chat": ((CHAT_LAYOUTS, 4),)},
    "email_address_personal": {"with display name": ((frozenset({"email"}), 4),), IN_WORDS: ((SPOKEN_LAYOUTS, 4), (WRITTEN_LAYOUTS, 0.5))},
    "email_address_work": {IN_WORDS: ((SPOKEN_LAYOUTS, 1.8), (WRITTEN_LAYOUTS, 0.21))},
    "gps_decimal_degrees": {"GeoJSON order (longitude first)": ((frozenset({"json", "payload", "code"}), 5),), "URL parameters": ((frozenset({"log", "markup"}), 4),)},
    "date_of_birth_numeric": {"ISO": ((MACHINE_LAYOUTS, 6),)},
    "date_event": {"ISO": ((MACHINE_LAYOUTS, 5),)},
    "date_of_issue_or_expiry": {"MRZ form": ((MACHINE_LAYOUTS, 2),)},
}


# entity type -> format -> the domains whose documents hold the syntax of the format (an HL7 field in a payment file and an LDAP name in a
# passenger record are not real). A format that is not listed fits every domain.
_HL7_DOMAINS = frozenset({"health", "pharmacy", "insurance", "research"})
_BOOKING_DOMAINS = frozenset({"travel", "immigration"})
_CONTACT_CARD_DOMAINS = frozenset({"marketing", "family", "workplace", "social", "support", "assistant", "recruitment", "community", "nonprofit"})
_TRAVEL_DOCUMENT_DOMAINS = frozenset({"immigration", "travel", "public_admin", "banking", "police", "gambling", "crypto", "telecom", "hr", "legal", "insurance",
                                      "investment", "security", "compliance", "automotive"})
SYNTAX_DOMAINS = {
    "person_name_machine_syntax": {
        "HL7 v2": _HL7_DOMAINS, "GEDCOM": frozenset({"family", "research", "public_admin", "community", "assistant"}), "airline reservation": _BOOKING_DOMAINS,
        "MRZ": _TRAVEL_DOCUMENT_DOMAINS, "vCard": _CONTACT_CARD_DOMAINS,
        "LDAP": common.TECHNICAL_DOMAINS | {"hr", "workplace", "compliance", "education", "company_registry"},
    },
    "address_structured_syntax": {"vCard": _CONTACT_CARD_DOMAINS, "HL7 v2": _HL7_DOMAINS, "address split in JSON fields": frozenset(taxonomy.DOMAIN)},
    "email_in_url_or_header": {"airline reservation syntax (SSR CTCE), // for @": _BOOKING_DOMAINS},
    "phone_in_uri_or_app_id": {"reservation line": _BOOKING_DOMAINS},
    "date_of_issue_or_expiry": {"MRZ form": _TRAVEL_DOCUMENT_DOMAINS},
}
# The types whose value is a piece of machine syntax. In a file of one syntax they take that syntax and no other: a reservation dump holds
# the e-mail address in an SSR CTCE line, not in a mailto link, a Return-Path header or a URL parameter (sheet readings of round 3).
SYNTAX_TYPES = frozenset({"email_in_url_or_header", "phone_in_uri_or_app_id"})

# entity type -> format -> the domains whose documents write the format: a cue of one trade stands in no document of another one ("Pz." and
# "Pt." are the words of a clinic for its patient; a syllabus does not name a teacher so). A format that is not listed fits every domain.
FORMAT_DOMAINS = {
    "person_initials": {"clinical shorthand": _HL7_DOMAINS},
    # a geohash and the id of a radio cell are codes that a program writes: no person sends one in a message, says it in a call or notes
    # it on a delivery (sheet reading of round 4: a geohash in the messages of a host and a guest)
    "geo_short_code": {"geohash, 9 characters": frozenset({"telecom", "software", "devops", "adtech", "security", "logistics", "smart_home", "llm_ops"}),
                       "cell id MCC-MNC-LAC-CID": frozenset({"telecom", "police", "security"})},
}


# entity type -> format -> the document types that write the format. A code system stands in the documents of its trade (review of wave 3:
# a lab report held ATC and DRG codes, a bill and a statement of benefits LOINC codes): a laboratory names a test with its LOINC code, a
# clinical note also gives the ATC code of a drug, and a bill or a statement of benefits gives the case group or the tariff position of the
# country. A format that is not listed fits every document type.
_CLINICAL_NOTES = frozenset({"health_discharge_summary", "health_discharge_summary_pdf_text", "health_progress_note", "health_referral_letter"})
_BILLS = frozenset({"health_patient_bill", "insurance_explanation_of_benefits"})
FORMAT_DOCUMENTS = {
    "lab_or_billing_code": {
        "LOINC, 3 to 5 digits + hyphen + check digit": _CLINICAL_NOTES | {"health_lab_report"}, "ATC, 7 characters": _CLINICAL_NOTES,
        "US MS-DRG, 3 digits": _BILLS, "DE G-DRG, letter + 2 digits + letter": _BILLS, "FR GHM, 6 characters": _BILLS, "DE EBM, 5 digits": _BILLS,
        "CH TARMED, 2 digits + dot + 4 digits": _BILLS, "GB HRG, 2 letters + 2 digits + letter": _BILLS,
        "IE, AU Australian Refined DRG, letter + 2 digits + letter": _BILLS, "IT DRG, 3 digits": _BILLS, "ES APR-GRD, up to 3 digits": _BILLS,
        "BE INAMI nomenclature number, 6 digits": _BILLS,
    },
}
_unknown = {document for formats in FORMAT_DOCUMENTS.values() for documents in formats.values() for document in documents} - set(taxonomy.DOCUMENT)
if _unknown:
    raise ValueError(f"FORMAT_DOCUMENTS: no document type named {sorted(_unknown)}")


def _known(entity_id: str, table: dict) -> dict:
    """A table keyed by format descriptions of an entity type. A key that is no verified format fails at import."""
    unknown = set(table) - {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)}
    if unknown:
        raise ValueError(f"{entity_id}: no verified format named {sorted(unknown)}")
    return table


for _entity_id in FORMAT_WEIGHTS | HOME_WEIGHTS | SYNTAX_DOMAINS | FORMAT_DOMAINS | FORMAT_DOCUMENTS:
    _known(_entity_id, FORMAT_WEIGHTS.get(_entity_id, {}) | HOME_WEIGHTS.get(_entity_id, {}) | SYNTAX_DOMAINS.get(_entity_id, {})
           | FORMAT_DOMAINS.get(_entity_id, {}) | FORMAT_DOCUMENTS.get(_entity_id, {}))


def _home(country: str, lang: str) -> bool:
    """Serves: a document in the language of its country. The field labels and the phrases exist only for these pairs."""
    return LANGUAGE_OF[country] == lang


def _where(entity_id: str, usable: Collection[str]) -> Serves:
    """Serves: a document in the language of its country to which the taxonomy offers one of these formats."""

    def serves(country: str, lang: str) -> bool:
        return _home(country, lang) and any(description in usable for description in common.descriptions(entity_id, country, lang))

    return serves


def _weight(entity_id: str, description: str, layout: str) -> float:
    at_home = [weight for layouts, weight in HOME_WEIGHTS.get(entity_id, {}).get(description, ()) if layout in layouts]
    return at_home[0] if at_home else FORMAT_WEIGHTS.get(entity_id, {}).get(description, 1)


def _in_document(entity_id: str, description: str, context: Context) -> bool:
    """True if the document of the context holds the format. A format of one trade (FORMAT_DOMAINS) stands only in a document of a domain
    of that trade, and a format of some document types (FORMAT_DOCUMENTS) only in one of them. A machine syntax (SYNTAX_DOMAINS) stands
    only in a document type that is a file of that syntax (taxonomy.FILE_SYNTAX), in one of the domains of the syntax: an HL7 name in an
    HL7 message, never in a reservation dump and never in a letter of a hospital. In such a file a type whose value is a syntax
    (SYNTAX_TYPES) takes only the syntax of the file. A value that is made outside a sheet (domain "") takes every format."""
    if context.domain and context.domain not in FORMAT_DOMAINS.get(entity_id, {}).get(description, (context.domain,)):
        return False
    if context.document_type and context.document_type not in FORMAT_DOCUMENTS.get(entity_id, {}).get(description, (context.document_type,)):
        return False
    of_the_file = set(taxonomy.FILE_SYNTAX.get(context.document_type, ())) & set(SYNTAX_DOMAINS.get(entity_id, {}))
    if entity_id in SYNTAX_TYPES and of_the_file:
        return description in of_the_file
    domains = SYNTAX_DOMAINS.get(entity_id, {}).get(description)
    if not context.domain or domains is None:
        return True
    return context.domain in domains and description in taxonomy.FILE_SYNTAX.get(context.document_type, ())


def _pick(way: Way, entity_id: str, context: Context, usable: Collection[str]) -> str:
    """One of the formats of `usable` that the taxonomy offers to the country and the language of the document and that a document of the
    domain holds, by its weight. A further row of a column takes the format of the first row; Unfit when this value cannot have it, and when
    no format fits the domain."""
    offered = [description for description in common.descriptions(entity_id, context.country, context.lang) if description in usable]
    if not offered:
        raise ValueError(f"{entity_id}: no format for the country {context.country} in the language {context.lang}")
    offered = [description for description in offered if _in_document(entity_id, description, context)]
    if not offered:
        raise Unfit(f"{entity_id}: no format of the type fits the document type {context.document_type} of the domain {context.domain}")
    if way.first is None:
        return way.rng.choices(offered, [_weight(entity_id, description, context.layout) for description in offered])[0]
    if way.first.format not in offered:
        raise Unfit(f"{entity_id}: this value cannot have the format {way.first.format!r} of the first row of its column")
    return way.first.format


def _phrasing(entity_id: str, context: Context, general: Collection[str] = ()) -> str:
    """The format that the taxonomy names after the language or the country of the document, for a phrasing that every
    language has (an age, an amount with its cue). The taxonomy shows it for some languages only: the format of
    another language is the code of the language, a short stable name. `general` are the formats of the type
    that name no language and no country."""
    named = [description for description in common.descriptions(entity_id, context.country, context.lang) if description not in general]
    return named[0] if named else context.lang


# ---------------------------------------------------------------------------------------------- text helpers

# ICAO 9303 transliteration of the letters that keep a second letter in machine forms.
MACHINE_LETTERS = str.maketrans({"Ä": "AE", "Ö": "OE", "Ü": "UE", "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Å": "AA", "å": "aa"})


def _machine_upper(text: str) -> str:
    """A name in the upper-case A-Z form of cards, tickets and machine-readable zones."""
    return latin(text.translate(MACHINE_LETTERS)).upper()


def _words(name: str) -> list[str]:
    """The words of a name: "Jean-Pierre" has two, "de la Fuente" has three."""
    return re.split(r"[ -]+", name)


def _main_word(name: str) -> str:
    """The first capitalised word of a name: "Fuente" of "de la Fuente", "María" of "María Guadalupe"."""
    words = _words(name)
    return next((word for word in words if word[:1].isupper()), words[0])


def _initial(name: str) -> str:
    return _main_word(name)[0].upper()


def _full_name(person: Person) -> str:
    return f"{person.given} {person.family}"


def _number(rng: random.Random, low: float, high: float, decimals: int, mark: str) -> str:
    """A number between low and high with a fixed count of decimals and the decimal mark of the country."""
    scaled = rng.randint(round(low * 10**decimals), round(high * 10**decimals))
    whole_part, fraction = divmod(scaled, 10**decimals)
    return f"{whole_part}{mark}{fraction:0{decimals}d}" if decimals else str(whole_part)


DOT_DECIMAL = frozenset({"US", "GB", "IE", "AU", "CA", "MX", "CH_FR", "CH_DE"})


def _decimal_mark(country: str) -> str:
    return "." if country in DOT_DECIMAL else ","


# ---------------------------------------------------------------------------------------------- text and cue

# Words of a label or a phrase that agree with the sex of the person.
AGREEMENT = {
    "M": {"e": "", "oa": "o", "le": "le", "el": "el", "il": "il", "der": "der", "inn": "", "r": "r"},
    "F": {"e": "e", "oa": "a", "le": "la", "el": "la", "il": "la", "der": "die", "inn": "in", "r": ""},
}
TITLES = {
    "en": {"M": "Mr", "F": "Ms"}, "fr": {"M": "M.", "F": "Mme"}, "es": {"M": "Sr.", "F": "Sra."},
    "de": {"M": "Herr", "F": "Frau"}, "it": {"M": "Sig.", "F": "Sig.ra"}, "pt": {"M": "Sr.", "F": "Sra."},
}


def _agreement_of(lang: str, sex: str) -> dict[str, str]:
    """The words that a label or a phrase of the language takes for a person of this sex."""
    return AGREEMENT[sex] | {"title": TITLES[lang][sex]}


def _agreement(context: Context) -> dict[str, str]:
    """The words that a label or a phrase of the language takes for the person of the document."""
    return _agreement_of(context.lang, context.person.sex)


def _field_label(way: Way, context: Context, entity_id: str, labels: Sequence[str] = (), holds: str = "", english: Sequence[str] = ()) -> str:
    """The field label of a value: one of `labels` (the labels of the format), else one of the entity type, in the form for the sex of the
    person, and not a label that holds the placed value `holds` (the label "Kirchensteuermerkmal" holds the code "rk"). The sheet shows only
    the labels that fit the domain of the document, in its label style and its key language (common.labels_for). `english` are the labels of
    the format in English, else those of the entity type (common.english_labels): a sheet of another language with English keys takes its
    key from them. A further row of a column keeps the label of the first row, also when that row is a person of the other sex: a column
    has one header. Unfit when this value cannot stand under that label, or when no label fits the document and its key language."""
    templates = labels or field_labels(entity_id, context.lang, context.country)
    in_english = tuple(label for label in english or common.english_labels(entity_id) if not holds or holds not in label)
    if context.cell:  # the header of a column serves every row: a label that agrees with a sex stands there only when the list holds no other
        templates = [template for template in templates
                     if template.format(**_agreement_of(context.lang, "F")) == template.format(**_agreement_of(context.lang, "M"))] or templates

    def carrying(sex: str) -> list[str]:
        return [label for label in (template.format(**_agreement_of(context.lang, sex)) for template in templates) if not holds or holds not in label]

    if way.first is None:
        fitting = carrying(context.person.sex)
        if not fitting:
            raise ValueError(f"{entity_id}: every field label of {context.country} holds the value {holds!r}")
        shown = [label for label in common.labels_for(fitting, context, in_english) if not holds or holds not in label]  # the key "kirchensteuerMerkmal" holds "rk" too
        if not shown:
            raise Unfit(f"{entity_id}: every field label in the label style {context.label_style} holds the value {holds!r}")
        return way.rng.choice(shown)
    label = way.first.cue
    if holds and holds in label or all(label not in common.sheet_labels(carrying(sex), context, in_english) for sex in "FM"):
        raise Unfit(f"{entity_id}: this value cannot stand under the label {label!r} of the first row of its column")
    return label


def _in_field(way: Way, context: Context, entity_id: str, value: str, format: str, labels: Sequence[str] = (), text: str | None = None,
              english: Sequence[str] = ()) -> Made:
    """A value on a field or cell layout. The cue is a field label (_field_label). A placed or short value stands in "label: value". Any
    other value is its own text, or stands in the syntax of its format (text)."""
    if text is not None:
        return way.styled(inside(text, value, format, _field_label(way, context, entity_id, labels, english=english)))
    if taxonomy.ENTITY[entity_id].match != "placed_occurrence" and len(value) >= MIN_LENGTH:
        return way.styled(whole(value, format, _field_label(way, context, entity_id, labels, english=english)))
    label = _field_label(way, context, entity_id, labels, holds=value, english=english)
    return way.styled(inside(f"{label}{' :' if context.lang == 'fr' else ':'} {value}", value, format, label))


def _marked(phrase: str, words: dict[str, object]) -> tuple[str, str, str]:
    """Text, value and cue of a phrase: square brackets mark the value and angle brackets the cue."""
    before, rest = phrase.split("[")
    value, after = rest.split("]")
    text, value, cue = (part.translate(MARKS).format(**words) for part in (before + value + after, value, phrase[phrase.index("<") + 1:phrase.index(">")]))
    return text, value, cue


def _in_phrase(way: Way, context: Context, phrases: Sequence[str], format: str, cue: str = "", **words: object) -> Made:
    """A value in one of the phrases of the language. The cue is the one that the phrase marks, or `cue` when the value holds
    its own cue word (the extension word of a number, the name of a lab test). Only a phrase that holds the value once fits. Unfit when
    every such phrase speaks of another kind of document ("the defendant" in a study report, "the applicant" where nobody applies:
    common.fits_document)."""
    holding = [(text, value, marked) for text, value, marked in (_marked(phrase, _agreement(context) | words) for phrase in phrases) if text.count(value) == 1]
    if not holding:
        raise ValueError(f"no phrase in {context.lang} holds the value once: {words}")
    fitting = [(text, value, marked) for text, value, marked in holding if common.fits_document(text.replace(value, ""), context.document_type)]
    if not fitting:
        raise Unfit(f"every phrase of the value speaks of another kind of document than {context.document_type!r}")
    text, value, marked = way.rng.choice(fitting)
    return way.styled(inside(text, value, format, cue or marked))


def _carried(way: Way, context: Context, entity_id: str, carriers: Carriers, format: str, value: str, cue: str = "", **words: object) -> Made:
    """A placed value in its carrier: "label: value" on a field or cell layout, else a phrase of the language of the document.
    In the phrases "{v}" is the value; a phrase can build its own form of the value from `words` ("[{n} <{u} old>]")."""
    labels, phrases = carriers[context.lang]
    if context.field or context.cell:
        return _in_field(way, context, entity_id, value, format, labels, english=carriers.get(common.ENGLISH, ((), ()))[0])  # a format of one language has no English labels
    return _in_phrase(way, context, phrases, format, cue, v=value, **words)


def _free(way: Way, context: Context, entity_id: str, value: str, format: str, labels: Sequence[str] = (), cue: str = "",
          text: str | None = None, english: Sequence[str] = ()) -> Made:
    """A value that code finds at every occurrence. On a field or cell layout the cue is its field label (`labels`, with `english` for a
    sheet with English keys: _field_label). On the other layouts the value stands alone or in the syntax of its format (text), with the
    cue word of the format; a short value keeps "label: value" there too."""
    if context.field or context.cell or (text is None and len(value) < MIN_LENGTH):
        return _in_field(way, context, entity_id, value, format, labels, text, english)
    return way.styled(whole(value, format, cue) if text is None else inside(text, value, format, cue))


def _label(way: Way, context: Context, entity_id: str, labels: Sequence[str] = (), english: Sequence[str] = ()) -> str:
    """The cue of a value that _split builds: on a field or cell layout a field label of the format (labels, and english for a sheet with
    English keys), else of the entity type; none on the other layouts."""
    return _field_label(way, context, entity_id, labels, english=english) if context.field or context.cell else ""


def _tags(context: Context, tags: tuple[str, ...], in_english: tuple[str, ...] = ()) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The field labels of a machine format, for the document and in English (for a sheet with English keys): its tags (PID-5, BDAY, CTCM),
    which a file of every language writes the same way, and its names in English words (Patient Name), which only a document in English and
    a file with English keys show."""
    return (*tags, *(in_english if context.lang == common.ENGLISH else ())), (*tags, *in_english)


def _split(way: Way, segments: Sequence[tuple[str, str]], format: str, cue: str = "", head: str = "", tail: str = "") -> Made:
    """A value of labelled pieces. A segment is (text, entity type of the piece), with "" for the syntax between the pieces.
    `head` and `tail` stand around the value. A value of one segment is one span and has no parts."""
    text, parts = head, []
    for segment, entity_id in segments:
        if entity_id:
            parts.append(Part(len(text), len(text) + len(segment), taxonomy.ENTITY[entity_id].label_class, entity_id))
        text += segment
    return way.styled(Made(text + tail, len(head), len(text), format, cue, tuple(parts) if len(segments) > 1 else ()))


def _sheet_piece(context: Context, entity_ids: Sequence[str], label_class: str) -> str | None:
    """The piece of this class of the first of these entity types that the person already has on the sheet."""
    for entity_id in entity_ids:
        if entity_id in context.values:
            made = context.values[entity_id]
            return next(made.text[part.start:part.end] for part in pieces(entity_id, made) if part.label_class == label_class)
    return None


# ---------------------------------------------------------------------------------------------- PERSON_NAME

PATIENT_CARRIERS: Carriers = {
    "en": ((), ("the <patient> [{v}]", "the <applicant> [{v}]", "the <client>, [{v}],")),
    "fr": ((), ("{le} <patient{e}> [{v}]", "l'<intéressé{e}> [{v}]")),
    "es": ((), ("{el} <paciente> [{v}]", "{el} <interesad{oa}> [{v}]")),
    "de": ((), ("{der} <Patient{inn}> [{v}]", "{der} <Betroffene> [{v}]")),
    "it": ((), ("{il} <paziente> [{v}]", "l'<interessat{oa}> [{v}]")),
    "pt": ((), ("{oa} <paciente> [{v}]", "{oa} <requerente> [{v}]")),
}
TITLE_CARRIERS: Carriers = {
    "en": (("Name", "Signed by"), ("<{title}> [{v}]", "by <{title}> [{v}]")),
    "fr": (("Nom", "Signé par"), ("<{title}> [{v}]", "par <{title}> [{v}]")),
    "es": (("Nombre", "Firmado por"), ("<{title}> [{v}]", "por {el} <{title}> [{v}]")),
    "de": (("Name", "Unterzeichnet von"), ("<{title}> [{v}]", "{der} Unterzeichnende, <{title}> [{v}],")),
    "it": (("Nome", "Firmato da"), ("<{title}> [{v}]", "{il} <{title}> [{v}]")),
    "pt": (("Nome", "Assinado por"), ("<{title}> [{v}]", "{oa} <{title}> [{v}]")),
}
DEFENDANT_CARRIERS: Carriers = {
    "en": (("Defendant", "Suspect"), ("the <defendant> [{v}]", "the <accused>, [{v}],", "the <suspect> [{v}]")),
    "fr": (("Prévenu{e}", "Suspect{e}"), ("{le} <prévenu{e}> [{v}]", "{le} <suspect{e}>, [{v}],")),
    "es": (("Acusad{oa}", "Detenid{oa}"), ("{el} <acusad{oa}> [{v}]", "{el} <detenid{oa}>, [{v}],")),
    "de": (("Angeklagte{r}", "Beschuldigte{r}"), ("{der} <Angeklagte> [{v}]", "{der} <Beschuldigte>, [{v}],")),
    "it": (("Imputat{oa}", "Indagat{oa}"), ("l'<imputat{oa}> [{v}]", "l'<indagat{oa}>, [{v}],")),
    "pt": (("Acusad{oa}", "Suspeit{oa}"), ("{oa} <acusad{oa}> [{v}]", "{oa} <suspeit{oa}>, [{v}],")),
}
SHORTHAND_CARRIERS: Carriers = {
    "en": (("Pt", "Pt."), ("<pt.> [{v}]", "<pt> [{v}]")),
    "fr": (("Pt", "Pt."), ("<pt.> [{v}]", "{le} <pt> [{v}]")),
    "es": (("Pte.", "Pac."), ("<pte.> [{v}]", "<pac.> [{v}]")),
    "de": (("Pat.", "Pat.-Initialen"), ("<Pat.> [{v}]", "{der} <Pat.> [{v}]")),
    "it": (("Pz.", "Paz."), ("<pz.> [{v}]", "<paz.> [{v}]")),
    "pt": (("Pcte.", "Pac."), ("<pcte.> [{v}]", "<pac.> [{v}]")),
}


DOTTED_INITIALS = ("{given}.{family}.", "{given}. {family}.", "{given}{family}")  # the ways to write two initials


def _dotted_initials(way: Way, person: Person) -> str:
    return way.pick(DOTTED_INITIALS, (2, 1, 1)).format(given=_initial(person.given), family=_initial(person.family))


def _initial_and_surname(way: Way, person: Person) -> str:
    return f"{_initial(person.given)}. {person.family}"


def _given_and_initial(way: Way, person: Person) -> str:
    return f"{person.given} {_initial(person.family)}."


def _initial_is_a_title(context: Context) -> bool:
    """True if the initial of the given name before the surname reads as a title: the French "M. Hoffmann" is Monsieur Hoffmann, and the
    taxonomy keeps "M." outside every span."""
    return context.lang == "fr" and _initial(context.person.given) == "M"


# format -> (the value, its carriers). The labels of the entity type name initials: a surname or a given name with one initial has labels of its own.
TITLED_INITIALS, COURT_INITIALS = "initial + surname", "given name + initial (court and news style)"
INITIALS = _known("person_initials", {
    "initials with dots": (_dotted_initials, PATIENT_CARRIERS),
    TITLED_INITIALS: (_initial_and_surname, TITLE_CARRIERS),
    COURT_INITIALS: (_given_and_initial, DEFENDANT_CARRIERS),
    "clinical shorthand": (_dotted_initials, SHORTHAND_CARRIERS),
})


@maker("person_initials", serves=_home)
def person_initials(rng: random.Random, context: Context) -> Made:
    """The initials of the person, in a format whose words fit the domain of the document (no "the defendant" in a study report). The court
    style names a defendant: not for a person under the age of criminal responsibility. The surname with one initial follows a title in a
    sentence (not for a person under 16) and can stand under "Signed by" in a field (not for a person under 12). No surname with the
    initial M in French."""
    way, age, in_field = Way(rng, context, "person_initials"), common.age_in_years(context), context.field or context.cell
    no_surname_form = age < (SIGNING_AGE if in_field else common.TITLE_AGE) or _initial_is_a_title(context)
    usable = [description for description, (_, carriers) in INITIALS.items()
              if not (description == COURT_INITIALS and age < common.criminal_age(context.country)) and not (description == TITLED_INITIALS and no_surname_form)
              and any(common.fits_domain(words, context.domain) for words in carriers[context.lang][0 if in_field else 1])]
    if not usable:
        raise Unfit(f"person_initials: no format for a person of {age} years in a document of the domain {context.domain}")
    description = _pick(way, "person_initials", context, usable)
    value_of, carriers = INITIALS[description]
    return _carried(way, context, "person_initials", carriers, description, value_of(way, context.person))


# format -> lang -> the signing cues that stand before the name
SIGNING_CUES = _known("person_signature_block", {
    "US court style": {"en": ("/s/",)},
    "Spanish": {"es": ("Fdo.:", "Fdo.")},
    "German": {"de": ("gez.", "i. A.", "i. V.")},
    "sign-off line": {
        "en": ("Signed:", "Signed by:"), "fr": ("Signé :", "Signature :"), "es": ("Firmado:", "Firma:"),
        "de": ("Unterschrift:", "Unterzeichnet:"), "it": ("Firmato:", "Firma:"), "pt": ("Assinado:", "Assinatura:"),
    },
})


FOR_AN_ORGANISATION = frozenset({"i. A.", "i. V."})  # "im Auftrag", "in Vertretung": the person signs for the organisation where the person works
WORK_VALUES = common.WORK_VALUES  # only a person whose work the sheet shows signs for an organisation
SIGNING_AGE = 12  # the youngest age of a person who signs a document
SIGNED_NAME_WEIGHTS = {"full name": 2, "initial and surname": 1, "surname": 1}


@maker("person_signature_block", serves=_home, after=WORK_VALUES)
def person_signature_block(rng: random.Random, context: Context) -> Made:
    """The name as a signing form holds it. The signing cue stands before the name, outside the span. A child under 12 signs no document. No
    surname with the initial M in French. A cue of a person who signs for an organisation (FOR_AN_ORGANISATION) stands only before a
    person whose work the sheet shows (WORK_VALUES): a private client does not sign "i. A."."""
    if common.age_in_years(context) < SIGNING_AGE:
        raise Unfit(f"person_signature_block: a person under {SIGNING_AGE} years signs no document")
    way, person = Way(rng, context, "person_signature_block"), context.person
    description = _pick(way, "person_signature_block", context, [description for description, cues in SIGNING_CUES.items() if context.lang in cues])
    names = {"full name": _full_name(person)}
    if not _initial_is_a_title(context):
        names["initial and surname"] = f"{_initial(person.given)}. {person.family}"
    if description == "German":  # "gez. Keller": the surname alone
        names["surname"] = person.family
    at_work = any(entity_id in context.values for entity_id in WORK_VALUES)
    cues = [cue for cue in SIGNING_CUES[description][context.lang] if at_work or cue not in FOR_AN_ORGANISATION]
    name, cue = names[way.pick(tuple(names), [SIGNED_NAME_WEIGHTS[form] for form in names])], way.pick(cues)
    return _free(way, context, "person_signature_block", name, description, cue=cue.rstrip(" :"), text=f"{cue} {name}")


CARD_TITLES = {"en": {"M": ("MR",), "F": ("MRS", "MS", "MISS")}, "fr": {"M": ("M",), "F": ("MME", "MLLE")}}
CARD_TITLE_SHARE = 0.4  # share of the embossed names with a title before the name, where cards print one
TITLED, UNTITLED = "with a title", "without a title"
AIRLINE_TITLES = {"M": ("MR",), "F": ("MRS", "MS")}
CHILD_AIRLINE_TITLES, AIRLINE_CHILD_AGE = {"M": ("MSTR",), "F": ("MISS",)}, 12  # the title of a passenger under 12 years
EMBOSSED = "embossed card form"


def _surname_first(way: Way, person: Person) -> str:
    return f"{person.family.upper()} {person.given}"


def _surname_comma_given(way: Way, person: Person) -> str:
    return f"{person.family}, {person.given}"


def _embossed(way: Way, person: Person) -> str:
    """The name as a payment card holds it: upper case, no accents, the given name or its initial."""
    given, family = _machine_upper(person.given), _machine_upper(person.family)
    return f"{given if way.pick(('given name', 'initial'), (2, 1)) == 'given name' else given[0]} {family}"


def _lower_case_name(way: Way, person: Person) -> str:
    return _full_name(person).lower()


LISTED_NAMES = _known("person_name_listed_form", {
    "surname first, upper case": _surname_first, "surname, given": _surname_comma_given,
    EMBOSSED: _embossed, "all lower case in a chat": _lower_case_name,
})
# The bank messages of decision D40 (B3): a SWIFT MT103, a SWIFT MT940 and a BAI2 file write the name of a party in capitals without
# accents (_machine_upper), the surname or the given name first: 'BELLANDI GINEVRA', 'GINEVRA BELLANDI', 'G BELLANDI'. No message holds a
# name with a comma, in lower case or behind a title.
BANK_MESSAGES = frozenset({"banking_swift_mt103", "banking_mt940_statement", "banking_bai2_file"})
BANK_MESSAGE_NAMES = ("surname first, upper case", EMBOSSED)
if not BANK_MESSAGES <= set(taxonomy.DOCUMENT) or not set(BANK_MESSAGE_NAMES) <= set(LISTED_NAMES):
    raise ValueError("BANK_MESSAGES or BANK_MESSAGE_NAMES name a document type or a format that does not exist")


@maker("person_name_listed_form", serves=_home)
def person_name_listed_form(rng: random.Random, context: Context) -> Made:
    """The name in the form of a list, a card or a register. The title that a card prints before the name is outside the span; a person
    under 16 has none. In a bank message the name stands in capitals without accents and without a title (BANK_MESSAGES)."""
    way = Way(rng, context, "person_name_listed_form")
    in_message = context.document_type in BANK_MESSAGES
    description = _pick(way, "person_name_listed_form", context, BANK_MESSAGE_NAMES if in_message else LISTED_NAMES)
    name, text = LISTED_NAMES[description](way, context.person), None
    if in_message:
        name = _machine_upper(name)
    elif description == EMBOSSED and context.lang in CARD_TITLES:
        child = common.age_in_years(context) < common.TITLE_AGE
        if way.pick((TITLED, UNTITLED), (0, 1) if child else (CARD_TITLE_SHARE, 1 - CARD_TITLE_SHARE)) == TITLED:
            if child:
                raise Unfit(f"person_name_listed_form: a person under {common.TITLE_AGE} years has no title, as the first row of the column has")
            text = f"{rng.choice(CARD_TITLES[context.lang][context.person.sex])} {name}"
    return _free(way, context, "person_name_listed_form", name, description, text=text)


LDAP_UNITS = ("Users", "Staff", "People", "Employees", "Accounts")
LDAP_DOMAINS = (("corp", "example"), ("ad", "example"), ("intra", "example"), ("corp", "local"), ("office", "internal"))


UPPER_CASE, AS_WRITTEN, LOWER_CASE = "upper case", "as written", "lower case"


def _hl7_name(way: Way, context: Context) -> tuple[str, str]:
    name = f"{context.person.family}^{context.person.given}"
    return "{}", name.upper() if way.pick((UPPER_CASE, AS_WRITTEN), (0.7, 0.3)) == UPPER_CASE else name


def _gedcom_name(way: Way, context: Context) -> tuple[str, str]:
    return way.pick(("1 NAME {}", "{}"), (2, 1)), f"{context.person.given} /{context.person.family}/"


def _airline_name(way: Way, context: Context) -> tuple[str, str]:
    """SURNAME/GIVEN in A-Z without spaces, as a reservation record holds a name. The title follows the name, outside the span: MSTR or MISS
    for a passenger under 12 years."""
    person = context.person
    family, given = (re.sub(r"[^A-Z]", "", _machine_upper(name)) for name in (person.family, person.given))
    titles = CHILD_AIRLINE_TITLES if common.age_in_years(context) < AIRLINE_CHILD_AGE else AIRLINE_TITLES
    return f"{{}} {way.rng.choice(titles[person.sex])}", f"{family}/{given}"


def _mrz_name(way: Way, context: Context) -> tuple[str, str]:
    """SURNAME<<GIVEN<NAMES as in the name field of a machine-readable zone (ICAO 9303)."""
    family, given = (re.sub(r"[^A-Z]+", "<", _machine_upper(name).replace("'", "")).strip("<") for name in (context.person.family, context.person.given))
    return "{}", f"{family}<<{given}"


def _vcard_name(way: Way, context: Context) -> tuple[str, str]:
    return "N:{};;;", f"{context.person.family};{context.person.given}"


def _ldap_name(way: Way, context: Context) -> tuple[str, str]:
    first, second = way.rng.choice(LDAP_DOMAINS)
    syntax = f"CN={{}},OU={way.rng.choice(LDAP_UNITS)},DC={first},DC={second}"
    return syntax.lower() if way.pick((AS_WRITTEN, LOWER_CASE), (0.7, 0.3)) == LOWER_CASE else syntax, _full_name(context.person)


# format -> (the syntax around the name with "{}" at the place of the name, and the name), the tags of the format and its names in English (_tags)
MACHINE_NAMES = _known("person_name_machine_syntax", {
    "HL7 v2": (_hl7_name, ("PID-5", "PID.5"), ("Patient Name",)), "GEDCOM": (_gedcom_name, ("NAME", "1 NAME"), ()),
    "airline reservation": (_airline_name, ("PAX",), ("Passenger", "Passenger name")), "MRZ": (_mrz_name, ("MRZ",), ("MRZ name",)),
    "vCard": (_vcard_name, ("N", "vCard N"), ()), "LDAP": (_ldap_name, ("CN", "DN"), ("distinguishedName",)),
})


@maker("person_name_machine_syntax", serves=_home)
def person_name_machine_syntax(rng: random.Random, context: Context) -> Made:
    """The name part of a machine form. Property names, titles and trailing fields ("N:", ";;;", "CN=", ",OU=Users", "MRS") are outside the span."""
    way = Way(rng, context, "person_name_machine_syntax")
    description = _pick(way, "person_name_machine_syntax", context, MACHINE_NAMES)
    name_of, tags, in_english = MACHINE_NAMES[description]
    labels, english = _tags(context, tags, in_english)
    syntax, name = name_of(way, context)
    return _free(way, context, "person_name_machine_syntax", name, description, labels, text=None if syntax == "{}" else syntax.format(name), english=english)


def _glued_name(way: Way, person: Person) -> str:
    """Given name and surname glued with "_" or "-", as a file name holds them: in one order, with or without accents, in one case."""
    words = [_words(person.given), _words(person.family)]
    if way.pick(("given name first", "surname first"), (0.7, 0.3)) == "surname first":
        words.reverse()
    name = way.pick(("_", "-")).join("".join(char for char in word if char.isalnum()) for part in words for word in part)
    if way.pick((AS_WRITTEN, "without accents")) == "without accents":
        name = latin(name)
    return name.lower() if way.pick((AS_WRITTEN, LOWER_CASE), (0.7, 0.3)) == LOWER_CASE else name


# lang -> file names with "[]" at the place of the name
FILE_NAMES = {
    "en": ("CV_[]_{year}.pdf", "CV_[].pdf", "[]_resume.pdf", "contract_[].docx", "scan_[].pdf", "[]_passport.jpg", "offer_letter_[].pdf"),
    "fr": ("CV_[]_{year}.pdf", "CV_[].pdf", "contrat_[].docx", "[]_bulletin_paie.pdf", "scan_[].pdf", "attestation_[].pdf"),
    "es": ("CV_[]_{year}.pdf", "CV_[].pdf", "contrato_[].docx", "[]_nomina.pdf", "escaneo_[].pdf", "certificado_[].pdf"),
    "de": ("Lebenslauf_[]_{year}.pdf", "Lebenslauf_[].pdf", "Vertrag_[].docx", "[]_Zeugnis.pdf", "Scan_[].pdf", "Bewerbung_[].pdf"),
    "it": ("CV_[]_{year}.pdf", "CV_[].pdf", "contratto_[].docx", "[]_busta_paga.pdf", "scansione_[].pdf", "certificato_[].pdf"),
    "pt": ("CV_[]_{year}.pdf", "CV_[].pdf", "contrato_[].docx", "[]_recibo.pdf", "digitalizacao_[].pdf", "declaracao_[].pdf"),
}
# lang -> the computer names with "[]" at the place of the name
DEVICE_NAMES = {
    "en": ("[]-MacBook-Pro", "[]-MacBook-Air", "[]-iPhone", "[]-iPad", "[]-Mac-mini", "[]-PC", "[]-Laptop", "[]-ThinkPad"),
    "de": ("[]-MacBook-Pro", "[]-MacBook-Air", "[]-iPhone", "[]-iPad", "[]-PC", "[]-Laptop", "[]-ThinkPad"),
    "fr": ("MacBook-Pro-de-[]", "MacBook-Air-de-[]", "iPhone-de-[]", "PC-de-[]", "Portable-de-[]", "ThinkPad-de-[]"),
    "es": ("MacBook-Pro-de-[]", "MacBook-Air-de-[]", "iPhone-de-[]", "PC-de-[]", "Portatil-de-[]", "ThinkPad-de-[]"),
    "it": ("MacBook-Pro-di-[]", "MacBook-Air-di-[]", "iPhone-di-[]", "PC-di-[]", "Portatile-di-[]", "ThinkPad-di-[]"),
    "pt": ("MacBook-Pro-de-[]", "MacBook-Air-de-[]", "iPhone-de-[]", "PC-de-[]", "Notebook-de-[]", "ThinkPad-de-[]"),
}
POSSESSIVE_DEVICE_NAMES = frozenset({"en", "de"})  # "Ginevras-MacBook-Pro": the name piece is the possessive of the owner
LOCAL_DOMAIN_SHARE = 0.4  # share of the computer names with ".local" at the end
PHONE_NAMES = {
    "en": ("[]'s iPhone", "[]'s Galaxy S23", "[]'s AirPods"), "fr": ("iPhone de []", "Galaxy de []", "iPad de []"),
    "es": ("iPhone de []", "Galaxy de []", "iPad de []"), "de": ("iPhone von []", "Galaxy von []", "iPad von []"),
    "it": ("iPhone di []", "Galaxy di []", "iPad di []"), "pt": ("iPhone de []", "Galaxy de []", "iPad de []"),
}
WIFI_NAMES = {
    "en": ("[] Family WiFi", "The [] Family", "[]-Home-5G"), "fr": ("Famille []", "Wifi-[]", "Maison []"),
    "es": ("Familia []", "WiFi []", "Casa []"), "de": ("Familie []", "WLAN []", "FRITZ!Box []"),
    "it": ("Famiglia []", "WiFi []", "Casa []"), "pt": ("Família []", "WiFi []", "Casa []"),
}
# format -> lang -> the field labels of the format
IDENTIFIER_LABELS = _known("person_name_in_identifier", {
    "file name": {"en": ("Attachment", "File name", "Filename", "Attached file"), "fr": ("Pièce jointe", "Nom du fichier", "Fichier"),
                  "es": ("Adjunto", "Archivo adjunto", "Nombre del archivo"), "de": ("Anhang", "Dateiname", "Anlage"),
                  "it": ("Allegato", "Nome file", "Nome del file"), "pt": ("Anexo", "Nome do anexo", "Documento anexo")},
    "device name": {"en": ("Hostname", "Computer name", "Device name"), "fr": ("Nom d'hôte", "Nom de l'ordinateur", "Nom de l'appareil"),
                    "es": ("Nombre del equipo", "Nombre de host", "Nombre del dispositivo"), "de": ("Hostname", "Rechnername", "Gerätename"),
                    "it": ("Nome host", "Nome computer", "Nome del dispositivo"), "pt": ("Nome do computador", "Hostname", "Nome do dispositivo")},
    "phone name": {"en": ("Device name", "Bluetooth name", "Phone name"), "fr": ("Nom de l'appareil", "Nom Bluetooth", "Nom du téléphone"),
                   "es": ("Nombre del dispositivo", "Nombre Bluetooth", "Nombre del teléfono"), "de": ("Gerätename", "Bluetooth-Name", "Name des Telefons"),
                   "it": ("Nome del dispositivo", "Nome Bluetooth", "Nome del telefono"), "pt": ("Nome do dispositivo", "Nome Bluetooth", "Nome do aparelho")},
    "Wi-Fi name": {"en": ("SSID", "Wi-Fi network", "Network name"), "fr": ("SSID", "Réseau Wi-Fi", "Nom du réseau"),
                   "es": ("SSID", "Red Wi-Fi", "Nombre de la red"), "de": ("SSID", "WLAN-Name", "Netzwerkname"),
                   "it": ("SSID", "Rete Wi-Fi", "Nome della rete"), "pt": ("SSID", "Rede Wi-Fi", "Nome da rede")},
})


def _phone_owner(way: Way, person: Person) -> str:
    return _main_word(person.given)


def _network_owner(way: Way, person: Person) -> str:
    return person.family


# format -> (lang -> the identifiers with "[]" at the place of the name, the name part)
IDENTIFIER_NAMES = {"file name": (FILE_NAMES, _glued_name), "phone name": (PHONE_NAMES, _phone_owner), "Wi-Fi name": (WIFI_NAMES, _network_owner)}


@maker("person_name_in_identifier", serves=_home)
def person_name_in_identifier(rng: random.Random, context: Context) -> Made:
    """The name part of a file name, a device name or a network name, inside the string around it. A computer name is a
    host name: the name is a PERSON_NAME piece and the rest are HOSTNAME pieces (hostname_personal_device)."""
    way = Way(rng, context, "person_name_in_identifier")
    description = _pick(way, "person_name_in_identifier", context, IDENTIFIER_LABELS)
    labels, english = IDENTIFIER_LABELS[description][context.lang], IDENTIFIER_LABELS[description][common.ENGLISH]
    if description == "device name":
        before, after = rng.choice(DEVICE_NAMES[context.lang]).split("[]")
        after += ".local" if way.pick(("host name alone", ".local"), (1 - LOCAL_DOMAIN_SHARE, LOCAL_DOMAIN_SHARE)) == ".local" else ""
        given = latin(_main_word(context.person.given)) + ("s" if context.lang in POSSESSIVE_DEVICE_NAMES else "")  # a computer name holds no accents
        segments = ((before, "hostname_personal_device"), (given, "person_name_in_identifier"), (after, "hostname_personal_device"))
        return _split(way, [segment for segment in segments if segment[0]], description, _label(way, context, "person_name_in_identifier", labels, english))
    identifiers, name_of = IDENTIFIER_NAMES[description]
    name = name_of(way, context.person)
    fitting = [text for text in (identifier.replace("[]", name).format(year=context.today.year) for identifier in identifiers[context.lang]) if text.count(name) == 1]
    if not fitting:  # the Wi-Fi name "Ho-Home-5G" holds the surname "Ho" twice
        raise ValueError(f"person_name_in_identifier: every {description} in {context.lang} holds the name {name!r} more than once")
    return _free(way, context, "person_name_in_identifier", name, description, labels, text=rng.choice(fitting), english=english)


# ---------------------------------------------------------------------------------------------- EMAIL

RESERVED_DOMAINS = ("example.com", "example.org", "example.net", "mail.example", "post.example", "webmail.test")
RESERVED_DOMAIN_SHARE = 0.12
CAPITAL_LOCAL_SHARE = 0.06  # share of the addresses that people write with capitals: Ginevra.Bellandi@...
LOCAL_PATTERNS = ("{g}.{s}", "{g}.{s}", "{g}{s}", "{i}{s}", "{g}_{s}", "{s}.{g}", "{i}.{s}", "{g}-{s}")
MAIL_TAGS = ("shop", "news", "bank", "amazon", "netflix", "travel", "work", "spam", "newsletter", "promo")
SURNAME_PARTICLES = frozenset("de del della di da das do dos du des le la las los el van von der den zu y e te ten ter".split())
# lang -> kind of mailbox -> local parts
ROLE_WORDS = {
    "en": {"role": ("info", "contact", "office", "hello", "enquiries", "admin"), "no reply": ("noreply", "no-reply", "donotreply")},
    "fr": {"role": ("contact", "accueil", "info", "secretariat", "direction"), "no reply": ("noreply", "no-reply", "ne-pas-repondre")},
    "es": {"role": ("info", "contacto", "administracion", "oficina", "hola"), "no reply": ("noreply", "no-reply", "no-responder")},
    "de": {"role": ("info", "kontakt", "office", "service", "post"), "no reply": ("noreply", "no-reply", "nicht-antworten")},
    "it": {"role": ("info", "contatti", "segreteria", "amministrazione", "ufficio"), "no reply": ("noreply", "no-reply", "non-rispondere")},
    "pt": {"role": ("geral", "info", "contacto", "contato", "atendimento"), "no reply": ("noreply", "no-reply", "nao-responda")},
}
# The mailbox of a team stands in the documents of the work of that team: team -> (lang -> its words, the domains of these documents).
# Sheet reading of round 4: "jobs@" on the schedule of a motor policy, "sales@" on another; on the plan 7 of 45 role mailboxes were the
# mailbox of a team that the document has nothing to do with.
TEAM_WORDS = {
    "billing": ({"en": ("billing", "accounts"), "fr": ("facturation", "comptabilite"), "es": ("facturacion", "contabilidad"), "de": ("buchhaltung",),
                 "it": ("fatturazione", "contabilita"), "pt": ("faturacao", "contabilidade")},
                frozenset({"payments", "banking", "utilities", "telecom", "tax", "health", "pharmacy", "insurance", "retail", "legal", "real_estate",
                           "company_registry", "logistics", "automotive", "education", "travel", "investment"})),
    "staff": ({"en": ("hr", "jobs"), "fr": ("rh",), "es": ("rrhh",), "de": ("personal", "bewerbung"), "it": ("personale",), "pt": ("rh",)},
              frozenset({"hr", "payroll", "recruitment", "workplace"})),
    "support": ({"en": ("support",), "fr": ("sav",), "es": ("soporte",), "de": ("support",), "it": ("assistenza",), "pt": ("suporte",)},
                frozenset({"support", "software", "devops", "it_helpdesk", "telecom", "retail", "smart_home", "gaming", "security", "travel", "logistics",
                           "utilities", "banking", "payments", "crypto", "gambling", "insurance", "automotive"})),
    "sales": ({"en": ("sales",), "fr": ("commercial",), "es": ("ventas",), "de": ("vertrieb",), "it": ("commerciale",), "pt": ("comercial",)},
              frozenset({"retail", "marketing", "company_registry", "real_estate", "automotive", "travel", "logistics", "adtech"})),
}
HOST_NAME = re.compile(r"([a-z0-9-]+\.)+[a-z]{2,}")
VERP_PREFIXES = ("bounce+", "bounces+", "return-", "news-bounces+")
SENDER_HOSTS = ("news", "mail", "em", "bounce", "lists", "mailer")
MAIL_SUBJECTS = {"en": ("Invoice", "Request", "Question"), "fr": ("Facture", "Demande", "Question"), "es": ("Factura", "Consulta", "Solicitud"),
                 "de": ("Rechnung", "Anfrage", "Frage"), "it": ("Fattura", "Richiesta", "Domanda"), "pt": ("Fatura", "Pedido", "Consulta")}
ADDRESS_PARAMETERS = ("email", "email", "e", "mail", "user_email")  # "email" twice: it is the most frequent name
RESERVATION_ADDRESS = re.compile(r"[a-z0-9._-]+@[a-z0-9.-]+")  # the characters that the reservation syntax can write
RESERVATION_CODES = str.maketrans({"@": "//", "_": "..", "-": "./"})


# lang -> the word for the at sign, and for a dot of the domain, as a person says them
AT_WORDS = {"en": "at", "fr": "arobase", "es": "arroba", "de": "at", "it": "chiocciola", "pt": "arroba"}
DOT_WORDS = {"en": "dot", "fr": "point", "es": "punto", "de": "Punkt", "it": "punto", "pt": "ponto"}


def _in_words(address: str, lang: str) -> str:
    """An address as a person says it, or types it so that no program reads it: "tessa.morgan at example dot org". The at sign and each dot
    of the domain are a word of the language; the local part stays as it is written."""
    local, _, domain = address.partition("@")
    return f"{local} {AT_WORDS[lang]} {domain.replace('.', f' {DOT_WORDS[lang]} ')}"


def written_address(value: str, lang: str) -> str:
    """The address that an e-mail value of a sheet names: the value itself, or the address that a value in words spells (_in_words). A maker
    that builds on the address of the sheet (a link, a token, the domain of the organisation) reads it through this function."""
    if "@" in value:
        return value
    local, _, domain = value.partition(f" {AT_WORDS[lang]} ")
    return f"{local}@{domain.replace(f' {DOT_WORDS[lang]} ', '.')}"


def _surname_word(family: str) -> str:
    """The word that an address keeps of a long surname: its longest word that is no particle ("Fuente" of "de la Fuente").
    A surname whose words are all short keeps every word ("de Sá", "Du Ry", "De la O")."""
    longest = max((word for word in _words(family) if word.lower() not in SURNAME_PARTICLES), key=len, default="")
    return longest if len(ascii_lower(longest)) >= 3 else family


def _local_names(rng: random.Random, person: Person) -> dict[str, str]:
    """Given name, surname and initial as they stand in an address: ASCII; the whole name, the first given name or the main word of the surname."""
    given = ascii_lower(rng.choice((person.given, _words(person.given)[0])))
    family = ascii_lower(rng.choice((person.family, person.family, _surname_word(person.family))))
    if not given or not family:
        raise Unfit(f"the name {person.given!r} {person.family!r} has no ASCII form")
    if rng.random() < CAPITAL_LOCAL_SHARE:
        given, family = given.capitalize(), family.capitalize()
    return {"g": given, "s": family, "i": given[0]}


def _name_local(rng: random.Random, person: Person, patterns: tuple[str, ...] = LOCAL_PATTERNS) -> str:
    names = _local_names(rng, person)
    return rng.choice(patterns).format(**names)


def _personal_domain(rng: random.Random, context: Context) -> str:
    """A reserved domain for a minority, else a pooled domain. A pool entry that is no host name ("iol.pt.") is left out."""
    if rng.random() < RESERVED_DOMAIN_SHARE:
        return rng.choice(RESERVED_DOMAINS)
    return rng.choice([domain for domain in context.pools["email_domain"] if HOST_NAME.fullmatch(domain)])


def _organisation_domain(rng: random.Random, context: Context) -> str:
    """The domain name of the organisation of the document (common.organisation_domain): of the organisation that the sheet holds, so that a
    document shows one organisation with its own domain; else of the one pooled company that stands for it in every maker module
    (common.own_companies). Unfit when the sheet holds no organisation and no company of the pool fits the domain."""
    name = common.sheet_organisation(context) or rng.choice(common.own_companies(context))
    return common.organisation_domain(name, context.country)


def _personal_address(context: Context, digits: bool = False) -> str:
    """The personal address of the person, the same in every maker (common.owned). With digits: the birth year of the
    person in two or four digits, or a free number, after the name."""
    rng, birth = owned(context.person, "email_address_personal"), context.person.birth
    local, domain = _name_local(rng, context.person), _personal_domain(rng, context)
    number = rng.choice((f"{birth.year % 100:02d}", str(birth.year), str(rng.randint(1, 999))))
    return f"{local}{number if digits else ''}@{domain}"


@maker("email_address_personal", serves=_home)
def email_address_personal(rng: random.Random, context: Context) -> Made:
    """The personal address of the person. With a display name ("Ana Ruiz <ana.ruiz@...>") the name is a PERSON_NAME piece and
    the address an EMAIL piece. A tag after a plus sign is the choice of one adult for one service: no address of a cell has it (every
    row of a column takes the format of the first row; dry run of round 4: the four pupils of a class list had "+netflix", "+newsletter",
    "+work", "+newsletter"), and no address of a child. An address in words is one EMAIL value over the whole phrase (_in_words)."""
    way = Way(rng, context, "email_address_personal")
    tagged = () if context.cell or common.age_in_years(context) < common.WORKING_AGE else ("plus tag",)
    description = _pick(way, "email_address_personal", context, ("name-based", "name + digits", *tagged, "with display name", IN_WORDS))
    address = _personal_address(context, digits=description == "name + digits")
    if description == IN_WORDS:
        address = _in_words(address, context.lang)
    if description == "plus tag":
        address = address.replace("@", f"+{rng.choice(MAIL_TAGS)}@")
    if description == "with display name":
        segments = ((_full_name(context.person), "person_full_name"), (" <", ""), (address, "email_address_personal"), (">", ""))
        return _split(way, segments, description, _label(way, context, "email_address_personal"))
    return _free(way, context, "email_address_personal", address, description)


WORK_LOCALS = _known("email_address_work", {"first.last at a company domain": ("{g}.{s}",), "initial + surname": ("{i}{s}", "{i}.{s}"),
                                            IN_WORDS: ("{g}.{s}", "{i}{s}", "{i}.{s}")})


@maker("email_address_work", serves=_home, after=common.ORGANISATION_TYPES)
def email_address_work(rng: random.Random, context: Context) -> Made:
    """The work address of the person, under the domain of the organisation of the sheet; else the employer is the same in every maker
    (common.owned). A person under 16 has no employer."""
    if common.age_in_years(context) < common.WORKING_AGE:
        raise Unfit(f"email_address_work: the person is under {common.WORKING_AGE} years old")
    way = Way(rng, context, "email_address_work")
    description = _pick(way, "email_address_work", context, WORK_LOCALS)
    employer = owned(context.person, "email_address_work")
    domain = _organisation_domain(employer, context)
    address = f"{_name_local(employer, context.person, WORK_LOCALS[description])}@{domain}"
    return _free(way, context, "email_address_work", _in_words(address, context.lang) if description == IN_WORDS else address, description)


ROLE_KINDS = _known("email_role_mailbox", {"role": "role", "team": "team", "no reply": "no reply", "fr": "role"})


@maker("email_role_mailbox", serves=_home, after=common.ORGANISATION_TYPES)
def email_role_mailbox(rng: random.Random, context: Context) -> Made:
    """A mailbox of an office or a team of the organisation that the sheet names, under the domain of that organisation: a sheet without
    an organisation holds none (Unfit; a mailbox of a firm that the document does not name is the mailbox of nobody). The team is one
    that the documents of the domain write to (TEAM_WORDS). A field of a form, a table or a file is an address to write to: it holds
    no mailbox that takes no reply ("Contact e-mail: no-reply@...")."""
    way = Way(rng, context, "email_role_mailbox")
    under_a_label = context.field or context.cell
    name = common.sheet_organisation(context)
    if name is None and context.document_type:
        raise Unfit("email_role_mailbox: the sheet names no organisation that the mailbox belongs to")
    teams = [word for by_lang, domains in TEAM_WORDS.values() if not context.domain or context.domain in domains for word in by_lang[context.lang]]
    kinds = [kind for kind, words in ROLE_KINDS.items() if not (under_a_label and words == "no reply") and (words != "team" or teams)]
    description = _pick(way, "email_role_mailbox", context, kinds)
    local = rng.choice(teams if ROLE_KINDS[description] == "team" else ROLE_WORDS[context.lang][ROLE_KINDS[description]])
    return _free(way, context, "email_role_mailbox", f"{local}@{common.organisation_domain(name, context.country) if name else _organisation_domain(rng, context)}",
                 description)


def _mailto_address(way: Way, context: Context, address: str) -> tuple[str, str]:
    subject = f"?subject={way.rng.choice(MAIL_SUBJECTS[context.lang])}" if way.rng.random() < 0.3 else ""
    return f"mailto:{{}}{subject}", address


def _url_parameter_address(way: Way, context: Context, address: str) -> tuple[str, str]:
    return f"{way.pick(("?", "&"))}{way.pick(ADDRESS_PARAMETERS)}={{}}", quote(address, safe="")


def _return_path(way: Way, context: Context, address: str) -> tuple[str, str]:
    """The address of the recipient inside the bounce address of a sender (VERP): "=" stands for its "@"."""
    rng = way.rng
    bounce = f"{rng.choice(VERP_PREFIXES)}{address.replace('@', '=')}@{rng.choice(SENDER_HOSTS)}.{_organisation_domain(rng, context)}"
    return way.pick(("Return-Path: <{}>", "{}"), (2, 1)), bounce


def _reservation_address(way: Way, context: Context, address: str) -> tuple[str, str]:
    """The address in a reservation record (SSR CTCE): capitals, "//" for "@", ".." for "_", "./" for "-"."""
    return "SSR CTCE {}", address.translate(RESERVATION_CODES).upper()


# format -> (the syntax around the address with "{}" at its place, and the address in the form of the format), and the field labels of the format
HEADER_ADDRESSES = _known("email_in_url_or_header", {
    "mailto link": (_mailto_address, ("mailto", "href")), "URL parameter": (_url_parameter_address, ("email", "e-mail")),
    "rewritten return path": (_return_path, ("Return-Path", "Envelope-From")),
    "airline reservation syntax (SSR CTCE), // for @": (_reservation_address, ("SSR CTCE", "CTCE")),
})
SHEET_ADDRESSES = ("email_address_personal", "email_address_work", "email_role_mailbox")


@maker("email_in_url_or_header", serves=_home, after=(*SHEET_ADDRESSES, *common.ORGANISATION_TYPES))
def email_in_url_or_header(rng: random.Random, context: Context) -> Made:
    """The e-mail address of the sheet, else the personal address of the person, in the form that a link, a header or a
    reservation record holds. "mailto:", "?email=" and "SSR CTCE" are outside the span. The reservation syntax has no form
    for a plus sign or a capital letter: such an address takes another format. Code inserts a long unbroken string."""
    way = Way(rng, context, "email_in_url_or_header")
    address = written_address(_sheet_piece(context, SHEET_ADDRESSES, "EMAIL") or _personal_address(context), context.lang)
    usable = [description for description in HEADER_ADDRESSES if not description.startswith("airline") or RESERVATION_ADDRESS.fullmatch(address)]
    description = _pick(way, "email_in_url_or_header", context, usable)
    form_of, labels = HEADER_ADDRESSES[description]
    syntax, value = form_of(way, context, address)
    made = _free(way, context, "email_in_url_or_header", value, description, labels, text=None if syntax == "{}" else syntax.format(value), english=labels)
    return replace(made, insert=max(map(len, made.text.split())) > INSERT_LENGTH)


# ---------------------------------------------------------------------------------------------- PHONE

# The area codes of the numbering plans by the region of the home (the lead's decision D19): a number with an area code has a code of the
# region where the person lives (pilot 3: 9 of 12 documents with places that disagree showed a phone of another region, as "021" Lausanne
# for a home in Sursee). The key is the code of the state or province of the place pool in the US and Canada, else the name of the region
# of the home (common.Area.region). An entry is the area code without the trunk zero; digits after a space are the first digits of the
# line where the plan fixes them ("20 7": London numbers start 020 7). The tables hold the codes of the larger towns of each region, from
# the national numbering plans.
REGION_AREAS = {
    "US": {
        "AL": ("205", "251", "334"), "AK": ("907",), "AZ": ("602", "480", "520"), "AR": ("501", "479"), "CA": ("213", "415", "310", "619", "916"),
        "CO": ("303", "720", "719"), "CT": ("203", "860"), "DE": ("302",), "DC": ("202",), "FL": ("305", "407", "813", "904"),
        "GA": ("404", "770", "912"), "HI": ("808",), "ID": ("208",), "IL": ("312", "773", "217"), "IN": ("317", "219", "812"), "IA": ("515", "319"),
        "KS": ("316", "785", "913"), "KY": ("502", "859"), "LA": ("504", "225", "318"), "ME": ("207",), "MD": ("410", "301"),
        "MA": ("617", "508", "413"), "MI": ("313", "616", "517"), "MN": ("612", "651", "218"), "MS": ("601", "228"), "MO": ("314", "816", "417"),
        "MT": ("406",), "NE": ("402", "308"), "NV": ("702", "775"), "NH": ("603",), "NJ": ("201", "609", "973"), "NM": ("505", "575"),
        "NY": ("212", "718", "518", "716"), "NC": ("919", "704", "336"), "ND": ("701",), "OH": ("216", "614", "513"), "OK": ("405", "918"),
        "OR": ("503", "541"), "PA": ("215", "412", "717"), "RI": ("401",), "SC": ("803", "843", "864"), "SD": ("605",), "TN": ("615", "901", "865"),
        "TX": ("512", "713", "214", "210"), "UT": ("801", "435"), "VT": ("802",), "VA": ("804", "703", "757"), "WA": ("206", "509", "253"),
        "WV": ("304",), "WI": ("414", "608", "920"), "WY": ("307",),
    },
    "CA": {
        "ON": ("416", "647", "437", "905", "289", "365", "519", "226", "613", "343", "705", "249", "807"), "BC": ("250", "778", "236"),
        "AB": ("403", "587", "780", "825"), "MB": ("204", "431"), "SK": ("306", "639"), "NS": ("902", "782"), "PE": ("902", "782"), "NB": ("506",),
        "NL": ("709",), "YT": ("867",), "NT": ("867",), "NU": ("867",),
    },
    "QC": {
        "Montréal": ("514", "438"), **dict.fromkeys(("Laval", "Montérégie", "Laurentides", "Lanaudière"), ("450", "579")),
        **dict.fromkeys(("Outaouais", "Abitibi-Témiscamingue", "Mauricie", "Estrie", "Centre-du-Québec", "Nord-du-Québec"), ("819", "873")),
        "Capitale-Nationale": ("418", "581", "367"),
        **dict.fromkeys(("Chaudière-Appalaches", "Saguenay–Lac-Saint-Jean", "Bas-Saint-Laurent", "Gaspésie–Îles-de-la-Madeleine", "Côte-Nord"), ("418", "581")),
    },
    "GB": {
        "Greater London": ("20 7", "20 8", "20 3"), "Greater Manchester": ("161",), "West Midlands": ("121",), "Merseyside": ("151",),
        "West Yorkshire": ("113", "1274", "1924", "1484"), "South Yorkshire": ("114", "1302", "1226"), "Tyne and Wear": ("191",),
        "Nottinghamshire": ("115", "1623"), "Leicestershire": ("116",), "Berkshire": ("118", "1753", "1635"),
        "Scotland": ("131", "141", "1224", "1382", "1463", "1786", "1738"), "Wales": ("29 2", "1792", "1633", "1978", "1970", "1267"),
        "Northern Ireland": ("28 90", "28 92", "28 71", "28 37", "28 30"), "County Antrim": ("28 90", "28 92"),
        "England": ("117", "1482", "1432", "1572"), "North Yorkshire": ("1904", "1423", "1723"), "Cumbria": ("1228", "1539", "1229"),
        "Hampshire": ("23 80", "23 92", "1962", "1256"), "Devon": ("1392", "1752", "1803", "1271"), "Gloucestershire": ("1452", "1242", "1285", "1453"),
        "Oxfordshire": ("1865", "1295", "1235", "1993"), "Suffolk": ("1473", "1284", "1502"), "Dorset": ("1202", "1305"),
        "Cornwall": ("1872", "1726", "1736", "1637", "1326"), "Norfolk": ("1603", "1553", "1493"), "Somerset": ("1823", "1225", "1935", "1749"),
        "Kent": ("1622", "1227", "1304", "1233", "1892"), "Wiltshire": ("1793", "1722", "1249"), "Lancashire": ("1772", "1253", "1524", "1254", "1282"),
        "Northumberland": ("1670", "1665", "1434", "1289"), "Derbyshire": ("1332", "1246", "1629", "1298"), "East Sussex": ("1273", "1323", "1424"),
        "Cambridgeshire": ("1223", "1733", "1353", "1480"), "Lincolnshire": ("1522", "1205", "1476", "1472"), "Cheshire": ("1244", "1270", "1625", "1925"),
        "Durham": ("191", "1325"), "Essex": ("1245", "1206", "1702", "1268"), "Fife": ("1592", "1383", "1334"), "Shropshire": ("1743", "1952", "1584"),
        "West Sussex": ("1243", "1903", "1293", "1403"), "Staffordshire": ("1782", "1785", "1543", "1283"), "Worcestershire": ("1905", "1527", "1562"),
        "Buckinghamshire": ("1296", "1494", "1908"), "Bedfordshire": ("1234", "1582"), "Surrey": ("1483", "1372", "1737", "1932"),
        "Gwynedd": ("1248", "1286", "1766"), "Northamptonshire": ("1604", "1536"), "Pembrokeshire": ("1437", "1834", "1646"),
        "Powys": ("1874", "1597", "1686", "1938"), "Hertfordshire": ("1727", "1923", "1438", "1992"), "Warwickshire": ("1926", "1789", "1788"),
        "Orkney Islands": ("1856",), "Shetland Islands": ("1595",),
    },
    "IE": {
        "Dublin": ("1",), "Dublin City": ("1",), "Cork": ("21",), "Limerick": ("61",), "Galway": ("91",), "Waterford": ("51",), "Kerry": ("66", "64"),
        "Clare": ("65",), "Tipperary": ("52", "504", "67"), "Kilkenny": ("56",), "Wexford": ("53",), "Carlow": ("59",), "Kildare": ("45",),
        "Wicklow": ("404", "1"), "Meath": ("46",), "Louth": ("41", "42"), "Westmeath": ("44", "90"), "Offaly": ("57",), "Laois": ("57",),
        "Longford": ("43",), "Cavan": ("49",), "Monaghan": ("47",), "Donegal": ("74",), "Sligo": ("71",), "Leitrim": ("71",), "Roscommon": ("90",),
        "Mayo": ("94", "96", "98"),
    },
    "AU": {  # the area code and the first digit of the line
        "New South Wales": ("2 9", "2 8", "2 4", "2 6"), "Australian Capital Territory": ("2 6",), "Victoria": ("3 9", "3 8", "3 5"), "Tasmania": ("3 6",),
        "Queensland": ("7 3", "7 4", "7 5"), "South Australia": ("8 8", "8 7"), "Western Australia": ("8 9", "8 6"), "Northern Territory": ("8 89", "8 79"),
    },
    "FR": {  # the zone of the département: 01 Île-de-France, 02 north-west, 03 north-east, 04 south-east, 05 south-west; four digits overseas
        **dict.fromkeys(("Paris", "Hauts-de-Seine", "Seine-Saint-Denis", "Val-de-Marne", "Seine-et-Marne", "Yvelines", "Essonne", "Val-d'Oise"), ("1",)),
        **dict.fromkeys(("Côtes-d'Armor", "Finistère", "Ille-et-Vilaine", "Morbihan", "Calvados", "Eure", "Manche", "Orne", "Seine-Maritime", "Loire-Atlantique",
                         "Maine-et-Loire", "Mayenne", "Sarthe", "Vendée", "Cher", "Eure-et-Loir", "Indre", "Indre-et-Loire", "Loir-et-Cher", "Loiret"), ("2",)),
        **dict.fromkeys(("Aisne", "Nord", "Oise", "Pas-de-Calais", "Somme", "Ardennes", "Aube", "Marne", "Haute-Marne", "Meurthe-et-Moselle", "Meuse", "Moselle",
                         "Bas-Rhin", "Haut-Rhin", "Vosges", "Côte-d'Or", "Doubs", "Jura", "Nièvre", "Haute-Saône", "Saône-et-Loire", "Yonne",
                         "Territoire de Belfort"), ("3",)),
        **dict.fromkeys(("Ain", "Allier", "Ardèche", "Cantal", "Drôme", "Isère", "Loire", "Haute-Loire", "Puy-de-Dôme", "Rhône", "Savoie", "Haute-Savoie",
                         "Alpes-de-Haute-Provence", "Hautes-Alpes", "Alpes-Maritimes", "Bouches-du-Rhône", "Var", "Vaucluse", "Corse-du-Sud", "Haute-Corse",
                         "Aude", "Gard", "Hérault", "Lozère", "Pyrénées-Orientales"), ("4",)),
        **dict.fromkeys(("Charente", "Charente-Maritime", "Corrèze", "Creuse", "Dordogne", "Gironde", "Landes", "Lot-et-Garonne", "Pyrénées-Atlantiques",
                         "Deux-Sèvres", "Vienne", "Haute-Vienne", "Ariège", "Aveyron", "Haute-Garonne", "Gers", "Lot", "Hautes-Pyrénées", "Tarn",
                         "Tarn-et-Garonne"), ("5",)),
        "La Réunion": ("262",), "Mayotte": ("269",), "Guadeloupe": ("590",), "Martinique": ("596",), "Guyane": ("594",),
    },
    "BE": {
        "Bruxelles-Capitale": ("2",), "Brabant wallon": ("10", "67", "2"), "Hainaut": ("71", "65", "64", "69", "68", "56"), "Liège": ("4", "87", "85", "19"),
        "Luxembourg": ("63", "61", "84"), "Namur": ("81", "82", "83"),
    },
    "CH_DE": {
        "Zürich": ("44", "43", "52"), "Bern": ("31", "33", "34", "32"), "Schwyz": ("41", "55"), "Glarus": ("55",), "Freiburg": ("26",),
        **dict.fromkeys(("Luzern", "Uri", "Obwalden", "Nidwalden", "Zug"), ("41",)), "Solothurn": ("32", "62"), "Basel-Stadt": ("61",),
        "Basel-Landschaft": ("61",), "Schaffhausen": ("52",), "Appenzell Ausserrhoden": ("71",), "Appenzell Innerrhoden": ("71",),
        "St. Gallen": ("71", "81", "55"), "Graubünden": ("81",), "Aargau": ("56", "62"), "Thurgau": ("71", "52"), "Wallis": ("27",), "Tessin": ("91",),
        "Waadt": ("21", "24"), "Neuenburg": ("32",), "Genf": ("22",), "Jura": ("32",),
    },
    "CH_FR": {"Vaud": ("21", "24"), "Valais": ("27",), "Fribourg": ("26",), "Neuchâtel": ("32",), "Genève": ("22",), "Jura": ("32",), "Berne": ("32", "31")},
    "ES": {
        "Madrid": ("91",), "Barcelona": ("93",), "Asturias": ("985", "984"), "Burgos": ("947",), "Cantabria": ("942",), "Málaga": ("952", "951"),
        "Islas Baleares": ("971",), "Alicante": ("965", "966"), "A Coruña": ("981",), "Badajoz": ("924",), "Salamanca": ("923",), "Ciudad Real": ("926",),
        "Valencia": ("963", "961", "962"), "Sevilla": ("954", "955"), "Zaragoza": ("976",), "Murcia": ("968",), "Las Palmas": ("928",),
        "Vizcaya": ("944", "946"), "Pontevedra": ("986",), "Cádiz": ("956",), "Albacete": ("967",), "Tarragona": ("977",), "León": ("987",), "Jaén": ("953",),
        "Orense": ("988",), "Cáceres": ("927",), "Toledo": ("925",), "Guadalajara": ("949",), "Zamora": ("980",), "Segovia": ("921",), "Soria": ("975",),
        "Córdoba": ("957",), "Granada": ("958",), "Santa Cruz de Tenerife": ("922",), "Navarra": ("948",), "Almería": ("950",), "Guipúzcoa": ("943",),
        "Castellón": ("964",), "La Rioja": ("941",), "Huelva": ("959",), "Gerona": ("972",), "Lugo": ("982",), "Huesca": ("974",), "Teruel": ("978",),
        "Cuenca": ("969",), "Valladolid": ("983",), "Álava": ("945",), "Lérida": ("973",), "Palencia": ("979",), "Ávila": ("920",), "Ceuta": ("956",),
        "Melilla": ("952",),
    },
    "MX": {
        "Ciudad de México": ("55", "56"), "Jalisco": ("33",), "Nuevo León": ("81",), "Puebla": ("222",), "Querétaro": ("442",),
        "Baja California": ("664", "686", "646"), "Yucatán": ("999",), "Quintana Roo": ("998", "984", "983"), "Chihuahua": ("614", "656"),
        "Guanajuato": ("477", "461", "462", "473"), "Estado de México": ("722", "55"), "Coahuila": ("844", "871"), "Veracruz": ("229", "228"),
        "Guerrero": ("744", "747"), "Sinaloa": ("667", "669"), "Sonora": ("662",), "Oaxaca": ("951",), "Michoacán": ("443",), "Morelos": ("777",),
        "Hidalgo": ("771",), "Tlaxcala": ("246",), "Aguascalientes": ("449",), "San Luis Potosí": ("444",), "Zacatecas": ("492",), "Durango": ("618",),
        "Nayarit": ("311",), "Colima": ("312",), "Tabasco": ("993",), "Chiapas": ("961", "962"), "Campeche": ("981",),
        "Tamaulipas": ("834", "833", "899", "868"), "Baja California Sur": ("612", "624"),
    },
    "AR": {
        "Ciudad Autónoma de Buenos Aires": ("11",), "Buenos Aires": ("11", "221", "223", "291"), "Córdoba": ("351", "358"), "Santa Fe": ("341", "342"),
        "Salta": ("387",), "Misiones": ("376",), "Entre Ríos": ("343", "345"), "Chubut": ("280", "297"), "Río Negro": ("2920", "294"),
        "Mendoza": ("261", "260"), "Neuquén": ("299",), "San Juan": ("264",), "Chaco": ("362",), "Corrientes": ("379",), "Jujuy": ("388",),
        "La Rioja": ("380",), "Catamarca": ("383",), "Tucumán": ("381",), "San Luis": ("266",), "Santa Cruz": ("2966",), "La Pampa": ("2954",),
        "Santiago del Estero": ("385",), "Formosa": ("370",), "Tierra del Fuego": ("2901", "2964"),
    },
    "DE": {
        "Baden-Württemberg": ("711", "721", "621", "761", "731", "7531", "6221"), "Region Stuttgart": ("711",), "Bayern": ("89", "911", "821", "941", "931"),
        "Oberbayern": ("89", "841", "8031"), "Mittelfranken": ("911", "981"), "Berlin": ("30",), "Brandenburg": ("331", "355", "335"),
        "Bremen": ("421", "471"), "Hamburg": ("40",), "Hessen": ("69", "611", "561", "6151"), "Mecklenburg-Vorpommern": ("381", "385", "3831"),
        "Niedersachsen": ("511", "531", "441", "541", "551"), "Region Hannover": ("511",),
        "Nordrhein-Westfalen": ("221", "211", "231", "201", "203", "228", "251", "521"), "Städteregion Aachen": ("241",),
        "Rheinland-Pfalz": ("6131", "261", "651", "631"), "Saarland": ("681", "6831"), "Regionalverband Saarbrücken": ("681",),
        "Sachsen": ("351", "341", "371"), "Sachsen-Anhalt": ("391", "345"), "Schleswig-Holstein": ("431", "451", "461"), "Thüringen": ("361", "3641", "365"),
    },
    "AT": {
        "Wien": ("1",), "Niederösterreich": ("2742", "2622", "2252", "2732"), "Steiermark": ("316", "3842", "3862"), "Oberösterreich": ("732", "7242", "7252"),
        "Tirol": ("512", "5372", "5412"), "Kärnten": ("463", "4242"), "Salzburg": ("662", "6542"), "Burgenland": ("2682", "3352"),
        "Vorarlberg": ("5572", "5574", "5522"),
    },
    "IT": {  # the area code without its zero, which an Italian number keeps also after +39
        "Lazio": ("6",), "Lombardia": ("2", "30", "35", "31"), "Campania": ("81", "89"), "Piemonte": ("11",), "Toscana": ("55", "50", "586", "577"),
        "Emilia-Romagna": ("51", "59", "521"), "Sicilia": ("91", "95", "90"), "Veneto": ("41", "45", "49"), "Puglia": ("80", "99", "832"),
        "Liguria": ("10",), "Calabria": ("965", "961"), "Sardegna": ("70", "79"), "Trentino-Alto Adige": ("461", "471"), "Marche": ("71",),
        "Friuli-Venezia Giulia": ("40", "432"), "Abruzzo": ("85", "862"), "Umbria": ("75",), "Basilicata": ("971",), "Valle d'Aosta": ("165",),
        "Molise": ("874",),
    },
    "PT": {
        "Lisboa": ("21",), "Porto": ("22",), "Setúbal": ("265", "21"), "Leiria": ("244",), "Viana do Castelo": ("258",), "Coimbra": ("239",),
        "Vila Real": ("259",), "Aveiro": ("234",), "Castelo Branco": ("272",), "Beja": ("284",), "Santarém": ("243",), "Braga": ("253",), "Évora": ("266",),
        "Açores": ("296", "295", "292"), "Guarda": ("271",), "Bragança": ("273",), "Portalegre": ("245",), "Madeira": ("291",), "Viseu": ("232",),
        "Faro": ("289",),
    },
    "BR": {
        "São Paulo": ("11", "12", "13", "14", "15", "16", "17", "18", "19"), "Rio de Janeiro": ("21", "22", "24"), "Espírito Santo": ("27", "28"),
        "Minas Gerais": ("31", "32", "33", "34", "35", "37", "38"), "Paraná": ("41", "42", "43", "44", "45", "46"), "Santa Catarina": ("47", "48", "49"),
        "Rio Grande do Sul": ("51", "53", "54", "55"), "Distrito Federal": ("61",), "Goiás": ("62", "64"), "Tocantins": ("63",), "Mato Grosso": ("65", "66"),
        "Mato Grosso do Sul": ("67",), "Acre": ("68",), "Rondônia": ("69",), "Bahia": ("71", "73", "74", "75", "77"), "Sergipe": ("79",),
        "Pernambuco": ("81", "87"), "Alagoas": ("82",), "Paraíba": ("83",), "Rio Grande do Norte": ("84",), "Ceará": ("85", "88"), "Piauí": ("86", "89"),
        "Maranhão": ("98", "99"), "Pará": ("91", "93", "94"), "Amazonas": ("92", "97"), "Roraima": ("95",), "Amapá": ("96",),
    },
}
# country -> town -> its own area codes: a home in one of these towns has the code of the town, not of another town of its region.
TOWN_AREAS = {
    "CA": {
        "Toronto": ("416", "647", "437"), **dict.fromkeys(("Ottawa", "Kingston"), ("613", "343")), "Thunder Bay": ("807",),
        **dict.fromkeys(("Mississauga", "Brampton", "Hamilton", "Markham", "Vaughan", "Oakville", "Burlington", "Oshawa", "St. Catharines", "Niagara Falls"),
                        ("905", "289", "365")),
        **dict.fromkeys(("London", "Windsor", "Kitchener", "Waterloo", "Guelph", "Cambridge"), ("519", "226", "548")),
        **dict.fromkeys(("Greater Sudbury", "Sudbury", "Barrie", "Peterborough", "Sault Ste. Marie", "North Bay", "Timmins"), ("705", "249")),
        **dict.fromkeys(("Vancouver", "Burnaby", "Surrey", "Richmond", "Abbotsford"), ("604", "778", "236")),
    },
    "GB": {
        "Bristol": ("117",), "Kingston upon Hull": ("1482",), "Hereford": ("1432",), "Oakham": ("1572",), "Uppingham": ("1572",), "Ledbury": ("1531",),
        "Edinburgh": ("131",), "Glasgow": ("141",), "Paisley": ("141",), "Aberdeen": ("1224",), "Dundee": ("1382",), "Inverness": ("1463",),
        "Stirling": ("1786",), "Perth": ("1738",), "Dumfries": ("1387",), "Ayr": ("1292",), "Portree": ("1478",), "Pitlochry": ("1796",),
        "Dunkeld": ("1350",), "Aviemore": ("1479",), "Tobermory": ("1688",), "Inveraray": ("1499",), "Stornoway": ("1851",), "Kirkcudbright": ("1557",),
        "Melrose": ("1896",), "Cardiff": ("29 2",), "Swansea": ("1792",), "Wrexham": ("1978",), "Llangollen": ("1978",), "Aberystwyth": ("1970",),
        "Carmarthen": ("1267",), "Hay-on-Wye": ("1497",), "Llandeilo": ("1558",), "Betws-y-Coed": ("1690",), "Beaumaris": ("1248",), "Aberaeron": ("1545",),
        "Belfast": ("28 90",), "Derry": ("28 71",), "Lisburn": ("28 92",), "Hillsborough": ("28 92",), "Newry": ("28 30",), "Armagh": ("28 37",),
        "Omagh": ("28 82",), "Enniskillen": ("28 66",), "Cushendall": ("28 21",), "Birmingham": ("121",), "Coventry": ("24 76",), "Leeds": ("113",),
        "Sheffield": ("114",), "Nottingham": ("115",), "Leicester": ("116",), "Reading": ("118",), "Southampton": ("23 80",), "Portsmouth": ("23 92",),
        "Oxford": ("1865",), "Cambridge": ("1223",), "York": ("1904",), "Norwich": ("1603",), "Exeter": ("1392",), "Plymouth": ("1752",),
        "Brighton": ("1273",), "Bath": ("1225",), "Derby": ("1332",), "Lincoln": ("1522",), "Chester": ("1244",), "Carlisle": ("1228",),
    },
    "MX": {
        "Guadalajara": ("33",), "Puerto Vallarta": ("322",), "Monterrey": ("81",), "Cancún": ("998",), "Playa del Carmen": ("984",), "Chetumal": ("983",),
        "Tijuana": ("664",), "Mexicali": ("686",), "Ensenada": ("646",), "Ciudad Juárez": ("656",), "Chihuahua": ("614",), "León": ("477",),
        "Celaya": ("461",), "Irapuato": ("462",), "Guanajuato": ("473",), "Toluca": ("722",), "Saltillo": ("844",), "Torreón": ("871",),
        "Veracruz": ("229",), "Xalapa": ("228",), "Acapulco": ("744",), "Chilpancingo": ("747",), "Culiacán": ("667",), "Mazatlán": ("669",),
        "Tuxtla Gutiérrez": ("961",), "Tapachula": ("962",), "Ciudad Victoria": ("834",), "Tampico": ("833",), "Reynosa": ("899",), "Matamoros": ("868",),
        "La Paz": ("612",), "San José del Cabo": ("624",), "Cabo San Lucas": ("624",),
    },
    "AR": {
        "Buenos Aires": ("11",), "La Plata": ("221",), "Mar del Plata": ("223",), "Bahía Blanca": ("291",), "Tandil": ("249",), "Córdoba": ("351",),
        "Río Cuarto": ("358",), "Rosario": ("341",), "Santa Fe": ("342",), "Paraná": ("343",), "Concordia": ("345",), "Mendoza": ("261",),
        "San Rafael": ("260",), "Trelew": ("280",), "Rawson": ("280",), "Puerto Madryn": ("280",), "Comodoro Rivadavia": ("297",), "Viedma": ("2920",),
        "San Carlos de Bariloche": ("294",), "Ushuaia": ("2901",), "Río Grande": ("2964",),
    },
    "DE": {
        "München": ("89",), "Ingolstadt": ("841",), "Rosenheim": ("8031",), "Mittenwald": ("8823",), "Oberammergau": ("8822",), "Berchtesgaden": ("8652",),
        "Nürnberg": ("911",), "Ansbach": ("981",), "Dinkelsbühl": ("9851",), "Rothenburg ob der Tauber": ("9861",), "Augsburg": ("821",),
        "Regensburg": ("941",), "Würzburg": ("931",), "Aachen": ("241",), "Monschau": ("2472",), "Saarbrücken": ("681",), "Saarlouis": ("6831",),
        "Mettlach": ("6864",), "Bremen": ("421",), "Bremerhaven": ("471",), "Köln": ("221",), "Düsseldorf": ("211",), "Dortmund": ("231",),
        "Essen": ("201",), "Duisburg": ("203",), "Bonn": ("228",), "Münster": ("251",), "Bielefeld": ("521",), "Frankfurt am Main": ("69",),
        "Wiesbaden": ("611",), "Kassel": ("561",), "Darmstadt": ("6151",), "Leipzig": ("341",), "Dresden": ("351",), "Chemnitz": ("371",),
        "Magdeburg": ("391",), "Halle (Saale)": ("345",), "Kiel": ("431",), "Lübeck": ("451",), "Flensburg": ("461",), "Erfurt": ("361",),
        "Jena": ("3641",), "Gera": ("365",), "Rostock": ("381",), "Schwerin": ("385",), "Stralsund": ("3831",), "Potsdam": ("331",), "Cottbus": ("355",),
        "Frankfurt (Oder)": ("335",), "Stuttgart": ("711",), "Karlsruhe": ("721",), "Mannheim": ("621",), "Freiburg im Breisgau": ("761",), "Ulm": ("731",),
        "Konstanz": ("7531",), "Heidelberg": ("6221",), "Hannover": ("511",), "Braunschweig": ("531",), "Oldenburg": ("441",), "Osnabrück": ("541",),
        "Göttingen": ("551",), "Hameln": ("5151",), "Mainz": ("6131",), "Koblenz": ("261",), "Trier": ("651",), "Kaiserslautern": ("631",),
    },
    "IT": {
        "Roma": ("6",), "Milano": ("2",), "Napoli": ("81",), "Torino": ("11",), "Firenze": ("55",), "Bologna": ("51",), "Palermo": ("91",),
        "Genova": ("10",), "Venezia": ("41",), "Verona": ("45",), "Padova": ("49",), "Bari": ("80",), "Catania": ("95",), "Messina": ("90",),
        "Trieste": ("40",), "Brescia": ("30",), "Bergamo": ("35",), "Como": ("31",), "Cagliari": ("70",), "Sassari": ("79",), "Perugia": ("75",),
        "Ancona": ("71",), "Pescara": ("85",), "L'Aquila": ("862",), "Reggio Calabria": ("965",), "Catanzaro": ("961",), "Taranto": ("99",),
        "Lecce": ("832",), "Salerno": ("89",), "Pisa": ("50",), "Livorno": ("586",), "Siena": ("577",), "Modena": ("59",), "Parma": ("521",),
        "Trento": ("461",), "Bolzano": ("471",), "Udine": ("432",), "Aosta": ("165",), "Potenza": ("971",), "Campobasso": ("874",),
    },
    "BR": {
        "São Paulo": ("11",), "Campinas": ("19",), "Santos": ("13",), "Ribeirão Preto": ("16",), "Sorocaba": ("15",), "São José dos Campos": ("12",),
        "Bauru": ("14",), "Rio de Janeiro": ("21",), "Niterói": ("21",), "Petrópolis": ("24",), "Campos dos Goytacazes": ("22",), "Belo Horizonte": ("31",),
        "Juiz de Fora": ("32",), "Uberlândia": ("34",), "Curitiba": ("41",), "Londrina": ("43",), "Florianópolis": ("48",), "Joinville": ("47",),
        "Porto Alegre": ("51",), "Pelotas": ("53",), "Caxias do Sul": ("54",), "Salvador": ("71",), "Recife": ("81",), "Fortaleza": ("85",),
        "Belém": ("91",), "Manaus": ("92",), "Goiânia": ("62",), "Vitória": ("27",), "São Luís": ("98",), "Teresina": ("86",),
    },
}
NANP_AREAS = frozenset({"US", "CA", "QC"})  # the countries of the North American plan
STATE_CODE_KEYS = frozenset({"US", "CA"})  # REGION_AREAS has the code of the state or province of the place pool as its key
# country -> the digits of a national number with an area code, without the trunk zero: the area code takes its part of them.
NUMBER_DIGITS = {"GB": 10, "IE": 9, "AU": 9, "FR": 9, "BE": 8, "CH_FR": 9, "CH_DE": 9, "ES": 9, "MX": 10, "AR": 10, "DE": 10, "AT": 9, "IT": 9, "PT": 9,
                 "BR": 10}
# country -> area code -> the digits of a line of that area, where they are fewer than NUMBER_DIGITS gives (Dublin and Vienna have 7 digits,
# the small Irish areas 5 or 6).
AREA_LINE_DIGITS = {"IE": {"1": 7, "61": 6, "91": 6, "51": 6, "45": 6, "47": 5, "67": 5, "96": 5, "98": 5, "404": 5, "504": 5}, "AT": {"1": 7}}
# The first digits of a line in a range that Ofcom reserves for drama, by area code (020 7946 0xxx, 0161 496 0xxx).
GB_FICTION_LINES = {"20": "79460", **dict.fromkeys(("113", "114", "115", "116", "117", "118", "121", "131", "141", "151", "161"), "4960")}

# Mobile prefixes of the national numbering plans, as choice groups of fill_pattern.
GB_M = "{4|5|7|8|9}"  # 074xx, 075xx, 077xx, 078xx, 079xx
IE_M = "{83|85|86|87|89}"
FR_06 = "{0|1|2|3|4|5|6|7|8}"  # 06 00 to 06 89: 069x are the overseas departments
FR_07 = "{3|4|5|6|7|8}"  # 07 30 to 07 89
REUNION = "{2|3}"  # 0692, 0693
BE_M = "{6|7|8|9}"  # 046x to 049x
CH_M = "{75|76|77|78|79}"
ES_7 = "{1|2|3|4}"  # 71x to 74x
CO_M = "{300|301|302|304|305|310|311|312|313|314|315|316|317|318|320|321|322|323|350|351}"
DE_M = "{151|152|157|159|160|162|163|170|171|172|173|174|175|176|177|178|179}"
AT_M = "{650|660|664|676|677|680|681|688|699}"
IT_M = "{320|328|329|330|333|334|335|338|339|340|345|346|347|348|349|351|366|368|370|371|375|377|380|388|389|391|392|393}"
PT_M = "{1|2|3|6}"  # 91x, 92x, 93x, 96x

# entity type -> format -> the ways to write a number of the format. A way is a pattern of fill_pattern. A number with an area code has "{area}"
# at the place of the code of the home (_dial); where the digits of the line depend on the area code, the way is one pattern per number of
# digits of the line. The US and Canadian patterns take area, exchange and line from _nanp_parts.
PHONE_PATTERNS = {
    "phone_us": {
        "national": ("({area}) {exchange}-{line}", "({area}) {exchange}-{line}", "({area}){exchange}-{line}", "{area} {exchange} {line}",
                     "{area}.{exchange}.{line}", "{area}{exchange}{line}"),
        "international": ("+1 {area} {exchange} {line}", "+1-{area}-{exchange}-{line}", "+1 ({area}) {exchange}-{line}", "+1{area}{exchange}{line}",
                          "1-{area}-{exchange}-{line}"),
        "dashes": ("{area}-{exchange}-{line}",),
        "with extension": ("{area}-{exchange}-{line} x###", "({area}) {exchange}-{line} ext. ###", "{area}-{exchange}-{line} ext ####",
                           "{area}-{exchange}-{line} x####", "{area}-{exchange}-{line} ext #####", "({area}) {exchange}-{line} x#####"),
    },
    "phone_ca": {
        "Quebec": ("{area}-{exchange}-{line}", "{area} {exchange}-{line}", "{area} {exchange} {line}", "{area}{exchange}{line}"),
        "with brackets": ("({area}) {exchange}-{line}", "({area}) {exchange} {line}"),
        "international": ("+1 {area} {exchange} {line}", "+1 {area} {exchange}-{line}", "+1-{area}-{exchange}-{line}", "+1{area}{exchange}{line}",
                          "1-{area}-{exchange}-{line}"),
        "Ontario": ("{area}-{exchange}-{line}", "{area}.{exchange}.{line}", "{area} {exchange} {line}"),
    },
    "phone_gb": {
        "mobile": (f"07{GB_M}## ######", f"07{GB_M}## ######", f"07{GB_M}## ### ###", f"07{GB_M}########"),
        "international": (f"+44 7{GB_M}## ######", f"+447{GB_M}########", f"+44 (0)7{GB_M}## ######", f"0044 7{GB_M}## ######"),
        "landline": ({8: "0{area} N### ####", 7: "0{area} N## ####", 6: "0{area} N#####"}, {8: "(0{area}) N### ####", 7: "(0{area}) N## ####", 6: "(0{area}) N#####"},
                     {8: "0{area}N#######", 7: "0{area}N######", 6: "0{area}N#####"}),
    },
    "phone_ie": {
        "mobile": (f"0{IE_M} ### ####", f"0{IE_M} ### ####", f"0{IE_M} #######", f"0{IE_M}#######", f"0{IE_M}-### ####"),
        "international": (f"+353 {IE_M} ### ####", f"+353 {IE_M} #######", f"+353{IE_M}#######", f"00353 {IE_M} ### ####", f"+353 (0){IE_M} ### ####"),
        "landline": ({7: "0{area} N## ####", 6: "0{area} N## ###", 5: "0{area} N####"}, {7: "(0{area}) N## ####", 6: "(0{area}) N## ###", 5: "(0{area}) N####"},
                     {7: "0{area} N######", 6: "0{area} N#####", 5: "0{area}-N####"}),
    },
    "phone_au": {
        "mobile": ("04## ### ###", "04## ### ###", "04########", "04## ######"),
        "international": ("+61 4## ### ###", "+614########", "+61 (0)4## ### ###"),
        "landline with area code": ("(0{area}) N### ####", "(0{area}) N### ####", "0{area} N### ####", "(0{area}) N#######"),
    },
    "phone_fr": {
        "mobile in pairs": (f"06 {FR_06}# ## ## ##", f"06 {FR_06}# ## ## ##", f"07 {FR_07}# ## ## ##", f"06{FR_06}#######"),
        "international": (f"+33 6 {FR_06}# ## ## ##", f"+33 7 {FR_07}# ## ## ##", f"+336{FR_06}#######", f"+33 (0)6 {FR_06}# ## ## ##", f"0033 6 {FR_06}# ## ## ##"),
        "landline": ({8: "0{area} N# ## ## ##", 6: "0{area} ## ## ##"}, {8: "0{area} N# ## ## ##", 6: "0{area} ## ## ##"}, {8: "0{area}N#######", 6: "0{area}######"},
                     {8: "0{area}.N#.##.##.##", 6: "0{area}.##.##.##"}, "09 {5|7|8}# ## ## ##"),
        "dots": (f"06.{FR_06}#.##.##.##", f"07.{FR_07}#.##.##.##"),
        "Réunion mobile": (f"069{REUNION} ## ## ##", f"069{REUNION} ## ## ##", f"069{REUNION}######"),
        "Réunion, international": (f"+262 69{REUNION} ## ## ##", f"+26269{REUNION}######"),
    },
    "phone_be": {
        "mobile": (f"04{BE_M}# ## ## ##", f"04{BE_M}# ## ## ##", f"04{BE_M}# ### ###", f"04{BE_M}#######"),
        "with slash": (f"04{BE_M}#/## ## ##", f"04{BE_M}#/##.##.##", f"04{BE_M}#/######"),
        "international": (f"+32 4{BE_M}# ## ## ##", f"+324{BE_M}#######", f"+32 (0)4{BE_M}# ## ## ##", f"0032 4{BE_M}# ## ## ##"),
        "landline": ({7: "0{area} N## ## ##", 6: "0{area} N# ## ##"}, {7: "0{area}/N## ## ##", 6: "0{area}/N# ## ##"}, {7: "0{area} N######", 6: "0{area} N#####"}),
    },
    "phone_ch": {
        "mobile": (f"0{CH_M} ### ## ##", f"0{CH_M} ### ## ##", f"0{CH_M}#######", f"0{CH_M} ### ####"),
        "international": (f"+41 {CH_M} ### ## ##", f"+41{CH_M}#######", f"+41 (0){CH_M} ### ## ##", f"0041 {CH_M} ### ## ##"),
        "landline": ("0{area} N## ## ##", "0{area} N## ## ##", "0{area}N######"),
    },
    "phone_es": {
        "mobile": ("6## ## ## ##", "6## ## ## ##", f"7{ES_7}# ## ## ##", "6########"),
        "mobile in threes": ("6## ### ###", "6## ### ###", f"7{ES_7}# ### ###"),
        "international": ("+34 6## ### ###", "+34 6## ## ## ##", "+346########", "0034 6## ### ###", "(+34) 6## ### ###"),
        "landline": ({7: "{area} N## ## ##", 6: "{area} N# ## ##"}, {7: "{area}N ### ###", 6: "{area} N## ###"}, {7: "{area}N######", 6: "{area}N#####"}),
    },
    "phone_mx": {
        "spaced": ({8: "{area} Z### ####", 7: "{area} Z## ####"}, {8: "{area} Z### ####", 7: "{area} Z## ####"}, {8: "{area}Z#######", 7: "{area}Z######"}),
        "international": ({8: "+52 {area} Z### ####", 7: "+52 {area} Z## ####"}, {8: "+52 1 {area} Z### ####", 7: "+52 1 {area} Z## ####"},
                          {8: "+52{area}Z#######", 7: "+52{area}Z######"}, {8: "+52 ({area}) Z### ####", 7: "+52 ({area}) Z## ####"}),
        "brackets": ({8: "({area}) Z### ####", 7: "({area}) Z## ####"}, {8: "({area}) Z###-####", 7: "({area}) Z##-####"}),
        "dashes": ({8: "{area}-Z###-####", 7: "{area}-Z##-####"},),
    },
    "phone_ar": {
        "mobile, international": ({8: "+54 9 {area} N###-####", 7: "+54 9 {area} N##-####", 6: "+54 9 {area} N#-####"},
                                  {8: "+54 9 {area} N### ####", 7: "+54 9 {area} N## ####", 6: "+54 9 {area} N# ####"},
                                  {8: "+549{area}N#######", 7: "+549{area}N######", 6: "+549{area}N#####"}),
        "mobile, national": ({8: "0{area} 15-N###-####", 7: "0{area} 15-N##-####", 6: "0{area} 15-N#-####"},
                             {8: "0{area} 15 N### ####", 7: "0{area} 15 N## ####", 6: "0{area} 15 N# ####"},
                             {8: "(0{area}) 15-N###-####", 7: "(0{area}) 15-N##-####", 6: "(0{area}) 15-N#-####"}),
        "landline": ({8: "(0{area}) 4###-####", 7: "(0{area}) 4##-####", 6: "(0{area}) 4#-####"}, {8: "0{area} 4###-####", 7: "0{area} 4##-####", 6: "0{area} 4#-####"},
                     {8: "(0{area}) 4### ####", 7: "(0{area}) 4## ####", 6: "(0{area}) 4# ####"}, {8: "0{area}-4###-####", 7: "0{area}-4######", 6: "0{area}-4#####"}),
    },
    "phone_co": {
        "mobile": (f"{CO_M} #######", f"{CO_M} ### ####", f"{CO_M}#######", f"{CO_M} ### ## ##"),
        "international": (f"+57 {CO_M} ### ####", f"+57 {CO_M} #######", f"+57{CO_M}#######", f"(+57) {CO_M} ### ####"),
    },
    "phone_de": {
        "mobile": (f"0{DE_M} #######", f"0{DE_M} ########", f"0{DE_M}/#######", f"0{DE_M}-#######", f"0{DE_M}#######", f"0{DE_M} ### ####"),
        "international": (f"+49 {DE_M} #######", f"+49 {DE_M} ########", f"+49{DE_M}#######", f"+49 (0) {DE_M} #######", f"0049 {DE_M} #######"),
        "landline": ({8: "0{area} N#######", 7: "0{area} N######", 6: "0{area} N#####"}, {8: "0{area} N#######", 7: "0{area} N######", 6: "0{area} N#####"},
                     {8: "0{area}/N#######", 7: "0{area}/N######", 6: "0{area}/N#####"}, {8: "(0{area}) N### ####", 7: "(0{area}) N## ## ##", 6: "(0{area}) N# ## ##"},
                     {8: "0{area} N### ####", 7: "0{area} N## ## ##", 6: "0{area} N# ## ##"}),
        "with extension": ({8: "+49 {area} N#######-##", 7: "+49 {area} N######-##", 6: "+49 {area} N#####-##"},
                           {8: "0{area} N#######-###", 7: "0{area} N######-###", 6: "0{area} N#####-###"},
                           {8: "0{area} N######-0", 7: "0{area} N#####-0", 6: "0{area} N####-0"},
                           {8: "0{area} / N#######-##", 7: "0{area} / N######-##", 6: "0{area} / N#####-##"}),
    },
    "phone_at": {
        "mobile": (f"0{AT_M} #######", f"0{AT_M} #######", f"0{AT_M}/#######", f"0{AT_M} ### ## ##", f"0{AT_M}#######"),
        "international": (f"+43 {AT_M} #######", f"+43{AT_M}#######", f"+43 (0) {AT_M} #######", f"0043 {AT_M} #######"),
        "landline": ({7: "0{area} N## ## ##", 6: "0{area} N#####", 5: "0{area} N####"}, {7: "0{area} N## ## ##", 6: "0{area} N## ###", 5: "0{area} N####"},
                     {7: "0{area}/N## ## ##", 6: "0{area}/N#####", 5: "0{area}/N####"}, {7: "(0{area}) N## ## ##", 6: "(0{area}) N#####", 5: "(0{area}) N####"}),
        "with extension": ({7: "0{area} N## ## ##-##", 6: "0{area} N#####-##", 5: "0{area} N####-##"}, {7: "0{area} N######-###", 6: "0{area} N#####-###", 5: "0{area} N####-###"},
                           {7: "0{area}/N## ## ##-###", 6: "0{area}/N#####-###", 5: "0{area}/N####-###"},
                           {7: "0{area} N## ## ## DW ##", 6: "0{area} N##### DW ##", 5: "0{area} N#### DW ##"}),
    },
    "phone_it": {
        "mobile": (f"{IT_M} #######", f"{IT_M} #######", f"{IT_M} ### ####", f"{IT_M}#######", f"{IT_M}/#######"),
        "international": (f"+39 {IT_M} ### ####", f"+39 {IT_M} #######", f"+39{IT_M}#######", f"0039 {IT_M} #######"),
        "landline": ({8: "0{area} Z### ####", 7: "0{area} Z######", 6: "0{area} Z#####"}, {8: "0{area} Z#######", 7: "0{area} Z## ####", 6: "0{area} Z## ###"},
                     {8: "0{area}/Z#######", 7: "0{area}/Z######", 6: "0{area}/Z#####"}),
    },
    "phone_pt": {
        "mobile": (f"9{PT_M}# ### ###", f"9{PT_M}# ### ###", f"9{PT_M}#######"),
        "international": (f"+351 9{PT_M}# ### ###", f"+3519{PT_M}#######", f"00351 9{PT_M}# ### ###", f"(+351) 9{PT_M}# ### ###"),
        "landline": ({7: "{area} N## ## ##", 6: "{area} ### ###"}, {7: "{area}N ### ###", 6: "{area} ### ###"}, {7: "{area}N######", 6: "{area}######"}),
    },
    "phone_br": {
        "mobile": ("({area}) 9####-####", "({area}) 9####-####", "({area}) 9#### ####", "{area} 9####-####", "({area}) 9########", "{area}9########"),
        "international": ("+55 {area} 9####-####", "+55 ({area}) 9####-####", "+55{area}9########", "+55 {area} 9#### ####"),
        "landline": ("({area}) {2|3|4|5}###-####", "({area}) {2|3|4|5}###-####", "{area} {2|3|4|5}###-####", "({area}) {2|3|4|5}### ####",
                     "{area}{2|3|4|5}#######"),
    },
}
for _entity_id, _patterns in PHONE_PATTERNS.items():
    _known(_entity_id, _patterns)
# The format of a fixed line with the extension of a switchboard. The US, Germany and Austria write it in a form of their own (x204, the
# extension after a hyphen: PHONE_PATTERNS). Every other phone type with a fixed line writes a fixed line and the extension word of the
# language behind it (_with_extension), as phone_extension does. Until wave 3 of build round 5 only the three types had the format.
WITH_EXTENSION = "with extension"
# A pattern of a British mobile number -> the pattern of the same shape in a range that Ofcom reserves for drama. The fiction range of a British
# landline is in GB_FICTION_LINES, the one of the US and Canada in _nanp_parts.
FICTION_PATTERNS = {
    f"07{GB_M}## ######": "07700 900###", f"07{GB_M}## ### ###": "07700 900 ###", f"07{GB_M}########": "07700900###", f"+44 7{GB_M}## ######": "+44 7700 900###",
    f"+447{GB_M}########": "+447700900###", f"+44 (0)7{GB_M}## ######": "+44 (0)7700 900###", f"0044 7{GB_M}## ######": "0044 7700 900###",
}
_unknown_patterns = set(FICTION_PATTERNS) - {pattern for patterns in PHONE_PATTERNS["phone_gb"].values() for pattern in patterns if isinstance(pattern, str)}
if _unknown_patterns:
    raise ValueError(f"FICTION_PATTERNS: no pattern of phone_gb is {sorted(_unknown_patterns)}")
PHONE_TYPE = {
    "US": "phone_us", "GB": "phone_gb", "IE": "phone_ie", "AU": "phone_au", "CA": "phone_ca", "QC": "phone_ca", "FR": "phone_fr", "BE": "phone_be",
    "CH_FR": "phone_ch", "CH_DE": "phone_ch", "ES": "phone_es", "MX": "phone_mx", "AR": "phone_ar", "CO": "phone_co", "DE": "phone_de",
    "AT": "phone_at", "IT": "phone_it", "PT": "phone_pt", "BR": "phone_br",
}
# The formats of a line that a fax machine or a switchboard can have. The US, Canada and Mexico have one plan for fixed and
# mobile lines. Colombia has no verified landline format.
LANDLINE_FORMATS = {
    "phone_us": ("national", "international", "dashes"), "phone_ca": ("Quebec", "with brackets", "international", "Ontario"),
    "phone_mx": ("spaced", "international", "brackets", "dashes"), "phone_au": ("landline with area code",),
    **{entity_id: ("landline",) for entity_id in ("phone_gb", "phone_ie", "phone_fr", "phone_be", "phone_ch", "phone_es", "phone_ar", "phone_de", "phone_at",
                                                  "phone_it", "phone_pt", "phone_br")},
}
for _entity_id, _formats in LANDLINE_FORMATS.items():
    _known(_entity_id, dict.fromkeys(_formats))
# country -> the ways to write a mobile number in E.164 form (a plus sign, the country code, no trunk zero, no separators)
E164_MOBILE = {
    "US": ("+1{area}{exchange}{line}",), "CA": ("+1{area}{exchange}{line}",), "QC": ("+1{area}{exchange}{line}",),
    "GB": (f"+447{GB_M}########",), "IE": (f"+353{IE_M}#######",), "AU": ("+614########",), "FR": (f"+336{FR_06}#######", f"+337{FR_07}#######"),
    "BE": (f"+324{BE_M}#######",), "CH_FR": (f"+41{CH_M}#######",), "CH_DE": (f"+41{CH_M}#######",), "ES": ("+346########", f"+347{ES_7}#######"),
    "MX": ({8: "+52{area}Z#######", 7: "+52{area}Z######"},), "AR": ({8: "+549{area}N#######", 7: "+549{area}N######", 6: "+549{area}N#####"},),
    "CO": (f"+57{CO_M}#######",), "DE": (f"+49{DE_M}#######",), "AT": (f"+43{AT_M}#######",), "IT": (f"+39{IT_M}#######",), "PT": (f"+3519{PT_M}#######",),
    "BR": ("+55{area}9########",),
}
# What a link holds of a phone number (_dialled): the calling code and the national number without its trunk zero.
CALLING_CODES = {
    "US": "1", "CA": "1", "QC": "1", "GB": "44", "IE": "353", "AU": "61", "FR": "33", "BE": "32", "CH_FR": "41", "CH_DE": "41", "ES": "34", "MX": "52",
    "AR": "54", "CO": "57", "DE": "49", "AT": "43", "IT": "39", "PT": "351", "BR": "55",
}
TRUNK_ZERO = frozenset({"GB", "IE", "AU", "FR", "BE", "CH_FR", "CH_DE", "DE", "AT"})  # the national form starts with a 0 that the international form drops
REUNION_PREFIXES, REUNION_CALLING_CODE = ("0692", "0693"), "262"
ARGENTINE_NUMBER = re.compile(r"\(?0(\d{2,4})\)?[ -]?(15[ -])?(.+)")  # area code, the mark 15 of a mobile line, the line
AREA = "{area}"  # the place of the area code in a pattern
PhoneWay = str | dict[int, str]  # one way to write a number: a pattern, or one pattern per number of digits of the line


def _nanp_parts(rng: random.Random, areas: tuple[str, ...]) -> dict[str, str]:
    """Area code, exchange and line of the North American plan. The exchange starts 2-9 and is no N11 service code.

    FICTION_SHARE of the numbers come from 555-0100 to 555-0199, the range that is reserved for fiction."""
    area = rng.choice(areas)
    if rng.random() < FICTION_SHARE:
        return {"area": area, "exchange": "555", "line": fill_pattern(rng, "01##")}
    exchange = fill_pattern(rng, "N##")
    while exchange.endswith("11") or exchange == "555":
        exchange = fill_pattern(rng, "N##")
    return {"area": area, "exchange": exchange, "line": fill_pattern(rng, "####")}


def _home_areas(context: Context) -> tuple[str, ...]:
    """The area codes of the place where the person of the context lives: of the town of the home where the table knows it (TOWN_AREAS), else
    of its region (REGION_AREAS). A military post office lies in no state: a person with such a home keeps a number of any state."""
    home, areas = common.home(context), REGION_AREAS[context.country]
    if home.special == common.MILITARY_MAIL:
        return tuple(code for codes in areas.values() for code in codes)
    of_town = TOWN_AREAS.get(context.country, {}).get(home.place["city"])  # most towns of the place pool have no line of their own in the table
    return of_town or areas[home.place["region"] if context.country in STATE_CODE_KEYS else home.area.region]


def _home_area(context: Context) -> str:
    """The one area code of the person: every number of the person with an area code has it (the phone, the fax, the switchboard).
    A town with a line of its own in TOWN_AREAS may have several codes, and the person has one of them. Every other town has one code of
    its region, the same for every person of the town: in the dry run of round 4 the six pupils of one class in Mödling had the codes
    of three other towns of Lower Austria (02742, 02622, 02732)."""
    home, areas = common.home(context), _home_areas(context)
    if home.special == common.MILITARY_MAIL or home.place["city"] in TOWN_AREAS.get(context.country, {}):
        return owned(context.person, "area_code").choice(areas)
    return random.Random(f"area code {context.country} {home.place['region']} {home.place['city']}").choice(areas)


def _with_first_digits(pattern: str, digits: str) -> str:
    """A pattern with these first digits of the line: they take the place of the first digit signs after the area code."""
    head, line = pattern.split(AREA)
    given = iter(digits)
    return head + AREA + "".join(next(given, char) if char in common.PATTERN_CLASSES else char for char in line)


def _dial(rng: random.Random, context: Context, way: PhoneWay) -> str:
    """A phone number of the country of the document in a way of writing. A number with an area code has the code of the home of the person
    (_home_area), in every country (D19)."""
    if context.country in NANP_AREAS:
        return fill_pattern(rng, way.format(**_nanp_parts(rng, (_home_area(context),))))
    if isinstance(way, str) and AREA not in way:
        return fill_pattern(rng, way)
    area, _, first_digits = _home_area(context).partition(" ")
    if isinstance(way, dict):
        way = way[AREA_LINE_DIGITS.get(context.country, {}).get(area, NUMBER_DIGITS[context.country] - len(area))]
    if context.country == "GB" and area in GB_FICTION_LINES and rng.random() < FICTION_SHARE:
        first_digits = GB_FICTION_LINES[area]
    return fill_pattern(rng, _with_first_digits(way, first_digits).replace(AREA, area))


def _way_name(way: PhoneWay) -> str:
    """The name of a way of writing in Made.style: the pattern, or the first pattern of a way with one pattern per length of the line."""
    return way if isinstance(way, str) else next(iter(way.values()))


def _number_in(way: Way, context: Context, description: str) -> str:
    """A number in a format of the phone type of the country. The pattern is a way of writing; a number of a fiction range has the shape of
    its pattern. The format with an extension of a type without a form of its own is a fixed line with its extension (_with_extension)."""
    patterns = PHONE_PATTERNS[PHONE_TYPE[context.country]]
    if description == WITH_EXTENSION and description not in patterns:
        return _with_extension(way, context)[0]
    names = [_way_name(pattern) for pattern in patterns[description]]
    pattern = dict(zip(names, patterns[description]))[way.pick(names)]
    if isinstance(pattern, str) and pattern in FICTION_PATTERNS and way.rng.random() < FICTION_SHARE:
        pattern = FICTION_PATTERNS[pattern]
    return _dial(way.rng, context, pattern)


def _fixed_line(country: str, lang: str) -> bool:
    """Serves: a document in the language of its country, where the phone type of the country has a verified format of a fixed line."""
    return _home(country, lang) and PHONE_TYPE[country] in LANDLINE_FORMATS


def _landline(way: Way, context: Context) -> str:
    """A number of a fixed line of the country, for a fax or a switchboard: in a landline format of its phone type, which is a way of
    writing of the fax or the extension."""
    entity_id = PHONE_TYPE[context.country]
    offered = [description for description in common.descriptions(entity_id, context.country, context.lang) if description in LANDLINE_FORMATS[entity_id]]
    return _number_in(way, context, way.pick(offered, [_weight(entity_id, description, context.layout) for description in offered]))


def _dialled(country: str, number: str) -> str:
    """The digits of a phone number of the country with the calling code and no separators, as a link or an app holds them: without the
    extension that stands behind the number with its word."""
    number = EXTENSION_TAIL.sub("", number)
    digits = re.sub(r"\D", "", number.replace("(0)", ""))
    code = CALLING_CODES[country]
    if number.lstrip("(").startswith("+"):
        return digits
    if digits.startswith("00"):
        return digits[2:]
    if country in NANP_AREAS:
        return digits if len(digits) == 11 else code + digits
    if country == "AR":  # "(0351) 15 423-4567" is +54 9 351 423 4567: the mobile mark 15 becomes a 9 before the area code
        area, mobile, line = ARGENTINE_NUMBER.fullmatch(number).groups()
        return code + ("9" if mobile else "") + area + re.sub(r"\D", "", line)
    if country == "FR" and digits.startswith(REUNION_PREFIXES):
        return REUNION_CALLING_CODE + digits[1:]
    return code + (digits[1:] if country in TRUNK_ZERO else digits)


# Words of a field label that name one kind of line. A number of the kind "mobile" does not stand under "Téléphone fixe", a number of a fixed line
# not under "Portable", and a format that does not tell the kind stands under neither.
LINE_WORDS = {
    "mobile": re.compile(r"mobil|móvil|movil|portable|\bcell|\bcel\b|celular|cellul|handy|natel|\bgsm|telemóvel|telemovel|\btlm|\bmob\b|whatsapp", re.IGNORECASE),
    "landline": re.compile(r"landline|home phone|fixe|fijo|fisso|fixo|festnetz|résidence|residencial|privat|geschäft|travail", re.IGNORECASE),
}
ONE_NUMBER_PLAN = frozenset({*NANP_AREAS, "MX"})  # mobile and fixed lines have numbers of the same shape: a number stands under every label


def _phone_labels(entity_id: str, context: Context, description: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The field labels of the phone type that can stand over a number of this format, in the language of the document and in English (for
    a sheet with English keys): a label that names a kind of line (LINE_WORDS) only over a format of that kind."""
    lists = field_labels(entity_id, context.lang, context.country), common.english_labels(entity_id)
    if context.country in ONE_NUMBER_PLAN:
        return lists
    local, english = (tuple(label for label in labels if all(kind in description or not words.search(label) for kind, words in LINE_WORDS.items()))
                      for labels in lists)
    return local, english


@maker(*PHONE_PATTERNS, serves=_home)
def phone(rng: random.Random, context: Context) -> Made:
    """The phone number of the country of the document. make() checks that the entity type belongs to that country. A field label names the kind
    of line of the format (_phone_labels)."""
    entity_id = PHONE_TYPE[context.country]
    way = Way(rng, context, entity_id)
    at_work = common.age_in_years(context) >= common.WORKING_AGE  # a person under 16 has no extension of a switchboard
    description = _pick(way, entity_id, context, [description for description in dict.fromkeys((*PHONE_PATTERNS[entity_id], WITH_EXTENSION))
                                                  if at_work or description != WITH_EXTENSION])
    labels, english = _phone_labels(entity_id, context, description)
    return _free(way, context, entity_id, _number_in(way, context, description), description, labels, english=english)


# format -> lang -> the fax cue before the number
FAX_CUES = _known("fax_number", {
    "after a fax cue": {
        "en": ("Fax:", "Fax", "fax", "Fax no."), "fr": ("Fax :", "Fax", "fax"), "es": ("Fax:", "Fax", "fax", "Fax n.º"),
        "de": ("Fax:", "Fax", "Telefax:", "Telefax"), "it": ("Fax:", "Fax", "fax", "Telefax"), "pt": ("Fax:", "Fax", "fax", "Fax n.º"),
    },
    "French": {"fr": ("télécopie", "Télécopie :", "téléc.", "télécopieur")},
})


@maker("fax_number", serves=_fixed_line)
def fax_number(rng: random.Random, context: Context) -> Made:
    """A fixed-line number of the country after a fax cue. The cue stands outside the span. Under a field label the number stands alone: the
    label is the fax cue (a reject of pilot 3 read "Número de fax: Fax: 0351-4923168"). A person under 16 has no fax line."""
    if common.age_in_years(context) < common.WORKING_AGE:
        raise Unfit(f"fax_number: the person is under {common.WORKING_AGE} years old")
    way = Way(rng, context, "fax_number")
    description = _pick(way, "fax_number", context, FAX_CUES)
    number, cue = _landline(way, context), way.pick(FAX_CUES[description][context.lang])
    return _free(way, context, "fax_number", number, description, cue=cue.rstrip(" :"), text=None if context.field or context.cell else f"{cue} {number}")


# lang -> the extension after a number, as a pattern of fill_pattern: 2 to 5 digits (decision D40 P3: a large switchboard has 5)
EXTENSIONS = {
    "en": ("ext. ###", "ext. ####", "ext ###", "x###", "x####", "extension ###", "ext #####", "x#####", "extension #####", "ext. #####"),
    "fr": ("poste ###", "poste ####", "poste ##", "poste #####"),
    "es": ("ext. ###", "ext. ####", "extensión ###", "int. ###", "ext. #####", "extensión #####"),
    "de": ("Durchwahl ###", "Durchwahl ##", "App. ###", "Durchwahl #####"),
    "it": ("int. ###", "int. ##", "interno ###", "int. #####", "interno #####"), "pt": ("ext. ###", "ext. ####", "extensão ###", "ext. #####", "extensão #####"),
}
# country -> its own extensions, where they are not those of every country of the language: Brazil says ramal, and DW is the Austrian short
# form of Durchwahl (review of wave 3: a Swiss number stood before 'DW 66978')
COUNTRY_EXTENSIONS = {"BR": ("ramal ####", "ramal ###", "r. ####", "ramal #####"), "AT": (*EXTENSIONS["de"], "DW ###", "DW #####")}
_EXTENSION_WORDS = sorted({pattern.rstrip("# ") for patterns in (*EXTENSIONS.values(), *COUNTRY_EXTENSIONS.values()) for pattern in patterns}, key=len, reverse=True)
# The extension behind a number, with its word: a link holds the number without it (_dialled).
EXTENSION_TAIL = re.compile(rf",? (?:{'|'.join(map(re.escape, _EXTENSION_WORDS))}) ?\d+$")
PHONE_CARRIERS: Carriers = {
    "en": ((), ("<on> [{v}]", "<at> [{v}]", "by <phone> at [{v}]")),
    "fr": ((), ("<au> [{v}]", "par <téléphone> au [{v}]")),
    "es": ((), ("<al> [{v}]", "en el <teléfono> [{v}]")),
    "de": ((), ("<unter> [{v}]", "<telefonisch> unter [{v}]")),
    "it": ((), ("al <numero> [{v}]", "<telefonicamente> al numero [{v}]")),
    "pt": ((), ("pelo <telefone> [{v}]", "através do <número> [{v}]")),
}


def _with_extension(way: Way, context: Context) -> tuple[str, str]:
    """A fixed-line number of the country with an extension behind it, and the extension word (COUNTRY_EXTENSIONS: the words of the country,
    else EXTENSIONS: the words of the language)."""
    extension = fill_pattern(way.rng, way.pick(COUNTRY_EXTENSIONS.get(context.country, EXTENSIONS[context.lang])))
    return f"{_landline(way, context)}{way.pick((' ', ', '), (2, 1))}{extension}", re.match(r"\D+", extension)[0].strip()


@maker("phone_extension", serves=_fixed_line)
def phone_extension(rng: random.Random, context: Context) -> Made:
    """A fixed-line number with its extension, as one value. The cue is the extension word, inside the value. A person under 16 has no
    extension of a switchboard."""
    if common.age_in_years(context) < common.WORKING_AGE:
        raise Unfit(f"phone_extension: the person is under {common.WORKING_AGE} years old")
    way = Way(rng, context, "phone_extension")
    value, word = _with_extension(way, context)
    return _carried(way, context, "phone_extension", PHONE_CARRIERS, _phrasing("phone_extension", context), value, cue=word)


SIP_HOSTS = ("voip.example.com", "sip.example.net", "pbx.example.org", "sip.telefonie.example", "voip.provider.example")
# format -> (the syntax around the number with "{v}" at its place, True if the number keeps its plus sign, the tags of the format, its names in
# English: _tags)
PHONE_LINKS = _known("phone_in_uri_or_app_id", {
    "tel link": (("tel:{v}",), True, ("tel",), ("Phone link",)),
    "WhatsApp link": (("https://wa.me/{v}", "https://wa.me/{v}", "wa.me/{v}"), False, ("WhatsApp", "wa.me"), ()),
    "WhatsApp JID": (("{v}@s.whatsapp.net",), False, ("JID", "WhatsApp ID"), ()),
    "SIP": (("sip:{v}@{host}",), True, ("SIP", "SIP URI"), ()),
    "reservation line": (("SSR CTCM {v}",), False, ("SSR CTCM", "CTCM"), ()),
})


@maker("phone_in_uri_or_app_id", serves=_home, after=tuple(PHONE_PATTERNS))
def phone_in_uri_or_app_id(rng: random.Random, context: Context) -> Made:
    """The phone number of the sheet, else a mobile number of the country, as a link or an app holds it: the digits with the
    calling code. "tel:", "wa.me/" and "@s.whatsapp.net" are outside the span."""
    way = Way(rng, context, "phone_in_uri_or_app_id")
    description = _pick(way, "phone_in_uri_or_app_id", context, PHONE_LINKS)
    syntaxes, plus_sign, tags, in_english = PHONE_LINKS[description]
    labels, english = _tags(context, tags, in_english)
    sheet_number = _sheet_piece(context, tuple(PHONE_PATTERNS), "PHONE")
    digits = _dialled(context.country, sheet_number) if sheet_number else _dial(rng, context, rng.choice(E164_MOBILE[context.country]))[1:]
    number = f"+{digits}" if plus_sign else digits
    return _free(way, context, "phone_in_uri_or_app_id", number, description, labels, text=way.pick(syntaxes).format(v=number, host=rng.choice(SIP_HOSTS)), english=english)


FOREIGN_PHONES = _known("phone_other_country", {
    "NL": ("+31 6 {1|2|3|4|5|8}#######", "+316{1|2|3|4|5|8}#######", "+31 6 {1|2|3|4|5|8}# ## ## ##", "0031 6 {1|2|3|4|5|8}#######"),
    "PL": ("+48 {50|51|53|57|60|66|69|72|73|78|79|88}# ### ###", "+48{50|51|53|57|60|66|69|72|73|78|79|88}#######", "0048 {50|51|53|60|66|69}# ### ###"),
    "MA": ("+212 6 ## ## ## ##", "+212 6########", "+2126########", "00212 6 ## ## ## ##"),
    "IN": ("+91 {6|7|8|9}#### #####", "+91 {6|7|8|9}#########", "+91-{6|7|8|9}####-#####", "+91{6|7|8|9}#########"),
    "TR": ("+90 5{3|4|5}# ### ## ##", "+90 5{3|4|5}# #######", "+905{3|4|5}########", "0090 5{3|4|5}# ### ## ##"),
})


@maker("phone_other_country", serves=_home)
def phone_other_country(rng: random.Random, context: Context) -> Made:
    way = Way(rng, context, "phone_other_country")
    description = _pick(way, "phone_other_country", context, FOREIGN_PHONES)
    return _free(way, context, "phone_other_country", fill_pattern(rng, way.pick(FOREIGN_PHONES[description])), description)


# ---------------------------------------------------------------------------------------------- STREET_ADDRESS

# The formats of address_unit (each names a country). The unit of a home of these countries is in common.HOME_UNITS.
UNITS = _known("address_unit", dict.fromkeys(("US", "FR", "ES", "AT", "IT", "BR", "AR")))
if not set(UNITS) <= set(common.HOME_UNITS):
    raise ValueError(f"address_unit: common.HOME_UNITS has no unit for one of {sorted(UNITS)}")
UNIT_WORD = re.compile(r"[^\W\d_]{2,}\.?")  # the first word of a unit: Apt, Bât., étage, Stiege, scala, bloco
# A field label of the street line with its unit names the street ("Street address and unit", "Calle, número, piso y puerta"). A label of the
# second line or of the unit alone ("Address line 2", "Adresszusatz", "Piso y puerta") does not carry the value: the street stands in the
# line above, and by the taxonomy a unit that is written alone has no label.
STREET_WORD = re.compile(r"street|address|\brue\b|adresse|calle|direcci[oó]n|domicilio|stra[ßs]e|anschrift|\bvia\b|indirizzo|residenza|\brua\b|morada|endere[cç]o|"
                         r"logradouro", re.IGNORECASE)
SECOND_LINE = re.compile(r"2\b|^compl|^(?:adress|anschriften)zusatz|adresszeile", re.IGNORECASE)
UNIT_LINE_LABELS = {"fr": ("Adresse (rue, bâtiment, étage)", "Numéro, rue et appartement", "Adresse avec bâtiment et étage")}  # the pool has labels of the second line only
ADDRESS_CARRIERS: Carriers = {
    "en": ((), ("<at> [{v}]", "who <lives at> [{v}]")),
    "fr": ((), ("à l'<adresse> [{v}]", "<domicilié{e}> [{v}]")),
    "es": ((), ("con <domicilio> en [{v}]", "en la <dirección> [{v}]")),
    "de": ((), ("<wohnhaft> [{v}]", "unter der <Adresse> [{v}]")),
    "it": ((), ("<residente> in [{v}]", "all'<indirizzo> [{v}]")),
    "pt": ((), ("<residente> em [{v}]", "no <endereço> [{v}]")),
}
BOX_NUMBERS = ("Z#", "Z##", "Z###", "Z####")
GERMAN_BOX_NUMBERS = (*BOX_NUMBERS, "Z# ## ##")
# country -> (format, the words for a PO box, patterns of the box number)
PO_BOXES = {
    "US": ("en", ("PO Box", "P.O. Box", "PO BOX", "Post Office Box"), BOX_NUMBERS), "GB": ("en", ("PO Box", "P.O. Box"), BOX_NUMBERS),
    "IE": ("en", ("PO Box", "P.O. Box"), BOX_NUMBERS), "AU": ("en", ("PO Box", "P.O. Box", "GPO Box"), BOX_NUMBERS),
    "CA": ("en", ("PO Box", "P.O. Box"), BOX_NUMBERS), "FR": ("fr", ("BP", "B.P.", "Boîte postale"), BOX_NUMBERS),
    "BE": ("fr", ("BP", "B.P.", "Boîte postale"), BOX_NUMBERS), "CH_FR": ("CH", ("Case postale", "CP"), BOX_NUMBERS),
    "QC": ("QC", ("C.P.", "CP", "Case postale"), BOX_NUMBERS), "ES": ("es", ("Apartado de Correos", "Apdo. de Correos", "Apartado", "Apdo."), BOX_NUMBERS),
    "MX": ("es", ("Apartado Postal", "Apdo. Postal", "A.P."), BOX_NUMBERS), "AR": ("es", ("Casilla de Correo", "C.C."), BOX_NUMBERS),
    "CO": ("es", ("Apartado Aéreo", "A.A."), BOX_NUMBERS), "DE": ("de", ("Postfach",), GERMAN_BOX_NUMBERS), "AT": ("de", ("Postfach",), BOX_NUMBERS),
    "CH_DE": ("de", ("Postfach",), BOX_NUMBERS), "IT": ("it", ("Casella Postale", "C.P.", "Cas. Post."), BOX_NUMBERS),
    "PT": ("pt", ("Apartado", "Apartado Postal"), BOX_NUMBERS), "BR": ("BR", ("Caixa Postal", "Cx. Postal", "CP"), BOX_NUMBERS),
}
for _country, (_description, _, _) in PO_BOXES.items():
    if _description not in common.descriptions("po_box", _country, LANGUAGE_OF[_country]):
        raise ValueError(f"po_box: the taxonomy offers no format {_description!r} to {_country}")
# The entity types of the fields of a split address, beside the street field: the postal code type of the country, town, region, country.
POSTAL_CODE_TYPE = {country: entity_type.id for entity_type in taxonomy.entity_types_of("POSTAL_CODE") for country in entity_type.countries}
VCARD_HEADS = ("ADR:", "ADR;TYPE=HOME:", "ADR;TYPE=home:")
# The keys of street, town and postal code in a JSON object, by the key of the street.
ADDRESS_KEYS = {"line1": ("city", "postal_code"), "street": ("city", "zip"), "addressLine1": ("city", "postalCode"), "street_address": ("locality", "postal_code")}
JSON_PUNCTUATION = {"compact": (":", ","), "spaced": (": ", ", ")}


@maker("address_unit", serves=_where("address_unit", UNITS), after=("po_box",))
def address_unit(rng: random.Random, context: Context) -> Made:
    """The street line of the home address of the person with its flat, floor or door, as one value. In a sentence the cue is the unit word
    inside the value (Apt, étage, Stiege), else the address word of the phrase. In a field the label names the street line with its unit, never
    the second line of the address alone (STREET_WORD, SECOND_LINE). A home of a special form (a rural route) and a home in a street without
    numbers have no unit."""
    common.one_postal_address("address_unit", context)
    way, home = Way(rng, context, "address_unit"), common.home(context)
    description = _pick(way, "address_unit", context, UNITS)
    if not home.unit:
        raise Unfit(f"address_unit: the home of the person has no flat, floor or door ({home.special or 'a street without numbers'})")
    word, line = UNIT_WORD.search(home.unit), common.street_line(way, context, home, True)
    if not (context.field or context.cell):
        return _in_phrase(way, context, ADDRESS_CARRIERS[context.lang][1], description, word[0] if word else "", v=line)
    labels, english = ([label for label in found if STREET_WORD.search(label) and not SECOND_LINE.search(label)] for found in (
        (*field_labels("address_unit", context.lang, context.country), *UNIT_LINE_LABELS.get(context.lang, ())), common.english_labels("address_unit")))
    if not labels:
        raise Unfit(f"address_unit: no field label of {context.country} names the street line with its unit")
    return _in_field(way, context, "address_unit", line, description, labels, english=english)


@maker("po_box", serves=_home, after=common.STREET_TYPES)
def po_box(rng: random.Random, context: Context) -> Made:
    """A PO box of the country. Not beside a street address of the same person (common.one_postal_address)."""
    common.one_postal_address("po_box", context)
    way = Way(rng, context, "po_box")
    description, words, numbers = PO_BOXES[context.country]
    return _free(way, context, "po_box", f"{way.pick(words)} {fill_pattern(rng, rng.choice(numbers))}", description)


def _vcard_address(way: Way, fields: dict[str, tuple[str, str]]) -> Syntax:
    """The ADR property of a vCard: post office box;extended address;street;locality;region;postal code;country."""
    segments = [(";;", ""), fields["street"], (";", ""), fields["town"], (";", ""), fields["region"], (";", ""), fields["code"], (";", ""), fields["country"]]
    return way.pick(VCARD_HEADS, (2, 1, 1)), segments, ""


def _hl7_address(way: Way, fields: dict[str, tuple[str, str]]) -> Syntax:
    """An XAD value of HL7 v2: street^other designation^city^state^postal code^country, often in capitals."""
    segments = [fields["street"], ("^^", ""), fields["town"], ("^", ""), fields["region"], ("^", ""), fields["code"], ("^", ""), fields["iso"]]
    return "", [(text.upper(), entity_id) for text, entity_id in segments] if way.pick((UPPER_CASE, AS_WRITTEN), (0.6, 0.4)) == UPPER_CASE else segments, ""


def _json_address(way: Way, fields: dict[str, tuple[str, str]]) -> Syntax:
    """A JSON object with the street, the town and the postal code under keys of their own."""
    colon, comma = JSON_PUNCTUATION[way.pick(tuple(JSON_PUNCTUATION))]
    street = way.pick(tuple(ADDRESS_KEYS))
    town, code = ADDRESS_KEYS[street]
    keys = [(f'{{"{street}"{colon}"', ""), (f'"{comma}"{town}"{colon}"', ""), (f'"{comma}"{code}"{colon}"', "")]
    return "", [keys[0], fields["street"], keys[1], fields["town"], keys[2], fields["code"], ('"}', "")], ""


# The type of a letter code of a region or of a country (decision S05 of label space v2), and the shape of such a code (OH, NSW, ANT; the
# shape of wide_pools.PLACE_CODE, which this module cannot import: the pool builder imports the makers).
PLACE_CODE_TYPE = "region_or_country_code_in_address_field"
PLACE_CODE = re.compile(r"[A-ZÄÖÜ][A-Za-zÄÖÜ]{0,2}")


# The countries whose addresses write the letter code of a unit below the first level in the region slot: the code of the province in Italy
# (MI, NU; AO is the code of the one province of the Valle d'Aosta). In every other country of the project a letter code of the place pool
# names a first-level region (tests/test_makers_contact.py checks this on every place of the pools).
SMALLER_UNIT_CODES = frozenset({"IT"})


def _region_slot_type(value: str, country: str, lies: common.Area) -> str:
    """The entity type of the value in the region slot of a structured address (decision S05). The name of a first-level region is a
    region_or_state (Buenos Aires, Madrid, CDMX). A short form of a first-level region is a letter code of the code type: a code by its
    shape (SD, NSW, ANT), or an abbreviation with a full stop of the first-level region in which the home lies (Jal. for Jalisco). Every
    other value names a unit below the first level, by its name (County Down, Co. Mayo, Burgos) or by its code (the province of an Italian
    home: NU; the lead's decision 12 of gate G3): a district_or_county, class LOCATION, so that the unit has one class under both forms."""
    if gazetteer.region_of(value, country):
        return "region_or_state"
    if PLACE_CODE.fullmatch(value):
        return "district_or_county" if country in SMALLER_UNIT_CODES else PLACE_CODE_TYPE
    return PLACE_CODE_TYPE if "." in value and gazetteer.region_of(lies.region, country) else "district_or_county"


# format -> (the address in the syntax of the format, the field labels of the format)
JSON_FIELDS = "address split in JSON fields"
STRUCTURED_ADDRESSES = _known("address_structured_syntax", {
    "vCard": (_vcard_address, ("ADR", "vCard ADR")), "HL7 v2": (_hl7_address, ("PID-11", "PID.11", "XAD")),
    JSON_FIELDS: (_json_address, ("address", "postal_address", "addr")),
})


@maker("address_structured_syntax", serves=_home, after=("po_box",))
def address_structured_syntax(rng: random.Random, context: Context) -> Made:
    """The home address of the person in the syntax of a vCard, an HL7 field or a JSON object, with one labelled piece per field: the
    street field is STREET_ADDRESS, the postal code POSTAL_CODE, the town LOCATION, the country REGION_OR_COUNTRY (its name, or its ISO code as a
    value of the code type), and the region slot has the type of its value (_region_slot_type: REGION_OR_COUNTRY for a first-level region,
    LOCATION for a unit below it). The separators and the empty fields have no label. Military mail has a post office in the place of a
    town: it is not made."""
    common.one_postal_address("address_structured_syntax", context)
    way, home = Way(rng, context, "address_structured_syntax"), common.home(context)
    if home.special == common.MILITARY_MAIL:
        raise Unfit("address_structured_syntax: the home of the person is a military post office, which has no town")
    # the JSON object has English keys (ADDRESS_KEYS): it does not stand in a file whose keys are of another language (D18)
    local_keys = context.label_style != "words" and not context.english_keys and context.lang != common.ENGLISH
    description = _pick(way, "address_structured_syntax", context, [name for name in STRUCTURED_ADDRESSES if not (local_keys and name == JSON_FIELDS)])
    syntax_of, labels = STRUCTURED_ADDRESSES[description]
    name, iso = common.COUNTRY_NAMES[context.country]
    fields = {
        "street": (common.street_line(way, context, home, home.shows_unit), "address_structured_syntax"), "town": (home.place["city"], "city"),
        "region": (home.place["region"], _region_slot_type(home.place["region"], context.country, home.area)),
        "code": (home.postcode, POSTAL_CODE_TYPE[context.country]), "country": (name, "country"), "iso": (iso, PLACE_CODE_TYPE),
    }
    head, segments, tail = syntax_of(way, fields)
    return _split(way, [segment for segment in segments if segment[0]], description, _label(way, context, "address_structured_syntax", labels, labels), head, tail)


# ---------------------------------------------------------------------------------------------- GEO_COORDINATES

# country -> region of a home (common.Area.region) -> latitude and longitude of its main town, in degrees. A position of a person lies near
# that town, inside the region of the home (the lead's decision D19; pilot 3 showed a point in the Entlebuch beside an address in Zürich).
REGION_POINTS = {
    "US": {
        "Alabama": (32.38, -86.30), "Alaska": (61.22, -149.90), "Arizona": (33.45, -112.07), "Arkansas": (34.75, -92.29), "California": (38.58, -121.49),
        "Colorado": (39.74, -104.99), "Connecticut": (41.76, -72.68), "Delaware": (39.16, -75.52), "District of Columbia": (38.90, -77.03),
        "Florida": (28.54, -81.38), "Georgia": (33.75, -84.39), "Hawaii": (21.31, -157.86), "Idaho": (43.62, -116.20), "Illinois": (39.80, -89.65),
        "Indiana": (39.77, -86.16), "Iowa": (41.59, -93.62), "Kansas": (39.05, -95.68), "Kentucky": (38.20, -84.87), "Louisiana": (30.45, -91.15),
        "Maine": (44.31, -69.78), "Maryland": (39.29, -76.61), "Massachusetts": (42.36, -71.06), "Michigan": (42.73, -84.55), "Minnesota": (44.95, -93.09),
        "Mississippi": (32.30, -90.18), "Missouri": (38.58, -92.17), "Montana": (46.59, -112.04), "Nebraska": (40.81, -96.70), "Nevada": (36.17, -115.14),
        "New Hampshire": (43.21, -71.54), "New Jersey": (40.22, -74.76), "New Mexico": (35.08, -106.65), "New York": (42.65, -73.75),
        "North Carolina": (35.78, -78.64), "North Dakota": (46.81, -100.78), "Ohio": (39.96, -83.00), "Oklahoma": (35.47, -97.52), "Oregon": (44.94, -123.03),
        "Pennsylvania": (40.27, -76.88), "Rhode Island": (41.82, -71.41), "South Carolina": (34.00, -81.03), "South Dakota": (44.37, -100.35),
        "Tennessee": (36.16, -86.78), "Texas": (30.27, -97.74), "Utah": (40.76, -111.89), "Vermont": (44.26, -72.58), "Virginia": (37.54, -77.44),
        "Washington": (47.04, -122.90), "West Virginia": (38.35, -81.63), "Wisconsin": (43.07, -89.40), "Wyoming": (41.14, -104.82),
    },
    "CA": {
        "Ontario": (43.65, -79.38), "British Columbia": (49.28, -123.12), "Alberta": (53.55, -113.49), "Nova Scotia": (44.65, -63.58),
        "Saskatchewan": (50.45, -104.62), "New Brunswick": (45.96, -66.64), "Manitoba": (49.90, -97.14), "Newfoundland and Labrador": (47.56, -52.71),
        "Prince Edward Island": (46.24, -63.13), "Yukon": (60.72, -135.06), "Northwest Territories": (62.45, -114.37), "Nunavut": (63.75, -68.52),
    },
    "QC": {
        "Montréal": (45.50, -73.57), "Laval": (45.57, -73.69), "Montérégie": (45.53, -73.52), "Laurentides": (45.78, -74.00), "Lanaudière": (46.02, -73.44),
        "Outaouais": (45.48, -75.70), "Abitibi-Témiscamingue": (48.24, -79.02), "Mauricie": (46.35, -72.55), "Estrie": (45.40, -71.89),
        "Centre-du-Québec": (45.88, -72.48), "Nord-du-Québec": (49.91, -74.37), "Capitale-Nationale": (46.81, -71.21), "Chaudière-Appalaches": (46.80, -71.18),
        "Saguenay–Lac-Saint-Jean": (48.43, -71.07), "Bas-Saint-Laurent": (48.45, -68.52), "Gaspésie–Îles-de-la-Madeleine": (48.83, -64.48),
        "Côte-Nord": (50.21, -66.38),
    },
    "GB": {
        "Bedfordshire": (52.14, -0.47), "Berkshire": (51.45, -0.97), "Buckinghamshire": (51.82, -0.81), "Cambridgeshire": (52.21, 0.12), "Cheshire": (53.19, -2.89),
        "Cornwall": (50.26, -5.05), "County Antrim": (54.72, -6.21), "Cumbria": (54.89, -2.93), "Derbyshire": (52.92, -1.48), "Devon": (50.72, -3.53),
        "Dorset": (50.71, -2.44), "Durham": (54.78, -1.58), "East Sussex": (50.87, 0.01), "England": (51.45, -2.59), "Essex": (51.74, 0.47), "Fife": (56.11, -3.16),
        "Gloucestershire": (51.86, -2.24), "Greater London": (51.51, -0.13), "Greater Manchester": (53.48, -2.24), "Gwynedd": (53.14, -4.27),
        "Hampshire": (51.06, -1.31), "Hertfordshire": (51.80, -0.08), "Kent": (51.27, 0.52), "Lancashire": (53.76, -2.70), "Leicestershire": (52.64, -1.13),
        "Lincolnshire": (53.23, -0.54), "Merseyside": (53.41, -2.98), "Norfolk": (52.63, 1.30), "North Yorkshire": (53.96, -1.08), "Northamptonshire": (52.24, -0.90),
        "Northern Ireland": (54.60, -5.93), "Northumberland": (55.17, -1.69), "Nottinghamshire": (52.95, -1.15), "Orkney Islands": (58.98, -2.96),
        "Oxfordshire": (51.75, -1.26), "Pembrokeshire": (51.80, -4.97), "Powys": (52.24, -3.38), "Scotland": (55.95, -3.19), "Shetland Islands": (60.15, -1.15),
        "Shropshire": (52.71, -2.75), "Somerset": (51.02, -3.10), "South Yorkshire": (53.38, -1.47), "Staffordshire": (52.81, -2.12), "Suffolk": (52.06, 1.16),
        "Surrey": (51.24, -0.57), "Tyne and Wear": (54.98, -1.61), "Wales": (51.48, -3.18), "Warwickshire": (52.28, -1.58), "West Midlands": (52.48, -1.89),
        "West Sussex": (50.84, -0.78), "West Yorkshire": (53.80, -1.55), "Wiltshire": (51.32, -2.21), "Worcestershire": (52.19, -2.22),
    },
    "IE": {
        "Carlow": (52.84, -6.93), "Cavan": (53.99, -7.36), "Clare": (52.84, -8.98), "Cork": (51.90, -8.47), "Donegal": (54.95, -7.73), "Dublin": (53.35, -6.26),
        "Dublin City": (53.35, -6.26), "Galway": (53.27, -9.05), "Kerry": (52.27, -9.70), "Kildare": (53.22, -6.66), "Kilkenny": (52.65, -7.25),
        "Laois": (53.03, -7.30), "Leitrim": (53.95, -8.09), "Limerick": (52.66, -8.63), "Longford": (53.73, -7.80), "Louth": (54.00, -6.40), "Mayo": (53.86, -9.30),
        "Meath": (53.65, -6.68), "Monaghan": (54.25, -6.97), "Offaly": (53.27, -7.49), "Roscommon": (53.63, -8.19), "Sligo": (54.27, -8.48),
        "Tipperary": (52.36, -7.70), "Waterford": (52.26, -7.11), "Westmeath": (53.53, -7.34), "Wexford": (52.34, -6.46), "Wicklow": (52.98, -6.04),
    },
    "AU": {
        "New South Wales": (-33.87, 151.21), "Victoria": (-37.81, 144.96), "Queensland": (-27.47, 153.03), "South Australia": (-34.93, 138.60),
        "Western Australia": (-31.95, 115.86), "Tasmania": (-42.88, 147.33), "Northern Territory": (-12.46, 130.84), "Australian Capital Territory": (-35.28, 149.13),
    },
    "FR": {
        "Ain": (46.20, 5.23), "Aisne": (49.56, 3.62), "Allier": (46.57, 3.33), "Alpes-de-Haute-Provence": (44.09, 6.24), "Hautes-Alpes": (44.56, 6.08),
        "Alpes-Maritimes": (43.70, 7.27), "Ardèche": (44.74, 4.60), "Ardennes": (49.77, 4.72), "Ariège": (42.97, 1.61), "Aube": (48.30, 4.07), "Aude": (43.21, 2.35),
        "Aveyron": (44.35, 2.57), "Bouches-du-Rhône": (43.30, 5.37), "Calvados": (49.18, -0.37), "Cantal": (44.93, 2.44), "Charente": (45.65, 0.16),
        "Charente-Maritime": (46.16, -1.15), "Cher": (47.08, 2.40), "Corrèze": (45.27, 1.77), "Corse-du-Sud": (41.92, 8.74), "Haute-Corse": (42.70, 9.45),
        "Côte-d'Or": (47.32, 5.04), "Côtes-d'Armor": (48.51, -2.76), "Creuse": (46.17, 1.87), "Dordogne": (45.18, 0.72), "Doubs": (47.24, 6.02), "Drôme": (44.93, 4.89),
        "Eure": (49.02, 1.15), "Eure-et-Loir": (48.45, 1.49), "Finistère": (48.00, -4.10), "Gard": (43.84, 4.36), "Haute-Garonne": (43.60, 1.44), "Gers": (43.65, 0.59),
        "Gironde": (44.84, -0.58), "Hérault": (43.61, 3.88), "Ille-et-Vilaine": (48.11, -1.68), "Indre": (46.81, 1.69), "Indre-et-Loire": (47.39, 0.69),
        "Isère": (45.19, 5.72), "Jura": (46.67, 5.55), "Landes": (43.89, -0.50), "Loir-et-Cher": (47.59, 1.33), "Loire": (45.44, 4.39), "Haute-Loire": (45.04, 3.88),
        "Loire-Atlantique": (47.22, -1.55), "Loiret": (47.90, 1.90), "Lot": (44.45, 1.44), "Lot-et-Garonne": (44.20, 0.62), "Lozère": (44.52, 3.50),
        "Maine-et-Loire": (47.47, -0.55), "Manche": (49.12, -1.09), "Marne": (48.96, 4.36), "Haute-Marne": (48.11, 5.14), "Mayenne": (48.07, -0.77),
        "Meurthe-et-Moselle": (48.69, 6.18), "Meuse": (48.77, 5.16), "Morbihan": (47.66, -2.76), "Moselle": (49.12, 6.18), "Nièvre": (46.99, 3.16), "Nord": (50.63, 3.06),
        "Oise": (49.43, 2.08), "Orne": (48.43, 0.09), "Pas-de-Calais": (50.29, 2.78), "Puy-de-Dôme": (45.78, 3.08), "Pyrénées-Atlantiques": (43.30, -0.37),
        "Hautes-Pyrénées": (43.23, 0.07), "Pyrénées-Orientales": (42.70, 2.90), "Bas-Rhin": (48.58, 7.75), "Haut-Rhin": (48.08, 7.36), "Rhône": (45.76, 4.84),
        "Haute-Saône": (47.62, 6.15), "Saône-et-Loire": (46.31, 4.83), "Sarthe": (48.00, 0.20), "Savoie": (45.57, 5.92), "Haute-Savoie": (45.90, 6.13),
        "Paris": (48.86, 2.35), "Seine-Maritime": (49.44, 1.10), "Seine-et-Marne": (48.54, 2.66), "Yvelines": (48.80, 2.13), "Deux-Sèvres": (46.32, -0.46),
        "Somme": (49.89, 2.30), "Tarn": (43.93, 2.15), "Tarn-et-Garonne": (44.02, 1.35), "Var": (43.12, 5.93), "Vaucluse": (43.95, 4.81), "Vendée": (46.67, -1.43),
        "Vienne": (46.58, 0.34), "Haute-Vienne": (45.83, 1.26), "Vosges": (48.17, 6.45), "Yonne": (47.80, 3.57), "Territoire de Belfort": (47.64, 6.86),
        "Essonne": (48.63, 2.44), "Hauts-de-Seine": (48.89, 2.21), "Seine-Saint-Denis": (48.91, 2.44), "Val-de-Marne": (48.79, 2.46), "Val-d'Oise": (49.04, 2.08),
        "La Réunion": (-20.88, 55.45), "Mayotte": (-12.78, 45.23), "Guadeloupe": (16.00, -61.73), "Martinique": (14.60, -61.07), "Guyane": (4.93, -52.33),
    },
    "BE": {"Bruxelles-Capitale": (50.85, 4.35), "Brabant wallon": (50.72, 4.61), "Hainaut": (50.45, 3.95), "Liège": (50.63, 5.57), "Luxembourg": (49.68, 5.82),
           "Namur": (50.47, 4.87)},
    "CH_DE": {
        "Zürich": (47.38, 8.54), "Bern": (46.95, 7.45), "Luzern": (47.05, 8.31), "Uri": (46.88, 8.64), "Schwyz": (47.02, 8.65), "Obwalden": (46.90, 8.25),
        "Nidwalden": (46.96, 8.37), "Glarus": (47.04, 9.07), "Zug": (47.17, 8.52), "Freiburg": (46.81, 7.16), "Solothurn": (47.21, 7.54), "Basel-Stadt": (47.56, 7.59),
        "Basel-Landschaft": (47.48, 7.73), "Schaffhausen": (47.70, 8.63), "Appenzell Ausserrhoden": (47.39, 9.28), "Appenzell Innerrhoden": (47.33, 9.41),
        "St. Gallen": (47.42, 9.38), "Graubünden": (46.85, 9.53), "Aargau": (47.39, 8.05), "Thurgau": (47.56, 8.90), "Wallis": (46.23, 7.36), "Tessin": (46.19, 9.02),
        "Waadt": (46.52, 6.63), "Neuenburg": (46.99, 6.93), "Genf": (46.20, 6.14), "Jura": (47.37, 7.34),
    },
    "CH_FR": {"Vaud": (46.52, 6.63), "Valais": (46.23, 7.36), "Fribourg": (46.81, 7.16), "Neuchâtel": (46.99, 6.93), "Genève": (46.20, 6.14), "Jura": (47.37, 7.34),
              "Berne": (47.14, 7.25)},
    "ES": {
        "Madrid": (40.42, -3.70), "Barcelona": (41.39, 2.17), "Asturias": (43.36, -5.85), "Burgos": (42.34, -3.70), "Cantabria": (43.46, -3.81), "Málaga": (36.72, -4.42),
        "Islas Baleares": (39.57, 2.65), "Alicante": (38.35, -0.48), "A Coruña": (43.37, -8.40), "Badajoz": (38.88, -6.97), "Salamanca": (40.97, -5.66),
        "Ciudad Real": (38.99, -3.93), "Valencia": (39.47, -0.38), "Sevilla": (37.39, -5.98), "Zaragoza": (41.65, -0.89), "Murcia": (37.99, -1.13),
        "Las Palmas": (28.12, -15.43), "Vizcaya": (43.26, -2.93), "Pontevedra": (42.43, -8.64), "Cádiz": (36.53, -6.29), "Albacete": (38.99, -1.86),
        "Tarragona": (41.12, 1.25), "León": (42.60, -5.57), "Jaén": (37.77, -3.79), "Orense": (42.34, -7.86), "Cáceres": (39.47, -6.37), "Toledo": (39.86, -4.02),
        "Guadalajara": (40.63, -3.17), "Zamora": (41.50, -5.75), "Segovia": (40.95, -4.12), "Soria": (41.76, -2.47), "Córdoba": (37.89, -4.78), "Granada": (37.18, -3.60),
        "Santa Cruz de Tenerife": (28.47, -16.25), "Navarra": (42.82, -1.64), "Almería": (36.84, -2.46), "Guipúzcoa": (43.32, -1.98), "Castellón": (39.99, -0.04),
        "La Rioja": (42.47, -2.45), "Huelva": (37.26, -6.95), "Gerona": (41.98, 2.82), "Lugo": (43.01, -7.56), "Huesca": (42.14, -0.41), "Teruel": (40.34, -1.11),
        "Cuenca": (40.07, -2.14), "Valladolid": (41.65, -4.72), "Álava": (42.85, -2.67), "Lérida": (41.62, 0.62), "Palencia": (42.01, -4.53), "Ávila": (40.66, -4.70),
        "Ceuta": (35.89, -5.32), "Melilla": (35.29, -2.94),
    },
    "MX": {
        "Ciudad de México": (19.43, -99.13), "Jalisco": (20.67, -103.35), "Veracruz": (19.17, -96.13), "Guanajuato": (21.12, -101.68), "Michoacán": (19.70, -101.19),
        "Nuevo León": (25.67, -100.31), "Puebla": (19.04, -98.20), "Chihuahua": (28.63, -106.07), "Sonora": (29.07, -110.96), "Oaxaca": (17.06, -96.72),
        "Coahuila": (25.42, -101.00), "Estado de México": (19.29, -99.66), "Sinaloa": (24.81, -107.39), "Guerrero": (16.85, -99.88), "Chiapas": (16.75, -93.12),
        "Baja California Sur": (24.14, -110.31), "Baja California": (32.51, -117.04), "San Luis Potosí": (22.15, -100.98), "Quintana Roo": (21.16, -86.85),
        "Tamaulipas": (23.74, -99.14), "Hidalgo": (20.12, -98.73), "Zacatecas": (22.77, -102.58), "Yucatán": (20.97, -89.62), "Querétaro": (20.59, -100.39),
        "Morelos": (18.92, -99.23), "Tabasco": (17.99, -92.93), "Campeche": (19.85, -90.53), "Colima": (19.24, -103.72), "Durango": (24.03, -104.65),
        "Aguascalientes": (21.88, -102.29), "Nayarit": (21.50, -104.89), "Tlaxcala": (19.32, -98.24),
    },
    "AR": {
        "Ciudad Autónoma de Buenos Aires": (-34.60, -58.38), "Buenos Aires": (-34.92, -57.95), "Córdoba": (-31.42, -64.18), "Santa Fe": (-32.95, -60.65),
        "Salta": (-24.79, -65.41), "Misiones": (-27.37, -55.90), "Entre Ríos": (-31.73, -60.53), "Chubut": (-43.25, -65.31), "Río Negro": (-40.81, -63.00),
        "Mendoza": (-32.89, -68.84), "Neuquén": (-38.95, -68.06), "San Juan": (-31.54, -68.53), "Chaco": (-27.45, -58.99), "Corrientes": (-27.47, -58.83),
        "Jujuy": (-24.19, -65.30), "La Rioja": (-29.41, -66.86), "Catamarca": (-28.47, -65.78), "Tucumán": (-26.82, -65.22), "San Luis": (-33.30, -66.34),
        "Santa Cruz": (-51.62, -69.22), "La Pampa": (-36.62, -64.29), "Santiago del Estero": (-27.78, -64.26), "Formosa": (-26.18, -58.18),
        "Tierra del Fuego": (-54.80, -68.30),
    },
    "CO": {
        "Amazonas": (-4.21, -69.94), "Antioquia": (6.25, -75.56), "Arauca": (7.08, -70.76), "Atlántico": (10.97, -74.80), "Bogotá D.C.": (4.71, -74.07),
        "Bolívar": (10.39, -75.48), "Boyacá": (5.54, -73.36), "Caldas": (5.07, -75.52), "Caquetá": (1.61, -75.61), "Casanare": (5.34, -72.39), "Cauca": (2.44, -76.61),
        "Cesar": (10.46, -73.25), "Chocó": (5.69, -76.66), "Cundinamarca": (5.02, -74.00), "Córdoba": (8.75, -75.88), "Guainía": (3.87, -67.92),
        "Guaviare": (2.57, -72.64), "Huila": (2.93, -75.28), "La Guajira": (11.54, -72.91), "Magdalena": (11.24, -74.20), "Meta": (4.14, -73.63),
        "Nariño": (1.21, -77.28), "Norte de Santander": (7.89, -72.50), "Putumayo": (1.15, -76.65), "Quindío": (4.53, -75.68), "Risaralda": (4.81, -75.69),
        "San Andrés y Providencia": (12.58, -81.70), "Santander": (7.12, -73.12), "Sucre": (9.30, -75.40), "Tolima": (4.44, -75.23),
        "Valle del Cauca": (3.45, -76.53), "Vaupés": (1.25, -70.23), "Vichada": (6.19, -67.49),
    },
    "DE": {
        "Baden-Württemberg": (48.78, 9.18), "Region Stuttgart": (48.78, 9.18), "Bayern": (48.14, 11.58), "Oberbayern": (48.14, 11.58), "Mittelfranken": (49.45, 11.08),
        "Berlin": (52.52, 13.40), "Brandenburg": (52.40, 13.06), "Bremen": (53.08, 8.80), "Hamburg": (53.55, 9.99), "Hessen": (50.11, 8.68),
        "Mecklenburg-Vorpommern": (53.63, 11.41), "Niedersachsen": (52.37, 9.73), "Region Hannover": (52.37, 9.73), "Nordrhein-Westfalen": (51.23, 6.78),
        "Städteregion Aachen": (50.78, 6.08), "Rheinland-Pfalz": (50.00, 8.27), "Saarland": (49.32, 6.75), "Regionalverband Saarbrücken": (49.23, 7.00),
        "Sachsen": (51.05, 13.74), "Sachsen-Anhalt": (52.13, 11.63), "Schleswig-Holstein": (54.32, 10.14), "Thüringen": (50.98, 11.03),
    },
    "AT": {"Wien": (48.21, 16.37), "Niederösterreich": (48.20, 15.63), "Steiermark": (47.07, 15.44), "Oberösterreich": (48.31, 14.29), "Tirol": (47.27, 11.39),
           "Kärnten": (46.62, 14.31), "Salzburg": (47.80, 13.04), "Burgenland": (47.85, 16.53), "Vorarlberg": (47.50, 9.75)},
    "IT": {
        "Lazio": (41.90, 12.50), "Lombardia": (45.46, 9.19), "Campania": (40.85, 14.27), "Piemonte": (45.07, 7.69), "Toscana": (43.77, 11.26),
        "Emilia-Romagna": (44.49, 11.34), "Sicilia": (38.12, 13.36), "Veneto": (45.44, 12.32), "Puglia": (41.12, 16.87), "Liguria": (44.41, 8.93),
        "Calabria": (38.91, 16.59), "Sardegna": (39.22, 9.12), "Trentino-Alto Adige": (46.07, 11.12), "Marche": (43.62, 13.52), "Friuli-Venezia Giulia": (45.65, 13.78),
        "Abruzzo": (42.35, 13.40), "Umbria": (43.11, 12.39), "Basilicata": (40.64, 15.80), "Valle d'Aosta": (45.74, 7.32), "Molise": (41.56, 14.66),
    },
    "PT": {
        "Lisboa": (38.72, -9.14), "Porto": (41.15, -8.61), "Setúbal": (38.52, -8.89), "Leiria": (39.74, -8.81), "Viana do Castelo": (41.69, -8.83),
        "Coimbra": (40.21, -8.43), "Vila Real": (41.30, -7.74), "Aveiro": (40.64, -8.65), "Castelo Branco": (39.82, -7.49), "Beja": (38.02, -7.86),
        "Santarém": (39.24, -8.69), "Braga": (41.55, -8.42), "Évora": (38.57, -7.91), "Açores": (37.74, -25.67), "Guarda": (40.54, -7.27), "Bragança": (41.81, -6.76),
        "Portalegre": (39.29, -7.43), "Madeira": (32.65, -16.91), "Viseu": (40.66, -7.91), "Faro": (37.02, -7.93),
    },
    "BR": {
        "São Paulo": (-23.55, -46.63), "Minas Gerais": (-19.92, -43.94), "Rio Grande do Sul": (-30.03, -51.23), "Santa Catarina": (-27.60, -48.55),
        "Rio de Janeiro": (-22.91, -43.17), "Paraná": (-25.43, -49.27), "Bahia": (-12.97, -38.50), "Goiás": (-16.69, -49.26), "Espírito Santo": (-20.32, -40.34),
        "Pernambuco": (-8.05, -34.88), "Pará": (-1.46, -48.50), "Ceará": (-3.73, -38.53), "Maranhão": (-2.53, -44.30), "Alagoas": (-9.67, -35.74),
        "Mato Grosso do Sul": (-20.44, -54.65), "Sergipe": (-10.91, -37.07), "Mato Grosso": (-15.60, -56.10), "Amazonas": (-3.12, -60.02),
        "Rio Grande do Norte": (-5.79, -35.21), "Piauí": (-5.09, -42.80), "Rondônia": (-8.76, -63.90), "Roraima": (2.82, -60.67), "Tocantins": (-10.18, -48.33),
        "Paraíba": (-7.12, -34.86), "Amapá": (0.03, -51.07), "Acre": (-9.97, -67.81), "Distrito Federal": (-15.79, -47.88),
    },
}
POSITION_SPREAD = 0.04  # degrees of latitude and longitude around the main town of the region: about four kilometres, on its land
PLUS_CODE_ALPHABET = "23456789CFGHJMPQRVWX"
GEOHASH_ALPHABET = "0123456789bcdefghjkmnpqrstuvwxyz"
GRID_SQUARES = ("SU", "TQ", "SP", "SK", "SE", "SJ", "ST", "SX", "TL", "TG", "NZ", "NT", "NS", "SD", "SH", "SO", "TF", "TA", "NY", "NO", "NJ", "NH")
# country -> (mobile country code, mobile network codes)
MOBILE_NETWORKS = {
    "US": ("310", ("260", "410", "150")), "GB": ("234", ("10", "15", "20", "30")), "IE": ("272", ("01", "02", "05")), "AU": ("505", ("01", "02", "03")),
    "CA": ("302", ("220", "610", "720")), "QC": ("302", ("220", "610", "720")), "FR": ("208", ("01", "10", "15", "20")), "BE": ("206", ("01", "10", "20")),
    "CH_FR": ("228", ("01", "02", "03")), "CH_DE": ("228", ("01", "02", "03")), "ES": ("214", ("01", "03", "04", "07")), "MX": ("334", ("020", "030", "050")),
    "AR": ("722", ("07", "34", "310")), "CO": ("732", ("101", "103", "123")), "DE": ("262", ("01", "02", "03")), "AT": ("232", ("01", "03", "05")),
    "IT": ("222", ("01", "10", "88", "99")), "PT": ("268", ("01", "03", "06")), "BR": ("724", ("02", "05", "06", "10", "11")),
}


def _position(rng: random.Random, context: Context) -> tuple[float, float]:
    """Latitude and longitude of a point in the region of the home of the person: near the main town of the region (REGION_POINTS). A
    military post office lies in no region: a person with such a home has a point in the state that he or she comes from, like the phone
    number (_home_areas)."""
    points, home = REGION_POINTS[context.country], common.home(context)
    region = owned(context.person, "state_of_origin").choice(sorted(points)) if home.special == common.MILITARY_MAIL else home.area.region
    latitude, longitude = points[region]
    return round(latitude + rng.uniform(-POSITION_SPREAD, POSITION_SPREAD), 6), round(longitude + rng.uniform(-POSITION_SPREAD, POSITION_SPREAD), 6)


def _degrees(way: Way, latitude: float, longitude: float) -> tuple[str, str]:
    decimals = way.pick(("4", "5", "6"), (1, 2, 1))
    return f"{latitude:.{decimals}f}", f"{longitude:.{decimals}f}"


PAIR = "gps_decimal_degrees"  # the entity type of a piece of a position
PARAMETER_NAMES = {"lat, lon": ("lat", "lon"), "lat, lng": ("lat", "lng"), "latitude, longitude": ("latitude", "longitude")}
PAIR_SEPARATORS = (", ", ",")


def _decimal_pair(way: Way, latitude: str, longitude: str) -> Syntax:
    return "", [(f"{latitude}{way.pick(PAIR_SEPARATORS, (2, 1))}{longitude}", PAIR)], ""


def _url_parameters(way: Way, latitude: str, longitude: str) -> Syntax:
    """Each number is a piece of its own; the parameter names have no label."""
    first, second = PARAMETER_NAMES[way.pick(tuple(PARAMETER_NAMES))]
    return "", [(f"{first}=", ""), (latitude, PAIR), (f"&{second}=", ""), (longitude, PAIR)], ""


def _geo_uri(way: Way, latitude: str, longitude: str) -> Syntax:
    return "geo:", [(f"{latitude},{longitude}", PAIR)], ""


def _geojson_pair(way: Way, latitude: str, longitude: str) -> Syntax:
    return way.pick(("[", '"coordinates": ['), (2, 1)), [(f"{longitude}{way.pick(PAIR_SEPARATORS)}{latitude}", PAIR)], "]"


def _map_link(way: Way, latitude: str, longitude: str) -> Syntax:
    return "@", [(f"{latitude},{longitude}", PAIR)], f",{way.rng.randint(12, 19)}z"


# format -> (the position in the syntax of the format, the field labels of the format; none: the labels of the entity type)
DECIMAL_POSITIONS = _known("gps_decimal_degrees", {
    "pair": (_decimal_pair, ()), "URL parameters": (_url_parameters, ()), "geo URI": (_geo_uri, ()),
    "GeoJSON order (longitude first)": (_geojson_pair, ("coordinates", "lon, lat", "Lon/Lat")), "map link": (_map_link, ()),
})


@maker("gps_decimal_degrees", serves=_home)
def gps_decimal_degrees(rng: random.Random, context: Context) -> Made:
    """Both numbers of a position as one value. "geo:", the brackets of GeoJSON and the "@" and zoom of a map link are outside
    the span. In URL parameters the value has one piece per number."""
    way = Way(rng, context, "gps_decimal_degrees")
    description = _pick(way, "gps_decimal_degrees", context, DECIMAL_POSITIONS)
    syntax_of, labels = DECIMAL_POSITIONS[description]
    head, segments, tail = syntax_of(way, *_degrees(way, *_position(rng, context)))
    return _split(way, segments, description, _label(way, context, "gps_decimal_degrees", labels, labels), head, tail)


def _sexagesimal(value: float, parts_per_minute: int) -> tuple[int, int, int]:
    """Degrees, minutes and parts of a minute of an angle, rounded once so that no part reaches 60."""
    total = round(abs(value) * 60 * parts_per_minute)
    return total // (60 * parts_per_minute), total // parts_per_minute % 60, total % parts_per_minute


def _hemispheres(latitude: float, longitude: float) -> tuple[str, str]:
    return "N" if latitude >= 0 else "S", "E" if longitude >= 0 else "W"


POSITION_SEPARATORS = (" ", ", ")  # between latitude and longitude


def _dms(way: Way, latitude: float, longitude: float) -> str:
    parts = []
    for value, hemisphere in zip((latitude, longitude), _hemispheres(latitude, longitude), strict=True):
        degrees, minutes, tenths = _sexagesimal(value, 600)
        parts.append((f"{degrees}°{minutes:02d}'{tenths / 10:04.1f}\"{hemisphere}", f"{degrees}° {minutes}' {tenths / 10:.1f}\" {hemisphere}"))
    spaced = way.pick(("compact", "spaced"), (0.6, 0.4)) == "spaced"
    return way.pick(POSITION_SEPARATORS).join(part[spaced] for part in parts)


def _decimal_minutes(way: Way, latitude: float, longitude: float) -> str:
    parts = []
    for value, hemisphere in zip((latitude, longitude), _hemispheres(latitude, longitude), strict=True):
        degrees, minutes, thousandths = _sexagesimal(value, 1000)
        parts.append(f"{degrees}°{minutes:02d}.{thousandths:03d}'{hemisphere}")
    return way.pick(POSITION_SEPARATORS).join(parts)


def _exif_position(way: Way, latitude: float, longitude: float) -> str:
    """The value of the GPS position tag of an EXIF dump."""
    parts = []
    for value, hemisphere in zip((latitude, longitude), _hemispheres(latitude, longitude), strict=True):
        degrees, minutes, hundredths = _sexagesimal(value, 6000)
        parts.append(f"{degrees} deg {minutes}' {hundredths / 100:.2f}\" {hemisphere}")
    return ", ".join(parts)


EXIF_TAGS = ("GPS Position", "GPSPosition")
# format -> (the position in the format, the tags that stand before it and are its field labels; none: the labels of the entity type)
DMS_POSITIONS = _known("gps_dms", {"DMS": (_dms, ()), "decimal minutes": (_decimal_minutes, ()), "EXIF": (_exif_position, EXIF_TAGS)})


@maker("gps_dms", serves=_home)
def gps_dms(rng: random.Random, context: Context) -> Made:
    """A position in degrees, minutes and seconds. The tag name of an EXIF dump stands before the value, outside the span."""
    way = Way(rng, context, "gps_dms")
    description = _pick(way, "gps_dms", context, DMS_POSITIONS)
    position_of, tags = DMS_POSITIONS[description]
    position = position_of(way, *_position(rng, context))
    if not tags:
        return _free(way, context, "gps_dms", position, description)
    tag = way.pick(tags)  # under a field label the tag is the label: the value stands alone there
    return _free(way, context, "gps_dms", position, description, tags, cue=tag, text=None if context.field or context.cell else f"{tag}: {position}", english=tags)


def _plus_code(latitude: float, longitude: float) -> str:
    """The Open Location Code of 10 digits: five base-20 digit pairs of latitude and longitude, a plus sign after the eighth digit."""
    latitude_units, longitude_units = int((latitude + 90) * 8000), int((longitude + 180) * 8000)  # 1/8000 degree: the last digit pair
    digits = []
    for _ in range(5):
        digits += [PLUS_CODE_ALPHABET[longitude_units % 20], PLUS_CODE_ALPHABET[latitude_units % 20]]
        latitude_units, longitude_units = latitude_units // 20, longitude_units // 20
    code = "".join(reversed(digits))
    return f"{code[:8]}+{code[8:]}"


def _geohash(latitude: float, longitude: float, length: int = 9) -> str:
    """The geohash of a position: the bits of longitude and latitude in turn, five bits per character."""
    bounds, values, bits = [[-180.0, 180.0], [-90.0, 90.0]], (longitude, latitude), 0
    characters = []
    for index in range(length * 5):
        low, high = bounds[index % 2]
        upper = values[index % 2] >= (low + high) / 2
        bounds[index % 2][0 if upper else 1] = (low + high) / 2
        bits = bits * 2 + upper
        if index % 5 == 4:
            characters.append(GEOHASH_ALPHABET[bits])
            bits = 0
    return "".join(characters)


def _plus_code_of_position(way: Way, context: Context) -> str:
    return _plus_code(*_position(way.rng, context))


def _geohash_of_position(way: Way, context: Context) -> str:
    return _geohash(*_position(way.rng, context))


def _grid_reference(way: Way, context: Context) -> str:
    """An Ordnance Survey grid reference: a 100 km square on land and 3, 4 or 5 digits each of easting and northing."""
    digits = int(way.pick(("3", "4", "5"), (1, 1, 2)))
    easting, northing = (fill_pattern(way.rng, "#" * digits) for _ in range(2))
    return {"spaced": " ", "unbroken": ""}[way.pick(("spaced", "unbroken"), (2, 1))].join((way.rng.choice(GRID_SQUARES), easting, northing))


def _cell_id(way: Way, context: Context) -> str:
    country_code, networks = MOBILE_NETWORKS[context.country]
    return f"{country_code}-{way.rng.choice(networks)}-{way.rng.randint(1, 65534)}-{way.rng.randint(1, 268435455)}"


# format -> (the code of a position in the country, the names of the code that every language uses: its field labels and its cue words, its
# names in English words: _tags)
SHORT_CODES = _known("geo_short_code", {
    "plus code": (_plus_code_of_position, ("Plus Code", "plus code"), ("Open Location Code",)),
    "geohash, 9 characters": (_geohash_of_position, ("geohash", "Geohash"), ()),
    "UK grid reference": (_grid_reference, (), ("grid reference", "Grid ref", "OS grid reference")),
    "cell id MCC-MNC-LAC-CID": (_cell_id, ("CGI", "Cell-ID"), ("Cell ID", "cell id")),
})


@maker("geo_short_code", serves=_home)
def geo_short_code(rng: random.Random, context: Context) -> Made:
    """A short code of a position in the country, with the name of the code as its cue."""
    way = Way(rng, context, "geo_short_code")
    description = _pick(way, "geo_short_code", context, SHORT_CODES)
    code_of, tags, in_english = SHORT_CODES[description]
    names, english = _tags(context, tags, in_english)
    return _free(way, context, "geo_short_code", code_of(way, context), description, names, cue=rng.choice(names), english=english)


# ---------------------------------------------------------------------------------------------- dates

MONTHS = {
    "en": "January February March April May June July August September October November December".split(),
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(),
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split(),
    "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(),
}
SHORT_MONTHS = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "fr": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split(),
    "es": "ene feb mar abr may jun jul ago sep oct nov dic".split(),
    "de": "Jan. Feb. März Apr. Mai Juni Juli Aug. Sept. Okt. Nov. Dez.".split(),
    "it": "gen feb mar apr mag giu lug ago set ott nov dic".split(),
    "pt": "jan fev mar abr mai jun jul ago set out nov dez".split(),
}
MONTH_FIRST = frozenset({"US", "CA"})  # "March 14, 1987"
DAY_AND_MONTH = {"en": "{day} {month}", "fr": "{day} {month}", "es": "{day} de {month}", "de": "{day}. {month}", "it": "{day} {month}", "pt": "{day} de {month}"}
FIRST_DAY = {"fr": "1er", "it": "1º"}  # the first day of a month, where the language writes an ordinal
YEAR_JOIN = {"es": " de ", "pt": " de "}
DOTTED_DATE = "DD.MM.YYYY"
NUMERIC, WRITTEN = "in digits", "month in words"
# Country -> the UTC offsets of its time zones in standard time, in minutes. A document has one zone (_utc_offset): the sheet reading of
# round 4 saw "-04:00" and "-08:00" in the rows of one driver log, and on a plan 41 of 133 blocks with 3 or more time stamps showed two
# or more offsets. Mexico has had no summer time since 2022, Argentina, Colombia and Brazil have none.
STANDARD_OFFSETS = {
    "US": (-300, -360, -420, -480), "GB": (0,), "IE": (0,), "AU": (600, 570, 480), "CA": (-300, -420, -480), "QC": (-300,),
    "FR": (60,), "BE": (60,), "CH_FR": (60,), "CH_DE": (60,), "ES": (60,), "DE": (60,), "AT": (60,), "IT": (60,), "PT": (0,), "MX": (-360,),
    "AR": (-180,), "CO": (-300,), "BR": (-180,),
}
# Country -> its summer time, one hour ahead: (month, which Sunday of it) of the first day and of the day it ends; -1 is the last Sunday.
# Australia: the south-east and South Australia, not Western Australia (NO_SUMMER_TIME). The change is taken at the start of its day.
_EUROPE, _NORTH_AMERICA = ((3, -1), (10, -1)), ((3, 2), (11, 1))
SUMMER_TIME = {**dict.fromkeys(("GB", "IE", "FR", "BE", "CH_FR", "CH_DE", "ES", "DE", "AT", "IT", "PT"), _EUROPE),
               **dict.fromkeys(("US", "CA", "QC"), _NORTH_AMERICA), "AU": ((10, 1), (4, 1))}
NO_SUMMER_TIME = frozenset({("AU", 480)})


def _sunday(year: int, month: int, which: int) -> datetime.date:
    """The first, second ... Sunday of a month; -1 is the last one."""
    first = datetime.date(year, month, 1)
    first_sunday = first + datetime.timedelta(days=(6 - first.weekday()) % 7)
    if which > 0:
        return first_sunday + datetime.timedelta(weeks=which - 1)
    return first_sunday + datetime.timedelta(weeks=4 if (first_sunday + datetime.timedelta(weeks=4)).month == month else 3)


def _utc_offset(rng: random.Random, context: Context, day: datetime.date) -> str:
    """The UTC offset of a moment of this day, as "+02:00": the zone of the document, in summer time on the days that have it. The zone
    is one for every time stamp of a sheet (its seed holds what a sheet has once); outside a sheet each value draws its zone."""
    own = random.Random(f"time zone {context.country} {context.today.isoformat()} {context.document_type}") if context.document_type else rng
    minutes = own.choice(STANDARD_OFFSETS[context.country])
    if context.country in SUMMER_TIME and (context.country, minutes) not in NO_SUMMER_TIME:
        (first_month, first_sunday), (last_month, last_sunday) = SUMMER_TIME[context.country]
        start, end = _sunday(day.year, first_month, first_sunday), _sunday(day.year, last_month, last_sunday)
        minutes += 60 if (start <= day < end if start < end else not end <= day < start) else 0
    return f"{'-' if minutes < 0 else '+'}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


def _between(rng: random.Random, start: datetime.date, end: datetime.date) -> datetime.date:
    if start > end:
        raise Unfit(f"the person has no day from {start} to {end}")
    return start + datetime.timedelta(days=rng.randint(0, (end - start).days))


def _age_months(context: Context) -> int:
    """The completed months of the person at the date of the document."""
    birth, today = context.person.birth, context.today
    if birth > today:
        raise Unfit(f"the person is born on {birth}, after the document date {today}")
    return (today.year - birth.year) * 12 + today.month - birth.month - (today.day < birth.day)


def _local_numeric(way: Way, context: Context, day: datetime.date, short_year: bool = False) -> str:
    """A date in digits in the date style of the sheet (Context.date_style). Outside a sheet the style is a way of writing: one of the
    styles of the country in the order of the country (month first in the US); the ISO pattern is a format of its own there."""
    styles = {context.date_style: 1} if context.date_style else {style: weight for style, weight in common.DATE_STYLE_WEIGHTS[context.country].items()
                                                                 if style != common.ISO_DATE_STYLE}
    return common.in_date_style(day, way.pick(tuple(styles), tuple(styles.values())), short_year)


def _in_date_style(context: Context, descriptions: Collection[str], in_digits: Collection[str]) -> list[str]:
    """The formats of a date that agree with the date style of the sheet: with the ISO style none of `in_digits` (the formats in digits in the
    order of the country), with another style not the format "ISO". Outside a sheet every format."""
    if not context.date_style:
        return list(descriptions)
    left_out = in_digits if context.date_style == common.ISO_DATE_STYLE else ("ISO",)
    return [description for description in descriptions if description not in left_out]


def _day_and_month(context: Context, day: datetime.date) -> str:
    """Day and month in words: "March 14" in the US and Canada, "14 March", "1er mars", "14. März", "14 de marzo"."""
    month = MONTHS[context.lang][day.month - 1]
    if context.lang == "en" and context.country in MONTH_FIRST:
        return f"{month} {day.day}"
    return DAY_AND_MONTH[context.lang].format(day=FIRST_DAY.get(context.lang, "1") if day.day == 1 else day.day, month=month)


def _written(context: Context, day: datetime.date) -> str:
    """A date with the month in words, in the language of the document."""
    if context.lang == "en" and context.country in MONTH_FIRST:
        return f"{_day_and_month(context, day)}, {day.year}"
    return f"{_day_and_month(context, day)}{YEAR_JOIN.get(context.lang, ' ')}{day.year}"


def _short(context: Context, day: datetime.date) -> str:
    """Day and abbreviated month, without the year: "24 Nov", "Nov 24", "24. Nov.", "24 nov."."""
    month = SHORT_MONTHS[context.lang][day.month - 1]
    if context.lang == "en" and context.country in MONTH_FIRST:
        return f"{month} {day.day}"
    return f"{day.day}. {month}" if context.lang == "de" else f"{day.day} {month}"


def _numeric_or_written(way: Way, context: Context, day: datetime.date) -> str:
    return _local_numeric(way, context, day) if way.pick((NUMERIC, WRITTEN), (0.7, 0.3)) == NUMERIC else _written(context, day)


def _mrz_date(day: datetime.date) -> str:
    return f"{day:%y%m%d}"


def _six_digits(way: Way, context: Context, day: datetime.date) -> str:
    return _mrz_date(day)


def _eight_digits(way: Way, context: Context, day: datetime.date) -> str:
    return f"{day:%Y%m%d}"


def _english_month(day: datetime.date) -> str:
    return SHORT_MONTHS["en"][day.month - 1].upper()


def _segment_day(way: Way, context: Context, day: datetime.date) -> str:
    return f"{day.day:02d}{_english_month(day)}"


# ---------------------------------------------------------------------------------------------- the dates of a message file

# A message file writes a date in the form of its syntax, never in a date style of a reader (lead item C2 of build round 5). Measured
# before, on 300 draws per type: every date of an EDIFACT order and every departure of a passenger list message was an ISO date under its
# DTM tag, the birth date of a passenger stood as 14MAR87, 82 issue and expiry dates had the month in words, and every flight day of a
# reservation dump was an ISO date.
# Document type -> entity type -> the formats of its date in that file. An empty entry: the file holds no date of the type. A document
# type that is not here writes its dates as every other document.
# - EDIFACT order: DTM+137:CCYYMMDD:102' (the format code 102 says CCYYMMDD). Read on 2026-11-27 in the EANCOM guide of GS1 (example
#   DTM+137:20021008:102'), https://www.gs1.org/sites/gs1/files/docs/eancom/ean02s4/part2/insdes/055.htm
# - Passenger list message (PAXLST): six digits YYMMDD and no format code: DTM+329:640217' (birth), DTM+36:150723' (expiry of the travel
#   document), DTM+182:121006' (its issue). The departure, DTM+189:1303221615:201', holds the clock time: it is a time stamp, so the message
#   takes no date_event. Read on 2026-11-27 in the PAXLST implementation guide of WCO, IATA and ICAO (2016),
#   https://www.iata.org/contentassets/18a5fdb2dc144d619a8c10dc1472ae80/appendix-iia-paxlst-message-implementation-guide-2016.pdf
# - Reservation dump: the line of a flight segment writes the day and the English short month in capitals, without the year (24NOV). From
#   memory, no source opened (decision D43). Measured in data/synth/train_wide_r2r3_v2s2: of the 46 dated segment lines that the writer
#   wrote without a sheet value, 39 have this form and 7 an ISO date.
EDIFACT_DAY, SEGMENT_DAY = "EDIFACT order message", "flight line of a reservation"
PAXLST_ISSUE, PAXLST_EXPIRY, PAXLST_BIRTH = "issue in a passenger list message", "expiry in a passenger list message", "MRZ field"
MESSAGE_DATES: dict[str, dict[str, tuple[str, ...]]] = {
    "company_edi_order_message": {"date_event": (EDIFACT_DAY,)},
    "travel_paxlst_message": {"date_of_birth_compact": (PAXLST_BIRTH,), "date_of_issue_or_expiry": (PAXLST_ISSUE, PAXLST_EXPIRY), "date_event": ()},
    "travel_pnr_dump": {"date_event": (SEGMENT_DAY,)},
}
MESSAGE_ONLY = frozenset({EDIFACT_DAY, SEGMENT_DAY, PAXLST_ISSUE, PAXLST_EXPIRY})  # the formats that stand in their message file only
MESSAGE_BIRTH_TAGS = {"travel_paxlst_message": ("DTM+329",)}  # the tag of the birth date in the file (FILE_BIRTH_DATES has it by syntax)
MESSAGE_TAILS = {EDIFACT_DAY: ":102"}  # what the syntax writes behind the date: the sheet shows it, so that the writer copies it
if not set(MESSAGE_DATES) <= set(taxonomy.DOCUMENT):
    raise ValueError(f"MESSAGE_DATES names document types that do not exist: {sorted(set(MESSAGE_DATES) - set(taxonomy.DOCUMENT))}")
for _formats in MESSAGE_DATES.values():
    for _entity_id, _descriptions in _formats.items():
        _known(_entity_id, dict.fromkeys(_descriptions))


def _date_formats(entity_id: str, context: Context, formats: Collection[str]) -> list[str]:
    """The formats of a date type that the document of the context writes: in a message file the forms of its syntax (MESSAGE_DATES), in
    every other document, and outside a sheet, the formats that are no form of a message file. Unfit when the file holds no date of the
    type."""
    of_the_file = MESSAGE_DATES.get(context.document_type, {}).get(entity_id)
    if of_the_file is None:
        return [description for description in formats if description not in MESSAGE_ONLY]
    if not of_the_file:
        raise Unfit(f"{entity_id}: a file of the type {context.document_type} holds no date of this type")
    return list(of_the_file)


# ---------------------------------------------------------------------------------------------- DATE_OF_BIRTH

# lang -> the cue words of a birth date in a sentence
BIRTH_CUES = {
    "en": ("born", "born on", "date of birth", "DOB"), "fr": ("né{e} le", "né{e}", "date de naissance"),
    "es": ("nacid{oa} el", "nació el", "fecha de nacimiento"), "de": ("geboren am", "geb.", "geb. am", "Geburtsdatum"),
    "it": ("nat{oa} il", "nat{oa}", "data di nascita"), "pt": ("nascid{oa} em", "nasceu em", "data de nascimento"),
}


def _dotted_date(way: Way, context: Context, day: datetime.date) -> str:
    """A date with dots: in the date style of the sheet, which has dots when the sheet shows this format (_birth_forms)."""
    return common.in_date_style(day, way.pick((context.date_style or DOTTED_DATE,)))


def _iso_date(way: Way, context: Context, day: datetime.date) -> str:
    return day.isoformat()


def _short_year_date(way: Way, context: Context, day: datetime.date) -> str:
    return _local_numeric(way, context, day, short_year=True)


def _written_date(way: Way, context: Context, day: datetime.date) -> str:
    return _written(context, day)


DOTTED, DAY_FIRST, MONTH_FIRST_DATE, SHORT_YEAR = "dotted (de, CH, IT)", "day first", "US month first", "two-digit year"
NUMERIC_BIRTH_DATES = _known("date_of_birth_numeric", {
    DAY_FIRST: _local_numeric, MONTH_FIRST_DATE: _local_numeric, DOTTED: _dotted_date, "ISO": _iso_date, SHORT_YEAR: _short_year_date,
})
WRITTEN_BIRTH_DATES = _known("date_of_birth_written", dict.fromkeys(LANGUAGES, _written_date))


# A field label that states the pattern of its date: "Date of Birth (DD/MM/YYYY)", "Geburtsdatum (TT.MM.JJJJ)", "Data di nascita (gg/mm/aaaa)".
PATTERN_HINT = re.compile(r"\s*\(([A-Za-z]{1,4})([./-])([A-Za-z]{1,4})\2([A-Za-z]{2,4})\)")
FULL_YEAR_FORMATS = frozenset({DAY_FIRST, MONTH_FIRST_DATE, DOTTED, "ISO"})  # the formats of a birth date in digits that write the year with four digits


def _hinted_style(label: str) -> str:
    """The date style (makers.DATE_STYLES) that the pattern hint of a field label states: a part of four letters is the year, a part of the
    letter M the month, another part the day (TT, JJ, gg, DD). "" for a label without a hint."""
    hint = PATTERN_HINT.search(label)
    if hint is None:
        return ""
    return hint[2].join("YYYY" if len(part) == 4 else ("M" if part[0] in "mM" else "D") * len(part) for part in (hint[1], hint[3], hint[4]))


def _hint_checked(labels: Sequence[str], style: str) -> tuple[str, ...]:
    """The field labels of a date that is written in this date style ("" for a date in another form: two digits of the year, the month in
    words): a label with a pattern hint keeps it only when the hint states that style, else it stands without the hint. In the plan of
    round 3, 56 of 126 dates under such a label had another pattern ("Date of Birth (DD/MM/YYYY): 1958-06-10")."""
    return tuple(dict.fromkeys(label if _hinted_style(label) in ("", style) else PATTERN_HINT.sub("", label) for label in labels))


def _birth_date(rng: random.Random, context: Context, entity_id: str, forms: dict, usable: Collection[str]) -> Made:
    """The birth date of the person in one of the forms, with its field label or a birth cue of the language. A label states a date pattern
    only over a date that the sheet writes in that pattern (_hint_checked)."""
    way = Way(rng, context, entity_id)
    description = _pick(way, entity_id, context, usable)
    cue = rng.choice(BIRTH_CUES[context.lang]).format(**_agreement(context))
    labels = _hint_checked(field_labels(entity_id, context.lang, context.country), context.date_style if description in FULL_YEAR_FORMATS else "")
    return _free(way, context, entity_id, forms[description](way, context, context.person.birth), description, labels, cue=cue)


def _birth_forms(context: Context) -> list[str]:
    """The formats of a birth date in digits that the document shows. A document of the US writes the month first, so it has no day-first
    form. On a sheet the format follows the date style: the ISO format for the ISO style; else the one format with a full year that names the
    style (dots where the taxonomy offers the dotted format to the country), or the format with a two-digit year."""
    style = context.date_style
    if not style:
        return [description for description in NUMERIC_BIRTH_DATES if description != DAY_FIRST or context.country != "US"]
    if style == common.ISO_DATE_STYLE:
        return ["ISO"]
    dotted = "." in style and DOTTED in common.descriptions("date_of_birth_numeric", context.country, context.lang)
    return [MONTH_FIRST_DATE if style.startswith("M") else DOTTED if dotted else DAY_FIRST, SHORT_YEAR]


@maker("date_of_birth_numeric", serves=_home)
def date_of_birth_numeric(rng: random.Random, context: Context) -> Made:
    """The birth date of the person in digits, in the date style of the sheet."""
    return _birth_date(rng, context, "date_of_birth_numeric", NUMERIC_BIRTH_DATES, _birth_forms(context))


@maker("date_of_birth_written", serves=_home)
def date_of_birth_written(rng: random.Random, context: Context) -> Made:
    return _birth_date(rng, context, "date_of_birth_written", WRITTEN_BIRTH_DATES, WRITTEN_BIRTH_DATES)


# format -> (the form of the date, the names of its field in the data format: its field labels and its cues, its names in English words: _tags)
COMPACT_BIRTH_DATES = _known("date_of_birth_compact", {
    "HL7 and FHIR": (lambda day: f"{day:%Y%m%d}", ("PID-7", "BDAY", "DOB"), ("birthDate",)),
    "airline and GEDCOM": (lambda day: f"{day.day:02d}{_english_month(day)}{day.year % 100:02d}", ("DOCS", "DOB"), ()),
    "MRZ field": (_mrz_date, ("DOB",), ("MRZ date of birth",)),
    "GEDCOM": (lambda day: f"{day.day} {_english_month(day)} {day.year}", ("BIRT", "2 DATE", "BIRT DATE"), ()),
})


# The syntax of a file (taxonomy.FILE_SYNTAX) -> (the format of a compact birth date in such a file, its tags there). A vCard writes BDAY with
# the eight digits of the HL7 form (reject of pilot 3: a vCard with "BIRT 10 JUL 1958", the form of a GEDCOM file).
FILE_BIRTH_DATES = {
    "HL7 v2": ("HL7 and FHIR", ("PID-7",)), "address split in JSON fields": ("HL7 and FHIR", ("birthDate",)), "vCard": ("HL7 and FHIR", ("BDAY",)),
    "airline reservation": ("airline and GEDCOM", ("DOCS",)), "MRZ": ("MRZ field", ("DOB",)), "GEDCOM": ("GEDCOM", ("BIRT", "2 DATE", "BIRT DATE")),
}
_known("date_of_birth_compact", dict(FILE_BIRTH_DATES.values()))


@maker("date_of_birth_compact", serves=_home)
def date_of_birth_compact(rng: random.Random, context: Context) -> Made:
    """The birth date of the person in the form of a data format. In a file of one syntax (taxonomy.FILE_SYNTAX) it has the form and the tag
    of that syntax (FILE_BIRTH_DATES): a vCard holds no date in the form of a GEDCOM file. A message file with its own form of a date
    (MESSAGE_DATES) goes first: a passenger list message writes six digits after DTM+329."""
    way = Way(rng, context, "date_of_birth_compact")
    in_message = MESSAGE_DATES.get(context.document_type, {}).get("date_of_birth_compact", ())
    of_the_file = ({description: MESSAGE_BIRTH_TAGS[context.document_type] for description in in_message}
                   or dict(FILE_BIRTH_DATES[syntax] for syntax in taxonomy.FILE_SYNTAX.get(context.document_type, ()) if syntax in FILE_BIRTH_DATES))
    description = _pick(way, "date_of_birth_compact", context, of_the_file or COMPACT_BIRTH_DATES)
    form_of, tags, in_english = COMPACT_BIRTH_DATES[description]
    names, english = _tags(context, *((of_the_file[description],) if of_the_file else (tags, in_english)))
    return _free(way, context, "date_of_birth_compact", form_of(context.person.birth), description, names, cue=rng.choice(names), english=english)


BIRTH_YEAR_CARRIERS: Carriers = {
    "en": (("Year of birth", "Birth year", "YOB"), ("<born in> [{v}]", "who was <born in> [{v}]")),
    "fr": (("Année de naissance", "Né{e} en"), ("<né{e} en> [{v}]", "qui est <né{e} en> [{v}]")),
    "es": (("Año de nacimiento", "Nacid{oa} en"), ("<nacid{oa} en> [{v}]", "que <nació en> [{v}]")),
    "de": (("Geburtsjahr", "Geboren"), ("<geboren> [{v}]", "im Jahr [{v}] <geboren>")),
    "it": (("Anno di nascita", "Nat{oa} nel"), ("<nat{oa} nel> [{v}]", "che è <nat{oa} nel> [{v}]")),
    "pt": (("Ano de nascimento", "Nascid{oa} em"), ("<nascid{oa} em> [{v}]", "que <nasceu em> [{v}]")),
}
VINTAGE_CARRIERS: Carriers = {  # the word for a birth cohort, where a CV uses one
    "de": (("Jahrgang", "Jg."), ("<Jahrgang> [{v}]", "<Jg.> [{v}]")),
    "it": (("Classe", "Anno (classe)"), ("<classe> [{v}]", "della <classe> [{v}]")),
}
BIRTHDAY_CARRIERS: Carriers = {
    "en": (("Birthday", "Birthday (day and month)"), ("<birthday> on [{v}]", "whose <birthday> is [{v}]")),
    "fr": (("Anniversaire", "Jour d'anniversaire"), ("<anniversaire> le [{v}]", "fête son <anniversaire> le [{v}]")),
    "es": (("Cumpleaños", "Día de cumpleaños"), ("<cumpleaños> el [{v}]", "<cumple años> el [{v}]")),
    "de": (("Geburtstag", "Geburtstag am"), ("<Geburtstag> am [{v}]", "hat am [{v}] <Geburtstag>")),
    "it": (("Compleanno", "Giorno del compleanno"), ("<compleanno> il [{v}]", "<compie gli anni> il [{v}]")),
    "pt": (("Aniversário", "Dia de aniversário"), ("<aniversário> no dia [{v}]", "comemora o <aniversário> no dia [{v}]")),
}
# A year and a birthday have field labels of their own.
PARTIAL_BIRTH_DATES = _known("birth_year_or_partial_date", {
    "year only": BIRTH_YEAR_CARRIERS, "CV line": VINTAGE_CARRIERS, "day and month": BIRTHDAY_CARRIERS,
})


@maker("birth_year_or_partial_date", serves=_home)
def birth_year_or_partial_date(rng: random.Random, context: Context) -> Made:
    """The birth year of the person, or the day and month of the birthday, inside a birth cue."""
    way = Way(rng, context, "birth_year_or_partial_date")
    usable = [description for description, carriers in PARTIAL_BIRTH_DATES.items() if context.lang in carriers]
    description = _pick(way, "birth_year_or_partial_date", context, usable)
    birth = context.person.birth
    value = _day_and_month(context, birth) if description == "day and month" else str(birth.year)
    return _carried(way, context, "birth_year_or_partial_date", PARTIAL_BIRTH_DATES[description], description, value)


# ---------------------------------------------------------------------------------------------- DATE

CARE_DAYS_BACK, APPOINTMENT_DAYS = 14, 45  # an admission or a visit of the last two weeks; an appointment within six weeks
DEATH_DAYS_BACK = 5 * 365  # a document names a death of the last years
# Document types that are written in the days after the death: the order of the funeral, the death notice, the death certificate, the autopsy
# report (sheet reading of round 3: 4 of 4 funeral order forms were dated 5 to 21 months after the death).
SOON_AFTER_DEATH, SOON_AFTER_DEATH_DAYS = re.compile(r"funeral_order|obituary|death_certificate|autopsy"), 10
TIMESTAMP_DAYS_BACK = 30
OBITUARY_SHARE = 0.2
# entity type -> (line, column) of the expiry date YYMMDD in the machine-readable zone (ICAO 9303)
MRZ_EXPIRY = {"mrz_passport_td3": (1, 21), "mrz_td2_or_visa": (1, 21), "mrz_id_card_td1": (1, 8)}


def _near(rng: random.Random, context: Context, days_back: int, days_ahead: int = 0) -> datetime.date:
    return context.today + datetime.timedelta(days=rng.randint(-days_back, days_ahead))


def _short_event(way: Way, context: Context, day: datetime.date) -> str:
    return _short(context, day)


def _death_day(context: Context) -> datetime.date:
    """The day on which the person died, the same in every maker (common.owned): in the last years before the document, in the last days
    before a document that follows a death (SOON_AFTER_DEATH), and not before the birth."""
    lifetime = (context.today - context.person.birth).days
    if lifetime < 0:
        raise Unfit(f"the person is born on {context.person.birth}, after the document date {context.today}")
    soon = bool(SOON_AFTER_DEATH.search(context.document_type))
    days = round(owned(context.person, "date_of_death").triangular(soon, SOON_AFTER_DEATH_DAYS if soon else DEATH_DAYS_BACK, soon))
    return context.today - datetime.timedelta(days=min(lifetime, days))


def _last_day(context: Context) -> datetime.date:
    """The last day on which the person can have an event: the date of death when the sheet has one, else the document date."""
    return _death_day(context) if "date_of_death" in context.values else context.today


EVENT_DATES = _known("date_event", {"numeric": _local_numeric, "written": _written_date, "ISO": _iso_date, "short": _short_event,
                                    EDIFACT_DAY: _eight_digits, SEGMENT_DAY: _segment_day})


@dataclass(frozen=True)
class Event:
    """A kind of dated event: the document types that date it, when it happens against the date of the document, and how a form names its date."""

    documents: re.Pattern  # the ids of the document types (taxonomy.DOCUMENT) that hold such a date
    earliest: int  # days from the date of the document: below 0 before it, above 0 after it
    latest: int
    labels: dict[str, tuple[str, ...]]  # lang -> the field labels of the date: each names what happened
    of_an_adult: bool = False  # the person does it as an adult (opens a credit account): the day is not before the 18th birthday


def _event_labels(en: tuple[str, ...], fr: tuple[str, ...], es: tuple[str, ...], de: tuple[str, ...], it: tuple[str, ...], pt: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    return dict(zip(LANGUAGES, (en, fr, es, de, it, pt), strict=True))


def _documents(*ids: str) -> re.Pattern:
    return re.compile("|".join(ids))


# "Fait le" is the formula of a signed declaration (SIGNING_LABELS), not the date label of a bill; "Schreibdatum" is no label of a German form.
DOCUMENT_DATE_LABELS = _event_labels(
    ("Date", "Dated", "Document date", "Date of document"), ("Date", "Date du document", "Date du jour"),
    ("Fecha", "Fecha del documento", "Con fecha"), ("Datum", "Dokumentdatum"),
    ("Data", "Data del documento", "Data documento", "In data"), ("Data", "Data do documento", "Data de emissão do documento"))
SIGNING_LABELS = _event_labels(
    ("Signed on", "Date of signature", "Date signed"), ("Signé le", "Date de signature", "Fait le"), ("Firmado el", "Fecha de firma"),
    ("Unterzeichnet am", "Datum der Unterschrift"), ("Firmato il", "Data della firma"), ("Assinado em", "Data da assinatura"))
APPLICATION_LABELS = _event_labels(
    ("Date of application", "Application date"), ("Date de la demande", "Demande déposée le"), ("Fecha de solicitud", "Fecha de la solicitud"),
    ("Antragsdatum", "Datum des Antrags"), ("Data della domanda", "Data di presentazione della domanda"), ("Data do pedido", "Data do requerimento"))
# the day an account or a credit was opened: the lines of a credit report are accounts of many years (sheet reading of round 4: a car
# loan, two mortgages and a credit card all "applied for" in the 8 weeks before the report)
ACCOUNT_OPENED_LABELS = _event_labels(
    ("Date opened", "Opened on"), ("Date d'ouverture", "Ouvert le"), ("Fecha de apertura", "Apertura"),
    ("Eröffnungsdatum", "Eröffnet am"), ("Data di apertura", "Aperto il"), ("Data de abertura", "Abertura"))
REQUEST_LABELS = _event_labels(
    ("Date of request", "Request date"), ("Date de la demande", "Demande reçue le"), ("Fecha de la solicitud", "Fecha de la petición"),
    ("Datum der Anfrage", "Anfrage vom"), ("Data della richiesta", "Richiesta del"), ("Data do pedido", "Data da solicitação"))
APPOINTMENT_LABELS = _event_labels(
    ("Appointment date", "Date of appointment"), ("Date du rendez-vous", "Rendez-vous le"), ("Fecha de la cita", "Cita el"),
    ("Termin am", "Datum des Termins"), ("Data dell'appuntamento", "Appuntamento del"), ("Data do agendamento", "Data marcada"))
DELIVERY_LABELS = _event_labels(
    ("Delivery date", "Date of delivery"), ("Date de livraison", "Livraison le"), ("Fecha de entrega", "Entrega el"),
    ("Lieferdatum", "Liefertermin"), ("Data di consegna", "Consegna il"), ("Data de entrega", "Data da entrega"))
ORDER_LABELS = _event_labels(
    ("Order date", "Date of order"), ("Date de commande", "Commande du"), ("Fecha del pedido", "Fecha de pedido"),
    ("Bestelldatum", "Bestellung vom"), ("Data dell'ordine", "Ordine del"), ("Data da compra", "Data de compra"))
PAYMENT_LABELS = _event_labels(
    ("Payment date", "Date of payment", "Paid on"), ("Date de paiement", "Payé le"), ("Fecha de pago", "Pagado el"),
    ("Zahlungsdatum", "Bezahlt am"), ("Data di pagamento", "Pagato il"), ("Data de pagamento", "Data do pagamento"))
DUE_LABELS = _event_labels(
    ("Due date", "Payment due"), ("Date d'échéance", "Échéance"), ("Fecha límite de pago", "Pagar antes del"),
    ("Fällig am", "Fälligkeitsdatum", "Zahlbar bis"), ("Scadenza del pagamento", "Da pagare entro il"), ("Data de vencimento", "Data limite de pagamento"))
START_LABELS = _event_labels(
    ("Start date", "Effective date", "Effective from"), ("Date de début", "Date d'effet", "À compter du"),
    ("Fecha de inicio", "Fecha de efecto", "A partir del"), ("Beginn am", "Gültig ab"), ("Data di inizio", "Decorrenza", "A decorrere dal"),
    ("Data de início", "Em vigor a partir de"))
SHIFT_LABELS = _event_labels(
    ("Shift date", "Date of shift"), ("Date du poste", "Jour de service"), ("Fecha del turno", "Día del turno"),
    ("Schichtdatum", "Dienst am"), ("Data del turno", "Giorno di servizio"), ("Data do turno", "Dia do turno"))
HEARING_LABELS = _event_labels(
    ("Hearing date", "Date of hearing"), ("Date d'audience", "Audience du"), ("Fecha de la audiencia", "Fecha de audiencia"),
    ("Verhandlungstermin", "Termin zur mündlichen Verhandlung"), ("Data dell'udienza", "Udienza del"), ("Data da audiência", "Audiência em"))
TRAVEL_LABELS = _event_labels(
    ("Travel date", "Date of travel", "Departure date"), ("Date du voyage", "Date de départ"), ("Fecha del viaje", "Fecha de salida"),
    ("Reisedatum", "Reisetag"), ("Data del viaggio", "Data di partenza"), ("Data da viagem", "Data de partida"))
ARRIVAL_LABELS = _event_labels(
    ("Arrival date", "Date of arrival", "Check-in date"), ("Date d'arrivée", "Arrivée le"), ("Fecha de llegada", "Fecha de entrada"),
    ("Anreisedatum", "Anreise am"), ("Data di arrivo", "Arrivo il"), ("Data de chegada", "Data de entrada"))
PICKUP_LABELS = _event_labels(
    ("Pick-up date", "Date of pick-up", "Rental start"), ("Date de prise en charge", "Départ le"), ("Fecha de recogida", "Recogida el"),
    ("Abholdatum", "Mietbeginn"), ("Data di ritiro", "Ritiro il"), ("Data de levantamento", "Data de retirada"))
MEETING_LABELS = _event_labels(
    ("Meeting date", "Date of meeting"), ("Date de la réunion", "Réunion du"), ("Fecha de la reunión", "Reunión del"),
    ("Datum der Sitzung", "Sitzungstermin"), ("Data della riunione", "Riunione del"), ("Data da reunião", "Reunião de"))
VISIT_LABELS = _event_labels(
    ("Date of visit", "Visit date"), ("Date de la visite", "Visite du"), ("Fecha de la visita", "Visita del"),
    ("Besuchsdatum", "Datum des Besuchs"), ("Data della visita", "Visita del"), ("Data da visita", "Data de visita"))
INCIDENT_LABELS = _event_labels(
    ("Date of incident", "Incident date"), ("Date de l'incident", "Date des faits"), ("Fecha del incidente", "Fecha de los hechos"),
    ("Datum des Vorfalls", "Vorfallsdatum"), ("Data dei fatti", "Data dell'accaduto"), ("Data da ocorrência", "Data do incidente"))
CREATED_LABELS = _event_labels(
    ("Created", "Created on", "Date created"), ("Créé le", "Date de création"), ("Creado el", "Fecha de creación"),
    ("Erstellt am", "Erstellungsdatum"), ("Creato il", "Data di creazione"), ("Criado em", "Data de criação"))
UPDATED_LABELS = _event_labels(
    ("Last updated", "Updated on"), ("Mis à jour le", "Dernière mise à jour"), ("Actualizado el", "Última actualización"),
    ("Aktualisiert am", "Letzte Aktualisierung"), ("Aggiornato il", "Ultimo aggiornamento"), ("Atualizado em", "Última atualização"))
REGISTERED_LABELS = _event_labels(
    ("Registration date", "Date of registration", "Registered on"), ("Date d'inscription", "Inscription le"), ("Fecha de registro", "Fecha de inscripción"),
    ("Anmeldedatum", "Registriert am"), ("Data di registrazione", "Data di iscrizione"), ("Data de inscrição", "Data de adesão"))
PUBLISHED_LABELS = _event_labels(
    ("Published", "Published on", "Publication date"), ("Publié le", "Date de publication"), ("Publicado el", "Fecha de publicación"),
    ("Veröffentlicht am", "Veröffentlichungsdatum"), ("Pubblicato il", "Data di pubblicazione"), ("Publicado em", "Data de publicação"))
TRANSACTION_LABELS = _event_labels(
    ("Transaction date", "Date of transaction"), ("Date de l'opération", "Date de transaction"), ("Fecha de la operación", "Fecha de la transacción"),
    ("Buchungsdatum", "Buchungstag", "Transaktionsdatum"), ("Data dell'operazione", "Data operazione"), ("Data da operação", "Data da transação"))
SAMPLE_LABELS = _event_labels(
    ("Collection date", "Date collected", "Sample date"), ("Date de prélèvement", "Prélevé le"), ("Fecha de la toma de muestra", "Fecha de extracción"),
    ("Entnahmedatum", "Probenentnahme am"), ("Data del prelievo", "Data prelievo"), ("Data da amostra", "Data da amostragem"))
EXAMINATION_LABELS = _event_labels(
    ("Date of examination", "Examination date"), ("Date de l'examen", "Examen du"), ("Fecha del examen", "Examen del"),
    ("Untersuchungsdatum", "Untersuchung am"), ("Data dell'esame", "Esame del"), ("Data do exame", "Data de realização do exame"))
# Events with a long past (decision D40 E1): a date with a year long ago that is no birth date. No label names a birth.
DEED_LABELS = _event_labels(
    ("Date of the deed", "Deed dated"), ("Date de l'acte", "Acte du"), ("Fecha de la escritura", "Escritura de fecha"),
    ("Datum der Urkunde", "Urkunde vom"), ("Data dell'atto", "Atto del"), ("Data da escritura", "Escritura de"))
PURCHASE_LABELS = _event_labels(
    ("Date of purchase", "Purchased on"), ("Date d'achat", "Date d'acquisition"), ("Fecha de compra", "Fecha de adquisición"),
    ("Kaufdatum", "Erworben am"), ("Data di acquisto", "Acquistato il"), ("Data de aquisição", "Adquirido em"))
MARRIAGE_LABELS = _event_labels(
    ("Date of marriage", "Married on"), ("Date du mariage", "Mariage célébré le"), ("Fecha de matrimonio", "Fecha del matrimonio"),
    ("Datum der Eheschließung", "Eheschließung am"), ("Data del matrimonio", "Matrimonio celebrato il"), ("Data do casamento", "Casamento celebrado em"))
DIVORCE_LABELS = _event_labels(
    ("Date of divorce", "Divorce granted on"), ("Date du divorce", "Divorce prononcé le"), ("Fecha del divorcio", "Fecha de divorcio"),
    ("Datum der Scheidung", "Scheidung am"), ("Data del divorzio", "Divorzio del"), ("Data do divórcio", "Divórcio decretado em"))
JUDGMENT_LABELS = _event_labels(
    ("Date of judgment", "Judgment of"), ("Date du jugement", "Jugement du"), ("Fecha de la sentencia", "Sentencia de fecha"),
    ("Datum des Urteils", "Urteil vom"), ("Data della sentenza", "Sentenza del"), ("Data da sentença", "Sentença de"))
DIPLOMA_LABELS = _event_labels(
    ("Date of award", "Awarded on", "Graduation date"), ("Date d'obtention", "Diplôme obtenu le"), ("Fecha de obtención", "Fecha de titulación"),
    ("Abschlussdatum", "Datum des Abschlusses"), ("Data di conseguimento", "Conseguito il"), ("Data de conclusão", "Concluído em"))
FIRST_REGISTRATION_LABELS = _event_labels(
    ("Date of first registration", "First registered"), ("Date de première immatriculation", "Première mise en circulation"),
    ("Fecha de primera matriculación", "Primera matriculación"), ("Erstzulassung", "Datum der Erstzulassung"),
    ("Data di prima immatricolazione", "Prima immatricolazione"), ("Data da primeira matrícula", "Primeira matrícula"))
CONTRACT_START_LABELS = _event_labels(
    ("Contract start date", "Tenancy start date"), ("Date de début du contrat", "Date d'entrée dans les lieux"),
    ("Fecha de inicio del contrato", "Inicio del arrendamiento"), ("Vertragsbeginn", "Beginn des Mietverhältnisses"),
    ("Data di inizio del contratto", "Inizio della locazione"), ("Data de início do contrato", "Início do arrendamento"))
# The date of the document itself and the date of its signing: the document date (Context.today). A file that a program writes holds no such
# field: its rows date events.
DOCUMENT_DATE = Event(re.compile(""), 0, 0, DOCUMENT_DATE_LABELS)
SIGNING = Event(_documents(
    "contract", "agreement", "_deed", "consent", "mandate", "power_of_attorney", "legal_will", "declaration", "directive", "witness_statement", "_application",
    "offer_letter", "handover_form", "claim_form", "switch_form", "porting_form", "enrolment_form", "accident_statement", "beneficiary_form",
    "union_form", "party_form", "sports_club_form", "work_reference", "salary_certificate", "sponsorship_letter"), 0, 0, SIGNING_LABELS)
OF_THE_DOCUMENT = (DOCUMENT_DATE, SIGNING)
# The events with a long past, each with the document types that name such a date: 1 to 50 years before the document (a car and a running
# contract: fewer), as an act of an adult. Measured before build round 5: 1 of 29 kinds of event reached back more than 2 years.
OLD_EVENTS = (
    Event(_documents("land_registry_extract", "inheritance_certificate", "tax_property_bill", "legal_pleading"), -50 * 365, -365, DEED_LABELS, of_an_adult=True),
    Event(_documents("tax_property_bill", "policy_schedule", "automotive_repair_order", "land_registry_extract", "insolvency_filing"),
          -50 * 365, -365, PURCHASE_LABELS, of_an_adult=True),
    Event(_documents("divorce_petition", "marriage_certificate", "inheritance_certificate", "naturalisation_application", "name_change_decree", "legal_will"),
          -50 * 365, -365, MARRIAGE_LABELS, of_an_adult=True),
    Event(_documents("name_change_decree", "naturalisation_application", "aid_application", "guardianship_order"), -50 * 365, -365, DIVORCE_LABELS, of_an_adult=True),
    Event(_documents("legal_judgment", "legal_pleading", "criminal_record_extract", "penal_order", "probation_report", "eviction_notice", "insolvency_filing",
                     "demand_letter"), -30 * 365, -365, JUDGMENT_LABELS, of_an_adult=True),
    Event(_documents("diploma_scan", "_cv", "resume", "university_application", "background_check", "naturalisation_application", "work_reference"),
          -50 * 365, -365, DIPLOMA_LABELS, of_an_adult=True),
    Event(_documents("vehicle_registration", "private_sale_contract", "repair_order", "automotive_inspection_report", "automotive_classified_ad",
                     "automotive_finance", "recall_letter"), -25 * 365, -365, FIRST_REGISTRATION_LABELS, of_an_adult=True),
    Event(_documents("eviction_notice", "real_estate_inventory", "maintenance_request", "disconnection_warning", "debt_collection", "demand_letter"),
          -30 * 365, -365, CONTRACT_START_LABELS, of_an_adult=True),
)
# The events that documents date, each with the document types that hold such a date. A document type of no kind has only its own date.
EVENTS = (
    *OF_THE_DOCUMENT,
    *OLD_EVENTS,
    # a form that is the application: its date is the date of the document; a letter that answers one names an earlier day
    Event(_documents("_application", "enrolment_form", "registration_form", "loyalty_signup", "sim_activation", "switch_form", "porting_form",
                     "sports_club_form", "union_form", "party_form", "contest_entry", "quote_request"), 0, 0, APPLICATION_LABELS),
    Event(_documents("decision", "assessment_notice", "offer_letter", "caseworker", "interview_notes", "ats_export", "adjuster_report",
                     "explanation_of_benefits", "prior_authorisation"), -60, -5, APPLICATION_LABELS),
    Event(_documents("credit_report"), -15 * 365, -90, ACCOUNT_OPENED_LABELS, of_an_adult=True),
    Event(_documents("refund_request", "data_subject_request", "leave_request", "maintenance_request", "subscriber_request", "change_request",
                     "self_exclusion_request", "support_ticket", "support_live_chat", "access_ticket", "work_order", "returns_form", "dsar_response",
                     "roadside_call", "helpline_log", "citizen_complaint"), -10, 0, REQUEST_LABELS),
    Event(_documents("appointment", "referral_letter", "dental_treatment_plan", "adviser_note", "recall_letter", "patient_portal_message"),
          1, 30, APPOINTMENT_LABELS),
    Event(_documents("delivery_order", "delivery_instruction", "shipping_label", "consignment_note", "courier_sms", "shipment_status", "order_confirmation",
                     "route_sheet", "purchase_order", "edi_order", "pick_list"), 1, 10, DELIVERY_LABELS),
    Event(_documents("proof_of_delivery", "returns_form", "retail_complaint_form", "product_review", "warranty_registration"), -21, -1, DELIVERY_LABELS),
    Event(_documents("order_confirmation", "store_receipt", "payments_invoice", "returns_form", "warranty_registration", "retail_complaint_form",
                     "purchase_order", "refund_request", "marketplace_chat", "edi_order", "customer_record", "retail_sql_dump"), -14, 0, ORDER_LABELS),
    Event(_documents("receipt", "payslip", "refund", "settlement_report", "donation_receipt", "expense_claim", "remittance", "garnishment",
                     "subscription_export", "payroll_register", "payment_file", "instant_notification"), -20, 0, PAYMENT_LABELS),
    Event(_documents("invoice", "_bill", "dunning", "fee_notice", "traffic_fine", "payment_slip", "disconnection_warning", "assessment_notice",
                     "demand_letter", "debt_collection"), 7, 30, DUE_LABELS),
    Event(_documents("contract", "agreement", "policy_schedule", "sim_activation", "switch_form", "porting_form", "onboarding", "offer_letter",
                     "sepa_mandate", "insurance_certificate", "move_notification", "transport_pass", "self_exclusion", "leave_request",
                     "joiner_leaver"), 1, 30, START_LABELS),
    Event(_documents("shift_roster"), 0, 14, SHIFT_LABELS),
    Event(_documents("summons", "docket", "pleading", "divorce_petition", "insolvency_filing", "eviction_notice", "penal_order", "aid_application"),
          7, 60, HEARING_LABELS),
    Event(_documents("eticket", "boarding_pass", "pnr_dump", "rail_ticket", "passenger_manifest", "paxlst", "visa_application", "trip_consent",
                     "travel_agent_chat", "travel_insurance_certificate"), 1, 45, TRAVEL_LABELS),
    Event(_documents("hotel_", "rooming_list", "host_guest", "arrival_card"), 1, 45, ARRIVAL_LABELS),
    # a rented car is picked up: 39 of about 70 dates of the car rental sheets of round 3 stood under a hotel label ("Check-in date", "Anreisedatum")
    Event(_documents("car_rental"), 1, 45, PICKUP_LABELS),
    Event(_documents("minutes", "meeting_auto_transcript", "interview_notes", "sales_call_notes"), -7, 0, MEETING_LABELS),
    Event(_documents("meeting_invite", "event_invitation", "calendar_ics", "note_to_parents", "attendee_list"), 2, 30, MEETING_LABELS),
    Event(_documents("visit_list", "sign_in_sheet", "visitor_log", "vet_record", "case_note", "inspection_report", "inspection_checklist",
                     "energy_certificate", "meter_reading", "therapy_note", "progress_note", "food_bank_voucher"), -10, 0, VISIT_LABELS),
    Event(_documents("police_incident_report", "lost_property", "stolen_phone", "missing_person", "security_incident_report", "breach_", "whistleblowing",
                     "safeguarding", "grievance", "accident", "fraud_note", "siem_alert", "dlp_alert", "phishing", "outage_call", "lost_baggage",
                     "disciplinary_report", "warning_letter", "insurance_claim", "recorded_statement"), -14, 0, INCIDENT_LABELS),
    Event(_documents("_export", "sql_dump", "database_dump", "data_takeout", "task_board", "llm_trace", "api_payload", "api_response", "issue_comment",
                     "support_ticket", "access_ticket", "user_access_listing", "device_list", "whois_record"), -90, -1, CREATED_LABELS),
    Event(_documents("_export", "sql_dump", "database_dump", "kb_article", "readme", "schema_spec", "codebook", "price_list", "tariff_sheet", "rate_table",
                     "privacy_notice", "policy_document", "persona_document", "runbook", "product_data_sheet", "open_data_table", "timetable",
                     "whois_record"), -14, 0, UPDATED_LABELS),
    Event(_documents("customer_record", "membership_roll", "donor_export", "mailing_list", "community_export", "subscriber", "crm_export",
                     "subscription_export", "parish_register", "electoral_register", "library_loan", "company_register", "company_business_profile",
                     "consent_log", "consent_record", "account_kyc", "data_takeout", "user_access_listing", "tournament_roster"), -720, -30, REGISTERED_LABELS),
    Event(_documents("news", "press_release", "public_post", "forum_thread", "newsletter", "job_advert", "real_estate_listing", "classified_ad",
                     "kb_article", "patch_notes", "abstract", "guidance_page", "public_leaflet", "product_review", "guest_review", "employer_review", "feed_or_sitemap", "release_metadata",
                     "obituary", "statute_text", "sports_report", "court_report"), -10, 0, PUBLISHED_LABELS),
    Event(_documents("banking_statement", "brokerage_statement", "transfer_order", "swift_mt103", "iso20022", "card_receipt", "gateway_webhook", "withdrawal_confirmation",
                     "transaction_log", "block_explorer", "crypto_tax_report", "ledger_export", "pix_copia", "card_support_chat", "card_by_phone",
                     "suspicious_activity", "aml_case"), -20, 0, TRANSACTION_LABELS),
    Event(_documents("lab_report", "pathology_report", "genetic_report", "biobank_manifest"), -10, -1, SAMPLE_LABELS),
    Event(_documents("radiology_report", "disability_assessment", "psychiatric_expert_report", "occupational_health", "case_report_form"),
          -14, -1, EXAMINATION_LABELS),
)


YEAR_DAYS = 365


def _by_program(context: Context) -> bool:
    """True if a program writes the document: a machine layout, or a sheet whose field labels are keys (a key-value dump of a tool)."""
    return context.layout in MACHINE_LAYOUTS or context.label_style != "words"


def _dated_events(way: Way, context: Context) -> list[Event]:
    """The kinds of event that the document of the context dates, with a label that the sheet can show. The date of the document and of its
    signing stand once in a document for a reader: not in a file that a program writes (a machine layout, or a sheet whose field labels are
    keys: the dump of a tool), and not in a table whose rows are persons (a column "Document date" with the same date in every row of a
    recruitment list). A value that is made outside a sheet takes every kind. A further row of a column takes the kinds that have the
    label of the first row."""
    events = [event for event in EVENTS if not context.document_type or event.documents.search(context.document_type)]
    list_of_persons = context.cell and bool(context.document_type) and taxonomy.DOCUMENT[context.document_type].rows != "one"
    if _by_program(context) or list_of_persons:
        events = [event for event in events if event not in OF_THE_DOCUMENT]
    shown = {id(event): common.sheet_labels(event.labels[context.lang], context, event.labels[common.ENGLISH]) for event in events}
    return [event for event in events if shown[id(event)] and (way.first is None or way.first.cue in shown[id(event)])]


@maker("date_event", serves=_home)
def date_event(rng: random.Random, context: Context) -> Made:
    """A date that the document type dates (EVENTS): the date of the document or of its signing (Context.today), or the day of an event near
    it. The field label names what happened ("Delivery date"); no label says only "date of the event". Unfit when the document type dates
    nothing that the sheet can show (a file of a program without an event of EVENTS) or that this person can have done (Event.of_an_adult)."""
    way = Way(rng, context, "date_event")
    # an event of an adult (a credit account that was opened) not before the 18th birthday of the person: none for a younger person
    of_age = (common.shifted(context.person.birth, common.ADULT_AGE) - context.today).days
    events = [event for event in _dated_events(way, context) if not event.of_an_adult or of_age <= event.latest]
    if not events:
        raise Unfit(f"date_event: a document of the type {context.document_type!r} on the layout {context.layout} dates no event of this person")
    event = rng.choice(events)
    in_words = ("written", "short") if _by_program(context) else ()  # a program writes a date in digits
    # a field or a cell says the year of its date: "Date du jour: 6 janv." and "Unterzeichnet am: 21. Aug." stood on signed forms (sheet reading of
    # round 3), "Data della domanda: 13 apr" and "Fecha de entrada: 30 abr" on forms of round 4 (sheet reading and dry run)
    # and a day that can lie a year or more away is no day without its year ("Opened on: 21 Jan." for an account of 2011)
    without_year = ("short",) if context.field or context.cell or event.earliest <= -YEAR_DAYS else ()
    usable = [description for description in _in_date_style(context, EVENT_DATES, ("numeric",)) if description not in in_words + without_year]
    description = _pick(way, "date_event", context, _date_formats("date_event", context, usable))
    earliest = max(event.earliest, of_age) if event.of_an_adult else event.earliest  # a credit account that was opened at the age of 11 is none
    day = context.today + datetime.timedelta(days=rng.randint(earliest, event.latest))
    labels = event.labels[context.lang]
    cue = rng.choice(common.shown_labels(labels, context.document_type, "words"))  # in running text the usual label of the date, in words
    value = EVENT_DATES[description](way, context, day)
    text = value + MESSAGE_TAILS[description] if description in MESSAGE_TAILS else None
    return _free(way, context, "date_event", value, description, labels, cue=cue, text=text, english=event.labels[common.ENGLISH])


OBITUARY_FORMS = _known("date_of_death", {"obituary form": ("†", "✝")})  # the format of an obituary -> the daggers before the date
# lang -> the cue words of a date of death in a sentence
DEATH_CUES = {
    "en": ("died on", "died", "passed away on", "date of death"), "fr": ("décédé{e} le", "mort{e} le", "date de décès"),
    "es": ("fallecid{oa} el", "falleció el", "fecha de fallecimiento"), "de": ("verstorben am", "gestorben am", "Sterbedatum"),
    "it": ("decedut{oa} il", "mort{oa} il", "data del decesso"), "pt": ("falecid{oa} em", "faleceu em", "data do óbito"),
}


@maker("date_of_death", serves=_home)
def date_of_death(rng: random.Random, context: Context) -> Made:
    """The date of death of the person. The death cue ("died on", the dagger of an obituary) stands outside the span."""
    way, day = Way(rng, context, "date_of_death"), _death_day(context)
    ((obituary, daggers),) = OBITUARY_FORMS.items()
    if way.takes(obituary, OBITUARY_SHARE):
        date, dagger = _local_numeric(way, context, day), way.pick(daggers, (2, 1))
        return _free(way, context, "date_of_death", date, obituary, cue=dagger, text=f"{dagger} {date}")
    cue = rng.choice(DEATH_CUES[context.lang]).format(**_agreement(context))
    return _free(way, context, "date_of_death", _numeric_or_written(way, context, day), _phrasing("date_of_death", context, OBITUARY_FORMS), cue=cue)


def _care_day(rng: random.Random, context: Context, days_back: int, days_ahead: int = 0) -> datetime.date:
    """A day of care around the document date, up to `days_ahead` days after it: not before the birth of the person and not after the date
    of death of the sheet. Unfit for a person who is born after the document date."""
    if context.person.birth > context.today:
        raise Unfit(f"the person is born on {context.person.birth}, after the document date {context.today}")
    end = context.today + datetime.timedelta(days=days_ahead)
    if "date_of_death" in context.values:
        end = min(end, _death_day(context))
    return _between(rng, max(context.person.birth, end - datetime.timedelta(days=days_back + days_ahead)), end)


def _stay_words(context: Context, lang: str) -> tuple[str, ...]:
    """The words of an admission, a visit or a discharge in a language; without the words of a discharge on a document that is filled in
    before the care (BEFORE_CARE)."""
    if BEFORE_CARE.search(context.document_type):
        return tuple(word for word in ADMISSION_WORDS[lang] if word not in DISCHARGE_WORDS[lang])
    return ADMISSION_WORDS[lang]


def _admission_day(way: Way, context: Context) -> tuple[str, tuple[str, ...]]:
    return _numeric_or_written(way, context, _care_day(way.rng, context, CARE_DAYS_BACK)), _stay_words(context, context.lang)


def _german_admission_day(way: Way, context: Context) -> tuple[str, tuple[str, ...]]:
    return _local_numeric(way, context, _care_day(way.rng, context, CARE_DAYS_BACK)), _stay_words(context, context.lang)


def _appointment_day(way: Way, context: Context) -> tuple[str, tuple[str, ...]]:
    """Day and month of an appointment around the document date, without the year, and its words. The word for the next appointment ("Next
    appointment", "Prochain rendez-vous") stands only over a day after the document date. A further row of a column under that word gets a
    day after the document date, and so does a document that announces or moves an appointment (APPOINTMENT_AHEAD); Unfit when the person has
    none (the date of death of the sheet)."""
    words, upcoming = APPOINTMENT_WORDS[context.lang], NEXT_APPOINTMENT_WORDS[context.lang]
    under_next = way.first is not None and way.first.cue in common.sheet_labels((upcoming,), context, (NEXT_APPOINTMENT_WORDS[common.ENGLISH],))
    ahead = under_next or bool(APPOINTMENT_AHEAD.search(context.document_type))
    day = _care_day(way.rng, context, -1 if ahead else APPOINTMENT_DAYS, APPOINTMENT_DAYS)
    if ahead and day <= context.today:
        raise Unfit("date_of_care_event: the person has no appointment after the date of the document")
    return _day_and_month(context, day), (*words, upcoming) if day > context.today else words


def _in_english(words: tuple[str, ...], context: Context) -> tuple[str, ...]:
    """The English words of the same kind of care date: the words of a stay (_stay_words), or those of an appointment with the word for the
    next appointment when the list of the language holds it."""
    if words == _stay_words(context, context.lang):
        return _stay_words(context, common.ENGLISH)
    return (*APPOINTMENT_WORDS[common.ENGLISH], *((NEXT_APPOINTMENT_WORDS[common.ENGLISH],) if NEXT_APPOINTMENT_WORDS[context.lang] in words else ()))


ADMISSION_WORDS = {
    "en": ("Admitted", "Admission date", "Date of admission", "Discharged", "Discharge date", "Seen on"),
    "fr": ("Admis{e} le", "Date d'admission", "Date d'entrée", "Sorti{e} le", "Date de sortie", "Hospitalisé{e} le"),
    "es": ("Ingreso", "Fecha de ingreso", "Ingresad{oa} el", "Alta", "Fecha de alta", "Atendid{oa} el"),
    "de": ("Aufnahme am", "Aufnahmedatum", "Aufnahme", "Entlassung am", "Entlassdatum", "Behandlung am"),
    "it": ("Ricovero", "Data di ricovero", "Ricoverat{oa} il", "Dimissione", "Data di dimissione", "Visitat{oa} il"),
    "pt": ("Internamento", "Data de admissão", "Internad{oa} em", "Alta", "Data da alta", "Atendid{oa} em"),
}
# The words of ADMISSION_WORDS that name the end of a stay. A form that a patient fills in before the care (BEFORE_CARE) holds none (review
# of package misc-2: "Date de sortie: 30/12/2025" on a registration form of the day after; 176 of 900 draws).
DISCHARGE_WORDS = {
    "en": ("Discharged", "Discharge date"), "fr": ("Sorti{e} le", "Date de sortie"), "es": ("Alta", "Fecha de alta"), "de": ("Entlassung am", "Entlassdatum"),
    "it": ("Dimissione", "Data di dimissione"), "pt": ("Alta", "Data da alta"),
}
BEFORE_CARE = re.compile(r"intake_form")
if any(not set(DISCHARGE_WORDS[_lang]) < set(_words) for _lang, _words in ADMISSION_WORDS.items()):
    raise ValueError("DISCHARGE_WORDS: the words of a discharge are a part of ADMISSION_WORDS in every language")
APPOINTMENT_WORDS = {
    "en": ("Appointment", "Appointment date"), "fr": ("RDV le", "Rendez-vous", "Rendez-vous le"), "es": ("Cita", "Fecha de la cita"),
    "de": ("Termin", "Termin am"), "it": ("Appuntamento", "Data appuntamento"), "pt": ("Consulta", "Data da consulta"),
}
APPOINTMENT_AHEAD = re.compile(r"appointment|reminder|referral|invite|portal_message|refill|recall")  # document types whose appointment is still to come
NEXT_APPOINTMENT_WORDS = {"en": "Next appointment", "fr": "Prochain rendez-vous", "es": "Próxima cita", "de": "Nächster Termin", "it": "Prossimo appuntamento",
                          "pt": "Próxima consulta"}  # only for a day after the document date
# format -> the date with the words that fit it: its field labels and its cues. An admission and an appointment have words of their own.
CARE_DATES = _known("date_of_care_event", {"admission": _admission_day, "de": _german_admission_day, "appointment": _appointment_day})
# Document types whose only care date is the appointment that they announce (sheet reading of round 4: an appointment of the day before in
# a reminder; on a plan 5 of 5 such sheets held an admission date of the past).
APPOINTMENT_ONLY = re.compile(r"appointment_reminder")


@maker("date_of_care_event", serves=_home, after=("date_of_death",))
def date_of_care_event(rng: random.Random, context: Context) -> Made:
    """An admission, discharge or appointment date of the person: in the life of the person, and not after the date of death of the sheet.
    A reminder of an appointment (APPOINTMENT_ONLY) holds the day of the appointment, which is still to come."""
    way = Way(rng, context, "date_of_care_event")
    description = _pick(way, "date_of_care_event", context, ("appointment",) if APPOINTMENT_ONLY.search(context.document_type) else CARE_DATES)
    date, words = CARE_DATES[description](way, context)
    return _free(way, context, "date_of_care_event", date, description, words, cue=rng.choice(words).format(**_agreement(context)),
                 english=_in_english(words, context))


# Document types that show an issue or an expiry date and list no identity document: the date is the one of the document itself (the
# policy, the quote, the certificate, the inspection) -> the days that such a document is valid. Sheet reading of round 4: a motor policy
# schedule of March 2022 was "issued" in August 2012, the issue day of the identity card of the policyholder.
OWN_VALIDITY_DAYS = ((re.compile(r"insurance_quote"), 30), (re.compile(r"energy_certificate"), 3650), (re.compile(r"inspection_report"), 730))
DEFAULT_VALIDITY_DAYS = 365  # a policy of one year
_IDENTITY_DOCUMENTS = frozenset((*taxonomy.ONE_OF_GROUPS["identity_document"], *taxonomy.ONE_OF_GROUPS["machine_readable_zone"]))


def _shows_identity_document(document_type: str) -> bool:
    """True if a document of the type can show an identity document of the person; every value that is made outside a sheet can."""
    return not document_type or bool(_IDENTITY_DOCUMENTS & set(taxonomy.DOCUMENT[document_type].entity_types))


def _document_days(context: Context) -> tuple[datetime.date, datetime.date]:
    """Issue and expiry day of the identity document of the person, five or ten years apart: the days that every maker reads
    (common.issue_day). The expiry day of a machine-readable zone of the sheet goes first, with the issue day that gives it.
    Unfit when that issue day is after the document date: the zone is not the one of this person.
    In a document type that lists no identity document the days are those of the document itself (OWN_VALIDITY_DAYS): issued in the year
    before the document date, or later when it is valid for less than a year, and valid from then."""
    person = context.person
    if not _shows_identity_document(context.document_type):
        valid = next((days for documents, days in OWN_VALIDITY_DAYS if documents.search(context.document_type)), DEFAULT_VALIDITY_DAYS)
        issued = context.today - datetime.timedelta(days=owned(person, "issued").randrange(min(valid, DEFAULT_VALIDITY_DAYS)))
        return issued, issued + datetime.timedelta(days=valid)
    issued = common.issue_day(person, context.today)
    expiry = common.valid_until(person, issued)
    for entity_id, (line, column) in MRZ_EXPIRY.items():
        if entity_id in context.values:
            field = context.values[entity_id].value.split("\n")[line][column:column + 6]
            if field.isdigit():  # the zone of the French card of 1988 to 2021 holds no expiry date: letters of the given name stand there
                expiry = datetime.date(2000 + int(field[:2]), int(field[2:4]), int(field[4:]))
                issued = common.issue_day_before(person, expiry)
                if issued > context.today:
                    raise Unfit(f"date_of_issue_or_expiry: a document of the person that ends on {expiry} is issued after {context.today}")
    return issued, expiry


ISSUE_WORDS = {
    "en": ("Issued", "Issued on", "Date of issue", "Issue date"), "fr": ("Délivré le", "Date de délivrance", "Émis le"),
    "es": ("Expedido el", "Fecha de expedición", "Fecha de emisión"), "de": ("Ausgestellt am", "Ausstellungsdatum", "Ausstelldatum"),
    "it": ("Rilasciato il", "Data di rilascio", "Data rilascio"), "pt": ("Emitido em", "Data de emissão", "Data de expedição"),
}
EXPIRY_WORDS = {
    "en": ("Expires", "Valid until", "Expiry date", "Date of expiry"), "fr": ("Valable jusqu'au", "Date d'expiration", "Expire le"),
    "es": ("Válido hasta", "Fecha de caducidad", "Fecha de vencimiento"), "de": ("Gültig bis", "Ablaufdatum", "Gültigkeitsdatum"),
    "it": ("Scadenza", "Data di scadenza", "Valido fino al"), "pt": ("Válido até", "Data de validade", "Validade"),
}
# format -> (True for the expiry day, the form of the date, lang -> the words of the format: its field labels and its cues)
DOCUMENT_DATES = _known("date_of_issue_or_expiry", {
    "issue": (False, _numeric_or_written, ISSUE_WORDS), "expiry": (True, _numeric_or_written, EXPIRY_WORDS),
    "MRZ form": (True, _six_digits, EXPIRY_WORDS), PAXLST_ISSUE: (False, _six_digits, ISSUE_WORDS), PAXLST_EXPIRY: (True, _six_digits, EXPIRY_WORDS),
})


@maker("date_of_issue_or_expiry", serves=_home, after=tuple(MRZ_EXPIRY))
def date_of_issue_or_expiry(rng: random.Random, context: Context) -> Made:
    """The issue day or the expiry day of the identity document of the person. The expiry day agrees with the machine-readable
    zone of the sheet."""
    way = Way(rng, context, "date_of_issue_or_expiry")
    description = _pick(way, "date_of_issue_or_expiry", context, _date_formats("date_of_issue_or_expiry", context, DOCUMENT_DATES))
    expires, form_of, words = DOCUMENT_DATES[description]
    names = words[context.lang]
    return _free(way, context, "date_of_issue_or_expiry", form_of(way, context, _document_days(context)[expires]), description, names, cue=rng.choice(names),
                 english=words[common.ENGLISH])


def _working_start(context: Context) -> datetime.date:
    """The first day on which the person can have an employment date: the 16th birthday."""
    start = common.shifted(context.person.birth, common.WORKING_AGE)
    if start > _last_day(context):
        raise Unfit(f"date_of_employment: the person is under {common.WORKING_AGE} years old on {_last_day(context)}")
    return start


# Document types that are written when a job starts -> the days from the document date to the first day of the job (earliest, latest). Sheet
# reading of round 3: 4 of 4 onboarding sheets named a first day that was 1 to 33 years before the sheet.
JOB_START_DOCUMENTS = ((re.compile(r"onboarding"), -7, 0), (re.compile(r"employment_contract|offer_letter"), 0, 30))


def _job_start(context: Context) -> tuple[int, int] | None:
    """The days around the document date in which the job of a starting document begins (JOB_START_DOCUMENTS); None for another document."""
    return next(((earliest, latest) for documents, earliest, latest in JOB_START_DOCUMENTS if documents.search(context.document_type)), None)


def _hire_day(rng: random.Random, context: Context) -> datetime.date:
    """A day in the working life of the person; four in ten are the first day of a month. In a document that is written when the job starts
    it is a day near the document date."""
    start, near = _working_start(context), _job_start(context)
    if near is not None:
        return max(start, _near(rng, context, -near[0], near[1]))
    day = _between(rng, start, _last_day(context))
    return day.replace(day=1) if rng.random() < 0.4 and day.replace(day=1) >= start else day


def _written_hire_day(way: Way, context: Context) -> str:
    return _written(context, _hire_day(way.rng, context))


def _numeric_hire_day(way: Way, context: Context) -> str:
    return _local_numeric(way, context, _hire_day(way.rng, context))


def _year_range(way: Way, context: Context) -> str:
    """The years of a position in a CV, inside the working life of the person."""
    last = _last_day(context).year
    first = way.rng.randint(_working_start(context).year, last - 1)
    return f"{first}{way.pick(('-', '–', ' - ', ' – '), (2, 1, 1, 1))}{way.rng.randint(first + 1, last)}"


HIRE_WORDS = {
    "en": ("Hired on", "Hire date", "Start date", "Date of hire", "Employed since"),
    "fr": ("Embauché{e} le", "Date d'embauche", "Date d'entrée", "Entré{e} le"),
    "es": ("Fecha de alta", "Fecha de ingreso", "Contratad{oa} el", "Fecha de incorporación"),
    "de": ("Eintritt", "Eintrittsdatum", "Beschäftigt seit", "Eingestellt am"),
    "it": ("Assunt{oa} il", "Data di assunzione", "Data assunzione", "In servizio dal"),
    "pt": ("Admissão", "Data de admissão", "Admitid{oa} em", "Data de início"),
}
PERIOD_WORDS = {
    "en": ("Period", "Employment period", "Years"), "fr": ("Période", "Période d'emploi", "Années"), "es": ("Periodo", "Periodo de empleo", "Años"),
    "de": ("Zeitraum", "Beschäftigungszeitraum", "Jahre"), "it": ("Periodo", "Periodo di impiego", "Anni"), "pt": ("Período", "Período de emprego", "Anos"),
}
RANGE = "range in a CV"
# The document types that list the positions of a career with their years. A payslip, a contract and an onboarding sheet name one day (dry
# run of round 3: "Fecha de alta: 2025–2026" on a payslip; sheet reading: "1992-1997" on an onboarding sheet).
CAREER_DOCUMENTS = re.compile(r"_cv|resume|work_reference|background_check|service_record|naturalisation_application")
# format -> (the date, lang -> the words of the format: its field labels and its cues). The years of a position have words of their own.
EMPLOYMENT_DATES = _known("date_of_employment", {
    "hire": (_written_hire_day, HIRE_WORDS), "fr": (_numeric_hire_day, HIRE_WORDS), "de": (_numeric_hire_day, HIRE_WORDS), RANGE: (_year_range, PERIOD_WORDS),
})


@maker("date_of_employment", serves=_home, after=("date_of_death",))
def date_of_employment(rng: random.Random, context: Context) -> Made:
    """A date in the working life of the person: from the 16th birthday to the document date, or to the date of death of the
    sheet. A range of years needs a working life that began before its last year, and stands only in a document that lists the positions
    of a career (CAREER_DOCUMENTS). The years of a position take no cue in a sentence."""
    way, first_year = Way(rng, context, "date_of_employment"), _working_start(context).year
    in_a_cv = not context.document_type or bool(CAREER_DOCUMENTS.search(context.document_type))
    usable = [description for description in EMPLOYMENT_DATES if description != RANGE or (first_year < _last_day(context).year and in_a_cv)]
    description = _pick(way, "date_of_employment", context, usable)
    date_of, words = EMPLOYMENT_DATES[description]
    cue = "" if description == RANGE else rng.choice(words[context.lang]).format(**_agreement(context))
    return _free(way, context, "date_of_employment", date_of(way, context), description, words[context.lang], cue=cue, english=words[common.ENGLISH])


# The ways to write an ISO 8601 moment: what follows the seconds.
ISO_ZONES = ("UTC offset", "Z", "milliseconds and Z", "space, no zone")
# Document types whose syntax fixes the form of a moment, beside every XML file (the type dateTime of XML Schema, from memory): a FHIR
# resource (the type instant: "YYYY-MM-DDThh:mm:ss.sss+zz:zz", "SHALL include a time zone"; https://hl7.org/fhir/R4/datatypes.html, read on
# 2026-11-27). The letter T stands between the day and the time there, so the form with a space is not written (review of package misc-2:
# 187 of 900 stamps of a FHIR bundle, 198 of 900 of an XML message). The three other forms have a zone.
T_FORM_DOCUMENTS = re.compile(r"fhir_bundle")


def _iso_timestamp(way: Way, context: Context, moment: datetime.datetime) -> str:
    with_t = context.layout == "xml" or bool(T_FORM_DOCUMENTS.search(context.document_type))
    zone = way.pick(ISO_ZONES, (2, 1, 1, 0 if with_t else 1))
    if zone == "space, no zone":
        return moment.isoformat(sep=" ")
    if zone == "UTC offset":
        return f"{moment.isoformat()}{_utc_offset(way.rng, context, moment.date())}"
    return f"{moment.isoformat()}.{way.rng.randrange(1000):03d}Z" if zone == "milliseconds and Z" else f"{moment.isoformat()}Z"


def _log_timestamp(way: Way, context: Context, moment: datetime.datetime) -> str:
    offset = _utc_offset(way.rng, context, moment.date()).replace(":", "")
    return f"{moment:%d}/{SHORT_MONTHS['en'][moment.month - 1]}/{moment:%Y:%H:%M:%S} {offset}"


def _syslog_timestamp(way: Way, context: Context, moment: datetime.datetime) -> str:
    """The RFC 3164 form: the day of the month is padded with a space."""
    return f"{SHORT_MONTHS['en'][moment.month - 1]} {moment.day:>2} {moment:%H:%M:%S}"


TIMESTAMPS = _known("datetime_timestamp", {"ISO 8601": _iso_timestamp, "log style": _log_timestamp, "syslog": _syslog_timestamp})
LOG_LINE_STAMPS = frozenset({"log style", "syslog"})
LITERAL_LAYOUTS = frozenset({"code", "diff"})  # a time stamp is a literal of the code there: a row of fixtures, an INSERT of a dump


@maker("datetime_timestamp", serves=_home)
def datetime_timestamp(rng: random.Random, context: Context) -> Made:
    """A moment in the 30 days up to the document date. The forms of a log line (LOG_LINE_STAMPS: the syslog form without a year, the form of
    a web server log "06/Aug/2025:06:57:02 +0200") stand in the lines of a log and in text, not in a field or a cell of a record (sheet
    reading of round 3: a web server stamp under "Data e ora" in release metadata and in a device message) and not in a literal of source
    code (LITERAL_LAYOUTS)."""
    way = Way(rng, context, "datetime_timestamp")
    in_a_record = context.field or context.cell or context.layout in LITERAL_LAYOUTS
    usable = [description for description in TIMESTAMPS if description not in LOG_LINE_STAMPS or not in_a_record]
    description = _pick(way, "datetime_timestamp", context, usable)
    moment = datetime.datetime.combine(_near(rng, context, TIMESTAMP_DAYS_BACK), datetime.time(rng.randrange(24), rng.randrange(60), rng.randrange(60)))
    return _free(way, context, "datetime_timestamp", TIMESTAMPS[description](way, context, moment), description)


# ---------------------------------------------------------------------------------------------- AGE

# lang -> unit -> (one, several)
UNIT_WORDS = {
    "en": {"day": ("day", "days"), "week": ("week", "weeks"), "month": ("month", "months"), "year": ("year", "years")},
    "fr": {"day": ("jour", "jours"), "week": ("semaine", "semaines"), "month": ("mois", "mois"), "year": ("an", "ans")},
    "es": {"day": ("día", "días"), "week": ("semana", "semanas"), "month": ("mes", "meses"), "year": ("año", "años")},
    "de": {"day": ("Tag", "Tage"), "week": ("Woche", "Wochen"), "month": ("Monat", "Monate"), "year": ("Jahr", "Jahre")},
    "it": {"day": ("giorno", "giorni"), "week": ("settimana", "settimane"), "month": ("mese", "mesi"), "year": ("anno", "anni")},
    "pt": {"day": ("dia", "dias"), "week": ("semana", "semanas"), "month": ("mês", "meses"), "year": ("ano", "anos")},
}
# The cue of an age is its unit word inside the value ("ans", "years old"), or the age word before a bare number.
AGE_CARRIERS: Carriers = {
    "en": ((), ("<aged> [{n}]", "who is [{n} <{u} old>]", "a [{n}<-year-old>]", "at the <age> of [{n}]")),
    "fr": ((), ("âgé{e} de [{n} <{u}>]", "qui a [{n} <{u}>]", "à l'âge de [{n} <{u}>]")),
    "es": ((), ("de [{n} <{u}>]", "que tiene [{n} <{u}>]", "a la edad de [{n} <{u}>]")),
    "de": ((), ("ist [{n} <{u} alt>]", "{der} [{n}<-Jährige>]", "{der} [{n}<-jährige>] Patient{inn}", "im <Alter> von [{n}]")),
    "it": ((), ("di [{n} <{u}>]", "che ha [{n} <{u}>]", "all'età di [{n} <{u}>]")),
    "pt": ((), ("de [{n} <{u}>]", "que tem [{n} <{u}>]", "com [{n} <{u}>] de idade")),
}
CLINICAL_AGE_CARRIERS: Carriers = {"en": (("Age", "Pt age"), ("a [{n} <y/o>]", "this [{n} <yo>]", "the [{n} <y.o.>]"))}
CLINICAL_AGES, CLINICAL, NEWS_STYLE = ("y/o", "yo", "y.o."), "clinical", "news style"
BARE_AGE, AGE_WITH_UNIT = "number", "number and unit"
AGE_STYLES = _known("age_in_years", {CLINICAL: CLINICAL_AGE_CARRIERS, NEWS_STYLE: None})
CLINICAL_SHARE, NEWS_SHARE = 0.1, 0.12
NEWS_MARKS = ((", ", ","), (", ", ","), (" (", ")"))  # what stands between the name and the age, and after the age
# A baby has field labels of its own: the labels of the entity type name one unit ("Age in months").
INFANT_CARRIERS: Carriers = {
    "en": (("Age", "Current age", "Baby's age"), ("who is [{n} <{u} old>]", "<aged> [{n} {u}]", "a <baby> of [{n} {u}]")),
    "fr": (("Âge", "Âge actuel", "Âge du bébé"), ("<âgé{e}> de [{n} {u}]", "qui a [{n} <{u}>]", "un <bébé> de [{n} {u}]")),
    "es": (("Edad", "Edad actual", "Edad del bebé"), ("de [{n} <{u}>]", "que tiene [{n} <{u}>]", "un <bebé> de [{n} {u}]")),
    "de": (("Alter", "Aktuelles Alter", "Alter des Kindes"), ("ist [{n} <{u} alt>]", "ist erst [{n} <{u}>] alt", "gerade [{n} <{u} alt>]")),
    "it": (("Età", "Età attuale", "Età del bambino"), ("di [{n} <{u}>]", "che ha [{n} <{u}>]", "di appena [{n} <{u}>]")),
    "pt": (("Idade", "Idade atual", "Idade da criança"), ("de [{n} <{u}>]", "que tem [{n} <{u}>]", "com apenas [{n} <{u}>]")),
}
INFANT_MONTHS = 24  # a baby is under two years old
DAYS_UP_TO, WEEKS_UP_TO = 14, 13 * 7  # an age in days in the first two weeks, in weeks in the first three months


def _unit(context: Context, unit: str, count: int) -> str:
    return UNIT_WORDS[context.lang][unit][count != 1]


@maker("age_in_years", serves=_home)
def age_in_years(rng: random.Random, context: Context) -> Made:
    """The age of the person at the document date, in completed years. In the news style the age follows the name: the name is a
    PERSON_NAME piece and the cue."""
    way, age = Way(rng, context, "age_in_years"), _age_months(context) // 12
    if age < 1:
        raise Unfit("age_in_years: the person is under one year old (age_of_infant serves a baby)")
    unit, roll = _unit(context, "year", age), rng.random()
    if roll < NEWS_SHARE and not (context.field or context.cell):
        name, (opening, closing) = _full_name(context.person), rng.choice(NEWS_MARKS)
        return _split(way, ((name, "person_full_name"), (opening, ""), (str(age), "age_in_years")), NEWS_STYLE, name, tail=closing)
    if context.lang in CLINICAL_AGE_CARRIERS and (way.first.format == CLINICAL if way.first is not None else roll < NEWS_SHARE + CLINICAL_SHARE):
        return _carried(way, context, "age_in_years", CLINICAL_AGE_CARRIERS, CLINICAL, f"{age} {way.pick(CLINICAL_AGES)}", n=age)
    value = str(age) if way.pick((BARE_AGE, AGE_WITH_UNIT)) == BARE_AGE else f"{age} {unit}"
    return _carried(way, context, "age_in_years", AGE_CARRIERS, _phrasing("age_in_years", context, AGE_STYLES), value, n=age, u=unit)


@maker("age_of_infant", serves=_home)
def age_of_infant(rng: random.Random, context: Context) -> Made:
    """The age of the person in days, weeks or months. The person is born before the document date and is under two years old."""
    months, days = _age_months(context), (context.today - context.person.birth).days
    if days < 1 or months >= INFANT_MONTHS:
        raise Unfit(f"age_of_infant: the person is not a baby from one day to under two years old ({days} days)")
    unit, count = ("day", days) if days < DAYS_UP_TO else ("week", days // 7) if days < WEEKS_UP_TO else ("month", months)
    word = _unit(context, unit, count)
    return _carried(Way(rng, context, "age_of_infant"), context, "age_of_infant", INFANT_CARRIERS, _phrasing("age_of_infant", context), f"{count} {word}",
                    n=count, u=word)


# ---------------------------------------------------------------------------------------------- RELIGION

CHURCH_TAX_CODES = ("rk", "ev", "lt", "rf", "ak", "is", "vd")  # the closed list of the taxonomy for a German payslip
AUSTRIAN_CONFESSIONS = ("röm.-kath.", "evang. A.B.", "evang. H.B.")  # the closed list of the taxonomy for the Austrian residence register
# The field labels are those of the entity type and the country. A phrase whose cue holds the code is not used ("Kirchensteuermerkmal" holds "rk").
CONFESSION_CARRIERS: Carriers = {"de": ((), ("<Konfession> [{v}]", "mit der <Konfession> [{v}]", "<Konf.> [{v}]"))}
CHURCH_TAX_CARRIERS: Carriers = {"de": ((), ("<Kirchensteuermerkmal> [{v}]", "<KiSt-Merkmal> [{v}]", "mit dem <Kirchensteuerabzug> [{v}]", "<Kirchensteuer> [{v}]"))}
RELIGION_CARRIERS: Carriers = {"de": ((), ("<Religionsbekenntnis> [{v}]", "mit dem <Religionsbekenntnis> [{v}]", "<Bekenntnis> [{v}]"))}
# format -> (the closed list of codes, the carriers)
RELIGION_CODES = _known("religion_admin_code", {
    "DE payslip church-tax code": (CHURCH_TAX_CODES, CONFESSION_CARRIERS), "DE": (CHURCH_TAX_CODES, CHURCH_TAX_CARRIERS),
    "AT residence register": (AUSTRIAN_CONFESSIONS, RELIGION_CARRIERS), "AT": (AUSTRIAN_CONFESSIONS, RELIGION_CARRIERS),
})


@maker("religion_admin_code", serves=_where("religion_admin_code", RELIGION_CODES))
def religion_admin_code(rng: random.Random, context: Context) -> Made:
    """A church-tax code of a German payslip or a confession of the Austrian residence register. The Swiss codes are not verified:
    Switzerland is not served. A person under 16 has no payslip; the Austrian register holds the confession of every resident."""
    if context.country == "DE" and common.age_in_years(context) < common.WORKING_AGE:
        raise Unfit(f"religion_admin_code: a person under {common.WORKING_AGE} years has no payslip with a church-tax code")
    way = Way(rng, context, "religion_admin_code")
    description = _pick(way, "religion_admin_code", context, RELIGION_CODES)
    codes, carriers = RELIGION_CODES[description]
    return _carried(way, context, "religion_admin_code", carriers, description, rng.choice(codes))


# ---------------------------------------------------------------------------------------------- MEDICAL_TEST_RESULT, MEDICATION


@dataclass(frozen=True)
class LabTest:
    names: dict[str, str]  # lang -> the name or the abbreviation in a result line
    low: float
    high: float
    decimals: int
    unit: str


def _same(name: str) -> dict[str, str]:
    return dict.fromkeys(LANGUAGES, name)


def _by_language(en: str, fr: str, es: str, de: str, it: str, pt: str) -> dict[str, str]:
    return {"en": en, "fr": fr, "es": es, "de": de, "it": it, "pt": pt}


LAB_TESTS = (
    LabTest(_same("HbA1c"), 4.8, 11.5, 1, "%"), LabTest(_same("LDL"), 60, 210, 0, "mg/dL"), LabTest(_same("TSH"), 0.2, 9.5, 2, "mIU/L"),
    LabTest(_by_language("CRP", "CRP", "PCR", "CRP", "PCR", "PCR"), 1, 180, 0, "mg/L"), LabTest(_same("Hb"), 7.5, 17.5, 1, "g/dL"),
    LabTest(_by_language("creatinine", "créatinine", "creatinina", "Kreatinin", "creatinina", "creatinina"), 0.5, 3.2, 2, "mg/dL"),
    LabTest(_by_language("potassium", "potassium", "potasio", "Kalium", "potassio", "potássio"), 3.0, 6.2, 1, "mmol/L"),
    LabTest(_same("INR"), 0.9, 4.5, 1, ""), LabTest(_same("SpO2"), 84, 99, 0, "%"),
    LabTest(_by_language("HR", "FC", "FC", "HF", "FC", "FC"), 48, 140, 0, "/min"),
    LabTest(_by_language("temperature", "température", "temperatura", "Temperatur", "temperatura", "temperatura"), 35.8, 40.4, 1, "°C"),
)
BLOOD_PRESSURE_NAMES = {"en": ("BP",), "fr": ("TA", "PA"), "es": ("TA", "PA"), "de": ("RR", "Blutdruck"), "it": ("PA",), "pt": ("PA", "TA")}
BODY_MASS_NAMES = {"en": "BMI", "fr": "IMC", "es": "IMC", "de": "BMI", "it": "BMI", "pt": "IMC"}
# The ABO group, then the sign or the word for the Rh(D) factor; some languages write the group O as the digit 0
# (https://en.wikipedia.org/wiki/Blood_type, read on 2026-11-26). Which language writes 0 is from memory.
BLOOD_GROUPS = {"en": ("A", "B", "AB", "O"), "fr": ("A", "B", "AB", "O"), "es": ("A", "B", "AB", "0"), "de": ("A", "B", "AB", "0"),
                "it": ("A", "B", "AB", "0"), "pt": ("A", "B", "AB", "O")}
# lang -> rhesus positive as it follows the blood group -> (rhesus negative in the same way of writing, the weight of this way)
RHESUS = {
    "en": {"+": ("-", 2), " positive": (" negative", 1), " pos": (" neg", 1), " Rh+": (" Rh-", 1)},
    "fr": {"+": ("-", 2), " positif": (" négatif", 1), " Rh+": (" Rh-", 1)},
    "es": {"+": ("-", 2), " positivo": (" negativo", 1), " Rh+": (" Rh-", 1)},
    "de": {" positiv": (" negativ", 2), "+": ("-", 1), " Rh-positiv": (" Rh-negativ", 1), " Rh pos.": (" Rh neg.", 1)},
    "it": {"+": ("-", 2), " positivo": (" negativo", 1), " Rh+": (" Rh-", 1)},
    "pt": {"+": ("-", 2), " positivo": (" negativo", 1), " Rh+": (" Rh-", 1)},
}
WITH_UNIT, WITHOUT_UNIT = "with the unit", "without the unit"
RESULT_CARRIERS: Carriers = {
    "en": (("Result", "Lab", "Findings"), ("<with> [{v}]", "<showing> [{v}]", "a <result> of [{v}]")),
    "fr": (("Résultat", "Bilan"), ("<avec> [{v}]", "qui <montre> [{v}]", "avec pour <résultat> [{v}]")),
    "es": (("Resultado", "Analítica"), ("<con> [{v}]", "que <muestra> [{v}]", "un <resultado> de [{v}]")),
    "de": (("Befund", "Labor", "Laborwert"), ("<mit> [{v}]", "<bei> [{v}]", "mit dem <Befund> [{v}]")),
    "it": (("Esito", "Esami"), ("<con> [{v}]", "che <mostra> [{v}]", "un <esito> di [{v}]")),
    "pt": (("Resultado", "Exames"), ("<com> [{v}]", "que <mostra> [{v}]", "um <resultado> de [{v}]")),
}
BLOOD_TYPE_CARRIERS: Carriers = {
    "en": (("Blood type", "Blood group"), ("<blood type> [{v}]", "with <blood group> [{v}]")),
    "fr": (("Groupe sanguin", "Groupe"), ("de <groupe sanguin> [{v}]", "du <groupe> [{v}]")),
    "es": (("Grupo sanguíneo", "Grupo y Rh"), ("de <grupo sanguíneo> [{v}]", "con <grupo sanguíneo> [{v}]")),
    "de": (("Blutgruppe", "Blutgruppe/Rh"), ("<Blutgruppe> [{v}]", "mit der <Blutgruppe> [{v}]")),
    "it": (("Gruppo sanguigno", "Gruppo"), ("di <gruppo sanguigno> [{v}]", "con <gruppo sanguigno> [{v}]")),
    "pt": (("Grupo sanguíneo", "Tipo sanguíneo"), ("de <grupo sanguíneo> [{v}]", "com <tipo sanguíneo> [{v}]")),
}
Measured = tuple[str, str]  # the value, and the name of the test inside it: the cue of the value ("" for a value without a name)


def _lab_value(way: Way, context: Context) -> Measured:
    test = way.rng.choice(LAB_TESTS)
    name = test.names[context.lang]
    return f"{name} {_number(way.rng, test.low, test.high, test.decimals, _decimal_mark(context.country))} {test.unit}".rstrip(), name


# The blood pressure of a person by age: (the first age in years, the lowest and the highest systolic value, the lowest and the highest diastolic
# value), the oldest band first. A child has a lower pressure than an adult: on the plan of round 3, 34 of 45 children under 10 had 130 or more.
BLOOD_PRESSURE_BANDS = ((18, 95, 190, 55, 115), (10, 95, 128, 55, 82), (0, 80, 112, 45, 72))


def _blood_pressure(way: Way, context: Context) -> Measured:
    _, low, high, lowest, highest = next(band for band in BLOOD_PRESSURE_BANDS if common.age_in_years(context) >= band[0])
    systolic = way.rng.randint(low, high)
    diastolic = way.rng.randint(lowest, min(highest, systolic - 30))
    name = way.pick(BLOOD_PRESSURE_NAMES[context.lang])
    return f"{name} {systolic}/{diastolic}{' mmHg' if way.pick((WITHOUT_UNIT, WITH_UNIT), (2, 1)) == WITH_UNIT else ''}", name


def _body_mass_index(way: Way, context: Context) -> Measured:
    name = BODY_MASS_NAMES[context.lang]
    unit = " kg/m²" if way.pick((WITHOUT_UNIT, WITH_UNIT), (2, 1)) == WITH_UNIT else ""
    return f"{name} {_number(way.rng, 16.5, 44.0, 1, _decimal_mark(context.country))}{unit}", name


# A measured value holds the name of its test. The blood type is a type of its own (blood_type).
LAB_RESULTS = _known("lab_result_or_vital", {"lab value": _lab_value, "blood pressure": _blood_pressure, "body-mass index": _body_mass_index})


@maker("lab_result_or_vital", serves=_home)
def lab_result_or_vital(rng: random.Random, context: Context) -> Made:
    way = Way(rng, context, "lab_result_or_vital")
    description = _pick(way, "lab_result_or_vital", context, LAB_RESULTS)
    value, name = LAB_RESULTS[description](way, context)
    return _carried(way, context, "lab_result_or_vital", RESULT_CARRIERS, description, value, cue=name)


def _rhesus_format(positive: str) -> str:
    """The format of blood_type that a way of writing the rhesus factor belongs to (RHESUS)."""
    return "with a sign" if positive == "+" else "with Rh" if "Rh" in positive else "in words"


@maker("blood_type", serves=_home)
def blood_type(rng: random.Random, context: Context) -> Made:
    """The blood group with the rhesus factor, behind its field label or its cue word (change M02 of label space v2)."""
    way = Way(rng, context, "blood_type")
    description = _pick(way, "blood_type", context, FORMAT_WEIGHTS["blood_type"])
    ways = {positive: negative for positive, (negative, _) in RHESUS[context.lang].items() if _rhesus_format(positive) == description}
    positive = way.pick(tuple(ways))
    value = way.rng.choice(BLOOD_GROUPS[context.lang]) + way.rng.choice((positive, ways[positive]))
    return _carried(way, context, "blood_type", BLOOD_TYPE_CARRIERS, description, value)


# ---------------------------------------------------------------------------------------------- MEDICAL_CODE, GENETIC_DATA (label space v2)

# The 14 anatomical main groups of the ATC system -> the numbers of their therapeutic subgroups (the second level: A01 to A16, B01 to B06
# without B04). Source: the ATC/DDD index of the WHO Collaborating Centre, one page per main group, read on 2026-11-26
# (https://atcddd.fhi.no/atc_ddd_index/?code=A and the same address with the other 13 letters).
ATC_SUBGROUPS = {
    "A": tuple(range(1, 17)), "B": (1, 2, 3, 5, 6), "C": (1, 2, 3, 4, 5, 7, 8, 9, 10), "D": tuple(range(1, 12)), "G": (1, 2, 3, 4), "H": (1, 2, 3, 4, 5),
    "J": (1, 2, 4, 5, 6, 7), "L": (1, 2, 3, 4), "M": (1, 2, 3, 4, 5, 9), "N": tuple(range(1, 8)), "P": (1, 2, 3), "R": (1, 2, 3, 5, 6, 7), "S": (1, 2, 3),
    "V": (1, 3, 4, 6, 7, 8, 9, 10, 20),
}
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _atc(rng: random.Random) -> str:
    """A code of the fifth ATC level: main group, therapeutic subgroup of that group, two letters, two digits (C09AA05)."""
    group = rng.choice(tuple(ATC_SUBGROUPS))
    return f"{group}{rng.choice(ATC_SUBGROUPS[group]):02d}{rng.choice(LETTERS[:24])}{rng.choice(LETTERS[:24])}{rng.randint(1, 99):02d}"


def _loinc(rng: random.Random) -> str:
    number = str(rng.randint(100, 99999))
    return f"{number}-{common.luhn_digit(number)}"


# The last character of an AR-DRG code is the complexity level of the group -> the number of the 801 different strings of that shape in
# the Irish price list of 2022 that end with it (Z: a group without a split).
AR_DRG_LEVELS = {"A": 319, "B": 319, "C": 74, "D": 5, "Z": 84}


def _ar_drg(rng: random.Random) -> str:
    """A code of the Australian Refined DRG system, which Ireland uses too: the letter of the major diagnostic category, two digits for the
    partition and the adjacent group, the complexity level (I04B). Source, read on 2026-11-27: the ABF 2022 Admitted Patient Price List of
    the HSE (https://assets.hse.ie/media/documents/ABF_2022_Admitted_Patient_Price_List.pdf: "The DRGs are identified by a 4 character
    code"; its codes start with each of the 26 letters and have the numbers 01 to 99). A group whose code starts with a digit (the reviewer
    of the fix round saw 801A in a table of version 8.0; no source was read) is not made."""
    return f"{rng.choice(LETTERS)}{rng.randint(1, 99):02d}{rng.choices(tuple(AR_DRG_LEVELS), tuple(AR_DRG_LEVELS.values()))[0]}"


# format -> (the names of the code system: the field labels and the cue before the code, a code in the shape of the system). The codes are
# random: a code need not stand in the catalogue of its system (taxonomy.SHAPE_ONLY_TYPES). The case groups and tariff positions of six
# country keys have a public source for their shape (lead answer A7; each read on 2026-11-27):
# - HRG of the NHS: "five characters: two letters followed by two numbers and a final letter" (chapter, sub-chapter, number, split;
#   https://en.wikipedia.org/wiki/Healthcare_Resource_Group). Which letters a chapter and a split can be was not read: every capital letter.
# - AR-DRG of Ireland and Australia: _ar_drg.
# - DRG of Italy: a number of three digits from 001 to 579 (538 groups in version 24, in use since 2009;
#   https://it.wikipedia.org/wiki/Raggruppamento_omogeneo_di_diagnosi).
# - APR-GRD of Spain: a number of up to three digits without a leading zero, the level of severity in a column of its own (the price tables of
#   Orden SND/976/2024, https://www.boe.es/eli/es/o/2024/09/06/snd976: codes 1 to 894). A group of one digit is not made: the value is too short.
# - Number of the INAMI nomenclature of Belgium: six digits ("les codes de nomenclature actuels à 6 chiffres",
#   https://www.inami.fgov.be/fr/nomenclature/reforme-de-la-nomenclature-des-prestations-medicales). Its ranges were not read. Its names
#   say "nomenclature": the bare word "INAMI" is a field label of the number of a care provider (be_inami_riziv, PROFESSIONAL_LICENCE).
# No source was found for a billing code of the other eight country keys (CA, QC, MX, AR, CO, AT, PT, BR): their bills hold no such code.
CODE_SYSTEMS = _known("lab_or_billing_code", {
    "LOINC, 3 to 5 digits + hyphen + check digit": (("LOINC",), _loinc),
    "ATC, 7 characters": (("ATC",), _atc),
    "US MS-DRG, 3 digits": (("MS-DRG", "DRG"), lambda rng: f"{rng.randint(1, 989):03d}"),
    "DE G-DRG, letter + 2 digits + letter": (("DRG", "G-DRG"), lambda rng: f"{rng.choice(LETTERS)}{rng.randint(1, 79):02d}{rng.choice('ABCDEFGHIZ')}"),
    "FR GHM, 6 characters": (("GHM",), lambda rng: f"{rng.randint(1, 28):02d}{rng.choice('CKMZ')}{rng.randint(1, 30):02d}{rng.choice('1234ABCDJTZ')}"),
    "DE EBM, 5 digits": (("GOP", "EBM"), lambda rng: f"{rng.randint(1, 40):02d}{rng.randint(0, 999):03d}"),
    "CH TARMED, 2 digits + dot + 4 digits": (("TARMED",), lambda rng: f"{rng.randint(0, 39):02d}.{rng.randint(1, 999):03d}0"),
    "GB HRG, 2 letters + 2 digits + letter": (("HRG",), lambda rng: f"{rng.choice(LETTERS)}{rng.choice(LETTERS)}{rng.randint(1, 99):02d}{rng.choice(LETTERS)}"),
    "IE, AU Australian Refined DRG, letter + 2 digits + letter": (("AR-DRG", "DRG"), _ar_drg),
    "IT DRG, 3 digits": (("DRG",), lambda rng: f"{rng.randint(1, 579):03d}"),
    "ES APR-GRD, up to 3 digits": (("GRD", "APR-GRD"), lambda rng: str(rng.randint(10, 894))),
    "BE INAMI nomenclature number, 6 digits": (("nomenclature INAMI", "nomenclature"), lambda rng: str(rng.randint(100000, 999999))),
})
# lang -> the phrases of a code behind the name of its system ({n}): the name is the cue and stands in the same line as the code
CODE_PHRASES = {
    "en": ("<{n}> [{v}]", "<{n}> code [{v}]", "the <{n}> code [{v}]"), "fr": ("<{n}> [{v}]", "code <{n}> [{v}]", "le code <{n}> [{v}]"),
    "es": ("<{n}> [{v}]", "código <{n}> [{v}]", "el código <{n}> [{v}]"), "de": ("<{n}> [{v}]", "<{n}>-Code [{v}]", "der <{n}>-Code [{v}]"),
    "it": ("<{n}> [{v}]", "codice <{n}> [{v}]", "il codice <{n}> [{v}]"), "pt": ("<{n}> [{v}]", "código <{n}> [{v}]", "o código <{n}> [{v}]"),
}


@maker("lab_or_billing_code", serves=_home)
def lab_or_billing_code(rng: random.Random, context: Context) -> Made:
    """A code of a laboratory, drug or billing system in the record of a person, behind the name of its system (change M01): the name is the
    field label, or the cue in the same line. The system is one that the document type writes (FORMAT_DOCUMENTS); a bill of a country
    without a billing system in the taxonomy (8 of the 19 country keys) holds no such code (Unfit)."""
    way = Way(rng, context, "lab_or_billing_code")
    description = _pick(way, "lab_or_billing_code", context, CODE_SYSTEMS)
    names, code_of = CODE_SYSTEMS[description]
    carriers = {common.ENGLISH: (names, ()), context.lang: (names, CODE_PHRASES[context.lang])}  # the names of a system are the same in English
    return _carried(way, context, "lab_or_billing_code", carriers, description, code_of(rng), n=way.pick(names))


# An rsID is 'rs' and the number of the variant in dbSNP (https://www.ncbi.nlm.nih.gov/snp/docs/RefSNP_about/: rs334, rs328). The APOE
# gene has the alleles ε2, ε3 and ε4, and a genotype is two of them with a slash (https://en.wikipedia.org/wiki/Apolipoprotein_E). Both
# read on 2026-11-26; the forms 'e3/e4' and 'E3/E4' of a report without Greek letters are from memory.
ALLELES = "ACGT"
APOE_SIGNS = ("ε", "e", "E")
GENOTYPE_CARRIERS: Carriers = {
    "en": (("Genotype", "SNP genotype", "Variant"), ("<genotype> [{v}]", "with the <genotype> [{v}]", "the <variant> [{v}]")),
    "fr": (("Génotype", "Génotype SNP", "Variant"), ("de <génotype> [{v}]", "avec le <génotype> [{v}]", "le <variant> [{v}]")),
    "es": (("Genotipo", "Genotipo SNP", "Variante"), ("de <genotipo> [{v}]", "con el <genotipo> [{v}]", "la <variante> [{v}]")),
    "de": (("Genotyp", "SNP-Genotyp", "Variante"), ("mit dem <Genotyp> [{v}]", "<Genotyp> [{v}]", "die <Variante> [{v}]")),
    "it": (("Genotipo", "Genotipo SNP", "Variante"), ("di <genotipo> [{v}]", "con il <genotipo> [{v}]", "la <variante> [{v}]")),
    "pt": (("Genótipo", "Genótipo SNP", "Variante"), ("de <genótipo> [{v}]", "com o <genótipo> [{v}]", "a <variante> [{v}]")),
}


def _rsid(rng: random.Random) -> str:
    return f"rs{rng.choice('123456789')}{common.random_digits(rng, rng.randint(2, 8))}"


def _apoe(rng: random.Random) -> str:
    sign, (first, second) = rng.choice(APOE_SIGNS), sorted(rng.choices("234", k=2))
    return f"APOE {sign}{first}/{sign}{second}"


GENOTYPES = _known("genotype_or_rsid", {
    "rsID with the two alleles": lambda rng: f"{_rsid(rng)} {rng.choice(ALLELES)}/{rng.choice(ALLELES)}",
    "rsID with the genotype in brackets": lambda rng: f"{_rsid(rng)}({rng.choice(ALLELES)};{rng.choice(ALLELES)})",
    "APOE genotype": _apoe,
})


@maker("genotype_or_rsid", serves=_home)
def genotype_or_rsid(rng: random.Random, context: Context) -> Made:
    """The genotype of the person at one named variant (change S02): the variant and the two alleles are one value."""
    way = Way(rng, context, "genotype_or_rsid")
    description = _pick(way, "genotype_or_rsid", context, GENOTYPES)
    return _carried(way, context, "genotype_or_rsid", GENOTYPE_CARRIERS, description, GENOTYPES[description](rng))


# gene -> its star alleles that a pharmacogenetic report names. A genotype is the gene and two star alleles with a slash ('CYP2C19 *1/*2',
# 'CYP2D6 *1/*41': https://en.wikipedia.org/wiki/Pharmacogenomics, read on 2026-11-26). The alleles of each gene are from memory (the
# catalogue is pharmvar.org).
STAR_ALLELES = {
    "CYP2D6": ("*1", "*2", "*3", "*4", "*5", "*6", "*9", "*10", "*17", "*41"), "CYP2C19": ("*1", "*2", "*3", "*17"), "CYP2C9": ("*1", "*2", "*3"),
    "CYP3A5": ("*1", "*3"), "TPMT": ("*1", "*2", "*3A", "*3C"), "DPYD": ("*1", "*2A"), "UGT1A1": ("*1", "*28", "*6"), "SLCO1B1": ("*1", "*5", "*15"),
    "NUDT15": ("*1", "*3"),
}
# gene -> alleles that exist, in two fields (allele group : protein). Structure of the name (HLA- gene * field : field):
# https://hla.alleles.org/pages/nomenclature/naming_alleles. Every allele of this table stands in the list of P groups of the IPD-IMGT/HLA
# database, release 3.66.0 (https://raw.githubusercontent.com/ANHIG/IMGTHLA/Latest/wmda/hla_nom_p.txt), checked by script on 2026-11-26.
# The choice of frequent alleles is from memory.
HLA_ALLELES = {
    "A": ("01:01", "02:01", "02:05", "02:06", "03:01", "11:01", "23:01", "24:02", "25:01", "26:01", "29:02", "30:01", "30:02", "31:01", "32:01", "33:01", "33:03",
          "68:01", "68:02"),
    "B": ("07:02", "08:01", "13:02", "14:02", "15:01", "15:02", "18:01", "27:05", "35:01", "35:03", "38:01", "39:01", "40:01", "40:02", "44:02", "44:03", "49:01",
          "50:01", "51:01", "52:01", "53:01", "55:01", "57:01", "58:01"),
    "C": ("01:02", "02:02", "03:03", "03:04", "04:01", "05:01", "06:02", "07:01", "07:02", "08:02", "12:03", "14:02", "15:02", "16:01"),
    "DRB1": ("01:01", "03:01", "04:01", "04:04", "07:01", "08:01", "09:01", "11:01", "11:04", "12:01", "13:01", "13:02", "14:01", "15:01", "16:01"),
    "DQB1": ("02:01", "02:02", "03:01", "03:02", "03:03", "04:02", "05:01", "05:02", "05:03", "06:02", "06:03", "06:04"),
    "DQA1": ("01:01", "01:02", "01:03", "02:01", "03:01", "05:01", "05:05"),
}
PHARMACOGENETIC_CARRIERS: Carriers = {
    "en": (("Pharmacogenetic genotype", "Genotype", "PGx result"), ("<genotype> [{v}]", "the <pharmacogenetic> result [{v}]", "<genotyped> as [{v}]")),
    "fr": (("Génotype pharmacogénétique", "Génotype", "Résultat pharmacogénétique"),
           ("de <génotype> [{v}]", "le résultat <pharmacogénétique> [{v}]", "au <génotypage> [{v}]")),
    "es": (("Genotipo farmacogenético", "Genotipo", "Resultado farmacogenético"), ("de <genotipo> [{v}]", "el resultado <farmacogenético> [{v}]", "<genotipado> como [{v}]")),
    "de": (("Pharmakogenetischer Genotyp", "Genotyp", "Pharmakogenetik"), ("<Genotyp> [{v}]", "der <pharmakogenetische> Befund [{v}]", "<Genotypisierung> mit [{v}]")),
    "it": (("Genotipo farmacogenetico", "Genotipo", "Risultato farmacogenetico"), ("di <genotipo> [{v}]", "il risultato <farmacogenetico> [{v}]", "alla <genotipizzazione> [{v}]")),
    "pt": (("Genótipo farmacogenético", "Genótipo", "Resultado farmacogenético"), ("de <genótipo> [{v}]", "o resultado <farmacogenético> [{v}]", "na <genotipagem> [{v}]")),
}
HLA_CARRIERS: Carriers = {
    "en": (("HLA typing", "HLA type", "HLA"), ("<HLA typing> [{v}]", "the <HLA type> [{v}]", "<typed> as [{v}]")),
    "fr": (("Typage HLA", "Type HLA", "HLA"), ("<typage HLA> [{v}]", "le <type HLA> [{v}]", "de <groupe HLA> [{v}]")),
    "es": (("Tipaje HLA", "Tipo HLA", "HLA"), ("<tipaje HLA> [{v}]", "el <tipo HLA> [{v}]", "con <tipificación HLA> [{v}]")),
    "de": (("HLA-Typisierung", "HLA-Typ", "HLA"), ("<HLA-Typisierung> [{v}]", "der <HLA-Typ> [{v}]", "<typisiert> als [{v}]")),
    "it": (("Tipizzazione HLA", "Tipo HLA", "HLA"), ("<tipizzazione HLA> [{v}]", "il <tipo HLA> [{v}]", "con <tipizzazione HLA> [{v}]")),
    "pt": (("Tipagem HLA", "Tipo HLA", "HLA"), ("<tipagem HLA> [{v}]", "o <tipo HLA> [{v}]", "com <tipagem HLA> [{v}]")),
}


def _star_alleles(rng: random.Random) -> str:
    gene = rng.choice(tuple(STAR_ALLELES))
    return f"{gene} {rng.choice(STAR_ALLELES[gene])}/{rng.choice(STAR_ALLELES[gene])}"


def _hla_allele(rng: random.Random) -> str:
    gene = rng.choice(tuple(HLA_ALLELES))
    return f"HLA-{gene}*{rng.choice(HLA_ALLELES[gene])}"


PHARMACOGENETIC_TYPES = _known("pharmacogenetic_or_hla_type", {
    "star alleles of a drug gene": (PHARMACOGENETIC_CARRIERS, _star_alleles),
    "HLA allele": (HLA_CARRIERS, _hla_allele),
})


@maker("pharmacogenetic_or_hla_type", serves=_home)
def pharmacogenetic_or_hla_type(rng: random.Random, context: Context) -> Made:
    """The star alleles of a drug gene or an HLA allele of the person (change S02). The gene is inside the value."""
    way = Way(rng, context, "pharmacogenetic_or_hla_type")
    description = _pick(way, "pharmacogenetic_or_hla_type", context, PHARMACOGENETIC_TYPES)
    carriers, value_of = PHARMACOGENETIC_TYPES[description]
    return _carried(way, context, "pharmacogenetic_or_hla_type", carriers, description, value_of(rng))


VARIANT_LINE_CARRIERS: Carriers = {
    "en": (("VCF line", "Variant call", "VCF record"), ("the <VCF line> [{v}]", "the <variant call> [{v}]", "this <VCF record> [{v}]")),
    "fr": (("Ligne VCF", "Appel de variant", "Enregistrement VCF"), ("la <ligne VCF> [{v}]", "l'<appel de variant> [{v}]", "cet <enregistrement VCF> [{v}]")),
    "es": (("Línea VCF", "Llamada de variante", "Registro VCF"), ("la <línea VCF> [{v}]", "la <llamada de variante> [{v}]", "este <registro VCF> [{v}]")),
    "de": (("VCF-Zeile", "Variantenaufruf", "VCF-Eintrag"), ("die <VCF-Zeile> [{v}]", "der <Variantenaufruf> [{v}]", "dieser <VCF-Eintrag> [{v}]")),
    "it": (("Riga VCF", "Chiamata di variante", "Record VCF"), ("la <riga VCF> [{v}]", "la <chiamata di variante> [{v}]", "questo <record VCF> [{v}]")),
    "pt": (("Linha VCF", "Chamada de variante", "Registo VCF"), ("a <linha VCF> [{v}]", "a <chamada de variante> [{v}]", "este <registo VCF> [{v}]")),
}
VARIANT_LINE = "one VCF data line, the fields with a tab between them"
# chromosome -> its length in bases in the reference assembly GRCh38 (https://www.ncbi.nlm.nih.gov/grc/human/data?asm=GRCh38, read on
# 2026-11-26): a position lies on its chromosome. The fields of a data line and the genotype with '/' or '|':
# https://en.wikipedia.org/wiki/Variant_Call_Format (the specification is samtools.github.io/hts-specs/VCFv4.3.pdf).
CHROMOSOME_LENGTHS = {
    "1": 248_956_422, "2": 242_193_529, "3": 198_295_559, "4": 190_214_555, "5": 181_538_259, "6": 170_805_979, "7": 159_345_973, "8": 145_138_636,
    "9": 138_394_717, "10": 133_797_422, "11": 135_086_622, "12": 133_275_309, "13": 114_364_328, "14": 107_043_718, "15": 101_991_189, "16": 90_338_345,
    "17": 83_257_441, "18": 80_373_285, "19": 58_617_616, "20": 64_444_167, "21": 46_709_983, "22": 50_818_468, "X": 156_040_895,
}
VARIANT_MARGIN = 10_000  # bases at each end of a chromosome where no variant is placed


def _variant_line(rng: random.Random) -> str:
    """One data line of a VCF file of one sample: chromosome, position, id, reference and alternate allele, quality, filter, info, format and
    the genotype of the sample, with a tab between the fields."""
    reference = rng.choice(ALLELES)
    alternate = rng.choice([allele for allele in ALLELES if allele != reference]) + rng.choice(("", "", "", rng.choice(ALLELES)))
    depth, chromosome = rng.randint(12, 180), rng.choice(tuple(CHROMOSOME_LENGTHS))
    position = rng.randint(VARIANT_MARGIN, CHROMOSOME_LENGTHS[chromosome] - VARIANT_MARGIN)
    fields = (f"{rng.choice(('chr', ''))}{chromosome}", str(position), rng.choice((_rsid(rng), _rsid(rng), ".")), reference, alternate,
              str(rng.randint(30, 3000)), "PASS", f"DP={depth}", "GT:DP", f"{rng.choice(('0/1', '0/1', '1/1', '0|1'))}:{depth}")
    return "\t".join(fields)


@maker("raw_sequence_or_variant_file_line", serves=_home)
def raw_sequence_or_variant_file_line(rng: random.Random, context: Context) -> Made:
    """One data line of the variant file of the person (change S02), as one value. Code puts it into the document: a writer does not copy
    the tabs."""
    way = Way(rng, context, "raw_sequence_or_variant_file_line")
    description = _pick(way, "raw_sequence_or_variant_file_line", context, (VARIANT_LINE,))
    return replace(_carried(way, context, "raw_sequence_or_variant_file_line", VARIANT_LINE_CARRIERS, description, _variant_line(rng)), insert=True)


@dataclass(frozen=True)
class Drug:
    doses: tuple[str, ...]  # the usual single doses of an adult, with a point as decimal mark
    times_a_day: tuple[int, ...]
    unit: str = "mg"


# international name -> the usual doses of the drug. The sheet names a drug in the spelling of its language (_drug_stem).
DRUGS = {
    "metformin": Drug(("500", "850", "1000"), (1, 2, 3)), "amoxicillin": Drug(("500", "1000"), (2, 3)), "ibuprofen": Drug(("200", "400", "600"), (1, 2, 3)),
    "paracetamol": Drug(("500", "1000"), (3, 4)), "atorvastatin": Drug(("10", "20", "40", "80"), (1,)), "ramipril": Drug(("2.5", "5", "10"), (1,)),
    "amlodipine": Drug(("5", "10"), (1,)), "omeprazole": Drug(("20", "40"), (1, 2)), "sertraline": Drug(("50", "100"), (1,)),
    "bisoprolol": Drug(("2.5", "5", "10"), (1,)), "simvastatin": Drug(("10", "20", "40"), (1,)), "pantoprazole": Drug(("20", "40"), (1, 2)),
    "esomeprazole": Drug(("20", "40"), (1,)), "lansoprazole": Drug(("15", "30"), (1,)), "metoprolol": Drug(("50", "100"), (1, 2)),
    "atenolol": Drug(("25", "50", "100"), (1,)), "lisinopril": Drug(("5", "10", "20"), (1,)), "enalapril": Drug(("5", "10", "20"), (1, 2)),
    "losartan": Drug(("50", "100"), (1,)), "candesartan": Drug(("8", "16", "32"), (1,)), "valsartan": Drug(("80", "160"), (1,)),
    "furosemide": Drug(("20", "40"), (1, 2)), "clopidogrel": Drug(("75",), (1,)), "naproxen": Drug(("250", "500"), (2,)),
    "diclofenac": Drug(("50", "75"), (2, 3)), "tramadol": Drug(("50", "100"), (2, 3)), "metamizol": Drug(("500", "1000"), (3, 4)),
    "azithromycin": Drug(("250", "500"), (1,)), "ciprofloxacin": Drug(("250", "500"), (2,)), "doxycycline": Drug(("100",), (1, 2)),
    "fluoxetine": Drug(("20", "40"), (1,)), "citalopram": Drug(("10", "20", "40"), (1,)), "escitalopram": Drug(("5", "10", "20"), (1,)),
    "paroxetine": Drug(("20", "40"), (1,)), "venlafaxine": Drug(("75", "150"), (1, 2)), "mirtazapine": Drug(("15", "30", "45"), (1,)),
    "amitriptyline": Drug(("10", "25", "50"), (1,)), "quetiapine": Drug(("25", "100", "200", "300"), (1, 2)), "olanzapine": Drug(("5", "10"), (1,)),
    "lamotrigine": Drug(("25", "50", "100", "200"), (1, 2)), "levetiracetam": Drug(("500", "1000"), (2,)), "carbamazepine": Drug(("200", "400"), (2,)),
    "gabapentin": Drug(("300", "400", "600"), (3,)), "pregabalin": Drug(("75", "150"), (2,)), "levothyroxine": Drug(("25", "50", "75", "100"), (1,), "µg"),
    "prednisone": Drug(("5", "10", "20"), (1,)), "prednisolone": Drug(("5", "10", "20"), (1,)), "apixaban": Drug(("2.5", "5"), (2,)),
    "rivaroxaban": Drug(("10", "15", "20"), (1,)), "allopurinol": Drug(("100", "300"), (1,)), "zolpidem": Drug(("5", "10"), (1,)),
    "carvedilol": Drug(("6.25", "12.5", "25"), (2,)), "montelukast": Drug(("10",), (1,)), "empagliflozin": Drug(("10", "25"), (1,)),
}
BRAZILIAN_SPELLINGS = {"anlodipina": "amlodipine", "sinvastatina": "simvastatin"}  # names whose stem differs from the international name
# The drugs that this module names itself, when the sheet names no drug: international name -> lang -> the name in that language.
DRUG_NAMES = {
    "metformin": _by_language("metformin", "metformine", "metformina", "Metformin", "metformina", "metformina"),
    "amoxicillin": _by_language("amoxicillin", "amoxicilline", "amoxicilina", "Amoxicillin", "amoxicillina", "amoxicilina"),
    "ibuprofen": _by_language("ibuprofen", "ibuprofène", "ibuprofeno", "Ibuprofen", "ibuprofene", "ibuprofeno"),
    "paracetamol": _by_language("paracetamol", "paracétamol", "paracetamol", "Paracetamol", "paracetamolo", "paracetamol"),
    "atorvastatin": _by_language("atorvastatin", "atorvastatine", "atorvastatina", "Atorvastatin", "atorvastatina", "atorvastatina"),
    "ramipril": _same("ramipril") | {"de": "Ramipril"},
    "amlodipine": _by_language("amlodipine", "amlodipine", "amlodipino", "Amlodipin", "amlodipina", "amlodipina"),
    "omeprazole": _by_language("omeprazole", "oméprazole", "omeprazol", "Omeprazol", "omeprazolo", "omeprazol"),
    "sertraline": _by_language("sertraline", "sertraline", "sertralina", "Sertralin", "sertralina", "sertralina"),
    "bisoprolol": _by_language("bisoprolol", "bisoprolol", "bisoprolol", "Bisoprolol", "bisoprololo", "bisoprolol"),
}


def _drug_stem(name: str) -> str:
    """What the name of a drug has in common in the six languages: "amoxicilline", "Amoxicillin" and "amoxicilina" give
    "amoxicilin", "lévothyroxine" and "levotiroxina" give "levotiroxin"."""
    text = ascii_lower(name).replace("th", "t").replace("ph", "f").replace("y", "i")
    return re.sub(r"(um|[aeo])$", "", re.sub(r"(.)\1", r"\1", text))


DRUG_OF_STEM = {_drug_stem(name): DRUGS[name] for name in DRUGS} | {_drug_stem(spelling): DRUGS[name] for spelling, name in BRAZILIAN_SPELLINGS.items()}


def has_known_dose(name: str) -> bool:
    """True if this module knows the usual doses of a drug: its dose can be written without its name ("850 mg twice daily")."""
    return _drug_stem(name) in DRUG_OF_STEM


# lang -> times a day -> phrasings
FREQUENCIES = {
    "en": {1: ("once daily", "once a day", "every morning", "at night"), 2: ("twice daily", "twice a day", "every 12 hours"),
           3: ("three times a day", "three times daily", "every 8 hours"), 4: ("four times a day", "every 6 hours")},
    "fr": {1: ("une fois par jour", "1 fois par jour", "le matin", "le soir"), 2: ("deux fois par jour", "2 fois par jour", "matin et soir"),
           3: ("trois fois par jour", "3 fois par jour", "toutes les 8 heures"), 4: ("quatre fois par jour", "toutes les 6 heures")},
    "es": {1: ("una vez al día", "1 vez al día", "cada 24 horas", "por la noche"), 2: ("dos veces al día", "cada 12 horas"),
           3: ("tres veces al día", "cada 8 horas"), 4: ("cuatro veces al día", "cada 6 horas")},
    "de": {1: ("einmal täglich", "1x täglich", "morgens", "abends"), 2: ("zweimal täglich", "2x täglich", "morgens und abends"),
           3: ("dreimal täglich", "3x täglich", "alle 8 Stunden"), 4: ("viermal täglich", "alle 6 Stunden")},
    "it": {1: ("una volta al giorno", "1 volta al giorno", "la sera", "al mattino"), 2: ("due volte al giorno", "ogni 12 ore"),
           3: ("tre volte al giorno", "ogni 8 ore"), 4: ("quattro volte al giorno", "ogni 6 ore")},
    "pt": {1: ("uma vez por dia", "1 vez ao dia", "à noite", "de manhã"), 2: ("duas vezes por dia", "de 12 em 12 horas"),
           3: ("três vezes por dia", "de 8 em 8 horas"), 4: ("quatro vezes por dia", "de 6 em 6 horas")},
}
SHORTHANDS = {
    "en": {1: ("QD", "OD", "daily", "QHS"), 2: ("BID", "BD"), 3: ("TID", "TDS"), 4: ("QID", "QDS")},
    "fr": {1: ("x1/j", "1x/j"), 2: ("x2/j", "2x/j"), 3: ("x3/j", "3x/j"), 4: ("x4/j", "4x/j")},
    "es": {1: ("c/24h", "cada 24h"), 2: ("c/12h", "cada 12h"), 3: ("c/8h", "cada 8h"), 4: ("c/6h", "cada 6h")},
    "de": {1: ("1x tgl.", "1-0-0"), 2: ("2x tgl.", "1-0-1"), 3: ("3x tgl.", "1-1-1"), 4: ("4x tgl.", "1-1-1-1")},
    "it": {1: ("x1/die", "1 volta/die"), 2: ("x2/die", "2 volte/die"), 3: ("x3/die", "3 volte/die"), 4: ("x4/die", "4 volte/die")},
    "pt": {1: ("1x/dia", "24/24h"), 2: ("2x/dia", "12/12h"), 3: ("3x/dia", "8/8h"), 4: ("4x/dia", "6/6h")},
}
# times a day -> the German intake scheme morning-noon-evening(-night)
INTAKE_SCHEMES = {1: ("1-0-0", "0-0-1", "0-0-0-1"), 2: ("1-0-1", "1-0-1-0"), 3: ("1-1-1", "1-1-1-0"), 4: ("1-1-1-1",)}
UNKNOWN_DRUG_TIMES = (1, 1, 2, 3)  # times a day of a drug whose usual dose this module does not know
MICROGRAM_UNITS = {"en": ("mcg", "micrograms", "µg")}  # the other languages write µg
DRUG_CARRIERS: Carriers = {
    "en": (("Medication", "Rx", "Current medication"), ("<takes> [{v}]", "is <on> [{v}]", "was <prescribed> [{v}]")),
    "fr": (("Traitement", "Médicament"), ("<prend> [{v}]", "est <sous> [{v}]", "<traité{e}> par [{v}]")),
    "es": (("Tratamiento", "Medicación"), ("<toma> [{v}]", "en <tratamiento> con [{v}]")),
    "de": (("Medikation", "Medikament"), ("<nimmt> [{v}]", "<erhält> [{v}]", "<eingestellt> auf [{v}]")),
    "it": (("Terapia", "Farmaco"), ("<assume> [{v}]", "in <terapia> con [{v}]")),
    "pt": (("Medicação", "Tratamento"), ("<toma> [{v}]", "em <tratamento> com [{v}]")),
}
DOSE_CARRIERS: Carriers = {
    "en": ((), ("at a <dose> of [{v}]", "<dosed> at [{v}]", "to <take> [{v}]")),
    "fr": ((), ("à <raison> de [{v}]", "à la <dose> de [{v}]", "à <prendre> [{v}]")),
    "es": ((), ("a <dosis> de [{v}]", "con una <pauta> de [{v}]")),
    "de": ((), ("in der <Dosierung> [{v}]", "nach dem <Schema> [{v}]")),
    "it": ((), ("alla <dose> di [{v}]", "con <posologia> [{v}]")),
    "pt": ((), ("na <dose> de [{v}]", "com a <posologia> de [{v}]")),
}
Dosed = tuple[str, str]  # the value, and the cue word inside it ("" for a value without one)


def _amount(rng: random.Random, context: Context, drug: Drug) -> str:
    """A usual single dose of the drug with its unit: grams for a full gram, the decimal mark of the country."""
    dose = rng.choice(drug.doses)
    if drug.unit == "µg":
        return f"{dose} {rng.choice(MICROGRAM_UNITS.get(context.lang, ('µg',)))}"
    if dose == "1000" and rng.random() < 0.5:
        return "1 g"
    return f"{dose.replace('.', _decimal_mark(context.country))} {drug.unit}"


def _drug_and_dose(rng: random.Random, context: Context, name: str, drug: Drug | None, times: int) -> Dosed:
    """The drug with its dose and how often it is taken. A drug without a known dose keeps the frequency alone."""
    frequency = rng.choice(FREQUENCIES[context.lang][times])
    return " ".join((name, *((_amount(rng, context, drug),) if drug else ()), frequency)), frequency


def _dose_and_frequency(rng: random.Random, context: Context, name: str, drug: Drug, times: int) -> Dosed:
    frequency = rng.choice(FREQUENCIES[context.lang][times])
    return f"{_amount(rng, context, drug)} {frequency}", frequency


def _intake_scheme(rng: random.Random, context: Context, name: str, drug: Drug | None, times: int) -> Dosed:
    return rng.choice(INTAKE_SCHEMES[times]), ""


def _dose_shorthand(rng: random.Random, context: Context, name: str, drug: Drug, times: int) -> Dosed:
    shorthand = rng.choice(SHORTHANDS[context.lang][times])
    return f"{_amount(rng, context, drug)} {shorthand}", shorthand


# format -> (the value, its carriers). A value with the drug has field labels of its own.
DOSES = _known("medication_dose", {
    "with the drug": (_drug_and_dose, DRUG_CARRIERS), "fr": (_dose_and_frequency, DOSE_CARRIERS), "de": (_intake_scheme, DOSE_CARRIERS),
    "shorthand": (_dose_shorthand, DOSE_CARRIERS),
})
UNIT_FREE_DOSES = ("with the drug", "de")  # the formats that need no amount: for a drug whose usual dose this module does not know
DOSE_WITH_DRUG = "with the drug"  # the format whose value names the drug


ADULT_DOSE_AGE = 12  # package leaflets give the adult dose from about this age


@maker("medication_dose", serves=_home, after=tuple(common.CONDITION_FIELDS))
def medication_dose(rng: random.Random, context: Context) -> Made:
    """A dose of the medication that the sheet names, else of a common drug that fits the other health values of the person on the sheet
    (common.of_the_patient): a usual dose of that drug, and how often it is taken. The sheet can name a drug whose usual dose this module does
    not know, or a class of drugs (statins, inhalers): the value is then how often it is taken, with no amount. On a field or cell layout
    one record names the drug once: the dose alone beside the field of the drug (Unfit when the dose of that drug is not known), else the
    dose with the drug."""
    name = _sheet_piece(context, ("medication_name",), "MEDICATION")
    if name is None:
        fits = common.of_the_patient("medication_name", context)
        fitting = [international for international in DRUG_NAMES
                   if fits(DRUG_NAMES[international][context.lang]) and common.drug_of_country(DRUG_NAMES[international][context.lang], context.country)]
        if not fitting:
            raise Unfit("medication_dose: no drug of the table fits the age, the sex and the other health values of the person")
        international = rng.choice(fitting)
        name, drug = DRUG_NAMES[international][context.lang], DRUGS[international]
    else:
        drug = DRUG_OF_STEM.get(_drug_stem(name))
    if common.age_in_years(context) < ADULT_DOSE_AGE:
        raise Unfit(f"medication_dose: the doses of the table are doses of adults, and the person is under {ADULT_DOSE_AGE} years old")
    usable = tuple(DOSES) if drug else UNIT_FREE_DOSES
    if context.field or context.cell:
        # one record names the drug once (sheet reading of round 4: "Current medications: salbutamol" beside "Medication: salbutamol every
        # 12 hours" on a prescription; 21 of 26 forms and files with a dose named the drug twice): beside the field of the drug the dose
        # alone, and without that field the dose with the drug
        on_sheet = "medication_name" in context.values
        usable = tuple(description for description in usable if (description == DOSE_WITH_DRUG) != on_sheet)
        if not set(usable) & set(common.descriptions("medication_dose", context.country, context.lang)):
            raise Unfit("medication_dose: the record names the drug in its own field, and this module knows no dose of the drug to write without its name")
    way = Way(rng, context, "medication_dose")
    description = _pick(way, "medication_dose", context, usable)
    value_of, carriers = DOSES[description]
    value, cue = value_of(rng, context, name, drug, rng.choice(drug.times_a_day if drug else UNKNOWN_DRUG_TIMES))
    return _carried(way, context, "medication_dose", carriers, description, value, cue=cue)


# ---------------------------------------------------------------------------------------------- EDUCATION

GRADE_CARRIERS: Carriers = {
    "en": ((), ("with a <grade> of [{v}]", "was <graded> [{v}]", "a final <mark> of [{v}]")),
    "fr": ((), ("avec une <moyenne> de [{v}]", "une <note> de [{v}]")),
    "de": ((), ("mit der <Note> [{v}]", "mit der <Gesamtnote> [{v}]")),
    "it": ((), ("con il <voto> di [{v}]", "con <votazione> [{v}]")),
}
GPA_CARRIERS: Carriers = {"en": (("GPA", "Cumulative GPA", "Grade point average"), ("a <GPA> of [{v}]", "with a [{v}] <GPA>"))}
GERMAN_GRADES = ("1,0", "1,3", "1,7", "2,0", "2,3", "2,7", "3,0", "3,3", "3,7", "4,0", "5,0", "1", "2", "3", "4", "2+", "3-", "1-", "2-", "3+")
BRITISH_GRADES = ("A*", "A", "B", "C", "D", "E", "9", "8", "7", "6", "5", "4", "First", "2:1", "2:2", "Third")


# An Italian scale -> (the lowest pass mark or the lowest mark, the mark with honours or none, the weight of the scale)
ITALIAN_SCALES = {"30": (18, "30 e lode", 3), "100": (60, "", 1), "110": (66, "110 e lode", 2), "10": (4, "", 1)}
HONOURS_SHARE = 0.15  # of the Italian marks on a scale with honours


def _french_grade(way: Way) -> str:
    """A mark out of 20 with zero, one or two decimals."""
    return f"{_number(way.rng, 4, 19.75, int(way.pick(('0', '1', '2'), (1, 2, 1))), ',')}/20"


def _german_grade(way: Way) -> str:
    """A mark of the scale 1 to 6: a university step, a school mark with a tendency, or an average in tenths."""
    return way.rng.choice(GERMAN_GRADES) if way.pick(("step or school mark", "average"), (0.6, 0.4)) == "step or school mark" else _number(way.rng, 1.0, 4.0, 1, ",")


def _british_grade(way: Way) -> str:
    return way.rng.choice(BRITISH_GRADES)


def _italian_grade(way: Way) -> str:
    """An exam mark out of 30, a school-leaving mark out of 100, a degree mark out of 110 or a school mark out of 10. A column holds one scale."""
    scale = way.pick(tuple(ITALIAN_SCALES), [weight for *_, weight in ITALIAN_SCALES.values()])
    lowest, honours, _ = ITALIAN_SCALES[scale]
    return honours if honours and way.rng.random() < HONOURS_SHARE else f"{way.rng.randint(lowest, int(scale))}/{scale}"


def _grade_point_average(way: Way) -> str:
    average = _number(way.rng, 2.0, 4.0, int(way.pick(("1", "2"), (1, 2))), ".")
    return f"{average}{'/4.0' if way.pick(('average alone', 'out of 4.0'), (2, 1)) == 'out of 4.0' else ''}"


# format (a country) -> (a grade of the national scale, its carriers). A grade point average has field labels of its own.
GRADES = _known("grade_or_mark", {
    "FR": (_french_grade, GRADE_CARRIERS), "DE": (_german_grade, GRADE_CARRIERS), "GB": (_british_grade, GRADE_CARRIERS),
    "IT": (_italian_grade, GRADE_CARRIERS), "US": (_grade_point_average, GPA_CARRIERS),
})


@maker("grade_or_mark", serves=_where("grade_or_mark", GRADES))
def grade_or_mark(rng: random.Random, context: Context) -> Made:
    """A grade of the national scale, in the countries for which the taxonomy lists a scale."""
    way = Way(rng, context, "grade_or_mark")
    description = _pick(way, "grade_or_mark", context, GRADES)
    value_of, carriers = GRADES[description]
    return _carried(way, context, "grade_or_mark", carriers, description, value_of(way))


# ---------------------------------------------------------------------------------------------- INCOME


@dataclass(frozen=True)
class Money:
    thousands: str  # the mark between groups of three digits
    decimal: str
    templates: tuple[str, ...]  # an amount with its currency; "{n}" is the number
    monthly: tuple[int, int]  # the range of a gross monthly salary, in the currency of the country


MONEY = {
    "US": Money(",", ".", ("${n}", "${n}", "USD {n}", "{n} USD"), (2600, 9800)), "GB": Money(",", ".", ("£{n}", "£{n}", "GBP {n}"), (1700, 6200)),
    "IE": Money(",", ".", ("€{n}", "€{n}", "EUR {n}"), (2200, 7000)), "AU": Money(",", ".", ("${n}", "A${n}", "AUD {n}"), (3800, 10500)),
    "CA": Money(",", ".", ("${n}", "CAD {n}", "C${n}"), (3000, 9000)), "FR": Money(" ", ",", ("{n} €", "{n} €", "{n} EUR", "{n} euros"), (1500, 5800)),
    "BE": Money(".", ",", ("{n} €", "€ {n}", "{n} EUR"), (1900, 6200)), "CH_FR": Money("'", ".", ("CHF {n}", "{n} CHF", "Fr. {n}"), (4200, 11500)),
    "QC": Money(" ", ",", ("{n} $", "{n} $", "{n} $ CA"), (2800, 8200)), "ES": Money(".", ",", ("{n} €", "{n} €", "{n} EUR", "{n} euros"), (1200, 4600)),
    "MX": Money(",", ".", ("${n}", "${n} MXN", "{n} pesos"), (8000, 62000)), "AR": Money(".", ",", ("$ {n}", "${n}", "ARS {n}"), (450000, 2800000)),
    "CO": Money(".", ",", ("$ {n}", "${n}", "COP {n}"), (1400000, 9500000)), "DE": Money(".", ",", ("{n} €", "{n} €", "{n} EUR", "EUR {n}"), (2100, 7200)),
    "AT": Money(".", ",", ("€ {n}", "{n} €", "EUR {n}"), (2000, 6800)), "CH_DE": Money("'", ".", ("CHF {n}", "Fr. {n}", "{n} CHF"), (4200, 11500)),
    "IT": Money(".", ",", ("€ {n}", "{n} €", "{n} euro"), (1300, 4800)), "PT": Money(" ", ",", ("{n} €", "{n} EUR", "{n} euros"), (900, 3800)),
    "BR": Money(".", ",", ("R$ {n}", "R$ {n}", "R${n}"), (1600, 14500)),
}
CENTS_BELOW = 100_000  # an amount from here on is written without cents
YEARLY = "yearly"
# country -> share of the salaries that a document gives per year: the English-speaking countries quote a yearly salary, the others a monthly one
YEARLY_SHARE = {"US": 0.6, "GB": 0.6, "IE": 0.6, "AU": 0.6, "CA": 0.6}
YEARLY_SHARE_ELSEWHERE = 0.12
# A monthly and a yearly amount have field labels of their own.
SALARY_CARRIERS: Carriers = {
    "en": (("Gross salary", "Net pay", "Monthly salary"), ("a gross <salary> of [{v}]", "<earns> [{v}] a month", "take-home <pay> of [{v}]")),
    "fr": (("Salaire brut", "Net à payer", "Salaire net"), ("un <salaire> brut de [{v}]", "<gagne> [{v}] par mois", "un <net à payer> de [{v}]")),
    "es": (("Salario bruto", "Sueldo neto", "Líquido a percibir"), ("un <salario> bruto de [{v}]", "<gana> [{v}] al mes", "unos <ingresos> de [{v}] mensuales")),
    "de": (("Bruttogehalt", "Nettolohn", "Auszahlungsbetrag"), ("ein <Bruttogehalt> von [{v}]", "<verdient> [{v}] im Monat", "ein <Nettoeinkommen> von [{v}]")),
    "it": (("Stipendio lordo", "Netto in busta", "Retribuzione netta"), ("uno <stipendio> lordo di [{v}]", "<guadagna> [{v}] al mese", "un <reddito> netto di [{v}] al mese")),
    "pt": (("Salário bruto", "Salário líquido", "Remuneração mensal"), ("um <salário> bruto de [{v}]", "<ganha> [{v}] por mês", "um <rendimento> líquido de [{v}] mensais")),
}
YEARLY_CARRIERS: Carriers = {
    "en": (("Annual salary", "Annual income"), ("<earns> [{v}] a year", "an annual <salary> of [{v}]")),
    "fr": (("Salaire annuel", "Revenu annuel"), ("<gagne> [{v}] par an", "un <salaire> annuel de [{v}]")),
    "es": (("Salario anual", "Ingresos anuales"), ("<gana> [{v}] al año", "un <salario> anual de [{v}]")),
    "de": (("Jahresgehalt", "Jahreseinkommen"), ("<verdient> [{v}] im Jahr", "ein <Jahresgehalt> von [{v}]")),
    "it": (("Reddito annuo", "RAL"), ("<guadagna> [{v}] all'anno", "un <reddito> annuo di [{v}]")),
    "pt": (("Salário anual", "Rendimento anual"), ("<ganha> [{v}] por ano", "um <salário> anual de [{v}]")),
}
_known("salary_or_income", {YEARLY: YEARLY_CARRIERS})
BALANCE_CARRIERS: Carriers = {
    "en": ((), ("<owes> [{v}]", "a <balance> of [{v}]", "<arrears> of [{v}]")),
    "fr": ((), ("<doit> [{v}]", "un <solde> de [{v}]", "une <dette> de [{v}]")),
    "es": ((), ("<debe> [{v}]", "un <saldo> de [{v}]", "una <deuda> de [{v}]")),
    "de": ((), ("<schuldet> [{v}]", "einen <Kontostand> von [{v}]", "eine <Restschuld> von [{v}]")),
    "it": ((), ("<deve> [{v}]", "un <saldo> di [{v}]", "un <debito> di [{v}]")),
    "pt": ((), ("<deve> [{v}]", "um <saldo> de [{v}]", "uma <dívida> de [{v}]")),
}
# lang -> phrases around the name of a score ("{label}"); "{a}" is the English article before it
SCORE_PHRASES = {
    "en": ("{a} <{label}> of [{v}]", "with {a} <{label}> of [{v}]"), "de": ("einem <{label}> von [{v}]", "mit einem <{label}> von [{v}]"),
    "pt": ("um <{label}> de [{v}]", "com um <{label}> de [{v}]"),
}
TAXABLE_INCOME_CARRIERS: Carriers = {
    "en": (("Taxable income", "Adjusted gross income"), ("a <taxable income> of [{v}]", "declared a <taxable income> of [{v}]")),
    "fr": (("Revenu fiscal de référence", "Revenu imposable"), ("un <revenu fiscal de référence> de [{v}]", "un <revenu imposable> de [{v}]")),
    "es": (("Base imponible", "Base liquidable"), ("una <base imponible> de [{v}]", "declaró una <base imponible> de [{v}]")),
    "de": (("Zu versteuerndes Einkommen", "zvE"), ("ein <zu versteuerndes Einkommen> von [{v}]", "bei einem <zu versteuernden Einkommen> von [{v}]")),
    "it": (("Reddito imponibile", "Reddito complessivo"), ("un <reddito imponibile> di [{v}]", "ha dichiarato un <reddito> di [{v}]")),
    "pt": (("Rendimento tributável", "Rendimento anual declarado"), ("um <rendimento tributável> de [{v}]", "declarou um <rendimento> de [{v}]")),
}
TAX_REFUND_CARRIERS: Carriers = {
    "en": (("Tax refund", "Refund due"), ("a <tax refund> of [{v}]", "received a <refund> of [{v}]")),
    "fr": (("Remboursement d'impôt", "Restitution"), ("un <remboursement d'impôt> de [{v}]", "une <restitution d'impôt> de [{v}]")),
    "es": (("Devolución", "Importe a devolver"), ("una <devolución> de [{v}]", "le <devolvieron> [{v}]")),
    "de": (("Steuererstattung", "Erstattungsbetrag"), ("eine <Steuererstattung> von [{v}]", "eine <Erstattung> in Höhe von [{v}]")),
    "it": (("Rimborso fiscale", "Rimborso IRPEF"), ("un <rimborso fiscale> di [{v}]", "un <rimborso> di [{v}]")),
    "pt": (("Reembolso de imposto", "Valor a restituir"), ("um <reembolso de imposto> de [{v}]", "uma <restituição> de [{v}]")),
}
NET_WORTH_CARRIERS: Carriers = {
    "en": (("Net worth", "Total assets"), ("a <net worth> of [{v}]", "<assets> worth [{v}]")),
    "fr": (("Patrimoine net", "Patrimoine"), ("un <patrimoine> net de [{v}]", "un <patrimoine> estimé à [{v}]")),
    "es": (("Patrimonio neto", "Patrimonio"), ("un <patrimonio> neto de [{v}]", "un <patrimonio> de [{v}]")),
    "de": (("Nettovermögen", "Vermögen"), ("ein <Nettovermögen> von [{v}]", "ein <Vermögen> von [{v}]")),
    "it": (("Patrimonio netto", "Patrimonio"), ("un <patrimonio> netto di [{v}]", "un <patrimonio> di [{v}]")),
    "pt": (("Total de bens", "Bens declarados"), ("<bens> no valor de [{v}]", "um total de <bens> de [{v}]")),
}
# the fact -> (carriers, the range of the amount in gross monthly salaries of the country). Each fact has field labels of its own.
TAX_FACTS = {
    "taxable income": (TAXABLE_INCOME_CARRIERS, (9.0, 16.0)), "tax refund": (TAX_REFUND_CARRIERS, (0.05, 1.5)), "net worth": (NET_WORTH_CARRIERS, (5.0, 400.0)),
}
# the fact -> the domains whose documents state it (sheet reading of round 4: a tax refund on the statement of a broker)
TAX_FACT_DOMAINS = {"taxable income": frozenset({"tax", "banking"}), "tax refund": frozenset({"tax"}), "net worth": frozenset({"tax", "banking", "investment"})}
CREDIT_AGE = 18  # the youngest age of a person with a credit score
GROUPED, UNGROUPED = "digits in groups of three", "digits without groups"
WITH_CENTS, WITHOUT_CENTS = "with cents", "without cents"
BALANCE_RANGE = (0.05, 40.0)  # in gross monthly salaries of the country


def _significant(units: int, digits: int) -> int:
    """The amount cut to its first digits: 3487 with two digits is 3400."""
    step = 10 ** max(len(str(units)) - digits, 0)
    return units // step * step


def _money(way: Way, country: str, units: int) -> str:
    """An amount in the number format and with a currency form of the country, with or without group marks and cents (a round amount has
    no odd cents). The groups, the cents and the place of the currency are ways of writing: a first row groups an amount from 10,000 on
    and gives no cents from 100,000 on; a further row of a column follows the first row."""
    money = MONEY[country]
    grouped = way.pick((GROUPED, UNGROUPED), (0.8, 0.2) if units < 10_000 else (1, 0)) == GROUPED
    number = f"{units:,}".replace(",", money.thousands) if grouped else str(units)
    if way.pick((WITH_CENTS, WITHOUT_CENTS), (0.5, 0.5) if units < CENTS_BELOW else (0, 1)) == WITH_CENTS:
        number += money.decimal + ("00" if units % 10 == 0 else f"{way.rng.randint(0, 99):02d}")
    return way.pick(money.templates).format(n=number)


def _earner(entity_id: str, context: Context) -> None:
    """Unfit for a person under 16: such a person has no salary, no tax return and no debt."""
    if common.age_in_years(context) < common.WORKING_AGE:
        raise Unfit(f"{entity_id}: the person is under {common.WORKING_AGE} years old")


def _salary_units(rng: random.Random, country: str) -> int:
    """A gross or net monthly salary of the country, cut to two to four digits."""
    return _significant(rng.randint(*MONEY[country].monthly), rng.choice((2, 3, 4, 4)))


def _scaled_units(rng: random.Random, country: str, low: float, high: float) -> int:
    """An amount between `low` and `high` monthly salaries of the country, with the same chance for every order of size."""
    base = MONEY[country].monthly[0]
    return _significant(max(round(base * low * (high / low) ** rng.random()), 1), rng.choice((2, 3, 4)))


@maker("salary_or_income", serves=_home, after=common.STATUS_READS)
def salary_or_income(rng: random.Random, context: Context) -> Made:
    """A monthly salary of the country in its number format, or twelve to fourteen of them as a yearly salary. Not for a person under 16, and
    not for a person whose employment status on the sheet says that the person has no work."""
    _earner("salary_or_income", context)
    if not common.has_work(context):
        raise Unfit("salary_or_income: the employment status of the person on the sheet says that the person has no work")
    way, monthly = Way(rng, context, "salary_or_income"), _salary_units(rng, context.country)
    if way.takes(YEARLY, YEARLY_SHARE.get(context.country, YEARLY_SHARE_ELSEWHERE)):
        yearly = _significant(monthly * rng.choice((12, 12, 13, 14)), rng.choice((2, 3)))
        return _carried(way, context, "salary_or_income", YEARLY_CARRIERS, YEARLY, _money(way, context.country, yearly))
    return _carried(way, context, "salary_or_income", SALARY_CARRIERS, _phrasing("salary_or_income", context, (YEARLY,)), _money(way, context.country, monthly))


@maker("balance_or_debt", serves=_home)
def balance_or_debt(rng: random.Random, context: Context) -> Made:
    """A balance or a debt in the number format of the country. Not for a person under 16."""
    _earner("balance_or_debt", context)
    way = Way(rng, context, "balance_or_debt")
    value = _money(way, context.country, _scaled_units(rng, context.country, *BALANCE_RANGE))
    return _carried(way, context, "balance_or_debt", BALANCE_CARRIERS, _phrasing("balance_or_debt", context), value)


def _fico(way: Way) -> str:
    return str(round(way.rng.triangular(300, 850, 700)))


def _schufa(way: Way) -> str:
    return f"{_number(way.rng, 70, 99.99, int(way.pick(('1', '2'), (2, 1))), ',')} %"


def _serasa(way: Way) -> str:
    return str(round(way.rng.triangular(0, 1000, 600)))


def _british_score(way: Way) -> str:
    return str(round(way.rng.triangular(0, 999, 800)))


# format (a country) -> (the score in the range of the bureau, the names of the score: its field labels and its cues)
CREDIT_SCORES = _known("credit_score", {
    "US": (_fico, ("FICO score", "FICO", "credit score")), "DE": (_schufa, ("SCHUFA-Score", "SCHUFA-Basisscore", "Bonitätsscore")),
    "BR": (_serasa, ("score Serasa", "Serasa Score", "score de crédito")), "GB": (_british_score, ("credit score", "Experian score", "credit rating")),
})


@maker("credit_score", serves=_where("credit_score", CREDIT_SCORES))
def credit_score(rng: random.Random, context: Context) -> Made:
    """A score in the range of the credit bureau of the country, in the countries for which the taxonomy lists a bureau. Not for a person
    under 18."""
    if common.age_in_years(context) < CREDIT_AGE:
        raise Unfit(f"credit_score: the person is under {CREDIT_AGE} years old")
    way = Way(rng, context, "credit_score")
    description = _pick(way, "credit_score", context, CREDIT_SCORES)
    value_of, names = CREDIT_SCORES[description]
    name = rng.choice(names)
    carriers = {context.lang: (names, SCORE_PHRASES[context.lang])}
    return _carried(way, context, "credit_score", carriers, description, value_of(way), label=name, a="an" if name[0] in "AEIOU" else "a")


@maker("tax_or_asset_fact", serves=_home)
def tax_or_asset_fact(rng: random.Random, context: Context) -> Made:
    """A taxable income, a tax refund or a net worth, in the number format of the country: a fact that the documents of the domain state
    (TAX_FACT_DOMAINS). A column holds one of these facts. Not for a person under 16."""
    _earner("tax_or_asset_fact", context)
    way = Way(rng, context, "tax_or_asset_fact")
    facts = tuple(fact for fact in TAX_FACTS if not context.domain or context.domain in TAX_FACT_DOMAINS[fact])
    if not facts:
        raise Unfit(f"tax_or_asset_fact: a document of the domain {context.domain!r} states no such fact")
    carriers, (low, high) = TAX_FACTS[way.pick(facts)]
    value = _money(way, context.country, _scaled_units(rng, context.country, low, high))
    return _carried(way, context, "tax_or_asset_fact", carriers, _phrasing("tax_or_asset_fact", context), value)


# ---------------------------------------------------------------------------------------------- PHYSICAL_DESCRIPTION

ADULT_HEIGHTS = {"F": (150, 182), "M": (160, 198)}  # centimetres
ADULT_WEIGHTS = {"F": (48, 98), "M": (58, 120)}  # kilograms
# A height and a weight have field labels of their own.
HEIGHT_CARRIERS: Carriers = {
    "en": (("Height", "Ht"), ("is [{v}] <tall>", "a <height> of [{v}]")),
    "fr": (("Taille", "Stature"), ("<mesure> [{v}]", "une <taille> de [{v}]")),
    "es": (("Estatura", "Altura"), ("<mide> [{v}]", "una <estatura> de [{v}]")),
    "de": (("Größe", "Körpergröße"), ("ist [{v}] <groß>", "bei einer <Größe> von [{v}]")),
    "it": (("Altezza", "Statura"), ("è <alt{oa}> [{v}]", "un'<altezza> di [{v}]")),
    "pt": (("Altura", "Estatura"), ("<mede> [{v}]", "uma <altura> de [{v}]")),
}
WEIGHT_CARRIERS: Carriers = {
    "en": (("Weight", "Wt"), ("<weighs> [{v}]", "a <weight> of [{v}]")),
    "fr": (("Poids", "Poids actuel"), ("<pèse> [{v}]", "un <poids> de [{v}]")),
    "es": (("Peso", "Peso actual"), ("<pesa> [{v}]", "un <peso> de [{v}]")),
    "de": (("Gewicht", "Körpergewicht"), ("<wiegt> [{v}]", "ein <Gewicht> von [{v}]")),
    "it": (("Peso", "Peso attuale"), ("<pesa> [{v}]", "un <peso> di [{v}]")),
    "pt": (("Peso", "Peso atual"), ("<pesa> [{v}]", "um <peso> de [{v}]")),
}


def _height_cm(rng: random.Random, context: Context) -> int:
    """A height that fits the age and the sex of the person: about 50 cm at birth, 75 cm at one year, 87 cm at two years."""
    months, (low, high) = _age_months(context), ADULT_HEIGHTS[context.person.sex]
    if months < 12:
        return round(50 + 2.1 * months) + rng.randint(-3, 3)
    if months < 24:
        return 63 + months + rng.randint(-3, 3)
    if months < 18 * 12:
        return min(87 + 6 * (months // 12 - 2) + rng.randint(-6, 6), high)
    return rng.randint(low, high)


def _weight_hectograms(rng: random.Random, context: Context) -> int:
    """A weight in tenths of a kilogram that fits the age and the sex of the person: about 3.4 kg at birth, 10 kg at one year."""
    months, (low, high) = _age_months(context), ADULT_WEIGHTS[context.person.sex]
    if months < 18 * 12:
        typical = 34 + 5.5 * months if months < 12 else 100 + 2 * (months - 12) if months < 24 else 120 + 30 * (months // 12 - 2)
        return round(typical * rng.uniform(0.85, 1.15))
    return rng.randint(low * 10, high * 10)


HEIGHT, WEIGHT = "height", "weight"  # a column holds one of them
FEET_AND_INCHES = ("{feet}'{inches}\"", "{feet} ft {inches} in", "{feet}'{inches}")
INCHES = ("{inches} in", "{inches} inches")  # a child under three feet
POUNDS = ("{pounds} lbs", "{pounds} lb", "{pounds} pounds")
POUNDS_AND_OUNCES = ("{pounds} lbs {ounces} oz", "{pounds} lb {ounces} oz")  # a child under 25 pounds


def _metric_height(way: Way, context: Context, mark: str) -> str:
    """Centimetres or metres. A first row gives a height under one metre in centimetres."""
    centimetres = _height_cm(way.rng, context)
    if way.pick(("cm", "m"), (1, 0) if centimetres < 100 else (0.4, 0.6)) == "cm":
        return f"{centimetres} cm"
    return f"{centimetres // 100}{mark}{centimetres % 100:02d} m"


def _metric_weight(way: Way, context: Context, mark: str) -> str:
    """Kilograms, or kilograms and tenths. A first row gives a weight under 20 kg with its tenths."""
    kilograms, tenth = divmod(_weight_hectograms(way.rng, context), 10)
    tenths = way.pick(("with tenths", "whole kilograms"), (1, 0) if kilograms < 20 else (0.3, 0.7)) == "with tenths"
    return f"{kilograms}{mark}{tenth} kg" if tenths else f"{kilograms} kg"


def _imperial_height(way: Way, context: Context) -> str:
    inches = round(_height_cm(way.rng, context) / 2.54)
    if inches < 36:
        return way.pick(INCHES).format(inches=inches)
    return way.pick(FEET_AND_INCHES, (2, 1, 1)).format(feet=inches // 12, inches=inches % 12)


def _imperial_weight(way: Way, context: Context) -> str:
    pounds, ounces = divmod(round(_weight_hectograms(way.rng, context) * 3.5274), 16)
    if pounds < 25:
        return way.pick(POUNDS_AND_OUNCES).format(pounds=pounds, ounces=ounces)
    return way.pick(POUNDS, (2, 1, 1)).format(pounds=pounds)


def _metric(way: Way, context: Context, mark: str) -> tuple[Carriers, str]:
    """A height or a weight in metric units, with the carriers of its kind."""
    if way.pick((HEIGHT, WEIGHT)) == HEIGHT:
        return HEIGHT_CARRIERS, _metric_height(way, context, mark)
    return WEIGHT_CARRIERS, _metric_weight(way, context, mark)


def _country_metric(way: Way, context: Context) -> tuple[Carriers, str]:
    return _metric(way, context, _decimal_mark(context.country))


def _german_metric(way: Way, context: Context) -> tuple[Carriers, str]:
    return _metric(way, context, ",")


def _imperial(way: Way, context: Context) -> tuple[Carriers, str]:
    if way.pick((HEIGHT, WEIGHT)) == HEIGHT:
        return HEIGHT_CARRIERS, _imperial_height(way, context)
    return WEIGHT_CARRIERS, _imperial_weight(way, context)


def _identity_card_height(way: Way, context: Context) -> tuple[Carriers, str]:
    return HEIGHT_CARRIERS, f"{_height_cm(way.rng, context)} cm"


BODY_SIZES = _known("height_or_weight", {"metric": _country_metric, "de": _german_metric, "US": _imperial, "ID form": _identity_card_height})


@maker("height_or_weight", serves=_home)
def height_or_weight(rng: random.Random, context: Context) -> Made:
    """A height or a weight that fits the age and the sex of the person. An identity document of the US gives feet and inches."""
    way = Way(rng, context, "height_or_weight")
    usable = [description for description in BODY_SIZES if description != "ID form" or context.country != "US"]
    description = _pick(way, "height_or_weight", context, usable)
    carriers, value = BODY_SIZES[description](way, context)
    return _carried(way, context, "height_or_weight", carriers, description, value)
