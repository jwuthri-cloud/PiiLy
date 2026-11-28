"""Value makers of the government-document classes: NATIONAL_ID, TAX_ID, SOCIAL_SECURITY_NUMBER, PASSPORT_NUMBER,
HEALTH_ID, DRIVING_LICENCE_NUMBER, RESIDENCE_PERMIT and PROFESSIONAL_LICENCE.

Rules of this module:
- The value is the number itself. A cue word of the taxonomy example ("MRN", "Bar No.", "CRM/SP", "GLN") is not
  part of it. A prefix that is printed as part of the number stays in it ("CPI 7501 2018 000 012 345",
  "PA-00918273", "FCL.PPL 48291").
- Made.format is the description of the taxonomy format of the number, for the country and the language of the
  document. Separators and case vary inside one format, unless the taxonomy lists the plain form and the
  separated form as two formats.
- Made.cue is a field label of the entity type (common.field_labels): always on a field or cell layout, and on
  every layout for a type with evidence "cue". A type with several numbers (ITIN and PTIN, DNI and support
  number) uses only the labels that fit the number (NUMBER_LABELS). Where the format has a cue word of its own
  ("CRM/SP", "GLN"), that word is the cue, and outside field and cell layouts the text is "cue value". Every
  field label is one that the sheet can show (common.labels_for): it holds no word of another domain and it is
  written in the label style of the sheet (Context.label_style, makers.labels_in_style) and, as a key, in the one key
  language of the sheet (D18). In a file of a fixed syntax (D23: an HL7 message, a reservation dump, a passenger list
  message) the cue is the field code or the segment code of the syntax for the number ("PID-19", "SSR DOCS", "DOC+P":
  registry_finance.syntax_tags), where the label style of the sheet keeps it as it is.
- Agreement with the document. A registration that names a profession (PROFESSIONS) is not made for a document
  of the home domain of another profession (a bar number in a discharge summary): the maker takes a format that
  fits Context.domain or raises Unfit.
  A number that only some documents hold (FORMAT_DOMAINS: the number of a tax preparer, the support number of an identity card, a
  student visa file) is made in the documents of its domains only. A number of one patient has the kind that the document type holds
  (KIND_DOCUMENTS: the number of the authorisation on a prior authorisation request, the number of the referral on a referral letter). A zone of 2 x 36
  characters stands in the document types that show such a zone (ZONE_DOCUMENTS: the old French card on the scan of an identity card,
  the visa on the scan of a visa page). Unfit elsewhere.
- One person, one status (status_of, status_shown; the lead's decision D20). A person is a national of the country of the document or a
  foreigner there. A number that only a national holds (taxonomy.CITIZEN_TYPES: identity card, passport, voter number, their zones) is
  not made for a person whose sheet says "foreigner": a number of a foreigner (a residence permit, a foreigner number, a passport of
  another country, an ITIN, a visa), a nationality of another state (state_named, NATIONALITY_WORDS) or a role of the scene ("the asylum
  seeker", FOREIGNER_ROLE). A number of a foreigner is not made for a person whose sheet says "national": a number of a national, the
  nationality of the state of the document, or a role ("a voter", NATIONAL_ROLE). The maker reads Context.values and Context.role and
  raises Unfit. The rule works in both orders and is not registered with after= for the numbers of a national (see _one_status).
  The scan of a passport or of an identity card of the country (NATIONAL_SCANS) is itself a document of a national: its holder is a
  national with or without a number on the sheet (build round 5; in wide_pilot4 an Austrian identity card said "Staatsangehörigkeit:
  britisch").
  status_of(), status_shown() and state_named() are public: the makers of the nationality and of the immigration status
  (makers/pooled.py) and the sheet builder ask them what the sheet says about a person. So the nationality, the issuing state of
  every identity document and the zone of one person agree. For the maker of the nationality: status_shown(context)[0] == NATIONAL
  asks for the nationality of HOME_STATES[context.country] (state_named(value) names it), FOREIGNER for another one (the role of an
  asylum seeker and a residence permit say FOREIGNER, the old French card zone says NATIONAL), and "" leaves the choice open.
- One origin of a foreigner (origin_state, origin_shown). A value that shows the state of a foreigner (the Dutch passport, the nationality
  in the zone of a visa) shows the state that the sheet names: by the nationality, else by the identity number of a country of origin
  (ORIGIN_TYPES: a Chilean RUT, a Dutch BSN, a Polish PESEL, an Aadhaar number), else one state that the person keeps in every maker
  (common.owned). The identity number of a country of origin is made for a person of that state only: Unfit beside another nationality
  or beside the number of another state. It is not registered with after= on the nationality: the sheet builder would put one of about
  200 nationalities on the sheet first and the number would fit almost never; the maker of the nationality reads the number in its place
  (pooled._nationalities). A visa is issued by the state of the document to a person of that origin, and its zone holds the number of
  the visa sticker of the sheet in a Schengen state and the number of the passport of the sheet elsewhere (_number_in_visa_zone).
- Generic numbers of another country (decision D43: the tax number, the social-insurance number, the residence permit and the health number
  of a country outside the project list) have a free shape that only their cue shows: a document that names no scheme gives no format.
- Numbers of one patient (change S10 of label space v2: the number of a visit, of a laboratory order, an accession, a specimen or a report,
  of an imaging study, of a prescription, of a billing account, of a prior authorisation or a referral). Each site numbers its records
  itself, so the shapes are invented (decision D43: no source confirms them, and no public format is claimed) and only the cue shows the
  class. The lead accepted the status "ready" for the five types without a sourced format at gate G3 (decision 22: healthcare_visit_number,
  order_accession_specimen_or_report_number, prescription_number, patient_billing_account_number,
  health_authorisation_or_referral_number), as for medical_record_number. A type with several kinds of number uses the field labels that
  name the kind (NUMBER_LABELS, NAMED_KINDS: a label that names no kind or two kinds stands over no number), and it is served where a
  written label of the country names one kind at least (_has_a_kind). The number of an authorisation or a referral never stands under a
  label with a claim word: a claim number is CASE_NUMBER (decision D34.3).
- The id of a patient record (rule M08) is labelled only in a reference "Patient/<id>" or under a key that names the patient: the maker
  gives it in that carrier, and on a field or cell layout under a field label that names the patient (LABEL_MUST_NAME).
- A number that one country prints under two names. The number of a Spanish and of a Colombian driving licence is the identity number of
  its holder: driving_licence_es and driving_licence_co give that number of the person (the DNI, the cédula) under a label of the
  licence, and the role tables of the taxonomy keep the two types apart on one sheet.
- Age (MIN_AGES). A person below the youngest age of a number does not hold it: a driving licence, a
  registration with a professional body, a voter number, a tax or social-security number that the country gives
  at the first job or at full age, a Medicare number. The maker raises Unfit. A PTIN belongs to an adult and an ATIN to a
  child. The code of a Medicare claim number fits the sex and the age of its holder (HICN_HOLDERS: no "aged wife" for a man of 30).
- One number of a role. A person in the United Kingdom has one health number: the NHS number in England and
  Wales, the CHI number in Scotland, the H&C number in Northern Ireland. The nation is the one of the home of
  the person (common.home, by its postcode area); the makers of the two other numbers raise Unfit.
- A maker is served where its entity type has field labels and a verified format (see _maker).
- A number that holds the birth date, the sex, the names or the birth place is built from context.person.
- A number that a person holds once and that another value repeats (the DNI inside the CUIL, the cédula inside
  the NIT, the SSN inside the HICN, the PIS inside the CNS, the passport or card number inside the
  machine-readable zone) is drawn from a generator that is seeded by the person (common.owned). With one person,
  such a maker gives one number in several surface forms. The maker of the derived value takes the number from
  the sheet when the sheet already holds it (Context.values, registered with after=), else from that generator:
  the two agree in both cases.
- A check digit is computed here from the check_rule of the taxonomy. A type in taxonomy.SHAPE_ONLY_TYPES gets
  the right shape only.
- A place code that needs a register this project does not hold (the cadastral code of a codice fiscale outside
  the 12 largest towns, the commune number of a NIR) has the right shape and is always the same for the same town.
- A machine-readable zone has one labelled part per line and is inserted by code (Made.insert). Its number is
  the passport or card number of the sheet, and its expiry date follows the issue or expiry date of the sheet.
  That date is read in the date style of the sheet (Context.date_style, _month_first); the zone keeps its own
  six digits. A maker of a zone raises Unfit when the person holds another kind of card or when the date of the
  sheet is written in words. No maker of this module writes a full date in digits for a reader.
- Made.style names the way the number is written (_style_of): the shape of a number without letters ("99.999.999-9"), else
  the case of the letters and the signs between them. In a column of a record set (Context.column) the cue is the
  field label of the first row, and the number is drawn again until it has the format and the style of the first
  row (_in_column). A person who holds a number of another format (an older card, a NIF without DNI) is Unfit. A number whose length or
  check letter follows its person (a Chilean RUT, a Venezuelan or a Paraguayan cédula, the Colombian cédula in a NIT and in a licence) names
  the separators only (_separated): a column of such numbers is written in one way and holds numbers of every person.
- A national of a state of FREE_MOVEMENT needs no visa of another one: the visa page of such a state names no such nationality, and the
  number of a Schengen visa sticker is not made for a person whose sheet shows such a state of origin.
"""

from __future__ import annotations

import base64
import datetime
import functools
import hashlib
import itertools
import random
import re
import string
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from .. import taxonomy
from . import Context, Made, Maker, Part, Person, Serves, Unfit, inside, labels_in_style, maker, whole
from .common import (
    FILL_CLASSES, WORKING_AGE, age_in_years, cuil_digit, cut, english_labels, field_labels, fill, home, iso7064_mod11_10_digit, issue_day, labels_for, latin, luhn_digit,
    nif_digit, nit_digit, numeric_date, owned, ppsn_letter, rfc_digit, valid_until, weighted,
)
from .registry_finance import syntax_tags, uuid4

ADULT = 18
DIGITS = string.digits
LETTERS = string.ascii_uppercase
VOWELS = "AEIOU"
# Serial numbers of German identity documents: no vowels, and no 0 on the cards made since November 2021.
GERMAN_DOCUMENT_ALPHABET = "123456789CFGHJKLMNPRTVWXYZ"
NO_O = "ABCDEFGHIJKLMNPQRSTUVWXYZ"
# '?' a character of a German document number, '&' a capital letter or a digit, '!' a capital letter that is not O or I,
# '^' a capital letter that is not O, '$' a capital letter that is not O or a digit.
FILL = FILL_CLASSES | {"?": GERMAN_DOCUMENT_ALPHABET, "&": LETTERS + DIGITS, "!": NO_O.replace("I", ""), "^": NO_O, "$": NO_O + DIGITS}
# Sample numbers of public documentation without their separators: never made.
SAMPLE_NUMBERS = frozenset(constant.replace("-", "").replace(" ", "") for constant in taxonomy.NEVER_LABELLED_CONSTANTS)
UMLAUTS = str.maketrans({"Ä": "AE", "Ö": "OE", "Ü": "UE"})  # the spelling of a machine-readable zone
KEY_LABEL = re.compile(r"[a-z0-9_]+")  # a field label that is a key of a data format: 'num_cni', 'ppsn'
COLUMN_TRIES = 120  # a further row of a column: how often a number is drawn again until it is written like the first row
# The first day of the identity cards in the new European format (France and Austria: 2 August 2021).
NEW_CARDS = datetime.date(2021, 8, 2)
# The state code of a machine-readable zone, by country.
STATES = {
    "US": "USA", "GB": "GBR", "IE": "IRL", "AU": "AUS", "CA": "CAN", "QC": "CAN", "FR": "FRA", "BE": "BEL", "CH_FR": "CHE", "CH_DE": "CHE",
    "ES": "ESP", "MX": "MEX", "AR": "ARG", "CO": "COL", "DE": "D<<", "AT": "AUT", "IT": "ITA", "PT": "PRT", "BR": "BRA",
}
# The state of each country as a nationality field and a visa write it: the ISO 3166-1 alpha-3 code (a zone writes Germany as "D<<").
HOME_STATES = {country: "DEU" if code == "D<<" else code for country, code in STATES.items()}
# State (ISO 3166-1 alpha-3) -> the starts of the words that name its nationality in the six languages, in small letters without accents
# ("française" is "francaise"). The table holds every state of a project country and the states of origin of most foreigners in them. A
# word that names two states (Congolese, Korean, Guinean) is not here: state_named() gives "" for it, as for every nationality that the
# table does not know. The tests read every nationality of the pools against this table.
NATIONALITY_WORDS = {
    "USA": r"american|americain|estadounidens|estadunidens|norte-?american|statunitens|amerikanisch|us-amerikan", "GBR": r"brit(?:ish|anni|anic|isch)|ingles|english",
    "IRL": r"irish|irland|irisch", "AUS": r"australi", "CAN": r"canad|kanad", "FRA": r"french|francais|frances|franzosisch", "BEL": r"belg",
    "CHE": r"swiss|suisse|suiz[oa]|schweizer|svizzer|suic[oa]", "ESP": r"spanish|espagnol|espanol|spanisch|spagnol|espanhol", "MEX": r"mexi[ck]an|mexicain|messican",
    "ARG": r"argentin", "COL": r"colombi|kolumbi", "DEU": r"german|allemand|alema|deutsch|tedesc", "AUT": r"austria|autrichien|osterreich", "ITA": r"itali[ae]n",
    "PRT": r"portug|portogh", "BRA": r"bra[sz]il|bresilien",
    "NLD": r"dutch|neerland|holand|hollandais|niederland|olandes", "POL": r"polish|polon|pola[ck]|polnisch", "ROU": r"romanian|roumain|ruman|rumen|romen[oa]",
    "UKR": r"ukrain|ucrani|ucrain", "RUS": r"russ|rus[oa]\b", "BGR": r"bulgar", "SRB": r"serb|servi[oa]", "HRV": r"croat|kroat", "ALB": r"albani|albanais|albanes",
    "HUN": r"hungar|hongrois|ungar|ungher", "CZE": r"czech|tcheque|chec[oa]\b|tschech|cec[oa]\b", "GRC": r"greek|grec|grieg|griech|greg[oa]\b",
    "SWE": r"swed|suedois|suec[oa]|schwedisch|svedese", "NOR": r"norweg|norveg|norueg", "DNK": r"danish|danois|danes|danisch|dinamarques",
    "TUR": r"turk(?!men)|turc|turqu", "MAR": r"morocc|marocain|marroqu|marokkan|marocchin", "DZA": r"algeri|argelin", "TUN": r"tunisi|tunecin|tunes",
    "EGY": r"egypt|egipc|egizian|agypt", "SYR": r"syri|siri[oa]", "AFG": r"afghan|afgan|afeg", "IRN": r"iran", "IRQ": r"ira[kq]|irachen", "LBN": r"leban|liban",
    "ISR": r"israel", "PAK": r"pakistan|paquistan", "IND": r"indi(?:an|en|sch|[oa]\b)", "BGD": r"banglades|bengalese", "LKA": r"sri ?lank", "NPL": r"nepal",
    "CHN": r"chin(?:ese|ois|es|[oa]\b)|cinese", "JPN": r"japan|japon|giappon", "VNM": r"vietnam", "PHL": r"filip|philippin", "THA": r"thai|tailand",
    "NGA": r"nigerian", "SEN": r"senegal", "GHA": r"ghan", "CMR": r"cameroon|cameroun|camerun|kamerun", "CIV": r"ivorian|ivoirien|marfilen|ivorisch",
    "ETH": r"ethiop|etiop|athiop", "ERI": r"eritre", "SOM": r"somal", "KEN": r"keny|kenia|keniot", "ZAF": r"south african|sud-?afri[ck]|sul-afric",
    "AGO": r"angol", "MOZ": r"mocambi|mozambi", "VEN": r"venez", "PER": r"peru", "ECU": r"ecuador|ecuator|equatori(?!al)", "BOL": r"bolivi",
    "CHL": r"chile|chili|cilen", "CUB": r"cuba|kuba", "HTI": r"haiti", "DOM": r"dominican|dominicain|dominikan", "GTM": r"guatemal", "HND": r"hondur",
    "SLV": r"salvador", "URY": r"urugu", "PRY": r"paragu", "NIC": r"nicaragu", "PAN": r"panam", "CRI": r"costa[- ]?ri[cq]|costarric", "JAM": r"jamai",
    "FIN": r"finnish|finland|finnisch", "SVK": r"slovak|slovaque|eslovac|slowak|slovacc", "SVN": r"sloven|esloven|slowen", "LTU": r"lithuan|lituan|litau",
    "LVA": r"latvian|letton|lettisch", "EST": r"estoni|estnisch|estone", "LUX": r"luxemb|lussemburgh", "ISL": r"iceland|island(?:ais|es|isch)",
    "IDN": r"indones", "JOR": r"jordan|giordan", "SAU": r"saudi|saoudien", "NZL": r"new zealand|neo-?zeland|neuseeland",
}
_NATIONALITY = {state: re.compile(rf"(?<![a-z])(?:{words})") for state, words in NATIONALITY_WORDS.items()}
STATE_CODE = re.compile(r"[A-Z]{3}")  # a nationality in the code form: "PRT"
# The states of origin of a foreigner whose sheet names no nationality, each with its weight in the draw. A Dutch foreigner comes more
# often: the Dutch passport has a format of its own in the taxonomy.
ORIGIN_WEIGHTS = {state: 5 if state == "NLD" else 1 for state in NATIONALITY_WORDS}
# The states whose nationals move freely between each other: the 27 states of the European Union and the 4 of EFTA (from memory, a public
# list). A national of one of them needs no visa of another one (measured in the plan of wave 2: 6 of 55 visa pages of such a state named
# a national of another one, "V<AUT" for an Italian).
FREE_MOVEMENT = frozenset("AUT BEL BGR HRV CYP CZE DNK EST FIN FRA DEU GRC HUN IRL ITA LVA LTU LUX MLT NLD POL PRT ROU SVK SVN ESP SWE ISL LIE NOR CHE".split())
# Identity number of a country outside the project list -> the state that it shows (build round 5, change S12 of label space v2). Its
# holder is a person of that state and a foreigner in the country of the document.
ORIGIN_TYPES = {"cl_rut": "CHL", "pe_dni": "PER", "ec_cedula": "ECU", "uy_ci": "URY", "ve_ci": "VEN", "py_ci": "PRY", "nl_bsn": "NLD", "pl_pesel": "POL",
                "in_aadhaar": "IND"}
# The words of a role (Context.role, in the words of taxonomy.SCENE) that say what the person is in the country of the document.
FOREIGNER_ROLE = re.compile(r"foreign (?:national|applicant|worker)|asylum seeker|refugee|applicant for citizenship", re.IGNORECASE)
NATIONAL_ROLE = re.compile(r"\bvoter\b|conscript|reservist", re.IGNORECASE)

# The youngest age, in completed years, of a person who holds a number. These ages are from memory of the public rules of the countries, not checked
# against a source; each one is at or below the real age, so that the rule only removes a clear break.
DRIVING_AGE = 16  # a licence for a car or a light motorcycle (a moped licence from 14 or 15 exists in some countries and is not made)
PROFESSIONAL_AGE = 21  # a registration with a professional body follows a degree or a training of some years
VOTING_AGE = 18
# entity type -> the youngest age of its holder (see the rule "Age" in the module text). A type that is not here has no age rule.
MIN_AGES: dict[str, int] = {
    **{entity_type.id: DRIVING_AGE for entity_type in taxonomy.ENTITY_TYPES if entity_type.label_class == "DRIVING_LICENCE_NUMBER"},
    **{entity_type.id: PROFESSIONAL_AGE for entity_type in taxonomy.ENTITY_TYPES if entity_type.label_class == "PROFESSIONAL_LICENCE"},
    # numbers that the tax office or the social insurance gives at the first job or the first tax return
    **dict.fromkeys(("gb_nino", "gb_utr", "fr_numero_fiscal", "de_steuernummer", "at_steuernummer", "mx_rfc_person", "de_rvnr", "br_pis_nis", "mx_nss"), WORKING_AGE),
    "co_nit_person": ADULT,  # the NIT of a person is the number of the cédula de ciudadanía, which an adult holds
    # voter numbers: the register takes a British voter and a Brazilian voter from 16
    "it_tessera_elettorale": VOTING_AGE, "us_voter_registration_number": VOTING_AGE, "mx_ine_voter_card": VOTING_AGE, "fr_nne": VOTING_AGE,
    "gb_electoral_roll_number": 16, "br_titulo_eleitor": 16,
    "au_dva_file_number": 17,  # the file of a veteran: the youngest age of enlistment
    "be_eid_card_number": 12,  # the Belgian eID card; a younger child holds a Kids-ID
    # Medicare covers people from 65 and younger adults after two years of a disability benefit: no child holds a Medicare number of its own
    "us_medicare_mbi": ADULT, "us_medicare_hicn": ADULT,
    "tachograph_driver_card_number": ADULT,  # the card of a professional driver: a lorry or a coach is driven from 18 at the earliest
    # PAMI is the health scheme of retired persons (a woman retires at 60: from memory); a younger pensioner or relative is not made
    "ar_obra_social_affiliate_number": 60,
}
# Professions whose registrations this module makes, and the home domains of each: a document of one of these domains names no registration of
# another profession. A document of any other domain (a CV, a register, a tax file) can name every profession.
MEDICAL, LEGAL, PROPERTY, AVIATION = "medical", "legal", "property", "aviation"
PROFESSION_DOMAINS = {
    MEDICAL: frozenset({"health", "pharmacy"}), LEGAL: frozenset({"legal", "police", "real_estate"}), PROPERTY: frozenset({"real_estate"}),
    AVIATION: frozenset({"travel", "military"}),
}
# entity type -> start of the description of a taxonomy format -> the profession that the number registers. A format that is not here names
# no profession, or its entity type has one profession only (the sampler then chooses the document type).
PROFESSIONS: dict[str, dict[str, str]] = {
    "br_conselho_registration": {"doctor": MEDICAL, "nurse": MEDICAL, "lawyer": LEGAL},
    "es_colegiado": {"doctor": MEDICAL, "lawyer": LEGAL},
    "it_albo_iscrizione": {"doctor": MEDICAL},
    "pt_cedula_profissional": {"doctor": MEDICAL},
    "co_tarjeta_profesional": {"registro médico": MEDICAL},
    "professional_licence_generic": {"nurse": MEDICAL, "CH/AT doctor": MEDICAL, "pilot": AVIATION, "estate agent (FR)": PROPERTY},
    "bar_or_notary_number": {"US state bar": LEGAL, "FR": LEGAL, "GB solicitor": LEGAL},
}
# Domains whose documents check who a person is: they copy every number of the identity card, also the ones on its back.
IDENTITY_CHECK_DOMAINS = frozenset({"immigration", "banking", "public_admin", "police", "crypto", "gambling", "investment", "telecom", "legal", "travel",
                                    "assistant", "compliance", "security"})
