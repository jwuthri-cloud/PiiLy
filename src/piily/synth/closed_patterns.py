"""Values of closed classes that code can find in a text by a pattern, outside every span.

    hits(text, spans) -> [(start, end, pattern name), ...]

A closed class has every value on the sheet (decision D33). The reviewers and the annotator pass are models and miss some values
that the writer invented. The kinds below have a shape or a cue that code can read, and each was missed by a model in a review of
build round 5. wide_write.generate rejects a new document with a hit outside the spans and outside the look-alikes of its sheet;
wide_remap counts and sweeps the old documents with the same function (decision D38, step 4).

Each pattern names the value alone (the group "value"). Each has a look-alike that it must not hit:

| pattern               | value (class)                                                   | no hit                                              |
|-----------------------|-----------------------------------------------------------------|-----------------------------------------------------|
| basic_auth            | the Base64 after "Authorization: Basic" (PASSWORD)              | a Bearer token, "Basic realm=...", a variable,      |
|                       |                                                                 | words after the scheme ("Basic credentials were")   |
| client_secret         | the value of a client_secret field (API_KEY_TOKEN)              | the client id, "client_secret_basic", a variable,   |
|                       |                                                                 | a name or a path of the code in place of the value  |
| loan_number           | a loan, mortgage or credit agreement number after its cue       | the amount or the term of the loan                  |
|                       | (BANK_ACCOUNT)                                                  |                                                     |
| health_order_number   | an accession, specimen, order or prescription number after its  | a lot number; the same cue in a text that is no     |
|                       | cue in a health document (HEALTH_ID)                            | health document (an accession of a library)         |
| person_record_id      | a UUID or a hash of 24 or 32 hex characters in a field or a     | a trace, request or session id; the client id; the  |
|                       | path that names a person: user_id, id_usuario, /members/,       | nil UUID                                            |
|                       | Patient/ (CUSTOMER_ID, HEALTH_ID)                               |                                                     |
| udi                   | a UDI string with a serial part in a health document            | a UDI with model and lot only; a lot number; the    |
|                       | (DEVICE_ID)                                                     | scan of a parcel in a warehouse                     |
| medical_code          | an ICD-10, ATC or LOINC code after the name of its coding       | the name of the system alone; a seat, a road or a   |
|                       | system (MEDICAL_CODE)                                           | vitamin of the same shape without the cue; "ICD"    |
|                       |                                                                 | alone (also a heart device)                         |
| booking_reference     | a booking reference after a travel cue                          | a flight number; a booking of a restaurant; a word  |
|                       | (TRAVEL_BOOKING_REFERENCE)                                      | in capitals after the cue (PNR RECORD, PNR: CLOSED) |

A value that is a full date in digits or has the shape of a phone number is no hit of any pattern (OTHER_SHAPE): generate runs this
check before the annotator pass, so the date after a cue has no span yet ("PNR 2024-07-19", wide_pilot4-es-000054).

A health document: the spans hold a class of HEALTH_CLASSES, or the text holds a word of HEALTH_WORDS. A travel text holds a word
of TRAVEL_WORDS. Both are needed because the cue alone is not enough: "order number" and "booking reference" name a
REFERENCE_NUMBER in a shop or a restaurant, and a GS1 string with a serial part is the scan of a parcel in a warehouse.

Measured on the 10,865 old documents of train_wide_r2r3_v2s2 (results/logs/v2_build/writer/scan_hits.py): the first form of the
patterns hit 7 documents, all 7 wrong (2 words in capitals after "PNR", 2 names of the code after client_secret, 3 scans of a
parcel); the rules above come from them. The values of these kinds that the sheets gave are spans there and give no hit. The review
of wave 3 (results/logs/v2_build/review3-writer/probes.json: 90 true values and 96 look-alikes, all made up) found 31 misses and 33
wrong hits; the fix round took the ones that a rule of a few lines answers (tests/test_closed_patterns.py).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import partial

from ..types import Span
from . import date_shapes, wide_kinds

# What stands between a cue and its value: the closing quote of a key, a colon, an equals sign or a hash sign, quote marks, white space on one line.
_GAP = r"[\"']?[ \t]*[:=#]?[ \t]*[\"']?"
# The word "number" after the thing (loan number, accession_number, Rezept-Nr.; not "sample_id" of a log: wide_r2_6k-es-000782), its
# sign after the thing (prêt immobilier n° ..., receta n.º ..., mutuo n. ...: one more word may stand between) and the word before the
# thing (numéro de prêt, n.º de receta).
_NUMBER_AFTER = r"(?:[ \t]+(?:account[ \t]+)?(?:number|num\.?|no\.?|nr\.?|id|#)|[_-](?:account[_-])?(?:number|no|nr)|[ \t]*#)"
_SIGN_AFTER = r"(?:[ \t]+[^\W\d_]+)?[ \t]+(?:n\.?[ \t]?[°º]|nº|n\.|no\.|num\.?)"
_NUMBER_BEFORE = r"(?:num[ée]ro|número|n[°º]|n\.[ \t]?[°º]?|no\.|nº)[ \t]*(?:de[ \t]+la[ \t]+|de[ \t]+l['’]|della[ \t]+|dell['’]|del[ \t]+|des[ \t]+|de[ \t]+|du[ \t]+|d['’]|di[ \t]+|do[ \t]+|da[ \t]+)?"
# A number of a record: letters, digits and the signs . / - with 4 digits or more, from a letter or a digit to a letter or a digit. It
# ends where its string ends: the first 23 characters of a UUID are no number ("Richiesta n.: efb59755-4157-...", wide_r2_6k-it-000295).
_RECORD_NUMBER = r"(?=(?:[A-Za-z./-]*\d){4})[A-Za-z0-9](?:[A-Za-z0-9./-]{3,24})[A-Za-z0-9](?![./-]?[A-Za-z0-9])"
_UUID = r"(?!0{8}-0{4}-0{4}-0{4}-0{12})[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"  # not the nil UUID
_HASH_ID = r"(?:[0-9a-f]{32}|[0-9a-f]{24}|[0-9A-F]{32}|[0-9A-F]{24})"
_WORD_START, _WORD_END = r"(?<![^\W_])", r"(?![^\W_])"
# A full date in digits, or three or four groups of digits with hyphens as a phone number has them (0800-123-4567, 1-800-555-0199): the
# value of another kind after the cue of a pattern. "55-0192-88431" and "482917-5603" are numbers of a record.
OTHER_SHAPE = re.compile(rf"{date_shapes.FULL_DAY.pattern}|(?:\d{{1,3}}-)?\d{{3,4}}-\d{{3}}-\d{{3,4}}")

# The Base64 of "login:password" holds a small letter before a capital, or one of + / =: a word after the name of the scheme holds none
# ("Basic credentials were rejected", "Basic REDACTED", "Basic Zugangsdaten fehlen").
BASIC_AUTH = re.compile(rf"(?i:authorization)[\"']?[ \t]*[:=,]?[ \t]*[\"']?(?i:basic)[ \t]+(?P<value>(?=[A-Za-z0-9+/_-]*(?:[a-z][A-Z]|[+/=]))[A-Za-z0-9+/_-]{{8,}}={{0,2}}){_WORD_END}")
# The key ends with "secret": "client_secret_basic" (the name of an authentication method) and "client_secret_expires_at" are other keys.
# After the key: a colon, an equals sign, the end of an XML tag, or the space of a command line option (--client-secret ...).
# The value holds a digit: a name of the code in its place has none ("clientSecret: azureClientSecret", "client_secret = var.azure_secret").
CLIENT_SECRET = re.compile(rf"(?i:(?<![a-z])client[_-]?secret)(?:[\"']?[ \t]*(?:=>|[:=>])[ \t]*[\"']?|(?i:(?<=-secret))[ \t]+)"
                           rf"(?P<value>(?=[^\s\"']*\d)(?=[^\s\"']*[A-Za-z0-9]{{4}})[^\s\"'&,;<>${{}}*]{{8,}})")
# A reference to the secret in place of its value, with a digit in a name: a path of the code that starts with a word of letters
# (process.env.OAUTH2_SECRET), a string with a colon, a hash sign or a percent sign (vault:secret/data/oauth2#client_secret,
# %CLIENT_SECRET_2%, secretKeyRef:oauth2-credentials), a name that ends with "secret".
_SECRET_REFERENCE = re.compile(r"[A-Za-z_]+(?:\.\w+)+|.*[:#%].*|.*(?i:secret)")
_LOAN_THINGS = r"(?:loan|mortgage|credit[ \t]+agreement)"
_LOAN_THINGS_AFTER = r"(?:pr[êe]t|contrat[ \t]+de[ \t]+cr[ée]dit|cr[ée]dit|pr[ée]stamo|hipoteca|crédito|mutuo|finanziamento|prestito|empr[ée]stimo|contrato[ \t]+de[ \t]+cr[ée]dito)"
LOAN_NUMBER = re.compile(
    rf"(?i:{_WORD_START}(?:{_LOAN_THINGS}{_NUMBER_AFTER}|{_NUMBER_BEFORE}{_LOAN_THINGS_AFTER}{_WORD_END}|{_LOAN_THINGS_AFTER}{_SIGN_AFTER}"
    rf"|(?:Darlehens|Kredit)(?:konto|vertrags?)?(?:nummer|-?nr\.?|[ \t]+nr\.?))){_GAP}(?P<value>(?=(?:[\d/-]*\d){{8}})\d[\d/-]{{6,16}}\d){_WORD_END}")
_ORDER_THINGS = r"(?:accession|specimen|sample|lab(?:oratory)?[ \t]+order|test[ \t]+order|imaging[ \t]+order|order|prescription|rx)"
_ORDER_THINGS_AFTER = (r"(?:ordonnance|prescription|pr[ée]l[èe]vement|[ée]chantillon|demande|receta|muestra|petici[óo]n|solicitud|orden|ricetta|campione|richiesta|"
                       r"accettazione|receita|amostra|requisi[çc][ãa]o|pedido)")
HEALTH_ORDER_NUMBER = re.compile(
    rf"(?i:{_WORD_START}(?:{_ORDER_THINGS}{_NUMBER_AFTER}|{_NUMBER_BEFORE}{_ORDER_THINGS_AFTER}{_WORD_END}|{_ORDER_THINGS_AFTER}{_SIGN_AFTER}"
    rf"|(?:Rezept|Auftrags|Proben|Eingangs|Labor)(?:nummer|-?nr\.?))){_GAP}(?P<value>{_RECORD_NUMBER}){_WORD_END}")
# A field or a path that names a person, in the six languages (a sheet may have keys of its language: WideSheet.key_language), with "id"
# after the name or before it (user_id, kunden_id, id_usuario). Not client_id (an application), not account_id of a cloud (digits), and
# no id of a request or of an order.
_PERSON_KEYS = (r"(?:user|member|customer|patient|subscriber|person|employee|student|kunden?|nutzer|benutzer|mitglieds?|usuario|cliente|paciente|utilisateur|utente|"
                r"paziente)")
PERSON_RECORD_ID = re.compile(
    rf"(?:(?i:(?<![a-z])(?:{_PERSON_KEYS}[_-]?(?:id|uuid|guid)|(?:id|uuid)[_-]{_PERSON_KEYS}(?![a-z])))[\"']?[ \t]*[:=][ \t]*[\"']?"
    rf"|/(?i:{_PERSON_KEYS})s?/|{_WORD_START}(?:Patient|Practitioner|RelatedPerson|Person)/)(?P<value>{_UUID}|{_HASH_ID}){_WORD_END}")
# GS1: the device identifier (01) and 14 digits, further parts, then the serial part (21). HIBC: "+", the labeller and the product, "/$$" with
# the expiry and the lot, then "/S" and the serial. A UDI without a serial part names a model and a lot, not the device of one patient.
UDI = re.compile(r"(?P<value>\(01\)\d{14}(?:\((?!21\))\d{2,4}\)[A-Za-z0-9./-]{1,20})*\(21\)[A-Za-z0-9./-]{1,20}|\+[A-Z]\d{3}[A-Z0-9]{2,18}/\$\$\+?\d{2,9}[A-Z0-9]*/S[A-Z0-9]{2,18})")
# The name of a coding system, then its codes on the same line: "ICD-10: E11.9, I10", "ATC N02BE01", "LOINC 2345-7". Between the name and
# a code, and between two codes: the word "code", signs, white space. Right after the name also up to three words of the field label
# ("Código CIE-10 adicional: E66.9", "ICD-10 secondary diagnosis: I10"). "ICD" alone is also the heart device (implantable
# cardioverter-defibrillator: "ICD check: R93 lead"): it names the coding system only with a version (ICD-10, ICD-10-GM), with the word
# "code" (ICD-Code, ICD codes) or with a colon right after it.
_BETWEEN_CODES = r"(?:[ \t,;:=/()\[\]\"'#-]|(?i:\b(?:codes?|c[óo]digos?|codici|codice|und|and|et|y|e)\b))*"
_ICD_EDITION = r"(?:-(?:CM|GM|PCS|WHO))"
_ICD = rf"ICD(?:[- ]?(?:9|10|11){_ICD_EDITION}?|{_ICD_EDITION}|[- ](?i:codes?)|(?=[ \t]*:))"
CODE_SYSTEMS = (
    (re.compile(rf"{_WORD_START}(?:{_ICD}|CIM[- ]?10|CIE-?10|CID-?10|Dx[ \t]+codes?|Diagnoseschlüssel){_WORD_END}"),
     re.compile(rf"(?:{wide_kinds.ICD10.pattern}|{wide_kinds.ICD10_SHORT.pattern}){_WORD_END}")),
    (re.compile(rf"{_WORD_START}ATC(?:-Code)?{_WORD_END}"), re.compile(rf"{wide_kinds.ATC.pattern}{_WORD_END}")),
    (re.compile(rf"{_WORD_START}LOINC{_WORD_END}"), re.compile(rf"\d{{3,5}}-\d{_WORD_END}")),
)
_CODE_GAP = re.compile(_BETWEEN_CODES)
_FIRST_CODE_GAP = re.compile(rf"(?:[ \t]+[^\W\d_]+(?!\w)){{0,3}}{_BETWEEN_CODES}")  # a word of letters: not the letter of a code
_TRAVEL_CUES = r"(?:PNR|record[ \t]+locator|localizador|Buchungscode)"
_BOOKING_CUES = (r"(?:(?:booking|reservation|confirmation)[ \t]+(?:reference|ref\.?|code|number|no\.?)|(?:r[ée]f[ée]rence|num[ée]ro|code)[ \t]+de[ \t]+(?:r[ée]servation|dossier)"
                 r"|(?:Buchungs|Bestätigungs|Reservierungs)nummer|codice[ \t]+(?:di[ \t]+)?prenotazione|(?:c[óo]digo|n[úu]mero)[ \t]+d[ea][ \t]+reserva)")
# 6 capital letters and digits (a record locator), or a longer reference with a prefix: RES-48291756, 4829175603. A reference of letters
# alone needs a colon, an equals sign or a hash sign before it: a word in capitals after the cue is no reference ("PNR RECORD DUMP").
# Between the cue and the reference also the bracket that closes the cue and a dash: "(PNR): KL8M2P", "Reservation code - XK9P2L".
_BOOKING_VALUE = r"(?=[A-Z0-9-]*[A-Z0-9]{4})[A-Z0-9][A-Z0-9-]{4,14}[A-Z0-9]"
_AFTER_BOOKING_CUE = (rf"[ \t]*\)?(?:[ \t]*[:=#-]?[ \t]*[\"']?(?P<value>(?=[A-Z-]*\d){_BOOKING_VALUE})"
                      rf"|[ \t]*[:=#][ \t]*[\"']?(?P<letters>[A-Z]{{6}})){_WORD_END}")
TRAVEL_REFERENCE = re.compile(rf"{_WORD_START}(?i:{_TRAVEL_CUES}){_AFTER_BOOKING_CUE}")
BOOKING_REFERENCE = re.compile(rf"{_WORD_START}(?i:{_BOOKING_CUES}){_AFTER_BOOKING_CUE}")
# A number of a flight or of a train right after a general booking cue is the look-alike of a booking reference: AF1234, LH 2034, ICE 578.
# After a cue of travel alone the same shape is a record locator ("PNR: ABC123").
FLIGHT_NUMBER = re.compile(r"[A-Z]{2,3}\d{1,4}")
# Words of six capitals that say the state of a booking after its cue ("PNR: CLOSED", "Buchungscode: STORNO"): no reference.
STATE_WORDS = frozenset({"CLOSED", "ACTIVE", "STORNO", "LOCKED", "HIDDEN", "ISSUED", "CANCEL", "STATUS", "RECORD", "NUMBER", "ACTIVO", "ACTIVA", "ATTIVO", "ANNULE"})

HEALTH_CLASSES = frozenset({"HEALTH_CONDITION", "MEDICATION", "MEDICAL_PROCEDURE", "MEDICAL_TEST_RESULT", "GENETIC_DATA", "MENTAL_HEALTH", "SUBSTANCE_USE",
                            "MEDICAL_CODE", "HEALTH_ID"})
HEALTH_WORDS = re.compile(
    r"(?i)(?<![^\W_])(?:patient\w*|pacient\w*|pazient\w*|utente|doente|clinic\w*|cl[ií]nic\w*|klinik\w*|hospital\w*|h[ôo]pital|krankenhaus|ospedal\w*|"
    r"pharmac\w*|farm[aá]c\w*|apotheke\w*|laborato\w*|labor|lab|physician|doctor|m[ée]decin|arzt|ärztin|m[ée]dico|dott\.?|diagnos\w*|specimen|"
    r"radiolog\w*|patholog\w*|patolog\w*)(?![^\W_])")
TRAVEL_WORDS = re.compile(
    r"(?i)(?<![^\W_])(?:flights?|vols?|vuelos?|fl[uü]ge?|vol[oi]|voos?|airlines?|a[ée]ro\w+|flughafen|boarding|embarque\w*|embarquement|imbarco|check-?in|"
    r"hotel\w*|h[ôo]tel\w*|trains?|tren(?:es)?|z[uü]ge?|tren[oi]|comboios?|rail\w*|bahn|ferry|rental[ \t]+car|car[ \t]+rental|mietwagen|passenger\w*|"
    r"passager\w*|pasajer\w*|passagier\w*|passegger\w*|passageir\w*|itinerar\w*|e-?tickets?)(?![^\W_])")


def _values(pattern: re.Pattern[str], text: str) -> Iterator[tuple[int, int]]:
    for found in pattern.finditer(text):
        yield found.span(found.lastgroup)


def _client_secrets(text: str) -> Iterator[tuple[int, int]]:
    """The value of a client_secret field that is no reference to the secret (_SECRET_REFERENCE)."""
    for start, end in _values(CLIENT_SECRET, text):
        if not _SECRET_REFERENCE.fullmatch(text, start, end):
            yield start, end


def _codes(text: str) -> Iterator[tuple[int, int]]:
    """The codes that stand after the name of their coding system on its line (CODE_SYSTEMS): each code of a list."""
    for system, code in CODE_SYSTEMS:
        for cue in system.finditer(text):
            at = _FIRST_CODE_GAP.match(text, cue.end()).end()
            while found := code.match(text, at):
                yield found.span()
                at = _CODE_GAP.match(text, found.end()).end()


def _booking_references(text: str) -> Iterator[tuple[int, int]]:
    """A booking reference after a cue of travel alone (PNR, record locator), or after a general booking cue in a text of travel
    (TRAVEL_WORDS). A flight or train number after a general cue is no booking reference, and no more a word of state (STATE_WORDS)."""
    found = list(_values(TRAVEL_REFERENCE, text))
    if TRAVEL_WORDS.search(text):
        found += [(start, end) for start, end in _values(BOOKING_REFERENCE, text) if not FLIGHT_NUMBER.fullmatch(text, start, end)]
    for start, end in found:
        if text[start:end] not in STATE_WORDS:
            yield start, end


@dataclass(frozen=True)
class Pattern:
    """One kind of closed value: the function that gives the places of its values in a text, and if the kind counts only in a
    health document (is_health_document)."""
    find: Callable[[str], Iterable[tuple[int, int]]]
    health_only: bool = False


PATTERNS = {
    "basic_auth": Pattern(partial(_values, BASIC_AUTH)),
    "client_secret": Pattern(_client_secrets),
    "loan_number": Pattern(partial(_values, LOAN_NUMBER)),
    "health_order_number": Pattern(partial(_values, HEALTH_ORDER_NUMBER), health_only=True),
    "person_record_id": Pattern(partial(_values, PERSON_RECORD_ID)),
    "udi": Pattern(partial(_values, UDI), health_only=True),
    "medical_code": Pattern(_codes),
    "booking_reference": Pattern(_booking_references),
}
PATTERN_NAMES = tuple(PATTERNS)


def is_health_document(text: str, spans: Iterable[Span]) -> bool:
    """True if the spans hold a class of health (HEALTH_CLASSES) or the text a word of care (HEALTH_WORDS)."""
    return any(span.label in HEALTH_CLASSES for span in spans) or HEALTH_WORDS.search(text) is not None


def hits(text: str, spans: list[Span]) -> list[tuple[int, int, str]]:
    """Start, end and pattern name of each value of a closed class that a pattern of this module finds outside every span, in the
    order of the text. A value that a span overlaps has its label, or is a part of a labelled value: no hit. A value in the shape
    of a date or of a phone number (OTHER_SHAPE) is of another kind: no hit."""
    health = is_health_document(text, spans)
    found = {(start, end, name) for name, pattern in PATTERNS.items() if health or not pattern.health_only for start, end in pattern.find(text)}
    return sorted(hit for hit in found if not OTHER_SHAPE.fullmatch(text, hit[0], hit[1]) and not any(span.start < hit[1] and hit[0] < span.end for span in spans))
