"""Helpers that two or more maker modules share: field labels, values that a person holds once, the way of writing of a
column, the home address of a person, text without accents, random tokens, groups, check digits, encodings.

A helper is here only if at least two of the maker modules need it. Helpers of one module stay in that module.

Field labels: the label that a form, a column header or a key shows for a value ("Date de naissance", "Steuer-ID",
"N.º de utente"), by entity type, language and country. wide_pools.py builds them once (the list TYPE_LABELS of the pseudo
list "field_labels" in data/synth/pools_wide/lang_<language>.json); the makers only read them. A label names the type, not
one format of it: where the formats of a type are different numbers with names of their own (POD and PDR, track 1 and track
2), or where the strata of a pool type have labels of their own (pronouns, sentences, the levels of a region), the maker of
the type holds the label of each format or stratum.

The way of writing (Way): what a maker chooses about the form of a value inside one format (a date pattern, a separator,
the case), apart from what the value holds. A maker takes each such choice from Way.pick(). Made.style is the list of the
choices. A further row of a column of a record set (Context.column holds its entity type) takes the choices of the first row.

A sheet shows the labels that fit it (labels_for()): not a label with a word of another domain (DOMAIN_WORDS: "Patient name" on a
goods receipt) or of a role that the scene of its document type does not have (SCENE_WORDS: "Kontaktperson" on an energy bill, "Cardholder"
and "Employer name" on a boarding pass, a line of a payslip on an investor questionnaire), not a label of the list that is no label of the
type (NOT_A_LABEL), and every label in the label style of the sheet (Context.label_style). In a key style ("snake", "camel") every key of a sheet has one language (the
lead's decision D18): the keys of the document language (nombre_completo; else a key made from the words of a short label of that
language), or English keys (full_name) as Context.english_keys says. A sheet of another language with English keys takes them from the
list, else from the labels of the same field in English (english_labels, or the list that the maker gives). No key of the other language
is taken: where the lists give none of the right language, labels_for raises Unfit and the sheet does not hold the field.

The home address (Home, home()): every person has one, from generators seeded by the person. Every place value of a person
(the full address, the street line, the line with its unit, the structured address, the postal code, the town, the district
or county, the region or state) is a part of it, so two makers that are called for one person agree. The home holds what
the address is. How its street line is written is a choice of the Way (street_line()); the person owns that choice on a
first row. Where the town of a home lies (Area: its region with code, the regions around it, its county, its quarters) comes
from the record "place_links" of the country file, which wide_pools.py builds for every place of the place pool. A home is
drawn only among the places that have a link.

The organisation of a sheet (sheet_organisation()) and its domain name (organisation_domain()): the e-mail address and the
website of an organisation are made from the name of the organisation that the sheet holds, the same way in every module.
A document of a trade names a firm of that trade (companies_for()): the firms of the country pool whose name shows the trade,
and the invented firms of the record "trade_firms" of the country file (wide_pools.py builds 15 or more per trade).

The date style of a sheet (Context.date_style): numeric_date() writes a full date in digits in it, date_styles_for() gives
the styles of a country with their weights, in_date_style() writes one day in one style.

The facts of one person agree (the lead's decision D21): of_the_patient() tests a health value against the age, the sex and the other
health values of the person (CONDITIONS), has_work() reads the employment status, the legal status and a home for old people of the
sheet, and AGREEMENT_READS names the reads of makers.AFTER that exist only for such an agreement.

A company name that holds the name of its owner is no company of the makers (names_its_owner, the lead's decision D28).
"""

from __future__ import annotations

import dataclasses
import datetime
import functools
import hashlib
import json
import random
import re
import string
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .. import taxonomy
from . import KEY_LABEL, Context, Made, Person, Unfit, labels_in_style, pieces

WIDE_POOLS = Path(__file__).resolve().parents[4] / "data" / "synth" / "pools_wide"
TYPE_LABELS = "type_labels"  # in the record "field_labels" of a language file: entity type id -> country -> labels
ADDRESS_PARTS = "address_parts"  # the record of a country file with the names in the special forms of a home (wide_pools.py builds it)
TRADE_FIRMS = "trade_firms"  # the record of a country file with invented firms of each trade of TRADES (wide_pools.py builds it)
PLACE_LINKS = "place_links"  # the record of a country file that says where each place of the place pool lies (wide_pools.py builds it)
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
FILL_CLASSES = {"#": string.digits, "%": "123456789", "@": string.ascii_uppercase}  # the character classes of a fill() pattern
# Letters that the Unicode decomposition leaves as they are, with their spelling in the 26 letters.
LATIN_LETTERS = str.maketrans({
    "ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ı": "i",
    "Æ": "AE", "Œ": "OE", "Ø": "O", "Ł": "L", "Đ": "D", "Ð": "D", "Þ": "TH",
})