# (entity type, start of the description of a taxonomy format) -> the domains whose documents hold a number of this format. A format that is
# not here stands in every document that lists its entity type. The domains are a judgement of this project, not taken from a source.
FORMAT_DOMAINS: dict[tuple[str, str], frozenset[str]] = {
    ("us_itin", "PTIN"): frozenset({"tax", "assistant"}),  # the number of a paid tax preparer: on a tax return, never on a loan application
    # the file of a student visa and the receipt of a pending case: not what a bank or a landlord asks for
    ("us_immigration_number", "SEVIS ID"): frozenset({"immigration", "education", "hr", "recruitment", "nonprofit", "legal", "assistant"}),
    ("us_immigration_number", "receipt number"): frozenset({"immigration", "legal", "nonprofit", "public_admin", "hr", "assistant"}),
    ("es_dni", "card support number"): IDENTITY_CHECK_DOMAINS,
    ("mx_ine_voter_card", "CIC"): IDENTITY_CHECK_DOMAINS, ("mx_ine_voter_card", "OCR"): IDENTITY_CHECK_DOMAINS,
    # the file number of the driving test: a driving school and the licence office use it; an insurer or a car rental asks for the licence number
    ("driving_licence_fr", "NEPH"): frozenset({"automotive", "public_admin", "police", "legal", "education", "family", "assistant"}),
}
# Entity type of a number of one patient -> document type -> the kinds of the number (PATIENT_NUMBER_PATTERNS) that a document of this type
# holds. A document type that is not here holds every kind. Measured in wide_pilot2: an accession number and a specimen number on two
# prescriptions. Since build round 5 each of these numbers has its own entity type, and the lists of the taxonomy name the number of a
# visit for no document type of a pharmacy (gate G3): the table holds no document type without a kind.
KIND_DOCUMENTS: dict[str, dict[str, tuple[str, ...]]] = {
    "health_authorisation_or_referral_number": {"pharmacy_prior_authorisation": ("prior authorisation",), "health_referral_letter": ("referral",)},
}
# Kind of zone of 2 x 36 characters -> the document types that show it. The scan of an identity card shows the zone of the card. A visa is
# a page of the passport of a foreigner: the scan of that page shows it, and an application form shows no zone of an earlier visa
# (measured in wide_pilot2: "V<IDN" on the scan of a Brazilian passport, "V<ZAF" as a field of an Italian visa application; in wide_pilot4
# "V<ESP" on a Spanish passport whose holder was born in Leganés). The zone of a visa is made for a foreigner only (FOREIGNER_FORMATS). A
# value that is made outside a sheet takes both kinds.
ZONE_DOCUMENTS: dict[str, frozenset[str]] = {"card": frozenset({"immigration_id_card_scan"}), "visa": frozenset({"immigration_visa_page_scan"})}
# Document types that are an identity document of the country of the sheet: the holder is a national, whatever else the sheet holds.
NATIONAL_SCANS = frozenset({"immigration_passport_scan", "immigration_id_card_scan"})
# One person, one status. Entity type -> the start of its formats that are the number of a foreigner ("" for every format); the other
# formats of ar_dni are the number of a national. The types of taxonomy.FOREIGNER_TYPES are numbers of a foreigner too.
FOREIGNER_FORMATS = {"es_nie": "", "us_itin": "ITIN", "ar_dni": "foreign resident", "visa_number": "", "mrz_td2_or_visa": "visa",
                     "residence_permit_other_country": "", **dict.fromkeys(ORIGIN_TYPES, "")}
# Entity type -> the start of its formats that are a document of a national, for a type that taxonomy.CITIZEN_TYPES does not hold. The
# number of a Spanish or a Colombian licence is the DNI or the cédula of its holder.
NATIONAL_FORMATS = {"mrz_td2_or_visa": "FR identity card", "driving_licence_es": "", "driving_licence_co": ""}
NATIONAL, FOREIGNER = "national", "foreigner"
ZONE_HOLDERS = {"card": NATIONAL, "visa": FOREIGNER}  # kind of zone of 2 x 36 characters (ZONE_DOCUMENTS) -> who holds it
# The postcode areas of Scotland and of Northern Ireland (the area TD also covers a part of England).
SCOTTISH_AREAS = frozenset("AB DD DG EH FK G HS IV KA KW KY ML PA PH TD ZE".split())
NORTHERN_IRISH_AREAS = frozenset({"BT"})

# The words that name a kind of number of one patient in a field label, in the six languages (a German label is one word or starts with
# the word in front of "-Nr."). The labels of the lists are made by a model from the cue words of the taxonomy, so these lists hold the
# words of those cues, of the labels that the lists of healthcare_visit_number held before build round 5 and of the labels of the label
# run of build round 5 (review of wave 3: 22 labels of that run held no listed word). A word is found without regard to case and accents.
ACCESSION_WORDS = ("Accession", "Eingangsnummer", "Eingangs", "accettazione", "n° d'accès", "acceso", "acesso")
SPECIMEN_WORDS = ("Specimen", "Sample", "prélèvement", "échantillon", "muestra", "Probennummer", "Proben", "Probe", "campione", "amostra")
LAB_ORDER_WORDS = ("order", "requisition", "demande", "petición", "solicitud", "orden", "Auftragsnummer", "Auftrags", "Laborauftragsnummer", "Laborauftrags",
                   "richiesta", "requisição", "pedido")
REPORT_WORDS = ("report", "compte rendu", "informe", "Befundnummer", "Befund", "referto", "relatório", "laudo")
PRESCRIPTION_WORDS = ("Prescription", "Rx", "ordonnance", "receta", "Rezeptnummer", "Rezept", "ricetta", "prescrizione", "receita", "prescrição")
AUTHORISATION_WORDS = ("Authorisation", "Authorization", "auth", "approval", "pre-approval", "preauthorization", "accord préalable", "entente préalable",
                       "autorisation", "autorización", "Genehmigungsnummer", "Genehmigungs", "Genehmigung", "Bewilligungsnummer", "Bewilligungs", "Bewilligung",
                       "Kostengutsprache", "autorizzazione", "autorização", "senha")
REFERRAL_WORDS = ("Referral", "volante", "derivación", "remisión", "referencia médica", "Überweisungsnummer", "Überweisungs", "Überweisung", "Zuweisungsnummer",
                  "Zuweisungs", "Zuweisung", "impegnativa", "richiesta di visita", "prescrizione specialistica", "credencial", "guia", "adressage",
                  "demande de consultation", "encaminhamento", "referenciação", "pedido de consulta")
# The words that name an imaging study itself: its number at the site stands under such a label as under a label of an accession.
STUDY_WORDS = ("Study ID", "Studien-ID", "Studiennummer", "Untersuchungsnummer", "Untersuchungs", "Identifiant de l'étude", "examen", "estudio", "esame",
               "studio", "exame", "estudo")
STUDY_UID = "DICOM study instance UID"
# A claim number is CASE_NUMBER (decision D34.3): a label with one of these words names no number of this module.
CLAIM_WORDS = ("claim", "claims", "sinistre", "siniestro", "reclamación", "reclamo", "Schadennummer", "Schadensnummer", "Schaden", "Schadens",
               "Leistungsfall", "sinistro", "reembolso", "remboursement")
# entity type -> kind of number -> the words that name this number in a field label. A label that holds a word of
# another kind is not used for a number (a word that names both kinds does not count). The kind "-" holds the words
# of numbers that this module does not make: no format of the taxonomy, or a format that is not verified.
NUMBER_LABELS: dict[str, dict[str, tuple[str, ...]]] = {
    "es_dni": {"DNI": ("DNI", "D.N.I.", "NIF", "Documento nacional de identidad"), "NIF without DNI": ("NIF",), "card support number": ("soporte",)},
    "mx_ine_voter_card": {"clave de elector": ("clave",), "CIC": ("CIC", "Código de identificación de credencial"), "OCR": ("OCR",)},
    "be_national_register_number": {"BIS": ("BIS",)},
    "ar_dni": {"-": ("Tipo y n° de documento",)},  # a label of two fields
    "co_cedula": {"cédula": ("Cédula", "cedula", "C.C."), "tarjeta de identidad": ("T.I.",)},
    "br_titulo_eleitor": {"-": ("Zona e seção",)},  # two other numbers of the voter card
    "us_voter_registration_number": {"Texas VUID": ("VUID",)},
    "it_carta_identita_number": {"electronic card": ("CIE", "elettronica")},
    "at_personalausweis_zmr": {"Personalausweis": ("Personalausweis-Nr.", "Personalausweisnummer", "personalausweis_nr", "Ausweisnr."),
                               "ZMR-Zahl": ("ZMR", "Zentrale Melderegisterzahl")},
    "us_itin": {"ITIN": ("ITIN", "Individual Taxpayer Identification Number", "Taxpayer ID", "Taxpayer identification number", "TIN"),
                "ATIN": ("ATIN", "Taxpayer ID", "Taxpayer identification number", "TIN"), "PTIN": ("PTIN",)},
    "es_tarjeta_sanitaria": {"CIP": ("CIP", "Código de identificación personal"), "Andalusia NUHSA": ("NUHSA",), "-": ("CIPA",)},
    "ca_health_card_number": {"Ontario": ("OHIP",), "PHN": ("PHN", "Personal Health Number")},
    "health_insurance_member_number": {"-": ("Group", "Seguridad Social", "tarjeta sanitaria", "CIP", "NSS", "KVNR", "Krankenversichertennummer", "SV", "e-card")},
    # the number of a visit alone (build round 5): a label that names another number of the patient is the label of that number's own type
    "healthcare_visit_number": {"-": (*ACCESSION_WORDS, *SPECIMEN_WORDS, *LAB_ORDER_WORDS, *REPORT_WORDS, *PRESCRIPTION_WORDS, *AUTHORISATION_WORDS,
                                      *REFERRAL_WORDS, *CLAIM_WORDS, "dossier patient", "Abrechnungsnummer")},
    "order_accession_specimen_or_report_number": {"accession": ACCESSION_WORDS, "specimen": SPECIMEN_WORDS, "order": LAB_ORDER_WORDS, "report": REPORT_WORDS},
    "imaging_study_identifier": {"accession": (*ACCESSION_WORDS, *STUDY_WORDS), STUDY_UID: ("UID", "Instance")},
    "health_authorisation_or_referral_number": {"prior authorisation": AUTHORISATION_WORDS, "referral": REFERRAL_WORDS, "-": CLAIM_WORDS},
    # the number of the invoice or of the statement is another number of the bill
    "patient_billing_account_number": {"-": ("invoice", "statement", "facture", "factura", "Rechnungsnummer", "Rechnungs", "Rechnung", "fattura", "fatura")},
    "passport_us": {"book": ("book",), "passport card": ("card",)},
    "mrz_td2_or_visa": {"visa": ("visa", "Visum", "visto", "visado"), "card": ("card", "carte", "Ausweis", "documento", "cartão")},
    "driving_licence_fr": {"NEPH": ("NEPH", "épreuve")},
    "us_immigration_number": {"A-Number": ("A-Number", "a_number", "Alien Registration", "USCIS"), "receipt number": ("Receipt",), "I-94": ("I-94",),
                              "SEVIS ID": ("SEVIS",)},
    "gb_brp_share_code": {"-": ("Share code", "share_code", "Home Office reference")},
    "au_visa_grant_immicard": {"-": ("Visa grant", "Grant number", "visa_grant_number")},
    "ca_uci_permit_number": {"-": ("PR card", "Permit number", "Document number", "carte de résident permanent", "carte RP", "CSQ")},
    "fr_numero_etranger": {"numéro étranger": ("étranger", "AGDREF", "numero_etranger"), "card number": ("titre de séjour", "carte de séjour")},
    "co_cedula_extranjeria": {"cédula de extranjería": ("extranjería", "cedula_extranjeria", "C.E.", "CE"), "PPT": ("PPT", "Permiso por protección temporal")},
    # the number of the visa itself, a Known Traveler Number, and the numbers of an application or of a travel authorisation, which are not made
    "visa_number": {"sticker": ("Visa", "Visum", "Visums", "Visumnummer", "Visanummer", "visado", "visto"), "KTN": ("Known Traveler", "KTN"),
                    "-": ("ESTA", "eTA", "ETIAS", "application", "authorisation", "authorization", "reference", "demande", "autorisation", "solicitud",
                          "autorización", "Antragsnummer", "pratica", "autorizzazione", "pedido", "autorização")},
    "fr_rpps_adeli": {"RPPS": ("RPPS",), "ADELI": ("ADELI",)},
    "gb_gmc_nmc": {"GMC": ("GMC",), "NMC": ("NMC",)},
    "au_ahpra": {"Ahpra": ("Ahpra",), "Medicare provider number": ("Provider", "Prescriber", "provider_number")},
    "at_aerztekammer_number": {"-": ("ÖÄK-Arztnummer", "Arztnummer", "Ärztekammer-Nr.", "ÖÄK-Nr.", "oeak_arztnummer")},
    "pt_cedula_profissional": {"doctor": ("OM",), "cédula profissional": ("Ordem dos Advogados",)},
    "ar_matricula_profesional": {"national": ("M.N.", "nacional"), "provincial": ("M.P.",)},
    "co_tarjeta_profesional": {"tarjeta profesional": ("tarjeta", "T.P.", "tarjeta_profesional"), "registro médico": ("Registro médico", "R.M.")},
    "it_albo_iscrizione": {"-": ("Iscritto",)},  # a label with a grammatical gender
    "professional_licence_generic": {
        "nurse": ("ordre", "colegiado", "Cédula profesional", "Matrícula profesional", "habilitación", "Approbationsnummer", "abilitazione"),
        "estate agent (FR)": ("carte professionnelle",), "-": ("GLN",),
    },
    "bar_or_notary_number": {"US state bar": ("Bar", "Attorney"), "GB solicitor": ("SRA", "Solicitor"),
                             "-": ("Notary", "Law Society", "Practising certificate", "barreau")},
    "orcid_id": {"as URL": ("URL", "Link", "Profil", "Perfil")},
}
# entity type -> the words of which every field label that the maker uses holds one. The id of a patient record has its label only under a
# key that names the patient (rule M08): under "Subject reference" or "Record ID" the same string has no label.
LABEL_MUST_NAME = {"fhir_patient_reference_id": re.compile(r"patient|pacient|pazient|utente|doente", re.IGNORECASE)}
# The entity types whose kinds of number show in the number itself (a prefix "RFL-", the dots of a UID): a field label stands over the
# kind that it names, and a label that names no kind is not used. Measured in the review of wave 3, before this rule: 48 of 300 numbers
# of an authorisation or a referral under a label of the other kind ("Prior approval number" over "RFL-615276").
NAMED_KINDS = frozenset({"order_accession_specimen_or_report_number", "imaging_study_identifier", "health_authorisation_or_referral_number"})


# ---------- helpers ----------

def _fill(rng: random.Random, pattern: str) -> str:
    """The pattern with random characters: '#' a digit, '%' a digit from 1 to 9, '@' a capital letter and the classes
    of FILL. Every other character stays."""
    return fill(rng, pattern, FILL)


def _mixed(rng: random.Random, length: int) -> str:
    """Capital letters and digits, with at least one of each."""
    while True:
        text = _fill(rng, "&" * length)
        if not text.isdigit() and not text.isalpha():
            return text


def _group(text: str, sizes: Iterable[int], separator: str = " ") -> str:
    """The text cut into groups of these sizes."""
    return separator.join(cut(text, tuple(sizes)))


def _dotted(number: int) -> str:
    """A number with dots between its thousands: 1.032.482.917."""
    return f"{number:,}".replace(",", ".")


def _fold(text: str) -> str:
    """The text in capital letters without accents. Spaces, hyphens and apostrophes stay."""
    return latin(text).upper()


def _name_words(name: str) -> list[str]:
    """The words of a name, each with its letters A-Z only. A hyphen separates two words."""
    words = ["".join(char for char in word if char in LETTERS) for word in _fold(name).replace("-", " ").split()]
    return [word for word in words if word]


def _name_letters(name: str) -> str:
    """All letters A-Z of a name, in one string."""
    return "".join(_name_words(name))


def _alnum(text: str) -> str:
    """The letters and digits of a number, in capital letters."""
    return "".join(char for char in text.upper() if char.isalnum())


def _stable(text: str, modulus: int) -> int:
    """A number below `modulus` that is always the same for the same text."""
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big") % modulus


def _dated(rng: random.Random, pattern: str, today: datetime.date) -> str:
    """The pattern with YYYY or YY replaced by the year of the document or by one of the three years before."""
    year = today.year - rng.choice((0, 0, 0, 1, 1, 2, 3))
    return pattern.replace("YYYY", str(year)).replace("YY", f"{year % 100:02d}")


def _checked(draw: Callable[[], str], check: Callable[[str], str | None]) -> str:
    """A drawn body with its check digits. A body that has none (the number is not issued) is drawn again."""
    while True:
        body = draw()
        digit = check(body)
        if digit is not None:
            return body + digit


def _number_by_birth(own: random.Random, person: Person, by_birth: Sequence[tuple[int, int]], spread: int) -> int:
    """A number of a register that gives its numbers in the order of the births: between the numbers of the two years of the table around
    the day of birth, moved by up to `spread` (the numbers of one year of births were not given in one row)."""
    year = person.birth.year + person.birth.timetuple().tm_yday / 366
    around = [(start, end) for start, end in itertools.pairwise(by_birth) if start[0] <= year < end[0]]
    if not around:
        raise ValueError(f"no number of this register for a birth in {person.birth.year}: its table holds the births from {by_birth[0][0]} to {by_birth[-1][0] - 1}")
    (first, low), (last, high) = around[0]
    return round(low + (high - low) * (year - first) / (last - first)) + own.randint(-spread, spread)


# ---------- formats, field labels and the Made of a number ----------

