"""Value sheets of the wide generator: which document each sheet asks for and which values it holds.

    PYTHONPATH=src python -m piily.synth.wide_sheets --name wide_v1 --per-lang 5000 --seed 1 [--counts data/synth/<earlier set>]

Writes data/synth/<name>/sheets.jsonl (wide_types.WideSheet; wide_write.py reads it) and plan.json. No model call.

The sampling plan (taxonomy.py). Floors count values per language: TYPE_FLOOR for every entity type that a maker
serves in a country of the language, and for a class the larger of its class floor and TYPE_FLOOR times its served
entity types. A value is one sheet value, whatever the number of its labelled pieces: the 40 lines of a key block are
one value (_value_types). A run is mostly too small for the full floors, so the sampler fills them in proportion: how
far a type is (Quota.ratio) is the lower of planned / floor of the type and of its class, and the next sheet takes as
its target the type that is least far. So a small set is a scaled copy of a large one. With --counts the plan starts
from the values of the accepted documents of an earlier set (accepted_values). An annotator type has no sheet value:
it is counted only in the manifest of the writer.
Three more rules steer the plan, so that a model cannot learn a shortcut from it:
- One class, one entity type: no entity type gets more than TOP_TYPE_SHARE of the values of its class (a half in a
  class of two types) when the class has other served types (Quota.over_share). Such a type is not drawn until the
  others catch up; it is still taken when a sheet needs it (a name, a second date beside a birth date, the fewest
  values of a form). A type that is rare in real documents gets its real share (RARE_TYPE_SHARE: card track data,
  gender identity terms, a PO box), and the one common type of a class with a rare type has no limit. A generic number of
  another country (GENERIC_TYPES, decision D43) gets the share of the countries of the language that have no national type
  in its class, a tenth at least (type_shares), and on the sheets of a country with a national type a tenth of the class
  (Quota.crowds_out).
- The layout does not tell if a document holds personal data: MASKED_SHARE of the sheets of each layout hold a value
  of a class that is masked by default (Quota.wants_masked, _targets). A layout in which no document type can give a
  sheet without such a value is the exception: all of its sheets hold one (_layouts_with_plain_sheets).
- Every layout gets LAYOUT_FLOOR of the sheets (Quota.short_layouts).
- A written form with a target per language (FORM_TARGETS: the long access code, the phone extension, the e-mail address in
  words) gets its share of the sheets: while it lacks values, a sheet is drawn among the document types that list a type of
  the form, with that type as its target (Quota.lacking_forms, _targets).
- A document type with a floor (taxonomy.DOCUMENT_FLOORS: the machine formats of banks and trade) gets its share of the sheets of each
  language: it is drawn first while it is under the share (Quota.under_floor), and build_sheets raises when a large set misses it.

One sheet (_sheet):
1. The country: a country of the language, weighted by the open shares of the entity types that it serves.
2. The target entity type, the document type and the kind (_targets). Most sheets: the most open entity type that the
   country serves, then a document type that lists it (the less used and the more open types it lists, the more
   likely). A share of DOCUMENT_FIRST_SHARE, and every sheet while a layout is under LAYOUT_FLOOR: a document type that
   was little used, then its most open entity type, so that every document type is used. No document type gets more
   than DOCUMENT_TYPE_CAP times the mean.
   A plain sheet of a form, a table or a file goes to the layout whose document types wait the most for one (WAITING_SHARE, D31).
   The kind: "named" (persons with names), "unnamed" (one person by role, no value of a class that is masked by
   default), "bare" (no person, only context values), or "no_person" for a document type with no_person (context
   values and the contact data of an organisation). A sheet is "named" while its layout has too few sheets with a
   masked value, else plain. Running text, a log, code and a diff can be "unnamed" or "bare". A form, a table or a data
   file about persons is "unnamed" only when it is anonymous by nature (ANONYMOUS_DOCUMENTS), never "bare"; the other
   forms, tables and files without personal data are the document types with no_person (a price list, a company
   register, a configuration without secrets).
3. The persons, with names from the pools of the country. The scene of the document type (taxonomy.SCENE) gives the
   role of the main person, the roles of the other persons, who writes the document, where, and what it says (the
   topic of the sheet); nothing of it comes from the domain. The main person has the age of the role (MAIN_AGES: a
   pupil, a pensioner; WORKER_ROLE: a person by job), else of the domain (AGES_BY_DOMAIN). A further person gets a role of the
   scene when the sheet makes the person (_cast), and the profile of that role (D21; ROLE_PROFILES: a grandparent is two
   generations older, the mother is a woman; a role that cannot stand beside the main person is not dealt out). Every person
   beside the main person has a name, but for one person that running text only speaks about (ROLE_ONLY_LAYOUTS), who never
   signs, writes or is addressed (ACTING_ROLE). A letter, a report, a certificate, a bill and minutes (D27; _is_signed) hold
   the full name of the main person, a name for the person of the scene who signs, and the name of the organisation that
   issues them (_issuer); such a document is never about a person without a name. A sheet lists the persons that it shows
   (_listed): none when no person has a name and the document type lists no name (a config file, a log).
   The makers derive e-mail addresses, logins and numbers from the person, and read the date of the sheet as today.
   The date of a sheet lies in the last years (DATE_START); for OLD_DATE_SHARE of the sheets of a document type that can be old (can_be_old:
   a letter, a decision, a certificate, a statement, minutes, news) it lies between 1970 and 2015 (decision D40, E1: a year long ago
   is no sign of a birth date). The persons keep their age, and such a sheet holds no value of a kind that did not exist then
   (MODERN_CLASSES, FIRST_YEARS: no e-mail address, no euro before 2002, no IBAN, no number of a later scheme; its date is not
   before the values that its document type always holds: first_old_year), and its topic tells the writer the year (old_note).
   While the birth dates of the plan with a year from YOUNG_BIRTH_YEAR on are under YOUNG_BIRTH_SHARE, the main
   person of a sheet that can be about a child (can_be_young) is under 12 years old, on MOST_YOUNG_SHARE of the sheets of its
   document type at most, and the sheet holds the birth date.
4. The values. Coherence goes before the floors: a sheet holds only entity types that its document type lists
   (taxonomy.sheet_entity_types; the list holds the BACKGROUND types that a document of its domain and layout names,
   without the types that the list reviews took out).
   The order: the target, the names, what a document of this type always holds (taxonomy.MUST_HOLD: all of its types
   that the sheet can hold), 0 to 2 background types, then the fill (three quarters by open floor, one quarter at
   random from the same list), then what defines the document (_needed: a core type of taxonomy.CORE_TYPES, and a host
   name in a log or a payload). The makers get the document type, one label style and one date style for the whole
   sheet (makers.Context.document_type, label_style, date_style): they fit the organisation, the format and the field
   label to the document, every field label of a sheet is written in one way, and every full date in digits in one
   pattern (the sampler keeps the year at one width: _year_digits). A message format writes its dates in the ISO pattern.
   The makers also get the language of the keys of the sheet (Context.english_keys: English keys or keys of the document
   language, ENGLISH_KEYS_SHARE; always English in a file of engineers) and the role of the owner of the value in the scene
   (Context.role, _role): the number of a profession follows the role. One sheet has one key language (D18): a value whose
   key shows the other language is not taken. The dump of a tool (TOOL_FILES) has English keys in every country. The sheet saves
   the language of the keys that it shows (WideSheet.key_language, _Draft.key_language): English only where its field labels are
   English keys or the tags of a fixed syntax, else the language of the document.
   A value whose text does not fit the layout is not taken (_is_out_of_place): a "label: value" line in a message format, a text that
   brings its field label in running text, in speech or in a message (SENTENCE_LAYOUTS; D24), a date in words in a file of a program.
   A file of a fixed syntax (SYNTAX_FILES) has the label style "words", so that the makers give the tag of the syntax as the cue. The
   sheet shows every value of such a file under a tag of its syntax (_Draft._cue: registry_finance.FILE_TAGS for the values that a maker
   gives with a form label) and takes no value that the syntax has no tag for.
   In a document that names no one by the given name alone (by_surname: a letter of an office, a report, a hearing)
   every person gets a name with the surname (_name).
   One person holds one number of a role (taxonomy.exclusive_types: one health number, one identity document, one
   value of another country), and on a form, a table or a file a name whole or in parts. A value of the person who
   serves the main person (a registration number, a work address) belongs to that helper, who gets a name
   (HELPER_CLASSES, CLIENT_DOMAINS), and a value of another role of the scene to the person of that role (ROLE_TYPES: the
   charge of a police report is the charge of the suspect, never of the victim; the account of another country of an MT103 is
   the account of the beneficiary, under the tag of that party; every MT103 holds it, and no company beside that person: ROLE_MUST_HOLD,
   ONE_PARTY_FIELDS). The sheet of an opinion or a judgment of a higher court holds 4 to 10
   citations of court decisions, the rows that were cut from one hold 1 (CITATION_COUNTS), each a value of its own, and the title and the surname of its advocate general or judge in
   capitals for the heading (HEADING_NAMES: the job noun of the title is an OCCUPATION piece, the surname a PERSON_NAME piece). One record holds facts of two special
   categories at most (D21; taxonomy.MOST_SPECIAL_CATEGORIES) and two of the sensitive facts that stand apart (MOST_APART_FACTS:
   substance use, mental health, sexual and reproductive health), the expiry date of a card only beside the card (NEEDS), the
   name of an employer only for a person who works, and no person owns the mailbox of a role (ORGANISATION_VALUES).
   A person under MINOR_AGE holds no value of adult life. The name of an organisation
   is made before its mailbox and its website; in the data of a person a party or a union is named only beside a
   membership of that person (MEMBER_FACT_NAMES). A value that is made from another value (_sources: makers.AFTER
   without the reads that only keep two values from a contradiction) is made after it. makers.Unfit (a value that does not fit the age, the home or the other values of the person, or the
   domain of the document), a string that is already on the sheet and a class that the kind does not allow make the
   sampler take another type. Without a person a form, a table or a file holds no field label that speaks of a person
   (PERSON_LABEL), and no label of a birth that the document type does not list (BIRTH_LABEL). A further person of a
   document gets only names and contact values (OTHER_PERSON_CLASSES); no person gets more than 3 values of one
   class. A draft that stays under the fewest values of its layout, without a core value or without a value that its
   document type always holds, is dropped (_Draft.complete), and the plan draws its document type less (Quota.dropped).
5. Hard negatives: a context value and another date beside a birth date, when the document type lists one; the labelled neighbour of
   a value that only its cue tells apart (taxonomy.LABELLED_TWINS: a court file beside the number of a civil record, or the file of an
   authority where no maker serves the court file: TWIN_STAND_INS), also when the
   document type does not list it; the twin without a label of a value (taxonomy.TWINS: the number of a batch, a lot or a form in 9 digits beside a long
   access code), in the same block or text, but not in a file of a fixed syntax (SYNTAX_FILES); in a bank or trade message its plain numbers, each a field of that message type
   (MESSAGE_NUMBERS), and no other look-alike (the references of the head of a payment file have a label: add_head_references; so has the line of
   blocks 1 and 2 of a SWIFT message, the first value of its sheet: add_swift_header); and on the other sheets one
   look-alike without a label at most (LOOKALIKE_SHARE of the sheets): a kind of LOOKALIKES of the domain of the
   document whose words the document type says (LOOKALIKE_WORDS: an article number on an order, a commit hash in a pipeline
   log), a free service number with its cue, a public sample number, a number of the shape of a cue value under a
   non-personal name (never of the shape of a date), an ordinary word that is also a name (PLAIN_WORDS), or a phrase with a word of
   the health vocabulary in another sense (SENSE_PHRASES: "smoking ban", "tropical depression"). In the block of a document type about goods also 1 or 2 fields that are not
   personal data (ITEM_FIELDS). Each kind has several written forms by language, and a kind that the plan used often
   is drawn less.
6. Layout. On a cell layout the values stand in a block that code renders (wide_render): one record, or a list (D23).
   A table and a CSV file are always a list of RECORD_ROWS[0] records or more, and so is a JSON or XML file that is not one
   object by nature (_is_list, ONE_OBJECT_DOCUMENTS). A list of persons (a record set) has one row for each person of a list
   or a register; its further rows are written like the first row (makers.Context.column: one format, one field label and
   one way of writing per column), and a cell whose person cannot have such a value stays empty. The rows of a list of one place
   (LOCAL_LISTS: the stops of a delivery round, the pupils of a class) have their home in one town. The rows of a document
   type about one household (rows "family") are one family with one home. A table or a CSV file about one person or one
   account (rows "one": a statement, a bill, a password export) lists the items of that person (ITEM_COLUMNS, _fill_items):
   each row another value of the item types; the other values of the person stand above the table (the writer writes them),
   or in a CSV file in every row. Every list also holds 2 to 4 columns that are not personal data, of the kind of the file
   (PLAIN_COLUMNS: a status, a count, a code): code fills them, they are no values of the sheet. The block gives the place of
   each of their cells (Block.plain, lead item C15), so that the writer side can mark them as strings without a label.
   The fields of a record stand in the order of a real record, not in the order of making (D22; _field_places): the name,
   the birth data, the identity numbers, the address, the contact data, the facts of the person, the facts of the document;
   a document about a case names its reference first, and a record of a program its account number. The date of the
   document and the signature stand outside the record of the person (_in_block). A form or a key-value file without a block
   lists its values for the writer in the same order (_written_order).
   A share of the field layouts gets a block too. Each block value is also a SheetValue with block=<key>. The other values
   are written by the writer; on a layout of running text, of speech or of messages a written value has no form label as its
   cue (D24; sheet). The layouts of WRITTEN_CELL_LAYOUTS get no block: their document types are message formats with a syntax
   of their own (HL7, MT103, vCard, EPC QR). Every value of a CSV sheet stands in its block, and a CSV sheet has no look-alike
   beside it. The sheet saves its date style (WideSheet.date_style; D25): the writer side tells it to the writer.
7. Variations and length. The sheet lists the "sheet" variations that its values show (SHOWN_BY_TYPE and _shown), and
   draws "writer" and "post" variations that fit a class of the sheet: most sheets none or one. A file of a fixed syntax
   (SYNTAX_FILES) has no writer variation: a machine writes it. Two groups of writer variations have a
   share of the plan (decision D40): the bare values (BARE_VARIATIONS, BARE_SHARE: a number that its shape shows, alone on a sheet
   that the sampler builds around it, or in a table without a header; no class of numbers gets more than a half of the built
   sheets) and the document numbers in the place of their
   name (IN_PLACE_VARIATION, IN_PLACE_SHARE: _targets draws such sheets, and their numbers have no cue; a free-shape number of
   another country keeps its cue: KEEPS_ITS_CUE; a document about a payment card takes no such number: _is_about_a_card). A document
   with SQL literals holds no value with an apostrophe (SQL_LITERAL_DOCUMENTS). A table of the writer
   and the post transforms that break a line or put signs around a value are drawn only for layouts of running text; a
   data file (json, xml, csv, config) gets only zero_width_or_homoglyph, which wide_post keeps valid. Only a document
   type that is long by nature (taxonomy.LONG_DOCUMENT_TYPES) asks for 800 words and more; a message format and a printed
   card or slip ask for less than 100 (WORDS "record").

Sheet variations that the sampler cannot ask for today (NOT_HONOURED): the makers choose the form of a value from the
country and the layout, and makers.Context has no field that asks for a spoken, spelled, obfuscated, cut or encoded form. An e-mail
address in words is a format that the makers give on the layouts of speech and of letters: a sheet with one shows spelled_out_email.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import functools
import hashlib
import itertools
import json
import math
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import NamedTuple

from . import makers, taxonomy, train_sheets, wide_render
from .makers import Context, Made, Person, Unfit, common, contact, government, pooled, registry_finance
from .wide_types import Block, Piece, PlainCell, SheetPerson, SheetValue, WideSheet, placeholder, read_sheets, write_sheets

makers.load_all()

ROOT = Path(__file__).resolve().parents[3]
WRITERS = (("claude-haiku-5-5", 0.6), ("claude-sonnet-5-5", 0.4))
DATE_START, DATE_DAYS = datetime.date(2022, 1, 1), 1760  # the date of a document: 2022-01-01 to 2026-10-26
# Decision D40, E1 (event dates): in the sets before build round 5 every date with a year before 1980 was a birth date (475 of 475), so a
# model could read the year as the sign of a birth. OLD_DATE_SHARE of the sheets of a document type that can be old (can_be_old) get a
# date between OLD_DATE_FIRST and OLD_DATE_LAST. Such a document type is running text or a form of a domain whose papers are kept
# for decades; a chat, a log, a data file and every document of a technical domain are of today. A sheet with an old date holds no
# value of a class of MODERN_CLASSES (no e-mail address in a letter of 1978), so a document type that always holds one is never old;
# nor is one that always holds a machine-readable zone (MODERN_TYPES: the zone of a passport is of the 1980s, the one of a visa is
# later; review of gate G3: 20 of 70 drafts of a visa page with a date of long ago were usable, against 275 of 490 of today), the
# two document types of case law, whose citations hold an ECLI code, and the mandate of a SEPA direct debit (NEVER_OLD).
OLD_DATE_SHARE = 0.15
OLD_DATE_FIRST, OLD_DATE_LAST = datetime.date(1970, 1, 1), datetime.date(2015, 12, 31)
OLD_LAYOUTS = frozenset({"letter", "prose", "ocr_scan", "pdf_text", "form"})
OLD_DOMAINS = frozenset({"legal", "public_admin", "health", "banking", "tax", "insurance", "real_estate", "education", "military", "police", "immigration", "hr",
                         "family", "media", "community", "investment", "company_registry", "nonprofit", "payroll", "utilities", "research"})
MODERN_CLASSES = frozenset({"EMAIL", "URL", "PROFILE_URL", "USERNAME", "ONLINE_ID", "IP_ADDRESS", "DEVICE_ID", "HOSTNAME", "PASSWORD", "API_KEY_TOKEN", "PRIVATE_KEY",
                            "CRYPTO_WALLET", "GEO_COORDINATES", "CARD_SECURITY_CODE", "BIOMETRIC_ID"})
MODERN_TYPES = frozenset({"mrz_passport_td3", "mrz_id_card_td1", "mrz_td2_or_visa"})
NEVER_OLD = frozenset({"legal_case_law_opinion", "legal_citation_rows", "banking_sepa_mandate"})
if not MODERN_TYPES <= set(taxonomy.ENTITY) or not NEVER_OLD <= set(taxonomy.DOCUMENT):
    raise ValueError("MODERN_TYPES or NEVER_OLD names an entity type or a document type that the taxonomy does not have")
# Values of a later time than the date of a sheet (lead item of gate G3: a sheet dated 1972 held amounts in euros; review of
# wave 3: an IBAN, a mobile number and a long access code on sheets of the 1970s; on drafts with a date of long ago 182 of 371
# amounts in euros stood before 1990). A sheet takes no value before the first year in which a paper could hold it
# (first_year, _Draft._first_year):
# - FIRST_YEARS: entity type -> that year, for the numbers of a scheme that started after OLD_DATE_FIRST. The years are from
#   memory, each on the late side (decision D43: no source was opened): a year that is too late costs a few values on old
#   sheets, a year that is too early lets a number stand before its scheme. A type of MODERN_TYPES and a class of
#   MODERN_CLASSES stand on no sheet with a date of long ago.
# - An amount that names the euro (EURO): from EURO_YEAR on, the year of its notes and coins.
# - An account number in the form of an IBAN (IBAN_SHAPE): from IBAN_YEAR on (from memory: the IBAN is a standard of 1997, and
#   banks print it on statements since the rules for payments in euros of 2001 to 2003).
# - A phone number of a type with a format for mobile numbers (MOBILE_TYPES): before MOBILE_YEAR only in a format for a
#   landline (LANDLINE_FORMAT); the format "international" gives mobile numbers too.
# Pilot 5 (19 of 51 old sheets held a later thing, each from the sheet; on drafts with a date of long ago 130 of 1,180 held one
# of the things below). Their years are not from memory: each is from a dated source that the lead's check of that pilot names
# (results/logs/wide_r2_6k/lead_g4/pilot5_lead_verify.json, result "old-sheets-years"; so are the four years of pilot 5 in
# FIRST_YEARS). A scheme that started inside a year gets that year: the rule compares years, not days.
# - FORMAT_YEARS: entity type -> the start of a format of its maker (Made.format) -> the first year of that format. The other
#   formats of the type stay; the date of long ago of a sheet is not before the earliest format of a type whose formats all
#   have a year (first_old_year). LOINC: 1994 (Regenstrief). The Portuguese plate AA-00-AA: first issued on 3 March 2020, the
#   form before it from 25 May 2005 (IMT). The Colombian PPT: Decreto 216 of 1 March 2021, art. 10 (Cancillería).
# - CUE_YEARS: entity type -> a word -> the first year of a cue or a text with that word (the A-number is old, the authority
#   USCIS is of 1 March 2003: uscis.gov).
# - An amount that names the real of Brazil (REAL): from REAL_YEAR on (the real is of 1 July 1994: Agência Brasil).
# - LAW_BOUND_TYPES: the name of a public body and the terms of five lists that follow the law of today (legal capacity, care
#   directive, benefit, immigration status, gender identity) stand on no sheet before LAW_BOUND_YEAR. That is a yes or no per
#   type, with no year for each name or term: 7 of the 19 cases were single values of these lists.
# The maker is asked again for such a value (KIND_TRIES): a British account also has the form of a sort code with an account
# number. The makers know one currency per country, so a sheet of a country of the euro holds no amount before EURO_YEAR; the
# types of EURO_TYPES are the amounts that the makers write with the currency, and the types of IBAN_TYPES the accounts that
# they write only as an IBAN. The date of long ago of a sheet is not before the values that its document type always holds
# in the country (first_old_year): a French payslip is of 2002 or later, a German bank statement of 2003 or later. Without
# that rule 137 of 1,252 drafts with a date of long ago were dropped (65 before the rule of the later time), the payslips,
# tax papers and statements of the countries of the euro.
FIRST_YEARS = {
    "us_itin": 1996, "mx_curp": 1996, "gb_nhs_number": 1996, "genotype_or_rsid": 2000, "gene_variant_hgvs": 2000, "ehic_card_number": 2004,
    "it_tessera_sanitaria": 2004, "be_eid_card_number": 2004, "at_bpk": 2005, "tachograph_driver_card_number": 2006, "pt_cartao_cidadao_number": 2007,
    "us_npi": 2007, "ch_ahv": 2008, "de_steuer_id": 2008, "gb_brp_share_code": 2008, "access_code_long": 2010, "au_ihi": 2010, "au_hpi_i": 2010,
    "ch_versichertenkarte": 2010, "br_cnj_case_number": 2010, "ch_uid": 2011, "orcid_id": 2012, "au_usi": 2015, "eprescription_access_code": 2016,
    "us_medicare_mbi": 2018, "instant_payment_alias": 2020, "vaccination_certificate_identifier": 2021,
    # review of package sampler-2, read on old sheets: an Aadhaar number on a form of 1995, an RPPS number on a note of 1991 (the
    # older ADELI number is lost with it), a voter card of the INE on a record of 1976, a pharmacogenetic type in 1986
    "in_aadhaar": 2010, "fr_rpps_adeli": 2010, "mx_ine_voter_card": 2014, "pharmacogenetic_or_hla_type": 2005,
    # pilot 5: the card of the Brazilian migration law of 2017 (Lei 13.445; issued from 2018: folder of the justice ministry), the
    # Australian register of health practitioners (1 July 2010: Senate committee report), the chip number of ISO 11784 (2nd
    # edition of August 1996: WSAVA overview), the 9 digits of every Portuguese number (31 October 1999: ANACOM, by Wikipedia)
    "br_rnm": 2018, "au_ahpra": 2010, "animal_microchip_number": 1996, "phone_pt": 1999,
}
FORMAT_YEARS = {"lab_or_billing_code": {"LOINC": 1994}, "plate_pt": {"since 2020": 2020, "2005-2020": 2005}, "co_cedula_extranjeria": {"PPT": 2021}}
CUE_YEARS = {"us_immigration_number": {"USCIS": 2003}}
LAW_BOUND_TYPES = frozenset({"public_body_name", "legal_capacity_status", "care_directive_or_donor_status", "benefit_received", "immigration_status",
                             "gender_identity"})
LAW_BOUND_YEAR = 1990
EURO, EURO_YEAR, MONEY_CLASSES = re.compile(r"€|\bEUR\b|\beuros?\b", re.IGNORECASE), 2002, frozenset({"INCOME", "AMOUNT"})
REAL, REAL_YEAR = re.compile(r"R\$|\bBRL\b|\breais\b", re.IGNORECASE), 1994
CURRENCY_YEARS = {"EUR": (EURO, EURO_YEAR), "BRL": (REAL, REAL_YEAR)}  # the code of a currency (CURRENCIES) -> how an amount names it, its first year
IBAN_SHAPE, IBAN_YEAR, ACCOUNT_CLASS = re.compile(r"[A-Za-z]{2}\d{2}(?: ?[A-Za-z\d]){11,30}"), 2003, "BANK_ACCOUNT"
EURO_TYPES = frozenset({"salary_or_income", "balance_or_debt", "tax_or_asset_fact"})
IBAN_TYPES = frozenset({"bank_account_ie", "bank_account_fr", "bank_account_be", "bank_account_ch", "bank_account_es", "bank_account_de", "bank_account_at",
                        "bank_account_it", "bank_account_pt", "iban_other_country"})
MOBILE_YEAR, LANDLINE_FORMAT = 1995, "landline"
MOBILE_TYPES = frozenset(entity_type.id for entity_type in taxonomy.entity_types_of("PHONE")
                         if any("mobile" in taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_type.id)))
if not set(FIRST_YEARS) | EURO_TYPES | IBAN_TYPES <= set(taxonomy.ENTITY) or not all(OLD_DATE_FIRST.year < year < DATE_START.year for year in FIRST_YEARS.values()):
    raise ValueError("FIRST_YEARS, EURO_TYPES or IBAN_TYPES names an entity type that the taxonomy does not have, or a year outside the dates of the sheets")
if not set(CUE_YEARS) | LAW_BOUND_TYPES <= set(taxonomy.ENTITY) or LAW_BOUND_TYPES & set(FIRST_YEARS):
    raise ValueError("CUE_YEARS or LAW_BOUND_TYPES names an entity type that the taxonomy does not have, or a type of FIRST_YEARS")
for _type_id, _starts in FORMAT_YEARS.items():
    if not all(any(taxonomy.description_of(form).startswith(start) for form in taxonomy.verified_formats(_type_id)) for start in _starts):
        raise ValueError(f"FORMAT_YEARS: {_type_id} has no verified format that starts with one of {sorted(_starts)}")
# What the topic of a sheet with a date of long ago tells the writer (the sheet of 1972 said "generated electronically"). A sheet
# before OLD_EXAMPLE_BEFORE also gets an example with its own year (review of package sampler-2: the example "a text of 1972" stood
# on every such sheet, also on one of 1995 or 2012, where a computer writes a document and a text names a web site).
OLD_NOTE = " The document is of {year}: every thing, wording and technology in it is of that year or earlier"
OLD_EXAMPLE = " (a text of {year} names no e-mail, no web site and no euro, and no computer wrote it)"
OLD_EXAMPLE_BEFORE = 1990
# No person of a sheet is born before the oldest person of a sheet of today (99 years before DATE_START): the makers give numbers by
# the year of birth from tables that start there (a scan of all makers on old dates: a Venezuelan identity number had no row for a
# birth of 1905). So a sheet with a date of long ago has persons up to the age that this birth allows (48 years in 1970, 93 in
# 2015), and a document type whose main person is older than that at a date is not that old (a guardianship order for a person of
# 70 years or more: from 1993 on).
OLDEST_BIRTH = datetime.date(DATE_START.year - 100, 1, 1)
DOCUMENT_TYPE_CAP = 4.0  # no document type gets more sheets than this many times the mean of its language
# A document type with a floor (taxonomy.DOCUMENT_FLOORS: a share of the sheets of a language; decision D40) is drawn first while it is
# under its floor (_targets), and its cap is FLOOR_CAP times its floor when that is more than the cap of every type. A set of
# FLOOR_CHECK_SIZE sheets per language or more must reach FLOOR_REACHED of each floor (build_sheets). A floor type whose drafts were
# dropped FLOOR_TRIES times in a country since its last sheet there (Quota.dropped_in_a_row) is no longer drawn first there: the makers
# cannot fill it in that country (the same count takes a document type out of the draw of a bare number and of a written form).
# A sheet for which no target of the floor type could start a draft counts as one dropped draft (_targets).
# The count starts again with each sheet: counted over the whole run, every type with some dropped
# drafts ran dry in a long plan (review of gate G3: 17 Spanish sheets of citation rows in 5,000, floor 50; the 20th draft was
# dropped after 1,800 sheets).
FLOOR_CAP, FLOOR_REACHED, FLOOR_CHECK_SIZE, FLOOR_TRIES = 1.2, 0.5, 1000, 20
DOCUMENT_FIRST_SHARE = 0.2  # of the sheets: the document type is drawn first, the least used ones first

# The kinds of sheets without a value of a class that is masked by default, and their shares. A sheet is "named" (persons with names) or
# of one of these kinds; a document type with no_person gives the kind "no_person".
PLAIN_KINDS = (("unnamed", 0.4), ("bare", 0.6))
UNNAMED_FACTS = 3  # a form, a table or a data file about a person by role lists at least this many facts about a person that are not masked
# The forms, tables and files about a person that are anonymous by nature: only they give a sheet with a person by role and no name. In
# pilot 2 an enrolment form, a marriage certificate and a payroll register stood without a name: a name field that stays empty, or the
# role in it ("Patient: the expectant mother"). The other forms, tables and files without a masked value are those without a person.
ANONYMOUS_DOCUMENTS = frozenset({"hr_diversity_form"})
# Of the values of a class: the most that one entity type gets, when the class has other served types in the language: a half in a class
# of two types (the types take turns), TOP_TYPE_SHARE in a larger class. TOP_TYPE_SLACK lets a class take its first value.
TOP_TYPE_SHARE, TOP_TYPE_SLACK = 0.45, 0.6
# Entity types that are rare in real documents: the most that each gets of the values of its class. A class with one other type gives that
# type no limit. The full number is 85% or more of the card values (track data stands only in leaks of card terminals), a gender identity
# term about 10%, a PO box about 5% of the addresses (the lead's decision D10; it was 40.7%); a value that a sheet needs can go over the
# share by a few values. The generic professional licence is the number of a nurse or a pilot in most countries: since the number of a
# profession follows the role of its person (makers.Context.role), almost no document type has a person who holds one, and as a common
# type it would hold up its class (the other types wait for it: 2 values of PROFESSIONAL_LICENCE in 3,000 Italian sheets).
# The number of a civil record reads like a case number ("G 2459/2002") and is the one entity type that label space v2 moved into a
# class that the legacy policy masks (decision D34.3): it keeps about its rate of label space v1 (93 spans in 21,595 documents).
# The number of a donor or transplant register and the number of a disability card are small types of HEALTH_ID (wave 3): few
# documents hold one, and the donor number is the only health number on the list of an advance directive (39 of 40 drafts held it).
RARE_TYPE_SHARE = {"card_track_data": 0.15, "gender_identity": 0.08, "po_box": 0.05, "professional_licence_generic": 0.1, "civil_registry_record_number": 0.05,
                   "donor_or_transplant_registry_number": 0.02, "disability_card_number": 0.02}
RARE_TYPE_CLASSES = frozenset(taxonomy.ENTITY[type_id].label_class for type_id in RARE_TYPE_SHARE)
# The generic numbers of another country (decision D43: a cue and a free shape) fill a class where a country has no number of its own.
# The most that such a type gets of the values of its class in a language: the share of the countries of the language without a
# national type of the class, GENERIC_TYPE_SHARE at least and TOP_TYPE_SHARE at most (type_shares). Review of build round 5: the
# generic type gave 30% of the social security numbers in English and 27% in German, where every country has its own number. In
# a language without a national type of its class (the social security number in Italian) it has no share of its own.
# A national type is a type of some countries (EntityType.countries). A type of every country is none: the number of a visa is no
# residence permit of a country (review of gate G3: with the visa number as a national type the generic permit number had a tenth
# in German and Italian, and 8 of 9 and 6 of 7 RESIDENCE_PERMIT values of 3,600 sheets were visa numbers).
# The share of a language lets the generic number stand in every country of the language. So in a language with a country without
# a national type it also stood beside the national number of the other countries (3,600 sheets: 8 of 22 social security numbers
# of Mexican sheets, 4 of 10 permit numbers of Portuguese sheets). Lead decision at gate G2: the share GENERIC_TYPE_SHARE holds
# where a national type exists. One rule for the four types (Quota.crowds_out): on the sheets of a country that serves a
# national type of the class the generic number gets GENERIC_TYPE_SHARE of the values of the class, also when a sheet asks for
# it; in a country without one it fills the class.
GENERIC_TYPES = ("tax_id_other_country", "social_security_number_other_country", "residence_permit_other_country", "health_id_other_country")
GENERIC_TYPE_SHARE = 0.1
GENERIC_CLASSES = frozenset(taxonomy.ENTITY[type_id].label_class for type_id in GENERIC_TYPES)
LAYOUT_FLOOR = 0.017  # of the sheets of a language: the least that each layout gets
# The age of a person in years: (youngest, oldest). The main person of a document has the age of the role: MAIN_AGES for a document type, else
# AGES_BY_DOMAIN, else ADULT. In the domains of MIXED_AGE_DOMAINS a patient is a child or a baby in 15% of the sheets, as in train_v0.
ADULT, WORKING, OTHER_ADULT, CHILD, BABY = (18, 79), (18, 66), (22, 68), (2, 17), (0, 1)  # an older main person comes with a role (a pensioner, a resident of a care home)
MIXED_AGES = ((ADULT, 0.85), (CHILD, 0.12), (BABY, 0.03))
# Decision D40, E1: YOUNG_BIRTH_SHARE of the birth dates of a plan hold a year from YOUNG_BIRTH_YEAR on (1 of 46 in a plan of 300 sheets
# before). While the plan is under the share, the main person of a sheet with names that can be about a child (can_be_young) has
# the age YOUNG: born from YOUNG_BIRTH_YEAR on at every recent date of a document, and the sheet holds the birth date
# (_Draft.holds_birth_date). No document type gets more than MOST_YOUNG_SHARE of its sheets about a child born from that year on
# (Quota.takes_young; the children that the ages of the health domain give count too). Review of package sampler-2: the steer
# took only the sheets that were sure to hold a birth date, and three document types always hold one; in 4 plans of 30,000 a
# child was the main person of 298 of 339 FHIR bundles and of 364 of 492 intake forms, so the document type told the age. YOUNG_DOCUMENTS
# are the document types whose main person can be a child under 12: a patient, the person to be insured, the holder of a passport, an
# identity card or a visa, a passenger, the new member of a sports club. Review of gate G3: with every document of nine domains
# whose role names no job, a voters' register held six voters born in 2014 to 2016, and a child called an insurer about a claim. No
# list of several persons is here (every row of a record set has the age of the main person), and no role that acts for itself
# (a voter, an applicant for a home, a policyholder, a donor, a person who writes or calls).
YOUNG, YOUNG_BIRTH_YEAR, YOUNG_BIRTH_SHARE, MOST_YOUNG_SHARE = (0, 11), 2010, 0.10, 0.4
YOUNG_DOCUMENTS = frozenset({
    "health_discharge_summary", "health_discharge_summary_pdf_text", "health_referral_letter", "health_radiology_report", "health_lab_report",
    "health_intake_form", "health_operative_report", "health_hl7_message", "health_fhir_bundle", "health_dictated_letter", "health_genetic_report",
    "health_scanned_note", "health_vaccination_record", "health_dental_treatment_plan", "health_pathology_report", "insurance_health_declaration",
    "public_id_application", "public_residence_certificate", "immigration_passport_scan", "immigration_id_card_scan", "immigration_visa_page_scan",
    "immigration_visa_application", "immigration_arrival_card", "travel_pnr_dump", "travel_rail_ticket", "travel_insurance_certificate",
    "travel_transport_pass_application", "community_sports_club_form",
})
if DATE_START.year - YOUNG[1] - 1 < YOUNG_BIRTH_YEAR:
    raise ValueError("a person of the age YOUNG must be born from YOUNG_BIRTH_YEAR on at every date of a document")
PERSON_TRIES = len(MIXED_AGES)  # the main persons that the sampler tries for the target value of a sheet
# Entity type that only a person with a home in a small part of the country holds -> how many times the sampler tries its persons
# for such a target (_sheet). The Northern Irish health number: 12 of the 216 places of the British pool lie there, so 3 persons gave
# 1 value in 600 English sheets (the target of 29 sheets, 98 persons, 1 with a home there; review of gate G3).
RARE_HOME_TYPES = {"gb_hc_number": 30}
if not set(RARE_HOME_TYPES) <= set(makers.MAKERS):
    raise ValueError("RARE_HOME_TYPES names an entity type without a maker")
MIXED_AGE_DOMAINS = frozenset({"health"})
AGES_BY_DOMAIN = {
    **dict.fromkeys(("hr", "recruitment", "payroll", "workplace", "company_registry", "compliance", "software", "devops", "security", "it_helpdesk", "llm_ops",
                     "adtech", "marketing"), WORKING),
    "military": (18, 58), "gaming": (14, 45), "social": (16, 70), "crypto": (18, 65), "immigration": (18, 65), "research": (18, 80),
}
# Document type -> the youngest and the oldest age of its main person, when the role of the scene (taxonomy.SCENE) says it: a pupil, a
# pensioner, a person in custody, the deceased of an obituary. The other main persons have the age of the domain (AGES_BY_DOMAIN).
MAIN_AGES = {
    "education_enrolment_form": (5, 17), "education_transcript": (15, 27), "education_class_roster": (6, 17), "education_note_to_parents": (6, 16),
    "education_special_needs_plan": (5, 17), "education_university_application": (17, 24), "education_student_loan_application": (18, 29),
    "education_exam_results": (15, 25), "education_disciplinary_report": (10, 18), "education_absence_note": (6, 17), "education_diploma_scan": (18, 60),
    "education_lms_export": (16, 30), "education_trip_consent_form": (6, 17), "education_parents_chat": (28, 55), "education_syllabus": (28, 65),
    "education_childcare_pickup_list": (1, 6), "education_lecture_captions": (28, 68), "health_maternity_record": (18, 44), "health_care_plan": (68, 99),
    "health_advance_directive": (40, 95), "health_sick_note": (18, 66), "health_disability_assessment": (18, 80), "health_autopsy_report": (30, 95),
    "health_therapy_note": (16, 80), "health_history_questionnaire": (18, 85), "health_patient_portal_message": (18, 85), "health_public_leaflet": (18, 95), "health_video_consultation_captions": (18, 85),
    "public_birth_certificate": (0, 17), "public_marriage_certificate": (20, 75), "public_death_certificate": (40, 99), "public_pension_statement": (62, 95),
    "public_library_loan_record": (8, 85), "public_council_minutes": (25, 75), "family_birth_announcement": (0, 0), "family_babysitter_sheet": (1, 10),
    "family_vet_record": (18, 85), "nonprofit_safeguarding_report": (3, 17), "nonprofit_volunteer_application": (16, 75), "gaming_parental_consent": (30, 55),
    "social_obituary": (55, 98), "social_dating_profile": (18, 65), "police_booking_sheet": (18, 65), "police_custody_record": (18, 65),
    "police_probation_report": (18, 60), "police_prison_visit_list": (18, 75), "police_firearm_licence_application": (21, 75), "police_traffic_fine": (18, 85),
    "police_ambulance_run_report": (5, 95), "police_missing_person_notice": (6, 90), "legal_guardianship_order": (70, 95), "legal_will": (45, 92),
    "legal_criminal_record_extract": (18, 75), "legal_psychiatric_expert_report": (18, 70), "legal_penal_order": (18, 70), "legal_power_of_attorney": (30, 90),
    "military_conscription_notice": (18, 27), "military_veteran_benefit_claim": (30, 90), "investment_pension_fund_statement": (25, 66),
    "community_match_sheet": (16, 40), "research_case_report_form": (18, 80), "research_abstract": (24, 70), "research_author_block": (24, 70),
    "company_visitor_log": (18, 70), "legal_inheritance_certificate": (50, 98), "family_funeral_order_form": (55, 98), "media_sports_report": (17, 38),
    "legal_citation_rows": (40, 70),
}
if not YOUNG_DOCUMENTS <= set(taxonomy.DOCUMENT) - set(MAIN_AGES) or not all(
        any(taxonomy.ENTITY[type_id].label_class == "DATE_OF_BIRTH" for type_id in taxonomy.DOCUMENT[document_id].entity_types) for document_id in YOUNG_DOCUMENTS):
    raise ValueError("YOUNG_DOCUMENTS names a document type that the taxonomy does not have, that has an age of its own (MAIN_AGES) or that lists no birth date")
# Classes and entity types of adult life: a person under MINOR_AGE holds no value of them (a job, an income, a card, a vehicle, a conviction).
# The makers have age rules of their own (makers.Unfit); this rule is wider.
MINOR_AGE = 16
ADULT_LIFE_CLASSES = frozenset({"PROFESSIONAL_LICENCE", "DRIVING_LICENCE_NUMBER", "COMPANY_ID", "OCCUPATION", "INCOME", "MARITAL_STATUS", "POLITICAL_OR_UNION",
                                "PAYMENT_CARD", "CRYPTO_WALLET", "VEHICLE_ID", "PROPERTY_ID", "CRIMINAL_RECORD"})
ADULT_LIFE_TYPES = frozenset({"employment_status", "security_clearance_or_military_status", "payment_default_status", "family_composition", "email_address_work",
                              "phone_extension", "tax_or_asset_fact", "balance_or_debt", "date_of_employment", "credit_score", "degree_or_qualification"})
# Classes of the values that a further person of a document has: who they are and how to reach them. Every other fact is about the main person.
OTHER_PERSON_CLASSES = frozenset({"PERSON_NAME", "EMAIL", "PHONE", "USERNAME", "PROFESSIONAL_LICENCE"})
# On a form, a table or a file a further person has a name and a way to reach them; a field like "Military service" is about the main person.
OTHER_PERSON_FIELD_CLASSES = frozenset({"PERSON_NAME", "EMAIL", "PHONE"})
# Values of another country (a phone, an address, an account): one person can have one; a column of them in a list of local persons is not real.
FOREIGN_TYPES = frozenset(taxonomy.ONE_OF_GROUPS["foreign"])
ONE_ORGANISATION_DOMAINS = common.ONE_ORGANISATION_DOMAINS  # the name of an organisation is no column of a list of persons of these domains
# Values of the person who serves the main person (the doctor, the clerk, the adviser, the officer): in the domains where the main person is a
# client, a patient or a citizen, such a value belongs to that helper, never to the main person (the NPI is the number of the doctor).
HELPER_CLASSES = frozenset({"PROFESSIONAL_LICENCE"})
HELPER_TYPES = frozenset({"email_address_work", "phone_extension", "staff_badge_number", "fax_number"})
CLIENT_DOMAINS = frozenset({
    "health", "pharmacy", "banking", "payments", "crypto", "investment", "insurance", "tax", "legal", "police", "public_admin", "immigration", "education",
    "real_estate", "utilities", "telecom", "travel", "logistics", "automotive", "retail", "support", "gambling", "nonprofit", "family", "social", "gaming",
    "smart_home", "research",
})
# Document type -> (a further role of its scene, the entity types that belong to the person of that role). The charge, the weight and the
# ethnic origin on a police report describe the suspect, never the victim who reports the offence (pilot 3: "Victim details ... Charge:
# robbery with violence"; the lead's decision D21).
ROLE_TYPES = {
    "police_incident_report": ("the suspect", ("offence_or_charge", "height_or_weight", "ethnic_origin")),
    "nonprofit_safeguarding_report": ("the alleged person", ("offence_or_charge",)),
    # the main person of the transcript of a hearing is the witness who is questioned: a measure of security or supervision is one of
    # the defendant (gate G3: such a measure as a value of the witness; the status of a protected witness stays with the witness)
    "legal_hearing_transcript": ("the defendant or the claimant", ("security_or_supervision_measure",)),
    # the account, the phone and the address abroad on a money transfer form are those of the receiver (read in round 4: the Dutch account as
    # the account of the sender in Oldenburg, and a receiver without a name)
    "investment_remittance_form": ("the receiver abroad (often a relative)", ("iban_other_country", "phone_other_country", "postal_address_other_country")),
    # the Wi-Fi and the door code of a rented flat are those of the host (sheet reading of round 4: the Wi-Fi key of the flat was made from
    # the surname of the guest; 3 of 4 such sheets of the plan held a key of the guest)
    "travel_host_guest_messages": ("the host", ("wifi_ssid", "wifi_key", "physical_access_code")),
    # the account of another country of a customer transfer is the account of the beneficiary: it stands under :59: with the name
    # of that person, and the account of the country under :50K: with the ordering customer (registry_finance.ROLE_TAGS; item C3
    # of gate G2: 12 of 25 accounts under :59: were accounts of the ordering customer, the one person of the sheet)
    "banking_swift_mt103": ("the beneficiary (field :59:)", ("iban_other_country",)),
}
for _document_id, (_role, _entity_ids) in ROLE_TYPES.items():
    if _role not in taxonomy.SCENE[_document_id].other_roles or not set(_entity_ids) <= set(taxonomy.DOCUMENT[_document_id].entity_types):
        raise ValueError(f"ROLE_TYPES: {_document_id} has no role {_role!r} or does not list {_entity_ids}")
# Document type -> the types of its further role (ROLE_TYPES) that every sheet of it holds: a customer transfer names its
# beneficiary with the account. Document type -> the types without a person that its sheet does not take: the field of the
# beneficiary holds one party, the person of that role, so no company stands under :59: beside that person. Review of package
# sampler-2, 380 drafts of an MT103: 148 held a person and a company under :59:, 54 no account there, 16 nothing (the writer
# would invent a beneficiary without a label).
ROLE_MUST_HOLD = {"banking_swift_mt103": ("iban_other_country",)}
ONE_PARTY_FIELDS = {"banking_swift_mt103": frozenset({"company_name"})}
if not all(set(type_ids) <= set(ROLE_TYPES[document_id][1]) for document_id, type_ids in ROLE_MUST_HOLD.items()) or not all(
        type_ids <= set(taxonomy.DOCUMENT[document_id].entity_types) and document_id in ROLE_MUST_HOLD for document_id, type_ids in ONE_PARTY_FIELDS.items()):
    raise ValueError("ROLE_MUST_HOLD names a type that is no type of the further role of its document type, or ONE_PARTY_FIELDS a type that its document type does not list")
NO_OWNER = -1  # the owner of a value whose person cannot stand on the sheet: the value is not taken
# Classes whose value names an organisation, not a person: the number of the employer on a payslip is not a number of the employee.
ORGANISATION_CLASSES = frozenset({"COMPANY_ID"})
# The mailbox of a role (info@, no-reply@) is the mailbox of an organisation: no person of the sheet owns it (read in round 4: the
# no-reply mailbox of a hotel as a value of the guest).
ORGANISATION_VALUES = frozenset({"email_role_mailbox"})
# Entity type -> the types of which the same record holds one beside it: the expiry date and the security code of a card stand beside
# the card (read in round 4: a column "expires" in a chat log without a card). The sheet takes the first of them that fits, else not the type.
# The branch code of a bank is cut from the account of the person (its maker raises Unfit without one): the account is put on the sheet
# also when its type is over its share of the class. In Italian the one national account type is always over its share (the bank
# files with a floor fill the class with the IBAN of another country), so the branch code was never made: 0 values in 3,600 sheets.
# The code of a bank (BIC) is made for the bank of an account of the person too. Without the entry a sheet took the account first in
# SOURCE_SHARE of the cases only, and the message of a customer transfer, which always holds the code, lost 47% of its drafts (132
# of 280; gate G3). Since the account of another country of that message belongs to the beneficiary (ROLE_TYPES), the code stands
# beside the account of the ordering customer.
# LOOSE_NEEDS: the types whose maker also works without such a value. The code of a bank is also the code of a bank that the sheet
# names: the need binds only a sheet that can hold one of the accounts (_Draft.types). A table of rates and the registration form and
# the ledger file of a company list the code and no account (review of package sampler-2: with the need on every document type
# none of their sheets held the code, 105, 46 and 97 of 120 complete drafts before, and the ledger file lost 4 drafts in 10).
NEEDS = {"card_expiry_date": ("payment_card_number", "card_last_digits"), "card_security_code": ("payment_card_number",),
         "bank_branch_code": makers.AFTER["bank_branch_code"], "bic_swift": makers.AFTER["bic_swift"]}
LOOSE_NEEDS = frozenset({"bic_swift"})
# Nobody says coordinates or a map link in a call: a transcript and subtitles hold no position (read in round 4: "@44.4507,11.3084,12z" in a
# roadside call).
SPOKEN_LAYOUTS = frozenset({"transcript", "subtitle"})
# A person of this age has an employment status of a retired person or none (read in round 4: care leave from work at 76).
RETIREMENT_AGE = 70
# A main person whose role is a job has the age of a working person (read in round 4: a cashier of 77).
WORKER_ROLE = re.compile(r"\b(?:cashier|employee|engineer|developer|officer|agent|clerk|nurse|teacher|worker|driver|manager|administrator|analyst|"
                         r"technician|lecturer|journalist|recruiter|adviser|consultant|operator|staff member)\b")
PERSON_COUNTS = ((1, 2, 3), (55, 30, 15))
# A person by role only, without a name on the sheet, is a person that the text speaks about. A person who signs, who is addressed or who
# fills a name field has a name (the lead's decision D16; in pilot 2 the writer put the role where a name must stand: "Signed: the midwife
# on duty"). So only a sheet on a layout without a signature, a salutation and a name field gets one more person without a name.
ROLE_ONLY_LAYOUTS = frozenset({"prose", "chat", "transcript", "subtitle", "prompt"})
ROLE_ONLY_SHARE = 0.1  # of the named sheets on these layouts: one more person who has no name on the sheet
# A role of a scene (taxonomy.SCENE) whose person signs, writes, issues or receives the document, or applies for something: such a person
# has a name on the sheet and is never the person without a name (the lead's decisions D16 and D27).
ACTING_ROLE = re.compile(r"\bsigns?\b|who (?:writes|wrote|issues|certif\w+|reports|records|applies|fills|receives|gets|is addressed)|applicant|addressee|sender")
SIGNER_ROLE = re.compile(r"\bsigns?\b|who (?:writes|issues|certif\w+|reports)")
# A letter, a report, a certificate, a bill and minutes (the lead's decision D27): a document type on the layout "letter", and a document
# type for a reader (no file of a program, no short text) whose id says one of these words. Its sheet holds a full name for the main person, a name for the person of the scene who signs
# (on a layout that is no block of cells) and the name of an organisation: the issuer. In pilot 3 a reader found a signer or a main
# person without a name, or a letter head without a company, in 13 of 100 documents.
SIGNED_DOCUMENT = re.compile(r"(?:^|_)(?:letter|report|certificate|bill|invoice|minutes|notice|decision|statement)(?:_|$)")
DOUBLE_SURNAME_SHARE = 0.45  # Spanish and Portuguese, as in train_v0
# A table and a CSV file always hold several rows (the lead's decision D23; in pilot 3 a reader found a table or a data file with one
# record, or a box of field and value in place of the rows, in 9 of 100 documents). The rows are persons, the members of a household or,
# in a document type about one person or one account (rows "one"), the items of that person (ITEM_COLUMNS). A JSON or XML file is a list
# too (an export, a log, a feed), but for the document types that are one object by nature: the types with rows "one" (a webhook, one
# customer record) and ONE_OBJECT_DOCUMENTS, whose scene is one call, one alert or one event.
LIST_LAYOUTS = frozenset({"table", "csv"})
ONE_OBJECT_DOCUMENTS = frozenset({"software_api_payload", "software_xml_message", "security_siem_alert", "adtech_analytics_event", "adtech_bid_request",
                                  "llm_trace_record"})
RECORD_ROWS, MAX_ROWS = (3, 8), 12
RECORD_COLUMNS = (5, 9)  # the columns of a list of persons, with the columns that are not personal data
# The fewest columns of a list: a table of one column is no table. In a list of persons they are columns with a label class (the document
# type lists one type more: a cell can stay empty); in a list without a person and in the item rows of one person the columns that are
# not personal data count too (a stock list with a supplier, a quantity and a bin).
LEAST_COLUMNS = 3
ITEM_COLUMN_COUNT = (1, 3)  # the columns with a label class in the item rows of a document type about one person
ITEM_HEAD_VALUES = (3, 7)  # the values of the person that stand above such a table (the writer writes them)
CONSTANT_COLUMNS = 2  # in a CSV file of the items of one person: the most columns that say the same in every row (the meter, the account)
ITEM_TRIES = 4  # the values that the sampler makes for a cell of an item row, until one differs from the rows above
ROW_TRIES = 4  # the persons that the sampler tries for a row of a list of persons, until the name of one fits the name column
PLAIN_COLUMN_COUNT = (2, 4)  # the columns of a list that are not personal data (PLAIN_COLUMNS, with the fields of ITEM_FIELDS)
OWN_SURNAME_SHARE = 0.25  # of the families: the second adult has another surname than the first
# The rows of a household: a first adult of this age, a second adult at most PARTNER_YEARS older or younger, then children who are
# under 18 and at least PARENT_YEARS younger than both adults.
PARENT, PARTNER_YEARS, PARENT_YEARS = (30, 57), 6, 20
# Lists of the persons of one place: the stops of one delivery round, the voters of one district, the pupils of one class, the customers
# of one pharmacy, the members of one club. Every row has its home in the town of the first row (sheet reading of round 4: the 8 stops of
# one driver on one day lay in Guadeloupe, Haute-Savoie, Côtes-d'Armor and five more départements). LOCAL_TRIES persons are tried for a row.
LOCAL_LISTS = frozenset({"logistics_route_sheet", "public_electoral_register", "education_class_roster", "pharmacy_patient_export", "community_membership_roll",
                         "community_petition_signature_list"})
LOCAL_TRIES = 5000
FIELD_BLOCK_SHARE = 0.5  # of the sheets on a field layout: code renders the fields as a block
BLOCK_MORE_VALUES = (2, 6)  # a block with one record holds this many more values: code writes them, so no copy can go wrong
MULTILINE_BLOCKS = frozenset({"csv", "json", "xml", "config"})  # layouts whose blocks can hold a value with a line break
# Cell layouts without a block: each of their document types is one message format (HL7, MT103, vCard, iCalendar, EPC QR, PAXLST).
# The writer knows that syntax; a block of wide_render would be a table or a query string inside it.
WRITTEN_CELL_LAYOUTS = frozenset({"fixed_width", "payload"})
BLOCK_LAYOUTS = makers.CELL_LAYOUTS - WRITTEN_CELL_LAYOUTS
# A "label: value" line stands where fields stand. A message format carries each value in its own syntax ("sesso: donna" is no line of a
# PAXLST message), and in running text, in speech and in a message nobody writes or says a form label (the lead's decision D24; pilot 3:
# "orientación: pansexual" in a pasted mail, "Snap: irene54" in a chat, 18 of 100 read documents). A maker gives a value such a line when
# it has no phrase and no syntax for it: on these layouts the sheet then takes another value. A value of these layouts that stands outside
# a block also has no form label as its cue: a class that shows only by its cue keeps the words of the label, for the sentence of the
# writer, and every other value has no cue (the name of the value says in words what it is).
SENTENCE_LAYOUTS = frozenset({"prose", "chat", "transcript", "subtitle", "prompt", "short_text"})
FIELD_LINE = re.compile(r" ?: ")  # what stands between the field label and the value
OWN_LABEL = re.compile(r"[^\W\d_][^:=\n]*:[ \t]*")  # what stands before the value in a text that brings its field label: "Status: " in "Status: single"
LABEL_HINT = re.compile(r"\s*\([^)]*\)")  # a bracket in a field label: the pattern of "Date of birth (DD/MM/YYYY)"; nobody says it in a sentence
# A program writes no date with the month in words of the document language ("6 luglio 2027" in a message format); "07/Aug/2025" and
# "14 MAR 1984" are machine forms.
WORDS_OF_A_DATE = re.compile(r"[^\W\d_A-Z]{3,}")
# The lines of a log and a payload name the host that wrote them. A sheet on these layouts takes one host name that its document type lists.
# Placed types whose value stands alone under the tag of a file of a fixed syntax (lead decision B16 of gate G2): the makers give the
# unit of an address in a line "label: value", a message format holds no such line (_is_out_of_place), and so no MT103 held a unit.
# The line of the tag is the carrier of the value (wide_write.under_its_tag: every copy of the whole text has the label), so only a
# type whose values are long and stand at no other place is here.
TAG_CARRIED = frozenset({"address_unit"})
HOST_LAYOUTS = frozenset({"log", "payload"})
HOST_TYPES = ("hostname_internal_server", "hostname_personal_device", "domain_name")
MAIN_SEX = {"health_maternity_record": "F", "smart_home_health_app_export": "F"}  # document type -> the sex of its main person, when the role says it
# The profile of a further person follows the role (the lead's decision D21; a reader found "a grandparent" of 24 years): (the words of
# the role, the sex that they say or "", the age). The age is a range of years, or the years between the person and the main person:
# (kind, youngest, oldest) with the kind "older" or "younger" than the main person, or "near" (at most that many years apart).
# A role that only a main person under 18 has beside them (MINOR_ONLY_ROLE: "a parent, when the patient is a child") is not dealt out
# beside an adult, and no role whose age is not a possible age of a person (ROLE_AGE_LIMITS). An advocate general is a jurist
# late in a career (review of wave 3: the one of an opinion was 32 to 37 years old).
ROLE_PROFILES = (
    (re.compile(r"\badvocate general\b"), "", (45, 70)),
    (re.compile(r"\bgrandparent\b(?!,)"), "", ("older", 42, 70)),
    (re.compile(r"^the mother\b(?! or)"), "F", ("older", 20, 42)),
    (re.compile(r"^the father\b(?! or)"), "M", ("older", 20, 45)),
    (re.compile(r"\b(?:mother|father|parent)\b"), "", ("older", 20, 45)),
    (re.compile(r"^(?:a|the|another) (?:dependent )?pupil\b|^a child of the class"), "", (6, 17)),
    (re.compile(r"^(?:a|the) (?:dependent )?child\b(?!ren)"), "", ("younger", 18, 45)),
    (re.compile(r"\bbrother\b|\bsister\b"), "", ("near", 0, 8)),
)
MINOR_ONLY_ROLE = re.compile(r"when the patient is a child|(?:of|for) a minor|of the vaccinated child")
ROLE_AGE_LIMITS = (1, 95)
# The key of a data format (full_name, firstName) is the label of a field in a data layout, not on a paper form or in a letter. One sheet
# writes all its field labels in one style (makers.Context.label_style): in words on every other layout, and on a data layout in the
# style that LABEL_STYLES draws (the weights of words, snake and camel). A program writes keys; a file that people fill has words.
KEY_LABEL_LAYOUTS = frozenset({"csv", "json", "xml", "payload", "fixed_width", "key_value", "config", "code", "log", "diff"})
PROGRAM_LAYOUTS = frozenset({"json", "xml", "payload", "config", "code"})
LABEL_STYLES = {True: (0.15, 0.5, 0.35), False: (0.6, 0.25, 0.15)}  # the layout is one of PROGRAM_LAYOUTS -> weights of makers.LABEL_STYLES
# A file of engineers in a country that does not speak English (a document type of a technical domain; code, a config file, a log and a
# diff of every domain; the dump of a tool): the share of the sheets that write their labels in words, which are form labels of the
# country. Real engineers do this, but rarely (the lead's answer A6 of build round 5: 154 of 406 such sheets did, 38%; the bound is
# 10%, with the meeting invites of a calendar tool, which always have labels in words: 3% to 4% of such sheets). The other sheets
# write keys, which are English there (D18). One sheet draws its label style once (_sheet): the drafts of every target that the
# sampler tries have it, so that a target whose labels have no key does not turn the sheet to labels in words.
LOCAL_WORDS_SHARE = 0.05
# A file of a fixed syntax (an MT103, an ISO 20022 file, a reservation dump, a calendar file) names a value by the tag or the code of the
# syntax (":20:", "EndToEndId", "SSR DOCS"), never by a form label in snake or camel case (the lead's decision D23; pilot 3: "dob:" and
# "numero_passaporto:" in a reservation dump, "meeting_id:" in a calendar file). The makers give the tag as the cue of a value
# (registry_finance.SYNTAX_TAGS) on a sheet whose label style leaves a cue as it stands: such a file always has the style "words".
SYNTAX_FILES = frozenset(registry_finance.SYNTAX_FILES)
# The keys of a file of a country that does not speak English: English in most program files (date_of_birth), else of the language of the
# country (fecha_nacimiento). One sheet takes one kind where the label list of a type holds both (makers.Context.english_keys). In the
# plan of round 3 the keys were made from form labels (clabeDe18Digitos, erzeugtesPasswort) in a half of the program files.
ENGLISH_KEYS_SHARE = {True: 0.75, False: 0.5}  # the layout is one of PROGRAM_LAYOUTS -> the share of the sheets with English keys
# A file that engineers write has English keys in every country: a document type of a technical domain, and code, a config file, a log and a
# diff of every domain (cle_api and jeton_jwt are no keys of a real file). One sheet has one key language (the lead's decision D18): a
# value whose key shows the other language is not taken (common.key_language).
ENGLISH_KEY_LAYOUTS = frozenset({"code", "config", "log", "diff"})
# Files that a tool prints, outside the technical domains: their labels are the English keys of the tool, never form labels of the country
# (sheet reading of round 4: "NOMBRE Y APELLIDOS" and "SITIO WEB" in the metadata dump of a photo).
TOOL_FILES = frozenset({"media_photo_metadata"})
# Words of a field label that speak of a person (where the person lives, was born, works): no label of a sheet without a person holds one.
PERSON_LABEL = re.compile(
    r"employ|empl[eo]|empreg|arbeitgeber|datore|r[eé]sid|domicil|wohn|naissance|nascita|nasciment|nacimiento|birth|geburt|herkunft|orig[ie]n|origem|"
    r"patient|pazient|pacient|titula|inhaber|holder|morada", re.IGNORECASE)
# A label with a word of birth stands under a birth date or a place of birth, and under another value (a country, a town) only in a
# document type that lists a birth date or a place of birth.
BIRTH_LABEL = re.compile(r"naissance|birth|geburt|nascita|nasciment|nacimiento|\bn[ée]e?s? |\bborn\b", re.IGNORECASE)
BIRTH_TYPES = frozenset({"date_of_birth_numeric", "date_of_birth_written", "date_of_birth_compact", "birth_year_or_partial_date", "place_of_birth"})
# Labelled values that a sheet aims at, by layout: (fewest, most). The fewest of a layout in MIN_SHEET_VALUES is its minimum.
VALUE_COUNTS = {"short_text": (1, 3), "form": (8, 14), "key_value": (6, 10), "config": (3, 8), "table": (8, 16), "csv": (8, 16), "json": (6, 14),
                "xml": (6, 14), "fixed_width": (6, 10), "payload": (3, 10)}
PROSE_VALUE_COUNT = (2, 8)  # train_v0: up to 8
GREEDY_SHARE = 0.75  # of the fill values: the most open type that the document type lists; the others are drawn at random from the same list
BACKGROUND_COUNTS = ((0, 1, 2), (35, 45, 20))  # the types of taxonomy.BACKGROUND in the list of the document type that a sheet draws first: 0 to 2
STRUCTURED_LAYOUTS = makers.FIELD_LAYOUTS | makers.CELL_LAYOUTS  # forms, tables, data files and message formats
SOURCE_SHARE = 0.7  # a value that reads another value (makers.AFTER): how often that value is put on the sheet first
# The contact data of an organisation is made from the name of the organisation on the sheet: that name is always made first.
ORGANISATION_TYPES = frozenset(common.ORGANISATION_TYPES)
# On a form, a table or a file one record names a person whole or in parts: "Full name" beside "Surname" and "First name" says it twice.
WHOLE_NAMES = frozenset({"person_full_name", "person_name_listed_form", "person_name_machine_syntax"})
NAME_PARTS = frozenset({"person_given_name", "person_family_name", "person_middle_name"})
FULL_NAME_TYPES = frozenset({"person_full_name", "person_signature_block"})  # each writes the full name of the person: a sheet that must hold one holds it with the other
# On a form, a table or a file one record gives a place once: the whole address in one field, or its parts in fields of their own, the
# street line with the postal code and the town. "Residential address: The Bungalow, Upper Leeson Street, Thurles, E41 TDEW" beside "Town
# or city: Thurles" and "County: Tipperary" says it twice, and "Street: Zürichstrasse 93" alone is half an address (reading of round 3).
WHOLE_ADDRESSES = frozenset({"postal_address_full", "address_structured_syntax"})
POSTAL_CODES = tuple(entity_type.id for entity_type in taxonomy.entity_types_of("POSTAL_CODE"))
ADDRESS_PARTS = frozenset({"city", "district_or_county", "region_or_state", "region_or_country_code_in_address_field", *POSTAL_CODES})
STREET_LINES = frozenset({"street_address_line", "address_unit"})
# The most values of one family of classes for one person (taxonomy.family); DEFAULT_MAX_PER_FAMILY for the other families. A family is a
# class of label space v1: the eight health classes share one limit, like the three classes of identity numbers and the two of dates.
MAX_PER_FAMILY = {taxonomy.family("HEALTH_CONDITION"): 5, "DATE_OF_BIRTH": 1}
# Sensitive facts that stand apart: the facts about substance use and mental health (two classes of label space v2) and four types
# of sexual and reproductive health and of gender-affirming care. They stand on few document types (a therapy note lists 11 of the
# 13 types), so the fill piled them up on one person in sets that real notes rarely hold (item C8 of gate G2; review of build
# round 5: 51 of 57 persons with gender-affirming care also had a fact of substance use or mental health; 3,600 sheets before the
# cap: 67 of 200 persons with such a fact held 3 to 5 of them). One person holds MOST_APART_FACTS such types at most
# (_Draft._piles_up); the limit of the family (MAX_PER_FAMILY) and of the special categories (D21) stay.
APART_CLASSES = frozenset({"SUBSTANCE_USE", "MENTAL_HEALTH"})
APART_TYPES = frozenset({"sti_or_hiv_status", "abortion_or_miscarriage", "contraception_or_fertility_treatment", "gender_affirming_care"})
MOST_APART_FACTS = 2
if not APART_CLASSES <= set(taxonomy.CLASS) or not APART_TYPES <= set(taxonomy.ENTITY):
    raise ValueError("APART_CLASSES or APART_TYPES names a class or an entity type that the taxonomy does not have")
# Document type -> (the fewest, the most) citations of court decisions on its sheet (decision D40, J1 to J6: an opinion or a judgment of
# a higher court cites 4 to 10 earlier decisions). Each citation is a value of its own; together they count once among the values of
# their class (MAX_PER_FAMILY), so the opinion still holds its own case number. Every other sheet holds one citation at most, like
# every type. A citation is tried CITATION_TRIES times: one with the name of a person does not fit a sheet without persons.
# The rows that were cut from such a text always hold one footnote row (review of package sampler-2: a sheet of the rows with
# names held a citation in 27% of the drafts, so the row that cites a case by the name of a person was on 17 of 1,200 sheets).
CITATION_TYPE, CITATION_TRIES = "case_citation", 6
CITATION_COUNTS = {"legal_case_law_opinion": (4, 10), "legal_citation_rows": (1, 1)}
# Document type -> (the role of its scene whose person the heading names by the surname in capitals, the share of its sheets with such a
# heading). In "OPINION OF ADVOCATE GENERAL WAHL" the surname is PERSON_NAME (decision D40, J5) and the job noun of the title is
# OCCUPATION (final step, item 6: lead decision E3 of 2026-11-28, which replaces D40 J5 for the title of a heading; pilot 5b labelled
# the title before a name in about one third of the places).
# The value is the title in capitals (HEADING_TITLES: language -> the title of a man, of a woman) and the surname, in the format
# HEADING_FORMAT of person_family_name. Its pieces: the job noun of the title as a value of HEADING_TITLE_TYPE (the title without the
# form of address at its end, HEADING_ADDRESSES: "AVOCAT GÉNÉRAL" of "AVOCAT GÉNÉRAL MME"; the German genitive as it is written),
# and the surname. The title is the carrier: a short surname has its label only there. The title piece is a label and nothing
# more: the plan and the writer variations do not read it (_is_heading_title).
# The title has the form that stands after the article in the heading of an opinion of the Court of Justice (the titles of the
# opinions on https://curia.europa.eu/jcms/jcms/p1_4535939/de, .../p1_236060/fr, .../P_150408/es, .../p1_4937802/es,
# .../p1_4262572/it, .../p1_5165899/pt, read on 2026-11-27): "Schlussanträge des Generalanwalts ...", "der Generalanwältin ...";
# "Conclusions de l'avocat général M. ...", "Mme ..." (the title stays masculine); "Conclusiones del Abogado General Sr. ...",
# "de la Abogada General Sra. ..."; "Conclusioni dell'avvocato generale ..." for a man and a woman; "Conclusões do
# advogado-geral ...", "da advogada-geral ...". Review of wave 3: every language had the nominative title alone
# ("GENERALANWALT", "AVOCATE GÉNÉRALE"). The texts name the person by an initial or the given name and the surname; the sheet
# gives the surname alone (decision D40, J5).
HEADING_NAMES = {
    "legal_case_law_opinion": ("the advocate general who delivers the opinion, or the judge who writes the judgment: the surname stands in capitals in the heading", 1.0),
    "legal_citation_rows": ("the advocate general or the judge that the heading of the text names", 0.5),
}
HEADING_TYPE, HEADING_FORMAT, HEADING_TITLE_TYPE = "person_family_name", "upper case", "occupation_or_job_title"
HEADING_ADDRESSES = ("M.", "MME", "SR.", "SRA.")
HEADING_TITLES = {"en": ("ADVOCATE GENERAL", "ADVOCATE GENERAL"), "fr": ("AVOCAT GÉNÉRAL M.", "AVOCAT GÉNÉRAL MME"), "es": ("ABOGADO GENERAL SR.", "ABOGADA GENERAL SRA."),
                  "de": ("GENERALANWALTS", "GENERALANWÄLTIN"), "it": ("AVVOCATO GENERALE", "AVVOCATO GENERALE"), "pt": ("ADVOGADO-GERAL", "ADVOGADA-GERAL")}


def _title_noun(title: str) -> str:
    """The job noun of a heading title (HEADING_TITLES): the title without the form of address at its end (HEADING_ADDRESSES)."""
    noun, _, last = title.rpartition(" ")
    return noun if last in HEADING_ADDRESSES else title


def _is_heading_title(value: SheetValue, piece: Piece) -> bool:
    """True for the title piece of a heading name (_Draft._heading_name). It is a label of the heading and nothing more: one of a
    few fixed strings, which the writer copies with the surname. So the plan does not count it as a job title (_value_types), and
    it is no sensitive value of the sheet for a writer variation (_Draft._variations). Review of the final step: counted, the
    titles took the place of 4 in 10 job titles of the pool (315 to 191 pieces on 4 plans of 1,800 sheets; the type has
    TOP_TYPE_SHARE of its class), and 15 of 164 heading sheets asked the writer for a sensitive term that they did not hold."""
    return value.entity_type == HEADING_TYPE and piece.entity_type == HEADING_TITLE_TYPE


# Document type -> (the share of its sheets, what the topic of such a sheet tells the writer about the numbers of its paragraphs).
PARAGRAPH_NUMBERS = {"legal_case_law_opinion": (0.5, " Each paragraph starts with its number and 6 spaces.")}
for _document_id, (_role, _) in HEADING_NAMES.items():
    if _role not in (taxonomy.SCENE[_document_id].main_person, *taxonomy.SCENE[_document_id].other_roles):
        raise ValueError(f"HEADING_NAMES: {_document_id} has no role {_role!r} in its scene")
if HEADING_FORMAT not in {taxonomy.description_of(form) for form in taxonomy.verified_formats(HEADING_TYPE)} or not set(CITATION_COUNTS) | set(PARAGRAPH_NUMBERS) <= set(taxonomy.DOCUMENT):
    raise ValueError("HEADING_FORMAT is no format of the surname, or CITATION_COUNTS or PARAGRAPH_NUMBERS names a document type that the taxonomy does not have")
DEFAULT_MAX_PER_FAMILY = 3
# The short forms of a full name that a text may use: the given name and the surname alone, for INITIAL_FORM_SHARE also "G. Surname". Running
# text always has them (a letter says "Dear Mr. Kennedy": 9 of 97 rejects of pilot 2 were a short form that the sheet did not allow); a
# form, a table or a file in FORMS_SHARE of the full names.
FORMS_SHARE, INITIAL_FORM_SHARE = 0.7, 0.2
# A sheet holds one look-alike at most: a document that names a build number, a rating and a flight is no real document. The share of the
# sheets with a look-alike, by layout group; a CSV file has none outside its block (every value of a CSV sheet stands in the block).
# A form, a table or a file has little room for a string that belongs to no field: a third of them get one (in pilot 2 a blind reader
# found an odd sentence or field around the look-alike in 28% of the documents: "page 728" on a one-page form).
LOOKALIKE_SHARE = {"text": 0.7, "fields": 0.3}
# The weight of each kind of look-alike among the kinds that fit the sheet; a kind that the plan used often loses weight (Quota.lookalikes).
SAME_SHAPE_WEIGHT, SAMPLE_NUMBER_WEIGHT, ORDINARY_WORD_WEIGHT, SENSE_PHRASE_WEIGHT = 2.0, 0.3, 1.0, 0.5
ITEM_FIELDS_SHARE = 0.5  # of the blocks of a document type about goods: 1 or 2 fields that are not personal data (a quantity, an article number)
WORDS = {  # layout group -> (lengths, weights); the length is without the blocks. "long": a document type of taxonomy.LONG_DOCUMENT_TYPES
    "short": ((4, 8, 15, 25, 40), (1, 1, 1, 1, 1)),
    "prose": ((80, 120, 180, 260, 400, 550), (17, 17, 17, 17, 16, 16)),
    "long": ((400, 550, 800, 1200), (15, 25, 35, 25)),
    "lines": ((60, 100, 160, 240, 400), (1, 1, 1, 1, 1)),
    "block": ((30, 60, 100, 160), (2, 3, 3, 2)),
    # a message format (a query string, a POST body, an MT103, a QR payload) and a printed card or slip (a business card) are short by
    # nature: in pilot 3 such sheets asked 160 to 400 words from a shape of 30 to 50 words (4 of 7 "too short" rejects)
    "record": ((20, 30, 40, 60, 80), (1, 1, 1, 1, 1)),
}
WORDS_PER_VALUE = {"short": 5, "record": 4}  # a written value needs this many words, or one line; DEFAULT_WORDS_PER_VALUE in the other groups
DEFAULT_WORDS_PER_VALUE = 8
PROSE_LAYOUTS = frozenset({"prose", "letter", "email", "chat", "transcript", "ocr_scan", "prompt", "pdf_text", "subtitle", "markup"})
# The share of the sheets of a layout that hold a value of a class that is masked by default. The layout must not tell if a document holds
# personal data: running text 0.75, a form, a table or a data file 0.85 (fewer real ones are without personal data), the other layouts 0.80.
MASKED_SHARE = {layout: 0.75 if layout in PROSE_LAYOUTS or layout == "short_text" else 0.85 if layout in STRUCTURED_LAYOUTS - WRITTEN_CELL_LAYOUTS else 0.80
                for layout in taxonomy.LAYOUTS}
# The files of fixed-width records hold the messages of banks: 30% of their sheets hold no masked value (decision D40 B4). Such a sheet
# comes from a document type that lists no bank code, no account and no number of a company: the article master file of a retailer
# (lead decision B2; its columns are plain numbers of the file: MESSAGE_NUMBERS, _plain_numbers).
MASKED_SHARE["fixed_width"] = 0.70
# The share does not bind the bank messages with a floor (MT940, BAI2, MT103; lead decision B2 of gate G2): every one of them holds
# an account, and their floors give them about a half of the sheets of the layout. They stand outside the share (Quota.count_sheet):
# of the other files of fixed-width records 30% or more hold no masked value. Counted in the share, they held up every other
# document type of the layout until 3 of 10 sheets were plain (fix round of wave 3: 77 sheets of the layout in 3,600, from 127).
# The plain sheets come from the article master file, which has a floor of its own (taxonomy.DOCUMENT_FLOORS): the steer of their
# supply. So the share is a limit for the other files, not a target: in 3,600 sheets 30 article files stand beside 38 of them.
OUTSIDE_THE_SHARE = frozenset(document_id for document_id in taxonomy.DOCUMENT_FLOORS
                              if taxonomy.DOCUMENT[document_id].layout == "fixed_width" and taxonomy.DOCUMENT[document_id].domain == "banking")
# A form, a table or a file about persons is without a masked value only when it is anonymous by nature (ANONYMOUS_DOCUMENTS): the plain
# sheets of these layouts come from few document types. When all of them are at their cap, the layout goes on with named sheets up to
# MOST_MASKED_SHARE. WAITING_SHARE of the sheets draw the document type first among the plain document types of the layouts that wait
# for a plain sheet, so that such a layout is not held up until the plan draws one of them by chance.
MOST_MASKED_SHARE, WAITING_SHARE = 0.89, 0.12
SPEECH_LAYOUTS = frozenset({"transcript", "chat", "short_text", "subtitle", "prompt"})  # where a text from speech recognition fits
SHORT_WORDS = 60  # a shorter document gets one writer variation at most
VARIATION_COUNTS = {"writer": ((0, 1, 2), (60, 30, 10)), "post": ((0, 1, 2), (75, 20, 5))}
TABLE_LAYOUTS = frozenset({"letter", "email", "prompt", "markup", "pdf_text", "ocr_scan"})  # where a document may hold a small table that the writer writes
# Post transforms that break a line inside a value or put signs around it: only in running text. In a rendered block or in the
# lines of a file they break the syntax (a quote mark inside a quoted string becomes a part of the value).
TEXT_ONLY_VARIATIONS = frozenset({"split_over_lines", "typographic_noise"})
# Layouts whose lines are syntax outside the values too: a zero-width sign or a look-alike letter in a keyword, a header name or a log
# level gives a line that no program writes, and wide_post has no rule for what must stay as it is there. The same holds for a
# file of a fixed syntax on every layout (SYNTAX_FILES: the tag :50K: of a bank message; 40 of 139 such sheets of 3,600 carried
# zero_width_or_homoglyph).
SYNTAX_LINE_LAYOUTS = frozenset({"code", "payload", "log", "diff"})
LAYOUT_VARIATIONS = {"ocr_noise": "ocr_scan", "pdf_text_layer": "pdf_text"}  # a post variation that belongs to one layout
LAYOUT_VARIATION_SHARE = 0.6
RARE_VARIATIONS = ("far_from_cue",)  # few sheets can carry it: such a sheet gets it in half of the cases
# Bare numbers (decision D40 N1): a number that its shape shows (BARE_NUMBER_CLASSES: a card, an IBAN, a social security number, a
# codice fiscale, a DNI) alone on a line or in a cell without a header. The two variations together stand on BARE_SHARE of the sheets
# of a language (Quota.wants). A table without a header goes to a sheet whose writer writes a table with such a number, on half of
# the share at most. The bare value stands on a short text with 1 or 2 values, on a chat and on a prompt with 1 to 3 values, of which
# one is such a number; the sheet holds only values that their shape shows. While the plan is under the share the sampler builds
# such a sheet (_targets; _Draft.bare), and only such a sheet shows the bare value. Its number is of the class that the bare
# sheets of the plan hold least (Quota.bare_numbers): the card number alone gave 42 of 52 such sheets in the review of build round 5.
BARE_VARIATIONS = ("no_cue_bare_value", "table_without_header")
BARE_SHARE = 0.01
BARE_VALUES = {"short_text": 2, "chat": 3, "prompt": 3}  # layout -> the most labelled values of a sheet with a bare value
BARE_NUMBER_CLASSES = frozenset({"PAYMENT_CARD", "BANK_ACCOUNT", "NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER"})
BARE_CLASS_SHARE = 0.5  # of the sheets that the sampler builds around a bare number: the most that one class of numbers gets
# Three more rules of the steer (item N1 and C13 of gate G2; 3,600 sheets before: 60 of 91 sheets that the sampler started around a
# bare number came out without one, 57 of them Italian; 5 of 30 bare sheets held an identity number; 4 sheets had a table
# without a header, 0.11% of the plan). The bare number is the target of its sheet also when its type has its share of its class,
# like the type of a document under its floor (in Italian the one national account type is always over its share). An identity
# number of a state goes first (IDENTITY_NUMBER_CLASSES: decision D40 N1 names the social security number, the codice fiscale,
# the NIR and the DNI beside the card and the IBAN), then the class with the fewest bare sheets; BARE_CLASS_SHARE holds for
# every class. Only three document types of prompts list an identity number that its shape shows, and a prompt asks for a sheet
# with names about a quarter of the time (the masked share of its layout): a bare sheet is built on a layout that can take one
# more sheet with a masked value (Quota.takes_masked), and the sheets that follow restore the share. While the table without a header is under its half of the share, the sheet is built on a
# layout that can hold a table of the writer (TABLE_LAYOUTS: a prompt) with the most values of that layout, which a table
# needs (TABLE_VARIATION_VALUES).
# A document number in the place of its name (decision D40 N2): "send a copy of your L8065620". In running text a person writes the
# number of a card or of an identity document where the word that names it would stand (616 of 622 such spans of the openpii test set
# stand in a sentence). IN_PLACE_SHARE of the sheets of a language are such sheets: a sheet of running text with 1 to IN_PLACE_VALUES
# written values of IN_PLACE_CLASSES, each without a cue. While the plan is under the share, the next sheet is drawn among the document
# types of running text that list such a number (_targets), so that as many sheets again keep the naming word. IN_PLACE_NEGATIVE_SHARE
# of these sheets also hold the hard negative: a number of the same shape under a non-personal name ("Form no. L8065620"), else a
# reference number (REFERENCE_NUMBER), which has another label.
IN_PLACE_VARIATION = "value_in_place_of_its_name"
IN_PLACE_CLASSES = frozenset(taxonomy.VARIATION[IN_PLACE_VARIATION].applies_to)
IN_PLACE_SHARE, IN_PLACE_VALUES, IN_PLACE_NEGATIVE_SHARE = 0.04, 3, 0.5
# The written forms with a target per language (FORM_TARGETS; decision D40 N3, P2, P3; lead decision B4 of gate G2: the targets stay
# and the plan gets a steer). Without a steer a plan reached a sixth of them (3,600 sheets: 4 to 7 long access codes per language
# against 36, 4 to 11 phone extensions against 18, 0 to 2 e-mail addresses in words against 6): a type gets its values by its
# floor like every other type. While a form has fewer values than its share of the run, the next sheet that would take the most
# open entity type is drawn among the document types that list a type of the form (_targets, Quota.lacking_forms), and that type
# is its target also when it has its share of its class. An e-mail address in words is a format that the maker draws on the
# layouts of speech (three addresses in ten): the sampler tries EMAIL_TRIES times as many persons until the maker gives it.
EMAIL_FORM = "email_in_words"
FORM_TYPES = {"access_code_long": ("access_code_long",), "phone_extension": ("phone_extension",), EMAIL_FORM: ("email_address_personal", "email_address_work")}
EMAIL_TRIES = 4
if not all(set(type_ids) <= set(makers.MAKERS) for type_ids in FORM_TYPES.values()):
    raise ValueError("FORM_TYPES names an entity type without a maker")
# Types that keep their cue: a number of another country with a free shape (decision D43; the generic types and the one-of group
# "foreign") is told from a number without a label by its cue alone: two generic types have the same formats, and the same shape
# under another name on the same sheet has no label (review of build round 5: 52 of 527 such values). The Spanish and the Colombian
# driving licence are the string of the identity number: without its cue the number reads as that one.
KEEPS_ITS_CUE = frozenset({*GENERIC_TYPES, *taxonomy.ONE_OF_GROUPS["foreign"], "driving_licence_es", "driving_licence_co"})
# No number stands in the place of its name on a document type whose topic is a payment card (lead decision 15 of gate G3;
# _is_about_a_card): a call or a chat in which a customer gives card details says "card" right before the number ("Je vous écoute
# pour la carte."), so the number does not stand in the place of its name there (1 of 5 such sheets of the live smoke). Since item
# S6 of batch 5 the writer side keeps a document with a naming word before such a number: wide_write.named_in_place names the
# number and the variation is left out of meta["variations"].
CARD_CLASS = "PAYMENT_CARD"
# Document types whose values the writer puts into SQL literals: a query and the dumps of INSERT statements. A value with an
# apostrophe cannot be an exact copy and right SQL there (live smoke: 'Italo D''Agostino'; lead decision 15 of gate G3), so the
# sheet of such a document holds no person, no value and no look-alike with one (_person, _make, _item).
SQL_LITERAL_DOCUMENTS = frozenset({"software_sql_query_with_literals", "retail_sql_dump", "devops_database_dump"})
if CARD_CLASS not in IN_PLACE_CLASSES or not SQL_LITERAL_DOCUMENTS <= set(taxonomy.DOCUMENT) or any(
        taxonomy.DOCUMENT[document_id].layout != "code" for document_id in SQL_LITERAL_DOCUMENTS):
    raise ValueError("CARD_CLASS is no class of the numbers in the place of their name, or SQL_LITERAL_DOCUMENTS names a document type that is no code")
FAR_FROM_CUE_WORDS = 1000
TABLE_VARIATION_VALUES = 3  # written values that a table of the writer needs
REGISTERS = ("formal", "neutral", "casual", "hurried, with abbreviations")
# Who writes casually or in a hurry: a person in a message, a call or a prompt, and everyone in the documents of private life. The report of a
# clinic, the letter of an office and a scanned certificate are formal or neutral ("Hi there, sorry to be the bearer of a correction" is
# no genetic report).
LOOSE_REGISTER_LAYOUTS = frozenset({"chat", "short_text", "transcript", "subtitle", "prompt", "email"})
# Short texts that are rows of a printed text, not a message of a person: the register of that text, and nobody dictates them (review
# of gate G3: 13 of 26 sheets with rows of a court text had a casual or hurried register, one the variation of speech recognition).
PRINTED_ROWS = frozenset({"legal_citation_rows"})
if any(taxonomy.DOCUMENT[document_id].layout != "short_text" for document_id in PRINTED_ROWS):
    raise ValueError("PRINTED_ROWS names a document type that is no short text")
# So are the printed cards and slips of that layout (taxonomy.CARD_DOCUMENTS: the label of a pharmacy, the receipt of a card
# payment, a shipping label): a shop or a pharmacy prints them (pilot 5: 2 of 16 pharmacy labels were dictated speech or a pick-up
# message, 9 of 16 had a casual or hurried register).
PRINTED_CARDS = frozenset(document_id for document_id in taxonomy.CARD_DOCUMENTS if taxonomy.DOCUMENT[document_id].layout == "short_text")
PRIVATE_DOMAINS = frozenset({"family", "social", "community", "assistant", "gaming"})
# Layouts whose topic names a register. What the document says is the topic of its document type (taxonomy.SCENE). The sampler draws no
# situation apart from it (a thank-you, a first draft that was never sent): a certificate or a report cannot hold one.
REGISTER_LAYOUTS = frozenset({"prose", "letter", "email", "chat", "transcript", "short_text", "prompt", "markup", "ocr_scan", "pdf_text", "subtitle"})

PRIMARY_NAMES = {  # the name type that introduces a person -> weight
    "person_full_name": 6, "person_given_name": 2, "person_family_name": 1.5, "person_name_listed_form": 1, "person_name_machine_syntax": 1.5,
    "person_signature_block": 0.5, "person_initials": 0.5,
}
CASUAL_LAYOUTS = frozenset({"chat", "short_text"})  # persons are more often named by the given name alone
# Where the given name alone names a person: in a chat or a short text, in the documents of private life, and where people speak or write
# to each other outside an office (a support call, a mail to a colleague). A call-up notice, a discharge letter, a collection letter and
# the record of a court hearing name a person with the surname: there the given name stands only beside another name of the person
# (reading of round 3: "the conscript Miguel", "the judge Michela"). On a form, a table or a file the given name is one part of the name.
GIVEN_NAME_LAYOUTS = frozenset({"email", "prompt", "transcript", "subtitle"})
FORMAL_DOMAINS = frozenset({"legal", "police", "public_admin", "immigration", "military", "tax", "compliance", "company_registry", "banking", "investment",
                            "insurance", "payroll", "health", "pharmacy", "real_estate", "research"})
SURNAME_NAMES = ("person_full_name", "person_family_name", "person_name_listed_form", "person_signature_block")  # the names that tell the surname
# Context types that are a fact about one person: a sheet without a person does not hold them.
PERSONAL_CONTEXT = frozenset({
    "date_of_death", "date_of_care_event", "date_of_issue_or_expiry", "date_of_employment", "place_of_birth", "card_last_digits", "masked_account_or_id",
    "masked_email_or_name", "hostname_personal_device", "wifi_ssid",
})
# Names of organisations that are a sensitive fact in the data of a member (rule 5 of the sensitive classes: the sensitive class wins): on a
# form, a table or a file about persons the sheet takes the name of a party or a union only beside a membership of that person, and the
# maker then gives it the class POLITICAL_OR_UNION. In running text and in a document without a member the name stays ORGANIZATION.
MEMBER_FACT_NAMES = frozenset({"union_or_party_name"})
# "sheet" variation -> the entity types whose values show it.
SHOWN_BY_TYPE = {
    "value_in_url": frozenset({"email_in_url_or_header", "phone_in_uri_or_app_id", "url_with_person_identifier", "secret_url_token"}),
    "value_in_path_or_filename": frozenset({"home_directory_login"}),
    "machine_syntax": frozenset({"person_name_machine_syntax", "date_of_birth_compact", "address_structured_syntax"}),
    "foreign_format_in_text": frozenset({"identity_document_number_foreign", "passport_other_country", "phone_other_country", "postal_address_other_country",
                                         "iban_other_country", *government.ORIGIN_TYPES}),  # and the identity numbers of the countries of origin
    "split_address_fields": frozenset({"address_structured_syntax"}),
}
RESERVED_RANGE = re.compile(r"@example\.(?:org|com|net)\b|\b555[-. ]01\d\d\b|\b(?:192\.0\.2|198\.51\.100|203\.0\.113)\.\d|2001:db8:|00-00-5E-00-53|07700 ?900", re.IGNORECASE)
EMAIL_IN_WORDS = contact.IN_WORDS  # the format of an e-mail address that is said in words: the sheet shows the variation spelled_out_email
NOT_HONOURED = (
    "spoken_digits", "spoken_date", "spelling_alphabet", "obfuscated_contact", "truncated_value", "glued_to_word_characters",
    "encoded_value", "base64_wrapped", "accent_loss_or_transliteration", "separator_variants", "international_or_national_form", "date_format_variants",
)
# Writer variations that a sheet of this builder cannot carry: the writer would need 30 to 100 sheet values of one class.
WRITER_NOT_HONOURED = ("dense_list_one_type",)
SAME_SHAPE = re.compile(r"\d[\d ./-]{3,}\d")  # a cue value that is a plain number: a prefix of letters would show what it is
SAME_SHAPE_NAME = "number of the shape of a value of the sheet under a non-personal name"  # the key of this kind of look-alike in the plan
SAME_SHAPE_NOTE = " (not personal data; it has the shape of another value on purpose)"  # what the sheet adds to the neutral name of such a number
# A look-alike never has the shape of a date: a full date in digits gets the label DATE by its shape, and "Form no. 13.12.1960" read as a
# date of birth without a label (298 of 30,000 sheets copied a birth date or a card expiry).
DATE_CLASSES = frozenset({"DATE_OF_BIRTH", "DATE", "TIMESTAMP", "CARD_EXPIRY"})
OTHER_DATE_CLASSES = frozenset(taxonomy.FAMILIES["DATE"])  # a date that is no birth date and no card expiry: a day, a part of a date, a time stamp
DATE_SHAPE = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}|\d{1,2}[/-]\d{2,4}")
# A full date in digits, with its year in a group. One sheet writes every such date in one pattern (the lead's decision D13): the makers
# write the order, the separator and the width of day and month of makers.Context.date_style, and the sampler keeps the year at one
# width: a birth date "10/04/66" does not stand beside "27/02/2026". A value of another width is made again, DATE_TRIES times at most.
NUMERIC_DATE = re.compile(r"\d{1,2}[./-]\d{1,2}[./-](\d{2}|\d{4})|(\d{4})-\d{2}-\d{2}")
DATE_TRIES = 4
# A type whose maker draws the class of a part (the party of a citation: a person or an organisation) gives a value that a sheet
# without a named person cannot hold in about half of the cases. Such a value is made again, KIND_TRIES times at most (_Draft._make):
# with one try 30 to 41 of 100 plain drafts of a few rows of an opinion held no citation and were dropped.
KIND_TRIES = 10

TECHNICAL_DOMAINS = frozenset({"software", "devops", "security", "it_helpdesk", "adtech", "smart_home", "llm_ops"})


@functools.cache
def can_be_old(document_id: str) -> bool:
    """True if a document of the type can have a date of long ago (decision D40, E1): running text or a form (OLD_LAYOUTS) of a domain
    whose papers are kept (OLD_DOMAINS), that does not always hold a value of a later time than every old date (first_year:
    MODERN_CLASSES, MODERN_TYPES, a type of FIRST_YEARS of after OLD_DATE_LAST) and is none of NEVER_OLD."""
    document = taxonomy.DOCUMENT[document_id]
    always = (*taxonomy.MUST_HOLD.get(document_id, ()), *taxonomy.CORE_TYPES.get(document_id, ()))
    return (document.layout in OLD_LAYOUTS and document.domain in OLD_DOMAINS and document_id not in NEVER_OLD
            and not any(first_year(type_id) > OLD_DATE_LAST.year for type_id in always))


def first_year(type_id: str) -> int:
    """The first year in which a paper could hold a value of the entity type: the year of FIRST_YEARS; the first year of the sheets
    of today for a type or a class of today (MODERN_TYPES, MODERN_CLASSES); LAW_BOUND_YEAR for a name or a term that follows the
    law of today (LAW_BOUND_TYPES); 0 for every other type."""
    if type_id in MODERN_TYPES or taxonomy.ENTITY[type_id].label_class in MODERN_CLASSES:
        return DATE_START.year
    return LAW_BOUND_YEAR if type_id in LAW_BOUND_TYPES else FIRST_YEARS.get(type_id, 0)


def _earliest_format_year(type_id: str) -> int:
    """The first year of the earliest format of the entity type when each of its formats has a first year (FORMAT_YEARS: a plate of
    Portugal has no format before 2005); 0 for every other type."""
    years = [next((year for start, year in FORMAT_YEARS.get(type_id, {}).items() if taxonomy.description_of(form).startswith(start)), 0)
             for form in taxonomy.verified_formats(type_id)]
    return min(years, default=0)


@functools.cache
def first_old_year(document_id: str, country: str, lang: str) -> int:
    """The first year of a date of long ago of a sheet of the document type in the country: the latest first year of the values
    that such a sheet always holds (taxonomy.MUST_HOLD: each type that the country serves; taxonomy.CORE_TYPES: the earliest of
    them). The first year of a type in a country: first_year, the year of the currency for an amount in a country of the euro
    or of the real (EURO_TYPES, CURRENCIES, CURRENCY_YEARS), the year of the IBAN for an account that is written only as an IBAN
    (IBAN_TYPES), the year of the earliest format of a type whose formats all have a first year (_earliest_format_year)."""
    def year_of(type_id: str) -> int:
        currency_year = CURRENCY_YEARS[CURRENCIES[country]][1] if type_id in EURO_TYPES and CURRENCIES[country] in CURRENCY_YEARS else 0
        return max(first_year(type_id), currency_year, IBAN_YEAR if type_id in IBAN_TYPES else 0, _earliest_format_year(type_id))

    listed = _sheet_types(document_id, country, lang)
    core = [year_of(type_id) for type_id in taxonomy.CORE_TYPES.get(document_id, ()) if type_id in listed]
    years = [year_of(type_id) for type_id in taxonomy.MUST_HOLD.get(document_id, ()) if type_id in listed] + ([min(core)] if core else [])
    return max(years, default=0)


def document_date(rng: random.Random, document: taxonomy.DocumentType, ages: tuple[int, int], country: str, lang: str) -> datetime.date:
    """The date of a sheet of the document type in the country: a day of the last years, or for OLD_DATE_SHARE of the sheets of a
    type that can be old a day between OLD_DATE_FIRST and OLD_DATE_LAST on which a main person of the youngest of `ages` (in
    years) was born after OLDEST_BIRTH, and not before the values that the sheet always holds (first_old_year). A document type
    whose main person is too old for every such day has a date of the last years."""
    first = max(OLD_DATE_FIRST, OLDEST_BIRTH.replace(year=OLDEST_BIRTH.year + ages[0] + 1), datetime.date(max(first_old_year(document.id, country, lang), 1), 1, 1))
    if can_be_old(document.id) and first <= OLD_DATE_LAST and rng.random() < OLD_DATE_SHARE:
        return first + datetime.timedelta(days=rng.randrange((OLD_DATE_LAST - first).days + 1))
    return DATE_START + datetime.timedelta(days=rng.randrange(DATE_DAYS))


def old_note(year: int) -> str:
    """The sentence that the topic of a sheet with a date of long ago gives the writer (OLD_NOTE, OLD_EXAMPLE)."""
    return (OLD_NOTE + (OLD_EXAMPLE if year < OLD_EXAMPLE_BEFORE else "") + ".").format(year=year)


def can_be_young(document: taxonomy.DocumentType) -> bool:
    """True if the main person of a sheet of the document type can be a child under 12 (YOUNG): a document type of YOUNG_DOCUMENTS."""
    return document.id in YOUNG_DOCUMENTS


def check_document_floors(floors: dict[str, float]) -> None:
    """Raise ValueError for a table of document floors with a document type that the taxonomy does not have, or with a share that is
    no share of the sheets or that all together take more than a tenth of a plan."""
    unknown = sorted(set(floors) - set(taxonomy.DOCUMENT))
    if unknown or not all(0 < share < 1 for share in floors.values()) or sum(floors.values()) > 0.1:
        raise ValueError(f"taxonomy.DOCUMENT_FLOORS: unknown document types {unknown}, a floor that is no share, or floors of more than 10% of the sheets")


check_document_floors(taxonomy.DOCUMENT_FLOORS)
_unknown_documents = (set(MAIN_AGES) | set(MAIN_SEX) | ANONYMOUS_DOCUMENTS) - set(taxonomy.DOCUMENT)
if _unknown_documents:
    raise ValueError(f"MAIN_AGES, MAIN_SEX or ANONYMOUS_DOCUMENTS names a document type that the taxonomy does not have: {sorted(_unknown_documents)}")
_d43_types = {type_id for type_id, reason in taxonomy.SHAPE_ONLY_TYPES.items() if "D43" in reason and taxonomy.ENTITY[type_id].label_class in IN_PLACE_CLASSES}
if not KEEPS_ITS_CUE <= set(taxonomy.ENTITY) or not set(GENERIC_TYPES) <= set(taxonomy.SHAPE_ONLY_TYPES) or not _d43_types <= KEEPS_ITS_CUE:
    raise ValueError("KEEPS_ITS_CUE or GENERIC_TYPES names a type that the taxonomy does not have, or misses a free-shape type of decision D43")

# ---- look-alikes: strings of the shape of a personal value that have no label ----

HEX = "0123456789abcdef"
AIRLINES = ("LH", "AF", "BA", "IB", "AZ", "TP", "UA", "QF", "AC", "LX", "OS", "EI", "AM", "AR", "AV", "LA")
ISIN_COUNTRIES = ("US", "DE", "FR", "GB", "IT", "ES", "BR", "CH", "IE", "AU")
ADDRESS_WORDS = ("filled", "count", "soap", "table", "lamp", "chair", "pulse", "tile", "broom", "limit", "flock", "crisp", "glide", "torch", "amber", "index")
POD_NAMES = ("api", "worker", "web", "billing", "auth", "mailer", "search", "ingest")
USER_AGENTS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{a}.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:{a}.0) Gecko/20100101 Firefox/{a}.0", "curl/8.{b}.{c}", "python-requests/2.{a}.{c}", "okhttp/4.{b}.{c}",
)
# country -> the patterns of a free service number ('#' is a digit); PHONE does not hold these numbers
FREEPHONE = {
    "US": ("1-800-###-####", "(800) ###-####", "1.888.###.####", "800-###-####"), "CA": ("1-800-###-####", "1 (888) ###-####", "1-877-###-####"),
    "QC": ("1 800 ###-####", "1-888-###-####", "1 877 ###-####"), "GB": ("0800 ### ####", "0808 ### ####", "0800 ######"),
    "IE": ("1800 ### ###", "1800 ######", "1800-###-###"), "AU": ("1800 ### ###", "1800 ######", "1800-###-###"),
    "FR": ("0 800 ### ###", "0800 ## ## ##", "0 805 ### ###"), "BE": ("0800 ## ###", "0800/## ###", "0800 #####"),
    "CH_FR": ("0800 ### ###", "0800 ## ## ##", "0800 ######"), "CH_DE": ("0800 ### ###", "0800 ## ## ##", "0800 ######"),
    "ES": ("900 ### ###", "900 ## ## ##", "800 ### ###"), "MX": ("800 ### ####", "800-###-####", "800 ## ## ###"),
    "AR": ("0800-###-####", "0800 ### ####", "0800 ###-####"), "CO": ("01 8000 ### ###", "018000 ######", "01 8000 ## ## ##"),
    "DE": ("0800 #######", "0800 ### ####", "0800/#######"), "AT": ("0800 ### ###", "0800 ######", "0800 ## ## ##"),
    "IT": ("800 ### ###", "800-######", "800 ## ## ##"), "PT": ("800 ### ###", "800 ## ## ##", "800 ######"),
    "BR": ("0800 ### ####", "0800-###-####", "0800 ## ####"),
}
# Every pattern of FREEPHONE starts with a prefix that the country keeps for numbers that are free for the caller. The prefixes of shared-cost
# and local-rate numbers (AU 13 and 1300, CH 0848, AR 0810, AT 0810, PT 808) and the French short numbers are not in the table.
FREE_PREFIXES = {
    "US": ("800", "888", "877", "866", "855", "844", "833"), "CA": ("800", "888", "877", "866", "855", "844", "833"),
    "QC": ("800", "888", "877", "866", "855", "844", "833"), "GB": ("0800", "0808"), "IE": ("1800",), "AU": ("1800",), "FR": ("0800", "0805"), "BE": ("0800",),
    "CH_FR": ("0800",), "CH_DE": ("0800",), "ES": ("900", "800"), "MX": ("800",), "AR": ("0800",), "CO": ("018000",), "DE": ("0800",), "AT": ("0800",),
    "IT": ("800", "803"), "PT": ("800",), "BR": ("0800",),
}
# The cue of a free service number, by country: the writer copies it with the number, so the document says what the number is.
FREEPHONE_CUES = {
    "US": ("Toll-free", "Toll free"), "CA": ("Toll-free", "Toll free"), "GB": ("Freephone", "Free to call"), "IE": ("Freephone", "Freefone"),
    "AU": ("Free call", "Freecall"), "QC": ("Sans frais", "Numéro sans frais"), "FR": ("Numéro vert", "Appel gratuit"), "BE": ("Numéro gratuit", "Appel gratuit"),
    "CH_FR": ("Numéro gratuit", "Appel gratuit"), "ES": ("Teléfono gratuito", "Línea gratuita"), "MX": ("Lada sin costo", "Línea sin costo"),
    "AR": ("Línea gratuita", "Sin cargo"), "CO": ("Línea gratuita nacional", "Línea gratuita"), "DE": ("Kostenlose Hotline", "Gebührenfrei"),
    "AT": ("Kostenlose Hotline", "Gebührenfrei"), "CH_DE": ("Gratisnummer", "Kostenlose Hotline"), "IT": ("Numero verde",),
    "PT": ("Linha gratuita", "Chamada gratuita"), "BR": ("Ligação gratuita", "Discagem gratuita"),
}
for _country, _patterns in FREEPHONE.items():
    for _pattern in _patterns:
        _digits = "".join(char for char in _pattern if char.isdigit() or char == "#")
        if not _digits.removeprefix("1" if _country in ("US", "CA", "QC") else "").startswith(FREE_PREFIXES[_country]):
            raise ValueError(f"{_country}: the pattern {_pattern!r} has no prefix of a free number")
# country -> its emergency numbers and public short numbers (police, ambulance, medical advice, city services)
SHORT_NUMBERS = {
    "US": ("911", "988", "311"), "CA": ("911", "811"), "QC": ("911", "811"), "GB": ("999", "111", "101"), "IE": ("999", "112"), "AU": ("000", "112"),
    "FR": ("112", "15", "17", "18", "115"), "BE": ("112", "101"), "CH_FR": ("112", "117", "118", "144"), "CH_DE": ("112", "117", "118", "144"),
    "ES": ("112", "091", "061"), "MX": ("911",), "AR": ("911", "107", "100"), "CO": ("123",), "DE": ("112", "110", "116 117"),
    "AT": ("112", "133", "144", "122"), "IT": ("112", "113", "115", "118"), "PT": ("112",), "BR": ("190", "192", "193"),
}
# Written forms of the look-alikes that a document of any domain holds, by language: the writer copies the string, so each form is one that
# the language uses. {h} {m}: hours and minutes of a clock time; {u}: the hours of a duration (1 to 6); {t}: minutes in all; {n} {k}:
# numbers; {a} {d}: one digit; {s}: a whole mark of 1 to 5 and {w}: one of 1 to 4 (a rating is never above its scale); {ap}: am or pm;
# {o} {c}: the hours at which a shop or an office opens (6 to 10) and closes (16 to 22): half of the opening hours began before 6 o'clock.
DURATIONS = {
    "en": ("{u} h {m:02d} min", "{u}h{m:02d}", "{t} minutes", "{u} hours {m} minutes", "{u} hr {m} min", "{t} min"),
    "fr": ("{u} h {m:02d}", "{u}h{m:02d}", "{t} minutes", "{u} heures {m} minutes", "{u} h {m:02d} min", "{t} min"),
    "es": ("{u} h {m:02d} min", "{t} minutos", "{u} horas y {m} minutos", "{u}h{m:02d}", "{t} min"),
    "de": ("{u} Std. {m:02d} Min.", "{u}:{m:02d} Std.", "{t} Minuten", "{u} Stunden {m} Minuten", "{t} Min."),
    "it": ("{u} h {m:02d} min", "{t} minuti", "{u} ore e {m} minuti", "{u}h{m:02d}", "{t} min"),
    "pt": ("{u}h{m:02d}", "{t} minutos", "{u} horas e {m} minutos", "{u} h {m:02d} min", "{t} min"),
}
CLOCK_TIMES = {
    "en": ("{h:02d}:{q:02d}", "{a}:{q:02d} {ap}", "{a}.{q:02d}{ap}", "{h:02d}{q:02d} hrs"), "fr": ("{h:02d}:{q:02d}", "{h}h{q:02d}", "{h} h {q:02d}"),
    "es": ("{h:02d}:{q:02d}", "{h:02d}:{q:02d} h", "{h}.{q:02d} h"), "de": ("{h:02d}:{q:02d}", "{h:02d}:{q:02d} Uhr", "{h}.{q:02d} Uhr"),
    "it": ("{h:02d}:{q:02d}", "{h:02d}.{q:02d}", "ore {h:02d}:{q:02d}"), "pt": ("{h:02d}:{q:02d}", "{h}h{q:02d}", "{h:02d}h{q:02d}min"),
}
TIME_RANGES = {
    "en": ("{o}:00-{c}:00", "{o} am - {d} pm", "{o}:30 to {c}:00"), "fr": ("{o}h-{c}h", "{o}h30-{c}h", "de {o} h à {c} h"),
    "es": ("{o}:00-{c}:00", "de {o}:00 a {c}:00", "{o}.30-{c}.00 h"), "de": ("{o}-{c} Uhr", "{o}:00-{c}:00 Uhr", "von {o} bis {c} Uhr"),
    "it": ("{o}.00-{c}.00", "{o}:00-{c}:00", "dalle {o} alle {c}"), "pt": ("{o}h-{c}h", "das {o}h às {c}h", "{o}:00-{c}:00"),
}
QUANTITIES = {
    "en": ("{n}", "{n} pcs", "x{n}", "{n} units", "qty {n}"), "fr": ("{n}", "{n} pièces", "x{n}", "{n} unités", "qté {n}"),
    "es": ("{n}", "{n} uds.", "x{n}", "{n} unidades", "cant. {n}"), "de": ("{n}", "{n} Stk.", "x{n}", "{n} Stück", "{n} Einheiten"),
    "it": ("{n}", "{n} pz.", "x{n}", "{n} pezzi", "q.tà {n}"), "pt": ("{n}", "{n} un.", "x{n}", "{n} unidades", "qtd. {n}"),
}
PERCENTAGES = {
    "en": ("{k}%", "{k}.{d}%", "{k} percent", "{k} per cent"), "fr": ("{k} %", "{k},{d} %", "{k} pour cent"), "es": ("{k} %", "{k},{d} %", "{k} por ciento"),
    "de": ("{k} %", "{k},{d} %", "{k} Prozent"), "it": ("{k}%", "{k},{d}%", "{k} per cento"), "pt": ("{k}%", "{k},{d}%", "{k} por cento"),
}
MEASURES = {
    "en": ("{n} cm", "{n} mm", "{a}.{d} m", "{k} kg", "{k} x {n} cm", "{k} in"), "fr": ("{n} cm", "{n} mm", "{a},{d} m", "{k} kg", "{k} x {n} cm"),
    "es": ("{n} cm", "{n} mm", "{a},{d} m", "{k} kg", "{k} x {n} cm"), "de": ("{n} cm", "{n} mm", "{a},{d} m", "{k} kg", "{k} x {n} cm"),
    "it": ("{n} cm", "{n} mm", "{a},{d} m", "{k} kg", "{k} x {n} cm"), "pt": ("{n} cm", "{n} mm", "{a},{d} m", "{k} kg", "{k} x {n} cm"),
}
RATINGS = {
    "en": ("{s}/5", "{w}.{d}/5", "{k}/100", "{s} stars", "{s} out of 5"), "fr": ("{s}/5", "{w},{d}/5", "{k}/100", "{s} étoiles", "{s} sur 5"),
    "es": ("{s}/5", "{w},{d}/5", "{k}/100", "{s} estrellas", "{s} de 5"), "de": ("{s}/5", "{w},{d}/5", "{k}/100", "{s} Sterne", "{s} von 5"),
    "it": ("{s}/5", "{w},{d}/5", "{k}/100", "{s} stelle", "{s} su 5"), "pt": ("{s}/5", "{w},{d}/5", "{k}/100", "{s} estrelas", "{s} de 5"),
}
PAGE_REFERENCES = {
    "en": ("p. {p}", "page {p}", "section {a}.{d}", "§ {k}", "chapter {a}"), "fr": ("p. {p}", "page {p}", "section {a}.{d}", "art. {k}", "chapitre {a}"),
    "es": ("pág. {p}", "página {p}", "apartado {a}.{d}", "art. {k}", "capítulo {a}"), "de": ("S. {p}", "Seite {p}", "Abschnitt {a}.{d}", "§ {k}", "Kapitel {a}"),
    "it": ("pag. {p}", "pagina {p}", "sezione {a}.{d}", "art. {k}", "capitolo {a}"), "pt": ("pág. {p}", "página {p}", "ponto {a}.{d}", "art. {k}", "capítulo {a}"),
}
VERSIONS = dict.fromkeys(taxonomy.LANGUAGE_COUNTRIES, ("v{a}.{k}.{d}", "{a}.{k}.{d}", "{a}.{k}", "{a}.{k}.{d}-rc{d}", "v{a}.{k}"))
COST_CENTRE_MARKS = {"en": "CC-####", "fr": "CC %###", "es": "CC-####", "de": "KST %###", "it": "CdC %###", "pt": "CC %###"}  # the mark of a cost centre
# The marks of a batch of goods, as patterns of common.fill: the mark of the language of the document ("Ch.-B." stands only on German packs).
BATCH_MARKS = {
    "en": ("LOT @######", "L######", "@@####-##", "Batch @#####"), "fr": ("LOT @######", "L######", "@@####-##", "Lot n° ######"),
    "es": ("LOTE @######", "L######", "@@####-##", "Lote n.º ######"), "de": ("Ch.-B. ######", "L######", "@@####-##", "LOT @######"),
    "it": ("LOTTO @######", "L######", "@@####-##", "Lotto n. ######"), "pt": ("LOTE @######", "L######", "@@####-##", "Lote n.º ######"),
}


ROUND_MINUTES = (0, 0, 30, 30, 15, 45, 10, 20, 40, 50)  # the minutes of a time that a text names: the full and the half hour most often


def _written(forms: dict[str, tuple[str, ...]]) -> Callable[[random.Random, str], str]:
    """A maker of a look-alike with several written forms by language: one form, filled with numbers that fit every form."""
    def make(rng: random.Random, lang: str) -> str:
        # A text names a time and a duration in round numbers and cites a page of a document of some tens of pages (pilot 3: "a las 21.08 h",
        # "6 horas y 34 minutos", "página 603"). q: the minutes of a clock time; m: of a duration; t: a duration in minutes; p: a page.
        return rng.choice(forms[lang]).format(h=rng.randint(13, 21), q=rng.choice(ROUND_MINUTES), m=rng.choice(ROUND_MINUTES[2:]), u=rng.randint(1, 6),
                                              t=5 * rng.randint(3, 48), n=rng.randint(12, 950), p=rng.randint(2, 48), k=rng.randint(11, 99), a=rng.randint(2, 9),
                                              d=rng.randint(1, 9), s=rng.randint(1, 5), w=rng.randint(1, 4), ap=rng.choice(("am", "pm")), o=rng.randint(6, 10),
                                              c=rng.randint(16, 22))
    return make


def _filled(*patterns: str) -> Callable[[random.Random, str], str]:
    """A maker of a code in one of several patterns of common.fill, the same in every language."""
    return lambda rng, lang: common.fill(rng, rng.choice(patterns))


def _hex(length: int) -> Callable[[random.Random, str], str]:
    return lambda rng, lang: common.token(rng, HEX, length)


def _ean13(rng: random.Random) -> str:
    digits = common.random_digits(rng, 12)
    return digits + str(-common.weighted(digits, (1, 3) * 6) % 10)


def _isin(rng: random.Random) -> str:
    """An ISIN: country, 9 digits and the Luhn digit over the number with each letter as two digits (A = 10)."""
    body = rng.choice(ISIN_COUNTRIES) + common.random_digits(rng, 9)
    return body + common.luhn_digit("".join(str(int(char, 36)) for char in body))


def passes_card_check(text: str) -> bool:
    """True if a detector of card numbers takes the string: 13 to 19 digits, with spaces or hyphens between them at most, and a right
    Luhn digit. No number without a label that this module makes from random digits is such a string."""
    digits = re.sub(r"[ -]", "", text)
    return digits.isdigit() and 13 <= len(digits) <= 19 and common.luhn_digit(digits[:-1]) == digits[-1]


def _no_card(make: Callable[[random.Random], str]) -> Callable[[random.Random, str], str]:
    """A maker of a number that never passes the card check: a number that does is made again."""
    def checked(rng: random.Random, lang: str) -> str:
        while passes_card_check(number := make(rng)):
            pass
        return number
    return checked


def _nine_digits(rng: random.Random, lang: str) -> str:
    """The number of a batch, a lot or a form in 9 digits, plain or in the groups 3-3-3: the shape of a long access code, of a social security
    number without hyphens and of a bank routing number. Never in the groups 3-2-4 (the form of a social security number, which its
    shape shows), and never with the check sum of a US routing number (3-7-1 weights)."""
    while not common.weighted(digits := common.fill(rng, "%########"), (3, 7, 1) * 3) % 10:
        pass
    return rng.choice(("{}{}{}", "{}{}{}", "{} {} {}", "{}-{}-{}", "{}.{}.{}")).format(digits[:3], digits[3:6], digits[6:])


CONTAINER_VALUES = [value for value in range(10, 39) if value % 11]  # ISO 6346: the value of each letter from A to Z (no multiple of 11)


def _container(rng: random.Random, lang: str) -> str:
    """A container number (ISO 6346): three letters of the owner, the category U, six digits and the check digit (the values of the
    eleven characters times 1, 2, 4, ... 512, modulo 11, modulo 10). The published example CSQU3054383 passes."""
    body = common.fill(rng, "@@@U######")
    values = [CONTAINER_VALUES[ord(char) - ord("A")] if char.isalpha() else int(char) for char in body]
    check = sum(value << place for place, value in enumerate(values)) % 11 % 10
    return rng.choice(("{}{}{}", "{} {} {}", "{} {}-{}")).format(body[:4], body[4:], check)


def _sscc(rng: random.Random) -> str:
    """The serial shipping container code of a logistic unit (GS1): 17 digits and the GS1 check digit (weights 3 and 1 from the right),
    plain, after the application identifier (00) or with it in front."""
    body = common.random_digits(rng, 17)
    return rng.choice(("{}", "(00) {}", "(00){}", "00{}")).format(body + str(-common.weighted(body, (3, 1) * 8 + (3,)) % 10))


def _cas(rng: random.Random, lang: str) -> str:
    """A CAS registry number: 5 or 6 digits, 2 digits and the check digit (each digit times its place from the right, modulo 10; the
    number of water, 7732-18-5, passes). The first group has 5 digits or more, so that the string never reads as a date."""
    first, second = common.fill(rng, rng.choice(("%####", "%#####"))), common.random_digits(rng, 2)
    return f"{first}-{second}-{sum(place * int(digit) for place, digit in enumerate(reversed(first + second), 1)) % 10}"


def _ec_number(rng: random.Random, lang: str) -> str:
    """An EC number of a substance: NNN-NNN-R with R = (1 x N1 + 2 x N2 + ... + 6 x N6) modulo 11 (200-001-8 passes); a number whose
    check is 10 does not exist and is made again."""
    while (check := common.weighted(body := common.fill(rng, "%#####"), range(1, 7)) % 11) == 10:
        pass
    return f"{body[:3]}-{body[3:]}-{check}"


HAZARD_CODES = ("H225", "H226", "H301", "H302", "H311", "H314", "H315", "H318", "H319", "H331", "H335", "H351", "H372", "H400", "H410", "EUH066", "P210", "P233",
                "P261", "P273", "P280", "P501", "H302+H332", "P305+P351+P338", "P301+P312", "P403+P235")
CUSIP_ISSUERS = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _cusip(rng: random.Random, lang: str) -> str:
    """A CUSIP of a public security: six characters of the issuer (one letter or more, so that it is no number of nine digits), two of
    the issue, and the check digit (every second value doubled, the digits of the values added, modulo 10; 037833100 passes)."""
    while (body := common.random_digits(rng, 3) + common.token(rng, CUSIP_ISSUERS, 3) + rng.choice(("10", "20", "30", "AA", "AB", "A1"))).isdigit():
        pass
    values = [int(char, 36) * (2 if index % 2 else 1) for index, char in enumerate(body)]
    return body + str(-sum(value // 10 + value % 10 for value in values) % 10)


ALNUM = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
BASE64URL = ALNUM + "-_"
CLOUD_REGIONS = ("eu-west-1", "eu-central-1", "us-east-1", "sa-east-1", "eu-south-2")
CLOUD_PURPOSES = ("logs", "backups", "assets", "exports", "artifacts", "uploads")


def _client_id(rng: random.Random, lang: str) -> str:
    """The id of a client application or a publishable key: public by design, in the forms of a card processor (pk_live_, pk_test_), of
    an OAuth provider (digits, a hyphen, 32 characters and the host of the provider) and of a code host (Iv1. and 16 hex digits)."""
    return rng.choice((
        lambda: f"pk_{rng.choice(('live', 'test'))}_{common.token(rng, ALNUM, 24)}",
        lambda: f"{common.random_digits(rng, 12)}-{common.token(rng, ALNUM[:26] + ALNUM[52:], 32)}.apps.googleusercontent.com",
        lambda: f"Iv1.{common.token(rng, HEX, 16)}",
    ))()


def _fingerprint(rng: random.Random, lang: str) -> str:
    """The fingerprint of a certificate or of a public key: 20 pairs of hex digits with colons (SHA-1), "SHA256:" and 43 characters (the
    form of an SSH client), or ten groups of four hex digits (an OpenPGP key)."""
    return rng.choice((
        lambda: ":".join(common.token(rng, HEX.upper(), 2) for _ in range(20)),
        lambda: f"SHA256:{common.token(rng, ALNUM + '+/', 43)}",
        lambda: " ".join(common.token(rng, HEX.upper(), 4) for _ in range(10)),
    ))()


def _encoded_block(rng: random.Random, lang: str) -> str:
    """Base64 of a small piece of ordinary data (a page cursor, a display setting): under 60 characters, and no secret inside."""
    plain = rng.choice((
        lambda: json.dumps({"page": rng.randint(2, 90), "size": rng.choice((20, 50, 100))}),
        lambda: json.dumps({"offset": 10 * rng.randint(1, 400), "sort": rng.choice(("asc", "desc"))}),
        lambda: f"cursor:{rng.randint(10_000, 9_999_999)}",
        lambda: f"theme={rng.choice(('dark', 'light'))};rows={rng.choice((25, 50, 100))}",
    ))()
    return base64.b64encode(plain.encode()).decode()


def _cloud_resource(rng: random.Random, lang: str) -> str:
    """The name of a resource of a cloud account: the account id of 12 digits, an ARN, or a bucket."""
    account, name = common.fill(rng, "%###########"), f"{rng.choice(('corp', 'prod', 'data', 'platform'))}-{rng.choice(CLOUD_PURPOSES)}"
    return rng.choice((
        account, f"arn:aws:iam::{account}:role/{rng.choice(POD_NAMES)}-deploy", f"arn:aws:s3:::{name}-{rng.choice(CLOUD_REGIONS)}",
        f"s3://{name}-{rng.choice(CLOUD_REGIONS)}/", f"gs://{name}", f"arn:aws:lambda:{rng.choice(CLOUD_REGIONS)}:{account}:function:{rng.choice(POD_NAMES)}",
    ))


SEATS = {
    "en": ("seat {n}{l}", "{n}{l}", "coach {c}, seat {n}"), "fr": ("siège {n}{l}", "{n}{l}", "voiture {c}, place {n}"),
    "es": ("asiento {n}{l}", "{n}{l}", "coche {c}, plaza {n}"), "de": ("Sitz {n}{l}", "{n}{l}", "Wagen {c}, Platz {n}"),
    "it": ("posto {n}{l}", "{n}{l}", "carrozza {c}, posto {n}"), "pt": ("lugar {n}{l}", "{n}{l}", "carruagem {c}, lugar {n}"),
}
ECLI_COURTS = {
    "en": ("EU:C", "EU:T", "NL:HR"), "fr": ("FR:CCASS", "FR:CE", "BE:CASS", "EU:C"), "es": ("ES:TS", "ES:TC", "EU:C"),
    "de": ("DE:BGH", "DE:BVerfG", "AT:OGH0002", "EU:C"), "it": ("IT:CASS", "IT:COST", "EU:C"), "pt": ("PT:STJ", "PT:TC", "EU:C"),
}
STATUTE_CITATIONS = {
    "en": ("Art. {k}({a}) GDPR", "section {n} of the Act", "Regulation (EU) 2016/679", "Directive 95/46/EC", "s. {n}({a})"),
    "fr": ("art. L. {n}-{a} du Code du travail", "article {n} du Code civil", "règlement (UE) 2016/679", "loi n° 78-17", "directive 95/46/CE"),
    "es": ("art. {k}.{a} LOPDGDD", "artículo {n} del Código Civil", "Reglamento (UE) 2016/679", "Ley 39/2015", "Real Decreto {n}/20{k}"),
    "de": ("§ {n} Abs. {a} BGB", "Art. {k} Abs. {a} DSGVO", "§ {n} ZPO", "Verordnung (EU) 2016/679", "§ {k} Abs. {a} Nr. {d} SGB V"),
    "it": ("art. {n} c.c.", "art. {k}, comma {a}, d.lgs. 196/2003", "Regolamento (UE) 2016/679", "legge n. 241/1990", "art. {n} c.p.c."),
    "pt": ("art. {n}.º do Código Civil", "Lei n.º 58/2019", "Regulamento (UE) 2016/679", "art. {k}.º, n.º {a}, do RGPD", "Decreto-Lei n.º {n}/20{k}"),
}


class LookAlike(NamedTuple):
    looks_like: str  # the entity type that has this shape
    name: str  # what it is, for the writer
    make: Callable[[random.Random, str], str]  # (generator, language of the document) -> the string
    domains: frozenset[str] = frozenset()  # the domains whose documents hold such an item; empty: every domain
    hint: str = ""  # how the writer writes it, when the name does not say it: the sheet shows "name; hint"


def _domains(*keys: str) -> frozenset[str]:
    unknown = set(keys) - set(taxonomy.DOMAIN)
    if unknown:
        raise ValueError(f"a look-alike names a domain that the taxonomy does not have: {sorted(unknown)}")
    return frozenset(keys)


# The look-alikes that a sheet can take, each with the domains whose documents hold such an item (a rating stands in a review, not on a court
# form). A sheet takes one at most (_Draft.add_lookalike).
# The twin of a long access code (decision D40 N3). Lead decision 14 of gate G3: under the name "record or batch number" with the hint
# "a neutral word (record, batch, file)" the writer made it the file of the person in 2 of 2 live documents ("Mon dossier est le
# 661-271-726", "Your record 635.574.647"): a customer number without a label ("record ID" is a cue of customer_number). The kind
# names a thing of the organisation: a batch, a lot or a blank form. Its hint (LOOKALIKES) forbids the file, the record and the
# account of a person and the words "my" and "your". Pilot 5 (3 of 51 twins read wrong, all in documents with no goods and no
# form): the hint also names the two forms of that failure, the number under which a request or a message is registered and
# a number after "Ref.". The cause is not proven at n = 3, so there is no new check.
NINE_DIGIT_NAME = "batch, lot or form number of 9 digits (a number of goods or of a blank form, not a code and not a file of a person)"
GOODS_DOMAINS = _domains("retail", "logistics", "support", "automotive", "company_registry", "pharmacy")
DEVICE_DOMAINS = _domains("retail", "support", "it_helpdesk", "smart_home", "telecom", "automotive", "insurance", "utilities")
SOFTWARE_DOMAINS = TECHNICAL_DOMAINS | {"support", "telecom", "gaming", "assistant"}
LOOKALIKES = (
    LookAlike("order_invoice_ticket_number", "product or part code", _filled("@@-####", "@@@-###", "@@@@-#####", "@#@-####"), GOODS_DOMAINS),
    LookAlike("customer_number", "article number of a product (not a customer number)", _filled("%#####", "%#######", "%########", "@-%#####", "###.###.##"),
              GOODS_DOMAINS),
    LookAlike("payment_card_number", "EAN-13 barcode of a product", lambda rng, lang: _ean13(rng), _domains("retail", "logistics", "pharmacy")),
    LookAlike("ipv4_public", "software version", _written(VERSIONS), SOFTWARE_DOMAINS),
    LookAlike("ipv4_public", "build number of a software release (four numbers, not an IP address)",
              lambda rng, lang: f"{rng.randint(1, 12)}.{rng.randint(0, 9)}.{rng.randint(1000, 29999)}.{rng.randint(1, 5000)}", SOFTWARE_DOMAINS),
    LookAlike("pin_numeric", "quantity (a number of pieces, not a code)", _written(QUANTITIES), GOODS_DOMAINS),
    LookAlike("medical_record_number", "lot or batch number of a product", lambda rng, lang: common.fill(rng, rng.choice(BATCH_MARKS[lang])),
              _domains("pharmacy", "retail", "logistics")),
    LookAlike("aircraft_or_boat_registration", "flight number", lambda rng, lang: f"{rng.choice(AIRLINES)}{rng.choice(('', ' '))}{rng.randint(100, 9999)}",
              _domains("travel", "immigration", "assistant")),
    LookAlike("date_event", "clock time alone", _written(CLOCK_TIMES)),
    LookAlike("date_event", "duration", _written(DURATIONS),
              _domains("travel", "logistics", "workplace", "support", "telecom", "education", "gaming", "media", "devops", "software", "smart_home")),
    LookAlike("date_event", "opening hours or another range of clock times", _written(TIME_RANGES),
              _domains("retail", "pharmacy", "health", "public_admin", "support", "travel", "banking", "community", "education", "nonprofit", "utilities",
                       "telecom", "real_estate", "automotive", "insurance")),
    LookAlike("lab_result_or_vital", "percentage (a rate or a share, not a value of a person)", _written(PERCENTAGES),
              _domains("banking", "investment", "tax", "insurance", "marketing", "adtech", "research", "payroll", "retail", "gambling", "crypto", "utilities",
                       "media")),
    LookAlike("height_or_weight", "size or weight of a thing (not of a person)", _written(MEASURES),
              _domains("retail", "logistics", "real_estate", "automotive", "smart_home")),
    LookAlike("grade_or_mark", "rating or score of a product or a service (not a mark of a person)", _written(RATINGS),
              _domains("retail", "travel", "support", "gaming", "marketing", "social", "media")),
    LookAlike("authority_file_number", "page, section or article reference (not a file number)", _written(PAGE_REFERENCES),
              _domains("legal", "compliance", "education", "research", "public_admin", "tax", "insurance", "media", "hr", "real_estate")),
    LookAlike("employee_number", "cost-centre code", lambda rng, lang: common.fill(rng, rng.choice(("%###", "%#####", "@@%###", COST_CENTRE_MARKS[lang]))),
              _domains("hr", "payroll", "workplace", "company_registry", "compliance")),
    LookAlike("asset_tag", "model number of a device", _filled("@@-@###@", "@####", "@@@-###@@", "@@ ####", "@#-###"), DEVICE_DOMAINS),
    LookAlike("investment_or_pension_account", "ISIN of a public security", lambda rng, lang: _isin(rng), _domains("banking", "investment", "tax", "crypto")),
    LookAlike("geo_short_code", "three-word address of a public place", lambda rng, lang: "///" + ".".join(rng.sample(ADDRESS_WORDS, 3)),
              _domains("travel", "logistics", "police", "automotive")),
    LookAlike("phone_other_country", "Unix timestamp", lambda rng, lang: str(rng.randint(1_550_000_000, 1_790_000_000)), TECHNICAL_DOMAINS),
    LookAlike("generic_api_key", "file checksum (SHA-256)", _hex(64), TECHNICAL_DOMAINS),
    LookAlike("generic_api_key", "file checksum (MD5)", _hex(32), TECHNICAL_DOMAINS),
    LookAlike("generic_api_key", "git commit hash", lambda rng, lang: common.token(rng, HEX, rng.choice((7, 40))), _domains("software", "devops", "llm_ops")),
    LookAlike("cookie_or_tracking_id", "request id of a system (a UUID, not the id of a person)", lambda rng, lang: common.uuid4(rng), TECHNICAL_DOMAINS),
    LookAlike("login_name", "name of a service account (a system account, not a person)", lambda rng, lang: rng.choice(train_sheets.SERVICE_ACCOUNTS),
              _domains("software", "devops", "security", "it_helpdesk")),
    LookAlike("hostname_internal_server", "name of a container (pod)",
              lambda rng, lang: f"{rng.choice(POD_NAMES)}-{common.token(rng, HEX, 10)}-{common.token(rng, HEX, 5)}", _domains("software", "devops", "security")),
    LookAlike("browser_fingerprint", "user-agent string of a client program",
              lambda rng, lang: rng.choice(USER_AGENTS).format(a=rng.randint(100, 140), b=rng.randint(0, 12), c=rng.randint(0, 9)),
              _domains("software", "devops", "security", "adtech")),
    LookAlike("ipv4_public", "address that names no host (loopback, wildcard, netmask or public resolver)",
              lambda rng, lang: rng.choice([address for address in taxonomy.NEVER_LABELLED_ADDRESSES if " " not in address] + ["255.255.255.0"]),
              _domains("software", "devops", "security", "it_helpdesk", "smart_home")),
    LookAlike("mac_address", "broadcast address of a network card", lambda rng, lang: rng.choice(("ff:ff:ff:ff:ff:ff", "FF-FF-FF-FF-FF-FF", "00:00:00:00:00:00")),
              _domains("devops", "security", "it_helpdesk", "smart_home")),
    # The kinds without a label of label space v2 (proposal M10; decisions D40 N3, N4, B2 and J3, J4). Formats and check digits are
    # from memory, each with one published example in the text of its maker; a look-alike has no label, so a wrong detail costs no span.
    LookAlike("generic_api_key", "client id or publishable key of an application (public by design, not a secret)", _client_id,
              _domains("software", "devops", "security", "payments", "llm_ops", "adtech")),
    LookAlike("generic_api_key", "fingerprint of a certificate or of a public key (not a key)", _fingerprint, _domains("software", "devops", "security", "it_helpdesk")),
    LookAlike("password_generated", "encoded block of ordinary data (Base64 of a page cursor or a setting, not a secret)", _encoded_block, TECHNICAL_DOMAINS),
    LookAlike("cookie_or_tracking_id", "consent string of a cookie banner (the choices of a banner, not the id of a person)",
              lambda rng, lang: f"C{rng.choice('OP')}{common.token(rng, BASE64URL, rng.randint(26, 44))}", _domains("adtech", "marketing", "software")),
    LookAlike("hostname_internal_server", "name of a cloud resource (account id, ARN or bucket; not a key and not a person)", _cloud_resource,
              _domains("devops", "software", "security", "llm_ops")),
    LookAlike("transaction_reference", "statement or sequence number of a bank file (not an account and not a reference of a person)",
              _no_card(lambda rng: common.fill(rng, "%" + "#" * rng.randint(11, 19))), _domains("banking", "payments", "investment", "payroll", "company_registry")),
    LookAlike("transaction_reference", "control total of a file or a batch (a sum over all records, not an amount of a person)",
              _no_card(lambda rng: f"{rng.randint(10_000, 99_999_999_999):0{rng.randint(12, 18)}d}"), _domains("banking", "payments", "payroll")),
    LookAlike("eth_address", "transaction hash of a public blockchain (not a wallet)", lambda rng, lang: f"0x{common.token(rng, HEX, 64)}", _domains("crypto")),
    LookAlike("transaction_reference", "block number of a public blockchain", lambda rng, lang: f"{rng.choice(('', '#'))}{rng.randint(1_000_000, 9_999_999)}",
              _domains("crypto")),
    LookAlike("tracking_number", "container number of a shipment (ISO 6346, not the tracking number of a parcel)", _container,
              _domains("logistics", "retail", "automotive", "company_registry")),
    LookAlike("tracking_number", "SSCC of a pallet or a logistic unit (18 digits, not a card number)", _no_card(_sscc), _domains("logistics", "retail", "pharmacy")),
    LookAlike("customer_number", "CAS number of a chemical substance", _cas, _domains("pharmacy", "logistics", "research", "retail", "automotive")),
    LookAlike("customer_number", "EC number of a chemical substance", _ec_number, _domains("pharmacy", "logistics", "research", "retail", "automotive")),
    LookAlike("diagnosis_code", "hazard or precautionary code of a substance (H and P statements, not a diagnosis code)",
              lambda rng, lang: rng.choice(HAZARD_CODES), _domains("pharmacy", "logistics", "research", "retail", "automotive")),
    LookAlike("one_time_code", NINE_DIGIT_NAME, _nine_digits,
              _domains("logistics", "retail", "support", "pharmacy", "research", "public_admin", "insurance", "company_registry", "it_helpdesk", "telecom", "utilities"),
              "write it as the number of a batch, of a lot or of a blank form of the organisation, never as the file, the record, the case or the account of a "
              "person, never with 'my' or 'your', never as the number under which a request or a message is registered, never after 'Ref.', and never after "
              "a word for a phone, a social security number or a bank routing number"),
    LookAlike("asset_tag", "model or lot number of a medical device (the same for every device of the model, not a serial number)",
              _filled("REF @@-####", "REF ###-###", "LOT #######", "LOT @@####@", "(10)@#####"), _domains("health", "pharmacy", "research", "insurance")),
    LookAlike("investment_or_pension_account", "CUSIP of a public security", _cusip, _domains("banking", "investment", "tax")),
    LookAlike("address_unit", "seat number on a flight or a train",
              lambda rng, lang: rng.choice(SEATS[lang]).format(n=rng.randint(1, 58), l=rng.choice("ABCDEFHJK"), c=rng.randint(1, 16)),
              _domains("travel", "immigration", "assistant")),
    LookAlike("court_case_number", "ECLI of a published judgment (a public citation, not a case number)",
              lambda rng, lang: f"ECLI:{rng.choice(ECLI_COURTS[lang])}:{rng.randint(1996, 2025)}:{rng.randint(1, 3999)}",
              _domains("legal", "compliance", "public_admin", "tax", "insurance", "hr")),
    LookAlike("court_case_number", "citation of a statute, a regulation or a directive (not a case number)", _written(STATUTE_CITATIONS),
              _domains("legal", "compliance", "public_admin", "tax", "insurance", "hr", "real_estate", "education")),
)
FREEPHONE_NAME = "free service number with its cue (not the number of a person or a company): copy the cue and the number together"
EMERGENCY_NAME = "emergency number or public short number"
SAMPLE_NAME = "public sample value of official documentation (never a real value)"
# The name of a kind of look-alike -> the words that the name, the notes or the scene of a document type must say to hold one. A
# look-alike stands only where the kind of document has such a value: an article number on an order, a commit hash in a pipeline log, a
# page reference in a contract. In pilot 3 a reader found a look-alike with no link to the story in 12 of 100 documents (a checksum
# in a notebook, opening hours in a lab report, "call 311"), drawn by the domain alone.
_GOODS_WORDS = r"order|invoice|product|\bparts?\b|catalogue|stock|deliver|receipt|price|warranty|\breturns?\b|pick list|inventory|shipment|parcel|goods|purchase|repair|customs"
_LOG_WORDS = r"\blogs?\b|request|trace|\bapi\b|webhook|payload|gateway|pipeline|alert|event"
LOOKALIKE_WORDS = {name: re.compile(words) for name, words in {
    "product or part code": _GOODS_WORDS,
    "article number of a product (not a customer number)": _GOODS_WORDS,
    "EAN-13 barcode of a product": r"product|receipt|stock|inventory|price|article|barcode|pick list|medicine|feed",
    "software version": r"release|version|build|package|deploy|update|firmware|\bapps?\b|crash|changelog|pipeline|install|software|manifest|device",
    "build number of a software release (four numbers, not an IP address)": r"release|build|crash|firmware|pipeline|deploy|\bapp\b|update|package",
    "quantity (a number of pieces, not a code)": _GOODS_WORDS,
    "lot or batch number of a product": r"batch|\blot\b|vaccine|stock|pick list|inventory|recall|\bsamples?\b|dispens",
    "flight number": r"flight|boarding|airline|reservation|e-ticket|itinerary|baggage|passenger|airport|trip|journey|travel",
    "clock time alone": r"appointment|meeting|shift|schedule|\bcalls?\b|visit|timetable|departure|arrival|reminder|booking|reservation|roster|deliver|pick-?up|"
                        r"session|interview|hearing|lesson|ceremony|\bparty\b|invitation|ward|handover|dispatch|incident|accident|emergency|consultation",
    "duration": r"\bcalls?\b|meeting|\btrip\b|journey|flight|session|recording|interview|outage|\bstay\b|shift|lesson|route|activity|workout|transcript|video|"
                r"game|match|captions|subtitle|downtime|incident|hearing|lecture",
    "opening hours or another range of clock times": r"hours|opening|pharmacy|\bshop\b|store|practice|clinic|reception|customer centre|appointment|leaflet|"
                                                     r"flyer|listing|helpline|service point|newsletter",
    "percentage (a rate or a share, not a value of a person)": r"\brates?\b|interest|\btax(?:es)?\b|discount|\bfees\b|yield|commission|loan|mortgage|statistic|"
                                                               r"survey|campaign|odds|bonus|tariff|premium|performance|contribution|deduction",
    "size or weight of a thing (not of a person)": r"parcel|package|product|goods|listing|\brooms?\b|\bflat\b|apartment|property|shipment|inventory|furniture|"
                                                   r"consignment|customs|dimension",
    "rating or score of a product or a service (not a mark of a person)": r"review|rating|feedback|survey|score|\bstars?\b|satisfaction",
    "page, section or article reference (not a file number)": r"judgment|contract|statute|policy|terms|agreement|\blaw\b|regulation|\bclause|minutes|paper|thesis|"
                                                              r"guidance|\bdeed\b|pleading|syllabus|handbook|abstract|notice|decision|order|rules|appeal",
    "cost-centre code": r"expense|payroll|invoice|budget|purchase|\bcosts?\b|ledger|timesheet|accounting|payslip|charge|headcount|master data",
    "model number of a device": r"device|router|phone|printer|laptop|appliance|meter|warranty|repair|modem|tracker|camera|vehicle|machine|equipment|hardware|"
                                r"inventory|asset|product|handset|boiler|\bcar\b",
    "ISIN of a public security": r"securit|brokerage|portfolio|investment|\bfunds?\b|\bshares\b|\bstocks?\b|\bbonds?\b|\btrades?\b|dividend|custody|capital gain",
    "three-word address of a public place": r"location|meeting point|deliver|pick-?up|route|incident|accident|breakdown|rescue|dispatch|\btrip\b|emergency|scene",
    "Unix timestamp": _LOG_WORDS + r"|record|export|cache|session|token|queue|\bjson\b|dump",
    "file checksum (SHA-256)": r"release|package|build|download|artefact|artifact|backup|image|manifest|integrity|firmware|malware|forensic|evidence|lockfile|"
                               r"process tree|attachment|upload|checksum|\bhash",
    "file checksum (MD5)": r"release|package|build|download|artefact|artifact|backup|image|manifest|integrity|firmware|malware|forensic|evidence|process tree|"
                           r"attachment|upload|checksum|\bhash",
    "git commit hash": r"commit|\bgit\b|pipeline|deploy|build|release|\bdiff\b|merge|pull request|changelog|repositor|code review|blame",
    "request id of a system (a UUID, not the id of a person)": _LOG_WORDS + r"|error|ticket|incident|response|support",
    "name of a service account (a system account, not a person)": r"\blogs?\b|config|deploy|permission|directory|\bcron\b|pipeline|database|audit|sudo|\biam\b|"
                                                                  r"backup",
    "name of a container (pod)": r"kubernetes|\bpods?\b|container|cluster|deploy|docker|\bhelm\b|manifest|incident|alert|\blogs?\b|pipeline|on-call",
    "user-agent string of a client program": r"\blogs?\b|request|http|\bbid\b|tracking|analytics|crawler|header|fingerprint",
    "address that names no host (loopback, wildcard, netmask or public resolver)": r"config|network|router|\bdns\b|firewall|server|\bhosts?\b|interface|dhcp|"
                                                                                   r"\blogs?\b|proxy|\bvpn\b|subnet|connection|database|deploy|compose",
    "broadcast address of a network card": r"network|router|switch|dhcp|\barp\b|packet|wi-?fi|capture|interface|device list|\bmac\b",
    "client id or publishable key of an application (public by design, not a secret)": r"oauth|\bapi\b|config|integration|checkout|\bsdk\b|client|webhook|"
                                                                                       r"\bapps?\b|sign-?in|single sign|token|credential|secret|\benv\b",
    "fingerprint of a certificate or of a public key (not a key)": r"certificate|\btls\b|\bssl\b|\bssh\b|fingerprint|\bkeys?\b|signing|\bpgp\b|\bgpg\b|"
                                                                   r"trust|handshake|known_hosts|release|commit",
    "encoded block of ordinary data (Base64 of a page cursor or a setting, not a secret)": _LOG_WORDS + r"|cursor|pagination|\bjson\b|response|export|cache|"
                                                                                           r"header|cookie|session",
    "consent string of a cookie banner (the choices of a banner, not the id of a person)": r"consent|cookie|\bbid\b|tracking|analytics|\bgdpr\b|banner|"
                                                                                           r"privacy|\btags?\b|segment",
    "name of a cloud resource (account id, ARN or bucket; not a key and not a person)": r"cloud|\baws\b|bucket|deploy|\biam\b|terraform|pipeline|"
                                                                                        r"infrastructure|\blogs?\b|config|backup|kubernetes|storage|permission",
    "statement or sequence number of a bank file (not an account and not a reference of a person)": r"statement|ledger|settlement|payment file|\bbatch\b|swift|"
                                                                                                    r"mt940|\bbai\b|reconcil|clearing|remittance|message|"
                                                                                                    r"direct debit|transfer|iso 20022|journal",
    "control total of a file or a batch (a sum over all records, not an amount of a person)": r"\bbatch\b|payment file|settlement|payroll run|\bbai\b|"
                                                                                              r"reconcil|clearing|declaration|statement|iso 20022|direct debit|"
                                                                                              r"salary payment|ledger",
    "transaction hash of a public blockchain (not a wallet)": r"blockchain|transaction|explorer|transfer|wallet|on-chain|withdrawal|deposit|crypto|exchange",
    "block number of a public blockchain": r"blockchain|transaction|explorer|on-chain|\bblocks?\b|crypto|exchange",
    "container number of a shipment (ISO 6346, not the tracking number of a parcel)": r"container|shipment|consignment|customs|freight|bill of lading|\bport\b|"
                                                                                      r"vessel|import|export",
    "SSCC of a pallet or a logistic unit (18 digits, not a card number)": r"pallet|shipment|consignment|deliver|pick list|warehouse|dispatch|goods|stock|inventory",
    "CAS number of a chemical substance": r"safety data|chemical|substance|hazard|laborator|solvent|reagent|dangerous goods|ingredient|cleaning|\bsamples?\b|"
                                          r"compound|stock list",
    "EC number of a chemical substance": r"safety data|chemical|substance|hazard|laborator|solvent|reagent|dangerous goods|ingredient|cleaning|compound",
    "hazard or precautionary code of a substance (H and P statements, not a diagnosis code)": r"safety data|chemical|substance|hazard|laborator|solvent|reagent|"
                                                                                              r"dangerous goods|cleaning|compound|stock list|customs",
    NINE_DIGIT_NAME: r"\bbatch\b|\blot\b|\bforms?\b|export|register|archive|\binvoice|\border|shipment|\bsamples?\b|\blogs?\b|list|stock|deliver",
    "model or lot number of a medical device (the same for every device of the model, not a serial number)": r"device|implant|pump|pacemaker|monitor|prosthe|"
                                                                                                             r"catheter|glucose|recall|equipment|sensor|"
                                                                                                             r"hearing aid|surgery|operation|discharge",
    "CUSIP of a public security": r"securit|brokerage|portfolio|investment|\bfunds?\b|\bshares\b|\bstocks?\b|\bbonds?\b|\btrades?\b|dividend|custody|capital gain",
    "seat number on a flight or a train": r"flight|boarding|airline|reservation|e-ticket|itinerary|passenger|\btrain\b|\brail|journey|\bseat",
    "ECLI of a published judgment (a public citation, not a case number)": r"judgment|court|appeal|pleading|ruling|case law|legal opinion|\blaw\b|tribunal|"
                                                                           r"decision|complaint",
    "citation of a statute, a regulation or a directive (not a case number)": r"judgment|contract|statute|policy|terms|agreement|\blaw\b|regulation|\bclause|"
                                                                              r"guidance|pleading|notice|decision|\border\b|rules|appeal|privacy|consent|"
                                                                              r"data protection|penal|tax",
    FREEPHONE_NAME: r"customer service|helpline|hotline|call centre|\bbill\b|invoice|leaflet|warranty|recall|complain|confirmation|reminder|newsletter|"
                    r"premium|outage|debt|arrears",
    EMERGENCY_NAME: r"emergency|urgent|leaflet|safety|helpline|out of hours|accident|breakdown|crisis|instructions|discharge|advice|ambulance|outage|"
                    r"babysitter|poison|side effect|dispatch|what to do",
    SAMPLE_NAME: r"guide|guidance|example|template|documentation|fixture|tutorial|manual|\bfaq\b|how to|sandbox|blank form|readme|specification|mock|"
                 r"test (?:data|users?|files?|cards?)|seed data",
}.items()}
FREEPHONE_DOMAINS = _domains("retail", "support", "banking", "insurance", "telecom", "utilities", "travel", "pharmacy", "public_admin", "payments",
                             "automotive", "nonprofit", "gambling", "marketing", "investment")
EMERGENCY_DOMAINS = _domains("health", "pharmacy", "police", "travel", "nonprofit", "automotive", "utilities")  # where a document names such a number
_FORMS_WITH_NUMBERS = _domains("hr", "payroll", "tax", "banking", "public_admin", "software", "compliance")
# (the entity type it looks like, the countries whose documents show it, a string of taxonomy.NEVER_LABELLED_CONSTANTS, the domains whose
# documents show such a sample)
SAMPLE_NUMBERS = (
    ("payment_card_number", taxonomy.ALL, "4111 1111 1111 1111", _domains("payments", "retail", "software", "support", "devops")),
    ("us_ssn", ("US",), "123-45-6789", _FORMS_WITH_NUMBERS), ("us_ssn", ("US",), "000-00-0000", _FORMS_WITH_NUMBERS),
    ("gb_nino", ("GB",), "QQ 12 34 56 C", _FORMS_WITH_NUMBERS), ("es_dni", ("ES",), "00000000T", _FORMS_WITH_NUMBERS),
    ("es_dni", ("ES",), "99999999R", _FORMS_WITH_NUMBERS),
    ("mx_rfc_person", ("MX",), "XAXX010101000", _domains("payments", "retail", "tax", "company_registry")),
    ("mx_rfc_person", ("MX",), "XEXX010101000", _domains("payments", "retail", "tax", "company_registry")),
    ("es_tarjeta_sanitaria", ("ES",), "BBBBBBBBQR648597", _domains("health", "pharmacy", "software")),
    ("tracking_number", taxonomy.ALL, "1Z999AA10123456784", _domains("logistics", "retail", "support", "software")),
    ("aws_access_key", taxonomy.ALL, "AKIAIOSFODNN7EXAMPLE", _domains("software", "devops", "security", "llm_ops")),
    ("generic_api_key", taxonomy.ALL, "JBSWY3DPEHPK3PXP", _domains("software", "devops", "security", "it_helpdesk")),
    ("os_device_id", taxonomy.ALL, "9774d56d682e549c", _domains("software", "adtech", "it_helpdesk")),
)
if set(LOOKALIKE_WORDS) != {look.name for look in LOOKALIKES} | {FREEPHONE_NAME, EMERGENCY_NAME, SAMPLE_NAME}:
    raise ValueError("LOOKALIKE_WORDS must name every kind of LOOKALIKES, the free service number, the emergency number and the sample value")
# The kinds without a label that the proposal of label space v2 names (M10) -> the kinds of look-alike of this module that write them.
NO_LABEL_KINDS = {
    "nolabel_trace_or_request_uuid": ("request id of a system (a UUID, not the id of a person)",),
    "nolabel_user_agent": ("user-agent string of a client program",),
    "nolabel_client_id_or_publishable_key": ("client id or publishable key of an application (public by design, not a secret)",),
    "nolabel_certificate": ("fingerprint of a certificate or of a public key (not a key)",),
    "nolabel_hash_or_checksum": ("file checksum (SHA-256)", "file checksum (MD5)", "git commit hash", "transaction hash of a public blockchain (not a wallet)"),
    "nolabel_encoded_block": ("encoded block of ordinary data (Base64 of a page cursor or a setting, not a secret)",),
    "nolabel_security_code": ("ISIN of a public security", "CUSIP of a public security"),
    "nolabel_sku_or_model": ("product or part code", "article number of a product (not a customer number)", "model number of a device",
                             "model or lot number of a medical device (the same for every device of the model, not a serial number)"),
    "nolabel_flight_or_seat": ("flight number", "seat number on a flight or a train"),
    "nolabel_service_phone": (FREEPHONE_NAME, EMERGENCY_NAME),
    "nolabel_legal_citation": ("ECLI of a published judgment (a public citation, not a case number)",
                               "citation of a statute, a regulation or a directive (not a case number)"),
    "nolabel_consent_string": ("consent string of a cookie banner (the choices of a banner, not the id of a person)",),
    "nolabel_cloud_resource_name": ("name of a cloud resource (account id, ARN or bucket; not a key and not a person)",),
}
LOOKALIKE = {look.name: look for look in LOOKALIKES}
# Kind of look-alike -> the first year in which a document could hold one (see FIRST_YEARS; the years are from memory, decision
# D43). On drafts with a date of long ago 60 of 3,561 held an ECLI code (a judgment of 1984 with "ECLI:BE:CASS:1998:3942"), 7 a
# three-word address and 2 a hazard code of the rules of 2008.
LOOKALIKE_YEARS = {"ECLI of a published judgment (a public citation, not a case number)": registry_finance.ECLI_SINCE, "three-word address of a public place": 2013,
                   "hazard or precautionary code of a substance (H and P statements, not a diagnosis code)": 2009}
if not set(LOOKALIKE_YEARS) <= set(LOOKALIKE):
    raise ValueError("LOOKALIKE_YEARS names a kind that LOOKALIKES does not have")
if not {name for names in NO_LABEL_KINDS.values() for name in names} <= set(LOOKALIKE_WORDS):
    raise ValueError("NO_LABEL_KINDS names a kind of look-alike that this module does not have")
# The twins (taxonomy.TWINS, taxonomy.LABELLED_TWINS; _Draft.add_twins, _Draft._labelled_twins). The key of an entry may be a type that
# no maker serves yet: the draw skips it. The kind of a twin without a label is one of LOOKALIKES, the labelled twin an entity type.
if not set(taxonomy.TWINS.values()) <= set(LOOKALIKE) or not set(taxonomy.LABELLED_TWINS.values()) <= set(taxonomy.ENTITY):
    raise ValueError("taxonomy.TWINS names a kind that LOOKALIKES does not have, or taxonomy.LABELLED_TWINS an entity type that does not exist")
# A clock time, a duration and a range of times beside the one date of a text of a few words read as a part of that date: no short text holds one.
TIME_LOOKALIKES = frozenset({"clock time alone", "duration", "opening hours or another range of clock times"})
# What a number of the shape of a cue type is called when it is not personal, and the domains whose documents name such a thing.
NEUTRAL_NAMES = (
    ("part number of a spare part", _domains("automotive", "retail", "logistics", "support", "utilities", "smart_home", "it_helpdesk")),
    ("batch number of a delivery", _domains("logistics", "retail", "pharmacy", "company_registry")),
    ("number of a form template", _domains("public_admin", "tax", "insurance", "banking", "legal", "hr", "education", "health", "immigration", "payroll", "police",
                                           "military", "investment", "real_estate", "nonprofit", "community", "telecom", "utilities", "travel", "recruitment",
                                           "research", "compliance", "gambling", "payments")),
    ("catalogue number", _domains("retail", "education", "media", "marketing")),
    ("stock location code", _domains("logistics", "retail", "pharmacy")),
    # no name here is a cue of a labelled type: "inventory number" is a cue of the asset tag of a device (DEVICE_ID), so a number under it has a label
    ("number of a manual or of a work instruction", _domains("it_helpdesk", "company_registry", "education", "workplace", "software", "devops", "security")),
    ("number of a price list", _domains("retail", "telecom", "utilities", "automotive", "marketing", "support")),
)
# Ordinary words that are also names of persons, by language: the words of the country pools (word_name) that name a plant, an animal, a
# thing of the land or a quality. A word for a job, a place, a people, a language, a month, a belief or the look of a person is not here: in
# a sentence such a word gets a label of its own class, and a look-alike has none.
PLAIN_WORDS = {
    "en": "amber ash basil bay bird bliss blue briar brook cedar chance cherry clay cliff clover copper coral crane crystal daisy dale dawn diamond eagle ebony "
          "fern field finch forest fox garden ginger glen harmony hazel heather hill holly iris ivy jade jasmine joy juniper lake lane laurel lily meadow melody "
          "olive opal pearl penny poppy primrose rain ray river rock rose rosemary rowan ruby sage sky stone storm swan violet willow wolf wood wren",
    "fr": "ambre ancolie aubépine aurore bois bonheur capucine cerf champ chêne colombe coq corbeau côté fleur fontaine forêt gris iris jasmin joyeux lac lapin "
          "laurier lavande lilas lièvre loup marguerite merle moineau montagne moulin mélisse noir noyer olive perle pervenche pierre pinson poirier pommier pré "
          "renard rivière roche rocher romarin rose ruisseau sauge saule tilleul vallée vert vigne violette églantine",
    "es": "alba alegría amapola armonía aurora azahar azalea azucena blanco bravo bueno camelia campo castaño castillo cedro cerezo cielo clavel coral cordero "
          "cristal dalia diamante esmeralda esperanza estrella flor gallo iris jazmín laurel león lila lirio lobo lucero luna luz manzana mar margarita monte "
          "nogal oliva olivo palma perla pino prado puente rosa rubí río sauce sol torre violeta álamo ámbar",
    "de": "adler ahorn bach baum berg birke buche busch bär eiche erle falke feld flora frei fuchs grün hahn hart hase hecht hirsch keller kern lamm lang lerche "
          "lilie linde pfeffer rabe rose schwarz stein stern tanne veilchen vogel wald weide weiss wolf zimmer",
    "it": "agnello aquila aurora campana cavallo cervo costa falco fiore fiume forte fortuna gallo gelsomino giglio gioia iris lago leone lupo margherita mirto "
          "monte olivo orso pace passera pecora perla piazza ponte rosa serra stella valle viola volpe",
    "pt": "amora amoreira aurora azaleia açucena camélia carvalho castanheiro cerejeira coelho cordeiro cravo dália esmeralda estrela falcão figueira flor fortuna "
          "gato jasmim laranja leão limão lobo luz lírio macieira margarida monte nogueira oliveira orquídea pardal pedra pereira pinheiro prado pérola raposa rio "
          "rocha rosa rubi safira serra vale violeta íris",
}
PLAIN_WORDS = {lang: frozenset(words.split()) for lang, words in PLAIN_WORDS.items()}
WORD_NAME = "ordinary word that is also a name: use it as a common word, not as a name"
# Fields of a block that are not personal data: (label by language, the entity type it looks like, name for the writer, maker, the document
# types whose blocks hold such a field). A visitor log, a password export or a bed list has no quantity and no barcode.
GOODS_DOCUMENTS = frozenset({
    "pharmacy_home_delivery_order", "pharmacy_stock_list", "payments_invoice", "payments_einvoice_xml", "logistics_consignment_note", "logistics_customs_form",
    "logistics_returns_form", "logistics_pick_list", "logistics_inventory_export", "automotive_repair_order", "automotive_parts_catalogue",
    "retail_warranty_registration", "retail_price_list", "retail_product_feed_xml", "retail_product_data_sheet", "retail_product_api_response",
    "retail_complaint_form", "company_purchase_order",
})
BATCH_DOCUMENTS = frozenset({"pharmacy_home_delivery_order", "pharmacy_stock_list", "logistics_pick_list", "logistics_inventory_export", "research_biobank_manifest"})
VERSION_DOCUMENTS = frozenset({"software_release_metadata", "software_package_manifest", "software_build_config", "devops_status_api_response",
                               "devops_service_config", "it_helpdesk_mdm_export", "it_helpdesk_change_request"})
ITEM_FIELDS = (
    ({"en": "Qty", "fr": "Qté", "es": "Cant.", "de": "Menge", "it": "Q.tà", "pt": "Qtd."}, "pin_numeric", "quantity", lambda rng: str(rng.randint(1, 480)),
     GOODS_DOCUMENTS | BATCH_DOCUMENTS),
    ({"en": "Article no.", "fr": "Réf. article", "es": "Ref. artículo", "de": "Artikelnr.", "it": "Cod. articolo", "pt": "Ref. artigo"}, "customer_number",
     "article number of a product", lambda rng: common.fill(rng, "%#######"), GOODS_DOCUMENTS),
    ({"en": "Version", "fr": "Version", "es": "Versión", "de": "Version", "it": "Versione", "pt": "Versão"}, "ipv4_public", "software version",
     lambda rng: f"{rng.randint(0, 12)}.{rng.randint(0, 30)}.{rng.randint(0, 40)}", VERSION_DOCUMENTS),
    ({"en": "Batch", "fr": "Lot", "es": "Lote", "de": "Charge", "it": "Lotto", "pt": "Lote"}, "medical_record_number", "batch number of a product",
     lambda rng: common.fill(rng, "L######"), BATCH_DOCUMENTS),
    ({"en": "EAN", "fr": "EAN", "es": "EAN", "de": "EAN", "it": "EAN", "pt": "EAN"}, "payment_card_number", "EAN-13 barcode of a product", _ean13, GOODS_DOCUMENTS),
)
_named_types = [look.looks_like for look in LOOKALIKES] + [row[0] for row in SAMPLE_NUMBERS] + [row[1] for row in ITEM_FIELDS] + sorted(PERSONAL_CONTEXT)
if not set(_named_types) <= set(taxonomy.ENTITY) or not {row[2] for row in SAMPLE_NUMBERS} <= set(taxonomy.NEVER_LABELLED_CONSTANTS):
    raise ValueError("a table of this module names an entity type or a sample number that the taxonomy does not have")
if not GOODS_DOCUMENTS | BATCH_DOCUMENTS | VERSION_DOCUMENTS <= set(taxonomy.DOCUMENT):
    raise ValueError(f"an item field names a document type that the taxonomy does not have: {sorted((GOODS_DOCUMENTS | BATCH_DOCUMENTS | VERSION_DOCUMENTS) - set(taxonomy.DOCUMENT))}")

# ---- the order of the fields of a record (the lead's decision D22) ----

# The fields of a record stand in the order of a real form or file, never in the order of making (pilot 3: the sampled target was the
# first field of 99.8% of the blocks of a plan and the name the second field of 87.5%: a position tell, and the first thing a reader sees).
# A record is a row of groups of fields. FIELD_GROUPS gives the group of each class ("matter" for a class that it does not name: the
# facts of the document), FIELD_GROUP_OF_TYPE the entity types that stand with another group than their class.
IDENTITY_NUMBER_CLASSES = ("NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER")  # the numbers that a state gives to a person
FIELD_GROUPS = {
    "reference": ("REFERENCE_NUMBER", "TRAVEL_BOOKING_REFERENCE", "CASE_NUMBER"),
    "name": ("PERSON_NAME",),
    "birth": ("DATE_OF_BIRTH", "PLACE_OF_BIRTH", "AGE", "GENDER", "NATIONALITY", "MARITAL_STATUS"),
    "identity": (*IDENTITY_NUMBER_CLASSES, "PASSPORT_NUMBER", "RESIDENCE_PERMIT", "DRIVING_LICENCE_NUMBER", "HEALTH_ID", "EMPLOYEE_STUDENT_ID", "CUSTOMER_ID",
                 "BIOMETRIC_ID", "PROFESSIONAL_LICENCE"),
    "address": ("STREET_ADDRESS", "POSTAL_CODE", "LOCATION", "REGION_OR_COUNTRY"),
    "contact": ("PHONE", "EMAIL", "USERNAME", "PROFILE_URL"),
    "person": ("OCCUPATION", "ORGANIZATION", "COMPANY_ID", "INCOME", "EDUCATION", "PHYSICAL_DESCRIPTION", "ETHNICITY", "RELIGION", "POLITICAL_OR_UNION",
               "SEXUAL_ORIENTATION", *taxonomy.HEALTH_CLASSES, "CRIMINAL_RECORD", "VEHICLE_ID", "PROPERTY_ID"),
}
FIELD_GROUP = {label_class: group for group, classes in FIELD_GROUPS.items() for label_class in classes}
FIELD_GROUP_OF_TYPE = {"date_of_death": "birth", "date_of_employment": "person"}
# The date of issue or of expiry of an identity document stands after its number; without such a number it is a fact of the document.
DOCUMENT_NUMBER_CLASSES = frozenset({*IDENTITY_NUMBER_CLASSES, "PASSPORT_NUMBER", "RESIDENCE_PERMIT", "DRIVING_LICENCE_NUMBER"})
# In a record without a person (a company register, a supplier list) the organisation is what the record names, and its number identifies it.
NO_PERSON_GROUPS = {"ORGANIZATION": "name", "COMPANY_ID": "identity"}
# The order of the groups, by the kind of record. "person": a form about a person (name, birth data, identity numbers, address, contact,
# the facts of the person, then the facts of the document). "case": a document about a case, an order or a payment names its reference
# first (the docket, the order form, the claim form). "account": a record that a program keeps starts with the number of the account.
RECORD_ORDERS = {
    "person": ("name", "birth", "identity", "address", "contact", "person", "reference", "matter"),
    "case": ("reference", "name", "birth", "identity", "address", "contact", "person", "matter"),
    "account": ("identity", "name", "contact", "birth", "address", "person", "reference", "matter"),
}
CASE_DOMAINS = _domains("legal", "police", "support", "logistics", "retail", "payments", "insurance", "public_admin", "immigration", "tax")
CASE_FIRST_SHARE = 0.6  # of the records of these domains: the reference stands first; the others have the order of a form about a person
SURNAME_FIRST_SHARE = 0.4  # of the records with a name in parts: the surname stands before the given name
# The place of a class or an entity type inside its group, where a real record has one (the entity type goes first). A class without a
# place stands after these, the classes of a group in an order that the sheet draws, the entity types of one class side by side. The
# classes that label space v2 made from one class of v1 stand side by side too (taxonomy.family: the health facts, the numbers of the state).
FIELD_PLACES = {
    "person_full_name": 0, "person_name_listed_form": 0, "person_name_machine_syntax": 0, "person_given_name": 1, "person_middle_name": 2, "person_family_name": 3,
    "DATE_OF_BIRTH": 0, "PLACE_OF_BIRTH": 1, "AGE": 2, "GENDER": 3, "NATIONALITY": 4, "MARITAL_STATUS": 5, "date_of_death": 6,
    "postal_address_full": 0, "address_structured_syntax": 0, "street_address_line": 0, "address_unit": 1, "po_box": 2, "city": 4, "district_or_county": 5,
    "region_or_state": 6, "region_or_country_code_in_address_field": 6, "postal_address_other_country": 8, "country": 9,
    "USERNAME": 2, "PROFILE_URL": 3,
    "OCCUPATION": 0, "ORGANIZATION": 1, "COMPANY_ID": 2, "date_of_employment": 3, "INCOME": 4, "EDUCATION": 5,
}
SURNAME_FIRST_PLACE, POSTAL_CODE_PLACES, LAST_PLACE, DRAWN_PLACES = 0.5, (3, 7), 99, 10
# The countries that write the postal code before the town ("75011 Paris"); the others write it after the town and the region.
POSTAL_CODE_FIRST = frozenset({"FR", "BE", "CH_FR", "CH_DE", "DE", "AT", "IT", "ES", "PT", "MX", "AR"})
# Classes that follow another class of the facts of the document, in this order: the expiry and the code of a card, the bank code of an account.
FOLLOWS = {"CARD_EXPIRY": ("PAYMENT_CARD", 1), "CARD_SECURITY_CODE": ("PAYMENT_CARD", 2), "BANK_ROUTING_CODE": ("BANK_ACCOUNT", 1)}
# The date of the document and the signature are not fields of the person: they stand outside the record (the writer writes them at the
# head or at the foot of the form).
DOCUMENT_DATE_LABELS = frozenset(label.casefold() for event in contact.OF_THE_DOCUMENT for labels in event.labels.values() for label in labels)
_unknown_fields = (set(FIELD_GROUP) | set(NO_PERSON_GROUPS) | DOCUMENT_NUMBER_CLASSES | set(FOLLOWS) | {base for base, _ in FOLLOWS.values()}) - set(taxonomy.CLASS)
_unknown_fields |= (set(FIELD_GROUP_OF_TYPE) | set(FIELD_PLACES)) - set(taxonomy.ENTITY) - set(taxonomy.CLASS)
if _unknown_fields or not set(FIELD_GROUP_OF_TYPE.values()) <= set(FIELD_GROUPS) or any(set(order) != {*FIELD_GROUPS, "matter"} for order in RECORD_ORDERS.values()):
    raise ValueError(f"a table of the field order names a class, an entity type or a group that does not exist: {sorted(_unknown_fields)}")

# ---- the rows of a list (the lead's decision D23) ----

# Document type about one person or one account on a table or CSV layout -> the entity types of its rows: what the statement, the bill
# or the export lists row by row (the movements of an account, the doses of a vaccination record, the logins of a password manager).
# The makers give another value for each row. The other values of the person stand above the table, or in a CSV file in the same
# cell of each row (CONSTANT_COLUMNS). A sheet of these document types holds one of these types or more: without rows it is not used.
_PLATES = tuple(entity_type.id for entity_type in taxonomy.entity_types_of("VEHICLE_ID") if entity_type.id.startswith("plate_"))
ITEM_COLUMNS = {
    "health_lab_report": ("lab_result_or_vital",),
    "health_patient_bill": ("date_of_care_event", "procedure_or_surgery", "treatment_code"),
    "health_vaccination_record": ("vaccination_status", "date_of_care_event", "medical_facility_name"),
    "banking_statement": ("date_event", "transaction_reference", "company_name"),
    "banking_credit_report": ("balance_or_debt", "payment_default_status", "date_event"),
    "payments_invoice": ("order_invoice_ticket_number", "date_event"),
    "crypto_tax_report": ("datetime_timestamp", "btc_address", "eth_address"),
    "insurance_explanation_of_benefits": ("date_of_care_event", "procedure_or_surgery", "treatment_code", "diagnosis_code", "medical_facility_name"),
    "public_pension_statement": ("company_name", "date_of_employment", "salary_or_income"),
    "education_transcript": ("grade_or_mark",),
    "payroll_payslip": (),  # the rows are the pay elements; the pay of the period stands once, above them (read in round 4: five gross salaries)
    "payroll_expense_claim": ("date_event", "company_name"),
    "real_estate_inventory": (),  # the rows are the rooms; the one meter of the flat stands above the table
    "utilities_smart_meter_export": ("datetime_timestamp",),
    "telecom_itemised_bill": ("datetime_timestamp", "masked_account_or_id"),
    "logistics_driver_log": ("datetime_timestamp", *_PLATES),
    "automotive_parking_invoice": ("datetime_timestamp",),
    "it_helpdesk_password_export": ("url_public", "login_name", "email_address_personal", "password_human_chosen", "password_generated", "security_question_answer",
                                    "backup_recovery_codes", "app_signing_secret"),
    "public_library_loan_record": ("date_event",),
    "investment_brokerage_statement": ("date_event", "transaction_reference"),
    "investment_pension_fund_statement": ("date_of_employment", "salary_or_income"),
    "company_purchase_order": ("date_event",),
    "smart_home_fitness_tracker_export": ("datetime_timestamp", "lab_result_or_vital", "gps_decimal_degrees", "height_or_weight"),
    "adtech_browser_history_export": ("url_public", "datetime_timestamp", "url_with_person_identifier"),
}
_one_person_lists = {document.id for document in taxonomy.DOCUMENT_TYPES if document.layout in LIST_LAYOUTS and document.rows == "one"}
if set(ITEM_COLUMNS) != _one_person_lists or not all(set(columns) <= set(taxonomy.DOCUMENT[document_id].entity_types) for document_id, columns in ITEM_COLUMNS.items()):
    raise ValueError(f"ITEM_COLUMNS must name the rows of every table and CSV document type about one person, with entity types that it lists: "
                     f"{sorted(set(ITEM_COLUMNS) ^ _one_person_lists)}")
if not ONE_OBJECT_DOCUMENTS <= {document.id for document in taxonomy.DOCUMENT_TYPES if document.layout in ("json", "xml") and document.rows != "one"}:
    raise ValueError("ONE_OBJECT_DOCUMENTS names a document type that is no JSON or XML file with rows of persons")

# The columns of a list that are not personal data: a status, a count, a code, a unit (the lead's decision D23). A real list holds them
# beside the columns about its persons, and a list without them reads as a dump of personal fields. Code fills them, so that the writer
# and the renderer invent no label. The cells are words, small numbers and short codes: no date and no amount of money with its
# currency, so they are no values of the sheet (WideSheet.values) and have no label. The exports of payments and of a crypto exchange
# also hold the numbers of a machine that have the shape of a personal value and no label (decision D40 N4): the hash of a
# transaction, the number of a block, a sequence number, an amount without its currency.
ColumnValues = Callable[[random.Random, str, str, int], list[str]]  # (generator, language of the cells, country, rows) -> one cell per row
LANGUAGES = tuple(taxonomy.LANGUAGE_COUNTRIES)
CURRENCIES = {"US": "USD", "CA": "CAD", "QC": "CAD", "GB": "GBP", "IE": "EUR", "AU": "AUD", "FR": "EUR", "BE": "EUR", "CH_FR": "CHF", "CH_DE": "CHF", "ES": "EUR",
              "MX": "MXN", "AR": "ARS", "CO": "COP", "DE": "EUR", "AT": "EUR", "IT": "EUR", "PT": "EUR", "BR": "BRL"}


def _six(text: str) -> dict[str, str]:
    """A label or a list of words in the six languages, from "en|fr|es|de|it|pt"."""
    parts = text.split("|")
    if len(parts) != len(LANGUAGES):
        raise ValueError(f"{text!r} must hold one part for each of {LANGUAGES}")
    return dict(zip(LANGUAGES, parts))


# Phrases that hold a word of the health vocabulary in another sense: (the entity type whose word it is, the domains whose documents
# say such a phrase, the phrase by language). Review of build round 5 and lead decision at gate G2: no sheet held such a word
# without a label (0 of 49 kinds of look-alike), so every "positive", "depression" or "dependency" of a set was a fact about a
# person. The phrase carries the other sense by itself (a ban, a transaction, a storm, a program, a tyre): the writer copies it as
# it stands. A sheet of running text takes one as its look-alike, at a low weight (SENSE_PHRASE_WEIGHT). Each row is one phrase in
# six languages with the health word of that language in it; a row that fails in one language is not here ("cash withdrawal").
SENSE_PHRASE_NAME = "phrase with a word of the health vocabulary in another sense (a thing or a process, not a fact about a person): copy the phrase as it stands"
SENSE_PHRASES = (
    ("tobacco_use", _domains("travel", "real_estate", "workplace", "hr", "community", "education", "retail"),
     _six("smoking ban|interdiction de fumer|prohibición de fumar|Rauchverbot|divieto di fumo|proibição de fumar")),
    ("abortion_or_miscarriage", _domains("banking", "payments", "software", "devops", "support", "crypto"),
     _six("aborted transaction|transaction avortée|transacción abortada|abgebrochene Transaktion|transazione abortita|transação abortada")),
    ("sti_or_hiv_status", _domains("hr", "support", "retail", "marketing", "education", "recruitment", "workplace"),
     _six("positive feedback|retour positif|respuesta positiva|positive Rückmeldung|riscontro positivo|resposta positiva")),
    ("mental_health_condition", _domains("travel", "media", "insurance", "logistics", "utilities"),
     _six("tropical depression|dépression tropicale|depresión tropical|tropische Depression|depressione tropicale|depressão tropical")),
    ("diagnosis_or_condition", _domains("it_helpdesk", "security", "software", "support", "devops"),
     _six("computer virus|virus informatique|virus informático|Computervirus|virus informatico|vírus de computador")),
    ("procedure_or_surgery", _domains("investment", "banking", "company_registry", "media", "crypto"),
     _six("capital injection|injection de capital|inyección de capital|Kapitalspritze|iniezione di capitale|injeção de capital")),
    ("addiction_or_dependence", _domains("software", "devops", "llm_ops", "it_helpdesk", "security"),
     _six("software dependency|dépendance logicielle|dependencia de software|Softwareabhängigkeit|dipendenza software|dependência de software")),
    ("lab_result_or_vital", _domains("automotive", "logistics", "travel", "insurance"),
     _six("tyre pressure|pression des pneus|presión de los neumáticos|Reifendruck|pressione degli pneumatici|pressão dos pneus")),
    ("lab_result_or_vital", _domains("logistics", "retail", "smart_home", "real_estate", "research", "utilities"),
     _six("room temperature|température ambiante|temperatura ambiente|Raumtemperatur|temperatura ambiente|temperatura ambiente")),
)
if any(taxonomy.family(taxonomy.ENTITY[looks_like].label_class) != taxonomy.family("HEALTH_CONDITION") for looks_like, _, _ in SENSE_PHRASES):
    raise ValueError("SENSE_PHRASES names an entity type that is no health fact")


def _each(make: Callable[[random.Random, str], str]) -> ColumnValues:
    """A column whose cells are drawn one by one."""
    return lambda rng, lang, country, rows: [make(rng, lang) for _ in range(rows)]


def _words(text: str) -> ColumnValues:
    """A column of words: one of the words of the language in each cell ("yes,no|oui,non|...")."""
    choices = {lang: tuple(words.split(",")) for lang, words in _six(text).items()}
    return _each(lambda rng, lang: rng.choice(choices[lang]))


def _distinct(text: str) -> ColumnValues:
    """A column of words in which each row names another thing (the subjects of a transcript): no word twice while the language has more."""
    choices = {lang: tuple(words.split(",")) for lang, words in _six(text).items()}
    return lambda rng, lang, country, rows: [word for _ in range(-(-rows // len(choices[lang]))) for word in rng.sample(choices[lang], len(choices[lang]))][:rows]


def _codes(*codes: str) -> ColumnValues:
    """A column of codes that every language writes the same."""
    return _each(lambda rng, lang: rng.choice(codes))


def _number(low: int, high: int, form: str = "{}") -> ColumnValues:
    return _each(lambda rng, lang: form.format(rng.randint(low, high)))


def _decimal(low: float, high: float, digits: int) -> ColumnValues:
    return _each(lambda rng, lang: f"{rng.uniform(low, high):.{digits}f}")


def _same(*codes: str) -> ColumnValues:
    """A column that says the same in every row: the unit of the readings of one meter."""
    return lambda rng, lang, country, rows: [rng.choice(codes)] * rows


def _row_numbers(rng: random.Random, lang: str, country: str, rows: int) -> list[str]:
    return [str(1 + row) for row in range(rows)]


def _sequence_numbers(rng: random.Random, lang: str, country: str, rows: int) -> list[str]:
    """The sequence numbers of the records of an export: a counter of the file, 6 digits with leading zeros from a low start, one
    after the other (pilot 5: a cell of 12 digits from a random start read as a reference beside the labelled reference column;
    19 of 47 such sheets were rejected through the reviewer)."""
    first = rng.randint(1, 4000)
    return [f"{first + row:06d}" for row in range(rows)]


def _currency(rng: random.Random, lang: str, country: str, rows: int) -> list[str]:
    return [CURRENCIES[country]] * rows


PLAIN_CELL = "PLAIN_CELL"  # no class of the taxonomy: the mark of the place of a cell of a plain column among the pieces of a block (_PlainField)
if PLAIN_CELL in taxonomy.CLASS:
    raise ValueError("PLAIN_CELL is a class of the taxonomy")


@dataclass(frozen=True)
class _PlainField(wide_render.Field):
    """A cell of a column that is not personal data (PLAIN_COLUMNS). The block writes it as every cell without a label (its value is a
    str), and gives its place back as a piece of the class PLAIN_CELL, so that the sheet can say where the cell stands (Block.plain,
    lead item C15). `entity_type` holds the English header of the column, not a type of the taxonomy."""

    @property
    def parts(self) -> tuple[makers.Part, ...]:
        return (makers.Part(0, len(self.text), PLAIN_CELL, self.entity_type),) if self.text else ()


class PlainColumn(NamedTuple):
    labels: dict[str, str]  # language -> the header of the column; a file with English keys takes the English one
    values: ColumnValues
    where: frozenset[str]  # the document types and the domains whose lists hold the column; empty: a list of any kind
    place: str = ""  # "first": before the other columns (the number of the row); "last": after them (a status); "": among the facts of the document
    keyed: bool = True  # False: the label has no key form (No.): the column stands only in a list with labels in words


def _column(labels: str, values: ColumnValues, *where: str, place: str = "", keyed: bool = True) -> PlainColumn:
    unknown = set(where) - set(taxonomy.DOCUMENT) - set(taxonomy.DOMAIN)
    if unknown or place not in ("", "first", "last"):
        raise ValueError(f"the column {labels!r} names a document type or a domain that the taxonomy does not have, or an unknown place: {sorted(unknown)}")
    return PlainColumn(_six(labels), values, frozenset(where), place, keyed)


_YES_NO = "yes,no|oui,non|sí,no|ja,nein|sì,no|sim,não"
_CONDITION = "good,fair,worn,new|bon,moyen,usagé,neuf|bueno,regular,desgastado,nuevo|gut,mittel,abgenutzt,neu|buono,discreto,usurato,nuovo|bom,razoável,gasto,novo"
_GOODS_LISTS = ("retail_price_list", "retail_product_feed_xml", "retail_product_api_response", "pharmacy_stock_list", "automotive_parts_catalogue",
                "logistics_inventory_export", "logistics_pick_list")
PLAIN_COLUMNS = (
    # a list of any kind
    _column("No.|N°|N.º|Nr.|N.|N.º", _row_numbers, place="first", keyed=False),
    _column("Status|Statut|Estado|Status|Stato|Estado",
            _words("active,inactive,pending,archived|actif,inactif,en attente,archivé|activo,inactivo,pendiente,archivado|aktiv,inaktiv,offen,archiviert|"
                   "attivo,inattivo,in attesa,archiviato|ativo,inativo,pendente,arquivado"), place="last"),
    _column("Checked|Vérifié|Verificado|Geprüft|Verificato|Verificado", _words(_YES_NO), place="last"),
    # health and care
    _column("Dose|Dose|Dosis|Dosis|Dose|Dose", _row_numbers, "health_vaccination_record", place="first"),
    _column("Site|Site|Zona|Stelle|Sede|Local", _words("left arm,right arm|bras gauche,bras droit|brazo izquierdo,brazo derecho|linker Arm,rechter Arm|"
                                                       "braccio sinistro,braccio destro|braço esquerdo,braço direito"), "health_vaccination_record"),
    _column("Route|Voie|Vía|Applikation|Via|Via", _codes("p.o.", "i.v.", "s.c.", "i.m."), "health_medication_administration_record"),
    _column("Bed|Lit|Cama|Bett|Letto|Cama", _number(1, 36), "health_ward_bed_list", place="first"),
    _column("Status|Statut|Estado|Status|Stato|Estado", _words("final,preliminary,corrected|validé,provisoire,corrigé|final,preliminar,corregido|"
                                                               "endgültig,vorläufig,korrigiert|definitivo,preliminare,corretto|final,preliminar,corrigido"),
            "health_lab_report", place="last"),
    _column("Sample|Échantillon|Muestra|Probe|Campione|Amostra",
            _words("serum,plasma,whole blood,urine|sérum,plasma,sang total,urine|suero,plasma,sangre total,orina|Serum,Plasma,Vollblut,Urin|"
                   "siero,plasma,sangue intero,urina|soro,plasma,sangue total,urina"), "research_biobank_manifest"),
    _column("Qty|Qté|Cant.|Anzahl|Q.tà|Qtd.", _number(1, 4), "health_patient_bill", "insurance_explanation_of_benefits"),
    _column("Covered|Pris en charge|Cubierto|Erstattet|Coperto|Comparticipado", _words(_YES_NO), "health_patient_bill", "insurance_explanation_of_benefits"),
    _column("Repeat|Renouvelable|Renovable|Dauerrezept|Ripetibile|Renovável", _words(_YES_NO), "pharmacy_patient_export"),
    _column("Delivery|Livraison|Entrega|Lieferung|Consegna|Entrega", _words("pickup,home delivery|retrait,domicile|recogida,domicilio|Abholung,Botendienst|"
                                                                             "ritiro,domicilio|levantamento,domicílio"), "pharmacy_patient_export"),
    # money
    _column("Currency|Devise|Divisa|Währung|Valuta|Moeda", _currency, "banking_statement", "payments_subscription_export", "nonprofit_donor_export",
            "investment_brokerage_statement", "payroll_expense_claim", "payments_invoice", "company_purchase_order"),
    _column("Type|Type|Tipo|Art|Tipo|Tipo",
            _words("card payment,transfer,direct debit,standing order|paiement carte,virement,prélèvement,virement permanent|"
                   "pago con tarjeta,transferencia,domiciliación,orden permanente|Kartenzahlung,Überweisung,Lastschrift,Dauerauftrag|"
                   "pagamento carta,bonifico,addebito diretto,ordine permanente|pagamento com cartão,transferência,débito direto,ordem permanente"),
            "banking_statement"),
    _column("Account type|Type de compte|Tipo de cuenta|Kontoart|Tipo di conto|Tipo de conta",
            _words("credit card,mortgage,car loan,overdraft|carte de crédit,prêt immobilier,crédit auto,découvert|tarjeta de crédito,hipoteca,préstamo de coche,"
                   "descubierto|Kreditkarte,Hypothek,Autokredit,Dispo|carta di credito,mutuo,prestito auto,scoperto|cartão de crédito,crédito habitação,"
                   "crédito automóvel,descoberto"), "banking_credit_report"),
    _column("Plan|Formule|Plan|Tarif|Piano|Plano", _codes("Basic", "Plus", "Premium", "Family"), "payments_subscription_export", "telecom_tariff_sheet"),
    _column("Billing|Facturation|Facturación|Abrechnung|Fatturazione|Faturação",
            _words("monthly,quarterly,yearly|mensuelle,trimestrielle,annuelle|mensual,trimestral,anual|monatlich,vierteljährlich,jährlich|mensile,trimestrale,annuale|"
                   "mensal,trimestral,anual"), "payments_subscription_export", "nonprofit_donor_export"),
    _column("Gifts|Dons|Donativos|Spenden|Donazioni|Donativos", _number(1, 40), "nonprofit_donor_export"),
    _column("Seq. no.|N° de séquence|N.º de secuencia|Lfd. Nr.|N. sequenza|N.º de sequência", _sequence_numbers, "crypto_tax_report",
            "payments_subscription_export", "payments_settlement_report"),
    _column("Amount|Montant|Importe|Betrag|Importo|Montante", _decimal(1, 2500, 2), "crypto_tax_report", "payments_subscription_export",
            "payments_settlement_report"),  # without its currency: no label (D40 N4)
    _column("Tx hash|Hash de transaction|Hash de transacción|Transaktions-Hash|Hash transazione|Hash da transação",
            _each(lambda rng, lang: f"0x{common.token(rng, HEX, 64)}"), "crypto_tax_report"),
    _column("Coin|Actif|Activo|Coin|Asset|Ativo", _codes("BTC", "ETH", "SOL", "ADA", "XRP", "USDT"), "crypto_tax_report", "crypto_block_explorer_page"),
    _column("Type|Type|Tipo|Art|Tipo|Tipo", _words("buy,sell,transfer|achat,vente,transfert|compra,venta,transferencia|Kauf,Verkauf,Transfer|acquisto,vendita,"
                                                   "trasferimento|compra,venda,transferência"), "crypto_tax_report", "investment_brokerage_statement"),
    _column("Quantity|Quantité|Cantidad|Menge|Quantità|Quantidade", _decimal(0.001, 3.5, 4), "crypto_tax_report"),
    _column("Quantity|Quantité|Cantidad|Stück|Quantità|Quantidade", _number(1, 400), "investment_brokerage_statement"),
    _column("Block|Bloc|Bloque|Block|Blocco|Bloco", _number(700_000, 900_000), "crypto_block_explorer_page", "crypto_tax_report"),
    _column("Confirmations|Confirmations|Confirmaciones|Bestätigungen|Conferme|Confirmações", _number(1, 900), "crypto_block_explorer_page"),
    _column("Months|Mois|Meses|Monate|Mesi|Meses", _number(1, 12), "public_pension_statement", "investment_pension_fund_statement"),
    _column("Code|Code|Código|Lohnart|Codice|Código", _number(1000, 9990), "payroll_payslip", "payroll_register"),
    _column("Pay element|Rubrique|Concepto|Bezeichnung|Voce|Rubrica",
            _distinct("basic pay,overtime,bonus,holiday pay,allowance,sick pay,commission,back pay|salaire de base,heures supplémentaires,prime,congés payés,"
                      "indemnité,maintien de salaire,commission,rappel|salario base,horas extra,bono,vacaciones,plus,baja,comisión,atrasos|Grundgehalt,Überstunden,"
                      "Prämie,Urlaubsgeld,Zulage,Lohnfortzahlung,Provision,Nachzahlung|paga base,straordinario,premio,ferie,indennità,malattia,provvigione,arretrati|"
                      "vencimento base,horas extra,prémio,férias,abono,baixa,comissão,retroativos"), "payroll_payslip", place="first"),
    _column("Hours|Heures|Horas|Stunden|Ore|Horas", _number(20, 173), "payroll_payslip", "payroll_register", "hr_shift_roster"),
    _column("Weekly hours|Heures hebdo|Horas semanales|Wochenstunden|Ore settimanali|Horas semanais", _codes("20", "25", "30", "35", "38.5", "40"),
            "hr_master_data_export", "payroll_register"),
    _column("Category|Catégorie|Categoría|Kategorie|Categoria|Categoria",
            _words("travel,hotel,meals,taxi,parking|transport,hôtel,repas,taxi,parking|viaje,hotel,comidas,taxi,aparcamiento|Fahrt,Hotel,Verpflegung,Taxi,Parken|"
                   "viaggio,hotel,pasti,taxi,parcheggio|viagem,hotel,refeições,táxi,estacionamento"), "payroll_expense_claim"),
    _column("Receipt|Justificatif|Justificante|Beleg|Ricevuta|Recibo", _words(_YES_NO), "payroll_expense_claim"),
    _column("Transactions|Transactions|Operaciones|Transaktionen|Transazioni|Transações", _number(4, 800), "payments_settlement_report"),
    _column("Card scheme|Réseau|Red|Kartenmarke|Circuito|Bandeira", _codes("Visa", "Mastercard", "Amex", "Maestro"), "payments_settlement_report"),
    _column("Rate|Taux|Tipo|Satz|Aliquota|Taxa", _number(1, 45, "{} %"), "tax_guidance_page", "banking_rate_table"),
    _column("Code|Code|Código|Code|Codice|Código", _each(_filled("@##", "##.#", "@#")), "tax_guidance_page", "banking_rate_table", "public_open_data_table"),
    _column("Legal form|Forme juridique|Forma jurídica|Rechtsform|Forma giuridica|Forma jurídica",
            _words("Ltd,PLC,LLP|SARL,SAS,SA|SL,SA,SLU|GmbH,AG,KG|SRL,SPA,SNC|Lda,SA,Unipessoal"), "company_register_bulk_extract"),
    _column("Status|Statut|Estado|Status|Stato|Estado", _words("active,dissolved,in liquidation|active,radiée,en liquidation|activa,disuelta,en liquidación|"
                                                               "aktiv,gelöscht,in Liquidation|attiva,cessata,in liquidazione|ativa,dissolvida,em liquidação"),
            "company_register_bulk_extract", place="last"),
    # work
    _column("Shift|Poste|Turno|Schicht|Turno|Turno", _words("early,late,night|matin,après-midi,nuit|mañana,tarde,noche|Früh,Spät,Nacht|mattina,pomeriggio,notte|"
                                                            "manhã,tarde,noite"), "hr_shift_roster", "health_medication_administration_record"),
    _column("Floor|Étage|Planta|Etage|Piano|Piso", _number(0, 9), "hr_staff_directory"),
    _column("Stage|Étape|Fase|Stufe|Fase|Fase",
            _words("applied,screening,interview,offer|candidature,présélection,entretien,offre|solicitud,preselección,entrevista,oferta|"
                   "Bewerbung,Vorauswahl,Gespräch,Angebot|candidatura,preselezione,colloquio,offerta|candidatura,triagem,entrevista,proposta"), "recruitment_ats_export"),
    _column("Source|Source|Fuente|Quelle|Fonte|Origem",
            _words("job board,referral,website,agency|site d'emploi,cooptation,site web,cabinet|portal de empleo,recomendación,web,agencia|"
                   "Jobbörse,Empfehlung,Website,Agentur|portale lavoro,segnalazione,sito web,agenzia|portal de emprego,indicação,site,agência"), "recruitment_ats_export"),
    _column("Status|Statut|Estado|Status|Stato|Estado",
            _words("to do,in progress,done,blocked|à faire,en cours,terminé,bloqué|pendiente,en curso,hecho,bloqueado|offen,in Arbeit,erledigt,blockiert|"
                   "da fare,in corso,fatto,bloccato|a fazer,em curso,concluído,bloqueado"), "workplace_task_board_export", place="last"),
    _column("Story points|Points|Puntos|Story Points|Punti|Pontos", _codes("1", "2", "3", "5", "8"), "workplace_task_board_export"),
    _column("Type|Type|Tipo|Art|Tipo|Tipo", _words("joiner,leaver|entrée,sortie|alta,baja|Eintritt,Austritt|ingresso,uscita|entrada,saída"),
            "compliance_joiner_leaver_list"),
    _column("Purpose|Motif|Motivo|Anlass|Motivo|Motivo",
            _words("meeting,delivery,interview,maintenance|réunion,livraison,entretien,maintenance|reunión,entrega,entrevista,mantenimiento|"
                   "Besprechung,Lieferung,Vorstellungsgespräch,Wartung|riunione,consegna,colloquio,manutenzione|reunião,entrega,entrevista,manutenção"),
            "company_visitor_log"),
    # accounts, devices and logs
    _column("MFA|MFA|MFA|MFA|MFA|MFA", _words("enabled,disabled|activée,désactivée|activado,desactivado|aktiv,inaktiv|attiva,disattiva|ativo,inativo"),
            "compliance_user_access_listing", "security_access_review"),
    _column("Logins|Connexions|Accesos|Anmeldungen|Accessi|Acessos", _number(0, 400), "compliance_user_access_listing", "education_lms_export"),
    _column("Decision|Décision|Decisión|Entscheidung|Decisione|Decisão", _words("keep,remove|conserver,retirer|mantener,retirar|behalten,entziehen|mantenere,revocare|"
                                                                               "manter,remover"), "security_access_review", place="last"),
    _column("OS|OS|SO|OS|SO|SO", _codes("Android 14", "iOS 17", "Windows 11", "macOS 14", "Android 13", "iOS 16"), "it_helpdesk_mdm_export"),
    _column("Compliant|Conforme|Conforme|Konform|Conforme|Conforme", _words(_YES_NO), "it_helpdesk_mdm_export", place="last"),
    _column("Result|Résultat|Resultado|Ergebnis|Esito|Resultado", _words("granted,denied|accordé,refusé|concedido,denegado|gewährt,verweigert|consentito,negato|"
                                                                        "concedido,negado"), "security_badge_access_log", place="last"),
    _column("Direction|Sens|Sentido|Richtung|Direzione|Sentido", _words("in,out|entrée,sortie|entrada,salida|Eingang,Ausgang|entrata,uscita|entrada,saída"),
            "security_badge_access_log"),
    _column("Door|Porte|Puerta|Tür|Porta|Porta",
            _words("Main entrance,Server room,Loading bay,Car park,Lab 2|Entrée principale,Salle serveurs,Quai de livraison,Parking,Labo 2|"
                   "Entrada principal,Sala de servidores,Muelle de carga,Aparcamiento,Laboratorio 2|Haupteingang,Serverraum,Laderampe,Tiefgarage,Labor 2|"
                   "Ingresso principale,Sala server,Banchina di carico,Parcheggio,Laboratorio 2|Entrada principal,Sala de servidores,Cais de carga,Estacionamento,"
                   "Laboratório 2"), "security_badge_access_log"),
    _column("Confidence|Confiance|Confianza|Konfidenz|Confidenza|Confiança", _number(50, 100), "security_threat_intel_list"),
    _column("Type|Type|Tipo|Typ|Tipo|Tipo", _codes("C2", "phishing", "scanner", "botnet", "malware"), "security_threat_intel_list"),
    _column("Device type|Type d'appareil|Tipo de dispositivo|Gerätetyp|Tipo di dispositivo|Tipo de dispositivo",
            _words("mobile,desktop,tablet|mobile,ordinateur,tablette|móvil,ordenador,tableta|Mobil,Desktop,Tablet|mobile,desktop,tablet|telemóvel,computador,tablet"),
            "adtech_segment_file", "adtech_browser_history_export"),
    _column("Visits|Visites|Visitas|Besuche|Visite|Visitas", _number(1, 40), "adtech_browser_history_export", "adtech_segment_file"),
    _column("Transition|Transition|Transición|Übergang|Transizione|Transição", _codes("link", "typed", "reload", "form_submit"), "adtech_browser_history_export"),
    _column("Consent|Consentement|Consentimiento|Einwilligung|Consenso|Consentimento", _words(_YES_NO), "adtech_segment_file", "marketing_mailing_list",
            "research_recruitment_list"),
    _column("Folder|Dossier|Carpeta|Ordner|Cartella|Pasta",
            _words("Personal,Work,Banking,Shopping|Personnel,Travail,Banque,Achats|Personal,Trabajo,Banco,Compras|Privat,Arbeit,Bank,Shopping|"
                   "Personale,Lavoro,Banca,Acquisti|Pessoal,Trabalho,Banco,Compras"), "it_helpdesk_password_export"),
    _column("Favourite|Favori|Favorito|Favorit|Preferito|Favorito", _words(_YES_NO), "it_helpdesk_password_export", "family_address_book"),
    _column("Rating|Note|Valoración|Bewertung|Valutazione|Avaliação", _number(1, 5), "support_chatbot_log", "support_crm_export"),
    _column("Status|Statut|Estado|Status|Stato|Estado",
            _words("open,pending,solved,closed|ouvert,en attente,résolu,fermé|abierto,pendiente,resuelto,cerrado|offen,wartend,gelöst,geschlossen|"
                   "aperto,in attesa,risolto,chiuso|aberto,pendente,resolvido,fechado"), "support_crm_export", "support_chatbot_log", place="last"),
    _column("Priority|Priorité|Prioridad|Priorität|Priorità|Prioridade", _words("low,normal,high|basse,normale,haute|baja,normal,alta|niedrig,normal,hoch|"
                                                                               "bassa,normale,alta|baixa,normal,alta"), "support_crm_export", "workplace_task_board_export"),
    _column("Tokens|Tokens|Tokens|Tokens|Token|Tokens", _number(40, 900), "llm_finetuning_jsonl_rows"),
    _column("Messages|Messages|Mensajes|Nachrichten|Messaggi|Mensagens", _number(1, 60), "gaming_community_export", "support_chatbot_log"),
    _column("Speed|Vitesse|Velocidad|Geschwindigkeit|Velocità|Velocidade", _number(0, 110), "logistics_telematics_record"),
    _column("Heading|Cap|Rumbo|Kurs|Direzione|Rumo", _number(0, 359), "logistics_telematics_record"),
    _column("Ignition|Contact|Encendido|Zündung|Accensione|Ignição", _words("on,off|oui,non|sí,no|ein,aus|on,off|ligada,desligada"), "logistics_telematics_record"),
    _column("State|État|Estado|Zustand|Stato|Estado", _codes("ok", "degraded", "down", "maintenance"), "devops_status_api_response", place="last"),
    _column("Latency (ms)|Latence (ms)|Latencia (ms)|Latenz (ms)|Latenza (ms)|Latência (ms)", _number(4, 900), "devops_status_api_response"),
    _column("License|Licence|Licencia|Lizenz|Licenza|Licença", _codes("MIT", "Apache-2.0", "BSD-3-Clause", "ISC", "GPL-3.0"), "software_package_manifest"),
    _column("Band|Bande|Banda|Band|Banda|Banda", _codes("2.4 GHz", "5 GHz"), "smart_home_router_device_list"),
    _column("Signal|Signal|Señal|Signal|Segnale|Sinal", _number(35, 80, "-{} dBm"), "smart_home_router_device_list"),
    _column("Connection|Connexion|Conexión|Verbindung|Connessione|Ligação", _codes("Wi-Fi", "Ethernet"), "smart_home_router_device_list"),
    _column("Steps|Pas|Pasos|Schritte|Passi|Passos", _number(800, 16_000), "smart_home_fitness_tracker_export"),
    _column("Activity|Activité|Actividad|Aktivität|Attività|Atividade", _words("run,walk,ride,swim|course,marche,vélo,natation|carrera,caminata,bici,natación|"
                                                                              "Laufen,Gehen,Rad,Schwimmen|corsa,camminata,bici,nuoto|corrida,caminhada,bicicleta,natação"),
            "smart_home_fitness_tracker_export"),
    _column("Duration (min)|Durée (min)|Duración (min)|Dauer (Min.)|Durata (min)|Duração (min)", _number(10, 600), "smart_home_fitness_tracker_export",
            "automotive_parking_invoice"),
    # school
    _column("Group|Groupe|Grupo|Gruppe|Gruppo|Grupo", _codes("A", "B", "C", "D"), "education_class_roster", "education_exam_results", "education_childcare_pickup_list"),
    _column("Attendance|Assiduité|Asistencia|Anwesenheit|Frequenza|Assiduidade", _number(70, 100, "{} %"), "education_class_roster"),
    _column("Progress|Progression|Progreso|Fortschritt|Avanzamento|Progresso", _number(5, 100, "{} %"), "education_lms_export"),
    _column("Credits|Crédits|Créditos|Leistungspunkte|Crediti|Créditos", _codes("2", "3", "4", "5", "6", "8", "10"), "education_transcript"),
    _column("Subject|Matière|Asignatura|Fach|Materia|Disciplina",
            _distinct("Mathematics,History,Physics,Biology,Chemistry,Geography,Music|Mathématiques,Histoire,Physique,Biologie,Chimie,Géographie,Musique|"
                   "Matemáticas,Historia,Física,Biología,Química,Geografía,Música|Mathematik,Geschichte,Physik,Biologie,Chemie,Geografie,Musik|"
                   "Matematica,Storia,Fisica,Biologia,Chimica,Geografia,Musica|Matemática,História,Física,Biologia,Química,Geografia,Música"),
            "education_transcript", place="first"),
    _column("Week|Semaine|Semana|Woche|Settimana|Semana", _row_numbers, "education_syllabus", place="first"),
    _column("Room|Salle|Aula|Raum|Aula|Sala", _each(_filled("@###", "@ ##", "###")), "education_syllabus", "education_exam_results"),
    # travel and transport
    _column("Seat|Siège|Asiento|Sitz|Posto|Lugar", _each(_filled("##@")), "travel_passenger_manifest"),
    _column("Bags|Bagages|Maletas|Gepäck|Bagagli|Malas", _number(0, 3), "travel_passenger_manifest", "travel_rooming_list"),
    _column("Room type|Type de chambre|Tipo de habitación|Zimmertyp|Tipo di camera|Tipo de quarto",
            _words("single,double,twin|simple,double,twin|individual,doble,dos camas|Einzel,Doppel,Zweibett|singola,doppia,due letti|individual,duplo,twin"),
            "travel_rooming_list"),
    _column("Nights|Nuits|Noches|Nächte|Notti|Noites", _number(1, 14), "travel_rooming_list"),
    _column("Board|Pension|Régimen|Verpflegung|Trattamento|Regime", _codes("BB", "HB", "FB", "AI"), "travel_rooming_list"),
    _column("Platform|Voie|Vía|Gleis|Binario|Linha", _number(1, 14), "travel_timetable", "travel_departure_board_response"),
    _column("Status|Statut|Estado|Status|Stato|Estado",
            _words("on time,delayed,cancelled|à l'heure,retardé,supprimé|en hora,retrasado,cancelado|pünktlich,verspätet,fällt aus|in orario,in ritardo,cancellato|"
                   "a horas,atrasado,cancelado"), "travel_timetable", "travel_departure_board_response", place="last"),
    _column("Stop|Arrêt|Parada|Stopp|Fermata|Paragem", _row_numbers, "logistics_route_sheet", place="first"),
    _column("Parcels|Colis|Bultos|Pakete|Colli|Volumes", _number(1, 6), "logistics_route_sheet"),
    _column("Window|Créneau|Franja|Zeitfenster|Fascia|Janela", _codes("8-10", "10-12", "12-14", "14-16", "16-18"), "logistics_route_sheet"),
    _column("Driving (h)|Conduite (h)|Conducción (h)|Lenkzeit (h)|Guida (h)|Condução (h)", _codes("3.5", "4", "4.5", "6", "7.5", "8", "9"), "logistics_driver_log"),
    _column("Rest (h)|Repos (h)|Descanso (h)|Ruhezeit (h)|Riposo (h)|Descanso (h)", _codes("9", "10", "11", "12"), "logistics_driver_log"),
    _column("Km|Km|Km|Km|Km|Km", _number(80, 720), "logistics_driver_log"),
    _column("Car park|Parking|Aparcamiento|Parkhaus|Parcheggio|Parque", _codes("P1", "P2", "P3", "P+R"), "automotive_parking_invoice"),
    _column("Bin|Emplacement|Ubicación|Lagerplatz|Ubicazione|Localização", _each(_filled("@-##-##", "##-@-#")), "logistics_pick_list", "logistics_inventory_export",
            "pharmacy_stock_list"),
    _column("Unit|Unité|Unidad|Einheit|Unità|Unidade", _words("pcs,box,pack,pallet|pce,carton,lot,palette|ud.,caja,pack,palé|Stk.,Karton,Pack,Palette|"
                                                              "pz.,scatola,conf.,pallet|un.,caixa,emb.,palete"), *_GOODS_LISTS, "payments_invoice", "company_purchase_order"),
    _column("Stock|Stock|Stock|Bestand|Giacenza|Stock", _number(0, 900), *_GOODS_LISTS),
    _column("Pack size|Conditionnement|Envase|Packungsgröße|Confezione|Embalagem", _codes("10", "20", "28", "30", "50", "100"), "pharmacy_stock_list"),
    # courts, police and offices
    _column("Room|Salle|Sala|Saal|Aula|Sala", _number(1, 14), "legal_docket"),
    _column("Status|Statut|Estado|Status|Stato|Estado", _words("listed,adjourned,closed|fixé,renvoyé,clos|señalado,aplazado,cerrado|terminiert,vertagt,erledigt|"
                                                               "fissato,rinviato,chiuso|marcado,adiado,encerrado"), "legal_docket", place="last"),
    _column("Cell|Cellule|Celda|Zelle|Cella|Cela", _number(1, 24), "police_custody_record"),
    _column("Meals|Repas|Comidas|Mahlzeiten|Pasti|Refeições", _number(0, 3), "police_custody_record"),
    _column("Checks|Rondes|Controles|Kontrollen|Controlli|Rondas", _number(1, 12), "police_custody_record"),
    _column("Slot|Créneau|Turno|Zeitfenster|Fascia|Turno", _words("morning,afternoon|matin,après-midi|mañana,tarde|Vormittag,Nachmittag|mattina,pomeriggio|manhã,tarde"),
            "police_prison_visit_list"),
    _column("Table|Table|Mesa|Tisch|Tavolo|Mesa", _number(1, 20), "police_prison_visit_list", "family_wedding_guest_list"),
    _column("Cases|Faits|Casos|Fälle|Casi|Casos", _number(3, 900), "police_crime_statistics"),
    _column("Cleared|Élucidés|Esclarecidos|Aufgeklärt|Risolti|Esclarecidos", _number(0, 400), "police_crime_statistics"),
    _column("Count|Nombre|Número|Anzahl|Numero|Número", _number(1, 5000), "public_open_data_table"),
    _column("Postal vote|Vote par correspondance|Voto por correo|Briefwahl|Voto per posta|Voto por correspondência", _words(_YES_NO), "public_electoral_register"),
    _column("Renewals|Prolongations|Renovaciones|Verlängerungen|Rinnovi|Renovações", _number(0, 3), "public_library_loan_record"),
    _column("Media|Support|Soporte|Medium|Supporto|Suporte", _words("book,DVD,audiobook,magazine|livre,DVD,livre audio,revue|libro,DVD,audiolibro,revista|"
                                                                    "Buch,DVD,Hörbuch,Zeitschrift|libro,DVD,audiolibro,rivista|livro,DVD,audiolivro,revista"),
            "public_library_loan_record"),
    # clubs, families and events
    _column("Reply|Réponse|Respuesta|Antwort|Risposta|Resposta", _words("yes,no,maybe|oui,non,peut-être|sí,no,quizá|ja,nein,vielleicht|sì,no,forse|sim,não,talvez"),
            "family_wedding_guest_list"),
    _column("Guests|Invités|Acompañantes|Begleitung|Accompagnatori|Acompanhantes", _number(0, 3), "family_wedding_guest_list"),
    _column("Ticket|Billet|Entrada|Ticket|Biglietto|Bilhete", _words("standard,VIP,day pass|standard,VIP,journée|general,VIP,un día|Standard,VIP,Tageskarte|"
                                                                     "standard,VIP,giornaliero|normal,VIP,diário"), "marketing_attendee_list"),
    _column("Checked in|Présent|Asistió|Eingecheckt|Presente|Presente", _words(_YES_NO), "marketing_attendee_list", place="last"),
    _column("Shirt no.|N° de maillot|Dorsal|Trikotnr.|N. maglia|N.º da camisola", _number(1, 30), "community_match_sheet", place="first"),
    _column("Starter|Titulaire|Titular|Startelf|Titolare|Titular", _words(_YES_NO), "community_match_sheet"),
    _column("Newsletter|Bulletin|Boletín|Rundbrief|Bollettino|Boletim", _words(_YES_NO), "community_membership_roll", "nonprofit_donor_export", "marketing_mailing_list"),
    _column("Dues paid|Cotisation à jour|Cuota al día|Beitrag bezahlt|Quota versata|Quota em dia", _words(_YES_NO), "community_membership_roll"),
    _column("Page|Page|Hoja|Blatt|Foglio|Folha", _number(1, 40), "community_petition_signature_list"),
    _column("Group|Groupe|Grupo|Gruppe|Gruppo|Grupo", _words("family,friends,work,neighbours|famille,amis,travail,voisins|familia,amigos,trabajo,vecinos|"
                                                             "Familie,Freunde,Arbeit,Nachbarn|famiglia,amici,lavoro,vicini|família,amigos,trabalho,vizinhos"),
            "family_address_book"),
    _column("Platform|Plateforme|Plataforma|Plattform|Piattaforma|Plataforma", _codes("PC", "PS5", "Xbox", "Switch"), "gaming_tournament_roster"),
    _column("Seed|Tête de série|Cabeza de serie|Setzplatz|Testa di serie|Cabeça de série", _number(1, 32), "gaming_tournament_roster"),
    _column("Wins|Victoires|Victorias|Siege|Vittorie|Vitórias", _number(0, 12), "gaming_tournament_roster"),
    # studies
    _column("Arm|Bras|Brazo|Arm|Braccio|Braço", _codes("A", "B", "control"), "research_recruitment_list"),
    _column("Visit|Visite|Visita|Visite|Visita|Visita", _codes("V1", "V2", "V3", "V4"), "research_recruitment_list", "research_biobank_manifest"),
    _column("Volume (µL)|Volume (µL)|Volumen (µL)|Volumen (µL)|Volume (µL)|Volume (µL)", _number(50, 900), "research_biobank_manifest"),
    _column("Box|Boîte|Caja|Box|Scatola|Caixa", _each(_filled("@##", "##-@")), "research_biobank_manifest"),
    _column("Q1|Q1|P1|F1|D1|P1", _number(1, 5), "research_survey_export"),
    _column("Q2|Q2|P2|F2|D2|P2", _number(1, 5), "research_survey_export"),
    _column("Q3|Q3|P3|F3|D3|P3", _number(1, 5), "research_survey_export"),
    # meters and lines
    _column("Room|Pièce|Estancia|Raum|Locale|Divisão",
            _distinct("kitchen,living room,bedroom,bathroom,hall,toilet,balcony,cellar|cuisine,séjour,chambre,salle de bain,entrée,WC,balcon,cave|"
                      "cocina,salón,dormitorio,baño,recibidor,aseo,balcón,trastero|Küche,Wohnzimmer,Schlafzimmer,Bad,Flur,WC,Balkon,Keller|"
                      "cucina,soggiorno,camera,bagno,ingresso,WC,balcone,cantina|cozinha,sala,quarto,casa de banho,hall,WC,varanda,arrecadação"),
            "real_estate_inventory", place="first"),
    _column("Walls|Murs|Paredes|Wände|Pareti|Paredes", _words(_CONDITION), "real_estate_inventory"),
    _column("Floor|Sol|Suelo|Boden|Pavimento|Chão", _words(_CONDITION), "real_estate_inventory"),
    _column("Windows|Fenêtres|Ventanas|Fenster|Finestre|Janelas", _number(0, 3), "real_estate_inventory"),
    _column("Reading|Index|Lectura|Zählerstand|Lettura|Leitura", _decimal(100, 99_999, 1), "utilities_smart_meter_export", "utilities_station_readings"),
    _column("Unit|Unité|Unidad|Einheit|Unità|Unidade", _same("kWh", "m³"), "utilities_smart_meter_export", "utilities_station_readings"),
    _column("Quality|Qualité|Calidad|Qualität|Qualità|Qualidade", _words("measured,estimated|relevé,estimé|real,estimada|gemessen,geschätzt|reale,stimata|real,estimada"),
            "utilities_smart_meter_export", "utilities_station_readings", place="last"),
    _column("Type|Type|Tipo|Art|Tipo|Tipo", _words("voice,SMS,data|voix,SMS,données|voz,SMS,datos|Sprache,SMS,Daten|voce,SMS,dati|voz,SMS,dados"),
            "telecom_call_detail_records", "telecom_itemised_bill"),
    _column("Duration (s)|Durée (s)|Duración (s)|Dauer (s)|Durata (s)|Duração (s)", _number(3, 2400), "telecom_call_detail_records", "telecom_itemised_bill"),
    _column("Data (GB)|Données (Go)|Datos (GB)|Daten (GB)|Dati (GB)|Dados (GB)", _number(1, 100), "telecom_tariff_sheet"),
    _column("Minutes|Minutes|Minutos|Minuten|Minuti|Minutos", _codes("100", "200", "500", "1000"), "telecom_tariff_sheet"),
)
# A file of a fixed schema (an ISO 20022 payment file, a social-security declaration, a feed) and a list of stolen logins hold no column
# of this kind: the schema names every element, and a combo list is "login:password" alone.
NO_PLAIN_COLUMNS = frozenset({"banking_iso20022_file", "payroll_social_declaration", "media_feed_or_sitemap", "security_credential_dump"})
if not NO_PLAIN_COLUMNS <= set(taxonomy.DOCUMENT):
    raise ValueError("NO_PLAIN_COLUMNS names a document type that the taxonomy does not have")
# The type that stands in for a labelled twin (taxonomy.LABELLED_TWINS) in a country where no maker serves it: a type of the same
# class that only its cue tells from the value. The file number of a court has makers in US and DE; the file number of an authority
# ("Az. 4 K 1234/22", "dossier n° ...") is served in FR, IT, ES and GB (gate G2: 20 of 26 sheets with the number of a civil record
# held no neighbour).
TWIN_STAND_INS = {"court_case_number": "authority_file_number"}
if any(taxonomy.ENTITY[twin].label_class != taxonomy.ENTITY[other].label_class for twin, other in TWIN_STAND_INS.items()):
    raise ValueError("TWIN_STAND_INS: a stand-in has the class of the labelled twin that it stands in for")


def labelled_twins(type_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The entity types that can be the labelled neighbour of a value of this type on a sheet of the country, the best first: the type
    that taxonomy.LABELLED_TWINS names, then its stand-in (TWIN_STAND_INS), each where a maker serves it. The sheet takes the first
    that fits its document (_Draft._labelled_twins): the court of a country can have a file number that a registry office never names
    (Italy: only the form of the courts of the European Union)."""
    twin = taxonomy.LABELLED_TWINS[type_id]
    return tuple(other for other in (twin, TWIN_STAND_INS.get(twin)) if other and makers.serves(other, country, lang))


# The field label of a twin without a label that stands in a block (taxonomy.TWINS; _Draft.add_twins), by the name of its kind. The
# kinds of proposal M10 have their label here before taxonomy.TWINS names them (task 3 of package doc-lists: the table and this one
# have two owners, and the check below asks only that every kind of the table has a label). No label reads as the id of a customer.
TWIN_LABELS = {
    NINE_DIGIT_NAME: _six("Batch no.|N° de lot|N.º de lote|Chargennr.|N. lotto|N.º do lote"),
    "request id of a system (a UUID, not the id of a person)": _six("Request ID|ID de requête|ID de solicitud|Anfrage-ID|ID richiesta|ID do pedido"),
    "client id or publishable key of an application (public by design, not a secret)": _six(
        "Application ID|ID de l'application|ID de la aplicación|Anwendungs-ID|ID applicazione|ID da aplicação"),
    "fingerprint of a certificate or of a public key (not a key)": _six(
        "Certificate fingerprint|Empreinte du certificat|Huella del certificado|Zertifikat-Fingerabdruck|Impronta del certificato|Impressão digital do certificado"),
    "encoded block of ordinary data (Base64 of a page cursor or a setting, not a secret)": _six(
        "Page cursor|Curseur de page|Cursor de página|Seiten-Cursor|Cursore di pagina|Cursor da página"),
    "model or lot number of a medical device (the same for every device of the model, not a serial number)": _six(
        "Model no.|N° de modèle|N.º de modelo|Modellnr.|N. modello|N.º do modelo"),
}
if not set(taxonomy.TWINS.values()) <= set(TWIN_LABELS) <= set(LOOKALIKE):
    raise ValueError("TWIN_LABELS must give the field label of every kind of taxonomy.TWINS, and only of kinds of LOOKALIKES")

# The numbers of a bank or trade message, and of a file of articles, that have no label (decisions D40 B2, B4 and N4): the writer writes the message from the tag cues
# of the labelled values and from these plain numbers, each at the place that its name says. Document type -> its numbers: (the name
# for the writer; the entity type whose shape it has; the maker). Each number is a field of that message type alone: a customer
# transfer (MT103) has no statement number and no entry line, a statement has no exchange rate, and no message has a field for the
# batch of a run or for a release code (review of build round 5: 25 of 35 MT103 sheets held the tag :28C: of a statement, and 74 of
# 112 MT940 sheets a release code in the form of EDIFACT). The fields are from memory: no source was opened (decision D43). A plain
# number has no label, so a wrong detail costs no span. No number has 6 or 8 digits alone (the shapes of a date in such a message)
# or passes the card check (_no_card: a control total of 14 digits passed it on 3 of 9 sheets).
# The article master file of a retailer (lead decision B2, answer A5): its columns are an article number, an EAN, a price, a stock, a
# weight and a group of goods, none an entity type; the two types that it lists (the supplier, the country of origin) are not masked.
# Its plain numbers count toward the fewest values of its layout (_plain_numbers), so the layout fixed_width has a document type
# that gives a sheet without a masked value.


def _hex_code(length: int) -> Callable[[random.Random, str], str]:
    """A maker of a code of hex digits in capitals with a letter in it and a digit among its first six characters: never a number of
    6 or 8 digits (the shapes of a date) and never six letters and two more characters (the shape of a BIC)."""
    def make(rng: random.Random, lang: str) -> str:
        while (code := common.token(rng, HEX.upper(), length)).isdigit() or code[:6].isalpha():
            pass
        return code
    return make


# The basic header of a SWIFT message is no plain number (pilot 5: the item "session number and sequence number of the basic
# header" asked for block 1 and gave no bank code for it; 39 of 42 rejects of the MT103 and MT940 sheets came from it). The sheet
# gives the line of blocks 1 and 2 whole, as a labelled value (_Draft.add_swift_header).
_SWIFT_TRAILER = (("checksum of the trailer (block 5: CHK and 12 hex characters)", "transaction_reference", _hex_code(12)),
                  ("authentication code of the trailer (block 5: MAC and 8 hex characters)", "transaction_reference", _hex_code(8)))
MESSAGE_NUMBERS = {
    "banking_swift_mt103": (*_SWIFT_TRAILER,
                            ("exchange rate (tag :36:)", "transaction_reference", lambda rng, lang: f"{rng.randint(0, 1)},{rng.randint(1001, 9989)}")),
    "banking_mt940_statement": (
        ("statement number with its sequence number (tag :28C:)", "transaction_reference", _filled("#####/###", "#####/#####", "###/#")),
        # one entry: 8 of 24 texts of pilot 5 wrote a second "//" reference of their own, which has no item on the sheet
        ("bank reference of one entry (the code after // on one :61: line only)", "transaction_reference", _filled("@@##########@@##", "##########@@@@##", "FT###########")),
        *_SWIFT_TRAILER),
    "banking_bai2_file": (
        ("identification number of the file (record 01)", "transaction_reference", _filled("%####", "%######", "%########")),
        ("control total of an account, of a group or of the file (records 49, 98 and 99)", "transaction_reference",
         _no_card(lambda rng: common.fill(rng, rng.choice(("+%##########", "%###########", "%##############"))))),
        ("number of records of the file with leading zeros (record 99)", "transaction_reference", _filled("0000%##", "000%###"))),
    # the id of the message and of the batch (MsgId, PmtInfId) are references with a label (lead decision B12; add_head_references);
    # the number of transactions is the count of the records of the block (RECORD_COUNTS)
    "banking_iso20022_file": (
        ("control sum of the file (CtrlSum: the sum of all amounts with two decimals, without a currency)", "transaction_reference",
         _filled("%####.##", "%######.##", "%###.##")),),
    "company_edi_order_message": (
        ("interchange control reference (segments UNB and UNZ)", "order_invoice_ticket_number",
         _no_card(lambda rng: common.fill(rng, rng.choice(("%#############", "ME%######", "IC%#########"))))),
        ("message reference number (segments UNH and UNT)", "order_invoice_ticket_number", _filled("ME%#####", "%####", "MSG%######")),
        ("article number of an order line (segment LIN: an EAN-13 with the code EN)", "payment_card_number", _no_card(_ean13))),
    "retail_article_master_file": (
        ("article number of a line (its first column)", "customer_number", _filled("%######", "%########", "ART%#####")),
        ("EAN-13 barcode of an article", "payment_card_number", _no_card(_ean13)),
        ("price of an article with two decimals, without a currency", "monetary_amount", _filled("%.##", "%#.##", "%##.##")),
        ("stock of an article in pieces, with leading zeros", "pin_numeric", _filled("000%#", "00%##", "0%###")),
        ("weight of an article in grams, with leading zeros", "height_or_weight", _filled("00%##", "0%###")),
        ("code of the group of goods of an article", "order_invoice_ticket_number", _filled("WG%##", "WG-%###", "G%###"))),
}
MESSAGE_NUMBER_NOTE = "; it has no label"  # what the sheet adds to the name of such a number, for the writer
# Document type -> (the fewest, the most) such numbers on its sheet: a banking file of a fixed syntax 3 to 8, an EDIFACT order 2 to 5,
# and never more than the fields of the message type (MESSAGE_NUMBERS: 3 or 4 today). An ISO 20022 file holds its control sum and
# the count of its records (RECORD_COUNTS): the syntax has no other number without a label, since the id of the message and of the
# batch are references with a label (lead decision B12). An article master file holds 5 or 6 of its columns: with one labelled
# value (the supplier) it reaches the fewest values of its layout.
MESSAGE_NUMBER_COUNTS = {**{document_id: (3, 8) for document_id in registry_finance.SYNTAX_FILES if taxonomy.DOCUMENT[document_id].domain == "banking"},
                         "banking_iso20022_file": (1, 1), "company_edi_order_message": (2, 5), "retail_article_master_file": (5, 6)}
if set(MESSAGE_NUMBERS) != set(MESSAGE_NUMBER_COUNTS) or any(len(numbers) < MESSAGE_NUMBER_COUNTS[document_id][0] for document_id, numbers in MESSAGE_NUMBERS.items()):
    raise ValueError("MESSAGE_NUMBERS must give every document type of MESSAGE_NUMBER_COUNTS the fewest plain numbers of its sheet")
# Document type -> (the name for the writer, the entity type whose shape it has, the element) of the plain number that counts the
# records of its block. Review of gate G3: the sheet gave "NbOfTxs = 3953" beside a block of 7 transactions. The sheet gives the
# whole element ("<NbOfTxs>7</NbOfTxs>"): a count of one digit alone would stand at many places of the text.
RECORD_COUNTS = {"banking_iso20022_file": ("number of transactions of the file: the element NbOfTxs of the group header, copied as it stands", "transaction_reference",
                                           "<NbOfTxs>{}</NbOfTxs>")}
if not set(RECORD_COUNTS) <= set(registry_finance.XML_RECORDS):
    raise ValueError("RECORD_COUNTS names a document type whose block is no XML file of a fixed syntax")
if not {looks_like for numbers in MESSAGE_NUMBERS.values() for _, looks_like, _ in numbers} <= set(taxonomy.ENTITY) or "company_edi_order_message" not in registry_finance.SYNTAX_FILES:
    raise ValueError("MESSAGE_NUMBERS names an entity type that the taxonomy does not have, or the EDIFACT order is no file of a fixed syntax")


_without_rows = [document_id for document_id, columns in ITEM_COLUMNS.items()
                 if not columns and sum(1 for column in PLAIN_COLUMNS if document_id in column.where) < LEAST_COLUMNS]
if _without_rows:
    raise ValueError(f"a document type without a type for its item rows needs LEAST_COLUMNS columns of its own in PLAIN_COLUMNS: {_without_rows}")


# ---- floors and the open shares of a language ----

@functools.cache
def _holds_lookalike(document_id: str, name: str) -> bool:
    """True if a document of the type has a place for a look-alike of this kind: its name, its notes or its scene say a word of the kind
    (LOOKALIKE_WORDS). The place of the scene is not read: "a delivery company" gave a fleet record an article number."""
    document = taxonomy.DOCUMENT[document_id]
    return LOOKALIKE_WORDS[name].search(f"{document.name} {document.notes} {taxonomy.SCENE[document_id].topic}".lower()) is not None


@functools.cache
def served_types(lang: str) -> dict[str, tuple[str, ...]]:
    """Entity type -> the countries of the language whose documents can hold a sheet value of it (a maker serves it there)."""
    countries = taxonomy.LANGUAGE_COUNTRIES[lang]
    serving = {type_id: tuple(country for country in countries if makers.serves(type_id, country, lang)) for type_id in makers.MAKERS}
    return {type_id: where for type_id, where in serving.items() if where}


@functools.cache
def _has_national_type(label_class: str, country: str, lang: str) -> bool:
    """True if a maker serves a national type of the class in the country: a type of some countries (EntityType.countries). A type of
    every country is none (the number of a visa, the member number of a health insurer)."""
    return any(taxonomy.ENTITY[type_id].countries and taxonomy.ENTITY[type_id].label_class == label_class and country in where
               for type_id, where in served_types(lang).items())


@functools.cache
def type_shares(lang: str) -> dict[str, float]:
    """Entity type -> the most that it gets of the values of its class in a language, for the types with a share of their own: the
    types that are rare in real documents (RARE_TYPE_SHARE), and each generic number of another country (GENERIC_TYPES) that the
    language serves beside a national type of its class: the share of the countries of the language that serve no national type
    of the class (a type of some countries: EntityType.countries), between GENERIC_TYPE_SHARE and TOP_TYPE_SHARE."""
    serving, countries = served_types(lang), taxonomy.LANGUAGE_COUNTRIES[lang]
    shares = dict(RARE_TYPE_SHARE)
    for type_id in GENERIC_TYPES:
        with_own = [country for country in countries if _has_national_type(taxonomy.ENTITY[type_id].label_class, country, lang)]
        if type_id in serving and with_own:
            shares[type_id] = min(TOP_TYPE_SHARE, max(GENERIC_TYPE_SHARE, 1 - len(with_own) / len(countries)))
    return shares


def class_floors(lang: str) -> dict[str, int]:
    """The floor of each class in a language: the floor of the class in this language where the taxonomy gives one (LANGUAGE_FLOORS), else
    the larger of its class floor and TYPE_FLOOR times its served entity types. The class floor: the one of the class (CLASS_FLOORS: the
    classes that label space v2 added), else the one of all masked classes or of all other classes."""
    served = Counter(taxonomy.ENTITY[type_id].label_class for type_id in served_types(lang))
    floors = {}
    for label_class in taxonomy.CLASSES:
        of_class = taxonomy.CLASS_FLOORS.get(label_class.name, taxonomy.CLASS_FLOOR_MASKED if taxonomy.masked_by_default(label_class.name) else taxonomy.CLASS_FLOOR_OTHER)
        floors[label_class.name] = taxonomy.LANGUAGE_FLOORS.get((label_class.name, lang), max(of_class, taxonomy.TYPE_FLOOR * served[label_class.name]))
    return floors


@functools.cache
def _sheet_types(document_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The entity types that a sheet of this document type and country can hold: the types that the document type lists (taxonomy.sheet_entity_types),
    with a maker that serves them and a format that stands in such a document (registry_finance.held_by: no number of the EU courts
    in the docket of a country without a verified national form). A sheet holds no other type."""
    return tuple(entity_type.id for entity_type in taxonomy.sheet_entity_types(document_id, country)
                 if entity_type.id in makers.MAKERS and makers.serves(entity_type.id, country, lang)
                 and registry_finance.held_by(entity_type.id, document_id, country, lang))


@functools.cache
def _exclusive(document_id: str, country: str) -> dict[str, frozenset[str]]:
    """Entity type -> the types that one person does not hold beside it on a sheet of this document type and country (taxonomy.exclusive_types)."""
    return taxonomy.exclusive_types(document_id, country)


def _core_types(document_id: str, country: str, lang: str, kind: str) -> tuple[str, ...]:
    """The core types of the document type (taxonomy.CORE_TYPES) that a sheet of this country and kind can hold."""
    return tuple(type_id for type_id in taxonomy.CORE_TYPES.get(document_id, ()) if type_id in _sheet_types(document_id, country, lang) and _fits_kind(kind, type_id))


def _has_core(document_id: str, country: str, lang: str, kind: str) -> bool:
    """True if a sheet of this document type, country and kind can hold what defines the document: the document type names no core type, or
    the sheet can hold one of them. A password note without a password and a card receipt without a card are not used."""
    return document_id not in taxonomy.CORE_TYPES or bool(_core_types(document_id, country, lang, kind))


@functools.cache
def _plain_kinds(document_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The kinds without a masked value that a sheet of this document type can have. None for a document type that always holds a masked
    value (taxonomy.MUST_HOLD). Running text and the lines of a log, of code or of a diff: "unnamed" (one person by role) and "bare" (no
    person). A form, a table or a data file about persons: "unnamed" only when the
    document type is anonymous by nature (ANONYMOUS_DOCUMENTS) and lists enough facts about a person that are not masked, never "bare":
    without its persons it would be a list of towns and dates. A message format (HL7, vCard) and a document type without a person: none.
    A kind that cannot hold a core type of the document type is not used (_has_core)."""
    document = taxonomy.DOCUMENT[document_id]
    if document.no_person or document.layout in WRITTEN_CELL_LAYOUTS:
        return ()
    if any(taxonomy.masked_by_default(taxonomy.ENTITY[type_id].label_class) for type_id in taxonomy.MUST_HOLD.get(document_id, ())):
        return ()  # a document that always names a person (taxonomy.MUST_HOLD): a notice to quit is addressed to the tenant by name
    if document.layout not in STRUCTURED_LAYOUTS:  # a letter, a report or a bill is never about a person without a name (D27): it is "bare" or has names
        return tuple(kind for kind, _ in PLAIN_KINDS if _has_core(document_id, country, lang, kind) and not (kind == "unnamed" and _is_signed(document)))
    if document_id not in ANONYMOUS_DOCUMENTS:
        return ()
    facts = sum(1 for type_id in _sheet_types(document_id, country, lang) if _fits_kind("unnamed", type_id) and _person_owned(type_id))
    return ("unnamed",) if facts >= UNNAMED_FACTS and _carries(document, country, lang, "unnamed") and _has_core(document_id, country, lang, "unnamed") else ()


def _lists_masked(document_id: str, country: str, lang: str) -> bool:
    """True if a sheet of this document type and country can hold a value of a class that is masked by default."""
    return any(taxonomy.masked_by_default(taxonomy.ENTITY[type_id].label_class) for type_id in _sheet_types(document_id, country, lang))


@functools.cache
def _layouts_with_plain_sheets(lang: str) -> frozenset[str]:
    """The layouts in which a document type of the language can give a sheet without a masked value: a document type about persons
    in one of its plain kinds (_plain_kinds), a document type without a person when it lists no masked type. Every sheet of another
    layout holds a masked value, and the shares of MASKED_SHARE and MOST_MASKED_SHARE do not hold for it. Since the product masks the
    numbers of a company and the bank codes by default (owner decision of 2026-11-26), the files of fixed-width records were such a
    layout, until the article master file counted its plain numbers (lead decision B2): today no layout of the six languages is one."""
    layouts = set()
    for country in taxonomy.LANGUAGE_COUNTRIES[lang]:
        for document in taxonomy.document_types_for(country):
            if document.no_person:
                kinds = () if _lists_masked(document.id, country, lang) else ("no_person",)
            else:
                kinds = _plain_kinds(document.id, country, lang)
            if any(_carries(document, country, lang, kind) and _has_core(document.id, country, lang, kind) for kind in kinds):
                layouts.add(document.layout)
    return frozenset(layouts)


@functools.cache
def _record_size(document_id: str, country: str, lang: str, kind: str) -> int:
    """The most values that one record of this document type and kind can hold: the listed types that fit the kind, with one type of each
    group of types that exclude each other, no more of one family of classes than one person holds (MAX_PER_FAMILY), and on a form, a table
    or a file the name of the person whole or in parts."""
    document, exclusive, taken, per_family = taxonomy.DOCUMENT[document_id], _exclusive(document_id, country), [], Counter()
    listed = [type_id for type_id in _sheet_types(document_id, country, lang) if _fits_kind(kind, type_id)]
    # a record gives a place whole or in parts (WHOLE_ADDRESSES): in parts it holds more values
    in_parts = document.layout in STRUCTURED_LAYOUTS and bool(ADDRESS_PARTS & set(listed))
    for type_id in listed:
        family = taxonomy.family(taxonomy.ENTITY[type_id].label_class)
        if (not (in_parts and type_id in WHOLE_ADDRESSES) and not any(other in taken for other in exclusive.get(type_id, ()))
                and per_family[family] < MAX_PER_FAMILY.get(family, DEFAULT_MAX_PER_FAMILY)):
            taken.append(type_id)
            per_family[family] += 1
    if document.layout not in STRUCTURED_LAYOUTS:
        return len(taken)
    whole, parts = sum(1 for type_id in taken if type_id in WHOLE_NAMES), sum(1 for type_id in taken if type_id in NAME_PARTS)
    return len(taken) - whole - parts + max(min(whole, 1), parts)


def _plain_numbers(document: taxonomy.DocumentType) -> int:
    """The plain numbers of a file without a person that count toward the fewest values of its layout (taxonomy.MIN_SHEET_VALUES;
    lead decision B2): the fewest that its sheet holds (MESSAGE_NUMBER_COUNTS). The columns of an article file are no entity types,
    and the file is no shorter for it. 0 for every document about persons and for a layout without a minimum."""
    counted = document.no_person and document.layout in taxonomy.MIN_SHEET_VALUES and document.id in MESSAGE_NUMBER_COUNTS
    return MESSAGE_NUMBER_COUNTS[document.id][0] if counted else 0


def _one_record(document: taxonomy.DocumentType, country: str, lang: str, kind: str) -> bool:
    """True if a sheet with one record can reach the fewest values of its layout (taxonomy.MIN_SHEET_VALUES, else the fewest that the
    sheet aims at): a form, a table or a file needs that many entity types, with the plain numbers of a file without a person
    (_plain_numbers)."""
    least = taxonomy.MIN_SHEET_VALUES.get(document.layout, VALUE_COUNTS.get(document.layout, PROSE_VALUE_COUNT)[0])
    return document.layout not in STRUCTURED_LAYOUTS or _record_size(document.id, country, lang, kind) + _plain_numbers(document) >= least


def _is_itemised(document: taxonomy.DocumentType) -> bool:
    """True if the rows of the document type are the items of one person or one account (ITEM_COLUMNS): a table or a CSV file with rows "one"."""
    return document.layout in LIST_LAYOUTS and document.rows == "one"


@functools.cache
def _item_columns(document_id: str, country: str, lang: str, kind: str) -> tuple[str, ...]:
    """The entity types of the item rows of a document type about one person (ITEM_COLUMNS) that a sheet of this country and kind can hold."""
    return tuple(type_id for type_id in ITEM_COLUMNS.get(document_id, ()) if type_id in _sheet_types(document_id, country, lang) and _fits_kind(kind, type_id))


def _record_set(document: taxonomy.DocumentType, country: str, lang: str, kind: str) -> bool:
    """True if a sheet of this document type can hold several records: a table or a data file with rows of persons and enough entity
    types for its columns (LEAST_COLUMNS, with the columns that are not personal data), or a table or a CSV file about one person
    with a type for its item rows (none is needed where the rows hold only columns that are not personal data: ITEM_COLUMNS ())."""
    if document.layout not in BLOCK_LAYOUTS:
        return False
    if _is_itemised(document):
        return not ITEM_COLUMNS[document.id] or bool(_item_columns(document.id, country, lang, kind))
    if not document.no_person:
        return document.rows != "one" and _record_size(document.id, country, lang, kind) > LEAST_COLUMNS
    plain = 0 if document.id in NO_PLAIN_COLUMNS else PLAIN_COLUMN_COUNT[0]
    return _record_size(document.id, country, lang, kind) + plain >= LEAST_COLUMNS


def _is_list(document: taxonomy.DocumentType) -> bool:
    """True if the document type is a list by nature: its sheets always hold several records (the lead's decision D23). Every table and
    every CSV file, and every JSON or XML file that is not one object by nature (rows "one", ONE_OBJECT_DOCUMENTS)."""
    if document.layout in LIST_LAYOUTS:
        return True
    return document.layout in BLOCK_LAYOUTS and document.rows != "one" and document.id not in ONE_OBJECT_DOCUMENTS


def _carries(document: taxonomy.DocumentType, country: str, lang: str, kind: str) -> bool:
    """True if a sheet of this document type and kind can reach the fewest values of its layout, with one record or with several. A list
    (_is_list) always holds several records."""
    many = _record_set(document, country, lang, kind)
    return many if _is_list(document) else many or _one_record(document, country, lang, kind)


def _has_masked_value(sheet: WideSheet) -> bool:
    return any(taxonomy.masked_by_default(piece.label_class) for value in sheet.values for piece in value.pieces)


def _value_types(value: SheetValue) -> tuple[str, ...]:
    """The entity types that a sheet value counts for in the plan: each type of its pieces once. The lines of one key block are one
    value. The title of a heading name does not count (_is_heading_title): the plan steers the job titles of the pool."""
    return tuple(dict.fromkeys(piece.entity_type for piece in value.pieces if not _is_heading_title(value, piece)))


@functools.cache
def _listing(country: str, lang: str) -> dict[str, tuple[str, ...]]:
    """Entity type -> the document types of the country whose sheets can hold it."""
    listing: dict[str, list[str]] = defaultdict(list)
    for document in taxonomy.document_types_for(country):
        for type_id in _sheet_types(document.id, country, lang):
            listing[type_id].append(document.id)
    return {type_id: tuple(documents) for type_id, documents in listing.items()}


def document_types_of(lang: str) -> list[str]:
    """The document types that exist in a country of the language."""
    countries = set(taxonomy.LANGUAGE_COUNTRIES[lang])
    return [document.id for document in taxonomy.DOCUMENT_TYPES if not document.countries or countries & set(document.countries)]


@dataclass
class Quota:
    """The open floors of one language."""

    lang: str
    serving: dict[str, tuple[str, ...]]  # entity type -> the countries that serve it
    floors: dict[str, int]  # class -> its floor
    types_of: Counter  # class -> its served entity types
    planned: Counter  # entity type -> values: of the documents accepted before, and of the sheets of this run (_value_types)
    by_class: Counter  # class -> the planned values of its entity types
    cap: int  # the most sheets of one document type without a floor
    used: Counter = field(default_factory=Counter)  # document type -> sheets of this run
    sheets: Counter = field(default_factory=Counter)  # layout -> sheets of this run
    masked: Counter = field(default_factory=Counter)  # layout -> sheets of this run with a value of a class that is masked by default
    outside: Counter = field(default_factory=Counter)  # layout -> sheets of this run that stand outside the masked share of the layout (OUTSIDE_THE_SHARE)
    masked_of: Counter = field(default_factory=Counter)  # document type with a floor -> its sheets of this run with a value of a class that is masked by default
    lookalikes: Counter = field(default_factory=Counter)  # the name of a look-alike kind -> sheets of this run
    common_types: Counter = field(default_factory=Counter)  # class -> its served entity types without a share of their own (type_shares)
    shares: dict[str, float] = field(default_factory=dict)  # entity type with a share of its own -> the most that it gets of the values of its class
    bare_numbers: Counter = field(default_factory=Counter)  # class -> sheets of this run that the sampler built around a bare number of it (_targets)
    forms: Counter = field(default_factory=Counter)  # written form with a target (FORM_TARGETS) -> its values on the sheets of this run
    in_country: Counter = field(default_factory=Counter)  # (a class of GENERIC_CLASSES or a type of GENERIC_TYPES, country) -> its values on the sheets of this run in the country
    dropped: Counter = field(default_factory=Counter)  # (document type, country) -> drafts of this run that were dropped (_sheet)
    dropped_in_a_row: Counter = field(default_factory=Counter)  # (document type, country) -> its drafts that were dropped since its last sheet in the country
    document_floors: dict[str, float] = field(default_factory=dict)  # document type of the language with a floor -> its share of the sheets
    caps: dict[str, int] = field(default_factory=dict)  # document type with a floor -> the most sheets of it
    variations: Counter = field(default_factory=Counter)  # writer variation -> sheets of this run
    negatives: int = 0  # sheets of this run with a document number in the place of its name and the hard negative of it (_Draft.place_numbers)
    births: int = 0  # the birth dates of the persons of the sheets of this run (the values with a piece of the class DATE_OF_BIRTH)
    young_births: int = 0  # those of a person who was born from YOUNG_BIRTH_YEAR on
    young_of: Counter = field(default_factory=Counter)  # document type -> its sheets of this run whose main person was born from YOUNG_BIRTH_YEAR on

    @classmethod
    def of(cls, lang: str, per_lang: int, counts: dict[str, int]) -> Quota:
        serving, available = served_types(lang), document_types_of(lang)
        quota = cls(lang, serving, class_floors(lang), Counter(taxonomy.ENTITY[type_id].label_class for type_id in serving), Counter(), Counter(),
                    max(1, math.ceil(DOCUMENT_TYPE_CAP * per_lang / len(available))))
        check_document_floors(taxonomy.DOCUMENT_FLOORS)
        quota.document_floors = {document_id: share for document_id, share in taxonomy.DOCUMENT_FLOORS.items() if document_id in available}
        quota.caps = {document_id: max(quota.cap, math.ceil(FLOOR_CAP * share * per_lang)) for document_id, share in quota.document_floors.items()}
        quota.shares = type_shares(lang)
        quota.common_types.update(taxonomy.ENTITY[type_id].label_class for type_id in serving if type_id not in quota.shares)
        for type_id, values in counts.items():
            quota.count(type_id, values)
        return quota

    def count(self, type_id: str, values: int = 1) -> None:
        self.planned[type_id] += values
        self.by_class[taxonomy.ENTITY[type_id].label_class] += values

    def count_sheet(self, sheet: WideSheet) -> None:
        """Count a finished sheet: its document type, its layout and one value for each sheet value and entity type."""
        layout = taxonomy.DOCUMENT[sheet.document_type].layout
        self.used[sheet.document_type] += 1
        self.dropped_in_a_row[sheet.document_type, sheet.country] = 0
        self.sheets[layout] += 1
        if sheet.document_type in OUTSIDE_THE_SHARE:
            self.outside[layout] += 1
        else:
            self.masked[layout] += _has_masked_value(sheet)
        if sheet.document_type in self.document_floors:
            self.masked_of[sheet.document_type] += _has_masked_value(sheet)
        self.young_of[sheet.document_type] += bool(sheet.persons) and int(sheet.persons[0].birth[:4]) >= YOUNG_BIRTH_YEAR
        self.variations.update(sheet.writer_variations)
        self.forms.update(forms_of(sheet))
        for value in sheet.values:
            for type_id in _value_types(value):
                self.count(type_id)
                if taxonomy.ENTITY[type_id].label_class in GENERIC_CLASSES:
                    self.in_country[taxonomy.ENTITY[type_id].label_class, sheet.country] += 1
                    self.in_country[type_id, sheet.country] += type_id in GENERIC_TYPES
            if value.person is not None and any(piece.label_class == "DATE_OF_BIRTH" for piece in value.pieces):
                self.births += 1
                self.young_births += int(sheet.persons[value.person].birth[:4]) >= YOUNG_BIRTH_YEAR

    def cap_of(self, document_id: str) -> int:
        """The most sheets of a document type: the cap of every type, or for a type with a floor FLOOR_CAP times its floor when that is more."""
        return self.caps.get(document_id, self.cap)

    @staticmethod
    def _round(count: float) -> int:
        return math.floor(count + 0.5)

    def _due(self, share: float) -> int:
        """The sheets that a share of the plan has reached with the next sheet, rounded: what a group with this share must hold then."""
        return self._round(share * (sum(self.sheets.values()) + 1))

    def under_floor(self, document_id: str) -> bool:
        """True if the next sheet must be of this document type to keep its floor (taxonomy.DOCUMENT_FLOORS): it has fewer sheets than
        its share of the sheets of the run. So the sheets of a floor type are spread over the run, and a small set is a scaled copy."""
        return self.used[document_id] < self._due(self.document_floors[document_id])

    def wants(self, variations: tuple[str, ...], share: float) -> bool:
        """True if the next sheet that can carry one of these writer variations gets it: together they have fewer sheets than their
        share of the sheets of the run (BARE_SHARE, IN_PLACE_SHARE)."""
        return sum(self.variations[variation] for variation in variations) < self._due(share)

    def lacking_forms(self) -> list[str]:
        """The written forms with a target (FORM_TARGETS) that have fewer values than their share of the sheets of the run, the one
        that lacks the largest part of its share first. The target of a form is one of a set of TARGET_PER_LANG sheets."""
        due = {form: self._due(target / TARGET_PER_LANG) for form, target in FORM_TARGETS.items()}
        return sorted((form for form in due if self.forms[form] < due[form]), key=lambda form: self.forms[form] / due[form])

    def wants_young_birth(self) -> bool:
        """True if the next sheet that can be about a child is about one: the birth dates of the run with a year from YOUNG_BIRTH_YEAR
        on are under their share (YOUNG_BIRTH_SHARE; decision D40, E1)."""
        return self.young_births < YOUNG_BIRTH_SHARE * (self.births + 1)

    def takes_young(self, document_id: str) -> bool:
        """True if one more sheet about a child born from YOUNG_BIRTH_YEAR on keeps the document type at MOST_YOUNG_SHARE of its
        sheets, rounded: the 2nd, the 4th and the 7th sheet of a type can be about a child, never the first."""
        return self.young_of[document_id] < self._round(MOST_YOUNG_SHARE * (self.used[document_id] + 1))

    def wants_masked(self, layout: str) -> bool:
        """True if the next sheet of the layout must hold a masked value to keep the share of MASKED_SHARE. The share is one of the
        sheets of the layout that stand in it (not the bank messages of OUTSIDE_THE_SHARE)."""
        return self.masked[layout] < MASKED_SHARE[layout] * (self.sheets[layout] - self.outside[layout] + 1)

    def wants_masked_of(self, document: taxonomy.DocumentType) -> bool:
        """True if the next sheet of a document type with a floor must hold a masked value to keep the share of its layout
        (MASKED_SHARE) among the sheets of the type."""
        return self.masked_of[document.id] < MASKED_SHARE[document.layout] * (self.used[document.id] + 1)

    def takes_masked(self, layout: str) -> bool:
        """True if one more sheet with a masked value keeps the layout under MOST_MASKED_SHARE."""
        return self.masked[layout] + 1 <= MOST_MASKED_SHARE * (self.sheets[layout] - self.outside[layout] + 1)

    def short_layouts(self) -> frozenset[str]:
        """The layouts that have less than LAYOUT_FLOOR of the sheets of this run."""
        total = sum(self.sheets.values()) + 1
        return frozenset(layout for layout in taxonomy.LAYOUTS if self.sheets[layout] < LAYOUT_FLOOR * total)

    def over_share(self, type_id: str, values: int = 1) -> bool:
        """True if one more value would give the type more than its share of the values of its class: TOP_TYPE_SHARE (a half when the
        class has two common types), or for a type with a share of its own that share (type_shares: a type that is rare in real
        documents, a generic number of another country). Never for the only served type of a class, and never for the one common
        type of a class whose other types have a share of their own (the card number beside the track data).
        `values`: the values that the sheet would add: one for each row of a list of persons. They count for a type with a share
        of its own (item C14 of gate G2: a survey export with 8 rows took a gender identity term 8 values over its share of 8%,
        and the terms stood at 14% to 18% of their class); the common types take turns by one value."""
        label_class = taxonomy.ENTITY[type_id].label_class
        if self.types_of[label_class] <= 1 or type_id not in self.shares and self.common_types[label_class] <= 1:
            return False
        if type_id in self.shares:
            share = self.shares[type_id]
        else:
            share, values = max(TOP_TYPE_SHARE, 1 / self.common_types[label_class]), 1  # the common types share the class
        return self.planned[type_id] + values > share * (self.by_class[label_class] + values) + TOP_TYPE_SLACK

    def crowds_out(self, type_id: str, country: str, values: int = 1) -> bool:
        """True if `values` more values of a generic number of another country (GENERIC_TYPES) would give it more than
        GENERIC_TYPE_SHARE of the values of its class on the sheets of this run in a country that serves a national type of the
        class (lead decision at gate G2). False for every other type, and in a country without a national type of the class: there
        the generic number fills the class (decision D43). `values`: one for each row of a list of persons."""
        label_class = taxonomy.ENTITY[type_id].label_class
        if type_id not in GENERIC_TYPES or not _has_national_type(label_class, country, self.lang):
            return False
        return self.in_country[type_id, country] + values > GENERIC_TYPE_SHARE * (self.in_country[label_class, country] + values) + TOP_TYPE_SLACK

    def ratio(self, type_id: str) -> tuple[float, float]:
        """How far the type is on the way to the floors: (the lower of the way of the type and of its class, the way of the type).
        The lowest ratio is the most open type. A type that is over its share of the class (over_share) is the least open one."""
        label_class, own = taxonomy.ENTITY[type_id].label_class, self.planned[type_id] / taxonomy.TYPE_FLOOR
        return (math.inf, own) if self.over_share(type_id) else (min(own, self.by_class[label_class] / self.floors[label_class]), own)

    def open(self, type_id: str) -> float:
        """The values that the type still lacks: to its own floor, or its equal part of what its class lacks."""
        label_class = taxonomy.ENTITY[type_id].label_class
        return max(taxonomy.TYPE_FLOOR - self.planned[type_id], (self.floors[label_class] - self.by_class[label_class]) / self.types_of[label_class], 0.0)

    def country(self, rng: random.Random) -> str:
        """A country of the language, weighted by the open values of the types it serves; a type counts for each of its countries in equal
        parts. When no floor is open, every type counts the same."""
        weights: Counter = Counter()
        still_open = any(self.open(type_id) for type_id in self.serving)
        for type_id, countries in self.serving.items():
            for country in countries:
                weights[country] += (self.open(type_id) if still_open else 1.0) / len(countries)
        countries = taxonomy.LANGUAGE_COUNTRIES[self.lang]
        return rng.choices(countries, [weights[country] for country in countries])[0]


# ---- one sheet ----

def _person_owned(type_id: str) -> bool:
    """True if a value of the type belongs to one person: every type that is not a context type and does not name an organisation
    (ORGANISATION_CLASSES), and the context types of PERSONAL_CONTEXT."""
    label_class = taxonomy.ENTITY[type_id].label_class
    of_organisation = label_class in ORGANISATION_CLASSES or type_id in ORGANISATION_VALUES
    return not of_organisation and (taxonomy.CLASS[label_class].tier != "context" or type_id in PERSONAL_CONTEXT)


def _stands_apart(type_id: str) -> bool:
    """True for a sensitive fact of the kinds that one person holds MOST_APART_FACTS of at most (APART_CLASSES, APART_TYPES)."""
    return taxonomy.ENTITY[type_id].label_class in APART_CLASSES or type_id in APART_TYPES


def _allows(kind: str, label_class: str) -> bool:
    """True if a sheet of this kind may hold a labelled piece of the class."""
    if kind == "named":
        return True
    if kind == "unnamed":
        return not taxonomy.masked_by_default(label_class)
    context = taxonomy.CLASS[label_class].tier == "context"
    if kind == "no_person":
        return context or label_class in taxonomy.NO_PERSON_CLASSES
    return context and not taxonomy.masked_by_default(label_class)  # "bare": no person and no masked value (the number of a company is masked by default)


def _fits_kind(kind: str, type_id: str) -> bool:
    """True if a sheet of this kind may hold the entity type. Only a sheet that lists persons holds the facts about one person, and
    only a sheet with a person holds the district, the region and the country where a person lives (taxonomy.PLACE_PARTS)."""
    of_person = type_id in PERSONAL_CONTEXT or kind == "bare" and type_id in taxonomy.PLACE_PARTS
    return _allows(kind, taxonomy.ENTITY[type_id].label_class) and (kind in ("named", "unnamed") or not of_person)


def _of_helper(domain: str, type_id: str) -> bool:
    """True if a value of the type belongs to the person who serves the main person of a document of this domain (HELPER_CLASSES, HELPER_TYPES)."""
    return domain in CLIENT_DOMAINS and (taxonomy.ENTITY[type_id].label_class in HELPER_CLASSES or type_id in HELPER_TYPES)


def _of_further_person(document: taxonomy.DocumentType, type_id: str) -> bool:
    """True if a value of the type belongs to a person beside the main person: the helper of the main person (_of_helper), or the person
    of the role that ROLE_TYPES names. A sheet without further persons holds no such value."""
    return _of_helper(document.domain, type_id) or type_id in ROLE_TYPES.get(document.id, ("", ()))[1]


def _other_role(document: taxonomy.DocumentType, type_id: str) -> str:
    """The further role of the scene whose person holds a value of the type (_of_further_person): the role that ROLE_TYPES names, else the
    first other role of the scene, whose person serves the main person."""
    role, entity_ids = ROLE_TYPES.get(document.id, ("", ()))
    return role if type_id in entity_ids else taxonomy.SCENE[document.id].other_roles[0]


# The columns that put the rows of a list in the order of time: the first of them that every row holds decides (_Draft._in_time_order).
# A birth date, an issue date or a first day of work is a fact of the person of a row, not the moment of the row.
TIME_ORDER_TYPES = ("datetime_timestamp", "date_event", "date_of_care_event")
_DIGIT_DATE = re.compile(r"(\d{1,4})\D(\d{1,2})\D(\d{1,4})")


def _moment(text: str, date_style: str) -> datetime.datetime | None:
    """The moment that a cell states: an ISO 8601 time stamp or date, or a full date in digits in the date style of the sheet (the year
    with four digits). None for every other text: a date with the month in words, a year of two digits, a time stamp of a log line."""
    try:
        moment = datetime.datetime.fromisoformat(text)
        return moment.astimezone(datetime.timezone.utc).replace(tzinfo=None) if moment.tzinfo else moment
    except ValueError:
        numbers = _DIGIT_DATE.fullmatch(text)
        if not numbers or not date_style:
            return None
        parts = dict(zip((letters[0] for letters in re.findall(r"D+|M+|Y+", date_style)), numbers.groups()))
        try:
            return datetime.datetime(int(parts["Y"]), int(parts["M"]), int(parts["D"])) if len(parts["Y"]) == 4 else None
        except ValueError:
            return None


def _under_its_tag(made: Made) -> Made:
    """A value that its maker gives in a line "label: value", as the value alone (TAG_CARRIED): the line of the tag of the file is its
    carrier. A value that is too short for a label at every place, or that has another carrier, stays as it is."""
    carrier = FIELD_LINE.match(made.text, len(made.cue)) if made.cue and made.text.startswith(made.cue) else None
    if carrier is None or carrier.end() != made.start or made.end != len(made.text) or len(made.value) < taxonomy.MIN_FREE_MATCH_LENGTH:
        return made
    parts = tuple(replace(part, start=part.start - made.start, end=part.end - made.start) for part in made.parts)
    return replace(made, text=made.value, start=0, end=len(made.value), parts=parts)


def _is_signed(document: taxonomy.DocumentType) -> bool:
    """True for a letter, a report, a certificate, a bill and minutes about a person (SIGNED_DOCUMENT; the lead's decision D27)."""
    for_a_reader = document.layout not in common.MACHINE_LAYOUTS and document.layout != "short_text"
    return not document.no_person and (document.layout == "letter" or for_a_reader and SIGNED_DOCUMENT.search(document.id) is not None)


@functools.cache
def _sources(type_id: str) -> tuple[str, ...]:
    """The entity types that a value of the type is made from (makers.AFTER: the drug of a dose, the organisation of a mailbox), without
    the reads that only keep two values of one person from a contradiction (common.AGREEMENT_READS: a job title reads the employment
    status). A sheet puts a source on the sheet for its reader; a value that is only read for agreement comes when the plan asks for it
    (a drug pulled a diagnosis onto the sheet in 70% of the cases)."""
    return tuple(source for source in makers.AFTER.get(type_id, ()) if source not in common.AGREEMENT_READS.get(type_id, ()))


def _days(ages: tuple[int, int]) -> tuple[int, int]:
    """The age in days of a person of an age in years: at least one day old, the youngest age complete, the oldest age not passed."""
    youngest, oldest = ages
    return max(1, youngest * 366), (oldest + 1) * 365 - 1


def _age_options(rng: random.Random, document: taxonomy.DocumentType, young: bool = False) -> list[tuple[int, int]]:
    """The ages of the main persons that the sampler tries for a sheet of this document type, PERSON_TRIES of them: the age of the role
    (MAIN_AGES, AGES_BY_DOMAIN), or in a domain of MIXED_AGE_DOMAINS an adult, a child or a baby by their shares, then the two others.
    A value that only some persons can have (the age of a baby, the health number of a home in Northern Ireland) needs such a person.
    `young`: the sheet takes a child of this century (_sheet: the plan lacks their birth dates, Quota.wants_young_birth, and the
    document type takes one more, Quota.takes_young): a document type that can be about a child (can_be_young) tries a child
    under 12 first."""
    if young and can_be_young(document):
        return [YOUNG] + _age_options(rng, document)[:PERSON_TRIES - 1]
    if document.id in MAIN_AGES:
        return [MAIN_AGES[document.id]] * PERSON_TRIES
    if document.domain not in MIXED_AGE_DOMAINS:
        worker = WORKER_ROLE.search(taxonomy.SCENE[document.id].main_person) is not None
        return [AGES_BY_DOMAIN.get(document.domain, WORKING if worker else ADULT)] * PERSON_TRIES
    first = rng.choices([ages for ages, _ in MIXED_AGES], [share for _, share in MIXED_AGES])[0]
    return [first] + [ages for ages, _ in MIXED_AGES if ages != first]


@functools.cache
def _given_names(own: tuple[str, ...], other: tuple[str, ...]) -> tuple[str, ...]:
    """The given names of a pool for one sex (`own`), without a name of two words whose first word is a name of the other sex only:
    "Lautaro Inés" stands in the list of the women of Argentina (sheet reading of round 4: a woman named Lautaro Inés Mc Kenzie)."""
    return tuple(name for name in own if " " not in name or name.split()[0] in own or name.split()[0] not in other)


class _Value(NamedTuple):
    """A labelled value of a draft."""

    owner: int | None  # the person it belongs to; None: no person
    type_id: str
    made: Made
    forms: tuple[str, ...]
    row: int  # the record that holds it: the one of its person, or an item row of a document type about one person


class _Item(NamedTuple):
    """A look-alike of a draft: a string without a label."""

    looks_like: str
    name: str
    text: str
    required: bool
    label: str = ""  # set: the field label under which it stands in the block
    row: int = 0


class _Draft:
    """One sheet while it is built: the persons, the labelled values in the order of making, the look-alikes and the strings that are taken."""

    def __init__(self, rng: random.Random, quota: Quota, country: str, document: taxonomy.DocumentType, kind: str, pools: dict, ages: tuple[int, int],
                 style_draw: float | None = None, bare: bool = False) -> None:
        """style_draw: the number between 0 and 1 that picks the label style among the weights of the layout (the sampler draws it once
        for a sheet); None: the draft draws it. bare: a sheet with a bare value (decision D40 N1): one person and only values that
        their shape shows."""
        self.rng, self.quota, self.country, self.document, self.pools = rng, quota, country, document, pools
        self.bare = bare
        self.lang, self.layout = quota.lang, document.layout
        self.kind = kind
        self.shown = self.kind in ("named", "unnamed")  # the sheet lists its persons
        self.today = document_date(rng, document, ages, country, quota.lang)
        self.old = self.today <= OLD_DATE_LAST  # a date of long ago (decision D40, E1): no value of a later time (first_year, _first_year)
        self.structured = self.layout in STRUCTURED_LAYOUTS
        self.member_data = self.shown and self.structured  # the data of a person: a party or a union is named only beside the membership of that person
        styles = LABEL_STYLES[self.layout in PROGRAM_LAYOUTS] if self.layout in KEY_LABEL_LAYOUTS and document.id not in SYNTAX_FILES else (1, 0, 0)
        if document.id in TOOL_FILES:
            styles = (0, *styles[1:])  # the dump of a tool has keys
        engineers = document.domain in TECHNICAL_DOMAINS or self.layout in ENGLISH_KEY_LAYOUTS or document.id in TOOL_FILES
        if engineers and self.lang != common.ENGLISH and LOCAL_WORDS_SHARE < styles[0] < 1:
            # labels in words are form labels of the country: rare in a file of engineers (LOCAL_WORDS_SHARE); the keys take the rest in their proportions
            styles = (LOCAL_WORDS_SHARE, *(weight * (1 - LOCAL_WORDS_SHARE) / (1 - styles[0]) for weight in styles[1:]))
        # one way of writing for every field label of the sheet
        self.label_style = rng.choices(makers.LABEL_STYLES, cum_weights=list(itertools.accumulate(styles)))[0] if style_draw is None else next(
            style for style, reached in zip(makers.LABEL_STYLES, itertools.accumulate(styles)) if style_draw * sum(styles) < reached or reached == sum(styles))
        # one language for the keys of the sheet (D18): English in a file of engineers, else drawn
        self.english_keys = self.lang == common.ENGLISH or engineers or rng.random() < ENGLISH_KEYS_SHARE[self.layout in PROGRAM_LAYOUTS]
        # The language of the field labels that the sheet writes. A label in words is a form label of the country, also in a file whose
        # keys would be English: the makers read english_keys only in a key style (common.shown_labels), and a block makes its keys from
        # these words ("Nome dominio" -> nomeDominio).
        self.labels_in = common.ENGLISH if self.english_keys and self.label_style != "words" else self.lang
        # The language of the keys that the sheet shows, for the writer (WideSheet.key_language): that of its field labels; English
        # where the values stand under the tags of a fixed syntax (registry_finance.FILE_TAGS: Nm, cbc:ID, givenName, NAD+BY), which
        # are of no country. Review of round 5: 13 of 16 sheets of another language with a key layout said "en" from english_keys
        # alone, and 7 of the 13 showed only labels of the document language ({"identite":..,"dn":..,"cp":..}).
        self.key_language = common.ENGLISH if document.id in registry_finance.FILE_TAGS else self.labels_in
        self.signed = _is_signed(document)  # a letter, a report, a certificate, a bill or minutes: a named signer, a full name, an issuer (D27)
        date_styles = common.date_styles_for(country, self.layout)
        self.date_style = rng.choices(list(date_styles), list(date_styles.values()))[0]  # one pattern for every full date in digits of the sheet
        if self.layout in WRITTEN_CELL_LAYOUTS or document.id in registry_finance.XML_RECORDS:
            self.date_style = common.ISO_DATE_STYLE  # a message format or a schema holds no date with slashes or dots (the lead's decision D13)
        self.scene = taxonomy.SCENE[document.id]
        casual = self.layout in CASUAL_LAYOUTS or document.domain in PRIVATE_DOMAINS or self.layout in GIVEN_NAME_LAYOUTS and document.domain not in FORMAL_DOMAINS
        self.by_surname = not casual and self.layout not in STRUCTURED_LAYOUTS  # the given name alone names no person of this document
        cell = self.layout in BLOCK_LAYOUTS
        # several records when the document type can hold them: always for a list, and when it lists too few types for one record
        many = _record_set(document, country, self.lang, kind) and (_is_list(document) or not _one_record(document, country, self.lang, kind))
        self.rows = rng.randint(*RECORD_ROWS) if many else 1
        self.itemised = many and _is_itemised(document)  # the rows are the items of one person: the movements of an account, the doses of a record
        self.item_columns: list[str] = []  # the entity types of the item rows, once the first row is filled
        self.record_set = record_set = many and not self.itemised  # the rows are persons or the members of a household
        self.plain_columns = rng.randint(*PLAIN_COLUMN_COUNT) if many and document.id not in NO_PLAIN_COLUMNS else 0  # the columns that are not personal data
        self.family = record_set and document.rows == "family"  # the rows are the members of one household
        self.own_surname = self.family and rng.random() < OWN_SURNAME_SHARE
        self.blocked = cell or self.layout in makers.FIELD_LAYOUTS and rng.random() < FIELD_BLOCK_SHARE
        # a person of a further role (the doctor, the clerk, the suspect) has values of its own only where the sheet names several
        # persons: not in the block of a table or a file, which holds the records of the persons that the document is about, and not in
        # a document type whose scene has no other person
        self.helps = self.kind == "named" and not cell and bool(self.scene.other_roles)
        self.types = [type_id for type_id in (_shape_types if bare else _sheet_types)(document.id, country, self.lang)
                      if _fits_kind(self.kind, type_id) and (self.helps or not _of_further_person(document, type_id))
                      and first_year(type_id) <= self.today.year and type_id not in ONE_PARTY_FIELDS.get(document.id, ())
                      and not (self.layout in SPOKEN_LAYOUTS and taxonomy.ENTITY[type_id].label_class == "GEO_COORDINATES")
                      and not (record_set and type_id in FOREIGN_TYPES)
                      and not (record_set and not document.no_person and document.domain in ONE_ORGANISATION_DOMAINS and type_id in ORGANISATION_TYPES)]
        self.exclusive = _exclusive(document.id, country)
        women, men = tuple(pools["given_female"]), tuple(pools["given_male"])
        self.given = {"F": _given_names(women, men), "M": _given_names(men, women)}  # the given names that a person of each sex can have
        self.names: set[str] = set()  # the given names and the surnames of the persons, in lower case
        self.taken: dict[str, str] = {}  # string in lower case -> the class it has on this sheet ("" for a look-alike)
        self.people: list[Person] = []
        self.cast: list[str] = []  # the role of each person of a sheet with one record, in the words of the scene (taxonomy.SCENE)
        # running text names 1 to 3 persons, as many as the scene of the document type has roles; a form, a table or a file with one record
        # is about one person (a field label does not say whose name it holds), and the person of a further role joins when a value
        # needs one (_person_of). A signed document names the person of the scene who signs it (D27).
        several = self.kind == "named" and self.layout != "short_text" and not self.structured and not bare
        persons = self.rows if record_set else min(rng.choices(*PERSON_COUNTS)[0], 1 + len(self.scene.other_roles)) if several else 1
        self.ages = ages  # the age of the main person, and of every person of a record set (a class list, a staff list)
        if record_set:
            for index in range(persons):
                self.people.append(self._row_person(index))
        else:
            self._cast(self.scene.main_person)
            signer = [role for role in self.scene.other_roles if SIGNER_ROLE.search(role)][:1] if self.signed and self.helps else []
            for role in signer + [role for role in rng.sample(self.scene.other_roles, len(self.scene.other_roles)) if role not in signer]:
                if len(self.people) < max(persons, 1 + len(signer)):
                    self._cast(role)
        # The values and the field labels of each record. A value without a person (a town, a company) stands in the first record: the
        # record of the main person, so that the makers see the home of that person and no record holds a type or a label twice.
        self.made: dict[int, dict[str, Made]] = defaultdict(dict)
        self.labels: dict[int, set[str]] = defaultdict(set)
        self.values: list[_Value] = []
        self.items: list[_Item] = []
        self.plain: list[tuple[PlainColumn, str, list[str]]] = []  # the columns that are not personal data: (the column, its header, one cell per row)
        self.per_family: Counter = Counter()  # (owner, family of classes) -> the values that the owner holds (MAX_PER_FAMILY)
        self.same_shape = False  # the sheet holds a number of the shape of one of its values, without a label
        self.in_place: list[_Value] = []  # the document numbers that stand in the place of their name, without a cue (place_numbers)
        self.head: list[_Value] = []  # the references of the head of a file: outside its records (add_head_references)
        self.coherent = True  # the sheet holds what defines its document type (_needed)
        self.year_digits = 0  # the digits of the year (2 or 4) in every full date in digits of the sheet; 0 while the sheet has no such date

    def _person(self, days: tuple[int, int], surname: str = "", sex: str = "", town: dict | None = None, in_pool: bool = False) -> Person:
        """An invented person of an age between two numbers of days whose names no other person of the sheet has. surname: the surname of
        the family that the person belongs to. sex: "F" or "M" when the role says it (an expectant mother). town: the place of the pool
        where the home of the person lies (LOCAL_LISTS); RuntimeError when LOCAL_TRIES persons have their home elsewhere. in_pool: the
        home of the person lies in a place of the pool (the first row of LOCAL_LISTS): a military post office (common.MILITARY_MAIL)
        has a postal code of its own, so no second person has it as their home. On a sheet with a date of long ago no person is born
        before OLDEST_BIRTH: a person of a role that would be older is as old as that birth allows. The person of a document with SQL
        literals has no apostrophe in the name (SQL_LITERAL_DOCUMENTS)."""
        oldest = min(days[1], (self.today - OLDEST_BIRTH).days)
        youngest = min(days[0], oldest)
        tries = 0
        while town is None or tries < LOCAL_TRIES:
            tries += 1
            drawn = sex or self.rng.choice("FM")
            given, family = self.rng.choice(self.given[drawn]), surname or self.rng.choice(self.pools["surname"])
            if not surname and self.lang in ("es", "pt") and self.rng.random() < DOUBLE_SURNAME_SHARE:
                family = f"{family} {self.rng.choice(self.pools['surname'])}"
            words = {given.casefold()} if surname else {word.casefold() for word in (given, *family.split())}
            if self.document.id in SQL_LITERAL_DOCUMENTS and "'" in given + family:
                continue  # no name with an apostrophe in an SQL literal
            if len(words) == (1 if surname else 1 + len(family.split())) and not words & self.names:
                birth = self.today - datetime.timedelta(days=self.rng.randint(youngest, oldest))
                person = Person(given, family, drawn, birth, self.rng.choice(self.pools["place"]))
                if town is not None and self._town(person) != town or in_pool and self._town(person) not in self.pools["place"]:
                    continue
                self.names |= words | {given.casefold(), family.casefold()}
                return person
        raise RuntimeError(f"{self.document.id}: no person of {LOCAL_TRIES} has a home in {town['city']}")

    def _town(self, person: Person) -> dict:
        """The place of the pool where the home of a person lies (common.home: the makers give every place value of the person from it)."""
        return common.home(Context(self.lang, self.country, self.layout, person, self.pools, self.today)).place

    def _row_person(self, row: int) -> Person:
        """The person of a row of a record set. The rows of a list or a register are unrelated persons of the age of the role; the children
        of one list (a class, a group) are at most a year apart. The rows of a household are one family: two adults, then their children,
        with the surname of the first row (the second adult has another surname in OWN_SURNAME_SHARE of the families). The rows of a list
        of one place (LOCAL_LISTS) have their home in the town of the first row, which is a place of the pool."""
        if not self.family:
            youngest, oldest = _days(self.ages)
            if row and self.ages[1] < ADULT[0]:
                first = (self.today - self.people[0].birth).days
                youngest, oldest = max(youngest, first - 365), min(oldest, first + 365)
            local = self.document.id in LOCAL_LISTS
            return self._person((youngest, oldest), town=self._town(self.people[0]) if row and local else None, in_pool=local and not row)
        if row == 0:
            return self._person(_days(PARENT))
        ages = [(self.today - person.birth).days for person in self.people[:2]]
        if row == 1:
            return self._person((ages[0] - PARTNER_YEARS * 365, ages[0] + PARTNER_YEARS * 365), "" if self.own_surname else self.people[0].family)
        return self._person((_days(CHILD)[0], min(_days(CHILD)[1], min(ages) - PARENT_YEARS * 366)), self.people[0].family)

    def _cast(self, role: str) -> bool:
        """Add the person of a role of the scene to a sheet with one record. The first person is the main person: the age of the sheet
        and the sex that the role says (MAIN_SEX). A further person has the profile of the role (_role_profile; the lead's decision D21).
        False when no person of the role can stand beside the main person."""
        if self.people:
            profile = self._role_profile(role)
            if profile is None:
                return False
            sex, ages = profile
        else:
            sex, ages = MAIN_SEX.get(self.document.id, ""), self.ages
        self.people.append(self._person(_days(ages), sex=sex))
        self.cast.append(role)
        return True

    def _role_profile(self, role: str) -> tuple[str, tuple[int, int]] | None:
        """The sex ("" when the role says none) and the age in years of a person with a further role (ROLE_PROFILES): a grandparent is two
        generations older than the main person, a child one generation younger, the mother a woman. None when the role has no place
        beside this main person: a parent "when the patient is a child" beside an adult (MINOR_ONLY_ROLE), a parent of a person of 80."""
        main_age = common.age_on(self.people[0], self.today)
        if MINOR_ONLY_ROLE.search(role) and main_age >= common.ADULT_AGE:
            return None
        for words, sex, ages in ROLE_PROFILES:
            if words.search(role):
                if ages[0] == "older":
                    ages = (main_age + ages[1], main_age + ages[2])
                elif ages[0] == "younger":
                    ages = (main_age - ages[2], main_age - ages[1])
                elif ages[0] == "near":
                    ages = (main_age - ages[2], main_age + ages[2])
                youngest, oldest = max(ages[0], ROLE_AGE_LIMITS[0]), min(ages[1], ROLE_AGE_LIMITS[1])
                return (sex, (youngest, oldest)) if youngest <= oldest else None
        return "", OTHER_ADULT

    def _person_of(self, role: str) -> int:
        """The index of the person with a further role of the scene (the helper of the main person, the suspect of a police report). A
        sheet without that person gets the person now, with a name, so that the writer does not invent one. NO_OWNER when no person of
        the role can stand on the sheet."""
        if role not in self.cast:
            if not self._cast(role):
                return NO_OWNER
            self._name(len(self.people) - 1)
        return self.cast.index(role)

    def first_owner(self, type_id: str) -> int | None:
        """Who the target value belongs to: the first record, the main person, the person of a further role (_of_further_person), or no one. A
        sheet without further persons (self.helps) holds no value of a further role: the target then goes to the main person, and add()
        refuses it."""
        if self.record_set:
            return 0
        if not self.shown or not _person_owned(type_id):
            return None
        return self._person_of(_other_role(self.document, type_id)) if self.helps and _of_further_person(self.document, type_id) else 0

    def owner_of(self, type_id: str) -> int | None:
        """Who a new value of the type belongs to on a sheet with one record: a person (the first one most often; the person of a
        further role for a value of that role), or no one."""
        if not self.shown or not _person_owned(type_id):
            return None
        if _of_further_person(self.document, type_id):
            return self._person_of(_other_role(self.document, type_id))
        if taxonomy.ENTITY[type_id].label_class not in (OTHER_PERSON_FIELD_CLASSES if self.structured else OTHER_PERSON_CLASSES):
            return 0
        return self.rng.choices(range(len(self.people)), ([4, 2] + [1] * len(self.people))[:len(self.people)])[0]

    def _role(self, owner: int | None) -> str:
        """The role of the owner of a value in the scene of the document type, for the makers (makers.Context.role): every row of a
        record set has the role of the main person, a person of a sheet with one record the role that the sheet gave them (self.cast).
        A value without a person has none."""
        if owner is None:
            return ""
        return self.scene.main_person if self.record_set else self.cast[owner]

    def _minor(self, person: Person) -> bool:
        """True if the person is under MINOR_AGE at the date of the document."""
        return (self.today.year - person.birth.year - ((self.today.month, self.today.day) < (person.birth.month, person.birth.day))) < MINOR_AGE

    def _make(self, type_id: str, owner: int | None, row: int | None = None) -> Made | None:
        """A value of the type for the owner, or None when the type does not fit the person or the sheet: makers.Unfit, a value of adult
        life for a person under MINOR_AGE, a piece of a class that the kind does not allow, a string that the sheet already has with
        another class, the same value again, a text with an apostrophe in a document with SQL literals (SQL_LITERAL_DOCUMENTS), or on a
        form, a table or a file the field label of another value of the owner (a record does
        not hold two fields with one label), a label that speaks of a person when the sheet holds none, or of a birth when the document
        type lists none.
        A value whose own pieces give one string two classes is not taken either ("Santa Cruz de Tenerife" as the town and as the
        province of one address, LOCATION and REGION_OR_COUNTRY since label space v2).
        A value of a type of TAG_CARRIED stands alone in a file of a fixed syntax: the line of its tag is its carrier (_under_its_tag).
        The maker gets the document type, the label style and the date style of the sheet, and with the values of the owner the
        organisations of the sheet: the mailbox of a person of a further row is made from the organisation that the sheet names.
        A full date in digits whose year has another width than the dates of the sheet is made again (_in_year_width). So is a value
        with a part of a class that the kind does not allow (KIND_TRIES): the maker of a citation draws its party, a person or an
        organisation, and a sheet without a named person takes a citation whose party is an organisation. So is a value of a later
        time than the date of the sheet (_first_year): an amount in euros, an IBAN or a mobile number on a sheet of long ago.
        A further row of a record set gets the values of the first row as Context.column: the maker writes the value like the first row
        (the same format, field label and way of writing) or raises Unfit, and the cell stays empty. The cells of one column can hold the
        same value. In a household the values of the home of every row are those of the first person: one home.
        `row`: the record of the value, when it is not the one of its owner: an item row of a document type about one person. Its maker
        sees the values of the person that stand outside the rows."""
        row = (owner or 0) if row is None else row
        column = self.made[0] if self.rows > 1 and row else {}
        person = self.people[owner or 0 if self.itemised else 0 if self.family and type_id in pooled.HOUSEHOLD_TYPES else row]
        minor = owner is not None and self._minor(person)
        if minor and (taxonomy.ENTITY[type_id].label_class in ADULT_LIFE_CLASSES or type_id in ADULT_LIFE_TYPES):
            return None
        shared = [held for held in self.made[0] if held not in self.item_columns] if self.itemised else [held for held in self.made[0] if held in ORGANISATION_TYPES]
        values = {**{held: self.made[0][held] for held in shared}, **self.made[row]} if row else self.made[0]
        context = Context(self.lang, self.country, self.layout, person, self.pools, self.today, values, column, self.document.id, self.label_style, self.date_style,
                          self.english_keys, self._role(owner))
        if type_id == "company_name" and self.shown and self.document.domain in common.EMPLOYER_DOMAINS and not common.has_work(context):
            return None  # the company of such a document is the employer of the person: none for a person whose sheet says that they have no work (D21)
        for _ in range(KIND_TRIES):
            made = self._in_year_width(type_id, context)
            if made is None:
                return None
            if all(_allows(self.kind, part.label_class) for part in made.parts) and self._first_year(type_id, made) <= self.today.year:
                break
        else:
            return None  # every value had a part of a class that the kind of the sheet does not allow, or was of a later time than its date
        if self.document.id in SQL_LITERAL_DOCUMENTS and "'" in made.text:
            return None  # no exact copy of the value is right SQL
        if type_id in TAG_CARRIED and self.document.id in SYNTAX_FILES and self.layout in WRITTEN_CELL_LAYOUTS:
            made = _under_its_tag(made)
        shown = self._cue(type_id, made, owner)
        if shown is None or self.blocked and shown in self.labels[row]:
            return None  # a file of a fixed syntax has no tag for the value, or its block holds the tag already
        # the field of a party of a message holds several values of that party: the account line, the name, the address
        of_party = made.cue in registry_finance.ROLE_TAGS.get(self.document.id, {}).values()
        if self._is_misplaced(made.cue) or self.structured and made.cue in self.labels[row] and not of_party or self._is_out_of_place(type_id, made):
            return None
        if type_id == "employment_status" and common.age_on(person, self.today) >= RETIREMENT_AGE and not common.RETIRED.search(made.value):
            return None  # one coherent profile (D21): no status of a job at this age
        # A label of the other language than the labels that the sheet shows (D18; self.key_language): cod_postal beside user_id in a file
        # with keys. In a file with labels in words every label is of the document language: an English key or label of the label lists
        # of that language (user_id, apikey, "Customer ID") is not taken beside them (review of round 5: 25 of 410 such sheets held
        # one). A file of a fixed syntax shows the tag of the syntax, which is of no country.
        if (self.label_style != "words" or self.layout in KEY_LABEL_LAYOUTS) and common.key_language(shown, self.lang) not in ("", self.key_language):
            return None
        own: dict[str, str] = {}  # the strings of the pieces of this value: a town with the name of its province is one string in two classes
        for part in makers.pieces(type_id, made):
            string = made.text[part.start:part.end].casefold()
            if not _allows(self.kind, part.label_class) or self.taken.get(string, part.label_class) != part.label_class or own.setdefault(string, part.label_class) != part.label_class:
                return None
            if part.label_class != "PERSON_NAME" and string in self.names or minor and part.label_class in ADULT_LIFE_CLASSES:
                return None
        return None if type_id not in column and not made.parts and made.value.casefold() in self.taken else made

    @staticmethod
    def _first_year(type_id: str, made: Made) -> int:
        """The first year in which a paper could hold this value: the latest first year of the types of its pieces (first_year), of
        its format (FORMAT_YEARS), of a word of its cue or its text (CUE_YEARS), of the euro or the real for an amount that names
        it (CURRENCY_YEARS), of the IBAN for an account number of that form, and of the mobile phone for a phone number that is
        not in a format for a landline (see FIRST_YEARS)."""
        label_class = taxonomy.ENTITY[type_id].label_class
        years = [first_year(part.entity_type) for part in makers.pieces(type_id, made)]
        years += [year for start, year in FORMAT_YEARS.get(type_id, {}).items() if made.format.startswith(start)]
        years += [year for word, year in CUE_YEARS.get(type_id, {}).items() if word.casefold() in f"{made.cue} {made.text}".casefold()]
        if label_class in MONEY_CLASSES:
            years += [year for names_it, year in CURRENCY_YEARS.values() if names_it.search(made.text)]
        if label_class == ACCOUNT_CLASS and IBAN_SHAPE.fullmatch(made.value):
            years.append(IBAN_YEAR)
        if type_id in MOBILE_TYPES and not made.format.startswith(LANDLINE_FORMAT):
            years.append(MOBILE_YEAR)
        return max(years)

    def _in_year_width(self, type_id: str, context: Context) -> Made | None:
        """A value of the maker whose full date in digits, if it is one, has the year width of the dates of the sheet: a value of another
        width is made again, DATE_TRIES times at most. None for makers.Unfit and when no try gave the width."""
        for _ in range(DATE_TRIES):
            try:
                made = makers.make(type_id, self.rng, context)
            except Unfit:
                return None
            if not self.year_digits or self._year_digits(type_id, made) in (0, self.year_digits):
                return made
        return None

    def _cue(self, type_id: str, made: Made, owner: int | None) -> str | None:
        """The cue under which the sheet shows a value of the owner: the cue of the maker, and in a file of a fixed syntax the tag of
        the syntax for the value (registry_finance.file_tag; the lead's decision D23), in a message with a field for each party the
        tag of the party that the owner is (registry_finance.ROLE_TAGS). None when the syntax has no tag for the value: the sheet
        does not take it. The makers keep their own cue (self.made), so that a further row of a column is still written like the
        first row."""
        return registry_finance.file_tag(self.document.id, type_id, made, self._role(owner))

    def _is_misplaced(self, label: str) -> bool:
        """True if a form, a table or a file of this document type does not hold the label: it speaks of a person and the sheet holds none
        ("Employer", "Country of residence"), or it speaks of a birth and the document type lists none (BIRTH_LABEL). The makers leave out
        the labels of another domain; they do not know if the sheet shows a person."""
        if not self.structured:
            return False
        of_person = not self.shown and bool(PERSON_LABEL.search(label))
        return of_person or bool(BIRTH_LABEL.search(label)) and not BIRTH_TYPES & set(self.document.entity_types)

    def _is_out_of_place(self, type_id: str, made: Made) -> bool:
        """True if the layout does not hold the text of the value: a "label: value" line in a message format (FIELD_LINE), a text that
        brings its field label in running text, in speech or in a message (SENTENCE_LAYOUTS, OWN_LABEL; the lead's decision D24), or on
        a layout that a program writes a date with the month in words."""
        if self.layout in common.MACHINE_LAYOUTS and taxonomy.ENTITY[type_id].label_class in DATE_CLASSES and WORDS_OF_A_DATE.search(made.value):
            return True
        if self.layout in WRITTEN_CELL_LAYOUTS:
            return bool(made.cue) and made.text.startswith(made.cue) and FIELD_LINE.match(made.text, len(made.cue)) is not None
        return self.layout in SENTENCE_LAYOUTS and OWN_LABEL.fullmatch(made.text, 0, makers.pieces(type_id, made)[0].start) is not None

    def _commit(self, type_id: str, owner: int | None, made: Made, row: int | None = None) -> None:
        """Put a made value on the sheet, in the record of its owner or in the item row `row`. A full name gets its short forms
        (FORMS_SHARE): in running text always."""
        row = (owner or 0) if row is None else row
        person = self.people[owner or 0]
        # in a talk also a name with a title or a middle initial: "Illawarra G. Abdulla" is "Illawarra" later (pilot 3: no form, and the text said it)
        spoken = self.layout in SPEECH_LAYOUTS and person.given in made.text.split() and made.text.endswith(person.family)
        plain_name = type_id == "person_full_name" and (made.text == f"{person.given} {person.family}" or spoken)
        short_forms = plain_name and (not self.structured or self.rng.random() < FORMS_SHARE)
        forms = [name for name in (person.given, person.family) if len(name) >= 3] if short_forms else []
        if forms and self.rng.random() < INITIAL_FORM_SHARE:
            forms.append(f"{person.given[0]}. {person.family}")
        self.values.append(_Value(owner, type_id, made, tuple(forms), row))
        if type_id not in self.made[row]:  # a type that the record holds several times (CITATION_COUNTS, HEADING_NAMES) counts once
            self.per_family[owner, taxonomy.family(taxonomy.ENTITY[type_id].label_class)] += 1
        self.made[row][type_id] = made
        self.labels[row].update((made.cue, self._cue(type_id, made, owner)))
        self.year_digits = self.year_digits or self._year_digits(type_id, made)
        for part in makers.pieces(type_id, made):
            self.taken[made.text[part.start:part.end].casefold()] = part.label_class

    @staticmethod
    def _year_digits(type_id: str, made: Made) -> int:
        """The digits of the year of a value that is a full date in digits (NUMERIC_DATE): 2 or 4; 0 for every other value."""
        found = NUMERIC_DATE.fullmatch(made.value) if taxonomy.ENTITY[type_id].label_class in DATE_CLASSES else None
        return len(found.group(1) or found.group(2)) if found else 0

    def _excluded(self, type_id: str, row: int) -> bool:
        """True if the record holds a type that excludes this one: another number of the same role or group (taxonomy.exclusive_types), or on
        a form, a table or a file the name of the person in the other way (whole beside its parts, or whole twice) or the place in the
        other way (the whole address beside the town, the region or the postal code), or the name of a drug beside a dose that names it."""
        held = self.made[row]
        if any(other in held for other in self.exclusive.get(type_id, ())):
            return True
        if self.structured and (type_id in ADDRESS_PARTS and WHOLE_ADDRESSES & set(held) or type_id in WHOLE_ADDRESSES and ADDRESS_PARTS & set(held)):
            return True
        if self.structured and type_id == "medication_name" and "medication_dose" in held and held["medication_dose"].format == contact.DOSE_WITH_DRUG:
            return True  # the dose names the drug: one record says it once
        if not self.structured or type_id not in WHOLE_NAMES | NAME_PARTS:
            return False
        return any(other in held for other in (WHOLE_NAMES | NAME_PARTS if type_id in WHOLE_NAMES else WHOLE_NAMES) if other != type_id)

    def add(self, type_id: str, owner: int | None, sources: bool = True, again: bool = False) -> bool:
        """Put a value of the type on the sheet. False when the sheet cannot hold the type (self.types), when its person cannot stand on
        the sheet (NO_OWNER), when the owner has the type, has enough values of the class or facts of two other special categories
        (_too_special) or two sensitive facts that stand apart (_piles_up), is a further person who got no name, lacks the value that the
        type stands beside and cannot get it (NEEDS: the
        card of an expiry date; LOOSE_NEEDS: only on a sheet that can hold such a value), has a type that excludes it (_excluded) or has a value that was made
        from this type (_sources; two types that read each other stand in any order; an organisation is read by the values of every person
        of a sheet with one record), when the type has more than its share of the values of its class in the plan (Quota.over_share),
        when it is a generic number of another country that has its tenth in a country with a national number (Quota.crowds_out), or
        when no value fits.
        A value that the type is made from is put on the sheet first: always the name of an organisation, when the document type
        lists one (the mailbox and the website are made from it), and in SOURCE_SHARE of the cases another value. In the data of a person
        the name of a party or a union is taken only beside a membership of that person.
        `again`: the sheet needs the value; it is taken also when its type is over its share."""
        label_class, reads, row = taxonomy.ENTITY[type_id].label_class, makers.AFTER.get(type_id, ()), owner or 0
        if owner == NO_OWNER or type_id not in self.types or type_id in self.made[row]:
            return False
        if self._has_most(owner, label_class) or self._too_special(type_id, row) or self._piles_up(type_id, row):
            return False
        if owner and not self.record_set and label_class != "PERSON_NAME" and not self.per_family[owner, "PERSON_NAME"]:
            return False  # a further person without a name gets no value: the writer would invent the name
        readers = self.made.values() if type_id in ORGANISATION_TYPES and not self.record_set else (self.made[row],)
        rows = self.rows if self.record_set else 1  # the values that the type adds: one in every row of a list of persons
        if not again and self.quota.over_share(type_id, rows) or self._excluded(type_id, row):
            return False
        if self.quota.crowds_out(type_id, self.country, rows):
            return False  # a generic number of another country beside the national number of the country: a tenth, also for a sheet that asks for it
        if any(type_id in _sources(other) and other not in reads for held in readers for other in held):
            return False
        member_name = type_id in MEMBER_FACT_NAMES and self.member_data
        needs = NEEDS.get(type_id, ())
        if type_id in LOOSE_NEEDS and not set(needs) & set(self.types):
            needs = ()  # the sheet can hold none of them: the maker decides (the code of a bank beside the name of the bank)
        if needs and not any(other in self.made[row] for other in needs) and not any(
                self.add(other, self._source_owner(other, owner), again=True) and other in self.made[row] for other in needs):
            return False
        if sources:
            listed = [source for source in _sources(type_id) if source in self.types]
            # a source that the document always holds (taxonomy.MUST_HOLD) comes before the value that is made from it: the card number
            # before its security code, else the sheet could not take the card number any more
            must_hold = [source for source in listed if source in taxonomy.MUST_HOLD.get(self.document.id, ())]
            for source in must_hold:  # each of them: the nationality and the date of issue before the zone of a visa that reads both
                self._add_sources([source], owner, True)
            if not must_hold:
                self._add_sources(listed, owner, member_name)
        if member_name and not any(source in self.made[row] for source in reads):
            return False
        made = self._make(type_id, owner)
        if made is None:
            return False
        self._commit(type_id, owner, made)
        if self.structured and type_id in NAME_PARTS:  # a name in parts: the given name and the surname ("Forename" without "Surname" was made)
            for part in ("person_given_name", "person_family_name"):
                self.add(part, owner, again=True)
        if self.structured and type_id in STREET_LINES:  # a street line in a field of its own: the town and the postal code stand in theirs
            self.add("city", self._source_owner("city", owner), again=True)
            for postal_code in POSTAL_CODES:
                if self.add(postal_code, self._source_owner(postal_code, owner), again=True):
                    break
        return True

    def holds_birth_date(self) -> bool:
        """True if the main person holds a birth date; a sheet of today without one takes a birth date type of its list now (one
        that is not over its share of the class first). False when no such value fits, and for a sheet with a date of long ago
        that holds none: its child was not born from YOUNG_BIRTH_YEAR on."""
        listed = [type_id for type_id in self.types if taxonomy.ENTITY[type_id].label_class == "DATE_OF_BIRTH"]
        if any(type_id in self.made[0] for type_id in listed):
            return True
        return not self.old and any(self.add(type_id, self.first_owner(type_id), again=True) for type_id in sorted(self.rng.sample(listed, len(listed)), key=self.quota.over_share))

    def _too_special(self, type_id: str, row: int) -> bool:
        """True if the type would give the record a fact of one more special category than one person holds (taxonomy.MOST_SPECIAL_CATEGORIES;
        the lead's decision D21). Not in a document type whose scene asks for more (taxonomy.SEVERAL_CATEGORIES)."""
        category = taxonomy.special_category(type_id)
        if not category or self.document.id in taxonomy.SEVERAL_CATEGORIES:
            return False
        held = {taxonomy.special_category(other) for other in self.made[row]} - {"", category}
        return len(held) >= taxonomy.MOST_SPECIAL_CATEGORIES

    def _piles_up(self, type_id: str, row: int) -> bool:
        """True if the type would give the record one more sensitive fact that stands apart than one person holds
        (MOST_APART_FACTS; _stands_apart): substance use, mental health, sexual and reproductive health, gender-affirming care."""
        return _stands_apart(type_id) and sum(map(_stands_apart, self.made[row])) >= MOST_APART_FACTS

    def _add_sources(self, listed: list[str], owner: int | None, needed: bool) -> None:
        """Put on the sheet a value that another value is made from, when the sheet holds none of them: the name of an organisation or
        a needed value in every case (the first of them that fits; a needed value also when its type is over its share of the class),
        another value in SOURCE_SHARE of the cases."""
        row = owner or 0
        if not listed or any(source in self.made[row] or source in ORGANISATION_TYPES and source in self.made[0] for source in listed):
            return
        organisations = [source for source in listed if source in ORGANISATION_TYPES]
        if not organisations and not needed and self.rng.random() >= SOURCE_SHARE:
            return
        for source in self.rng.sample(organisations or listed, len(organisations or listed)):
            if self.add(source, self._source_owner(source, owner), sources=False, again=needed):
                return

    def _source_owner(self, source: str, owner: int | None) -> int | None:
        """Who a value belongs to that the maker of a value of `owner` reads: the record of that value in a record set, else the same
        person (the main person when the reader has none: the membership beside the name of a party), the person of a further role
        for a value of that role (_of_further_person: the account of the beneficiary that a bank code of an MT103 reads), or no one
        for a value without a person (the organisation of a mailbox)."""
        if self.record_set:
            return owner
        if not self.shown or not _person_owned(source):
            return None
        if _of_further_person(self.document, source):
            return self._person_of(_other_role(self.document, source))
        return 0 if owner is None else owner

    def _name(self, owner: int) -> None:
        """Give a person the name that introduces them: the name types that the document type lists, in a random order by their weights
        (PRIMARY_NAMES), until one fits. The types that are over their share of the names of the plan are tried after the others. In a
        document that names no person by the given name alone (by_surname) the name is one that tells the surname, when the document
        type lists one: also for a person who has the given name as the target value of the sheet."""
        casual = {"person_given_name": 3} if self.layout in CASUAL_LAYOUTS else {}
        listed = [type_id for type_id in PRIMARY_NAMES if type_id in self.types]
        with_surname = [type_id for type_id in listed if type_id in SURNAME_NAMES] if self.by_surname else []
        if self.signed and not self.structured:  # the full name (D27): the addressee by the name itself, a further person also in a signature block
            with_surname = [type_id for type_id in listed if type_id in (FULL_NAME_TYPES if owner else ("person_full_name",))] or with_surname
        listed = with_surname or listed

        def named() -> bool:
            return any(type_id in self.made[owner] for type_id in with_surname) if with_surname else bool(self.per_family[owner, "PERSON_NAME"])

        for over_share in (False, True):
            group = [type_id for type_id in listed if self.quota.over_share(type_id) == over_share]
            while group and not named():
                type_id = self.rng.choices(group, [PRIMARY_NAMES[type_id] * casual.get(type_id, 1) for type_id in group])[0]
                group.remove(type_id)
                self.add(type_id, owner, again=True)

    def fill(self) -> None:
        """The values of the sheet: the records of a list of persons (_fill_records), or the values of one record or of a table about
        one person (_fill_one). Then the fields of the block that are not personal data (_add_columns)."""
        low, high = VALUE_COUNTS.get(self.layout, PROSE_VALUE_COUNT)
        if self.bare:
            self._fill_bare()
        elif self.record_set:
            self._fill_records(low)
        else:
            self._fill_one(low, high)
        self._add_columns()

    def _fill_bare(self) -> None:
        """The values of a sheet with a bare value (decision D40 N1): the target, the name of the person, what a document of this type
        always holds (taxonomy.MUST_HOLD: the date of a booking chat; _bare_types leaves out a document type that always holds a
        value that no shape shows), then other values that their shape shows and that are no such number (BARE_NUMBER_CLASSES) up
        to a count between the two and the most of the layout (BARE_VALUES; the most while the plan lacks tables without a header on a
        layout that can hold one: a table needs TABLE_VARIATION_VALUES written values), and what defines the document. A value can bring a
        second one (the parts of a name, the value that it
        stands beside): a sheet that then holds more than the most of its layout is not used."""
        self._name(0)
        self._must_hold(self.owner_of)
        most = BARE_VALUES[self.layout]
        for_table = self.layout in TABLE_LAYOUTS and self.quota.wants(BARE_VARIATIONS[1:], BARE_SHARE / len(BARE_VARIATIONS))
        count = most if for_table else self.rng.randint(min(len(self.values), most), most)
        for type_id in self.rng.sample(self.types, len(self.types)):
            if len(self.values) >= count:
                break
            if taxonomy.ENTITY[type_id].label_class not in BARE_NUMBER_CLASSES:  # one bare number, the target: the plan steers its class
                self.add(type_id, self.owner_of(type_id), sources=False)
        self._needed(self.owner_of)
        self.coherent = self.coherent and len(self.values) <= BARE_VALUES[self.layout]

    def _fill_one(self, low: int, high: int) -> None:
        """The names, the values that a document of this type always holds, then the other values up to the count of the layout, then the
        values that every sheet needs. A further person for whom no name can be made leaves the sheet: every person beside the main person
        has a name (the lead's decision D16). A table or a CSV file about one person: the values of the person above the table
        (ITEM_HEAD_VALUES; up to the fewest values of the layout when the document type has no type for its rows), then the item rows."""
        if self.itemised and self.layout == "csv":
            self._limit_constant_columns()
        if self.kind == "named":
            self._name(0)
            owner = 1
            while owner < len(self.people):
                self._name(owner)
                if self.per_family[owner, "PERSON_NAME"]:
                    owner += 1
                else:
                    del self.people[owner], self.cast[owner]  # the persons after this one have no value yet: they move up
        self._must_hold(self.owner_of)
        self._role_must_hold()
        self._issuer(self.owner_of)
        self._heading_name()
        least = taxonomy.MIN_SHEET_VALUES.get(self.layout, 0)
        with_rows = self.itemised and bool(_item_columns(self.document.id, self.country, self.lang, self.kind))
        if with_rows:  # the values of the person above the table, and the first item row
            self._fill_to(self.rng.randint(*ITEM_HEAD_VALUES), self.owner_of)
        else:
            self._fill_to(self.rng.randint(low, high) + (self.rng.randint(*BLOCK_MORE_VALUES) if self.blocked and not self.itemised else 0), self.owner_of)
            for type_id in sorted(self.types, key=self.quota.over_share):  # a form is not left empty: more of the types that it lists, at last one that is over its share
                if len(self.values) >= least:
                    break
                self.add(type_id, self.owner_of(type_id), again=True)
        self._hard_negatives(self.owner_of)
        self._needed(self.owner_of)
        self._labelled_twins(self.owner_of)
        self._citations()
        if self.itemised:
            self._fill_items()

    def _heading_name(self) -> None:
        """The heading name of the document (HEADING_NAMES; decision D40, J5; final step, item 6): the title and the surname of its
        advocate general, both in capitals, with two pieces: the job noun of the title (HEADING_TITLE_TYPE) and the surname. The
        person of the role joins the sheet with a name; the heading name is one more value of that person. A sheet without persons
        has no such heading, and no more a sheet that holds the job noun or the surname in another class."""
        role, share = HEADING_NAMES.get(self.document.id, ("", 0.0))
        if self.kind != "named" or self.rng.random() >= share:
            return
        owner = 0 if role == self.scene.main_person else self._person_of(role)
        if owner == NO_OWNER:
            return
        person = self.people[owner]
        title = HEADING_TITLES[self.lang][person.sex == "F"]
        text = f"{title} {person.family.upper()}"
        parts = (makers.Part(0, len(_title_noun(title)), taxonomy.ENTITY[HEADING_TITLE_TYPE].label_class, HEADING_TITLE_TYPE),
                 makers.Part(len(title) + 1, len(text), taxonomy.ENTITY[HEADING_TYPE].label_class, HEADING_TYPE))
        if all(self.taken.get(text[part.start:part.end].casefold(), part.label_class) == part.label_class for part in parts):
            self._commit(HEADING_TYPE, owner, Made(text, len(title) + 1, len(text), HEADING_FORMAT, parts=parts))

    def _citations(self) -> None:
        """The citations of court decisions of a document type that holds several (CITATION_COUNTS): values of CITATION_TYPE until the
        sheet has a number of them between the fewest and the most. A sheet that cannot hold the fewest is not used."""
        if self.document.id not in CITATION_COUNTS:
            return
        least, most = CITATION_COUNTS[self.document.id]
        wanted, held = self.rng.randint(least, most), sum(1 for value in self.values if value.type_id == CITATION_TYPE)
        for _ in range(CITATION_TRIES * wanted):
            if held >= wanted:
                break
            made = self._make(CITATION_TYPE, None)
            if made is not None:
                self._commit(CITATION_TYPE, None, made)
                held += 1
        self.coherent = self.coherent and held >= least

    def _block_rows(self) -> list[int]:
        """The records of the block of the sheet: the rows that hold a value, and in a list every row (each holds the columns that
        are not personal data)."""
        if not self.blocked:
            return []
        rows = {value.row if self.rows > 1 else 0 for value in self.values if self._in_block(value)}
        return sorted(rows | set(range(self.rows)) if self.plain else rows)

    def complete(self) -> bool:
        """True if the sheet has the fewest values of its layout (taxonomy.MIN_SHEET_VALUES; a file without a person counts its plain
        numbers, _plain_numbers, and holds one labelled value or more), what defines its document type (_needed) and,
        as a list, LEAST_COLUMNS columns (in a list of persons: columns with a label class; else also the columns that are not
        personal data) and RECORD_ROWS[0] records or more. A sheet whose document type
        lists too few types that fit its persons is not used."""
        labelled = len(self.item_columns) if self.itemised else len(self.made[0])
        plain = 0 if self.record_set and self.shown else len(self.plain) + len({item.label for item in self.items if item.label})
        columns = labelled + plain >= LEAST_COLUMNS
        as_list = columns and len(self._block_rows()) >= RECORD_ROWS[0] if self.rows > 1 else True
        least = taxonomy.MIN_SHEET_VALUES.get(self.layout, 0)
        return self.coherent and as_list and len(self.values) >= max(least - _plain_numbers(self.document), min(least, 1))

    def _fill_to(self, count: int, owner_of: Callable[[str], int | None]) -> None:
        """Add values until the sheet has `count`: 0 to 2 of the background types that the document type lists, then its other types, the
        most open one (GREEDY_SHARE) or one at random. A sheet whose document type lists too few types takes more background types."""
        greedy = sorted(self.types, key=lambda type_id: (*self.quota.ratio(type_id), self.rng.random()))
        background = [type_id for type_id in greedy if type_id in taxonomy.BACKGROUND]
        greedy = [type_id for type_id in greedy if type_id not in taxonomy.BACKGROUND]
        loose = self.rng.sample(greedy, len(greedy))
        drawn = self.rng.choices(*BACKGROUND_COUNTS)[0]
        for type_id in background[:drawn]:
            self.add(type_id, owner_of(type_id))
        while len(self.values) < count and (greedy or loose):
            queue = greedy if greedy and (not loose or self.rng.random() < GREEDY_SHARE) else loose
            type_id = queue.pop(0)
            self.add(type_id, owner_of(type_id))
        for type_id in background[drawn:]:
            if len(self.values) >= count:
                break
            self.add(type_id, owner_of(type_id))

    def _hard_negatives(self, owner_of: Callable[[str], int | None]) -> None:
        """Every sheet holds a context value, and a sheet with a birth date holds another date: a type that is not over its share of the
        class when the document type lists one."""
        classes = {part.label_class for value in self.values for part in makers.pieces(value.type_id, value.made)}
        wanted = [] if any(taxonomy.CLASS[label_class].tier == "context" for label_class in classes) else ["context"]
        if "DATE_OF_BIRTH" in classes and not classes & OTHER_DATE_CLASSES:
            wanted.append("date")
        for want in wanted:
            fitting = [type_id for type_id in self.rng.sample(self.types, len(self.types))
                       if (taxonomy.ENTITY[type_id].label_class in OTHER_DATE_CLASSES if want == "date"
                           else taxonomy.CLASS[taxonomy.ENTITY[type_id].label_class].tier == "context")]
            for type_id in sorted(fitting, key=self.quota.over_share):
                if self.add(type_id, owner_of(type_id), again=True):
                    break

    def _labelled_twins(self, owner_of: Callable[[str], int | None]) -> None:
        """A sheet with a value of a type of taxonomy.LABELLED_TWINS also holds a value of the type that the table names: the labelled
        neighbour that only the cue tells from it (the file number of a court beside the number of a civil record, an order number
        beside a booking reference). It is the one value of a sheet that the list of its document type need not hold: the hard
        negative goes before the list. Where no maker serves the named type in the country, or no value of it fits the document, the
        sheet takes the type of the same class that stands in for it (TWIN_STAND_INS; labelled_twins). The sheet gets none where no maker
        serves either, where the kind of the sheet
        does not allow its class, and where no value of it fits (a file of a fixed syntax without a tag for it)."""
        for type_id in taxonomy.LABELLED_TWINS:
            twins = labelled_twins(type_id, self.country, self.lang)
            held = {value.type_id for value in self.values}
            if type_id in held and not held & set(twins):
                for twin in twins:  # the named type, then its stand-in: the first of which a value fits the sheet
                    if _fits_kind(self.kind, twin):
                        if twin not in self.types:
                            self.types.append(twin)
                        if self.add(twin, owner_of(twin), again=True):
                            break

    def _must_hold(self, owner_of: Callable[[str], int | None]) -> None:
        """The values that a document of this type always holds (taxonomy.MUST_HOLD): each of these types that the sheet can hold (the
        country serves it and the kind of the sheet allows it). A type counts as held when its owner holds the same fact in another form
        (_in_another_form). When one of them cannot be made, the sheet is not coherent and is not used."""
        for type_id in taxonomy.MUST_HOLD.get(self.document.id, ()):
            if type_id in self.types and not any(type_id in held for held in self.made.values()):
                owner = owner_of(type_id)
                if not self.add(type_id, owner, again=True) and not self._in_another_form(type_id, owner):
                    self.coherent = False

    def _role_must_hold(self) -> None:
        """The values of the person of a further role that every sheet of the document type holds (ROLE_MUST_HOLD): the account of
        the beneficiary of a customer transfer; that person joins the sheet with a name (_person_of). When one of them cannot be
        made, the sheet is not coherent and is not used."""
        for type_id in ROLE_MUST_HOLD.get(self.document.id, ()):
            if not any(type_id in held for held in self.made.values()) and not self.add(type_id, self.owner_of(type_id), again=True):
                self.coherent = False

    def _issuer(self, owner_of: Callable[[str], int | None]) -> None:
        """A letter, a report, a certificate, a bill and minutes name the organisation that issues them (the lead's decision D27): a
        sheet of such a document type without the name of an organisation takes the type of its issuer (taxonomy.ISSUERS), else the
        first organisation type of its list that fits."""
        if self.signed and not any(type_id in ORGANISATION_TYPES for held in self.made.values() for type_id in held):
            issuer = taxonomy.ISSUERS.get(self.document.id.removesuffix("_pdf_text"))  # the text layer of a bill has the issuer of the bill
            for type_id in sorted(self.types, key=lambda type_id: type_id != issuer):
                if type_id in ORGANISATION_TYPES and self.add(type_id, owner_of(type_id), again=True):
                    break

    def _in_another_form(self, type_id: str, owner: int | None) -> bool:
        """True if the owner holds the fact of the type in another form: a type that excludes this one (the name in parts for the full name,
        another number of its one-of group), the full name in a signature block or beside one (FULL_NAME_TYPES), or as many values of its
        class as one person has (another form of the birth date)."""
        label_class, held = taxonomy.ENTITY[type_id].label_class, self.made[owner or 0]
        if type_id in FULL_NAME_TYPES and FULL_NAME_TYPES & set(held) or self._excluded(type_id, owner or 0):
            return True
        return self._has_most(owner, label_class)

    def _has_most(self, owner: int | None, label_class: str) -> bool:
        """True if the owner holds as many values of the family of the class as one person has (MAX_PER_FAMILY)."""
        family = taxonomy.family(label_class)
        return self.per_family[owner, family] >= MAX_PER_FAMILY.get(family, DEFAULT_MAX_PER_FAMILY)

    def _needed(self, owner_of: Callable[[str], int | None]) -> None:
        """The values that define the document. A sheet of a document type with core types (taxonomy.CORE_TYPES) holds one of them: without
        one the sheet is not coherent and is not used. The lines of a log and a payload name the host that wrote them: such a sheet takes
        a host name that its document type lists, else the writer invents one that has no label."""
        on_sheet = {value.type_id for value in self.values}
        core = taxonomy.CORE_TYPES.get(self.document.id, ())
        if core and not on_sheet & set(core):
            fitting = [type_id for type_id in core if type_id in self.types]
            self.coherent = self.coherent and any(self.add(type_id, owner_of(type_id), again=True) for type_id in self.rng.sample(fitting, len(fitting)))
        if self.layout in HOST_LAYOUTS and not on_sheet & set(HOST_TYPES):
            for type_id in HOST_TYPES:
                if self.add(type_id, owner_of(type_id), again=True):
                    break

    def _fill_records(self, least: int) -> None:
        """A record set: the first row is filled like a sheet with one record; each further row gets the same types, written like the
        first row (the column rule of makers: _make). A value that the person of the row cannot have leaves its cell empty; a person
        whose name the name column cannot hold gives the row to another person (_fill_row, ROW_TRIES). Rows are added until the sheet
        has `least` values."""
        if self.kind == "named":
            self._name(0)
        self._must_hold(lambda type_id: 0)
        self._issuer(lambda type_id: 0)
        # the columns of the list: those with a label class, beside the columns that are not personal data (add_lookalikes)
        self._fill_to(max(len(self.values), LEAST_COLUMNS, self.rng.randint(*RECORD_COLUMNS) - self.plain_columns), lambda type_id: 0)
        self._hard_negatives(lambda type_id: 0)
        self._needed(lambda type_id: 0)
        self._labelled_twins(lambda type_id: 0)
        columns = [value.type_id for value in self.values]
        row = 1
        while row < self.rows or len(self.values) < least and row < MAX_ROWS:
            if row == len(self.people):
                self.people.append(self._row_person(row))
            for _ in range(ROW_TRIES):  # a person whose name the column can hold
                if self._fill_row(row, columns):
                    break
                self.people[row] = self._row_person(row)
            else:
                self.coherent = False
            row += 1
        self.rows = row

    def _fill_row(self, row: int, columns: list[str]) -> bool:
        """Give a further row of a record set a value of each column. False when a name of the person cannot be made (the column
        writes names in a way that this name does not have): the row is then left without a value, for another person. A row of a
        list of persons always has its name (the lead's decision D16)."""
        for type_id in columns:
            made = self._make(type_id, row)
            if made is not None:
                self._commit(type_id, row, made)
            elif taxonomy.ENTITY[type_id].label_class == "PERSON_NAME":
                self.values = [value for value in self.values if value.row != row]
                for key in [key for key in self.per_family if key[0] == row]:
                    del self.per_family[key]
                self.made.pop(row, None)
                self.labels.pop(row, None)
                return False
        return True

    def _limit_constant_columns(self) -> None:
        """A CSV file of the items of one person holds every value in its rows: a value of the person says the same in each row (the
        number of the meter, the name of the account holder). The sheet keeps CONSTANT_COLUMNS such types at most, beside the types of
        the item rows, the value that it already holds, the name of the person, and what the document type always holds or what
        defines it."""
        items = set(_item_columns(self.document.id, self.country, self.lang, self.kind))
        fixed = ({value.type_id for value in self.values} | set(PRIMARY_NAMES) | NAME_PARTS | set(taxonomy.MUST_HOLD.get(self.document.id, ()))
                 | set(taxonomy.CORE_TYPES.get(self.document.id, ())))
        others = [type_id for type_id in self.types if type_id not in items | fixed]
        kept = self.rng.sample(others, min(len(others), CONSTANT_COLUMNS))
        self.types = [type_id for type_id in self.types if type_id in items | fixed or type_id in kept]

    def _is_item(self, type_id: str) -> bool:
        """True if the value of the first record with this type stands in the item rows: a type of the rows of the document type
        (ITEM_COLUMNS), but for the date of the document itself, which stands once."""
        made = self.made[0][type_id]
        return type_id in ITEM_COLUMNS[self.document.id] and not (type_id == "date_event" and made.cue.casefold() in DOCUMENT_DATE_LABELS)

    def _fill_items(self) -> None:
        """The item rows of a table or a CSV file about one person (the lead's decision D23): the movements of the account, the doses
        of the vaccination record. The columns are the types of the rows that the first record holds (_is_item), filled up to a count of
        ITEM_COLUMN_COUNT. Each further row gets a value of each column for the same person, written like the first row (the column rule
        of the makers) and other than the rows above (ITEM_TRIES; a login that a person uses for every site stays the same). In a CSV
        file each further row also repeats the values of the person. A document type without a type for its rows (ITEM_COLUMNS ()) has
        rows of columns that are not personal data alone (the rooms of an inventory)."""
        columns = [value.type_id for value in self.values if self._is_item(value.type_id)]
        listed = [type_id for type_id in _item_columns(self.document.id, self.country, self.lang, self.kind) if type_id in self.types and type_id not in self.made[0]]
        wanted = self.rng.randint(*ITEM_COLUMN_COUNT)
        for type_id in self.rng.sample(listed, len(listed)):
            if len(columns) >= wanted:
                break
            if self.add(type_id, self.owner_of(type_id), again=True) and self._is_item(type_id):
                columns.append(type_id)
        self.item_columns = columns
        first_row = list(self.values)
        for row in range(1, self.rows):
            for value in first_row:
                if value.type_id in columns:
                    seen = {self.made[above][value.type_id].value for above in range(row) if value.type_id in self.made[above]}
                    for _ in range(ITEM_TRIES):
                        made = self._make(value.type_id, value.owner, row)
                        if made is None or made.value not in seen:
                            break
                    if made is not None:
                        self._commit(value.type_id, value.owner, made, row)
                elif self.layout == "csv":
                    self._commit(value.type_id, value.owner, value.made, row)

    def _add_columns(self) -> None:
        """The fields of the block that are not personal data. In the block of a document type about goods: 1 or 2 look-alike fields
        (ITEM_FIELDS; always in a list, else in ITEM_FIELDS_SHARE of the blocks), under a label in the label style of the sheet. In a
        list: the columns of PLAIN_COLUMNS. An XML file of a fixed syntax (registry_finance.XML_RECORDS) holds only the elements of
        its schema: no look-alike field."""
        fields = [field for field in ITEM_FIELDS if self.document.id in field[4] and self.document.id not in registry_finance.XML_RECORDS]
        if self.blocked and fields and (self.rows > 1 or self.rng.random() < ITEM_FIELDS_SHARE):
            for labels, looks_like, name, make, _ in self.rng.sample(fields, min(len(fields), self.rng.randint(1, 2))):
                label = makers.labels_in_style([labels[self.labels_in]], self.label_style)[0]  # a file with English keys names its item fields in English
                for row in range(self.rows):
                    self._item(looks_like, name, make(self.rng), False, label, row)
        if self.plain_columns:
            self._add_plain_columns()

    def _add_plain_columns(self) -> None:
        """The columns of a list that are not personal data (PLAIN_COLUMNS; the lead's decision D23): the columns of the document type
        up to the count of the sheet (the fields of ITEM_FIELDS count in), then the columns of any list while the list has fewer than
        PLAIN_COLUMN_COUNT[0]. The header is written in the label style and the key language of the sheet. A column whose header the
        record already has, or with a cell that is a value or a name of the sheet, is left out. A schema file (XML) takes only the
        columns of its document type."""
        labels = {label.casefold() for held in self.labels.values() for label in held} | {item.label.casefold() for item in self.items}
        fitting = [column for column in PLAIN_COLUMNS if (not column.where or self.document.id in column.where or self.document.domain in column.where)
                   and (column.keyed or self.label_style == "words")]
        own = [column for column in fitting if column.where]
        general = [column for column in fitting if not column.where and self.layout != "xml"]
        fields = len({item.label for item in self.items if item.label})
        for column, wanted in [(column, self.plain_columns) for column in self.rng.sample(own, len(own))] + [
                (column, PLAIN_COLUMN_COUNT[0]) for column in self.rng.sample(general, len(general))]:
            if fields + len(self.plain) >= wanted:
                continue
            label = makers.labels_in_style([column.labels[self.labels_in]], self.label_style)[0]  # a file with English keys names its columns in English
            cells = column.values(self.rng, self.labels_in, self.country, self.rows)
            if label.casefold() not in labels and not any(cell.casefold() in self.taken or cell.casefold() in self.names for cell in cells):
                labels.add(label.casefold())
                self.plain.append((column, label, cells))

    # ---- look-alikes ----

    def _item(self, looks_like: str, name: str, text: str, required: bool, label: str = "", row: int = 0) -> bool:
        """Add a look-alike, unless its string is a value or a name of the sheet, or holds an apostrophe in a document with SQL
        literals (SQL_LITERAL_DOCUMENTS)."""
        if text.casefold() in self.taken or text.casefold() in self.names or self.document.id in SQL_LITERAL_DOCUMENTS and "'" in text:
            return False
        self.taken[text.casefold()] = ""
        self.items.append(_Item(looks_like, name, text, required, label, row))
        return True

    def add_lookalikes(self) -> None:
        """The hard negative of the sheet outside its block: one look-alike at most (LOOKALIKE_SHARE), of a kind that fits the
        document (_lookalikes), a kind that the plan used little more often. A CSV sheet has none: every value of a CSV file stands in
        the block. A printed card or slip (taxonomy.CARD_DOCUMENTS) has none: an identity card names no flight. A bank or trade
        message has none beside its plain numbers (MESSAGE_NUMBERS): its syntax has no place for opening hours, an ISIN or the
        number of a form (review of build round 5: an ISIN or a CUSIP on 19 of 66 BAI2 sheets)."""
        if self.layout == "csv" or self.document.id in taxonomy.CARD_DOCUMENTS or self.document.id in MESSAGE_NUMBERS:
            return
        if self.rng.random() >= LOOKALIKE_SHARE["fields" if self.structured else "text"]:
            return
        kinds = self._lookalikes()
        if kinds:
            key, _, add = self.rng.choices(kinds, [weight / (1 + self.quota.lookalikes[key]) for key, weight, _ in kinds])[0]
            if add():
                self.quota.lookalikes[key] += 1

    def _lookalikes(self) -> list[tuple[str, float, Callable[[], bool]]]:
        """The kinds of look-alike that fit this sheet: (the key of the kind in the plan, its weight, the call that adds one).
        - The kinds of LOOKALIKES of the domain of the document; a free service number with its cue and a public short number in the
          domains that name them. In running text the writer must write the item; elsewhere the writer may leave it out.
        - A number of the shape of a cue value of the sheet under a non-personal name that a document of the domain uses (NEUTRAL_NAMES).
        - A public sample number that documents of the domain show (SAMPLE_NUMBERS); each string is a kind of its own, so that no string
          stands on many sheets.
        - In running text an ordinary word that is also a name (PLAIN_WORDS), and a phrase with a word of the health vocabulary in
          another sense that a document of the domain says (SENSE_PHRASES). The writer may leave these three out.
        No kind of a later time than the date of the sheet (LOOKALIKE_YEARS)."""
        rng, domain, country, required = self.rng, self.document.domain, self.country, self.layout in PROSE_LAYOUTS
        phone = taxonomy.COUNTRY_COVERAGE[country]["phone"][0]

        def holds(name: str) -> bool:
            if LOOKALIKE_YEARS.get(name, 0) > self.today.year:
                return False  # a kind of a later time than the date of the sheet
            return _holds_lookalike(self.document.id, name) and not (name in TIME_LOOKALIKES and self.layout == "short_text")

        kinds = [(look.name, 1.0, lambda look=look: self._item(look.looks_like, _shown_name(look), look.make(rng, self.lang), required))
                 for look in LOOKALIKES if (not look.domains or domain in look.domains) and holds(look.name)]
        if domain in FREEPHONE_DOMAINS and holds(FREEPHONE_NAME):
            kinds.append((FREEPHONE_NAME, 1.0, lambda: self._item(
                phone, FREEPHONE_NAME, f"{rng.choice(FREEPHONE_CUES[country])} {common.fill(rng, rng.choice(FREEPHONE[country]))}", required)))
        if domain in EMERGENCY_DOMAINS and holds(EMERGENCY_NAME):
            kinds.append((EMERGENCY_NAME, 1.0, lambda: self._item(phone, EMERGENCY_NAME, rng.choice(SHORT_NUMBERS[country]), required)))
        names = [name for name, domains in NEUTRAL_NAMES if domain in domains]
        cue_values = [value for value in self.values if taxonomy.ENTITY[value.type_id].evidence == "cue" and not value.made.parts
                      and taxonomy.CLASS[taxonomy.ENTITY[value.type_id].label_class].tier == "direct" and SAME_SHAPE.fullmatch(value.made.value)
                      and taxonomy.ENTITY[value.type_id].label_class not in DATE_CLASSES]
        if names and cue_values:
            kinds.append((SAME_SHAPE_NAME, SAME_SHAPE_WEIGHT, lambda: self._same_shape(rng.choice(cue_values).type_id, rng.choice(names), required)))
        samples = [(looks_like, text) for looks_like, countries, text, domains in SAMPLE_NUMBERS
                   if (not countries or country in countries) and domain in domains and holds(SAMPLE_NAME)]
        kinds += [(text, SAMPLE_NUMBER_WEIGHT / len(samples), lambda looks_like=looks_like, text=text: self._item(looks_like, SAMPLE_NAME, text, False))
                  for looks_like, text in samples]
        words = [word for word in self.pools["word_name"] if word.casefold() in PLAIN_WORDS[self.lang]]
        if self.layout in PROSE_LAYOUTS and words:
            kinds.append((WORD_NAME, ORDINARY_WORD_WEIGHT, lambda: self._item("person_given_name", WORD_NAME, rng.choice(words), False)))
        phrases = [(looks_like, by_language[self.lang]) for looks_like, domains, by_language in SENSE_PHRASES if domain in domains]
        if self.layout in PROSE_LAYOUTS and phrases:
            kinds.append((SENSE_PHRASE_NAME, SENSE_PHRASE_WEIGHT, lambda: self._sense_phrase(*rng.choice(phrases))))
        return kinds

    def _sense_phrase(self, looks_like: str, text: str) -> bool:
        """Add a phrase with a word of the health vocabulary in another sense (SENSE_PHRASES); the writer may leave it out."""
        return self._item(looks_like, SENSE_PHRASE_NAME, text, False)

    def add_twins(self) -> None:
        """The twin without a label of each value of a type of taxonomy.TWINS (decision D40 N3): a string of the kind that the table
        names, beyond the one look-alike of the sheet. For a value that the writer writes: one string in the text, which the writer
        must write. For a value in the block: a field of the kind in each record that holds the value. A file of a fixed syntax
        (SYNTAX_FILES) gets no twin (lead decision at gate G2): a message or a schema file holds only the fields of its syntax, and
        its numbers without a label are those of MESSAGE_NUMBERS."""
        if self.document.id in SYNTAX_FILES:
            return
        for type_id, kind in taxonomy.TWINS.items():
            held = [value for value in self.values if value.type_id == type_id]
            look = LOOKALIKE[kind]
            rows = sorted({value.row if self.rows > 1 else 0 for value in held if self._in_block(value)})
            places = [(makers.labels_in_style([TWIN_LABELS[kind][self.labels_in]], self.label_style)[0], row) for row in rows]
            if any(not self._in_block(value) for value in held):
                places.append(("", 0))
            for label, row in places:
                while not self._item(type_id, _shown_name(look), look.make(self.rng, self.lang), True, label, row):
                    pass

    def add_message_numbers(self) -> None:
        """The plain numbers of a bank or trade message or of an article file (MESSAGE_NUMBER_COUNTS; decisions D40 B2 and B4): the
        statement number, the sequence numbers, the control totals, each a field of this message type (MESSAGE_NUMBERS), and the
        count of the records of the block of a payment file (RECORD_COUNTS). They have no label; the writer writes each at the place
        of the message that its name says."""
        if self.document.id in MESSAGE_NUMBER_COUNTS:
            numbers = MESSAGE_NUMBERS[self.document.id]
            for name, looks_like, make in self.rng.sample(numbers, min(len(numbers), self.rng.randint(*MESSAGE_NUMBER_COUNTS[self.document.id]))):
                while not self._item(looks_like, name + MESSAGE_NUMBER_NOTE, make(self.rng, self.lang), True):
                    pass
        if self.document.id in RECORD_COUNTS:  # the count of the records of the block, in its element
            name, looks_like, element = RECORD_COUNTS[self.document.id]
            self._item(looks_like, name + MESSAGE_NUMBER_NOTE, element.format(len(self._block_rows())), True)

    def add_head_references(self) -> None:
        """The references of the head of a file (registry_finance.HEAD_REFERENCES; lead decision B12): the id of the message and of the
        batch of an ISO 20022 file are REFERENCE_NUMBER like field :20: and EndToEndId. Each is a labelled value under its tag; the
        writer writes it in the head of the file, outside the records of the block."""
        context = Context(self.lang, self.country, self.layout, self.people[0], self.pools, self.today, document_type=self.document.id)
        for made in registry_finance.head_references(self.rng, context):
            if made.value.casefold() not in self.taken:
                self._commit(registry_finance.HEAD_REFERENCE_TYPE, None, made)
                self.head.append(self.values[-1])

    def add_swift_header(self) -> None:
        """The line of blocks 1 and 2 of a SWIFT message (registry_finance.swift_header; item M1 of batch 5): the first value of the
        sheet of an MT103 and of an MT940, a labelled value under the tag "{1:" that the writer copies whole. Its two pieces are
        the bank codes of the sender and of the receiver. The line is made again while one of its codes stands inside a string of
        the sheet (a code of 11 characters of the same bank): each code of the header is a string of its own. It is made
        KIND_TRIES times at most: a maker that gives no line with two codes of its own stops the build with an error."""
        if self.document.id not in registry_finance.SWIFT_HEADERS:
            return
        context = Context(self.lang, self.country, self.layout, self.people[0], self.pools, self.today, self.made[0], document_type=self.document.id)
        for _ in range(KIND_TRIES):
            made = registry_finance.swift_header(self.rng, context)
            if not any(made.text[part.start:part.end].casefold() in held for part in made.parts for held in self.taken):
                break
        else:
            raise RuntimeError(f"{self.document.id}: no header line of {KIND_TRIES} has two bank codes of its own")
        self._commit(registry_finance.SWIFT_HEADER_TYPE, None, made)
        self.values.insert(0, self.values.pop())

    def in_place_values(self) -> list[_Value]:
        """The values of the sheet that can stand in the place of their name (decision D40 N2): on a layout of running text the numbers of
        IN_PLACE_CLASSES that the writer writes as one bare string (no carrier phrase, one line), when the sheet holds 1 to
        IN_PLACE_VALUES of them. A number of a type of KEEPS_ITS_CUE is none of them: it stays under its cue. Empty for a document
        about a card (_in_place_types), for every other
        sheet, and for a printed card or the scan of one (taxonomy.CARD_DOCUMENTS), which shows each number under its label."""
        if self.layout not in PROSE_LAYOUTS or self.document.id in taxonomy.CARD_DOCUMENTS:
            return []
        in_place = _in_place_types(self.document.id, self.country, self.lang)
        numbers = [value for value in self.values if value.type_id in in_place
                   and not value.made.parts and not value.made.insert and value.made.text == value.made.value and "\n" not in value.made.value
                   and not self._in_block(value)]
        return numbers if 1 <= len(numbers) <= IN_PLACE_VALUES else []

    def place_numbers(self) -> bool:
        """Make the sheet one with document numbers in the place of their name (IN_PLACE_VARIATION), when it can carry them and the plan
        is under their share: these values get no cue. IN_PLACE_NEGATIVE_SHARE of these sheets get the hard negative: a number of the
        shape of one of them under a non-personal name, when its class shows only by a cue (the shape of a card number is a card
        number under every name), else a reference number, which has its own label. True if the sheet got the number without a
        label: it is the one look-alike of the sheet."""
        numbers = self.in_place_values()
        if not numbers or not self.quota.wants((IN_PLACE_VARIATION,), IN_PLACE_SHARE):
            return False
        self.in_place = numbers
        if self.quota.negatives >= IN_PLACE_NEGATIVE_SHARE * (self.quota.variations[IN_PLACE_VARIATION] + 1):
            return False  # the plan has its share of hard negatives; a sheet that can hold none leaves the share to the next one
        names = [name for name, domains in NEUTRAL_NAMES if self.document.domain in domains]
        by_cue = [value.type_id for value in numbers if taxonomy.ENTITY[value.type_id].evidence == "cue"]
        same_shape = bool(names and by_cue) and self._same_shape(self.rng.choice(by_cue), self.rng.choice(names), True, plain=False)
        references = [type_id for type_id in self.rng.sample(self.types, len(self.types)) if taxonomy.ENTITY[type_id].label_class == "REFERENCE_NUMBER"]
        if same_shape or any(value.type_id in references for value in self.values) or any(self.add(type_id, self.owner_of(type_id), again=True) for type_id in references):
            self.quota.negatives += 1
        return same_shape

    def _same_shape(self, type_id: str, name: str, required: bool, plain: bool = True) -> bool:
        """A number of the shape of a cue type under a non-personal name: without its cue the shape has no label. Never a number of the
        shape of a date (DATE_SHAPE): code labels a full date by its shape, so a date can be no look-alike. `plain`: only a plain
        number (SAME_SHAPE); else also a number with letters ("Form no. L8065620")."""
        stranger = Context(self.lang, self.country, "prose", self._person(_days(OTHER_ADULT)), self.pools, self.today, document_type=self.document.id,
                           date_style=self.date_style)
        try:
            text = makers.make(type_id, self.rng, stranger).value
        except Unfit:
            return False
        full_name = name + SAME_SHAPE_NOTE
        self.same_shape = (not plain or bool(SAME_SHAPE.fullmatch(text))) and not DATE_SHAPE.fullmatch(text) and self._item(type_id, full_name, text, required)
        return self.same_shape

    # ---- the finished sheet ----

    def _in_block(self, value: _Value) -> bool:
        """True if the value stands in the block of the sheet. A list of persons: every value. A table about one person: the values of
        its item rows (the other values stand above the table); a CSV file about one person: every value. One record: the values of
        the main person and of no person, but for the date of the document and the signature, which stand outside the record of the
        person (the lead's decision D22)."""
        if not self.blocked or "\n" in value.made.value and self.layout not in MULTILINE_BLOCKS or any(value is head for head in self.head):
            return False
        if self.itemised:
            return value.type_id in self.item_columns or self.layout == "csv"
        return self.record_set or value.owner in (0, None) and not self._of_the_document(value)

    def _of_the_document(self, value: _Value) -> bool:
        """True for the signature and the date of the document itself: they stand outside the record of the person (D22). So does the
        organisation of a form that is anonymous by nature (ANONYMOUS_DOCUMENTS): the employer stands in the heading of a diversity
        form, not between its answers (sheet reading of round 4: "Unternehmensname" between "Geschlecht" and "Sexuelle Identität"; on
        a plan 14 of 24 such forms)."""
        if value.type_id in ORGANISATION_TYPES and self.document.id in ANONYMOUS_DOCUMENTS:
            return True
        return value.type_id == "person_signature_block" or value.type_id == "date_event" and value.made.cue.casefold() in DOCUMENT_DATE_LABELS

    def _written_order(self) -> list[_Value]:
        """The values of a form or a key-value file without a block, in the order of a real record (the lead's decision D22): the
        writer gets them in this order and writes the fields. The values of the main person and of no person stand first, in the order
        of their fields (_field_places), then those of a further person, at last the date of the document and the signature."""
        places, _ = self._field_places({value.type_id for value in self.values}, [])
        return sorted(self.values, key=lambda value: (self._of_the_document(value), value.owner or 0, places[value.type_id]))

    def _field_places(self, type_ids: set[str], columns: list[tuple[str, str]]) -> tuple[dict[str, tuple[float, ...]], dict[str, tuple[float, ...]]]:
        """Where each field stands in a record of this sheet (the lead's decision D22): entity type -> its place, and for the fields
        without a label class (`columns`: the header and the place of each: "first", "last" or "") header -> its place. A place sorts
        first by the group of the field in the order of the kind of record (RECORD_ORDERS), then by the place of the class or the type
        in its group (FIELD_PLACES), then by a number that the sheet draws. So the name leads the record of a person, the sampled
        target has no place of its own, and every row of a list has the columns in one order.
        The kind: "account" in a file of a program (labels that are keys) and in a technical domain, "case" in CASE_FIRST_SHARE of
        the documents about a case or an order, else "person"."""
        if self.label_style != "words" or self.document.domain in TECHNICAL_DOMAINS:
            order = RECORD_ORDERS["account"]
        else:
            order = RECORD_ORDERS["case" if self.document.domain in CASE_DOMAINS and self.rng.random() < CASE_FIRST_SHARE else "person"]
        surname_first = self.rng.random() < SURNAME_FIRST_SHARE
        classes = {type_id: taxonomy.ENTITY[type_id].label_class for type_id in sorted(type_ids)}
        # one number for each family of classes, so that the classes of a family stand side by side
        drawn = {key: self.rng.random() for key in [*sorted(set(map(taxonomy.family, classes.values()))), *classes, *(label for label, _ in columns)]}
        numbered = bool(DOCUMENT_NUMBER_CLASSES & set(classes.values()))
        referenced = order[0] == "reference" and bool(set(FIELD_GROUPS["reference"]) & set(classes.values()))

        def place(type_id: str) -> tuple[float, ...]:
            label_class = classes[type_id]
            group = FIELD_GROUP_OF_TYPE.get(type_id) or (None if self.shown else NO_PERSON_GROUPS.get(label_class)) or FIELD_GROUP.get(label_class, "matter")
            if type_id == "date_of_issue_or_expiry" and numbered:
                return order.index("identity"), LAST_PLACE, drawn[type_id]
            if type_id == "date_event" and referenced:  # the date of the order or of the hearing stands with its number
                return order.index("reference"), LAST_PLACE, drawn[type_id]
            if type_id == "person_family_name" and surname_first:
                within = SURNAME_FIRST_PLACE
            elif label_class == "POSTAL_CODE":
                within = POSTAL_CODE_PLACES[self.country not in POSTAL_CODE_FIRST]
            elif type_id in FIELD_PLACES or label_class in FIELD_PLACES:
                within = FIELD_PLACES.get(type_id, FIELD_PLACES.get(label_class))
            elif label_class in FOLLOWS and FOLLOWS[label_class][0] in drawn:
                within = DRAWN_PLACES + drawn[FOLLOWS[label_class][0]] + FOLLOWS[label_class][1] / 1000
            else:
                within = LAST_PLACE if label_class in OTHER_DATE_CLASSES else DRAWN_PLACES + drawn[taxonomy.family(label_class)]
            return order.index(group), within, drawn[type_id]

        ends = {"first": -1, "last": len(order), "": order.index("matter")}
        return {type_id: place(type_id) for type_id in classes}, {label: (ends[where], DRAWN_PLACES + drawn[label], 0.0) for label, where in columns}

    def _block(self) -> Block | None:
        """The block of the sheet: one record for each row, with the fields of every record in the order of a real record
        (_field_places). A field that is not personal data stands in each record: a look-alike field (ITEM_FIELDS) and the columns of a
        list (PLAIN_COLUMNS). A look-alike field of a row without a record is dropped."""
        in_block, rows = [value for value in self.values if self._in_block(value)], self._block_rows()
        self.items = [item for item in self.items if not item.label or item.row in rows]
        if not rows:
            return None
        rows = self._in_time_order(rows, in_block)
        columns = list(dict.fromkeys([(item.label, "") for item in self.items if item.label] + [(label, column.place) for column, label, _ in self.plain]))
        of_type, of_label = self._field_places({value.type_id for value in in_block}, columns)
        records: dict[int, list[tuple[tuple[float, ...], wide_render.Field]]] = {row: [] for row in rows}
        elements = None
        if self.document.id in registry_finance.XML_RECORDS:  # the tags and the field order of the schema, not of a form (D23)
            *elements, paths = registry_finance.XML_RECORDS[self.document.id]
            order = list(paths)
        for value in in_block:
            cue = self._cue(value.type_id, value.made, value.owner)
            place, label = ((float(order.index(cue)),), paths[cue]) if elements else (of_type[value.type_id], cue)
            records[value.row if self.rows > 1 else 0].append((place, wide_render.Field(label, value.made, value.type_id)))
        for item in self.items:
            if item.label:
                records[item.row].append((of_label[item.label], wide_render.Field(item.label, item.text)))
        for column, label, cells in self.plain:
            for place, row in enumerate(rows):  # the cells in the order of the records of the block: a counter runs on after the rows are in the order of time
                records[row].append((of_label[label], _PlainField(label, cells[place], column.labels[common.ENGLISH])))
        ordered = [[field for _, field in sorted(records[row], key=lambda placed: placed[0])] for row in rows]
        text, pieces = wide_render.render(self.rng, self.layout, ordered, self.lang, tuple(elements) if elements else None, self.key_language)
        return Block("B1", self.layout, text, [piece for piece in pieces if piece.label_class != PLAIN_CELL],
                     [PlainCell(piece.start, piece.end, piece.entity_type) for piece in pieces if piece.label_class == PLAIN_CELL])

    def _in_time_order(self, rows: list[int], in_block: list[_Value]) -> list[int]:
        """The rows of a list in the order of time: an export, a log table or a history lists its records as they happened (sheet
        reading of round 4: the rows of a driver log, of call records and of a medication record were out of order; on a plan 131 of
        133 blocks with 3 or more time stamps were). The column that decides: the first type of TIME_ORDER_TYPES that every row holds
        as a moment that code can read (_moment). With no such column the rows keep their order."""
        for type_id in TIME_ORDER_TYPES if self.rows > 1 else ():
            moments = {value.row: _moment(value.made.value, self.date_style) for value in in_block if value.type_id == type_id}
            if set(moments) == set(rows) and None not in moments.values():
                return sorted(rows, key=moments.__getitem__)
        return rows

    def _shown(self, sheet_values: list[SheetValue]) -> list[str]:
        """The "sheet" variations that the values of this sheet show."""
        types = {value.type_id for value in self.values}
        classes = {piece.label_class for value in sheet_values for piece in value.pieces}
        names = [value.text[piece.start:piece.end] for value in sheet_values for piece in value.pieces if piece.label_class == "PERSON_NAME"]
        shown = {
            "spelled_out_email": any(value.made.format == EMAIL_IN_WORDS and taxonomy.ENTITY[value.type_id].label_class == "EMAIL" for value in self.values),
            "partial_or_masked": "PARTIAL_IDENTIFIER" in classes,
            "multi_line_block": any("\n" in value.made.text for value in self.values),
            "repeated_later_reference": any(value.forms for value in self.values) or {"card_last_digits", "payment_card_number"} <= types,
            "same_shape_other_meaning": self.same_shape or "DATE_OF_BIRTH" in classes and bool(classes & OTHER_DATE_CLASSES),
            "case_variants": any(sum(map(str.isalpha, name)) >= 4 and (name.isupper() or name.islower()) for name in names),
            "reserved_range_value": any(RESERVED_RANGE.search(value.made.text) for value in self.values),
            "split_address_fields": "street_address_line" in types and "POSTAL_CODE" in classes and self.blocked,
        }
        shown |= {variation: shown.get(variation, False) or bool(types & by_type) for variation, by_type in SHOWN_BY_TYPE.items()}
        return [variation.id for variation in taxonomy.VARIATIONS if shown.get(variation.id)]

    def _variations(self, stage: str, sheet_values: list[SheetValue], words: int, name_words: frozenset[str]) -> list[str]:
        """Variations of a stage that fit this sheet: none, one or two. A sheet with document numbers in the place of their name
        (place_numbers) has that writer variation alone. A file of a fixed syntax (SYNTAX_FILES) has no writer variation: a machine
        writes it, with no typing errors, no second language and no line that is blacked out (review of build round 5: 103 of
        279 bank and trade messages carried one). A sheet that can carry a bare value or a table without a header (BARE_VARIATIONS)
        gets it, alone, while the plan is under their share: the table while it has less than a half of the share, the bare value
        while the two together are under the share. Both need a number that its shape shows (BARE_NUMBER_CLASSES), the table as
        a value that the writer writes. Only a sheet that the sampler built around such a number (self.bare) shows the bare
        value: the plan steers the class of that number, and a short text that holds a card number by chance would bring the
        card number back as the bare number of most sheets."""
        if stage == "writer" and self.in_place:
            return [IN_PLACE_VARIATION]
        if stage == "writer" and self.document.id in SYNTAX_FILES:
            return []
        labelled = [value for value in sheet_values if value.pieces]
        pieces = [piece for value in labelled for piece in value.pieces if not _is_heading_title(value, piece)]  # the title of a heading is no value that a variation can use
        classes = {piece.label_class for piece in pieces}
        shapes_only = all(taxonomy.ENTITY[piece.entity_type].evidence == "shape" for piece in pieces)
        written = sum(1 for value in labelled if value.block is None and not value.insert)
        own_table = self.layout in TABLE_LAYOUTS and written >= TABLE_VARIATION_VALUES
        bare_numbers = [value for value in labelled if value.pieces[0].label_class in BARE_NUMBER_CLASSES and taxonomy.ENTITY[value.entity_type].evidence == "shape"]
        fits_sheet = {
            "table_header_only": own_table,
            "table_without_header": own_table and any(value.block is None and not value.insert for value in bare_numbers),
            "far_from_cue": words >= FAR_FROM_CUE_WORDS, IN_PLACE_VARIATION: False,
            "no_cue_bare_value": self.bare and 1 <= len(labelled) <= BARE_VALUES[self.layout] and bool(bare_numbers),
            "speech_recognition_style": self.layout in SPEECH_LAYOUTS and self.document.id not in PRINTED_ROWS | PRINTED_CARDS and not self.names & name_words,
            "sensitive_term_without_person": True,
            "zero_width_or_homoglyph": self.layout not in SYNTAX_LINE_LAYOUTS and self.document.id not in SYNTAX_FILES,
            **{variation: self.layout in PROSE_LAYOUTS for variation in TEXT_ONLY_VARIATIONS},
        }
        usable = []
        for variation in taxonomy.VARIATIONS:
            hard_negative = variation.id == "sensitive_term_without_person" and not self.shown  # a sheet without a person holds no sensitive class
            of_class = variation.applies_to == taxonomy.EVERY_CLASS or classes & set(variation.applies_to) or hard_negative
            if (variation.stage == stage and variation.id not in WRITER_NOT_HONOURED and variation.id not in LAYOUT_VARIATIONS and of_class
                    and (variation.evidence != "shape" or shapes_only and labelled) and fits_sheet.get(variation.id, True)):
                usable.append(variation.id)
        bare = [variation for variation in BARE_VARIATIONS if variation in usable]
        usable = [variation for variation in usable if variation not in BARE_VARIATIONS]
        chosen = self.rng.sample(usable, min(len(usable), self.rng.choices(*VARIATION_COUNTS[stage])[0], 1 if words < SHORT_WORDS else 2))
        chosen = [variation for variation in RARE_VARIATIONS if variation in usable and self.rng.random() < 0.5] or chosen
        table, alone = BARE_VARIATIONS[1], BARE_VARIATIONS[0]
        if table in bare and self.quota.wants((table,), BARE_SHARE / len(BARE_VARIATIONS)):
            chosen = [table]
        elif alone in bare and self.quota.wants(BARE_VARIATIONS, BARE_SHARE):
            chosen = [alone]
        of_layout = [variation for variation, layout in LAYOUT_VARIATIONS.items() if layout == self.layout and taxonomy.VARIATION[variation].stage == stage]
        chosen += [variation for variation in of_layout if self.rng.random() < LAYOUT_VARIATION_SHARE]
        return [variation.id for variation in taxonomy.VARIATIONS if variation.id in chosen]

    def _topic(self) -> str:
        """What the document says, who writes it and where: the scene of its document type (taxonomy.SCENE), never of its domain. A
        sheet with a date of long ago says that nothing in the text is of a later time (old_note). A layout of running text also
        gets a register."""
        topic = f"{self.scene.topic} Written by: {self.scene.writer}. Where: {self.scene.place}."
        if self.old:
            topic += old_note(self.today.year)
        share, numbers = PARAGRAPH_NUMBERS.get(self.document.id, (0.0, ""))
        if self.rng.random() < share:
            topic += numbers
        if self.layout not in REGISTER_LAYOUTS:
            return topic
        loose = (self.layout in LOOSE_REGISTER_LAYOUTS or self.document.domain in PRIVATE_DOMAINS) and self.document.id not in PRINTED_ROWS | PRINTED_CARDS
        return f"{topic} Register: {self.rng.choice(REGISTERS if loose else REGISTERS[:2])}."

    def _roles(self) -> list[str]:
        """The role of each person, from the scene of the document type (taxonomy.SCENE). The rows of a record set all have the role of
        the main person, the rows of a household are its members. The persons of a sheet with one record have the roles that the sheet
        gave them when it made them (self.cast)."""
        if self.record_set:
            row_role = "a member of the household" if self.family else self.scene.main_person
            return [f"{row_role} (record {index + 1})" for index in range(self.rows)]
        return list(self.cast)

    def _listed(self) -> list[int]:
        """The persons that the sheet lists, by their index: every row of a record set; on a sheet with one record the main person and
        each further person with a value (a person of a further role for whom no name could be made has none and is left out). No one
        when no person has a name and the document type lists no name: a config file or a log names no one, and "the engineer who
        owns the file" would stand as a person with a role and no name (the lead's decision D16)."""
        if not self.shown:
            return []
        listed = [index for index in range(len(self.people)) if self.record_set or index == 0 or any(value.owner == index for value in self.values)]
        names = any(taxonomy.ENTITY[type_id].label_class == "PERSON_NAME" for type_id in _sheet_types(self.document.id, self.country, self.lang))
        return listed if names or any(self.per_family[index, "PERSON_NAME"] for index in listed) else []

    def sheet(self, sheet_id: str, name_words: frozenset[str]) -> WideSheet:
        block = self._block()
        listed = self._listed()
        number = {index: place for place, index in enumerate(listed)}  # the index of a person of the draft -> the index on the sheet
        values: list[SheetValue] = []
        for value in self._written_order() if block is None and self.layout in makers.FIELD_LAYOUTS else self.values:
            made, entity_type = value.made, taxonomy.ENTITY[value.type_id]
            in_block = block is not None and self._in_block(value)
            shift = made.start if in_block else 0  # in a block the cell holds the value alone, without its carrier
            pieces = [Piece(part.start - shift, part.end - shift, part.label_class, part.entity_type) for part in makers.pieces(value.type_id, made)]
            cue = self._cue(value.type_id, made, value.owner)
            if not in_block and self.layout in SENTENCE_LAYOUTS:  # no form label in a sentence (D24): the words of the cue where the class needs them
                cue = LABEL_HINT.sub("", cue).strip() if entity_type.evidence == "cue" else ""
            if any(value is placed for placed in self.in_place):
                cue = ""  # the number stands where the word that names it would stand (D40 N2)
            # The form of payment of a reservation (final step, item 5: "CC<scheme><number>/<MMYY>") has its labels only inside a copy of
            # the whole text: the four digits of its expiry date at another place (a flight time) are no expiry date.
            match = "placed_occurrence" if made.format == registry_finance.FOP_CARD_FORMAT else entity_type.match
            values.append(SheetValue(f"V{len(values) + 1}", value.type_id, entity_type.name, made.value if in_block else made.text, pieces, match,
                                     made.format, cue, list(value.forms), made.insert and not in_block, "B1" if in_block else None,
                                     number.get(value.owner)))
        for item in self.items:
            name = f"{item.name}; it stands in {placeholder('B1')}" if item.label else item.name
            values.append(SheetValue(f"V{len(values) + 1}", item.looks_like, name, item.text, [], "every_occurrence", "look-alike",
                                     block="B1" if item.label else None, required=item.required))
        written = sum(1 for value in values if value.block is None)
        if self.layout == "short_text":
            group = "short"
        elif self.layout in WRITTEN_CELL_LAYOUTS or self.document.id in taxonomy.CARD_DOCUMENTS:
            group = "record"  # a message format and a printed card or slip are short by nature
        else:
            group = "block" if block else "prose" if self.layout in PROSE_LAYOUTS else "lines"
        if group == "prose" and self.document.id in taxonomy.LONG_DOCUMENT_TYPES:
            group = "long"  # 800 words and more: only a document type that is long by nature
        words = max(self.rng.choices(*WORDS[group])[0], WORDS_PER_VALUE.get(group, DEFAULT_WORDS_PER_VALUE) * (written + (0 if group == "short" else 2)))
        # a person by role only: the text speaks about a person that it does not name, never about one who signs, writes or is addressed
        spare = [role for role in self.scene.other_roles if role not in self.cast and not ACTING_ROLE.search(role)]
        if self.kind == "named" and self.layout in ROLE_ONLY_LAYOUTS and listed and spare and self.rng.random() < ROLE_ONLY_SHARE and self._cast(self.rng.choice(spare)):
            listed.append(len(self.people) - 1)
        roles = self._roles()
        persons = [SheetPerson(self.people[index].given, self.people[index].family, self.people[index].sex, self.people[index].birth.isoformat(), roles[index])
                   for index in listed]
        return WideSheet(
            id=sheet_id, lang=self.lang, country=self.country, document_type=self.document.id, writer=self.rng.choices(*zip(*WRITERS))[0], words=words,
            date=self.today.isoformat(), topic=self._topic(),
            persons=persons, values=values, blocks=[block] if block else [], sheet_variations=self._shown(values),
            writer_variations=self._variations("writer", values, words, name_words), post_variations=self._variations("post", values, words, name_words),
            date_style=self.date_style, key_language=self.key_language,
        )


def _targets(rng: random.Random, quota: Quota, country: str) -> Iterator[tuple[str, taxonomy.DocumentType, str, bool, str]]:
    """The target entity type, the document type and the kind of a sheet, if the sheet is one with a bare value, and the written form
    that the target must have (a key of FORM_TARGETS, else ""); the best first. The caller takes the first whose value can be made.

    The kind follows the layout of the document type (Quota.wants_masked): while the layout has too few sheets with a masked value, a
    document type about persons gives a "named" sheet and a document type without a person is used only when it lists a masked type
    (the phone number of a company). Else the sheet is plain: a document type about persons gives the plain kind that it can have
    (_plain_kinds), a document type without a person is used when it lists no masked type, and the others are not used. A form, a table or
    a file about persons is plain only when it is anonymous
    by nature, so the plain sheets of these layouts come from few document types: when all of them are at their cap, the layout goes
    on with named sheets up to MOST_MASKED_SHARE. A layout in which no document type gives a plain sheet (_layouts_with_plain_sheets)
    always gets a sheet with a masked value. A document type is not used in a kind that cannot hold one of its core types.
    A document type that is under its floor (taxonomy.DOCUMENT_FLOORS; Quota.under_floor) gets the next sheet, before every other rule:
    one that gives sheets of one kind only (with a masked value: a bank message, an opinion of a court; without one: the article
    master file) does not wait until its layout takes a sheet of that kind (lead decision B2: the share of plain sheets does not
    bind MT940, BAI2 and MT103, which stand outside the share of their layout: OUTSIDE_THE_SHARE). A floor type with both kinds (the
    rows of a court text) keeps the masked share of its layout among its own sheets (Quota.wants_masked_of): it is drawn first
    when the steered sheets with names have put its layout over the share, so the layout gave it plain sheets only (84% of the
    sheets of the rows, review of package sampler-2). Above its floor a type follows the share of its layout like every other type.
    A layout with less than LAYOUT_FLOOR of the sheets gets the next sheet: the document type is drawn first, among those of such
    layouts. While the plan lacks sheets with a document number in the place of its name (IN_PLACE_SHARE), the document type is drawn
    among those of running text that list such a number, and the target is one of these numbers. While it lacks sheets with a bare
    value (BARE_SHARE), the document type is drawn among the short texts, the chats and the prompts that list a number that its shape
    shows (_bare_types), the target is such a number of the class that the bare sheets of the plan hold least (Quota.bare_numbers:
    the card number is listed by the most document types; no class gets more than BARE_CLASS_SHARE of these sheets), and the sheet
    holds only values that their shape shows (_Draft.bare); an identity number goes before the class with the fewest bare sheets,
    and while the plan lacks tables without a header the document type is one that can hold a table of the writer. While
    a written form with a target lacks values (Quota.lacking_forms), the document type is drawn among those that list a type of the
    form (_form_types), and that type is the target. These three draws are made only for a sheet that would else take the most
    open entity type, so that they take no sheet from the two draws that follow. WAITING_SHARE of the sheets draw the document type first
    among the plain document types of the forms, tables and files
    that wait for a plain sheet, and DOCUMENT_FIRST_SHARE among all document types, the little used ones first."""
    lang, listing = quota.lang, _listing(country, quota.lang)
    plain = rng.choices(*zip(*PLAIN_KINDS))[0]
    below_cap = [document for document in taxonomy.document_types_for(country) if quota.used[document.id] < quota.cap_of(document.id)]

    def plain_kind(document: taxonomy.DocumentType) -> str | None:
        """The kind in which every sheet of the document type is without a masked value; None when it has none: a document type about
        persons that is not plain by nature, and one without a person that lists the phone or the mailbox of an organisation."""
        if document.no_person:
            kinds = () if _lists_masked(document.id, country, lang) else ("no_person",)
        else:
            kinds = _plain_kinds(document.id, country, lang)
        kind = plain if plain in kinds else kinds[0] if kinds else None
        return kind if kind and _carries(document, country, lang, kind) and _has_core(document.id, country, lang, kind) else None

    plain_kinds = {document.id: plain_kind(document) for document in below_cap}
    plain_layouts = {document.layout for document in below_cap if plain_kinds[document.id]}  # the layouts that can give a plain sheet now

    def kind_of(document: taxonomy.DocumentType) -> str | None:
        always_masked = document.layout not in _layouts_with_plain_sheets(lang)  # no document type of the layout gives a plain sheet
        masked_kind = ("no_person" if _lists_masked(document.id, country, lang) else None) if document.no_person else "named"
        if document.id in quota.document_floors and quota.under_floor(document.id):
            if plain_kinds[document.id] is None or masked_kind is None:
                return plain_kinds[document.id] or masked_kind  # a floor type with one kind: its floor goes before the share of its layout
            return masked_kind if quota.wants_masked_of(document) else plain_kinds[document.id]
        if always_masked or quota.wants_masked(document.layout) or document.layout not in plain_layouts and quota.takes_masked(document.layout):
            return masked_kind
        return plain_kinds[document.id]

    kinds = {document.id: kind_of(document) for document in below_cap}
    usable = [document for document in below_cap
              if kinds[document.id] and _carries(document, country, lang, kinds[document.id]) and _has_core(document.id, country, lang, kinds[document.id])]
    # a generic number that has its tenth in this country is the least open type, like a type over its share of the class
    ratios = {type_id: (math.inf, math.inf) if quota.crowds_out(type_id, country) else quota.ratio(type_id) for type_id in listing}

    def open_first(type_ids: Iterable[str], kind: str) -> list[str]:
        return sorted((type_id for type_id in type_ids if _fits_kind(kind, type_id)), key=lambda type_id: (*ratios[type_id], rng.random()))

    def tried(document: taxonomy.DocumentType) -> int:
        """The sheets of the document type in this run and its dropped drafts in this country: the more, the less it is drawn again."""
        return quota.used[document.id] + quota.dropped[document.id, country]

    short, draw = quota.short_layouts(), rng.random()
    first = [document for document in usable
             if document.id in quota.document_floors and quota.under_floor(document.id) and quota.dropped_in_a_row[document.id, country] < FLOOR_TRIES]
    for_floor = bool(first)
    first = first or [document for document in usable if document.layout in short]
    waiting = [document for document in usable
               if document.layout in STRUCTURED_LAYOUTS and kinds[document.id] != "named" and not quota.wants_masked(document.layout)]
    # A steered sheet takes the place of a sheet whose target the open floors draw, never of one that draws its document type first:
    # while the plan lacked steered sheets, no sheet went to the forms that wait for a plain sheet (WAITING_SHARE), and the forms fell
    # from 22% to 17% of a plan of 3,600 (to 11% in Italian and Portuguese, where few document types list a bare number).
    steered = not first and draw >= WAITING_SHARE + DOCUMENT_FIRST_SHARE
    open_now = {document.id for document in usable if kinds[document.id] == "named"}  # the document types that take a sheet with names now

    def bare_documents() -> tuple[str, list[taxonomy.DocumentType]]:
        """The class of the bare number of this sheet and the document types that can take it; ("", []) when no class of the
        country can. The document types of the country that can hold a bare number, with a table without a header while the plan
        lacks such tables. Such a sheet has names: its layout must take one more sheet with a masked value (Quota.takes_masked).
        It does not wait until the layout asks for one: only three document types of prompts list an identity number that its
        shape shows, and a prompt asked for a sheet with names a quarter of the time (3 of 33 bare sheets held an identity number
        when the draw read the open document types; a draw that waited for a prompt left Portuguese with 2 bare sheets of 6).
        The sheets of the layout that follow restore its masked share. An identity number of a state goes first, then the class
        with the fewest bare sheets; no class takes more than BARE_CLASS_SHARE of them (where the country lists only such a
        class, a later sheet gets the bare number)."""
        able = [document for document in below_cap if document.layout in BARE_VALUES and not document.no_person and quota.takes_masked(document.layout)
                and quota.dropped_in_a_row[document.id, country] < FLOOR_TRIES and _bare_types(document.id, country, lang)
                and _carries(document, country, lang, "named") and _has_core(document.id, country, lang, "named")]
        if quota.wants(BARE_VARIATIONS[1:], BARE_SHARE / len(BARE_VARIATIONS)) and any(document.layout in TABLE_LAYOUTS for document in able):
            able = [document for document in able if document.layout in TABLE_LAYOUTS]
        holding: dict[str, list[taxonomy.DocumentType]] = defaultdict(list)
        for document in able:
            for label_class in sorted({taxonomy.ENTITY[type_id].label_class for type_id in _bare_types(document.id, country, lang)}):
                holding[label_class].append(document)
        most = BARE_CLASS_SHARE * (sum(quota.bare_numbers.values()) + 1) + TOP_TYPE_SLACK
        by_need = sorted(holding, key=lambda label_class: (label_class not in IDENTITY_NUMBER_CLASSES, quota.bare_numbers[label_class], rng.random()))
        label_class = next((label_class for label_class in by_need if quota.bare_numbers[label_class] + 1 <= most), "")
        return label_class, holding[label_class]

    # The steered draws, each for a sheet that no draw before it took: a document number in the place of its name, a bare number, a
    # written form with a target (the first lacking form that a document type of the country can give now).
    numbered = bare = False
    bare_class = form = ""
    if steered and quota.wants((IN_PLACE_VARIATION,), IN_PLACE_SHARE):
        first = [document for document in usable if document.layout in PROSE_LAYOUTS and document.id in open_now and _in_place_types(document.id, country, lang)]
        numbered = bool(first)
    if steered and not first and quota.wants(BARE_VARIATIONS, BARE_SHARE):
        bare_class, first = bare_documents()
        bare = bool(first)
    for lacking in quota.lacking_forms() if steered and not first else ():
        first = [document for document in usable
                 if document.id in open_now and _form_types(lacking, document.id, country, lang) and quota.dropped_in_a_row[document.id, country] < FLOOR_TRIES]
        if first:
            form = lacking
            break
    if not first and waiting and draw < WAITING_SHARE:
        # The plain sheet goes to the layout whose document types wait the most for one (the lead's decision D31). About 100 form types
        # about persons wait for the plain sheets of the few forms without a person: when the draw went over the plain document types
        # of all layouts, the forms got few of them and fell from 22.6% to 11.5% of the sheets of a plan of 30,000.
        held_up = Counter(document.layout for document in below_cap if kinds[document.id] is None and not document.no_person)
        layouts = sorted({document.layout for document in waiting})
        layout = rng.choices(layouts, [1 + held_up[layout] for layout in layouts])[0]
        first = [document for document in waiting if document.layout == layout]
    elif not first and WAITING_SHARE <= draw < WAITING_SHARE + DOCUMENT_FIRST_SHARE:
        first = usable
    if first:
        # a little used document type first; one whose drafts were dropped is still tried, but less often
        document = rng.choices(first, [1 / ((1 + quota.used[document.id]) ** 3 * (1 + quota.dropped[document.id, country])) for document in first])[0]
        if bare:
            type_ids: Iterable[str] = [type_id for type_id in _bare_types(document.id, country, lang) if taxonomy.ENTITY[type_id].label_class == bare_class]
        elif form:
            type_ids = _form_types(form, document.id, country, lang)
        else:
            type_ids = (_in_place_types if numbered else _sheet_types)(document.id, country, lang)
        kind = "named" if bare else kinds[document.id]  # a sheet with a bare number has names, also when its layout asks for none now
        dropped = quota.dropped[document.id, country]
        for type_id in open_first(type_ids, kind):
            yield type_id, document, kind, bare, form
        if for_floor and quota.dropped[document.id, country] == dropped:
            # No target of the floor type could start a draft, so none was dropped: it counts as one dropped draft. Else the type
            # stands first for every sheet of the country and the draws below never run (the article master file did, 137 of 600
            # French sheets, while its two types were over their share of their classes).
            quota.dropped[document.id, country] += 1
            quota.dropped_in_a_row[document.id, country] += 1
    median = sorted(ratios.values())[len(ratios) // 2]
    more_open = frozenset(type_id for type_id, ratio in ratios.items() if ratio <= median)
    open_types = {document.id: 1 + sum(1 for type_id in _sheet_types(document.id, country, lang) if type_id in more_open) for document in usable}
    for type_id in open_first(listing, "named"):
        documents = [document for document in usable if document.id in listing[type_id] and _fits_kind(kinds[document.id], type_id)]
        if documents:
            document = rng.choices(documents, [open_types[document.id] / (1 + tried(document)) ** 2 for document in documents])[0]
            yield type_id, document, kinds[document.id], False, ""


@functools.cache
def _in_place_types(document_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The entity types of a sheet of this document type and country whose values can stand in the place of their name: the types of
    IN_PLACE_CLASSES without those that only their cue tells from a number without a label (KEEPS_ITS_CUE). None for a document
    about a card (_is_about_a_card): its sheet holds a card number, and the writer side takes every written number of these
    classes without a cue as one in the place of its name (wide_write.is_in_place; a card number has no cue in a sentence)."""
    if _is_about_a_card(document_id):
        return ()
    return tuple(type_id for type_id in _sheet_types(document_id, country, lang)
                 if taxonomy.ENTITY[type_id].label_class in IN_PLACE_CLASSES and type_id not in KEEPS_ITS_CUE)


@functools.cache
def _is_about_a_card(document_id: str) -> bool:
    """True for a document type whose topic is a payment card: it always holds a value of the class of the card numbers, or such a
    value defines it (taxonomy.MUST_HOLD, taxonomy.CORE_TYPES): a card payment by phone, a chat with typed card details. Its text
    names the card beside the number (lead decision 15 of gate G3)."""
    return any(taxonomy.ENTITY[type_id].label_class == CARD_CLASS
               for type_id in (*taxonomy.MUST_HOLD.get(document_id, ()), *taxonomy.CORE_TYPES.get(document_id, ())))


@functools.cache
def _form_types(form: str, document_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The entity types of a sheet of this document type and country that give a value of a written form with a target (FORM_TYPES).
    An e-mail address in words: only on a layout of speech, where the makers give three addresses in ten in words."""
    if form == EMAIL_FORM and taxonomy.DOCUMENT[document_id].layout not in contact.SPOKEN_LAYOUTS:
        return ()
    return tuple(type_id for type_id in _sheet_types(document_id, country, lang) if type_id in FORM_TYPES[form])


def _is_of_form(form: str, type_id: str, written: str) -> bool:
    """True if a value of the type in the format `written` is one of the written form (FORM_TYPES): a value of a type of the form, an
    e-mail address only in the format in words."""
    return type_id in FORM_TYPES[form] and (form != EMAIL_FORM or written == EMAIL_IN_WORDS)


def forms_of(sheet: WideSheet) -> Counter:
    """Written form with a target (FORM_TARGETS) -> its labelled values on the sheet."""
    return Counter({form: sum(1 for value in sheet.values if value.pieces and _is_of_form(form, value.entity_type, value.format)) for form in FORM_TYPES})


@functools.cache
def _shape_types(document_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The entity types of a sheet of this document type and country that their shape shows (EntityType.evidence): the types of a sheet
    with a bare value."""
    return tuple(type_id for type_id in _sheet_types(document_id, country, lang) if taxonomy.ENTITY[type_id].evidence == "shape")


@functools.cache
def _bare_types(document_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The numbers that can stand bare on a sheet of this document type and country (BARE_NUMBER_CLASSES, shown by their shape). None
    for a document type whose sheets need a core type that no shape shows, or always hold a type that no shape shows
    (taxonomy.MUST_HOLD): a sheet with a bare value holds only values that their shape shows."""
    shape_types = _shape_types(document_id, country, lang)
    core = taxonomy.CORE_TYPES.get(document_id, ())
    always = set(taxonomy.MUST_HOLD.get(document_id, ())) & set(_sheet_types(document_id, country, lang))
    if core and not set(core) & set(shape_types) or not always <= set(shape_types):
        return ()
    return tuple(type_id for type_id in shape_types if taxonomy.ENTITY[type_id].label_class in BARE_NUMBER_CLASSES)


def _shown_name(look: LookAlike) -> str:
    """The name of a look-alike on a sheet: the name of its kind, then how the writer writes it (LookAlike.hint)."""
    return f"{look.name}; {look.hint}" if look.hint else look.name


def _sheet(rng: random.Random, sheet_id: str, quota: Quota, pools: dict[str, dict], name_words: frozenset[str]) -> WideSheet:
    """One sheet: the first target whose value fits a person of the sheet, then the other values. The main person has the age of the role
    in the document type; the sampler tries some persons for the target (_age_options; more for a target that few persons of the
    country hold: RARE_HOME_TYPES). A draft that stays under the fewest values of its
    layout, or that lacks what defines its document type or what it always holds, is dropped, and the sampler goes on with the next
    target. The plan counts the dropped draft (Quota.dropped): a document type that the makers cannot fill in this country is drawn less."""
    country, style_draw, young = quota.country(rng), rng.random(), quota.wants_young_birth()
    for type_id, document, kind, bare, form in _targets(rng, quota, country):
        # A child as the main person where the document type can be about one and takes one more such sheet (Quota.takes_young). The
        # sheet then holds the birth date, so the share of the plan steers itself (a child on every sheet that can be about one,
        # without the birth date, gave 99 children in 252 sheets of the health domain).
        child = young and kind == "named" and can_be_young(document) and quota.takes_young(document.id)
        # A document type under its floor gets its sheet also when its types have their share of their classes: the floor goes before
        # the shares (the article master file lists two types; while both were over their share no draft of it could start, and
        # the type stood first in the draw of every sheet).
        for_floor = document.id in quota.document_floors and quota.under_floor(document.id)
        # so does the target of a steered sheet: a bare number (57 of 91 such Italian sheets were lost to the share of the one
        # national account type) and a value of a written form with a target
        steered = bare or bool(form)
        for ages in _age_options(rng, document, child) * (EMAIL_TRIES if form == EMAIL_FORM else RARE_HOME_TYPES.get(type_id, 1)):
            draft = _Draft(rng, quota, country, document, kind, pools[country], ages, style_draw, bare)
            if not draft.add(type_id, draft.first_owner(type_id), again=for_floor or steered):
                continue
            if child and ages == YOUNG and not draft.holds_birth_date():
                continue  # a sheet about a child without the birth date does not move the share of the plan: the next person is no child
            if form and not any(_is_of_form(form, value.type_id, value.made.format) for value in draft.values):
                continue  # the maker drew another format of the type (an e-mail address that is not in words)
            draft.fill()
            if not draft.complete():
                quota.dropped[document.id, country] += 1
                quota.dropped_in_a_row[document.id, country] += 1
                break
            if not bare and not draft.place_numbers():  # a sheet with a bare value holds no look-alike beside it
                draft.add_lookalikes()
            draft.add_twins()
            draft.add_message_numbers()
            draft.add_head_references()
            draft.add_swift_header()
            sheet = draft.sheet(sheet_id, name_words)
            quota.count_sheet(sheet)
            if bare:
                quota.bare_numbers[taxonomy.ENTITY[type_id].label_class] += 1
            return sheet
    raise RuntimeError(f"{sheet_id}: no entity type of {country} has a document type below its cap")


def accepted_values(folder: Path) -> dict[str, dict[str, int]]:
    """Language -> entity type -> the values of an earlier set that are in accepted documents: the sheets of sheets.jsonl whose id is in
    docs.jsonl, counted like the plan (_value_types)."""
    with (folder / "docs.jsonl").open(encoding="utf-8") as docs:
        accepted = {json.loads(line)["id"] for line in docs}
    counts: dict[str, Counter] = defaultdict(Counter)
    for sheet in read_sheets(folder / "sheets.jsonl"):
        if sheet.id in accepted:
            counts[sheet.lang].update(type_id for value in sheet.values for type_id in _value_types(value))
    return {lang: dict(sorted(values.items())) for lang, values in sorted(counts.items())}


def build_sheets(name: str, per_lang: int, seed: int, counts: dict[str, dict[str, int]] | None = None) -> list[WideSheet]:
    """The sheets of a set: per_lang for each language. counts: language -> entity type -> values of the documents accepted before."""
    pools = train_sheets.load_pools()
    sheets = []
    for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        rng = random.Random(f"{name} {seed} {lang}")
        quota = Quota.of(lang, per_lang, (counts or {}).get(lang, {}))
        # In a text without capitals a name that is also a word cannot be told from the word: such a sheet gets no variation without capitals.
        name_words = frozenset(word.casefold() for country in countries for word in pools[country]["word_name"]) | {month.casefold() for month in train_sheets.MONTHS[lang]}
        sheets += [_sheet(rng, f"{name}-{lang}-{index:06d}", quota, pools, name_words) for index in range(per_lang)]
        check_floors_reached(quota, per_lang)
    return sheets


def check_floors_reached(quota: Quota, per_lang: int) -> None:
    """Raise RuntimeError for a set of FLOOR_CHECK_SIZE sheets per language or more in which a document type with a floor ended under
    FLOOR_REACHED of its floor: the makers cannot fill its sheets, and a plan without them must not pass in silence."""
    short = {document_id: quota.used[document_id] for document_id, share in quota.document_floors.items() if quota.used[document_id] < FLOOR_REACHED * share * per_lang}
    if per_lang >= FLOOR_CHECK_SIZE and short:
        raise RuntimeError(f"{quota.lang}: document types under {FLOOR_REACHED:.0%} of their floor (taxonomy.DOCUMENT_FLOORS) in {per_lang} sheets: {short}")


# ---- the plan report ----

# The target of a class in a set of TARGET_PER_LANG sheets per language (30,000 documents): TARGET_SHARE of its floor (decision D41: the
# plan of 30,000 sheets of 24 November reached 0.117 to 0.13 of a floor). The document types that list a class must hold
# CAPACITY_FACTOR times its target at their caps, and be LEAST_LISTING or more (D41.3). The plan report flags a class of
# FLAG_SERVED_TYPES served types or more that gets more than FLAG_TOP_SHARE of its values from one entity type (D41.4).
TARGET_SHARE, TARGET_PER_LANG, CAPACITY_FACTOR, LEAST_LISTING, FLAG_TOP_SHARE, FLAG_SERVED_TYPES = 0.117, 5000, 1.5, 8, 0.6, 3
# The targets of D41 count values and the capacity counts sheets: a table gives many values of a class on one sheet, so a class can
# reach its target with few documents of one type (review of gate G3: 28 of 40 GENETIC_DATA values of a plan of 300 came from the
# manifest of a biobank, on 8 sheets). The report gives the sheets that hold a class and the document type with the most values of
# it, and flags a class that gets more than FLAG_DOCUMENT_SHARE of its values from one document type.
FLAG_DOCUMENT_SHARE = 0.4
# Decision D41 names the target of three classes without a floor of their own. A class with a floor of its own (taxonomy.CLASS_FLOORS)
# has a minimum per language: MINIMUM_SHARE of its target. The report flags a class under UNDER_TARGET of its target: integration then
# changes its floor once (D41.4). A plan reaches less of a floor than TARGET_SHARE since build round 5 (review: 0.095 to 0.112 of
# the median class), so most classes show the flag until their floors are set again.
CLASS_TARGETS = {"HEALTH_CONDITION": 2000, "REGION_OR_COUNTRY": 2000, "TIMESTAMP": 4000}
MINIMUM_SHARE, UNDER_TARGET = 0.5, 0.9
# The values per language that decision D40 asks of one entity type or one written form in a set of TARGET_PER_LANG sheets per language:
# the long access code (N3), the phone extension (P3) and the e-mail address in words (P2); the last two as the lead set them at
# gate G2 (decision B4: 150 and 50, from 300 and 100).
FORM_TARGETS = {"access_code_long": 300, "phone_extension": 150, EMAIL_FORM: 50}
if set(FORM_TARGETS) != set(FORM_TYPES):
    raise ValueError("FORM_TARGETS and FORM_TYPES must name the same written forms")


def lookalike_kind(name: str) -> str:
    """The kind of a value without a label from its name on a sheet: the name of the kind without what the sheet adds for the writer
    (the block where it stands, the note of a plain number of a message, the hint of the kind), and one key for every number of the
    shape of another value (SAME_SHAPE_NAME). The name of a kind can hold a semicolon ("... ARN or bucket; not a key ...")."""
    name = name.removesuffix(f"; it stands in {placeholder('B1')}").removesuffix(MESSAGE_NUMBER_NOTE)
    if name.endswith(SAME_SHAPE_NOTE):
        return SAME_SHAPE_NAME
    return next((look.name for look in LOOKALIKES if look.hint and name == _shown_name(look)), name)


def _is_file_of_engineers(sheet: WideSheet) -> bool:
    """True for a sheet of another language than English whose labels are keys by the rule of D18 (LOCAL_WORDS_SHARE): a key layout
    of a technical domain, code, a config file, a log or a diff of every domain, the dump of a tool."""
    document = taxonomy.DOCUMENT[sheet.document_type]
    engineers = document.domain in TECHNICAL_DOMAINS or document.layout in ENGLISH_KEY_LAYOUTS or document.id in TOOL_FILES
    return sheet.lang != common.ENGLISH and engineers and document.layout in KEY_LABEL_LAYOUTS


def _rules_report(own: list[WideSheet], per_lang: int) -> dict:
    """What the sheets of one language hold of the rules of decisions D40, D18 and A5: the sheets of each bare variation and of the
    numbers in the place of their name with their hard negatives, the classes of the bare numbers, the twins that are held, the
    counts that D40 asks of one type or form against their targets, the share of each layout, and the files of engineers with
    labels of the document language."""
    def types_of(sheet: WideSheet) -> set[str]:
        return {value.entity_type for value in sheet.values if value.pieces}

    def classes_of(sheet: WideSheet) -> set[str]:
        return {piece.label_class for value in sheet.values for piece in value.pieces}

    writers = Counter(variation for sheet in own for variation in sheet.writer_variations)
    bare = [sheet for sheet in own if set(sheet.writer_variations) & set(BARE_VARIATIONS)]
    in_place = [sheet for sheet in own if IN_PLACE_VARIATION in sheet.writer_variations]
    negatives = sum(1 for sheet in in_place if "REFERENCE_NUMBER" in classes_of(sheet) or any(value.name.endswith(SAME_SHAPE_NOTE) for value in sheet.values))
    twins = {type_id: [sheet for sheet in own if type_id in types_of(sheet)] for type_id in (*taxonomy.TWINS, *taxonomy.LABELLED_TWINS)}
    held = {type_id: sum(1 for sheet in sheets if any(not value.pieces and value.entity_type == type_id and lookalike_kind(value.name) == kind for value in sheet.values))
            for type_id, kind in taxonomy.TWINS.items() for sheets in [twins[type_id]]}
    held |= {type_id: sum(1 for sheet in sheets if {taxonomy.LABELLED_TWINS[type_id], TWIN_STAND_INS.get(taxonomy.LABELLED_TWINS[type_id])} & types_of(sheet))
             for type_id in taxonomy.LABELLED_TWINS for sheets in [twins[type_id]]}
    forms: Counter = Counter()
    for sheet in own:
        forms.update(forms_of(sheet))
    engineers = [sheet for sheet in own if _is_file_of_engineers(sheet)]
    layouts = Counter(taxonomy.DOCUMENT[sheet.document_type].layout for sheet in own)
    return {
        "writer_variations": {variation: {"sheets": writers[variation], "share": round(writers[variation] / len(own), 4)} for variation in (*BARE_VARIATIONS, IN_PLACE_VARIATION)},
        "bare_number_classes": dict(Counter(label_class for sheet in bare for label_class in sorted(classes_of(sheet) & BARE_NUMBER_CLASSES)).most_common()),
        "in_place_with_hard_negative": negatives,
        "twins": {type_id: {"sheets": len(sheets), "with_twin": held[type_id]} for type_id, sheets in twins.items()},
        "forms_of_d40": {name: {"planned": forms[name], "target": target, "target_of_this_size": round(target * per_lang / TARGET_PER_LANG, 1)}
                         for name, target in FORM_TARGETS.items()},
        "layout_shares": {layout: round(layouts[layout] / len(own), 4) for layout in taxonomy.LAYOUTS},
        "files_of_engineers": {"sheets": len(engineers), "labels_of_the_document_language": sum(1 for sheet in engineers if sheet.key_language != common.ENGLISH)},
    }




_YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
DATE_REPORT_YEARS = (2010, 1980)  # the year before which a DATE is an old date; the year before which the plan asks that a date is no sign of a birth


def date_report(sheets: Iterable[WideSheet]) -> dict[str, int]:
    """The dates of the sheets by their year (decision D40, E1), for the values that write a year of four digits: the DATE values and
    those before 2010; the birth dates and those from YOUNG_BIRTH_YEAR on; the dates of both classes before 1980 and how many of
    them are no birth date; the sheets with a DATE before 2010 and no birth date."""
    report: Counter = Counter(dict.fromkeys(("date_values", "date_values_before_2010", "birth_dates", "birth_dates_from_2010", "dates_before_1980",
                                             "dates_before_1980_not_of_birth", "sheets_with_old_date_and_no_birth_date"), 0))
    old, long_ago = DATE_REPORT_YEARS
    for sheet in sheets:
        old_date = birth_date = False
        for value in sheet.values:
            for piece in value.pieces:
                birth_date = birth_date or piece.label_class == "DATE_OF_BIRTH"
                found = _YEAR.search(value.text[piece.start:piece.end]) if piece.label_class in ("DATE", "DATE_OF_BIRTH") else None
                if found is None:
                    continue
                year, of_birth = int(found.group()), piece.label_class == "DATE_OF_BIRTH"
                report["birth_dates" if of_birth else "date_values"] += 1
                report["birth_dates_from_2010"] += of_birth and year >= YOUNG_BIRTH_YEAR
                report["date_values_before_2010"] += not of_birth and year < old
                report["dates_before_1980"] += year < long_ago
                report["dates_before_1980_not_of_birth"] += not of_birth and year < long_ago
                old_date = old_date or not of_birth and year < old
        report["sheets_with_old_date_and_no_birth_date"] += old_date and not birth_date
    return dict(report)


def pools_sha() -> dict[str, str]:
    """The SHA-256 of every file of the pools that the makers read (data/synth/pools and data/synth/pools_wide), by its path: a plan is
    the same only with the same pools."""
    folders = [ROOT / "data" / "synth" / name for name in ("pools", "pools_wide")]
    return {str(file.relative_to(ROOT)): hashlib.sha256(file.read_bytes()).hexdigest() for folder in folders for file in sorted(folder.rglob("*")) if file.is_file()}


def _documents_for(per_lang: int, floor: float, planned: int) -> int | None:
    """The size per language of a scaled copy of this run that reaches the floor. None: the run plans no span."""
    return math.ceil(per_lang * max(floor, 0) / planned) if planned else None


def _quantile(numbers: list[int], share: float) -> int:
    return sorted(numbers)[min(len(numbers) - 1, int(share * len(numbers)))]


def plan(sheets: Iterable[WideSheet], per_lang: int, counts: dict[str, dict[str, int]] | None = None) -> dict:
    """What the sheets plan: values per class and per entity type and language against the floors, and what the sheets use. Per class
    also (decision D41.4): the target of the class in a full set and in a set of this size, the document types that list it and the
    sheets that they hold at their caps, the entity type that gives the most values with its share, the flag for a class that one
    type fills, the sheets of this run that hold the class, the document type that gives the most values of it with its share and
    the flag for a class that one document type fills (FLAG_DOCUMENT_SHARE), the ratio to the target with the flags under 90% of it
    and under the minimum of the class, and the reason when the
    class is below its target. Per language the document types with a floor (sheets and floor) and the rules of decision D40
    (_rules_report). The layouts in which every sheet holds a masked value are named: such a layout tells the mask (answer A5)."""
    sheets = list(sheets)
    report: dict = {
        "per_lang": per_lang, "sheets": len(sheets), "type_floor": taxonomy.TYPE_FLOOR, "document_type_cap": DOCUMENT_TYPE_CAP,
        "sheet_variations_not_honoured": list(NOT_HONOURED), "writer_variations_not_honoured": list(WRITER_NOT_HONOURED), "languages": {},
    }
    for lang in taxonomy.LANGUAGE_COUNTRIES:
        own = [sheet for sheet in sheets if sheet.lang == lang]
        before = Counter((counts or {}).get(lang, {}))
        new = Counter(type_id for sheet in own for value in sheet.values for type_id in _value_types(value))
        serving, floors, available = served_types(lang), class_floors(lang), document_types_of(lang)
        quota = Quota.of(lang, per_lang, {})
        cap, used = quota.cap, Counter(sheet.document_type for sheet in own)
        listed_by = {type_id: len({document for country in serving[type_id] for document in _listing(country, lang).get(type_id, ())}) for type_id in serving}
        types = {type_id: {
            "class": taxonomy.ENTITY[type_id].label_class, "floor": taxonomy.TYPE_FLOOR, "planned": before[type_id] + new[type_id], "countries": list(serving[type_id]),
            "document_types": listed_by[type_id], "documents_for_floor": _documents_for(per_lang, taxonomy.TYPE_FLOOR - before[type_id], new[type_id]),
        } for type_id in serving}
        holding: Counter = Counter()  # class -> the sheets of this run that hold a value of it
        by_document: dict[str, Counter] = defaultdict(Counter)  # class -> document type -> the values of this run
        for sheet in own:
            of_sheet = Counter(taxonomy.ENTITY[type_id].label_class for value in sheet.values for type_id in _value_types(value))
            holding.update(of_sheet.keys())
            for label_class, values in of_sheet.items():
                by_document[label_class][sheet.document_type] += values
        classes = {}
        for label_class, floor in floors.items():
            members = [type_id for type_id in serving if taxonomy.ENTITY[type_id].label_class == label_class]
            was, now = sum(before[type_id] for type_id in members), sum(new[type_id] for type_id in members)
            classes[label_class] = {"floor": floor, "planned": was + now, "served_types": len(members), "documents_for_floor": _documents_for(per_lang, floor - was, now)}
            listing = {document for type_id in members for country in serving[type_id] for document in _listing(country, lang).get(type_id, ())}
            capacity, target = sum(quota.cap_of(document) for document in listing), CLASS_TARGETS.get(label_class, round(floor * TARGET_SHARE))
            of_this_size = target * per_lang / TARGET_PER_LANG
            minimum = round(MINIMUM_SHARE * target) if label_class in taxonomy.CLASS_FLOORS else None
            top = max(members, key=lambda type_id: (before[type_id] + new[type_id], type_id)) if was + now else ""
            top_share = round((before[top] + new[top]) / (was + now), 4) if top else 0.0
            top_document, of_top_document = max(by_document[label_class].items(), key=lambda item: (item[1], item[0]), default=("", 0))
            document_share = round(of_top_document / now, 4) if now else 0.0
            if was + now >= of_this_size:
                reason = ""
            elif not members:
                reason = "no entity type of the class has a sheet value in this language (planned or annotator types only)"
            elif capacity < CAPACITY_FACTOR * of_this_size:
                reason = f"the {len(listing)} document types that list it hold {capacity} sheets at their caps: under {CAPACITY_FACTOR} times the target"
            elif len(listing) < LEAST_LISTING:
                reason = f"listed by {len(listing)} document types: fewer than {LEAST_LISTING}"
            else:
                reason = "the plan draws the class under its target: its floor is too low for this target (decision D41.4: a plan reaches less than TARGET_SHARE of a floor)"
            classes[label_class].update({
                "target": target, "target_of_this_size": round(of_this_size, 1), "listed_by": len(listing), "capacity": capacity, "top_type": top,
                "top_type_share": top_share, "one_type_flag": top_share > FLAG_TOP_SHARE and len(members) >= FLAG_SERVED_TYPES, "below_target": reason,
                "sheets": holding[label_class], "top_document_type": top_document, "top_document_share": document_share,
                "one_document_flag": document_share > FLAG_DOCUMENT_SHARE,
                "ratio_to_target": round((was + now) / of_this_size, 3), "under_90": was + now < UNDER_TARGET * of_this_size, "minimum": minimum,
                "under_minimum": minimum is not None and was + now < minimum * per_lang / TARGET_PER_LANG})
        for entry in list(types.values()) + list(classes.values()):
            if entry["planned"] >= entry["floor"]:
                entry["below_floor"] = ""
            elif "served_types" in entry and not entry["served_types"]:
                entry["below_floor"] = "no entity type of the class has a sheet value in this language (planned or annotator types only)"
            elif "document_types" in entry and entry["document_types"] * cap < entry["floor"]:
                entry["below_floor"] = f"listed by {entry['document_types']} document types and each takes at most {cap} sheets"
            else:
                entry["below_floor"] = "the set is too small for the full floor"
        masked = [sheet for sheet in own if _has_masked_value(sheet)]
        to_floor = {"classes": [entry["documents_for_floor"] for entry in classes.values() if entry["documents_for_floor"]],
                    "types": [entry["documents_for_floor"] for entry in types.values() if entry["documents_for_floor"]]}
        report["languages"][lang] = {
            "classes": classes, "types": types, "countries": dict(Counter(sheet.country for sheet in own)),
            "document_types_used": len({sheet.document_type for sheet in own}), "document_types_available": len(available), "document_type_cap": cap,
            "domains_used": len({taxonomy.DOCUMENT[sheet.document_type].domain for sheet in own}),
            "sheets_without_masked_value": len(own) - len(masked), "sheets_without_person": sum(1 for sheet in own if not sheet.persons),
            "document_floors": {document_id: {"planned": used[document_id], "floor": share, "floor_sheets": round(share * len(own), 1), "cap": quota.cap_of(document_id)}
                                for document_id, share in quota.document_floors.items()},
            "documents_for_floors": {group: {"half": _quantile(numbers, 0.5), "nine_of_ten": _quantile(numbers, 0.9), "all_that_the_run_plans": max(numbers)}
                                     for group, numbers in to_floor.items() if numbers},
            "type_shares": {type_id: round(share, 4) for type_id, share in type_shares(lang).items() if type_id in serving},
            "layouts_that_tell_the_mask": sorted(set(taxonomy.LAYOUTS) - _layouts_with_plain_sheets(lang)),
            **(_rules_report(own, per_lang) if own else {}),
        }
    by_layout: dict[str, list[WideSheet]] = defaultdict(list)
    for sheet in sheets:
        by_layout[taxonomy.DOCUMENT[sheet.document_type].layout].append(sheet)
    report["layouts"] = {layout: {
        "sheets": len(members), "with_block": sum(1 for sheet in members if sheet.blocks),
        "mean_labelled_values": round(sum(1 for sheet in members for value in sheet.values if value.pieces) / len(members), 2),
        "mean_lookalikes": round(sum(1 for sheet in members for value in sheet.values if not value.pieces) / len(members), 2),
        "mean_words": round(sum(sheet.words for sheet in members) / len(members)),
        "share_of_sheets": round(len(members) / len(sheets), 4),
        "with_masked_value": round(sum(1 for sheet in members if _has_masked_value(sheet)) / len(members), 4),
    } for layout, members in sorted(by_layout.items())}
    report["document_types"] = dict(sorted(Counter(sheet.document_type for sheet in sheets).items()))
    report["domains"] = dict(sorted(Counter(taxonomy.DOCUMENT[sheet.document_type].domain for sheet in sheets).items()))
    report["writers"] = dict(Counter(sheet.writer for sheet in sheets))
    report["variations"] = {stage: dict(Counter(variation for sheet in sheets for variation in getattr(sheet, f"{stage}_variations")).most_common())
                            for stage in taxonomy.STAGES}
    report["lookalikes"] = dict(Counter(lookalike_kind(value.name) for sheet in sheets for value in sheet.values if not value.pieces).most_common())
    cards = [value.text[piece.start] for sheet in sheets for value in sheet.values for piece in value.pieces if piece.entity_type == "payment_card_number"]
    report["payment_card_first_digits"] = dict(sorted(Counter(cards).items()))
    report["dates"] = date_report(sheets)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True, help="the folder data/synth/<name> that gets sheets.jsonl and plan.json")
    parser.add_argument("--per-lang", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--counts", type=Path, help="the folder of an earlier set (sheets.jsonl and docs.jsonl): the plan goes on from the values of its accepted documents")
    args = parser.parse_args()

    counts = accepted_values(args.counts) if args.counts else None
    sheets = build_sheets(args.name, args.per_lang, args.seed, counts)
    out = ROOT / "data" / "synth" / args.name
    write_sheets(out / "sheets.jsonl", sheets)
    report = {"name": args.name, "seed": args.seed, "counts": str(args.counts) if args.counts else None, "pools_sha": pools_sha(),
              **plan(sheets, args.per_lang, counts)}
    (out / "plan.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    under = {lang: sorted(name for name, entry in language["classes"].items() if entry["under_90"] and entry["served_types"]) for lang, language in report["languages"].items()}
    thin = {lang: sorted(name for name, entry in language["classes"].items() if entry["under_minimum"]) for lang, language in report["languages"].items()}
    print(f"{len(sheets)} sheets in {out / 'sheets.jsonl'}")
    print(f"classes under {UNDER_TARGET:.0%} of their target by language: { {lang: len(names) for lang, names in under.items()} }; under their minimum (decision D41): {thin}")
    print(f"layouts in which every sheet holds a masked value: { {lang: language['layouts_that_tell_the_mask'] for lang, language in report['languages'].items()} }")
    one_document = {lang: sorted(name for name, entry in language["classes"].items() if entry["one_document_flag"]) for lang, language in report["languages"].items()}
    print(f"classes with more than {FLAG_DOCUMENT_SHARE:.0%} of their values from one document type: {one_document}")


if __name__ == "__main__":
    main()