@functools.cache
def descriptions(entity_type_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The descriptions of the verified formats that the taxonomy offers to a document of this country and language."""
    return tuple(taxonomy.description_of(form) for form in taxonomy.formats_for(entity_type_id, country, lang))


@functools.cache
def _type_labels(lang: str) -> dict[str, dict[str, list[str]]]:
    """The field labels of a language, read once: entity type id -> country -> labels."""
    return json.loads((WIDE_POOLS / f"lang_{lang}.json").read_text())["lists"]["field_labels"][TYPE_LABELS]


# Labels of the lists that are no label of the entity type (sheet reading of round 4): "Denominazione" is the name of a company, never of
# a person; "SIN" is the English short form of the Canadian number, and a French document of Quebec says NAS.
NOT_A_LABEL = {
    ("person_full_name", "it"): re.compile(r"denominazione", re.IGNORECASE),
    ("ca_sin", "fr"): re.compile(r"\bSIN\b", re.IGNORECASE),
}


def field_labels(entity_type_id: str, lang: str, country: str) -> tuple[str, ...]:
    """Every field label of an entity type in a country, without the labels of the list that are no label of the type (NOT_A_LABEL).
    KeyError when the type has none in this language and country."""
    wrong = NOT_A_LABEL.get((entity_type_id, lang))
    return tuple(label for label in _type_labels(lang)[entity_type_id][country] if wrong is None or not wrong.search(label))


# Words of a field label that belong to the documents of some domains: a form, a table or a file of another domain does not hold the label
# ("Patient name" on a test drive agreement, the HL7 field "PID-11" in a payment file, "Court" on a goods receipt, "Applicant name" in a device
# inventory). (the words, the domains whose documents hold such a label)
TECHNICAL_DOMAINS = frozenset({"software", "devops", "security", "it_helpdesk", "adtech", "smart_home", "llm_ops"})
_CARE = frozenset({"health", "pharmacy", "research", "insurance", "nonprofit", "public_admin", "military", "legal", "police"})
_SALES = frozenset({"retail", "support", "banking", "payments", "telecom", "utilities", "insurance", "travel", "logistics", "automotive", "marketing", "gambling",
                    "crypto", "investment", "pharmacy", "legal", "real_estate", "it_helpdesk", "company_registry", "tax", "gaming", "smart_home"})
_LAW = frozenset({"legal", "police", "public_admin", "immigration", "media", "tax", "payroll", "compliance", "nonprofit", "family", "real_estate", "insurance",
                  "banking", "investment", "company_registry", "hr"})
_INCIDENTS = frozenset({"police", "insurance", "security", "hr", "health", "legal", "it_helpdesk", "support", "devops", "compliance", "logistics", "automotive",
                        "nonprofit", "education", "smart_home", "utilities", "telecom", "travel", "media"})
_REQUESTS = frozenset({"recruitment", "hr", "immigration", "public_admin", "banking", "insurance", "education", "real_estate", "nonprofit", "legal", "investment",
                       "military", "tax", "community", "research", "crypto", "gambling", "utilities", "telecom", "travel"})
LOWER_CASE_KEY = re.compile(r"[a-z][a-z0-9]*")  # a field label that is one word in lower case
DOMAIN_WORDS = (
    (re.compile(r"patient|pazient|pacient", re.IGNORECASE), frozenset({"health", "pharmacy", "research", "insurance", "nonprofit"})),
    (re.compile(r"krankenkasse|mutuelle|health insur|health fund|assurance maladie|cassa malati|seguro (?:de )?(?:salud|saúde)", re.IGNORECASE),
     _CARE | {"hr", "payroll", "tax"}),
    (re.compile(r"incident|hechos|suceso|ocorrência|vorfall|sinistr", re.IGNORECASE), _INCIDENTS),
    (re.compile(r"approbation|\barzt|médecin|\bmédic[oa]|physician", re.IGNORECASE), _CARE | {"hr", "education"}),
    (re.compile(r"\b(?:PID|NK1|PV1|IN1)[-.]\d"), frozenset({"health"})),
    (re.compile(r"\b(?:CTC[EM]|SSR|DOCS|APIS)\b"), frozenset({"travel", "immigration"})),
    (re.compile(r"passag|pasajer|passeng|passegger|fluggast", re.IGNORECASE), frozenset({"travel", "immigration", "logistics"})),
    (re.compile(r"\bMRZ\b|machine.readable|maschinenlesbar|lecture (?:optique|automatique)|leitura ótica|lettura ottica|lectura mecánica", re.IGNORECASE),
     frozenset({"immigration", "travel", "public_admin", "banking", "police", "gambling", "crypto", "telecom", "hr", "legal", "insurance", "investment",
                "security", "compliance", "automotive"})),
    (re.compile(r"cardholder|name on (?:the )?card|printed on|impresso no cartão|titulaire de la carte|karteninhaber|titular de la tarjeta|intestatario della carta",
                re.IGNORECASE), _SALES),
    (re.compile(r"(?:nom|name|nombre|nome)\w* (?:du |del |do |da |of (?:the )?|des )?(?:client|customer|kund)|customer name|client name|kundenname", re.IGNORECASE),
     _SALES | TECHNICAL_DOMAINS),
    (re.compile(r"notar|notai|cartório|\bétude\b|kanzlei|law firm|bufete|studio legale|escritório de advoc|cabinet d'avocat", re.IGNORECASE), _LAW),
    (re.compile(r"tribunal|gericht|\bcourt|juzgado|judicial|juridiction", re.IGNORECASE), _LAW - {"tax", "banking", "investment", "company_registry"}),
    # the words for a suspect, an accused and a detained person: on the plan of round 3, "Detenida" stood over 7 employees of a shift roster and
    # "Suspeita" was a column of a medication record
    (re.compile(r"arguid|imputa[dt]|indagat|prévenu|mis en cause|beschuldigt|angeklagt|accused|defendant|suspect|acusad|detenid|suspeit|sospechos|"
                r"inculpad|d[ée]tenu|verdächtig|festgenommen|detained|arrested", re.IGNORECASE), frozenset({"legal", "police", "media"})),
    (re.compile(r"vcard|\bADR\b", re.IGNORECASE), frozenset({"marketing", "family", "workplace", "social"})),
    (re.compile(r"freundescode|friend code|code ami|código de amigo|codice amico|steam|gamertag", re.IGNORECASE),
     frozenset({"gaming", "social", "support", "family", "assistant", "llm_ops"})),
    (re.compile(r"employ|empleador|empregador|arbeitgeber|datore", re.IGNORECASE),
     _LAW | _CARE | {"recruitment", "workplace", "education", "automotive", "gambling", "it_helpdesk", "security", "travel", "telecom", "utilities"}),
    (re.compile(r"applicant|antragsteller|bewerber|demandeur|candidat|solicitante|richiedente|requerente|postulante", re.IGNORECASE), _REQUESTS),
    (re.compile(r"\bpupil|\bstudent|élève|étudiant|alumn|estudiante|schüler|studierend|alunn|studente|\balun[oa]\b|estudante", re.IGNORECASE),
     frozenset({"education", "research", "family", "nonprofit", "immigration", "public_admin", "recruitment", "community", "social", "assistant", "media"})),
    (re.compile(r"intestatari|account holder|kontoinhaber|titulaire du (?:compte|contrat)|titular de (?:la cuenta|la línea|a conta)", re.IGNORECASE),
     _SALES | {"public_admin", "tax", "payroll", "hr", "nonprofit", "community", "family"}),
    # not research, charity, army or police: "Età dell'assicurato" stood on 7 research sheets of the plan of round 3
    (re.compile(r"\binsured|policyholder|assuré|asegurad|versichert|versicherungsnehmer|assicurat|segurad", re.IGNORECASE),
     (_CARE - {"research", "nonprofit", "military", "police"}) | {"automotive", "real_estate", "travel", "hr", "payroll", "banking", "tax", "family", "logistics"}),
    (re.compile(r"tenant|landlord|locataire|bailleur|inquilin|arrendatari|arrendador|\bmieter|vermieter|conduttore|locatore|locatári|senhorio", re.IGNORECASE),
     frozenset({"real_estate", "utilities", "legal", "insurance", "banking", "nonprofit", "public_admin", "tax", "family", "community", "telecom"})),
)


def fits_domain(text: str, domain: str) -> bool:
    """True if a field label or a phrase holds no word of another domain (DOMAIN_WORDS). Outside a sheet (domain "") every text fits."""
    return not domain or all(domain in domains or not words.search(text) for words, domains in DOMAIN_WORDS)


# Words of a field label that name a role -> the word that the scene of the document type says when a document of the type names such a
# role. "Kontaktperson" and "Ansprechpartner" stand in the label list of a full name: they fit the contact of a firm in an order or a
# directory, not the account holder of an energy bill, the guest of a hotel or the doctor who certifies (reading of round 3).
SCENE_WORDS = (
    (re.compile(r"kontaktperson|ansprechpartner|ansprechperson|contact person|point of contact|personne (?:à contacter|de contact)|persona de contacto|"
                r"persona di (?:contatto|riferimento)|\breferente\b|pessoa de contac?to", re.IGNORECASE), re.compile(r"contact", re.IGNORECASE)),
    # a "holder" is the holder of a card, an account, a policy, a contract or a licence: on the plan of round 3, 657 names stood under "Nome do
    # titular", "Nombre del titular" or "Account holder" in route sheets, pick-up lists, registers and metadata dumps
    (re.compile(r"\bholder|titular|titulaire|inhaber|intestatari|\btitolare", re.IGNORECASE),
     re.compile(r"holder|account|\bcard|policy|subscri|contract|licen[cs]e|permit|passport|\bowner|mandate|wallet|\bsim\b|membership", re.IGNORECASE)),
    # A label that names the person or the firm by a role stands only in a document whose scene has that role (sheet reading of round 4: 7 of
    # 60 sheets held a label of the entity type and not of the document: "Cardholder" and "Employer name" on a boarding pass, "Customer name"
    # in a payment file). DOMAIN_WORDS lets such a label into every document of many domains; the scene says what this document is.
    (re.compile(r"cardholder|name on (?:the )?card|printed on|impresso no cartão|titulaire de la carte|karteninhaber|titular (?:de la tarjeta|do cartão)|"
                r"intestatario (?:della )?carta|titolare della carta", re.IGNORECASE), re.compile(r"\bcards?\b", re.IGNORECASE)),
    (re.compile(r"employ|empleador|empregador|arbeitgeber|datore", re.IGNORECASE),
     re.compile(r"employ|\bwork|\bjob\b|staff|salar|\bwage|payroll|\bincome\b|profession|occupation|recruit|\bhir(?:e|es|ed|ing)\b", re.IGNORECASE)),
    (re.compile(r"(?:nom|name|nombre|nome)\w* (?:du |del |do |da |of (?:the )?|des )?(?:client|customer|kund)|customer name|client name|kundenname", re.IGNORECASE),
     re.compile(r"customer|client|buyer|shopper|subscriber|consumer", re.IGNORECASE)),
    (re.compile(r"patient|pazient|pacient", re.IGNORECASE), re.compile(r"patient", re.IGNORECASE)),
    (re.compile(r"applicant|antragsteller|bewerber|demandeur|candidat|solicitante|richiedente|requerente|postulante", re.IGNORECASE),
     re.compile(r"applica|applies|candidate", re.IGNORECASE)),
    # a line of a payslip ("Net pay", "Líquido a percibir" on an investor questionnaire): the income of a person has another label elsewhere
    (re.compile(r"\bnet pay|take-home|gross pay|net à payer|l[ií]quido a (?:percibir|receber)|vencimento líquido|netto in busta|auszahlungsbetrag", re.IGNORECASE),
     re.compile(r"payslip|pay slip|payroll|\bwages?\b|salary", re.IGNORECASE)),
)


@functools.cache
def _scene_text(document_type: str) -> str:
    """The name and the scene of a document type in one string: what a document of the type is, who stands in it and what it says."""
    scene = taxonomy.SCENE[document_type]
    return " ".join((taxonomy.DOCUMENT[document_type].name, scene.main_person, *scene.other_roles, scene.writer, scene.place, scene.topic))


# A label of the drugs that a person takes for a long time does not stand in a document that prescribes or hands out one drug (sheet reading
# of round 4: "Current medications" on a prescription).
LONG_TERM_DRUGS = re.compile(r"current medication|traitement en cours|dauermedikation|terapia in corso|medica[cç][aã]o habitual|medicación (?:actual|habitual)",
                             re.IGNORECASE)
NEW_DRUG_DOCUMENTS = re.compile(r"prescription|dispensing|refill|home_delivery_order")


def fits_document(text: str, document_type: str) -> bool:
    """True if a document of the type can show a field label: it holds no word of another domain (DOMAIN_WORDS), no word of a role that
    the scene of the document type does not have (SCENE_WORDS), and no word for the long-term drugs of a person in a document about one
    new drug (LONG_TERM_DRUGS). Outside a sheet (document type "") every label fits."""
    if not document_type:
        return True
    if LONG_TERM_DRUGS.search(text) and NEW_DRUG_DOCUMENTS.search(document_type):
        return False
    return fits_domain(text, taxonomy.DOCUMENT[document_type].domain) and all(_says(document_type, index) for index, (words, _) in enumerate(SCENE_WORDS)
                                                                             if words.search(text))


@functools.cache
def _says(document_type: str, index: int) -> bool:
    """True if the scene of the document type says the role of the rule `index` of SCENE_WORDS."""
    return SCENE_WORDS[index][1].search(_scene_text(document_type)) is not None


def scene_says(words: re.Pattern[str], document_type: str) -> bool:
    """True if the name or the scene of the document type says one of the words. Outside a sheet (document type "") every scene does."""
    return not document_type or words.search(_scene_text(document_type)) is not None


MAX_KEY_WORDS = 3
_BRACKET, _WORD, _SHORTENED = re.compile(r"\([^)]*\)"), re.compile(r"[^\W\d_]+"), re.compile(r"[.°ºª/]|\bn\b", re.IGNORECASE)
# A label that says how its value is written ("Data di nascita estesa", "Geburtsdatum ausgeschrieben", "Fecha de nacimiento (en letras)") is the
# name of a format in a specification, not a label of a form: a sheet takes it only when the list holds no other label.
WRITTEN_OUT = re.compile(r"(?:nascita|data) estesa|in lettere|en toutes lettres|ausgeschrieben|por extenso|en letras|in words|written out", re.IGNORECASE)


def _makes_a_key(label: str) -> bool:
    """True if the words of a field label make a key that a schema would hold: at most MAX_KEY_WORDS words, no abbreviation and no number sign
    ("N. cliente", "Date de naiss.", "Bât./Étage/Appt")."""
    plain = _BRACKET.sub("", label)
    return len(_WORD.findall(plain)) <= MAX_KEY_WORDS and not _SHORTENED.search(plain)


def _is_key(label: str) -> bool:
    """True if a label of a list is a key or a column name of a data format: full_name, fullName, city."""
    return bool(KEY_LABEL.fullmatch(label) or LOWER_CASE_KEY.fullmatch(label))


@functools.cache
def _english_keys() -> frozenset[str]:
    """Every key and column name of the English label lists, in snake case. A key of another language list that is one of them is English."""
    return frozenset(labels_in_style([label], "snake")[0] for by_country in _type_labels("en").values() for labels in by_country.values()
                     for label in labels if _is_key(label))


ENGLISH = "en"
ACRONYM = re.compile(r"[A-Z][A-Z0-9]+")  # "NIR", "IBAN", "RFC": a label that is one acronym makes the same key in a file of every key language
_ACRONYM_IN_LABEL = re.compile(r"(?<![^\W_])[A-Z][A-Z0-9]+(?![^\W_])")  # also inside a label in words: "Code EAN", "Número de NIF"
# Words that a label of another language and English write the same way once the accents are gone ("Versión", "Rôle", "Exportación" is not
# one): a key "version" or "role" tells no language. Read by hand among the words that the labels of a language share with the English
# names of the taxonomy; the list is not complete (the gate of wave 2 found "version" in Spanish files with English keys).
SAME_IN_ENGLISH = frozenset({
    "administrative", "base", "broker", "cadastral", "canton", "capital", "chat", "chatbot", "clubs", "configuration", "consultation", "coordinate",
    "credential", "criminal", "customers", "designation", "diagnostic", "directives", "dossier", "export", "fiscal", "gaming", "header", "infection",
    "intolerance", "invitation", "kerberos", "kubernetes", "mail", "manager", "material", "notarial", "permanent", "personnel", "portal", "prepaid",
    "protection", "racial", "real", "resident", "role", "secrets", "transport", "verbal", "version", "virtual",
})
_COUNTRY_SUFFIX = re.compile(r"_(?:us|gb|ie|au|ca|fr|be|ch|qc|es|mx|ar|co|de|at|it|pt|br)$")  # phone_fr, plate_de: the type of one country


@functools.cache
def english_labels(entity_type_id: str) -> tuple[str, ...]:
    """The field labels of the same field in the English lists: the labels of the entity type in every English-speaking country, each once.
    A type of one country (phone_fr, plate_de) has the labels of the types of the same kind of the English-speaking countries (phone_us,
    plate_gb). Empty when the English lists hold no such type (a national number of France)."""
    lists = _type_labels(ENGLISH)
    kind, of_one_country = _COUNTRY_SUFFIX.subn("", entity_type_id)
    types = [entity_type_id] if entity_type_id in lists else [
        other for other in lists if of_one_country and _COUNTRY_SUFFIX.search(other) and _COUNTRY_SUFFIX.sub("", other) == kind]
    return tuple(dict.fromkeys(label for type_id in types for labels in lists[type_id].values() for label in labels))


def _starts_a_key(label: str) -> bool:
    """False for a label that is a sign alone ("†") or starts with a digit ("1 NAME"): it has no key form."""
    return next((char.isalpha() for char in latin(label) if char.isalnum()), False)


_KEY_WORD = re.compile(r"[a-z]+")


def _key_words(label: str) -> frozenset[str]:
    """The words of a label as a key holds them: "Fecha de nacimiento" and fechaNacimiento both give fecha and nacimiento."""
    return frozenset(_KEY_WORD.findall(labels_in_style([label], "snake")[0]))


@functools.cache
def _key_vocabulary(lang: str) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """The words that tell the language of a key in a file of a country of `lang`: (the words of the labels in words of the language
    that no English list holds, the words of the English lists that no label in words of the language holds, the acronyms of the lists
    of the language as keys). An acronym (nir, cpf; also inside a label: the "ean" of "Código EAN"), a word of both sides (email, iban) and a
    word that English writes the same (SAME_IN_ENGLISH: version, role) tell no language."""
    def words(language: str, keys: bool) -> frozenset[str]:
        return frozenset(word for by_country in _type_labels(language).values() for labels in by_country.values() for label in labels
                         if _starts_a_key(label) and (keys or not _is_key(label)) for word in _key_words(label))

    said, english = words(lang, False), words(ENGLISH, True)
    acronyms = frozenset(token.lower() for by_country in _type_labels(lang).values() for labels in by_country.values()
                         for label in labels for token in _ACRONYM_IN_LABEL.findall(label))
    return said - english - acronyms - SAME_IN_ENGLISH, english - said, acronyms


def key_language(key: str, lang: str) -> str:
    """The key language that a key shows in a file of a country of `lang` (the lead's decision D18): `lang` when it holds a word that only
    the labels of that language say (fecha_nacimiento), ENGLISH when it holds a word that only the English lists say (date_of_birth), ""
    when it tells no language (a tag of a syntax, an acronym, a word of both languages, no key at all). The sheet builder takes no value
    whose key shows the other language than the keys of the sheet. A document in English has one key language: always ""."""
    if lang == ENGLISH or not key or not _starts_a_key(key):
        return ""
    local, english, acronyms = _key_vocabulary(lang)
    if labels_in_style([key], "snake")[0] in acronyms:
        return ""
    words = _key_words(key)
    return lang if words & local else ENGLISH if words & english else ""


@functools.cache
def shown_labels(labels: tuple[str, ...], document_type: str, style: str, english_keys: bool = False, english: tuple[str, ...] = ()) -> tuple[str, ...]:
    """The field labels of a list that a sheet of this document type and label style can show: the labels that fit the document type
    (fits_document), written in the style. A value that is made outside a sheet (document type "") takes every label. Empty when no label
    fits the document type, and in a key style when the list gives no key of the key language of the sheet.

    In a key style every key of a sheet has one language (the lead's decision D18; in pilot 3 six of ten files of another language with
    keys showed full_name beside comarca):
    - a sheet with keys of the document language takes the keys of that language that the list holds (fecha_nacimiento), else a key made
      from the words of a short label of the list (pays). It never takes an English key of the list.
    - a sheet with English keys takes the English keys of the list (full_name), else the keys of `english` (the labels of the same field
      in English: english_labels), else a key made from a short label of `english`, else the key of an acronym of the list (NIR, CURP),
      which is the same in every language. It never takes a key with a word of the document language. For a document in English
      `english` is the list itself."""
    fitting = [label for label in labels if fits_document(label, document_type)]
    fitting = [label for label in fitting if not WRITTEN_OUT.search(label)] or fitting
    if style == "words":  # a lower-case word alone ("city", "zip", "telefono") is a column name of an export: a sheet in words takes it only when the list holds no other label
        fitting = [label for label in fitting if not LOWER_CASE_KEY.fullmatch(label)] or fitting
        return labels_in_style(fitting, style) if fitting else ()
    fitting = [label for label in fitting if _starts_a_key(label)]
    keys = [label for label in fitting if _is_key(label)]
    in_english = [key for key in keys if labels_in_style([key], "snake")[0] in _english_keys()]
    if english_keys:
        of_english = [label for label in english if fits_document(label, document_type) and _starts_a_key(label)]
        chosen = (in_english + [label for label in of_english if _is_key(label)]
                  or [label for label in of_english if _makes_a_key(label)]  # a schema has short keys: no calleNumeroPisoYDepartamento, no nCliente
                  or [label for label in fitting if ACRONYM.fullmatch(label)])
    else:
        # A key of the list is of the document language when the words of the list say it ("fecha_nacimiento" beside "Fecha de nacimiento"):
        # a list of another language also holds English keys that the English lists do not hold ("birthdate" in the German list).
        said = {word for label in fitting if label not in keys for word in labels_in_style([label], "snake")[0].split("_")}
        local = [key for key in keys if key not in in_english and set(labels_in_style([key], "snake")[0].split("_")) <= said]
        made = [label for label in fitting if label not in keys and _makes_a_key(label)]
        # a list of another language also holds labels in English words ("API key"), which make an English key; a word of both languages (IP,
        # SSID, e-mail) makes the same key in both
        chosen = local or [label for label in made if labels_in_style([label], "snake")[0] not in _english_keys()] or made
    return labels_in_style(chosen, style) if chosen else ()


def sheet_labels(labels: Sequence[str], context: Context, english: Sequence[str] = ()) -> tuple[str, ...]:
    """The labels of a list as the sheet of the context shows them (shown_labels): in its label style and, in a key style, in its one key
    language. `english` are the labels of the same field in English, for a sheet of another language with English keys."""
    in_english = context.lang == ENGLISH
    return shown_labels(tuple(labels), context.document_type, context.label_style, context.english_keys or in_english, tuple(labels if in_english else english))


# Field labels that say the sex of the person ("Née le", "Nato il", "Fallecido el"): a person of the other sex does not stand under one, and
# the header of a column, which serves every row, is none of them. "Né(e) le" and "Nato/a il" name both sexes.
SEXED_LABELS = {
    "F": re.compile(r"\b(?:née|décédée|embauchée|nata|nacida|fallecida|nascida|falecida|admitida|sindicalizada)\b", re.IGNORECASE),
    "M": re.compile(r"\b(?:né|décédé|embauché|nato|nacido|fallecido|nascido|falecido|admitido|sindicalizado)\b(?![(/])", re.IGNORECASE),
}
SECOND_PERSON = re.compile(r"(?:your|votre|vos|ihre?|sua)\b", re.IGNORECASE)  # "Your reference", "Votre prénom", "Ihr Zeichen", "Sua chave Pix"


def labels_for(labels: Sequence[str], context: Context, english: Sequence[str] = ()) -> tuple[str, ...]:
    """The field labels of a list that the sheet of this context can show (sheet_labels). Unfit when every label of the list speaks of another
    domain (the document does not hold this field), and when the list gives no key of the key language of the sheet. A label that speaks to
    the reader ("Your first name") stands on a form or in a letter; the header of a column and the key of a file take it only when the list
    holds no other label. A label that says a sex (SEXED_LABELS) stands only over a person of that sex, and never as the header of a column.
    `english` are the labels of the same field in English (english_labels): a sheet of another language with English keys takes its keys
    from them."""
    if context.cell:
        labels = tuple(label for label in labels if not SECOND_PERSON.match(label)) or labels
        english = tuple(label for label in english if not SECOND_PERSON.match(label)) or english
    other_sexes = "FM" if context.cell else "M" if context.person.sex == "F" else "F"
    labels = tuple(label for label in labels if not any(SEXED_LABELS[sex].search(label) for sex in other_sexes))
    shown = sheet_labels(labels, context, english)
    if not shown:
        raise Unfit(f"no field label of the list fits the document type {context.document_type!r}, the sex of the person and the key language of the sheet")
    return shown


def field_label(rng: random.Random, entity_type_id: str, context: Context) -> str:
    """One field label of an entity type, as a form, a column header or a key of the country writes it in a document of this domain, in the label
    style and the key language of the sheet. KeyError when the type has no label in the language and the country; Unfit when no label fits."""
    return rng.choice(labels_for(field_labels(entity_type_id, context.lang, context.country), context, english_labels(entity_type_id)))


def owned(person: Person, key: str) -> random.Random:
    """A generator that gives the same draws for the same person and key: for a value that a person holds once (a passport
    number, a login, a former name), so that two makers that are called for one person agree."""
    parts = (key, person.given, person.family, person.sex, person.birth.isoformat(), person.birth_place["city"])
    return random.Random(int.from_bytes(hashlib.sha256("|".join(parts).encode()).digest()[:8], "big"))


class Way:
    """How one value is written inside its format: the choices that every row of a column shares.

    The first row of a column, and every value outside a record set, draws each choice; Made.style is the list of the
    chosen names. A further row (Context.column holds the entity type) takes the choices of the first row in their order.
    """

    def __init__(self, rng: random.Random, context: Context, entity_type_id: str) -> None:
        self.rng = rng  # the generator of the maker: for what the value holds, and for the choices of a first row
        self.first: Made | None = context.column.get(entity_type_id)  # the value of the first row of the column
        self._given: list[str] = json.loads(self.first.style) if self.first is not None and self.first.style else []
        self._names: list[str] = []

    def pick(self, options: Sequence[str], weights: Sequence[float] | None = None, rng: random.Random | None = None) -> str:
        """One of the options: the choice of the first row of the column, else drawn by the weights. `rng` draws the choice
        when it belongs to the person (owned), so that every maker makes it the same way for that person. Unfit when the
        first row made a choice that this value cannot make."""
        if self.first is None:
            name = (rng or self.rng).choices(options, weights)[0]
        elif len(self._names) < len(self._given) and self._given[len(self._names)] in options:
            name = self._given[len(self._names)]
        else:
            raise Unfit(f"the value cannot be written like the first row of its column ({self.first.style}): it has the choices {tuple(options)}")
        self._names.append(name)
        return name

    def takes(self, format: str, share: float) -> bool:
        """True if the value takes this format, which the maker chooses: like the first row of the column, else with this share."""
        return self.first.format == format if self.first is not None else self.rng.random() < share

    def styled(self, made: Made) -> Made:
        """The value with its way of writing in Made.style. Unfit when the first row of the column made more choices."""
        if len(self._names) < len(self._given):
            raise Unfit(f"the value cannot be written like the first row of its column ({self.first.style}): it has the choices {self._names} only")
        return dataclasses.replace(made, style=json.dumps(self._names, ensure_ascii=False) if self._names else "")


CHOICE_GROUP = re.compile(r"\{([^{}]*)\}")
PATTERN_CLASSES = {"#": string.digits, "N": "23456789", "Z": "123456789"}


def fill_pattern(rng: random.Random, pattern: str) -> str:
    """Fill a pattern: "{a|b|c}" is one of the alternatives, "#" a digit, "N" a digit from 2 and "Z" a digit from 1."""
    chosen = CHOICE_GROUP.sub(lambda group: rng.choice(group.group(1).split("|")), pattern)
    return "".join(rng.choice(PATTERN_CLASSES[char]) if char in PATTERN_CLASSES else char for char in chosen)


WORKING_AGE = 16  # the youngest age of a person with an employer, a salary, a work address
TITLE_AGE = 16  # the youngest age of a person with a title before the name ("Mr", "Frau", "Sra.")
# The age of criminal responsibility: an offence, a charge or the word for a defendant is not made for a younger person. The age from which the
# law of the country answers an offence of a child at all (with youth measures), as the table of the Wikipedia article "Age of criminal
# responsibility" gave it on 2026-11-25 (column "reduced age"). GB: England, Wales and Northern Ireland (Scotland: 12). US: the federal age; 24
# states name no age and the others name ages from 7 to 13. IE: 12, and 10 for a few grave offences. AR: 14 since February 2026 (16 before).
# PT and BR: youth measures from 12, the criminal law for adults from 16 and 18.
CRIMINAL_AGE = {"US": 11, "GB": 10, "IE": 12, "AU": 10, "CA": 12, "QC": 12, "FR": 13, "BE": 12, "CH_FR": 10, "CH_DE": 10, "ES": 14, "MX": 12, "AR": 14, "CO": 14,
                "DE": 14, "AT": 14, "IT": 14, "PT": 12, "BR": 12}
ADULT_AGE = 18  # the youngest age of a person with a status, a benefit or a mandate of adult law (guardianship of adults, a power of attorney, a pension)


def age_on(person: Person, day: datetime.date) -> int:
    """The completed years of the person on a day; below 0 for a person who is born after it."""
    return day.year - person.birth.year - ((day.month, day.day) < (person.birth.month, person.birth.day))


def age_in_years(context: Context) -> int:
    """The completed years of the person at the date of the document; below 0 for a person who is born after it."""
    return age_on(context.person, context.today)


def shifted(day: datetime.date, years: int) -> datetime.date:
    """The same day `years` later; 29 February becomes 28 February in a year without it."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


# The identity documents of a person (passport, identity card, the zone of both) have one issue day and one expiry day. Every maker that
# shows a part of them (a card number that starts with the year of issue, a zone, the date of issue or expiry) reads the days here.
DOCUMENT_YEARS, MINOR_DOCUMENT_YEARS = 10, 5  # an identity document is valid for 10 years, the one of a minor for 5


def valid_until(person: Person, issued: datetime.date) -> datetime.date:
    """The last day of an identity document that was issued on a day: 10 years later for an adult, 5 years later for a minor."""
    return shifted(issued, DOCUMENT_YEARS if age_on(person, issued) >= ADULT_AGE else MINOR_DOCUMENT_YEARS)


def issue_day(person: Person, today: datetime.date) -> datetime.date:
    """The day the identity documents of the person were issued: in the ten years before the document date, in the five years before it
    for a minor, and not before the birth. The documents are valid on the document date."""
    days = owned(person, "issued").randrange(DOCUMENT_YEARS * 365)
    if age_on(person, today - datetime.timedelta(days=days)) < ADULT_AGE:
        days %= MINOR_DOCUMENT_YEARS * 365
    return max(person.birth, today - datetime.timedelta(days=days))


def issue_day_before(person: Person, expiry: datetime.date) -> datetime.date:
    """The issue day of an identity document that ends on a day: what valid_until gives back, so not before the birth."""
    issued = shifted(expiry, -DOCUMENT_YEARS)
    if age_on(person, issued) < ADULT_AGE:
        issued = shifted(expiry, -MINOR_DOCUMENT_YEARS)
    return max(issued, person.birth)


def criminal_age(country: str) -> int:
    """The age of criminal responsibility of the country."""
    return CRIMINAL_AGE[country]


# ---- work and age ----

# The words of an employment status of a person without work: out of work, at home, at school, retired, a volunteer. Such a person has no job
# title, no employer and no salary on the same sheet.
NOT_WORKING = re.compile(
    r"unemploy|out of work|job seeker|between jobs|laid off|redundant|unwaged|unable to work|disabled|homemaker|housewife|stay-at-home|student|volunteer|"
    r"career break|chôm|sans emploi|sans profession|d'emploi|au foyer|lycéen|étudiant|bénévole|arbeitslos|arbeitssuchend|hartz|hausfrau|hausmann|schüler|"
    r"nicht erwerbstätig|sabbatical|desemple|desocupad|en paro|\bparad[oa]\b|sin empleo|sin trabajo|cesante|buscando trabajo|de casa\b|estudiante|"
    r"disoccupat|inoccupat|in cerca di|casaling|\bstudente|volontari|desempreg|sem emprego|sem trabalho|de emprego|doméstica|estudante|voluntári|"
    r"retire|pensioner|retrait|pensionn|jubilad|pensionista|rentner|ruhestand|pensioniert|in pension|pensionat|aposentad|reformad", re.IGNORECASE)
WORK_FACTS = ("occupation_or_job_title", "salary_or_income")  # the values of a person that say that the person works


WORK_VALUES = ("email_address_work", "phone_extension", "employee_number", "occupation_or_job_title")  # the values that show the work of a person on the sheet
# One coherent profile per person (the lead's decision D21). Pilot 3 showed "de baja por maternidad" beside a pension and a home for the
# elderly, and "incapacitado" beside "director general" with a salary. The words of the statuses that decide, in the six languages:
RETIRED = re.compile(r"retire|pensioner|retrait|pensionn|jubilad|pensionista|rentner|ruhestand|pensioniert|in pension|pensionat|pensionär|aposentad|reformad",
                     re.IGNORECASE)  # an employment status of a person who lives on a pension
OLD_AGE_PENSION = re.compile(  # a benefit of old age: only a retired person draws it
    r"state pension|pension credit|old[- ]age|winter fuel|attendance allowance|social security retirement|jubilaci|\bsovi\b|altersrente|im alter\b|grundrente|"
    r"ruhegehalt|pension de retraite|retraite|vieillesse|\baspa\b|vecchiaia|anzianit|aposentadoria|pensão de (?:velhice|reforma)|\bbpc\b", re.IGNORECASE)
INCAPACITY = re.compile(  # a legal status of a person who does not act alone: under guardianship, without capacity
    r"guardianship|lacks? capacity|lacking capacity|incapacit|deputyship|court of protection|ward of court|protected party|deprivation of liberty|conservator|"
    r"tutel|curatel|sous sauvegarde|betreu|geschäftsunfähig|entmündig|einwilligungsvorbehalt|vormundschaft|pflegschaft|sachwalter|erwachsenenvertret|"
    r"beistandschaft|interdi[ct]|interdett|inabilitat|amministrazione di sostegno|incapaz|maior acompanhado", re.IGNORECASE)
CARE_HOME = re.compile(  # a home for old people, in the name of a facility
    r"nursing|care home|senior|assisted|retire|ehpad|retraite|personnes âgées|residencia|residenz|résidence|residência|geri[aá]tr|mayores|pflege|"
    r"alten|\bheim\b|riposo|\brsa\b|assistenzial|\blar\b|idosos|repouso|s[ée]nior|longa permanência|anziani|terceira idade|tercera edad|aged care|"
    r"long-term care|elderly|ancianos|\bchsld\b|\bems\b|maison de repos|aînés", re.IGNORECASE)
CARE_HOME_AGE = 65  # the youngest age of a person who lives in a home for old people
STATUS_READS = ("employment_status", "legal_capacity_status", "care_or_custody_facility_name")  # what a job title and a salary read (has_work)


def in_care_home(context: Context) -> bool:
    """True if the sheet says that the person lives in a home for old people (CARE_HOME)."""
    facility = context.values.get("care_or_custody_facility_name")
    return facility is not None and CARE_HOME.search(facility.value) is not None


def without_capacity(context: Context) -> bool:
    """True if the legal status of the person on the sheet says that the person does not act alone (INCAPACITY)."""
    status = context.values.get("legal_capacity_status")
    return status is not None and INCAPACITY.search(status.value) is not None


def has_work(context: Context) -> bool:
    """False when the sheet says that the person has no work: by the employment status (NOT_WORKING), by a legal status without capacity
    (INCAPACITY) or by a home for old people (CARE_HOME). A maker that calls this registers STATUS_READS with after=."""
    status = context.values.get("employment_status")
    return (status is None or NOT_WORKING.search(status.value) is None) and not without_capacity(context) and not in_care_home(context)


# ---- the date style of a sheet ----

# Layouts that a program writes: the machine form of a value is at home there.
MACHINE_LAYOUTS = frozenset({"csv", "json", "xml", "code", "config", "log", "payload", "fixed_width", "markup", "diff"})
ISO_DATE_STYLE = "YYYY-MM-DD"
_SLASHES = {"DD/MM/YYYY": 64, "D/M/YYYY": 11, "DD-MM-YYYY": 25}  # day first with a slash, sometimes with a hyphen
_DOTS = {"DD.MM.YYYY": 85, "D.M.YYYY": 15}
# country -> the patterns of a full date in digits that its documents for a reader use, with their weights. The US writes the month first. The
# German-speaking countries write dots. Canada and Quebec also write the ISO pattern in letters and forms (the federal and the Quebec standard).
DATE_STYLE_WEIGHTS = {
    "US": {"MM/DD/YYYY": 64, "M/D/YYYY": 11, "MM-DD-YYYY": 25},
    **dict.fromkeys(("GB", "IE", "AU", "FR", "BE", "ES", "MX", "AR", "CO", "PT", "BR"), _SLASHES),
    "CA": _SLASHES | {ISO_DATE_STYLE: 40}, "QC": _SLASHES | {ISO_DATE_STYLE: 40},
    **dict.fromkeys(("DE", "AT", "CH_DE"), _DOTS),
    "CH_FR": {"DD.MM.YYYY": 42, "D.M.YYYY": 8, "DD/MM/YYYY": 42, "D/M/YYYY": 8},
    "IT": {"DD/MM/YYYY": 42, "D/M/YYYY": 8, "DD.MM.YYYY": 21, "D.M.YYYY": 4, "DD-MM-YYYY": 25},
}
ISO_SHARE = {False: 0.02, True: 0.45}  # the share of the ISO pattern in a document for a reader, and in a file that a program writes (MACHINE_LAYOUTS)


def date_styles_for(country: str, layout: str = "") -> dict[str, float]:
    """The date styles (makers.DATE_STYLES) of the documents of a country with their weights: what a sheet draws Context.date_style from.
    The ISO pattern gets its share of the layout (ISO_SHARE), where the country does not write it more often anyway."""
    styles = dict(DATE_STYLE_WEIGHTS[country])
    share = ISO_SHARE[layout in MACHINE_LAYOUTS]
    others = sum(weight for style, weight in styles.items() if style != ISO_DATE_STYLE)
    styles[ISO_DATE_STYLE] = max(styles.get(ISO_DATE_STYLE, 0), others * share / (1 - share))
    return styles


def in_date_style(day: datetime.date, style: str, short_year: bool = False) -> str:
    """A day in digits in a date style: "DD.MM.YYYY" gives 05.03.1987, "M/D/YYYY" gives 3/5/1987; with short_year 05.03.87. Unfit for a
    two-digit year in the ISO pattern: no document writes 87-03-05."""
    if short_year and style == ISO_DATE_STYLE:
        raise Unfit(f"the date style {style} has no form with a two-digit year")
    separator = next(char for char in style if not char.isalpha())
    numbers = {"D": day.day, "M": day.month, "Y": day.year % 100 if short_year else day.year}
    return separator.join(f"{numbers[part[0]]:0{2 if part[0] == 'Y' else len(part)}d}" for part in style.split(separator))


def numeric_date(context: Context, day: datetime.date, short_year: bool = False) -> str:
    """A full date in digits as the sheet writes every such date (Context.date_style). Outside a sheet (date_style "") the usual pattern of
    the country: nothing is drawn."""
    weights = DATE_STYLE_WEIGHTS[context.country]
    return in_date_style(day, context.date_style or max(weights, key=weights.get), short_year)


# ---- the health facts of one patient ----
@dataclass(frozen=True)
class Condition:
    """A group of illnesses with what the record of one patient shows for it: the health values of one person on a sheet fit one group (a
    diagnosis code of the heart stands beside a heart drug and a heart operation, not beside a drug against epilepsy)."""

    codes: re.Pattern  # the ICD-10 codes of the group
    terms: re.Pattern  # the words of its diagnoses and symptoms, in the six languages
    drugs: re.Pattern  # the stems of its drugs and drug classes
    procedures: re.Pattern  # the words of its operations and examinations
    min_age: int  # the youngest age in years at which a record shows the group
    sex: str  # F, M or any: the persons who can have it


def _condition(codes: str, terms: str, drugs: str, procedures: str, min_age: int = 0, sex: str = "any") -> Condition:
    return Condition(re.compile(codes), re.compile(terms, re.IGNORECASE), re.compile(drugs, re.IGNORECASE), re.compile(procedures, re.IGNORECASE), min_age, sex)


CONDITIONS = (
    _condition(  # diabetes
        r"^(?:E1[0-4]|O24|R73)", r"diabet|zucker|glu[ck]|glyc|glic|\bdm[12]\b"
        r"|\bt[12]dm\b|\bdt[12]\b",
        r"metform|gli[cb]|glimepir|insulin|gliflo|glipt|glutid|diabeti|hipogluc|glucophage|jardiance|ozempic|lantus",
        r"gluc|gluk|glyc|glic|hba1c|fond d'œil|fundus"),
    _condition(  # heart and vessels
        r"^(?:I|E78|R0[07])",
        r"hypertens|hipertens|ipertens|hypertonie|bluthochdruck|\bhta\b|\baht\b|\bheart\b|herz|cœur|cardi|kardi|coraz|cuore|coraç|angin|infar|fibrill|fibrilac|"
        r"flimmern|coron|koron|cholest|colest|lipid|lipem|fettstoff|thromb|tromb|embol|stroke|schlaganfall|\bavc\b|ictus|\bacv\b|apoplex|aneur|varic|krampfader|"
        r"arterioskl|arterioscl|aort|palpit|herzrasen|tachy|taqui|\bkhk\b|\bvhf\b|\biam\b|\bicc\b|\btvp\b|chest pain|brustschmerz|dolor de pecho|douleur thoracique"
        r"|arter|phleb|flebit|venous|veine|venos|\bhtn\b|\bchf\b|\bcad\b|\bdvt\b|\bcva\b|\btia\b|\bidm\b|\btep\b|(?-i:\b(?:MI|AF|PE|IC|FA|EP)\b)",
        r"pril\b|prilo\b|sart[aá]n|sartano?\b|dipin|olol\b|ololo\b|furosemi|torasemi|digox|clopidogr|a[sc]etilsalic|acetylsalic|aspirin|statin|estatin|warfar|"
        r"phenprocoumon|marcumar|apixab|rivaroxab|eliquis|xarelto|nitro|thiazid|spironolact|beta|\bace\b|\bieca\b|\biec\b|anticoag|anticuag|antikoag|"
        r"blutverd|blood thinner|blood pressure|blutdruck|antihipertens|antihypertens|antiipertens|cholesterin|diur|water tablet|antiagreg|vasodilat|"
        r"concor|beloc|sortis|clexane|hepar"
        r"|amiodar|lipitor|crestor|zocor|norvasc|lasix|lasilix|coumadin|plavix|kardegic|previscan|tahor|coversyl|amlor|sintrom|adiro",
        r"coron|koron|(?<!magen)(?<!gastric )bypass(?! g[aá]str)|pontage|angioplast|stent|pacemaker|schrittmacher|stimulateur|marcapas|valv|klappe|cath[ée]t|kathet|cateter|ecg\b|ekg\b|cardi|kardi|"
        r"herz|holter|stress test|épreuve d'effort|test d'effort|ergometr|belastungs|prova de esforço|test da sforzo|cabg|ptca|tavi|\bpci\b|\bavr\b|\bmvr\b|"
        r"carot|karot|varic|krampfader|safen|aneur|aort|doppler|duplex|echo|\bett\b|\beto\b|\btee\b|ablat|\bhku\b"
        r"|\bheart\b|coeur|corazon|cuore|coracao|angio|defibrill|\bicd\b|\bevar\b", min_age=30),
    _condition(  # lungs
        r"^(?:J4[0-7]|J[689]|R0[56])", r"asthm|asma|copd|bpco|epoc|dpoc|bronch|bronqu|emphys|enfis|enfizem|\blung|lungen|poumon|pulmon|polmon|apn[oe]|husten|cough|"
        r"\btoux\b|\btos\b|tosse|atemnot|dyspn|disnea|dispne|falta de a[ir]|breath|essouffl|fibros"
        r"|pleur|wheez|mucovisc|mukovisz|sarco|pneumothor|neumotor",
        r"salbutam|budeson|monteluk|formoter|tiotrop|inhal|spray|bronc[oh]odilat|predni|cortico|cortison|kortison|ventolin|symbicort|singulair"
        r"|seretide",
        r"spirom|lungenfunktion|pulmonary function|bronc[oh]os[ck]|\befr\b|thora|chest|tórax|torace|\bcxr\b|lobe[ck]t|\blung|lungen|poumon|pulm|polmon"
        r"|pleur|\bvats\b|\bvni\b|\bcpap\b"),
    _condition(  # infections that an antibiotic treats
        r"^(?:J[0-2]|J3[0-2]|N10|N30|N39|A|B3|H6[56]|L0|R50)", r"pneumon|neumon|pulmon[ií]|polmonit|lungenentz|infec|infek|infez|bronchit|bronquit|sinusit|tonsil|"
        r"amygdal|angine|mandelentz|c[iy]stit|zystit|blasenentz|harnweg|otit|mittelohr|sepsis|septic|tubercul|tuberkul|syphil|sífil|sifil|gonorr|chlam|clam|"
        r"borrel|lyme|scharlach|fever|fièvre|fieber|fiebre|febbre|febre"
        r"|covid|grippe|influenz|gripe|\bflu\b|coqueluche|keuchhusten|whooping|pertuss|rougeole|measles|masern|sarampi|morbillo|mumps|zona\b|shingles|"
        r"gürtelrose|herpes|mononucl|drüsenfieber|glandular|malaria|paludism|meningit|scabies|\bgale\b|krätze|sarna|scabbia|salmonell|legionell|"
        r"pyelon|pielon|nierenbecken|cellulit|mrsa|sore throat|halsschmerz|mal de gorge|dolor de garganta|mal di gola|dor de garganta|dengue|candid|"
        r"trichomon|tricomon|\bhpv\b|papillom|papilom|varicel|windpocken|chickenpox|\buti\b|\bitu\b|\bivu\b",
        r"cillin|cilin|mycin|micin|floxac|cycline?|ciclin|cyclin|trimethopr|trimetopr|cotrimox|cef[au]|nitrofur|antibi|cipro|zithromax"
        r"|aciclov|fluconaz|antifong|antifung|antimyk|antimic|antivir|augment|clamox|amoxil|zitromax",
        r"thora|chest|tórax|torace|\bcxr\b|urin|harn|culture|kultur|cultiv|drain|dren|abs[cz]e"),
    _condition(  # HIV and viral hepatitis
        r"^(?:B1[5-9]|B2[0-4]|Z21)", r"\bhiv\b|\bvih\b|aids|\bsida\b|hepatit|\bhcv\b|\bvhc\b|\bvhb\b|\bhbv\b",
        r"tenofov|dolutegr|emtricit|retrovir|antivir|\bprep\b", r"biops|biópsi|leber|\bliver|foie|hígado|hepát|fegato|fígado|epatic", min_age=14),
    _condition(  # the mind
        r"^F", r"depress|depres|anxi|angst|ansie|ansia|bipola|schizo|esquizo|psych|psic|panic|pánico|panik|ptsd|\btept\b|adhd|\btdah\b|\badhs\b|insomn|schlafstör|"
        r"burn-?out|anorex|bulim|autis|sucht|addict|adicci|dipend|dependên|zwang|\btoc\b|\bocd\b|sommeil",
        r"sertral|fluoxet|citalopr|paroxet|venlafax|mirtazap|amitript|lithium|litio|lítio|quetiap|olanzap|risperid|clozap|aripipr|haloperid|azep|azol[ao]m|"
        r"methylphenid|metilfenid|antidepr|antipsy|antipsi|neurolept|zolpidem|benzodiaz|schlafmittel|sleeping|somnif|sonnifer|beruhigung|ansiol|anxiol|"
        r"mood stabil|stimul|methadon|metadon|cipralex|tavor|ritalin"
        r"|zoloft|prozac|lexapro|xanax|ativan|adderall|atarax|lexomil|stilnox|deroxat|risperdal|orfidal|lexatin|trankimazin|rivotril",
        r"\bect\b|électroconvuls|elektrokrampf|electroconvuls|eletroconvuls|elettroconvuls|\beeg\b|polysomn|polisomn", min_age=6),
    _condition(  # brain and nerves
        r"^(?:G|R51|R55|R42|I6)", r"epilep|parkinson|migr|scleros|sclérose|skleros|esclerosis|esclerose|alzheimer|dement|démence|demenz|stroke|schlaganfall|"
        r"\bavc\b|ictus|apoplex|neuralg|neuropat|polyneurop|headache|céphal|kopfschmerz|cefale|dolor de cabeza|mal di testa|dor de cabeça|schwindel|vertig|"
        r"dizz|mareo|tontura|capogir|(?-i:\b(?:MS|ALS|ELA|EM)\b)|seizure|convuls|krampfanf|carpal|karpal|carpien|carpiano|sciat|ischia|ciática|"
        r"bandscheib|hernia discal|hernie discale|ernia del disco|hérnia discal"
        r"|meningit|concuss|commotion|gehirnerschütt|conmoci|commozione|concuss|traumatismo crane|pals[yi]|paralys|parálisis|paralisi|lähmung|parese|"
        r"h[yi]dro[ck]e|idrocef|nar[ck]ol|restless|motor neuron|huntington|guillain|m[yi]asth?en|neurofibrom|tourette|trijumeau|trigemin|numb|"
        r"taubheit|engourd|entumec|hormigue|fourmill|kribbeln|pins and needles|faint|ohnmacht|évanou|desmay|svenim|desmaio|(?-i:\b(?:SEP|SLA)\b)|charcot",
        r"levetirac|lamotrig|carbamazep|valpro|gabapent|pregabal|levodopa|pramipex|sumatript|topiram|fenito|phenyto|donepez|epilept|seizure|convuls|"
        r"keppra|tegretal|madopar"
        r"|depakin",
        r"\beeg\b|encephal|encéphal|enzephal|encefal|lumbar|lombaire|lumbal|lombare|(?-i:\b(?:LP|PL)\b)|crani|krani|schädel|"
        r"brain|hirn|cerebr|cérébr|deep brain|\bemg\b|myogra|miogra|carpal|karpal|carpien|carpiano|bandscheib|disc[eo]ct|laminect"
        r"|spinal tap|head\b|kopf|cabeza|cabeca|\bcrane|testa\b|mening|ventricul"),
    _condition(  # stomach, bowel, liver
        r"^(?:K|R1)", r"reflu|gastr|ulcer|ulcère|úlcera|ulcera|geschwür|crohn|colit|kolit|inguinal|hiat|umbilic|nabelbruch|leistenbruch|appendi|apendi|blinddarm|"
        r"gallst|gallenst|gallenbl|biliar|cholecyst|colecist|lithiase|cirr|zirrho|reizdarm|irritable|intestin|darm|coeliac|celiac|zöliak|celiaqu|celiachi|"
        r"pancreat|pankreat|hemorr|hämorr|emorroid|divertic|divertik|nause|náuse|übelkeit|vomit|erbrechen|diarr|durchfall|constip|verstopf|estreñ|stiti|"
        r"sodbrennen|heartburn|acidez|brûlure|bauchschmerz|abdominal|\bgerd\b|\berge\b|\brgo\b|fettleber|foie|\bliver|leber|hígado|fegato|fígado"
        r"|liaqu|tummy|belly|ventre|bauch|\bibs\b|\bmici\b|\brch\b|\bced\b|\beii\b",
        r"(?:ome|panto|esome|lanso|rabe)prazol|ranitid|mesalaz|antacid|antiácid|antiacid|protonenpump|proton pump|\bipp\b|\bibp\b|protector|domperid|loperam|pantozol"
        r"|pompe a protons|prilosec|nexium|zofran|mopral|smecta|imodium|spasfon|buscopan|almax",
        r"gastros[ck]|[ck]o?lonos[ck]|coloscop|endos[ck]|\begd\b|\bogd\b|\bfogd\b|ögd|\beda\b|\begds\b|magenspieg|darmspieg|appendi[ck]|appendek|apendic|"
        r"blinddarm|cholecyst|cholezyst|colecist|gallenbl|\blce\b|hernio|hernien|inguinal|hiat|umbilic|leistenbruch|\bercp\b|\bcpre\b|[ck]ole[ck]t|colect|sigma|"
        r"gastre[ck]t|magen|hämorrhoid|hemorroid|emorroid|laparos|laparot|fundoplic|\bliver|leber|foie|hepát|hépat|epatic|rekto|rectos"
        r"|append|apend|ostom|stomie|stoma\b|bowel|whipple|pancreat|pankreat|abdom|addome|sigmo|barium|\bmrcp\b|\bpeg\b|ascit|coelios|celios"),
    _condition(  # bones, joints, muscles and injuries
        r"^(?:M|S|T14|R52)", r"arthr|artr|osteo|ostéo|back pain|lombalg|lumbalg|lumbago|rücken|hexenschuss|fractur|fraktur|bruch\b|frattur|fratur|\bgout\b|"
        r"goutte|gicht|\bgota\b|gotta|rheum|rhum|reum|fibromyalg|fibromialg|tendin|sehnen|scolios|skolios|escolios|menis[ck]|kreuzband|ligament|luxat|"
        r"luxac|lussaz|sprain|entorse|esguince|distors|verstauch|riss\b|bursit|schleimbeutel|pain|douleur|schmerz|dolor|dolore|\bdor\b|spondyl|espondil|"
        r"hallux|lupus|(?-i:\b(?:LES|SLE|RA|AR)\b)"
        r"|tendon|déchirure|dechirure|desgarro|strappo|ruptur|rotura|rottura|torn\b|broken|whiplash|dislocat|achill|s[ck]lero ?derm",
        r"ibuprof|naprox|diclofen|paracet|tramadol|code[ií]n|morphin|morfin|metamiz|allopurinol|alopurinol|methotrex|metotrex|predni|pain|schmerz|"
        r"antalg|analg|nsaid|\bains\b|\baine\b|\bfans\b|inflam|infiam|entzündungshemm|opioid|opiáce|bisphosphon|bifosfon|novalgin|voltaren"
        r"|tylenol|advil|motrin|aleve|doliprane|efferalgan|dafalgan|percocet|vicodin|nolotil|tachipirina|brufen|dipirona|ben-u-ron|enantyum",
        r"arthros[ck]|artrosc|proth[eè]s|protes|prótes|\btep\b|\bhip\b|knee|hanche|genou|hüft|knie|cadera|rodilla|\banca\b|ginocchio|quadril|"
        r"joelho|m[ée]nis[ck]|osteos[yií]nt|ostéosynth|fixation|fijación|fissazione|fixação|x-ray|radiogra|röntgen|\bacl\b|\blca\b|\bvkb\b|\btkr\b|\bthr\b|"
        r"\btka\b|\btha\b|\bptg\b|\bpth\b|\bptr\b|\bptc\b|\batg\b|infiltra|aspiration|punktion|ponction articulaire|artrocent|fractur|fraktur|frattur|"
        r"fratur|nagelung|clou|clavo|chiodo|kreuzband|ligament|bandscheib|wirbel|vertebr|colonne|columna|coluna|spondyl|artrodes|laminect|schulter|"
        r"shoulder|épaule|hombro|spalla|ombro|karpal|carpal|rotator|hallux|achilles|amputa|metallentf|densitom|dichtemess"
        r"|spinal fusion|\borif\b|intramedull|bunion|coiffe|manguito|cuffia|bone density|dexa|\bbka\b|\baka\b"),
    _condition(  # thyroid
        r"^E0[0-7]", r"th[yi]r[oe]|tiro|tireo|schilddrüs|hashimoto|graves|basedow|bocio|goitre|kropf|gozzo|bócio",
        r"th[yi]rox|tirox|carbimaz|thiamaz|tiamaz|thyroid|schilddrüs|euthyrox"
        r"|synthroid|eutirox|puran", r"th[yi]r[oe]|tiro|tireo|schilddrüs"),
    _condition(  # cancer
        r"^(?:C|D0|D[34])", r"cancer|cáncer|câncer|cancro|krebs|karzinom|carcin|tumou?r|tumeur|leu[kc][aä]?e?mi|leucem|lymphom|linfom|melanom|mélanom|"
        r"myelom|mielom|metast|métast|glioblast|sarkom|sarcom|stadium|stage|estadio|stade|stadio|estádio",
        r"tamoxif|letrozol|capecitab|cisplat|imatinib|methotrex|metotrex|chemo|chimio|quimio|chemio|radioter|zytostat|citost",
        r"mast[ée][ck]t|lumpe[ck]t|tumore[ck]t|prostat|biops|biópsi|chemo|chimio|quimio|chemio|radioth|radioter|strahlen|bone marrow|moelle|knochenmark|"
        r"médula|midollo|medula|rese[ck]|résect|ressec|lobe[ck]t|[ck]ole[ck]t|colect|tumou?r|tumeur|\bpet\b|szintigra|scintigra|gammagra|cintilogra|"
        r"mammogra|mamogra|\bturbt\b|nephre[ck]t|néphrect|nefrect|gastre[ck]t", min_age=30),
    _condition(  # pregnancy and the diseases of women
        r"^(?:O|N[7-9]|E28|D25|D05|C5[0-8])", r"pregnan|schwanger|enceinte|grossesse|embaraz|gravid|incinta|gestac|gestat|gestaz|endometr|menopaus|ménopaus|"
        r"wechseljahr|ovar|eierstock|ovári|fertil|stéril|esteril|sterilit|miscarr|fausse couche|fehlgeburt|aborto|myom|miom|fibroid|fibrome|vagin|"
        r"regelschmerz|dysmen|dismen|\bsop\b|\bpcos\b"
        r"|uter|gebärmutter|pelvic inflam|hot flush",
        r"estradiol|östradiol|contrace|anticoncep|verhütung|pille\b|pilule|píldora|pillola|pílula|\bhrt\b|\bths\b|hormon|folic|folsäure|folique|fólico|"
        r"morning-after|spirale|yasmin|eisen|\biron\b|hierro|\bfer\b|ferro",
        r"caesar|c[eé]s[aá]r|kaiserschnitt|sectio|c-section|\blscs\b|h[yi]stere[ck]t|isterect|amnio[cz]ent|fruchtwasser|curet|kürett|d&c|ausschab|abrasio|"
        r"legrado|raschiamento|\bivg\b|\bive\b|\bfiv\b|\bivf\b|icsi|fivet|ligat|ligad|laquea|smear|frottis|abstrich|citolog|pap test|[ck]olpos[ck]|"
        r"h[yi]steros[ck]|isterosc|obst[eé]tr|vaginal|ovar|ooph|mast[ée][ck]t|mamm|mamog|\bdiu\b|stérilet|conisa|konisa|cerclage|cerchiaggio|miome[ck]t|"
        r"endometr|folicul|follicul|\btah\b"
        r"|pelvi|becken", min_age=14, sex="F"),
    _condition(  # kidneys, bladder and prostate
        r"^(?:N[0-4]|C6[1-8]|R3)", r"kidney|\brein|rénal|niere|riñ[oó]n|\brenal|\brene\b|\brim\b|prostat|próstat|stone|calcul|stein|cálcul|calcol|incontin|inkontin|"
        r"glomerul|dialys|dialis|diális|c[iy]stit|zystit|blase|bladder|vessie|vejiga|vescica|bexiga|urin|harn|erekt|eréct|érect|erectile|(?-i:\b(?:IRC|NI|CNI)\b)"
        r"|nephr|nefr|pyelon|pielon|testic|hoden|\bckd\b",
        r"tamsulos|finaster|sildenaf|viagra|spasmex|diur|furosemi|torasemi|tacrolim|ciclospor|mycophenol|micofenol|immunsuppr|immunosuppr|inmunosupr|imunossupr",
        r"c[iy]stos[ck]|zystosk|blasenspieg|prostat|próstat|\bturp\b|\brtup\b|\brtu\b|tur-p|nephre[ck]t|néphrect|nefrect|lithotri|litotri|dialys|dialis|diális|"
        r"vase[ck]t|kidney|\brein|rénal|niere|riñ[oó]n|\brenal|\brene\b|\brim\b|urofluss|urin|harn|\bturv\b|\bturbt\b"),
    _condition(  # eyes and ears
        r"^H", r"catarac|katarakt|catarat|cataratt|grauer star|grüner star|glau[ck]om|\bmyop|\bmiop|kurzsicht|hyperm|hiperm|weitsicht|astigm|hornhaut|retin|"
        r"rétin|netzhaut|macula|makula|conjun[ck]t|congiunt|bindehaut|strab|schielen|hearing|hör|sourd|surd|sord|taub|gehörlos|audit|otit|tinnit|acouph|"
        r"zumbido|ohrensausen|meni[eè]re|vision|sehstör|visión|vista|visão"
        r"|presby|presbi|\bdmla\b|[kq]u?[ée]rato[ck]|ambl[iy]|uveit|daltoni|farbenblind|cecit|ceguera|cegueira|blind|otospong|otos[ck]ler|ringing",
        r"tropfen|drops|gouttes|gotas|gocce|timolol|latanopr|hydrocort",
        r"catarac|katarakt|catarat|cataratt|corn[eé]a|cornée|hornhaut|córnea|laser|láser|lasik|retin|rétin|netzhaut|vitre[ck]t|grommet|paukenröhr|"
        r"transtymp|cochl|cocle|audiom|hörtest|hearing test|sehtest|eye pressure|tonometr|campo visivo|glau[ck]om|t[iy]mpano|septo|septum|"
        r"tons|amygdal|amigdal|adenoid|turbin"),
    _condition(  # blood
        r"^D[5-7]", r"an[aäeé]mi|sickle|drepanocyt|falciform|sichelzell|thalass|talas|h[aäeé]mophil|hemofil|emofil|thrombo[cz]yt|trombocit|eisenmangel|"
        r"ferrip|ferrop|sideropen|pol[yi][cz][yi]t|neutropen|myelodys|mielodis",
        r"eisen|\biron\b|hierro|\bfer\b|ferro|folic|folsäure|folique|fólico|b12",
        r"blood|blut|\bsang|sangre|sangue|\bfbc\b|\bcbc\b|\bnfs\b|h[aäeé]mogram|emocromo|transfus|bone marrow|knochenmark|moelle|médula|midollo|medula|"
        r"splen|milz"),
    _condition(  # skin and allergy
        r"^(?:L|D22|B35|B86|T78)", r"e[ck]?[cz]ema|ekzem|eczéma|psorias|schuppenflechte|acn[eé]|akne|dermat|neurodermit|urti[ck]ar|nesselsucht|rosa[cz]e|vitil|"
        r"weißfleck|pilz|mycos|micos|rash|ausschlag|sarpullido|éruption|juckreiz|itch|picaz|prurit|allerg|alerg|warz|verru|wart|alopec"
        r"|hives|hidraden|demangeais|scabies",
        r"hydrocort|hidrocort|idrocort|cortison|kortison|cortico|steroid|stéroïd|esteroid|antihist|cetiriz|zyrtec|fenistil|fluconaz|aciclov|biolog"
        r"|claritin|benadryl|aerius|loratad",
        r"skin|cutan|haut|piel|pele|mole\b|grain de beauté|muttermal|lunar|\bneo\b|sinal|wart|verrue|warze|verruga|verruca|cr[iy]o|krio|prick|allerg|alerg"),
)
# entity type -> the field of Condition that its values match. A maker of one of these types reads the others from Context.values.
CONDITION_FIELDS = {"diagnosis_code": "codes", "diagnosis_or_condition": "terms", "medication_name": "drugs", "procedure_or_surgery": "procedures"}


@functools.cache
def _groups(field: str, value: str) -> frozenset[int]:
    """The groups of illnesses (indexes of CONDITIONS) that a health value shows in this field of Condition. The value is read as it is and
    again without accents: the patterns hold the stems of six languages in either spelling."""
    words = f"{value}\n{latin(value)}"
    return frozenset(index for index, condition in enumerate(CONDITIONS) if getattr(condition, field).search(words))


DOSE = "medication_dose"  # its value names its drug ("ramipril 5 mg once a day"), or no drug at all
# What the maker of a health value reads from the sheet (after=): the other values of CONDITION_FIELDS, and the dose for its drug. The name of
# the drug does not read the dose: the dose is made from the name.
HEALTH_READS = {type_id: tuple(other for other in CONDITION_FIELDS if other != type_id) + ((DOSE,) if type_id != "medication_name" else ())
                for type_id in CONDITION_FIELDS}


def of_the_patient(type_id: str, context: Context) -> Callable[[str], bool]:
    """The test of a health value of the type (CONDITION_FIELDS) against the person and the sheet: the value belongs to a group of illnesses
    (CONDITIONS) that the person can have at this age and with this sex, and that every other health value of the person on the sheet shows
    too (HEALTH_READS). A sheet without such a value also takes a value that the table does not know."""
    age, field = age_in_years(context), CONDITION_FIELDS[type_id]
    held = [_groups(CONDITION_FIELDS.get(other, "drugs"), context.values[other].value) for other in HEALTH_READS[type_id] if other in context.values]
    held = [groups for other, groups in zip((other for other in HEALTH_READS[type_id] if other in context.values), held, strict=True)
            if groups or other != DOSE]  # a dose that names no drug ("1-0-1") says nothing
    shown = frozenset(index for index, condition in enumerate(CONDITIONS) if age >= condition.min_age and condition.sex in ("any", context.person.sex)
                      and all(index in groups for groups in held))

    def fits(value: str) -> bool:
        groups = _groups(field, value)
        return bool(groups & shown) or not held and not groups

    return fits


# country -> (the name of the country in its language, its ISO 3166 alpha-3 code)
COUNTRY_NAMES = {
    "US": ("United States", "USA"), "GB": ("United Kingdom", "GBR"), "IE": ("Ireland", "IRL"), "AU": ("Australia", "AUS"), "CA": ("Canada", "CAN"),
    "FR": ("France", "FRA"), "BE": ("Belgique", "BEL"), "CH_FR": ("Suisse", "CHE"), "QC": ("Canada", "CAN"), "ES": ("España", "ESP"),
    "MX": ("México", "MEX"), "AR": ("Argentina", "ARG"), "CO": ("Colombia", "COL"), "DE": ("Deutschland", "DEU"), "AT": ("Österreich", "AUT"),
    "CH_DE": ("Schweiz", "CHE"), "IT": ("Italia", "ITA"), "PT": ("Portugal", "PRT"), "BR": ("Brasil", "BRA"),
}

# Drug names of the English lists that the United States do not use: the drug is albuterol and acetaminophen there (sheet reading of round
# 4: salbutamol on a prescription of a doctor in the United States).
NOT_IN_THE_US = re.compile(r"salbutamol|paracetamol", re.IGNORECASE)


def drug_of_country(name: str, country: str) -> bool:
    """False for a drug name that the country does not use (NOT_IN_THE_US)."""
    return country != "US" or NOT_IN_THE_US.search(name) is None


# ---- the organisation of a sheet and its domain name ----

# The "company" pool of a country holds the organisations of everyday life: small local firms, and also schools, clubs, charities and public
# offices. Documents of the domains of ANY_COMPANY_DOMAINS name such an organisation: as a customer, a supplier, an employer, a party.
ANY_COMPANY_DOMAINS = frozenset({
    "family", "social", "assistant", "media", "company_registry", "payments", "banking", "tax", "payroll", "hr", "recruitment", "insurance", "legal",
    "marketing", "support", "workplace", "compliance", "retail", "logistics", "real_estate", "community", "nonprofit", "research", "immigration",
    "public_admin",
})
# A document of trade names a firm (the maker of a product, the buyer of an order, the company of a register): no school, no club, no charity
# and no public office; a driving school is a firm (reading of round 3: a high school as the maker of a product, a chess club with a VAT number as the company of a
# directory). A document about work names an employer, which can be a school or a hospital, but no club of members.
FIRM_DOMAINS = frozenset({"company_registry", "payments", "banking", "marketing", "support", "compliance", "retail", "logistics", "real_estate"})
EMPLOYER_DOMAINS = frozenset({"payroll", "hr", "recruitment", "workplace", "research", "immigration", "public_admin", "tax", "insurance"})
_MEMBERS_BODY = re.compile(
    r"\bclub|club\b|klub\b|verein\b|\be\. ?V\.|\bassociation|\bsociety\b|\bguild\b|\bleague\b|federation|\bfans?\b|supporters|residents|\bcircolo\b|associazione|"
    r"\bA\.S\.D\.|\bgruppo\b|asociación|\bpeña\b|associação|\bclube\b|grêmio|\bamicale\b|\bcomité\b|syndicat|gewerkschaft|sindicato|sindacato|"
    r"support group|\bscouts?\b|pfadfinder|\bchor\b|\bchoir\b|\bchorale\b|\bcoro\b|old boys|alumni|committee|\bFC\b|\bSV\b|agrupación|cofradía|\bateneo\b|pro loco|"
    r"centro de tradições", re.IGNORECASE)
_INSTITUTION = re.compile(
    r"school|college|universit|academy|nursery|kindergarten|(?<!fahr)schulen?\b|gymnasium|lehranstalt|école|lycée|collège|crèche|escuela|colegio|\binstituto\b|"
    r"universidad|guardería|\bescola\b|universidade|\bcreche\b|faculdade|scuola|\bliceo\b|\bistituto\b|\basilo\b|church|parish|chapel|kirche|pfarr|"
    r"église|paroisse|iglesia|parroquia|igreja|paróquia|chiesa|parrocchia|council\b|\bamt\b|amt\b|behörde|ministeri|landkreis|questura|\bcomune di\b|"
    r"prefettura|mairie|préfecture|ayuntamiento|câmara municipal|prefeitura|\bjunta\b|police|polizei|gendarmerie|carabinieri|tribunal|\bcourt\b|gericht|"
    r"charity|foundation|\btrust\b|stiftung|fondation|fundación|fundação|fondazione|food ?bank|citizens advice|red cross|rotes kreuz|caritas|croix-rouge|"
    r"cruz roja|cruz vermelha|croce rossa|\brescue\b|hilfswerk|volontari|bénévol|voluntari|hospital|krankenhaus|klinikum|hôpital|ospedale|museum|\bmuseo\b|"
    r"musée|\bmuseu\b|library|bibliothek|bibliothèque|biblioteca|verbraucherzentrale|walk-in centre|jobcenter|\bprovincia\b|communauté de communes|"
    r"groupe scolaire|colégio|service départemental", re.IGNORECASE)
# The legal form at the end of the name of a firm: "Gruppo Santoro Holding S.p.A." and "Hospital e Maternidade São Lucas Ltda." are firms.
_LEGAL_FORM = re.compile(r"\b(?:Ltd|Limited|plc|LLP|LLC|Inc|Corp|Pty Ltd|GmbH(?: & Co\. KG)?|AG|KG|SE|SAS?|S\.A\.S?|SARL|S\.r\.l|S\.p\.A|S\.L|Ltda|Lda|"
                         r"S\.A\. de C\.V)\.?$")


def _is_firm(name: str) -> bool:
    """True if an organisation of the company pool is a firm: its name ends with a legal form, or names no club, school, charity or office."""
    return bool(_LEGAL_FORM.search(name)) or not _MEMBERS_BODY.search(name) and not _INSTITUTION.search(name)
# domain -> the words of a company name of its trade. A document of such a domain names only a firm of the trade; a domain that stands neither here
# nor in ANY_COMPANY_DOMAINS names no small local firm.
# Whole words where a part of a word misleads: "Webb", "Weber", "francophone", "Technik", "Techniques", "Information Centre" name no such firm,
# and a school, a club or a society with "computer" or "technologie" in its name is no firm.
_TECHNOLOGY_FIRM = re.compile(r"^(?!.*\b(?:club|college|institut[oe]?|society|centre|lehranstalt|universi\w+|faculdade)\b)(?!.*schule).*"
                              r"(?:comput|informati[qc]|informatik|\bIT\b|software|\bweb\b|digital|t[eé]l[eé]com|\bt[eé]l[eé]ph|\btelef|\bphone|móvil|handy|"
                              r"ele[ck]tr[oó]ni|électroni|\btechnolog|\btech\b|\btecno)", re.IGNORECASE)
_HEALTH_FIRM = re.compile(r"pharma|farm[aá]c|apothek|dent|zahn|clini|clín|klinik|[oó]pti[ck]|optom|vétérin|veterin|tierarzt|physio|fisio|kiné|santé|salud|saúde|health",
                          re.IGNORECASE)
_TELECOM_FIRM = re.compile(r"t[eé]l[eé]com|\bt[eé]l[eé]ph|\btelef|\bphone|móvil|handy|mobilfunk|internet|breitband|broadband|\bfib[er]{2}\b|\bfibra\b", re.IGNORECASE)
COMPANY_TRADES = {
    "health": _HEALTH_FIRM, "pharmacy": re.compile(r"pharma|farm[aá]c|apothek|drogar|chemist", re.IGNORECASE), "telecom": _TELECOM_FIRM,
    "automotive": re.compile(r"\bauto(?!mn|nom|mat|bus|rit|pist|car)|garage(?! doors)|\bcars?\b|motor|taller|officina|carross|pneu|tyre|\btire|reifen|\bkfz|werkstatt", re.IGNORECASE),
    "travel": re.compile(r"hotel|hôtel|hostal|auberge|gasthof|\bpensi[oó]n\b|pousada|albergo|restaur|bistro|brasserie|trattoria|pizzer|taxi|reise|viaje|viagen|voyage|travel",
                         re.IGNORECASE),
    "utilities": re.compile(r"plumb|plomb|fontaner|idraulic|canaliza|installat|ele[ck]tri|électri|eletri|heating|chauffage|heizung|sanit|\bgas\b|\bgaz\b", re.IGNORECASE),
    "education": re.compile(r"school|école|escuela|escola|schule|scuola|academ|akadem|tutor|nachhilfe", re.IGNORECASE),
    **dict.fromkeys(("software", "devops", "security", "it_helpdesk", "adtech", "smart_home", "llm_ops"), _TECHNOLOGY_FIRM),
}
# domain -> its trade in the record "trade_firms" of the country files. The trades of that record: one list of invented firms each.
TRADE_OF_DOMAIN = {"health": "health", "pharmacy": "pharmacy", "telecom": "telecom", "automotive": "automotive", "travel": "travel", "utilities": "utilities",
                   "education": "education"} | dict.fromkeys(("software", "devops", "security", "it_helpdesk", "adtech", "smart_home", "llm_ops"), "software")
TRADES = tuple(dict.fromkeys(TRADE_OF_DOMAIN.values()))
if set(TRADE_OF_DOMAIN) != set(COMPANY_TRADES):
    raise ValueError("TRADE_OF_DOMAIN and COMPANY_TRADES name other domains")


@functools.cache
def trade_firms(country: str, trade: str) -> tuple[str, ...]:
    """The invented firms of a trade in a country: the record "trade_firms" of the country file."""
    return tuple(json.loads((WIDE_POOLS / f"{country}.json").read_text())["lists"][TRADE_FIRMS]["names"][trade])


# A company name that holds the name of its owner: a title before a name ("Zahnarztpraxis Dr. Vogel", "Carnicería Don Ernesto"), or a given
# name and a surname ("Canalizações Rui Pereira", "Modista Carmen Vidal"). By the taxonomy the name of the person is a PERSON_NAME span and no
# ORGANIZATION span covers it, so such a name is no ORGANIZATION value (the lead's decision D28; the one certain closed-class label error
# of the pilot 3 sample). A school, a hospital, a foundation or a club that is named in memory of a person stays an organisation.
OWNER_TITLE = re.compile(r"(?<!\w)(?:Dr|Dra|Dott|Avv|Ing|Prof|Me|Maître|Mag|Lic|Don|Doña|Dona|Dom)\.?\s+(?!Bosco\b)[A-ZÀ-Ý]|(?:Dr|Dott)\.ssa\s")  # Don Bosco: a saint
_NAME_WORD = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*")


def names_its_owner(name: str, given_names: frozenset[str], surnames: frozenset[str]) -> bool:
    """True if a company name holds the name of its owner (OWNER_TITLE, or a given name of the pool before a surname of the pool) and is no
    institution or club (_INSTITUTION, _MEMBERS_BODY)."""
    if _INSTITUTION.search(name) or _MEMBERS_BODY.search(name):
        return False
    words = _NAME_WORD.findall(name)
    return bool(OWNER_TITLE.search(name)) or any(given in given_names and family in surnames for given, family in zip(words, words[1:], strict=False))


def pool_names(pools: dict) -> tuple[frozenset[str], frozenset[str]]:
    """The given names and the surnames of the pools of a country, for names_its_owner."""
    return frozenset((*pools["given_female"], *pools["given_male"])), frozenset(pools["surname"])


@functools.cache
def _without_owner_names(companies: tuple[str, ...], given_female: tuple[str, ...], given_male: tuple[str, ...], surnames: tuple[str, ...]) -> tuple[str, ...]:
    """The companies of a pool without those that hold the name of their owner, by the name pools of the country. Read once per pool."""
    given_names, family_names = frozenset((*given_female, *given_male)), frozenset(surnames)
    return tuple(name for name in companies if not names_its_owner(name, given_names, family_names))


# A document about goods names the firm that makes or sells them: no firm of a service that makes no goods (sheet reading of round 4: a hair
# salon as the maker of a product with a model number and an EAN).
GOODS_DOCUMENTS = re.compile(r"product|price_list|parts_catalogue|stock_list|article_master|inventory_export|pick_list|purchase_order|edi_order")
_SERVICE_FIRM = re.compile(
    r"friseur|salon\b|coiff|peluquer|parrucch|cabeleir|\bhair|barber|barbear|restaur|bistro|brasserie|trattoria|pizzer|caf[eé]\b|\bbar\b|kneipe|gasthof|hotel|hôtel|"
    r"taxi|fahrschule|auto-école|autoescuela|autoscuola|driving school|reinigung|nettoyage|limpieza|pulizie|limpeza|cleaning|praxis|kanzlei|cabinet\b|"
    r"studio legale|bufete|notar|physio|fisio|kiné|kosmetik|esthétique|estética|estetica|beauty|nail|massage|yoga|fitness|\bgym\b|tanz|danse|\bdance|"
    r"musikschule|nachhilfe|tutor|kindergarten|crèche|guardería|bestatt|funeral|funerar|pompes funèbres|immobili|real estate|estate agent|inmobiliaria|"
    r"reisebüro|travel|voyages|viajes|viagens|consult|steuerber|comptab|contab|account|versicher|assur|insur|seguros", re.IGNORECASE)


def companies_for(context: Context) -> list[str]:
    """The companies that a document of the domain of the context names: every organisation of the country pool where documents name any
    kind of them (ANY_COMPANY_DOMAINS), without the clubs in a document about work (EMPLOYER_DOMAINS) and without every organisation that
    is no firm in a document of trade (FIRM_DOMAINS); else the companies of the pool whose name shows the trade of the domain
    (COMPANY_TRADES) and the firms of that trade of the wide pools (trade_firms: 15 or more per trade and country). A document of trade about
    goods (GOODS_DOCUMENTS) names no service firm. A value that is made
    outside a sheet takes every company of the country pool. Empty for a domain that names no small local firm. No company that holds the
    name of its owner (names_its_owner)."""
    pools, goods = context.pools, GOODS_DOCUMENTS.search(context.document_type) is not None
    companies = _without_owner_names(tuple(pools["company"]), tuple(pools["given_female"]), tuple(pools["given_male"]), tuple(pools["surname"]))
    return list(_of_domain(companies, context.country, context.domain, goods))


@functools.cache
def _of_domain(companies: tuple[str, ...], country: str, domain: str, goods: bool) -> tuple[str, ...]:
    """The companies of a pool that a document of the domain names (companies_for); `goods`: the document is about goods. Read once per
    pool, domain and kind of document: the tests of the names over the whole pool took most of the time of a value with a company."""
    if domain in FIRM_DOMAINS:
        return tuple(name for name in companies if _is_firm(name) and not (goods and _SERVICE_FIRM.search(name)))
    if domain in EMPLOYER_DOMAINS:
        return tuple(name for name in companies if _LEGAL_FORM.search(name) or not _MEMBERS_BODY.search(name))
    if not domain or domain in ANY_COMPANY_DOMAINS:
        return companies
    if domain not in COMPANY_TRADES:
        return ()
    of_trade = [name for name in companies if COMPANY_TRADES[domain].search(name)]
    return tuple(dict.fromkeys((*of_trade, *trade_firms(country, TRADE_OF_DOMAIN[domain]))))


# Domains whose lists of persons are the list of one organisation (the staff of one employer, the pupils of one school, the patients of one
# ward): the name of an organisation is no column of such a list (a payroll register does not name another employer in each row), and every
# row shows the same organisation (one e-mail domain in a staff directory).
ONE_ORGANISATION_DOMAINS = frozenset({"hr", "payroll", "education", "health", "pharmacy", "police", "compliance", "it_helpdesk", "workplace", "military"})


def own_companies(context: Context) -> list[str]:
    """The pooled companies that can stand for the organisation of a document whose sheet names none, of a trade that a document of the domain
    names (companies_for). In a domain of ONE_ORGANISATION_DOMAINS the one company of the document: the same for every person and every row
    (drawn from the document type, the country and the date). Else the one company of the person (owned), so that every value of the person
    shows the same firm, in every maker module; for a further row of a record set (Context.column is set) every such company: the value is
    drawn for the row, so that it can be written like the first row of its column. Unfit when no pooled company fits the domain."""
    companies = companies_for(context)
    if not companies:
        raise Unfit(f"a document of the domain {context.domain!r} names no company of the pool, and the sheet holds no organisation")
    if context.domain in ONE_ORGANISATION_DOMAINS:
        seed = f"organisation|{context.document_type}|{context.country}|{context.today.isoformat()}"
        return [random.Random(int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "big")).choice(companies)]
    return companies if context.column else [owned(context.person, "organisation").choice(companies)]


ORGANISATION_TYPES = tuple(entity_type.id for entity_type in taxonomy.entity_types_of("ORGANIZATION") if entity_type.source in ("sheet", "pool"))
# country -> the top-level domains of its organisations; a domain under the reserved ".example" stands for a quarter of them
ORGANISATION_TLDS = {
    "US": ("com", "com", "net", "example"), "GB": ("co.uk", "co.uk", "com", "example"), "IE": ("ie", "ie", "com", "example"),
    "AU": ("com.au", "com.au", "au", "example"), "CA": ("ca", "ca", "com", "example"), "FR": ("fr", "fr", "com", "example"),
    "BE": ("be", "be", "com", "example"), "CH_FR": ("ch", "ch", "com", "example"), "QC": ("ca", "qc.ca", "com", "example"),
    "ES": ("es", "es", "com", "example"), "MX": ("com.mx", "mx", "com", "example"), "AR": ("com.ar", "com.ar", "com", "example"),
    "CO": ("com.co", "co", "com", "example"), "DE": ("de", "de", "com", "example"), "AT": ("at", "at", "com", "example"),
    "CH_DE": ("ch", "ch", "com", "example"), "IT": ("it", "it", "com", "example"), "PT": ("pt", "pt", "com", "example"),
    "BR": ("com.br", "com.br", "com", "example"),
}
# Words of an organisation name that its domain name leaves out: legal forms, articles and prepositions of three letters or more.
DOMAIN_STOP_WORDS = frozenset(
    "gmbh ag kg sas sarl sasu srl sprl spa ltd plc llp llc inc corp pty lda ltda limited the and for des del der die das und von les los las dos della delle "
    "degli für pour para com con".split())
DOMAIN_WORDS_KEPT = 2  # the first words of the name that the domain label holds ("Café de la Place" -> cafe-place)


def sheet_organisation(context: Context) -> str | None:
    """The name of the organisation that the sheet already holds: the ORGANIZATION piece of the first value of ORGANISATION_TYPES. None when the
    sheet holds no organisation. A maker that calls this registers ORGANISATION_TYPES with after=."""
    for entity_type_id in ORGANISATION_TYPES:
        made = context.values.get(entity_type_id)
        for part in pieces(entity_type_id, made) if made is not None else ():
            if part.label_class == "ORGANIZATION":
                return made.text[part.start:part.end]
    return None


def organisation_domain(name: str, country: str) -> str:
    """The domain name of an organisation of a country, made from its name: its first words of three letters or more without legal form, article
    and preposition, under a top-level domain of the country or under ".example". The same at every call, so that the e-mail address and the
    website of one organisation agree. Unfit when the name gives no word."""
    words = [word for word in (ascii_lower(part) for part in re.split(r"\W+", name)) if len(word) > 2 and word not in DOMAIN_STOP_WORDS]
    if not words:
        raise Unfit(f"no domain name can be made from the organisation name {name!r}")
    rng = random.Random(int.from_bytes(hashlib.sha256(f"domain|{country}|{name}".encode()).digest()[:8], "big"))
    return f"{rng.choice(('-', '-', '')).join(words[:DOMAIN_WORDS_KEPT])}.{rng.choice(ORGANISATION_TLDS[country])}"


# ---- the home address ----

# The entity types that give the street address of a person. A person has a PO box or a street address on one sheet, not both (the lead's
# decision D10), unless the document type is about the addresses where mail goes.
STREET_TYPES = ("postal_address_full", "street_address_line", "address_unit", "address_structured_syntax")
MAILING_DOCUMENTS = re.compile(r"move_notification|address_book|shipping_label|consignment_note|subscriber_request|mailing_list|customer_record|returns_form")


def one_postal_address(type_id: str, context: Context) -> None:
    """Unfit for a PO box beside a street address of the person on the sheet, and for a street address beside a PO box, in a document type
    that is not about mailing addresses. A maker that calls this registers the other types with after=."""
    others = STREET_TYPES if type_id == "po_box" else ("po_box",)
    if any(other in context.values for other in others) and not MAILING_DOCUMENTS.search(context.document_type):
        raise Unfit(f"{type_id}: the person has a {'street address' if type_id == 'po_box' else 'PO box'} on the sheet; a document of this type shows one of them")


# The reads of makers.AFTER that only keep two values of one person from a contradiction: the reader needs no source value. A sheet builder does
# not put such a value on the sheet for the reader. What makers.AFTER lists beside them is a real source (the drug of a dose, the organisation
# of a mailbox).
AGREEMENT_READS = {
    **HEALTH_READS, DOSE: tuple(other for other in CONDITION_FIELDS if other != "medication_name"),
    "employment_status": (*WORK_FACTS, "benefit_received", "legal_capacity_status", "care_or_custody_facility_name"),
    "occupation_or_job_title": STATUS_READS, "salary_or_income": STATUS_READS, "legal_capacity_status": (*WORK_FACTS, "employment_status"),
    "benefit_received": (*WORK_FACTS, "employment_status"), "care_or_custody_facility_name": (*WORK_FACTS, "employment_status"),
    "nationality_or_citizenship": taxonomy.CITIZEN_TYPES,
    "person_signature_block": WORK_VALUES, "po_box": STREET_TYPES, **dict.fromkeys(STREET_TYPES, ("po_box",)),
    # a full address without its postal code holds the town and writes the street in its own way: not beside a town or a street value of the person
    "postal_address_full": ("po_box", "city", "street_address_line", "address_unit"),
}


POSTCODE_SHAPE = {
    "US": r"\d{5}", "GB": r"[A-Z]{1,2}\d[A-Z\d]? \d[ABD-HJLNP-UW-Z]{2}", "IE": r"(?:[AC-FHKNPRTV-Y]\d{2}|D6W)(?: [0-9AC-FHKNPRTV-Y]{4})?", "AU": r"\d{4}",
    "CA": r"[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTV-Z] \d[ABCEGHJ-NPRSTV-Z]\d", "QC": r"[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTV-Z] \d[ABCEGHJ-NPRSTV-Z]\d",
    "FR": r"\d{5}", "BE": r"\d{4}", "CH_FR": r"\d{4}", "CH_DE": r"\d{4}", "ES": r"(?:0[1-9]|[1-4]\d|5[0-2])\d{3}", "MX": r"\d{5}",
    "AR": r"[A-HJ-NP-Z]\d{4}(?:[A-Z]{3})?|\d{4}", "CO": r"\d{6}", "DE": r"\d{5}", "AT": r"\d{4}", "IT": r"\d{5}", "PT": r"\d{4}-\d{3}", "BR": r"\d{5}-\d{3}",
}
EIRCODE_CHARACTERS = "0123456789ACDEFHKNPRTVWXY"
# The routing keys of Dublin. The place pool holds one Dublin entry among its 186 places; about a quarter of the people of Ireland live there.
DUBLIN, DUBLIN_SHARE = "Dublin", 0.25
DUBLIN_KEYS = ("D01", "D02", "D03", "D04", "D05", "D06", "D6W", "D07", "D08", "D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D20",
               "D22", "D24")
# country -> the ways to write street and house number. A Colombian number is the cross street and the distance ("93-47").
STREET_LINES = {
    "US": ("{number} {street}",), "GB": ("{number} {street}",), "IE": ("{number} {street}",), "AU": ("{number} {street}",), "CA": ("{number} {street}",),
    "FR": ("{number} {street}", "{number}, {street}"), "QC": ("{number}, {street}", "{number} {street}"), "BE": ("{street} {number}",),
    "CH_FR": ("{street} {number}",), "ES": ("{street} {number}", "{street}, {number}"), "MX": ("{street} {number}",), "AR": ("{street} {number}",),
    "CO": ("{street} # {number}",), "DE": ("{street} {number}",), "AT": ("{street} {number}",), "CH_DE": ("{street} {number}",),
    "IT": ("{street} {number}", "{street}, {number}"), "PT": ("{street} {number}", "{street}, {number}"), "BR": ("{street}, {number}",),
}
LONG_HOUSE_NUMBERS = frozenset({"US", "CA", "AU", "QC", "MX", "AR", "BR"})  # house numbers above 240 are common
NUMBER_SUFFIX_SHARE = 0.05  # of the house numbers: 12A, 12 bis, 12a
NUMBER_SUFFIXES = {"FR": ("A", "B", " bis", " ter"), "BE": ("A", "B", " bis"), "IT": ("/A", "/B", " bis"), "ES": ("A", "B", " bis"), "DE": ("a", "b", "c"),
                   "AT": ("a", "b"), "CH_DE": ("a", "b")}
OTHER_NUMBER_SUFFIXES = ("A", "B")
NO_NUMBER_COUNTRIES, NO_NUMBER_SHARE = frozenset({"ES", "MX", "AR"}), 0.04  # "Calle Mayor s/n"
MEXICAN_COLONIAS = ("Centro", "Las Flores", "San Rafael", "Jardines del Sur", "Lomas Verdes", "El Mirador", "Santa María", "La Esperanza", "Buenos Aires",
                    "Benito Juárez")  # names that many Mexican towns have
COLONIA = "colonia "  # the head word of a Mexican quarter in the place links
# country -> (the share of the plain street lines that show the unit, flat, floor or door after the street line as patterns of fill_pattern).
# A country of this table gives every home with a house number a unit: the line with its unit (address_unit) always shows it.
HOME_UNITS = {
    "US": (0.15, (", Apt Z{A|B|C|D}", ", Apt. Z#", ", Apt Z##", ", Unit Z#", ", Suite Z##")),
    "GB": (0.15, (", Flat Z", ", Flat Z#", ", Flat Z{A|B|C}")), "IE": (0.15, (", Apt Z", ", Apt Z#", ", Flat Z")),
    "AU": (0.15, (", Unit Z", ", Unit Z#", ", Apt Z#")), "CA": (0.15, (", Apt Z#", ", Unit Z#", ", Suite Z##")),
    "FR": (0.08, (", Bât. {A|B|C|D}, Ne étage", ", Appt Z#", ", Bât. {A|B|C}, appt Z#", ", esc. {A|B|C}, Ne étage", ", Ne étage, porte {gauche|droite}")),
    "QC": (0.08, (", app. Z", ", app. Z#", ", bureau Z##")), "BE": (0.15, (" bte Z", " bte Z#")),
    "ES": (0.3, (", Zº {A|B|C|D}", ", Zº izda.", ", Zº dcha.", ", Zº, puerta Z", ", bajo {A|B|C}", ", piso Zº, puerta {A|B|C|D}")),
    "AR": (0.3, (", Depto Z", ", Piso Z Dpto {A|B|C|D}", ", Z° {A|B|C|D}", ", PB {A|B}", ", Piso Z, Depto Z")),
    "CO": (0.3, (", Apto Z##", ", Apto Z#", ", Torre Z Apto Z##")), "DE": (0.05, (", N. OG", ", Z. Stock")), "CH_DE": (0.05, (", N. OG", ", Z. Stock")),
    "AT": (0.2, (", Stiege Z, Top Z#", ", Top Z#", "/Z/Z#", "/Top Z#", ", Stiege Z, Tür Z#")),
    "IT": (0.1, (", scala {A|B|C}, int. Z", ", int. Z#", ", piano Z, int. Z", ", scala {A|B}, piano Z")),
    "PT": (0.3, (", Z.º Esq.", ", Z.º Dto.", ", Z.º Frente")),
    "BR": (0.25, (", bloco {A|B|C|D}, apto Z##", ", apto Z#", ", ap. Z##", ", bl. {A|B|C} ap. Z#", ", casa Z")),
}
# The special formats of postal_address_full in the taxonomy: a home without a street line of street and number.
HOUSE_NAME, LIEU_DIT, LANDMARK = "GB/IE house name without a number", "FR lieu-dit", "CO/MX landmark address"
BRAZILIAN_RURAL, RURAL_ROUTE, MILITARY_MAIL = "BR rural", "US rural route", "US military mail"
RURAL_LOT, PARCEL_LOCKER = "AU rural lot", "DE parcel locker (the Postnummer is CUSTOMER_ID)"
NO_TOWN_LINE = frozenset({LANDMARK, BRAZILIAN_RURAL})  # these forms name no town and no postal code
# Military mail: (the post office, the region code, the first three digits of its ZIP codes)
MILITARY_POSTS = (("APO", "AE", ("090", "091", "092", "094", "096", "097")), ("APO", "AP", ("962", "963", "964", "965")), ("FPO", "AP", ("966",)),
                  ("APO", "AA", ("340",)))
# country -> (special format, its share of the homes)
SPECIAL_HOMES = {
    "GB": ((HOUSE_NAME, 0.03),), "IE": ((HOUSE_NAME, 0.08),), "FR": ((LIEU_DIT, 0.02),), "CO": ((LANDMARK, 0.02),), "MX": ((LANDMARK, 0.02),),
    "BR": ((BRAZILIAN_RURAL, 0.02),), "US": ((RURAL_ROUTE, 0.02), (MILITARY_MAIL, 0.005)), "AU": ((RURAL_LOT, 0.02),), "DE": ((PARCEL_LOCKER, 0.015),),
}
_unknown = {special for specials in SPECIAL_HOMES.values() for special, _ in specials} - set(map(taxonomy.description_of, taxonomy.verified_formats("postal_address_full")))
if _unknown:
    raise ValueError(f"postal_address_full: no verified format named {sorted(_unknown)}")


@dataclass(frozen=True)
class Area:
    """Where a place of the place pool lies. A field is empty where the country or the place has no such unit."""

    region: str  # the name of its state, county, département, province or canton: the level that a form of the country names as the region of a home
    code: str  # the code of that region as forms write it (OH); for Italy the code of the province of the place (MI)
    around: tuple[str, ...]  # the names of the wider regions that hold the region (Bretagne, England, Leinster, Québec)
    county: str  # the unit between the town and the region, with its head word (Franklin County, arrondissement de Lille)
    quarters: tuple[str, ...]  # quarters or neighbourhoods inside the town


NOWHERE = Area("", "", (), "", ())  # a military post office lies in no region
# A country key that is one first-level region of its state: every home of the key lies in it. The regions of the place links of Québec (Estrie,
# Montérégie) are below the first level, and the links name nothing around them.
WHOLE_KEY_REGION = {"QC": "Québec"}


@dataclass(frozen=True)
class Home:
    """The home address of a person: what it is, apart from how its street line is written."""

    street: str  # the name of the street; for a special form its whole first line ("Rose Cottage, Mill Lane", "RR 2 Box 15")
    number: str  # the house number; "" for a street without numbers ("s/n") and for a special form
    extra: str  # what always follows street and number (", Col. Centro" in Mexico)
    unit: str  # flat, floor or door as it follows the street line (", Apt 4B"); "" for a country without units, a street without numbers, a special form
    shows_unit: bool  # the plain street line and the full address show the unit
    place: dict  # city, postcode and region: an entry of the place pool, or the post office of military mail
    postcode: str  # the postal code in full: an Eircode with its unique part, an Argentine code with its three letters
    special: str  # the description of the special format of postal_address_full; "" for a home with street and number
    area: Area  # where the place lies: every region, county and district value of the person comes from here
    quarter: str  # the one quarter of the town in which the home lies; "" for a town without quarters and for a special form


@functools.cache
def _links(country: str) -> tuple[dict[tuple[str, str], dict], dict[str, tuple[str, ...]], dict[str, list[str]]]:
    """The record "place_links" of a country file: (town, postal code of the place pool) -> its link, name of a region -> its codes, name of a
    region -> the names of the regions around it."""
    record = json.loads((WIDE_POOLS / f"{country}.json").read_text())["lists"][PLACE_LINKS]
    codes: dict[str, tuple[str, ...]] = {}
    for code, name in record["regions"]["codes"].items():
        codes[name] = (*codes.get(name, ()), code)
    return {(place["city"], place["postcode"]): place for place in record["places"]}, codes, record["regions"]["around"]


def first_level_code(country: str, lies: Area) -> str:
    """The letter code of the region of a home when the code names that region itself (OH for Ohio). "" where the region has the codes of
    its smaller units (the provinces of an Italian region: MI lies in Lombardia): such a code names a unit below the first level."""
    return lies.code if len(_links(country)[1].get(lies.region, ())) == 1 else ""


def area(country: str, place: dict) -> Area:
    """Where a place of the place pool lies. KeyError for a place without a link. The code is the one code of the region; where a region has the
    codes of its smaller units (the provinces of an Italian region), it is the code that the place pool gives for the place."""
    links, codes, around = _links(country)
    link = links[place["city"], place["postcode"]]
    of_region = codes.get(link["region"], ())
    code = of_region[0] if len(of_region) == 1 else place["region"] if place["region"] in of_region else ""
    wider = (*around.get(link["region"], ()), *((WHOLE_KEY_REGION[country],) if country in WHOLE_KEY_REGION else ()))
    return Area(link["region"], code, wider, link["county"], tuple(link["quarters"]))


@functools.cache
def _places(country: str, places: tuple[tuple[str, str], ...]) -> tuple[int, ...]:
    """The indexes of the places (town, postal code) whose postal code has the shape of the country and whose link says where they lie."""
    shape, linked = re.compile(POSTCODE_SHAPE[country]), _links(country)[0]
    return tuple(index for index, place in enumerate(places) if shape.fullmatch(place[1]) and place in linked)


def _home_place(rng: random.Random, context: Context) -> dict:
    """A place of the pool whose postal code has the shape of the country and that has a link. Dublin gets its share of the Irish homes."""
    places = context.pools["place"]
    usable = [places[index] for index in _places(context.country, tuple((place["city"], place["postcode"]) for place in places))]
    dublin = [place for place in usable if place["city"] == DUBLIN] if context.country == "IE" else []
    return rng.choice(dublin) if dublin and rng.random() < DUBLIN_SHARE else rng.choice(usable)


def _full_postcode(rng: random.Random, country: str, place: dict) -> str:
    """The postal code of a home. An Eircode names one address: every home gets its own unique part, and a home in Dublin one of
    the routing keys of Dublin. The pool often holds only the letter and four digits of an Argentine code."""
    code = place["postcode"]
    if country == "IE":
        key = rng.choice(DUBLIN_KEYS) if place["city"] == DUBLIN else code.split()[0]
        return f"{key} {token(rng, EIRCODE_CHARACTERS, 4)}"
    if country == "AR" and len(code) == 5:
        return code + token(rng, string.ascii_uppercase, 3)
    return code


def _house_number(rng: random.Random, country: str) -> str:
    """A house number of the country; "" for a street without numbers. A Colombian number is the cross street and the distance."""
    if country == "CO":
        return f"{rng.randint(1, 120)}-{rng.randint(1, 99)}"
    if country in NO_NUMBER_COUNTRIES and rng.random() < NO_NUMBER_SHARE:
        return ""
    number = rng.randint(1, 240) if country not in LONG_HOUSE_NUMBERS or rng.random() < 0.5 else rng.randint(241, 9999)
    suffix = rng.choice(NUMBER_SUFFIXES.get(country, OTHER_NUMBER_SUFFIXES)) if rng.random() < NUMBER_SUFFIX_SHARE else ""
    return f"{number}{suffix}"


@functools.cache
def _address_parts(country: str) -> dict[str, list[str]]:
    """The names in the special forms of a home of a country, by stratum: the record "address_parts" of the country file."""
    return json.loads((WIDE_POOLS / f"{country}.json").read_text())["lists"][ADDRESS_PARTS]["names"]


def _special_line(rng: random.Random, country: str, special: str, street: str) -> str:
    """The first line of a home of a special form. The house names, the lieux-dits, the roads, the landmarks and the highway numbers come from
    the address parts of the country file."""
    if special == HOUSE_NAME:
        return f"{rng.choice(_address_parts(country)['house_names'])}, {street}"
    if special == LIEU_DIT:
        return f"Lieu-dit {rng.choice(_address_parts(country)['lieux_dits'])}"
    if special == LANDMARK:
        return f"Km {rng.randint(1, 45)} {rng.choice(_address_parts(country)['landmark_roads'])}, {rng.choice(_address_parts(country)['landmarks'])}"
    if special == BRAZILIAN_RURAL:
        return f"Rodovia {rng.choice(_address_parts(country)['federal_highways'])}, km {rng.randint(2, 890)}"
    if special == RURAL_ROUTE:
        return f"RR {rng.randint(1, 9)} Box {rng.randint(1, 480)}"
    if special == MILITARY_MAIL:
        return rng.choice((f"PSC {rng.randint(1, 999)} Box {rng.randint(1, 9999)}", f"Unit {rng.randint(1000, 9999)} Box {rng.randint(1, 9999)}"))
    if special == RURAL_LOT:
        return f"Lot {rng.randint(1, 120)} {street}"
    if special == PARCEL_LOCKER:
        return f"Packstation {rng.randint(100, 999)}"
    raise ValueError(f"no first line for the special home {special!r}")


def home(context: Context) -> Home:
    """The home address of the person: the same at every call for the person."""
    rng, country = owned(context.person, "home_address"), context.country
    street, place, roll = rng.choice(context.pools["street"]), _home_place(rng, context), rng.random()
    postcode, lies = _full_postcode(rng, country, place), area(country, place)
    for special, share in SPECIAL_HOMES.get(country, ()):
        if roll < share:
            if special == MILITARY_MAIL:
                office, region, starts = rng.choice(MILITARY_POSTS)
                postcode = rng.choice(starts) + random_digits(rng, 2)
                place, lies = {"city": office, "postcode": postcode, "region": region}, NOWHERE
            return Home(_special_line(rng, country, special, street), "", "", "", False, place, postcode, special, lies, "")
        roll -= share
    number, (shown, patterns) = _house_number(rng, country), HOME_UNITS.get(country, (0.0, ()))
    unit = fill_pattern(rng, rng.choice(patterns)) if patterns and number else ""
    shows_unit, quarter, extra = rng.random() < shown, rng.choice(lies.quarters) if lies.quarters else "", ""
    if country == "MX":  # a Mexican address names the colonia: a quarter of the town, or a common colonia name where the link holds none
        colonia = quarter.removeprefix(COLONIA) if quarter.startswith(COLONIA) else rng.choice(MEXICAN_COLONIAS)
        quarter, extra = COLONIA + colonia, f", Col. {colonia}"
    return Home(street, number, extra, unit, shows_unit, place, postcode, "", lies, quarter)


def street_line(way: Way, context: Context, home_address: Home, with_unit: bool) -> str:
    """The first line of a home address: street and house number in a way of the country, what always follows them, and the unit
    when asked. The person owns the way on a first row."""
    pattern = way.pick(STREET_LINES[context.country], rng=owned(context.person, "street_line_way"))
    if home_address.special:
        return home_address.street
    line = pattern.format(number=home_address.number, street=home_address.street) if home_address.number else f"{home_address.street} s/n"
    return line + home_address.extra + (home_address.unit if with_unit else "")


def latin(text: str) -> str:
    """The text without accents, in the same case: 'Strauß' -> 'Strauss', 'Yıldız' -> 'Yildiz', 'Ðorđević' -> 'Dordevic'."""
    folded = unicodedata.normalize("NFKD", text.translate(LATIN_LETTERS))
    return "".join(char for char in folded if not unicodedata.combining(char))


def ascii_lower(text: str) -> str:
    """The lower-case ASCII letters and digits of a text, as they stand in an account name or a domain name."""
    return "".join(char for char in latin(text).lower() if char.isascii() and char.isalnum())


def token(rng: random.Random, alphabet: str, length: int) -> str:
    return "".join(rng.choice(alphabet) for _ in range(length))


def random_digits(rng: random.Random, length: int) -> str:
    return token(rng, string.digits, length)


def fill(rng: random.Random, pattern: str, classes: dict[str, str] = FILL_CLASSES) -> str:
    """The pattern with a random character for each character that names a class ('#' a digit, '%' a digit from 1 to 9,
    '@' a capital letter). Every other character stays."""
    return "".join(rng.choice(classes[char]) if char in classes else char for char in pattern)


def cut(text: str, sizes: Sequence[int]) -> list[str]:
    """The text in groups of these sizes."""
    if sum(sizes) != len(text):
        raise ValueError(f"{text!r} does not have {sum(sizes)} characters")
    starts = [sum(sizes[:index]) for index in range(len(sizes))]
    return [text[start:start + size] for start, size in zip(starts, sizes, strict=True)]


def in_groups(text: str, size: int, separator: str = " ") -> str:
    """The text in groups of `size` characters; the last group holds the rest."""
    return separator.join(text[start:start + size] for start in range(0, len(text), size))


def uuid4(rng: random.Random) -> str:
    """A random UUID (version 4) in lower case."""
    text = f"{rng.getrandbits(128):032x}"
    return "-".join((text[:8], text[8:12], "4" + text[13:16], rng.choice("89ab") + text[17:20], text[20:]))


def weighted(number: str, weights: Iterable[int]) -> int:
    """The sum of digit x weight over a string of digits."""
    return sum(int(digit) * weight for digit, weight in zip(number, weights, strict=True))


def luhn_digit(body: str) -> str:
    """The digit that makes body + digit pass the Luhn check."""
    total = sum(sum(divmod(int(digit) * (2 if index % 2 == 0 else 1), 10)) for index, digit in enumerate(reversed(body)))
    return str(-total % 10)


def iso7064_mod11_10_digit(body: str) -> str:
    """The ISO 7064 MOD 11,10 check digit of a string of digits (German Steuer-ID and USt-IdNr.)."""
    product = 10
    for char in body:
        total = (int(char) + product) % 10 or 10
        product = 2 * total % 11
    return str((11 - product) % 10)


def base58(raw: bytes) -> str:
    """The bytes as a number in base 58; each leading zero byte is a '1'."""
    number, text = int.from_bytes(raw, "big"), ""
    while number:
        number, rest = divmod(number, 58)
        text = BASE58[rest] + text
    return "1" * (len(raw) - len(raw.lstrip(b"\0"))) + text


def base58check(payload: bytes) -> str:
    """Base58Check: the payload and the first 4 bytes of its double SHA-256, in base 58."""
    return base58(payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4])