@functools.cache
def _descriptions(entity_type_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The descriptions of the verified formats that the taxonomy offers to a document of this country and language."""
    return tuple(taxonomy.description_of(form) for form in taxonomy.formats_for(entity_type_id, country, lang))


def _format(entity_type_id: str, context: Context, start: str = "") -> str:
    """The description of the one taxonomy format of this entity type, for the document, that starts with `start`."""
    found = [description for description in _descriptions(entity_type_id, context.country, context.lang) if description.startswith(start)]
    if len(found) != 1:
        raise ValueError(f"{entity_type_id}: {len(found)} formats of {context.country} in {context.lang} start with {start!r}")
    return found[0]


def _holds(label: str, words: Sequence[str]) -> bool:
    """True if the label holds one of the words as a whole word, in any case and without regard to accents. An underscore separates two
    words, as a space does: the key "num_accord_prealable" holds "accord préalable"."""
    plain = latin(label).replace("_", " ")
    return any(re.search(rf"(?<!\w){re.escape(latin(word).replace('_', ' '))}(?!\w)", plain, re.IGNORECASE) for word in words)


@functools.cache
def _labelled(entity_type_id: str, country: str, lang: str) -> bool:
    """True if the entity type has field labels for a document of this country and language."""
    try:
        return bool(field_labels(entity_type_id, lang, country))
    except KeyError:
        return False


def of_kind(entity_type_id: str, kind: str, labels: Iterable[str]) -> tuple[str, ...]:
    """The labels of a list that fit one kind of the numbers of an entity type (NUMBER_LABELS): those without a word of another kind, for
    a type of NAMED_KINDS only those with a word of this kind, and for a type of LABEL_MUST_NAME those that hold one of its words. The
    label builder reads it too (wide_pools.unnamed_kinds, wide_pools.within_the_limit)."""
    names, needed = NUMBER_LABELS.get(entity_type_id, {}), LABEL_MUST_NAME.get(entity_type_id)
    own = names.get(kind, ())
    other = tuple(word for key, words in names.items() if key != kind for word in words if word not in own)
    named = entity_type_id in NAMED_KINDS
    return tuple(label for label in labels
                 if not _holds(label, other) and (not named or _holds(label, own)) and (needed is None or needed.search(label)))


_of_kind = of_kind  # the old name, until wide_pools.py (package places-2) calls of_kind in its two places: then this line goes


@functools.cache
def _labels(entity_type_id: str, country: str, lang: str, kind: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The field labels of an entity type that fit one kind of its numbers (NUMBER_LABELS): all of them, and those that
    are written words (no key of a data format)."""
    fitting = of_kind(entity_type_id, kind, field_labels(entity_type_id, lang, country))
    return fitting, tuple(label for label in fitting if not KEY_LABEL.fullmatch(label))


# An identity number of a country of origin whose field labels hold no short name of the number (a cédula; a RUT, a DNI, a BSN and a PESEL
# have one, and it is their key in every key language): in a file with English keys it stands under the keys of the identity number of
# another country. Measured after the label run: 149 of 449 draws of ec_cedula were Unfit, all on a sheet with English keys.
ENGLISH_LABELS_OF = dict.fromkeys(("ec_cedula", "uy_ci", "ve_ci", "py_ci"), "identity_document_number_foreign")


@functools.cache
def _english_labels(entity_type_id: str, kind: str) -> tuple[str, ...]:
    """The English field labels of the same number: the keys of a sheet with English keys (common.labels_for, D18)."""
    return of_kind(entity_type_id, kind, english_labels(ENGLISH_LABELS_OF.get(entity_type_id, entity_type_id)))


def _cue(rng: random.Random, context: Context, entity_type_id: str, kind: str = "") -> str:
    """A field label for a number of this kind that the sheet can show (common.labels_for: no word of another domain, the label style
    and the key language of the sheet): any fitting label on a field or cell layout, a written one elsewhere. In a column it is the label
    of the first row, when that label fits the number."""
    candidates = _labels(entity_type_id, context.country, context.lang, kind)[not (context.field or context.cell)]
    if not candidates:
        raise ValueError(f"{entity_type_id}: no field label of {context.country} in {context.lang} fits the number {kind!r}")
    labels = labels_for(candidates, context, _english_labels(entity_type_id, kind))
    first = context.column.get(entity_type_id)
    return first.cue if first is not None and first.cue in labels else rng.choice(labels)


def _kinds(context: Context, entity_type_id: str, kinds: Iterable[str]) -> list[str]:
    """The kinds of number of an entity type that have a written field label in the country and language of the document."""
    return [kind for kind in kinds if _labels(entity_type_id, context.country, context.lang, kind)[1]]


def _made(rng: random.Random, context: Context, entity_type_id: str, value: str, start: str = "", kind: str | None = None, cue: str | None = None) -> Made:
    """The Made of a number in the taxonomy format that starts with `start`.

    kind: the kind of number in NUMBER_LABELS, when it is not `start`.
    cue: the cue word of the format itself ('CRM/SP', 'GLN'). Outside field and cell layouts the text is then 'cue value'.
    Without it the cue is a field label; a type with evidence "shape" has none outside field and cell layouts.
    A value shorter than MIN_FREE_MATCH_LENGTH stands in a carrier: 'label: value' on a field or cell layout, 'label value' elsewhere.
    In a file of a fixed syntax the cue is the tag of the syntax for the number (registry_finance.syntax_tags: 'PID-19', 'SSR DOCS').
    """
    form = _format(entity_type_id, context, start)
    labelled = context.field or context.cell
    short = len(value) < taxonomy.MIN_FREE_MATCH_LENGTH
    tags, first = syntax_tags(context, entity_type_id, form, value), context.column.get(entity_type_id)
    if tags:  # a file of a fixed syntax: the field code or the segment code of the syntax, as it is
        cue = first.cue if first is not None and first.cue in tags else rng.choice(tags)
    elif cue is None and (labelled or short or taxonomy.ENTITY[entity_type_id].evidence == "cue"):
        cue = _cue(rng, context, entity_type_id, start if kind is None else kind)
    elif cue is not None and not labelled:
        return inside(f"{cue} {value}", value, form, cue)
    elif cue is not None:  # the cue word of the format is the field label: in the label style of the sheet
        cue = labels_in_style((cue,), context.label_style)[0]
    if short:
        return inside(f"{cue}: {value}" if labelled else f"{cue} {value}", value, form, cue)
    return whole(value, form, cue or "")


def _fits_domain(entity_type_id: str, start: str, domain: str) -> bool:
    """True if a document of this domain can hold a number of the format that starts with `start`: the domains of the format
    (FORMAT_DOMAINS), and for the registration of a profession the rule of PROFESSIONS. Every format fits a value that is made outside a
    sheet (domain "")."""
    if not domain:
        return True
    if domain not in FORMAT_DOMAINS.get((entity_type_id, start), (domain,)):
        return False
    profession = PROFESSIONS.get(entity_type_id, {}).get(start)
    if profession is None:
        return True
    return domain in PROFESSION_DOMAINS[profession] or not any(domain in domains for domains in PROFESSION_DOMAINS.values())


# The words of a role (Context.role, in the words of taxonomy.SCENE) that name a profession with a register of its own.
ROLE_WORDS = {
    "doctor": re.compile(r"doctor|physician|surgeon|radiologist|pathologist|psychiatrist|anaesthetist|paediatrician|\bGP\b|dentist|consultant who|specialist who",
                         re.IGNORECASE),
    "nurse": re.compile(r"nurse|midwife|care assistant|\bcarer\b", re.IGNORECASE),
    "lawyer": re.compile(r"lawyer|solicitor|barrister|notary|\bcounsel\b|advocate", re.IGNORECASE),
    "pilot": re.compile(r"pilot", re.IGNORECASE),
}
# entity type -> start of the description of a taxonomy format -> the key of ROLE_WORDS of the profession that the format registers. A
# person whose role names one of these professions gets a number of that profession: the ward doctor who signs a discharge letter has a
# CRM number, not the COREN number of a nurse (reading of round 3: 7 of 9 Brazilian council numbers of a doctor were of another council).
FORMAT_ROLES: dict[str, dict[str, str]] = {
    "br_conselho_registration": {"doctor": "doctor", "nurse": "nurse", "lawyer": "lawyer"},
    "es_colegiado": {"doctor": "doctor", "lawyer": "lawyer"},
    "it_albo_iscrizione": {"doctor": "doctor"},
    "professional_licence_generic": {"nurse": "nurse", "CH/AT doctor": "doctor", "pilot": "pilot"},
}


def _fits_role(entity_type_id: str, start: str, role: str) -> bool:
    """True if a person of this role can hold a number of the format: the role names no profession of ROLE_WORDS, the format registers
    none of them, or the format registers the profession that the role names."""
    named = [profession for profession, words in ROLE_WORDS.items() if words.search(role)]
    registers = FORMAT_ROLES.get(entity_type_id, {}).get(start)
    return not named or registers is None or registers in named


def _in_domain(context: Context, entity_type_id: str, starts: Iterable[str]) -> list[str]:
    """The formats, by the start of their description, that fit the domain of the document and the role of the person. Unfit when none does."""
    fitting = [start for start in starts if _fits_domain(entity_type_id, start, context.domain) and _fits_role(entity_type_id, start, context.role)]
    if not fitting:
        raise Unfit(f"{entity_type_id}: a document of the domain {context.domain!r} holds no number of these formats for a person with the role {context.role!r}")
    return fitting


def status_of(entity_type_id: str, made: Made) -> str:
    """What a value says about its person: NATIONAL (a number that only a national of the country of the document holds), FOREIGNER (a
    number of a foreigner in that country) or "" (a value that both hold, and every value that is no number of this module)."""
    start, national = FOREIGNER_FORMATS.get(entity_type_id), NATIONAL_FORMATS.get(entity_type_id)
    if entity_type_id in taxonomy.FOREIGNER_TYPES or start is not None and made.format.startswith(start):
        return FOREIGNER
    return NATIONAL if entity_type_id in taxonomy.CITIZEN_TYPES or national is not None and made.format.startswith(national) else ""


def state_named(nationality: str) -> str:
    """The state (ISO 3166-1 alpha-3) that a nationality value names: "PRT" for "portugaise", "Portuguese" and "PRT". "" for a
    nationality that NATIONALITY_WORDS does not know."""
    if STATE_CODE.fullmatch(nationality):
        return nationality
    plain = latin(nationality).lower()
    return next((state for state, words in _NATIONALITY.items() if words.search(plain)), "")


def status_shown(context: Context) -> tuple[str, str]:
    """What the sheet says about the person in the country of the document, and what says it: NATIONAL with "document type" on the scan of
    an identity document of the country (NATIONAL_SCANS), else NATIONAL or FOREIGNER with the entity type of a number of this module, with
    "nationality_or_citizenship" or with "role"; ("", "") when the sheet says nothing. A nationality that is not the one of the state of
    the document is the nationality of a foreigner, also when NATIONALITY_WORDS does not know it."""
    if context.document_type in NATIONAL_SCANS:
        return NATIONAL, "document type"
    for held, value in context.values.items():
        status = status_of(held, value)
        if status:
            return status, held
    nationality = context.values.get("nationality_or_citizenship")
    if nationality is not None:
        return (NATIONAL if state_named(nationality.value) == HOME_STATES[context.country] else FOREIGNER), "nationality_or_citizenship"
    for status, words in ((FOREIGNER, FOREIGNER_ROLE), (NATIONAL, NATIONAL_ROLE)):
        if words.search(context.role):
            return status, "role"
    return "", ""


def origin_shown(context: Context) -> str | None:
    """The state of origin of a foreigner that the sheet shows (ISO 3166-1 alpha-3): the state that the nationality of the sheet names (""
    when NATIONALITY_WORDS does not know it), else the state of an identity number of a country of origin (ORIGIN_TYPES). None when the
    sheet shows no origin."""
    nationality = context.values.get("nationality_or_citizenship")
    if nationality is not None:
        return state_named(nationality.value)
    return next((state for entity_type_id, state in ORIGIN_TYPES.items() if entity_type_id in context.values), None)


def needs_no_visa(context: Context, state: str) -> bool:
    """True if the sheet is the visa page of a state of FREE_MOVEMENT (ZONE_DOCUMENTS) and `state` is such a state too: its nationals hold
    no visa of the state of the document."""
    return context.document_type in ZONE_DOCUMENTS["visa"] and {state, HOME_STATES[context.country]} <= FREE_MOVEMENT


def origin_state(context: Context) -> str:
    """The state of origin of a foreigner (ISO 3166-1 alpha-3): the state that the sheet shows (origin_shown), else one state that the
    person keeps in every maker (common.owned), drawn by ORIGIN_WEIGHTS among the states that are not the state of the document and
    whose nationals need a visa where the sheet is a visa page (needs_no_visa)."""
    shown = origin_shown(context)
    if shown is not None:
        return shown
    states = [state for state in ORIGIN_WEIGHTS if state != HOME_STATES[context.country] and not needs_no_visa(context, state)]
    return owned(context.person, "origin state").choices(states, [ORIGIN_WEIGHTS[state] for state in states])[0]


def _one_status(entity_type_id: str, made: Made, context: Context) -> None:
    """Unfit when the value shows another status of the person than the sheet does (status_shown; see "One person, one status").
    The rule works in both orders, so no number of a national is registered with after= for it: the sheet builder puts a value that a
    maker reads on the sheet first, and a nationality from the list in front of every passport would leave few sheets with a passport
    of the country (the list holds about 200 nationalities)."""
    status = status_of(entity_type_id, made)
    shown, source = status_shown(context) if status else ("", "")
    if shown and shown != status:
        raise Unfit(f"{entity_type_id}: a number of a {status} for a person whose sheet says {shown} ({source})")


def _style_of(value: str) -> str:
    """The way a value is written (Made.style). A value without a letter: its shape, each digit as a 9 ('99.999.999-9').
    A value with letters: the case of its letters and the signs that it holds ('upper [-]'); its letters and digits can
    stand at other places in the next value of the same format."""
    if not any(char.isalpha() for char in value):
        return "".join("9" if char.isdigit() else char for char in value)
    case = "upper" if value.isupper() else "lower" if value.islower() else "mixed"
    return f"{case} [{''.join(sorted({char for char in value if not char.isalnum()}))}]"


def _separated(made: Made, dots: bool) -> Made:
    """The Made with a style that names the separators only: the length of the number and a letter as its check character follow the
    person, and a column of such numbers is written in one way."""
    return replace(made, style="with dots" if dots else "plain")


def _in_column(function: Maker, entity_type_id: str) -> Maker:
    """The maker with the age rule of its entity type (MIN_AGES), the rule of one status of a person (_one_status) and the style of its
    values (Made.style): the one that the maker names, else the way the value is written (_style_of). For a further row of a column (Context.column) it draws again, up
    to COLUMN_TRIES times, until the value has the format, the cue and the style of the first row."""

    def make_row(rng: random.Random, context: Context) -> Made:
        if age_in_years(context) < MIN_AGES.get(entity_type_id, 0):
            raise Unfit(f"{entity_type_id}: the person is under {MIN_AGES[entity_type_id]} years old")
        first = context.column.get(entity_type_id)
        for _ in range(COLUMN_TRIES if first is not None else 1):
            made = function(rng, context)
            made = made if made.style else replace(made, style=_style_of(made.value))
            if first is None or (made.format, made.cue, made.style) == (first.format, first.cue, first.style):
                _one_status(entity_type_id, made, context)
                return made
        raise Unfit(f"{entity_type_id}: the person has no number that is written like the first row of the column ({first.format!r}, {first.style!r})")

    return make_row


def _maker(*entity_type_ids: str, where: Serves | None = None, after: tuple[str, ...] = ()) -> Callable[[Maker], Maker]:
    """Register a maker of this module. It is served where the entity type has field labels and a verified format, and
    where `where` (country, language) holds. The registered maker follows the first row of a column (_in_column)."""

    def register(function: Maker) -> Maker:
        for entity_type_id in entity_type_ids:
            def served(country: str, lang: str, entity_type_id: str = entity_type_id) -> bool:
                return _labelled(entity_type_id, country, lang) and bool(_descriptions(entity_type_id, country, lang)) and (where is None or where(country, lang))

            maker(entity_type_id, serves=served, after=after)(_in_column(function, entity_type_id))
        return function

    return register


# ---------- the identity documents of a person: issue day, expiry day ----------

DATE_IN_DIGITS = re.compile(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})")


def _month_first(context: Context) -> bool:
    """True if the sheet writes the month of a date in digits in front of the day: read from how the sheet writes the 31st of a month
    (common.numeric_date: the date style of the sheet, outside a sheet the usual pattern of the country)."""
    return not numeric_date(context, datetime.date(2001, 1, 31)).startswith("31")


def _sheet_date(context: Context) -> tuple[bool, datetime.date] | None:
    """The issue or expiry date that the sheet already holds for the person: (True for an expiry date, the day).
    Unfit when the date is not written in digits: a zone cannot agree with a date that this module cannot read."""
    made = context.values.get("date_of_issue_or_expiry")
    if made is None:
        return None
    value, found = made.value, DATE_IN_DIGITS.fullmatch(made.value)
    if re.fullmatch(r"\d{6}", value):  # the form of a machine-readable zone
        year, month, day = 2000 + int(value[:2]), int(value[2:4]), int(value[4:])
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        year, month, day = map(int, value.split("-"))
    elif found:
        first, second, year = map(int, found.groups())
        month, day = (first, second) if _month_first(context) else (second, first)
        year += 2000 if year < 100 else 0
    else:
        raise Unfit(f"the date {value!r} of the sheet is not written in digits")
    try:
        return not made.format.startswith("issue"), datetime.date(year, month, day)
    except ValueError as error:
        raise Unfit(f"the date {value!r} of the sheet cannot be read") from error


def _expiry(context: Context) -> datetime.date:
    """The day the document of a machine-readable zone ends: the expiry date of the sheet, or the end of the validity
    after the issue date of the sheet, or the end of the validity of the documents that the person holds."""
    shown = _sheet_date(context)
    if shown is None:
        return valid_until(context.person, issue_day(context.person, context.today))
    is_expiry, day = shown
    return day if is_expiry else valid_until(context.person, day)


def _shown(context: Context, entity_type_id: str, starts: tuple[str, ...]) -> str | None:
    """The letters and digits of the number that the sheet already holds for an entity type, when its format starts with
    one of `starts`; None when the sheet has no such number."""
    made = context.values.get(entity_type_id)
    return _alnum(made.value) if made is not None and made.format.startswith(starts) else None


# ---------- check digits, from the check_rule of the taxonomy ----------

def _mod11_low(total: int) -> str:
    """The modulus-11 digit of CPF, NIF and the Portuguese civil number: 0 when the rest is below 2, else 11 minus the rest."""
    rest = total % 11
    return str(0 if rest < 2 else 11 - rest)


def _digit_sums(digits: str, weights: Iterable[int]) -> int:
    """The sum of the digit sums of the products digit x weight."""
    return sum(sum(divmod(int(digit) * weight, 10)) for digit, weight in zip(digits, weights, strict=True))


def mrz_digit(field: str) -> str:
    """The 7-3-1 check digit of a field of a machine-readable zone."""
    return str(sum((0 if char == "<" else int(char, 36)) * weight for char, weight in zip(field, itertools.cycle((7, 3, 1)))) % 10)


def belgian_key(body: str, born_2000_or_later: bool) -> str:
    return f"{97 - int(('2' if born_2000_or_later else '') + body) % 97:02d}"


def belgian_card_key(body: str) -> str:
    return f"{int(body) % 97 or 97:02d}"


def dni_letter(number: int) -> str:
    return "TRWAGMYFPDXBNJZSQVHLCKE"[number % 23]


CURP_VALUES = "0123456789ABCDEFGHIJKLMNÑOPQRSTUVWXYZ"


def curp_digit(body: str) -> str:
    return str(-sum(CURP_VALUES.index(char) * (18 - index) for index, char in enumerate(body)) % 10)


def cartao_cidadao_digit(body: str) -> str:
    """The last character of a Cartão de Cidadão number: Luhn with A=10..Z=35 over the 11 characters before it."""
    total = 0
    for index, char in enumerate(reversed(body)):
        value = int(char, 36)
        if index % 2 == 0:
            value = value * 2 - 9 if value > 4 else value * 2
        total += value
    return str(-total % 10)


def cpf_digits(body: str) -> str:
    first = _mod11_low(weighted(body, range(10, 1, -1)))
    return first + _mod11_low(weighted(body + first, range(11, 1, -1)))


def titulo_digits(serial: str, state: str) -> str:
    def digit(total: int) -> int:
        rest = total % 11
        if rest == 10:
            return 0
        return 1 if rest == 0 and state in ("01", "02") else rest

    first = digit(weighted(serial, range(2, 10)))
    return f"{first}{digit(int(state[0]) * 7 + int(state[1]) * 8 + first * 9)}"


def utr_digit(body: str) -> str:
    return "21987654321"[weighted(body, (6, 7, 8, 9, 10, 5, 4, 3, 2)) % 11]


def tfn_digit(body: str) -> str | None:
    """The ninth digit has weight 10, so it is the rest of the first eight; None when that rest is 10."""
    digit = weighted(body, (1, 4, 3, 7, 5, 8, 6, 9)) % 11
    return None if digit == 10 else str(digit)


def numero_fiscal_key(body: str) -> str:
    return f"{int(body) % 511:03d}"


CF_ODD = (1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23)


def codice_fiscale_letter(body: str) -> str:
    total = 0
    for index, char in enumerate(body):
        value = int(char) if char.isdigit() else ord(char) - 65
        total += CF_ODD[value] if index % 2 == 0 else value
    return chr(65 + total % 26)


def nir_key(body: str) -> str:
    return f"{97 - int(body.replace('2A', '19').replace('2B', '18')) % 97:02d}"


def ean13_digit(body: str) -> str:
    return str(-weighted(body, (1, 3) * 6) % 10)


def rvnr_digit(body: str) -> str:
    return str(_digit_sums(body[:8] + f"{ord(body[8]) - 64:02d}" + body[9:], (2, 1, 2, 5, 7, 1, 2, 1, 2, 1, 2, 1)) % 10)


def svnr_digit(body: str) -> str | None:
    """The check digit for serial + DDMMYY; None when it would be 10: such a serial is not issued."""
    digit = weighted(body, (3, 7, 9, 5, 8, 4, 2, 1, 6)) % 11
    return None if digit == 10 else str(digit)


def pis_digit(body: str) -> str:
    digit = 11 - weighted(body, (3, 2, 9, 8, 7, 6, 5, 4, 3, 2)) % 11
    return str(0 if digit > 9 else digit)


def nhs_digit(body: str) -> str | None:
    """Also for the CHI and the H&C number. None when the digit would be 10: such a number is not issued."""
    digit = 11 - weighted(body, range(10, 1, -1)) % 11
    return None if digit == 10 else str(digit % 11)


def medicare_digit(body: str) -> str:
    return str(weighted(body, (1, 3, 7, 9, 1, 3, 7, 9)) % 10)


def bc_phn_digit(body: str) -> str | None:
    """The check digit of a British Columbia PHN (9 + 8 digits); None when it would be above 9."""
    digit = 11 - sum(int(char) * weight % 11 for char, weight in zip(body[1:], (2, 4, 8, 5, 10, 9, 7, 3), strict=True)) % 11
    return None if digit > 9 else str(digit)


def kvnr_digit(body: str) -> str:
    return str(_digit_sums(f"{ord(body[0]) - 64:02d}" + body[1:], (1, 2) * 5) % 10)


def cnh_digits(body: str) -> str | None:
    """None when the first digit would be 10: the second digit then takes an offset, and that case is not made."""
    first, second = weighted(body, range(9, 0, -1)) % 11, weighted(body, range(1, 10)) % 11
    return None if first == 10 else f"{first}{0 if second == 10 else second}"


def dea_digit(body: str) -> str:
    return str((int(body[0]) + int(body[2]) + int(body[4]) + 2 * (int(body[1]) + int(body[3]) + int(body[5]))) % 10)


def orcid_digit(body: str) -> str:
    total = 0
    for char in body:
        total = (total + int(char)) * 2
    return "0123456789X"[(12 - total % 11) % 11]


def steuernummer_digit(body: str, factors: tuple[int, ...], rest_is_digit: bool) -> str | None:
    """The check digit of a German Steuernummer over the first 12 digits of its federal form (ELSTER '11er-Verfahren').
    None when it would be 10: such a number is not issued."""
    rest = weighted(body, factors) % 11
    digit = rest if rest_is_digit else (11 - rest) % 11
    return None if digit == 10 else str(digit)


def niss_digit(body: str) -> str:
    return str(9 - weighted(body, (29, 23, 19, 17, 13, 11, 7, 5, 3, 2)) % 10)


def utente_digit(body: str) -> str | None:
    """ISO 7064 MOD 11-2 over the first 8 digits of a Portuguese SNS user number; None when it would be 10."""
    product = 0
    for char in body:
        product = (product + int(char)) * 2 % 11
    digit = (12 - product) % 11
    return None if digit == 10 else str(digit)


def cns_provisional_digit(body: str) -> str | None:
    """The 15th digit of a Brazilian CNS that starts with 7, 8 or 9: the weighted sum of all digits is a multiple of 11."""
    digit = -weighted(body, range(15, 1, -1)) % 11
    return None if digit == 10 else str(digit)


def cns_definitive(pis: str) -> str:
    """The CNS of a person with this PIS: PIS + 000 + check digit, or PIS + 001 + check digit when the first check is 10."""
    total = weighted(pis, range(15, 4, -1))
    digit = -total % 11
    return f"{pis}001{-(total + 2) % 11}" if digit == 10 else f"{pis}000{digit}"


PROVIDER_LOCATIONS = "0123456789ABCDEFGHJKLMNPQRTUVWXY"


def provider_letter(stem: str, location: str) -> str:
    return "YXWTLKJHFBA"[(weighted(stem, (3, 5, 8, 4, 2, 1)) + PROVIDER_LOCATIONS.index(location) * 6) % 11]


def zsr_letter(body: str) -> str | None:
    """The letter of a Swiss ZSR number; None when the rest is 0: such a number has no letter."""
    rest = weighted(body, (6, 5, 4, 3, 2, 1)) % 26
    return LETTERS[rest - 1] if rest else None


def fuehrerschein_digit(body: str) -> str:
    return "0123456789X"[sum(int(char, 36) * weight for char, weight in zip(body, range(9, 0, -1), strict=True)) % 11]


def inami_key(body: str) -> str:
    return f"{97 - int(body) % 97:02d}"


# ---------- types that are a plain shape ----------

# entity type -> (start of the description of a taxonomy format, patterns for _fill), one entry per format
SHAPES: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "it_tessera_elettorale": (("9 digits", ("#########",)),),
    "gb_electoral_roll_number": (
        ("polling district", ("@@%-%###", "@@-%###", "@@@-%##", "@@%-%##", "@@@%-%###")),
        ("with suffix", ("@@ %###/%", "@@% %##/%", "@@@ %###/%")),
    ),
    "us_voter_registration_number": (
        ("state or county number", ("#######", "########", "00#######", "%#########", "%##########", "############")),
        ("Texas VUID", ("1#########", "2#########")),
    ),
    "fr_nne": (("8 or 9 digits", ("%#######", "%########")),),
    "au_centrelink_crn": (("9 digits + letter", ("%## ### ###@", "%########@")),),
    "driving_licence_au": (
        ("NSW", ("%#######",)), ("Victoria", ("0########", "%########")), ("Queensland", ("%########",)), ("Western Australia", ("%######",)),
    ),
    "driving_licence_at": (("8 digits", ("%#######",)),),
    "driving_licence_it": (("U1", ("U1&&&&&&&@",)),),
    "es_tie_card": (("E + 8 digits", ("E########",)),),
    "co_cedula_extranjeria": (("cédula de extranjería", ("%#####", "%######")), ("PPT", ("%######", "%######", "%######", "%#######", "%#####"))),
    "gb_brp_share_code": (("BRP", ("Z@%######", "Z@%######", "Z@X######", "@@%######")),),
    "au_visa_grant_immicard": (("ImmiCard", ("EIS######", "EIS######", "AMS######", "AMS######", "PRE######")),),
    "ca_uci_permit_number": (("UCI, 8 digits", ("%###-####", "%###-####", "%#######")), ("UCI, 10 digits", ("%#-####-####", "%#-####-####", "%#########"))),
    "br_rnm": (("letter + 6 digits", ("V######-#", "G######-#", "F######-#", "@######-#", "@######-#", "@#######")),),
    "pt_cedula_profissional": (("cédula profissional", ("%####", "%#####")), ("doctor", ("%####",))),
    "mx_cedula_profesional": (("7-8 digits", ("%######", "%#######")),),
    "ar_matricula_profesional": (("national", ("%#####", "%####")), ("provincial", ("%####",))),
    "co_tarjeta_profesional": (("tarjeta profesional", ("%#####", "%##.###")), ("registro médico", ("%####",))),
    "at_aerztekammer_number": (("Vertragspartnernummer", ("%#####",)),),
    # generic numbers of another country (decision D43): a free shape, 10 to 12 characters
    "tax_id_other_country": (("digits", ("%#########", "%##########", "%###########")),
                             ("letters and digits", ("@#########", "@@#########", "%########@", "@#########@#", "%#######@@##"))),
    "social_security_number_other_country": (("digits", ("%#########", "%##########", "%###########")),
                                             ("letters and digits", ("%#######@###", "%#####@####", "@@########", "%########@#", "@##########"))),
    "residence_permit_other_country": (("2 letters", ("@@#######",)), ("9 letters and digits", ("@#@##@##@", "#@@###@#@", "@##@#@@##", "##@@#@##@"))),
    # the health number of another country: the same free shape, 9 to 12 characters
    "health_id_other_country": (("digits", ("%########", "%#########", "%##########", "%###########")),
                                ("letters and digits", ("@@########", "@#########", "%########@", "@@%########", "%#####@####", "@@##########"))),
    # numbers of one patient that each pharmacy, hospital, register or office gives in its own way (change S10): invented shapes (decision D43)
    "prescription_number": (("7 to 9 digits", ("%######", "%######", "%#######", "%########")),),
    "patient_billing_account_number": (("digits", ("%#######", "%#########", "%###########")),
                                       ("letter and 9 digits", ("H%########", "V%########", "A%########", "P%########"))),
    # two letters that name no kind of register: the same number stands under the label of a donor register and of a waiting list
    "donor_or_transplant_registry_number": (("digits", ("%#####", "%######", "%#######", "%########")),
                                            ("letters and digits", ("@@-%#####", "@@-%######", "@@%######", "@@%#####"))),
    "disability_card_number": (("digits", ("%#######", "%########", "%#########")), ("letters and digits", ("DC%#######", "@@%#######", "@%########"))),
    "us_state_id_card_number": (("Texas", ("0#######", "1#######", "2#######", "3#######")), ("New York", ("%## ### ###", "%########"))),
    # 14 characters of the driver, then the replacement index and the renewal index (0 on a first card)
    "tachograph_driver_card_number": (("16 letters and digits", ("@#############00", "@#############00", "@@############00", "@#############10",
                                                                   "@@############01", "@#############02")),),
}


def _shape_maker(entity_type_id: str) -> Maker:
    def make_shape(rng: random.Random, context: Context) -> Made:
        patterns = dict(SHAPES[entity_type_id])
        start = rng.choice(_in_domain(context, entity_type_id, patterns))
        return _made(rng, context, entity_type_id, _fill(rng, rng.choice(patterns[start])), start)

    return make_shape


for _entity_type_id in SHAPES:
    _maker(_entity_type_id)(_shape_maker(_entity_type_id))


# ---------- identity cards and population registers ----------

@_maker("ie_ppsn")
def ie_ppsn(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, "#######")
    if rng.random() < 0.3:
        return _made(rng, context, "ie_ppsn", body + ppsn_letter(body), "old form")
    second = rng.choice("AAAABH")
    return _made(rng, context, "ie_ppsn", body + ppsn_letter(body, second) + second, "7 digits")


def _fr_cni(context: Context) -> tuple[str, str]:
    """The French identity card of the person: the start of its taxonomy format and its number. A card issued before
    2 August 2021 has the old number: year and month of issue, office code (département + 1 digit), serial."""
    person, issued = context.person, issue_day(context.person, context.today)
    own = owned(person, "fr_cni_number")
    if issued >= NEW_CARDS:
        return "card since 2021", _mixed(own, 9)
    return "card 1995-2021", f"{issued:%y%m}{own.randint(1, 95):02d}" + _fill(own, "%#####")


@_maker("fr_cni_number")
def fr_cni_number(rng: random.Random, context: Context) -> Made:
    start, number = _fr_cni(context)
    return _made(rng, context, "fr_cni_number", number, start)


@_maker("be_national_register_number")
def be_national_register_number(rng: random.Random, context: Context) -> Made:
    person = context.person
    bis = rng.random() < 0.1
    month = person.birth.month + (rng.choice((20, 40)) if bis else 0)
    serial = rng.randrange(1, 998, 2) + (person.sex == "F")  # odd for men, even for women
    body = f"{person.birth:%y}{month:02d}{person.birth:%d}{serial:03d}"
    number = body + belgian_key(body, person.birth.year >= 2000)
    value = number if rng.random() < 0.25 else f"{number[:2]}.{number[2:4]}.{number[4:6]}-{number[6:9]}.{number[9:]}"
    start = "BIS" if bis else "born 2000" if person.birth.year >= 2000 else "YY.MM.DD"
    return _made(rng, context, "be_national_register_number", value, start)


@_maker("be_eid_card_number")
def be_eid_card_number(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, "59########")
    number = body + belgian_card_key(body)
    return _made(rng, context, "be_eid_card_number", rng.choice((_group(number, (3, 7, 2), "-"), number)))


def _ch_identity_card(person: Person) -> str:
    """The number of the Swiss identity card (since March 2023) of the person: the same in the number and in the card zone."""
    return _fill(owned(person, "ch_identity_card_number"), "!#!##!##")


@_maker("ch_identity_card_number")
def ch_identity_card_number(rng: random.Random, context: Context) -> Made:
    return _made(rng, context, "ch_identity_card_number", _ch_identity_card(context.person))


def _es_nif(person: Person) -> str:
    """The NIF of the person: the DNI (8 digits + letter) or, for 8 persons in 100, a NIF without DNI (K, L or M + 7 digits + letter)."""
    own = owned(person, "es_dni")
    if own.random() < 0.08:
        body = _fill(own, own.choice("KLM") + "#######")
        return body + dni_letter(int(body[1:]))
    number = f"{own.randint(1_000_000, 79_999_999):08d}"  # never the sample numbers 00000000 and 99999999
    return number + dni_letter(int(number))


def _es_support_number(person: Person) -> str:
    """The support number of the DNI card of the person: the same under IDESP on the card and in the card zone."""
    return _fill(owned(person, "es_dni support number"), "@@@######")


@_maker("es_dni")
def es_dni(rng: random.Random, context: Context) -> Made:
    nif = _es_nif(context.person)
    if nif[0] in "KLM":
        return _made(rng, context, "es_dni", nif, "NIF without DNI")
    if rng.random() < 0.12 and _fits_domain("es_dni", "card support number", context.domain):
        return _made(rng, context, "es_dni", _es_support_number(context.person), "card support number")
    number, letter = nif[:8], nif[8]
    if rng.random() < 0.4:
        dotted = f"{number[:2]}.{number[2:5]}.{number[5:]}"
        value = rng.choice((f"{number}-{letter}", f"{dotted}-{letter}", f"{number} {letter}", f"{dotted}{letter}"))
        return _made(rng, context, "es_dni", value, "with separators", kind="DNI")
    return _made(rng, context, "es_dni", nif.lower() if rng.random() < 0.1 else nif, "8 digits + letter", kind="DNI")


@_maker("es_nie")
def es_nie(rng: random.Random, context: Context) -> Made:
    prefix, number = rng.choice("XXXYYZ"), _fill(rng, "#######")
    letter = dni_letter(int(f"{'XYZ'.index(prefix)}{number}"))
    value = rng.choice((f"{prefix}{number}{letter}",) * 3 + (f"{prefix}-{number}-{letter}", f"{prefix}{number}{letter}".lower()))
    return _made(rng, context, "es_nie", value)


# Words that do not count in a Mexican name (CURP rule), and given names that are passed over when another follows.
MX_PARTICLES = frozenset("DA DAS DE DEL DER DI DIE DD EL LA LOS LAS LE LES MAC MC VAN VON Y".split())
MX_COMMON_GIVEN = frozenset({"MARIA", "MA", "JOSE", "J"})
# Four-letter starts that the CURP rule does not allow: the second letter becomes X.
CURP_FORBIDDEN = frozenset(
    "BACA BAKA BUEI BUEY CACA CACO CAGA CAGO CAKA CAKO COGE COGI COJA COJE COJI COJO COLA CULO FALO FETO GETA GUEI GUEY JETA JOTO "
    "KACA KACO KAGA KAGO KAKA KAKO KOGE KOGI KOJA KOJE KOJI KOJO KOLA KULO LILO LOCA LOCO LOKA LOKO MAME MAMO MEAR MEAS MEON MIAR "
    "MION MOCO MOKO MULA MULO NACA NACO PEDA PEDO PENE PIPI PITO POPO PUTA PUTO QULO RATA ROBA ROBE ROBO RUIN SENO TETA VACA VAGA "
    "VAGO VAKA VUEI VUEY WUEI WUEY".split())
# Region of the Mexican place pool -> (state code of the CURP, state number of the clave de elector).
MX_STATES = {
    "Ags.": ("AS", "01"), "B.C.": ("BC", "02"), "B.C.S.": ("BS", "03"), "Camp.": ("CC", "04"), "Coah.": ("CL", "05"), "Col.": ("CM", "06"),
    "Chis.": ("CS", "07"), "Chih.": ("CH", "08"), "CDMX": ("DF", "09"), "Dgo.": ("DG", "10"), "Gto.": ("GT", "11"), "Gro.": ("GR", "12"),
    "Hgo.": ("HG", "13"), "Jal.": ("JC", "14"), "Méx.": ("MC", "15"), "Mich.": ("MN", "16"), "Mor.": ("MS", "17"), "Nay.": ("NT", "18"),
    "N.L.": ("NL", "19"), "Oax.": ("OC", "20"), "Pue.": ("PL", "21"), "Qro.": ("QT", "22"), "Q. Roo": ("QR", "23"), "S.L.P.": ("SP", "24"),
    "Sin.": ("SL", "25"), "Son.": ("SR", "26"), "Tab.": ("TC", "27"), "Tamps.": ("TS", "28"), "Tlax.": ("TL", "29"), "Ver.": ("VZ", "30"),
    "Yuc.": ("YN", "31"), "Zac.": ("ZS", "32"),
}


def _mx_words(name: str) -> list[str]:
    """The words of a Mexican name that count: Ñ becomes X, a particle is left out when another word stays."""
    words = _name_words(name.upper().replace("Ñ", "X"))
    return [word for word in words if word not in MX_PARTICLES] or words


def _mx_names(person: Person) -> tuple[str, str, str]:
    """The paternal surname, the maternal surname ('' when the person has one surname) and the given name that counts."""
    surnames, given = _mx_words(person.family), _mx_words(person.given)
    if len(given) > 1 and given[0] in MX_COMMON_GIVEN:
        given = given[1:]
    return surnames[0], surnames[1] if len(surnames) > 1 else "", given[0]


def _inner(word: str, vowel: bool) -> str:
    """The first vowel (or consonant) after the first letter of a word; X when there is none."""
    return next((char for char in word[1:] if (char in VOWELS) == vowel), "X")


def _mx_state(person: Person) -> tuple[str, str]:
    region = person.birth_place["region"]
    if region not in MX_STATES:
        raise ValueError(f"no Mexican state code for the region {region!r}")
    return MX_STATES[region]


def _curp_start(person: Person) -> str:
    """The first 10 characters of the CURP and of the RFC: four letters of the names and the birth date."""
    paternal, maternal, given = _mx_names(person)
    letters = paternal[0] + _inner(paternal, vowel=True) + (maternal[:1] or "X") + given[0]
    if letters in CURP_FORBIDDEN:
        letters = letters[0] + "X" + letters[2:]
    return f"{letters}{person.birth:%y%m%d}"


def _mx_sex(person: Person) -> str:
    return "H" if person.sex == "M" else "M"


@_maker("mx_curp")
def mx_curp(rng: random.Random, context: Context) -> Made:
    person = context.person
    consonants = "".join(_inner(word, vowel=False) if word else "X" for word in _mx_names(person))
    # The 17th character keeps two people with the same data apart: a digit for births before 2000, then a letter.
    apart = owned(person, "mx_curp").choice("00001234" if person.birth.year < 2000 else "AAAABCDE")
    body = _curp_start(person) + _mx_sex(person) + _mx_state(person)[0] + consonants + apart
    return _made(rng, context, "mx_curp", body + curp_digit(body))


def _mx_cic(person: Person) -> str:
    """The CIC of the voter card of the person: the same in the number and in the card zone."""
    return _fill(owned(person, "mx_cic"), "%########")


@_maker("mx_ine_voter_card")
def mx_ine_voter_card(rng: random.Random, context: Context) -> Made:
    person = context.person
    kind = rng.choice(_in_domain(context, "mx_ine_voter_card", ("clave de elector", "clave de elector", "CIC", "OCR")))
    if kind == "CIC":
        value = _mx_cic(person)
    elif kind == "OCR":
        value = _fill(rng, "#############")
    else:
        letters = "".join(word[0] + _inner(word, vowel=False) if word else "XX" for word in _mx_names(person))
        value = f"{letters}{person.birth:%y%m%d}{_mx_state(person)[1]}{_mx_sex(person)}" + _fill(rng, "###")
    return _made(rng, context, "mx_ine_voter_card", value, kind)


AR_DNI_FORMATS = ("with dots", "plain", "foreign resident")  # the starts of the formats of ar_dni that are the DNI itself


# The DNI is given in the order of the births: (birth year, the number that was reached at its start). From memory, not checked against a
# source: about 14 million for a birth in 1960, 28 million in 1980, 42 to 43 million in 2000, near 58 million in 2020. Sheet reading of
# round 4: a man born in 1985 with the number 43.421.842 (all 5 DNIs of the plan were more than 6 million off).
AR_DNI_BY_BIRTH = ((1920, 1_000_000), (1940, 5_000_000), (1950, 8_000_000), (1960, 14_000_000), (1970, 21_500_000), (1980, 28_000_000), (1990, 35_000_000),
                   (2000, 42_500_000), (2010, 50_000_000), (2020, 58_000_000), (2040, 74_000_000))
AR_DNI_SPREAD = 400_000
AR_DNI_LEAST = 10_000_000  # the formats of the taxonomy have 8 digits: a person born before about 1955 gets the lowest of them


def _ar_dni(person: Person) -> int:
    """The DNI of the person: the same in the DNI, in the CUIL and in the card zone. The number follows the day of birth
    (AR_DNI_BY_BIRTH). From 92 million: a foreign resident."""
    own = owned(person, "ar_dni")
    if own.random() < 0.08:
        return own.randint(92_000_000, 95_999_999)
    return max(AR_DNI_LEAST, _number_by_birth(own, person, AR_DNI_BY_BIRTH, AR_DNI_SPREAD))


@_maker("ar_dni")
def ar_dni(rng: random.Random, context: Context) -> Made:
    number = _ar_dni(context.person)
    dots = rng.random() < 0.6
    start = "foreign resident" if number >= 92_000_000 else "with dots" if dots else "plain"
    return _made(rng, context, "ar_dni", _dotted(number) if dots else str(number), start)


def _co_cedula(person: Person) -> int:
    """The identity number of the person: the same in the cédula and in the NIT. A 10-digit NUIP for people who
    came of age after 2003, an 8-digit cédula before."""
    own = owned(person, "co_cedula")
    return own.randint(1_000_000_000, 1_199_999_999) if person.birth.year >= 1986 else own.randint(10_000_000, 99_999_999)


@_maker("co_cedula")
def co_cedula(rng: random.Random, context: Context) -> Made:
    number, age = _co_cedula(context.person), age_in_years(context)
    dots = rng.random() < 0.6
    if number < 1_000_000_000:
        return _made(rng, context, "co_cedula", _dotted(number) if dots else str(number), "older cédula", kind="cédula")
    if 7 <= age < ADULT:
        return _made(rng, context, "co_cedula", _dotted(number) if dots else str(number), "tarjeta de identidad")
    return _made(rng, context, "co_cedula", _dotted(number), "NUIP", kind="cédula" if age >= ADULT else "tarjeta de identidad")


def _de_personalausweis(person: Person) -> str:
    """The serial number of the Personalausweis of the person: the same in the number and in the card zone."""
    own = owned(person, "de_personalausweis_number")
    return _fill(own, own.choice("LMNPRTVWXY") + "????????")


@_maker("de_personalausweis_number")
def de_personalausweis_number(rng: random.Random, context: Context) -> Made:
    serial = _de_personalausweis(context.person)
    if rng.random() < 0.3:
        return _made(rng, context, "de_personalausweis_number", serial + mrz_digit(serial), "with printed check digit")
    return _made(rng, context, "de_personalausweis_number", serial, "9 characters")