PPSN_LETTERS = "WABCDEFGHIJKLMNOPQRSTUV"
RFC_VALUES = "0123456789ABCDEFGHIJKLMN&OPQRSTUVWXYZ Ñ"
NIT_WEIGHTS = (3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71)  # from the right


def ppsn_letter(body: str, second: str = "W") -> str:
    """The check letter of an Irish PPSN or VAT number: 7 digits and the second letter (W for none)."""
    return PPSN_LETTERS[(weighted(body, range(8, 1, -1)) + 9 * PPSN_LETTERS.index(second)) % 23]


def rfc_digit(body: str) -> str:
    """The last character of a Mexican RFC, over 12 characters (the RFC of a company starts with a space as padding)."""
    return "0123456789A"[-sum(RFC_VALUES.index(char) * (13 - index) for index, char in enumerate(body)) % 11]


def cuil_digit(body: str) -> str | None:
    """The check digit of an Argentine CUIL or CUIT. None when it would be 10: such a number is not issued with this prefix."""
    digit = -weighted(body, (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)) % 11
    return None if digit == 10 else str(digit)


def nit_digit(number: str) -> str:
    """The check digit of a Colombian NIT."""
    rest = sum(int(digit) * weight for digit, weight in zip(reversed(number), NIT_WEIGHTS, strict=False)) % 11
    return str(rest if rest < 2 else 11 - rest)


def nif_digit(body: str) -> str:
    """The check digit of a Portuguese NIF or NIPC: 0 when the rest is below 2, else 11 minus the rest."""
    rest = weighted(body, range(9, 1, -1)) % 11
    return str(0 if rest < 2 else 11 - rest)