def _at_card(context: Context) -> tuple[str, str]:
    """The Austrian identity card of the person: the start of its taxonomy format and its number."""
    own = owned(context.person, "at_personalausweis")
    if issue_day(context.person, context.today) >= NEW_CARDS:
        return "Personalausweis, card since", _fill(own, "@@#######")
    return "Personalausweis, older card", _fill(own, "%#######")


@_maker("at_personalausweis_zmr")
def at_personalausweis_zmr(rng: random.Random, context: Context) -> Made:
    if rng.random() < 0.35:
        own = owned(context.person, "at_zmr")
        return _made(rng, context, "at_personalausweis_zmr", _fill(own, own.choice(("000#########", "000#########", "00%#########"))), "ZMR-Zahl")
    start, number = _at_card(context)
    return _made(rng, context, "at_personalausweis_zmr", number, start, kind="Personalausweis")


def _it_card(context: Context) -> tuple[str, str]:
    """The Italian identity card of the person: the start of its taxonomy format and its number. A card issued from
    2018 is the electronic card; an older one is the paper card."""
    own = owned(context.person, "it_carta_identita_number")
    if issue_day(context.person, context.today).year >= 2018:
        return "electronic card", _fill(own, "C@#####@@")
    return "paper card", _fill(own, "@@#######")


@_maker("it_carta_identita_number")
def it_carta_identita_number(rng: random.Random, context: Context) -> Made:
    start, number = _it_card(context)
    if start == "paper card" and rng.random() < 0.5:
        number = f"{number[:2]} {number[2:]}"
    return _made(rng, context, "it_carta_identita_number", number, start)


@_maker("pt_cartao_cidadao_number")
def pt_cartao_cidadao_number(rng: random.Random, context: Context) -> Made:
    civil = _fill(rng, "########")
    civil_digit = _mod11_low(weighted(civil, range(9, 1, -1)))  # the check digit of the civil number, as in the taxonomy example
    version = "Z" + rng.choice("ZZZYYXWV")
    last = cartao_cidadao_digit(civil + civil_digit + version)
    value = rng.choice((f"{civil} {civil_digit} {version}{last}", f"{civil}{civil_digit}{version}{last}"))
    return _made(rng, context, "pt_cartao_cidadao_number", value)


def _not_one_digit(rng: random.Random, pattern: str) -> str:
    """Digits from the pattern that are not all the same digit."""
    while True:
        body = _fill(rng, pattern)
        if len(set(body)) > 1:
            return body


@_maker("br_cpf")
def br_cpf(rng: random.Random, context: Context) -> Made:
    body = _not_one_digit(rng, "#########")
    number = body + cpf_digits(body)
    if rng.random() < 0.6:
        return _made(rng, context, "br_cpf", f"{number[:3]}.{number[3:6]}.{number[6:9]}-{number[9:]}", "with separators")
    return _made(rng, context, "br_cpf", number, "plain")


@_maker("br_titulo_eleitor")
def br_titulo_eleitor(rng: random.Random, context: Context) -> Made:
    serial, state = _fill(rng, "########"), f"{rng.randint(1, 27):02d}"
    number = serial + state + titulo_digits(serial, state)
    return _made(rng, context, "br_titulo_eleitor", rng.choice((_group(number, (4, 4, 4)), number)))


# State of origin -> the format of its passport. A foreigner of another state holds a passport without a known shape (GENERIC_PASSPORT).
FOREIGN_PASSPORTS = {"NLD": "NL"}
GENERIC_PASSPORT = "generic"
# start of the description of a format of passport_other_country -> the patterns of its numbers
FOREIGN_PASSPORT_PATTERNS = {"NL": ("^^$$$$$$#",), GENERIC_PASSPORT: ("@########", "@#######", "@@#######", "@@######", "%@#######")}


@_maker("identity_document_number_foreign")
def identity_document_number_foreign(rng: random.Random, context: Context) -> Made:
    """An identity number of another country without a known shape. The number of a state with a format of its own is a type of
    ORIGIN_TYPES (a Dutch BSN stood beside "Czech citizen" in the reading of round 3: such a number follows the origin of the person)."""
    return _made(rng, context, "identity_document_number_foreign", _fill(rng, rng.choice(("%#######", "%########", "%#########"))))


# ---------- identity numbers of a country of origin (label space v2, change S12) ----------

def rut_digit(number: str) -> str:
    """The check character of a Chilean RUN: weights 2 to 7 from the right, modulus 11; 10 is written K."""
    return "0123456789K"[-weighted(number[::-1], itertools.islice(itertools.cycle(range(2, 8)), len(number))) % 11]


def ecuadorian_digit(body: str) -> str:
    return str(-_digit_sums(body, (2, 1, 2, 1, 2, 1, 2, 1, 2)) % 10)


def uruguayan_digit(body: str) -> str:
    return str(-weighted(body, (2, 9, 8, 7, 6, 3, 4)) % 10)


def bsn_digit(body: str) -> str | None:
    """The ninth digit of a Dutch BSN (the "11-proef": the ninth digit has the weight -1); None when it would be 10."""
    digit = weighted(body, range(9, 1, -1)) % 11
    return None if digit == 10 else str(digit)


def pesel_digit(body: str) -> str:
    return str(-weighted(body, (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)) % 10)


# The tables of the Verhoeff algorithm: the multiplication of the dihedral group D5, the permutation of the digits by their position, and
# the inverse of each digit.
VERHOEFF_MULTIPLY = ("0123456789", "1234067895", "2340178956", "3401289567", "4012395678", "5987604321", "6598710432", "7659821043", "8765932104", "9876543210")
VERHOEFF_PERMUTE = ("0123456789", "1576283094", "5803796142", "8916043527", "9453126870", "4286573901", "2793806415", "7046913258")
VERHOEFF_INVERSE = "0432156789"


def verhoeff_digit(body: str) -> str:
    """The Verhoeff check digit that follows the digits of `body` (the check digit of an Aadhaar number)."""
    check = 0
    for index, char in enumerate(reversed(body), start=1):
        check = int(VERHOEFF_MULTIPLY[check][int(VERHOEFF_PERMUTE[index % 8][int(char)])])
    return VERHOEFF_INVERSE[check]


def _of_this_origin(entity_type_id: str, context: Context) -> None:
    """Unfit when the sheet shows another state of origin of the person than the state of this identity number (origin_shown): another
    nationality, a nationality that NATIONALITY_WORDS does not know, or the identity number of another state."""
    shown = origin_shown(context)
    if shown is not None and shown != ORIGIN_TYPES[entity_type_id]:
        raise Unfit(f"{entity_type_id}: the sheet shows {shown or 'a nationality without a known state'} as the state of origin of the person, not {ORIGIN_TYPES[entity_type_id]}")
    if needs_no_visa(context, ORIGIN_TYPES[entity_type_id]):
        raise Unfit(f"{entity_type_id}: a national of {ORIGIN_TYPES[entity_type_id]} holds no visa of {HOME_STATES[context.country]}")


# The Chilean RUN is given in the order of the births: (birth year, the number that was reached at its start). From memory, not checked
# against a source: about 5 to 6 million for a birth in 1950, 10 to 11 million in 1970, near 20 million in 2000, near 27 million in 2020.
CL_RUN_BY_BIRTH = ((1920, 1_500_000), (1950, 5_500_000), (1970, 10_500_000), (1980, 13_800_000), (1990, 17_200_000), (2000, 20_200_000), (2010, 23_500_000),
                   (2020, 27_000_000), (2040, 33_500_000))
CL_RUN_SPREAD = 300_000


@_maker("cl_rut")
def cl_rut(rng: random.Random, context: Context) -> Made:
    _of_this_origin("cl_rut", context)
    number = _number_by_birth(owned(context.person, "cl_rut"), context.person, CL_RUN_BY_BIRTH, CL_RUN_SPREAD)
    dots = rng.random() < 0.6
    value = f"{_dotted(number) if dots else number}-{rut_digit(str(number))}"
    return _separated(_made(rng, context, "cl_rut", value, "with dots" if dots else "plain"), dots)


@_maker("ec_cedula")
def ec_cedula(rng: random.Random, context: Context) -> Made:
    """Province (01 to 24), a third digit below 6, six digits and the check digit."""
    _of_this_origin("ec_cedula", context)
    body = f"{rng.randint(1, 24):02d}{rng.randint(0, 5)}" + _fill(rng, "######")
    digit = ecuadorian_digit(body)
    if rng.random() < 0.3:
        return _made(rng, context, "ec_cedula", f"{body}-{digit}", "with a hyphen")
    return _made(rng, context, "ec_cedula", body + digit, "10 digits")


# The Uruguayan and the Venezuelan cédula are given in the order of the registrations, which follows the births: (birth year, the number
# that was reached at its start). From memory, not checked against a source (the search of the fix round found none): in Uruguay about 2
# million for a birth in 1970, above 4 million in 1990, near 6.5 million in 2023; in Venezuela 4 to 6 million for a birth of 1954 to 1962,
# 10 to 11 million in 1971, near 17 million in 1983, 22 to 34 million for the young (a notice of the identity office names that range).
# Wave 2 review: "V-23.683.729" for a birth in 1946 and "6.945.673-1" for a birth in 1971. The formats of the taxonomy have 7 digits
# (Uruguay) and 7 or 8 digits (Venezuela): the tables start above 1 million, so the oldest persons get the lowest numbers of 7 digits.
UY_CI_BY_BIRTH = ((1920, 1_150_000), (1945, 1_250_000), (1960, 1_450_000), (1975, 2_300_000), (1985, 3_600_000), (1995, 4_600_000), (2005, 5_200_000),
                  (2015, 5_900_000), (2025, 6_600_000), (2040, 7_600_000))
UY_CI_SPREAD = 150_000
VE_CI_BY_BIRTH = ((1920, 1_400_000), (1940, 2_200_000), (1950, 3_500_000), (1960, 5_500_000), (1970, 10_000_000), (1980, 14_800_000), (1990, 19_800_000),
                  (2000, 27_500_000), (2010, 33_000_000), (2020, 36_500_000), (2040, 43_000_000))
VE_CI_SPREAD = 400_000


@_maker("uy_ci")
def uy_ci(rng: random.Random, context: Context) -> Made:
    _of_this_origin("uy_ci", context)
    body = str(_number_by_birth(owned(context.person, "uy_ci"), context.person, UY_CI_BY_BIRTH, UY_CI_SPREAD))
    if rng.random() < 0.6:
        return _made(rng, context, "uy_ci", f"{_dotted(int(body))}-{uruguayan_digit(body)}", "with dots")
    return _made(rng, context, "uy_ci", body + uruguayan_digit(body), "plain")


@_maker("ve_ci")
def ve_ci(rng: random.Random, context: Context) -> Made:
    """The letter V of a Venezuelan and a number of 7 or 8 digits."""
    _of_this_origin("ve_ci", context)
    number = _number_by_birth(owned(context.person, "ve_ci"), context.person, VE_CI_BY_BIRTH, VE_CI_SPREAD)
    dots = rng.random() < 0.6
    return _separated(_made(rng, context, "ve_ci", f"V-{_dotted(number)}" if dots else f"V{number}", "V and the number" if dots else "V and the plain"), dots)


@_maker("nl_bsn")
def nl_bsn(rng: random.Random, context: Context) -> Made:
    _of_this_origin("nl_bsn", context)
    return _made(rng, context, "nl_bsn", _checked(lambda: _fill(rng, "%#######"), bsn_digit))


@_maker("pl_pesel")
def pl_pesel(rng: random.Random, context: Context) -> Made:
    """The birth date (month + 20 for a birth from 2000), three serial digits, a digit that is odd for a man, and the check digit."""
    _of_this_origin("pl_pesel", context)
    person = context.person
    month = person.birth.month + (20 if person.birth.year >= 2000 else 0)
    body = f"{person.birth:%y}{month:02d}{person.birth:%d}" + _fill(rng, "###") + rng.choice("13579" if person.sex == "M" else "02468")
    return _made(rng, context, "pl_pesel", body + pesel_digit(body))


@_maker("in_aadhaar")
def in_aadhaar(rng: random.Random, context: Context) -> Made:
    _of_this_origin("in_aadhaar", context)
    body = _fill(rng, rng.choice("23456789") + "##########")
    number = body + verhoeff_digit(body)
    if rng.random() < 0.7:
        return _made(rng, context, "in_aadhaar", _group(number, (4, 4, 4)), "12 digits")
    return _made(rng, context, "in_aadhaar", number, "plain")


# The Paraguayan cédula is given in the order of the registrations, which follows the births: (birth year, the number that was reached at
# its start). From memory, not checked against a source: below 1 million for a birth before about 1965, 3 to 4 million for a birth in the
# 1980s, above 6 million for a birth after 2005. The formats of the taxonomy have 6 or 7 digits.
PY_CI_BY_BIRTH = ((1920, 150_000), (1950, 420_000), (1965, 900_000), (1975, 1_700_000), (1985, 3_200_000), (1995, 4_700_000), (2005, 6_000_000),
                  (2015, 7_300_000), (2025, 8_600_000), (2040, 9_900_000))
PY_CI_SPREAD = 40_000


@_maker("py_ci")
def py_ci(rng: random.Random, context: Context) -> Made:
    _of_this_origin("py_ci", context)
    number = _number_by_birth(owned(context.person, "py_ci"), context.person, PY_CI_BY_BIRTH, PY_CI_SPREAD)
    dots = rng.random() < 0.6
    return _separated(_made(rng, context, "py_ci", _dotted(number) if dots else str(number), "with dots" if dots else "plain"), dots)


# The Peruvian DNI has 8 digits. From memory, not checked against a source: an adult of the first register (a birth before about 1978) kept
# the number of the electoral booklet, which follows the place of the register and not the age, with a first digit 0, 1 or 2; the numbers of
# the persons who came of age later start with 4 and rise with the year of birth; a person who got the DNI as a child (a birth from about
# PE_DNI_AS_A_CHILD) has a number that starts with 7. PE_DNI_BY_BIRTH holds the table of the births before that year and the table of the
# births from it on: ((the first birth year, the number that was reached at its start), (the birth year after the last one, the number
# that was reached then)).
PE_DNI_FIRST_REGISTER = 1978
PE_DNI_AS_A_CHILD = 1996
PE_DNI_OLD_STARTS = "012"
PE_DNI_BY_BIRTH = (((PE_DNI_FIRST_REGISTER, 40_200_000), (PE_DNI_AS_A_CHILD, 48_300_000)), ((PE_DNI_AS_A_CHILD, 70_200_000), (2040, 79_700_000)))
PE_DNI_SPREAD = 150_000


@_maker("pe_dni")
def pe_dni(rng: random.Random, context: Context) -> Made:
    """One number per person: by the year of birth from PE_DNI_FIRST_REGISTER on, a number of the electoral booklet before."""
    _of_this_origin("pe_dni", context)
    person, own = context.person, owned(context.person, "pe_dni")
    if person.birth.year < PE_DNI_FIRST_REGISTER:
        return _made(rng, context, "pe_dni", _fill(own, own.choice(PE_DNI_OLD_STARTS) + "#######"))
    by_birth = PE_DNI_BY_BIRTH[person.birth.year >= PE_DNI_AS_A_CHILD]
    return _made(rng, context, "pe_dni", str(_number_by_birth(own, person, by_birth, PE_DNI_SPREAD)))


# ---------- tax numbers ----------

ITIN_GROUPS = (*range(50, 66), *range(70, 89), *range(90, 93), *range(94, 100))


@_maker("us_itin")
def us_itin(rng: random.Random, context: Context) -> Made:
    # a PTIN is the number of a paid tax preparer; an ATIN is the number of a child in an adoption that is not final
    kind = rng.choice(_in_domain(context, "us_itin", ("ITIN", "ITIN", "PTIN" if age_in_years(context) >= ADULT else "ATIN")))
    if kind == "PTIN":
        return _made(rng, context, "us_itin", _fill(rng, "P0#######"), kind)
    group = 93 if kind == "ATIN" else rng.choice(ITIN_GROUPS)
    return _made(rng, context, "us_itin", _fill(rng, f"9##-{group}-####"), kind)


@_maker("gb_utr")
def gb_utr(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, "#########")
    number = utr_digit(body) + body
    if rng.random() < 0.15:
        return _made(rng, context, "gb_utr", number + "K", "with K suffix")
    return _made(rng, context, "gb_utr", rng.choice((number, number, _group(number, (5, 5)))), "10 digits")


@_maker("au_tfn")
def au_tfn(rng: random.Random, context: Context) -> Made:
    number = _checked(lambda: _fill(rng, "%#######"), tfn_digit)
    value = rng.choice((_group(number, (3, 3, 3)), _group(number, (3, 3, 3)), number, _group(number, (3, 3, 3), "-")))
    return _made(rng, context, "au_tfn", value)


@_maker("fr_numero_fiscal")
def fr_numero_fiscal(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, rng.choice("0123") + "#########")
    number = body + numero_fiscal_key(body)
    return _made(rng, context, "fr_numero_fiscal", rng.choice((_group(number, (2, 2, 3, 3, 3)), number)))


def _steuer_id_body(rng: random.Random) -> str:
    """Ten digits, the first not 0: one digit two or three times (never three in a row), every other digit at most once."""
    while True:
        times = rng.choice((2, 2, 2, 2, 3))
        distinct = rng.sample(DIGITS, 11 - times)
        digits = distinct + [distinct[0]] * (times - 1)
        rng.shuffle(digits)
        body = "".join(digits)
        if body[0] != "0" and distinct[0] * 3 not in body:
            return body


@_maker("de_steuer_id")
def de_steuer_id(rng: random.Random, context: Context) -> Made:
    body = _steuer_id_body(rng)
    number = body + iso7064_mod11_10_digit(body)
    return _made(rng, context, "de_steuer_id", rng.choice((_group(number, (2, 3, 3, 3)), number)))


# The three states whose check procedure the taxonomy gives. Start of the format -> (tax offices, pattern of the district,
# pattern of the number without its check digit, prefix of the federal form, factors of its first 12 digits, the check
# digit is the rest itself). Berlin: office 13 with a district from 201 to 693 (procedure B). The office numbers of
# Bavaria and North Rhine-Westphalia are a range around the public samples, not a list of real offices.
STEUERNUMMER_STATES: dict[str, tuple[range, str, str, str, tuple[int, ...], bool]] = {
    "Berlin": (range(13, 14), "", "####", "11", (0, 0, 2, 9, 0, 8, 7, 6, 5, 4, 3, 2), False),
    "Bavaria": (range(101, 200), "###", "####", "9", (0, 5, 4, 3, 0, 2, 7, 6, 5, 4, 3, 2), False),
    "NRW": (range(101, 401), "%###", "###", "5", (0, 3, 2, 1, 0, 7, 6, 5, 4, 3, 2, 1), True),
}


@_maker("de_steuernummer")
def de_steuernummer(rng: random.Random, context: Context) -> Made:
    state = rng.choice(tuple(STEUERNUMMER_STATES))
    offices, district_pattern, number_pattern, prefix, factors, rest_is_digit = STEUERNUMMER_STATES[state]
    while True:
        office = str(rng.choice(offices))
        district = _fill(rng, district_pattern) or str(rng.randint(201, 693))
        number = _fill(rng, number_pattern)
        digit = steuernummer_digit(f"{prefix}{office}0{district}{number}", factors, rest_is_digit)
        if digit is not None and (state != "NRW" or int(number + digit) > 9):  # in NRW the last four digits are above 0009
            return _made(rng, context, "de_steuernummer", f"{office}/{district}/{number}{digit}", state)


@_maker("at_steuernummer")
def at_steuernummer(rng: random.Random, context: Context) -> Made:
    body = f"{rng.randint(3, 98):02d}" + _fill(rng, "######")
    number = body + luhn_digit(body)  # doubling the digits in positions 2, 4, 6 and 8 is the Luhn rule on 8 digits
    value = rng.choice((f"{number[:2]}-{number[2:5]}/{number[5:]}", f"{number[:2]} {number[2:5]}/{number[5:]}", number))
    return _made(rng, context, "at_steuernummer", value)


CF_MONTHS = "ABCDEHLMPRST"
CF_OMOCODIA = "LMNPQRSTUV"
# The cadastral code of the largest towns. Another town gets a code of the same shape that is always the same for that town.
CF_PLACES = {
    "Roma": "H501", "Milano": "F205", "Napoli": "F839", "Torino": "L219", "Palermo": "G273", "Genova": "D969", "Bologna": "A944",
    "Firenze": "D612", "Bari": "A662", "Catania": "C351", "Venezia": "L736", "Verona": "L781",
}


def _cf_letters(name: str, given: bool) -> str:
    """The three letters of a surname or of a given name: consonants, then vowels, then X."""
    letters = _name_letters(name)
    consonants = [char for char in letters if char not in VOWELS]
    if given and len(consonants) > 3:
        del consonants[1]
    return ("".join(consonants + [char for char in letters if char in VOWELS]) + "XXX")[:3]


def _cf_place(city: str) -> str:
    return CF_PLACES.get(city) or f"{'ABCDEFGHILM'[_stable(city, 11)]}{_stable('code ' + city, 999) + 1:03d}"


def _omocodia(rng: random.Random, body: str) -> str:
    """The body with one to three digits, from the right, replaced by their letters."""
    chars = list(body)
    for index in (14, 13, 12, 10, 9, 7, 6)[:rng.choice((1, 1, 1, 2, 3))]:
        chars[index] = CF_OMOCODIA[int(chars[index])]
    return "".join(chars)


@_maker("it_codice_fiscale")
def it_codice_fiscale(rng: random.Random, context: Context) -> Made:
    person = context.person
    day = person.birth.day + (40 if person.sex == "F" else 0)
    body = (_cf_letters(person.family, given=False) + _cf_letters(person.given, given=True)
            + f"{person.birth:%y}{CF_MONTHS[person.birth.month - 1]}{day:02d}" + _cf_place(person.birth_place["city"]))
    if rng.random() < 0.06:
        body = _omocodia(rng, body)
        return _made(rng, context, "it_codice_fiscale", body + codice_fiscale_letter(body), "omocodia")
    value = body + codice_fiscale_letter(body)
    return _made(rng, context, "it_codice_fiscale", value.lower() if rng.random() < 0.05 else value, "16 characters")


@_maker("pt_nif")
def pt_nif(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, rng.choice("1223") + "#######")
    number = body + nif_digit(body)
    if rng.random() < 0.15:
        return _made(rng, context, "pt_nif", "PT" + number, "with country prefix")
    return _made(rng, context, "pt_nif", rng.choice((number, number, _group(number, (3, 3, 3)))), "9 digits")


@_maker("mx_rfc_person")
def mx_rfc_person(rng: random.Random, context: Context) -> Made:
    body = _curp_start(context.person) + "".join(rng.choice("123456789ABCDEFGHIJKLMNPQRSTUVWXYZ") for _ in range(2))
    number = body + rfc_digit(body)
    return _made(rng, context, "mx_rfc_person", rng.choice((number, number, number, _group(number, (4, 6, 3), "-"))))


def _cuil(context: Context) -> str:
    """Prefix 20 (men) or 27 (women), the DNI of the sheet or of the person, and the check digit. The prefix is 23 when
    the check digit would be 10."""
    dni = (_shown(context, "ar_dni", AR_DNI_FORMATS) or str(_ar_dni(context.person))).zfill(8)
    for prefix in ("20" if context.person.sex == "M" else "27", "23"):
        digit = cuil_digit(prefix + dni)
        if digit is not None:
            return prefix + dni + digit
    raise ValueError(f"no CUIL check digit for the DNI {dni}")


@_maker("ar_cuil_cuit", after=("ar_dni",))
def ar_cuil_cuit(rng: random.Random, context: Context) -> Made:
    number = _cuil(context)
    if rng.random() < 0.65:
        return _made(rng, context, "ar_cuil_cuit", _group(number, (2, 8, 1), "-"), "XX-NNNNNNNN-C")
    return _made(rng, context, "ar_cuil_cuit", number, "plain")


@_maker("co_nit_person", after=("co_cedula",))
def co_nit_person(rng: random.Random, context: Context) -> Made:
    """The cédula of the sheet or of the person, and the check digit."""
    number = int(_shown(context, "co_cedula", ("",)) or _co_cedula(context.person))
    dots = rng.random() < 0.6
    return _separated(_made(rng, context, "co_nit_person", f"{_dotted(number) if dots else number}-{nit_digit(str(number))}"), dots)  # 8 or 10 digits by the age


# ---------- social-security numbers ----------

def _ssn(rng: random.Random) -> str:
    """Nine digits: area not 000, 666 or 900-999, group not 00, serial not 0000, and not a sample number."""
    while True:
        area = rng.randint(1, 898)
        number = f"{area + (area >= 666):03d}{rng.randint(1, 99):02d}{rng.randint(1, 9999):04d}"
        if number not in SAMPLE_NUMBERS:
            return number


def _us_ssn(person: Person) -> str:
    """The SSN of the person: the same in the SSN and in the Medicare claim number on the own account."""
    return _ssn(owned(person, "us_ssn"))


@_maker("us_ssn")
def us_ssn(rng: random.Random, context: Context) -> Made:
    number = _us_ssn(context.person)
    kind = rng.choice(("AAA-GG-SSSS", "AAA-GG-SSSS", "AAA-GG-SSSS", "plain", "with spaces"))
    value = number if kind == "plain" else _group(number, (3, 2, 4), "-" if kind == "AAA-GG-SSSS" else " ")
    return _made(rng, context, "us_ssn", value, kind)


NINO_FIRST, NINO_SECOND = "ABCEGHJKLMNOPRSTWXYZ", "ABCEGHJKLMNPRSTWXYZ"
NINO_UNUSED = frozenset({"BG", "GB", "KN", "NK", "NT", "TN", "ZZ"})


def _nino(rng: random.Random) -> str:
    while True:
        prefix = rng.choice(NINO_FIRST) + rng.choice(NINO_SECOND)
        if prefix not in NINO_UNUSED:
            return prefix + _fill(rng, "######") + rng.choice("ABCD")


@_maker("gb_nino")
def gb_nino(rng: random.Random, context: Context) -> Made:
    number = _nino(rng)
    if rng.random() < 0.5:
        return _made(rng, context, "gb_nino", _group(number, (2, 2, 2, 2, 1)), "2 letters")
    return _made(rng, context, "gb_nino", number.lower() if rng.random() < 0.1 else number, "plain")


# The first digit of a SIN is the region of issue: 2 and 3 are Quebec, 9 is a temporary resident.
SIN_FIRST_DIGITS = {"CA": "144556677" "23" "9", "QC": "2233" * 3 + "1457"}


@_maker("ca_sin")
def ca_sin(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, rng.choice(SIN_FIRST_DIGITS[context.country]) + "#######")
    number = body + luhn_digit(body)
    value = rng.choice((_group(number, (3, 3, 3)), _group(number, (3, 3, 3)), _group(number, (3, 3, 3), "-"), number))
    return _made(rng, context, "ca_sin", value, "issued in Quebec" if number[0] in "23" else "9 digits")


def _nir_place(person: Person) -> str:
    """Département and commune of a NIR (5 characters) from the postal code and the town of the birth place.
    The commune number is always the same for the same town. Corsica is 20 before 1976, then 2A or 2B."""
    postcode, city = person.birth_place["postcode"], person.birth_place["city"]
    if len(postcode) != 5 or not postcode.isdigit():
        raise ValueError(f"no département for the postal code {postcode!r}")
    if postcode.startswith("97"):  # overseas: a département of 3 digits and a commune of 2
        return f"{postcode[:3]}{_stable(city, 30) + 1:02d}"
    department = postcode[:2]
    if department == "20" and person.birth.year >= 1976:
        department = "2A" if postcode[2] in "01" else "2B"
    return f"{department}{_stable(city, 690) + 1:03d}"


@_maker("fr_nir")
def fr_nir(rng: random.Random, context: Context) -> Made:
    person = context.person
    body = f"{1 if person.sex == 'M' else 2}{person.birth:%y%m}{_nir_place(person)}{rng.randint(1, 999):03d}"
    number = body + nir_key(body)
    if rng.random() < 0.6:
        return _made(rng, context, "fr_nir", _group(number, (1, 2, 2, 2, 3, 3, 2)), "15 characters")
    return _made(rng, context, "fr_nir", number, "plain")


@_maker("ch_ahv")
def ch_ahv(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, "756#########")
    number = body + ean13_digit(body)
    return _made(rng, context, "ch_ahv", rng.choice((_group(number, (3, 4, 4, 2), "."),) * 3 + (number,)))


RVNR_AREAS = (
    "02", "03", "04", "08", "09", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21", "23", "24", "25", "26", "28", "29",
    "38", "39", "40", "42", "43", "44", "45", "46", "47", "48", "49", "50", "51", "52", "53", "54", "55", "56", "57", "58", "59", "60", "61",
    "62", "63", "64", "65", "66", "67", "68", "69", "70", "71", "72", "73", "74", "75", "76", "77", "78", "79", "80", "81", "82", "89",
)


@_maker("de_rvnr")
def de_rvnr(rng: random.Random, context: Context) -> Made:
    person = context.person
    serial = rng.randrange(50) + (50 if person.sex == "F" else 0)  # 00-49 for men, 50-99 for women
    body = f"{rng.choice(RVNR_AREAS)}{person.birth:%d%m%y}{_name_letters(person.family)[0]}{serial:02d}"
    number = body + rvnr_digit(body)
    if rng.random() < 0.3:
        return _made(rng, context, "de_rvnr", _group(number, (2, 6, 1, 3)), "with spaces")
    return _made(rng, context, "de_rvnr", number, "12 characters")


@_maker("at_svnr")
def at_svnr(rng: random.Random, context: Context) -> Made:
    born = f"{context.person.birth:%d%m%y}"
    serial = _checked(lambda: _fill(rng, "%##"), lambda body: svnr_digit(body + born))
    return _made(rng, context, "at_svnr", rng.choice((f"{serial} {born}", f"{serial} {born}", serial + born)))


@_maker("at_bpk")
def at_bpk(rng: random.Random, context: Context) -> Made:
    return _made(rng, context, "at_bpk", base64.b64encode(rng.randbytes(20)).decode())


def _br_pis(person: Person) -> str:
    """The PIS of the person: the same in the PIS and in a definitive CNS."""
    own = owned(person, "br_pis_nis")
    body = _fill(own, own.choice("1112") + "#########")  # a PIS starts with 1 or 2, as the first digit of a definitive CNS shows
    return body + pis_digit(body)


@_maker("br_pis_nis")
def br_pis_nis(rng: random.Random, context: Context) -> Made:
    number = _br_pis(context.person)
    return _made(rng, context, "br_pis_nis", rng.choice((f"{number[:3]}.{number[3:8]}.{number[8:10]}-{number[10]}", number)))


@_maker("mx_nss")
def mx_nss(rng: random.Random, context: Context) -> Made:
    """Subdelegation, year of registration (from the 16th birthday of the person), year of birth, serial, Luhn digit."""
    person, today = context.person, context.today
    registered = rng.randint(min(person.birth.year + 16, today.year), today.year)
    body = f"{rng.randint(1, 97):02d}{registered % 100:02d}{person.birth:%y}" + _fill(rng, "####")
    return _made(rng, context, "mx_nss", body + luhn_digit(body))


@_maker("pt_niss")
def pt_niss(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, rng.choice("112") + "#########")
    return _made(rng, context, "pt_niss", body + niss_digit(body))


# ---------- health numbers ----------

# Description of the format (a language or BR) -> patterns. YYYY is a year near the document date.
MEDICAL_RECORD_PATTERNS = {
    "en": ("00######", "%#######", "%#####", "0######", "%#########"), "fr": ("%#########", "%#######"),
    "de": ("YYYY######", "YYYY0#####", "%#######", "%########", "00%#####"), "es": ("%#####", "%######"),
    "it": ("YYYY/%####", "YYYY/%###", "%######", "%#####", "%#######"),
    "pt": ("%#####", "%######"), "BR": ("00#####", "0######"),
}


@_maker("ar_obra_social_affiliate_number")
def ar_obra_social_affiliate_number(rng: random.Random, context: Context) -> Made:
    """The 14 digits of a PAMI number. The last two say holder or relative, and their codes are not sourced: a digit pair that starts
    with 0. A number that passes the check of a card number (the Luhn digit) is drawn again, as an e-ticket number is
    (registry_finance._eticket): a detector of card numbers takes such a string under every name, and 1 of 10 random numbers passed."""
    number = _fill(rng, "%###########0#")
    while luhn_digit(number[:-1]) == number[-1]:
        number = _fill(rng, "%###########0#")
    return _made(rng, context, "ar_obra_social_affiliate_number", number, "PAMI")


@_maker("medical_record_number")
def medical_record_number(rng: random.Random, context: Context) -> Made:
    start = rng.choice(_descriptions("medical_record_number", context.country, context.lang))
    pattern = _dated(rng, rng.choice(MEDICAL_RECORD_PATTERNS[start]), context.today)
    return _made(rng, context, "medical_record_number", _fill(rng, pattern), start)


# Description of the format -> patterns of the member number. The shapes of the formats that name a language are invented,
# as the taxonomy says: no common format exists.
MEMBER_PATTERNS = {
    "US member id": ("@@@#########",), "US group + member": ("00######", "%#######", "%#########"), "fr mutuelle": ("0#######", "%#######"),
    "en": ("%#######", "%########", "0#######"), "de": ("%########", "%#########"), "es": ("%#######", "%########"), "it": ("%########", "%#######"),
    "pt": ("%########", "%#######"), "BR": ("00%#########", "0%##########", "%###########"),
}


@_maker("health_insurance_member_number")
def health_insurance_member_number(rng: random.Random, context: Context) -> Made:
    start = rng.choice(_descriptions("health_insurance_member_number", context.country, context.lang))
    value = _fill(rng, rng.choice(MEMBER_PATTERNS[start]))
    if start == "US group + member" and not (context.field or context.cell):  # the group number names a plan: it stands in the text without a label
        return inside(f"GRP {_fill(rng, '%####')} / MBR {value}", value, start, "MBR")
    return _made(rng, context, "health_insurance_member_number", value, start)


# Entity type of a number of one patient -> kind of number (the start of the description of its taxonomy format) -> patterns. YY and YYYY
# are a year near the document date. Each site numbers its records itself: the shapes are invented, as the taxonomy says (decision D43). The
# two letters in the accession number of an imaging study name the kind of study.
PATIENT_NUMBER_PATTERNS: dict[str, dict[str, tuple[str, ...]]] = {
    "healthcare_visit_number": {"digits": ("%#######", "%########", "%#########"), "year and serial": ("YYYY-0######", "YYYY-%######", "YY-%######")},
    "order_accession_specimen_or_report_number": {
        "accession": ("LYY-00#####", "LYY-0######", "HYY-00#####", "YY-LAB-00#####"), "specimen": ("SYY-%####", "SYY-%###"),
        "order": ("%#######", "%########"), "report": ("R-YYYY-0#####", "R-YYYY-%#####"),
    },
    "imaging_study_identifier": {"accession": ("YY-CT-00#####", "YY-MR-00#####", "YY-US-00#####", "YY-XR-0######", "YY-NM-00#####")},
    "health_authorisation_or_referral_number": {"prior authorisation": ("PA-00######", "PA-0#######", "AUTH%#######", "%########"),
                                                "referral": ("RFL-%#####", "REF%######", "%#######")},
}
IMAGING_KINDS = (*PATIENT_NUMBER_PATTERNS["imaging_study_identifier"], STUDY_UID)


def _has_a_kind(entity_type_id: str, kinds: Iterable[str]) -> Serves:
    """Where a type with several kinds of number is served: where a written field label of the country fits one kind at least."""
    kinds = tuple(kinds)
    return lambda country, lang: any(_labels(entity_type_id, country, lang, kind)[1] for kind in kinds)


def _kinds_in_document(context: Context, entity_type_id: str, kinds: Iterable[str]) -> list[str]:
    """The kinds of a number of one patient that the document type holds (KIND_DOCUMENTS) and that a written field label of the country
    names. Unfit when there is none."""
    fitting = _kinds(context, entity_type_id, KIND_DOCUMENTS.get(entity_type_id, {}).get(context.document_type, tuple(kinds)))
    if not fitting:
        raise Unfit(f"{entity_type_id}: a document of the type {context.document_type!r} holds no number of this type that a field label of {context.country} names")
    return fitting


def _patient_number(rng: random.Random, context: Context, entity_type_id: str, kind: str) -> Made:
    pattern = _dated(rng, rng.choice(PATIENT_NUMBER_PATTERNS[entity_type_id][kind]), context.today)
    return _made(rng, context, entity_type_id, _fill(rng, pattern), kind)


def _patient_number_maker(entity_type_id: str) -> Maker:
    def make_number(rng: random.Random, context: Context) -> Made:
        return _patient_number(rng, context, entity_type_id, rng.choice(_kinds_in_document(context, entity_type_id, PATIENT_NUMBER_PATTERNS[entity_type_id])))

    return make_number


for _entity_type_id in ("healthcare_visit_number", "order_accession_specimen_or_report_number", "health_authorisation_or_referral_number"):
    _maker(_entity_type_id, where=_has_a_kind(_entity_type_id, PATIENT_NUMBER_PATTERNS[_entity_type_id]))(_patient_number_maker(_entity_type_id))


@_maker("imaging_study_identifier", where=_has_a_kind("imaging_study_identifier", IMAGING_KINDS))
def imaging_study_identifier(rng: random.Random, context: Context) -> Made:
    """The accession number of the study at its site or, for one study in four, its DICOM study instance UID: the root 2.25. and a UUID
    as one decimal number, here always of 39 digits."""
    kinds = _kinds_in_document(context, "imaging_study_identifier", IMAGING_KINDS)
    if STUDY_UID in kinds and (kinds == [STUDY_UID] or rng.random() < 0.25):
        return _made(rng, context, "imaging_study_identifier", f"2.25.{rng.randrange(10 ** 38, 2 ** 128)}", STUDY_UID)
    return _patient_number(rng, context, "imaging_study_identifier", "accession")


# The string of a certificate identifier after the state: (the count of the capital letters and digits of the issuer in front of a '/', or
# 0 for a string without an issuer; the count of those of the unique string). With the 15 characters in front, the identifier has 27 to
# 35 characters. Source (A7): the registration of the URN namespace UVCI by the eHealth Network,
# https://github.com/ehn-dcc-development/eu-dcc-hcert-spec/blob/main/urn-registration0-1.01-request.txt (form 1: letters and digits; form 2:
# issuer '/' letters and digits; form 3 with a vaccine part is "not observed in active use" and is not made; in print a '#' and a
# checksum may follow).
UVCI_PARTS = ((0, 12), (0, 16), (0, 20), (3, 11), (4, 12))
# The same counts for a German identifier, which is written "URN:UVCI:01DE/": no colons around the state. Source (A7): the German
# certificates of the Robert Koch-Institut in the test data of the EU certificate project,
# https://github.com/eu-digital-green-certificates/dgc-testdata/tree/main/DE/2DCode/raw (files 1 to 4, read on 2026-11-27): a vaccination
# and a test "URN:UVCI:01DE/IZ12345A/5CWLU12RNOB9RXSEOP6FG8#W" (an issuer of 8 characters), a recovery
# "URN:UVCI:01DE/5CWLU12RNOB9RXSEOP6FG8#W" (none); each of them with '#' and the check character. That every German issuer has 8 characters
# and every unique string 22 is read from these samples only (decision D43).
GERMAN_UVCI_PARTS = ((8, 22), (8, 22), (0, 22))


@_maker("vaccination_certificate_identifier")
def vaccination_certificate_identifier(rng: random.Random, context: Context) -> Made:
    """URN:UVCI:01, the state of the document (the first two letters of the country key: CH_FR and CH_DE are CH) and a string of capital
    letters and digits, for some issuers with their code and a '/' in front. One identifier in two is written as in print, with '#' and
    a check character: no source gives the alphabet of that checksum, so the character is drawn (taxonomy.SHAPE_ONLY_TYPES). The span
    holds the whole written string, also '#' and the check character (accepted by the lead: decision 22 of gate G3). A German identifier
    has the German way of writing (GERMAN_UVCI_PARTS) and always the check character."""
    german = context.country == "DE"
    issuer, unique = rng.choice(GERMAN_UVCI_PARTS if german else UVCI_PARTS)
    string = (f"{_fill(rng, '&' * issuer)}/" if issuer else "") + _fill(rng, "&" * unique)
    check = f"#{_fill(rng, '&')}" if german or rng.random() < 0.5 else ""
    state = "DE/" if german else f":{context.country[:2]}:"
    return _made(rng, context, "vaccination_certificate_identifier", f"URN:UVCI:01{state}{string}{check}")


# The reference to a patient and the field of a patient id as a running text or a log line quotes them, with {} for the id (the way of
# registry_finance.PERSON_ID_SYNTAX: a bare "patient_id: ..." is the line of a form, which no running text holds).
PATIENT_REFERENCES = ("Patient/{}", '"reference": "Patient/{}"', "/fhir/Patient/{}", "/fhir/R4/Patient/{}", "subject=Patient/{}")
PATIENT_KEYS = ('"patient_id": "{}"', '"patientId": "{}"', 'patient_id="{}"', 'patientId="{}"')
FHIR_ID_CHARACTERS = string.ascii_lowercase + DIGITS


@_maker("fhir_patient_reference_id", where=lambda country, lang: bool(_labels("fhir_patient_reference_id", country, lang, "")[0]))
def fhir_patient_reference_id(rng: random.Random, context: Context) -> Made:
    """The id of a patient record: a UUID of version 4 or an opaque id of 12 to 24 small letters and digits that starts with a letter.
    On a field or cell layout it stands under a field label that names the patient (LABEL_MUST_NAME); elsewhere after "Patient/" or in
    a quoted field with a patient key, and that start of the carrier is the cue."""
    is_uuid = rng.random() < 0.7
    value = uuid4(rng) if is_uuid else rng.choice(string.ascii_lowercase) + "".join(rng.choices(FHIR_ID_CHARACTERS, k=rng.randint(11, 23)))
    shape = "UUID" if is_uuid else "opaque id"
    if context.field or context.cell:
        cue = _cue(rng, context, "fhir_patient_reference_id")
        return inside(f"{cue}: {value}", value, _format("fhir_patient_reference_id", context, f"{shape} under a key"), cue)
    in_reference = rng.random() < 0.6
    carrier = rng.choice(PATIENT_REFERENCES if in_reference else PATIENT_KEYS)
    form = _format("fhir_patient_reference_id", context, f"{shape} {'in a reference' if in_reference else 'under a key'}")
    return inside(carrier.replace("{}", value), value, form, carrier.partition("{}")[0])


MBI_LETTERS = "".join(letter for letter in LETTERS if letter not in "SLOIBZ")
# The 11 positions of a Medicare Beneficiary Identifier: C a digit from 1 to 9, N a digit, A a letter, X a letter or a digit.
MBI_POSITIONS = {"C": "123456789", "N": DIGITS, "A": MBI_LETTERS, "X": MBI_LETTERS + DIGITS}


@_maker("us_medicare_mbi")
def us_medicare_mbi(rng: random.Random, context: Context) -> Made:
    number = "".join(rng.choice(MBI_POSITIONS[position]) for position in "CAXNAXNAANN")
    return _made(rng, context, "us_medicare_mbi", rng.choice((_group(number, (4, 3, 4), "-"), _group(number, (4, 3, 4), "-"), number)))


# Beneficiary identification codes of a Medicare claim number. With a code of HICN_OWN_ACCOUNT the number holds the SSN
# of the person; with another code it holds the SSN of the wage earner (a spouse or a parent).
HICN_CODES = ("A", "A", "A", "A", "B", "D", "M", "T", "W", "B1", "C1", "E1", "J1", "TA", "W1")
HICN_OWN_ACCOUNT = frozenset({"A", "M", "T", "J1", "TA"})
# The code behind the number says who draws on the account, and so the sex and the age of the holder (D21): code -> (the sex, or "" for
# both; the youngest age; the oldest age). B and B1 are the aged wife and husband of the worker, D the aged widow, W and W1 the disabled
# widow and widower, E1 the surviving divorced mother, C1 a child (on Medicare: an adult who is disabled since childhood), M and J1 people
# of 65 and of 72 years without an insured record. The codes are those of the US Social Security Administration, from memory; the ages are
# at or below the real ones.
HICN_HOLDERS = {"B": ("F", 62, 130), "B1": ("M", 62, 130), "D": ("F", 60, 130), "W": ("F", 50, 64), "W1": ("M", 50, 64), "E1": ("F", 18, 61), "C1": ("", 20, 130),
                "M": ("", 65, 130), "J1": ("", 72, 130)}


@_maker("us_medicare_hicn", after=("us_ssn",))
def us_medicare_hicn(rng: random.Random, context: Context) -> Made:
    age = age_in_years(context)
    code = rng.choice([code for code in HICN_CODES
                       if (holder := HICN_HOLDERS.get(code, ("", ADULT, 130)))[0] in ("", context.person.sex) and holder[1] <= age <= holder[2]])
    number = (_shown(context, "us_ssn", ("",)) or _us_ssn(context.person)) if code in HICN_OWN_ACCOUNT else _ssn(rng)
    if len(code) == 2:
        return _made(rng, context, "us_medicare_hicn", number + code, "plain with a 2-character code")
    return _made(rng, context, "us_medicare_hicn", rng.choice((_group(number, (3, 2, 4), "-"), number)) + code, "SSN + 1-character")


def _nhs_surface(rng: random.Random, number: str) -> str:
    return rng.choice((_group(number, (3, 3, 4)), _group(number, (3, 3, 4)), number, _group(number, (3, 3, 4), "-")))


def british_health_number(context: Context) -> str:
    """The entity type of the one health number of a person in the United Kingdom: by the postcode area of the home of the person."""
    area = re.match(r"[A-Z]+", home(context).postcode).group()
    return "gb_chi_number" if area in SCOTTISH_AREAS else "gb_hc_number" if area in NORTHERN_IRISH_AREAS else "gb_nhs_number"


def _only_british_health_number(context: Context, entity_type_id: str) -> None:
    """Unfit when the person lives in another nation of the United Kingdom than the one of this health number."""
    held = british_health_number(context)
    if held != entity_type_id:
        raise Unfit(f"{entity_type_id}: the home of the person is in the nation of the number {held}")


@_maker("gb_nhs_number")
def gb_nhs_number(rng: random.Random, context: Context) -> Made:
    _only_british_health_number(context, "gb_nhs_number")
    if rng.random() < 0.2:
        number = _checked(lambda: _fill(rng, "999######"), nhs_digit)
        return _made(rng, context, "gb_nhs_number", _nhs_surface(rng, number), "never-issued test range")
    number = _checked(lambda: _fill(rng, rng.choice("4677") + "########"), nhs_digit)  # the ranges of England and Wales
    return _made(rng, context, "gb_nhs_number", _nhs_surface(rng, number), "10 digits")


@_maker("gb_chi_number")
def gb_chi_number(rng: random.Random, context: Context) -> Made:
    _only_british_health_number(context, "gb_chi_number")
    person = context.person
    sex_digits = "13579" if person.sex == "M" else "02468"  # the ninth digit: odd for men, even for women
    number = _checked(lambda: f"{person.birth:%d%m%y}" + _fill(rng, "##") + rng.choice(sex_digits), nhs_digit)
    return _made(rng, context, "gb_chi_number", rng.choice((number, number, _group(number, (6, 4)))))


@_maker("gb_hc_number")
def gb_hc_number(rng: random.Random, context: Context) -> Made:
    _only_british_health_number(context, "gb_hc_number")
    number = _checked(lambda: str(rng.randint(320_000_001, 399_999_999)), nhs_digit)
    return _made(rng, context, "gb_hc_number", _nhs_surface(rng, number))


@_maker("au_medicare_number")
def au_medicare_number(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, rng.choice("23456") + "#######")
    number = body + medicare_digit(body) + _fill(rng, "%")  # the tenth digit is the issue number of the card
    with_reference = number + _fill(rng, "%")  # the eleventh digit is the individual reference number
    value = rng.choice((_group(number, (4, 5, 1)), _group(number, (4, 5, 1)), number, with_reference))
    return _made(rng, context, "au_medicare_number", value)


def _au_healthcare_identifier(rng: random.Random, prefix: str) -> str:
    body = _fill(rng, prefix + "#########")
    number = body + luhn_digit(body)
    return rng.choice((_group(number, (4, 4, 4, 4)), number))


@_maker("au_ihi")
def au_ihi(rng: random.Random, context: Context) -> Made:
    return _made(rng, context, "au_ihi", _au_healthcare_identifier(rng, "800360"))


# The war codes of the two public samples (X, BUR) and of the files of later conflicts.
DVA_WAR_CODES = ("X", "X", "X", "KM", "SM", "SS", "BUR", "CGW")


@_maker("au_dva_file_number")
def au_dva_file_number(rng: random.Random, context: Context) -> Made:
    start = rng.choice("NVQSWT") + rng.choice(DVA_WAR_CODES)
    return _made(rng, context, "au_dva_file_number", start + _fill(rng, "%" + "#" * (7 - len(start))))


@_maker("ca_health_card_number")
def ca_health_card_number(rng: random.Random, context: Context) -> Made:
    kind = rng.choice(("Ontario", "British Columbia", "Alberta", "Manitoba"))
    if kind == "Ontario":
        body = _fill(rng, "%########")
        number, version = body + luhn_digit(body), _fill(rng, "@@")
        value = rng.choice((f"{_group(number, (4, 3, 3), '-')}-{version}", f"{_group(number, (4, 3, 3))} {version}", number + version))
    elif kind == "British Columbia":
        number = _checked(lambda: _fill(rng, "9########"), bc_phn_digit)
        value = rng.choice((_group(number, (4, 3, 3)), number))
    elif kind == "Alberta":
        number = _fill(rng, "%########")
        value = rng.choice((_group(number, (5, 4), "-"), number))
    else:
        value = _fill(rng, "%########")
    return _made(rng, context, "ca_health_card_number", value, kind, kind="PHN" if kind in ("British Columbia", "Alberta") else kind)


@_maker("de_kvnr")
def de_kvnr(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, "@########")
    return _made(rng, context, "de_kvnr", body + kvnr_digit(body))


# The ISO 3166 number of the states whose European health card the taxonomy gives.
EHIC_STATES = {"GB": "826", "IE": "372", "FR": "250", "BE": "056", "CH_FR": "756", "CH_DE": "756", "ES": "724", "DE": "276", "AT": "040", "IT": "380", "PT": "620"}


def _ehic(person: Person, country: str) -> str:
    """The number of the European health card of the person: 80, the state, a 5-digit issuer and a 10-digit serial. The
    same on the Swiss insurance card and on the Italian tessera sanitaria, which carry it on the back."""
    own = owned(person, "ehic_card_number")
    return f"80{EHIC_STATES[country]}{own.randint(1, 9999):05d}" + _fill(own, "##########")


def _ehic_maker(entity_type_id: str) -> Maker:
    def make_card(rng: random.Random, context: Context) -> Made:
        return _made(rng, context, entity_type_id, _ehic(context.person, context.country))

    return make_card


for _entity_type_id in ("ehic_card_number", "ch_versichertenkarte", "it_tessera_sanitaria"):
    _maker(_entity_type_id)(_ehic_maker(_entity_type_id))


def _sns_code(rng: random.Random) -> str:
    """A code of the Spanish health system (CIP-SNS) in the shape of its public sample, and not that sample."""
    while True:
        code = _fill(rng, "BBBBBBBB@@######")
        if code not in SAMPLE_NUMBERS:
            return code


@_maker("es_tarjeta_sanitaria")
def es_tarjeta_sanitaria(rng: random.Random, context: Context) -> Made:
    person = context.person
    start = rng.choice(("Catalan CIP", "SNS code", "Andalusia NUHSA"))
    if start == "Andalusia NUHSA":
        return _made(rng, context, "es_tarjeta_sanitaria", _fill(rng, "AN##########"), start)
    if start == "SNS code":
        return _made(rng, context, "es_tarjeta_sanitaria", _sns_code(rng), start, kind="CIP")
    # Two letters of the first surname, two of the second (of the first again when there is one surname), sex (0 man, 1 woman), birth date, serial.
    words = _name_words(person.family)
    number = f"{words[0][:2]:X<2}{words[-1][:2]:X<2}{0 if person.sex == 'M' else 1}{person.birth:%y%m%d}{rng.randint(0, 99):03d}"
    return _made(rng, context, "es_tarjeta_sanitaria", rng.choice((_group(number, (4, 7, 3)), number)), start, kind="CIP")


@_maker("pt_utente_sns")
def pt_utente_sns(rng: random.Random, context: Context) -> Made:
    return _made(rng, context, "pt_utente_sns", _checked(lambda: _fill(rng, "%#######"), utente_digit))


@_maker("br_cns", after=("br_pis_nis",))
def br_cns(rng: random.Random, context: Context) -> Made:
    pis = _shown(context, "br_pis_nis", ("",)) or _br_pis(context.person)
    holds_pis = age_in_years(context) >= MIN_AGES["br_pis_nis"]  # a person who is too young for a PIS has a number of the other range
    if holds_pis and pis[0] in "12" and rng.random() < 0.6:  # a definitive number holds the PIS of the sheet or of the person
        number, start = cns_definitive(pis), "definitive number"
    else:
        number, start = _checked(lambda: _fill(rng, rng.choice("789") + "#############"), cns_provisional_digit), "15 digits shown 3-4-4-4"
    return _made(rng, context, "br_cns", rng.choice((_group(number, (3, 4, 4, 4)), number)), start)


# ---------- passports and machine-readable zones ----------

# country -> entity type of its passport number. Only the countries whose passport number has a verified format.
PASSPORTS = {
    "US": "passport_us", "GB": "passport_gb", "IE": "passport_ie", "AU": "passport_au", "FR": "passport_fr", "CH_FR": "passport_ch",
    "CH_DE": "passport_ch", "ES": "passport_es", "MX": "passport_mx", "AR": "passport_ar", "DE": "passport_de", "AT": "passport_at",
    "IT": "passport_it", "PT": "passport_pt", "BR": "passport_br",
}
# entity type -> (start of the description of a taxonomy format, patterns of a passport book), one entry per format.
# YY is the year of issue. The series letters are common ones, inside the shape that the taxonomy gives.
PASSPORT_BOOKS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "passport_us": (("9 digits", ("%########",)), ("newer book", ("A########",))),
    "passport_gb": (("9 digits", ("%########",)),),
    "passport_ie": (("2 letters", ("P@#######", "L@#######", "@@#######")),),
    "passport_au": (
        ("1 letter", ("N#######", "E#######", "D#######", "F#######", "A#######", "C#######", "X#######")), ("2 letters", ("P@#######", "R@#######")),
    ),
    "passport_fr": (("2 digits", ("YY@@#####",)),),
    "passport_ch": (("letter", ("X#######", "X#######", "@#######")),),
    "passport_es": (("3 letters", ("P@@######", "X@@######", "@@@######")),),
    "passport_mx": (("letter", ("G########", "N########", "@########")),),
    "passport_ar": (("3 letters", ("AA@######", "@@@######")),),
    "passport_de": (("9 characters", ("C????????", "F????????", "G????????", "H????????", "J????????", "K????????")),),
    "passport_at": (("letter", ("P#######", "U#######", "@#######")),),
    "passport_it": (("2 letters", ("YA#######", "YB#######", "YC#######", "@@#######")),),
    "passport_pt": (("2 letters", ("C@######", "@@######")),),
    "passport_br": (("2 letters", ("F@######", "G@######", "@@######")),),
}


def _passport_book(context: Context, entity_type_id: str) -> tuple[str, str]:
    """The passport book of the person: the start of its taxonomy format and its number. The same in the number and in the zone.
    In a column of passport numbers the book has the format of the first row, when that format is a book."""
    own, first = owned(context.person, entity_type_id), context.column.get(entity_type_id)
    books = PASSPORT_BOOKS[entity_type_id]
    start, patterns = own.choice([book for book in books if first is not None and first.format.startswith(book[0])] or books)
    return start, _fill(own, own.choice(patterns).replace("YY", f"{issue_day(context.person, context.today):%y}"))


def _foreign_passport(context: Context) -> tuple[str, str]:
    """The passport of a foreigner: the start of its taxonomy format and its number, the same in the number and in the zone of a visa.
    A Dutch person holds a Dutch passport; the passport of another state has a number without a known shape."""
    own, first = owned(context.person, "passport_other_country"), context.column.get("passport_other_country")
    # in a column whose first row has the generic format every row has it: such a number shows no state
    generic = first is not None and first.format.startswith(GENERIC_PASSPORT)
    start = GENERIC_PASSPORT if generic else FOREIGN_PASSPORTS.get(origin_state(context), GENERIC_PASSPORT)
    return start, _fill(own, own.choice(FOREIGN_PASSPORT_PATTERNS[start]))


@_maker("passport_other_country", after=("nationality_or_citizenship",))
def passport_other_country(rng: random.Random, context: Context) -> Made:
    start, number = _foreign_passport(context)
    return _made(rng, context, "passport_other_country", number, start)


def _passport_maker(entity_type_id: str) -> Maker:
    def make_passport(rng: random.Random, context: Context) -> Made:
        start, number = _passport_book(context, entity_type_id)
        return _made(rng, context, entity_type_id, number, start)

    return make_passport


for _entity_type_id in PASSPORT_BOOKS:
    if _entity_type_id not in ("passport_us", "passport_de"):
        _maker(_entity_type_id)(_passport_maker(_entity_type_id))


def _us_passport_card(person: Person) -> str:
    """The number of the US passport card of the person: the same in the number and in the card zone."""
    return _fill(owned(person, "us_passport_card"), "C########")


@_maker("passport_us")
def passport_us(rng: random.Random, context: Context) -> Made:
    if rng.random() < 0.15:
        return _made(rng, context, "passport_us", _us_passport_card(context.person), "passport card")
    start, number = _passport_book(context, "passport_us")
    return _made(rng, context, "passport_us", number, start, kind="book")


@_maker("passport_de")
def passport_de(rng: random.Random, context: Context) -> Made:
    number = _passport_book(context, "passport_de")[1]
    if rng.random() < 0.3:
        return _made(rng, context, "passport_de", number + mrz_digit(number), "with printed check digit")
    return _made(rng, context, "passport_de", number, "9 characters")


def _mrz_words(name: str) -> list[str]:
    """The words of a name as a machine-readable zone spells them: letters A-Z, an umlaut as two letters."""
    return _name_words(name.upper().translate(UMLAUTS))


def _mrz_name(person: Person, length: int) -> str:
    """SURNAME<<GIVEN<NAMES, cut or filled with '<' to the length of the line. A long surname is cut first, so
    that the line always holds '<<' and the start of the given name (ICAO 9303: both parts must show)."""
    family, given = ("<".join(_mrz_words(part)) for part in (person.family, person.given))
    return f"{family[:length - 3].rstrip('<')}<<{given}"[:length].ljust(length, "<")


def _mrz_dates(context: Context) -> tuple[str, str]:
    """Birth date and expiry date of the document, each with its check digit."""
    birth, expiry = f"{context.person.birth:%y%m%d}", f"{_expiry(context):%y%m%d}"
    return birth + mrz_digit(birth), expiry + mrz_digit(expiry)


def _zone(rng: random.Random, context: Context, entity_type_id: str, lines: Sequence[str], start: str = "", kind: str = "") -> Made:
    """A machine-readable zone: its lines with a line break between them, one labelled part per line, inserted by code.
    A zone is its own evidence: it has a field label only on a field or cell layout."""
    text = "\n".join(lines)
    ends = itertools.accumulate(len(line) + 1 for line in lines)
    parts = tuple(Part(end - len(line) - 1, end - 1, "PASSPORT_NUMBER", entity_type_id) for line, end in zip(lines, ends, strict=True))
    cue = _cue(rng, context, entity_type_id, kind) if context.field or context.cell else ""
    return Made(text, 0, len(text), _format(entity_type_id, context, start), cue, parts, insert=True)


@_maker("mrz_passport_td3", where=lambda country, lang: country in PASSPORTS, after=(*PASSPORT_BOOKS, "date_of_issue_or_expiry"))
def mrz_passport_td3(rng: random.Random, context: Context) -> Made:
    person, state, entity_type_id = context.person, STATES[context.country], PASSPORTS[context.country]
    books = tuple(start for start, _ in PASSPORT_BOOKS[entity_type_id]) + ("with printed check digit",)
    number = (_shown(context, entity_type_id, books) or _passport_book(context, entity_type_id)[1])[:9].ljust(9, "<")
    birth, expiry = _mrz_dates(context)
    personal = "<" * 14
    second = number + mrz_digit(number) + state + birth + person.sex + expiry + personal + mrz_digit(personal)
    second += mrz_digit(second[0:10] + second[13:20] + second[21:43])
    return _zone(rng, context, "mrz_passport_td3", (f"P<{state}{_mrz_name(person, 39)}", second))


@dataclass(frozen=True)
class Card:
    """An identity card whose zone has 3 lines of 30 characters."""

    start: str  # document code and state at the start of line 1
    entity_type: str  # the entity type that holds the number of the card
    formats: tuple[str, ...]  # the starts of its formats that are the number of this card
    held: Callable[[Context], str]  # the card number that the person holds; Unfit when the person holds another card
    data: Callable[[Context], str] = lambda context: ""  # the optional data at the end of line 1


def _held(card: Callable[[Context], tuple[str, str]], start: str) -> Callable[[Context], str]:
    """The number of the card of a person, when it is the card whose format starts with `start`."""

    def number(context: Context) -> str:
        found, value = card(context)
        if found != start:
            raise Unfit(f"the person holds the card {found!r}, which has no zone of 3 lines")
        return value

    return number


def _es_held(context: Context) -> str:
    if _es_nif(context.person)[0] in "KLM":
        raise Unfit("the person has a NIF without DNI: no DNI card")
    return _es_support_number(context.person)


def _es_dni_in_zone(context: Context) -> str:
    """The DNI of the person, which the Spanish card zone holds after the support number."""
    return _shown(context, "es_dni", ("8 digits", "with separators")) or _es_nif(context.person)


_SWISS_CARD = Card("IDCHE", "ch_identity_card_number", ("card since",), lambda context: _ch_identity_card(context.person))
# Only the countries whose card number is a verified format of the taxonomy and fits the 9 characters of the zone (the
# 12 characters of the Portuguese and of the Belgian card need the long-number layout, which the taxonomy does not hold).
# The German start is the one of the taxonomy example and IDESP is named in the taxonomy. The other document codes are
# not confirmed by a project source; the rest of the zone is the general TD1 layout.
TD1_CARDS: dict[str, Card] = {
    "DE": Card("IDD<<", "de_personalausweis_number", ("9 characters", "with printed check digit"), lambda context: _de_personalausweis(context.person)),
    "FR": Card("IDFRA", "fr_cni_number", ("card since 2021",), _held(_fr_cni, "card since 2021")),
    "IT": Card("C<ITA", "it_carta_identita_number", ("electronic card",), _held(_it_card, "electronic card")),
    "AT": Card("IDAUT", "at_personalausweis_zmr", ("Personalausweis, card since",), _held(_at_card, "Personalausweis, card since")),
    "CH_FR": _SWISS_CARD, "CH_DE": _SWISS_CARD,
    "ES": Card("IDESP", "es_dni", ("card support number",), _es_held, _es_dni_in_zone),
    "US": Card("IPUSA", "passport_us", ("passport card",), lambda context: _us_passport_card(context.person)),
    "MX": Card("IDMEX", "mx_ine_voter_card", ("CIC",), lambda context: _mx_cic(context.person)),
    "AR": Card("IDARG", "ar_dni", AR_DNI_FORMATS, lambda context: str(_ar_dni(context.person))),
}


@_maker("mrz_id_card_td1", where=lambda country, lang: country in TD1_CARDS,
        after=(*dict.fromkeys(card.entity_type for card in TD1_CARDS.values()), "date_of_issue_or_expiry"))
def mrz_id_card_td1(rng: random.Random, context: Context) -> Made:
    person, card = context.person, TD1_CARDS[context.country]
    if age_in_years(context) < MIN_AGES.get(card.entity_type, 0):
        raise Unfit(f"mrz_id_card_td1: the person is under {MIN_AGES[card.entity_type]} years old and holds no card with the number {card.entity_type}")
    number = (_shown(context, card.entity_type, card.formats) or card.held(context))[:9].ljust(9, "<")
    first = (card.start + number + mrz_digit(number) + card.data(context)).ljust(30, "<")
    birth, expiry = _mrz_dates(context)
    second = birth + person.sex + expiry + STATES[context.country] + "<" * 11
    second += mrz_digit(first[5:30] + second[0:7] + second[8:15] + second[18:29])
    return _zone(rng, context, "mrz_id_card_td1", (first, second, _mrz_name(person, 30)))


def _fr_old_card_zone(context: Context) -> tuple[str, str]:
    """The zone of a French identity card of 1988-2021. Line 1: surname, office code, agent number. Line 2: card number
    (its characters 5-7 are the office code), check digit, given names, birth date, check digit, sex, composite digit."""
    person = context.person
    number = _shown(context, "fr_cni_number", ("card 1995-2021",)) or _fr_cni(context)[1]
    first = "IDFRA" + "<".join(_mrz_words(person.family))[:25].ljust(25, "<") + number[4:7] + _fill(owned(person, "fr_cni_number agent"), "###")
    birth = f"{person.birth:%y%m%d}"
    second = number + mrz_digit(number) + "<<".join(_mrz_words(person.given))[:14].ljust(14, "<") + birth + mrz_digit(birth) + person.sex
    return first, second + mrz_digit(first + second)


def _holds_old_french_card(context: Context) -> bool:
    """True if the identity card of the person is a French card of 1988-2021: the card of the sheet, or else the card that the person holds."""
    made = context.values.get("fr_cni_number")
    return context.country == "FR" and (made.format if made is not None else _fr_cni(context)[0]).startswith("card 1995-2021")


VISA_STICKER = "Schengen visa sticker"  # the start of the description of the taxonomy format of visa_number for the uniform visa


def _visa_sticker(person: Person) -> str:
    """The national number of the one Schengen visa sticker of a person: the same in the number and in the zone of the visa, in both
    orders. So the zone is not registered with after= on visa_number: the sheet builder takes no value any more that a value of the
    sheet reads, and the visa page would hold the number only when it came before the zone."""
    return _fill(owned(person, "visa sticker"), "#########")


def _number_in_visa_zone(context: Context) -> str:
    """The 9 characters at the start of line 2 of the zone of a visa. A uniform visa of a Schengen state holds the number of the visa
    there (Regulation (EC) No 856/2008, summary of the European Parliament: "the second line the visa number (using nine entry
    positions)", https://oeil.europarl.europa.eu/oeil/en/document-summary?id=1055776): the sticker of the person. The visa of another
    state holds the number of the passport of the foreigner, as before (ICAO Doc 9303 part 7 leaves the choice to the state: from
    memory; decision D43). No public source gave the form of the visa number of the United Kingdom, Ireland, Canada, Mexico or Brazil
    (searched on 2026-11-27), so visa_number has no format there and the visa page of these states shows the zone without that number."""
    if any(description.startswith(VISA_STICKER) for description in _descriptions("visa_number", context.country, context.lang)):
        return _visa_sticker(context.person)
    return (_shown(context, "passport_other_country", ("",)) or _foreign_passport(context)[1])[:9].ljust(9, "<")


# The United States are not served: their visa has a zone of 2 lines of 44 characters (format A), not of 36, and they have no card with a
# zone of 2 x 36. This is from memory; no source says which format the visa of each other state has.
@_maker("mrz_td2_or_visa", where=lambda country, lang: country != "US",
        after=("fr_cni_number", "date_of_issue_or_expiry", "nationality_or_citizenship", "passport_other_country"))
def mrz_td2_or_visa(rng: random.Random, context: Context) -> Made:
    """A zone of 2 lines of 36 characters: the French identity card of 1988-2021 of a person who holds one, or the visa that the state
    of the document gave to a foreigner (D20: a visa never for a national). The zone of a visa names the issuing state in line 1, and
    in line 2 the number of the visa or of the passport of the foreigner (_number_in_visa_zone) and the state of origin as the
    nationality. Unfit when the nationality of the sheet names no state that NATIONALITY_WORDS knows. Each kind stands in the document
    types that show it (ZONE_DOCUMENTS)."""
    person, shown = context.person, status_shown(context)[0]
    kinds = [kind for kind, documents in ZONE_DOCUMENTS.items()
             if (not context.document_type or context.document_type in documents) and shown in ("", ZONE_HOLDERS[kind])]
    card = "card" in kinds and _holds_old_french_card(context)
    if card and (kinds == ["card"] or rng.random() < 0.5):
        return _zone(rng, context, "mrz_td2_or_visa", _fr_old_card_zone(context), "FR identity card", kind="card")
    if "visa" not in kinds:
        raise Unfit(f"mrz_td2_or_visa: no zone of a visa in a document of the type {context.document_type!r} for a person whose sheet says "
                    f"{shown or 'nothing'}, and the person holds no card with such a zone")
    origin = origin_state(context)
    if not origin:
        raise Unfit(f"mrz_td2_or_visa: the nationality {context.values['nationality_or_citizenship'].value!r} of the sheet names no state with a known code")
    if needs_no_visa(context, origin):
        raise Unfit(f"mrz_td2_or_visa: a national of {origin} holds no visa of {HOME_STATES[context.country]}")
    birth, expiry = _mrz_dates(context)
    number = _number_in_visa_zone(context)
    nationality = "D<<" if origin == "DEU" else origin  # a visa has no composite check digit
    second = (number + mrz_digit(number) + nationality + birth + person.sex + expiry).ljust(36, "<")
    return _zone(rng, context, "mrz_td2_or_visa", (f"V<{STATES[context.country]}{_mrz_name(person, 31)}", second), "visa MRV-B", kind="visa")


# ---------- driving licences ----------

NORTHERN_IRELAND = frozenset({"County Antrim", "County Armagh", "County Down", "County Fermanagh", "County Londonderry", "County Tyrone"})


def _dvla_number(rng: random.Random, person: Person) -> str:
    """The 16 characters of a DVLA driver number. The last two letters are random: their rule is not public."""
    surname, given = _name_letters(person.family), _name_words(person.given)
    if surname.startswith("MAC"):
        surname = "MC" + surname[3:]
    month = person.birth.month + (50 if person.sex == "F" else 0)
    initials = given[0][0] + (given[1][0] if len(given) > 1 else "9")
    return f"{surname[:5]:9<5}{person.birth.year // 10 % 10}{month:02d}{person.birth:%d}{person.birth.year % 10}{initials}9" + _fill(rng, "@@")


@_maker("driving_licence_gb")
def driving_licence_gb(rng: random.Random, context: Context) -> Made:
    person = context.person
    if person.birth_place["region"] in NORTHERN_IRELAND:
        return _made(rng, context, "driving_licence_gb", _fill(rng, "%#######"), "Northern Ireland")
    number = _dvla_number(rng, person)
    return _made(rng, context, "driving_licence_gb", rng.choice((number, number, number, _group(number, (5, 6, 5)))), "16 characters")


@_maker("driving_licence_fr")
def driving_licence_fr(rng: random.Random, context: Context) -> Made:
    card = context.today.year >= 2013
    if card and (rng.random() < 0.6 or not _fits_domain("driving_licence_fr", "NEPH", context.domain)):
        year = rng.randint(2013, context.today.year) % 100
        return _made(rng, context, "driving_licence_fr", _fill(rng, f"{year:02d}@@#####"), "card since 2013")
    _in_domain(context, "driving_licence_fr", ("NEPH",))
    return _made(rng, context, "driving_licence_fr", _fill(rng, "############"), "NEPH")


@_maker("driving_licence_br_cnh")
def driving_licence_br_cnh(rng: random.Random, context: Context) -> Made:
    return _made(rng, context, "driving_licence_br_cnh", _checked(lambda: _not_one_digit(rng, "#########"), cnh_digits))


# State (the start of the format) -> patterns of the states whose number does not depend on the person.
US_LICENCE_PATTERNS = {"California": ("@#######",), "Texas": ("0#######", "1#######", "2#######", "3#######"), "New York": ("%########",)}
# State -> the groups of a number that starts with the surname initial of the person. The digits are random: the coding
# tables of the name and of the birth date were not checked.
US_LICENCE_GROUPS = {"Florida": (4, 3, 2, 3, 1), "Illinois": (4, 4, 4)}


@_maker("driving_licence_us")
def driving_licence_us(rng: random.Random, context: Context) -> Made:
    state = rng.choice((*US_LICENCE_PATTERNS, *US_LICENCE_GROUPS))
    if state in US_LICENCE_PATTERNS:
        return _made(rng, context, "driving_licence_us", _fill(rng, rng.choice(US_LICENCE_PATTERNS[state])), state)
    groups = US_LICENCE_GROUPS[state]
    number = _name_letters(context.person.family)[0] + _fill(rng, "#" * (sum(groups) - 1))
    return _made(rng, context, "driving_licence_us", rng.choice((_group(number, groups, "-"), _group(number, groups, "-"), number)), state)


@_maker("driving_licence_ca")
def driving_licence_ca(rng: random.Random, context: Context) -> Made:
    """Ontario: surname initial, 8 digits, then year, month and day of birth."""
    person = context.person
    number = _name_letters(person.family)[0] + _fill(rng, "########") + f"{person.birth:%y%m%d}"
    return _made(rng, context, "driving_licence_ca", rng.choice((_group(number, (5, 5, 5), "-"), _group(number, (5, 5, 5), "-"), number)), "Ontario")


@_maker("driving_licence_qc")
def driving_licence_qc(rng: random.Random, context: Context) -> Made:
    """Surname initial, 4 digits, day, month and year of birth, 2 digits."""
    person = context.person
    number = _name_letters(person.family)[0] + _fill(rng, "####") + f"{person.birth:%d%m%y}" + _fill(rng, "##")
    return _made(rng, context, "driving_licence_qc", rng.choice((_group(number, (5, 6, 2), "-"), _group(number, (5, 6, 2), "-"), number)))


@_maker("driving_licence_de")
def driving_licence_de(rng: random.Random, context: Context) -> Made:
    """Authority key (the letter of the state, A to P, and 3 digits), serial of 5 letters or digits, check digit, issue digit."""
    body = rng.choice("ABCDEFGHIJKLMNOP") + _fill(rng, "###&&&&&")
    return _made(rng, context, "driving_licence_de", body + fuehrerschein_digit(body) + rng.choice("1111111223"))


@_maker("driving_licence_es")
def driving_licence_es(rng: random.Random, context: Context) -> Made:
    """The number of a Spanish licence: the DNI of its holder, with the letter. Unfit for a person with a NIF without DNI."""
    nif = _es_nif(context.person)
    if nif[0] in "KLM":
        raise Unfit("driving_licence_es: the person has a NIF without DNI, and the number of a licence of such a person is not made")
    return _made(rng, context, "driving_licence_es", nif)


@_maker("driving_licence_co")
def driving_licence_co(rng: random.Random, context: Context) -> Made:
    """The number of a Colombian licence: the identity number of its holder (the cédula, or the tarjeta de identidad of a driver of 16 or 17)."""
    number = _co_cedula(context.person)
    dots = rng.random() < 0.5
    return _separated(_made(rng, context, "driving_licence_co", _dotted(number) if dots else str(number), "with dots" if dots else "plain"), dots)


# ---------- residence permits ----------

IMMIGRATION_PATTERNS = {
    "A-Number": ("A2########", "A0########", "A1########"), "spaced": ("A-2## ### ###", "A-0## ### ###"),
    "receipt number": tuple(f"{centre}YY########" for centre in ("EAC", "WAC", "LIN", "SRC", "MSC", "IOE", "NBC")),
    "I-94": ("%##########",), "SEVIS ID": ("N00########",),
}


@_maker("us_immigration_number")
def us_immigration_number(rng: random.Random, context: Context) -> Made:
    start = rng.choice(_in_domain(context, "us_immigration_number", IMMIGRATION_PATTERNS))
    pattern = _dated(rng, rng.choice(IMMIGRATION_PATTERNS[start]), context.today)
    return _made(rng, context, "us_immigration_number", _fill(rng, pattern), start, kind="A-Number" if start == "spaced" else start)


@_maker("fr_numero_etranger")
def fr_numero_etranger(rng: random.Random, context: Context) -> Made:
    if rng.random() < 0.6:
        return _made(rng, context, "fr_numero_etranger", _fill(rng, "%#########"), "numéro étranger")
    return _made(rng, context, "fr_numero_etranger", _mixed(rng, 9), "card number")


KTN_STARTS = ("10", "13", "14", "15", "16", "17", "50", "70", "80", "95", "98", "99")


@_maker("visa_number")
def visa_number(rng: random.Random, context: Context) -> Made:
    """In a Schengen state the national number of 9 digits of the visa sticker of the person (one visa per person); in the US one of the
    two Known Traveler Numbers. A person whose sheet shows a state of FREE_MOVEMENT as the origin holds no Schengen visa."""
    if context.country != "US":
        if origin_shown(context) in FREE_MOVEMENT:
            raise Unfit(f"visa_number: a national of {origin_shown(context)} holds no visa of {HOME_STATES[context.country]}")
        return _made(rng, context, "visa_number", _visa_sticker(context.person), VISA_STICKER, kind="sticker")
    if rng.random() < 0.5:
        return _made(rng, context, "visa_number", rng.choice(KTN_STARTS) + _fill(rng, "#######"), "US Known Traveler Number", kind="KTN")
    value = rng.choice(("TT", "TE", "AC")) + _fill(rng, rng.choice(("&&&&&&&", "&&&&&&&&")))
    return _made(rng, context, "visa_number", value, "US TSA PreCheck", kind="KTN")


# ---------- professional registrations ----------

@_maker("us_npi")
def us_npi(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, rng.choice("12") + "########")
    return _made(rng, context, "us_npi", body + luhn_digit("80840" + body))


@_maker("us_dea_number")
def us_dea_number(rng: random.Random, context: Context) -> Made:
    digits = _fill(rng, "######")
    return _made(rng, context, "us_dea_number", rng.choice("ABFGMPR") + _name_letters(context.person.family)[0] + digits + dea_digit(digits))


# The profession codes of an ADELI number: those of the two public samples (60, 80) and of other health professions.
ADELI_PROFESSIONS = ("10", "21", "40", "50", "60", "60", "70", "80", "91", "93")


@_maker("fr_rpps_adeli")
def fr_rpps_adeli(rng: random.Random, context: Context) -> Made:
    if rng.random() < 0.7:
        body = _fill(rng, "1#########")
        return _made(rng, context, "fr_rpps_adeli", body + luhn_digit(body), "RPPS")
    body = f"{rng.randint(1, 95):02d}{rng.choice(ADELI_PROFESSIONS)}" + _fill(rng, "####")
    return _made(rng, context, "fr_rpps_adeli", body + luhn_digit(body), "ADELI")


@_maker("gb_gmc_nmc")
def gb_gmc_nmc(rng: random.Random, context: Context) -> Made:
    if rng.random() < 0.6:
        return _made(rng, context, "gb_gmc_nmc", _fill(rng, "%######"), "GMC")
    # Year of registration, a letter for the month (A to L), 4 digits, a letter for the country of training.
    year = rng.randint(context.today.year - 40, context.today.year) % 100
    return _made(rng, context, "gb_gmc_nmc", f"{year:02d}{rng.choice('ABCDEFGHIJKL')}" + _fill(rng, "####") + rng.choice("EEEEESWNO"), "NMC")


AHPRA_PROFESSIONS = ("MED", "MED", "MED", "NMW", "NMW", "PHA", "DEN", "PSY", "PHY", "OCC", "OPT", "CMR", "CHI", "OST", "PAR", "POD", "MRP")


@_maker("au_ahpra")
def au_ahpra(rng: random.Random, context: Context) -> Made:
    if rng.random() < 0.6:
        return _made(rng, context, "au_ahpra", rng.choice(AHPRA_PROFESSIONS) + _fill(rng, "000%######"), "Ahpra")
    stem, location = _fill(rng, "%#####"), rng.choice(PROVIDER_LOCATIONS)
    return _made(rng, context, "au_ahpra", stem + location + provider_letter(stem, location), "Medicare provider number")


@_maker("be_inami_riziv")
def be_inami_riziv(rng: random.Random, context: Context) -> Made:
    provider = _fill(rng, "%#####")
    competence = rng.randint(1, 9) if rng.random() < 0.4 else rng.randint(10, 999)  # 001 to 009: general practice
    return _made(rng, context, "be_inami_riziv", f"{provider}{inami_key(provider)}{competence:03d}")


@_maker("ch_zsr_number")
def ch_zsr_number(rng: random.Random, context: Context) -> Made:
    while True:
        body = _fill(rng, "######")
        letter = zsr_letter(body)
        if letter is not None:
            return _made(rng, context, "ch_zsr_number", letter + body)


@_maker("es_colegiado")
def es_colegiado(rng: random.Random, context: Context) -> Made:
    if rng.choice(_in_domain(context, "es_colegiado", ("doctor", "lawyer"))) == "doctor":  # the first two digits are the province of the college
        return _made(rng, context, "es_colegiado", f"{rng.randint(1, 52):02d}" + _fill(rng, "#######"), "doctor")
    return _made(rng, context, "es_colegiado", _fill(rng, rng.choice(("%#.###", "%####", "%##.###", "%#####"))), "lawyer")


@_maker("it_albo_iscrizione")
def it_albo_iscrizione(rng: random.Random, context: Context) -> Made:
    if rng.choice(_in_domain(context, "it_albo_iscrizione", ("doctor", "iscrizione all'albo"))) == "doctor":
        return _made(rng, context, "it_albo_iscrizione", _fill(rng, "%####"), "doctor", cue="Ordine dei Medici n.")
    return _made(rng, context, "it_albo_iscrizione", _fill(rng, rng.choice(("%###", "%####"))), "iscrizione all'albo")


BR_STATES = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()
# Start of the format -> (the council with the place of the state, patterns of the number)
BR_COUNCILS = {
    "doctor": ("CRM/{}", ("%####", "%#####", "%#####")), "lawyer": ("OAB/{}", ("%##.###", "%#.###", "%#####")),
    "nurse": ("COREN-{}", ("%##.###", "%#.###", "%#####")),
}


@_maker("br_conselho_registration")
def br_conselho_registration(rng: random.Random, context: Context) -> Made:
    start = rng.choice(_in_domain(context, "br_conselho_registration", BR_COUNCILS))
    council, patterns = BR_COUNCILS[start]
    first = context.column.get("br_conselho_registration")  # a column holds the numbers of one council: the state of the first row
    state = first.cue[-2:].upper() if first is not None else rng.choice(BR_STATES)
    return _made(rng, context, "br_conselho_registration", _fill(rng, rng.choice(patterns)), start, cue=council.format(state))


@_maker("professional_licence_generic")
def professional_licence_generic(rng: random.Random, context: Context) -> Made:
    starts = _in_domain(context, "professional_licence_generic", _descriptions("professional_licence_generic", context.country, context.lang))
    start = rng.choice([start for start in starts for _ in range(1 if start == "pilot" else 2)])  # a pilot licence is the rarer one
    if start == "nurse":
        return _made(rng, context, "professional_licence_generic", _fill(rng, rng.choice(("%######", "%#####", "%#######"))), start)
    if start == "pilot":
        value = _fill(rng, rng.choice(("FCL.PPL %####", "FCL.CPL %####", "FCL.ATPL %####", "FCL.PPL %#####")))
        return _made(rng, context, "professional_licence_generic", value, start)
    if start == "CH/AT doctor":  # a GLN: an EAN-13 number that starts with 7601
        body = _fill(rng, "7601########")
        return _made(rng, context, "professional_licence_generic", body + ean13_digit(body), start, cue="GLN")
    # carte professionnelle of a French estate agent: chamber (département + 01), year of issue, serial
    number = _fill(rng, _dated(rng, f"{rng.randint(1, 95):02d}01YYYY000######", context.today))
    return _made(rng, context, "professional_licence_generic", "CPI " + rng.choice((_group(number, (4, 4, 3, 3, 3)), number)), start)


# Description of the format -> patterns
BAR_PATTERNS = {"US state bar": ("%#####", "%######", "%####"), "FR": ("@####", "@0###"), "GB solicitor": ("%#####", "%######")}


@_maker("bar_or_notary_number")
def bar_or_notary_number(rng: random.Random, context: Context) -> Made:
    start = rng.choice(_in_domain(context, "bar_or_notary_number", _descriptions("bar_or_notary_number", context.country, context.lang)))
    return _made(rng, context, "bar_or_notary_number", _fill(rng, rng.choice(BAR_PATTERNS[start])), start)


# The ranges that ORCID gives out: 0000-0001-5000-0007 to 0000-0003-5000-0001 and 0009-0000-0000-0000 to 0009-0010-0000-0000.
ORCID_PATTERNS = (
    *(f"00000001{digit}######" for digit in "56789"), *("00000002#######",) * 5, *(f"00000003{digit}######" for digit in "01234"), *("0009000########",) * 3,
)


@_maker("orcid_id")
def orcid_id(rng: random.Random, context: Context) -> Made:
    body = _fill(rng, rng.choice(ORCID_PATTERNS))
    number = _group(body + orcid_digit(body), (4, 4, 4, 4), "-")
    if rng.random() < 0.3:
        return _made(rng, context, "orcid_id", f"https://orcid.org/{number}", "as URL")
    return _made(rng, context, "orcid_id", number, "16 characters")


@_maker("au_hpi_i")
def au_hpi_i(rng: random.Random, context: Context) -> Made:
    return _made(rng, context, "au_hpi_i", _au_healthcare_identifier(rng, "800361"))
